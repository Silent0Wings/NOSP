#pragma once
// Directional Scene Buckets (idea 34), Stage 1 Item 6: model input contract, frozen v1.
//
// Layout (35 dims): global 7 | per-face 22 | face one-hot 6.
//   global : log10 tris, log10 instances, AABB extents / max extent (3), PCA lambda2/lambda1, lambda3/lambda1
//   face   : centroid histogram along face axis (8), probe hit fraction (1), mean/std first-hit depth (2),
//            depth-complexity histogram (4), projected AABB area ratio (1), camera-facing normal share (1),
//            5 reserved = 0
//   onehot : face id (6)
// FlatBVH -> CountedTree exporter (Item 6 confirmation): spatial::ExportFlatBvh in
// nosp/spatial/StructureExporters.hpp exists, so no local ToCountedTree adapter is needed.
#include "nosp/dsb/DirectionalBuildParams.hpp"
#include "nosp/dsb/DsbScene.hpp"
#include "nosp/dsb/FaceWorkload.hpp"
#include "nosp/spatial/TraversalKernel.hpp"

#include <array>
#include <cstdint>
#include <string>

namespace nosp::dsb {

inline constexpr std::uint32_t kDescriptorGlobalDims = 7;
inline constexpr std::uint32_t kDescriptorFaceDims = 22;
inline constexpr std::uint32_t kDescriptorFaceReserved = 5;
inline constexpr std::uint32_t kDescriptorProbeGrid = 16;
static_assert(kDescriptorGlobalDims + kDescriptorFaceDims + kFaceCount == kDescriptorV1Dims,
              "descriptor slices must sum to kDescriptorV1Dims");

using SceneDescriptor = std::array<float, kDescriptorV1Dims>;

/// Descriptor of (scene, face); `staticTree` is the BuildDefaultSAH tree over scene.tris (probe rays).
/// False + err on a failed probe/invalid scene. No labels are read.
[[nodiscard]] bool ComputeSceneDescriptor(const DsbScene& scene, const spatial::FlatBVH& staticTree,
                                          std::uint8_t face, SceneDescriptor& out, std::string& err);

} // namespace nosp::dsb
