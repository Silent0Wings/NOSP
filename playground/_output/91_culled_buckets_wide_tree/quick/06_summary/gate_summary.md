# 91_culled_buckets_wide_tree - gate summary (quick run)

gate: for at least 31 of idea 89's 35 gated meshes, on idea 89's held-out far cap views (cap_holdout at distance shells 2, 4 and 8), taking the worst of 3 seeds: pooled median traversal time of a tinybvh BVH8_CPU over idea 89's network-arm kept triangles of each view's entry / pooled median traversal time of a tinybvh BVH8_CPU over the full mesh < 1, and the upper end of its 95 % bootstrap CI over whole directions < 1, with every arm traced from its own tree object and two arms of one tree never timed back to back; idea 89's 10 % hole limit (the worst-view hole share of the network arm, recorded by idea 89) must hold on every mesh. An A/A control of two separately built full-mesh BVH8_CPU trees must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1 on every mesh; if it does not, the verdict is INCOMPLETE, recorded BLOCKED.

Gate declared by the owner (round 41, 2026-11-11) before any code or run (plan_culled_buckets_wide_tree.md section 2).

Decision (strict hole reading): FAIL, 1/35 meshes pass the headline (FAIL by the hole limit (strict reading: every mesh): worst-view hole share above 0.1 or not recorded on 4 mesh(es) (high_depth_complexity, architecture_31ef4e67a388429398846816a0556d7e, lowpoly_9668b2004b8847b28232eab6d1f22068, lowpoly_da4100e56b114cc6bacb5d4c4b85f188); hole rule: every mesh must satisfy worst_view_hole_share <= 0.1: 31/35 pass; headline: at least 31 meshes must satisfy ratio_vs_full8 < 1 and ci_upper_vs_full8 < 1: 1/35 pass).

Other reading, reported only (a mesh over the hole limit is one failing unit of 35): FAIL, 0 meshes pass the headline and the hole limit (at least 31 meshes must satisfy ratio_vs_full8 < 1 and ci_upper_vs_full8 < 1 and worst_view_hole_share <= 0.1: 0/35 pass).

## Hole limit first (every mesh)

Meshes over the limit 0.1 (worst seed), or not recorded: high_depth_complexity, architecture_31ef4e67a388429398846816a0556d7e, lowpoly_9668b2004b8847b28232eab6d1f22068, lowpoly_da4100e56b114cc6bacb5d4c4b85f188.

| mesh | triangles | worst-seed hole share | seed 1337 | seed 2024 | seed 7 | limit | status |
|---|---:|---:|---:|---:|---:|---|---|
| high_depth_complexity | 192 | 0.1411 | 0.1411 | 0.1411 | 0.1411 | 0.1 | over |
| elongated_diagonal | not timed | 0.0853 | 0.0853 | 0.0853 | 0.0853 | 0.1 | within |
| curved_torus | not timed | 0.0404 | 0.0100 | 0.0404 | 0.0100 | 0.1 | within |
| architecture_31ef4e67a388429398846816a0556d7e | not timed | 0.1250 | 0.1250 | 0.1250 | 0.1029 | 0.1 | over |
| architecture_62609419e7fc4ac78882bc1d1b5b78e9 | not timed | 0.0516 | 0.0352 | 0.0516 | 0.0478 | 0.1 | within |
| architecture_845816d6493147fab7a884d74c22c69b | not timed | 0.0306 | 0.0282 | 0.0306 | 0.0213 | 0.1 | within |
| architecture_870f1367c3bd4f5fb2256513cd40402f | not timed | 0.0231 | 0.0231 | 0.0157 | 0.0215 | 0.1 | within |
| architecture_e5b1cdbc006f45928ed3b3d4b4043304 | not timed | 0.0250 | 0.0230 | 0.0250 | 0.0230 | 0.1 | within |
| clutter_1060361948a049489e30ecfd98d0fcb0 | not timed | 0.0987 | 0.0877 | 0.0987 | 0.0987 | 0.1 | within |
| clutter_6a7665623afa428a9cbed7e9187cb86d | not timed | 0.0279 | 0.0250 | 0.0216 | 0.0279 | 0.1 | within |
| clutter_8019ed6efcaf4425a7d8db0c3b2be78e | not timed | 0.0059 | 0.0059 | 0.0059 | 0.0059 | 0.1 | within |
| interior_64566aa3646e4b5e87ec45e7e2775def | not timed | 0.0396 | 0.0322 | 0.0396 | 0.0298 | 0.1 | within |
| interior_660b7c0022424891b548547bdd530ac9 | not timed | 0.0115 | 0.0095 | 0.0095 | 0.0115 | 0.1 | within |
| interior_8160094ef724462d80ad46660461f5d1 | not timed | 0.0143 | 0.0134 | 0.0108 | 0.0143 | 0.1 | within |
| interior_c2651a434cff49e0a2e41a3828d38a89 | not timed | 0.0397 | 0.0343 | 0.0272 | 0.0397 | 0.1 | within |
| interior_c58a848ec15f4179a6258bac5a922ed1 | not timed | 0.0497 | 0.0334 | 0.0403 | 0.0497 | 0.1 | within |
| interior_e6113364a9ce4495876a15af3e021606 | not timed | 0.0606 | 0.0606 | 0.0489 | 0.0553 | 0.1 | within |
| interior_f910a53a1f674b089d01d3b382efc6dc | not timed | 0.0114 | 0.0072 | 0.0104 | 0.0114 | 0.1 | within |
| lowpoly_08f98aacb6dd4fe2944db7d93624d12b | not timed | 0.0293 | 0.0274 | 0.0293 | 0.0293 | 0.1 | within |
| lowpoly_100ca2e9ec8143f5aebaa95f4feee42b | not timed | 0.0103 | 0.0103 | 0.0103 | 0.0103 | 0.1 | within |
| lowpoly_1cdc1bd371d44f2ea1659bfdaf4a9593 | not timed | 0.0787 | 0.0482 | 0.0483 | 0.0787 | 0.1 | within |
| lowpoly_722cec53a18f40c89c574f92a7864cf2 | not timed | 0.0378 | 0.0371 | 0.0378 | 0.0378 | 0.1 | within |
| lowpoly_9668b2004b8847b28232eab6d1f22068 | not timed | 0.1151 | 0.0847 | 0.1151 | 0.0847 | 0.1 | over |
| lowpoly_9750bf6006a340988972e718f2c262f7 | not timed | 0.0474 | 0.0474 | 0.0452 | 0.0429 | 0.1 | within |
| lowpoly_c789ae2785584256873929f3fd2621a2 | not timed | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0.1 | within |
| lowpoly_da4100e56b114cc6bacb5d4c4b85f188 | not timed | 0.1033 | 0.1020 | 0.0993 | 0.1033 | 0.1 | over |
| organic_1cbaa543782c4a23ba09c5535653065d | not timed | 0.0443 | 0.0443 | 0.0443 | 0.0345 | 0.1 | within |
| organic_6fb9ded6d2694346abd221051987707f | not timed | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0.1 | within |
| organic_ca3ca69b0fdf496dac1f9a9cfb830c90 | not timed | 0.0311 | 0.0311 | 0.0299 | 0.0299 | 0.1 | within |
| organic_cefd12d475764ecd9b21c6abdb77d7eb | not timed | 0.0268 | 0.0228 | 0.0248 | 0.0268 | 0.1 | within |
| thin_5c833c5c09034a46b928f6fbef3f9999 | not timed | 0.0251 | 0.0251 | 0.0251 | 0.0185 | 0.1 | within |
| thin_718f759b61924936997ef0dc0ba0d7a2 | not timed | 0.0582 | 0.0582 | 0.0492 | 0.0489 | 0.1 | within |
| thin_84d49dc0a9214b17ad48eda985f80dea | not timed | 0.0776 | 0.0685 | 0.0761 | 0.0776 | 0.1 | within |
| thin_c4809405c7f54c85aa3ed910a8f8b33d | not timed | 0.0256 | 0.0204 | 0.0256 | 0.0205 | 0.1 | within |
| thin_de99909c8ede482dbd0e081936c97247 | not timed | 0.0487 | 0.0346 | 0.0487 | 0.0349 | 0.1 | within |

## Headline (the GateSpec: at least 31 of 35 meshes)

Ratios are the net arm's tree over one tree of the full mesh, on the same cap views; below 1 is better. Each criterion is the worst of the seeds.

| mesh | net8/full8 (worst seed) | CI upper | A/A full copies ratio | A/A half-width | back8/full8 | gate |
|---|---:|---:|---:|---:|---:|---|
| high_depth_complexity | 0.9752 | 0.9783 | 0.9988 | 0.158 % | 0.9971 | fail |
| elongated_diagonal | n/a | n/a | n/a | n/a | n/a | fail (not timed) |
| curved_torus | n/a | n/a | n/a | n/a | n/a | fail (not timed) |
| architecture_31ef4e67a388429398846816a0556d7e | n/a | n/a | n/a | n/a | n/a | fail (not timed) |
| architecture_62609419e7fc4ac78882bc1d1b5b78e9 | n/a | n/a | n/a | n/a | n/a | fail (not timed) |
| architecture_845816d6493147fab7a884d74c22c69b | n/a | n/a | n/a | n/a | n/a | fail (not timed) |
| architecture_870f1367c3bd4f5fb2256513cd40402f | n/a | n/a | n/a | n/a | n/a | fail (not timed) |
| architecture_e5b1cdbc006f45928ed3b3d4b4043304 | n/a | n/a | n/a | n/a | n/a | fail (not timed) |
| clutter_1060361948a049489e30ecfd98d0fcb0 | n/a | n/a | n/a | n/a | n/a | fail (not timed) |
| clutter_6a7665623afa428a9cbed7e9187cb86d | n/a | n/a | n/a | n/a | n/a | fail (not timed) |
| clutter_8019ed6efcaf4425a7d8db0c3b2be78e | n/a | n/a | n/a | n/a | n/a | fail (not timed) |
| interior_64566aa3646e4b5e87ec45e7e2775def | n/a | n/a | n/a | n/a | n/a | fail (not timed) |
| interior_660b7c0022424891b548547bdd530ac9 | n/a | n/a | n/a | n/a | n/a | fail (not timed) |
| interior_8160094ef724462d80ad46660461f5d1 | n/a | n/a | n/a | n/a | n/a | fail (not timed) |
| interior_c2651a434cff49e0a2e41a3828d38a89 | n/a | n/a | n/a | n/a | n/a | fail (not timed) |
| interior_c58a848ec15f4179a6258bac5a922ed1 | n/a | n/a | n/a | n/a | n/a | fail (not timed) |
| interior_e6113364a9ce4495876a15af3e021606 | n/a | n/a | n/a | n/a | n/a | fail (not timed) |
| interior_f910a53a1f674b089d01d3b382efc6dc | n/a | n/a | n/a | n/a | n/a | fail (not timed) |
| lowpoly_08f98aacb6dd4fe2944db7d93624d12b | n/a | n/a | n/a | n/a | n/a | fail (not timed) |
| lowpoly_100ca2e9ec8143f5aebaa95f4feee42b | n/a | n/a | n/a | n/a | n/a | fail (not timed) |
| lowpoly_1cdc1bd371d44f2ea1659bfdaf4a9593 | n/a | n/a | n/a | n/a | n/a | fail (not timed) |
| lowpoly_722cec53a18f40c89c574f92a7864cf2 | n/a | n/a | n/a | n/a | n/a | fail (not timed) |
| lowpoly_9668b2004b8847b28232eab6d1f22068 | n/a | n/a | n/a | n/a | n/a | fail (not timed) |
| lowpoly_9750bf6006a340988972e718f2c262f7 | n/a | n/a | n/a | n/a | n/a | fail (not timed) |
| lowpoly_c789ae2785584256873929f3fd2621a2 | n/a | n/a | n/a | n/a | n/a | fail (not timed) |
| lowpoly_da4100e56b114cc6bacb5d4c4b85f188 | n/a | n/a | n/a | n/a | n/a | fail (not timed) |
| organic_1cbaa543782c4a23ba09c5535653065d | n/a | n/a | n/a | n/a | n/a | fail (not timed) |
| organic_6fb9ded6d2694346abd221051987707f | n/a | n/a | n/a | n/a | n/a | fail (not timed) |
| organic_ca3ca69b0fdf496dac1f9a9cfb830c90 | n/a | n/a | n/a | n/a | n/a | fail (not timed) |
| organic_cefd12d475764ecd9b21c6abdb77d7eb | n/a | n/a | n/a | n/a | n/a | fail (not timed) |
| thin_5c833c5c09034a46b928f6fbef3f9999 | n/a | n/a | n/a | n/a | n/a | fail (not timed) |
| thin_718f759b61924936997ef0dc0ba0d7a2 | n/a | n/a | n/a | n/a | n/a | fail (not timed) |
| thin_84d49dc0a9214b17ad48eda985f80dea | n/a | n/a | n/a | n/a | n/a | fail (not timed) |
| thin_c4809405c7f54c85aa3ed910a8f8b33d | n/a | n/a | n/a | n/a | n/a | fail (not timed) |
| thin_de99909c8ede482dbd0e081936c97247 | n/a | n/a | n/a | n/a | n/a | fail (not timed) |

## Per seed, reported with the gate

| mesh | seed | net8/full8 | CI upper | net8/back8 | CI upper | back8/full8 |
|---|---:|---:|---:|---:|---:|---:|
| high_depth_complexity | 1337 | 0.9752 | 0.9783 | 0.9780 | 0.9813 | 0.9971 |

## Kept triangles, hits, trees and views (reported, not gated)

| mesh | arm | mean kept triangles per view | hits (all views) | trees built: count, bytes, build ms | views served by the full mesh |
|---|---|---:|---:|---|---:|
| high_depth_complexity | full8 | 192.0 | 13259 | 50, 697664 B, 1.5 | 0 of 108 |
| high_depth_complexity | full8_b | 192.0 | 13259 | 50, 697664 B, 1.5 | 0 of 108 |
| high_depth_complexity | back8 | 141.6 | 13259 | 50, 697664 B, 1.5 | 0 of 108 |
| high_depth_complexity | net8_seed1337 | 60.4 | 13237 | 50, 697664 B, 1.5 | 0 of 108 |

## What this does not say

- One laptop, one thread, traversal only. Trees are prebuilt; builds are outside every timed loop.
- A renderer would switch trees as the camera moves; the switching cost is not measured here.
- The hole shares are idea 89's record, not remeasured. The masks are idea 89's network's.
- Cap views at shells 2, 4 and 8 only.
- Quick runs measure the cheapest mesh with one seed and 5 timed rounds, and are never a verdict.
