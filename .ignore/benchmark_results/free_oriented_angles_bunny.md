# Free-oriented best-normal angles on the bunny (2026-10-16)

Source: `playground/_cache/datasets/bunny_v1000_r64_seed1337_shells0.4-0.6-1-2-4-8_fam-free_oriented.nospds` (the idea-04 full-run dataset: 1000 directions x 6 shells = 6000 views, 64x64 rays, mesh sha256 e4bfe098...).

Command: `build/bin/nosp_family_compare --dataset <that file> --mesh external/3d/bunny.obj.txt` (the `--mesh` section is new; `ComputeFreeOrientedAngleStats` in `src/spatial/FamilyAngleReport.cpp`, tested in CTest `family_angle_report`).

Reading: in 5429 of 6000 views (90.5 %) the best of the 21 free normals is a world axis (0 deg; the level-1 icosphere contains the 3 axes). The remaining 571 are at 30-40 deg from the nearest axis. The best normal is not camera-aligned (mean 57 deg from forward, 7.5 % within 5 deg of right / up) and not PCA-aligned (0 views within 5 deg; 5073 views in the 40-50 deg bin). This is consistent with idea 04's FAIL: free orientation rarely finds a better plane than the axis family.

## Table: Free-oriented best-normal angles

Angle (degrees, |cos|, so a normal and its negation are the same plane) from each view's best free-oriented normal (21 normals) to the reference directions; 6000 of 6000 views have a finite best.

| bin (deg) | nearest world axis | camera forward | nearest camera right / up | nearest PCA axis |
|---|---:|---:|---:|---:|
| 0-10 | 5429 | 106 | 855 | 3 |
| 10-20 | 0 | 265 | 790 | 182 |
| 20-30 | 0 | 429 | 787 | 550 |
| 30-40 | 571 | 637 | 912 | 46 |
| 40-50 | 0 | 757 | 903 | 5073 |
| 50-60 | 0 | 847 | 774 | 146 |
| 60-70 | 0 | 906 | 553 | 0 |
| 70-80 | 0 | 947 | 303 | 0 |
| 80-90 | 0 | 1106 | 123 | 0 |
| mean | 3.18 | 57.17 | 36.57 | 40.49 |
| <= 5 deg | 5429 (90.5 %) | 25 (0.4 %) | 449 (7.5 %) | 0 (0.0 %) |
