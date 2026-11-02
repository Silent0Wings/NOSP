// k-means Bucket Gate (idea 35), Stage 1 Item 6: .nospkbg v1 reader/writer (little-endian).
#include "nosp/kbg/KbgFile.hpp"

#include "nosp/dsb/DirectionalBuildParams.hpp"
#include "nosp/math/Crc32.hpp"

#include <cstring>
#include <fstream>
#include <iterator>
#include <limits>
#include <system_error>

namespace nosp::kbg {
namespace {

constexpr std::size_t kDims = kGateFeatureDims;
constexpr std::size_t kHeaderBytes = 8 + 4 + 4 + 4 + 32 + 32;                      // magic, version, dims, k, 2 hashes
constexpr std::size_t kScalerBytes = 2 * kDims * 8;                                // mean[24], invStd[24] as f64
constexpr std::size_t kFixedBytes = kHeaderBytes + kScalerBytes;                   // everything before the records
constexpr std::size_t kClusterBytes = kDims * 8 + 4 + 4 + 8 + 1 + 4 + 4 * 8;       // one k-record (245)
constexpr std::size_t kCrcBytes = 4;
constexpr std::size_t kMagicBytes = 8;
constexpr std::size_t kVersionOffset = 8;
static_assert(kClusterBytes == 245, "k-record layout");

void PutU32(std::vector<std::uint8_t>& b, std::uint32_t v) {
    for (int i = 0; i < 4; ++i) b.push_back(static_cast<std::uint8_t>((v >> (8 * i)) & 0xFFu));
}
void PutU64(std::vector<std::uint8_t>& b, std::uint64_t v) {
    for (int i = 0; i < 8; ++i) b.push_back(static_cast<std::uint8_t>((v >> (8 * i)) & 0xFFu));
}
void PutF64(std::vector<std::uint8_t>& b, double d) {
    std::uint64_t v = 0;
    std::memcpy(&v, &d, sizeof v);
    PutU64(b, v);
}

// Bounds are established by the length check in LoadKbg before any read; Reader never trusts the file otherwise.
struct Reader {
    const std::uint8_t* p;
    std::size_t left;
    std::uint32_t U32() {
        std::uint32_t v = 0;
        for (int i = 0; i < 4; ++i) v |= static_cast<std::uint32_t>(p[i]) << (8 * i);
        p += 4;
        left -= 4;
        return v;
    }
    std::uint64_t U64() {
        std::uint64_t v = 0;
        for (int i = 0; i < 8; ++i) v |= static_cast<std::uint64_t>(p[i]) << (8 * i);
        p += 8;
        left -= 8;
        return v;
    }
    std::uint8_t U8() {
        const std::uint8_t v = *p;
        ++p;
        --left;
        return v;
    }
    double F64() {
        const std::uint64_t v = U64();
        double d = 0.0;
        std::memcpy(&d, &v, sizeof d);
        return d;
    }
    void Bytes(void* dst, std::size_t n) {
        std::memcpy(dst, p, n);
        p += n;
        left -= n;
    }
};

bool ValidTier(std::uint8_t tier, std::string& err) {
    if (tier > static_cast<std::uint8_t>(Tier::RunModel)) {
        err = "kbg: tier out of range";
        return false;
    }
    return true;
}

// Stored parameters must be a Stage A (Sah) candidate of the frozen candidate space.
bool ValidCandidate(std::uint32_t id, std::string& err) {
    if (id >= dsb::kCandidateSpace) {
        err = "kbg: candidate id out of range";
        return false;
    }
    if (dsb::FromCandidateIndex(id).rootMode != dsb::RootMode::Sah) {
        err = "kbg: candidate id is not a Sah candidate";
        return false;
    }
    return true;
}

} // namespace

bool SaveKbg(const std::filesystem::path& path, const KbgModel& model, std::string& err) {
    if (model.centroids.empty()) { err = "kbg: model has no clusters (k == 0)"; return false; }
    if (model.centroids.size() != model.clusters.size()) {
        err = "kbg: clusters.size() != centroids.size()";
        return false;
    }
    if (model.centroids.size() > std::numeric_limits<std::uint32_t>::max()) { err = "kbg: too many clusters"; return false; }
    for (const ClusterRecord& rec : model.clusters) {
        if (!ValidTier(static_cast<std::uint8_t>(rec.tier), err)) return false;
        if (!ValidCandidate(rec.candidateId, err)) return false;
    }

    std::vector<std::uint8_t> buf;
    buf.reserve(kFixedBytes + model.centroids.size() * kClusterBytes + kCrcBytes);
    for (std::size_t i = 0; i < kMagicBytes; ++i) buf.push_back(static_cast<std::uint8_t>(kKbgMagic[i]));
    PutU32(buf, kKbgVersion);
    PutU32(buf, kGateFeatureDims);
    PutU32(buf, static_cast<std::uint32_t>(model.centroids.size()));
    buf.insert(buf.end(), model.trainDatasetSha256.begin(), model.trainDatasetSha256.end());
    buf.insert(buf.end(), model.trainConfigHash.begin(), model.trainConfigHash.end());
    for (std::size_t d = 0; d < kDims; ++d) PutF64(buf, model.scaler.mean[d]);
    for (std::size_t d = 0; d < kDims; ++d) PutF64(buf, model.scaler.invStd[d]);
    for (std::size_t i = 0; i < model.centroids.size(); ++i) {
        const GateFeatures& c = model.centroids[i];
        const ClusterRecord& rec = model.clusters[i];
        for (std::size_t d = 0; d < kDims; ++d) PutF64(buf, c[d]);
        PutU32(buf, rec.rows);
        PutU32(buf, rec.bases);
        PutF64(buf, rec.radius);
        buf.push_back(static_cast<std::uint8_t>(rec.tier));
        PutU32(buf, rec.candidateId);
        PutF64(buf, rec.gainMean);
        PutF64(buf, rec.gainP90);
        PutF64(buf, rec.regretP90);
        PutF64(buf, rec.cullRatioMean);
    }
    PutU32(buf, math::Crc32(buf.data(), buf.size()));

    std::error_code ec;
    if (path.has_parent_path()) std::filesystem::create_directories(path.parent_path(), ec);
    std::ofstream f(path, std::ios::binary | std::ios::trunc);
    if (!f) { err = "kbg: cannot open for writing: " + path.string(); return false; }
    f.write(reinterpret_cast<const char*>(buf.data()), static_cast<std::streamsize>(buf.size()));
    f.close();
    if (!f) { err = "kbg: write failed: " + path.string(); return false; }
    return true;
}

bool LoadKbg(const std::filesystem::path& path, KbgModel& out, std::string& err) {
    out = KbgModel{};
    std::ifstream f(path, std::ios::binary);
    if (!f) { err = "kbg: cannot open: " + path.string(); return false; }
    const std::vector<std::uint8_t> buf((std::istreambuf_iterator<char>(f)), std::istreambuf_iterator<char>());

    if (buf.size() < kFixedBytes + kCrcBytes) { err = "kbg: file truncated (shorter than fixed header)"; return false; }
    if (std::memcmp(buf.data(), kKbgMagic, kMagicBytes) != 0) { err = "kbg: bad magic"; return false; }

    const std::size_t bodyBytes = buf.size() - kCrcBytes;
    Reader r{buf.data() + kVersionOffset, bodyBytes - kVersionOffset};
    const std::uint32_t version = r.U32();
    const std::uint32_t dims = r.U32();
    const std::uint32_t k = r.U32();
    if (version != kKbgVersion) { err = "kbg: unsupported version"; return false; }
    if (dims != kGateFeatureDims) { err = "kbg: feature dims mismatch"; return false; }
    if (k == 0) { err = "kbg: k == 0"; return false; }

    // The record count fixes the exact body length. Check it before any allocation, so a corrupt k cannot
    // reserve memory the file does not hold. The product is computed in 64 bits and cannot overflow.
    const std::uint64_t expectBody = static_cast<std::uint64_t>(kFixedBytes) + static_cast<std::uint64_t>(k) * kClusterBytes;
    if (expectBody != static_cast<std::uint64_t>(bodyBytes)) {
        err = "kbg: file length does not match k (truncated or corrupt)";
        return false;
    }

    std::uint32_t stored = 0;
    for (int i = 0; i < 4; ++i) stored |= static_cast<std::uint32_t>(buf[bodyBytes + static_cast<std::size_t>(i)]) << (8 * i);
    if (math::Crc32(buf.data(), bodyBytes) != stored) { err = "kbg: CRC mismatch (corrupt or truncated)"; return false; }

    r.Bytes(out.trainDatasetSha256.data(), 32);
    r.Bytes(out.trainConfigHash.data(), 32);
    for (std::size_t d = 0; d < kDims; ++d) out.scaler.mean[d] = r.F64();
    for (std::size_t d = 0; d < kDims; ++d) out.scaler.invStd[d] = r.F64();

    out.centroids.resize(k);
    out.clusters.resize(k);
    for (std::uint32_t i = 0; i < k; ++i) {
        GateFeatures& c = out.centroids[i];
        for (std::size_t d = 0; d < kDims; ++d) c[d] = r.F64();
        ClusterRecord& rec = out.clusters[i];
        rec.rows = r.U32();
        rec.bases = r.U32();
        rec.radius = r.F64();
        const std::uint8_t tier = r.U8();
        if (!ValidTier(tier, err)) { out = KbgModel{}; return false; }
        rec.tier = static_cast<Tier>(tier);
        rec.candidateId = r.U32();
        if (!ValidCandidate(rec.candidateId, err)) { out = KbgModel{}; return false; }
        rec.gainMean = r.F64();
        rec.gainP90 = r.F64();
        rec.regretP90 = r.F64();
        rec.cullRatioMean = r.F64();
    }
    return true;
}

} // namespace nosp::kbg
