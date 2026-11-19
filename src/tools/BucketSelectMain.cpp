// nosp_bucket_select: suggest the number n of cached split planes whose buckets
// keep >= retention of the gain over SAH on as many poses as possible
// (backlog `cached-partition-buckets`; plan section 4 Stage 1 Item 1-2, Stage 2 Items 1-3, 6).
//
//   nosp_bucket_select --dataset X.nospds --out DIR [--retention 0.9]
//                      [--heldout-every 5] [--buckets n] [--max-buckets 32]
//                      [--write-buckets PATH.nospbkt [--mesh OBJ]]
//
// --write-buckets also writes the chosen buckets as a runtime `.nospbkt`
// (BucketPartitionCache::Save: bucket planes + the 6x64x64 cube map, CRC-32). The planes are
// built on the bounds of --mesh (default: the bunny), which must be the mesh the dataset was
// labelled on; the cube map is labelled from the SELECTION poses only (held-out poses are
// left out so `nosp_runtime_replay --predictor buckets` can be judged on them), each pose
// carrying its assigned slot; poses with no slot are skipped. The look centre is the mesh
// bounds centre. `nosp_runtime_replay --predictor buckets --buckets PATH.nospbkt` replays it.
//
// Reads a collected .nospds (DatasetFile), builds the pose x axis-candidate
// retention matrix (no ray is traced), and writes into DIR:
//   matrix.nosprm      retention matrix (CRC32-protected, RetentionMatrix::Save)
//   curve.csv          greedy coverage curve n = 1..nMax, selection and held-out figures
//   assignment.csv     one row per pose: held-out flag, flat flag, covered flag, bucket slot, L(p)
//   buckets.csv        one row per chosen bucket: candidate, axis, offset, region share
//   suggestion.json    knee, smallest full-coverage n, chosen n, flat shares, bound
//
// Held-out split: pose p is held out when p % heldout-every == 0 (0 disables it).
// Selection never sees held-out poses; their coverage and retention are reported
// on their own. There is no gate: the numbers are printed, not judged.
//
// Exit codes: 0 ok, 1 usage, 2 input/output failure.

#include "nosp/neural/ValidityRadiusMap.hpp" // ComputeMeshHash
#include "nosp/render/MeshAsset.hpp"
#include "nosp/spatial/BucketPartitionCache.hpp"
#include "nosp/spatial/DatasetSchema.hpp"
#include "nosp/spatial/OptimalSliceEvaluator.hpp"
#include "nosp/spatial/RetentionMatrix.hpp"

#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <exception>
#include <filesystem>
#include <fstream>
#include <limits>
#include <span>
#include <string>
#include <vector>

namespace fs = std::filesystem;
using namespace nosp::spatial;

namespace {

struct Args {
    std::string datasetPath;
    std::string outDir;
    std::string writeBuckets;       ///< --write-buckets PATH.nospbkt ("" = none)
    std::string meshPath;           ///< --mesh OBJ for --write-buckets ("" = bunny)
    float retention = 0.90f;
    std::uint32_t heldoutEvery = 5;
    std::uint32_t buckets = 0;      ///< 0 = use the knee
    std::uint32_t maxBuckets = kRetentionMaxBucketsDefault;
};

void Usage() {
    std::fprintf(stderr,
                 "usage: nosp_bucket_select --dataset X.nospds --out DIR [--retention 0.9]\n"
                 "                          [--heldout-every 5] [--buckets n] [--max-buckets 32]\n"
                 "                          [--write-buckets PATH.nospbkt [--mesh OBJ]]\n"
                 "  --dataset X.nospds   collected dataset (required)\n"
                 "  --out DIR            output directory (required)\n"
                 "  --retention R        gain-retention threshold in (0, 1] (default 0.9)\n"
                 "  --heldout-every K    hold out poses with index %% K == 0; 0 disables; K >= 2 (default 5)\n"
                 "  --buckets n          override the suggested n (1..max-buckets)\n"
                 "  --max-buckets N      largest n in the coverage curve (default 32, <= 255)\n"
                 "  --write-buckets P    also write the chosen buckets as a runtime .nospbkt\n"
                 "  --mesh OBJ           mesh the dataset was labelled on, for --write-buckets (default: bunny)\n");
}

bool ParseArgs(int argc, char** argv, Args& out) {
    for (int i = 1; i < argc; ++i) {
        const std::string flag = argv[i];
        auto next = [&](const char* name) -> const char* {
            if (i + 1 >= argc) {
                std::fprintf(stderr, "missing value for %s\n", name);
                return nullptr;
            }
            return argv[++i];
        };
        if (flag == "--dataset") {
            const char* v = next("--dataset");
            if (!v) return false;
            out.datasetPath = v;
        } else if (flag == "--out") {
            const char* v = next("--out");
            if (!v) return false;
            out.outDir = v;
        } else if (flag == "--retention") {
            const char* v = next("--retention");
            if (!v) return false;
            out.retention = static_cast<float>(std::atof(v));
        } else if (flag == "--heldout-every") {
            const char* v = next("--heldout-every");
            if (!v) return false;
            out.heldoutEvery = static_cast<std::uint32_t>(std::strtoul(v, nullptr, 10));
        } else if (flag == "--buckets") {
            const char* v = next("--buckets");
            if (!v) return false;
            out.buckets = static_cast<std::uint32_t>(std::strtoul(v, nullptr, 10));
        } else if (flag == "--write-buckets") {
            const char* v = next("--write-buckets");
            if (!v) return false;
            out.writeBuckets = v;
        } else if (flag == "--mesh") {
            const char* v = next("--mesh");
            if (!v) return false;
            out.meshPath = v;
        } else if (flag == "--max-buckets") {
            const char* v = next("--max-buckets");
            if (!v) return false;
            out.maxBuckets = static_cast<std::uint32_t>(std::strtoul(v, nullptr, 10));
        } else {
            std::fprintf(stderr, "unknown argument: %s\n", flag.c_str());
            return false;
        }
    }
    if (out.datasetPath.empty() || out.outDir.empty()) return false;
    if (!out.meshPath.empty() && out.writeBuckets.empty()) {
        std::fprintf(stderr, "--mesh only applies with --write-buckets\n");
        return false;
    }
    if (!(out.retention > 0.0f && out.retention <= 1.0f)) {
        std::fprintf(stderr, "--retention must be in (0, 1]\n");
        return false;
    }
    if (out.heldoutEvery == 1u) {
        std::fprintf(stderr, "--heldout-every 1 would hold out every pose; use 0 or >= 2\n");
        return false;
    }
    if (out.maxBuckets == 0 || out.maxBuckets > 255) {
        std::fprintf(stderr, "--max-buckets must be in [1, 255]\n");
        return false;
    }
    return true;
}

/// Number for CSV: %.9g, with nan / inf spelled the way Python's float() reads them.
std::string Num(double v) {
    if (std::isnan(v)) return "nan";
    if (std::isinf(v)) return v > 0 ? "inf" : "-inf";
    char buf[48];
    std::snprintf(buf, sizeof buf, "%.9g", v);
    return buf;
}

/// Number for JSON: null for non-finite values.
std::string Json(double v) {
    if (!std::isfinite(v)) return "null";
    return Num(v);
}

std::string CoverageJson(const CoveragePoint& p) {
    std::string s = "{";
    s += "\"n\": " + std::to_string(p.n);
    s += ", \"poses\": " + std::to_string(p.poses);
    s += ", \"covered\": " + std::to_string(p.covered);
    s += ", \"uncovered\": " + std::to_string(p.uncovered);
    s += ", \"coverage\": " + Json(p.coverage);
    s += ", \"nonflat_poses\": " + std::to_string(p.nonFlatPoses);
    s += ", \"nonflat_coverage\": " + Json(p.nonFlatCoverage);
    s += ", \"flat_share\": " + Json(p.flatShare);
    s += ", \"mean_best_rho\": " + Json(p.meanBestRho);
    s += ", \"p10_best_rho\": " + Json(p.p10BestRho);
    s += ", \"optimum_upper_bound\": " + Json(p.optimumUpperBound);
    s += "}";
    return s;
}

/// JSON string body: backslashes and quotes escaped (Windows paths).
std::string JsonEscape(const std::string& s) {
    std::string out;
    out.reserve(s.size());
    for (const char c : s) {
        if (c == '\\' || c == '"') out.push_back('\\');
        out.push_back(c);
    }
    return out;
}

bool WriteText(const fs::path& path, const std::string& text) {
    std::ofstream out(path, std::ios::binary | std::ios::trunc);
    if (!out.is_open()) return false;
    out << text;
    return out.good();
}

int Run(const Args& args) {
    DatasetHeader header{};
    std::vector<DatasetRecord> records;
    std::string err;
    if (!DatasetFile::Read(args.datasetPath, header, records, &err)) {
        std::fprintf(stderr, "nosp_bucket_select: cannot read dataset: %s\n", err.c_str());
        return 2;
    }
    if (records.empty()) {
        std::fprintf(stderr, "nosp_bucket_select: dataset has no records\n");
        return 2;
    }

    RetentionConfig config{};
    config.threshold = args.retention;
    const RetentionMatrix matrix = RetentionMatrix::FromDataset(records, config, header.payloadCrc32);
    const std::uint32_t pCount = matrix.PoseCount();

    // Held-out split (deterministic, by record index).
    std::vector<std::uint8_t> heldMask(pCount, 0u);
    std::vector<std::uint8_t> selectMask(pCount, 1u);
    if (args.heldoutEvery >= 2u) {
        for (std::uint32_t p = 0; p < pCount; ++p) {
            if (p % args.heldoutEvery == 0u) {
                heldMask[p] = 1u;
                selectMask[p] = 0u;
            }
        }
    }
    const bool hasHeldOut = args.heldoutEvery >= 2u;
    std::uint32_t heldCount = 0;
    for (const std::uint8_t h : heldMask) heldCount += h;
    if (hasHeldOut && heldCount == pCount) {
        std::fprintf(stderr, "nosp_bucket_select: held-out split leaves no selection pose\n");
        return 2;
    }
    const std::span<const std::uint8_t> selectSpan = hasHeldOut ? std::span<const std::uint8_t>(selectMask)
                                                                : std::span<const std::uint8_t>();
    const std::span<const std::uint8_t> heldSpan = std::span<const std::uint8_t>(heldMask);

    const BucketSuggestion suggestion = SuggestBucketCount(matrix, args.maxBuckets, selectSpan);
    const std::uint32_t chosenN = args.buckets > 0 ? args.buckets : suggestion.kneeN;
    const BucketSelection selection = SelectBuckets(matrix, chosenN, selectSpan);
    const std::uint32_t n = selection.n;

    CoveragePoint heldPoint{};
    if (hasHeldOut) heldPoint = EvaluateBuckets(matrix, selection.buckets, heldSpan);

    fs::create_directories(args.outDir);
    const fs::path dir(args.outDir);
    try {
        matrix.Save(dir / "matrix.nosprm");
    } catch (const std::exception& e) {
        std::fprintf(stderr, "nosp_bucket_select: %s\n", e.what());
        return 2;
    }

    // curve.csv: greedy prefixes; held-out figures for the same prefixes.
    {
        std::string csv = "n,poses,covered,coverage,nonflat_coverage,flat_share,mean_best_rho,p10_best_rho,"
                          "optimum_upper_bound,heldout_poses,heldout_coverage,heldout_nonflat_coverage,"
                          "heldout_flat_share,heldout_mean_best_rho,heldout_p10_best_rho\n";
        for (std::size_t k = 0; k < suggestion.curve.size(); ++k) {
            const CoveragePoint& pt = suggestion.curve[k];
            csv += std::to_string(pt.n) + "," + std::to_string(pt.poses) + "," + std::to_string(pt.covered) + "," +
                   Num(pt.coverage) + "," + Num(pt.nonFlatCoverage) + "," + Num(pt.flatShare) + "," +
                   Num(pt.meanBestRho) + "," + Num(pt.p10BestRho) + "," + Num(pt.optimumUpperBound) + ",";
            if (hasHeldOut) {
                const std::span<const std::uint32_t> prefix(suggestion.greedyOrder.data(), k + 1);
                const CoveragePoint h = EvaluateBuckets(matrix, prefix, heldSpan);
                csv += std::to_string(h.poses) + "," + Num(h.coverage) + "," + Num(h.nonFlatCoverage) + "," +
                       Num(h.flatShare) + "," + Num(h.meanBestRho) + "," + Num(h.p10BestRho);
            } else {
                csv += ",,,,,";
            }
            csv += "\n";
        }
        if (!WriteText(dir / "curve.csv", csv)) {
            std::fprintf(stderr, "nosp_bucket_select: cannot write curve.csv\n");
            return 2;
        }
    }

    // assignment.csv: one row per pose (valleys are the rows with covered = 0).
    {
        std::vector<std::uint8_t> covered(pCount, 0u);
        for (std::uint32_t p = 0; p < pCount; ++p) {
            for (const std::uint32_t b : selection.buckets) {
                if (matrix.Covers(p, b)) {
                    covered[p] = 1u;
                    break;
                }
            }
        }
        std::string csv = "pose_index,viewpoint_id,pos_x,pos_y,pos_z,heldout,flat,covered,bucket_slot,bucket_candidate,rho_best\n";
        for (std::uint32_t p = 0; p < pCount; ++p) {
            const DatasetRecord& r = records[p];
            const std::uint16_t slot = selection.assignment[p];
            const bool hasSlot = slot != kNoBucket;
            csv += std::to_string(p) + "," + std::to_string(matrix.PoseId(p)) + "," + Num(r.pose.posX) + "," +
                   Num(r.pose.posY) + "," + Num(r.pose.posZ) + "," + std::to_string(heldMask[p]) + "," +
                   std::to_string(matrix.IsFlat(p) ? 1 : 0) + "," + std::to_string(covered[p]) + "," +
                   (hasSlot ? std::to_string(slot) : std::string("-1")) + "," +
                   (hasSlot ? std::to_string(selection.buckets[slot]) : std::string("-1")) + "," +
                   Num(selection.bestRho[p]) + "\n";
        }
        if (!WriteText(dir / "assignment.csv", csv)) {
            std::fprintf(stderr, "nosp_bucket_select: cannot write assignment.csv\n");
            return 2;
        }
    }

    // buckets.csv: candidate geometry and region share per chosen bucket.
    {
        std::vector<std::uint32_t> regionPoses(n, 0u);
        std::vector<double> rhoSum(n, 0.0);
        std::vector<std::uint32_t> rhoCount(n, 0u);
        for (std::uint32_t p = 0; p < pCount; ++p) {
            const std::uint16_t slot = selection.assignment[p];
            if (slot == kNoBucket) continue;
            ++regionPoses[slot];
            const float r = selection.bestRho[p];
            if (!matrix.IsFlat(p) && std::isfinite(r)) {
                rhoSum[slot] += r;
                ++rhoCount[slot];
            }
        }
        std::string csv = "slot,candidate,axis,step,offset,region_poses,region_share,mean_rho_inside\n";
        for (std::uint32_t k = 0; k < n; ++k) {
            const AxisCandidate a = AxisCandidateOf(selection.buckets[k]);
            const double share = static_cast<double>(regionPoses[k]) / static_cast<double>(pCount);
            const double meanRho = rhoCount[k] > 0 ? rhoSum[k] / rhoCount[k] : std::numeric_limits<double>::quiet_NaN();
            csv += std::to_string(k) + "," + std::to_string(selection.buckets[k]) + "," + std::to_string(a.axis) + "," +
                   std::to_string(a.step) + "," + Num(a.offset) + "," + std::to_string(regionPoses[k]) + "," +
                   Num(share) + "," + Num(meanRho) + "\n";
        }
        if (!WriteText(dir / "buckets.csv", csv)) {
            std::fprintf(stderr, "nosp_bucket_select: cannot write buckets.csv\n");
            return 2;
        }
    }

    // suggestion.json
    {
        std::string json = "{\n";
        json += "  \"dataset\": \"" + JsonEscape(args.datasetPath) + "\",\n";
        json += "  \"dataset_payload_crc32\": " + std::to_string(header.payloadCrc32) + ",\n";
        json += "  \"records\": " + std::to_string(pCount) + ",\n";
        json += "  \"candidates\": " + std::to_string(matrix.CandidateCount()) + ",\n";
        json += "  \"retention_threshold\": " + Num(config.threshold) + ",\n";
        json += "  \"epsilon_flat\": " + Num(config.epsilonFlat) + ",\n";
        json += "  \"flat_share_all\": " + Num(static_cast<double>(matrix.FlatCount()) / static_cast<double>(pCount)) + ",\n";
        json += "  \"heldout_every\": " + std::to_string(hasHeldOut ? args.heldoutEvery : 0u) + ",\n";
        json += "  \"heldout_poses\": " + std::to_string(hasHeldOut ? heldCount : 0u) + ",\n";
        json += "  \"max_buckets\": " + std::to_string(args.maxBuckets) + ",\n";
        json += "  \"knee_n\": " + std::to_string(suggestion.kneeN) + ",\n";
        json += "  \"full_coverage_n\": " +
                (suggestion.fullCoverageN ? std::to_string(*suggestion.fullCoverageN) : std::string("null")) + ",\n";
        json += "  \"chosen_n\": " + std::to_string(n) + ",\n";
        json += "  \"chosen_source\": \"" + std::string(args.buckets > 0 ? "override" : "knee") + "\",\n";
        json += "  \"buckets\": [";
        for (std::uint32_t k = 0; k < n; ++k) {
            json += (k ? ", " : "") + std::to_string(selection.buckets[k]);
        }
        json += "],\n";
        json += "  \"swaps_applied\": " + std::to_string(selection.swapsApplied) + ",\n";
        json += "  \"greedy_order\": [";
        for (std::size_t k = 0; k < suggestion.greedyOrder.size(); ++k) {
            json += (k ? ", " : "") + std::to_string(suggestion.greedyOrder[k]);
        }
        json += "],\n";
        json += "  \"selection\": " + CoverageJson(selection.point) + ",\n";
        json += "  \"heldout\": " + (hasHeldOut ? CoverageJson(heldPoint) : std::string("null")) + ",\n";
        json += "  \"bound_note\": \"greedy coverage >= (1 - 1/e) * optimum for the same n; optimum_upper_bound = covered / (1 - 1/e)\"\n";
        json += "}\n";
        if (!WriteText(dir / "suggestion.json", json)) {
            std::fprintf(stderr, "nosp_bucket_select: cannot write suggestion.json\n");
            return 2;
        }
    }

    // --write-buckets: the chosen planes + a cube map labelled from the selection poses.
    if (!args.writeBuckets.empty()) {
        const nosp::render::MeshLoadResult mesh =
            args.meshPath.empty() ? nosp::render::LoadBunnyMesh() : nosp::render::LoadObjMesh(args.meshPath);
        if (!mesh.ok) {
            std::fprintf(stderr, "nosp_bucket_select: --write-buckets cannot load the mesh\n");
            return 2;
        }
        const std::span<const Triangle> tris(mesh.mesh.triangles);
        const BoundingBox bounds = OptimalSliceEvaluator::ComputeSceneBounds(tris);
        std::vector<SplitPlane> planes;
        planes.reserve(n);
        for (std::uint32_t k = 0; k < n; ++k) planes.push_back(AxisCandidatePlane(selection.buckets[k], bounds));
        std::vector<Vector3> labelPos;
        std::vector<std::uint8_t> labelBucket;
        for (std::uint32_t p = 0; p < pCount; ++p) {
            if (heldMask[p] != 0u || selection.assignment[p] == kNoBucket) continue;
            labelPos.push_back(Vector3{ records[p].pose.posX, records[p].pose.posY, records[p].pose.posZ });
            labelBucket.push_back(static_cast<std::uint8_t>(selection.assignment[p]));
        }
        if (labelPos.empty()) {
            std::fprintf(stderr, "nosp_bucket_select: --write-buckets: no selection pose has a bucket\n");
            return 2;
        }
        const Vector3 center{ (bounds.min.x + bounds.max.x) * 0.5f, (bounds.min.y + bounds.max.y) * 0.5f,
                              (bounds.min.z + bounds.max.z) * 0.5f };
        try {
            const BucketPartitionCache cache = BucketPartitionCache::Build(tris, planes, labelPos, labelBucket, center);
            const fs::path target(args.writeBuckets);
            if (target.has_parent_path()) fs::create_directories(target.parent_path());
            cache.Save(target, nosp::neural::ComputeMeshHash(tris), header.payloadCrc32);
        } catch (const std::exception& e) {
            std::fprintf(stderr, "nosp_bucket_select: --write-buckets: %s\n", e.what());
            return 2;
        }
        std::printf("  wrote %s (%u buckets, %zu cube-map labels)\n", args.writeBuckets.c_str(), n, labelPos.size());
    }

    std::printf("nosp_bucket_select: %u poses (%u held out), %u axis candidates\n", pCount, heldCount,
                matrix.CandidateCount());
    std::printf("  knee n = %u, full-coverage n = %s, chosen n = %u (%s)\n", suggestion.kneeN,
                suggestion.fullCoverageN ? std::to_string(*suggestion.fullCoverageN).c_str() : "none (valleys remain)",
                n, args.buckets > 0 ? "override" : "knee");
    std::printf("  selection coverage %.4f (non-flat %.4f, flat share %.4f)\n", selection.point.coverage,
                selection.point.nonFlatCoverage, selection.point.flatShare);
    if (hasHeldOut) {
        std::printf("  held-out coverage %.4f (non-flat %.4f, flat share %.4f)\n", heldPoint.coverage,
                    heldPoint.nonFlatCoverage, heldPoint.flatShare);
    }
    std::printf("  output: %s\n", args.outDir.c_str());
    return 0;
}

} // namespace

int main(int argc, char** argv) {
    Args args;
    if (!ParseArgs(argc, argv, args)) {
        Usage();
        return 1;
    }
    try {
        return Run(args);
    } catch (const std::exception& e) {
        std::fprintf(stderr, "nosp_bucket_select: %s\n", e.what());
        return 2;
    }
}
