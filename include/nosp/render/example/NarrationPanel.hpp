#pragma once

// NarrationPanel -- what the code is doing at this step, with real values.
//
//   * `NarrationSink` is the model-facing half. It is a fixed-capacity line
//     sink: a model narrates its live inputs and outputs (real numbers, not
//     prose) every step, and the sink copies the text into fixed storage so the
//     framework's zero-per-frame-allocation gate holds (plan section 2.3).
//     Nothing in this class ever touches the heap.
//   * `NarrationPanel` is the view-facing half: it draws the accumulated lines.
//
// Because the panel text is exactly the text the model produced, the on-screen
// narration and the `S` snapshot / `--verify` output cannot disagree.

#include "raylib.h"

#include "nosp/render/example/HudLayout.hpp"

#include <array>
#include <cstddef>
#include <iosfwd>
#include <span>
#include <string>
#include <string_view>

namespace nosp::render::example {

inline constexpr std::size_t kNarrationLineCapacity = 96;
inline constexpr std::size_t kNarrationMaxLines = 48;

// `%zu` is how this repository prints `size_t`. MinGW's default format archetype
// is the MSVCRT one, which does not know `%zu`, so the checker is pointed at the
// ANSI archetype that MinGW's ANSI stdio (selected for these targets by
// `__USE_MINGW_ANSI_STDIO=1`) actually implements. Elsewhere the usual `printf`
// archetype is correct.
#if defined(__MINGW32__)
#define NOSP_NARRATION_FORMAT_ATTRIBUTE __attribute__((format(gnu_printf, 3, 4)))
#elif defined(__GNUC__) || defined(__clang__)
#define NOSP_NARRATION_FORMAT_ATTRIBUTE __attribute__((format(printf, 3, 4)))
#else
#define NOSP_NARRATION_FORMAT_ATTRIBUTE
#endif

/// A bounded, allocation-free text sink: `kMaxLines` lines of at most
/// `kLineCapacity` characters each. Text that overflows is truncated on a line
/// boundary and `Truncated()` reports it, so a long value can never corrupt a
/// neighbouring line or silently vanish.
class NarrationSink {
public:
    static constexpr std::size_t kLineCapacity = kNarrationLineCapacity;
    static constexpr std::size_t kMaxLines = kNarrationMaxLines;

    /// Drop every line. Keeps capacity (there is nothing to release).
    void Clear() noexcept;

    /// Append one line of raw text.
    void Line(std::string_view text) noexcept;

    /// Append `key` + separator + `value` on one line.
    void Field(std::string_view key, std::string_view value) noexcept;

    /// `Field` with a printf-formatted value, so a model can print a live number
    /// without building a std::string first:
    ///
    ///     out.FieldF("cost", "%.4f", cost);
    ///
    /// This is the function examples should prefer: it is the one that keeps
    /// narration allocation-free.
    void FieldF(std::string_view key, const char* format, ...) noexcept
        NOSP_NARRATION_FORMAT_ATTRIBUTE;

    [[nodiscard]] std::size_t LineCount() const noexcept { return count_; }

    /// The line at `index`, or an empty view when out of range. The backing
    /// storage is always NUL-terminated, so `data()` is safe to hand to
    /// `DrawText`.
    [[nodiscard]] std::string_view Line(std::size_t index) const noexcept;

    /// True when at least one line was truncated, or when a line was dropped
    /// because the sink was full.
    [[nodiscard]] bool Truncated() const noexcept { return truncated_; }

    /// Total number of characters stored across all lines.
    [[nodiscard]] std::size_t ByteCount() const noexcept;

    /// Every line joined by `separator`. Allocates: snapshot and report use only.
    [[nodiscard]] std::string Joined(std::string_view separator = "\n") const;

    /// Write the lines as a JSON array of strings (deterministic: no timestamp,
    /// no pointer, no map iteration order).
    void WriteJsonArray(std::ostream& os) const;

private:
    struct Slot {
        std::array<char, kLineCapacity + 1> text{};
        std::size_t length = 0;
    };

    std::array<Slot, kMaxLines> slots_{};
    std::size_t count_ = 0;
    bool truncated_ = false;
};

struct NarrationPanelStyle {
    Color background{ 18, 20, 26, 235 };
    Color border{ 70, 80, 100, 255 };
    Color title{ 150, 200, 255, 255 };
    Color text{ 214, 220, 232, 255 };
    int titleFontSize = 15;
    int textFontSize = 13;
    float lineHeight = 17.0f;

    // --- geometry, shared by Draw and LayoutNarrationLines -------------------
    // Both read these fields, so the pure layout and the drawn panel cannot
    // disagree about where a row goes or how wide the text column is.
    float padding = 8.0f;       // inner padding, left and right
    float headerTop = 6.0f;     // y of the title, relative to `area.y`
    float headerGap = 6.0f;     // gap between the title box and the first row
    float bottomPadding = 4.0f; // left below the last row
};

/// The narration panel's pure layout: every sink line fitted to the text column
/// (the `key` is kept, the value ellipsised), placed in reading order, and rows
/// that do not fit vertically counted into a trailing `+N more` row.
///
/// `out` and `scratch` are caller-owned fixed storage, so this allocates nothing,
/// calls no Raylib function and needs no window. A line that did not have to be
/// shortened points straight at the sink's own (NUL-terminated) storage.
[[nodiscard]] PanelLayout LayoutNarrationLines(const NarrationSink& sink, Rect area,
                                               const NarrationPanelStyle& style,
                                               std::span<PanelLine> out,
                                               PanelScratch& scratch) noexcept;

/// Fit one `key = value` narration line into `maxWidth`: the key is kept whole and
/// the value is ellipsised into the width that is left. When even that cannot be
/// done (the key alone overflows the column) the whole line is fitted with
/// `FitText`, which keeps the start of the key and ends in "...". Returns the
/// original view when nothing had to be shortened -- no copy in the common case --
/// and otherwise a view into `scratch`, or an empty view when the scratch is
/// exhausted. Never allocates, never calls Raylib.
[[nodiscard]] std::string_view FitNarrationLine(std::string_view line, int fontSize,
                                                float maxWidth,
                                                PanelScratch& scratch) noexcept;

/// Draws a `NarrationSink` inside `area`. No-op when no window is ready, so it
/// is safe to call from a headless path. Every line it draws comes from
/// `LayoutNarrationLines`, so no glyph is ever cut by the column edge.
class NarrationPanel {
public:
    static void Draw(const NarrationSink& sink, Rectangle area,
                     const NarrationPanelStyle& style = {});
};

} // namespace nosp::render::example

#undef NOSP_NARRATION_FORMAT_ATTRIBUTE
