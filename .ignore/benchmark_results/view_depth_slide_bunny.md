# View-depth camera-to-far slide on the bunny (2026-10-15)

Source: `tests/spatial/test_view_depth_slide.cpp` (CTest `view_depth_slide`) and the idea 02 quick run. Not a timing measurement.

**Mode:** `ViewDepthFamily(64, ViewDepthRange::CameraToFar)`. There are 64 stations, uniform in camera distance from 0.01 (raylib's near cull distance) to the box's zFar. A station whose near or far side has no triangle centroid is degenerate (+inf cost) and kept, never dropped.

## Test protocol (48 orbit poses, 16×16 rays)

| check | result |
|---|---|
| stations strictly increasing in distance, first = 0.01, last = zFar | pass (8 poses) |
| camera-side stations (in front of the nearest centroid) all degenerate, leftFrac 0 | 311 stations over 8 poses, all pass |
| leftFrac non-decreasing with distance | pass |
| best finite station splits the mesh and lies inside the object depth (0 ≤ tObject ≤ 1) | 48/48 poses; best tObject 0.262 to 0.779, mean 0.500 |
| degenerate share | 68.4 % of stations |
| reruns bit-identical | pass |
| PlaneFromParams grid identity (dense) | 256 stations, 0 mismatches |
| collector (16 views): 64-wide family-1 vectors; the sidecar best params reproduce the best cost through `nosp_pred_eval` | 16/16 exact |
| band default unchanged: the 19-step planes equal `BuildViewDepthSplitAtDistance(DepthAt(t))` | 76 planes, 0 mismatches |

## Idea 02 quick data (240 views = 40 directions × 6 shells, 16×16 rays)

- **Camera-to-far oracle:** mean headroom over SAH −0.919 %; pooled −1.725 %.
- **Narrow 19-step band** (stored label): mean −1.029 %.
- **Axis family oracle** (same views): mean +3.72 %. The view-depth oracle beats the axis oracle on 5/240 views.
- **Degenerate stations:** 77.8 %.

Reading: widening the slide from the object band to the full camera-to-far range does not create headroom on the bunny. The best station still lies inside the object's depth range, as the 48-pose test shows. This agrees with the −5.52 % view-depth record in `design_intent.md` §1.3; that is a different dataset, so the agreement is in sign only.
