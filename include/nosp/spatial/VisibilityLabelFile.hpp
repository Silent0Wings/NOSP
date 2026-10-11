#pragma once

// VisibilityLabelFile — `.nospvis` v1: per-view, per-unit visibility labels.
// Contract owner: plan_svm_curved_occlusion_split.md Stage 1 Item 2.
// Python mirror: tools/training/svm_surface_dataset.py (byte-for-byte).
//
// LAYOUT (little-endian, no padding between fields):
//   header   (kHeaderBytes = 192)
//     char[8]  magic "NOSPVIS1"
//     u32      version (1)
//     u32      unitKind (0 = triangle, 1 = cluster)
//     u32      unitCount U
//     u32      viewCount V
//     u32      resolution R (ID buffer)
//     u32      trianglesPerCluster (0 for triangle units)
//     u32      meshTriangleCount
//     f32[3]   frame centre c      (field normalisation, x~ = (x - c) / R_b)
//     f32      frame radius R_b
//     f32      fovyDeg, nearDist, farDist
//     u64      seed (orbit relax seed)
//     char[64] mesh SHA-256 hex (zero-padded when unknown)
//     u32      payloadCrc32 (zlib.crc32 over every byte after the header)
//     pad to 192 bytes with zeros
//   unit block
//     f32[U][3] unit points (world-space centroids)
//     f32[U]    unit areas (world-space; a cluster's is the sum of its triangles)
//   V records (kRecordFixedBytes + 5U bytes each)
//     f32[7]   pose [p_x, p_y, p_z, q_w, q_x, q_y, q_z] (q per the provenance convention)
//     f32[3]   unit view forward (eye -> target)
//     u32      viewIndex
//     u32      reserved (0)
//     u64      coveredPixels
//     u32[U]   pixels per unit
//     u8[U]    flags per unit: bit0 frustum survivor, bit1 front-facing
//
// Identity (tool, mesh path, orbit settings) goes in the standard provenance
// sidecar `<file>.provenance.json` (DatasetProvenance v3, tool
// "nosp_svm_surface"). The `vis_labels` kind and the raster settings live in
// this header, so the v3 key set is unchanged. That is a deviation from plan
// §Target Files, which listed a DatasetProvenance edit.

#include "nosp/Core.hpp"
#include "nosp/spatial/NearFarSplitScore.hpp" // TriangleViewStats

#include <array>
#include <cstdint>
#include <filesystem>
#include <span>
#include <string>
#include <vector>

namespace nosp::spatial {

enum class VisUnitKind : std::uint32_t { Triangle = 0, Cluster = 1 };

inline constexpr std::uint8_t kVisFlagFrustum = 0x1;
inline constexpr std::uint8_t kVisFlagFrontFacing = 0x2;

struct VisLabelHeader {
    static constexpr std::uint32_t kVersion = 1;
    static constexpr std::size_t kHeaderBytes = 192;
    static constexpr std::size_t kRecordFixedBytes = 7 * 4 + 3 * 4 + 4 + 4 + 8; // 56

    VisUnitKind unitKind = VisUnitKind::Triangle;
    std::uint32_t unitCount = 0;
    std::uint32_t viewCount = 0;
    std::uint32_t resolution = 0;
    std::uint32_t trianglesPerCluster = 0;
    std::uint32_t meshTriangleCount = 0;
    Vector3 frameCenter{ 0.0f, 0.0f, 0.0f };
    float frameRadius = 1.0f;
    float fovyDeg = 45.0f;
    float nearDist = 0.0f;
    float farDist = 0.0f;
    std::uint64_t seed = 0;
    std::string meshSha256;        ///< up to 64 hex chars
    std::uint32_t payloadCrc32 = 0; ///< filled by Write, checked by Read
};

struct VisLabelView {
    std::array<float, 7> pose{};
    Vector3 forward{ 0.0f, 0.0f, -1.0f };
    std::uint32_t viewIndex = 0;
    std::uint64_t coveredPixels = 0;
    std::vector<std::uint32_t> pixels; ///< unitCount entries
    std::vector<std::uint8_t> flags;   ///< unitCount entries
};

struct VisLabelData {
    VisLabelHeader header;
    std::vector<Vector3> unitPoints;
    std::vector<float> unitAreas;
    std::vector<VisLabelView> views;

    [[nodiscard]] Vector3 Eye(std::size_t view) const noexcept {
        const auto& p = views[view].pose;
        return { p[0], p[1], p[2] };
    }
};

class VisibilityLabelFile {
public:
    /// Writes header + payload (CRC computed here). Returns false with `err` set.
    [[nodiscard]] static bool Write(const std::filesystem::path& path, const VisLabelData& data,
                                    std::string* err = nullptr);

    /// Reads and validates magic, version, exact size and CRC.
    [[nodiscard]] static bool Read(const std::filesystem::path& path, VisLabelData& out,
                                   std::string* err = nullptr);

    /// Per-unit stats of one view (centroidDepth from the record's eye and
    /// forward). `out` must be unitCount long. Zero allocation.
    static void ToStats(const VisLabelData& data, std::size_t view,
                        std::span<TriangleViewStats> out) noexcept;
};

} // namespace nosp::spatial
