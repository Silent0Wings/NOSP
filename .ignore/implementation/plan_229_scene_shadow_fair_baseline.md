# Plan: idea 229, winner 169's shadow tables against a fair per-group baseline

Owner's picks by multiple choice, 2026-11-29 (decision 384). Todo and queue id: `fair-retime-169`.

## 1. Why

Winner 169 (never edited) passed against `grp_frustum_tuned`: the tuned per-group frustum test, whose kept groups are
drawn with one `glDrawElements` call per run of consecutive kept groups, so several draw calls per object. The table
arm `t_sun` draws each object with one indirect multi-draw. Part of the table's recorded lead (ratio 0.57 to 0.58
against the baseline) can therefore be draw-call overhead of the baseline, not the table. Winner 162 made the same
correction for winner 146.

## 2. What is tested

A new tool (a copy of idea 169's tool in this folder; idea 169's folder is not touched) with one more arm:

- `grp_frustum_tuned_md`: the same tuned per-group test and the same kept runs as `grp_frustum_tuned`, drawn with
  ONE `glMultiDrawElements` per object. The count and offset arrays are filled by the arm's decision on the host
  and that time is inside the arm's timed decision, as the frustum test is. Its A/A twin `grp_frustum_tuned_md_b`.

Arms timed: `shadow_all`, `grp_frustum_tuned` (the old baseline, reported), `grp_frustum_tuned_md` (the fair
baseline, gated), `grp_frustum_tuned_md_b` (A/A control), `t_sun` (the table). Scenes, camera, suns (three seeded),
sizes S10, S40, S160, rounds, GPU timer queries: exactly idea 169's, read by path and pinned: the scene, path and
mesh-table files and the nine sun tables of `playground/_output/169_scene_shadow_tables/`. Nothing is trained or
refilled: a missing table ends the run INCOMPLETE.

Checks before timing (as idea 169): tool self-check; shadow-map check at 10 objects: `shadow_all`,
`grp_frustum_tuned` and `grp_frustum_tuned_md` give 0 differing texels; the two per-group arms draw the same groups
(a hash of the drawn flags per frame is equal).

## 3. Gate (the owner's pick: winner 169's own gate, fair baseline)

PASS when at every scene size (S10, S40, S160), worst of the 3 seeded suns: the table arm's shadow-pass time is
below `grp_frustum_tuned_md` AND below `shadow_all`, median ratio below 1 with the 95 % upper end below 1. The A/A
control (`grp_frustum_tuned_md` against its twin) within 1.5 %. Wrongly dropped casters are reported only.
`grp_frustum_tuned` (the old baseline) is reported beside it, never gated.

## 4. What a result means (the owner's pick)

A PASS confirms winner 169 against the fair baseline; the fair figure is added to its pages. A FAIL leaves 169 a
winner on its recorded gate and adds a caveat line with the fair figure to its book section, site page and app text
(as for winner 146 with idea 162). Idea 229 is a check, not a new winner: it does not graduate.

## 5. Inference

None: the tables are stored answers, read on the GPU inside the timed pass, as in idea 169.

## 6. Time

Idea 169's full run: timing 377 s, tool checks 39 s. With one more arm and its twin: about 10 minutes of timing,
about 15 minutes in all. Timed: Turbo and temperature checked first, nothing else running.

## 7. Not covered

One far sun, idea 166's scene, three sizes; the camera pass is not timed here; a multi-draw indirect baseline with
GPU-side culling is not built.
