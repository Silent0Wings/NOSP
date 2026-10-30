// Idea 34 Stage 3 Item 1: dsb_dataset_file.
#include "nosp/dsb/DsbDatasetFile.hpp"
#include "nosp/math/Crc32.hpp"

#include <cstdio>
#include <cstring>
#include <fstream>
#include <iterator>

using namespace nosp::dsb;
namespace fs = std::filesystem;

static int g_fails = 0;
#define CHECK(c) do { if (!(c)) { std::printf("FAIL line %d: %s\n", __LINE__, #c); ++g_fails; } } while (0)

// Offsets inside the file for row 0 (header = 88 bytes: 8 magic + 4*4 + 32 + 32).
constexpr std::size_t kRow0 = 8 + 16 + 64;
constexpr std::size_t kSearchedCountOff = kRow0 + 16 + 1 + 32 + 140;
constexpr std::size_t kFirstCandOff = kSearchedCountOff + 4;

static DsbDataset Make() {
    DsbDataset ds;
    for (std::size_t i = 0; i < 32; ++i) { ds.configHash[i] = std::uint8_t(i); ds.binarySha256[i] = std::uint8_t(255 - i); }
    for (int r = 0; r < 3; ++r) {
        DsbRow row;
        std::snprintf(row.sceneId, sizeof(row.sceneId), "S%02d", r + 1);
        row.face = std::uint8_t(r);
        for (std::size_t i = 0; i < 32; ++i) row.sceneHash[i] = std::uint8_t(i * (r + 1));
        for (std::size_t i = 0; i < row.descriptor.size(); ++i) row.descriptor[i] = 0.25f * float(i) - float(r) + 0.1f;
        for (std::uint32_t c = 0; c < 5u + r; ++c)
            row.searched.push_back({c * 100 + 7, 1000.5 + c + r, 20.25 * c, std::uint8_t(c == 3)});
        row.winnerCandidate = row.searched[0].candidateId;
        row.staticRay = 1234.5; row.staticCull = 99.5;
        // costs ascend with c (c==3 refused): winner = searched[0]; searched[1] is within 0.1 % -> tie set {7, 107}
        row.tieIds = {row.searched[0].candidateId, row.searched[1].candidateId};
        ds.rows.push_back(row);
    }
    return ds;
}
static std::vector<char> Slurp(const fs::path& p) {
    std::ifstream f(p, std::ios::binary);
    return {std::istreambuf_iterator<char>(f), std::istreambuf_iterator<char>()};
}
static void Spit(const fs::path& p, const std::vector<char>& b) {
    std::ofstream f(p, std::ios::binary | std::ios::trunc);
    f.write(b.data(), std::streamsize(b.size()));
}
static void Refresh(std::vector<char>& b) {   // recompute trailer CRC
    const std::uint32_t c = nosp::math::Crc32(b.data(), b.size() - 4);
    for (int i = 0; i < 4; ++i) b[b.size() - 4 + i] = char(c >> (8 * i));
}
static bool Has(const std::string& s, const char* sub) { return s.find(sub) != std::string::npos; }

int main() {
    const fs::path dir = fs::path(".") / "dsb_dataset_test_tmp";
    fs::create_directories(dir);
    const fs::path a = dir / "a.nospdsb", b = dir / "b.nospdsb", bad = dir / "bad.nospdsb";
    std::string err;

    const DsbDataset ds = Make();
    CHECK(SaveDsbDataset(a, ds, err));
    DsbDataset back;
    CHECK(LoadDsbDataset(a, back, err));
    CHECK(back.rows.size() == 3 && back.version == 1 && back.descriptorDims == 35 && back.candidateSpace == 870);
    CHECK(back.configHash == ds.configHash && back.binarySha256 == ds.binarySha256);
    for (std::size_t i = 0; i < 3 && i < back.rows.size(); ++i) {
        const DsbRow &x = ds.rows[i], &y = back.rows[i];
        CHECK(std::memcmp(x.sceneId, y.sceneId, 16) == 0 && x.face == y.face && x.sceneHash == y.sceneHash);
        CHECK(std::memcmp(x.descriptor.data(), y.descriptor.data(), sizeof(float) * 35) == 0);
        CHECK(x.searched.size() == y.searched.size());
        for (std::size_t k = 0; k < x.searched.size() && k < y.searched.size(); ++k) {
            CHECK(x.searched[k].candidateId == y.searched[k].candidateId && x.searched[k].refused == y.searched[k].refused);
            CHECK(x.searched[k].rayComposite == y.searched[k].rayComposite && x.searched[k].cullTests == y.searched[k].cullTests);
        }
        CHECK(x.winnerCandidate == y.winnerCandidate && x.staticRay == y.staticRay && x.staticCull == y.staticCull);
        CHECK(x.tieIds == y.tieIds);
    }
    CHECK(SaveDsbDataset(b, back, err));
    CHECK(Slurp(a) == Slurp(b));   // bit-identical re-save

    const std::vector<char> good = Slurp(a);
    CHECK(std::memcmp(good.data(), "NOSPDSB\0", 8) == 0);

    { auto c = good; c[good.size() / 2] ^= 0x40; Spit(bad, c); DsbDataset o; CHECK(!LoadDsbDataset(bad, o, err)); CHECK(Has(err, "CRC")); }
    { auto c = good; c.back() ^= 1; Spit(bad, c); DsbDataset o; CHECK(!LoadDsbDataset(bad, o, err)); }
    { auto c = good; c[0] = 'X'; Refresh(c); Spit(bad, c); DsbDataset o; CHECK(!LoadDsbDataset(bad, o, err)); CHECK(Has(err, "magic")); }
    { auto c = good; c[8] = 2; Refresh(c); Spit(bad, c); DsbDataset o; CHECK(!LoadDsbDataset(bad, o, err)); CHECK(Has(err, "version")); }
    { auto c = good; c[12] = 36; Refresh(c); Spit(bad, c); DsbDataset o; CHECK(!LoadDsbDataset(bad, o, err)); CHECK(Has(err, "dims")); }
    { auto c = good; c[16] = 0x67; Refresh(c); Spit(bad, c); DsbDataset o; CHECK(!LoadDsbDataset(bad, o, err)); CHECK(Has(err, "candidate space")); }
    // Truncation at many cut points, with and without a refreshed CRC.
    for (std::size_t cut : {std::size_t(0), std::size_t(7), std::size_t(50), std::size_t(111), std::size_t(112),
                            std::size_t(200), good.size() / 2, good.size() - 5, good.size() - 4, good.size() - 1}) {
        auto c = good; c.resize(cut); Spit(bad, c);
        DsbDataset o; CHECK(!LoadDsbDataset(bad, o, err));
        if (c.size() >= 4) { Refresh(c); Spit(bad, c); CHECK(!LoadDsbDataset(bad, o, err)); }
    }
    // Huge rowCount / searchedCount with valid CRC: refused by size checks.
    { auto c = good; c[20] = c[21] = c[22] = static_cast<char>(-1); c[23] = char(0x7F); Refresh(c); Spit(bad, c);
      DsbDataset o; CHECK(!LoadDsbDataset(bad, o, err)); }
    { auto c = good; for (int i = 0; i < 4; ++i) c[kSearchedCountOff + i] = static_cast<char>(-1); Refresh(c); Spit(bad, c);
      DsbDataset o; CHECK(!LoadDsbDataset(bad, o, err)); }
    // Trailing bytes before the CRC.
    { auto c = good; c.insert(c.end() - 4, 3, char(0)); Refresh(c); Spit(bad, c); DsbDataset o; CHECK(!LoadDsbDataset(bad, o, err)); }
    { DsbDataset o; CHECK(!LoadDsbDataset(dir / "nope.nospdsb", o, err)); }

    // Candidate id out of range: refused on Save and on Load (hand-patched file, valid CRC).
    { DsbDataset x = Make(); x.rows[0].searched[2].candidateId = 870; CHECK(!SaveDsbDataset(bad, x, err)); CHECK(Has(err, "out of range")); }
    { auto c = good; c[kFirstCandOff] = char(870 & 0xFF); c[kFirstCandOff + 1] = char(870 >> 8); Refresh(c); Spit(bad, c);
      DsbDataset o; CHECK(!LoadDsbDataset(bad, o, err)); CHECK(Has(err, "out of range")); }
    // Winner not among searched: Save and Load.
    { DsbDataset x = Make(); x.rows[0].searched.clear(); x.rows[0].searched.push_back({1, 1, 1, 0});
      CHECK(!SaveDsbDataset(bad, x, err)); CHECK(Has(err, "winner")); }
    { auto c = good; const std::size_t off = kFirstCandOff + 5 * 21;   // row 0 winner field
      c[off] = 1; c[off + 1] = 0; Refresh(c); Spit(bad, c);
      DsbDataset o; CHECK(!LoadDsbDataset(bad, o, err)); CHECK(Has(err, "winner")); if (!Has(err, "winner")) std::printf("err=%s\n", err.c_str()); }
    { DsbDataset x = Make(); x.rows[1].tieIds.push_back(870); CHECK(!SaveDsbDataset(bad, x, err)); }
    { DsbDataset x = Make(); x.descriptorDims = 34; CHECK(!SaveDsbDataset(bad, x, err)); }
    // Winner / tie-set consistency (Save and Load). Row 0: ids 7,107,207,307(refused),407; winner 7; ties {7,107}.
    constexpr std::size_t kRow0Cand = kFirstCandOff;                       // candidate k at +21*k (id,ray,cull,refused)
    constexpr std::size_t kRow0Tail = kFirstCandOff + 5 * 21;              // winner u32, staticRay, staticCull, tieCount
    constexpr std::size_t kRow0Ties = kRow0Tail + 4 + 8 + 8 + 4;
    // (a) winner is a refused candidate
    { DsbDataset x = Make(); x.rows[0].searched[0].refused = 1; CHECK(!SaveDsbDataset(bad, x, err)); CHECK(Has(err, "refused")); }
    { auto c = good; c[kRow0Cand + 20] = 1; Refresh(c); Spit(bad, c);
      DsbDataset o; CHECK(!LoadDsbDataset(bad, o, err)); CHECK(Has(err, "refused")); }
    // (b) winner is not the argmin among non-refused candidates (a worse candidate named winner, or a cheaper one exists)
    { DsbDataset x = Make(); x.rows[0].winnerCandidate = x.rows[0].searched[2].candidateId;
      x.rows[0].tieIds = {x.rows[0].winnerCandidate};
      CHECK(!SaveDsbDataset(bad, x, err)); CHECK(Has(err, "lowest-cost")); }
    { auto c = good; c[kRow0Tail] = static_cast<char>(-49) /* byte 207 */; c[kRow0Tail + 1] = 0; Refresh(c); Spit(bad, c);   // winner id 7 -> 207
      DsbDataset o; CHECK(!LoadDsbDataset(bad, o, err)); CHECK(Has(err, "lowest-cost")); }
    { DsbDataset x = Make(); x.rows[0].searched[2].rayComposite = 10.0;   // cheaper non-refused candidate than the winner
      CHECK(!SaveDsbDataset(bad, x, err)); CHECK(Has(err, "lowest-cost")); }
    // equal-cost tie: the winner must be the lowest id
    { DsbDataset x = Make(); x.rows[0].searched[1].rayComposite = x.rows[0].searched[0].rayComposite;
      x.rows[0].winnerCandidate = x.rows[0].searched[1].candidateId;   // 107 wins over 7 at equal cost -> refused
      CHECK(!SaveDsbDataset(bad, x, err)); CHECK(Has(err, "lowest-cost")); }
    // a refused candidate that is cheaper does not count against the winner
    { DsbDataset x = Make(); x.rows[0].searched[4].rayComposite = 1.0; x.rows[0].searched[4].refused = 1;
      CHECK(SaveDsbDataset(bad, x, err)); }
    // (c) tie set must be exactly the non-refused candidates within 0.1 % (winner included)
    { DsbDataset x = Make(); x.rows[0].tieIds = {107u}; CHECK(!SaveDsbDataset(bad, x, err)); CHECK(Has(err, "tie set")); }          // no winner
    { DsbDataset x = Make(); x.rows[0].tieIds = {7u}; CHECK(!SaveDsbDataset(bad, x, err)); CHECK(Has(err, "tie set")); }            // missing member
    { DsbDataset x = Make(); x.rows[0].tieIds = {7u, 107u, 207u}; CHECK(!SaveDsbDataset(bad, x, err)); CHECK(Has(err, "tie set")); } // outside 0.1 %
    { DsbDataset x = Make(); x.rows[0].tieIds = {7u, 107u, 107u}; CHECK(!SaveDsbDataset(bad, x, err)); CHECK(Has(err, "tie set")); } // duplicate
    { DsbDataset x = Make(); x.rows[0].tieIds = {7u, 107u, 307u}; CHECK(!SaveDsbDataset(bad, x, err)); CHECK(Has(err, "tie set")); } // refused member
    { DsbDataset x = Make(); x.rows[0].tieIds.clear(); CHECK(!SaveDsbDataset(bad, x, err)); CHECK(Has(err, "tie set")); }
    { auto c = good; c[kRow0Ties] = static_cast<char>(-49) /* byte 207 */; Refresh(c); Spit(bad, c);   // first tie id 7 -> 207
      DsbDataset o; CHECK(!LoadDsbDataset(bad, o, err)); CHECK(Has(err, "tie set")); }
    // a tie list in any order is accepted when it is the right set
    { DsbDataset x = Make(); x.rows[0].tieIds = {107u, 7u}; CHECK(SaveDsbDataset(bad, x, err)); }
    // eval rows ("<id>@E"): static baseline may beat the winner; only structure is checked (2 searched entries)
    { DsbDataset x = Make(); DsbRow& r = x.rows[0];
      std::snprintf(r.sceneId, sizeof(r.sceneId), "S01@E");
      r.searched = {{7, 10.0, 1.0, 0}, {107, 20.0, 1.0, 0}}; r.winnerCandidate = 107; r.tieIds = {107u};
      CHECK(SaveDsbDataset(bad, x, err));
      DsbDataset o; CHECK(LoadDsbDataset(bad, o, err));
      r.searched.push_back({207, 30.0, 1.0, 0}); CHECK(!SaveDsbDataset(bad, x, err)); CHECK(Has(err, "exactly 2")); }
    // Empty dataset round-trips.
    { DsbDataset e; CHECK(SaveDsbDataset(a, e, err)); DsbDataset o; CHECK(LoadDsbDataset(a, o, err) && o.rows.empty()); }

    std::error_code ec; fs::remove_all(dir, ec);
    std::printf(g_fails ? "test_dsb_dataset_file: %d FAILED\n" : "test_dsb_dataset_file: all passed\n", g_fails);
    return g_fails ? 1 : 0;
}
