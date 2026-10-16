# Validation Specification: Occlusion-aware near/far split

| Field | Value |
|---|---|
| Feature | `occlusion-aware-near-far-split` |
| Status | 🟡 Planned (2026-10-16). **Gate values are PROPOSED until the owner signs off (Stage 0).** |
| Document set | [Architecture](plan_occlusion_aware_near_far_split_architecture.md) · [Model](plan_occlusion_aware_near_far_split_model.md) · **Validation (this file)** · [Implementation plan](plan_occlusion_aware_near_far_split.md) |
| Governing rules | `playground/PLAYGROUND_RULES.md` (exit codes 0/4/3/1/2, verdict.json, rule 9 no fake data); `.agents/AGENTS.md` (oracle parity, zero alloc, segregated profiling) |

---

## 1. Validation layers

| Layer | What it proves | Where |
|---|---|---|
| L1 Correctness | The label machinery is exact | CTest suites (§2) |
| L2 Measurement fitness | Resolution and metrics are stable, not artefacts | sweep reports (§3) |
| L3 Headroom (G1) | The **oracle** itself is worth learning (Stage A, else tilted) | flow stage `02_audit`, **end of Phase I: hard stop + owner go/no-go** |
| L4 Model (G2) | The **deployed** model reaches the oracle's benefit on unseen pose regions, beats a kNN lookup, and is temporally stable | flow stage `05_eval` (Phase II) |
| L5 Net benefit (G3) | Real render time saved exceeds the model's cost against an early-Z, sorted, back-face-culled draw on the pre-registered workload | flow stage `06_bench` (Phase III) |
| L6 Context | J, C/C_SAH, S_all, back-facing fraction, S_lossless, shaded PSNR, ablations, flip regions | `07_summary` |

## 2. L1: correctness tests (CTest, `-LE perf`)

| Suite | Checks | Pass rule |
|---|---|---|
| `visibility_id_buffer` | ID buffer against a brute-force double-precision per-pixel ray cast (all triangles, same tie rule) on 3 meshes × 64 poses × R ∈ {128, 512}; near-plane clipping case; tie rule; determinism across runs and thread counts; `NOSP_EXPECT_NO_ALLOC(Render)` | **100 %** pixel match; byte-identical repeats; 0 allocations |
| `near_far_split_score` | Two-quad and closed-box scenes with analytic S/P/J; edge cases d behind all / beyond all; no allocation | exact equality |
| `occlusion_split_oracle` | Exact Stage A cut equals a brute-force sweep over every distinct centroid depth; monotonicity of S(d) and P(d); `Curve` equals `Evaluate` at all 64 stations | exact equality |
| render-near-only equivalence (in `near_far_split_score`) | Render M⁺ only with the include mask and diff it against the full buffer; diff count = P·|covered| (3 meshes × 64 poses × 5 planes) | exact equality |
| `mesh_winding_check` (Phase I) | A cube with 3 flipped faces is repaired to consistent and outward; an open quad is flagged as boundary; bunny and dragon results recorded | exact |
| `occ_split_dataset` | C++ → Python → C++ byte-identical; CRC; provenance v3 keys; mixed-convention refusal | exact |
| `occlusion_split_predictor` | ONNX against PyTorch ≤ 1e-5 on 1,000 poses; q and −q give the same plane; **poses differing only in roll give a bit-identical t (Stage A)**; `PredictBatch` with N = 256 equals 256 single calls bit for bit; zero-alloc | as stated |
| `occ_cluster_buckets` (Phase III) | bin-centre order equals a fresh sort; P/S deltas against the exact cut reported | as stated |
| `occlusion_split_predictor_perf` (`perf` label) | inference median < 0.1 ms on AC | AC power recorded |
| pytest `test_occ_split.py` | interpolation gradient by finite difference; loss minimum at oracle t on a synthetic curve (unit test only, never a gate input) | pass |

Build hygiene: 0 warnings under MSVC `/W4` and GCC `-Wall -Wextra`.

## 3. L2: measurement fitness (measured, never assumed)

| Study | Design | Decision rule | Output |
|---|---|---|---|
| ID-buffer resolution | P*, S*, t* for 3 meshes × 256 views at R ∈ {128, 256, 512, 1024} | the smallest R with median \|ΔP*\| ≤ 0.05 pp against R = 1024 | `.ignore/benchmark_results/occ_split_resolution_sweep.md` |
| Pose-count adequacy | G1 numbers at 512 / 1,024 / 2,048 views | report the drift. If the median S* moves > 1 pp, use more views | same report |
| Run-length probe | `--smoke` timing scaled to full | owner approves full runs over ~1 min | announced in chat |
| **B sensitivity (before the gate freeze)** | oracle S_ff, P and S_lossless at B ∈ {0.1, 0.25, 0.5, 1.0} % on 256 views from **pose seed 9001** (disjoint from every gated set), bunny + dragon | the owner confirms or edits B, then `gate.yaml` is frozen. This is the only pre-freeze look at data. | `.ignore/benchmark_results/occ_split/b_sensitivity.md` |

## 4. Gates (frozen at Stage 0; values PROPOSED)

All gates are evaluated per mesh on **held-out pose regions** (S1 `cap_holdout`, S2 azimuth wedge), pooled over 3 seeds. Every baseline is held to the same pixel budget B on the same views.

### G1: oracle headroom (pre-training, `02_audit`, end of Phase I)
- PASS if the exact Stage A oracle at B meets G2-1 (median, p95, p99) and median **S_ff** ≥ 15 % on **bunny and dragon** (both required; synthetic meshes cannot carry the gate).
- If Stage A fails, the **tilted-oracle audit** runs on the same views and B. A tilted PASS sends Phase II straight to Stage B training. The report always gives the tilt gain `S*_tilted − S*_depth`.
- If both fail → exit 4 with verdict `NOTHING TO LEARN`. **No Phase II file is created.** The report gives the oracle's S distributions, S_lossless, the back-facing fraction of M⁻ and the winding report (this measures the single-plane ceiling on concave meshes).

### G2: deployed model (`05_eval`; predictions from the batched ONNX path through the C++ scorer)
| ID | Criterion | Proposed |
|---|---|---|
| G2-1 | median P ≤ B, p95 P ≤ 2 %, **p99 P ≤ 5 %**; max reported | B = 0.25 % (after the B-sensitivity smoke) |
| G2-2 | median S_ff ≥ floor | 15 % |
| G2-3 | median S_ff ≥ the best non-oracle baseline (**including kNN**) **and** ≥ 0.8 × median S_oracle | 0.8 |
| G2-4 | temporal: on 4 held-out ring trajectories per required mesh (1° steps), p95 \|Δt\| per step ≤ 0.05 and ring P meets G2-1 | 0.05 |

Baselines (Stage A): **kNN lookup** of training t* by (view direction, distance), k = 1 and k = 8 IDW (losing only to kNN → verdict detail "lookup sufficient, ONNX unnecessary"); the best constant t over training views; the best world-axis depth cut (constrained search); the PCA axis closest to forward (constrained search); previous-pose reuse on ring trajectories; oracle (upper bound only).

### G3: net time (`06_bench`, **AC power only**)
- Back-face culling is on in **every** arm.
- Arms: (a) full unsorted; (b) **full, cluster-sorted front-to-back, early-Z, back-face culled (the baseline)**; (c) model M⁺ as a cluster-bucket draw range, including batched inference and range lookup; (d) oracle M⁺ via buckets.
- **Primary workload, pre-registered in `gate.yaml` before any timing:** the dragon, deterministically midpoint-subdivided to ≥ 500k triangles (vertex-heavy), on 4 held-out ring trajectories. Secondary (reported, cannot rescue a primary FAIL): bunny alone, a 16×16 instanced bunny field (batched N = 256), stacked plates.
- PASS if (b) − (c) > 0 on the **primary** workload with a bootstrap 95 % CI excluding 0 (≥ 30 trials, medians, GPU timer queries plus CPU time).
- A win only against arm (a), or only on a secondary workload, is a **FAIL**.

### Verdict mapping
| Outcome | verdict.json | Exit |
|---|---|---|
| G1, G2 and G3 pass | `PASS` | 0 |
| any gate fails | `FAIL`, `detail` names the failing criterion and its diagnosis (loose P → loss weighting; low S → weak use case; G2-3 → model adds nothing; G3 → cost exceeds savings) | 4 |
| a stage missing | `INCOMPLETE` | 3 |
| a crash | `ERROR` | 1 |

## 5. L6: context reports (never gating)

- J and J_px for model, oracle and baselines.
- C/C_SAH of the model cut against SAH, shown next to the known 5–12 % regression (`design_intent.md` §1.3).
- `R_cut` and `R_balance` distributions.
- **S_all** and the **back-facing fraction of M⁻** (how much of the naive S back-face culling already gives).
- **S_lossless** (cluster + Hi-Z reference at P = 0) next to S_model. The verdict states plainly whether the plane beats it on anything.
- **Shaded image diff**: flat Lambert PSNR and max per-pixel error, full against M⁺-only.
- Winding report (consistent, flipped count, boundary/non-manifold edges) per mesh.
- Bucket fidelity (P/S of the bucketed cut against the exact cut).
- **Flip-region P:** held-out views whose oracle t* jumps > 0.2 between nearest training neighbours, reported separately (holes appear first there).
- Infeasible-view count per mesh.
- The ablations from [Model §8](plan_occlusion_aware_near_far_split_model.md#8-ablations-reported-not-gating).

## 6. Evidence and traceability

- Every number in `verdict.json` and `07_summary/REPORT.md` cites its source file (C++ counter CSV or deployed-model replay CSV) and the dataset CRC.
- Benchmark rows record `BatteryStatus`, the commit (`git rev-parse HEAD`, read-only) and the dirty-tree flag.
- Results go to `.ignore/benchmark_results/occ_split/`.

## 7. Done when
0. Phase I ended with a written G1 report and an owner go/no-go before any Phase II file was created.
1. The L1 suites are green in the full run with `--output-on-failure`.
2. The L2 reports exist and R is justified.
3. `run_all.bat` full returns 0 or 4 (never 3), and the verdict names the failing criterion when 4.
4. The G3 report has all arms, CI and the power state.
5. Stage B is either run (after a Stage A G2 PASS) or closed as "not reached" with the Stage A evidence.
