# Family comparison on the bunny: guard check and per-level wins (2026-10-16)

Tool: `build/bin/nosp_family_compare` with the new `--mesh` (guard check; angle histograms when free_oriented is present) and `--hier` (per-level wins). Code: `src/spatial/FamilyCompareChecks.cpp`; tests: CTest `family_compare_checks`.

## Guard check on the full playground datasets (6000 views each, 64x64 rays)

| dataset (`playground/_cache/datasets/bunny_v1000_r64_seed1337_shells0.4-0.6-1-2-4-8_fam-*.nospds`) | winners re-classified | guard violations |
|---|---:|---:|
| camera_frame | 12000 | 0 |
| free_oriented | 12000 | 0 |
| pca | 12000 | 0 |
| view_depth (camera_to_far, 64) | 12000 | 0 |

(12000 = 6000 views x {axis, the extra family}.) Negative check: a copy of the pca dataset with candidate 0 (left 4918 / right 50 triangles, under the 5 % guard) injected as view 0's winner exits 4 and lists exactly that view.

## Per-level hierarchical wins

Source: `playground/_cache/datasets/bunny_v1000_r64_seed1337_fixed.nospds.d3_all.hier` (1000 views, .hier v2). A win is the family the labeler chose at an internal node (first minimum across families).

| depth | internal nodes | axis wins | view_depth wins | camera_frame wins | free_oriented wins | pca wins |
|---:|---:|---:|---:|---:|---:|---:|
| 0 | 1000 | 826 (82.6 %) | 1 (0.1 %) | 16 (1.6 %) | 157 (15.7 %) | 0 (0.0 %) |
| 1 | 2000 | 1288 (64.4 %) | 2 (0.1 %) | 53 (2.6 %) | 484 (24.2 %) | 173 (8.7 %) |
| 2 | 4000 | 2563 (64.1 %) | 10 (0.2 %) | 145 (3.6 %) | 996 (24.9 %) | 286 (7.2 %) |

Mean gap of each family's best to the node best, over the nodes where it has a finite best (0 = it is the winner everywhere):

| depth | axis | view_depth | camera_frame | free_oriented | pca |
|---:|---:|---:|---:|---:|---:|
| 0 | +0.039 % (1000) | +5.183 % (1000) | +2.540 % (1000) | +0.368 % (1000) | +4.050 % (1000) |
| 1 | +0.218 % (2000) | +6.099 % (2000) | +3.258 % (2000) | +0.349 % (2000) | +2.226 % (2000) |
| 2 | +0.195 % (4000) | +6.209 % (4000) | +3.022 % (4000) | +0.400 % (4000) | +1.924 % (4000) |

Reading: at the root the axis family wins 82.6 % of the 1000 views; below the root its share falls to about 64 % while free_oriented (about 24-25 %) and pca (7-9 %) take most of the rest. Where axis loses, it loses narrowly: its mean gap divided by the share of nodes it does not win is 0.039/0.174 = 0.22 % at depth 0, 0.218/0.356 = 0.61 % at depth 1 and 0.195/0.359 = 0.54 % at depth 2 (derived from the table).
