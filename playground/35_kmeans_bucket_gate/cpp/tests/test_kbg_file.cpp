// k-means Bucket Gate (idea 35), Stage 1 Item 6: .nospkbg v1 round trip and refusal cases.
#include "nosp/dsb/DirectionalBuildParams.hpp"
#include "nosp/kbg/KbgFile.hpp"
#include "nosp/math/Crc32.hpp"

#include <cstdint>
#include <cstdio>
#include <filesystem>
#include <fstream>
#include <iterator>
#include <string>
#include <vector>

namespace fs = std::filesystem;
using namespace nosp::kbg;

namespace {

int g_checks = 0, g_fail = 0;
#define CHECK(c)                                                                                \
    do {                                                                                        \
        ++g_checks;                                                                             \
        if (!(c)) { ++g_fail; std::fprintf(stderr, "FAIL %s:%d: %s\n", __FILE__, __LINE__, #c); } \
    } while (0)

// Byte offsets in a k = 3 file (layout in KbgFile.hpp): version 8, dims 12, k 16, first record at 468.
// Inside a record: tier at +208, candidateId at +209 (record size 245).
constexpr std::size_t kVersionAt = 8;
constexpr std::size_t kDimsAt = 12;
constexpr std::size_t kKAt = 16;
constexpr std::size_t kRecord0 = 468;
constexpr std::size_t kTierAt = kRecord0 + 208;
constexpr std::size_t kCandAt = kRecord0 + 209;
constexpr std::size_t kK3Bytes = 468 + 3 * 245 + 4;

KbgModel MakeModel(std::uint32_t k) {
    KbgModel m;
    for (std::size_t d = 0; d < nosp::kbg::kGateFeatureDims; ++d) {
        m.scaler.mean[d] = static_cast<double>(d) * 0.25 - 1.0;
        m.scaler.invStd[d] = 1.0 / (1.0 + static_cast<double>(d));
    }
    for (std::uint32_t i = 0; i < k; ++i) {
        GateFeatures c{};
        for (std::size_t d = 0; d < nosp::kbg::kGateFeatureDims; ++d) {
            c[d] = static_cast<double>(i) * 3.0 + static_cast<double>(d) * 0.125 - 1.5;
        }
        m.centroids.push_back(c);
        ClusterRecord rec;
        rec.rows = 20 + i;
        rec.bases = 2 + i;
        rec.radius = 0.5 + 0.1 * static_cast<double>(i);
        rec.tier = static_cast<Tier>(i % 3u);
        rec.candidateId = (i % 3u == 1u) ? 7u : nosp::kbg::kStaticCandidateId;
        rec.gainMean = 0.01 * static_cast<double>(i);
        rec.gainP90 = 0.02 * static_cast<double>(i);
        rec.regretP90 = 0.003 * static_cast<double>(i);
        rec.cullRatioMean = 0.9 + 0.01 * static_cast<double>(i);
        m.clusters.push_back(rec);
    }
    for (std::size_t i = 0; i < 32; ++i) {
        m.trainDatasetSha256[i] = static_cast<std::uint8_t>(i * 3u);
        m.trainConfigHash[i] = static_cast<std::uint8_t>(255u - i);
    }
    return m;
}

bool SameModel(const KbgModel& a, const KbgModel& b) {
    if (a.trainDatasetSha256 != b.trainDatasetSha256 || a.trainConfigHash != b.trainConfigHash) return false;
    if (a.scaler.mean != b.scaler.mean || a.scaler.invStd != b.scaler.invStd) return false;
    if (a.centroids != b.centroids) return false;
    if (a.clusters.size() != b.clusters.size()) return false;
    for (std::size_t i = 0; i < a.clusters.size(); ++i) {
        const ClusterRecord& x = a.clusters[i];
        const ClusterRecord& y = b.clusters[i];
        if (x.rows != y.rows || x.bases != y.bases || x.radius != y.radius || x.tier != y.tier ||
            x.candidateId != y.candidateId || x.gainMean != y.gainMean || x.gainP90 != y.gainP90 ||
            x.regretP90 != y.regretP90 || x.cullRatioMean != y.cullRatioMean) {
            return false;
        }
    }
    return true;
}

std::vector<std::uint8_t> ReadAll(const fs::path& p) {
    std::ifstream f(p, std::ios::binary);
    const std::vector<char> raw((std::istreambuf_iterator<char>(f)), std::istreambuf_iterator<char>());
    std::vector<std::uint8_t> out;
    out.reserve(raw.size());
    for (char c : raw) out.push_back(static_cast<std::uint8_t>(c));
    return out;
}

void WriteAll(const fs::path& p, const std::vector<std::uint8_t>& b) {
    std::ofstream f(p, std::ios::binary | std::ios::trunc);
    f.write(reinterpret_cast<const char*>(b.data()), static_cast<std::streamsize>(b.size()));
}

// Recomputes the trailing CRC so that only the field under test is wrong.
void FixCrc(std::vector<std::uint8_t>& b) {
    const std::size_t body = b.size() - 4;
    const std::uint32_t c = nosp::math::Crc32(b.data(), body);
    for (std::size_t i = 0; i < 4; ++i) b[body + i] = static_cast<std::uint8_t>((c >> (8 * i)) & 0xFFu);
}

void PutLe32(std::vector<std::uint8_t>& b, std::size_t at, std::uint32_t v) {
    for (std::size_t i = 0; i < 4; ++i) b[at + i] = static_cast<std::uint8_t>((v >> (8 * i)) & 0xFFu);
}

// True when the load is refused with a message.
bool Refused(const fs::path& p) {
    KbgModel m;
    std::string err;
    const bool ok = LoadKbg(p, m, err);
    return !ok && !err.empty();
}

} // namespace

int main() {
    const fs::path dir = fs::temp_directory_path() / "nosp_kbg_file_test";
    std::error_code ec;
    fs::remove_all(dir, ec);
    fs::create_directories(dir, ec);
    const fs::path good = dir / "gate.nospkbg";
    const fs::path again = dir / "resave.nospkbg";
    const fs::path bad = dir / "bad.nospkbg";
    std::string err;

    // round trip, every field equal, for the 3-cluster and the k = 1 control arm
    const std::uint32_t ks[2] = {3u, 1u};
    for (std::uint32_t k : ks) {
        const KbgModel m = MakeModel(k);
        CHECK(SaveKbg(good, m, err));
        KbgModel back;
        CHECK(LoadKbg(good, back, err));
        CHECK(SameModel(m, back));
    }

    // byte-identical re-save
    const KbgModel m3 = MakeModel(3);
    CHECK(SaveKbg(good, m3, err));
    KbgModel loaded;
    CHECK(LoadKbg(good, loaded, err));
    CHECK(SaveKbg(again, loaded, err));
    CHECK(ReadAll(good) == ReadAll(again));

    const std::vector<std::uint8_t> valid = ReadAll(good);
    CHECK(valid.size() == kK3Bytes);
    {
        std::vector<std::uint8_t> b = valid;
        FixCrc(b);
        WriteAll(bad, b);
        CHECK(!Refused(bad));   // control: the untouched file with a consistent CRC loads
    }
    // flipped byte inside a record, CRC not repaired
    {
        std::vector<std::uint8_t> b = valid;
        b[200] ^= 0x01u;
        WriteAll(bad, b);
        CHECK(Refused(bad));
    }
    // flipped byte in the CRC footer itself
    {
        std::vector<std::uint8_t> b = valid;
        b[b.size() - 1] ^= 0x80u;
        WriteAll(bad, b);
        CHECK(Refused(bad));
    }
    // wrong magic (CRC repaired so only the magic is wrong)
    {
        std::vector<std::uint8_t> b = valid;
        b[0] = 'X';
        FixCrc(b);
        WriteAll(bad, b);
        CHECK(Refused(bad));
    }
    // wrong version
    {
        std::vector<std::uint8_t> b = valid;
        PutLe32(b, kVersionAt, 2u);
        FixCrc(b);
        WriteAll(bad, b);
        CHECK(Refused(bad));
    }
    // wrong feature dims
    {
        std::vector<std::uint8_t> b = valid;
        PutLe32(b, kDimsAt, 23u);
        FixCrc(b);
        WriteAll(bad, b);
        CHECK(Refused(bad));
    }
    // k = 0 and a huge k: refused by the length check before any allocation
    {
        std::vector<std::uint8_t> b = valid;
        PutLe32(b, kKAt, 0u);
        FixCrc(b);
        WriteAll(bad, b);
        CHECK(Refused(bad));
    }
    {
        std::vector<std::uint8_t> b = valid;
        PutLe32(b, kKAt, 0xFFFFFFFFu);
        FixCrc(b);
        WriteAll(bad, b);
        CHECK(Refused(bad));
    }
    // truncated: a record missing, CRC not repaired; then a record missing with the CRC repaired
    {
        std::vector<std::uint8_t> b = valid;
        b.resize(b.size() - 245);
        WriteAll(bad, b);
        CHECK(Refused(bad));
        FixCrc(b);
        WriteAll(bad, b);
        CHECK(Refused(bad));
    }
    // truncated inside the fixed header
    {
        std::vector<std::uint8_t> b = valid;
        b.resize(100);
        WriteAll(bad, b);
        CHECK(Refused(bad));
    }
    // tier > 2
    {
        std::vector<std::uint8_t> b = valid;
        b[kTierAt] = 3u;
        FixCrc(b);
        WriteAll(bad, b);
        CHECK(Refused(bad));
    }
    // non-Sah candidate: id 15 is the first ForceX block
    CHECK(nosp::dsb::FromCandidateIndex(15u).rootMode != nosp::dsb::RootMode::Sah);
    {
        std::vector<std::uint8_t> b = valid;
        PutLe32(b, kCandAt, 15u);
        FixCrc(b);
        WriteAll(bad, b);
        CHECK(Refused(bad));
    }
    // candidateId >= kCandidateSpace
    {
        std::vector<std::uint8_t> b = valid;
        PutLe32(b, kCandAt, nosp::dsb::kCandidateSpace);
        FixCrc(b);
        WriteAll(bad, b);
        CHECK(Refused(bad));
    }

    // Save refuses the same invalid models
    {
        KbgModel m = MakeModel(2);
        m.clusters.pop_back();
        err.clear();
        CHECK(!SaveKbg(bad, m, err) && !err.empty());
    }
    {
        KbgModel m = MakeModel(2);
        m.clusters[0].tier = static_cast<Tier>(3);
        err.clear();
        CHECK(!SaveKbg(bad, m, err) && !err.empty());
    }
    {
        KbgModel m = MakeModel(2);
        m.clusters[0].candidateId = 15u;
        err.clear();
        CHECK(!SaveKbg(bad, m, err) && !err.empty());
    }
    {
        KbgModel m = MakeModel(2);
        m.clusters[0].candidateId = nosp::dsb::kCandidateSpace;
        err.clear();
        CHECK(!SaveKbg(bad, m, err) && !err.empty());
    }
    {
        KbgModel empty;
        err.clear();
        CHECK(!SaveKbg(bad, empty, err) && !err.empty());
    }

    fs::remove_all(dir, ec);
    std::printf("test_kbg_file: %d checks, %d failures\n", g_checks, g_fail);
    return g_fail == 0 ? 0 : 1;
}
