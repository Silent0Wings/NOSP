// test_font_calibration.cpp -- calibrate the frozen default-font advance bound.
//
// plan_example_hud_overlay_layout.md Stage 1 Item 3. This is a `smoke`-labelled
// test: it opens a hidden 64x64 window (so Raylib loads its default font),
// measures `MeasureText` of every printable ASCII character at font sizes 11..18,
// and writes the per-size maximum advance to
// `tests/render/data/default_font_advance.json`. It then FAILS if any measured
// advance exceeds the frozen bound embedded in `HudLayout.cpp`
// (`FontAdvanceUpperBound`), so a font that grows wider than the bound cannot
// pass silently. The JSON is a record of the calibration, not the bound itself:
// the bound is the frozen `constexpr` table, exactly as the plan requires.

#include "nosp/render/example/HudLayout.hpp"

#include "raylib.h"

#include <cstdio>
#include <filesystem>
#include <fstream>
#include <string>

using nosp::render::example::FontAdvanceUpperBound;

namespace {

int g_failures = 0;

float MaxAdvanceForSize(int fontSize) {
    float maxAdvance = 0.0f;
    for (int c = 32; c <= 126; ++c) {
        const char text[2] = { static_cast<char>(c), '\0' };
        const float w = static_cast<float>(MeasureText(text, fontSize));
        if (w > maxAdvance) maxAdvance = w;
    }
    return maxAdvance;
}

} // namespace

int main() {
    SetConfigFlags(FLAG_WINDOW_HIDDEN);
    InitWindow(64, 64, "font-calibration");
    if (!IsWindowReady()) {
        std::fprintf(stderr, "FAIL: font calibration could not open a hidden window\n");
        return 1;
    }

    const int sizes[] = { 11, 12, 13, 14, 15, 16, 17, 18 };
    float measured[8] = {};

    std::printf("default font max advance per size (measured):\n");
    for (std::size_t i = 0; i < 8; ++i) {
        measured[i] = MaxAdvanceForSize(sizes[i]);
        std::printf("  size %2d -> %.2f px  (frozen bound %.2f px)\n", sizes[i],
                    static_cast<double>(measured[i]),
                    static_cast<double>(FontAdvanceUpperBound(sizes[i])));
        if (measured[i] > FontAdvanceUpperBound(sizes[i])) {
            ++g_failures;
            std::fprintf(stderr,
                         "FAIL: size %d max advance %.2f exceeds frozen bound %.2f\n",
                         sizes[i], static_cast<double>(measured[i]),
                         static_cast<double>(FontAdvanceUpperBound(sizes[i])));
        }
    }

    // Write the calibration record (deterministic: no timestamp, fixed order).
    std::error_code ec;
    std::filesystem::create_directories("tests/render/data", ec);
    std::ofstream json("tests/render/data/default_font_advance.json",
                       std::ios::binary | std::ios::trunc);
    if (json) {
        json << "{\n";
        json << "  \"schema\": \"nosp.default-font-advance\",\n";
        json << "  \"note\": \"measured max single-character advance of the default font; the frozen bound lives in HudLayout.cpp\",\n";
        json << "  \"advance\": {\n";
        for (std::size_t i = 0; i < 8; ++i) {
            json << "    \"" << sizes[i] << "\": " << measured[i] << (i == 7 ? "\n" : ",\n");
        }
        json << "  }\n";
        json << "}\n";
        json.close();
    } else {
        std::fprintf(stderr, "FAIL: cannot write tests/render/data/default_font_advance.json\n");
        ++g_failures;
    }

    CloseWindow();

    std::printf("font_calibration: %s\n", g_failures == 0 ? "FONT CALIBRATION OK" : "FAILED");
    return (g_failures == 0) ? 0 : 1;
}
