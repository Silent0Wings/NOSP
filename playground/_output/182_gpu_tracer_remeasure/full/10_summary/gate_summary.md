# 182_gpu_tracer_remeasure - measurement summary (full run)

gate: CONFIRMED by the owner 2026-11-25 (option A of the plan, 'measurement only'): no pass or fail for any winner; the winners' verdicts stay as recorded. The run is VALID when, for every timed mesh, the A/A control (two separate copies of the default SAH tree, timed in the same shuffled rounds) is within 0.25 % of 1 with a half-width of at most 0.5 %, no picture check row differs from the CPU tracer, and the default SAH tree reproduced its winner's recorded cost; an arm whose tree does not reproduce its record is not timed and its row says why. Anything else is INCOMPLETE, as is another GPU than the RTX 3080 or battery power. The per-winner table (the recorded gain holds, shrinks, is gone or reverses on the GPU, or is not feasible) is the result and is never a criterion.

MEASUREMENT ONLY, gate option A confirmed by the owner 2026-11-25 (configs/gate.yaml). PASS here means the measurement is VALID, never that a tree is faster.

GPU: NVIDIA GeForce RTX 3080 Laptop GPU/PCIe/SSE2 (GL 4.3). Timer: one GL_TIME_ELAPSED query around one dispatch; glFinish before each query; no read-back, barrier or sync inside a timed frame. Statistic: per view the median of the timed rounds; a mesh's ratio is the sum of its views' medians over the baseline's; ranges are 95 % bootstraps over whole directions.

Picture checks (bunny, dragon_res4; 3 trees; every layout; 64 x 64 grid and the timed sizes): 0 rows differ from the CPU tracer; 4220 tie pixels (two triangles at the same distance) listed.

## Verdict table: does each winner's recorded gain hold on the GPU?

Ratios are the winner's tree over its baseline (below 1 = faster), GPU frame time at 1920 x 1080 with the 95 % range. holds: the range's upper end is below 1. shrinks: it holds, but the gain is under half the recorded one. gone: the range contains 1. reverses: the lower end is above 1. The winners' own verdicts stay as recorded.

| winner | compared | recorded (CPU) | on the GPU | range | result | meshes |
|---|---|---|---|---|---|---|
| 75 | picked root-split tree / default SAH | 5.9 % faster (counted cost) | 5.2 % faster | 0.9128 to 0.9585 | **holds** | 25 holds, 1 shrinks |
| 81 | picked root-split tree / default SAH | 4.7 % faster (CPU time) | 5.2 % faster | 0.9128 to 0.9585 | **holds** | 26 holds |
| 56 | classifier's root plane / default SAH | 0.6 % faster (counted cost) | 0.1 % faster | 0.9961 to 1.0017 | **gone** | 1 |
| 62 | classifier's root plane / default SAH | 0.6 % faster (counted cost, re-jittered rays) | 0.1 % faster | 0.9961 to 1.0017 | **gone** | 1 |
| 47 (H1 / heuristic) | H1 / heuristic, SAH below both | 1.6 % faster (counted cost) | 0.3 % faster | 0.9908 to 1.0029 | **gone** | 1 |
| 47 (H1 / H0) | H1 / H0, SAH below both | 1.0 % faster (counted cost) | 0.6 % faster | 0.9866 to 1.0007 | **gone** | 1 |
| 61 (H1 / heuristic) | H1 / heuristic, SAH below both | 1.9 % faster (counted cost) | 0.9 % faster | 0.9873 to 0.9946 | **shrinks** | 1 |
| 61 (H1 / H0) | H1 / H0, SAH below both | 1.0 % faster (counted cost) | 0.4 % faster | 0.9918 to 1.0002 | **gone** | 1 |
| 14 | cheapest binary entrant per view / flatbvh-sah | 5.9 % faster (counted cost) | 2.5 % faster | 0.9678 to 0.9807 | **shrinks** | 1 |
| 09 | | | n/a | n/a | not feasible | its recorded cost is a ray count through boxes (RecursiveTreeCost: no closest-hit pruning), not a traversal, so no traced tree can reproduce it; the model's split planes are not stored either. Its heuristic baseline with SAH below is winner 47's heuristic arm, which is timed |
| 14 (oracle entrant) | | | n/a | n/a | not feasible | winner 14's per-view oracle root plane is not recorded, so that entrant is not rebuilt |
| 14 (other entrants) | | | n/a | n/a | not feasible | winner 14's grid, R-tree and oriented-box entrants are not binary trees: they need other shaders (out of scope) |
| 59 | | | n/a | n/a | not feasible | the same tool and cost as winner 09 on 1024 views: not a traversal; see winner 09 |

### Family root (winners 75, 81): the picked root-split tree over the default SAH tree

| mesh | arm / baseline | recorded | GPU 1920 x 1080 | range | GPU 64 x 64 (reported) | result | A/A |
|---|---|---|---|---|---|---|---|
| high_depth_complexity | pick / sah | 0.9443 | 0.9628 | 0.9569 to 0.9683 | 1.0635 | holds | 1.00039 |
| high_depth_complexity | plain / sah | 1.0172 | 1.0213 | 1.0177 to 1.0250 | 1.1459 | reverses | 1.00039 |
| curved_torus | pick / sah | 0.9530 | 0.9612 | 0.9591 to 0.9635 | 0.9190 | holds | 1.00233 |
| curved_torus | plain / sah | 0.9547 | 0.9640 | 0.9617 to 0.9664 | 0.9102 | holds | 1.00233 |
| suzane_lvl_1 | pick / sah | 0.9439 | 0.9477 | 0.9424 to 0.9533 | 0.9337 | holds | 0.99969 |
| suzane_lvl_1 | plain / sah | 0.9616 | 0.9605 | 0.9563 to 0.9645 | 0.9354 | holds | 0.99969 |
| lowpoly_9750bf6006a340988972e718f2c262f7 | pick / sah | 0.9372 | 0.9565 | 0.9515 to 0.9614 | 0.9921 | holds | 1.00013 |
| lowpoly_9750bf6006a340988972e718f2c262f7 | plain / sah | 0.9742 | 0.9746 | 0.9713 to 0.9781 | 0.9779 | holds | 1.00013 |
| lowpoly_08f98aacb6dd4fe2944db7d93624d12b | pick / sah | 0.9731 | 0.9753 | 0.9703 to 0.9803 | 0.9664 | holds | 0.99995 |
| lowpoly_08f98aacb6dd4fe2944db7d93624d12b | plain / sah | 0.9754 | 0.9787 | 0.9742 to 0.9832 | 0.9713 | holds | 0.99995 |
| thin_de99909c8ede482dbd0e081936c97247 | pick / sah | 0.8897 | 0.8969 | 0.8885 to 0.9057 | 0.9062 | holds | 0.99886 |
| thin_de99909c8ede482dbd0e081936c97247 | plain / sah | 0.9897 | 0.9703 | 0.9654 to 0.9751 | 0.9491 | holds | 0.99886 |
| lowpoly_c789ae2785584256873929f3fd2621a2 | pick / sah | 0.9651 | 0.9702 | 0.9656 to 0.9745 | 0.9386 | holds | 1.00048 |
| lowpoly_c789ae2785584256873929f3fd2621a2 | plain / sah | 0.9850 | 0.9825 | 0.9788 to 0.9859 | 0.9405 | holds | 1.00048 |
| clutter_1060361948a049489e30ecfd98d0fcb0 | pick / sah | 0.8618 | 0.9198 | 0.9128 to 0.9267 | 0.9864 | holds | 0.99995 |
| clutter_1060361948a049489e30ecfd98d0fcb0 | plain / sah | 0.9733 | 0.9888 | 0.9821 to 0.9953 | 0.9594 | shrinks | 0.99995 |
| uneven_detail_scene | pick / sah | 0.9331 | 0.9676 | 0.9640 to 0.9714 | 1.1059 | shrinks | 1.00017 |
| uneven_detail_scene | plain / sah | 0.9331 | 0.9676 | 0.9639 to 0.9714 | 1.1100 | shrinks | 1.00017 |
| thin_718f759b61924936997ef0dc0ba0d7a2 | pick / sah | 0.9613 | 0.9526 | 0.9472 to 0.9577 | 0.9245 | holds | 0.99962 |
| thin_718f759b61924936997ef0dc0ba0d7a2 | plain / sah | 0.9699 | 0.9513 | 0.9442 to 0.9587 | 0.9223 | holds | 0.99962 |
| architecture_d541383370f147bfbbd4930152b15c14 | pick / sah | 0.7818 | 0.7323 | 0.7282 to 0.7366 | 0.5947 | holds | 0.99866 |
| architecture_d541383370f147bfbbd4930152b15c14 | plain / sah | 0.7942 | 0.7373 | 0.7325 to 0.7423 | 0.6135 | holds | 0.99866 |
| interior_64566aa3646e4b5e87ec45e7e2775def | pick / sah | 0.9403 | 0.9380 | 0.9259 to 0.9503 | 0.9335 | holds | 0.99954 |
| interior_64566aa3646e4b5e87ec45e7e2775def | plain / sah | 0.9647 | 0.9525 | 0.9390 to 0.9656 | 0.9403 | holds | 0.99954 |
| organic_ce566539ee7c4e2dabe5767154a1cbfc | pick / sah | 0.9415 | 0.9466 | 0.9422 to 0.9511 | 0.9225 | holds | 0.99980 |
| organic_ce566539ee7c4e2dabe5767154a1cbfc | plain / sah | 0.9504 | 0.9496 | 0.9457 to 0.9539 | 0.9161 | holds | 0.99980 |
| interior_e6113364a9ce4495876a15af3e021606 | pick / sah | 0.9416 | 0.9538 | 0.9501 to 0.9579 | 0.9073 | holds | 0.99914 |
| interior_e6113364a9ce4495876a15af3e021606 | plain / sah | 0.9845 | 0.9838 | 0.9799 to 0.9878 | 0.9548 | holds | 0.99914 |
| clutter_cbc1a5745e7b4c2a959eae202d4e08a3 | pick / sah | 0.9653 | 0.9571 | 0.9541 to 0.9599 | 0.9469 | holds | 0.99911 |
| clutter_cbc1a5745e7b4c2a959eae202d4e08a3 | plain / sah | 0.9678 | 0.9584 | 0.9559 to 0.9609 | 0.9313 | holds | 0.99911 |
| clutter_ddc4513b011945ca996952bd1ff3204a | pick / sah | 0.7380 | 0.6716 | 0.6569 to 0.6867 | 0.5382 | holds | 0.99781 |
| clutter_ddc4513b011945ca996952bd1ff3204a | plain / sah | 0.7479 | 0.6894 | 0.6785 to 0.7010 | 0.5554 | holds | 0.99781 |
| organic_fa01dd548d3e4164bce483005d5c1f49 | pick / sah | 0.9196 | 0.9246 | 0.9171 to 0.9317 | 0.9206 | holds | 0.99903 |
| organic_fa01dd548d3e4164bce483005d5c1f49 | plain / sah | 0.9547 | 0.9326 | 0.9259 to 0.9390 | 0.9198 | holds | 0.99903 |
| interior_8160094ef724462d80ad46660461f5d1 | pick / sah | 0.7809 | 0.8365 | 0.8275 to 0.8448 | 0.8737 | holds | 0.99975 |
| interior_8160094ef724462d80ad46660461f5d1 | plain / sah | 0.9210 | 0.9216 | 0.9128 to 0.9315 | 0.9133 | holds | 0.99975 |
| architecture_c0fb4f8dfd284602971dce611ebf04ec | pick / sah | 0.9548 | 0.9492 | 0.9445 to 0.9539 | 0.9321 | holds | 0.99985 |
| architecture_c0fb4f8dfd284602971dce611ebf04ec | plain / sah | 0.9593 | 0.9495 | 0.9448 to 0.9540 | 0.9297 | holds | 0.99985 |
| architecture_870f1367c3bd4f5fb2256513cd40402f | pick / sah | 0.8885 | 0.8862 | 0.8792 to 0.8935 | 0.8701 | holds | 0.99904 |
| architecture_870f1367c3bd4f5fb2256513cd40402f | plain / sah | 0.9206 | 0.9151 | 0.9058 to 0.9242 | 0.8731 | holds | 0.99904 |
| thin_5c833c5c09034a46b928f6fbef3f9999 | pick / sah | 0.9555 | 0.9746 | 0.9697 to 0.9793 | 0.9653 | holds | 0.99885 |
| thin_5c833c5c09034a46b928f6fbef3f9999 | plain / sah | 0.9835 | 0.9878 | 0.9825 to 0.9931 | 0.9768 | holds | 0.99885 |
| interior_3791a3b9092f42de8fd2cd197fa8d34c | pick / sah | 0.8902 | 0.9010 | 0.8869 to 0.9160 | 0.9501 | holds | 0.99918 |
| interior_3791a3b9092f42de8fd2cd197fa8d34c | plain / sah | 0.9747 | 0.9959 | 0.9786 to 1.0141 | 1.0291 | gone | 0.99918 |
| clutter_17364d5099134979b6e54df14195d851 | pick / sah | 0.8123 | 0.8196 | 0.8061 to 0.8330 | 0.7251 | holds | 0.99752 |
| clutter_17364d5099134979b6e54df14195d851 | plain / sah | 0.8387 | 0.8349 | 0.8212 to 0.8484 | 0.7349 | holds | 0.99752 |
| thin_84d49dc0a9214b17ad48eda985f80dea | pick / sah | 0.9780 | 0.9813 | 0.9779 to 0.9847 | 0.9842 | holds | 0.99843 |
| thin_84d49dc0a9214b17ad48eda985f80dea | plain / sah | 0.9848 | 0.9847 | 0.9815 to 0.9881 | 0.9798 | holds | 0.99843 |
| architecture_db92d31d66a24188a6ce2edf806f36a8 | pick / sah | 0.1185 | 0.1161 | 0.1127 to 0.1196 | 0.1211 | holds | 1.00064 |
| architecture_db92d31d66a24188a6ce2edf806f36a8 | plain / sah | 0.1255 | 0.1179 | 0.1143 to 0.1216 | 0.1217 | holds | 1.00064 |
| organic_cefd12d475764ecd9b21c6abdb77d7eb | pick / sah | 0.9557 | 0.9605 | 0.9572 to 0.9639 | 0.9425 | holds | 0.99852 |
| organic_cefd12d475764ecd9b21c6abdb77d7eb | plain / sah | 0.9742 | 0.9728 | 0.9694 to 0.9764 | 0.9526 | holds | 0.99852 |

### Family classifier (winners 56, 62): the classifier's root plane (SAH below) over the default SAH tree

| mesh | arm / baseline | recorded | GPU 1920 x 1080 | range | GPU 64 x 64 (reported) | result | A/A |
|---|---|---|---|---|---|---|---|
| bunny | classifier / sah | 0.9944 | 0.9988 | 0.9961 to 1.0017 | 0.9854 | gone | 0.99905 |
| bunny | constant / sah | 0.9994 | 0.9999 | 0.9983 to 1.0015 | 0.9870 | gone | 0.99905 |

### Family hybrid61 (winners 61): H1 (fixed root, node-wise below, SAH below that) over the heuristic and over H0

| mesh | arm / baseline | recorded | GPU 1920 x 1080 | range | GPU 64 x 64 (reported) | result | A/A |
|---|---|---|---|---|---|---|---|
| bunny | h1 / heuristic | 0.9813 | 0.9909 | 0.9873 to 0.9946 | 0.9912 | shrinks | 1.00013 |
| bunny | h0 / heuristic | 0.9916 | 0.9949 | 0.9913 to 0.9985 | 0.9950 | holds | 1.00013 |
| bunny | heuristic / sah | 1.0299 | 1.0196 | 1.0158 to 1.0233 | 0.9863 | reverses | 1.00013 |
| bunny | h1 / h0 | 0.9896 | 0.9960 | 0.9918 to 1.0002 | 0.9962 | gone | 1.00013 |
| bunny | h1 / sah | 1.0107 | 1.0104 | 1.0069 to 1.0138 | 0.9777 | reverses | 1.00013 |

### Family hybrid47 (winners 47): H1 (fixed root, node-wise below, SAH below that) over the heuristic and over H0

| mesh | arm / baseline | recorded | GPU 1920 x 1080 | range | GPU 64 x 64 (reported) | result | A/A |
|---|---|---|---|---|---|---|---|
| bunny | h1 / heuristic | 0.9843 | 0.9969 | 0.9908 to 1.0029 | 0.9984 | gone | 1.00015 |
| bunny | h0 / heuristic | 0.9942 | 1.0032 | 0.9960 to 1.0108 | 0.9943 | gone | 1.00015 |
| bunny | heuristic / sah | 1.0272 | 1.0141 | 1.0067 to 1.0215 | 1.0102 | reverses | 1.00015 |
| bunny | h1 / h0 | 0.9900 | 0.9937 | 0.9866 to 1.0007 | 1.0041 | gone | 1.00015 |
| bunny | h1 / sah | 1.0111 | 1.0110 | 1.0033 to 1.0188 | 1.0086 | reverses | 1.00015 |

### Family structure (winners 14): the cheapest of winner 14's binary-tree entrants per view (by its recorded count) over flatbvh-sah

| mesh | arm / baseline | recorded | GPU 1920 x 1080 | range | GPU 64 x 64 (reported) | result | A/A |
|---|---|---|---|---|---|---|---|
| bunny | bvh_index / sah | 0.9852 | 0.9856 | 0.9819 to 0.9894 | 0.9726 | holds | 1.00023 |
| bunny | tinybvh / sah | 0.9410 | 0.9713 | 0.9640 to 0.9776 | 0.8100 | shrinks | 1.00023 |
| bunny | pick14 / sah | 0.9410 | 0.9748 | 0.9678 to 0.9807 | 0.8129 | shrinks | 1.00023 |

### Cost breakdown: root/high_depth_complexity

Microseconds. No timed frame has a read-back, a barrier or a sync inside it; the barrier, read-back and back-to-back rows are separate samples taken after the timed rounds. Test counts come from the counting build (never timed), on the winners' 64 x 64 ray grid.

| arm | layout | size | stage | p50 | p95 | p99 | samples |
|---|---|---|---|---:|---:|---:|---:|
| pick | n32 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 48.8 | 56.4 | 57.2 | 4 |
| pick | n32 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 78.3 | 470.0 | 502.8 | 4320 |
| pick | n32 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.6 | 0.9 | 4320 |
| pick | n32 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.2 | 0.2 | 216 |
| pick | n32 | 1920 x 1080 | picture read-back (no timed frame has one) | 3842.4 | 4080.6 | 5571.9 | 216 |
| pick | n32 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 69.9 | 430.8 | 438.9 | 216 |
| pick | n32 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 69.4 | 484.2 | 543.2 | 4320 |
| pick | n32 | 64 x 64 grid | box tests per ray (count) | 2.92 | 16.70 | 17.00 | |
| pick | n32 | 64 x 64 grid | triangle tests per ray (count) | 0.69 | 4.14 | 4.22 | |
| pick | n32 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 37.8 | | | |
| pick | n32 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 8.4 | | | |
| pick | n32 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 5.7 | 0.07 | | 4 trees |
| plain | n32 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 44.1 | 44.1 | 44.1 | 1 |
| plain | n32 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 88.1 | 485.4 | 524.5 | 4320 |
| plain | n32 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.5 | 0.9 | 4320 |
| plain | n32 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.2 | 0.2 | 216 |
| plain | n32 | 1920 x 1080 | picture read-back (no timed frame has one) | 3831.6 | 4036.8 | 5484.4 | 216 |
| plain | n32 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 80.4 | 440.7 | 483.6 | 216 |
| plain | n32 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 69.9 | 482.8 | 539.4 | 4320 |
| plain | n32 | 64 x 64 grid | box tests per ray (count) | 3.74 | 17.52 | 17.99 | |
| plain | n32 | 64 x 64 grid | triangle tests per ray (count) | 0.69 | 4.13 | 4.18 | |
| plain | n32 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 42.5 | | | |
| plain | n32 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 7.7 | | | |
| plain | n32 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 5.5 | 0.08 | | 1 trees |
| sah | n32 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 48.2 | 48.2 | 48.2 | 1 |
| sah | n32 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 87.6 | 478.2 | 503.8 | 4320 |
| sah | n32 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.5 | 0.8 | 4320 |
| sah | n32 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.3 | 0.4 | 216 |
| sah | n32 | 1920 x 1080 | picture read-back (no timed frame has one) | 3859.3 | 4097.4 | 5532.0 | 216 |
| sah | n32 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 79.7 | 483.5 | 489.6 | 216 |
| sah | n32 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 64.8 | 405.8 | 533.6 | 4320 |
| sah | n32 | 64 x 64 grid | box tests per ray (count) | 3.71 | 17.00 | 17.00 | |
| sah | n32 | 64 x 64 grid | triangle tests per ray (count) | 0.69 | 4.14 | 4.22 | |
| sah | n32 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 42.2 | | | |
| sah | n32 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 7.8 | | | |
| sah | n32 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 5.7 | 0.08 | | 1 trees |
| sah_b | n32 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 33.2 | 33.2 | 33.2 | 1 |
| sah_b | n32 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 88.6 | 478.2 | 504.8 | 4320 |
| sah_b | n32 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.6 | 0.9 | 4320 |
| sah_b | n32 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.2 | 0.2 | 216 |
| sah_b | n32 | 1920 x 1080 | picture read-back (no timed frame has one) | 3854.7 | 4133.9 | 5618.6 | 216 |
| sah_b | n32 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 79.8 | 474.5 | 503.1 | 216 |
| sah_b | n32 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 65.0 | 335.8 | 534.9 | 4320 |
| sah_b | n32 | 64 x 64 grid | box tests per ray (count) | 3.71 | 17.00 | 17.00 | |
| sah_b | n32 | 64 x 64 grid | triangle tests per ray (count) | 0.69 | 4.14 | 4.22 | |
| sah_b | n32 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 42.7 | | | |
| sah_b | n32 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 8.8 | | | |
| sah_b | n32 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 5.7 | 0.00 | | 1 trees |
| pick | n64 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 38.6 | 380.8 | 411.2 | 3 |
| pick | n64 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 115.2 | 633.9 | 649.2 | 720 |
| pick | n64 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.7 | 9.6 | 720 |
| pick | n64 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.2 | 0.3 | 36 |
| pick | n64 | 1920 x 1080 | picture read-back (no timed frame has one) | 3833.5 | 4592.5 | 5754.3 | 36 |
| pick | n64 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 105.1 | 508.8 | 512.1 | 36 |
| pick | n64 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 167.3 | 636.8 | 684.6 | 720 |
| pick | n64 | 64 x 64 grid | box tests per ray (count) | 3.77 | 15.67 | 15.95 | |
| pick | n64 | 64 x 64 grid | triangle tests per ray (count) | 0.72 | 4.22 | 4.40 | |
| pick | n64 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 55.6 | | | |
| pick | n64 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 10.1 | | | |
| pick | n64 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 6.0 | 0.09 | | 3 trees |
| plain | n64 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 38.0 | 38.0 | 38.0 | 1 |
| plain | n64 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 128.0 | 633.9 | 685.1 | 720 |
| plain | n64 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.8 | 9.5 | 720 |
| plain | n64 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.3 | 0.7 | 36 |
| plain | n64 | 1920 x 1080 | picture read-back (no timed frame has one) | 3840.9 | 3918.0 | 3940.0 | 36 |
| plain | n64 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 117.3 | 508.6 | 520.6 | 36 |
| plain | n64 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 165.7 | 641.0 | 723.1 | 720 |
| plain | n64 | 64 x 64 grid | box tests per ray (count) | 4.53 | 16.67 | 16.89 | |
| plain | n64 | 64 x 64 grid | triangle tests per ray (count) | 0.72 | 4.19 | 4.37 | |
| plain | n64 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 61.7 | | | |
| plain | n64 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 10.7 | | | |
| plain | n64 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 5.8 | 0.08 | | 1 trees |
| sah | n64 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 41.0 | 41.0 | 41.0 | 1 |
| sah | n64 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 127.0 | 627.8 | 656.2 | 720 |
| sah | n64 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.7 | 9.8 | 720 |
| sah | n64 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.2 | 0.3 | 36 |
| sah | n64 | 1920 x 1080 | picture read-back (no timed frame has one) | 3848.1 | 4050.9 | 4133.2 | 36 |
| sah | n64 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 122.7 | 567.1 | 583.9 | 36 |
| sah | n64 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 167.6 | 639.0 | 713.9 | 720 |
| sah | n64 | 64 x 64 grid | box tests per ray (count) | 4.46 | 15.96 | 16.00 | |
| sah | n64 | 64 x 64 grid | triangle tests per ray (count) | 0.72 | 4.22 | 4.40 | |
| sah | n64 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 61.2 | | | |
| sah | n64 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 4.3 | | | |
| sah | n64 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 6.0 | 0.09 | | 1 trees |
| sah_b | n64 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 153.8 | 153.8 | 153.8 | 1 |
| sah_b | n64 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 127.0 | 628.7 | 655.2 | 720 |
| sah_b | n64 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.8 | 9.9 | 720 |
| sah_b | n64 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.2 | 0.2 | 36 |
| sah_b | n64 | 1920 x 1080 | picture read-back (no timed frame has one) | 3848.6 | 3971.8 | 5006.7 | 36 |
| sah_b | n64 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 115.1 | 509.8 | 515.3 | 36 |
| sah_b | n64 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 167.7 | 637.0 | 710.4 | 720 |
| sah_b | n64 | 64 x 64 grid | box tests per ray (count) | 4.46 | 15.96 | 16.00 | |
| sah_b | n64 | 64 x 64 grid | triangle tests per ray (count) | 0.72 | 4.22 | 4.40 | |
| sah_b | n64 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 61.2 | | | |
| sah_b | n64 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 11.9 | | | |
| sah_b | n64 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 6.0 | 0.00 | | 1 trees |
| pick | wide4 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 25.6 | 53.1 | 55.6 | 3 |
| pick | wide4 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 146.9 | 674.9 | 705.5 | 720 |
| pick | wide4 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.7 | 9.9 | 720 |
| pick | wide4 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.2 | 0.2 | 36 |
| pick | wide4 | 1920 x 1080 | picture read-back (no timed frame has one) | 3848.3 | 4141.9 | 5116.6 | 36 |
| pick | wide4 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 134.0 | 544.0 | 567.9 | 36 |
| pick | wide4 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 165.2 | 637.2 | 677.4 | 720 |
| pick | wide4 | 64 x 64 grid | box tests per ray (count) | 5.31 | 17.55 | 17.85 | |
| pick | wide4 | 64 x 64 grid | triangle tests per ray (count) | 0.72 | 4.22 | 4.40 | |
| pick | wide4 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 70.9 | | | |
| pick | wide4 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 12.9 | | | |
| pick | wide4 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 5.4 | 0.09 | | 3 trees |
| plain | wide4 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 49.3 | 49.3 | 49.3 | 1 |
| plain | wide4 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 154.1 | 594.9 | 623.6 | 720 |
| plain | wide4 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.8 | 9.5 | 720 |
| plain | wide4 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.2 | 0.2 | 36 |
| plain | wide4 | 1920 x 1080 | picture read-back (no timed frame has one) | 3861.4 | 4555.6 | 5645.6 | 36 |
| plain | wide4 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 142.1 | 480.4 | 480.6 | 36 |
| plain | wide4 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 164.8 | 656.0 | 731.7 | 720 |
| plain | wide4 | 64 x 64 grid | box tests per ray (count) | 5.80 | 14.43 | 14.53 | |
| plain | wide4 | 64 x 64 grid | triangle tests per ray (count) | 0.72 | 4.19 | 4.36 | |
| plain | wide4 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 74.3 | | | |
| plain | wide4 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 12.0 | | | |
| plain | wide4 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 5.4 | 0.08 | | 1 trees |
| sah | wide4 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 31.7 | 31.7 | 31.7 | 1 |
| sah | wide4 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 151.6 | 593.9 | 611.3 | 720 |
| sah | wide4 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.8 | 9.4 | 720 |
| sah | wide4 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.2 | 0.2 | 36 |
| sah | wide4 | 1920 x 1080 | picture read-back (no timed frame has one) | 3825.2 | 4064.8 | 5118.9 | 36 |
| sah | wide4 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 141.4 | 482.8 | 531.0 | 36 |
| sah | wide4 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 164.2 | 651.8 | 690.7 | 720 |
| sah | wide4 | 64 x 64 grid | box tests per ray (count) | 5.76 | 13.97 | 14.00 | |
| sah | wide4 | 64 x 64 grid | triangle tests per ray (count) | 0.72 | 4.22 | 4.40 | |
| sah | wide4 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 73.1 | | | |
| sah | wide4 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 10.2 | | | |
| sah | wide4 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 5.7 | 0.09 | | 1 trees |
| sah_b | wide4 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 19.6 | 19.6 | 19.6 | 1 |
| sah_b | wide4 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 154.1 | 593.9 | 612.2 | 720 |
| sah_b | wide4 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.7 | 9.8 | 720 |
| sah_b | wide4 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.3 | 0.4 | 36 |
| sah_b | wide4 | 1920 x 1080 | picture read-back (no timed frame has one) | 3834.5 | 4140.8 | 5198.7 | 36 |
| sah_b | wide4 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 140.9 | 479.3 | 481.9 | 36 |
| sah_b | wide4 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 165.2 | 652.4 | 719.6 | 720 |
| sah_b | wide4 | 64 x 64 grid | box tests per ray (count) | 5.76 | 13.97 | 14.00 | |
| sah_b | wide4 | 64 x 64 grid | triangle tests per ray (count) | 0.72 | 4.22 | 4.40 | |
| sah_b | wide4 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 74.3 | | | |
| sah_b | wide4 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 13.2 | | | |
| sah_b | wide4 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 5.7 | 0.00 | | 1 trees |

### Cost breakdown: root/curved_torus

Microseconds. No timed frame has a read-back, a barrier or a sync inside it; the barrier, read-back and back-to-back rows are separate samples taken after the timed rounds. Test counts come from the counting build (never timed), on the winners' 64 x 64 ray grid.

| arm | layout | size | stage | p50 | p95 | p99 | samples |
|---|---|---|---|---:|---:|---:|---:|
| pick | n32 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 53.2 | 54.0 | 54.1 | 2 |
| pick | n32 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 113.7 | 574.5 | 598.8 | 4320 |
| pick | n32 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.6 | 0.9 | 4320 |
| pick | n32 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.2 | 0.3 | 216 |
| pick | n32 | 1920 x 1080 | picture read-back (no timed frame has one) | 3838.3 | 4147.6 | 5589.6 | 216 |
| pick | n32 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 101.4 | 507.1 | 521.4 | 216 |
| pick | n32 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 89.6 | 587.2 | 653.7 | 4320 |
| pick | n32 | 64 x 64 grid | box tests per ray (count) | 4.53 | 21.43 | 21.74 | |
| pick | n32 | 64 x 64 grid | triangle tests per ray (count) | 0.89 | 5.03 | 5.20 | |
| pick | n32 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 54.8 | | | |
| pick | n32 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 12.2 | | | |
| pick | n32 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 16.7 | 0.10 | | 2 trees |
| plain | n32 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 54.1 | 54.1 | 54.1 | 1 |
| plain | n32 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 114.2 | 574.5 | 599.0 | 4320 |
| plain | n32 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.6 | 0.9 | 4320 |
| plain | n32 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.2 | 0.2 | 216 |
| plain | n32 | 1920 x 1080 | picture read-back (no timed frame has one) | 3837.9 | 4033.6 | 5564.5 | 216 |
| plain | n32 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 101.3 | 508.2 | 539.7 | 216 |
| plain | n32 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 88.7 | 589.0 | 654.1 | 4320 |
| plain | n32 | 64 x 64 grid | box tests per ray (count) | 4.53 | 21.44 | 21.94 | |
| plain | n32 | 64 x 64 grid | triangle tests per ray (count) | 0.89 | 5.03 | 5.20 | |
| plain | n32 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 55.1 | | | |
| plain | n32 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 12.9 | | | |
| plain | n32 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 16.7 | 0.09 | | 1 trees |
| sah | n32 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 50.7 | 50.7 | 50.7 | 1 |
| sah | n32 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 118.3 | 603.1 | 622.6 | 4320 |
| sah | n32 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.5 | 0.9 | 4320 |
| sah | n32 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.3 | 0.4 | 216 |
| sah | n32 | 1920 x 1080 | picture read-back (no timed frame has one) | 3852.1 | 4169.9 | 5549.5 | 216 |
| sah | n32 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 103.9 | 591.4 | 601.1 | 216 |
| sah | n32 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 86.0 | 535.7 | 623.4 | 4320 |
| sah | n32 | 64 x 64 grid | box tests per ray (count) | 4.66 | 22.73 | 23.21 | |
| sah | n32 | 64 x 64 grid | triangle tests per ray (count) | 0.93 | 5.38 | 5.55 | |
| sah | n32 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 57.0 | | | |
| sah | n32 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 14.4 | | | |
| sah | n32 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 16.7 | 0.11 | | 1 trees |
| sah_b | n32 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 395.8 | 395.8 | 395.8 | 1 |
| sah_b | n32 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 117.2 | 603.1 | 624.6 | 4320 |
| sah_b | n32 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.5 | 0.9 | 4320 |
| sah_b | n32 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.2 | 0.3 | 216 |
| sah_b | n32 | 1920 x 1080 | picture read-back (no timed frame has one) | 3847.7 | 4201.0 | 5565.5 | 216 |
| sah_b | n32 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 104.3 | 574.5 | 618.5 | 216 |
| sah_b | n32 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 85.9 | 535.5 | 626.3 | 4320 |
| sah_b | n32 | 64 x 64 grid | box tests per ray (count) | 4.66 | 22.73 | 23.21 | |
| sah_b | n32 | 64 x 64 grid | triangle tests per ray (count) | 0.93 | 5.38 | 5.55 | |
| sah_b | n32 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 56.5 | | | |
| sah_b | n32 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 13.0 | | | |
| sah_b | n32 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 16.7 | 0.00 | | 1 trees |
| pick | n64 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 42.5 | 49.4 | 50.0 | 2 |
| pick | n64 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 156.7 | 757.8 | 945.2 | 720 |
| pick | n64 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.7 | 9.4 | 720 |
| pick | n64 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.2 | 0.3 | 0.5 | 36 |
| pick | n64 | 1920 x 1080 | picture read-back (no timed frame has one) | 3895.5 | 4286.1 | 5190.5 | 36 |
| pick | n64 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 137.6 | 610.4 | 628.4 | 36 |
| pick | n64 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 192.0 | 801.8 | 1054.4 | 720 |
| pick | n64 | 64 x 64 grid | box tests per ray (count) | 5.21 | 20.68 | 21.14 | |
| pick | n64 | 64 x 64 grid | triangle tests per ray (count) | 0.91 | 5.14 | 5.44 | |
| pick | n64 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 75.6 | | | |
| pick | n64 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 19.1 | | | |
| pick | n64 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 17.5 | 0.10 | | 2 trees |
| plain | n64 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 50.2 | 50.2 | 50.2 | 1 |
| plain | n64 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 157.7 | 759.9 | 945.2 | 720 |
| plain | n64 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.7 | 9.3 | 720 |
| plain | n64 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.3 | 0.6 | 36 |
| plain | n64 | 1920 x 1080 | picture read-back (no timed frame has one) | 3888.3 | 4493.1 | 5614.9 | 36 |
| plain | n64 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 138.4 | 610.7 | 631.8 | 36 |
| plain | n64 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 194.4 | 793.1 | 896.5 | 720 |
| plain | n64 | 64 x 64 grid | box tests per ray (count) | 5.23 | 20.85 | 21.26 | |
| plain | n64 | 64 x 64 grid | triangle tests per ray (count) | 0.91 | 5.14 | 5.44 | |
| plain | n64 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 76.0 | | | |
| plain | n64 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 19.3 | | | |
| plain | n64 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 17.5 | 0.10 | | 1 trees |
| sah | n64 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 49.4 | 49.4 | 49.4 | 1 |
| sah | n64 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 162.3 | 805.9 | 1023.8 | 720 |
| sah | n64 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.7 | 9.4 | 720 |
| sah | n64 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.3 | 0.6 | 36 |
| sah | n64 | 1920 x 1080 | picture read-back (no timed frame has one) | 3874.0 | 4175.9 | 4386.8 | 36 |
| sah | n64 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 158.6 | 745.2 | 755.0 | 36 |
| sah | n64 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 189.9 | 764.9 | 895.9 | 720 |
| sah | n64 | 64 x 64 grid | box tests per ray (count) | 5.36 | 22.45 | 22.72 | |
| sah | n64 | 64 x 64 grid | triangle tests per ray (count) | 0.97 | 5.69 | 6.10 | |
| sah | n64 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 78.3 | | | |
| sah | n64 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 3.7 | | | |
| sah | n64 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 17.5 | 0.11 | | 1 trees |
| sah_b | n64 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 36.7 | 36.7 | 36.7 | 1 |
| sah_b | n64 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 163.3 | 805.9 | 1023.0 | 720 |
| sah_b | n64 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.7 | 9.4 | 720 |
| sah_b | n64 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.3 | 0.4 | 36 |
| sah_b | n64 | 1920 x 1080 | picture read-back (no timed frame has one) | 3876.4 | 4041.8 | 5116.2 | 36 |
| sah_b | n64 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 142.7 | 656.2 | 682.4 | 36 |
| sah_b | n64 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 190.2 | 763.7 | 951.3 | 720 |
| sah_b | n64 | 64 x 64 grid | box tests per ray (count) | 5.36 | 22.45 | 22.72 | |
| sah_b | n64 | 64 x 64 grid | triangle tests per ray (count) | 0.97 | 5.69 | 6.10 | |
| sah_b | n64 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 78.8 | | | |
| sah_b | n64 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 20.7 | | | |
| sah_b | n64 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 17.5 | 0.00 | | 1 trees |
| pick | wide4 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 42.1 | 45.1 | 45.3 | 2 |
| pick | wide4 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 175.1 | 694.3 | 858.1 | 720 |
| pick | wide4 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.8 | 9.5 | 720 |
| pick | wide4 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.3 | 0.8 | 36 |
| pick | wide4 | 1920 x 1080 | picture read-back (no timed frame has one) | 3908.0 | 4211.1 | 5127.6 | 36 |
| pick | wide4 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 159.4 | 559.1 | 573.2 | 36 |
| pick | wide4 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 190.4 | 802.7 | 977.8 | 720 |
| pick | wide4 | 64 x 64 grid | box tests per ray (count) | 6.72 | 20.04 | 20.36 | |
| pick | wide4 | 64 x 64 grid | triangle tests per ray (count) | 0.91 | 5.11 | 5.34 | |
| pick | wide4 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 84.4 | | | |
| pick | wide4 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 15.7 | | | |
| pick | wide4 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 17.0 | 0.10 | | 2 trees |
| plain | wide4 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 45.4 | 45.4 | 45.4 | 1 |
| plain | wide4 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 176.1 | 693.2 | 859.1 | 720 |
| plain | wide4 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.8 | 9.4 | 720 |
| plain | wide4 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.2 | 0.2 | 36 |
| plain | wide4 | 1920 x 1080 | picture read-back (no timed frame has one) | 3875.3 | 4071.8 | 4240.7 | 36 |
| plain | wide4 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 160.1 | 555.7 | 572.7 | 36 |
| plain | wide4 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 187.8 | 810.0 | 1059.5 | 720 |
| plain | wide4 | 64 x 64 grid | box tests per ray (count) | 6.72 | 20.04 | 20.36 | |
| plain | wide4 | 64 x 64 grid | triangle tests per ray (count) | 0.91 | 5.11 | 5.34 | |
| plain | wide4 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 84.9 | | | |
| plain | wide4 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 16.1 | | | |
| plain | wide4 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 17.0 | 0.10 | | 1 trees |
| sah | wide4 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 240.9 | 240.9 | 240.9 | 1 |
| sah | wide4 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 178.2 | 730.1 | 920.4 | 720 |
| sah | wide4 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.7 | 9.3 | 720 |
| sah | wide4 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.2 | 0.5 | 36 |
| sah | wide4 | 1920 x 1080 | picture read-back (no timed frame has one) | 3894.8 | 4520.8 | 6007.0 | 36 |
| sah | wide4 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 163.2 | 611.8 | 629.9 | 36 |
| sah | wide4 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 186.4 | 799.9 | 969.8 | 720 |
| sah | wide4 | 64 x 64 grid | box tests per ray (count) | 6.82 | 21.18 | 21.48 | |
| sah | wide4 | 64 x 64 grid | triangle tests per ray (count) | 0.97 | 5.64 | 5.92 | |
| sah | wide4 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 85.9 | | | |
| sah | wide4 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 15.0 | | | |
| sah | wide4 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 17.5 | 0.11 | | 1 trees |
| sah_b | wide4 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 43.0 | 43.0 | 43.0 | 1 |
| sah_b | wide4 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 181.8 | 729.1 | 919.6 | 720 |
| sah_b | wide4 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.8 | 9.4 | 720 |
| sah_b | wide4 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.3 | 0.4 | 36 |
| sah_b | wide4 | 1920 x 1080 | picture read-back (no timed frame has one) | 3898.9 | 4417.2 | 5775.5 | 36 |
| sah_b | wide4 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 162.9 | 595.4 | 614.3 | 36 |
| sah_b | wide4 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 187.7 | 801.0 | 887.9 | 720 |
| sah_b | wide4 | 64 x 64 grid | box tests per ray (count) | 6.82 | 21.18 | 21.48 | |
| sah_b | wide4 | 64 x 64 grid | triangle tests per ray (count) | 0.97 | 5.64 | 5.92 | |
| sah_b | wide4 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 87.7 | | | |
| sah_b | wide4 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 18.9 | | | |
| sah_b | wide4 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 17.5 | 0.00 | | 1 trees |

### Cost breakdown: root/suzane_lvl_1

Microseconds. No timed frame has a read-back, a barrier or a sync inside it; the barrier, read-back and back-to-back rows are separate samples taken after the timed rounds. Test counts come from the counting build (never timed), on the winners' 64 x 64 ray grid.

| arm | layout | size | stage | p50 | p95 | p99 | samples |
|---|---|---|---|---:|---:|---:|---:|
| pick | n32 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 77.2 | 443.7 | 768.7 | 12 |
| pick | n32 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 151.6 | 686.1 | 785.0 | 4320 |
| pick | n32 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.6 | 0.9 | 4320 |
| pick | n32 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.2 | 0.3 | 216 |
| pick | n32 | 1920 x 1080 | picture read-back (no timed frame has one) | 3852.4 | 4016.7 | 5610.5 | 216 |
| pick | n32 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 110.8 | 606.9 | 693.3 | 216 |
| pick | n32 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 129.2 | 667.2 | 808.0 | 4320 |
| pick | n32 | 64 x 64 grid | box tests per ray (count) | 4.17 | 25.58 | 27.92 | |
| pick | n32 | 64 x 64 grid | triangle tests per ray (count) | 0.56 | 5.93 | 6.23 | |
| pick | n32 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 73.1 | | | |
| pick | n32 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 40.8 | | | |
| pick | n32 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 95.0 | 0.14 | | 12 trees |
| plain | n32 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 87.9 | 87.9 | 87.9 | 1 |
| plain | n32 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 151.6 | 693.2 | 821.1 | 4320 |
| plain | n32 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.6 | 0.9 | 4320 |
| plain | n32 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.2 | 0.2 | 216 |
| plain | n32 | 1920 x 1080 | picture read-back (no timed frame has one) | 3852.3 | 4206.4 | 5524.7 | 216 |
| plain | n32 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 110.4 | 606.9 | 712.5 | 216 |
| plain | n32 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 130.6 | 681.5 | 827.1 | 4320 |
| plain | n32 | 64 x 64 grid | box tests per ray (count) | 4.17 | 26.58 | 28.89 | |
| plain | n32 | 64 x 64 grid | triangle tests per ray (count) | 0.56 | 5.75 | 6.10 | |
| plain | n32 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 73.1 | | | |
| plain | n32 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 41.2 | | | |
| plain | n32 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 94.8 | 0.19 | | 1 trees |
| sah | n32 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 272.4 | 272.4 | 272.4 | 1 |
| sah | n32 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 157.7 | 721.9 | 837.2 | 4320 |
| sah | n32 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.6 | 0.9 | 4320 |
| sah | n32 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.3 | 0.5 | 216 |
| sah | n32 | 1920 x 1080 | picture read-back (no timed frame has one) | 3862.7 | 4097.7 | 4379.4 | 216 |
| sah | n32 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 114.6 | 701.3 | 821.2 | 216 |
| sah | n32 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 121.5 | 591.6 | 750.2 | 4320 |
| sah | n32 | 64 x 64 grid | box tests per ray (count) | 4.30 | 27.77 | 30.66 | |
| sah | n32 | 64 x 64 grid | triangle tests per ray (count) | 0.58 | 5.89 | 6.18 | |
| sah | n32 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 76.0 | | | |
| sah | n32 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 43.1 | | | |
| sah | n32 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 94.9 | 0.18 | | 1 trees |
| sah_b | n32 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 85.4 | 85.4 | 85.4 | 1 |
| sah_b | n32 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 157.7 | 720.9 | 847.6 | 4320 |
| sah_b | n32 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.6 | 0.9 | 4320 |
| sah_b | n32 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.2 | 0.3 | 216 |
| sah_b | n32 | 1920 x 1080 | picture read-back (no timed frame has one) | 3860.9 | 4190.6 | 5620.1 | 216 |
| sah_b | n32 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 113.0 | 695.8 | 792.3 | 216 |
| sah_b | n32 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 120.6 | 630.3 | 772.5 | 4320 |
| sah_b | n32 | 64 x 64 grid | box tests per ray (count) | 4.30 | 27.77 | 30.66 | |
| sah_b | n32 | 64 x 64 grid | triangle tests per ray (count) | 0.58 | 5.89 | 6.18 | |
| sah_b | n32 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 76.0 | | | |
| sah_b | n32 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 44.7 | | | |
| sah_b | n32 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 94.9 | 0.01 | | 1 trees |
| pick | n64 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 79.0 | 209.2 | 247.5 | 7 |
| pick | n64 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 235.0 | 876.6 | 1100.0 | 720 |
| pick | n64 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.8 | 9.4 | 720 |
| pick | n64 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.2 | 0.2 | 36 |
| pick | n64 | 1920 x 1080 | picture read-back (no timed frame has one) | 3853.7 | 4526.4 | 5576.3 | 36 |
| pick | n64 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 162.9 | 685.2 | 835.0 | 36 |
| pick | n64 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 268.2 | 908.2 | 1127.1 | 720 |
| pick | n64 | 64 x 64 grid | box tests per ray (count) | 4.99 | 25.05 | 26.77 | |
| pick | n64 | 64 x 64 grid | triangle tests per ray (count) | 0.61 | 5.88 | 6.38 | |
| pick | n64 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 113.3 | | | |
| pick | n64 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 72.1 | | | |
| pick | n64 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 99.9 | 0.18 | | 7 trees |
| plain | n64 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 97.4 | 97.4 | 97.4 | 1 |
| plain | n64 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 233.0 | 884.7 | 1113.7 | 720 |
| plain | n64 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.8 | 9.5 | 720 |
| plain | n64 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.2 | 0.3 | 36 |
| plain | n64 | 1920 x 1080 | picture read-back (no timed frame has one) | 3850.6 | 4013.8 | 5079.6 | 36 |
| plain | n64 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 161.8 | 717.6 | 850.6 | 36 |
| plain | n64 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 270.4 | 901.8 | 1123.6 | 720 |
| plain | n64 | 64 x 64 grid | box tests per ray (count) | 5.01 | 25.74 | 28.57 | |
| plain | n64 | 64 x 64 grid | triangle tests per ray (count) | 0.61 | 5.94 | 6.14 | |
| plain | n64 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 112.3 | | | |
| plain | n64 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 71.2 | | | |
| plain | n64 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 99.8 | 0.18 | | 1 trees |
| sah | n64 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 868.6 | 868.6 | 868.6 | 1 |
| sah | n64 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 242.7 | 938.1 | 1173.1 | 720 |
| sah | n64 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.8 | 9.4 | 720 |
| sah | n64 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.2 | 0.2 | 36 |
| sah | n64 | 1920 x 1080 | picture read-back (no timed frame has one) | 3861.8 | 5124.9 | 6684.5 | 36 |
| sah | n64 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 171.6 | 850.7 | 985.4 | 36 |
| sah | n64 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 268.8 | 879.4 | 1052.8 | 720 |
| sah | n64 | 64 x 64 grid | box tests per ray (count) | 5.21 | 27.14 | 30.19 | |
| sah | n64 | 64 x 64 grid | triangle tests per ray (count) | 0.63 | 6.15 | 6.34 | |
| sah | n64 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 117.0 | | | |
| sah | n64 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 71.1 | | | |
| sah | n64 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 99.8 | 0.18 | | 1 trees |
| sah_b | n64 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 96.7 | 96.7 | 96.7 | 1 |
| sah_b | n64 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 242.2 | 934.9 | 1183.0 | 720 |
| sah_b | n64 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.8 | 9.4 | 720 |
| sah_b | n64 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.2 | 0.3 | 36 |
| sah_b | n64 | 1920 x 1080 | picture read-back (no timed frame has one) | 3848.6 | 4054.3 | 4296.2 | 36 |
| sah_b | n64 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 168.0 | 754.0 | 894.7 | 36 |
| sah_b | n64 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 268.9 | 856.3 | 969.8 | 720 |
| sah_b | n64 | 64 x 64 grid | box tests per ray (count) | 5.21 | 27.14 | 30.19 | |
| sah_b | n64 | 64 x 64 grid | triangle tests per ray (count) | 0.63 | 6.15 | 6.34 | |
| sah_b | n64 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 116.8 | | | |
| sah_b | n64 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 74.2 | | | |
| sah_b | n64 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 99.8 | 0.04 | | 1 trees |
| pick | wide4 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 81.7 | 602.6 | 628.9 | 7 |
| pick | wide4 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 231.4 | 785.4 | 1025.3 | 720 |
| pick | wide4 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.7 | 9.4 | 720 |
| pick | wide4 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.2 | 0.4 | 36 |
| pick | wide4 | 1920 x 1080 | picture read-back (no timed frame has one) | 3843.9 | 4166.4 | 5123.7 | 36 |
| pick | wide4 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 177.5 | 642.9 | 768.7 | 36 |
| pick | wide4 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 269.1 | 934.3 | 1129.5 | 720 |
| pick | wide4 | 64 x 64 grid | box tests per ray (count) | 6.59 | 23.40 | 26.74 | |
| pick | wide4 | 64 x 64 grid | triangle tests per ray (count) | 0.60 | 5.82 | 6.34 | |
| pick | wide4 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 111.6 | | | |
| pick | wide4 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 54.0 | | | |
| pick | wide4 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 97.6 | 0.18 | | 7 trees |
| plain | wide4 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 635.5 | 635.5 | 635.5 | 1 |
| plain | wide4 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 232.4 | 794.6 | 1016.6 | 720 |
| plain | wide4 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.8 | 9.5 | 720 |
| plain | wide4 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.2 | 0.2 | 36 |
| plain | wide4 | 1920 x 1080 | picture read-back (no timed frame has one) | 3851.6 | 4021.6 | 5054.8 | 36 |
| plain | wide4 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 174.3 | 629.4 | 761.0 | 36 |
| plain | wide4 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 270.6 | 934.4 | 1151.7 | 720 |
| plain | wide4 | 64 x 64 grid | box tests per ray (count) | 6.59 | 23.93 | 27.82 | |
| plain | wide4 | 64 x 64 grid | triangle tests per ray (count) | 0.60 | 5.95 | 6.05 | |
| plain | wide4 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 112.1 | | | |
| plain | wide4 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 58.1 | | | |
| plain | wide4 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 97.8 | 0.18 | | 1 trees |
| sah | wide4 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 301.7 | 301.7 | 301.7 | 1 |
| sah | wide4 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 251.9 | 820.3 | 1039.0 | 720 |
| sah | wide4 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.8 | 9.4 | 720 |
| sah | wide4 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.2 | 0.5 | 36 |
| sah | wide4 | 1920 x 1080 | picture read-back (no timed frame has one) | 3866.5 | 4062.1 | 5159.2 | 36 |
| sah | wide4 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 181.8 | 667.3 | 815.5 | 36 |
| sah | wide4 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 266.8 | 909.1 | 1043.2 | 720 |
| sah | wide4 | 64 x 64 grid | box tests per ray (count) | 6.68 | 24.31 | 28.37 | |
| sah | wide4 | 64 x 64 grid | triangle tests per ray (count) | 0.63 | 6.12 | 6.33 | |
| sah | wide4 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 121.5 | | | |
| sah | wide4 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 70.1 | | | |
| sah | wide4 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 95.8 | 0.18 | | 1 trees |
| sah_b | wide4 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 84.5 | 84.5 | 84.5 | 1 |
| sah_b | wide4 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 250.9 | 819.3 | 1036.9 | 720 |
| sah_b | wide4 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.8 | 9.3 | 720 |
| sah_b | wide4 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.2 | 0.2 | 36 |
| sah_b | wide4 | 1920 x 1080 | picture read-back (no timed frame has one) | 3856.1 | 4588.5 | 5647.8 | 36 |
| sah_b | wide4 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 182.0 | 656.1 | 785.1 | 36 |
| sah_b | wide4 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 263.6 | 937.1 | 1129.2 | 720 |
| sah_b | wide4 | 64 x 64 grid | box tests per ray (count) | 6.68 | 24.31 | 28.37 | |
| sah_b | wide4 | 64 x 64 grid | triangle tests per ray (count) | 0.63 | 6.12 | 6.33 | |
| sah_b | wide4 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 121.0 | | | |
| sah_b | wide4 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 68.9 | | | |
| sah_b | wide4 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 95.8 | 0.04 | | 1 trees |

### Cost breakdown: classifier/bunny

Microseconds. No timed frame has a read-back, a barrier or a sync inside it; the barrier, read-back and back-to-back rows are separate samples taken after the timed rounds. Test counts come from the counting build (never timed), on the winners' 64 x 64 ray grid.

| arm | layout | size | stage | p50 | p95 | p99 | samples |
|---|---|---|---|---:|---:|---:|---:|
| classifier | n32 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 90.1 | 578.0 | 965.8 | 17 |
| classifier | n32 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 183.8 | 805.9 | 870.8 | 4320 |
| classifier | n32 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.6 | 0.9 | 4320 |
| classifier | n32 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.2 | 0.3 | 216 |
| classifier | n32 | 1920 x 1080 | picture read-back (no timed frame has one) | 3854.2 | 4159.6 | 5594.4 | 216 |
| classifier | n32 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 133.1 | 704.2 | 754.5 | 216 |
| classifier | n32 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 152.4 | 753.0 | 882.3 | 4320 |
| classifier | n32 | 64 x 64 grid | box tests per ray (count) | 4.77 | 31.82 | 33.41 | |
| classifier | n32 | 64 x 64 grid | triangle tests per ray (count) | 0.59 | 5.60 | 5.83 | |
| classifier | n32 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 88.6 | | | |
| classifier | n32 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 50.7 | | | |
| classifier | n32 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 122.2 | 0.17 | | 17 trees |
| constant | n32 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 86.9 | 86.9 | 86.9 | 1 |
| constant | n32 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 184.3 | 807.0 | 876.3 | 4320 |
| constant | n32 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.6 | 0.9 | 4320 |
| constant | n32 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.2 | 0.3 | 216 |
| constant | n32 | 1920 x 1080 | picture read-back (no timed frame has one) | 3849.6 | 4149.0 | 5539.3 | 216 |
| constant | n32 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 138.0 | 705.6 | 759.3 | 216 |
| constant | n32 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 151.0 | 739.5 | 878.1 | 4320 |
| constant | n32 | 64 x 64 grid | box tests per ray (count) | 4.83 | 32.21 | 33.41 | |
| constant | n32 | 64 x 64 grid | triangle tests per ray (count) | 0.60 | 5.47 | 5.82 | |
| constant | n32 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 88.9 | | | |
| constant | n32 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 46.3 | | | |
| constant | n32 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 121.7 | 0.17 | | 1 trees |
| sah | n32 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 456.1 | 456.1 | 456.1 | 1 |
| sah | n32 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 183.3 | 804.9 | 883.5 | 4320 |
| sah | n32 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.6 | 0.9 | 4320 |
| sah | n32 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.3 | 0.7 | 216 |
| sah | n32 | 1920 x 1080 | picture read-back (no timed frame has one) | 3867.3 | 4167.1 | 5535.6 | 216 |
| sah | n32 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 135.5 | 778.8 | 836.4 | 216 |
| sah | n32 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 144.8 | 610.6 | 869.3 | 4320 |
| sah | n32 | 64 x 64 grid | box tests per ray (count) | 4.82 | 32.28 | 33.30 | |
| sah | n32 | 64 x 64 grid | triangle tests per ray (count) | 0.59 | 5.50 | 5.85 | |
| sah | n32 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 88.4 | | | |
| sah | n32 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 47.8 | | | |
| sah | n32 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 121.4 | 0.20 | | 1 trees |
| sah_b | n32 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 104.1 | 104.1 | 104.1 | 1 |
| sah_b | n32 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 185.9 | 805.9 | 884.5 | 4320 |
| sah_b | n32 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.6 | 0.9 | 4320 |
| sah_b | n32 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.2 | 0.3 | 216 |
| sah_b | n32 | 1920 x 1080 | picture read-back (no timed frame has one) | 3857.9 | 4180.8 | 5580.3 | 216 |
| sah_b | n32 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 135.6 | 746.3 | 805.6 | 216 |
| sah_b | n32 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 144.9 | 622.2 | 873.3 | 4320 |
| sah_b | n32 | 64 x 64 grid | box tests per ray (count) | 4.82 | 32.28 | 33.30 | |
| sah_b | n32 | 64 x 64 grid | triangle tests per ray (count) | 0.59 | 5.50 | 5.85 | |
| sah_b | n32 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 89.6 | | | |
| sah_b | n32 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 50.2 | | | |
| sah_b | n32 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 121.4 | 0.04 | | 1 trees |
| classifier | n64 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 98.8 | 492.9 | 513.1 | 7 |
| classifier | n64 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 269.8 | 1104.8 | 1272.4 | 720 |
| classifier | n64 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.7 | 9.7 | 720 |
| classifier | n64 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.3 | 0.4 | 36 |
| classifier | n64 | 1920 x 1080 | picture read-back (no timed frame has one) | 3861.7 | 4171.0 | 5130.5 | 36 |
| classifier | n64 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 199.3 | 903.5 | 921.1 | 36 |
| classifier | n64 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 268.1 | 1036.3 | 1173.5 | 720 |
| classifier | n64 | 64 x 64 grid | box tests per ray (count) | 5.80 | 30.85 | 31.62 | |
| classifier | n64 | 64 x 64 grid | triangle tests per ray (count) | 0.68 | 5.77 | 5.85 | |
| classifier | n64 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 130.1 | | | |
| classifier | n64 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 70.5 | | | |
| classifier | n64 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 128.4 | 0.20 | | 7 trees |
| constant | n64 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 87.2 | 87.2 | 87.2 | 1 |
| constant | n64 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 265.2 | 1104.0 | 1263.2 | 720 |
| constant | n64 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.7 | 9.6 | 720 |
| constant | n64 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.3 | 0.3 | 36 |
| constant | n64 | 1920 x 1080 | picture read-back (no timed frame has one) | 3837.8 | 4103.8 | 5168.9 | 36 |
| constant | n64 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 196.7 | 894.3 | 915.4 | 36 |
| constant | n64 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 269.4 | 1026.8 | 1297.0 | 720 |
| constant | n64 | 64 x 64 grid | box tests per ray (count) | 5.79 | 30.64 | 32.01 | |
| constant | n64 | 64 x 64 grid | triangle tests per ray (count) | 0.67 | 5.58 | 5.68 | |
| constant | n64 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 127.9 | | | |
| constant | n64 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 68.5 | | | |
| constant | n64 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 128.1 | 0.20 | | 1 trees |
| sah | n64 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 113.4 | 113.4 | 113.4 | 1 |
| sah | n64 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 265.7 | 1101.9 | 1275.5 | 720 |
| sah | n64 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.7 | 9.8 | 720 |
| sah | n64 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.2 | 0.3 | 36 |
| sah | n64 | 1920 x 1080 | picture read-back (no timed frame has one) | 3841.5 | 4021.3 | 5032.4 | 36 |
| sah | n64 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 205.9 | 1024.4 | 1055.3 | 36 |
| sah | n64 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 266.6 | 1043.7 | 1187.0 | 720 |
| sah | n64 | 64 x 64 grid | box tests per ray (count) | 5.82 | 30.71 | 31.99 | |
| sah | n64 | 64 x 64 grid | triangle tests per ray (count) | 0.67 | 5.60 | 5.69 | |
| sah | n64 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 128.1 | | | |
| sah | n64 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 59.8 | | | |
| sah | n64 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 127.8 | 0.23 | | 1 trees |
| sah_b | n64 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 112.2 | 112.2 | 112.2 | 1 |
| sah_b | n64 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 270.8 | 1101.9 | 1272.6 | 720 |
| sah_b | n64 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.7 | 9.6 | 720 |
| sah_b | n64 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.2 | 0.2 | 36 |
| sah_b | n64 | 1920 x 1080 | picture read-back (no timed frame has one) | 3837.3 | 3963.5 | 4005.3 | 36 |
| sah_b | n64 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 199.7 | 891.3 | 910.3 | 36 |
| sah_b | n64 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 267.0 | 1030.0 | 1184.7 | 720 |
| sah_b | n64 | 64 x 64 grid | box tests per ray (count) | 5.82 | 30.71 | 31.99 | |
| sah_b | n64 | 64 x 64 grid | triangle tests per ray (count) | 0.67 | 5.60 | 5.69 | |
| sah_b | n64 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 130.6 | | | |
| sah_b | n64 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 71.2 | | | |
| sah_b | n64 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 127.8 | 0.05 | | 1 trees |
| classifier | wide4 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 90.9 | 293.0 | 359.5 | 7 |
| classifier | wide4 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 259.6 | 999.5 | 1155.1 | 720 |
| classifier | wide4 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.8 | 9.8 | 720 |
| classifier | wide4 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.2 | 0.4 | 36 |
| classifier | wide4 | 1920 x 1080 | picture read-back (no timed frame has one) | 3841.5 | 3990.2 | 5062.9 | 36 |
| classifier | wide4 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 214.1 | 805.7 | 825.2 | 36 |
| classifier | wide4 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 268.1 | 1042.7 | 1183.2 | 720 |
| classifier | wide4 | 64 x 64 grid | box tests per ray (count) | 7.38 | 29.47 | 30.97 | |
| classifier | wide4 | 64 x 64 grid | triangle tests per ray (count) | 0.67 | 5.67 | 5.76 | |
| classifier | wide4 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 125.2 | | | |
| classifier | wide4 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 45.5 | | | |
| classifier | wide4 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 126.9 | 0.20 | | 7 trees |
| constant | wide4 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 376.1 | 376.1 | 376.1 | 1 |
| constant | wide4 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 263.2 | 993.3 | 1142.6 | 720 |
| constant | wide4 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.7 | 9.5 | 720 |
| constant | wide4 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.2 | 0.4 | 36 |
| constant | wide4 | 1920 x 1080 | picture read-back (no timed frame has one) | 3826.2 | 4465.8 | 6282.9 | 36 |
| constant | wide4 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 215.9 | 807.0 | 827.6 | 36 |
| constant | wide4 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 269.3 | 1056.2 | 1186.5 | 720 |
| constant | wide4 | 64 x 64 grid | box tests per ray (count) | 7.37 | 29.78 | 31.03 | |
| constant | wide4 | 64 x 64 grid | triangle tests per ray (count) | 0.66 | 5.54 | 5.62 | |
| constant | wide4 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 126.9 | | | |
| constant | wide4 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 47.3 | | | |
| constant | wide4 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 127.3 | 0.20 | | 1 trees |
| sah | wide4 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 329.4 | 329.4 | 329.4 | 1 |
| sah | wide4 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 266.2 | 993.5 | 1145.9 | 720 |
| sah | wide4 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.8 | 9.8 | 720 |
| sah | wide4 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.2 | 0.3 | 36 |
| sah | wide4 | 1920 x 1080 | picture read-back (no timed frame has one) | 3863.4 | 4046.7 | 5076.0 | 36 |
| sah | wide4 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 212.5 | 808.7 | 822.0 | 36 |
| sah | wide4 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 269.9 | 1087.2 | 1265.1 | 720 |
| sah | wide4 | 64 x 64 grid | box tests per ray (count) | 7.39 | 29.85 | 31.04 | |
| sah | wide4 | 64 x 64 grid | triangle tests per ray (count) | 0.67 | 5.56 | 5.62 | |
| sah | wide4 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 128.4 | | | |
| sah | wide4 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 53.7 | | | |
| sah | wide4 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 126.9 | 0.23 | | 1 trees |
| sah_b | wide4 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 97.6 | 97.6 | 97.6 | 1 |
| sah_b | wide4 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 267.8 | 994.4 | 1143.8 | 720 |
| sah_b | wide4 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.8 | 9.6 | 720 |
| sah_b | wide4 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.2 | 0.3 | 36 |
| sah_b | wide4 | 1920 x 1080 | picture read-back (no timed frame has one) | 3834.2 | 4662.2 | 5566.2 | 36 |
| sah_b | wide4 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 212.5 | 811.7 | 824.7 | 36 |
| sah_b | wide4 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 268.6 | 1018.0 | 1278.8 | 720 |
| sah_b | wide4 | 64 x 64 grid | box tests per ray (count) | 7.39 | 29.85 | 31.04 | |
| sah_b | wide4 | 64 x 64 grid | triangle tests per ray (count) | 0.67 | 5.56 | 5.62 | |
| sah_b | wide4 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 129.1 | | | |
| sah_b | wide4 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 55.3 | | | |
| sah_b | wide4 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 126.9 | 0.05 | | 1 trees |

### Cost breakdown: hybrid61/bunny

Microseconds. No timed frame has a read-back, a barrier or a sync inside it; the barrier, read-back and back-to-back rows are separate samples taken after the timed rounds. Test counts come from the counting build (never timed), on the winners' 64 x 64 ray grid.

| arm | layout | size | stage | p50 | p95 | p99 | samples |
|---|---|---|---|---:|---:|---:|---:|
| h0 | n32 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 83.2 | 98.9 | 126.5 | 216 |
| h0 | n32 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 229.4 | 255.0 | 268.3 | 4320 |
| h0 | n32 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.6 | 0.9 | 4320 |
| h0 | n32 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.2 | 0.2 | 216 |
| h0 | n32 | 1920 x 1080 | picture read-back (no timed frame has one) | 3843.3 | 4026.6 | 5523.8 | 216 |
| h0 | n32 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 194.0 | 216.5 | 227.5 | 216 |
| h0 | n32 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 182.2 | 289.7 | 403.6 | 4320 |
| h0 | n32 | 64 x 64 grid | box tests per ray (count) | 8.50 | 9.46 | 9.80 | |
| h0 | n32 | 64 x 64 grid | triangle tests per ray (count) | 1.19 | 1.40 | 1.45 | |
| h0 | n32 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 110.6 | | | |
| h0 | n32 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 35.3 | | | |
| h0 | n32 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 122.2 | 0.17 | | 216 trees |
| h1 | n32 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 82.2 | 101.3 | 177.7 | 216 |
| h1 | n32 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 228.4 | 256.1 | 267.3 | 4320 |
| h1 | n32 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.6 | 0.9 | 4320 |
| h1 | n32 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.2 | 0.3 | 216 |
| h1 | n32 | 1920 x 1080 | picture read-back (no timed frame has one) | 3844.4 | 4064.5 | 5532.9 | 216 |
| h1 | n32 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 194.0 | 215.4 | 226.9 | 216 |
| h1 | n32 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 178.6 | 290.7 | 416.5 | 4320 |
| h1 | n32 | 64 x 64 grid | box tests per ray (count) | 8.40 | 9.39 | 9.79 | |
| h1 | n32 | 64 x 64 grid | triangle tests per ray (count) | 1.19 | 1.41 | 1.45 | |
| h1 | n32 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 110.1 | | | |
| h1 | n32 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 34.3 | | | |
| h1 | n32 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 122.4 | 0.17 | | 216 trees |
| heuristic | n32 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 249.3 | 776.0 | 878.5 | 216 |
| heuristic | n32 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 229.4 | 256.0 | 268.3 | 4320 |
| heuristic | n32 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.6 | 0.9 | 4320 |
| heuristic | n32 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.2 | 0.2 | 216 |
| heuristic | n32 | 1920 x 1080 | picture read-back (no timed frame has one) | 3848.1 | 4206.5 | 5666.8 | 216 |
| heuristic | n32 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 194.9 | 217.4 | 228.4 | 216 |
| heuristic | n32 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 183.1 | 289.6 | 440.0 | 4320 |
| heuristic | n32 | 64 x 64 grid | box tests per ray (count) | 8.61 | 9.57 | 9.90 | |
| heuristic | n32 | 64 x 64 grid | triangle tests per ray (count) | 1.18 | 1.40 | 1.44 | |
| heuristic | n32 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 110.6 | | | |
| heuristic | n32 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 34.5 | | | |
| heuristic | n32 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 123.3 | 0.17 | | 216 trees |
| sah | n32 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 4161.9 | 4161.9 | 4161.9 | 1 |
| sah | n32 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 225.3 | 252.9 | 264.0 | 4320 |
| sah | n32 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.6 | 0.9 | 4320 |
| sah | n32 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.2 | 0.4 | 0.5 | 216 |
| sah | n32 | 1920 x 1080 | picture read-back (no timed frame has one) | 3855.5 | 4190.9 | 5506.3 | 216 |
| sah | n32 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 190.6 | 214.2 | 222.6 | 216 |
| sah | n32 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 163.7 | 289.0 | 410.8 | 4320 |
| sah | n32 | 64 x 64 grid | box tests per ray (count) | 8.31 | 9.26 | 9.57 | |
| sah | n32 | 64 x 64 grid | triangle tests per ray (count) | 1.17 | 1.40 | 1.45 | |
| sah | n32 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 108.6 | | | |
| sah | n32 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 34.7 | | | |
| sah | n32 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 121.4 | 0.22 | | 1 trees |
| sah_b | n32 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 155.3 | 155.3 | 155.3 | 1 |
| sah_b | n32 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 225.3 | 251.9 | 267.3 | 4320 |
| sah_b | n32 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.6 | 0.9 | 4320 |
| sah_b | n32 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.2 | 0.3 | 216 |
| sah_b | n32 | 1920 x 1080 | picture read-back (no timed frame has one) | 3836.6 | 4031.2 | 5528.5 | 216 |
| sah_b | n32 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 190.8 | 213.5 | 220.3 | 216 |
| sah_b | n32 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 162.4 | 289.9 | 409.6 | 4320 |
| sah_b | n32 | 64 x 64 grid | box tests per ray (count) | 8.31 | 9.26 | 9.57 | |
| sah_b | n32 | 64 x 64 grid | triangle tests per ray (count) | 1.17 | 1.40 | 1.45 | |
| sah_b | n32 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 108.6 | | | |
| sah_b | n32 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 34.4 | | | |
| sah_b | n32 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 121.4 | 0.03 | | 1 trees |
| h0 | n64 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 81.0 | 282.7 | 399.4 | 36 |
| h0 | n64 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 347.1 | 416.9 | 435.6 | 720 |
| h0 | n64 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.8 | 9.4 | 720 |
| h0 | n64 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.2 | 0.2 | 36 |
| h0 | n64 | 1920 x 1080 | picture read-back (no timed frame has one) | 3847.8 | 5615.8 | 5698.6 | 36 |
| h0 | n64 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 267.3 | 303.2 | 315.1 | 36 |
| h0 | n64 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 357.8 | 428.1 | 604.6 | 720 |
| h0 | n64 | 64 x 64 grid | box tests per ray (count) | 8.81 | 9.74 | 10.11 | |
| h0 | n64 | 64 x 64 grid | triangle tests per ray (count) | 1.19 | 1.45 | 1.49 | |
| h0 | n64 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 167.4 | | | |
| h0 | n64 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 79.9 | | | |
| h0 | n64 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 128.8 | 0.15 | | 36 trees |
| h1 | n64 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 87.8 | 544.6 | 615.5 | 36 |
| h1 | n64 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 349.2 | 387.1 | 405.5 | 720 |
| h1 | n64 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.8 | 9.3 | 720 |
| h1 | n64 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.2 | 0.2 | 36 |
| h1 | n64 | 1920 x 1080 | picture read-back (no timed frame has one) | 3835.4 | 4470.9 | 5634.4 | 36 |
| h1 | n64 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 268.5 | 300.3 | 303.1 | 36 |
| h1 | n64 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 360.9 | 427.5 | 546.6 | 720 |
| h1 | n64 | 64 x 64 grid | box tests per ray (count) | 8.64 | 9.69 | 9.97 | |
| h1 | n64 | 64 x 64 grid | triangle tests per ray (count) | 1.20 | 1.43 | 1.48 | |
| h1 | n64 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 168.4 | | | |
| h1 | n64 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 80.6 | | | |
| h1 | n64 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 128.8 | 0.14 | | 36 trees |
| heuristic | n64 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 82.2 | 419.6 | 881.5 | 36 |
| heuristic | n64 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 348.2 | 402.4 | 418.6 | 720 |
| heuristic | n64 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.8 | 9.4 | 720 |
| heuristic | n64 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.2 | 0.7 | 36 |
| heuristic | n64 | 1920 x 1080 | picture read-back (no timed frame has one) | 3842.1 | 3931.1 | 3986.7 | 36 |
| heuristic | n64 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 270.7 | 302.9 | 313.5 | 36 |
| heuristic | n64 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 360.4 | 428.9 | 628.2 | 720 |
| heuristic | n64 | 64 x 64 grid | box tests per ray (count) | 8.92 | 9.94 | 10.20 | |
| heuristic | n64 | 64 x 64 grid | triangle tests per ray (count) | 1.18 | 1.41 | 1.47 | |
| heuristic | n64 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 167.9 | | | |
| heuristic | n64 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 77.4 | | | |
| heuristic | n64 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 129.8 | 0.15 | | 36 trees |
| sah | n64 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 1177.1 | 1177.1 | 1177.1 | 1 |
| sah | n64 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 339.5 | 398.3 | 412.5 | 720 |
| sah | n64 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.8 | 9.4 | 720 |
| sah | n64 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.2 | 0.4 | 36 |
| sah | n64 | 1920 x 1080 | picture read-back (no timed frame has one) | 3847.7 | 4105.7 | 5153.1 | 36 |
| sah | n64 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 274.8 | 328.6 | 343.1 | 36 |
| sah | n64 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 357.8 | 428.2 | 563.8 | 720 |
| sah | n64 | 64 x 64 grid | box tests per ray (count) | 8.55 | 9.51 | 9.80 | |
| sah | n64 | 64 x 64 grid | triangle tests per ray (count) | 1.17 | 1.40 | 1.47 | |
| sah | n64 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 163.7 | | | |
| sah | n64 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 64.7 | | | |
| sah | n64 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 127.8 | 0.15 | | 1 trees |
| sah_b | n64 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 136.1 | 136.1 | 136.1 | 1 |
| sah_b | n64 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 338.9 | 398.3 | 409.6 | 720 |
| sah_b | n64 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.8 | 9.3 | 720 |
| sah_b | n64 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.3 | 0.3 | 36 |
| sah_b | n64 | 1920 x 1080 | picture read-back (no timed frame has one) | 3828.9 | 5554.9 | 5623.1 | 36 |
| sah_b | n64 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 259.5 | 292.3 | 302.7 | 36 |
| sah_b | n64 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 357.8 | 421.1 | 490.4 | 720 |
| sah_b | n64 | 64 x 64 grid | box tests per ray (count) | 8.55 | 9.51 | 9.80 | |
| sah_b | n64 | 64 x 64 grid | triangle tests per ray (count) | 1.17 | 1.40 | 1.47 | |
| sah_b | n64 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 163.5 | | | |
| sah_b | n64 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 79.4 | | | |
| sah_b | n64 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 127.8 | 0.01 | | 1 trees |
| h0 | wide4 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 79.7 | 333.8 | 373.0 | 36 |
| h0 | wide4 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 336.9 | 406.7 | 419.8 | 720 |
| h0 | wide4 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.7 | 9.3 | 720 |
| h0 | wide4 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.2 | 0.2 | 36 |
| h0 | wide4 | 1920 x 1080 | picture read-back (no timed frame has one) | 3859.2 | 4079.2 | 5954.5 | 36 |
| h0 | wide4 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 271.3 | 298.0 | 311.2 | 36 |
| h0 | wide4 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 357.2 | 430.3 | 475.8 | 720 |
| h0 | wide4 | 64 x 64 grid | box tests per ray (count) | 10.00 | 10.93 | 11.24 | |
| h0 | wide4 | 64 x 64 grid | triangle tests per ray (count) | 1.17 | 1.43 | 1.47 | |
| h0 | wide4 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 162.5 | | | |
| h0 | wide4 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 65.6 | | | |
| h0 | wide4 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 127.0 | 0.15 | | 36 trees |
| h1 | wide4 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 84.0 | 256.9 | 300.3 | 36 |
| h1 | wide4 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 339.5 | 374.8 | 401.4 | 720 |
| h1 | wide4 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.8 | 9.3 | 720 |
| h1 | wide4 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.2 | 0.2 | 36 |
| h1 | wide4 | 1920 x 1080 | picture read-back (no timed frame has one) | 3860.6 | 4249.1 | 6004.8 | 36 |
| h1 | wide4 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 270.1 | 295.0 | 303.0 | 36 |
| h1 | wide4 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 353.8 | 424.0 | 486.1 | 720 |
| h1 | wide4 | 64 x 64 grid | box tests per ray (count) | 9.92 | 10.91 | 11.17 | |
| h1 | wide4 | 64 x 64 grid | triangle tests per ray (count) | 1.19 | 1.41 | 1.46 | |
| h1 | wide4 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 163.7 | | | |
| h1 | wide4 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 69.4 | | | |
| h1 | wide4 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 127.3 | 0.14 | | 36 trees |
| heuristic | wide4 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 79.0 | 401.9 | 636.3 | 36 |
| heuristic | wide4 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 338.9 | 389.2 | 400.2 | 720 |
| heuristic | wide4 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.7 | 9.3 | 720 |
| heuristic | wide4 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.2 | 0.3 | 36 |
| heuristic | wide4 | 1920 x 1080 | picture read-back (no timed frame has one) | 3842.4 | 3959.3 | 4039.2 | 36 |
| heuristic | wide4 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 269.8 | 298.0 | 305.6 | 36 |
| heuristic | wide4 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 360.1 | 429.7 | 476.4 | 720 |
| heuristic | wide4 | 64 x 64 grid | box tests per ray (count) | 10.13 | 11.10 | 11.35 | |
| heuristic | wide4 | 64 x 64 grid | triangle tests per ray (count) | 1.16 | 1.39 | 1.46 | |
| heuristic | wide4 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 163.5 | | | |
| heuristic | wide4 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 69.2 | | | |
| heuristic | wide4 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 129.3 | 0.15 | | 36 trees |
| sah | wide4 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 1197.7 | 1197.7 | 1197.7 | 1 |
| sah | wide4 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 327.7 | 380.0 | 388.9 | 720 |
| sah | wide4 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.7 | 9.3 | 720 |
| sah | wide4 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.2 | 0.2 | 36 |
| sah | wide4 | 1920 x 1080 | picture read-back (no timed frame has one) | 3851.7 | 3929.3 | 3999.3 | 36 |
| sah | wide4 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 267.8 | 301.5 | 337.7 | 36 |
| sah | wide4 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 353.6 | 426.1 | 528.6 | 720 |
| sah | wide4 | 64 x 64 grid | box tests per ray (count) | 9.78 | 10.76 | 10.98 | |
| sah | wide4 | 64 x 64 grid | triangle tests per ray (count) | 1.16 | 1.40 | 1.46 | |
| sah | wide4 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 158.0 | | | |
| sah | wide4 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 59.9 | | | |
| sah | wide4 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 126.9 | 0.15 | | 1 trees |
| sah_b | wide4 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 194.9 | 194.9 | 194.9 | 1 |
| sah_b | wide4 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 326.7 | 379.9 | 388.9 | 720 |
| sah_b | wide4 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.8 | 9.3 | 720 |
| sah_b | wide4 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.2 | 0.6 | 36 |
| sah_b | wide4 | 1920 x 1080 | picture read-back (no timed frame has one) | 3844.4 | 3957.0 | 4041.9 | 36 |
| sah_b | wide4 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 263.7 | 293.6 | 300.2 | 36 |
| sah_b | wide4 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 356.9 | 429.2 | 545.2 | 720 |
| sah_b | wide4 | 64 x 64 grid | box tests per ray (count) | 9.78 | 10.76 | 10.98 | |
| sah_b | wide4 | 64 x 64 grid | triangle tests per ray (count) | 1.16 | 1.40 | 1.46 | |
| sah_b | wide4 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 157.5 | | | |
| sah_b | wide4 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 63.0 | | | |
| sah_b | wide4 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 126.9 | 0.01 | | 1 trees |

### Cost breakdown: hybrid47/bunny

Microseconds. No timed frame has a read-back, a barrier or a sync inside it; the barrier, read-back and back-to-back rows are separate samples taken after the timed rounds. Test counts come from the counting build (never timed), on the winners' 64 x 64 ray grid.

| arm | layout | size | stage | p50 | p95 | p99 | samples |
|---|---|---|---|---:|---:|---:|---:|
| h0 | n32 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 84.3 | 95.4 | 188.1 | 60 |
| h0 | n32 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 228.4 | 270.4 | 317.4 | 1200 |
| h0 | n32 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.6 | 9.1 | 1200 |
| h0 | n32 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.2 | 0.2 | 60 |
| h0 | n32 | 1920 x 1080 | picture read-back (no timed frame has one) | 3850.8 | 4063.4 | 5859.4 | 60 |
| h0 | n32 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 193.0 | 223.6 | 236.0 | 60 |
| h0 | n32 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 161.0 | 296.2 | 436.1 | 1200 |
| h0 | n32 | 64 x 64 grid | box tests per ray (count) | 8.45 | 9.53 | 9.84 | |
| h0 | n32 | 64 x 64 grid | triangle tests per ray (count) | 1.18 | 1.43 | 1.48 | |
| h0 | n32 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 110.1 | | | |
| h0 | n32 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 35.3 | | | |
| h0 | n32 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 122.4 | 0.16 | | 60 trees |
| h1 | n32 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 82.6 | 96.4 | 170.8 | 60 |
| h1 | n32 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 225.3 | 265.3 | 310.3 | 1200 |
| h1 | n32 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.6 | 8.9 | 1200 |
| h1 | n32 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.2 | 0.2 | 60 |
| h1 | n32 | 1920 x 1080 | picture read-back (no timed frame has one) | 3843.8 | 3963.1 | 4755.7 | 60 |
| h1 | n32 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 191.0 | 220.3 | 238.5 | 60 |
| h1 | n32 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 169.4 | 296.2 | 372.3 | 1200 |
| h1 | n32 | 64 x 64 grid | box tests per ray (count) | 8.27 | 9.50 | 9.82 | |
| h1 | n32 | 64 x 64 grid | triangle tests per ray (count) | 1.19 | 1.42 | 1.51 | |
| h1 | n32 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 108.6 | | | |
| h1 | n32 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 34.2 | | | |
| h1 | n32 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 122.1 | 0.16 | | 60 trees |
| heuristic | n32 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 230.3 | 796.4 | 924.0 | 60 |
| heuristic | n32 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 226.3 | 264.2 | 311.3 | 1200 |
| heuristic | n32 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.6 | 9.2 | 1200 |
| heuristic | n32 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.2 | 0.5 | 60 |
| heuristic | n32 | 1920 x 1080 | picture read-back (no timed frame has one) | 3847.8 | 4039.8 | 5608.3 | 60 |
| heuristic | n32 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 192.9 | 223.4 | 234.4 | 60 |
| heuristic | n32 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 173.3 | 293.6 | 356.8 | 1200 |
| heuristic | n32 | 64 x 64 grid | box tests per ray (count) | 8.46 | 9.63 | 9.92 | |
| heuristic | n32 | 64 x 64 grid | triangle tests per ray (count) | 1.18 | 1.40 | 1.49 | |
| heuristic | n32 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 109.1 | | | |
| heuristic | n32 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 33.4 | | | |
| heuristic | n32 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 123.3 | 0.15 | | 60 trees |
| sah | n32 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 1521.5 | 1521.5 | 1521.5 | 1 |
| sah | n32 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 223.2 | 264.2 | 315.4 | 1200 |
| sah | n32 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.6 | 9.1 | 1200 |
| sah | n32 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.2 | 0.3 | 0.4 | 60 |
| sah | n32 | 1920 x 1080 | picture read-back (no timed frame has one) | 3862.3 | 4095.0 | 5580.0 | 60 |
| sah | n32 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 189.9 | 224.3 | 247.4 | 60 |
| sah | n32 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 149.1 | 295.9 | 440.8 | 1200 |
| sah | n32 | 64 x 64 grid | box tests per ray (count) | 8.25 | 9.31 | 9.61 | |
| sah | n32 | 64 x 64 grid | triangle tests per ray (count) | 1.18 | 1.40 | 1.49 | |
| sah | n32 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 107.7 | | | |
| sah | n32 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 33.3 | | | |
| sah | n32 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 121.4 | 0.22 | | 1 trees |
| sah_b | n32 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 108.0 | 108.0 | 108.0 | 1 |
| sah_b | n32 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 223.2 | 263.2 | 312.3 | 1200 |
| sah_b | n32 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.6 | 9.0 | 1200 |
| sah_b | n32 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.2 | 0.2 | 60 |
| sah_b | n32 | 1920 x 1080 | picture read-back (no timed frame has one) | 3868.9 | 4201.6 | 5506.7 | 60 |
| sah_b | n32 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 190.1 | 220.7 | 248.1 | 60 |
| sah_b | n32 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 151.7 | 294.2 | 422.4 | 1200 |
| sah_b | n32 | 64 x 64 grid | box tests per ray (count) | 8.25 | 9.31 | 9.61 | |
| sah_b | n32 | 64 x 64 grid | triangle tests per ray (count) | 1.18 | 1.40 | 1.49 | |
| sah_b | n32 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 107.7 | | | |
| sah_b | n32 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 33.2 | | | |
| sah_b | n32 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 121.4 | 0.02 | | 1 trees |
| h0 | n64 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 86.3 | 293.9 | 436.0 | 36 |
| h0 | n64 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 348.2 | 400.4 | 446.3 | 720 |
| h0 | n64 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.7 | 9.6 | 720 |
| h0 | n64 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.2 | 0.2 | 36 |
| h0 | n64 | 1920 x 1080 | picture read-back (no timed frame has one) | 3843.3 | 5616.6 | 5824.1 | 36 |
| h0 | n64 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 267.9 | 307.5 | 311.9 | 36 |
| h0 | n64 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 356.6 | 435.0 | 633.7 | 720 |
| h0 | n64 | 64 x 64 grid | box tests per ray (count) | 8.87 | 9.94 | 10.16 | |
| h0 | n64 | 64 x 64 grid | triangle tests per ray (count) | 1.22 | 1.47 | 1.50 | |
| h0 | n64 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 167.9 | | | |
| h0 | n64 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 80.3 | | | |
| h0 | n64 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 128.8 | 0.15 | | 36 trees |
| h1 | n64 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 88.0 | 543.6 | 625.9 | 36 |
| h1 | n64 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 342.0 | 409.7 | 445.4 | 720 |
| h1 | n64 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.8 | 9.6 | 720 |
| h1 | n64 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.2 | 0.3 | 36 |
| h1 | n64 | 1920 x 1080 | picture read-back (no timed frame has one) | 3852.3 | 4416.5 | 5728.2 | 36 |
| h1 | n64 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 267.9 | 309.0 | 310.9 | 36 |
| h1 | n64 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 355.9 | 436.8 | 556.8 | 720 |
| h1 | n64 | 64 x 64 grid | box tests per ray (count) | 8.84 | 9.95 | 10.11 | |
| h1 | n64 | 64 x 64 grid | triangle tests per ray (count) | 1.23 | 1.47 | 1.53 | |
| h1 | n64 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 164.9 | | | |
| h1 | n64 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 74.1 | | | |
| h1 | n64 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 128.5 | 0.15 | | 36 trees |
| heuristic | n64 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 82.7 | 405.1 | 742.5 | 36 |
| heuristic | n64 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 341.0 | 418.9 | 439.1 | 720 |
| heuristic | n64 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.8 | 9.8 | 720 |
| heuristic | n64 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.2 | 0.4 | 36 |
| heuristic | n64 | 1920 x 1080 | picture read-back (no timed frame has one) | 3845.2 | 4032.3 | 4097.8 | 36 |
| heuristic | n64 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 266.5 | 309.3 | 318.6 | 36 |
| heuristic | n64 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 357.1 | 455.3 | 653.9 | 720 |
| heuristic | n64 | 64 x 64 grid | box tests per ray (count) | 8.84 | 10.17 | 10.22 | |
| heuristic | n64 | 64 x 64 grid | triangle tests per ray (count) | 1.21 | 1.42 | 1.49 | |
| heuristic | n64 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 164.4 | | | |
| heuristic | n64 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 74.5 | | | |
| heuristic | n64 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 129.8 | 0.15 | | 36 trees |
| sah | n64 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 1131.7 | 1131.7 | 1131.7 | 1 |
| sah | n64 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 330.8 | 394.2 | 450.6 | 720 |
| sah | n64 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.7 | 10.0 | 720 |
| sah | n64 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.3 | 0.7 | 36 |
| sah | n64 | 1920 x 1080 | picture read-back (no timed frame has one) | 3889.9 | 4287.7 | 5181.6 | 36 |
| sah | n64 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 284.4 | 328.7 | 335.6 | 36 |
| sah | n64 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 356.4 | 439.4 | 530.5 | 720 |
| sah | n64 | 64 x 64 grid | box tests per ray (count) | 8.66 | 9.74 | 9.90 | |
| sah | n64 | 64 x 64 grid | triangle tests per ray (count) | 1.20 | 1.46 | 1.51 | |
| sah | n64 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 159.5 | | | |
| sah | n64 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 46.4 | | | |
| sah | n64 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 127.8 | 0.20 | | 1 trees |
| sah_b | n64 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 131.3 | 131.3 | 131.3 | 1 |
| sah_b | n64 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 331.8 | 393.2 | 449.5 | 720 |
| sah_b | n64 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.8 | 9.9 | 720 |
| sah_b | n64 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.3 | 0.6 | 36 |
| sah_b | n64 | 1920 x 1080 | picture read-back (no timed frame has one) | 3841.1 | 5580.1 | 5693.0 | 36 |
| sah_b | n64 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 257.1 | 301.2 | 308.3 | 36 |
| sah_b | n64 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 355.3 | 426.2 | 489.4 | 720 |
| sah_b | n64 | 64 x 64 grid | box tests per ray (count) | 8.66 | 9.74 | 9.90 | |
| sah_b | n64 | 64 x 64 grid | triangle tests per ray (count) | 1.20 | 1.46 | 1.51 | |
| sah_b | n64 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 160.0 | | | |
| sah_b | n64 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 74.7 | | | |
| sah_b | n64 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 127.8 | 0.01 | | 1 trees |
| h0 | wide4 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 81.0 | 337.7 | 395.4 | 36 |
| h0 | wide4 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 335.9 | 398.4 | 443.4 | 720 |
| h0 | wide4 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.7 | 9.7 | 720 |
| h0 | wide4 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.2 | 0.5 | 36 |
| h0 | wide4 | 1920 x 1080 | picture read-back (no timed frame has one) | 3839.9 | 4031.2 | 4169.5 | 36 |
| h0 | wide4 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 269.1 | 303.2 | 313.0 | 36 |
| h0 | wide4 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 356.8 | 435.3 | 497.8 | 720 |
| h0 | wide4 | 64 x 64 grid | box tests per ray (count) | 10.12 | 11.11 | 11.28 | |
| h0 | wide4 | 64 x 64 grid | triangle tests per ray (count) | 1.20 | 1.44 | 1.49 | |
| h0 | wide4 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 162.0 | | | |
| h0 | wide4 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 66.8 | | | |
| h0 | wide4 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 126.8 | 0.15 | | 36 trees |
| h1 | wide4 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 83.3 | 270.1 | 322.4 | 36 |
| h1 | wide4 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 336.9 | 390.1 | 439.3 | 720 |
| h1 | wide4 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.7 | 9.7 | 720 |
| h1 | wide4 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.2 | 0.3 | 36 |
| h1 | wide4 | 1920 x 1080 | picture read-back (no timed frame has one) | 3838.8 | 3945.6 | 3987.0 | 36 |
| h1 | wide4 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 270.3 | 305.3 | 315.9 | 36 |
| h1 | wide4 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 353.2 | 430.9 | 544.1 | 720 |
| h1 | wide4 | 64 x 64 grid | box tests per ray (count) | 10.08 | 11.13 | 11.27 | |
| h1 | wide4 | 64 x 64 grid | triangle tests per ray (count) | 1.23 | 1.46 | 1.52 | |
| h1 | wide4 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 162.5 | | | |
| h1 | wide4 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 66.6 | | | |
| h1 | wide4 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 127.6 | 0.15 | | 36 trees |
| heuristic | wide4 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 81.7 | 333.9 | 414.3 | 36 |
| heuristic | wide4 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 331.8 | 397.5 | 428.0 | 720 |
| heuristic | wide4 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.8 | 9.7 | 720 |
| heuristic | wide4 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.2 | 0.3 | 36 |
| heuristic | wide4 | 1920 x 1080 | picture read-back (no timed frame has one) | 3848.8 | 4017.3 | 4089.3 | 36 |
| heuristic | wide4 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 267.3 | 310.5 | 313.0 | 36 |
| heuristic | wide4 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 358.1 | 433.7 | 493.3 | 720 |
| heuristic | wide4 | 64 x 64 grid | box tests per ray (count) | 10.11 | 11.31 | 11.41 | |
| heuristic | wide4 | 64 x 64 grid | triangle tests per ray (count) | 1.20 | 1.43 | 1.50 | |
| heuristic | wide4 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 160.0 | | | |
| heuristic | wide4 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 64.5 | | | |
| heuristic | wide4 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 129.3 | 0.15 | | 36 trees |
| sah | wide4 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 1127.8 | 1127.8 | 1127.8 | 1 |
| sah | wide4 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 325.6 | 376.8 | 425.8 | 720 |
| sah | wide4 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.7 | 9.6 | 720 |
| sah | wide4 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.2 | 0.3 | 36 |
| sah | wide4 | 1920 x 1080 | picture read-back (no timed frame has one) | 3848.4 | 4067.1 | 4140.1 | 36 |
| sah | wide4 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 265.9 | 303.2 | 338.3 | 36 |
| sah | wide4 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 347.6 | 434.1 | 568.1 | 720 |
| sah | wide4 | 64 x 64 grid | box tests per ray (count) | 9.88 | 10.95 | 11.03 | |
| sah | wide4 | 64 x 64 grid | triangle tests per ray (count) | 1.19 | 1.44 | 1.50 | |
| sah | wide4 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 157.0 | | | |
| sah | wide4 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 59.7 | | | |
| sah | wide4 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 126.9 | 0.20 | | 1 trees |
| sah_b | wide4 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 121.9 | 121.9 | 121.9 | 1 |
| sah_b | wide4 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 325.6 | 377.9 | 426.0 | 720 |
| sah_b | wide4 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.8 | 9.7 | 720 |
| sah_b | wide4 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.2 | 0.3 | 36 |
| sah_b | wide4 | 1920 x 1080 | picture read-back (no timed frame has one) | 3837.8 | 3972.0 | 4011.2 | 36 |
| sah_b | wide4 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 265.0 | 299.0 | 300.8 | 36 |
| sah_b | wide4 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 355.1 | 429.8 | 540.7 | 720 |
| sah_b | wide4 | 64 x 64 grid | box tests per ray (count) | 9.88 | 10.95 | 11.03 | |
| sah_b | wide4 | 64 x 64 grid | triangle tests per ray (count) | 1.19 | 1.44 | 1.50 | |
| sah_b | wide4 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 157.0 | | | |
| sah_b | wide4 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 60.7 | | | |
| sah_b | wide4 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 126.9 | 0.01 | | 1 trees |

### Cost breakdown: structure/bunny

Microseconds. No timed frame has a read-back, a barrier or a sync inside it; the barrier, read-back and back-to-back rows are separate samples taken after the timed rounds. Test counts come from the counting build (never timed), on the winners' 64 x 64 ray grid.

| arm | layout | size | stage | p50 | p95 | p99 | samples |
|---|---|---|---|---:|---:|---:|---:|
| bvh_index | n32 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 72.3 | 72.3 | 72.3 | 1 |
| bvh_index | n32 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 187.4 | 823.3 | 946.2 | 4320 |
| bvh_index | n32 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.6 | 0.9 | 4320 |
| bvh_index | n32 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.2 | 0.4 | 216 |
| bvh_index | n32 | 1920 x 1080 | picture read-back (no timed frame has one) | 3848.2 | 4115.9 | 5505.3 | 216 |
| bvh_index | n32 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 135.0 | 726.7 | 873.2 | 216 |
| bvh_index | n32 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 164.0 | 789.3 | 950.2 | 4320 |
| bvh_index | n32 | 64 x 64 grid | box tests per ray (count) | 4.43 | 29.22 | 31.78 | |
| bvh_index | n32 | 64 x 64 grid | triangle tests per ray (count) | 1.11 | 10.41 | 11.89 | |
| bvh_index | n32 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 90.4 | | | |
| bvh_index | n32 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 52.4 | | | |
| bvh_index | n32 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 73.8 | 0.12 | | 1 trees |
| sah | n32 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 290.9 | 290.9 | 290.9 | 1 |
| sah | n32 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 189.4 | 845.8 | 964.6 | 4320 |
| sah | n32 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.6 | 0.9 | 4320 |
| sah | n32 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.2 | 0.3 | 0.5 | 216 |
| sah | n32 | 1920 x 1080 | picture read-back (no timed frame has one) | 3861.2 | 4135.8 | 5501.0 | 216 |
| sah | n32 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 138.4 | 815.5 | 922.0 | 216 |
| sah | n32 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 152.1 | 607.5 | 911.9 | 4320 |
| sah | n32 | 64 x 64 grid | box tests per ray (count) | 4.43 | 29.49 | 31.57 | |
| sah | n32 | 64 x 64 grid | triangle tests per ray (count) | 1.14 | 10.91 | 11.88 | |
| sah | n32 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 91.4 | | | |
| sah | n32 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 51.1 | | | |
| sah | n32 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 74.2 | 0.14 | | 1 trees |
| sah_b | n32 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 73.8 | 73.8 | 73.8 | 1 |
| sah_b | n32 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 193.0 | 844.9 | 962.2 | 4320 |
| sah_b | n32 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.6 | 0.9 | 4320 |
| sah_b | n32 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.2 | 0.4 | 216 |
| sah_b | n32 | 1920 x 1080 | picture read-back (no timed frame has one) | 3852.2 | 4199.9 | 5578.0 | 216 |
| sah_b | n32 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 137.0 | 795.1 | 888.3 | 216 |
| sah_b | n32 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 154.0 | 562.0 | 909.0 | 4320 |
| sah_b | n32 | 64 x 64 grid | box tests per ray (count) | 4.43 | 29.49 | 31.57 | |
| sah_b | n32 | 64 x 64 grid | triangle tests per ray (count) | 1.14 | 10.91 | 11.88 | |
| sah_b | n32 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 93.1 | | | |
| sah_b | n32 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 56.0 | | | |
| sah_b | n32 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 74.2 | 0.03 | | 1 trees |
| tinybvh | n32 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 107.5 | 107.5 | 107.5 | 1 |
| tinybvh | n32 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 187.9 | 840.8 | 970.6 | 4320 |
| tinybvh | n32 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.6 | 0.9 | 4320 |
| tinybvh | n32 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.2 | 0.2 | 216 |
| tinybvh | n32 | 1920 x 1080 | picture read-back (no timed frame has one) | 3847.0 | 4153.5 | 5524.2 | 216 |
| tinybvh | n32 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 132.4 | 734.2 | 837.8 | 216 |
| tinybvh | n32 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 165.7 | 784.1 | 931.1 | 4320 |
| tinybvh | n32 | 64 x 64 grid | box tests per ray (count) | 5.13 | 35.63 | 38.67 | |
| tinybvh | n32 | 64 x 64 grid | triangle tests per ray (count) | 0.39 | 3.59 | 4.02 | |
| tinybvh | n32 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 90.6 | | | |
| tinybvh | n32 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 55.6 | | | |
| tinybvh | n32 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 193.7 | 0.21 | | 1 trees |
| bvh_index | n64 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 62.0 | 62.0 | 62.0 | 1 |
| bvh_index | n64 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 248.3 | 1108.0 | 1272.8 | 720 |
| bvh_index | n64 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.8 | 9.5 | 720 |
| bvh_index | n64 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.2 | 0.2 | 36 |
| bvh_index | n64 | 1920 x 1080 | picture read-back (no timed frame has one) | 3861.7 | 4599.6 | 5593.5 | 36 |
| bvh_index | n64 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 186.1 | 902.7 | 962.2 | 36 |
| bvh_index | n64 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 292.3 | 1101.9 | 1282.8 | 720 |
| bvh_index | n64 | 64 x 64 grid | box tests per ray (count) | 5.02 | 30.47 | 31.68 | |
| bvh_index | n64 | 64 x 64 grid | triangle tests per ray (count) | 1.10 | 11.82 | 12.37 | |
| bvh_index | n64 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 119.8 | | | |
| bvh_index | n64 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 62.2 | | | |
| bvh_index | n64 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 77.1 | 0.17 | | 1 trees |
| sah | n64 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 76.7 | 76.7 | 76.7 | 1 |
| sah | n64 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 273.4 | 1142.9 | 1292.1 | 720 |
| sah | n64 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.7 | 9.5 | 720 |
| sah | n64 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.2 | 0.3 | 36 |
| sah | n64 | 1920 x 1080 | picture read-back (no timed frame has one) | 3863.8 | 4076.1 | 4096.6 | 36 |
| sah | n64 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 187.2 | 1034.0 | 1080.6 | 36 |
| sah | n64 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 285.9 | 1105.6 | 1331.8 | 720 |
| sah | n64 | 64 x 64 grid | box tests per ray (count) | 5.04 | 31.04 | 31.64 | |
| sah | n64 | 64 x 64 grid | triangle tests per ray (count) | 1.13 | 11.98 | 12.42 | |
| sah | n64 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 131.9 | | | |
| sah | n64 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 86.2 | | | |
| sah | n64 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 77.6 | 0.17 | | 1 trees |
| sah_b | n64 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 64.5 | 64.5 | 64.5 | 1 |
| sah_b | n64 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 271.9 | 1135.9 | 1288.2 | 720 |
| sah_b | n64 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.8 | 9.5 | 720 |
| sah_b | n64 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.2 | 0.3 | 36 |
| sah_b | n64 | 1920 x 1080 | picture read-back (no timed frame has one) | 3863.4 | 4002.7 | 5186.2 | 36 |
| sah_b | n64 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 184.4 | 925.2 | 974.1 | 36 |
| sah_b | n64 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 285.9 | 1084.0 | 1279.1 | 720 |
| sah_b | n64 | 64 x 64 grid | box tests per ray (count) | 5.04 | 31.04 | 31.64 | |
| sah_b | n64 | 64 x 64 grid | triangle tests per ray (count) | 1.13 | 11.98 | 12.42 | |
| sah_b | n64 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 131.1 | | | |
| sah_b | n64 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 87.4 | | | |
| sah_b | n64 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 77.6 | 0.03 | | 1 trees |
| tinybvh | n64 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 103.1 | 103.1 | 103.1 | 1 |
| tinybvh | n64 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 280.1 | 1182.8 | 1363.6 | 720 |
| tinybvh | n64 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.8 | 9.7 | 720 |
| tinybvh | n64 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.2 | 0.3 | 36 |
| tinybvh | n64 | 1920 x 1080 | picture read-back (no timed frame has one) | 3848.3 | 4035.6 | 4124.8 | 36 |
| tinybvh | n64 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 201.3 | 952.8 | 1044.7 | 36 |
| tinybvh | n64 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 289.2 | 1108.5 | 1270.4 | 720 |
| tinybvh | n64 | 64 x 64 grid | box tests per ray (count) | 5.73 | 37.73 | 38.75 | |
| tinybvh | n64 | 64 x 64 grid | triangle tests per ray (count) | 0.38 | 4.01 | 4.12 | |
| tinybvh | n64 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 135.1 | | | |
| tinybvh | n64 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 78.8 | | | |
| tinybvh | n64 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 204.6 | 0.23 | | 1 trees |
| bvh_index | wide4 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 65.1 | 65.1 | 65.1 | 1 |
| bvh_index | wide4 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 247.3 | 1018.0 | 1170.9 | 720 |
| bvh_index | wide4 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.8 | 9.4 | 720 |
| bvh_index | wide4 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.2 | 0.3 | 36 |
| bvh_index | wide4 | 1920 x 1080 | picture read-back (no timed frame has one) | 3848.2 | 4052.3 | 4187.9 | 36 |
| bvh_index | wide4 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 198.0 | 829.5 | 868.6 | 36 |
| bvh_index | wide4 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 289.3 | 1109.6 | 1323.1 | 720 |
| bvh_index | wide4 | 64 x 64 grid | box tests per ray (count) | 6.64 | 29.16 | 30.38 | |
| bvh_index | wide4 | 64 x 64 grid | triangle tests per ray (count) | 1.09 | 11.73 | 12.25 | |
| bvh_index | wide4 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 119.3 | | | |
| bvh_index | wide4 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 49.3 | | | |
| bvh_index | wide4 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 75.8 | 0.17 | | 1 trees |
| sah | wide4 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 887.9 | 887.9 | 887.9 | 1 |
| sah | wide4 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 255.5 | 1050.7 | 1184.6 | 720 |
| sah | wide4 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.8 | 9.5 | 720 |
| sah | wide4 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.4 | 0.6 | 36 |
| sah | wide4 | 1920 x 1080 | picture read-back (no timed frame has one) | 3872.8 | 4523.9 | 5715.3 | 36 |
| sah | wide4 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 202.4 | 857.4 | 887.1 | 36 |
| sah | wide4 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 288.3 | 1097.7 | 1288.7 | 720 |
| sah | wide4 | 64 x 64 grid | box tests per ray (count) | 6.64 | 30.09 | 30.50 | |
| sah | wide4 | 64 x 64 grid | triangle tests per ray (count) | 1.12 | 11.72 | 12.34 | |
| sah | wide4 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 123.2 | | | |
| sah | wide4 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 53.1 | | | |
| sah | wide4 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 75.8 | 0.17 | | 1 trees |
| sah_b | wide4 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 82.5 | 82.5 | 82.5 | 1 |
| sah_b | wide4 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 255.5 | 1047.6 | 1183.7 | 720 |
| sah_b | wide4 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.7 | 9.5 | 720 |
| sah_b | wide4 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.2 | 0.3 | 36 |
| sah_b | wide4 | 1920 x 1080 | picture read-back (no timed frame has one) | 3860.9 | 4412.0 | 5589.9 | 36 |
| sah_b | wide4 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 204.3 | 853.3 | 885.8 | 36 |
| sah_b | wide4 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 286.6 | 1089.2 | 1299.5 | 720 |
| sah_b | wide4 | 64 x 64 grid | box tests per ray (count) | 6.64 | 30.09 | 30.50 | |
| sah_b | wide4 | 64 x 64 grid | triangle tests per ray (count) | 1.12 | 11.72 | 12.34 | |
| sah_b | wide4 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 123.2 | | | |
| sah_b | wide4 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 51.2 | | | |
| sah_b | wide4 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 75.8 | 0.03 | | 1 trees |
| tinybvh | wide4 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 106.8 | 106.8 | 106.8 | 1 |
| tinybvh | wide4 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 270.3 | 1080.7 | 1248.1 | 720 |
| tinybvh | wide4 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.3 | 0.7 | 9.6 | 720 |
| tinybvh | wide4 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.1 | 0.2 | 0.3 | 36 |
| tinybvh | wide4 | 1920 x 1080 | picture read-back (no timed frame has one) | 3847.8 | 3973.4 | 5046.9 | 36 |
| tinybvh | wide4 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 207.2 | 862.2 | 925.3 | 36 |
| tinybvh | wide4 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 290.1 | 1114.8 | 1257.8 | 720 |
| tinybvh | wide4 | 64 x 64 grid | box tests per ray (count) | 7.37 | 36.45 | 37.69 | |
| tinybvh | wide4 | 64 x 64 grid | triangle tests per ray (count) | 0.38 | 3.92 | 4.09 | |
| tinybvh | wide4 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 130.4 | | | |
| tinybvh | wide4 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 63.2 | | | |
| tinybvh | wide4 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 199.1 | 0.23 | | 1 trees |

Cost breakdowns of the other meshes are in the score stage's scores.json (every unit, every arm).

## Reported layouts (n64, wide4): never part of a verdict

| unit | arm | layout | median frame, us | against n32 | against the default SAH tree in the same layout |
|---|---|---|---:|---:|---:|
| root/high_depth_complexity | pick | n32 | 88.8 | 1.0000 | 0.9717 |
| root/high_depth_complexity | plain | n32 | 96.8 | 1.0000 | 1.0296 |
| root/high_depth_complexity | sah | n32 | 95.2 | 1.0000 | 1.0000 |
| root/high_depth_complexity | sah_b | n32 | 95.0 | 1.0000 | 1.0073 |
| root/high_depth_complexity | pick | n64 | 119.8 | 1.2503 | 0.9807 |
| root/high_depth_complexity | plain | n64 | 130.6 | 1.2352 | 1.0267 |
| root/high_depth_complexity | sah | n64 | 128.5 | 1.2387 | 1.0000 |
| root/high_depth_complexity | sah_b | n64 | 129.0 | 1.2288 | 0.9993 |
| root/high_depth_complexity | pick | wide4 | 148.7 | 1.4035 | 1.0492 |
| root/high_depth_complexity | plain | wide4 | 155.6 | 1.2734 | 1.0087 |
| root/high_depth_complexity | sah | wide4 | 155.6 | 1.2998 | 1.0000 |
| root/high_depth_complexity | sah_b | wide4 | 155.1 | 1.2972 | 1.0053 |
| root/curved_torus | pick | n32 | 120.6 | 1.0000 | 0.9588 |
| root/curved_torus | plain | n32 | 119.8 | 1.0000 | 0.9600 |
| root/curved_torus | sah | n32 | 123.4 | 1.0000 | 1.0000 |
| root/curved_torus | sah_b | n32 | 122.6 | 1.0000 | 0.9993 |
| root/curved_torus | pick | n64 | 161.5 | 1.2710 | 0.9430 |
| root/curved_torus | plain | n64 | 161.8 | 1.2713 | 0.9444 |
| root/curved_torus | sah | n64 | 168.2 | 1.2923 | 1.0000 |
| root/curved_torus | sah_b | n64 | 169.0 | 1.2925 | 0.9994 |
| root/curved_torus | pick | wide4 | 179.2 | 1.2583 | 0.9560 |
| root/curved_torus | plain | wide4 | 177.7 | 1.2566 | 0.9559 |
| root/curved_torus | sah | wide4 | 182.0 | 1.2620 | 1.0000 |
| root/curved_torus | sah_b | wide4 | 184.3 | 1.2640 | 1.0009 |
| root/suzane_lvl_1 | pick | n32 | 166.4 | 1.0000 | 0.9433 |
| root/suzane_lvl_1 | plain | n32 | 161.3 | 1.0000 | 0.9604 |
| root/suzane_lvl_1 | sah | n32 | 164.9 | 1.0000 | 1.0000 |
| root/suzane_lvl_1 | sah_b | n32 | 164.4 | 1.0000 | 0.9999 |
| root/suzane_lvl_1 | pick | n64 | 232.7 | 1.3283 | 0.9399 |
| root/suzane_lvl_1 | plain | n64 | 231.4 | 1.3207 | 0.9515 |
| root/suzane_lvl_1 | sah | n64 | 244.2 | 1.3331 | 1.0000 |
| root/suzane_lvl_1 | sah_b | n64 | 243.2 | 1.3357 | 1.0018 |
| root/suzane_lvl_1 | pick | wide4 | 230.4 | 1.2709 | 0.9628 |
| root/suzane_lvl_1 | plain | wide4 | 231.7 | 1.2489 | 0.9633 |
| root/suzane_lvl_1 | sah | wide4 | 251.1 | 1.2452 | 1.0000 |
| root/suzane_lvl_1 | sah_b | wide4 | 250.9 | 1.2458 | 1.0003 |
| root/lowpoly_9750bf6006a340988972e718f2c262f7 | pick | n32 | 89.6 | 1.0000 | 0.9501 |
| root/lowpoly_9750bf6006a340988972e718f2c262f7 | plain | n32 | 92.7 | 1.0000 | 0.9759 |
| root/lowpoly_9750bf6006a340988972e718f2c262f7 | sah | n32 | 94.0 | 1.0000 | 1.0000 |
| root/lowpoly_9750bf6006a340988972e718f2c262f7 | sah_b | n32 | 93.7 | 1.0000 | 1.0011 |
| root/lowpoly_9750bf6006a340988972e718f2c262f7 | pick | n64 | 127.5 | 1.2979 | 0.9378 |
| root/lowpoly_9750bf6006a340988972e718f2c262f7 | plain | n64 | 127.7 | 1.3037 | 0.9677 |
| root/lowpoly_9750bf6006a340988972e718f2c262f7 | sah | n64 | 131.8 | 1.3148 | 1.0000 |
| root/lowpoly_9750bf6006a340988972e718f2c262f7 | sah_b | n64 | 131.6 | 1.3124 | 0.9992 |
| root/lowpoly_9750bf6006a340988972e718f2c262f7 | pick | wide4 | 140.5 | 1.3761 | 0.9447 |
| root/lowpoly_9750bf6006a340988972e718f2c262f7 | plain | wide4 | 147.5 | 1.3820 | 0.9746 |
| root/lowpoly_9750bf6006a340988972e718f2c262f7 | sah | wide4 | 150.0 | 1.3839 | 1.0000 |
| root/lowpoly_9750bf6006a340988972e718f2c262f7 | sah_b | wide4 | 150.3 | 1.3858 | 1.0025 |
| root/lowpoly_08f98aacb6dd4fe2944db7d93624d12b | pick | n32 | 114.7 | 1.0000 | 0.9740 |
| root/lowpoly_08f98aacb6dd4fe2944db7d93624d12b | plain | n32 | 113.2 | 1.0000 | 0.9776 |
| root/lowpoly_08f98aacb6dd4fe2944db7d93624d12b | sah | n32 | 114.9 | 1.0000 | 1.0000 |
| root/lowpoly_08f98aacb6dd4fe2944db7d93624d12b | sah_b | n32 | 114.7 | 1.0000 | 1.0011 |
| root/lowpoly_08f98aacb6dd4fe2944db7d93624d12b | pick | n64 | 160.0 | 1.2913 | 0.9531 |
| root/lowpoly_08f98aacb6dd4fe2944db7d93624d12b | plain | n64 | 155.9 | 1.2851 | 0.9521 |
| root/lowpoly_08f98aacb6dd4fe2944db7d93624d12b | sah | n64 | 164.4 | 1.3196 | 1.0000 |
| root/lowpoly_08f98aacb6dd4fe2944db7d93624d12b | sah_b | n64 | 163.3 | 1.3187 | 1.0005 |
| root/lowpoly_08f98aacb6dd4fe2944db7d93624d12b | pick | wide4 | 171.0 | 1.3224 | 0.9689 |
| root/lowpoly_08f98aacb6dd4fe2944db7d93624d12b | plain | wide4 | 170.0 | 1.3131 | 0.9657 |
| root/lowpoly_08f98aacb6dd4fe2944db7d93624d12b | sah | wide4 | 173.6 | 1.3293 | 1.0000 |
| root/lowpoly_08f98aacb6dd4fe2944db7d93624d12b | sah_b | wide4 | 173.1 | 1.3276 | 0.9999 |
| root/thin_de99909c8ede482dbd0e081936c97247 | pick | n32 | 116.2 | 1.0000 | 0.8890 |
| root/thin_de99909c8ede482dbd0e081936c97247 | plain | n32 | 131.1 | 1.0000 | 0.9673 |
| root/thin_de99909c8ede482dbd0e081936c97247 | sah | n32 | 131.3 | 1.0000 | 1.0000 |
| root/thin_de99909c8ede482dbd0e081936c97247 | sah_b | n32 | 130.8 | 1.0000 | 1.0008 |
| root/thin_de99909c8ede482dbd0e081936c97247 | pick | n64 | 165.9 | 1.3363 | 0.9108 |
| root/thin_de99909c8ede482dbd0e081936c97247 | plain | n64 | 171.3 | 1.2652 | 0.9383 |
| root/thin_de99909c8ede482dbd0e081936c97247 | sah | n64 | 181.5 | 1.3043 | 1.0000 |
| root/thin_de99909c8ede482dbd0e081936c97247 | sah_b | n64 | 182.8 | 1.3050 | 1.0013 |
| root/thin_de99909c8ede482dbd0e081936c97247 | pick | wide4 | 177.4 | 1.3312 | 0.9376 |
| root/thin_de99909c8ede482dbd0e081936c97247 | plain | wide4 | 178.4 | 1.2466 | 0.9553 |
| root/thin_de99909c8ede482dbd0e081936c97247 | sah | wide4 | 185.1 | 1.2622 | 1.0000 |
| root/thin_de99909c8ede482dbd0e081936c97247 | sah_b | wide4 | 185.1 | 1.2616 | 1.0003 |
| root/lowpoly_c789ae2785584256873929f3fd2621a2 | pick | n32 | 153.6 | 1.0000 | 0.9681 |
| root/lowpoly_c789ae2785584256873929f3fd2621a2 | plain | n32 | 150.3 | 1.0000 | 0.9809 |
| root/lowpoly_c789ae2785584256873929f3fd2621a2 | sah | n32 | 154.9 | 1.0000 | 1.0000 |
| root/lowpoly_c789ae2785584256873929f3fd2621a2 | sah_b | n32 | 154.6 | 1.0000 | 1.0007 |
| root/lowpoly_c789ae2785584256873929f3fd2621a2 | pick | n64 | 238.6 | 1.3871 | 0.9701 |
| root/lowpoly_c789ae2785584256873929f3fd2621a2 | plain | n64 | 242.7 | 1.3882 | 0.9836 |
| root/lowpoly_c789ae2785584256873929f3fd2621a2 | sah | n64 | 242.7 | 1.3843 | 1.0000 |
| root/lowpoly_c789ae2785584256873929f3fd2621a2 | sah_b | n64 | 243.5 | 1.3829 | 0.9996 |
| root/lowpoly_c789ae2785584256873929f3fd2621a2 | pick | wide4 | 231.9 | 1.3298 | 0.9810 |
| root/lowpoly_c789ae2785584256873929f3fd2621a2 | plain | wide4 | 236.8 | 1.3210 | 0.9874 |
| root/lowpoly_c789ae2785584256873929f3fd2621a2 | sah | wide4 | 240.1 | 1.3123 | 1.0000 |
| root/lowpoly_c789ae2785584256873929f3fd2621a2 | sah_b | wide4 | 239.6 | 1.3104 | 0.9992 |
| root/clutter_1060361948a049489e30ecfd98d0fcb0 | pick | n32 | 133.6 | 1.0000 | 0.9220 |
| root/clutter_1060361948a049489e30ecfd98d0fcb0 | plain | n32 | 137.0 | 1.0000 | 0.9932 |
| root/clutter_1060361948a049489e30ecfd98d0fcb0 | sah | n32 | 135.2 | 1.0000 | 1.0000 |
| root/clutter_1060361948a049489e30ecfd98d0fcb0 | sah_b | n32 | 136.2 | 1.0000 | 0.9990 |
| root/clutter_1060361948a049489e30ecfd98d0fcb0 | pick | n64 | 196.4 | 1.3331 | 0.9098 |
| root/clutter_1060361948a049489e30ecfd98d0fcb0 | plain | n64 | 208.1 | 1.3711 | 1.0080 |
| root/clutter_1060361948a049489e30ecfd98d0fcb0 | sah | n64 | 206.1 | 1.3510 | 1.0000 |
| root/clutter_1060361948a049489e30ecfd98d0fcb0 | sah_b | n64 | 204.5 | 1.3527 | 1.0003 |
| root/clutter_1060361948a049489e30ecfd98d0fcb0 | pick | wide4 | 206.8 | 1.3683 | 0.9374 |
| root/clutter_1060361948a049489e30ecfd98d0fcb0 | plain | wide4 | 216.6 | 1.3538 | 0.9991 |
| root/clutter_1060361948a049489e30ecfd98d0fcb0 | sah | wide4 | 213.2 | 1.3458 | 1.0000 |
| root/clutter_1060361948a049489e30ecfd98d0fcb0 | sah_b | wide4 | 212.5 | 1.3465 | 0.9995 |
| root/uneven_detail_scene | pick | n32 | 153.3 | 1.0000 | 0.9679 |
| root/uneven_detail_scene | plain | n32 | 153.3 | 1.0000 | 0.9679 |
| root/uneven_detail_scene | sah | n32 | 162.6 | 1.0000 | 1.0000 |
| root/uneven_detail_scene | sah_b | n32 | 163.1 | 1.0000 | 0.9991 |
| root/uneven_detail_scene | pick | n64 | 208.6 | 1.2069 | 0.9797 |
| root/uneven_detail_scene | plain | n64 | 208.1 | 1.2054 | 0.9785 |
| root/uneven_detail_scene | sah | n64 | 214.3 | 1.1923 | 1.0000 |
| root/uneven_detail_scene | sah_b | n64 | 214.5 | 1.1923 | 0.9991 |
| root/uneven_detail_scene | pick | wide4 | 208.4 | 1.1524 | 0.9895 |
| root/uneven_detail_scene | plain | wide4 | 208.4 | 1.1524 | 0.9896 |
| root/uneven_detail_scene | sah | wide4 | 217.1 | 1.1272 | 1.0000 |
| root/uneven_detail_scene | sah_b | wide4 | 215.8 | 1.1272 | 0.9991 |
| root/thin_718f759b61924936997ef0dc0ba0d7a2 | pick | n32 | 220.7 | 1.0000 | 0.9596 |
| root/thin_718f759b61924936997ef0dc0ba0d7a2 | plain | n32 | 214.0 | 1.0000 | 0.9550 |
| root/thin_718f759b61924936997ef0dc0ba0d7a2 | sah | n32 | 225.8 | 1.0000 | 1.0000 |
| root/thin_718f759b61924936997ef0dc0ba0d7a2 | sah_b | n32 | 225.3 | 1.0000 | 1.0002 |
| root/thin_718f759b61924936997ef0dc0ba0d7a2 | pick | n64 | 340.5 | 1.4271 | 0.9674 |
| root/thin_718f759b61924936997ef0dc0ba0d7a2 | plain | n64 | 335.1 | 1.4006 | 0.9449 |
| root/thin_718f759b61924936997ef0dc0ba0d7a2 | sah | n64 | 333.3 | 1.4157 | 1.0000 |
| root/thin_718f759b61924936997ef0dc0ba0d7a2 | sah_b | n64 | 331.8 | 1.4143 | 0.9993 |
| root/thin_718f759b61924936997ef0dc0ba0d7a2 | pick | wide4 | 321.5 | 1.3391 | 0.9746 |
| root/thin_718f759b61924936997ef0dc0ba0d7a2 | plain | wide4 | 319.2 | 1.3202 | 0.9561 |
| root/thin_718f759b61924936997ef0dc0ba0d7a2 | sah | wide4 | 324.4 | 1.3186 | 1.0000 |
| root/thin_718f759b61924936997ef0dc0ba0d7a2 | sah_b | wide4 | 322.6 | 1.3181 | 0.9998 |
| root/architecture_d541383370f147bfbbd4930152b15c14 | pick | n32 | 327.4 | 1.0000 | 0.7275 |
| root/architecture_d541383370f147bfbbd4930152b15c14 | plain | n32 | 327.2 | 1.0000 | 0.7306 |
| root/architecture_d541383370f147bfbbd4930152b15c14 | sah | n32 | 471.0 | 1.0000 | 1.0000 |
| root/architecture_d541383370f147bfbbd4930152b15c14 | sah_b | n32 | 472.8 | 1.0000 | 0.9985 |
| root/architecture_d541383370f147bfbbd4930152b15c14 | pick | n64 | 692.0 | 2.0337 | 0.8054 |
| root/architecture_d541383370f147bfbbd4930152b15c14 | plain | n64 | 691.5 | 2.0331 | 0.8088 |
| root/architecture_d541383370f147bfbbd4930152b15c14 | sah | n64 | 856.8 | 1.8368 | 1.0000 |
| root/architecture_d541383370f147bfbbd4930152b15c14 | sah_b | n64 | 857.9 | 1.8397 | 1.0001 |
| root/architecture_d541383370f147bfbbd4930152b15c14 | pick | wide4 | 628.2 | 1.7856 | 0.8119 |
| root/architecture_d541383370f147bfbbd4930152b15c14 | plain | wide4 | 629.0 | 1.7869 | 0.8161 |
| root/architecture_d541383370f147bfbbd4930152b15c14 | sah | wide4 | 771.8 | 1.5998 | 1.0000 |
| root/architecture_d541383370f147bfbbd4930152b15c14 | sah_b | wide4 | 768.8 | 1.6011 | 0.9993 |
| root/interior_64566aa3646e4b5e87ec45e7e2775def | pick | n32 | 199.2 | 1.0000 | 0.9618 |
| root/interior_64566aa3646e4b5e87ec45e7e2775def | plain | n32 | 199.7 | 1.0000 | 0.9626 |
| root/interior_64566aa3646e4b5e87ec45e7e2775def | sah | n32 | 187.9 | 1.0000 | 1.0000 |
| root/interior_64566aa3646e4b5e87ec45e7e2775def | sah_b | n32 | 188.4 | 1.0000 | 0.9991 |
| root/interior_64566aa3646e4b5e87ec45e7e2775def | pick | n64 | 313.6 | 1.7372 | 0.9613 |
| root/interior_64566aa3646e4b5e87ec45e7e2775def | plain | n64 | 310.5 | 1.7003 | 0.9417 |
| root/interior_64566aa3646e4b5e87ec45e7e2775def | sah | n64 | 313.1 | 1.7381 | 1.0000 |
| root/interior_64566aa3646e4b5e87ec45e7e2775def | sah_b | n64 | 312.6 | 1.7401 | 1.0002 |
| root/interior_64566aa3646e4b5e87ec45e7e2775def | pick | wide4 | 292.1 | 1.5372 | 0.8964 |
| root/interior_64566aa3646e4b5e87ec45e7e2775def | plain | wide4 | 287.7 | 1.4525 | 0.8477 |
| root/interior_64566aa3646e4b5e87ec45e7e2775def | sah | wide4 | 369.7 | 1.6493 | 1.0000 |
| root/interior_64566aa3646e4b5e87ec45e7e2775def | sah_b | wide4 | 369.9 | 1.6498 | 0.9994 |
| root/organic_ce566539ee7c4e2dabe5767154a1cbfc | pick | n32 | 183.3 | 1.0000 | 0.9448 |
| root/organic_ce566539ee7c4e2dabe5767154a1cbfc | plain | n32 | 186.6 | 1.0000 | 0.9487 |
| root/organic_ce566539ee7c4e2dabe5767154a1cbfc | sah | n32 | 193.3 | 1.0000 | 1.0000 |
| root/organic_ce566539ee7c4e2dabe5767154a1cbfc | sah_b | n32 | 194.0 | 1.0000 | 0.9990 |
| root/organic_ce566539ee7c4e2dabe5767154a1cbfc | pick | n64 | 307.5 | 1.7506 | 0.9269 |
| root/organic_ce566539ee7c4e2dabe5767154a1cbfc | plain | n64 | 308.5 | 1.7494 | 0.9301 |
| root/organic_ce566539ee7c4e2dabe5767154a1cbfc | sah | n64 | 327.4 | 1.7843 | 1.0000 |
| root/organic_ce566539ee7c4e2dabe5767154a1cbfc | sah_b | n64 | 327.2 | 1.7874 | 1.0007 |
| root/organic_ce566539ee7c4e2dabe5767154a1cbfc | pick | wide4 | 310.5 | 1.6862 | 0.9359 |
| root/organic_ce566539ee7c4e2dabe5767154a1cbfc | plain | wide4 | 311.3 | 1.6807 | 0.9367 |
| root/organic_ce566539ee7c4e2dabe5767154a1cbfc | sah | wide4 | 324.1 | 1.7023 | 1.0000 |
| root/organic_ce566539ee7c4e2dabe5767154a1cbfc | sah_b | wide4 | 325.6 | 1.7033 | 0.9996 |
| root/interior_e6113364a9ce4495876a15af3e021606 | pick | n32 | 202.0 | 1.0000 | 0.9520 |
| root/interior_e6113364a9ce4495876a15af3e021606 | plain | n32 | 212.0 | 1.0000 | 0.9822 |
| root/interior_e6113364a9ce4495876a15af3e021606 | sah | n32 | 213.8 | 1.0000 | 1.0000 |
| root/interior_e6113364a9ce4495876a15af3e021606 | sah_b | n32 | 214.0 | 1.0000 | 0.9988 |
| root/interior_e6113364a9ce4495876a15af3e021606 | pick | n64 | 379.9 | 1.8424 | 0.9505 |
| root/interior_e6113364a9ce4495876a15af3e021606 | plain | n64 | 385.5 | 1.8203 | 0.9689 |
| root/interior_e6113364a9ce4495876a15af3e021606 | sah | n64 | 394.5 | 1.8453 | 1.0000 |
| root/interior_e6113364a9ce4495876a15af3e021606 | sah_b | n64 | 393.2 | 1.8472 | 0.9998 |
| root/interior_e6113364a9ce4495876a15af3e021606 | pick | wide4 | 378.1 | 1.7300 | 0.9597 |
| root/interior_e6113364a9ce4495876a15af3e021606 | plain | wide4 | 375.6 | 1.6905 | 0.9676 |
| root/interior_e6113364a9ce4495876a15af3e021606 | sah | wide4 | 387.8 | 1.7160 | 1.0000 |
| root/interior_e6113364a9ce4495876a15af3e021606 | sah_b | wide4 | 389.6 | 1.7177 | 0.9998 |
| root/clutter_cbc1a5745e7b4c2a959eae202d4e08a3 | pick | n32 | 215.8 | 1.0000 | 0.9536 |
| root/clutter_cbc1a5745e7b4c2a959eae202d4e08a3 | plain | n32 | 214.0 | 1.0000 | 0.9546 |
| root/clutter_cbc1a5745e7b4c2a959eae202d4e08a3 | sah | n32 | 222.2 | 1.0000 | 1.0000 |
| root/clutter_cbc1a5745e7b4c2a959eae202d4e08a3 | sah_b | n32 | 222.2 | 1.0000 | 0.9990 |
| root/clutter_cbc1a5745e7b4c2a959eae202d4e08a3 | pick | n64 | 329.2 | 1.3939 | 0.9394 |
| root/clutter_cbc1a5745e7b4c2a959eae202d4e08a3 | plain | n64 | 329.0 | 1.4015 | 0.9455 |
| root/clutter_cbc1a5745e7b4c2a959eae202d4e08a3 | sah | n64 | 326.1 | 1.4150 | 1.0000 |
| root/clutter_cbc1a5745e7b4c2a959eae202d4e08a3 | sah_b | n64 | 327.9 | 1.4177 | 1.0009 |
| root/clutter_cbc1a5745e7b4c2a959eae202d4e08a3 | pick | wide4 | 315.9 | 1.2889 | 0.9357 |
| root/clutter_cbc1a5745e7b4c2a959eae202d4e08a3 | plain | wide4 | 312.3 | 1.2984 | 0.9437 |
| root/clutter_cbc1a5745e7b4c2a959eae202d4e08a3 | sah | wide4 | 320.0 | 1.3135 | 1.0000 |
| root/clutter_cbc1a5745e7b4c2a959eae202d4e08a3 | sah_b | wide4 | 320.8 | 1.3145 | 0.9998 |
| root/clutter_ddc4513b011945ca996952bd1ff3204a | pick | n32 | 414.7 | 1.0000 | 0.6583 |
| root/clutter_ddc4513b011945ca996952bd1ff3204a | plain | n32 | 414.7 | 1.0000 | 0.6792 |
| root/clutter_ddc4513b011945ca996952bd1ff3204a | sah | n32 | 657.4 | 1.0000 | 1.0000 |
| root/clutter_ddc4513b011945ca996952bd1ff3204a | sah_b | n32 | 655.6 | 1.0000 | 0.9991 |
| root/clutter_ddc4513b011945ca996952bd1ff3204a | pick | n64 | 939.5 | 2.2860 | 0.7759 |
| root/clutter_ddc4513b011945ca996952bd1ff3204a | plain | n64 | 1000.7 | 2.2855 | 0.8003 |
| root/clutter_ddc4513b011945ca996952bd1ff3204a | sah | n64 | 1217.3 | 1.9396 | 1.0000 |
| root/clutter_ddc4513b011945ca996952bd1ff3204a | sah_b | n64 | 1223.2 | 1.9442 | 1.0015 |
| root/clutter_ddc4513b011945ca996952bd1ff3204a | pick | wide4 | 800.3 | 1.9146 | 0.7876 |
| root/clutter_ddc4513b011945ca996952bd1ff3204a | plain | wide4 | 833.3 | 1.8787 | 0.7973 |
| root/clutter_ddc4513b011945ca996952bd1ff3204a | sah | wide4 | 1043.2 | 1.6004 | 1.0000 |
| root/clutter_ddc4513b011945ca996952bd1ff3204a | sah_b | wide4 | 1043.2 | 1.6011 | 0.9995 |
| root/organic_fa01dd548d3e4164bce483005d5c1f49 | pick | n32 | 254.5 | 1.0000 | 0.9290 |
| root/organic_fa01dd548d3e4164bce483005d5c1f49 | plain | n32 | 256.0 | 1.0000 | 0.9348 |
| root/organic_fa01dd548d3e4164bce483005d5c1f49 | sah | n32 | 284.2 | 1.0000 | 1.0000 |
| root/organic_fa01dd548d3e4164bce483005d5c1f49 | sah_b | n32 | 283.9 | 1.0000 | 0.9994 |
| root/organic_fa01dd548d3e4164bce483005d5c1f49 | pick | n64 | 437.2 | 1.8264 | 0.9236 |
| root/organic_fa01dd548d3e4164bce483005d5c1f49 | plain | n64 | 444.7 | 1.8365 | 0.9345 |
| root/organic_fa01dd548d3e4164bce483005d5c1f49 | sah | n64 | 459.0 | 1.8371 | 1.0000 |
| root/organic_fa01dd548d3e4164bce483005d5c1f49 | sah_b | n64 | 460.0 | 1.8383 | 1.0000 |
| root/organic_fa01dd548d3e4164bce483005d5c1f49 | pick | wide4 | 420.9 | 1.7106 | 0.9406 |
| root/organic_fa01dd548d3e4164bce483005d5c1f49 | plain | wide4 | 414.2 | 1.7146 | 0.9488 |
| root/organic_fa01dd548d3e4164bce483005d5c1f49 | sah | wide4 | 445.2 | 1.6894 | 1.0000 |
| root/organic_fa01dd548d3e4164bce483005d5c1f49 | sah_b | wide4 | 448.0 | 1.6919 | 1.0009 |
| root/interior_8160094ef724462d80ad46660461f5d1 | pick | n32 | 198.1 | 1.0000 | 0.8491 |
| root/interior_8160094ef724462d80ad46660461f5d1 | plain | n32 | 203.8 | 1.0000 | 0.9320 |
| root/interior_8160094ef724462d80ad46660461f5d1 | sah | n32 | 233.0 | 1.0000 | 1.0000 |
| root/interior_8160094ef724462d80ad46660461f5d1 | sah_b | n32 | 232.2 | 1.0000 | 0.9993 |
| root/interior_8160094ef724462d80ad46660461f5d1 | pick | n64 | 369.2 | 1.7650 | 0.7817 |
| root/interior_8160094ef724462d80ad46660461f5d1 | plain | n64 | 347.1 | 1.6770 | 0.8152 |
| root/interior_8160094ef724462d80ad46660461f5d1 | sah | n64 | 466.7 | 1.9172 | 1.0000 |
| root/interior_8160094ef724462d80ad46660461f5d1 | sah_b | n64 | 466.7 | 1.9170 | 0.9992 |
| root/interior_8160094ef724462d80ad46660461f5d1 | pick | wide4 | 335.9 | 1.5947 | 0.8086 |
| root/interior_8160094ef724462d80ad46660461f5d1 | plain | wide4 | 353.3 | 1.5956 | 0.8880 |
| root/interior_8160094ef724462d80ad46660461f5d1 | sah | wide4 | 419.6 | 1.6747 | 1.0000 |
| root/interior_8160094ef724462d80ad46660461f5d1 | sah_b | wide4 | 421.4 | 1.6762 | 1.0002 |
| root/architecture_c0fb4f8dfd284602971dce611ebf04ec | pick | n32 | 233.5 | 1.0000 | 0.9514 |
| root/architecture_c0fb4f8dfd284602971dce611ebf04ec | plain | n32 | 232.4 | 1.0000 | 0.9527 |
| root/architecture_c0fb4f8dfd284602971dce611ebf04ec | sah | n32 | 242.2 | 1.0000 | 1.0000 |
| root/architecture_c0fb4f8dfd284602971dce611ebf04ec | sah_b | n32 | 241.2 | 1.0000 | 0.9988 |
| root/architecture_c0fb4f8dfd284602971dce611ebf04ec | pick | n64 | 412.4 | 1.8601 | 0.9616 |
| root/architecture_c0fb4f8dfd284602971dce611ebf04ec | plain | n64 | 408.6 | 1.8313 | 0.9480 |
| root/architecture_c0fb4f8dfd284602971dce611ebf04ec | sah | n64 | 433.2 | 1.8404 | 1.0000 |
| root/architecture_c0fb4f8dfd284602971dce611ebf04ec | sah_b | n64 | 436.7 | 1.8403 | 0.9987 |
| root/architecture_c0fb4f8dfd284602971dce611ebf04ec | pick | wide4 | 412.4 | 1.7572 | 0.9565 |
| root/architecture_c0fb4f8dfd284602971dce611ebf04ec | plain | wide4 | 408.3 | 1.7628 | 0.9609 |
| root/architecture_c0fb4f8dfd284602971dce611ebf04ec | sah | wide4 | 434.2 | 1.7478 | 1.0000 |
| root/architecture_c0fb4f8dfd284602971dce611ebf04ec | sah_b | wide4 | 434.4 | 1.7494 | 0.9997 |
| root/architecture_870f1367c3bd4f5fb2256513cd40402f | pick | n32 | 250.1 | 1.0000 | 0.8845 |
| root/architecture_870f1367c3bd4f5fb2256513cd40402f | plain | n32 | 254.5 | 1.0000 | 0.9210 |
| root/architecture_870f1367c3bd4f5fb2256513cd40402f | sah | n32 | 288.5 | 1.0000 | 1.0000 |
| root/architecture_870f1367c3bd4f5fb2256513cd40402f | sah_b | n32 | 290.0 | 1.0000 | 0.9990 |
| root/architecture_870f1367c3bd4f5fb2256513cd40402f | pick | n64 | 478.7 | 1.8316 | 0.9152 |
| root/architecture_870f1367c3bd4f5fb2256513cd40402f | plain | n64 | 445.7 | 1.7867 | 0.9296 |
| root/architecture_870f1367c3bd4f5fb2256513cd40402f | sah | n64 | 498.4 | 1.7702 | 1.0000 |
| root/architecture_870f1367c3bd4f5fb2256513cd40402f | sah_b | n64 | 499.5 | 1.7750 | 1.0017 |
| root/architecture_870f1367c3bd4f5fb2256513cd40402f | pick | wide4 | 455.4 | 1.6778 | 0.9167 |
| root/architecture_870f1367c3bd4f5fb2256513cd40402f | plain | wide4 | 451.6 | 1.5946 | 0.9072 |
| root/architecture_870f1367c3bd4f5fb2256513cd40402f | sah | wide4 | 507.1 | 1.6189 | 1.0000 |
| root/architecture_870f1367c3bd4f5fb2256513cd40402f | sah_b | wide4 | 506.6 | 1.6213 | 1.0004 |
| root/thin_5c833c5c09034a46b928f6fbef3f9999 | pick | n32 | 312.1 | 1.0000 | 0.9713 |
| root/thin_5c833c5c09034a46b928f6fbef3f9999 | plain | n32 | 304.4 | 1.0000 | 0.9769 |
| root/thin_5c833c5c09034a46b928f6fbef3f9999 | sah | n32 | 315.1 | 1.0000 | 1.0000 |
| root/thin_5c833c5c09034a46b928f6fbef3f9999 | sah_b | n32 | 312.3 | 1.0000 | 0.9982 |
| root/thin_5c833c5c09034a46b928f6fbef3f9999 | pick | n64 | 495.6 | 1.4898 | 0.9700 |
| root/thin_5c833c5c09034a46b928f6fbef3f9999 | plain | n64 | 478.5 | 1.4825 | 0.9708 |
| root/thin_5c833c5c09034a46b928f6fbef3f9999 | sah | n64 | 490.8 | 1.4918 | 1.0000 |
| root/thin_5c833c5c09034a46b928f6fbef3f9999 | sah_b | n64 | 490.0 | 1.4911 | 0.9978 |
| root/thin_5c833c5c09034a46b928f6fbef3f9999 | pick | wide4 | 467.5 | 1.3731 | 0.9794 |
| root/thin_5c833c5c09034a46b928f6fbef3f9999 | plain | wide4 | 442.4 | 1.3632 | 0.9779 |
| root/thin_5c833c5c09034a46b928f6fbef3f9999 | sah | wide4 | 461.1 | 1.3618 | 1.0000 |
| root/thin_5c833c5c09034a46b928f6fbef3f9999 | sah_b | wide4 | 459.8 | 1.3640 | 0.9998 |
| root/interior_3791a3b9092f42de8fd2cd197fa8d34c | pick | n32 | 180.2 | 1.0000 | 0.8941 |
| root/interior_3791a3b9092f42de8fd2cd197fa8d34c | plain | n32 | 195.6 | 1.0000 | 0.9864 |
| root/interior_3791a3b9092f42de8fd2cd197fa8d34c | sah | n32 | 212.5 | 1.0000 | 1.0000 |
| root/interior_3791a3b9092f42de8fd2cd197fa8d34c | sah_b | n32 | 212.5 | 1.0000 | 1.0080 |
| root/interior_3791a3b9092f42de8fd2cd197fa8d34c | pick | n64 | 411.4 | 2.0716 | 0.8076 |
| root/interior_3791a3b9092f42de8fd2cd197fa8d34c | plain | n64 | 441.1 | 2.1074 | 0.9063 |
| root/interior_3791a3b9092f42de8fd2cd197fa8d34c | sah | n64 | 454.4 | 2.2935 | 1.0000 |
| root/interior_3791a3b9092f42de8fd2cd197fa8d34c | sah_b | n64 | 454.4 | 2.2880 | 1.0055 |
| root/interior_3791a3b9092f42de8fd2cd197fa8d34c | pick | wide4 | 400.1 | 1.9329 | 0.8700 |
| root/interior_3791a3b9092f42de8fd2cd197fa8d34c | plain | wide4 | 429.3 | 1.8231 | 0.9053 |
| root/interior_3791a3b9092f42de8fd2cd197fa8d34c | sah | wide4 | 416.3 | 1.9865 | 1.0000 |
| root/interior_3791a3b9092f42de8fd2cd197fa8d34c | sah_b | wide4 | 417.0 | 1.9855 | 1.0075 |
| root/clutter_17364d5099134979b6e54df14195d851 | pick | n32 | 377.1 | 1.0000 | 0.8317 |
| root/clutter_17364d5099134979b6e54df14195d851 | plain | n32 | 381.2 | 1.0000 | 0.8465 |
| root/clutter_17364d5099134979b6e54df14195d851 | sah | n32 | 463.1 | 1.0000 | 1.0000 |
| root/clutter_17364d5099134979b6e54df14195d851 | sah_b | n32 | 461.3 | 1.0000 | 0.9982 |
| root/clutter_17364d5099134979b6e54df14195d851 | pick | n64 | 902.9 | 2.4040 | 1.0107 |
| root/clutter_17364d5099134979b6e54df14195d851 | plain | n64 | 943.1 | 2.4683 | 1.0563 |
| root/clutter_17364d5099134979b6e54df14195d851 | sah | n64 | 888.8 | 1.9781 | 1.0000 |
| root/clutter_17364d5099134979b6e54df14195d851 | sah_b | n64 | 886.8 | 1.9792 | 0.9988 |
| root/clutter_17364d5099134979b6e54df14195d851 | pick | wide4 | 806.1 | 2.0985 | 1.0015 |
| root/clutter_17364d5099134979b6e54df14195d851 | plain | wide4 | 870.1 | 2.1668 | 1.0525 |
| root/clutter_17364d5099134979b6e54df14195d851 | sah | wide4 | 825.9 | 1.7427 | 1.0000 |
| root/clutter_17364d5099134979b6e54df14195d851 | sah_b | wide4 | 821.2 | 1.7452 | 0.9997 |
| root/thin_84d49dc0a9214b17ad48eda985f80dea | pick | n32 | 388.1 | 1.0000 | 0.9854 |
| root/thin_84d49dc0a9214b17ad48eda985f80dea | plain | n32 | 387.6 | 1.0000 | 0.9905 |
| root/thin_84d49dc0a9214b17ad48eda985f80dea | sah | n32 | 391.2 | 1.0000 | 1.0000 |
| root/thin_84d49dc0a9214b17ad48eda985f80dea | sah_b | n32 | 389.1 | 1.0000 | 1.0002 |
| root/thin_84d49dc0a9214b17ad48eda985f80dea | pick | n64 | 636.9 | 1.5292 | 0.9786 |
| root/thin_84d49dc0a9214b17ad48eda985f80dea | plain | n64 | 629.0 | 1.5297 | 0.9840 |
| root/thin_84d49dc0a9214b17ad48eda985f80dea | sah | n64 | 628.7 | 1.5398 | 1.0000 |
| root/thin_84d49dc0a9214b17ad48eda985f80dea | sah_b | n64 | 628.0 | 1.5382 | 0.9992 |
| root/thin_84d49dc0a9214b17ad48eda985f80dea | pick | wide4 | 577.8 | 1.3991 | 0.9802 |
| root/thin_84d49dc0a9214b17ad48eda985f80dea | plain | wide4 | 572.2 | 1.3987 | 0.9850 |
| root/thin_84d49dc0a9214b17ad48eda985f80dea | sah | wide4 | 589.8 | 1.4065 | 1.0000 |
| root/thin_84d49dc0a9214b17ad48eda985f80dea | sah_b | wide4 | 591.1 | 1.4079 | 1.0012 |
| root/architecture_db92d31d66a24188a6ce2edf806f36a8 | pick | n32 | 674.6 | 1.0000 | 0.1134 |
| root/architecture_db92d31d66a24188a6ce2edf806f36a8 | plain | n32 | 675.3 | 1.0000 | 0.1147 |
| root/architecture_db92d31d66a24188a6ce2edf806f36a8 | sah | n32 | 7551.0 | 1.0000 | 1.0000 |
| root/architecture_db92d31d66a24188a6ce2edf806f36a8 | sah_b | n32 | 7572.0 | 1.0000 | 1.0012 |
| root/architecture_db92d31d66a24188a6ce2edf806f36a8 | pick | n64 | 1842.2 | 2.6410 | 0.2947 |
| root/architecture_db92d31d66a24188a6ce2edf806f36a8 | plain | n64 | 1875.2 | 2.6785 | 0.3023 |
| root/architecture_db92d31d66a24188a6ce2edf806f36a8 | sah | n64 | 6987.5 | 1.0162 | 1.0000 |
| root/architecture_db92d31d66a24188a6ce2edf806f36a8 | sah_b | n64 | 7007.0 | 1.0164 | 1.0014 |
| root/architecture_db92d31d66a24188a6ce2edf806f36a8 | pick | wide4 | 1610.0 | 2.2473 | 0.2601 |
| root/architecture_db92d31d66a24188a6ce2edf806f36a8 | plain | wide4 | 1607.4 | 2.2583 | 0.2643 |
| root/architecture_db92d31d66a24188a6ce2edf806f36a8 | sah | wide4 | 6478.3 | 0.9798 | 1.0000 |
| root/architecture_db92d31d66a24188a6ce2edf806f36a8 | sah_b | wide4 | 6478.8 | 0.9748 | 0.9960 |
| root/organic_cefd12d475764ecd9b21c6abdb77d7eb | pick | n32 | 346.1 | 1.0000 | 0.9652 |
| root/organic_cefd12d475764ecd9b21c6abdb77d7eb | plain | n32 | 344.8 | 1.0000 | 0.9682 |
| root/organic_cefd12d475764ecd9b21c6abdb77d7eb | sah | n32 | 353.8 | 1.0000 | 1.0000 |
| root/organic_cefd12d475764ecd9b21c6abdb77d7eb | sah_b | n32 | 352.8 | 1.0000 | 0.9979 |
| root/organic_cefd12d475764ecd9b21c6abdb77d7eb | pick | n64 | 621.1 | 1.8642 | 0.9579 |
| root/organic_cefd12d475764ecd9b21c6abdb77d7eb | plain | n64 | 614.7 | 1.8494 | 0.9532 |
| root/organic_cefd12d475764ecd9b21c6abdb77d7eb | sah | n64 | 639.2 | 1.8784 | 1.0000 |
| root/organic_cefd12d475764ecd9b21c6abdb77d7eb | sah_b | n64 | 641.3 | 1.8832 | 1.0005 |
| root/organic_cefd12d475764ecd9b21c6abdb77d7eb | pick | wide4 | 583.2 | 1.7096 | 0.9578 |
| root/organic_cefd12d475764ecd9b21c6abdb77d7eb | plain | wide4 | 577.8 | 1.7058 | 0.9586 |
| root/organic_cefd12d475764ecd9b21c6abdb77d7eb | sah | wide4 | 606.2 | 1.7229 | 1.0000 |
| root/organic_cefd12d475764ecd9b21c6abdb77d7eb | sah_b | wide4 | 606.5 | 1.7267 | 1.0001 |
| classifier/bunny | classifier | n32 | 193.0 | 1.0000 | 0.9958 |
| classifier/bunny | constant | n32 | 190.7 | 1.0000 | 0.9997 |
| classifier/bunny | sah | n32 | 188.2 | 1.0000 | 1.0000 |
| classifier/bunny | sah_b | n32 | 188.9 | 1.0000 | 0.9987 |
| classifier/bunny | classifier | n64 | 275.5 | 1.3442 | 0.9983 |
| classifier/bunny | constant | n64 | 273.2 | 1.3428 | 1.0011 |
| classifier/bunny | sah | n64 | 273.9 | 1.3409 | 1.0000 |
| classifier/bunny | sah_b | n64 | 273.7 | 1.3428 | 1.0001 |
| classifier/bunny | classifier | wide4 | 269.8 | 1.2718 | 0.9963 |
| classifier/bunny | constant | wide4 | 271.9 | 1.2668 | 0.9963 |
| classifier/bunny | sah | wide4 | 275.5 | 1.2711 | 1.0000 |
| classifier/bunny | sah_b | wide4 | 275.5 | 1.2721 | 0.9995 |
| hybrid61/bunny | h0 | n32 | 245.2 | 1.0000 | 1.0158 |
| hybrid61/bunny | h1 | n32 | 245.5 | 1.0000 | 1.0146 |
| hybrid61/bunny | heuristic | n32 | 247.8 | 1.0000 | 1.0231 |
| hybrid61/bunny | sah | n32 | 241.9 | 1.0000 | 1.0000 |
| hybrid61/bunny | sah_b | n32 | 241.2 | 1.0000 | 1.0001 |
| hybrid61/bunny | h0 | n64 | 348.2 | 1.4322 | 1.0301 |
| hybrid61/bunny | h1 | n64 | 354.6 | 1.4154 | 1.0167 |
| hybrid61/bunny | heuristic | n64 | 350.0 | 1.4148 | 1.0248 |
| hybrid61/bunny | sah | n64 | 344.1 | 1.4124 | 1.0000 |
| hybrid61/bunny | sah_b | n64 | 343.3 | 1.4125 | 1.0001 |
| hybrid61/bunny | h0 | wide4 | 338.7 | 1.3886 | 1.0333 |
| hybrid61/bunny | h1 | wide4 | 342.8 | 1.3823 | 1.0274 |
| hybrid61/bunny | heuristic | wide4 | 340.0 | 1.3792 | 1.0336 |
| hybrid61/bunny | sah | wide4 | 330.2 | 1.3651 | 1.0000 |
| hybrid61/bunny | sah_b | wide4 | 331.0 | 1.3651 | 1.0000 |
| hybrid47/bunny | h0 | n32 | 245.8 | 1.0000 | 1.0139 |
| hybrid47/bunny | h1 | n32 | 242.9 | 1.0000 | 1.0063 |
| hybrid47/bunny | heuristic | n32 | 242.7 | 1.0000 | 1.0089 |
| hybrid47/bunny | sah | n32 | 238.8 | 1.0000 | 1.0000 |
| hybrid47/bunny | sah_b | n32 | 237.8 | 1.0000 | 1.0002 |
| hybrid47/bunny | h0 | n64 | 354.3 | 1.4175 | 1.0284 |
| hybrid47/bunny | h1 | n64 | 342.8 | 1.4211 | 1.0231 |
| hybrid47/bunny | heuristic | n64 | 346.1 | 1.4202 | 1.0252 |
| hybrid47/bunny | sah | n64 | 330.0 | 1.3976 | 1.0000 |
| hybrid47/bunny | sah_b | n64 | 331.0 | 1.3969 | 0.9997 |
| hybrid47/bunny | h0 | wide4 | 338.7 | 1.3752 | 1.0230 |
| hybrid47/bunny | h1 | wide4 | 339.7 | 1.3869 | 1.0239 |
| hybrid47/bunny | heuristic | wide4 | 335.4 | 1.3731 | 1.0164 |
| hybrid47/bunny | sah | wide4 | 325.6 | 1.3631 | 1.0000 |
| hybrid47/bunny | sah_b | wide4 | 325.4 | 1.3602 | 0.9982 |
| structure/bunny | bvh_index | n32 | 190.5 | 1.0000 | 0.9843 |
| structure/bunny | sah | n32 | 197.1 | 1.0000 | 1.0000 |
| structure/bunny | sah_b | n32 | 196.6 | 1.0000 | 1.0003 |
| structure/bunny | tinybvh | n32 | 185.3 | 1.0000 | 0.9712 |
| structure/bunny | bvh_index | n64 | 252.9 | 1.2577 | 0.9727 |
| structure/bunny | sah | n64 | 274.4 | 1.2728 | 1.0000 |
| structure/bunny | sah_b | n64 | 274.4 | 1.2714 | 0.9992 |
| structure/bunny | tinybvh | n64 | 286.2 | 1.3914 | 1.0617 |
| structure/bunny | bvh_index | wide4 | 254.7 | 1.1968 | 0.9753 |
| structure/bunny | sah | wide4 | 261.4 | 1.2079 | 1.0000 |
| structure/bunny | sah_b | wide4 | 259.1 | 1.2066 | 0.9992 |
| structure/bunny | tinybvh | wide4 | 277.0 | 1.3001 | 1.0453 |

Not measured here: build time (no gate claims it) and the cost of building every candidate tree per mesh. All picked trees of a batch stay resident in one buffer; a tree switch is one uniform.
Screenshots: 450 images with difference images, listed in C:\Users\Gica\Github_Clones\NOSP-\playground\_output\182_gpu_tracer_remeasure\full\08_shots\screenshots.json; 8 differ from the CPU picture. Read them before accepting the run.
