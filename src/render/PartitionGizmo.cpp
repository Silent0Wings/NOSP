#include "nosp/render/PartitionGizmo.hpp"

#include <algorithm>
#include <cmath>
#include <cstdio>

namespace nosp::render {

namespace {

// Contrast palette for spatial tree hierarchy depth tiers
constexpr Color kDefaultTierColors[16] = {
    { 220, 240, 255, 255 }, // Tier 0 (Root): Light Cyan / White
    {  90, 255, 140, 255 }, // Tier 1: Lime Green
    { 255, 230,  80, 255 }, // Tier 2: Bright Yellow
    { 255, 140,  40, 255 }, // Tier 3: Bright Orange
    { 255,  80,  80, 255 }, // Tier 4: Coral Red
    { 255, 105, 180, 255 }, // Tier 5: Hot Pink
    { 180, 110, 255, 255 }, // Tier 6: Purple Violet
    {  80, 190, 255, 255 }, // Tier 7: Sky Blue
    { 100, 255, 210, 255 }, // Tier 8: Aquamarine
    { 255, 195,  45, 255 }, // Tier 9: Amber Gold
    { 255,  60, 140, 255 }, // Tier 10: Deep Rose
    { 160, 140, 255, 255 }, // Tier 11: Deep Lavender
    {  40, 240, 240, 255 }, // Tier 12: Electric Cyan
    { 180, 255,  60, 255 }, // Tier 13: Chartreuse
    { 255, 130, 110, 255 }, // Tier 14: Salmon
    { 190, 210, 240, 255 }  // Tier 15: Soft Slate
};

constexpr Color kWarmToCool[8] = {
    { 255,  50,  50, 255 }, // Red
    { 255, 120,  30, 255 }, // Dark Orange
    { 255, 200,  30, 255 }, // Gold
    { 180, 240,  50, 255 }, // Lime
    {  50, 230, 150, 255 }, // Sea Green
    {  40, 200, 255, 255 }, // Cyan
    {  60, 120, 255, 255 }, // Blue
    { 160,  60, 255, 255 }  // Violet
};

constexpr Color kCoolToWarm[8] = {
    { 160,  60, 255, 255 }, // Violet
    {  60, 120, 255, 255 }, // Blue
    {  40, 200, 255, 255 }, // Cyan
    {  50, 230, 150, 255 }, // Sea Green
    { 180, 240,  50, 255 }, // Lime
    { 255, 200,  30, 255 }, // Gold
    { 255, 120,  30, 255 }, // Dark Orange
    { 255,  50,  50, 255 }  // Red
};

constexpr Color kCyberNeon[6] = {
    { 255,   0, 128, 255 }, // Neon Pink
    {   0, 255, 255, 255 }, // Neon Cyan
    {  50, 255,  50, 255 }, // Neon Green
    { 255, 255,   0, 255 }, // Neon Yellow
    { 255, 128,   0, 255 }, // Neon Orange
    { 180,   0, 255, 255 }  // Neon Purple
};

constexpr Color kMonochromeFade[8] = {
    { 255, 255, 255, 255 },
    { 225, 225, 230, 255 },
    { 195, 195, 205, 255 },
    { 165, 165, 175, 255 },
    { 135, 135, 145, 255 },
    { 110, 110, 120, 255 },
    {  85,  85,  95, 255 },
    {  65,  65,  75, 255 }
};

} // namespace

// --- Constructors ------------------------------------------------------------

PartitionGizmo::PartitionGizmo() {
    InitializeDefaultPalette(TierPalettePreset::DEFAULT_CONTRAST);
}

PartitionGizmo::PartitionGizmo(const PartitionGizmoConfig& config)
    : config_(config) {
    InitializeDefaultPalette(TierPalettePreset::DEFAULT_CONTRAST);
}

// --- Configuration & Toggles -------------------------------------------------

void PartitionGizmo::SetConfig(const PartitionGizmoConfig& config) {
    config_ = config;
}

const PartitionGizmoConfig& PartitionGizmo::GetConfig() const noexcept {
    return config_;
}

PartitionGizmoConfig& PartitionGizmo::Config() noexcept {
    return config_;
}

void PartitionGizmo::ToggleAll(bool enabled) {
    config_.showBoundingBoxes = enabled;
    config_.showHierarchyTiers = enabled;
    config_.showOrientedAxes = enabled;
    config_.showOrientedBoxes = enabled;
    config_.showSplitPlanes = enabled;
    config_.showFrustum = enabled;
    config_.showTrajectory = enabled;
    config_.showViewDepthPlane = enabled;
}

void PartitionGizmo::ToggleBoundingBoxes(bool enabled) {
    config_.showBoundingBoxes = enabled;
}

void PartitionGizmo::ToggleHierarchyTiers(bool enabled) {
    config_.showHierarchyTiers = enabled;
}

void PartitionGizmo::ToggleOrientedAxes(bool enabled) {
    config_.showOrientedAxes = enabled;
}

void PartitionGizmo::ToggleOrientedBoxes(bool enabled) {
    config_.showOrientedBoxes = enabled;
}

void PartitionGizmo::ToggleSplitPlanes(bool enabled) {
    config_.showSplitPlanes = enabled;
}

void PartitionGizmo::ToggleFrustum(bool enabled) {
    config_.showFrustum = enabled;
}

void PartitionGizmo::ToggleTrajectory(bool enabled) {
    config_.showTrajectory = enabled;
}

void PartitionGizmo::ToggleViewDepthPlane(bool enabled) {
    config_.showViewDepthPlane = enabled;
}

void PartitionGizmo::SetDepthRange(std::uint32_t minDepth, std::uint32_t maxDepth) {
    config_.minDepth = minDepth;
    config_.maxDepth = maxDepth;
}

void PartitionGizmo::SetHierarchyFilter(HierarchyFilterMode mode) {
    config_.hierarchyFilter = mode;
}

// --- Depth Tier Palette Management -------------------------------------------

void PartitionGizmo::InitializeDefaultPalette(TierPalettePreset preset) {
    tierPalette_.clear();
    switch (preset) {
        case TierPalettePreset::DEFAULT_CONTRAST:
            tierPalette_.assign(std::begin(kDefaultTierColors), std::end(kDefaultTierColors));
            break;
        case TierPalettePreset::WARM_TO_COOL:
            tierPalette_.assign(std::begin(kWarmToCool), std::end(kWarmToCool));
            break;
        case TierPalettePreset::COOL_TO_WARM:
            tierPalette_.assign(std::begin(kCoolToWarm), std::end(kCoolToWarm));
            break;
        case TierPalettePreset::CYBER_NEON:
            tierPalette_.assign(std::begin(kCyberNeon), std::end(kCyberNeon));
            break;
        case TierPalettePreset::MONOCHROME_FADE:
            tierPalette_.assign(std::begin(kMonochromeFade), std::end(kMonochromeFade));
            break;
    }
}

void PartitionGizmo::SetTierPalettePreset(TierPalettePreset preset) {
    InitializeDefaultPalette(preset);
}

void PartitionGizmo::SetTierColor(std::uint32_t depth, Color color) {
    if (depth >= tierPalette_.size()) {
        tierPalette_.resize(depth + 1, kDefaultTierColors[depth % 16]);
    }
    tierPalette_[depth] = color;
}

Color PartitionGizmo::GetTierColor(std::uint32_t depth) const {
    if (tierPalette_.empty()) {
        return kDefaultTierColors[depth % 16];
    }
    return tierPalette_[depth % tierPalette_.size()];
}

void PartitionGizmo::SetTierVisible(std::uint32_t depth, bool visible) {
    if (depth >= tierVisibilityMask_.size()) {
        tierVisibilityMask_.resize(depth + 1, true);
    }
    tierVisibilityMask_[depth] = visible;
}

bool PartitionGizmo::IsTierVisible(std::uint32_t depth) const {
    if (depth < config_.minDepth || depth > config_.maxDepth) {
        return false;
    }
    if (depth < tierVisibilityMask_.size()) {
        return tierVisibilityMask_[depth];
    }
    return true;
}

void PartitionGizmo::ResetTierVisibility() {
    tierVisibilityMask_.clear();
}

// --- Spatial Partition Bounding Boxes (AABBs) --------------------------------

std::size_t PartitionGizmo::AddBoundingBox(const BoundingBox& box, bool isVisible, Color customColor) {
    PartitionBox pbox{};
    pbox.box = box;
    pbox.isVisible = isVisible;
    pbox.customColor = customColor;
    boundingBoxes_.push_back(pbox);
    return boundingBoxes_.size() - 1;
}

void PartitionGizmo::SetBoundingBoxes(std::span<const BoundingBox> boxes, std::span<const std::uint8_t> visibility) {
    boundingBoxes_.clear();
    boundingBoxes_.reserve(boxes.size());
    for (std::size_t i = 0; i < boxes.size(); ++i) {
        PartitionBox pbox{};
        pbox.box = boxes[i];
        pbox.isVisible = (i < visibility.size()) ? (visibility[i] != 0) : true;
        boundingBoxes_.push_back(pbox);
    }
}

void PartitionGizmo::SetBoundingBoxes(std::span<const BoundingBox> boxes, const std::vector<bool>& visibility) {
    boundingBoxes_.clear();
    boundingBoxes_.reserve(boxes.size());
    for (std::size_t i = 0; i < boxes.size(); ++i) {
        PartitionBox pbox{};
        pbox.box = boxes[i];
        pbox.isVisible = (i < visibility.size()) ? static_cast<bool>(visibility[i]) : true;
        boundingBoxes_.push_back(pbox);
    }
}

void PartitionGizmo::UpdateBoundingBox(std::size_t index, const BoundingBox& box, bool isVisible) {
    if (index < boundingBoxes_.size()) {
        boundingBoxes_[index].box = box;
        boundingBoxes_[index].isVisible = isVisible;
    }
}

void PartitionGizmo::UpdateBoundingBoxVisibility(std::size_t index, bool isVisible) {
    if (index < boundingBoxes_.size()) {
        boundingBoxes_[index].isVisible = isVisible;
    }
}

void PartitionGizmo::ClearBoundingBoxes() {
    boundingBoxes_.clear();
}

std::size_t PartitionGizmo::GetBoundingBoxCount() const noexcept {
    return boundingBoxes_.size();
}

const std::vector<PartitionBox>& PartitionGizmo::GetBoundingBoxes() const noexcept {
    return boundingBoxes_;
}

// --- Depth-Colored Hierarchy Box Tiers ---------------------------------------

std::size_t PartitionGizmo::AddHierarchyBox(const BoundingBox& box, std::uint32_t depth,
                                            bool isLeaf, int splitAxis,
                                            bool isVisible, Color customColor) {
    HierarchyTierBox hbox{};
    hbox.box = box;
    hbox.depth = depth;
    hbox.isLeaf = isLeaf;
    hbox.splitAxis = splitAxis;
    hbox.isVisible = isVisible;
    hbox.customColor = customColor;
    hierarchyBoxes_.push_back(hbox);
    return hierarchyBoxes_.size() - 1;
}

void PartitionGizmo::SetHierarchyBoxes(std::span<const HierarchyTierBox> boxes) {
    hierarchyBoxes_.assign(boxes.begin(), boxes.end());
}

void PartitionGizmo::UpdateHierarchyBox(std::size_t index, const BoundingBox& box,
                                        std::uint32_t depth, bool isLeaf,
                                        int splitAxis, bool isVisible) {
    if (index < hierarchyBoxes_.size()) {
        auto& hbox = hierarchyBoxes_[index];
        hbox.box = box;
        hbox.depth = depth;
        hbox.isLeaf = isLeaf;
        hbox.splitAxis = splitAxis;
        hbox.isVisible = isVisible;
    }
}

void PartitionGizmo::ClearHierarchy() {
    hierarchyBoxes_.clear();
}

std::size_t PartitionGizmo::GetHierarchyBoxCount() const noexcept {
    return hierarchyBoxes_.size();
}

std::size_t PartitionGizmo::GetHierarchyBoxCountAtDepth(std::uint32_t depth) const {
    std::size_t count = 0;
    for (const auto& hbox : hierarchyBoxes_) {
        if (hbox.depth == depth) {
            ++count;
        }
    }
    return count;
}

std::uint32_t PartitionGizmo::GetMaxDepth() const noexcept {
    std::uint32_t m = 0;
    for (const auto& hbox : hierarchyBoxes_) {
        m = std::max(m, hbox.depth);
    }
    return m;
}

const std::vector<HierarchyTierBox>& PartitionGizmo::GetHierarchyBoxes() const noexcept {
    return hierarchyBoxes_;
}

// --- Oriented Coordinate Axes & OBBs -----------------------------------------

std::size_t PartitionGizmo::AddOrientedAxes(const Vector3& origin, const Vector3& axisX,
                                            const Vector3& axisY, const Vector3& axisZ,
                                            float length, const std::string& label) {
    OrientedAxesGizmo axes{};
    axes.origin = origin;
    axes.axisX = axisX;
    axes.axisY = axisY;
    axes.axisZ = axisZ;
    axes.length = length;
    axes.label = label;
    axes.drawOriginSphere = config_.showOriginSpheres;
    axesList_.push_back(axes);
    return axesList_.size() - 1;
}

void PartitionGizmo::SetMainOrientedAxes(const Vector3& origin, const Vector3& axisX,
                                         const Vector3& axisY, const Vector3& axisZ,
                                         float length, const std::string& label) {
    axesList_.clear();
    AddOrientedAxes(origin, axisX, axisY, axisZ, length, label);
}

std::size_t PartitionGizmo::AddOrientedBox(const BoundingBox& localBox, const Vector3& origin,
                                           const Vector3& axisX, const Vector3& axisY,
                                           const Vector3& axisZ, Color color) {
    OrientedBoxGizmo obox{};
    obox.localBox = localBox;
    obox.origin = origin;
    obox.axisX = axisX;
    obox.axisY = axisY;
    obox.axisZ = axisZ;
    obox.color = color;
    orientedBoxes_.push_back(obox);
    return orientedBoxes_.size() - 1;
}

void PartitionGizmo::ClearAxes() {
    axesList_.clear();
}

void PartitionGizmo::ClearOrientedBoxes() {
    orientedBoxes_.clear();
}

std::size_t PartitionGizmo::GetAxesCount() const noexcept {
    return axesList_.size();
}

std::size_t PartitionGizmo::GetOrientedBoxCount() const noexcept {
    return orientedBoxes_.size();
}

const std::vector<OrientedAxesGizmo>& PartitionGizmo::GetAxes() const noexcept {
    return axesList_;
}

const std::vector<OrientedBoxGizmo>& PartitionGizmo::GetOrientedBoxes() const noexcept {
    return orientedBoxes_;
}

// --- Split Plane Highlights --------------------------------------------------

void PartitionGizmo::SetActiveSplit(const BoundingBox& parentBounds, const SpatialSplit& split, bool highlight) {
    Vector3 center{ 0.0f, 0.0f, 0.0f };
    Vector3 normal = split.GetNormal();
    float sizeX = 4.0f;
    float sizeY = 4.0f;

    const float clampedOffset = std::clamp(split.offset, 0.0f, 1.0f);

    switch (split.axis) {
        case 0: { // X axis split (YZ plane)
            center.x = parentBounds.min.x + (parentBounds.max.x - parentBounds.min.x) * clampedOffset;
            center.y = (parentBounds.min.y + parentBounds.max.y) * 0.5f;
            center.z = (parentBounds.min.z + parentBounds.max.z) * 0.5f;
            sizeX = std::max(parentBounds.max.z - parentBounds.min.z, 0.01f);
            sizeY = std::max(parentBounds.max.y - parentBounds.min.y, 0.01f);
            break;
        }
        case 1: { // Y axis split (XZ plane)
            center.x = (parentBounds.min.x + parentBounds.max.x) * 0.5f;
            center.y = parentBounds.min.y + (parentBounds.max.y - parentBounds.min.y) * clampedOffset;
            center.z = (parentBounds.min.z + parentBounds.max.z) * 0.5f;
            sizeX = std::max(parentBounds.max.x - parentBounds.min.x, 0.01f);
            sizeY = std::max(parentBounds.max.z - parentBounds.min.z, 0.01f);
            break;
        }
        case 2:
        default: { // Z axis split (XY plane)
            center.x = (parentBounds.min.x + parentBounds.max.x) * 0.5f;
            center.y = (parentBounds.min.y + parentBounds.max.y) * 0.5f;
            center.z = parentBounds.min.z + (parentBounds.max.z - parentBounds.min.z) * clampedOffset;
            sizeX = std::max(parentBounds.max.x - parentBounds.min.x, 0.01f);
            sizeY = std::max(parentBounds.max.y - parentBounds.min.y, 0.01f);
            break;
        }
    }

    SetActiveSplitPlane(center, normal, sizeX, sizeY, highlight);
}

void PartitionGizmo::SetActiveSplitPlane(const Vector3& center, const Vector3& normal,
                                         float sizeX, float sizeY, bool highlight) {
    // Replace active plane or update first active
    for (auto& plane : splitPlanes_) {
        if (plane.isActive) {
            plane.center = center;
            plane.normal = normal;
            plane.sizeX = sizeX;
            plane.sizeY = sizeY;
            plane.fillColor = config_.activePlaneColor;
            plane.outlineColor = config_.activeOutlineColor;
            plane.alpha = config_.activePlaneAlpha;
            plane.showNormal = config_.showPlaneNormals;
            return;
        }
    }

    // No existing active plane: append one
    SplitPlaneGizmo plane{};
    plane.center = center;
    plane.normal = normal;
    plane.sizeX = sizeX;
    plane.sizeY = sizeY;
    plane.fillColor = config_.activePlaneColor;
    plane.outlineColor = config_.activeOutlineColor;
    plane.isActive = highlight;
    plane.alpha = config_.activePlaneAlpha;
    plane.showNormal = config_.showPlaneNormals;
    splitPlanes_.push_back(plane);
}

std::size_t PartitionGizmo::AddSplitPlane(const Vector3& center, const Vector3& normal,
                                          float sizeX, float sizeY, bool isActive,
                                          Color fill, Color outline) {
    SplitPlaneGizmo plane{};
    plane.center = center;
    plane.normal = normal;
    plane.sizeX = sizeX;
    plane.sizeY = sizeY;
    plane.fillColor = fill;
    plane.outlineColor = outline;
    plane.isActive = isActive;
    plane.alpha = isActive ? config_.activePlaneAlpha : config_.planeAlpha;
    plane.showNormal = config_.showPlaneNormals;
    splitPlanes_.push_back(plane);
    return splitPlanes_.size() - 1;
}

void PartitionGizmo::ClearSplitPlanes() {
    splitPlanes_.clear();
}

std::size_t PartitionGizmo::GetSplitPlaneCount() const noexcept {
    return splitPlanes_.size();
}

const std::vector<SplitPlaneGizmo>& PartitionGizmo::GetSplitPlanes() const noexcept {
    return splitPlanes_;
}

// --- Frustum & Trajectory ----------------------------------------------------

void PartitionGizmo::SetFrustum(const Camera3D& camera) {
    frustumCamera_ = camera;
    hasFrustumCamera_ = true;
    if (IsWindowReady()) {
        const float h = static_cast<float>(GetScreenHeight());
        frustumAspect_ = (h > 0.0f) ? (static_cast<float>(GetScreenWidth()) / h) : (16.0f / 9.0f);
    }
}

void PartitionGizmo::SetFrustumPlanes(const Camera3D& camera, float aspect, float nearD, float farD) {
    frustumCamera_ = camera;
    hasFrustumCamera_ = true;
    frustumAspect_ = (aspect > 0.0f) ? aspect : (16.0f / 9.0f);
    frustumNear_ = nearD;
    frustumFar_ = farD;
}

void PartitionGizmo::AddTrajectoryPoint(const Vector3& position, Color color) {
    TrajectoryWaypoint pt{};
    pt.position = position;
    pt.color = color;
    pt.radius = config_.trajectoryPointSize;
    trajectoryPoints_.push_back(pt);
}

void PartitionGizmo::SetTrajectory(const std::vector<Vector3>& points, Color color) {
    trajectoryPoints_.clear();
    trajectoryPoints_.reserve(points.size());
    for (const auto& pos : points) {
        TrajectoryWaypoint pt{};
        pt.position = pos;
        pt.color = color;
        pt.radius = config_.trajectoryPointSize;
        trajectoryPoints_.push_back(pt);
    }
}

void PartitionGizmo::ClearTrajectory() {
    trajectoryPoints_.clear();
}

std::size_t PartitionGizmo::GetTrajectoryPointCount() const noexcept {
    return trajectoryPoints_.size();
}

// --- Clear All ---------------------------------------------------------------

void PartitionGizmo::Clear() {
    boundingBoxes_.clear();
    hierarchyBoxes_.clear();
    axesList_.clear();
    orientedBoxes_.clear();
    splitPlanes_.clear();
    trajectoryPoints_.clear();
    hasFrustumCamera_ = false;
    // The depth plane is scene-dependent state too: leaving a plane from the
    // previous scene behind would misreport its readout after a reload.
    viewDepthPlane_ = ViewDepthPlaneGizmo{};
    viewDepthSceneBounds_ = BoundingBox{};
}

// --- 3D Rendering ------------------------------------------------------------

void PartitionGizmo::Render(const Camera3D& camera) {
    // Guard against headless execution with no active Raylib window/context
    if (!IsWindowReady()) return;

    if (config_.showBoundingBoxes) {
        RenderBoundingBoxes(camera);
    }

    if (config_.showHierarchyTiers) {
        RenderHierarchyTiers(camera);
    }

    if (config_.showOrientedBoxes) {
        RenderOrientedBoxes();
    }

    if (config_.showOrientedAxes) {
        RenderOrientedAxes();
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

    if (config_.showViewDepthPlane) {
        RenderViewDepthPlane();
    }
}

void PartitionGizmo::RenderBoundingBoxes(const Camera3D& camera) {
    if (!IsWindowReady()) return;

    for (const auto& pbox : boundingBoxes_) {
        Color c;
        if (pbox.customColor.a > 0) {
            c = pbox.customColor;
        } else if (config_.colorByVisibility) {
            c = pbox.isVisible ? config_.visibleColor : config_.culledColor;
        } else {
            c = config_.visibleColor;
        }
        DrawWireBoundingBox(pbox.box, c, config_.lineThickness, &camera);
    }
}

void PartitionGizmo::RenderHierarchyTiers(const Camera3D& camera) {
    if (!IsWindowReady()) return;

    for (const auto& hbox : hierarchyBoxes_) {
        if (!IsTierVisible(hbox.depth)) {
            continue;
        }

        if (config_.hierarchyFilter == HierarchyFilterMode::INTERNAL_ONLY && hbox.isLeaf) {
            continue;
        }
        if (config_.hierarchyFilter == HierarchyFilterMode::LEAVES_ONLY && !hbox.isLeaf) {
            continue;
        }

        Color c;
        if (hbox.customColor.a > 0) {
            c = hbox.customColor;
        } else if (config_.colorByDepth) {
            c = GetTierColor(hbox.depth);
        } else if (config_.colorByVisibility) {
            c = hbox.isVisible ? config_.visibleColor : config_.culledColor;
        } else {
            c = GetTierColor(hbox.depth);
        }

        DrawWireBoundingBox(hbox.box, c, config_.lineThickness, &camera);

        // Draw internal split direction line hint through node centroid
        if (config_.showSplitAxisHints && !hbox.isLeaf && hbox.splitAxis >= 0 && hbox.splitAxis < 3) {
            const Vector3 center = {
                (hbox.box.min.x + hbox.box.max.x) * 0.5f,
                (hbox.box.min.y + hbox.box.max.y) * 0.5f,
                (hbox.box.min.z + hbox.box.max.z) * 0.5f
            };
            Vector3 dir = { 0.0f, 0.0f, 0.0f };
            float halfExt = 0.0f;
            if (hbox.splitAxis == 0) {
                dir.x = 1.0f;
                halfExt = (hbox.box.max.x - hbox.box.min.x) * 0.5f;
            } else if (hbox.splitAxis == 1) {
                dir.y = 1.0f;
                halfExt = (hbox.box.max.y - hbox.box.min.y) * 0.5f;
            } else {
                dir.z = 1.0f;
                halfExt = (hbox.box.max.z - hbox.box.min.z) * 0.5f;
            }
            const Vector3 pA = Vector3Subtract(center, Vector3Scale(dir, halfExt));
            const Vector3 pB = Vector3Add(center, Vector3Scale(dir, halfExt));
            DrawLine3D(pA, pB, c);
        }
    }
}

void PartitionGizmo::RenderOrientedAxes() {
    if (!IsWindowReady()) return;

    for (const auto& axes : axesList_) {
        DrawAxes(axes.origin, axes.axisX, axes.axisY, axes.axisZ,
                 axes.length, config_.axisSphereRadius, axes.drawOriginSphere);
    }
}

void PartitionGizmo::RenderOrientedBoxes() {
    if (!IsWindowReady()) return;

    for (const auto& obox : orientedBoxes_) {
        DrawOrientedWireBox(obox.localBox, obox.origin,
                            obox.axisX, obox.axisY, obox.axisZ,
                            obox.color);
    }
}

void PartitionGizmo::RenderSplitPlanes() {
    if (!IsWindowReady()) return;

    for (const auto& plane : splitPlanes_) {
        Color fill = plane.fillColor;
        fill.a = static_cast<std::uint8_t>(255.0f * std::clamp(plane.alpha, 0.0f, 1.0f));

        DrawSplitPlaneQuad(plane.center, plane.normal, plane.sizeX, plane.sizeY,
                           fill, plane.outlineColor, plane.isActive,
                           plane.showNormal, config_.normalArrowLength);
    }
}

void PartitionGizmo::RenderFrustum() {
    if (!IsWindowReady() || !hasFrustumCamera_) return;

    DrawCameraFrustum(frustumCamera_, config_.frustumColor,
                      frustumAspect_, frustumNear_, frustumFar_);
}

void PartitionGizmo::RenderTrajectory() {
    if (!IsWindowReady() || trajectoryPoints_.empty()) return;

    // Connect trajectory waypoints with line segments
    if (trajectoryPoints_.size() >= 2) {
        for (std::size_t i = 0; i < trajectoryPoints_.size() - 1; ++i) {
            DrawLine3D(trajectoryPoints_[i].position,
                       trajectoryPoints_[i + 1].position,
                       config_.trajectoryColor);
        }
    }

    // Render waypoint markers
    for (const auto& pt : trajectoryPoints_) {
        DrawSphere(pt.position, pt.radius, pt.color);
    }
}

// --- View-Aligned Depth Plane ------------------------------------------------
//
// The view-depth call sites below (ClampViewDepthT / ComputeViewDepthInterval /
// BuildViewDepthSplit / ViewDepthInterval::DepthAt) live in
// src/spatial/ViewAlignedSplitter.cpp, which in turn needs MeshSplitter.cpp.
// They are defined out of line here -- NOT kept inline in the header -- so the
// dependency on the spatial module is explicit and enforced by the linker and by
// the CMake link-dependency-guard. Every target that compiles this file must
// also compile those two spatial sources (see NOSP_MODULE_LINK_DEPS).

namespace detail {

/// Half-diagonal of a box: a rotation-independent quad size that always covers
/// the scene seen from anywhere on the orbit, and a stable one (it does not
/// flicker as the camera turns, unlike a projected extent).
[[nodiscard]] float SceneHalfExtent(const BoundingBox& bounds) noexcept {
    const float dx = bounds.max.x - bounds.min.x;
    const float dy = bounds.max.y - bounds.min.y;
    const float dz = bounds.max.z - bounds.min.z;
    if (!(dx >= 0.0f) || !(dy >= 0.0f) || !(dz >= 0.0f)) {
        return 0.0f; // inverted or non-finite box: let the caller's floor win
    }
    return 0.5f * std::sqrt(dx * dx + dy * dy + dz * dz);
}

} // namespace detail

float ApplyViewDepthKeyInput(float currentT, int key, float predictedT) noexcept {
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

void PartitionGizmo::SetViewDepthPlane(const Camera3D& camera, const BoundingBox& sceneBounds,
                                       float tDepth, float predictedT) {
    viewDepthSceneBounds_ = sceneBounds;
    viewDepthPlane_.interval = spatial::ComputeViewDepthInterval(camera, sceneBounds);
    viewDepthPlane_.predictedT = spatial::ClampViewDepthT(predictedT);
    PlaceViewDepthPlane(spatial::ClampViewDepthT(tDepth));
}

void PartitionGizmo::SetViewDepthT(float tDepth) {
    PlaceViewDepthPlane(spatial::ClampViewDepthT(tDepth));
}

void PartitionGizmo::SetViewDepthPredictedT(float predictedT) {
    viewDepthPlane_.predictedT = spatial::ClampViewDepthT(predictedT);
}

float PartitionGizmo::HandleViewDepthKey(int key) {
    const float next = ApplyViewDepthKeyInput(viewDepthPlane_.tDepth, key, viewDepthPlane_.predictedT);
    PlaceViewDepthPlane(next);
    return viewDepthPlane_.tDepth;
}

void PartitionGizmo::PlaceViewDepthPlane(float tClamped) noexcept {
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

std::size_t FormatViewDepthReadout(char* out, std::size_t outCapacity,
                                   float splitDistance, float tDepth) noexcept {
    if (out == nullptr || outCapacity == 0) {
        return 0;
    }

    // A non-finite value would print as "nan"/"inf" and make the whole readout
    // unreadable exactly when it matters (a broken prediction). Echo 0.00
    // instead; the state boundary is where clamping actually happens.
    const float d = std::isfinite(splitDistance) ? splitDistance : 0.0f;
    const float t = std::isfinite(tDepth) ? tDepth : 0.0f;

    const int written = std::snprintf(out, outCapacity,
                                      "Split Distance: d = %.2f m (t = %.2f)",
                                      static_cast<double>(d), static_cast<double>(t));
    if (written <= 0) {
        out[0] = '\0';
        return 0;
    }
    return std::min(static_cast<std::size_t>(written), outCapacity - 1);
}

void PartitionGizmo::RenderViewDepthPlane() {
    if (!IsWindowReady()) return;

    const ViewDepthPlaneGizmo& plane = viewDepthPlane_;

    Color fill = config_.viewDepthPlaneColor;
    fill.a = static_cast<std::uint8_t>(255.0f * std::clamp(config_.viewDepthPlaneAlpha, 0.0f, 1.0f));

    // The quad is built from the frozen builder's normal, so what is drawn is
    // exactly the plane the index partitions against.
    DrawSplitPlaneQuad(plane.center, plane.normal, plane.sizeX, plane.sizeY,
                       fill, config_.viewDepthOutlineColor, /*highlight=*/true,
                       /*drawNormal=*/config_.showPlaneNormals, config_.normalArrowLength);

    // Distance indicator: a measured segment from the camera position to the
    // plane, with end ticks so it reads as a ruler rather than a stray edge.
    const Vector3& from = plane.interval.cameraPos;
    const Vector3& to = plane.center;
    DrawLine3D(from, to, config_.viewDepthIndicatorColor);

    const float tick = config_.viewDepthIndicatorTick;
    if (tick > 0.0f) {
        // Any two directions orthogonal to the look axis; derived per frame from
        // the stored forward so no scratch state is needed and nothing allocates.
        Vector3 up = { 0.0f, 1.0f, 0.0f };
        const Vector3& f = plane.interval.viewForward;
        if (std::abs(f.y) > 0.95f) {
            up = Vector3{ 0.0f, 0.0f, 1.0f };
        }
        const Vector3 sideA = Vector3Normalize(Vector3CrossProduct(f, up));
        const Vector3 sideB = Vector3CrossProduct(f, sideA);

        const Vector3 tickA = Vector3Scale(sideA, tick);
        const Vector3 tickB = Vector3Scale(sideB, tick);
        DrawLine3D(Vector3Subtract(from, tickA), Vector3Add(from, tickA), config_.viewDepthIndicatorColor);
        DrawLine3D(Vector3Subtract(from, tickB), Vector3Add(from, tickB), config_.viewDepthIndicatorColor);
        DrawLine3D(Vector3Subtract(to, tickA), Vector3Add(to, tickA), config_.viewDepthIndicatorColor);
        DrawLine3D(Vector3Subtract(to, tickB), Vector3Add(to, tickB), config_.viewDepthIndicatorColor);
    }
}

void PartitionGizmo::RenderViewDepthReadout() {
    if (!IsWindowReady()) return;

    char line[96];
    // The readout is written in place into a stack buffer: no heap, and the
    // length is irrelevant here because DrawText stops at the terminator.
    (void)FormatViewDepthReadout(line, sizeof(line),
                                 viewDepthPlane_.splitDistance, viewDepthPlane_.tDepth);
    DrawText(line,
             static_cast<int>(config_.viewDepthReadoutPos.x),
             static_cast<int>(config_.viewDepthReadoutPos.y),
             config_.viewDepthReadoutFontSize,
             config_.viewDepthReadoutColor);
}

// --- Static Direct Drawing Utilities -----------------------------------------

void PartitionGizmo::DrawWireBoundingBox(const BoundingBox& box, Color color,
                                         float thickness, const Camera3D* camera) {
    if (!IsWindowReady()) return;

    // Raylib's DrawLine3D is fixed at 1px and the OpenGL 3.3 backend ignores
    // glLineWidth, so a heavier stroke is available through DrawCubeWires,
    // which inflates a cube's edges into view-facing quads. thickness <= 1
    // keeps the plain 12-segment path (and any camera-less call, since the
    // caller's existing line width is what a nullptr camera implies).
    if (camera != nullptr && thickness > 1.0f) {
        const Vector3 center = {
            (box.min.x + box.max.x) * 0.5f,
            (box.min.y + box.max.y) * 0.5f,
            (box.min.z + box.max.z) * 0.5f
        };
        const float dx = box.max.x - box.min.x;
        const float dy = box.max.y - box.min.y;
        const float dz = box.max.z - box.min.z;

        DrawCubeWires(center, dx, dy, dz, color);
        return;
    }

    const Vector3 corners[8] = {
        { box.min.x, box.min.y, box.min.z }, // 0
        { box.max.x, box.min.y, box.min.z }, // 1
        { box.max.x, box.max.y, box.min.z }, // 2
        { box.min.x, box.max.y, box.min.z }, // 3
        { box.min.x, box.min.y, box.max.z }, // 4
        { box.max.x, box.min.y, box.max.z }, // 5
        { box.max.x, box.max.y, box.max.z }, // 6
        { box.min.x, box.max.y, box.max.z }  // 7
    };

    // 12 edges
    // Bottom face (Z = min)
    DrawLine3D(corners[0], corners[1], color);
    DrawLine3D(corners[1], corners[2], color);
    DrawLine3D(corners[2], corners[3], color);
    DrawLine3D(corners[3], corners[0], color);

    // Top face (Z = max)
    DrawLine3D(corners[4], corners[5], color);
    DrawLine3D(corners[5], corners[6], color);
    DrawLine3D(corners[6], corners[7], color);
    DrawLine3D(corners[7], corners[4], color);

    // 4 vertical connecting struts
    DrawLine3D(corners[0], corners[4], color);
    DrawLine3D(corners[1], corners[5], color);
    DrawLine3D(corners[2], corners[6], color);
    DrawLine3D(corners[3], corners[7], color);
}

void PartitionGizmo::DrawAxes(const Vector3& origin, const Vector3& x, const Vector3& y,
                              const Vector3& z, float length,
                              float sphereRadius, bool drawSphere) {
    if (!IsWindowReady()) return;

    if (drawSphere && sphereRadius > 0.0f) {
        DrawSphere(origin, sphereRadius, YELLOW);
    }

    const Vector3 uX = Vector3Normalize(x);
    const Vector3 uY = Vector3Normalize(y);
    const Vector3 uZ = Vector3Normalize(z);

    const Vector3 tipX = Vector3Add(origin, Vector3Scale(uX, length));
    const Vector3 tipY = Vector3Add(origin, Vector3Scale(uY, length));
    const Vector3 tipZ = Vector3Add(origin, Vector3Scale(uZ, length));

    DrawLine3D(origin, tipX, RED);
    DrawLine3D(origin, tipY, GREEN);
    DrawLine3D(origin, tipZ, BLUE);

    // Arrowhead tips
    const float arrowLen = length * 0.12f;
    // X arrowhead
    DrawLine3D(tipX, Vector3Subtract(tipX, Vector3Add(Vector3Scale(uX, arrowLen), Vector3Scale(uY, arrowLen * 0.5f))), RED);
    DrawLine3D(tipX, Vector3Subtract(tipX, Vector3Subtract(Vector3Scale(uX, arrowLen), Vector3Scale(uY, arrowLen * 0.5f))), RED);
    // Y arrowhead
    DrawLine3D(tipY, Vector3Subtract(tipY, Vector3Add(Vector3Scale(uY, arrowLen), Vector3Scale(uZ, arrowLen * 0.5f))), GREEN);
    DrawLine3D(tipY, Vector3Subtract(tipY, Vector3Subtract(Vector3Scale(uY, arrowLen), Vector3Scale(uZ, arrowLen * 0.5f))), GREEN);
    // Z arrowhead
    DrawLine3D(tipZ, Vector3Subtract(tipZ, Vector3Add(Vector3Scale(uZ, arrowLen), Vector3Scale(uX, arrowLen * 0.5f))), BLUE);
    DrawLine3D(tipZ, Vector3Subtract(tipZ, Vector3Subtract(Vector3Scale(uZ, arrowLen), Vector3Scale(uX, arrowLen * 0.5f))), BLUE);
}

void PartitionGizmo::DrawOrientedWireBox(const BoundingBox& localBox, const Vector3& origin,
                                         const Vector3& x, const Vector3& y,
                                         const Vector3& z, Color color) {
    if (!IsWindowReady()) return;

    const Vector3 uX = Vector3Normalize(x);
    const Vector3 uY = Vector3Normalize(y);
    const Vector3 uZ = Vector3Normalize(z);

    const auto toWorld = [&](float lx, float ly, float lz) -> Vector3 {
        return Vector3Add(origin,
            Vector3Add(Vector3Scale(uX, lx),
            Vector3Add(Vector3Scale(uY, ly),
                       Vector3Scale(uZ, lz))));
    };

    const Vector3 c[8] = {
        toWorld(localBox.min.x, localBox.min.y, localBox.min.z),
        toWorld(localBox.max.x, localBox.min.y, localBox.min.z),
        toWorld(localBox.max.x, localBox.max.y, localBox.min.z),
        toWorld(localBox.min.x, localBox.max.y, localBox.min.z),
        toWorld(localBox.min.x, localBox.min.y, localBox.max.z),
        toWorld(localBox.max.x, localBox.min.y, localBox.max.z),
        toWorld(localBox.max.x, localBox.max.y, localBox.max.z),
        toWorld(localBox.min.x, localBox.max.y, localBox.max.z)
    };

    // Bottom face
    DrawLine3D(c[0], c[1], color);
    DrawLine3D(c[1], c[2], color);
    DrawLine3D(c[2], c[3], color);
    DrawLine3D(c[3], c[0], color);

    // Top face
    DrawLine3D(c[4], c[5], color);
    DrawLine3D(c[5], c[6], color);
    DrawLine3D(c[6], c[7], color);
    DrawLine3D(c[7], c[4], color);

    // Connecting struts
    DrawLine3D(c[0], c[4], color);
    DrawLine3D(c[1], c[5], color);
    DrawLine3D(c[2], c[6], color);
    DrawLine3D(c[3], c[7], color);
}

void PartitionGizmo::DrawSplitPlaneQuad(const Vector3& center, const Vector3& normal,
                                        float sizeX, float sizeY, Color fillColor,
                                        Color outlineColor, bool highlight,
                                        bool drawNormal, float normalLength) {
    if (!IsWindowReady()) return;

    const Vector3 n = Vector3Normalize(normal);

    // Derive stable orthogonal tangent and bitangent vectors
    Vector3 up = { 0.0f, 1.0f, 0.0f };
    if (std::abs(n.y) > 0.95f) {
        up = { 0.0f, 0.0f, 1.0f };
    }
    const Vector3 tangent = Vector3Normalize(Vector3CrossProduct(up, n));
    const Vector3 bitangent = Vector3CrossProduct(n, tangent);

    const Vector3 halfT = Vector3Scale(tangent, sizeX * 0.5f);
    const Vector3 halfB = Vector3Scale(bitangent, sizeY * 0.5f);

    const Vector3 p0 = Vector3Subtract(Vector3Subtract(center, halfT), halfB);
    const Vector3 p1 = Vector3Subtract(Vector3Add(center, halfT), halfB);
    const Vector3 p2 = Vector3Add(Vector3Add(center, halfT), halfB);
    const Vector3 p3 = Vector3Add(Vector3Subtract(center, halfT), halfB);

    // Double-sided semi-transparent plane quad fill
    DrawTriangle3D(p0, p1, p2, fillColor);
    DrawTriangle3D(p0, p2, p3, fillColor);
    DrawTriangle3D(p0, p2, p1, fillColor);
    DrawTriangle3D(p0, p3, p2, fillColor);

    // Plane outline perimeter
    DrawLine3D(p0, p1, outlineColor);
    DrawLine3D(p1, p2, outlineColor);
    DrawLine3D(p2, p3, outlineColor);
    DrawLine3D(p3, p0, outlineColor);

    // Active split plane highlight accented border & crosshair
    if (highlight) {
        const Vector3 inT = Vector3Scale(halfT, 0.95f);
        const Vector3 inB = Vector3Scale(halfB, 0.95f);

        const Vector3 ip0 = Vector3Subtract(Vector3Subtract(center, inT), inB);
        const Vector3 ip1 = Vector3Subtract(Vector3Add(center, inT), inB);
        const Vector3 ip2 = Vector3Add(Vector3Add(center, inT), inB);
        const Vector3 ip3 = Vector3Add(Vector3Subtract(center, inT), inB);

        DrawLine3D(ip0, ip1, outlineColor);
        DrawLine3D(ip1, ip2, outlineColor);
        DrawLine3D(ip2, ip3, outlineColor);
        DrawLine3D(ip3, ip0, outlineColor);

        // Center crosshair marker on the active plane
        const float crossExt = std::min(sizeX, sizeY) * 0.08f;
        const Vector3 cT = Vector3Scale(tangent, crossExt);
        const Vector3 cB = Vector3Scale(bitangent, crossExt);
        DrawLine3D(Vector3Subtract(center, cT), Vector3Add(center, cT), outlineColor);
        DrawLine3D(Vector3Subtract(center, cB), Vector3Add(center, cB), outlineColor);
    }

    // Normal direction indicator arrow
    if (drawNormal && normalLength > 0.0f) {
        const Vector3 tip = Vector3Add(center, Vector3Scale(n, normalLength));
        DrawLine3D(center, tip, outlineColor);

        const float headSize = normalLength * 0.2f;
        const Vector3 w1 = Vector3Add(Vector3Scale(n, -headSize), Vector3Scale(tangent, headSize * 0.5f));
        const Vector3 w2 = Vector3Add(Vector3Scale(n, -headSize), Vector3Scale(tangent, -headSize * 0.5f));
        const Vector3 w3 = Vector3Add(Vector3Scale(n, -headSize), Vector3Scale(bitangent, headSize * 0.5f));
        const Vector3 w4 = Vector3Add(Vector3Scale(n, -headSize), Vector3Scale(bitangent, -headSize * 0.5f));

        DrawLine3D(tip, Vector3Add(tip, w1), outlineColor);
        DrawLine3D(tip, Vector3Add(tip, w2), outlineColor);
        DrawLine3D(tip, Vector3Add(tip, w3), outlineColor);
        DrawLine3D(tip, Vector3Add(tip, w4), outlineColor);
    }
}

void PartitionGizmo::DrawCameraFrustum(const Camera3D& camera, Color color,
                                       float aspect, float nearPlane, float farPlane) {
    if (!IsWindowReady()) return;

    const float fovy = camera.fovy;
    const float safeAspect = (aspect > 0.001f) ? aspect : (16.0f / 9.0f);
    const float nearD = std::max(nearPlane, 0.001f);
    const float farD = std::max(farPlane, nearD + 0.01f);

    const float nearH = 2.0f * nearD * std::tan(fovy * 0.5f * DEG2RAD);
    const float nearW = nearH * safeAspect;
    const float farH = 2.0f * farD * std::tan(fovy * 0.5f * DEG2RAD);
    const float farW = farH * safeAspect;

    const Vector3 fwd = Vector3Normalize(Vector3Subtract(camera.target, camera.position));
    const Vector3 right = Vector3Normalize(Vector3CrossProduct(fwd, camera.up));
    const Vector3 up = Vector3CrossProduct(right, fwd);

    const Vector3 nearCenter = Vector3Add(camera.position, Vector3Scale(fwd, nearD));
    const Vector3 nearHalfR = Vector3Scale(right, nearW * 0.5f);
    const Vector3 nearHalfU = Vector3Scale(up, nearH * 0.5f);

    const Vector3 nTL = Vector3Add(nearCenter, Vector3Subtract(nearHalfU, nearHalfR));
    const Vector3 nTR = Vector3Add(nearCenter, Vector3Add(nearHalfU, nearHalfR));
    const Vector3 nBL = Vector3Subtract(nearCenter, Vector3Add(nearHalfU, nearHalfR));
    const Vector3 nBR = Vector3Subtract(nearCenter, Vector3Subtract(nearHalfU, nearHalfR));

    const Vector3 farCenter = Vector3Add(camera.position, Vector3Scale(fwd, farD));
    const Vector3 farHalfR = Vector3Scale(right, farW * 0.5f);
    const Vector3 farHalfU = Vector3Scale(up, farH * 0.5f);

    const Vector3 fTL = Vector3Add(farCenter, Vector3Subtract(farHalfU, farHalfR));
    const Vector3 fTR = Vector3Add(farCenter, Vector3Add(farHalfU, farHalfR));
    const Vector3 fBL = Vector3Subtract(farCenter, Vector3Add(farHalfU, farHalfR));
    const Vector3 fBR = Vector3Subtract(farCenter, Vector3Subtract(farHalfU, farHalfR));

    // Near rectangle
    DrawLine3D(nTL, nTR, color);
    DrawLine3D(nTR, nBR, color);
    DrawLine3D(nBR, nBL, color);
    DrawLine3D(nBL, nTL, color);

    // Far rectangle
    DrawLine3D(fTL, fTR, color);
    DrawLine3D(fTR, fBR, color);
    DrawLine3D(fBR, fBL, color);
    DrawLine3D(fBL, fTL, color);

    // 4 Connecting frustum edges
    DrawLine3D(nTL, fTL, color);
    DrawLine3D(nTR, fTR, color);
    DrawLine3D(nBL, fBL, color);
    DrawLine3D(nBR, fBR, color);
}

} // namespace nosp::render
