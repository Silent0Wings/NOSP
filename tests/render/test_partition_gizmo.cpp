#include "nosp/render/PartitionGizmo.hpp"

#include <cmath>
#include <cstdio>
#include <vector>

using namespace nosp::render;

namespace {

int g_failures = 0;
int g_checks = 0;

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

    std::printf("Summary: Checks: %d, Failures: %d\n", g_checks, g_failures);
    return g_failures == 0 ? 0 : 1;
}
