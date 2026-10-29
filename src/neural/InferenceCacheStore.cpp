#include "nosp/neural/InferenceCacheStore.hpp"

#include "nosp/math/Crc32.hpp"
#include "nosp/spatial/DatasetProvenance.hpp" // ComputeFileSha256Hex

#include <algorithm>
#include <array>
#include <bit>
#include <cmath>
#include <cstdio>
#include <fstream>
#include <functional>
#include <iterator>
#include <system_error>
#include <utility>

namespace nosp::neural {

namespace {

constexpr std::array<std::uint8_t, 8> kMagic{ 'N', 'O', 'S', 'P', 'C', 'A', 'C', 'H' };
constexpr std::size_t kMagicBytes = 8;
constexpr std::size_t kCrcBytes = 4;
constexpr std::uint32_t kMaxShells = 4096; // sanity bound on the header, far above any real grid

class Writer {
public:
    explicit Writer(std::vector<std::uint8_t>& out) : out_(out) {}
    void Bytes(const std::uint8_t* p, std::size_t n) { out_.insert(out_.end(), p, p + n); }
    void U8(std::uint8_t v) { out_.push_back(v); }
    void U32(std::uint32_t v) {
        for (unsigned i = 0; i < 4; ++i) out_.push_back(static_cast<std::uint8_t>(v >> (8u * i)));
    }
    void F32(float v) { U32(std::bit_cast<std::uint32_t>(v)); }
    void Vec3(const Vector3& v) { F32(v.x); F32(v.y); F32(v.z); }

private:
    std::vector<std::uint8_t>& out_;
};

// Callers check Has(n) before reading; the accessors do not bounds-check per byte.
class Reader {
public:
    explicit Reader(std::span<const std::uint8_t> bytes) : bytes_(bytes) {}
    [[nodiscard]] std::size_t Remaining() const noexcept { return bytes_.size() - pos_; }
    [[nodiscard]] bool Has(std::size_t n) const noexcept { return n <= Remaining(); }
    void Skip(std::size_t n) noexcept { pos_ += n; }
    std::uint8_t U8() noexcept { return bytes_[pos_++]; }
    std::uint32_t U32() noexcept {
        std::uint32_t v = 0;
        for (unsigned i = 0; i < 4; ++i) v |= static_cast<std::uint32_t>(bytes_[pos_++]) << (8u * i);
        return v;
    }
    float F32() noexcept { return std::bit_cast<float>(U32()); }
    Vector3 Vec3() noexcept {
        Vector3 v{};
        v.x = F32();
        v.y = F32();
        v.z = F32();
        return v;
    }
    void Digest(Sha256Digest& d) noexcept {
        for (auto& b : d) b = bytes_[pos_++];
    }

private:
    std::span<const std::uint8_t> bytes_;
    std::size_t pos_ = 0;
};

[[nodiscard]] bool AllFinite(const Vector3& v) noexcept {
    return std::isfinite(v.x) && std::isfinite(v.y) && std::isfinite(v.z);
}

// Replays stored answers in call order. PopulatedInferenceCache::Populate calls
// encode and then Predict once per pose, in pose order, so the i-th Predict
// returns the i-th stored entry.
class ReplayPredictor final : public SplitPredictor {
public:
    explicit ReplayPredictor(const std::vector<InferenceCacheEntry>& entries) : entries_(entries) {}

    bool Predict(std::span<const float> /*features*/, SplitPrediction& out) override {
        if (next_ >= entries_.size()) return false;
        const InferenceCacheEntry& e = entries_[next_++];
        out = SplitPrediction{};
        out.valid = e.valid;
        out.axis = e.axis;
        out.offset = e.offset;
        if (e.axisLogitCount == 3) {
            out.axisLogits = e.axisLogits;
            out.axisLogitCount = 3;
        }
        return true;
    }

    [[nodiscard]] const char* Name() const noexcept override { return "inference-cache-store-replay"; }

private:
    const std::vector<InferenceCacheEntry>& entries_;
    std::size_t next_ = 0;
};

int HexNibble(char c) noexcept {
    if (c >= '0' && c <= '9') return c - '0';
    if (c >= 'a' && c <= 'f') return c - 'a' + 10;
    if (c >= 'A' && c <= 'F') return c - 'A' + 10;
    return -1;
}

} // namespace

// ---------------------------------------------------------------------------
// Binary format
// ---------------------------------------------------------------------------

std::vector<std::uint8_t> SerializeInferenceCacheStore(const InferenceCacheStore& store) {
    std::vector<std::uint8_t> out;
    out.reserve(kMagicBytes + 4 * 4 + store.grid.radiusScales.size() * 4 + 24 + 16 + 64 + 4 +
                store.entries.size() * kInferenceCacheEntryBytes + kCrcBytes);
    Writer w(out);

    w.Bytes(kMagic.data(), kMagic.size());
    w.U32(kInferenceCacheFormatVersion);
    w.U32(store.grid.directions);
    w.U32(static_cast<std::uint32_t>(store.grid.radiusScales.size()));
    for (const float r : store.grid.radiusScales) w.F32(r);
    w.Vec3(store.grid.orbitBounds.min);
    w.Vec3(store.grid.orbitBounds.max);
    w.Vec3(store.grid.encoderBounds.center);
    w.F32(store.grid.encoderBounds.radius);
    w.Bytes(store.fingerprint.dataset.data(), kInferenceCacheDigestBytes);
    w.Bytes(store.fingerprint.model.data(), kInferenceCacheDigestBytes);
    w.U32(static_cast<std::uint32_t>(store.entries.size()));
    for (const InferenceCacheEntry& e : store.entries) {
        w.Vec3(e.position);
        w.Vec3(e.target);
        w.U8(e.valid ? 1 : 0);
        w.U8(static_cast<std::uint8_t>(e.axis));
        w.U8(e.axisLogitCount);
        w.F32(e.offset);
        for (const float l : e.axisLogits) w.F32(l);
    }

    const std::uint32_t crc = nosp::math::Crc32(std::span<const std::uint8_t>(out.data(), out.size()));
    w.U32(crc);
    return out;
}

bool ParseInferenceCacheStore(std::span<const std::uint8_t> bytes,
                              const InferenceCacheFingerprint& expected,
                              InferenceCacheStore& out,
                              std::string& error) {
    error.clear();
    constexpr std::size_t kFixedHead = kMagicBytes + 4 + 4 + 4; // magic, version, directions, shellCount
    if (bytes.size() < kFixedHead + kCrcBytes) {
        error = "refused: store truncated (shorter than the fixed header)";
        return false;
    }
    if (!std::equal(kMagic.begin(), kMagic.end(), bytes.begin())) {
        error = "refused: bad magic (not a NOSPCACH store)";
        return false;
    }
    Reader head(bytes.first(kMagicBytes + 4));
    head.Skip(kMagicBytes);
    if (head.U32() != kInferenceCacheFormatVersion) {
        error = "refused: unsupported store format version";
        return false;
    }

    const std::size_t bodySize = bytes.size() - kCrcBytes;
    Reader trailer(bytes.subspan(bodySize));
    const std::uint32_t storedCrc = trailer.U32();
    if (nosp::math::Crc32(bytes.first(bodySize)) != storedCrc) {
        error = "refused: CRC-32 mismatch (corrupt store)";
        return false;
    }

    Reader r(bytes.first(bodySize));
    r.Skip(kMagicBytes + 4);
    if (!r.Has(8)) {
        error = "refused: store truncated (grid header)";
        return false;
    }
    const std::uint32_t directions = r.U32();
    const std::uint32_t shells = r.U32();
    if (directions == 0 || shells == 0 || shells > kMaxShells) {
        error = "refused: malformed grid header (directions or shell count)";
        return false;
    }
    // Radii, bounds, digests and the entry count, all still ahead of the payload.
    const std::size_t fixedTail = static_cast<std::size_t>(shells) * 4 + 24 + 16 +
                                  2 * kInferenceCacheDigestBytes + 4;
    if (!r.Has(fixedTail)) {
        error = "refused: store truncated (grid parameters)";
        return false;
    }

    InferenceCacheGridParams grid;
    grid.directions = directions;
    grid.radiusScales.resize(shells);
    for (float& s : grid.radiusScales) s = r.F32();
    grid.orbitBounds.min = r.Vec3();
    grid.orbitBounds.max = r.Vec3();
    grid.encoderBounds.center = r.Vec3();
    grid.encoderBounds.radius = r.F32();

    InferenceCacheFingerprint fingerprint;
    r.Digest(fingerprint.dataset);
    r.Digest(fingerprint.model);
    const std::uint32_t entryCount = r.U32();

    if (fingerprint.dataset != expected.dataset) {
        error = "refused: stale store (dataset fingerprint differs from the expected one)";
        return false;
    }
    if (fingerprint.model != expected.model) {
        error = "refused: stale store (model fingerprint differs from the expected one)";
        return false;
    }

    if (static_cast<std::uint64_t>(entryCount) != static_cast<std::uint64_t>(directions) * shells) {
        error = "refused: malformed store (entry count is not directions x shells)";
        return false;
    }
    if (static_cast<std::uint64_t>(r.Remaining()) !=
        static_cast<std::uint64_t>(entryCount) * kInferenceCacheEntryBytes) {
        error = "refused: malformed store (entry payload size)";
        return false;
    }

    std::vector<InferenceCacheEntry> entries(entryCount);
    for (InferenceCacheEntry& e : entries) {
        e.position = r.Vec3();
        e.target = r.Vec3();
        const std::uint8_t valid = r.U8();
        const std::uint8_t axis = r.U8();
        e.axisLogitCount = r.U8();
        e.offset = r.F32();
        for (float& l : e.axisLogits) l = r.F32();

        if (valid > 1 || (e.axisLogitCount != 0 && e.axisLogitCount != 3)) {
            error = "refused: malformed entry (valid flag or logit count)";
            return false;
        }
        e.valid = valid == 1;
        e.axis = axis;
        if (e.valid) {
            if (axis > 2 || !std::isfinite(e.offset) || !AllFinite(e.position) || !AllFinite(e.target)) {
                error = "refused: malformed entry (axis or non-finite value on a valid entry)";
                return false;
            }
        }
    }

    out.grid = std::move(grid);
    out.fingerprint = fingerprint;
    out.entries = std::move(entries);
    return true;
}

bool WriteInferenceCacheStore(const std::filesystem::path& path,
                              const InferenceCacheStore& store,
                              std::string& error) {
    error.clear();
    const std::vector<std::uint8_t> bytes = SerializeInferenceCacheStore(store);
    if (path.has_parent_path()) {
        std::error_code ec;
        std::filesystem::create_directories(path.parent_path(), ec);
        if (ec) {
            error = "refused: cannot create the store's parent directory";
            return false;
        }
    }
    std::ofstream out(path, std::ios::binary | std::ios::trunc);
    if (!out) {
        error = "refused: cannot open the store file for writing";
        return false;
    }
    out.write(reinterpret_cast<const char*>(bytes.data()), static_cast<std::streamsize>(bytes.size()));
    out.close();
    if (!out) {
        error = "refused: store write failed";
        return false;
    }
    return true;
}

bool ReadInferenceCacheStore(const std::filesystem::path& path,
                             const InferenceCacheFingerprint& expected,
                             InferenceCacheStore& out,
                             std::string& error) {
    error.clear();
    std::ifstream in(path, std::ios::binary);
    if (!in) {
        error = "refused: cannot open the store file";
        return false;
    }
    const std::vector<std::uint8_t> bytes((std::istreambuf_iterator<char>(in)),
                                          std::istreambuf_iterator<char>());
    return ParseInferenceCacheStore(std::span<const std::uint8_t>(bytes.data(), bytes.size()),
                                    expected, out, error);
}

// ---------------------------------------------------------------------------
// Bridge to the in-memory cache
// ---------------------------------------------------------------------------

bool MakeInferenceCacheStore(const BatchPopulateConfig& config,
                             const BatchPopulateResult& result,
                             const InferenceCacheFingerprint& fingerprint,
                             InferenceCacheStore& out,
                             std::string& error) {
    error.clear();
    if (!result.ok) {
        error = "refused: populate result is not ok";
        return false;
    }
    if (config.orbit.count < 1 || config.orbit.radiusScales.empty()) {
        error = "refused: grid has no directions or no shells";
        return false;
    }
    const std::size_t expected = static_cast<std::size_t>(config.orbit.count) * config.orbit.radiusScales.size();
    if (result.poses.size() != expected || result.predictions.size() != expected) {
        error = "refused: populate result does not match the grid size";
        return false;
    }

    InferenceCacheStore store;
    store.grid.directions = static_cast<std::uint32_t>(config.orbit.count);
    store.grid.radiusScales = config.orbit.radiusScales;
    store.grid.orbitBounds = config.orbitBounds;
    store.grid.encoderBounds = config.encoderBounds;
    store.fingerprint = fingerprint;
    store.entries.reserve(expected);
    for (std::size_t i = 0; i < expected; ++i) {
        const auto& pose = result.poses[i];
        const SplitPrediction& prediction = result.predictions[i];
        InferenceCacheEntry e;
        e.position = pose.camera.position; // the fields PopulatePoseGrid encoded and the cache keys on
        e.target = pose.camera.target;
        if (prediction.valid) {
            e.valid = true;
            e.axis = prediction.axis;
            e.offset = prediction.offset;
            if (prediction.axisLogitCount == 3) {
                e.axisLogits = prediction.axisLogits;
                e.axisLogitCount = 3;
            }
        }
        store.entries.push_back(e);
    }
    out = std::move(store);
    return true;
}

bool PopulateCacheFromStore(const InferenceCacheStore& store,
                            PopulatedInferenceCache& cache,
                            std::string& error) {
    error.clear();
    std::vector<Camera3D> poses;
    poses.reserve(store.entries.size());
    std::size_t validCount = 0;
    for (const InferenceCacheEntry& e : store.entries) {
        Camera3D camera{};
        camera.position = e.position;
        camera.target = e.target;
        camera.up = Vector3{ 0.0f, 1.0f, 0.0f };
        camera.fovy = 45.0f;
        camera.projection = CAMERA_PERSPECTIVE;
        poses.push_back(camera);
        if (e.valid) ++validCount;
    }

    ReplayPredictor replay(store.entries);
    const PoseFeatureEncoder encode = [](const Camera3D& /*pose*/, std::span<float> row) {
        std::fill(row.begin(), row.end(), 0.0f); // the replay predictor ignores the row
        return true;
    };
    const PopulateReport report =
        cache.Populate(replay, ModelFingerprintKey(store.fingerprint), poses,
                       PoseTensorEncoder::kFourierFeatureDim, encode);
    if (!report.accepted) {
        error = report.refusal;
        return false;
    }
    if (report.stored != validCount || report.collisions != 0) {
        error = "refused: cache did not accept every valid store entry (collision or rejection)";
        return false;
    }
    return true;
}

std::uint64_t ModelFingerprintKey(const InferenceCacheFingerprint& fingerprint) noexcept {
    std::uint64_t key = 0;
    for (std::size_t i = 0; i < 8; ++i) {
        key |= static_cast<std::uint64_t>(fingerprint.model[i]) << (8u * i);
    }
    return key != 0 ? key : 1;
}

bool DigestFromHex(std::string_view hex, Sha256Digest& out) {
    if (hex.size() != 2 * kInferenceCacheDigestBytes) return false;
    Sha256Digest digest{};
    for (std::size_t i = 0; i < kInferenceCacheDigestBytes; ++i) {
        const int hi = HexNibble(hex[2 * i]);
        const int lo = HexNibble(hex[2 * i + 1]);
        if (hi < 0 || lo < 0) return false;
        digest[i] = static_cast<std::uint8_t>((hi << 4) | lo);
    }
    out = digest;
    return true;
}

std::string DigestToHex(const Sha256Digest& digest) {
    static constexpr char kHex[] = "0123456789abcdef";
    std::string s;
    s.reserve(2 * kInferenceCacheDigestBytes);
    for (const std::uint8_t b : digest) {
        s.push_back(kHex[b >> 4]);
        s.push_back(kHex[b & 0x0F]);
    }
    return s;
}

bool ComputeModelDigest(const std::filesystem::path& modelPath, Sha256Digest& out, std::string& error) {
    error.clear();
    std::string hex;
    std::string hashError;
    if (!nosp::spatial::ComputeFileSha256Hex(modelPath, hex, &hashError)) {
        error = "refused: cannot hash the model file: " + hashError;
        return false;
    }
    if (!DigestFromHex(hex, out)) {
        error = "refused: model hash is not 64 hex characters";
        return false;
    }
    return true;
}

// ---------------------------------------------------------------------------
// Heat map
// ---------------------------------------------------------------------------

CellHeat CellHeatOf(const InferenceCacheEntry& entry) noexcept {
    CellHeat heat;
    if (!entry.valid) return heat;
    heat.valid = true;
    heat.axis = entry.axis;
    if (entry.axisLogitCount != 3) {
        heat.margin = -1.0f; // no logits, so no margin
        return heat;
    }
    const float top = std::max({ entry.axisLogits[0], entry.axisLogits[1], entry.axisLogits[2] });
    std::array<float, 3> p{};
    float sum = 0.0f;
    for (std::size_t i = 0; i < 3; ++i) {
        p[i] = std::exp(entry.axisLogits[i] - top);
        sum += p[i];
    }
    for (float& v : p) v /= sum;
    std::sort(p.begin(), p.end(), std::greater<float>());
    heat.margin = std::clamp(p[0] - p[1], 0.0f, 1.0f);
    return heat;
}

std::string RenderHeatmapCsv(const InferenceCacheStore& store) {
    std::string out = "shell,direction,index,valid,axis,offset,margin\n";
    const std::size_t directions = store.grid.directions;
    char line[160];
    for (std::size_t i = 0; i < store.entries.size(); ++i) {
        const InferenceCacheEntry& e = store.entries[i];
        const CellHeat heat = CellHeatOf(e);
        const std::size_t shell = directions != 0 ? i / directions : 0;
        const std::size_t direction = directions != 0 ? i % directions : 0;
        int n = 0;
        if (e.valid) {
            n = std::snprintf(line, sizeof line, "%zu,%zu,%zu,1,%d,%.9g,%.9g\n", shell, direction, i,
                              heat.axis, static_cast<double>(e.offset), static_cast<double>(heat.margin));
        } else {
            n = std::snprintf(line, sizeof line, "%zu,%zu,%zu,0,%d,,%.9g\n", shell, direction, i,
                              heat.axis, static_cast<double>(heat.margin));
        }
        if (n > 0) out.append(line, static_cast<std::size_t>(n));
    }
    return out;
}

bool RenderHeatmapPpm(const InferenceCacheStore& store,
                      int cellPixels,
                      std::vector<std::uint8_t>& outPpm,
                      std::string& error) {
    error.clear();
    outPpm.clear();
    if (cellPixels < 1 || cellPixels > 64) {
        error = "refused: cellPixels outside [1, 64]";
        return false;
    }
    if (store.grid.directions == 0 || store.grid.radiusScales.empty()) {
        error = "refused: empty grid";
        return false;
    }
    const std::size_t directions = store.grid.directions;
    const std::size_t shells = store.grid.radiusScales.size();
    if (store.entries.size() != directions * shells) {
        error = "refused: entry count does not match the grid";
        return false;
    }

    const std::size_t cell = static_cast<std::size_t>(cellPixels);
    const std::size_t width = directions * cell;
    const std::size_t height = shells * cell;
    const std::string header = "P6\n" + std::to_string(width) + " " + std::to_string(height) + "\n255\n";
    outPpm.reserve(header.size() + width * height * 3);
    outPpm.assign(header.begin(), header.end());

    // X red, Y green, Z blue; blended toward grey by the margin.
    constexpr std::array<std::array<float, 3>, 3> kAxisColour{ {
        { 220.0f, 60.0f, 60.0f },
        { 60.0f, 180.0f, 80.0f },
        { 70.0f, 120.0f, 230.0f },
    } };
    constexpr float kGrey = 30.0f;

    for (std::size_t y = 0; y < height; ++y) {
        const std::size_t shell = y / cell;
        for (std::size_t x = 0; x < width; ++x) {
            const std::size_t direction = x / cell;
            const CellHeat heat = CellHeatOf(store.entries[shell * directions + direction]);
            std::uint8_t rgb[3] = { 0, 0, 0 };
            if (heat.valid && heat.axis >= 0 && heat.axis <= 2) {
                const float m = std::clamp(heat.margin < 0.0f ? 0.0f : heat.margin, 0.0f, 1.0f);
                const auto& base = kAxisColour[static_cast<std::size_t>(heat.axis)];
                for (std::size_t k = 0; k < 3; ++k) {
                    const long v = std::lround(base[k] * m + kGrey * (1.0f - m));
                    rgb[k] = static_cast<std::uint8_t>(std::clamp(v, 0L, 255L));
                }
            }
            outPpm.insert(outPpm.end(), rgb, rgb + 3);
        }
    }
    return true;
}

bool WriteHeatmapCsv(const InferenceCacheStore& store, const std::filesystem::path& path, std::string& error) {
    error.clear();
    const std::string csv = RenderHeatmapCsv(store);
    std::ofstream out(path, std::ios::binary | std::ios::trunc);
    if (!out) {
        error = "refused: cannot open the heat-map CSV for writing";
        return false;
    }
    out.write(csv.data(), static_cast<std::streamsize>(csv.size()));
    out.close();
    if (!out) {
        error = "refused: heat-map CSV write failed";
        return false;
    }
    return true;
}

bool WriteHeatmapPpm(const InferenceCacheStore& store,
                     const std::filesystem::path& path,
                     int cellPixels,
                     std::string& error) {
    std::vector<std::uint8_t> ppm;
    if (!RenderHeatmapPpm(store, cellPixels, ppm, error)) return false;
    std::ofstream out(path, std::ios::binary | std::ios::trunc);
    if (!out) {
        error = "refused: cannot open the heat-map PPM for writing";
        return false;
    }
    out.write(reinterpret_cast<const char*>(ppm.data()), static_cast<std::streamsize>(ppm.size()));
    out.close();
    if (!out) {
        error = "refused: heat-map PPM write failed";
        return false;
    }
    return true;
}

} // namespace nosp::neural
