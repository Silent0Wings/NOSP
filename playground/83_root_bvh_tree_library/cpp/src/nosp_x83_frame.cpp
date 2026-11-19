// nosp_x83_frame - idea 83 (a small tree library for idea 75's root split): what a per-view pick costs per frame.
// It measures two things, both reported and never gated:
//
//   1. the kNN lookup of idea 76 in C++, in ns per query view;
//   2. the cost of a tree swap. With the library resident a swap is a pointer change, so its cost is the cold start of
//      the new tree: the time of a pass over a view's picked tree right after a pass over another library tree, minus
//      the time of a pass right after the same tree.
//
//   nosp_x83_frame --poses CSV --swap CSV --knn-fit CSV --knn-query CSV --out CSV [--mesh OBJ] --rays M --bucket N
//                  --bins N --ct X --ci X --warmup W --repeats R --knn-k K --knn-beta X|same_shell --knn-lam X
//                  --knn-repeats N [--allow-battery]
//   nosp_x83_frame --self-check [--bucket N] [--bins N]
//
// --swap CSV: header "view,tree,other", one line per view. `tree` is the view's picked tree and `other` the tree it
//   is swapped against; they must differ. Tree ids are idea 80's: -1 plain bvh-index, 0..152 idea 75's joined tree
//   for that AxisFamily plane. A rejected plane is an input error.
// --knn-fit CSV: header "dx,dy,dz,logr,shell,sah,c0..cN", one line per fit view: the unit key direction, the log
//   radius, the shell id, the default SAH cost and the counted cost of each library column. All finite.
// --knn-query CSV: header "view,dx,dy,dz,logr,shell", one line per query view.
//
// The lookup follows knn_core.fit_predict: distance^2 = |dq - df|^2 + beta^2 (logr_q - logr_f)^2 (same_shell: beta 1
// and only neighbours in the query's shell); the k nearest, ties to the earlier fit row; weight 1 / (distance + 1e-9);
// value_c = (sum w r_c + lam * const_c) / (sum w + lam) with r = cost / sah and const_c = sum cost_c / sum sah; the
// lowest value wins, ties to the lowest column. Sums are plain left-to-right doubles, so a value can differ from
// numpy's in its last bits; the flow reports on how many views the two picks agree.
//
// Lookup timing: one untimed batch over all queries, then --knn-repeats timed batches; the statistic is the median
// batch time divided by the number of queries. No allocation inside a batch.
//
// Swap timing, per view: fresh copies of both trees, each with its own scratch. A round is: a pass over `other`
// (untimed), a pass over `tree` (timed: after a swap), a pass over `tree` again (timed: after the same tree).
// --warmup untimed rounds, then --repeats timed rounds; the statistics are the two medians.
// Kernel: TraverseCountedTree<false> over the view's whole ray grid, one thread, std::chrono::steady_clock.
//
// Output (CSV): view,tree,other,swap_ns,same_ns,knn_column, headed by `#` lines (settings, power, knn_ns_per_query).
// knn_column is the C++ lookup's column for that view, or -1 when the view is not in --knn-query.
//
// One thread. Power is read at the start and the end (1 AC, 0 battery, -1 unknown). The caller owns the quiet machine.
// Exit codes: 0 ok, 1 write failure, 2 usage or input error, 3 not on AC power without --allow-battery.

#include "PowerStatus.hpp"

#include "nosp/camera/OrbitRig.hpp"
#include "nosp/camera/ViewpointMetricProfiler.hpp"
#include "nosp/render/MeshAsset.hpp"
#include "nosp/spatial/DatasetProvenance.hpp"
#include "nosp/spatial/OptimalSliceEvaluator.hpp"
#include "nosp/spatial/SplitFamily.hpp"
#include "nosp/spatial/StructureExporters.hpp"
#include "nosp/spatial/VendoredExporters.hpp"

#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <exception>
#include <fstream>
#include <limits>
#include <map>
#include <memory>
#include <numeric>
#include <set>
#include <span>
#include <sstream>
#include <stdexcept>
#include <string>
#include <vector>

using namespace nosp::spatial;

namespace {

constexpr std::size_t kPlaneCount = 153;  // AxisFamily(50): 3 * (50 + 1)
constexpr int kSahTree = -2;
constexpr int kPlainTree = -1;
constexpr double kKnnEps = 1e-9;  // knn_core.EPS
constexpr std::size_t kFitKeyColumns = 6;    // dx,dy,dz,logr,shell,sah
constexpr std::size_t kQueryColumns = 6;     // view,dx,dy,dz,logr,shell

struct Args {
    std::string posesPath;
    std::string swapPath;
    std::string fitPath;
    std::string queryPath;
    std::string outPath;
    std::string meshPath;
    std::uint32_t rays = 64;
    std::uint32_t warmup = 20;
    std::uint32_t repeats = 50;
    std::uint32_t knnK = 1;
    std::uint32_t knnRepeats = 200;
    double knnBeta = 1.0;
    double knnLam = 0.0;
    bool sameShell = false;
    std::size_t bucket = 4;
    std::size_t bins = 16;
    float ct = 1.0f;
    float ci = 1.2f;
    bool allowBattery = false;
    bool selfCheck = false;
};

void Usage() {
    std::fprintf(stderr,
                 "usage: nosp_x83_frame --poses CSV --swap CSV --knn-fit CSV --knn-query CSV --out CSV [--mesh OBJ]\n"
                 "                      --rays M --bucket N --bins N --ct X --ci X --warmup W --repeats R --knn-k K\n"
                 "                      --knn-beta X|same_shell --knn-lam X --knn-repeats N [--allow-battery]\n"
                 "       nosp_x83_frame --self-check [--bucket N] [--bins N]\n"
                 "  --swap   header 'view,tree,other'; tree -1 plain bvh-index, 0..152 joined plane; tree != other\n"
                 "  --mesh   mesh (default: the canonical bunny, SHA-256 verified)\n"
                 "exit codes: 0 ok, 1 write failure, 2 usage or input error, 3 not on AC power without --allow-battery\n");
}

bool ParseU32(const char* s, std::uint32_t& out) {
    if (s == nullptr || *s == '-' || *s == '+') return false;
    char* end = nullptr;
    const unsigned long long v = std::strtoull(s, &end, 10);
    if (end == s || *end != '\0' || v > std::numeric_limits<std::uint32_t>::max()) return false;
    out = static_cast<std::uint32_t>(v);
    return true;
}

bool ParseF(const char* s, float& out) {
    char* end = nullptr;
    const float v = std::strtof(s, &end);
    if (end == s || *end != '\0' || !(v > 0.0f)) return false;
    out = v;
    return true;
}

/// A finite double >= 0.
bool ParseNonNegative(const char* s, double& out) {
    char* end = nullptr;
    const double v = std::strtod(s, &end);
    if (end == s || *end != '\0' || !std::isfinite(v) || v < 0.0) return false;
    out = v;
    return true;
}

bool ParseArgs(int argc, char** argv, Args& a) {
    std::set<std::string> seen;
    for (int i = 1; i < argc; ++i) {
        const std::string arg = argv[i];
        if (arg == "--help" || arg == "-h") return false;
        if (arg == "--allow-battery") { a.allowBattery = true; continue; }
        if (arg == "--self-check") { a.selfCheck = true; continue; }
        const bool known = arg == "--poses" || arg == "--swap" || arg == "--knn-fit" || arg == "--knn-query" ||
                           arg == "--out" || arg == "--mesh" || arg == "--rays" || arg == "--bucket" || arg == "--bins" ||
                           arg == "--ct" || arg == "--ci" || arg == "--warmup" || arg == "--repeats" ||
                           arg == "--knn-k" || arg == "--knn-beta" || arg == "--knn-lam" || arg == "--knn-repeats";
        if (!known) {
            std::fprintf(stderr, "[x83_frame] unknown argument: %s\n", arg.c_str());
            return false;
        }
        if (i + 1 >= argc) {
            std::fprintf(stderr, "[x83_frame] %s needs a value\n", arg.c_str());
            return false;
        }
        const char* v = argv[++i];
        seen.insert(arg);
        std::uint32_t u = 0;
        if (arg == "--poses") a.posesPath = v;
        else if (arg == "--swap") a.swapPath = v;
        else if (arg == "--knn-fit") a.fitPath = v;
        else if (arg == "--knn-query") a.queryPath = v;
        else if (arg == "--out") a.outPath = v;
        else if (arg == "--mesh") a.meshPath = v;
        else if (arg == "--ct") { if (!ParseF(v, a.ct)) return false; }
        else if (arg == "--ci") { if (!ParseF(v, a.ci)) return false; }
        else if (arg == "--knn-lam") { if (!ParseNonNegative(v, a.knnLam)) return false; }
        else if (arg == "--knn-beta") {
            if (std::string(v) == "same_shell") { a.sameShell = true; a.knnBeta = 1.0; }
            else if (!ParseNonNegative(v, a.knnBeta)) return false;
        } else {
            if (!ParseU32(v, u)) return false;
            if (arg == "--rays") a.rays = std::clamp<std::uint32_t>(u, 16, 128);
            else if (arg == "--bucket") { if (u == 0) return false; a.bucket = u; }
            else if (arg == "--bins") { if (u < 2) return false; a.bins = u; }
            else if (arg == "--warmup") a.warmup = u;
            else if (arg == "--repeats") { if (u == 0) return false; a.repeats = u; }
            else if (arg == "--knn-k") { if (u == 0) return false; a.knnK = u; }
            else { if (u == 0) return false; a.knnRepeats = u; }  // --knn-repeats
        }
    }
    if (a.selfCheck) return true;
    for (const char* need : { "--poses", "--swap", "--knn-fit", "--knn-query", "--out", "--rays", "--bucket", "--bins",
                              "--ct", "--ci", "--warmup", "--repeats", "--knn-k", "--knn-beta", "--knn-lam",
                              "--knn-repeats" }) {
        if (seen.count(need) == 0) {
            std::fprintf(stderr, "[x83_frame] %s is required\n", need);
            return false;
        }
    }
    return true;
}

// ---- the join and the builders, copies of idea 80's (C++ cannot be imported) ------------------

BoundingBox UnionBox(const BoundingBox& a, const BoundingBox& b) noexcept {
    BoundingBox o = a;
    o.min.x = std::min(a.min.x, b.min.x);
    o.min.y = std::min(a.min.y, b.min.y);
    o.min.z = std::min(a.min.z, b.min.z);
    o.max.x = std::max(a.max.x, b.max.x);
    o.max.y = std::max(a.max.y, b.max.y);
    o.max.z = std::max(a.max.z, b.max.z);
    return o;
}

/// Join \p low (first child) and \p high (second child) under a new root whose axis is \p axis. \p lowIds and
/// \p highIds map each subtree's local primitive ids to global ones. False with \p why when a subtree is empty.
bool JoinSubtrees(const CountedTree& low, std::span<const std::uint32_t> lowIds, const CountedTree& high,
                  std::span<const std::uint32_t> highIds, int axis, CountedTree& out, std::string& why) {
    if (low.nodes.empty() || high.nodes.empty()) {
        why = "a subtree is empty";
        return false;
    }
    const std::size_t na = low.nodes.size();
    const std::size_t nb = high.nodes.size();
    const std::uint32_t offA = 2;                                  // A node j >= 1 -> j + 2
    const std::uint32_t offB = static_cast<std::uint32_t>(na) + 1; // B node j >= 1 -> |A| + 1 + j
    const std::uint32_t primShiftB = static_cast<std::uint32_t>(low.primIndices.size());

    out.nodes.assign(1 + na + nb, CountedNode{});
    out.primIndices.clear();
    out.primIndices.reserve(low.primIndices.size() + high.primIndices.size());
    for (const std::uint32_t p : low.primIndices) {
        if (p >= lowIds.size()) { why = "low subtree primitive id out of range"; return false; }
        out.primIndices.push_back(lowIds[p]);
    }
    for (const std::uint32_t p : high.primIndices) {
        if (p >= highIds.size()) { why = "high subtree primitive id out of range"; return false; }
        out.primIndices.push_back(highIds[p]);
    }

    const auto place = [&](const CountedTree& sub, std::uint32_t slotOfRoot, std::uint32_t offset,
                           std::uint32_t primShift) {
        for (std::size_t j = 0; j < sub.nodes.size(); ++j) {
            CountedNode n = sub.nodes[j];
            if (n.childCount > 0) n.firstChild += offset;
            else n.firstPrim += primShift;
            const std::size_t slot = (j == 0) ? slotOfRoot : j + offset;
            out.nodes[slot] = n;
        }
    };
    place(low, 1u, offA, 0u);
    place(high, 2u, offB, primShiftB);

    CountedNode& root = out.nodes[0];
    root.box = UnionBox(out.nodes[1].box, out.nodes[2].box);
    root.firstChild = 1;
    root.childCount = 2;
    root.axis = static_cast<std::uint8_t>(axis);
    out.maxChildren = 2;
    out.maxDepth = 1u + std::max(low.maxDepth, high.maxDepth);
    return true;
}

struct Context {
    std::span<const Triangle> tris;
    std::span<const BoundingBox> boxes;
    const Args* args = nullptr;
    const std::vector<FamilyCandidate>* cands = nullptr;
};

enum class BuildResult { Ok, Rejected, Failed };

ExportInputs MakeInputs(const Context& c, std::span<const BoundingBox> boxes) {
    ExportInputs in{};
    in.triangles = c.tris;  // the bvh-index builder reads only the boxes; the SAH builder reads both
    in.objectBoxes = boxes;
    in.bucketSize = c.args->bucket;
    in.maxDepth = 48;
    in.binCount = c.args->bins;
    in.traversalCost = c.args->ct;
    in.intersectionCost = c.args->ci;
    return in;
}

bool BuildBvhIndexOver(const Context& c, std::span<const std::uint32_t> ids, CountedTree& out, std::string& why) {
    std::vector<BoundingBox> sub;
    sub.reserve(ids.size());
    for (const std::uint32_t id : ids) sub.push_back(c.boxes[id]);
    const ExportResult r = BuildCountedBvhIndex(MakeInputs(c, sub), out);
    if (!r.ok()) {
        why = "BuildCountedBvhIndex: " + r.reason;
        return false;
    }
    return true;
}

BuildResult BuildJoined(const Context& c, const FamilyCandidate& cand, CountedTree& out, std::string& why) {
    const int axis = static_cast<int>(cand.params[0]);
    std::vector<std::uint32_t> idx(c.tris.size());
    std::iota(idx.begin(), idx.end(), 0u);
    std::uint32_t leftCount = 0;  // the h >= 0 (high-coordinate) side
    MeshSplitter::ClassifyTriangles(cand.plane, c.tris, idx, leftCount);
    const std::uint32_t rightCount = static_cast<std::uint32_t>(c.tris.size()) - leftCount;
    if (MeshSplitter::ValidateSplit(leftCount, rightCount) != SplitReject::None) return BuildResult::Rejected;

    std::vector<std::uint32_t> highIds(idx.begin(), idx.begin() + leftCount);
    std::vector<std::uint32_t> lowIds(idx.begin() + leftCount, idx.end());
    std::sort(highIds.begin(), highIds.end());
    std::sort(lowIds.begin(), lowIds.end());

    CountedTree low, high;
    if (!BuildBvhIndexOver(c, lowIds, low, why) || !BuildBvhIndexOver(c, highIds, high, why)) return BuildResult::Failed;
    // The low-coordinate child is first, as BuildWithSplit does; which side is h >= 0 does not decide the slot.
    if (!JoinSubtrees(low, lowIds, high, highIds, axis, out, why)) return BuildResult::Failed;
    std::string vwhy;
    if (!ValidateCountedTree(out, c.tris.size(), &vwhy)) {
        why = "ValidateCountedTree: " + vwhy;
        return BuildResult::Failed;
    }
    return BuildResult::Ok;
}

/// One tree by id: -2 default SAH, -1 plain bvh-index, 0..152 joined plane.
BuildResult BuildTree(const Context& c, int id, CountedTree& out, std::string& why) {
    std::string vwhy;
    if (id == kSahTree) {
        const ExportResult r = BuildCountedSahTree(MakeInputs(c, c.boxes), out);
        if (!r.ok()) {
            why = "BuildCountedSahTree: " + r.reason;
            return BuildResult::Failed;
        }
    } else if (id == kPlainTree) {
        std::vector<std::uint32_t> all(c.tris.size());
        std::iota(all.begin(), all.end(), 0u);
        if (!BuildBvhIndexOver(c, all, out, why)) return BuildResult::Failed;
    } else {
        return BuildJoined(c, (*c.cands)[static_cast<std::size_t>(id)], out, why);
    }
    if (!ValidateCountedTree(out, c.tris.size(), &vwhy)) {
        why = "ValidateCountedTree: " + vwhy;
        return BuildResult::Failed;
    }
    return BuildResult::Ok;
}

std::vector<FamilyCandidate> AxisCandidates(std::span<const Triangle> tris) {
    const AxisFamily family(50);
    std::vector<FamilyCandidate> cands(family.CandidateCount());
    Camera3D camera{};  // the axis family reads no camera
    const BoundingBox bounds = OptimalSliceEvaluator::ComputeSceneBounds(tris);
    const FamilyContext ctx{ camera, bounds, tris, nullptr, MeshSplitter::kDefaultMinTriangleRatio };
    family.Generate(ctx, cands);
    return cands;
}

void ReserveChecked(CountedScratch& scratch, const CountedTree& tree) {
    scratch.Reserve(tree);
    if (!scratch.IsReservedFor(tree)) throw std::runtime_error("scratch is not reserved for the tree");
}

// ---- CSV ---------------------------------------------------------------------------------------

std::vector<std::string> SplitComma(const std::string& line) {
    std::vector<std::string> out;
    std::stringstream ss(line);
    for (std::string tok; std::getline(ss, tok, ',');) {
        while (!tok.empty() && (tok.back() == '\r' || tok.back() == ' ')) tok.pop_back();
        out.push_back(tok);
    }
    return out;
}

/// A CSV of doubles under a one-line header. Refused unless every line has the header's field count and every field
/// parses as a finite double.
bool ReadNumberCsv(const std::string& path, std::vector<std::string>& header, std::vector<std::vector<double>>& rows,
                   std::string& err) {
    std::ifstream in(path);
    if (!in) {
        err = "cannot open " + path;
        return false;
    }
    std::string line;
    if (!std::getline(in, line)) {
        err = path + ": empty";
        return false;
    }
    header = SplitComma(line);
    for (std::size_t n = 2; std::getline(in, line); ++n) {
        if (line.empty() || line == "\r") continue;
        const std::vector<std::string> f = SplitComma(line);
        if (f.size() != header.size()) {
            err = path + ":" + std::to_string(n) + ": " + std::to_string(f.size()) + " fields, the header has " +
                  std::to_string(header.size());
            return false;
        }
        std::vector<double> row(f.size());
        for (std::size_t i = 0; i < f.size(); ++i) {
            char* end = nullptr;
            row[i] = std::strtod(f[i].c_str(), &end);
            if (end == f[i].c_str() || *end != '\0' || !std::isfinite(row[i])) {
                err = path + ":" + std::to_string(n) + ": field " + std::to_string(i + 1) + " is not a finite number";
                return false;
            }
        }
        rows.push_back(std::move(row));
    }
    if (rows.empty()) {
        err = path + ": no rows";
        return false;
    }
    return true;
}

// ---- the lookup --------------------------------------------------------------------------------

struct KnnQuery {
    double d[3] = { 0.0, 0.0, 0.0 };
    double logr = 0.0;
    double shell = 0.0;
};

/// knn_core.fit_predict over a table whose costs are all finite. Buffers are sized once in Fit; Pick allocates nothing.
class KnnTable {
public:
    /// \p rows are dx,dy,dz,logr,shell,sah,c0..cN. False with \p err when a SAH cost is not positive.
    bool Fit(const std::vector<std::vector<double>>& rows, std::string& err) {
        m_fit = rows.size();
        m_columns = rows.front().size() - kFitKeyColumns;
        m_keys.resize(m_fit);
        m_ratio.assign(m_fit * m_columns, 0.0);
        m_const.assign(m_columns, 0.0);
        std::vector<double> num(m_columns, 0.0);
        double den = 0.0;
        for (std::size_t j = 0; j < m_fit; ++j) {
            const std::vector<double>& r = rows[j];
            m_keys[j] = KnnQuery{ { r[0], r[1], r[2] }, r[3], r[4] };
            const double sah = r[5];
            if (!(sah > 0.0)) {
                err = "fit row " + std::to_string(j) + ": the SAH cost is not positive";
                return false;
            }
            den += sah;
            for (std::size_t c = 0; c < m_columns; ++c) {
                m_ratio[j * m_columns + c] = r[kFitKeyColumns + c] / sah;
                num[c] += r[kFitKeyColumns + c];
            }
        }
        for (std::size_t c = 0; c < m_columns; ++c) m_const[c] = num[c] / den;
        m_d2.assign(m_fit, 0.0);
        m_order.assign(m_fit, 0);
        m_wv.assign(m_columns, 0.0);
        return true;
    }

    [[nodiscard]] std::size_t FitRows() const noexcept { return m_fit; }
    [[nodiscard]] std::size_t Columns() const noexcept { return m_columns; }

    /// The column with the lowest value for \p q; ties to the lowest column.
    int Pick(const KnnQuery& q, std::uint32_t k, double beta, bool sameShell, double lam) noexcept {
        const double inf = std::numeric_limits<double>::infinity();
        const double b2 = beta * beta;
        for (std::size_t j = 0; j < m_fit; ++j) {
            const KnnQuery& f = m_keys[j];
            const double dx = q.d[0] - f.d[0], dy = q.d[1] - f.d[1], dz = q.d[2] - f.d[2], dl = q.logr - f.logr;
            double d2 = (dx * dx + dy * dy) + dz * dz;
            d2 = d2 + b2 * (dl * dl);
            m_d2[j] = (sameShell && q.shell != f.shell) ? inf : d2;
            m_order[j] = static_cast<std::uint32_t>(j);
        }
        const std::size_t kk = std::min<std::size_t>(k, m_fit);
        std::partial_sort(m_order.begin(), m_order.begin() + static_cast<std::ptrdiff_t>(kk), m_order.end(),
                          [this](std::uint32_t a, std::uint32_t b) {
                              return m_d2[a] < m_d2[b] || (m_d2[a] == m_d2[b] && a < b);
                          });
        double wsum = 0.0;
        std::fill(m_wv.begin(), m_wv.end(), 0.0);
        for (std::size_t i = 0; i < kk; ++i) {
            const std::size_t j = m_order[i];
            const double dist = std::sqrt(m_d2[j]);
            const double w = std::isfinite(dist) ? 1.0 / (dist + kKnnEps) : 0.0;
            wsum += w;
            const double* r = &m_ratio[j * m_columns];
            for (std::size_t c = 0; c < m_columns; ++c) m_wv[c] += w * r[c];
        }
        int best = -1;
        double bestValue = inf;
        if (lam > 0.0 || wsum > 0.0) {
            for (std::size_t c = 0; c < m_columns; ++c) {
                const double value = lam > 0.0 ? (m_wv[c] + lam * m_const[c]) / (wsum + lam) : m_wv[c] / wsum;
                if (value < bestValue) {
                    bestValue = value;
                    best = static_cast<int>(c);
                }
            }
        }
        if (best >= 0) return best;
        // No neighbour has a weight: the best constant, as fit_predict does.
        return static_cast<int>(std::min_element(m_const.begin(), m_const.end()) - m_const.begin());
    }

private:
    std::size_t m_fit = 0;
    std::size_t m_columns = 0;
    std::vector<KnnQuery> m_keys;
    std::vector<double> m_ratio;
    std::vector<double> m_const;
    std::vector<double> m_d2;
    std::vector<std::uint32_t> m_order;
    std::vector<double> m_wv;
};

// ---- statistics --------------------------------------------------------------------------------

double MedianOf(std::vector<double> v) {
    std::sort(v.begin(), v.end());
    const std::size_t n = v.size();
    return (n % 2 == 1) ? v[n / 2] : 0.5 * (v[n / 2 - 1] + v[n / 2]);
}

using Clock = std::chrono::steady_clock;

double ElapsedNs(Clock::time_point start) {
    return std::chrono::duration<double, std::nano>(Clock::now() - start).count();
}

// ---- self-check --------------------------------------------------------------------------------

/// A bumpy sphere, 768 triangles, deterministic.
std::vector<Triangle> BuiltinMesh() {
    constexpr int kLat = 16, kLon = 24;
    constexpr float kPi = 3.14159265358979f;
    const auto point = [](int i, int j) {
        const float th = kPi * static_cast<float>(i) / static_cast<float>(kLat);
        const float ph = 2.0f * kPi * static_cast<float>(j % kLon) / static_cast<float>(kLon);
        const float r = 1.0f + 0.25f * std::sin(3.0f * th) * std::cos(2.0f * ph) + 0.1f * std::sin(5.0f * ph);
        return Vector3{ r * std::sin(th) * std::cos(ph), 1.4f * r * std::cos(th), r * std::sin(th) * std::sin(ph) };
    };
    std::vector<Triangle> tris;
    for (int i = 0; i < kLat; ++i) {
        for (int j = 0; j < kLon; ++j) {
            tris.push_back(Triangle{ point(i, j), point(i + 1, j), point(i + 1, j + 1) });
            tris.push_back(Triangle{ point(i, j), point(i + 1, j + 1), point(i, j + 1) });
        }
    }
    return tris;
}

int RunSelfCheck(const Args& args) {
    int failures = 0;
    const auto expect = [&failures](bool ok, const char* what) {
        if (ok) return;
        ++failures;
        std::fprintf(stderr, "[x83_frame] self-check FAILED: %s\n", what);
    };

    // The lookup on a table worked by hand. Four fit views on the +x, -x, +z, -z directions, two columns; SAH is 1,
    // so a ratio is a cost. Column 0 is cheap on +x and +z, column 1 on -x and -z. Shells: 0, 0, 1, 1.
    const std::vector<std::vector<double>> fit{
        { 1.0, 0.0, 0.0, 0.0, 0.0, 1.0, 1.0, 3.0 },
        { -1.0, 0.0, 0.0, 0.0, 0.0, 1.0, 4.0, 1.0 },
        { 0.0, 0.0, 1.0, 0.0, 1.0, 1.0, 1.0, 2.0 },
        { 0.0, 0.0, -1.0, 0.0, 1.0, 1.0, 5.0, 1.0 },
    };
    KnnTable table;
    std::string err;
    expect(table.Fit(fit, err), "the hand table was refused");
    expect(table.FitRows() == 4 && table.Columns() == 2, "the hand table has the wrong shape");
    const KnnQuery nearPlusX{ { 0.99, 0.0, 0.14 }, 0.0, 0.0 };
    const KnnQuery nearMinusX{ { -0.99, 0.0, -0.14 }, 0.0, 0.0 };
    expect(table.Pick(nearPlusX, 1, 1.0, false, 0.0) == 0, "k = 1 near +x does not take column 0");
    expect(table.Pick(nearMinusX, 1, 1.0, false, 0.0) == 1, "k = 1 near -x does not take column 1");
    // Pooled constants: column 0 is 11 / 4, column 1 is 7 / 4. A heavy shrink follows the constants.
    expect(table.Pick(nearPlusX, 1, 1.0, false, 1.0e9) == 1, "a heavy shrink does not follow the pooled constant");
    // same_shell from shell 1 near +x: only the +z and -z views count, and +z (column 0 cheap) is nearer.
    const KnnQuery shellOne{ { 0.99, 0.0, 0.14 }, 0.0, 1.0 };
    expect(table.Pick(shellOne, 1, 1.0, true, 0.0) == 0, "same_shell does not take the nearest view of its shell");
    // A shell with no fit view: no neighbour has a weight, so the best constant wins.
    const KnnQuery noShell{ { 0.99, 0.0, 0.14 }, 0.0, 7.0 };
    expect(table.Pick(noShell, 2, 1.0, true, 0.0) == 1, "a query with no neighbour does not take the best constant");
    // An exact tie between the two columns goes to the lowest column.
    const std::vector<std::vector<double>> tie{ { 1.0, 0.0, 0.0, 0.0, 0.0, 1.0, 2.0, 2.0 } };
    KnnTable tieTable;
    expect(tieTable.Fit(tie, err) && tieTable.Pick(nearPlusX, 3, 1.0, false, 0.5) == 0, "a tie does not go to column 0");

    // The trees: a joined tree and plain bvh-index give the default SAH tree's closest hits, and a copy is a separate
    // object with the same answers.
    const std::vector<Triangle> tris = BuiltinMesh();
    std::vector<BoundingBox> boxes;
    ComputeTriangleBounds(tris, boxes);
    const std::vector<FamilyCandidate> cands = AxisCandidates(tris);
    if (cands.size() != kPlaneCount) {
        std::fprintf(stderr, "[x83_frame] self-check: %zu candidates, expected %zu\n", cands.size(), kPlaneCount);
        return 2;
    }
    const Context ctx{ tris, boxes, &args, &cands };
    CountedTree sah, plain;
    std::string why;
    if (BuildTree(ctx, kSahTree, sah, why) != BuildResult::Ok || BuildTree(ctx, kPlainTree, plain, why) != BuildResult::Ok) {
        std::fprintf(stderr, "[x83_frame] self-check: %s\n", why.c_str());
        return 2;
    }
    const BoundingBox sb = OptimalSliceEvaluator::ComputeSceneBounds(tris);
    const Vector3 centre{ 0.5f * (sb.min.x + sb.max.x), 0.5f * (sb.min.y + sb.max.y), 0.5f * (sb.min.z + sb.max.z) };
    const float radius = 0.5f * std::max({ sb.max.x - sb.min.x, sb.max.y - sb.min.y, sb.max.z - sb.min.z });
    Camera3D cam{};
    cam.position = Vector3{ centre.x + 3.0f * radius, centre.y + radius, centre.z + 0.6f * radius };
    cam.target = centre;
    cam.up = Vector3{ 0.0f, 1.0f, 0.0f };
    cam.fovy = 45.0f;
    cam.projection = 0;
    std::vector<Ray> rays;
    nosp::camera::ViewpointMetricProfiler::GenerateRayGrid(cam, 32, 1.0f, rays, 0);

    CountedScratch ref, scratch;
    ReserveChecked(ref, sah);
    std::size_t tested = 0, hits = 0;
    const auto sameHits = [&](const CountedTree& tree) {
        ReserveChecked(scratch, tree);
        bool same = true;
        for (const Ray& ray : rays) {
            const RayHit a = TraverseCountedTree<false>(tree, tris, ray, scratch);
            const RayHit b = TraverseCountedTree<false>(sah, tris, ray, ref);
            if (a.t != b.t) same = false;
            if (a.t >= 0.0f) ++hits;
        }
        return same;
    };
    expect(sameHits(plain), "plain bvh-index's closest hits differ from the default SAH tree's");
    for (std::size_t p = 0; p < kPlaneCount; p += 17) {
        CountedTree joined;
        const BuildResult r = BuildTree(ctx, static_cast<int>(p), joined, why);
        if (r == BuildResult::Rejected) continue;
        if (r == BuildResult::Failed) {
            std::fprintf(stderr, "[x83_frame] self-check: plane %zu: %s\n", p, why.c_str());
            return 2;
        }
        ++tested;
        expect(sameHits(joined), "a joined tree's closest hits differ from the default SAH tree's");
        const CountedTree copy = joined;
        expect(copy.nodes.data() != joined.nodes.data(), "a tree copy shares its nodes with the original");
        expect(sameHits(copy), "a tree copy's closest hits differ from the default SAH tree's");
    }
    expect(tested >= 5, "fewer than 5 planes were testable");
    expect(hits > 0, "no ray hit the mesh");

    std::fprintf(stderr, "[x83_frame] self-check: %zu planes tested, %zu hits, %d failure(s)\n", tested, hits, failures);
    if (failures != 0) return 2;
    std::fprintf(stderr, "[x83_frame] self-check OK\n");
    return 0;
}

// ---- output ------------------------------------------------------------------------------------

bool WriteAll(const std::string& path, const std::string& text) {
    std::FILE* f = std::fopen(path.c_str(), "wb");
    if (f == nullptr) return false;
    const bool wrote = std::fwrite(text.data(), 1, text.size(), f) == text.size();
    return std::fclose(f) == 0 && wrote;
}

struct SwapRow {
    std::uint32_t view = 0;
    int tree = kPlainTree;
    int other = kPlainTree;
    double swapNs = 0.0;
    double sameNs = 0.0;
    int knnColumn = -1;
};

/// An integer field of a number CSV: \p v must be integral and inside [lo, hi].
bool AsInt(double v, long lo, long hi, long& out) {
    if (v != std::floor(v) || v < static_cast<double>(lo) || v > static_cast<double>(hi)) return false;
    out = static_cast<long>(v);
    return true;
}

}  // namespace

int main(int argc, char** argv) {
    Args args;
    if (!ParseArgs(argc, argv, args)) {
        Usage();
        return 2;
    }
    try {
        if (args.selfCheck) return RunSelfCheck(args);

        nosp::render::MeshLoadResult mesh;
        std::string meshPath = args.meshPath;
        if (meshPath.empty()) {
            meshPath = nosp::render::ResolveBunnyAssetPath();
            if (meshPath.empty()) {
                std::fprintf(stderr, "[x83_frame] canonical mesh not found: %s\n", nosp::render::kBunnyAssetRelativePath);
                return 2;
            }
            std::string sha;
            std::string shaErr;
            if (!ComputeFileSha256Hex(meshPath, sha, &shaErr) || sha != nosp::render::kBunnyAssetSha256) {
                std::fprintf(stderr, "[x83_frame] refusing an unverified canonical bunny at %s\n", meshPath.c_str());
                return 2;
            }
        }
        mesh = nosp::render::LoadObjMesh(meshPath);
        if (!mesh.ok || mesh.mesh.Empty()) {
            std::fprintf(stderr, "[x83_frame] mesh has no usable triangles: %s\n", meshPath.c_str());
            return 2;
        }
        const std::span<const Triangle> tris{ mesh.mesh.triangles };

        std::vector<nosp::camera::OrbitPose> poses;
        std::string err;
        if (!ReadPosesCsv(args.posesPath, poses, err) || poses.empty()) {
            std::fprintf(stderr, "[x83_frame] cannot read poses %s: %s\n", args.posesPath.c_str(), err.c_str());
            return 2;
        }

        // The three tables.
        std::vector<std::string> header;
        std::vector<std::vector<double>> swapCsv, fitCsv, queryCsv;
        if (!ReadNumberCsv(args.swapPath, header, swapCsv, err) ||
            header != std::vector<std::string>{ "view", "tree", "other" }) {
            std::fprintf(stderr, "[x83_frame] %s\n", err.empty() ? "--swap: the header must be 'view,tree,other'" : err.c_str());
            return 2;
        }
        std::vector<SwapRow> swaps;
        std::set<std::uint32_t> swapViews;
        for (const std::vector<double>& r : swapCsv) {
            long view = 0, tree = 0, other = 0;
            const long lastPlane = static_cast<long>(kPlaneCount) - 1;
            if (!AsInt(r[0], 0, static_cast<long>(poses.size()) - 1, view) || !AsInt(r[1], kPlainTree, lastPlane, tree) ||
                !AsInt(r[2], kPlainTree, lastPlane, other) || tree == other ||
                !swapViews.insert(static_cast<std::uint32_t>(view)).second) {
                std::fprintf(stderr, "[x83_frame] --swap: a line is not a new view with two different trees in -1..152\n");
                return 2;
            }
            SwapRow row;
            row.view = static_cast<std::uint32_t>(view);
            row.tree = static_cast<int>(tree);
            row.other = static_cast<int>(other);
            swaps.push_back(row);
        }
        header.clear();
        if (!ReadNumberCsv(args.fitPath, header, fitCsv, err) || header.size() <= kFitKeyColumns ||
            std::vector<std::string>(header.begin(), header.begin() + kFitKeyColumns) !=
                std::vector<std::string>{ "dx", "dy", "dz", "logr", "shell", "sah" }) {
            std::fprintf(stderr, "[x83_frame] %s\n",
                         err.empty() ? "--knn-fit: the header must be 'dx,dy,dz,logr,shell,sah,c0..cN'" : err.c_str());
            return 2;
        }
        header.clear();
        if (!ReadNumberCsv(args.queryPath, header, queryCsv, err) ||
            header != std::vector<std::string>{ "view", "dx", "dy", "dz", "logr", "shell" }) {
            std::fprintf(stderr, "[x83_frame] %s\n",
                         err.empty() ? "--knn-query: the header must be 'view,dx,dy,dz,logr,shell'" : err.c_str());
            return 2;
        }
        static_assert(kQueryColumns == 6);
        KnnTable table;
        if (!table.Fit(fitCsv, err)) {
            std::fprintf(stderr, "[x83_frame] --knn-fit: %s\n", err.c_str());
            return 2;
        }
        std::vector<KnnQuery> queries;
        std::vector<long> queryViews;
        for (const std::vector<double>& r : queryCsv) {
            long view = 0;
            if (!AsInt(r[0], 0, std::numeric_limits<std::int32_t>::max(), view)) {
                std::fprintf(stderr, "[x83_frame] --knn-query: a view is not a whole number >= 0\n");
                return 2;
            }
            queryViews.push_back(view);
            queries.push_back(KnnQuery{ { r[1], r[2], r[3] }, r[4], r[5] });
        }

        const int powerStart = nosp::tools::AcLineStatus();
        if (powerStart != 1 && !args.allowBattery) {
            std::fprintf(stderr, "[x83_frame] power: %s -- refusing to time (about 3x throttling); plug in or pass "
                                 "--allow-battery\n", powerStart == 0 ? "on battery" : "unknown");
            return 3;
        }
        const auto t0 = Clock::now();

        // 1. The lookup: one untimed batch, then the timed batches.
        std::vector<int> picks(queries.size(), -1);
        long pickSink = 0;
        const auto batch = [&]() {
            for (std::size_t q = 0; q < queries.size(); ++q) {
                picks[q] = table.Pick(queries[q], args.knnK, args.knnBeta, args.sameShell, args.knnLam);
                pickSink += picks[q];
            }
        };
        batch();
        std::vector<double> batchNs(args.knnRepeats, 0.0);
        for (std::uint32_t r = 0; r < args.knnRepeats; ++r) {
            const auto start = Clock::now();
            batch();
            batchNs[r] = ElapsedNs(start);
        }
        const double knnNsPerQuery = MedianOf(batchNs) / static_cast<double>(queries.size());
        std::map<long, int> pickOfView;
        for (std::size_t q = 0; q < queries.size(); ++q) pickOfView[queryViews[q]] = picks[q];

        // 2. The swap. The library is resident: every tree a line names is built once and kept.
        std::vector<BoundingBox> boxes;
        ComputeTriangleBounds(tris, boxes);
        const std::vector<FamilyCandidate> cands = AxisCandidates(tris);
        if (cands.size() != kPlaneCount) {
            std::fprintf(stderr, "[x83_frame] %zu axis candidates, expected %zu\n", cands.size(), kPlaneCount);
            return 2;
        }
        const Context ctx{ tris, boxes, &args, &cands };
        std::map<int, CountedTree> library;
        for (const SwapRow& row : swaps) {
            for (const int id : { row.tree, row.other }) {
                if (library.count(id) != 0) continue;
                std::string why;
                const BuildResult r = BuildTree(ctx, id, library[id], why);
                if (r != BuildResult::Ok) {
                    std::fprintf(stderr, "[x83_frame] tree %d: %s\n", id, r == BuildResult::Rejected ? "rejected plane" : why.c_str());
                    return 2;
                }
            }
        }
        std::fprintf(stderr, "[x83_frame] %zu triangles, %zu views, %zu library trees, %ux%u rays, warmup %u, repeats %u\n",
                     tris.size(), swaps.size(), library.size(), args.rays, args.rays, args.warmup, args.repeats);

        struct Entry {
            CountedTree tree;
            CountedScratch scratch;
        };
        std::vector<Ray> rays;
        float sink = 0.0f;  // keeps the timed traversal observable
        std::vector<double> swapNs(args.repeats, 0.0), sameNs(args.repeats, 0.0);
        for (std::size_t g = 0; g < swaps.size(); ++g) {
            SwapRow& row = swaps[g];
            rays.clear();
            nosp::camera::ViewpointMetricProfiler::GenerateRayGrid(poses[row.view].camera, args.rays, 1.0f, rays, 0);
            if (rays.empty()) {
                std::fprintf(stderr, "[x83_frame] view %u: the ray generator returned no rays\n", row.view);
                return 2;
            }
            // Fresh copies, so neither tree keeps the builder's allocation; which is allocated first alternates.
            std::unique_ptr<Entry> own, other;
            const auto copyOf = [&](int id) {
                auto e = std::make_unique<Entry>();
                e->tree = library.at(id);
                ReserveChecked(e->scratch, e->tree);
                return e;
            };
            if (g % 2 == 0) { own = copyOf(row.tree); other = copyOf(row.other); }
            else { other = copyOf(row.other); own = copyOf(row.tree); }
            const auto pass = [&](Entry& e) {
                for (const Ray& ray : rays) sink += TraverseCountedTree<false>(e.tree, tris, ray, e.scratch).t;
            };
            for (std::uint32_t w = 0; w < args.warmup; ++w) {
                pass(*other);
                pass(*own);
                pass(*own);
            }
            for (std::uint32_t r = 0; r < args.repeats; ++r) {
                pass(*other);
                auto start = Clock::now();
                pass(*own);
                swapNs[r] = ElapsedNs(start);
                start = Clock::now();
                pass(*own);
                sameNs[r] = ElapsedNs(start);
            }
            row.swapNs = MedianOf(swapNs);
            row.sameNs = MedianOf(sameNs);
            const auto it = pickOfView.find(static_cast<long>(row.view));
            row.knnColumn = it == pickOfView.end() ? -1 : it->second;
            if ((g + 1) % 10 == 0 || g + 1 == swaps.size()) {
                std::fprintf(stderr, "[x83_frame] views done %zu / %zu\n", g + 1, swaps.size());
            }
        }
        const double seconds = std::chrono::duration<double>(Clock::now() - t0).count();
        const int powerEnd = nosp::tools::AcLineStatus();
        if (sink == 12345.678f || pickSink == -1) std::printf("%f %ld\n", static_cast<double>(sink), pickSink);
        if (powerEnd != 1 && !args.allowBattery) {
            std::fprintf(stderr, "[x83_frame] power: %s at the end of the run -- the timings are void; not written\n",
                         powerEnd == 0 ? "on battery" : "unknown");
            return 3;
        }

        std::ostringstream os;
        char buf[400];
        os << "# nosp_x83_frame v1\n"
           << "# kernel=TraverseCountedTree<false> uncounted single-thread steady_clock\n"
           << "# rays=" << args.rays << " warmup=" << args.warmup << " repeats=" << args.repeats << " bucket=" << args.bucket
           << " bins=" << args.bins << " ct=" << args.ct << " ci=" << args.ci << "\n";
        std::snprintf(buf, sizeof(buf), "# knn_k=%u knn_beta=%s knn_lam=%.17g knn_repeats=%u knn_fit_rows=%zu knn_columns=%zu "
                                        "knn_queries=%zu\n",
                      args.knnK, args.sameShell ? "same_shell" : std::to_string(args.knnBeta).c_str(), args.knnLam,
                      args.knnRepeats, table.FitRows(), table.Columns(), queries.size());
        os << buf;
        std::snprintf(buf, sizeof(buf), "# knn_ns_per_query=%.3f\n", knnNsPerQuery);
        os << buf << "# power_start=" << powerStart << " power_end=" << powerEnd << " allow_battery="
           << (args.allowBattery ? 1 : 0) << "\n";
        std::snprintf(buf, sizeof(buf), "# seconds=%.3f\n", seconds);
        os << buf << "view,tree,other,swap_ns,same_ns,knn_column\n";
        for (const SwapRow& r : swaps) {
            std::snprintf(buf, sizeof(buf), "%u,%d,%d,%.1f,%.1f,%d\n", r.view, r.tree, r.other, r.swapNs, r.sameNs, r.knnColumn);
            os << buf;
        }
        if (!WriteAll(args.outPath, os.str())) {
            std::fprintf(stderr, "[x83_frame] cannot write %s\n", args.outPath.c_str());
            return 1;
        }
        std::printf("nosp_x83_frame: %zu views, lookup %.1f ns per query, %.1f s, power %d -> %d -> %s\n", swaps.size(),
                    knnNsPerQuery, seconds, powerStart, powerEnd, args.outPath.c_str());
        return 0;
    } catch (const std::exception& e) {
        std::fprintf(stderr, "[x83_frame] FAILED: %s\n", e.what());
        return 2;
    }
}
