# Plan: idea 186, clean Gate 0 retry of idea 34

Status: PLAN, 2026-11-25. **OWNER'S CHOICE (multiple choice, 2026-11-25): 34's Gate 0 unchanged (5 %); kMin 64 is the gated arm, 16 and 1 reported.** (The line that follows was written before that choice.) Folder `playground/186_directional_buckets_clean_gate0/`. The gate is 34's Gate 0, unchanged.
One point of the brief waits for the owner (section 2, point 1). Nothing built, nothing run. Every figure comes from
idea 34's files and recorded outputs.

## 1. What 34 did at Gate 0, and why it failed

- **Search.** Per (scene, face), 72 candidates: SAH root x 5 alphas x 3 leaf sizes, then 57 forced roots at the best of
  those (`cpp/include/nosp/dsb/DsbCollect.hpp:5-9`).
- **Same rays for build and selection.** Each candidate is built on the P_L face rays and scored on the same workload
  (`DsbCollect.hpp:215-218`); the winner is the lowest of those scores (`:136-141`).
- **Gate number.** The winner is rebuilt on P_L rays and scored once on P_E (`DsbCollect.hpp:252-256`). Pooling is
  `1 - sumD / sumS` (`:373`).
- **Builder settings.** `cfg.kMin = 1` and `cfg.leafSizeCold = max(leafSize, 16)` (`cpp/src/DirectionalTreeBuilder.cpp:63-64`).
  A node that no build ray enters becomes a leaf of up to 16 triangles.
- **Result.** Pooled +1.05 % on P_E against 5 %, per scene from -3.46 % (S04) to +2.90 % (S05).
- **In-sample gap.** The same winners pool to +5.65 % on their own P_L rays.
- **Cause.** Two defects stacked: selection on the build rays, and fat leaves wherever the sparse build rays miss. P_E is
  four times denser per pose and lands in those leaves.

## 2. Where the backlog brief disagrees with the code

1. **"kMin from 16 to 64".** kMin is 1 in 34, not 16 (`DirectionalTreeBuilder.cpp:63`). The 16 is the cold-leaf floor on
   the next line. The owner says whether 64 is the gated value; assumed yes, with 16 as a reported arm.
2. **"Static tree kept as a candidate".** It already is (candidate id 1; alpha 0 is bit-identical to the default SAH
   build). It never won because selection was in-sample. 186 needs a test for this, not new code.
3. **"About 30 CPU minutes".** 34's collect took 917 s wall on 7 scene threads. The full run here is about 65 minutes
   (the gate arm alone about 25).
4. **"-2.17 % on fresh rays"** (`.ignore/todo/todo.md:755`). No file in 34's output has this number; the recorded fresh
   figure is +1.05 %. The +5.65 % is confirmed.
5. **"Cold leaf size = leaf size"** is legal for the builder (`PathWeightedBuilder.cpp:588`).
6. **Expectation.** The old builder reached only 5.65 % on its own rays, so honest selection will most likely read 2 to
   4 %. A FAIL is the likely outcome.

## 3. What 186 changes, and what each change separates

| Change | Detail | What it separates |
|---|---|---|
| Three pose sets | P_B is 34's P_L (seed 1001). P_S is new (seed 3003, same size). P_E is unchanged (seed 2002). | Removes the selection bias. A tree that only fits its own rays loses to the static tree on P_S and the face scores 0, not negative. |
| Cold leaf = leaf size | Regions without rays are subdivided by plain SAH down to the leaf size. | Removes the fat-leaf penalty, which belongs to the builder, not to the idea. |
| kMin 64 | Ray weighting acts only where at least 64 rays give a stable estimate. | Removes noise fitting in thin nodes. |
| Static candidate | Id 1, unchanged. | Sets the per-face floor at the baseline on selection rays. |

Everything else stays as in 34: scenes, candidate space, two-stage search, scoring, pooling, threshold.

## 4. Arms and baseline

- **Baseline:** static SAH, scored on P_E, as in 34.
- **G (the only gated arm, fixed in code before any run):** new builder (kMin 64, cold = leaf), build on P_B, select on
  P_S, score on P_E.
- **R0 (reported):** 34's recorded 1.05 %.
- **R1 (reported):** old builder (kMin 1, cold 16) with P_S selection. G minus R1 is the builder's share; R1 minus R0 is
  the selection's share.
- **R2 (reported):** kMin 16, cold = leaf, P_S selection.
- **C_leaf (control):** one non-directional tree per scene, leaf in {2, 4, 8}, chosen on P_S.
- **C_all (control):** one path-weighted tree per scene built on all six faces' P_B rays.
- Each arm also reports its winner's improvement on P_B, P_S and P_E: the overfit gap.

## 5. The gate, quoted unchanged

From `playground/34_directional_scene_buckets/README.md:62`:

> **Gate 0 (pre-check, no training):** the direct-optimized buckets (E1) must improve the pooled mean ray composite on the P_E workloads of S01-S07 over static SAH by at least 5 %. Otherwise the flow ends **FAIL "NOTHING TO LEARN"** (exit 4) and nothing is trained.

- The constant is `GATE0_MIN_IMPROVEMENT = 0.05` (`scripts/run_flow.py:50`).
- 186 evaluates it by running 34's own `build/bin/dsb_collect.exe gate0 --threshold 0.05` on a file the new tool writes in
  34's row format. The gate arithmetic is therefore 34's binary.

## 6. Stages

| # | Stage | What it does | Estimate | Timeout |
|---|---|---|---|---|
| 0 | Build | `cpp/build_tool.bat` builds `nosp_x186_dsb_gate0` into `build-variants/x186` | 5 min | 15 min |
| 1 | `build_check` | Tool present and newer than its sources; 34's folder hash recorded | 10 s | 2 min |
| 2 | `self_check` | Tool `--self-check` plus the replay check on S01 | 2 min | 6 min |
| 3 | `collect_gate_arm` | Arm G on S01-S07, 7 scene threads | 17 min | 30 min |
| 4 | `collect_reported_arms` | R1, R2, C_leaf, C_all; cannot touch the gate file | 40 min | 65 min |
| 5 | `gate0_summary` | 34's `dsb_collect gate0` on the gate file; report; verdict | 10 s | 2 min |

- Whole full run about 65 minutes. The gate is counted work, not wall time, so no quiet window is needed.
- `--quick`: S01 + S03 with 64 directions, about 2 minutes, wiring only, never a verdict.
- Build pattern: a standalone CMake project like ideas 156 and 72. It links `build/nosp_core.lib` and compiles five of
  34's sources in place, read only. The root `CMakeLists.txt` and `build/` are not touched.
- 34's `SearchFace` is called unchanged: its callback builds on P_B and returns the P_S score.
- Memory: P_E is about 300 MB per scene, about 2.1 GB at 7 threads, as in 34.

## 7. What each outcome means

- **G at 5 % or more, controls clearly lower: PASS.** The builder and the selection were at fault. Next is an owner
  decision on a new variant for 34's model stages; 186 trains nothing.
- **G under 5 % and above R1: FAIL.** The builder fix helps, but the ceiling of this candidate family is under the bar.
  The idea is at fault for this gate; 34 and 35 stay closed.
- **G about equal to R1, both low: FAIL.** Honest selection alone explains it.
- **G about equal to C_all or C_leaf:** any gain is not directional; six trees are not needed. On a pass, a REVIEW note.

## 8. Risks, and what would make a pass unearned

- Promoting R2 or any other arm after seeing P_E. Only G is gated; the arms are fixed in code.
- P_E read before final scoring, or P_S sharing poses with P_B or P_E.
- A pass that C_leaf or C_all also reaches: the tool reports the margin and adds a REVIEW line under 1 %.
- The copied builder drifting from 34's: the replay check requires old-settings costs on P_B to equal 34's stored rows.
- A stale `build/nosp_core.lib`, or engine changes since 2026-11-06: if the replay differs, INCOMPLETE, not a verdict.
- A broken tree: every winner is checked for closest hit against brute force on sampled rays.
- A pass is in counted tests only: no milliseconds, and memory is 7 trees against 1.

## 9. Files for the new folder

- `README.md`, `run_all.bat`
- `configs/gate.json` (arms, seeds, kMin, cold rule, scene ids; points at 34's `configs/scenes.json`)
- `cpp/CMakeLists.txt`, `cpp/build_tool.bat`
- `cpp/src/x186_builder.hpp` (copy of 34's builder with kMin and the cold rule as parameters), `cpp/src/x186_collect.hpp`,
  `cpp/src/nosp_x186_dsb_gate0.cpp`
- `scripts/run_flow.py`, `scripts/report.py`
- `tests/test_flow_static.py`, `tests/test_gate_rule.py`, `tests/test_tool_integration.py`

## 10. Tests

1. The x186 builder at (kMin 1, cold 16) is byte-identical to 34's builder on S01.
2. Alpha 0, leaf 4 under the new settings equals the default SAH build node for node.
3. With cold = leaf, no leaf exceeds the leaf size.
4. P_B, P_S and P_E share no camera position; seeds are 1001, 3003, 2002.
5. The build callback only ever sees P_B rays; the winner minimises the P_S cost and is never above static on P_S.
6. Replay: the old-settings P_B costs equal 34's stored rows.
7. Gate boundary through 34's binary on synthetic files: 4.99 % fails, 5.00 % passes.
8. The flow's gate text contains 34's sentence verbatim and the constant 0.05.
9. Two runs on S01 give identical bytes.
10. Brute-force parity of the winner trees.
11. 34's folder hash is the same before and after a run.
