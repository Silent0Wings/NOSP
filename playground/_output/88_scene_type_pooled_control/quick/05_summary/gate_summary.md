# 88_scene_type_pooled_control - gate summary (quick run)

gate: for every category (architecture, clutter, interior), on idea 85's 8 new meshes of that category and its 24 new single-object meshes (8 each of organic, thin and lowpoly), on the held-out unseen directions (cap_holdout): the median over the category's meshes of pooled median traversal time of idea 75's per-view pick / pooled median traversal time of the default SAH tree, divided by the same median over the single-object meshes, < 1, and the upper end of its 95 % bootstrap CI over meshes < 1. For each of the six types, the median over its 8 meshes of the A/A ratio of two separate copies of the default SAH tree must be within 0.25 % of 1, with a 95 % bootstrap CI over meshes of half-width at most 0.5 %; if any type fails this, the verdict is INCOMPLETE, recorded BLOCKED.

Gate declared before any code or run (plan_scene_type_pooled_control.md section 2).

## The A/A control per type (read first)

Median of the type's meshes' A/A ratios, with a 95 % percentile CI over those meshes. A type fails when its median is more than 0.25 % from 1 or its CI half-width is above 0.5 %.

| type | meshes | median A/A | CI lower | CI upper | half-width | fails | meshes over idea 85's per-mesh rule |
|---|---:|---:|---:|---:|---:|---|---:|
| architecture | 1 | 0.9991 | 0.9991 | 0.9991 | 0.000 % | pass | 0 |
| clutter | 1 | 0.9973 | 0.9973 | 0.9973 | 0.000 % | FAIL | 1 |
| interior | 1 | 1.0061 | 1.0061 | 1.0061 | 0.000 % | FAIL | 1 |
| organic | 1 | 0.9938 | 0.9938 | 0.9938 | 0.000 % | FAIL | 1 |
| thin | 1 | 0.9849 | 0.9849 | 0.9849 | 0.000 % | FAIL | 1 |
| lowpoly | 1 | 0.9980 | 0.9980 | 0.9980 | 0.000 % | pass | 0 |

The statistic is the category's median time ratio over the single-object meshes' median. Below 1 means the category gains more.

| category | meshes | single-object meshes | median pick/SAH | single-object median | statistic | CI upper | gate |
|---|---:|---:|---:|---:|---:|---:|---|
| architecture | 1 | 3 | 1.0039 | 0.9614 | 1.0443 | 1.0707 | fail |
| clutter | 1 | 3 | 0.9832 | 0.9614 | 1.0227 | 1.0485 | fail |
| interior | 1 | 3 | 0.9807 | 0.9614 | 1.0201 | 1.0459 | fail |

## The same statistic against plain bvh-index (reported, not gated)

This isolates the pick from `bvh-index` itself.

| category | median pick/plain | single-object median | statistic | CI lower | CI upper |
|---|---:|---:|---:|---:|---:|
| architecture | 1.0020 | 0.9905 | 1.0115 | 1.0013 | 1.0287 |
| clutter | 0.9748 | 0.9905 | 0.9841 | 0.9742 | 1.0008 |
| interior | 0.9953 | 0.9905 | 1.0048 | 0.9947 | 1.0218 |

## Median per type (reported, not gated)

| type | meshes | pick/SAH | pick/plain | counted against time, Pearson r |
|---|---:|---:|---:|---:|
| architecture | 1 | 1.0039 | 1.0020 | 0.387 |
| clutter | 1 | 0.9832 | 0.9748 | 0.789 |
| interior | 1 | 0.9807 | 0.9953 | 0.598 |
| organic | 1 | 0.9614 | 0.9905 | 0.567 |
| thin | 1 | 1.0149 | 1.0006 | 0.458 |
| lowpoly | 1 | 0.9377 | 0.9740 | 0.977 |

## Every mesh (reported, not gated)

| mesh | type | pick/SAH | CI upper | pick/plain | CI upper | counted pick/SAH | A/A ratio | A/A half-width | distinct picked | rejected picks | Pearson r | usable trees MB | picked trees MB |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| architecture_31ef4e67a388429398846816a0556d7e | architecture | 1.0039 | 1.0065 | 1.0020 | 1.0059 | 0.9989 | 0.9991 | 0.350 % | 2 | 64 | 0.387 | 7.61 | 0.11 |
| clutter_fa4a3b8dc76a45c2a4688ef6a8e23345 | clutter | 0.9832 | 0.9896 | 0.9748 | 0.9811 | 0.9563 | 0.9973 | 0.267 % | 6 | 0 | 0.789 | 6.88 | 0.35 |
| interior_f53c680e22044541b7ddcb5f712de4d0 | interior | 0.9807 | 0.9937 | 0.9953 | 1.0046 | 0.9574 | 1.0061 | 0.828 % | 2 | 0 | 0.598 | 5.82 | 0.14 |
| organic_7a4b19a56ba04d9eb8687c645bdfaddc | organic | 0.9614 | 0.9669 | 0.9905 | 0.9962 | 0.9669 | 0.9938 | 0.733 % | 14 | 151 | 0.567 | 32.35 | 3.65 |
| thin_c4809405c7f54c85aa3ed910a8f8b33d | thin | 1.0149 | 1.0228 | 1.0006 | 1.0115 | 1.0308 | 0.9849 | 1.265 % | 11 | 0 | 0.458 | 29.19 | 2.77 |
| lowpoly_9275fe90ad264391b819e08274d3d1f4 | lowpoly | 0.9377 | 0.9426 | 0.9740 | 0.9799 | 0.9044 | 0.9980 | 0.183 % | 12 | 4 | 0.977 | 1.11 | 0.13 |

## What this does not say

- A PASS is about the whole method. The plain bvh-index table says how much of it is the pick.
- Category labels come from Objaverse tags and are approximate. All views are exterior.
- Traversal only, one thread, one laptop, 153 prebuilt trees per mesh.
- The three categories share one single-object group, so their comparisons are not independent.
- The control is pooled per type: one biased mesh can hide inside its type's median. Its own figures are shown above.
- Quick runs time one mesh per type with 5 rounds, each type's control rests on that one mesh, and are never a verdict.
