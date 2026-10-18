// InvariantPanel -- see include/nosp/render/example/InvariantPanel.hpp.

#include "nosp/render/example/InvariantPanel.hpp"

#include "nosp/render/example/StepPlayer.hpp"

#include <algorithm>
#include <cstdio>

namespace nosp::render::example {

namespace {

const InvariantResult kEmptyResult{};

std::size_t CopyBounded(std::array<char, InvariantRegistry::kNameCapacity + 1>& buffer,
                        std::string_view text) noexcept {
    const std::size_t length = std::min(text.size(), InvariantRegistry::kNameCapacity);
    std::copy_n(text.data(), length, buffer.data());
    buffer[length] = '\0';
    return length;
}

} // namespace

void InvariantRegistry::Add(std::string_view name, InvariantCheck check) {
    if (count_ >= kMaxInvariants) {
        overflow_ = true;
        return;
    }
    Entry& entry = entries_[count_];
    entry.nameLength = CopyBounded(entry.name, name);
    entry.check = std::move(check);
    ++count_;
}

std::string_view InvariantRegistry::Name(std::size_t index) const noexcept {
    if (index >= count_) return {};
    return std::string_view(entries_[index].name.data(), entries_[index].nameLength);
}

void InvariantRegistry::EvaluateAll(std::size_t step) {
    ++serial_;
    evaluatedStep_ = step;
    resultCount_ = count_;
    for (std::size_t i = 0; i < count_; ++i) {
        Entry& entry = entries_[i];
        // Default-construct first: building the "missing check" detail eagerly
        // would allocate on every evaluation, and this runs after every step.
        CheckResult result;
        if (entry.check) {
            result = entry.check();
        } else {
            result.detail.assign("no check registered");
        }
        const std::size_t detailLength =
            std::min(result.detail.size(), kDetailCapacity);
        std::copy_n(result.detail.data(), detailLength, details_[i].data());
        details_[i][detailLength] = '\0';

        InvariantResult& out = results_[i];
        out.name = std::string_view(entry.name.data(), entry.nameLength);
        out.detail = std::string_view(details_[i].data(), detailLength);
        out.status = result.status;
        out.step = step;
    }
}

const InvariantResult& InvariantRegistry::Result(std::size_t index) const noexcept {
    if (index >= resultCount_) return kEmptyResult;
    return results_[index];
}

bool InvariantRegistry::AllPass() const noexcept {
    return FailureCount() == 0;
}

std::size_t InvariantRegistry::PassCount() const noexcept {
    std::size_t passes = 0;
    for (std::size_t i = 0; i < resultCount_; ++i) {
        if (results_[i].status == CheckStatus::Pass) ++passes;
    }
    return passes;
}

std::size_t InvariantRegistry::FailureCount() const noexcept {
    std::size_t failures = 0;
    for (std::size_t i = 0; i < resultCount_; ++i) {
        if (results_[i].status == CheckStatus::Fail) ++failures;
    }
    return failures;
}

std::size_t InvariantRegistry::NotApplicableCount() const noexcept {
    std::size_t n = 0;
    for (std::size_t i = 0; i < resultCount_; ++i) {
        if (results_[i].status == CheckStatus::NotApplicable) ++n;
    }
    return n;
}

const InvariantResult* InvariantRegistry::FirstFailure() const noexcept {
    for (std::size_t i = 0; i < resultCount_; ++i) {
        if (results_[i].status == CheckStatus::Fail) return &results_[i];
    }
    return nullptr;
}

PanelLayout LayoutInvariantRows(const InvariantRegistry& registry, Rect area,
                                const InvariantPanelStyle& style,
                                std::span<InvariantRowLayout> out,
                                PanelScratch& scratch) noexcept {
    PanelLayout layout{};
    const std::size_t total = registry.ResultCount();

    // The full width available inside the panel, and the column geometry every
    // row is laid out against. The style is the single source for these, so the
    // pure layout and Draw can never disagree.
    const float left = area.x + style.padding;
    const float width = area.w - 2.0f * style.padding;
    const float nameWidth = width - style.tagWidth;
    const float detailWidth = width - style.detailIndent;
    const float top = area.y + style.headerTop +
                      static_cast<float>(style.titleFontSize) + style.headerGap;
    const float bottom = area.y + area.h - style.bottomPadding;

    // Geometry that does not make sense yields an empty, fully-hidden layout:
    // never a clipped name, never a clipped detail.
    if (width <= 0.0f || nameWidth <= 0.0f || detailWidth <= 0.0f) {
        layout.hidden = total;
        layout.rows = 0;
        layout.more = false;
        return layout;
    }

    // Row height of source row i, from the wrapped detail line count (1 or 2).
    const auto detailLineCount = [&](std::string_view detail) noexcept -> std::size_t {
        if (detail.empty()) return 1;
        const std::size_t lines = (TextWidthUpperBound(detail, style.rowFontSize) > detailWidth)
                                      ? 2u
                                      : 1u;
        return std::min<std::size_t>(lines, kInvariantDetailMaxLines);
    };
    const auto rowHeight = [&](std::size_t i) noexcept -> float {
        return style.nameLineHeight +
               style.detailLineHeight *
                   static_cast<float>(detailLineCount(registry.Result(i).detail)) +
               style.rowGap;
    };
    const float moreRowHeight = style.nameLineHeight + style.detailLineHeight + style.rowGap;

    // Greedy vertical fit from the top, using each source row's true height.
    std::size_t shown = 0;
    float y = top;
    while (shown < total && y + rowHeight(shown) <= bottom) {
        y += rowHeight(shown);
        ++shown;
    }
    bool more = (shown < total);
    if (more) {
        // The "+N more" row must fit after the last drawn row and costs one
        // entry of `out`.
        const std::size_t capacity = (out.size() >= 1) ? out.size() - 1 : 0;
        std::size_t k = 0;
        float yy = top;
        while (k < total && k < capacity &&
               yy + rowHeight(k) + moreRowHeight <= bottom) {
            yy += rowHeight(k);
            ++k;
        }
        shown = k;
        y = yy;
        more = (shown < total) && (out.size() >= 1);
    }

    // Write the shown rows into `out`: every string is fitted (names) or wrapped
    // (details) into the caller-owned scratch arena first, so the drawn text is
    // never cut mid-glyph by a column edge. `y` restarts at `top`: the fit loops
    // above only decided HOW MANY rows fit, they did not place any.
    y = top;
    const std::size_t rowSlots = std::min(shown, out.size());
    for (std::size_t i = 0; i < rowSlots; ++i) {
        const InvariantResult& result = registry.Result(i);
        InvariantRowLayout& row = out[i];

        std::span<char> nameBuffer = scratch.Reserve(result.name.size());
        row.name = FitText(result.name, style.rowFontSize, nameWidth, nameBuffer);

        std::array<std::string_view, kInvariantDetailMaxLines> lines{};
        row.detailLines = WrapText(result.detail, style.rowFontSize, detailWidth,
                                   kInvariantDetailMaxLines, scratch, lines);
        row.detail = lines;
        row.status = result.status;
        row.rect = Rect{ left, y, width, rowHeight(i) };
        y += rowHeight(i);
    }

    layout.rows = rowSlots;
    layout.hidden = total - rowSlots;
    // The header contract is Shown() + hidden == total, and `Shown()` subtracts
    // the "+N more" row from `rows`. So `more` is true ONLY when that row is
    // really about to be written as out[layout.rows] AND it fits inside the
    // panel: a degenerate `out` span or a panel too short for one more row then
    // reports hidden rows with `more == false` instead of lying about a row that
    // is not on screen (or drawing one outside the panel).
    layout.more = more && (layout.rows < out.size()) && (y + moreRowHeight <= bottom);

    if (layout.more) {
        // The "+N more" row: its name is the hidden count and its one detail
        // line says what the hidden checks are ("5 ok", "4 ok, 1 n/a"). It used
        // to carry the n/a status, so it was drawn as "[n/a] +5 more" even when
        // all five hidden checks passed. Draw gives it no tag; it is red only
        // when a hidden check is red.
        char text[32];
        const int n = std::snprintf(text, sizeof(text), "+%zu more", layout.hidden);
        InvariantRowLayout& row = out[layout.rows];
        if (n > 0) {
            const std::size_t length = static_cast<std::size_t>(n);
            std::span<char> buffer = scratch.Reserve(31);
            row.name = FitText(std::string_view(text, length), style.rowFontSize, nameWidth,
                               buffer);
        }
        std::size_t ok = 0;
        std::size_t na = 0;
        std::size_t red = 0;
        for (std::size_t i = rowSlots; i < total; ++i) {
            const CheckStatus status = registry.Result(i).status;
            if (status == CheckStatus::Fail) {
                ++red;
            } else if (status == CheckStatus::NotApplicable) {
                ++na;
            } else {
                ++ok;
            }
        }
        char summary[64];
        int m = 0;
        if (red > 0) {
            m = std::snprintf(summary, sizeof(summary), "%zu RED, %zu ok, %zu n/a", red, ok, na);
        } else if (na > 0) {
            m = std::snprintf(summary, sizeof(summary), "%zu ok, %zu n/a", ok, na);
        } else {
            m = std::snprintf(summary, sizeof(summary), "%zu ok", ok);
        }
        row.detailLines = 0;
        if (m > 0) {
            std::span<char> buffer = scratch.Reserve(63);
            row.detail[0] = FitText(std::string_view(summary, static_cast<std::size_t>(m)),
                                    style.rowFontSize, detailWidth, buffer);
            row.detailLines = row.detail[0].empty() ? 0 : 1;
        }
        row.status = (red > 0) ? CheckStatus::Fail : CheckStatus::Pass;
        row.rect = Rect{ left, y, width, moreRowHeight };
        layout.moreRow = PanelLine{ row.name, row.rect };
        ++layout.rows;
    }
    return layout;
}

void InvariantPanel::Draw(const InvariantRegistry& registry, Rectangle area,
                          std::size_t failedStep, bool flash,
                          const InvariantPanelStyle& style) {
    if (!IsWindowReady() || area.width <= 0.0f || area.height <= 0.0f) return;

    const Color background{ 18, 20, 26, 235 };
    const Color border{ 70, 80, 100, 255 };
    const Color titleColor{ 150, 200, 255, 255 };
    const Color passColor{ 120, 230, 150, 255 };
    const Color failColor{ 255, 110, 110, 255 };
    const Color naColor{ 150, 150, 160, 255 };
    const Color detailColor{ 190, 196, 208, 255 };

    DrawRectangleRec(area, background);
    DrawRectangleLinesEx(area, 1.0f, border);

    char header[128];
    std::snprintf(header, sizeof(header), "invariants (%zu: %zu ok, %zu red, %zu n/a)",
                  registry.ResultCount(), registry.PassCount(), registry.FailureCount(),
                  registry.NotApplicableCount());
    DrawText(header, static_cast<int>(area.x + style.padding),
             static_cast<int>(area.y + style.headerTop),
             style.titleFontSize, registry.FailureCount() == 0 ? titleColor : failColor);

    if (failedStep != StepPlayer::kNoStep) {
        char banner[96];
        // "RED since", not "AUTO-PAUSED": the player pauses once per red
        // invariant, so after a resume it may be red and playing.
        std::snprintf(banner, sizeof(banner), "RED since step %zu", failedStep);
        const Color bannerColor = flash ? Color{ 255, 90, 90, 255 } : Color{ 230, 140, 90, 255 };
        DrawText(banner, static_cast<int>(area.x + style.padding),
                 static_cast<int>(area.y + style.headerTop +
                                  static_cast<float>(style.titleFontSize) + 4.0f),
                 style.titleFontSize, bannerColor);
    }

    // The look is unchanged, but every row it draws comes from the pure layout,
    // so a name or detail is never cut mid-glyph by a column edge.
    PanelScratch scratch;
    std::array<InvariantRowLayout, InvariantRegistry::kMaxInvariants + 1> rows{};
    const Rect rect{ area.x, area.y, area.width, area.height };
    const PanelLayout layout = LayoutInvariantRows(registry, rect, style, rows, scratch);

    for (std::size_t i = 0; i < layout.rows; ++i) {
        const InvariantRowLayout& row = rows[i];
        const bool red = row.status == CheckStatus::Fail;
        const bool na = row.status == CheckStatus::NotApplicable;

        if (red || na) {
            const unsigned char alpha = flash ? 120 : 70;
            DrawRectangle(static_cast<int>(area.x + 2.0f), static_cast<int>(row.rect.y - 2.0f),
                          static_cast<int>(area.width - 4.0f),
                          static_cast<int>(row.rect.h - 2.0f),
                          red ? Color{ 180, 40, 40, alpha } : Color{ 70, 72, 82, alpha });
        }

        // The "+N more" summary row is not a check: no status tag.
        const bool moreRow = layout.more && i + 1 == layout.rows;
        if (!moreRow) {
            const char* tag = red ? "[RED]" : (na ? "[n/a]" : "[ok]");
            const Color tagColor = red ? failColor : (na ? naColor : passColor);
            DrawText(tag, static_cast<int>(area.x + 8.0f), static_cast<int>(row.rect.y),
                     style.rowFontSize, tagColor);
        }

        const float nameX = area.x + style.padding + style.tagWidth;
        if (!row.name.empty()) {
            DrawText(row.name.data(), static_cast<int>(nameX), static_cast<int>(row.rect.y),
                     style.rowFontSize, red ? Color{ 255, 220, 220, 255 }
                                            : (na ? naColor : detailColor));
        }

        const float detailX = area.x + style.padding + style.detailIndent;
        const Color detailTextColor =
            red ? Color{ 255, 210, 210, 255 } : (na ? naColor : detailColor);
        for (std::size_t k = 0; k < row.detailLines; ++k) {
            const std::string_view line = row.detail[k];
            if (line.empty()) continue;
            const float lineY = row.rect.y +
                                style.nameLineHeight +
                                static_cast<float>(k) * style.detailLineHeight;
            DrawText(line.data(), static_cast<int>(detailX), static_cast<int>(lineY),
                     style.rowFontSize, detailTextColor);
        }
    }
}

} // namespace nosp::render::example
