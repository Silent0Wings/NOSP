#pragma once

// DirectionalVisibilityEnvelope — idea U4 of `svm-curved-occlusion-split`:
// the conditional surface field f(x, p) baked into the static unit BVH as one
// spherical-harmonic UPPER ENVELOPE per node and per unit.
// Contract owner: plan_svm_curved_occlusion_split.md §4.8, Stage 1 Item 9,
// Stage 2 Items 11-12, Stage 3 Items 13-14.
//
// WHAT IS BAKED. For a slot s (a unit = cluster, or a BVH node) and a view
// direction omega at distance band rho:
//     g_s(omega) = max over the units under s of f(x_unit, p(omega, rho))
// The bake fits real SH of order <= 3 (16 coefficients) by least squares on the
// icosphere level-4 directions and then adds the margin
//     eps_s = max_i ( g_s(omega_i) - ghat_s(omega_i) )  >= 0,
// computed with the SAME float evaluation the runtime uses, so
//     Upper(s, omega_i) = ghat_s(omega_i) + eps_s >= g_s(omega_i)
// holds EXACTLY on every bake direction (plan §4.8). Between bake directions
// it is not guaranteed; the bake measures the violation rate on icosphere
// level 5 and reports it (gate G-U4: <= 0.1 %).
//
// WHAT THE RUNTIME DOES. One SH basis per frame, then a fixed-stack BVH walk:
// the shared Frustum::Intersects first, then `Upper(node) < tau` prunes the
// whole subtree (lossy U2 semantics: everything under it is on the occluded
// side). At a leaf, each unit is frustum-tested and kept iff Upper(unit) >= tau.
// No field evaluation, no ONNX, no allocation.
//
// DECOUPLED FROM THE FIELD. `Bake` takes the field as a callback that writes
// f for every unit at one (omega, rho). The svm_surface tool adapts the U1
// `ConditionalSurfaceField` to it; tests use analytic fields.
//
// NORMAL-CONE ARM. `ComputeNormalCone` / `NormalConeBackfacing` are the
// classic lossless cluster back-face rejection (meshoptimizer-style cone with a
// bounding-sphere correction). G-U4 compares the envelope against it.

#include "nosp/Core.hpp"
#include "nosp/spatial/SpatialIndex.hpp"   // Frustum (shared AABB test)
#include "nosp/spatial/TraversalKernel.hpp" // FlatBVH, Triangle

#include <array>
#include <cstdint>
#include <filesystem>
#include <functional>
#include <span>
#include <string>
#include <vector>

namespace nosp::spatial {

/// Real SH coefficient count for order <= 3.
inline constexpr std::uint32_t kEnvelopeShCount = 16;

using ShBasis16 = std::array<float, kEnvelopeShCount>;

/// Real orthonormal SH basis, order <= 3, at a unit direction (x, y, z). Index
/// l*l+l+m, m = -l..l; no Condon-Shortley phase (Y_1^{-1} = +c*y,
/// Y_1^0 = +c*z, Y_1^1 = +c*x). Orthonormal over the unit sphere. Templated so
/// the double instantiation can be checked against an independent reference;
/// the runtime uses the float one (ShBasis below).
template <typename T>
constexpr void ShBasisT(T x, T y, T z, std::array<T, kEnvelopeShCount>& out) noexcept {
    const T x2 = x * x, y2 = y * y, z2 = z * z;
    out[0] = T(0.28209479177387814);
    out[1] = T(0.4886025119029199) * y;
    out[2] = T(0.4886025119029199) * z;
    out[3] = T(0.4886025119029199) * x;
    out[4] = T(1.0925484305920792) * x * y;
    out[5] = T(1.0925484305920792) * y * z;
    out[6] = T(0.31539156525252005) * (T(3) * z2 - T(1));
    out[7] = T(1.0925484305920792) * x * z;
    out[8] = T(0.5462742152960396) * (x2 - y2);
    out[9] = T(0.5900435899266435) * y * (T(3) * x2 - y2);
    out[10] = T(2.890611442640554) * x * y * z;
    out[11] = T(0.4570457994644658) * y * (T(5) * z2 - T(1));
    out[12] = T(0.3731763325901154) * z * (T(5) * z2 - T(3));
    out[13] = T(0.4570457994644658) * x * (T(5) * z2 - T(1));
    out[14] = T(1.445305721320277) * z * (x2 - y2);
    out[15] = T(0.5900435899266435) * x * (x2 - T(3) * y2);
}

/// Float runtime basis (= ShBasisT<float>). Zero allocation.
void ShBasis(Vector3 omega, ShBasis16& out) noexcept;

/// FULL-sphere icosphere vertices (unit length): 12 at level 0, 10*4^L + 2 in
/// general (level 4 -> 2,562, level 5 -> 10,242). Deterministic. NOTE:
/// `IcosphereNormals` in SplitFamily.hpp is antipode-deduplicated (a
/// hemisphere of plane normals), so it cannot serve as a direction grid here.
[[nodiscard]] std::vector<Vector3> IcosphereDirections(std::uint32_t level);

/// One baked envelope: Upper(omega) = dot(sh, Y(omega)) + eps.
struct NodeEnvelope {
    std::array<float, kEnvelopeShCount> sh{};
    float eps = 0.0f;
};

/// The float evaluation shared by the bake (eps) and the runtime query. Kept
/// out of line so both always run the same instruction sequence.
[[nodiscard]] float EnvelopeUpper(const NodeEnvelope& env, const ShBasis16& basis) noexcept;

/// Mesh frame the directions are measured in (c, R_b of plan §4.2).
struct EnvelopeFrame {
    Vector3 center{ 0.0f, 0.0f, 0.0f };
    float radius = 1.0f;
};

/// Field adapter: write f(x_unit, p) for every unit, where p = c + R_b*exp(rho)*omega.
/// `unitValuesOut.size()` == unit count.
using UnitFieldFn = std::function<void(Vector3 omega, float rho, std::span<float> unitValuesOut)>;

struct EnvelopeBakeConfig {
    std::uint32_t bakeLevel = 4;     ///< icosphere level of the fit + eps directions
    std::uint32_t heldOutLevel = 5;  ///< icosphere level of the violation check
    std::vector<float> bandRho{ 0.0f }; ///< distance bands, rho = log(dist / R_b); >= 1
};

/// Per-band bake diagnostics (all measured, none gated here).
struct EnvelopeBandReport {
    float rho = 0.0f;
    std::uint64_t bakePairs = 0;          ///< slots x bake directions
    std::uint64_t bakeViolations = 0;     ///< MUST be 0 (exact by construction)
    std::uint64_t heldOutPairs = 0;       ///< slots x held-out directions
    std::uint64_t heldOutViolations = 0;  ///< Upper < g on held-out directions
    float heldOutMaxViolation = 0.0f;     ///< max (g - Upper) over held-out pairs
    double meanEps = 0.0;                 ///< mean margin over slots
    double maxEps = 0.0;
    double meanFitRms = 0.0;              ///< mean per-slot RMS of (g - ghat) on bake dirs
};

/// Provenance carried by `.nospenv` (flat key=value block; plan Stage 1 Item 9).
struct EnvelopeProvenance {
    std::string tool = "nosp_svm_surface";
    std::string meshSha256;          ///< SHA-256 of the mesh file ("" when in-memory)
    std::uint32_t fieldOnnxCrc32 = 0;///< CRC32 of the deployed field ONNX the bake read
    std::uint32_t bakeLevel = 4;
    std::uint32_t heldOutLevel = 5;
};

/// A complete bake: envelopes for every unit and every node, per band.
/// Slot layout per band: [0, unitCount) = units, [unitCount, unitCount+nodeCount) = nodes.
struct EnvelopeSet {
    std::uint32_t unitCount = 0;
    std::uint32_t nodeCount = 0;
    std::vector<float> bandRho;
    std::vector<NodeEnvelope> envelopes;  ///< bandCount * (unitCount + nodeCount)
    EnvelopeProvenance provenance;

    [[nodiscard]] std::uint32_t SlotCount() const noexcept { return unitCount + nodeCount; }
    [[nodiscard]] const NodeEnvelope& Unit(std::uint32_t band, std::uint32_t unit) const noexcept {
        return envelopes[static_cast<std::size_t>(band) * SlotCount() + unit];
    }
    [[nodiscard]] const NodeEnvelope& Node(std::uint32_t band, std::uint32_t node) const noexcept {
        return envelopes[static_cast<std::size_t>(band) * SlotCount() + unitCount + node];
    }
};

/// Offline bake (plan Stage 2 Item 11). \p unitBvh is a FlatBVH whose
/// primIndices index UNITS (clusters), not triangles. Streams the field three
/// times per band (fit, eps, held-out check), so memory is O(slots * 16) and
/// never O(slots * directions). Throws std::invalid_argument on a malformed
/// BVH, empty band list or unit-count mismatch.
[[nodiscard]] EnvelopeSet BakeEnvelopes(const FlatBVH& unitBvh, std::uint32_t unitCount,
                                        const UnitFieldFn& field, const EnvelopeBakeConfig& cfg,
                                        std::vector<EnvelopeBandReport>* reports = nullptr);

// --- .nospenv v1 ----------------------------------------------------------------

enum class EnvelopeFileError : std::uint8_t {
    None,
    IoError,
    BadMagic,
    UnsupportedVersion,
    Truncated,
    CrcMismatch,
    FieldCrcMismatch, ///< the file was baked from a different field ONNX
    SizeMismatch,     ///< unit / node counts disagree with the caller's BVH
};
[[nodiscard]] const char* EnvelopeFileErrorName(EnvelopeFileError e) noexcept;

/// Little-endian layout: "NOSPENV1", u32 version = 1, u32 provenance byte
/// length + provenance text, u32 unitCount, u32 nodeCount, u32 bandCount,
/// f32 bandRho[bandCount], f32 envelopes[bandCount * slots * 17]
/// (16 sh + eps), u32 fieldOnnxCrc32, u32 crc32 over every preceding byte.
[[nodiscard]] std::vector<std::uint8_t> SerializeEnvelopeSet(const EnvelopeSet& set);
[[nodiscard]] EnvelopeFileError DeserializeEnvelopeSet(std::span<const std::uint8_t> bytes,
                                                       std::uint32_t expectedFieldCrc32,
                                                       EnvelopeSet& out);
[[nodiscard]] EnvelopeFileError WriteEnvelopeFile(const std::filesystem::path& path,
                                                  const EnvelopeSet& set);
[[nodiscard]] EnvelopeFileError ReadEnvelopeFile(const std::filesystem::path& path,
                                                 std::uint32_t expectedFieldCrc32,
                                                 EnvelopeSet& out);

/// CRC-32 (IEEE 802.3, reflected; equals zlib.crc32).
[[nodiscard]] std::uint32_t EnvelopeCrc32(std::span<const std::uint8_t> data) noexcept;

// --- runtime query ----------------------------------------------------------------

struct EnvelopeQueryStats {
    std::uint32_t nodesVisited = 0;
    std::uint32_t envelopeEvals = 0;
    std::uint32_t subtreesPruned = 0;
    std::uint32_t unitsPrunedInternal = 0; ///< units under pruned INTERNAL nodes
    std::uint32_t unitsPrunedLeafNode = 0; ///< units under pruned LEAF nodes
    std::uint32_t unitsPrunedAtUnit = 0;   ///< units rejected by their own envelope
    std::uint32_t unitsOut = 0;
    bool truncated = false;                ///< unitsOut span too small; output cut short
};

class DirectionalVisibilityEnvelope {
public:
    /// \p unitBoxes are the per-unit AABBs (indexed like primIndices).
    /// Builds the post-order and subtree unit counts (init time only).
    DirectionalVisibilityEnvelope(const FlatBVH& unitBvh, std::span<const BoundingBox> unitBoxes,
                                  EnvelopeSet set, EnvelopeFrame frame);

    /// Band whose rho is nearest to log(|eye - c| / R_b).
    [[nodiscard]] std::uint32_t BandFor(Vector3 eye) const noexcept;
    /// Unit direction from the mesh centre to \p eye (+Y when eye == centre).
    [[nodiscard]] Vector3 DirectionFor(Vector3 eye) const noexcept;

    /// Lossy U2-semantics query: units inside the frustum whose envelope says
    /// "front side" (Upper >= tau), with subtree pruning. Zero allocation.
    void Query(const Frustum& frustum, Vector3 eye, float tau, std::span<std::uint32_t> unitsOut,
               std::uint32_t& count, EnvelopeQueryStats& stats) const noexcept;

    /// U3 ranking key of one unit (its envelope at the frame's basis).
    [[nodiscard]] float UnitUpper(std::uint32_t unit, std::uint32_t band,
                                  const ShBasis16& basis) const noexcept;
    [[nodiscard]] float NodeUpper(std::uint32_t node, std::uint32_t band,
                                  const ShBasis16& basis) const noexcept;

    [[nodiscard]] const EnvelopeSet& Set() const noexcept { return set_; }
    [[nodiscard]] std::uint32_t SubtreeUnitCount(std::uint32_t node) const noexcept {
        return subtreeUnits_[node];
    }

private:
    const FlatBVH* bvh_;
    std::span<const BoundingBox> unitBoxes_;
    EnvelopeSet set_;
    EnvelopeFrame frame_;
    std::vector<std::uint32_t> subtreeUnits_;
};

// --- normal-cone arm (classic, lossless) -------------------------------------------

/// Cluster normal cone + bounding sphere. `valid == false` means the normals
/// span a half-space or more, so the cone never culls.
struct NormalCone {
    Vector3 axis{ 0.0f, 0.0f, 1.0f };
    float cutoff = 1.0f;   ///< sin of the cone half-angle complement (meshoptimizer convention)
    Vector3 center{ 0.0f, 0.0f, 0.0f };
    float radius = 0.0f;
    bool valid = false;
};

/// Face normals n = cross(v1 - v0, v2 - v0) (counter-clockwise front faces).
[[nodiscard]] NormalCone ComputeNormalCone(std::span<const Triangle> tris) noexcept;

/// True only when EVERY triangle of the cluster is back-facing from \p eye
/// (conservative: a false never loses a front face).
[[nodiscard]] bool NormalConeBackfacing(const NormalCone& cone, Vector3 eye) noexcept;

} // namespace nosp::spatial
