; INVARIANT (gi-premise.py decide): the block is lifted only on rerun evidence that post-dates
; every failure it covers -- for ledgers of ANY size, premise ids from any set, cycles any ints:
;   C1. not blocked  =>  every shared premise p has a revision k that names p in "resets", whose
;       every diagnostic reran clean, whose after_cycle is p's latest failure cycle, and whose new
;       premise_id differs from p;
;   C2. an accepted revision never revises a premise to itself (new id != resets);
;   C3. an accepted revision's new premise_id has no failure at or before its after_cycle;
;   C4. an accepted revision has NO failure under the premise it resets later than its
;       after_cycle ("a later failure under a reset premise blocks again");
;   C5. an accepted revision resets a premise with at least two failures, has a non-empty new id,
;       premise and supports text, and a non-empty list of matching diagnostics.
; RELIED ON AT: src/shared/scripts/gi-premise.py:113-173; the gate that reads "blocked" is
;   src/skills/issue-resolver/references/steps/step-4-qa.md:172-176.
; STATUS: PROVED -- z3 answers unsat for the negation of (C1 and C2 and C3 and C4 and C5).
; RUN: z3 inv_premise_soundness.smt2      -> unsat
;
; MAPPING (file src/shared/scripts/gi-premise.py):
;   F i, fpid i, fcycle i : lines 128-135 -- the i-th entry of failures; line 131-132 exits 3
;                           unless premise_id is non-empty (EMPTY is _text()'s "" at line 87)
;                           and cycle is an int (so fcycle is total on F)
;   shared p              : lines 133, 136 -- counts[pid] >= 2, i.e. two DISTINCT entries
;                           (axioms shared_def_fwd with witnesses s1/s2, shared_def_bwd)
;   latest p              : line 134 -- max over p's failures: an upper bound (latest_ub) that
;                           is attained (latest_att, witness lw); only needed for shared p
;   R k                   : line 141 -- the k-th entry of revisions
;   rtarget, rnew         : lines 142-143 (_text: "" when absent or not a string)
;   rafter_none, rafter   : line 145 (_int: None unless a non-bool int)
;   rtext k               : line 155 -- premise and supports both non-empty
;   rdiag k               : lines 157-160 -- diagnostics is a non-empty list and every entry is
;                           an object for which rerun_matches() (lines 99-110) is true
;   infb k q              : line 152 -- q in failed_before for revision k
;   acc k                 : lines 147-165 -- "why" stays empty: 148-151 (target shared, after
;                           equals latest), 153 (new id non-empty and not in failed_before),
;                           155, 157-160
;   blocked               : lines 165-169 -- some shared premise is in no accepted revision's
;                           "resets"
;
; NOT COVERED: (1) rerun_matches is an uninterpreted Bool here: that "reran clean" means the same
;   exit status and the squashed excerpt inside the squashed output is lines 99-110, not this
;   proof.  (2) Whether the orchestrator assigns premise_id honestly, or records after_cycle
;   honestly.  (3) Monotonicity under appended failures is FALSE: see
;   inv_premise_append_failure_monotone.py.  (4) JSON-level input handling (duplicate keys, deep
;   nesting) -- see inv_premise_duplicate_key.py and inv_premise_no_exit_1.py.
;   inv_premise_soundness_agree.py ties this transcription to the real decide() on 66,563 ledgers.
(set-logic ALL)
(declare-sort Pid 0)
(declare-const EMPTY Pid)

(declare-fun F (Int) Bool)
(declare-fun fpid (Int) Pid)
(declare-fun fcycle (Int) Int)
(assert (! (forall ((i Int)) (=> (F i) (distinct (fpid i) EMPTY))) :named failure_has_pid))

(declare-fun shared (Pid) Bool)
(declare-fun s1 (Pid) Int)
(declare-fun s2 (Pid) Int)
(assert (! (forall ((p Pid)) (! (=> (shared p)
    (and (F (s1 p)) (F (s2 p)) (distinct (s1 p) (s2 p)) (= (fpid (s1 p)) p) (= (fpid (s2 p)) p)))
    :pattern ((shared p)))) :named shared_def_fwd))
(assert (! (forall ((i Int) (j Int)) (=> (and (F i) (F j) (distinct i j) (= (fpid i) (fpid j)))
    (shared (fpid i)))) :named shared_def_bwd))

(declare-fun latest (Pid) Int)
(declare-fun lw (Pid) Int)
(assert (! (forall ((i Int)) (! (=> (F i) (<= (fcycle i) (latest (fpid i))))
    :pattern ((F i)))) :named latest_ub))
(assert (! (forall ((p Pid)) (! (=> (shared p)
    (and (F (lw p)) (= (fpid (lw p)) p) (= (fcycle (lw p)) (latest p))))
    :pattern ((shared p)))) :named latest_att))

(declare-fun R (Int) Bool)
(declare-fun rtarget (Int) Pid)
(declare-fun rnew (Int) Pid)
(declare-fun rafter_none (Int) Bool)
(declare-fun rafter (Int) Int)
(declare-fun rtext (Int) Bool)
(declare-fun rdiag (Int) Bool)

(define-fun infb ((k Int) (q Pid)) Bool
  (exists ((i Int)) (and (F i) (or (rafter_none k) (<= (fcycle i) (rafter k))) (= (fpid i) q))))
(define-fun acc ((k Int)) Bool
  (and (shared (rtarget k))
       (not (rafter_none k))
       (= (rafter k) (latest (rtarget k)))
       (distinct (rnew k) EMPTY)
       (not (infb k (rnew k)))
       (rtext k)
       (rdiag k)))
(define-fun blocked () Bool
  (exists ((p Pid)) (and (shared p)
                         (not (exists ((k Int)) (and (R k) (acc k) (= (rtarget k) p)))))))

(define-fun claim_C1 () Bool
  (=> (not blocked)
      (forall ((p Pid)) (=> (shared p)
          (exists ((k Int)) (and (R k) (= (rtarget k) p) (rdiag k) (rtext k)
                                 (not (rafter_none k)) (= (rafter k) (latest p))
                                 (distinct (rnew k) p)))))))
(define-fun claim_C2 () Bool
  (forall ((k Int)) (=> (and (R k) (acc k)) (distinct (rnew k) (rtarget k)))))
(define-fun claim_C3 () Bool
  (forall ((k Int) (i Int)) (=> (and (R k) (acc k) (F i) (= (fpid i) (rnew k)))
                                (> (fcycle i) (rafter k)))))
(define-fun claim_C4 () Bool
  (forall ((k Int) (i Int)) (=> (and (R k) (acc k) (F i) (= (fpid i) (rtarget k)))
                                (<= (fcycle i) (rafter k)))))
(define-fun claim_C5 () Bool
  (forall ((k Int)) (=> (and (R k) (acc k))
      (and (rdiag k) (rtext k) (distinct (rnew k) EMPTY)
           (exists ((i Int) (j Int)) (and (F i) (F j) (distinct i j)
                                          (= (fpid i) (rtarget k)) (= (fpid j) (rtarget k))))))))

(assert (not (and claim_C1 claim_C2 claim_C3 claim_C4 claim_C5)))
(check-sat)
