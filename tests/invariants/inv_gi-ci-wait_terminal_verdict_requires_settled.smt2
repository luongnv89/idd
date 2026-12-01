; INVARIANT (gi-ci-wait wait(), without --once): a terminal verdict is returned only
;   for a settled snapshot inside the timeout; everything else is "pending" or "none".
;     S1  verdict in {pass, fail}  =>  settled and terminal_observations >= 2
;                                       and stable_elapsed >= settle_window and elapsed < timeout
;     S2  settled  =>  verdict in {pass, fail} and not once
;     S3  elapsed >= timeout  =>  verdict == pending        (timeout wins over settlement)
;     S4  verdict == none  =>  elapsed >= none_grace         (grace window elapsed before "none")
;     S5  once  =>  not settled
; RELIED ON BY: every merge gate that reads verdict/settled/none_confirmed
;   (docstring lines 64-71 of src/shared/scripts/gi-ci-wait.py; "Pending is not clean").
; STATUS: PROVED for the loop's exit paths (z3: negation unsat). This is a case analysis
;   of the five break statements, not a proof about the whole trace.
;
; SOURCE MAPPING (src/shared/scripts/gi-ci-wait.py, wait): the loop "while True" (line 252)
;   leaves only through these five breaks; v is the per-poll classification (lines 258-260).
;   exit 1  line 262-265  once                                  -> verdict v, settled False
;   exit 2  line 270-274  elapsed >= timeout                    -> verdict pending, settled False
;   exit 3  line 276-290  v in TERMINAL_VERDICTS (line 129) and terminal_observations >= 2
;                         and stable_elapsed >= settle_window   -> verdict v, settled True
;   exit 4  line 302-304  elapsed + interval > timeout          -> verdict pending
;   exit 5  line 307-308  v == none and elapsed >= none_grace   -> verdict none
;   settled is assigned True only at line 289, immediately before exit 3's break, and is
;   initialised False at line 250, so it is False at exits 1, 2, 4 and 5.
;   Exits are tried in source order, so exit k implies the guards of exits 2..k-1 were false.
; ASSUMPTIONS: none about the inputs (interval, timeout, windows are arbitrary integers,
;   clock readings arbitrary reals).
; NOT COVERED: (a) that terminal_observations really counts consecutive terminal polls with
;   identical check-name membership (a loop invariant over lines 276-296) and that
;   stable_elapsed is measured from the first of them -- see
;   inv_gi-ci-wait_trace_properties.py (bounded evidence only);
;   (b) none_confirmed additionally needs "no check was ever seen" (line 333);
;   (c) --once: S1 does not apply, the caller must read settled.
(set-logic QF_LIRA)
; verdict codes: 0 pass, 1 fail, 2 pending, 3 none
(declare-const v Int)
(assert (and (<= 0 v) (<= v 3)))
(declare-const once Bool)
(declare-const elapsed Real)
(declare-const timeout Real)
(declare-const interval Real)
(declare-const none_grace Real)
(declare-const settle_window Real)
(declare-const stable_elapsed Real)
(declare-const obs Real)
(declare-const exit_no Int)
(define-fun terminal () Bool (or (= v 0) (= v 1)))
(define-fun g1 () Bool once)
(define-fun g2 () Bool (>= elapsed timeout))
(define-fun g3 () Bool (and terminal (>= obs 2.0) (>= stable_elapsed settle_window)))
(define-fun g4 () Bool (> (+ elapsed interval) timeout))
(define-fun g5 () Bool (and (= v 3) (>= elapsed none_grace)))
(assert (or
  (and (= exit_no 1) g1)
  (and (= exit_no 2) (not g1) g2)
  (and (= exit_no 3) (not g1) (not g2) g3)
  (and (= exit_no 4) (not g1) (not g2) (not g3) g4)
  (and (= exit_no 5) (not g1) (not g2) (not g3) (not g4) g5)))
(define-fun verdict () Int
  (ite (= exit_no 1) v (ite (= exit_no 2) 2 (ite (= exit_no 3) v (ite (= exit_no 4) 2 3)))))
(define-fun settled () Bool (= exit_no 3))
(echo "sanity: exit 3 (settled terminal verdict) is satisfiable (expect sat)")
(push)
(assert (= exit_no 3))
(check-sat)
(pop)
(echo "negated claim S1..S5 (expect unsat)")
(assert (not (and
  (=> (and (not once) (or (= verdict 0) (= verdict 1)))
      (and settled (>= obs 2.0) (>= stable_elapsed settle_window) (< elapsed timeout)))
  (=> settled (and (or (= verdict 0) (= verdict 1)) (not once)))
  (=> (and (not once) (>= elapsed timeout)) (= verdict 2))
  (=> (and (not once) (= verdict 3)) (>= elapsed none_grace))
  (=> once (not settled))
)))
(check-sat)
