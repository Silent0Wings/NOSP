# bunny_dataset_5000.nospds: the canonical M1 ground-truth dataset (Stanford Bunny)

**Entry:** `bunny-ground-truth-dataset` (`.ignore/todo/todo.md`) · **Plan:** `.ignore/implementation/plan_bunny_ground_truth_dataset.md`
**Generated:** 2026-10-06 · **Replaces as canonical:** `m1_dataset_5000.nospds`, which was collected on a 600-triangle synthetic scene and is now marked non-canonical.

## Invocation
```
buildin
osp_datagen.exe --out .ignoreenchmark_resultsunny_dataset_5000.nospds ^
    --views 5000 --threads 0 --rays 64 --steps 50 --seed 1337 --checkpoint 16
```
- Exit 0. Wall time **432.8 s** (≈ 11.6 views/s, all hardware threads, Release, MinGW-w64 GCC UCRT64, statically linked runtime).
- Build: configured at commit `523df5d3ba0b6b6433437db5be0e33f2c92abf52` **plus this session's uncommitted working tree**: orbit relaxation, provenance sidecar, real-mesh-only CLI and the **forced-root child-order fix**.

> **Superseded first generation (withdrawn the same day).** A first 5,000-view bunny file (CRC `0x07269688`) was generated before the forced-root child-order fix. Its labels were biased: every forced-root candidate traversed its far child first, so forcing SAH's own root partition cost +20.14% over SAH (24/24 poses). It reported an oracle 3.8% *worse* than SAH and is not valid. That file was moved out of the repository; nothing should quote its numbers.

## Identity (from `bunny_dataset_5000.nospds.provenance.json`)
| Field | Value |
|---|---|
| mesh | `external/3d/bunny.obj.txt` |
| mesh SHA-256 | `e4bfe098950c61c42190fefe8f23ad7b469da8d5d488c8f8e28a0e0b00c4c88c` (= `kBunnyAssetSha256`, verified by the CLI before collection) |
| scored-geometry SHA-256 | `856d20b21999d576f71f8aaee2d926df22fb10c800d7b8f7cbda13f65c030a9f` |
| triangles / vertices | 4,968 / 2,503 |
| AABB | (−0.09438, 0.03331, −0.06168) … (0.06078, 0.18700, 0.05871) |
| orbit | 5,000 poses, Fibonacci + 50 relaxation steps (seed 1337), auto-fit radius **0.37470**, fovy 45°, full sphere |
| evaluator | 3 × 51 axis grid (step 0.02), 19 view-depth steps, 64 × 64 rays, ct 1.0 / ci 1.2, 5% min-side guard |
| header | schema v2, record size 684, 5,000 records, payload CRC32 **0x07DC831A** |
| file size | 3,420,064 bytes = 64 + 5000 × 684 |

Verified with `tools/training/nosp_schema.py::load_nosp_dataset_with_provenance` + `require_canonical_bunny` (CRC, record count, mesh SHA-256, triangle count) and by pytest `test_canonical_dataset_is_bunny`.

## Label statistics (n = 5,000)
| Statistic | Value |
|---|---|
| bestAxis histogram (X / Y / Z) | 2,242 / 2,757 / 1 |
| bestT P10 / median / mean / P90 | 0.34 / 0.44 / 0.520 / 0.72 |
| headroomPct (SAH − best) / SAH, % | min −1.29 · P10 −0.09 · median +0.56 · **mean +0.69** · P90 +1.67 · max +3.50 |
| views with headroom > 0 / ≥ 1 % | **84.9 %** / **29.8 %** |
| nearTie (2nd best within 1 %) | 98.46 % |
| `+inf` (guard-rejected) candidates per axis X / Y / Z | 17.65 % / 15.69 % / 29.41 % |
| oracle C_best / C_SAH, mean / median | **0.99314** / 0.99435 |
| best constant cell (finite on every view) | axis Y, t = 0.44 → mean C/C_SAH **1.00013** (121 of 153 cells finite on every view) |
| random valid cell (seed 1337) | mean C/C_SAH 1.03345 |
| view-depth headroom %, mean / median | **−4.43** / −4.68 |

## What these numbers say (measured)
1. **Headroom exists but is small.** The per-view best axis root beats unconstrained SAH by **0.69%** on average, and on 84.9% of views.
2. **The best fixed split is SAH's own root.** Y at t = 0.44 averages 1.00013 × SAH, so the whole learnable gain of a pose → axis-root model on the bunny is **≈ 0.70%** (oracle 0.99314 vs best constant 1.00013). That is the ceiling M2 can measure for this family. Whether 0.7% is "something to learn" is for `headroom-ceiling-precheck` to decide against its threshold, not this file.
3. **A wrong guess is costly:** a random valid cell costs +3.3% over SAH, so a model must be accurate to come out ahead at all.
4. **The view-aligned depth family loses** (−4.4% mean), consistent in sign with `design_intent.md` §1.3, but smaller in size than the figures quoted there. Those figures predate the forced-root child-order fix (see `todo.md` `forced-root-child-order-bias`).
5. **Label ambiguity is extreme:** 98.5% of views have a runner-up within 1%, so near-tie-aware losses (`cost-aware-loss`) are essential and plain label-matching metrics (axis accuracy, offset MAE) are misleading on this mesh.

## Reproducibility
Same command, mesh bytes and build → byte-identical `.nospds` and sidecar for any `--threads` value (CTest `batch_data_collector`: `TestBunnyThreadInvarianceAndRerun`).
