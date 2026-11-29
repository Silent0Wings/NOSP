# Plan: idea 230, splat cells and a per-view stop level on top of winner 220

Owner's request and picks, 2026-11-29. Folder: `playground/230_splat_cells_view_stop`. Todo and queue id:
`idea-230-splat-cells-view-stop`. This build is: files, small tests, one quick wiring run. No full run.
Winner 220, idea 219 and `playground/_shared` are never edited. They are read by path or copied under new names.

## 1. Declaration (fixed before any run)

**Question.** On the four real captured scenes, does winner 220's frame (CPU reference splat renderer, one thread,
512 x 512, a pixel stops at 97 % opaque) get faster when (a) whole cells of splats are skipped before projection and
sort, and (b) the stop level is chosen per view, with the answers read from a stored cache and a small tree model as
fall-back, while every judged view stays at 35 dB or more against the full sort?

**Baseline.** `base_t03`: winner 220's arm (stop 0.03, no cells), timed in the same run, same views, same tool.

**Arms.**

| arm | tool spec | role |
|---|---|---|
| `full` | `none` | the reference picture (engine's stop level 0.0001); time reported |
| `base_t03` | `stop:0.03` | BASELINE: winner 220's arm |
| `base_twin` | `stop:0.03` | control: the baseline again; time within 1.5 %, picture equal |
| `frustum_t03` | `frustum:0.03` | reported: cells skipped only by an exact box test against the view frustum, no cache, no model |
| `cells` | `cells:0.03` | ARM cells: cache mask (model on a miss), stop 0.03. Judged, own pass or fail |
| `level` | `level` | ARM level: stop level per view from the cache (model on a miss). Judged, own pass or fail |
| `both` | `both` | ARM both: the two together. DECIDES the idea |
| `both_model` | `both_model` | reported: as `both` with the cache switched off, so the model answers every view |
| `oracle_both` | `oracle_both` | reported ceiling: this view's own measured mask and loosest level, no error |

Extra parts I added, in plain words: `frustum_t03` shows how much of the cells gain is a plain box test that needs
no cache; `both_model` shows what the fall-back alone is worth; `oracle_both` shows the most a perfect answer could
give (a check that a loss is the idea's and not my implementation's). None of the three is judged.

**Gate (owner's pick, verbatim).** PASS when, on all four real scenes, the arm's median per-view frame time ratio
against winner 220's arm (stop 0.03) and the upper end of its 95 % range are below 1, and every judged view is at
35 dB or more against the full sort, with the cache lookup and the model's inference time counted inside the frame
time. The three arms are judged separately; the idea passes if arm "both" passes; the other two are reported with
their own pass or fail. Holes (wrongly hidden parts) are reported only, never a criterion, but the 35 dB bar is a
criterion as in 220.

GateSpec: quantifier `every`, unit `scene`, minimum 4 units, criteria `median_ratio_below_1 == 1`,
`ci_upper_below_1 == 1`, `all_views_at_level == 1`, rows of arm `both`. The rows of `cells` and `level` are computed
with the same function and written as "reported verdict: pass / fail" in the summary and in `reported_arms.json`.

**Validity lines** (a broken line is INCOMPLETE or ERROR, never a FAIL of the idea):
1. Scene files match winner 220's pins; the tool matches its own sha256 written at build; decode hashes equal 219's.
2. Views: four lists per scene (train, calib, timed, quality_only), all new seeds. Judged views (timed and
   quality_only) are at least 2 degrees from every view of ideas 219 and 220, and from every train and calib view.
   Calib views are at least 2 degrees from train views. The truth of judged views is computed only after the policy
   file is written; the policy file's sha256 is recorded then and is unchanged at the quality and timing stages.
3. Reorder check: `full` on the cell-ordered splats against `full` in file order is at 60 dB or more on 2 views
   (only exact depth ties can change). The engine's own Render equals the timed copy on `full` for every judged view.
4. `base_twin`'s picture equals `base_t03`'s exactly; `base_twin`'s time is within 1.5 % of `base_t03`'s.
5. `oracle_both` at rung 0 mask check: with a view's own measured mask and stop 0.03 the picture equals `base_t03`'s
   exactly (checked on the calib views; a cell with no visible contribution changes nothing).
6. Every render succeeded, no tile key overflow; view counts complete; every timed frame ok; tile keys of a timed
   frame equal the quality pass of the same view and arm.
7. Power plan reads Turbo before and after each timed stage.
8. Model files: flat file against the library within 0.0001; C++ against the flat reference within 0.0001 (level)
   and equal mask bit counts; both tree families were fitted (a missing library stops the stage, no arm dropped).

**Limits known before the run.** One CPU thread, reference renderer; orbit views only (three distance bands, all
looking at the scene centre), so the "view direction bin" of the cache key is always the same bin here; one colour per
splat; no flicker test between frames; the cache covers the orbit zones only.

**Not claimed.** A new technique (cell culling and a stop level are known knobs); a GPU or multi-thread renderer;
views from inside the scene; that the model is needed (reported by `both_model` and the hit rate); that the saving
carries to other scenes.

## 2. Design

### 2.1 Cells
A balanced k-d split by splat count, depth 12: 4096 cells (211 splats per cell on bonsai, 296 truck, 766 garden,
747 stump). Why not a uniform grid: captured scenes have a dense centre and a huge thin background, so a grid puts
most splats into a few cells; equal counts make every skipped cell worth the same. Build (once, at load, untimed):
split at the median of the widest axis of the node's centre box, ties by (coordinate, file index); leaves numbered
left to right. The splat arrays are then reordered so each cell is one contiguous range, file order kept inside a
cell. Skipping a cell is skipping a range: no per-splat branch, no index table, the kept splats stay in memory order.
A mask is 4096 bits = 64 words of 64 bits = 512 bytes (8 cache lines). Per cell I keep: the range start, the box
of its splats' 3-sigma boxes (for the exact frustum test), the box centre and half diagonal, and the list of
neighbour cells (k-d regions whose closed boxes touch) for dilation. All arms run on the reordered splats.

### 2.2 Per-view truth (offline, untimed)
One "ladder pass" per view: the full render (stop 0.0001), and while a pixel blends, each time its remaining light
first falls under a ladder level the pixel's colour so far is stored for that level. One pass gives the full picture
and the exact picture of every ladder level (same floats as a render at that level; tested). It also keeps, per splat,
the largest contribution it made before its pixel reached 0.03. From this:
- `cellmax[view][cell]` = largest contribution of any splat of the cell. A cell is needed when `cellmax > contrib_eps`
  (`contrib_eps` = 0: nothing visible at all, which also covers cells outside the frustum).
- `psnr[view][rung]` against the full picture. The loosest passing rung `L*` = the largest rung r with every rung
  0..r at 35.25 dB or more (0.25 dB slack). The model's target `lstar` = log10 of the level where the PSNR crosses
  35.25 dB, by straight-line interpolation in (log10 level, PSNR), clipped to the ladder's ends.

Ladder (7 rungs): 0.03, 0.035, 0.04, 0.05, 0.065, 0.08, 0.10. It holds 220's reported levels 0.03, 0.05 and 0.10.
The in-between rungs are needed: on truck only 26 of 96 views hold 35 dB at 0.05 (220's record), so with 0.05 as
the next rung the median truck view would stay at 0.03 and the ratio could not go below 1.

Truth time, from 220's measured full frames (0.68 / 0.72 / 1.38 / 0.94 s) times 1.3 for the level snapshots:
432 views (384 train, 48 calib) per scene = about 6.4 min bonsai, 6.7 truck, 12.9 garden, 8.8 stump, 35 min in all.

### 2.3 Cache (the onion cache pattern: a stored answer reused while the camera stays in a zone)
Key, 32 bits, from the camera pose in the scene's orbit frame: azimuth bin (15 degrees, 24 bins) | elevation bin
(10 degrees) << 8 | distance bin (round(ln(dist / demo dist) / ln 1.2) + 128) << 16 | view direction bin << 24.
View direction bin: 0 when the camera looks within 2.5 degrees of the scene centre, else 1 + the octant of the
forward vector. The three bands 0.7, 1.0, 1.4 fall into three different distance bins.
An entry exists for a key that has at least 1 train view of its own and at least 3 in its zone set. Zone set = the
key's own zone, or with `zone_ring` 1 also the 8 zones around it (azimuth and elevation bin plus or minus 1, same
distance and direction bin, azimuth wraps). Entry mask = OR of the needed cells of every train view of the zone
set, then dilated by `cell_ring` rings of neighbour cells. Entry rung = the smallest `L*` of those views minus
`cache_extra_rungs`. Lookup at run time: binary search in the sorted key array (about 200 keys), then the 512-byte
mask and one rung byte. No dilation at run time: it is baked in.

### 2.4 Fall-back models (a miss), tree models only, CPU, native
Inputs are 8 numbers per view (`f0..f7`: sin and cos of the azimuth, elevation / 90, ln(dist / demo dist), the forward
vector in the orbit frame, off-centre angle / 45). No network is planned, so nothing trains on the GPU. Trees are
fitted on the CPU in `tools/tabular/.venv` (scikit-learn 1.6.1, LightGBM 4.6.0; other versions stop the stage).
- Level: target `lstar`. Two families, both always fitted: random forest (200 trees, depth 8) and boosted trees
  (LightGBM, 200 trees, 15 leaves, rate 0.05). Rung = the loosest rung with log10(level) <= prediction - margin.
- Mask, family A `rf_union`: random forest (16 trees, no bootstrap, 4 of 8 features per split, leaf size from
  {2, 4, 8}) fitted on the needed matrix; each leaf stores the OR of the needed masks of its train views, dilated by
  `cell_ring`; the prediction is the OR over the 16 trees. About 16 tree walks and 16 x 64 word ORs.
- Mask, family B `gbt_cell`: boosted trees (LightGBM, 60 trees, 31 leaves, rate 0.1) on one row per (view, cell):
  the 8 view numbers, 5 cell numbers (cell centre in camera space x / z and y / z, ln depth, radius / depth, distance
  to the scene centre / demo dist) and the cell's prior (share of train views that need it). Keep a cell when the
  score >= `gbt_tau`. Evaluated only for cells that pass the exact frustum test; a few milliseconds per miss.
- Both mask families are fitted, checked and timed. The one used is picked on calib views (2.5).
- Native inference: flat arrays (217's forest layout: roots, feature, threshold rounded down to float32, left,
  right, value), scalar C++ in the tool. Timed alone by the tool's `--infer-out` mode with 20 warm-up calls left out.

### 2.5 Safety margin, calibrated on calib views only (48 per scene, never judged, never trained on)
Proxy without rendering, for a mask on a calib view: `missed` = number of needed cells it skips, `worst` = the
largest `cellmax` among skipped cells.
- Cache mask: candidates `zone_ring` in {0, 1} x `cell_ring` in {0, 1, 2}. Take the candidate with `missed` = 0 on
  every calib view that hits, then the smallest mean share of kept splats. None clean: take the smallest largest
  `worst`, record `calibration_clean: false`.
- `rf_union`: leaf size {2, 4, 8} x `cell_ring` {0, 1, 2}, every calib view forced to miss, same rule.
- `gbt_cell`: `gbt_tau` = half of the largest value in {0.5, 0.3, 0.2, 0.1, 0.05, 0.02} with `missed` = 0 on every
  calib view; none clean: 0.01 and `calibration_clean: false`.
- Mask family used: lower estimated cost = mean kept splat share x the scene's measured pre-blend ms (from the truth
  log) + measured inference ms; a family that is not clean loses to a clean one.
- Level model: per family, `level_margin` = the smallest value in {0, 0.01, .., 0.30} for which no calib view gets a
  rung above its `L*`, plus 0.02. Family used: the higher mean rung on calib views; a tie goes to the forest.
- `cache_extra_rungs` = the smallest e in {0, 1, 2, 3} for which no hitting calib view gets a rung above its `L*`.
- `both_extra_rungs`: render the calib views with arm `both`; e = 0, then 1, then 2 until every calib view is at
  35.5 dB or more; none: keep 2 and record `calibration_clean: false`. The calib PSNR of all three arms is reported.

### 2.6 Where each cost is counted
A frame now has five parts: decide, frustum, projection and emit, sort, blend. `decide` = the frustum planes, the pose
numbers, the key, the binary search, on a miss the tree walks (and for `gbt_cell` the cell numbers), the exact box
test of 4096 cells, the mask AND. It sits inside `total_ns` of every arm (for `base_t03` it is only the frustum
planes, as in 220). The per-cell range loop is inside the frustum part. Offline cost (truth, fitting, cache build)
is reported in minutes per scene and is not in the frame.

Arm `cells`, `both`, `both_model`: kept cells = (cache or model mask) AND (exact box test against the frustum).
The box test is exact and costs microseconds, so the stored mask only has to carry what is hidden behind opaque
pixels. `both` uses the mask measured at 0.03 at every rung (a looser stop can only need fewer cells: safe side).

## 3. Files of `playground/230_splat_cells_view_stop/`

### 3.1 `cpp/CMakeLists.txt`, `cpp/build_tool.bat`
Copy of 219's two files. Target and exe `nosp_x230_splat_cells`, sources `src/nosp_x230_splat_cells.cpp`,
`src/x230_raster.cpp`, `src/x230_ksplat.cpp`, `src/x230_cells.cpp`, `src/x230_policy.cpp`; build folder
`build-variants\x230`. Same flags, includes and libraries.

### 3.2 `cpp/src/x230_ksplat.hpp/.cpp`
Byte copy of 219's `x219_ksplat.*` with the namespace `x230` and the header comment naming the source.

### 3.3 `cpp/src/x230_cells.hpp/.cpp` (namespace `x230`, offline only, may allocate)
```cpp
inline constexpr int kMaxCellDepth = 12;
inline constexpr std::size_t kMaskWords = 64;           // 4096 bits; unused high bits are 0
struct Cells {
    std::uint32_t count = 0; int depth = 0;
    std::vector<std::uint32_t> start;      // count + 1: splat range of cell c is [start[c], start[c+1])
    std::vector<float> box;                // count * 6: min xyz, max xyz of the 3-sigma boxes (nosp::render::SplatAabb)
    std::vector<float> centre, radius;     // count * 3 (box middle), count (half diagonal)
    std::vector<float> region;             // count * 6: the k-d region; regions tile the box of all centres
    std::vector<std::uint32_t> nbrStart, nbr;  // CSR, ascending: cells whose closed regions intersect, self left out
    std::vector<std::uint32_t> origIndex;  // splats: new index -> index in the file
};
[[nodiscard]] bool BuildCells(nosp::render::SplatCloud& cloud, int depth, Cells& out, std::string& err);
[[nodiscard]] bool WriteCellsJson(const Cells& c, const std::string& path);
```
`BuildCells`: fails when depth is outside 1..12 or splats < 4 x 2^depth. Recursive split of an index array:
axis = widest extent of the centres in the range (ties x, y, z); `mid = lo + (hi - lo) / 2`; `std::nth_element`
with the order (coordinate on axis, index); the plane is the coordinate of element `mid`; left region max = plane,
right region min = plane; left first, then right; leaves get ids 0, 1, 2 ... in visit order. Then each leaf's
indices are sorted ascending and `mean, scale, rotation, opacity, rgb, cov3` (6 floats per splat) are permuted;
`bounds` stays. `WriteCellsJson`: one object `{"cells", "depth", "splats", "start", "centre", "radius",
"nbr_start", "nbr"}`, numbers with `%.9g`.

### 3.4 `cpp/src/x230_policy.hpp/.cpp` (namespace `x230`; run-time parts never allocate, `noexcept`)
```cpp
inline constexpr int kViewFeatures = 8, kCellFeatures = 5, kMaskInputs = 14, kMaxLadder = 8;
struct OrbitFrame { double lookAt[3], up[3], e1[3], e2[3]; double demoDist = 0.0; };
struct ViewPose { double azDeg, elDeg, distRatio, offAxisDeg; double fwd[3]; double pos[3], r[3], u[3], f[3]; };
[[nodiscard]] ViewPose MakeViewPose(const OrbitFrame&, const ::Camera3D&) noexcept;
void ViewFeatures(const ViewPose&, float out[kViewFeatures]) noexcept;
void CellFeatures(const ViewPose&, const OrbitFrame&, const Cells&, std::uint32_t cell, float out[kCellFeatures]) noexcept;
enum class ArmKind : std::uint8_t { Fixed, Frustum, Cells, Level, Both, BothModel, OracleBoth };
struct Decision { std::uint64_t keep[kMaskWords]; bool useCells; float stopT; int rung; int hit; std::uint32_t cellsKept; };
struct Oracle { /* sorted view ids, rungs, masks */ [[nodiscard]] bool Load(const std::string&, std::string& err);
                [[nodiscard]] int Find(long long viewId) const noexcept; };
class Policy {
public:
    [[nodiscard]] bool Load(const std::string& path, std::uint32_t cellCount, std::string& err);
    [[nodiscard]] std::uint32_t Key(const ViewPose&) const noexcept;
    [[nodiscard]] int FindKey(std::uint32_t key) const noexcept;            // entry index or -1
    void MaskRf(const float f[kViewFeatures], std::uint64_t* keep) const noexcept;
    void MaskGbt(const ViewPose&, const OrbitFrame&, const Cells&, const float f[kViewFeatures],
                 const std::uint64_t* inFrustum, std::uint64_t* keep) const noexcept;
    [[nodiscard]] float LevelPred(const float f[kViewFeatures]) const noexcept;
    [[nodiscard]] int RungOf(float pred) const noexcept;
    [[nodiscard]] float Level(int rung) const noexcept;
};
void FrustumCells(const nosp::math::Frustum&, const Cells&, std::uint64_t* keep) noexcept;   // fr.Intersects(cell box)
void Decide(ArmKind, float fixedStop, const Policy*, const Oracle*, const Cells*, const OrbitFrame*,
            const nosp::math::Frustum&, const ::Camera3D&, long long viewId, Decision& out) noexcept;
```
Pose: `d = position - lookAt`; `distRatio = |d| / demoDist`; `elDeg = asin(d.up / |d|)`; `azDeg = atan2(d.e2, d.e1)`
in degrees moved into [0, 360); `f = unit(target - position)`, `r = unit(f x cam.up)`, `u = r x f` (as the raster's
`MakeViewBasis`); `fwd = (f.e1, f.e2, f.up)`; `offAxisDeg` = angle between `f` and `-d`.
`f0 = sin az, f1 = cos az, f2 = elDeg / 90, f3 = ln distRatio, f4..f6 = fwd, f7 = offAxisDeg / 45`.
Cell numbers, with `p = centre - pos`, `x = p.r, y = p.u, z = p.f`, `m = max(|z|, radius)`:
`g0 = x / m, g1 = y / m, g2 = ln(max(z, 1e-6 demoDist) / demoDist), g3 = radius / m, g4 = |centre - lookAt| / demoDist`.
Key: `az = min(azBins - 1, floor(azDeg / azStep))`, `el = clamp(floor((elDeg + 90) / elStep), 0, 255)`,
`di = clamp(lround(f3 / distLogStep) + 128, 0, 255)`, `dir = offAxisDeg < offAxis ? 0 : 1 + (fwd0 >= 0) + 2 (fwd1 >= 0)
+ 4 (fwd2 >= 0)`; `key = az | el << 8 | di << 16 | dir << 24`.
`Decide`: `Fixed`: `useCells = false`, `stopT = fixedStop`, `hit = -1`, `rung = -1`. `Frustum`: keep = `FrustumCells`.
`OracleBoth`: row = `oracle->Find(viewId)` (not found: all cells, rung 0); keep = row mask; rung = row rung.
Others: `idx = kind == BothModel ? -1 : FindKey(Key(pose))`; `hit = idx >= 0`; features only on a miss.
Mask arms (`Cells, Both, BothModel`): `inFr = FrustumCells`; mask = entry mask on a hit, else `MaskRf` (mask model 0)
or `MaskGbt` (mask model 1); `keep = mask & inFr`. Level arms (`Level, Both, BothModel`): rung = entry rung on a hit,
else `RungOf(LevelPred(f))`; for `Both, BothModel`: `rung = max(0, rung - bothExtraRungs)`; `stopT = Level(rung)`.
`Cells`: `stopT = fixedStop`. `RungOf(pred)` = the largest r with `log10(ladder[r]) <= pred - levelMargin`, at least 0.
`MaskGbt`: for each cell with its `inFrustum` bit: 14 inputs = 8 view, 5 cell, `prior[cell]`; keep when the sum of
leaves >= `gbtTau`. `MaskRf`: per tree walk to a leaf, OR its mask row. Tree walk: `x[feature] <= threshold` goes left.

Policy file (little endian, written by `cells_core.write_policy`):
```
int32   head[16]  = [2301, 1, cells, 64, ladder_n, cache_n, mask_model (0 rf_union, 1 gbt_cell), rf_trees, rf_nodes,
                     rf_leaves, gbt_trees, gbt_nodes, lvl_mode (0 mean, 1 sum), lvl_trees, lvl_nodes, both_extra_rungs]
float32 par[8]    = [az_step_deg, el_step_deg, dist_log_step, off_axis_deg, level_margin, gbt_tau, 0, 0]
float32 ladder[8]   (ascending, ladder[0] = 0.03, unused = 0)
uint32  key[cache_n] ascending;  int32 cache_rung[cache_n];  uint64 cache_mask[cache_n * 64]
rf:   int32 roots[rf_trees]; int32 feature[rf_nodes]; float32 thr[rf_nodes]; int32 left[]; int32 right[];
      int32 leaf_row[rf_nodes] (-1 on a split); uint64 leaf_mask[rf_leaves * 64]
gbt:  int32 roots[gbt_trees]; int32 feature[gbt_nodes]; float32 thr[]; int32 left[]; int32 right[]; float32 value[];
      float32 prior[cells]
lvl:  int32 roots[lvl_trees]; int32 feature[lvl_nodes]; float32 thr[]; int32 left[]; int32 right[]; float32 value[]
```
A leaf has feature -1; children are global node ids, larger than the parent's. `Load` refuses a wrong magic, a wrong
cell count, a size that does not match, a child id not above its parent, a feature id out of range. Bit c of a mask
is word `c / 64`, bit `c % 64`. Oracle file: `int32 [2302, views, 64, 0]; int64 view_id[views] ascending;
int32 rung[views]; uint64 mask[views * 64]`.

### 3.5 `cpp/src/x230_raster.hpp/.cpp` (copy of 219's `x219_raster.*`, namespace `x230`, extended)
```cpp
struct PartTimes { std::array<std::uint64_t, 6> t{}; };   // decide, frustum, emit, sort, blend between the reads
struct FrameArm { CutSpec cut; ArmKind kind = ArmKind::Fixed; const Policy* policy = nullptr;
                  const Oracle* oracle = nullptr; const Cells* cells = nullptr; const OrbitFrame* frame = nullptr;
                  long long viewId = 0; };
struct FrameInfo { int hit = -1; int rung = -1; std::uint32_t cellsKept = 0; std::uint32_t splatsWalked = 0; };
[[nodiscard]] bool RenderFrame(const SplatCloud&, const SplatView&, const FrameArm&, SplatRenderCounters&,
                               PartTimes*, FrameInfo*);
[[nodiscard]] bool RenderLadder(const SplatCloud&, const SplatView&, std::span<const float> ladder,
                                SplatRenderCounters&);                         // untimed truth pass
[[nodiscard]] std::span<const float> LadderImage(std::size_t rung) const noexcept;   // w * h * 3
[[nodiscard]] std::span<const float> MaxContribution() const noexcept;               // per splat, see below
```
`Init` gets one more argument `std::size_t ladderRungs` and reserves `ladderRungs * maxPixels * 3` floats.
`RenderFrame` order: read 0; counters reset; size checks; frustum planes; `Decide(...)` into a member `Decision`
(stop level = `cut.stopT` passed as `fixedStop`); read 1; clear buffers; frustum loop; read 2; emit (219's code,
`stopT` = the decision's); read 3; sort; read 4; blend; read 5. Frustum loop: when `decision.useCells` is false,
219's loop over `0..n` unchanged; else `for c: if bit c is clear continue; for i in [start[c], start[c+1])` the same
body. `splatsWalked` = splats whose body ran. Nothing else in the arithmetic changes. No allocation in `RenderFrame`.
`RenderLadder`: same frustum, emit and sort (share them through one private member function; the blend differs),
stop level 0.0001. In the pixel loop, after `T *= (1 - alpha)`: for each rung not yet stored for this pixel, loosest
first, if `T < ladder[rung]` store `(cr, cg, cb)` for that rung. `maxContribution_[id]` is updated only while rung 0
(0.03) is not yet stored for the pixel, the blend that crosses it included. At the pixel's end every rung not stored
gets the final colour. `Image()` is the full picture.

### 3.6 `cpp/src/nosp_x230_splat_cells.cpp` (copy of 219's main, `kTool = "nosp_x230_splat_cells"`)
Kept as they are: scene arguments, `--decode-report`, `--look-dir`, `--emit-views` and its guard, `--views`,
`--quality-out`, `--timing-out --repeats --order-seed`, `--dump-views --dump-dir`, `--pilot-out`, `--overhead-out`,
exit codes. Removed: `--tune-out`, `--stations`, `--floor`, the arm specs `lean`, `inf`, `cut:T`.
New flags:
- `--cells-depth D` builds the cells after the load and the decode report and reorders the splats. Needed by every
  new spec and mode below; without it only `none` and `stop:S` arms are allowed. `--cells-out JSON` writes 3.3's file.
- `--policy FILE`, `--oracle FILE`: loaded before the first frame; a spec that needs a missing one is exit 2.
- Arm specs: `none`, `stop:S`, `frustum:S`, `cells:S`, `level`, `both`, `both_model`, `oracle_both`.
  Only `none` has an engine twin (parity column 1 or 0); every other arm writes parity -1.
- `--reorder-check-out TXT`: before the reorder renders `full` for the first 2 views of `--views`, after it again;
  writes `views=2`, `psnr_min=`, `max_abs_diff=`.
- `--ladder a,b,..` with `--truth-out DIR` (and `--truth-cellfeat 0|1`, default 0): per view of `--views` one
  `RenderLadder`. Writes `DIR/truth.csv` with the header
  `view_id,band,key,hit,f0,f1,f2,f3,f4,f5,f6,f7,psnr_0..psnr_{R-1},full_tile_keys,splats_after_frustum,`
  `splats_contributing,cells_needed,splats_in_needed_cells,cells_in_frustum,splats_in_frustum_cells,ok`
  (`key` needs `--policy` only for its steps: without a policy the default steps 15, 10, ln 1.2, 2.5 are used and
  `hit` is -1; PSNR on the shown pictures as in the quality pass, capped at 200), `DIR/cellmax.f32` (float32, rows in
  the CSV's order, `cells` values per row) and with cellfeat 1 `DIR/cellfeat.f32` (float32, views x cells x 5).
- `--infer-out TXT --infer-dump CSV [--infer-calls N]` (default 200) with `--views` and `--policy`: per view 20 calls
  left out, then N timed calls of each part: `key_lookup`, `frustum_cells`, `mask_rf`, `mask_gbt`, `level`. TXT:
  `<part>_ns_median=`, `<part>_ns_max=`, `views=`, `calls=`. CSV: `view_id,key,hit,level_pred,rung_model,
  rf_bits,gbt_bits,frustum_bits` (bit counts of the masks before the AND, `gbt_bits` after it).
- Quality CSV: 219's columns plus `hit,rung,cells_kept,splats_walked`. Timing CSV:
  `view_id,band,repeat,arm,total_ns,decide_ns,frustum_ns,emit_ns,sort_ns,blend_ns,tile_keys,ok,order_pos,hit,rung,
  cells_kept,splats_walked` with `total_ns = t[5] - t[0]`.
The timed loop stays as 219's: seeded shuffled arm order per (view, repeat), rows kept in memory, no allocation.

### 3.7 `scripts/cells_core.py` (pure numpy and standard library; no files except the two writers and readers)
```python
POLICY_MAGIC = 2301; ORACLE_MAGIC = 2302; MASK_WORDS = 64
def key_parts(key) -> tuple            # (az, el, dist, dir)
def zone_set(key, ring, az_bins) -> list          # the key itself, or with ring 1 its 9 zones (azimuth wraps)
def needed(cellmax, eps) -> np.ndarray            # bool (V, C)
def dilate(mask, nbr_start, nbr, rings) -> np.ndarray
def loosest_rung(psnr, level_db, slack_db) -> np.ndarray        # int (V,)
def lstar_log10(psnr, ladder, level_db, slack_db) -> np.ndarray # float (V,)
def rung_of(pred, ladder, margin) -> np.ndarray
def build_cache(keys, need, rungs, *, zone_ring, cell_ring, nbr_start, nbr, az_bins, min_views, extra_rungs) -> dict
def mask_misses(keep, cellmax, eps) -> tuple      # (missed (V,), worst (V,))
def kept_share(keep, cell_splats) -> np.ndarray
def pick_mask_setting(candidates) -> dict         # rule of 2.5: clean first, then fewest kept
def pick_level_margin(pred, true_rung, ladder, grid, extra) -> float
def pick_cache_extra_rungs(cache_rung, true_rung, choices) -> int
def pick_tau(scores, need, in_frustum, grid) -> tuple            # (tau, clean)
def pick_mask_family(rf, gbt) -> str              # rule of 2.5: estimated cost, clean beats not clean
def pack_mask(mask) -> np.ndarray; def unpack_mask(words, cells) -> np.ndarray
def write_policy(path, policy: dict) -> str; def read_policy(path) -> dict     # 3.4's layout; returns sha256
def write_oracle(path, view_ids, rungs, masks) -> None; def read_oracle(path) -> dict
def reference_decide(policy, key, f, score_gbt, in_frustum, kind) -> dict       # numpy twin of Decide for parity
def arm_gate_rows(...)                            # wraps 220's stop_core.gate_row for the three judged arms
```
220's `stop_core` and 219's `scene_core` are imported by path, read only, for the gate row, the bootstrap, the view
separation, the ratio table and the timing checks.

### 3.8 `scripts/tree_flat.py` and `scripts/fit_trees.py` (imitate 217's `picker_models.py` and `fit_trees.py`)
`tree_flat.py` (numpy only; libraries imported inside functions): `require_library(name)`, `floor_float32`,
`flatten_trees(trees, mode, n_features)`, `forest_predict(header, arrays, x)`, `forest_apply(arrays, x)` (leaf node id
per tree), `sklearn_nodes(model)`, `lightgbm_nodes(booster)`, `check_flat_parity(flat, ref, what, tol=1e-4)`,
`leaf_union_masks(leaf_ids, need)` (per leaf the OR of its train rows). Magic 2303.
`fit_trees.py --versions OUT.json` and `--job JOB.json`, run by the flow with `tools/tabular/.venv/Scripts/python.exe
-B`. JOB: `truth_dir_train`, `truth_dir_calib`, `ladder`, `level_db`, `slack_db`, `eps`, `seed`, `sizes`,
`require_versions`, `out_dir`, `result`. It writes `level_rf.npz`, `level_gbt.npz`, `mask_rf_leaf{2,4,8}.npz` (with
`leaf_row` and the undilated leaf masks), `mask_gbt.npz` (with `prior`), each with the library's own prediction on
the calib rows, and `result.json` (rows, seconds per fit, worst parity). A wrong or missing library ends with exit
4 and a clear line; nothing is skipped. `gbt_cell` rows: every needed row, plus seeded not-needed rows up to 1.5
million in all.

### 3.9 `scripts/run_flow.py`, `configs/splat_cells.json`, `run_all.bat`
Imitate 220's three files (same helpers: `with_timeout`, `_stage`, `_run_tool`, `_power`, `_scene_args`, sheets).
Config keys: `tool` (`build-variants/x230/bin/nosp_x230_splat_cells.exe`), `tool_sha256` (filled by the main session
after the build), `tabular_python`, `tabular_versions`, `scenes`, `quick_scene`, `decode_confirmed` (copied from
220), `reference_views` (219's and 220's written lists), `res` 512, `cells_depth` 12, `ladder`, `contrib_eps` 0,
`key` (`az_step_deg` 15, `el_step_deg` 10, `dist_log_step` 0.18232156, `off_axis_deg` 2.5, `min_views` 3), `views`
(bands, guard as 220; `train` 384 seed 23001 id base 10000; `calib` 48 seed 23002 id base 20000; `timed` 32 seed
23003 id base 5000; `quality_only` 64 seed 23004 id base 6000; `min_angle_deg` 2), `arms`, `baseline_arm`,
`twin_arm`, `judged_arms` (`cells`, `level`, `both`), `deciding_arm` `both`, `quality` (`level_db` 35, `truth_slack_db`
0.25, `calib_level_db` 35.5, `db_levels`, `bad_level`), `calibration` (the grids of 2.5), `sizes` (2.4),
`fit_seed` 23007, `timing` (`repeats` 4, `warm_repeats` 1, `order_seed` 23005, bootstrap 2000 resamples seed 23006),
`twin_tolerance` 0.015, `quick`, `gate_text` (section 1, verbatim), `gate_quantifier_phrase`, `stages`.

Stages and estimates (limit = twice the estimate; full run about 2.8 hours, not part of this build):

| stage | what | estimate |
|---|---|---:|
| `source` | pins, decode hashes, arm rules, tabular versions, power plan recorded | 1 min |
| `views` | per scene: judged lists first (avoid 219 and 220), then calib (avoid judged), then train (avoid judged and calib); separation check; sheet | 16 min |
| `truth_<scene>` x4 | cells file, reorder check, ladder pass on train (with cell numbers) and calib | 7, 7, 13, 9 min |
| `policy_<scene>` x4 | fit trees, parity, cache, calibration, policy file and its sha256, inference timing, calib renders, calib sheet | 5 min each |
| `quality_<scene>` x4 | judged truth, oracle file, every judged view and arm untimed, screenshots, review sheet | 9, 10, 18, 12 min |
| `time_<scene>` x4 | timed frames, Turbo before and after | 10, 10, 20, 14 min |
| `summary` | deciding numbers, three verdicts, validity, time by part with shares and which part gained or lost, hit rate, results split by hit and miss, inference ns, offline minutes, lost parts, `reported_arms.json` | 1 min |

Summary report order: deciding number of `both` per scene first; then `cells` and `level`; then the table of all
arms; time by part (ms and share, decide included) and the part that gained or lost; hit rate and rung histogram;
inference per part in microseconds (CPU; no GPU inference exists because the renderer is on the CPU); calibration
picks and `calibration_clean`; lost parts (reported only); pictures.
Quick mode: `bonsai_trimmed`, 256 x 256, depth 8 (256 cells), train 24, calib 6, timed 3, quality_only 3, repeats 2,
tree sizes cut to 20 trees. It ends INCOMPLETE (exit 3) by design.

### 3.10 `README.md`, `tests/`
README as 220's (idea card markers left for the docs tool, the idea, the gate, arms, views, stages, how to run, not
covered). Tests in section 5.

## 4. Worker briefs (8, disjoint files, in dependency order; the headers in section 3 are the contract)

1. **Cells and reader (C++).** Read: 219's `x219_ksplat.*`, `include/nosp/render/SplatCloud.hpp`, section 3.2, 3.3.
   Write: `cpp/src/x230_ksplat.hpp/.cpp`, `cpp/src/x230_cells.hpp/.cpp`. Must meet: the declarations of 3.3 exactly.
2. **Policy (C++).** Read: section 2.3, 2.4, 3.4, 217's `cpp/src/x217_picker.*` (flat forest reader and scorer).
   Write: `cpp/src/x230_policy.hpp/.cpp`. Includes `x230_cells.hpp` (use 3.3's declarations if brief 1 is not in yet).
3. **Raster (C++).** Read: 219's `x219_raster.*`, section 2.2, 3.5. Write: `cpp/src/x230_raster.hpp/.cpp`. Calls
   `x230::Decide` and reads `Cells::start` only. The blend arithmetic must stay 219's, expression for expression.
4. **Tool main and build (C++).** Read: 219's `nosp_x219_splat_scenes.cpp`, `cpp/CMakeLists.txt`,
   `cpp/build_tool.bat`, section 3.1, 3.6. Write: `cpp/src/nosp_x230_splat_cells.cpp`, `cpp/CMakeLists.txt`,
   `cpp/build_tool.bat`. Uses the headers of briefs 1 to 3.
5. **Core maths (Python).** Read: section 2, 3.4 (file layouts), 3.7, 220's `stop_core.py`, 219's `scene_core.py`.
   Write: `scripts/cells_core.py`, `tests/test_cells_core.py`.
6. **Trees (Python).** Read: 217's `picker_models.py`, `fit_trees.py`, section 2.4, 3.8. Write:
   `scripts/tree_flat.py`, `scripts/fit_trees.py`, `tests/test_tree_flat.py`.
7. **Flow and config (Python).** Read: 220's `run_flow.py`, `opacity_stop.json`, `run_all.bat`,
   `playground/_shared/pipeline.py`, 229's use of `reported_arms`, section 1, 3.6 (formats), 3.7, 3.8, 3.9. Write:
   `scripts/run_flow.py`, `configs/splat_cells.json`, `run_all.bat`, `tests/test_config.py`.
8. **README and source checks.** Read: 220's `README.md`, 229's `tests/test_tool_source.py` and `test_static.py`,
   section 1, 3. Write: `README.md`, `tests/test_tool_source.py`, `tests/test_static.py`.

The main session builds the tool, runs the tests and the quick run, fills `tool_sha256`, and records. Workers only
edit their own files.

## 5. Small tests (deterministic, no GPU, seconds) and the quick run

| test | proves |
|---|---|
| `test_cells_core.py`: `loosest_rung`, `lstar_log10`, `rung_of` on hand-made PSNR rows | the truth and the rung rule, a non-monotone row included |
| same: `zone_set` wraps the azimuth; `build_cache` on 6 toy views | the key set, the OR, the dilation, the min-views rule |
| same: `mask_misses`, `pick_mask_setting`, `pick_level_margin`, `pick_tau`, `pick_mask_family` | each calibration rule, the "none clean" branch included |
| same: `write_policy` then `read_policy`, `write_oracle` then `read_oracle`, `pack_mask` round trip | the file layouts byte for byte |
| same: `reference_decide` on a toy policy for every arm kind, hit and miss | the decision table of 3.4 |
| `test_tree_flat.py`: hand-made trees through `flatten_trees`, `forest_predict`, `forest_apply`, `leaf_union_masks` | the flat format and the union rule, without any library |
| `test_config.py`: arms and roles, gate text holds the owner's sentences, seeds and id bases new against 219 and 220, limits twice the estimates, ladder starts at 0.03 and holds 0.05 and 0.10, pins equal 220's | the declaration is the one in this plan |
| `test_tool_source.py`: the C++ text has every flag, spec and CSV header of 3.6, six clock reads, no `new`, `push_back` or `resize` inside `RenderFrame` and `Decide` | the tool matches the formats the flow reads |
| `test_static.py`: no path of 219, 220 or `_shared` is written; the word rules of the repo | isolation |

The quick run proves the wiring only: cells built and written, reorder check, ladder pass, both tree families fitted
and checked against the flat files and the C++ scorer, policy and oracle files read by the tool, every arm rendered
and timed, screenshots and sheets written, summary and `reported_arms.json` written, exit 3. One more check rides
on it: the ladder picture at each rung equals the tool's own `stop:<level>` render exactly (the flow renders the 7
levels as extra arms on the 3 quick judged views and compares the PSNR columns: 200 dB capped means equal).

## 6. Risks, and the cheapest early check

**What the record already says (220's full run, time by part at stop 0.03).** The blend is 82.9 to 88.0 % of the
frame and no cell skip touches it (a hidden splat is never reached by the blend). Everything before the blend is
12.0 % of the frame on bonsai, 13.4 % on truck, 16.5 % on garden, 17.2 % on stump (60, 65, 158, 115 ms). That is the
most arm `cells` could ever save, with every splat skipped. Within it, the frustum test is 3.7, 4.7, 6.4, 8.1 %, and
61, 81, 76, 85 % of the splats are outside the frustum on the judged views: that part needs only the exact box
test, no cache. What the cache alone can add is a share of projection and sort (8.2, 8.7, 10.1, 9.0 %). My honest
expectation for `cells`: 3 to 8 % faster, most of it from the box test.
For `level`, from 220's arms: 0.05 is 4.5 to 5.7 % faster than 0.03 and 0.10 is 12 to 14 % faster, but 0.05 holds
35 dB on 93, 26, 93 and 96 of 96 views (bonsai, truck, garden, stump) and truck's worst view at 0.03 is 37.0 dB.
Truck is the scene that decides: I expect 1 to 3 % there, 4 to 9 % on the others.

**Cheapest early check (before any full timing).** Run `truth_bonsai` and `truth_truck` on the calib views only
(48 views, about 1 minute each) and read `truth.csv`: `splats_in_needed_cells / splats` and the histogram of `L*`.
Ceiling of `cells` = pre-blend share x (1 - needed share). If the needed share inside the frustum is above 90 %, the
cache adds under 1 % and I say so to the owner before the long stages. If the median truck `L*` is rung 0, arm
`level` cannot pass on truck and I say so as well. The quick run prints the same two numbers (trimmed scene,
indicative only).

**Risks.**
1. One bad view fails an arm. The 35 dB bar on every one of 384 judged views with a predicted answer is the rule
   that made idea 185 lose (its margin became as wide as its worst view). Margins here are per scene and calibrated
   on 48 views only; a judged view worse than every calib view breaks the bar.
2. A level arm that answers rung 0 on more than half the views of a scene has a median ratio of 1, which is not
   below 1: a fail by the gate's wording even with no quality loss.
3. Zones with one train view make thin masks. The 9-zone union and the cell dilation answer this, at the price of
   keeping more cells. With 384 train views over about 180 zones the mean is 2 per zone.
4. `gbt_cell` costs milliseconds per miss; on a 490 ms frame 5 ms is 1 %, a large bite of a 3 to 8 % gain.
   It is counted, and `rf_union` is the cheap alternative.
5. The reorder changes exact depth ties; the baseline runs on the same order, and line 3 checks the picture.
6. The full run is estimated at 2.8 hours, close to the 3 hour limit. Dropping `both_model` and `oracle_both` from
   the timed arms brings it to about 2.4 hours.
7. On record against the idea: 220's own text says the parts before the blend do not shrink; learned per-view
   cut-offs (185 fail; 193 and 202 measured curves only) never beat a constant; 219's depth cut failed on these four
   scenes; 220 chose one level for all scenes on purpose. What is different here: a stored answer per camera zone
   with trees as fall-back, an exact box test, and a ladder fine enough for truck.

## 7. Points for the owner (multiple choice at the next check-in; my default is taken if there is no answer)

1. Arm `cells` uses the cache mask AND the exact box test (default), or the cache mask alone as literally asked.
2. The ladder has the in-between rungs 0.035, 0.04, 0.065, 0.08 (default), or only 0.03, 0.05, 0.08, 0.12.
3. The three reported extra arms stay (default, 2.8 hours), or the two costly ones are dropped (2.4 hours).

**Owner's answers, 2026-11-29 (decision 393):** point 1: the default (cache mask AND the exact box test, with the plain view test as its own reported arm so the result shows what the cache and the model add); point 2: the default (in-between rungs allowed); point 3: the default (all reported extra arms stay).
