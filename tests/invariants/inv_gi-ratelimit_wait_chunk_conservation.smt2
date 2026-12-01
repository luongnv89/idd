; INVARIANT (gi-ratelimit --wait): one chunk of a pause is bounded, conserves the
;   remaining time, never overshoots --until or --deadline, and always makes progress.
;     W1  0 <= waited_s <= chunk_s
;     W2  waited_s + remaining_s' == max(0, until - now)        (conservation)
;     W3  remaining_s' >= 0
;     W4  done  <=>  remaining_s' == 0
;     W5  slept and deadline > 0  =>  now + waited_s <= deadline (never sleeps past the budget)
;     W6  now + waited_s <= max(until, now)                      (never sleeps past --until)
;     W7  not done and waited_s == 0  =>  deadline > 0 and now + min(chunk_s, remaining) > deadline
;         not done and slept          =>  waited_s >= 1 and remaining_s' < remaining
;     W8  chaining: a next call at now' = now + waited_s computes max(0, until - now') == remaining_s'
;   Corollary (by induction over W2/W7/W8, NOT machine-checked here): a caller that loops
;   until done, with the clock advancing by exactly waited_s per call, sleeps a total of
;   exactly max(0, until - now0) in at most ceil(that / chunk_s) calls.
; RELIED ON BY: the chunked pause loop of /auto-pilot, which refreshes the run-lock
;   heartbeat between chunks (docstring lines 41-50 of src/shared/scripts/gi-ratelimit.py).
; STATUS: PROVED (z3: the negation of W1..W8 is unsat).
;
; SOURCE MAPPING (src/shared/scripts/gi-ratelimit.py, wait_chunk):
;   rem   = max(0, until - now)                  line 269
;   case0 rem == 0 -> waited 0, left 0, done      lines 270-271
;   chunk = min(chunk_s, rem)                     line 273
;   case1 deadline > 0 and now + chunk > deadline -> waited 0, remaining_s rem, done False   lines 277-283
;   case2 sleep(chunk); left = max(0, rem - chunk); waited chunk; done = (left == 0)         lines 285-299
;   chunk_s >= 1                                  line 541 (CLI rejects --chunk-s < 1)
; ASSUMPTIONS: until, now, deadline arbitrary integers; chunk_s >= 1 (enforced at line 541
;   for the CLI only: wait_chunk() called in-process with chunk_s <= 0 is outside this proof).
; NOT COVERED: real sleep drift (the function reports the chunk it asked for, not a second
;   clock read, lines 293-296), a sleep interrupted by a signal, and time.sleep raising
;   OverflowError for a chunk beyond C time_t (see inv_gi-ratelimit_exit_code_contract.py).
(set-logic QF_LIA)
(declare-const until Int)
(declare-const now Int)
(declare-const deadline Int)
(declare-const chunk_s Int)
(assert (>= chunk_s 1))
(define-fun max0 ((x Int)) Int (ite (>= x 0) x 0))
(define-fun rem () Int (max0 (- until now)))
(define-fun chunk () Int (ite (<= chunk_s rem) chunk_s rem))
(define-fun case0 () Bool (= rem 0))
(define-fun case1 () Bool (and (not case0) (> deadline 0) (> (+ now chunk) deadline)))
(define-fun slept () Bool (and (not case0) (not case1)))
(define-fun waited () Int (ite slept chunk 0))
(define-fun left () Int (ite case0 0 (ite case1 rem (max0 (- rem chunk)))))
(define-fun done () Bool (ite case0 true (ite case1 false (= (max0 (- rem chunk)) 0))))
(echo "sanity: a sleeping, not-yet-done chunk is satisfiable (expect sat)")
(push)
(assert (and slept (not done)))
(check-sat)
(pop)
(echo "negated claim W1..W8 (expect unsat)")
(assert (not (and
  (<= 0 waited) (<= waited chunk_s)
  (= (+ waited left) rem)
  (>= left 0)
  (= done (= left 0))
  (=> (and slept (> deadline 0)) (<= (+ now waited) deadline))
  (<= (+ now waited) (ite (>= until now) until now))
  (=> (and (not done) (= waited 0)) (and (> deadline 0) (> (+ now chunk) deadline)))
  (=> (and (not done) slept) (and (>= waited 1) (< left rem)))
  (= (max0 (- until (+ now waited))) left)
)))
(check-sat)
