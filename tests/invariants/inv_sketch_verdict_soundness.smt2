; INVARIANT (gi-sketch.py judge + decide): the verdict never vouches for a design the checker
; did not vouch for -- for ANY number of options, ANY option numbers (unbounded ints) and ANY
; number of callers:
;   J1. status "pass" => shape and types are present, at least one VALID caller was checked and
;       accepted (exit 0), at least one INVALID caller was checked, rejected (exit != 0) and
;       carries a diagnostic excerpt, and EVERY caller is one of those two kinds of evidence
;       (no unknown kind, no unchecked caller, no accepted invalid, no rejected valid);
;   J2. an option with an accepted invalid transition or a rejected valid caller is "fail",
;       never "pass";
;   V1. verdict "proceed" => designs distinct, the recommended option passes, selected ==
;       recommended;
;   V2. verdict "switch"  => designs distinct, the recommended option does not pass, selected is
;       a passing option other than the recommendation and is the LOWEST-numbered passing one;
;   V3. selected always names an option of the ledger;
;   V4. not distinct, or no passing option => verdict "unproven";
;   V5. selected != recommended => selected passes and the recommendation does not.
; RELIED ON AT: src/shared/scripts/gi-sketch.py:100-148 (judge), :151-210 (decide); the caller is
;   /issue-resolver's design-sketch check, which selects "selected" and marks "(needs review)" on
;   unproven.
; STATUS: PROVED -- z3 answers unsat for the negation of the conjunction of all seven claims.
; RUN: z3 inv_sketch_verdict_soundness.smt2     -> unsat
;
; MAPPING (file src/shared/scripts/gi-sketch.py):
;   text_ok        : line 107     -- shape and types both non-empty after strip
;   callers_ok     : lines 109-111 -- callers is a list of objects; otherwise callers = []
;   C c            : the c-th caller of the (possibly emptied) list            (axiom no_callers)
;   kind c         : lines 112, 117 -- 0 "valid", 1 "invalid", 2 anything else  (axiom kind_range)
;   checked c      : line 119     -- check is an object whose exit is a non-bool int
;   exit0 c        : lines 124, 126 -- that exit status is 0
;   excerpt c      : line 128     -- check.excerpt non-empty after strip
;   has_valid/has_invalid : lines 112-114
;   gap_caller c   : lines 120-123 and 128-129 -- the elif chain: unknown kind; else unchecked;
;                    else (valid, non-zero) is failed_valid and (invalid, zero) is
;                    accepted_invalid, neither a gap; else invalid without excerpt is a gap
;   failed_valid, accepted_invalid : lines 124-127
;   st_fail, st_pass : lines 132-137 -- fail wins over unchecked; pass needs no gap at all
;   isopt n        : lines 163-165 -- n is one of the unique integer option numbers
;   pass n         : line 190     -- option n was judged "pass" (uninterpreted here: J1/J2 are
;                    about one arbitrary option, V1-V5 about any assignment of statuses)
;   rec            : lines 166-168 -- recommended is an option number          (axiom rec_is_opt)
;   distinct_      : line 184     -- free Bool; its computation (lines 173-184) is NOT modelled
;   m              : lines 170, 190, 194 -- passing[0]: judged is sorted by number, so the first
;                    passing entry is the minimum                               (axiom m_is_min)
;   selected       : lines 191-196
;   verdict        : lines 199-202 -- 0 proceed, 1 switch, 2 unproven
;
; ASSUMPTIONS: m_is_min presumes a non-empty set of passing numbers has a least element, true for
;   the finite list line 161 guarantees.
; NOT COVERED: (1) "distinct": whether two designs really differ in structure is decided by
;   folded string equality of shape/types (lines 180-181) and is outside this proof -- a comment
;   added to "types" makes two identical designs distinct.  (2) The exit statuses are whatever
;   the orchestrator recorded; a checker that crashes (exit 127) on an invalid caller counts as
;   a rejection as long as some excerpt is present.  (3) JSON-level handling: see
;   inv_sketch_duplicate_key.py and inv_sketch_no_exit_1.py.
;   inv_sketch_verdict_soundness_agree.py ties this transcription to the real judge()/decide().
(set-logic ALL)
; ---------------- judge: one arbitrary option
(declare-const text_ok Bool)
(declare-const callers_ok Bool)
(declare-fun C (Int) Bool)
(declare-fun kind (Int) Int)
(declare-fun checked (Int) Bool)
(declare-fun exit0 (Int) Bool)
(declare-fun excerpt (Int) Bool)
(assert (! (=> (not callers_ok) (forall ((c Int)) (not (C c)))) :named no_callers))
(assert (! (forall ((c Int)) (and (<= 0 (kind c)) (<= (kind c) 2))) :named kind_range))

(define-fun has_valid () Bool (exists ((c Int)) (and (C c) (= (kind c) 0))))
(define-fun has_invalid () Bool (exists ((c Int)) (and (C c) (= (kind c) 1))))
(define-fun gap_caller ((c Int)) Bool
  (or (= (kind c) 2)
      (and (distinct (kind c) 2) (not (checked c)))
      (and (= (kind c) 1) (checked c) (not (exit0 c)) (not (excerpt c)))))
(define-fun gaps () Bool
  (or (not text_ok) (not callers_ok) (not has_valid) (not has_invalid)
      (exists ((c Int)) (and (C c) (gap_caller c)))))
(define-fun failed_valid () Bool
  (exists ((c Int)) (and (C c) (= (kind c) 0) (checked c) (not (exit0 c)))))
(define-fun accepted_invalid () Bool
  (exists ((c Int)) (and (C c) (= (kind c) 1) (checked c) (exit0 c))))
(define-fun st_fail () Bool (or accepted_invalid failed_valid))
(define-fun st_pass () Bool (and (not st_fail) (not gaps)))

(define-fun good_valid ((c Int)) Bool (and (= (kind c) 0) (checked c) (exit0 c)))
(define-fun good_invalid ((c Int)) Bool (and (= (kind c) 1) (checked c) (not (exit0 c)) (excerpt c)))
(define-fun claim_J1 () Bool
  (=> st_pass
      (and text_ok callers_ok
           (exists ((c Int)) (and (C c) (good_valid c)))
           (exists ((c Int)) (and (C c) (good_invalid c)))
           (forall ((c Int)) (=> (C c) (or (good_valid c) (good_invalid c)))))))
(define-fun claim_J2 () Bool
  (=> (or accepted_invalid failed_valid) (and st_fail (not st_pass))))

; ---------------- decide: any assignment of statuses to options
(declare-fun isopt (Int) Bool)
(declare-fun pass (Int) Bool)
(declare-const rec Int)
(declare-const distinct_ Bool)
(declare-const m Int)
(assert (! (isopt rec) :named rec_is_opt))
(define-fun anypass () Bool (exists ((k Int)) (and (isopt k) (pass k))))
(assert (! (=> anypass (and (isopt m) (pass m)
                            (forall ((k Int)) (=> (and (isopt k) (pass k)) (<= m k)))))
           :named m_is_min))
(define-fun selected () Int (ite (pass rec) rec (ite anypass m rec)))
(define-fun sel_in_passing () Bool (and (isopt selected) (pass selected)))
(define-fun verdict () Int (ite (and distinct_ sel_in_passing) (ite (= selected rec) 0 1) 2))

(define-fun claim_V1 () Bool
  (=> (= verdict 0) (and distinct_ (pass rec) (= selected rec))))
(define-fun claim_V2 () Bool
  (=> (= verdict 1)
      (and distinct_ (not (pass rec)) (isopt selected) (pass selected) (distinct selected rec)
           (forall ((k Int)) (=> (and (isopt k) (pass k)) (<= selected k))))))
(define-fun claim_V3 () Bool (isopt selected))
(define-fun claim_V4 () Bool (=> (or (not distinct_) (not anypass)) (= verdict 2)))
(define-fun claim_V5 () Bool
  (=> (distinct selected rec) (and (pass selected) (not (pass rec)))))

(assert (not (and claim_J1 claim_J2 claim_V1 claim_V2 claim_V3 claim_V4 claim_V5)))
(check-sat)
