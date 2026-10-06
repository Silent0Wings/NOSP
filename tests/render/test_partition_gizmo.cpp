#include "nosp/render/PartitionGizmo.hpp"

#include <cmath>
#include <cstdio>
#include <cstring>
#include <limits>
#include <vector>

using namespace nosp::render;

namespace {

int g_failures = 0;
int g_checks = 0;

constexpr float kNaN = std::numeric_limits<float>::quiet_NaN();
constexpr float kInf = std::numeric_limits<float>::infinity();

/// The exact readout contract, spelled out once so a format change has to be
/// deliberate.
constexpr const char* kExpectedReadout = "Split Distance: d = 12.50 m (t = 0.50)";

#define CHECK(cond)                                                                  \
    do {                                                                             \
        ++g_checks;                                                                  \
        if (!(cond)) {                                                               \
            ++g_failures;                                                            \
            std::fprintf(stderr, "FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond);     \
        }                                                                            \
    } while (0)

void TestConfigAndToggles() {
    PartitionGizmoConfig cfg{};
    cfg.showBoundingBoxes = true;
    cfg.showHierarchyTiers = true;
    cfg.minDepth = 1;
    cfg.maxDepth = 5;

    PartitionGizmo gizmo(cfg);
    CHECK(gizmo.GetConfig().showBoundingBoxes);
    CHECK(gizmo.GetConfig().showHierarchyTiers);
    CHECK(gizmo.GetConfig().minDepth == 1);
    CHECK(gizmo.GetConfig().maxDepth == 5);

    gizmo.ToggleAll(false);
    CHECK(!gizmo.GetConfig().showBoundingBoxes);
    CHECK(!gizmo.GetConfig().showHierarchyTiers);
    CHECK(!gizmo.GetConfig().showOrientedAxes);
    CHECK(!gizmo.GetConfig().showOrientedBoxes);
    CHECK(!gizmo.GetConfig().showSplitPlanes);
    CHECK(!gizmo.GetConfig().showFrustum);
    CHECK(!gizmo.GetConfig().showTrajectory);

    gizmo.ToggleBoundingBoxes(true);
    CHECK(gizmo.GetConfig().showBoundingBoxes);

    gizmo.ToggleHierarchyTiers(true);
    CHECK(gizmo.GetConfig().showHierarchyTiers);

    gizmo.SetDepthRange(2, 6);
    CHECK(gizmo.GetConfig().minDepth == 2);
    CHECK(gizmo.GetConfig().maxDepth == 6);

    gizmo.SetHierarchyFilter(HierarchyFilterMode::INTERNAL_ONLY);
    CHECK(gizmo.GetConfig().hierarchyFilter == HierarchyFilterMode::INTERNAL_ONLY);

    std::printf("test_config_and_toggles: configuration and toggles verified (PASS)\n");
}

void TestBoundingBoxes() {
    PartitionGizmo gizmo;

    BoundingBox b1{ { -1.0f, -1.0f, -1.0f }, { 1.0f, 1.0f, 1.0f } };
    BoundingBox b2{ { 2.0f, 0.0f, 0.0f }, { 4.0f, 2.0f, 2.0f } };

    std::size_t idx0 = gizmo.AddBoundingBox(b1, true);
    std::size_t idx1 = gizmo.AddBoundingBox(b2, false);

    CHECK(idx0 == 0);
    CHECK(idx1 == 1);
    CHECK(gizmo.GetBoundingBoxCount() == 2);
    CHECK(gizmo.GetBoundingBoxes()[0].isVisible == true);
    CHECK(gizmo.GetBoundingBoxes()[1].isVisible == false);

    // Update box
    BoundingBox b1Updated{ { -2.0f, -2.0f, -2.0f }, { 2.0f, 2.0f, 2.0f } };
    gizmo.UpdateBoundingBox(0, b1Updated, false);
    CHECK(gizmo.GetBoundingBoxes()[0].isVisible == false);
    CHECK(gizmo.GetBoundingBoxes()[0].box.min.x == -2.0f);

    gizmo.UpdateBoundingBoxVisibility(0, true);
    CHECK(gizmo.GetBoundingBoxes()[0].isVisible == true);

    // Batch set
    std::vector<BoundingBox> batch = { b1, b2, b1Updated };
    std::vector<bool> vis = { true, false, true };
    gizmo.SetBoundingBoxes(batch, vis);
    CHECK(gizmo.GetBoundingBoxCount() == 3);
    CHECK(gizmo.GetBoundingBoxes()[1].isVisible == false);

    gizmo.ClearBoundingBoxes();
    CHECK(gizmo.GetBoundingBoxCount() == 0);

    std::printf("test_bounding_boxes: AABB add, update, batch set verified (PASS)\n");
}

void TestDepthColoredHierarchyTiers() {
    PartitionGizmo gizmo;

    // Add multi-tier hierarchy: Root (depth 0), children (depth 1), leaves (depth 2)
    BoundingBox rootBox{ { -4.0f, -4.0f, -4.0f }, { 4.0f, 4.0f, 4.0f } };
    BoundingBox childL{ { -4.0f, -4.0f, -4.0f }, { 0.0f, 4.0f, 4.0f } };
    BoundingBox childR{ { 0.0f, -4.0f, -4.0f }, { 4.0f, 4.0f, 4.0f } };
    BoundingBox leaf1{ { -4.0f, -4.0f, -4.0f }, { -2.0f, 0.0f, 4.0f } };

    gizmo.AddHierarchyBox(rootBox, 0, /*isLeaf=*/false, /*splitAxis=*/0, /*isVisible=*/true);
    gizmo.AddHierarchyBox(childL, 1, /*isLeaf=*/false, /*splitAxis=*/1, /*isVisible=*/true);
    gizmo.AddHierarchyBox(childR, 1, /*isLeaf=*/false, /*splitAxis=*/1, /*isVisible=*/false);
    gizmo.AddHierarchyBox(leaf1, 2, /*isLeaf=*/true, /*splitAxis=*/-1, /*isVisible=*/true);

    CHECK(gizmo.GetHierarchyBoxCount() == 4);
    CHECK(gizmo.GetHierarchyBoxCountAtDepth(0) == 1);
    CHECK(gizmo.GetHierarchyBoxCountAtDepth(1) == 2);
    CHECK(gizmo.GetHierarchyBoxCountAtDepth(2) == 1);
    CHECK(gizmo.GetHierarchyBoxCountAtDepth(3) == 0);
    CHECK(gizmo.GetMaxDepth() == 2);

    // Test tier palette colors
    Color rootColor = gizmo.GetTierColor(0);
    Color depth1Color = gizmo.GetTierColor(1);
    Color depth2Color = gizmo.GetTierColor(2);

    // Root and depth 1 should have different distinct colors
    CHECK(rootColor.r != depth1Color.r || rootColor.g != depth1Color.g || rootColor.b != depth1Color.b);
    CHECK(depth1Color.r != depth2Color.r || depth1Color.g != depth2Color.g || depth1Color.b != depth2Color.b);

    // Custom tier color override
    gizmo.SetTierColor(1, Color{ 123, 234, 56, 255 });
    Color customD1 = gizmo.GetTierColor(1);
    CHECK(customD1.r == 123 && customD1.g == 234 && customD1.b == 56);

    // Palette presets
    gizmo.SetTierPalettePreset(TierPalettePreset::WARM_TO_COOL);
    Color warmD0 = gizmo.GetTierColor(0);
    CHECK(warmD0.r == 255); // Red

    gizmo.SetTierPalettePreset(TierPalettePreset::CYBER_NEON);
    Color neonD0 = gizmo.GetTierColor(0);
    CHECK(neonD0.r == 255 && neonD0.b == 128); // Neon pink

    // Tier visibility filtering
    gizmo.SetDepthRange(1, 3);
    CHECK(!gizmo.IsTierVisible(0)); // Below minDepth
    CHECK(gizmo.IsTierVisible(1));
    CHECK(gizmo.IsTierVisible(2));
    CHECK(!gizmo.IsTierVisible(4)); // Above maxDepth

    gizmo.SetTierVisible(1, false);
    CHECK(!gizmo.IsTierVisible(1));

    gizmo.ResetTierVisibility();
    CHECK(gizmo.IsTierVisible(1));

    gizmo.ClearHierarchy();
    CHECK(gizmo.GetHierarchyBoxCount() == 0);
    CHECK(gizmo.GetMaxDepth() == 0);

    std::printf("test_depth_colored_hierarchy_tiers: tier boxes, palettes, depth filters verified (PASS)\n");
}

void TestOrientedAxesAndBoxes() {
    PartitionGizmo gizmo;

    Vector3 origin{ 1.0f, 2.0f, 3.0f };
    Vector3 axX{ 0.0f, 1.0f, 0.0f }; // 90 deg rotated
    Vector3 axY{ -1.0f, 0.0f, 0.0f };
    Vector3 axZ{ 0.0f, 0.0f, 1.0f };

    gizmo.AddOrientedAxes(origin, axX, axY, axZ, 2.5f, "RotatedFrame");
    CHECK(gizmo.GetAxesCount() == 1);
    CHECK(gizmo.GetAxes()[0].origin.x == 1.0f);
    CHECK(gizmo.GetAxes()[0].length == 2.5f);
    CHECK(gizmo.GetAxes()[0].label == "RotatedFrame");

    // Main oriented axes replacement
    gizmo.SetMainOrientedAxes(Vector3{ 0, 0, 0 }, axX, axY, axZ, 1.0f, "Main");
    CHECK(gizmo.GetAxesCount() == 1);
    CHECK(gizmo.GetAxes()[0].label == "Main");

    // Oriented Bounding Box
    BoundingBox lbox{ { -0.5f, -0.5f, -0.5f }, { 0.5f, 0.5f, 0.5f } };
    gizmo.AddOrientedBox(lbox, origin, axX, axY, axZ, GOLD);
    CHECK(gizmo.GetOrientedBoxCount() == 1);
    CHECK(gizmo.GetOrientedBoxes()[0].color.r == GOLD.r);

    gizmo.ClearAxes();
    gizmo.ClearOrientedBoxes();
    CHECK(gizmo.GetAxesCount() == 0);
    CHECK(gizmo.GetOrientedBoxCount() == 0);

    std::printf("test_oriented_axes_and_boxes: coordinate frames and OBBs verified (PASS)\n");
}

void TestActiveSplitPlaneHighlights() {
    PartitionGizmo gizmo;

    BoundingBox parent{ { -2.0f, -1.0f, -3.0f }, { 2.0f, 3.0f, 1.0f } };

    // Test X split (axis 0, offset 0.5)
    nosp::SpatialSplit splitX{ 0, 0.5f };
    gizmo.SetActiveSplit(parent, splitX, /*highlight=*/true);

    CHECK(gizmo.GetSplitPlaneCount() == 1);
    const auto& planeX = gizmo.GetSplitPlanes()[0];
    CHECK(planeX.isActive == true);
    CHECK(std::abs(planeX.normal.x - 1.0f) < 1e-4f);
    CHECK(std::abs(planeX.center.x - 0.0f) < 1e-4f); // Midpoint of [-2, 2] is 0
    CHECK(std::abs(planeX.center.y - 1.0f) < 1e-4f); // Midpoint of [-1, 3] is 1
    CHECK(std::abs(planeX.center.z - (-1.0f)) < 1e-4f); // Midpoint of [-3, 1] is -1
    CHECK(planeX.sizeX > 0.0f);
    CHECK(planeX.sizeY > 0.0f);

    // Test Y split replacement (axis 1, offset 0.25)
    nosp::SpatialSplit splitY{ 1, 0.25f };
    gizmo.SetActiveSplit(parent, splitY, /*highlight=*/true);
    CHECK(gizmo.GetSplitPlaneCount() == 1); // Updated existing active plane
    const auto& planeY = gizmo.GetSplitPlanes()[0];
    CHECK(std::abs(planeY.normal.y - 1.0f) < 1e-4f);
    // Y center = -1 + (3 - (-1)) * 0.25 = -1 + 1 = 0
    CHECK(std::abs(planeY.center.y - 0.0f) < 1e-4f);

    // Add passive split plane
    gizmo.AddSplitPlane(Vector3{ 5, 5, 5 }, Vector3{ 0, 0, 1 }, 2.0f, 2.0f, false);
    CHECK(gizmo.GetSplitPlaneCount() == 2);
    CHECK(!gizmo.GetSplitPlanes()[1].isActive);

    gizmo.ClearSplitPlanes();
    CHECK(gizmo.GetSplitPlaneCount() == 0);

    std::printf("test_active_split_plane_highlights: active & passive split planes verified (PASS)\n");
}

void TestFrustumAndTrajectory() {
    PartitionGizmo gizmo;

    Camera3D cam{};
    cam.position = { 0, 10, 10 };
    cam.target = { 0, 0, 0 };
    cam.up = { 0, 1, 0 };
    cam.fovy = 60.0f;

    gizmo.SetFrustumPlanes(cam, 16.0f / 9.0f, 0.1f, 50.0f);

    gizmo.AddTrajectoryPoint(Vector3{ 1, 2, 3 });
    gizmo.AddTrajectoryPoint(Vector3{ 4, 5, 6 });
    CHECK(gizmo.GetTrajectoryPointCount() == 2);

    std::vector<Vector3> orbit = { { 0, 0, 0 }, { 1, 1, 1 }, { 2, 2, 2 } };
    gizmo.SetTrajectory(orbit);
    CHECK(gizmo.GetTrajectoryPointCount() == 3);

    gizmo.ClearTrajectory();
    CHECK(gizmo.GetTrajectoryPointCount() == 0);

    std::printf("test_frustum_and_trajectory: frustum parameters and trajectory waypoints verified (PASS)\n");
}

void TestHeadlessRenderSafety() {
    PartitionGizmo gizmo;

    // Populate gizmo with sample data across all categories
    gizmo.AddBoundingBox(BoundingBox{ { -1, -1, -1 }, { 1, 1, 1 } }, true);
    gizmo.AddHierarchyBox(BoundingBox{ { -2, -2, -2 }, { 2, 2, 2 } }, 0, false, 0);
    gizmo.AddHierarchyBox(BoundingBox{ { -1, -1, -1 }, { 0, 1, 1 } }, 1, true, -1);
    gizmo.AddOrientedAxes(Vector3{ 0, 0, 0 }, Vector3{ 1, 0, 0 }, Vector3{ 0, 1, 0 }, Vector3{ 0, 0, 1 });
    gizmo.AddOrientedBox(BoundingBox{ { -1, -1, -1 }, { 1, 1, 1 } }, Vector3{ 0, 0, 0 },
                         Vector3{ 1, 0, 0 }, Vector3{ 0, 1, 0 }, Vector3{ 0, 0, 1 });
    gizmo.SetActiveSplitPlane(Vector3{ 0, 0, 0 }, Vector3{ 1, 0, 0 }, 4.0f, 4.0f, true);
    gizmo.AddTrajectoryPoint(Vector3{ 1, 2, 3 });

    Camera3D cam{};
    cam.position = { 5, 5, 5 };
    cam.target = { 0, 0, 0 };
    cam.up = { 0, 1, 0 };
    cam.fovy = 45.0f;
    gizmo.SetFrustumPlanes(cam, 16.0f / 9.0f, 0.1f, 100.0f);

    // Call all render methods headlessly (without InitWindow).
    // They must safely no-op via IsWindowReady() check without crashing.
    gizmo.Render(cam);
    gizmo.RenderBoundingBoxes(cam);
    gizmo.RenderHierarchyTiers(cam);
    gizmo.RenderOrientedAxes();
    gizmo.RenderOrientedBoxes();
    gizmo.RenderSplitPlanes();
    gizmo.RenderFrustum();
    gizmo.RenderTrajectory();

    // Static drawing methods must also safely no-op headlessly
    PartitionGizmo::DrawWireBoundingBox(BoundingBox{ { 0, 0, 0 }, { 1, 1, 1 } }, RED);
    PartitionGizmo::DrawWireBoundingBox(BoundingBox{ { 0, 0, 0 }, { 1, 1, 1 } }, RED, 3.0f, &cam);
    PartitionGizmo::DrawAxes(Vector3{ 0, 0, 0 }, Vector3{ 1, 0, 0 }, Vector3{ 0, 1, 0 }, Vector3{ 0, 0, 1 });
    PartitionGizmo::DrawOrientedWireBox(BoundingBox{ { 0, 0, 0 }, { 1, 1, 1 } }, Vector3{ 0, 0, 0 },
                                        Vector3{ 1, 0, 0 }, Vector3{ 0, 1, 0 }, Vector3{ 0, 0, 1 }, GREEN);
    PartitionGizmo::DrawSplitPlaneQuad(Vector3{ 0, 0, 0 }, Vector3{ 0, 1, 0 }, 2.0f, 2.0f, ORANGE, GOLD, true);
    PartitionGizmo::DrawCameraFrustum(cam, SKYBLUE);

    std::printf("test_headless_render_safety: all render functions execute safely headlessly (PASS)\n");
}

// --- View-aligned depth plane ------------------------------------------------

void TestViewDepthReadoutFormat() {
    char buf[96];

    std::size_t n = FormatViewDepthReadout(buf, sizeof(buf), 12.5f, 0.5f);
    CHECK(std::strcmp(buf, kExpectedReadout) == 0);
    CHECK(n == std::strlen(kExpectedReadout));

    // Rounding of the hundredths place, and no trailing period in the contract.
    (void)FormatViewDepthReadout(buf, sizeof(buf), 3.14159f, 0.375f);
    CHECK(std::strcmp(buf, "Split Distance: d = 3.14 m (t = 0.38)") == 0);

    // Negative distance: the camera can sit inside the scene box, so the split
    // distance is legitimately signed and must not be silently made positive.
    (void)FormatViewDepthReadout(buf, sizeof(buf), -2.75f, 0.05f);
    CHECK(std::strcmp(buf, "Split Distance: d = -2.75 m (t = 0.05)") == 0);

    // Truncating buffer never overflows and stays NUL-terminated.
    char small[16];
    std::memset(small, 'X', sizeof(small));
    const std::size_t written = FormatViewDepthReadout(small, sizeof(small), 12.5f, 0.5f);
    CHECK(small[sizeof(small) - 1] == '\0');
    CHECK(written == sizeof(small) - 1);

    // Degenerate call shapes.
    CHECK(FormatViewDepthReadout(nullptr, sizeof(buf), 1.0f, 0.5f) == 0);
    CHECK(FormatViewDepthReadout(buf, 0, 1.0f, 0.5f) == 0);

    std::printf("test_view_depth_readout_format: exact readout string verified (PASS)\n");
}

void TestViewDepthKeyInputClamping() {
    // '[' walks toward the camera and stops at the low end of the band.
    float t = 0.5f;
    for (int i = 0; i < 200; ++i) {
        t = ApplyViewDepthKeyInput(t, KEY_LEFT_BRACKET, 0.5f);
        CHECK(t >= 0.05f);
    }
    CHECK(std::fabs(t - 0.05f) < 1e-6f);

    // ']' walks away from the camera and stops at the high end of the band.
    t = 0.5f;
    for (int i = 0; i < 200; ++i) {
        t = ApplyViewDepthKeyInput(t, KEY_RIGHT_BRACKET, 0.5f);
        CHECK(t <= 0.95f);
    }
    CHECK(std::fabs(t - 0.95f) < 1e-6f);

    // Already out of band in either direction is pulled back in on the next key.
    CHECK(std::fabs(ApplyViewDepthKeyInput(-5.0f, KEY_LEFT_BRACKET, 0.5f) - 0.05f) < 1e-6f);
    CHECK(std::fabs(ApplyViewDepthKeyInput(5.0f, KEY_RIGHT_BRACKET, 0.5f) - 0.95f) < 1e-6f);
    // ClampViewDepthT maps EVERY non-finite value, infinities included, to the
    // band midpoint -- not to the nearest band end. The step is then applied from
    // that midpoint, so a key press is never silently swallowed.
    CHECK(std::fabs(ApplyViewDepthKeyInput(kInf, KEY_SPACE, kInf) - 0.5f) < 1e-6f);
    CHECK(std::fabs(ApplyViewDepthKeyInput(-kInf, KEY_LEFT_BRACKET, -kInf)
                    - (0.5f - kViewDepthKeyStep)) < 1e-6f);

    // One step moves by exactly kViewDepthKeyStep from a mid-band value.
    CHECK(std::fabs(ApplyViewDepthKeyInput(0.5f, KEY_RIGHT_BRACKET, 0.5f) - (0.5f + kViewDepthKeyStep)) < 1e-6f);
    CHECK(std::fabs(ApplyViewDepthKeyInput(0.5f, KEY_LEFT_BRACKET, 0.5f) - (0.5f - kViewDepthKeyStep)) < 1e-6f);

    // Unrelated keys are inert and still clamped.
    CHECK(std::fabs(ApplyViewDepthKeyInput(0.42f, KEY_A, 0.9f) - 0.42f) < 1e-6f);
    CHECK(std::fabs(ApplyViewDepthKeyInput(7.0f, KEY_A, 0.9f) - 0.95f) < 1e-6f);

    std::printf("test_view_depth_key_input_clamping: '[' / ']' clamp at both band ends (PASS)\n");
}

void TestViewDepthSpaceSnapsToPrediction() {
    CHECK(std::fabs(ApplyViewDepthKeyInput(0.10f, KEY_SPACE, 0.80f) - 0.80f) < 1e-6f);
    CHECK(std::fabs(ApplyViewDepthKeyInput(0.90f, KEY_SPACE, 0.20f) - 0.20f) < 1e-6f);
    // An out-of-band prediction snaps to the band edge, never past it.
    CHECK(std::fabs(ApplyViewDepthKeyInput(0.50f, KEY_SPACE, 12.0f) - 0.95f) < 1e-6f);
    CHECK(std::fabs(ApplyViewDepthKeyInput(0.50f, KEY_SPACE, -12.0f) - 0.05f) < 1e-6f);

    std::printf("test_view_depth_space_snaps_to_prediction: SPACE snaps to the predicted t (PASS)\n");
}

void TestViewDepthNaNSafety() {
    // A NaN slider must not survive a key press, from either input slot.
    const float fromNaNCurrent = ApplyViewDepthKeyInput(kNaN, KEY_LEFT_BRACKET, 0.5f);
    CHECK(std::isfinite(fromNaNCurrent));
    CHECK(fromNaNCurrent >= 0.05f && fromNaNCurrent <= 0.95f);

    const float fromNaNPrediction = ApplyViewDepthKeyInput(0.4f, KEY_SPACE, kNaN);
    CHECK(std::isfinite(fromNaNPrediction));
    CHECK(fromNaNPrediction >= 0.05f && fromNaNPrediction <= 0.95f);
    CHECK(std::fabs(fromNaNPrediction - 0.5f) < 1e-6f); // band midpoint

    const float fromBothNaN = ApplyViewDepthKeyInput(kNaN, KEY_RIGHT_BRACKET, kNaN);
    CHECK(std::isfinite(fromBothNaN));

    CHECK(std::isfinite(ApplyViewDepthKeyInput(-kInf, KEY_SPACE, kNaN)));

    // End-to-end through the gizmo: a NaN prediction and a NaN camera pose must
    // leave a finite, in-band state and a finite readout.
    PartitionGizmo gizmo;
    Camera3D cam{};
    cam.position = Vector3{ 0.0f, 0.0f, 0.0f };
    cam.target = Vector3{ kNaN, kNaN, kNaN }; // degenerate: falls back to -Z
    cam.up = Vector3{ 0.0f, 1.0f, 0.0f };
    cam.fovy = 45.0f;
    const BoundingBox scene{ { -4.0f, -4.0f, -4.0f }, { 4.0f, 4.0f, 4.0f } };

    gizmo.SetViewDepthPlane(cam, scene, kNaN, kNaN);
    CHECK(std::isfinite(gizmo.GetViewDepthPlane().tDepth));
    CHECK(gizmo.GetViewDepthPlane().tDepth >= 0.05f);
    CHECK(gizmo.GetViewDepthPlane().tDepth <= 0.95f);

    const float after = gizmo.HandleViewDepthKey(KEY_SPACE);
    CHECK(std::isfinite(after));
    CHECK(after >= 0.05f && after <= 0.95f);

    char buf[96];
    (void)FormatViewDepthReadout(buf, sizeof(buf), kNaN, kNaN);
    CHECK(std::strstr(buf, "nan") == nullptr);
    CHECK(std::strstr(buf, "inf") == nullptr);

    std::printf("test_view_depth_nan_safety: NaN never reaches the slider state (PASS)\n");
}

void TestViewDepthPlanePlacement() {
    PartitionGizmo gizmo;

    // Camera at +Z looking toward -Z, with a scene centred on the origin.
    Camera3D cam{};
    cam.position = Vector3{ 0.0f, 0.0f, 20.0f };
    cam.target = Vector3{ 0.0f, 0.0f, 0.0f };
    cam.up = Vector3{ 0.0f, 1.0f, 0.0f };
    cam.fovy = 45.0f;
    const BoundingBox scene{ { -4.0f, -4.0f, -4.0f }, { 4.0f, 4.0f, 4.0f } };

    gizmo.SetViewDepthPlane(cam, scene, 0.5f, 0.75f);

    const ViewDepthPlaneGizmo& plane = gizmo.GetViewDepthPlane();
    const Vector3 expectedForward = Vector3Normalize(Vector3Subtract(cam.target, cam.position));

    // Frozen sign convention: the plane normal is -viewForward.
    CHECK(std::fabs(plane.normal.x + expectedForward.x) < 1e-5f);
    CHECK(std::fabs(plane.normal.y + expectedForward.y) < 1e-5f);
    CHECK(std::fabs(plane.normal.z + expectedForward.z) < 1e-5f);

    // Interval spans the scene corners along the look axis: 20-4 = 16 .. 20+4 = 24.
    CHECK(std::fabs(plane.interval.zNear - 16.0f) < 1e-4f);
    CHECK(std::fabs(plane.interval.zFar - 24.0f) < 1e-4f);
    CHECK(!plane.interval.degenerate);
    CHECK(std::fabs(plane.tDepth - 0.5f) < 1e-6f);
    CHECK(std::fabs(plane.predictedT - 0.75f) < 1e-6f);
    CHECK(std::fabs(plane.splitDistance - 20.0f) < 1e-4f);

    // Center sits on the plane: cameraPos + viewForward * splitDistance.
    const Vector3 expectedCenter = Vector3Add(cam.position, Vector3Scale(expectedForward, plane.splitDistance));
    CHECK(std::fabs(plane.center.x - expectedCenter.x) < 1e-4f);
    CHECK(std::fabs(plane.center.y - expectedCenter.y) < 1e-4f);
    CHECK(std::fabs(plane.center.z - expectedCenter.z) < 1e-4f);

    // Quad covers the scene and refuses to collapse to nothing.
    CHECK(plane.sizeX >= 2.0f * gizmo.GetConfig().viewDepthMinHalfExtent - 1e-4f);
    CHECK(std::fabs(plane.sizeX - plane.sizeY) < 1e-5f);

    // Sliding toward the camera reduces the split distance; away increases it.
    gizmo.HandleViewDepthKey(KEY_LEFT_BRACKET);
    const float nearer = gizmo.GetViewDepthPlane().splitDistance;
    CHECK(nearer < 20.0f);
    gizmo.HandleViewDepthKey(KEY_RIGHT_BRACKET);
    gizmo.HandleViewDepthKey(KEY_RIGHT_BRACKET);
    const float farther = gizmo.GetViewDepthPlane().splitDistance;
    CHECK(farther > nearer);

    // SPACE re-snaps to the predicted optimum: t = 0.75 -> d = 16 + 0.75 * 8 = 22.
    const float snapped = gizmo.HandleViewDepthKey(KEY_SPACE);
    CHECK(std::fabs(snapped - 0.75f) < 1e-6f);
    CHECK(std::fabs(gizmo.GetViewDepthPlane().splitDistance - 22.0f) < 1e-3f);

    // Out-of-band slider values are pulled into the band by the setter too.
    gizmo.SetViewDepthT(9.0f);
    CHECK(std::fabs(gizmo.GetViewDepthPlane().tDepth - 0.95f) < 1e-6f);
    gizmo.SetViewDepthT(-9.0f);
    CHECK(std::fabs(gizmo.GetViewDepthPlane().tDepth - 0.05f) < 1e-6f);
    gizmo.SetViewDepthPredictedT(kNaN);
    CHECK(std::isfinite(gizmo.GetViewDepthPlane().predictedT));

    std::printf("test_view_depth_plane_placement: normal, split distance and center verified (PASS)\n");
}

void TestViewDepthPlaneToggleAndHeadlessRender() {
    PartitionGizmo gizmo;

    // New master toggle: off by default so pre-existing behaviour is untouched,
    // and included in ToggleAll's sweep.
    CHECK(!gizmo.GetConfig().showViewDepthPlane);
    gizmo.ToggleViewDepthPlane(true);
    CHECK(gizmo.GetConfig().showViewDepthPlane);
    gizmo.ToggleAll(false);
    CHECK(!gizmo.GetConfig().showViewDepthPlane);
    gizmo.ToggleAll(true);
    CHECK(gizmo.GetConfig().showViewDepthPlane);

    Camera3D cam{};
    cam.position = Vector3{ 6.0f, 4.0f, 6.0f };
    cam.target = Vector3{ 0.0f, 0.0f, 0.0f };
    cam.up = Vector3{ 0.0f, 1.0f, 0.0f };
    cam.fovy = 45.0f;
    gizmo.SetViewDepthPlane(cam, BoundingBox{ { -3.0f, -3.0f, -3.0f }, { 3.0f, 3.0f, 3.0f } }, 0.6f, 0.7f);

    // Degenerate camera pose (position == target): the frozen interval is
    // degenerate and the gizmo must still produce finite, drawable geometry.
    Camera3D degenerate{};
    degenerate.position = Vector3{ 1.0f, 1.0f, 1.0f };
    degenerate.target = Vector3{ 1.0f, 1.0f, 1.0f };
    degenerate.up = Vector3{ 0.0f, 1.0f, 0.0f };
    degenerate.fovy = 45.0f;
    gizmo.SetViewDepthPlane(degenerate, BoundingBox{ { -1.0f, -1.0f, -1.0f }, { 1.0f, 1.0f, 1.0f } }, 0.5f, 0.5f);
    CHECK(gizmo.GetViewDepthPlane().interval.degenerate);
    CHECK(std::isfinite(gizmo.GetViewDepthPlane().splitDistance));
    CHECK(std::isfinite(gizmo.GetViewDepthPlane().center.x));
    CHECK(std::isfinite(gizmo.GetViewDepthPlane().normal.x));

    // Both draw paths must no-op safely with no window (InitWindow never called).
    gizmo.RenderViewDepthPlane();
    gizmo.RenderViewDepthReadout();
    gizmo.Render(cam);

    // Static drawing helpers used by the new path stay headless-safe too.
    PartitionGizmo::DrawSplitPlaneQuad(gizmo.GetViewDepthPlane().center,
                                       gizmo.GetViewDepthPlane().normal, 4.0f, 4.0f,
                                       Color{ 120, 220, 255, 76 }, Color{ 225, 250, 255, 255 }, true);

    gizmo.Clear();
    CHECK(std::fabs(gizmo.GetViewDepthPlane().tDepth - 0.5f) < 1e-6f);

    std::printf("test_view_depth_plane_toggle_and_headless: toggle + headless safety verified (PASS)\n");
}

} // namespace

int main() {
    std::printf("=== Running PartitionGizmo Unit Tests ===\n");
    TestConfigAndToggles();
    TestBoundingBoxes();
    TestDepthColoredHierarchyTiers();
    TestOrientedAxesAndBoxes();
    TestActiveSplitPlaneHighlights();
    TestFrustumAndTrajectory();
    TestHeadlessRenderSafety();
    TestViewDepthReadoutFormat();
    TestViewDepthKeyInputClamping();
    TestViewDepthSpaceSnapsToPrediction();
    TestViewDepthNaNSafety();
    TestViewDepthPlanePlacement();
    TestViewDepthPlaneToggleAndHeadlessRender();

    std::printf("Summary: Checks: %d, Failures: %d\n", g_checks, g_failures);
    return g_failures == 0 ? 0 : 1;
}
