; INVARIANT (gi-criteria, decide): a row is reported `pass` only when the judge
; returned exactly one row for that criterion, with status "pass", readable, not
; deferred, and evidence that is a green test or an observed command AT HEAD.
; "This script ... never turns a row into pass" (gi-criteria.py:37-38); the Merge
; floor in /issue-pr-review relies on it.
;
; STATUS: PROVED for the branch structure (unsat).  Each Bool below is one Python
; condition; the transcription is cross-checked against the real decide() for
; every assignment by inv_criteria_no_upgrade_modelcheck.py.
;
; Mapping (file src/shared/scripts/gi-criteria.py):
;   deferred_n   n in deferred                                   line 180
;   one_row      len(found) == 1                                 line 182
;   st_pass      status == "pass"                                lines 190, 199
;   unreadable   _unreadable(row)                                line 190
;   st_known     status in STATUSES                              line 196 (STATUSES line 70)
;   ev_dict      isinstance(evidence, dict)                      line 97
;   kind_test    kind == "test"                                  line 100
;   kind_cmd     kind == "command"                               line 105
;   name_ok      _text(evidence, "name") != ""                   line 101
;   exit0        _int(evidence.get("exit")) == 0                 line 103
;   cmd_ok       _text(evidence, "command") != ""                line 106
;   out_ok       _text(evidence, "output") != ""                 line 108
;   sha_eq       _text(evidence, "sha") == head                  lines 112-113
;   gap_none     evidence_gap(...) is None                       lines 95-115
;   out_pass     out["status"] == "pass"                         lines 180-204
;
; NOT proved here: what the atoms mean (_text strips, so " <head> " equals head;
; any non-blank name/command/output is accepted; nobody re-runs the evidence),
; and that head itself is a real commit (see inv_criteria_head_fullmatch.py).
;
; Run:  z3 inv_criteria_no_upgrade.smt2        expected: sat unsat   (the first query is a vacuity check: a pass row is reachable)

(declare-const deferred_n Bool)
(declare-const one_row Bool)
(declare-const st_pass Bool)
(declare-const unreadable Bool)
(declare-const st_known Bool)
(declare-const ev_dict Bool)
(declare-const kind_test Bool)
(declare-const kind_cmd Bool)
(declare-const name_ok Bool)
(declare-const exit0 Bool)
(declare-const cmd_ok Bool)
(declare-const out_ok Bool)
(declare-const sha_eq Bool)

(assert (=> st_pass st_known))                 ; "pass" is in STATUSES (line 70)
(assert (not (and kind_test kind_cmd)))        ; one value cannot equal both

(define-fun gap_none () Bool
  (and ev_dict                                             ; line 97
       (or (and kind_test name_ok exit0)                   ; lines 100-104
           (and (not kind_test) kind_cmd cmd_ok out_ok))   ; lines 105-109
       sha_eq))                                            ; lines 112-115

(define-fun out_pass () Bool
  (ite deferred_n false                                    ; line 180-181
  (ite (not one_row) false                                 ; line 182-185
  (ite (and st_pass unreadable) false                      ; line 190-195
  (ite (not st_known) false                                ; line 196-198
  (ite (and st_pass (not gap_none)) false                  ; line 199-202
       st_pass))))))                                       ; line 203-204

(define-fun spec () Bool
  (and (not deferred_n) one_row st_pass (not unreadable) ev_dict sha_eq
       (or (and kind_test name_ok exit0) (and kind_cmd cmd_ok out_ok))))

(push)
(assert out_pass)
(check-sat)
(pop)

(assert (and out_pass (not spec)))
(check-sat)
