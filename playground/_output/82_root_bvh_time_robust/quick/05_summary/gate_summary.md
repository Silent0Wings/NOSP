# 82_root_bvh_time_robust - gate summary (quick run)

gate: for every configuration in the 20 configurations (bunny, dragon_res4, dragon_res3, crytek_sponza, each under three other arm-order seeds at 64 rays per side and under one seed at 32 and at 128 rays per side), on the held-out unseen directions (cap_holdout): pooled median traversal time of idea 75's per-view pick / pooled median traversal time of the default SAH tree < 1, the upper end of its 95 % bootstrap CI over whole directions < 1, and the same two conditions against plain bvh-index. An A/A control of two separate copies of the default SAH tree must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1 in every configuration; if it does not, the verdict is INCOMPLETE, recorded BLOCKED.

Gate declared before any code or run (plan_root_bvh_timing_sweep.md section 2).

| unit | category | pick/SAH | CI upper | pick/plain | CI upper | counted pick/SAH | A/A ratio | A/A half-width | gate |
|---|---|---:|---:|---:|---:|---:|---:|---:|---|
| bunny__rays32 | idea-80-mesh | 0.9974 | 1.0054 | 0.9853 | 0.9935 | 0.9750 | 0.9991 | 0.337 % | fail |

## Cost of the pick and counted against time (reported, not gated)

| unit | Pearson r | median joined build ms | usable trees MB | picked trees MB | distinct picked | rejected picks | pick ns/ray | break-even rays vs SAH |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| bunny__rays32 | 0.339 | 3.39 | 17.45 | 3.60 | 25 | 12 | 155.47 | 8432391 |

Traversal only, one thread, one laptop. Trees are prebuilt and builds are outside every timed loop.
