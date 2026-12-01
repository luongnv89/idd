; INVARIANT (gi-ratelimit --backoff): the retry schedule is bounded and total.
;     B1  0 <= delay_s <= 16 for every attempt >= 1
;     B2  exhausted  <=>  attempt >= 5 ;  exhausted => delay_s == 0
;     B3  not exhausted => delay_s >= 2
;     B4  strictly increasing while not exhausted: 1 <= a < b <= 4 => delay(a) < delay(b)
;     B5  delay(1) + delay(2) + delay(3) + delay(4) == 30   ("30s of added latency at worst")
; RELIED ON BY: every caller that sleeps delay_s and retries (docstring lines 52-59).
; STATUS: PROVED (z3: negation unsat) over all integers attempt >= 1.
;
; SOURCE MAPPING (src/shared/scripts/gi-ratelimit.py):
;   BACKOFF_BASE_S = 2, BACKOFF_MAX_DELAY_S = 16, BACKOFF_MAX_ATTEMPTS = 4      lines 124-126
;   attempt > BACKOFF_MAX_ATTEMPTS -> delay_s 0, exhausted True                 lines 304-310
;   delay = min(BACKOFF_BASE_S * (2 ** (attempt - 1)), BACKOFF_MAX_DELAY_S)     line 311
;   attempt >= 1                                                               line 548 (CLI)
;   pow2m1(a) below transcribes 2 ** (a - 1) for a in 1..4 only (1, 2, 4, 8): line 311 is
;   reached only when attempt <= 4, and attempt >= 1 is enforced, so no other value is used.
; ASSUMPTION: attempt >= 1 (CLI-enforced at line 548; backoff(0) in-process returns the
;   float 1.0 and backoff(-1) 0.5 -- outside this proof and outside the documented CLI).
; NOT COVERED: that a caller actually stops on exhausted (read from JSON, exit code is 0).
(set-logic QF_LIA)
(define-fun pow2m1 ((a Int)) Int (ite (= a 1) 1 (ite (= a 2) 2 (ite (= a 3) 4 8))))
(define-fun min2 ((x Int) (y Int)) Int (ite (<= x y) x y))
(define-fun exhausted ((a Int)) Bool (> a 4))
(define-fun delay ((a Int)) Int (ite (> a 4) 0 (min2 (* 2 (pow2m1 a)) 16)))
(declare-const a Int)
(declare-const b Int)
(assert (>= a 1))
(assert (>= b 1))
(echo "negated claim B1..B5 (expect unsat)")
(assert (not (and
  (<= 0 (delay a)) (<= (delay a) 16)
  (= (exhausted a) (>= a 5))
  (=> (exhausted a) (= (delay a) 0))
  (=> (not (exhausted a)) (>= (delay a) 2))
  (=> (and (< a b) (<= b 4)) (< (delay a) (delay b)))
  (= (+ (delay 1) (delay 2) (delay 3) (delay 4)) 30)
)))
(check-sat)
