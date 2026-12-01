; INVARIANT (gi-premise.py decide): the block is lifted only on rerun evidence at every block
; point it covers -- for ledgers of ANY size, premise ids from any set, cycles any ints.  A block
; point of p is the cycle of a failure under p that has another failure under p at or before it
; (every failure but the earliest; a repeated earliest cycle is a block point too):
;   C1. not blocked  =>  every shared premise p has a revision k that names p in "resets", whose
;       every diagnostic reran clean, whose after_cycle is p's latest failure cycle, and whose new
;       premise_id differs from p;
;   C2. an accepted revision never revises a premise to itself (new id != resets);
;   C3. an accepted revision's new premise_id has no failure at or before its after_cycle;
;   C4. not blocked  =>  every block point of every premise has an accepted revision naming that
;       premise at exactly that cycle ("a later failure under a reset premise blocks again" until
;       its own cycle is covered);
;   C5. an accepted revision resets a premise with at least two failures, has a non-empty new id,
;       premise and supports text, and a non-empty list of matching diagnostics;
;   C6. appending one failure (any premise id, any cycle) to a blocked ledger leaves it blocked.
; RELIED ON AT: src/shared/scripts/gi-premise.py:125-184; the gate that reads "blocked" is
;   src/skills/issue-resolver/references/steps/step-4-qa.md (anchor rs-premise-reset).
; STATUS: PROVED -- z3 answers unsat for the negation of (C1 and ... and C6).
; RUN: z3 inv_premise_soundness.smt2      -> unsat
;
; MAPPING (file src/shared/scripts/gi-premise.py):
;   F i, fpid i, fcycle i : lines 139-145 -- the i-th entry of failures; lines 142-143 exit 3
;                           unless premise_id is non-empty (EMPTY is _text()'s "" at line 99)
;                           and cycle is an int (so fcycle is total on F)
;   shared p              : line 146 -- len(cycles[pid]) >= 2, i.e. two DISTINCT entries
;   bp p c                : line 147 -- c in set(sorted(cycles[p])[1:]): c is some failure's
;                           cycle and another failure of p has a cycle <= c
;   latest p              : max over p's failures (used by C1 only): an upper bound (latest_ub)
;                           that is attained (latest_att, witness lw)
;   R k                   : line 152 -- the k-th entry of revisions
;   rtarget, rnew         : lines 153-154 (_text: "" when absent or not a string)
;   rafter_none, rafter   : line 156 (_int: None unless a non-bool int)
;   rtext k               : line 166 -- premise and supports both non-empty
;   rdiag k               : lines 168-171 -- diagnostics is a non-empty list and every entry is
;                           an object for which rerun_matches() (lines 111-122) is true
;   infb k q              : line 163 -- q in failed_before for revision k
;   acc k                 : lines 158-176 -- "why" stays empty: 159-162 (target shared,
;                           after_cycle a block point of it), 164, 166, 168-171
;   blocked               : line 178 -- some shared premise has a block point no accepted
;                           revision naming it covers
;   NEW, F2 (C6)          : the same ledger plus one failure entry NEW (not already in F) with
;                           any non-empty premise id and any cycle; the revisions are unchanged
;
; NOT COVERED: (1) rerun_matches is an uninterpreted Bool here: that "reran clean" means the same
;   exit status and the squashed excerpt inside the squashed output is lines 111-122, not this
;   proof.  (2) Whether the orchestrator assigns premise_id honestly, or records after_cycle
;   honestly.  (3) A revision written ahead of its failure (after_cycle 3 while the latest
;   failure is at 2) is rejected while it covers no block point, but if a failure later lands on
;   that cycle it covers it: an unblocked ledger can stay unblocked on a pre-dated revision when
;   every other block point is covered.  C6 shows it never turns a block into no block.
;   (4) JSON-level input handling (duplicate keys, deep nesting) -- see
;   inv_premise_duplicate_key.py and inv_premise_no_exit_1.py.
;   inv_premise_soundness_agree.py ties this transcription to the real decide() on a bounded
;   family of ledgers; inv_premise_append_failure_monotone.py checks C6 on the real decide().
(set-logic ALL)
(declare-sort Pid 0)
(declare-const EMPTY Pid)

(declare-fun F (Int) Bool)
(declare-fun fpid (Int) Pid)
(declare-fun fcycle (Int) Int)
(assert (! (forall ((i Int)) (=> (F i) (distinct (fpid i) EMPTY))) :named failure_has_pid))

(declare-const NEW Int)
(assert (! (not (F NEW)) :named new_is_appended))
(assert (! (distinct (fpid NEW) EMPTY) :named new_has_pid))
(define-fun F2 ((i Int)) Bool (or (F i) (= i NEW)))

(define-fun shared ((p Pid)) Bool
  (exists ((i Int) (j Int)) (and (F i) (F j) (distinct i j) (= (fpid i) p) (= (fpid j) p))))
(define-fun bp ((p Pid) (c Int)) Bool
  (exists ((i Int) (j Int)) (and (F i) (F j) (distinct i j) (= (fpid i) p) (= (fpid j) p)
                                 (= (fcycle i) c) (<= (fcycle j) c))))
(define-fun shared2 ((p Pid)) Bool
  (exists ((i Int) (j Int)) (and (F2 i) (F2 j) (distinct i j) (= (fpid i) p) (= (fpid j) p))))
(define-fun bp2 ((p Pid) (c Int)) Bool
  (exists ((i Int) (j Int)) (and (F2 i) (F2 j) (distinct i j) (= (fpid i) p) (= (fpid j) p)
                                 (= (fcycle i) c) (<= (fcycle j) c))))

(declare-fun latest (Pid) Int)
(declare-fun lw (Pid) Int)
(assert (! (forall ((i Int)) (! (=> (F i) (<= (fcycle i) (latest (fpid i))))
    :pattern ((F i)))) :named latest_ub))
(assert (! (forall ((i Int)) (! (=> (F i)
    (and (F (lw (fpid i))) (= (fpid (lw (fpid i))) (fpid i)) (= (fcycle (lw (fpid i))) (latest (fpid i)))))
    :pattern ((F i)))) :named latest_att))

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
       (bp (rtarget k) (rafter k))
       (distinct (rnew k) EMPTY)
       (not (infb k (rnew k)))
       (rtext k)
       (rdiag k)))
(define-fun blocked () Bool
  (exists ((p Pid) (c Int)) (and (shared p) (bp p c)
      (not (exists ((k Int)) (and (R k) (acc k) (= (rtarget k) p) (= (rafter k) c)))))))

(define-fun infb2 ((k Int) (q Pid)) Bool
  (exists ((i Int)) (and (F2 i) (or (rafter_none k) (<= (fcycle i) (rafter k))) (= (fpid i) q))))
(define-fun acc2 ((k Int)) Bool
  (and (shared2 (rtarget k))
       (not (rafter_none k))
       (bp2 (rtarget k) (rafter k))
       (distinct (rnew k) EMPTY)
       (not (infb2 k (rnew k)))
       (rtext k)
       (rdiag k)))
(define-fun blocked2 () Bool
  (exists ((p Pid) (c Int)) (and (shared2 p) (bp2 p c)
      (not (exists ((k Int)) (and (R k) (acc2 k) (= (rtarget k) p) (= (rafter k) c)))))))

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
  (=> (not blocked)
      (forall ((i Int) (j Int)) (=> (and (F i) (F j) (distinct i j) (= (fpid i) (fpid j))
                                         (<= (fcycle j) (fcycle i)))
          (exists ((k Int)) (and (R k) (acc k) (= (rtarget k) (fpid i))
                                 (= (rafter k) (fcycle i))))))))
(define-fun claim_C5 () Bool
  (forall ((k Int)) (=> (and (R k) (acc k))
      (and (rdiag k) (rtext k) (distinct (rnew k) EMPTY)
           (exists ((i Int) (j Int)) (and (F i) (F j) (distinct i j)
                                          (= (fpid i) (rtarget k)) (= (fpid j) (rtarget k))))))))
(define-fun claim_C6 () Bool
  (=> blocked blocked2))

(assert (not (and claim_C1 claim_C2 claim_C3 claim_C4 claim_C5 claim_C6)))
(check-sat)
