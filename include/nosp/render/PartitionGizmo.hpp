#pragma once

#include "nosp/Core.hpp"
#include "nosp/spatial/ViewAlignedSplitter.hpp"
#include "raylib.h"

#include <array>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <span>
#include <string>
#include <vector>

namespace nosp::render {

/// Display filter mode for hierarchical tree nodes
enum class HierarchyFilterMode {
    ALL_NODES,       ///< Render both internal nodes and leaf nodes
    INTERNAL_ONLY,   ///< Render only internal partition nodes
    LEAVES_ONLY      ///< Render only leaf node bounding boxes
};

/// Preset color palette choices for depth tiers
enum class TierPalettePreset {
    DEFAULT_CONTRAST, ///< Vibrant distinct colors for spatial tree depths
    WARM_TO_COOL,     ///< Crimson -> Orange -> Gold -> Emerald -> Sky -> Violet
    COOL_TO_WARM,     ///< Violet -> Sky -> Emerald -> Gold -> Orange -> Crimson
    CYBER_NEON,       ///< Neon Pink -> Cyan -> Lime -> Yellow -> Purple
    MONOCHROME_FADE   ///< Bright white fading to muted slate by depth
};

/// Visualization configuration for PartitionGizmo
struct PartitionGizmoConfig {
    // Master toggles
    bool showBoundingBoxes = true;       ///< Toggle spatial partition AABB wireframes
    bool showHierarchyTiers = true;      ///< Toggle depth-colored hierarchy box tiers
    bool showOrientedAxes = true;        ///< Toggle oriented coordinate axes
    bool showOrientedBoxes = true;       ///< Toggle oriented bounding boxes (OBBs)
    bool showSplitPlanes = true;         ///< Toggle split plane quads and highlights
    bool showFrustum = true;             ///< Toggle camera viewing frustum wireframe
    bool showTrajectory = true;          ///< Toggle orbital camera trajectory spline
    bool showViewDepthPlane = false;     ///< Toggle the view-aligned depth split plane + readout

    // Styling & behavioral options
    bool colorByVisibility = true;       ///< Color AABBs by visible (green) / culled (red)
    bool colorByDepth = true;            ///< Color hierarchy boxes by depth tier
    bool showSplitAxisHints = true;      ///< Draw interior split direction line for internal nodes
    bool showPlaneNormals = true;        ///< Draw normal arrow on split planes
    bool highlightActiveSplit = true;    ///< Accented border and indicator for active split plane
    bool showOriginSpheres = true;       ///< Draw origin sphere for oriented axes frames

    // Depth tier filtering
    std::uint32_t minDepth = 0;          ///< Minimum depth tier to display (inclusive)
    std::uint32_t maxDepth = 32;         ///< Maximum depth tier to display (inclusive)
    HierarchyFilterMode hierarchyFilter = HierarchyFilterMode::ALL_NODES;

    // Geometric parameters
    float lineThickness = 1.0f;          ///< Wireframe line thickness scale
    float planeAlpha = 0.35f;            ///< Alpha transparency for passive split planes [0.0, 1.0]
    float activePlaneAlpha = 0.55f;      ///< Alpha transparency for active split planes [0.0, 1.0]
    float axisLength = 2.0f;             ///< Length of coordinate axis lines
    float axisSphereRadius = 0.05f;      ///< Radius of coordinate frame origin marker sphere
    float normalArrowLength = 0.8f;      ///< Length of normal indicator arrow on split planes
    float trajectoryPointSize = 0.08f;   ///< Radius of trajectory waypoint markers
    float viewDepthPlaneAlpha = 0.30f;   ///< Alpha of the view-depth plane fill [0.0, 1.0]
    float viewDepthMinHalfExtent = 6.0f; ///< Floor for the view-depth quad half-size (world units)
    float viewDepthIndicatorTick = 0.25f;///< Tick length on the camera-to-plane distance indicator

    // Colors
    Color visibleColor = GREEN;          ///< Visible bounding boxes
    Color culledColor = RED;             ///< Culled bounding boxes
    Color activePlaneColor = ORANGE;     ///< Active split plane fill
    Color activeOutlineColor = GOLD;     ///< Active split plane border highlight
    Color passivePlaneColor = Color{ 100, 180, 255, 255 }; ///< Passive split plane fill
    Color passiveOutlineColor = Color{ 160, 210, 255, 255 };///< Passive split plane border
    Color frustumColor = SKYBLUE;        ///< Frustum wireframe
    Color trajectoryColor = YELLOW;     ///< Trajectory spline and points
    Color axisXColor = RED;              ///< Local X axis (tangent)
    Color axisYColor = GREEN;            ///< Local Y axis (bitangent / up)
    Color axisZColor = BLUE;             ///< Local Z axis (normal / forward)
    Color viewDepthPlaneColor = Color{ 120, 220, 255, 255 };   ///< View-depth plane fill
    Color viewDepthOutlineColor = Color{ 225, 250, 255, 255 }; ///< View-depth plane border
    Color viewDepthIndicatorColor = Color{ 255, 205, 80, 255 };///< Camera-to-plane distance indicator
    Color viewDepthReadoutColor = RAYWHITE;                    ///< Distance readout text

    // View-depth readout placement (screen space, drawn outside BeginMode3D)
    Vector2 viewDepthReadoutPos = Vector2{ 12.0f, 92.0f };
    int viewDepthReadoutFontSize = 16;
};

/// Basic spatial partition bounding box
struct PartitionBox {
    BoundingBox box{};
    bool isVisible = true;
    Color customColor = BLANK;           ///< If non-BLANK, overrides visibility color
};

/// Hierarchical partition node box with depth tier
struct HierarchyTierBox {
    BoundingBox box{};
    std::uint32_t depth = 0;             ///< Tree hierarchy depth (0 = root)
    bool isLeaf = false;                 ///< Leaf node vs internal node
    bool isVisible = true;               ///< Frustum query visibility status
    int splitAxis = -1;                  ///< 0=X, 1=Y, 2=Z, -1=none
    Color customColor = BLANK;           ///< Custom override color (if BLANK, uses tier color)
};

/// Oriented coordinate frame gizmo
struct OrientedAxesGizmo {
    Vector3 origin{ 0.0f, 0.0f, 0.0f };
    Vector3 axisX{ 1.0f, 0.0f, 0.0f };   ///< Local X axis (tangent)
    Vector3 axisY{ 0.0f, 1.0f, 0.0f };   ///< Local Y axis (bitangent)
    Vector3 axisZ{ 0.0f, 0.0f, 1.0f };   ///< Local Z axis (normal)
    float length = 1.5f;                 ///< Length of axis lines
    std::string label;                   ///< Frame identifier / label
    bool drawOriginSphere = true;
};

/// Oriented bounding box (OBB) gizmo transformed by frame
struct OrientedBoxGizmo {
    BoundingBox localBox{};              ///< Extents in local frame space
    Vector3 origin{ 0.0f, 0.0f, 0.0f };  ///< Frame centroid / origin
    Vector3 axisX{ 1.0f, 0.0f, 0.0f };   ///< Local X axis direction
    Vector3 axisY{ 0.0f, 1.0f, 0.0f };   ///< Local Y axis direction
    Vector3 axisZ{ 0.0f, 0.0f, 1.0f };   ///< Local Z axis direction
    Color color = YELLOW;
};

/// Split plane visualization definition
struct SplitPlaneGizmo {
    Vector3 center{ 0.0f, 0.0f, 0.0f };
    Vector3 normal{ 0.0f, 1.0f, 0.0f };
    float sizeX = 4.0f;
    float sizeY = 4.0f;
    Color fillColor = ORANGE;
    Color outlineColor = GOLD;
    bool isActive = true;                ///< Whether highlighted as the active split
    float alpha = 0.5f;
    bool showNormal = true;
};

/// Trajectory waypoint for camera orbital paths
struct TrajectoryWaypoint {
    Vector3 position{ 0.0f, 0.0f, 0.0f };
    Color color = YELLOW;
    float radius = 0.08f;
};

/// Slider step applied by one '[' or ']' key press.
inline constexpr float kViewDepthKeyStep = 0.02f;

/// View-aligned depth split plane state.
///
/// `normal` is `-viewForward` and `center` sits at `splitDistance` along the
/// look axis, both taken straight from the frozen splitter so the drawn plane
/// and the plane the index partitions against cannot drift apart. The slider
/// (`tDepth`) is the normalized position inside `interval`, not a world
/// coordinate, so it survives camera motion.
struct ViewDepthPlaneGizmo {
    spatial::ViewDepthInterval interval{}; ///< Camera-relative depth band (frozen contract)
    float tDepth = 0.5f;                   ///< Normalized slider, clamped into the band
    float predictedT = 0.5f;               ///< Neural-predicted optimum; SPACE snaps to this
    float splitDistance = 0.0f;            ///< Absolute distance from cameraPos to the plane
    Vector3 center{};                      ///< Plane center = cameraPos + viewForward * splitDistance
    Vector3 normal{ 0.0f, 0.0f, 1.0f };    ///< -viewForward, so h >= 0 is the NEAR side
    float sizeX = 8.0f;                    ///< Drawn quad width (world units)
    float sizeY = 8.0f;                    ///< Drawn quad height (world units)
};

/// Pure key routing for the view-depth slider: no window, no gizmo instance and
/// no global state, so the interactive behaviour is unit-testable headlessly.
///
/// '[' slides the plane toward the camera (smaller depth), ']' slides it away,
/// SPACE snaps to \p predictedT, any other key leaves the slider alone. Every
/// return value passes through ClampViewDepthT, which is what makes a NaN
/// \p currentT or a NaN \p predictedT land on the band midpoint instead of
/// entering the state: a NaN slider would make every signed-distance comparison
/// false and silently collapse the partition to one side.
[[nodiscard]] inline float ApplyViewDepthKeyInput(float currentT, int key, float predictedT) noexcept {
    const float base = spatial::ClampViewDepthT(currentT);
    switch (key) {
        case KEY_LEFT_BRACKET:
            return spatial::ClampViewDepthT(base - kViewDepthKeyStep);
        case KEY_RIGHT_BRACKET:
            return spatial::ClampViewDepthT(base + kViewDepthKeyStep);
        case KEY_SPACE:
            return spatial::ClampViewDepthT(predictedT);
        default:
            return base;
    }
}

/// Write the exact readout line `Split Distance: d = %.2f m (t = %.2f)` into
/// \p out (NUL-terminated). Returns the number of characters written, excluding
/// the terminator; 0 when \p out is null or \p outCapacity is 0.
///
/// Non-finite inputs are printed as 0.00 rather than "nan": the readout is a
/// debug echo of live state and must stay printable. The value is deliberately
/// NOT re-clamped here -- clamping belongs to the slider update path
/// (ApplyViewDepthKeyInput / SetViewDepthT), so a caller inspecting an
/// out-of-band snapshot sees what it actually holds.
[[nodiscard]] std::size_t FormatViewDepthReadout(char* out, std::size_t outCapacity,
                                                 float splitDistance, float tDepth) noexcept;

/// Comprehensive 3D Partition Gizmo Visualizer and Renderer
///
/// Implements 3D gizmo rendering for:
///   1. Spatial partition bounding boxes (AABBs) with visibility status
///   2. Depth-colored hierarchy wireframe box tiers with level filtering
///   3. Oriented coordinate axes and rotated OBBs
///   4. Active split plane highlights with normal indicators
///   5. Camera viewing frustum and orbital trajectory path splines
///   6. View-aligned depth split plane (normal = -viewForward) with a
///      camera-to-plane distance indicator and a split-distance readout,
///      slid interactively with '[' / ']' and snapped with SPACE
class PartitionGizmo {
public:
    /// Constructor with default configuration
    PartitionGizmo();

    /// Constructor with custom configuration
    explicit PartitionGizmo(const PartitionGizmoConfig& config);

    // --- Configuration & Toggles ---------------------------------------------
    void SetConfig(const PartitionGizmoConfig& config);
    [[nodiscard]] const PartitionGizmoConfig& GetConfig() const noexcept;
    [[nodiscard]] PartitionGizmoConfig& Config() noexcept;

    void ToggleAll(bool enabled);
    void ToggleBoundingBoxes(bool enabled);
    void ToggleHierarchyTiers(bool enabled);
    void ToggleOrientedAxes(bool enabled);
    void ToggleOrientedBoxes(bool enabled);
    void ToggleSplitPlanes(bool enabled);
    void ToggleFrustum(bool enabled);
    void ToggleTrajectory(bool enabled);
    void ToggleViewDepthPlane(bool enabled);

    void SetDepthRange(std::uint32_t minDepth, std::uint32_t maxDepth);
    void SetHierarchyFilter(HierarchyFilterMode mode);

    // --- Depth Tier Palette Management ---------------------------------------
    void SetTierPalettePreset(TierPalettePreset preset);
    void SetTierColor(std::uint32_t depth, Color color);
    [[nodiscard]] Color GetTierColor(std::uint32_t depth) const;
    void SetTierVisible(std::uint32_t depth, bool visible);
    [[nodiscard]] bool IsTierVisible(std::uint32_t depth) const;
    void ResetTierVisibility();

    // --- Spatial Partition Bounding Boxes (AABBs) ----------------------------
    std::size_t AddBoundingBox(const BoundingBox& box, bool isVisible = true, Color customColor = BLANK);
    void SetBoundingBoxes(std::span<const BoundingBox> boxes, std::span<const std::uint8_t> visibility = {});
    void SetBoundingBoxes(std::span<const BoundingBox> boxes, const std::vector<bool>& visibility);
    void UpdateBoundingBox(std::size_t index, const BoundingBox& box, bool isVisible);
    void UpdateBoundingBoxVisibility(std::size_t index, bool isVisible);
    void ClearBoundingBoxes();
    [[nodiscard]] std::size_t GetBoundingBoxCount() const noexcept;
    [[nodiscard]] const std::vector<PartitionBox>& GetBoundingBoxes() const noexcept;

    // --- Depth-Colored Hierarchy Box Tiers -----------------------------------
    std::size_t AddHierarchyBox(const BoundingBox& box, std::uint32_t depth,
                                bool isLeaf = false, int splitAxis = -1,
                                bool isVisible = true, Color customColor = BLANK);
    void SetHierarchyBoxes(std::span<const HierarchyTierBox> boxes);
    void UpdateHierarchyBox(std::size_t index, const BoundingBox& box, std::uint32_t depth,
                            bool isLeaf = false, int splitAxis = -1, bool isVisible = true);
    void ClearHierarchy();
    [[nodiscard]] std::size_t GetHierarchyBoxCount() const noexcept;
    [[nodiscard]] std::size_t GetHierarchyBoxCountAtDepth(std::uint32_t depth) const;
    [[nodiscard]] std::uint32_t GetMaxDepth() const noexcept;
    [[nodiscard]] const std::vector<HierarchyTierBox>& GetHierarchyBoxes() const noexcept;

    // --- Oriented Coordinate Axes & OBBs -------------------------------------
    std::size_t AddOrientedAxes(const Vector3& origin, const Vector3& axisX,
                                const Vector3& axisY, const Vector3& axisZ,
                                float length = 1.5f, const std::string& label = "");
    void SetMainOrientedAxes(const Vector3& origin, const Vector3& axisX,
                             const Vector3& axisY, const Vector3& axisZ,
                             float length = 1.5f, const std::string& label = "");
    std::size_t AddOrientedBox(const BoundingBox& localBox, const Vector3& origin,
                               const Vector3& axisX, const Vector3& axisY,
                               const Vector3& axisZ, Color color = YELLOW);
    void ClearAxes();
    void ClearOrientedBoxes();
    [[nodiscard]] std::size_t GetAxesCount() const noexcept;
    [[nodiscard]] std::size_t GetOrientedBoxCount() const noexcept;
    [[nodiscard]] const std::vector<OrientedAxesGizmo>& GetAxes() const noexcept;
    [[nodiscard]] const std::vector<OrientedBoxGizmo>& GetOrientedBoxes() const noexcept;

    // --- Split Plane Highlights ----------------------------------------------
    /// Set the active split plane from a parent bounding box and a normalized SpatialSplit
    void SetActiveSplit(const BoundingBox& parentBounds, const SpatialSplit& split, bool highlight = true);
    /// Set the active split plane directly by center and normal
    void SetActiveSplitPlane(const Vector3& center, const Vector3& normal,
                             float sizeX, float sizeY, bool highlight = true);
    std::size_t AddSplitPlane(const Vector3& center, const Vector3& normal,
                              float sizeX, float sizeY, bool isActive = false,
                              Color fill = ORANGE, Color outline = GOLD);
    void ClearSplitPlanes();
    [[nodiscard]] std::size_t GetSplitPlaneCount() const noexcept;
    [[nodiscard]] const std::vector<SplitPlaneGizmo>& GetSplitPlanes() const noexcept;

    // --- View-Aligned Depth Split Plane ---------------------------------------
    /// Install / refresh the interactive depth plane from a camera pose and the
    /// scene bounds. \p tDepth selects the split inside the camera-relative depth
    /// band; \p predictedT is the neural-predicted optimum that SPACE snaps to.
    /// Both are clamped through ClampViewDepthT.
    void SetViewDepthPlane(const Camera3D& camera, const BoundingBox& sceneBounds,
                           float tDepth, float predictedT = 0.5f);
    /// Re-place the plane at a new slider value, reusing the stored camera pose
    /// and scene bounds (the '[' / ']' / SPACE path).
    void SetViewDepthT(float tDepth);
    /// Update the neural-predicted optimum without moving the plane.
    void SetViewDepthPredictedT(float predictedT);
    /// Apply one key event to the slider and re-place the plane. Returns the
    /// resulting (clamped) slider value. Safe with no window: it touches no
    /// Raylib state.
    float HandleViewDepthKey(int key);
    [[nodiscard]] const ViewDepthPlaneGizmo& GetViewDepthPlane() const noexcept { return viewDepthPlane_; }

    // --- Frustum & Trajectory ------------------------------------------------
    void SetFrustum(const Camera3D& camera);
    void SetFrustumPlanes(const Camera3D& camera, float aspect, float nearD, float farD);
    void AddTrajectoryPoint(const Vector3& position, Color color = YELLOW);
    void SetTrajectory(const std::vector<Vector3>& points, Color color = YELLOW);
    void ClearTrajectory();
    [[nodiscard]] std::size_t GetTrajectoryPointCount() const noexcept;

    // --- Clear All -----------------------------------------------------------
    void Clear();

    // --- 3D Rendering (Raylib Mode3D context) ---------------------------------
    /// Renders all active gizmo components. Safe to call headlessly (no-ops if window not ready).
    void Render(const Camera3D& camera);

    void RenderBoundingBoxes(const Camera3D& camera);
    void RenderHierarchyTiers(const Camera3D& camera);
    void RenderOrientedAxes();
    void RenderOrientedBoxes();
    void RenderSplitPlanes();
    void RenderFrustum();
    void RenderTrajectory();
    /// Draw the view-depth plane quad and the camera-to-plane distance
    /// indicator. 3D geometry only, so it belongs inside BeginMode3D alongside
    /// the other Render* methods.
    void RenderViewDepthPlane();
    /// Draw the split-distance text readout. 2D only, so it must be called
    /// OUTSIDE BeginMode3D (inside it the perspective matrix would skew the
    /// glyphs).
    void RenderViewDepthReadout();

    // --- Static Direct Drawing Utilities -------------------------------------
    /// Draw a 12-edge 3D wireframe bounding box.
    /// \param thickness Stroke weight; values above 1 switch to a cuboid wire
    ///        pass because Raylib's DrawLine3D is fixed at 1px.
    /// \param camera Non-null enables the weighted pass; nullptr always draws
    ///        the plain 1px 12-segment wireframe.
    static void DrawWireBoundingBox(const BoundingBox& box, Color color,
                                    float thickness = 1.0f,
                                    const Camera3D* camera = nullptr);

    /// Draw 3D oriented coordinate axes (RGB = XYZ)
    static void DrawAxes(const Vector3& origin, const Vector3& x, const Vector3& y,
                         const Vector3& z, float length = 1.5f,
                         float sphereRadius = 0.05f, bool drawSphere = true);

    /// Draw a transformed oriented bounding box wireframe
    static void DrawOrientedWireBox(const BoundingBox& localBox, const Vector3& origin,
                                    const Vector3& x, const Vector3& y,
                                    const Vector3& z, Color color);

    /// Draw an oriented quad split plane with border and optional normal arrow
    static void DrawSplitPlaneQuad(const Vector3& center, const Vector3& normal,
                                   float sizeX, float sizeY, Color fillColor,
                                   Color outlineColor, bool highlight = false,
                                   bool drawNormal = true, float normalLength = 0.8f);

    /// Draw 3D camera viewing frustum wireframe
    static void DrawCameraFrustum(const Camera3D& camera, Color color,
                                  float aspect = 16.0f / 9.0f,
                                  float nearPlane = 0.1f, float farPlane = 100.0f);

private:
    PartitionGizmoConfig config_;

    std::vector<PartitionBox> boundingBoxes_;
    std::vector<HierarchyTierBox> hierarchyBoxes_;
    std::vector<OrientedAxesGizmo> axesList_;
    std::vector<OrientedBoxGizmo> orientedBoxes_;
    std::vector<SplitPlaneGizmo> splitPlanes_;
    std::vector<TrajectoryWaypoint> trajectoryPoints_;

    Camera3D frustumCamera_{};
    bool hasFrustumCamera_ = false;
    float frustumAspect_ = 16.0f / 9.0f;
    float frustumNear_ = 0.1f;
    float frustumFar_ = 100.0f;

    std::vector<Color> tierPalette_;
    std::vector<bool> tierVisibilityMask_;

    ViewDepthPlaneGizmo viewDepthPlane_{};
    /// Scene bounds of the most recent SetViewDepthPlane call. Retained so a
    /// slider-only update can resize the quad without the caller passing the
    /// scene again on every key press.
    BoundingBox viewDepthSceneBounds_{};

    void InitializeDefaultPalette(TierPalettePreset preset);

    /// Re-derive splitDistance, center, normal and quad size from the stored
    /// interval at an already-clamped slider value.
    void PlaceViewDepthPlane(float tClamped) noexcept;
};

// ---------------------------------------------------------------------------
// View-depth helpers, defined inline on purpose.
//
// PartitionGizmo.cpp is also compiled into render-only targets that do not link
// the spatial splitter (nosp_benchmark_gui_demo, nosp_partition_gizmo_demo), and
// the MinGW driver links a whole object file: an out-of-line call to
// ClampViewDepthT/BuildViewDepthSplit/DepthAt here would leave every one of those
// targets with an unresolved symbol. Inline definitions emit code only into the
// translation units that actually drive the plane, which keeps the render
// layer's existing link surface exactly as it was.
// ---------------------------------------------------------------------------

namespace detail {

/// Half-diagonal of a box: a rotation-independent quad size that always covers
/// the scene seen from anywhere on the orbit, and a stable one (it does not
/// flicker as the camera turns, unlike a projected extent).
[[nodiscard]] inline float SceneHalfExtent(const BoundingBox& bounds) noexcept {
    const float dx = bounds.max.x - bounds.min.x;
    const float dy = bounds.max.y - bounds.min.y;
    const float dz = bounds.max.z - bounds.min.z;
    if (!(dx >= 0.0f) || !(dy >= 0.0f) || !(dz >= 0.0f)) {
        return 0.0f; // inverted or non-finite box: let the caller's floor win
    }
    return 0.5f * std::sqrt(dx * dx + dy * dy + dz * dz);
}

} // namespace detail

inline void PartitionGizmo::SetViewDepthPlane(const Camera3D& camera, const BoundingBox& sceneBounds,
                                              float tDepth, float predictedT) {
    viewDepthSceneBounds_ = sceneBounds;
    viewDepthPlane_.interval = spatial::ComputeViewDepthInterval(camera, sceneBounds);
    viewDepthPlane_.predictedT = spatial::ClampViewDepthT(predictedT);
    PlaceViewDepthPlane(spatial::ClampViewDepthT(tDepth));
}

inline void PartitionGizmo::SetViewDepthT(float tDepth) {
    PlaceViewDepthPlane(spatial::ClampViewDepthT(tDepth));
}

inline void PartitionGizmo::SetViewDepthPredictedT(float predictedT) {
    viewDepthPlane_.predictedT = spatial::ClampViewDepthT(predictedT);
}

inline float PartitionGizmo::HandleViewDepthKey(int key) {
    const float next = ApplyViewDepthKeyInput(viewDepthPlane_.tDepth, key, viewDepthPlane_.predictedT);
    PlaceViewDepthPlane(next);
    return viewDepthPlane_.tDepth;
}

inline void PartitionGizmo::PlaceViewDepthPlane(float tClamped) noexcept {
    ViewDepthPlaneGizmo& plane = viewDepthPlane_;
    plane.tDepth = tClamped;
    plane.splitDistance = plane.interval.DepthAt(tClamped);

    // Normal and plane offset come straight from the frozen builder, so the
    // drawn quad is the same plane the index partitions against -- including the
    // -viewForward sign convention that makes h >= 0 the NEAR side.
    const spatial::SplitPlane split = spatial::BuildViewDepthSplit(plane.interval, tClamped);
    plane.normal = split.normal;

    plane.center = Vector3{
        plane.interval.cameraPos.x + plane.interval.viewForward.x * plane.splitDistance,
        plane.interval.cameraPos.y + plane.interval.viewForward.y * plane.splitDistance,
        plane.interval.cameraPos.z + plane.interval.viewForward.z * plane.splitDistance
    };

    const float half = std::max(detail::SceneHalfExtent(viewDepthSceneBounds_),
                                config_.viewDepthMinHalfExtent);
    plane.sizeX = 2.0f * half;
    plane.sizeY = 2.0f * half;
}

} // namespace nosp::render
