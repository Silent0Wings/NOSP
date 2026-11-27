# Plan: idea 212, the batched shared hide-mask cache, judged on mean frame time

Status: PLAN, 2026-11-26. Folder `playground/212_batched_cache_mean_frame/`. A variant of idea 211 (itself a variant of
winner 209). Ideas 209 and 211 are read and copied, never edited.

**OWNER'S CHOICE (multiple choice, 2026-11-26):** "New variant, mean-frame gate": the same batch method re-timed on fresh
camera paths, with a gate written before the run on mean frame time and the worst path, against 209's arm, live culling
and winner 168's tables; hole counts measured; 211 stays a recorded fail.

## 1. Why (decision 319)

Idea 211 tied 209's arm on the median frame (0.971 and 0.998) and failed its gate, but its mean frame time was about 65 %
lower, its 99th percentile host time 17 times lower, and it lost to live culling on no path against 13 of 27 for 209's
arm on mean frames. The median does not see the slow frames; the mean does.

## 2. Method

Unchanged from idea 211's `shared_batch`: 209's shared cache (distance-aware zone, at most 16 answers per frame ranked
by screen size), the frame's misses answered by one batched GPU call per mesh, no read-back, masks used the same frame.

## 3. Data

Single-mesh scenes of 160 and 640 copies of T100k_1 (209's scene layouts, pinned) with **27 NEW camera paths per scene**
(new path seeds, never timed by 209 or 211; the same path families and counts as 209's run 2, built with 209's scene
functions read by path). 209's three retrained networks (pinned). Nothing is trained.

## 4. Arms, one run

`shared_batch` (gated), `shared` (209's arm), `per_copy`, `obj_frustum`, `obj_frustum_pyr`, `tables_168`, `draw_all` and
its A/A twin. Dropped: the fence arm and the budget-4 arms (decided by idea 211).

## 5. Gate, fixed before the run

Statistic: MEAN frame time over all timed samples of a path (not the median). For each baseline B in {209's `shared`,
live culling = the faster live arm per size on pooled mean frame time, `tables_168`} and each scene size (160, 640):

1. the ratio mean(`shared_batch`) / mean(B) per path, median over the 27 paths, is below 1, with the upper end of its
   95 % bootstrap range over paths below 1; worst of the 3 model seeds;
2. worst path: on every path the ratio against live culling is below 1 (the largest of the 27 ratios, worst seed).

PASS = every line holds at both sizes. Mine, named: the A/A control within 1.5 % (on the mean statistic as well as the
median), Turbo, the run alone, priming with 64 frames as 209 and 211, the bootstrap.

Reported, never gated: the median-frame ratios (211's statistic), 99th percentile host time per frame, per-path win
counts, time by part, wrongly hidden pixels weighted by screen size for `shared_batch` AND `shared` AND `tables_168`
(the holes pass must cover the batch arm), the cold pass, inference device (GPU; no CPU arm).

## 6. Code

Copy of idea 211's folder and tool as x212 (fence and budget arms may stay in the tool, not in the run's arm list); the
holes pass extended to `shared_batch` (and to `tables_168` if the tool can); a scenes stage that builds the new paths;
score and summary on the mean statistic. Parity as 211 (batch masks equal 209's arm on the gated scenes).

## 7. What a result means

PASS: a winner (the batched cache), graduated; winner 209 keeps its record with its dated note. FAIL: the leg and the
path that failed, with the time by part.
