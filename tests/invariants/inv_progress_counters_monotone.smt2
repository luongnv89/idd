; INVARIANT (gi-progress.py _merge): "Monotone on every write, re-walks included: qa.cycle and the
; reviewer's cycle never decrease" -- for EVERY pair of non-negative integers (unbounded):
;   R. reviewer: an accepted --write leaves stored cycle >= the previously stored cycle;
;   Q. resolver: an accepted --write leaves stored qa.cycle an integer >= the previously stored
;      qa.cycle, whether or not the patch's qa object names "cycle".
; RELIED ON AT: src/shared/scripts/gi-progress.py:697-706 (qa merge), :713-716 (cycle).
; STATUS: PROVED -- z3 answers unsat for the negation of (R and Q).
; RUN: z3 inv_progress_counters_monotone.smt2     -> unsat
;
; MAPPING (file src/shared/scripts/gi-progress.py):
;   r_old_int, r_old : line 714  _is_int(out.get("cycle")) -- the stored cycle is an int >= 0
;                      (line 391-392: _is_int has minimum 0 and excludes bool)
;   r_v >= 0         : line 620-621  validate_patch refuses a non-int or negative patch cycle
;   r_refused        : line 714-715  _is_int(old) and value < old  -> InvalidInput
;   r_new            : line 716      out["cycle"] = value
;   q_old_int, q_old : line 700      _is_int(old.get("cycle"))
;   q_has, q_v >= 0  : line 546-547  "cycle" in value requires an int >= 0
;   q_new            : line 699      new = {**old, **value}: the patch value when the patch
;                                    names cycle, else the stored one (present, since q_old_int)
;   q_refused        : line 700-701  _is_int(old) and new.get("cycle", 0) < old
;   stored qa.cycle  : line 706      out["qa"] = new
;
; ASSUMPTIONS: the stored record passed screen() on load, so a stored cycle is an int >= 0 or
;   absent (line 778 re-runs validate_patch on the record's content).  When the stored cycle is
;   absent there is nothing to be monotone against and both claims are vacuous.
; NOT COVERED: --start replaces the record, so both counters restart at whatever the patch
;   says (by design, line 29-31 of the docstring).  qa.premise_ledger's grow-only rule is a
;   separate claim and is REFUTED in inv_progress_ledger_prefix_equality.py.
(set-logic ALL)
; --- reviewer cycle
(declare-const r_old_int Bool)
(declare-const r_old Int)
(declare-const r_v Int)
(assert (=> r_old_int (>= r_old 0)))
(assert (>= r_v 0))
(define-fun r_refused () Bool (and r_old_int (< r_v r_old)))
(define-fun r_new () Int r_v)
(define-fun claim_R () Bool (=> (and r_old_int (not r_refused)) (>= r_new r_old)))
; --- resolver qa.cycle
(declare-const q_old_int Bool)
(declare-const q_old Int)
(declare-const q_has Bool)
(declare-const q_v Int)
(assert (=> q_old_int (>= q_old 0)))
(assert (=> q_has (>= q_v 0)))
(define-fun q_new () Int (ite q_has q_v q_old))
(define-fun q_refused () Bool (and q_old_int (< q_new q_old)))
(define-fun claim_Q () Bool (=> (and q_old_int (not q_refused)) (and (>= q_new q_old) (>= q_new 0))))

(assert (not (and claim_R claim_Q)))
(check-sat)
