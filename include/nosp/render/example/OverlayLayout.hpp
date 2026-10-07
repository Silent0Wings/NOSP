#pragma once

// OverlayLayout -- the pure per-example overlay rectangle declarations.
//
// Each example view places its HUD overlays inside the shell's free slots (see
// HudLayout.hpp) and declares, as a pure function of (layout, overlay data), the
// screen rectangle of every overlay it would draw. `IStepView::OverlayRects`
// delegates to these functions, and the collision test calls them directly, so
// the headless check and the on-screen drawing share one geometry function.
//
// Every function is allocation-free and Raylib-free. The overlay data is passed
// as primitives (pre-formatted text and counts) so the functions need no model
// headers; the view formats the text once and passes the same `string_view` to
// both `FitText` (for drawing) and the function below (for the declared rect).
//
// Every fixed-size panel is CLAMPED into its slot (`ClampInto`), and every text
// rect is clamped to its slot width, so the declared rect never exceeds a free
// slot even at 960x540 -- the view draws the same clamped rect and ellipsises the
// same text. Overlays in `topBand` are drawn only while no red banner is showing
// (the shell draws its banner AFTER the view, covering any slip).

#include "nosp/render/example/HudLayout.hpp"

#include <algorithm>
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

namespace {

// Clamp a text's measured width to the usable width of its slot.
inline Rect TextRect(float x, float y, std::string_view text, int fontSize,
                     float maxWidth) noexcept {
    return Rect{ x, y, std::min(TextWidthUpperBound(text, fontSize), maxWidth),
                 static_cast<float>(fontSize) + 4.0f };
}

// Width of a fixed badge box holding `text` at `fontSize`, clamped to `maxWidth`.
inline float BadgeWidth(std::string_view text, int fontSize, float maxWidth) noexcept {
    return std::min(TextWidthUpperBound(text, fontSize) + 16.0f, maxWidth);
}

} // namespace

// ---------------------------------------------------------------------------
// E01 -- nosp_ex_mesh_asset: the SHA-256 identity badge.
// ---------------------------------------------------------------------------
inline std::size_t MeshAssetOverlayRects(const HudLayout& layout,
                                         std::span<NamedRect> out) noexcept {
    std::size_t n = 0;
    if (n < out.size()) {
        const Rect slot = Inset(layout.bottomRight, 4.0f);
        const Rect natural{ slot.x + slot.w - 336.0f, slot.y, 336.0f, 108.0f };
        out[n++] = NamedRect{ "e01.badge", ClampInto(natural, slot) };
    }
    return n;
}

// ---------------------------------------------------------------------------
// E02 -- nosp_ex_fibonacci_orbit.
// ---------------------------------------------------------------------------
inline std::size_t FibonacciOrbitOverlayRects(std::uint32_t level,
                                              std::string_view levelReadout,
                                              const HudLayout& layout,
                                              std::span<NamedRect> out) noexcept {
    std::size_t n = 0;
    const auto push = [&](std::string_view name, const Rect& r) {
        if (n < out.size()) out[n++] = NamedRect{ name, r };
    };

    const Rect scene = Inset(layout.sceneRect, 8.0f);
    push("e02.unavailable",
         Rect{ layout.topBand.x + 4.0f, layout.topBand.y, 330.0f, 20.0f });
    push("e02.spacing-graph", ClampInto(Rect{ scene.x + scene.w - 336.0f, scene.y, 336.0f, 66.0f },
                                        scene));
    if (level == 2u) {
        push("e02.tour-inset",
             ClampInto(Rect{ scene.x + (scene.w - 420.0f) * 0.5f, scene.y + 84.0f, 420.0f, 236.0f },
                       scene));
    }
    push("e02.level-readout",
         TextRect(layout.bottomCentre.x + 4.0f, layout.bottomCentre.y + 4.0f, levelReadout, 13,
                  std::max(0.0f, layout.bottomCentre.w - 8.0f)));
    return n;
}

// ---------------------------------------------------------------------------
// E03 -- nosp_ex_camera_rays: the ray-grid stats panel.
// ---------------------------------------------------------------------------
inline std::size_t CameraRaysOverlayRects(const HudLayout& layout,
                                          std::span<NamedRect> out) noexcept {
    std::size_t n = 0;
    if (n < out.size()) {
        const Rect slot = Inset(layout.sceneRect, 8.0f);
        out[n++] = NamedRect{ "e03.overlay", ClampInto(Rect{ slot.x, slot.y, 470.0f, 68.0f }, slot) };
    }
    return n;
}

// ---------------------------------------------------------------------------
// E04 -- nosp_ex_candidate_sweep.
// ---------------------------------------------------------------------------
inline std::size_t CandidateSweepOverlayRects(bool guardRejected,
                                              std::string_view bannerText,
                                              const HudLayout& layout,
                                              std::span<NamedRect> out) noexcept {
    std::size_t n = 0;
    const auto push = [&](std::string_view name, const Rect& r) {
        if (n < out.size()) out[n++] = NamedRect{ name, r };
    };

    if (guardRejected) {
        push("e04.guard-banner",
             TextRect(layout.topBand.x + 4.0f, layout.topBand.y, bannerText, 18,
                      std::max(0.0f, layout.topBand.w - 8.0f)));
    }
    const Rect br = Inset(layout.bottomRight, 4.0f);
    // The cost curve and its one-line label (16 px above the curve body).
    push("e04.cost-curve",
         ClampInto(Rect{ br.x + br.w - 420.0f, br.y, 420.0f, 166.0f }, br));
    const Rect scene = Inset(layout.sceneRect, 8.0f);
    push("e04.unavailable", ClampInto(Rect{ scene.x, scene.y, 420.0f, 44.0f }, scene));
    return n;
}

// ---------------------------------------------------------------------------
// E05 -- nosp_ex_forced_build_and_traverse: the status panel.
// ---------------------------------------------------------------------------
inline std::size_t ForcedBuildTraverseOverlayRects(const HudLayout& layout,
                                                   std::span<NamedRect> out) noexcept {
    std::size_t n = 0;
    if (n < out.size()) {
        const Rect slot = Inset(layout.sceneRect, 8.0f);
        out[n++] = NamedRect{ "e05.status", ClampInto(Rect{ slot.x, slot.y, 470.0f, 138.0f }, slot) };
    }
    return n;
}

// ---------------------------------------------------------------------------
// E06 -- nosp_ex_collection_loop: the record panel and the parity badge strip.
// ---------------------------------------------------------------------------
inline std::size_t CollectionLoopOverlayRects(std::size_t poseCount,
                                              const HudLayout& layout,
                                              std::span<NamedRect> out) noexcept {
    std::size_t n = 0;
    const auto push = [&](std::string_view name, const Rect& r) {
        if (n < out.size()) out[n++] = NamedRect{ name, r };
    };

    const Rect scene = Inset(layout.sceneRect, 8.0f);
    push("e06.record", ClampInto(Rect{ scene.x, scene.y, 520.0f, 208.0f }, scene));
    const float badgesW = 60.0f + static_cast<float>(poseCount) * 22.0f;
    push("e06.parity",
         Rect{ layout.bottomCentre.x + 4.0f, layout.bottomCentre.y + 6.0f,
               std::min(badgesW, layout.bottomCentre.w - 8.0f), 24.0f });
    return n;
}

// ---------------------------------------------------------------------------
// E07 -- nosp_ex_split_gallery.
// ---------------------------------------------------------------------------
inline std::size_t SplitGalleryOverlayRects(std::string_view footerText,
                                            const HudLayout& layout,
                                            std::span<NamedRect> out) noexcept {
    std::size_t n = 0;
    const auto push = [&](std::string_view name, const Rect& r) {
        if (n < out.size()) out[n++] = NamedRect{ name, r };
    };

    const Rect scene = Inset(layout.sceneRect, 8.0f);
    push("e07.unavailable", ClampInto(Rect{ scene.x, scene.y, 430.0f, 60.0f }, scene));

    const Rect br = Inset(layout.bottomRight, 4.0f);
    push("e07.ranking",
         ClampInto(Rect{ br.x + br.w - 322.0f, br.y, 322.0f, 245.0f }, br));
    push("e07.forward-slide", ClampInto(Rect{ br.x, br.y, 322.0f, 155.0f }, br));
    push("e07.footer",
         TextRect(layout.topBand.x + 4.0f, layout.topBand.y + 4.0f, footerText, 13,
                  std::max(0.0f, layout.topBand.w - 8.0f)));
    return n;
}

// ---------------------------------------------------------------------------
// E08 -- nosp_ex_headroom_audit: the ratio-bar report, drawn inside sceneRect.
// ---------------------------------------------------------------------------
inline std::size_t HeadroomAuditOverlayRects(bool hasShells, const HudLayout& layout,
                                             std::span<NamedRect> out) noexcept {
    std::size_t n = 0;
    const auto push = [&](std::string_view name, const Rect& r) {
        if (n < out.size()) out[n++] = NamedRect{ name, r };
    };

    const float left = layout.sceneRect.x + 8.0f;
    const float barW = std::max(10.0f, layout.sceneRect.w - 90.0f);
    float y = layout.sceneRect.y + 14.0f;
    push("e08.title", Rect{ left, y, barW, 20.0f });
    y += 30.0f;
    for (int i = 0; i < 4; ++i) {
        push("e08.bar", Rect{ left, y, barW, 22.0f });
        y += 62.0f;
    }
    push("e08.progress", Rect{ left, y, barW, 14.0f });
    y += 52.0f;
    push("e08.verdict", Rect{ left, y, barW, 20.0f });
    y += 26.0f;
    push("e08.csv", Rect{ left, y, barW, 20.0f });
    y += 22.0f;
    if (hasShells) {
        // The six shell rows are dropped when they no longer fit the scene
        // column, matching the view (plan Risk 2: drop, never overlap).
        const float sceneBottom = layout.sceneRect.y + layout.sceneRect.h;
        const float avail = sceneBottom - y;
        if (avail > 4.0f) {
            push("e08.shells", Rect{ left, y, barW, std::min(20.0f + 6.0f * 18.0f, avail) });
        }
    }
    return n;
}

// ---------------------------------------------------------------------------
// E09 -- nosp_ex_training_replay: two panels plus the provenance badge.
// ---------------------------------------------------------------------------
inline std::size_t TrainingReplayOverlayRects(bool curveAvailable, bool radarAvailable,
                                              const HudLayout& layout,
                                              std::span<NamedRect> out) noexcept {
    std::size_t n = 0;
    const auto push = [&](std::string_view name, const Rect& r) {
        if (n < out.size()) out[n++] = NamedRect{ name, r };
    };

    const float halfW = std::max(10.0f, (layout.sceneRect.w - 24.0f) * 0.5f);
    const float top = layout.sceneRect.y + 8.0f;
    const float badgeH = 62.0f;
    const float panelH = std::max(10.0f, layout.sceneRect.h - badgeH - 24.0f);

    push(curveAvailable ? "e09.curve" : "e09.curve-unavailable",
         Rect{ layout.sceneRect.x + 8.0f, top, halfW,
               curveAvailable ? panelH : 110.0f });
    push(radarAvailable ? "e09.radar" : "e09.radar-unavailable",
         Rect{ layout.sceneRect.x + 16.0f + halfW, top, halfW,
               radarAvailable ? panelH : 110.0f });
    push("e09.provenance",
         Rect{ layout.sceneRect.x, layout.sceneRect.y + layout.sceneRect.h - badgeH,
               layout.sceneRect.w, badgeH });
    return n;
}

// ---------------------------------------------------------------------------
// E10 -- nosp_ex_inference_rebuild: the phase bar and the unavailable badge.
// ---------------------------------------------------------------------------
inline std::size_t InferenceRebuildOverlayRects(bool badgeShown, std::string_view badgeText,
                                                const HudLayout& layout,
                                                std::span<NamedRect> out) noexcept {
    std::size_t n = 0;
    const auto push = [&](std::string_view name, const Rect& r) {
        if (n < out.size()) out[n++] = NamedRect{ name, r };
    };

    const Rect br = Inset(layout.bottomRight, 4.0f);
    push("e10.phase-bar", ClampInto(Rect{ br.x, br.y + br.h - 52.0f, br.w, 52.0f }, br));
    if (badgeShown) {
        const float w = BadgeWidth(badgeText, 14, std::max(0.0f, layout.topBand.w - 8.0f));
        push("e10.unavailable",
             Rect{ layout.topBand.x + layout.topBand.w - w - 4.0f, layout.topBand.y, w, 22.0f });
    }
    return n;
}

// ---------------------------------------------------------------------------
// E11 -- nosp_ex_instance_culling: three HUD lines and the unavailable badge.
// ---------------------------------------------------------------------------
inline std::size_t InstanceCullingOverlayRects(std::string_view line1, std::string_view line2,
                                               std::string_view line3, bool badgeShown,
                                               std::string_view badgeText,
                                               const HudLayout& layout,
                                               std::span<NamedRect> out) noexcept {
    std::size_t n = 0;
    const auto push = [&](std::string_view name, const Rect& r) {
        if (n < out.size()) out[n++] = NamedRect{ name, r };
    };

    if (badgeShown) {
        const float w = BadgeWidth(badgeText, 13, std::max(0.0f, layout.topBand.w - 8.0f));
        push("e11.unavailable",
             Rect{ layout.topBand.x + layout.topBand.w - w - 4.0f, layout.topBand.y, w, 22.0f });
    }
    const float maxW = std::max(0.0f, layout.bottomRight.w - 8.0f);
    push("e11.hud-line-1", TextRect(layout.bottomRight.x + 4.0f, layout.bottomRight.y + 4.0f,
                                    line1, 15, maxW));
    push("e11.hud-line-2", TextRect(layout.bottomRight.x + 4.0f, layout.bottomRight.y + 26.0f,
                                    line2, 15, maxW));
    push("e11.hud-line-3", TextRect(layout.bottomRight.x + 4.0f, layout.bottomRight.y + 48.0f,
                                    line3, 15, maxW));
    return n;
}

// ---------------------------------------------------------------------------
// E12 -- nosp_ex_compare_backends: the backend table and the unavailable badge.
// ---------------------------------------------------------------------------
inline std::size_t CompareBackendsOverlayRects(bool badgeShown, std::string_view badgeText,
                                               const HudLayout& layout,
                                               std::span<NamedRect> out) noexcept {
    std::size_t n = 0;
    const auto push = [&](std::string_view name, const Rect& r) {
        if (n < out.size()) out[n++] = NamedRect{ name, r };
    };

    const Rect slot = Inset(layout.sceneRect, 8.0f);
    push("e12.table", ClampInto(Rect{ slot.x, slot.y, slot.w, 160.0f }, slot));
    if (badgeShown) {
        const float w = BadgeWidth(badgeText, 14, std::max(0.0f, layout.topBand.w - 8.0f));
        push("e12.unavailable",
             Rect{ layout.topBand.x + layout.topBand.w - w - 4.0f, layout.topBand.y, w, 22.0f });
    }
    return n;
}

} // namespace nosp::render::example
