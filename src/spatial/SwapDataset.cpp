// `.nospsws` swap-scheduler dataset and Model 5 feature layout v1
// (plan_path_segment_swap_scheduler.md Stage 2 Item 5). The byte layout and the
// feature layout are the contract documented in include/nosp/spatial/SwapDataset.hpp;
// this file only implements them.
//
// WHY EACH PIECE IS SHAPED THIS WAY
//
// * Every field is copied with std::memcpy at its own offset, never by copying
//   a whole struct. The file is then independent of the compiler's struct
//   layout and of std::vector's internals, and the reserved fields are written
//   as explicit zeros.
//
// * Save validates every size before it opens the file, so a refused dataset
//   never leaves a partial file behind. Load validates the header, then the CRC
//   over the whole body, then every count against the bytes that remain, and
//   only then fills the caller's dataset. A rejected file leaves `out` untouched.
//
// * The encoder is allocation-free: it only does float arithmetic and calls
//   std::sin / std::cos in double. The runtime calls it on the worker thread.

#include "nosp/spatial/SwapDataset.hpp"

#include "nosp/spatial/FlatBvhSerialize.hpp"

#include <array>
#include <bit>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <cstring>
#include <fstream>
#include <limits>
#include <span>
#include <utility>

static_assert(std::endian::native == std::endian::little,
              "SwapDataset writes little-endian fields; big-endian hosts need byte swaps.");

namespace nosp::spatial {
namespace {

inline constexpr char kSwapDatasetMagic[8] = {'N', 'O', 'S', 'P', 'S', 'W', 'S', '\0'};
inline constexpr std::uint32_t kSwapDatasetVersion = 1;
inline constexpr std::uint64_t kSwapMaxK = 255;
inline constexpr std::uint64_t kSwapMaxHorizon = 255;

inline constexpr std::size_t kHeaderBytes = 40;       // magic, version, layout, 6 x u32
inline constexpr std::size_t kScalarBytes = 16;       // f64 lambda, f64 frameMs
inline constexpr std::size_t kRowLabelBytes = 4;      // delta, to, active, valid
inline constexpr std::size_t kCrcBytes = 4;

constexpr double kTwoPi = 6.283185307179586476925286766559;

/// Writes little-endian fields into a growing byte vector (Save only).
class ByteWriter {
public:
    explicit ByteWriter(std::vector<std::byte>& buf) noexcept : buf_(buf) {}

    template <class T>
    void Put(T value) {
        const std::size_t off = buf_.size();
        buf_.resize(off + sizeof(T));
        std::memcpy(buf_.data() + off, &value, sizeof(T));
    }

    void PutBytes(std::span<const std::byte> bytes) {
        const std::size_t off = buf_.size();
        buf_.resize(off + bytes.size());
        if (!bytes.empty()) {
            std::memcpy(buf_.data() + off, bytes.data(), bytes.size());
        }
    }

    void PutFloats(const std::vector<float>& v) {
        for (float f : v) {
            Put(f);
        }
    }

    void PutDoubles(const std::vector<double>& v) {
        for (double d : v) {
            Put(d);
        }
    }

private:
    std::vector<std::byte>& buf_;
};

/// Reads little-endian fields from a fixed span. Every read is bounds-checked.
class ByteReader {
public:
    explicit ByteReader(std::span<const std::byte> data) noexcept : data_(data) {}

    [[nodiscard]] std::size_t Remaining() const noexcept { return data_.size() - pos_; }

    /// True when `count` elements of `elemBytes` each fit in the remaining bytes.
    /// Division-based, so it cannot overflow.
    [[nodiscard]] bool Fits(std::uint64_t count, std::uint64_t elemBytes) const noexcept {
        return elemBytes == 0 || count <= static_cast<std::uint64_t>(Remaining()) / elemBytes;
    }

    template <class T>
    [[nodiscard]] bool Get(T& value) noexcept {
        if (Remaining() < sizeof(T)) {
            return false;
        }
        std::memcpy(&value, data_.data() + pos_, sizeof(T));
        pos_ += sizeof(T);
        return true;
    }

    [[nodiscard]] bool Take(std::size_t n, std::span<const std::byte>& out) noexcept {
        if (Remaining() < n) {
            return false;
        }
        out = data_.subspan(pos_, n);
        pos_ += n;
        return true;
    }

    [[nodiscard]] bool GetFloats(std::vector<float>& v, std::size_t count) {
        if (!Fits(count, sizeof(float))) {
            return false;
        }
        v.resize(count);
        for (float& f : v) {
            if (!Get(f)) {
                return false;
            }
        }
        return true;
    }

    [[nodiscard]] bool GetDoubles(std::vector<double>& v, std::size_t count) {
        if (!Fits(count, sizeof(double))) {
            return false;
        }
        v.resize(count);
        for (double& d : v) {
            if (!Get(d)) {
                return false;
            }
        }
        return true;
    }

private:
    std::span<const std::byte> data_;
    std::size_t pos_ = 0;
};

/// Bytes of one dataset row for the given F_in and (H + 1) * K regret cells.
[[nodiscard]] constexpr std::uint64_t RowBytes(std::uint64_t fIn, std::uint64_t regretCells) noexcept {
    return 4u * fIn + kRowLabelBytes + 4u * regretCells;
}

/// Shape rules shared by Save and Load. Returns false with a reason in err.
[[nodiscard]] bool CheckShape(std::uint32_t k, std::uint32_t horizon, std::string& err) {
    if (k == 0 || k > kSwapMaxK) {
        err = "k must be in [1, 255]";
        return false;
    }
    if (horizon > kSwapMaxHorizon) {
        err = "horizon must be <= 255";
        return false;
    }
    return true;
}

} // namespace

void EncodeSwapFeaturesV1(const SwapFeatureInput& in, std::span<float> out) noexcept {
    const std::uint32_t count = SwapFeatureCount(in.k);
    if (out.size() < count) {
        return;
    }

    // Degenerate mesh radius falls back to 1 (also catches NaN).
    const float radius = in.meshRadius > 0.0f ? in.meshRadius : 1.0f;

    // [0..2] camera position relative to the mesh center, in radii.
    out[0] = (in.position.x - in.meshCenter.x) / radius;
    out[1] = (in.position.y - in.meshCenter.y) / radius;
    out[2] = (in.position.z - in.meshCenter.z) / radius;

    // [3..5] unit view direction; zeros when target and position coincide.
    const float dx = in.target.x - in.position.x;
    const float dy = in.target.y - in.position.y;
    const float dz = in.target.z - in.position.z;
    const float len = std::sqrt(dx * dx + dy * dy + dz * dz);
    if (len > 0.0f && std::isfinite(len)) {
        out[3] = dx / len;
        out[4] = dy / len;
        out[5] = dz / len;
    } else {
        out[3] = 0.0f;
        out[4] = 0.0f;
        out[5] = 0.0f;
    }

    // [6..8] displacement since the previous segment start, in radii; zeros at segment 0.
    if (in.hasPrevious) {
        out[6] = (in.position.x - in.previousSegmentPosition.x) / radius;
        out[7] = (in.position.y - in.previousSegmentPosition.y) / radius;
        out[8] = (in.position.z - in.previousSegmentPosition.z) / radius;
    } else {
        out[6] = 0.0f;
        out[7] = 0.0f;
        out[8] = 0.0f;
    }

    // [9] arc position, [10..15] sin/cos of 2 pi u, 4 pi u, 8 pi u (trig in double).
    out[9] = in.arc01;
    const double u = static_cast<double>(in.arc01);
    for (std::uint32_t i = 0; i < 3; ++i) {
        const double angle = kTwoPi * static_cast<double>(1u << i) * u;
        out[10 + 2 * i] = static_cast<float>(std::sin(angle));
        out[11 + 2 * i] = static_cast<float>(std::cos(angle));
    }

    // [16..16+K) active tree one-hot.
    for (std::uint32_t j = 0; j < in.k; ++j) {
        out[16 + j] = (j == in.activeTree) ? 1.0f : 0.0f;
    }

    // [16+K] segments since the last swap, clamped to H and divided by H.
    // H == 0 means every segment is past the horizon, so the feature is 1.
    const std::uint32_t clamped = in.segmentsSinceSwap < in.horizon ? in.segmentsSinceSwap : in.horizon;
    out[16 + in.k] = in.horizon == 0
                         ? 1.0f
                         : static_cast<float>(static_cast<double>(clamped) / static_cast<double>(in.horizon));

    // [17+K] in-flight flag (always 0 in dataset rows).
    out[17 + in.k] = in.inFlight ? 1.0f : 0.0f;
}

bool SwapDataset::Save(const std::filesystem::path& file, std::string& err) const {
    if (!CheckShape(k, horizon, err)) {
        return false;
    }
    if (loadMs.size() != k) {
        err = "loadMs size must equal k";
        return false;
    }

    const std::uint64_t fIn = SwapFeatureCount(k);
    const std::uint64_t kk = k;
    const std::uint64_t nn = n;
    const std::uint64_t regretCells = (static_cast<std::uint64_t>(horizon) + 1u) * kk;

    for (const SwapRun& run : runs) {
        const std::uint64_t frames = run.frames;
        if (run.framesPerSegment.size() != nn) {
            err = "framesPerSegment size must equal n";
            return false;
        }
        if (run.segmentCost.size() != (kk + 1u) * nn) {
            err = "segmentCost size must equal (k + 1) * n";
            return false;
        }
        if (run.frameCost.size() != (kk + 1u) * frames) {
            err = "frameCost size must equal (k + 1) * frames";
            return false;
        }
        if (run.rows.size() != nn * kk) {
            err = "rows size must equal n * k";
            return false;
        }
        for (const SwapRow& row : run.rows) {
            if (row.features.size() != fIn) {
                err = "row features size must equal SwapFeatureCount(k)";
                return false;
            }
            if (row.regret.size() != regretCells) {
                err = "row regret size must equal (horizon + 1) * k";
                return false;
            }
        }
    }

    std::vector<std::byte> buf;
    ByteWriter w(buf);

    // Header.
    w.PutBytes(std::as_bytes(std::span<const char>(kSwapDatasetMagic, sizeof(kSwapDatasetMagic))));
    w.Put(kSwapDatasetVersion);
    w.Put(kSwapFeatureLayout);
    w.Put(k);
    w.Put(n);
    w.Put(horizon);
    w.Put(static_cast<std::uint32_t>(fIn));
    w.Put(static_cast<std::uint32_t>(runs.size()));
    w.Put(std::uint32_t{0});
    w.Put(lambda);
    w.Put(frameMs);
    w.PutDoubles(loadMs);

    std::array<std::byte, kSwapProvenanceBytes> provBytes{};
    EncodeSwapProvenance(prov, provBytes);
    w.PutBytes(provBytes);

    // Runs.
    for (const SwapRun& run : runs) {
        w.Put(static_cast<std::uint32_t>(run.regime));
        w.Put(run.seed);
        w.Put(run.frames);
        w.Put(std::uint32_t{0});
        w.Put(run.oracleJ);
        w.Put(run.bestSingleJ);
        w.Put(run.wholePathJ);
        w.Put(run.greedyJ);
        w.Put(run.lookupJ);
        w.Put(run.bestSingleTree);
        w.Put(run.oracleStallFrames);
        w.Put(run.greedyStallFrames);
        w.Put(run.lookupStallFrames);
        for (std::uint32_t f : run.framesPerSegment) {
            w.Put(f);
        }
        w.PutDoubles(run.segmentCost);
        w.PutDoubles(run.frameCost);
        for (const SwapRow& row : run.rows) {
            w.PutFloats(row.features);
            w.Put(row.labelDelta);
            w.Put(row.labelTo);
            w.Put(row.active);
            w.Put(row.valid);
            w.PutFloats(row.regret);
        }
    }

    // Trailer: CRC32 over every byte above.
    const std::uint32_t crc = FlatBvhCrc32(std::span<const std::byte>(buf.data(), buf.size()));
    w.Put(crc);

    std::ofstream out(file, std::ios::binary | std::ios::out | std::ios::trunc);
    if (!out) {
        err = "cannot open dataset file for writing: " + file.string();
        return false;
    }
    out.write(reinterpret_cast<const char*>(buf.data()), static_cast<std::streamsize>(buf.size()));
    out.close();
    if (!out) {
        err = "failed writing dataset file: " + file.string();
        return false;
    }
    err.clear();
    return true;
}

bool SwapDataset::Load(const std::filesystem::path& file, SwapDataset& out, std::string& err) {
    std::ifstream in(file, std::ios::binary | std::ios::in);
    if (!in) {
        err = "cannot open dataset file: " + file.string();
        return false;
    }
    in.seekg(0, std::ios::end);
    const std::streamoff endPos = in.tellg();
    in.seekg(0, std::ios::beg);
    if (endPos < 0) {
        err = "cannot size dataset file: " + file.string();
        return false;
    }
    std::vector<std::byte> bytes(static_cast<std::size_t>(endPos));
    if (!bytes.empty()) {
        in.read(reinterpret_cast<char*>(bytes.data()), static_cast<std::streamsize>(bytes.size()));
        if (!in) {
            err = "failed reading dataset file: " + file.string();
            return false;
        }
    }

    // Phase A: fixed header fields. Magic, version, layout, F_in, reserved.
    const std::size_t minBytes = kHeaderBytes + kScalarBytes + kSwapProvenanceBytes + kCrcBytes;
    if (bytes.size() < minBytes) {
        err = "dataset file too short";
        return false;
    }
    ByteReader header(std::span<const std::byte>(bytes.data(), bytes.size()));
    std::span<const std::byte> magic;
    std::uint32_t version = 0, layout = 0, kv = 0, nv = 0, hv = 0, fIn = 0, runCount = 0, reserved = 0;
    if (!header.Take(sizeof(kSwapDatasetMagic), magic) ||
        std::memcmp(magic.data(), kSwapDatasetMagic, sizeof(kSwapDatasetMagic)) != 0) {
        err = "bad magic: not a .nospsws file";
        return false;
    }
    if (!header.Get(version) || version != kSwapDatasetVersion) {
        err = "unsupported .nospsws version";
        return false;
    }
    if (!header.Get(layout) || layout != kSwapFeatureLayout) {
        err = "feature layout mismatch";
        return false;
    }
    if (!header.Get(kv) || !header.Get(nv) || !header.Get(hv) || !header.Get(fIn) || !header.Get(runCount) ||
        !header.Get(reserved)) {
        err = "truncated dataset header";
        return false;
    }
    if (reserved != 0) {
        err = "reserved header field is not zero";
        return false;
    }
    if (!CheckShape(kv, hv, err)) {
        return false;
    }
    if (fIn != SwapFeatureCount(kv)) {
        err = "F_in does not match SwapFeatureCount(K)";
        return false;
    }

    // Phase B: CRC over every byte before the trailer.
    const std::size_t bodySize = bytes.size() - kCrcBytes;
    const std::span<const std::byte> body(bytes.data(), bodySize);
    std::uint32_t storedCrc = 0;
    ByteReader trailer(std::span<const std::byte>(bytes.data() + bodySize, kCrcBytes));
    if (!trailer.Get(storedCrc) || FlatBvhCrc32(body) != storedCrc) {
        err = "CRC mismatch: dataset file is corrupt";
        return false;
    }

    // Phase C: decode into a local, bounds-checking every count against the bytes left.
    SwapDataset local;
    local.k = kv;
    local.n = nv;
    local.horizon = hv;

    ByteReader r(body);
    std::span<const std::byte> skip;
    if (!r.Take(kHeaderBytes, skip)) {
        err = "truncated dataset header";
        return false;
    }
    if (!r.Get(local.lambda) || !r.Get(local.frameMs)) {
        err = "truncated dataset scalars";
        return false;
    }
    if (!r.Fits(kv, sizeof(double))) {
        err = "truncated loadMs";
        return false;
    }
    local.loadMs.resize(kv);
    for (double& ms : local.loadMs) {
        if (!r.Get(ms)) {
            err = "truncated loadMs";
            return false;
        }
    }

    std::span<const std::byte> provBytes;
    if (!r.Take(kSwapProvenanceBytes, provBytes) ||
        !DecodeSwapProvenance(provBytes, local.prov)) {
        err = "invalid provenance block";
        return false;
    }

    const std::uint64_t kk = kv;
    const std::uint64_t nn = nv;
    const std::uint64_t regretCells = (static_cast<std::uint64_t>(hv) + 1u) * kk;
    const std::uint64_t rowBytes = RowBytes(fIn, regretCells);

    for (std::uint32_t ri = 0; ri < runCount; ++ri) {
        SwapRun run;
        std::uint32_t regime = 0, runReserved = 0;
        if (!r.Get(regime) || !r.Get(run.seed) || !r.Get(run.frames) || !r.Get(runReserved)) {
            err = "truncated run header";
            return false;
        }
        if (regime > static_cast<std::uint32_t>(SwapRegime::R2Test) || runReserved != 0) {
            err = "invalid run header";
            return false;
        }
        run.regime = static_cast<SwapRegime>(regime);
        if (!r.Get(run.oracleJ) || !r.Get(run.bestSingleJ) || !r.Get(run.wholePathJ) || !r.Get(run.greedyJ) ||
            !r.Get(run.lookupJ)) {
            err = "truncated run costs";
            return false;
        }
        if (!r.Get(run.bestSingleTree) || !r.Get(run.oracleStallFrames) || !r.Get(run.greedyStallFrames) ||
            !r.Get(run.lookupStallFrames)) {
            err = "truncated run stall counts";
            return false;
        }

        if (!r.Fits(nn, sizeof(std::uint32_t))) {
            err = "truncated framesPerSegment";
            return false;
        }
        run.framesPerSegment.resize(static_cast<std::size_t>(nn));
        for (std::uint32_t& f : run.framesPerSegment) {
            if (!r.Get(f)) {
                err = "truncated framesPerSegment";
                return false;
            }
        }

        if (!r.GetDoubles(run.segmentCost, static_cast<std::size_t>((kk + 1u) * nn))) {
            err = "truncated segmentCost";
            return false;
        }
        if (!r.GetDoubles(run.frameCost, static_cast<std::size_t>((kk + 1u) * run.frames))) {
            err = "truncated frameCost";
            return false;
        }

        const std::uint64_t rowCount = nn * kk;
        if (!r.Fits(rowCount, rowBytes)) {
            err = "truncated rows";
            return false;
        }
        run.rows.resize(static_cast<std::size_t>(rowCount));
        for (SwapRow& row : run.rows) {
            if (!r.GetFloats(row.features, static_cast<std::size_t>(fIn)) ||
                !r.Get(row.labelDelta) || !r.Get(row.labelTo) || !r.Get(row.active) || !r.Get(row.valid) ||
                !r.GetFloats(row.regret, static_cast<std::size_t>(regretCells))) {
                err = "truncated row";
                return false;
            }
        }
        local.runs.push_back(std::move(run));
    }

    if (r.Remaining() != 0) {
        err = "trailing bytes before CRC";
        return false;
    }

    out = std::move(local);
    err.clear();
    return true;
}

bool LabelFromRegret(std::span<const float> regret, std::uint32_t k, std::uint32_t horizon, std::uint8_t& delta,
                     std::uint8_t& to) noexcept {
    if (k == 0 || k > kSwapMaxK || horizon > kSwapMaxHorizon) {
        return false;
    }
    const std::uint64_t cells = (static_cast<std::uint64_t>(horizon) + 1u) * k;
    if (regret.size() != cells) {
        return false;
    }

    // Scan order (SwapDataset.hpp): the "no swap" block d = H first, then d = 0..H-1,
    // each k_to ascending. Strict < keeps the first minimum, so an exact tie goes to
    // "no swap", then to the lower d, then to the lower k_to. The block d = H is the
    // last k entries of the flat layout; j < k visits it, j >= k visits [0, H * k).
    const std::size_t noSwap = static_cast<std::size_t>(horizon) * k;
    bool found = false;
    float best = std::numeric_limits<float>::infinity();
    std::size_t bestIndex = 0;
    for (std::size_t j = 0; j < regret.size(); ++j) {
        const std::size_t i = j < k ? noSwap + j : j - k;
        const float v = regret[i];
        if (std::isfinite(v) && (!found || v < best)) {
            found = true;
            best = v;
            bestIndex = i;
        }
    }
    if (!found) {
        return false;
    }

    delta = static_cast<std::uint8_t>(bestIndex / k);
    to = static_cast<std::uint8_t>(bestIndex % k);
    return true;
}

} // namespace nosp::spatial
