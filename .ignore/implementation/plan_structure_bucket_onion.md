# Plan: idea 71 rebuilt: a bucket of spatial partitioning families on one mesh, chosen per camera view by k-means view buckets, with an onion switch, judged per mesh category against each family (idea 133)

**Plan Status:** PLANNED 2026-11-15 (owner request). Gate in section 2 PROPOSED, [ambigious] [need revision]: the owner confirms it by multiple choice before any run. Folder: `playground/133_structure_bucket_onion/`. Backlog: `structure-bucket-onion`. Lineage: a variant of idea 71 (owner 2026-11-15: its k-means structure swap, rebuilt with the keying fixed, a bucket of all families and the onion switch). It also builds on: idea 14 (the winner is view-dependent, index 0.40), 65 and 73 (direction and direction x distance tables), 71 (k-means on position, FAIL 1/3: the lesson on keying), 72 (the partitioner panel), 85 and 88 (mesh categories), 128 (direction keying, planned) and 131 (the onion anchor gate).

## 1. Idea (owner's words, cleaned up)

One mesh, n spatial partitionings of it built once and kept resident: a **bucket of structures**, each a different family (idea 72's panel: SAH BVH, LBVH, octree, uniform grid, k-d tree, sparse spatial hash, and the root-split BVH of idea 75). Camera space is cut into view buckets by **k-means clustering**; each view bucket learns which structure is best for the views it holds (lowest pooled traversal cost over its training views). **Inference is a lookup:** camera view -> nearest centroid -> bucket index -> structure. On top, the **onion optimisation** decides when to switch: the current structure is kept while the camera stays inside its bucket's validity envelope (idea 131's anisotropic rule, calibrated on training paths), so a camera hovering on a bucket border does not thrash between structures, and the lookup itself is skipped on hits.

Lessons applied:
- k-means on **view direction and distance band**, not raw x, y, z (in raw position the far shell (8 R) spreads about 20 x wider than the near one (0.4 R), so k-means spends its buckets on far cameras and lumps the near ones, where the best structure changes most; idea 71 mixed the two; the audit found direction keying would pass 71's gate, claim P), with the number of clusters chosen on training views only.
- The **swap is counted**: structures are resident, so a swap is a pointer change, but its cache effect is measured on paths, and the memory of n structures is reported.
- An **oracle per-view selector** (the best structure per view, chosen on the test views) is reported as the ceiling (idea 65's oracle could not clear its 0.97 bar: headroom first).

## 2. Gate (PROPOSED, [ambigious] [need revision])

> for every mesh category of idea 85 (single objects, architecture, clutter, interior; at least 6 meshes each), on each mesh's held-out views (idea 89's far-cap protocol over all distance shells) and held-out camera paths (8 per mesh, 240 frames), and for EACH single family F of the panel taken one at a time: the median over the category's meshes of the pooled traversal cost of the bucketed selector (with the onion switch) over that of F alone, < 1, and the upper end of its 95 % bootstrap CI over whole directions (10000 resamples, seed 20261109), resampled jointly across the category's meshes, < 1, taking each mesh's worst of 3 seeds (the k-means seed). The selector passes a category only if it beats every family of the panel there. Traversal cost is the counted cost of idea 72's tool on the same rays (deterministic, no timing noise), with a timed confirmation on one mesh per category reported only. INCOMPLETE if a category has fewer than 6 measured meshes or a family is missing on any view. A PASS where a single global structure choice per mesh (no buckets) or the direction-only table (idea 65's keying) is at least as good is recorded unearned with the verdict kept. Reported: the oracle selector, buckets per mesh, swaps per path, structure memory, per-family ratios, the onion's lookup skip rate.

Notes: "beats each family one at a time, averaged over the mesh category" is the owner's test (2026-11-15); the counted cost avoids idea 85's A/A noise (its A/A half-width was 0.912 % on one mesh).

## 3. Design and stages

| Stage | What | Outputs |
|---|---|---|
| `source` | pins: idea 72's panel tool and members, idea 85's 48 meshes and categories, idea 89's view protocol | checked pins |
| `panel` | build every family once per mesh (idea 72's tool), record the counted cost per view per family on training and held-out views (reuse idea 72/85 records where they match) | `costs_*.bin` |
| `buckets` | `train_view_buckets`: k-means on (direction, log distance) of training views, k chosen on a training split; each bucket's best family by pooled cost | `buckets_*.json` |
| `envelopes` | the onion envelope per bucket on training paths (idea 131's rule) | `envelopes_*.bin` |
| `guard` | the buckets must not all pick the same family (else the single-global arm is the result), every mesh collected first | `guard_report.json` |
| `score` | per category and family: pooled ratios, CI, unearned marks; paths: swaps and skip rate | `scores.json` |
| `confirm` | one timed mesh per category (reported only) | `timed_*.csv` |
| `summary` | `gate_summary.md` with the failure breakdown (which family it fails to beat, where, by how much) | verdict |

## 4. Cost

Panel costs: 48 meshes x 7 families x a few thousand views, counted (minutes to an hour, mostly recorded already by ideas 72 and 85). k-means and envelopes: minutes. Timed confirmation: about 1 h. Memory: 7 structures per mesh resident (reported).

## 5. What this does not say

- Counted traversal cost, not frame time; the timed confirmation is reported only.
- The panel decides the ceiling: a family missing from the panel cannot be beaten or chosen.
- Categories come from idea 85's labels; a mislabelled mesh moves between categories.

## 6. Conditional follow-up

If this passes, it joins `onion-adoption-candidates` as evidence that the onion switch helps structure selection.

## 7. Execution log

2026-11-15: planned at the owner's request; not coded.
