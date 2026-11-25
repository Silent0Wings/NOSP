# Idea 189 stage 0 summary (full run): fresh-ray check

gate: idea 189 stage 0: the fresh-ray check (plan section 3). Validity: for every mesh of idea 37's three, the seed-0 rebuild equals idea 37's bucket.json (candidate ids and scores, static tree included), the build, select and score ray sets share no ray, and brute-force parity holds with hits counted. The stop rule (a mesh counts when its own measure 2 is at least 5 % and its own half-gain angle at least 5 degrees; continue when 2 of 3 count) is reported and never decides the verdict.

STAGE 0 IS A MEASUREMENT. PASS means only that the measurement is valid. It is never a win, and nothing is built on it yet. The stop rule outcome (continue or stop) is reported in the detail and the key metrics, never in the verdict word.

The validity verdict is in verdict.json (GateSpec, one row per mesh).

**STOP RULE: stop. 1 of 3 meshes count (each needs its own measure 2 at least 5 % and its own half-gain angle at least 5 degrees; continue needs 2). Median half-gain angle 11.42 degrees (reported). bunny: measure 2 0.00 %, half-gain 0.00 deg, does not count; curved_torus: measure 2 3.07 %, half-gain 11.42 deg, does not count; high_depth_complexity: measure 2 6.59 %, half-gain >= 20 (not reached) deg, counts.**

The stop rule is reported only. It does not change the verdict word.

## Validity rows

| mesh | fidelity equal to 37's bucket.json | ray sets share no ray | parity ok (hits > 0) | shared rays |
|---|---|---|---|---:|
| bunny | yes | yes | yes | 0 |
| high_depth_complexity | yes | yes | yes | 0 |
| curved_torus | yes | yes | yes | 0 |

## Gains per mesh (percent)

Pooled = ratio of sums over all rows (the stop rule reads this). Mean over normals = each of the 12 normals counts once. The last column is idea 37's stored in-sample 'gain at normal' (mean over normals, seed-0 rays).

| mesh | measure 1 pooled g32 | measure 1 mean over normals g32 | measure 1 mean over normals g48 | measure 2 pooled | measure 2 mean over normals | 37 stored in-sample | cells on SAH (of 12) | half-gain angle (deg) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| bunny | -7.53 | -7.49 | -7.15 | 0.00 | 0.00 | 13.67 | 12 of 12 | 0.00 |
| high_depth_complexity | 5.94 | 5.95 | 5.90 | 6.59 | 6.60 | 7.72 | 0 of 12 | >= 20 (not reached) |
| curved_torus | 2.29 | 2.85 | 2.83 | 3.07 | 3.70 | 8.09 | 0 of 12 | 11.42 |

## Gain against offset angle (measure 3, honest trees, on C; angle 0 is measure 2 pooled)

- bunny: 0 deg: 0.00 %, 2 deg: 0.00 %, 5 deg: 0.00 %, 10 deg: 0.00 %, 20 deg: 0.00 %
- high_depth_complexity: 0 deg: 6.59 %, 2 deg: 6.54 %, 5 deg: 6.52 %, 10 deg: 6.44 %, 20 deg: 5.96 %
- curved_torus: 0 deg: 3.07 %, 2 deg: 2.93 %, 5 deg: 2.72 %, 10 deg: 1.89 %, 20 deg: -0.58 %

## Time by part (seconds and % of the mesh's total; from the tool's timing_s)

| mesh | fidelity_build (s, % of total) | fidelity_score (s, % of total) | load (s, % of total) | measure1_score (s, % of total) | measure2_build (s, % of total) | measure2_score_A (s, % of total) | measure2_score_B (s, % of total) | measure2_score_final (s, % of total) | measure3_score (s, % of total) | parity (s, % of total) | ray_audit (s, % of total) | static_build (s, % of total) | unaccounted (s, % of total) | workloads (s, % of total) | write (s, % of total) | total (s) | counts (builds / score calls / rays) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| bunny | 7.51 (33.3 %) | 0.73 (3.2 %) | 0.01 (0.0 %) | 0.40 (1.8 %) | 7.40 (32.8 %) | 0.71 (3.1 %) | 0.74 (3.3 %) | 0.18 (0.8 %) | 4.27 (18.9 %) | 0.41 (1.8 %) | 0.01 (0.0 %) | 0.00 (0.0 %) | 0.02 (0.1 %) | 0.19 (0.8 %) | 0.00 (0.0 %) | 22.59 | 1741 / 7584 / 24035328 |
| high_depth_complexity | 1.32 (35.2 %) | 0.10 (2.7 %) | 0.00 (0.1 %) | 0.06 (1.7 %) | 1.30 (34.6 %) | 0.10 (2.8 %) | 0.10 (2.7 %) | 0.02 (0.6 %) | 0.51 (13.7 %) | 0.01 (0.2 %) | 0.01 (0.2 %) | 0.00 (0.0 %) | 0.01 (0.4 %) | 0.19 (5.1 %) | 0.00 (0.1 %) | 3.75 | 1753 / 7692 / 24367104 |
| curved_torus | 3.04 (38.5 %) | 0.18 (2.2 %) | 0.00 (0.0 %) | 0.10 (1.3 %) | 3.02 (38.2 %) | 0.17 (2.2 %) | 0.17 (2.2 %) | 0.04 (0.5 %) | 0.93 (11.8 %) | 0.03 (0.4 %) | 0.01 (0.1 %) | 0.00 (0.0 %) | 0.01 (0.2 %) | 0.19 (2.4 %) | 0.00 (0.0 %) | 7.90 | 1753 / 7692 / 24367104 |
| all meshes | 11.87 (34.7 %) | 1.01 (3.0 %) | 0.01 (0.0 %) | 0.57 (1.7 %) | 11.72 (34.2 %) | 0.99 (2.9 %) | 1.02 (3.0 %) | 0.24 (0.7 %) | 5.71 (16.7 %) | 0.45 (1.3 %) | 0.02 (0.1 %) | 0.00 (0.0 %) | 0.05 (0.1 %) | 0.57 (1.7 %) | 0.01 (0.0 %) | 34.23 | |
| flow stages (wall time) | source 0.0 s, selfcheck 0.0 s, stage0 34.3 s, score 0.0 s | | | |

The largest part is fidelity_build: 11.9 s of 34.2 s across the meshes (35 %).

## What this does not say

- A valid measurement is not a win. Nothing here is a method result.
- Measure 1 uses idea 37's trees as built; measure 2 is the honest rebuild; both are scored on fresh rays C.
- Scene rays are not measured here. Idea 37's bench showed a gap between look-at-centre build rays and scene rays.
- The stop rule is the owner's rule (plan section 3). Its outcome is recorded, not enforced.
- The ray audit compares the sets at grid_measure2 (32) per normal. Offset directions (measure 3) are not audited.
