; INVARIANT (gi-ratelimit --budget): the wall-clock budget is non-negative, monotone,
;   and expires exactly at the limit.
;     G1  elapsed_s >= 0
;     G2  max_minutes > 0  =>  0 <= remaining_s <= 60 * max_minutes
;     G3  max_minutes > 0  =>  ( expired  <=>  now - started_at >= 60 * max_minutes )
;     G4  max_minutes > 0 and not expired  =>  elapsed_s + remaining_s == 60 * max_minutes
;     G5  max_minutes == 0 =>  not expired (remaining_s is null)
;     G6  monotone in the clock: now <= now2 => remaining_s(now2) <= remaining_s(now)
;         and ( expired(now) => expired(now2) )
;     G7  started_at > now (skewed clock) and max_minutes > 0 => elapsed_s == 0 and not expired
; RELIED ON BY: /auto-pilot's max-runtime stop (docstring lines 61-68).
; STATUS: PROVED (z3: negation unsat).
;
; SOURCE MAPPING (src/shared/scripts/gi-ratelimit.py, budget):
;   elapsed_s = max(0, now - started_at)                  line 325
;   max_minutes == 0 -> remaining None, expired False     lines 326-332
;   remaining_s = max(0, max_minutes * 60 - elapsed_s)    line 333
;   expired = remaining_s == 0                            line 338
;   max_minutes >= 0                                      line 554 (CLI)
; ASSUMPTIONS: max_minutes >= 0 (CLI-enforced, line 554); started_at, now arbitrary integers.
; NOT COVERED: G7 is the documented fail-open direction -- a start stamp in the future never
;   expires the run until the clock passes it; that is by design, not proved "safe".
(set-logic QF_LIA)
(declare-const started Int)
(declare-const now Int)
(declare-const now2 Int)
(declare-const mm Int)
(assert (>= mm 0))
(define-fun max0 ((x Int)) Int (ite (>= x 0) x 0))
(define-fun elapsed ((t Int)) Int (max0 (- t started)))
(define-fun remaining ((t Int)) Int (max0 (- (* 60 mm) (elapsed t))))
(define-fun expired ((t Int)) Bool (ite (= mm 0) false (= (remaining t) 0)))
(echo "negated claim G1..G7 (expect unsat)")
(assert (not (and
  (>= (elapsed now) 0)
  (=> (> mm 0) (and (<= 0 (remaining now)) (<= (remaining now) (* 60 mm))))
  (=> (> mm 0) (= (expired now) (>= (- now started) (* 60 mm))))
  (=> (and (> mm 0) (not (expired now))) (= (+ (elapsed now) (remaining now)) (* 60 mm)))
  (=> (= mm 0) (not (expired now)))
  (=> (<= now now2) (and (<= (remaining now2) (remaining now)) (=> (expired now) (expired now2))))
  (=> (and (> started now) (> mm 0)) (and (= (elapsed now) 0) (not (expired now))))
)))
(check-sat)
