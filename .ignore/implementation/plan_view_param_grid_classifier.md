# Plan: idea 16's view-conditioned predictor as a 21-normal grid classifier (idea 130)

**Plan Status:** PLANNED 2026-11-15 from the verified architecture audit `.ignore/audit/audit_2026-11-15_060923.md` (claim B, PLAUSIBLE). Gate PROPOSED: idea 16's gate, unchanged; the owner confirms before any run. Folder: `playground/130_view_param_grid_classifier/`. Backlog: `view-param-grid-classifier`. Lineage: a variant of idea 16; it builds on idea 56 (a grid classifier that beat SAH by 0.2-0.5 %).

## 1. Idea

Idea 16 regresses one unit normal with a 1-cos² loss and snaps it to one of 21 icosphere normals (`tools/training/view_parameter_predictor.py:204,224,229-241`), with one shared offset head (:206). Only 62 % of snapped normals are right (`val_snapped_normal_acc` 0.6233), and the offset is wrong whenever the normal snaps to the wrong class. The target is a discrete choice, so a classifier fits it directly: a 21-way softmax over the normals, with a per-class offset head (or a 21 x 25 grid over normal and offset bins, as idea 56).

## 2. Gate (PROPOSED: idea 16's gate verbatim)

Idea 16's declared gate (its plan section 2), on the same 600 held-out views. Arms: `grid_classifier` (21-way + per-class offset), `grid_21x25` (joint bins), `regress_snap` (idea 16, reported), `exhaustive` (the per-view best of the 21 normals, the oracle, reported). Realistic upside: at most 1.1 % against SAH (exhaustive 0.9886).

## 3. Design

Reuse idea 16's dataset, features, cost evaluation and summary by path; the classifier and its training live in this idea's own scripts (no edit of `tools/training/`). Cost-aware cross-entropy over the 21 classes, weighted by each view's cost vector.

## 4. Cost

Minutes (counted cost: training on the GPU since 2026-11-16, the latency stage on the CPU, seconds).

## 5. Execution log

2026-11-15: planned; not coded.
2026-11-16 (owner request): performance rework, coded, not built or run. GPU training (CUDA only, fail loudly), the native per-view latency tool `cpp/nosp_x130_infer` (ORT C++ threads 1 / 2 / 4 and an AVX2 MLP, picked by p50, A/A confirmation), new stage `latency`, pure tests (`tests/test_native_latency.py`). Gate unchanged. `tool_sha256` and `latency.tool_sha256` emptied: the main session builds (`cpp/build_tool.bat`) and re-pins. See section 6.
- 2026-11-17 (tools/runq/record_verdict.py): full run FAIL 0/1: pca_lambda_max 0.0024, val_top1_grid_classifier 0.6867, train_seconds_grid_classifier 31.9, val_top1_grid_21x25 0.3533, train_seconds_grid_21x25 26.87, onnx_size_bytes_grid_classifier 105575. Hardware record VALID. owner_decisions item 83.

## 6. Rework 2026-11-16 (owner request): GPU training and native inference

**Training (stage `train_grid`, `grid_classifier_core.train_grid_net`).** `train.device` = `cuda`; `native_latency.check_cuda` stops the run (ERROR) when `torch.cuda.is_available()` is False: no CPU fallback. The features, labels, regrets, weights and neighbour pairs are copied to the GPU once; each epoch's seeded permutation is copied once and minibatches are slices on the device; the running loss is summed on the GPU (no host sync per batch). Precision FP32 with TF32 off. BF16 autocast is implemented as a trial (`train.bf16_trial`, off): it trains a BF16 copy on the same seed and keeps it only when `keep_bf16` says the validation top-1 and best val loss are kept (limits in the config, 0 by default). Off because the net (30 -> 128 -> 128 -> 21 + 21) is launch-bound on the GPU, so BF16 has no expected speed gain; weights stay FP32 either way. Recorded per arm in `<arm>_train_summary.json` and in state (`training`): device, device name, torch build (`2.8.0+cu126 (CUDA 12.6)` expected), cuDNN, precision, determinism, train seconds; the verdict note and the baselines report carry device, build and precision.

**Determinism.** `torch.manual_seed`, `torch.cuda.manual_seed_all`, numpy seeded minibatch order, `CUBLAS_WORKSPACE_CONFIG=:4096:8` (set before the first cuBLAS call), `torch.use_deterministic_algorithms(True, warn_only=True)`, cuDNN deterministic, no benchmark. The offset head's pick is a one-hot product instead of `gather` (gather's CUDA backward uses atomics). Residual: none known for these ops; any op torch flags is printed as a warning (warn_only), so a warning in the train log means that run is not bit-reproducible. GPU results are not expected to equal the old CPU-trained weights bit for bit (different kernels), only to be reproducible run to run on this card and build.

**Inference (stage `latency`, `cpp/nosp_x130_infer`).** Per-view path (batch 1) on the CPU, since batch 1 on the GPU loses to launch and transfer costs for a net this small (skill section 3c). Variants: ONNX Runtime C++ (`ort:1`, `ort:2`, `ort:4`: intra-op threads as named, inter-op 1, sequential, ORT_ENABLE_ALL, batch fixed to 1 by a free-dimension override, spinning off, IoBinding over pre-allocated buffers, a warm session) and a hand-written float32 AVX2 + FMA MLP (`avx2:1`: weights transposed and zero-padded, 4-register blocks, vectorised exp for SiLU and the offset sigmoid) over the same weights (`grid_classifier.x130w`, written in `export_onnx` and checked there against the ONNX on the validation views in one batched call). Every variant is checked against a separate reference ORT session on every held-out row (max |logit|, |offset| <= `check_tol` 1e-4, no argmax disagreement with a clear top-2 gap) before it may be picked. Timed region per call: copy the features in, forward, argmax, the class's clipped offset; steady_clock, FTZ/DAZ on, warm-up excluded, variant order shuffled per round (seeded). Selection pass over all variants, pick = lowest p50 (ties: p99, fewer threads, ORT first), logged; confirmation pass of the picked variant twice (two sessions or MLP copies, the A/A control) with another seed. The gated `inference_latency_us` is the confirmation's first-run mean (the statistic the gate always used); p50 / p95 / p99, A/A p50 ratio, threads, provider, precision, ORT version and every variant's selection p50 and check are in `latency/latency_report.json` and the metrics. The Python onnxruntime batch-1 figure (1 thread, ORT_ENABLE_ALL, provider checked) is reported beside it. Batched scoring (guard, predict) keeps one batched onnxruntime call.

**Expected effect (estimate, not measured).** About 26 k multiply-adds per call. AVX2 MLP about 1-3 us per call; ORT C++ at 1 thread about 3-10 us (per-Run overhead); 2 and 4 threads slower at batch 1 (pool hand-off); Python onnxruntime about 15-40 us. The gate's latency criterion (< 100 us) was likely met already from Python; the rework makes the reported number the cost a native per-view path would pay, with its spread.

**Gate.** Unchanged (quality ratios <= 1.00 against AA-SAH and PCA, inference latency < 100 us, every run). Only the measurement of the latency moved from Python to the native tool, as the owner asked; no gate proposal is needed.

**Before a run (main session).** Build `playground/130_view_param_grid_classifier/cpp/build_tool.bat` (into `build-variants/x130`; it runs `--self-check`), pin `latency.tool_sha256`, re-pin `tool_sha256` (nosp_pred_eval). Until then stage `source` ends INCOMPLETE (intended: the run queue refuses 130).
