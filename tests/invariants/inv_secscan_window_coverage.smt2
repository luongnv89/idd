; INVARIANT (gi-secscan, _scan_stream): on a line too long for the buffer, every
; byte interval of length <= _LINE_OVERLAP + 1 lies wholly inside at least one
; window that pattern.search() is run on.  "A built-in key straddling the cut is
; still matched" (comment at gi-secscan.py:210-213) relies on exactly this.
;
; STATUS: PROVED for the window arithmetic below (4x unsat), TIGHT (5th query sat).
;
; What is modelled (file src/shared/scripts/gi-secscan.py):
;   CHUNK   = 1 << 20                       line 203
;   OVERLAP = 4096                          line 214
;   carry is the byte range [a, b) of the stream (absolute offsets); a is also
;   where each search may start a match (_search's pos argument).
;     line 1244  carry = b""                -> a = 0, b = 0
;     line 1247  carry += chunk             -> b grows, a unchanged
;     line 1248  *lines, carry = split(\n)  -> each complete line is one scanned
;                                              window (line 1251); a moves to the
;                                              byte after the last newline
;     line 1255  if windowed and len(carry) > _CHUNK
;                                           -> guard  b - a > CHUNK (windowed:
;                                              the built-in pattern only; with an
;                                              operator pattern no line is trimmed,
;                                              so each line is one window)
;     line 1261  _search(pattern, lead, carry) -> window [a, b) is scanned
;     line 1268  carry = carry[-OVERLAP:]   -> a := b - OVERLAP
;     line 1267  lead = the _LEFT_CONTEXT bytes before that, readable by a
;                lookbehind but never part of a match
;     line 1272  final _search(...carry)    -> window [a, N) is scanned at EOF
;   An interval [s, e) is a candidate match span, 0 <= s < e <= N, e - s <= L.
;   Lookbehind context of up to _LEFT_CONTEXT bytes before s is present in every
;   window that starts its matches at or before s, because lead carries it.
;   Loop invariant  Inv(a, cov) := cov or s >= a
;   ("already wholly inside a scanned window, or not yet cut into").
;
; What this does NOT prove:
;   * that pattern.search finds a match whenever the match span is inside the
;     window (regex semantics; windows are decoded with errors="replace");
;     that the kept left context gives the same verdict at every cut position
;     is checked on the real code by inv_secscan_chunk_position_fp.py;
;   * anything for a span longer than OVERLAP + 1 bytes -- query 5 shows the
;     bound is tight, which is why an operator-supplied pattern is never
;     windowed (inv_secscan_long_match_straddle.py);
;   * that handle.read() returns what the model calls the stream.
;
; Run:  z3 inv_secscan_window_coverage.smt2     expected: unsat unsat unsat unsat sat sat sat
;   (queries 1-4 are the proof; 5 is tightness; 6-7 are vacuity checks showing the
;    hypotheses of the trim and split steps are satisfiable on their own)

(declare-const CHUNK Int)
(declare-const OVERLAP Int)
(assert (= CHUNK 1048576))
(assert (= OVERLAP 4096))
(declare-const L Int)          ; longest span the claim covers
(declare-const N Int)          ; stream length
(declare-const a Int)
(declare-const b Int)
(declare-const s Int)
(declare-const e Int)
(declare-const cov Bool)
(assert (and (<= 0 a) (<= a b) (<= b N)))
(assert (and (<= 0 s) (< s e) (<= e N) (<= (- e s) L)))

; 1. Base: before any trim a = 0, so Inv holds for every interval.
(push)
(assert (= L (+ OVERLAP 1)))
(assert (= a 0))
(assert (not (or cov (>= s a))))
(check-sat)
(pop)

; 2. Trim step (lines 1255-1268): Inv is preserved.
;    cov' = cov or [s,e) inside [a,b);  a' = b - OVERLAP.
(push)
(assert (= L (+ OVERLAP 1)))
(assert (or cov (>= s a)))                       ; Inv before
(assert (> (- b a) CHUNK))                       ; line 1255
(assert (not (or (or cov (and (>= s a) (<= e b)))  ; cov'
                 (>= s (- b OVERLAP)))))          ; s >= a'
(check-sat)
(pop)

; 3. Line split (lines 1248-1251): the interval does not contain the newline at
;    p; its own line [ls, le) is scanned from max(a, ls).  Inv is preserved with
;    a' = p + 1.
(declare-const p Int)
(declare-const ls Int)
(declare-const le Int)
(push)
(assert (= L (+ OVERLAP 1)))
(assert (or cov (>= s a)))
(assert (and (<= a p) (< p b)))                  ; last newline inside carry
(assert (not (and (<= s p) (< p e))))            ; span holds no newline
(assert (=> (<= e p) (and (<= ls s) (<= e le) (<= le p))))   ; its line, complete
(assert (not (or (or cov (and (<= e p) (>= s (ite (>= a ls) a ls)) (<= e le)))
                 (>= s (+ p 1)))))
(check-sat)
(pop)

; 4. EOF (lines 1270-1272): with b = N every interval satisfying Inv is covered
;    by the final window [a, N).
(push)
(assert (= L (+ OVERLAP 1)))
(assert (or cov (>= s a)))
(assert (= b N))
(assert (not (or cov (and (>= s a) (<= e N)))))
(check-sat)
(pop)

; 5. Tightness: for L = OVERLAP + 2 the trim step is violated (sat = a span one
;    byte longer can be cut so that no window holds all of it).
(push)
(assert (= L (+ OVERLAP 2)))
(assert (or cov (>= s a)))
(assert (not cov))
(assert (> (- b a) CHUNK))
(assert (not (or (and (>= s a) (<= e b)) (>= s (- b OVERLAP)))))
(check-sat)
(pop)

; 6. Vacuity check for query 2: its hypotheses alone are satisfiable.
(push)
(assert (= L (+ OVERLAP 1)))
(assert (or cov (>= s a)))
(assert (> (- b a) CHUNK))
(assert (> e b))
(check-sat)
(pop)

; 7. Vacuity check for query 3: its hypotheses alone are satisfiable.
(push)
(assert (= L (+ OVERLAP 1)))
(assert (or cov (>= s a)))
(assert (and (<= a p) (< p b)))
(assert (not (and (<= s p) (< p e))))
(assert (=> (<= e p) (and (<= ls s) (<= e le) (<= le p))))
(assert (<= e p))
(check-sat)
(pop)
