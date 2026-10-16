#include "nosp/spatial/SwapBucket.hpp"

#include "nosp/spatial/PathRaySet.hpp"
#include "nosp/spatial/PathSegmentation.hpp"
#include "nosp/spatial/PathWeightedBuilder.hpp"
#include "nosp/spatial/SegmentCostMatrix.hpp"
#include "nosp/spatial/SplitConstrainedBuilder.hpp"
#include "nosp/spatial/TraversalKernel.hpp"

#include <algorithm>
#include <array>
#include <bit>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <filesystem>
#include <limits>
#include <string>
#include <system_error>
#include <vector>

#if !defined(_WIN32)
#include <sys/types.h>
#endif

namespace nosp::spatial {

namespace {

constexpr char kBucketMagic[8] = {'N', 'O', 'S', 'P', 'S', 'W', 'B', '\0'};
constexpr char kTreeMagic[8] = {'N', 'O', 'S', 'P', 'F', 'B', 'V', '\0'};
constexpr std::uint32_t kBucketVersion = 1;
constexpr std::size_t kHeaderBytes = 168;      // magic + version + K + N + reserved + provenance
constexpr std::size_t kEntryBytes = 32;
constexpr std::size_t kProvOffset = 24;
constexpr std::uint32_t kWholePathSegment = 0xFFFFFFFFu;
constexpr std::uint32_t kFlagPooled = 0x1u;      ///< bit0: pooled tree kept
constexpr std::uint32_t kFlagWholePath = 0x2u;   ///< bit1: whole-path reference

// ---- little-endian field access -------------------------------------------

void PutU32(std::byte* p, std::uint32_t v) noexcept {
    for (std::size_t i = 0; i < 4; ++i) p[i] = static_cast<std::byte>((v >> (8 * i)) & 0xFFu);
}

void PutU64(std::byte* p, std::uint64_t v) noexcept {
    for (std::size_t i = 0; i < 8; ++i) p[i] = static_cast<std::byte>((v >> (8 * i)) & 0xFFu);
}

std::uint32_t GetU32(const std::byte* p) noexcept {
    std::uint32_t v = 0;
    for (std::size_t i = 0; i < 4; ++i) {
        v |= static_cast<std::uint32_t>(std::to_integer<std::uint8_t>(p[i])) << (8 * i);
    }
    return v;
}

std::uint64_t GetU64(const std::byte* p) noexcept {
    std::uint64_t v = 0;
    for (std::size_t i = 0; i < 8; ++i) {
        v |= static_cast<std::uint64_t>(std::to_integer<std::uint8_t>(p[i])) << (8 * i);
    }
    return v;
}

// ---- file helpers ---------------------------------------------------------

std::FILE* OpenBinary(const std::filesystem::path& p, bool write) {
#if defined(_WIN32)
    std::FILE* f = nullptr;
    if (_wfopen_s(&f, p.c_str(), write ? L"wb" : L"rb") != 0) return nullptr;
    return f;
#else
    return std::fopen(p.c_str(), write ? "wb" : "rb");
#endif
}

bool SeekTo(std::FILE* f, std::uint64_t pos) noexcept {
#if defined(_WIN32)
    return _fseeki64(f, static_cast<__int64>(pos), SEEK_SET) == 0;
#else
    return fseeko(f, static_cast<off_t>(pos), SEEK_SET) == 0;
#endif
}

// ---- selection helpers ----------------------------------------------------

/// Sum of frame costs over one segment, accumulated in frame order.
double SegmentSum(std::span<const double> frameCost, const PathSegment& seg) noexcept {
    double acc = 0.0;
    const std::uint32_t end = seg.firstFrame + seg.frameCount;
    for (std::uint32_t f = seg.firstFrame; f < end; ++f) acc += frameCost[f];
    return acc;
}

} // namespace

PamResult KMedoids(std::span<const double> d, std::uint32_t n, std::uint32_t k) {
    PamResult res;
    if (k == 0 || k > n || d.size() != std::size_t{n} * n) return res;
    for (const double v : d) {
        if (!std::isfinite(v)) return res;
    }

    const std::size_t N = n;
    const std::size_t K = k;
    const double inf = std::numeric_limits<double>::infinity();
    const auto at = [&](std::size_t i, std::size_t s) { return d[i * N + s]; };

    std::vector<std::size_t> med;
    med.reserve(K);
    std::vector<bool> isMed(N, false);
    std::vector<double> nearest(N, inf);

    // BUILD: the first medoid minimizes the total dissimilarity; each next one
    // gives the largest reduction of the summed nearest-medoid distance.
    std::size_t first = 0;
    double bestTotal = inf;
    for (std::size_t i = 0; i < N; ++i) {
        double total = 0.0;
        for (std::size_t s = 0; s < N; ++s) total += at(i, s);
        if (total < bestTotal) {
            bestTotal = total;
            first = i;
        }
    }
    med.push_back(first);
    isMed[first] = true;
    for (std::size_t s = 0; s < N; ++s) nearest[s] = at(first, s);

    while (med.size() < K) {
        std::size_t pick = N;
        double bestGain = -inf;
        for (std::size_t h = 0; h < N; ++h) {
            if (isMed[h]) continue;
            double gain = 0.0;
            for (std::size_t s = 0; s < N; ++s) gain += std::max(0.0, nearest[s] - at(h, s));
            if (gain > bestGain) {
                bestGain = gain;
                pick = h;
            }
        }
        med.push_back(pick);
        isMed[pick] = true;
        for (std::size_t s = 0; s < N; ++s) nearest[s] = std::min(nearest[s], at(pick, s));
    }

    // SWAP: best improving (medoid, non-medoid) pair in fixed order, repeated
    // until no swap improves the total by more than 1e-12 (relative to the
    // total, floored at 1). Lowest (position, index) wins ties.
    std::vector<double> without(N, inf);
    for (;;) {
        double cur = 0.0;
        for (std::size_t s = 0; s < N; ++s) cur += nearest[s];
        const double threshold = 1e-12 * std::max(1.0, std::abs(cur));

        double bestDelta = threshold;
        std::size_t bestJ = K;
        std::size_t bestH = N;
        for (std::size_t j = 0; j < K; ++j) {
            for (std::size_t s = 0; s < N; ++s) {
                double m = inf;
                for (std::size_t p = 0; p < K; ++p) {
                    if (p != j) m = std::min(m, at(med[p], s));
                }
                without[s] = m;
            }
            for (std::size_t h = 0; h < N; ++h) {
                if (isMed[h]) continue;
                double cand = 0.0;
                for (std::size_t s = 0; s < N; ++s) cand += std::min(without[s], at(h, s));
                const double delta = cur - cand;
                if (delta > bestDelta) {
                    bestDelta = delta;
                    bestJ = j;
                    bestH = h;
                }
            }
        }
        if (bestJ == K) break;

        isMed[med[bestJ]] = false;
        med[bestJ] = bestH;
        isMed[bestH] = true;
        for (std::size_t s = 0; s < N; ++s) {
            double m = inf;
            for (std::size_t p = 0; p < K; ++p) m = std::min(m, at(med[p], s));
            nearest[s] = m;
        }
    }

    // Medoids ascending; assignment re-mapped to those positions. Ties go to
    // the lower position.
    std::sort(med.begin(), med.end());
    res.medoids.resize(K);
    for (std::size_t p = 0; p < K; ++p) res.medoids[p] = static_cast<std::uint32_t>(med[p]);
    res.assignment.resize(N);
    for (std::size_t s = 0; s < N; ++s) {
        std::size_t bestPos = 0;
        double bestD = at(med[0], s);
        for (std::size_t p = 1; p < K; ++p) {
            const double v = at(med[p], s);
            if (v < bestD) {
                bestD = v;
                bestPos = p;
            }
        }
        res.assignment[s] = static_cast<std::uint32_t>(bestPos);
        res.totalCost += bestD;
    }
    return res;
}

std::uint64_t SwapBucket::MaxTreeBytes() const noexcept {
    std::uint64_t m = 0;
    for (const SwapBucketEntry& e : entries) m = std::max(m, e.byteSize);
    return m;
}

bool BuildSwapBucket(std::span<const Triangle> tris, const PathRaySet& rays, const PathSegmentation& seg,
                     const SegmentCostMatrix& matrix, const SegmentCostConfig& cfg, std::uint32_t k,
                     SwapBucket& out, std::vector<FlatBVH>& trees, std::string& err) {
    out = SwapBucket{};
    trees.clear();

    const std::uint32_t n = seg.SegmentCount();
    if (n == 0 || k == 0 || k > n) {
        err = "BuildSwapBucket: K must be in [1, segments]";
        return false;
    }
    if (matrix.Size() != n || rays.FrameCount() != seg.FrameCount()) {
        err = "BuildSwapBucket: matrix, rays and segmentation sizes disagree";
        return false;
    }
    if (matrix.Ct() != cfg.ct || matrix.Ci() != cfg.ci) {
        err = "BuildSwapBucket: cost weights differ from the matrix";
        return false;
    }

    // d(i, s) = c[i, s] / c[s, s] - 1, stored as d[i * n + s].
    std::vector<double> d(std::size_t{n} * n);
    for (std::uint32_t s = 0; s < n; ++s) {
        const double self = matrix.Cost(s, s);
        if (!(self > 0.0) || !std::isfinite(self)) {
            err = "BuildSwapBucket: non-positive self cost at segment " + std::to_string(s);
            return false;
        }
        for (std::uint32_t i = 0; i < n; ++i) {
            d[std::size_t{i} * n + s] = matrix.Cost(i, s) / self - 1.0;
        }
    }

    const PamResult pam = KMedoids(d, n, k);
    if (pam.medoids.size() != k || pam.assignment.size() != n) {
        err = "BuildSwapBucket: K-medoids selection failed";
        return false;
    }

    const auto segs = seg.Segments();
    const std::uint32_t frames = rays.FrameCount();
    const std::size_t N = n;
    const std::size_t K = k;

    out.prov = matrix.Provenance();
    out.k = k;
    out.n = n;
    out.group = pam.assignment;
    out.entries.assign(K + 1, SwapBucketEntry{});
    out.cost.assign((K + 1) * N, 0.0);
    trees.resize(K + 1);

    const auto fillRow = [&](std::size_t row, const std::vector<double>& frameCost) {
        for (std::size_t s = 0; s < N; ++s) out.cost[row * N + s] = SegmentSum(frameCost, segs[s]);
    };

    BuildArena arena;
    arena.Reserve(static_cast<std::uint32_t>(tris.size()));
    std::vector<RayHit> hits(rays.RaysPerFrame());
    std::vector<double> pooledCost(frames, 0.0);
    std::vector<double> medCost(frames, 0.0);

    for (std::uint32_t g = 0; g < k; ++g) {
        const std::uint32_t medSeg = pam.medoids[g];

        // Pooled rays: the group's segments, in segment order.
        std::vector<Ray> pooledRays;
        for (std::uint32_t s = 0; s < n; ++s) {
            if (pam.assignment[s] != g) continue;
            const std::span<const Ray> r = rays.FrameRange(segs[s].firstFrame, segs[s].frameCount);
            pooledRays.insert(pooledRays.end(), r.begin(), r.end());
        }

        FlatBVH pooledTree;
        if (!PathWeightedBuilder::Build(tris, pooledRays, cfg.build, arena, pooledTree, err)) return false;

        const std::span<const Ray> medRays = rays.FrameRange(segs[medSeg].firstFrame, segs[medSeg].frameCount);
        FlatBVH medTree;
        if (!PathWeightedBuilder::Build(tris, medRays, cfg.build, arena, medTree, err)) return false;

        PerFrameCost(pooledTree, tris, rays, cfg.ct, cfg.ci, hits, pooledCost);
        PerFrameCost(medTree, tris, rays, cfg.ct, cfg.ci, hits, medCost);

        double pooledSum = 0.0;
        double medSum = 0.0;
        for (std::uint32_t s = 0; s < n; ++s) {
            if (pam.assignment[s] != g) continue;
            pooledSum += SegmentSum(pooledCost, segs[s]);
            medSum += SegmentSum(medCost, segs[s]);
        }

        // Lower summed cost wins; a tie keeps the pooled tree.
        const bool keepPooled = !(medSum < pooledSum);
        SwapBucketEntry& e = out.entries[g];
        e.medoidSegment = medSeg;
        e.flags = keepPooled ? kFlagPooled : 0u;
        if (keepPooled) {
            trees[g] = std::move(pooledTree);
            fillRow(g, pooledCost);
        } else {
            trees[g] = std::move(medTree);
            fillRow(g, medCost);
        }
    }

    // Whole-path reference tree (entry K).
    FlatBVH whole;
    if (!PathWeightedBuilder::Build(tris, rays.Rays(), cfg.build, arena, whole, err)) return false;
    PerFrameCost(whole, tris, rays, cfg.ct, cfg.ci, hits, pooledCost);
    fillRow(K, pooledCost);
    trees[K] = std::move(whole);
    out.entries[K].medoidSegment = kWholePathSegment;
    out.entries[K].flags = kFlagWholePath;

    return true;
}

bool SaveSwapBucket(const std::filesystem::path& file, SwapBucket& bucket, std::span<const FlatBVH> trees,
                    std::string& err) {
    const std::uint64_t K = bucket.k;
    const std::uint64_t N = bucket.n;
    if (K == 0 || K > N || bucket.entries.size() != K + 1 || bucket.group.size() != N ||
        bucket.cost.size() != (K + 1) * N || trees.size() != K + 1) {
        err = "SaveSwapBucket: bucket and tree counts disagree";
        return false;
    }

    const std::size_t entriesEnd = kHeaderBytes + (static_cast<std::size_t>(K) + 1) * kEntryBytes;
    const std::size_t groupEnd = entriesEnd + 4 * static_cast<std::size_t>(N);
    const std::size_t costEnd = groupEnd + 8 * static_cast<std::size_t>((K + 1) * N);
    const std::size_t dataStart = costEnd + 4;  // trees follow the header CRC

    // Tree offsets: sequential from dataStart.
    std::uint64_t total = dataStart;
    for (std::size_t i = 0; i < trees.size(); ++i) {
        bucket.entries[i].byteOffset = total;
        bucket.entries[i].byteSize = SerializedSize(trees[i]);
        total += bucket.entries[i].byteSize;
    }

    std::vector<std::byte> buf(static_cast<std::size_t>(total));
    for (std::size_t i = 0; i < trees.size(); ++i) {
        SwapBucketEntry& e = bucket.entries[i];
        const std::span<std::byte> dst(buf.data() + static_cast<std::size_t>(e.byteOffset),
                                       static_cast<std::size_t>(e.byteSize));
        if (!SerializeInto(trees[i], dst)) {
            err = "SaveSwapBucket: tree " + std::to_string(i) + " failed to serialize";
            return false;
        }
        e.crc32 = FlatBvhCrc32(std::span<const std::byte>(dst));
    }

    std::byte* b = buf.data();
    std::memcpy(b, kBucketMagic, 8);
    PutU32(b + 8, kBucketVersion);
    PutU32(b + 12, static_cast<std::uint32_t>(K));
    PutU32(b + 16, static_cast<std::uint32_t>(N));
    PutU32(b + 20, 0u);
    EncodeSwapProvenance(bucket.prov, std::span<std::byte>(b + kProvOffset, kSwapProvenanceBytes));

    for (std::size_t i = 0; i <= K; ++i) {
        std::byte* p = b + kHeaderBytes + i * kEntryBytes;
        const SwapBucketEntry& e = bucket.entries[i];
        PutU32(p, e.medoidSegment);
        PutU32(p + 4, e.flags);
        PutU64(p + 8, e.byteOffset);
        PutU64(p + 16, e.byteSize);
        PutU32(p + 24, e.crc32);
        PutU32(p + 28, 0u);
    }
    for (std::size_t s = 0; s < N; ++s) PutU32(b + entriesEnd + 4 * s, bucket.group[s]);
    for (std::size_t idx = 0; idx < bucket.cost.size(); ++idx) {
        PutU64(b + groupEnd + 8 * idx, std::bit_cast<std::uint64_t>(bucket.cost[idx]));
    }
    PutU32(b + costEnd, FlatBvhCrc32(std::span<const std::byte>(b, costEnd)));

    std::FILE* f = OpenBinary(file, true);
    if (f == nullptr) {
        err = "SaveSwapBucket: cannot open for writing: " + file.string();
        return false;
    }
    const bool wrote = std::fwrite(buf.data(), 1, buf.size(), f) == buf.size();
    const bool closed = std::fclose(f) == 0;
    if (!wrote || !closed) {
        err = "SaveSwapBucket: write failed: " + file.string();
        return false;
    }
    return true;
}

// ---- SwapBucketFile -------------------------------------------------------

SwapBucketFile::~SwapBucketFile() { Close(); }

SwapBucketFile::SwapBucketFile(SwapBucketFile&& o) noexcept
    : header_(std::move(o.header_)),
      file_(o.file_),
      ram_(std::move(o.ram_)),
      store_(o.store_),
      maxNodes_(o.maxNodes_),
      maxPrims_(o.maxPrims_) {
    o.file_ = nullptr;
    o.header_ = SwapBucket{};
    o.maxNodes_ = 0;
    o.maxPrims_ = 0;
}

SwapBucketFile& SwapBucketFile::operator=(SwapBucketFile&& o) noexcept {
    if (this != &o) {
        Close();
        header_ = std::move(o.header_);
        file_ = o.file_;
        ram_ = std::move(o.ram_);
        store_ = o.store_;
        maxNodes_ = o.maxNodes_;
        maxPrims_ = o.maxPrims_;
        o.file_ = nullptr;
        o.header_ = SwapBucket{};
        o.maxNodes_ = 0;
        o.maxPrims_ = 0;
    }
    return *this;
}

void SwapBucketFile::Close() noexcept {
    if (file_ != nullptr) {
        std::fclose(file_);
        file_ = nullptr;
    }
    ram_.clear();
    header_ = SwapBucket{};
    maxNodes_ = 0;
    maxPrims_ = 0;
}

bool SwapBucketFile::Open(const std::filesystem::path& file, BucketStore store, const SwapProvenance* expected,
                          std::string& err) {
    Close();
    store_ = store;

    std::error_code ec;
    const std::uint64_t fileSize = std::filesystem::file_size(file, ec);
    if (ec) {
        err = "cannot stat " + file.string();
        return false;
    }
    const auto fail = [&](std::string msg) -> bool {
        err = std::move(msg);
        Close();
        return false;
    };
    if (fileSize < kHeaderBytes) return fail("file too small for the header: " + file.string());

    file_ = OpenBinary(file, false);
    if (file_ == nullptr) return fail("cannot open " + file.string());
    if (store == BucketStore::Disk) {
        // Unbuffered: each LoadTree is one seek + one read, with no CRT buffer.
        std::setvbuf(file_, nullptr, _IONBF, 0);
    } else {
        ram_.resize(static_cast<std::size_t>(fileSize));
        const bool ok = std::fread(ram_.data(), 1, ram_.size(), file_) == ram_.size();
        std::fclose(file_);
        file_ = nullptr;
        if (!ok) return fail("read failed: " + file.string());
    }

    const auto readRange = [&](std::uint64_t off, std::span<std::byte> dst) -> bool {
        if (off > fileSize || dst.size() > fileSize - off) return false;
        if (store == BucketStore::Ram) {
            std::memcpy(dst.data(), ram_.data() + static_cast<std::size_t>(off), dst.size());
            return true;
        }
        if (!SeekTo(file_, off)) return false;
        return std::fread(dst.data(), 1, dst.size(), file_) == dst.size();
    };

    std::vector<std::byte> head(kHeaderBytes);
    if (!readRange(0, head)) return fail("cannot read header");
    if (std::memcmp(head.data(), kBucketMagic, 8) != 0) return fail("bad magic (not a .nospswb file)");
    if (GetU32(head.data() + 8) != kBucketVersion) return fail("unsupported .nospswb version");
    const std::uint32_t k = GetU32(head.data() + 12);
    const std::uint32_t n = GetU32(head.data() + 16);
    if (GetU32(head.data() + 20) != 0) return fail("reserved header field is not zero");
    if (k == 0 || n == 0 || k > n) return fail("bad K or N in header");

    const std::uint64_t K1 = std::uint64_t{k} + 1;
    const std::uint64_t entriesEnd = kHeaderBytes + K1 * kEntryBytes;
    const std::uint64_t groupEnd = entriesEnd + 4 * std::uint64_t{n};
    if (std::uint64_t{n} > fileSize / 8 / K1) return fail("file too small for the cost table");
    const std::uint64_t costEnd = groupEnd + 8 * K1 * std::uint64_t{n};
    const std::uint64_t dataStart = costEnd + 4;
    if (dataStart > fileSize) return fail("file too small for the header block");

    std::vector<std::byte> meta(static_cast<std::size_t>(dataStart));
    if (!readRange(0, meta)) return fail("cannot read header block");
    const std::uint32_t storedCrc = GetU32(meta.data() + costEnd);
    if (storedCrc != FlatBvhCrc32(std::span<const std::byte>(meta.data(), static_cast<std::size_t>(costEnd)))) {
        return fail("header CRC mismatch");
    }

    SwapBucket hdr;
    if (!DecodeSwapProvenance(std::span<const std::byte>(meta.data() + kProvOffset, kSwapProvenanceBytes),
                              hdr.prov)) {
        return fail("provenance block malformed");
    }
    if (expected != nullptr) {
        const std::string field = FirstProvenanceMismatch(*expected, hdr.prov);
        if (!field.empty()) return fail("provenance mismatch in field: " + field);
    }

    hdr.k = k;
    hdr.n = n;
    hdr.entries.resize(static_cast<std::size_t>(K1));
    hdr.group.resize(n);
    hdr.cost.resize(static_cast<std::size_t>(K1 * n));

    for (std::uint32_t i = 0; i <= k; ++i) {
        const std::byte* p = meta.data() + kHeaderBytes + std::size_t{i} * kEntryBytes;
        SwapBucketEntry& e = hdr.entries[i];
        e.medoidSegment = GetU32(p);
        e.flags = GetU32(p + 4);
        e.byteOffset = GetU64(p + 8);
        e.byteSize = GetU64(p + 16);
        e.crc32 = GetU32(p + 24);
        if (GetU32(p + 28) != 0) return fail("entry " + std::to_string(i) + " reserved field is not zero");
        if (i < k) {
            if (e.medoidSegment >= n) return fail("entry " + std::to_string(i) + " medoid segment out of range");
        } else if (e.medoidSegment != kWholePathSegment) {
            return fail("whole-path entry carries a segment");
        }
        if (e.byteOffset < dataStart || e.byteOffset > fileSize || e.byteSize < kFlatBvhHeaderBytes ||
            e.byteSize > fileSize - e.byteOffset) {
            return fail("tree " + std::to_string(i) + " lies outside the file");
        }
    }

    for (std::uint32_t s = 0; s < n; ++s) {
        hdr.group[s] = GetU32(meta.data() + entriesEnd + 4 * std::uint64_t{s});
        if (hdr.group[s] >= k) return fail("group id out of range at segment " + std::to_string(s));
    }
    for (std::size_t idx = 0; idx < hdr.cost.size(); ++idx) {
        hdr.cost[idx] = std::bit_cast<double>(GetU64(meta.data() + groupEnd + 8 * idx));
    }

    // Per-tree header: magic, version, counts, and a size consistent with them.
    maxNodes_ = 0;
    maxPrims_ = 0;
    std::array<std::byte, kFlatBvhHeaderBytes> th{};
    for (std::uint32_t i = 0; i <= k; ++i) {
        const SwapBucketEntry& e = hdr.entries[i];
        if (!readRange(e.byteOffset, th)) return fail("cannot read tree " + std::to_string(i) + " header");
        if (std::memcmp(th.data(), kTreeMagic, 8) != 0 || GetU32(th.data() + 8) != kFlatBvhSerializeVersion) {
            return fail("tree " + std::to_string(i) + " has a bad FlatBVH header");
        }
        const std::uint32_t nodeCount = GetU32(th.data() + 12);
        const std::uint32_t primCount = GetU32(th.data() + 16);
        const std::uint64_t expect = kFlatBvhHeaderBytes + 32 * std::uint64_t{nodeCount} + 4 * std::uint64_t{primCount};
        if (expect != e.byteSize) return fail("tree " + std::to_string(i) + " size disagrees with its counts");
        maxNodes_ = std::max(maxNodes_, nodeCount);
        maxPrims_ = std::max(maxPrims_, primCount);
    }

    header_ = std::move(hdr);
    return true;
}

bool SwapBucketFile::LoadTree(std::uint32_t index, std::span<std::byte> scratch, FlatBVH& slot) const noexcept {
    if (index > header_.k || index >= header_.entries.size()) return false;
    const SwapBucketEntry& e = header_.entries[index];
    if (e.byteSize > static_cast<std::uint64_t>(scratch.size())) return false;
    const std::size_t size = static_cast<std::size_t>(e.byteSize);
    const std::span<std::byte> bytes = scratch.subspan(0, size);

    if (store_ == BucketStore::Ram) {
        if (e.byteOffset > ram_.size() || e.byteSize > ram_.size() - e.byteOffset) return false;
        std::memcpy(bytes.data(), ram_.data() + static_cast<std::size_t>(e.byteOffset), size);
    } else {
        if (file_ == nullptr || !SeekTo(file_, e.byteOffset)) return false;
        if (std::fread(bytes.data(), 1, size, file_) != size) return false;
    }

    if (FlatBvhCrc32(bytes) != e.crc32) return false;
    return DeserializeInto(bytes, slot);
}

void SwapBucketFile::ReserveSlot(FlatBVH& slot) const {
    slot.nodes.reserve(maxNodes_);
    slot.primIndices.reserve(maxPrims_);
}

} // namespace nosp::spatial
