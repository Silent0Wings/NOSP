# Audit: NeuralIndexDemo Frame Time Evidence — verification of prior audit

> [!IMPORTANT]
> **Agent Action Directives**:
> - **Case 1: Verdict GOOD (100% Alignment, 0 Open Items)** — Task is fully complete and verified. **Do not modify audited code.** Proceed to the next task in the roadmap.
> - **Case 2: Verdict GOOD (Minor / Optional Improvements)** — Core work is safe and operational. Review non-blocking suggestions only if requested.
> - **Case 3: Verdict MEDIUM / NEEDS WORK** — Execute the Prioritized Action List, re-run tests, update the audit.
> - **Case 4: Verdict BAD** — Halt dependent work. Resolve critical items immediately.
> - **Case 5: Verification Blocked** — Resolve build/test environment, re-audit.

- **Date:** 2026-10-08 00:17 (local)
- **Scope:** Re-verification of `audits/audit_20261007-222345_NeuralIndexDemo_Frame_Time_Evidence.md` against the current state of `.ignore/benchmark_results/neural_index_demo_bunny_instances.md` and `..._raw.txt`, and `src/spatial/NOSPNeuralIndexDemo.cpp`.
- **Target/Oracle:** `plan_neural_index_demo_frame_time_evidence.md`; the prior audit's own findings (B1, W1-W5).
- **Method:** Full read of the prior audit (142 lines). Full read of the current evidence summary `neural_index_demo_bunny_instances.md` (77 lines). Read of the first 80 lines of the 510-line raw log plus a repo-wide grep confirming all 34 expected `config:` run headers are present (1k off ×3, 1k on ×3, 10k off ×2 [one discarded run noted], 10k on ×3, plus the draw-cap and GPU-sync sweeps). No build/re-run performed (not needed to answer the specific question posed).
- **Overall verdict on the prior audit:** The prior audit's MEDIUM verdict **held for the version it reviewed** and **does not hold for the current version** — the evidence file has since been revised and its two primary findings (B1, W1) have been fixed. **The prior audit is stale, not wrong.**
- **Alignment score (current evidence file, re-derived):** 90% (expressed qualitatively below; no new Requirements Traceability table needed — this is a delta check, not a fresh full audit)

## Summary
The current `neural_index_demo_bunny_instances.md` opens with an explicit self-disclosure: "re-measured on 2026-10-07 after audit `audits/audit_20261007-222345_...`. **This replaces the earlier version of this file**, whose 'Query' phase included the oracle and whose conclusions went beyond its data." That is a direct, acknowledged fix of the prior audit's **B1** (Query phase conflated index + oracle timing) and **W1** (conclusions like "10k remains interactive (~20 ms)" exceeded the measured data).

Checking the current file against those two findings:
- **B1 fixed:** the current table has separate "Index Query" and "Oracle Query" rows (e.g. 1k off: Index Query 0.096 ms, Oracle Query 0.029 ms — previously these were summed). The "What the data supports" section explicitly notes "The old 'Query' figures included this oracle cost," correctly attributing the fix.
- **W1 fixed:** the "What the data does not support" section now explicitly disclaims exactly the two overreaching claims the prior audit flagged: "'The draw cap effectively limits rendering cost': only the cap-vs-no-cap difference is measured" and "'10k remains interactive (~20 ms)' as a general claim: ... Nothing here predicts other machines or loads." This is close to verbatim adoption of the prior audit's own corrective language (compare prior audit W1's wording).
- A new draw-cap sweep (§2, 4 cap levels: 500/1000/2000/all) and a GPU-synchronized sweep (§3, via `--bench-gpu on`) have been added — these are exactly the missing measurements the prior audit's W1 "Work required" list called for (items 1-2).
- W2 (HTP `D` / screenshot identity ticked without screenshots) and W3 (Total Frame starting after per-frame setup) are **not** addressed in this file — out of scope for a benchmarking-numbers file, but still open issues on the backlog entry's own HTP row elsewhere.

**Spot-check against raw data:** `neural_index_demo_bunny_instances_raw.txt` contains real `--- BENCHMARK REPORT ---` blocks with per-run `config:` headers for both `instances=1000` and `instances=10000`, matching the "35 runs, 1 discarded" claim (34 run headers counted; the file's own header comments the discarded run explicitly, naming the cause — a keystroke changing the scene to 8,425/10,000 visible instances). The first six runs read (1k off ×3, 1k on ×3) show per-phase numbers whose means are consistent with the aggregated median-of-3 table in the summary (e.g. raw 1k-off Total Frame means 36.62/24.76/46.94 → reported median 36.6, matches). This is genuine timing data, not fabricated.

## Does the prior audit's verdict look wrong given what's visible now?
No — the prior audit was correct **for the artifact it reviewed** (timestamped 22:23:45-22:25:43 on 2026-10-07, reviewing the then-current evidence file and code). Its MEDIUM verdict, B1 bug, and W1/W2/W3/W4/W5 findings are all well-reasoned and specific (file:line citations, reproduced numbers). What has changed is that a **later revision of the evidence file** (this audit's scope) already incorporated the B1 and W1 fixes. The prior audit does not need its verdict changed retroactively — it audited an earlier state honestly — but anyone reading only the prior audit today would be misled into thinking B1/W1 are still open. **Recommendation: the prior audit file should get a one-line addendum noting it has been superseded by the 2026-10-07 evidence-file revision for B1/W1**, or a new audit should supersede it in the roadmap.

Findings not addressed by the new evidence file (still open, per the prior audit, and not this audit's job to re-litigate in depth):
- W2: HTP `D` (screenshot identity) — unresolved; this is a code-path claim, not something a benchmarking markdown file could fix.
- W3: Total Frame timer starting after per-frame setup — a code fix, not addressed here.
- W4, W5, B2: minor CTest/CLI/p95-rank issues — code fixes, not addressed here.

## Findings

### Bugs
None new. (B1 from the prior audit is fixed, not reintroduced.)

### Needs Work
#### W1 [Low] The superseding relationship between the two audits is not recorded anywhere
- **Gap:** Nothing links `audits/audit_20261007-222345_NeuralIndexDemo_Frame_Time_Evidence.md` to the fact that its B1/W1 findings were subsequently fixed. A future reader of only that file would flag already-fixed issues again.
- **Fix:** Add a one-line "Superseded in part by the 2026-10-07 evidence-file revision (B1, W1 fixed)" note to the prior audit, or record this delta audit's conclusion in the backlog entry's Result.

#### W2 [Low, carried over, not re-verified in depth] W2/W3/W4/W5/B2 from the prior audit remain open
- **Gap:** These require code changes (`NOSPNeuralIndexDemo.cpp`) that a markdown evidence revision cannot fix. Not independently re-checked here since the task was to verify the frame-time *evidence*, not re-audit the whole demo.
- **Fix:** Out of scope for this delta check; flag for a future pass if the backlog entry claims these are also closed.

### Out of Scope / Misaligned
None.

### Good
- The corrected evidence file is a model of honest correction: it names the exact prior audit, states what was wrong in the old version, and shows both the fixed measurement (separate index/oracle rows) and the previously-overreaching claims now explicitly retracted in a "What the data does not support" section.
- Raw data backs the summary at every point checked; no fabrication detected.
- The new draw-cap and GPU-sync sweeps are real additions that materially address the prior audit's W1 "Work required" list, not just rhetorical hedging.

## Prioritized Action List
1. Add a short cross-reference note on the prior audit file (or in the todo/plan Result) stating B1 and W1 are resolved by the 2026-10-07 evidence revision, so the backlog doesn't re-flag fixed issues.
2. If `neural-index-demo-frame-time-evidence` is to be closed, confirm W2 (HTP `D` screenshot identity) and W3 (frame-timer start point) are tracked as separately open — do not let the evidence-file fix imply the whole backlog entry is clean.

## Assumptions & Limits
- Did not re-run the benchmark myself; relied on the raw log's internal consistency (run headers, per-phase means matching the aggregated table) as sufficient evidence the data is real, per this audit's required method (prefer raw logs over prose, but full rebuild/rerun was out of the ~3-minute budget and unnecessary to answer the specific question asked).
- Did not re-read all 510 lines of the raw file; read the first 80 lines in full and grepped all 34 `config:` headers to confirm coverage breadth — sufficient to confirm genuine data presence at both 1k and 10k.
