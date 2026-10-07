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

void InvariantPanel::Draw(const InvariantRegistry& registry, Rectangle area,
                          std::size_t failedStep, bool flash) {
    if (!IsWindowReady() || area.width <= 0.0f || area.height <= 0.0f) return;

    const Color background{ 18, 20, 26, 235 };
    const Color border{ 70, 80, 100, 255 };
    const Color titleColor{ 150, 200, 255, 255 };
    const Color passColor{ 120, 230, 150, 255 };
    const Color failColor{ 255, 110, 110, 255 };
    const Color naColor{ 150, 150, 160, 255 };
    const Color detailColor{ 190, 196, 208, 255 };
    const int titleSize = 15;
    const int rowSize = 13;
    const float rowHeight = 30.0f;

    DrawRectangleRec(area, background);
    DrawRectangleLinesEx(area, 1.0f, border);

    char header[128];
    std::snprintf(header, sizeof(header), "invariants (%zu: %zu ok, %zu red, %zu n/a)",
                  registry.ResultCount(), registry.PassCount(), registry.FailureCount(),
                  registry.NotApplicableCount());
    DrawText(header, static_cast<int>(area.x + 8.0f), static_cast<int>(area.y + 6.0f),
             titleSize, registry.FailureCount() == 0 ? titleColor : failColor);

    if (failedStep != StepPlayer::kNoStep) {
        char banner[96];
        std::snprintf(banner, sizeof(banner), "AUTO-PAUSED at step %zu", failedStep);
        const Color bannerColor = flash ? Color{ 255, 90, 90, 255 } : Color{ 230, 140, 90, 255 };
        DrawText(banner, static_cast<int>(area.x + 8.0f),
                 static_cast<int>(area.y + 6.0f + static_cast<float>(titleSize) + 4.0f),
                 titleSize, bannerColor);
    }

    float y = area.y + 6.0f + static_cast<float>(titleSize) + 26.0f;
    const float bottom = area.y + area.height - 4.0f;
    for (std::size_t i = 0; i < registry.ResultCount() && y + rowHeight <= bottom; ++i) {
        const InvariantResult& result = registry.Result(i);
        const bool red = result.status == CheckStatus::Fail;
        const bool na = result.status == CheckStatus::NotApplicable;
        if (red || na) {
            const unsigned char alpha = flash ? 120 : 70;
            DrawRectangle(static_cast<int>(area.x + 2.0f), static_cast<int>(y - 2.0f),
                          static_cast<int>(area.width - 4.0f), static_cast<int>(rowHeight - 2.0f),
                          red ? Color{ 180, 40, 40, alpha } : Color{ 70, 72, 82, alpha });
        }
        const char* tag = red ? "[RED]" : (na ? "[n/a]" : "[ok]");
        const Color tagColor = red ? failColor : (na ? naColor : passColor);
        DrawText(tag, static_cast<int>(area.x + 8.0f), static_cast<int>(y), rowSize, tagColor);
        DrawText(result.name.data(), static_cast<int>(area.x + 46.0f), static_cast<int>(y),
                 rowSize, red ? Color{ 255, 220, 220, 255 } : (na ? naColor : detailColor));
        if (!result.detail.empty()) {
            DrawText(result.detail.data(), static_cast<int>(area.x + 52.0f),
                     static_cast<int>(y + 14.0f), rowSize,
                     red ? Color{ 255, 210, 210, 255 } : (na ? naColor : detailColor));
        }
        y += rowHeight;
    }
}

} // namespace nosp::render::example
