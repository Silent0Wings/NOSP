# Audit: Depth-and-Plane Predictor (Idea 08, Model 3) — Gate-1 Negative Result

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

- **Date:** 2026-10-09 15:29:22 (local)
- **Scope:** working-tree (uncommitted) idea-08 changes: `src/spatial/DepthPlaneLabeler.cpp`, `include/nosp/spatial/DepthPlaneLabeler.hpp`, `src/spatial/DepthPlaneAudit.cpp`, `src/spatial/DepthPlaneDatasetFile.cpp` (+ headers), `src/tools/DepthPlaneDatagenMain.cpp`, `src/tools/HeadroomAuditMain.cpp` (`--depthplane`), `src/spatial/SplitConstrainedBuilder.cpp` (`BuildWithSplitTree`), `tests/spatial/test_depth_plane_labeler.cpp`, `tools/training/nosp_depthplane_schema.py`, `playground/08_depth_and_plane_predictor/{run_all.bat,scripts/run_flow.py,README.md}`, `include/nosp/neural/DepthPlanePredictor.hpp`, the `todo.md` entry `depth-and-plane-predictor`, and the implementing agent's completion report (as pasted by the user).
- **Target/Oracle:** `.ignore/todo/todo.md` entry `depth-and-plane-predictor` (Done-when clause), `.ignore/implementation/plan_depth_and_plane_predictor.md` (§1.2, §2, HTP table, §5 gate 1), `playground/PLAYGROUND_RULES.md` (rules 2, 3, 5, 8), `.agents/AGENTS.md` (build-tree rules).
- **Method:** static read of all files in scope; **runtime verification**: re-ran `nosp_depthplane_label_tests` (2254 checks / 0 failures, reproduced); compiled and ran an audit probe (`probe_slot_swap.cpp`, scratchpad, linked against the agent's own `build-variants/depthplane` objects) that replays each label's D=2/D=3 planes as-is vs. mirrored; reproduced the batch `%errorlevel%` claim with a minimal `.bat`; inspected `_output/` and `_cache/` for result artifacts.
- **Overall verdict:** **BAD**
- **Alignment score:** **45%** (3 met, 3 partial, 4 missed of 10)

## Summary
The C++ infrastructure is substantial and mostly well built: the `.nospdp` format, the datagen, the audit CLI, the pipeline flow and the `BuildWithSplitTree` builder all work, and the labeler suite reproduces green. **But the headline result — "Gate 1 failed, depth adds nothing, entry closed" — is invalid.** `DepthPlaneLabeler::CopyTreeToSlots` maps the labeler's child[0] (the **upper**, h ≥ 0 side) to slot 2s+1, while `BuildWithSplitTree` applies slot 2s+1 to the **lower** child. Every D ≥ 2 tree is therefore replayed with each child's plane on the wrong sibling. Reproduced on 48 bunny views: as labelled, D2/D3 = 1.01437 / 1.03011 × SAH (worse than D1). With the slots mirrored correctly, they are **0.96772 / 0.95462**, so deeper budgets *improve* monotonically. The README's mechanism ("forcing deeper planes costs more than the local gain") explains this bug, not a property of the method. Separately: the audit's λ > 0 comparison is biased, the gate was never run in `full` mode (a rule-5 violation), the 24-view and 384-view numbers have no artifacts on disk, and `todo.md` was ticked `[x]` on this basis.

## Requirements Traceability
| ID | Requirement | Source | Verdict | Evidence (file:line) | Notes |
|----|-------------|--------|---------|----------------------|-------|
| R1 | Labeler: one greedy pass at max budget, budget D forces preorder prefix, **K real builds each replaying the labelled planes** | explicit (todo `depthplane-labeler`, plan §1.2.1) | **BAD** | `src/spatial/DepthPlaneLabeler.cpp:66-71`, `src/spatial/SplitConstrainedBuilder.cpp:829-841`, `src/spatial/HierarchicalLabeler.cpp:64,228-229` | Slot/side mismatch → D ≥ 2 costs measure the wrong trees (B1, Verified). |
| R2 | `.nospdp` writer (thread pool, ordered, checkpoint, provenance) + Python reader with `itemsize` assert | explicit (todo `nospdp-dataset`) | MEDIUM (partial) | `include/nosp/spatial/DepthPlaneDatasetFile.hpp:64,84,102`; `tools/training/nosp_depthplane_schema.py:50-52,202` | Sizes, CRC and round-trip are solid. `--checkpoint/--resume` was dropped (disclosed). |
| R3 | Audit `--depthplane`: oracle vs best fixed depth vs best fixed (depth, planes) vs root-only vs SAH, per shell and pooled, per λ; exit 5 | explicit (todo `depthplane-audit`) | NEEDS WORK (partial) | `src/spatial/DepthPlaneAudit.cpp:91-154` | λ > 0 gain is apples-to-oranges (B2). Row (d) is absent (disclosed). |
| R4 | `BuildWithSplitTree`: forced planes per node, SAH below; root-only path bit-identical | explicit (plan Stage 1 Item 5) | GOOD | `src/spatial/SplitConstrainedBuilder.cpp:1091-1128`; test `tests/spatial/test_depth_plane_labeler.cpp:344-430` | Internally consistent with its own documented lower-first slot rule. The bug is on the labeler side of the interface. |
| R5 | Gate 1 measured validly (≥ 1 % over best fixed depth on ≥ 2 shells for some λ) | explicit (plan §5, todo Done-when) | **BAD** | probe output (below); `playground/_output/08_depth_and_plane_predictor/quick/verdict.json` | Measured on mis-replayed trees (B1) with a biased λ > 0 row (B2). Only a `quick` run exists. |
| R6 | Record result honestly; close the entry only on a valid negative result; only `full`-mode results go into README/todo | explicit (todo Done-when; PLAYGROUND_RULES rule 5) | **BAD** | `.ignore/todo/todo.md:2252-2254`; `playground/08_depth_and_plane_predictor/README.md:21-48` | Parent ticked `[x]`; README/todo quote quick-scale and artifact-less numbers (W1, W2). |
| R7 | HTP U/G rows for labeler/builder: `budget_prefix_property` (16 bunny views × 3 shells), `label_argmin_with_lambda` (64-view fixture), `depth0/1` exact, `build_with_split_tree_contract` ("forced planes appear at their preorder nodes with near-first slot order") | explicit (plan HTP table) | NEEDS WORK (partial) | `tests/spatial/test_depth_plane_labeler.cpp:158-167,172-202,512-513,344-430` | The prefix test is tautological (B3). Argmin runs on 1 synthetic label. D1 uses a 1e-3 tolerance, not exact. **No test checks that forced planes land at their nodes**, which is the row that would have caught B1. |
| R8 | Flow on the shared pipeline, exit codes 0/4/3/1/2, `verdict.json` written | explicit (PLAYGROUND_RULES rules 2, 3, 8) | GOOD | `playground/08_depth_and_plane_predictor/run_all.bat:16-24`; `scripts/run_flow.py:84-131,286-310` | Launcher uses `goto`; unimplemented stages raise `Incomplete` (exit 3), not ERROR. |
| R9 | No claim beyond what was measured (stated per mesh / shell / λ) | explicit (plan §2.7) | **BAD** | `playground/08_depth_and_plane_predictor/README.md:37-48` | Mechanism claim is false (B1). The 384-view D2/D3 rows say "(worse than D = 1)" with no numbers and no artifact. |
| R10 | Model 1/2 contracts untouched; builder regression suites still pass | explicit (plan §1.3) | GOOD (Static) | `include/nosp/spatial/SplitConstrainedBuilder.hpp` diff is additive | Regression counts (466/4455/575) are taken from the agent's report and were not re-run here. |

Conditional rows not scored: `model3-train`, `model3-export-and-runtime`, `model3-eval-and-replay`. The plan does not require them if gate 1 *validly* fails. Because R5 is invalid, they are not yet waived either.

## Findings

### Bugs

#### B1 [Critical] Labeler maps child[0] (upper side) to the slot the builder applies to the lower side — `src/spatial/DepthPlaneLabeler.cpp:66-71` — Verified
- **What:** `HierarchicalLabeler` pushes child[0] = the **h ≥ 0 side** (`src/spatial/HierarchicalLabeler.cpp:64`, `:228`). For `SplitPlane::AxisAligned` the normal is +axis (`src/spatial/MeshSplitter.cpp:123-127`), so h ≥ 0 is the **upper** side. `CopyTreeToSlots` sends child[0] → slot `2s+1`. `BuildWithSplitTree`/`EmitSubtree` rotates so that the left slot (`treeIndex*2+1`) is always the **lower** side (`src/spatial/SplitConstrainedBuilder.cpp:829-841`, `:894-899`). Each child's `(axis, t)` was fitted on its sibling's triangles, ray subset and tight box, and is then resolved against the other child's box.
- **Trigger/Impact:** every view where both children of a forced node are present, i.e. every D ≥ 2 cost in every `.nospdp` record. The probe on the canonical bunny (48 views: 24 Fibonacci directions × 2 distances, 32² rays, maxBudget 3) gave:

  | | slot 1 is upper side | D1 | D2 | D3 |
  |---|---:|---:|---:|---:|
  | as labelled (current code) | 48 / 48 | 0.97882 | 1.01437 | 1.03011 |
  | children mirrored (`{0,2,1,6,5,4,3}`) | — | 0.97882 | **0.96772** | **0.95462** |

  The gate-1 FAIL, the README mechanism paragraph and the todo closure all rest on the broken D2/D3 numbers. The probe does not establish whether G1 *passes* after the fix: per-view gain over the new best fixed depth is unmeasured.
- **Fix:** map by geometric side instead of labeler order. In `CopyTreeToSlots`, push the h < 0 (lower) child into `2s+1`:
  ```cpp
  if (n.child[1] != kInvalidLabelNode) stack.emplace_back(n.child[1], slot * 2u + 1u); // h<0 = lower = builder left
  if (n.child[0] != kInvalidLabelNode) stack.emplace_back(n.child[0], slot * 2u + 2u); // h>=0 = upper = builder right
  ```
  Then update the slot-semantics wording in `DepthPlaneLabeler.hpp:112-114`, `SplitConstrainedBuilder.hpp` (`PlaneNode` doc) and `.ignore/implementation/depthplane_frozen_contract.md`, so "slot 2s+1 = lower side along the parent's axis" is stated once. Add the regression test from W3. Regenerate every `.nospdp` (the format is unchanged, but all D ≥ 2 contents are wrong).

#### B2 [High] λ > 0 gain compares a penalised oracle with an unpenalised fixed depth — `src/spatial/DepthPlaneAudit.cpp:91-154` — Static
- **What:** the oracle uses `ratio + λ·planes(D)` (`:94-97`). The best fixed depth is chosen on raw mean ratio and reported unpenalised (`:110-134`). `gainPct = fixedMean − oracleMean` (`:153`) therefore subtracts λ·planes from only one side.
- **Trigger/Impact:** at every λ > 0 the gain is biased downward by up to `λ·planes(D*)`, and the best fixed depth may be the wrong one. Because the gate is "for *some* λ", this can only turn a pass into a fail. λ = 0 is unaffected.
- **Fix:** choose the fixed depth by `argmin_D [mean ratio(D) + λ·planes(D)]`, and set `gainPct = (fixedMean + λ·planes(bestFixed) − oracleMean) × 100`. Add a test with a hand-built record set where the expected λ > 0 gain is known.

#### B3 [Medium] `budget_prefix_property` test is a tautology — `tests/spatial/test_depth_plane_labeler.cpp:158-167` — Verified (by reading; it cannot fail)
- **What:** `ancestorClosureHolds` includes `(s < n)`, which is exactly `forced`, so `CHECK(forced ? ancestorClosureHolds : true)` is always true. The plan row requires "the tree of budget D is a preorder prefix of budget D+1's tree … on 16 bunny views × 3 shells". No real label is examined.
- **Fix:** label real bunny views (16 × 3 shells). For each D, assert that the active `PlaneNode` set at D is a subset of the set at D+1 with identical (axis, t). Also add the B1 regression assertion described in W3.

### Needs Work

#### W1 [Critical] The todo entry is closed `[x]` on an invalid gate — `.ignore/todo/todo.md:2252-2254`
- **Gap:** the closure ("SATISFIED VIA THE NEGATIVE-RESULT BRANCH") rests on B1-corrupted numbers.
- **Work required:** 1. Revert the parent to `[ ]` and replace the "CLOSED BY NEGATIVE RESULT" block with a note that the gate is pending re-measurement (B1/B2). 2. Re-state the plan header (`plan_depth_and_plane_predictor.md:5`, §Stage 2 Item 3) in the same way.

#### W2 [High] Gate numbers come from non-`full` runs and have no artifacts — `playground/08_depth_and_plane_predictor/README.md:21-48`
- **Gap:** rule 5 says only `"mode": "full"` results go into READMEs and `todo.md`. Only `_output/.../quick/` exists. Its `verdict.json` reports gain **0.156 %** on 48 views (8 × 6 shells), which matches neither README figure. The README says quick is "24 views (8 × 3 shells `0.6,1,2`)", but the flow's quick params are 8 views × shells `0.4,0.6,1,2,4,8` (`run_flow.py:286-292`). Neither the 24-view nor the 384-view dataset exists in `playground/_cache/datasets/`. The 384-view table prints "(worse than D = 1)" instead of numbers. Calling 384 views "the scale the flow's `full` mode is shaped for" is wrong: full = 1000 views × 6 shells.
- **Work required:** 1. After fixing B1/B2, run `run_all.bat` in **full** mode. Ask the user first, since it is a long run (1000 × 6 views, 64² rays, 4 builds each). 2. Rewrite the Result section from `_output/.../full/verdict.json` and the audit `.md/.json` only, citing the artifact paths. 3. Delete the mechanism paragraph unless the full run supports it.

#### W3 [High] No test pins that a forced plane is applied to the node it was labelled on — `tests/spatial/test_depth_plane_labeler.cpp:344-430`
- **Gap:** the plan HTP row `build_with_split_tree_contract` requires "forced planes appear at their preorder nodes with near-first slot order". Sub-cases (a)–(d) test only empty, all-inactive, root-only and R7 coverage. This is exactly why B1 shipped green.
- **Work required:** 1. On a bunny label at D=2, build with `BuildWithSplitTree`. For each present slot s ∈ {1, 2}, locate the corresponding BVH node (root's left/right child) and assert its tight box equals `label.nodes[s].bounds` and its primitive count equals `label.nodes[s].triCount`. 2. Assert `costByBudget[2]` equals a recomputation built from the label in the same session (the replay check).

#### W4 [Medium] HTP rows weaker than specified — `tests/spatial/test_depth_plane_labeler.cpp:172-202, 512-513`
- **Gap:** `label_argmin_with_lambda` runs on 1 synthetic label, but the plan requires "every record of a 64-view fixture". `depth1_equals_root_only` uses a `1e-3` relative tolerance, but the plan says "exactly".
- **Work required:** 1. Generate a 64-view fixture with the datagen (small rays) and check every record's `bestBudgetByLambda` against a brute recomputation. 2. Tighten D1 to bit-exact, or document why a tolerance is needed (a different scorer path).

#### W5 [Medium] Shared launcher bug: claim correct, extent overstated — `playground/{07,09,12,13,14,15,16,17}_*/run_all.bat`
- **Gap:** reproduced: a block containing `cmd /c exit 4` followed by `exit /b %errorlevel%` returns **0**. The affected launchers are **8** (07, 09, 12–17), not "07 and 09–17" (10). 10 and 11 do not use the pattern.
- **Work required:** 1. Notify the owning workstreams (another session is actively editing idea 12). 2. Apply idea 08's `goto` pattern there. This is outside idea 08's scope, so it is not graded against this entry.

#### W6 [Low] Build-tree hygiene — `build-variants/depthplane`, `build-variants/depthplane-probe`, `build/bin`
- **Gap:** AGENTS.md says a one-off isolated build is "deleted when the task ends". Both trees remain. Copying variant binaries into `build/bin` mixes trees. The copy has since been overwritten (`cmp` shows `build/bin/nosp_depthplane_datagen.exe` ≠ the variant's). The report's claim that `.ninja_deps` is corrupted and `cmake --preset release` will fail could not be confirmed: `build/.ninja_deps` exists and was modified at 15:27 today.
- **Work required:** 1. Delete `build-variants/depthplane*` after the B1 re-run, with the user's permission. 2. Rebuild idea 08's binaries in `build/` rather than copying them.

### Out of Scope / Misaligned

#### M1 `DepthPlanePredictor.hpp` declared with no implementation — `include/nosp/neural/DepthPlanePredictor.hpp`
- **Why misaligned:** it maps to `model3-export-and-runtime`, which is not started. A header with no `.cpp` will link-fail for any consumer that includes it.
- **Action:** MUTATE
- **Details:** keep it as the frozen interface, but add a top-of-file note that it is unimplemented. Alternatively, move the declarations into `depthplane_frozen_contract.md` until the runtime lands.

#### M2 Per-side (asymmetric) budget mode dropped on the grounds that idea 07 fabricates numbers — `.ignore/todo/todo.md:2255`
- **Why misaligned:** the todo entry allowed per-side mode "if the asymmetry experiment says so". Dropping it is consistent with the target, because idea 07 has no measurement. The fabrication claim about idea 07 was **not verified in this audit**.
- **Action:** FIX
- **Details:** keep symmetric-only. Before the accusation stays in `todo.md`, either cite the exact line in `playground/07_asymmetric_split_depth/scripts/run_flow.py` or have it confirmed in an idea-07 audit.

### Good
- **`.nospdp` format:** packed sizes are pinned by `static_assert` (`DepthPlaneDatasetFile.hpp:64,84,102`) and mirrored by Python asserts (`nosp_depthplane_schema.py:50-52,202`). The writer validates records before opening the file, and the CRC refuses a 1-byte corruption. Round-trip is bit-exact including +inf (tests :206-340, re-run green).
- **`BestBudget` ordering fix** (`DepthPlaneLabeler.cpp:268-273`) is real and correctly commented.
- **Flow (`run_flow.py`):** reads the JSON sidecar, not markdown; treats audit exit 5 as a result; refuses a "complete" dataset unless the provenance marker is present; and `_require` turns missing stages into INCOMPLETE (exit 3), not ERROR. All match PLAYGROUND_RULES rules 2, 3 and 8.
- **`BuildWithSplitTree` design:** a degenerate forced node falls back to SAH in place rather than deleting the subtree. Root-only parity with `BuildWithSplit` is pinned bit-exactly (test :383-400). Every triangle appears once at every budget (:406-429).
- **Disclosures:** the agent was candid about unimplemented stages, the missing row (d) and the missing checkpoint/resume.
- **Verification reproduced:** `nosp_depthplane_label_tests`: `2254 checks, 0 failures`, exit 0.

## Prioritized Action List
1. **B1** — fix the slot mapping in `CopyTreeToSlots`, and add the **W3** replay test before re-measuring, so the fix is pinned.
2. **W1** — reopen `depth-and-plane-predictor` (`[ ]`) and mark the plan's G1 result as invalidated pending re-measurement.
3. **B2** — penalise the best-fixed baseline consistently at λ > 0.
4. **B3 / W4** — replace the tautological prefix test; strengthen the argmin and D1 rows.
5. **W2** — with the user's go-ahead, run `run_all.bat` in full mode, then rewrite README/todo strictly from `_output/.../full/` artifacts. If G1 passes, the training/export/eval sub-tasks are no longer waived.
6. **W5** — hand the launcher fix to the owners of 07, 09 and 12–17.
7. **W6 / M1 / M2** — clean up build variants, annotate the predictor header, and substantiate or remove the idea-07 fabrication claim.

## Assumptions & Limits
- **Probe scope:** 48 views on the canonical bunny (24 Fibonacci directions × camera distances 2.5R and 6.25R, 32² rays, default `DepthPlaneConfig`), using a hand-placed orbit rather than `OrbitRig` shells. It proves B1 and its direction (D2/D3 improve once mirrored). It does **not** say whether G1 passes at full scale. Source: scratchpad `probe_slot_swap.cpp`. It reuses the object files from `build-variants/depthplane`, so it measures the same code the agent shipped.
- **Not re-run:** `nosp_builder_tests` / `nosp_hierarchical_label_tests` / `nosp_evaluator_tests` (466/4455/575 per the agent); the `run_all.bat --quick` exit 4 (the on-disk `quick/verdict.json` says exit 4 / FAIL).
- **Not reviewed line by line:** `HeadroomAuditMain.cpp` `--depthplane` plumbing beyond its CLI use in `run_flow.py`; datagen threading internals (read at grep level: view-ordered emission, `complete: true` last); `.ignore/implementation/depthplane_frozen_contract.md` beyond its use as the cited contract.
- **Unverified agent claims:** that the `subagent` tool was broken in its session, and that `build/.ninja_deps` was corrupted at the time.
- **Gain units:** "gain %" in the audit is the difference in mean C/C_SAH × 100 (percentage points), which matches the plan's "≥ 1 % mean C/C_SAH" wording.

## Remediation (2026-10-09, same session)

| ID | Outcome | Change / evidence |
|----|---------|-------------------|
| B1 | **fixed** | `CopyTreeToSlots` maps by side: `child[1]` (h < 0, lower) → `2s+1` and `child[0]` (upper) → `2s+2` (`src/spatial/DepthPlaneLabeler.cpp`). Slot side documented in `DepthPlaneLabeler.hpp`, `SplitConstrainedBuilder.hpp` (`PlaneNode`) and contract §1. |
| W3 | **fixed** | New `TestBunnyReplayPrefixArgmin`: at D = 2, the builder's root children own exactly the labelled slots' triangles (tight box + count) on 61 of 64 bunny views (16 directions × 4 shells; the other 3 lack two children). **Mutation check:** restoring the old mapping makes this suite fail 244 checks. |
| B2 | **fixed** | The best fixed depth is chosen on, and gain computed from, `mean + λ·planes(D)` (`src/spatial/DepthPlaneAudit.cpp`). `TestAuditLambdaConsistency`: identical views → gain 0 at every λ; hand case → 5.0 % (λ 0) and 3.5 % (λ 0.005). |
| B3 | **fixed** | The tautological arithmetic check was replaced. The label-level prefix row now runs on 64 real bunny labels. |
| W4 | **fixed** | Argmin is checked on all 64 real labels; D1 parity is bit-exact (`memcmp`) and passes. |
| New | **fixed** | Shell-grouping tolerance 1e-3 → 0.05. With 8 directions, the mean-camera centre is off-centre enough to split the 0.4 shell into two 4-view groups (7 groups for 6 shells), each of which could count toward "≥ 2 shells". |
| New | **fixed** | The flow cache key gained `LABEL_VERSION = 2` (`lv2`). Pipeline resume plus an unversioned cache had silently reused the pre-fix dataset: the first post-fix quick run reproduced the old 0.156 %, and `--force` with the new tag was needed. |
| W1 | **fixed** | todo parent `[x]` → `[ ]`, closure withdrawn; plan header, Stage 2 Item 3 and Stage 3 Item 1 restated. |
| W2 | **partially** | README rewritten: old result withdrawn, quick numbers labelled "not a verdict". The **`full` run was not started** (long; needs the user's go-ahead). |
| M1 | **fixed** | `DepthPlanePredictor.hpp` is marked INTERFACE ONLY. |
| W5, W6, M2 | **skipped** | W5: the launchers belong to other workstreams (idea 12 is being edited concurrently). W6: deleting build trees needs the user's permission. M2: the idea-07 claim is not re-checked here. |

**Verification:**
- `nosp_depthplane_label_tests`: 3696 checks / 0 failures in both `build-variants/depthplane` and `build/`.
- `ctest -R "depth_plane_labeler|builder|hierarchical_label|evaluator"` in `build/`: 7/7 passed. `depth_plane_labeler` now takes about 144 s under CTest.
- `run_all.bat --quick --force`: exit 4, 6 shells, best fixed D = 3 (0.93602) vs root-only 0.96252, pooled per-view gain 0.042–0.658 % over λ, 0/6 shells ≥ 1 %. This is a smoke run and not a gate decision.
