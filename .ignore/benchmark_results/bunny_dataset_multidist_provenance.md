# bunny_dataset_multidist.nospds: the canonical multi-distance ground-truth dataset (Stanford Bunny)

**Entry:** `multi-distance-orbit-sampling` (`.ignore/todo/todo.md`), sub-task `canonical-multidistance-dataset` · **Plan:** `.ignore/implementation/plan_multi_distance_orbit_sampling.md`
**Source of every number below:** `bunny_dataset_multidist.nospds.provenance.json` (format `nosp-dataset-provenance`, format_version 2, `complete: true`, tool `nosp_datagen`) and, where marked, `headroom_audit_bunny_multidist.md`. Nothing here was re-measured.

## Invocation (reconstructed from the sidecar; the original command line is not recorded in it)
Equivalent flags: `nosp_datagen --views 1000 --radius-scales 0.4,0.6,1,2,4,8 --rays 64 --steps 50 --seed 1337` on `external/3d/bunny.obj.txt`. Built at commit `13987ed4c00b85d31aac34d34224db4f8b252eac` (`build_git_commit`).

## Identity (from the sidecar)
| Field | Value |
|---|---|
| mesh | `external/3d/bunny.obj.txt` (scene_source `file`) |
| mesh SHA-256 | `e4bfe098950c61c42190fefe8f23ad7b469da8d5d488c8f8e28a0e0b00c4c88c` |
| scored-geometry SHA-256 | `856d20b21999d576f71f8aaee2d926df22fb10c800d7b8f7cbda13f65c030a9f` |
| triangles | 4,968 |
| AABB | (-0.0943804234, 0.0333098993, -0.0616791695) ... (0.0607788004, 0.186996013, 0.0587146394) |
| header | schema_version 2, record_size 684, record_count **6000**, payload CRC32 **0xD3AD773E** |
| file size | 4,104,064 bytes = 64 + 6000 x 684 (on disk) |
| dataset SHA-256 | `6fd9d1512030a266fe5d1e2eefd7af24894250dce8f94d49803122d4729e702c` (as printed in `headroom_audit_bunny_multidist.md`) |

## Orbit and distance sampling (from the sidecar)
| Field | Value |
|---|---|
| radius_mode | `shells` |
| radius_scales_csv | `0.400000006,0.600000024,1,2,4,8` (6 shells, in units of the auto-fit radius; radius_absolute **false**) |
| orbit_view_count | 1000 directions per shell (6 x 1000 = 6000 records) |
| orbit_radius_requested / effective | 0 / 0 (auto-fit; recorded as 0 in shells mode) |
| radius_min / radius_max / radius_seed | 0 / 0 / 2027 (unused in shells mode) |
| orbit_fovy_deg | 45 |
| orbit_relax_steps / orbit_relax_seed | 50 / 1337 |
| orbit_elev_min_deg / max | -90 / 90 (full sphere) |
| seed | 1337 |

Every shell reuses the identical relaxed direction set, so shells differ only in distance. Record order is shell-major (shell s, direction d at index s x 1000 + d; checked in the viewer's shell assignment against the real file: 1000 poses per shell, 0 disagreements).

## Evaluator (from the sidecar)
| Field | Value |
|---|---|
| grid_steps | 50 (3 x 51 axis grid) |
| ray_grid | 64 |
| aspect_ratio | 1 |
| view_depth_steps | 19 |
| min_triangle_ratio | 0.0500000007 |
| ct / ci | 1 / 1.20000005 |

## Result recorded elsewhere (copied from `headroom_audit_bunny_multidist.md`)
| Statistic | Value |
|---|---|
| verdict | LEARNABLE (threshold 1.000 %) |
| oracle gain vs SAH | 1.2310 % |
| oracle C / C_SAH, mean | 0.98769 |
| best constant cell | Y, t = 0.44, mean C / C_SAH 1.00015 |
| near-tie views (2nd best within 1 %) | 96.62 % |

## Reproducibility
Same command, mesh bytes and build -> byte-identical `.nospds` and sidecar for any `--threads` value (CTest `batch_data_collector`: `TestBunnyThreadInvarianceAndRerun`, `TestMultiDistanceBunnyCollection`).
