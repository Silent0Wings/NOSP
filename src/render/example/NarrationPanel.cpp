// NarrationPanel -- see include/nosp/render/example/NarrationPanel.hpp.

#include "nosp/render/example/NarrationPanel.hpp"

#include <algorithm>
#include <array>
#include <cstdarg>
#include <cstdio>
#include <cstring>
#include <ostream>

namespace nosp::render::example {

namespace {

/// Append `text` to `buffer`, never exceeding `capacity` characters. Returns the
/// new length and reports truncation through `truncated`.
std::size_t AppendBounded(std::array<char, kNarrationLineCapacity + 1>& buffer,
                          std::size_t length, std::string_view text,
                          bool& truncated) noexcept {
    for (const char c : text) {
        if (length >= kNarrationLineCapacity) {
            truncated = true;
            break;
        }
        buffer[length++] = c;
    }
    buffer[length] = '\0';
    return length;
}

void WriteJsonString(std::ostream& os, std::string_view text) {
    os << '"';
    for (const char raw : text) {
        const unsigned char c = static_cast<unsigned char>(raw);
        switch (c) {
            case '"': os << "\\\""; break;
            case '\\': os << "\\\\"; break;
            case '\b': os << "\\b"; break;
            case '\f': os << "\\f"; break;
            case '\n': os << "\\n"; break;
            case '\r': os << "\\r"; break;
            case '\t': os << "\\t"; break;
            default:
                if (c < 0x20) {
                    char escape[8];
                    std::snprintf(escape, sizeof(escape), "\\u%04x", static_cast<unsigned>(c));
                    os << escape;
                } else {
                    os << raw;
                }
                break;
        }
    }
    os << '"';
}

} // namespace

// ---------------------------------------------------------------------------
// NarrationSink
// ---------------------------------------------------------------------------

void NarrationSink::Clear() noexcept {
    for (Slot& slot : slots_) {
        slot.length = 0;
        slot.text[0] = '\0';
    }
    count_ = 0;
    truncated_ = false;
}

void NarrationSink::Line(std::string_view text) noexcept {
    if (count_ >= kMaxLines) {
        truncated_ = true;
        return;
    }
    Slot& slot = slots_[count_];
    slot.length = AppendBounded(slot.text, 0, text, truncated_);
    ++count_;
}

void NarrationSink::Field(std::string_view key, std::string_view value) noexcept {
    if (count_ >= kMaxLines) {
        truncated_ = true;
        return;
    }
    Slot& slot = slots_[count_];
    std::size_t length = AppendBounded(slot.text, 0, key, truncated_);
    length = AppendBounded(slot.text, length, " = ", truncated_);
    slot.length = AppendBounded(slot.text, length, value, truncated_);
    ++count_;
}

void NarrationSink::FieldF(std::string_view key, const char* format, ...) noexcept {
    if (format == nullptr) {
        Field(key, "<null format>");
        return;
    }
    // The value buffer is larger than a line, so a long value is truncated once,
    // on the line boundary, instead of being cut mid-number first.
    std::array<char, 192> value{};
    va_list args;
    va_start(args, format);
    const int written = std::vsnprintf(value.data(), value.size(), format, args);
    va_end(args);
    if (written < 0) {
        value[0] = '\0';
    }
    Field(key, std::string_view(value.data()));
}

std::string_view NarrationSink::Line(std::size_t index) const noexcept {
    if (index >= count_) return {};
    const Slot& slot = slots_[index];
    return std::string_view(slot.text.data(), slot.length);
}

std::size_t NarrationSink::ByteCount() const noexcept {
    std::size_t total = 0;
    for (std::size_t i = 0; i < count_; ++i) {
        total += slots_[i].length;
    }
    return total;
}

std::string NarrationSink::Joined(std::string_view separator) const {
    std::string result;
    for (std::size_t i = 0; i < count_; ++i) {
        if (i != 0) result.append(separator);
        result.append(Line(i));
    }
    return result;
}

void NarrationSink::WriteJsonArray(std::ostream& os) const {
    if (count_ == 0) {
        os << "[]";
        return;
    }
    os << '[';
    for (std::size_t i = 0; i < count_; ++i) {
        os << (i == 0 ? "\n    " : ",\n    ");
        WriteJsonString(os, Line(i));
    }
    os << "\n  ]";
}

// ---------------------------------------------------------------------------
// FitNarrationLine
// ---------------------------------------------------------------------------

std::string_view FitNarrationLine(std::string_view line, int fontSize,
                                  float maxWidth, PanelScratch& scratch) noexcept {
    // Fast path: the line already fits, return it unchanged (points at the
    // sink's own NUL-terminated storage, no copy).
    if (TextWidthUpperBound(line, fontSize) <= maxWidth) {
        return line;
    }

    // Look for the separator " = ".
    const std::string_view sep = " = ";
    const std::size_t sepPos = line.find(sep);

    if (sepPos == std::string_view::npos) {
        // No separator: fit the whole line into scratch.
        std::span<char> buffer = scratch.Reserve(line.size());
        if (buffer.empty()) return std::string_view{};
        return FitText(line, fontSize, maxWidth, buffer);
    }

    // With separator: keep the key and fit the value.
    const std::size_t prefixLen = sepPos + sep.size(); // key + " = "
    const std::string_view prefix = line.substr(0, prefixLen);
    const std::string_view value = line.substr(prefixLen);

    const float prefixWidth = TextWidthUpperBound(prefix, fontSize);
    const float minEllipsis = 3.0f * FontAdvanceUpperBound(fontSize);

    // If the prefix alone leaves no room for even "...", fit the whole line.
    if (prefixWidth + minEllipsis > maxWidth) {
        std::span<char> buffer = scratch.Reserve(line.size());
        if (buffer.empty()) return std::string_view{};
        return FitText(line, fontSize, maxWidth, buffer);
    }

    // Copy prefix + fitted value into scratch.
    std::span<char> buffer = scratch.Reserve(line.size());
    if (buffer.empty()) return std::string_view{};

    // Copy the prefix into the front of the buffer (it is guaranteed to fit
    // because prefixWidth <= maxWidth and the buffer is at least line.size()
    // characters, which is >= prefixLen).
    const std::size_t prefixCopy = std::min(prefixLen, buffer.size() - 1);
    std::memcpy(buffer.data(), prefix.data(), prefixCopy);
    buffer[prefixCopy] = '\0';

    // Fit the value into the remaining space.
    const float valueMax = maxWidth - prefixWidth;
    std::span<char> valueBuf = buffer.subspan(prefixCopy);
    const std::string_view fittedValue = FitText(value, fontSize, valueMax, valueBuf);

    // The returned view covers prefix + fittedValue, and is NUL-terminated
    // because FitText writes its own NUL.
    return std::string_view{ buffer.data(), prefixCopy + fittedValue.size() };
}

// ---------------------------------------------------------------------------
// LayoutNarrationLines
// ---------------------------------------------------------------------------

PanelLayout LayoutNarrationLines(const NarrationSink& sink, Rect area,
                                 const NarrationPanelStyle& style,
                                 std::span<PanelLine> out,
                                 PanelScratch& scratch) noexcept {
    PanelLayout layout;

    const float left   = area.x + style.padding;
    const float width  = area.w - 2.0f * style.padding;
    const float top    = area.y + style.headerTop + static_cast<float>(style.titleFontSize) + style.headerGap;
    const float bottom = area.y + area.h - style.bottomPadding;

    const std::size_t total = sink.LineCount();

    // Degenerate: no room or no lines.
    if (width <= 0.0f || style.lineHeight <= 0.0f) {
        layout.hidden = total;
        layout.rows = 0;
        layout.more = false;
        return layout;
    }

    // How many rows fit vertically?
    const int verticalCapacity = (bottom > top)
        ? static_cast<int>((bottom - top) / style.lineHeight)
        : 0;
    const std::size_t capacity = std::min(static_cast<std::size_t>(verticalCapacity), out.size());

    // How many source lines can we show? The "+N more" row costs one entry, so
    // when the list overflows, one entry is always kept back for it.
    std::size_t shown = std::min(total, capacity);
    const bool overflows = (shown < total);
    if (overflows && capacity >= 1) {
        shown = std::min(shown, capacity - 1);
    } else if (overflows) {
        shown = 0;
    }

    // Write the shown rows.
    float y = top;
    for (std::size_t i = 0; i < shown; ++i) {
        out[i].text = FitNarrationLine(sink.Line(i), style.textFontSize, width, scratch);
        out[i].rect = Rect{ left, y, width, style.lineHeight };
        y += style.lineHeight;
    }

    layout.rows = shown;
    layout.hidden = total - shown;

    // Build the "+N more" row. `PanelLayout::Shown()` subtracts this row from
    // `rows`, so `more` is set ONLY once the row is really on screen: a row that
    // could not be written -- or would not fit inside the panel -- leaves
    // `more == false` and the counts still add up (`Shown() + hidden == total`).
    if (layout.hidden > 0 && layout.rows < out.size() &&
        y + style.lineHeight <= bottom) {
        char moreText[32];
        std::snprintf(moreText, sizeof(moreText), "+%zu more", layout.hidden);
        const std::size_t moreLen = std::strlen(moreText);
        std::span<char> buffer = scratch.Reserve(moreLen);
        if (!buffer.empty()) {
            PanelLine& moreRow = out[layout.rows];
            moreRow.text = FitText(std::string_view(moreText, moreLen),
                                   style.textFontSize, width, buffer);
            moreRow.rect = Rect{ left, y, width, style.lineHeight };
            layout.moreRow = moreRow;
            ++layout.rows;
            layout.more = true;
        }
    }

    return layout;
}

// ---------------------------------------------------------------------------
// NarrationPanel::Draw
// ---------------------------------------------------------------------------

void NarrationPanel::Draw(const NarrationSink& sink, Rectangle area,
                          const NarrationPanelStyle& style) {
    if (!IsWindowReady() || area.width <= 0.0f || area.height <= 0.0f) return;

    DrawRectangleRec(area, style.background);
    DrawRectangleLinesEx(area, 1.0f, style.border);

    char header[64];
    std::snprintf(header, sizeof(header), "narration (%zu)", sink.LineCount());
    DrawText(header, static_cast<int>(area.x + style.padding),
             static_cast<int>(area.y + style.headerTop),
             style.titleFontSize, style.title);

    if (sink.Truncated()) {
        DrawText("[truncated]", static_cast<int>(area.x + area.width - 92.0f),
                 static_cast<int>(area.y + style.headerTop), style.titleFontSize,
                 Color{ 255, 190, 90, 255 });
    }

    // Pure layout: no Raylib, no heap.
    PanelScratch scratch;
    std::array<PanelLine, NarrationSink::kMaxLines + 1> lineBuf{};
    const Rect r{ area.x, area.y, area.width, area.height };
    const PanelLayout layout = LayoutNarrationLines(
        sink, r, style,
        std::span<PanelLine>(lineBuf.data(), lineBuf.size()), scratch);

    // Draw every row the layout produced (including "+N more").
    for (std::size_t i = 0; i < layout.rows; ++i) {
        const PanelLine& pl = lineBuf[i];
        if (pl.text.empty()) continue;
        DrawText(pl.text.data(),
                 static_cast<int>(pl.rect.x),
                 static_cast<int>(pl.rect.y),
                 style.textFontSize, style.text);
    }
}

} // namespace nosp::render::example
