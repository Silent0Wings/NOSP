# Pre-check: four old ideas as wider-mesh re-tests (15, 16, 27, 31), 2026-11-18

Read-only. No flow, training or timed run was started. All numbers are copied from stored outputs in `playground/_output/<idea>/full/`. Build-cost numbers are counted cost-model values, not frame time.

Owner decision (item 139, topic 3): these four become new wider-mesh ideas on the 9 merged meshes at about 100k, 250k and 500k triangles (meshes under `playground/_output/95_occlusion_mesh_size_tiers/sources/`, folders T100k_1..3, T250k_1..3, T500k_1..3).

## Idea 15: Model 2 learned LUT (`playground/15_model2_learned_lut/`)

- **What it is.** A small network that memorises a camera trajectory and returns a split plane (axis and offset) for each view. A probe then tests it on poses off the trajectory.
- **Gated on.** Memorisation accuracy above 99.5 %, offset MAE below 0.005, ONNX size, CPU latency below 20 us, and an off-trajectory probe (LUT efficiency at most 1.20 and pooled eta above 0 on each in-trust-region shell).
- **Data.** Bunny only, dataset `bunny_v40_r64`, trained on an azimuth sort of views (not a real path, per the owner's 2026-11-05 limit). Probe: 40 anchors x 9 shells = 360 views, seed 1337.
- **Result.** FAIL 4/5. Accuracy 100 %, MAE 0.00494, size 0.045 MB, latency 14.4 us (run to run 14.4 to 15.2 us). Probe failed: pooled eta is negative on 5 of 9 shells (down to -2.14), and the LUT never beats the best single plane on off-trajectory views.
- **Network and device.** Training code `tools/training/model2_learned_lut.py` has no CUDA call: it trains on the CPU by default. That breaks the GPU-training rule and must change. Inference is a CPU ONNX call, used as a CPU-side build step (acceptable only if cheap and not live).
- **Standard gate.** Does not fit. The gate is a memorisation and probe check, with no frame time.
- **Room.** Per-view oracle against the best single plane (build cost): 1.8 % at the anchor, 1.9 to 3.1 % on the in-trust-region shells. The LUT realises none of it.
- **Verdict.** Gate does not fit: to the owner.

## Idea 16: view-conditioned parameter predictor (`playground/16_view_conditioned_parameter_predictor/`)

- **What it is.** A neural net predicts an oriented split normal and offset. A C++ builder turns it into a tree. Predicted normals are snapped to 21 icosphere normals.
- **Gated on.** Pooled counted build cost at most 1.00 times AA-SAH and PCA, and inference latency below 100 us.
- **Data.** Bunny, 1000-pose dataset, 600 test views, seed 1337.
- **Result.** FAIL. NOSP / AA-SAH = 1.016 (worse by 1.6 %). NOSP / PCA = 0.9855 (pass). Latency 28 us.
- **Network and device.** Training (`scripts/oriented_bunny.py`, AdamW) has no device call: CPU training, which must move to `gpu_train.py`. Inference is ONNX Runtime on the CPU per view, used in the CPU build step.
- **Standard gate.** Does not fit: it is a build-quality gate with no frame time.
- **Room.** The exhaustive oracle (24 normals x offsets, offline) is 1.14 % below AA-SAH. The strongest baseline is AA-SAH.
- **Verdict.** No room: rest (1.1 % is under 2 %).

## Idea 27: SVM curved occlusion split (`playground/27_svm_curved_occlusion_split/`)

- **What it is.** One kernel SVM (random Fourier features plus a depth term) gives a curved surface that picks drawn units by camera position. It replaces a planar near/far cut.
- **Gated on.** G1c: curved fit beats the planar depth oracle by at least 10 pp median skip share S_ff at budget B = 0.25 %, on bunny and dragon_res4.
- **Data.** Bunny and dragon_res4, 2048 views each. One seed in the stored G1c run.
- **Result.** FAIL on bunny (+6.9 pp, S_curve 0.115 against S_plane 0.040 and ceiling 0.196). Dragon passes by far (+21.1 pp, 0.254 against 0.034). G2c was never reached.
- **Network and device.** The surface is evaluated per frame to choose units, so the answer is live and must run on the GPU (compute shader, weights in a buffer). The curved fit runs in the C++ tool (`train_svm_surface`); I did not verify its device. The stored outputs have no frame time.
- **Standard gate.** Does not fit: G1c and G2c measure skip share, not frame time. The 10 pp threshold is a round number; a threshold change (`guard-27-g1c-threshold`) needs the owner.
- **Room.** Skip share over the plane: +6.9 pp (bunny), +21.1 pp (dragon). Frame-time room is not measured.
- **Verdict.** Gate does not fit: to the owner.

## Idea 31: kNN cross-mesh transfer (`playground/31_knn_cross_mesh_transfer/`)

- **What it is.** Two-level kNN over a 24-D descriptor borrows the best plane from similar meshes. No training.
- **Gated on.** Per held-out mesh: pooled eta at least 0.20 and cost ratio at most 1.05, for 5 LOMO meshes, 80 views, 32 rays, seed 1337.
- **Result.** FAIL 0/5. Cost ratio against the per-view optimum 1.04 to 3.71. Against SAH it is 1.03 to 3.65 (worse than SAH on every mesh). Idea 17 was also a FAIL on the same protocol.
- **Network and device.** No network. The lookup is a CPU build-time step.
- **Standard gate.** Does not fit: a plane-choice build cost, no frame time.
- **Room.** Per-view optimum against SAH (derived from the report ratios): 1.3 % (bunny), 1.7 % (elongated), 5.0 % (high depth), 1.4 % (curved torus), 3.7 % (ellipsoid); mean 2.6 %, median 1.7 %. Related: idea 66 dropped at no headroom; idea 156 found that a 5.7 % counted gain became about 0.2 % in time.
- **Verdict.** No room: rest (the counted room does not reach frame time, per idea 156).

## Table

| Idea | What it is | Old result | Room (build cost; frame time not measured) | Gate fits? | Verdict |
|---|---|---|---|---|---|
| 15 | LUT that memorises a trajectory, one plane per view | FAIL (probe) | 1.8 to 3.1 % oracle over best plane; LUT realises none | No | Gate does not fit: to the owner |
| 16 | Predicted oriented split normal and offset | FAIL 1.016 vs AA | 1.1 % (oracle vs AA) | No | No room: rest |
| 27 | Curved SVM surface for skipped units | FAIL bunny, pass dragon | +6.9 pp (bunny), +21.1 pp (dragon), skip share | No | Gate does not fit: to the owner |
| 31 | kNN plane transfer, no training | FAIL 0/5 | 1.3 to 5.0 % optimum over SAH; mean 2.6 % | No | No room: rest |

Samples: one mesh (bunny) for 15 and 16; two meshes for 27; five meshes for 31. None of the four has a stored frame time, and no timing was taken here.

Note: ideas 15 and 27 would need a new GPU-side design, which is a rebuild, not a re-run. The owner decides whether a gate change is wanted for 15 and 27.
