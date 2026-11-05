# Path-specialized partition: measurement

Date: 2026-11-04. Tool: `build/bin/nosp_path_tree.exe` as built, mesh bunny (4,968 triangles), 720 frames, 64 x 64 rays per frame. Cost is `C = Ct*boxTests + Ci*triTests` on the same rays for every tree. Held-out rays are the HalfFrame set only. All cost numbers are deterministic counters; only build times depend on load.

## Machine and timing validity

- CPU: AMD Ryzen 9 5900HS with Radeon Graphics (8 cores / 16 threads); RAM 31.4 GB
- OS: Microsoft Windows 11 Pro 10.0.26200
- GPUs: Meta Virtual Monitor (driver 11.1.45.729); NVIDIA GeForce RTX 3080 Laptop GPU (driver 32.0.16.1088); AMD Radeon(TM) Graphics (driver 31.0.21924.61)
- power: BatteryStatus 2; plan Performance

| path | wrapper status | command exit | wall s | peak foreign load % (limit 15) | record |
|---|---|---|---|---|---|
| front_arc | VALID | 0 | 123 | 10.0 | `.ignore/benchmark_results/path_specialized_partition_runs/front_arc/measured_sweep.md` |
| great_circle | VALID | 0 | 122 | 10.8 | `.ignore/benchmark_results/path_specialized_partition_runs/great_circle/measured_sweep.md` |
| helix | VALID | 0 | 140 | 8.8 | `.ignore/benchmark_results/path_specialized_partition_runs/helix/measured_sweep.md` |

## Not measured

- **Culling scene flythrough and pan: not run.** `nosp_path_tree write-path` refuses both kinds (exit 2): the generators need `NeuralIndexDemoScene`'s DemoScene and were never built, and the tool has no culling-scene mesh input. So this report covers 3 of the 5 paths the entry asks for.
- Jitter held-out rays: the CLI reports HalfFrame only. Plan D4 names half-frame plus jitter.
- Hit-vs-cold leaf depth split: not built in the tool. Depth below is over the whole tree, so plan criterion 3 (a shallower tree over the cold region) is not answered directly. The cold share is the tool's own leaf count.
- `--visual`: not built.

## Checks

- alpha 0 equals SAH exactly on train and held-out for all three paths, as the test suite expects.
- Per-alpha ratios from separate builds match the sweep rows within 1e-5; cold + hot equals the leaf count.
- `verify` rebuilt each alpha 0.75 tree byte for byte (exit 0).
- Train and held-out ratios agree to about 0.0002. That is not independent confirmation: at 720 frames a half-frame pose is very close to its neighbours, so the HalfFrame set is nearly the training rays. Treat the held-out column as a weak check. An earlier 16-frame, 32 x 32 smoke on front_arc did separate them (0.915 vs 0.943); it is not a result, it only shows the set is not literally the same.
- The best root plane is about equal to SAH (0.9998 to 1.0028 x SAH): the 153 candidates are a fixed grid (3 axes x t = i/50) and need not contain SAH's own root split, so a value above 1 is possible.
- Build times are wall time from the tool in one process; the sweep record covers the whole process. No threshold or verdict is defined by the entry, so none is stated here.

## front_arc (target case)

SAH: train cost 28,025,397, held-out cost 27,987,011, 1633 leaves, max depth 14, build 2.2 ms. Rays: train 2,949,120, held-out 2,945,024.

Best root plane (lowest train cost of 153): train 1.0006 x SAH, held-out 1.0005 x SAH, 1643 leaves, max depth 13, search 44.0 s.

| alpha | train / SAH | held-out / SAH | train / root plane | held-out / root plane | cold leaves | hot leaves | cold share | leaves | max depth | build s |
|---|---|---|---|---|---|---|---|---|---|---|
| 0 | 1.0000 | 1.0000 | 0.9994 | 0.9995 | 0 | 1633 | 0.0 % | 1633 | 14 | 0.3 |
| 0.25 | 0.9755 | 0.9755 | 0.9750 | 0.9750 | 122 | 1303 | 8.6 % | 1425 | 13 | 12.9 |
| 0.5 | 0.9731 | 0.9731 | 0.9725 | 0.9726 | 126 | 1304 | 8.8 % | 1430 | 13 | 13.2 |
| 0.75 | 0.9654 | 0.9654 | 0.9648 | 0.9649 | 131 | 1319 | 9.0 % | 1450 | 14 | 12.9 |
| 0.9 | 0.9627 | 0.9627 | 0.9621 | 0.9622 | 132 | 1304 | 9.2 % | 1436 | 13 | 12.7 |
| 1 | 0.9625 | 0.9625 | 0.9620 | 0.9620 | 128 | 1315 | 8.9 % | 1443 | 14 | 12.5 |

Per-frame train cost ratio (path tree / SAH):

| alpha | min | median | max | frames below 1 |
|---|---|---|---|---|
| 0 | 1.0000 | 1.0000 | 1.0000 | 0 / 720 |
| 0.25 | 0.9619 | 0.9750 | 1.0003 | 719 / 720 |
| 0.5 | 0.9590 | 0.9729 | 0.9972 | 720 / 720 |
| 0.75 | 0.9457 | 0.9655 | 0.9884 | 720 / 720 |
| 0.9 | 0.9491 | 0.9622 | 0.9852 | 720 / 720 |
| 1 | 0.9389 | 0.9619 | 0.9850 | 720 / 720 |

Leaf depth over the whole tree (`leaf_depth.csv` has the histogram):

| tree | mean depth per leaf | mean depth per primitive |
|---|---|---|
| SAH | 10.94 | 10.88 |
| path alpha 0 | 10.94 | 10.88 |
| path alpha 0.25 | 10.78 | 10.44 |
| path alpha 0.5 | 10.77 | 10.44 |
| path alpha 0.75 | 10.83 | 10.50 |
| path alpha 0.9 | 10.79 | 10.53 |
| path alpha 1 | 10.83 | 10.67 |

`verify` on the alpha 0.75 tree: ok .ignore/benchmark_results/path_specialized_partition_runs/front_arc/tree_a0.75.nosppt: nodes=2899 primitives=4968 alpha=0.7500; provenance matches mesh and poses; rebuild is byte-identical

## great_circle (control)

SAH: train cost 27,456,783, held-out cost 27,424,082, 1633 leaves, max depth 14, build 2.2 ms. Rays: train 2,949,120, held-out 2,945,024.

Best root plane (lowest train cost of 153): train 1.0028 x SAH, held-out 1.0028 x SAH, 1637 leaves, max depth 13, search 43.7 s.

| alpha | train / SAH | held-out / SAH | train / root plane | held-out / root plane | cold leaves | hot leaves | cold share | leaves | max depth | build s |
|---|---|---|---|---|---|---|---|---|---|---|
| 0 | 1.0000 | 1.0000 | 0.9972 | 0.9972 | 0 | 1633 | 0.0 % | 1633 | 14 | 0.3 |
| 0.25 | 0.9868 | 0.9868 | 0.9840 | 0.9841 | 27 | 1572 | 1.7 % | 1599 | 13 | 13.3 |
| 0.5 | 0.9790 | 0.9791 | 0.9763 | 0.9763 | 26 | 1565 | 1.6 % | 1591 | 13 | 13.0 |
| 0.75 | 0.9764 | 0.9765 | 0.9736 | 0.9737 | 27 | 1583 | 1.7 % | 1610 | 13 | 13.1 |
| 0.9 | 0.9748 | 0.9749 | 0.9720 | 0.9722 | 25 | 1569 | 1.6 % | 1594 | 13 | 12.6 |
| 1 | 0.9758 | 0.9760 | 0.9731 | 0.9732 | 27 | 1584 | 1.7 % | 1611 | 13 | 12.5 |

Per-frame train cost ratio (path tree / SAH):

| alpha | min | median | max | frames below 1 |
|---|---|---|---|---|
| 0 | 1.0000 | 1.0000 | 1.0000 | 0 / 720 |
| 0.25 | 0.9692 | 0.9856 | 1.0184 | 667 / 720 |
| 0.5 | 0.9589 | 0.9779 | 1.0131 | 707 / 720 |
| 0.75 | 0.9543 | 0.9751 | 1.0104 | 713 / 720 |
| 0.9 | 0.9521 | 0.9737 | 1.0021 | 714 / 720 |
| 1 | 0.9535 | 0.9751 | 1.0085 | 714 / 720 |

Leaf depth over the whole tree (`leaf_depth.csv` has the histogram):

| tree | mean depth per leaf | mean depth per primitive |
|---|---|---|
| SAH | 10.94 | 10.88 |
| path alpha 0 | 10.94 | 10.88 |
| path alpha 0.25 | 10.85 | 10.74 |
| path alpha 0.5 | 10.86 | 10.74 |
| path alpha 0.75 | 10.86 | 10.76 |
| path alpha 0.9 | 10.85 | 10.75 |
| path alpha 1 | 10.86 | 10.78 |

`verify` on the alpha 0.75 tree: ok .ignore/benchmark_results/path_specialized_partition_runs/great_circle/tree_a0.75.nosppt: nodes=3219 primitives=4968 alpha=0.7500; provenance matches mesh and poses; rebuild is byte-identical

## helix (control)

SAH: train cost 28,354,236, held-out cost 28,321,481, 1633 leaves, max depth 14, build 2.2 ms. Rays: train 2,949,120, held-out 2,945,024.

Best root plane (lowest train cost of 153): train 0.9998 x SAH, held-out 0.9997 x SAH, 1637 leaves, max depth 13, search 46.9 s.

| alpha | train / SAH | held-out / SAH | train / root plane | held-out / root plane | cold leaves | hot leaves | cold share | leaves | max depth | build s |
|---|---|---|---|---|---|---|---|---|---|---|
| 0 | 1.0000 | 1.0000 | 1.0002 | 1.0003 | 0 | 1633 | 0.0 % | 1633 | 14 | 0.3 |
| 0.25 | 0.9993 | 0.9993 | 0.9996 | 0.9996 | 0 | 1633 | 0.0 % | 1633 | 13 | 15.5 |
| 0.5 | 0.9945 | 0.9945 | 0.9947 | 0.9948 | 0 | 1638 | 0.0 % | 1638 | 13 | 15.3 |
| 0.75 | 0.9934 | 0.9934 | 0.9936 | 0.9937 | 0 | 1641 | 0.0 % | 1641 | 13 | 15.4 |
| 0.9 | 0.9918 | 0.9918 | 0.9920 | 0.9921 | 0 | 1645 | 0.0 % | 1645 | 13 | 15.5 |
| 1 | 0.9909 | 0.9910 | 0.9911 | 0.9913 | 0 | 1637 | 0.0 % | 1637 | 13 | 15.1 |

Per-frame train cost ratio (path tree / SAH):

| alpha | min | median | max | frames below 1 |
|---|---|---|---|---|
| 0 | 1.0000 | 1.0000 | 1.0000 | 0 / 720 |
| 0.25 | 0.9826 | 0.9990 | 1.0187 | 417 / 720 |
| 0.5 | 0.9777 | 0.9941 | 1.0147 | 581 / 720 |
| 0.75 | 0.9764 | 0.9921 | 1.0148 | 604 / 720 |
| 0.9 | 0.9741 | 0.9906 | 1.0166 | 626 / 720 |
| 1 | 0.9727 | 0.9898 | 1.0179 | 634 / 720 |

Leaf depth over the whole tree (`leaf_depth.csv` has the histogram):

| tree | mean depth per leaf | mean depth per primitive |
|---|---|---|
| SAH | 10.94 | 10.88 |
| path alpha 0 | 10.94 | 10.88 |
| path alpha 0.25 | 10.90 | 10.85 |
| path alpha 0.5 | 10.89 | 10.84 |
| path alpha 0.75 | 10.89 | 10.84 |
| path alpha 0.9 | 10.90 | 10.85 |
| path alpha 1 | 10.89 | 10.84 |

`verify` on the alpha 0.75 tree: ok .ignore/benchmark_results/path_specialized_partition_runs/helix/tree_a0.75.nosppt: nodes=3281 primitives=4968 alpha=0.7500; provenance matches mesh and poses; rebuild is byte-identical

