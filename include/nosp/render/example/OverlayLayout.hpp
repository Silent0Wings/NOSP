#pragma once

// OverlayLayout -- the pure per-example overlay rectangle declarations.
//
// Each example view places its HUD overlays inside the shell's free slots (see
// HudLayout.hpp) and declares, as a pure function of (layout, overlay data), the
// screen rectangle of every overlay it would draw. `IStepView::OverlayRects`
// delegates to these functions, and the collision test calls them directly, so
// the headless check and the on-screen drawing share one geometry function.
//
// ONE SOURCE OF TRUTH (plan_hud_overlay_rects_single_source.md, Golden Rule 1):
// a view no longer recomputes its overlay geometry while drawing. It calls its
// `*OverlayRects` ONCE per frame into a fixed `std::array<NamedRect, N>` member
// and draws from those returned rectangles, looked up by name. The rectangles
// the test checks are therefore the rectangles that are drawn; there is no
// parallel copy left to drift.
//
// TEXT EXTENTS ARE PART OF THE GEOMETRY (Golden Rule 2): every line of overlay
// text is declared as its own `NamedRect` whose `parent` names the box it must
// stay inside, and whose width is the MEASURED extent of the string the view
// actually draws -- `TextExtent` never clamps. A view that forgets to `FitText`
// a too-wide line therefore passes the raw string, the declared rect grows past
// its box, and the containment check in
// `tests/render/examples/test_example_overlay_layout.cpp` fails. Clamping here
// instead would hide exactly the defect this contract exists to catch.
//
// Every function is allocation-free and Raylib-free. The overlay data is passed
// as primitives (pre-formatted text and counts) so the functions need no model
// headers; the view formats each line once, fits it once, and passes the SAME
// `string_view` to both `DrawText` and the function below.
//
// Every fixed-size panel is CLAMPED into its slot (`ClampInto`), and every text
// rect is placed inside its box, so the declared rect never exceeds a free slot
// even at 960x540. Overlays in `topBand` are drawn only while no red banner is
// showing (the shell draws its banner AFTER the view, covering any slip).

#include "nosp/render/example/HudLayout.hpp"

#include <algorithm>
#include <array>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <span>
#include <string_view>

namespace nosp::render::example {

/// Clamp a rectangle so it stays entirely inside `slot` (shrinking it if needed).
[[nodiscard]] inline Rect ClampInto(const Rect& r, const Rect& slot) noexcept {
    Rect c = r;
    if (c.w > slot.w) c.w = slot.w;
    if (c.h > slot.h) c.h = slot.h;
    if (c.x < slot.x) c.x = slot.x;
    if (c.y < slot.y) c.y = slot.y;
    if (c.x + c.w > slot.x + slot.w) c.x = slot.x + slot.w - c.w;
    if (c.y + c.h > slot.y + slot.h) c.y = slot.y + slot.h - c.h;
    return c;
}

/// The usable interior of a slot, inset by `m` px on every side. Views use this
/// (together with `ClampInto`) to draw exactly the rectangle `OverlayRects`
/// declares.
[[nodiscard]] inline Rect Inset(const Rect& slot, float m) noexcept {
    return Rect{ slot.x + m, slot.y + m, std::max(0.0f, slot.w - 2.0f * m),
                 std::max(0.0f, slot.h - 2.0f * m) };
}

/// The screen rectangle one line of overlay text occupies, anchored at its
/// top-left: the MEASURED width of `text` at `fontSize` (Raylib-free upper
/// bound) and a row height of `fontSize + 4`.
///
/// Deliberately NOT clamped to any box: an over-wide line must stay visible to
/// the containment check. `FitText` the line against its box first and pass the
/// fitted string here -- that is what makes the declared rect equal to the
/// drawn one.
[[nodiscard]] inline Rect TextExtent(float x, float y, std::string_view text,
                                     int fontSize) noexcept {
    return Rect{ x, y, TextWidthUpperBound(text, fontSize),
                 static_cast<float>(fontSize) + 4.0f };
}

/// Width of a fixed badge box holding `text` at `fontSize`, clamped to `maxWidth`.
[[nodiscard]] inline float BadgeWidth(std::string_view text, int fontSize,
                                      float maxWidth) noexcept {
    return std::min(TextWidthUpperBound(text, fontSize) + 16.0f, maxWidth);
}

/// Capacity of a view's `std::array<NamedRect, N>` overlay member. `RectSink`
/// DROPS every declaration past the buffer's end, and a view's `Overlay(name)`
/// lookup answers a dropped name with a zero rect -- so an undersized buffer
/// draws that text at (0, 0) instead of failing. test_example_overlay_layout
/// holds every view's worst-case declaration count to the capacity named here
/// (example-top-edge-garbled-label: E12 declared 43 rects into 32).
inline constexpr std::size_t kExampleOverlayCapacity = 32;

/// Per-frame accumulator for one view's declared overlay geometry. Writes into a
/// caller-owned fixed buffer and never allocates, so a view can hold it in a
/// plain `std::array<NamedRect, N>` member filled once per frame.
class RectSink {
public:
    explicit RectSink(std::span<NamedRect> out) noexcept : out_(out) {}

    /// Declare a panel box and return it, so the caller can place text inside it.
    Rect box(std::string_view name, const Rect& r) noexcept {
        Push(name, r, {});
        return r;
    }

    /// Declare one line of overlay text, tagged with the box it must stay inside.
    /// `t` must be the SAME string the view hands to `DrawText` (i.e. the
    /// `FitText` result), or the declared rect will not be the drawn one.
    Rect text(std::string_view name, std::string_view parent, float x, float y,
              std::string_view t, int fontSize) noexcept {
        const Rect r = TextExtent(x, y, t, fontSize);
        Push(name, r, parent);
        return r;
    }

    /// Declare a non-text box nested inside `parent` (e.g. a heat map inside its
    /// panel): it must stay inside the parent, like text.
    Rect child(std::string_view name, std::string_view parent, const Rect& r) noexcept {
        Push(name, r, parent);
        return r;
    }

    /// Declare a line that belongs to no box (free-standing HUD text).
    Rect freeText(std::string_view name, float x, float y, std::string_view t,
                  int fontSize) noexcept {
        const Rect r = TextExtent(x, y, t, fontSize);
        Push(name, r, {});
        return r;
    }

    [[nodiscard]] std::size_t count() const noexcept { return count_; }

private:
    void Push(std::string_view name, const Rect& r, std::string_view parent) noexcept {
        if (count_ < out_.size()) out_[count_++] = NamedRect{ name, r, parent };
    }

    std::span<NamedRect> out_;
    std::size_t count_ = 0;
};

// ---------------------------------------------------------------------------
// E09 -- nosp_ex_training_replay: two panels plus the provenance badge.
// ---------------------------------------------------------------------------
// REFERENCE VIEW. This is the shape every other view follows.
//
// The three text lines of one training-replay panel, passed ALREADY fitted to
// the panel width. The view fits each line once per frame with
// `FitText(line, size, box.w - 16, buf)` and hands the same `string_view` to
// this function and to `DrawText`.
struct TrainingReplayPanelLines {
    std::string_view title{};   ///< headline, font 14
    std::string_view detail{};  ///< one explanatory line, font 12
    std::string_view status{};  ///< one status line, font 12
};

/// The three lines of the provenance badge at the bottom of the scene column.
struct TrainingReplayProvenanceLines {
    std::string_view chain{};   ///< "PROVENANCE <status>   dataset -> run -> ONNX", font 16
    std::string_view reason{};  ///< why the chain resolved or did not, font 12
    std::string_view shas{};    ///< the three truncated hashes, font 11
};

/// Rect names this view declares, in the order they are written.
namespace training_replay_overlay {
inline constexpr std::string_view kCurve = "e09.curve";
inline constexpr std::string_view kCurveUnavailable = "e09.curve-unavailable";
inline constexpr std::string_view kRadar = "e09.radar";
inline constexpr std::string_view kRadarUnavailable = "e09.radar-unavailable";
inline constexpr std::string_view kProvenance = "e09.provenance";
} // namespace training_replay_overlay

/// Capacity of the E09 view's overlay member (and its fitting probe).
inline constexpr std::size_t kTrainingReplayOverlayCapacity = 24;

inline std::size_t TrainingReplayOverlayRects(
    bool curveAvailable, bool radarAvailable, const TrainingReplayPanelLines& curve,
    const TrainingReplayPanelLines& radar, const TrainingReplayProvenanceLines& provenance,
    const HudLayout& layout, std::span<NamedRect> out) noexcept {
    using namespace training_replay_overlay;
    RectSink s{out};

    const float halfW = std::max(10.0f, (layout.sceneRect.w - 24.0f) * 0.5f);
    const float top = layout.sceneRect.y + 8.0f;
    const float badgeH = 62.0f;
    const float panelH = std::max(10.0f, layout.sceneRect.h - badgeH - 24.0f);

    // The "unavailable" panel is 110 px tall and holds three lines at +8, +30 and
    // +50 (font 14, 12, 12). Each is fitted to the panel's own text width, so a
    // long reason ellipsises inside the panel instead of running under the
    // invariant column -- the E09 overflow this plan fixes.
    //
    // The two states reuse the same three strings: when the series IS available,
    // `title` is the graph headline and `detail` / `status` are the max / min axis
    // labels the graph draws at its own rows. Only the lines actually drawn are
    // declared, so no phantom rect is ever checked.
    const Rect curveBox = s.box(
        curveAvailable ? kCurve : kCurveUnavailable,
        Rect{ layout.sceneRect.x + 8.0f, top, halfW, curveAvailable ? panelH : 110.0f });
    if (curveAvailable) {
        // The graph's plot area starts 28 px down and stops 52 px short of the
        // panel foot, so its two range labels sit at +24 and at h - 32.
        s.text("e09.curve.title", kCurve, curveBox.x + 8.0f, curveBox.y + 5.0f, curve.title, 13);
        s.text("e09.curve.max", kCurve, curveBox.x + 4.0f, curveBox.y + 24.0f, curve.detail, 11);
        s.text("e09.curve.min", kCurve, curveBox.x + 4.0f, curveBox.y + curveBox.h - 32.0f,
               curve.status, 11);
    } else {
        s.text("e09.curve.title", kCurveUnavailable, curveBox.x + 8.0f, curveBox.y + 8.0f,
               curve.title, 14);
        s.text("e09.curve.detail", kCurveUnavailable, curveBox.x + 8.0f, curveBox.y + 30.0f,
               curve.detail, 12);
        s.text("e09.curve.status", kCurveUnavailable, curveBox.x + 8.0f, curveBox.y + 50.0f,
               curve.status, 12);
    }

    const Rect radarBox = s.box(
        radarAvailable ? kRadar : kRadarUnavailable,
        Rect{ layout.sceneRect.x + 16.0f + halfW, top, halfW, radarAvailable ? panelH : 110.0f });
    if (radarAvailable) {
        s.text("e09.radar.title", kRadar, radarBox.x + 8.0f, radarBox.y + 5.0f, radar.title, 13);
        s.text("e09.radar.legend", kRadar, radarBox.x + 8.0f, radarBox.y + radarBox.h - 22.0f,
               radar.detail, 12);
    } else {
        s.text("e09.radar.title", kRadarUnavailable, radarBox.x + 8.0f, radarBox.y + 8.0f,
               radar.title, 14);
        s.text("e09.radar.detail", kRadarUnavailable, radarBox.x + 8.0f, radarBox.y + 30.0f,
               radar.detail, 12);
        s.text("e09.radar.status", kRadarUnavailable, radarBox.x + 8.0f, radarBox.y + 50.0f,
               radar.status, 12);
    }

    const Rect badge = s.box(kProvenance,
                             Rect{ layout.sceneRect.x,
                                   layout.sceneRect.y + layout.sceneRect.h - badgeH,
                                   layout.sceneRect.w, badgeH });
    s.text("e09.provenance.chain", kProvenance, badge.x + 10.0f, badge.y + 6.0f,
           provenance.chain, 16);
    s.text("e09.provenance.reason", kProvenance, badge.x + 10.0f, badge.y + 28.0f,
           provenance.reason, 12);
    s.text("e09.provenance.shas", kProvenance, badge.x + 10.0f, badge.y + 44.0f,
           provenance.shas, 11);

    return s.count();
}


// ---------------------------------------------------------------------------
// E01 -- nosp_ex_mesh_asset: the SHA-256 identity badge.
// ---------------------------------------------------------------------------
// The badge box plus its five text lines. Every line is passed ALREADY fitted
// to the badge's inner text width (`box.w - dx - right pad`): the view fits each
// line once per frame into a fixed buffer and hands the SAME `string_view` to
// this function and to `DrawText`, so the declared extent is the drawn one.

/// The five text lines of the SHA-256 identity badge.
struct MeshAssetBadgeLines {
    std::string_view identity{};  ///< "SHA-256 ..." state line, font 15
    std::string_view stage{};     ///< "stage n/5  <stage name>", font 13
    std::string_view hash{};      ///< "sha256 <64 hex chars>", font 12
    std::string_view counts{};    ///< "<v> vertices / <t> triangles  <b> bytes", font 13
    std::string_view radius{};    ///< "radius <r>", font 13
};

/// Rect names this view declares, in the order they are written.
namespace mesh_asset_overlay {
inline constexpr std::string_view kBadge = "e01.badge";
inline constexpr std::string_view kBadgeIdentity = "e01.badge.identity";
inline constexpr std::string_view kBadgeStage = "e01.badge.stage";
inline constexpr std::string_view kBadgeHash = "e01.badge.hash";
inline constexpr std::string_view kBadgeCounts = "e01.badge.counts";
inline constexpr std::string_view kBadgeRadius = "e01.badge.radius";
} // namespace mesh_asset_overlay

/// The badge's natural (pre-clamp) size. Exported because the view must fit its
/// lines to the CLAMPED box width (`min(kMeshAssetBadgeW, slot.w)`) BEFORE the
/// single declaration call below -- `TextExtent` never clamps, and re-deriving
/// the box after the fact would be a second computation of the geometry.
inline constexpr float kMeshAssetBadgeW = 336.0f;
inline constexpr float kMeshAssetBadgeH = 108.0f;

inline std::size_t MeshAssetOverlayRects(const MeshAssetBadgeLines& lines,
                                         const HudLayout& layout,
                                         std::span<NamedRect> out) noexcept {
    using namespace mesh_asset_overlay;
    RectSink s{out};

    // The badge hugs the right edge of the bottom-right slot and is clamped so
    // it can never leave the slot in a narrow window.
    const Rect slot = Inset(layout.bottomRight, 4.0f);
    const Rect badge =
        s.box(kBadge, ClampInto(Rect{ slot.x + slot.w - kMeshAssetBadgeW, slot.y, kMeshAssetBadgeW,
                                      kMeshAssetBadgeH },
                                slot));
    s.text(kBadgeIdentity, kBadge, badge.x + 10.0f, badge.y + 8.0f, lines.identity, 15);
    s.text(kBadgeStage, kBadge, badge.x + 10.0f, badge.y + 30.0f, lines.stage, 13);
    s.text(kBadgeHash, kBadge, badge.x + 10.0f, badge.y + 48.0f, lines.hash, 12);
    s.text(kBadgeCounts, kBadge, badge.x + 10.0f, badge.y + 66.0f, lines.counts, 13);
    s.text(kBadgeRadius, kBadge, badge.x + 10.0f, badge.y + 84.0f, lines.radius, 13);

    return s.count();
}


// ---------------------------------------------------------------------------
// E02 -- nosp_ex_fibonacci_orbit.
// ---------------------------------------------------------------------------
// The "unavailable" banner, the minimum-spacing graph, the level-2 tour inset
// and the bottom-centre level readout. Every text line is passed ALREADY fitted
// to the width of the box it lives in; the view fits each line once per frame
// and hands the SAME `string_view` to this function and to `DrawText`.

/// The text lines of the E02 overlays: one entry per drawn line, each fitted by
/// the view to its box's inner text width (the readout to the slot width).
struct FibonacciOrbitOverlayLines {
    std::string_view unavailable{};   ///< "unavailable: ..." banner line, font 13
    std::string_view spacingTitle{};  ///< spacing-graph headline, font 11
    std::string_view spacingLabel{};  ///< spacing-graph value line, font 11
    std::string_view tourCaption{};   ///< tour-inset caption, font 12
    std::string_view levelReadout{};  ///< level line in the bottom band, font 13
};

/// Rect names this view declares, in the order they are written.
namespace fibonacci_orbit_overlay {
inline constexpr std::string_view kUnavailable = "e02.unavailable";
inline constexpr std::string_view kUnavailableText = "e02.unavailable.text";
inline constexpr std::string_view kSpacingGraph = "e02.spacing-graph";
inline constexpr std::string_view kSpacingTitle = "e02.spacing-graph.title";
inline constexpr std::string_view kSpacingLabel = "e02.spacing-graph.label";
inline constexpr std::string_view kTourInset = "e02.tour-inset";
inline constexpr std::string_view kTourCaption = "e02.tour-inset.caption";
inline constexpr std::string_view kLevelReadout = "e02.level-readout";
} // namespace fibonacci_orbit_overlay

/// Natural (pre-clamp) sizes of the fixed boxes. Exported because the view must
/// fit its lines to the CLAMPED box width (`min(natural, slot.w)`) BEFORE the
/// single declaration call below -- `TextExtent` never clamps, and re-deriving
/// the box after the fact would be a second computation of the geometry.
/// Wide enough for the plain-language message at font 13 (10 px/char upper
/// bound): the old 330 px box cut "unavailable: multi-distance-orbit-sampling"
/// to "unavailable: multi-distance-...", which told the viewer nothing.
inline constexpr float kFibonacciOrbitUnavailableW = 600.0f;
inline constexpr float kFibonacciOrbitUnavailableH = 20.0f;
inline constexpr float kFibonacciOrbitGraphW = 336.0f;
inline constexpr float kFibonacciOrbitGraphH = 66.0f;
/// Largest tour inset (16:9, the inset texture's aspect); it shrinks to fit its slot.
inline constexpr float kFibonacciOrbitTourW = 420.0f;
inline constexpr float kFibonacciOrbitTourH = 236.0f;

/// The level-2 tour inset. It sits in the free column under the invariants
/// panel, NOT over the scene: at the old top-of-scene spot it covered the
/// current tour pose on 48 of 64 steps (measured 2026-10-16), hiding the very
/// camera it shows. With the side panels hidden (TAB) that column has no width,
/// so it moves to the scene's bottom-right corner, clear of the spacing graph
/// (scene top-right) and the level readout (bottom-centre band).
/// Shared by the declaration and the view's caption fitting: one geometry.
[[nodiscard]] inline Rect FibonacciOrbitTourInsetRect(const HudLayout& layout) noexcept {
    const float aspect = kFibonacciOrbitTourH / kFibonacciOrbitTourW;
    if (!layout.panelsHidden && layout.rightBelowInvariants.w > 0.0f) {
        const Rect slot = Inset(layout.rightBelowInvariants, 4.0f);
        const float w = std::max(0.0f, std::min(kFibonacciOrbitTourW, slot.w));
        const float h = std::min(w * aspect, slot.h);
        return Rect{ slot.x + (slot.w - w) * 0.5f, slot.y, w, h };
    }
    const Rect scene = Inset(layout.sceneRect, 8.0f);
    const float w = std::max(0.0f, std::min(kFibonacciOrbitTourW, scene.w));
    const float h = std::min(w * aspect, std::max(0.0f, scene.h - 52.0f));
    // 52 px above the scene's bottom: clear of the bottom-centre readout band.
    return Rect{ scene.x + scene.w - w, scene.y + scene.h - 52.0f - h, w, h };
}

inline std::size_t FibonacciOrbitOverlayRects(std::uint32_t level,
                                              const FibonacciOrbitOverlayLines& lines,
                                              const HudLayout& layout,
                                              std::span<NamedRect> out) noexcept {
    using namespace fibonacci_orbit_overlay;
    RectSink s{out};

    const Rect scene = Inset(layout.sceneRect, 8.0f);

    // The honest "unavailable" banner: fixed 330x20 at the left of the top band
    // (the band is wider than the banner at every supported resolution, so the
    // box needs no clamp). Its line sits at +3, not +4: a font-13 extent is 17 px
    // tall and must end on or above the 20 px box's bottom edge, and the box may
    // not grow past the band's 20 px height (the red banner must be able to
    // cover it).
    const Rect unavailable =
        s.box(kUnavailable, Rect{ layout.topBand.x + 4.0f, layout.topBand.y,
                                  kFibonacciOrbitUnavailableW, kFibonacciOrbitUnavailableH });
    s.text(kUnavailableText, kUnavailable, unavailable.x + 6.0f, unavailable.y + 3.0f,
           lines.unavailable, 13);

    // The minimum-spacing graph, clamped into the inset scene column.
    const Rect graph =
        s.box(kSpacingGraph, ClampInto(Rect{ scene.x + scene.w - kFibonacciOrbitGraphW, scene.y,
                                             kFibonacciOrbitGraphW, kFibonacciOrbitGraphH },
                                       scene));
    s.text(kSpacingTitle, kSpacingGraph, graph.x + 4.0f, graph.y + 3.0f, lines.spacingTitle, 11);
    s.text(kSpacingLabel, kSpacingGraph, graph.x + 4.0f, graph.y + 50.0f, lines.spacingLabel, 11);

    if (level == 2u) {
        // The tour inset (see FibonacciOrbitTourInsetRect). The view draws THIS
        // rect -- one declaration, so drawn and declared cannot drift.
        const Rect tour = s.box(kTourInset, FibonacciOrbitTourInsetRect(layout));
        s.text(kTourCaption, kTourInset, tour.x + 4.0f, tour.y + tour.h - 16.0f,
               lines.tourCaption, 12);
    }

    // The level readout: a free-standing fitted line in the bottom-centre slot.
    // Its input arrives already fitted to `bottomCentre.w - 8`, so its extent
    // stays inside the slot without a parent box.
    s.freeText(kLevelReadout, layout.bottomCentre.x + 4.0f, layout.bottomCentre.y + 4.0f,
               lines.levelReadout, 13);

    return s.count();
}


// ---------------------------------------------------------------------------
// E03 -- nosp_ex_camera_rays: the ray-grid stats panel.
// ---------------------------------------------------------------------------
// The stats panel box plus its four text lines. Every line is passed ALREADY
// fitted to the panel's inner text width; the view fits each line once per
// frame and hands the SAME `string_view` to this function and to `DrawText`.

/// The four text lines of the ray-grid stats panel.
struct CameraRaysOverlayLines {
    std::string_view rays{};   ///< "M x M = ..." grid and reveal count, font 13
    std::string_view hits{};   ///< "revealed hits ..." totals, font 13
    std::string_view parity{}; ///< "hit set == ..." oracle parity, font 13
    std::string_view bvh{};    ///< "BVH ..." node count and cost, font 13
};

/// Rect names this view declares, in the order they are written.
namespace camera_rays_overlay {
inline constexpr std::string_view kOverlay = "e03.overlay";
inline constexpr std::string_view kOverlayRays = "e03.overlay.rays";
inline constexpr std::string_view kOverlayHits = "e03.overlay.hits";
inline constexpr std::string_view kOverlayParity = "e03.overlay.parity";
inline constexpr std::string_view kOverlayBvh = "e03.overlay.bvh";
} // namespace camera_rays_overlay

/// The panel's natural (pre-clamp) size. Exported because the view must fit its
/// lines to the CLAMPED box width (`min(kCameraRaysOverlayW, slot.w)`) BEFORE
/// the single declaration call below -- `TextExtent` never clamps, and
/// re-deriving the box after the fact would be a second computation of the
/// geometry.
inline constexpr float kCameraRaysOverlayW = 470.0f;
/// 78 px tall rather than the natural 68: a font-13 text row is `fontSize + 4`
/// = 17 px, so four rows need a pitch of at least 17. They sit at +5, +22, +39
/// and +56, which is a 17 px pitch -- the last row ends at +73 and a 78 px box
/// leaves the same 5 px margin below it that the first row has above it. The
/// previous +5/+22/+39/+53 put rows 3 and 4 (39..56 and 53..70) on top of each
/// other, and a 72 px box could not have held a correctly pitched last row.
inline constexpr float kCameraRaysOverlayH = 78.0f;

inline std::size_t CameraRaysOverlayRects(const CameraRaysOverlayLines& lines,
                                          const HudLayout& layout,
                                          std::span<NamedRect> out) noexcept {
    using namespace camera_rays_overlay;
    RectSink s{out};

    const Rect slot = Inset(layout.sceneRect, 8.0f);
    const Rect box =
        s.box(kOverlay, ClampInto(Rect{ slot.x, slot.y, kCameraRaysOverlayW, kCameraRaysOverlayH },
                                  slot));
    s.text(kOverlayRays, kOverlay, box.x + 8.0f, box.y + 5.0f, lines.rays, 13);
    s.text(kOverlayHits, kOverlay, box.x + 8.0f, box.y + 22.0f, lines.hits, 13);
    s.text(kOverlayParity, kOverlay, box.x + 8.0f, box.y + 39.0f, lines.parity, 13);
    s.text(kOverlayBvh, kOverlay, box.x + 8.0f, box.y + 56.0f, lines.bvh, 13);

    return s.count();
}

// ---------------------------------------------------------------------------
// E04 -- nosp_ex_candidate_sweep: the guard banner, the cost curve and the
// result panel.
// ---------------------------------------------------------------------------
// E04 draws three overlays: the red degenerate-split-guard banner in the topBand,
// the cost curve in the bottom-right slot with its label on that panel's own top
// row, and the result panel at the top-left of the scene column: the best split so
// far, and once the pose is fully scored, its WINNER (added 2026-10-17 at the
// owner's request: the sweep never said which plane won). (A third, "unavailable: split-family-registry", was removed on
// 2026-10-16: the registry had landed and E04 sweeps its default families.)
// The curve label is DYNAMIC -- it reports the candidate count, the best cost and
// the SAH reference -- so the view formats it into a fixed member buffer and fits
// it exactly like the banner literal: `TextExtent` measures
// whatever string it is handed, so a line that was never fitted would push the
// declared rect out of its own panel.

/// The overlay text of one E04 frame, every line ALREADY fitted to its box.
struct CandidateSweepLines {
    std::string_view banner{};            ///< guard-rejection banner, font 18
    std::string_view curveLabel{};        ///< "k/N scored  best ...", font 12
    std::string_view resultTitle{};       ///< "best so far: ..." / "WINNER ...", font 14
    std::string_view resultDetail{};      ///< cost vs SAH and the candidate index, font 12
};

/// The result panel's natural size (clamped into the scene column): a font-14
/// title at +6 and a font-12 detail at +24 ending at +40, inset 8 px.
inline constexpr float kCandidateSweepResultW = 420.0f;
inline constexpr float kCandidateSweepResultH = 44.0f;

/// The cost curve's x-axis is the candidate index 0..171 in four consecutive
/// family sections; each gets a font-11 label at the top of its section so the
/// viewer can tell which part of the curve is which (added 2026-10-17: the
/// plot never said). The view static_asserts these against the model.
inline constexpr std::size_t kCandidateSweepCandidates = 172;
inline constexpr std::array<std::size_t, 4> kCandidateSweepSectionStart = { 0, 51, 102, 153 };
inline constexpr std::array<std::string_view, 4> kCandidateSweepSectionLabel = { "X", "Y", "Z",
                                                                                 "depth" };
/// Plot inset inside the curve panel's body (DrawCostCurve's x0 = area.x + 4,
/// w = area.w - 8) and the label row height above the body.
inline constexpr float kCandidateSweepPlotInset = 4.0f;
inline constexpr float kCandidateSweepLabelRow = 16.0f;

/// x of candidate `index` on the plot of a curve panel at `curve` (the one
/// mapping DrawCostCurve and the section labels share).
[[nodiscard]] inline float CandidateSweepPlotX(const Rect& curve, std::size_t index) noexcept {
    const float x0 = curve.x + kCandidateSweepPlotInset;
    const float w = std::max(0.0f, curve.w - 2.0f * kCandidateSweepPlotInset);
    return x0 + static_cast<float>(index) / static_cast<float>(kCandidateSweepCandidates - 1) * w;
}

/// Rect names this view declares, in the order they are written.
namespace candidate_sweep_overlay {
inline constexpr std::string_view kGuardBanner = "e04.guard-banner";
inline constexpr std::string_view kGuardBannerText = "e04.guard-banner.text";
inline constexpr std::string_view kCostCurve = "e04.cost-curve";
inline constexpr std::string_view kCostCurveLabel = "e04.cost-curve.label";
inline constexpr std::string_view kResult = "e04.result";
inline constexpr std::string_view kResultTitle = "e04.result.title";
inline constexpr std::string_view kResultDetail = "e04.result.detail";
inline constexpr std::array<std::string_view, 4> kCurveSection = {
    "e04.cost-curve.section.x", "e04.cost-curve.section.y", "e04.cost-curve.section.z",
    "e04.cost-curve.section.depth"
};
} // namespace candidate_sweep_overlay

/// Declare every E04 overlay rect for the current model state. `guardRejected` is
/// the production guard's verdict on the CURRENT candidate; the banner exists
/// exactly while that verdict is "rejected", which is also the only state in
/// which the view draws it.
inline std::size_t CandidateSweepOverlayRects(bool guardRejected,
                                              const CandidateSweepLines& lines,
                                              const HudLayout& layout,
                                              std::span<NamedRect> out) noexcept {
    using namespace candidate_sweep_overlay;
    RectSink s{out};

    if (guardRejected) {
        // The banner has no panel of its own: it borrows the topBand, which the
        // shell keeps for the red invariant banner and which a view may use only
        // while no banner is showing. Its box is therefore the banner ROW itself
        // -- 22 px, a font-18 text row as `TextExtent` measures it, i.e. 2 px
        // taller than the 20 px band, so the box is the row and the text fills it
        // edge to edge. The band's 4 px x-inset keeps the banner off the shell
        // chrome that shares the band.
        const Rect banner =
            s.box(kGuardBanner, Rect{ layout.topBand.x + 4.0f, layout.topBand.y,
                                      std::max(0.0f, layout.topBand.w - 8.0f), 22.0f });
        s.text(kGuardBannerText, kGuardBanner, banner.x, banner.y, lines.banner, 18);
    }

    const Rect br = Inset(layout.bottomRight, 4.0f);
    // The cost curve panel: 420x166, clamped into the bottom-right slot. Its top
    // 16 px are the label row and the body below them is the plotted area (the
    // view's kCurveLabelRow), so the label sits directly above the plot origin it
    // describes -- the old drawing's `area.y - 16` written as a declared rect.
    const Rect curve =
        s.box(kCostCurve, ClampInto(Rect{ br.x + br.w - 420.0f, br.y, 420.0f, 166.0f }, br));
    s.text(kCostCurveLabel, kCostCurve, curve.x, curve.y, lines.curveLabel, 12);
    for (std::size_t i = 0; i < kCandidateSweepSectionStart.size(); ++i) {
        s.text(kCurveSection[i], kCostCurve,
               CandidateSweepPlotX(curve, kCandidateSweepSectionStart[i]) + 2.0f,
               curve.y + kCandidateSweepLabelRow + 3.0f, kCandidateSweepSectionLabel[i], 11);
    }

    const Rect scene = Inset(layout.sceneRect, 8.0f);
    const Rect result = s.box(kResult, ClampInto(Rect{ scene.x, scene.y, kCandidateSweepResultW,
                                                       kCandidateSweepResultH },
                                                 scene));
    s.text(kResultTitle, kResult, result.x + 8.0f, result.y + 6.0f, lines.resultTitle, 14);
    s.text(kResultDetail, kResult, result.x + 8.0f, result.y + 24.0f, lines.resultDetail, 12);

    return s.count();
}

// ---------------------------------------------------------------------------
// E05 -- nosp_ex_forced_build_and_traverse: the status panel and the heat maps.
// ---------------------------------------------------------------------------
// The status panel: six fixed rows whose CONTENT follows the level (whole view,
// SAH vs best, walk, build). Every row is fitted to the panel width before its
// rect is declared, and the panel draws the fitted string at the declared rect.
//
// The heat panel (levels "whole-view" and "sah-vs-best", added 2026-10-17): the
// camera's 64 x 64 ray grid drawn as an image, each cell coloured by that ray's
// traversal cost. One map at the whole-view level; three (SAH | best plane |
// difference) at sah-vs-best. It sits in the free column under the invariants
// panel, or with the side panels hidden in the right half of the scene (the
// status panel is bottom-left). Maps and their labels are declared as children
// of the panel, so the collision test treats them as nested by design.

/// How many status rows the panel shows (the view formats exactly this many).
inline constexpr std::size_t kForcedBuildTraverseRowCount = 6;
/// Most heat maps the panel shows (sah-vs-best: SAH | best | difference).
inline constexpr std::size_t kForcedBuildTraverseMapCount = 3;

/// The text of one E05 frame, every line ALREADY fitted to its box.
struct ForcedBuildTraverseLines {
    std::array<std::string_view, kForcedBuildTraverseRowCount> rows{};
    std::string_view heatTitle{};  ///< font 12, fitted to the heat panel
    std::string_view heatLegend{}; ///< font 11, fitted to the heat panel
    std::array<std::string_view, kForcedBuildTraverseMapCount> mapLabels{}; ///< font 11, fitted to a map
    std::size_t mapCount = 0; ///< 0 = no heat panel, 1 = whole view, 3 = SAH | best | difference
};

/// Rect names this view declares, in the order they are written.
namespace forced_build_traverse_overlay {
inline constexpr std::string_view kStatus = "e05.status";
/// One name per row, in draw order (row 0 is the top row). Generic: the content
/// of a row depends on the level.
inline constexpr std::string_view kRowNames[kForcedBuildTraverseRowCount] = {
    "e05.status.row0", "e05.status.row1", "e05.status.row2",
    "e05.status.row3", "e05.status.row4", "e05.status.row5",
};
inline constexpr std::string_view kHeat = "e05.heat";
inline constexpr std::string_view kHeatTitle = "e05.heat.title";
inline constexpr std::string_view kHeatLegend = "e05.heat.legend";
inline constexpr std::string_view kMaps[kForcedBuildTraverseMapCount] = {
    "e05.heat.map0", "e05.heat.map1", "e05.heat.map2"
};
inline constexpr std::string_view kMapLabels[kForcedBuildTraverseMapCount] = {
    "e05.heat.label0", "e05.heat.label1", "e05.heat.label2"
};
} // namespace forced_build_traverse_overlay

/// Where the heat panel and its parts go: ONE function for the declaration and
/// for the view's drawing and text fitting.
struct ForcedBuildTraverseHeatGeometry {
    Rect panel{};
    std::array<Rect, kForcedBuildTraverseMapCount> maps{};
    float titleY = 0.0f;
    float labelY = 0.0f;
    float legendY = 0.0f;
    float textX = 0.0f;
    float textW = 0.0f; ///< width a panel-wide line is fitted to
    std::size_t mapCount = 0;
};

[[nodiscard]] inline ForcedBuildTraverseHeatGeometry ForcedBuildTraverseHeat(
    const HudLayout& layout, std::size_t mapCount) noexcept {
    ForcedBuildTraverseHeatGeometry g{};
    g.mapCount = std::min(mapCount, kForcedBuildTraverseMapCount);
    if (g.mapCount == 0) return g;

    Rect slot{};
    if (!layout.panelsHidden && layout.rightBelowInvariants.w > 0.0f) {
        slot = Inset(layout.rightBelowInvariants, 4.0f);
    } else {
        const Rect scene = Inset(layout.sceneRect, 8.0f);
        const float w = std::min(340.0f, scene.w * 0.5f);
        slot = Rect{ scene.x + scene.w - w, scene.y, w, std::max(0.0f, scene.h - 52.0f) };
    }

    constexpr float kPad = 6.0f;
    constexpr float kTitle = 16.0f;  // font 12 + 4
    constexpr float kLabel = 16.0f;  // font 11 + 4, plus 1 px
    constexpr float kLegend = 16.0f; // font 11 + 4, plus 1 px
    constexpr float kGap = 6.0f;
    const float labelRow = (g.mapCount > 1) ? kLabel : 0.0f;
    const float innerW = std::max(0.0f, slot.w - 2.0f * kPad);
    const float n = static_cast<float>(g.mapCount);
    float side = std::floor((innerW - kGap * (n - 1.0f)) / n);
    if (g.mapCount == 1) side = std::min(side, 192.0f);
    side = std::min(side, slot.h - (2.0f * kPad + kTitle + labelRow + 4.0f + kLegend));
    side = std::max(0.0f, side);

    g.panel = Rect{ slot.x, slot.y, slot.w,
                    2.0f * kPad + kTitle + labelRow + side + 4.0f + kLegend };
    g.textX = g.panel.x + kPad;
    g.textW = innerW;
    g.titleY = g.panel.y + kPad;
    g.labelY = g.titleY + kTitle;
    const float mapsY = g.labelY + labelRow;
    for (std::size_t i = 0; i < g.mapCount; ++i) {
        g.maps[i] = Rect{ g.panel.x + kPad + static_cast<float>(i) * (side + kGap), mapsY, side,
                          side };
    }
    g.legendY = mapsY + side + 4.0f;
    return g;
}

/// Declare the E05 overlays: the status panel with its six rows (bottom of the
/// scene column, above the bottom-centre band: at the top it covered the
/// bunny's head, where the walk ray hits) and, when `lines.mapCount > 0`, the
/// heat panel with its title, legend, maps and map labels.
inline std::size_t ForcedBuildTraverseOverlayRects(const ForcedBuildTraverseLines& lines,
                                                   const HudLayout& layout,
                                                   std::span<NamedRect> out) noexcept {
    using namespace forced_build_traverse_overlay;
    RectSink s{out};

    const Rect scene = Inset(layout.sceneRect, 8.0f);
    const float top = layout.bottomCentre.y - 4.0f - 138.0f;
    const Rect status = s.box(kStatus, ClampInto(Rect{ scene.x, top, 470.0f, 138.0f }, scene));
    for (std::size_t i = 0; i < kForcedBuildTraverseRowCount; ++i) {
        s.text(kRowNames[i], kStatus, status.x + 10.0f,
               status.y + 8.0f + 18.0f * static_cast<float>(i), lines.rows[i], 14);
    }

    const ForcedBuildTraverseHeatGeometry g = ForcedBuildTraverseHeat(layout, lines.mapCount);
    if (g.mapCount > 0) {
        s.box(kHeat, g.panel);
        s.text(kHeatTitle, kHeat, g.textX, g.titleY, lines.heatTitle, 12);
        for (std::size_t i = 0; i < g.mapCount; ++i) {
            s.child(kMaps[i], kHeat, g.maps[i]);
            if (g.mapCount > 1) {
                s.text(kMapLabels[i], kHeat, g.maps[i].x, g.labelY, lines.mapLabels[i], 11);
            }
        }
        s.text(kHeatLegend, kHeat, g.textX, g.legendY, lines.heatLegend, 11);
    }

    return s.count();
}

// ---------------------------------------------------------------------------
// E06 -- nosp_ex_collection_loop: the dataset table (redesigned 2026-10-17).
// ---------------------------------------------------------------------------
// The owner found the old view ("a record panel of hex CRCs and a strip of
// numbered squares") unreadable. It is now ONE panel at the bottom of the scene
// column that reads top to bottom:
//   * a progress line in words ("pose 4/8, step 3 of 4: score the planes");
//   * a results line (rays | SAH | valid planes | record);
//   * the DATASET TABLE: a header and one row per pose, filled in as each
//     record is written -- columns # | camera | SAH | best plane | best |
//     saving | depth | file (depth: does the view-depth family beat the axis
//     plane for this camera: dep / axi / tie / n/a);
//   * two proof lines in plain words (records identical to the collector's
//     file; dataset checksum complete and matching).
// Each table row is declared as ONE child box of the panel; the view draws the
// cells inside it at the fixed column offsets below (every cell fitted to its
// column), so the declaration stays small (14 rects).

inline constexpr std::size_t kCollectionLoopTableRows = 8;
inline constexpr std::size_t kCollectionLoopColumns = 8;
/// Column widths in characters at font 13 (10 px/char upper bound):
/// # | camera | SAH | best plane | best | saving | depth | file. The camera cell
/// is "az/el" as "120/-70" (7 chars). The depth cell is a 3-char code: dep
/// (view-depth beats the axis plane), axi (axis is cheaper), tie, n/a.
inline constexpr std::array<int, kCollectionLoopColumns> kCollectionLoopColumnChars = {
    3, 13, 7, 13, 7, 7, 6, 6
};

/// The text of one E06 frame, every line and cell ALREADY fitted.
struct CollectionLoopLines {
    std::string_view progress{}; ///< font 14
    std::string_view result{};   ///< font 13
    std::array<std::string_view, kCollectionLoopColumns> header{};
    std::array<std::array<std::string_view, kCollectionLoopColumns>, kCollectionLoopTableRows>
        cells{};
    std::string_view proof{};  ///< font 13
    std::string_view proof2{}; ///< font 13
};

namespace collection_loop_overlay {
inline constexpr std::string_view kPanel = "e06.panel";
inline constexpr std::string_view kProgress = "e06.progress";
inline constexpr std::string_view kResult = "e06.result";
inline constexpr std::string_view kHeader = "e06.table.header";
inline constexpr std::string_view kRowNames[kCollectionLoopTableRows] = {
    "e06.table.row0", "e06.table.row1", "e06.table.row2", "e06.table.row3",
    "e06.table.row4", "e06.table.row5", "e06.table.row6", "e06.table.row7",
};
inline constexpr std::string_view kProof = "e06.proof";
inline constexpr std::string_view kProof2 = "e06.proof2";
} // namespace collection_loop_overlay

/// Where every part of the E06 panel goes: ONE function for the declaration and
/// for the view's drawing and fitting.
struct CollectionLoopGeometry {
    Rect panel{};
    float textX = 0.0f;
    float textW = 0.0f;
    float progressY = 0.0f;
    float resultY = 0.0f;
    Rect header{};
    std::array<Rect, kCollectionLoopTableRows> rows{};
    std::array<float, kCollectionLoopColumns> colX{}; ///< absolute x of each column
    std::array<float, kCollectionLoopColumns> colW{};
    float proofY = 0.0f;
    float proof2Y = 0.0f;
};

[[nodiscard]] inline CollectionLoopGeometry CollectionLoopTable(const HudLayout& layout) noexcept {
    constexpr float kRow = 18.0f;
    constexpr float kPad = 10.0f;
    CollectionLoopGeometry g{};
    const Rect scene = Inset(layout.sceneRect, 8.0f);
    const float tableChars = [] {
        int n = 0;
        for (const int c : kCollectionLoopColumnChars) n += c;
        return static_cast<float>(n);
    }();
    const float w = std::min(scene.w, tableChars * 10.0f + 2.0f * kPad);
    const float h = 8.0f + kRow /*progress*/ + kRow /*result*/ + 6.0f + kRow /*header*/ +
                    kRow * static_cast<float>(kCollectionLoopTableRows) + 6.0f + kRow + kRow + 8.0f;
    g.panel = ClampInto(Rect{ scene.x, scene.y + scene.h - h, w, h }, scene);
    g.textX = g.panel.x + kPad;
    g.textW = std::max(0.0f, g.panel.w - 2.0f * kPad);
    g.progressY = g.panel.y + 8.0f;
    g.resultY = g.progressY + kRow;
    const float headerY = g.resultY + kRow + 6.0f;
    // Columns shrink together when the panel is narrower than the table.
    const float scale = std::min(1.0f, g.textW / (tableChars * 10.0f));
    float x = g.textX;
    for (std::size_t c = 0; c < kCollectionLoopColumns; ++c) {
        g.colX[c] = x;
        g.colW[c] = static_cast<float>(kCollectionLoopColumnChars[c]) * 10.0f * scale;
        x += g.colW[c];
    }
    const float rowW = x - g.textX;
    g.header = Rect{ g.textX, headerY, rowW, kRow };
    for (std::size_t r = 0; r < kCollectionLoopTableRows; ++r) {
        g.rows[r] = Rect{ g.textX, headerY + kRow * static_cast<float>(r + 1), rowW, kRow };
    }
    g.proofY = headerY + kRow * static_cast<float>(kCollectionLoopTableRows + 1) + 6.0f;
    g.proof2Y = g.proofY + kRow;
    return g;
}

inline std::size_t CollectionLoopOverlayRects(const CollectionLoopLines& lines,
                                              const HudLayout& layout,
                                              std::span<NamedRect> out) noexcept {
    using namespace collection_loop_overlay;
    RectSink s{out};
    const CollectionLoopGeometry g = CollectionLoopTable(layout);
    s.box(kPanel, g.panel);
    s.text(kProgress, kPanel, g.textX, g.progressY, lines.progress, 14);
    s.text(kResult, kPanel, g.textX, g.resultY, lines.result, 13);
    s.child(kHeader, kPanel, g.header);
    for (std::size_t r = 0; r < kCollectionLoopTableRows; ++r) {
        s.child(kRowNames[r], kPanel, g.rows[r]);
    }
    s.text(kProof, kPanel, g.textX, g.proofY, lines.proof, 13);
    s.text(kProof2, kPanel, g.textX, g.proof2Y, lines.proof2, 13);
    return s.count();
}

// ---------------------------------------------------------------------------
// E07 -- nosp_ex_split_gallery: the family table, ranking bar, forward-slide.
// ---------------------------------------------------------------------------
// Level 1 "families" (redesigned 2026-10-17). The owner found the old gallery
// unreadable ("no graph or anything to draw a conclusion from"). It is now ONE
// panel at the bottom of the scene column that reads top to bottom:
//   * a title in words ("camera 3 of 16: which kind of cut is cheapest?") and
//     two lines saying what the bars and the columns mean;
//   * the FAMILY TABLE: a header and one row per family -- colour swatch (the
//     same colour as that family's plane in the 3D view) | family | a bar of
//     this camera's saving vs the SAH tree (zero line in the middle: right =
//     cheaper, left = dearer) | saving | wins so far | ties so far | average
//     saving so far;
//   * the winner of this camera in one sentence, and the running conclusion
//     (on the last camera: the verdict over all 16).
// Each table row is ONE child box of the panel; the view draws the cells
// inside it at the column offsets below (every text cell fitted to its column).
//
// Level 2 "candidates": the per-camera candidate ranking and the view-depth
// forward slide, side by side in the bottom-right slot, plus the footer.
//
// ROW PITCH: a font-12 text row is `fontSize + 4` = 16 px tall, so the 15 px
// pitch these panels used put every consecutive pair of rows on top of each
// other, and ran the first row through the 17 px font-13 title row above it.
// The rows now sit at +22 + 18 * i -- an 18 px pitch, 2 px of clear space
// between rows -- and the title keeps the top 17 px (+4 .. +21) to itself.

inline constexpr std::size_t kSplitGalleryFamilyRows = 5;
/// Family-table columns: swatch | family | bar | saving | wins | ties | avg.
inline constexpr std::size_t kSplitGalleryFamilyColumns = 7;
inline constexpr std::size_t kSplitGalleryBarColumn = 2;
/// Natural column widths in px (text at font 13, 10 px/char upper bound):
/// "free_oriented" = 130, saving "-12.34%" = 70, avg "+12.3%" = 60 (one decimal:
/// the avg cell is "%+.1f%%"), "16" and the "wins" header in a 40 px column,
/// the "tie" column 30 px, the swatch 14 px (it draws 12 px).
/// The bar column takes what is left of the panel, at least
/// `kSplitGalleryMinBarW`; when even that does not fit, the text columns shrink
/// together (their text is fitted to the shrunk width, never drawn past it).
/// The fixed columns sum to 344 px, so with the 40 px bar the table needs 384
/// px -- within the text width at 960x540, the narrowest window (388 px): every
/// family name fits there, and the bar is 44 px wide at that size.
inline constexpr std::array<float, kSplitGalleryFamilyColumns> kSplitGalleryFamilyColumnW = {
    14.0f, 130.0f, 0.0f, 70.0f, 40.0f, 30.0f, 60.0f
};
inline constexpr float kSplitGalleryMinBarW = 40.0f;
inline constexpr float kSplitGalleryNaturalBarW = 220.0f;

/// The text of one level-1 frame, every line and cell ALREADY fitted (the bar
/// and swatch columns hold no text).
struct SplitGalleryFamilyTableLines {
    std::string_view title{};      ///< font 14
    std::string_view legend{};     ///< font 12: what a bar means
    std::string_view legend2{};    ///< font 12: what wins / avg mean
    std::array<std::string_view, kSplitGalleryFamilyColumns> header{}; ///< font 12
    std::array<std::array<std::string_view, kSplitGalleryFamilyColumns>, kSplitGalleryFamilyRows>
        cells{};                   ///< font 13
    std::string_view winner{};     ///< font 13
    std::string_view conclusion{}; ///< font 13
    std::string_view conclusion2{};///< font 13
};

/// Where every part of the level-1 panel goes: ONE function for the
/// declaration and for the view's drawing and fitting.
struct SplitGalleryFamilyGeometry {
    Rect panel{};
    float textX = 0.0f;
    float textW = 0.0f;
    float titleY = 0.0f;
    float legendY = 0.0f;
    float legend2Y = 0.0f;
    Rect header{};
    std::array<Rect, kSplitGalleryFamilyRows> rows{};
    std::array<float, kSplitGalleryFamilyColumns> colX{}; ///< absolute x of each column
    std::array<float, kSplitGalleryFamilyColumns> colW{};
    float winnerY = 0.0f;
    float conclusionY = 0.0f;
    float conclusion2Y = 0.0f;
};

[[nodiscard]] inline SplitGalleryFamilyGeometry SplitGalleryFamilyTable(const HudLayout& layout) noexcept {
    constexpr float kPad = 10.0f;
    constexpr float kLine = 18.0f;
    constexpr float kRow = 20.0f;
    SplitGalleryFamilyGeometry g{};
    const Rect scene = Inset(layout.sceneRect, 8.0f);
    float fixedW = 0.0f;
    for (const float c : kSplitGalleryFamilyColumnW) fixedW += c;
    const float w = std::min(scene.w, fixedW + kSplitGalleryNaturalBarW + 2.0f * kPad);
    const float h = 8.0f + 20.0f /*title*/ + 16.0f + 16.0f /*legends*/ + 6.0f + kLine /*header*/ +
                    kRow * static_cast<float>(kSplitGalleryFamilyRows) + 6.0f + kLine * 3.0f + 8.0f;
    g.panel = ClampInto(Rect{ scene.x, scene.y + scene.h - h, w, h }, scene);
    g.textX = g.panel.x + kPad;
    g.textW = std::max(0.0f, g.panel.w - 2.0f * kPad);
    g.titleY = g.panel.y + 8.0f;
    g.legendY = g.titleY + 20.0f;
    g.legend2Y = g.legendY + 16.0f;
    const float headerY = g.legend2Y + 16.0f + 6.0f;
    // The bar takes the slack; below its minimum the text columns shrink.
    const float barW = std::max(kSplitGalleryMinBarW, g.textW - fixedW);
    const float scale = (fixedW > 0.0f) ? std::clamp((g.textW - barW) / fixedW, 0.0f, 1.0f) : 1.0f;
    float x = g.textX;
    for (std::size_t c = 0; c < kSplitGalleryFamilyColumns; ++c) {
        g.colX[c] = x;
        g.colW[c] = (c == kSplitGalleryBarColumn) ? std::min(barW, g.textW)
                                                  : kSplitGalleryFamilyColumnW[c] * scale;
        x += g.colW[c];
    }
    const float rowW = std::min(x - g.textX, g.textW);
    g.header = Rect{ g.textX, headerY, rowW, kLine };
    for (std::size_t r = 0; r < kSplitGalleryFamilyRows; ++r) {
        g.rows[r] = Rect{ g.textX, headerY + kLine + kRow * static_cast<float>(r), rowW, kRow };
    }
    g.winnerY = headerY + kLine + kRow * static_cast<float>(kSplitGalleryFamilyRows) + 6.0f;
    g.conclusionY = g.winnerY + kLine;
    g.conclusion2Y = g.conclusionY + kLine;
    return g;
}

/// Maximum rows the ranking panel can show (the model has 14 candidates).
inline constexpr std::size_t kSplitGalleryMaxRankingRows = 14;
/// Maximum rows the forward-slide panel can show (the model has 8 depth slides).
inline constexpr std::size_t kSplitGalleryMaxDepthRows = 8;

/// Y offset of the first row inside a panel: below the title's own 17 px row.
inline constexpr float kSplitGalleryFirstRowY = 22.0f;
/// Vertical pitch of one panel row: a 16 px text row plus 2 px of clear space.
inline constexpr float kSplitGalleryRowPitch = 18.0f;

/// The ranking panel's natural (pre-clamp) size. Its width has to hold the
/// panel's own title, which the view draws at +8: "candidate ranking (cost,
/// ascending)" is 350 px at font 13, so 358 px contain it exactly where a
/// 322 px box let the drawn headline run 36 px past the panel it belongs to at
/// EVERY resolution. The height holds all 14 candidate rows at the 18 px pitch:
/// 22 + 14 * 18 = 274.
inline constexpr float kSplitGalleryRankingW = 358.0f;
inline constexpr float kSplitGalleryRankingH = 280.0f;

/// The forward-slide panel's natural size. The view fits every row it draws to
/// 306 px (`322 - 16`), so 314 px is the narrowest box that can contain them,
/// and the height holds all 8 depth rows: 22 + 8 * 18 = 166.
inline constexpr float kSplitGalleryForwardSlideW = 314.0f;
inline constexpr float kSplitGalleryForwardSlideH = 166.0f;

/// The margin between the two panels and the bottom-right slot's edges. 2 px
/// rather than 4: the two panels need 358 + 314 = 672 px together, and at the
/// narrowest supported resolution (960x540, where the slot is 676 px wide) a
/// 4 px margin leaves only 668. At every wider window the margin is just a
/// margin; here it is what makes both panels fit their own content.
inline constexpr float kSplitGallerySideMargin = 2.0f;

/// The level-2 panels' boxes, ONE definition for the declaration and the view:
/// both clamped into the bottom-right slot (ranking on the right, forward
/// slide on the left).
[[nodiscard]] inline Rect SplitGalleryRankingBox(const HudLayout& layout) noexcept {
    const Rect br = Inset(layout.bottomRight, kSplitGallerySideMargin);
    return ClampInto(Rect{ br.x + br.w - kSplitGalleryRankingW, br.y, kSplitGalleryRankingW,
                           kSplitGalleryRankingH },
                     br);
}
[[nodiscard]] inline Rect SplitGalleryForwardSlideBox(const HudLayout& layout) noexcept {
    const Rect br = Inset(layout.bottomRight, kSplitGallerySideMargin);
    return ClampInto(Rect{ br.x, br.y, kSplitGalleryForwardSlideW, kSplitGalleryForwardSlideH }, br);
}

/// Rows (16 px tall at the 18 px pitch, the first at +22) that fit a panel box
/// of height `boxH`. The ranking box is clamped to its slot, which at 1280x720
/// is 247 px tall: 12 rows, not 14 -- the view used to draw all 14 and ran the
/// last two over the key-hint bar.
[[nodiscard]] inline std::size_t SplitGalleryRowsFit(float boxH) noexcept {
    const float firstBottom = kSplitGalleryFirstRowY + 16.0f;
    if (boxH < firstBottom) return 0;
    return static_cast<std::size_t>((boxH - firstBottom) / kSplitGalleryRowPitch) + 1;
}

/// The ranking panel's rows for this frame, ALREADY fitted to the panel width.
struct SplitGalleryRankingLines {
    std::string_view title{};   ///< "candidate ranking (cost, ascending)", font 13
    /// One fitted row per candidate, font 12; its size is the candidate count
    /// the panel is sized for.
    std::span<const std::string_view> rows{};
};

/// The forward-slide panel's rows for this frame, ALREADY fitted to the panel
/// width.
struct SplitGalleryForwardSlideLines {
    std::string_view title{};   ///< "view-depth forward slide", font 13
    /// One fitted row per depth candidate, font 12.
    std::span<const std::string_view> rows{};
};

/// Rect names this view declares, in the order they are written.
namespace split_gallery_overlay {
inline constexpr std::string_view kFamilyPanel = "e07.families";
inline constexpr std::string_view kFamilyTitle = "e07.families.title";
inline constexpr std::string_view kFamilyLegend = "e07.families.legend";
inline constexpr std::string_view kFamilyLegend2 = "e07.families.legend2";
inline constexpr std::string_view kFamilyHeader = "e07.families.header";
inline constexpr std::string_view kFamilyRowNames[kSplitGalleryFamilyRows] = {
    "e07.families.row0", "e07.families.row1", "e07.families.row2", "e07.families.row3",
    "e07.families.row4",
};
inline constexpr std::string_view kFamilyWinner = "e07.families.winner";
inline constexpr std::string_view kFamilyConclusion = "e07.families.conclusion";
inline constexpr std::string_view kFamilyConclusion2 = "e07.families.conclusion2";
inline constexpr std::string_view kRanking = "e07.ranking";
inline constexpr std::string_view kRankingTitle = "e07.ranking.title";
inline constexpr std::string_view kRankingRowNames[kSplitGalleryMaxRankingRows] = {
    "e07.ranking.r0",  "e07.ranking.r1",  "e07.ranking.r2",  "e07.ranking.r3",
    "e07.ranking.r4",  "e07.ranking.r5",  "e07.ranking.r6",  "e07.ranking.r7",
    "e07.ranking.r8",  "e07.ranking.r9",  "e07.ranking.r10", "e07.ranking.r11",
    "e07.ranking.r12", "e07.ranking.r13",
};
inline constexpr std::string_view kForwardSlide = "e07.forward-slide";
inline constexpr std::string_view kForwardSlideTitle = "e07.forward-slide.title";
inline constexpr std::string_view kForwardSlideRowNames[kSplitGalleryMaxDepthRows] = {
    "e07.forward-slide.r0", "e07.forward-slide.r1", "e07.forward-slide.r2",
    "e07.forward-slide.r3", "e07.forward-slide.r4", "e07.forward-slide.r5",
    "e07.forward-slide.r6", "e07.forward-slide.r7",
};
inline constexpr std::string_view kFooter = "e07.footer";
} // namespace split_gallery_overlay

/// Every rect E07 can declare on either level. Level 1: the family panel (box,
/// title, 2 legends, header, 5 rows, winner, 2 conclusions = 13) and the
/// footer. Level 2: the ranking panel (box + title + 14 rows), the forward-slide
/// panel (box + title + 8 rows) and the footer = 27. The view's overlay buffer
/// has the larger size.
inline constexpr std::size_t kSplitGalleryOverlayCapacity =
    2 + kSplitGalleryMaxRankingRows + 2 + kSplitGalleryMaxDepthRows + 1;
static_assert(kSplitGalleryOverlayCapacity >= 4 + 1 + kSplitGalleryFamilyRows + 3 + 1);

/// Declare the level-1 family table and the footer.
inline std::size_t SplitGalleryFamilyOverlayRects(const SplitGalleryFamilyTableLines& lines,
                                                  std::string_view footerText,
                                                  const HudLayout& layout,
                                                  std::span<NamedRect> out) noexcept {
    using namespace split_gallery_overlay;
    RectSink s{out};
    const SplitGalleryFamilyGeometry g = SplitGalleryFamilyTable(layout);
    s.box(kFamilyPanel, g.panel);
    s.text(kFamilyTitle, kFamilyPanel, g.textX, g.titleY, lines.title, 14);
    s.text(kFamilyLegend, kFamilyPanel, g.textX, g.legendY, lines.legend, 12);
    s.text(kFamilyLegend2, kFamilyPanel, g.textX, g.legend2Y, lines.legend2, 12);
    s.child(kFamilyHeader, kFamilyPanel, g.header);
    for (std::size_t r = 0; r < kSplitGalleryFamilyRows; ++r) {
        s.child(kFamilyRowNames[r], kFamilyPanel, g.rows[r]);
    }
    s.text(kFamilyWinner, kFamilyPanel, g.textX, g.winnerY, lines.winner, 13);
    s.text(kFamilyConclusion, kFamilyPanel, g.textX, g.conclusionY, lines.conclusion, 13);
    s.text(kFamilyConclusion2, kFamilyPanel, g.textX, g.conclusion2Y, lines.conclusion2, 13);
    s.freeText(kFooter, layout.topBand.x + 4.0f, layout.topBand.y + 4.0f, footerText, 13);
    return s.count();
}

/// Declare the level-2 candidate panels. The ranking panel and the
/// forward-slide panel sit side by side in the bottom-right slot, both clamped
/// into it. The footer text is fitted to the top band width.
inline std::size_t SplitGalleryOverlayRects(
    const SplitGalleryRankingLines& ranking,
    const SplitGalleryForwardSlideLines& forwardSlide,
    std::string_view footerText,
    const HudLayout& layout, std::span<NamedRect> out) noexcept {
    using namespace split_gallery_overlay;
    RectSink s{out};

    const Rect rankBox = s.box(kRanking, SplitGalleryRankingBox(layout));
    s.text(kRankingTitle, kRanking, rankBox.x + 8.0f, rankBox.y + 4.0f, ranking.title, 13);
    // Every row handed in is declared: the view hands in only the rows that
    // fit (`SplitGalleryRowsFit`), so an overflow stays visible to the test.
    const std::size_t rankRows = std::min(ranking.rows.size(), kSplitGalleryMaxRankingRows);
    for (std::size_t i = 0; i < rankRows; ++i) {
        s.text(kRankingRowNames[i], kRanking, rankBox.x + 8.0f,
               rankBox.y + kSplitGalleryFirstRowY + kSplitGalleryRowPitch * static_cast<float>(i),
               ranking.rows[i], 12);
    }

    const Rect slideBox = s.box(kForwardSlide, SplitGalleryForwardSlideBox(layout));
    s.text(kForwardSlideTitle, kForwardSlide, slideBox.x + 8.0f, slideBox.y + 4.0f,
           forwardSlide.title, 13);
    const std::size_t slideRows = std::min(forwardSlide.rows.size(), kSplitGalleryMaxDepthRows);
    for (std::size_t i = 0; i < slideRows; ++i) {
        s.text(kForwardSlideRowNames[i], kForwardSlide, slideBox.x + 8.0f,
               slideBox.y + kSplitGalleryFirstRowY + kSplitGalleryRowPitch * static_cast<float>(i),
               forwardSlide.rows[i], 12);
    }

    s.freeText(kFooter, layout.topBand.x + 4.0f, layout.topBand.y + 4.0f, footerText, 13);

    return s.count();
}

// ---------------------------------------------------------------------------
// E08 -- nosp_ex_headroom_audit: "is there anything to learn?" (redesigned
// 2026-10-17).
// ---------------------------------------------------------------------------
// The old view was four unlabeled ratio bars on a 0.98..1.05 window plus lines
// cut off with "..." (title, verdict, CSV, every shell row). It is now ONE
// panel down the scene column (the example draws no 3D scene) that reads top
// to bottom:
//   * the question as the title and two lines saying what decides it;
//   * the TABLE: one row per audit row -- swatch | name + a short description
//     | a bar of "% better than the SAH tree" (zero line in the middle, right =
//     better, a dashed mark at the +threshold) | the value;
//   * views level: the progress line + bar; shells level: one cell per camera
//     distance, green when that shell is worth training, the current one
//     outlined;
//   * the two tests that decide (oracle vs SAH, oracle vs one fixed split),
//     each with its threshold and yes / no;
//   * the verdict, naming the dataset it is about, and the proof line.
// Each table row, the progress bar and each shell cell are ONE child box; the
// view draws inside them at the column offsets of `HeadroomAuditPanel`.

inline constexpr std::size_t kHeadroomAuditRows = 4;
inline constexpr std::size_t kHeadroomAuditColumns = 4; ///< swatch | name | bar | value
inline constexpr std::size_t kHeadroomAuditBarColumn = 2;
inline constexpr std::size_t kHeadroomAuditMaxShells = 6;
/// Fixed column widths in px: swatch 18, name 240 (the descriptions are font
/// 11, <= 30 chars at 8 px), value 70 ("-12.34%"). The bar takes the rest, at
/// least 60 px: 388 px in all, the text width at 960x540.
inline constexpr std::array<float, kHeadroomAuditColumns> kHeadroomAuditColumnW = {
    18.0f, 240.0f, 0.0f, 70.0f
};
inline constexpr float kHeadroomAuditMinBarW = 60.0f;

/// The text of one E08 frame, every line and cell ALREADY fitted.
struct HeadroomAuditLines {
    std::string_view title{};   ///< font 15
    std::string_view intro{};   ///< font 12
    std::string_view intro2{};  ///< font 12
    std::array<std::string_view, kHeadroomAuditColumns> header{};               ///< font 12
    std::array<std::string_view, kHeadroomAuditRows> names{};                   ///< font 13
    std::array<std::string_view, kHeadroomAuditRows> descriptions{};            ///< font 11
    std::array<std::string_view, kHeadroomAuditRows> values{};                  ///< font 13
    std::string_view progress{};  ///< font 13 (views: "views 2300 / 5000"; shells: the strip caption)
    std::size_t shellCells = 0;   ///< 0 on the views level (a progress bar instead)
    std::array<std::string_view, kHeadroomAuditMaxShells> shellNames{};         ///< font 12
    std::string_view testSah{};   ///< font 13
    std::string_view testConst{}; ///< font 13
    std::string_view verdict{};   ///< font 14
    std::string_view proof{};     ///< font 12
};

namespace headroom_audit_overlay {
inline constexpr std::string_view kPanel = "e08.panel";
inline constexpr std::string_view kTitle = "e08.title";
inline constexpr std::string_view kIntro = "e08.intro";
inline constexpr std::string_view kIntro2 = "e08.intro2";
inline constexpr std::string_view kHeader = "e08.header";
inline constexpr std::string_view kRowNames[kHeadroomAuditRows] = {
    "e08.row.oracle", "e08.row.best-constant", "e08.row.spatial-median", "e08.row.random",
};
inline constexpr std::string_view kProgress = "e08.progress";
inline constexpr std::string_view kProgressBar = "e08.progress.bar";
inline constexpr std::string_view kShellNames[kHeadroomAuditMaxShells] = {
    "e08.shell0", "e08.shell1", "e08.shell2", "e08.shell3", "e08.shell4", "e08.shell5",
};
inline constexpr std::string_view kTestSah = "e08.test.sah";
inline constexpr std::string_view kTestConst = "e08.test.const";
inline constexpr std::string_view kVerdict = "e08.verdict";
inline constexpr std::string_view kProof = "e08.proof";
} // namespace headroom_audit_overlay

/// Where every part of the E08 panel goes: ONE function for the declaration and
/// for the view's drawing and fitting.
struct HeadroomAuditGeometry {
    Rect panel{};
    float textX = 0.0f;
    float textW = 0.0f;
    float titleY = 0.0f;
    float introY = 0.0f;
    float intro2Y = 0.0f;
    Rect header{};
    std::array<Rect, kHeadroomAuditRows> rows{};
    std::array<float, kHeadroomAuditColumns> colX{};
    std::array<float, kHeadroomAuditColumns> colW{};
    float progressY = 0.0f;
    Rect progressBar{};                                   ///< views level
    std::array<Rect, kHeadroomAuditMaxShells> shells{};   ///< shells level
    float testSahY = 0.0f;
    float testConstY = 0.0f;
    float verdictY = 0.0f;
    float proofY = 0.0f;
};

[[nodiscard]] inline HeadroomAuditGeometry HeadroomAuditPanel(const HudLayout& layout) noexcept {
    constexpr float kPad = 10.0f;
    constexpr float kLine = 18.0f;
    constexpr float kRow = 34.0f; ///< name (font 13) over its description (font 11)
    HeadroomAuditGeometry g{};
    const Rect scene = Inset(layout.sceneRect, 8.0f);
    float fixedW = 0.0f;
    for (const float c : kHeadroomAuditColumnW) fixedW += c;
    const float w = std::min(scene.w, 680.0f);
    const float h = 8.0f + 22.0f + 16.0f + 16.0f + 6.0f + kLine + kRow * static_cast<float>(kHeadroomAuditRows) +
                    8.0f + kLine + 22.0f + 8.0f + kLine * 2.0f + 6.0f + 20.0f + 16.0f + 8.0f;
    g.panel = ClampInto(Rect{ scene.x + (scene.w - w) * 0.5f, scene.y, w, h }, scene);
    g.textX = g.panel.x + kPad;
    g.textW = std::max(0.0f, g.panel.w - 2.0f * kPad);
    g.titleY = g.panel.y + 8.0f;
    g.introY = g.titleY + 22.0f;
    g.intro2Y = g.introY + 16.0f;
    const float headerY = g.intro2Y + 16.0f + 6.0f;
    const float barW = std::max(kHeadroomAuditMinBarW, g.textW - fixedW);
    const float scale = (fixedW > 0.0f) ? std::clamp((g.textW - barW) / fixedW, 0.0f, 1.0f) : 1.0f;
    float x = g.textX;
    for (std::size_t c = 0; c < kHeadroomAuditColumns; ++c) {
        g.colX[c] = x;
        g.colW[c] = (c == kHeadroomAuditBarColumn) ? std::min(barW, g.textW) : kHeadroomAuditColumnW[c] * scale;
        x += g.colW[c];
    }
    const float rowW = std::min(x - g.textX, g.textW);
    g.header = Rect{ g.textX, headerY, rowW, kLine };
    for (std::size_t r = 0; r < kHeadroomAuditRows; ++r) {
        g.rows[r] = Rect{ g.textX, headerY + kLine + kRow * static_cast<float>(r), rowW, kRow };
    }
    g.progressY = headerY + kLine + kRow * static_cast<float>(kHeadroomAuditRows) + 8.0f;
    const float stripY = g.progressY + kLine;
    g.progressBar = Rect{ g.textX, stripY + 4.0f, g.textW, 10.0f };
    const float cellW = g.textW / static_cast<float>(kHeadroomAuditMaxShells);
    for (std::size_t i = 0; i < kHeadroomAuditMaxShells; ++i) {
        g.shells[i] = Rect{ g.textX + cellW * static_cast<float>(i) + 1.0f, stripY, std::max(0.0f, cellW - 2.0f),
                            22.0f };
    }
    g.testSahY = stripY + 22.0f + 8.0f;
    g.testConstY = g.testSahY + kLine;
    g.verdictY = g.testConstY + kLine + 6.0f;
    g.proofY = g.verdictY + 20.0f;
    return g;
}

/// Every rect E08 can declare: panel, title, 2 intro lines, header, 4 rows,
/// progress text, then the progress bar (views) or up to 6 shell cells
/// (shells), 2 tests, verdict, proof.
inline constexpr std::size_t kHeadroomAuditOverlayCapacity = 1 + 3 + 1 + kHeadroomAuditRows + 1 +
                                                             kHeadroomAuditMaxShells + 4;
static_assert(kHeadroomAuditOverlayCapacity <= kExampleOverlayCapacity);

inline std::size_t HeadroomAuditOverlayRects(const HeadroomAuditLines& lines, const HudLayout& layout,
                                             std::span<NamedRect> out) noexcept {
    using namespace headroom_audit_overlay;
    RectSink s{out};
    const HeadroomAuditGeometry g = HeadroomAuditPanel(layout);
    s.box(kPanel, g.panel);
    s.text(kTitle, kPanel, g.textX, g.titleY, lines.title, 15);
    s.text(kIntro, kPanel, g.textX, g.introY, lines.intro, 12);
    s.text(kIntro2, kPanel, g.textX, g.intro2Y, lines.intro2, 12);
    s.child(kHeader, kPanel, g.header);
    for (std::size_t r = 0; r < kHeadroomAuditRows; ++r) s.child(kRowNames[r], kPanel, g.rows[r]);
    s.text(kProgress, kPanel, g.textX, g.progressY, lines.progress, 13);
    if (lines.shellCells == 0) {
        s.child(kProgressBar, kPanel, g.progressBar);
    } else {
        for (std::size_t i = 0; i < std::min(lines.shellCells, kHeadroomAuditMaxShells); ++i) {
            s.child(kShellNames[i], kPanel, g.shells[i]);
        }
    }
    s.text(kTestSah, kPanel, g.textX, g.testSahY, lines.testSah, 13);
    s.text(kTestConst, kPanel, g.textX, g.testConstY, lines.testConst, 13);
    s.text(kVerdict, kPanel, g.textX, g.verdictY, lines.verdict, 14);
    s.text(kProof, kPanel, g.textX, g.proofY, lines.proof, 12);
    return s.count();
}

// ---------------------------------------------------------------------------
// E10 -- nosp_ex_inference_rebuild: the runtime timeline (redesigned
// 2026-10-17).
// ---------------------------------------------------------------------------
// The owner: "not visually clear, doesn't allow me to draw the conclusion from
// just looking at it". The per-frame chips changed every frame, so the PATTERN
// -- which is the conclusion -- was never on screen. Now ONE panel at the
// bottom of the scene column shows ALL 36 frames at once and fills in as the
// camera moves:
//   * a phase header (static | slow orbit | fast orbit | jitter | revisit |
//     teleport) over 36 frame columns;
//   * five event rows -- camera moved enough (gate), answer from cache,
//     network asked, tree rebuilt, tree kept -- one cell per frame;
//   * a cost strip: per frame, the live tree's cost vs SAH on the same rays as
//     a bar from the 1.0 line (down = cheaper, up = dearer);
//   * two verdict lines in words (running, then the final one).
// Each row, the header and the strip are ONE child box; the view draws the
// cells inside them at the columns of `InferenceRebuildTimeline`. The model
// badge stays in the top band.

inline constexpr std::size_t kInferenceRebuildRows = 5;   ///< gate, cache, network, rebuilt, kept
inline constexpr std::size_t kInferenceRebuildPhases = 6;
inline constexpr std::size_t kInferenceRebuildFrames = 36;

/// Every line of one E10 frame, ALREADY fitted to the box it is declared in.
struct InferenceRebuildLines {
    std::string_view title{};                                            ///< font 14
    std::string_view legend{};                                           ///< font 12
    std::array<std::string_view, kInferenceRebuildRows> rowLabels{};     ///< font 12, fitted to the label column
    std::array<std::string_view, kInferenceRebuildPhases> phaseNames{};  ///< font 11, fitted to the phase width
    std::string_view plotLabel{};                                        ///< font 12, fitted to the label column
    std::string_view plotLabel2{};                                       ///< font 11, the strip's legend
    std::string_view verdict{};                                          ///< font 13
    std::string_view verdict2{};                                         ///< font 13
    std::string_view badge{};                                            ///< font 14
};

namespace inference_rebuild_overlay {
inline constexpr std::string_view kPanel = "e10.panel";
inline constexpr std::string_view kTitle = "e10.title";
inline constexpr std::string_view kLegend = "e10.legend";
inline constexpr std::string_view kHeader = "e10.phases";
inline constexpr std::string_view kRowNames[kInferenceRebuildRows] = {
    "e10.row.gate", "e10.row.cache", "e10.row.network", "e10.row.rebuilt", "e10.row.kept",
};
inline constexpr std::string_view kPlot = "e10.cost-strip";
inline constexpr std::string_view kPlotLabel = "e10.cost-strip.label";
inline constexpr std::string_view kPlotLegend = "e10.cost-strip.legend";
inline constexpr std::string_view kVerdict = "e10.verdict";
inline constexpr std::string_view kVerdict2 = "e10.verdict2";
inline constexpr std::string_view kBadge = "e10.badge";
inline constexpr std::string_view kBadgeText = "e10.badge-text";
} // namespace inference_rebuild_overlay

/// Where every part of the E10 panel goes: ONE function for the declaration
/// and for the view's drawing and fitting.
struct InferenceRebuildTimelineGeometry {
    Rect panel{};
    float textX = 0.0f;
    float textW = 0.0f;
    float titleY = 0.0f;
    float legendY = 0.0f;
    float labelW = 0.0f;   ///< the row-label column
    float gridX = 0.0f;    ///< x of frame column 0
    float cellW = 0.0f;    ///< width of one frame column
    Rect header{};
    std::array<Rect, kInferenceRebuildRows> rows{};
    Rect plot{};
    float plotLabelY = 0.0f;  ///< the strip's label, in the label column left of the bars
    float plotLegendY = 0.0f; ///< its second line
    float verdictY = 0.0f;
    float verdict2Y = 0.0f;
};

[[nodiscard]] inline InferenceRebuildTimelineGeometry InferenceRebuildTimeline(const HudLayout& layout) noexcept {
    constexpr float kPad = 10.0f;
    constexpr float kRow = 15.0f;
    constexpr float kPlotH = 56.0f;
    InferenceRebuildTimelineGeometry g{};
    const Rect scene = Inset(layout.sceneRect, 8.0f);
    const float w = std::min(scene.w, 720.0f);
    const float h = 8.0f + 20.0f + 16.0f + 4.0f + 16.0f + kRow * static_cast<float>(kInferenceRebuildRows) + 6.0f +
                    kPlotH + 6.0f + 18.0f + 18.0f + 8.0f;
    g.panel = ClampInto(Rect{ scene.x, scene.y + scene.h - h, w, h }, scene);
    g.textX = g.panel.x + kPad;
    g.textW = std::max(0.0f, g.panel.w - 2.0f * kPad);
    g.titleY = g.panel.y + 8.0f;
    g.legendY = g.titleY + 20.0f;
    g.labelW = std::min(130.0f, g.textW * 0.35f);
    g.gridX = g.textX + g.labelW;
    g.cellW = std::max(0.0f, (g.textW - g.labelW) / static_cast<float>(kInferenceRebuildFrames));
    const float gridW = g.cellW * static_cast<float>(kInferenceRebuildFrames);
    const float headerY = g.legendY + 16.0f + 4.0f;
    g.header = Rect{ g.gridX, headerY, gridW, 16.0f };
    for (std::size_t r = 0; r < kInferenceRebuildRows; ++r) {
        g.rows[r] = Rect{ g.textX, headerY + 16.0f + kRow * static_cast<float>(r), g.labelW + gridW, kRow };
    }
    // The strip's box holds the bars only; its two labels sit in the label
    // column to its left (declared as text, so the two never overlap).
    g.plot = Rect{ g.gridX, headerY + 16.0f + kRow * static_cast<float>(kInferenceRebuildRows) + 6.0f, gridW,
                   kPlotH };
    g.plotLabelY = g.plot.y + 2.0f;
    g.plotLegendY = g.plot.y + 20.0f;
    g.verdictY = g.plot.y + kPlotH + 6.0f;
    g.verdict2Y = g.verdictY + 18.0f;
    return g;
}

/// Every rect E10 declares: panel, title, legend, phase header, 5 rows, the
/// cost strip, 2 verdict lines and the badge (box + text).
inline constexpr std::size_t kInferenceRebuildOverlayCount = 1 + 2 + 1 + kInferenceRebuildRows + 3 + 2 + 2;
static_assert(kInferenceRebuildOverlayCount <= kExampleOverlayCapacity);

inline std::size_t InferenceRebuildOverlayRects(const InferenceRebuildLines& lines, const HudLayout& layout,
                                                std::span<NamedRect> out) noexcept {
    using namespace inference_rebuild_overlay;
    RectSink s{out};
    const InferenceRebuildTimelineGeometry g = InferenceRebuildTimeline(layout);
    s.box(kPanel, g.panel);
    s.text(kTitle, kPanel, g.textX, g.titleY, lines.title, 14);
    s.text(kLegend, kPanel, g.textX, g.legendY, lines.legend, 12);
    s.child(kHeader, kPanel, g.header);
    for (std::size_t r = 0; r < kInferenceRebuildRows; ++r) s.child(kRowNames[r], kPanel, g.rows[r]);
    s.child(kPlot, kPanel, g.plot);
    s.text(kPlotLabel, kPanel, g.textX, g.plotLabelY, lines.plotLabel, 12);
    s.text(kPlotLegend, kPanel, g.textX, g.plotLegendY, lines.plotLabel2, 11);
    s.text(kVerdict, kPanel, g.textX, g.verdictY, lines.verdict, 13);
    s.text(kVerdict2, kPanel, g.textX, g.verdict2Y, lines.verdict2, 13);

    // The model badge: which model drives the loop, or why none does. Right end
    // of the top band so it never reaches the shell's text on the left.
    const float w = BadgeWidth(lines.badge, 14, std::max(0.0f, layout.topBand.w - 8.0f));
    const Rect badge = s.box(kBadge, Rect{ layout.topBand.x + layout.topBand.w - w - 4.0f, layout.topBand.y, w, 22.0f });
    s.text(kBadgeText, kBadge, badge.x + 8.0f, badge.y + 2.0f, lines.badge, 14);
    return s.count();
}

// ---------------------------------------------------------------------------
// E11 -- nosp_ex_instance_culling: three HUD lines and the unavailable badge.
// ---------------------------------------------------------------------------

/// The three per-frame readout lines of the instance-culling view, plus the
/// badged blocked dependencies. Every string is ALREADY fitted to the width of
/// the box it is declared inside, and the view hands the same `string_view` to
/// `DrawText`.
struct InstanceCullingLines {
    std::string_view line1{}; ///< instance / visibility / mismatch counts, font 15
    std::string_view line2{}; ///< view index, sub-volume verdict, corner failures, font 15
    std::string_view line3{}; ///< oracle parity against BruteForceIndex, font 15
    std::string_view badge{}; ///< the two blocked dependencies, font 13
};

/// Rect names this view declares, in the order they are written.
namespace instance_culling_overlay {
inline constexpr std::string_view kHud = "e11.hud";
inline constexpr std::string_view kLine1 = "e11.hud-line-1";
inline constexpr std::string_view kLine2 = "e11.hud-line-2";
inline constexpr std::string_view kLine3 = "e11.hud-line-3";
inline constexpr std::string_view kUnavailable = "e11.unavailable";
inline constexpr std::string_view kUnavailableText = "e11.unavailable-text";
} // namespace instance_culling_overlay

/// Declare every E11 overlay rect: the three readout lines and the unavailable
/// badge.
///
/// The three lines are drawn into the bottom-right slot, which the shell leaves
/// free below the invariant column and above the key hint. They get a box of
/// their own (the slot inset by 4 px) because a line of text is geometry: each
/// line is declared as a child of that box, so a line that is drawn without
/// being fitted to the box width -- or a box that drifts away from where the
/// lines are drawn -- is caught by the containment check instead of quietly
/// running under the invariant column. The lines stack at +0, +22 and +44,
/// which is the +4 / +26 / +48 of the slot they have always used.
inline std::size_t InstanceCullingOverlayRects(bool badgeShown,
                                               const InstanceCullingLines& lines,
                                               const HudLayout& layout,
                                               std::span<NamedRect> out) noexcept {
    using namespace instance_culling_overlay;
    RectSink s{out};

    const Rect hud = s.box(kHud, Inset(layout.bottomRight, 4.0f));
    s.text(kLine1, kHud, hud.x, hud.y, lines.line1, 15);
    s.text(kLine2, kHud, hud.x, hud.y + 22.0f, lines.line2, 15);
    s.text(kLine3, kHud, hud.x, hud.y + 44.0f, lines.line3, 15);

    if (badgeShown) {
        // The badge is as wide as its own text needs (`BadgeWidth`), so the view
        // can draw the declared box instead of one rebuilt from `MeasureText`,
        // which is how the declared and the drawn box drifted apart before.
        const float w = BadgeWidth(lines.badge, 13, std::max(0.0f, layout.topBand.w - 8.0f));
        const Rect badge =
            s.box(kUnavailable, Rect{ layout.topBand.x + layout.topBand.w - w - 4.0f,
                                      layout.topBand.y, w, 22.0f });
        s.text(kUnavailableText, kUnavailable, badge.x + 8.0f, badge.y + 2.0f, lines.badge, 13);
    }

    return s.count();
}

// ---------------------------------------------------------------------------
// E12 -- nosp_ex_compare_backends: the backend table and the unavailable badge.
// ---------------------------------------------------------------------------
// plan_e12_backend_table_column_layout.md: the table is a real COLUMN layout.
// Every column x/w is derived from `TextWidthUpperBound` of the header and of
// the widest cell (Stage 1), every cell is declared and drawn separately, and
// the memory / latency bars live in their own columns AFTER the numeric ones
// (Stage 2) -- there is no literal `left + 200` offset anywhere, so a bar can
// never paint over a number. The view draws from the very same
// `ComputeCompareBackendsTable` output this function declares rects from, so
// the headless claim and the drawn pixels describe one geometry.
//
// ONE TEXT-ONLY BOX PER BAND, not one `e12.table` frame: the bars and the cells
// must stay pairwise disjoint (that is the whole point of the column plan), and
// `RectSink::box` records no parent -- so a single frame spanning the whole
// table would intersect the very rects it contains and fail the intra-overlay
// check. The three boxes below each hold TEXT ONLY and no bar rect reaches any
// of them, so every drawn line has a box to be contained in while the bars stay
// clear of everything.

/// Stage 1: one column of the E12 backend table -- its header plus the x/w the
/// shared layout derived from that header and the widest cell in the column.
struct TableColumn {
    std::string_view header{};
    float x = 0.0f;
    float w = 0.0f;
};

inline constexpr std::size_t kCompareBackendsColumnCount = 5;
/// Text columns per row (backend / visible / mismatches); the last two
/// columns ("memory" / "mean query") hold bars, not text cells.
inline constexpr std::size_t kCompareBackendsTextColumnCount = 3;
inline constexpr std::size_t kCompareBackendsRowCount = 5;
inline constexpr int kCompareBackendsFontSize = 13;
inline constexpr float kCompareBackendsRowHeight = 22.0f;
inline constexpr float kCompareBackendsColGap = 10.0f;
inline constexpr float kCompareBackendsBarHeight = 11.0f;
/// Height of the fixed table band (the panel's own extent; the content is
/// 174 px of it: 22 header + 5 x 22 rows + 42 footer).
inline constexpr float kCompareBackendsTableHeight = 174.0f;
/// Font of the two summary lines below the rows.
inline constexpr int kCompareBackendsSummaryFontSize = 14;

/// The column headers, literal-backed so `.data()` is NUL-terminated (the
/// view hands it straight to Raylib's DrawText).
inline constexpr std::string_view kCompareBackendsHeaders[kCompareBackendsColumnCount] = {
    "backend", "visible", "mismatches", "memory", "mean query",
};

/// Stable rect names for the declared table geometry. `NamedRect` stores a
/// `string_view`, so every name is a literal that outlives the call.
inline constexpr std::string_view
    kCompareBackendsHeaderNames[kCompareBackendsColumnCount] = {
        "e12.head.backend", "e12.head.visible", "e12.head.mismatches",
        "e12.head.memory",  "e12.head.mean-query",
    };
inline constexpr std::string_view
    kCompareBackendsCellNames[kCompareBackendsRowCount][kCompareBackendsTextColumnCount] = {
        { "e12.cell.r0.backend", "e12.cell.r0.visible", "e12.cell.r0.mismatches" },
        { "e12.cell.r1.backend", "e12.cell.r1.visible", "e12.cell.r1.mismatches" },
        { "e12.cell.r2.backend", "e12.cell.r2.visible", "e12.cell.r2.mismatches" },
        { "e12.cell.r3.backend", "e12.cell.r3.visible", "e12.cell.r3.mismatches" },
        { "e12.cell.r4.backend", "e12.cell.r4.visible", "e12.cell.r4.mismatches" },
    };
/// One name per cell LINE: the measured text drawn inside the cell band above,
/// which is the rect the containment check holds to the band's own column.
///
/// `cell-text`, not `cell.`: a line is not itself a table cell, and the test's
/// intra-overlay rule ("no cell intersects another cell or a bar") governs the
/// cell BANDS and the bars -- a line naming its own band as its parent is nested
/// inside it by construction, which that rule does not exempt.
inline constexpr std::string_view
    kCompareBackendsCellTextNames[kCompareBackendsRowCount][kCompareBackendsTextColumnCount] = {
        { "e12.cell-text.r0.backend", "e12.cell-text.r0.visible",
          "e12.cell-text.r0.mismatches" },
        { "e12.cell-text.r1.backend", "e12.cell-text.r1.visible",
          "e12.cell-text.r1.mismatches" },
        { "e12.cell-text.r2.backend", "e12.cell-text.r2.visible",
          "e12.cell-text.r2.mismatches" },
        { "e12.cell-text.r3.backend", "e12.cell-text.r3.visible",
          "e12.cell-text.r3.mismatches" },
        { "e12.cell-text.r4.backend", "e12.cell-text.r4.visible",
          "e12.cell-text.r4.mismatches" },
    };
inline constexpr std::string_view kCompareBackendsBarNames[kCompareBackendsRowCount][2] = {
    { "e12.bar.r0.memory", "e12.bar.r0.latency" },
    { "e12.bar.r1.memory", "e12.bar.r1.latency" },
    { "e12.bar.r2.memory", "e12.bar.r2.latency" },
    { "e12.bar.r3.memory", "e12.bar.r3.latency" },
    { "e12.bar.r4.memory", "e12.bar.r4.latency" },
};

/// One backend row's table data, passed as primitives so this header needs no
/// model include (file-header rule): the three text cells -- ALREADY fitted to
/// their column by the view -- plus the two bar fills, each clamped to 0..1 by
/// the layout function.
struct CompareBackendsRow {
    std::string_view backend{};
    std::string_view visible{};
    std::string_view mismatches{};
    float memoryFill = 0.0f;
    float latencyFill = 0.0f;
};

/// The lines of the E12 overlay that are not table rows: the five column
/// headers and the two summary lines inside the table band, plus the badged
/// reason the scenario catalogue is missing. Each is fitted by the view to the
/// width of the box it is declared in, and declared here as the SAME string the
/// view draws.
struct CompareBackendsLines {
    std::array<std::string_view, kCompareBackendsColumnCount> header{}; ///< fonts 13
    std::string_view summary{}; ///< the per-view counters, font 14
    std::string_view parity{};  ///< the oracle-parity verdict, font 14
    std::string_view badge{};   ///< "unavailable: <entry> (no scenario catalogue)", font 14
};

/// The most rects `CompareBackendsOverlayRects` can declare: the header box and
/// its 5 headers, 8 per row (3 cell bands + 3 cell lines + 2 bars), the foot box
/// and its 2 lines, and the badge box and its line.
inline constexpr std::size_t kCompareBackendsOverlayMaxRects =
    1 + kCompareBackendsColumnCount + kCompareBackendsRowCount * 8 + 3 + 2;
/// Capacity of the E12 view's overlay member: its worst case (51 at 5 rows) is larger than
/// the shared 32, which dropped the foot, summary, parity and most of row 3.
inline constexpr std::size_t kCompareBackendsOverlayCapacity = kCompareBackendsOverlayMaxRects;

/// Rect names this view declares. The three bands are the boxes the table's text
/// is contained in; each bar and each badge is its own box.
namespace compare_backends_overlay {
inline constexpr std::string_view kHead = "e12.head";
/// The table's text band. The per-column cell rects below TILE this band row by
/// row, and each cell's own line names its cell as its parent, so the name is
/// kept for the view (which imports it) even though the band is no longer
/// declared as one rectangle: a single union box would intersect every cell
/// nested in it.
inline constexpr std::string_view kCells = "e12.cells";
inline constexpr std::string_view kFoot = "e12.foot";
inline constexpr std::string_view kSummary = "e12.summary";
inline constexpr std::string_view kParity = "e12.parity";
inline constexpr std::string_view kUnavailable = "e12.unavailable";
inline constexpr std::string_view kUnavailableText = "e12.unavailable-text";
} // namespace compare_backends_overlay

/// The E12 table geometry for one layout (Stages 1 and 2). A plain aggregate
/// of std::array/floats: returned by value on the stack, zero heap, reusable
/// per frame without allocation.
struct CompareBackendsTable {
    std::array<TableColumn, kCompareBackendsColumnCount> columns{};
    /// Row-major [row][textColumn] -- the cell the view draws its text into.
    std::array<Rect, kCompareBackendsRowCount * kCompareBackendsTextColumnCount> cells{};
    /// Row-major [row][0 = memory, 1 = latency] -- the bar the view fills.
    std::array<Rect, kCompareBackendsRowCount * 2> bars{};
    float slotX = 0.0f;   ///< left edge of the table (== slot.x)
    float headerY = 0.0f; ///< top of the header text
    float rowY0 = 0.0f;   ///< top of the first data row
    float rowsEnd = 0.0f; ///< rowY0 + rowCount * rowHeight (summary sits below)
    std::size_t rowCount = 0;
};

/// Compute the table layout for `rows` inside `slot`. Column x/w come from
/// `TextWidthUpperBound(header/cell, fontSize)` plus an inter-column gap --
/// never from a literal offset. When the natural table is wider than `slot`
/// (a narrow window), the columns AND the gaps scale down together, so the
/// cells stay pairwise disjoint and inside the slot at any width; the drawn
/// glyphs stay within their column because the real default-font advance is
/// strictly below the frozen upper bound this scales from. Allocation-free.
[[nodiscard]] inline CompareBackendsTable ComputeCompareBackendsTable(
    std::span<const CompareBackendsRow> rows, const Rect& slot) noexcept {
    CompareBackendsTable t{};
    t.rowCount = std::min(rows.size(), kCompareBackendsRowCount);
    t.slotX = slot.x;
    t.headerY = slot.y + 4.0f;
    t.rowY0 = slot.y + kCompareBackendsRowHeight; // header band [y+4, y+21) < y+22
    t.rowsEnd = t.rowY0 + static_cast<float>(t.rowCount) * kCompareBackendsRowHeight;

    // Stage 1: natural column widths from header text and widest cell text.
    float natural[kCompareBackendsColumnCount];
    for (std::size_t c = 0; c < kCompareBackendsColumnCount; ++c) {
        natural[c] = TextWidthUpperBound(kCompareBackendsHeaders[c], kCompareBackendsFontSize);
    }
    for (std::size_t r = 0; r < t.rowCount; ++r) {
        const std::string_view cellText[kCompareBackendsTextColumnCount] = {
            rows[r].backend, rows[r].visible, rows[r].mismatches,
        };
        for (std::size_t c = 0; c < kCompareBackendsTextColumnCount; ++c) {
            natural[c] = std::max(natural[c],
                                  TextWidthUpperBound(cellText[c], kCompareBackendsFontSize));
        }
    }

    // Fit into the slot: scale columns and gaps together when natural overflows.
    float naturalTotal = kCompareBackendsColGap *
                         static_cast<float>(kCompareBackendsColumnCount - 1);
    for (const float w : natural) naturalTotal += w;
    const float avail = std::max(0.0f, slot.w);
    const float scale =
        (naturalTotal > avail && naturalTotal > 0.0f) ? avail / naturalTotal : 1.0f;
    const float gap = kCompareBackendsColGap * scale;

    float x = slot.x;
    for (std::size_t c = 0; c < kCompareBackendsColumnCount; ++c) {
        const float w = natural[c] * scale;
        t.columns[c] = TableColumn{ kCompareBackendsHeaders[c], x, w };
        x += w + gap;
    }

    // Stage 2: per-row cell and bar rects, sized/placed from those columns.
    // A text cell spans its whole column (the next column starts after `gap`,
    // so cells are pairwise disjoint); a bar fills its own column and stays
    // vertically inside its row band.
    for (std::size_t r = 0; r < t.rowCount; ++r) {
        const float rowY = t.rowY0 + kCompareBackendsRowHeight * static_cast<float>(r);
        for (std::size_t c = 0; c < kCompareBackendsTextColumnCount; ++c) {
            t.cells[r * kCompareBackendsTextColumnCount + c] =
                Rect{ t.columns[c].x, rowY, t.columns[c].w, kCompareBackendsRowHeight };
        }
        for (std::size_t b = 0; b < 2; ++b) {
            const float fill = std::clamp(b == 0 ? rows[r].memoryFill : rows[r].latencyFill,
                                          0.0f, 1.0f);
            const TableColumn& col = t.columns[kCompareBackendsTextColumnCount + b];
            t.bars[r * 2 + b] =
                Rect{ col.x, rowY + 1.0f, col.w * fill, kCompareBackendsBarHeight };
        }
    }
    return t;
}

/// The widest prefix of `text` that fits `maxWidth` at `fontSize`, as a view of
/// the caller's own storage (no allocation, no copy).
///
/// `FitText` truncates to `floor(maxWidth / advance)` characters, so a line the
/// view has fitted to `maxWidth` is NEVER wider than this prefix: it is the
/// exact width of the drawn line (a truncated fit is a prefix plus the ellipsis,
/// which occupies the same glyph count). The declaration path cannot hold the
/// ellipsised text `FitText` writes (it is allocation-free and owns no buffer),
/// so where a line is fitted to a width THIS FILE derives -- the E12 column
/// headers and cells -- the declared rect is that prefix: the drawn extent,
/// measured without a buffer.
[[nodiscard]] inline std::string_view CompareBackendsFittedPrefix(std::string_view text,
                                                                 int fontSize,
                                                                 float maxWidth) noexcept {
    const float advance = FontAdvanceUpperBound(fontSize);
    if (advance <= 0.0f) return std::string_view{};
    const std::size_t fitChars = static_cast<std::size_t>(std::max(0.0f, maxWidth) / advance);
    return text.substr(0, std::min(text.size(), fitChars));
}

/// Declare every E12 overlay rect for the current model state: one rect per
/// header, cell and bar (from `ComputeCompareBackendsTable`, the same geometry
/// the view draws from), the summary/parity lines below the rows, and the
/// unavailable badge in the topBand -- all inside the fixed 174 px table band
/// the scene column was inset to.
///
/// A cell is declared as the COLUMN BAND the shared layout derived for it -- the
/// rect the view's drawing is anchored at -- with the line drawn in it as that
/// band's own child. The band's width is the column's glyph-aligned extent, so
/// neither a cell nor the line inside it can reach the next column, and the two
/// bar columns sit after the numeric ones, so no bar can reach a cell.
inline std::size_t CompareBackendsOverlayRects(bool badgeShown,
                                               const CompareBackendsLines& lines,
                                               std::span<const CompareBackendsRow> rows,
                                               const HudLayout& layout,
                                               std::span<NamedRect> out) noexcept {
    using namespace compare_backends_overlay;
    RectSink s{out};

    const Rect slot = Inset(layout.sceneRect, 8.0f);
    // The fixed table band. `ClampInto` only ever shrinks its height, so its
    // x/y/w are the slot's -- which is why the view, which sizes its column
    // layout from the same slot, computes the very columns declared here.
    const Rect table = ClampInto(Rect{ slot.x, slot.y, slot.w, kCompareBackendsTableHeight }, slot);
    const CompareBackendsTable t = ComputeCompareBackendsTable(rows, table);

    // The header band: text only, so it can be a box of its own. It ends at
    // table.y + 21 and the first row starts at table.y + 22 (open intervals).
    //
    // A header is fitted to ITS OWN column before the view draws it
    // (`FitText(header, 13, columns.columns[c].w)`), which matters because a
    // narrow window scales the columns AND their gaps down together: the raw
    // header text is then wider than the column it names. The prefix below is
    // the widest string such a fitted header can be, so the declared header rect
    // is the drawn one AND is bounded by its column -- which is what keeps the
    // five header cells pairwise disjoint and inside this box.
    const float headH = static_cast<float>(kCompareBackendsFontSize) + 4.0f;
    const Rect head = s.box(kHead, Rect{ table.x, t.headerY, table.w, headH });
    for (std::size_t c = 0; c < kCompareBackendsColumnCount; ++c) {
        s.text(kCompareBackendsHeaderNames[c], kHead, t.columns[c].x, head.y,
               CompareBackendsFittedPrefix(lines.header[c], kCompareBackendsFontSize,
                                           t.columns[c].w),
               kCompareBackendsFontSize);
    }

    // The three numeric text columns, over every row. A cell rect IS its column
    // band -- the x/w `ComputeCompareBackendsTable` derived from that column's
    // header and its widest cell -- which is the rect the OLD `left + 200` /
    // `left + 300` bars landed on (the seeded regression in the test pins that),
    // the rect the view anchors its drawing at, and a rect that cannot reach a
    // bar: the two bar columns start after the numeric ones.
    //
    // The line inside the band is declared as the band's own CHILD, measured to
    // the width the view fits it to (its column), so the containment check still
    // has a real text rect per cell: a line that outgrew its column -- or a band
    // that drifted away from where the line is drawn -- fails it.
    for (std::size_t r = 0; r < t.rowCount; ++r) {
        const std::string_view cellText[kCompareBackendsTextColumnCount] = {
            rows[r].backend, rows[r].visible, rows[r].mismatches,
        };
        for (std::size_t c = 0; c < kCompareBackendsTextColumnCount; ++c) {
            const Rect cell = t.cells[r * kCompareBackendsTextColumnCount + c];
            s.box(kCompareBackendsCellNames[r][c], cell);
            s.text(kCompareBackendsCellTextNames[r][c], kCompareBackendsCellNames[r][c], cell.x,
                   cell.y,
                   CompareBackendsFittedPrefix(cellText[c], kCompareBackendsFontSize, cell.w),
                   kCompareBackendsFontSize);
        }
        // The bars are exactly the rects the SAME column layout declared for the
        // "memory" and "mean query" columns, which sit AFTER the numeric columns.
        s.box(kCompareBackendsBarNames[r][0], t.bars[r * 2 + 0]);
        s.box(kCompareBackendsBarNames[r][1], t.bars[r * 2 + 1]);
    }

    // The two lines below the rows, in a text-only box of their own: 18 px per
    // line (font 14 + 4) with a 2 px gap, so the box is 38 px and the whole
    // table ends 174 px below the band's top, inside its 174 px.
    const float footLineH = static_cast<float>(kCompareBackendsSummaryFontSize) + 4.0f;
    const Rect foot = s.box(kFoot, Rect{ table.x, t.rowsEnd + 4.0f, table.w,
                                         2.0f * footLineH + 2.0f });
    s.text(kSummary, kFoot, foot.x, foot.y, lines.summary, kCompareBackendsSummaryFontSize);
    s.text(kParity, kFoot, foot.x, foot.y + footLineH + 2.0f, lines.parity,
           kCompareBackendsSummaryFontSize);

    if (badgeShown) {
        // One line naming the missing scenario catalogue, at the right end of the
        // top band. The badge is as wide as `BadgeWidth` says; the view draws
        // this box rather than one rebuilt from `MeasureText`.
        const float w = BadgeWidth(lines.badge, 14, std::max(0.0f, layout.topBand.w - 8.0f));
        const Rect badge =
            s.box(kUnavailable, Rect{ layout.topBand.x + layout.topBand.w - w - 4.0f,
                                      layout.topBand.y, w, 22.0f });
        s.text(kUnavailableText, kUnavailable, badge.x + 8.0f, badge.y + 2.0f, lines.badge, 14);
    }

    return s.count();
}

} // namespace nosp::render::example
