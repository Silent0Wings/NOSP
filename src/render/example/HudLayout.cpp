// HudLayout -- see include/nosp/render/example/HudLayout.hpp.

#include "nosp/render/example/HudLayout.hpp"

#include <algorithm>
#include <cmath>
#include <cstring>

namespace nosp::render::example {

bool Intersects(const Rect& a, const Rect& b) noexcept {
    // Open intervals: rectangles that only share an edge do not overlap.
    return a.x < b.x + b.w && a.x + a.w > b.x && a.y < b.y + b.h && a.y + a.h > b.y;
}

bool Contains(const Rect& outer, const Rect& inner) noexcept {
    return inner.x >= outer.x && inner.y >= outer.y &&
           inner.x + inner.w <= outer.x + outer.w && inner.y + inner.h <= outer.y + outer.h;
}

HudLayout ComputeHudLayout(float width, float height, bool panelsHidden) noexcept {
    HudLayout layout;
    layout.width = width;
    layout.height = height;
    layout.panelsHidden = panelsHidden;

    const float W = std::max(0.0f, width);
    const float H = std::max(0.0f, height);

    // --- shell chrome (identical to ExampleShell::DrawShellHud's literals) ---
    layout.pipelineStrip = Rect{ 8.0f, 6.0f, W - 16.0f, 26.0f };
    // PipelineStrip::Draw places its detail line at area.y + area.height + 3
    // (y 35), font 13, so the function line spans y 34..50.
    layout.functionLine = Rect{ 8.0f, 34.0f, W - 16.0f, 16.0f };
    layout.statusLine = Rect{ 8.0f, 62.0f, W - 16.0f, 16.0f };
    layout.redBanner = Rect{ 8.0f, 84.0f, W - 16.0f, 16.0f };

    const float panelTop = 106.0f;
    const float fullHeight = std::max(40.0f, H - panelTop - 26.0f); // H - 132
    const float colWidth = std::clamp(W * 0.26f, 260.0f, 440.0f);
    const float invHeight = std::max(40.0f, fullHeight * 0.55f);

    if (panelsHidden) {
        layout.narration = Rect{};
        layout.invariants = Rect{};
    } else {
        layout.narration = Rect{ 8.0f, panelTop, colWidth, fullHeight };
        layout.invariants = Rect{ W - 8.0f - colWidth, panelTop, colWidth, invHeight };
    }

    layout.keyHint = Rect{ 8.0f, H - 44.0f, W - 16.0f, 22.0f };
    layout.footer = Rect{ 8.0f, H - 20.0f, W - 16.0f, 13.0f };

    // --- free slots ----------------------------------------------------------
    const float sceneBottom = H - 44.0f; // the top of the key-hint band
    const float sceneX = panelsHidden ? 8.0f : (8.0f + colWidth);
    const float sceneW = panelsHidden ? (W - 16.0f) : (W - 16.0f - 2.0f * colWidth);
    layout.sceneRect = Rect{ sceneX, panelTop, sceneW, sceneBottom - panelTop };

    // The band the red banner occupies; free only while no banner is showing.
    layout.topBand = Rect{ 8.0f, 84.0f, W - 16.0f, 20.0f };

    // The bottom 44 px of the scene column.
    layout.bottomCentre = Rect{ sceneX, sceneBottom - 44.0f, sceneW, 44.0f };

    // Below the invariant column: the wider region spans left to the scene's
    // left edge so bottom-right plots wider than the invariant column fit.
    const float invBottom = panelsHidden ? panelTop : (panelTop + invHeight);
    layout.bottomRight =
        Rect{ sceneX, invBottom, W - 16.0f - sceneX, sceneBottom - invBottom };
    layout.rightBelowInvariants =
        Rect{ W - 8.0f - (panelsHidden ? 0.0f : colWidth), invBottom,
              panelsHidden ? 0.0f : colWidth, sceneBottom - invBottom };

    layout.reserved_ = { layout.pipelineStrip, layout.functionLine, layout.statusLine,
                         layout.redBanner,    layout.narration,    layout.invariants,
                         layout.keyHint,      layout.footer };
    return layout;
}

float HudScaleFor(float pixelWidth, float pixelHeight) noexcept {
    // `!(x > 0)` also catches NaN.
    if (!(pixelWidth > 0.0f) || !(pixelHeight > 0.0f)) return 1.0f;
    const float ratio = std::min(pixelWidth / kHudDesignWidth, pixelHeight / kHudDesignHeight);
    const float snapped = std::floor(ratio * 2.0f) * 0.5f;
    return std::clamp(snapped, 1.0f, kHudMaxScale);
}

HudLayout ComputeScaledHudLayout(float pixelWidth, float pixelHeight,
                                 bool panelsHidden) noexcept {
    const float scale = HudScaleFor(pixelWidth, pixelHeight);
    HudLayout layout = ComputeHudLayout(pixelWidth / scale, pixelHeight / scale, panelsHidden);
    layout.scale = scale;
    return layout;
}

namespace {

// Frozen per-size maximum single-character advance of the default font, sizes
// 11..18. Calibrated by tests/render/test_font_calibration.cpp (the test fails
// if a font ever measures wider). Measured 2026-10-07 (7.00, 8.00, 9.00, 9.00,
// 10.00, 11.00, 11.00, 12.00 px); padded by 1 px so a sub-pixel rounding change
// cannot flip the gate.
constexpr float kDefaultFontMaxAdvance[8] = {
    8.0f,  // size 11
    9.0f,  // size 12
    10.0f, // size 13
    10.0f, // size 14
    11.0f, // size 15
    12.0f, // size 16
    12.0f, // size 17
    13.0f, // size 18
};

} // namespace

float FontAdvanceUpperBound(int fontSize) noexcept {
    const int clamped = std::clamp(fontSize, 11, 18);
    return kDefaultFontMaxAdvance[clamped - 11];
}

float TextWidthUpperBound(std::string_view text, int fontSize) noexcept {
    return FontAdvanceUpperBound(fontSize) * static_cast<float>(text.size());
}

std::string_view FitText(std::string_view text, int fontSize, float maxWidth,
                         std::span<char> out) noexcept {
    constexpr std::string_view kEllipsis = "...";
    if (out.empty()) return std::string_view{};
    const float advance = FontAdvanceUpperBound(fontSize);
    const std::size_t cap = out.size() - 1; // reserve one byte for the NUL

    if (advance <= 0.0f) {
        out[0] = '\0';
        return std::string_view{ out.data(), 0 };
    }

    const std::size_t fitChars =
        static_cast<std::size_t>(std::max(0.0f, maxWidth) / advance);

    if (text.size() <= fitChars) {
        const std::size_t n = std::min(text.size(), cap);
        std::memcpy(out.data(), text.data(), n);
        out[n] = '\0';
        return std::string_view{ out.data(), n };
    }

    // Truncated: keep a prefix and append the ellipsis.
    const std::size_t ellLen = kEllipsis.size();
    std::size_t prefixLen = (fitChars > ellLen) ? std::min(text.size(), fitChars - ellLen) : 0;
    if (prefixLen > cap) prefixLen = cap;
    const std::size_t ellCount = std::min(ellLen, cap - prefixLen);
    std::memcpy(out.data(), text.data(), prefixLen);
    std::memcpy(out.data() + prefixLen, kEllipsis.data(), ellCount);
    const std::size_t total = prefixLen + ellCount;
    out[total] = '\0';
    return std::string_view{ out.data(), total };
}

std::span<char> PanelScratch::Reserve(std::size_t maxLength) noexcept {
    // The NUL lands in the byte after the text, so a caller may hand the whole
    // span to FitText and use the result as a C string.
    const std::size_t need = maxLength + 1;
    if (need > kCapacity - used_) return std::span<char>{};
    char* const out = bytes_.data() + used_;
    used_ += need;
    out[0] = '\0';
    return std::span<char>(out, need);
}

std::size_t WrapText(std::string_view text, int fontSize, float maxWidth,
                     std::size_t maxLines, PanelScratch& scratch,
                     std::span<std::string_view> outLines) noexcept {
    const std::size_t lineSlots = std::min(maxLines, outLines.size());
    if (lineSlots == 0 || text.empty()) return 0;

    const float advance = FontAdvanceUpperBound(fontSize);
    const std::size_t fitChars =
        (advance > 0.0f)
            ? static_cast<std::size_t>(std::max(0.0f, maxWidth) / advance)
            : 0;

    std::size_t line = 0;
    std::size_t pos = 0;
    while (pos < text.size() && line < lineSlots) {
        // A wrapped line never starts with the space it broke on.
        while (pos < text.size() && text[pos] == ' ') ++pos;
        if (pos >= text.size()) break;

        const std::string_view rest = text.substr(pos);

        // The last available line absorbs the remainder, visibly shortened with
        // "..." when it still does not fit: that is the only place text is lost.
        if (line + 1 == lineSlots || fitChars == 0) {
            std::span<char> buffer = scratch.Reserve(rest.size());
            if (buffer.empty()) break;
            outLines[line] = FitText(rest, fontSize, maxWidth, buffer);
            ++line;
            break;
        }

        // A full line holds whole words only, so nothing is dropped: the longest
        // prefix that fits, cut back to the last space when there is one. A
        // single word wider than the line is split at a character boundary.
        std::size_t take = std::min(rest.size(), fitChars);
        if (take < rest.size()) {
            const std::size_t space = rest.rfind(' ', take);
            if (space != std::string_view::npos && space > 0) take = space;
        }

        std::span<char> buffer = scratch.Reserve(take);
        if (buffer.empty()) break;
        std::memcpy(buffer.data(), rest.data(), take);
        buffer[take] = '\0';
        outLines[line] = std::string_view(buffer.data(), take);
        ++line;
        pos += take;
    }
    return line;
}

} // namespace nosp::render::example
