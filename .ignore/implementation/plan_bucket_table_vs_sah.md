# Implementation Plan: Bucket table against SAH on unseen meshes (idea 57)

**Feature Name:** `bucket-table-vs-sah-idea`
**Plan Status:** 🟢 Built, no full run (2026-11-06). Tests and a quick smoke run only. The full run is the owner's call.
**Backlog entry:** `.ignore/todo/todo.md`, under the lead's entry `cached-partition-buckets`. This idea has no entry of its own yet. The owner should add one (with a `**Playground:**` line and a high-priority full-run sub-task), because this build was not allowed to edit `todo.md`.
**Playground:** `playground/57_bucket_table_vs_sah/`
**Isolation:** a separate idea. No file of another idea, `playground/_shared/`, `tools/training/`, `src/`, `include/`, `tests/` or `CMakeLists.txt` changes. They are imported or called.

---

## 1. Problem Statement & Scope

The bucket-table lead (`.ignore/benchmark_results/buckets_table_2026-11-05/`, summary in `batch_2026-11-05_summary.md`) cached 10 axis-plane trees on the bunny, chosen at the coverage knee, and switched between them by camera direction with K = 3 hysteresis. It needed no inference and no rebuild, and measured 0.987-0.998 x SAH (mean of per-frame ratios) on the six replay paths. It ran on one mesh and one seed, without a CI or a gate. This idea runs the same recipe, untuned, on three meshes the lead never saw, and gates them.

### 1.1 Gate (owner, 2026-11-06, `.ignore/owner_decisions.md` "Goal 2 decisions")

> for every mesh the lead never saw (dragon_res4, dragon_res3, suzane_lvl_1): over the six nosp_runtime_replay paths, pooled bucket cost / pooled SAH cost < 1, and the upper bound of its 95 % block-bootstrap CI < 1, and the upper bound of the same CI on pooled bucket cost / pooled best-single-tree cost < 1

- GateSpec: every `mesh`, min 3. Criteria `ratio_vs_sah < 1`, `ratio_vs_sah_ci_upper < 1`, `ratio_vs_single_ci_upper < 1`. Bunny is reported, not gated.
- CI: percentile, 10000 resamples, 30-frame blocks within each path, the same draws for all arms.

### 1.2 Premise checks (2026-11-06, before the flow was written)

- **The replay defaults are the lead's.** I replayed the lead's own `bunny.nospbkt` with `--path fast_orbit` and no other flag (300 frames, 32 rays, K = 3 plus margin by default). `buckets_fast_orbit.csv` and `buckets_fast_orbit_buckets.csv` came out byte-identical to the lead's. The buckets mode has no hysteresis flag: `BucketCacheConfig` defaults to K = 3 plus the one-cell margin, and the replay prints `hysteresis K=3 + one-cell margin`, which the flow checks.
- **The selection settings are the lead's.** `nosp_bucket_select --retention 0.9 --heldout-every 5 --max-buckets 32 --write-buckets ... --mesh external/3d/bunny.obj.txt` on the lead's dataset reproduced `suggestion.json` (apart from the dataset path), `bunny.nospbkt`, `buckets.csv`, `curve.csv` and `assignment.csv` byte for byte. Flat epsilon 0.005 is `RetentionConfig`'s default and has no flag. `suggestion.json` records it, and the flow checks it.
- **The selector binary is in `build/tests/`**, not `build/bin/`, because `CMakeLists.txt` declares `nosp_bucket_select` after the tests output-directory switch. Ideas 12 and 25 already call `build/tests` binaries, and the ledger records any executable inside the repository, so this is not blocked.
- **Best single tree, without engine changes.** `--buckets 1` is the greedy max-coverage pick, not the lowest-cost candidate. (On the bunny they happen to coincide: candidate 73, 1.00035 x SAH pooled over the 4800 selection poses.) There is no forced-list flag. The `.nospbkt` layout is documented in `BucketPartitionCache.hpp`, with zlib's CRC-32 (checked on the lead's file), and `Load` rebuilds trees from planes. So `bucket_core.py` writes a one-entry table. `AxisCandidatePlane` is `d = float(double(lo) + double(float(step) / 50.f) * (double(hi) - double(lo)))` on the provenance bounds. It reproduced all 10 lead planes and the look centre bit for bit. The flow repeats that check on every mesh before it writes the single table.
- **Suzanne.** 1968 quads. `LoadObjMesh` fan-triangulates them to 3936 triangles, and all three tools load it (`nosp_datagen` printed this).
- **Mesh pins (sha256):** bunny `e4bfe098…c88c`, dragon_res4 `11a9ab79…6313`, dragon_res3 `125311bc…af9eed`, suzane_lvl_1 `07449af5…8d49` (in full in `configs/bucket_table.json`). Dragon and Suzanne are git-ignored files.
- **Wall time.** Datagen probe, 48 records per mesh at 64 rays on 16 threads: bunny 36 ms per record, dragon_res4 69 ms, Suzanne 28 ms, dragon_res3 310 ms (47794 triangles). At 16 rays dragon_res3 took the same time, so tree builds dominate, not rays. So the full run needs about 7 + 31 + 3 min of datagen, plus seconds for selection, replay and the bootstrap, plus about 1 min for the shared hardware probe while PowerShell is hung. That is about 40-45 min.

### 1.3 Non-Goals

- No tuning of n, retention, hysteresis, rays or frames.
- No wall-time comparison and no swap cost.
- No new paths, and no second seed: the scatter ignores `--seed`.

## 2. Principles & Golden Rules

- Every number is measured by the repository's tools (rule 9). The single tree is a real tree, traced by the same replay tool.
- One decision path: `GATE_SPEC.evaluate` then `ctx.decide_gate` (rule 8 and integrity C4).
- The lead's settings are checked by the flow, not taken on trust: config, suggestion, and the full-run byte-reproduction of the bunny.

## 3. Baseline State

The lead exists only as `.ignore/benchmark_results/buckets_table_2026-11-05/`, with no flow. The tools exist: `nosp_datagen`, `nosp_bucket_select` (`build/tests`) and `nosp_runtime_replay --predictor buckets`.

## 4. Staged Implementation

### Stage 1: Contracts (done)
- `scripts/bucket_core.py`: `.nospbkt` read and write, the candidate plane, the best single candidate, the block bootstrap (`split_block_draws`) and the ratios.

### Stage 2: Flow (done)
- `scripts/run_flow.py`: the stages `meshes`, `datasets`, `select`, `single_tree`, `replay` and `summary` on `pipeline.Pipeline`.
- `configs/bucket_table.json`: meshes, pins, the lead's settings, thresholds, CI settings.

### Stage 3: Verification (done, except the full run)
- [x] `tests/test_bucket_table_vs_sah.py`: 41 tests on the formats, the plane parity against the lead's file, the bootstrap, the flow's checks and the GateSpec decision.
- [x] `run_all.bat --quick`: end to end, `mode: quick`, never a verdict.
- [x] `integrity.py 57_bucket_table_vs_sah`: not BROKEN.
- [ ] **HIGH PRIORITY (owner):** `playground\57_bucket_table_vs_sah\run_all.bat`, about 40-45 min. Then run `tools/docs/build_ideas_docs.py` again.

## 5. Risks

- A datagen rebuild before the full run regenerates the shared bunny cache. Then the bunny no longer reproduces the lead, and the run ends ERROR by design.
- If the knee lands above 255, or a selected plane is degenerate on a mesh, the replay refuses the table and the run ends ERROR. That is a real outcome, not something to tune around.
- The pooled ratio is dominated by the paths with the largest SAH cost, and the report gives each path's share.
