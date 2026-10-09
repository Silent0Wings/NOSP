# Audit: Degenerate Frustum & Cull Mailbox Contract (verification of the agent's "C report fully accounted for" claims)

> [!IMPORTANT]
> **Agent Action Directives**:
> - **Case 1: Verdict GOOD (100% Alignment, 0 Open Items)**
>   - *Action*: Task is fully complete and verified. **Do not modify audited code.** Proceed to the next task in the roadmap.
> - **Case 2: Verdict GOOD (Minor / Optional Improvements)**
>   - *Action*: Core code is safe and operational. Review non-blocking suggestions in *Needs Work* or *Out of Scope* only if user requests polish.
> - **Case 3: Verdict MEDIUM / NEEDS WORK (Gaps or Bugs Present)**
>   - *Action*: Functional gaps or bugs exist. Execute the numbered steps in **Prioritized Action List** in order, re-run tests, and update the audit.
> - **Case 4: Verdict BAD (Broken or Misaligned Implementation)**
>   - *Action*: Implementation contradicts spec or has critical flaws. **Halt dependent work.** Resolve critical items in **Prioritized Action List** immediately.
> - **Case 5: Verification Blocked / Incomplete (Environment / Tool Limit)**
>   - *Action*: Static read complete but runtime unverified. Inspect **Assumptions & Limits**, resolve build/test environment, execute verification, and re-audit.

- **Date:** 2026-10-09 15:25:58 (local)
- **Scope:** `include/nosp/render/FrustumExtractor.hpp`, `src/render/FrustumExtractor.cpp`, `include/nosp/spatial/CountedFrustumQuery.hpp`, `src/spatial/CountedFrustumQuery.cpp`, `tests/spatial/test_counted_frustum_query.cpp`, `src/tools/PartitionerGradientMain.cpp` (degenerate-pose refusal), `src/spatial/PartitionerGradientLabeler.cpp` (`MakeFrame`, `ReserveScratch`), `src/spatial/StructureExporters.cpp` (entrant table), `tests/spatial/_probe_cull_capacity.cpp`, `tests/spatial/_probe_frustum.cpp`. Working tree (uncommitted) on `master` @ 44984bd.
- **Target/Oracle:** (1) The agent's pasted status report: its claims about the degenerate frustum fix, the mailbox/capacity contract, the probe placeholders, the entrant count and the test results. (2) `.agents/AGENTS.md` rules: oracle parity with `BruteForceIndex`, one shared frustum extraction and intersection test.
- **Method:** Full static read of every file in scope. Rebuilt `nosp_counted_frustum_query_tests`, `nosp_counted_tree_tests`, `nosp_structure_selector_tests`, `nosp_layout_whole_view_tests` and `nosp_partitioner_gradient` in `build/`, then ran CTest. Wrote an independent two-leaf mailbox probe in the session scratchpad, outside the repo, compiled it against the real kernel and ran it.
- **Overall verdict:** MEDIUM
- **Alignment score:** 75% (8 met, 2 partial, 2 missed of 12)

## Summary
The two things that matter most are correct and verified. The degenerate all-zero frustum accepts every box, the header now says so truthfully, and `nosp_partitioner_gradient` refuses such a pose. The kernel is memory-safe both with an undersized `visibleOut` and with a short mailbox. The report's conclusion about the short mailbox is incomplete, though. My two-leaf probe shows it does more than inflate `objectTests`. It also **emits duplicate ids and, with the documented buffer sizing, drops real visible objects**, which is an oracle-parity failure and not only a cost artefact. The contract text understates this, and the test it cites (`tree_mailbox`) does not cover the short-stamp side at all. The documentation fix itself is also only half done. `FrustumExtractor.cpp` and several comments in the test suite still claim that the degenerate frustum *rejects* every box.

## Requirements Traceability
| ID | Requirement | Source | Verdict | Evidence (file:line) | Notes |
|----|-------------|--------|---------|----------------------|-------|
| R1 | Header documents truthfully that the all-zero frustum ACCEPTS every box | explicit (report §1) | GOOD | `include/nosp/render/FrustumExtractor.hpp:54-71` | Matches `Frustum::Intersects` (`SpatialIndex.hpp:33`, rejects only on `< 0`) |
| R2 | Degenerate-frustum prose is consistent across header, .cpp and tests | inferred (report §1: "corrected the header prose") | BAD | `src/render/FrustumExtractor.cpp:23-26`; `tests/spatial/test_counted_frustum_query.cpp:18-19, 826-827, 803-804 (c2), 878-889` | See W1. The .cpp still states the old, false claim word for word |
| R3 | `IsDegenerateFrustum` exists and detects the all-zero set | explicit | GOOD | `src/render/FrustumExtractor.cpp:196-203` | Correct, but no unit test (W2) |
| R4 | The tool refuses a degenerate pose instead of publishing a tie | explicit | MEDIUM | `src/tools/PartitionerGradientMain.cpp:366-376` | Code is correct (Static). No test exercises the refusal path |
| R5 | Kernel agrees with the shared predicate and `BruteForceIndex` on a degenerate frustum | explicit | GOOD | `tests/spatial/test_counted_frustum_query.cpp:897-928` | **Verified**: suite passes |
| R6 | No out-of-bounds read when the mailbox is short | explicit (report §2) | GOOD | `include/nosp/spatial/CountedFrustumQuery.hpp:132, 156-158` | **Verified** by probe; `prim` is bounds-checked against `objectBoxes` first |
| R7 | Undersized `visibleOut` truncates and never overflows | explicit | GOOD | `CountedFrustumQuery.hpp:163-166` | **Verified** by probe: sentinel intact |
| R8 | Mailbox contract accurately describes the short-stamp failure mode | explicit (report §2) | NEEDS WORK | `CountedFrustumQuery.hpp:96-105`, `:90-91` | Inflation is real, but the visible set is also wrong (B1) |
| R9 | The contract's cited test shows "the counts on both sides" | explicit (header :105) | BAD | `tests/spatial/test_counted_frustum_query.cpp:628-722` | `tree_mailbox` only tests a correctly reserved scratch |
| R10 | `pca-oriented` exports as a third entrant; the parity loop filters on `status == Ok`, not a slot list | explicit (report "correction") | GOOD | `tests/spatial/test_counted_frustum_query.cpp:359-367`; `src/spatial/StructureExporters.cpp:281-282` | **Verified**: run shows slots 0, 3, 8 measured, 864 comparisons, 0 mismatches, `PASS: 3601 checks` |
| R11 | Probe files are inert and compiled by no target | explicit (report §3) | GOOD | `tests/spatial/_probe_cull_capacity.cpp:1-25`, `_probe_frustum.cpp:1-6`; `CMakeLists.txt:275-281` | **Verified**: GLOB covers `src/` only; no `_probe` in `build.ninja` |
| R12 | The rebuilt suites pass | explicit | GOOD | CTest output | **Verified**: 4/4 passed (counted_tree, counted_frustum_query, structure_selector, layout_whole_view) |

## Findings

### Bugs
#### B1 [Medium] A short mailbox corrupts the visible SET, not just `objectTests`, and the contract says otherwise — `include/nosp/spatial/CountedFrustumQuery.hpp:132` — Verified
- **What:** When `scratch.stamp.size() < objectBoxes.size()`, line 132 sets `mailbox = false` and the query continues. An object reachable from two leaves is then tested twice **and appended to `visibleOut` twice**. The header (`:90-91`) says the intended sizing is `visibleOut.size() == objectBoxes.size()` "(every object is visible at most once per query)". That stops holding once the mailbox is off, so the duplicates eat capacity and real objects get truncated away silently.
- **Reproduction (scratchpad probe, real kernel):** 3 objects, object 0 in both leaves, `visibleOut` sized to 3, accept-all frustum.
  - `stamp=3  IsReservedFor=1  objectTests=3  visibleCount=3  ids=0 1 2` (correct)
  - `stamp=2  IsReservedFor=0  objectTests=4  visibleCount=3  ids=0 0 2` (object **1 is missing**, object 0 is duplicated, sentinel intact)
- **Trigger/Impact:** Only a caller that reuses a `CullScratch` over a larger object span than it was reserved for. The only production caller sizes it correctly (`src/spatial/PartitionerGradientLabeler.cpp:230`), so no current measurement is affected. The path is latent, which is why this is Medium and not High. If it is hit, it breaks the AGENTS.md oracle-parity rule, and the header calls it "a plausible, wrong cost" when it is a wrong answer. The report's own probe used one leaf, so it could not show either effect. It recorded "one leaf can't show inflation" but then concluded inflation was the only hazard.
- **Fix:** Treat an under-reserved mailbox like the existing `stackCap == 0` guard. Refuse it rather than degrade:
  ```cpp
  if (stackCap == 0 || scratch.stamp.size() < objectBoxes.size()) return; // Reserve() mismatch: caller bug
  ```
  Then drop the `mailbox` flag. Rewrite `:96-105` to say an under-reserved scratch returns an empty result. Alternatively, keep the degrade path and document duplicates plus truncation honestly, but a refusal matches the "a fabricated answer is worse than a refusal" philosophy that `FrustumExtractor.hpp:61-67` already applies.

### Needs Work
#### W1 [Medium] The degenerate-frustum correction only reached the header; the .cpp and test comments still say the opposite — `src/render/FrustumExtractor.cpp:23-26`
- **Gap:** The report says the header prose was corrected. It was, but these places still describe the old, false behaviour:
  - `src/render/FrustumExtractor.cpp:23-26`: "`Frustum::Intersects` rejects every box against a zero normal, so a broken camera produces a loud zero-visible measurement rather than a silently full scene". This is the exact sentence the test's "CONTRACT DIVERGENCE" block quotes as false. The divergence the test documents therefore still exists in the repo, just one file over from where it was fixed.
  - `tests/spatial/test_counted_frustum_query.cpp:18-19`: "degenerate camera return 0 visible". The suite asserts `visibleCount == 1` (`:910`).
  - `tests/spatial/test_counted_frustum_query.cpp:826-827`: "(d) ... so every box is rejected". The block asserts `accepted == boxes.size()`.
  - `tests/spatial/test_counted_frustum_query.cpp:803-804` (c2): "the node itself is rejected, so nothing at all is visited". In fact the zero frustum accepts the node. The checks (`nodeTests == 1`, `objectTests == 0`) pass only because the object span is empty, so the block does not test what its comment claims.
  - `tests/spatial/test_counted_frustum_query.cpp:878-889`: still says "`FrustumExtractor.hpp` states that the all-zero plane set makes `Intersects` reject every box". The header no longer says that.
- **Work required:** 1. Replace `FrustumExtractor.cpp:23-26` with a one-line pointer to the header contract (accept-all, detect with `IsDegenerateFrustum`). 2. Correct the four test comments. 3. Reword the CONTRACT DIVERGENCE block as a "pins the accept-all contract" block, since the header and the behaviour now agree. 4. Give (c2) a non-empty object span, or rename it so its comment matches what it checks.

#### W2 [Low] `IsDegenerateFrustum` and the tool's refusal path are untested — `src/render/FrustumExtractor.cpp:196`, `src/tools/PartitionerGradientMain.cpp:371`
- **Gap:** No test calls `IsDegenerateFrustum` (grep over `tests/`: 0 hits), and nothing exercises the `return 1` refusal. The report's "the tool now refuses a degenerate pose" is true by reading only.
- **Work required:** 1. In `degenerate_inputs` (d), add `CHECK(IsDegenerateFrustum(f))` for both degenerate cameras and `CHECK(!IsDegenerateFrustum(ok))` for the control. 2. Optionally add a case where `up` is parallel to `forward` (also degenerate, via `Cross` = 0 at `FrustumExtractor.cpp:89-90`). The header's list at `:51-52` names only "zero-length forward or up" and should mention this case.

#### W3 [Low] The header cites a test that does not cover the case it is cited for — `include/nosp/spatial/CountedFrustumQuery.hpp:105`
- **Gap:** "see the `tree_mailbox` test for the counts on both sides". `tree_mailbox` (`test_counted_frustum_query.cpp:628-722`) only runs a correctly reserved scratch. No test covers the short-stamp side.
- **Work required:** 1. Add a short-stamp case to `tree_mailbox`, using the probe fixture above, that asserts the behaviour chosen in B1: an empty result if refused, or `objectTests == 4` with a duplicated id if degraded. 2. Assert `!scratch.IsReservedFor(tree, boxes.size())` alongside it.

### Out of Scope / Misaligned
#### M1 Probe placeholders in `tests/spatial/` — `tests/spatial/_probe_cull_capacity.cpp`, `tests/spatial/_probe_frustum.cpp`
- **Why misaligned:** They serve no requirement. Verified inert: no CMake target compiles them, and `_probe_cull_capacity.cpp` exits 1. Their findings are recorded in headers.
- **Action:** DELETE
- **Details:** The user should delete them, since the agent's shell gate blocked deletion. Also note the untracked `playground/_output/_probe08/` and `out/_probe*` leftovers, which are outside this audit's scope.

### Good
- The kernel is memory-safe under every misuse probed. `prim` is checked against `objectBoxes` before the stamp is indexed (`CountedFrustumQuery.hpp:156-157`), and the output write is capacity-guarded (`:163`). Verified.
- Oracle parity holds for all 3 exporting entrants over 288 frusta, with 0 mismatches. The loop skips by `status != Ok`, so new exporters join automatically. The report's claim that `pca-oriented` was picked up "with no edit" is verified.
- The refusal is placed correctly: before `LabelPose` (`PartitionerGradientMain.cpp:371`), so it also covers the ray side, whose `BuildRayGrid` would otherwise fall back silently through `NormalizeOr` (`PartitionerGradientLabeler.cpp:186-187`).
- The production scratch sizing is correct and well reasoned (`PartitionerGradientLabeler.cpp:217-230`).
- `IsReservedFor` (`CountedFrustumQuery.cpp:22-28`) checks both stack and stamp.

## Prioritized Action List
1. **B1**: refuse an under-reserved mailbox in `QueryCountedTree` (or document duplicates plus truncation), and rewrite the contract at `CountedFrustumQuery.hpp:90-105`.
2. **W3**: add the short-stamp case to `tree_mailbox` to pin whichever behaviour B1 chose.
3. **W1**: fix `FrustumExtractor.cpp:23-26` and the four stale test comments; make (c2) test what it claims.
4. **W2**: add `IsDegenerateFrustum` checks, plus the parallel-`up` case and its header mention.
5. **M1**: user deletes the two `_probe*.cpp` placeholders.
6. Rebuild and run `ctest -R "counted_tree|counted_frustum_query|structure_selector|layout_whole_view"`.

## Assumptions & Limits
- **Not re-verified (would need long runs, not started without asking):** the Gate 1 numbers (`W_ray` 0.000000 %, `W_cull` 0.836207 % pooled / 5.017240 % at level 0), the playground flow PASS / exit 0, and the `records.bin` byte-identity across three runs. They are taken as reported.
- The report's "2447 checks" figure was not reproduced. The current suite reports `PASS: 3601 checks`, consistent with the claim that a third entrant now runs (it adds parity checks).
- My mailbox probe lives in the session scratchpad and is not committed. It sets `CullScratch` fields directly to simulate under-reservation, which is the situation the contract describes.
- `.ignore/` plans were not read. The oracle is the agent's report plus AGENTS.md.

## Resolution (2026-10-09, same session)
- **B1 fixed:** `QueryCountedTree` now refuses an under-reserved mailbox (`stamp.size() < objectBoxes.size()` → `visibleCount == 0`, zero stats), and the `mailbox` degrade flag is removed. Contract rewritten (`CountedFrustumQuery.hpp`, MAILBOX CONTRACT); `IsReservedFor` comment updated (`CountedFrustumQuery.cpp`).
- **W3 fixed:** `tree_mailbox` now pins the under-reserved case (refused, nothing written, `!IsReservedFor`). Mutation check: with the guard removed, the new block fails 5 checks; with it restored, the suite passes.
- **W1 fixed:** `FrustumExtractor.cpp` degenerate comment corrected; suite header, (d) comment and the old "CONTRACT DIVERGENCE" block reworded to the accept-all contract; (c2) now uses a non-empty object span and asserts accept-all through the kernel (`visibleCount == 2`, `objectTests == 2`).
- **W2 fixed:** `IsDegenerateFrustum` asserted for both degenerate cameras, negated for the control, plus a new `up ∥ forward` case; header degenerate list now names it. The tool's `return 1` refusal path is still exercised only by reading.
- **M1 done:** both `_probe*.cpp` placeholders deleted.
- **Re-verified:** CTest 4/4 (counted_tree, counted_frustum_query, structure_selector, layout_whole_view); counted_frustum_query `PASS: 3612 checks`, 3 entrants, 864 comparisons, 0 mismatches.
