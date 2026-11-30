# Plan: ideas 233, 234, 235 (three new splat knobs, ceiling runs)

Owner's go-ahead: 2026-11-30 ("yes to all"). Decision 407. Direction of decision 405: collect data, run, read, compare;
find from data when a knob wins and when it loses.

## 1. What is built

Three knobs on top of winner 232's rule (exact cell frustum culling + a stop level per view), on the same one-thread CPU
reference renderer, 512 x 512, the four real scenes, winner 232's own judged views (96 a scene) and timed views (32).

| Idea | Folder | Knob |
|---|---|---|
| 233 | `playground/233_splat_cell_prefix_lod/` | per view: keep only the first share of every cell's splats (splats inside a cell sorted by contribution, largest first) |
| 234 | `playground/234_splat_tile_region_stop/` | per view and per screen region: its own pixel stop level |
| 235 | `playground/235_splat_tile_cap/` | per view and per screen region: walk only the front share of each tile's sorted list |

This run is a CEILING run. Each view gets the best setting of the knob that keeps the frame at 30 dB or more, found from
a truth pass on that same view (an oracle, no cache, no model). If the ceiling is not faster than the ceiling of winner
232's own knob (the best uniform stop level per view, arm `oracle_uniform`), no cache or model can make the knob win, and
no cache or model is built. If it is faster by more than 1.5 % on at least 3 of 4 scenes, the cache and model are the next
step (a new owner decision). The run is never graduated: an oracle is not a method.

One tool serves the three ideas: `nosp_x233_splat_knobs` in idea 233's folder (a copy of idea 230's tool, namespace
x233, built into `build-variants/x233`). Ideas 234 and 235 call it, as winner 232 calls idea 230's tool. One flow module
serves the three: `playground/233_splat_cell_prefix_lod/scripts/knob_flow.py`; each folder has its own config, its own
thin `run_flow.py`, `run_all.bat`, README and tests.

## 2. Definitions (C++ and Python must agree)

- Tile: 16 x 16 pixels (`nosp::render::kSplatTileSize`). `tilesX = ceil(w / 16)`, `tilesY = ceil(h / 16)`.
- Region grid: `regionTiles` tiles per region side (default 8). `regionsX = ceil(tilesX / regionTiles)`,
  `regionsY = ceil(tilesY / regionTiles)`, region of tile (tx, ty) = `(ty / regionTiles) * regionsX + tx / regionTiles`.
  At most 64 regions. 512 x 512 with 8 gives 4 x 4 = 16 regions.
- T ladder: the stop levels of `--ladder`, ascending, 1 to 8 values (rung 0 = tightest).
- Cap ladder: shares of a tile's sorted list, ascending, each in (0, 1), at most 7 values, and then 1.0 is appended by
  the tool (the last cap rung means no cap). A tile whose list holds `len` keys walks only the first
  `capLen = min(len, max(1, ceil(len * share)))` keys (`len` itself when share >= 1).
- Prefix ladder: shares of a cell's splats, ascending, each in (0, 1), at most 7 values, then 1.0 appended (the last
  prefix rung means every splat). A cell of `len` splats keeps its first `min(len, max(1, ceil(len * share)))` splats
  (all of them when share >= 1; 0 when len is 0). Needs `--cell-order contribution`.
- Contribution order inside a cell (`--cell-order contribution`): descending `opacity * a * b`, where a and b are the two
  largest of the three scale sigmas; ties by ascending original index. Default `--cell-order file` leaves the order of
  idea 230's BuildCells.
- Shown picture: as the tool's `Shown()`: the render itself, or its display encoding when the scene colour is linear.
- SE of a picture: sum over all `w * h * 3` shown values of the squared difference to the shown full picture.
  `PSNR = 10 * log10(3 * w * h / SE)` (the tool's `nosp::render::Psnr`). SE adds up over regions.
- Iterations of a pixel: how many keys of its tile list the blend loop walked (skipped keys count too).

## 3. C++ (namespace x233, folder `playground/233_splat_cell_prefix_lod/cpp/src/`)

### 3.1 `x233_knobs.hpp` / `x233_knobs.cpp` (new)

```cpp
namespace x233 {
inline constexpr int kMaxRegions = 64;
inline constexpr int kMaxCapRungs = 8;     // cap ladder values plus the appended 1.0
inline constexpr int kMaxPrefixRungs = 8;  // prefix ladder values plus the appended 1.0

struct RegionGrid {
    int regionTiles = 8, tilesX = 0, tilesY = 0, regionsX = 0, regionsY = 0;
    [[nodiscard]] int Count() const noexcept { return regionsX * regionsY; }
    [[nodiscard]] int RegionOfTile(int tx, int ty) const noexcept { return (ty / regionTiles) * regionsX + tx / regionTiles; }
};
/// Grid for a picture of width x height pixels. regionTiles below 1 is treated as 1.
[[nodiscard]] RegionGrid MakeRegionGrid(int width, int height, int regionTiles) noexcept;

/// Keys a tile list of len keys walks under a cap share (section 2).
[[nodiscard]] std::uint32_t CapLength(std::uint32_t len, float share) noexcept;
/// Splats a cell of len splats keeps under a prefix share (section 2).
[[nodiscard]] std::uint32_t PrefixLength(std::uint32_t len, float share) noexcept;

/// The knobs of one view.
struct KnobRow {
    float prefixFrac = 1.0f;
    float stopT[kMaxRegions] = {};
    float capFrac[kMaxRegions] = {};
};

/// Knob file (magic 2332): one row per view id, ascending. Load is the only code that allocates.
class KnobTable {
public:
    [[nodiscard]] bool Load(const std::string& path, std::string& err);
    [[nodiscard]] const KnobRow* Find(long long viewId) const noexcept;   // binary search; nullptr when missing
    [[nodiscard]] int Regions() const noexcept;
    [[nodiscard]] int RegionTiles() const noexcept;
    [[nodiscard]] std::size_t Size() const noexcept;
    [[nodiscard]] bool AnyPrefix() const noexcept;                        // true when some row has prefixFrac < 1
private:
    std::vector<std::int64_t> viewId_;
    std::vector<KnobRow> rows_;
    int regions_ = 0, regionTiles_ = 0;
    bool anyPrefix_ = false;
};
}
```

Knob file, little-endian, no padding: `uint32 magic = 2332`, `uint32 version = 1`, `uint32 regionTiles`,
`uint32 regions`, `uint32 viewCount`, `uint32 reserved = 0`; then `viewCount` records of
`int64 viewId`, `float32 prefixFrac`, `float32 stopT[regions]`, `float32 capFrac[regions]`.
Load fails (false, err set) on: wrong magic or version, regions outside 1..64, regionTiles outside 1..64, a file size
that does not match, view ids not strictly ascending, prefixFrac outside (0, 1], a stopT outside (0, 1), a capFrac
outside (0, 1], or any non-finite value.

### 3.2 `x233_policy.hpp` / `.cpp`

Add `Knobs` at the END of `enum class ArmKind`. `Decide` for `Knobs` does exactly what it does for `Frustum`
(exact frustum cell mask, `useCells = true`, `stopT = fixedStop`, `rung = -1`, `hit = -1`).

### 3.3 `x233_raster.hpp` / `.cpp`

- `FrameArm` gets `const KnobTable* knobs = nullptr;` (used by `ArmKind::Knobs` only).
- `PrepareAndSort` gets one more parameter `float prefixFrac` (after `keep`). With cells and `prefixFrac < 1.0f` the
  loop of a kept cell ends at `start[c] + PrefixLength(start[c+1] - start[c], prefixFrac)`. With `prefixFrac >= 1.0f`
  the code path is the old one.
- `RenderFrame`, arm `Knobs`: after `Decide` and BEFORE `Stamp(times, 1)` look the row up
  (`arm.knobs->Find(arm.viewId)`); a missing table, a missing row, or a table whose `Regions()` differs from
  `MakeRegionGrid(w, h, table.RegionTiles()).Count()` returns false. The lookup is inside the timed decide part.
  Blend: per tile, `stop = row->stopT[region]`, and when `row->capFrac[region] < 1.0f` the tile's `end` becomes
  `begin + CapLength(end - begin, capFrac)`. For every other arm the per-tile stop is `decision_.stopT` and the range is
  untouched. The inner per-pixel loop must stay the same code for every arm (one loop, reading a per-tile `stop` and a
  per-tile `end`); no allocation, no new branch inside the per-key loop.
- New untimed truth pass:

```cpp
struct KnobTruthSpec {
    std::span<const float> ladder;      // T ladder, ascending, 1..8
    std::span<const float> capLadder;   // ascending, last value 1.0, 1..kMaxCapRungs
    float prefixFrac = 1.0f;
    int regionTiles = 8;
    bool colourLinear = false;          // true: display-encode a colour before it is compared (the tool's Shown())
};
/// Truth of one view at one prefix share. refShown is the SHOWN full picture (w*h*3). se and iters have
/// regions * ladder.size() * capLadder.size() doubles, index ((region * T) + t) * C + c, and are zeroed here.
/// Cells are the exact frustum cells (FrustumCells), splats per cell cut by prefixFrac.
[[nodiscard]] bool RenderKnobTruth(const nosp::render::SplatCloud& cloud, const nosp::render::SplatView& view,
                                   const Cells& cells, const KnobTruthSpec& spec, std::span<const float> refShown,
                                   std::span<double> se, std::span<double> iters,
                                   nosp::render::SplatRenderCounters& out, std::uint32_t& walked);
```

  Per pixel (tile list `[begin, end)`, `len = end - begin`, `capLen[c] = CapLength(len, capLadder[c])`): blend at the
  engine's stop level (`kSplatSaturationT`) exactly as `RenderLadder` does. Keep, in small stack arrays:
  for each T rung t the colour and the iteration count `itT[t] = k - begin + 1` at the moment T first falls under
  `ladder[t]`; for each cap rung c the colour at the moment `k - begin == capLen[c]` (before key k is processed). When
  the loop ends after `nEnd` iterations (`nEnd = k - begin + 1` on the engine-stop break, else `len`), every T rung not
  yet stored gets the final colour and `itT = nEnd`, and every cap rung not yet stored gets the final colour.
  Then for every pair (t, c): if `itT[t] <= capLen[c]` the pair's colour is the T snapshot and its iterations are
  `itT[t]`; otherwise the colour is the cap snapshot and the iterations are `capLen[c]`. Add the pair's squared error
  (three channels, shown values, against refShown) to `se`, and its iterations to `iters`, at the pixel's region.
  A tile with an empty list adds, for every pair, the squared error of a black pixel and 0 iterations.
  Encode a snapshot once, not once per pair. `DisplayEncode` is the tool's sRGB curve (clamp to [0,1], then
  `c <= 0.0031308 ? 12.92 c : 1.055 c^(1/2.4) - 0.055`); put a copy in `x233_knobs.hpp` as an inline function.

### 3.4 `x233_cells.hpp` / `.cpp`

New function, offline only:

```cpp
/// Sort the splats inside every cell by contribution, largest first (section 2). Permutes every array of the cloud
/// and cells.origIndex the same way; cell ranges, boxes and regions do not change. False (err set) when the cloud has
/// no scale array of the right size.
[[nodiscard]] bool SortCellsByContribution(nosp::render::SplatCloud& cloud, Cells& cells, std::string& err);
```

### 3.5 `nosp_x233_splat_knobs.cpp` (the tool)

New options:

- `--region-tiles N` (1..64, default 8).
- `--cap-ladder a,b,...` and `--prefix-ladder a,b,...` (section 2; the tool appends 1.0).
- `--cell-order file|contribution` (default file). Needs `--cells-depth`.
- `--knobs FILE`, up to 4 times; arm spec `knobs:<i>` (i from 0) is `ArmKind::Knobs` with table i. Needs
  `--cells-depth`. A table with a prefix share below 1 needs `--cell-order contribution`. A table whose RegionTiles
  differs from `--region-tiles`, or whose Regions differs from the grid of `--res`, is an error at start. Every view of
  `--views` must have a row in every table an arm uses (checked before any frame, error otherwise).
- `--knob-truth-out FILE`: needs `--views`, `--ladder`, `--cells-depth`; `--cap-ladder` and `--prefix-ladder` are
  optional (without them the ladder is the single appended 1.0). A prefix ladder with more than the appended 1.0 needs
  `--cell-order contribution`. For every view: render the full picture (engine stop, every splat, no cells), show it,
  then call `RenderKnobTruth` once per prefix rung. Writes the truth file.

Truth file, little-endian, no padding: `uint32 magic = 2331`, `uint32 version = 1`, `uint32 width`, `uint32 height`,
`uint32 regionTiles`, `uint32 regions`, `uint32 tRungs`, `uint32 capRungs`, `uint32 prefixRungs`,
`uint32 recordCount` (= views * prefixRungs); `float64 ladder[tRungs]`, `float64 capLadder[capRungs]`,
`float64 prefixLadder[prefixRungs]` (both with the appended 1.0); then the records, views in the order of `--views`,
prefix rungs ascending inside a view: `int64 viewId`, `int32 prefixRung`, `uint32 walked`, `uint32 survivors`
(`splatsAfterFrustum`), `uint64 keys` (`tileKeys`), `float64 se[regions * tRungs * capRungs]`,
`float64 iters[regions * tRungs * capRungs]`.

Everything else (arms `none`, `stop:`, `frustum:`, `level`, `both`, `both_model`, `oracle_both`, quality and timing CSV
columns, view emit, dumps) stays as in idea 230's tool. In the CSVs a knobs arm has hit -1 and rung -1.

## 4. Python (`playground/233_splat_cell_prefix_lod/scripts/`)

### 4.1 `knob_core.py` (pure, numpy only, no file writes except `write_knobs`)

```python
read_truth(path) -> dict   # width, height, region_tiles, regions, ladder, cap_ladder, prefix_ladder (lists of float),
                           # view_ids (V,), walked (V,P), survivors (V,P), keys (V,P), se (V,P,R,T,C), iters (V,P,R,T,C)
psnr_of_se(se_total, width, height) -> float        # 10 log10(3 w h / se); 100.0 when se is 0
budget_se(level_db, width, height) -> float         # the SE at which the PSNR is exactly level_db
greedy(se, cost, budget, start) -> np.ndarray       # se, cost: (R, K); start: (R,) option per region (must fit the budget)
pick_uniform(se_rt, iters_rt, budget) -> int        # loosest rung t whose summed SE fits; -1 when none
pick_region_stop(se_rt, iters_rt, budget) -> dict   # {"rungs": (R,), "cost", "se", "uniform_rung", "uniform_cost"}
pick_region_cap(se_rtc, iters_rtc, budget) -> dict  # {"rung": t, "caps": (R,), "cost", "se"}; one T rung per view
pick_region_stop_cap(se_rtc, iters_rtc, budget) -> dict   # {"rungs": (R,), "caps": (R,), "cost", "se"}
pick_prefix(se_prtc, iters_prtc, keys_p, walked_p, budget, w_key, w_walk) -> dict   # {"prefix": p, "rung": t, "cost", "se"}
write_knobs(path, region_tiles, regions, rows)      # rows: list of (view_id, prefix_frac, stop (R,), cap (R,)); sorted by id
read_knobs(path) -> dict
```

`greedy`: from `start`, repeat: among all (region, option) moves to an option with a lower cost than the region's
current one and whose SE rise fits what is left of the budget, take the move with the largest cost drop per unit of SE
rise (a move whose SE rise is 0 or less is taken first, largest cost drop first); stop when no move fits. Deterministic:
ties go to the lower region, then the lower option.

Every pick is never worse than the uniform pick: start the greedy from the uniform choice (and for `pick_region_cap`
try every T rung that fits as a uniform start with no cap, keep the cheapest result). When not even rung 0 fits the
budget, every pick returns rung 0 everywhere, no cap, prefix 1.0, and `"fits": False`.

`pick_prefix` cost of (p, t): `sum over regions of iters[p, r, t, no cap] + w_key * keys[p] + w_walk * walked[p]`.

### 4.2 `knob_flow.py` and the three `run_flow.py`

Template: `playground/237_frustum_level_fresh_views/scripts/run_flow.py` (pins of winner 232's files, its views, its
policy, the replay check, quality stages, screenshots) plus the timing stage and ratio statistics of
`winning_ideas/232_splat_frustum_cells_view_stop/scripts/run_flow.py` (`body_time_slot`, `_scene_numbers`).

Stages (per scene where marked): `source`; `truth_<scene>`; `oracle_<scene>`; `quality_<scene>`; `time_<scene>`;
`summary`.

- `source`: pins (tool, winner 232's policy, judged.csv, timed.csv, quality.csv per scene), power plan, config checks.
- `truth`: `--knob-truth-out` on winner 232's judged views (timed + quality_only, 96 a scene).
- `oracle`: reads the truth file, writes the knob files. Budget = `budget_se(level_db + oracle_slack_db)`.
  Table 0 `oracle_uniform` (the loosest uniform rung per view, no cap, prefix 1). Table 1 the idea's knob.
  Idea 235 also writes table 2 `region_stop_cap`. Idea 233's weights `w_key`, `w_walk` come from winner 232's recorded
  timing CSV of the scene (arm const_best): ns per key of emit + sort, ns per walked splat of the frustum part, each
  divided by ns per iteration of the blend (blend_ns over the truth iterations of the same views at the constant's rung).
- `quality`: every arm on the 96 judged views; checks: the replay of `frustum_level` and `const_best` equals winner
  232's recorded PSNR per view (0.01 dB); every view of every knobs arm is at `level_db` or more; twins equal.
  Screenshots and a review sheet of the worst views of the idea's arm (full, arm, difference).
- `time`: the 32 timed views, 4 repeats (1 warm), shuffled arm order, as winner 232.
- `summary`: per scene, median per-view time ratio and 95 % range of every arm against `const_best`, against
  `frustum_level` and against `oracle_uniform`; time by part; the knob settings used (histograms); worst and median dB;
  the worst region PSNR of the idea's arm (from the truth file); predicted against measured saving.

Arms: `full` (none), `const_best` and `const_twin` (stop: winner 232's constant of the scene), `frustum_level` (both,
winner 232's policy), `oracle_uniform` (knobs:0), the idea's arm (knobs:1): `cell_prefix` (233), `region_stop` (234),
`region_cap` (235), and for 235 `region_stop_cap` (knobs:2).

Gate (decision 407, my reading of decision 405): speed is reported only. PASS when the validity lines hold on all four
scenes: pins, replay equal, twins within 1.5 %, every knobs-arm view at 30 dB or more. Stated beside it, fixed before
the run: the knob HAS HEADROOM when the idea's arm is faster than `oracle_uniform` by more than 1.5 % (median per-view
ratio at or below 0.985) on at least 3 of 4 scenes. Never graduated.

## 5. Not done

No cache, no model (only after a ceiling with headroom). No GPU or multi-thread renderer. Idea 233's prefix share is one
value per view for every cell, not a value per cell. Idea 235's cap is a share of each tile's list, not an absolute count.
