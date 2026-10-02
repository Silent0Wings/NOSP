#pragma once

#include "nosp/Core.hpp" // BoundingBox / Vector3 (raylib PODs via raylib.h)

#include <cstddef>
#include <cstdint>
#include <limits>
#include <span>
#include <vector>

namespace nosp::spatial {

/// Binned surface-area-heuristic (SAH) split evaluator.
///
/// For each axis 0..2 the primitive centroids are bucketed into K uniform
/// bins spanning the centroid range [lo, hi] on that axis, then a
/// front-to-back / back-to-front sweep scores each of the K-1 bin boundaries
/// with the standard SAH cost
///
///     cost = Ct + Ci * (SA_left * N_left + SA_right * N_right) / SA_parent
///
/// and the cheapest (axis, boundary) pair is returned. The whole sweep is
/// O(N) per axis with NO sorting of all centroids, and the Scratch overload
/// performs ZERO heap allocation inside Evaluate (Scratch::Resize may
/// allocate; Evaluate only writes into the reserved storage).
///
/// Child AABBs are the exact union of the full boxes whose centroids fall in
/// the left / right bin ranges — the same boxes a real BVH builder would
/// emit — so the returned surface areas are true SAH areas, not bin
/// approximations of them.
class BinnedSAHSplitter {
public:
    /// One evaluated candidate split. \p plane is a world-space coordinate on
    /// \p axis; a default-constructed / rejected result is invalid.
    struct Candidate {
        int axis = -1;              ///< 0=X, 1=Y, 2=Z, -1 = no valid split
        float plane = 0.0f;         ///< world-space split coordinate on that axis
        std::size_t leftCount = 0;  ///< primitives whose centroid lands left of the plane
        std::size_t rightCount = 0; ///< primitives whose centroid lands right of the plane
        float leftArea = 0.0f;      ///< surface area of the left child AABB
        float rightArea = 0.0f;     ///< surface area of the right child AABB
        float cost = std::numeric_limits<float>::infinity(); ///< SAH cost (inf = none)

        [[nodiscard]] bool valid() const noexcept { return axis >= 0; }
    };

    /// Evaluator configuration. \p binCount is clamped to [2, 256]; \p Ct and
    /// \p Ci follow the SAH cost model above (Ci is the per-primitive
    /// intersection cost, Ct the per-node traversal cost).
    struct Config {
        std::uint32_t binCount = 16;        ///< number of uniform bins per axis
        std::size_t leafSize = 8;           ///< stop subdividing at or below this count
        float traversalCost = 1.0f;         ///< Ct
        float intersectionCost = 1.2f;      ///< Ci
    };

    /// Caller-owned per-axis bin storage. Resize() allocates as needed;
    /// Evaluate() only writes into it, never reallocates. The three buffers
    /// are indexed [axis * K + bin] (counts / bins) and [bin] (suffixArea).
    struct Scratch {
        /// Size every buffer for \p binCount bins (clamped to [2, 256] so the
        /// sizing always matches the clamp Evaluate applies to Config::binCount).
        void Resize(std::uint32_t binCount);

        std::vector<std::uint32_t> counts; ///< 3 * K per-bin primitive counts
        std::vector<BoundingBox> bins;      ///< 3 * K per-bin tight AABBs
        std::vector<float> suffixArea;      ///< K suffix areas, reused across axes
    };

    /// Convenience overload: allocates a fresh Scratch (allowed), then runs
    /// the zero-allocation sweep. Prefer the Scratch overload on hot paths.
    [[nodiscard]] static Candidate Evaluate(std::span<const BoundingBox> boxes,
                                            const Config& cfg);

    /// Zero-allocation overload. \p scratch must have been Resize()d for at
    /// least the clamped bin count (a mismatch is a caller bug and yields an
    /// invalid Candidate rather than an out-of-bounds access).
    [[nodiscard]] static Candidate Evaluate(std::span<const BoundingBox> boxes,
                                            const Config& cfg, Scratch& scratch);
};

} // namespace nosp::spatial
