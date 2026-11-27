# Plan: idea 215, the splat pass TIMED with a plain constant depth cutoff (no network)

Status: PLAN DRAFT, 2026-11-27. Nothing built, nothing run. Folder `playground/215_constant_splat_cutoff_timed/` (new).
Queue entry: `idea-202-constant-timed`. Owner's pick, decision 342: "time the splat pass with a plain constant cutoff at
a quality level the owner picks (a new idea, no network; the gate and the level go to the owner by multiple choice
before the run)". The gate, the level and the renderer are NOT decided here: sections 9 to 11 are the questions.

## 1. Why

Idea 202's rerun counted sort keys only. The constant cutoff removed more keys than every learned arm at the looser
levels:

| level (202's name) | cut below the shell median | keys removed | views at 30 dB | views at 25 dB | worst view |
|---|---:|---:|---:|---:|---:|
| 90 % of views at 30 dB (q30_90) | 0.05 | 37.47 % | 90.6 % | 100 % | 25.13 dB |
| 75 % of views at 30 dB (q30_75) | 0.10 | 47.38 % | 75.4 % | 99.0 % | 24.22 dB |
| 90 % of views at 25 dB (q25_90) | 0.15 | 57.17 % | 51.5 % | 92.2 % | 22.71 dB |

Two things are not known. First, time: fewer sort keys is not yet a faster frame. Second, fresh views: those 309 test
views had been read twice before 202 and the cut amounts were read off them, so the quality figures above are a
description, not evidence. The owner accepts a stated, measured quality loss for speed.

## 2. What exists today (checked in the repository)

- **No timed splat tool exists.** `src/render/SplatRasterizerRef.cpp` is a CPU reference renderer, one thread, that
  counts work (splats after frustum, splats after cutoff, tile keys, blend operations). It holds no timer.
  `nosp_splat_datagen` (`src/spatial/SplatDatagenMain.cpp`) builds the dataset and replays prediction files; it also
  counts and never times. Idea 202's only time figure is labelled rough: 136 to 177 ms of wall time per view for a whole
  evaluator run (seven renders, the mesh load and the PSNR together).
- `src/render/SplatViewerDemo.cpp` is an interactive window: the cutoff on the CPU, a CPU `std::sort` of whole splats
  back to front, then quads drawn on the GPU with `assets/shaders/splat_ewa.*`. It has no tile keys, no fixed views, no
  timing output, and its PSNR is a 128 x 128 CPU check every 30 frames.
- There is no GPU tile sort or GPU tile renderer for splats anywhere in the repository.
- The CPU renderer's parts, in order, inside one `Render()` call: frustum test; cutoff test, projection and tile key
  emit; radix sort of the keys by (tile, depth); tile ranges; front-to-back blend per pixel with early stop.

## 3. What must be built

All of it inside the new folder. The engine, `_shared`, and ideas 33, 185, 193 and 202 are read only.

1. `cpp/src/nosp_x215_splat_timed.cpp` and `cpp/src/x215_raster.cpp`: a COPY of the reference renderer with a timer
   between its parts (high-resolution clock, read five times per render; the timer cost is measured and reported). The
   tool also calls the engine's own `Render()` untimed, for the parity check. Engine sources are compiled by path or
   linked, as `nosp_splat_datagen` does (`SplatCloud`, `SplatRasterizerRef`, `SplatCutoffOracle`, `ViewAlignedSplitter`,
   `MeshSplitter`, `FrustumExtractor`, `OrbitRig`, the mesh asset sources). Built by `cpp/build_tool.bat` into
   `build-variants/x215`, never into `build/bin`, as idea 212's tool.
2. `scripts/run_flow.py` on the shared pipeline (`Pipeline`, `Params`, `Stage`, `GateSpec`, `timed_stages=["time"]`),
   `configs/flow.json` (pins, seeds, cut amounts, levels, stage limits, gate status), `run_all.bat`, `README.md`,
   `tests/`.
3. Small tests, CPU only: the three constants reproduce 185's stored constant file; the cut and clip; the per-view
   ratio and bootstrap on a toy table; the level read (share of views at 30 and 25 dB); the config keys; the tool's
   argument check.

If the owner picks a GPU path in section 9, a second tool part is added (see there).

## 4. What is timed

One frame = one view of the splat pass, from the cloud and the camera to the finished image: frustum test, cutoff
test, projection and key emit, sort, tile ranges, blend. The cutoff itself is one number per distance shell, turned
into a view depth once per frame (`DenormalizeCutoff` with the view's depth interval); that step sits inside the timed
frame. There is no network and no feature build, so no inference time exists on any device.

Baseline: the full sort, no cutoff (202's `b0_frustum`: frustum test only).

Read-outs per arm: frame time per view (median of the repeats), time by part with shares of the frame, and which part
gains or loses the time. Sort plus blend is the headline; the whole frame is shown beside it so nothing is hidden.

## 5. Arms

| arm | what it is | role |
|---|---|---|
| `full` | no cutoff, full sort | baseline |
| `full_twin` | the same again, run as its own arm | control: noise floor, must be within 1.5 % of `full` |
| `const_inf` | the cutoff code path with a cutoff that removes nothing | control: the cost of the cutoff test alone; image equal to `full` |
| `const_m00` | shell median, no extra cut (202: 27.92 % of keys) | reported, mild end |
| `const_d05` | shell median minus 0.05 (q30_90) | candidate |
| `const_d10` | shell median minus 0.10 (q30_75) | candidate |
| `const_d15` | shell median minus 0.15 (q25_90) | candidate |

The three shell medians are 185's: the median oracle cutoff of its training views per distance shell
(`baselines.shell_median`, loaded by path, from the pinned `arrays.npz`). The cut amounts are 202's, unchanged. All
seven numbers are frozen in `configs/flow.json` before any fresh view is rendered. No arm reads a fresh view to set
anything.

## 6. Data and views

- Scene: as the record. Bunny splats, 50 000 splats, 256 x 256, field of view 45 degrees, the three distance shells
  1.5, 2.5 and 4 (idea 33's dataset settings).
- **Fresh views.** Every one of idea 33's 512 directions per shell was used by 185 (train, selection, calibration or
  test), and the test views were read twice more by 193 and 202. So the new tool makes its own directions: the orbit
  generator with a different count and a new seed (my choice: 300 directions, seed 21501; a different count gives a
  different lattice, not the old one shifted). 300 directions x 3 shells = 900 views. The report states the smallest
  and the median angle from each fresh direction to the nearest of 33's directions.
- Camera poses only: no oracle sweep is needed, so the 36 minute dataset build of idea 33 is not repeated.
- The 309 old test views are replayed once, untimed, only as a parity anchor (stage `anchor`): the key sums must equal
  202's record (no cutoff 28 727 335 keys; removal 27.92, 37.47, 47.38 and 57.17 %). They decide nothing.

## 7. Quality loss: how it is measured and stated

For every fresh view and arm, the image is compared with the `full` image of the same view: PSNR, capped at 200 dB as
the evaluator does. Quality is measured in an untimed pass, so the PSNR work never sits in a timed frame.

Stated per arm, on the fresh views, and per shell: share of views at 40, 35, 30 and 25 dB or more; worst view; median;
mean; keys removed. Every time saving is printed beside its quality cost in the same row, for example "frame X %
faster; N % of views at 30 dB; worst view Y dB". The level 202 read off the old views is shown beside the level
measured on the fresh ones, so any drop is visible.

Screenshots: for each candidate arm, the worst view, the median view and one view per shell, `full` and cut side by
side, written as PNG and read before any result is accepted. Wrongly removed splats show as holes; they are reported,
never a criterion.

## 8. Timing method and device

- Device: CPU, one thread, because the only tile renderer in the repository is the CPU one and the key counts came from
  it. No GPU tile renderer exists (section 9 asks the owner about that). Nothing is trained; no network runs.
- Order: per view, the arms are rendered in a rotated order; the whole view list is repeated (my choice: 7 repeats, the
  first dropped as warm-up); the per-view time is the median of the repeats.
- Statistic: per view, time(arm) / time(`full`); the median over the 900 views with a 95 % bootstrap range over views;
  also per shell, and the mean frame time beside the median.
- Conditions, checked and written into the report: power plan reads Turbo; the run alone on the machine; no commits and
  no session turns while the timed stage runs (a silent watcher only); a stale run chain check before launch; a
  cooldown if the machine is hot.
- Parity before timing: the copy's image and counters equal the engine's `Render()` exactly, on every view and arm.

## 9. Question 1 for the owner: which renderer is timed

- **(a) CPU tile renderer only.** The copy of the reference renderer with timers. Smallest build (about half a day).
  The time is real for this renderer, but it is a reference renderer on one thread, not a tuned one, so the saving may
  not carry over to a GPU renderer.
- **(b) CPU tile renderer, plus the viewer's GPU draw as a second, reported read.** Adds a hidden-window tool part: CPU
  cutoff, CPU sort of whole splats, quads on the GPU, timed with a GPU finish per frame. Its sort size is splats, not
  tile keys, so it answers a slightly different question. About one more day; needs a 256 x 256 GPU image read-back for
  the quality check.
- **(c) Build a GPU tile renderer first (compute shader: keys, sort, blend).** The closest to how splats are drawn in
  practice. Several days, a new renderer to verify against the CPU one before anything is timed.

## 10. Question 2 for the owner: which quality level the gate reads

All three candidates are timed in every case. The owner picks the one that decides:

- **(a) `const_d05`**, 90 % of views at 30 dB (202: 37.47 % of keys; worst old view 25.13 dB).
- **(b) `const_d10`**, 75 % of views at 30 dB (47.38 %; worst 24.22 dB).
- **(c) `const_d15`**, 90 % of views at 25 dB (57.17 %; worst 22.71 dB; about half the views below 30 dB).
- **(d) No single level:** the gate must hold at all three.

## 11. Question 3 for the owner: the gate (written before the run; none is picked here)

In every option the validity lines hold first: pins match, parity exact, the anchor equals 202's record, all 900 views
rendered for every arm, `full_twin` within 1.5 % of `full`, Turbo confirmed. A broken validity line is INCOMPLETE or
ERROR, never a FAIL of the idea.

- **(A) Faster, loss stated.** PASS when the median per-view ratio of the picked arm against `full` is below 1 and the
  upper end of its 95 % range is below 1. Quality is reported, not gated.
  Consequence: the easiest to pass. It can pass with the fresh views below the level 202 read, because the cut was
  tuned on old views; the report would say so, but the verdict word would not.
- **(B) Faster, and the quality level holds on the fresh views.** As (A), plus the share of fresh views at the level's
  dB is at least the level's share (for example at least 90 % at 30 dB or more).
  Consequence: a real verdict on both speed and quality. It can FAIL on quality alone while being faster; then the
  fail names the shell and the share that missed.
- **(C) A minimum saving, in every shell, and the quality level holds.** As (B), plus the frame is at least a stated
  share faster (owner's number, for example 10 % or 20 %) and the ratio is below 1 in each of the three shells.
  Consequence: guards against a win too small to matter and against one shell carrying the result. The strictest; the
  far shell, where few splats sit behind others, may fail it.
- **(D) Measurement only.** Validity lines alone; the times and the quality are a report. Never a winner, never
  graduated.
  Consequence: no risk of a wrong verdict, and no winner either; a gated run would still be needed later.

Under (A), (B) or (C) a PASS is a winner and graduates at once, unchanged. A FAIL gets the four checks before it is
recorded (time by part, device and format, right test conditions, an implementation check of my own code).

## 12. Stages and time estimates

| stage | what it does | estimate | timeout | device |
|---|---|---:|---:|---|
| source | pins of 185's arrays, split and constant file, 202's record, 33's dataset; the tool present; the seven numbers frozen | 5 s | 1 min | CPU |
| views | 900 fresh poses from the tool; angle to 33's directions | 10 s | 2 min | CPU |
| anchor | the 309 old test views, untimed; key sums against 202's record | 1 min | 5 min | CPU |
| quality | every fresh view and arm, untimed: PSNR, counters, parity with the engine, screenshots | 4 min | 15 min | CPU |
| time | the timed pass: 900 views x 7 arms x 7 repeats, about 20 ms per render expected | 15 min | 40 min | CPU, one thread, Turbo |
| summary | gate, ratios with ranges, time by part with shares, quality tables, `reports/summary.md` | 5 s | 1 min | CPU |

The 20 ms figure is my estimate from 202's rough wall time (about 154 ms per view for seven renders plus overhead); the
quick run measures it before the full run is launched. Quick mode: 16 directions, 5 000 splats, 128 x 128, 2 repeats;
wiring only, ends INCOMPLETE by design.

Build before the run: the tool, about 5 minutes (limit 15). With option 9 (b) or (c), a GPU stage is added after
`time` (about 5 minutes; the build time above grows as stated in section 9).

## 13. Folders

- New: `playground/215_constant_splat_cutoff_timed/` (README, `run_all.bat`, `configs/`, `scripts/`, `cpp/`, `tests/`),
  output under `playground/_output/215_constant_splat_cutoff_timed/`, tool build under `build-variants/x215`.
- Read only: `playground/33_gaussian_splat_view_culling`, `playground/185_splat_cutoff_matched_quality`,
  `playground/193_splat_cutoff_tradeoff_curve`, `playground/202_convolutional_splat_cutoff`, their outputs under
  `playground/_output/`, `playground/_shared/`, `src/`, `include/`, `assets/`, the root `CMakeLists.txt`, and every
  winner and graduated folder.

## 14. Not covered

- A GPU tile renderer, unless the owner picks 9 (c). With 9 (a) the result is a CPU, one-thread result.
- Real captured splat scenes. Bunny surface splats are opaque thin discs; captured scenes have soft, see-through
  splats, and both the saving and the loss will differ.
- Other meshes, other splat counts, other resolutions, other fields of view.
- Distances between or beyond the three shells: the constant is one number per shell and has no rule for a new distance.
- Moving cameras: views are separate still frames; flicker between frames is not measured.
- The learned arms (the networks and the pose table): they are not timed here. 202 counted them.
- Whether the three constants are the best ones: they are 185's medians and 202's cut amounts, kept as they were.
- A picture-quality measure other than PSNR.

## Owner's picks (multiple choice, 2026-11-27, decision 345)

Renderer (a) the CPU tile renderer only; quality level (a) const_d05, 90 % of views at 30 dB; gate (B) faster than the full sort with the 95 % range below equal AND the quality level holds on the fresh views. A pass is a winner.
