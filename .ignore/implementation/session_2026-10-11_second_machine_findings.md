# Session findings: second machine (2026-10-11)

This session worked down the open items of `session_2026-10-16_findings.md` §6.59–6.64 on a second Windows machine (VS 2022 / MSVC 14.44, MinGW g++ 14.2, Python 3.9.13, torch 2.8.0+cpu). All §6.59–6.64 items are now closed. Every new issue, bug, open question and ambiguity found along the way is a backlog entry in `.ignore/todo/todo.md`, section *Second-machine session findings (2026-10-11)*, listed in §10.

Related: `session_2026-10-16_findings.md` §6.60 (status log), `secondary_benefits_findings.md` (off-target wins), `plan_strict_warning_flags_enforcement.md` §6 "MSVC verification".

## 1. Environment restored

`external/` is git-ignored and was absent, so the build used stubs and the tests could not link. It was restored as follows:

| Library | Revision | Notes |
|---|---|---|
| ONNX Runtime | 1.30.0, commit f2c39fe2 | Matches the vendor audit |
| nlohmann/json | 3.11.3 | Single header |
| tinybvh | 1.9.0 (parent of the 1.9.1 bump, 98a3cb4^) | Headers + LICENSE |
| madmann91/bvh, attcs/Octree, sparse_spatial_hash, Indexicon | Upstream HEAD | Original revisions were never recorded |

- **Indexicon patch:** HEAD redefines `FixedVector` when `rtree_mbr.hpp` and `kdtree.hpp` are included together. Patched locally with the existing `FIXED_VECTOR_DEFINED` guard (recorded in its `VENDOR.md`).
- **Restore script gaps:** `scripts/setup_dependencies.ps1` does not fetch tinybvh or nlohmann, and clones the header libraries unpinned (entry `external-vendor-revisions-unpinned`).

## 2. Warning levels: MSVC verified, GCC re-checked (`warning-levels-unenforced-and-msvc-unverified`, closed)

- **First MSVC `/W4 /permissive- /WX` build:** 187 failed TUs after the restore. Fixes, all behaviour-preserving:
  - `#pragma GCC diagnostic` blocks guarded by `#if defined(__GNUC__)` (8 TUs).
  - `_CRT_SECURE_NO_WARNINGS` on `nosp_warnings` for MSVC.
  - `/wd4127` only on targets that compile `tests/` sources.
  - 6 explicit casts.
  - `T{}` instead of `(T){}` in `main.cpp`.
  - `<algorithm>` added to `SymmetricEigen3.hpp`.
  - MSVC `push/disable(4702)/pop` around the tinybvh and bvh/v2 includes.
- **Clean full MSVC build:** 1,834 steps, 0 failures, 0 compiler warnings. CTest under the VS environment: **208/208** (re-run after all later edits: still 208/208).
- **GCC 14.2 `-Wall -Wextra -Werror`** (new `gcc` preset): 0 warnings after one fix (`test_forced_build_model.cpp:240` range-for copy, `-Wrange-loop-construct`). GCC CTest: 207/208. The failing test is `camera_quaternion`; see §9.
- **New presets:** `msvc` (`build-variants/msvc`) and `gcc` (`build-variants/gcc`).
- **Logs:** `.ignore/benchmark_results/msvc_verification_second_machine/`.

## 3. Tests and tools fixed (portability)

| Test / tool | Cause | Fix |
|---|---|---|
| `audit_citation_lint` | `adaceea` deleted files that 3 audits cite | 4 rows baselined (18 → 22) |
| `--write-baseline` of both ratchet lints | `write_text(newline=)` needs Python 3.10 | `write_bytes` |
| `examples_manifest_lint` | Newer CMake writes test names as `[=[...]=]` | Regex widened |
| `examples_manifest_deterministic` | Plain `cmake` / no make program outside a VS prompt | Uses the cache's `CMAKE_COMMAND` and `CMAKE_MAKE_PROGRAM` |
| `viewer_unit` | `sys.stdlib_module_names` is Python 3.10+ | Fallback by spec origin |
| `training_replay_model(_bound)` | Git-ignored `.ignore/training_runs/` run absent | That block SKIPs when the directory is missing |

## 4. INT8 Model 2 (`int8-model2-artifacts-stale`, closed)

The owner deleted the artifacts in `adaceea`. The entry is closed in both files, with the regeneration command recorded. The decoded-identity failure (28/32 and 18/32) is kept in §6.61 of the 2026-10-16 findings.

## 5. Playground ideas 02–06 re-run

The on-disk verdicts predated `_shared` / flow edits, so `playground_integrity_selftest` failed. All five re-ran on current code (MSVC binaries) and are FAIL, as before:

- **02–05:** key metrics identical.
- **06:** moved slightly. Mean η (interleaved) went from −1.59 to −1.52, and cap_holdout from −2.84 to −2.97. Gates were 0/6 both times (entry `idea06-metric-drift-across-runs`).
- **Integrity self-test:** passes.
- **Cost:** a fresh clone has no `playground/_cache`, so each idea regenerates its dataset (idea 04: 16 min).

## 6. Stanford Dragon and view-aligned depth slicing (`view-aligned-depth-slicing`, closed, criterion 3 unmet)

- **Install:** `python scripts/fetch_dragon.py` reads the PLY files straight from the npm `stanford-dragon@1.1.1` tarball (SHA-256 pinned) and writes `external/3d/dragon_res{1..4}.obj.txt`. Instructions: `external/3d/DRAGON.md`. Registry row: `.agents/dependencies.md`.
- **Benchmark hook:** the opt-in `NOSP_EXTRA_CONTRAST_MESH` / `NOSP_EXTRA_CONTRAST_POSES` variables in `test_bunny_view_depth_headroom.cpp` run any OBJ through the contrast methodology.
- **Criterion 3** (box-test reduction vs the median world axis, top-quartile views):

  | Mesh | Triangles | Reduction | Pose wins vs best world axis |
  |---|---|---|---|
  | Bunny | 4,968 | **−1.48 %** | 0/48 |
  | Dragon res4 | 11,102 | **−3.57 %** | 0/48 |
  | Dragon res3 | 47,794 | **−3.07 %** | 0/48 |

  The target is ≥ +15 %. The bunny's recorded −4.13 % is stale (entry `view-depth-bunny-figure-stale`).
- **Owner decision:** closed with criterion 3 unmet. The plane's purpose (near/far ordering for occlusion) moves to `occlusion-aware-near-far-split` (follow-up entry `view-aligned-occlusion-measurement`).

## 7. Model 1

### 7.1 Cost scale (`hybrid-curriculum-raw-cost-objective`, closed)

`HybridMultiTaskLoss(cost_scale=...)` and `train_model1.py --cost-scale` (default `c_best`). Both scales are reported as `loss_cost` / `loss_cost_norm`, along with the degenerate-span share.

At α = 1 (seeds 42 / 1337 / 2024):

| Scale | Val loss | E[C]/C_best | Offset MAE | Axis accuracy |
|---|---|---|---|---|
| raw | ~39,800 | ≈ 1.0095 | 0.087 / 0.149 / 0.098 | 82.9 / 75.5 / 82.0 % |
| c_best | 1.36–1.41 | ≈ 1.0137 | 0.082–0.084 | 82.4–84.6 % |

The choice is `c_best`. The constructor default stays `raw` so the parity tests are unedited (entry `hybrid-loss-default-scale-ambiguity`).

### 7.2 Reporting additions

`model1.evaluate` now also reports:
- `cost_ratio_sah`, `best_constant_cost_ratio_sah` and `regret_vs_best_constant`, printed by `model1_generalizer.py`.
- `tie_aware_axis_accuracy`: the predicted axis is within 1 % of the optimum.

### 7.3 Fifth loss: `near_tie_ce`

Soft axis CE against a uniform target over the near-tied axes (the labeler's 1 % rule), with 2 unit tests. On the bunny, 21.8 % of views have one best axis, 75.1 % have two within 1 %, and 3.2 % have three. In the sweep it lowers exact axis accuracy (~0.70); tie-aware accuracy stays 0.97+.

### 7.4 Hyperparameter tuning (owner unfreeze) and closure (`model1-generalizer`, closed as re-scoped)

- **Tool:** `tools/training/model1_tune.py`. The trial space is declared in `space.json` before any run, selection uses the validation split only, the gate is judged on test over seeds 1337 / 2024 / 7, and runs resume from `results.jsonl`. Results: `.ignore/training_runs/model1_tune*/results.jsonl` (git-ignored).
- **Round 1** (25 trials): 5 losses, width {128, 256, 512} × depth {2, 4, 8}, Fourier bands {2, 3, 4, 6, 8, 10}, lr, weight decay, offset weight, a 300-epoch run.
- **Round 2** (12 trials): bands {0, 1, 2} × {hard_ce, expected_cost} × width {64, 128}, patience 60.
- **Best:** test axis accuracy 0.82–0.85, MAE 0.073–0.083. **Every confirmed config passes on 0/3 seeds.**
- **Ceiling:**

  | Predictor (interleaved test split) | Axis accuracy | Offset MAE |
  |---|---|---|
  | 3-nearest-neighbour lookup, no training | 0.836 | 0.074 |
  | Best tuned network | 0.838 | 0.080 |
  | Constant | 0.559 | 0.135 |

  Test views are 2.9° from the nearest training view, and the near-tied labels flip faster than that spacing.
- **Owner decision:** closed as re-scoped, with the gate unchanged and recorded as unmet. A cost-based gate is the new entry `model1-cost-gate`.
- **Side benefit:** `expected_cost` with 1 band has the lowest cost of any run (E[C]/C_best 1.0068) and the lowest MAE (0.073).

### 7.5 Training test suite

413 passed, 4 skipped, 2 failed. Both failures are in `test_train_model1_console_utf8.py`: torch 2.8's exporter no longer prints the ✅ glyph that the test's control needs (entry `console-utf8-test-torch-version`).

## 8. Side benefits

All are collected in `secondary_benefits_findings.md` and marked `⭐ SIDE BENEFIT` on their entries. Highlights:
- **View-aligned plane:** at long range (≥ 9 bunny radii) it beats SAH on 39 % of views, and its near cell is small (18.6 % vs 33.5 %).
- **c_best scale:** better labels.
- **Fewer Fourier bands:** extrapolate better.
- **INT8:** 2× smaller files.
- **MSVC port and first Debug pass:** found real bugs.

## 9. Issues and bugs found (each is an entry, §10)

- **`camera_quaternion` golden is toolchain-dependent:** camera 4's legacy `rotW`, which is mathematically zero, is `6.12323426e-17` in the golden (MSVC, g++ 16.1) but `6.12303177e-17` under g++ 14.2. This is a libm residue, independent of `-ffp-contract`.
- **`ablations.py` produces fabricated metrics:** it trains on random tensors and computes η, p10 η and regression % from hand formulas (its dry-run path is formula-only too). Its outputs must never be cited.
- **The headroom test writes `bench_out/` into the working directory:** run from the repo root, it creates an untracked `bench_out/` there.
- **`build/`'s compiler depends on `PATH`:** the `release` preset pins no compiler. On this machine `build/` is MSVC, on the original machine MinGW, so verdict binaries differ by machine.
- **CTest's Python is 3.9:** `.agents/dependencies.md` says Python ≥ 3.10, and several tests assumed 3.10+.
- **Concurrent sessions edit the todo files**, and line endings drift between CRLF and LF (autocrlf).
- **Low disk space** on C: (about 1.9 GB free) stopped one GCC build. This is environment only, not an entry.

## 10. New backlog entries

All in `.ignore/todo/todo.md`, section *Second-machine session findings (2026-10-11)*:

| Entry | Kind |
|---|---|
| `model1-cost-gate` (also in `todo_models_ml.md`) | Open question: judge Model 1 by cost |
| `model1-tie-aware-criterion` | Ambiguity: should tie-aware accuracy count |
| `view-aligned-occlusion-measurement` | Follow-up: measure S_ff for the view-aligned plane |
| `view-depth-bunny-figure-stale` | Ambiguity: −4.13 % recorded vs −1.48 % measured |
| `fourier-band-count-more-seeds` | Follow-up: confirm "fewer bands generalize better" |
| `camera-quaternion-golden-toolchain` | Bug: golden pins a libm residue |
| `console-utf8-test-torch-version` | Bug: test depends on torch's exporter glyph |
| `ablations-fabricated-metrics` | Bug: rule-9 risk in `ablations.py` |
| `external-vendor-revisions-unpinned` | Issue: `external/` not reproducible |
| `release-preset-compiler-unpinned` | Ambiguity: `build/` toolchain follows `PATH` |
| `ctest-python-version-mismatch` | Ambiguity: 3.9 vs the documented ≥ 3.10 |
| `headroom-test-bench-out-cwd` | Issue: stray `bench_out/` |
| `idea06-metric-drift-across-runs` | Ambiguity: idea 06 numbers moved on re-run |
| `hybrid-loss-default-scale-ambiguity` | Ambiguity: constructor default `raw` vs chosen `c_best` |
| `todo-files-line-endings-and-concurrency` | Issue: mixed endings, concurrent edits |
