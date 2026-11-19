// nosp_knn_cross_mesh -- kNN transfer of plane-bin labels across meshes, scored on the
// target mesh's own measured costs (backlog knn-cross-mesh-transfer;
// plan_knn_cross_mesh_transfer.md, Stage 1 Item 3 and section 4.2).
//
//   nosp_knn_cross_mesh descriptor --mesh M.obj --out desc.json
//   nosp_knn_cross_mesh transfer --target-name NAME --target-mesh M.obj --target-ds T.nospds
//                       --pool-name A --pool-mesh A.obj --pool-ds A.nospds
//                       [--pool-name B --pool-mesh B.obj --pool-ds B.nospds ...]
//                       [--k-mesh 2] [--k 5] [--eps 1e-3] [--few-shot 8,16,32] [--smoke]
//                       --out-dir DIR
//
// `descriptor` writes the 24-float MeshDescriptor of one mesh as JSON.
// `transfer` picks the k-mesh pool meshes whose descriptors lie nearest the target's,
// lets each retrieved pool pose vote for its winning plane bin (the cheapest finite
// candidate of its costVector), and measures the voted bin on the target's own
// costVector against SAH and the target optimum (the idea-17 eta metric). It writes
// DIR/predictions.csv and DIR/summary.json and prints a table.
//
// Arms: zero_shot (pool poses only), few_shot_m (pool poses plus m Fibonacci-chosen
// target views, scored on the remaining views), self (upper reference, leave-one-pose-out),
// constant (training-majority bin).
//
// Exit codes: 0 success; 1 runtime contract violation (id audit failed, or a dataset whose
// candidate count is not 153); 2 usage error, unreadable file, dataset read error, mesh
// load failure, empty mesh, or output write failure.

#include "nosp/neural/PoseKnnIndex.hpp"
#include "nosp/render/MeshAsset.hpp"
#include "nosp/spatial/DatasetSchema.hpp"
#include "nosp/spatial/MeshDescriptor.hpp"

#include <algorithm>
#include <array>
#include <bit>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <filesystem>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <limits>
#include <numeric>
#include <span>
#include <sstream>
#include <string>
#include <utility>
#include <vector>

using namespace nosp;
using namespace nosp::spatial;
using namespace nosp::neural;
using namespace nosp::render;

namespace {

constexpr int kExitOk = 0;
constexpr int kExitContract = 1;
constexpr int kExitUsage = 2;

constexpr std::size_t kOffsetsPerAxis = 51;   // candidate index = axis * 51 + offsetIndex
constexpr std::size_t kSilhouetteBegin = 8;   // descriptor [0,8) idea-17 8D, [8,24) silhouette signature
constexpr std::size_t kSmokeRecords = 8;
constexpr double kStdFloor = 1e-9;            // z-score dims with a smaller pool std contribute 0
constexpr double kHeadroomFloor = 1e-6;
constexpr double kRegressionFactor = 1.001;
constexpr double kPi = 3.14159265358979323846;
constexpr double kNaN = std::numeric_limits<double>::quiet_NaN();

using DescVec = std::array<double, kMeshDescriptorDim>;

// ---------------------------------------------------------------------------
// Usage and formatting helpers
// ---------------------------------------------------------------------------

void PrintUsage() {
    std::cerr << "usage: nosp_knn_cross_mesh descriptor --mesh M.obj --out desc.json\n"
                 "       nosp_knn_cross_mesh transfer --target-name NAME --target-mesh M.obj\n"
                 "                    --target-ds T.nospds --pool-name A --pool-mesh A.obj\n"
                 "                    --pool-ds A.nospds [--pool-name ...] [--k-mesh 2] [--k 5]\n"
                 "                    [--eps 1e-3] [--few-shot 8,16,32] [--smoke] --out-dir DIR\n"
                 "exit codes: 0 success, 1 contract violation (id audit, candidate count), 2 usage/IO\n";
}

std::string FormatNum(double v) {
    if (!std::isfinite(v)) return "null";
    char buf[40];
    std::snprintf(buf, sizeof buf, "%.9g", v);
    return buf;
}

std::string CsvNum(double v) {
    return std::isfinite(v) ? FormatNum(v) : std::string();
}

std::string JsonStr(const std::string& s) {
    std::string out = "\"";
    for (const char c : s) {
        if (c == '"' || c == '\\') {
            out += '\\';
            out += c;
        } else if (static_cast<unsigned char>(c) < 0x20) {
            char buf[8];
            std::snprintf(buf, sizeof buf, "\\u%04x", static_cast<unsigned>(static_cast<unsigned char>(c)));
            out += buf;
        } else {
            out += c;
        }
    }
    out += '"';
    return out;
}

std::string Join(const std::vector<std::string>& parts) {
    std::string out;
    for (std::size_t i = 0; i < parts.size(); ++i) {
        if (i > 0) out += ',';
        out += parts[i];
    }
    return out;
}

std::string Named(const std::string& key, const std::string& value) {
    return JsonStr(key) + ":" + value;
}

std::string ObjectOf(const std::vector<std::string>& members) {
    return "{" + Join(members) + "}";
}

std::string NameArray(const std::vector<std::string>& names) {
    std::vector<std::string> quoted;
    quoted.reserve(names.size());
    for (const std::string& n : names) quoted.push_back(JsonStr(n));
    return "[" + Join(quoted) + "]";
}

std::string ArrayJson(std::span<const double> values) {
    std::vector<std::string> parts;
    parts.reserve(values.size());
    for (const double v : values) parts.push_back(FormatNum(v));
    return "[" + Join(parts) + "]";
}

DescVec ToDouble(const MeshDescriptor& d) {
    DescVec out{};
    for (std::size_t j = 0; j < kMeshDescriptorDim; ++j) out[j] = static_cast<double>(d.g[j]);
    return out;
}

bool WriteTextFile(const std::filesystem::path& path, const std::string& text) {
    std::error_code ec;
    if (path.has_parent_path()) {
        std::filesystem::create_directories(path.parent_path(), ec);
        if (ec) return false;
    }
    std::ofstream out(path, std::ios::trunc | std::ios::binary);
    if (!out) return false;
    out << text;
    out.close();
    return !out.fail();
}

bool ParseSize(const char* s, std::size_t& out) {
    if (!s || *s == '\0' || *s == '-') return false;
    char* end = nullptr;
    const unsigned long long v = std::strtoull(s, &end, 10);
    if (end == s || *end != '\0') return false;
    out = static_cast<std::size_t>(v);
    return true;
}

bool ParseDouble(const char* s, double& out) {
    if (!s || *s == '\0') return false;
    char* end = nullptr;
    const double v = std::strtod(s, &end);
    if (end == s || *end != '\0' || !std::isfinite(v)) return false;
    out = v;
    return true;
}

// ---------------------------------------------------------------------------
// Mesh and dataset loading
// ---------------------------------------------------------------------------

bool LoadMeshOrReport(const std::string& path, MeshData& mesh) {
    MeshLoadResult res = LoadObjMesh(path);
    if (!res.ok) {
        std::cerr << "nosp_knn_cross_mesh: cannot read mesh " << path << "\n";
        return false;
    }
    if (res.mesh.Empty()) {
        std::cerr << "nosp_knn_cross_mesh: mesh has no triangles: " << path << "\n";
        return false;
    }
    mesh = std::move(res.mesh);
    return true;
}

/// Per-mesh geometry used by the pose keys and the descriptor. Centre and radius are
/// read from the mesh before any triangle data is released.
struct MeshGeometry {
    Vector3 center{};
    float radius = 0.0f;
    std::size_t triangles = 0;
    MeshDescriptor desc{};
};

MeshGeometry MakeGeometry(const MeshData& mesh) {
    MeshGeometry g;
    g.center = mesh.Center();
    g.radius = mesh.BoundingRadius();
    g.triangles = mesh.TriangleCount();
    g.desc = ComputeMeshDescriptor(mesh.positions, mesh.triangles);
    return g;
}

/// Bit-level float equality (NaN equal to itself, +0 distinct from -0).
bool BitEqual(float a, float b) {
    return std::bit_cast<std::uint32_t>(a) == std::bit_cast<std::uint32_t>(b);
}

bool DescriptorsBitEqual(const MeshDescriptor& a, const MeshDescriptor& b) {
    for (std::size_t j = 0; j < kMeshDescriptorDim; ++j) {
        if (!BitEqual(a.g[j], b.g[j])) return false;
    }
    return true;
}

bool SameFilePath(const std::string& a, const std::string& b) {
    std::error_code ea, eb;
    const std::filesystem::path pa = std::filesystem::weakly_canonical(a, ea);
    const std::filesystem::path pb = std::filesystem::weakly_canonical(b, eb);
    if (ea || eb) return std::filesystem::path(a) == std::filesystem::path(b);
    return pa == pb;
}

/// Winner bin of a record: the lowest-index finite candidate with the smallest cost.
/// Returns -1 when no candidate is finite.
int WinnerBin(const DatasetRecord& rec) {
    int best = -1;
    double bestCost = std::numeric_limits<double>::infinity();
    for (std::size_t b = 0; b < kCandidateCount; ++b) {
        const double c = rec.costVector[b];
        if (!std::isfinite(c)) continue;
        if (best < 0 || c < bestCost) {
            best = static_cast<int>(b);
            bestCost = c;
        }
    }
    return best;
}

/// One dataset joined with its mesh: records (optionally the first 8 in smoke mode),
/// pose keys under this mesh's frame, and winner bins.
struct DataSet {
    std::string name;
    MeshGeometry geo{};
    std::vector<DatasetRecord> recs;
    std::vector<PoseKey> keys;  // one per record
    std::vector<int> bin;       // winner bin per record, -1 when none
    std::size_t skipped = 0;    // records with no winner (excluded from every index)
};

enum class LoadStatus { Ok, Usage, Contract };

void FillDerived(DataSet& d) {
    const std::size_t n = d.recs.size();
    d.keys.resize(n);
    d.bin.resize(n);
    d.skipped = 0;
    for (std::size_t i = 0; i < n; ++i) {
        const DatasetRecord& r = d.recs[i];
        d.keys[i] = MakePoseKey(Vector3{ r.pose.posX, r.pose.posY, r.pose.posZ }, d.geo.center, d.geo.radius);
        d.bin[i] = WinnerBin(r);
        if (d.bin[i] < 0) ++d.skipped;
    }
}

LoadStatus LoadDataSet(const std::string& name, const std::string& meshPath, const std::string& dsPath,
                       bool smoke, DataSet& out) {
    out.name = name;
    MeshData mesh;
    if (!LoadMeshOrReport(meshPath, mesh)) return LoadStatus::Usage;
    out.geo = MakeGeometry(mesh);

    DatasetHeader header{};
    std::string err;
    if (!DatasetFile::Read(dsPath, header, out.recs, &err)) {
        std::cerr << "nosp_knn_cross_mesh: dataset refused (" << dsPath << "): " << err << "\n";
        return LoadStatus::Usage;
    }
    if (header.candidateCount != kCandidateCount) {
        std::cerr << "nosp_knn_cross_mesh: " << dsPath << " has " << header.candidateCount
                  << " candidates, expected " << kCandidateCount << "\n";
        return LoadStatus::Contract;
    }
    if (out.recs.empty()) {
        std::cerr << "nosp_knn_cross_mesh: dataset has no records: " << dsPath << "\n";
        return LoadStatus::Usage;
    }
    if (smoke && out.recs.size() > kSmokeRecords) out.recs.resize(kSmokeRecords);
    FillDerived(out);
    return LoadStatus::Ok;
}

std::size_t CountCandidates(const DataSet& t) {
    return static_cast<std::size_t>(std::count_if(t.bin.begin(), t.bin.end(), [](int b) { return b >= 0; }));
}

// ---------------------------------------------------------------------------
// Descriptor z-scoring, mesh selection and weights
// ---------------------------------------------------------------------------

struct ZStats {
    DescVec mean{};
    DescVec sd{};  // population std over the pool meshes
};

ZStats ComputeZStats(const std::vector<DataSet>& pools) {
    ZStats z;
    const double n = static_cast<double>(pools.size());
    for (std::size_t j = 0; j < kMeshDescriptorDim; ++j) {
        double sum = 0.0;
        for (const DataSet& p : pools) sum += static_cast<double>(p.geo.desc.g[j]);
        z.mean[j] = sum / n;
        double ss = 0.0;
        for (const DataSet& p : pools) {
            const double d = static_cast<double>(p.geo.desc.g[j]) - z.mean[j];
            ss += d * d;
        }
        z.sd[j] = std::sqrt(ss / n);
    }
    return z;
}

DescVec ZOf(const MeshDescriptor& d, const ZStats& z) {
    DescVec out{};
    for (std::size_t j = 0; j < kMeshDescriptorDim; ++j) {
        out[j] = z.sd[j] < kStdFloor ? 0.0 : (static_cast<double>(d.g[j]) - z.mean[j]) / z.sd[j];
    }
    return out;
}

double Distance(const DescVec& a, const DescVec& b) {
    double s = 0.0;
    for (std::size_t j = 0; j < kMeshDescriptorDim; ++j) {
        const double d = a[j] - b[j];
        s += d * d;
    }
    return std::sqrt(s);
}

double SilhouetteCosine(const MeshDescriptor& a, const MeshDescriptor& b) {
    double dot = 0.0, na = 0.0, nb = 0.0;
    for (std::size_t j = kSilhouetteBegin; j < kMeshDescriptorDim; ++j) {
        const double x = static_cast<double>(a.g[j]);
        const double y = static_cast<double>(b.g[j]);
        dot += x * y;
        na += x * x;
        nb += y * y;
    }
    if (na <= 0.0 || nb <= 0.0) return kNaN;
    return dot / std::sqrt(na * nb);
}

/// Indices of the kMesh pools with the smallest distance, nearest first (ties: input order).
std::vector<std::size_t> NearestPools(const std::vector<double>& dist, std::size_t kMesh) {
    std::vector<std::size_t> order(dist.size());
    std::iota(order.begin(), order.end(), std::size_t{ 0 });
    std::stable_sort(order.begin(), order.end(),
                     [&dist](std::size_t x, std::size_t y) { return dist[x] < dist[y]; });
    order.resize(std::min(kMesh, order.size()));
    return order;
}

struct TransferPlan {
    DataSet target;
    std::vector<DataSet> pools;
    ZStats z{};
    std::vector<double> distance;       // per pool
    std::vector<std::size_t> selected;  // pool indices, nearest first
    std::vector<double> weight;         // per pool, 0 when not selected
    std::vector<double> silhouette;     // per pool, cosine of raw dims [8,24) vs target

    [[nodiscard]] std::uint32_t TargetSlot() const { return static_cast<std::uint32_t>(pools.size()); }
};

// ---------------------------------------------------------------------------
// Index construction and prediction
// ---------------------------------------------------------------------------

struct IndexEntry {
    std::uint32_t slot;    // mesh slot: pool index, or TargetSlot() for target views
    std::uint32_t record;  // record index within that mesh's dataset
    int bin;               // winner bin borrowed by this entry
    double weight;         // vote weight
};

struct ArmIndex {
    std::vector<IndexEntry> entries;  // aligned with keys / index ids
    std::vector<PoseKey> keys;
    PoseKnnIndex index;
};

ArmIndex MakeArmIndex(std::vector<IndexEntry> entries, std::vector<PoseKey> keys) {
    ArmIndex a;
    a.entries = std::move(entries);
    a.keys = std::move(keys);
    a.index = PoseKnnIndex(a.keys);
    return a;
}

void AddRecord(std::vector<IndexEntry>& entries, std::vector<PoseKey>& keys, const DataSet& set,
               std::size_t rec, std::uint32_t slot, double weight) {
    entries.push_back(IndexEntry{ slot, static_cast<std::uint32_t>(rec), set.bin[rec], weight });
    keys.push_back(set.keys[rec]);
}

/// Every record of \p set that has a winner.
void AddAllRecords(std::vector<IndexEntry>& entries, std::vector<PoseKey>& keys, const DataSet& set,
                   std::uint32_t slot, double weight) {
    for (std::size_t i = 0; i < set.recs.size(); ++i) {
        if (set.bin[i] >= 0) AddRecord(entries, keys, set, i, slot, weight);
    }
}

ArmIndex BuildZeroShotIndex(const TransferPlan& p) {
    std::vector<IndexEntry> entries;
    std::vector<PoseKey> keys;
    for (const std::size_t s : p.selected) {
        AddAllRecords(entries, keys, p.pools[s], static_cast<std::uint32_t>(s), p.weight[s]);
    }
    return MakeArmIndex(std::move(entries), std::move(keys));
}

std::size_t CountSlot(const ArmIndex& arm, std::uint32_t slot) {
    return static_cast<std::size_t>(std::count_if(arm.entries.begin(), arm.entries.end(),
                                                  [slot](const IndexEntry& e) { return e.slot == slot; }));
}

/// Pool entries that are the target's own dataset under another name: same triangle count and
/// bit-equal descriptor, and a record with the same viewpointId and bit-equal camera position.
std::size_t CountTargetDuplicates(const ArmIndex& arm, const DataSet& t, const std::vector<DataSet>& pools) {
    std::size_t count = 0;
    for (const IndexEntry& e : arm.entries) {
        if (e.slot >= pools.size()) continue;  // target-slot entries are counted by CountSlot
        const DataSet& pool = pools[e.slot];
        if (pool.geo.triangles != t.geo.triangles || !DescriptorsBitEqual(pool.geo.desc, t.geo.desc)) continue;
        const DatasetRecord& r = pool.recs[e.record];
        for (const DatasetRecord& tr : t.recs) {
            if (tr.pose.viewpointId == r.pose.viewpointId && BitEqual(tr.pose.posX, r.pose.posX) &&
                BitEqual(tr.pose.posY, r.pose.posY) && BitEqual(tr.pose.posZ, r.pose.posZ)) {
                ++count;
                break;
            }
        }
    }
    return count;
}

struct Scratch {
    std::vector<KnnHit> hits;  // sized once to k + 1
    std::vector<double> acc;   // one bin per candidate
};

Scratch MakeScratch(std::uint32_t k) {
    Scratch s;
    s.hits.resize(static_cast<std::size_t>(k) + 1);
    s.acc.assign(kCandidateCount, 0.0);
    return s;
}

/// Weighted vote over the hits' winner bins. Returns -1 when no hit votes.
/// Exact ties resolve to the lowest bin index (so axis X first); deterministic by design.
int VoteBin(std::span<const KnnHit> hits, const std::vector<IndexEntry>& entries, std::vector<double>& acc) {
    std::fill(acc.begin(), acc.end(), 0.0);
    for (const KnnHit& h : hits) {
        const IndexEntry& e = entries[h.id];
        acc[static_cast<std::size_t>(e.bin)] += e.weight;
    }
    int best = -1;
    double bestWeight = 0.0;
    for (std::size_t b = 0; b < acc.size(); ++b) {
        if (acc[b] > bestWeight) {
            bestWeight = acc[b];
            best = static_cast<int>(b);
        }
    }
    return best;
}

/// k nearest pool/target poses of every target view, voted into a bin.
/// \p borrowed (optional) counts the hits each index slot contributed.
std::vector<int> PredictKnn(const ArmIndex& arm, const DataSet& t, std::uint32_t k, Scratch& s,
                            std::vector<std::size_t>* borrowed) {
    std::vector<int> preds(t.recs.size(), -1);
    for (std::size_t i = 0; i < t.recs.size(); ++i) {
        const std::uint32_t n = arm.index.Query(t.keys[i], k, std::span<KnnHit>(s.hits.data(), k));
        const std::span<const KnnHit> hits(s.hits.data(), n);
        if (borrowed) {
            for (const KnnHit& h : hits) ++(*borrowed)[arm.entries[h.id].slot];
        }
        preds[i] = VoteBin(hits, arm.entries, s.acc);
    }
    return preds;
}

/// Leave-one-pose-out: query k+1, drop the view's own entry, keep the first k.
std::vector<int> PredictSelf(const ArmIndex& arm, const DataSet& t, const std::vector<std::uint32_t>& ownEntry,
                             std::uint32_t k, Scratch& s) {
    std::vector<int> preds(t.recs.size(), -1);
    for (std::size_t i = 0; i < t.recs.size(); ++i) {
        const std::uint32_t n = arm.index.Query(t.keys[i], k + 1, std::span<KnnHit>(s.hits.data(), k + 1));
        std::uint32_t kept = 0;
        for (std::uint32_t h = 0; h < n && kept < k; ++h) {
            if (s.hits[h].id != ownEntry[i]) s.hits[kept++] = s.hits[h];
        }
        preds[i] = VoteBin(std::span<const KnnHit>(s.hits.data(), kept), arm.entries, s.acc);
    }
    return preds;
}

/// Fibonacci-sphere targets f_j, each matched to the unchosen winner-bearing view with the
/// largest dot product (ties: lowest record index). Returns record indices in pick order.
std::vector<std::size_t> PickShots(const DataSet& t, std::size_t m) {
    std::vector<std::size_t> picks;
    std::vector<std::uint8_t> taken(t.recs.size(), 0);
    const double golden = kPi * (3.0 - std::sqrt(5.0));
    const std::size_t none = t.recs.size();
    for (std::size_t j = 0; j < m; ++j) {
        const double jd = static_cast<double>(j);
        const double y = 1.0 - (jd + 0.5) * 2.0 / static_cast<double>(m);
        const double rr = std::sqrt(std::max(0.0, 1.0 - y * y));
        const double phi = jd * golden;
        const std::array<double, 3> f{ std::cos(phi) * rr, y, std::sin(phi) * rr };
        std::size_t best = none;
        double bestDot = 0.0;
        for (std::size_t i = 0; i < t.recs.size(); ++i) {
            if (taken[i] || t.bin[i] < 0) continue;
            const PoseKey& key = t.keys[i];
            const double dot = static_cast<double>(key.x[0]) * f[0] + static_cast<double>(key.x[1]) * f[1] +
                               static_cast<double>(key.x[2]) * f[2];
            if (best == none || dot > bestDot) {
                best = i;
                bestDot = dot;
            }
        }
        if (best == none) break;
        taken[best] = 1;
        picks.push_back(best);
    }
    return picks;
}

int MajorityBin(const std::vector<DataSet>& pools) {
    std::vector<std::size_t> count(kCandidateCount, 0);
    for (const DataSet& p : pools) {
        for (const int b : p.bin) {
            if (b >= 0) ++count[static_cast<std::size_t>(b)];
        }
    }
    int best = -1;
    std::size_t bestCount = 0;
    for (std::size_t b = 0; b < count.size(); ++b) {
        if (count[b] > bestCount) {
            bestCount = count[b];
            best = static_cast<int>(b);
        }
    }
    return best;
}

// ---------------------------------------------------------------------------
// Scoring (idea-17 eta / cost-ratio definitions)
// ---------------------------------------------------------------------------

struct ViewOutcome {
    double pred = 0.0;   // cost used (SAH when rejected)
    double sah = 0.0;
    double opt = 0.0;
    double eta = 0.0;
    bool etaFinite = false;
    bool regression = false;
    bool rejected = false;
    bool ownMatch = false;
};

ViewOutcome ScoreView(const DataSet& t, std::size_t i, int bin) {
    const DatasetRecord& rec = t.recs[i];
    ViewOutcome o;
    o.sah = static_cast<double>(rec.sahCost);
    o.opt = static_cast<double>(rec.bestCost);
    double pred = kNaN;
    if (bin >= 0) pred = static_cast<double>(rec.costVector[static_cast<std::size_t>(bin)]);
    o.rejected = !std::isfinite(pred);
    o.pred = o.rejected ? o.sah : pred;
    const double headroom = o.sah - o.opt;
    if (headroom > kHeadroomFloor) {
        o.eta = (o.sah - o.pred) / headroom;
    } else {
        o.eta = (o.pred <= o.sah + 1e-5) ? 1.0 : 0.0;
    }
    o.etaFinite = std::isfinite(o.eta);
    o.regression = o.pred > o.sah * kRegressionFactor;
    o.ownMatch = bin >= 0 && bin == t.bin[i];
    return o;
}

struct ArmMetrics {
    std::size_t views = 0;
    double etaPooled = 0.0;
    double meanEta = 0.0;
    double medianEta = 0.0;
    double costRatio = 1.0;
    double sahRatio = 1.0;
    double regressionPct = 0.0;
    double meanCostReductionPct = 0.0;
    std::size_t rejected = 0;
    std::size_t ownMatches = 0;
};

class Accumulator {
public:
    void Reserve(std::size_t views) { etas_.reserve(views); }

    void Add(const ViewOutcome& o) {
        ++views_;
        if (o.rejected) ++rejected_;
        if (o.ownMatch) ++ownMatches_;
        if (o.regression) ++regressions_;
        const double headroom = o.sah - o.opt;
        dPred_ += o.sah - o.pred;
        dOpt_ += headroom;
        sumSah_ += o.sah;
        sumOpt_ += o.opt;
        sumPred_ += o.pred;
        if (o.etaFinite) etas_.push_back(o.eta);
    }

    [[nodiscard]] ArmMetrics Finish() const {
        ArmMetrics m;
        m.views = views_;
        m.etaPooled = dOpt_ > 1e-9 ? dPred_ / dOpt_ : 0.0;
        m.costRatio = sumOpt_ > 1e-9 ? sumPred_ / sumOpt_ : 1.0;
        m.sahRatio = sumSah_ > 1e-9 ? sumPred_ / sumSah_ : 1.0;
        m.meanEta = Mean(etas_);
        m.medianEta = Median(etas_);
        m.regressionPct = views_ > 0 ? static_cast<double>(regressions_) / static_cast<double>(views_) * 100.0 : 0.0;
        m.meanCostReductionPct = (sumSah_ - sumPred_) / std::max(sumSah_, 1e-6) * 100.0;
        m.rejected = rejected_;
        m.ownMatches = ownMatches_;
        return m;
    }

private:
    static double Mean(const std::vector<double>& v) {
        if (v.empty()) return 0.0;
        double s = 0.0;
        for (const double x : v) s += x;
        return s / static_cast<double>(v.size());
    }

    static double Median(std::vector<double> v) {
        if (v.empty()) return 0.0;
        std::sort(v.begin(), v.end());
        const std::size_t n = v.size();
        if (n % 2 == 1) return v[n / 2];
        return 0.5 * (v[n / 2 - 1] + v[n / 2]);
    }

    std::size_t views_ = 0;
    std::size_t rejected_ = 0;
    std::size_t ownMatches_ = 0;
    std::size_t regressions_ = 0;
    double dPred_ = 0.0;
    double dOpt_ = 0.0;
    double sumSah_ = 0.0;
    double sumOpt_ = 0.0;
    double sumPred_ = 0.0;
    std::vector<double> etas_;
};

void WriteCsvRow(std::ostream& os, const std::string& arm, const DataSet& t, std::size_t i, int bin,
                 const ViewOutcome& o) {
    const int offsetPerAxis = static_cast<int>(kOffsetsPerAxis);
    const int axis = bin >= 0 ? bin / offsetPerAxis : -1;
    const int offset = bin >= 0 ? bin % offsetPerAxis : -1;
    os << arm << ',' << t.recs[i].pose.viewpointId << ',' << bin << ',' << axis << ',' << offset << ','
       << CsvNum(o.pred) << ',' << CsvNum(o.sah) << ',' << CsvNum(o.opt) << ',' << CsvNum(o.eta) << ','
       << (o.regression ? 1 : 0) << ',' << t.bin[i] << ',' << (o.rejected ? 1 : 0) << '\n';
}

/// Scores the masked target views with the given predicted bins; optionally logs CSV rows.
ArmMetrics EvaluateArm(const std::string& arm, const DataSet& t, const std::vector<int>& preds,
                       const std::vector<std::uint8_t>& mask, std::ostream* csv) {
    Accumulator acc;
    acc.Reserve(t.recs.size());
    for (std::size_t i = 0; i < t.recs.size(); ++i) {
        if (!mask[i]) continue;
        const ViewOutcome o = ScoreView(t, i, preds[i]);
        acc.Add(o);
        if (csv) WriteCsvRow(*csv, arm, t, i, preds[i], o);
    }
    return acc.Finish();
}

std::string MetricsFields(const ArmMetrics& m) {
    return Join({
        Named("views", std::to_string(m.views)),
        Named("eta_pooled", FormatNum(m.etaPooled)),
        Named("mean_eta", FormatNum(m.meanEta)),
        Named("median_eta", FormatNum(m.medianEta)),
        Named("cost_ratio", FormatNum(m.costRatio)),
        Named("sah_ratio", FormatNum(m.sahRatio)),
        Named("regression_pct", FormatNum(m.regressionPct)),
        Named("mean_cost_reduction_pct", FormatNum(m.meanCostReductionPct)),
        Named("rejected_fallbacks", std::to_string(m.rejected)),
        Named("own_winner_matches", std::to_string(m.ownMatches)),
    });
}

struct ArmReport {
    std::string name;
    ArmMetrics metrics;
    std::string json;         // full arm object for summary.json
    std::string pairedName;   // non-empty when a paired comparison is printed too
    ArmMetrics paired;
};

ArmReport MakeReport(const std::string& name, const ArmMetrics& m, const std::string& extra = std::string()) {
    ArmReport r;
    r.name = name;
    r.metrics = m;
    r.json = "{" + MetricsFields(m) + extra + "}";
    return r;
}

// ---------------------------------------------------------------------------
// Arms
// ---------------------------------------------------------------------------

void RunFewShotArm(std::uint32_t k, std::size_t m, const TransferPlan& p, const ArmIndex& zero,
                   const std::vector<int>& zeroPreds, Scratch& scratch, std::ostream& csv,
                   std::vector<ArmReport>& reports) {
    const DataSet& t = p.target;
    const std::vector<std::size_t> picks = PickShots(t, m);

    std::vector<IndexEntry> entries = zero.entries;
    std::vector<PoseKey> keys = zero.keys;
    for (const std::size_t r : picks) AddRecord(entries, keys, t, r, p.TargetSlot(), 1.0);
    const ArmIndex arm = MakeArmIndex(std::move(entries), std::move(keys));

    std::vector<std::uint8_t> remaining(t.recs.size(), 1);
    std::vector<std::string> shotIds;
    for (const std::size_t r : picks) {
        remaining[r] = 0;
        shotIds.push_back(std::to_string(t.recs[r].pose.viewpointId));
    }

    const std::vector<int> preds = PredictKnn(arm, t, k, scratch, nullptr);
    const std::string name = "few_shot_" + std::to_string(m);
    const ArmMetrics fs = EvaluateArm(name, t, preds, remaining, &csv);
    const ArmMetrics same = EvaluateArm("zero_shot_same_views", t, zeroPreds, remaining, nullptr);

    const std::string extra = ",\"shot_view_ids\":[" + Join(shotIds) + "],\"zero_shot_same_views\":{" +
                              MetricsFields(same) + "}";
    ArmReport report = MakeReport(name, fs, extra);
    report.pairedName = "zero_shot_same_views";
    report.paired = same;
    reports.push_back(std::move(report));
}

void RunSelfArm(std::uint32_t k, const TransferPlan& p, Scratch& scratch, std::ostream& csv,
                std::vector<ArmReport>& reports) {
    const DataSet& t = p.target;
    std::vector<IndexEntry> entries;
    std::vector<PoseKey> keys;
    std::vector<std::uint32_t> ownEntry(t.recs.size(), neural::kNoHit);
    for (std::size_t i = 0; i < t.recs.size(); ++i) {
        if (t.bin[i] < 0) continue;
        ownEntry[i] = static_cast<std::uint32_t>(entries.size());
        AddRecord(entries, keys, t, i, p.TargetSlot(), 1.0);
    }
    const ArmIndex arm = MakeArmIndex(std::move(entries), std::move(keys));
    const std::vector<int> preds = PredictSelf(arm, t, ownEntry, k, scratch);
    const std::vector<std::uint8_t> all(t.recs.size(), 1);
    reports.push_back(MakeReport("self", EvaluateArm("self", t, preds, all, &csv)));
}

void RunConstantArm(const TransferPlan& p, std::ostream& csv, std::vector<ArmReport>& reports) {
    const DataSet& t = p.target;
    const int bin = MajorityBin(p.pools);
    const std::vector<int> preds(t.recs.size(), bin);
    const std::vector<std::uint8_t> all(t.recs.size(), 1);
    const ArmMetrics m = EvaluateArm("constant", t, preds, all, &csv);
    reports.push_back(MakeReport("constant", m, ",\"bin\":" + std::to_string(bin)));
}

// ---------------------------------------------------------------------------
// Plan, validation and output
// ---------------------------------------------------------------------------

struct PoolSpec {
    std::string name;
    std::string mesh;
    std::string ds;
};

struct TransferArgs {
    std::string targetName;
    std::string targetMesh;
    std::string targetDs;
    std::string outDir;
    std::vector<PoolSpec> pools;
    std::size_t kMesh = 2;
    std::size_t k = 5;
    double eps = 1e-3;
    std::vector<std::size_t> fewShot{ 8, 16, 32 };
    bool smoke = false;
};

bool ParseFewShot(const std::string& text, std::vector<std::size_t>& out) {
    out.clear();
    if (text.empty()) return true;
    std::size_t start = 0;
    while (true) {
        const std::size_t comma = text.find(',', start);
        const std::string token = text.substr(start, comma == std::string::npos ? std::string::npos : comma - start);
        std::size_t m = 0;
        if (!ParseSize(token.c_str(), m) || m == 0) return false;
        out.push_back(m);
        if (comma == std::string::npos) break;
        start = comma + 1;
    }
    return true;
}

bool ApplyTransferFlag(const std::string& flag, const char* value, TransferArgs& out) {
    if (flag == "--target-name") out.targetName = value;
    else if (flag == "--target-mesh") out.targetMesh = value;
    else if (flag == "--target-ds") out.targetDs = value;
    else if (flag == "--out-dir") out.outDir = value;
    else if (flag == "--pool-name") out.pools.push_back(PoolSpec{ value, "", "" });
    else if (flag == "--pool-mesh") {
        if (out.pools.empty() || !out.pools.back().mesh.empty()) return false;
        out.pools.back().mesh = value;
    } else if (flag == "--pool-ds") {
        if (out.pools.empty() || !out.pools.back().ds.empty()) return false;
        out.pools.back().ds = value;
    } else if (flag == "--k-mesh") {
        if (!ParseSize(value, out.kMesh)) return false;
    } else if (flag == "--k") {
        if (!ParseSize(value, out.k)) return false;
    } else if (flag == "--eps") {
        if (!ParseDouble(value, out.eps)) return false;
    } else if (flag == "--few-shot") {
        if (!ParseFewShot(value, out.fewShot)) return false;
    } else {
        return false;
    }
    return true;
}

bool ValidateTransfer(const TransferArgs& a) {
    if (a.targetName.empty() || a.targetMesh.empty() || a.targetDs.empty() || a.outDir.empty()) return false;
    if (a.pools.empty() || a.k < 1 || a.eps <= 0.0) return false;
    if (a.kMesh < 1 || a.kMesh > a.pools.size()) return false;
    std::vector<std::string> names{ a.targetName };
    for (const PoolSpec& p : a.pools) {
        if (p.name.empty() || p.mesh.empty() || p.ds.empty()) return false;
        if (std::find(names.begin(), names.end(), p.name) != names.end()) return false;
        names.push_back(p.name);
    }
    return true;
}

/// The target must not share a dataset or mesh file with any pool: a pool that is the
/// target's own file would leak target labels into the zero-shot index.
bool InputPathsDistinct(const TransferArgs& a) {
    for (const PoolSpec& p : a.pools) {
        if (SameFilePath(p.ds, a.targetDs) || SameFilePath(p.mesh, a.targetMesh)) {
            std::cerr << "nosp_knn_cross_mesh: pool " << p.name
                      << " reuses the target's dataset or mesh file (leakage)\n";
            return false;
        }
    }
    return true;
}

bool ParseTransfer(int argc, char** argv, TransferArgs& out) {
    for (int i = 2; i < argc; ++i) {
        const std::string flag = argv[i];
        if (flag == "--smoke") {
            out.smoke = true;
            continue;
        }
        if (i + 1 >= argc) return false;
        if (!ApplyTransferFlag(flag, argv[++i], out)) return false;
    }
    return ValidateTransfer(out) && InputPathsDistinct(out);
}

/// Non-smoke runs refuse a few-shot size the target cannot supply (smoke clamps instead).
bool CheckShotSizes(const TransferArgs& a, const DataSet& target) {
    if (a.smoke) return true;
    const std::size_t cand = CountCandidates(target);
    const std::size_t n = target.recs.size();
    for (const std::size_t m : a.fewShot) {
        if (m > cand || m >= n) {
            std::cerr << "nosp_knn_cross_mesh: --few-shot " << m << " exceeds the usable target views ("
                      << cand << " with a winner, " << n << " records; need m < records)\n";
            return false;
        }
    }
    return true;
}

LoadStatus LoadAll(const TransferArgs& a, DataSet& target, std::vector<DataSet>& pools) {
    LoadStatus st = LoadDataSet(a.targetName, a.targetMesh, a.targetDs, a.smoke, target);
    if (st != LoadStatus::Ok) return st;
    pools.resize(a.pools.size());
    for (std::size_t p = 0; p < a.pools.size(); ++p) {
        st = LoadDataSet(a.pools[p].name, a.pools[p].mesh, a.pools[p].ds, a.smoke, pools[p]);
        if (st != LoadStatus::Ok) return st;
    }
    return LoadStatus::Ok;
}

TransferPlan BuildPlan(const TransferArgs& a, DataSet target, std::vector<DataSet> pools) {
    TransferPlan p;
    p.target = std::move(target);
    p.pools = std::move(pools);
    p.z = ComputeZStats(p.pools);
    const DescVec zt = ZOf(p.target.geo.desc, p.z);
    for (const DataSet& pool : p.pools) {
        p.distance.push_back(Distance(zt, ZOf(pool.geo.desc, p.z)));
        p.silhouette.push_back(SilhouetteCosine(p.target.geo.desc, pool.geo.desc));
    }
    p.selected = NearestPools(p.distance, a.kMesh);
    p.weight.assign(p.pools.size(), 0.0);
    for (const std::size_t s : p.selected) p.weight[s] = 1.0 / (a.eps + p.distance[s]);
    return p;
}

std::string BuildSummary(const TransferArgs& a, const TransferPlan& p, std::size_t zeroIndexSize,
                         std::size_t targetEntries, const std::vector<std::size_t>& borrowed,
                         const std::vector<ArmReport>& reports) {
    std::vector<std::string> poolNames;
    std::vector<std::string> descs{ Named(p.target.name, ArrayJson(ToDouble(p.target.geo.desc))) };
    std::vector<std::string> dists, sils, skipped{ Named(p.target.name, std::to_string(p.target.skipped)) };
    std::vector<std::string> borrowedJ, weights, selectedNames;
    for (std::size_t i = 0; i < p.pools.size(); ++i) {
        const DataSet& pool = p.pools[i];
        poolNames.push_back(pool.name);
        const DescVec d = ToDouble(pool.geo.desc);
        descs.push_back(Named(pool.name, ArrayJson(d)));
        dists.push_back(Named(pool.name, FormatNum(p.distance[i])));
        sils.push_back(Named(pool.name, FormatNum(p.silhouette[i])));
        borrowedJ.push_back(Named(pool.name, std::to_string(borrowed[i])));
        skipped.push_back(Named(pool.name, std::to_string(pool.skipped)));
    }
    for (const std::size_t s : p.selected) {
        selectedNames.push_back(p.pools[s].name);
        weights.push_back(Named(p.pools[s].name, FormatNum(p.weight[s])));
    }
    std::vector<std::string> arms;
    for (const ArmReport& r : reports) arms.push_back(Named(r.name, r.json));

    const std::string zscore = ObjectOf({ Named("mean", ArrayJson(p.z.mean)), Named("std", ArrayJson(p.z.sd)) });
    const std::string idAudit = ObjectOf({ Named("index_size", std::to_string(zeroIndexSize)),
                                           Named("target_entries_in_zero_shot_index", std::to_string(targetEntries)) });
    return ObjectOf({
               Named("tool", JsonStr("nosp_knn_cross_mesh")),
               Named("target", JsonStr(a.targetName)),
               Named("pool", NameArray(poolNames)),
               Named("k_mesh", std::to_string(a.kMesh)),
               Named("k", std::to_string(a.k)),
               Named("eps", FormatNum(a.eps)),
               Named("smoke", a.smoke ? "true" : "false"),
               Named("descriptors", ObjectOf(descs)),
               Named("zscore", zscore),
               Named("mesh_distances", ObjectOf(dists)),
               Named("selected_meshes", NameArray(selectedNames)),
               Named("mesh_weights", ObjectOf(weights)),
               Named("silhouette_cosine", ObjectOf(sils)),
               Named("id_audit", idAudit),
               Named("borrowed_from", ObjectOf(borrowedJ)),
               Named("skipped_records", ObjectOf(skipped)),
               Named("arms", ObjectOf(arms)),
           }) + "\n";
}

void PrintRow(const std::string& name, const ArmMetrics& m) {
    std::cout << std::left << std::setw(24) << name << std::right << std::setw(7) << m.views << std::fixed
              << std::setprecision(4) << std::setw(12) << m.etaPooled << std::setw(12) << m.meanEta
              << std::setw(12) << m.costRatio << std::setw(10) << m.regressionPct << std::defaultfloat << "\n";
}

void PrintTable(const std::vector<ArmReport>& reports, bool smoke) {
    std::cout << std::left << std::setw(24) << "arm" << std::right << std::setw(7) << "views" << std::setw(12)
              << "eta_pooled" << std::setw(12) << "mean_eta" << std::setw(12) << "cost_ratio" << std::setw(10)
              << "regr%" << "\n";
    for (const ArmReport& r : reports) {
        PrintRow(r.name, r.metrics);
        if (!r.pairedName.empty()) PrintRow("  " + r.pairedName, r.paired);
    }
    if (smoke) std::cout << "SMOKE\n";
}

/// Runs every arm on the target and writes predictions.csv and summary.json.
int RunTransfer(const TransferArgs& a) {
    DataSet target;
    std::vector<DataSet> pools;
    const LoadStatus st = LoadAll(a, target, pools);
    if (st == LoadStatus::Contract) return kExitContract;
    if (st == LoadStatus::Usage) return kExitUsage;
    if (!CheckShotSizes(a, target)) return kExitUsage;

    const TransferPlan plan = BuildPlan(a, std::move(target), std::move(pools));
    const std::filesystem::path outDir(a.outDir);
    std::error_code ec;
    std::filesystem::create_directories(outDir, ec);
    if (ec) {
        std::cerr << "nosp_knn_cross_mesh: cannot create " << a.outDir << "\n";
        return kExitUsage;
    }
    std::ofstream csv(outDir / "predictions.csv", std::ios::trunc);
    if (!csv) {
        std::cerr << "nosp_knn_cross_mesh: cannot write " << (outDir / "predictions.csv").string() << "\n";
        return kExitUsage;
    }
    csv << "arm,viewId,bin,axis,offsetIndex,predCost,sahCost,optCost,eta,regression,ownWinner,rejectedFallback\n";

    const ArmIndex zero = BuildZeroShotIndex(plan);
    const std::uint32_t targetSlot = plan.TargetSlot();
    const std::size_t targetEntries = CountSlot(zero, targetSlot) +
                                      CountTargetDuplicates(zero, plan.target, plan.pools);
    if (targetEntries != 0) {
        std::cerr << "nosp_knn_cross_mesh: ID AUDIT FAILED: " << targetEntries
                  << " target entries in the zero-shot index\n";
        return kExitContract;
    }

    Scratch scratch = MakeScratch(static_cast<std::uint32_t>(a.k));
    const std::uint32_t k = static_cast<std::uint32_t>(a.k);
    std::vector<std::size_t> borrowed(plan.pools.size(), 0);
    const std::vector<int> zeroPreds = PredictKnn(zero, plan.target, k, scratch, &borrowed);
    const std::vector<std::uint8_t> all(plan.target.recs.size(), 1);

    std::vector<ArmReport> reports;
    reports.push_back(MakeReport("zero_shot", EvaluateArm("zero_shot", plan.target, zeroPreds, all, &csv)));

    std::vector<std::size_t> doneShots;
    const std::size_t n = plan.target.recs.size();
    const std::size_t cand = CountCandidates(plan.target);
    for (const std::size_t requested : a.fewShot) {
        const std::size_t m = a.smoke ? std::min({ requested, n - 1, cand }) : requested;
        if (m == 0 || std::find(doneShots.begin(), doneShots.end(), m) != doneShots.end()) continue;
        doneShots.push_back(m);
        RunFewShotArm(k, m, plan, zero, zeroPreds, scratch, csv, reports);
    }

    RunSelfArm(k, plan, scratch, csv, reports);
    RunConstantArm(plan, csv, reports);
    csv.close();

    const std::string summary = BuildSummary(a, plan, zero.entries.size(), targetEntries, borrowed, reports);
    if (!WriteTextFile(outDir / "summary.json", summary)) {
        std::cerr << "nosp_knn_cross_mesh: cannot write " << (outDir / "summary.json").string() << "\n";
        return kExitUsage;
    }

    std::cout << "nosp_knn_cross_mesh: target " << a.targetName << ", " << plan.pools.size()
              << " pool meshes, " << plan.selected.size() << " selected, zero-shot index "
              << zero.entries.size() << " entries\n";
    PrintTable(reports, a.smoke);
    std::cout << "report: " << (outDir / "summary.json").string() << " / "
              << (outDir / "predictions.csv").string() << "\n";
    return kExitOk;
}

// ---------------------------------------------------------------------------
// descriptor subcommand
// ---------------------------------------------------------------------------

struct DescriptorArgs {
    std::string mesh;
    std::string out;
};

bool ParseDescriptor(int argc, char** argv, DescriptorArgs& out) {
    for (int i = 2; i < argc; ++i) {
        const std::string flag = argv[i];
        if (i + 1 >= argc) return false;
        const char* value = argv[++i];
        if (flag == "--mesh") out.mesh = value;
        else if (flag == "--out") out.out = value;
        else return false;
    }
    return !out.mesh.empty() && !out.out.empty();
}

int RunDescriptor(int argc, char** argv) {
    DescriptorArgs args;
    if (!ParseDescriptor(argc, argv, args)) {
        PrintUsage();
        return kExitUsage;
    }
    MeshData mesh;
    if (!LoadMeshOrReport(args.mesh, mesh)) return kExitUsage;
    const MeshGeometry g = MakeGeometry(mesh);
    const std::string text = ObjectOf({
                                 Named("mesh", JsonStr(args.mesh)),
                                 Named("triangles", std::to_string(mesh.TriangleCount())),
                                 Named("positions", std::to_string(mesh.VertexCount())),
                                 Named("descriptor", ArrayJson(ToDouble(g.desc))),
                             }) + "\n";
    if (!WriteTextFile(args.out, text)) {
        std::cerr << "nosp_knn_cross_mesh: cannot write " << args.out << "\n";
        return kExitUsage;
    }
    return kExitOk;
}

} // namespace

int main(int argc, char** argv) {
    if (argc < 2) {
        PrintUsage();
        return kExitUsage;
    }
    const std::string command = argv[1];
    if (command == "descriptor") return RunDescriptor(argc, argv);
    if (command == "transfer") {
        TransferArgs args;
        if (!ParseTransfer(argc, argv, args)) {
            PrintUsage();
            return kExitUsage;
        }
        return RunTransfer(args);
    }
    PrintUsage();
    return kExitUsage;
}
