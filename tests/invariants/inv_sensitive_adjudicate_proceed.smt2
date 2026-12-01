; INVARIANT (gi-sensitive, adjudicate): for a ledger of ANY length the verdict is
; "proceed" only when (a) there is at least one probe, (b) every probe is
; falsifiable and is either a pre probe that held or a post probe with no
; result, (c) at least one pre probe held, (d) an independent challenge is
; recorded, (e) every blocker is closed one of the two documented ways, and a
; probe citation names a probe that held.  Also: a falsified pre probe never
; yields "proceed", and "replan" happens exactly when one is falsified and
; replanned is false.  /issue-resolver's sensitive-change gate reads the verdict.
;
; STATUS: PROVED for the control flow transcribed below (3x unsat), for unbounded
; probe and blocker lists.  The transcription is cross-checked against the real
; adjudicate() on 0-2 probes x 0-2 blockers by
; inv_sensitive_adjudicate_modelcheck.py.
;
; Mapping (file src/shared/scripts/gi-sensitive.py):
;   n, m            len(probes), len(blockers)                   lines 435, 441-450
;   miss(i)         probe i lacks assumption/command/expect/falsified_if   line 464
;   ph(i)           0 = "pre", 1 = "post", 2 = anything else     lines 467-470
;   rs(i)           0 = "held", 1 = "falsified", 2 = None, 3 = else   lines 468-472
;   pprob(i)        a problem is appended for probe i            lines 466, 470, 472, 479, 486
;   fals(i)         falsified.append                             lines 481-482
;   heldp(i)        held.add                                     lines 483-484
;   no_chal         challenge is None  (then blockers == [])     lines 440-442, 491
;   indep           challenge["independent"] is True             line 493
;   dp(j)           0 = "amended", 1 = "rebutted", 2 = else      lines 499-503
;   cleared(j)      rechallenge == "cleared"                     line 502
;   reason(j)       rebuttal is a dict with a non-blank reason   line 505
;   pcite(j), cid(j)   citation is probe:<id>, and that id       lines 411-413
;   pid(i)          the probe's id (or "#<index>")               line 463
;   fcite(j)        citation_holds() via the path:line branch    lines 414-428
;   problems        problems != []                               lines 460-494
;   open            open_blockers != []                          lines 496-508
;   verdict         0 proceed, 1 replan, 2 stop                  lines 510-516
;
; NOT proved here: that a held probe was really run, that a cited line is
; relevant (fcite is uninterpreted; see inv_sensitive_citation_confined.py for
; an escape), nor exit-code behaviour (inv_sensitive_exit_never_1.py).
;
; Run:  z3 inv_sensitive_adjudicate_proceed.smt2     expected: unsat unsat unsat sat sat
;   (queries 4-5 are vacuity checks: "proceed" and "replan" are both reachable)

(declare-const n Int)
(declare-const m Int)
(assert (>= n 0))
(assert (>= m 0))
(declare-fun miss (Int) Bool)
(declare-fun ph (Int) Int)
(declare-fun rs (Int) Int)
(declare-fun pid (Int) Int)
(declare-const no_chal Bool)
(declare-const indep Bool)
(declare-const replanned Bool)
(declare-fun dp (Int) Int)
(declare-fun cleared (Int) Bool)
(declare-fun reason (Int) Bool)
(declare-fun pcite (Int) Bool)
(declare-fun cid (Int) Int)
(declare-fun fcite (Int) Bool)
(assert (=> no_chal (= m 0)))                              ; line 441

(define-fun pprob ((i Int)) Bool
  (or (miss i)                                             ; line 465-466
      (not (or (= (ph i) 0) (= (ph i) 1)))                 ; line 469-470
      (not (or (= (rs i) 0) (= (rs i) 1) (= (rs i) 2)))    ; line 471-472
      (and (= (ph i) 1) (not (= (rs i) 2)))                ; line 478-479
      (and (= (ph i) 0) (= (rs i) 2))))                    ; line 485-486
(define-fun fals ((i Int)) Bool (and (= (ph i) 0) (= (rs i) 1)))
(define-fun heldp ((i Int)) Bool (and (= (ph i) 0) (= (rs i) 0) (not (miss i))))

(define-fun cite_ok ((j Int)) Bool
  (ite (pcite j)
       (exists ((i Int)) (and (<= 0 i) (< i n) (= (pid i) (cid j)) (heldp i)))  ; line 413
       (fcite j)))                                                              ; lines 414-428
(define-fun closed ((j Int)) Bool
  (or (and (= (dp j) 0) (cleared j))                       ; line 501-502
      (and (= (dp j) 1) (reason j) (cite_ok j))))          ; line 503-506

(define-fun problems () Bool
  (or (= n 0)                                                                   ; line 460
      (exists ((i Int)) (and (<= 0 i) (< i n) (pprob i)))
      (and (> n 0)                                                              ; line 488
           (not (exists ((i Int)) (and (<= 0 i) (< i n) (= (ph i) 0)
                                       (or (= (rs i) 0) (= (rs i) 1))))))
      no_chal                                                                   ; line 491
      (and (not no_chal) (not indep))))                                         ; line 493
(define-fun open () Bool (exists ((j Int)) (and (<= 0 j) (< j m) (not (closed j)))))
(define-fun falsified () Bool (exists ((i Int)) (and (<= 0 i) (< i n) (fals i))))
(define-fun verdict () Int
  (ite falsified (ite replanned 2 1)                       ; line 510-512
  (ite (or problems open) 2 0)))                           ; line 513-516

(define-fun spec () Bool
  (and (>= n 1) (not no_chal) indep
       (forall ((i Int)) (=> (and (<= 0 i) (< i n))
            (and (not (miss i))
                 (or (and (= (ph i) 0) (= (rs i) 0))
                     (and (= (ph i) 1) (= (rs i) 2))))))
       (exists ((i Int)) (and (<= 0 i) (< i n) (= (ph i) 0) (= (rs i) 0)))
       (forall ((j Int)) (=> (and (<= 0 j) (< j m))
            (or (and (= (dp j) 0) (cleared j))
                (and (= (dp j) 1) (reason j)
                     (ite (pcite j)
                          (exists ((i Int)) (and (<= 0 i) (< i n) (= (pid i) (cid j))
                                                 (= (ph i) 0) (= (rs i) 0)))
                          (fcite j))))))))

; 1. proceed  ==>  spec
(push)
(assert (and (= verdict 0) (not spec)))
(check-sat)
(pop)
; 2. a falsified pre probe never proceeds
(push)
(assert (and falsified (= verdict 0)))
(check-sat)
(pop)
; 3. replan  <==>  falsified and not replanned
(push)
(assert (not (= (= verdict 1) (and falsified (not replanned)))))
(check-sat)
(pop)
; 4. vacuity: proceed is reachable (one held pre probe, independent challenge, no blockers)
(push)
(assert (and (= n 1) (= m 0) (= (ph 0) 0) (= (rs 0) 0) (not (miss 0)) (not no_chal) indep))
(assert (= verdict 0))
(check-sat)
(pop)
; 5. vacuity: replan is reachable
(push)
(assert (and (= n 1) (= m 0) (= (ph 0) 0) (= (rs 0) 1) (not replanned)))
(assert (= verdict 1))
(check-sat)
(pop)
