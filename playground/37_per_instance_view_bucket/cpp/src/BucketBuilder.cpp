// Per-Instance View Bucket (idea 37), Stage 2 Items 1 and 4: the per-mesh bucket.
// For each normal: a view workload, idea 34's search with ScoreFace, the winner's tree. Then the 12 x directions table.
// Every cost comes from the counted kernels on the given triangles; a refused candidate never wins (SearchFace).
#include "nosp/pivb/SharedBucket.hpp"

#include "nosp/dsb/DirectionalTreeBuilder.hpp"
#include "nosp/dsb/DsbScorer.hpp"
#include "nosp/pivb/ViewWorkload.hpp"
#include "nosp/spatial/SpatialIndex.hpp"
#include "nosp/spatial/SplitConstrainedBuilder.hpp"
#include "nosp/spatial/StructureExporters.hpp"

#include <nlohmann/json.hpp>

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <limits>
#include <sstream>

namespace nosp::pivb {

namespace {

using spatial::FlatBVH;

constexpr const char* kBucketSchema = "pivb-bucket-v1";
constexpr double kNormalMatch = 1.0 - 1e-6;   // a table direction this close to a normal would not be "distinct"

BoundingBox UnionOf(std::span<const BoundingBox> boxes) noexcept {
    constexpr float inf = std::numeric_limits<float>::infinity();
    BoundingBox b{{inf, inf, inf}, {-inf, -inf, -inf}};
    for (const BoundingBox& t : boxes) {
        b.min = {std::min(b.min.x, t.min.x), std::min(b.min.y, t.min.y), std::min(b.min.z, t.min.z)};
        b.max = {std::max(b.max.x, t.max.x), std::max(b.max.y, t.max.y), std::max(b.max.z, t.max.z)};
    }
    return b;
}

/// The shared local data every variant indexes.
bool InitBucket(std::span<const spatial::Triangle> tris, SharedBucket& out, std::string& err) {
    if (tris.empty()) {
        err = "bucket: empty triangle set";
        return false;
    }
    out = SharedBucket{};
    out.localTris.assign(tris.begin(), tris.end());
    spatial::ComputeTriangleBounds(tris, out.localTriBoxes);
    out.localBounds = UnionOf(out.localTriBoxes);
    out.localCentre = BoxCentre(out.localBounds);
    out.axes = MakeDodecahedronAxes();
    return true;
}

bool BuildStaticTree(SharedBucket& out, spatial::BuildArena& arena, FlatBVH& flat, std::string& err) {
    spatial::SplitConstrainedBuilder::BuildDefaultSAH(out.localTris, spatial::BuildConfig{}, arena, flat);
    const spatial::ExportResult r = spatial::ExportFlatBvh(flat, out.staticTree);
    if (!r.ok()) {
        err = "static tree export: " + r.reason;
        return false;
    }
    return true;
}

} // namespace

std::size_t TreeBytes(const spatial::CountedTree& tree) noexcept {
    return tree.nodes.size() * sizeof(spatial::CountedNode) + tree.primIndices.size() * sizeof(std::uint32_t);
}

std::size_t SharedBucket::PartitionBytes() const noexcept {
    std::size_t total = 0;
    for (const spatial::CountedTree& t : variants) total += TreeBytes(t);
    return total;
}

dsb::SearchSpace QuickSearchSpace() {
    dsb::SearchSpace s;
    s.alphaIdx = {0, 2, 4};
    s.leafIdx = {1};
    s.tSteps = {3, 9, 15};
    return s;
}

bool BuildBucket(std::span<const spatial::Triangle> tris, const BucketBuildConfig& cfg, SharedBucket& out,
                 BucketBuildReport& report, std::string& err) {
    report = BucketBuildReport{};
    if (!InitBucket(tris, out, err)) return false;

    spatial::BuildArena arena;
    const spatial::BuildConfig base{};
    FlatBVH flatStatic;
    if (!BuildStaticTree(out, arena, flatStatic, err)) return false;

    dsb::DsbScratch scratch;
    FlatBVH candidate;
    std::array<FlatBVH, kVariantCount> flat;

    // ---- one search per normal ----
    for (std::uint32_t k = 0; k < kVariantCount; ++k) {
        dsb::FaceWorkload w;
        if (!BuildViewWorkload(out.localBounds, out.axes.normals[k], cfg.gridM, cfg.radiusScale, w, err)) return false;
        const dsb::CandidateEval eval = [&](std::uint32_t id) {
            dsb::DsbCandidateCost c;
            c.candidateId = id;
            dsb::DirectionalBuildStats stats;
            std::string berr;
            const bool ok = dsb::DirectionalTreeBuilder::Build(tris, w.rays, dsb::FromCandidateIndex(id), base, arena,
                                                               candidate, berr, &stats);
            if (!ok || stats.forcedRootRefused) {
                c.refused = 1;
                return c;
            }
            const dsb::FaceScore s = dsb::ScoreFace(candidate, tris, w, scratch);
            c.rayComposite = s.rayComposite;
            c.cullTests = s.cullTests;
            return c;
        };
        dsb::FaceSearchResult res;
        if (!dsb::SearchFace(cfg.search, eval, res, err)) {
            err = "variant " + std::to_string(k) + ": " + err;
            return false;
        }
        BucketVariantRecord& row = report.rows[k];
        row.candidateId = res.winner;
        row.ties = std::move(res.ties);
        row.searched = std::move(res.searched);
        for (const dsb::DsbCandidateCost& c : row.searched) {
            if (c.refused) ++report.refusedCandidates;
            if (c.candidateId == res.winner) {
                row.rayComposite = c.rayComposite;
                row.cullTests = c.cullTests;
            }
        }
        out.params[k] = dsb::FromCandidateIndex(res.winner);
        if (!dsb::DirectionalTreeBuilder::Build(tris, w.rays, out.params[k], base, arena, flat[k], err)) {
            err = "variant " + std::to_string(k) + " winner rebuild: " + err;
            return false;
        }
        const spatial::ExportResult exported = spatial::ExportFlatBvh(flat[k], out.variants[k]);
        if (!exported.ok()) {
            err = "variant " + std::to_string(k) + " export: " + exported.reason;
            return false;
        }
        const dsb::FaceScore st = dsb::ScoreFace(flatStatic, tris, w, scratch);
        if (!st.ok) {
            err = "static tree refused by the scorer";
            return false;
        }
        row.staticRay = st.rayComposite;
        row.staticCull = st.cullTests;
    }

    // ---- the view table: every variant on every mesh-only direction ----
    std::vector<Vector3> dirs;
    if (!MakeOrbitDirections(out.localBounds, cfg.viewDirections, cfg.relaxSteps, cfg.seed, dirs, err)) return false;
    report.table.Resize(dirs.size());
    report.table.directions = dirs;
    dsb::FaceWorkload w;
    for (std::size_t d = 0; d < dirs.size(); ++d) {
        for (const Vector3& n : out.axes.normals) {
            if (Vector3DotProduct(n, dirs[d]) > kNormalMatch) {
                err = "view table direction " + std::to_string(d) + " coincides with a normal";
                return false;
            }
        }
        if (!BuildViewWorkload(out.localBounds, dirs[d], cfg.gridM, cfg.radiusScale, w, err)) return false;
        for (std::uint32_t k = 0; k < kVariantCount; ++k) {
            const dsb::FaceScore s = dsb::ScoreFace(flat[k], tris, w, scratch);
            if (!s.ok) {
                err = "view table: variant refused by the scorer";
                return false;
            }
            report.table.Ray(k, d) = s.rayComposite;
            report.table.Cull(k, d) = s.cullTests;
        }
        const dsb::FaceScore st = dsb::ScoreFace(flatStatic, tris, w, scratch);
        if (!st.ok) {
            err = "view table: static tree refused by the scorer";
            return false;
        }
        report.table.staticRay[d] = st.rayComposite;
        report.table.staticCull[d] = st.cullTests;
    }
    if (!AnalyzeViewTable(out.axes, report.table, report.analysis, err)) return false;
    out.cosKeep = report.analysis.cosKeep;
    out.bestSingleVariant = report.analysis.bestSingleVariant;

    // ---- gain at the normal vs at the cell vertices (measured, reported only) ----
    double gainNormal = 0.0;
    for (std::uint32_t k = 0; k < kVariantCount; ++k) {
        gainNormal += 1.0 - report.rows[k].rayComposite / report.rows[k].staticRay;
    }
    report.meanGainAtNormal = gainNormal / double(kVariantCount);
    double gainEdge = 0.0;
    std::uint32_t edgeSamples = 0;
    for (const CellVertex& v : MakeCellVertices(out.axes)) {
        if (!BuildViewWorkload(out.localBounds, v.direction, cfg.gridM, cfg.radiusScale, w, err)) return false;
        const dsb::FaceScore st = dsb::ScoreFace(flatStatic, tris, w, scratch);
        for (const std::uint8_t k : v.normals) {
            const dsb::FaceScore s = dsb::ScoreFace(flat[k], tris, w, scratch);
            if (!st.ok || !s.ok) {
                err = "cell vertex: a tree was refused by the scorer";
                return false;
            }
            gainEdge += 1.0 - s.rayComposite / st.rayComposite;
            ++edgeSamples;
        }
    }
    report.meanGainAtCellEdge = edgeSamples ? gainEdge / double(edgeSamples) : 0.0;

    return CheckBucketParity(out, cfg.gridM, cfg.radiusScale, cfg.parityRayStride, report.parity, err);
}

bool RebuildBucketFromParams(std::span<const spatial::Triangle> tris, const BucketParamsFile& file, SharedBucket& out,
                             std::string& err) {
    if (file.triangles != tris.size()) {
        err = "bucket.json has " + std::to_string(file.triangles) + " triangles, the mesh has " +
              std::to_string(tris.size());
        return false;
    }
    if (!InitBucket(tris, out, err)) return false;
    spatial::BuildArena arena;
    const spatial::BuildConfig base{};
    FlatBVH flat;
    if (!BuildStaticTree(out, arena, flat, err)) return false;
    dsb::DsbScratch scratch;
    dsb::FaceWorkload w;
    for (std::uint32_t k = 0; k < kVariantCount; ++k) {
        if (!BuildViewWorkload(out.localBounds, out.axes.normals[k], file.gridM, file.radiusScale, w, err)) return false;
        out.params[k] = dsb::FromCandidateIndex(file.candidateId[k]);
        if (!dsb::DirectionalTreeBuilder::Build(tris, w.rays, out.params[k], base, arena, flat, err)) {
            err = "variant " + std::to_string(k) + " rebuild: " + err;
            return false;
        }
        const dsb::FaceScore s = dsb::ScoreFace(flat, tris, w, scratch);
        if (!s.ok || s.rayComposite != file.rayComposite[k] || s.cullTests != file.cullTests[k]) {
            err = "variant " + std::to_string(k) + ": rebuilt score differs from bucket.json";
            return false;
        }
        const spatial::ExportResult exported = spatial::ExportFlatBvh(flat, out.variants[k]);
        if (!exported.ok()) {
            err = "variant " + std::to_string(k) + " export: " + exported.reason;
            return false;
        }
    }
    out.cosKeep = file.cosKeep;
    out.bestSingleVariant = file.bestSingleVariant;
    return true;
}

bool CheckBucketParity(const SharedBucket& bucket, std::uint32_t gridM, const std::array<float, 3>& radiusScale,
                       std::uint32_t rayStride, BucketParity& parity, std::string& err) {
    parity = BucketParity{};
    if (rayStride == 0) {
        err = "parity: ray stride must be >= 1";
        return false;
    }
    spatial::BruteForceIndex oracle;
    oracle.Build(bucket.localTriBoxes);
    std::vector<std::size_t> expected;

    std::size_t largest = 0;
    const spatial::CountedTree* biggest = &bucket.staticTree;
    for (const spatial::CountedTree& t : bucket.variants) {
        if (t.nodes.size() > largest) {
            largest = t.nodes.size();
            biggest = &t;
        }
    }
    if (bucket.staticTree.nodes.size() > largest) biggest = &bucket.staticTree;
    spatial::CountedScratch rayScratch;
    rayScratch.Reserve(*biggest);
    spatial::CullScratch cullScratch;
    cullScratch.Reserve(*biggest, bucket.localTriBoxes.size());
    std::vector<std::uint32_t> visible(bucket.localTriBoxes.size());

    const auto check = [&](const spatial::CountedTree& tree, const dsb::FaceWorkload& w,
                           std::span<const float> truth) {
        std::size_t index = 0;
        for (std::size_t i = 0; i < w.rays.size(); i += rayStride, ++index) {
            const spatial::RayHit hit = spatial::TraverseCountedTree<false>(tree, bucket.localTris, w.rays[i], rayScratch);
            ++parity.rayChecks;
            // Exact: the same ray through the same TriIntersect.
            if (hit.t == truth[index] || (hit.t < 0.0f && truth[index] < 0.0f)) ++parity.rayOk;
        }
        for (const math::Frustum& fr : w.frusta) {
            std::uint32_t count = 0;
            spatial::QueryCountedTree<false>(tree, bucket.localTriBoxes, fr, cullScratch, visible, count);
            expected.clear();
            oracle.Query(fr, expected);
            ++parity.cullChecks;
            bool same = expected.size() == count;
            for (std::size_t i = 0; same && i < expected.size(); ++i) same = expected[i] == visible[i];
            if (same) ++parity.cullOk;
        }
    };

    std::vector<float> truth;
    dsb::FaceWorkload w;
    for (std::uint32_t k = 0; k < kVariantCount; ++k) {
        if (!BuildViewWorkload(bucket.localBounds, bucket.axes.normals[k], gridM, radiusScale, w, err)) return false;
        truth.clear();
        for (std::size_t i = 0; i < w.rays.size(); i += rayStride) {
            float best = -1.0f;
            for (const spatial::Triangle& tri : bucket.localTris) {
                const float t = spatial::detail::TriIntersect(tri, w.rays[i]);
                if (t >= 0.0f && (best < 0.0f || t < best)) best = t;
            }
            if (best >= 0.0f) ++parity.rayHits;
            truth.push_back(best);
        }
        check(bucket.variants[k], w, truth);
        check(bucket.staticTree, w, truth);
    }
    return true;
}

std::string BucketJsonText(const BucketBuildConfig& cfg, const SharedBucket& bucket, const BucketBuildReport& report) {
    nlohmann::json j;
    j["schema"] = kBucketSchema;
    j["mesh_sha256"] = cfg.meshSha256;
    j["triangles"] = bucket.localTris.size();
    j["grid_m"] = cfg.gridM;
    j["shells"] = {cfg.radiusScale[0], cfg.radiusScale[1], cfg.radiusScale[2]};
    j["directions"] = cfg.viewDirections;
    j["relax_steps"] = cfg.relaxSteps;
    j["seed"] = cfg.seed;
    j["search"] = cfg.searchName;
    j["best_single_variant"] = bucket.bestSingleVariant;
    nlohmann::json variants = nlohmann::json::array();
    for (std::uint32_t k = 0; k < kVariantCount; ++k) {
        const BucketVariantRecord& r = report.rows[k];
        const dsb::DirectionalBuildParams& p = bucket.params[k];
        nlohmann::json v;
        v["variant"] = k;
        v["normal"] = {bucket.axes.normals[k].x, bucket.axes.normals[k].y, bucket.axes.normals[k].z};
        v["candidate"] = r.candidateId;
        v["root_mode"] = static_cast<int>(p.rootMode);
        v["root_t"] = p.rootT;
        v["alpha_idx"] = p.alphaIdx;
        v["leaf_idx"] = p.leafIdx;
        v["ray_composite"] = r.rayComposite;
        v["cull_tests"] = r.cullTests;
        v["static_ray"] = r.staticRay;
        v["static_cull"] = r.staticCull;
        v["cos_keep"] = bucket.cosKeep[k];
        v["theta_deg"] = report.analysis.thetaDeg[k];
        v["ties"] = r.ties;
        nlohmann::json searched = nlohmann::json::array();
        for (const dsb::DsbCandidateCost& c : r.searched) {
            nlohmann::json row;
            row["id"] = c.candidateId;
            row["refused"] = c.refused != 0;
            // A refused candidate has no cost; JSON has no infinity.
            row["ray"] = c.refused ? nlohmann::json(nullptr) : nlohmann::json(c.rayComposite);
            row["cull"] = c.refused ? nlohmann::json(nullptr) : nlohmann::json(c.cullTests);
            searched.push_back(std::move(row));
        }
        v["searched"] = std::move(searched);
        variants.push_back(std::move(v));
    }
    j["variants"] = std::move(variants);
    return j.dump(2) + "\n";
}

bool ParseBucketJson(const std::string& text, BucketParamsFile& out, std::string& err) {
    out = BucketParamsFile{};
    try {
        const nlohmann::json j = nlohmann::json::parse(text);
        if (j.at("schema").get<std::string>() != kBucketSchema) {
            err = "bucket.json: unknown schema";
            return false;
        }
        out.meshSha256 = j.at("mesh_sha256").get<std::string>();
        out.triangles = j.at("triangles").get<std::uint64_t>();
        out.gridM = j.at("grid_m").get<std::uint32_t>();
        const auto& shells = j.at("shells");
        if (shells.size() != out.radiusScale.size()) {
            err = "bucket.json: shells must have 3 entries";
            return false;
        }
        for (std::size_t i = 0; i < out.radiusScale.size(); ++i) out.radiusScale[i] = shells.at(i).get<float>();
        out.bestSingleVariant = j.at("best_single_variant").get<std::uint8_t>();
        if (out.bestSingleVariant >= kVariantCount) {
            err = "bucket.json: best_single_variant out of range";
            return false;
        }
        const auto& variants = j.at("variants");
        if (variants.size() != kVariantCount) {
            err = "bucket.json: expected 12 variants";
            return false;
        }
        for (std::uint32_t k = 0; k < kVariantCount; ++k) {
            const auto& v = variants.at(k);
            out.candidateId[k] = v.at("candidate").get<std::uint32_t>();
            if (out.candidateId[k] >= dsb::kCandidateSpace) {
                err = "bucket.json: candidate id out of range";
                return false;
            }
            out.rayComposite[k] = v.at("ray_composite").get<double>();
            out.cullTests[k] = v.at("cull_tests").get<double>();
            out.cosKeep[k] = v.at("cos_keep").get<float>();
        }
    } catch (const std::exception& e) {
        err = std::string("bucket.json: ") + e.what();
        return false;
    }
    return true;
}

std::string ViewTableCsv(const ViewCostMatrix& t) {
    std::ostringstream s;
    s << "direction,dx,dy,dz,static_ray,static_cull";
    for (std::uint32_t k = 0; k < kVariantCount; ++k) s << ",ray_" << k;
    for (std::uint32_t k = 0; k < kVariantCount; ++k) s << ",cull_" << k;
    s << "\n";
    char buf[64];
    const auto put = [&](double v) {
        std::snprintf(buf, sizeof buf, ",%.17g", v);
        s << buf;
    };
    for (std::size_t d = 0; d < t.directions.size(); ++d) {
        s << d;
        put(t.directions[d].x);
        put(t.directions[d].y);
        put(t.directions[d].z);
        put(t.staticRay[d]);
        put(t.staticCull[d]);
        for (std::uint32_t k = 0; k < kVariantCount; ++k) put(t.Ray(k, d));
        for (std::uint32_t k = 0; k < kVariantCount; ++k) put(t.Cull(k, d));
        s << "\n";
    }
    return s.str();
}

} // namespace nosp::pivb
