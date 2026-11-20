# On-screen checks of the winners' draw path and the harness baselines (2026-11-19)

Status: PARTLY DONE. Task A is done (3 meshes, one per tier). Task B is not done.

## What was checked
Idea 172 (`playground/172_onscreen_checks/`). Untimed. Each check: 2 held views x 64 frames = 128 frames, one mesh, seed 1337 networks of idea 149 (read only). Per frame: the arm's real decision and colour draw, the list the arm intends to draw (read back), the parts and pixels that appear when that same indirect draw is rendered into an id buffer, and the exact visible parts and pixels (whole mesh, one draw).

## Source diff (the brief's claim checked)
- Winner 149 source (`winning_ideas/149_gpu_resident_visibility/cpp/src/`) and its playground copy: identical.
- Winner 160 has no tool of its own. It runs winner 149's built exe, pinned by sha256 97aff2287767b6e3cdeaeebb37418b5d21a40a45abb4bc8af21a62dae67c3c6c.
- Winner 165 has its own source file (`playground/165_configurable_onion_cache/cpp/src/nosp_x149_gpu_visibility.cpp`, sha256 21ca31a2...). It is NOT the same file as 149. It is 149's code plus the configurable onion (the onion arm, its settings, its CSV columns). The lines of 149 that changed are: the arm enum (Onion added), the list-buffer count (V3 or Onion), the known-argument list, the CSV header. The V2 and V3 code paths are unchanged in the diff. Line endings differ (CRLF vs LF) and were ignored.
- Idea 172 was built from 165's source (it holds the v2, v3 and onion arms). Its exe: `build-variants/x172/bin/nosp_x172_onscreen_checks.exe`, sha256 e9aea23100ad4e8f542a0fcbe149d0548512894c2c6eef130e4a020b16c4fd97. Source sha256 e0c9fcc28204117f8e72d94f7a47646394297102469d279386a70e06a50a9d4d. Shader `misc.glsl` sha256 16778140fe33c509c4fcaf41ea46d7c7129112f0c86d60d396e2581d5a3d3a6f.

## Printed lines (final run, `playground/_output/172_onscreen_checks/run_final.log`)
```
ONSCREEN arm=v3 mesh=T100k_1 list_vs_screen_differing_frames=0 hidden_parts_pct=1.245 hidden_pixels_pct=0.016
ONSCREEN arm=v2 mesh=T100k_1 list_vs_screen_differing_frames=0 hidden_parts_pct=0.976 hidden_pixels_pct=0.013
ONSCREEN arm=onion4 mesh=T100k_1 list_vs_screen_differing_frames=0 hidden_parts_pct=0.993 hidden_pixels_pct=0.013
ONSCREEN arm=v3 mesh=T250k_1 list_vs_screen_differing_frames=0 hidden_parts_pct=0.485 hidden_pixels_pct=0.023
ONSCREEN arm=v2 mesh=T250k_1 list_vs_screen_differing_frames=0 hidden_parts_pct=0.544 hidden_pixels_pct=0.026
ONSCREEN arm=onion4 mesh=T250k_1 list_vs_screen_differing_frames=0 hidden_parts_pct=0.553 hidden_pixels_pct=0.027
ONSCREEN arm=v3 mesh=T500k_1 list_vs_screen_differing_frames=0 hidden_parts_pct=0.626 hidden_pixels_pct=0.035
ONSCREEN arm=v2 mesh=T500k_1 list_vs_screen_differing_frames=0 hidden_parts_pct=0.497 hidden_pixels_pct=0.028
ONSCREEN arm=onion4 mesh=T500k_1 list_vs_screen_differing_frames=0 hidden_parts_pct=0.496 hidden_pixels_pct=0.028
```
Negative control (`--control shift_labels`, every pixel credited to the next part id, T100k_1, v3): `list_vs_screen_differing_frames=128` of 128. The comparison does detect a wrong list.

Details: on-screen parts never fall outside the intended list (0 extra parts in all 1152 frames). About 40 % of the listed parts have no visible pixel; that is normal for a frustum-kept list and is not an error.

## Verdict per winner (draws what its list says)
- 149 (v3): yes. 0 frames where a part appears that is not in the list, on all 3 meshes.
- 160 (v2): yes, same result.
- 165 (onion4, its frozen setting): yes, same result.
Caveat: one mesh per tier, 128 frames per check. Only the list-to-screen agreement is shown here, not the timing.

## Hidden parts against the winners' own records
Hidden parts = visible parts (exact) that are not drawn. The winners' records count the same thing from the list.
- 149 record: "about 1 % of visible parts" (9 meshes, 108 views each). Ours: 1.25 / 0.49 / 0.63 %. Agrees.
- 160 record: "about 0.9 %". Ours: 0.98 / 0.54 / 0.50 %. Agrees.
- 165 record: 0.43 / 0.59 / 0.41 % (T100k / T250k / T500k). Ours: 0.99 / 0.55 / 0.50 %. T250k and T500k agree within 0.1 point; T100k is about 0.5 point higher. Agrees in order of size; not the same sample, so no more than that.

## Task B (not done)
Idea 166's scene harness: the mixed-mesh check (every frustum-kept object drawn with its own mesh, compared with a per-object reference) and the wrongly-dropped count for the pyramid arm were not built. Reason: this needs a new multi-mesh draw path, a reference renderer and the scene text reader of 166 and 171. It was not started. No `HARNESS` line exists.

## Not verified
- Timed behaviour of the check tool. Nothing was timed; the timed loop itself was not re-run.
- The check runs Init, then Frame, then id draw, then exact count per frame. The timed loop does the same decision and submit, but with timing queries around them. Small differences in binding state are possible and are not checked.
- Other meshes in each tier, and the other seeds (2024, 7). Only seed 1337 and one mesh per tier.
- Winner exes were not rebuilt or run. Our exe is a build of 165's source, not byte-identical to 149's exe (97aff...).
- Task B: all of it.

## Catalog line (proposed, for the main session)
`172 | check | Untimed on-screen check of the draw lists of winners 149, 160 and 165 on one mesh per tier: the lists match the pixels; parent 165`

## Todo / queue text (proposed)
Todo: "172 on-screen checks: Task A done (lists match pixels on 3 meshes); Task B (166 mixed-mesh harness check) open."
Queue: none (no run is queued by this check).

## Task B: harness baselines (appended 2026-11-19; supersedes the "Task B (not done)" note above)

Tool: `playground/172_onscreen_checks/cpp_harness/` (copy of idea 166's tool source, renamed `nosp_x172_harness_checks`, built into `build-variants/x172h`). Exe sha256 daeac5da1917136d5a0708785dc630ca5adc7054b2e9b698afe4ad1dacd5de0c. Source `src/nosp_x172_harness_checks.cpp` sha256 4b1088e770e55b9f337212104368b67d7e90c07b8e177ec3d164df75afb6e4ba. The copy's arm logic is unchanged. Added: mode `harness_onscreen_check`; a per-vertex mesh-id attribute (1) on every geometry VAO (no timed draw program reads it); the reference geometry binding `refGeoms`; compile-time teeth guards (`X172_TEETH_SWAP`, off in the built tool).

Scene and paths (read only, from idea 171's source files): `winning_ideas/_output/171_scene_visibility_caches_fixed/full/01_source/S10.scene.txt` (10 objects, 9 meshes, 2.26 M triangles) with paths `S10.mix_1` (walk-through), `S10.slow_5` (slow), `S10.inplace_9` (in place). First 128 frames of each. 512 x 512 view, untimed. Idea 166's own outputs were not used.

Printed lines (`playground/_output/172_onscreen_checks/harness/run_final.log`):
```
HARNESS arm=draw_all path=S10.mix_1.path.txt wrong_mesh_objects=0 wrongly_dropped_object_frames=0 objects_drawn_per_frame=10.000 frustum_kept_per_frame=5.633 differing_pixels_pct=0.000000
HARNESS arm=obj_frustum path=S10.mix_1.path.txt wrong_mesh_objects=0 wrongly_dropped_object_frames=0 objects_drawn_per_frame=5.633 frustum_kept_per_frame=5.633 differing_pixels_pct=0.000000
HARNESS arm=obj_frustum_pyr path=S10.mix_1.path.txt wrong_mesh_objects=0 wrongly_dropped_object_frames=0 objects_drawn_per_frame=5.633 frustum_kept_per_frame=5.633 differing_pixels_pct=0.000006
HARNESS arm=draw_all path=S10.slow_5.path.txt wrong_mesh_objects=0 wrongly_dropped_object_frames=0 objects_drawn_per_frame=10.000 frustum_kept_per_frame=2.047 differing_pixels_pct=0.000000
HARNESS arm=obj_frustum path=S10.slow_5.path.txt wrong_mesh_objects=0 wrongly_dropped_object_frames=0 objects_drawn_per_frame=2.047 frustum_kept_per_frame=2.047 differing_pixels_pct=0.000000
HARNESS arm=obj_frustum_pyr path=S10.slow_5.path.txt wrong_mesh_objects=0 wrongly_dropped_object_frames=0 objects_drawn_per_frame=2.047 frustum_kept_per_frame=2.047 differing_pixels_pct=0.000036
HARNESS arm=draw_all path=S10.inplace_9.path.txt wrong_mesh_objects=0 wrongly_dropped_object_frames=0 objects_drawn_per_frame=10.000 frustum_kept_per_frame=2.203 differing_pixels_pct=0.000000
HARNESS arm=obj_frustum path=S10.inplace_9.path.txt wrong_mesh_objects=0 wrongly_dropped_object_frames=0 objects_drawn_per_frame=2.203 frustum_kept_per_frame=2.203 differing_pixels_pct=0.000000
HARNESS arm=obj_frustum_pyr path=S10.inplace_9.path.txt wrong_mesh_objects=0 wrongly_dropped_object_frames=0 objects_drawn_per_frame=2.203 frustum_kept_per_frame=2.203 differing_pixels_pct=0.000009
```
Reference visible objects per frame: 5.4 (mix_1), 2.0 (slow_5), 1.5 (inplace_9). Per-frame CSVs in the same folder.
Counts: `wrong_mesh_objects` counts object-frames (object x frame), not distinct objects. "Drawn" for the pyramid arm = indirect command with a non-zero index count, read back after the frame.

Teeth test (the check must bite): a temporary build with `#define X172_TEETH_SWAP` swaps the geometry binding of meshes 0 and 1 (both the arms' VAO binding and the pyramid arm's mesh table; the reference keeps the true binding). Result on mix_1: `wrong_mesh_objects=265` for draw_all, obj_frustum and obj_frustum_pyr (output in `harness/teeth/`). The define was then removed: the source hash matched the pre-teeth hash (4b1088e7...), the tool was rebuilt, and the three clean runs above come from that rebuilt tool.

Verdict per baseline (draws what it should):
- draw_all: yes. Every object drawn every frame, no wrong mesh, nothing missing.
- obj_frustum: yes. Its picture (object and mesh ids) equals draw_all's on all three paths; kept objects are exactly the drawn ones.
- obj_frustum_pyr: yes on these windows, with one gap. No wrong mesh and no wrongly dropped object. Its picture differs from draw_all by 2, 12 and 3 pixels in total (about 0.00001 % to 0.00004 %; far below 0.1 %). But it culled nothing beyond the frustum in all 384 frames (drawn = frustum kept in every frame), so the occlusion branch was never exercised here. The zero dropped count is therefore not evidence about the pyramid test.

Not verified:
- The pyramid's occlusion test on frames where it really removes objects (none in these 128-frame windows). Needs another window of the same path (more frames, so a decision for the owner).
- Other paths (fast, mix_2 to mix_4, slow_6, fast_7, fast_8), the other scene sizes (S40, S160) and seeds: not run.
- The few differing pixels of the pyramid arm: the reference uses CPU matrices and the arm GPU matrices. Probably edge rounding; not checked pixel by pixel.
- The mesh check is by file: it catches a swapped binding, not a wrong triangle set inside one mesh.
- The id image is RGBA8, so object ids above 254 would wrap (ten objects here).
- Timed behaviour: nothing timed here; the timed modes were not run.

Proposed todo text: "172 on-screen checks, task B: harness arms draw what they should on S10 (3 paths x 128 frames); the pyramid arm's occlusion cull not yet exercised."
Proposed queue: none.
