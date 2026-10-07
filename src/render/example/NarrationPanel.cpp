// NarrationPanel -- see include/nosp/render/example/NarrationPanel.hpp.

#include "nosp/render/example/NarrationPanel.hpp"

#include <cstdarg>
#include <cstdio>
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

void NarrationPanel::Draw(const NarrationSink& sink, Rectangle area,
                          const NarrationPanelStyle& style) {
    if (!IsWindowReady() || area.width <= 0.0f || area.height <= 0.0f) return;

    DrawRectangleRec(area, style.background);
    DrawRectangleLinesEx(area, 1.0f, style.border);

    char header[64];
    std::snprintf(header, sizeof(header), "narration (%zu)", sink.LineCount());
    DrawText(header, static_cast<int>(area.x + 8.0f), static_cast<int>(area.y + 6.0f),
             style.titleFontSize, style.title);

    if (sink.Truncated()) {
        DrawText("[truncated]", static_cast<int>(area.x + area.width - 92.0f),
                 static_cast<int>(area.y + 6.0f), style.titleFontSize,
                 Color{ 255, 190, 90, 255 });
    }

    float y = area.y + 6.0f + static_cast<float>(style.titleFontSize) + 6.0f;
    const float bottom = area.y + area.height - 4.0f;
    for (std::size_t i = 0; i < sink.LineCount() && y + style.lineHeight <= bottom; ++i) {
        const std::string_view line = sink.Line(i);
        // The sink's storage is always NUL-terminated, so DrawText is safe.
        DrawText(line.data(), static_cast<int>(area.x + 8.0f), static_cast<int>(y),
                 style.textFontSize, style.text);
        y += style.lineHeight;
    }
}

} // namespace nosp::render::example
