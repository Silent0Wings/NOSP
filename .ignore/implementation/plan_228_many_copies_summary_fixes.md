# Plan: idea 228, idea 209's summary re-scored (two of its four known defects)

Owner's low-priority entry of 2026-11-26 (todo and queue id `idea-209-fixes`), built in the swarm of 2026-11-29.

## Why
Idea 209 (a graduated winner, never edited) has four known defects that do not change its verdict. Two are in its
summary only: the "faster on N of 27 paths" line prints 0 (the summary looks up an arm named `live`; the rows name
it `live_frustum`), and no hole count is reported for the tables arm. The other two (mixed-scene parity, separate
network calls) were closed by winners 211, 212 and 213.

## What is run
An untimed re-score of idea 209's recorded timing rows, read by path and pinned by sha256 (162 timing files, the
state file, the summary, the holes files). Nothing is timed, trained or re-run.

## Gate
Not a win. PASS means only that, on every scene size, the re-score reproduces idea 209's recorded per-seed median
frame-time ratios within 0.0001 before the corrected counts are printed. A path counts only when all three seed
models have it and every value is a number (main session's guard).

## Not covered
The tables arm's hole count is not in the recorded rows; the flow prints "not recorded" and the README says what a
new run would need. The mixed scene is not re-scored.

## Time
About 2 minutes. No inference.
