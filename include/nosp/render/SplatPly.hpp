#pragma once

// INRIA 3DGS `.ply` loader (backlog entry `gaussian-splat-view-culling`, plan
// .ignore/implementation/plan_gaussian_splat_view_culling.md Stage 4 Item 1).
//
// Field semantics adapted from the MIT-licensed
// maya-gaussian-splatting-viewport-plugin (src/PlyLoader.cpp, (c) 2026 chordee)
// and cross-checked against splatview (viewer/dataset.cc, MIT). The parser is
// our own and adds no dependency (tinyply is not used).
//
// Accepted layout ONLY: "ply" / "format binary_little_endian 1.0" with a single
// `vertex` element whose properties are all `float` (or `float32`). Anything else
// is refused with a named error.
//   x, y, z           -> mean
//   rot_0..3          -> quaternion, w FIRST in the file; normalised; non-finite
//                        or length < 1e-8 -> identity, counted in repairedQuats
//   scale_0..2        -> exp(.)
//   opacity           -> 1 / (1 + exp(-x))
//   f_dc_0..2         -> clamp(0.5 + kShC0 * f_dc, 0, 1)
//   f_rest_*          -> 45 / 24 / 9 coefficients = SH degree 3 / 2 / 1, stored
//                        channel-major in the file (all R, then G, then B) and
//                        reordered here to interleaved per-basis RGB.

#include "nosp/render/SplatCloud.hpp"

#include <cstddef>
#include <cstdint>
#include <string>
#include <string_view>
#include <vector>

namespace nosp::render {

inline constexpr double kShC0 = 0.28209479177387814;

struct SplatLoadResult {
    SplatCloud cloud;          ///< Covariances and bounds computed
    int shDegree = 0;          ///< 0..3
    /// Per splat, (shCoeffsPerChannel) bases x RGB interleaved:
    /// shRest[(i * nb + k) * 3 + c], nb = 3 / 8 / 15 for degree 1 / 2 / 3.
    std::vector<float> shRest;
    std::size_t repairedQuats = 0;
    std::size_t bytesPerSplat = 0; ///< In-memory footprint per splat (floats stored * 4)
    std::string error;         ///< Empty on success
    [[nodiscard]] bool Ok() const noexcept { return error.empty(); }
};

/// Parse an in-memory PLY file.
[[nodiscard]] SplatLoadResult ParseSplatPly(std::string_view bytes);

/// Read \p path and parse it. A missing file is an error result, never a throw.
[[nodiscard]] SplatLoadResult LoadSplatPly(const std::string& path);

} // namespace nosp::render
