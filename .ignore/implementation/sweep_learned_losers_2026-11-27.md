# Sweep of the older learned losers for measured room (2026-11-27)

Read-only pass over `doc/ideas/catalog.json`, the book pages and a few run summaries (todo: sweep-learned-losers-for-room).
Nothing was run. A list for the owner; no idea is opened by this file.

| Idea | Learned arm achieved | Oracle / best possible recorded | Fail class | Real room |
|---|---|---|---|---|
| 100, 134-136 node pruning | 3 / 10 / 18 % faster than back-face; inference 80-370 us per view, not counted | none recorded | superseded, inference uncounted | none over winners 125/145 |
| 102 node level of detail | exact tie with the distance rule | none recorded | broken test (whole-mesh labels, the walk stops at the root) | unknown |
| 106, 140, 153 tiled lights | 59-62 % faster uncounted; counted, 3.4 times slower | binned baseline 23 times faster than brute force (148) | inference too slow, weak baseline | none for a network; winner 164 took it |
| 148 tiled lights table | INCOMPLETE: table covers 33 % of views | recorded room 0.73 | data too thin (coverage) | done by winner 164 |
| 107 depth slices | not run | timed headroom about 0 % | no room | 0 % |
| 108 froxels | 20 % faster than fixed grid, but a constant level is 3 % faster than the network | none recorded | baseline near optimal | 0 % for the network |
| 26, 53, 178 path swap | no model trained | free swaps 0.9-1.7 % (bunny); -5 % at the gate's swap price | no room so far | at most 1.7 %; 178 not run |
| 105 streaming prefetch | 50-90 % slower than load on demand | none recorded | model too weak; control also failed | unknown |
| 126 free-view masks | not run; predicted pose usable on 0.2 % of frames | none recorded | model too weak | folded into winner 149 |
| 16, 130 view parameters | 1.6 % and 0.19 % worse than SAH | none as a figure | model too weak (offset head) | done by winner 157 |
| 129 offset, kNN and trees | kNN 0.415 against 0.514 needed; tree arm unusable on 253 of 900 views | at most 0.34 % in time (156) | no room; tree arm broken | 0.3 % |
| 18-24, 63, 64, 177 high-depth mesh | 177: 4.3 % under SAH, FAIL 0 of 8 | oracle 5.4 %; nearest-view lookup 5.2 % | a lookup matches | about 0.1 % over the lookup |
| 17, 49, 50, 31 cross-mesh | 19 % above optimal; 24 % worse than no descriptor; 3 of 15; 74 % worse | none recorded | data too thin (5 meshes, 320 rows) | unknown |
| 39, 38, 08 | no model trained | oracle 0.57 %, 0.011 %, 0.32 % | no room | under 1 % |
| 01-05 root split families | 01: 1.4 % worse than SAH | headroom -2.2 to +1.2 % | no room | about 1 % |
| 10-13, 25, 52 cells and depth | no model | 52: -11.3 % net after overhead | no room | 0 % |
| 43, 60 rollback | 2.5 % over its own tree, equal to SAH | oracle 2.3-2.6 % over no rollback | nested baseline | 0 % against SAH |
| 40, 44, 46, 141, 142, 144 structure pick | 40 picked the global best every view; 141 passed 4 of 6 | oracle 5.7 % counted, 0.2-0.34 % in time | no room | 0.3 % |
| 51, 58, 66-69, 74, 76 classifier line | 51 surrogate 0.50 against 0.72-0.76 | 76: 0.41 % | no room | under 0.5 % |
| 48, 54 | 48: 0.3 % worse; 54: 0.3-0.9 % better than members | none recorded | no room; 54 inference over budget | under 1 % |
| 15 path lookup | off-path probe failed | none recorded | other | unknown |
| 99, 121, 122, 155, 127, 131, 158 live masks and onion | 17 times slower; 9-34 % slower; hit rates 41 / 4 / 0 % | fixed mask at 10-25 % of whole-mesh time (125) | inference too slow / wrong device | done by winners 125, 160, 165 |
| 101 query skip | "PASS" with 0 queries issued | none recorded | broken test | unknown |
| 103, 114, 115 ray skip, picking | 0.99-1.03; 1-5 % slower | none recorded | no room | 0 % |
| 104, 112 draw order, state sort | tie; 13-36 % slower | none recorded | baseline near optimal | 0 % |
| 109, 150 shadow casters | 0/3; live GPU network 3.7 times slower | oracle keeps 8-27 % of groups against the frustum's 45-78 % | inference too slow | large in groups; winners 146/162 took it with a table |
| 111, 139 instance culling | cull 61 % faster, inference 14 times the saving; table 51 % | geometry-filled table 54 % | inference too slow | 0 % for a network |
| 116 broad phase | 57-72 % slower, candidate pairs cut 38-55 % | none recorded | wrong format (bookkeeping) | pair cut is real; time room not recorded |
| 117, 110, 120 | 117 keeps the full radius; 120 inference 5 times the walk | none recorded | no room | 0 % |
| 119 reflection probes | 10-14 % lower image error than the best constant, same GPU time | none recorded | a quality result, not speed | 10-14 %, already measured |
| 124, 154, 159 part level of detail | 1 of 3 tiers; live network 7 times slower | best labels 27 % faster, but 25-55 % of views under the quality floor | labels thin, inference too slow | 27 % only if the floor is relaxed |
| 179 curved field | 30.5 % skipped on dragon_res1, 3.0 % on T500k_1 | per-view ceiling 13.1 % on T500k_1 | gate mixed mesh kinds | done by winner 183 |

## Ranked: real, measured room

1. **119 reflection probes** (10-14 % lower error): random forest or boosted trees on the 5 camera features; it only lacks a gate that accepts a quality win.
2. **109 / 150 shadow casters** (oracle keeps about a third of what the frustum keeps): boosted trees per light-pose cell, baked into a table; the gap between winner 146's table and the oracle is not measured yet.
3. **116 broad phase** (38-55 % fewer pairs): random forest baked to a per-region table; the loss was bookkeeping.
4. **124 / 154 part level of detail** (27 % with best labels): boosted trees with quality-margin labels; only if a stated quality loss is accepted.
5. **17 / 49 / 50 cross-mesh** (room unknown, data thin): a graph network over tree nodes, after many more meshes.
6. **105 streaming prefetch** (room unknown): velocity inputs first; needs an oracle count first.
7. **26 / 178 path swap** (at most 1.7 %): run 178's stage 1 on the large dragon first.
8. **177 high-depth mesh** (about 1 %): keep the nearest-view lookup.

## Not verified

- 177: the catalog says NOT RUN, its README and output record FAIL 0 of 8 (2026-11-25).
- 178: only a quick wiring run exists.
- 44 / 46 oracle: 5.7 % in the verdict file against about 4.4 % in the catalog.
- 43: 0.970-0.973 in the decisions file against 0.976-0.979 in the verdict file.
- 102: the catalog says "model", the audit says training data.
- 109 / 150: the cause is unresolved in the record (inference cost or a poor keep list).
- 148: the meaning of "room 0.7336" was not checked. 115, 127: numbers recorded as unknown.
- No oracle found for 100, 102, 105, 108, 116, 119.
- Not opened beyond the catalog note: 06, 07, 27-30, 32-37, 45, 55, 89-98, 123.
