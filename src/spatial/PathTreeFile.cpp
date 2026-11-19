#include "nosp/spatial/PathTreeFile.hpp"

#include "nosp/math/Crc32.hpp"

#include <bit>
#include <cstring>
#include <fstream>
#include <limits>
#include <utility>

namespace nosp::spatial {

namespace {

constexpr char kMagic[8] = {'N', 'O', 'S', 'P', 'P', 'T', '\0', '\0'};
constexpr std::size_t kNodeBytes = 32;
constexpr std::size_t kCrcBytes = 4;

void PutU16(std::byte* p, std::uint16_t v) noexcept {
    p[0] = static_cast<std::byte>(v & 0xFFu);
    p[1] = static_cast<std::byte>((v >> 8) & 0xFFu);
}

void PutU32(std::byte* p, std::uint32_t v) noexcept {
    for (std::size_t i = 0; i < 4; ++i) p[i] = static_cast<std::byte>((v >> (8 * i)) & 0xFFu);
}

void PutF32(std::byte* p, float v) noexcept { PutU32(p, std::bit_cast<std::uint32_t>(v)); }

std::uint16_t GetU16(const std::byte* p) noexcept {
    return static_cast<std::uint16_t>(std::to_integer<std::uint32_t>(p[0]) |
                                      (std::to_integer<std::uint32_t>(p[1]) << 8));
}

std::uint32_t GetU32(const std::byte* p) noexcept {
    std::uint32_t v = 0;
    for (std::size_t i = 0; i < 4; ++i) v |= std::to_integer<std::uint32_t>(p[i]) << (8 * i);
    return v;
}

float GetF32(const std::byte* p) noexcept { return std::bit_cast<float>(GetU32(p)); }

bool IsZero(const std::byte* p, std::size_t n) noexcept {
    for (std::size_t i = 0; i < n; ++i) {
        if (p[i] != std::byte{0}) return false;
    }
    return true;
}

} // namespace

std::size_t PathTreeFileSize(const FlatBVH& tree) noexcept {
    return kPathTreeHeaderBytes + kNodeBytes * tree.nodes.size() + sizeof(std::uint32_t) * tree.primIndices.size() +
           kCrcBytes;
}

std::vector<std::byte> EncodePathTree(const PathTreeProvenance& prov, const FlatBVH& tree) {
    if (tree.nodes.empty() || tree.nodes.size() > std::numeric_limits<std::uint32_t>::max() ||
        tree.primIndices.size() > std::numeric_limits<std::uint32_t>::max()) {
        return {};
    }
    std::vector<std::byte> out(PathTreeFileSize(tree), std::byte{0});
    std::byte* b = out.data();

    std::memcpy(b, kMagic, sizeof(kMagic));
    PutU32(b + 8, kPathTreeVersion);
    PutU32(b + 12, static_cast<std::uint32_t>(tree.nodes.size()));
    PutU32(b + 16, static_cast<std::uint32_t>(tree.primIndices.size()));
    // offset 20: reserved, already zero
    std::memcpy(b + 24, prov.meshSha256.data(), 32);
    std::memcpy(b + 56, prov.poseSha256.data(), 32);
    std::memcpy(b + 88, prov.trainRayFp.data(), 32);
    PutF32(b + 120, prov.alpha);
    PutU32(b + 124, prov.kMin);
    PutU16(b + 128, prov.leafSizeCold);
    PutU16(b + 130, prov.leafSize);
    PutU16(b + 132, prov.binCount);
    PutU16(b + 134, prov.maxDepth);
    PutF32(b + 136, prov.traversalCost);
    PutF32(b + 140, prov.intersectionCost);
    PutU32(b + 144, prov.gridResolution);
    PutU32(b + 148, prov.frameCount);

    std::byte* n = b + kPathTreeHeaderBytes;
    for (const BvhNode& node : tree.nodes) {
        PutF32(n + 0, node.box.min.x);
        PutF32(n + 4, node.box.min.y);
        PutF32(n + 8, node.box.min.z);
        PutF32(n + 12, node.box.max.x);
        PutF32(n + 16, node.box.max.y);
        PutF32(n + 20, node.box.max.z);
        PutU32(n + 24, node.leftOrFirst);
        PutU16(n + 28, node.count);
        n[30] = static_cast<std::byte>(node.axis);
        n[31] = std::byte{0};
        n += kNodeBytes;
    }
    for (const std::uint32_t idx : tree.primIndices) {
        PutU32(n, idx);
        n += sizeof(std::uint32_t);
    }

    const std::size_t payload = out.size() - kCrcBytes;
    PutU32(b + payload, nosp::math::Crc32(std::span<const std::byte>(b, payload)));
    return out;
}

bool DecodePathTree(std::span<const std::byte> bytes, PathTreeProvenance& prov, FlatBVH& tree, std::string& err) {
    if (bytes.size() < kPathTreeHeaderBytes + kCrcBytes) {
        err = "path tree: truncated header";
        return false;
    }
    const std::byte* b = bytes.data();
    if (std::memcmp(b, kMagic, sizeof(kMagic)) != 0) {
        err = "path tree: bad magic";
        return false;
    }
    if (GetU32(b + 8) != kPathTreeVersion) {
        err = "path tree: unsupported version";
        return false;
    }
    const std::uint32_t nodeCount = GetU32(b + 12);
    const std::uint32_t primCount = GetU32(b + 16);
    if (!IsZero(b + 20, 4)) {
        err = "path tree: reserved header field is not zero";
        return false;
    }
    const std::uint64_t expected = kPathTreeHeaderBytes + std::uint64_t{kNodeBytes} * nodeCount +
                                   std::uint64_t{sizeof(std::uint32_t)} * primCount + kCrcBytes;
    if (expected != bytes.size()) {
        err = "path tree: size does not match the node and primitive counts";
        return false;
    }
    const std::size_t payload = bytes.size() - kCrcBytes;
    if (GetU32(b + payload) != nosp::math::Crc32(bytes.first(payload))) {
        err = "path tree: CRC mismatch";
        return false;
    }
    if (nodeCount == 0) {
        err = "path tree: no nodes";
        return false;
    }

    PathTreeProvenance p;
    std::memcpy(p.meshSha256.data(), b + 24, 32);
    std::memcpy(p.poseSha256.data(), b + 56, 32);
    std::memcpy(p.trainRayFp.data(), b + 88, 32);
    p.alpha = GetF32(b + 120);
    p.kMin = GetU32(b + 124);
    p.leafSizeCold = GetU16(b + 128);
    p.leafSize = GetU16(b + 130);
    p.binCount = GetU16(b + 132);
    p.maxDepth = GetU16(b + 134);
    p.traversalCost = GetF32(b + 136);
    p.intersectionCost = GetF32(b + 140);
    p.gridResolution = GetU32(b + 144);
    p.frameCount = GetU32(b + 148);

    FlatBVH t;
    t.nodes.resize(nodeCount);
    t.primIndices.resize(primCount);
    const std::byte* n = b + kPathTreeHeaderBytes;
    for (std::uint32_t i = 0; i < nodeCount; ++i, n += kNodeBytes) {
        BvhNode& node = t.nodes[i];
        node.box.min = Vector3{ GetF32(n + 0), GetF32(n + 4), GetF32(n + 8) };
        node.box.max = Vector3{ GetF32(n + 12), GetF32(n + 16), GetF32(n + 20) };
        node.leftOrFirst = GetU32(n + 24);
        node.count = GetU16(n + 28);
        node.axis = std::to_integer<std::uint8_t>(n[30]);
        node.pad = 0;
        if (n[31] != std::byte{0}) {
            err = "path tree: node pad byte is not zero";
            return false;
        }
        if (node.count > 0) {
            // Leaf: primitive range must lie inside the primitive array.
            if (std::uint64_t{node.leftOrFirst} + node.count > primCount) {
                err = "path tree: leaf range outside the primitive array";
                return false;
            }
        } else {
            // Internal: preorder children at leftOrFirst and leftOrFirst + 1, both after i.
            if (node.leftOrFirst <= i || std::uint64_t{node.leftOrFirst} + 1 >= nodeCount) {
                err = "path tree: child index outside the node array";
                return false;
            }
        }
    }
    for (std::uint32_t i = 0; i < primCount; ++i, n += sizeof(std::uint32_t)) {
        t.primIndices[i] = GetU32(n);
    }

    prov = p;
    tree = std::move(t);
    err.clear();
    return true;
}

bool SavePathTree(const std::filesystem::path& file, const PathTreeProvenance& prov, const FlatBVH& tree,
                  std::string& err) {
    const std::vector<std::byte> bytes = EncodePathTree(prov, tree);
    if (bytes.empty()) {
        err = "path tree: empty or oversized tree, nothing written";
        return false;
    }
    std::ofstream out(file, std::ios::binary | std::ios::trunc);
    if (!out) {
        err = "path tree: cannot open " + file.string() + " for writing";
        return false;
    }
    out.write(reinterpret_cast<const char*>(bytes.data()), static_cast<std::streamsize>(bytes.size()));
    out.close();
    if (!out) {
        err = "path tree: write failed for " + file.string();
        return false;
    }
    return true;
}

bool LoadPathTree(const std::filesystem::path& file, PathTreeProvenance& prov, FlatBVH& tree, std::string& err) {
    std::ifstream in(file, std::ios::binary | std::ios::ate);
    if (!in) {
        err = "path tree: cannot open " + file.string();
        return false;
    }
    const std::streamsize size = in.tellg();
    if (size <= 0) {
        err = "path tree: empty file " + file.string();
        return false;
    }
    in.seekg(0, std::ios::beg);
    std::vector<std::byte> bytes(static_cast<std::size_t>(size));
    in.read(reinterpret_cast<char*>(bytes.data()), size);
    if (!in) {
        err = "path tree: read failed for " + file.string();
        return false;
    }
    return DecodePathTree(bytes, prov, tree, err);
}

} // namespace nosp::spatial
