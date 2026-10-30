// Directional Scene Buckets (idea 34), Stage 1 Item 8: .nospdsb v1 reader/writer (little-endian).
#include "nosp/dsb/DsbDatasetFile.hpp"

#include "nosp/math/Crc32.hpp"

#include <algorithm>
#include <cmath>
#include <cstring>
#include <fstream>
#include <iterator>
#include <limits>
#include <system_error>

namespace nosp::dsb {
namespace {

constexpr std::size_t kHeaderBytes = 8 + 4 * 4 + 32 + 32;
constexpr std::size_t kFixedRowBytes = 16 + 1 + 32 + 4 * kDescriptorV1Dims + 4;       // up to searchedCount
constexpr std::size_t kCostBytes = 4 + 8 + 8 + 1;
constexpr std::size_t kRowTailBytes = 4 + 8 + 8 + 4;                                  // winner, staticRay, staticCull, tieCount
constexpr std::size_t kMinRowBytes = kFixedRowBytes + kRowTailBytes;
constexpr std::size_t kCrcBytes = 4;

// The file format is little-endian; the byte-wise put/get below is host-endian independent,
// except for float/double bit patterns which are copied via their integer representation.
void PutU32(std::vector<std::uint8_t>& b, std::uint32_t v) {
    for (int i = 0; i < 4; ++i) b.push_back(static_cast<std::uint8_t>(v >> (8 * i)));
}
void PutU64(std::vector<std::uint8_t>& b, std::uint64_t v) {
    for (int i = 0; i < 8; ++i) b.push_back(static_cast<std::uint8_t>(v >> (8 * i)));
}
void PutF32(std::vector<std::uint8_t>& b, float f) {
    std::uint32_t v; std::memcpy(&v, &f, 4); PutU32(b, v);
}
void PutF64(std::vector<std::uint8_t>& b, double d) {
    std::uint64_t v; std::memcpy(&v, &d, 8); PutU64(b, v);
}

struct Reader {
    const std::uint8_t* p;
    std::size_t left;
    bool Has(std::size_t n) const { return n <= left; }
    std::uint32_t U32() {
        std::uint32_t v = 0;
        for (int i = 0; i < 4; ++i) v |= std::uint32_t(p[i]) << (8 * i);
        p += 4; left -= 4; return v;
    }
    std::uint64_t U64() {
        std::uint64_t v = 0;
        for (int i = 0; i < 8; ++i) v |= std::uint64_t(p[i]) << (8 * i);
        p += 8; left -= 8; return v;
    }
    std::uint8_t U8() { --left; return *p++; }
    float F32() { const std::uint32_t v = U32(); float f; std::memcpy(&f, &v, 4); return f; }
    double F64() { const std::uint64_t v = U64(); double d; std::memcpy(&d, &v, 8); return d; }
    void Bytes(void* dst, std::size_t n) { std::memcpy(dst, p, n); p += n; left -= n; }
};

// Winner / tie-set consistency with the collector's rule (DsbCollect.hpp SearchFace; plan Stage 2 D2):
//   winner = lowest rayComposite over the NON-refused searched candidates, ties -> lowest candidate id;
//   tie set = every non-refused candidate within 0.1 % of the winner (winner included).
// Eval rows ("<id>@E": searched[0] = static baseline, searched[1] = the P_L winner scored on P_E) are not a
// search result: only structure is checked (ids in range, winner among the searched, exactly 2 searched entries).
constexpr double kTieFractionCheck = 0.001;

bool IsEvalRow(const DsbRow& r) {
    std::size_t n = 0;
    while (n < sizeof(r.sceneId) && r.sceneId[n] != '\0') ++n;
    return n >= 2 && r.sceneId[n - 2] == '@' && r.sceneId[n - 1] == 'E';
}

bool ValidateRowChoice(const DsbRow& r, std::string& err) {
    if (IsEvalRow(r)) {
        if (r.searched.size() != 2) { err = "dsb dataset: eval (@E) row must have exactly 2 searched entries"; return false; }
        return true;   // winner membership is checked by the caller; argmin / tie rules do not apply
    }
    bool haveWinner = false;
    double wCost = 0.0;
    for (const DsbCandidateCost& c : r.searched) {
        if (c.candidateId != r.winnerCandidate) continue;
        if (c.refused) { err = "dsb dataset: winner is a refused candidate"; return false; }
        wCost = haveWinner ? std::min(wCost, c.rayComposite) : c.rayComposite;
        haveWinner = true;
    }
    if (!haveWinner) { err = "dsb dataset: winner is not among the searched candidates"; return false; }
    for (const DsbCandidateCost& c : r.searched) {
        if (!c.refused && !std::isfinite(c.rayComposite)) {
            err = "dsb dataset: non-finite cost on a non-refused candidate"; return false;
        }
    }
    std::vector<std::uint32_t> expect;
    {
        const double limit = wCost * (1.0 + kTieFractionCheck);
        for (const DsbCandidateCost& c : r.searched) {
            if (c.refused) continue;
            if (c.rayComposite < wCost || (c.rayComposite == wCost && c.candidateId < r.winnerCandidate)) {
                err = "dsb dataset: winner is not the lowest-cost non-refused candidate (ties -> lowest id)";
                return false;
            }
            if (c.rayComposite <= limit) expect.push_back(c.candidateId);
        }
        std::sort(expect.begin(), expect.end());
        expect.erase(std::unique(expect.begin(), expect.end()), expect.end());
    }
    std::vector<std::uint32_t> got = r.tieIds;
    std::sort(got.begin(), got.end());
    if (got != expect) {
        err = "dsb dataset: tie set is not the non-refused candidates within 0.1 % of the winner";
        return false;
    }
    return true;
}

bool ValidateDataset(const DsbDataset& ds, std::string& err) {
    if (ds.version != kDsbDatasetVersion) { err = "dsb dataset: unsupported version"; return false; }
    if (ds.descriptorDims != kDescriptorV1Dims) { err = "dsb dataset: descriptor dims mismatch"; return false; }
    if (ds.candidateSpace != kCandidateSpace) { err = "dsb dataset: candidate space mismatch"; return false; }
    if (ds.rows.size() > std::numeric_limits<std::uint32_t>::max()) { err = "dsb dataset: too many rows"; return false; }
    for (const DsbRow& r : ds.rows) {
        if (r.searched.size() > std::numeric_limits<std::uint32_t>::max() ||
            r.tieIds.size() > std::numeric_limits<std::uint32_t>::max()) {
            err = "dsb dataset: row vector too large"; return false;
        }
        bool winnerFound = false;
        for (const DsbCandidateCost& c : r.searched) {
            if (c.candidateId >= kCandidateSpace) { err = "dsb dataset: candidate id out of range"; return false; }
            if (c.candidateId == r.winnerCandidate) winnerFound = true;
        }
        if (r.winnerCandidate >= kCandidateSpace) { err = "dsb dataset: winner id out of range"; return false; }
        if (!winnerFound) { err = "dsb dataset: winner is not among the searched candidates"; return false; }
        for (std::uint32_t id : r.tieIds) {
            if (id >= kCandidateSpace) { err = "dsb dataset: tie id out of range"; return false; }
        }
        if (!ValidateRowChoice(r, err)) return false;
    }
    return true;
}

} // namespace

bool SaveDsbDataset(const std::filesystem::path& path, const DsbDataset& ds, std::string& err) {
    if (!ValidateDataset(ds, err)) return false;

    std::vector<std::uint8_t> buf;
    buf.reserve(kHeaderBytes + ds.rows.size() * (kMinRowBytes + 8 * kCostBytes) + kCrcBytes);
    buf.insert(buf.end(), kDsbMagic, kDsbMagic + 8);
    PutU32(buf, ds.version);
    PutU32(buf, ds.descriptorDims);
    PutU32(buf, ds.candidateSpace);
    PutU32(buf, static_cast<std::uint32_t>(ds.rows.size()));
    buf.insert(buf.end(), ds.configHash.begin(), ds.configHash.end());
    buf.insert(buf.end(), ds.binarySha256.begin(), ds.binarySha256.end());
    for (const DsbRow& r : ds.rows) {
        buf.insert(buf.end(), reinterpret_cast<const std::uint8_t*>(r.sceneId),
                   reinterpret_cast<const std::uint8_t*>(r.sceneId) + 16);
        buf.push_back(r.face);
        buf.insert(buf.end(), r.sceneHash.begin(), r.sceneHash.end());
        for (float f : r.descriptor) PutF32(buf, f);
        PutU32(buf, static_cast<std::uint32_t>(r.searched.size()));
        for (const DsbCandidateCost& c : r.searched) {
            PutU32(buf, c.candidateId);
            PutF64(buf, c.rayComposite);
            PutF64(buf, c.cullTests);
            buf.push_back(c.refused);
        }
        PutU32(buf, r.winnerCandidate);
        PutF64(buf, r.staticRay);
        PutF64(buf, r.staticCull);
        PutU32(buf, static_cast<std::uint32_t>(r.tieIds.size()));
        for (std::uint32_t id : r.tieIds) PutU32(buf, id);
    }
    PutU32(buf, math::Crc32(buf.data(), buf.size()));

    std::error_code ec;
    if (path.has_parent_path()) std::filesystem::create_directories(path.parent_path(), ec);
    std::ofstream f(path, std::ios::binary | std::ios::trunc);
    if (!f) { err = "dsb dataset: cannot open for writing: " + path.string(); return false; }
    f.write(reinterpret_cast<const char*>(buf.data()), static_cast<std::streamsize>(buf.size()));
    f.close();
    if (!f) { err = "dsb dataset: write failed: " + path.string(); return false; }
    return true;
}

bool LoadDsbDataset(const std::filesystem::path& path, DsbDataset& out, std::string& err) {
    out = DsbDataset{};
    std::ifstream f(path, std::ios::binary);
    if (!f) { err = "dsb dataset: cannot open: " + path.string(); return false; }
    const std::vector<std::uint8_t> buf((std::istreambuf_iterator<char>(f)), std::istreambuf_iterator<char>());

    if (buf.size() < kHeaderBytes + kCrcBytes) { err = "dsb dataset: file truncated (shorter than header)"; return false; }
    if (std::memcmp(buf.data(), kDsbMagic, 8) != 0) { err = "dsb dataset: bad magic"; return false; }

    Reader r{buf.data() + 8, buf.size() - 8 - kCrcBytes};
    DsbDataset ds;
    ds.version = r.U32();
    ds.descriptorDims = r.U32();
    ds.candidateSpace = r.U32();
    const std::uint32_t rowCount = r.U32();
    if (ds.version != kDsbDatasetVersion) { err = "dsb dataset: unsupported version"; return false; }
    if (ds.descriptorDims != kDescriptorV1Dims) { err = "dsb dataset: descriptor dims mismatch"; return false; }
    if (ds.candidateSpace != kCandidateSpace) { err = "dsb dataset: candidate space mismatch"; return false; }

    const std::size_t bodyEnd = buf.size() - kCrcBytes;
    std::uint32_t stored = 0;
    for (int i = 0; i < 4; ++i) stored |= std::uint32_t(buf[bodyEnd + i]) << (8 * i);
    if (math::Crc32(buf.data(), bodyEnd) != stored) { err = "dsb dataset: CRC mismatch (corrupt or truncated)"; return false; }

    r.Bytes(ds.configHash.data(), 32);
    r.Bytes(ds.binarySha256.data(), 32);
    if (rowCount > r.left / kMinRowBytes) { err = "dsb dataset: row count exceeds file size"; return false; }
    ds.rows.reserve(rowCount);
    for (std::uint32_t i = 0; i < rowCount; ++i) {
        if (!r.Has(kFixedRowBytes)) { err = "dsb dataset: row truncated"; return false; }
        DsbRow row;
        r.Bytes(row.sceneId, 16);
        row.face = r.U8();
        r.Bytes(row.sceneHash.data(), 32);
        for (float& d : row.descriptor) d = r.F32();
        const std::uint32_t nSearched = r.U32();
        if (nSearched > r.left / kCostBytes) { err = "dsb dataset: searched count exceeds file size"; return false; }
        row.searched.resize(nSearched);
        bool winnerKnown = false;
        for (DsbCandidateCost& c : row.searched) {
            c.candidateId = r.U32();
            c.rayComposite = r.F64();
            c.cullTests = r.F64();
            c.refused = r.U8();
            if (c.candidateId >= kCandidateSpace) { err = "dsb dataset: candidate id out of range"; return false; }
        }
        if (!r.Has(kRowTailBytes)) { err = "dsb dataset: row tail truncated"; return false; }
        row.winnerCandidate = r.U32();
        row.staticRay = r.F64();
        row.staticCull = r.F64();
        const std::uint32_t nTies = r.U32();
        if (nTies > r.left / 4) { err = "dsb dataset: tie count exceeds file size"; return false; }
        row.tieIds.resize(nTies);
        for (std::uint32_t& id : row.tieIds) {
            id = r.U32();
            if (id >= kCandidateSpace) { err = "dsb dataset: tie id out of range"; return false; }
        }
        for (const DsbCandidateCost& c : row.searched) winnerKnown = winnerKnown || c.candidateId == row.winnerCandidate;
        if (row.winnerCandidate >= kCandidateSpace || !winnerKnown) {
            err = "dsb dataset: winner is not among the searched candidates"; return false;
        }
        if (!ValidateRowChoice(row, err)) return false;
        ds.rows.push_back(std::move(row));
    }
    if (r.left != 0) { err = "dsb dataset: trailing bytes after last row"; return false; }
    out = std::move(ds);
    return true;
}

} // namespace nosp::dsb
