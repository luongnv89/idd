; INVARIANT (gi-state.py lock_status): the stale/held verdict never retires a lock it has no
; ground to retire, for EVERY age and ttl (unbounded integers):
;   A. an ownerless lock (pid unknown) with no readable timestamp is never stale (only --force);
;   B. a lock whose owner is not known-dead-on-this-host and that is unaged or younger than the
;      ttl is never stale -- in particular a live known owner within the ttl is held;
;   C. a lock taken on another host is never retired by the dead-pid rule;
;   D. reason "ttl" implies a readable timestamp and age >= ttl;
;   E. reason "dead-pid" implies same host, a known pid, and that pid not alive.
; RELIED ON AT: src/shared/scripts/gi-state.py:978-1014; callers :1200, :1409, :1484, :1498.
; STATUS: PROVED -- z3 answers unsat for the negation of (A and B and C and D and E).
; RUN: z3 inv_state_lock_status_rules.smt2      -> unsat
;
; MAPPING (file src/shared/scripts/gi-state.py):
;   age_none      : line 982-984 -- age stays None unless BOTH timestamps parse
;   age >= 0      : line 984     -- age = max(0, int(...))            [asserted as age_nonneg]
;   ttl >= 0      : line 1694-1696 -- main() refuses --ttl < 0        [asserted as ttl_nonneg]
;   same_host     : line 985
;   known         : line 994     -- _pid_known(lock.get("pid")), lines 309-315
;   alive         : line 995     -- _pid_alive(pid) if known else None; modelled as a free Bool
;                                   that is only read under "known" (line 996)
;   dead_here     : line 996     -- same_host and known and not alive
;   reason        : lines 997-1007 -- 0 = None, 1 = "ttl", 2 = "dead-pid"
;   stale         : line 1012    -- reason is not None
;
; ASSUMPTIONS: ttl >= 0 is enforced only by main(); _legacy_owner_live (line 1200) and any
;   importer can pass a negative ttl -- with one, D still holds but "age < ttl" is unsatisfiable
;   so B says nothing.  The proof is about the decision table only.
; NOT COVERED: whether age/known/alive/same_host are MEASURED correctly (timestamp parsing,
;   os.kill semantics, pid reuse, hostname collisions, clock skew: a future heartbeat clamps to
;   age 0 and so is never ttl-stale).  Deliberately NOT a theorem (z3 finds a model): "a live
;   known owner on this host is never stale" -- age >= ttl retires it regardless (line 1002
;   precedes line 1004); the heartbeat refresh on --update --pid is what keeps a live run young.
(set-logic ALL)
(declare-const age_none Bool)
(declare-const age Int)
(declare-const ttl Int)
(declare-const same_host Bool)
(declare-const known Bool)
(declare-const alive Bool)

(assert (! (>= ttl 0) :named ttl_nonneg))
(assert (! (=> (not age_none) (>= age 0)) :named age_nonneg))

(define-fun dead_here () Bool (and same_host known (not alive)))
(define-fun reason () Int
  (ite age_none
       (ite dead_here 2 0)
       (ite (>= age ttl) 1 (ite dead_here 2 0))))
(define-fun stale () Bool (not (= reason 0)))

(define-fun claim_A () Bool (=> (and (not known) age_none) (not stale)))
(define-fun claim_B () Bool (=> (and (not dead_here) (or age_none (< age ttl))) (not stale)))
(define-fun claim_C () Bool (=> (and (not same_host) (or age_none (< age ttl))) (not stale)))
(define-fun claim_D () Bool (=> (= reason 1) (and (not age_none) (>= age ttl))))
(define-fun claim_E () Bool (=> (= reason 2) (and same_host known (not alive))))

(assert (not (and claim_A claim_B claim_C claim_D claim_E)))
(check-sat)
