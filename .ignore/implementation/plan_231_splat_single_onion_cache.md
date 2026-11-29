# Plan: idea 231, splats behind one multi-dimensional onion cache (variant of idea 230)

Owner's proposal and picks, 2026-11-29 (decisions 394, 395 and 396). Folder: `playground/231_splat_single_onion_cache`.
Todo and queue id: `idea-231-splat-inferred-combination`. Its entry is corrected by the main session to say what
this plan does: 231 copies 230's tool into its own folder; nothing in 230 is edited (2.A).
This build is: files, small tests, one quick wiring run. No full run.
Never edited: ideas 219, 220, 230 and `playground/_shared`. They are read by path or copied under new names.

## 1. Declaration (fixed before any run)

**Question.** On the four real captured scenes, is winner 220's frame faster when ONE cache lookup per frame gives both
the on/off mask over 4096 splat cells and the pixel stop level, with layers (own zone, ring of zones, whole scene),
two tree models as fall-back on a miss, a write-back of the model's answer, and NO exact box test of the cells against
the view frustum behind the mask?

**Renderer.** Every arm renders on the one-thread CPU reference renderer of idea 219 (a timed copy of it), at
512 by 512. Nothing is timed on a GPU renderer.

**Parent.** Idea 230 (built, not run), itself a variant of winner 220. **What 231 adds over 230:**
1. one cache and one lookup for both answers (230 has one sorted key list, and runs a box test of 4096 cells each frame);
2. no exact cell test: the stored or predicted mask alone decides which cells are walked;
3. three layers, so a zone with no stored answer of its own still gets a stored one;
4. a write-back, so a model answer is paid once per zone (two readings: cold and warm);
5. a key with a "where the camera looks" part in two angles (230 has one octant number);
6. one small network arm (shared body, two outputs), trained on the GPU, run on the CPU in native code.
What it does NOT add: time. 230's own quick run puts its whole decision at 0.01 % of the frame (section 6).

**Baselines (two, decision 396).** `base_t03`: winner 220's arm (stop 0.03, no cells). `const_t05`: a constant stop
0.05, no cells, no cache, no model. Both in the same run, on the same views, in the same tool. The judged arm must
beat both.

**Stated quality loss (decision 396, point 6).** Cells with a small contribution may be hidden too. A cell counts as
needed for a view when its largest contribution there is above `contrib_eps`; `contrib_eps` is chosen per scene on
the calib views only, from a small grid (2.B). This lowers the picture quality on purpose, down to the 30 dB floor
at most; the loss is measured and reported (cells hidden that had a contribution, worst and median dB beside both
baselines).

**Arms.**

| arm | tool spec | role |
|---|---|---|
| `full` | `none` | the reference picture (stop 0.0001); time reported |
| `base_t03` | `stop:0.03` | BASELINE: winner 220's arm |
| `base_twin` | `stop:0.03` | control: the baseline again; time within 1.5 %, picture equal |
| `const_t05` | `stop:0.05` | SECOND BASELINE: a constant looser stop, no cache, no model |
| `const_twin` | `stop:0.05` | control: the second baseline again; time within 1.5 %, picture equal |
| `frustum_t03` | `frustum:0.03` | reported, quality pass only (not timed): 230's plain box test of the cells |
| `both` | `both` | reported: 230's deciding arm (its cache AND the box test), re-timed here, like for like |
| `onion` | `onion` | JUDGED, decides the idea: single cache, trees on a miss, WARM reading |
| `onion_cold` | `onion_cold` | reported: as `onion`, written entries cleared before every frame |
| `onion_net` | `onion_net` | reported: as `onion` with the network as the fall-back, warm |
| `no_layers` | `no_layers` | reported, quality pass only (not timed): layer 0 only, then the trees |

Parts of the gate and extra arms, in plain words: `const_t05` is the second baseline, because a plain constant
already takes most of the gain on record; each baseline has a twin, so each leg of the gate has its own noise
control; `both` shows 230 in the same run so the two ideas are compared on equal terms; `onion_cold` is the first
frame in a zone; `no_layers` removes the two outer layers; `frustum_t03` is 230's box test alone. Only `onion` is
judged. Nine arms are timed (decision 396, point 5). `const_twin` is new with the second baseline, so `frustum_t03`
leaves the timed pass to keep nine; its pictures, cell counts and walked splats are still reported.

**Gate (owner's picks, decisions 394, 395 and 396, verbatim).** PASS when, on all four real scenes, the arm `onion`
(warm) has its median per-view frame time ratio and the upper end of its 95 % range below 1 against winner 220's arm
(stop 0.03) AND against the constant stop 0.05 (`const_t05`), and every judged view is at 30 dB or more against the
full sort, with the cache lookup and model time counted inside the frame. A quality loss down to that floor and a
larger memory use do not fail the arm: both are measured and stated.

Measured and stated means: worst and median dB of the arm beside both baselines'; MB of the cache, the cells file
and the models. Holes (wrongly hidden parts) are reported only, never a criterion; the 30 dB floor is the criterion.

GateSpec: quantifier `every`, unit `scene`, minimum 4 units, rows of arm `onion` (warm reading), five criteria:
`median_ratio_below_1 == 1` and `ci_upper_below_1 == 1` (against `base_t03`), `median_ratio_vs_const_below_1 == 1`
and `ci_upper_vs_const_below_1 == 1` (against `const_t05`), `all_views_at_level == 1` (level 30.0). Both ratios
are per view, median over the timed views, the range by the same bootstrap.

**Fair second baseline.** `const_t05` must itself hold 30 dB on every judged view of a scene. Where it does not,
the summary says so in plain words as a validity note ("const_t05 is not a fair baseline on <scene>: N of 96 views
under 30 dB"), the leg against it is still computed and reported, and the run ends INCOMPLETE with that note: the
owner decides what the leg counts for. On 220's record it holds 30 dB on 96 of 96 views in all four scenes.

**Validity lines** (a broken line is INCOMPLETE or ERROR, never a FAIL of the idea):
1. Scene files match winner 220's pins; the tool matches its sha256; decode hashes equal 219's; the files of idea 230
   that I import (`cells_core.py`, `tree_flat.py`, `fit_trees.py`) match the sha256 pinned in my config.
2. Views: four lists per scene (train, calib, timed, quality_only), new seeds and id bases. Judged views are at least
   2 degrees from every view of 219 and 220 and from every train and calib view. Calib is 2 degrees from train. The
   judged truth is computed only after `onion.bin`, `model.bin`, `net.bin` and `policy230.bin` are written; their
   sha256 are recorded then and unchanged later.
3. Reorder check at 60 dB or more on 2 views; the engine's Render equals the timed copy on `full`.
4. Twins: `base_twin`'s picture equals `base_t03`'s and its time is within 1.5 %; the same for `const_twin`
   against `const_t05`.
5. Cold and warm: the picture of `onion_cold` equals `onion`'s on every judged view (same answer, only the time of
   the decision differs).
6. Layer 2 check: on every calib view, the layer 2 route (scene mask built with `contrib_eps` 0, stop 0.03) gives
   `base_t03`'s picture exactly.
7. Every render ok, no key overflow, counts complete, timed tile keys equal the quality pass.
8. Power plan reads Turbo before and after each timed stage.
9. Models: flat trees against the library within 0.0001; C++ trees against the flat reference (level within 0.0001,
   equal mask bit counts); network: Python (numpy) against torch within 0.0001, C++ against numpy within 0.001 on the
   logits and 0.0001 on the level. Both tree families fitted and the network trained on the GPU. A missing library
   or no CUDA stops the stage; no arm is dropped.
10. `contrib_eps` was chosen on calib views only, and is recorded with the sha256 of the files in line 2.

**Limits known before the run.** One CPU thread; orbit views in three distance bands, all looking at the scene
centre, so only the centre "look" bin is exercised and a camera that looks elsewhere gets the plain baseline frame;
384 train views per scene is thin for a network; no flicker test; the per-splat frustum test of the renderer stays
(it is part of winner 220's frame; "no exact test" means no per-cell box test in the decision; decision 396, point 4).

**Not claimed.** A new technique; a GPU or multi-thread renderer; views from inside the scene; that 231 is faster
than 230 (reported, not gated); that the cache or the network is needed (`const_t05`, `onion_cold`, `no_layers` and
the route counts answer that); that the saving carries to other scenes.

## 2. Design

### A. Reuse: a copy of 230's tool under new names, 230's Python imported by path
230's folder is not edited. Its tool cannot do the job as it is: every mask arm ANDs the box test, there is no
write-back and no layer. So, the repo's usual way (as 229 and 230 copied their parents):

| kind | files |
|---|---|
| COPIED from 230, `x230` renamed `x231`, logic unchanged | `x231_ksplat.hpp/.cpp`, `x231_cells.hpp/.cpp`, `x231_policy.hpp/.cpp` (only `ArmKind` grows) |
| COPIED and extended | `x231_raster.hpp/.cpp`, `nosp_x231_splat_onion.cpp`, `cpp/CMakeLists.txt`, `cpp/build_tool.bat`, `scripts/run_flow.py`, `run_all.bat` |
| NEW | `x231_onion.hpp/.cpp`, `x231_net.hpp/.cpp`, `scripts/onion_core.py`, `scripts/net_core.py`, `scripts/train_net.py`, `configs/splat_onion.json`, `README.md`, `tests/` |
| IMPORTED by path, read only | 230's `scripts/cells_core.py` (as `CC`), `scripts/tree_flat.py`; 220's `stop_core`, 219's `scene_core`, `ksplat_header`; `_shared` |
| CALLED as a subprocess, read only | 230's `scripts/fit_trees.py` (same job keys, same truth files) |

Why not lighter: an arm without the box test and a table that is written during the frame both need tool code. Why
import 230's Python instead of copying: the tree fits and the policy file of 230 are needed unchanged for the `both`
arm, and one copy of that maths is safer than two. 230 is not frozen, so its three files are pinned by sha256.

### B. The cache
**Key (32 bits), from `x231::ViewPose` (230's pose, same formulas for the first three parts):**
`az = min(23, floor(azDeg / 15))`, `el = clamp(floor((elDeg + 90) / 10), 0, 255)`,
`di = clamp(lround(ln(distRatio) / 0.18232156) + 128, 0, 255)`, and two look bins of 5 degrees:
with `f0 = unit(lookAt - pos)`, `r0 = unit(f0 x up)`, `u0 = r0 x f0` (orbit `up`), `yaw = atan2(f.r0, f.f0)`,
`pitch = asin(clamp(f.u0, -1, 1))` in degrees, `ly = clamp(lround(yaw / 5) + 8, 0, 15)`, `lp` the same from pitch.
`zkey = az | el << 8 | di << 16 | ly << 24 | lp << 28`. The centre look bin is `ly = lp = 8` (within 2.5 degrees).
Five dimensions: two angles round the scene, distance, two look angles. Azimuth, elevation and distance steps are
230's on purpose, so a difference between the two ideas is not a bin size.

**Domain.** `el` inside `[dom0, dom1]`, `di` inside `[dom2, dom3]` (the bins the train views cover) and
`ly = lp = 8`. Outside the domain nothing is stored or predicted: the frame runs as `base_t03` (route `outside`).

**Entry.** `mask` 64 words (4096 bits, 512 bytes), `rung` (index into the ladder), `tag` (0 layer 0, 1 layer 1,
3 written at run time). Ladder, 8 rungs (decision 395): 0.03, 0.04, 0.05, 0.065, 0.08, 0.10, 0.15, 0.20.
Truth of a view: `cellmax[view][cell]` (230's truth pass: the largest contribution of the cell's splats before the
pixel reached 0.03, a number from 0 to 1); needed cells = `cellmax > contrib_eps`; loosest rung `L*` at 30.25 dB or
more (floor 30 + 0.25), measured with every cell drawn.

**Mask rule: `contrib_eps` (decision 396, point 6), chosen per scene on the calib views only.** Grid, tried from the
largest down: 0.02, 0.01, 0.005, 0.002, 0. For a grid value e, each calib view is rendered once, untimed, with its
own mask `cellmax > e` (no ring: the smallest mask any route may give, since every stored or predicted mask is
calibrated to hold it) and the stop level in force for its zone: the layer 1 rung of its zone before extra rungs
(the smallest `L*` of the train views in its 9 zones; rung 0 when the zone has none). The first e for which every
calib view holds 30.5 dB is `contrib_eps`; 0 always remains (with 0 nothing visible is hidden). At most 5 x 48
untimed frames per scene. The renders use the tool's `oracle_both` arm with an oracle file (magic 2302) and a
"ladder only" policy file (3.7 `ladder_policy`). Everything after this (layers 0 and 1, the mask models' targets,
the proxy `missed`) uses the chosen value. Layer 2 and 230's `policy230.bin` keep 0. The route renders below still
guard the final answer at 30.5 dB.

**Layers, built offline from train views only.**
- Layer 0 (own zone): for a zone with at least 2 train views of its own: OR of their needed cells, grown by
  `ring_l0` rings of neighbour cells; rung = smallest `L*` of those views minus `extra_l0`.
- Layer 1 (ring merged): for every in-domain zone whose 9 zones (azimuth and elevation bin plus or minus 1, same
  distance and look bin, azimuth wraps) hold at least 3 train views: OR over them, grown by `ring_l1`; rung = their
  smallest `L*` minus `extra_l1`. More cells kept, tighter level.
- Layer 2 (whole scene): one entry in the file head: OR over all train views, grown by `ring_l2`; stop 0.03. If it
  is not clean on calib it becomes "all cells" (`l2_all = 1`), which is the baseline frame.
- The file holds one entry per zone key: the layer 0 entry if the zone has one, else its layer 1 entry.

**Lookup order (one probe sequence in one table per frame; decision 396, point 3: the models first).**
(1) slot found: its entry (tag 0, 1 or 3).
(2) not found, in domain, model usable: the models answer for the ZONE (below), the answer is used and written
back with tag 3. (3) not found, in domain, model not usable (flagged not clean, or the table is half full): layer 2.
(4) outside the domain: the baseline frame.

**Zone answer of a model (this is what makes a written entry safe for the next view in the zone).** A model is
trained per view, but the stored answer must hold for the whole zone. On a miss the model is scored at 18 probe
poses of the zone: azimuth bin low edge, middle, high edge x elevation the same x distance bin low and high edge,
each looking at the centre. Mask = OR over the probes; level = the smallest predicted level over the probes.

**Table.** Open addressing, capacity 1024 slots (power of two), arrays reserved at load: `key` (0xFFFFFFFF = empty),
`tag`, `rung`, `mask` (1024 x 64 words, 524 kB). Slot of a key: `(key * 2654435761u) >> 22`, then linear steps.
`Store` refuses when 512 slots are used (the answer is still used, counter `store_full`). No allocation in a frame.

**Safety margin, on the 48 calib views only (never judged, never trained on).** Proxy as 230: `missed` = needed
cells (at the chosen `contrib_eps`) a mask skips. Per route, every calib view is forced through that route:
- layer 0: `ring_l0` in {0, 1, 2, 3}, on calib views whose zone has a layer 0 entry: `missed = 0` on all, then the
  smallest kept splat share. None clean: layer 0 is dropped and reported.
- layer 1: `ring_l1` in {0, 1, 2}, every calib view against its zone's layer 1 entry. None clean: dropped, reported.
- layer 2 (needed at `contrib_eps` 0): `ring_l2` in {0, 1, 2}; none clean: `l2_all = 1`.
- trees: mask model `rf_union`: leaf size {2, 4, 8} x cell ring {0, 1, 2} on the tool's zone answers; `gbt_cell`:
  `tau` = half of the largest grid value with `missed = 0`. Family: clean beats not clean, then the lower cost
  (kept share x pre-blend ms + calib miss rate x measured zone inference ms). Neither clean: `model_ok = 0`.
- network: `net_tau` = (largest value in {2, 1, 0, -1, -2, -3} with `missed = 0`) minus 1; none: `net_ok = 0`.
- rungs: `extra_l0`, `extra_l1` = the smallest e in {0, 1, 2, 3} for which no calib view gets a rung above its
  `L*`; level tree: margin by 230's rule on the zone level, plus 0.02; network level: the same rule.
- render check: the calib views are rendered once per route (tool flag `--force-route`) at 30.5 dB or more on every
  view; a route that fails gets one more extra rung, up to 3 tries, then it is switched off and
  `calibration_clean` is false. This is what holds the floor without the box test.

**Cold and warm.** `onion_cold`: the main loop clears the written entries before each frame of this arm (untimed),
so a zone with no stored entry pays the models and the store in every timed frame. `onion`, `onion_net`,
`no_layers` (warm): before the timed frames of a view, one untimed decision per warm arm for that view, so its zone
holds its entry; each arm has its own table. The WARM reading is the gated one, cold reported (decision 396,
point 1): a viewer stays many frames in a 15 by 10 degree zone and pays a miss once; and the two readings draw the
same picture, so the choice changes only microseconds.

### C. Time budget
Stage estimates (limit twice each): source 1, views 16, truth 7 / 7 / 13 / 9, policy 12 each (the `contrib_eps`
renders, tree fits (a second fit of the mask trees for 230's policy when `contrib_eps` is above 0), network, zone
dumps, calibration, 5 route renders of 48 calib views, 230's policy), quality 11 / 12 / 20 / 14 (11 arms), time
10 / 10 / 20 / 14 (9 arms), summary 1 minute: about 3.2 hours. Nine timed arms as the owner picked: `full`,
`base_t03`, `base_twin`, `const_t05`, `const_twin`, `both`, `onion`, `onion_cold`, `onion_net`. The 0.1 hour over
the 3.1 of point 5 is the `contrib_eps` choice of point 6. If it must come down, I drop first `onion_net` from the
timed pass (kept in the quality pass), then `both`.

### D. The network (one network, shared body, two outputs)
- Inputs: 230's 8 view numbers `f0..f7`, standardised with the train mean and deviation stored in the file.
- Body: 8 -> 64 (ReLU) -> 32 (ReLU). Outputs from the same last layer: 4096 mask logits and 1 level value
  (log10 of the stop level). 576 + 2080 + 135,201 = 137,857 parameters (0.55 MB). Quick mode: 256 + 1 outputs.
- Targets: needed cells (at the chosen `contrib_eps`) grown by 1 ring; `lstar` (230's `lstar_log10`).
- Loss: `BCEWithLogits` with `pos_weight` 20 (wrongly hiding a needed cell costs 20 times a useless kept cell)
  plus 0.5 x a one-sided level loss, `e = pred - target`: `0.9 max(e, 0) + 0.1 max(-e, 0)` (too loose costs 9 times
  too tight).
- Training: GPU only (`_shared/gpu_train.resolve_device()`; no CUDA is exit 4, the CPU switch is never set), full
  batch, Adam 0.002, weight decay 0.0001, at most 4000 steps, early stop with patience 300 on 15 % held train
  views. Estimate: under 1 minute per scene, 4 minutes in all. A batch-1 forward on the GPU (transfer included) is
  timed and reported only, as the rule on device timings asks; the answer is used on the CPU, so it runs there.
- Export `net.bin` (3.3) and a scalar C++ scorer, no library. Cost per forward about 138 thousand multiply-adds,
  an estimated 40 microseconds; 18 probes about 0.7 ms on a miss (0.15 % of a truck frame), 0 on a hit.
- Parity: torch against numpy within 0.0001 on the calib rows; C++ against numpy from the tool's `--net-dump`.

### E. The early check is section 6.

## 3. Files of `playground/231_splat_single_onion_cache/` (this section is the contract)

### 3.1 `cpp/CMakeLists.txt`, `cpp/build_tool.bat`
Copy of 230's two files. Project, target and exe `nosp_x231_splat_onion`; sources `src/nosp_x231_splat_onion.cpp`,
`src/x231_raster.cpp`, `src/x231_ksplat.cpp`, `src/x231_cells.cpp`, `src/x231_policy.cpp`, `src/x231_onion.cpp`,
`src/x231_net.cpp`; build folder `build-variants\x231`. Flags, includes, libraries unchanged.

### 3.2 `cpp/src/x231_ksplat.*`, `x231_cells.*`, `x231_policy.*`
Copies of 230's files with `x230` replaced by `x231` everywhere (namespace, include names, header comments naming
the source). One change, in `x231_policy.hpp`:
`enum class ArmKind : std::uint8_t { Fixed, Frustum, Cells, Level, Both, BothModel, OracleBoth, Onion, OnionCold,
OnionNet, NoLayers };` and in `Decide` the four new kinds return like `Fixed` (the raster calls `OnionDecide`).
Policy file magic 2301 and oracle magic 2302 stay, so 230's `CC.write_policy` writes files this tool reads.

### 3.3 `cpp/src/x231_net.hpp/.cpp` (namespace `x231`)
```cpp
inline constexpr int kNetMagic = 2312, kNetInputs = 8;
class Net {
public:
    [[nodiscard]] bool Load(const std::string& path, std::uint32_t cellCount, std::string& err);  // allocates
    void Forward(const float f[kNetInputs], float* out) const noexcept;   // out: Outputs() floats
    [[nodiscard]] int Outputs() const noexcept;                            // cells + 1; out[cells] is the level
    [[nodiscard]] std::size_t Bytes() const noexcept;
};
```
File `net.bin`, little endian: `int32 head[8] = [2312, 1, 8, h1, h2, n_out, cells, 0]` with `n_out = cells + 1`;
`float32 mean[8]; float32 std[8]; float32 w1[h1 * 8]; float32 b1[h1]; float32 w2[h2 * h1]; float32 b2[h2];
float32 w3[n_out * h2]; float32 b3[n_out]`. Weights are row major, one row per output. `Forward`:
`x[k] = (f[k] - mean[k]) / std[k]`; each output = bias, then `+= w * x` for k ascending; ReLU after layers 1 and 2.
`Load` refuses a wrong magic, version, cell count, size, a `std` value not above 0, or a value that is not finite.
Two scratch arrays (h1, h2) are members sized at load (`mutable`); one instance per thread.

### 3.4 `cpp/src/x231_onion.hpp/.cpp` (namespace `x231`; run-time parts `noexcept`, no allocation)
```cpp
inline constexpr int kOnionMagic = 2311, kMaxProbes = 18, kTableCapacity = 1024;
inline constexpr std::uint32_t kEmptyKey = 0xFFFFFFFFu;
enum class Route : std::int8_t { None = -1, L0 = 0, L1 = 1, L2 = 2, Written = 3, Model = 4, Outside = 5 };
struct OnionInfo { Route route = Route::None; int probes = 0; std::uint64_t modelNs = 0; std::uint32_t zkey = 0; };
class OnionTable {
public:
    [[nodiscard]] bool Load(const std::string& path, std::uint32_t cellCount, bool dropLayer1, std::string& err);
    [[nodiscard]] std::uint32_t ZoneKey(const ViewPose&, const OrbitFrame&) const noexcept;
    [[nodiscard]] bool InDomain(std::uint32_t zkey) const noexcept;
    [[nodiscard]] int Find(std::uint32_t zkey) const noexcept;                 // slot or -1
    [[nodiscard]] bool Store(std::uint32_t zkey, int rung, const std::uint64_t* mask) noexcept;  // tag 3
    void ResetWritten() noexcept;                    // back to the state after Load (untimed, by the main loop)
    [[nodiscard]] int Tag(int slot) const noexcept; [[nodiscard]] int Rung(int slot) const noexcept;
    [[nodiscard]] const std::uint64_t* Mask(int slot) const noexcept;
    [[nodiscard]] const std::uint64_t* Layer2Mask() const noexcept;
    [[nodiscard]] bool ModelOk() const noexcept; [[nodiscard]] bool NetOk() const noexcept;
    [[nodiscard]] bool Layer2All() const noexcept; [[nodiscard]] int Probes() const noexcept;
    [[nodiscard]] int Extra(int which) const noexcept;        // 0 l0, 1 l1, 2 model, 3 net
    [[nodiscard]] int RungOfNet(float levelPred) const noexcept;   // ladder of this file, net_level_margin
    [[nodiscard]] float NetTau() const noexcept; [[nodiscard]] float Level(int rung) const noexcept;
    [[nodiscard]] std::size_t Used() const noexcept; [[nodiscard]] std::size_t Bytes() const noexcept;
};
struct OnionRuntime { OnionTable table; const Policy* model = nullptr; const Net* net = nullptr;
                      std::vector<float> netOut; std::uint64_t storeFull = 0; };   // netOut sized at load
[[nodiscard]] ViewPose ProbePose(const OnionTable&, const OrbitFrame&, std::uint32_t zkey, int probe) noexcept;
void ZoneTrees(const OnionRuntime&, const OrbitFrame&, const Cells&, std::uint32_t zkey, std::uint64_t* mask,
               float& levelMin) noexcept;
void ZoneNet(OnionRuntime&, const OrbitFrame&, std::uint32_t zkey, std::uint64_t* mask, float& levelMin) noexcept;
void OnionDecide(ArmKind, OnionRuntime&, const Cells&, const OrbitFrame&, const ::Camera3D&, int forceRoute,
                 Decision& out, OnionInfo& info) noexcept;
```
`ProbePose`: probe `p` in `0 .. probes_az * probes_el * probes_dist - 1`, `ia = p % 3`, `ie = (p / 3) % 3`,
`id = p / 9`; `azDeg = (az + ia / 2.0) * 15`, `elDeg = (el + ie / 2.0) * 10 - 90`,
`lnDist = (di - 128 + id - 0.5) * 0.18232156` (steps from the file); `d = cos(el) cos(az) e1 + cos(el) sin(az) e2 +
sin(el) up`; `pos = lookAt + exp(lnDist) demoDist d`; `f = -d`; `r = unit(f x up)`; `u = r x f`; the other fields of
`ViewPose` as `MakeViewPose` would give them (`offAxisDeg = 0`, `fwd = (f.e1, f.e2, f.up)`).
`ZoneTrees`: per probe `ViewFeatures`; mask model 0: `Policy::MaskRf` OR-ed; mask model 1: `Policy::MaskGbt` with
an all-ones `inFrustum`, OR-ed; `levelMin = min(Policy::LevelPred)`. `ZoneNet`: per probe `Net::Forward`; bit c set
when `out[c] >= NetTau()`; `levelMin = min(out[cells])`.
`OnionDecide` (sets `out.useCells`, `keep`, `stopT`, `rung`, `hit`, `cellsKept`; `hit` = 1 for routes L0, L1,
Written, else 0):
1. `pose = MakeViewPose`; `zkey = ZoneKey`; not `InDomain`: route `Outside`, `useCells = false`, stop 0.03.
2. `slot = Find(zkey)`; `forceRoute` -1: a found slot gives its mask and its rung as stored (the extra rungs of
   layers 0 and 1 are already taken off in the file), route by tag.
3. Not found: usable model (`Onion`, `OnionCold`, `NoLayers`: `ModelOk()` and `model != nullptr`; `OnionNet`:
   `NetOk()` and `net != nullptr`) and `Used() < 512`: clock read, `ZoneTrees` or `ZoneNet`,
   `rung = max(0, RungOf(levelMin) - Extra(2))` (trees: `Policy::RungOf`; network: `RungOfNet`, `Extra(3)`),
   `Store`, clock read into `modelNs`, route `Model`. `Used() >= 512`: the same without `Store`, `++storeFull`.
4. No usable model: `NoLayers`: route `Outside` (baseline frame). Others: layer 2: `Layer2All()` gives
   `useCells = false`, else the layer 2 mask; stop 0.03, rung 0, route `L2`.
`forceRoute` (0 l0, 1 l1, 2 l2, 4 model; quality pass only): 2 and 4 skip the lookup and go to step 4 or 3 without
`Store`; 0 and 1 use the slot only when its tag matches, else route `Outside`.

Onion file `onion.bin`, little endian, written by `onion_core.write_onion`:
```
int32   head[16] = [2311, 1, cells, 64, ladder_n, entry_n, capacity, model_ok, net_ok, l1_ok, l2_all,
                    probes_az (3), probes_el (3), probes_dist (2), 0, 0]
float32 par[8]   = [az_step_deg, el_step_deg, dist_log_step, look_step_deg, net_tau, net_level_margin, 0, 0]
float32 ladder[8]  (ascending, ladder[0] = 0.03)
int32   dom[4]   = [el_bin_lo, el_bin_hi, dist_bin_lo, dist_bin_hi]
int32   extra[4] = [extra_l0, extra_l1, extra_model, extra_net]
uint64  l2_mask[64]
uint32  key[entry_n] ascending; int32 tag[entry_n] (0 or 1); int32 rung[entry_n]; uint64 mask[entry_n * 64]
```
`Load` refuses a wrong magic, version, cell count, size, capacity not 1024, `entry_n > 512`, keys not ascending, a
tag not 0 or 1, a rung outside the ladder. With `dropLayer1` the tag 1 entries are not inserted (arm `no_layers`).

### 3.5 `cpp/src/x231_raster.hpp/.cpp` (copy of 230's, extended)
`FrameArm` gets `OnionRuntime* onion = nullptr; int forceRoute = -1;`. `FrameInfo` gets
`int route = -1; int probes = 0; std::uint64_t modelNs = 0;`. In `RenderFrame`, between clock reads 0 and 1: when
`arm.kind` is one of the four onion kinds and `arm.onion`, `arm.cells`, `arm.frame` are set, call `OnionDecide`,
else 230's `Decide`. Everything else is 230's code, expression for expression. No allocation in `RenderFrame`.

### 3.6 `cpp/src/nosp_x231_splat_onion.cpp` (copy of 230's main, `kTool = "nosp_x231_splat_onion"`)
Kept: every flag, spec, mode and exit code of 230. New:
- Arm specs `onion`, `onion_cold`, `onion_net`, `no_layers` (parity column -1). They need `--cells-depth`,
  `--onion` and `--model`; `onion_net` also `--net`. A missing file is exit 2.
- `--onion FILE` (3.4), `--model FILE` (a 2301 policy file with an empty cache: the two tree models and their
  margins), `--net FILE` (3.3). `--policy FILE` stays 230's and serves `both`. One `OnionRuntime` per onion arm,
  built before the first frame (`no_layers` with `dropLayer1`).
- `--force-route l0|l1|l2|model`: applies to every onion arm of the call; refused with `--timing-out` (exit 2).
- Quality and timed loops: before a frame of `onion_cold`: `ResetWritten()` on its table. Before the frames of a
  view: one `OnionDecide` call per warm onion arm, untimed (not with `--force-route`).
- Truth CSV: 230's header with one column `zkey` added right after `key`.
- Quality CSV: 230's header, then `,route,probes`. Timing CSV header, in full:
  `view_id,band,repeat,arm,total_ns,decide_ns,frustum_ns,emit_ns,sort_ns,blend_ns,tile_keys,ok,order_pos,hit,rung,cells_kept,splats_walked,route,probes,model_ns`
- `--zone-out DIR` with `--views`, `--onion`, `--model`, optional `--net`: per view the zone answers, untimed.
  Writes `DIR/zone.csv` with the header `view_id,zkey,in_domain,probes,lvl_min,net_lvl_min,rf_bits,ok`,
  `DIR/zone_rf.u64` (uint64, views x 64: the OR of `MaskRf` over the probes), `DIR/zone_gbt.f32` (float32, views x
  cells: the largest boosted score over the probes) and with `--net` `DIR/zone_net.f32` (float32, views x cells: the
  largest logit over the probes). Rows in the order of `--views`; without `--net`, `net_lvl_min` is `nan`.
- `--net-dump FILE` with `--views` and `--net`: float32, views x (cells + 1): `Forward` at each view's own numbers.
- `--keep-dump DIR` with `--quality-out`: for every arm whose decision used a cell mask, the file
  `DIR/keep_<arm name>.u64` (uint64, views x 64, rows in the order of `--views`: the kept cells of that frame).
  An arm that draws all cells writes no file.
- `--infer-out TXT` gains the parts `onion_lookup`, `zone_rf`, `zone_gbt`, `zone_net`, `net_forward`, `store`
  (same lines as 230: `<part>_ns_median=`, `<part>_ns_max=`); network parts are left out without `--net`.

### 3.7 `scripts/onion_core.py` (numpy and standard library; imports 230's `cells_core` as `CC` by path)
```python
ONION_MAGIC = 2311; CAPACITY = 1024; STORE_LIMIT = 512; TAG_L0 = 0; TAG_L1 = 1; TAG_WRITTEN = 3
ROUTES = {"none": -1, "l0": 0, "l1": 1, "l2": 2, "written": 3, "model": 4, "outside": 5}
def zone_parts(zkey) -> tuple                      # (az, el, di, ly, lp)
def make_zkey(az, el, di, ly, lp) -> int
def in_domain(zkey, dom) -> bool                   # dom = [el_lo, el_hi, di_lo, di_hi]; ly == lp == 8
def domain_of(zkeys) -> list                       # the dom of the train keys
def build_layer0(zkeys, need, rungs, *, cell_ring, nbr_start, nbr, min_own, extra) -> dict
def build_layer1(zkeys, need, rungs, *, cell_ring, nbr_start, nbr, az_bins, min_zone, dom, extra) -> dict
def build_layer2(need, *, cell_ring, nbr_start, nbr) -> np.ndarray     # bool (cells,)
def merge_layers(l0, l1) -> dict                   # one entry per key, layer 0 wins
def slot_of(zkey, capacity=CAPACITY) -> int        # (zkey * 2654435761 mod 2**32) >> 22
def table_from(onion, drop_layer1=False) -> dict   # numpy twin of OnionTable after Load
def table_find(table, zkey) -> int; def table_store(table, zkey, rung, mask) -> bool
def reference_route(onion, table, zkey, kind, force=-1) -> str        # twin of OnionDecide's route choice
def rung_in_force(zkeys, layer1) -> np.ndarray     # per view: the layer 1 rung of its zone (extra 0), 0 when none
def ladder_policy(cells, ladder, key) -> dict      # a dict for CC.write_policy: no cache, one single-leaf tree per
                                                   # family (level leaf log10(ladder[0])), margins 0; ladder carrier
def pick_contrib_eps(tried: dict, calib_db) -> float    # tried: eps -> PSNR array; largest eps with all >= calib_db
def hidden_contrib(keep, cellmax) -> tuple         # per view: (cells hidden with cellmax > 0, largest such cellmax)
def gate_row_two(unit, vs_base, vs_const, psnrs, const_psnrs, level_db) -> dict
def pick_net_tau(zone_logit, need, grid, back_off) -> tuple            # (tau, clean)
def pick_zone_margin(lvl_min, true_rung, ladder, grid, extra) -> float
def memory_mb(files: dict, capacity=CAPACITY) -> dict
def write_onion(path, onion: dict) -> str; def read_onion(path) -> dict    # 3.4's layout; write returns sha256
```
Layer dicts (`build_layer0`, `build_layer1`, `merge_layers`): `keys` uint32 ascending, `tags` int32, `rungs` int32,
`masks` uint64 (n, 64) as `CC.pack_mask` gives, `own` and `zone` (lists of view counts).
`onion` dict of `write_onion` / `read_onion`, every key: `cells`, `ladder`, `capacity`, `model_ok`, `net_ok`,
`l1_ok`, `l2_all`, `probes` ([3, 3, 2]), `az_step_deg`, `el_step_deg`, `dist_log_step`, `look_step_deg`, `net_tau`,
`net_level_margin`, `dom` (4 ints), `extra` (4 ints: l0, l1, model, net), `l2_mask` (uint64 (64,)), `key`, `tag`,
`rung`, `mask`. `memory_mb` returns `cells_file`, `onion_file`, `onion_table`, `model_file`, `net_file`,
`policy230_file`, `total` (MB, 3 decimals; `onion_table` = capacity x 524 bytes).
`ladder_policy` keys are exactly those of 230's `_policy_dict`: `cells`, `ladder`, `az_step_deg`, `el_step_deg`,
`dist_log_step`, `off_axis_deg`, `level_margin`, `gbt_tau`, `mask_model`, `both_extra_rungs`, `lvl_mode`,
`cache_key`, `cache_rung`, `cache_mask`, `rf` (`roots`, `feature`, `thr`, `left`, `right`, `leaf_row`, `leaf_mask`),
`gbt` (`roots`, `feature`, `thr`, `left`, `right`, `value`, `prior`), `lvl` (`roots`, `feature`, `thr`, `left`,
`right`, `value`). The final `model.bin` uses the same keys.
`gate_row_two`: `vs_base` and `vs_const` are dicts with `median_ratio` and `ci_hi`. It returns the keys of 220's
`STOP.gate_row(unit, median_ratio, ci_hi, psnrs, level_db)` for the base leg (`median_ratio_below_1`,
`ci_upper_below_1`, `all_views_at_level` and its number fields) plus `median_ratio_vs_const`, `ci_hi_vs_const`,
`median_ratio_vs_const_below_1`, `ci_upper_vs_const_below_1`, `const_views_at_level`, `const_views`, `const_fair`
(1 when every `const_psnrs` value is at `level_db` or more).
Ring choice, extra rungs, `gbt` tau and the mask family use 230's `CC.pick_mask_setting`,
`CC.pick_cache_extra_rungs`, `CC.pick_tau`, `CC.pick_mask_family`, `CC.mask_misses`, `CC.kept_share` unchanged.

### 3.8 `scripts/net_core.py` (numpy only) and `scripts/train_net.py` (torch, GPU)
`net_core.py`: `NET_MAGIC = 2312`; `param_count(h1, h2, n_out)`; `forward(net, x) -> np.ndarray` (float32, rows x
n_out, the arithmetic of 3.3); `write_net(path, net) -> str` (sha256); `read_net(path) -> dict`. `net` dict keys:
`cells`, `h1`, `h2`, `mean`, `std`, `w1`, `b1`, `w2`, `b2`, `w3`, `b3` (shapes of 3.3, `w` as (out, in)).
`train_net.py --job JOB.json`, run with `tools/training/.venv/Scripts/python.exe -B`. It imports 230's
`fit_trees.load_truth` by path for the features, `lstar` and the needed matrix, and `CC.dilate`.
JOB keys: `truth_dir_train`, `truth_dir_calib`, `cells_json`, `ladder`, `level_db`, `slack_db`, `eps`, `seed`,
`net` (`hidden` [64, 32], `pos_weight` 20, `level_weight` 0.5, `level_over` 0.9, `target_ring` 1, `learning_rate`
0.002, `weight_decay` 0.0001, `max_steps` 4000, `patience` 300, `held_share` 0.15), `out_dir`, `result`.
Writes `out_dir/net.bin` and the result JSON with the keys `device`, `device_name`, `torch_build`, `params`,
`rows_fit`, `rows_held`, `steps_run`, `best_step`, `val_loss`, `seconds`, `sha256`, `parity_max` (torch against
`net_core.forward` on the calib rows), `gpu_forward_us_median` (200 batch-1 forwards, transfer included).
Functions: `split_held_rows(n, share, seed)` (the only random draw besides the init), `loss_terms(...)`,
`train(job)`, `main`. No CUDA: one clear line and exit 4. Parity above 0.0001: exit 1.

### 3.9 `scripts/run_flow.py`, `configs/splat_onion.json`, `run_all.bat`
Start from a copy of 230's three files. Config keys kept with 230's meaning: `tool`
(`build-variants/x231/bin/nosp_x231_splat_onion.exe`), `tool_sha256`, `tabular_python`, `tabular_versions`,
`reference_views`, `scenes`, `quick_scene`, `decode_confirmed`, `res` 512, `cells_depth` 12, `max_tile_keys`, `key` (230's five values; used for `policy230.bin`), `sanity`, `calibration` (230's grids, for
`policy230.bin`), `sizes`, `cost_model`, `twin_tolerance`, `gate_quantifier_phrase`.
Changed or new keys: `contrib_eps_grid` [0.02, 0.01, 0.005, 0.002, 0] (tried in this order); `contrib_eps_230` 0;
`ladder` [0.03, 0.04, 0.05, 0.065, 0.08, 0.10, 0.15, 0.20]; `training_python`
(`tools/training/.venv/Scripts/python.exe`); `parent_pins` (path -> sha256 of 230's three imported files);
`parent_scripts` (`playground/230_splat_cells_view_stop/scripts`); `views` (`train` 384 seed 23101 id base 30000;
`calib` 48 seed 23102 id base 40000; `timed` 32 seed 23103 id base 7000; `quality_only` 64 seed 23104 id base
8000; bands, guard and `min_angle_deg` as 230); `onion` (`look_step_deg` 5, `capacity` 1024, `probes` [3, 3, 2],
`min_own` 2, `min_zone` 3, `ring_l0` [0, 1, 2, 3], `ring_l1` [0, 1, 2], `ring_l2` [0, 1, 2], `extra_choices`
[0, 1, 2, 3], `net_tau_grid` [2, 1, 0, -1, -2, -3], `net_tau_back_off` 1.0, `route_tries` 3); `net` (the JOB's
`net` dict); `net_seed` 23108; `fit_seed` 23107; `quality` (`level_db` 30.0, `truth_slack_db` 0.25,
`calib_level_db` 30.5, `db_levels` [40, 35, 30], `bad_level` 0.1, `screenshot_arms` [`onion`, `onion_net`,
`both`]); `timing` (`repeats` 4, `warm_repeats` 1, `order_seed` 23105, bootstrap 2000 resamples seed 23106,
`infer_calls` 200); `arms` (the 11 of section 1), `timed_arms` (the 9 of 2.C), `quality_only_arms`
[`frustum_t03`, `no_layers`], `baseline_arm` `base_t03`, `twin_arm` `base_twin`, `second_baseline_arm` `const_t05`,
`second_twin_arm` `const_twin`, `judged_arms` [`onion`], `deciding_arm` `onion`, `cold_arm` `onion_cold`; `quick`
(as 230, plus `net_max_steps` 300); `gate_text` (the gate paragraph of section 1, verbatim, both sentences);
`gate_baseline` (names both baselines); `stages` (2.C, limits twice the estimates).

Stages: `source`, `views`, `truth_<scene>`, `policy_<scene>`, `quality_<scene>`, `time_<scene>`, `summary`.
`policy_<scene>` in order: (0) `contrib_eps`: `ladder.bin` by `CC.write_policy(ladder_policy(...))`, then per grid
value an oracle file by `CC.write_oracle` (calib view ids ascending, `rung_in_force`, masks `cellmax > e`) and one
untimed quality call with the arms `full` and `oracle_both`, until `pick_contrib_eps` has its value;
(1) 230's `fit_trees.py` by path with 230's JOB keys and `eps` = the chosen value (and, only when that value is
above 0, a second call with `eps` 0 into `models230/` for 230's mask trees); (2) `train_net.py`;
(3) prelim `model.bin` per leaf size (undilated leaf masks) and a prelim `onion.bin` (no entries), `--zone-out`
on calib, `--net-dump`, parity; (4) calibration of B; (5) final `model.bin` (`CC.write_policy`, empty cache,
`both_extra_rungs` 0), `net.bin`, `onion.bin`, sha256 recorded; (6) `policy230.bin` by a copy of 230's
`body_policy_slot` steps 2 to 9, unchanged; (7) `--infer-out`; (8) the route renders on calib; (9) memory in MB.
`quality_<scene>` passes `--keep-dump`; with the judged truth's `cellmax` and `hidden_contrib` it gives, per arm and
view, the cells hidden that had a contribution.
Summary order: per scene two deciding lines of `onion`, "against base_t03" and "against const_t05" (median ratio,
95 % range, saving in %); worst and median dB of `onion` beside `base_t03`'s and `const_t05`'s; the fair-baseline
note when `const_t05` is under 30 dB on a view; both twins; `contrib_eps` per scene and the cells hidden that had
a contribution (median and largest count per view, largest hidden contribution); memory in MB; the table of all
arms, with `onion` against `both`; cold beside warm; time by part
(ms and share: decide, frustum, projection and emit, sort, blend) and which part gained or lost; route counts and
hit share; rung histogram; inference per part in microseconds on the CPU and the reported GPU forward;
calibration picks and `calibration_clean`; lost parts (reported only); pictures; `reported_arms.json`.
Quick mode: `bonsai_trimmed`, 256 x 256, depth 8, train 96, calib 12, timed 3, quality_only 3, repeats 2, trees
cut to 20, network 300 steps, `min_own` 1. It ends INCOMPLETE (exit 3) by design.

### 3.10 `README.md`, `tests/`
README as 230's (idea card markers, status BUILT NOT RUN, the idea, what it adds over 230, gate, arms, layers,
how to run, what the record says, not covered). Tests in section 5.

## 4. Worker briefs (8, disjoint files, in dependency order)

Rule for every brief: where two files meet (job files, dict keys, array names, CSV headers, struct fields), the
text of section 3 is the contract. Use its names, dtypes, columns and fields exactly; never choose a name. If
something is missing there, stop and say so; do not guess. Edit only your own files. Do not build or run.

1. **Copies (C++).** Read: 230's `cpp/src/x230_ksplat.*`, `x230_cells.*`, `x230_policy.*`; section 3.2. Write:
   `cpp/src/x231_ksplat.hpp/.cpp`, `x231_cells.hpp/.cpp`, `x231_policy.hpp/.cpp`. Meet: rename only, plus the
   `ArmKind` line of 3.2.
2. **Network and onion (C++).** Read: section 2.B, 3.3, 3.4; 230's `x230_policy.*` (pose, features, tree walks).
   Write: `cpp/src/x231_net.hpp/.cpp`, `x231_onion.hpp/.cpp`. Meet: the declarations, both file layouts, the
   decision steps of 3.4. Includes `x231_policy.hpp` (use 3.2's names if brief 1 is not in yet).
3. **Raster (C++).** Read: 230's `x230_raster.*`; section 3.5. Write: `cpp/src/x231_raster.hpp/.cpp`. Meet: the
   two new `FrameArm` fields, the three new `FrameInfo` fields, the one call site. Blend arithmetic unchanged.
4. **Tool main and build (C++).** Read: 230's `nosp_x230_splat_cells.cpp`, `cpp/CMakeLists.txt`,
   `cpp/build_tool.bat`; section 3.1, 3.6. Write: `cpp/src/nosp_x231_splat_onion.cpp`, `cpp/CMakeLists.txt`,
   `cpp/build_tool.bat`. Meet: every flag, file name and header of 3.6, letter for letter.
5. **Onion and network maths (Python).** Read: section 2.B, 3.3, 3.4 (layouts), 3.7, 3.8; 230's `cells_core.py`.
   Write: `scripts/onion_core.py`, `scripts/net_core.py`, `tests/test_onion_core.py`, `tests/test_net_core.py`.
6. **Network training (Python).** Read: section 2.D, 3.8; `playground/_shared/gpu_train.py`; 230's
   `fit_trees.py` (`load_truth`). Write: `scripts/train_net.py`, `tests/test_train_net.py` (job keys, the split,
   the loss on hand-made numbers, the no-CUDA exit; no training in a test).
7. **Flow and config (Python).** Read: 230's `run_flow.py`, `splat_cells.json`, `run_all.bat`; section 1, 2.B,
   2.C, 3.6 to 3.9. Write: `scripts/run_flow.py`, `configs/splat_onion.json`, `run_all.bat`,
   `tests/test_config.py`.
8. **README and source checks.** Read: 230's `README.md`, `tests/test_tool_source.py`, `tests/test_static.py`;
   section 1, 3. Write: `README.md`, `tests/test_tool_source.py`, `tests/test_static.py`.

The main session builds the tool, runs the tests and the quick run, fills `tool_sha256` and `parent_pins`, records.

## 5. Small tests (deterministic, no GPU, seconds) and the quick run

| test | proves |
|---|---|
| `test_onion_core.py`: `make_zkey`, `zone_parts`, `in_domain`, `domain_of` | the five-part key and the domain |
| same: `build_layer0`, `build_layer1`, `build_layer2`, `merge_layers` on 8 toy views | the three layers, the min-view rules, layer 0 wins a key |
| same: `slot_of`, `table_from`, `table_find`, `table_store` with forced collisions and a full table | open addressing, the 512 limit |
| same: `reference_route` for every arm kind, every route and `force` | the lookup order of 2.B |
| same: `write_onion` then `read_onion`; `memory_mb`; `pick_net_tau`; `pick_zone_margin` | the layout byte for byte; the calibration rules, "none clean" included |
| `test_net_core.py`: `param_count` (137,857), `forward` on a hand-made net, `write_net` round trip | the format and the arithmetic of 3.3 |
| `test_train_net.py` | job keys, the held split is seeded, the two loss terms are one-sided as stated, no CUDA exits 4 |
| same: `rung_in_force`, `pick_contrib_eps` (0 always remains), `hidden_contrib`, `ladder_policy` written by `CC.write_policy` and read back | the mask rule of decision 396 and its report numbers |
| same: `gate_row_two` on hand-made numbers: pass, fail on the base leg only, fail on the const leg only, `const_fair` 0 | the two-baseline gate and the fair-baseline note |
| `test_config.py` | 11 arms and roles, 9 timed arms, both baselines and both twins named, gate text holds the owner's sentences of decision 396 (both baselines, 30 dB, memory), five GateSpec criteria, floor 30 and calib 30.5, the 8-rung ladder, the `contrib_eps` grid ends with 0, seeds and id bases new against 219, 220 and 230, limits twice the estimates, pins equal 220's |
| `test_tool_source.py` | every flag, spec, file name and CSV header of 3.6 is in the C++ text; no `new`, `push_back`, `resize` in `RenderFrame`, `OnionDecide`, `Store`, `Forward` |
| `test_static.py` | nothing of 219, 220, 230 or `_shared` is written; the repo's word rules |

The quick run proves the wiring only. It must show, and the flow fails the quick run otherwise:
- cache entries stored (`entry_n > 0`) and a hit share above 0 % on the timed views of arm `onion`. 230's quick
  run never exercised its cache (24 train views, 0 entries, 0 % hits); this is why quick mode here has 96 train
  views and `min_own` 1;
- at least one write-back (a route `model` row followed by a route `written` row for the same zone);
- every route rendered once through `--force-route` (l0, l1, l2, model), screenshots and a review sheet written;
- the `contrib_eps` loop ran (at least one grid value rendered), `keep_onion.u64` written, both legs of the gate
  and both twins printed;
- cold picture equal to warm picture; layer 2 picture equal to `base_t03`;
- both tree families fitted, the network trained on the GPU, all parities inside their limits;
- time by part, route counts, memory in MB, `reported_arms.json`, exit 3.

## 6. Risks and the cheapest early check

**What the record already says.**
- 220's full run: the blend is 82.9 to 88.0 % of the frame at stop 0.03 and no cell skip touches it. Everything
  before the blend is 12.0 % (bonsai), 13.4 % (truck), 16.5 % (garden), 17.2 % (stump) of the frame.
- 230's quick run (trimmed scene, wiring only): blend 80.5 %, before the blend 19.5 %. The whole decision is
  0.01 % of the frame (about 10 microseconds of 106 ms). The box test that 231 removes costs 2.2 microseconds for
  256 cells, so about 35 microseconds for 4096 cells: 0.007 % of a truck frame (488 ms). The control arm moves by
  up to 1.5 %. So "one lookup, no box test" cannot show as time; it can only cost, because a mask that must hold
  for a whole 15 by 10 degree zone keeps more cells than the same mask cut by this view's own frustum.
- Same run: `frustum_t03` 0.87 % faster, `cells` 1.78 %, `level` 6.74 %, `both` 7.12 %, the perfect answer
  12.67 %. Almost all of the gain is the stop level. Needed share inside the frustum: 78 % (median).
- The same holds for cold against warm: the models cost microseconds (forest mask 0.4, level under 0.1; network an
  estimated 0.7 ms per miss) on a frame of 488 to 960 ms. I expect the two readings within 0.2 % of each other.
  In winner 149 the cache paid because one network run cost several frames' draws; here it does not.
- With the 30 dB floor (decision 395), 220's own arms: a constant 0.05 is 5.5 % (bonsai), 5.7 % (truck), 4.5 %
  (garden), 5.1 % (stump) faster than 0.03 and holds 30 dB on 96 of 96 views in all four scenes. A constant 0.10
  is 12 to 14 % faster but holds 30 dB on 75, 6, 21 and 96 of 96 views. So a plain constant already beats winner
  220's arm at this floor. Since decision 396 it is the second baseline: the idea passes only if it beats it too.

**Realistic gain of `onion` against `base_t03`** (expectation, not a result): truck 5 to 7 % (its views sit near
0.05 to 0.065), bonsai and garden 6 to 10 %, stump 12 to 16 %. Of that, the cell mask is 0.5 to 2 %; the rest is
the stop level. Against 230's `both`: equal or up to 1 % slower. Against `const_t05`: 0 to 2 % on truck, 2 to 5 %
on bonsai and garden, 7 to 10 % on stump. Hiding low-contribution cells (`contrib_eps` above 0) may add up to
about 1 % (it saves projection and sort, and a little blend). The leg against `base_t03` is likely to pass.
The leg against `const_t05` decides the idea, and truck decides that leg: 0 to 2 % is inside what the 95 % range
and the 1.5 % twin tolerance can hide. I expect a pass on stump, a probable pass on bonsai and garden, an open
result on truck, so a FAIL of the whole gate is a real possibility.

**Cheapest early check (minutes, before any long stage).** Run `truth_truck` and `truth_bonsai` on the calib
views only (48 views, about 1 minute each), then compute offline, no timing:
1. the `L*` histogram: if the median truck `L*` is rung 0, no arm passes on truck and I say so;
   the share of truck views whose `L*` is looser than 0.05 is the whole room against `const_t05`: if under half of
   the views are looser, the median ratio against `const_t05` cannot go below 1 on truck, and I say so;
2. the kept splat share of the layer 0, layer 1 and layer 2 masks against 230's (mask AND box test). Estimated
   saving = frustum share x (1 - kept share of all splats) + (projection + sort share) x (1 - kept share inside the
   frustum) + the level gain read from 220's table. If the mask part is under 1.5 % (the control's tolerance) on
   every scene, I report that the layers and the model cannot be told apart from 230 by time, before the run.
The quick run prints the same numbers for its trimmed scene (indicative only).

**Risks.**
1. No box test behind the mask: one judged view outside what the calib views showed drops below the floor. The
   30 dB floor gives room (base views sit at 37 to 44 dB), and the ring and the route renders are the margin.
2. Layer 0 from 2 or 3 views may never be clean; then it is dropped and layer 1 is the innermost. Reported.
3. 384 rows for a 138 thousand parameter network is thin (one of the owner's four failure sources). Trees are the
   judged fall-back; the network is reported; early stop and weight decay are the only guards.
4. `gbt_cell` at 18 probes over 4096 cells is an estimated 40 ms on a miss (8 % of a truck frame, cold only).
5. `policy230.bin` is built by a copy of 230's policy steps; if 230 changes before the run, the pins stop the flow.
6. About 3.2 hours with 9 timed arms (0.1 over the owner's pick, the cost of the `contrib_eps` choice).
7. A stored rung is the smallest `L*` of a zone, so the arm is tighter than a per-view perfect answer; with the
   second baseline, every extra rung of margin on truck eats the room against `const_t05`.
8. `contrib_eps` is chosen with a view's own mask and the zone's level; the final masks are wider, so it is on the
   safe side, but a judged view can still differ from the calib views. The floor has 0.5 dB of slack only.
9. On record against the idea: 220's text (the parts before the blend do not shrink); learned per-view cut-offs
   (185 failed; 193 and 202 gave curves only); 219's depth cut failed on these scenes; idea 165's pre-check found
   stacked layers worth under 2 %; 230's quick run (0 % hits, decision 0.01 % of the frame).

## 7. Points for the owner: answered

**Owner's answers (decision 396), 2026-11-29.** The plan above is written to them.
1. Gated reading: (a) WARM, cold reported.
2. `const_t05`: (c) a SECOND BASELINE the judged arm must also beat. The gate text of section 1 is the one in
   force; `const_t05` has its own twin; where `const_t05` is itself under 30 dB on a judged view the run says so as
   a validity note and the owner decides.
3. On a miss: (a) the models first with write-back, layer 2 only when they cannot be used.
4. (default, taken by the main session) no per-cell box test in the decision; the renderer's own per-splat test
   stays as in winner 220.
5. (default) 9 timed arms, about 3.1 hours. Note from me: with the second twin, `frustum_t03` moved to the quality
   pass to keep nine; the `contrib_eps` choice of point 6 adds about 0.1 hour (2.C).
6. Mask rule: (b) cells with a small contribution may be hidden too, as long as every view stays at 30 dB or more.
   Rule: `contrib_eps` per scene, the largest value of the grid 0.02, 0.01, 0.005, 0.002, 0 for which every calib
   view holds 30.5 dB with the stop level in force (2.B).
