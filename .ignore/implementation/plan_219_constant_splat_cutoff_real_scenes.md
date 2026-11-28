# Plan: idea 219, the constant splat cutoff of idea 215 on real captured scenes

Status: PLAN DRAFT, 2026-11-27. Nothing built, nothing run. Folder `playground/219_constant_splat_cutoff_real_scenes/`
(new). Queue entry: `idea-215-large-scene` (decisions 349 and 350). A larger variant of idea 215, which stays
ungraduated until this is run (decision 350: "don't graduate it, test on big scene first").
**The gate is NOT decided here: section 11 gives the options; the owner picks by multiple choice before any timed run.**

## 1. Why

Idea 215 passed its gate on one small object: 25.75 % faster than the full sort, 819 of 894 fresh views at 30 dB or
more (needed 90 %). Three things are open:

1. The bunny is 50,000 opaque thin discs seen from outside. Captured scenes hold 1 to 4 million soft, see-through
   splats, the camera sits inside the scene, and there is background everywhere. Both the saving and the loss will
   differ.
2. In 215's worst views a visible far part vanished (the far ear), because the cut removes everything beyond one depth,
   hidden or not. PSNR over the whole picture hardly sees that. A real scene has far visible parts in almost every view
   (the back of the garden, the wall behind the bonsai).
3. 215's saving was 77.6 % in the blend part. The blend already stops a pixel when it is full, so the time saved came
   from pixels that were not yet full. This matters for the guard arm (section 7).

## 2. What exists today (checked)

- Scenes on disk, outside git, `external/splat_scenes/markkellogg/<scene>/`: `bonsai.ksplat`, `bonsai_high.ksplat`,
  `bonsai_trimmed.ksplat`, `truck.ksplat`, `truck_high.ksplat`, `garden.ksplat`, `garden_high.ksplat`, `stump.ksplat`,
  `stump_high.ksplat`.
- The engine reads only INRIA `.ply` (`include/nosp/render/SplatPly.hpp`). No `.ksplat` reader exists.
- `src/render/SplatRasterizerRef.cpp`: the one-thread CPU tile renderer (tiles of 16 pixels, radix sort of 64-bit keys,
  front-to-back blend, pixel stop at transmittance below 0.0001). It stores one colour per splat (`SplatCloud::rgb`).
- `playground/215_constant_splat_cutoff_timed/cpp/src/x215_raster.cpp`: the timed copy with five clock reads.
- `SplatCutoffOracle` (`FindOracleCutoffs`): per view, stations at quantiles of the splats' near depth, visited far to
  near, stops at the first station under the PSNR floor; it records the PSNR of every visited station.
- 215 turned its constant into a view depth with `ComputeViewDepthInterval(cam, cloud.bounds)`. On a captured scene the
  bounds are set by a few stray far splats, so that interval is useless here (section 6).

## 3. The `.ksplat` reader

### 3.1 Where it lives

`playground/219_constant_splat_cutoff_real_scenes/cpp/src/x219_ksplat.hpp/.cpp`. Nothing in `src/` or `include/` is
edited. It fills the engine's `SplatCloud` (mean, scale, rotation, opacity, rgb), then calls the engine's
`ComputeCovariances`. Header-only parsing is mirrored in `scripts/ksplat_header.py` for the flow's checks and tests.

### 3.2 The layout (little endian)

Source: the GaussianSplats3D repository, `src/loaders/SplatBuffer.js` (main branch, read 2026-11-27), plus
`src/loaders/ply/INRIAV1PlyParser.js` and `PlyParserUtils.js` for what the values mean. Lines marked **[file]** were
also checked against the bytes of the nine files on disk (header and first section header only; no splat was decoded).

**File header, 4096 bytes:**

| byte | type | field |
|---:|---|---|
| 0 | uint8 | version major (0) **[file]** |
| 1 | uint8 | version minor (1) **[file]** |
| 4 | uint32 | max section count **[file]** |
| 8 | uint32 | section count **[file]** |
| 12 | uint32 | max splat count **[file]** |
| 16 | uint32 | splat count **[file]** |
| 20 | uint16 | compression level (0, 1 or 2) **[file]** |
| 24 | 3 x float32 | scene centre |
| 36 | float32 | smallest spherical-harmonics value (0 means "use the default range") |
| 40 | float32 | largest spherical-harmonics value (0 means "use the default range") |

**Section headers:** start at byte 4096, 1024 bytes each, `max section count` of them. Section data starts at
`4096 + 1024 x max section count`.

| byte in section header | type | field |
|---:|---|---|
| 0 | uint32 | splat count of the section (read from the files; the source summary names only byte 4) |
| 4 | uint32 | max splat count of the section |
| 8 | uint32 | bucket size (256 in every file) **[file]** |
| 12 | uint32 | bucket count **[file]** |
| 16 | float32 | bucket block size (5.0 in every file) **[file]** |
| 20 | uint16 | bucket storage size in bytes (12) **[file]** |
| 24 | uint32 | compression scale range (32767; 0 means the level's default) **[file]** |
| 32 | uint32 | full bucket count **[file]** |
| 36 | uint32 | partly filled bucket count **[file]** |
| 40 | uint16 | spherical-harmonics degree (0, 1 or 2) **[file]** |

**Section data, in this order:**

1. `partly filled bucket count` x uint32: the number of splats in each partly filled bucket.
2. `bucket count` x 3 float32: bucket centres, full buckets first, then the partly filled ones.
3. `max splat count` records of `bytes per splat`.

Section size = `bytes per splat x max splat count + 12 x bucket count + 4 x partly filled bucket count`. The next
section starts right after. For the eight one-section files this formula gives the exact file size **[file]**.

**Bytes per splat:**

| | level 0 | level 1 | level 2 |
|---|---:|---:|---:|
| centre | 12 (3 float32) | 6 (3 uint16) | 6 (3 uint16) |
| scale, at byte | 12 (3 float32), at 12 | 6 (3 half floats), at 6 | 6 (3 half floats), at 6 |
| rotation, at byte | 16 (4 float32), at 24 | 8 (4 half floats), at 12 | 8 (4 half floats), at 12 |
| colour, at byte | 4 (uint8 r, g, b, a), at 40 | 4, at 20 | 4, at 20 |
| harmonics start at byte | 44 | 24 | 24 |
| bytes per harmonics value | 4 (float32) | 2 (half float) | 1 (uint8) |
| total, degree 0 / 1 / 2 | 44 / 80 / 140 | 24 / 42 / 72 | 24 / 33 / 48 |

**Decoding one splat (levels 1 and 2):**

- Bucket of local splat index `i`: `floor(i / bucket size)` while `i < full bucket count x bucket size`; beyond that,
  walk the partly-filled lengths, starting at bucket `full bucket count`.
- Centre: `(u - R) x (block size / 2 / R) + bucket centre`, per axis, with `u` the uint16 and `R` the compression scale
  range (32767). So a centre lies within 2.5 units of its bucket centre, in steps of about 0.00008 units.
- Scale: three IEEE half floats, already linear (the converter applied `exp`).
- Rotation: four half floats, stored w first (the INRIA order `rot_0..3`), then x, y, z. Normalise after reading.
- Colour: r, g, b = `floor(255 x clamp(0.5 + 0.2820948 x f_dc))`; a = `floor(255 x sigmoid(opacity))`. So
  `rgb = byte / 255` and `opacity = a / 255`; nothing more to apply.
- Harmonics (not decoded by this idea, see 4.2): 9 values for degree 1, 15 more for degree 2; level 2 stores
  `byte / 255 x (max - min) + min`.

**The files on disk [file]:**

| file | bytes | splats | level | harmonics degree | sections | bytes per splat |
|---|---:|---:|---:|---:|---:|---:|
| bonsai.ksplat | 20,832,000 | 866,002 | 1 | 0 | 1 | 24 |
| truck.ksplat | 29,209,772 | 1,214,167 | 1 | 0 | 1 | 24 |
| garden.ksplat | 75,407,972 | 3,135,539 | 1 | 0 | 1 | 24 |
| stump.ksplat | 73,665,040 | 3,060,987 | 1 | 0 | 1 | 24 |
| bonsai_trimmed.ksplat | 4,244,696 | 175,745 | 1 | 0 | 14 | 24 |
| bonsai_high / truck_high / garden_high / stump_high | 46 to 181 MB | 956,101 / 1,556,875 / 3,758,190 / 3,759,899 | 2 | 2 | 1 | 48 |

**Not confirmed (said plainly):**

- The rotation order "w first" comes from the source summary and from the INRIA parser; the two readings I got of the
  parser did not agree on which slot is w. The picture check in 3.3 settles it (a wrong order gives needle noise).
- The default range of the 8-bit harmonics (a constant in another source file). Not needed: harmonics are not decoded.
- The order of the harmonics values inside a record (the parser groups them by colour channel; not checked further).
- The meaning of the header's scene centre (zero in four files, non-zero in five). The reader ignores it and reports it.
- Whether the colour bytes are display values or linear light. They are used as they are; every arm does the same.
- The multi-section path (only `bonsai_trimmed.ksplat` has 14 sections): I checked its first section header only.
- Level 0 files: none on disk, so that path is written from the table but has no file to test it.

### 3.3 How the reader is verified (in this order; a failure stops the flow)

1. **Round numbers.** Version 0.1; per section `full buckets x 256 + sum of partly-filled lengths = splat count`;
   computed section sizes add up to the exact file size; section splat counts add up to the header's count; the level
   and the degree give 24 bytes per splat.
2. **Value sanity, per scene, written to `decode_report.json`.** All values finite; rotation length before normalising
   between 0.9 and 1.1 for at least 99.9 % of splats (a wrong half-float read breaks this); scales positive, the median
   scale far below the scene radius; opacity histogram; count of splats with opacity 0; bounding box of all centres and
   the box of the middle 98 % per axis; the robust centre and radius of section 6.
3. **A picture, read by eye, before anything else is accepted.** Stage `look` renders each scene with the full sort
   from the viewer demo's own start camera (section 6) and from five orbit views, 512 x 512, and writes one contact
   sheet per scene. The flow then stops: later stages refuse to run until `configs/flow.json` holds the sha256 of each
   confirmed contact sheet (`decode_confirmed`). The picture must show the bonsai on its table, the truck, the garden
   table with the vase, the stump, upright and not mirrored (the lettering on the truck reads the right way).

**How a wrong decode would show:**

| mistake | what the picture shows |
|---|---|
| wrong bucket for a splat | the scene shattered into displaced cubes of 256 splats |
| centre scale or offset wrong | every bucket collapsed to a dot, or buckets overlapping as noise |
| rotation order wrong | right place and colour, but hairy: needles pointing the wrong way, surfaces look like fur |
| scale read as an integer or as a logarithm | giant blobs filling the picture, or dust with holes |
| colour channels swapped | blue grass, wrong wood colour |
| alpha byte misread | fog everywhere, or a thin see-through scene |
| up vector or handedness wrong | upside down, or mirrored lettering |

## 4. The renderer

### 4.1 What is timed

A copy of 215's timed copy, `cpp/src/x219_raster.cpp`, in this folder. Same five clock reads, same four parts
(clearing and frustum test; cutoff, projection and key emit; sort and tile ranges; blend). Changes against 215's copy,
each one small:

- the depth interval comes from the camera distance and the scene's robust radius (section 6), one subtraction and
  one multiply per frame, inside the timed frame;
- the pixel stop level is a parameter (for the guard arm, section 7); the default 0.0001 gives the engine's picture;
- the transmittance buffer can be read out (for the "part vanished" measure, section 8).

Parity: with the default stop level, the copy's image and counters equal the engine's `Render()` exactly, checked on
every timed view for `full` and one constant arm (the same absolute cut depth passed to both).

The engine renderer reserves all buffers at start. Memory at 3.1 million splats: the cloud about 250 MB, per-splat
buffers about 125 MB, tile keys 24 bytes each. A counting pass on the tuning views sets the key reserve (largest count
plus 50 %); a key overflow in any later frame ends the run ERROR, never a resize.

### 4.2 Does the reference renderer fit these scenes

- **Anisotropic splats: yes.** It builds the full 3D covariance from scale and rotation, projects it with the usual
  Jacobian, adds the 0.3 pixel low-pass, uses a 3 sigma extent, the 1/255 alpha floor and the 0.99 alpha cap. This is
  the standard formulation these scenes were trained for.
- **View-dependent colour: no.** One colour per splat. For the four standard files this loses nothing: they hold
  degree 0 only. The `_high` files hold degree 2 and 10 to 28 % more splats; this idea does not use them.
- **Left out and why it is acceptable:** harmonics above the base colour; the 16-bit centre steps of level 1; no
  anti-aliasing beyond the low-pass. Every arm uses the same renderer and each cut picture is compared with the full
  picture of the same renderer, so the comparison is fair. What it does not show: with harmonics, each projected splat
  costs a little more, so a cut would save slightly more there; and the pictures are a little flatter than the viewer's.
- **Not acceptable as a claim:** this is not a GPU renderer and not a tuned CPU one. The result is "the reference
  renderer, one thread".
- **Near plane.** The camera is inside the scene. The engine drops a splat whose centre is nearer than the near
  distance. Proposed near distance: 2 % of the scene's robust radius (my choice; the eye check must show no torn
  foreground).

### 4.3 Frame time estimate (from 215's measured parts; a guess until the quick run measures it)

215 measured, per frame at 50,000 splats and 256 x 256: frustum 1.6 ms (32 ns per splat), cutoff and projection 3.3 ms
(66 ns per splat), sort 1.2 ms (about 13 ns per key), blend 22 ms (78 %; 336 ns per pixel, with much of the picture
empty). Scaling rules used: the first two grow with the splat count; the sort with the key count (I assume 4 keys per
splat at 512 and 10 at 1024, and 25 ns per key because the arrays no longer fit the cache); the blend with the pixel
count, at 2 to 8 microseconds per pixel instead of 0.34, because every pixel is covered and soft splats need many more
blends before a pixel is full. The blend figure is the weak one.

| scene | splats | 256 x 256 | 512 x 512 | 1024 x 1024 |
|---|---:|---:|---:|---:|
| bonsai | 866,002 | 0.3 to 0.7 s | 0.7 to 2.3 s | 2.4 to 8.7 s |
| truck | 1,214,167 | 0.3 to 0.7 s | 0.8 to 2.4 s | 2.5 to 8.9 s |
| garden | 3,135,539 | 0.5 to 0.9 s | 1.1 to 2.7 s | 3.2 to 9.5 s |
| stump | 3,060,987 | 0.5 to 0.9 s | 1.1 to 2.7 s | 3.2 to 9.5 s |

Middle guess: 1.7 s per full frame at 512, about 6 s at 1024. Against 215's 28 ms that is 60 and 210 times longer.

### 4.4 Proposed size of the timed stage

- **Image size 512 x 512.** At 1024 the same budget gives a quarter of the views. 1024 is offered as an owner option
  (open question 2).
- **9 arms** (section 7), worth about 7.7 full frames per view and repeat (the cut arms are cheaper), about 13 s.
- **32 timed views per scene, 4 scenes, 4 repeats** (the first dropped as warm-up, 3 counted): 512 view-repeats x 13 s
  = about 1.9 hours. Frames of seconds are far less noisy than frames of 28 ms, so 3 counted repeats should do; the
  twin arm shows whether that holds.
- **Rule if the quick run measures slower frames:** views per scene = the largest number, at most 32 and at least 16,
  that keeps the timed stage under 6,000 s; written into the config before the timed run. Under 16 views the plan goes
  back to the owner.
- The timed stage runs scene by scene (four stages), each with its own limit, so a cooldown can sit between them.

## 5. Cameras

Captured scenes have no orbit rig, and the files carry no cameras. Proposal:

1. **Anchor from the viewer's own demo pages** (`demo/garden.html`, `truck.html`, `bonsai.html`, `stump.html` in the
   GaussianSplats3D repository, read 2026-11-27):

   | scene | up | start position | look-at point | distance |
   |---|---|---|---|---:|
   | garden | (0, -1, -0.54) | (-3.15634, -0.16946, -0.51552) | (1.52976, 2.27776, 1.65898) | 5.72 |
   | truck | (0, -1, -0.17) | (-5, -1, -1) | (-1.72477, 0.05395, -0.00147) | 3.58 |
   | bonsai | (0.01933, -0.75830, -0.65161) | (1.54163, 2.68515, -6.37228) | (0.45622, 1.95338, 1.51278) | 7.99 |
   | stump | (0, -1, -1.0) | (-3.3816, 1.96931, -1.71890) | (-0.04979, 1.37519, 1.13443) | 4.43 |

   These are frozen in the config. A cross-check from the splats themselves is reported, not used: the
   opacity-weighted median centre against the look-at point, and the up vector against the direction of least spread.
2. **Orbit around the look-at point**, about the up vector: azimuth all round; elevation = the demo camera's elevation
   plus or minus 10 degrees, never under 8 degrees above the ground plane; three distance bands at 70 %, 100 % and
   140 % of the demo distance (the "shells" of this idea). Field of view 45 degrees, as 215. Directions from the orbit
   generator with a seed per set.
3. **Keeping the camera out of clutter.** Three times more candidates than needed are drawn; each gets a cheap full
   render at 128 x 128 (untimed) and is accepted only when all three hold:
   - no fog in front of the lens: under 5 % of pixels reach half opacity nearer than 15 % of the demo distance;
   - the picture is filled: at least 70 % of pixels end at least half opaque;
   - the camera is not inside a big splat: at most 3 splats' 3 sigma boxes contain the camera position.
   Candidates are accepted in seeded order until each band has its count. A scene that cannot fill a band ends the run
   ERROR before any timing. Only the full render is read by this guard; no cut arm is.
   The room walls of bonsai will reject many far candidates; that is expected.
4. **Three view sets per scene, fixed before any timing:** tuning (32), timed (32), quality-only (64). Different seeds;
   every judged view (timed or quality-only) is at least 2 degrees from every tuning view. The lists are written to
   disk with their sha256 in stage `views`; later stages refuse a changed list. A contact sheet of all accepted views
   per scene is written and read by eye (a camera staring at a wall or a floater is replaced only by rerunning `views`
   with a new seed, before `tune`, and the reason is recorded).

## 6. The cut value on a real scene

**Depth scale.** Per scene, once at load: the robust radius R = the distance from the look-at point that holds 95 % of
the opacity-weighted splats. Per view, the interval is `[d - R, d + R]`, with d the camera's distance to the look-at
point. A constant t in 0 to 1 becomes the view depth `d - R + t x 2R`. No per-frame pass over the splats. The summary
also prints what 215's bounds-based interval would have been, to show why it is not used.

**Tuning step (a count first, nothing timed):** stage `tune`, on the 32 tuning views per scene only.

1. Per view, the engine's `FindOracleCutoffs` (scalar family only, 24 stations, floor 30 dB). From the recorded
   stations the oracle cut at 35 and 40 dB is read off too (the nearest station such that it and every farther one
   pass).
2. Each oracle depth is turned into t with the interval above.
3. Printed first, before any constant is chosen: per scene and band, the spread of the oracle t (smallest, quartiles,
   largest), the share of views with no cut possible, and the keys the oracle removes. If the oracle removes under
   10 % of the keys on a scene at 30 dB, the summary says so up front: no constant can do better there.
4. The constants, at the 30 dB floor: `const_p90` = the t that 90 % of that scene's tuning views allow (the cautious
   end), `const_p75`, `const_p50` (the median, 215's "shell median" idea), `const_p25` (the deep end).
   **Proposed: one constant per scene and distance band** (12 numbers per arm); "one per scene" (4 numbers) is also
   computed and reported, with the quality it would give on the tuning views. With about 11 tuning views per band the
   per-band percentiles are coarse; open question 4 asks which the owner wants.
5. Stage `freeze` writes the constants to one file, records its sha256, and nothing later may change it. No judged
   view is rendered before that.

**Cut amounts reported per arm, scene and band:** t; the view depth as a share of R; splats in the frustum removed;
tile keys removed; blend operations removed.

## 7. Arms

| arm | what it is | role | what it costs |
|---|---|---|---|
| `full` | no cutoff, full sort | baseline | the full frame |
| `full_twin` | the same again | control: noise floor, within 1.5 % of `full` | one more full frame |
| `full_lean` | full sort without the per-splat near-depth call | reported: the baseline without work only a cutoff needs | about 1 to 3 % under `full` |
| `const_inf` | the cutoff code path, removing nothing | control: the cost of the test alone; picture equal to `full` | a full frame plus the test |
| `const_p90` | constant from the tuning views, cautious | candidate | one compare per splat in the frustum |
| `const_p75` | same, deeper | candidate | same |
| `const_p50` | same, the median (215's style) | candidate | same |
| `const_p25` | same, deep | reported, loose end | same |
| `stop_t03` | **guard arm:** no depth cut; a pixel stops when 97 % opaque (transmittance under 0.03) instead of 99.99 % | guard: only drops what sits behind accumulated opacity | nothing added; saves in the blend only |

**Why the guard arm is this one.** "Drop a splat only when it is behind accumulated opacity" is, in a tile renderer,
the pixel stop that already exists. What 215 saved in the blend came from pixels that were nearly full but not yet at
0.0001. Raising the stop level takes that saving pixel by pixel, and it cannot remove a visible part: the error of any
pixel is at most the stop level, so 0.03 guarantees every view at 30.5 dB or more, without tuning. It saves nothing in
projection or sort (22 % of 215's saving came from those). If `stop_t03` is as fast as the constant at the same
quality, the plain constant is not the best cheap cut, and the summary will say that in its first lines.
`const_p90` is the second guard: a more cautious constant, same cost as any constant, no guarantee.

**Offered, not planned (open question 5):** `const_p50_guarded`, the constant cut applied to a far splat only where a
quarter-size pre-pass of the near splats shows the tile already full. It could also save projection and sort, but it
costs a pre-pass (about 6 to 10 % of a frame, my guess) plus the projection of the far splats, and about a day more to
build and verify.

## 8. Quality

Measured in an untimed pass (stage `quality`) on the 96 judged views per scene (32 timed + 64 quality-only), every cut
arm against the `full` picture of the same view.

1. **PSNR**, as 215 (capped at 200 dB): share of views at 40, 35, 30 and 25 dB, worst, median, mean; per scene, per
   band and pooled; each share with its count and a 95 % range.
2. **Measures that catch "a visible part vanished"** (PSNR over the picture hides a small lost part):
   - bad-pixel share: pixels whose largest channel error is above 0.1 (26 of 255);
   - **largest lost region:** the largest connected group of bad pixels, as a share of the picture;
   - lost coverage: pixels at least half opaque in the full picture and under half opaque in the cut picture.
   A view is flagged **"part lost"** when its largest lost region is above 0.5 % of the picture (about 36 x 36 pixels at
   512). The 0.5 % level is my proposal; it is fixed in the config before the full run and checked by eye on the quick
   run's pictures. Reported per arm: share of views flagged, the worst region, and the list of flagged views.
3. **Screenshots, read before any result is accepted.** Per scene and candidate arm: the worst view by PSNR, the worst
   by lost region, the median view, and one typical view per band. Each as three panels: full, cut, and a difference
   picture (error times 4, with the lost region outlined). Plus one review sheet per scene under `.ignore/review/`.
   Wrongly hidden parts are reported, never hidden in an average.

The level 215 read on the bunny is printed beside these figures, so the change from object to scene is visible.

## 9. Time by part, statistic, device

- Per arm and scene: frame median and mean in ms; the four parts with their shares; which part the saving comes from
  (as 215's "where the saving comes from" line); the clock read cost. Scene load and decode time is reported apart; it
  is not in a frame.
- Statistic: per view, time(arm) / time(`full`), median of the counted repeats; then the median over views with a 95 %
  bootstrap range, per scene, per band and pooled. Arm order shuffled per view and repeat with a seed, inside the tool.
- **Device: CPU, one thread.** No network exists in this idea: nothing is trained and nothing is inferred, so there is
  no inference time on any device. The oracle of the tuning step is the same CPU renderer.
- Conditions written into the report: power plan reads Turbo before and after each timed stage; nothing else heavy
  running; no commits and no session turns during a timed stage (a silent watcher only); a stale run chain check before
  launch; a cooldown between scene stages when the machine is hot.

## 10. Validity lines (hold in every gate option; a broken one is INCOMPLETE or ERROR, never a FAIL of the idea)

Scene files and tool match their pins; the reader's round-number checks pass; the decode pictures are confirmed; the
view lists and the frozen constants are unchanged since they were written; judged views at least 2 degrees from tuning
views; parity with the engine exact; `const_inf`, `full_lean` and `full_twin` pictures equal `full`; every render
succeeded with no key overflow; every timed frame's key count equals the quality pass; `full_twin` within 1.5 % of
`full` in every scene; Turbo before and after; `stop_t03` at 30.5 dB or more on every view (its guarantee; a miss means
my code is wrong).

## 11. Questions for the owner (multiple choice; none is picked here)

### Question 1: the gate

- **(A) 215's gate, pooled over the four scenes.** PASS when the gate arm is faster than the full sort with the upper
  end of the 95 % range below equal, AND at least 90 % of all 384 judged views are at 30 dB or more. Holds pooled, not
  per scene.
  Consequence: the same rule as 215, so the two results compare directly. One scene can fail while the pool passes,
  and a vanished far part does not count against it. The verdict word would not show the ear problem.
- **(B) 215's gate in every scene.** As (A), but both legs must hold in each of the four scenes (96 judged views each,
  level 30 dB at 90 %).
  Consequence: no scene can hide behind another. With 96 views the range of a share is about 6 points either side, so
  a scene truly at 90 % fails by chance about half the time; either the level is read as "measured share at least
  90 %" knowing that, or the quality-only views go up (each extra 64 views per scene adds about 40 minutes).
- **(C) Faster, the quality level holds, and no visible part is lost; in every scene.** As (B), plus at most a stated
  share of views flagged "part lost" (owner's number: for example 0 %, 2 % or 5 %; level of the flag 0.5 % of the
  picture).
  Consequence: this is the gate that answers the ear. The plain constant may fail it while the guard arm passes; the
  fail would name the scene, the views and the region size. The strictest option.
- **(D) Measurement only.** Validity lines alone; times, quality and lost parts are a report, and the owner reads it to
  decide on 215's graduation.
  Consequence: no risk of a wrong verdict word on a first run with a new reader, new cameras and a new measure; no
  winner either, and a gated run would still be needed for 219 to count as one.

In (A), (B) and (C) a PASS is a winner. A FAIL gets the four checks first (time by part, device and format, right test
conditions, a check of my own code). What a 219 result means for 215's graduation is the owner's call in every option.

### Question 2: the quality level that decides (for A, B, C)

- **(a)** 30 dB on at least 90 % of the views (215's level).
- **(b)** 35 dB on at least 90 % (stricter; real scenes show loss more than a bunny on black). The constants would then
  be tuned at the 35 dB floor; the sweep already records it.
- **(c)** 30 dB on at least 90 %, and no view under 25 dB.

### Question 3: which arm the gate reads (for A, B, C)

- **(a)** `const_p90`: the constant built for "90 % of views at the level". The natural match to the level.
- **(b)** `const_p50`: the median, closest to what 215 ran; likely faster and likely to miss the level.
- **(c)** every constant arm is judged on its own and the best passing one is named (three chances to pass; the range
  should then be read more strictly).
- **(d)** `stop_t03`, the guard, with the constants reported beside it.

## 12. Stages and time estimates

| stage | what it does | estimate | limit | device |
|---|---|---:|---:|---|
| source | pins of the four scene files and the tool; header checks from Python | 20 s | 2 min | CPU |
| decode | the tool decodes each scene; round numbers, value sanity, `decode_report.json` | 1 min | 5 min | CPU |
| look | six pictures per scene with the full sort; contact sheets; **stops until confirmed** | 1 min | 5 min | CPU |
| views | candidates, the clutter guard at 128 x 128, three fixed lists per scene, view contact sheets | 6 min | 15 min | CPU |
| tune | oracle sweep on 32 tuning views per scene (about 12 renders each); the count and the constants | 40 min | 90 min | CPU |
| freeze | constants written and pinned | 5 s | 1 min | CPU |
| quality | 96 judged views per scene, 6 pictures each; PSNR, lost regions, parity, screenshots | 60 min | 150 min | CPU |
| time_bonsai, time_truck, time_garden, time_stump | 32 views x 9 arms x 4 repeats each | 25 to 32 min each, 1.9 h together | 60 min each | CPU, one thread, Turbo |
| summary | gate, tables, time by part, review sheets | 1 min | 5 min | CPU |

Whole full run: about 3.8 hours of machine time, with the eye checks between. Every stage has a progress line per view
and a stall check. Build of the tool: about 5 minutes (limit 15), into `build-variants/x219`.

**Quick mode** (`--quick`): `bonsai_trimmed.ksplat` only (175,745 splats, 14 sections, so it exercises the
multi-section path), 256 x 256, 4 tuning views, 6 judged views, 2 repeats, all stages. About 3 minutes (limit 10).
Wiring only, always ends INCOMPLETE. It also measures the seconds per frame; a second short pilot (4 views of garden at
512, full arm only, about 30 s) gives the figure that sets the view count of section 4.4.

Small tests (CPU, no built tool): the header parser against a hand-made 3-bucket file (one partly filled); the bucket
index rule; the centre formula; half-float decoding; the size formula against the nine files' sizes (skipped when the
files are absent); the percentile constants on a toy table; the lost-region measure on toy pictures; the interval and
the cut depth; the config keys; the refusal when `decode_confirmed` is empty.

## 13. Folders

- New: `playground/219_constant_splat_cutoff_real_scenes/` (README, `run_all.bat`, `configs/`, `scripts/`, `cpp/`,
  `tests/`), output under `playground/_output/219_constant_splat_cutoff_real_scenes/`, tool build under
  `build-variants/x219`.
- Read only: `playground/215_constant_splat_cutoff_timed` (its timed copy is copied, never edited),
  `playground/185_splat_cutoff_matched_quality`, `playground/202_convolutional_splat_cutoff`,
  `playground/33_gaussian_splat_view_culling`, their outputs, `playground/_shared/`, `src/`, `include/`, `assets/`,
  the root `CMakeLists.txt`, `external/splat_scenes/` (read, never written), every winner and graduated folder.

## 14. Not covered

- A GPU renderer of any kind, and a tuned or many-thread CPU one. The result is a one-thread reference renderer result.
- View-dependent colour (harmonics) and the `_high` files.
- 1024 x 1024 and above, unless the owner picks it.
- Moving cameras: views are separate still frames; flicker or popping of the cut between frames is not measured.
- The cameras the scenes were captured from: the files do not carry them. Views are an orbit around the demo's
  look-at point; views from deep inside the scene or looking outward are not tested.
- Picture quality against the photographs: the reference is the full sort's picture, not ground truth.
- Learned cutoffs (ideas 185, 193, 202): not run here.
- Whether the constants carry over to another scene: each scene gets its own, from its own tuning views.
- Scenes other than these four.

## 15. Open questions (beyond section 11)

1. The decode pictures need a confirming look before `views` runs. Who confirms: the owner, or the main session
   reading the contact sheets (then shown to the owner afterwards)?
2. Image size: 512 x 512 with 32 timed views per scene (planned), or 1024 x 1024 with about 8 to 10 (same time)?
3. All four scenes (planned), or fewer scenes with more views each?
4. One constant per scene and distance band (planned), or one per scene?
5. Build the tile-guarded constant arm as well (about one more day), or keep `stop_t03` and `const_p90` as the guards?
6. The "part lost" level: 0.5 % of the picture (planned), or another size?
7. If the quick run shows frames above about 3.5 s at 512, the view count falls under 16: go to 384 x 384, or accept a
   timed stage of more than 2 hours?

## Owner's picks (multiple choice, 2026-11-27, decision 351)

Gate (B) of the plan: idea 215's gate in EVERY scene (bonsai, truck, garden, stump); quality level: at least 90 % of the judged views at 30 dB or more AND no view under 25 dB; gated arm: the best passing constant (the deepest of the tuned constants that holds the quality level on the tuning views, fixed before the timed views are read); 512 x 512, 32 timed views per scene, all four scenes. My choices, named: the main session checks the decode pictures and shows them to the owner afterwards; one constant per scene (not per distance band); the tile-guarded arm is not built; the opacity guard and the cautious constant are reported arms; if frames measure above about 3.5 s the image drops to 384 x 384 rather than the timed stage growing past 2 hours.
