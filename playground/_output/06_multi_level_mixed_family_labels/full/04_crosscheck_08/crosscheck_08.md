# 06_multi_level_mixed_family_labels - crosscheck_08 (full run)

this labeler (axis only): `bunny_v1000_r64_seed1337_fixed.nospds.d3_axis.hier`; idea 08: `bunny_v1000_r64_seed1337_fixed.nospds.ladder08.nospdp` (nosp_depthplane_datagen, one shell at scale 1)

poses: 1000 views, bit-identical in both files; SAH max rel diff 0.000e+00

| depth | this labeler (axis-only tree) mean C/C_SAH | idea 08 budget ladder mean C/C_SAH | gap (points) |
|---:|---:|---:|---:|
| 1 | 0.99321 | 0.99321 | -0.000 |
| 2 | 0.98686 | 0.98686 | -0.000 |
| 3 | 0.98076 | 0.98076 | -0.000 |

Agreement within 0.5 points at every depth (worst 0.000).
