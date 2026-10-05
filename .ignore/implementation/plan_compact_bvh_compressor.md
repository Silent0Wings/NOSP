# Compact BVH Node Compressor - Implementation Plan
> **Component:** compact-bvh-compressor
> **Status:** 🟢 Completed (Stages 1–3 done; ctest 22/22 green, new suite PASS: 158 checks)
> **Todo Reference:** `.ignore/todo/todo.md`, `.ignore/todo/todo_spatial_splitting.md`
> **Target Files:** `include/nosp/spatial/CompactBVHCompressor.hpp`, `src/spatial/CompactBVHCompressor.cpp`, `tests/spatial/test_compact_bvh_compressor.cpp`, `CMakeLists.txt`

---

## 1. Component Overview

The Compact BVH Node Compressor reduces the memory footprint of `FlatBVH` node arrays from 32 bytes per node to 16 bytes per node, enabling exactly 4 nodes to fit in a 64-byte L2 cache line. This improves traversal performance by reducing L2 cache miss latency during ray traversal.

**Key Design Principle:** The compression must be **conservative** — decoded AABBs must fully contain the original AABBs to ensure traversal never misses valid intersections.

---

## 2. Architectural Contracts & Mathematical Formulations

### 2.1 Data Structures

#### Quantized AABB Structure
```cpp
struct alignas(16) QuantizedAABB16 {
    std::uint16_t minQ[3];   // Quantized minimum coordinates (x, y, z)
    std::uint16_t maxQ[3];   // Quantized maximum coordinates (x, y, z)
    std::uint32_t payload;    // Packed node metadata
};
```

**Static Assertions:**
```cpp
static_assert(sizeof(QuantizedAABB16) == 16);
static_assert(alignof(QuantizedAABB16) == 16);
static_assert(4 * sizeof(QuantizedAABB16) == 64);  // 4 nodes per cache line
```

#### Quantization Domain
```cpp
struct QuantizationDomain {
    Vector3 min;      // Domain minimum (world space)
    Vector3 extent;   // Domain extent = max - min (world space)
    // Note: extent must be > 0 on all axes; degenerate axes handled specially
};
```

#### Compact BVH Structure
```cpp
struct CompactBVH {
    QuantizationDomain domain;           // Global quantization domain
    std::vector<QuantizedAABB16> nodes;   // Compressed node array
};
```

### 2.2 Quantization Mathematics

**Per-axis quantization formula (conservative):**
```
// Encode: floor for min, ceil for max to guarantee decoded containment
u = (v - domain.min[axis]) / domain.extent[axis]  // normalized [0,1]
minQ[axis] = clamp(floor(u * 65535.0f), 0, 65535)
maxQ[axis] = clamp(ceil(u * 65535.0f), 0, 65535)
```

**Decoding formula:**
```
decoded_min = domain.min[axis] + (minQ[axis] / 65535.0f) * domain.extent[axis]
decoded_max = domain.min[axis] + (maxQ[axis] / 65535.0f) * domain.extent[axis]
```

**Error Bound:**
- Per-axis quantization error: `extent[axis] / 65535` (worst case at domain boundaries)
- Conservative guarantee: `decoded_min <= original.min` and `decoded_max >= original.max` for all valid inputs
- Per-corner error bound: `extent[axis] / 65535` (tight bound, no overflow at maxQ==65535)

**Degenerate Axis Handling:**
- If `domain.extent[axis] == 0`: quantized value is constant (minQ[axis] = maxQ[axis]), zero error
- Implementation: detect degenerate axes and set quantized min/max to same value

### 2.3 Payload Bit Layout

```
Bit 31:     isLeaf flag (1 = leaf, 0 = internal)
Bits 30-29: axis (0-2 for ALL nodes; preserved bit-exact from BvhNode::axis)

For Internal Nodes (bit31 = 0):
  Bits 28-0: left child preorder index (29 bits, max 2^29-1 = 536,870,911 nodes)

For Leaf Nodes (bit31 = 1):
  Bits 28-21: count (8 bits, max 255 primitives per leaf)
  Bits 20-0:  firstPrim index (21 bits, max 2^21-1 = 2,097,151 primitives)
```

**Justification for bit widths:**
- **Internal node index (29 bits):** A BVH with 500M nodes is far beyond any practical scene; 2^29-1 supports trees with ~536M nodes
- **Leaf count (8 bits):** Maximum 255 primitives per leaf. The `SplitConstrainedBuilder` uses `leafSize` parameter; typical values are 2-8. 255 is a safe upper bound that covers any reasonable leaf size. If exceeded, `LeafCountOverflow` status is returned.
- **FirstPrim index (21 bits):** Maximum 2M primitives. For a scene with 2M triangles, this is sufficient. If exceeded, `LeafCountOverflow` status is returned.
- **Axis (2 bits):** BvhNode::axis is 0/1/2 for ALL nodes (internal and leaf). This is preserved bit-exact in the payload, ensuring topology axis equality holds universally.

**Overflow Policy:**
- Explicit status codes: `CompressStatus::IndexOverflow` for node index, `CompressStatus::LeafCountOverflow` for leaf count/prim index
- **Never silent truncation:** If any value exceeds its bit budget, compression fails with appropriate status
- This ensures deterministic, correct behavior rather than subtle bugs from overflow

### 2.4 API Contract

```cpp
namespace nosp::spatial {

enum class CompressStatus : std::uint8_t {
    Ok,                    // Compression succeeded
    EmptyTree,            // Input BVH has no nodes
    NonFiniteBounds,      // Input contains NaN or Inf in bounds
    IndexOverflow,        // Node index exceeds 29-bit budget
    LeafCountOverflow,    // Leaf count or prim index exceeds budget
};

// Decoded node representation for traversal
struct DecodedNode {
    BoundingBox box;       // Decoded (conservative) AABB
    std::uint32_t leftOrFirst;  // Left child index or first primitive
    std::uint16_t count;       // Primitive count (0 for internal)
    std::uint8_t axis;         // Split axis
};

// Compress a FlatBVH into CompactBVH
CompressStatus CompressFlatBVH(const FlatBVH& in, CompactBVH& out);

// Decode a single node (zero-allocation)
void DecodeNode(const CompactBVH& in, std::size_t i, DecodedNode& out);

// Batch decode multiple nodes (zero-allocation)
// Decodes nodes [0, out.size()) from in.nodes; precondition: out.size() <= in.nodes.size()
void DecodeNodes(const CompactBVH& in, std::span<DecodedNode> out);

} // namespace nosp::spatial
```

**Determinism Contract:**
- Identical input `FlatBVH` → byte-identical `CompactBVH` output
- Compression is deterministic: no randomness, no timing-dependent operations

**Allocation Contract:**
- `CompressFlatBVH`: Build-time operation; may allocate output via `resize()`, but must reserve once and avoid per-node reallocations
- `DecodeNode`/`DecodeNodes`: Zero heap allocations; used on traversal paths

---

## 3. Staged Implementation Breakdown

### Stage 1: Architecture & Header Contracts

- [x] **Item 1: Create header file with all type definitions**
  - [x] Define `QuantizedAABB16` struct with `alignas(16)`
  - [x] Define `QuantizationDomain` struct
  - [x] Define `CompactBVH` struct
  - [x] Define `CompressStatus` enum class
  - [x] Define `DecodedNode` struct
  - [x] Add all `static_assert` checks for sizes and alignments
  - [x] Add payload bit manipulation constants (masks, shifts)

- [x] **Item 2: Declare public API functions**
  - [x] `CompressStatus CompressFlatBVH(const FlatBVH& in, CompactBVH& out)`
  - [x] `void DecodeNode(const CompactBVH& in, std::size_t i, DecodedNode& out)`
  - [x] `void DecodeNodes(const CompactBVH& in, std::span<DecodedNode> out)`

- [x] **Item 3: Add inline helper functions in header**
  - [x] Quantization function: `uint16_t QuantizeCoordinate(float v, float domainMin, float domainExtent)`
  - [x] Conservative decode functions for min/max
  - [x] Payload packing/unpacking functions
  - [x] Domain validation function (check for NaN/Inf, compute extent)

- [x] **Item 4: Verify header compiles standalone**
  - [x] Header must compile with `#include "nosp/spatial/CompactBVHCompressor.hpp"`
  - [x] All types must be complete and self-contained
  - [x] No implementation in header (except inline helpers)

### Stage 2: Core Algorithm/Implementation

- [x] **Item 1: Implement domain computation in CompressFlatBVH**
  - [x] Compute global AABB from all node boxes in input FlatBVH
  - [x] Validate: check for empty tree, NaN/Inf in bounds
  - [x] Handle degenerate axes (extent == 0)
  - [x] Store domain in output CompactBVH

- [x] **Item 2: Implement quantization loop**
  - [x] For each node in input FlatBVH:
    - [x] Quantize box.min[3] and box.max[3] using domain
    - [x] Clamp quantized values to [0, 65535]
    - [x] Handle degenerate axes (set minQ == maxQ)
  - [x] Verify conservative property: decoded box contains original box

- [x] **Item 3: Implement payload packing**
  - [x] For each node, determine if leaf (count > 0) or internal (count == 0)
  - [x] For ALL nodes (internal and leaf): preserve axis in bits30-29 (0-2, bit-exact from BvhNode::axis)
  - [x] For internal nodes:
    - [x] Check leftOrFirst < 2^29 (overflow check)
    - [x] Pack: bit31=0, bits30-29=axis, bits28-0=leftOrFirst
  - [x] For leaf nodes:
    - [x] Check count <= 255 (overflow check)
    - [x] Check leftOrFirst (firstPrim) < 2^21 (overflow check)
    - [x] Pack: bit31=1, bits30-29=axis, bits28-21=count, bits20-0=leftOrFirst
  - [x] Return appropriate CompressStatus on overflow

- [x] **Item 4: Implement DecodeNode**
  - [x] Unpack payload to determine node type
  - [x] Decode quantized AABB using conservative formulas
  - [x] For ALL nodes: unpack axis from bits30-29 (preserved bit-exact)
  - [x] For internal: unpack leftOrFirst from bits28-0
  - [x] For leaf: unpack firstPrim from bits20-0 and count from bits28-21
  - [x] Zero heap allocations

- [x] **Item 5: Implement DecodeNodes (batch)**
  - [x] Loop over output span, calling DecodeNode for each
  - [x] Zero heap allocations

- [ ] **Item 6: Add validation utilities** (deferred — outside the frozen API contract; the 50% size-ratio statistic is asserted directly by the Stage 3 acceptance tests instead)
  - [ ] Function to validate CompactBVH integrity (payload consistency, quantization bounds)
  - [ ] Function to compute compression ratio and statistics

### Stage 3: Verification & Benchmarking

- [x] **Item 1: Create test file with CHECK harness**
  - [x] Copy CHECK macro pattern from `test_traversal_kernel.cpp`
  - [x] Implement `main()` with g_checks/g_failures counters

- [x] **Item 2: Static assertion tests**
  - [x] `sizeof(QuantizedAABB16) == 16`
  - [x] `alignof(QuantizedAABB16) == 16`
  - [x] `4 * sizeof(QuantizedAABB16) == 64`
  - [x] Verify payload bit field widths sum correctly

- [x] **Item 3: Runtime alignment check**
  - [x] Verify `nodes.data()` is 16-byte aligned
  - [x] Verify exactly 4 nodes fit in 64 bytes

- [x] **Item 4: Quantization round-trip tests**
  - [x] Test quantization/decode of single AABB
  - [x] Verify conservative containment: decoded box ⊇ original box
  - [x] Verify error bound: per-axis error ≤ extent/65535
  - [x] Test degenerate axis (extent == 0)
  - [x] Test negative coordinates
  - [x] Test coordinates at domain boundaries

- [x] **Item 5: Full-tree compression tests**
  - [x] Compress a small hand-built BVH (from test_traversal_kernel.cpp)
  - [x] Verify topology preservation: leftOrFirst/count match original, axis preserved bit-exact
  - [x] Verify bounds containment: all decoded boxes contain original boxes
  - [x] Verify within quantum: decoded bounds within quantization error

- [x] **Item 6: Determinism test**
  - [x] Compress same input twice
  - [x] Verify byte-identical output (memcmp)

- [x] **Item 7: Edge case tests**
  - [x] Empty tree → CompressStatus::EmptyTree
  - [x] NaN in bounds → CompressStatus::NonFiniteBounds
  - [x] Inf in bounds → CompressStatus::NonFiniteBounds
  - [x] Node index overflow (craft small FlatBVH whose internal node carries leftOrFirst = (1u<<29)) → CompressStatus::IndexOverflow
  - [x] Leaf count overflow (mock leaf with 256 prims) → CompressStatus::LeafCountOverflow
  - [x] Prim index overflow (mock firstPrim >= 2^21) → CompressStatus::LeafCountOverflow

- [x] **Item 8: Zero-allocation decode test**
  - [x] Wrap decode loop with allocation counter
  - [x] Verify zero heap allocations during decode
  - [x] Follow pattern from existing zero-alloc tests if present

- [ ] **Item 9: Integration test** (STRETCH - deferred, not an acceptance gate)
  - [ ] Requires linking additional source files (SplitConstrainedBuilder.cpp, MeshSplitter.cpp, TraversalKernel.cpp) and include directories beyond the test target's current scope

- [x] **Item 10: Acceptance criteria verification**
  - [x] All static assertions pass
  - [x] All CHECK tests pass (g_failures == 0)
  - [x] Compression ratio: output size ≤ 50% of input node array
  - [x] Cache line utilization: exactly 4 nodes per 64-byte line
  - [x] Conservative guarantee: all decoded boxes contain originals

---

## 4. File Touchpoints

| File | Action | Lines/Sections Affected |
|------|--------|------------------------|
| `include/nosp/spatial/CompactBVHCompressor.hpp` | NEW | Entire file |
| `src/spatial/CompactBVHCompressor.cpp` | NEW | Entire file |
| `tests/spatial/test_compact_bvh_compressor.cpp` | NEW | Entire file |
| `CMakeLists.txt` | EDIT | Add test target `nosp_compact_bvh_compressor_tests` (lines ~217-227 pattern) |

**CMakeLists.txt changes:**
```cmake
add_executable(nosp_compact_bvh_compressor_tests
    tests/spatial/test_compact_bvh_compressor.cpp
    src/spatial/CompactBVHCompressor.cpp
)
target_include_directories(nosp_compact_bvh_compressor_tests PRIVATE
    ${CMAKE_CURRENT_SOURCE_DIR}/include
    ${CMAKE_CURRENT_SOURCE_DIR}/external
)
target_link_libraries(nosp_compact_bvh_compressor_tests PRIVATE raylib)
add_test(NAME compact_bvh_compressor COMMAND nosp_compact_bvh_compressor_tests)
```

---

## 5. Risks & Edge Cases

### 5.1 Numerical Risks
- **Quantization precision loss:** 16-bit quantization may cause traversal to visit extra nodes if decoded boxes overlap more than originals. **Mitigation:** Conservative decoding ensures original box is contained, so no misses; extra visits are acceptable if within error budget.
- **Domain computation overflow:** Very large scenes may have extent that causes intermediate calculations to overflow. **Mitigation:** Use double precision for domain computation, validate bounds.
- **NaN/Inf propagation:** Input with NaN or Inf will produce invalid quantized values. **Mitigation:** Explicit validation with NonFiniteBounds status.

### 5.2 Bit Packing Risks
- **Payload overflow:** Large trees may exceed bit budgets. **Mitigation:** Explicit overflow checks with clear status codes; never truncate silently.
- **Bit field alignment:** Incorrect mask/shift values may corrupt adjacent fields. **Mitigation:** Use named constants for all bit operations; add static assertions.

### 5.3 Performance Risks
- **Decode overhead:** Decoding quantized AABBs adds computation to traversal. **Mitigation:** Simple integer operations (multiply, shift) are fast; conservative decode uses only integer arithmetic until final float conversion.
- **Cache line false sharing:** If multiple threads traverse different parts of the tree, cache line sharing could cause contention. **Mitigation:** 64-byte cache lines with 4 nodes each; traversal is read-only, so no write contention.

### 5.4 Integration Risks
- **Builder compatibility:** SplitConstrainedBuilder may produce trees that exceed payload budgets. **Mitigation:** Document maximum supported tree size; add runtime checks.
- **Traversal kernel changes:** Future changes to TraversalKernel may require updates. **Mitigation:** DecodeNode produces DecodedNode which matches BvhNode layout; traversal code can use either.

---

## 6. Acceptance Criteria

### 6.1 Measurable Criteria
1. **Size reduction:** CompactBVH nodes array uses ≤ 50% of the memory of FlatBVH nodes array
2. **Cache line utilization:** Exactly 4 QuantizedAABB16 structures fit in 64 bytes
3. **Conservative guarantee:** For all nodes, decoded AABB fully contains original AABB
4. **Error bound:** Per-axis quantization error ≤ domain.extent[axis] / 65535
5. **Determinism:** Identical input produces byte-identical output
6. **Zero-allocation decode:** DecodeNode and DecodeNodes perform zero heap allocations
7. **Overflow safety:** All overflow conditions return explicit status, never truncate

### 6.2 Test Coverage Criteria
1. All static assertions pass at compile time
2. All CHECK tests pass (g_failures == 0)
3. Edge cases covered: empty tree, NaN/Inf, overflow, degenerate axes, negative coordinates
4. Zero-allocation decode verified with allocation counter

### 6.3 Build Criteria
1. CMake compilation succeeds with 0 warnings
2. New test target `nosp_compact_bvh_compressor_tests` builds and runs
3. `ctest --test-dir build --output-on-failure` passes for new test

---

## 7. Test Matrix

| Test Category | Test Name | Input | Expected Result |
|--------------|-----------|-------|-----------------|
| Static Assertions | SizeCheck | - | sizeof==16, alignof==16, 4*sizeof==64 |
| Static Assertions | PayloadBitWidths | - | Bit field widths sum correctly |
| Quantization | SingleAABBRoundTrip | Single AABB | Decoded ⊇ original, error ≤ extent/65535 |
| Quantization | DegenerateAxis | AABB with zero extent on one axis | minQ == maxQ, zero error |
| Quantization | NegativeCoords | AABB with negative coordinates | Correct quantization/decode |
| Quantization | DomainBoundary | Coordinates at domain min/max | Correct clamping to [0, 65535] |
| Full Tree | TopologyPreservation | Hand-built 3-node BVH | All leftOrFirst/count/axis match |
| Full Tree | BoundsContainment | Hand-built BVH | All decoded boxes ⊇ originals |
| Full Tree | WithinQuantum | Hand-built BVH | Bounds within quantization error |
| Determinism | ByteIdentical | Same input twice | memcmp(output1, output2) == 0 |
| Edge Cases | EmptyTree | Empty FlatBVH | CompressStatus::EmptyTree |
| Edge Cases | NaNBounds | FlatBVH with NaN | CompressStatus::NonFiniteBounds |
| Edge Cases | InfBounds | FlatBVH with Inf | CompressStatus::NonFiniteBounds |
| Edge Cases | IndexOverflow | Small FlatBVH with internal node carrying leftOrFirst = (1u<<29) | CompressStatus::IndexOverflow |
| Edge Cases | LeafCountOverflow | Leaf with 256 prims | CompressStatus::LeafCountOverflow |
| Edge Cases | PrimIndexOverflow | firstPrim >= 2^21 | CompressStatus::LeafCountOverflow |
| Zero Alloc | DecodeAllocationFree | Loop calling DecodeNode | Allocation counter == 0 |

---

## 8. Dependencies

### 8.1 Code Dependencies
- `include/nosp/spatial/TraversalKernel.hpp` - For `BvhNode`, `FlatBVH` types
- `include/nosp/Core.hpp` - For `BoundingBox`, `Vector3`, `Ray` types (from Raylib)
- `external/raylib/src/raylib.h` - For `BoundingBox`, `Vector3`, `Ray` definitions

### 8.2 Feature Dependencies
- `instrumented-traversal-kernel` - Must be completed first; provides `FlatBVH` and `BvhNode` types used as input

### 8.3 Build Dependencies
- Raylib (already integrated via CMakeLists.txt)
- C++20 compiler support (already required)

### 8.4 Test Dependencies
- `src/spatial/TraversalKernel.cpp` - For traversal utilities (if needed for future integration)

---

## 9. Notes

- **Namespace:** All code in `nosp::spatial` namespace
- **C++20 Features:** Use `std::span`, `constexpr`, and other C++20 idioms where appropriate
- **Zero-alloc rule:** Decode must be allocation-free; compress may allocate output
- **No per-frame allocations:** This is a build-time compression, not used in per-frame loops
- **File organization:** Header in `include/nosp/spatial/`, implementation in `src/spatial/`

---

*Plan authored for Task 26: Compact BVH Node Compressor*
