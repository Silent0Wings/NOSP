// Tests for nosp::spatial Compact BVH Node Compressor
// Plan: .ignore/implementation/plan_compact_bvh_compressor.md Stage 3

#include "nosp/spatial/CompactBVHCompressor.hpp"

#include <cmath>
#include <cstdio>
#include <cstring>
#include <vector>

using nosp::spatial::BvhNode;
using nosp::spatial::CompactBVH;
using nosp::spatial::CompressFlatBVH;
using nosp::spatial::CompressStatus;
using nosp::spatial::DecodedNode;
using nosp::spatial::DecodeNode;
using nosp::spatial::DecodeNodes;
using nosp::spatial::FlatBVH;
using nosp::spatial::QuantizedAABB16;

namespace {

int g_failures = 0;
int g_checks = 0;

#define CHECK(cond)                                                                  \
    do {                                                                             \
        ++g_checks;                                                                  \
        if (!(cond)) {                                                               \
            ++g_failures;                                                            \
            std::fprintf(stderr, "FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond);     \
        }                                                                            \
    } while (0)

// Allocation counter pattern from test_dynamic_partition_controller.cpp lines 64-95
static std::size_t g_allocCount = 0;

} // namespace

// Replaceable allocation functions must be declared at global scope; both GCC
// and MSVC reject them inside an anonymous namespace. The counter above has
// internal linkage and is still visible to these definitions.
void* operator new(std::size_t n) {
    ++g_allocCount;
    if (void* p = std::malloc(n ? n : 1)) return p;
    throw std::bad_alloc();
}
void* operator new[](std::size_t n) {
    ++g_allocCount;
    if (void* p = std::malloc(n ? n : 1)) return p;
    throw std::bad_alloc();
}
void* operator new(std::size_t n, std::align_val_t) {
    ++g_allocCount;
    if (void* p = std::malloc(n ? n : 1)) return p;
    throw std::bad_alloc();
}
void* operator new[](std::size_t n, std::align_val_t) {
    ++g_allocCount;
    if (void* p = std::malloc(n ? n : 1)) return p;
    throw std::bad_alloc();
}
void operator delete(void* p) noexcept { std::free(p); }
void operator delete(void* p, std::size_t) noexcept { std::free(p); }
void operator delete[](void* p) noexcept { std::free(p); }
void operator delete[](void* p, std::size_t) noexcept { std::free(p); }
void operator delete(void* p, std::align_val_t) noexcept { std::free(p); }
void operator delete[](void* p, std::align_val_t) noexcept { std::free(p); }
void operator delete(void* p, std::size_t, std::align_val_t) noexcept { std::free(p); }

// ============================================================================
// Static Assertion Tests
// ============================================================================

void TestStaticAssertions() {
    // Size and alignment of QuantizedAABB16
    static_assert(sizeof(QuantizedAABB16) == 16, "QuantizedAABB16 must be exactly 16 bytes");
    static_assert(alignof(QuantizedAABB16) == 16, "QuantizedAABB16 must be 16-byte aligned");
    static_assert(4 * sizeof(QuantizedAABB16) == 64, "4 QuantizedAABB16 must fit in 64 bytes");
    CHECK(true); // compile-time assertions passed

    // Payload bit budget static asserts (from header)
    static_assert(nosp::spatial::kPayloadIsLeafBit == 31, "isLeaf must be bit 31");
    static_assert(nosp::spatial::kPayloadAxisShift == 29, "axis must be bits 30-29");
    static_assert(nosp::spatial::kPayloadInternalLeftMask == 0x1FFFFFFFu, "internal left index must be 29 bits");
    static_assert(nosp::spatial::kPayloadLeafCountMask == (0xFFu << 21), "leaf count must be bits 28-21 (8 bits)");
    static_assert(nosp::spatial::kPayloadLeafFirstPrimMask == 0x1FFFFFu, "leaf firstPrim must be bits 20-0 (21 bits)");
    CHECK(true);
}

// ============================================================================
// Runtime Alignment Tests
// ============================================================================

void TestRuntimeAlignment() {
    CompactBVH cbvh;
    cbvh.nodes.resize(4);

    // Check that nodes.data() is 16-byte aligned
    const uintptr_t addr = reinterpret_cast<uintptr_t>(cbvh.nodes.data());
    CHECK((addr % 16) == 0);

    // Verify 4 nodes = 64 bytes
    CHECK(4 * sizeof(QuantizedAABB16) == 64);
}

// ============================================================================
// Quantization Round-Trip Tests
// ============================================================================

void TestQuantizationRoundTrip() {
    // Test with a simple AABB
    {
        FlatBVH in;
        BvhNode node;
        node.box.min = { -1.0f, -2.0f, -3.0f };
        node.box.max = { 1.0f, 2.0f, 3.0f };
        node.leftOrFirst = 0;
        node.count = 0;
        node.axis = 0;
        in.nodes.push_back(node);

        CompactBVH out;
        const CompressStatus status = CompressFlatBVH(in, out);
        CHECK(status == CompressStatus::Ok);

        DecodedNode decoded;
        DecodeNode(out, 0, decoded);

        // Conservative containment: decoded box must contain original
        CHECK(decoded.box.min.x <= node.box.min.x);
        CHECK(decoded.box.min.y <= node.box.min.y);
        CHECK(decoded.box.min.z <= node.box.min.z);
        CHECK(decoded.box.max.x >= node.box.max.x);
        CHECK(decoded.box.max.y >= node.box.max.y);
        CHECK(decoded.box.max.z >= node.box.max.z);

        // Error bound check
        const float epsilon = 1e-6f;
        const float extentX = out.domain.extent.x;
        const float extentY = out.domain.extent.y;
        const float extentZ = out.domain.extent.z;
        CHECK(std::abs(decoded.box.min.x - node.box.min.x) <= extentX / 65535.0f + epsilon);
        CHECK(std::abs(decoded.box.min.y - node.box.min.y) <= extentY / 65535.0f + epsilon);
        CHECK(std::abs(decoded.box.min.z - node.box.min.z) <= extentZ / 65535.0f + epsilon);
        CHECK(std::abs(decoded.box.max.x - node.box.max.x) <= extentX / 65535.0f + epsilon);
        CHECK(std::abs(decoded.box.max.y - node.box.max.y) <= extentY / 65535.0f + epsilon);
        CHECK(std::abs(decoded.box.max.z - node.box.max.z) <= extentZ / 65535.0f + epsilon);
    }

    // Test with negative coordinates
    {
        FlatBVH in;
        BvhNode node;
        node.box.min = { -10.0f, -20.0f, -30.0f };
        node.box.max = { -5.0f, -10.0f, -15.0f };
        node.leftOrFirst = 0;
        node.count = 0;
        node.axis = 1;
        in.nodes.push_back(node);

        CompactBVH out;
        const CompressStatus status = CompressFlatBVH(in, out);
        CHECK(status == CompressStatus::Ok);

        DecodedNode decoded;
        DecodeNode(out, 0, decoded);

        CHECK(decoded.box.min.x <= node.box.min.x);
        CHECK(decoded.box.min.y <= node.box.min.y);
        CHECK(decoded.box.min.z <= node.box.min.z);
        CHECK(decoded.box.max.x >= node.box.max.x);
        CHECK(decoded.box.max.y >= node.box.max.y);
        CHECK(decoded.box.max.z >= node.box.max.z);
    }

    // Test with domain boundary coordinates
    {
        FlatBVH in;
        BvhNode node;
        node.box.min = { 0.0f, 0.0f, 0.0f };
        node.box.max = { 1.0f, 1.0f, 1.0f };
        node.leftOrFirst = 0;
        node.count = 0;
        node.axis = 2;
        in.nodes.push_back(node);

        CompactBVH out;
        const CompressStatus status = CompressFlatBVH(in, out);
        CHECK(status == CompressStatus::Ok);

        DecodedNode decoded;
        DecodeNode(out, 0, decoded);

        CHECK(decoded.box.min.x <= node.box.min.x);
        CHECK(decoded.box.min.y <= node.box.min.y);
        CHECK(decoded.box.min.z <= node.box.min.z);
        CHECK(decoded.box.max.x >= node.box.max.x);
        CHECK(decoded.box.max.y >= node.box.max.y);
        CHECK(decoded.box.max.z >= node.box.max.z);
    }

    // Test with degenerate axis (zero extent)
    {
        FlatBVH in;
        BvhNode node;
        // Zero extent on Z axis
        node.box.min = { 0.0f, 0.0f, 5.0f };
        node.box.max = { 1.0f, 1.0f, 5.0f };
        node.leftOrFirst = 0;
        node.count = 0;
        node.axis = 0;
        in.nodes.push_back(node);

        CompactBVH out;
        const CompressStatus status = CompressFlatBVH(in, out);
        CHECK(status == CompressStatus::Ok);

        DecodedNode decoded;
        DecodeNode(out, 0, decoded);

        // On degenerate Z axis, decoded should equal domain min
        CHECK(decoded.box.min.z == out.domain.min.z);
        CHECK(decoded.box.max.z == out.domain.min.z);

        // Non-degenerate axes should still contain
        CHECK(decoded.box.min.x <= node.box.min.x);
        CHECK(decoded.box.max.x >= node.box.max.x);
        CHECK(decoded.box.min.y <= node.box.min.y);
        CHECK(decoded.box.max.y >= node.box.max.y);
    }
}

// ============================================================================
// Full-Tree Compression Tests
// ============================================================================

void TestFullTreeCompression() {
    // Hand-build a small FlatBVH with at least 5 nodes, mix of internal + leaf
    // At least 5 nodes, axis 0/1/2 on BOTH internal and leaf nodes
    FlatBVH in;

    // Root node (internal, axis=0)
    BvhNode root;
    root.box.min = { -10.0f, -10.0f, -10.0f };
    root.box.max = { 10.0f, 10.0f, 10.0f };
    root.leftOrFirst = 1; // left child index
    root.count = 0;
    root.axis = 0;
    in.nodes.push_back(root);

    // Left internal node (axis=1)
    BvhNode leftInternal;
    leftInternal.box.min = { -10.0f, -10.0f, -10.0f };
    leftInternal.box.max = { 0.0f, 10.0f, 10.0f };
    leftInternal.leftOrFirst = 2; // left child index
    leftInternal.count = 0;
    leftInternal.axis = 1;
    in.nodes.push_back(leftInternal);

    // Left-left leaf (axis=2)
    BvhNode leftLeftLeaf;
    leftLeftLeaf.box.min = { -10.0f, -10.0f, -10.0f };
    leftLeftLeaf.box.max = { -5.0f, 0.0f, 0.0f };
    leftLeftLeaf.leftOrFirst = 0; // first prim index
    leftLeftLeaf.count = 2; // 2 primitives
    leftLeftLeaf.axis = 2;
    in.nodes.push_back(leftLeftLeaf);

    // Left-right leaf (axis=0)
    BvhNode leftRightLeaf;
    leftRightLeaf.box.min = { -5.0f, 0.0f, 0.0f };
    leftRightLeaf.box.max = { 0.0f, 10.0f, 10.0f };
    leftRightLeaf.leftOrFirst = 2; // first prim index
    leftRightLeaf.count = 2; // 2 primitives
    leftRightLeaf.axis = 0;
    in.nodes.push_back(leftRightLeaf);

    // Right internal node (axis=2)
    BvhNode rightInternal;
    rightInternal.box.min = { 0.0f, -10.0f, -10.0f };
    rightInternal.box.max = { 10.0f, 10.0f, 10.0f };
    rightInternal.leftOrFirst = 5; // left child index
    rightInternal.count = 0;
    rightInternal.axis = 2;
    in.nodes.push_back(rightInternal);

    // Prim indices
    in.primIndices = { 0, 1, 2, 3, 4, 5 };

    CompactBVH out;
    const CompressStatus status = CompressFlatBVH(in, out);
    CHECK(status == CompressStatus::Ok);

    // Verify all nodes decoded correctly
    for (std::size_t i = 0; i < in.nodes.size(); ++i) {
        DecodedNode decoded;
        DecodeNode(out, i, decoded);

        const BvhNode& original = in.nodes[i];

        // Topology preservation: leftOrFirst and count must match
        CHECK(decoded.leftOrFirst == original.leftOrFirst);
        CHECK(decoded.count == original.count);

        // Axis must be preserved bit-exact
        CHECK(decoded.axis == original.axis);

        // Conservative containment: decoded box must contain original
        CHECK(decoded.box.min.x <= original.box.min.x);
        CHECK(decoded.box.min.y <= original.box.min.y);
        CHECK(decoded.box.min.z <= original.box.min.z);
        CHECK(decoded.box.max.x >= original.box.max.x);
        CHECK(decoded.box.max.y >= original.box.max.y);
        CHECK(decoded.box.max.z >= original.box.max.z);

        // Within quantization error
        const float epsilon = 1e-6f;
        CHECK(std::abs(decoded.box.min.x - original.box.min.x) <= out.domain.extent.x / 65535.0f + epsilon);
        CHECK(std::abs(decoded.box.min.y - original.box.min.y) <= out.domain.extent.y / 65535.0f + epsilon);
        CHECK(std::abs(decoded.box.min.z - original.box.min.z) <= out.domain.extent.z / 65535.0f + epsilon);
        CHECK(std::abs(decoded.box.max.x - original.box.max.x) <= out.domain.extent.x / 65535.0f + epsilon);
        CHECK(std::abs(decoded.box.max.y - original.box.max.y) <= out.domain.extent.y / 65535.0f + epsilon);
        CHECK(std::abs(decoded.box.max.z - original.box.max.z) <= out.domain.extent.z / 65535.0f + epsilon);
    }

    // Test DecodeNodes (batch)
    std::vector<DecodedNode> decodedAll(in.nodes.size());
    DecodeNodes(out, decodedAll);

    for (std::size_t i = 0; i < in.nodes.size(); ++i) {
        const BvhNode& original = in.nodes[i];
        const DecodedNode& decoded = decodedAll[i];

        CHECK(decoded.leftOrFirst == original.leftOrFirst);
        CHECK(decoded.count == original.count);
        CHECK(decoded.axis == original.axis);
    }
}

// ============================================================================
// Determinism Test
// ============================================================================

void TestDeterminism() {
    FlatBVH in;

    BvhNode root;
    root.box.min = { -5.0f, -5.0f, -5.0f };
    root.box.max = { 5.0f, 5.0f, 5.0f };
    root.leftOrFirst = 1;
    root.count = 0;
    root.axis = 0;
    in.nodes.push_back(root);

    BvhNode left;
    left.box.min = { -5.0f, -5.0f, -5.0f };
    left.box.max = { 0.0f, 5.0f, 5.0f };
    left.leftOrFirst = 0;
    left.count = 1;
    left.axis = 1;
    in.nodes.push_back(left);

    in.primIndices = { 0 };

    CompactBVH out1, out2;
    const CompressStatus status1 = CompressFlatBVH(in, out1);
    const CompressStatus status2 = CompressFlatBVH(in, out2);

    CHECK(status1 == CompressStatus::Ok);
    CHECK(status2 == CompressStatus::Ok);

    // Byte-identical output
    CHECK(out1.domain.min.x == out2.domain.min.x);
    CHECK(out1.domain.min.y == out2.domain.min.y);
    CHECK(out1.domain.min.z == out2.domain.min.z);
    CHECK(out1.domain.extent.x == out2.domain.extent.x);
    CHECK(out1.domain.extent.y == out2.domain.extent.y);
    CHECK(out1.domain.extent.z == out2.domain.extent.z);

    CHECK(out1.nodes.size() == out2.nodes.size());
    CHECK(std::memcmp(out1.nodes.data(), out2.nodes.data(),
                      out1.nodes.size() * sizeof(QuantizedAABB16)) == 0);
}

// ============================================================================
// Edge Case Tests
// ============================================================================

void TestEdgeCases() {
    // Empty tree
    {
        FlatBVH in;
        CompactBVH out;
        out.domain.min = { 7.0f, 7.0f, 7.0f }; // sentinel: @post says out.domain is untouched on failure
        out.nodes.push_back({}); // non-empty to start

        const CompressStatus status = CompressFlatBVH(in, out);
        CHECK(status == CompressStatus::EmptyTree);
        CHECK(out.nodes.empty()); // @post: out.nodes is cleared
        CHECK(out.domain.min.x == 7.0f && out.domain.min.y == 7.0f); // @post: out.domain is untouched
    }

    // NaN in bounds
    {
        FlatBVH in;
        BvhNode node;
        node.box.min = { std::nanf(""), 0.0f, 0.0f };
        node.box.max = { 1.0f, 1.0f, 1.0f };
        node.leftOrFirst = 0;
        node.count = 0;
        node.axis = 0;
        in.nodes.push_back(node);

        CompactBVH out;
        out.domain.min = { 7.0f, 7.0f, 7.0f }; // sentinel: @post says out.domain is untouched on failure
        out.nodes.push_back({});

        const CompressStatus status = CompressFlatBVH(in, out);
        CHECK(status == CompressStatus::NonFiniteBounds);
        CHECK(out.nodes.empty()); // @post: out.nodes is cleared
        CHECK(out.domain.min.x == 7.0f && out.domain.min.y == 7.0f); // @post: out.domain is untouched
    }

    // +Inf in bounds
    {
        FlatBVH in;
        BvhNode node;
        node.box.min = { 0.0f, 0.0f, 0.0f };
        node.box.max = { std::numeric_limits<float>::infinity(), 1.0f, 1.0f };
        node.leftOrFirst = 0;
        node.count = 0;
        node.axis = 0;
        in.nodes.push_back(node);

        CompactBVH out;
        out.domain.min = { 7.0f, 7.0f, 7.0f }; // sentinel: @post says out.domain is untouched on failure
        out.nodes.push_back({});

        const CompressStatus status = CompressFlatBVH(in, out);
        CHECK(status == CompressStatus::NonFiniteBounds);
        CHECK(out.nodes.empty()); // @post: out.nodes is cleared
        CHECK(out.domain.min.x == 7.0f && out.domain.min.y == 7.0f); // @post: out.domain is untouched
    }

    // -Inf in bounds
    {
        FlatBVH in;
        BvhNode node;
        node.box.min = { -std::numeric_limits<float>::infinity(), 0.0f, 0.0f };
        node.box.max = { 1.0f, 1.0f, 1.0f };
        node.leftOrFirst = 0;
        node.count = 0;
        node.axis = 0;
        in.nodes.push_back(node);

        CompactBVH out;
        out.domain.min = { 7.0f, 7.0f, 7.0f }; // sentinel: @post says out.domain is untouched on failure
        out.nodes.push_back({});

        const CompressStatus status = CompressFlatBVH(in, out);
        CHECK(status == CompressStatus::NonFiniteBounds);
        CHECK(out.nodes.empty()); // @post: out.nodes is cleared
        CHECK(out.domain.min.x == 7.0f && out.domain.min.y == 7.0f); // @post: out.domain is untouched
    }

    // Index overflow: internal node with leftOrFirst = (1u << 29)
    {
        FlatBVH in;
        BvhNode node;
        node.box.min = { 0.0f, 0.0f, 0.0f };
        node.box.max = { 1.0f, 1.0f, 1.0f };
        node.leftOrFirst = (1u << 29); // exactly at overflow boundary
        node.count = 0;
        node.axis = 0;
        in.nodes.push_back(node);

        CompactBVH out;
        out.domain.min = { 7.0f, 7.0f, 7.0f }; // sentinel: @post says out.domain is untouched on failure
        out.nodes.push_back({});

        const CompressStatus status = CompressFlatBVH(in, out);
        CHECK(status == CompressStatus::IndexOverflow);
        CHECK(out.nodes.empty()); // @post: out.nodes is cleared
        CHECK(out.domain.min.x == 7.0f && out.domain.min.y == 7.0f); // @post: out.domain is untouched
    }

    // Leaf count overflow: count = 256 (exceeds 8-bit budget of 255)
    {
        FlatBVH in;
        BvhNode node;
        node.box.min = { 0.0f, 0.0f, 0.0f };
        node.box.max = { 1.0f, 1.0f, 1.0f };
        node.leftOrFirst = 0;
        node.count = 256; // exceeds 255
        node.axis = 0;
        in.nodes.push_back(node);

        CompactBVH out;
        out.domain.min = { 7.0f, 7.0f, 7.0f }; // sentinel: @post says out.domain is untouched on failure
        out.nodes.push_back({});

        const CompressStatus status = CompressFlatBVH(in, out);
        CHECK(status == CompressStatus::LeafCountOverflow);
        CHECK(out.nodes.empty()); // @post: out.nodes is cleared
        CHECK(out.domain.min.x == 7.0f && out.domain.min.y == 7.0f); // @post: out.domain is untouched
    }

    // Leaf firstPrim overflow: firstPrim = (1u << 21)
    {
        FlatBVH in;
        BvhNode node;
        node.box.min = { 0.0f, 0.0f, 0.0f };
        node.box.max = { 1.0f, 1.0f, 1.0f };
        node.leftOrFirst = (1u << 21); // exactly at overflow boundary
        node.count = 1;
        node.axis = 0;
        in.nodes.push_back(node);

        CompactBVH out;
        out.domain.min = { 7.0f, 7.0f, 7.0f }; // sentinel: @post says out.domain is untouched on failure
        out.nodes.push_back({});

        const CompressStatus status = CompressFlatBVH(in, out);
        CHECK(status == CompressStatus::LeafCountOverflow);
        CHECK(out.nodes.empty()); // @post: out.nodes is cleared
        CHECK(out.domain.min.x == 7.0f && out.domain.min.y == 7.0f); // @post: out.domain is untouched
    }
}

// ============================================================================
// Zero-Allocation Decode Test
// ============================================================================

void TestZeroAllocationDecode() {
    // Build a small tree
    FlatBVH in;
    BvhNode root;
    root.box.min = { -5.0f, -5.0f, -5.0f };
    root.box.max = { 5.0f, 5.0f, 5.0f };
    root.leftOrFirst = 1;
    root.count = 0;
    root.axis = 0;
    in.nodes.push_back(root);

    BvhNode left;
    left.box.min = { -5.0f, -5.0f, -5.0f };
    left.box.max = { 0.0f, 5.0f, 5.0f };
    left.leftOrFirst = 0;
    left.count = 1;
    left.axis = 1;
    in.nodes.push_back(left);

    in.primIndices = { 0 };

    CompactBVH out;
    const CompressStatus status = CompressFlatBVH(in, out);
    CHECK(status == CompressStatus::Ok);

    // Warm up: run decode once to trigger any one-time allocations
    {
        DecodedNode decoded;
        DecodeNode(out, 0, decoded);
        DecodeNode(out, 1, decoded);
    }

    // Allocate the decode buffer BEFORE the measured window: the contract is
    // that the decode functions never allocate, not that callers may skip the
    // allocation of their own output buffer.
    std::vector<DecodedNode> decodedNodes(out.nodes.size());

    // Reset counter
    g_allocCount = 0;

    // Run decode loop
    DecodeNodes(out, decodedNodes);

    // Check zero allocations
    CHECK(g_allocCount == 0);

    // Also test single decode
    g_allocCount = 0;
    DecodedNode single;
    DecodeNode(out, 0, single);
    DecodeNode(out, 1, single);
    CHECK(g_allocCount == 0);
}

// ============================================================================
// Size Acceptance Test
// ============================================================================

void TestSizeAcceptance() {
    // Build a tree with several nodes
    FlatBVH in;
    for (int i = 0; i < 10; ++i) {
        BvhNode node;
        node.box.min = { static_cast<float>(i), static_cast<float>(i), static_cast<float>(i) };
        node.box.max = { static_cast<float>(i + 1), static_cast<float>(i + 1), static_cast<float>(i + 1) };
        node.leftOrFirst = static_cast<std::uint32_t>(i + 1);
        node.count = (i % 2 == 0) ? 0 : 1; // mix of internal and leaf
        node.axis = static_cast<std::uint8_t>(i % 3);
        in.nodes.push_back(node);
    }
    in.primIndices = { 0, 1, 2, 3, 4 };

    CompactBVH out;
    const CompressStatus status = CompressFlatBVH(in, out);
    CHECK(status == CompressStatus::Ok);

    // CompactBVH nodes bytes <= 50% of FlatBVH nodes bytes
    const std::size_t flatBytes = in.nodes.size() * sizeof(BvhNode);
    const std::size_t compactBytes = out.nodes.size() * sizeof(QuantizedAABB16);

    CHECK(compactBytes <= flatBytes / 2);
}

// ============================================================================
// Main
// ============================================================================

int main() {
    TestStaticAssertions();
    TestRuntimeAlignment();
    TestQuantizationRoundTrip();
    TestFullTreeCompression();
    TestDeterminism();
    TestEdgeCases();
    TestZeroAllocationDecode();
    TestSizeAcceptance();

    if (g_failures == 0) {
        std::printf("PASS: %d checks\n", g_checks);
        return 0;
    }
    std::fprintf(stderr, "FAILED: %d of %d checks\n", g_failures, g_checks);
    return 1;
}
