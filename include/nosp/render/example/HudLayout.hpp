#pragma once

// HudLayout -- the shell-owned HUD layout, delivered to every example view.
//
// The shell reserves a fixed set of screen regions (the pipeline strip, the
// status line, the red-invariant banner, the two side columns, the key hint and
// the snapshot footer). Views never use a literal screen coordinate for HUD
// text: they place their overlays inside one of the named FREE SLOTS below, so
// no example overlay can ever collide with a shell panel.
//
// Everything in this header is a pure function of (width, height, panelsHidden)
// and model state: it is testable without a window, without a GPU and without
// Raylib. `ComputeHudLayout` is called only on resize and on the TAB toggle, so
// the per-frame path never recomputes it, and `FitText` writes into a
// caller-owned buffer (zero per-frame allocation).
//
// Geometry reference (the literal values, pinned at 1280x720 in the unit test):
//   pipelineStrip   {8, 6,  W-16, 26}     the stage strip
//   functionLine    {8, 34, W-16, 16}     PipelineStrip's detail line
//   statusLine      {8, 62, W-16, 16}     font 16
//   redBanner       {8, 84, W-16, 16}     font 16 (only when an invariant is red)
//   narration       {8, 106, colW, H-132}
//   invariants      {W-8-colW, 106, colW, 0.55*(H-132)}
//   keyHint         {8, H-44, W-16, 22}
//   footer          {8, H-20, W-16, 13}
//   colW            = clamp(0.26*W, 260, 440)
//
// Free slots:
//   sceneRect        the centre column between the two panels (widens when hidden)
//   topBand          {8, 84, W-16, 20} -- the band the red banner occupies when a
//                    failure is showing; views may draw here only when no banner
//                    is showing (the shell draws the banner AFTER the view, so a
//                    slip is covered rather than covering shell text)
//   bottomCentre     the bottom band of sceneRect (44 px tall)
//   bottomRight      below the invariant column, spanning left to the scene edge
//   rightBelowInvariants  strictly below the invariant column's own width

#include <array>
#include <cstddef>
#include <span>
#include <string_view>

namespace nosp::render::example {

/// Axis-aligned rectangle in screen pixels.
struct Rect {
    float x = 0.0f;
    float y = 0.0f;
    float w = 0.0f;
    float h = 0.0f;
};

/// Open-interval intersection: rectangles that only share an edge do NOT count.
[[nodiscard]] bool Intersects(const Rect& a, const Rect& b) noexcept;

/// True when `inner` lies entirely inside `outer` (edges may coincide).
[[nodiscard]] bool Contains(const Rect& outer, const Rect& inner) noexcept;

/// The complete shell-owned layout. Read-only for views; recomputed only by
/// `ComputeHudLayout` (on resize / TAB), never per frame.
struct HudLayout {
    float width = 0.0f;
    float height = 0.0f;
    bool panelsHidden = false;

    // --- reserved by the shell (views must not draw here) -------------------
    Rect pipelineStrip{};
    Rect functionLine{};
    Rect statusLine{};
    Rect redBanner{};
    Rect narration{};
    Rect invariants{};
    Rect keyHint{};
    Rect footer{};

    // --- free slots for the view -------------------------------------------
    Rect sceneRect{};
    Rect topBand{};
    Rect bottomCentre{};
    Rect bottomRight{};
    Rect rightBelowInvariants{};

    /// The 8 reserved rects, in a stable order (pipelineStrip, functionLine,
    /// statusLine, redBanner, narration, invariants, keyHint, footer).
    [[nodiscard]] std::span<const Rect> Reserved() const noexcept {
        return std::span<const Rect>(reserved_.data(), reserved_.size());
    }

private:
    std::array<Rect, 8> reserved_{};

    friend HudLayout ComputeHudLayout(float width, float height,
                                      bool panelsHidden) noexcept;
};

[[nodiscard]] HudLayout ComputeHudLayout(float width, float height,
                                         bool panelsHidden) noexcept;

/// A named overlay rectangle a view declares for the current model state, in
/// screen pixels. The name identifies it for diagnostics and for the collision
/// test (e.g. "e02.unavailable").
struct NamedRect {
    std::string_view name{};
    Rect rect{};
};

/// Frozen per-size maximum single-character advance (pixels) of Raylib's default
/// font, for font sizes 11..18. Calibrated by tests/render/test_font_calibration.cpp,
/// which fails if the measured advance ever exceeds these values.
[[nodiscard]] float FontAdvanceUpperBound(int fontSize) noexcept;

/// Conservative upper bound on the pixel width of `text` at `fontSize`: the
/// frozen per-size maximum advance times the character count. No Raylib call, no
/// allocation; usable headlessly.
[[nodiscard]] float TextWidthUpperBound(std::string_view text, int fontSize) noexcept;

/// Write `text` into the caller-owned `out` buffer (always NUL-terminated),
/// ellipsising with "..." when it does not fit within `maxWidth` (measured with
/// `TextWidthUpperBound`). Returns the view of the written text. `out` must hold
/// at least one byte; when it is too small the result is clamped to it. No
/// allocation, no Raylib call.
[[nodiscard]] std::string_view FitText(std::string_view text, int fontSize,
                                       float maxWidth, std::span<char> out) noexcept;

} // namespace nosp::render::example
