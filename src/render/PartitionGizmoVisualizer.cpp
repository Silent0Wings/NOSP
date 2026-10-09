#include "nosp/render/PartitionGizmoVisualizer.hpp"

#include <algorithm>
#include <cmath>

namespace nosp::render {

// --- Constructors --------------------------------------------------------------

PartitionGizmoVisualizer::PartitionGizmoVisualizer() = default;

PartitionGizmoVisualizer::PartitionGizmoVisualizer(const GizmoConfig& config)
    : config_(config) {}

// --- Configuration ------------------------------------------------------------

void PartitionGizmoVisualizer::SetConfig(const GizmoConfig& config) {
    config_ = config;
}

const GizmoConfig& PartitionGizmoVisualizer::GetConfig() const {
    return config_;
}

void PartitionGizmoVisualizer::ToggleAll(bool enabled) {
    config_.showBoundingBoxes = enabled;
    config_.showSplitPlanes = enabled;
    config_.showFrustum = enabled;
    config_.showTrajectory = enabled;
}

void PartitionGizmoVisualizer::ToggleBoundingBoxes(bool enabled) {
    config_.showBoundingBoxes = enabled;
}

void PartitionGizmoVisualizer::ToggleSplitPlanes(bool enabled) {
    config_.showSplitPlanes = enabled;
}

void PartitionGizmoVisualizer::ToggleFrustum(bool enabled) {
    config_.showFrustum = enabled;
}

void PartitionGizmoVisualizer::ToggleTrajectory(bool enabled) {
    config_.showTrajectory = enabled;
}

// --- Bounding Box Management ---------------------------------------------------

std::uint32_t PartitionGizmoVisualizer::AddBoundingBox(const BoundingBox& box, bool isVisible) {
    VisualBoundingBox vbox;
    vbox.box = box;
    vbox.isVisible = isVisible;
    vbox.color = isVisible ? config_.visibleColor : config_.culledColor;
    
    boundingBoxes_.push_back(vbox);
    return static_cast<std::uint32_t>(boundingBoxes_.size() - 1);
}

void PartitionGizmoVisualizer::UpdateBoundingBox(std::uint32_t index, const BoundingBox& box, bool isVisible) {
    if (index < static_cast<std::uint32_t>(boundingBoxes_.size())) {
        boundingBoxes_[index].box = box;
        boundingBoxes_[index].isVisible = isVisible;
        boundingBoxes_[index].color = isVisible ? config_.visibleColor : config_.culledColor;
    }
}

// --- Split Plane Management ----------------------------------------------------

void PartitionGizmoVisualizer::AddSplitPlane(const Vector3& center, const Vector3& normal, 
                                             float sizeX, float sizeY) {
    VisualSplitPlane plane;
    plane.center = center;
    plane.normal = normal;
    plane.sizeX = sizeX;
    plane.sizeY = sizeY;
    plane.color = config_.planeColor;
    
    splitPlanes_.push_back(plane);
}

void PartitionGizmoVisualizer::SetSplitPlane(const Vector3& center, const Vector3& normal, 
                                             float sizeX, float sizeY) {
    splitPlanes_.clear();
    AddSplitPlane(center, normal, sizeX, sizeY);
}

// --- Frustum Management --------------------------------------------------------

void PartitionGizmoVisualizer::SetFrustum(const Camera3D& camera) {
    frustum_.camera = camera;
    frustum_.color = config_.frustumColor;
}

// --- Trajectory Management -----------------------------------------------------

void PartitionGizmoVisualizer::AddTrajectoryPoint(const Vector3& position) {
    TrajectoryPoint point;
    point.position = position;
    point.color = config_.trajectoryColor;
    
    trajectoryPoints_.push_back(point);
}

void PartitionGizmoVisualizer::SetTrajectory(const std::vector<Vector3>& points) {
    trajectoryPoints_.clear();
    for (const auto& pos : points) {
        AddTrajectoryPoint(pos);
    }
}

// --- Clear Methods -------------------------------------------------------------

void PartitionGizmoVisualizer::Clear() {
    boundingBoxes_.clear();
    splitPlanes_.clear();
    trajectoryPoints_.clear();
}

void PartitionGizmoVisualizer::ClearBoundingBoxes() {
    boundingBoxes_.clear();
}

void PartitionGizmoVisualizer::ClearSplitPlanes() {
    splitPlanes_.clear();
}

void PartitionGizmoVisualizer::ClearTrajectory() {
    trajectoryPoints_.clear();
}

// --- Getters ------------------------------------------------------------------

std::size_t PartitionGizmoVisualizer::GetBoundingBoxCount() const {
    return boundingBoxes_.size();
}

std::size_t PartitionGizmoVisualizer::GetSplitPlaneCount() const {
    return splitPlanes_.size();
}

std::size_t PartitionGizmoVisualizer::GetTrajectoryPointCount() const {
    return trajectoryPoints_.size();
}

// --- Internal Drawing Helpers --------------------------------------------------

void PartitionGizmoVisualizer::DrawBoundingBox(const BoundingBox& box, Color color, [[maybe_unused]] float thickness) {
    // Extract the 8 corners of the bounding box
    const Vector3 corners[8] = {
        { box.min.x, box.min.y, box.min.z }, // 0: min min min
        { box.max.x, box.min.y, box.min.z }, // 1: max min min
        { box.max.x, box.max.y, box.min.z }, // 2: max max min
        { box.min.x, box.max.y, box.min.z }, // 3: min max min
        { box.min.x, box.min.y, box.max.z }, // 4: min min max
        { box.max.x, box.min.y, box.max.z }, // 5: max min max
        { box.max.x, box.max.y, box.max.z }, // 6: max max max
        { box.min.x, box.max.y, box.max.z }  // 7: min max max
    };
    
    // Draw the 12 edges of the bounding box
    const int edges[12][2] = {
        {0, 1}, {1, 2}, {2, 3}, {3, 0}, // Bottom face
        {4, 5}, {5, 6}, {6, 7}, {7, 4}, // Top face
        {0, 4}, {1, 5}, {2, 6}, {3, 7}  // Vertical edges
    };
    
    for (const auto& edge : edges) {
        DrawLine3D(corners[edge[0]], corners[edge[1]], color);
    }
}

void PartitionGizmoVisualizer::DrawSplitPlane(const VisualSplitPlane& plane) {
    // Create a quad representing the split plane
    // The quad is oriented based on the plane normal
    Vector3 up = {0.0f, 1.0f, 0.0f};
    Vector3 right = {1.0f, 0.0f, 0.0f};
    
    // Adjust up and right vectors based on plane normal
    if (std::abs(plane.normal.x) > 0.5f || std::abs(plane.normal.z) > 0.5f) {
        // Plane is mostly vertical (X or Z axis) - use world up
        up = {0.0f, 1.0f, 0.0f};
        right = Vector3Normalize(Vector3CrossProduct(plane.normal, up));
        up = Vector3CrossProduct(plane.normal, right);
    } else {
        // Plane is mostly horizontal (Y axis) - use world forward
        right = {1.0f, 0.0f, 0.0f};
        up = Vector3CrossProduct(plane.normal, right);
        right = Vector3CrossProduct(up, plane.normal);
    }
    
    // Scale vectors by plane dimensions
    right = Vector3Scale(right, plane.sizeX * 0.5f);
    up = Vector3Scale(up, plane.sizeY * 0.5f);
    
    // Calculate the four corners of the plane quad
    const Vector3 corner0 = Vector3Add(plane.center, Vector3Add(right, up));
    const Vector3 corner1 = Vector3Subtract(plane.center, Vector3Subtract(right, up));
    const Vector3 corner2 = Vector3Subtract(plane.center, Vector3Add(right, up));
    const Vector3 corner3 = Vector3Add(plane.center, Vector3Subtract(right, up));
    
    // Draw the quad with transparency
    Color alphaColor = plane.color;
    alphaColor.a = static_cast<std::uint8_t>(255.0f * config_.planeAlpha);
    
    DrawTriangle3D(corner0, corner1, corner2, alphaColor);
    DrawTriangle3D(corner0, corner2, corner3, alphaColor);
    
    // Also draw the wireframe
    DrawLine3D(corner0, corner1, plane.color);
    DrawLine3D(corner1, corner2, plane.color);
    DrawLine3D(corner2, corner3, plane.color);
    DrawLine3D(corner3, corner0, plane.color);
}

void PartitionGizmoVisualizer::DrawFrustumWireframe(const Camera3D& camera, Color color, [[maybe_unused]] float scale) {
    // Extract frustum parameters
    const float fovy = camera.fovy;
    const float screenH = static_cast<float>(GetScreenHeight());
    const float aspect = (screenH > 0.0f) ? (static_cast<float>(GetScreenWidth()) / screenH) : 1.0f;
    const float nearPlane = 0.01f; // Default near plane
    const float farPlane = 1000.0f; // Default far plane
    
    // Calculate frustum dimensions at near and far planes
    const float nearHeight = 2.0f * nearPlane * std::tan(fovy * 0.5f * DEG2RAD);
    const float nearWidth = nearHeight * aspect;
    const float farHeight = 2.0f * farPlane * std::tan(fovy * 0.5f * DEG2RAD);
    const float farWidth = farHeight * aspect;
    
    // Calculate frustum corners
    const Vector3 cameraForward = Vector3Normalize(Vector3Subtract(camera.target, camera.position));
    const Vector3 cameraRight = Vector3Normalize(Vector3CrossProduct(cameraForward, camera.up));
    const Vector3 cameraUp = camera.up;
    
    // Near plane corners
    const Vector3 nearCenter = Vector3Add(camera.position, Vector3Scale(cameraForward, nearPlane));
    const Vector3 nearRight = Vector3Scale(cameraRight, nearWidth * 0.5f);
    const Vector3 nearUp = Vector3Scale(cameraUp, nearHeight * 0.5f);
    
    const Vector3 nearTopLeft = Vector3Add(nearCenter, Vector3Subtract(nearUp, nearRight));
    const Vector3 nearTopRight = Vector3Add(nearCenter, Vector3Add(nearUp, nearRight));
    const Vector3 nearBottomLeft = Vector3Subtract(nearCenter, Vector3Add(nearUp, nearRight));
    const Vector3 nearBottomRight = Vector3Subtract(nearCenter, Vector3Subtract(nearUp, nearRight));
    
    // Far plane corners
    const Vector3 farCenter = Vector3Add(camera.position, Vector3Scale(cameraForward, farPlane));
    const Vector3 farRight = Vector3Scale(cameraRight, farWidth * 0.5f);
    const Vector3 farUp = Vector3Scale(cameraUp, farHeight * 0.5f);
    
    const Vector3 farTopLeft = Vector3Add(farCenter, Vector3Subtract(farUp, farRight));
    const Vector3 farTopRight = Vector3Add(farCenter, Vector3Add(farUp, farRight));
    const Vector3 farBottomLeft = Vector3Subtract(farCenter, Vector3Add(farUp, farRight));
    const Vector3 farBottomRight = Vector3Subtract(farCenter, Vector3Subtract(farUp, farRight));
    
    // Draw near plane
    DrawLine3D(nearTopLeft, nearTopRight, color);
    DrawLine3D(nearTopRight, nearBottomRight, color);
    DrawLine3D(nearBottomRight, nearBottomLeft, color);
    DrawLine3D(nearBottomLeft, nearTopLeft, color);
    
    // Draw far plane
    DrawLine3D(farTopLeft, farTopRight, color);
    DrawLine3D(farTopRight, farBottomRight, color);
    DrawLine3D(farBottomRight, farBottomLeft, color);
    DrawLine3D(farBottomLeft, farTopLeft, color);
    
    // Draw connecting lines
    DrawLine3D(nearTopLeft, farTopLeft, color);
    DrawLine3D(nearTopRight, farTopRight, color);
    DrawLine3D(nearBottomLeft, farBottomLeft, color);
    DrawLine3D(nearBottomRight, farBottomRight, color);
}

void PartitionGizmoVisualizer::DrawTrajectorySpline() {
    if (trajectoryPoints_.size() < 2) {
        // Just draw points if we don't have enough for a spline
        for (const auto& point : trajectoryPoints_) {
            DrawSphere(point.position, point.radius, point.color);
        }
        return;
    }
    
    // Draw the trajectory as a connected line
    for (std::size_t i = 0; i < trajectoryPoints_.size() - 1; ++i) {
        DrawLine3D(trajectoryPoints_[i].position, 
                  trajectoryPoints_[i + 1].position, 
                  config_.trajectoryColor);
    }
    
    // Draw points at each position
    for (const auto& point : trajectoryPoints_) {
        DrawSphere(point.position, point.radius, point.color);
    }
}

// --- Main Render Methods -------------------------------------------------------

void PartitionGizmoVisualizer::Render([[maybe_unused]] const Camera3D& camera) {
    if (config_.showBoundingBoxes) {
        RenderBoundingBoxes();
    }
    
    if (config_.showSplitPlanes) {
        RenderSplitPlanes();
    }
    
    if (config_.showFrustum) {
        RenderFrustum();
    }
    
    if (config_.showTrajectory) {
        RenderTrajectory();
    }
}

void PartitionGizmoVisualizer::RenderBoundingBoxes() {
    for (const auto& vbox : boundingBoxes_) {
        DrawBoundingBox(vbox.box, vbox.color, config_.lineThickness);
    }
}

void PartitionGizmoVisualizer::RenderSplitPlanes() {
    for (const auto& plane : splitPlanes_) {
        DrawSplitPlane(plane);
    }
}

void PartitionGizmoVisualizer::RenderFrustum() {
    if (frustum_.camera.position.x != 0.0f || 
        frustum_.camera.position.y != 0.0f || 
        frustum_.camera.position.z != 0.0f) {
        DrawFrustumWireframe(frustum_.camera, frustum_.color, frustum_.scale);
    }
}

void PartitionGizmoVisualizer::RenderTrajectory() {
    DrawTrajectorySpline();
}

} // namespace nosp::render