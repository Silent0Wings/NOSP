# 182_gpu_tracer_remeasure - measurement summary (full run)

gate: CONFIRMED by the owner 2026-11-25 (option A of the plan, 'measurement only'): no pass or fail for any winner; the winners' verdicts stay as recorded. The run is VALID when, for every timed mesh, the A/A control (two separate copies of the default SAH tree, timed in the same shuffled rounds) is within 0.25 % of 1 with a half-width of at most 0.5 %, no picture check row differs from the CPU tracer, and the default SAH tree reproduced its winner's recorded cost; an arm whose tree does not reproduce its record is not timed and its row says why. Anything else is INCOMPLETE, as is another GPU than the RTX 3080 or battery power. The per-winner table (the recorded gain holds, shrinks, is gone or reverses on the GPU, or is not feasible) is the result and is never a criterion.

MEASUREMENT ONLY, gate option A confirmed by the owner 2026-11-25 (configs/gate.yaml). PASS here means the measurement is VALID, never that a tree is faster.

GPU: NVIDIA GeForce RTX 3080 Laptop GPU/PCIe/SSE2 (GL 4.3). Timer: one GL_TIME_ELAPSED query around one dispatch; glFinish before each query; no read-back, barrier or sync inside a timed frame. Statistic: per view the median of the timed rounds; a mesh's ratio is the sum of its views' medians over the baseline's; ranges are 95 % bootstraps over whole directions.

Picture checks (bunny, dragon_res4; 3 trees; every layout; 64 x 64 grid and the timed sizes): 0 rows differ from the CPU tracer; 4220 tie pixels (two triangles at the same distance) listed.

## Verdict table: does each winner's recorded gain hold on the GPU?

Ratios are the winner's tree over its baseline (below 1 = faster), GPU frame time at 1920 x 1080 with the 95 % range. holds: the range's upper end is below 1. shrinks: it holds, but the gain is under half the recorded one. gone: the range contains 1. reverses: the lower end is above 1. The winners' own verdicts stay as recorded.

| winner | compared | recorded (CPU) | on the GPU | range | result | meshes |
|---|---|---|---|---|---|---|
| 75 | picked root-split tree / default SAH | 5.9 % faster (counted cost) | 5.2 % faster | 0.9135 to 0.9584 | **holds** | 25 holds, 1 shrinks |
| 81 | picked root-split tree / default SAH | 4.7 % faster (CPU time) | 5.2 % faster | 0.9135 to 0.9584 | **holds** | 26 holds |
| 56 | classifier's root plane / default SAH | 0.6 % faster (counted cost) | 0.0 % faster | 0.9971 to 1.0026 | **gone** | 1 |
| 62 | classifier's root plane / default SAH | 0.6 % faster (counted cost, re-jittered rays) | 0.0 % faster | 0.9971 to 1.0026 | **gone** | 1 |
| 47 (H1 / heuristic) | H1 / heuristic, SAH below both | 1.6 % faster (counted cost) | 0.3 % faster | 0.9904 to 1.0025 | **gone** | 1 |
| 47 (H1 / H0) | H1 / H0, SAH below both | 1.0 % faster (counted cost) | 0.7 % faster | 0.9858 to 1.0005 | **gone** | 1 |
| 61 (H1 / heuristic) | H1 / heuristic, SAH below both | 1.9 % faster (counted cost) | 0.8 % faster | 0.9881 to 0.9955 | **shrinks** | 1 |
| 61 (H1 / H0) | H1 / H0, SAH below both | 1.0 % faster (counted cost) | 0.4 % faster | 0.9919 to 1.0002 | **gone** | 1 |
| 14 | cheapest binary entrant per view / flatbvh-sah | 5.9 % faster (counted cost) | 2.6 % faster | 0.9670 to 0.9800 | **shrinks** | 1 |
| 09 | | | n/a | n/a | not feasible | its recorded cost is a ray count through boxes (RecursiveTreeCost: no closest-hit pruning), not a traversal, so no traced tree can reproduce it; the model's split planes are not stored either. Its heuristic baseline with SAH below is winner 47's heuristic arm, which is timed |
| 14 (oracle entrant) | | | n/a | n/a | not feasible | winner 14's per-view oracle root plane is not recorded, so that entrant is not rebuilt |
| 14 (other entrants) | | | n/a | n/a | not feasible | winner 14's grid, R-tree and oriented-box entrants are not binary trees: they need other shaders (out of scope) |
| 59 | | | n/a | n/a | not feasible | the same tool and cost as winner 09 on 1024 views: not a traversal; see winner 09 |

### Family root (winners 75, 81): the picked root-split tree over the default SAH tree

| mesh | arm / baseline | recorded | GPU 1920 x 1080 | range | GPU 64 x 64 (reported) | result | A/A |
|---|---|---|---|---|---|---|---|
| high_depth_complexity | pick / sah | 0.9443 | 0.9658 | 0.9597 to 0.9715 | 1.0513 | holds | 1.00290 |
| high_depth_complexity | plain / sah | 1.0172 | 1.0226 | 1.0185 to 1.0269 | 1.1224 | reverses | 1.00290 |
| curved_torus | pick / sah | 0.9530 | 0.9610 | 0.9579 to 0.9640 | 0.9177 | holds | 0.99903 |
| curved_torus | plain / sah | 0.9547 | 0.9624 | 0.9593 to 0.9655 | 0.9143 | holds | 0.99903 |
| suzane_lvl_1 | pick / sah | 0.9439 | 0.9476 | 0.9424 to 0.9531 | 0.9352 | holds | 0.99915 |
| suzane_lvl_1 | plain / sah | 0.9616 | 0.9605 | 0.9565 to 0.9644 | 0.9337 | holds | 0.99915 |
| lowpoly_9750bf6006a340988972e718f2c262f7 | pick / sah | 0.9372 | 0.9564 | 0.9512 to 0.9614 | 0.9893 | holds | 1.00008 |
| lowpoly_9750bf6006a340988972e718f2c262f7 | plain / sah | 0.9742 | 0.9739 | 0.9707 to 0.9770 | 0.9785 | holds | 1.00008 |
| lowpoly_08f98aacb6dd4fe2944db7d93624d12b | pick / sah | 0.9731 | 0.9757 | 0.9710 to 0.9807 | 0.9667 | holds | 0.99975 |
| lowpoly_08f98aacb6dd4fe2944db7d93624d12b | plain / sah | 0.9754 | 0.9787 | 0.9745 to 0.9831 | 0.9714 | holds | 0.99975 |
| thin_de99909c8ede482dbd0e081936c97247 | pick / sah | 0.8897 | 0.8973 | 0.8891 to 0.9060 | 0.9055 | holds | 0.99937 |
| thin_de99909c8ede482dbd0e081936c97247 | plain / sah | 0.9897 | 0.9704 | 0.9653 to 0.9755 | 0.9466 | holds | 0.99937 |
| lowpoly_c789ae2785584256873929f3fd2621a2 | pick / sah | 0.9651 | 0.9705 | 0.9659 to 0.9746 | 0.9407 | holds | 1.00099 |
| lowpoly_c789ae2785584256873929f3fd2621a2 | plain / sah | 0.9850 | 0.9821 | 0.9787 to 0.9855 | 0.9425 | holds | 1.00099 |
| clutter_1060361948a049489e30ecfd98d0fcb0 | pick / sah | 0.8618 | 0.9202 | 0.9132 to 0.9272 | 0.9884 | holds | 1.00004 |
| clutter_1060361948a049489e30ecfd98d0fcb0 | plain / sah | 0.9733 | 0.9889 | 0.9821 to 0.9957 | 0.9605 | shrinks | 1.00004 |
| uneven_detail_scene | pick / sah | 0.9331 | 0.9683 | 0.9647 to 0.9718 | 1.1086 | shrinks | 1.00064 |
| uneven_detail_scene | plain / sah | 0.9331 | 0.9682 | 0.9645 to 0.9719 | 1.1100 | shrinks | 1.00064 |
| thin_718f759b61924936997ef0dc0ba0d7a2 | pick / sah | 0.9613 | 0.9538 | 0.9485 to 0.9590 | 0.9241 | holds | 1.00042 |
| thin_718f759b61924936997ef0dc0ba0d7a2 | plain / sah | 0.9699 | 0.9523 | 0.9451 to 0.9598 | 0.9226 | holds | 1.00042 |
| architecture_d541383370f147bfbbd4930152b15c14 | pick / sah | 0.7818 | 0.7318 | 0.7276 to 0.7360 | 0.5941 | holds | 0.99855 |
| architecture_d541383370f147bfbbd4930152b15c14 | plain / sah | 0.7942 | 0.7369 | 0.7321 to 0.7418 | 0.6132 | holds | 0.99855 |
| interior_64566aa3646e4b5e87ec45e7e2775def | pick / sah | 0.9403 | 0.9374 | 0.9253 to 0.9497 | 0.9330 | holds | 0.99954 |
| interior_64566aa3646e4b5e87ec45e7e2775def | plain / sah | 0.9647 | 0.9527 | 0.9392 to 0.9657 | 0.9405 | holds | 0.99954 |
| organic_ce566539ee7c4e2dabe5767154a1cbfc | pick / sah | 0.9415 | 0.9467 | 0.9422 to 0.9515 | 0.9219 | holds | 0.99943 |
| organic_ce566539ee7c4e2dabe5767154a1cbfc | plain / sah | 0.9504 | 0.9492 | 0.9452 to 0.9536 | 0.9164 | holds | 0.99943 |
| interior_e6113364a9ce4495876a15af3e021606 | pick / sah | 0.9416 | 0.9540 | 0.9504 to 0.9580 | 0.9048 | holds | 0.99912 |
| interior_e6113364a9ce4495876a15af3e021606 | plain / sah | 0.9845 | 0.9831 | 0.9793 to 0.9872 | 0.9533 | holds | 0.99912 |
| clutter_cbc1a5745e7b4c2a959eae202d4e08a3 | pick / sah | 0.9653 | 0.9565 | 0.9538 to 0.9591 | 0.9460 | holds | 0.99882 |
| clutter_cbc1a5745e7b4c2a959eae202d4e08a3 | plain / sah | 0.9678 | 0.9576 | 0.9552 to 0.9601 | 0.9308 | holds | 0.99882 |
| clutter_ddc4513b011945ca996952bd1ff3204a | pick / sah | 0.7380 | 0.6717 | 0.6572 to 0.6866 | 0.5383 | holds | 0.99844 |
| clutter_ddc4513b011945ca996952bd1ff3204a | plain / sah | 0.7479 | 0.6894 | 0.6786 to 0.7010 | 0.5555 | holds | 0.99844 |
| organic_fa01dd548d3e4164bce483005d5c1f49 | pick / sah | 0.9196 | 0.9252 | 0.9175 to 0.9323 | 0.9196 | holds | 0.99963 |
| organic_fa01dd548d3e4164bce483005d5c1f49 | plain / sah | 0.9547 | 0.9327 | 0.9261 to 0.9388 | 0.9194 | holds | 0.99963 |
| interior_8160094ef724462d80ad46660461f5d1 | pick / sah | 0.7809 | 0.8373 | 0.8284 to 0.8455 | 0.8753 | holds | 1.00007 |
| interior_8160094ef724462d80ad46660461f5d1 | plain / sah | 0.9210 | 0.9213 | 0.9130 to 0.9304 | 0.9143 | holds | 1.00007 |
| architecture_c0fb4f8dfd284602971dce611ebf04ec | pick / sah | 0.9548 | 0.9494 | 0.9446 to 0.9541 | 0.9331 | holds | 0.99864 |
| architecture_c0fb4f8dfd284602971dce611ebf04ec | plain / sah | 0.9593 | 0.9488 | 0.9442 to 0.9533 | 0.9285 | holds | 0.99864 |
| architecture_870f1367c3bd4f5fb2256513cd40402f | pick / sah | 0.8885 | 0.8859 | 0.8788 to 0.8932 | 0.8709 | holds | 0.99825 |
| architecture_870f1367c3bd4f5fb2256513cd40402f | plain / sah | 0.9206 | 0.9153 | 0.9062 to 0.9242 | 0.8735 | holds | 0.99825 |
| thin_5c833c5c09034a46b928f6fbef3f9999 | pick / sah | 0.9555 | 0.9741 | 0.9692 to 0.9789 | 0.9651 | holds | 0.99818 |
| thin_5c833c5c09034a46b928f6fbef3f9999 | plain / sah | 0.9835 | 0.9871 | 0.9818 to 0.9925 | 0.9766 | holds | 0.99818 |
| interior_3791a3b9092f42de8fd2cd197fa8d34c | pick / sah | 0.8902 | 0.9017 | 0.8873 to 0.9171 | 0.9495 | holds | 1.00022 |
| interior_3791a3b9092f42de8fd2cd197fa8d34c | plain / sah | 0.9747 | 0.9966 | 0.9796 to 1.0147 | 1.0270 | gone | 1.00022 |
| clutter_17364d5099134979b6e54df14195d851 | pick / sah | 0.8123 | 0.8197 | 0.8062 to 0.8330 | 0.7265 | holds | 0.99752 |
| clutter_17364d5099134979b6e54df14195d851 | plain / sah | 0.8387 | 0.8350 | 0.8214 to 0.8484 | 0.7361 | holds | 0.99752 |
| thin_84d49dc0a9214b17ad48eda985f80dea | pick / sah | 0.9780 | 0.9814 | 0.9780 to 0.9849 | 0.9826 | holds | 0.99823 |
| thin_84d49dc0a9214b17ad48eda985f80dea | plain / sah | 0.9848 | 0.9852 | 0.9818 to 0.9889 | 0.9770 | holds | 0.99823 |
| architecture_db92d31d66a24188a6ce2edf806f36a8 | pick / sah | 0.1185 | 0.1163 | 0.1129 to 0.1197 | 0.1208 | holds | 1.00190 |
| architecture_db92d31d66a24188a6ce2edf806f36a8 | plain / sah | 0.1255 | 0.1179 | 0.1144 to 0.1217 | 0.1215 | holds | 1.00190 |
| organic_cefd12d475764ecd9b21c6abdb77d7eb | pick / sah | 0.9557 | 0.9604 | 0.9570 to 0.9638 | 0.9435 | holds | 0.99835 |
| organic_cefd12d475764ecd9b21c6abdb77d7eb | plain / sah | 0.9742 | 0.9722 | 0.9688 to 0.9759 | 0.9547 | holds | 0.99835 |

### Family classifier (winners 56, 62): the classifier's root plane (SAH below) over the default SAH tree

| mesh | arm / baseline | recorded | GPU 1920 x 1080 | range | GPU 64 x 64 (reported) | result | A/A |
|---|---|---|---|---|---|---|---|
| bunny | classifier / sah | 0.9944 | 0.9998 | 0.9971 to 1.0026 | 0.9848 | gone | 1.00024 |
| bunny | constant / sah | 0.9994 | 1.0010 | 0.9992 to 1.0031 | 0.9860 | gone | 1.00024 |

### Family hybrid61 (winners 61): H1 (fixed root, node-wise below, SAH below that) over the heuristic and over H0

| mesh | arm / baseline | recorded | GPU 1920 x 1080 | range | GPU 64 x 64 (reported) | result | A/A |
|---|---|---|---|---|---|---|---|
| bunny | h1 / heuristic | 0.9813 | 0.9918 | 0.9881 to 0.9955 | 0.9921 | shrinks | 0.99938 |
| bunny | h0 / heuristic | 0.9916 | 0.9957 | 0.9922 to 0.9992 | 0.9938 | holds | 0.99938 |
| bunny | heuristic / sah | 1.0299 | 1.0181 | 1.0142 to 1.0218 | 0.9880 | reverses | 0.99938 |
| bunny | h1 / h0 | 0.9896 | 0.9960 | 0.9919 to 1.0002 | 0.9983 | gone | 0.99938 |
| bunny | h1 / sah | 1.0107 | 1.0097 | 1.0063 to 1.0132 | 0.9802 | reverses | 0.99938 |

### Family hybrid47 (winners 47): H1 (fixed root, node-wise below, SAH below that) over the heuristic and over H0

| mesh | arm / baseline | recorded | GPU 1920 x 1080 | range | GPU 64 x 64 (reported) | result | A/A |
|---|---|---|---|---|---|---|---|
| bunny | h1 / heuristic | 0.9843 | 0.9965 | 0.9904 to 1.0025 | 0.9975 | gone | 0.99805 |
| bunny | h0 / heuristic | 0.9942 | 1.0033 | 0.9955 to 1.0114 | 0.9951 | gone | 0.99805 |
| bunny | heuristic / sah | 1.0272 | 1.0134 | 1.0057 to 1.0209 | 1.0092 | reverses | 0.99805 |
| bunny | h1 / h0 | 0.9900 | 0.9932 | 0.9858 to 1.0005 | 1.0025 | gone | 0.99805 |
| bunny | h1 / sah | 1.0111 | 1.0099 | 1.0021 to 1.0178 | 1.0067 | reverses | 0.99805 |

### Family structure (winners 14): the cheapest of winner 14's binary-tree entrants per view (by its recorded count) over flatbvh-sah

| mesh | arm / baseline | recorded | GPU 1920 x 1080 | range | GPU 64 x 64 (reported) | result | A/A |
|---|---|---|---|---|---|---|---|
| bunny | bvh_index / sah | 0.9852 | 0.9851 | 0.9814 to 0.9890 | 0.9731 | holds | 0.99946 |
| bunny | tinybvh / sah | 0.9410 | 0.9703 | 0.9630 to 0.9768 | 0.8103 | holds | 0.99946 |
| bunny | pick14 / sah | 0.9410 | 0.9739 | 0.9670 to 0.9800 | 0.8130 | shrinks | 0.99946 |

### Cost breakdown: root/high_depth_complexity

Microseconds. No timed frame has a read-back, a barrier or a sync inside it; the barrier, read-back and back-to-back rows are separate samples taken after the timed rounds. Test counts come from the counting build (never timed), on the winners' 64 x 64 ray grid.

| arm | layout | size | stage | p50 | p95 | p99 | samples |
|---|---|---|---|---:|---:|---:|---:|
| pick | n32 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 41.0 | 45.4 | 45.7 | 4 |
| pick | n32 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 79.9 | 472.1 | 507.7 | 4320 |
| pick | n32 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.6 | 0.9 | 4320 |
| pick | n32 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.2 | 0.2 | 216 |
| pick | n32 | 1920 x 1080 | picture read-back (no timed frame has one) | 3840.8 | 4185.0 | 5592.6 | 216 |
| pick | n32 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 70.1 | 428.3 | 451.1 | 216 |
| pick | n32 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 69.9 | 482.8 | 543.6 | 4320 |
| pick | n32 | 64 x 64 grid | box tests per ray (count) | 2.92 | 16.70 | 17.00 | |
| pick | n32 | 64 x 64 grid | triangle tests per ray (count) | 0.69 | 4.14 | 4.22 | |
| pick | n32 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 38.5 | | | |
| pick | n32 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 9.8 | | | |
| pick | n32 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 5.7 | 0.08 | | 4 trees |
| plain | n32 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 50.9 | 50.9 | 50.9 | 1 |
| plain | n32 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 88.6 | 491.5 | 520.2 | 4320 |
| plain | n32 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.6 | 0.9 | 4320 |
| plain | n32 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.2 | 0.2 | 216 |
| plain | n32 | 1920 x 1080 | picture read-back (no timed frame has one) | 3838.3 | 4076.9 | 5513.2 | 216 |
| plain | n32 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 80.1 | 441.3 | 480.5 | 216 |
| plain | n32 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 71.4 | 481.3 | 540.5 | 4320 |
| plain | n32 | 64 x 64 grid | box tests per ray (count) | 3.74 | 17.52 | 17.99 | |
| plain | n32 | 64 x 64 grid | triangle tests per ray (count) | 0.69 | 4.13 | 4.18 | |
| plain | n32 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 42.7 | | | |
| plain | n32 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 8.5 | | | |
| plain | n32 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 5.5 | 0.08 | | 1 trees |
| sah | n32 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 45.4 | 45.4 | 45.4 | 1 |
| sah | n32 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 90.6 | 479.2 | 505.9 | 4320 |
| sah | n32 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.6 | 0.8 | 4320 |
| sah | n32 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.3 | 0.4 | 216 |
| sah | n32 | 1920 x 1080 | picture read-back (no timed frame has one) | 3853.8 | 4091.3 | 5528.9 | 216 |
| sah | n32 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 80.1 | 486.4 | 493.3 | 216 |
| sah | n32 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 65.5 | 402.2 | 536.2 | 4320 |
| sah | n32 | 64 x 64 grid | box tests per ray (count) | 3.71 | 17.00 | 17.00 | |
| sah | n32 | 64 x 64 grid | triangle tests per ray (count) | 0.69 | 4.14 | 4.22 | |
| sah | n32 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 43.7 | | | |
| sah | n32 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 10.5 | | | |
| sah | n32 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 5.7 | 0.09 | | 1 trees |
| sah_b | n32 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 57.8 | 57.8 | 57.8 | 1 |
| sah_b | n32 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 88.1 | 479.2 | 506.7 | 4320 |
| sah_b | n32 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.5 | 0.8 | 4320 |
| sah_b | n32 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.2 | 0.2 | 216 |
| sah_b | n32 | 1920 x 1080 | picture read-back (no timed frame has one) | 3847.2 | 4181.3 | 5595.9 | 216 |
| sah_b | n32 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 79.6 | 476.6 | 497.4 | 216 |
| sah_b | n32 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 65.7 | 337.2 | 535.4 | 4320 |
| sah_b | n32 | 64 x 64 grid | box tests per ray (count) | 3.71 | 17.00 | 17.00 | |
| sah_b | n32 | 64 x 64 grid | triangle tests per ray (count) | 0.69 | 4.14 | 4.22 | |
| sah_b | n32 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 42.5 | | | |
| sah_b | n32 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 8.4 | | | |
| sah_b | n32 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 5.7 | 0.00 | | 1 trees |
| pick | n64 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 39.9 | 324.4 | 349.7 | 3 |
| pick | n64 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 118.3 | 637.0 | 650.2 | 720 |
| pick | n64 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.7 | 9.4 | 720 |
| pick | n64 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.2 | 0.2 | 36 |
| pick | n64 | 1920 x 1080 | picture read-back (no timed frame has one) | 3853.5 | 4557.0 | 5632.5 | 36 |
| pick | n64 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 105.7 | 509.8 | 512.3 | 36 |
| pick | n64 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 167.7 | 640.1 | 690.7 | 720 |
| pick | n64 | 64 x 64 grid | box tests per ray (count) | 3.77 | 15.67 | 15.95 | |
| pick | n64 | 64 x 64 grid | triangle tests per ray (count) | 0.72 | 4.22 | 4.40 | |
| pick | n64 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 57.0 | | | |
| pick | n64 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 12.5 | | | |
| pick | n64 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 6.0 | 0.08 | | 3 trees |
| plain | n64 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 22.5 | 22.5 | 22.5 | 1 |
| plain | n64 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 129.0 | 640.0 | 685.1 | 720 |
| plain | n64 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.7 | 9.4 | 720 |
| plain | n64 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.2 | 0.3 | 36 |
| plain | n64 | 1920 x 1080 | picture read-back (no timed frame has one) | 3889.3 | 4066.2 | 4090.9 | 36 |
| plain | n64 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 117.8 | 508.3 | 525.3 | 36 |
| plain | n64 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 168.8 | 641.3 | 717.6 | 720 |
| plain | n64 | 64 x 64 grid | box tests per ray (count) | 4.53 | 16.67 | 16.89 | |
| plain | n64 | 64 x 64 grid | triangle tests per ray (count) | 0.72 | 4.19 | 4.37 | |
| plain | n64 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 62.2 | | | |
| plain | n64 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 11.3 | | | |
| plain | n64 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 5.8 | 0.09 | | 1 trees |
| sah | n64 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 34.5 | 34.5 | 34.5 | 1 |
| sah | n64 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 128.0 | 633.9 | 656.4 | 720 |
| sah | n64 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.7 | 9.4 | 720 |
| sah | n64 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.3 | 0.3 | 36 |
| sah | n64 | 1920 x 1080 | picture read-back (no timed frame has one) | 3869.1 | 4049.0 | 4197.0 | 36 |
| sah | n64 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 125.7 | 565.7 | 588.5 | 36 |
| sah | n64 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 168.8 | 645.5 | 706.6 | 720 |
| sah | n64 | 64 x 64 grid | box tests per ray (count) | 4.46 | 15.96 | 16.00 | |
| sah | n64 | 64 x 64 grid | triangle tests per ray (count) | 0.72 | 4.22 | 4.40 | |
| sah | n64 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 61.7 | | | |
| sah | n64 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 2.3 | | | |
| sah | n64 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 6.0 | 0.09 | | 1 trees |
| sah_b | n64 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 25.1 | 25.1 | 25.1 | 1 |
| sah_b | n64 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 128.0 | 633.9 | 657.4 | 720 |
| sah_b | n64 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.7 | 9.3 | 720 |
| sah_b | n64 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.2 | 0.4 | 36 |
| sah_b | n64 | 1920 x 1080 | picture read-back (no timed frame has one) | 3864.4 | 4150.8 | 5094.5 | 36 |
| sah_b | n64 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 115.3 | 510.3 | 513.3 | 36 |
| sah_b | n64 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 168.3 | 643.0 | 730.0 | 720 |
| sah_b | n64 | 64 x 64 grid | box tests per ray (count) | 4.46 | 15.96 | 16.00 | |
| sah_b | n64 | 64 x 64 grid | triangle tests per ray (count) | 0.72 | 4.22 | 4.40 | |
| sah_b | n64 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 61.7 | | | |
| sah_b | n64 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 12.7 | | | |
| sah_b | n64 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 6.0 | 0.00 | | 1 trees |
| pick | wide4 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 31.4 | 31.5 | 31.5 | 3 |
| pick | wide4 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 148.5 | 682.1 | 713.5 | 720 |
| pick | wide4 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.8 | 9.5 | 720 |
| pick | wide4 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.2 | 0.4 | 36 |
| pick | wide4 | 1920 x 1080 | picture read-back (no timed frame has one) | 3854.7 | 4085.9 | 5047.3 | 36 |
| pick | wide4 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 134.9 | 546.8 | 565.8 | 36 |
| pick | wide4 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 167.6 | 646.5 | 683.2 | 720 |
| pick | wide4 | 64 x 64 grid | box tests per ray (count) | 5.31 | 17.55 | 17.85 | |
| pick | wide4 | 64 x 64 grid | triangle tests per ray (count) | 0.72 | 4.22 | 4.40 | |
| pick | wide4 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 71.6 | | | |
| pick | wide4 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 13.6 | | | |
| pick | wide4 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 5.4 | 0.08 | | 3 trees |
| plain | wide4 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 45.5 | 45.5 | 45.5 | 1 |
| plain | wide4 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 156.7 | 596.0 | 624.4 | 720 |
| plain | wide4 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.7 | 9.4 | 720 |
| plain | wide4 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.2 | 0.3 | 36 |
| plain | wide4 | 1920 x 1080 | picture read-back (no timed frame has one) | 3852.4 | 4735.4 | 5736.0 | 36 |
| plain | wide4 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 142.5 | 481.8 | 484.1 | 36 |
| plain | wide4 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 166.8 | 647.9 | 716.2 | 720 |
| plain | wide4 | 64 x 64 grid | box tests per ray (count) | 5.80 | 14.43 | 14.53 | |
| plain | wide4 | 64 x 64 grid | triangle tests per ray (count) | 0.72 | 4.19 | 4.36 | |
| plain | wide4 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 75.6 | | | |
| plain | wide4 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 14.1 | | | |
| plain | wide4 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 5.4 | 0.09 | | 1 trees |
| sah | wide4 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 33.9 | 33.9 | 33.9 | 1 |
| sah | wide4 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 155.6 | 596.0 | 611.3 | 720 |
| sah | wide4 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.8 | 9.4 | 720 |
| sah | wide4 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.2 | 0.3 | 36 |
| sah | wide4 | 1920 x 1080 | picture read-back (no timed frame has one) | 3884.6 | 4304.9 | 5247.3 | 36 |
| sah | wide4 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 142.1 | 478.8 | 488.8 | 36 |
| sah | wide4 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 166.1 | 657.8 | 694.7 | 720 |
| sah | wide4 | 64 x 64 grid | box tests per ray (count) | 5.76 | 13.97 | 14.00 | |
| sah | wide4 | 64 x 64 grid | triangle tests per ray (count) | 0.72 | 4.22 | 4.40 | |
| sah | wide4 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 75.1 | | | |
| sah | wide4 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 13.5 | | | |
| sah | wide4 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 5.7 | 0.09 | | 1 trees |
| sah_b | wide4 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 29.7 | 29.7 | 29.7 | 1 |
| sah_b | wide4 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 154.6 | 596.0 | 612.2 | 720 |
| sah_b | wide4 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.7 | 9.5 | 720 |
| sah_b | wide4 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.4 | 0.8 | 36 |
| sah_b | wide4 | 1920 x 1080 | picture read-back (no timed frame has one) | 3871.8 | 4114.9 | 5163.3 | 36 |
| sah_b | wide4 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 141.8 | 478.8 | 486.2 | 36 |
| sah_b | wide4 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 165.1 | 657.8 | 713.9 | 720 |
| sah_b | wide4 | 64 x 64 grid | box tests per ray (count) | 5.76 | 13.97 | 14.00 | |
| sah_b | wide4 | 64 x 64 grid | triangle tests per ray (count) | 0.72 | 4.22 | 4.40 | |
| sah_b | wide4 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 74.6 | | | |
| sah_b | wide4 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 12.9 | | | |
| sah_b | wide4 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 5.7 | 0.00 | | 1 trees |

### Cost breakdown: root/curved_torus

Microseconds. No timed frame has a read-back, a barrier or a sync inside it; the barrier, read-back and back-to-back rows are separate samples taken after the timed rounds. Test counts come from the counting build (never timed), on the winners' 64 x 64 ray grid.

| arm | layout | size | stage | p50 | p95 | p99 | samples |
|---|---|---|---|---:|---:|---:|---:|
| pick | n32 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 50.9 | 58.5 | 59.1 | 2 |
| pick | n32 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 114.2 | 580.6 | 597.0 | 4320 |
| pick | n32 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.6 | 0.9 | 4320 |
| pick | n32 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.2 | 0.4 | 216 |
| pick | n32 | 1920 x 1080 | picture read-back (no timed frame has one) | 3858.4 | 4119.6 | 5522.2 | 216 |
| pick | n32 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 101.7 | 506.9 | 517.8 | 216 |
| pick | n32 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 89.5 | 589.9 | 660.6 | 4320 |
| pick | n32 | 64 x 64 grid | box tests per ray (count) | 4.53 | 21.43 | 21.74 | |
| pick | n32 | 64 x 64 grid | triangle tests per ray (count) | 0.89 | 5.03 | 5.20 | |
| pick | n32 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 55.1 | | | |
| pick | n32 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 12.5 | | | |
| pick | n32 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 16.7 | 0.11 | | 2 trees |
| plain | n32 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 42.5 | 42.5 | 42.5 | 1 |
| plain | n32 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 114.2 | 580.6 | 598.8 | 4320 |
| plain | n32 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.6 | 1.0 | 4320 |
| plain | n32 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.2 | 0.3 | 216 |
| plain | n32 | 1920 x 1080 | picture read-back (no timed frame has one) | 3851.4 | 4121.6 | 5537.6 | 216 |
| plain | n32 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 101.0 | 512.0 | 549.5 | 216 |
| plain | n32 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 89.1 | 589.9 | 662.7 | 4320 |
| plain | n32 | 64 x 64 grid | box tests per ray (count) | 4.53 | 21.44 | 21.94 | |
| plain | n32 | 64 x 64 grid | triangle tests per ray (count) | 0.89 | 5.03 | 5.20 | |
| plain | n32 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 55.1 | | | |
| plain | n32 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 13.2 | | | |
| plain | n32 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 16.7 | 0.13 | | 1 trees |
| sah | n32 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 67.3 | 67.3 | 67.3 | 1 |
| sah | n32 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 118.3 | 607.2 | 624.6 | 4320 |
| sah | n32 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.6 | 0.9 | 4320 |
| sah | n32 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.2 | 0.4 | 0.5 | 216 |
| sah | n32 | 1920 x 1080 | picture read-back (no timed frame has one) | 3870.9 | 4101.3 | 5551.7 | 216 |
| sah | n32 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 103.9 | 595.4 | 603.2 | 216 |
| sah | n32 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 86.7 | 541.4 | 625.2 | 4320 |
| sah | n32 | 64 x 64 grid | box tests per ray (count) | 4.66 | 22.73 | 23.21 | |
| sah | n32 | 64 x 64 grid | triangle tests per ray (count) | 0.93 | 5.38 | 5.55 | |
| sah | n32 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 57.0 | | | |
| sah | n32 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 14.3 | | | |
| sah | n32 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 16.7 | 0.10 | | 1 trees |
| sah_b | n32 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 440.6 | 440.6 | 440.6 | 1 |
| sah_b | n32 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 119.3 | 607.3 | 624.6 | 4320 |
| sah_b | n32 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.6 | 0.9 | 4320 |
| sah_b | n32 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.2 | 0.4 | 216 |
| sah_b | n32 | 1920 x 1080 | picture read-back (no timed frame has one) | 3860.4 | 4312.4 | 5613.8 | 216 |
| sah_b | n32 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 103.6 | 594.6 | 606.0 | 216 |
| sah_b | n32 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 86.8 | 540.1 | 631.6 | 4320 |
| sah_b | n32 | 64 x 64 grid | box tests per ray (count) | 4.66 | 22.73 | 23.21 | |
| sah_b | n32 | 64 x 64 grid | triangle tests per ray (count) | 0.93 | 5.38 | 5.55 | |
| sah_b | n32 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 57.5 | | | |
| sah_b | n32 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 15.7 | | | |
| sah_b | n32 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 16.7 | 0.00 | | 1 trees |
| pick | n64 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 31.6 | 31.8 | 31.8 | 2 |
| pick | n64 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 157.7 | 756.8 | 804.3 | 720 |
| pick | n64 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.8 | 9.6 | 720 |
| pick | n64 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.2 | 0.4 | 36 |
| pick | n64 | 1920 x 1080 | picture read-back (no timed frame has one) | 3844.9 | 4093.0 | 5075.5 | 36 |
| pick | n64 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 138.2 | 613.2 | 628.8 | 36 |
| pick | n64 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 193.6 | 808.6 | 901.2 | 720 |
| pick | n64 | 64 x 64 grid | box tests per ray (count) | 5.21 | 20.68 | 21.14 | |
| pick | n64 | 64 x 64 grid | triangle tests per ray (count) | 0.91 | 5.14 | 5.44 | |
| pick | n64 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 76.0 | | | |
| pick | n64 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 19.5 | | | |
| pick | n64 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 17.5 | 0.11 | | 2 trees |
| plain | n64 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 31.5 | 31.5 | 31.5 | 1 |
| plain | n64 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 156.7 | 760.8 | 806.5 | 720 |
| plain | n64 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.8 | 9.5 | 720 |
| plain | n64 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.3 | 0.8 | 36 |
| plain | n64 | 1920 x 1080 | picture read-back (no timed frame has one) | 3864.5 | 4423.5 | 5589.2 | 36 |
| plain | n64 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 139.4 | 612.5 | 631.5 | 36 |
| plain | n64 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 198.7 | 790.2 | 855.7 | 720 |
| plain | n64 | 64 x 64 grid | box tests per ray (count) | 5.23 | 20.85 | 21.26 | |
| plain | n64 | 64 x 64 grid | triangle tests per ray (count) | 0.91 | 5.14 | 5.44 | |
| plain | n64 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 75.6 | | | |
| plain | n64 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 17.3 | | | |
| plain | n64 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 17.5 | 0.12 | | 1 trees |
| sah | n64 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 46.4 | 46.4 | 46.4 | 1 |
| sah | n64 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 161.8 | 807.0 | 869.2 | 720 |
| sah | n64 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.8 | 9.7 | 720 |
| sah | n64 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.2 | 0.3 | 36 |
| sah | n64 | 1920 x 1080 | picture read-back (no timed frame has one) | 3850.1 | 4136.9 | 4162.5 | 36 |
| sah | n64 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 153.3 | 749.8 | 814.7 | 36 |
| sah | n64 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 189.9 | 765.2 | 828.4 | 720 |
| sah | n64 | 64 x 64 grid | box tests per ray (count) | 5.36 | 22.45 | 22.72 | |
| sah | n64 | 64 x 64 grid | triangle tests per ray (count) | 0.97 | 5.69 | 6.10 | |
| sah | n64 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 78.0 | | | |
| sah | n64 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 8.5 | | | |
| sah | n64 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 17.5 | 0.10 | | 1 trees |
| sah_b | n64 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 36.2 | 36.2 | 36.2 | 1 |
| sah_b | n64 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 162.8 | 806.9 | 869.4 | 720 |
| sah_b | n64 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.7 | 9.5 | 720 |
| sah_b | n64 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.3 | 0.4 | 36 |
| sah_b | n64 | 1920 x 1080 | picture read-back (no timed frame has one) | 3862.8 | 4162.2 | 5120.4 | 36 |
| sah_b | n64 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 144.4 | 655.6 | 680.4 | 36 |
| sah_b | n64 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 189.0 | 763.6 | 883.3 | 720 |
| sah_b | n64 | 64 x 64 grid | box tests per ray (count) | 5.36 | 22.45 | 22.72 | |
| sah_b | n64 | 64 x 64 grid | triangle tests per ray (count) | 0.97 | 5.69 | 6.10 | |
| sah_b | n64 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 78.5 | | | |
| sah_b | n64 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 18.4 | | | |
| sah_b | n64 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 17.5 | 0.00 | | 1 trees |
| pick | wide4 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 40.4 | 42.6 | 42.9 | 2 |
| pick | wide4 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 174.6 | 694.3 | 730.9 | 720 |
| pick | wide4 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.7 | 10.5 | 720 |
| pick | wide4 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.2 | 0.3 | 36 |
| pick | wide4 | 1920 x 1080 | picture read-back (no timed frame has one) | 3854.7 | 4080.3 | 5119.0 | 36 |
| pick | wide4 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 160.4 | 560.6 | 572.4 | 36 |
| pick | wide4 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 192.3 | 788.2 | 895.4 | 720 |
| pick | wide4 | 64 x 64 grid | box tests per ray (count) | 6.72 | 20.04 | 20.36 | |
| pick | wide4 | 64 x 64 grid | triangle tests per ray (count) | 0.91 | 5.11 | 5.34 | |
| pick | wide4 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 84.2 | | | |
| pick | wide4 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 14.2 | | | |
| pick | wide4 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 17.0 | 0.11 | | 2 trees |
| plain | wide4 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 42.9 | 42.9 | 42.9 | 1 |
| plain | wide4 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 174.6 | 690.3 | 730.9 | 720 |
| plain | wide4 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.7 | 9.4 | 720 |
| plain | wide4 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.2 | 0.2 | 36 |
| plain | wide4 | 1920 x 1080 | picture read-back (no timed frame has one) | 3853.3 | 3982.2 | 3993.1 | 36 |
| plain | wide4 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 161.1 | 554.3 | 573.1 | 36 |
| plain | wide4 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 193.1 | 810.6 | 993.2 | 720 |
| plain | wide4 | 64 x 64 grid | box tests per ray (count) | 6.72 | 20.04 | 20.36 | |
| plain | wide4 | 64 x 64 grid | triangle tests per ray (count) | 0.91 | 5.11 | 5.34 | |
| plain | wide4 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 84.2 | | | |
| plain | wide4 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 13.5 | | | |
| plain | wide4 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 17.0 | 0.12 | | 1 trees |
| sah | wide4 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 225.2 | 225.2 | 225.2 | 1 |
| sah | wide4 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 178.2 | 732.2 | 781.3 | 720 |
| sah | wide4 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.8 | 9.6 | 720 |
| sah | wide4 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.2 | 0.4 | 36 |
| sah | wide4 | 1920 x 1080 | picture read-back (no timed frame has one) | 3896.8 | 5369.6 | 5638.9 | 36 |
| sah | wide4 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 164.8 | 597.6 | 707.4 | 36 |
| sah | wide4 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 189.4 | 795.5 | 899.5 | 720 |
| sah | wide4 | 64 x 64 grid | box tests per ray (count) | 6.82 | 21.18 | 21.48 | |
| sah | wide4 | 64 x 64 grid | triangle tests per ray (count) | 0.97 | 5.64 | 5.92 | |
| sah | wide4 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 85.9 | | | |
| sah | wide4 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 13.4 | | | |
| sah | wide4 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 17.5 | 0.10 | | 1 trees |
| sah_b | wide4 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 68.0 | 68.0 | 68.0 | 1 |
| sah_b | wide4 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 177.2 | 733.2 | 780.3 | 720 |
| sah_b | wide4 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.7 | 9.7 | 720 |
| sah_b | wide4 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.2 | 0.4 | 36 |
| sah_b | wide4 | 1920 x 1080 | picture read-back (no timed frame has one) | 3866.1 | 4456.5 | 5689.2 | 36 |
| sah_b | wide4 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 163.5 | 594.3 | 609.5 | 36 |
| sah_b | wide4 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 191.6 | 795.5 | 850.3 | 720 |
| sah_b | wide4 | 64 x 64 grid | box tests per ray (count) | 6.82 | 21.18 | 21.48 | |
| sah_b | wide4 | 64 x 64 grid | triangle tests per ray (count) | 0.97 | 5.64 | 5.92 | |
| sah_b | wide4 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 85.4 | | | |
| sah_b | wide4 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 13.6 | | | |
| sah_b | wide4 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 17.5 | 0.00 | | 1 trees |

### Cost breakdown: root/suzane_lvl_1

Microseconds. No timed frame has a read-back, a barrier or a sync inside it; the barrier, read-back and back-to-back rows are separate samples taken after the timed rounds. Test counts come from the counting build (never timed), on the winners' 64 x 64 ray grid.

| arm | layout | size | stage | p50 | p95 | p99 | samples |
|---|---|---|---|---:|---:|---:|---:|
| pick | n32 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 78.5 | 455.9 | 812.5 | 12 |
| pick | n32 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 151.6 | 681.0 | 809.6 | 4320 |
| pick | n32 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.6 | 0.9 | 4320 |
| pick | n32 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.2 | 0.2 | 216 |
| pick | n32 | 1920 x 1080 | picture read-back (no timed frame has one) | 3854.8 | 4112.4 | 5570.2 | 216 |
| pick | n32 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 110.7 | 603.6 | 695.9 | 216 |
| pick | n32 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 130.5 | 673.5 | 811.8 | 4320 |
| pick | n32 | 64 x 64 grid | box tests per ray (count) | 4.17 | 25.58 | 27.92 | |
| pick | n32 | 64 x 64 grid | triangle tests per ray (count) | 0.56 | 5.93 | 6.23 | |
| pick | n32 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 73.1 | | | |
| pick | n32 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 40.9 | | | |
| pick | n32 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 95.0 | 0.15 | | 12 trees |
| plain | n32 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 91.2 | 91.2 | 91.2 | 1 |
| plain | n32 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 150.5 | 689.2 | 823.1 | 4320 |
| plain | n32 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.6 | 0.9 | 4320 |
| plain | n32 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.2 | 0.3 | 216 |
| plain | n32 | 1920 x 1080 | picture read-back (no timed frame has one) | 3857.8 | 4072.2 | 5555.1 | 216 |
| plain | n32 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 110.1 | 612.5 | 708.0 | 216 |
| plain | n32 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 131.6 | 684.7 | 817.3 | 4320 |
| plain | n32 | 64 x 64 grid | box tests per ray (count) | 4.17 | 26.58 | 28.89 | |
| plain | n32 | 64 x 64 grid | triangle tests per ray (count) | 0.56 | 5.75 | 6.10 | |
| plain | n32 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 72.6 | | | |
| plain | n32 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 40.4 | | | |
| plain | n32 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 94.8 | 0.17 | | 1 trees |
| sah | n32 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 287.4 | 287.4 | 287.4 | 1 |
| sah | n32 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 157.7 | 716.9 | 864.1 | 4320 |
| sah | n32 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.6 | 0.9 | 4320 |
| sah | n32 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.3 | 0.4 | 216 |
| sah | n32 | 1920 x 1080 | picture read-back (no timed frame has one) | 3865.8 | 4094.2 | 4270.7 | 216 |
| sah | n32 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 114.9 | 700.1 | 827.0 | 216 |
| sah | n32 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 122.4 | 591.3 | 745.7 | 4320 |
| sah | n32 | 64 x 64 grid | box tests per ray (count) | 4.30 | 27.77 | 30.66 | |
| sah | n32 | 64 x 64 grid | triangle tests per ray (count) | 0.58 | 5.89 | 6.18 | |
| sah | n32 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 76.0 | | | |
| sah | n32 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 42.8 | | | |
| sah | n32 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 94.9 | 0.16 | | 1 trees |
| sah_b | n32 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 79.3 | 79.3 | 79.3 | 1 |
| sah_b | n32 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 157.7 | 717.8 | 865.1 | 4320 |
| sah_b | n32 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.6 | 0.9 | 4320 |
| sah_b | n32 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.2 | 0.2 | 216 |
| sah_b | n32 | 1920 x 1080 | picture read-back (no timed frame has one) | 3867.4 | 4127.6 | 5609.4 | 216 |
| sah_b | n32 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 112.7 | 692.4 | 814.2 | 216 |
| sah_b | n32 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 121.3 | 638.9 | 769.1 | 4320 |
| sah_b | n32 | 64 x 64 grid | box tests per ray (count) | 4.30 | 27.77 | 30.66 | |
| sah_b | n32 | 64 x 64 grid | triangle tests per ray (count) | 0.58 | 5.89 | 6.18 | |
| sah_b | n32 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 76.0 | | | |
| sah_b | n32 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 45.0 | | | |
| sah_b | n32 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 94.9 | 0.01 | | 1 trees |
| pick | n64 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 79.8 | 206.6 | 247.6 | 7 |
| pick | n64 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 234.5 | 866.3 | 1096.5 | 720 |
| pick | n64 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.8 | 9.4 | 720 |
| pick | n64 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.2 | 0.3 | 36 |
| pick | n64 | 1920 x 1080 | picture read-back (no timed frame has one) | 3845.8 | 4493.6 | 5835.8 | 36 |
| pick | n64 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 163.6 | 685.5 | 834.8 | 36 |
| pick | n64 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 270.1 | 902.4 | 1137.3 | 720 |
| pick | n64 | 64 x 64 grid | box tests per ray (count) | 4.99 | 25.05 | 26.77 | |
| pick | n64 | 64 x 64 grid | triangle tests per ray (count) | 0.61 | 5.88 | 6.38 | |
| pick | n64 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 113.1 | | | |
| pick | n64 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 70.9 | | | |
| pick | n64 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 99.9 | 0.17 | | 7 trees |
| plain | n64 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 84.1 | 84.1 | 84.1 | 1 |
| plain | n64 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 233.0 | 881.7 | 1116.0 | 720 |
| plain | n64 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.7 | 9.4 | 720 |
| plain | n64 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.2 | 0.4 | 36 |
| plain | n64 | 1920 x 1080 | picture read-back (no timed frame has one) | 3857.1 | 3994.0 | 5015.2 | 36 |
| plain | n64 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 163.3 | 713.9 | 849.2 | 36 |
| plain | n64 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 271.4 | 895.7 | 1116.6 | 720 |
| plain | n64 | 64 x 64 grid | box tests per ray (count) | 5.01 | 25.74 | 28.57 | |
| plain | n64 | 64 x 64 grid | triangle tests per ray (count) | 0.61 | 5.94 | 6.14 | |
| plain | n64 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 112.3 | | | |
| plain | n64 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 69.7 | | | |
| plain | n64 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 99.8 | 0.17 | | 1 trees |
| sah | n64 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 845.1 | 845.1 | 845.1 | 1 |
| sah | n64 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 246.8 | 939.1 | 1180.5 | 720 |
| sah | n64 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.7 | 9.4 | 720 |
| sah | n64 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.2 | 0.3 | 36 |
| sah | n64 | 1920 x 1080 | picture read-back (no timed frame has one) | 3851.8 | 4003.4 | 5012.1 | 36 |
| sah | n64 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 173.2 | 871.6 | 996.5 | 36 |
| sah | n64 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 268.2 | 892.5 | 1059.8 | 720 |
| sah | n64 | 64 x 64 grid | box tests per ray (count) | 5.21 | 27.14 | 30.19 | |
| sah | n64 | 64 x 64 grid | triangle tests per ray (count) | 0.63 | 6.15 | 6.34 | |
| sah | n64 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 119.0 | | | |
| sah | n64 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 73.6 | | | |
| sah | n64 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 99.8 | 0.17 | | 1 trees |
| sah_b | n64 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 83.2 | 83.2 | 83.2 | 1 |
| sah_b | n64 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 243.2 | 937.1 | 1178.6 | 720 |
| sah_b | n64 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.7 | 9.4 | 720 |
| sah_b | n64 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.2 | 0.3 | 36 |
| sah_b | n64 | 1920 x 1080 | picture read-back (no timed frame has one) | 3842.9 | 4045.5 | 4158.3 | 36 |
| sah_b | n64 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 169.1 | 761.3 | 893.2 | 36 |
| sah_b | n64 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 269.4 | 864.3 | 961.8 | 720 |
| sah_b | n64 | 64 x 64 grid | box tests per ray (count) | 5.21 | 27.14 | 30.19 | |
| sah_b | n64 | 64 x 64 grid | triangle tests per ray (count) | 0.63 | 6.15 | 6.34 | |
| sah_b | n64 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 117.3 | | | |
| sah_b | n64 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 74.1 | | | |
| sah_b | n64 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 99.8 | 0.03 | | 1 trees |
| pick | wide4 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 76.9 | 576.9 | 591.0 | 7 |
| pick | wide4 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 232.4 | 783.4 | 1025.9 | 720 |
| pick | wide4 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.8 | 9.5 | 720 |
| pick | wide4 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.2 | 0.2 | 36 |
| pick | wide4 | 1920 x 1080 | picture read-back (no timed frame has one) | 3828.8 | 4060.4 | 5143.7 | 36 |
| pick | wide4 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 177.8 | 635.6 | 767.5 | 36 |
| pick | wide4 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 270.6 | 930.6 | 1122.7 | 720 |
| pick | wide4 | 64 x 64 grid | box tests per ray (count) | 6.59 | 23.40 | 26.74 | |
| pick | wide4 | 64 x 64 grid | triangle tests per ray (count) | 0.60 | 5.82 | 6.34 | |
| pick | wide4 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 112.1 | | | |
| pick | wide4 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 54.7 | | | |
| pick | wide4 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 97.6 | 0.17 | | 7 trees |
| plain | wide4 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 594.5 | 594.5 | 594.5 | 1 |
| plain | wide4 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 234.5 | 796.7 | 1014.8 | 720 |
| plain | wide4 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.7 | 9.4 | 720 |
| plain | wide4 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.2 | 0.3 | 36 |
| plain | wide4 | 1920 x 1080 | picture read-back (no timed frame has one) | 3831.1 | 4555.9 | 6380.1 | 36 |
| plain | wide4 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 174.7 | 629.3 | 763.1 | 36 |
| plain | wide4 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 271.2 | 937.0 | 1129.5 | 720 |
| plain | wide4 | 64 x 64 grid | box tests per ray (count) | 6.59 | 23.93 | 27.82 | |
| plain | wide4 | 64 x 64 grid | triangle tests per ray (count) | 0.60 | 5.95 | 6.05 | |
| plain | wide4 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 113.1 | | | |
| plain | wide4 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 59.8 | | | |
| plain | wide4 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 97.8 | 0.17 | | 1 trees |
| sah | wide4 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 305.3 | 305.3 | 305.3 | 1 |
| sah | wide4 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 251.9 | 826.5 | 1039.0 | 720 |
| sah | wide4 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.7 | 9.5 | 720 |
| sah | wide4 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.2 | 0.3 | 36 |
| sah | wide4 | 1920 x 1080 | picture read-back (no timed frame has one) | 3852.8 | 4025.4 | 5227.0 | 36 |
| sah | wide4 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 183.2 | 666.3 | 808.7 | 36 |
| sah | wide4 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 266.0 | 902.5 | 1054.2 | 720 |
| sah | wide4 | 64 x 64 grid | box tests per ray (count) | 6.68 | 24.31 | 28.37 | |
| sah | wide4 | 64 x 64 grid | triangle tests per ray (count) | 0.63 | 6.12 | 6.33 | |
| sah | wide4 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 121.5 | | | |
| sah | wide4 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 68.7 | | | |
| sah | wide4 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 95.8 | 0.17 | | 1 trees |
| sah_b | wide4 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 77.2 | 77.2 | 77.2 | 1 |
| sah_b | wide4 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 253.4 | 825.5 | 1037.3 | 720 |
| sah_b | wide4 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.7 | 9.4 | 720 |
| sah_b | wide4 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.2 | 0.2 | 36 |
| sah_b | wide4 | 1920 x 1080 | picture read-back (no timed frame has one) | 3858.7 | 4473.3 | 5641.9 | 36 |
| sah_b | wide4 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 183.0 | 656.8 | 783.1 | 36 |
| sah_b | wide4 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 265.4 | 941.4 | 1132.2 | 720 |
| sah_b | wide4 | 64 x 64 grid | box tests per ray (count) | 6.68 | 24.31 | 28.37 | |
| sah_b | wide4 | 64 x 64 grid | triangle tests per ray (count) | 0.63 | 6.12 | 6.33 | |
| sah_b | wide4 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 122.2 | | | |
| sah_b | wide4 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 70.4 | | | |
| sah_b | wide4 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 95.8 | 0.03 | | 1 trees |

### Cost breakdown: classifier/bunny

Microseconds. No timed frame has a read-back, a barrier or a sync inside it; the barrier, read-back and back-to-back rows are separate samples taken after the timed rounds. Test counts come from the counting build (never timed), on the winners' 64 x 64 ray grid.

| arm | layout | size | stage | p50 | p95 | p99 | samples |
|---|---|---|---|---:|---:|---:|---:|
| classifier | n32 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 91.0 | 586.3 | 972.7 | 17 |
| classifier | n32 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 182.8 | 800.8 | 872.3 | 4320 |
| classifier | n32 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.6 | 0.9 | 4320 |
| classifier | n32 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.2 | 0.2 | 216 |
| classifier | n32 | 1920 x 1080 | picture read-back (no timed frame has one) | 3842.4 | 4110.6 | 5597.5 | 216 |
| classifier | n32 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 134.9 | 708.3 | 758.6 | 216 |
| classifier | n32 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 153.1 | 751.0 | 870.8 | 4320 |
| classifier | n32 | 64 x 64 grid | box tests per ray (count) | 4.77 | 31.82 | 33.41 | |
| classifier | n32 | 64 x 64 grid | triangle tests per ray (count) | 0.59 | 5.60 | 5.83 | |
| classifier | n32 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 88.1 | | | |
| classifier | n32 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 47.9 | | | |
| classifier | n32 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 122.2 | 0.18 | | 17 trees |
| constant | n32 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 82.8 | 82.8 | 82.8 | 1 |
| constant | n32 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 185.9 | 795.6 | 875.3 | 4320 |
| constant | n32 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.6 | 0.9 | 4320 |
| constant | n32 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.2 | 0.2 | 216 |
| constant | n32 | 1920 x 1080 | picture read-back (no timed frame has one) | 3839.1 | 4094.8 | 5525.2 | 216 |
| constant | n32 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 138.0 | 705.2 | 759.7 | 216 |
| constant | n32 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 151.1 | 743.2 | 873.4 | 4320 |
| constant | n32 | 64 x 64 grid | box tests per ray (count) | 4.83 | 32.21 | 33.41 | |
| constant | n32 | 64 x 64 grid | triangle tests per ray (count) | 0.60 | 5.47 | 5.82 | |
| constant | n32 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 89.6 | | | |
| constant | n32 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 47.9 | | | |
| constant | n32 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 121.7 | 0.17 | | 1 trees |
| sah | n32 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 452.2 | 452.2 | 452.2 | 1 |
| sah | n32 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 188.4 | 796.7 | 880.6 | 4320 |
| sah | n32 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.6 | 0.9 | 4320 |
| sah | n32 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.4 | 0.5 | 216 |
| sah | n32 | 1920 x 1080 | picture read-back (no timed frame has one) | 3856.2 | 4146.1 | 5509.5 | 216 |
| sah | n32 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 135.8 | 770.2 | 831.7 | 216 |
| sah | n32 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 144.4 | 609.3 | 868.1 | 4320 |
| sah | n32 | 64 x 64 grid | box tests per ray (count) | 4.82 | 32.28 | 33.30 | |
| sah | n32 | 64 x 64 grid | triangle tests per ray (count) | 0.59 | 5.50 | 5.85 | |
| sah | n32 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 90.9 | | | |
| sah | n32 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 52.6 | | | |
| sah | n32 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 121.4 | 0.24 | | 1 trees |
| sah_b | n32 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 101.3 | 101.3 | 101.3 | 1 |
| sah_b | n32 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 188.9 | 795.6 | 882.7 | 4320 |
| sah_b | n32 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.6 | 0.9 | 4320 |
| sah_b | n32 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.2 | 0.3 | 216 |
| sah_b | n32 | 1920 x 1080 | picture read-back (no timed frame has one) | 3848.5 | 4137.7 | 5630.1 | 216 |
| sah_b | n32 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 135.6 | 753.5 | 835.2 | 216 |
| sah_b | n32 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 145.2 | 622.7 | 868.7 | 4320 |
| sah_b | n32 | 64 x 64 grid | box tests per ray (count) | 4.82 | 32.28 | 33.30 | |
| sah_b | n32 | 64 x 64 grid | triangle tests per ray (count) | 0.59 | 5.50 | 5.85 | |
| sah_b | n32 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 91.1 | | | |
| sah_b | n32 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 53.4 | | | |
| sah_b | n32 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 121.4 | 0.03 | | 1 trees |
| classifier | n64 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 98.8 | 550.6 | 572.8 | 7 |
| classifier | n64 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 266.8 | 1103.0 | 1391.2 | 720 |
| classifier | n64 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.8 | 9.6 | 720 |
| classifier | n64 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.3 | 0.5 | 36 |
| classifier | n64 | 1920 x 1080 | picture read-back (no timed frame has one) | 3863.1 | 4012.7 | 5359.7 | 36 |
| classifier | n64 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 198.9 | 905.1 | 930.7 | 36 |
| classifier | n64 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 265.8 | 1032.6 | 1251.6 | 720 |
| classifier | n64 | 64 x 64 grid | box tests per ray (count) | 5.80 | 30.85 | 31.62 | |
| classifier | n64 | 64 x 64 grid | triangle tests per ray (count) | 0.68 | 5.77 | 5.85 | |
| classifier | n64 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 128.6 | | | |
| classifier | n64 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 67.8 | | | |
| classifier | n64 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 128.4 | 0.19 | | 7 trees |
| constant | n64 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 98.8 | 98.8 | 98.8 | 1 |
| constant | n64 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 267.8 | 1095.7 | 1387.1 | 720 |
| constant | n64 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.7 | 9.4 | 720 |
| constant | n64 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.3 | 0.4 | 36 |
| constant | n64 | 1920 x 1080 | picture read-back (no timed frame has one) | 3876.3 | 4142.9 | 5183.9 | 36 |
| constant | n64 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 197.7 | 898.9 | 910.4 | 36 |
| constant | n64 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 269.6 | 1017.1 | 1263.8 | 720 |
| constant | n64 | 64 x 64 grid | box tests per ray (count) | 5.79 | 30.64 | 32.01 | |
| constant | n64 | 64 x 64 grid | triangle tests per ray (count) | 0.67 | 5.58 | 5.68 | |
| constant | n64 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 129.1 | | | |
| constant | n64 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 70.1 | | | |
| constant | n64 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 128.1 | 0.19 | | 1 trees |
| sah | n64 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 115.3 | 115.3 | 115.3 | 1 |
| sah | n64 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 267.3 | 1094.7 | 1390.4 | 720 |
| sah | n64 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.8 | 9.6 | 720 |
| sah | n64 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.3 | 0.4 | 36 |
| sah | n64 | 1920 x 1080 | picture read-back (no timed frame has one) | 3865.2 | 4085.2 | 5168.3 | 36 |
| sah | n64 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 207.7 | 997.2 | 1023.5 | 36 |
| sah | n64 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 267.0 | 1047.7 | 1153.8 | 720 |
| sah | n64 | 64 x 64 grid | box tests per ray (count) | 5.82 | 30.71 | 31.99 | |
| sah | n64 | 64 x 64 grid | triangle tests per ray (count) | 0.67 | 5.60 | 5.69 | |
| sah | n64 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 128.9 | | | |
| sah | n64 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 59.6 | | | |
| sah | n64 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 127.8 | 0.19 | | 1 trees |
| sah_b | n64 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 103.2 | 103.2 | 103.2 | 1 |
| sah_b | n64 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 266.2 | 1094.7 | 1393.5 | 720 |
| sah_b | n64 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.8 | 9.4 | 720 |
| sah_b | n64 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.3 | 0.3 | 36 |
| sah_b | n64 | 1920 x 1080 | picture read-back (no timed frame has one) | 3865.6 | 4030.2 | 4140.2 | 36 |
| sah_b | n64 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 199.4 | 889.1 | 917.6 | 36 |
| sah_b | n64 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 267.6 | 1026.1 | 1287.6 | 720 |
| sah_b | n64 | 64 x 64 grid | box tests per ray (count) | 5.82 | 30.71 | 31.99 | |
| sah_b | n64 | 64 x 64 grid | triangle tests per ray (count) | 0.67 | 5.60 | 5.69 | |
| sah_b | n64 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 128.4 | | | |
| sah_b | n64 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 66.8 | | | |
| sah_b | n64 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 127.8 | 0.04 | | 1 trees |
| classifier | wide4 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 89.3 | 307.1 | 379.7 | 7 |
| classifier | wide4 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 261.1 | 989.3 | 1263.4 | 720 |
| classifier | wide4 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.7 | 9.4 | 720 |
| classifier | wide4 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.2 | 0.4 | 36 |
| classifier | wide4 | 1920 x 1080 | picture read-back (no timed frame has one) | 3861.2 | 4103.3 | 5189.4 | 36 |
| classifier | wide4 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 214.8 | 804.9 | 826.2 | 36 |
| classifier | wide4 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 267.8 | 1030.8 | 1270.9 | 720 |
| classifier | wide4 | 64 x 64 grid | box tests per ray (count) | 7.38 | 29.47 | 30.97 | |
| classifier | wide4 | 64 x 64 grid | triangle tests per ray (count) | 0.67 | 5.67 | 5.76 | |
| classifier | wide4 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 125.9 | | | |
| classifier | wide4 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 46.3 | | | |
| classifier | wide4 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 126.9 | 0.19 | | 7 trees |
| constant | wide4 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 397.8 | 397.8 | 397.8 | 1 |
| constant | wide4 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 264.7 | 989.2 | 1250.7 | 720 |
| constant | wide4 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.8 | 9.5 | 720 |
| constant | wide4 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.2 | 0.2 | 36 |
| constant | wide4 | 1920 x 1080 | picture read-back (no timed frame has one) | 3869.4 | 4527.5 | 5606.1 | 36 |
| constant | wide4 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 216.5 | 802.2 | 821.9 | 36 |
| constant | wide4 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 266.9 | 1086.0 | 1163.6 | 720 |
| constant | wide4 | 64 x 64 grid | box tests per ray (count) | 7.37 | 29.78 | 31.03 | |
| constant | wide4 | 64 x 64 grid | triangle tests per ray (count) | 0.66 | 5.54 | 5.62 | |
| constant | wide4 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 127.7 | | | |
| constant | wide4 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 48.2 | | | |
| constant | wide4 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 127.3 | 0.19 | | 1 trees |
| sah | wide4 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 329.7 | 329.7 | 329.7 | 1 |
| sah | wide4 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 268.8 | 988.2 | 1247.2 | 720 |
| sah | wide4 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.8 | 9.4 | 720 |
| sah | wide4 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.2 | 0.4 | 36 |
| sah | wide4 | 1920 x 1080 | picture read-back (no timed frame has one) | 3873.2 | 4128.1 | 5135.3 | 36 |
| sah | wide4 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 213.6 | 812.0 | 861.6 | 36 |
| sah | wide4 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 264.9 | 1076.7 | 1294.0 | 720 |
| sah | wide4 | 64 x 64 grid | box tests per ray (count) | 7.39 | 29.85 | 31.04 | |
| sah | wide4 | 64 x 64 grid | triangle tests per ray (count) | 0.67 | 5.56 | 5.62 | |
| sah | wide4 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 129.6 | | | |
| sah | wide4 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 55.2 | | | |
| sah | wide4 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 126.9 | 0.19 | | 1 trees |
| sah_b | wide4 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 106.2 | 106.2 | 106.2 | 1 |
| sah_b | wide4 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 268.3 | 987.2 | 1250.9 | 720 |
| sah_b | wide4 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.8 | 9.6 | 720 |
| sah_b | wide4 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.3 | 0.4 | 36 |
| sah_b | wide4 | 1920 x 1080 | picture read-back (no timed frame has one) | 3867.4 | 4508.1 | 5630.1 | 36 |
| sah_b | wide4 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 213.8 | 811.9 | 830.5 | 36 |
| sah_b | wide4 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 270.3 | 1026.5 | 1269.4 | 720 |
| sah_b | wide4 | 64 x 64 grid | box tests per ray (count) | 7.39 | 29.85 | 31.04 | |
| sah_b | wide4 | 64 x 64 grid | triangle tests per ray (count) | 0.67 | 5.56 | 5.62 | |
| sah_b | wide4 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 129.4 | | | |
| sah_b | wide4 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 54.5 | | | |
| sah_b | wide4 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 126.9 | 0.04 | | 1 trees |

### Cost breakdown: hybrid61/bunny

Microseconds. No timed frame has a read-back, a barrier or a sync inside it; the barrier, read-back and back-to-back rows are separate samples taken after the timed rounds. Test counts come from the counting build (never timed), on the winners' 64 x 64 ray grid.

| arm | layout | size | stage | p50 | p95 | p99 | samples |
|---|---|---|---|---:|---:|---:|---:|
| h0 | n32 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 84.0 | 98.5 | 108.6 | 216 |
| h0 | n32 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 229.4 | 256.0 | 268.3 | 4320 |
| h0 | n32 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.6 | 0.9 | 4320 |
| h0 | n32 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.2 | 0.2 | 216 |
| h0 | n32 | 1920 x 1080 | picture read-back (no timed frame has one) | 3843.6 | 4099.6 | 5493.9 | 216 |
| h0 | n32 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 194.6 | 217.4 | 227.8 | 216 |
| h0 | n32 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 182.5 | 290.0 | 416.5 | 4320 |
| h0 | n32 | 64 x 64 grid | box tests per ray (count) | 8.50 | 9.46 | 9.80 | |
| h0 | n32 | 64 x 64 grid | triangle tests per ray (count) | 1.19 | 1.40 | 1.45 | |
| h0 | n32 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 110.6 | | | |
| h0 | n32 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 34.8 | | | |
| h0 | n32 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 122.2 | 0.18 | | 216 trees |
| h1 | n32 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 80.4 | 97.3 | 169.6 | 216 |
| h1 | n32 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 228.4 | 257.0 | 270.3 | 4320 |
| h1 | n32 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.6 | 0.9 | 4320 |
| h1 | n32 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.2 | 0.3 | 216 |
| h1 | n32 | 1920 x 1080 | picture read-back (no timed frame has one) | 3839.9 | 4054.1 | 5525.0 | 216 |
| h1 | n32 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 193.8 | 216.6 | 227.4 | 216 |
| h1 | n32 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 178.1 | 291.8 | 388.2 | 4320 |
| h1 | n32 | 64 x 64 grid | box tests per ray (count) | 8.40 | 9.39 | 9.79 | |
| h1 | n32 | 64 x 64 grid | triangle tests per ray (count) | 1.19 | 1.41 | 1.45 | |
| h1 | n32 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 110.1 | | | |
| h1 | n32 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 34.6 | | | |
| h1 | n32 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 122.4 | 0.17 | | 216 trees |
| heuristic | n32 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 242.1 | 775.4 | 970.8 | 216 |
| heuristic | n32 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 229.4 | 257.0 | 269.3 | 4320 |
| heuristic | n32 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.6 | 0.9 | 4320 |
| heuristic | n32 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.2 | 0.2 | 216 |
| heuristic | n32 | 1920 x 1080 | picture read-back (no timed frame has one) | 3838.8 | 4058.6 | 5566.4 | 216 |
| heuristic | n32 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 195.6 | 218.3 | 227.8 | 216 |
| heuristic | n32 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 183.9 | 288.8 | 439.0 | 4320 |
| heuristic | n32 | 64 x 64 grid | box tests per ray (count) | 8.61 | 9.57 | 9.90 | |
| heuristic | n32 | 64 x 64 grid | triangle tests per ray (count) | 1.18 | 1.40 | 1.44 | |
| heuristic | n32 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 110.6 | | | |
| heuristic | n32 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 33.8 | | | |
| heuristic | n32 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 123.3 | 0.17 | | 216 trees |
| sah | n32 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 4152.8 | 4152.8 | 4152.8 | 1 |
| sah | n32 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 225.3 | 252.9 | 266.2 | 4320 |
| sah | n32 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.6 | 0.9 | 4320 |
| sah | n32 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.2 | 0.3 | 0.4 | 216 |
| sah | n32 | 1920 x 1080 | picture read-back (no timed frame has one) | 3855.3 | 4248.6 | 5547.1 | 216 |
| sah | n32 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 191.7 | 213.4 | 223.0 | 216 |
| sah | n32 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 162.8 | 290.8 | 400.2 | 4320 |
| sah | n32 | 64 x 64 grid | box tests per ray (count) | 8.31 | 9.26 | 9.57 | |
| sah | n32 | 64 x 64 grid | triangle tests per ray (count) | 1.17 | 1.40 | 1.45 | |
| sah | n32 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 108.6 | | | |
| sah | n32 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 33.6 | | | |
| sah | n32 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 121.4 | 0.18 | | 1 trees |
| sah_b | n32 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 111.9 | 111.9 | 111.9 | 1 |
| sah_b | n32 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 225.3 | 252.9 | 266.2 | 4320 |
| sah_b | n32 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.6 | 0.9 | 4320 |
| sah_b | n32 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.2 | 0.2 | 216 |
| sah_b | n32 | 1920 x 1080 | picture read-back (no timed frame has one) | 3843.3 | 4021.2 | 5508.1 | 216 |
| sah_b | n32 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 191.4 | 213.0 | 221.6 | 216 |
| sah_b | n32 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 162.4 | 289.4 | 398.9 | 4320 |
| sah_b | n32 | 64 x 64 grid | box tests per ray (count) | 8.31 | 9.26 | 9.57 | |
| sah_b | n32 | 64 x 64 grid | triangle tests per ray (count) | 1.17 | 1.40 | 1.45 | |
| sah_b | n32 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 108.6 | | | |
| sah_b | n32 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 33.9 | | | |
| sah_b | n32 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 121.4 | 0.05 | | 1 trees |
| h0 | n64 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 81.5 | 282.7 | 390.6 | 36 |
| h0 | n64 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 347.1 | 413.7 | 434.2 | 720 |
| h0 | n64 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.7 | 9.4 | 720 |
| h0 | n64 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.2 | 0.2 | 36 |
| h0 | n64 | 1920 x 1080 | picture read-back (no timed frame has one) | 3855.3 | 5587.4 | 5973.7 | 36 |
| h0 | n64 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 266.6 | 305.4 | 315.8 | 36 |
| h0 | n64 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 356.2 | 428.3 | 605.8 | 720 |
| h0 | n64 | 64 x 64 grid | box tests per ray (count) | 8.81 | 9.74 | 10.11 | |
| h0 | n64 | 64 x 64 grid | triangle tests per ray (count) | 1.19 | 1.45 | 1.49 | |
| h0 | n64 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 167.4 | | | |
| h0 | n64 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 80.5 | | | |
| h0 | n64 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 128.8 | 0.14 | | 36 trees |
| h1 | n64 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 89.8 | 544.0 | 613.5 | 36 |
| h1 | n64 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 348.2 | 385.1 | 405.3 | 720 |
| h1 | n64 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.7 | 9.5 | 720 |
| h1 | n64 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.2 | 0.3 | 36 |
| h1 | n64 | 1920 x 1080 | picture read-back (no timed frame has one) | 3849.6 | 4649.7 | 5577.0 | 36 |
| h1 | n64 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 267.6 | 300.8 | 306.3 | 36 |
| h1 | n64 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 358.2 | 424.3 | 552.1 | 720 |
| h1 | n64 | 64 x 64 grid | box tests per ray (count) | 8.64 | 9.69 | 9.97 | |
| h1 | n64 | 64 x 64 grid | triangle tests per ray (count) | 1.20 | 1.43 | 1.48 | |
| h1 | n64 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 167.9 | | | |
| h1 | n64 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 80.5 | | | |
| h1 | n64 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 128.8 | 0.14 | | 36 trees |
| heuristic | n64 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 85.6 | 432.9 | 838.9 | 36 |
| heuristic | n64 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 347.1 | 403.5 | 415.5 | 720 |
| heuristic | n64 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.7 | 9.5 | 720 |
| heuristic | n64 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.2 | 0.3 | 36 |
| heuristic | n64 | 1920 x 1080 | picture read-back (no timed frame has one) | 3852.0 | 4021.4 | 4034.8 | 36 |
| heuristic | n64 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 269.0 | 303.4 | 314.6 | 36 |
| heuristic | n64 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 359.3 | 434.8 | 661.1 | 720 |
| heuristic | n64 | 64 x 64 grid | box tests per ray (count) | 8.92 | 9.94 | 10.20 | |
| heuristic | n64 | 64 x 64 grid | triangle tests per ray (count) | 1.18 | 1.41 | 1.47 | |
| heuristic | n64 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 167.4 | | | |
| heuristic | n64 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 78.1 | | | |
| heuristic | n64 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 129.8 | 0.14 | | 36 trees |
| sah | n64 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 1147.9 | 1147.9 | 1147.9 | 1 |
| sah | n64 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 338.9 | 398.3 | 407.6 | 720 |
| sah | n64 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.7 | 9.4 | 720 |
| sah | n64 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.2 | 0.2 | 36 |
| sah | n64 | 1920 x 1080 | picture read-back (no timed frame has one) | 3864.0 | 4114.4 | 5056.6 | 36 |
| sah | n64 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 280.3 | 325.5 | 347.6 | 36 |
| sah | n64 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 355.9 | 422.4 | 581.7 | 720 |
| sah | n64 | 64 x 64 grid | box tests per ray (count) | 8.55 | 9.51 | 9.80 | |
| sah | n64 | 64 x 64 grid | triangle tests per ray (count) | 1.17 | 1.40 | 1.47 | |
| sah | n64 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 163.5 | | | |
| sah | n64 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 58.7 | | | |
| sah | n64 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 127.8 | 0.21 | | 1 trees |
| sah_b | n64 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 124.7 | 124.7 | 124.7 | 1 |
| sah_b | n64 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 338.9 | 395.3 | 409.4 | 720 |
| sah_b | n64 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.8 | 9.4 | 720 |
| sah_b | n64 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.2 | 0.3 | 36 |
| sah_b | n64 | 1920 x 1080 | picture read-back (no timed frame has one) | 3854.8 | 5564.6 | 5584.1 | 36 |
| sah_b | n64 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 260.8 | 290.9 | 303.8 | 36 |
| sah_b | n64 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 354.1 | 416.2 | 472.0 | 720 |
| sah_b | n64 | 64 x 64 grid | box tests per ray (count) | 8.55 | 9.51 | 9.80 | |
| sah_b | n64 | 64 x 64 grid | triangle tests per ray (count) | 1.17 | 1.40 | 1.47 | |
| sah_b | n64 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 163.5 | | | |
| sah_b | n64 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 78.1 | | | |
| sah_b | n64 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 127.8 | 0.01 | | 1 trees |
| h0 | wide4 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 80.0 | 320.7 | 372.4 | 36 |
| h0 | wide4 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 335.9 | 402.5 | 420.7 | 720 |
| h0 | wide4 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.7 | 9.3 | 720 |
| h0 | wide4 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.2 | 0.3 | 36 |
| h0 | wide4 | 1920 x 1080 | picture read-back (no timed frame has one) | 3855.4 | 3966.4 | 4012.5 | 36 |
| h0 | wide4 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 273.0 | 297.5 | 313.9 | 36 |
| h0 | wide4 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 356.6 | 430.4 | 470.7 | 720 |
| h0 | wide4 | 64 x 64 grid | box tests per ray (count) | 10.00 | 10.93 | 11.24 | |
| h0 | wide4 | 64 x 64 grid | triangle tests per ray (count) | 1.17 | 1.43 | 1.47 | |
| h0 | wide4 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 162.0 | | | |
| h0 | wide4 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 62.8 | | | |
| h0 | wide4 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 127.0 | 0.14 | | 36 trees |
| h1 | wide4 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 79.8 | 268.6 | 310.9 | 36 |
| h1 | wide4 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 337.9 | 372.7 | 401.4 | 720 |
| h1 | wide4 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.8 | 9.2 | 720 |
| h1 | wide4 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.3 | 0.5 | 36 |
| h1 | wide4 | 1920 x 1080 | picture read-back (no timed frame has one) | 3829.8 | 4040.3 | 4319.5 | 36 |
| h1 | wide4 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 269.3 | 294.0 | 304.1 | 36 |
| h1 | wide4 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 353.6 | 422.1 | 527.0 | 720 |
| h1 | wide4 | 64 x 64 grid | box tests per ray (count) | 9.92 | 10.91 | 11.17 | |
| h1 | wide4 | 64 x 64 grid | triangle tests per ray (count) | 1.19 | 1.41 | 1.46 | |
| h1 | wide4 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 163.0 | | | |
| h1 | wide4 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 68.6 | | | |
| h1 | wide4 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 127.3 | 0.14 | | 36 trees |
| heuristic | wide4 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 80.3 | 400.8 | 661.9 | 36 |
| heuristic | wide4 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 338.9 | 390.1 | 397.3 | 720 |
| heuristic | wide4 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.8 | 9.3 | 720 |
| heuristic | wide4 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.2 | 0.4 | 36 |
| heuristic | wide4 | 1920 x 1080 | picture read-back (no timed frame has one) | 3850.6 | 4000.8 | 4065.2 | 36 |
| heuristic | wide4 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 270.6 | 296.5 | 306.7 | 36 |
| heuristic | wide4 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 360.1 | 429.9 | 468.9 | 720 |
| heuristic | wide4 | 64 x 64 grid | box tests per ray (count) | 10.13 | 11.10 | 11.35 | |
| heuristic | wide4 | 64 x 64 grid | triangle tests per ray (count) | 1.16 | 1.39 | 1.46 | |
| heuristic | wide4 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 163.5 | | | |
| heuristic | wide4 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 68.4 | | | |
| heuristic | wide4 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 129.3 | 0.14 | | 36 trees |
| sah | wide4 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 1123.2 | 1123.2 | 1123.2 | 1 |
| sah | wide4 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 325.6 | 374.9 | 387.1 | 720 |
| sah | wide4 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.7 | 9.4 | 720 |
| sah | wide4 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.2 | 0.2 | 36 |
| sah | wide4 | 1920 x 1080 | picture read-back (no timed frame has one) | 3848.5 | 3964.5 | 4076.0 | 36 |
| sah | wide4 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 264.1 | 294.4 | 338.5 | 36 |
| sah | wide4 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 351.4 | 423.3 | 539.4 | 720 |
| sah | wide4 | 64 x 64 grid | box tests per ray (count) | 9.78 | 10.76 | 10.98 | |
| sah | wide4 | 64 x 64 grid | triangle tests per ray (count) | 1.16 | 1.40 | 1.46 | |
| sah | wide4 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 157.0 | | | |
| sah | wide4 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 61.6 | | | |
| sah | wide4 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 126.9 | 0.21 | | 1 trees |
| sah_b | wide4 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 120.6 | 120.6 | 120.6 | 1 |
| sah_b | wide4 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 325.6 | 374.8 | 387.9 | 720 |
| sah_b | wide4 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.7 | 9.4 | 720 |
| sah_b | wide4 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.2 | 0.2 | 36 |
| sah_b | wide4 | 1920 x 1080 | picture read-back (no timed frame has one) | 3840.4 | 3929.8 | 3932.8 | 36 |
| sah_b | wide4 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 262.7 | 293.2 | 300.4 | 36 |
| sah_b | wide4 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 352.4 | 421.5 | 538.5 | 720 |
| sah_b | wide4 | 64 x 64 grid | box tests per ray (count) | 9.78 | 10.76 | 10.98 | |
| sah_b | wide4 | 64 x 64 grid | triangle tests per ray (count) | 1.16 | 1.40 | 1.46 | |
| sah_b | wide4 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 157.0 | | | |
| sah_b | wide4 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 62.9 | | | |
| sah_b | wide4 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 126.9 | 0.01 | | 1 trees |

### Cost breakdown: hybrid47/bunny

Microseconds. No timed frame has a read-back, a barrier or a sync inside it; the barrier, read-back and back-to-back rows are separate samples taken after the timed rounds. Test counts come from the counting build (never timed), on the winners' 64 x 64 ray grid.

| arm | layout | size | stage | p50 | p95 | p99 | samples |
|---|---|---|---|---:|---:|---:|---:|
| h0 | n32 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 85.8 | 95.7 | 196.6 | 60 |
| h0 | n32 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 227.3 | 268.4 | 318.5 | 1200 |
| h0 | n32 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.6 | 9.2 | 1200 |
| h0 | n32 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.2 | 0.2 | 60 |
| h0 | n32 | 1920 x 1080 | picture read-back (no timed frame has one) | 3837.1 | 3988.3 | 5508.3 | 60 |
| h0 | n32 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 193.0 | 222.2 | 236.7 | 60 |
| h0 | n32 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 160.1 | 296.0 | 448.3 | 1200 |
| h0 | n32 | 64 x 64 grid | box tests per ray (count) | 8.45 | 9.53 | 9.84 | |
| h0 | n32 | 64 x 64 grid | triangle tests per ray (count) | 1.18 | 1.43 | 1.48 | |
| h0 | n32 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 109.6 | | | |
| h0 | n32 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 34.4 | | | |
| h0 | n32 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 122.4 | 0.15 | | 60 trees |
| h1 | n32 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 84.1 | 101.8 | 179.7 | 60 |
| h1 | n32 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 224.8 | 265.3 | 312.3 | 1200 |
| h1 | n32 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.7 | 9.2 | 1200 |
| h1 | n32 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.2 | 0.2 | 60 |
| h1 | n32 | 1920 x 1080 | picture read-back (no timed frame has one) | 3834.2 | 3996.4 | 4631.4 | 60 |
| h1 | n32 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 191.0 | 222.4 | 238.7 | 60 |
| h1 | n32 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 169.8 | 296.5 | 361.7 | 1200 |
| h1 | n32 | 64 x 64 grid | box tests per ray (count) | 8.27 | 9.50 | 9.82 | |
| h1 | n32 | 64 x 64 grid | triangle tests per ray (count) | 1.19 | 1.42 | 1.51 | |
| h1 | n32 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 108.4 | | | |
| h1 | n32 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 33.7 | | | |
| h1 | n32 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 122.1 | 0.15 | | 60 trees |
| heuristic | n32 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 241.8 | 849.9 | 954.2 | 60 |
| heuristic | n32 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 225.3 | 267.3 | 310.3 | 1200 |
| heuristic | n32 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.6 | 9.1 | 1200 |
| heuristic | n32 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.2 | 0.2 | 60 |
| heuristic | n32 | 1920 x 1080 | picture read-back (no timed frame has one) | 3833.1 | 3970.1 | 5550.4 | 60 |
| heuristic | n32 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 192.4 | 223.6 | 236.3 | 60 |
| heuristic | n32 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 172.2 | 296.5 | 360.1 | 1200 |
| heuristic | n32 | 64 x 64 grid | box tests per ray (count) | 8.46 | 9.63 | 9.92 | |
| heuristic | n32 | 64 x 64 grid | triangle tests per ray (count) | 1.18 | 1.40 | 1.49 | |
| heuristic | n32 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 108.6 | | | |
| heuristic | n32 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 32.9 | | | |
| heuristic | n32 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 123.3 | 0.15 | | 60 trees |
| sah | n32 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 1460.6 | 1460.6 | 1460.6 | 1 |
| sah | n32 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 223.2 | 264.2 | 315.4 | 1200 |
| sah | n32 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.5 | 9.0 | 1200 |
| sah | n32 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.2 | 0.3 | 0.7 | 60 |
| sah | n32 | 1920 x 1080 | picture read-back (no timed frame has one) | 3850.8 | 4151.7 | 5530.1 | 60 |
| sah | n32 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 189.4 | 224.8 | 246.8 | 60 |
| sah | n32 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 148.8 | 297.1 | 438.2 | 1200 |
| sah | n32 | 64 x 64 grid | box tests per ray (count) | 8.25 | 9.31 | 9.61 | |
| sah | n32 | 64 x 64 grid | triangle tests per ray (count) | 1.18 | 1.40 | 1.49 | |
| sah | n32 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 107.7 | | | |
| sah | n32 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 33.8 | | | |
| sah | n32 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 121.4 | 0.22 | | 1 trees |
| sah_b | n32 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 109.9 | 109.9 | 109.9 | 1 |
| sah_b | n32 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 222.2 | 262.2 | 315.4 | 1200 |
| sah_b | n32 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.6 | 9.1 | 1200 |
| sah_b | n32 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.2 | 0.2 | 60 |
| sah_b | n32 | 1920 x 1080 | picture read-back (no timed frame has one) | 3860.2 | 4176.4 | 6100.4 | 60 |
| sah_b | n32 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 189.2 | 219.6 | 248.4 | 60 |
| sah_b | n32 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 151.3 | 295.1 | 428.2 | 1200 |
| sah_b | n32 | 64 x 64 grid | box tests per ray (count) | 8.25 | 9.31 | 9.61 | |
| sah_b | n32 | 64 x 64 grid | triangle tests per ray (count) | 1.18 | 1.40 | 1.49 | |
| sah_b | n32 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 107.2 | | | |
| sah_b | n32 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 33.0 | | | |
| sah_b | n32 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 121.4 | 0.01 | | 1 trees |
| h0 | n64 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 85.7 | 281.2 | 558.9 | 36 |
| h0 | n64 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 349.2 | 399.4 | 447.5 | 720 |
| h0 | n64 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.8 | 9.4 | 720 |
| h0 | n64 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.2 | 0.3 | 36 |
| h0 | n64 | 1920 x 1080 | picture read-back (no timed frame has one) | 3854.7 | 5586.7 | 5634.3 | 36 |
| h0 | n64 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 267.2 | 310.0 | 311.3 | 36 |
| h0 | n64 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 356.0 | 436.5 | 605.5 | 720 |
| h0 | n64 | 64 x 64 grid | box tests per ray (count) | 8.87 | 9.94 | 10.16 | |
| h0 | n64 | 64 x 64 grid | triangle tests per ray (count) | 1.22 | 1.47 | 1.50 | |
| h0 | n64 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 168.4 | | | |
| h0 | n64 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 82.0 | | | |
| h0 | n64 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 128.8 | 0.15 | | 36 trees |
| h1 | n64 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 86.0 | 537.3 | 582.4 | 36 |
| h1 | n64 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 342.0 | 408.6 | 445.4 | 720 |
| h1 | n64 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.7 | 9.4 | 720 |
| h1 | n64 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.2 | 0.2 | 36 |
| h1 | n64 | 1920 x 1080 | picture read-back (no timed frame has one) | 3867.2 | 4580.9 | 5601.2 | 36 |
| h1 | n64 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 268.7 | 308.2 | 311.6 | 36 |
| h1 | n64 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 354.0 | 432.0 | 542.2 | 720 |
| h1 | n64 | 64 x 64 grid | box tests per ray (count) | 8.84 | 9.95 | 10.11 | |
| h1 | n64 | 64 x 64 grid | triangle tests per ray (count) | 1.23 | 1.47 | 1.53 | |
| h1 | n64 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 164.9 | | | |
| h1 | n64 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 73.3 | | | |
| h1 | n64 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 128.5 | 0.15 | | 36 trees |
| heuristic | n64 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 86.0 | 444.9 | 732.9 | 36 |
| heuristic | n64 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 341.0 | 415.7 | 436.0 | 720 |
| heuristic | n64 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.7 | 9.4 | 720 |
| heuristic | n64 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.2 | 0.3 | 36 |
| heuristic | n64 | 1920 x 1080 | picture read-back (no timed frame has one) | 3832.9 | 4026.2 | 4129.0 | 36 |
| heuristic | n64 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 266.0 | 308.7 | 315.6 | 36 |
| heuristic | n64 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 355.4 | 448.7 | 638.5 | 720 |
| heuristic | n64 | 64 x 64 grid | box tests per ray (count) | 8.84 | 10.17 | 10.22 | |
| heuristic | n64 | 64 x 64 grid | triangle tests per ray (count) | 1.21 | 1.42 | 1.49 | |
| heuristic | n64 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 164.4 | | | |
| heuristic | n64 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 74.9 | | | |
| heuristic | n64 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 129.8 | 0.15 | | 36 trees |
| sah | n64 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 1209.0 | 1209.0 | 1209.0 | 1 |
| sah | n64 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 331.8 | 390.2 | 449.5 | 720 |
| sah | n64 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.7 | 9.5 | 720 |
| sah | n64 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.2 | 0.3 | 36 |
| sah | n64 | 1920 x 1080 | picture read-back (no timed frame has one) | 3844.3 | 4239.8 | 5166.6 | 36 |
| sah | n64 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 280.4 | 323.6 | 333.8 | 36 |
| sah | n64 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 353.5 | 439.3 | 544.2 | 720 |
| sah | n64 | 64 x 64 grid | box tests per ray (count) | 8.66 | 9.74 | 9.90 | |
| sah | n64 | 64 x 64 grid | triangle tests per ray (count) | 1.20 | 1.46 | 1.51 | |
| sah | n64 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 160.0 | | | |
| sah | n64 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 51.3 | | | |
| sah | n64 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 127.8 | 0.21 | | 1 trees |
| sah_b | n64 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 133.5 | 133.5 | 133.5 | 1 |
| sah_b | n64 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 330.8 | 390.1 | 450.0 | 720 |
| sah_b | n64 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.8 | 9.4 | 720 |
| sah_b | n64 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.2 | 0.2 | 36 |
| sah_b | n64 | 1920 x 1080 | picture read-back (no timed frame has one) | 3870.2 | 5571.0 | 5736.6 | 36 |
| sah_b | n64 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 258.5 | 298.4 | 309.7 | 36 |
| sah_b | n64 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 352.6 | 427.2 | 482.1 | 720 |
| sah_b | n64 | 64 x 64 grid | box tests per ray (count) | 8.66 | 9.74 | 9.90 | |
| sah_b | n64 | 64 x 64 grid | triangle tests per ray (count) | 1.20 | 1.46 | 1.51 | |
| sah_b | n64 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 159.5 | | | |
| sah_b | n64 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 72.3 | | | |
| sah_b | n64 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 127.8 | 0.01 | | 1 trees |
| h0 | wide4 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 81.8 | 350.3 | 435.0 | 36 |
| h0 | wide4 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 334.8 | 391.3 | 441.3 | 720 |
| h0 | wide4 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.7 | 9.4 | 720 |
| h0 | wide4 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.2 | 0.3 | 36 |
| h0 | wide4 | 1920 x 1080 | picture read-back (no timed frame has one) | 3868.8 | 3937.8 | 3948.2 | 36 |
| h0 | wide4 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 270.5 | 303.6 | 311.2 | 36 |
| h0 | wide4 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 354.8 | 430.8 | 518.2 | 720 |
| h0 | wide4 | 64 x 64 grid | box tests per ray (count) | 10.12 | 11.11 | 11.28 | |
| h0 | wide4 | 64 x 64 grid | triangle tests per ray (count) | 1.20 | 1.44 | 1.49 | |
| h0 | wide4 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 161.5 | | | |
| h0 | wide4 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 64.4 | | | |
| h0 | wide4 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 126.8 | 0.15 | | 36 trees |
| h1 | wide4 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 82.5 | 285.6 | 341.1 | 36 |
| h1 | wide4 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 336.9 | 388.1 | 440.3 | 720 |
| h1 | wide4 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.8 | 9.4 | 720 |
| h1 | wide4 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.2 | 0.3 | 36 |
| h1 | wide4 | 1920 x 1080 | picture read-back (no timed frame has one) | 3831.3 | 4026.1 | 4189.0 | 36 |
| h1 | wide4 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 268.5 | 304.6 | 311.6 | 36 |
| h1 | wide4 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 353.3 | 423.4 | 518.0 | 720 |
| h1 | wide4 | 64 x 64 grid | box tests per ray (count) | 10.08 | 11.13 | 11.27 | |
| h1 | wide4 | 64 x 64 grid | triangle tests per ray (count) | 1.23 | 1.46 | 1.52 | |
| h1 | wide4 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 162.5 | | | |
| h1 | wide4 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 68.4 | | | |
| h1 | wide4 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 127.6 | 0.15 | | 36 trees |
| heuristic | wide4 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 83.7 | 327.0 | 432.5 | 36 |
| heuristic | wide4 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 330.8 | 398.4 | 427.8 | 720 |
| heuristic | wide4 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.8 | 9.1 | 720 |
| heuristic | wide4 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.2 | 0.3 | 36 |
| heuristic | wide4 | 1920 x 1080 | picture read-back (no timed frame has one) | 3859.0 | 4097.7 | 4110.2 | 36 |
| heuristic | wide4 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 267.1 | 308.1 | 313.7 | 36 |
| heuristic | wide4 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 354.9 | 436.2 | 482.4 | 720 |
| heuristic | wide4 | 64 x 64 grid | box tests per ray (count) | 10.11 | 11.31 | 11.41 | |
| heuristic | wide4 | 64 x 64 grid | triangle tests per ray (count) | 1.20 | 1.43 | 1.50 | |
| heuristic | wide4 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 159.5 | | | |
| heuristic | wide4 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 63.7 | | | |
| heuristic | wide4 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 129.3 | 0.15 | | 36 trees |
| sah | wide4 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 1148.9 | 1148.9 | 1148.9 | 1 |
| sah | wide4 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 324.6 | 374.8 | 423.9 | 720 |
| sah | wide4 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.8 | 9.3 | 720 |
| sah | wide4 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.2 | 0.3 | 36 |
| sah | wide4 | 1920 x 1080 | picture read-back (no timed frame has one) | 3847.2 | 4040.4 | 4136.8 | 36 |
| sah | wide4 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 267.1 | 304.5 | 339.3 | 36 |
| sah | wide4 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 347.1 | 432.3 | 622.0 | 720 |
| sah | wide4 | 64 x 64 grid | box tests per ray (count) | 9.88 | 10.95 | 11.03 | |
| sah | wide4 | 64 x 64 grid | triangle tests per ray (count) | 1.19 | 1.44 | 1.50 | |
| sah | wide4 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 156.5 | | | |
| sah | wide4 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 57.5 | | | |
| sah | wide4 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 126.9 | 0.21 | | 1 trees |
| sah_b | wide4 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 129.1 | 129.1 | 129.1 | 1 |
| sah_b | wide4 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 323.6 | 374.8 | 425.8 | 720 |
| sah_b | wide4 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.8 | 9.4 | 720 |
| sah_b | wide4 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.2 | 0.3 | 36 |
| sah_b | wide4 | 1920 x 1080 | picture read-back (no timed frame has one) | 3849.4 | 3969.4 | 4037.2 | 36 |
| sah_b | wide4 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 263.7 | 298.9 | 302.1 | 36 |
| sah_b | wide4 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 352.4 | 429.5 | 542.7 | 720 |
| sah_b | wide4 | 64 x 64 grid | box tests per ray (count) | 9.88 | 10.95 | 11.03 | |
| sah_b | wide4 | 64 x 64 grid | triangle tests per ray (count) | 1.19 | 1.44 | 1.50 | |
| sah_b | wide4 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 156.0 | | | |
| sah_b | wide4 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 59.8 | | | |
| sah_b | wide4 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 126.9 | 0.01 | | 1 trees |

### Cost breakdown: structure/bunny

Microseconds. No timed frame has a read-back, a barrier or a sync inside it; the barrier, read-back and back-to-back rows are separate samples taken after the timed rounds. Test counts come from the counting build (never timed), on the winners' 64 x 64 ray grid.

| arm | layout | size | stage | p50 | p95 | p99 | samples |
|---|---|---|---|---:|---:|---:|---:|
| bvh_index | n32 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 71.7 | 71.7 | 71.7 | 1 |
| bvh_index | n32 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 186.4 | 814.1 | 940.7 | 4320 |
| bvh_index | n32 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.6 | 0.9 | 4320 |
| bvh_index | n32 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.2 | 0.3 | 216 |
| bvh_index | n32 | 1920 x 1080 | picture read-back (no timed frame has one) | 3841.7 | 4037.7 | 5499.4 | 216 |
| bvh_index | n32 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 135.6 | 716.2 | 825.0 | 216 |
| bvh_index | n32 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 163.1 | 787.0 | 938.6 | 4320 |
| bvh_index | n32 | 64 x 64 grid | box tests per ray (count) | 4.43 | 29.22 | 31.78 | |
| bvh_index | n32 | 64 x 64 grid | triangle tests per ray (count) | 1.11 | 10.41 | 11.89 | |
| bvh_index | n32 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 89.9 | | | |
| bvh_index | n32 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 50.8 | | | |
| bvh_index | n32 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 73.8 | 0.12 | | 1 trees |
| sah | n32 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 325.6 | 325.6 | 325.6 | 1 |
| sah | n32 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 192.0 | 841.8 | 955.2 | 4320 |
| sah | n32 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.6 | 0.8 | 4320 |
| sah | n32 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.2 | 0.4 | 0.4 | 216 |
| sah | n32 | 1920 x 1080 | picture read-back (no timed frame has one) | 3861.8 | 4157.6 | 5511.5 | 216 |
| sah | n32 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 137.5 | 811.1 | 914.1 | 216 |
| sah | n32 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 151.1 | 623.0 | 907.1 | 4320 |
| sah | n32 | 64 x 64 grid | box tests per ray (count) | 4.43 | 29.49 | 31.57 | |
| sah | n32 | 64 x 64 grid | triangle tests per ray (count) | 1.14 | 10.91 | 11.88 | |
| sah | n32 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 92.6 | | | |
| sah | n32 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 54.5 | | | |
| sah | n32 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 74.2 | 0.14 | | 1 trees |
| sah_b | n32 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 72.3 | 72.3 | 72.3 | 1 |
| sah_b | n32 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 188.4 | 839.7 | 957.9 | 4320 |
| sah_b | n32 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.6 | 0.8 | 4320 |
| sah_b | n32 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.2 | 0.3 | 216 |
| sah_b | n32 | 1920 x 1080 | picture read-back (no timed frame has one) | 3850.5 | 4319.4 | 5586.0 | 216 |
| sah_b | n32 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 138.0 | 779.6 | 904.7 | 216 |
| sah_b | n32 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 153.6 | 550.8 | 893.7 | 4320 |
| sah_b | n32 | 64 x 64 grid | box tests per ray (count) | 4.43 | 29.49 | 31.57 | |
| sah_b | n32 | 64 x 64 grid | triangle tests per ray (count) | 1.14 | 10.91 | 11.88 | |
| sah_b | n32 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 90.9 | | | |
| sah_b | n32 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 50.4 | | | |
| sah_b | n32 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 74.2 | 0.03 | | 1 trees |
| tinybvh | n32 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 96.2 | 96.2 | 96.2 | 1 |
| tinybvh | n32 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 181.8 | 834.6 | 957.4 | 4320 |
| tinybvh | n32 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.6 | 0.8 | 4320 |
| tinybvh | n32 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.2 | 0.4 | 216 |
| tinybvh | n32 | 1920 x 1080 | picture read-back (no timed frame has one) | 3841.6 | 4089.2 | 5596.5 | 216 |
| tinybvh | n32 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 132.5 | 732.9 | 840.9 | 216 |
| tinybvh | n32 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 165.1 | 776.5 | 927.9 | 4320 |
| tinybvh | n32 | 64 x 64 grid | box tests per ray (count) | 5.13 | 35.63 | 38.67 | |
| tinybvh | n32 | 64 x 64 grid | triangle tests per ray (count) | 0.39 | 3.59 | 4.02 | |
| tinybvh | n32 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 87.7 | | | |
| tinybvh | n32 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 49.2 | | | |
| tinybvh | n32 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 193.7 | 0.19 | | 1 trees |
| bvh_index | n64 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 85.9 | 85.9 | 85.9 | 1 |
| bvh_index | n64 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 247.3 | 1119.4 | 1412.1 | 720 |
| bvh_index | n64 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.8 | 8.4 | 720 |
| bvh_index | n64 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.2 | 0.2 | 36 |
| bvh_index | n64 | 1920 x 1080 | picture read-back (no timed frame has one) | 3847.5 | 4420.9 | 5558.1 | 36 |
| bvh_index | n64 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 185.6 | 899.3 | 961.5 | 36 |
| bvh_index | n64 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 293.9 | 1108.0 | 1345.5 | 720 |
| bvh_index | n64 | 64 x 64 grid | box tests per ray (count) | 5.02 | 30.47 | 31.68 | |
| bvh_index | n64 | 64 x 64 grid | triangle tests per ray (count) | 1.10 | 11.82 | 12.37 | |
| bvh_index | n64 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 119.3 | | | |
| bvh_index | n64 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 61.7 | | | |
| bvh_index | n64 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 77.1 | 0.16 | | 1 trees |
| sah | n64 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 73.1 | 73.1 | 73.1 | 1 |
| sah | n64 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 270.8 | 1130.7 | 1432.0 | 720 |
| sah | n64 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.7 | 9.1 | 720 |
| sah | n64 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.2 | 0.2 | 36 |
| sah | n64 | 1920 x 1080 | picture read-back (no timed frame has one) | 3835.9 | 4080.4 | 5910.5 | 36 |
| sah | n64 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 187.3 | 975.4 | 1040.5 | 36 |
| sah | n64 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 285.6 | 1081.3 | 1334.0 | 720 |
| sah | n64 | 64 x 64 grid | box tests per ray (count) | 5.04 | 31.04 | 31.64 | |
| sah | n64 | 64 x 64 grid | triangle tests per ray (count) | 1.13 | 11.98 | 12.42 | |
| sah | n64 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 130.6 | | | |
| sah | n64 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 83.6 | | | |
| sah | n64 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 77.6 | 0.13 | | 1 trees |
| sah_b | n64 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 72.3 | 72.3 | 72.3 | 1 |
| sah_b | n64 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 272.9 | 1132.7 | 1426.4 | 720 |
| sah_b | n64 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.7 | 8.1 | 720 |
| sah_b | n64 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.2 | 0.2 | 36 |
| sah_b | n64 | 1920 x 1080 | picture read-back (no timed frame has one) | 3835.8 | 4018.6 | 5025.3 | 36 |
| sah_b | n64 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 181.8 | 919.2 | 973.1 | 36 |
| sah_b | n64 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 285.1 | 1085.9 | 1341.3 | 720 |
| sah_b | n64 | 64 x 64 grid | box tests per ray (count) | 5.04 | 31.04 | 31.64 | |
| sah_b | n64 | 64 x 64 grid | triangle tests per ray (count) | 1.13 | 11.98 | 12.42 | |
| sah_b | n64 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 131.6 | | | |
| sah_b | n64 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 91.1 | | | |
| sah_b | n64 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 77.6 | 0.03 | | 1 trees |
| tinybvh | n64 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 107.0 | 107.0 | 107.0 | 1 |
| tinybvh | n64 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 279.6 | 1192.0 | 1511.2 | 720 |
| tinybvh | n64 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.7 | 8.6 | 720 |
| tinybvh | n64 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.3 | 0.4 | 36 |
| tinybvh | n64 | 1920 x 1080 | picture read-back (no timed frame has one) | 3853.2 | 4103.5 | 4249.7 | 36 |
| tinybvh | n64 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 201.3 | 947.2 | 1050.4 | 36 |
| tinybvh | n64 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 284.0 | 1085.2 | 1257.5 | 720 |
| tinybvh | n64 | 64 x 64 grid | box tests per ray (count) | 5.73 | 37.73 | 38.75 | |
| tinybvh | n64 | 64 x 64 grid | triangle tests per ray (count) | 0.38 | 4.01 | 4.12 | |
| tinybvh | n64 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 134.8 | | | |
| tinybvh | n64 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 78.3 | | | |
| tinybvh | n64 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 204.6 | 0.24 | | 1 trees |
| bvh_index | wide4 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 68.1 | 68.1 | 68.1 | 1 |
| bvh_index | wide4 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 248.8 | 1023.1 | 1291.3 | 720 |
| bvh_index | wide4 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.8 | 8.2 | 720 |
| bvh_index | wide4 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.2 | 0.3 | 36 |
| bvh_index | wide4 | 1920 x 1080 | picture read-back (no timed frame has one) | 3836.8 | 4067.7 | 4122.7 | 36 |
| bvh_index | wide4 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 194.9 | 824.3 | 862.3 | 36 |
| bvh_index | wide4 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 288.9 | 1103.1 | 1353.1 | 720 |
| bvh_index | wide4 | 64 x 64 grid | box tests per ray (count) | 6.64 | 29.16 | 30.38 | |
| bvh_index | wide4 | 64 x 64 grid | triangle tests per ray (count) | 1.09 | 11.73 | 12.25 | |
| bvh_index | wide4 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 120.0 | | | |
| bvh_index | wide4 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 54.0 | | | |
| bvh_index | wide4 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 75.8 | 0.16 | | 1 trees |
| sah | wide4 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 1029.0 | 1029.0 | 1029.0 | 1 |
| sah | wide4 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 255.0 | 1041.4 | 1305.6 | 720 |
| sah | wide4 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.8 | 9.1 | 720 |
| sah | wide4 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.2 | 0.2 | 36 |
| sah | wide4 | 1920 x 1080 | picture read-back (no timed frame has one) | 3852.7 | 4539.1 | 5833.6 | 36 |
| sah | wide4 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 200.7 | 863.9 | 895.3 | 36 |
| sah | wide4 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 289.0 | 1097.5 | 1324.1 | 720 |
| sah | wide4 | 64 x 64 grid | box tests per ray (count) | 6.64 | 30.09 | 30.50 | |
| sah | wide4 | 64 x 64 grid | triangle tests per ray (count) | 1.12 | 11.72 | 12.34 | |
| sah | wide4 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 123.0 | | | |
| sah | wide4 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 54.3 | | | |
| sah | wide4 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 75.8 | 0.13 | | 1 trees |
| sah_b | wide4 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 76.2 | 76.2 | 76.2 | 1 |
| sah_b | wide4 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 256.0 | 1036.3 | 1306.4 | 720 |
| sah_b | wide4 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.7 | 8.4 | 720 |
| sah_b | wide4 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.2 | 0.2 | 36 |
| sah_b | wide4 | 1920 x 1080 | picture read-back (no timed frame has one) | 3861.3 | 4452.4 | 5616.1 | 36 |
| sah_b | wide4 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 202.8 | 852.7 | 884.2 | 36 |
| sah_b | wide4 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 287.8 | 1073.8 | 1271.2 | 720 |
| sah_b | wide4 | 64 x 64 grid | box tests per ray (count) | 6.64 | 30.09 | 30.50 | |
| sah_b | wide4 | 64 x 64 grid | triangle tests per ray (count) | 1.12 | 11.72 | 12.34 | |
| sah_b | wide4 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 123.5 | | | |
| sah_b | wide4 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 53.2 | | | |
| sah_b | wide4 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 75.8 | 0.03 | | 1 trees |
| tinybvh | wide4 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 98.0 | 98.0 | 98.0 | 1 |
| tinybvh | wide4 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 270.8 | 1089.5 | 1376.9 | 720 |
| tinybvh | wide4 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.7 | 9.2 | 720 |
| tinybvh | wide4 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.3 | 0.4 | 36 |
| tinybvh | wide4 | 1920 x 1080 | picture read-back (no timed frame has one) | 3858.4 | 4057.1 | 5040.3 | 36 |
| tinybvh | wide4 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 206.1 | 856.2 | 924.2 | 36 |
| tinybvh | wide4 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 291.1 | 1119.5 | 1305.1 | 720 |
| tinybvh | wide4 | 64 x 64 grid | box tests per ray (count) | 7.37 | 36.45 | 37.69 | |
| tinybvh | wide4 | 64 x 64 grid | triangle tests per ray (count) | 0.38 | 3.92 | 4.09 | |
| tinybvh | wide4 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 130.6 | | | |
| tinybvh | wide4 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 64.8 | | | |
| tinybvh | wide4 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 199.1 | 0.24 | | 1 trees |

Cost breakdowns of the other meshes are in the score stage's scores.json (every unit, every arm).

## Reported layouts (n64, wide4): never part of a verdict

| unit | arm | layout | median frame, us | against n32 | against the default SAH tree in the same layout |
|---|---|---|---:|---:|---:|
| root/high_depth_complexity | pick | n32 | 90.6 | 1.0000 | 0.9699 |
| root/high_depth_complexity | plain | n32 | 101.6 | 1.0000 | 1.0219 |
| root/high_depth_complexity | sah | n32 | 99.8 | 1.0000 | 1.0000 |
| root/high_depth_complexity | sah_b | n32 | 96.3 | 1.0000 | 0.9970 |
| root/high_depth_complexity | pick | n64 | 124.9 | 1.2464 | 0.9825 |
| root/high_depth_complexity | plain | n64 | 135.2 | 1.2332 | 1.0242 |
| root/high_depth_complexity | sah | n64 | 129.8 | 1.2304 | 1.0000 |
| root/high_depth_complexity | sah_b | n64 | 129.8 | 1.2379 | 1.0032 |
| root/high_depth_complexity | pick | wide4 | 150.0 | 1.3960 | 1.0509 |
| root/high_depth_complexity | plain | wide4 | 156.7 | 1.2711 | 1.0083 |
| root/high_depth_complexity | sah | wide4 | 156.4 | 1.2883 | 1.0000 |
| root/high_depth_complexity | sah_b | wide4 | 156.4 | 1.3006 | 1.0065 |
| root/curved_torus | pick | n32 | 121.3 | 1.0000 | 0.9588 |
| root/curved_torus | plain | n32 | 121.3 | 1.0000 | 0.9605 |
| root/curved_torus | sah | n32 | 127.0 | 1.0000 | 1.0000 |
| root/curved_torus | sah_b | n32 | 126.7 | 1.0000 | 0.9996 |
| root/curved_torus | pick | n64 | 161.8 | 1.2690 | 0.9431 |
| root/curved_torus | plain | n64 | 161.8 | 1.2678 | 0.9439 |
| root/curved_torus | sah | n64 | 167.7 | 1.2901 | 1.0000 |
| root/curved_torus | sah_b | n64 | 167.4 | 1.2913 | 1.0005 |
| root/curved_torus | pick | wide4 | 183.3 | 1.2567 | 0.9544 |
| root/curved_torus | plain | wide4 | 181.8 | 1.2552 | 0.9549 |
| root/curved_torus | sah | wide4 | 186.1 | 1.2625 | 1.0000 |
| root/curved_torus | sah_b | wide4 | 184.3 | 1.2642 | 1.0009 |
| root/suzane_lvl_1 | pick | n32 | 166.7 | 1.0000 | 0.9432 |
| root/suzane_lvl_1 | plain | n32 | 161.3 | 1.0000 | 0.9608 |
| root/suzane_lvl_1 | sah | n32 | 165.4 | 1.0000 | 1.0000 |
| root/suzane_lvl_1 | sah_b | n32 | 164.9 | 1.0000 | 0.9991 |
| root/suzane_lvl_1 | pick | n64 | 233.0 | 1.3282 | 0.9393 |
| root/suzane_lvl_1 | plain | n64 | 231.9 | 1.3183 | 0.9497 |
| root/suzane_lvl_1 | sah | n64 | 245.5 | 1.3336 | 1.0000 |
| root/suzane_lvl_1 | sah_b | n64 | 244.0 | 1.3345 | 0.9998 |
| root/suzane_lvl_1 | pick | wide4 | 230.9 | 1.2703 | 0.9626 |
| root/suzane_lvl_1 | plain | wide4 | 233.2 | 1.2489 | 0.9640 |
| root/suzane_lvl_1 | sah | wide4 | 252.2 | 1.2447 | 1.0000 |
| root/suzane_lvl_1 | sah_b | wide4 | 252.2 | 1.2464 | 1.0005 |
| root/lowpoly_9750bf6006a340988972e718f2c262f7 | pick | n32 | 89.3 | 1.0000 | 0.9512 |
| root/lowpoly_9750bf6006a340988972e718f2c262f7 | plain | n32 | 91.4 | 1.0000 | 0.9749 |
| root/lowpoly_9750bf6006a340988972e718f2c262f7 | sah | n32 | 94.2 | 1.0000 | 1.0000 |
| root/lowpoly_9750bf6006a340988972e718f2c262f7 | sah_b | n32 | 94.2 | 1.0000 | 1.0002 |
| root/lowpoly_9750bf6006a340988972e718f2c262f7 | pick | n64 | 127.2 | 1.2958 | 0.9389 |
| root/lowpoly_9750bf6006a340988972e718f2c262f7 | plain | n64 | 127.5 | 1.3053 | 0.9693 |
| root/lowpoly_9750bf6006a340988972e718f2c262f7 | sah | n64 | 132.4 | 1.3127 | 1.0000 |
| root/lowpoly_9750bf6006a340988972e718f2c262f7 | sah_b | n64 | 131.8 | 1.3131 | 1.0005 |
| root/lowpoly_9750bf6006a340988972e718f2c262f7 | pick | wide4 | 139.8 | 1.3729 | 0.9441 |
| root/lowpoly_9750bf6006a340988972e718f2c262f7 | plain | wide4 | 148.0 | 1.3821 | 0.9740 |
| root/lowpoly_9750bf6006a340988972e718f2c262f7 | sah | wide4 | 149.0 | 1.3833 | 1.0000 |
| root/lowpoly_9750bf6006a340988972e718f2c262f7 | sah_b | wide4 | 149.5 | 1.3829 | 0.9999 |
| root/lowpoly_08f98aacb6dd4fe2944db7d93624d12b | pick | n32 | 112.6 | 1.0000 | 0.9727 |
| root/lowpoly_08f98aacb6dd4fe2944db7d93624d12b | plain | n32 | 113.2 | 1.0000 | 0.9790 |
| root/lowpoly_08f98aacb6dd4fe2944db7d93624d12b | sah | n32 | 113.7 | 1.0000 | 1.0000 |
| root/lowpoly_08f98aacb6dd4fe2944db7d93624d12b | sah_b | n32 | 113.4 | 1.0000 | 0.9992 |
| root/lowpoly_08f98aacb6dd4fe2944db7d93624d12b | pick | n64 | 157.4 | 1.2905 | 0.9514 |
| root/lowpoly_08f98aacb6dd4fe2944db7d93624d12b | plain | n64 | 154.1 | 1.2822 | 0.9514 |
| root/lowpoly_08f98aacb6dd4fe2944db7d93624d12b | sah | n64 | 160.5 | 1.3194 | 1.0000 |
| root/lowpoly_08f98aacb6dd4fe2944db7d93624d12b | sah_b | n64 | 160.5 | 1.3199 | 0.9996 |
| root/lowpoly_08f98aacb6dd4fe2944db7d93624d12b | pick | wide4 | 170.0 | 1.3232 | 0.9698 |
| root/lowpoly_08f98aacb6dd4fe2944db7d93624d12b | plain | wide4 | 166.4 | 1.3107 | 0.9669 |
| root/lowpoly_08f98aacb6dd4fe2944db7d93624d12b | sah | wide4 | 171.5 | 1.3271 | 1.0000 |
| root/lowpoly_08f98aacb6dd4fe2944db7d93624d12b | sah_b | wide4 | 172.0 | 1.3285 | 1.0003 |
| root/thin_de99909c8ede482dbd0e081936c97247 | pick | n32 | 116.5 | 1.0000 | 0.8905 |
| root/thin_de99909c8ede482dbd0e081936c97247 | plain | n32 | 131.6 | 1.0000 | 0.9681 |
| root/thin_de99909c8ede482dbd0e081936c97247 | sah | n32 | 132.9 | 1.0000 | 1.0000 |
| root/thin_de99909c8ede482dbd0e081936c97247 | sah_b | n32 | 132.1 | 1.0000 | 0.9992 |
| root/thin_de99909c8ede482dbd0e081936c97247 | pick | n64 | 164.9 | 1.3340 | 0.9119 |
| root/thin_de99909c8ede482dbd0e081936c97247 | plain | n64 | 168.4 | 1.2623 | 0.9381 |
| root/thin_de99909c8ede482dbd0e081936c97247 | sah | n64 | 181.2 | 1.3027 | 1.0000 |
| root/thin_de99909c8ede482dbd0e081936c97247 | sah_b | n64 | 181.5 | 1.3061 | 1.0019 |
| root/thin_de99909c8ede482dbd0e081936c97247 | pick | wide4 | 179.2 | 1.3287 | 0.9365 |
| root/thin_de99909c8ede482dbd0e081936c97247 | plain | wide4 | 176.9 | 1.2456 | 0.9544 |
| root/thin_de99909c8ede482dbd0e081936c97247 | sah | wide4 | 188.2 | 1.2635 | 1.0000 |
| root/thin_de99909c8ede482dbd0e081936c97247 | sah_b | wide4 | 187.1 | 1.2633 | 0.9991 |
| root/lowpoly_c789ae2785584256873929f3fd2621a2 | pick | n32 | 153.6 | 1.0000 | 0.9681 |
| root/lowpoly_c789ae2785584256873929f3fd2621a2 | plain | n32 | 151.6 | 1.0000 | 0.9805 |
| root/lowpoly_c789ae2785584256873929f3fd2621a2 | sah | n32 | 154.9 | 1.0000 | 1.0000 |
| root/lowpoly_c789ae2785584256873929f3fd2621a2 | sah_b | n32 | 154.9 | 1.0000 | 0.9999 |
| root/lowpoly_c789ae2785584256873929f3fd2621a2 | pick | n64 | 239.1 | 1.3864 | 0.9715 |
| root/lowpoly_c789ae2785584256873929f3fd2621a2 | plain | n64 | 241.7 | 1.3840 | 0.9822 |
| root/lowpoly_c789ae2785584256873929f3fd2621a2 | sah | n64 | 242.4 | 1.3817 | 1.0000 |
| root/lowpoly_c789ae2785584256873929f3fd2621a2 | sah_b | n64 | 243.2 | 1.3833 | 1.0010 |
| root/lowpoly_c789ae2785584256873929f3fd2621a2 | pick | wide4 | 231.9 | 1.3274 | 0.9805 |
| root/lowpoly_c789ae2785584256873929f3fd2621a2 | plain | wide4 | 238.8 | 1.3207 | 0.9880 |
| root/lowpoly_c789ae2785584256873929f3fd2621a2 | sah | wide4 | 239.9 | 1.3107 | 1.0000 |
| root/lowpoly_c789ae2785584256873929f3fd2621a2 | sah_b | wide4 | 240.4 | 1.3116 | 1.0005 |
| root/clutter_1060361948a049489e30ecfd98d0fcb0 | pick | n32 | 133.4 | 1.0000 | 0.9204 |
| root/clutter_1060361948a049489e30ecfd98d0fcb0 | plain | n32 | 138.0 | 1.0000 | 0.9921 |
| root/clutter_1060361948a049489e30ecfd98d0fcb0 | sah | n32 | 136.2 | 1.0000 | 1.0000 |
| root/clutter_1060361948a049489e30ecfd98d0fcb0 | sah_b | n32 | 136.2 | 1.0000 | 0.9997 |
| root/clutter_1060361948a049489e30ecfd98d0fcb0 | pick | n64 | 198.9 | 1.3391 | 0.9111 |
| root/clutter_1060361948a049489e30ecfd98d0fcb0 | plain | n64 | 209.2 | 1.3735 | 1.0072 |
| root/clutter_1060361948a049489e30ecfd98d0fcb0 | sah | n64 | 205.1 | 1.3528 | 1.0000 |
| root/clutter_1060361948a049489e30ecfd98d0fcb0 | sah_b | n64 | 205.6 | 1.3529 | 0.9998 |
| root/clutter_1060361948a049489e30ecfd98d0fcb0 | pick | wide4 | 208.9 | 1.3724 | 0.9381 |
| root/clutter_1060361948a049489e30ecfd98d0fcb0 | plain | wide4 | 216.8 | 1.3567 | 0.9995 |
| root/clutter_1060361948a049489e30ecfd98d0fcb0 | sah | wide4 | 213.5 | 1.3466 | 1.0000 |
| root/clutter_1060361948a049489e30ecfd98d0fcb0 | sah_b | wide4 | 212.7 | 1.3456 | 0.9990 |
| root/uneven_detail_scene | pick | n32 | 154.1 | 1.0000 | 0.9669 |
| root/uneven_detail_scene | plain | n32 | 153.9 | 1.0000 | 0.9673 |
| root/uneven_detail_scene | sah | n32 | 162.6 | 1.0000 | 1.0000 |
| root/uneven_detail_scene | sah_b | n32 | 163.1 | 1.0000 | 0.9995 |
| root/uneven_detail_scene | pick | n64 | 210.2 | 1.2040 | 0.9800 |
| root/uneven_detail_scene | plain | n64 | 210.9 | 1.2047 | 0.9809 |
| root/uneven_detail_scene | sah | n64 | 213.8 | 1.1881 | 1.0000 |
| root/uneven_detail_scene | sah_b | n64 | 215.3 | 1.1894 | 1.0006 |
| root/uneven_detail_scene | pick | wide4 | 209.4 | 1.1495 | 0.9888 |
| root/uneven_detail_scene | plain | wide4 | 208.9 | 1.1499 | 0.9896 |
| root/uneven_detail_scene | sah | wide4 | 217.6 | 1.1241 | 1.0000 |
| root/uneven_detail_scene | sah_b | wide4 | 216.3 | 1.1229 | 0.9984 |
| root/thin_718f759b61924936997ef0dc0ba0d7a2 | pick | n32 | 220.9 | 1.0000 | 0.9597 |
| root/thin_718f759b61924936997ef0dc0ba0d7a2 | plain | n32 | 213.2 | 1.0000 | 0.9551 |
| root/thin_718f759b61924936997ef0dc0ba0d7a2 | sah | n32 | 222.7 | 1.0000 | 1.0000 |
| root/thin_718f759b61924936997ef0dc0ba0d7a2 | sah_b | n32 | 223.2 | 1.0000 | 0.9995 |
| root/thin_718f759b61924936997ef0dc0ba0d7a2 | pick | n64 | 341.5 | 1.4272 | 0.9675 |
| root/thin_718f759b61924936997ef0dc0ba0d7a2 | plain | n64 | 335.1 | 1.4008 | 0.9450 |
| root/thin_718f759b61924936997ef0dc0ba0d7a2 | sah | n64 | 332.0 | 1.4157 | 1.0000 |
| root/thin_718f759b61924936997ef0dc0ba0d7a2 | sah_b | n64 | 332.3 | 1.4162 | 0.9998 |
| root/thin_718f759b61924936997ef0dc0ba0d7a2 | pick | wide4 | 321.8 | 1.3383 | 0.9742 |
| root/thin_718f759b61924936997ef0dc0ba0d7a2 | plain | wide4 | 316.4 | 1.3205 | 0.9565 |
| root/thin_718f759b61924936997ef0dc0ba0d7a2 | sah | wide4 | 324.4 | 1.3185 | 1.0000 |
| root/thin_718f759b61924936997ef0dc0ba0d7a2 | sah_b | wide4 | 325.1 | 1.3188 | 0.9997 |
| root/architecture_d541383370f147bfbbd4930152b15c14 | pick | n32 | 329.0 | 1.0000 | 0.7272 |
| root/architecture_d541383370f147bfbbd4930152b15c14 | plain | n32 | 328.7 | 1.0000 | 0.7305 |
| root/architecture_d541383370f147bfbbd4930152b15c14 | sah | n32 | 471.0 | 1.0000 | 1.0000 |
| root/architecture_d541383370f147bfbbd4930152b15c14 | sah_b | n32 | 469.8 | 1.0000 | 0.9976 |
| root/architecture_d541383370f147bfbbd4930152b15c14 | pick | n64 | 692.7 | 2.0354 | 0.8058 |
| root/architecture_d541383370f147bfbbd4930152b15c14 | plain | n64 | 692.7 | 2.0337 | 0.8088 |
| root/architecture_d541383370f147bfbbd4930152b15c14 | sah | n64 | 852.7 | 1.8370 | 1.0000 |
| root/architecture_d541383370f147bfbbd4930152b15c14 | sah_b | n64 | 859.1 | 1.8436 | 1.0013 |
| root/architecture_d541383370f147bfbbd4930152b15c14 | pick | wide4 | 626.7 | 1.7864 | 0.8123 |
| root/architecture_d541383370f147bfbbd4930152b15c14 | plain | wide4 | 629.0 | 1.7874 | 0.8165 |
| root/architecture_d541383370f147bfbbd4930152b15c14 | sah | wide4 | 768.0 | 1.5992 | 1.0000 |
| root/architecture_d541383370f147bfbbd4930152b15c14 | sah_b | wide4 | 770.0 | 1.6025 | 0.9997 |
| root/interior_64566aa3646e4b5e87ec45e7e2775def | pick | n32 | 199.2 | 1.0000 | 0.9618 |
| root/interior_64566aa3646e4b5e87ec45e7e2775def | plain | n32 | 198.1 | 1.0000 | 0.9618 |
| root/interior_64566aa3646e4b5e87ec45e7e2775def | sah | n32 | 188.9 | 1.0000 | 1.0000 |
| root/interior_64566aa3646e4b5e87ec45e7e2775def | sah_b | n32 | 188.9 | 1.0000 | 0.9981 |
| root/interior_64566aa3646e4b5e87ec45e7e2775def | pick | n64 | 312.6 | 1.7373 | 0.9612 |
| root/interior_64566aa3646e4b5e87ec45e7e2775def | plain | n64 | 310.8 | 1.7029 | 0.9421 |
| root/interior_64566aa3646e4b5e87ec45e7e2775def | sah | n64 | 310.8 | 1.7383 | 1.0000 |
| root/interior_64566aa3646e4b5e87ec45e7e2775def | sah_b | n64 | 313.1 | 1.7428 | 1.0006 |
| root/interior_64566aa3646e4b5e87ec45e7e2775def | pick | wide4 | 291.1 | 1.5350 | 0.8964 |
| root/interior_64566aa3646e4b5e87ec45e7e2775def | plain | wide4 | 287.0 | 1.4522 | 0.8481 |
| root/interior_64566aa3646e4b5e87ec45e7e2775def | sah | wide4 | 369.2 | 1.6469 | 1.0000 |
| root/interior_64566aa3646e4b5e87ec45e7e2775def | sah_b | wide4 | 369.2 | 1.6490 | 0.9994 |
| root/organic_ce566539ee7c4e2dabe5767154a1cbfc | pick | n32 | 183.8 | 1.0000 | 0.9452 |
| root/organic_ce566539ee7c4e2dabe5767154a1cbfc | plain | n32 | 185.6 | 1.0000 | 0.9487 |
| root/organic_ce566539ee7c4e2dabe5767154a1cbfc | sah | n32 | 193.0 | 1.0000 | 1.0000 |
| root/organic_ce566539ee7c4e2dabe5767154a1cbfc | sah_b | n32 | 193.5 | 1.0000 | 0.9992 |
| root/organic_ce566539ee7c4e2dabe5767154a1cbfc | pick | n64 | 304.9 | 1.7528 | 0.9267 |
| root/organic_ce566539ee7c4e2dabe5767154a1cbfc | plain | n64 | 308.5 | 1.7507 | 0.9290 |
| root/organic_ce566539ee7c4e2dabe5767154a1cbfc | sah | n64 | 327.4 | 1.7878 | 1.0000 |
| root/organic_ce566539ee7c4e2dabe5767154a1cbfc | sah_b | n64 | 327.4 | 1.7895 | 1.0002 |
| root/organic_ce566539ee7c4e2dabe5767154a1cbfc | pick | wide4 | 309.0 | 1.6892 | 0.9367 |
| root/organic_ce566539ee7c4e2dabe5767154a1cbfc | plain | wide4 | 311.8 | 1.6834 | 0.9370 |
| root/organic_ce566539ee7c4e2dabe5767154a1cbfc | sah | wide4 | 324.6 | 1.7044 | 1.0000 |
| root/organic_ce566539ee7c4e2dabe5767154a1cbfc | sah_b | wide4 | 324.4 | 1.7045 | 0.9993 |
| root/interior_e6113364a9ce4495876a15af3e021606 | pick | n32 | 201.5 | 1.0000 | 0.9521 |
| root/interior_e6113364a9ce4495876a15af3e021606 | plain | n32 | 210.4 | 1.0000 | 0.9761 |
| root/interior_e6113364a9ce4495876a15af3e021606 | sah | n32 | 213.2 | 1.0000 | 1.0000 |
| root/interior_e6113364a9ce4495876a15af3e021606 | sah_b | n32 | 214.0 | 1.0000 | 0.9933 |
| root/interior_e6113364a9ce4495876a15af3e021606 | pick | n64 | 381.2 | 1.8437 | 0.9505 |
| root/interior_e6113364a9ce4495876a15af3e021606 | plain | n64 | 387.8 | 1.8211 | 0.9625 |
| root/interior_e6113364a9ce4495876a15af3e021606 | sah | n64 | 394.8 | 1.8469 | 1.0000 |
| root/interior_e6113364a9ce4495876a15af3e021606 | sah_b | n64 | 395.8 | 1.8472 | 0.9934 |
| root/interior_e6113364a9ce4495876a15af3e021606 | pick | wide4 | 379.4 | 1.7203 | 0.9597 |
| root/interior_e6113364a9ce4495876a15af3e021606 | plain | wide4 | 377.3 | 1.7041 | 0.9746 |
| root/interior_e6113364a9ce4495876a15af3e021606 | sah | wide4 | 390.1 | 1.7068 | 1.0000 |
| root/interior_e6113364a9ce4495876a15af3e021606 | sah_b | wide4 | 389.4 | 1.7176 | 0.9996 |
| root/clutter_cbc1a5745e7b4c2a959eae202d4e08a3 | pick | n32 | 215.6 | 1.0000 | 0.9542 |
| root/clutter_cbc1a5745e7b4c2a959eae202d4e08a3 | plain | n32 | 214.5 | 1.0000 | 0.9535 |
| root/clutter_cbc1a5745e7b4c2a959eae202d4e08a3 | sah | n32 | 222.2 | 1.0000 | 1.0000 |
| root/clutter_cbc1a5745e7b4c2a959eae202d4e08a3 | sah_b | n32 | 221.4 | 1.0000 | 0.9999 |
| root/clutter_cbc1a5745e7b4c2a959eae202d4e08a3 | pick | n64 | 328.4 | 1.3919 | 0.9391 |
| root/clutter_cbc1a5745e7b4c2a959eae202d4e08a3 | plain | n64 | 329.5 | 1.4010 | 0.9446 |
| root/clutter_cbc1a5745e7b4c2a959eae202d4e08a3 | sah | n64 | 327.4 | 1.4142 | 1.0000 |
| root/clutter_cbc1a5745e7b4c2a959eae202d4e08a3 | sah_b | n64 | 329.0 | 1.4147 | 1.0002 |
| root/clutter_cbc1a5745e7b4c2a959eae202d4e08a3 | pick | wide4 | 316.2 | 1.2858 | 0.9362 |
| root/clutter_cbc1a5745e7b4c2a959eae202d4e08a3 | plain | wide4 | 312.6 | 1.2962 | 0.9431 |
| root/clutter_cbc1a5745e7b4c2a959eae202d4e08a3 | sah | wide4 | 316.7 | 1.3105 | 1.0000 |
| root/clutter_cbc1a5745e7b4c2a959eae202d4e08a3 | sah_b | wide4 | 317.2 | 1.3114 | 1.0006 |
| root/clutter_ddc4513b011945ca996952bd1ff3204a | pick | n32 | 414.2 | 1.0000 | 0.6573 |
| root/clutter_ddc4513b011945ca996952bd1ff3204a | plain | n32 | 413.4 | 1.0000 | 0.6784 |
| root/clutter_ddc4513b011945ca996952bd1ff3204a | sah | n32 | 658.4 | 1.0000 | 1.0000 |
| root/clutter_ddc4513b011945ca996952bd1ff3204a | sah_b | n32 | 658.4 | 1.0000 | 0.9974 |
| root/clutter_ddc4513b011945ca996952bd1ff3204a | pick | n64 | 934.1 | 2.2861 | 0.7765 |
| root/clutter_ddc4513b011945ca996952bd1ff3204a | plain | n64 | 1005.8 | 2.2853 | 0.8012 |
| root/clutter_ddc4513b011945ca996952bd1ff3204a | sah | n64 | 1218.8 | 1.9351 | 1.0000 |
| root/clutter_ddc4513b011945ca996952bd1ff3204a | sah_b | n64 | 1218.0 | 1.9405 | 1.0002 |
| root/clutter_ddc4513b011945ca996952bd1ff3204a | pick | wide4 | 796.9 | 1.9119 | 0.7871 |
| root/clutter_ddc4513b011945ca996952bd1ff3204a | plain | wide4 | 828.9 | 1.8776 | 0.7979 |
| root/clutter_ddc4513b011945ca996952bd1ff3204a | sah | wide4 | 1037.3 | 1.5965 | 1.0000 |
| root/clutter_ddc4513b011945ca996952bd1ff3204a | sah_b | wide4 | 1041.4 | 1.6003 | 0.9998 |
| root/organic_fa01dd548d3e4164bce483005d5c1f49 | pick | n32 | 253.4 | 1.0000 | 0.9303 |
| root/organic_fa01dd548d3e4164bce483005d5c1f49 | plain | n32 | 258.0 | 1.0000 | 0.9354 |
| root/organic_fa01dd548d3e4164bce483005d5c1f49 | sah | n32 | 285.2 | 1.0000 | 1.0000 |
| root/organic_fa01dd548d3e4164bce483005d5c1f49 | sah_b | n32 | 285.2 | 1.0000 | 0.9992 |
| root/organic_fa01dd548d3e4164bce483005d5c1f49 | pick | n64 | 434.2 | 1.8170 | 0.9227 |
| root/organic_fa01dd548d3e4164bce483005d5c1f49 | plain | n64 | 440.8 | 1.8308 | 0.9348 |
| root/organic_fa01dd548d3e4164bce483005d5c1f49 | sah | n64 | 460.0 | 1.8319 | 1.0000 |
| root/organic_fa01dd548d3e4164bce483005d5c1f49 | sah_b | n64 | 460.3 | 1.8315 | 0.9989 |
| root/organic_fa01dd548d3e4164bce483005d5c1f49 | pick | wide4 | 417.8 | 1.7016 | 0.9394 |
| root/organic_fa01dd548d3e4164bce483005d5c1f49 | plain | wide4 | 416.3 | 1.7105 | 0.9494 |
| root/organic_fa01dd548d3e4164bce483005d5c1f49 | sah | wide4 | 448.3 | 1.6852 | 1.0000 |
| root/organic_fa01dd548d3e4164bce483005d5c1f49 | sah_b | wide4 | 447.0 | 1.6868 | 1.0001 |
| root/interior_8160094ef724462d80ad46660461f5d1 | pick | n32 | 197.4 | 1.0000 | 0.8488 |
| root/interior_8160094ef724462d80ad46660461f5d1 | plain | n32 | 203.0 | 1.0000 | 0.9326 |
| root/interior_8160094ef724462d80ad46660461f5d1 | sah | n32 | 232.2 | 1.0000 | 1.0000 |
| root/interior_8160094ef724462d80ad46660461f5d1 | sah_b | n32 | 230.1 | 1.0000 | 0.9991 |
| root/interior_8160094ef724462d80ad46660461f5d1 | pick | n64 | 362.5 | 1.7634 | 0.7825 |
| root/interior_8160094ef724462d80ad46660461f5d1 | plain | n64 | 346.4 | 1.6712 | 0.8149 |
| root/interior_8160094ef724462d80ad46660461f5d1 | sah | n64 | 461.6 | 1.9127 | 1.0000 |
| root/interior_8160094ef724462d80ad46660461f5d1 | sah_b | n64 | 460.8 | 1.9135 | 0.9995 |
| root/interior_8160094ef724462d80ad46660461f5d1 | pick | wide4 | 335.9 | 1.5923 | 0.8086 |
| root/interior_8160094ef724462d80ad46660461f5d1 | plain | wide4 | 353.8 | 1.5918 | 0.8882 |
| root/interior_8160094ef724462d80ad46660461f5d1 | sah | wide4 | 415.0 | 1.6714 | 1.0000 |
| root/interior_8160094ef724462d80ad46660461f5d1 | sah_b | wide4 | 414.2 | 1.6718 | 0.9993 |
| root/architecture_c0fb4f8dfd284602971dce611ebf04ec | pick | n32 | 231.7 | 1.0000 | 0.9599 |
| root/architecture_c0fb4f8dfd284602971dce611ebf04ec | plain | n32 | 233.0 | 1.0000 | 0.9617 |
| root/architecture_c0fb4f8dfd284602971dce611ebf04ec | sah | n32 | 240.6 | 1.0000 | 1.0000 |
| root/architecture_c0fb4f8dfd284602971dce611ebf04ec | sah_b | n32 | 240.9 | 1.0000 | 1.0085 |
| root/architecture_c0fb4f8dfd284602971dce611ebf04ec | pick | n64 | 412.4 | 1.8456 | 0.9527 |
| root/architecture_c0fb4f8dfd284602971dce611ebf04ec | plain | n64 | 408.1 | 1.8357 | 0.9494 |
| root/architecture_c0fb4f8dfd284602971dce611ebf04ec | sah | n64 | 435.7 | 1.8595 | 1.0000 |
| root/architecture_c0fb4f8dfd284602971dce611ebf04ec | sah_b | n64 | 432.6 | 1.8452 | 1.0007 |
| root/architecture_c0fb4f8dfd284602971dce611ebf04ec | pick | wide4 | 412.9 | 1.7611 | 0.9565 |
| root/architecture_c0fb4f8dfd284602971dce611ebf04ec | plain | wide4 | 408.1 | 1.7494 | 0.9520 |
| root/architecture_c0fb4f8dfd284602971dce611ebf04ec | sah | wide4 | 432.4 | 1.7673 | 1.0000 |
| root/architecture_c0fb4f8dfd284602971dce611ebf04ec | sah_b | wide4 | 431.6 | 1.7345 | 0.9897 |
| root/architecture_870f1367c3bd4f5fb2256513cd40402f | pick | n32 | 251.6 | 1.0000 | 0.8847 |
| root/architecture_870f1367c3bd4f5fb2256513cd40402f | plain | n32 | 255.5 | 1.0000 | 0.9205 |
| root/architecture_870f1367c3bd4f5fb2256513cd40402f | sah | n32 | 289.5 | 1.0000 | 1.0000 |
| root/architecture_870f1367c3bd4f5fb2256513cd40402f | sah_b | n32 | 288.8 | 1.0000 | 0.9985 |
| root/architecture_870f1367c3bd4f5fb2256513cd40402f | pick | n64 | 481.5 | 1.8295 | 0.9143 |
| root/architecture_870f1367c3bd4f5fb2256513cd40402f | plain | n64 | 448.5 | 1.7871 | 0.9293 |
| root/architecture_870f1367c3bd4f5fb2256513cd40402f | sah | n64 | 501.8 | 1.7703 | 1.0000 |
| root/architecture_870f1367c3bd4f5fb2256513cd40402f | sah_b | n64 | 502.3 | 1.7742 | 1.0007 |
| root/architecture_870f1367c3bd4f5fb2256513cd40402f | pick | wide4 | 460.0 | 1.6775 | 0.9167 |
| root/architecture_870f1367c3bd4f5fb2256513cd40402f | plain | wide4 | 456.2 | 1.5947 | 0.9067 |
| root/architecture_870f1367c3bd4f5fb2256513cd40402f | sah | wide4 | 510.2 | 1.6190 | 1.0000 |
| root/architecture_870f1367c3bd4f5fb2256513cd40402f | sah_b | wide4 | 510.0 | 1.6212 | 0.9998 |
| root/thin_5c833c5c09034a46b928f6fbef3f9999 | pick | n32 | 312.1 | 1.0000 | 0.9708 |
| root/thin_5c833c5c09034a46b928f6fbef3f9999 | plain | n32 | 304.4 | 1.0000 | 0.9783 |
| root/thin_5c833c5c09034a46b928f6fbef3f9999 | sah | n32 | 315.4 | 1.0000 | 1.0000 |
| root/thin_5c833c5c09034a46b928f6fbef3f9999 | sah_b | n32 | 314.1 | 1.0000 | 0.9983 |
| root/thin_5c833c5c09034a46b928f6fbef3f9999 | pick | n64 | 498.9 | 1.4943 | 0.9722 |
| root/thin_5c833c5c09034a46b928f6fbef3f9999 | plain | n64 | 479.2 | 1.4837 | 0.9727 |
| root/thin_5c833c5c09034a46b928f6fbef3f9999 | sah | n64 | 491.8 | 1.4922 | 1.0000 |
| root/thin_5c833c5c09034a46b928f6fbef3f9999 | sah_b | n64 | 491.3 | 1.4944 | 0.9997 |
| root/thin_5c833c5c09034a46b928f6fbef3f9999 | pick | wide4 | 466.4 | 1.3741 | 0.9785 |
| root/thin_5c833c5c09034a46b928f6fbef3f9999 | plain | wide4 | 442.4 | 1.3638 | 0.9786 |
| root/thin_5c833c5c09034a46b928f6fbef3f9999 | sah | wide4 | 465.2 | 1.3634 | 1.0000 |
| root/thin_5c833c5c09034a46b928f6fbef3f9999 | sah_b | wide4 | 461.6 | 1.3660 | 1.0002 |
| root/interior_3791a3b9092f42de8fd2cd197fa8d34c | pick | n32 | 181.0 | 1.0000 | 0.8935 |
| root/interior_3791a3b9092f42de8fd2cd197fa8d34c | plain | n32 | 196.6 | 1.0000 | 0.9836 |
| root/interior_3791a3b9092f42de8fd2cd197fa8d34c | sah | n32 | 212.7 | 1.0000 | 1.0000 |
| root/interior_3791a3b9092f42de8fd2cd197fa8d34c | sah_b | n32 | 210.7 | 1.0000 | 0.9992 |
| root/interior_3791a3b9092f42de8fd2cd197fa8d34c | pick | n64 | 410.9 | 2.0562 | 0.8016 |
| root/interior_3791a3b9092f42de8fd2cd197fa8d34c | plain | n64 | 441.3 | 2.0951 | 0.8992 |
| root/interior_3791a3b9092f42de8fd2cd197fa8d34c | sah | n64 | 453.9 | 2.2918 | 1.0000 |
| root/interior_3791a3b9092f42de8fd2cd197fa8d34c | sah_b | n64 | 454.9 | 2.2946 | 1.0004 |
| root/interior_3791a3b9092f42de8fd2cd197fa8d34c | pick | wide4 | 401.4 | 1.9180 | 0.8638 |
| root/interior_3791a3b9092f42de8fd2cd197fa8d34c | plain | wide4 | 428.0 | 1.8259 | 0.9053 |
| root/interior_3791a3b9092f42de8fd2cd197fa8d34c | sah | wide4 | 416.5 | 1.9839 | 1.0000 |
| root/interior_3791a3b9092f42de8fd2cd197fa8d34c | sah_b | wide4 | 416.5 | 1.9860 | 1.0002 |
| root/clutter_17364d5099134979b6e54df14195d851 | pick | n32 | 380.2 | 1.0000 | 0.8306 |
| root/clutter_17364d5099134979b6e54df14195d851 | plain | n32 | 382.7 | 1.0000 | 0.8464 |
| root/clutter_17364d5099134979b6e54df14195d851 | sah | n32 | 470.5 | 1.0000 | 1.0000 |
| root/clutter_17364d5099134979b6e54df14195d851 | sah_b | n32 | 467.7 | 1.0000 | 0.9974 |
| root/clutter_17364d5099134979b6e54df14195d851 | pick | n64 | 906.5 | 2.4103 | 1.0122 |
| root/clutter_17364d5099134979b6e54df14195d851 | plain | n64 | 951.0 | 2.4709 | 1.0573 |
| root/clutter_17364d5099134979b6e54df14195d851 | sah | n64 | 894.7 | 1.9780 | 1.0000 |
| root/clutter_17364d5099134979b6e54df14195d851 | sah_b | n64 | 891.9 | 1.9820 | 0.9994 |
| root/clutter_17364d5099134979b6e54df14195d851 | pick | wide4 | 811.5 | 2.1044 | 1.0023 |
| root/clutter_17364d5099134979b6e54df14195d851 | plain | wide4 | 874.0 | 2.1672 | 1.0519 |
| root/clutter_17364d5099134979b6e54df14195d851 | sah | wide4 | 823.8 | 1.7439 | 1.0000 |
| root/clutter_17364d5099134979b6e54df14195d851 | sah_b | wide4 | 829.2 | 1.7471 | 0.9993 |
| root/thin_84d49dc0a9214b17ad48eda985f80dea | pick | n32 | 385.8 | 1.0000 | 0.9837 |
| root/thin_84d49dc0a9214b17ad48eda985f80dea | plain | n32 | 390.7 | 1.0000 | 0.9899 |
| root/thin_84d49dc0a9214b17ad48eda985f80dea | sah | n32 | 390.9 | 1.0000 | 1.0000 |
| root/thin_84d49dc0a9214b17ad48eda985f80dea | sah_b | n32 | 390.4 | 1.0000 | 0.9984 |
| root/thin_84d49dc0a9214b17ad48eda985f80dea | pick | n64 | 628.2 | 1.5257 | 0.9788 |
| root/thin_84d49dc0a9214b17ad48eda985f80dea | plain | n64 | 625.9 | 1.5261 | 0.9853 |
| root/thin_84d49dc0a9214b17ad48eda985f80dea | sah | n64 | 624.6 | 1.5333 | 1.0000 |
| root/thin_84d49dc0a9214b17ad48eda985f80dea | sah_b | n64 | 624.9 | 1.5347 | 0.9992 |
| root/thin_84d49dc0a9214b17ad48eda985f80dea | pick | wide4 | 573.2 | 1.3957 | 0.9779 |
| root/thin_84d49dc0a9214b17ad48eda985f80dea | plain | wide4 | 568.3 | 1.3938 | 0.9828 |
| root/thin_84d49dc0a9214b17ad48eda985f80dea | sah | wide4 | 586.5 | 1.4039 | 1.0000 |
| root/thin_84d49dc0a9214b17ad48eda985f80dea | sah_b | wide4 | 589.1 | 1.4048 | 0.9990 |
| root/architecture_db92d31d66a24188a6ce2edf806f36a8 | pick | n32 | 672.8 | 1.0000 | 0.1137 |
| root/architecture_db92d31d66a24188a6ce2edf806f36a8 | plain | n32 | 673.5 | 1.0000 | 0.1151 |
| root/architecture_db92d31d66a24188a6ce2edf806f36a8 | sah | n32 | 7517.4 | 1.0000 | 1.0000 |
| root/architecture_db92d31d66a24188a6ce2edf806f36a8 | sah_b | n32 | 7523.3 | 1.0000 | 1.0009 |
| root/architecture_db92d31d66a24188a6ce2edf806f36a8 | pick | n64 | 1863.9 | 2.6490 | 0.2952 |
| root/architecture_db92d31d66a24188a6ce2edf806f36a8 | plain | n64 | 1871.9 | 2.6775 | 0.3021 |
| root/architecture_db92d31d66a24188a6ce2edf806f36a8 | sah | n64 | 6989.3 | 1.0202 | 1.0000 |
| root/architecture_db92d31d66a24188a6ce2edf806f36a8 | sah_b | n64 | 7030.8 | 1.0207 | 1.0014 |
| root/architecture_db92d31d66a24188a6ce2edf806f36a8 | pick | wide4 | 1610.0 | 2.2529 | 0.2604 |
| root/architecture_db92d31d66a24188a6ce2edf806f36a8 | plain | wide4 | 1615.1 | 2.2628 | 0.2648 |
| root/architecture_db92d31d66a24188a6ce2edf806f36a8 | sah | wide4 | 6521.1 | 0.9838 | 1.0000 |
| root/architecture_db92d31d66a24188a6ce2edf806f36a8 | sah_b | wide4 | 6487.3 | 0.9795 | 0.9965 |
| root/organic_cefd12d475764ecd9b21c6abdb77d7eb | pick | n32 | 347.6 | 1.0000 | 0.9674 |
| root/organic_cefd12d475764ecd9b21c6abdb77d7eb | plain | n32 | 348.4 | 1.0000 | 0.9693 |
| root/organic_cefd12d475764ecd9b21c6abdb77d7eb | sah | n32 | 355.3 | 1.0000 | 1.0000 |
| root/organic_cefd12d475764ecd9b21c6abdb77d7eb | sah_b | n32 | 353.0 | 1.0000 | 0.9971 |
| root/organic_cefd12d475764ecd9b21c6abdb77d7eb | pick | n64 | 619.8 | 1.8605 | 0.9579 |
| root/organic_cefd12d475764ecd9b21c6abdb77d7eb | plain | n64 | 615.4 | 1.8489 | 0.9538 |
| root/organic_cefd12d475764ecd9b21c6abdb77d7eb | sah | n64 | 642.8 | 1.8790 | 1.0000 |
| root/organic_cefd12d475764ecd9b21c6abdb77d7eb | sah_b | n64 | 643.3 | 1.8844 | 1.0000 |
| root/organic_cefd12d475764ecd9b21c6abdb77d7eb | pick | wide4 | 587.3 | 1.7091 | 0.9589 |
| root/organic_cefd12d475764ecd9b21c6abdb77d7eb | plain | wide4 | 580.9 | 1.7039 | 0.9579 |
| root/organic_cefd12d475764ecd9b21c6abdb77d7eb | sah | wide4 | 608.8 | 1.7242 | 1.0000 |
| root/organic_cefd12d475764ecd9b21c6abdb77d7eb | sah_b | wide4 | 608.0 | 1.7291 | 0.9999 |
| classifier/bunny | classifier | n32 | 191.5 | 1.0000 | 0.9971 |
| classifier/bunny | constant | n32 | 189.7 | 1.0000 | 0.9990 |
| classifier/bunny | sah | n32 | 188.7 | 1.0000 | 1.0000 |
| classifier/bunny | sah_b | n32 | 187.9 | 1.0000 | 0.9989 |
| classifier/bunny | classifier | n64 | 273.9 | 1.3421 | 0.9968 |
| classifier/bunny | constant | n64 | 273.9 | 1.3435 | 0.9997 |
| classifier/bunny | sah | n64 | 276.5 | 1.3425 | 1.0000 |
| classifier/bunny | sah_b | n64 | 274.9 | 1.3432 | 0.9994 |
| classifier/bunny | classifier | wide4 | 270.1 | 1.2700 | 0.9966 |
| classifier/bunny | constant | wide4 | 272.1 | 1.2675 | 0.9964 |
| classifier/bunny | sah | wide4 | 275.2 | 1.2707 | 1.0000 |
| classifier/bunny | sah_b | wide4 | 274.9 | 1.2722 | 1.0001 |
| hybrid61/bunny | h0 | n32 | 246.0 | 1.0000 | 1.0150 |
| hybrid61/bunny | h1 | n32 | 244.5 | 1.0000 | 1.0130 |
| hybrid61/bunny | heuristic | n32 | 247.6 | 1.0000 | 1.0226 |
| hybrid61/bunny | sah | n32 | 240.1 | 1.0000 | 1.0000 |
| hybrid61/bunny | sah_b | n32 | 238.8 | 1.0000 | 0.9989 |
| hybrid61/bunny | h0 | n64 | 347.1 | 1.4331 | 1.0295 |
| hybrid61/bunny | h1 | n64 | 350.7 | 1.4151 | 1.0145 |
| hybrid61/bunny | heuristic | n64 | 350.2 | 1.4147 | 1.0239 |
| hybrid61/bunny | sah | n64 | 342.8 | 1.4130 | 1.0000 |
| hybrid61/bunny | sah_b | n64 | 344.8 | 1.4142 | 0.9998 |
| hybrid61/bunny | h0 | wide4 | 340.0 | 1.3903 | 1.0339 |
| hybrid61/bunny | h1 | wide4 | 341.2 | 1.3813 | 1.0252 |
| hybrid61/bunny | heuristic | wide4 | 341.5 | 1.3793 | 1.0335 |
| hybrid61/bunny | sah | wide4 | 328.2 | 1.3649 | 1.0000 |
| hybrid61/bunny | sah_b | wide4 | 328.7 | 1.3666 | 1.0002 |
| hybrid47/bunny | h0 | n32 | 244.0 | 1.0000 | 1.0128 |
| hybrid47/bunny | h1 | n32 | 242.7 | 1.0000 | 1.0056 |
| hybrid47/bunny | heuristic | n32 | 243.7 | 1.0000 | 1.0097 |
| hybrid47/bunny | sah | n32 | 238.6 | 1.0000 | 1.0000 |
| hybrid47/bunny | sah_b | n32 | 238.1 | 1.0000 | 1.0011 |
| hybrid47/bunny | h0 | n64 | 354.0 | 1.4194 | 1.0293 |
| hybrid47/bunny | h1 | n64 | 343.8 | 1.4220 | 1.0238 |
| hybrid47/bunny | heuristic | n64 | 344.3 | 1.4185 | 1.0255 |
| hybrid47/bunny | sah | n64 | 330.0 | 1.3967 | 1.0000 |
| hybrid47/bunny | sah_b | n64 | 329.2 | 1.3952 | 1.0000 |
| hybrid47/bunny | h0 | wide4 | 336.4 | 1.3767 | 1.0239 |
| hybrid47/bunny | h1 | wide4 | 337.7 | 1.3871 | 1.0244 |
| hybrid47/bunny | heuristic | wide4 | 332.3 | 1.3726 | 1.0177 |
| hybrid47/bunny | sah | wide4 | 324.6 | 1.3618 | 1.0000 |
| hybrid47/bunny | sah_b | wide4 | 325.1 | 1.3605 | 1.0002 |
| structure/bunny | bvh_index | n32 | 189.4 | 1.0000 | 0.9847 |
| structure/bunny | sah | n32 | 193.8 | 1.0000 | 1.0000 |
| structure/bunny | sah_b | n32 | 195.6 | 1.0000 | 1.0004 |
| structure/bunny | tinybvh | n32 | 184.3 | 1.0000 | 0.9706 |
| structure/bunny | bvh_index | n64 | 252.7 | 1.2581 | 0.9739 |
| structure/bunny | sah | n64 | 272.4 | 1.2721 | 1.0000 |
| structure/bunny | sah_b | n64 | 273.4 | 1.2717 | 1.0001 |
| structure/bunny | tinybvh | n64 | 286.5 | 1.3930 | 1.0629 |
| structure/bunny | bvh_index | wide4 | 254.0 | 1.1953 | 0.9756 |
| structure/bunny | sah | wide4 | 260.1 | 1.2065 | 1.0000 |
| structure/bunny | sah_b | wide4 | 260.6 | 1.2061 | 1.0001 |
| structure/bunny | tinybvh | wide4 | 276.7 | 1.3002 | 1.0460 |

Not measured here: build time (no gate claims it) and the cost of building every candidate tree per mesh. All picked trees of a batch stay resident in one buffer; a tree switch is one uniform.
Screenshots: 450 images with difference images, listed in C:\Users\Gica\Github_Clones\NOSP-\playground\_output\182_gpu_tracer_remeasure\full\08_shots\screenshots.json; 8 differ from the CPU picture. Read them before accepting the run.
