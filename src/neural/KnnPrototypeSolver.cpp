#include "nosp/neural/KnnPrototypeSolver.hpp"

#include "nosp/spatial/DatasetSchema.hpp"

#include <algorithm>
#include <array>
#include <bit>
#include <cstdio>
#include <cstring>
#include <fstream>
#include <iterator>
#include <optional>
#include <stdexcept>
#include <string>
#include <utility>

// kNN prototype solver (onion-knn-prototype-solver, plan_onion_knn_prototype_solver.md
// section 4.4, playground idea 32). The prototypes are the anchors kept by condensing;
// Lookup is the idea-29 hit rule evaluated over the prototype index. The solver owns the
// index, the costs and the gate, so the gate's pointers stay valid across moves
// (every heap buffer is held by a unique_ptr or a vector whose storage moves intact).
//
// The gate is built with OPEN hit thresholds, so its own accept flag is meaningless
// here; Lookup judges the signals with thresholds_ through KnnConfidenceGate::Accepts.
// That keeps SetHitThresholds a plain assignment with no rebuild.

static_assert(std::endian::native == std::endian::little, "KnnPrototypeSolver requires little-endian architecture");

namespace nosp::neural {
namespace {

constexpr std::array<char, 8> kMagic{ 'N', 'O', 'S', 'P', 'K', 'N', 'N', '\0' };
constexpr std::size_t kHeaderBytes = 56;  // magic .. u32 count (see the layout in the header)
constexpr std::size_t kTrailerBytes = 4;  // u32 crc32
// Per prototype: key 16 + planeBin 2 + sah 4 + costs 612 + sourceRecordId 4.
constexpr std::size_t kRecordBytes = 16 + 2 + 4 + 4 * kKnnGateCandidates + 4;

/// Append-only little-endian writer over a caller-owned byte vector.
class ByteWriter {
public:
    explicit ByteWriter(std::vector<std::uint8_t>& out) : out_(out) {}

    void Raw(const void* data, std::size_t n) {
        const auto* p = static_cast<const std::uint8_t*>(data);
        out_.insert(out_.end(), p, p + n);
    }
    void U16(std::uint16_t v) { Raw(&v, 2); }
    void U32(std::uint32_t v) { Raw(&v, 4); }
    void U64(std::uint64_t v) { Raw(&v, 8); }
    void F32(float v) { Raw(&v, 4); }

private:
    std::vector<std::uint8_t>& out_;
};

/// Bounds-checked little-endian reader.
class ByteReader {
public:
    explicit ByteReader(std::span<const std::uint8_t> in) : in_(in) {}

    void Raw(void* dst, std::size_t n) {
        if (n > in_.size() - pos_) {
            throw std::runtime_error("KnnPrototypeSolver: truncated file");
        }
        std::memcpy(dst, in_.data() + pos_, n);
        pos_ += n;
    }
    std::uint16_t U16() { std::uint16_t v; Raw(&v, 2); return v; }
    std::uint32_t U32() { std::uint32_t v; Raw(&v, 4); return v; }
    std::uint64_t U64() { std::uint64_t v; Raw(&v, 8); return v; }
    float F32() { float v; Raw(&v, 4); return v; }

private:
    std::span<const std::uint8_t> in_;
    std::size_t pos_ = 0;
};

std::string Hex64(std::uint64_t v) {
    char buf[32];
    std::snprintf(buf, sizeof(buf), "0x%016llx", static_cast<unsigned long long>(v));
    return buf;
}

} // namespace

KnnPrototypeSolver::KnnPrototypeSolver(std::vector<KnnPrototype> prototypes, KnnGateThresholds thresholds,
                                       std::uint64_t meshHash, std::uint64_t provenanceHash)
    : prototypes_(std::move(prototypes)),
      thresholds_(thresholds),
      meshHash_(meshHash),
      provenanceHash_(provenanceHash) {
    thresholds_.k = std::clamp(thresholds_.k, 1u, kKnnGateMaxK);
    // The label is derived from the measured cost vector, never free.
    for (std::size_t i = 0; i < prototypes_.size(); ++i) {
        if (prototypes_[i].planeBin != CostVectorWinner(prototypes_[i].costs)) {
            throw std::invalid_argument("KnnPrototypeSolver: planeBin of prototype " + std::to_string(i) +
                                        " is not its cost-vector winner");
        }
    }
    Rebuild();
}

void KnnPrototypeSolver::Rebuild() {
    // The gate points into index_, costs_ and sah_: drop it before they are replaced.
    gate_.reset();

    std::vector<PoseKey> keys;
    keys.reserve(prototypes_.size());
    costs_.clear();
    costs_.reserve(prototypes_.size());
    sah_.clear();
    sah_.reserve(prototypes_.size());
    for (const KnnPrototype& p : prototypes_) {
        keys.push_back(p.key);
        costs_.push_back(p.costs);
        sah_.push_back(p.sah);
    }
    index_ = std::make_unique<PoseKnnIndex>(std::span<const PoseKey>(keys));

    if (prototypes_.empty()) {
        return;
    }

    // Open hit thresholds: same k, flat headroom and retention as the solver. The
    // signals do not depend on the hit thresholds, so Lookup judges them later.
    KnnGateThresholds open;
    open.k = thresholds_.k;
    open.epsilonFlat = thresholds_.epsilonFlat;
    open.retentionThreshold = thresholds_.retentionThreshold;
    gate_ = std::make_unique<KnnConfidenceGate>(*index_, costs_, sah_, open);
}

KnnPrototypeSolver KnnPrototypeSolver::Load(const std::filesystem::path& path, std::uint64_t expectedMeshHash) {
    std::ifstream in(path, std::ios::binary);
    if (!in) {
        throw std::runtime_error("KnnPrototypeSolver: cannot open " + path.string());
    }
    std::vector<std::uint8_t> bytes((std::istreambuf_iterator<char>(in)), std::istreambuf_iterator<char>());

    if (bytes.size() < kHeaderBytes + kTrailerBytes) {
        throw std::runtime_error("KnnPrototypeSolver: file too small");
    }

    // The count is the last header field: check the exact file size before trusting it.
    ByteReader countReader(std::span<const std::uint8_t>(bytes.data() + kHeaderBytes - 4, 4));
    const std::uint32_t count = countReader.U32();
    const std::uint64_t expectedSize =
        kHeaderBytes + static_cast<std::uint64_t>(count) * kRecordBytes + kTrailerBytes;
    if (bytes.size() != expectedSize) {
        throw std::runtime_error("KnnPrototypeSolver: file size does not match count in " + path.string());
    }

    // CRC covers everything except the trailing 4 bytes.
    const std::span<const std::uint8_t> body(bytes.data(), bytes.size() - kTrailerBytes);
    ByteReader tail(std::span<const std::uint8_t>(bytes.data() + bytes.size() - kTrailerBytes, kTrailerBytes));
    const std::uint32_t storedCrc = tail.U32();
    if (spatial::ComputeCRC32(body.data(), body.size()) != storedCrc) {
        throw std::runtime_error("KnnPrototypeSolver: CRC mismatch in " + path.string());
    }

    ByteReader r(body);
    std::array<char, 8> magic{};
    r.Raw(magic.data(), magic.size());
    if (magic != kMagic) {
        throw std::runtime_error("KnnPrototypeSolver: bad magic in " + path.string());
    }
    const std::uint32_t version = r.U32();
    if (version != kVersion) {
        throw std::runtime_error("KnnPrototypeSolver: unsupported version " + std::to_string(version));
    }
    const std::uint64_t meshHash = r.U64();
    const std::uint64_t provenanceHash = r.U64();

    KnnGateThresholds t;
    t.k = r.U32();
    t.epsilonFlat = r.F32();
    t.retentionThreshold = r.F32();
    t.agreeMin = r.F32();
    t.marginMin = r.F32();
    t.distMax = r.F32();
    r.U32();  // count, validated above

    if (expectedMeshHash != 0 && meshHash != expectedMeshHash) {
        throw std::runtime_error("KnnPrototypeSolver: mesh mismatch: solver is for " + Hex64(meshHash) +
                                 ", expected " + Hex64(expectedMeshHash) + " (" + path.string() + ")");
    }

    // Column-major body: keys, planeBins, sahs, costs, sourceRecordIds.
    std::vector<KnnPrototype> prototypes(count);
    for (KnnPrototype& p : prototypes) {
        for (float& x : p.key.x) {
            x = r.F32();
        }
    }
    for (KnnPrototype& p : prototypes) {
        p.planeBin = r.U16();
    }
    for (KnnPrototype& p : prototypes) {
        p.sah = r.F32();
    }
    for (KnnPrototype& p : prototypes) {
        for (float& c : p.costs) {
            c = r.F32();
        }
    }
    for (KnnPrototype& p : prototypes) {
        p.sourceRecordId = r.U32();
    }

    try {
        return KnnPrototypeSolver(std::move(prototypes), t, meshHash, provenanceHash);
    } catch (const std::invalid_argument& e) {
        throw std::runtime_error(std::string(e.what()) + " in " + path.string());
    }
}

void KnnPrototypeSolver::Save(const std::filesystem::path& path) const {
    std::vector<std::uint8_t> bytes;
    bytes.reserve(kHeaderBytes + prototypes_.size() * kRecordBytes + kTrailerBytes);
    ByteWriter w(bytes);
    w.Raw(kMagic.data(), kMagic.size());
    w.U32(kVersion);
    w.U64(meshHash_);
    w.U64(provenanceHash_);
    w.U32(thresholds_.k);
    w.F32(thresholds_.epsilonFlat);
    w.F32(thresholds_.retentionThreshold);
    w.F32(thresholds_.agreeMin);
    w.F32(thresholds_.marginMin);
    w.F32(thresholds_.distMax);
    w.U32(static_cast<std::uint32_t>(prototypes_.size()));
    for (const KnnPrototype& p : prototypes_) {
        for (const float x : p.key.x) {
            w.F32(x);
        }
    }
    for (const KnnPrototype& p : prototypes_) {
        w.U16(p.planeBin);
    }
    for (const KnnPrototype& p : prototypes_) {
        w.F32(p.sah);
    }
    for (const KnnPrototype& p : prototypes_) {
        for (const float c : p.costs) {
            w.F32(c);
        }
    }
    for (const KnnPrototype& p : prototypes_) {
        w.U32(p.sourceRecordId);
    }
    w.U32(spatial::ComputeCRC32(bytes.data(), bytes.size()));

    std::ofstream out(path, std::ios::binary | std::ios::trunc);
    if (!out) {
        throw std::runtime_error("KnnPrototypeSolver: cannot write " + path.string());
    }
    out.write(reinterpret_cast<const char*>(bytes.data()), static_cast<std::streamsize>(bytes.size()));
    if (!out) {
        throw std::runtime_error("KnnPrototypeSolver: write failed for " + path.string());
    }
}

KnnLookup KnnPrototypeSolver::Lookup(const PoseKey& q, std::span<KnnHit> scratch) const noexcept {
    KnnGateDecision decision{};
    return LookupWithSignals(q, scratch, decision);
}

KnnLookup KnnPrototypeSolver::LookupWithSignals(const PoseKey& q, std::span<KnnHit> scratch,
                                                KnnGateDecision& decision) const noexcept {
    decision = KnnGateDecision{};
    KnnLookup out{};  // { false, kNoPlane, kNoHit }: the miss result for every early exit
    if (!gate_ || scratch.size() < thresholds_.k) {
        return out;
    }

    // Decide fills scratch[0 .. k) with the sorted hits, nearest first.
    decision = gate_->Decide(q, std::nullopt, scratch);
    out.planeBin = decision.plane;
    out.prototype = scratch[0].id;  // Voronoi owner: the nearest prototype
    out.hit = KnnConfidenceGate::Accepts(decision, thresholds_);
    decision.accept = out.hit;  // judged with the solver thresholds, not the open ones
    return out;
}

void KnnPrototypeSolver::SetHitThresholds(float agreeMin, float marginMin, float distMax) {
    // k, epsilonFlat and retentionThreshold are unchanged, so the gate needs no rebuild.
    thresholds_.agreeMin = agreeMin;
    thresholds_.marginMin = marginMin;
    thresholds_.distMax = distMax;
}

} // namespace nosp::neural
