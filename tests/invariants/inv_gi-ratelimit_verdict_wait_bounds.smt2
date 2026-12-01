; INVARIANT (gi-ratelimit --verdict): the four-way verdict never emits an
;   unusable or unsafe pause.
;     C1  action == "wait"  =>  wait_s >= 1            (never a zero-length wait a caller loops on)
;     C2  action == "wait"  =>  remaining < threshold
;     C3  action == "wait"  =>  reset is known and now + wait_s == reset
;     C4  action == "wait" and deadline > 0  =>  now + wait_s <= deadline
;     C5  action in {proceed, warn}  =>  wait_s == 0
;     C6  action == "proceed"  =>  remaining >= threshold   (never proceeds below the floor)
;     C7  action == "stop"  =>  remaining < threshold and
;                               (reset unknown  or  (deadline > 0 and reset > deadline))
;     C8  wait_s >= 0
;     C9  remaining >= threshold  =>  action in {proceed, warn}
; RELIED ON BY: /auto-pilot's unattended pause loop (docstring lines 34-39 of
;   src/shared/scripts/gi-ratelimit.py promise C1; the caller sleeps wait_s).
; STATUS: PROVED (z3: the negation of C1..C9 is unsat).
;
; SOURCE MAPPING (src/shared/scripts/gi-ratelimit.py):
;   warn_below                         line 224   int(threshold * WARN_MULTIPLIER), WARN_MULTIPLIER = 2.5 (line 112)
;   s2r  (seconds_to_reset)            line 225   (reset - now) if reset is not None else 0
;   branch 1  remaining >= warn_below  lines 227-228  -> proceed, 0
;   branch 2  remaining >= threshold   lines 229-230  -> warn, 0
;   branch 3  s2r <= 0                 lines 231-237  -> stop if reset is None else warn, 0
;   branch 4  deadline > 0 and now + s2r > deadline   lines 238-242 -> stop, s2r
;   branch 5  else                     lines 243-244  -> wait, s2r
;   threshold >= 0                     line 534 (CLI rejects a negative --threshold)
;
; ASSUMPTIONS (anything here the code does not enforce is itself an invariant):
;   A1  warn_below == floor(5 * threshold / 2).  The code computes it in binary64
;       (int(threshold * 2.5)).  That equals the exact floor for 0 <= threshold < 2**50
;       (5*threshold < 2**53, so the product is exact).  It is NOT proved here for larger
;       thresholds, and for threshold >= ~1.8e308 the multiplication raises OverflowError
;       (see inv_gi-ratelimit_exit_code_contract.py).  Only C6 and C9 need A1; C1-C5, C7, C8
;       hold for any integer warn_below.
;   A2  remaining, reset, now, deadline are arbitrary integers (any sign).
; NOT COVERED: iso(now + wait_s) raising InvalidInput for far-future resets (line 252),
;   read_rate's payload parsing, and whether "warn" on a past reset (branch 3) is the
;   right policy: with remaining < threshold and reset <= now the action is "warn", by design.
(set-logic QF_LIA)
(declare-const remaining Int)
(declare-const threshold Int)
(declare-const deadline Int)
(declare-const now Int)
(declare-const reset Int)
(declare-const reset_known Bool)
(declare-const warn_below Int)
(assert (>= threshold 0))
(assert (and (<= (* 2 warn_below) (* 5 threshold)) (< (* 5 threshold) (+ (* 2 warn_below) 2))))
(define-fun s2r () Int (ite reset_known (- reset now) 0))
; 0 proceed, 1 warn, 2 wait, 3 stop
(define-fun action () Int
  (ite (>= remaining warn_below) 0
  (ite (>= remaining threshold) 1
  (ite (<= s2r 0) (ite reset_known 1 3)
  (ite (and (> deadline 0) (> (+ now s2r) deadline)) 3 2)))))
(define-fun wait_s () Int
  (ite (>= remaining warn_below) 0
  (ite (>= remaining threshold) 0
  (ite (<= s2r 0) 0 s2r))))
(echo "sanity: premises with action == wait are satisfiable (expect sat)")
(push)
(assert (= action 2))
(check-sat)
(pop)
(echo "negated claim C1..C9 (expect unsat)")
(assert (not (and
  (=> (= action 2) (>= wait_s 1))
  (=> (= action 2) (< remaining threshold))
  (=> (= action 2) (and reset_known (= (+ now wait_s) reset)))
  (=> (and (= action 2) (> deadline 0)) (<= (+ now wait_s) deadline))
  (=> (or (= action 0) (= action 1)) (= wait_s 0))
  (=> (= action 0) (>= remaining threshold))
  (=> (= action 3) (and (< remaining threshold)
                        (or (not reset_known) (and (> deadline 0) (> reset deadline)))))
  (>= wait_s 0)
  (=> (>= remaining threshold) (or (= action 0) (= action 1)))
)))
(check-sat)
