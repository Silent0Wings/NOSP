// Idea 223 (shadow rays with the learned surface on small statues) as the core of a runnable scene feature. This file
// is the core only: no window, no drawing. A feature file (written separately) draws the frame, supplies the GPU cell
// scorer and calls RunFrame. Record (read only): winning_ideas/223_shadow_rays_small_statues (FULL RUN 2026-11-28, PASS
// 5 of 5). The method is idea 216's timed shadow test (playground/216_shadow_ray_surface_timed, read only), with winner
// 183's learned surface (idea 179's atlas, seed 1337, from winner 183's full run).
//
// What one frame does, for each light of the frame (the record's frame is 3 point lights):
//   1. Facing. A point faces a light when its camera-facing normal points at it (dot(normal, light - point) > 0). Only
//      facing points take a shadow ray, in both arms; back-facing points are dark by that test alone.
//   2. Arm (a), plain: one any-hit ray per facing point. The origin is the point pushed off along its normal by
//      kShadowEpsRel223 times the mesh's half diagonal. The ray is the segment to the light (t in [0, 1]); the first hit
//      means shadow. The walk runs on the CPU over the app's BVH (spatial::BuildTinyFlatBVH, binned SAH).
//   3. Arm (b), surface: the surface's coefficients of each light (closed form, CPU), then one keep decision per cell and
//      light (CellScorer223: kept when the score f >= tau). A facing point whose cell is hidden from its light is declared
//      in shadow with no ray. Every other facing point is answered by the same any-hit walk as arm (a).
//   4. A light outside the trained distance shells keeps every cell, whatever the scorer returned (the core enforces it).
//
// Where the scoring runs: on the GPU in the record. The scoring pass runs inside the timed frame; the record's CPU
// scoring (AVX2) costs 155 microseconds per light, 464 for the 3 lights of a frame, against 52 to 127 on the GPU. So the
// scoring is a seam here: the feature file implements CellScorer223 with the GPU pass and passes it to RunFrame.
// CpuCellScorer (behind CpuScorer()) does the same arithmetic on the CPU; it is the reference for checks and the fallback
// when no GPU pass is built. The shadow walks run on the CPU in this core (idea 216's CPU walk; the record's walks ran on
// the GPU). The record's tree was idea 182's build; a hit does not depend on the tree, only the ray cost does.
//
// Counts are reported, never a pass rule. "Wrong skips" (a declared shadow where arm (a) is lit) are counted against this
// core's arm (a) when the check flag is on. The record's own wrong-shadow shares (0.08 to 0.49 % of lit points) are its own.
#pragma once

#include "nosp/Core.hpp"
#include "nosp/spatial/TraversalKernel.hpp" // spatial::Triangle, spatial::FlatBVH

#include <cstddef>
#include <cstdint>
#include <memory>
#include <span>
#include <string>
#include <vector>

namespace nosp::features {

/// The shadow ray origin's offset along the normal, as a share of the mesh's half diagonal (idea 216's eps_rel).
inline constexpr float kShadowEpsRel223 = 0.0001f;
/// Lights of one frame (the record's frame: 3 point lights, the surface scored once for all of them).
inline constexpr std::size_t kShadowLightsPerFrame223 = 3;
/// The surface's feature count D must be a multiple of 4 and at most this (the GPU pass reads four features at a time).
inline constexpr std::uint32_t kShadowMaxDimension223 = 256;
/// The claim's size limit: no statue above this many triangles is loaded (the record's configs/small_statues.json).
inline constexpr std::uint64_t kShadowTriangleLimit223 = 1100000;

/// The files of one statue, as the caller resolved them (absolute paths).
struct ShadowInputs223 {
    std::string name;      ///< the statue's short name, e.g. "armadillo"
    std::string meshPath;  ///< the OBJ mesh (its triangle count must be at most kShadowTriangleLimit223)
    std::string atlasPath; ///< idea 179's atlas (file "X179FLD1", kind 0) of this statue, seed 1337 (winner 183's full run)
};

/// A surface point to answer for: its position, its camera-facing unit normal, and the mesh triangle it lies on (its cell is
/// that triangle's cluster).
struct ShadowPoint223 {
    Vector3 position{};
    Vector3 normal{};
    std::uint32_t triangle = 0;
};

/// One light's surface coefficients: theta holds 4 + 2 D floats (theta[0..2] = a omega, theta[3] = b0, then the pair
/// (alpha_k, beta_k) of each feature k); inside says whether the light is in the trained distance shells. When inside is
/// false the theta values are not set.
struct ShadowTheta223 {
    std::vector<float> theta;
    bool inside = false;
};

/// Decides the cells of a frame's lights: keep[l * Cells() + c] = 1 when cell c must be walked from light l, 0 when the
/// surface hides it from that light (its facing points are then declared in shadow with no ray).
class CellScorer223 {
public:
    virtual ~CellScorer223() = default;
    /// Fills keep for the lights given, in order; keep has lights.size() * Cells() entries, owned by the caller.
    virtual void Score(std::span<const ShadowTheta223> lights, std::uint8_t* keep) = 0;
};

/// Counts of one frame, summed over its lights (a point counts once for each light).
struct ShadowCounts223 {
    std::uint64_t points = 0;      ///< points given, times the lights of the frame
    std::uint64_t facing = 0;      ///< facing points: the rays of arm (a); the candidates of arm (b)
    std::uint64_t raysPlain = 0;   ///< shadow rays traced by arm (a) (equal to facing)
    std::uint64_t raysSurface = 0; ///< shadow rays traced by arm (b): facing points in kept cells
    std::uint64_t skipped = 0;     ///< facing points arm (b) declared in shadow with no ray (hidden cells)
    std::uint64_t cells = 0;       ///< cells, times the lights of the frame
    std::uint64_t cellsKept = 0;   ///< cells kept (walked) from the lights, after the core's shell rule
    bool checked = false;          ///< the check flag was on: wrongSkips and missed are filled
    std::uint64_t wrongSkips = 0;  ///< declared shadows that arm (a) answers lit (reported only, never a pass rule)
    std::uint64_t missed = 0;      ///< arm (b) lit where arm (a) is shadow (zero by construction; reported)
};

/// Microseconds of one frame by part (steady clock, the frame's own work only).
struct ShadowTimes223 {
    double scoringUs = 0.0;      ///< the coefficients (CPU) and the cell scoring of the frame's lights, with the shell rule
    double plainTraceUs = 0.0;   ///< arm (a): the facing test and the plain any-hit walks of the frame
    double surfaceTraceUs = 0.0; ///< arm (b): the walks of the kept facing points of the frame (declared points cost nothing)
};

/// One frame's counts and times (RunFrame overwrites it).
struct ShadowFrame223 {
    ShadowCounts223 counts;
    ShadowTimes223 times;
};

/// One statue of idea 223: its triangles, its BVH, its cells and its surface, with both shadow arms.
/// Which arms one RunFrame call walks.
enum class ShadowArms223 : std::uint8_t { Both = 0, PlainOnly = 1, SurfaceOnly = 2 };

class ShadowRays223 {
public:
    ShadowRays223();
    ~ShadowRays223();
    ShadowRays223(const ShadowRays223&) = delete;
    ShadowRays223& operator=(const ShadowRays223&) = delete;

    /// Reads the mesh, builds its BVH and cells, reads and checks the atlas (its units, centroid hash and frame), and reserves
    /// every buffer for up to \p maxPoints points per frame. False with \p error naming the first bad input; nothing is kept then.
    [[nodiscard]] bool Load(const ShadowInputs223& inputs, std::size_t maxPoints, std::string& error);
    /// Frees everything Load made.
    void Unload();
    /// True after a successful Load.
    [[nodiscard]] bool Loaded() const noexcept;

    /// The number of cells (clusters of 64 triangles; the ids of ClusterOfTriangle).
    [[nodiscard]] std::uint32_t Cells() const noexcept;
    /// The number of triangles of the mesh.
    [[nodiscard]] std::uint64_t Triangles() const noexcept;
    /// The surface's feature count D.
    [[nodiscard]] std::uint32_t Dimension() const noexcept;
    /// The score threshold tau of the surface (a cell is kept when its score is at least tau).
    [[nodiscard]] float Tau() const noexcept;
    /// Half the diagonal of the mesh's bounds (the scale of the shadow origin's offset).
    [[nodiscard]] float HalfDiagonal() const noexcept;
    /// The normalised centroid of every cell: Cells() x 3 floats (the GPU scorer's cell positions).
    [[nodiscard]] const std::vector<float>& CellPositions() const noexcept;
    /// The half-float table of the surface: Cells() x D words, cos in the low half and sin in the high half (the GPU table).
    [[nodiscard]] const std::vector<std::uint32_t>& HalfTable() const noexcept;

    /// Fills out.theta and out.inside for a light: the closed-form coefficients of the surface at the light's position.
    /// out.theta is resized to 4 + 2 D values when it is not already that size; out.inside is false outside the shells.
    void Coefficients(Vector3 light, ShadowTheta223& out);
    /// The CPU cell scorer over the half table (the reference for checks and the fallback). Null before a successful Load.
    [[nodiscard]] CellScorer223* CpuScorer() noexcept;

    /// One frame: the shadows of \p points from each light, by arm (a) and arm (b). \p lights has 1 to 3 entries and \p points at
    /// most the maxPoints of Load. \p scorer scores all the frame's lights in one call. \p check turns on the wrong-skip
    /// counts. False, with \p out unchanged, for a light or point count out of range or a triangle index that is not in the mesh.
    /// \p arms picks what is walked: both arms (the default), the plain arm only, or the surface arm only. The check needs
    /// both arms, so it is done only when both ran.
    [[nodiscard]] bool RunFrame(std::span<const Vector3> lights, std::span<const ShadowPoint223> points, CellScorer223& scorer,
                                bool check, ShadowFrame223& out, ShadowArms223 arms = ShadowArms223::Both);
    /// The last frame's answers, one byte per light and point (index light * points + point): 1 when the point faces the light.
    [[nodiscard]] std::span<const std::uint8_t> Facing() const noexcept;
    /// 1 when the plain arm found the point in shadow (zeros when that arm did not run).
    [[nodiscard]] std::span<const std::uint8_t> PlainAnswers() const noexcept;
    /// 1 when the surface arm found or declared the point in shadow (zeros when that arm did not run).
    [[nodiscard]] std::span<const std::uint8_t> SurfaceAnswers() const noexcept;

    /// Bytes this core keeps (the mesh and its BVH, the cells, the surface tables and the frame buffers).
    [[nodiscard]] std::size_t ExtraBytes() const noexcept;

private:
    struct Impl;
    std::unique_ptr<Impl> impl_;
};

} // namespace nosp::features
