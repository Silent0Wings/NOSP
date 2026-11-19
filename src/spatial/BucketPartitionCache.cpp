#include "nosp/spatial/BucketPartitionCache.hpp"

#include "nosp/math/Crc32.hpp"

#include <cmath>
#include <cstdio>
#include <cstring>
#include <fstream>
#include <limits>
#include <stdexcept>
#include <string>
#include <utility>

namespace nosp::spatial {

namespace {

constexpr std::uint32_t kR = kBucketCubeResolution;
constexpr std::uint32_t kFaceCells = kR * kR;

constexpr char kBktMagic[8] = { 'N', 'O', 'S', 'P', 'B', 'K', 'T', '\0' };
constexpr std::uint32_t kBktVersion = 1;
/// magic + version + meshHash + provenanceHash + center(3 f32) + faces + resolution + count
constexpr std::size_t kBktHeaderBytes = 8 + 4 + 8 + 8 + 12 + 4 + 4 + 4;
constexpr std::size_t kBktPlaneBytes = 16;

template <typename T>
void Put(std::vector<std::uint8_t>& buf, const T& v) {
    const auto* p = reinterpret_cast<const std::uint8_t*>(&v);
    buf.insert(buf.end(), p, p + sizeof(T));
}

template <typename T>
T Get(const std::vector<std::uint8_t>& buf, std::size_t& off) {
    T v;
    std::memcpy(&v, buf.data() + off, sizeof(T));
    off += sizeof(T);
    return v;
}

std::string Hex64(std::uint64_t v) {
    char b[24];
    std::snprintf(b, sizeof b, "%016llx", static_cast<unsigned long long>(v));
    return b;
}

/// Cube-map cell of (face, i, j): i runs along the first in-face axis, j along the second.
constexpr std::uint32_t CellIndex(std::uint32_t face, std::uint32_t i, std::uint32_t j) noexcept {
    return (face * kR + j) * kR + i;
}

} // namespace

Vector3 BucketPartitionCache::CellDirection(std::uint32_t face, std::uint32_t i, std::uint32_t j) noexcept {
    const std::uint32_t a = face / 2u;
    const float sign = (face % 2u) == 0u ? 1.0f : -1.0f;
    const std::uint32_t b = (a + 1u) % 3u;
    const std::uint32_t c = (a + 2u) % 3u;
    const float u = (static_cast<float>(i) + 0.5f) / static_cast<float>(kR) * 2.0f - 1.0f;
    const float v = (static_cast<float>(j) + 0.5f) / static_cast<float>(kR) * 2.0f - 1.0f;
    float comp[3] = { 0.0f, 0.0f, 0.0f };
    comp[a] = sign;
    comp[b] = u;
    comp[c] = v;
    const float len = std::sqrt(comp[0] * comp[0] + comp[1] * comp[1] + comp[2] * comp[2]);
    return Vector3{ comp[0] / len, comp[1] / len, comp[2] / len };
}

std::uint32_t BucketPartitionCache::CellIndexOf(float dx, float dy, float dz) noexcept {
    const float ax = std::fabs(dx);
    const float ay = std::fabs(dy);
    const float az = std::fabs(dz);
    std::uint32_t a = 0;
    if (ax >= ay && ax >= az) {
        a = 0;
    } else if (ay >= az) {
        a = 1;
    } else {
        a = 2;
    }
    const float comp[3] = { dx, dy, dz };
    const float major = comp[a];
    const float denom = std::fabs(major);
    std::uint32_t face = a * 2u + (major < 0.0f ? 1u : 0u);
    float u = 0.0f;
    float v = 0.0f;
    if (denom > 0.0f) {
        u = comp[(a + 1u) % 3u] / denom;
        v = comp[(a + 2u) % 3u] / denom;
    } else {
        face = 0u; // zero offset: centre cell of face 0
    }
    auto toCell = [](float t) {
        const float scaled = (t + 1.0f) * 0.5f * static_cast<float>(kR);
        const float clamped = scaled < 0.0f ? 0.0f : (scaled >= static_cast<float>(kR) ? static_cast<float>(kR - 1u) : scaled);
        return static_cast<std::uint32_t>(clamped);
    };
    const std::uint32_t i = toCell(u);
    const std::uint32_t j = toCell(v);
    return CellIndex(face, i, j);
}

BucketPartitionCache BucketPartitionCache::Build(std::span<const Triangle> tris,
                                                 std::span<const SplitPlane> bucketPlanes,
                                                 std::span<const Vector3> labelPositions,
                                                 std::span<const std::uint8_t> labelBuckets,
                                                 Vector3 center,
                                                 const BucketCacheConfig& config) {
    if (tris.empty()) throw std::invalid_argument("BucketPartitionCache::Build: no triangles");
    if (bucketPlanes.empty() || bucketPlanes.size() > kBucketMaxCount) {
        throw std::invalid_argument("BucketPartitionCache::Build: bucket count must be in [1, " +
                                    std::to_string(kBucketMaxCount) + "]");
    }
    if (labelPositions.empty() || labelPositions.size() != labelBuckets.size()) {
        throw std::invalid_argument("BucketPartitionCache::Build: label positions and buckets must be non-empty and equal in size");
    }
    for (std::size_t l = 0; l < labelBuckets.size(); ++l) {
        if (labelBuckets[l] >= bucketPlanes.size()) {
            throw std::invalid_argument("BucketPartitionCache::Build: label " + std::to_string(l) +
                                        " names bucket " + std::to_string(labelBuckets[l]) + " outside the plane list");
        }
    }

    BucketPartitionCache out;
    out.center_ = center;
    out.config_ = config;
    out.planes_.assign(bucketPlanes.begin(), bucketPlanes.end());

    // One tree per bucket, built once. Flips later only swap an index.
    BuildArena arena;
    arena.Reserve(static_cast<std::uint32_t>(tris.size()));
    out.trees_.reserve(bucketPlanes.size());
    for (std::size_t slot = 0; slot < bucketPlanes.size(); ++slot) {
        FlatBVH bvh = SplitConstrainedBuilder::BuildWithSplit(tris, bucketPlanes[slot], config.build, arena);
        if (!HasUsableRoot(bvh)) {
            throw std::invalid_argument("BucketPartitionCache::Build: bucket " + std::to_string(slot) +
                                        " is degenerate on this mesh (no usable root split)");
        }
        out.trees_.push_back(std::move(bvh));
    }

    // Unit label directions (a label at the centre has no direction and scores 0 everywhere).
    const std::size_t labelCount = labelPositions.size();
    std::vector<Vector3> dirs(labelCount);
    for (std::size_t l = 0; l < labelCount; ++l) {
        const float dx = labelPositions[l].x - center.x;
        const float dy = labelPositions[l].y - center.y;
        const float dz = labelPositions[l].z - center.z;
        const float len = std::sqrt(dx * dx + dy * dy + dz * dz);
        dirs[l] = len > 0.0f ? Vector3{ dx / len, dy / len, dz / len } : Vector3{ 0.0f, 0.0f, 0.0f };
    }

    // Cube map: each cell takes the bucket of the label nearest its centre direction.
    out.cube_.assign(static_cast<std::size_t>(kBucketCubeFaces) * kFaceCells, 0u);
    for (std::uint32_t face = 0; face < kBucketCubeFaces; ++face) {
        for (std::uint32_t j = 0; j < kR; ++j) {
            for (std::uint32_t i = 0; i < kR; ++i) {
                const Vector3 cd = CellDirection(face, i, j);
                float best = -std::numeric_limits<float>::infinity();
                std::size_t bestLabel = 0;
                for (std::size_t l = 0; l < labelCount; ++l) {
                    const float dot = cd.x * dirs[l].x + cd.y * dirs[l].y + cd.z * dirs[l].z;
                    if (dot > best) {
                        best = dot;
                        bestLabel = l;
                    }
                }
                out.cube_[CellIndex(face, i, j)] = labelBuckets[bestLabel];
            }
        }
    }
    return out;
}

void BucketPartitionCache::ResetRuntimeState() noexcept {
    activeSlot_ = 0;
    pendingSlot_ = 0;
    pendingRun_ = 0;
    initialised_ = false;
    telemetry_ = BucketCacheTelemetry{};
}

void BucketPartitionCache::Save(const std::filesystem::path& path, std::uint64_t meshHash,
                                std::uint64_t provenanceHash) const {
    std::vector<std::uint8_t> buf;
    buf.reserve(kBktHeaderBytes + planes_.size() * kBktPlaneBytes + cube_.size() + 4);
    buf.insert(buf.end(), kBktMagic, kBktMagic + 8);
    Put(buf, kBktVersion);
    Put(buf, meshHash);
    Put(buf, provenanceHash);
    Put(buf, center_.x);
    Put(buf, center_.y);
    Put(buf, center_.z);
    Put(buf, kBucketCubeFaces);
    Put(buf, kBucketCubeResolution);
    Put(buf, static_cast<std::uint32_t>(planes_.size()));
    for (const SplitPlane& p : planes_) {
        Put(buf, p.normal.x);
        Put(buf, p.normal.y);
        Put(buf, p.normal.z);
        Put(buf, p.d);
    }
    buf.insert(buf.end(), cube_.begin(), cube_.end());
    Put(buf, nosp::math::Crc32(buf.data(), buf.size()));

    std::ofstream out(path, std::ios::binary | std::ios::trunc);
    if (!out.is_open()) throw std::runtime_error("BucketPartitionCache::Save: cannot open " + path.string());
    out.write(reinterpret_cast<const char*>(buf.data()), static_cast<std::streamsize>(buf.size()));
    if (!out.good()) throw std::runtime_error("BucketPartitionCache::Save: write failed for " + path.string());
}

BucketPartitionCache BucketPartitionCache::Load(const std::filesystem::path& path, std::span<const Triangle> tris,
                                                std::uint64_t expectedMeshHash, const BucketCacheConfig& config) {
    std::ifstream in(path, std::ios::binary | std::ios::ate);
    if (!in.is_open()) throw std::runtime_error("BucketPartitionCache::Load: cannot open " + path.string());
    const std::streamsize size = in.tellg();
    if (size < static_cast<std::streamsize>(kBktHeaderBytes + 4)) {
        throw std::runtime_error("BucketPartitionCache::Load: file too short (" + std::to_string(size) + " bytes)");
    }
    std::vector<std::uint8_t> buf(static_cast<std::size_t>(size));
    in.seekg(0);
    in.read(reinterpret_cast<char*>(buf.data()), size);
    if (!in.good()) throw std::runtime_error("BucketPartitionCache::Load: read failed for " + path.string());

    if (std::memcmp(buf.data(), kBktMagic, 8) != 0) {
        throw std::runtime_error("BucketPartitionCache::Load: bad magic (not a .nospbkt)");
    }
    // The CRC covers every byte before it; check it before trusting any field below.
    std::uint32_t storedCrc = 0;
    std::memcpy(&storedCrc, buf.data() + buf.size() - 4, 4);
    if (nosp::math::Crc32(buf.data(), buf.size() - 4) != storedCrc) {
        throw std::runtime_error("BucketPartitionCache::Load: CRC-32 mismatch (file corrupt)");
    }
    std::size_t off = 8;
    const std::uint32_t version = Get<std::uint32_t>(buf, off);
    if (version != kBktVersion) {
        throw std::runtime_error("BucketPartitionCache::Load: unsupported version " + std::to_string(version) +
                                 " (this build reads " + std::to_string(kBktVersion) + ")");
    }
    const std::uint64_t meshHash = Get<std::uint64_t>(buf, off);
    const std::uint64_t provenance = Get<std::uint64_t>(buf, off);
    Vector3 center{};
    center.x = Get<float>(buf, off);
    center.y = Get<float>(buf, off);
    center.z = Get<float>(buf, off);
    const std::uint32_t faces = Get<std::uint32_t>(buf, off);
    const std::uint32_t res = Get<std::uint32_t>(buf, off);
    const std::uint32_t count = Get<std::uint32_t>(buf, off);
    if (faces != kBucketCubeFaces || res != kBucketCubeResolution) {
        throw std::runtime_error("BucketPartitionCache::Load: cube map is " + std::to_string(faces) + "x" +
                                 std::to_string(res) + "x" + std::to_string(res) + ", this build reads 6x64x64");
    }
    if (count == 0 || count > kBucketMaxCount) {
        throw std::runtime_error("BucketPartitionCache::Load: bucket count " + std::to_string(count) + " out of range");
    }
    const std::size_t cubeBytes = static_cast<std::size_t>(faces) * res * res;
    const std::size_t expected = kBktHeaderBytes + static_cast<std::size_t>(count) * kBktPlaneBytes + cubeBytes + 4;
    if (buf.size() != expected) {
        throw std::runtime_error("BucketPartitionCache::Load: size " + std::to_string(buf.size()) + " != expected " +
                                 std::to_string(expected));
    }
    if (expectedMeshHash != 0 && meshHash != expectedMeshHash) {
        throw std::runtime_error("BucketPartitionCache::Load: mesh mismatch: file is for " + Hex64(meshHash) +
                                 ", replay mesh is " + Hex64(expectedMeshHash));
    }
    if (tris.empty()) throw std::invalid_argument("BucketPartitionCache::Load: no triangles");

    BucketPartitionCache out;
    out.center_ = center;
    out.config_ = config;
    out.fileMeshHash_ = meshHash;
    out.fileProvenanceHash_ = provenance;
    out.planes_.resize(count);
    for (SplitPlane& p : out.planes_) {
        p.normal.x = Get<float>(buf, off);
        p.normal.y = Get<float>(buf, off);
        p.normal.z = Get<float>(buf, off);
        p.d = Get<float>(buf, off);
    }
    out.cube_.assign(buf.begin() + static_cast<std::ptrdiff_t>(off),
                     buf.begin() + static_cast<std::ptrdiff_t>(off + cubeBytes));
    for (const std::uint8_t b : out.cube_) {
        if (b >= count) {
            throw std::runtime_error("BucketPartitionCache::Load: cube map names bucket " + std::to_string(b) +
                                     " but the file holds " + std::to_string(count));
        }
    }
    BuildArena arena;
    arena.Reserve(static_cast<std::uint32_t>(tris.size()));
    out.trees_.reserve(count);
    for (std::size_t slot = 0; slot < out.planes_.size(); ++slot) {
        FlatBVH bvh = SplitConstrainedBuilder::BuildWithSplit(tris, out.planes_[slot], config.build, arena);
        if (!HasUsableRoot(bvh)) {
            throw std::invalid_argument("BucketPartitionCache::Load: bucket " + std::to_string(slot) +
                                        " is degenerate on this mesh (no usable root split)");
        }
        out.trees_.push_back(std::move(bvh));
    }
    return out;
}

std::uint8_t BucketPartitionCache::Lookup(const Camera3D& camera) const noexcept {
    const float dx = camera.position.x - center_.x;
    const float dy = camera.position.y - center_.y;
    const float dz = camera.position.z - center_.z;
    return cube_[CellIndexOf(dx, dy, dz)];
}

std::uint8_t BucketPartitionCache::LookupCell(std::uint32_t face, std::uint32_t i, std::uint32_t j) const noexcept {
    return cube_[CellIndex(face, i, j)];
}

bool BucketPartitionCache::CellInterior(std::uint32_t cellIndex, std::uint8_t slot) const noexcept {
    const std::uint32_t i = cellIndex % kR;
    const std::uint32_t j = (cellIndex / kR) % kR;
    const std::uint32_t face = cellIndex / kFaceCells;
    if (i == 0u || j == 0u || i + 1u >= kR || j + 1u >= kR) return false; // face border: not provably inside
    return cube_[CellIndex(face, i - 1u, j)] == slot && cube_[CellIndex(face, i + 1u, j)] == slot &&
           cube_[CellIndex(face, i, j - 1u)] == slot && cube_[CellIndex(face, i, j + 1u)] == slot;
}

const FlatBVH& BucketPartitionCache::Update(const Camera3D& camera) noexcept {
    ++telemetry_.lookups;
    const float dx = camera.position.x - center_.x;
    const float dy = camera.position.y - center_.y;
    const float dz = camera.position.z - center_.z;
    const std::uint32_t cell = CellIndexOf(dx, dy, dz);
    const std::uint8_t candidate = cube_[cell];

    if (!initialised_) {
        initialised_ = true;
        activeSlot_ = candidate;
        pendingSlot_ = candidate;
        pendingRun_ = 0;
        return trees_[activeSlot_];
    }
    if (candidate == activeSlot_) {
        pendingSlot_ = candidate;
        pendingRun_ = 0;
        return trees_[activeSlot_];
    }

    if (candidate != pendingSlot_) {
        pendingSlot_ = candidate;
        pendingRun_ = 0;
    }
    ++pendingRun_;

    const std::uint32_t required = config_.hysteresisFrames == 0 ? 1u : config_.hysteresisFrames;
    const bool margin = config_.cellMarginFlip && CellInterior(cell, candidate);
    if (pendingRun_ >= required || margin) {
        activeSlot_ = candidate;
        ++telemetry_.flips;
        if (margin && pendingRun_ < required) ++telemetry_.marginFlips;
        pendingRun_ = 0;
    } else {
        ++telemetry_.heldFrames;
    }
    return trees_[activeSlot_];
}

std::size_t BucketPartitionCache::TreeMemoryBytes() const noexcept {
    std::size_t bytes = cube_.size();
    for (const FlatBVH& tree : trees_) {
        bytes += tree.nodes.size() * sizeof(BvhNode) + tree.primIndices.size() * sizeof(std::uint32_t);
    }
    return bytes;
}

} // namespace nosp::spatial
