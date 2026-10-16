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

    /// The plane this family means by `params` for continuous (predicted)
    /// values (measured-prediction-evaluator). Must return exactly Generate()'s
    /// plane when `params` equals a grid candidate's params (grid identity,
    /// tested for every family). Returns false when the params do not define a
    /// plane for this view (bad index, degenerate camera / range). Default:
    /// unsupported.
    [[nodiscard]] virtual bool PlaneFromParams(const FamilyContext& ctx, std::span<const float, 4> params,
                                               SplitPlane& out) const {
        (void)ctx;
        (void)params;
        (void)out;
        return false;
    }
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
    [[nodiscard]] bool PlaneFromParams(const FamilyContext& ctx, std::span<const float, 4> params,
                                       SplitPlane& out) const override;

private:
    std::uint32_t stepCount_ = 50;
};

/// Where the view-depth family slides its plane.
///  * Band (default, frozen): viewDepthSteps values of t inside ViewDepthBand;
///    params = {tDepth, distance, 0, 0}.
///  * CameraToFar (view-depth-camera-to-object-slide, opt-in): viewDepthSteps
///    stations uniform in camera DISTANCE from kViewDepthSlideNearDistance to
///    the box's zFar; params = {distance, tObject, leftFrac, 0} with
///    tObject = (distance - zNear) / depthExtent (negative in front of the
///    object) and leftFrac the near-side triangle share (centroid h >= 0, the
///    builder's rule). One-sided stations (leftFrac 0 or 1, e.g. every station
///    between the camera and the object) are marked degenerate (+inf cost),
///    never dropped.
enum class ViewDepthRange : std::uint8_t { Band = 0, CameraToFar = 1 };

/// First CameraToFar station: raylib's default near cull distance
/// (RL_CULL_DISTANCE_NEAR), the closest distance a camera renders.
inline constexpr float kViewDepthSlideNearDistance = 0.01f;

class ViewDepthFamily;

/// A family by registry name with its default configuration: "axis",
/// "view_depth" (Band, 19 steps), "camera_frame", "free_oriented" (level 1),
/// "pca"; nullptr for anything else.
[[nodiscard]] std::shared_ptr<ISplitFamily> MakeSplitFamilyByName(std::string_view name);

/// The same by registry id 0..4 (the defaults MakeSplitFamilyByName uses);
/// nullptr for an unknown id.
[[nodiscard]] std::shared_ptr<ISplitFamily> MakeSplitFamilyById(std::uint16_t id);

/// Provenance token of a view-depth family (`split_families`): "view_depth"
/// for the frozen default (Band, 19 steps), else "view_depth:<band|camera_to_far>:<steps>".
[[nodiscard]] std::string ViewDepthFamilyToken(const ViewDepthFamily& family);

/// Inverse of ViewDepthFamilyToken; nullptr when \p token is not a view-depth
/// token or is malformed (steps outside [1, 1024], unknown range).
[[nodiscard]] std::shared_ptr<ViewDepthFamily> ViewDepthFamilyFromToken(std::string_view token);

/// A family exactly as a dataset collected it: family 1's mode (band /
/// camera_to_far, steps) comes from the provenance `split_families` token, the
/// others are the registry defaults. nullptr for an unknown id. Shared by
/// nosp_pred_eval, nosp_family_compare and nosp_collection_viewer.
[[nodiscard]] std::shared_ptr<ISplitFamily> MakeSplitFamilyAsCollected(std::uint16_t id,
                                                                       std::string_view splitFamilies);

/// View-aligned depth split family (ID = 1, Name = "view_depth").
/// Produces viewDepthSteps candidates sliding along the camera view axis
/// (inside ViewDepthBand by default; see ViewDepthRange).
class ViewDepthFamily final : public ISplitFamily {
public:
    explicit ViewDepthFamily(std::uint32_t viewDepthSteps = 19,
                             ViewDepthRange range = ViewDepthRange::Band) noexcept;
    [[nodiscard]] ViewDepthRange Range() const noexcept { return range_; }

    [[nodiscard]] std::uint16_t Id() const noexcept override { return kFamilyIdViewDepth; }
    [[nodiscard]] const char* Name() const noexcept override { return "view_depth"; }
    [[nodiscard]] std::uint32_t CandidateCount() const noexcept override;
    void Generate(const FamilyContext& ctx, std::span<FamilyCandidate> out) const override;

    [[nodiscard]] std::uint32_t ViewDepthSteps() const noexcept { return viewDepthSteps_; }
    [[nodiscard]] bool PlaneFromParams(const FamilyContext& ctx, std::span<const float, 4> params,
                                       SplitPlane& out) const override;

private:
    void GenerateCameraToFar(const FamilyContext& ctx, std::span<FamilyCandidate> out) const;

    std::uint32_t viewDepthSteps_ = 19;
    ViewDepthRange range_ = ViewDepthRange::Band;
};


// -----------------------------------------------------------------------------
// Families 2-4 (split-family-registry consumers, 2026-10-15): camera_frame,
// free_oriented, pca. All three share one generator shape: a fixed set of unit
// normals, each swept by `offsetCount` planes at t in [0.02, 0.98] of the
// triangle-centroid projection range along that normal
// (SplitPlane::Oriented(n, d), d = min + t (max - min)). Candidate params are
// {normal index, t, d, family-specific}; a normal whose projection range is
// empty is emitted as degenerate (+inf after scoring), never NaN.
// -----------------------------------------------------------------------------

/// Orthonormal camera frame: forward = normalize(target - position),
/// right = normalize(cross(forward, up)), up = cross(right, forward). When the
/// camera's up is (nearly) parallel to forward, up falls back to
/// OrbitRig::PoleSafeUp (R4). valid == false only for position == target.
struct CameraBasis {
    Vector3 forward{ 0.0f, 0.0f, -1.0f };
    Vector3 right{ 1.0f, 0.0f, 0.0f };
    Vector3 up{ 0.0f, 1.0f, 0.0f };
    bool valid = false;
};
[[nodiscard]] CameraBasis ComputeCameraBasis(const Camera3D& camera) noexcept;

/// Deterministic icosphere normals for the free-oriented family: the vertices
/// of a `level`-times subdivided icosahedron, sign-canonical (first component
/// with |c| > 1e-9 positive), antipode-deduplicated, plus the three world axes
/// when not already present, sorted lexicographically. Measured counts: level 0
/// -> 9 (6 + 3 axes), level 1 -> 21, level 2 -> 81 (from level 1 on, the world
/// axes ARE icosphere vertices: e.g. the midpoint of (-1, phi, 0)-(1, phi, 0)
/// normalises to (0, 1, 0), so nothing is added).
[[nodiscard]] std::vector<Vector3> IcosphereNormals(std::uint32_t level);

/// Angle (degrees, [0, 90]) of the best free normal to: [0] the nearest world
/// axis, [1] camera forward, [2] the nearest of camera right / up, [3] the
/// nearest PCA axis (90 when no valid PCA frame). Uses |cos|, so a normal and
/// its negation are the same plane.
[[nodiscard]] std::array<float, 4> NormalAngleDiagnostics(const Vector3& n, const CameraBasis& cam,
                                                          const PcaFrame* pca) noexcept;

/// Camera-frame family (ID = 2, Name = "camera_frame"): normals right, up,
/// forward of the camera basis, `offsetCount` offsets each (default 25 -> 75).
/// params = {0 right | 1 up | 2 forward, t, d, 0}.
class CameraFrameFamily final : public ISplitFamily {
public:
    explicit CameraFrameFamily(std::uint32_t offsetCount = 25) noexcept : offsetCount_(offsetCount) {}
    [[nodiscard]] std::uint16_t Id() const noexcept override { return kFamilyIdCameraFrame; }
    [[nodiscard]] const char* Name() const noexcept override { return "camera_frame"; }
    [[nodiscard]] std::uint32_t CandidateCount() const noexcept override { return 3 * offsetCount_; }
    void Generate(const FamilyContext& ctx, std::span<FamilyCandidate> out) const override;
    [[nodiscard]] bool PlaneFromParams(const FamilyContext& ctx, std::span<const float, 4> params,
                                       SplitPlane& out) const override;

private:
    std::uint32_t offsetCount_ = 25;
};

/// Free-oriented family (ID = 3, Name = "free_oriented"): IcosphereNormals(level)
/// x `offsetCount` offsets (default level 1, 25 -> 21 x 25 = 525).
/// params = {normal index, t, d, 0}.
class FreeOrientedFamily final : public ISplitFamily {
public:
    explicit FreeOrientedFamily(std::uint32_t level = 1, std::uint32_t offsetCount = 25);
    [[nodiscard]] std::uint16_t Id() const noexcept override { return kFamilyIdFreeOriented; }
    [[nodiscard]] const char* Name() const noexcept override { return "free_oriented"; }
    [[nodiscard]] std::uint32_t CandidateCount() const noexcept override {
        return static_cast<std::uint32_t>(normals_.size()) * offsetCount_;
    }
    void Generate(const FamilyContext& ctx, std::span<FamilyCandidate> out) const override;
    [[nodiscard]] bool PlaneFromParams(const FamilyContext& ctx, std::span<const float, 4> params,
                                       SplitPlane& out) const override;
    [[nodiscard]] std::span<const Vector3> Normals() const noexcept { return normals_; }

private:
    std::vector<Vector3> normals_;
    std::uint32_t offsetCount_ = 25;
};

/// PCA family (ID = 4, Name = "pca"): the mesh's principal axes (view
/// independent; the frame is computed once per mesh by EvaluateFamilies),
/// `offsetCount` offsets each (default 25 -> 75). params = {axis 0..2, t, d,
/// stability} where stability = min eigen-gap / largest eigenvalue: near 0
/// means two axes are nearly degenerate and the frame may flip between meshes.
class PcaFamily final : public ISplitFamily {
public:
    explicit PcaFamily(std::uint32_t offsetCount = 25) noexcept : offsetCount_(offsetCount) {}
    [[nodiscard]] std::uint16_t Id() const noexcept override { return kFamilyIdPca; }
    [[nodiscard]] const char* Name() const noexcept override { return "pca"; }
    [[nodiscard]] std::uint32_t CandidateCount() const noexcept override { return 3 * offsetCount_; }
    void Generate(const FamilyContext& ctx, std::span<FamilyCandidate> out) const override;
    [[nodiscard]] bool PlaneFromParams(const FamilyContext& ctx, std::span<const float, 4> params,
                                       SplitPlane& out) const override;

private:
    std::uint32_t offsetCount_ = 25;
};

/// PCA frame stability: min(l0 - l1, l1 - l2) / l0 (0 for an invalid frame).
[[nodiscard]] float PcaFrameStability(const PcaFrame& frame) noexcept;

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
