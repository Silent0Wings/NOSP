// Idea 233: region grid, cap and prefix lengths and the knob file (see x233_knobs.hpp). Plan_233_235 sections 2 and 3.1.
// Files are little endian and are read with memcpy (the static_assert below guards the host).

#include "x233_knobs.hpp"

#include "nosp/render/SplatRasterizerRef.hpp"

#include <algorithm>
#include <bit>
#include <cmath>
#include <cstring>
#include <fstream>
#include <iterator>
#include <string>
#include <vector>

namespace x233 {
namespace {

static_assert(std::endian::native == std::endian::little, "x233 knob files are little endian");

constexpr std::uint32_t kKnobMagic = 2332;
constexpr std::uint32_t kKnobVersion = 1;
constexpr std::size_t kKnobHeadBytes = 24;  // magic, version, regionTiles, regions, viewCount, reserved (6 x uint32)

// Shared formula of CapLength and PrefixLength (plan section 2).
std::uint32_t ShareLength(std::uint32_t len, float share) noexcept {
    if (len == 0u || !(share < 1.0f)) {
        return len;
    }
    const double want = std::ceil(static_cast<double>(len) * static_cast<double>(share));
    const auto kept = static_cast<std::uint32_t>(std::max(1.0, want));
    return std::min(len, kept);
}

} // namespace

RegionGrid MakeRegionGrid(int width, int height, int regionTiles) noexcept {
    RegionGrid g;
    g.regionTiles = std::max(1, regionTiles);
    const int tile = nosp::render::kSplatTileSize;
    g.tilesX = width > 0 ? (width + tile - 1) / tile : 0;
    g.tilesY = height > 0 ? (height + tile - 1) / tile : 0;
    g.regionsX = (g.tilesX + g.regionTiles - 1) / g.regionTiles;
    g.regionsY = (g.tilesY + g.regionTiles - 1) / g.regionTiles;
    return g;
}

std::uint32_t CapLength(std::uint32_t len, float share) noexcept { return ShareLength(len, share); }

std::uint32_t PrefixLength(std::uint32_t len, float share) noexcept { return ShareLength(len, share); }

bool KnobTable::Load(const std::string& path, std::string& err) {
    viewId_.clear();
    rows_.clear();
    regions_ = 0;
    regionTiles_ = 0;
    anyPrefix_ = false;

    std::ifstream in(path, std::ios::binary);
    if (!in) {
        err = "cannot open " + path;
        return false;
    }
    const std::vector<unsigned char> bytes((std::istreambuf_iterator<char>(in)), std::istreambuf_iterator<char>());
    if (bytes.size() < kKnobHeadBytes) {
        err = "short knob file: " + path;
        return false;
    }
    std::uint32_t head[6];
    std::memcpy(head, bytes.data(), sizeof head);
    if (head[0] != kKnobMagic) {
        err = "not a knob file: " + path;
        return false;
    }
    if (head[1] != kKnobVersion) {
        err = "knob file version is not 1: " + path;
        return false;
    }
    const std::uint32_t regionTiles = head[2];
    const std::uint32_t regions = head[3];
    const std::uint32_t viewCount = head[4];
    if (regionTiles < 1u || regionTiles > 64u) {
        err = "knob file region tiles outside 1..64: " + path;
        return false;
    }
    if (regions < 1u || regions > static_cast<std::uint32_t>(kMaxRegions)) {
        err = "knob file regions outside 1..64: " + path;
        return false;
    }

    // Record: int64 view id, float32 prefix share, float32 stopT[regions], float32 capFrac[regions]. The expected size
    // is computed in 64 bits (regions <= 64 and viewCount < 2^32, so no overflow).
    const std::uint64_t recordBytes = 8u + 4u + 8u * std::uint64_t{regions};
    const std::uint64_t expect = std::uint64_t{kKnobHeadBytes} + std::uint64_t{viewCount} * recordBytes;
    if (expect != bytes.size()) {
        err = "knob file size does not match its view count: " + path;
        return false;
    }

    const std::size_t n = viewCount;
    const std::size_t nr = regions;
    viewId_.resize(n);
    rows_.resize(n);
    std::size_t pos = kKnobHeadBytes;
    for (std::size_t i = 0; i < n; ++i) {
        std::int64_t id = 0;
        std::memcpy(&id, bytes.data() + pos, sizeof id);
        pos += sizeof id;
        KnobRow& row = rows_[i];
        std::memcpy(&row.prefixFrac, bytes.data() + pos, sizeof(float));
        pos += sizeof(float);
        std::memcpy(row.stopT, bytes.data() + pos, nr * sizeof(float));
        pos += nr * sizeof(float);
        std::memcpy(row.capFrac, bytes.data() + pos, nr * sizeof(float));
        pos += nr * sizeof(float);

        if (i > 0 && id <= viewId_[i - 1]) {
            err = "knob view ids not strictly ascending: " + path;
            viewId_.clear();
            rows_.clear();
            return false;
        }
        viewId_[i] = id;
        // Written as "not in range" tests so that NaN fails them too.
        if (!(row.prefixFrac > 0.0f && row.prefixFrac <= 1.0f)) {
            err = "knob prefix share outside (0, 1]: " + path;
            viewId_.clear();
            rows_.clear();
            return false;
        }
        for (std::size_t r = 0; r < nr; ++r) {
            if (!(row.stopT[r] > 0.0f && row.stopT[r] < 1.0f) || !(row.capFrac[r] > 0.0f && row.capFrac[r] <= 1.0f)) {
                err = "knob stop level outside (0, 1) or cap share outside (0, 1]: " + path;
                viewId_.clear();
                rows_.clear();
                return false;
            }
        }
        anyPrefix_ = anyPrefix_ || row.prefixFrac < 1.0f;
    }

    regions_ = static_cast<int>(regions);
    regionTiles_ = static_cast<int>(regionTiles);
    return true;
}

const KnobRow* KnobTable::Find(long long viewId) const noexcept {
    const auto key = static_cast<std::int64_t>(viewId);
    const auto it = std::lower_bound(viewId_.begin(), viewId_.end(), key);
    if (it == viewId_.end() || *it != key) {
        return nullptr;
    }
    return &rows_[static_cast<std::size_t>(it - viewId_.begin())];
}

int KnobTable::Regions() const noexcept { return regions_; }

int KnobTable::RegionTiles() const noexcept { return regionTiles_; }

std::size_t KnobTable::Size() const noexcept { return rows_.size(); }

bool KnobTable::AnyPrefix() const noexcept { return anyPrefix_; }

} // namespace x233
