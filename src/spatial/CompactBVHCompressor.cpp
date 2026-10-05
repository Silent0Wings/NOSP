#include "nosp/spatial/CompactBVHCompressor.hpp"

#include <algorithm>

namespace nosp::spatial {

// ============================================================================
// CompressFlatBVH
// ============================================================================

/// Compress a FlatBVH into a CompactBVH.
///
/// Performs conservative quantization: decoded AABBs fully contain original AABBs.
/// Validates input before mutating output.
///
/// @post On success: out.domain is the union AABB of all input node boxes,
///       out.nodes contains quantized representations of all input nodes
/// @post On EmptyTree: out.nodes is cleared, out.domain is untouched
/// @post On NonFiniteBounds: out.nodes is cleared, out.domain is untouched
/// @post On IndexOverflow: out.nodes is cleared, out.domain is untouched
/// @post On LeafCountOverflow: out.nodes is cleared, out.domain is untouched
CompressStatus CompressFlatBVH(const FlatBVH& in, CompactBVH& out) {
    // Validation: empty tree
    if (in.nodes.empty()) {
        out.nodes.clear();
        return CompressStatus::EmptyTree;
    }

    // Validation: check for non-finite bounds in any node
    for (const BvhNode& node : in.nodes) {
        if (HasNonFiniteBounds(node.box)) {
            out.nodes.clear();
            return CompressStatus::NonFiniteBounds;
        }
    }

    // Compute domain as union AABB over ALL input node boxes
    Vector3 domainMin = in.nodes[0].box.min;
    Vector3 domainMax = in.nodes[0].box.max;

    for (const BvhNode& node : in.nodes) {
        domainMin.x = std::min(domainMin.x, node.box.min.x);
        domainMin.y = std::min(domainMin.y, node.box.min.y);
        domainMin.z = std::min(domainMin.z, node.box.min.z);

        domainMax.x = std::max(domainMax.x, node.box.max.x);
        domainMax.y = std::max(domainMax.y, node.box.max.y);
        domainMax.z = std::max(domainMax.z, node.box.max.z);
    }

    const Vector3 domainExtent = {
        domainMax.x - domainMin.x,
        domainMax.y - domainMin.y,
        domainMax.z - domainMin.z
    };

    // Reserve output nodes once at the start
    out.nodes.reserve(in.nodes.size());
    out.nodes.clear();

    // Encode each node
    for (const BvhNode& node : in.nodes) {
        QuantizedAABB16 qnode;

        // Quantize the AABB
        qnode.minQ[0] = QuantizeMin(node.box.min.x, domainMin.x, domainExtent.x);
        qnode.minQ[1] = QuantizeMin(node.box.min.y, domainMin.y, domainExtent.y);
        qnode.minQ[2] = QuantizeMin(node.box.min.z, domainMin.z, domainExtent.z);

        qnode.maxQ[0] = QuantizeMax(node.box.max.x, domainMin.x, domainExtent.x);
        qnode.maxQ[1] = QuantizeMax(node.box.max.y, domainMin.y, domainExtent.y);
        qnode.maxQ[2] = QuantizeMax(node.box.max.z, domainMin.z, domainExtent.z);

        // Pack payload
        if (node.count > 0) {
            // Leaf node
            // Check overflow: count > 255 or firstPrim >= 1u<<21
            if (node.count > 255 || node.leftOrFirst >= (1u << 21)) {
                out.nodes.clear();
                return CompressStatus::LeafCountOverflow;
            }
            qnode.payload = PackLeafPayload(
                node.axis,
                static_cast<std::uint16_t>(node.count),
                node.leftOrFirst
            );
        } else {
            // Internal node
            // Check overflow: leftOrFirst >= 1u<<29
            if (node.leftOrFirst >= (1u << 29)) {
                out.nodes.clear();
                return CompressStatus::IndexOverflow;
            }
            qnode.payload = PackInternalPayload(node.axis, node.leftOrFirst);
        }

        out.nodes.push_back(qnode);
    }

    // Commit the domain only after every node has been validated and packed,
    // so the documented failure guarantee (out.domain untouched) holds for
    // every non-Ok status, including both overflow statuses.
    out.domain = {domainMin, domainExtent};

    return CompressStatus::Ok;
}

// ============================================================================
// DecodeNode
// ============================================================================

/// Decode a single node from CompactBVH.
///
/// Zero heap allocations. Conservative: decoded box contains original box.
///
/// @pre i < in.nodes.size()
void DecodeNode(const CompactBVH& in, std::size_t i, DecodedNode& out) {
    const QuantizedAABB16& qnode = in.nodes[i];
    const QuantizationDomain& domain = in.domain;

    // Decode the AABB
    BoundingBox box;
    box.min.x = DecodeCoordinate(qnode.minQ[0], domain.min.x, domain.extent.x);
    box.min.y = DecodeCoordinate(qnode.minQ[1], domain.min.y, domain.extent.y);
    box.min.z = DecodeCoordinate(qnode.minQ[2], domain.min.z, domain.extent.z);

    box.max.x = DecodeCoordinate(qnode.maxQ[0], domain.min.x, domain.extent.x);
    box.max.y = DecodeCoordinate(qnode.maxQ[1], domain.min.y, domain.extent.y);
    box.max.z = DecodeCoordinate(qnode.maxQ[2], domain.min.z, domain.extent.z);

    // Extract payload info
    const std::uint32_t payload = qnode.payload;
    const bool isLeaf = IsLeafPayload(payload);

    out.box = box;
    out.axis = ExtractAxisFromPayload(payload);

    if (isLeaf) {
        out.leftOrFirst = ExtractFirstPrimFromPayload(payload);
        out.count = ExtractCountFromPayload(payload);
    } else {
        out.leftOrFirst = ExtractLeftIndexFromPayload(payload);
        out.count = 0;
    }
}

// ============================================================================
// DecodeNodes
// ============================================================================

/// Decode multiple nodes from CompactBVH.
///
/// Zero heap allocations. Decodes nodes[0, out.size()).
///
/// @pre out.size() <= in.nodes.size()
void DecodeNodes(const CompactBVH& in, std::span<DecodedNode> out) {
    for (std::size_t i = 0; i < out.size(); ++i) {
        DecodeNode(in, i, out[i]);
    }
}

} // namespace nosp::spatial
