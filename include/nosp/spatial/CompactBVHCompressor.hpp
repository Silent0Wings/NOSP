#pragma once

#include "nosp/Core.hpp"
#include "nosp/spatial/TraversalKernel.hpp"

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <span>
#include <vector>

namespace nosp::spatial {

/// Quantized AABB using 16 bits per coordinate (min/max for each axis).
/// Exactly 4 of these fit in a 64-byte cache line.
struct alignas(16) QuantizedAABB16 {
    std::uint16_t minQ[3]; ///< Quantized minimum coordinates (x, y, z)
    std::uint16_t maxQ[3]; ///< Quantized maximum coordinates (x, y, z)
    std::uint32_t payload;  ///< Packed node metadata (type, axis, indices)
};

static_assert(sizeof(QuantizedAABB16) == 16, "QuantizedAABB16 must be exactly 16 bytes.");
static_assert(alignof(QuantizedAABB16) == 16, "QuantizedAABB16 must be 16-byte aligned.");
static_assert(4 * sizeof(QuantizedAABB16) == 64, "4 QuantizedAABB16 must fit in 64 bytes.");

/// Global quantization domain for conservative AABB encoding.
/// All coordinates are quantized relative to this domain.
struct QuantizationDomain {
    Vector3 min;     ///< Domain minimum (world space)
    Vector3 extent;  ///< Domain extent = max - min (world space)
};

/// Compact BVH: quantized node array with global domain.
/// Node size reduced from 32 bytes (BvhNode) to 16 bytes (QuantizedAABB16).
struct CompactBVH {
    QuantizationDomain domain;           ///< Global quantization domain
    std::vector<QuantizedAABB16> nodes;   ///< Compressed node array
};

/// Compression result status codes.
enum class CompressStatus : std::uint8_t {
    Ok,                    ///< Compression succeeded
    EmptyTree,            ///< Input BVH has no nodes
    NonFiniteBounds,      ///< Input contains NaN or Inf in bounds
    IndexOverflow,        ///< Node index exceeds 29-bit budget
    LeafCountOverflow,    ///< Leaf count or prim index exceeds budget
};

/// Decoded node representation matching BvhNode layout for traversal.
/// Used as output from DecodeNode/DecodeNodes.
struct DecodedNode {
    BoundingBox box;       ///< Decoded (conservative) AABB
    std::uint32_t leftOrFirst;  ///< Left child index or first primitive
    std::uint16_t count;       ///< Primitive count (0 for internal)
    std::uint8_t axis;         ///< Split axis
};

// ============================================================================
// Payload bit layout constants
// ============================================================================

/// Bit 31: isLeaf flag (1 = leaf, 0 = internal)
inline constexpr std::uint32_t kPayloadIsLeafBit = 31u;
inline constexpr std::uint32_t kPayloadIsLeafMask = 1u << kPayloadIsLeafBit;

/// Bits 30-29: axis (0-2 for valid axes, 3 for N/A)
inline constexpr std::uint32_t kPayloadAxisShift = 29u;
inline constexpr std::uint32_t kPayloadAxisMask = 0x3u << kPayloadAxisShift;

/// For internal nodes (bit31 = 0): bits 28-0 = left child preorder index (29 bits)
inline constexpr std::uint32_t kPayloadInternalLeftMask = 0x1FFFFFFFu; // 29 bits

/// For leaf nodes (bit31 = 1):
///   Bits 28-21: count (8 bits, max 255)
///   Bits 20-0: firstPrim (21 bits, max 2^21-1)
inline constexpr std::uint32_t kPayloadLeafCountShift = 21u;
inline constexpr std::uint32_t kPayloadLeafCountMask = 0xFFu << kPayloadLeafCountShift;
inline constexpr std::uint32_t kPayloadLeafFirstPrimMask = 0x1FFFFFu; // 21 bits

// Verify bit budgets sum correctly
static_assert(kPayloadIsLeafBit == 31, "isLeaf must be bit 31");
static_assert(kPayloadAxisShift == 29 && (kPayloadAxisMask == (0x3u << 29)), "axis must be bits 30-29");
static_assert(kPayloadInternalLeftMask == 0x1FFFFFFFu, "internal left index must be 29 bits");
static_assert(kPayloadLeafCountMask == (0xFFu << 21), "leaf count must be bits 28-21 (8 bits)");
static_assert(kPayloadLeafFirstPrimMask == 0x1FFFFFu, "leaf firstPrim must be bits 20-0 (21 bits)");

// ============================================================================
// Inline helper functions
// ============================================================================

/// Clamp a value to [0, 65535] and cast to uint16_t.
/// Used for quantized coordinate clamping.
[[nodiscard]] inline constexpr std::uint16_t ClampToUint16(int v) noexcept {
    return static_cast<std::uint16_t>((v < 0) ? 0 : ((v > 65535) ? 65535 : v));
}

/// Quantize a coordinate for box minimum (uses floor).
/// @param v         The coordinate value to quantize
/// @param domainMin The minimum of the quantization domain on this axis
/// @param extent    The extent of the quantization domain on this axis
/// @return          Quantized value in [0, 65535]
[[nodiscard]] inline std::uint16_t QuantizeMin(float v, float domainMin, float extent) noexcept {
    if (extent == 0.0f) {
        return 0;
    }
    const float u = (v - domainMin) / extent;
    const float q = u * 65535.0f;
    return ClampToUint16(static_cast<int>(std::floor(q)));
}

/// Quantize a coordinate for box maximum (uses ceil).
/// @param v         The coordinate value to quantize
/// @param domainMin The minimum of the quantization domain on this axis
/// @param extent    The extent of the quantization domain on this axis
/// @return          Quantized value in [0, 65535]
[[nodiscard]] inline std::uint16_t QuantizeMax(float v, float domainMin, float extent) noexcept {
    if (extent == 0.0f) {
        return 0;
    }
    const float u = (v - domainMin) / extent;
    const float q = u * 65535.0f;
    return ClampToUint16(static_cast<int>(std::ceil(q)));
}

/// Decode a quantized coordinate to world space.
/// Uses plain decode for BOTH minQ and maxQ: decoded = min + (q / 65535.0f) * extent
///
/// @param q         The quantized value
/// @param domainMin The minimum of the quantization domain on this axis
/// @param extent    The extent of the quantization domain on this axis
/// @return          Decoded coordinate in world space
[[nodiscard]] inline float DecodeCoordinate(std::uint16_t q, float domainMin, float extent) noexcept {
    if (extent == 0.0f) {
        return domainMin;
    }
    return domainMin + (static_cast<float>(q) / 65535.0f) * extent;
}

/// Pack payload for an internal node.
///
/// @param axis          Split axis (0-2)
/// @param leftIndex     Left child preorder index
/// @return              Packed payload value
[[nodiscard]] inline constexpr std::uint32_t PackInternalPayload(std::uint8_t axis, std::uint32_t leftIndex) noexcept {
    // Clamp axis to 0-3 (3 means N/A, but internal nodes should have 0-2)
    const std::uint32_t clampedAxis = (axis > 2) ? 3u : static_cast<std::uint32_t>(axis);
    return (0u << kPayloadIsLeafBit) |
           (clampedAxis << kPayloadAxisShift) |
           (leftIndex & kPayloadInternalLeftMask);
}

/// Pack payload for a leaf node.
///
/// @param axis          Split axis from original BvhNode (0-2, clamped to 3 if > 2)
/// @param count         Number of primitives in this leaf (max 255)
/// @param firstPrim     First primitive index (max 2^21-1)
/// @return              Packed payload value
[[nodiscard]] inline constexpr std::uint32_t PackLeafPayload(std::uint8_t axis, std::uint16_t count, std::uint32_t firstPrim) noexcept {
    const std::uint32_t clampedAxis = (axis > 2) ? 3u : static_cast<std::uint32_t>(axis);
    return (1u << kPayloadIsLeafBit) |
           (clampedAxis << kPayloadAxisShift) |
           ((static_cast<std::uint32_t>(count) & 0xFFu) << kPayloadLeafCountShift) |
           (firstPrim & kPayloadLeafFirstPrimMask);
}

/// Check if a payload represents a leaf node.
/// @param payload The packed payload value
/// @return        true if leaf, false if internal
[[nodiscard]] inline constexpr bool IsLeafPayload(std::uint32_t payload) noexcept {
    return (payload & kPayloadIsLeafMask) != 0;
}

/// Extract axis from payload (valid for both leaf and internal).
/// @param payload The packed payload value
/// @return        The axis value (0-3)
[[nodiscard]] inline constexpr std::uint8_t ExtractAxisFromPayload(std::uint32_t payload) noexcept {
    return static_cast<std::uint8_t>((payload & kPayloadAxisMask) >> kPayloadAxisShift);
}

/// Extract left child index from internal node payload.
/// @param payload The packed payload value (must be internal node)
/// @return        Left child preorder index
[[nodiscard]] inline constexpr std::uint32_t ExtractLeftIndexFromPayload(std::uint32_t payload) noexcept {
    return payload & kPayloadInternalLeftMask;
}

/// Extract primitive count from leaf node payload.
/// @param payload The packed payload value (must be leaf node)
/// @return        Primitive count (0-255)
[[nodiscard]] inline constexpr std::uint16_t ExtractCountFromPayload(std::uint32_t payload) noexcept {
    return static_cast<std::uint16_t>((payload & kPayloadLeafCountMask) >> kPayloadLeafCountShift);
}

/// Extract first primitive index from leaf node payload.
/// @param payload The packed payload value (must be leaf node)
/// @return        First primitive index
[[nodiscard]] inline constexpr std::uint32_t ExtractFirstPrimFromPayload(std::uint32_t payload) noexcept {
    return payload & kPayloadLeafFirstPrimMask;
}

/// Check if a BoundingBox contains any non-finite values (NaN or Inf).
/// @param box The bounding box to check
/// @return    true if any coordinate is NaN or Inf, false otherwise
[[nodiscard]] inline bool HasNonFiniteBounds(const BoundingBox& box) noexcept {
    // Check min coordinates
    if (!std::isfinite(box.min.x) || !std::isfinite(box.min.y) || !std::isfinite(box.min.z)) {
        return true;
    }
    // Check max coordinates
    if (!std::isfinite(box.max.x) || !std::isfinite(box.max.y) || !std::isfinite(box.max.z)) {
        return true;
    }
    return false;
}

// ============================================================================
// Public API
// ============================================================================

/// Compress a FlatBVH into a CompactBVH.
///
/// Performs conservative quantization: decoded AABBs fully contain original AABBs.
/// Validates input before mutating output.
///
/// @param in  The input FlatBVH to compress
/// @param out The output CompactBVH (cleared on failure, populated on success)
/// @return    Compression status
///
/// @post On success: out.domain is the union AABB of all input node boxes,
///       out.nodes contains quantized representations of all input nodes
/// @post On EmptyTree: out.nodes is cleared, out.domain is untouched
/// @post On NonFiniteBounds: out.nodes is cleared, out.domain is untouched
/// @post On IndexOverflow: out.nodes is cleared, out.domain is untouched
/// @post On LeafCountOverflow: out.nodes is cleared, out.domain is untouched
CompressStatus CompressFlatBVH(const FlatBVH& in, CompactBVH& out);

/// Decode a single node from CompactBVH.
///
/// Zero heap allocations. Conservative: decoded box contains original box.
///
/// @param in   The CompactBVH containing the node
/// @param i    Index of the node to decode (must be < in.nodes.size())
/// @param out  Output DecodedNode
///
/// @pre i < in.nodes.size()
void DecodeNode(const CompactBVH& in, std::size_t i, DecodedNode& out);

/// Decode multiple nodes from CompactBVH.
///
/// Zero heap allocations. Decodes nodes[0, out.size()).
///
/// @param in   The CompactBVH containing the nodes
/// @param out  Output span of DecodedNode (must have size <= in.nodes.size())
///
/// @pre out.size() <= in.nodes.size()
void DecodeNodes(const CompactBVH& in, std::span<DecodedNode> out);

} // namespace nosp::spatial
