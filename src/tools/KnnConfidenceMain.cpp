// nosp_knn_confidence -- kNN confidence gate CLI (playground idea 29, knn-confidence-gate;
// plan .ignore/implementation/plan_knn_confidence_gate.md, contract idea29_interfaces.md).
//
// The gate does not choose the plane. It decides whether a proposed plane (the kNN vote,
// or the currently held plane) can be trusted at a query pose, from the k nearest TRAIN
// poses of a .nospds dataset (split.csv fold `train` is the index):
//   s_agree  min over the neighbours of the retention of the proposed plane, read from each
//            neighbour's measured 153-entry cost vector (PlaneRetentionProbe flat rule);
//   s_margin (votes of the top plane - votes of the runner-up) / k;
//   s_dist   k-th neighbour distance / median leave-one-out k-th distance over the index.
//
// Subcommands (every flag takes one value):
//
//   signals  --dataset P.nospds --split S.csv --fold calib|test --k K
//            [--eps-flat 0.005] [--retention 0.97] --out signals.csv
//     For each record of the fold (ascending id): Decide with every signal disabled and no
//     held plane; the label comes from the record's OWN stored cost vector.
//     Columns: id,fold,plane,s_agree,s_margin,s_dist,rho_stored,flat_stored,pass_stored,headroom_pct
//
//   heldout  --dataset P.nospds --split S.csv --thresholds T.json [--mesh OBJ] [--threads N]
//            --out DIR
//     For each test record: the cost vector is re-measured LIVE on the real mesh (parity against
//     the stored vector is reported), then every arm of T.json decides (gate of that arm's k,
//     Accepts with the arm's thresholds; feasible=false accepts nothing). Threads split the test
//     records; every result is written to its own slot, so the output does not depend on N.
//     Writes DIR/heldout.csv, DIR/heldout_summary.csv, DIR/provenance.json.
//
//   paths    --dataset P.nospds --split S.csv --thresholds T.json [--mesh OBJ]
//            [--paths slow_orbit,fly_through,subpixel_jitter,fast_flick] [--hz 60] [--duration 10]
//            [--rays 32] [--seed 1337] [--radius-map M.nospvrm] --out DIR
//     Replays scripted camera paths. The oracle (PlaneRetentionProbe::ScorePose) stands in for
//     inference: a re-infer adopts the oracle axis bin. Arms: every_frame, g1_lookup (arm g1),
//     g2_hold (arm g1 thresholds, proposes the held plane), distance_only (arm distance_only),
//     and radius_map (only with --radius-map). Each arm keeps its held bin and FlatBVH; the
//     FlatBVH is rebuilt only when the held bin changes.
//     Writes DIR/frames.csv, DIR/summary.csv, DIR/provenance.json.
//
// Output: floats with %.9g, inf / -inf / nan spelled exactly, booleans 0/1, plane 65535 = none.
// Exit codes: 0 ok; 1 error (bad arguments, I/O, parse error, empty train fold);
//             2 mesh missing, unloadable, or its SHA-256 differs from the provenance.

#include "nosp/camera/CameraPathScript.hpp"
#include "nosp/neural/KnnConfidenceGate.hpp"
#include "nosp/neural/PoseKnnIndex.hpp"
#include "nosp/neural/ValidityRadiusMap.hpp"
#include "nosp/render/MeshAsset.hpp"
#include "nosp/spatial/DatasetProvenance.hpp"
#include "nosp/spatial/DatasetSchema.hpp"
#include "nosp/spatial/DatasetVerifier.hpp"
#include "nosp/spatial/MeshSplitter.hpp"
#include "nosp/spatial/OptimalSliceEvaluator.hpp"
#include "nosp/spatial/PlaneRetentionProbe.hpp"
#include "nosp/spatial/SplitFamily.hpp"

#include <nlohmann/json.hpp>

#include <algorithm>
#include <array>
#include <atomic>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <exception>
#include <filesystem>
#include <fstream>
#include <limits>
#include <map>
#include <optional>
#include <span>
#include <string>
#include <thread>
#include <vector>

using namespace nosp;
using namespace nosp::spatial;

namespace {

constexpr int kExitOk = 0;
constexpr int kExitError = 1;
constexpr int kExitMesh = 2;

constexpr std::uint32_t kAxisSteps = 50;                       // AxisFamily(50): 51 offsets per axis
constexpr std::uint32_t kBinsPerAxis = kAxisSteps + 1;         // bin b: axis = b / 51, step = b % 51
constexpr std::uint16_t kNoBin = neural::kNoPlane;
constexpr float kPosInf = std::numeric_limits<float>::infinity();
constexpr float kNegInf = -std::numeric_limits<float>::infinity();
constexpr float kQuietNan = std::numeric_limits<float>::quiet_NaN();

using Costs = std::array<float, neural::kKnnGateCandidates>;
using Flags = std::map<std::string, std::string>;
using GateMap = std::map<std::uint32_t, neural::KnnConfidenceGate>;

static_assert(neural::kKnnGateCandidates == kCandidateCount, "153 axis candidates expected");

void PrintUsage(std::FILE* f) {
    std::fprintf(f,
        "usage:\n"
        "  nosp_knn_confidence signals --dataset P.nospds --split S.csv --fold calib|test --k K\n"
        "      [--eps-flat 0.005] [--retention 0.97] --out signals.csv\n"
        "  nosp_knn_confidence heldout --dataset P.nospds --split S.csv --thresholds T.json\n"
        "      [--mesh OBJ] [--threads N] --out DIR\n"
        "  nosp_knn_confidence paths --dataset P.nospds --split S.csv --thresholds T.json\n"
        "      [--mesh OBJ] [--paths slow_orbit,fly_through,subpixel_jitter,fast_flick]\n"
        "      [--hz 60] [--duration 10] [--rays 32] [--seed 1337] [--radius-map M.nospvrm] --out DIR\n");
}

int Fail(const std::string& message) {
    std::fprintf(stderr, "nosp_knn_confidence: %s\n", message.c_str());
    return kExitError;
}

int UsageFail(const std::string& message) {
    std::fprintf(stderr, "nosp_knn_confidence: %s\n", message.c_str());
    PrintUsage(stderr);
    return kExitError;
}

std::string FormatNumber(double v) {
    if (std::isnan(v)) return "nan";
    if (std::isinf(v)) return v > 0.0 ? "inf" : "-inf";
    char buf[32];
    std::snprintf(buf, sizeof(buf), "%.9g", v);
    return buf;
}

double Ratio(std::uint64_t numerator, std::uint64_t denominator) {
    return denominator == 0 ? static_cast<double>(kQuietNan) : static_cast<double>(numerator) / static_cast<double>(denominator);
}

// ---------------------------------------------------------------------------
// Arguments
// ---------------------------------------------------------------------------

bool ParseFlags(int argc, char** argv, const std::vector<std::string>& allowed, Flags& out, std::string& err) {
    for (int i = 2; i < argc; i += 2) {
        const std::string flag = argv[i];
        if (flag.size() < 3 || flag.compare(0, 2, "--") != 0) {
            err = "unexpected argument '" + flag + "'";
            return false;
        }
        const std::string name = flag.substr(2);
        if (std::find(allowed.begin(), allowed.end(), name) == allowed.end()) {
            err = "unknown flag " + flag;
            return false;
        }
        if (i + 1 >= argc) {
            err = "missing value for " + flag;
            return false;
        }
        out[name] = argv[i + 1];
    }
    return true;
}

bool RequireFlags(const Flags& flags, const std::vector<std::string>& names, std::string& err) {
    for (const std::string& name : names) {
        if (flags.find(name) == flags.end()) {
            err = "missing --" + name;
            return false;
        }
    }
    return true;
}

std::string GetFlag(const Flags& flags, const std::string& name) {
    const auto it = flags.find(name);
    return it == flags.end() ? std::string{} : it->second;
}

bool ParseDoubleText(const std::string& text, double& out) {
    if (text.empty()) return false;
    char* end = nullptr;
    out = std::strtod(text.c_str(), &end);
    return end == text.c_str() + text.size();
}

bool ParseU64Text(const std::string& text, std::uint64_t& out) {
    if (text.empty() || text[0] == '-') return false;
    char* end = nullptr;
    out = std::strtoull(text.c_str(), &end, 10);
    return end == text.c_str() + text.size();
}

bool OptionalDouble(const Flags& flags, const std::string& name, double def, double& out) {
    out = def;
    if (flags.find(name) == flags.end()) return true;
    return ParseDoubleText(flags.at(name), out);
}

bool OptionalU64(const Flags& flags, const std::string& name, std::uint64_t def, std::uint64_t& out) {
    out = def;
    if (flags.find(name) == flags.end()) return true;
    return ParseU64Text(flags.at(name), out);
}

std::vector<std::string> SplitList(const std::string& value) {
    std::vector<std::string> parts;
    std::size_t start = 0;
    while (start <= value.size()) {
        auto comma = value.find(',', start);
        if (comma == std::string::npos) comma = value.size();
        if (comma > start) parts.push_back(value.substr(start, comma - start));
        start = comma + 1;
    }
    return parts;
}

// ---------------------------------------------------------------------------
// Dataset, split, keys
// ---------------------------------------------------------------------------

/// Pose-key frame of the scene: centre of the bounds and half its diagonal.
struct KeyFrame {
    Vector3 center{ 0.0f, 0.0f, 0.0f };
    float radius = 1.0f;
};

KeyFrame MakeKeyFrame(const BoundingBox& b) {
    KeyFrame kf;
    kf.center = { 0.5f * (b.min.x + b.max.x), 0.5f * (b.min.y + b.max.y), 0.5f * (b.min.z + b.max.z) };
    const float dx = b.max.x - b.min.x;
    const float dy = b.max.y - b.min.y;
    const float dz = b.max.z - b.min.z;
    kf.radius = 0.5f * std::sqrt(dx * dx + dy * dy + dz * dz);
    return kf;
}

neural::PoseKey KeyOf(const Vector3& position, const KeyFrame& kf) {
    return neural::MakePoseKey(position, kf.center, kf.radius);
}

Vector3 RecordPosition(const DatasetRecord& rec) {
    return Vector3{ rec.pose.posX, rec.pose.posY, rec.pose.posZ };
}

Costs CopyCosts(const DatasetRecord& rec) {
    Costs c{};
    std::memcpy(c.data(), rec.costVector, sizeof(c));
    return c;
}

/// Reads `id,fold` rows. Every record id 0..recordCount-1 must have exactly one row,
/// and fold must be train, calib or test.
bool ReadSplitFile(const std::filesystem::path& path, std::size_t recordCount, std::vector<std::string>& folds,
                   std::string& err) {
    std::ifstream in(path);
    if (!in) {
        err = "cannot open split " + path.string();
        return false;
    }
    std::string line;
    if (!std::getline(in, line)) {
        err = "split file is empty: " + path.string();
        return false;
    }
    if (!line.empty() && line.back() == '\r') line.pop_back();
    if (line != "id,fold") {
        err = "split header must be 'id,fold'";
        return false;
    }
    folds.assign(recordCount, std::string{});
    while (std::getline(in, line)) {
        if (!line.empty() && line.back() == '\r') line.pop_back();
        if (line.empty()) continue;
        const auto comma = line.find(',');
        if (comma == std::string::npos) {
            err = "split row without a comma: " + line;
            return false;
        }
        std::uint64_t id = 0;
        if (!ParseU64Text(line.substr(0, comma), id)) {
            err = "split row with a bad id: " + line;
            return false;
        }
        const std::string fold = line.substr(comma + 1);
        if (id >= recordCount) {
            err = "split id " + std::to_string(id) + " is outside the dataset (" + std::to_string(recordCount) + " records)";
            return false;
        }
        if (fold != "train" && fold != "calib" && fold != "test") {
            err = "split fold must be train, calib or test, got '" + fold + "'";
            return false;
        }
        if (!folds[id].empty()) {
            err = "split has two rows for id " + std::to_string(id);
            return false;
        }
        folds[id] = fold;
    }
    for (std::size_t id = 0; id < recordCount; ++id) {
        if (folds[id].empty()) {
            err = "split has no row for record id " + std::to_string(id);
            return false;
        }
    }
    return true;
}

/// The 153 axis planes of the dataset's scene: AxisFamily(50) candidate b, b = axis * 51 + step.
std::vector<SplitPlane> BuildAxisPlanes(const BoundingBox& bounds) {
    const AxisFamily family(kAxisSteps);
    const Camera3D cam{};
    const FamilyContext ctx{ cam, bounds, {}, nullptr, 0.05f };
    std::vector<FamilyCandidate> candidates(family.CandidateCount());
    family.Generate(ctx, candidates);
    std::vector<SplitPlane> planes(neural::kKnnGateCandidates);
    for (std::uint32_t b = 0; b < neural::kKnnGateCandidates; ++b) {
        planes[b] = candidates[b].plane;
    }
    return planes;
}

/// Train fold as the kNN index: keys, measured cost vectors, SAH costs and the index id -> record id map.
struct TrainIndex {
    std::vector<neural::PoseKey> keys;
    std::vector<std::uint32_t> recordIds;
    std::vector<Costs> costs;
    std::vector<float> sah;
    neural::PoseKnnIndex index;
};

bool BuildTrainIndex(const std::vector<DatasetRecord>& records, const std::vector<std::string>& folds,
                     const KeyFrame& kf, TrainIndex& out, std::string& err) {
    for (std::uint32_t id = 0; id < records.size(); ++id) {
        if (folds[id] != "train") continue;
        const DatasetRecord& rec = records[id];
        out.keys.push_back(KeyOf(RecordPosition(rec), kf));
        out.recordIds.push_back(id);
        out.costs.push_back(CopyCosts(rec));
        out.sah.push_back(rec.sahCost);
    }
    if (out.keys.empty()) {
        err = "split has zero train rows: the kNN index is empty";
        return false;
    }
    out.index = neural::PoseKnnIndex(out.keys);
    return true;
}

/// Gate for k with every signal disabled (the Decide output does not depend on the thresholds).
void EnsureGate(GateMap& gates, std::uint32_t k, const TrainIndex& train, float eps, float ret) {
    if (gates.find(k) != gates.end()) return;
    neural::KnnGateThresholds open{};
    open.k = k;
    open.epsilonFlat = eps;
    open.retentionThreshold = ret;
    gates.try_emplace(k, train.index, std::span<const Costs>(train.costs), std::span<const float>(train.sah), open);
}

// ---------------------------------------------------------------------------
// Retention helpers
// ---------------------------------------------------------------------------

double MinFiniteCost(const Costs& costs) {
    double m = std::numeric_limits<double>::infinity();
    for (float v : costs) {
        if (std::isfinite(v)) m = std::min(m, static_cast<double>(v));
    }
    return m;
}

/// Verdict of `plane` against one measured triple (plane == kNoPlane -> rejected, cHeld = +inf).
RetentionVerdict VerdictOf(const Costs& costs, float sah, std::uint16_t plane, float eps, float ret) {
    const double cHeld = (plane < costs.size()) ? static_cast<double>(costs[plane])
                                                : std::numeric_limits<double>::infinity();
    return ComputeRetentionVerdict(cHeld, MinFiniteCost(costs), static_cast<double>(sah), eps, ret);
}

// ---------------------------------------------------------------------------
// Thresholds JSON
// ---------------------------------------------------------------------------

struct ArmSpec {
    std::string name;
    neural::KnnGateThresholds thr;
    bool feasible = true;
};

struct ThresholdFile {
    float epsFlat = 0.005f;
    float retention = 0.97f;
    std::vector<ArmSpec> arms; ///< File order
};

/// Missing or null signal -> disabled value; otherwise must be a number.
bool ReadSignal(const nlohmann::ordered_json& arm, const char* key, float disabled, float& out, std::string& err) {
    if (!arm.contains(key) || arm.at(key).is_null()) {
        out = disabled;
        return true;
    }
    if (!arm.at(key).is_number()) {
        err = std::string("arm signal '") + key + "' must be a number or null";
        return false;
    }
    out = arm.at(key).get<float>();
    return true;
}

bool LoadThresholdFile(const std::string& path, ThresholdFile& out, std::string& err) {
    std::ifstream in(path);
    if (!in) {
        err = "cannot open thresholds " + path;
        return false;
    }
    nlohmann::ordered_json root;
    try {
        root = nlohmann::ordered_json::parse(in);
    } catch (const std::exception& e) {
        err = std::string("thresholds JSON: ") + e.what();
        return false;
    }
    if (!root.is_object() || !root.contains("arms") || !root.at("arms").is_object()) {
        err = "thresholds JSON needs an object 'arms'";
        return false;
    }
    try {
        out.epsFlat = root.value("epsilon_flat", 0.005f);
        out.retention = root.value("retention", 0.97f);
        const std::int64_t topK = root.value("k", std::int64_t{ 5 });
        for (const auto& item : root.at("arms").items()) {
            const nlohmann::ordered_json& arm = item.value();
            if (!arm.is_object()) {
                err = "arm '" + item.key() + "' is not an object";
                return false;
            }
            ArmSpec spec;
            spec.name = item.key();
            const std::int64_t armK = arm.value("k", topK);
            if (armK < 1 || armK > static_cast<std::int64_t>(neural::kKnnGateMaxK)) {
                err = "arm '" + item.key() + "' has k outside [1, 8]";
                return false;
            }
            spec.thr.k = static_cast<std::uint32_t>(armK);
            spec.thr.epsilonFlat = out.epsFlat;
            spec.thr.retentionThreshold = out.retention;
            if (!ReadSignal(arm, "agree_min", kNegInf, spec.thr.agreeMin, err)) return false;
            if (!ReadSignal(arm, "margin_min", kNegInf, spec.thr.marginMin, err)) return false;
            if (!ReadSignal(arm, "dist_max", kPosInf, spec.thr.distMax, err)) return false;
            spec.feasible = arm.value("feasible", true);
            out.arms.push_back(spec);
        }
    } catch (const std::exception& e) {
        err = std::string("thresholds JSON: ") + e.what();
        return false;
    }
    if (out.arms.empty()) {
        err = "thresholds JSON has no arms";
        return false;
    }
    return true;
}

/// Arm acceptance: feasible, a real proposed plane, and the arm's three signal bounds.
bool ArmAccepts(const neural::KnnGateDecision& d, const ArmSpec& spec) {
    return spec.feasible && d.plane != kNoBin && neural::KnnConfidenceGate::Accepts(d, spec.thr);
}

std::size_t FindArm(const std::vector<ArmSpec>& arms, const std::string& name) {
    for (std::size_t i = 0; i < arms.size(); ++i) {
        if (arms[i].name == name) return i;
    }
    return static_cast<std::size_t>(-1);
}

// ---------------------------------------------------------------------------
// Output
// ---------------------------------------------------------------------------

bool PrepareParent(const std::filesystem::path& file, std::string& err) {
    if (!file.has_parent_path()) return true;
    std::error_code ec;
    std::filesystem::create_directories(file.parent_path(), ec);
    if (ec) {
        err = "cannot create " + file.parent_path().string();
        return false;
    }
    return true;
}

bool OpenOutput(const std::filesystem::path& file, std::ofstream& out, std::string& err) {
    if (!PrepareParent(file, err)) return false;
    out.open(file);
    if (!out) {
        err = "cannot write " + file.string();
        return false;
    }
    return true;
}

std::string JoinCommandLine(int argc, char** argv) {
    std::string line;
    for (int i = 0; i < argc; ++i) {
        if (i) line += ' ';
        line += argv[i];
    }
    return line;
}

nlohmann::json MakeProvenance(const std::string& subcommand, const std::string& commandLine,
                              const std::string& dataset, const std::string& meshPath,
                              const std::string& meshSha, const std::string& thresholds) {
    nlohmann::json j;
    j["tool"] = "nosp_knn_confidence";
    j["subcommand"] = subcommand;
    j["command"] = commandLine;
    j["dataset"] = dataset;
    j["mesh_path"] = meshPath;
    j["mesh_sha256"] = meshSha;
    j["thresholds"] = thresholds;
    return j;
}

bool WriteJsonFile(const std::filesystem::path& file, const nlohmann::json& j, std::string& err) {
    std::ofstream out;
    if (!OpenOutput(file, out, err)) return false;
    out << j.dump(2) << '\n';
    out.flush();
    if (!out) {
        err = "cannot write " + file.string();
        return false;
    }
    return true;
}

/// Mesh = --mesh or the provenance mesh path. Its SHA-256 must equal prov.meshSha256 (exit 2
/// otherwise); it must load with a non-empty triangle soup (exit 2).
int LoadMeshChecked(const DatasetProvenance& prov, const std::string& meshArg, std::vector<Triangle>& tris,
                    std::string& meshPath, std::string& meshSha) {
    meshPath = meshArg.empty() ? prov.meshPath : meshArg;
    std::string err;
    if (meshPath.empty() || !ComputeFileSha256Hex(meshPath, meshSha, &err) || meshSha != prov.meshSha256) {
        std::fprintf(stderr, "nosp_knn_confidence: mesh '%s' missing or not the collected bytes\n", meshPath.c_str());
        return kExitMesh;
    }
    render::MeshLoadResult mesh = render::LoadObjMesh(meshPath);
    if (!mesh.ok || mesh.mesh.Empty()) {
        std::fprintf(stderr, "nosp_knn_confidence: cannot load mesh %s\n", meshPath.c_str());
        return kExitMesh;
    }
    tris = std::move(mesh.mesh.triangles);
    return kExitOk;
}

/// Per-test-record result, written by exactly one worker.
struct ArmOutcome {
    bool accept = false;
    std::uint16_t plane = kNoBin;
    float sAgree = kNegInf;
    float sMargin = 0.0f;
    float sDist = kPosInf;
    float rhoLive = kQuietNan;
    bool passLive = false;
};

struct HeldoutSlot {
    std::uint32_t id = 0;
    bool parityOk = false;
    bool flatLive = false;
    float headroomLive = 0.0f;
    std::vector<ArmOutcome> arms;
    std::string error;
};

bool ParityOk(const EvaluationResult& live, const DatasetRecord& rec) {
    if (live.costVector.size() != neural::kKnnGateCandidates) return false;
    Costs liveCosts{};
    std::copy(live.costVector.begin(), live.costVector.end(), liveCosts.begin());
    const Costs stored = CopyCosts(rec);
    if (std::memcmp(liveCosts.data(), stored.data(), sizeof(Costs)) != 0) return false;
    const float storedSah = rec.sahCost;
    return std::memcmp(&live.sahCost, &storedSah, sizeof(float)) == 0;
}

struct HeldoutJob {
    const LoadedDataset& ds;
    std::span<const Triangle> tris;
    EvaluatorConfig liveCfg;
    const GateMap& gates;
    const std::vector<ArmSpec>& specs;
    KeyFrame kf;
    float eps;
    float ret;
};

void EvaluateHeldoutRecord(const HeldoutJob& job, std::uint32_t id, HeldoutSlot& slot) {
    slot.id = id;
    const DatasetRecord& rec = job.ds.records[id];
    const Camera3D& cam = job.ds.poses[id].camera;
    const neural::PoseKey key = KeyOf(RecordPosition(rec), job.kf);

    const EvaluationResult live = OptimalSliceEvaluator::EvaluateViewpoint(job.tris, cam, job.liveCfg);
    if (live.costVector.size() != neural::kKnnGateCandidates) {
        slot.error = "live cost vector has " + std::to_string(live.costVector.size()) + " entries, expected 153 (id " +
                     std::to_string(id) + ")";
        return;
    }
    Costs liveCosts{};
    std::copy(live.costVector.begin(), live.costVector.end(), liveCosts.begin());

    slot.parityOk = ParityOk(live, rec);
    slot.headroomLive = live.headroomPct;
    slot.flatLive = VerdictOf(liveCosts, live.sahCost, kNoBin, job.eps, job.ret).flat;

    std::array<neural::KnnHit, neural::kKnnGateMaxK> hits{};
    slot.arms.assign(job.specs.size(), ArmOutcome{});
    for (std::size_t a = 0; a < job.specs.size(); ++a) {
        const ArmSpec& spec = job.specs[a];
        const neural::KnnGateDecision d = job.gates.at(spec.thr.k).Decide(key, std::nullopt, hits);
        const RetentionVerdict v = VerdictOf(liveCosts, live.sahCost, d.plane, job.eps, job.ret);
        ArmOutcome& o = slot.arms[a];
        o.accept = ArmAccepts(d, spec);
        o.plane = d.plane;
        o.sAgree = d.sAgree;
        o.sMargin = d.sMargin;
        o.sDist = d.sDist;
        o.rhoLive = v.rho;
        o.passLive = v.pass;
    }
}

// ---------------------------------------------------------------------------
// signals
// ---------------------------------------------------------------------------

int RunSignals(int argc, char** argv) {
    Flags flags;
    std::string err;
    if (!ParseFlags(argc, argv, { "dataset", "split", "fold", "k", "eps-flat", "retention", "out" }, flags, err) ||
        !RequireFlags(flags, { "dataset", "split", "fold", "k", "out" }, err)) {
        return UsageFail(err);
    }
    const std::string fold = GetFlag(flags, "fold");
    if (fold != "calib" && fold != "test") return UsageFail("--fold must be calib or test");
    std::uint64_t k64 = 0;
    if (!ParseU64Text(GetFlag(flags, "k"), k64) || k64 < 1 || k64 > neural::kKnnGateMaxK) {
        return UsageFail("--k must be an integer in [1, 8]");
    }
    const std::uint32_t k = static_cast<std::uint32_t>(k64);
    double epsD = 0.005, retD = 0.97;
    if (!OptionalDouble(flags, "eps-flat", 0.005, epsD) || !OptionalDouble(flags, "retention", 0.97, retD)) {
        return UsageFail("--eps-flat and --retention must be numbers");
    }
    const float eps = static_cast<float>(epsD);
    const float ret = static_cast<float>(retD);

    const std::filesystem::path dataset = GetFlag(flags, "dataset");
    DatasetProvenance prov;
    if (!ReadProvenance(ProvenancePathFor(dataset), prov, &err)) return Fail("provenance: " + err);
    DatasetHeader header{};
    std::vector<DatasetRecord> records;
    if (!DatasetFile::Read(dataset, header, records, &err)) return Fail("dataset: " + err);
    if (header.candidateCount != neural::kKnnGateCandidates) {
        return Fail("dataset candidateCount is " + std::to_string(header.candidateCount) + ", expected 153");
    }
    std::vector<std::string> folds;
    if (!ReadSplitFile(GetFlag(flags, "split"), records.size(), folds, err)) return Fail(err);

    const KeyFrame kf = MakeKeyFrame(prov.sceneBounds);
    TrainIndex train;
    if (!BuildTrainIndex(records, folds, kf, train, err)) return Fail(err);
    GateMap gates;
    EnsureGate(gates, k, train, eps, ret);
    const neural::KnnConfidenceGate& gate = gates.at(k);

    const std::filesystem::path outPath = GetFlag(flags, "out");
    std::ofstream out;
    if (!OpenOutput(outPath, out, err)) return Fail(err);
    out << "id,fold,plane,s_agree,s_margin,s_dist,rho_stored,flat_stored,pass_stored,headroom_pct\n";
    std::array<neural::KnnHit, neural::kKnnGateMaxK> hits{};
    for (std::uint32_t id = 0; id < records.size(); ++id) {
        if (folds[id] != fold) continue;
        const DatasetRecord& rec = records[id];
        const Costs costs = CopyCosts(rec);
        const float sah = rec.sahCost;
        const neural::KnnGateDecision d = gate.Decide(KeyOf(RecordPosition(rec), kf), std::nullopt, hits);
        const float rho = neural::EffectiveRetention(costs, sah, d.plane, eps, ret);
        const RetentionVerdict v = VerdictOf(costs, sah, d.plane, eps, ret);
        out << id << ',' << fold << ',' << d.plane << ',' << FormatNumber(d.sAgree) << ','
            << FormatNumber(d.sMargin) << ',' << FormatNumber(d.sDist) << ',' << FormatNumber(rho) << ','
            << (v.flat ? 1 : 0) << ',' << (v.pass ? 1 : 0) << ','
            << FormatNumber(rec.headroomPct) << '\n';
    }
    out.flush();
    if (!out) return Fail("cannot write " + outPath.string());
    std::printf("nosp_knn_confidence signals: fold %s, k %u, %zu train rows -> %s\n", fold.c_str(), k,
                train.keys.size(), outPath.string().c_str());
    return kExitOk;
}

// ---------------------------------------------------------------------------
// heldout
// ---------------------------------------------------------------------------

int RunHeldout(int argc, char** argv, const std::string& commandLine) {
    Flags flags;
    std::string err;
    if (!ParseFlags(argc, argv, { "dataset", "split", "thresholds", "mesh", "threads", "out" }, flags, err) ||
        !RequireFlags(flags, { "dataset", "split", "thresholds", "out" }, err)) {
        return UsageFail(err);
    }
    std::uint64_t threadsArg = 0;
    if (!OptionalU64(flags, "threads", 0, threadsArg)) return UsageFail("--threads must be an integer");
    const std::size_t threadsRequested =
        threadsArg > 0 ? static_cast<std::size_t>(threadsArg)
                       : std::max<std::size_t>(1, std::thread::hardware_concurrency());

    const std::filesystem::path dataset = GetFlag(flags, "dataset");
    DatasetProvenance prov;
    if (!ReadProvenance(ProvenancePathFor(dataset), prov, &err)) return Fail("provenance: " + err);
    std::vector<Triangle> tris;
    std::string meshPath, meshSha;
    if (const int code = LoadMeshChecked(prov, GetFlag(flags, "mesh"), tris, meshPath, meshSha); code != kExitOk) {
        return code;
    }
    LoadedDataset ds;
    if (LoadDatasetForReplay(dataset, tris, ds, err) != DatasetVerifyStatus::Ok) return Fail("dataset: " + err);
    if (ds.header.candidateCount != neural::kKnnGateCandidates) return Fail("dataset candidateCount is not 153");
    if (ds.poses.size() != ds.records.size()) return Fail("regenerated pose count differs from the record count");
    if (ds.evalCfg.stepCount != 50) {
        return Fail("dataset grid steps != 50, bin mapping assumes 153 axis candidates");
    }

    const std::string thresholdsPath = GetFlag(flags, "thresholds");
    ThresholdFile thresholds;
    if (!LoadThresholdFile(thresholdsPath, thresholds, err)) return Fail(err);

    std::vector<std::string> folds;
    if (!ReadSplitFile(GetFlag(flags, "split"), ds.records.size(), folds, err)) return Fail(err);

    const KeyFrame kf = MakeKeyFrame(prov.sceneBounds);
    TrainIndex train;
    if (!BuildTrainIndex(ds.records, folds, kf, train, err)) return Fail(err);
    GateMap gates;
    for (const ArmSpec& spec : thresholds.arms) EnsureGate(gates, spec.thr.k, train, thresholds.epsFlat, thresholds.retention);

    std::vector<std::uint32_t> testIds;
    for (std::uint32_t id = 0; id < ds.records.size(); ++id) {
        if (folds[id] == "test") testIds.push_back(id);
    }

    EvaluatorConfig liveCfg = ds.evalCfg;
    liveCfg.viewDepthSteps = 0;
    HeldoutJob job{ ds, std::span<const Triangle>(tris), liveCfg, gates, thresholds.arms, kf,
                    thresholds.epsFlat, thresholds.retention };

    std::vector<HeldoutSlot> slots(testIds.size());
    const std::size_t nThreads = std::min<std::size_t>(threadsRequested, std::max<std::size_t>(1, slots.size()));
    std::atomic<std::size_t> nextIndex{ 0 };
    const auto worker = [&]() {
        for (;;) {
            const std::size_t t = nextIndex.fetch_add(1);
            if (t >= slots.size()) break;
            try {
                EvaluateHeldoutRecord(job, testIds[t], slots[t]);
            } catch (const std::exception& e) {
                slots[t].error = "record " + std::to_string(testIds[t]) + ": " + e.what();
            }
        }
    };
    if (nThreads <= 1) {
        worker();
    } else {
        std::vector<std::thread> pool;
        pool.reserve(nThreads);
        for (std::size_t t = 0; t < nThreads; ++t) pool.emplace_back(worker);
        for (std::thread& th : pool) th.join();
    }
    for (const HeldoutSlot& s : slots) {
        if (!s.error.empty()) return Fail(s.error);
    }

    const std::filesystem::path outDir = GetFlag(flags, "out");
    std::error_code ec;
    std::filesystem::create_directories(outDir, ec);
    if (ec) return Fail("cannot create " + outDir.string());

    std::ofstream csv;
    if (!OpenOutput(outDir / "heldout.csv", csv, err)) return Fail(err);
    csv << "id,arm,accept,plane,s_agree,s_margin,s_dist,rho_live,flat_live,pass_live,headroom_live_pct,parity_ok\n";
    for (const HeldoutSlot& s : slots) {
        for (std::size_t a = 0; a < thresholds.arms.size(); ++a) {
            const ArmOutcome& o = s.arms[a];
            csv << s.id << ',' << thresholds.arms[a].name << ',' << (o.accept ? 1 : 0) << ',' << o.plane << ','
                << FormatNumber(o.sAgree) << ',' << FormatNumber(o.sMargin) << ',' << FormatNumber(o.sDist) << ','
                << FormatNumber(o.rhoLive) << ',' << (s.flatLive ? 1 : 0) << ',' << (o.passLive ? 1 : 0) << ','
                << FormatNumber(s.headroomLive) << ',' << (s.parityOk ? 1 : 0) << '\n';
        }
    }
    csv.flush();
    if (!csv) return Fail("cannot write heldout.csv");

    std::uint64_t parityMismatches = 0;
    for (const HeldoutSlot& s : slots) parityMismatches += s.parityOk ? 0u : 1u;

    std::ofstream summary;
    if (!OpenOutput(outDir / "heldout_summary.csv", summary, err)) return Fail(err);
    summary << "arm,n_test,n_nonflat,accepted,accepted_nonflat,passed_nonflat,precision_nonflat,coverage_nonflat,"
               "precision_all,coverage_all,parity_mismatches\n";
    for (std::size_t a = 0; a < thresholds.arms.size(); ++a) {
        std::uint64_t nNonflat = 0, accepted = 0, acceptedNonflat = 0, passedNonflat = 0, passedAll = 0;
        for (const HeldoutSlot& s : slots) {
            const ArmOutcome& o = s.arms[a];
            if (!s.flatLive) ++nNonflat;
            if (o.accept) {
                ++accepted;
                if (!s.flatLive) {
                    ++acceptedNonflat;
                    if (o.passLive) ++passedNonflat;
                }
                if (o.passLive) ++passedAll;
            }
        }
        const std::uint64_t nTest = slots.size();
        summary << thresholds.arms[a].name << ',' << nTest << ',' << nNonflat << ',' << accepted << ','
                << acceptedNonflat << ',' << passedNonflat << ',' << FormatNumber(Ratio(passedNonflat, acceptedNonflat))
                << ',' << FormatNumber(Ratio(acceptedNonflat, nNonflat)) << ','
                << FormatNumber(Ratio(passedAll, accepted)) << ',' << FormatNumber(Ratio(accepted, nTest)) << ','
                << parityMismatches << '\n';
    }
    summary.flush();
    if (!summary) return Fail("cannot write heldout_summary.csv");

    std::string provErr;
    const nlohmann::json provJson = MakeProvenance("heldout", commandLine, dataset.string(), meshPath, meshSha, thresholdsPath);
    if (!WriteJsonFile(outDir / "provenance.json", provJson, provErr)) return Fail(provErr);

    std::printf("nosp_knn_confidence heldout: %zu test records, %zu arms, %zu threads, %llu parity mismatches -> %s\n",
                slots.size(), thresholds.arms.size(), nThreads, static_cast<unsigned long long>(parityMismatches),
                outDir.string().c_str());
    return kExitOk;
}

// ---------------------------------------------------------------------------
// paths
// ---------------------------------------------------------------------------

enum class ArmKind : std::uint8_t { EveryFrame, Lookup, Hold, DistanceOnly, RadiusMap };

/// Per-arm replay state. The held bin and its tree persist across frames.
struct ArmRun {
    std::string name;
    ArmKind kind = ArmKind::EveryFrame;
    std::size_t spec = 0; ///< Threshold arm for Lookup, Hold (g1) and DistanceOnly
    bool hasBin = false;
    std::uint16_t bin = kNoBin;
    FlatBVH bvh;
    std::optional<neural::RadiusMapGate> radius;
    std::uint64_t frames = 0;
    std::uint64_t skips = 0;
    std::uint64_t nonflat = 0;
    std::uint64_t passes = 0;
    double sumRhoNonflat = 0.0;
    float minRhoNonflat = kPosInf;
};

/// Oracle bin of a pose: axis * 51 + lround(offset * 50) for the winning axis candidate, else kNoBin.
std::uint16_t OracleBin(const PoseScore& score) {
    if (!score.bestAxis.valid) return kNoBin;
    const long step = std::lround(static_cast<double>(score.bestAxis.offset) * static_cast<double>(kAxisSteps));
    const int axis = score.bestAxis.axis;
    if (axis < 0 || axis > 2 || step < 0 || step > static_cast<long>(kAxisSteps)) return kNoBin;
    return static_cast<std::uint16_t>(axis * static_cast<int>(kBinsPerAxis) + static_cast<int>(step));
}

std::vector<ArmRun> MakeArms(std::size_t lookupSpec, std::size_t holdSpec, std::size_t distSpec,
                             const neural::ValidityRadiusMap* radiusMap) {
    std::vector<ArmRun> arms;
    ArmRun every;
    every.name = "every_frame";
    every.kind = ArmKind::EveryFrame;
    arms.push_back(std::move(every));

    ArmRun lookup;
    lookup.name = "g1_lookup";
    lookup.kind = ArmKind::Lookup;
    lookup.spec = lookupSpec;
    arms.push_back(std::move(lookup));

    ArmRun hold;
    hold.name = "g2_hold";
    hold.kind = ArmKind::Hold;
    hold.spec = holdSpec;
    arms.push_back(std::move(hold));

    ArmRun dist;
    dist.name = "distance_only";
    dist.kind = ArmKind::DistanceOnly;
    dist.spec = distSpec;
    arms.push_back(std::move(dist));

    if (radiusMap != nullptr) {
        ArmRun radius;
        radius.name = "radius_map";
        radius.kind = ArmKind::RadiusMap;
        arms.push_back(std::move(radius));
        arms.back().radius.emplace(*radiusMap);
    }
    return arms;
}

int RunPaths(int argc, char** argv, const std::string& commandLine) {
    Flags flags;
    std::string err;
    if (!ParseFlags(argc, argv,
                    { "dataset", "split", "thresholds", "mesh", "paths", "hz", "duration", "rays", "seed",
                      "radius-map", "out" },
                    flags, err) ||
        !RequireFlags(flags, { "dataset", "split", "thresholds", "out" }, err)) {
        return UsageFail(err);
    }
    double hzD = 60.0, durationD = 10.0;
    std::uint64_t rays = 32, seed = 1337;
    if (!OptionalDouble(flags, "hz", 60.0, hzD) || !(hzD > 0.0)) return UsageFail("--hz must be a number > 0");
    if (!OptionalDouble(flags, "duration", 10.0, durationD) || !(durationD > 0.0)) {
        return UsageFail("--duration must be a number > 0");
    }
    if (!OptionalU64(flags, "rays", 32, rays) || rays < 1) return UsageFail("--rays must be an integer >= 1");
    if (!OptionalU64(flags, "seed", 1337, seed)) return UsageFail("--seed must be an integer");

    std::vector<camera::PathKind> pathKinds;
    if (flags.find("paths") != flags.end()) {
        for (const std::string& name : SplitList(flags.at("paths"))) {
            camera::PathKind kind{};
            if (!camera::ParsePathKind(name, kind)) return UsageFail("unknown path '" + name + "'");
            pathKinds.push_back(kind);
        }
    } else {
        pathKinds = { camera::PathKind::SlowOrbit, camera::PathKind::FlyThrough, camera::PathKind::SubpixelJitter,
                      camera::PathKind::FastFlick };
    }
    if (pathKinds.empty()) return UsageFail("--paths lists no path");

    const std::filesystem::path dataset = GetFlag(flags, "dataset");
    DatasetProvenance prov;
    if (!ReadProvenance(ProvenancePathFor(dataset), prov, &err)) return Fail("provenance: " + err);
    std::vector<Triangle> tris;
    std::string meshPath, meshSha;
    if (const int code = LoadMeshChecked(prov, GetFlag(flags, "mesh"), tris, meshPath, meshSha); code != kExitOk) {
        return code;
    }
    LoadedDataset ds;
    if (LoadDatasetForReplay(dataset, tris, ds, err) != DatasetVerifyStatus::Ok) return Fail("dataset: " + err);
    if (ds.header.candidateCount != neural::kKnnGateCandidates) return Fail("dataset candidateCount is not 153");
    if (ds.poses.size() != ds.records.size()) return Fail("regenerated pose count differs from the record count");
    if (ds.evalCfg.stepCount != 50) {
        return Fail("dataset grid steps != 50, bin mapping assumes 153 axis candidates");
    }

    const std::string thresholdsPath = GetFlag(flags, "thresholds");
    ThresholdFile thresholds;
    if (!LoadThresholdFile(thresholdsPath, thresholds, err)) return Fail(err);
    const std::size_t lookupSpec = FindArm(thresholds.arms, "g1");
    const std::size_t distSpec = FindArm(thresholds.arms, "distance_only");
    if (lookupSpec == static_cast<std::size_t>(-1)) return Fail("thresholds JSON has no arm 'g1'");
    if (distSpec == static_cast<std::size_t>(-1)) return Fail("thresholds JSON has no arm 'distance_only'");
    const std::size_t g2Spec = FindArm(thresholds.arms, "g2");
    const std::size_t holdSpec = g2Spec == static_cast<std::size_t>(-1) ? lookupSpec : g2Spec;
    const std::string g2Source =
        g2Spec == static_cast<std::size_t>(-1) ? "g1 (borrowed, uncalibrated for held planes)" : "g2";

    std::vector<std::string> folds;
    if (!ReadSplitFile(GetFlag(flags, "split"), ds.records.size(), folds, err)) return Fail(err);

    const KeyFrame kf = MakeKeyFrame(prov.sceneBounds);
    const std::vector<SplitPlane> planes = BuildAxisPlanes(prov.sceneBounds);
    TrainIndex train;
    if (!BuildTrainIndex(ds.records, folds, kf, train, err)) return Fail(err);
    GateMap gates;
    for (const ArmSpec& spec : thresholds.arms) EnsureGate(gates, spec.thr.k, train, thresholds.epsFlat, thresholds.retention);

    std::optional<neural::ValidityRadiusMap> radiusMap;
    const std::string radiusArg = GetFlag(flags, "radius-map");
    if (!radiusArg.empty()) {
        try {
            radiusMap.emplace(neural::ValidityRadiusMap::Load(radiusArg));
        } catch (const std::exception& e) {
            return Fail("radius map: " + std::string(e.what()));
        }
    }

    ProbeConfig cfg{};
    static_cast<EvaluatorConfig&>(cfg) = ds.evalCfg;
    cfg.rayGridResolution = static_cast<std::uint32_t>(rays);
    cfg.viewDepthSteps = 0;
    cfg.epsilonFlat = thresholds.epsFlat;
    cfg.retentionThreshold = thresholds.retention;
    const PlaneRetentionProbe probe(std::span<const Triangle>(tris), cfg);

    PoseScoreScratch scratch;
    scratch.Reserve(tris.size(), static_cast<std::size_t>(rays) * static_cast<std::size_t>(rays), cfg.stepCount, 0);

    const std::filesystem::path outDir = GetFlag(flags, "out");
    std::error_code ec;
    std::filesystem::create_directories(outDir, ec);
    if (ec) return Fail("cannot create " + outDir.string());
    std::ofstream framesCsv;
    std::ofstream summaryCsv;
    if (!OpenOutput(outDir / "frames.csv", framesCsv, err)) return Fail(err);
    if (!OpenOutput(outDir / "summary.csv", summaryCsv, err)) return Fail(err);
    framesCsv << "path,arm,frame,decision,plane,rho,flat,pass\n";
    summaryCsv << "path,arm,frames,skips,skip_rate,nonflat_frames,mean_rho_nonflat,min_rho_nonflat,pct_frames_pass\n";

    const bool withRadius = radiusMap.has_value();
    const neural::ValidityRadiusMap* mapPtr = withRadius ? &*radiusMap : nullptr;
    std::array<neural::KnnHit, neural::kKnnGateMaxK> hits{};
    for (const camera::PathKind kind : pathKinds) {
        const std::string pathName(camera::PathKindName(kind));
        camera::PathScriptConfig pcfg{};
        pcfg.kind = kind;
        pcfg.hz = static_cast<float>(hzD);
        pcfg.durationSec = static_cast<float>(durationD);
        pcfg.seed = seed;
        const std::vector<camera::PathFrame> frames = camera::GeneratePath(prov.sceneBounds, pcfg);

        std::vector<ArmRun> arms = MakeArms(lookupSpec, holdSpec, distSpec, mapPtr);
        for (std::uint32_t i = 0; i < frames.size(); ++i) {
            const Camera3D& cam = frames[i].camera;
            const neural::PoseKey key = KeyOf(cam.position, kf);
            const PoseScore score = probe.ScorePose(cam, scratch);
            const std::uint16_t oracle = OracleBin(score);
            const double cOptAxis = score.bestAxis.valid ? static_cast<double>(score.bestAxis.cost)
                                                         : std::numeric_limits<double>::infinity();

            for (ArmRun& arm : arms) {
                bool infer = true;
                std::uint16_t next = oracle;
                switch (arm.kind) {
                case ArmKind::EveryFrame:
                    break;
                case ArmKind::Lookup:
                case ArmKind::DistanceOnly: {
                    const ArmSpec& spec = thresholds.arms[arm.spec];
                    const neural::KnnGateDecision d = gates.at(spec.thr.k).Decide(key, std::nullopt, hits);
                    if (ArmAccepts(d, spec)) {
                        infer = false;
                        next = d.plane;
                    }
                    break;
                }
                case ArmKind::Hold: {
                    if (i > 0) {
                        const ArmSpec& spec = thresholds.arms[arm.spec];
                        const neural::KnnGateDecision d = gates.at(spec.thr.k).Decide(key, arm.bin, hits);
                        if (ArmAccepts(d, spec)) {
                            infer = false;
                            next = arm.bin;
                        }
                    }
                    break;
                }
                case ArmKind::RadiusMap:
                    infer = arm.radius->ShouldInfer(cam);
                    if (infer) {
                        arm.radius->OnInferred(cam);
                    } else {
                        next = arm.bin;
                    }
                    break;
                }

                if (!arm.hasBin || next != arm.bin) {
                    if (next == kNoBin) {
                        arm.bvh = FlatBVH{};
                    } else {
                        (void)probe.BuildHeldTree(planes[next], arm.bvh, scratch);
                    }
                    arm.bin = next;
                    arm.hasBin = true;
                }
                const double cHeld = probe.TraceHeld(arm.bvh, scratch.rays, scratch.hits);
                const RetentionVerdict v = ComputeRetentionVerdict(cHeld, cOptAxis, score.cSah, cfg.epsilonFlat,
                                                                   cfg.retentionThreshold);

                framesCsv << pathName << ',' << arm.name << ',' << i << ',' << (infer ? "infer" : "skip") << ','
                          << arm.bin << ',' << FormatNumber(v.rho) << ',' << (v.flat ? 1 : 0) << ','
                          << (v.pass ? 1 : 0) << '\n';

                ++arm.frames;
                if (!infer) ++arm.skips;
                if (v.pass) ++arm.passes;
                if (!v.flat) {
                    ++arm.nonflat;
                    arm.sumRhoNonflat += std::isinf(v.rho) && v.rho < 0.0f ? 0.0 : static_cast<double>(v.rho);
                    arm.minRhoNonflat = std::min(arm.minRhoNonflat, v.rho);
                }
            }
        }

        for (const ArmRun& arm : arms) {
            summaryCsv << pathName << ',' << arm.name << ',' << arm.frames << ',' << arm.skips << ','
                       << FormatNumber(Ratio(arm.skips, arm.frames)) << ',' << arm.nonflat << ','
                       << FormatNumber(arm.nonflat ? arm.sumRhoNonflat / static_cast<double>(arm.nonflat) : kQuietNan)
                       << ',' << FormatNumber(arm.nonflat ? static_cast<double>(arm.minRhoNonflat) : kQuietNan) << ','
                       << FormatNumber(100.0 * Ratio(arm.passes, arm.frames)) << '\n';
            std::printf("  %-16s %-14s frames=%llu skips=%llu nonflat=%llu\n", pathName.c_str(), arm.name.c_str(),
                        static_cast<unsigned long long>(arm.frames), static_cast<unsigned long long>(arm.skips),
                        static_cast<unsigned long long>(arm.nonflat));
        }
    }
    framesCsv.flush();
    summaryCsv.flush();
    if (!framesCsv || !summaryCsv) return Fail("cannot write frames.csv / summary.csv");

    nlohmann::json provJson = MakeProvenance("paths", commandLine, dataset.string(), meshPath, meshSha, thresholdsPath);
    provJson["radius_map"] = radiusArg;
    provJson["hz"] = hzD;
    provJson["duration_sec"] = durationD;
    provJson["rays"] = rays;
    provJson["seed"] = seed;
    provJson["g2_thresholds"] = g2Source;
    std::string provErr;
    if (!WriteJsonFile(outDir / "provenance.json", provJson, provErr)) return Fail(provErr);
    return kExitOk;
}

} // namespace

int main(int argc, char** argv) {
    if (argc < 2) {
        PrintUsage(stderr);
        return kExitError;
    }
    const std::string subcommand = argv[1];
    if (subcommand == "--help" || subcommand == "-h" || subcommand == "help") {
        PrintUsage(stdout);
        return kExitOk;
    }
    const std::string commandLine = JoinCommandLine(argc, argv);
    try {
        if (subcommand == "signals") return RunSignals(argc, argv);
        if (subcommand == "heldout") return RunHeldout(argc, argv, commandLine);
        if (subcommand == "paths") return RunPaths(argc, argv, commandLine);
    } catch (const std::exception& e) {
        return Fail(std::string("unhandled error: ") + e.what());
    }
    std::fprintf(stderr, "nosp_knn_confidence: unknown subcommand '%s'\n", subcommand.c_str());
    PrintUsage(stderr);
    return kExitError;
}
