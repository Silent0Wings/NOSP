# Five-Baseline Benchmark: View-Conditioned Parameter Predictor (bunny, measured)

600 of 600 held-out views scored (interleaved split, seed 1337); every cost is nosp_pred_eval's rebuild + ray trace (family 3 / PCA family).
Dataset: `C:\Users\Gica\Github_Clones\NOSP-\playground\_cache\datasets\bunny_v1000_r64_seed1337_shells0.4-0.6-1-2-4-8_fam-free_oriented.nospds`  
PCA dataset: `C:\Users\Gica\Github_Clones\NOSP-\playground\_cache\datasets\bunny_v1000_r64_seed1337_shells0.4-0.6-1-2-4-8_fam-pca.nospds`  

| Baseline | Mean traversal cost | cost / AA-SAH | cost / PCA | NOSP beats it |
|---|---:|---:|---:|---:|
| 1. AA-SAH (tool SAH baseline) | 54626.813 | 1.0000 | 0.9700 | 31.3% |
| 2. Median split | not_implemented | - | - | - |
| 3. PCA family (best offset per view) | 56317.863 | 1.0310 | 1.0000 | 65.2% |
| 4. Exhaustive family-3 search (label bestCost) | 54003.013 | 0.9886 | 0.9589 | - |
| 5. **NOSP neural proposal (snapped normal)** | **55499.109** | **1.0160** | **0.9855** | - |

- Median row: not implemented: the median baseline is a family-1 (view-depth) plane at the median primitive depth; a measured row needs the collector's camera depth interval and per-view triangle depths, which are C++ geometry (re-implementing ComputeViewDepthInterval in Python is more than ~40 lines and a mismatch would silently price the wrong plane). Needs a median mode in nosp_pred_eval.
- Inference latency (onnxruntime CPU, batch 1, 1 thread, includes Python overhead): mean **28.07 us**, p50 26.10, p99 47.30 (target < 100 us).
- nosp_pred_eval summary on all 600 held-out views: costRatio 1.01597, oracleCostRatio 0.98858, meanEta -3.2397, degenerate 0.
- The normal is snapped to the nearest of the 21 family-3 icosphere normals; true continuous normals would need a new nosp_pred_eval mode. t is continuous.
