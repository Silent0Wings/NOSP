#pragma once

// Per-segment candidate trees and the N x N cross-cost matrix
// (plan_path_segment_swap_scheduler.md Stage 1 Item 2, Stage 2 Item 1).
//   U_i     = PathWeightedBuilder(M, rays of segment i, alpha)
//   c[i, s] = sum_{f in S_s} CompositeTraversalCost(TraceRaySet(U_i, rays_f), ct, ci)
// computed per frame and summed in frame order (fixed-order reduction), so the
// matrix is identical for any thread count.
//
// .nospscm layout (little-endian):
//   0    char[8]  magic "NOSPSCM\0"
//   8    u32      version = 1
//   12   u32      N
//   16   f64      ct
//   24   f64      ci
//   32   u8[144]  SwapProvenance block
//   176  f64[N*N] c, row-major [tree i][segment s]
//   end  u32      CRC32 (FlatBvhCrc32) over bytes [0, end)

#include "nosp/spatial/PathRaySet.hpp"
#include "nosp/spatial/PathSegmentation.hpp"
#include "nosp/spatial/PathWeightedBuilder.hpp"
#include "nosp/spatial/SwapProvenance.hpp"

#include <cstdint>
#include <filesystem>
#include <span>
#include <string>
#include <vector>

namespace nosp::spatial {

struct SegmentCostConfig {
    PathBuildConfig build{};
    double ct = 1.0;
    double ci = 1.2;
};

/// Per-frame composite cost of one tree over a ray set: out[f] for f in
/// [0, rays.FrameCount()). `out` must have FrameCount() entries; `hits` is
/// scratch with RaysPerFrame() entries. Allocation-free.
void PerFrameCost(const FlatBVH& tree, std::span<const Triangle> tris, const PathRaySet& rays,
                  double ct, double ci, std::span<RayHit> hits, std::span<double> out) noexcept;

class SegmentCostMatrix {
public:
    /// Builds U_0..U_{N-1} on the segments' Train rays and fills c. `threads`
    /// >= 1 (rows are independent; each worker owns its arena). `prov` is copied
    /// into the matrix (the caller fills mesh/pose/segmentation/ray fingerprints).
    /// False with `err` when rays.FrameCount() != seg.FrameCount() or a build fails.
    [[nodiscard]] static bool Compute(std::span<const Triangle> tris, const PathRaySet& rays,
                                      const PathSegmentation& seg, const SegmentCostConfig& cfg,
                                      const SwapProvenance& prov, std::uint32_t threads,
                                      SegmentCostMatrix& out, std::string& err);

    [[nodiscard]] double Cost(std::uint32_t tree, std::uint32_t segment) const noexcept {
        return c_[std::size_t(tree) * n_ + segment];
    }
    [[nodiscard]] std::uint32_t Size() const noexcept { return n_; }
    [[nodiscard]] std::span<const double> Data() const noexcept { return c_; }
    [[nodiscard]] const SwapProvenance& Provenance() const noexcept { return prov_; }
    [[nodiscard]] double Ct() const noexcept { return ct_; }
    [[nodiscard]] double Ci() const noexcept { return ci_; }

    [[nodiscard]] bool Save(const std::filesystem::path& file, std::string& err) const;
    /// False on bad magic / version / size / CRC.
    [[nodiscard]] static bool Load(const std::filesystem::path& file, SegmentCostMatrix& out, std::string& err);

    /// For tests and Load: adopt an explicit matrix (size must be n * n).
    [[nodiscard]] static bool FromData(std::uint32_t n, std::span<const double> c, double ct, double ci,
                                       const SwapProvenance& prov, SegmentCostMatrix& out);

private:
    std::vector<double> c_;
    std::uint32_t n_ = 0;
    double ct_ = 1.0, ci_ = 1.2;
    SwapProvenance prov_{};
};

} // namespace nosp::spatial
