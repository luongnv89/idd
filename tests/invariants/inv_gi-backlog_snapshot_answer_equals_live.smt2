; INVARIANT (gi-backlog load()): an answer served from the shared snapshot is the answer a
;   live fetch made at snapshot time would have given for THIS caller's limit:
;     K1  number of rows returned is the same
;     K2  the "truncated" flag is the same
;   whenever freshness rule (c) holds:  limit + 1 <= fetch_limit  or  row_count < fetch_limit.
;   (Rows are prefixes of one ordered backlog in both cases, so equal counts mean equal rows
;   -- see A2.)  Also shown: rule (c) is NECESSARY -- without it a mismatch exists (sat).
; RELIED ON BY: /issue-triage and gi-dup-score --snapshot, which read "truncated" to decide
;   whether the scan covered the whole backlog (scan_truncated).
; STATUS: PROVED (z3: negation unsat) under A1-A3.
;
; SOURCE MAPPING (src/shared/scripts/gi-backlog.py):
;   rule (c)                      line 194   limit + 1 <= meta["fetch_limit"] or meta["row_count"] < meta["fetch_limit"]
;   snapshot written with         lines 260-271  issues = fetch(limit0 + 1); fetch_limit = limit0 + 1; row_count = len(issues)
;   answer from any source        lines 272-273  rows = issues[:limit]; truncated = len(issues) > limit
;   limit >= 1                    line 238
;   read_snapshot enforces row_count == len(issues)                         line 173
; ASSUMPTIONS (not enforced by the code):
;   A1  gh returned exactly min(requested, N) rows for a backlog of N open issues, i.e.
;       row_count == min(fetch_limit, N).  (fetch() also drops non-object rows, line 137;
;       gh never emits any.)
;   A2  gh lists the backlog in one stable order, so both answers are prefixes of it.
;   A3  the snapshot file was written by write_snapshot (fetch_limit >= 2). A hand-edited
;       file with a false fetch_limit/row_count pair is outside this proof.
; NOT COVERED: staleness itself -- within the TTL the snapshot can differ from the live
;   backlog (issues opened/closed since); rules (a), (b), (d); projection to fields.
(set-logic QF_LIA)
(declare-const N Int)        ; open issues at snapshot time
(declare-const L Int)        ; meta.fetch_limit
(declare-const lim Int)      ; this caller's --limit
(define-fun min2 ((x Int) (y Int)) Int (ite (<= x y) x y))
(define-fun row_count () Int (min2 L N))
(assert (>= N 0))
(assert (>= L 2))
(assert (>= lim 1))
(define-fun rule_c () Bool (or (<= (+ lim 1) L) (< row_count L)))
(define-fun snap_rows () Int (min2 lim row_count))
(define-fun snap_trunc () Bool (> row_count lim))
(define-fun live_len () Int (min2 (+ lim 1) N))
(define-fun live_rows () Int (min2 lim live_len))
(define-fun live_trunc () Bool (> live_len lim))
(echo "sanity: rule (c) is necessary -- without it a mismatch exists (expect sat)")
(push)
(assert (not rule_c))
(assert (not (and (= snap_rows live_rows) (= snap_trunc live_trunc))))
(check-sat)
(pop)
(echo "negated claim K1,K2 under rule (c) (expect unsat)")
(assert rule_c)
(assert (not (and (= snap_rows live_rows) (= snap_trunc live_trunc))))
(check-sat)
