# Winners report: page-by-page figure review done in chat (owner's request, 2026-12-01)

Pages are rendered with Ghostscript (`scratchpad/render_winners.ps1`): poppler's pdftoppm draws thin TikZ lines wrongly
and must not be used for judging. Verdicts: OK / ADJUST (correct, unclear) / FIX (wrong). "done" = fixed and re-read.

## Idea 09 (pages 3-14, seen in the old build of 13:40)
- Fig 1 glance: OK. Fig 2 run time: OK. Fig 4 pipeline: OK. Fig 5 architecture: OK. Fig 6 side by side: OK (poppler artefact).
- Fig 3 mechanism picture: OK; the hatched "greyed part" ellipse is not explained in the caption. ADJUST (todo).
- Fig 7 repository diagram: OK. Fig 8 app screenshot: OK (app's own text).
- Fig 9 clean app picture: title said "with 53" (fixed by the reviewer to 59; re-check in the new build). The picture is
  too tall: its caption runs into the page number. FIX (todo: height limit on every winner picture).
- Fig 10 training, Fig 11 gate, Fig 12 sequence, Fig 13 result plot: OK.
- Fig 14, Fig 15 ratio charts: the x axis has no tick labels (only "0.5" on Fig 15). ADJUST (todo, shared chart style).
- Fig 16, Fig 18 bar charts: OK. Fig 17 pie: the "2.8 s" label overlaps the 22.4 s slice label. ADJUST (todo, shared pie macro).

## Shared fixes (apply to every section)
- done: text-panel app pictures removed from 17 sections (owner: clean only); every picture has a height limit.
- done: 9 ratio charts had ticks outside their range (no axis numbers): automatic ticks now.
- done: pie macro writes each value in the legend (no overlapping numbers in small slices).
- done: unescaped percent signs in captions of 62 and 165 (they had stopped every build since the afternoon).

## Idea 14 (pages 14-22, new build)
- Fig 18 glance, 19 run time, 20 mechanism, 21 pipeline, 22 architecture, 23 side by side, 24 repository diagram: OK.
- Fig 25 clean app picture: caption said "frame 60" and "scene itself"; the picture is view 4 of 600 with the cost box. FIX done (caption).
- Fig 26, 27, 28: OK. Fig 29 result (numbers recomputed from the table: all match), 30, 31: OK.

## Idea 47 (pages 23-35)
- Fig 32 to 43: OK (33: H0 roots do differ per view; H1 root fixed).
- Fig 44, 45, 46 ratio charts: no axis numbers. Covered by the shared fix.
- Fig 47 range chart: OK. Fig 48 pie: overlapping numbers. Covered by the shared fix.
- done: 8 floating figures fixed in place (figure numbers were out of order on the page, e.g. 55 before 54).
- done: bar charts of times and counts no longer show a negative part of the axis.

## Idea 56 (pages 36-45)
- Fig 49 to 53, 56, 57, 58, 60, 61: OK. Fig 59 result picture: OK (small text).
- Fig 54/55 out of order on the page: shared fix. Fig 62 time chart started at -40 s: shared fix.

## Idea 59 (pages 46-55)
- Fig 63 to 71, 74 (numbers checked against the table), 75: OK.
- Fig 68 out of order: shared fix. Fig 72, 73 no axis numbers: shared fix. Fig 76, 77 negative axis: shared fix.

## Idea 61 (pages 56-65)
- Fig 78 to 81, 84 (four identical frames, caption says so), 85, 86, 87, 90: OK.
- Fig 82 architecture: said "2 predicted levels" while the settings card and Fig 85 say 4 exported levels. FIX done: "4 exported levels, 2 used".
- Fig 83 out of order, Fig 88/89 no axis numbers, Fig 91 negative axis: shared fixes.

## Idea 62 (pages 66-74)
- Fig 94 mechanism: the view cone ran under the scene box and did not cover the mesh. FIX done (cone from the camera across the mesh), re-read.
- Fig 92, 93, 95, 96, 98: OK. Fig 97 out of order: shared fix.
- Idea 62 rest: Fig 99 to 103 OK; Fig 104 negative axis: shared fix.

## Idea 75 (pages 75-86)
- Fig 105 to 114 OK. Fig 115, 116, 117: every value checked against Table 8, all match.
- Idea 75 rest: Fig 118 OK; Fig 119 pie: shared fix.

## Idea 81 (pages 87-95)
- Fig 120 to 124, 126 to 132: OK.
- Fig 125 six shapes: the picked plane sat at the same spot, at the left edge, on every shape. ADJUST done (a different plane per shape, inside the mesh), re-read.

## Idea 125 (pages 96-104)
- Fig 133 to 145: OK (139 redrawn earlier: a miss now shows a new mask; 140 clean three-panel picture OK).

## Idea 145 (pages 105-112)
- Fig 146 to 159: OK. Values of 157, 158, 159 checked against Table 11.

## Idea 146 (pages 113-122)
- Fig 160 to 174: OK (171, 172, 173 values checked against Table 12). Fig 166: the arrow out of the highlighted cell is not explained (left as is, minor).

## Idea 147 (pages 123-131, seen to Fig 185)
- Fig 179 and Fig 181: skipped bins alternated with kept ones (grey, green, grey, ...). Bins facing away are neighbours, as Fig 180 shows. FIX done: the two away-facing bins are next to each other.
- Fig 175 to 178, 180 (redrawn earlier), 182 to 185: OK.
- Idea 147 rest: Fig 186, 187, 188 OK.

## Idea 149 (pages 132-141)
- Fig 189 to 194, 196 to 207: OK (200: V3 and V2 values match the table and the two records).
- Fig 195 sketch: the four variant boxes overlapped each other. ADJUST done (spaced apart).

## Idea 157 (pages 142-149)
- Fig 208 to 220: OK (218 and 219 match Table 15).

## Idea 160 (pages 150-158)
- Fig 222 run time: the arrow from the network ended under the draw box, not at it. ADJUST done.
- Fig 221, 223 to 235: OK (231 uses 160's own run for V3, so its V3 values differ slightly from 149's; 234 "about" values labelled).

## Idea 162 (pages 159-167)
- Fig 236 to 248: OK (245, 246 match Table 17; 238 kept groups follow the overlap test).

## Idea 164 (pages 168-178, seen to Fig 257)
- Fig 254 sketch: caption said two lights touch the tile, but one was drawn two tiles away with no reach shown. FIX done: lights drawn with their reach; two reach the tile, one (magenta) does not.
- Fig 249 to 253, 255, 256, 257: OK.
- Idea 164 rest: Fig 258 to 263 OK (259, 260 match Table 18).

## Idea 165 (pages 179-188)
- Fig 266: the note under the plot ran out of its frame on both sides. ADJUST done, re-read.
- Fig 276: axis numbers printed as "5 x 10^-2". Shared fix (plain numbers on every chart).
- Fig 264, 265, 267 to 275, 277 to 280: OK (273 to 276 match Table 19).

## Idea 168 (pages 189-197)
- Fig 287 sketch: caption says each object keeps a different part, but all six were drawn the same. FIX done.
- Fig 281 to 286, 288 to 298: OK (291 to 293 match Tables 20, 21).

## Idea 169 (pages 198-206)
- Fig 305 sketch: its label spoke of a "dark area" that was not drawn. FIX done: kept part green, skipped part magenta, caption says so.
- Fig 306: a second picture of the same app scene (owner: one only). Removed; Fig 307 stays.
- Fig 310: title ran into the baseline label. ADJUST done, re-read.
- Fig 299 to 304, 307 to 309, 311, 312: OK (match Tables 22, 23).

## Idea 171 (pages 207-216)
- Fig 313 to 328: OK (315 checked: hit = camera inside the zone, miss outside, grey outside the cone; 322 to 325 match Tables 24, 25).

## Idea 174 (pages 217-224, seen to Fig 338)
- Fig 329 to 338: OK (331c: 10 commands for 10 kept bins). Minor, left: two labels in 331a sit close to the boxes.
- Idea 174 rest: Fig 339 to 342 OK (match Table 26).

## Idea 175 (pages 225-234)
- Fig 343 to 358: OK (345 redrawn earlier: kept and skipped follow the sun and the cone; 352 to 355 match Tables 27, 28).

## Idea 180 (pages 235-241, seen to Fig 363)
- Fig 361 sketch: said layer 2 runs the network for zone 3 while the camera is in zone 1; the caption and the method say the next zone. FIX done (zone 2; camera label moved off the box edge).
- Fig 359, 360, 362, 363: OK.
- Idea 180 rest: Fig 364 OK.

## Idea 183 (pages 242-249)
- Fig 365 run time: the arrow from "camera view" ran straight through the field-file box. FIX done (file box above the pass).
- Table 34: ran off the right edge of the page, last columns cut. FIX done (grouped two-line heads).
- Fig 366 to 370: OK (369 matches Tables 33, 35).

## Idea 190 (pages 250-257, seen to Fig 375)
- Fig 371 to 375: OK.
- Idea 190 rest: Fig 376 OK (matches Tables 36, 37).

## Idea 191 (pages 258-264)
- Table 38: long mesh names ran into the triangle column. FIX done (names shortened to six id characters, said in the caption).
- Fig 377 to 381: OK (small text in 378 and 380, readable).

## Idea 205 (pages 265-271, seen to Fig 388)
- Fig 382 run time: an arrow ran through the "tree for this frame" box. FIX done (box moved to the end of the row).
- Fig 383 to 388: OK.

## Idea 209 (pages 272-279)
- Text under Table 41: a file path ran off the right edge of the page. FIX done (reworded).
- Fig 389 to 393: OK (392 matches Tables 41, 42). 390: one label sits over a grey copy (see below).

## Idea 211 (pages 280-285)
- STRUCTURAL FAULT: idea 211 appeared twice in the report. The file of idea 212 began with a stale, older copy of the
  211 section (93 lines, with duplicate labels and a wrong figure reference). FIX done: the copy is removed.
- Fig 394 run time: the arrow out of "new entries in the shared cache" ran back through its own box. FIX done.
- Fig 395 to 398: OK (398 matches Table 43).

## Idea 212 (pages 289-294 of the old render)
- Fig 401 run time: the red and the green box overlapped. FIX done (rows spaced apart).
- Fig 402 to 405: OK (405 matches Tables 45 to 47).

## Idea 213 (pages 295-300)
- Fig 406 run time: same fault as 211, the arrow ran back through its own box. FIX done.
- Fig 407 to 410: OK (410 matches Table 48).

## Idea 220 (pages 301-306 of the old render)
- Text under Tables 50, 51: a file path ran off the page. FIX done (reworded).
- Fig 411 to 415: OK (412: stop at splat 8 = 97 % opaque, recomputed; 415 matches Tables 50, 51).

## Idea 222 (pages 307-313)
- Fig 416 run time: the arrow ran through the "sine file" box. FIX done.
- Fig 417 to 421: OK (421 matches Table 52). 417: formula text is small but readable.

## Idea 223 (pages 314-320, seen to Fig 426)
- Fig 422 run time: the arrow ran through the "learned surface" box. FIX done.
- Fig 423 (ray geometry checked: lit points left of the statue are skipped, the rest tested), 424, 425, 426: OK.
- Idea 223 rest: Fig 427 OK (matches Tables 54, 55).

## Idea 231 (pages 321-327)
- Fig 434 result plot: WRONG LABEL. The grey points were labelled "winner 220's arm" on an axis "time / const_best",
  which reads as 220 being faster than the constant. The record says they are onion time / winner 220's time
  (220 is in fact 5.6 to 14.6 % slower than the constant). FIX done: legend, axis, baseline label and caption.
- Fig 428 run time: ran off the right edge of the page ("picture" cut). FIX done.
- Tables 56 and 60: ran off the page or had merged heads. FIX done.
- Fig 429 to 433: OK.

## Idea 232 (pages 328-334)
- Fig 435 run time: slightly over the right margin. ADJUST done. Fig 436 (cone lengthened earlier), 437 to 439: OK (match Tables 62, 63).

## Idea 238 (pages 335-340)
- Fig 440 run time: ran past the right margin. FIX done.
- Fig 441 (floor logic checked: the 28 dB floor stops earlier), 442, 443, 444: OK (match Tables 68, 70).

ALL 39 IDEAS EXAMINED.

# Text conformity pass (owner's second request, 2026-12-01)
Method: (1) every decimal number of each section looked up in that idea's own graduation record, verdict, summaries
and configs (scratchpad numcheck2.py); the 90 not found were read one by one: drawing coordinates, differences of two
recorded values, or values of a cited neighbour idea, six traced by hand. (2) wording rules, header fields against the
catalog, sources on disk (confcheck.py). (3) for all 39 ideas, the page's lead, limits, task and result read beside
GRADUATION.md and verdict.json (sidebyside.py).
Result: all 39 sections state the recorded verdict, gate and numbers, and carry the record's caveats (weak baselines,
BROKEN/REVIEW integrity marks, unearned or conditional passes, the changed gate of 211).
Fixed: 191 header said family "Splits", method "inference" (catalog and parent 81: gradient, build rule); 220 header
said family "Splat rendering" (catalog: culling); 09 named a source file at a path that does not exist.
