#include "nosp/spatial/RetentionMatrix.hpp"

#include "nosp/math/Crc32.hpp"
#include "nosp/spatial/PlaneRetentionProbe.hpp" // ComputeRetentionVerdict: the one retention rule

#include <algorithm>
#include <bit>
#include <cmath>
#include <cstring>
#include <fstream>
#include <limits>
#include <stdexcept>
#include <string>
#include <vector>

namespace nosp::spatial {

namespace {

constexpr double kInf = std::numeric_limits<double>::infinity();
constexpr double kNaN = std::numeric_limits<double>::quiet_NaN();
constexpr double kGreedyFactor = 1.0 - 0.36787944117144233; // 1 - 1/e

/// NOSPRM header, 64 bytes, little-endian host layout (same convention as DatasetHeader).
#pragma pack(push, 1)
struct RetentionFileHeader {
    char magic[8] = { 'N', 'O', 'S', 'P', 'R', 'M', '\0', '\0' };
    std::uint16_t version = kRetentionFileVersion;
    std::uint16_t reserved16 = 0;
    std::uint32_t poseCount = 0;
    std::uint32_t candidateCount = 0;
    float epsilonFlat = 0.0f;
    float threshold = 0.0f;
    std::uint32_t datasetRecordCount = 0;
    std::uint32_t datasetPayloadCrc32 = 0;
    std::uint32_t flatCount = 0;
    std::uint32_t reserved32 = 0;
    std::uint8_t reserved[20] = { 0 };
};
#pragma pack(pop)
static_assert(sizeof(RetentionFileHeader) == 64, "NOSPRM header must be exactly 64 bytes.");

/// Byte offsets of the NOSPRM body (after the header):
///   poseIds u32[P] | flat u8[P] | usable u8[C] | rho f32[P*C] | coverRows u64[P*rowWords] | crc32 u32
std::uint32_t RowWords(std::uint32_t candidates) { return (candidates + 63u) >> 6; }

/// Pose mask, precomputed as bitsets. `all` holds the masked poses; `nonFlat` the masked non-flat ones.
struct Universe {
    std::vector<std::uint64_t> all;
    std::vector<std::uint64_t> nonFlat;
    std::uint32_t poses = 0;
    std::uint32_t nonFlatPoses = 0;
    std::uint32_t flatPoses = 0;
};

Universe BuildUniverse(const RetentionMatrix& m, std::span<const std::uint8_t> poseMask) {
    const std::uint32_t pCount = m.PoseCount();
    if (!poseMask.empty() && poseMask.size() != pCount) {
        throw std::invalid_argument("pose mask size " + std::to_string(poseMask.size()) +
                                    " does not match pose count " + std::to_string(pCount));
    }
    Universe u;
    u.all.assign(m.ColumnWords(), 0u);
    u.nonFlat.assign(m.ColumnWords(), 0u);
    for (std::uint32_t p = 0; p < pCount; ++p) {
        if (!poseMask.empty() && poseMask[p] == 0) continue;
        const std::uint64_t bit = std::uint64_t{ 1 } << (p & 63u);
        u.all[p >> 6] |= bit;
        ++u.poses;
        if (m.IsFlat(p)) {
            ++u.flatPoses;
        } else {
            u.nonFlat[p >> 6] |= bit;
            ++u.nonFlatPoses;
        }
    }
    if (u.poses == 0) throw std::invalid_argument("pose mask selects no pose");
    return u;
}

/// Coverage statistics of the set `buckets` over the universe.
CoveragePoint MakePoint(const RetentionMatrix& m, const Universe& u,
                        std::span<const std::uint32_t> buckets) {
    const std::uint32_t words = m.ColumnWords();
    std::vector<std::uint64_t> covered(words, 0u);
    for (const std::uint32_t b : buckets) {
        const auto col = m.CoverColumn(b);
        for (std::uint32_t w = 0; w < words; ++w) covered[w] |= col[w] & u.all[w];
    }
    std::uint32_t coveredCount = 0;
    std::uint32_t coveredNonFlat = 0;
    for (std::uint32_t w = 0; w < words; ++w) {
        coveredCount += static_cast<std::uint32_t>(std::popcount(covered[w]));
        coveredNonFlat += static_cast<std::uint32_t>(std::popcount(covered[w] & u.nonFlat[w]));
    }

    CoveragePoint pt{};
    pt.n = static_cast<std::uint32_t>(buckets.size());
    pt.poses = u.poses;
    pt.covered = coveredCount;
    pt.uncovered = u.poses - coveredCount;
    pt.coverage = static_cast<double>(coveredCount) / static_cast<double>(u.poses);
    pt.nonFlatPoses = u.nonFlatPoses;
    pt.nonFlatCoverage = u.nonFlatPoses > 0
                             ? static_cast<double>(coveredNonFlat) / static_cast<double>(u.nonFlatPoses)
                             : kNaN;
    pt.flatShare = static_cast<double>(u.flatPoses) / static_cast<double>(u.poses);
    pt.optimumUpperBound = std::min(static_cast<double>(u.poses),
                                    static_cast<double>(coveredCount) / kGreedyFactor);

    // L(p) = max over the set of rho, on non-flat masked poses with a finite L.
    std::vector<double> landscape;
    landscape.reserve(u.nonFlatPoses);
    for (std::uint32_t p = 0; p < m.PoseCount(); ++p) {
        if (((u.nonFlat[p >> 6] >> (p & 63u)) & 1u) == 0u) continue;
        double best = -kInf;
        for (const std::uint32_t b : buckets) {
            const double r = m.Rho(p, b);
            if (r > best) best = r;
        }
        if (std::isfinite(best)) landscape.push_back(best);
    }
    if (!landscape.empty()) {
        double sum = 0.0;
        for (const double v : landscape) sum += v;
        pt.meanBestRho = sum / static_cast<double>(landscape.size());
        const std::size_t rank = static_cast<std::size_t>(0.10 * static_cast<double>(landscape.size() - 1));
        std::nth_element(landscape.begin(), landscape.begin() + static_cast<std::ptrdiff_t>(rank), landscape.end());
        pt.p10BestRho = landscape[rank];
    }
    return pt;
}

struct GreedyResult {
    std::vector<std::uint32_t> picks;
    std::vector<CoveragePoint> points; ///< points[k] = coverage of the first k + 1 picks
};

/// Greedy max coverage over the universe. Gain tie -> larger sum of max(rho,0)
/// over the universe's non-flat poses -> lower candidate id. Stops early when
/// fewer than `count` usable candidates exist.
GreedyResult Greedy(const RetentionMatrix& m, const Universe& u, std::uint32_t count) {
    const std::uint32_t cCount = m.CandidateCount();
    const std::uint32_t words = m.ColumnWords();

    std::vector<double> sumRho(cCount, 0.0);
    for (std::uint32_t c = 0; c < cCount; ++c) {
        if (!m.CandidateUsable(c)) continue;
        double s = 0.0;
        for (std::uint32_t p = 0; p < m.PoseCount(); ++p) {
            if (((u.nonFlat[p >> 6] >> (p & 63u)) & 1u) == 0u) continue;
            const double r = m.Rho(p, c);
            if (std::isfinite(r) && r > 0.0) s += r;
        }
        sumRho[c] = s;
    }

    GreedyResult out;
    std::vector<std::uint64_t> covered(words, 0u);
    std::vector<std::uint8_t> chosen(cCount, 0u);
    for (std::uint32_t k = 0; k < count; ++k) {
        int best = -1;
        std::uint64_t bestGain = 0;
        double bestSum = -kInf;
        for (std::uint32_t c = 0; c < cCount; ++c) {
            if (!m.CandidateUsable(c) || chosen[c] != 0) continue;
            const auto col = m.CoverColumn(c);
            std::uint64_t gain = 0;
            for (std::uint32_t w = 0; w < words; ++w) {
                gain += static_cast<std::uint64_t>(std::popcount(col[w] & u.all[w] & ~covered[w]));
            }
            if (best < 0 || gain > bestGain || (gain == bestGain && sumRho[c] > bestSum)) {
                best = static_cast<int>(c);
                bestGain = gain;
                bestSum = sumRho[c];
            }
        }
        if (best < 0) break;
        const auto col = m.CoverColumn(static_cast<std::uint32_t>(best));
        for (std::uint32_t w = 0; w < words; ++w) covered[w] |= col[w] & u.all[w];
        chosen[static_cast<std::size_t>(best)] = 1u;
        out.picks.push_back(static_cast<std::uint32_t>(best));
        out.points.push_back(MakePoint(m, u, out.picks));
    }
    return out;
}

} // namespace

// ---------------------------------------------------------------------------
// Axis candidates
// ---------------------------------------------------------------------------

AxisCandidate AxisCandidateOf(std::uint32_t candidate) noexcept {
    AxisCandidate a;
    a.axis = static_cast<int>(candidate / kRetentionOffsetCount);
    a.step = candidate % kRetentionOffsetCount;
    // Same expression as OptimalSliceEvaluator::GenerateCandidateGrid (stepCount = 50).
    a.offset = static_cast<float>(a.step) / static_cast<float>(kRetentionStepCount);
    return a;
}

SplitPlane AxisCandidatePlane(std::uint32_t candidate, const BoundingBox& sceneBounds) {
    const AxisCandidate a = AxisCandidateOf(candidate);
    return SplitPlane::AxisAligned(a.axis, sceneBounds, a.offset);
}

// ---------------------------------------------------------------------------
// RetentionMatrix
// ---------------------------------------------------------------------------

RetentionMatrix RetentionMatrix::FromDataset(std::span<const DatasetRecord> records,
                                             const RetentionConfig& config,
                                             std::uint32_t datasetPayloadCrc32) {
    if (records.empty()) throw std::invalid_argument("RetentionMatrix::FromDataset: no records");
    if (records.size() > std::numeric_limits<std::uint32_t>::max()) {
        throw std::invalid_argument("RetentionMatrix::FromDataset: too many records");
    }

    RetentionMatrix m;
    m.poseCount_ = static_cast<std::uint32_t>(records.size());
    m.candidateCount_ = static_cast<std::uint32_t>(kCandidateCount);
    m.config_ = config;
    m.datasetCrc32_ = datasetPayloadCrc32;
    m.datasetRecords_ = m.poseCount_;

    const std::uint32_t pCount = m.poseCount_;
    const std::uint32_t cCount = m.candidateCount_;
    const std::uint32_t words = m.ColumnWords();
    m.poseIds_.assign(pCount, 0u);
    m.flat_.assign(pCount, 0u);
    m.rho_.assign(static_cast<std::size_t>(pCount) * cCount, std::numeric_limits<float>::quiet_NaN());
    m.usable_.assign(cCount, 0u);
    m.candidateCover_.assign(static_cast<std::size_t>(cCount) * words, 0u);

    for (std::uint32_t p = 0; p < pCount; ++p) {
        const DatasetRecord& r = records[p];
        const double sah = static_cast<double>(r.sahCost);
        if (!std::isfinite(sah)) {
            throw std::invalid_argument("RetentionMatrix::FromDataset: record " + std::to_string(p) +
                                        " has a non-finite SAH cost");
        }
        // No optimum (non-finite bestCost) collapses cOpt to cSah inside the verdict.
        const double cOptRaw = std::isfinite(r.bestCost) ? static_cast<double>(r.bestCost) : kInf;
        m.poseIds_[p] = r.pose.viewpointId;

        for (std::uint32_t c = 0; c < cCount; ++c) {
            const float raw = r.costVector[c];
            const bool finite = std::isfinite(raw);
            if (finite) m.usable_[c] = 1u;
            const double cHeld = finite ? static_cast<double>(raw) : kInf;
            const RetentionVerdict v =
                ComputeRetentionVerdict(cHeld, cOptRaw, sah, config.epsilonFlat, config.threshold);
            if (c == 0) m.flat_[p] = v.flat ? 1u : 0u;
            m.rho_[static_cast<std::size_t>(p) * cCount + c] = v.flat ? std::numeric_limits<float>::quiet_NaN()
                                                                      : v.rho;
            if (v.pass) {
                m.candidateCover_[static_cast<std::size_t>(c) * words + (p >> 6)] |= std::uint64_t{ 1 } << (p & 63u);
            }
        }
    }
    return m;
}

std::uint32_t RetentionMatrix::FlatCount() const noexcept {
    std::uint32_t n = 0;
    for (const std::uint8_t f : flat_) n += f;
    return n;
}

void RetentionMatrix::Save(const std::filesystem::path& path) const {
    std::ofstream out(path, std::ios::binary | std::ios::trunc);
    if (!out.is_open()) throw std::runtime_error("cannot open for writing: " + path.string());

    std::uint32_t crc = 0xFFFFFFFFu;
    auto put = [&](const void* data, std::size_t bytes) {
        out.write(static_cast<const char*>(data), static_cast<std::streamsize>(bytes));
        crc = nosp::math::Crc32Update(crc, data, bytes);
    };

    RetentionFileHeader h{};
    h.poseCount = poseCount_;
    h.candidateCount = candidateCount_;
    h.epsilonFlat = config_.epsilonFlat;
    h.threshold = config_.threshold;
    h.datasetRecordCount = datasetRecords_;
    h.datasetPayloadCrc32 = datasetCrc32_;
    h.flatCount = FlatCount();
    put(&h, sizeof h);
    put(poseIds_.data(), poseIds_.size() * sizeof(std::uint32_t));
    put(flat_.data(), flat_.size());
    put(usable_.data(), usable_.size());
    put(rho_.data(), rho_.size() * sizeof(float));

    const std::uint32_t rowWords = RowWords(candidateCount_);
    std::vector<std::uint64_t> rows(static_cast<std::size_t>(poseCount_) * rowWords, 0u);
    for (std::uint32_t p = 0; p < poseCount_; ++p) {
        for (std::uint32_t c = 0; c < candidateCount_; ++c) {
            if (Covers(p, c)) rows[static_cast<std::size_t>(p) * rowWords + (c >> 6)] |= std::uint64_t{ 1 } << (c & 63u);
        }
    }
    put(rows.data(), rows.size() * sizeof(std::uint64_t));

    const std::uint32_t finalCrc = crc ^ 0xFFFFFFFFu;
    out.write(reinterpret_cast<const char*>(&finalCrc), sizeof finalCrc);
    out.flush();
    if (!out.good()) throw std::runtime_error("write failed: " + path.string());
}

RetentionMatrix RetentionMatrix::Load(const std::filesystem::path& path) {
    const std::string name = path.string();
    std::ifstream in(path, std::ios::binary | std::ios::ate);
    if (!in.is_open()) throw std::runtime_error("cannot open NOSPRM file: " + name);
    const std::streamsize size = in.tellg();
    if (size < static_cast<std::streamsize>(sizeof(RetentionFileHeader) + sizeof(std::uint32_t))) {
        throw std::runtime_error("NOSPRM file too small: " + name);
    }
    std::vector<std::uint8_t> buf(static_cast<std::size_t>(size));
    in.seekg(0);
    in.read(reinterpret_cast<char*>(buf.data()), size);
    if (!in.good()) throw std::runtime_error("NOSPRM read failed: " + name);

    RetentionFileHeader h{};
    std::memcpy(&h, buf.data(), sizeof h);
    const char expectedMagic[8] = { 'N', 'O', 'S', 'P', 'R', 'M', '\0', '\0' };
    if (std::memcmp(h.magic, expectedMagic, 8) != 0) throw std::runtime_error("NOSPRM bad magic: " + name);
    if (h.version != kRetentionFileVersion) {
        throw std::runtime_error("NOSPRM unsupported version " + std::to_string(h.version) + ": " + name);
    }
    if (h.poseCount == 0 || h.candidateCount != kCandidateCount) {
        throw std::runtime_error("NOSPRM shape mismatch (poses " + std::to_string(h.poseCount) + ", candidates " +
                                 std::to_string(h.candidateCount) + "): " + name);
    }

    const std::uint64_t p = h.poseCount;
    const std::uint64_t c = h.candidateCount;
    const std::uint64_t expected = sizeof(RetentionFileHeader) + p * 4 + p + c + p * c * 4 +
                                   p * RowWords(h.candidateCount) * 8 + 4;
    if (static_cast<std::uint64_t>(size) != expected) {
        throw std::runtime_error("NOSPRM size mismatch: expected " + std::to_string(expected) + " bytes, found " +
                                 std::to_string(size) + ": " + name);
    }

    const std::size_t body = buf.size() - sizeof(std::uint32_t);
    const std::uint32_t actualCrc = nosp::math::Crc32(buf.data(), body);
    std::uint32_t storedCrc = 0;
    std::memcpy(&storedCrc, buf.data() + body, sizeof storedCrc);
    if (actualCrc != storedCrc) {
        throw std::runtime_error("NOSPRM CRC32 mismatch (stored " + std::to_string(storedCrc) + ", computed " +
                                 std::to_string(actualCrc) + "): " + name);
    }

    RetentionMatrix m;
    m.poseCount_ = h.poseCount;
    m.candidateCount_ = h.candidateCount;
    m.config_.epsilonFlat = h.epsilonFlat;
    m.config_.threshold = h.threshold;
    m.datasetCrc32_ = h.datasetPayloadCrc32;
    m.datasetRecords_ = h.datasetRecordCount;

    std::size_t off = sizeof(RetentionFileHeader);
    m.poseIds_.resize(h.poseCount);
    std::memcpy(m.poseIds_.data(), buf.data() + off, h.poseCount * sizeof(std::uint32_t));
    off += h.poseCount * sizeof(std::uint32_t);
    m.flat_.assign(buf.begin() + static_cast<std::ptrdiff_t>(off), buf.begin() + static_cast<std::ptrdiff_t>(off + h.poseCount));
    off += h.poseCount;
    m.usable_.assign(buf.begin() + static_cast<std::ptrdiff_t>(off), buf.begin() + static_cast<std::ptrdiff_t>(off + h.candidateCount));
    off += h.candidateCount;
    m.rho_.resize(static_cast<std::size_t>(p * c));
    std::memcpy(m.rho_.data(), buf.data() + off, m.rho_.size() * sizeof(float));
    off += m.rho_.size() * sizeof(float);

    if (m.FlatCount() != h.flatCount) {
        throw std::runtime_error("NOSPRM flat count mismatch: header " + std::to_string(h.flatCount) + ": " + name);
    }

    const std::uint32_t rowWords = RowWords(h.candidateCount);
    const std::uint32_t words = m.ColumnWords();
    m.candidateCover_.assign(static_cast<std::size_t>(c) * words, 0u);
    for (std::uint32_t pose = 0; pose < h.poseCount; ++pose) {
        for (std::uint32_t w = 0; w < rowWords; ++w) {
            std::uint64_t row = 0;
            std::memcpy(&row, buf.data() + off + (static_cast<std::size_t>(pose) * rowWords + w) * sizeof(std::uint64_t),
                        sizeof row);
            while (row != 0) {
                const unsigned bit = static_cast<unsigned>(std::countr_zero(row));
                row &= row - 1;
                const std::uint32_t cand = w * 64u + bit;
                if (cand < h.candidateCount) {
                    m.candidateCover_[static_cast<std::size_t>(cand) * words + (pose >> 6)] |=
                        std::uint64_t{ 1 } << (pose & 63u);
                }
            }
        }
    }
    return m;
}

// ---------------------------------------------------------------------------
// Coverage, selection, knee
// ---------------------------------------------------------------------------

BucketSuggestion SuggestBucketCount(const RetentionMatrix& matrix, std::uint32_t nMax,
                                    std::span<const std::uint8_t> poseMask) {
    if (nMax == 0) throw std::invalid_argument("SuggestBucketCount: nMax must be >= 1");
    const Universe u = BuildUniverse(matrix, poseMask);
    GreedyResult g = Greedy(matrix, u, nMax);
    if (g.points.empty()) throw std::invalid_argument("SuggestBucketCount: no usable candidate");

    BucketSuggestion s;
    s.greedyOrder = std::move(g.picks);
    s.curve = std::move(g.points);
    std::vector<double> coverage;
    coverage.reserve(s.curve.size());
    for (const CoveragePoint& pt : s.curve) coverage.push_back(pt.coverage);
    s.kneeN = KneedleKnee(coverage);
    for (std::size_t i = 0; i < s.curve.size(); ++i) {
        if (s.curve[i].uncovered == 0) {
            s.fullCoverageN = static_cast<std::uint32_t>(i + 1);
            break;
        }
    }
    return s;
}

BucketSelection SelectBuckets(const RetentionMatrix& matrix, std::uint32_t n,
                              std::span<const std::uint8_t> poseMask, std::uint32_t maxSwapPasses) {
    if (n == 0) throw std::invalid_argument("SelectBuckets: n must be >= 1");
    const Universe u = BuildUniverse(matrix, poseMask);
    GreedyResult g = Greedy(matrix, u, n);
    if (g.picks.empty()) throw std::invalid_argument("SelectBuckets: no usable candidate");

    std::vector<std::uint32_t> set = std::move(g.picks);
    const std::uint32_t cCount = matrix.CandidateCount();
    const std::uint32_t words = matrix.ColumnWords();
    std::vector<std::uint8_t> chosen(cCount, 0u);
    for (const std::uint32_t c : set) chosen[c] = 1u;

    // 1-swap refinement: replace one chosen bucket by one unchosen usable candidate
    // when that strictly raises the masked coverage. Lowest candidate id wins ties.
    std::uint32_t swaps = 0;
    std::vector<std::uint64_t> others(words, 0u);
    for (std::uint32_t pass = 0; pass < maxSwapPasses; ++pass) {
        bool improved = false;
        for (std::size_t i = 0; i < set.size(); ++i) {
            std::fill(others.begin(), others.end(), 0u);
            for (std::size_t j = 0; j < set.size(); ++j) {
                if (j == i) continue;
                const auto col = matrix.CoverColumn(set[j]);
                for (std::uint32_t w = 0; w < words; ++w) others[w] |= col[w] & u.all[w];
            }
            const auto outCol = matrix.CoverColumn(set[i]);
            std::uint64_t current = 0;
            for (std::uint32_t w = 0; w < words; ++w) {
                current += static_cast<std::uint64_t>(std::popcount(others[w] | (outCol[w] & u.all[w])));
            }
            std::uint64_t bestValue = current;
            int bestCand = -1;
            for (std::uint32_t c = 0; c < cCount; ++c) {
                if (!matrix.CandidateUsable(c) || chosen[c] != 0) continue;
                const auto col = matrix.CoverColumn(c);
                std::uint64_t value = 0;
                for (std::uint32_t w = 0; w < words; ++w) {
                    value += static_cast<std::uint64_t>(std::popcount(others[w] | (col[w] & u.all[w])));
                }
                if (value > bestValue) {
                    bestValue = value;
                    bestCand = static_cast<int>(c);
                }
            }
            if (bestCand >= 0) {
                chosen[set[i]] = 0u;
                set[i] = static_cast<std::uint32_t>(bestCand);
                chosen[set[i]] = 1u;
                ++swaps;
                improved = true;
            }
        }
        if (!improved) break;
    }

    BucketSelection sel;
    sel.n = static_cast<std::uint32_t>(set.size());
    sel.buckets = set;
    sel.swapsApplied = swaps;
    const std::uint32_t pCount = matrix.PoseCount();
    sel.assignment.assign(pCount, kNoBucket);
    sel.bestRho.assign(pCount, std::numeric_limits<float>::quiet_NaN());
    for (std::uint32_t p = 0; p < pCount; ++p) {
        if (matrix.IsFlat(p)) {
            for (std::size_t k = 0; k < set.size(); ++k) {
                if (matrix.Covers(p, set[k])) {
                    sel.assignment[p] = static_cast<std::uint16_t>(k);
                    break;
                }
            }
            continue;
        }
        float bestR = 0.0f;
        int bestK = -1;
        for (std::size_t k = 0; k < set.size(); ++k) {
            const float r = matrix.Rho(p, set[k]);
            if (std::isnan(r)) continue;
            if (bestK < 0 || r > bestR) {
                bestR = r;
                bestK = static_cast<int>(k);
            }
        }
        sel.bestRho[p] = bestK >= 0 ? bestR : std::numeric_limits<float>::quiet_NaN();
        if (bestK >= 0 && std::isfinite(bestR)) sel.assignment[p] = static_cast<std::uint16_t>(bestK);
    }
    sel.point = MakePoint(matrix, u, set);
    return sel;
}

CoveragePoint EvaluateBuckets(const RetentionMatrix& matrix, std::span<const std::uint32_t> buckets,
                              std::span<const std::uint8_t> poseMask) {
    if (buckets.empty()) throw std::invalid_argument("EvaluateBuckets: empty bucket set");
    for (const std::uint32_t b : buckets) {
        if (b >= matrix.CandidateCount()) throw std::invalid_argument("EvaluateBuckets: candidate out of range");
    }
    const Universe u = BuildUniverse(matrix, poseMask);
    return MakePoint(matrix, u, buckets);
}

std::uint32_t KneedleKnee(std::span<const double> coverage) {
    const std::size_t count = coverage.size();
    if (count <= 1) return 1u;
    const double lo = coverage.front();
    const double hi = coverage.back();
    if (!(hi - lo > 0.0)) return 1u;
    double bestDistance = -kInf;
    std::size_t bestIndex = 0;
    for (std::size_t i = 0; i < count; ++i) {
        const double x = static_cast<double>(i) / static_cast<double>(count - 1);
        const double y = (coverage[i] - lo) / (hi - lo);
        const double distance = y - x;
        if (distance > bestDistance) {
            bestDistance = distance;
            bestIndex = i;
        }
    }
    return static_cast<std::uint32_t>(bestIndex + 1);
}

} // namespace nosp::spatial
