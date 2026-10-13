#pragma once

#include "nosp/Core.hpp"
#include "nosp/spatial/MeshSplitter.hpp"
#include "nosp/spatial/TraversalKernel.hpp"

#include <array>
#include <cstdint>
#include <limits>
#include <memory>
#include <span>
#include <string>
#include <string_view>
#include <vector>

namespace nosp::spatial {

/// Frozen Split Family IDs.
inline constexpr std::uint16_t kFamilyIdAxis = 0;
inline constexpr std::uint16_t kFamilyIdViewDepth = 1;
inline constexpr std::uint16_t kFamilyIdCameraFrame = 2;
inline constexpr std::uint16_t kFamilyIdFreeOriented = 3;
inline constexpr std::uint16_t kFamilyIdPca = 4;

/// Principal component analysis frame for oriented partitioning (family 4).
struct PcaFrame {
    Vector3 center{ 0.0f, 0.0f, 0.0f };
    Vector3 axis0{ 1.0f, 0.0f, 0.0f }; ///< Primary eigenvector (largest variance)
    Vector3 axis1{ 0.0f, 1.0f, 0.0f }; ///< Secondary eigenvector
    Vector3 axis2{ 0.0f, 0.0f, 1.0f }; ///< Tertiary eigenvector
    float eigenvalues[3]{ 0.0f, 0.0f, 0.0f };
    bool valid = false;
};

/// Compute PCA frame from triangle centroids using self-contained cyclic Jacobi.
[[nodiscard]] PcaFrame ComputePcaFrame(std::span<const Triangle> tris) noexcept;

/// One candidate split plane emitted by a split family.
struct FamilyCandidate {
    SplitPlane plane{};
    std::array<float, 4> params{}; ///< Family-defined parameters (e.g. axis,t | tDepth,dist)
    bool degenerate = false;       ///< True if this candidate is known degenerate prior to scoring
};

/// Execution context provided to ISplitFamily::Generate.
struct FamilyContext {
    const Camera3D& camera;
    const BoundingBox& sceneBounds;
    std::span<const Triangle> tris;
    const PcaFrame* pca = nullptr;
    float minTriangleRatio = 0.05f;
};

/// Abstract interface for a spatial split plane generation family.
class ISplitFamily {
public:
    virtual ~ISplitFamily() = default;

    /// Frozen numeric ID (0 = axis, 1 = view_depth, 2 = camera_frame, 3 = free_oriented, 4 = pca).
    [[nodiscard]] virtual std::uint16_t Id() const noexcept = 0;

    /// Canonical family name ("axis", "view_depth", etc.).
    [[nodiscard]] virtual const char* Name() const noexcept = 0;

    /// Fixed candidate count per config/instance.
    [[nodiscard]] virtual std::uint32_t CandidateCount() const noexcept = 0;

    /// Fill exactly CandidateCount() candidates for this pose.
    virtual void Generate(const FamilyContext& ctx, std::span<FamilyCandidate> out) const = 0;
};

/// Axis-aligned split plane family (ID = 0, Name = "axis").
/// Produces 3 * (stepCount + 1) candidates along X, Y, Z axes.
class AxisFamily final : public ISplitFamily {
public:
    explicit AxisFamily(std::uint32_t stepCount = 50) noexcept;

    [[nodiscard]] std::uint16_t Id() const noexcept override { return kFamilyIdAxis; }
    [[nodiscard]] const char* Name() const noexcept override { return "axis"; }
    [[nodiscard]] std::uint32_t CandidateCount() const noexcept override;
    void Generate(const FamilyContext& ctx, std::span<FamilyCandidate> out) const override;

    [[nodiscard]] std::uint32_t StepCount() const noexcept { return stepCount_; }

private:
    std::uint32_t stepCount_ = 50;
};

/// View-aligned depth split family (ID = 1, Name = "view_depth").
/// Produces viewDepthSteps candidates sliding along camera view axis inside ViewDepthBand.
class ViewDepthFamily final : public ISplitFamily {
public:
    explicit ViewDepthFamily(std::uint32_t viewDepthSteps = 19) noexcept;

    [[nodiscard]] std::uint16_t Id() const noexcept override { return kFamilyIdViewDepth; }
    [[nodiscard]] const char* Name() const noexcept override { return "view_depth"; }
    [[nodiscard]] std::uint32_t CandidateCount() const noexcept override;
    void Generate(const FamilyContext& ctx, std::span<FamilyCandidate> out) const override;

    [[nodiscard]] std::uint32_t ViewDepthSteps() const noexcept { return viewDepthSteps_; }

private:
    std::uint32_t viewDepthSteps_ = 19;
};

/// Evaluation result for one split family across all its candidates for a viewpoint.
struct FamilyResult {
    std::uint16_t familyId = 0;
    std::string familyName;
    std::vector<float> costs;
    std::vector<std::uint64_t> boxTests;
    std::vector<std::uint64_t> triTests;
    std::uint32_t bestIndex = 0;
    float bestCost = std::numeric_limits<float>::infinity();
    std::uint64_t bestBoxTests = 0;
    std::uint64_t bestTriTests = 0;
    float headroomPct = 0.0f;
    std::uint32_t degenerateCount = 0;
    bool valid = false;
    std::array<float, 4> bestParams{};
};

/// Registry managing available spatial split families.
class SplitFamilyRegistry {
public:
    SplitFamilyRegistry() = default;

    /// Register a family. Fails if ID or Name already registered.
    bool Register(std::shared_ptr<ISplitFamily> family);

    [[nodiscard]] const ISplitFamily* FindById(std::uint16_t id) const noexcept;
    [[nodiscard]] const ISplitFamily* FindByName(std::string_view name) const noexcept;

    [[nodiscard]] std::span<const std::shared_ptr<ISplitFamily>> Families() const noexcept {
        return families_;
    }

    [[nodiscard]] std::size_t Count() const noexcept { return families_.size(); }

    /// Factory for the canonical default registry with Axis (0) and ViewDepth (1).
    [[nodiscard]] static SplitFamilyRegistry CreateDefault(std::uint32_t axisStepCount = 50,
                                                           std::uint32_t viewDepthSteps = 19);

private:
    std::vector<std::shared_ptr<ISplitFamily>> families_;
};

} // namespace nosp::spatial
