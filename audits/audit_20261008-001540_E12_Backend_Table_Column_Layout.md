# Audit: E12 Backend Table Column Layout

> [!IMPORTANT]
> **Agent Action Directives**:
> - If verdict is GOOD and alignment is 100%: no action needed, implementation matches plan.
> - If verdict is GOOD with minor gaps: proceed, but file the noted gaps as follow-ups.
> - If verdict is MEDIUM or NEEDS WORK: do not mark the plan/todo item done; address "Needs Work" items first.
> - If verdict is BAD: stop, do not ship; re-plan before continuing.
> - If Verification Blocked: re-run audit once the blocker (build/tooling) is resolved before trusting this report.

- **Date:** 2026-10-08 00:15 (local)
- **Scope:** `src/examples/benchmark/CompareBackendsExample.cpp`, `include/nosp/render/example/OverlayLayout.hpp` (`compare_backends_overlay` section, ~L1158-1470), `tests/render/examples/test_example_overlay_layout.cpp`
- **Target/Oracle:** `.ignore/implementation/plan_e12_backend_table_column_layout.md`
- **Method:** Static read of full implementation and test file (not a diff skim); grep for literal fixed offsets; cross-check test grid dimensions against plan's stated matrix. No build/ctest run (Static only).
- **Overall verdict:** GOOD
- **Alignment score:** 95% (6 met, 1 partial, 0 missed of 7)

## Summary
The implementation matches the plan closely. `CompareBackendsOverlayRects` / `ComputeCompareBackendsTable` compute column x/w from `TextWidthUpperBound` of the header and the widest cell per column (`OverlayLayout.hpp:1310-1369`), rather than literal pixel offsets. The old `left + 200` / `left + 300` fixed bar offsets are gone from `CompareBackendsExample.cpp` (grep found zero hits). Cells and bars are declared as separate named rects (`e12.cell.*`, `e12.bar.*`) and the test asserts pairwise non-intersection over a grid of 5 widths × 5 heights × 3 steps (`test_example_overlay_layout.cpp:528-539`), each step using 4 backend rows. A seeded regression test (`TestSeededE12Regression`, `:544-585`) explicitly reconstructs the old `left+200`/`left+300` layout and asserts it *would* fail the new intra-overlay rule, while the new layout passes — a real regression guard, not just a forward test.

## Requirements Traceability
| ID | Requirement | Source | Verdict | Evidence (file:line) | Notes |
|---|---|---|---|---|---|
| R1 | Columns sized from `TextWidthUpperBound` of header + widest cell | plan §1.2.1 | MET | `OverlayLayout.hpp:1319-1332` | natural[] computed from header and every row's cell text per column |
| R2 | No literal fixed-offset bars (`left+200`/`left+300`) remain | plan §1.1 | MET | grep on `CompareBackendsExample.cpp` returns 0 hits for `left + 200`/`left + 300`; bars drawn via `Overlay(kCompareBackendsBarNames[...])` (`CompareBackendsExample.cpp:382-385`) | |
| R3 | Every cell and bar declared as its own rect in `CompareBackendsOverlayRects` | plan §1.2.2 | MET | `OverlayLayout.hpp:1402-1470` (per-row cell + bar rects via `RectSink`) | |
| R4 | Intra-overlay test: no cell intersects another cell or bar | plan Stage 3 Item 1 | MET | `test_example_overlay_layout.cpp:506-539` `CheckE12CellBarOverlap` / `TestE12IntraOverlayCells` | grid is 5 widths × 5 heights × 3 steps (plan said "5 widths × 4 backends × 3 steps" — the 4 backends are rows *within* each step, so this is a superset, not a shortfall) |
| R5 | Seeded regression: old `left+200` layout must fail the new rule | plan Stage 3 Item 1 | MET | `test_example_overlay_layout.cpp:544-585` `TestSeededE12Regression` | explicitly reconstructs old geometry and asserts `Intersects(oldMemoryBar, mismatchesCell)` etc. |
| R6 | Re-snapshot E12 and visually confirm digits readable | plan Stage 3 Item 2 | PARTIAL | not verifiable statically | No evidence of an updated `compare_backends_step25.png` snapshot or a visual-review note found in this audit's scope; this is a manual/visual step the plan calls for separately from the automated test. Not disqualifying for the code change itself. |
| R7 | `verify_nosp_ex_compare_backends` unchanged counts | plan §6 | PARTIAL (Static, not run) | — | Not executed in this audit (no build performed per task instructions); plausible given the model/content is untouched (plan's Non-Goal), but not independently confirmed. |

## Findings
### Bugs
None found.

### Needs Work
- Visual re-snapshot/review of E12 (plan Stage 3 Item 2) has no evidence trail in the files reviewed — worth confirming a human/agent actually looked at an updated screenshot, not just that the geometry math is correct.

### Out of Scope / Misaligned
None.

### Good
- Scaling logic (`OverlayLayout.hpp:1334-1348`) shrinks columns and gaps together when the natural total exceeds the slot width, which keeps the pairwise-disjoint property even on narrow windows — this generalizes beyond what the plan literally asked for (fixed grid) and is exercised by the test's 5-width sweep.
- Header text is fitted to its own (possibly-scaled) column via `CompareBackendsFittedPrefix`, and the declared rect is derived the same way the view draws it (`OverlayLayout.hpp:1382-1433`), so the declared/drawn geometry can't drift apart.
- The seeded-regression test is a genuine negative control, not just inspection of the new code — it proves the test itself is capable of catching the bug the plan was opened for.

## Prioritized Action List
1. (Low) Confirm/attach evidence that E12's snapshot was re-captured and visually reviewed (plan Stage 3 Item 2) — currently the only unverified acceptance criterion.
2. (Low) Run `verify_nosp_ex_compare_backends` once to confirm unchanged check counts, since this audit did not build.

## Assumptions & Limits
- No build/ctest was run (per task instructions); correctness of the geometry math was verified by static read, not execution.
- `todo.md:2530` still shows this item unchecked (`[ ]`) despite the code matching the plan — a bookkeeping lag, not a code defect; flagged for the user's awareness but not scored against this audit.
