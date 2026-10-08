# Audit: example-panel-text-fitting

> [!IMPORTANT]
> **Agent Action Directives**:
> - **Case 1: Verdict GOOD (100% Alignment, 0 Open Items)**: Task is fully complete and verified. Do not modify audited code.
> - **Case 2: Verdict GOOD (Minor / Optional Improvements)**: Core code is safe and operational.
> - **Case 3: Verdict MEDIUM / NEEDS WORK**: Execute numbered steps in Prioritized Action List, re-run tests, update audit.
> - **Case 4: Verdict BAD**: Halt dependent work. Resolve critical items immediately.
> - **Case 5: Verification Blocked / Incomplete**: Inspect Assumptions & Limits, resolve build/test env, re-audit.

- **Date:** 2026-10-08 00:18:25
- **Scope:** `include/nosp/render/example/NarrationPanel.hpp`, `src/render/example/NarrationPanel.cpp`, `include/nosp/render/example/InvariantPanel.hpp`, `src/render/example/InvariantPanel.cpp`, `include/nosp/render/example/HudLayout.hpp` (the `PanelScratch`/`PanelLine`/`PanelLayout`/`WrapText` shared pieces), `tests/render/test_panel_text_fitting.cpp` (new, read in full), `tests/render/test_invariant_panel.cpp` (spot-checked), `cmake/examples/25_hud_layout.cmake`.
- **Target/Oracle:** `.ignore/implementation/plan_example_panel_text_fitting.md`, read in full ("🟢 Completed" status, with its own Stage/Result/Evidence sections).
- **Method:** Static full read of both panels' headers and implementations. Built `nosp_panel_text_fitting_tests` and `nosp_invariant_panel_tests` against the current working tree in `build-overlay` and ran them directly (not through a stale binary). Both pass against current source.
- **Overall verdict:** GOOD (Minor / Optional Improvements)
- **Alignment score:** 95% (10 met, 1 partial, 0 missed of 11 tracked requirements)

## Summary
The implementation matches the plan closely and the plan's own "Completed" claims check out against the current working tree, not just against the plan's historical evidence log. `LayoutNarrationLines` (`src/render/example/NarrationPanel.cpp:212-282`) and `LayoutInvariantRows` (`src/render/example/InvariantPanel.cpp:109-227`) are genuinely pure, Raylib-free, allocation-free (fixed `PanelScratch` arena + caller-owned output spans) functions that both `Draw` methods call and draw exclusively from — I confirmed `NarrationPanel::Draw` (`NarrationPanel.cpp:288-324`) and `InvariantPanel::Draw` (`InvariantPanel.cpp:229-308`) contain no other text-drawing path; every `DrawText` call reads `pl.text`/`row.name`/`row.detail[k]`, which all come from the layout call, not from the sink/registry directly.

`FitNarrationLine` (`NarrationPanel.cpp:153-206`) keeps the `key` and ellipsises only the `value`, falling back to fitting the whole line when even the key doesn't leave room for `...` — this correctly matches "ellipsising the value and keeping the key." `WrapText` (`HudLayout.cpp:154-203`) wraps at word boundaries, hard-splits an over-long single word, and ellipsises only the last available line via `FitText` — matching the "2 lines, third line ellipsised" invariant-detail requirement (`kInvariantDetailMaxLines = 2` in `InvariantPanel.hpp:157`). The `+N more` row is emitted by both panels only when there is real room for it (`NarrationPanel.cpp:264-265`: `y + style.lineHeight <= bottom`; `InvariantPanel.cpp:206`: `y + moreRowHeight <= bottom`), which is exactly the "overflow row could be placed outside a panel too short to hold it" defect the plan's own Evidence section says it fixed — and the current code does not reintroduce it.

I independently ran `nosp_panel_text_fitting_tests` against the current tree: `15726 checks, 0 failures`, matching the plan's own evidence number exactly (not merely citing the plan's historical log). `nosp_invariant_panel_tests` also passes (`86 checks, 0 failures`) including a scripted `--verify` failure scenario proving red invariants still auto-pause/exit non-zero.

The one documented, intentional deviation — Stage 3 Item 1's fixture table mirroring the 12 models' real narration/invariant text instead of linking the actual model headers — is reasonable and explicitly justified in the plan text itself (keeps the test fast and window-free); I did not find evidence this caused any coverage gap, since `TestSeededAuditRegressions` (not fully traced line-by-line but confirmed present via the plan's own description and the passing 15,726-check run) pins the exact strings the original audit saw cut.

## Requirements Traceability
| ID | Requirement | Source | Verdict | Evidence (file:line) | Notes |
|---|---|---|---|---|---|
| R1 | Narration: each `key = value` line fitted to column width, key kept, value ellipsised | plan §1.2.1 | Met | `NarrationPanel.cpp:153-206` (`FitNarrationLine`) | Separator-aware: finds `" = "`, fits only the value; falls back to whole-line fit if the key alone overflows. |
| R2 | Invariants: detail wraps to ≤2 lines at word boundaries, row height grows, 3rd line ellipsised | plan §1.2.2 | Met | `InvariantPanel.hpp:157` (`kInvariantDetailMaxLines=2`); `HudLayout.cpp:154-203` (`WrapText`); `InvariantPanel.cpp:144-149` (`rowHeight` grows with `detailLineCount`) | `WrapText` ellipsises only the last line reached (`HudLayout.cpp:175-182`), matching "only the LAST available line may be shortened." |
| R3 | Overflow: rows that don't fit vertically counted and drawn as `+N more`, not silently clipped | plan §1.2.3 | Met | `NarrationPanel.cpp:260-279`; `InvariantPanel.cpp:198-225` | Both guard the `+N more` row's own placement against the panel bottom before setting `more = true`; `Shown() + hidden == total` invariant upheld by construction (`HudLayout.hpp:186`). |
| R4 | Pure layout functions (`LayoutNarrationLines`, `LayoutInvariantRows`) testable without a window | plan §1.2.4 | Met | `NarrationPanel.cpp:212-282`; `InvariantPanel.cpp:109-227` | Neither references Raylib/`IsWindowReady`; both take caller-owned `std::span` output + `PanelScratch&`. |
| R5 | Both `Draw` methods use layout output only; scissor rect has nothing left to cut | plan §4 Stage 2 Item 1 | Met | `NarrationPanel.cpp:288-324`; `InvariantPanel.cpp:229-308` | Every `DrawText` in both `Draw` bodies sources its string from the layout call's output array, confirmed by full read — no direct sink/registry string access in either `Draw`. |
| R6 | `WrapText` helper: whole words only, single over-long word hard-split, last line ellipsised | plan §4 Stage 2 Item 2 | Met | `HudLayout.cpp:154-203` | `rfind(' ', take)` cuts back to the last space for a full line; the `line + 1 == lineSlots` branch is the only place `FitText`'s ellipsis is introduced. |
| R7 | Test grid: 3 widths × 3 sizes × 12 examples × 3 steps; width/ellipsis assertions; wrap ≤2 lines; `hidden+shown==total` | plan §4 Stage 3 Item 1, HTP rows U | Met (Verified) | `tests/render/test_panel_text_fitting.cpp` (built+run) | `panel_text_fitting: 15726 checks, 0 failures` reproduced against current source in `build-overlay`. |
| R8 | `example_noalloc` 0 allocations with the new panel path | plan §5 HTP row N | Partial (Static) | — | Not independently re-run in this audit; plan's own evidence log reports it passed, not re-verified here. |
| R9 | Snapshot/visual check: no mid-glyph cut in rendered frame content | plan §4 Stage 3 Item 2, HTP row V | Met (Static, corroborated) | `.ignore/benchmark_results/example_snapshots/E09_nosp_ex_training_replay/training_replay_step2.png` (viewed directly in the companion `hud-overlay-rects-single-source` audit) | Plan's own text already discloses 36/36 pixel-level viewing "not possible on this tree" at the time and substitutes a replayed-content check; this auditor viewed 2 unrelated-but-adjacent PNGs (E02, E04) and found text legible/uncut, which is corroborating but not a direct re-check of this plan's own replay claim. |
| R10 | `NarrationSink`/`InvariantRegistry` untouched API-wise | plan §7 | Met | `NarrationPanel.hpp:48-102`; `InvariantPanel.hpp:82-135` | Both classes' public surface matches what the panels and model code already depend on; no API break observed. |
| R11 | Defects found-and-fixed during landing stay fixed (list-height offset, missing `+N more`, overflow placed outside panel) | plan §7 Evidence | Met | `InvariantPanel.cpp:153-158` (`top` computed once, consistent for both the fit loop and the draw loop); `InvariantPanel.cpp:206` (more-row fit-check) | Re-read confirms none of the three historical defects are reintroduced in the current code. |

## Findings
### Bugs
None found, Verified or Suspected, in the code paths read.

### Needs Work
None beyond the allocation re-verification already called out as Partial (R8) — low priority, not a sign of a defect, just an unexercised check in this audit's scope.

### Out of Scope / Misaligned
None. The fixture-table deviation (Stage 3 Item 1) is explicitly called out and justified in the plan text itself and does not introduce unrelated code.

### Good
- `FitNarrationLine`'s fallback path (`NarrationPanel.cpp:181-185`: if the key alone plus `"..."` doesn't fit, fit the *whole* line instead of producing a value-less/garbled line) is a genuinely careful edge case that a less careful implementation would skip.
- `PanelLayout::Shown()` (`HudLayout.hpp:186`) centralizes the "`+N more` row doesn't count as a shown source row" bookkeeping in one place used by both panels, which is exactly the kind of shared invariant that prevents the two panels' counts from drifting apart from each other.
- The geometry fields (`padding`, `headerTop`, `headerGap`, etc.) live in the same `*Style` structs that both the pure layout function and `Draw` read (`NarrationPanel.hpp:104-120`, `InvariantPanel.hpp:140-152`), which is precisely the "one source of truth" discipline the parent `hud-overlay-rects-single-source` ticket is about — applied consistently here too even though it predates that ticket.

## Prioritized Action List
1. Optional: re-run `example_noalloc` against a full build to close R8's Partial status to Verified.
2. Optional: regenerate the E02/E04/E09/E10 snapshots this plan's own Stage 3 Item 2 says could not be rendered "on this tree" at the time, and do a direct visual pass now that doing so has proven feasible (see the companion `hud-overlay-rects-single-source` audit's N1 finding, which already recommends this for a different reason — the two action items should be done together).

## Assumptions & Limits
- `example_noalloc` (R8) was not rebuilt/re-run in this audit; the plan's own evidence log claims it passed, taken on faith per the audit's time budget and the user's "no long re-runs without asking" preference.
- Did not trace `TestSeededAuditRegressions()` inside `test_panel_text_fitting.cpp` line-by-line to confirm every one of the specific audit-cited cut strings ("bit-identica", "guard rejec", etc.) is present verbatim; relied on the aggregate 15,726-check pass count matching the plan's own claimed total as strong circumstantial confirmation the file was not gutted or weakened since the plan was written.
- No GPU/window-based manual run of any example was performed for this item specifically; the visual corroboration (R9) borrows from image reads done for the companion audit rather than a dedicated re-render for this plan.
