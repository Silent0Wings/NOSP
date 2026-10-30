// nosp_knn_prototype -- onion kNN prototype solver CLI (playground idea 32,
// onion-knn-prototype-solver; plan .ignore/implementation/plan_onion_knn_prototype_solver.md,
// contract .ignore/implementation/idea32_interfaces.md).
//
// The solver is a Tier 0.5 plane-bin cache in front of ONNX. Its prototypes are the train
// anchors kept by spatial::CondenseOutcome (lossless outcome-space condensing). Its hit rule is
// the idea-29 KnnConfidenceGate rule over those prototypes; the tool never chooses a plane by
// itself, it only reports what the solver proposes and whether the hit rule accepts it.
//
// Subcommands (every flag takes one value):
//
//   condense --dataset P.nospds --split S.csv --k K [--eps-flat 0.005] [--retention 0.97]
//            [--order-seed 0] [--mesh OBJ] --out M.nospknn [--report R.json]
//            [--prototypes-csv C.csv] [--similarity-csv S.csv]
//     Anchors = train fold, ascending record id. CondenseOutcome (k, rhoMin = retention,
//     epsilonFlat, orderSeed); the lossless invariant is re-checked with the unserved anchors
//     exempt (false -> exit 1). Prototype label = CostVectorWinner. Saved with OPEN hit thresholds.
//     The mesh is loaded only to compute the mesh hash.
//     Report keys: n_train, n_kept, reduction_ratio, n_unremovable, n_unserved, passes,
//     invariant_ok, k, order_seed, epsilon_flat, retention, distinct_winners_train,
//     distinct_bins_kept, seconds.
//     Prototypes CSV: proto,record_id,bin,axis,offset_index,ux,uy,uz,log_r,unremovable
//     --similarity-csv: the outcome-space similarity graph over the train anchors (OutcomeSimilarity.hpp,
//     S(a,b) = rho(plane_b @ pose_a) >= retention AND rho(plane_a @ pose_b) >= retention, rho =
//     EffectiveRetention; O(n^2)). One row per anchor: anchor,record_id,degree,component,component_size,
//     neighbours (anchor indices, space separated). With --report, adds sim_edges, sim_components,
//     sim_largest_component, sim_isolated, sim_min_degree, sim_max_degree, sim_mean_degree,
//     sim_kept_covered (anchors that are kept or have a kept similar neighbour).
//
//   signals  --model M.nospknn --dataset P.nospds --split S.csv --fold calib|test
//            [--mesh OBJ] --out signals.csv
//     Stored cost vectors only (no live re-measure). For each record of the fold (ascending id):
//     LookupWithSignals; the label comes from the record's OWN stored cost vector.
//     Columns: id,fold,plane,prototype,s_agree,s_margin,s_dist,rho_stored,flat_stored,pass_stored,headroom_pct
//
//   heldout  --model M.nospknn --dataset P.nospds --split S.csv --thresholds T.json
//            [--mesh OBJ] [--threads N] --out DIR
//     For each test record: the cost vector is re-measured LIVE on the real mesh (parity against
//     the stored vector is reported). Arms: knn_proto (the hit rule of T.json's knn_proto arm;
//     feasible=false never hits), nearest_proto (always hits: the planeBin of the nearest
//     prototype), constant (always hits: the most frequent train-fold winner, ties lowest bin).
//     Threads split the test records; every result is written to its own slot, so the output does
//     not depend on N. Writes DIR/heldout.csv, DIR/heldout_summary.csv, DIR/provenance.json.
//
//   paths    --model M.nospknn --dataset P.nospds --split S.csv --thresholds T.json
//            [--mesh OBJ] [--paths slow_orbit,fly_through,subpixel_jitter,fast_flick] [--hz 60]
//            [--duration 10] [--rays 32] [--seed 1337] [--radius-map M.nospvrm] --out DIR
//     Replays scripted camera paths. The oracle (PlaneRetentionProbe::ScorePose) stands in for
//     inference: a re-infer adopts the oracle axis bin. Arms: every_frame; knn_proto (hit -> skip
//     with the looked-up bin, miss -> infer); constant (infers at frame 0 only, then skips with the
//     constant bin); radius_map (only with --radius-map). Each arm keeps its held bin and FlatBVH;
//     the FlatBVH is rebuilt only when the held bin changes.
//     Writes DIR/frames.csv, DIR/summary.csv, DIR/provenance.json.
//
//   bench    --model M.nospknn [--queries 10000] [--seed 1] --out bench.json
//     Lookup latency only (smoke-sized). Random queries: direction uniform on the sphere, log(r/R)
//     uniform in the prototype key range. JSON: {n_prototypes,k,queries,p50_us,p99_us,max_us}.
//
// Output: floats with %.9g, inf / -inf / nan spelled exactly, booleans 0/1, plane / bin 65535 =
// none, prototype 4294967295 = none.
// Exit codes: 0 ok; 1 error (bad arguments, I/O, parse error, empty train fold, failed invariant,
//             threshold / model mismatch); 2 mesh missing, unloadable, or its SHA-256 differs from
//             the provenance; 3 model refused (CRC, magic, version, or mesh-hash mismatch).

#include "nosp/camera/CameraPathScript.hpp"
#include "nosp/neural/KnnConfidenceGate.hpp"
#include "nosp/neural/KnnPrototypeSolver.hpp"
#include "nosp/neural/PoseKnnIndex.hpp"
#include "nosp/neural/ValidityRadiusMap.hpp"
#include "nosp/render/MeshAsset.hpp"
#include "nosp/spatial/DatasetProvenance.hpp"
#include "nosp/spatial/DatasetSchema.hpp"
#include "nosp/spatial/DatasetVerifier.hpp"
#include "nosp/spatial/MeshSplitter.hpp"
#include "nosp/spatial/OptimalSliceEvaluator.hpp"
#include "nosp/spatial/OutcomeCondenser.hpp"
#include "nosp/spatial/OutcomeSimilarity.hpp"
#include "nosp/spatial/PlaneBinCodec.hpp"
#include "nosp/spatial/PlaneRetentionProbe.hpp"
#include "nosp/spatial/SplitFamily.hpp"

#include <nlohmann/json.hpp>

#include <algorithm>
#include <array>
#include <atomic>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <exception>
#include <filesystem>
#include <fstream>
#include <iterator>
#include <limits>
#include <map>
#include <optional>
#include <random>
#include <span>
#include <string>
#include <string_view>
#include <thread>
#include <vector>

using namespace nosp;
using namespace nosp::spatial;

namespace {

constexpr int kExitOk = 0;
constexpr int kExitError = 1;
constexpr int kExitMesh = 2;
constexpr int kExitModel = 3;

constexpr std::uint16_t kNoBin = neural::kNoPlane;
constexpr std::uint32_t kNoProto = neural::kNoHit;
constexpr float kPosInf = std::numeric_limits<float>::infinity();
constexpr float kNegInf = -std::numeric_limits<float>::infinity();
constexpr float kQuietNan = std::numeric_limits<float>::quiet_NaN();

using Costs = std::array<float, neural::kKnnGateCandidates>;
using Flags = std::map<std::string, std::string>;

static_assert(neural::kKnnGateCandidates == kCandidateCount, "153 axis candidates expected");
static_assert(kPlaneBinCount == neural::kKnnGateCandidates, "plane-bin count must match the gate candidates");

// Arm names of the heldout and paths outputs.
constexpr const char* kKnnArm = "knn_proto";
constexpr const char* kNearestArm = "nearest_proto";
constexpr const char* kConstantArm = "constant";
constexpr std::size_t kHeldoutArms = 3;
constexpr std::size_t kArmKnn = 0;
constexpr std::size_t kArmNearest = 1;
constexpr std::size_t kArmConstant = 2;
constexpr const char* kHeldoutArmNames[kHeldoutArms] = { kKnnArm, kNearestArm, kConstantArm };

void PrintUsage(std::FILE* f) {
    std::fprintf(f,
        "usage:\n"
        "  nosp_knn_prototype condense --dataset P.nospds --split S.csv --k K [--eps-flat 0.005]\n"
        "      [--retention 0.97] [--order-seed 0] [--mesh OBJ] --out M.nospknn [--report R.json]\n"
        "      [--prototypes-csv C.csv] [--similarity-csv S.csv]\n"
        "  nosp_knn_prototype signals --model M.nospknn --dataset P.nospds --split S.csv\n"
        "      --fold calib|test [--mesh OBJ] --out signals.csv\n"
        "  nosp_knn_prototype heldout --model M.nospknn --dataset P.nospds --split S.csv\n"
        "      --thresholds T.json [--mesh OBJ] [--threads N] --out DIR\n"
        "  nosp_knn_prototype paths --model M.nospknn --dataset P.nospds --split S.csv\n"
        "      --thresholds T.json [--mesh OBJ] [--paths slow_orbit,fly_through,subpixel_jitter,fast_flick]\n"
        "      [--hz 60] [--duration 10] [--rays 32] [--seed 1337] [--radius-map M.nospvrm] --out DIR\n"
        "  nosp_knn_prototype bench --model M.nospknn [--queries 10000] [--seed 1] --out bench.json\n");
}

int Fail(const std::string& message) {
    std::fprintf(stderr, "nosp_knn_prototype: %s\n", message.c_str());
    return kExitError;
}

int UsageFail(const std::string& message) {
    std::fprintf(stderr, "nosp_knn_prototype: %s\n", message.c_str());
    PrintUsage(stderr);
    return kExitError;
}

int ModelRefused(const std::string& what) {
    std::fprintf(stderr, "nosp_knn_prototype: model refused: %s\n", what.c_str());
    return kExitModel;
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

/// FNV-1a 64 (same constants as src/tools/ValidityHeatmapMain.cpp).
std::uint64_t Fnv1a64(std::string_view text) {
    std::uint64_t h = 1469598103934665603ull;
    for (const unsigned char c : text) {
        h ^= c;
        h *= 1099511628211ull;
    }
    return h;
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

/// FNV-1a 64 of the split file's bytes (provenance hash input).
bool SplitFileHash(const std::filesystem::path& path, std::uint64_t& out, std::string& err) {
    std::ifstream in(path, std::ios::binary);
    if (!in) {
        err = "cannot open split " + path.string();
        return false;
    }
    const std::string bytes((std::istreambuf_iterator<char>(in)), std::istreambuf_iterator<char>());
    out = Fnv1a64(bytes);
    return true;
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

/// Most frequent CostVectorWinner over the train fold (kNoPlane winners skipped, ties lowest bin).
/// kNoPlane when the train fold has no valid winner.
std::uint16_t ConstantBin(const std::vector<DatasetRecord>& records, const std::vector<std::string>& folds) {
    std::array<std::uint64_t, neural::kKnnGateCandidates> counts{};
    for (std::uint32_t id = 0; id < records.size(); ++id) {
        if (folds[id] != "train") continue;
        const Costs costs = CopyCosts(records[id]);
        const std::uint16_t w = neural::CostVectorWinner(costs);
        if (w < counts.size()) ++counts[w];
    }
    std::uint16_t best = kNoBin;
    std::uint64_t bestCount = 0;
    for (std::uint32_t b = 0; b < counts.size(); ++b) {
        if (counts[b] > bestCount) {
            bestCount = counts[b];
            best = static_cast<std::uint16_t>(b);
        }
    }
    return best;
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

std::size_t FindArm(const std::vector<ArmSpec>& arms, const std::string& name) {
    for (std::size_t i = 0; i < arms.size(); ++i) {
        if (arms[i].name == name) return i;
    }
    return static_cast<std::size_t>(-1);
}

/// Thresholds of the knn_proto arm, checked against the model: k must match, and the flat
/// rule (epsilon_flat, retention) must be the one the prototypes were condensed with.
/// Returns false with `err` set on any mismatch.
bool ApplyKnnThresholds(const ThresholdFile& file, neural::KnnPrototypeSolver& solver, bool& feasible,
                        std::string& err) {
    const std::size_t idx = FindArm(file.arms, kKnnArm);
    if (idx == static_cast<std::size_t>(-1)) {
        err = std::string("thresholds JSON has no arm '") + kKnnArm + "'";
        return false;
    }
    const ArmSpec& spec = file.arms[idx];
    const neural::KnnGateThresholds& model = solver.Thresholds();
    if (spec.thr.k != model.k) {
        err = "knn_proto arm k " + std::to_string(spec.thr.k) + " differs from the model k " + std::to_string(model.k);
        return false;
    }
    if (std::fabs(file.epsFlat - model.epsilonFlat) > 1e-7f || std::fabs(file.retention - model.retentionThreshold) > 1e-7f) {
        err = "thresholds epsilon_flat / retention differ from the model's flat rule";
        return false;
    }
    solver.SetHitThresholds(spec.thr.agreeMin, spec.thr.marginMin, spec.thr.distMax);
    feasible = spec.feasible;
    return true;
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
                              const std::string& dataset, const std::string& model, const std::string& meshPath,
                              const std::string& meshSha, const std::string& thresholds) {
    nlohmann::json j;
    j["tool"] = "nosp_knn_prototype";
    j["subcommand"] = subcommand;
    j["command"] = commandLine;
    j["dataset"] = dataset;
    j["model"] = model;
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
        std::fprintf(stderr, "nosp_knn_prototype: mesh '%s' missing or not the collected bytes\n", meshPath.c_str());
        return kExitMesh;
    }
    render::MeshLoadResult mesh = render::LoadObjMesh(meshPath);
    if (!mesh.ok || mesh.mesh.Empty()) {
        std::fprintf(stderr, "nosp_knn_prototype: cannot load mesh %s\n", meshPath.c_str());
        return kExitMesh;
    }
    tris = std::move(mesh.mesh.triangles);
    return kExitOk;
}

/// Loads the model against the mesh hash (0 = no mesh check). Exit 3 on refusal.
bool LoadModel(const std::string& path, std::uint64_t meshHash, std::optional<neural::KnnPrototypeSolver>& model,
               int& code) {
    try {
        model.emplace(neural::KnnPrototypeSolver::Load(path, meshHash));
        return true;
    } catch (const std::exception& e) {
        code = ModelRefused(e.what());
        return false;
    }
}

// ---------------------------------------------------------------------------
// condense
// ---------------------------------------------------------------------------

/// Train fold as the condenser input: keys, measured cost vectors, SAH costs, record ids.
struct Anchors {
    std::vector<neural::PoseKey> keys;
    std::vector<Costs> costs;
    std::vector<float> sah;
    std::vector<std::uint32_t> recordIds;
};

Anchors CollectTrainAnchors(const std::vector<DatasetRecord>& records, const std::vector<std::string>& folds,
                            const KeyFrame& kf) {
    Anchors a;
    for (std::uint32_t id = 0; id < records.size(); ++id) {
        if (folds[id] != "train") continue;
        const DatasetRecord& rec = records[id];
        a.keys.push_back(KeyOf(RecordPosition(rec), kf));
        a.costs.push_back(CopyCosts(rec));
        a.sah.push_back(rec.sahCost);
        a.recordIds.push_back(id);
    }
    return a;
}

int RunCondense(int argc, char** argv) {
    const auto startTime = std::chrono::steady_clock::now();
    Flags flags;
    std::string err;
    if (!ParseFlags(argc, argv,
                    { "dataset", "split", "k", "eps-flat", "retention", "order-seed", "mesh", "out", "report",
                      "prototypes-csv", "similarity-csv" },
                    flags, err) ||
        !RequireFlags(flags, { "dataset", "split", "k", "out" }, err)) {
        return UsageFail(err);
    }
    std::uint64_t k64 = 0;
    if (!ParseU64Text(GetFlag(flags, "k"), k64) || k64 < 1 || k64 > neural::kKnnGateMaxK) {
        return UsageFail("--k must be an integer in [1, 8]");
    }
    const std::uint32_t k = static_cast<std::uint32_t>(k64);
    double epsD = 0.005, retD = 0.97;
    std::uint64_t orderSeed = 0;
    if (!OptionalDouble(flags, "eps-flat", 0.005, epsD) || !OptionalDouble(flags, "retention", 0.97, retD)) {
        return UsageFail("--eps-flat and --retention must be numbers");
    }
    // The condenser's served rule (EffectiveRetention >= rhoMin) equals the flat rule only for rhoMin in (0, 1].
    if (!std::isfinite(retD) || !(retD > 0.0 && retD <= 1.0)) {
        return UsageFail("--retention must be a number in (0, 1]");
    }
    if (!std::isfinite(epsD) || epsD < 0.0) {
        return UsageFail("--eps-flat must be a finite number >= 0");
    }
    if (!OptionalU64(flags, "order-seed", 0, orderSeed)) return UsageFail("--order-seed must be an integer");
    const float eps = static_cast<float>(epsD);
    const float ret = static_cast<float>(retD);

    const std::filesystem::path dataset = GetFlag(flags, "dataset");
    DatasetProvenance prov;
    if (!ReadProvenance(ProvenancePathFor(dataset), prov, &err)) return Fail("provenance: " + err);
    std::vector<Triangle> tris;
    std::string meshPath, meshSha;
    if (const int code = LoadMeshChecked(prov, GetFlag(flags, "mesh"), tris, meshPath, meshSha); code != kExitOk) {
        return code;
    }
    const std::uint64_t meshHash = neural::ComputeMeshHash(tris);

    DatasetHeader header{};
    std::vector<DatasetRecord> records;
    if (!DatasetFile::Read(dataset, header, records, &err)) return Fail("dataset: " + err);
    if (header.candidateCount != neural::kKnnGateCandidates) {
        return Fail("dataset candidateCount is " + std::to_string(header.candidateCount) + ", expected 153");
    }
    const std::filesystem::path splitPath = GetFlag(flags, "split");
    std::vector<std::string> folds;
    if (!ReadSplitFile(splitPath, records.size(), folds, err)) return Fail(err);
    std::uint64_t splitHash = 0;
    if (!SplitFileHash(splitPath, splitHash, err)) return Fail(err);

    const KeyFrame kf = MakeKeyFrame(prov.sceneBounds);
    const Anchors train = CollectTrainAnchors(records, folds, kf);
    if (train.keys.empty()) return Fail("split has zero train rows: nothing to condense");

    neural::KnnGateThresholds open{};
    open.k = k;
    open.epsilonFlat = eps;
    open.retentionThreshold = ret;

    CondenseConfig cfg{};
    cfg.rhoMin = ret;
    cfg.epsilonFlat = eps;
    cfg.k = k;
    cfg.orderSeed = orderSeed;
    const CondenseResult res = CondenseOutcome(train.keys, train.costs, train.sah, cfg);
    const bool invariantOk = CheckLosslessInvariant(train.keys, train.costs, train.sah, res.kept, res.unserved, cfg);
    if (!invariantOk) return Fail("lossless invariant violated after condensing");

    // Prototypes: kept anchors in ascending order, label = cost-vector winner.
    std::vector<neural::KnnPrototype> protos;
    protos.reserve(res.kept.size());
    std::vector<std::uint16_t> winners(train.keys.size());
    for (std::size_t a = 0; a < train.keys.size(); ++a) winners[a] = neural::CostVectorWinner(train.costs[a]);
    for (const std::uint32_t a : res.kept) {
        neural::KnnPrototype p;
        p.key = train.keys[a];
        p.planeBin = winners[a];
        p.sah = train.sah[a];
        p.costs = train.costs[a];
        p.sourceRecordId = train.recordIds[a];
        protos.push_back(p);
    }

    const std::string provText = "dataset=" + std::to_string(header.payloadCrc32) + ";split=" + std::to_string(splitHash) +
                                 ";k=" + std::to_string(k) + ";eps=" + FormatNumber(eps) + ";ret=" + FormatNumber(ret) +
                                 ";seed=" + std::to_string(orderSeed);
    const std::uint64_t provenanceHash = Fnv1a64(provText);

    const std::filesystem::path outPath = GetFlag(flags, "out");
    if (!PrepareParent(outPath, err)) return Fail(err);
    try {
        neural::KnnPrototypeSolver solver(std::move(protos), open, meshHash, provenanceHash);
        solver.Save(outPath);
    } catch (const std::exception& e) {
        return Fail(std::string("cannot save model: ") + e.what());
    }
    const double seconds = std::chrono::duration<double>(std::chrono::steady_clock::now() - startTime).count();

    // Statistics.
    const std::size_t nTrain = train.keys.size();
    const std::size_t nKept = res.kept.size();
    std::vector<bool> unremovable(nTrain, false);
    for (const std::uint32_t a : res.unremovable) unremovable[a] = true;

    std::array<bool, neural::kKnnGateCandidates> seenTrain{};
    std::array<bool, neural::kKnnGateCandidates> seenKept{};
    std::uint64_t distinctTrain = 0, distinctKept = 0;
    for (std::size_t a = 0; a < nTrain; ++a) {
        const std::uint16_t w = winners[a];
        if (w < seenTrain.size() && !seenTrain[w]) {
            seenTrain[w] = true;
            ++distinctTrain;
        }
    }
    for (const std::uint32_t a : res.kept) {
        const std::uint16_t w = winners[a];
        if (w < seenKept.size() && !seenKept[w]) {
            seenKept[w] = true;
            ++distinctKept;
        }
    }

    if (flags.find("prototypes-csv") != flags.end()) {
        std::ofstream csv;
        if (!OpenOutput(GetFlag(flags, "prototypes-csv"), csv, err)) return Fail(err);
        csv << "proto,record_id,bin,axis,offset_index,ux,uy,uz,log_r,unremovable\n";
        for (std::size_t p = 0; p < res.kept.size(); ++p) {
            const std::uint32_t a = res.kept[p];
            const neural::PoseKey& key = train.keys[a];
            const std::uint16_t bin = winners[a];
            const PlaneBin pb{ bin };
            const unsigned axis = IsValidPlaneBin(pb) ? PlaneBinAxis(pb) : kNoBin;
            const unsigned offsetIndex = IsValidPlaneBin(pb) ? PlaneBinOffsetIndex(pb) : kNoBin;
            csv << p << ',' << train.recordIds[a] << ',' << bin << ',' << axis << ',' << offsetIndex << ','
                << FormatNumber(key.x[0]) << ',' << FormatNumber(key.x[1]) << ',' << FormatNumber(key.x[2]) << ','
                << FormatNumber(key.x[3]) << ',' << (unremovable[a] ? 1 : 0) << '\n';
        }
        csv.flush();
        if (!csv) return Fail("cannot write prototypes CSV");
    }

    // Outcome-space similarity graph (explicit, separate from the condenser's k-NN vote test).
    // rho(a, b) = retention of anchor b's winner at anchor a's pose; tabulated per (anchor, plane)
    // once so the O(n^2) pair loop is a table lookup.
    const bool wantSimilarity = flags.find("similarity-csv") != flags.end();
    SimilarityStats simStats{};
    std::size_t simCovered = 0;
    if (wantSimilarity) {
        const std::uint32_t kCand = neural::kKnnGateCandidates;
        std::vector<float> rhoTable(nTrain * kCand);
        for (std::size_t a = 0; a < nTrain; ++a) {
            for (std::uint32_t c = 0; c < kCand; ++c) {
                rhoTable[a * kCand + c] =
                    neural::EffectiveRetention(train.costs[a], train.sah[a], static_cast<std::uint16_t>(c), eps, ret);
            }
        }
        std::vector<std::uint8_t> hasPlane(nTrain, 0);
        for (std::size_t a = 0; a < nTrain; ++a) hasPlane[a] = winners[a] < kCand ? 1 : 0;
        const OutcomeSimilarityGraph graph = BuildOutcomeSimilarity(
            static_cast<std::uint32_t>(nTrain),
            [&](std::uint32_t a, std::uint32_t b) { return rhoTable[static_cast<std::size_t>(a) * kCand + winners[b]]; },
            ret, hasPlane);
        const SimilarityComponents comps = ConnectedComponents(graph);
        simStats = ComputeSimilarityStats(graph, comps);
        for (const std::uint8_t c : CoveredByKept(graph, res.kept)) simCovered += c;
        std::ofstream simCsv;
        if (!OpenOutput(GetFlag(flags, "similarity-csv"), simCsv, err)) return Fail(err);
        WriteSimilarityCsv(simCsv, graph, comps, train.recordIds);
        simCsv.flush();
        if (!simCsv) return Fail("cannot write similarity CSV");
    }

    if (flags.find("report") != flags.end()) {
        nlohmann::json j;
        j["n_train"] = nTrain;
        j["n_kept"] = nKept;
        j["reduction_ratio"] = Ratio(nKept, nTrain);
        j["n_unremovable"] = res.unremovable.size();
        j["n_unserved"] = res.unserved.size();
        j["passes"] = res.passes;
        j["invariant_ok"] = invariantOk;
        j["k"] = k;
        j["order_seed"] = orderSeed;
        j["epsilon_flat"] = eps;
        j["retention"] = ret;
        j["distinct_winners_train"] = distinctTrain;
        j["distinct_bins_kept"] = distinctKept;
        j["seconds"] = seconds;
        if (wantSimilarity) {
            j["sim_edges"] = simStats.edges;
            j["sim_components"] = simStats.components;
            j["sim_largest_component"] = simStats.largestComponent;
            j["sim_isolated"] = simStats.isolated;
            j["sim_min_degree"] = simStats.minDegree;
            j["sim_max_degree"] = simStats.maxDegree;
            j["sim_mean_degree"] = simStats.meanDegree;
            j["sim_kept_covered"] = simCovered;
        }
        std::string reportErr;
        if (!WriteJsonFile(GetFlag(flags, "report"), j, reportErr)) return Fail(reportErr);
    }

    std::printf("nosp_knn_prototype condense: %zu train anchors, %zu kept (%.4f), %zu unremovable, %zu unserved, %u passes -> %s\n",
                nTrain, nKept, Ratio(nKept, nTrain), res.unremovable.size(), res.unserved.size(), res.passes,
                outPath.string().c_str());
    return kExitOk;
}

// ---------------------------------------------------------------------------
// signals
// ---------------------------------------------------------------------------

int RunSignals(int argc, char** argv) {
    Flags flags;
    std::string err;
    if (!ParseFlags(argc, argv, { "model", "dataset", "split", "fold", "mesh", "out" }, flags, err) ||
        !RequireFlags(flags, { "model", "dataset", "split", "fold", "out" }, err)) {
        return UsageFail(err);
    }
    const std::string fold = GetFlag(flags, "fold");
    if (fold != "calib" && fold != "test") return UsageFail("--fold must be calib or test");

    const std::filesystem::path dataset = GetFlag(flags, "dataset");
    DatasetProvenance prov;
    if (!ReadProvenance(ProvenancePathFor(dataset), prov, &err)) return Fail("provenance: " + err);
    std::vector<Triangle> tris;
    std::string meshPath, meshSha;
    if (const int code = LoadMeshChecked(prov, GetFlag(flags, "mesh"), tris, meshPath, meshSha); code != kExitOk) {
        return code;
    }
    std::optional<neural::KnnPrototypeSolver> model;
    int code = kExitOk;
    if (!LoadModel(GetFlag(flags, "model"), neural::ComputeMeshHash(tris), model, code)) return code;
    const neural::KnnPrototypeSolver& solver = *model;
    const float eps = solver.Thresholds().epsilonFlat;
    const float ret = solver.Thresholds().retentionThreshold;

    DatasetHeader header{};
    std::vector<DatasetRecord> records;
    if (!DatasetFile::Read(dataset, header, records, &err)) return Fail("dataset: " + err);
    if (header.candidateCount != neural::kKnnGateCandidates) {
        return Fail("dataset candidateCount is " + std::to_string(header.candidateCount) + ", expected 153");
    }
    std::vector<std::string> folds;
    if (!ReadSplitFile(GetFlag(flags, "split"), records.size(), folds, err)) return Fail(err);

    const KeyFrame kf = MakeKeyFrame(prov.sceneBounds);
    const std::filesystem::path outPath = GetFlag(flags, "out");
    std::ofstream out;
    if (!OpenOutput(outPath, out, err)) return Fail(err);
    out << "id,fold,plane,prototype,s_agree,s_margin,s_dist,rho_stored,flat_stored,pass_stored,headroom_pct\n";
    std::array<neural::KnnHit, neural::kKnnGateMaxK> hits{};
    std::uint64_t rows = 0;
    for (std::uint32_t id = 0; id < records.size(); ++id) {
        if (folds[id] != fold) continue;
        const DatasetRecord& rec = records[id];
        const Costs costs = CopyCosts(rec);
        const float sah = rec.sahCost;
        neural::KnnGateDecision d{};
        const neural::KnnLookup lk = solver.LookupWithSignals(KeyOf(RecordPosition(rec), kf), hits, d);
        const float rho = neural::EffectiveRetention(costs, sah, lk.planeBin, eps, ret);
        const RetentionVerdict v = VerdictOf(costs, sah, lk.planeBin, eps, ret);
        out << id << ',' << fold << ',' << lk.planeBin << ',' << lk.prototype << ',' << FormatNumber(d.sAgree) << ','
            << FormatNumber(d.sMargin) << ',' << FormatNumber(d.sDist) << ',' << FormatNumber(rho) << ','
            << (v.flat ? 1 : 0) << ',' << (v.pass ? 1 : 0) << ',' << FormatNumber(rec.headroomPct) << '\n';
        ++rows;
    }
    out.flush();
    if (!out) return Fail("cannot write " + outPath.string());
    std::printf("nosp_knn_prototype signals: fold %s, %zu prototypes, %llu rows -> %s\n", fold.c_str(), solver.Size(),
                static_cast<unsigned long long>(rows), outPath.string().c_str());
    return kExitOk;
}

// ---------------------------------------------------------------------------
// heldout
// ---------------------------------------------------------------------------

/// Per-arm result of one test record.
struct ArmOutcome {
    bool accept = false;
    std::uint16_t plane = kNoBin;
    std::uint32_t prototype = kNoProto;
    float sAgree = kNegInf;
    float sMargin = 0.0f;
    float sDist = kPosInf;
    float rhoLive = kQuietNan;
    bool passLive = false;
};

/// Per-test-record result, written by exactly one worker.
struct HeldoutSlot {
    std::uint32_t id = 0;
    bool parityOk = false;
    bool flatLive = false;
    float headroomLive = 0.0f;
    std::array<ArmOutcome, kHeldoutArms> arms{};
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
    const neural::KnnPrototypeSolver& solver;
    bool feasible;
    std::uint16_t constantBin;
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

    // One lookup per record serves the knn and nearest arms and carries the gate signals.
    std::array<neural::KnnHit, neural::kKnnGateMaxK> hits{};
    neural::KnnGateDecision d{};
    const neural::KnnLookup lk = job.solver.LookupWithSignals(key, hits, d);
    const std::uint16_t nearestBin =
        lk.prototype == kNoProto ? kNoBin : job.solver.Prototype(lk.prototype).planeBin;

    const auto fill = [&](ArmOutcome& o, bool accept, std::uint16_t plane, std::uint32_t prototype) {
        o.accept = accept && plane != kNoBin;
        o.plane = plane;
        o.prototype = prototype;
        o.sAgree = d.sAgree;
        o.sMargin = d.sMargin;
        o.sDist = d.sDist;
        const RetentionVerdict v = VerdictOf(liveCosts, live.sahCost, plane, job.eps, job.ret);
        o.rhoLive = v.rho;
        o.passLive = v.pass;
    };
    fill(slot.arms[kArmKnn], job.feasible && lk.hit, lk.planeBin, lk.prototype);
    fill(slot.arms[kArmNearest], true, nearestBin, lk.prototype);
    fill(slot.arms[kArmConstant], true, job.constantBin, kNoProto);
}

int RunHeldout(int argc, char** argv, const std::string& commandLine) {
    Flags flags;
    std::string err;
    if (!ParseFlags(argc, argv, { "model", "dataset", "split", "thresholds", "mesh", "threads", "out" }, flags, err) ||
        !RequireFlags(flags, { "model", "dataset", "split", "thresholds", "out" }, err)) {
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

    const std::string modelPath = GetFlag(flags, "model");
    std::optional<neural::KnnPrototypeSolver> model;
    int code = kExitOk;
    if (!LoadModel(modelPath, neural::ComputeMeshHash(tris), model, code)) return code;
    neural::KnnPrototypeSolver& solver = *model;

    const std::string thresholdsPath = GetFlag(flags, "thresholds");
    ThresholdFile thresholds;
    if (!LoadThresholdFile(thresholdsPath, thresholds, err)) return Fail(err);
    bool feasible = false;
    if (!ApplyKnnThresholds(thresholds, solver, feasible, err)) return Fail(err);

    std::vector<std::string> folds;
    if (!ReadSplitFile(GetFlag(flags, "split"), ds.records.size(), folds, err)) return Fail(err);
    if (std::find(folds.begin(), folds.end(), std::string("train")) == folds.end()) {
        return Fail("split has zero train rows: the constant arm has no train fold");
    }

    const KeyFrame kf = MakeKeyFrame(prov.sceneBounds);
    const std::uint16_t constantBin = ConstantBin(ds.records, folds);

    std::vector<std::uint32_t> testIds;
    for (std::uint32_t id = 0; id < ds.records.size(); ++id) {
        if (folds[id] == "test") testIds.push_back(id);
    }

    EvaluatorConfig liveCfg = ds.evalCfg;
    liveCfg.viewDepthSteps = 0;
    const HeldoutJob job{ ds, std::span<const Triangle>(tris), liveCfg, solver, feasible, constantBin, kf,
                          solver.Thresholds().epsilonFlat, solver.Thresholds().retentionThreshold };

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
    csv << "id,arm,hit,plane,prototype,s_agree,s_margin,s_dist,rho_live,flat_live,pass_live,headroom_live_pct,parity_ok\n";
    for (const HeldoutSlot& s : slots) {
        for (std::size_t a = 0; a < kHeldoutArms; ++a) {
            const ArmOutcome& o = s.arms[a];
            csv << s.id << ',' << kHeldoutArmNames[a] << ',' << (o.accept ? 1 : 0) << ',' << o.plane << ','
                << o.prototype << ',' << FormatNumber(o.sAgree) << ',' << FormatNumber(o.sMargin) << ','
                << FormatNumber(o.sDist) << ',' << FormatNumber(o.rhoLive) << ',' << (s.flatLive ? 1 : 0) << ','
                << (o.passLive ? 1 : 0) << ',' << FormatNumber(s.headroomLive) << ',' << (s.parityOk ? 1 : 0) << '\n';
        }
    }
    csv.flush();
    if (!csv) return Fail("cannot write heldout.csv");

    std::uint64_t parityMismatches = 0;
    std::uint64_t nNonflat = 0;
    for (const HeldoutSlot& s : slots) {
        parityMismatches += s.parityOk ? 0u : 1u;
        if (!s.flatLive) ++nNonflat;
    }
    const std::uint64_t nTest = slots.size();

    std::ofstream summary;
    if (!OpenOutput(outDir / "heldout_summary.csv", summary, err)) return Fail(err);
    summary << "arm,n_test,n_nonflat,hits,hits_nonflat,passed_nonflat,precision_nonflat,hit_rate_nonflat,"
               "precision_all,hit_rate_all,parity_mismatches\n";
    for (std::size_t a = 0; a < kHeldoutArms; ++a) {
        std::uint64_t hitCount = 0, hitsNonflat = 0, passedNonflat = 0, passedHits = 0;
        for (const HeldoutSlot& s : slots) {
            const ArmOutcome& o = s.arms[a];
            if (!o.accept) continue;
            ++hitCount;
            if (o.passLive) ++passedHits;
            if (!s.flatLive) {
                ++hitsNonflat;
                if (o.passLive) ++passedNonflat;
            }
        }
        summary << kHeldoutArmNames[a] << ',' << nTest << ',' << nNonflat << ',' << hitCount << ',' << hitsNonflat << ','
                << passedNonflat << ',' << FormatNumber(Ratio(passedNonflat, hitsNonflat)) << ','
                << FormatNumber(Ratio(hitsNonflat, nNonflat)) << ',' << FormatNumber(Ratio(passedHits, hitCount)) << ','
                << FormatNumber(Ratio(hitCount, nTest)) << ',' << parityMismatches << '\n';
    }
    summary.flush();
    if (!summary) return Fail("cannot write heldout_summary.csv");

    std::string provErr;
    const nlohmann::json provJson =
        MakeProvenance("heldout", commandLine, dataset.string(), modelPath, meshPath, meshSha, thresholdsPath);
    if (!WriteJsonFile(outDir / "provenance.json", provJson, provErr)) return Fail(provErr);

    std::printf("nosp_knn_prototype heldout: %zu test records, %zu arms, %zu threads, %llu parity mismatches -> %s\n",
                slots.size(), kHeldoutArms, nThreads, static_cast<unsigned long long>(parityMismatches),
                outDir.string().c_str());
    return kExitOk;
}

// ---------------------------------------------------------------------------
// paths
// ---------------------------------------------------------------------------

enum class ArmKind : std::uint8_t { EveryFrame, Knn, Constant, RadiusMap };

/// Per-arm replay state. The held bin and its tree persist across frames.
struct ArmRun {
    std::string name;
    ArmKind kind = ArmKind::EveryFrame;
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

/// Oracle bin of a pose: PlaneBinFromAxisOffset of the winning axis candidate, else kNoBin.
std::uint16_t OracleBin(const PoseScore& score) {
    if (!score.bestAxis.valid) return kNoBin;
    return PlaneBinFromAxisOffset(score.bestAxis.axis, score.bestAxis.offset).id;
}

std::vector<ArmRun> MakeArms(const neural::ValidityRadiusMap* radiusMap) {
    std::vector<ArmRun> arms;
    ArmRun every;
    every.name = "every_frame";
    every.kind = ArmKind::EveryFrame;
    arms.push_back(std::move(every));

    ArmRun knn;
    knn.name = kKnnArm;
    knn.kind = ArmKind::Knn;
    arms.push_back(std::move(knn));

    ArmRun constant;
    constant.name = kConstantArm;
    constant.kind = ArmKind::Constant;
    arms.push_back(std::move(constant));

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
                    { "model", "dataset", "split", "thresholds", "mesh", "paths", "hz", "duration", "rays", "seed",
                      "radius-map", "out" },
                    flags, err) ||
        !RequireFlags(flags, { "model", "dataset", "split", "thresholds", "out" }, err)) {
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

    const std::string modelPath = GetFlag(flags, "model");
    std::optional<neural::KnnPrototypeSolver> model;
    int code = kExitOk;
    if (!LoadModel(modelPath, neural::ComputeMeshHash(tris), model, code)) return code;
    neural::KnnPrototypeSolver& solver = *model;

    const std::string thresholdsPath = GetFlag(flags, "thresholds");
    ThresholdFile thresholds;
    if (!LoadThresholdFile(thresholdsPath, thresholds, err)) return Fail(err);
    bool feasible = false;
    if (!ApplyKnnThresholds(thresholds, solver, feasible, err)) return Fail(err);

    std::vector<std::string> folds;
    if (!ReadSplitFile(GetFlag(flags, "split"), ds.records.size(), folds, err)) return Fail(err);
    if (std::find(folds.begin(), folds.end(), std::string("train")) == folds.end()) {
        return Fail("split has zero train rows: the constant arm has no train fold");
    }

    const KeyFrame kf = MakeKeyFrame(prov.sceneBounds);
    const std::uint16_t constantBin = ConstantBin(ds.records, folds);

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
    cfg.epsilonFlat = solver.Thresholds().epsilonFlat;
    cfg.retentionThreshold = solver.Thresholds().retentionThreshold;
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

    const neural::ValidityRadiusMap* mapPtr = radiusMap.has_value() ? &*radiusMap : nullptr;
    std::array<neural::KnnHit, neural::kKnnGateMaxK> hits{};
    for (const camera::PathKind kind : pathKinds) {
        const std::string pathName(camera::PathKindName(kind));
        camera::PathScriptConfig pcfg{};
        pcfg.kind = kind;
        pcfg.hz = static_cast<float>(hzD);
        pcfg.durationSec = static_cast<float>(durationD);
        pcfg.seed = seed;
        const std::vector<camera::PathFrame> frames = camera::GeneratePath(prov.sceneBounds, pcfg);

        std::vector<ArmRun> arms = MakeArms(mapPtr);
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
                case ArmKind::Knn: {
                    const neural::KnnLookup lk = solver.Lookup(key, hits);
                    if (feasible && lk.hit) {
                        infer = false;
                        next = lk.planeBin;
                    }
                    break;
                }
                case ArmKind::Constant:
                    // Frame 0 adopts the train-mode bin; every later frame skips with it.
                    infer = (i == 0);
                    next = constantBin;
                    break;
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
                        const SplitPlane plane = DecodePlaneBin(PlaneBin{ next }, prov.sceneBounds);
                        (void)probe.BuildHeldTree(plane, arm.bvh, scratch);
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

    nlohmann::json provJson =
        MakeProvenance("paths", commandLine, dataset.string(), modelPath, meshPath, meshSha, thresholdsPath);
    provJson["radius_map"] = radiusArg;
    provJson["hz"] = hzD;
    provJson["duration_sec"] = durationD;
    provJson["rays"] = rays;
    provJson["seed"] = seed;
    std::string provErr;
    if (!WriteJsonFile(outDir / "provenance.json", provJson, provErr)) return Fail(provErr);
    return kExitOk;
}

// ---------------------------------------------------------------------------
// bench
// ---------------------------------------------------------------------------

/// Nearest-rank percentile of a sorted, non-empty sample.
double Percentile(const std::vector<double>& sorted, std::uint64_t pct) {
    const std::uint64_t n = sorted.size();
    std::uint64_t rank = (n * pct + 99) / 100;
    if (rank < 1) rank = 1;
    return sorted[rank - 1];
}

int RunBench(int argc, char** argv) {
    Flags flags;
    std::string err;
    if (!ParseFlags(argc, argv, { "model", "queries", "seed", "out" }, flags, err) ||
        !RequireFlags(flags, { "model", "out" }, err)) {
        return UsageFail(err);
    }
    std::uint64_t queries = 10000, seed = 1;
    if (!OptionalU64(flags, "queries", 10000, queries) || queries < 1) {
        return UsageFail("--queries must be an integer >= 1");
    }
    if (!OptionalU64(flags, "seed", 1, seed)) return UsageFail("--seed must be an integer");

    std::optional<neural::KnnPrototypeSolver> model;
    int code = kExitOk;
    if (!LoadModel(GetFlag(flags, "model"), 0, model, code)) return code;
    const neural::KnnPrototypeSolver& solver = *model;

    // log(r/R) range of the prototype keys.
    float logLo = 0.0f, logHi = 0.0f;
    if (solver.Size() > 0) {
        logLo = logHi = solver.Prototype(0).key.x[3];
        for (std::uint32_t i = 1; i < solver.Size(); ++i) {
            logLo = std::min(logLo, solver.Prototype(i).key.x[3]);
            logHi = std::max(logHi, solver.Prototype(i).key.x[3]);
        }
    }

    std::mt19937_64 rng(seed);
    std::normal_distribution<float> gauss(0.0f, 1.0f);
    std::uniform_real_distribution<float> logR(logLo, logHi);
    std::array<neural::KnnHit, neural::kKnnGateMaxK> hits{};
    std::vector<double> micros;
    micros.reserve(static_cast<std::size_t>(queries));
    std::uint64_t sink = 0;
    for (std::uint64_t q = 0; q < queries; ++q) {
        float ux = 0.0f, uy = 0.0f, uz = 0.0f, len = 0.0f;
        do {
            ux = gauss(rng);
            uy = gauss(rng);
            uz = gauss(rng);
            len = std::sqrt(ux * ux + uy * uy + uz * uz);
        } while (len < 1e-6f);
        neural::PoseKey key{};
        key.x = { ux / len, uy / len, uz / len, logR(rng) };

        const auto t0 = std::chrono::steady_clock::now();
        const neural::KnnLookup r = solver.Lookup(key, hits);
        const auto t1 = std::chrono::steady_clock::now();
        sink += r.planeBin;
        micros.push_back(std::chrono::duration<double, std::micro>(t1 - t0).count());
    }
    std::sort(micros.begin(), micros.end());

    nlohmann::json j;
    j["n_prototypes"] = solver.Size();
    j["k"] = solver.Thresholds().k;
    j["queries"] = queries;
    j["p50_us"] = Percentile(micros, 50);
    j["p99_us"] = Percentile(micros, 99);
    j["max_us"] = micros.back();
    const std::string outPath = GetFlag(flags, "out");
    if (!WriteJsonFile(outPath, j, err)) return Fail(err);
    std::printf("nosp_knn_prototype bench: %zu prototypes, %llu queries, p50 %.3f us, p99 %.3f us, max %.3f us (sink %llu) -> %s\n",
                solver.Size(), static_cast<unsigned long long>(queries), Percentile(micros, 50), Percentile(micros, 99),
                micros.back(), static_cast<unsigned long long>(sink), outPath.c_str());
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
        if (subcommand == "condense") return RunCondense(argc, argv);
        if (subcommand == "signals") return RunSignals(argc, argv);
        if (subcommand == "heldout") return RunHeldout(argc, argv, commandLine);
        if (subcommand == "paths") return RunPaths(argc, argv, commandLine);
        if (subcommand == "bench") return RunBench(argc, argv);
    } catch (const std::exception& e) {
        return Fail(std::string("unhandled error: ") + e.what());
    }
    std::fprintf(stderr, "nosp_knn_prototype: unknown subcommand '%s'\n", subcommand.c_str());
    PrintUsage(stderr);
    return kExitError;
}
