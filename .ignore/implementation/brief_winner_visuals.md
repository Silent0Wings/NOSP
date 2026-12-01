# Brief: visuals for the winner sections of the ideas book

Owner, 2026-12-01: the winner sections lack diagrams and, above all, visuals. Each has only flow boxes (TikZ) and
tables. No data plot, no geometry picture, no real render.

## Goal

A reader who only looks at the pictures of a winner's section understands (1) what the method does to the scene and
(2) how much it gained, against what.

## Target per winner

At least THREE new pictures in its section, in this order of importance:

1. **Result plot** (matplotlib): the winner's deciding numbers per tier, mesh or scene, against its baseline, with the
   95 % range where the record gives one. The baseline is a visible line or bar (ratio 1.0, or the baseline's own time).
   One glance must show "how much faster, on what".
2. **Mechanism picture with geometry** (matplotlib): the scene as the method sees it. A camera with its view cone, the
   mesh or splat cloud as simple shapes, and what the method skips, keeps, stores or looks up: hidden parts greyed,
   cells, zones around stored views, shells, table buckets, tree planes, light volumes, shadow casters. Not boxes and
   arrows: that already exists as TikZ.
3. **Real picture** when the record or the app has one: a rendered frame, a screenshot sheet, an app screenshot.
   Search, for winner NNN: `winning_ideas/_output/NNN_*/**/*.png`, `playground/_output/NNN_*/**/*.png` (folders named
   screenshots, shots, figures), `doc/repport/figures/snapshots/`, `.ignore/package/smoke_stage/feature_NNN.png`.
   Compose up to four into one labelled panel with matplotlib (read them with PIL; do not re-render anything). If no
   real picture exists, make a second data plot instead (time by part, hit rate, memory, wrongly hidden parts) and say
   in your report that no real picture exists.

## Style (follow the reference)

Read first, as your style reference (read only, never write there):
`C:\Users\Gica\Github_Clones\Onion 1-NN cache\.ignore\skills\paper-visuals\SKILL.md`
and two of its scripts as models: `C:\Users\Gica\Github_Clones\Onion 1-NN cache\.ignore\visuals\onion_zone_shapes.py`
(geometry) and `...\onion_results_plots.py` (data plots), plus the shared helper `plane_glyph.py`. Look at two of the
finished pictures to see the level expected:
`C:\Users\Gica\Github_Clones\Onion 1-NN cache\doc\repport\diagrams\onion_zone_shapes.png` and `onion_gpu_results.png`.

Rules taken from that skill: matplotlib with the Agg backend, DejaVu Sans, 300 dpi, white background,
`bbox_inches="tight"`; the palette of the skill (orange `#E8701A` for the method, grey `#94A3B8` for baselines, red
`#DC2626` for misses and wrongly hidden parts, green `#15803D` for pass, sky `#38BDF8` for view cones, dark `#1F2937`
for text); visual legends (swatches and sample glyphs); nothing clipped at the edge; text readable at the printed width
(the figure is printed about 6.5 inches wide: choose figsize around (7.0, 3.2) to (7.0, 4.5) and font 7.5 to 8.5).

## Hard rules

- **Numbers only from the record.** Sources for winner NNN, all read only: its line in `doc/ideas/catalog.json`
  (search the id), `winning_ideas/NNN_*/GRADUATION.md` and `README.md`, and under
  `winning_ideas/_output/NNN_*/full/` or `playground/_output/NNN_*/full/` the summary files (`gate_summary.md`,
  `summary.md`, `scores.json`, `verdict.json`) and CSV files. Never invent, estimate or "typical" a number. The
  geometry picture is a schematic: label it "schematic, not to scale" inside the picture, and put no measured number on
  it unless it is from the record.
- Name the source file of every number in the script's docstring and in the figure caption.
- **Never edit** anything under `winning_ideas/`, `playground/`, `src/`, `tools/`, or the onion folder. You write only:
  scripts in `doc/repport/figures/winners/scripts/wNNN_<name>.py`, pictures in
  `doc/repport/figures/winners/wNNN_<name>.png`, and the winner's section `doc/repport/ideas_book/winners/NNN_*.tex`.
- Each script is self-contained (no import from another worker's script; copy a small helper if you need one), takes
  no arguments, and writes its one picture. Paths inside it are built from the script's own location.
- Run your scripts with `C:\Users\Gica\Github_Clones\NOSP-\tools\training\.venv\Scripts\python.exe -B <script>` (it
  has matplotlib, numpy and PIL), each with a time limit. Then LOOK at each PNG with the Read tool and fix what is
  wrong: overlapping text, clipped labels, unreadable sizes, a legend covering data, empty space.
- Do not run LaTeX, git, the app, any flow, any tool `.exe`, or anything that starts a background process. Never scan
  whole drives. Do not install packages.
- In the `.tex`: add each picture where it helps (the result plot near the results, the geometry picture in the
  mechanism part, the real picture in or after the visual or results part), in the form the section already uses:

  ```latex
  \begin{figure}[H]\centering
  \includegraphics[width=.92\linewidth]{figures/winners/wNNN_name.png}
  \caption{One or two plain sentences: what the picture shows and what to see in it. Source: the record file.}\label{fig:wNNN-vK}
  \end{figure}
  ```

  and refer to it once in the text with `\Cref{fig:wNNN-vK}`. Use labels `fig:wNNN-v1`, `-v2`, `-v3` (check they are
  not already used in the file). Change nothing else in the section. First person, plain short sentences. NEVER the
  word "agent" in a `.tex` file. No em dash. Escape `%`, `_`, `&` in captions.

## Report back

Per winner: the pictures made (file names), what each shows, the record files the numbers came from, whether a real
picture existed, and anything you could not do or were unsure about. Say plainly if a picture is weak.
