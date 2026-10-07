// test_example_overlay_layout.cpp -- the per-example overlay collision test.
//
// plan_example_hud_overlay_layout.md Stage 3 Item 2 / HTP row G. Headless and
// Raylib-free: it drives the SAME pure overlay functions the example views call
// (via `IStepView::OverlayRects`, see `include/nosp/render/example/OverlayLayout.hpp`)
// over a resolution x panel-visibility grid and asserts, for all 12 pipeline
// examples, that every declared overlay rectangle:
//   * lies inside the screen;
//   * intersects no reserved shell region (except `redBanner`, which the shell
//     draws AFTER the view, covering any topBand overlay while a banner shows);
//   * intersects no other overlay rectangle of the same example.
// It also pins the seeded regression: E02's OLD `{12, 34, 330, 22}` box overlaps
// the shell's function line, while the new slot-placed box does not.

#include "nosp/render/example/HudLayout.hpp"
#include "nosp/render/example/OverlayLayout.hpp"

#include <array>
#include <cstdio>
#include <span>
#include <string_view>

using nosp::render::example::CameraRaysOverlayRects;
using nosp::render::example::CandidateSweepOverlayRects;
using nosp::render::example::CollectionLoopOverlayRects;
using nosp::render::example::CompareBackendsOverlayRects;
using nosp::render::example::ComputeHudLayout;
using nosp::render::example::FibonacciOrbitOverlayRects;
using nosp::render::example::ForcedBuildTraverseOverlayRects;
using nosp::render::example::HeadroomAuditOverlayRects;
using nosp::render::example::HudLayout;
using nosp::render::example::InferenceRebuildOverlayRects;
using nosp::render::example::InstanceCullingOverlayRects;
using nosp::render::example::Intersects;
using nosp::render::example::MeshAssetOverlayRects;
using nosp::render::example::NamedRect;
using nosp::render::example::Rect;
using nosp::render::example::SplitGalleryOverlayRects;
using nosp::render::example::TrainingReplayOverlayRects;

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

bool InsideScreen(const Rect& r, const HudLayout& l) {
    return r.x >= 0.0f && r.y >= 0.0f && r.x + r.w <= l.width && r.y + r.h <= l.height;
}

bool ZeroRect(const Rect& r) {
    return r.w <= 0.0f || r.h <= 0.0f;
}

// Check one example's declared overlay set against the layout.
void CheckOverlays(const char* example, std::span<const NamedRect> rects, const HudLayout& l) {
    const std::span<const Rect> reserved = l.Reserved();
    for (std::size_t i = 0; i < rects.size(); ++i) {
        const NamedRect& a = rects[i];
        CHECK(InsideScreen(a.rect, l));

        // No intersection with any reserved rect, except redBanner (index 3): the
        // topBand band the red banner shares; the shell draws the banner over the
        // view, and views draw in topBand only while no banner is showing.
        for (std::size_t ri = 0; ri < reserved.size(); ++ri) {
            if (ri == 3) continue; // redBanner
            const Rect& r = reserved[ri];
            if (ZeroRect(r)) continue;
            if (Intersects(a.rect, r)) {
                ++g_failures;
                std::fprintf(stderr,
                             "FAIL %s: overlay '%s' {%.1f,%.1f,%.1f,%.1f} intersects a "
                             "reserved rect {%.1f,%.1f,%.1f,%.1f} at %gx%g\n",
                             example, a.name.data(), a.rect.x, a.rect.y, a.rect.w, a.rect.h,
                             r.x, r.y, r.w, r.h, static_cast<double>(l.width),
                             static_cast<double>(l.height));
            }
        }

        // No intersection with another overlay of the same example.
        for (std::size_t j = i + 1; j < rects.size(); ++j) {
            if (Intersects(a.rect, rects[j].rect)) {
                ++g_failures;
                std::fprintf(stderr, "FAIL %s: overlays '%s' and '%s' intersect at %gx%g\n",
                             example, a.name.data(), rects[j].name.data(),
                             static_cast<double>(l.width), static_cast<double>(l.height));
            }
        }
    }
}

void TestGrid() {
    const float widths[] = { 960.0f, 1280.0f, 1600.0f, 1920.0f, 2560.0f };
    const float heights[] = { 540.0f, 720.0f, 900.0f, 1080.0f, 1440.0f };

    std::array<NamedRect, 16> out;

    for (const float W : widths) {
        for (const float H : heights) {
            // Panels shown: the reserved rects exist only here, so this is the
            // configuration where an overlay can collide with a shell panel. The
            // slot geometry for both visibility states is covered by test_hud_layout.
            const HudLayout l = ComputeHudLayout(W, H, false);

                const auto spanOf = [&](std::size_t n) {
                    return std::span<const NamedRect>(out.data(), n);
                };

                CheckOverlays("e01", spanOf(MeshAssetOverlayRects(l, out)), l);

                CheckOverlays("e02", spanOf(FibonacciOrbitOverlayRects(
                                         0u,
                                         "level 'per-pose'  R 1.2345  poses 64  relaxSeed 1337",
                                         l, out)),
                              l);
                // The tour inset only appears at level 2.
                CheckOverlays("e02-tour", spanOf(FibonacciOrbitOverlayRects(
                                              2u,
                                              "level 'per-pose-tour'  R 1.2345  poses 64  relaxSeed 1337",
                                              l, out)),
                              l);

                CheckOverlays("e03", spanOf(CameraRaysOverlayRects(l, out)), l);

                CheckOverlays(
                    "e04", spanOf(CandidateSweepOverlayRects(
                               true,
                               "guard rejected: +infinity (child below the 5% balance threshold)",
                               l, out)),
                    l);

                CheckOverlays("e05", spanOf(ForcedBuildTraverseOverlayRects(l, out)), l);
                CheckOverlays("e06", spanOf(CollectionLoopOverlayRects(16, l, out)), l);

                CheckOverlays("e07",
                              spanOf(SplitGalleryOverlayRects(
                                  "pose 16/16   candidate #172   ',' / '.' scrub the ranking", l,
                                  out)),
                              l);

                CheckOverlays("e08", spanOf(HeadroomAuditOverlayRects(true, l, out)), l);

                CheckOverlays("e09", spanOf(TrainingReplayOverlayRects(true, true, l, out)), l);
                CheckOverlays("e09-unavailable",
                              spanOf(TrainingReplayOverlayRects(false, false, l, out)), l);

                CheckOverlays(
                    "e10", spanOf(InferenceRebuildOverlayRects(
                               true,
                               "unavailable: runtime-inference-replay-runner (no bound Model 1 ONNX)",
                               l, out)),
                    l);

                CheckOverlays(
                    "e11",
                    spanOf(InstanceCullingOverlayRects(
                        "instances 4968   visible 812   culled 4156   axis mismatches 0   "
                        "view-depth mismatches 0",
                        "view 13/23   sub-volume accepted   frustum corners outside planes 0",
                        "oracle parity (BruteForceIndex): EXACT  [0 / 23 views]", true,
                        "unavailable: test-scene-generator   unavailable: neural-index-real-predictor",
                        l, out)),
                    l);

                CheckOverlays(
                    "e12", spanOf(CompareBackendsOverlayRects(
                               true, "unavailable: comparison-harness (no scenario catalogue)", l,
                               out)),
                    l);
        }
    }
}

void TestSeededE02Regression() {
    const HudLayout l = ComputeHudLayout(1280.0f, 720.0f, false);

    // The OLD hardcoded box sat on the shell's function line.
    const Rect oldBox{ 12.0f, 34.0f, 330.0f, 22.0f };
    CHECK(Intersects(oldBox, l.functionLine));

    // The new topBand box does not.
    std::array<NamedRect, 8> out;
    const std::size_t n = FibonacciOrbitOverlayRects(
        0u, "level 'per-pose'  R 1.2345  poses 64  relaxSeed 1337", l, out);
    bool foundUnavailable = false;
    for (std::size_t i = 0; i < n; ++i) {
        if (out[i].name == "e02.unavailable") {
            foundUnavailable = true;
            CHECK(!Intersects(out[i].rect, l.functionLine));
            CHECK(!Intersects(out[i].rect, l.statusLine));
        }
    }
    CHECK(foundUnavailable);
}

} // namespace

int main() {
    TestGrid();
    TestSeededE02Regression();

    std::printf("example_overlay_layout: %d checks, %d failures\n", g_checks, g_failures);
    return (g_failures == 0) ? 0 : 1;
}
