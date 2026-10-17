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
    /// Logical size: every rect below is in logical pixels. On screen they are
    /// multiplied by `scale` (see `ComputeScaledHudLayout`, `HudScaleScope`).
    float width = 0.0f;
    float height = 0.0f;
    bool panelsHidden = false;
    /// Device pixels per logical pixel. 1 at the 1280x720 design size, so a
    /// layout from plain `ComputeHudLayout` draws exactly as before.
    float scale = 1.0f;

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

/// The HUD design size. Windows at or below it draw the HUD 1:1.
inline constexpr float kHudDesignWidth = 1280.0f;
inline constexpr float kHudDesignHeight = 720.0f;
inline constexpr float kHudMaxScale = 4.0f;

/// UI scale for a window of `pixelWidth` x `pixelHeight` device pixels: the
/// smaller of the two ratios to the design size, snapped DOWN to a 0.5 step
/// (the default font is a bitmap font, and half steps keep its glyphs even),
/// clamped to [1, kHudMaxScale]. Snapping down means the logical layout is
/// never smaller than 1280x720, the size every overlay is tested at.
[[nodiscard]] float HudScaleFor(float pixelWidth, float pixelHeight) noexcept;

/// `ComputeHudLayout` at the logical size (pixels / HudScaleFor) with `scale`
/// set, so the HUD grows with the window instead of shrinking to a corner.
[[nodiscard]] HudLayout ComputeScaledHudLayout(float pixelWidth, float pixelHeight,
                                               bool panelsHidden) noexcept;

/// A named overlay rectangle a view declares for the current model state, in
/// screen pixels. The name identifies it for diagnostics and for the collision
/// test (e.g. "e02.unavailable").
struct NamedRect {
    std::string_view name{};
    Rect rect{};
    std::string_view parent{};  ///< box this rect must stay inside (empty = free-standing)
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

// ---------------------------------------------------------------------------
// Panel text fitting (plan_example_panel_text_fitting.md)
// ---------------------------------------------------------------------------
// The narration and invariant panels must never cut a glyph: every line they draw
// is fitted to its column first, and rows that do not fit vertically are counted
// on screen instead of being dropped silently. The pieces below are the pure,
// Raylib-free half of that: an allocation-free arena for the fitted strings, the
// laid-out line record both panels hand to their draw loop, the shared geometry
// numbers, and the word-wrap helper. All of it is testable without a window, a
// GPU or Raylib (tests/render/test_panel_text_fitting.cpp), and the panels draw
// ONLY from what these functions produce, so the on-screen text and the headless
// claim cannot disagree.

/// A fixed, allocation-free arena of NUL-terminated string storage. The panel
/// layout functions copy every fitted (or wrapped) string here, so a laid-out
/// line stays valid until the next `Reset()`. It is a plain stack object: no
/// heap, no `std::string`, nothing to release.
class PanelScratch {
public:
    /// Total string storage in one arena, in bytes.
    static constexpr std::size_t kCapacity = 16384;

    /// Return the arena to empty. The same bytes are handed out again.
    void Reset() noexcept { used_ = 0; }

    /// Reserve `maxLength + 1` bytes (the extra byte holds the NUL) and return
    /// them, or an empty span when the arena has no room left. The returned span
    /// starts NUL-terminated, so it is safe to hand straight to `FitText`.
    [[nodiscard]] std::span<char> Reserve(std::size_t maxLength) noexcept;

    [[nodiscard]] std::size_t Used() const noexcept { return used_; }
    [[nodiscard]] std::size_t Remaining() const noexcept { return kCapacity - used_; }

private:
    std::array<char, kCapacity> bytes_{};
    std::size_t used_ = 0;
};

/// One laid-out panel line: the text to draw and the row it occupies, in screen
/// pixels. `text` is NUL-terminated (it points either at the source storage, which
/// the panels already keep NUL-terminated, or into the layout's `PanelScratch`),
/// so `text.data()` is safe to hand to `DrawText`.
struct PanelLine {
    std::string_view text{};
    Rect rect{};
};

/// What one panel's pure layout produced.
struct PanelLayout {
    /// Entries written into the caller's span, INCLUDING the "+N more" row.
    std::size_t rows = 0;
    /// Source rows that did not fit vertically. `Shown() + hidden` is always the
    /// panel's total source row count.
    std::size_t hidden = 0;
    /// True when a "+N more" row was written as the last entry.
    bool more = false;
    /// Valid only when `more`: the "+N more" row (its `text` is "hidden"-derived).
    PanelLine moreRow{};

    /// Source rows actually on screen (the "+N more" row is not a source row).
    [[nodiscard]] std::size_t Shown() const noexcept { return rows - (more ? 1u : 0u); }
};

/// Word-wrap `text` into at most `maxLines` lines, each at most `maxWidth` pixels
/// wide by `TextWidthUpperBound`. Breaks on spaces; a single word wider than the
/// line is split at a character boundary, never left over-width. Each line is
/// copied into `scratch` (NUL-terminated) and published through `outLines[i]`; the
/// return value is the number of lines written.
///
/// Only the LAST available line may be shortened, and then it is ellipsised with
/// `FitText`, so wrapping never silently drops text: everything that does not fit
/// on a full line moves to the next one, and a text that outgrows `maxLines` ends
/// visibly with "...".
[[nodiscard]] std::size_t WrapText(std::string_view text, int fontSize, float maxWidth,
                                   std::size_t maxLines, PanelScratch& scratch,
                                   std::span<std::string_view> outLines) noexcept;

} // namespace nosp::render::example
