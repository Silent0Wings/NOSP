// nosp_onion_kmedoids -- fits the k-medoids prototype set of playground idea 36 and writes a
// standard .nospknn, so `nosp_knn_prototype signals|heldout|paths` evaluate it unchanged
// (plan_onion_kmedoids_prototype_solver.md section 3).
//
//   nosp_onion_kmedoids --dataset P.nospds --split S.csv --clusters K --out M.nospknn
//       [--k 5] [--graph-neighbours 8] [--eps-flat 0.005] [--retention 0.97] [--mesh OBJ]
//       [--report R.json] [--prototypes-csv C.csv]
//
// Anchors = train fold, ascending record id. Key frame, mesh check and split format match
// `nosp_knn_prototype condense`. --k is the vote k stored in the model. Saved with OPEN hit
// thresholds.
// Report keys: n_train, n_excluded_no_plane, clusters, clusters_used, graph_neighbours, k,
// n_prototypes, reduction_ratio, pam_cost, train_served, train_served_fraction,
// distinct_winners_train, distinct_bins_kept, epsilon_flat, retention, seconds.
// train_served counts train anchors whose own measured costs keep the solver's voted plane
// at rho >= retention (reported; this variant has no lossless invariant).
// Prototypes CSV: proto,record_id,bin,axis,offset_index,ux,uy,uz,log_r,cluster,component_size
// Exit codes: 0 ok; 1 error; 2 mesh missing, unloadable, or not the collected bytes.

#include "nosp/neural/KnnPrototypeSolver.hpp"
#include "nosp/neural/ValidityRadiusMap.hpp"
#include "nosp/onionkm/OutcomeClusters.hpp"
#include "nosp/render/MeshAsset.hpp"
#include "nosp/spatial/DatasetProvenance.hpp"
#include "nosp/spatial/DatasetSchema.hpp"
#include "nosp/spatial/DatasetVerifier.hpp"
#include "nosp/spatial/PlaneBinCodec.hpp"

#include <nlohmann/json.hpp>

#include <array>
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
#include <map>
#include <string>
#include <string_view>
#include <utility>
#include <vector>

using namespace nosp;
using namespace nosp::spatial;

namespace {

constexpr int kExitOk = 0;
constexpr int kExitError = 1;
constexpr int kExitMesh = 2;

int Fail(const std::string& message) {
    std::fprintf(stderr, "nosp_onion_kmedoids: %s\n", message.c_str());
    return kExitError;
}

std::string FormatNumber(double v) {
    char buf[32];
    std::snprintf(buf, sizeof(buf), "%.9g", v);
    return buf;
}

/// FNV-1a 64 (same constants as src/tools/KnnPrototypeMain.cpp).
std::uint64_t Fnv1a64(std::string_view text) {
    std::uint64_t h = 1469598103934665603ull;
    for (const unsigned char c : text) {
        h ^= c;
        h *= 1099511628211ull;
    }
    return h;
}

bool ParseU32(const std::string& text, std::uint32_t& out) {
    if (text.empty() || text[0] == '-') return false;
    char* end = nullptr;
    const unsigned long long v = std::strtoull(text.c_str(), &end, 10);
    if (end != text.c_str() + text.size() || v > 0xFFFFFFFFull) return false;
    out = static_cast<std::uint32_t>(v);
    return true;
}

bool ParseFloat(const std::string& text, float& out) {
    if (text.empty()) return false;
    char* end = nullptr;
    out = std::strtof(text.c_str(), &end);
    return end == text.c_str() + text.size() && std::isfinite(out);
}

/// Reads `id,fold` rows; every record id needs exactly one row with fold train, calib or test.
bool ReadSplit(const std::filesystem::path& path, std::size_t recordCount, std::vector<std::string>& folds,
               std::string& err) {
    std::ifstream in(path);
    std::string line;
    if (!in || !std::getline(in, line)) {
        err = "cannot read split " + path.string();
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
        std::uint32_t id = 0;
        if (comma == std::string::npos || !ParseU32(line.substr(0, comma), id) || id >= recordCount) {
            err = "bad split row: " + line;
            return false;
        }
        const std::string fold = line.substr(comma + 1);
        if ((fold != "train" && fold != "calib" && fold != "test") || !folds[id].empty()) {
            err = "bad or repeated split row: " + line;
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

bool EnsureParent(const std::filesystem::path& file, std::string& err) {
    if (!file.has_parent_path()) return true;
    std::error_code ec;
    std::filesystem::create_directories(file.parent_path(), ec);
    if (ec) err = "cannot create " + file.parent_path().string();
    return !ec;
}

int Run(const std::map<std::string, std::string>& flags) {
    const auto startTime = std::chrono::steady_clock::now();
    const auto flag = [&](const char* name, const char* fallback = "") {
        const auto it = flags.find(name);
        return it == flags.end() ? std::string(fallback) : it->second;
    };

    onionkm::ClusterConfig cfg;
    std::uint32_t voteK = 5;
    if (!ParseU32(flag("clusters"), cfg.clusters) || cfg.clusters == 0) return Fail("--clusters must be an integer >= 1");
    if (!ParseU32(flag("k", "5"), voteK) || voteK < 1 || voteK > neural::kKnnGateMaxK) {
        return Fail("--k must be an integer in [1, 8]");
    }
    if (!ParseU32(flag("graph-neighbours", "8"), cfg.graphNeighbours) || cfg.graphNeighbours == 0) {
        return Fail("--graph-neighbours must be an integer >= 1");
    }
    if (!ParseFloat(flag("eps-flat", "0.005"), cfg.epsilonFlat) || cfg.epsilonFlat < 0.0f) {
        return Fail("--eps-flat must be a finite number >= 0");
    }
    if (!ParseFloat(flag("retention", "0.97"), cfg.retention) || !(cfg.retention > 0.0f && cfg.retention <= 1.0f)) {
        return Fail("--retention must be a number in (0, 1]");
    }

    std::string err;
    const std::filesystem::path dataset = flag("dataset");
    DatasetProvenance prov;
    if (!ReadProvenance(ProvenancePathFor(dataset), prov, &err)) return Fail("provenance: " + err);

    const std::string meshPath = flags.count("mesh") ? flag("mesh") : prov.meshPath;
    std::string meshSha;
    if (meshPath.empty() || !ComputeFileSha256Hex(meshPath, meshSha, &err) || meshSha != prov.meshSha256) {
        std::fprintf(stderr, "nosp_onion_kmedoids: mesh '%s' missing or not the collected bytes\n", meshPath.c_str());
        return kExitMesh;
    }
    render::MeshLoadResult mesh = render::LoadObjMesh(meshPath);
    if (!mesh.ok || mesh.mesh.Empty()) {
        std::fprintf(stderr, "nosp_onion_kmedoids: cannot load mesh %s\n", meshPath.c_str());
        return kExitMesh;
    }
    const std::uint64_t meshHash = neural::ComputeMeshHash(mesh.mesh.triangles);

    DatasetHeader header{};
    std::vector<DatasetRecord> records;
    if (!DatasetFile::Read(dataset, header, records, &err)) return Fail("dataset: " + err);
    if (header.candidateCount != neural::kKnnGateCandidates) {
        return Fail("dataset candidateCount is " + std::to_string(header.candidateCount) + ", expected 153");
    }
    const std::filesystem::path splitPath = flag("split");
    std::vector<std::string> folds;
    if (!ReadSplit(splitPath, records.size(), folds, err)) return Fail(err);
    std::ifstream splitBytes(splitPath, std::ios::binary);
    const std::string splitText((std::istreambuf_iterator<char>(splitBytes)), std::istreambuf_iterator<char>());

    // Key frame: centre of the scene bounds and half its diagonal, as in `condense`.
    const BoundingBox& b = prov.sceneBounds;
    const Vector3 center{ 0.5f * (b.min.x + b.max.x), 0.5f * (b.min.y + b.max.y), 0.5f * (b.min.z + b.max.z) };
    const float dx = b.max.x - b.min.x, dy = b.max.y - b.min.y, dz = b.max.z - b.min.z;
    const float radius = 0.5f * std::sqrt(dx * dx + dy * dy + dz * dz);

    std::vector<neural::PoseKey> keys;
    std::vector<onionkm::Costs> costs;
    std::vector<float> sah;
    std::vector<std::uint32_t> recordIds;
    for (std::uint32_t id = 0; id < records.size(); ++id) {
        if (folds[id] != "train") continue;
        const DatasetRecord& rec = records[id];
        keys.push_back(neural::MakePoseKey(Vector3{ rec.pose.posX, rec.pose.posY, rec.pose.posZ }, center, radius));
        onionkm::Costs c{};
        std::memcpy(c.data(), rec.costVector, sizeof(c));
        costs.push_back(c);
        sah.push_back(rec.sahCost);
        recordIds.push_back(id);
    }
    if (keys.empty()) return Fail("split has zero train rows");

    onionkm::ClusterResult result;
    if (!onionkm::ClusterOutcomes(keys, costs, sah, cfg, result, err)) return Fail(err);

    std::vector<neural::KnnPrototype> protos;
    protos.reserve(result.prototypes.size());
    for (const onionkm::PrototypePick& pick : result.prototypes) {
        neural::KnnPrototype p;
        p.key = keys[pick.anchor];
        p.planeBin = neural::CostVectorWinner(costs[pick.anchor]);
        p.sah = sah[pick.anchor];
        p.costs = costs[pick.anchor];
        p.sourceRecordId = recordIds[pick.anchor];
        protos.push_back(p);
    }

    neural::KnnGateThresholds open{};
    open.k = voteK;
    open.epsilonFlat = cfg.epsilonFlat;
    open.retentionThreshold = cfg.retention;
    const std::string provText = "idea36;dataset=" + std::to_string(header.payloadCrc32) +
                                 ";split=" + std::to_string(Fnv1a64(splitText)) + ";clusters=" +
                                 std::to_string(cfg.clusters) + ";graph=" + std::to_string(cfg.graphNeighbours) +
                                 ";k=" + std::to_string(voteK) + ";eps=" + FormatNumber(cfg.epsilonFlat) +
                                 ";ret=" + FormatNumber(cfg.retention);

    const std::filesystem::path outPath = flag("out");
    if (!EnsureParent(outPath, err)) return Fail(err);
    neural::KnnPrototypeSolver solver(std::move(protos), open, meshHash, Fnv1a64(provText));
    solver.Save(outPath);

    // Reported coverage: does the solver's vote keep each train anchor's own retention?
    std::array<neural::KnnHit, neural::kKnnGateMaxK> hits{};
    std::uint64_t served = 0;
    for (std::size_t a = 0; a < keys.size(); ++a) {
        neural::KnnGateDecision decision{};
        const neural::KnnLookup lookup = solver.LookupWithSignals(keys[a], hits, decision);
        if (neural::EffectiveRetention(costs[a], sah[a], lookup.planeBin, cfg.epsilonFlat, cfg.retention) >= cfg.retention) {
            ++served;
        }
    }

    std::array<bool, neural::kKnnGateCandidates> seenTrain{};
    std::array<bool, neural::kKnnGateCandidates> seenKept{};
    std::uint64_t distinctTrain = 0, distinctKept = 0;
    for (const onionkm::Costs& c : costs) {
        const std::uint16_t w = neural::CostVectorWinner(c);
        if (w < seenTrain.size() && !seenTrain[w]) {
            seenTrain[w] = true;
            ++distinctTrain;
        }
    }
    for (const onionkm::PrototypePick& pick : result.prototypes) {
        const std::uint16_t w = neural::CostVectorWinner(costs[pick.anchor]);
        if (w < seenKept.size() && !seenKept[w]) {
            seenKept[w] = true;
            ++distinctKept;
        }
    }

    if (flags.count("prototypes-csv")) {
        const std::filesystem::path csvPath = flag("prototypes-csv");
        if (!EnsureParent(csvPath, err)) return Fail(err);
        std::ofstream csv(csvPath);
        csv << "proto,record_id,bin,axis,offset_index,ux,uy,uz,log_r,cluster,component_size\n";
        for (std::size_t p = 0; p < result.prototypes.size(); ++p) {
            const onionkm::PrototypePick& pick = result.prototypes[p];
            const neural::PoseKey& key = keys[pick.anchor];
            const PlaneBin bin{ neural::CostVectorWinner(costs[pick.anchor]) };
            csv << p << ',' << recordIds[pick.anchor] << ',' << bin.id << ',' << unsigned{ PlaneBinAxis(bin) } << ','
                << unsigned{ PlaneBinOffsetIndex(bin) } << ',' << FormatNumber(key.x[0]) << ',' << FormatNumber(key.x[1])
                << ',' << FormatNumber(key.x[2]) << ',' << FormatNumber(key.x[3]) << ',' << pick.cluster << ','
                << pick.componentSize << '\n';
        }
        csv.flush();
        if (!csv) return Fail("cannot write " + csvPath.string());
    }

    const std::size_t nTrain = keys.size();
    const std::size_t nProtos = result.prototypes.size();
    if (flags.count("report")) {
        nlohmann::json j;
        j["n_train"] = nTrain;
        j["n_excluded_no_plane"] = result.excludedNoPlane;
        j["clusters"] = cfg.clusters;
        j["clusters_used"] = result.clustersUsed;
        j["graph_neighbours"] = cfg.graphNeighbours;
        j["k"] = voteK;
        j["n_prototypes"] = nProtos;
        j["reduction_ratio"] = static_cast<double>(nProtos) / static_cast<double>(nTrain);
        j["pam_cost"] = result.pamCost;
        j["train_served"] = served;
        j["train_served_fraction"] = static_cast<double>(served) / static_cast<double>(nTrain);
        j["distinct_winners_train"] = distinctTrain;
        j["distinct_bins_kept"] = distinctKept;
        j["epsilon_flat"] = cfg.epsilonFlat;
        j["retention"] = cfg.retention;
        j["seconds"] = std::chrono::duration<double>(std::chrono::steady_clock::now() - startTime).count();
        const std::filesystem::path reportPath = flag("report");
        if (!EnsureParent(reportPath, err)) return Fail(err);
        std::ofstream report(reportPath);
        report << j.dump(2) << '\n';
        report.flush();
        if (!report) return Fail("cannot write " + reportPath.string());
    }

    std::printf("nosp_onion_kmedoids: %zu train anchors, K=%u (%u used), %zu prototypes (%.4f), %llu served -> %s\n",
                nTrain, cfg.clusters, result.clustersUsed, nProtos,
                static_cast<double>(nProtos) / static_cast<double>(nTrain), static_cast<unsigned long long>(served),
                outPath.string().c_str());
    return kExitOk;
}

} // namespace

int main(int argc, char** argv) {
    static const char* const kAllowed[] = { "dataset", "split", "clusters", "out", "k", "graph-neighbours",
                                            "eps-flat", "retention", "mesh", "report", "prototypes-csv" };
    std::map<std::string, std::string> flags;
    for (int i = 1; i < argc; i += 2) {
        const std::string name = argv[i];
        bool known = false;
        for (const char* allowed : kAllowed) known = known || name == std::string("--") + allowed;
        if (!known) return Fail("unknown flag " + name);
        if (i + 1 >= argc) return Fail("missing value for " + name);
        flags[name.substr(2)] = argv[i + 1];
    }
    for (const char* required : { "dataset", "split", "clusters", "out" }) {
        if (!flags.count(required)) return Fail(std::string("missing --") + required);
    }
    try {
        return Run(flags);
    } catch (const std::exception& e) {
        return Fail(e.what());
    }
}
