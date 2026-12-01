; INVARIANT (gi-ci-wait wait(), without --once): the wait terminates. It never starts a
;   sleep that would end after the timeout, and it polls at most floor(timeout/interval)+1 times.
;   Induction step proved here, for poll number j >= 1 with elapsed reading e_j:
;     hypothesis  e_j >= (j - 1) * interval
;     sleep taken after poll j  (line 302 guard false)   e_j + interval <= timeout
;     clock assumption                                   e_next >= e_j + interval
;     claim  P1  e_next >= j * interval      (hypothesis for poll j + 1)
;            P2  j * interval <= timeout     (so a poll j+1 exists only if j <= timeout/interval)
;            P3  e_j + interval <= timeout   (the sleep ends inside the budget)
;   Base case: e_1 >= 0 = (1 - 1) * interval, because elapsed = clock() - started (line 270)
;   and the clock is monotonic. Hence polls <= floor(timeout / interval) + 1 and total sleep
;   time = (polls - 1) * interval <= timeout. (The induction itself is the standard one and
;   is not machine-checked in this file -- only its step is.)
; RELIED ON BY: callers that budget one invocation at --timeout seconds (docstring lines 4-7).
; STATUS: PROVED (z3 nonlinear real arithmetic: negation of the step is unsat), under A1-A2.
;
; SOURCE MAPPING (src/shared/scripts/gi-ci-wait.py):
;   elapsed = clock() - started                         line 270
;   if elapsed + interval > timeout: break              lines 302-304
;   sleep(interval)                                     line 309
;   interval >= 1, timeout >= 1                         lines 434-437 (CLI)
; ASSUMPTIONS (not enforced by the code -- they are properties of the injected seams):
;   A1  sleep(interval) returns no earlier than interval seconds later on the same clock
;       (true of time.sleep since Python 3.5; false for an injected test sleep that does
;       not advance the injected clock -- wait() then loops for ever on a pending list).
;   A2  clock() is monotonic non-decreasing (time.monotonic).
; NOT COVERED: the duration of the last gh call. The poll itself is not bounded by this
;   script (run_gh passes no timeout to subprocess.run, gi-gh.py:25), so wall-clock time is
;   timeout + one unbounded gh call; the reported verdict is still "pending" once
;   elapsed >= timeout (line 271).
(set-logic QF_NRA)
(declare-const j Real)
(declare-const interval Real)
(declare-const timeout Real)
(declare-const e_j Real)
(declare-const e_next Real)
(assert (>= j 1.0))
(assert (>= interval 1.0))
(assert (>= timeout 1.0))
(assert (>= e_j (* (- j 1.0) interval)))
(assert (<= (+ e_j interval) timeout))
(assert (>= e_next (+ e_j interval)))
(echo "sanity: premises satisfiable (expect sat)")
(check-sat)
(echo "negated step P1..P3 (expect unsat)")
(assert (not (and
  (>= e_next (* j interval))
  (<= (* j interval) timeout)
  (<= (+ e_j interval) timeout)
)))
(check-sat)
