# 182_gpu_tracer_remeasure - measurement summary (quick run)

gate: CONFIRMED by the owner 2026-11-25 (option A of the plan, 'measurement only'): no pass or fail for any winner; the winners' verdicts stay as recorded. The run is VALID when, for every timed mesh, the A/A control (two separate copies of the default SAH tree, timed in the same shuffled rounds) is within 0.25 % of 1 with a half-width of at most 0.5 %, no picture check row differs from the CPU tracer, and the default SAH tree reproduced its winner's recorded cost; an arm whose tree does not reproduce its record is not timed and its row says why. Anything else is INCOMPLETE, as is another GPU than the RTX 3080 or battery power. The per-winner table (the recorded gain holds, shrinks, is gone or reverses on the GPU, or is not feasible) is the result and is never a criterion.

MEASUREMENT ONLY, gate option A confirmed by the owner 2026-11-25 (configs/gate.yaml). PASS here means the measurement is VALID, never that a tree is faster.

GPU: NVIDIA GeForce RTX 3080 Laptop GPU/PCIe/SSE2 (GL 4.3). Timer: one GL_TIME_ELAPSED query around one dispatch; glFinish before each query; no read-back, barrier or sync inside a timed frame. Statistic: per view the median of the timed rounds; a mesh's ratio is the sum of its views' medians over the baseline's; ranges are 95 % bootstraps over whole directions.

Picture checks (bunny, dragon_res4; 3 trees; every layout; 64 x 64 grid and the timed sizes): 0 rows differ from the CPU tracer; 4220 tie pixels (two triangles at the same distance) listed.

## Verdict table: does each winner's recorded gain hold on the GPU?

Ratios are the winner's tree over its baseline (below 1 = faster), GPU frame time at 1920 x 1080 with the 95 % range. holds: the range's upper end is below 1. shrinks: it holds, but the gain is under half the recorded one. gone: the range contains 1. reverses: the lower end is above 1. The winners' own verdicts stay as recorded.

| winner | compared | recorded (CPU) | on the GPU | range | result | meshes |
|---|---|---|---|---|---|---|
| 75 (quick: idea 80's meshes) | picked root-split tree / default SAH | 2.7 % faster (counted cost) | 2.6 % faster | 0.9700 to 0.9786 | **holds** | 2 holds |
| 56 | classifier's root plane / default SAH | n/a (counted cost) | n/a | n/a | not feasible | 0 |
| 62 | classifier's root plane / default SAH | n/a (counted cost, re-jittered rays) | n/a | n/a | not feasible | 0 |
| 47 (H1 / heuristic) | H1 / heuristic, SAH below both | n/a (counted cost) | n/a | n/a | not feasible | 0 |
| 47 (H1 / H0) | H1 / H0, SAH below both | n/a (counted cost) | n/a | n/a | not feasible | 0 |
| 61 (H1 / heuristic) | H1 / heuristic, SAH below both | n/a (counted cost) | n/a | n/a | not feasible | 0 |
| 61 (H1 / H0) | H1 / H0, SAH below both | n/a (counted cost) | n/a | n/a | not feasible | 0 |
| 14 | cheapest binary entrant per view / flatbvh-sah | n/a (counted cost) | n/a | n/a | not feasible | 0 |
| 09 | | | n/a | n/a | not feasible | its recorded cost is a ray count through boxes (RecursiveTreeCost: no closest-hit pruning), not a traversal, so no traced tree can reproduce it; the model's split planes are not stored either. Its heuristic baseline with SAH below is winner 47's heuristic arm, which is timed |
| 14 (oracle entrant) | | | n/a | n/a | not feasible | winner 14's per-view oracle root plane is not recorded, so that entrant is not rebuilt |
| 14 (other entrants) | | | n/a | n/a | not feasible | winner 14's grid, R-tree and oriented-box entrants are not binary trees: they need other shaders (out of scope) |
| 59 | | | n/a | n/a | not feasible | the same tool and cost as winner 09 on 1024 views: not a traversal; see winner 09 |

### Family root (winners 75, 81): the picked root-split tree over the default SAH tree

| mesh | arm / baseline | recorded | GPU 1920 x 1080 | range | GPU 64 x 64 (reported) | result | A/A |
|---|---|---|---|---|---|---|---|
| bunny | pick / sah | 0.9788 | 0.9786 | 0.9699 to 0.9866 | 0.9552 | holds | 0.99867 |
| bunny | plain / sah | 0.9929 | 0.9856 | 0.9797 to 0.9961 | 0.9832 | holds | 0.99867 |
| dragon_res4 | pick / sah | 0.9681 | 0.9700 | 0.9582 to 0.9779 | 0.9570 | holds | 0.99819 |
| dragon_res4 | plain / sah | 0.9866 | 0.9877 | 0.9810 to 0.9945 | 0.9642 | holds | 0.99819 |

### Cost breakdown: root/bunny

Microseconds. No timed frame has a read-back, a barrier or a sync inside it; the barrier, read-back and back-to-back rows are separate samples taken after the timed rounds. Test counts come from the counting build (never timed), on the winners' 64 x 64 ray grid.

| arm | layout | size | stage | p50 | p95 | p99 | samples |
|---|---|---|---|---:|---:|---:|---:|
| pick | n32 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 111.1 | 788.1 | 1112.0 | 16 |
| pick | n32 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 387.6 | 1578.0 | 1684.9 | 180 |
| pick | n32 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.4 | 1.2 | 12.9 | 180 |
| pick | n32 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.2 | 0.2 | 0.4 | 36 |
| pick | n32 | 1920 x 1080 | picture read-back (no timed frame has one) | 4060.8 | 4408.2 | 5478.8 | 36 |
| pick | n32 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 303.1 | 1492.6 | 1571.3 | 36 |
| pick | n32 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 283.3 | 1119.9 | 1685.8 | 180 |
| pick | n32 | 64 x 64 grid | box tests per ray (count) | 4.88 | 30.66 | 31.53 | |
| pick | n32 | 64 x 64 grid | triangle tests per ray (count) | 0.60 | 5.28 | 5.39 | |
| pick | n32 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 186.9 | | | |
| pick | n32 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 84.5 | | | |
| pick | n32 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 122.1 | 0.24 | | 16 trees |
| plain | n32 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 111.1 | 111.1 | 111.1 | 1 |
| plain | n32 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 397.3 | 1604.9 | 1659.3 | 180 |
| plain | n32 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.4 | 1.2 | 14.1 | 180 |
| plain | n32 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.2 | 0.2 | 0.2 | 36 |
| plain | n32 | 1920 x 1080 | picture read-back (no timed frame has one) | 4028.4 | 4309.7 | 4613.5 | 36 |
| plain | n32 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 303.5 | 1522.7 | 1598.0 | 36 |
| plain | n32 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 309.3 | 1634.9 | 1750.8 | 180 |
| plain | n32 | 64 x 64 grid | box tests per ray (count) | 4.88 | 31.38 | 32.11 | |
| plain | n32 | 64 x 64 grid | triangle tests per ray (count) | 0.60 | 5.39 | 5.54 | |
| plain | n32 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 191.6 | | | |
| plain | n32 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 93.8 | | | |
| plain | n32 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 122.1 | 0.26 | | 1 trees |
| sah | n32 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 627.4 | 627.4 | 627.4 | 1 |
| sah | n32 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 408.6 | 1619.0 | 1701.5 | 180 |
| sah | n32 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.4 | 1.2 | 11.2 | 180 |
| sah | n32 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.2 | 0.3 | 0.4 | 36 |
| sah | n32 | 1920 x 1080 | picture read-back (no timed frame has one) | 4040.4 | 4557.1 | 5772.9 | 36 |
| sah | n32 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 304.2 | 1542.0 | 1627.3 | 36 |
| sah | n32 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 258.8 | 1579.6 | 1728.9 | 180 |
| sah | n32 | 64 x 64 grid | box tests per ray (count) | 4.95 | 31.73 | 32.35 | |
| sah | n32 | 64 x 64 grid | triangle tests per ray (count) | 0.61 | 5.28 | 5.48 | |
| sah | n32 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 197.0 | | | |
| sah | n32 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 104.4 | | | |
| sah | n32 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 121.4 | 0.20 | | 1 trees |
| sah_b | n32 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 128.5 | 128.5 | 128.5 | 1 |
| sah_b | n32 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 407.0 | 1627.2 | 1703.0 | 180 |
| sah_b | n32 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.4 | 1.2 | 14.1 | 180 |
| sah_b | n32 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.2 | 0.3 | 0.3 | 36 |
| sah_b | n32 | 1920 x 1080 | picture read-back (no timed frame has one) | 4027.7 | 4228.9 | 4556.6 | 36 |
| sah_b | n32 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 301.6 | 1535.6 | 1628.3 | 36 |
| sah_b | n32 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 269.9 | 1382.9 | 1702.6 | 180 |
| sah_b | n32 | 64 x 64 grid | box tests per ray (count) | 4.95 | 31.73 | 32.35 | |
| sah_b | n32 | 64 x 64 grid | triangle tests per ray (count) | 0.61 | 5.28 | 5.48 | |
| sah_b | n32 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 196.3 | | | |
| sah_b | n32 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 105.4 | | | |
| sah_b | n32 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 121.4 | 0.02 | | 1 trees |
| pick | n64 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 120.5 | 327.9 | 357.0 | 4 |
| pick | n64 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 584.2 | 1702.9 | 1705.8 | 30 |
| pick | n64 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.7 | 16.4 | 17.9 | 30 |
| pick | n64 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.2 | 0.2 | 0.2 | 6 |
| pick | n64 | 1920 x 1080 | picture read-back (no timed frame has one) | 4039.4 | 4188.6 | 4196.4 | 6 |
| pick | n64 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 481.5 | 1499.8 | 1583.8 | 6 |
| pick | n64 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 597.8 | 1755.4 | 1839.5 | 30 |
| pick | n64 | 64 x 64 grid | box tests per ray (count) | 6.12 | 25.56 | 27.11 | |
| pick | n64 | 64 x 64 grid | triangle tests per ray (count) | 0.73 | 4.46 | 4.82 | |
| pick | n64 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 281.7 | | | |
| pick | n64 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 102.7 | | | |
| pick | n64 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 128.6 | 0.25 | | 4 trees |
| plain | n64 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 150.3 | 150.3 | 150.3 | 1 |
| plain | n64 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 606.2 | 1730.6 | 1733.5 | 30 |
| plain | n64 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.6 | 18.0 | 38.5 | 30 |
| plain | n64 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.2 | 0.2 | 0.2 | 6 |
| plain | n64 | 1920 x 1080 | picture read-back (no timed frame has one) | 4030.7 | 4198.0 | 4234.1 | 6 |
| plain | n64 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 488.7 | 1498.1 | 1585.2 | 6 |
| plain | n64 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 802.0 | 1557.3 | 1745.7 | 30 |
| plain | n64 | 64 x 64 grid | box tests per ray (count) | 6.17 | 25.23 | 26.71 | |
| plain | n64 | 64 x 64 grid | triangle tests per ray (count) | 0.74 | 4.40 | 4.74 | |
| plain | n64 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 292.3 | | | |
| plain | n64 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 117.5 | | | |
| plain | n64 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 128.4 | 0.24 | | 1 trees |
| sah | n64 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 1385.2 | 1385.2 | 1385.2 | 1 |
| sah | n64 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 632.8 | 1747.5 | 1750.9 | 30 |
| sah | n64 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.4 | 15.7 | 16.6 | 30 |
| sah | n64 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.2 | 0.3 | 0.3 | 6 |
| sah | n64 | 1920 x 1080 | picture read-back (no timed frame has one) | 4054.7 | 4272.8 | 4325.4 | 6 |
| sah | n64 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 504.2 | 1526.9 | 1612.9 | 6 |
| sah | n64 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 570.5 | 1582.3 | 1734.6 | 30 |
| sah | n64 | 64 x 64 grid | box tests per ray (count) | 6.23 | 25.88 | 27.45 | |
| sah | n64 | 64 x 64 grid | triangle tests per ray (count) | 0.75 | 4.46 | 4.80 | |
| sah | n64 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 305.2 | | | |
| sah | n64 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 128.6 | | | |
| sah | n64 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 127.8 | 0.25 | | 1 trees |
| sah_b | n64 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 118.6 | 118.6 | 118.6 | 1 |
| sah_b | n64 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 634.4 | 1750.4 | 1759.9 | 30 |
| sah_b | n64 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.4 | 12.7 | 16.7 | 30 |
| sah_b | n64 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.2 | 0.3 | 0.3 | 6 |
| sah_b | n64 | 1920 x 1080 | picture read-back (no timed frame has one) | 4022.7 | 4141.4 | 4160.6 | 6 |
| sah_b | n64 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 509.3 | 1537.7 | 1629.2 | 6 |
| sah_b | n64 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 583.7 | 1723.6 | 1795.4 | 30 |
| sah_b | n64 | 64 x 64 grid | box tests per ray (count) | 6.23 | 25.88 | 27.45 | |
| sah_b | n64 | 64 x 64 grid | triangle tests per ray (count) | 0.75 | 4.46 | 4.80 | |
| sah_b | n64 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 305.9 | | | |
| sah_b | n64 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 125.1 | | | |
| sah_b | n64 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 127.8 | 0.06 | | 1 trees |
| pick | wide4 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 100.8 | 624.4 | 697.9 | 4 |
| pick | wide4 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 591.4 | 1558.5 | 1564.3 | 30 |
| pick | wide4 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.5 | 15.5 | 19.9 | 30 |
| pick | wide4 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.2 | 0.5 | 0.6 | 6 |
| pick | wide4 | 1920 x 1080 | picture read-back (no timed frame has one) | 4108.9 | 4195.1 | 4212.5 | 6 |
| pick | wide4 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 515.9 | 1372.7 | 1447.0 | 6 |
| pick | wide4 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 758.9 | 1553.6 | 1828.4 | 30 |
| pick | wide4 | 64 x 64 grid | box tests per ray (count) | 7.63 | 24.79 | 26.15 | |
| pick | wide4 | 64 x 64 grid | triangle tests per ray (count) | 0.73 | 4.40 | 4.74 | |
| pick | wide4 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 285.2 | | | |
| pick | wide4 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 75.5 | | | |
| pick | wide4 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 128.5 | 0.25 | | 4 trees |
| plain | wide4 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 106.5 | 106.5 | 106.5 | 1 |
| plain | wide4 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 606.7 | 1539.6 | 1540.1 | 30 |
| plain | wide4 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.4 | 13.3 | 48.8 | 30 |
| plain | wide4 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.2 | 0.3 | 0.3 | 6 |
| plain | wide4 | 1920 x 1080 | picture read-back (no timed frame has one) | 4088.6 | 4155.9 | 4161.6 | 6 |
| plain | wide4 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 509.8 | 1354.9 | 1423.4 | 6 |
| plain | wide4 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 588.4 | 1576.6 | 1778.9 | 30 |
| plain | wide4 | 64 x 64 grid | box tests per ray (count) | 7.69 | 24.52 | 25.83 | |
| plain | wide4 | 64 x 64 grid | triangle tests per ray (count) | 0.73 | 4.38 | 4.72 | |
| plain | wide4 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 292.6 | | | |
| plain | wide4 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 97.0 | | | |
| plain | wide4 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 126.9 | 0.24 | | 1 trees |
| sah | wide4 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 776.3 | 776.3 | 776.3 | 1 |
| sah | wide4 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 633.9 | 1589.9 | 1599.3 | 30 |
| sah | wide4 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.4 | 13.8 | 16.4 | 30 |
| sah | wide4 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.2 | 0.3 | 0.3 | 6 |
| sah | wide4 | 1920 x 1080 | picture read-back (no timed frame has one) | 4027.7 | 5697.6 | 6126.8 | 6 |
| sah | wide4 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 525.8 | 1405.7 | 1484.4 | 6 |
| sah | wide4 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 555.0 | 1731.2 | 1822.8 | 30 |
| sah | wide4 | 64 x 64 grid | box tests per ray (count) | 7.74 | 25.16 | 26.57 | |
| sah | wide4 | 64 x 64 grid | triangle tests per ray (count) | 0.74 | 4.43 | 4.76 | |
| sah | wide4 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 305.7 | | | |
| sah | wide4 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 108.0 | | | |
| sah | wide4 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 126.9 | 0.25 | | 1 trees |
| sah_b | wide4 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 122.8 | 122.8 | 122.8 | 1 |
| sah_b | wide4 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 635.4 | 1588.0 | 1601.2 | 30 |
| sah_b | wide4 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.7 | 14.5 | 17.2 | 30 |
| sah_b | wide4 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.2 | 0.3 | 0.3 | 6 |
| sah_b | wide4 | 1920 x 1080 | picture read-back (no timed frame has one) | 3989.4 | 4054.0 | 4058.8 | 6 |
| sah_b | wide4 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 520.1 | 1393.9 | 1469.7 | 6 |
| sah_b | wide4 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 616.5 | 1822.9 | 1841.5 | 30 |
| sah_b | wide4 | 64 x 64 grid | box tests per ray (count) | 7.74 | 25.16 | 26.57 | |
| sah_b | wide4 | 64 x 64 grid | triangle tests per ray (count) | 0.74 | 4.43 | 4.76 | |
| sah_b | wide4 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 306.4 | | | |
| sah_b | wide4 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 115.3 | | | |
| sah_b | wide4 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 126.9 | 0.06 | | 1 trees |

### Cost breakdown: root/dragon_res4

Microseconds. No timed frame has a read-back, a barrier or a sync inside it; the barrier, read-back and back-to-back rows are separate samples taken after the timed rounds. Test counts come from the counting build (never timed), on the winners' 64 x 64 ray grid.

| arm | layout | size | stage | p50 | p95 | p99 | samples |
|---|---|---|---|---:|---:|---:|---:|
| pick | n32 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 472.1 | 783.4 | 795.5 | 8 |
| pick | n32 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 446.0 | 1665.2 | 1739.0 | 180 |
| pick | n32 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.4 | 1.2 | 18.4 | 180 |
| pick | n32 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.2 | 0.3 | 0.4 | 36 |
| pick | n32 | 1920 x 1080 | picture read-back (no timed frame has one) | 4069.5 | 4316.8 | 5370.0 | 36 |
| pick | n32 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 306.4 | 1457.5 | 1651.0 | 36 |
| pick | n32 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 372.6 | 1420.6 | 1898.1 | 180 |
| pick | n32 | 64 x 64 grid | box tests per ray (count) | 4.50 | 27.56 | 29.95 | |
| pick | n32 | 64 x 64 grid | triangle tests per ray (count) | 0.45 | 4.04 | 4.38 | |
| pick | n32 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 215.1 | | | |
| pick | n32 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 139.5 | | | |
| pick | n32 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 272.9 | 0.38 | | 8 trees |
| plain | n32 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 171.0 | 171.0 | 171.0 | 1 |
| plain | n32 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 455.7 | 1708.2 | 1767.9 | 180 |
| plain | n32 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.4 | 1.2 | 13.1 | 180 |
| plain | n32 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.2 | 0.3 | 0.3 | 36 |
| plain | n32 | 1920 x 1080 | picture read-back (no timed frame has one) | 4060.1 | 4175.3 | 4292.0 | 36 |
| plain | n32 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 312.7 | 1491.2 | 1665.2 | 36 |
| plain | n32 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 367.8 | 1427.7 | 1757.5 | 180 |
| plain | n32 | 64 x 64 grid | box tests per ray (count) | 4.57 | 28.45 | 30.66 | |
| plain | n32 | 64 x 64 grid | triangle tests per ray (count) | 0.45 | 4.01 | 4.38 | |
| plain | n32 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 219.8 | | | |
| plain | n32 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 143.0 | | | |
| plain | n32 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 272.2 | 0.36 | | 1 trees |
| sah | n32 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 648.9 | 648.9 | 648.9 | 1 |
| sah | n32 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 461.8 | 1693.0 | 1781.4 | 180 |
| sah | n32 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.4 | 1.2 | 14.4 | 180 |
| sah | n32 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.2 | 0.3 | 0.4 | 36 |
| sah | n32 | 1920 x 1080 | picture read-back (no timed frame has one) | 4069.7 | 4381.0 | 5701.9 | 36 |
| sah | n32 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 323.1 | 1503.4 | 1686.5 | 36 |
| sah | n32 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 317.9 | 1387.9 | 1817.8 | 180 |
| sah | n32 | 64 x 64 grid | box tests per ray (count) | 4.63 | 29.16 | 31.13 | |
| sah | n32 | 64 x 64 grid | triangle tests per ray (count) | 0.45 | 4.11 | 4.42 | |
| sah | n32 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 222.7 | | | |
| sah | n32 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 138.7 | | | |
| sah | n32 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 274.2 | 0.40 | | 1 trees |
| sah_b | n32 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 570.0 | 570.0 | 570.0 | 1 |
| sah_b | n32 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 463.9 | 1698.9 | 1778.7 | 180 |
| sah_b | n32 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.4 | 1.2 | 16.4 | 180 |
| sah_b | n32 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.2 | 0.3 | 0.5 | 36 |
| sah_b | n32 | 1920 x 1080 | picture read-back (no timed frame has one) | 4068.6 | 4584.5 | 4709.5 | 36 |
| sah_b | n32 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 321.7 | 1502.3 | 1685.1 | 36 |
| sah_b | n32 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 316.9 | 1148.9 | 1758.6 | 180 |
| sah_b | n32 | 64 x 64 grid | box tests per ray (count) | 4.63 | 29.16 | 31.13 | |
| sah_b | n32 | 64 x 64 grid | triangle tests per ray (count) | 0.45 | 4.11 | 4.42 | |
| sah_b | n32 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 223.7 | | | |
| sah_b | n32 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 142.2 | | | |
| sah_b | n32 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 274.2 | 0.07 | | 1 trees |
| pick | n64 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 484.4 | 670.3 | 686.9 | 3 |
| pick | n64 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 804.9 | 1730.1 | 1746.6 | 30 |
| pick | n64 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.7 | 18.8 | 20.2 | 30 |
| pick | n64 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.2 | 0.3 | 0.3 | 6 |
| pick | n64 | 1920 x 1080 | picture read-back (no timed frame has one) | 4706.8 | 4905.0 | 4923.9 | 6 |
| pick | n64 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 523.0 | 1534.6 | 1620.6 | 6 |
| pick | n64 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 827.6 | 1856.3 | 1882.9 | 30 |
| pick | n64 | 64 x 64 grid | box tests per ray (count) | 5.69 | 24.38 | 26.14 | |
| pick | n64 | 64 x 64 grid | triangle tests per ray (count) | 0.55 | 3.49 | 3.79 | |
| pick | n64 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 388.1 | | | |
| pick | n64 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 281.9 | | | |
| pick | n64 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 287.2 | 0.40 | | 3 trees |
| plain | n64 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 167.4 | 167.4 | 167.4 | 1 |
| plain | n64 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 810.0 | 1763.3 | 1779.1 | 30 |
| plain | n64 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.7 | 18.1 | 42.4 | 30 |
| plain | n64 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.2 | 0.2 | 0.2 | 6 |
| plain | n64 | 1920 x 1080 | picture read-back (no timed frame has one) | 4777.1 | 4968.5 | 4976.4 | 6 |
| plain | n64 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 538.6 | 1539.8 | 1622.4 | 6 |
| plain | n64 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 771.5 | 1775.6 | 1876.2 | 30 |
| plain | n64 | 64 x 64 grid | box tests per ray (count) | 5.72 | 24.81 | 26.63 | |
| plain | n64 | 64 x 64 grid | triangle tests per ray (count) | 0.55 | 3.49 | 3.78 | |
| plain | n64 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 390.6 | | | |
| plain | n64 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 271.4 | | | |
| plain | n64 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 286.5 | 0.47 | | 1 trees |
| sah | n64 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 486.4 | 486.4 | 486.4 | 1 |
| sah | n64 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 806.4 | 1775.2 | 1775.6 | 30 |
| sah | n64 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.6 | 19.4 | 39.4 | 30 |
| sah | n64 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.2 | 0.2 | 0.2 | 6 |
| sah | n64 | 1920 x 1080 | picture read-back (no timed frame has one) | 4693.1 | 4795.0 | 4812.0 | 6 |
| sah | n64 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 556.7 | 1573.2 | 1653.1 | 6 |
| sah | n64 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 737.6 | 1730.0 | 1784.8 | 30 |
| sah | n64 | 64 x 64 grid | box tests per ray (count) | 5.79 | 25.09 | 26.91 | |
| sah | n64 | 64 x 64 grid | triangle tests per ray (count) | 0.57 | 3.50 | 3.79 | |
| sah | n64 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 388.9 | | | |
| sah | n64 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 249.7 | | | |
| sah | n64 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 288.6 | 0.36 | | 1 trees |
| sah_b | n64 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 593.6 | 593.6 | 593.6 | 1 |
| sah_b | n64 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 823.8 | 1774.2 | 1788.4 | 30 |
| sah_b | n64 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.5 | 17.8 | 20.2 | 30 |
| sah_b | n64 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.2 | 0.2 | 0.2 | 6 |
| sah_b | n64 | 1920 x 1080 | picture read-back (no timed frame has one) | 4648.6 | 5025.5 | 5072.5 | 6 |
| sah_b | n64 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 573.6 | 1555.5 | 1632.5 | 6 |
| sah_b | n64 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 808.0 | 1594.9 | 1786.2 | 30 |
| sah_b | n64 | 64 x 64 grid | box tests per ray (count) | 5.79 | 25.09 | 26.91 | |
| sah_b | n64 | 64 x 64 grid | triangle tests per ray (count) | 0.57 | 3.50 | 3.79 | |
| sah_b | n64 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 397.3 | | | |
| sah_b | n64 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 250.2 | | | |
| sah_b | n64 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 288.6 | 0.10 | | 1 trees |
| pick | wide4 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 483.6 | 783.9 | 810.6 | 3 |
| pick | wide4 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 760.8 | 1625.6 | 1638.2 | 30 |
| pick | wide4 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.6 | 16.0 | 21.1 | 30 |
| pick | wide4 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.2 | 0.2 | 0.2 | 6 |
| pick | wide4 | 1920 x 1080 | picture read-back (no timed frame has one) | 4686.4 | 4828.1 | 4832.0 | 6 |
| pick | wide4 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 573.8 | 1419.4 | 1486.3 | 6 |
| pick | wide4 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 783.9 | 1705.4 | 1875.0 | 30 |
| pick | wide4 | 64 x 64 grid | box tests per ray (count) | 7.35 | 24.28 | 25.86 | |
| pick | wide4 | 64 x 64 grid | triangle tests per ray (count) | 0.55 | 3.48 | 3.77 | |
| pick | wide4 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 366.9 | | | |
| pick | wide4 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 187.0 | | | |
| pick | wide4 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 275.7 | 0.40 | | 3 trees |
| plain | wide4 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 192.8 | 192.8 | 192.8 | 1 |
| plain | wide4 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 781.3 | 1624.6 | 1629.5 | 30 |
| plain | wide4 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.7 | 33.6 | 47.3 | 30 |
| plain | wide4 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.2 | 0.2 | 0.2 | 6 |
| plain | wide4 | 1920 x 1080 | picture read-back (no timed frame has one) | 4739.8 | 4892.8 | 4915.7 | 6 |
| plain | wide4 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 550.5 | 1439.8 | 1511.9 | 6 |
| plain | wide4 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 764.2 | 1832.8 | 1855.6 | 30 |
| plain | wide4 | 64 x 64 grid | box tests per ray (count) | 7.37 | 24.66 | 26.31 | |
| plain | wide4 | 64 x 64 grid | triangle tests per ray (count) | 0.54 | 3.48 | 3.78 | |
| plain | wide4 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 376.8 | | | |
| plain | wide4 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 230.8 | | | |
| plain | wide4 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 273.3 | 0.47 | | 1 trees |
| sah | wide4 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 475.9 | 475.9 | 475.9 | 1 |
| sah | wide4 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 762.4 | 1661.5 | 1684.5 | 30 |
| sah | wide4 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.6 | 17.9 | 18.9 | 30 |
| sah | wide4 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.2 | 0.2 | 0.2 | 6 |
| sah | wide4 | 1920 x 1080 | picture read-back (no timed frame has one) | 4733.8 | 6269.9 | 6643.2 | 6 |
| sah | wide4 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 567.6 | 1439.4 | 1508.6 | 6 |
| sah | wide4 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 863.8 | 1715.8 | 1754.2 | 30 |
| sah | wide4 | 64 x 64 grid | box tests per ray (count) | 7.44 | 24.87 | 26.50 | |
| sah | wide4 | 64 x 64 grid | triangle tests per ray (count) | 0.57 | 3.49 | 3.78 | |
| sah | wide4 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 367.7 | | | |
| sah | wide4 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 194.8 | | | |
| sah | wide4 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 278.4 | 0.36 | | 1 trees |
| sah_b | wide4 | 1920 x 1080 | tree upload (two buffer writes + glFinish), per tree, outside the frame | 742.2 | 742.2 | 742.2 | 1 |
| sah_b | wide4 | 1920 x 1080 | traversal dispatch (GPU timer query around the one dispatch) | 765.4 | 1657.0 | 1665.9 | 30 |
| sah_b | wide4 | 1920 x 1080 | host submit (root uniform + query + dispatch call) | 0.8 | 18.0 | 39.4 | 30 |
| sah_b | wide4 | 1920 x 1080 | memory barrier (host call; no timed frame has one) | 0.2 | 0.2 | 0.2 | 6 |
| sah_b | wide4 | 1920 x 1080 | picture read-back (no timed frame has one) | 4727.7 | 4862.6 | 4876.3 | 6 |
| sah_b | wide4 | 1920 x 1080 | dispatch, same tree back to back (per frame) | 557.4 | 1439.6 | 1508.9 | 6 |
| sah_b | wide4 | 1920 x 1080 | everything else: the glFinish before each timed frame (measurement only) | 829.0 | 1780.6 | 1877.5 | 30 |
| sah_b | wide4 | 64 x 64 grid | box tests per ray (count) | 7.44 | 24.87 | 26.50 | |
| sah_b | wide4 | 64 x 64 grid | triangle tests per ray (count) | 0.57 | 3.49 | 3.78 | |
| sah_b | wide4 | 1920 x 1080 | GPU time per million rays (from the dispatch p50) | 369.1 | | | |
| sah_b | wide4 | 1920 x 1080 | a frame after a tree switch minus a back-to-back frame | 208.0 | | | |
| sah_b | wide4 | | tree on the GPU, KiB (median) / CPU build, ms (median) | 278.4 | 0.10 | | 1 trees |

Cost breakdowns of the other meshes are in the score stage's scores.json (every unit, every arm).

## Reported layouts (n64, wide4): never part of a verdict

| unit | arm | layout | median frame, us | against n32 | against the default SAH tree in the same layout |
|---|---|---|---:|---:|---:|
| root/bunny | pick | n32 | 399.9 | 1.0000 | 0.9621 |
| root/bunny | plain | n32 | 403.5 | 1.0000 | 0.9780 |
| root/bunny | sah | n32 | 417.3 | 1.0000 | 1.0000 |
| root/bunny | sah_b | n32 | 416.3 | 1.0000 | 0.9962 |
| root/bunny | pick | n64 | 584.2 | 1.4015 | 0.9500 |
| root/bunny | plain | n64 | 604.7 | 1.4107 | 0.9721 |
| root/bunny | sah | n64 | 632.8 | 1.4193 | 1.0000 |
| root/bunny | sah_b | n64 | 629.8 | 1.4215 | 0.9977 |
| root/bunny | pick | wide4 | 590.8 | 1.3390 | 0.9491 |
| root/bunny | plain | wide4 | 607.2 | 1.3379 | 0.9641 |
| root/bunny | sah | wide4 | 634.4 | 1.3572 | 1.0000 |
| root/bunny | sah_b | wide4 | 635.9 | 1.3632 | 1.0006 |
| root/dragon_res4 | pick | n32 | 505.9 | 1.0000 | 0.9765 |
| root/dragon_res4 | plain | n32 | 503.8 | 1.0000 | 0.9923 |
| root/dragon_res4 | sah | n32 | 512.0 | 1.0000 | 1.0000 |
| root/dragon_res4 | sah_b | n32 | 507.9 | 1.0000 | 0.9969 |
| root/dragon_res4 | pick | n64 | 801.3 | 1.4470 | 0.9791 |
| root/dragon_res4 | plain | n64 | 797.7 | 1.4398 | 0.9900 |
| root/dragon_res4 | sah | n64 | 811.5 | 1.4432 | 1.0000 |
| root/dragon_res4 | sah_b | n64 | 820.7 | 1.4525 | 1.0033 |
| root/dragon_res4 | pick | wide4 | 758.3 | 1.3649 | 0.9811 |
| root/dragon_res4 | plain | wide4 | 780.8 | 1.3557 | 0.9903 |
| root/dragon_res4 | sah | wide4 | 770.6 | 1.3585 | 1.0000 |
| root/dragon_res4 | sah_b | wide4 | 770.6 | 1.3596 | 0.9977 |

Not measured here: build time (no gate claims it) and the cost of building every candidate tree per mesh. All picked trees of a batch stay resident in one buffer; a tree switch is one uniform.
Screenshots: 36 images with difference images, listed in C:\Users\Gica\Github_Clones\NOSP-\playground\_output\182_gpu_tracer_remeasure\quick\08_shots\screenshots.json; 0 differ from the CPU picture. Read them before accepting the run.

Full-run estimate from this quick run: about 83 minutes.
