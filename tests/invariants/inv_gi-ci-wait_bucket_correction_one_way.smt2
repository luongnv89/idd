; INVARIANT (gi-ci-wait effective_bucket): the terminal-state correction is one-way.
;     E1  effective in TERMINAL_OK  =>  gh's own bucket (lowercased) in TERMINAL_OK
;         (nothing is ever promoted toward "pass")
;     E2  gh's bucket in TERMINAL_OK or TERMINAL_BAD  =>  effective == gh's bucket
;     E3  effective != gh's bucket  =>  effective == "fail" and the state is
;         STARTUP_FAILURE or STALE and gh's bucket was not a modelled one
; RELIED ON BY: classify() (lines 204-220) -- a check contributes to verdict "pass" only
;   when its effective bucket is in TERMINAL_OK, so E1 is what keeps an unmodelled or
;   pending check from being read as green.
; STATUS: PROVED for every pair of strings (z3 string theory: negation unsat).
;
; SOURCE MAPPING (src/shared/scripts/gi-ci-wait.py):
;   TERMINAL_OK = {"pass", "skipping"}                      line 115
;   TERMINAL_BAD = {"fail", "cancel"}                       line 116
;   TERMINAL_BAD_STATES = {"STARTUP_FAILURE", "STALE"}      line 123
;   b := str(check.get("bucket") or "pending").lower()      line 196
;   if b in TERMINAL_OK or b in TERMINAL_BAD: return b       lines 197-198
;   s := str(check.get("state") or "").upper()              line 199
;   if s in TERMINAL_BAD_STATES: return "fail"              lines 199-200
;   return b                                                line 201
;   b and s are modelled as arbitrary strings: the claim is about the already-lowercased
;   bucket and already-uppercased state, whatever JSON value produced them.
; NOT COVERED: whether gh's own bucket is right, case folding itself (str.lower/upper are
;   not modelled), and the set constants, which are re-typed here from lines 115-123 --
;   inv_gi-ci-wait_trace_properties.py asserts the live constants equal these literals.
(set-logic QF_S)
(declare-const b String)
(declare-const s String)
(define-fun ok ((x String)) Bool (or (= x "pass") (= x "skipping")))
(define-fun bad ((x String)) Bool (or (= x "fail") (= x "cancel")))
(define-fun badstate ((x String)) Bool (or (= x "STARTUP_FAILURE") (= x "STALE")))
(define-fun eff () String (ite (or (ok b) (bad b)) b (ite (badstate s) "fail" b)))
(echo "sanity: a corrected check exists (expect sat)")
(push)
(assert (not (= eff b)))
(check-sat)
(pop)
(echo "negated claim E1..E3 (expect unsat)")
(assert (not (and
  (=> (ok eff) (ok b))
  (=> (or (ok b) (bad b)) (= eff b))
  (=> (not (= eff b)) (and (= eff "fail") (badstate s) (not (ok b)) (not (bad b))))
)))
(check-sat)
