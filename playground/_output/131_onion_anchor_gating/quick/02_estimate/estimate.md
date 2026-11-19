# 131_onion_anchor_gating - time estimate (quick run)

Network feature rows per stage and the seconds they should take, scaled from the quick run's records (state.json). 'unknown' = the quick run recorded no rate for that stage.

| stage | network | device | jobs | poses | network feature rows | seconds |
|---|---|---|---:|---:|---:|---:|
| anchors | classifier_56 | GPU (torch, CUDA) | 1 | 192 | 192 | unknown |
| anchors | occlusion_100 | GPU (torch, CUDA) | 1 | 192 | 192 | unknown |
| anchors | tiled_106 | GPU (torch, CUDA) | 1 | 96 | 24576 | unknown |
| envelopes | classifier_56 | GPU (torch, CUDA) | 1 | 1966080 | 1966080 | unknown |
| envelopes | occlusion_100 | GPU (torch, CUDA) | 1 | 1966080 | 1966080 | unknown |
| envelopes | tiled_106 | GPU (torch, CUDA) | 1 | 983040 | 251658240 | unknown |
| reference | classifier_56 | GPU (torch, CUDA) | 1 | 120 | 120 | unknown |
| reference | occlusion_100 | GPU (torch, CUDA) | 1 | 120 | 120 | unknown |
| reference | tiled_106 | GPU (torch, CUDA) | 1 | 120 | 30720 | unknown |
| guard | classifier_56 | GPU (torch, CUDA) | 1 | 60 | 60 | unknown |
| guard | occlusion_100 | GPU (torch, CUDA) | 1 | 60 | 60 | unknown |
| guard | tiled_106 | GPU (torch, CUDA) | 1 | 60 | 15360 | unknown |
| timing | classifier_56 | GPU compute shaders (tool) | 1 | 23760 | 23760 | unknown |
| timing | occlusion_100 | GPU compute shaders (tool) | 1 | 23760 | 23760 | unknown |
| timing | tiled_106 | GPU compute shaders (tool) | 1 | 23760 | 6082560 | unknown |

Total: 0.00 h for the stages with a rate; unknown: anchors/classifier_56, anchors/occlusion_100, anchors/tiled_106, envelopes/classifier_56, envelopes/occlusion_100, envelopes/tiled_106, reference/classifier_56, reference/occlusion_100, reference/tiled_106, guard/classifier_56, guard/occlusion_100, guard/tiled_106, timing/classifier_56, timing/occlusion_100, timing/tiled_106; budget 2.0 h.
