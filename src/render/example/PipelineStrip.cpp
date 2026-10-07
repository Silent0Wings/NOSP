// PipelineStrip -- see include/nosp/render/example/PipelineStrip.hpp.

#include "nosp/render/example/PipelineStrip.hpp"

#include <algorithm>
#include <cstdio>

namespace nosp::render::example {

std::span<const std::string_view> PipelineStages() noexcept {
    static constexpr std::string_view kStages[] = {
        "mesh",        "orbit",      "rays",     "candidates", "forced build",
        "record",      "audit",      "train",    "export",     "infer",
        "rebuild",     "render / cull", "compare",
    };
    return std::span<const std::string_view>(kStages, std::size(kStages));
}

std::size_t PipelineStageCount() noexcept {
    return PipelineStages().size();
}

std::size_t PipelineStageIndex(std::string_view stage) noexcept {
    const std::span<const std::string_view> stages = PipelineStages();
    for (std::size_t i = 0; i < stages.size(); ++i) {
        if (stages[i] == stage) return i;
    }
    return kNoStage;
}

std::size_t PipelineStrip::BuildLayout(std::span<const std::string_view> stages,
                                       std::string_view currentStage, Rectangle area,
                                       std::span<PipelineStageCell> out) noexcept {
    if (out.empty() || stages.empty()) return 0;

    const std::size_t count = std::min({ stages.size(), out.size(), kMaxStages });
    const std::size_t current = PipelineStageIndex(currentStage);
    const float cellWidth = area.width / static_cast<float>(count);
    const float cellInner = std::max(1.0f, cellWidth - 3.0f);

    for (std::size_t i = 0; i < count; ++i) {
        PipelineStageCell& cell = out[i];
        cell.rect = Rectangle{ area.x + cellWidth * static_cast<float>(i), area.y, cellInner,
                               area.height };
        cell.current = (current != kNoStage && i == current);
        cell.passed = (current != kNoStage && i < current);
    }
    return count;
}

void PipelineStrip::Draw(std::string_view currentStage, std::string_view detail,
                         Rectangle area) {
    if (!IsWindowReady() || area.width <= 0.0f) return;

    const std::span<const std::string_view> stages = PipelineStages();
    PipelineStageCell cells[kMaxStages];
    const std::size_t count =
        BuildLayout(stages, currentStage, area, std::span<PipelineStageCell>(cells, kMaxStages));

    const Color passedColor{ 34, 58, 44, 255 };
    const Color passedEdge{ 70, 150, 110, 255 };
    const Color currentColor{ 46, 86, 140, 255 };
    const Color currentEdge{ 150, 205, 255, 255 };
    const Color idleColor{ 30, 33, 41, 255 };
    const Color idleEdge{ 66, 72, 86, 255 };
    const Color idleText{ 150, 156, 170, 255 };

    for (std::size_t i = 0; i < count; ++i) {
        const PipelineStageCell& cell = cells[i];
        const Color fill = cell.current ? currentColor : (cell.passed ? passedColor : idleColor);
        const Color edge = cell.current ? currentEdge : (cell.passed ? passedEdge : idleEdge);
        DrawRectangleRec(cell.rect, fill);
        DrawRectangleLinesEx(cell.rect, cell.current ? 2.0f : 1.0f, edge);
        DrawText(stages[i].data(), static_cast<int>(cell.rect.x + 5.0f),
                 static_cast<int>(cell.rect.y + 6.0f), 12,
                 cell.current ? Color{ 240, 248, 255, 255 } : idleText);
    }

    if (!detail.empty()) {
        DrawText(detail.data(), static_cast<int>(area.x + 2.0f),
                 static_cast<int>(area.y + area.height + 3.0f), 13,
                 Color{ 200, 208, 224, 255 });
    }
}

} // namespace nosp::render::example
