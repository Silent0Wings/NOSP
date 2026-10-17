// nosp_hier_datagen — headless, single-threaded producer of NOSPHIE v1
// hierarchical label trees (CONTRACT.md §2.3, backlog `recursive-node-wise-predictor`).
//
//   nosp_hier_datagen --mesh OBJ --out PATH.hier
//                     [--views N=48] [--rays M=64] [--seed S=1337]
//                     [--max-depth D=3] [--ct 1.0] [--ci 1.2]
//                     [--dataset PATH.nospds]      (optional: validate pose parity)
//                     [--fixture PATH.hier]        (optional: tiny deterministic fixture)
//                     [--families LIST]            (mixed-family labels -> NOSPHIE v2)
//
// Per pose: a cached ray grid from ViewpointMetricProfiler::GenerateRayGrid (jitter
// seed 0, the same grid the flat pipeline and the labeler use), then
// HierarchicalLabeler::LabelViewpointWithCachedRays, then one
// HierarchicalDatasetFile::Write of every view. The orbit is built through
// nosp::camera::OrbitRig with the same parameters nosp_datagen uses (OrbitParams
// defaults, count = --views, radius = auto-fit), so at the default --seed the
// poses match the flat dataset's.
//
// Determinism: single-threaded, no timing, no parallelism, fixed candidate sweep
// and ray order -> identical inputs produce a byte-identical file.
//
// --fixture additionally writes the deterministic 3-view / 8-node payload the
// exporter suite uses (tests/spatial/test_hierarchical_dataset_exporter.cpp:
// a 7-node preorder tree + a single unlabelled leaf + the empty-scene result) to
// PATH. It needs no mesh, so `--fixture PATH` alone is a valid invocation.
//
// Exit codes: 0 = success, 3 = usage error, 2 = missing/hash-mismatched mesh,
// 1 = I/O or validation failure (write refused, pose-parity mismatch).

#include "nosp/camera/OrbitRig.hpp"
#include "nosp/camera/ViewpointMetricProfiler.hpp"
#include "nosp/render/MeshAsset.hpp"
#include "nosp/spatial/DatasetProvenance.hpp"
#include "nosp/spatial/DatasetSchema.hpp"
#include "nosp/spatial/HierarchicalDatasetExporter.hpp"
#include "nosp/spatial/HierarchicalLabeler.hpp"
#include "nosp/spatial/PredictionEvaluator.hpp" // RegenerateCollectorPoses
#include "nosp/spatial/OptimalSliceEvaluator.hpp"

#include <algorithm>
#include <atomic>
#include <cerrno>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <exception>
#include <filesystem>
#include <limits>
#include <mutex>
#include <string>
#include <thread>
#include <vector>

namespace {

void PrintUsage() {
    std::fprintf(stderr,
                 "usage: nosp_hier_datagen --mesh OBJ --out PATH.hier\n"
                 "                      [--views N=48] [--rays M=64] [--seed S=1337]\n"
                 "                      [--max-depth D=3] [--ct 1.0] [--ci 1.2]\n"
                 "                      [--dataset PATH.nospds]   validate pose parity\n"
                 "                      [--fixture PATH.hier]     tiny deterministic fixture\n"
                 "\n"
                 "  --mesh OBJ       mesh to label (default: the canonical Stanford Bunny,\n"
                 "                   SHA-256 verified)\n"
                 "  --out PATH       output .hier file (NOSPHIE v1)\n"
                 "  --views N        orbit pose count (default 48)\n"
                 "  --rays M         M x M ray grid per view, clamped [16,128] (default 64)\n"
                 "  --seed S         orbit relaxation seed (default 1337 = the flat orbit)\n"
                 "  --max-depth D    tree depth per view, clamped [1,3] (default 3)\n"
                 "  --ct C --ci C    cost weights stored in the header (defaults 1.0 / 1.2)\n"
                 "  --dataset PATH   take the poses from a flat .nospds dataset's provenance\n"
                 "                   (all its views; --views, if given, must equal that count)\n"
                 "  --fixture PATH   additionally write the deterministic 3-view / 8-node\n"
                 "                   exporter payload; requires no mesh and no --out\n"
                 "  --families LIST  extra split families tried at every node (comma list of\n"
                 "                   view_depth, camera_frame, free_oriented, pca; node-local\n"
                 "                   scoring, cheapest family wins); the file is then NOSPHIE v2\n"
                 "  --threads N      label views on N worker threads (default: hardware threads;\n"
                 "                   views are independent, output is byte-identical to --threads 1)\n");
}

[[nodiscard]] bool ParseU32(const char* text, std::uint32_t& out) {
    if (text == nullptr || *text == '\0') return false;
    if (*text == '-') return false; // strtoul would wrap a negative value
    errno = 0;
    char* end = nullptr;
    const unsigned long v = std::strtoul(text, &end, 10);
    if (end == text || *end != '\0') return false;
    if (errno == ERANGE || v > 0xFFFFFFFFul) return false;
    out = static_cast<std::uint32_t>(v);
    return true;
}

[[nodiscard]] bool ParseFloat(const char* text, float& out) {
    if (text == nullptr || *text == '\0') return false;
    char* end = nullptr;
    const float v = std::strtof(text, &end);
    if (end == text || *end != '\0') return false;
    out = v;
    return true;
}

/// CameraPoseRecord for one pose — the same encoding BatchDataCollector uses
/// (src/spatial/BatchDataCollector.cpp, MakePoseRecord): yaw = atan2(dz, dx),
/// pitch = asin(dy), q = Ry(yaw) * Rx(pitch) canonicalized to qw >= 0, in double
/// precision. Kept here verbatim so the .hier poses are comparable with the flat
/// dataset's records (that is what --dataset verifies).
nosp::CameraPoseRecord MakePoseRecord(const Camera3D& cam, std::uint32_t viewpointId) {
    nosp::CameraPoseRecord rec{};
    rec.posX = cam.position.x;
    rec.posY = cam.position.y;
    rec.posZ = cam.position.z;
    rec.fov = cam.fovy;
    rec.viewpointId = viewpointId;

    const double dx = double(cam.target.x) - double(cam.position.x);
    const double dy = double(cam.target.y) - double(cam.position.y);
    const double dz = double(cam.target.z) - double(cam.position.z);
    const double len = std::sqrt(dx * dx + dy * dy + dz * dz);
    double ux = 0.0, uy = 0.0, uz = -1.0;
    if (len > 1e-12) {
        ux = dx / len;
        uy = dy / len;
        uz = dz / len;
    }

    const double yaw = std::atan2(uz, ux);
    const double sy = std::max(-1.0, std::min(1.0, uy));
    const double pitch = std::asin(sy);

    const double cy = std::cos(yaw * 0.5);
    const double wy = std::sin(yaw * 0.5);
    const double cp = std::cos(pitch * 0.5);
    const double sp = std::sin(pitch * 0.5);

    double w = cy * cp;
    double x = cy * sp;
    double y = wy * cp;
    double z = -wy * sp;
    if (w < 0.0) {
        w = -w; x = -x; y = -y; z = -z;
    }
    rec.rotW = float(w);
    rec.rotX = float(x);
    rec.rotY = float(y);
    rec.rotZ = float(z);
    return rec;
}

// --- The deterministic 3-view / 8-node fixture payload -----------------------
// Mirrors tests/spatial/test_hierarchical_dataset_exporter.cpp's fixture
// builders field for field, so the committed fixture and that suite's payload
// agree byte for byte (and the Python round-trip reads the same bytes).

nosp::spatial::LabelNode FixtureLeaf(std::uint32_t depth, std::uint32_t parent, std::uint32_t tri,
                                     std::uint32_t rays) {
    nosp::spatial::LabelNode node{};
    node.bounds = { { -0.1f * static_cast<float>(depth), -0.2f, -0.3f },
                    { 0.1f * static_cast<float>(depth), 0.2f, 0.3f } };
    node.depth = depth;
    node.parent = parent;
    node.axis = -1;
    node.t = 0.5f;
    node.cost = std::numeric_limits<float>::infinity(); // unmeasured leaf
    node.triCount = tri;
    node.rayCount = rays;
    node.isLeaf = true;
    return node;
}

nosp::spatial::LabelNode FixtureInternal(std::uint32_t depth, std::uint32_t parent, int axis,
                                         float t, float cost, std::uint32_t tri,
                                         std::uint32_t rays, unsigned stride) {
    nosp::spatial::LabelNode node{};
    node.bounds = { { -1.5f, -0.5f, -0.5f }, { 1.5f, 0.5f, 0.5f } };
    node.depth = depth;
    node.parent = parent;
    node.axis = axis;
    node.t = t;
    node.cost = cost;
    node.sahCost = cost * 1.6f;
    node.headroomPct = 37.5f;
    node.nearTie = (axis == 0);
    node.triCount = tri;
    node.rayCount = rays;
    node.isLeaf = false;
    node.costVector.resize(153);
    for (unsigned k = 0; k < 153; ++k) {
        node.costVector[k] = (k % stride == 0) ? std::numeric_limits<float>::infinity()
                                               : static_cast<float>(k) * 0.5f;
    }
    return node;
}

std::vector<nosp::spatial::HierarchicalExportView> MakeFixtureViews() {
    using nosp::spatial::HierarchicalExportView;
    using nosp::spatial::kInvalidLabelNode;
    using nosp::spatial::LabelNode;

    // View 0: 7-node preorder tree root{left{ll,lr}, right{rl,rr}}.
    HierarchicalExportView full{};
    full.pose.posX = 0.0f; full.pose.posY = 1.5f; full.pose.posZ = 6.0f;
    full.pose.rotW = 1.0f; full.pose.fov = 45.0f; full.pose.viewpointId = 1;
    full.label.valid = true;
    full.label.appliedDepth = 3;
    full.label.footprint = 0.4234f;

    LabelNode root = FixtureInternal(0, kInvalidLabelNode, 0, 0.42f, 1234.5f, 1500, 4096, 7);
    root.child[0] = 1; root.child[1] = 4;
    root.sahCost = 2000.0f; root.headroomPct = 38.275f;
    full.label.nodes.push_back(root);

    LabelNode left = FixtureInternal(1, 0, 1, 0.36f, 555.25f, 750, 2100, 5);
    left.child[0] = 2; left.child[1] = 3;
    full.label.nodes.push_back(left);
    full.label.nodes.push_back(FixtureLeaf(2, 1, 375, 1050));
    full.label.nodes.push_back(FixtureLeaf(2, 1, 375, 1048));

    LabelNode right = FixtureInternal(1, 0, 2, 0.61f, 890.5f, 750, 2096, 3);
    right.child[0] = 5; right.child[1] = 6;
    full.label.nodes.push_back(right);
    full.label.nodes.push_back(FixtureLeaf(2, 4, 380, 1030));
    full.label.nodes.push_back(FixtureLeaf(2, 4, 370, 1066));

    // View 1: a valid label holding a single unlabelled leaf.
    HierarchicalExportView single{};
    single.pose.posX = 1.25f; single.pose.rotW = 1.0f; single.pose.fov = 45.0f;
    single.pose.viewpointId = 7;
    single.label.valid = true;
    single.label.appliedDepth = 1;
    single.label.footprint = 0.0489f;
    single.label.nodes.push_back(FixtureLeaf(0, kInvalidLabelNode, 12, 0));

    // View 2: the labeler's empty-scene result (invalid, zero nodes).
    HierarchicalExportView empty{};
    empty.pose.viewpointId = 99;
    empty.pose.rotW = 1.0f;

    return { full, single, empty };
}

/// Read a flat .nospds dataset and compare its pose records against the poses
/// this run computed. Returns the number of mismatching views (0 = parity).
std::uint32_t CheckPoseParity(const std::filesystem::path&                    datasetPath,
                             const std::vector<nosp::CameraPoseRecord>&      poses,
                             std::string&                                    outError) {
    nosp::spatial::DatasetHeader header{};
    std::vector<nosp::spatial::DatasetRecord> records;
    std::string error;
    if (!nosp::spatial::DatasetFile::Read(datasetPath, header, records, &error)) {
        outError = error;
        return std::numeric_limits<std::uint32_t>::max();
    }
    if (records.size() != poses.size()) {
        outError = "dataset holds " + std::to_string(records.size()) + " records but this run has " +
                   std::to_string(poses.size()) + " views";
        return std::numeric_limits<std::uint32_t>::max();
    }

    std::uint32_t mismatches = 0;
    for (std::size_t i = 0; i < records.size(); ++i) {
        const nosp::CameraPoseRecord& a = records[i].pose;
        const nosp::CameraPoseRecord& b = poses[i];
        const float fieldsA[8] = { a.posX, a.posY, a.posZ, a.rotW, a.rotX, a.rotY, a.rotZ, a.fov };
        const float fieldsB[8] = { b.posX, b.posY, b.posZ, b.rotW, b.rotX, b.rotY, b.rotZ, b.fov };
        bool same = (a.viewpointId == b.viewpointId);
        for (int k = 0; k < 8 && same; ++k) {
            same = std::fabs(fieldsA[k] - fieldsB[k]) <= 1e-6f;
        }
        if (!same) ++mismatches;
    }
    return mismatches;
}

} // namespace

int main(int argc, char** argv) {
    std::uint32_t views = 48;
    bool viewsGiven = false;
    std::uint32_t rays = 64;
    std::uint32_t maxDepth = 3;
    std::uint64_t seed = 1337;
    float ct = 1.0f;
    float ci = 1.2f;
    std::string meshArg;      // empty = canonical bunny
    std::string outArg;
    std::string datasetArg;
    std::string fixtureArg;
    bool outGiven = false;
    std::vector<std::string> families;
    std::uint32_t threadCount = std::max(1u, std::thread::hardware_concurrency());

    for (int i = 1; i < argc; ++i) {
        const std::string arg = argv[i];
        auto needValue = [&](const char* flag) -> const char* {
            if (i + 1 >= argc) {
                std::fprintf(stderr, "[hier_datagen] missing value for %s\n", flag);
                return nullptr;
            }
            return argv[++i];
        };

        if (arg == "--mesh") {
            const char* v = needValue("--mesh");
            if (!v) return 3;
            meshArg = v;
        } else if (arg == "--out") {
            const char* v = needValue("--out");
            if (!v) return 3;
            outArg = v;
            outGiven = true;
        } else if (arg == "--views") {
            const char* v = needValue("--views");
            if (!v || !ParseU32(v, views) || views == 0) {
                std::fprintf(stderr, "[hier_datagen] invalid --views value\n");
                return 3;
            }
            viewsGiven = true;
        } else if (arg == "--rays") {
            const char* v = needValue("--rays");
            if (!v || !ParseU32(v, rays) || rays == 0) {
                std::fprintf(stderr, "[hier_datagen] invalid --rays value\n");
                return 3;
            }
        } else if (arg == "--max-depth") {
            const char* v = needValue("--max-depth");
            if (!v || !ParseU32(v, maxDepth) || maxDepth < 1u || maxDepth > 3u) {
                std::fprintf(stderr,
                             "[hier_datagen] invalid --max-depth value (the labeler supports "
                             "1..3)\n");
                return 3;
            }
        } else if (arg == "--seed") {
            const char* v = needValue("--seed");
            if (!v) return 3;
            errno = 0;
            char* end = nullptr;
            const unsigned long long parsed = std::strtoull(v, &end, 10);
            if (end == v || *end != '\0' || *v == '-' || errno == ERANGE) {
                std::fprintf(stderr, "[hier_datagen] invalid --seed value: %s\n", v);
                return 3;
            }
            seed = static_cast<std::uint64_t>(parsed);
        } else if (arg == "--ct") {
            const char* v = needValue("--ct");
            if (!v || !ParseFloat(v, ct) || !std::isfinite(ct) || ct < 0.0f) {
                std::fprintf(stderr, "[hier_datagen] invalid --ct value\n");
                return 3;
            }
        } else if (arg == "--ci") {
            const char* v = needValue("--ci");
            if (!v || !ParseFloat(v, ci) || !std::isfinite(ci) || ci < 0.0f) {
                std::fprintf(stderr, "[hier_datagen] invalid --ci value\n");
                return 3;
            }
        } else if (arg == "--threads") {
            const char* v = needValue("--threads");
            if (!v) return 3;
            std::uint32_t parsed = 0;
            if (!ParseU32(v, parsed) || parsed == 0) {
                std::fprintf(stderr, "[hier_datagen] invalid --threads value\n");
                return 3;
            }
            threadCount = parsed;
        } else if (arg == "--families") {
            const char* v = needValue("--families");
            if (!v) return 3;
            std::string list = v;
            std::size_t start = 0;
            while (start <= list.size()) {
                const std::size_t comma = list.find(',', start);
                families.push_back(list.substr(start, comma == std::string::npos ? std::string::npos : comma - start));
                if (comma == std::string::npos) break;
                start = comma + 1;
            }
            std::string ferr;
            if (!nosp::spatial::HierarchicalLabeler::ValidateLabelerFamilies(families, ferr)) {
                std::fprintf(stderr, "[hier_datagen] --families: %s\n", ferr.c_str());
                return 3;
            }
        } else if (arg == "--dataset") {
            const char* v = needValue("--dataset");
            if (!v) return 3;
            datasetArg = v;
        } else if (arg == "--fixture") {
            const char* v = needValue("--fixture");
            if (!v) return 3;
            fixtureArg = v;
        } else if (arg == "--help" || arg == "-h") {
            PrintUsage();
            return 0;
        } else {
            std::fprintf(stderr, "[hier_datagen] unknown flag: %s\n", arg.c_str());
            PrintUsage();
            return 3;
        }
    }

    // --- The deterministic fixture (independent of any mesh) -----------------
    if (!fixtureArg.empty()) {
        const std::filesystem::path fixturePath = fixtureArg;
        const std::vector<nosp::spatial::HierarchicalExportView> fixtureViews = MakeFixtureViews();
        std::string writeError;
        if (!nosp::spatial::HierarchicalDatasetFile::Write(fixturePath, fixtureViews, 1.0f, 1.2f,
                                                           &writeError)) {
            std::fprintf(stderr, "[hier_datagen] fixture write failed: %s\n",
                         fixturePath.string().c_str());
            return 1;
        }
        std::error_code sizeEc;
        const auto size = std::filesystem::file_size(fixturePath, sizeEc);
        std::printf("fixture=%s views=3 nodes=8 bytes=%llu\n", fixturePath.string().c_str(),
                    static_cast<unsigned long long>(sizeEc ? 0 : size));
        if (outArg.empty()) {
            return 0; // --fixture alone is a complete, valid invocation
        }
    }

    if (!outGiven) {
        std::fprintf(stderr, "[hier_datagen] missing required --out PATH\n");
        PrintUsage();
        return 3;
    }

    // --- Mesh (mirrors nosp_datagen's argument handling and exit codes) ------
    std::string meshPath;
    if (meshArg.empty()) {
        meshPath = nosp::render::ResolveBunnyAssetPath();
        if (meshPath.empty()) {
            std::fprintf(stderr,
                         "[hier_datagen] canonical mesh not found: %s\n"
                         "               run scripts/setup_dependencies.ps1 to fetch it, or pass "
                         "--mesh\n",
                         nosp::render::kBunnyAssetRelativePath);
            return 2;
        }
    } else {
        meshPath = meshArg;
        std::error_code ec;
        if (!std::filesystem::is_regular_file(meshPath, ec)) {
            std::fprintf(stderr, "[hier_datagen] mesh not found: %s\n", meshPath.c_str());
            return 2;
        }
    }

    std::string meshSha;
    std::string shaError;
    if (!nosp::spatial::ComputeFileSha256Hex(meshPath, meshSha, &shaError)) {
        std::fprintf(stderr, "[hier_datagen] cannot hash mesh: %s\n", shaError.c_str());
        return 2;
    }
    if (meshArg.empty() && meshSha != nosp::render::kBunnyAssetSha256) {
        std::fprintf(stderr,
                     "[hier_datagen] canonical bunny at %s has SHA-256 %s\n"
                     "               expected %s -- refusing to label an unverified mesh\n",
                     meshPath.c_str(), meshSha.c_str(), nosp::render::kBunnyAssetSha256);
        return 2;
    }

    const nosp::render::MeshLoadResult mesh = nosp::render::LoadObjMesh(meshPath);
    if (!mesh.ok || mesh.mesh.Empty()) {
        std::fprintf(stderr, "[hier_datagen] mesh has no usable triangles: %s\n", meshPath.c_str());
        return 2;
    }

    try {
        const std::span<const nosp::spatial::Triangle> scene(mesh.mesh.triangles);
        const BoundingBox bounds = nosp::spatial::OptimalSliceEvaluator::ComputeSceneBounds(scene);

        // With --dataset the poses are the dataset's own, regenerated from its
        // provenance by the collector's generator (RegenerateCollectorPoses): any
        // orbit nosp_datagen collects -- fixed, shells, log-uniform, ordered paths
        // -- can be labelled (idea 08's multi-shell views, 2026-10-16). Without it:
        // the flat pipeline's fixed-radius scatter (OrbitParams defaults with
        // count = views, radius = auto-fit, relax seed --seed, default 1337).
        std::vector<nosp::camera::OrbitPose> poses;
        if (!datasetArg.empty()) {
            nosp::spatial::DatasetProvenance prov;
            std::string provErr;
            if (!nosp::spatial::ReadProvenance(nosp::spatial::ProvenancePathFor(datasetArg), prov, &provErr) ||
                !nosp::spatial::RegenerateCollectorPoses(prov, poses, provErr)) {
                std::fprintf(stderr, "[hier_datagen] cannot take the poses from %s: %s\n", datasetArg.c_str(),
                             provErr.c_str());
                return 2;
            }
            std::fprintf(stderr, "[hier_datagen] %zu poses regenerated from the dataset's provenance (%s)\n",
                         poses.size(), prov.radiusMode.c_str());
            // With --dataset the poses ARE the dataset's views; a --views that disagrees
            // used to be ignored silently (2026-10-17: a 40-view probe labelled all 1000).
            if (viewsGiven && views != poses.size()) {
                std::fprintf(stderr,
                             "[hier_datagen] --views %u disagrees with --dataset (%zu views): with --dataset the "
                             "poses come from the dataset; drop --views or pass %zu\n",
                             static_cast<unsigned>(views), poses.size(), poses.size());
                return 3;
            }
        } else {
            nosp::camera::OrbitParams params{};
            params.count = static_cast<int>(views);
            params.radius = 0.0f;
            params.relaxSeed = seed;
            poses = nosp::camera::OrbitRig::Generate(bounds, params);
        }
        if (poses.empty()) {
            std::fprintf(stderr,
                         "[hier_datagen] OrbitRig::Generate produced 0 poses (invalid orbit "
                         "configuration; see stderr for the specific rejection)\n");
            return 2;
        }

        std::fprintf(stderr,
                     "[hier_datagen] mesh %s\n"
                     "[hier_datagen]   sha256 %s  triangles %zu  views %u  rays %u  depth %u\n",
                     meshPath.c_str(), meshSha.c_str(), scene.size(),
                     static_cast<unsigned>(poses.size()), static_cast<unsigned>(rays),
                     static_cast<unsigned>(maxDepth));

        nosp::spatial::HierarchicalLabelerConfig labelCfg{};
        labelCfg.minDepth = maxDepth;
        labelCfg.maxDepth = maxDepth;
        labelCfg.evaluator.rayGridResolution = rays;
        labelCfg.evaluator.aspectRatio = 1.0f;
        labelCfg.evaluator.ct = ct;
        labelCfg.evaluator.ci = ci;
        labelCfg.families = families;

        // hier-datagen-threading (owner decision 2026-10-17): views are independent, so
        // workers take view indices from an atomic counter and fill their own slot; the
        // file, the pose records and the per-view log lines are then produced in view
        // order, exactly as the single-threaded loop did (byte-identical output).
        std::vector<nosp::spatial::HierarchicalExportView> exportViews(poses.size());
        std::vector<nosp::CameraPoseRecord> poseRecords;
        poseRecords.reserve(poses.size());

        const std::uint32_t workers =
            std::max<std::uint32_t>(1, std::min<std::uint32_t>(threadCount, static_cast<std::uint32_t>(poses.size())));
        std::atomic<std::size_t> nextView{ 0 };
        std::atomic<std::size_t> doneViews{ 0 };
        std::mutex progressMutex;
        std::exception_ptr failure;
        std::mutex failureMutex;
        auto worker = [&]() {
            std::vector<Ray> rayGrid;
            rayGrid.reserve(static_cast<std::size_t>(rays) * rays);
            for (;;) {
                const std::size_t v = nextView.fetch_add(1);
                if (v >= poses.size()) return;
                try {
                    const nosp::camera::OrbitPose& pose = poses[v];
                    // One grid per pose, jitter seed 0 (pixel centres) -- the same cached
                    // grid policy the flat collector uses.
                    nosp::camera::ViewpointMetricProfiler::GenerateRayGrid(pose.camera, rays, 1.0f, rayGrid, 0);
                    nosp::spatial::HierarchicalExportView view{};
                    view.label = nosp::spatial::HierarchicalLabeler::LabelViewpointWithCachedRays(
                        scene, pose.camera, bounds, rayGrid, labelCfg);
                    view.pose = MakePoseRecord(pose.camera, static_cast<std::uint32_t>(v));
                    exportViews[v] = std::move(view);
                } catch (...) {
                    std::lock_guard<std::mutex> lock(failureMutex);
                    if (!failure) failure = std::current_exception();
                    nextView.store(poses.size()); // stop handing out work
                    return;
                }
                const std::size_t done = doneViews.fetch_add(1) + 1;
                if (done % 25 == 0 || done == poses.size()) {
                    std::lock_guard<std::mutex> lock(progressMutex);
                    std::fprintf(stderr, "[hier_datagen] labelled %zu / %zu views (%u threads)\n", done,
                                 poses.size(), static_cast<unsigned>(workers));
                }
            }
        };
        std::vector<std::thread> pool;
        pool.reserve(workers);
        for (std::uint32_t w = 0; w < workers; ++w) pool.emplace_back(worker);
        for (std::thread& th : pool) th.join();
        if (failure) std::rethrow_exception(failure);

        std::uint64_t totalNodes = 0;
        for (std::size_t v = 0; v < poses.size(); ++v) {
            const nosp::spatial::HierarchicalExportView& view = exportViews[v];
            poseRecords.push_back(view.pose);
            totalNodes += view.label.nodes.size();
            std::printf("view=%zu nodes=%zu depth=%u footprint=%.6f\n", v, view.label.nodes.size(),
                        static_cast<unsigned>(view.label.appliedDepth),
                        static_cast<double>(view.label.footprint));
        }

        // --- Optional pose parity against a flat dataset ---------------------
        if (!datasetArg.empty()) {
            std::string parityError;
            const std::uint32_t mismatches =
                CheckPoseParity(datasetArg, poseRecords, parityError);
            if (mismatches == std::numeric_limits<std::uint32_t>::max()) {
                std::fprintf(stderr, "[hier_datagen] pose parity check failed: %s\n",
                             parityError.c_str());
                return 1;
            }
            if (mismatches != 0) {
                std::fprintf(stderr,
                             "[hier_datagen] pose parity FAILED: %u of %zu views differ from %s\n",
                             static_cast<unsigned>(mismatches), poses.size(), datasetArg.c_str());
                return 1;
            }
            std::printf("pose-parity dataset=%s views=%zu mismatches=0\n", datasetArg.c_str(),
                        poses.size());
        }

        std::string writeError;
        const bool mixed = std::any_of(families.begin(), families.end(),
                                       [](const std::string& f) { return f != "axis"; });
        if (!nosp::spatial::HierarchicalDatasetFile::Write(
                outArg, exportViews, ct, ci, &writeError,
                mixed ? nosp::spatial::kHierDatasetVersionV2 : nosp::spatial::kHierDatasetVersion)) {
            std::fprintf(stderr, "[hier_datagen] write failed: %s: %s\n", outArg.c_str(),
                         writeError.c_str());
            return 1;
        }

        std::error_code sizeEc;
        const auto bytes = std::filesystem::file_size(outArg, sizeEc);
        if (sizeEc) {
            std::fprintf(stderr, "[hier_datagen] cannot stat %s\n", outArg.c_str());
            return 1;
        }

        std::printf("views=%zu nodes=%llu maxDepth=%u bytes=%llu\n", poses.size(),
                    static_cast<unsigned long long>(totalNodes),
                    static_cast<unsigned>(maxDepth), static_cast<unsigned long long>(bytes));
        return 0;
    } catch (const std::exception& e) {
        std::fprintf(stderr, "[hier_datagen] EXCEPTION: %s\n", e.what());
        return 1;
    }
}
