# Audit: Recursive Node-Wise Predictor (idea 09)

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

- **Date:** 2026-10-09 15:29:13 EDT
- **Scope:** working tree on `master` (uncommitted). `include/nosp/neural/RecursivePredictor.hpp`, `src/neural/RecursivePredictor.cpp`, `tools/bench/recursive_eval.cpp`, `tools/training/{nosp_hier_features.py, train_recursive_predictor.py, eval_recursive_predictor.py, nosp_train/models_recursive.py}`, `playground/09_recursive_node_wise_predictor/{run_all.bat, configs/flow.yaml, scripts/run_flow.py, scripts/stages_recursive.py}`, `playground/_shared/env.bat`, parts of `tests/neural/test_recursive_predictor.cpp` and `tools/training/tests/test_hier_schema.py`, the full-run artifacts under `playground/_output/09_recursive_node_wise_predictor/`, and the `todo.md` entry.
- **Target/Oracle:** `playground/09_recursive_node_wise_predictor/CONTRACT.md` (frozen contract), `.ignore/implementation/plan_recursive_node_wise_predictor.md` (§1.2 scope, §5 acceptance criteria), `playground/PLAYGROUND_RULES.md`, `.agents/AGENTS.md`. The pasted session transcript's claims were checked against the code and against fresh measurements.
- **Method:** static read; CTest `hierarchical_labeler|hierarchical_dataset_exporter|recursive_predictor` run; pytest on `test_hier_schema.py` + `test_models_recursive.py` run; Python probes on the real full-run `trees.hier` (48 views); ONNX metadata inspection. No full build, no full ctest, no full pytest, no flow re-run.
- **Overall verdict:** **BAD**. The infrastructure is largely sound, but the headline gate result (PASS, ratio 0.6462) is computed on incorrectly assembled trees, with a camera-feature mismatch between training and evaluation.
- **Alignment score:** 66% (9 met, 7 partial, 3 missed of 19)

## Summary
The cost kernel, the ONNX graph contract, the loader validation and the flow plumbing are well built, and the 1e-4 profiler parity holds (re-measured). Three defects undermine the result the entry is ticked on. (1) `Predict` reads the preorder feature rows as if they were level-major, so the depth-2 tree's right child gets the prediction made for the left-left grandchild. This was confirmed on 48/48 views. (2) The Python training code decodes the camera pose with the wrong convention: its look direction is a median 64° (up to 161°) off the true one, while the C++ eval decode is exact. Training and evaluation therefore see different camera features. (3) At evaluation, child features come from the labeler's oracle tree, not from the predicted tree. The latency "miss" is also partly an artifact: each D=4 prediction runs the already 4-level unrolled graph 4 times. A single real Run measured p99 167.7 µs, under budget. Two pytest tests currently fail, and several documents (CONTRACT §3.6.1, `todo.md`, the eval docstring) are stale or wrong.

## Requirements Traceability
| ID | Requirement | Source | Verdict | Evidence (file:line) | Notes |
|----|-------------|--------|---------|----------------------|-------|
| R1 | `RecursiveTreeCost` = repo metric, parity ≤ 1e-4 vs `ProfileViewpoint` | explicit (CONTRACT §1, plan §5.3) | GOOD | `src/neural/RecursivePredictor.cpp:289-340`; CTest output `parity[grid-16x16] relative-delta=3.725e-08`, `parity[hand-rays] 0.000e+00`, `parity[degenerate-root] 0.000e+00` | Verified |
| R2 | Frozen `nosp::neural` API (§2.2) | explicit | GOOD | `include/nosp/neural/RecursivePredictor.hpp:111-335` | Additive members (`Config` ctor, `GetConfig`, `UsingMockStep`) are documented as additive |
| R3 | `BuildPredictedTree` / `Predict` build the tree implied by per-node predictions | explicit (§2.2) | BAD | `RecursivePredictor.cpp:1044-1054`, `:362-389`; header `:153`, `.cpp:357-361` | B1 |
| R4 | `node-feature-schema` mirrored bit-for-bit in both languages | explicit (§3.3, plan §1.2) | BAD | `tools/training/nosp_hier_features.py:385-405` vs `tools/bench/recursive_eval.cpp:129-144` | B2; lane 22 also diverges in quick mode (B6) |
| R5 | `recurrent-hidden-state`, unrolled to a fixed depth, static shapes | explicit | GOOD | `nosp_train/models_recursive.py:464-515`; both graphs have `levels=4`, 4 `Gather` ops | Verified via metadata |
| R6 | `batched-node-inference`: one Run per level, never per node; zero alloc in `StepLevel` | explicit (§2.2, §4.1) | MEDIUM | `RecursivePredictor.cpp:919-1011`, `:1044-1051` | Never per node, but runs the full unrolled graph `levels` times (B4) |
| R7 | `depth-latency-budget`: measured D=4 P99 < 200 µs, or an honest negative | explicit (plan §5.4) | NEEDS WORK | `RecursivePredictor.cpp:1087-1091`; `test_recursive_predictor.cpp:1005-1034`, `:1165-1182` | Wrong measured unit (B4); vacuous mock assertion (B7) |
| R8 | `nosp_hier_datagen` CLI (§2.3) | explicit | MEDIUM | `tools/bench/hier_datagen.cpp` (grep only); `full/02_hier-datagen/hier_datagen.log` | Artifact is valid (48 views / 720 nodes, parsed by 3 readers); source not fully read |
| R9 | Python `NOSPHIE` reader, validation tiers (§3.1, §3.1.1) | explicit | GOOD | pytest `test_hier_schema.py`: corruption/round-trip cases pass | Verified (by tests) |
| R10 | Trainer: held-out split, `CE+MSE+BCE`, run-dir line, outputs | explicit (§3.5) | GOOD | `train_recursive_predictor.py:162-177`, `:198-249`, `:404-463` | Inherits B2's bad camera features |
| R11 | ONNX graph contract §4 (names, shapes, metadata); C++ `Load` validates | explicit | GOOD | `models_recursive.py:541-585`; `RecursivePredictor.cpp:726-849`; CTest `wrong-shape probe refused ... [15, 25]` | Verified |
| R12 | Gate evaluator: held-out only, C++ measures, report, exit codes | explicit (§3.6) | MEDIUM | `eval_recursive_predictor.py:798-890` | B8, W2, M1, stale docstring (W1) |
| R13 | Gate measures the recursive *prediction*'s depth-2 vs depth-1 cost on held-out views | explicit (§0, plan Done-when) | BAD | `recursive_eval.cpp:408-493` | B1 + B3 make the measured d2 tree not the model's prediction |
| R14 | Flow: Pipeline, one deciding stage, exit codes, `verdict.json`, working `--quick` | explicit (RULES §2-8, §5) | MEDIUM | `run_flow.py:58-77`; `stages_recursive.py:155-161`, `:180-239` | Quick eval uses the wrong ray grid (B6) |
| R15 | Full verdict carries `meanCostRatio_d2_d1`, `viewsImproved`, `viewsTotal`, `axisAccuracy_holdout`, `latencyP99_us_D4` | explicit (plan §5.5) | GOOD | `full/verdict.json` (`latencyP99_us_D4: 2161.6`) | The value measures the 4×-Run unit (B4) |
| R16 | Verification bar: clean build, ctest green, pytest green | explicit (§6) | MEDIUM | pytest: `2 failed, 124 passed`; targeted ctest 3/3 passed | B5; full build not run here |
| R17 | Measured-or-absent; reports/docs match reality | explicit (plan §2.5) | MEDIUM | `CONTRACT.md:382-409`, `eval_recursive_predictor.py:30-58`, `todo.md:1113-1121` | W1 |
| R18 | Frozen contracts untouched (`nosp_schema.py`, `NOSPHIE` v1) | explicit (§6.4) | GOOD | `git diff --quiet` on `nosp_schema.py`, `HierarchicalDatasetExporter.hpp` → unmodified | Verified |
| R19 | Zero allocation in `StepLevel` / `RecursiveTreeCost` after warm-up | explicit (§2.2) | GOOD | `RecursivePredictor.cpp:298-307`, `:969-1007` | Static; B9 is a separate UB nit |

Score: met = R1 R2 R5 R9 R10 R11 R15 R18 R19 (9); partial = R6 R7 R8 R12 R14 R16 R17 (7); missed = R3 R4 R13 (3). (9 + 0.5×7) / 19 = 65.8%.

## Findings

### Bugs

#### B1 [Critical] `Predict` treats preorder rows as level-major: the depth-2 right child gets the wrong node's prediction. `src/neural/RecursivePredictor.cpp:1044-1054`. Verified
- **What:** the batch rows are the label tree's nodes in **preorder** (`recursive_eval.cpp:414-470`; the training data uses the same layout). `Predict` copies rows `[2^L-1, 2^(L+1)-1)` into `levelMajorScratch`, and `BuildPredictedTree` indexes children as `2k+1 / 2k+2` (heap / level-major, `:385-386`). Preorder and level-major only coincide for ≤ 3 nodes. The comments claiming they "coincide for a full binary tree" (header `:153`, `.cpp:357-361`) are false.
- **Trigger/Impact:** for `levels=2`, row 2 becomes the root's right child. On the full-run `trees.hier`, label row 2's parent is node 1 (the left-left grandchild) in **48/48 views** (probe output: `parent of label row 2 ... [1] count parent==1: 48`). Every depth-2 tree in the gate therefore splits its right child with a prediction made for a different node. The 0.6462 ratio does not measure the model's depth-2 prediction.
- **Fix:** derive each row's level-major slot from `parentIndex` (first child under a parent = `2k+1`, second = `2k+2`) before calling `BuildPredictedTree`, or build the tree directly from preorder rows using child links. For example:
  ```cpp
  // slot[0] = 0; for i in 1..n: p = parentIndex[i]; slot[i] = 2*slot[p] + (firstChildSeen[p]++ ? 2 : 1);
  // levelMajor[slot[i]] = splits[i] for slot[i] < internalNodes
  ```
  Then add a CTest with a 7-row preorder batch whose rows 2 and 4 carry distinguishable splits.

#### B2 [Critical] Python training decodes the camera pose with the wrong convention, so training and eval camera features disagree. `tools/training/nosp_hier_features.py:385-405`. Verified
- **What:** Python computes `forward = rotate(-Z, q)` and `up = rotate(+Y, q)` (the TrajectorySmoother convention). The `.hier` pose is written as `q = Ry(yaw)·Rx(pitch)` with direction `(cos p cos y, sin p, cos p sin y)` (`hier_datagen.cpp:95-137`), and the C++ eval inverts exactly that (`recursive_eval.cpp:129-144`).
- **Trigger/Impact:** measured on the full-run `trees.hier`, the angle between each decoded forward vector and the true look-at-centre direction is: Python min / median / max **6.09° / 64.07° / 161.06°**, C++ **0.00° / 0.00° / 0.02°**. Python vs C++ forward differ by a median ‖Δ‖ of 1.06, and up vectors by a median of 0.49. Camera lanes 3-8 are wrong for every training sample and correct at evaluation, a train/serve skew on the model's "view-conditioning" input. `test_hier_schema.py:968-979` asserts the wrong convention (identity quaternion → −Z), so the test protects the bug. The `todo.md:1118` claim of "mirrored C++/Python ... 1e-6 agreement test" is not true across languages.
- **Fix:** port the C++ inverse (`yaw = 2·atan2(rotY, rotW)`, `pitch = 2·atan2(rotX, rotW)`, world-up with the near-pole fallback). Fix the test to expect `+X` for identity. Add a real cross-language parity test: a C++ `--dump-features` on `nosp_recursive_eval` versus `build_view_samples` on the same `.hier`, all 36 lanes compared.

#### B3 [High] Evaluation features describe the labeler's oracle tree, not the predicted tree. `tools/bench/recursive_eval.cpp:408-470`. Static
- **What:** each row's triangle subset and bounds come from the label record's splits (`p.axis`, `p.t`, `node.bounds`). The children the model predicts on are the children of the **labeler's** root split, whatever root split the model itself predicted. `rayCount` (lane 22) is also a label-tree measurement.
- **Trigger/Impact:** whenever the predicted root differs from the label root (holdout axis accuracy is 0.5714, so this is common), the depth-2 child predictions are conditioned on nodes that do not exist in the predicted tree. That is oracle leakage into the gate the contract says measures "the depth-2 recursive prediction".
- **Fix:** run inference autoregressively. Predict the root, classify with the predicted `(axis, t)`, compute the children's features from the predicted children's subsets and boxes, then predict the next level. This also gives "one Run per level" (§2.2) a real data dependency. Contract §4.1 currently says a single Run, so this is a **contract decision for the user** (see Prioritized Action List).

#### B4 [High] The latency figure times `levels` full Runs of a graph that is already unrolled to 4 levels. `RecursivePredictor.cpp:1044-1051`, `:1087-1091`; `recursive_eval.cpp:521-530`. Verified
- **What:** CONTRACT §4.1(2) says one Run of the unrolled graph executes all levels and is the measured unit. `Predict` and `MeasureLatency` call `StepLevel` (one Run each) `levels` times, and every Run returns identical outputs for the stateless §4 graph. Both graphs carry `levels=4` with 4 Gathers (verified via `onnx` metadata).
- **Trigger/Impact:** CTest with the real probe graph: `MeasureLatency(1)`, which is one full D=4 inference, gives **mean 71.3 µs / p99 167.7 µs**; `MeasureLatency(4)` gives mean 297.7 / p99 611.7 µs. The flow's `latencyP99_us_D4: 2161.6` also includes `BuildPredictedTree` heap allocations inside the timed loop. The "depth-latency-budget NOT MET" record is based on a 4×-redundant unit. On this single measurement, under the contract's own definition, the budget is met. It is one noisy run on a shared machine, so re-measure before claiming either result.
- **Fix:** have `Predict` issue one Run when the loaded graph's `levels` metadata is at least the requested depth (read `metadata_props` in `Load`). Time only the inference in `MeasureLatency` and the CLI. Re-measure and correct `todo.md`.

#### B5 [Medium] pytest is red: two tests pin the old CLI interface. `tools/training/tests/test_hier_schema.py:1706`, `:1951`. Verified
- **What:** the C++ CLI now advertises `--latency-repeats` and prints a `LATENCY_JSON` line. `test_latency_flag_probe_reads_the_real_binary_and_caches` still expects `--iterations`, and `test_real_evaluator_integration` asserts `"view" in record` for every parsed object, including the `LATENCY_JSON` payload.
- **Trigger/Impact:** `2 failed, 124 passed` on the two recursive test files. The transcript's "pytest 331 passed / 3 skipped" no longer holds.
- **Fix:** expect `--latency-repeats`; filter per-view records by the `view` key (see B8).

#### B6 [Medium] Quick-mode eval omits `--rays`, so costs are measured on a 64×64 grid against an 8×8-ray `.hier`. `playground/09_recursive_node_wise_predictor/scripts/stages_recursive.py:155-161`. Static
- **What:** `hier_datagen` is passed `--rays ctx.p["rays"]` (8 in quick mode), but `recursive_eval` never forwards it. The C++ CLI then defaults to 64, and it documents that `--rays` must match the producer (`recursive_eval.cpp:51-52`).
- **Trigger/Impact:** quick runs measure costs on different rays than the labels, and lane 22 becomes `rayCount/4096` at eval versus `rayCount/64` (root rayCount) in training. Full mode is unaffected (64 = 64; root rayCount measured as 4096 on all 48 views).
- **Fix:** add `"--rays", str(ctx.p["rays"])` to the eval command (`eval_recursive_predictor.py` already accepts `--rays`).

#### B7 [Medium] The CTest latency-budget assertion passes vacuously on the mock step. `tests/neural/test_recursive_predictor.cpp:1005-1034`. Verified
- **What:** `TestLatencyBudget` loads the mock explicitly (`Load(path{})`) and asserts `p99 < 200 µs` on it (measured 0.100 µs). The real-ORT result is only printed (`:1178-1182`).
- **Trigger/Impact:** `recursive_predictor` reports `Checks: 471, Failures: 0`, so "ctest green" is silent about the sub-task it claims to cover. CONTRACT §3.6.1 says CTest "reports the honest negative result", but it only prints it.
- **Fix:** assert on the real graph when one is available (with B4 fixed), or remove the mock-path CHECK and label the line as informational.

#### B8 [Low] `parse_view_records` takes the `LATENCY_JSON` payload as a view record. `tools/training/eval_recursive_predictor.py:226-250`. Verified
- **Trigger/Impact:** `full/05_eval/eval.log` prints "evaluator reported 49 view(s)" for 48 views. The gate is unaffected because the view index lookup skips it, but B5's failing test is caused by it.
- **Fix:** skip lines starting with `LATENCY_JSON`, or keep only objects that carry `view`.

#### B9 [Low] `std::copy` onto itself during `MeasureLatency` on the ORT path. `src/neural/RecursivePredictor.cpp:1072-1090` → `:970-971`. Static
- **What:** `MeasureLatency` passes spans over `nodeFeatureBuf` / `cameraFeatureBuf` into `StepLevel`, which copies them into the same buffers. `std::copy` requires `d_first ∉ [first, last)`, so this is formally undefined behaviour.
- **Fix:** skip the copy when `nodeFeatures.data() == nodeFeatureBuf.data()`, or keep separate neutral input buffers.

#### B10 [Low] The CLI's `axis_matches_label` compares nodes of two different trees by index. `tools/bench/recursive_eval.cpp:497-503`. Static
- **What:** index `n` of `predicted.splits` (compacted preorder of the predicted tree) is compared with label node `n`. The two trees generally have different shapes, so the same index is not the same node. The gate report does not consume this value.
- **Fix:** compare along matched tree paths, or delete the fields.

### Needs Work

#### W1 [High] Stale or false documentation and status. `CONTRACT.md:382-409`, `tools/training/eval_recursive_predictor.py:30-58,88-95`, `.ignore/todo/todo.md:1113-1121`, `playground/09_recursive_node_wise_predictor/run_all.bat:3`
- **Gap:** CONTRACT §3.6.1 and the eval docstring say the CLI has no `LATENCY_JSON` or `runtime` field and uses `--iterations`, but the shipped binary has both (the full run reported `"source": "explicit", "runtime": "onnx", samples 200`). `todo.md` quotes 426 CTest checks (now 471), pytest 320 passed (now 2 failures), latency figures from an earlier binary, claims feature parity across languages (false, B2), and lists follow-up (b) as open (it is done). The `run_all.bat` comment still describes the stub.
- **Work required:** 1. After B1-B4 are fixed, rewrite §3.6.1 as historical or delete it. 2. Update the eval docstring. 3. Re-record the `todo.md` status from fresh measurements, re-open `node-feature-schema` until B2 is fixed, and qualify the Done-when as unverified until the gate is re-run. 4. Fix the `run_all.bat` comment.

#### W2 [Medium] The latency probe re-runs the whole evaluation. `tools/training/eval_recursive_predictor.py:845-858`
- **Gap:** the CLI always times D=4, whatever `--levels` is (`recursive_eval.cpp:509-545`), so the second invocation repeats every view's work for a figure the first call already produced.
- **Work required:** 1. Use the first invocation's `LATENCY_JSON`. 2. Delete the probe block.

#### W3 [Low] Observation: the frozen gate cannot distinguish the model from a heuristic. `CONTRACT.md:25-27`
- **Gap:** with a leaf cost of `ci·|T|·|R|`, almost any non-degenerate depth-2 split costs less than depth-1, so a ratio below 1.0 says little about learning. This is not a violation, because the gate is frozen by rule 4.
- **Work required:** 1. Report a heuristic depth-2 comparator (longest-axis median split) and the label tree's own depth-2 cost beside the gate, without changing it.

#### W4 [Low] Backlog bookkeeping. `.ignore/todo/todo.md:489-491`
- **Gap:** plan Stage 5 Item 3 closes `hierarchical-dataset-python-reader`, but its three sub-tasks are still `[ ]`.
- **Work required:** 1. Tick them with evidence (pytest corruption matrix and fixture round-trip), or record why they stay open.

### Out of Scope / Misaligned

#### M1 Alias-key tolerance in the gate evaluator. `tools/training/eval_recursive_predictor.py:183-199`, `:213-223`
- **Why misaligned:** CONTRACT preamble: "do not rename, re-scope or invent parallel spellings". The evaluator accepts up to 7 spellings per frozen key (`cost`, `costLevels`, `viewpointId`, ...), so a renamed key in the binary would be silently accepted instead of failing.
- **Action:** DELETE
- **Details:** accept only `view`, `cost_depth{L}`, `cost_depth{B}`, and the `LATENCY_JSON` fields.

#### M2 Legacy `--iterations` spelling. `tools/bench/recursive_eval.cpp:215`; `eval_recursive_predictor.py:93-165`
- **Why misaligned:** the contract flag is `--latency-repeats`, which the binary now supports. The legacy alias and the `--help` probing are left over from the earlier transition.
- **Action:** DELETE (after B5 updates the tests)

### Good
- **Cost kernel parity is real and re-verified:** profiler parity is 3.7e-08 relative on a 256-ray grid and exact on the hand and degenerate cases (CTest output). The header documents the root-pop accounting (`RecursivePredictor.hpp:17-50`).
- **ONNX contract:** the graph is hand-built for byte-stable export (`models_recursive.py:391-586`). `Load` binds by name and validates shape and dtype, and rejects a wrong-shape probe with an actionable message (`RecursivePredictor.cpp:739-849`, verified).
- **Zero-alloc design:** persistent `Ort::Value`s, the user-buffer `Run` overload and a reused `RunOptions` (`RecursivePredictor.cpp:610-631`, `:870-899`, `:976-977`).
- **Measured-or-absent:** an unmeasured latency is omitted rather than written as `NaN`, `verdict.json` is strict JSON, and the summary parser uses same-line patterns (`stages_recursive.py:180-198`).
- **Fixture byte-stability** and **frozen formats untouched** (CTest fixture case; `git diff` clean on `nosp_schema.py` and the exporter header).
- **Flow structure** follows rules 2, 3 and 8: one deciding stage, an `Incomplete` result for missing binaries, and `--quick` writing `"mode": "quick"` with exit 4.

## Prioritized Action List
1. **B1:** fix the row-to-slot mapping in `Predict`, and add the 7-row preorder regression test.
2. **B2:** fix the Python camera decode, fix `test_hier_schema.py:968`, and add a C++↔Python 36-lane feature parity test on a real `.hier`.
3. **B3:** decide (user decision, since it changes CONTRACT §4.1) whether evaluation runs autoregressively on predicted-tree features. Recommended: yes, since that is what "the recursive prediction" means.
4. Retrain and re-run the **full** flow, and re-record the gate number. Until then, treat `PASS 0.6462` as unverified. This is a long run (the last train log reports 35,420 s), so get approval before starting it.
5. **B4:** measure one Run as the D=4 unit, then re-measure and correct the latency record.
6. **B5, B6, B7:** fix the stale tests, forward `--rays` in quick mode, and make the latency CTest meaningful.
7. **W1:** fix the documentation and status (CONTRACT §3.6.1, eval docstring, `todo.md`, `run_all.bat`).
8. **B8, B9, B10, W2, M1, M2, W3, W4.**

## Assumptions & Limits
- **Not fully read:** `tools/bench/hier_datagen.cpp` (grep only), `tools/training/nosp_hier_schema.py`, `scripts/verify_hier_format.py`, `scripts/crosscheck_hier_schema.py`, most of `tests/neural/test_recursive_predictor.cpp` and `tests/test_hier_schema.py`, the `CMakeLists.txt` stanzas (grep confirms the targets exist), and the 158-line `playground/_shared/stages.py` diff (it appears to serve other ideas).
- **Not run:** full `cmake --build --preset release`, full `ctest`, full pytest, `run_all.bat` (full or quick). Only the targeted CTests (3/3 passed, 62 s) and two pytest files were run.
- **Latency figures** are single runs on a machine where other agents were active; treat them as indicative, not final.
- **B3** was traced statically. Its effect on the ratio is unmeasured.
- **B1 and B2** were verified on the full-run `trees.hier`. Their combined effect on the gate ratio is unknown until the flow is re-run.
- The pasted transcript was used only as a list of claims to check. Where it conflicts with the code or with fresh measurements (pytest 331/3, CTest latency "failure", "no `LATENCY_JSON`"), this report follows the measurements.

## Resolution (2026-10-09, same session)

All findings were acted on. Verification: build of `nosp_recursive_eval`, `nosp_hier_datagen` and `nosp_recursive_predictor_tests` clean under `-WX`; CTest `recursive_predictor` 484 checks / 0 failures; full pytest `tools/training/tests/` 335 passed / 3 skipped; quick flow FAIL / exit 4 (smoke); full flow re-run from `train` PASS / exit 0.

| ID | Outcome |
|---|---|
| B1 | **Fixed.** New `AssignTreeSlots` maps rows to level-major slots from the parent links; `Predict` uses it and resets stale slots. CTest `TestAssignTreeSlots` covers it (a 7-row preorder layout, with the right child keeping its own split). Comments corrected. |
| B2 | **Fixed.** `camera_from_pose_record` now inverts the record's yaw/pitch encoding. The wrong test was corrected, and a round-trip test over 8 directions was added. New `test_cross_language_feature_parity_on_a_real_hier` compares C++ `--dump-features` with `build_dataset_samples` on all 36 lanes (≤ 5e-7 measured on the 720-node full file). |
| B3 | **Fixed (contract §4.1 amended).** `nosp_recursive_eval` predicts autoregressively: one `StepLevel` per level, with children built from the predicted split (`ClassifyTriangles`, tight boxes, labeler-style ray filtering). Found while fixing: the old label-tree reconstruction applied world-frame planes to scene-centred triangles; the dump path now classifies in world space. |
| B4 | **Re-framed by B3.** With autoregressive evaluation, one Run per level is required, so 4 Runs is the true D=4 unit. The CLI now times inference only, via `MeasureLatency(4, n)` (no tree assembly or allocations). Full run: mean 616.7 / p99 988.9 µs, so the budget is NOT met, and `todo.md` says so. |
| B5 | **Fixed.** The tests were rewritten for `LATENCY_JSON`, `--latency-repeats` and exact keys. |
| B6 | **Fixed.** The eval stage forwards `--rays`. |
| B7 | **Fixed.** The mock-path budget assertion was removed; the real-graph figure is reported as MET or MISSED. |
| B8 | **Fixed.** `parse_view_records` keeps only objects with an integer `view` (test added). |
| B9 | **Fixed.** Aliased input is used in place instead of being self-copied. |
| B10 | **Fixed.** Axis agreement is positional (same level-major slot, internal in both trees), documented. |
| W1 | **Fixed.** Updated CONTRACT §3.3, §3.6, §3.6.1 and §4.1, the eval docstring, both `todo` files, the idea README, `playground/README.md` and the `run_all.bat` comment. |
| W2 | **Fixed.** The duplicate probe invocation was removed. |
| W3 | **Fixed (reference only, gate unchanged).** Per-view `cost_heuristic` / `cost_label` and reference ratios were added to the report. Full run: model / heuristic 0.9717, model / label 0.9954. |
| W4 | **Fixed.** `hierarchical-dataset-python-reader` was ticked with test evidence. |
| M1 | **Fixed.** The alias spellings were deleted; only exact keys are read. |
| M2 | **Fixed.** `--iterations` was removed from the CLI (now an unknown flag, which is tested) along with the Python flag probing. |
| B11 (new) | **Fixed for 09.** `run_all.bat` expanded `%errorlevel%` inside a parenthesized block at parse time, so it always exited 0. Verified: the old logic returned 0 on a FAIL flow, the fixed one returns 4. The same pattern exists in 07, 13, 14, 15, 16 and 17; it was not changed there. |

**Re-measured gate:** PASS, mean ratio **0.6138**, 12/12 held-out views (supersedes 0.6462).
