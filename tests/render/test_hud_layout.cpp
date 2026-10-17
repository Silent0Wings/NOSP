// test_hud_layout.cpp -- pure layout and text-fitting tests for HudLayout.
//
// Headless: no window, no Raylib call, no GPU. Covers the plan's HTP rows:
//   * U `hud_layout`: over a resolution x visibility grid, every reserved rect
//     lies inside the screen, reserved rects are pairwise non-intersecting (with
//     the documented chrome-over-column exceptions), and every free slot lies
//     inside the screen without intersecting a reserved rect. The 1280x720
//     literals are pinned so the shell has "no visual change".
//   * U `FitText`: empty / single-char / exactly-fitting / over-width strings,
//     always <= maxWidth by the frozen bound, with "..." present iff truncated.

#include "nosp/render/example/HudLayout.hpp"

#include <cmath>
#include <cstdio>
#include <span>
#include <string_view>

using nosp::render::example::ComputeHudLayout;
using nosp::render::example::Contains;
using nosp::render::example::FitText;
using nosp::render::example::FontAdvanceUpperBound;
using nosp::render::example::HudLayout;
using nosp::render::example::Intersects;
using nosp::render::example::Rect;
using nosp::render::example::TextWidthUpperBound;

namespace {

int g_failures = 0;
int g_checks = 0;

#define CHECK(cond)                                                                     \
    do {                                                                                \
        ++g_checks;                                                                     \
        if (!(cond)) {                                                                  \
            ++g_failures;                                                               \
            std::fprintf(stderr, "FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond);        \
        }                                                                               \
    } while (0)

#define CHECK_NEAR(actual, expected, tolerance)                                         \
    do {                                                                                \
        ++g_checks;                                                                     \
        const double a_ = (actual);                                                     \
        const double e_ = (expected);                                                   \
        const double t_ = (tolerance);                                                  \
        if (!(std::abs(a_ - e_) <= t_)) {                                               \
            ++g_failures;                                                               \
            std::fprintf(stderr, "FAIL %s:%d: |%f - %f| > %f\n", __FILE__, __LINE__, a_, \
                         e_, t_);                                                       \
        }                                                                               \
    } while (0)

bool InsideScreen(const Rect& r, const HudLayout& l) {
    return r.x >= 0.0f && r.y >= 0.0f && r.x + r.w <= l.width && r.y + r.h <= l.height;
}

bool ZeroRect(const Rect& r) {
    return r.w <= 0.0f || r.h <= 0.0f;
}

void TestRectHelpers() {
    // Intersects is open-interval: shared edges do NOT count.
    CHECK(!Intersects(Rect{ 0, 0, 10, 10 }, Rect{ 10, 0, 10, 10 })); // right edge
    CHECK(!Intersects(Rect{ 0, 0, 10, 10 }, Rect{ 0, 10, 10, 10 })); // bottom edge
    CHECK(Intersects(Rect{ 0, 0, 10, 10 }, Rect{ 9, 9, 10, 10 }));   // real overlap
    CHECK(Intersects(Rect{ 0, 0, 10, 10 }, Rect{ 5, 5, 1, 1 }));     // containment
    // Contains allows coincident edges.
    CHECK(Contains(Rect{ 0, 0, 10, 10 }, Rect{ 0, 0, 10, 10 }));
    CHECK(Contains(Rect{ 0, 0, 10, 10 }, Rect{ 2, 2, 6, 6 }));
    CHECK(!Contains(Rect{ 0, 0, 10, 10 }, Rect{ 2, 2, 9, 6 }));
}

void TestLayoutGrid() {
    const float widths[] = { 960.0f, 1280.0f, 1600.0f, 1920.0f, 2560.0f };
    const float heights[] = { 540.0f, 720.0f, 900.0f, 1080.0f, 1440.0f };
    const bool hidden[] = { false, true };

    for (const float W : widths) {
        for (const float H : heights) {
            for (const bool panelsHidden : hidden) {
                const HudLayout l = ComputeHudLayout(W, H, panelsHidden);

                // Every reserved rect lies inside the screen.
                for (const Rect& r : l.Reserved()) {
                    CHECK(InsideScreen(r, l));
                }

                // Reserved rects are pairwise non-intersecting, except where the
                // full-width key hint (index 6) is drawn over the bottom of the
                // narration column (index 4) -- both shell chrome, key-hint-last.
                const std::span<const Rect> reserved = l.Reserved();
                for (std::size_t i = 0; i < reserved.size(); ++i) {
                    for (std::size_t j = i + 1; j < reserved.size(); ++j) {
                        const bool narrationKeyHint =
                            (i == 4 && j == 6) || (i == 6 && j == 4);
                        if (narrationKeyHint) continue;
                        if (ZeroRect(reserved[i]) || ZeroRect(reserved[j])) continue;
                        CHECK(!Intersects(reserved[i], reserved[j]));
                    }
                }

                // Every free slot lies inside the screen and does not intersect a
                // reserved rect. `topBand` (slot index 4) is the exception: it is
                // the band the red banner (reserved index 3) occupies, free only
                // while no banner is showing.
                const Rect slots[] = { l.sceneRect, l.bottomCentre, l.bottomRight,
                                       l.rightBelowInvariants, l.topBand };
                for (std::size_t si = 0; si < std::size(slots); ++si) {
                    CHECK(InsideScreen(slots[si], l));
                    for (std::size_t ri = 0; ri < reserved.size(); ++ri) {
                        if (ZeroRect(reserved[ri])) continue;
                        if (si == 4 && ri == 3) continue; // topBand vs redBanner
                        CHECK(!Intersects(slots[si], reserved[ri]));
                    }
                }

                // sceneRect widens when the panels are hidden.
                if (panelsHidden) {
                    CHECK_NEAR(l.sceneRect.w, W - 16.0f, 0.001);
                }
            }
        }
    }
}

void TestPinnedLiterals() {
    const HudLayout l = ComputeHudLayout(1280.0f, 720.0f, false);
    CHECK_NEAR(l.narration.x, 8.0f, 0.001);
    CHECK_NEAR(l.narration.y, 106.0f, 0.001);
    CHECK_NEAR(l.narration.w, 332.8f, 0.001); // colW = clamp(0.26*1280, 260, 440)
    CHECK_NEAR(l.narration.h, 588.0f, 0.001); // H - 132
    CHECK_NEAR(l.invariants.x, 1280.0f - 8.0f - 332.8f, 0.001);
    CHECK_NEAR(l.invariants.y, 106.0f, 0.001);
    CHECK_NEAR(l.invariants.w, 332.8f, 0.001);
    CHECK_NEAR(l.invariants.h, 588.0f * 0.55f, 0.001); // 323.4
    CHECK_NEAR(l.pipelineStrip.x, 8.0f, 0.001);
    CHECK_NEAR(l.pipelineStrip.h, 26.0f, 0.001);
    CHECK_NEAR(l.sceneRect.x, 8.0f + 332.8f, 0.001);
    CHECK_NEAR(l.sceneRect.y, 106.0f, 0.001);
    CHECK_NEAR(l.sceneRect.w, 1280.0f - 16.0f - 2.0f * 332.8f, 0.001);
    CHECK_NEAR(l.sceneRect.h, 720.0f - 150.0f, 0.001);
    CHECK_NEAR(l.topBand.y, 84.0f, 0.001);
    CHECK_NEAR(l.topBand.h, 20.0f, 0.001);
    CHECK(l.Reserved().size() == 8u);
}

void TestFitText() {
    const int size = 13;
    const float advance = FontAdvanceUpperBound(size);
    char buf[256];

    // Empty input.
    const std::string_view empty = FitText("", size, 100.0f, std::span<char>(buf, sizeof(buf)));
    CHECK(empty.empty());
    CHECK(buf[0] == '\0');

    // Single character.
    const std::string_view one = FitText("a", size, 100.0f, std::span<char>(buf, sizeof(buf)));
    CHECK(one == "a");

    // Exactly-fitting string: no ellipsis.
    const std::string_view exact =
        FitText("abcd", size, advance * 4.0f, std::span<char>(buf, sizeof(buf)));
    CHECK(exact == "abcd");
    CHECK(exact.find("...") == std::string_view::npos);

    // Over-width (3x): ellipsised and bounded.
    const std::string_view over =
        FitText("abcdefghijkl", size, advance * 4.0f, std::span<char>(buf, sizeof(buf)));
    CHECK(over.find("...") != std::string_view::npos);
    CHECK(TextWidthUpperBound(over, size) <= advance * 4.0f + 1e-3f);

    // The bound is monotone: a wider slot never truncates more.
    const std::string_view wider =
        FitText("abcdefghijkl", size, advance * 8.0f, std::span<char>(buf, sizeof(buf)));
    CHECK(wider.size() >= over.size());
}

} // namespace

// The UI scale: 1 up to the design size, half steps, snapped DOWN so the
// logical layout never drops below 1280x720 (the size overlays are tested at).
void TestHudScale() {
    using nosp::render::example::ComputeScaledHudLayout;
    using nosp::render::example::HudScaleFor;
    CHECK(HudScaleFor(1280.0f, 720.0f) == 1.0f);
    CHECK(HudScaleFor(960.0f, 600.0f) == 1.0f);   // smaller windows never shrink the HUD
    CHECK(HudScaleFor(1920.0f, 1080.0f) == 1.5f);
    CHECK(HudScaleFor(2560.0f, 1440.0f) == 2.0f);
    CHECK(HudScaleFor(2880.0f, 1704.0f) == 2.0f); // 2.25 snaps down
    CHECK(HudScaleFor(3840.0f, 2160.0f) == 3.0f);
    CHECK(HudScaleFor(3840.0f, 720.0f) == 1.0f);  // the smaller ratio wins
    CHECK(HudScaleFor(20000.0f, 20000.0f) == 4.0f);
    CHECK(HudScaleFor(0.0f, 720.0f) == 1.0f);
    CHECK(HudScaleFor(std::nanf(""), 720.0f) == 1.0f);

    // Every scale over a grid of window sizes keeps the logical size >= 1280x720
    // whenever the window itself is, and maps back onto the window exactly.
    for (float w = 1280.0f; w <= 7680.0f; w += 160.0f) {
        for (float h = 720.0f; h <= 4320.0f; h += 90.0f) {
            const auto l = ComputeScaledHudLayout(w, h, false);
            CHECK(l.width >= 1280.0f - 1e-3f && l.height >= 720.0f - 1e-3f);
            CHECK_NEAR(l.width * l.scale, w, 1e-2);
            CHECK_NEAR(l.height * l.scale, h, 1e-2);
        }
    }
    // At the design size the scaled layout IS the plain layout.
    const auto plain = nosp::render::example::ComputeHudLayout(1280.0f, 720.0f, false);
    const auto scaled = ComputeScaledHudLayout(1280.0f, 720.0f, false);
    CHECK(plain.scale == 1.0f && scaled.scale == 1.0f);
    CHECK(plain.keyHint.y == scaled.keyHint.y && plain.narration.w == scaled.narration.w);
}

int main() {
    TestRectHelpers();
    TestLayoutGrid();
    TestPinnedLiterals();
    TestFitText();
    TestHudScale();

    std::printf("hud_layout: %d checks, %d failures\n", g_checks, g_failures);
    return (g_failures == 0) ? 0 : 1;
}
