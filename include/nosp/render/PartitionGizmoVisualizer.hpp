#pragma once

#include "nosp/Core.hpp"
#include "raylib.h"
#include <vector>
#include <cstdint>

namespace nosp::render {

/// Visualization configuration for partition gizmos
struct GizmoConfig {
    bool showBoundingBoxes = true;      ///< Toggle bounding box wireframe rendering
    bool showSplitPlanes = true;        ///< Toggle split plane visualization
    bool showFrustum = true;            ///< Toggle camera frustum wireframe
    bool showTrajectory = true;         ///< Toggle orbital trajectory spline
    bool colorByVisibility = true;      ///< Color code by visibility status
    
    Color visibleColor = GREEN;         ///< Color for visible bounding volumes
    Color culledColor = RED;            ///< Color for culled bounding volumes
    Color planeColor = ORANGE;          ///< Color for split planes
    Color frustumColor = BLUE;          ///< Color for camera frustum
    Color trajectoryColor = YELLOW;    ///< Color for orbital trajectory
    
    float planeAlpha = 0.3f;            ///< Alpha transparency for split planes (0.0-1.0)
    float lineThickness = 1.5f;        ///< Thickness multiplier for wireframe lines
};

/// Bounding box with visibility status for rendering
struct VisualBoundingBox {
    BoundingBox box;
    bool isVisible = true;
    Color color;
};

/// Split plane visualization data
struct VisualSplitPlane {
    Vector3 center;
    Vector3 normal;
    float sizeX;
    float sizeY;
    Color color;
};

/// Camera frustum visualization data (6 planes)
struct VisualFrustum {
    Camera3D camera;
    Color color;
    float scale = 1.0f;
};

/// Orbital trajectory point for visualization
struct TrajectoryPoint {
    Vector3 position;
    Color color;
    float radius = 0.1f;
};

/// Main partition gizmo visualizer class
///
/// Role: standalone, self-contained wireframe visualizer (boxes, split planes,
/// trajectories). Compiled explicitly by targets: nosp_partition_gizmo_demo,
/// nosp_viewer_presets_demo, nosp_viewer_presets_tests (plus the core-glob
/// consumers of src/render/*.cpp). It links no spatial sources and makes no
/// out-of-line call into MeshSplitter / ViewAlignedSplitter.
///
/// Distinct from PartitionGizmo (PartitionGizmo.hpp), the full-featured gizmo
/// with hierarchy tiers, oriented boxes and the view-depth plane. The two
/// classes share no code; nosp_partition_gizmo_demo uses only this one.
class PartitionGizmoVisualizer {
public:
    /// Constructor with default configuration
    PartitionGizmoVisualizer();
    
    /// Constructor with custom configuration
    explicit PartitionGizmoVisualizer(const GizmoConfig& config);
    
    /// Set the visualization configuration
    void SetConfig(const GizmoConfig& config);
    
    /// Get the current configuration
    const GizmoConfig& GetConfig() const; 
    
    /// Toggle all gizmo visibility
    void ToggleAll(bool enabled);
    
    /// Toggle specific gizmo type
    void ToggleBoundingBoxes(bool enabled);
    void ToggleSplitPlanes(bool enabled);
    void ToggleFrustum(bool enabled);
    void ToggleTrajectory(bool enabled);
    
    /// Add a bounding box to visualize
    /// @param box The bounding box to render
    /// @param isVisible Whether the box is currently visible
    /// @return Index of the added box for later updates
    std::uint32_t AddBoundingBox(const BoundingBox& box, bool isVisible = true);
    
    /// Update an existing bounding box
    void UpdateBoundingBox(std::uint32_t index, const BoundingBox& box, bool isVisible);
    
    /// Add a split plane to visualize
    /// @param center Center position of the plane
    /// @param normal Normal vector of the plane
    /// @param sizeX Extent of the plane in X direction
    /// @param sizeY Extent of the plane in Y direction
    void AddSplitPlane(const Vector3& center, const Vector3& normal, float sizeX, float sizeY);
    
    /// Set the active split plane (replaces existing)
    void SetSplitPlane(const Vector3& center, const Vector3& normal, float sizeX, float sizeY);
    
    /// Set the camera frustum to visualize
    void SetFrustum(const Camera3D& camera);
    
    /// Add trajectory points for orbital path visualization
    void AddTrajectoryPoint(const Vector3& position);
    
    /// Set complete trajectory (replaces existing)
    void SetTrajectory(const std::vector<Vector3>& points);
    
    /// Clear all visualization data
    void Clear();
    
    /// Clear only bounding boxes
    void ClearBoundingBoxes();
    
    /// Clear only split planes
    void ClearSplitPlanes();
    
    /// Clear only trajectory
    void ClearTrajectory();
    
    /// Render all active gizmos
    /// @param camera Current camera for view-dependent rendering
    void Render(const Camera3D& camera);
    
    /// Render bounding boxes only
    void RenderBoundingBoxes();
    
    /// Render split planes only
    void RenderSplitPlanes();
    
    /// Render camera frustum only
    void RenderFrustum();
    
    /// Render trajectory only
    void RenderTrajectory();
    
    /// Get the number of bounding boxes being visualized
    std::size_t GetBoundingBoxCount() const;
    
    /// Get the number of split planes being visualized
    std::size_t GetSplitPlaneCount() const;
    
    /// Get the number of trajectory points being visualized
    std::size_t GetTrajectoryPointCount() const;

private:
    GizmoConfig config_;
    std::vector<VisualBoundingBox> boundingBoxes_;
    std::vector<VisualSplitPlane> splitPlanes_;
    VisualFrustum frustum_;
    std::vector<TrajectoryPoint> trajectoryPoints_;
    
    /// Internal helper to draw a bounding box with color
    void DrawBoundingBox(const BoundingBox& box, Color color, float thickness = 1.0f);
    
    /// Internal helper to draw a split plane quad
    void DrawSplitPlane(const VisualSplitPlane& plane);
    
    /// Internal helper to draw camera frustum wireframe
    void DrawFrustumWireframe(const Camera3D& camera, Color color, float scale);
    
    /// Internal helper to draw trajectory spline
    void DrawTrajectorySpline();
};

} // namespace nosp::render