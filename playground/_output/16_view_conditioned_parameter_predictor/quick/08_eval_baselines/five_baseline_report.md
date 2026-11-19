# Five-Baseline Benchmark: View-Conditioned Parameter Predictor (bunny, measured)

24 of 24 held-out views scored (interleaved split, seed 1337); every cost is nosp_pred_eval's rebuild + ray trace (family 3 / PCA family).
Dataset: `C:\Users\Gica\Github_Clones\NOSP-\playground\_cache\datasets\bunny_v40_r16_seed1337_shells0.4-0.6-1-2-4-8_fam-free_oriented.nospds`  
PCA dataset: `C:\Users\Gica\Github_Clones\NOSP-\playground\_cache\datasets\bunny_v40_r16_seed1337_shells0.4-0.6-1-2-4-8_fam-pca.nospds`  

| Baseline | Mean traversal cost | cost / AA-SAH | cost / PCA | NOSP beats it |
|---|---:|---:|---:|---:|
| 1. AA-SAH (tool SAH baseline) | 3327.433 | 1.0000 | 0.9867 | 8.3% |
| 2. Median split | not_implemented | - | - | - |
| 3. PCA family (best offset per view) | 3372.167 | 1.0134 | 1.0000 | 4.2% |
| 4. Exhaustive family-3 search (label bestCost) | 3231.700 | 0.9712 | 0.9583 | - |
| 5. **NOSP neural proposal (snapped normal)** | **3569.033** | **1.0726** | **1.0584** | - |

- Median row: not implemented: the median baseline is a family-1 (view-depth) plane at the median primitive depth; a measured row needs the collector's camera depth interval and per-view triangle depths, which are C++ geometry (re-implementing ComputeViewDepthInterval in Python is more than ~40 lines and a mismatch would silently price the wrong plane). Needs a median mode in nosp_pred_eval.
- Inference latency (onnxruntime CPU, batch 1, 1 thread, includes Python overhead): mean **26.87 us**, p50 25.90, p99 39.90 (target < 100 us).
- nosp_pred_eval summary on all 24 held-out views: costRatio 1.07261, oracleCostRatio 0.97123, meanEta -1.9714, degenerate 0.
- The normal is snapped to the nearest of the 21 family-3 icosphere normals; true continuous normals would need a new nosp_pred_eval mode. t is continuous.
