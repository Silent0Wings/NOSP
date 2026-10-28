# Report: view-aligned ROOT planes vs world-axis ROOT planes on real meshes

> Backlog entry **`view-depth-traversal-optimization`** — sub-tasks `diagnose-the-loss`,
> `oriented-vs-axis-on-contrast-meshes`, `logarithmic-t-band`.
> Produced by the CTest suite `bunny_view_depth_headroom`
> (`tests/spatial/test_bunny_view_depth_headroom.cpp`, Release build) and the
> machine-readable companion `view_depth_root_plane_report.csv` (per-pose rows for
> every number below).

**Run soundness:** PASSED — **137,057 checks, 0 failures**. Every forced-root tree in
the comparison has a real two-sided root; every winning tree of every family (box-test
winner and composite-cost winner alike) was rebuilt and traced against a brute-force
`BruteForceClosest` oracle for every ray of every contrast-mesh pose (misses included);
the depth family's builds were rebuilt twice and compared for determinism on all three
meshes; the band-derived variants were asserted to produce zero single-leaf roots. All
numbers below are **reported, not asserted** — no percentage is gated by any CHECK.

**Sign convention (every percentage in this document):**
reduction = `(baseline − view-aligned) / baseline × 100`. **Positive = view-aligned better.**
Every percentage names the metric it was measured on: *box tests* or *composite cost*
(`Ct·boxTests + Ci·triTests`, Ct = 1.0, Ci = 1.2).

---

## 1. Methodology

| Item | Value |
| --- | --- |
| Harness | `tests/spatial/test_bunny_view_depth_headroom.cpp`, CTest `bunny_view_depth_headroom` |
| Builder (all forced roots) | `SplitConstrainedBuilder::BuildWithSplit` — identical binned-SAH recursion below the root; only the root plane varies |
| Builder (unconstrained reference) | `SplitConstrainedBuilder::BuildDefaultSAH` — root chosen freely by SAH, one build per pose |
| Traversal kernel | `TraceRaySet` (counted path) for every family |
| Cost model | `Ct·boxTests + Ci·triTests`, Ct = 1.0, Ci = 1.2 (`BuildConfig` defaults) |
| Winner selection | per metric: **box columns** = candidate with fewest box tests (the suite's original rule); **cost columns** = candidate with lowest composite cost. A cost verdict is therefore min-vs-min under that metric, not one metric's winner priced under the other |
| Families | `depth` = 19 uniform t of `kViewDepthSweep` over the outer clamp [0.05, 0.95]; `depthlog` = same 19 candidates, log-spaced inside `ComputeViewDepthBand` (sub-task 3); `median` = 3 world axes at t = 0.5; `tuned` = best world axis = 3 axes × 19 offsets = 57 candidates; `unconstrained` = free SAH root |
| Degenerate gate | a forced root that leaves one side empty makes the builder fall back to a single-leaf tree (box tests = ray count, the gameable minimum); such candidates are rejected from **both** families before selection; counts below |
| Production guard (measured, not gated) | `MeshSplitter::ValidateSplit` at its default 5 % min-triangle ratio — the guard `OptimalSliceEvaluator` consults *before* scoring — evaluated on each quoted winner; reported in §4 |
| Soundness gates | valid winners on every pose; oracle parity for every ray of every contrast pose; depth-family determinism; band variants two-sided by construction |

### Meshes, poses, rays

| Mesh | Triangles | Poses | Rays / pose | Ray footprint | Depth-complexity threshold (top quartile, brute force, computed **before** any tree) |
| --- | --- | --- | --- | --- | --- |
| `external/3d/bunny.obj.txt` (Stanford Bunny) | 4 968 | 48 (16 equatorial + 16 helical + 16 polar, `kOrbitRadius` = 0.30) | 256 (16×16 grid) | view size **0.25** — the suite's fixed, bunny-tuned constant, generation **byte-unchanged** from the previous run | 1.3594 → 14 of 48 poses |
| `assets/models/elongated_diagonal.obj.txt` | 260 | 16 (`MakeAuditCameras` orbit ring, radius = 1.5 × AABB half-diagonal) | 256 (16×16 grid) | view size = halfDiagonal / radius = **1/1.5 ≈ 0.6667**, so the grid covers the mesh rather than only its centre | 0.2031 → 4 of 16 poses |
| `assets/models/high_depth_complexity.obj.txt` | 192 | 16 (same ring) | 256 (16×16 grid) | **≈ 0.6667** (same rule) | 6.1562 → 4 of 16 poses |

Depth complexity = mean triangle intersections per ray, brute force over the whole
triangle array for every pose, before any BVH exists (same operational definition the
bunny criterion uses). Contrast poses are `MakeAuditCameras`-style: mesh-scaled orbit
ring, azimuth swept over a full turn, elevation cycling −45°…+45°.

**Bunny comparability:** the bunny's pose generation (`GeneratePoses`) and ray
generation (`GenerateRays`, view size 0.25, jittered directions from seed 42) are
untouched, and its published numbers reproduce exactly from the previous run: on the
high-depth-complexity subset, **−4.13 % mean box tests / −5.83 % median box tests vs the
median axis**, **−6.55 % mean box tests vs the best-tuned axis**. (The previously
published −2.93 % *composite cost* figure prices the box-test winner; this report's
cost columns use each family's cost winner, which gives −2.951 % mean composite cost for
the same subset — a selection-convention difference, not a behavioural change.)

> **Update 2026-10-28 (`winner-selection-convention-diverges-from-labeler`):**
> `bunny_view_depth_headroom.md` now selects every family's winner by minimum composite
> cost (the labeler's rule), so the box-winner −2.93 % figure no longer exists and both
> reports use the same convention. That report's headline also moved to the production
> configuration (uniform-in-band family + 5 % guard): **−1.30 % mean box tests vs the
> median axis on the high-depth subset (UNMET)**; the uniform-outer family is kept there
> as a labelled historical series (−1.28 %). The −4.13 % figure above is stale (see
> `view-depth-bunny-figure-stale`, closed 2026-10-28: later code, not the toolchain). That
> closure measured −1.48 % under the old box-winner rule; −1.30 % is the same subset under
> the composite-cost winner rule and the production band, so the two do not conflict.

**Degenerate single-leaf candidates rejected** (per pose × 19): `depth` **133 of 912**
(bunny), **76 of 304** (elongated), **24 of 304** (stacked plates); `depthlog` 0, `median`
0, `tuned` 0 on every mesh. The pre-existing band audit agrees: raw AABB sweep single-leaf
133/912, 76/304, 24/304 (pre-fix), geometry-band sweep single-leaf 0, partition-guard
rejects 0 on all three meshes.

---

## 2. Per-mesh results

All means are over poses with a complete, valid family set (the full pose count of each
mesh). `unconstrained` = free-choice SAH root, the "does the root matter at all" reference.

### 2.1 Stanford Bunny — 48 poses, threshold 1.3594, top quartile n = 14

| Family | mean box tests | mean tri tests | mean composite cost |
| --- | --- | --- | --- |
| depth (uniform view) | 7 497.3 | 1 204.1 | 8 940.7 |
| depthlog (log view) | 8 386.4 | 1 406.3 | 10 068.3 |
| median axis (t = 0.5) | 7 355.1 | 1 248.8 | 8 852.6 |
| **tuned axis (best world axis)** | **7 116.8** | 1 208.0 | **8 558.6** |
| unconstrained SAH | 7 016.0 | 1 193.0 | 8 447.6 |

Reduction of the uniform depth family vs baseline (positive = depth better):

| Subset | Metric | vs median axis | vs tuned axis |
| --- | --- | --- | --- |
| all 48 | box tests | mean −2.678 %, median −5.091 %, [−12.882 %, +17.955 %] | mean −5.515 %, median −5.505 %, [−13.000 %, +1.951 %] |
| all 48 | composite cost | mean −1.771 %, median −3.842 %, [−13.661 %, +19.508 %] | mean −4.635 %, median −4.785 %, [−13.661 %, +2.302 %] |
| top quartile (14) | box tests | mean −4.132 %, median −5.828 %, [−10.759 %, +13.433 %] | mean −6.549 %, median −6.712 %, [−11.435 %, −0.189 %] |
| top quartile (14) | composite cost | mean −2.951 %, median −4.975 %, [−8.968 %, +15.964 %] | mean −5.432 %, median −5.545 %, [−10.528 %, −0.012 %] |

vs the unconstrained free root (all 48): box tests mean −6.904 %, median −6.785 %;
composite cost mean −5.878 %, median −5.767 %.
Pose wins vs tuned: **2 / 48** on box tests, **5 / 48** on composite cost (the five cost
wins are +0.06 % … +2.30 % composite cost).

### 2.2 Elongated diagonal beam — 16 poses, threshold 0.2031, top quartile n = 4

| Family | mean box tests | mean tri tests | mean composite cost |
| --- | --- | --- | --- |
| depth (uniform view) | 1 193.5 | 297.6 | 1 510.2 |
| depthlog (log view) | 1 168.6 | 250.6 | 1 452.8 |
| median axis (t = 0.5) | 1 163.1 | 172.1 | 1 364.0 |
| **tuned axis (best world axis)** | **1 094.9** | 765.4 | **1 350.7** |
| unconstrained SAH | 1 153.6 | 167.1 | 1 354.1 |

| Subset | Metric | vs median axis | vs tuned axis |
| --- | --- | --- | --- |
| all 16 | box tests | mean −3.119 %, median +2.392 %, [−53.061 %, +15.493 %] | mean −10.129 %, median −1.983 %, [−73.319 %, +6.922 %] |
| all 16 | composite cost | mean −11.414 %, median −4.514 %, [−74.423 %, +10.491 %] | mean −12.499 %, median −5.614 %, [−74.423 %, +7.256 %] |
| top quartile (4) | box tests | mean −20.132 %, median +2.392 %, [−53.061 %, +5.479 %] | mean −32.260 %, median −3.323 %, [−73.319 %, +0.799 %] |
| top quartile (4) | composite cost | mean −31.809 %, median −5.614 %, [−74.423 %, −2.645 %] | mean −31.809 %, median −5.614 %, [−74.423 %, −2.645 %] |

vs the unconstrained free root (all 16): box tests mean −3.944 %, median +2.219 %;
composite cost mean −12.076 %, median −4.980 %.
Pose wins vs tuned: **6 / 16** on box tests, **2 / 16** on composite cost.
The two catastrophic poses (6 and 14, box tests −73.3 % and −53.2 % vs tuned) are the
poses where the geometry band collapses to t ∈ [0.462, 0.538] and **18 of the 19 uniform
candidates degenerate to single-leaf**: the depth family has exactly one usable plane
there (its min = median = max cost = 2 176.8 composite cost).

### 2.3 Stacked plates, high depth complexity — 16 poses, threshold 6.1562, top quartile n = 4

| Family | mean box tests | mean tri tests | mean composite cost |
| --- | --- | --- | --- |
| depth (uniform view) | 3 222.2 | 1 226.4 | 4 173.7 |
| depthlog (log view) | 3 465.0 | 1 822.6 | 5 222.3 |
| median axis (t = 0.5) | 3 425.4 | 866.4 | 4 465.0 |
| **tuned axis (best world axis)** | **3 008.2** | 1 574.4 | 4 166.1 |
| unconstrained SAH | 3 023.4 | 785.4 | 3 965.8 |

| Subset | Metric | vs median axis | vs tuned axis |
| --- | --- | --- | --- |
| all 16 | box tests | **mean +5.180 %**, median +9.062 %, [−4.534 %, +17.660 %] | mean −7.277 %, median −5.501 %, [−13.189 %, −1.198 %] |
| all 16 | composite cost | **mean +5.883 %**, median +9.059 %, [−5.242 %, +21.365 %] | mean −0.938 %, **median +8.221 %**, [−12.322 %, +10.512 %] |
| top quartile (4) | box tests | **mean +10.394 %**, median +9.947 %, [+9.062 %, +12.632 %] | mean −3.876 %, median −4.115 %, [−5.501 %, −1.343 %] |
| top quartile (4) | composite cost | **mean +9.145 %**, median +9.102 %, [+9.059 %, +9.347 %] | **mean +8.646 %**, median +8.995 %, [+8.221 %, +9.025 %] |

vs the unconstrained free root (all 16): box tests mean −6.675 %, median −5.760 %;
composite cost mean −5.237 %, median −4.521 %.
Pose wins vs tuned: **0 / 16** on box tests, **8 / 16** on composite cost.

---

## 3. Diagnosis: bad plane, or does the SAH recursion wash the root out?

### (a) Spread of the depth family's valid candidates

Mean over poses of the per-pose min / median / max **composite cost** across the 19 valid
uniform depth candidates, and the mean per-pose max/min ratio:

| Mesh | min | median | max | max/min (mean per pose) |
| --- | --- | --- | --- | --- |
| Stanford Bunny | 8 940.7 | 10 798.6 | 12 728.0 | **1.412** |
| Elongated beam | 1 510.2 | 1 604.8 | 1 709.2 | **1.137** |
| Stacked plates | 4 173.7 | 5 624.3 | 8 723.8 | **2.083** |

### (b) Best-depth vs best-tuned-axis vs unconstrained-SAH, side by side

Mean **composite cost** (each forced family's cost winner; unconstrained is its single tree):

| Mesh | best depth | best tuned axis | unconstrained SAH | depth vs tuned (ratio of means) | tuned vs unconstrained (ratio of means) |
| --- | --- | --- | --- | --- | --- |
| Stanford Bunny | 8 940.7 | 8 558.6 | 8 447.6 | depth **+4.5 %** cost | tuned +1.3 % cost |
| Elongated beam | 1 510.2 | 1 350.7 | 1 354.1 | depth **+11.8 %** cost | tuned −0.3 % cost |
| Stacked plates | 4 173.7 | 4 166.1 | 3 965.8 | depth **+0.2 %** cost | tuned +5.1 % cost |

Per-pose mean reductions agree in sign and magnitude (uniform depth vs tuned, composite
cost): bunny −4.635 %, elongated −12.499 %, stacked plates −0.938 % (median +8.221 %).

### The production-guard asymmetry (scoring evidence)

`ValidateSplit`'s 5 % min-triangle ratio — the guard `OptimalSliceEvaluator` consults
before scoring — applied to each quoted winner:

| Mesh | depth box winners refused | depth cost winners refused | depthlog / median / tuned refused | mean worst-side share |
| --- | --- | --- | --- | --- |
| Stanford Bunny (of 48) | **35** | **36** | 0 / 0 / 5 (cost 7) | depth **5.5 %**, tuned **30.5 %** |
| Elongated beam (of 16) | 0 | 1 | 0 / 0 / 0 | depth 35.5 %, tuned 34.1 % |
| Stacked plates (of 16) | **14** | **15** | 0 / 0 / 0 | depth **4.8 %**, tuned **20.8 %** |

The suite's own degeneracy gate accepts any *two-sided* root, while the band/guard
demands ≥ 5 % per side; the uniform depth family's winners live in that gap. On the
stacked plates the four top-quartile depth winners have worst-side shares of 2.1–3.1 %
and **all fail the guard**, and **all eight** of that mesh's cost wins vs tuned come from
guard-refused winners — the one guard-clean cost winner (pose 14) *loses* by 9.376 %
composite cost. On the elongated beam both families are guard-clean (0–1 of 16 refused),
so its comparison is not shaped by this effect.

### (c) Conclusion, derived from the numbers above

**Elongated diagonal beam — the view-aligned PLANE is the problem, not the sweep.**
The depth family's internal spread is small (max/min = 1.137, i.e. ~14 % composite cost
across all 19 candidates), yet even its *best* candidate sits **+11.8 % composite cost**
(ratio of means; −12.499 % per-pose mean reduction) behind the best world-axis candidate,
while the world-axis family is *within 0.3 %* of the unconstrained SAH root
(1 350.7 vs 1 354.1 mean composite cost) — the axis family reaches the free-choice
optimum, the view family cannot get near it. The loss also survives a sweep fix: the
log band (§4) removes the sweep's pathology entirely (76 → 0 degenerate candidates; 19
usable candidates at every pose) and narrows but does not close the gap (−12.499 % →
−7.839 % mean composite cost vs tuned; −10.129 % → −7.222 % mean box tests vs tuned). It
is not a scoring artifact either: both families' winners pass the production guard on
this mesh, and selecting by box tests or by composite cost gives the same sign. This is
the mesh on which an oriented split was expected to win — a loss here is strong evidence
that view-aligned ROOT planes are inherently weaker than world-axis root planes for this
geometry.

**Stanford Bunny — root choice is largely washed out by the recursion, with a residual
plane penalty.** The three-way comparison clusters within ~6 % (best-depth +4.5 %
composite cost vs tuned, +5.8 % vs unconstrained; tuned +1.3 % vs unconstrained, all
ratios of means) while the depth family's own candidates span **41 %** (max/min 1.412).
That is the brief's first pattern: candidate choice *within* the view family matters far
more (≤ 41 %) than the family-vs-family gap (≤ 6 %), i.e. after the SAH recursion the
*identity* of the root plane barely separates the families — but the view-aligned family
still finishes a persistent ~5–6 % behind even taking its minimum, while the axis family
finishes within ~1 % of free SAH choice. A modest residual is therefore attributable to
the plane, not the sweep: the sweep already hands the family its best of 19. Caveat on
magnitude: 35 of 48 depth winners would be refused by the production 5 % guard (mean
worst-side share 5.5 %) versus 5 of 48 tuned winners (30.5 %), so the bunny comparison is
substantially a comparison of *sliver* view splits against *balanced* axis splits under
this harness's two-sided-only gate.

**Stacked plates — neither: family identity is irrelevant, grid granularity is not.**
Best-depth and best-tuned are within **0.2 %** composite cost (ratio of means; per-pose
mean −0.938 %, median +8.221 %) while the candidate spread inside the view family is
**108 %** (max/min 2.083) — root choice among candidates is decisive, view-vs-axis is
not. Meanwhile the unconstrained SAH root beats *both* forced grids by ~5 % composite
cost (3 965.8 vs 4 166.1 / 4 173.7 mean), which is a grid-granularity effect shared by
both families, not a view-aligned defect. The view family's visible wins on this mesh
(8 / 16 poses, +8.646 % mean composite cost on the top quartile) all rest on guard-refused
sliver planes (§3 guard table); on box tests it loses every pose (0 / 16).

**Is the bunny's loss inherent to the plane or an artifact of sweep and scoring?**
Both, in measurable proportions: the *sign* is inherent — every sweep variant tried
(uniform clamp, log-in-band) and both scoring metrics (box tests, composite cost) put
best-depth behind best-tuned and behind unconstrained SAH on the bunny and especially on
the elongated beam; the *magnitude* on the bunny is shaped by scoring, because the loose
two-sided gate lets the view family harvest sliver planes (35/48 refused by the
production guard) that the evaluator would never score, and because 133 of 912 uniform
candidates are burnt on empty AABB volume before selection even starts.

---

## 4. Log-spaced t band (sub-task 3)

`depthlog`: the same 19 candidates, `t_k = tMin · (tMax/tMin)^(k/18)` inside
`ComputeViewDepthBand`, endpoints pinned exactly to `tMin` / `tMax`; the `tMin > 0` guard
is present and never trips (band tMin ≥ `kMinViewDepthT` = 0.05 on every pose of every
mesh — 80 poses checked, 0 degenerate bands, 0 single-leaf log candidates). This is a
measurement, not a presumed fix.

Reduction of best-of-log vs best-of-uniform (positive = log better):

| Mesh | Subset | Metric | log vs uniform | log vs tuned axis |
| --- | --- | --- | --- | --- |
| Bunny | all 48 | box tests | mean −11.758 %, median −5.523 %, [−37.634 %, +0.837 %] | mean −18.104 %, median −13.358 % |
| Bunny | all 48 | composite cost | mean −12.503 %, median −6.252 %, [−39.459 %, +0.718 %] | mean −17.911 %, median −11.772 % |
| Bunny | top 14 | box tests | mean −8.102 %, median −4.764 % | mean −15.371 %, median −9.256 % |
| Bunny | top 14 | composite cost | mean −8.884 %, median −5.368 % | mean −14.989 %, median −9.012 % |
| Elongated | all 16 | box tests | **mean +0.950 %**, median 0.000 %, [−7.708 %, +24.485 %] | mean −7.222 %, median −4.146 % |
| Elongated | all 16 | composite cost | **mean +2.744 %**, median +0.728 %, [−5.633 %, +26.773 %] | mean −7.839 %, median −5.388 % |
| Elongated | top 4 | box tests | **mean +10.184 %**, median +20.996 % | mean −14.803 %, median −5.063 % |
| Elongated | top 4 | composite cost | **mean +12.033 %**, median +19.969 %, [+0.214 %, +26.773 %] | mean −12.560 %, median −5.388 % |
| Stacked plates | all 16 | box tests | mean −7.568 %, median −6.228 % | mean −15.383 %, median −15.465 % |
| Stacked plates | all 16 | composite cost | mean −24.967 %, median −20.878 % | mean −26.603 %, median −18.373 % |
| Stacked plates | top 4 | box tests | mean −5.728 %, median −5.192 % | mean −9.865 %, median −9.521 % |
| Stacked plates | top 4 | composite cost | mean −19.245 %, median −17.964 % | mean −8.932 %, median −7.317 % |

**Reading.** The empty-AABB-volume pathology is real — the uniform sweep loses 14.6 %
(133/912), 25.0 % (76/304) and 7.9 % (24/304) of its candidates to the degenerate gate,
and confining candidates to the band eliminates every rejection (0 on all three meshes)
while helping on exactly the mesh where the band bites hardest: the elongated beam
(top-quartile box tests +10.184 % mean, composite cost +12.033 % mean, log vs uniform).
But the log band loses on the bunny (−11.758 % mean box tests, −12.503 % mean composite
cost vs uniform) and badly on the stacked plates (−7.568 % mean box tests, −24.967 % mean
composite cost vs uniform), because the uniform family's winning positions are *outside*
the band: bunny winners sit at t ≥ 0.85 on 19 of 48 poses while the band's mean ceiling
is t ≈ 0.69, and stacked-plate winners sit at t ≤ 0.15 on 11 of 16 poses while the band
floor is t ≈ 0.50. The band encloses the ≥ 5 %-per-side window; this harness gates only on
two-sidedness, so the uniform sweep is free to win in the gap the band deliberately
excludes. Net: the log-spaced band is **not** a fix for the view-aligned family's deficit
— it helps one mesh, hurts two, and never turns any mesh's verdict vs the best
world-axis root positive.

---

## 5. Verdict (Done-when)

**Does any view-aligned root plane beat the best world-axis root plane on any real mesh
in this repository?** The best world-axis root plane = the `tuned` family winner
(3 axes × 19 offsets, selected per metric as described in §1).

* **Stanford Bunny — NO on both metrics.** Box tests: uniform view depth is
  **−5.515 % mean / −5.505 % median** vs the best world-axis root across all 48 poses
  (−6.549 % mean box tests on the top-quartile subset); pose wins 2/48. Composite cost:
  **−4.635 % mean / −4.785 % median** (−5.432 % mean composite cost top quartile); pose
  wins 5/48. The log variant is worse still (−18.104 % mean box tests, −17.911 % mean
  composite cost vs the best world-axis root).
* **Elongated diagonal beam — NO on both metrics, and this is the mesh built for
  oriented splits to win.** Box tests: **−10.129 % mean / −1.983 % median** vs the best
  world-axis root (−32.260 % mean box tests top quartile). Composite cost:
  **−12.499 % mean / −5.614 % median** (−31.809 % mean composite cost top quartile). The
  sweep-fixed log variant still loses: −7.222 % mean box tests, −7.839 % mean composite
  cost vs the best world-axis root.
* **Stacked plates (high depth complexity) — NO on box tests, YES on composite cost in
  exactly one cell.** Box tests: **−7.277 % mean / −5.501 % median** vs the best
  world-axis root, **0 of 16 pose wins** (−3.876 % mean box tests top quartile) — no.
  Composite cost: across all 16 poses **−0.938 % mean but +8.221 % median** (8/16 pose
  wins), and on the top-quartile high-depth-complexity subset **+8.646 % mean / +8.995 %
  median composite cost, 4 of 4 poses** — the only positive view-aligned cell in the
  matrix. Caveat, stated because it decides how much the cell is worth: all four of those
  winners fail the production 5 % `ValidateSplit` guard (worst-side shares 2.1–3.1 %)
  while every best-world-axis winner passes, the all-poses mean composite cost remains
  negative, and the guard-respecting log variant loses the same comparison by −8.932 %
  mean composite cost. Against the *fixed* t = 0.5 median axis (the original criterion
  baseline), the stacked plates DO favour the view-aligned root on both metrics
  (+5.180 % mean box tests, +5.883 % mean composite cost all poses; +10.394 % / +9.145 %
  mean top quartile) — but the median axis is not the best world-axis root.

**Final answer.** On box tests, **no view-aligned root plane beats the best world-axis
root plane on any of the three real meshes** — every mean and every median is negative
(bunny −5.515 % mean, elongated −10.129 % mean, stacked plates −7.277 % mean box tests).
On composite cost the answer is the same everywhere **except one cell**: on the
stacked-plates mesh's top-quartile high-depth-complexity subset the uniform view-aligned
root beats the best world-axis root by **+8.646 % mean composite cost** (and +8.221 %
median composite cost over all 16 poses) — a cell that rests on sliver planes the
production guard would refuse, and that disappears under the guard-respecting sweep.
Consequently the design-intent hypothesis ("a view-aligned root split genuinely beats a
world-axis root split on a real mesh") is **not supported on box tests anywhere**, and is
supported on composite cost only in that single guard-tainted cell; on the mesh where
oriented splits were expected to dominate, the view-aligned root plane loses on both
metrics even after the sweep pathology is removed — which points at the **plane itself**
as the dominant cause of the loss, with sweep waste (14.6–25 % of candidates degenerate)
and the two-sided-only scoring gate shaping the magnitude, not the sign.

---

## 6. Reproducing

```
cmake --build build --config Release
ctest --test-dir build -C Release -R bunny_view_depth_headroom --output-on-failure
```

Suite runtime ≈ 44–53 s. Artifacts rewritten on every run:
`.ignore/benchmark_results/view_depth_root_plane_report.csv` (per-pose rows for all
three meshes: family winners, candidate-cost spreads, reductions, guard verdicts) and
`.ignore/benchmark_results/bunny_view_depth_headroom.md` (the pre-existing bunny
criterion report, unchanged methodology).
