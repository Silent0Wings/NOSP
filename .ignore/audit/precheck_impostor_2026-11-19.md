# Pre-check: learned impostor visibility (2026-11-19)

Read-only. Numbers come from stored outputs: idea 149 full run (gate summary, per-mesh rows, part records in `03_labels/*/train_parts.bin`), ideas 163 and 165 summaries, and the figures in the wave brief (145, 160, 161 and 147 numbers). No flow, timing or training was run. Scratch scripts: `.ignore/audit/scratch_precheck_impostor/size_calc.py` and `room_calc.py`.

## 1. The idea in three sentences

An impostor here is a cheap stand-in (a few textured quads) drawn in place of a far or small part of a mesh.
A learned table (or a network run on a table miss, as in winner 149's V3) decides which parts become impostors for the current camera cell.
The impostor quads are drawn instead of the full geometry of those parts, so the picture is no longer exact.

## 2. Room: what an impostor path could save per frame

### What the data has

- 9 single-object merged meshes (idea 96): T100k 92.5k to 120k triangles, T250k 203k to 211k, T500k 402k to 440k. Parts per mesh: 1,372 to 6,889 (from `train_parts.bin`, 48 bytes per part).
- Per part: a bounding sphere and a cone. Part sizes are therefore known. Triangles per part are known (index count).
- Camera distances: the held-out far views sit at 1.6 to 9.5 mesh radii (`gpu_resident_visibility.json`, `distance_units`).
- No multi-object scene with distant objects is stored. Idea 111's scene is 1,024 copies of one mesh, not a scene of different objects.
- Not stored: which parts V3 draws for each held view, as a joined per-view list. The gate summary gives only per-mesh totals (parts drawn %). So the overlap of "drawn" and "small" is estimated, not measured.

### Method (indicative, no timing taken)

- Small on screen: projected radius below 8 px on a 1024 px viewport, 45 degree vertical field, at an eye distance of 4 mesh radii (the middle of the held range). A 4 px threshold and the 1.6 and 9.5 distances were also computed (`size_calc.py`). Small parts are 22 % to 59 % of triangles at 4 radii, with wide spread between meshes.
- Small and drawn: assumed independent. Share of triangles = small share x V3 parts-drawn share. This is a guess; a real join would be better (see the cheap measurement below).
- Saved time = whole-mesh draw time x that share. Whole-mesh draw times from 149's per-mesh rows (first seed).
- Fixed costs: one GPU compute pass for lookup and per-part decision, 6 us (idea 161). Impostor refresh on a table miss: a network run of 27 us (idea 163) at about 0.06 misses per frame, so about 1.6 us. Total about 7.6 us. The 6 us line is the best case.

### Results (sample: 9 meshes, first seed each)

| tier | saved if fixed cost were zero (% of whole frame) | room vs whole, fixed 6 us | room vs whole, fixed 7.6 us | room vs V3, fixed 7.6 us |
|---|---|---|---|---|
| T100k (3 meshes) | 11 to 20 % | -26 to -45 % | -36 to -60 % | -48 to -131 % |
| T250k (3 meshes) | 19 to 26 % | -2 to +4 % | -7 to -2 % | -12 to -3 % |
| T500k (3 meshes) | 19 to 22 % | +7 to +12 % | +4 to +9 % | +8 to +18 % |

Whole-mesh frame time (first seed, us): T100k 12.0 / 15.9 / 10.6; T250k 29.2 / 27.7 / 27.3; T500k 59.3 / 62.7 / 52.3. V3 frame time (us): T100k 7.3 / 11.8 / 4.9; T250k 18.1 / 15.2 / 16.6; T500k 28.1 / 36.9 / 25.2.

Reading:
- The most an impostor path could save, before any fixed cost, is 11 to 26 % of the whole frame. That is an upper bound that ignores the picture error and assumes free quads.
- With the 6 to 7.6 us fixed cost, T100k and T250k show no room. The fixed cost is larger than the saving. This is the "no room on these meshes" case for the two smaller tiers.
- At T500k the room is 4 to 12 % against the whole mesh. Against V3 it is 8 to 18 %. This is above the 2 % line, but it rests on the independence guess, the 4-radius distance and the 8 px threshold.
- Camera speed: idea 163 showed that the caches lose fast when the camera moves. An impostor refresh rises with camera speed, so the T500k room would shrink on a moving camera. Not measured here.

### Verdict

- T100k and T250k: no room on these single-object meshes.
- T500k: a possible room of 4 to 12 % against the whole mesh, not measured. Needs the cheap measurement below before any build.
- Stand-ins draw a lossy picture. Their pixel error is not measured. The holes rule (reported only) would not cover it, because the picture itself changes.

## 3. The six options-file questions (recommended answer each)

1. Own idea or variant of 149? **Variant of 149 in its own folder**, reusing 149's part records, cache and network. Not a separate idea. (Drop it if the owner wants no T500k work.)
2. Which scene? **The 9 merged meshes first, as a single-object check of the T500k room. A many-object scene only if that check shows room.** The data for a many-object scene does not exist, and building one is new data work.
3. What does an impostor draw? **Billboard texture per part group.** The culling proxy only draws nothing new: 149 already culls the same way, so it is not an impostor. The billboard is the only option that saves draw time, and it is lossy.
4. What does the network do? **A table over camera cells, with the network only on a table miss, on the GPU** (149's V3 design). A network run every frame loses (27 us against a 6 us GPU pass). The table is the baseline to beat.
5. Which baseline? **The better of winner 149's V3 and the plain whole-mesh draw, per tier.** The standard gate requires both; the live culls are no longer the bar once V3 exists.
6. Build now or after 149? **Do not build now. Rest, unless the owner wants the T500k measurement.** 149 has passed its gate (3/3, declared 2026-11-18). A build would need a scene the data does not have.

## 4. Answers only the owner can give

- Whether a lossy stand-in (a picture change) is acceptable at all, given the rule that holes are reported only.
- Whether to build the many-object scene (new data, new generator) or keep to the 9 meshes.
- Whether to spend a build on the T500k room (4 to 12 % unmeasured) or rest the idea.
- Whether idea 79's closure stands. 149's per-mesh parts (sphere and cone per part) would serve as the groups that 79's partitions were meant to give; the owner should confirm that replacement.

## 5. Cheapest measurement that would settle the room

A read-only join, from stored files only: for each held view of the T500k meshes, which parts V3 draws (from the stored held labels or a recorded V3 run), against each part's projected size. It gives the real drawn-and-small share in place of the independence guess. It needs no flow run. If the joined share is below the guessed one, T500k room falls below 2 %, and the answer is "rest". Owner's word needed before any new run, because the labels may need a read of 149's output folders beyond the summary.

## Correction to the todo entry

The todo says a Hi-Z pyramid is missing. It is not: 149's tool builds one (4 levels, 512 base). Real billboard impostors are also absent from the repo.
