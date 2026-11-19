# Failure audit flow (owner item 76, 2026-11-17)

Goal: know WHY each idea fails (or passes with warning signs), so that the owner can decide when to DROP an idea and
when to REITERATE it.

## 1. Automatic report (every run, seconds, no agents)

`tools/runq/failure_audit.py <idea> [--mode full|quick]` reads only the run's own records (`verdict.json`,
`state.json`) and writes `failure_audit.md` / `failure_audit.json` next to them:

- where the run's time went (stage seconds by category: training, data / inputs, build / structure / search,
  inference, timed work, scoring);
- flags: the learned path used 0 % or one path 100 %; a threshold / angle of 0; metrics identical across seeds; a
  win that is gone once the decision cost is counted (`counted_loss`, inference); even the near-free table path
  slower in measured time (`count_vs_time`, gate / baseline); small headroom (oracle gain < 3 %); a degenerate
  network; pin / provenance stops;
- a first guess of the cause (never a decision) and `needs_agent_audit` (FAIL, INCOMPLETE, BLOCKED, or any flag).

`tools/runq/lanes.py` runs it after every full run, and after a quick run that blocks the idea. When
`needs_agent_audit` is true it writes `tools/runq/state/AUDIT_PENDING.json` and lane A waits (between runs, never
during a timed run) until the main session deletes the file. `--no-audit-pause` writes the report only.

## 2. Agent audit (read-only, while lane A waits)

One read-only agent per idea (no edits, no runs, no builds; repo-scoped searches only). Its brief:

1. Read the idea's `failure_audit.md`, `verdict.json`, gate summary and README card; then its flow, core scripts and
   C++ tool.
2. Name the cause from: inference, search, traversal, complexity (Big-O), training_data, gate_baseline,
   harness_bug, no_headroom, external, other. Back each with file:line and the recorded numbers.
3. Check the hot paths: loops over views / rays / nodes in Python, O(n^2) distance matrices, per-call inference
   (CPU vs GPU, batching, ORT thread count, native C++ path), missing caches / tables, fallbacks that never or
   always fire, thresholds that come out degenerate, a baseline that is weaker or stronger than the gate assumes,
   count-based gates against measured time.
4. Estimate: with the cause fixed, could the gate pass? Use the recorded headroom (oracle / ceiling) and the time
   split; say what number would have to change and by how much.
5. Decision: DROP (no headroom, or fails even at zero inference / decision cost), REITERATE (a bug or a fixable
   cost, and the estimate reaches the gate; name the change), or RE-RUN ONLY (spoiled by something outside the
   idea). Under 400 words; table of findings with file:line.

## 3. Recording

The main session writes the cause and decision into the idea's catalog note and the todo (a REITERATE becomes a
todo entry with the named change; a DROP gets a one-line reason), then deletes the pending file so the queue goes on.
Past near misses (66, 102, 65, 67, 04, 21, 46, 76, 74, 73, 41, 42, 58, 120) get the same agent audit at the end of
the 2026-11-17 queue (owner choice).
