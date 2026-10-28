// test_example_overlay_layout.cpp -- the per-example overlay collision test.
//
// plan_example_hud_overlay_layout.md Stage 3 Item 2 / HTP row G, extended by
// plan_hud_overlay_rects_single_source.md Stage 3 (ticket
// `hud-overlay-rects-single-source`).
//
// Headless and Raylib-free: it drives the SAME pure overlay functions the example
// views call (via `IStepView::OverlayRects`, see
// `include/nosp/render/example/OverlayLayout.hpp`) over a resolution grid and
// asserts, for all 12 pipeline examples, that every declared overlay rectangle:
//   * lies inside the screen;
//   * intersects no reserved shell region (except `redBanner`, which the shell
//     draws AFTER the view, covering any topBand overlay while a banner shows);
//   * intersects no other overlay rectangle of the same example, EXCEPT its own
//     parent box -- a text rect is inside the box it names by construction;
//   * TEXT: when it names a `parent`, lies entirely inside that parent's rect.
//
// That last check is the one this ticket adds. The E09 "unavailable" panel
// declared a box but drew text far wider than it -- running under the invariant
// column -- and the old test still passed, because it only ever compared box
// geometry and the box itself was fine. `TestSeededE09Overflow` pins the fix by
// showing the same check REJECTS the unfitted string, so the assertion has teeth
// rather than being satisfied by a clamp inside the declaration helper.
//
// Seeded regressions carried by this file:
//   * E02's OLD `{12, 34, 330, 22}` box overlaps the shell's function line,
//     while the new slot-placed box does not;
//   * E02's tour inset must be inside the scene column it is declared in (it used
//     to be declared inset-and-clamped but drawn at the raw column, unclamped);
//   * E12's OLD `left + 200` fixed-offset memory bar lands inside the
//     "mismatches" cell (plan_e12_backend_table_column_layout.md Stage 3), so the
//     old layout FAILS the intra-overlay "no cell intersects a bar" assertion the
//     new column layout passes;
//   * E09's unfitted "unavailable" line must FAIL text containment.

#include "nosp/render/example/HudLayout.hpp"
#include "nosp/render/example/OverlayLayout.hpp"

#include <array>
#include <cmath>
#include <cstdio>
#include <span>
#include <string_view>

using nosp::render::example::CameraRaysOverlayLines;
using nosp::render::example::CameraRaysOverlayRects;
using nosp::render::example::CandidateSweepLines;
using nosp::render::example::CandidateSweepOverlayRects;
using nosp::render::example::CollectionLoopOverlayRects;
using nosp::render::example::CollectionLoopLines;
using nosp::render::example::CompareBackendsLines;
using nosp::render::example::CompareBackendsOverlayRects;
using nosp::render::example::kCompareBackendsOverlayCapacity;
using nosp::render::example::kCompareBackendsOverlayMaxRects;
using nosp::render::example::kExampleOverlayCapacity;
using nosp::render::example::kTrainingReplayOverlayCapacity;
using nosp::render::example::CompareBackendsRow;
using nosp::render::example::ComputeHudLayout;
using nosp::render::example::Contains;
using nosp::render::example::FibonacciOrbitOverlayLines;
using nosp::render::example::FibonacciOrbitOverlayRects;
using nosp::render::example::FitText;
using nosp::render::example::ForcedBuildTraverseLines;
using nosp::render::example::ForcedBuildTraverseOverlayRects;
using nosp::render::example::HudLayout;
using nosp::render::example::InferenceRebuildLines;
using nosp::render::example::InferenceRebuildOverlayRects;
using nosp::render::example::Inset;
using nosp::render::example::InstanceCullingLines;
using nosp::render::example::InstanceCullingOverlayRects;
using nosp::render::example::Intersects;
using nosp::render::example::MeshAssetBadgeLines;
using nosp::render::example::MeshAssetOverlayRects;
using nosp::render::example::NamedRect;
using nosp::render::example::Rect;
using nosp::render::example::SplitGalleryForwardSlideLines;
using nosp::render::example::SplitGalleryOverlayRects;
using nosp::render::example::SplitGalleryRankingLines;
using nosp::render::example::SplitGalleryFamilyOverlayRects;
using nosp::render::example::SplitGalleryFamilyTable;
using nosp::render::example::SplitGalleryFamilyTableLines;
using nosp::render::example::kSplitGalleryFamilyColumns;
using nosp::render::example::kSplitGalleryFamilyRows;
using nosp::render::example::kSplitGalleryOverlayCapacity;
using nosp::render::example::TrainingReplayOverlayRects;
using nosp::render::example::TrainingReplayPanelLines;
using nosp::render::example::TrainingReplayProvenanceLines;

namespace {

int g_failures = 0;
int g_checks = 0;

#define CHECK(cond)                                                                     \
    do {                                                                                \
        ++g_checks;                                                                     \
        if (!(cond)) {                                                                  \
            ++g_failures;                                                               \
            std::fprintf(stderr, "FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond);        \
        }                                                                               \
    } while (0)

bool InsideScreen(const Rect& r, const HudLayout& l) {
    return r.x >= 0.0f && r.y >= 0.0f && r.x + r.w <= l.width && r.y + r.h <= l.height;
}

bool ZeroRect(const Rect& r) {
    return r.w <= 0.0f || r.h <= 0.0f;
}

/// The declared rect named `name`, or nullptr.
const Rect* FindRect(std::span<const NamedRect> rects, std::string_view name) {
    for (const NamedRect& r : rects) {
        if (r.name == name) return &r.rect;
    }
    return nullptr;
}

/// True when some text rect escapes the box it names. The E09 regression is
/// seeded against this exact predicate.
bool AnyTextEscapesBox(std::span<const NamedRect> rects) {
    for (const NamedRect& r : rects) {
        if (r.parent.empty()) continue;
        const Rect* box = FindRect(rects, r.parent);
        if (box == nullptr || !Contains(*box, r.rect)) return true;
    }
    return false;
}

/// Probe size TestGrid declares into: far above any view's capacity, so the
/// count it returns is the TRUE declaration count, not a truncated one.
constexpr std::size_t kGridProbeCapacity = 80;

/// The capacity of the overlay member the shipped VIEW declares into.
std::size_t ViewCapacityFor(std::string_view example) {
    if (example.starts_with("e09")) return kTrainingReplayOverlayCapacity;
    if (example.starts_with("e12")) return kCompareBackendsOverlayCapacity;
    if (example.starts_with("e07")) return kSplitGalleryOverlayCapacity;
    return kExampleOverlayCapacity;
}

/// Check one example's declared overlay set against the layout and itself.
void CheckOverlays(const char* example, std::span<const NamedRect> rects, const HudLayout& l) {
    const std::span<const Rect> reserved = l.Reserved();

    // CAPACITY (example-top-edge-garbled-label): `RectSink` silently drops what
    // does not fit the view's buffer, and the view then draws the dropped text
    // at (0, 0). The probe must not saturate, and the true count must fit.
    CHECK(rects.size() < kGridProbeCapacity);
    if (rects.size() > ViewCapacityFor(example)) {
        ++g_failures;
        std::fprintf(stderr,
                     "FAIL %s: declares %zu overlay rects but its view holds only %zu -- the "
                     "rest would be dropped and drawn at (0,0)\n",
                     example, rects.size(), ViewCapacityFor(example));
    }
    ++g_checks;
    for (std::size_t i = 0; i < rects.size(); ++i) {
        const NamedRect& a = rects[i];
        CHECK(InsideScreen(a.rect, l));

        // No intersection with any reserved rect, except redBanner (index 3): the
        // topBand band the red banner shares; the shell draws the banner over the
        // view, and views draw in topBand only while no banner is showing.
        for (std::size_t ri = 0; ri < reserved.size(); ++ri) {
            if (ri == 3) continue; // redBanner
            const Rect& r = reserved[ri];
            if (ZeroRect(r)) continue;
            if (Intersects(a.rect, r)) {
                ++g_failures;
                std::fprintf(stderr,
                             "FAIL %s: overlay '%s' {%.1f,%.1f,%.1f,%.1f} intersects a "
                             "reserved rect {%.1f,%.1f,%.1f,%.1f} at %gx%g\n",
                             example, a.name.data(), a.rect.x, a.rect.y, a.rect.w, a.rect.h,
                             r.x, r.y, r.w, r.h, static_cast<double>(l.width),
                             static_cast<double>(l.height));
            }
        }

        // TEXT: a declared text rect must stay inside the box it names.
        if (!a.parent.empty()) {
            const Rect* box = FindRect(rects, a.parent);
            if (box == nullptr) {
                ++g_failures;
                std::fprintf(stderr, "FAIL %s: text '%s' names an undeclared box '%.*s'\n",
                             example, a.name.data(), static_cast<int>(a.parent.size()),
                             a.parent.data());
            } else if (!Contains(*box, a.rect)) {
                ++g_failures;
                std::fprintf(stderr,
                             "FAIL %s: TEXT OVERFLOW '%s' {%.1f,%.1f,%.1f,%.1f} escapes its box "
                             "'%.*s' {%.1f,%.1f,%.1f,%.1f} at %gx%g\n",
                             example, a.name.data(), a.rect.x, a.rect.y, a.rect.w, a.rect.h,
                             static_cast<int>(a.parent.size()), a.parent.data(), box->x, box->y,
                             box->w, box->h, static_cast<double>(l.width),
                             static_cast<double>(l.height));
            }
        }

        // No intersection with another overlay of the same example -- except the
        // parent/child pair, which is nested by design.
        for (std::size_t j = i + 1; j < rects.size(); ++j) {
            const NamedRect& b = rects[j];
            if (a.parent == b.name || b.parent == a.name) continue;
            if (Intersects(a.rect, b.rect)) {
                ++g_failures;
                std::fprintf(stderr, "FAIL %s: overlays '%s' and '%s' intersect at %gx%g\n",
                             example, a.name.data(), b.name.data(),
                             static_cast<double>(l.width), static_cast<double>(l.height));
            }
        }
    }
}

// --- fixtures ---------------------------------------------------------------
// The grid drives short, representative strings: a frame in which every line is
// comfortably inside its box. The overflow case is covered by
// TestSeededE09Overflow, which proves the containment check rejects a line the
// view failed to fit.

constexpr std::string_view kLevelShort = "level 'per-pose'  R 1.23  poses 64";

/// Fixed, non-overlapping string storage so several fitted lines can coexist.
struct FitArena {
    std::array<std::array<char, 256>, 12> rows{};
    std::size_t next = 0;
    std::span<char> Take() {
        const std::size_t i = next % rows.size();
        ++next;
        return std::span<char>(rows[i]);
    }
};

constexpr CompareBackendsRow kE12Steps[3][5] = {
    { { "BruteForce", "4286", "0", 0.25f, 0.10f },
      { "UniformGrid", "4286", "0", 0.55f, 0.35f },
      { "Octree", "4286", "0", 0.40f, 0.20f },
      { "BVH", "4286", "0", 0.30f, 0.15f },
      { "NOSPNeural", "4286", "0", 0.45f, 0.22f } },
    { { "BruteForce", "4286", "0", 1.00f, 1.00f },
      { "UniformGrid", "4286", "0", 1.00f, 1.00f },
      { "Octree", "4286", "0", 1.00f, 1.00f },
      { "BVH", "4286", "0", 1.00f, 1.00f },
      { "NOSPNeural", "4286", "0", 1.00f, 1.00f } },
    { { "BruteForce", "4286", "0", 1.00f, 1.00f },
      { "UniformGrid", "4286", "42", 0.62f, 0.44f },
      { "Octree", "4286", "12345", 0.51f, 0.37f },
      { "BVH", "4286", "7", 0.33f, 0.29f },
      { "NOSPNeural", "4286", "0", 0.48f, 0.31f } },
};

constexpr std::string_view kE12Summary = "view 6/11   instances 4968";
constexpr std::string_view kE12Parity = "oracle parity: EXACT";

/// True for the E12 rects the intra-overlay cell/bar assertion governs.
bool IsE12CellOrBar(std::string_view name) {
    return name.starts_with("e12.cell.") || name.starts_with("e12.bar.");
}

CompareBackendsLines E12LinesFixture() {
    return CompareBackendsLines{
        std::array<std::string_view, 5>{ "backend", "visible", "mismatches", "memory",
                                         "mean query" },
        kE12Summary, kE12Parity, "unavailable: comparison-harness"
    };
}

/// The E09 panel lines, `FitText`-ed against the boxes they will be declared in.
///
/// Two passes: the first call publishes the boxes (with empty text), then each
/// line is fitted to ITS OWN declared box width -- exactly what the view does --
/// and the function is called again. Fitting against the declared width rather
/// than a number copied into the test is the point: the test holds no second copy
/// of the geometry.
std::size_t TrainingReplayFitted(bool curveAvailable, bool radarAvailable,
                                 const TrainingReplayPanelLines& curveRaw,
                                 const TrainingReplayPanelLines& radarRaw,
                                 const HudLayout& layout, std::span<NamedRect> out,
                                 FitArena& arena) {
    using nosp::render::example::training_replay_overlay::kCurve;
    using nosp::render::example::training_replay_overlay::kCurveUnavailable;
    using nosp::render::example::training_replay_overlay::kProvenance;
    using nosp::render::example::training_replay_overlay::kRadar;
    using nosp::render::example::training_replay_overlay::kRadarUnavailable;

    const TrainingReplayProvenanceLines prov{ "PROVENANCE MATCH", "chain resolves",
                                              "dataset 0123abcd" };
    std::array<NamedRect, 16> probe{};
    TrainingReplayOverlayRects(curveAvailable, radarAvailable, TrainingReplayPanelLines{},
                               TrainingReplayPanelLines{}, prov, layout, probe);

    const std::string_view curveName = curveAvailable ? kCurve : kCurveUnavailable;
    const std::string_view radarName = radarAvailable ? kRadar : kRadarUnavailable;
    const Rect* cb = FindRect(probe, curveName);
    const Rect* rb = FindRect(probe, radarName);
    if (cb == nullptr || rb == nullptr) return 0;

    TrainingReplayPanelLines curve{};
    const float cw = cb->w - 16.0f;
    curve.title = FitText(curveRaw.title, curveAvailable ? 13 : 14, cw, arena.Take());
    curve.detail = FitText(curveRaw.detail, curveAvailable ? 11 : 12, cw, arena.Take());
    curve.status = FitText(curveRaw.status, curveAvailable ? 11 : 12, cw, arena.Take());

    TrainingReplayPanelLines radar{};
    const float rw = rb->w - 16.0f;
    radar.title = FitText(radarRaw.title, radarAvailable ? 13 : 14, rw, arena.Take());
    radar.detail = FitText(radarRaw.detail, radarAvailable ? 12 : 12, rw, arena.Take());
    radar.status = FitText(radarRaw.status, 12, rw, arena.Take());

    return TrainingReplayOverlayRects(curveAvailable, radarAvailable, curve, radar, prov, layout,
                                      out);
}

void TestGrid() {
    const float widths[] = { 960.0f, 1280.0f, 1600.0f, 1920.0f, 2560.0f };
    const float heights[] = { 540.0f, 720.0f, 900.0f, 1080.0f, 1440.0f };

    std::array<NamedRect, kGridProbeCapacity> out;

    for (const float W : widths) {
        for (const float H : heights) {
            // Panels shown: the reserved rects exist only here, so this is the
            // configuration where an overlay can collide with a shell panel. The
            // slot geometry for both visibility states is covered by test_hud_layout.
            const HudLayout l = ComputeHudLayout(W, H, false);
            const auto spanOf = [&](std::size_t n) {
                return std::span<const NamedRect>(out.data(), n);
            };

            const MeshAssetBadgeLines e01{ "SHA-256 verified", "stage 5/5  hashed",
                                           "sha256 0123abcd", "4968 vertices / 9936 tris",
                                           "radius 1.00" };
            CheckOverlays("e01", spanOf(MeshAssetOverlayRects(e01, l, out)), l);

            const FibonacciOrbitOverlayLines e02{ "unavailable: orbit-sampling",
                                                  "min nearest-neighbour spacing (deg)",
                                                  "iter 12  min 41.2 deg",
                                                  "view from the pink pose", kLevelShort };
            CheckOverlays("e02", spanOf(FibonacciOrbitOverlayRects(0u, e02, l, out)), l);
            // The tour inset only appears at level 2.
            CheckOverlays("e02-tour", spanOf(FibonacciOrbitOverlayRects(2u, e02, l, out)), l);

            const CameraRaysOverlayLines e03{ "8 x 8 = 64 rays", "revealed hits 41",
                                              "hit set == oracle EXACT", "BVH 15 nodes" };
            CheckOverlays("e03", spanOf(CameraRaysOverlayRects(e03, l, out)), l);

            const CandidateSweepLines e04{ "guard rejected: +infinity (below threshold)",
                                           "172/172 scored  best 35719  SAH 36404",
                                           "WINNER 16/16: view-depth  t = 0.715",
                                           "cost 36182 = 0.8% below SAH 36488  (#59)" };
            CheckOverlays("e04", spanOf(CandidateSweepOverlayRects(true, e04, l, out)), l);

            ForcedBuildTraverseLines e05{};
            e05.rows[0] = "sah root plane: axis 0 d=0.5";
            e05.rows[1] = "SAH-root parity: 15/15 nodes";
            e05.rows[2] = "slot contract: 0 violations";
            e05.rows[3] = "build level 2 / 3, revealed 15";
            e05.rows[4] = "walk 120 box + 40 tri tests";
            e05.rows[5] = "real path: BuildDefaultSAH";
            CheckOverlays("e05", spanOf(ForcedBuildTraverseOverlayRects(e05, l, out)), l);
            // The heat panel (2026-10-17): one map (whole view) and three maps
            // (SAH | best | diff). Strings as the view fits them at the narrowest
            // panel: title <= 27 chars at font 12, labels <= 4 chars at font 11.
            e05.heatTitle = "pose 16/16 best: axis X t=";
            e05.heatLegend = "green: best saves  red: costs";
            e05.mapLabels = { "SAH", "best", "diff" };
            for (const std::size_t maps : { std::size_t{ 1 }, std::size_t{ 3 } }) {
                e05.mapCount = maps;
                CheckOverlays(maps == 1 ? "e05-heat1" : "e05-heat3",
                              spanOf(ForcedBuildTraverseOverlayRects(e05, l, out)), l);
            }
            e05.mapCount = 0;

            // E06's dataset table (redesigned 2026-10-17): the progress, result
            // and proof lines are fitted by the view to the panel; the table rows
            // are child boxes. Short fixtures: what fits the narrowest panel.
            CollectionLoopLines e06{};
            e06.progress = "camera 4 of 8, step 3 of 4";
            e06.result = "rays 4096 | SAH cost 41280";
            e06.proof = "records identical: 3 of 3";
            e06.proof2 = "file checksum: pending";
            CheckOverlays("e06", spanOf(CollectionLoopOverlayRects(e06, l, out)), l);
            // E06 cells at 960 px: the longest camera cell and every depth code
            // must fit their columns whole (FitCell keeps 6 px inside each cell).
            {
                const auto g = nosp::render::example::CollectionLoopTable(l);
                if (l.width >= 960.0f) {
                    CHECK(nosp::render::example::TextWidthUpperBound("120/-70", 13) <= g.colW[1] - 6.0f);
                    for (const char* code : { "dep", "axi", "tie", "n/a" }) {
                        CHECK(nosp::render::example::TextWidthUpperBound(code, 13) <= g.colW[6] - 6.0f);
                    }
                }
            }

            // E07 level 2 with as many rows as the view hands in at this layout
            // (the rows that fit the clamped boxes), each as long as the view's.
            static constexpr std::array<std::string_view, 14> kRank14{
                " 1. #172 view-depth t=0.999 99999.9", " 2. #153 axis X     t=0.999 99999.9",
                " 3. #153 axis X     t=0.999 99999.9", " 4. #153 axis X     t=0.999 99999.9",
                " 5. #153 axis X     t=0.999 99999.9", " 6. #153 axis X     t=0.999 99999.9",
                " 7. #153 axis X     t=0.999 99999.9", " 8. #153 axis X     t=0.999 99999.9",
                " 9. #153 axis X     t=0.999 99999.9", "10. #153 axis X     t=0.999 99999.9",
                "11. #153 axis X     t=0.999 99999.9", "12. #153 axis X     t=0.999 99999.9",
                "13. #153 axis X     t=0.999 99999.9", "14. #153 axis X     t=0.999 99999.9",
            };
            static constexpr std::array<std::string_view, 8> kSlide8{
                "slide  1 t=0.999 rejected (+inf)", "slide  2 t=0.999 cost 99999.9",
                "slide  3 t=0.999 cost 99999.9",    "slide  4 t=0.999 cost 99999.9",
                "slide  5 t=0.999 cost 99999.9",    "slide  6 t=0.999 cost 99999.9",
                "slide  7 t=0.999 cost 99999.9",    "slide  8 t=0.999 cost 99999.9",
            };
            const std::size_t rankFit =
                std::min<std::size_t>(14, nosp::render::example::SplitGalleryRowsFit(
                                              nosp::render::example::SplitGalleryRankingBox(l).h));
            const std::size_t slideFit =
                std::min<std::size_t>(8, nosp::render::example::SplitGalleryRowsFit(
                                             nosp::render::example::SplitGalleryForwardSlideBox(l).h));
            const SplitGalleryRankingLines e07r{ "candidates, cheapest first",
                                                 std::span<const std::string_view>(kRank14.data(), rankFit) };
            const SplitGalleryForwardSlideLines e07f{ "view-depth forward slide",
                                                      std::span<const std::string_view>(kSlide8.data(), slideFit) };
            CHECK(rankFit >= 6);
            CHECK(slideFit >= 6);
            CheckOverlays("e07-candidates",
                          spanOf(SplitGalleryOverlayRects(
                              e07r, e07f, "camera 1/16   candidate #1   ',' / '.' scrub", l, out)),
                          l);

            // E07 level 1 (redesigned 2026-10-17): the view fits every line to the
            // panel and every cell to its column, as here -- with the LONGEST
            // strings the view formats, so the narrowest layout is exercised.
            {
                const auto g = SplitGalleryFamilyTable(l);
                static char bufs[8][200];
                static char cellBufs[kSplitGalleryFamilyRows][kSplitGalleryFamilyColumns][48];
                SplitGalleryFamilyTableLines e07{};
                e07.title = FitText("camera 16/16, 70 deg above: which cut is cheapest?", 14, g.textW, bufs[0]);
                e07.legend = FitText("bars = this camera: best plane vs the SAH tree", 12, g.textW, bufs[1]);
                e07.legend2 = FitText("wins, ties, avg = cameras 1..16; colours = planes in 3D", 12, g.textW, bufs[2]);
                const std::array<const char*, kSplitGalleryFamilyColumns> header = {
                    "", "family", "dearer | cheaper", "saving", "wins", "tie", "avg"
                };
                for (std::size_t c = 0; c < kSplitGalleryFamilyColumns; ++c) {
                    e07.header[c] = FitText(header[c], 12, g.colW[c], cellBufs[0][c]);
                }
                const std::array<const char*, kSplitGalleryFamilyColumns> cells = {
                    "", "free_oriented", "", "-12.34%", "16", "2", "+12.3%"
                };
                for (std::size_t r = 0; r < kSplitGalleryFamilyRows; ++r) {
                    for (std::size_t c = 0; c < kSplitGalleryFamilyColumns; ++c) {
                        e07.cells[r][c] = FitText(cells[c], 13, g.colW[c], cellBufs[r][c]);
                    }
                }
                e07.winner = FitText("tie: free_oriented = camera_frame, 12.21 % below SAH", 13, g.textW,
                                     bufs[3]);
                e07.conclusion = FitText("on high_depth_complexity: free_oriented cheapest on 12 of 16 cameras (2 tied)", 13,
                                         g.textW, bufs[4]);
                e07.conclusion2 = FitText("best avg: free_oriented -12.16 %, 2nd camera_frame -10.79 %", 13,
                                          g.textW, bufs[5]);
                CheckOverlays("e07-families",
                              spanOf(SplitGalleryFamilyOverlayRects(
                                  e07, "camera 16/16   5 kinds of cut compared   ']' = this camera's raw candidate list",
                                  l, out)),
                              l);
                // Every column lies inside its row, and the bar keeps a usable width.
                const auto& row = g.rows[0];
                CHECK(g.colX[kSplitGalleryFamilyColumns - 1] + g.colW[kSplitGalleryFamilyColumns - 1] <=
                      row.x + row.w + 0.01f);
                CHECK(g.colW[2] >= nosp::render::example::kSplitGalleryMinBarW ||
                      g.textW < nosp::render::example::kSplitGalleryMinBarW);
                // Every family name fits whole down to 960 px (the column used to
                // ellipsise "free_ori..." there).
                if (l.width >= 960.0f) {
                    for (const char* name : { "axis", "view_depth", "camera_frame", "free_oriented", "pca" }) {
                        CHECK(nosp::render::example::TextWidthUpperBound(name, 13) <= g.colW[1]);
                    }
                    // The avg cell is "%+.1f%%": its longest value is whole in its column.
                    CHECK(nosp::render::example::TextWidthUpperBound("+12.3%", 13) <= g.colW[6]);
                }
            }

            // E08 (redesigned 2026-10-17): every line fitted to the panel and
            // every cell to its column, with the longest strings the view formats.
            for (const std::size_t shellCells : { std::size_t{ 0 }, std::size_t{ 6 } }) {
                const auto g = nosp::render::example::HeadroomAuditPanel(l);
                static char e08Bufs[16][200];
                static char e08Cells[3][4][64];
                nosp::render::example::HeadroomAuditLines e08{};
                e08.title = FitText("camera distance 0.4x: anything to learn?", 15, g.textW, e08Bufs[0]);
                e08.intro = FitText("the same audit on 1000 views taken at 0.4x the usual camera distance", 12,
                                    g.textW, e08Bufs[1]);
                e08.intro2 = FitText("worth training only if it beats SAH AND one fixed split by >= 1%", 12,
                                     g.textW, e08Bufs[2]);
                const std::array<const char*, 4> header = { "", "row", "worse | better than SAH", "vs SAH" };
                for (std::size_t c = 0; c < 4; ++c) e08.header[c] = FitText(header[c], 12, g.colW[c], e08Cells[0][c]);
                for (std::size_t r = 0; r < 4; ++r) {
                    e08.names[r] = FitText("spatial median", 13, g.colW[1], e08Cells[1][r]);
                    e08.descriptions[r] = FitText("one fixed split for all views", 11, g.colW[1], e08Cells[2][r]);
                    e08.values[r] = FitText("-12.34%", 13, g.colW[3], e08Bufs[4 + r]);
                    CHECK(nosp::render::example::TextWidthUpperBound("one fixed split for all views", 11) <=
                              g.colW[1] ||
                          l.width < 960.0f);
                }
                e08.progress = FitText("camera distance (green = worth training there):", 13, g.textW, e08Bufs[8]);
                e08.shellCells = shellCells;
                e08.testSah = FitText("oracle beats SAH by 12.34%  (needs 1.00%)  YES", 13, g.textW, e08Bufs[9]);
                e08.testConst = FitText("oracle beats one fixed split by 12.34%  (needs 1.00%)  YES", 13, g.textW,
                                        e08Bufs[10]);
                e08.verdict = FitText("on bunny_dataset_5000: NOTHING TO LEARN", 14, g.textW, e08Bufs[11]);
                e08.proof = FitText("same numbers as the nosp_headroom_audit tool's CSV: yes (byte-identical)", 12,
                                    g.textW, e08Bufs[12]);
                CheckOverlays(shellCells == 0 ? "e08-views" : "e08-shells",
                              spanOf(nosp::render::example::HeadroomAuditOverlayRects(e08, l, out)), l);
            }

            // E09 -- the real, long "unavailable" strings, fitted to their boxes.
            FitArena arena{};
            const TrainingReplayPanelLines curveRaw{
                "epoch series unavailable for this run",
                "no curve is drawn: the run has no per-epoch metrics rows",
                "run status 'partial', epochs_run 0"
            };
            const TrainingReplayPanelLines radarRaw{
                "held-out predictions unavailable",
                "no predictions are drawn: no exported CSV names this run's checkpoint", "-"
            };
            CheckOverlays("e09-unavailable",
                          spanOf(TrainingReplayFitted(false, false, curveRaw, radarRaw, l, out,
                                                      arena)),
                          l);
            CheckOverlays("e09",
                          spanOf(TrainingReplayFitted(true, true, curveRaw, radarRaw, l, out,
                                                      arena)),
                          l);

            // E10 (timeline redesign 2026-10-17): the longest strings the view
            // formats, fitted to their boxes exactly as the view fits them.
            {
                const auto g = nosp::render::example::InferenceRebuildTimeline(l);
                static char e10Bufs[8][200];
                static char e10Cells[12][48];
                InferenceRebuildLines e10{};
                e10.title = FitText("what the runtime did, frame by frame (36 of 36)", 14, g.textW, e10Bufs[0]);
                e10.legend = FitText("each column = one frame; a filled cell = that step happened", 12, g.textW,
                                     e10Bufs[1]);
                const char* rows[5] = { "camera moved", "from cache", "network asked", "tree rebuilt", "tree kept" };
                for (std::size_t i = 0; i < 5; ++i) {
                    e10.rowLabels[i] = FitText(rows[i], 12, std::max(0.0f, g.labelW - 6.0f), e10Cells[i]);
                    CHECK(nosp::render::example::TextWidthUpperBound(rows[i], 12) <= g.labelW - 6.0f ||
                          l.width < 960.0f);
                }
                const char* phases[6] = { "static", "slow orbit", "fast orbit", "jitter", "revisit", "teleport" };
                for (std::size_t i = 0; i < 6; ++i) {
                    e10.phaseNames[i] = FitText(phases[i], 11, std::max(0.0f, g.cellW * 6.0f - 4.0f), e10Cells[5 + i]);
                }
                e10.plotLabel = FitText("NOSP vs SAH", 12, std::max(0.0f, g.labelW - 6.0f), e10Cells[11]);
                e10.plotLabel2 = FitText("down = cheaper", 11, std::max(0.0f, g.labelW - 6.0f), e10Bufs[4]);
                e10.verdict = FitText("network asked 15, cache 2 -> rebuilt 1, kept 16", 13, g.textW, e10Bufs[2]);
                e10.verdict2 = FitText("answer X @ 0.30-0.36 -> NOSP tree 1.6% dearer than SAH", 13, g.textW,
                                       e10Bufs[3]);
                e10.badge = "bound Model 1: model1_bunny.onnx (dataset 6fd9d151...)";
                CheckOverlays("e10", spanOf(InferenceRebuildOverlayRects(e10, l, out)), l);
            }

            const InstanceCullingLines e11{ "instances 4968   visible 812   culled 4156",
                                            "view 13/23   sub-volume accepted",
                                            "oracle parity (BruteForceIndex): EXACT",
                                            "unavailable: test-scene-generator" };
            CheckOverlays("e11", spanOf(InstanceCullingOverlayRects(true, e11, l, out)), l);

            const CompareBackendsLines e12 = E12LinesFixture();
            CheckOverlays("e12",
                          spanOf(CompareBackendsOverlayRects(true, e12, kE12Steps[1], l, out)), l);
        }
    }
}

/// The seeded regression this ticket exists for.
///
/// `TrainingReplayOverlayRects` measures whatever string it is handed. When the
/// view handed it the RAW, unfitted "unavailable" line -- what the shipped E09 did
/// before this change -- the declared text rect ran far past its panel, under the
/// invariant column, and the old test still passed. The check must reject that; if
/// it accepts it, the containment assertion is vacuous and the defect could return
/// unnoticed.
void TestSeededE09Overflow() {
    const HudLayout l = ComputeHudLayout(1280.0f, 720.0f, false);
    std::array<NamedRect, 32> out{};
    const TrainingReplayProvenanceLines prov{ "PROVENANCE MATCH", "chain resolves",
                                              "dataset 0123abcd" };

    // (a) UNFITTED: the raw strings, passed straight through as the bug did.
    const TrainingReplayPanelLines rawCurve{
        "epoch series unavailable for this run",
        "no curve is drawn: the run has no per-epoch metrics rows, so this panel explains why "
        "and reports the run summary instead of drawing a substitute curve",
        "run status 'partial', epochs_run 0"
    };
    const TrainingReplayPanelLines rawRadar{ "held-out predictions unavailable",
                                             "no predictions are drawn: no exported CSV names "
                                             "this run's checkpoint",
                                             "-" };
    const std::size_t rawN = TrainingReplayOverlayRects(false, false, rawCurve, rawRadar, prov, l,
                                                        out);
    CHECK(rawN > 0);
    CHECK(AnyTextEscapesBox(std::span<const NamedRect>(out.data(), rawN)));

    // (b) FITTED: the same lines through the view's own pipeline. Every text rect
    //     is now inside its box, so the check passes.
    FitArena arena{};
    const std::size_t fitN =
        TrainingReplayFitted(false, false, rawCurve, rawRadar, l, out, arena);
    CHECK(fitN > 0);
    CHECK(!AnyTextEscapesBox(std::span<const NamedRect>(out.data(), fitN)));
}

/// plan_example_hud_overlay_layout.md: the OLD hardcoded E02 box sat on the shell's
/// function line. Kept as the standing regression for that fix.
void TestSeededE02Regression() {
    const HudLayout l = ComputeHudLayout(1280.0f, 720.0f, false);

    const Rect oldBox{ 12.0f, 34.0f, 330.0f, 22.0f };
    CHECK(Intersects(oldBox, l.functionLine));

    std::array<NamedRect, 32> out{};
    const FibonacciOrbitOverlayLines e02{ "unavailable: orbit-sampling",
                                          "min nearest-neighbour spacing (deg)",
                                          "iter 12  min 41.2 deg", "view from the pink pose",
                                          kLevelShort };
    const std::size_t n = FibonacciOrbitOverlayRects(0u, e02, l, out);
    const Rect* box = FindRect(std::span<const NamedRect>(out.data(), n), "e02.unavailable");
    CHECK(box != nullptr);
    if (box != nullptr) {
        CHECK(!Intersects(*box, l.functionLine));
        CHECK(!Intersects(*box, l.statusLine));
    }
}

/// The E02 tour inset: one declared rect, drawn as declared. Since 2026-10-16 it
/// lives in the free column under the invariants panel, OFF the 3D scene: over
/// the scene it covered the current tour pose on 48 of 64 steps. With the side
/// panels hidden it falls back to the scene's bottom-right corner, clear of the
/// spacing graph and the bottom-centre readout band. Keeps 16:9 and a usable size.
void TestE02TourInsetContained() {
    for (const float W : { 960.0f, 1280.0f, 1920.0f }) {
        for (const bool hidden : { false, true }) {
            const HudLayout l = ComputeHudLayout(W, 720.0f, hidden);
            std::array<NamedRect, 32> out{};
            const FibonacciOrbitOverlayLines e02{ "unavailable: orbit-sampling",
                                                  "min nearest-neighbour spacing (deg)",
                                                  "iter 12  min 41.2 deg",
                                                  "view from the pink pose", kLevelShort };
            const std::size_t n = FibonacciOrbitOverlayRects(2u, e02, l, out);
            const std::span<const NamedRect> rects(out.data(), n);
            const Rect* inset = FindRect(rects, "e02.tour-inset");
            CHECK(inset != nullptr);
            if (inset == nullptr) continue;
            CHECK(inset->w >= 240.0f);                         // still a usable picture
            CHECK(std::fabs(inset->h / inset->w - 236.0f / 420.0f) < 0.01f); // the texture's 16:9
            if (!hidden) {
                CHECK(Contains(l.rightBelowInvariants, *inset));
                CHECK(!Intersects(*inset, l.sceneRect)); // never over the orbit
            } else {
                CHECK(Contains(Inset(l.sceneRect, 8.0f), *inset));
                const Rect* graph = FindRect(rects, "e02.spacing-graph");
                CHECK(graph != nullptr && !Intersects(*inset, *graph));
                CHECK(!Intersects(*inset, l.bottomCentre));
            }
        }
    }
}

// Stage 3 Item 1 (plan_e12_backend_table_column_layout.md): intra-overlay
// non-overlap for E12's cells and bars -- no cell may intersect another cell or a
// bar (bars pairwise too), over a grid of 5 widths x 4 backends x 3 steps.
// Failure lines name both rects.
void CheckE12CellBarOverlap(const HudLayout& l, std::span<const CompareBackendsRow> rows,
                            int step) {
    std::array<NamedRect, kCompareBackendsOverlayCapacity> out;
    const CompareBackendsLines lines = E12LinesFixture();
    const std::size_t n = CompareBackendsOverlayRects(false, lines, rows, l, out);
    for (std::size_t i = 0; i < n; ++i) {
        if (!IsE12CellOrBar(out[i].name)) continue;
        CHECK(InsideScreen(out[i].rect, l));
        for (std::size_t j = i + 1; j < n; ++j) {
            if (!IsE12CellOrBar(out[j].name)) continue;
            ++g_checks;
            if (Intersects(out[i].rect, out[j].rect)) {
                ++g_failures;
                std::fprintf(stderr,
                             "FAIL e12 intra-overlay step %d: '%s' {%.1f,%.1f,%.1f,%.1f} "
                             "intersects '%s' {%.1f,%.1f,%.1f,%.1f} at %gx%g\n",
                             step, out[i].name.data(), out[i].rect.x, out[i].rect.y,
                             out[i].rect.w, out[i].rect.h, out[j].name.data(), out[j].rect.x,
                             out[j].rect.y, out[j].rect.w, out[j].rect.h,
                             static_cast<double>(l.width), static_cast<double>(l.height));
            }
        }
    }
}

/// E12's worst case (5 backend rows, badge shown) declares exactly the count
/// the header documents, and the view's buffer holds all of it -- so `kSummary`
/// and `kParity`, the LAST names declared, resolve to real rects.
void TestE12OverlayCapacity() {
    const HudLayout l = ComputeHudLayout(1280.0f, 720.0f, false);
    static_assert(sizeof(kE12Steps[1]) / sizeof(kE12Steps[1][0]) ==
                      nosp::render::example::kCompareBackendsRowCount,
                  "the E12 fixtures must carry one row per model backend");
    std::array<NamedRect, kGridProbeCapacity> probe{};
    const std::size_t n =
        CompareBackendsOverlayRects(true, E12LinesFixture(), kE12Steps[1], l, probe);
    CHECK(n == kCompareBackendsOverlayMaxRects);
    CHECK(FindRect(std::span<const NamedRect>(probe.data(), n), "e12.bar.r4.latency") != nullptr);
    CHECK(kCompareBackendsOverlayMaxRects <= kCompareBackendsOverlayCapacity);

    // Declared into a buffer of the VIEW's size, the summary/parity lines exist.
    std::array<NamedRect, kCompareBackendsOverlayCapacity> view{};
    const std::size_t vn =
        CompareBackendsOverlayRects(true, E12LinesFixture(), kE12Steps[1], l, view);
    const std::span<const NamedRect> declared(view.data(), vn);
    CHECK(FindRect(declared, nosp::render::example::compare_backends_overlay::kSummary) != nullptr);
    CHECK(FindRect(declared, nosp::render::example::compare_backends_overlay::kParity) != nullptr);
    CHECK(FindRect(declared, "e12.bar.r3.latency") != nullptr);
}

void TestE12IntraOverlayCells() {
    const float widths[] = { 960.0f, 1280.0f, 1600.0f, 1920.0f, 2560.0f };
    const float heights[] = { 540.0f, 720.0f, 900.0f, 1080.0f, 1440.0f };
    for (const float W : widths) {
        for (const float H : heights) {
            const HudLayout l = ComputeHudLayout(W, H, false);
            for (int step = 0; step < 3; ++step) {
                CheckE12CellBarOverlap(l, kE12Steps[step], step);
            }
        }
    }
}

void TestSeededE12Regression() {
    // The OLD E12 layout drew each row as ONE formatted text line at `left =
    // slot.x` and placed the memory bar at the fixed offset `left + 200` (and the
    // latency bar at `left + 300`). At 1280x720 the new column layout puts the
    // row-0 "mismatches" cell at [slot.x + 200, slot.x + 300), so the OLD bar lands
    // on the digits.
    //
    // The seeded assertion below IS the new rule evaluated on the old bar: "no cell
    // rect intersects a bar rect". It must report a violation for the old placement
    // (so re-applying the old layout FAILS this test), while the new column-derived
    // bar passes the same rule.
    const HudLayout l = ComputeHudLayout(1280.0f, 720.0f, false);
    const Rect slot = Inset(l.sceneRect, 8.0f);
    std::array<NamedRect, kCompareBackendsOverlayCapacity> out;
    const CompareBackendsLines lines = E12LinesFixture();
    const std::size_t n = CompareBackendsOverlayRects(false, lines, kE12Steps[1], l, out);

    Rect mismatchesCell{};
    Rect memoryBar{};
    Rect latencyBar{};
    for (std::size_t i = 0; i < n; ++i) {
        if (out[i].name == "e12.cell.r0.mismatches") mismatchesCell = out[i].rect;
        if (out[i].name == "e12.bar.r0.memory") memoryBar = out[i].rect;
        if (out[i].name == "e12.bar.r0.latency") latencyBar = out[i].rect;
    }
    CHECK(mismatchesCell.w > 0.0f);
    CHECK(memoryBar.w > 0.0f);
    CHECK(latencyBar.w > 0.0f);

    // Row 0 is drawn at slot.y + 22 (the header band), bar y = row + 1, bar height
    // 11 -- exactly the literals the old code used.
    const float rowY0 = slot.y + 22.0f;
    const Rect oldMemoryBar{ slot.x + 200.0f, rowY0 + 1.0f, 90.0f, 11.0f };
    const Rect oldLatencyBar{ slot.x + 300.0f, rowY0 + 1.0f, 90.0f, 11.0f };

    // OLD layout FAILS the new intra-overlay rule (a cell intersects a bar):
    CHECK(Intersects(oldMemoryBar, mismatchesCell));
    // The old `left + 300` latency bar fails bar-vs-bar in the new layout too:
    CHECK(Intersects(oldLatencyBar, memoryBar));
    // The new column-derived bars pass the same rule:
    CHECK(!Intersects(memoryBar, mismatchesCell));
    CHECK(!Intersects(latencyBar, mismatchesCell));
}

} // namespace

int main() {
    TestGrid();
    TestSeededE09Overflow();
    TestSeededE02Regression();
    TestE02TourInsetContained();
    TestE12OverlayCapacity();
    TestE12IntraOverlayCells();
    TestSeededE12Regression();

    std::printf("example_overlay_layout: %d checks, %d failures\n", g_checks, g_failures);
    return (g_failures == 0) ? 0 : 1;
}
