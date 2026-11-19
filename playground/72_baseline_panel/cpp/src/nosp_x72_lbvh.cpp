// nosp_x72_lbvh - idea 72 (baseline panel): a Morton-code LBVH, counted by the one counted kernel.
//
//   nosp_x72_lbvh --poses CSV --out CSV [--mesh OBJ] --rays M --bucket N --depth N --bins N
//                 --ct X --ci X [--threads N]
//
// It drives nosp::spatial::StructureSelector with its own entrantBuilder:
//   id 3  (FlatBvhSah)  delegates to BuildCountedEntrant, as a cross-check against nosp_structsel
//   id 10 (Quadtree)    is the LBVH built here (the quadtree slot is unused for 3-D meshes)
//   every other id      is NotApplicable and is never traced
// Rays come from the same GenerateRayGrid call as nosp_structsel, and costs from the same selector.
//
// LBVH: 30-bit Morton codes of the triangle AABB centroids (10 bits per axis, over the centroid
// bounds), stably sorted by (code, primitive id). A range splits at its highest differing code bit, or
// at the median when every code in it is equal. A node is a leaf when it holds `bucket` primitives or
// fewer, or when it sits at depth `depth` (the root is at depth 0). Node boxes are the true union of
// the contained triangle boxes. The tree is stored so that the two children of a node are adjacent and
// both come after it, the layout ValidateCountedTree requires; ApplyNearFirstHints (a copy of AssignNearFirstHints) is then applied.
//
// Output CSV, one row per view in pose order:
//   view,flatbvh_sah_composite,flatbvh_sah_status,lbvh_composite,lbvh_status
// Status is ExportStatus (0 Ok). A composite whose status is not Ok is written as nan.
// Exit codes: 0 ok, 1 usage, 2 failure.

#include "nosp/camera/OrbitRig.hpp"
#include "nosp/camera/ViewpointMetricProfiler.hpp"
#include "nosp/render/MeshAsset.hpp"
#include "nosp/spatial/DatasetProvenance.hpp"
#include "nosp/spatial/PartitionConfigSchema.hpp"
#include "nosp/spatial/StructureExporters.hpp"
#include "nosp/spatial/StructureSelector.hpp"

#include <algorithm>
#include <atomic>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <exception>
#include <limits>
#include <mutex>
#include <span>
#include <string>
#include <thread>
#include <vector>

using namespace nosp::spatial;

namespace {

struct Args {
    std::string posesPath;
    std::string outPath;
    std::string meshPath;
    std::uint32_t rays = 64;
    std::uint32_t threads = 1;
    std::size_t bucket = 8;
    std::size_t depth = 12;
    std::size_t bins = 16;
    float ct = 1.0f;
    float ci = 1.2f;
};

void Usage() {
    std::fprintf(stderr,
                 "usage: nosp_x72_lbvh --poses CSV --out CSV [--mesh OBJ] --rays M --bucket N --depth N\n"
                 "                     --bins N --ct X --ci X [--threads N]\n"
                 "  --poses CSV   pose list from `nosp_datagen --dump-poses` (required)\n"
                 "  --out CSV     per-view costs: view,flatbvh_sah_composite,flatbvh_sah_status,"
                 "lbvh_composite,lbvh_status\n"
                 "  --mesh OBJ    mesh (default: the canonical bunny, SHA-256 verified)\n"
                 "  --rays M      M x M rays per view, clamped [16,128]\n");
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

bool ParseArgs(int argc, char** argv, Args& a) {
    bool haveRays = false, haveBucket = false, haveDepth = false, haveBins = false, haveCt = false,
         haveCi = false;
    for (int i = 1; i < argc; ++i) {
        const std::string arg = argv[i];
        if (arg == "--help" || arg == "-h") return false;
        const bool known = arg == "--poses" || arg == "--out" || arg == "--mesh" || arg == "--rays" ||
                           arg == "--threads" || arg == "--bucket" || arg == "--depth" || arg == "--bins" ||
                           arg == "--ct" || arg == "--ci";
        if (!known) {
            std::fprintf(stderr, "[x72_lbvh] unknown argument: %s\n", arg.c_str());
            return false;
        }
        if (i + 1 >= argc) {
            std::fprintf(stderr, "[x72_lbvh] %s needs a value\n", arg.c_str());
            return false;
        }
        const char* v = argv[++i];
        std::uint32_t u = 0;
        if (arg == "--poses") a.posesPath = v;
        else if (arg == "--out") a.outPath = v;
        else if (arg == "--mesh") a.meshPath = v;
        else if (arg == "--ct") { if (!ParseF(v, a.ct)) return false; haveCt = true; }
        else if (arg == "--ci") { if (!ParseF(v, a.ci)) return false; haveCi = true; }
        else {
            if (!ParseU32(v, u)) return false;
            if (arg == "--rays") { a.rays = std::clamp<std::uint32_t>(u, 16, 128); haveRays = true; }
            else if (arg == "--threads") { if (u == 0) return false; a.threads = u; }
            else if (arg == "--bucket") { if (u == 0) return false; a.bucket = u; haveBucket = true; }
            else if (arg == "--depth") { if (u == 0) return false; a.depth = u; haveDepth = true; }
            else { if (u < 2) return false; a.bins = u; haveBins = true; }  // --bins
        }
    }
    if (a.posesPath.empty() || a.outPath.empty()) return false;
    if (!(haveRays && haveBucket && haveDepth && haveBins && haveCt && haveCi)) {
        std::fprintf(stderr, "[x72_lbvh] --rays --bucket --depth --bins --ct --ci are all required\n");
        return false;
    }
    return true;
}

// ---- Morton codes ---------------------------------------------------------------------------

/// Spread the low 10 bits of \p v so that two zero bits separate each of them.
[[nodiscard]] std::uint32_t ExpandBits10(std::uint32_t v) noexcept {
    v &= 0x3FFu;
    v = (v | (v << 16)) & 0x030000FFu;
    v = (v | (v << 8)) & 0x0300F00Fu;
    v = (v | (v << 4)) & 0x030C30C3u;
    v = (v | (v << 2)) & 0x09249249u;
    return v;
}

[[nodiscard]] std::uint32_t Quantize10(double c, double lo, double extent) noexcept {
    if (!(extent > 0.0)) return 0u;
    const double q = std::floor((c - lo) / extent * 1024.0);
    return static_cast<std::uint32_t>(std::clamp(q, 0.0, 1023.0));
}

struct Keyed {
    std::uint32_t code;
    std::uint32_t id;
};

[[nodiscard]] BoundingBox UnionOf(std::span<const BoundingBox> boxes, std::span<const Keyed> order,
                                  std::size_t lo, std::size_t hi) noexcept {
    BoundingBox out = boxes[order[lo].id];
    for (std::size_t k = lo + 1; k < hi; ++k) {
        const BoundingBox& b = boxes[order[k].id];
        out.min.x = std::min(out.min.x, b.min.x);
        out.min.y = std::min(out.min.y, b.min.y);
        out.min.z = std::min(out.min.z, b.min.z);
        out.max.x = std::max(out.max.x, b.max.x);
        out.max.y = std::max(out.max.y, b.max.y);
        out.max.z = std::max(out.max.z, b.max.z);
    }
    return out;
}

// nosp_core.lib predates the inline AssignNearFirstHints, so calling the header's copy would clash at link time
// (LNK2005); this body must stay identical to StructureExporters.hpp's.
void ApplyNearFirstHints(CountedTree& tree) noexcept {
    const auto centre = [](const BoundingBox& b, std::uint8_t axis) {
        return axis == 0 ? b.min.x + b.max.x : axis == 1 ? b.min.y + b.max.y : b.min.z + b.max.z;
    };
    for (CountedNode& node : tree.nodes) {
        if (node.childCount != 2) continue;
        CountedNode& a = tree.nodes[node.firstChild];
        CountedNode& b = tree.nodes[node.firstChild + 1];
        const float d[3] = { std::fabs(centre(a.box, 0) - centre(b.box, 0)),
                             std::fabs(centre(a.box, 1) - centre(b.box, 1)),
                             std::fabs(centre(a.box, 2) - centre(b.box, 2)) };
        node.axis = (d[0] >= d[1] && d[0] >= d[2]) ? 0 : (d[1] >= d[2] ? 1 : 2);
        if (centre(a.box, node.axis) > centre(b.box, node.axis)) std::swap(a, b);
    }
}

[[nodiscard]] bool IsFinite(const BoundingBox& b) noexcept {
    return std::isfinite(b.min.x) && std::isfinite(b.min.y) && std::isfinite(b.min.z) &&
           std::isfinite(b.max.x) && std::isfinite(b.max.y) && std::isfinite(b.max.z);
}

ExportResult Uncounted(std::string reason) {
    return ExportResult{ ExportStatus::Uncounted, std::move(reason) };
}

/// The LBVH entrant. See the file comment for the rules.
ExportResult BuildCountedLbvh(const ExportInputs& in, CountedTree& out) {
    out.nodes.clear();
    out.primIndices.clear();
    out.maxChildren = 0;
    out.maxDepth = 0;

    const std::span<const BoundingBox> boxes = in.objectBoxes;
    const std::size_t n = boxes.size();
    if (n == 0) return Uncounted("no objects to build an LBVH over");
    if (n > std::numeric_limits<std::uint32_t>::max() / 2) return Uncounted("too many objects for 32-bit indices");
    for (const BoundingBox& b : boxes) {
        if (!IsFinite(b)) return Uncounted("an object box is NaN or infinite; a counted tree must reach every object");
    }

    // Centroid bounds, in double.
    double lo[3] = { std::numeric_limits<double>::max(), std::numeric_limits<double>::max(),
                     std::numeric_limits<double>::max() };
    double hi[3] = { std::numeric_limits<double>::lowest(), std::numeric_limits<double>::lowest(),
                     std::numeric_limits<double>::lowest() };
    const auto centroid = [](const BoundingBox& b, double c[3]) {
        c[0] = 0.5 * (static_cast<double>(b.min.x) + static_cast<double>(b.max.x));
        c[1] = 0.5 * (static_cast<double>(b.min.y) + static_cast<double>(b.max.y));
        c[2] = 0.5 * (static_cast<double>(b.min.z) + static_cast<double>(b.max.z));
    };
    for (const BoundingBox& b : boxes) {
        double c[3];
        centroid(b, c);
        for (int a = 0; a < 3; ++a) {
            lo[a] = std::min(lo[a], c[a]);
            hi[a] = std::max(hi[a], c[a]);
        }
    }

    std::vector<Keyed> order(n);
    for (std::size_t i = 0; i < n; ++i) {
        double c[3];
        centroid(boxes[i], c);
        const std::uint32_t code = (ExpandBits10(Quantize10(c[0], lo[0], hi[0] - lo[0])) << 2) |
                                   (ExpandBits10(Quantize10(c[1], lo[1], hi[1] - lo[1])) << 1) |
                                   ExpandBits10(Quantize10(c[2], lo[2], hi[2] - lo[2]));
        order[i] = Keyed{ code, static_cast<std::uint32_t>(i) };
    }
    // (code, id) is a unique key, so the order is the same on every run and machine.
    std::sort(order.begin(), order.end(), [](const Keyed& a, const Keyed& b) {
        return a.code != b.code ? a.code < b.code : a.id < b.id;
    });

    out.primIndices.resize(n);
    for (std::size_t i = 0; i < n; ++i) out.primIndices[i] = order[i].id;

    struct Work {
        std::uint32_t node;
        std::size_t lo;
        std::size_t hi;
        std::uint32_t depth;  // root = 0
    };
    std::vector<Work> stack;
    // Clamped to the traversal stack, as BuildCountedSahTree clamps the SAH depth.
    const std::size_t depthCap = std::min<std::size_t>(in.maxDepth, kMaxStackDepth - 1);
    out.nodes.reserve(2 * (n / std::max<std::size_t>(in.bucketSize, 1)) + 3);
    out.nodes.emplace_back();
    out.nodes[0].box = UnionOf(boxes, order, 0, n);
    stack.push_back(Work{ 0u, 0, n, 0u });
    std::uint32_t deepest = 1;  // counted with the root as depth 1, as ValidateCountedTree measures it

    while (!stack.empty()) {
        const Work w = stack.back();
        stack.pop_back();
        deepest = std::max(deepest, w.depth + 1u);
        const std::size_t count = w.hi - w.lo;
        if (count <= in.bucketSize || w.depth >= depthCap) {
            CountedNode& leaf = out.nodes[w.node];
            leaf.childCount = 0;
            leaf.firstPrim = static_cast<std::uint32_t>(w.lo);
            leaf.primCount = static_cast<std::uint32_t>(count);
            continue;
        }
        const std::uint32_t first = order[w.lo].code;
        const std::uint32_t last = order[w.hi - 1].code;
        std::size_t mid;
        if (first == last) {
            mid = w.lo + count / 2;  // every code equal: median split
        } else {
            // Highest differing bit; codes are sorted, so the bit is 0 then 1 across the range.
            const std::uint32_t diff = first ^ last;
            std::uint32_t bit = 31u;
            while (((diff >> bit) & 1u) == 0u) --bit;
            const std::uint32_t mask = 1u << bit;
            const auto it = std::partition_point(order.begin() + static_cast<std::ptrdiff_t>(w.lo),
                                                 order.begin() + static_cast<std::ptrdiff_t>(w.hi),
                                                 [mask](const Keyed& k) { return (k.code & mask) == 0u; });
            mid = static_cast<std::size_t>(it - order.begin());
        }
        // The two children are allocated together, so both sit after their parent.
        const std::uint32_t left = static_cast<std::uint32_t>(out.nodes.size());
        out.nodes.emplace_back();
        out.nodes.emplace_back();
        out.nodes[left].box = UnionOf(boxes, order, w.lo, mid);
        out.nodes[left + 1].box = UnionOf(boxes, order, mid, w.hi);
        CountedNode& parent = out.nodes[w.node];
        parent.firstChild = left;
        parent.childCount = 2;
        stack.push_back(Work{ left + 1u, mid, w.hi, w.depth + 1u });
        stack.push_back(Work{ left, w.lo, mid, w.depth + 1u });
    }

    out.maxChildren = 2;
    out.maxDepth = deepest;
    ApplyNearFirstHints(out);
    return ExportResult{ ExportStatus::Ok, {} };
}

constexpr std::uint16_t kFlatBvhId = static_cast<std::uint16_t>(EntrantId::FlatBvhSah);
constexpr std::uint16_t kLbvhId = static_cast<std::uint16_t>(EntrantId::Quadtree);  // the unused slot

ExportResult PanelEntrantBuilder(std::uint16_t id, const ExportInputs& in, CountedTree& out) {
    if (id == kFlatBvhId) return BuildCountedEntrant(id, in, out);
    if (id == kLbvhId) return BuildCountedLbvh(in, out);
    return ExportResult{ ExportStatus::NotApplicable, "not built by nosp_x72_lbvh (see nosp_structsel)" };
}

const char* StatusName(ExportStatus s) {
    return s == ExportStatus::Ok ? "Ok" : (s == ExportStatus::NotApplicable ? "NotApplicable" : "Uncounted");
}

}  // namespace

int main(int argc, char** argv) {
    Args args;
    if (!ParseArgs(argc, argv, args)) {
        Usage();
        return 1;
    }

    std::string meshPath = args.meshPath;
    if (meshPath.empty()) {
        meshPath = nosp::render::ResolveBunnyAssetPath();
        if (meshPath.empty()) {
            std::fprintf(stderr, "[x72_lbvh] canonical mesh not found: %s\n", nosp::render::kBunnyAssetRelativePath);
            return 2;
        }
        std::string sha;
        std::string shaErr;
        if (!ComputeFileSha256Hex(meshPath, sha, &shaErr) || sha != nosp::render::kBunnyAssetSha256) {
            std::fprintf(stderr, "[x72_lbvh] refusing an unverified canonical bunny at %s\n", meshPath.c_str());
            return 2;
        }
    }
    const nosp::render::MeshLoadResult mesh = nosp::render::LoadObjMesh(meshPath);
    if (!mesh.ok || mesh.mesh.Empty()) {
        std::fprintf(stderr, "[x72_lbvh] mesh has no usable triangles: %s\n", meshPath.c_str());
        return 2;
    }
    const std::span<const Triangle> tris{ mesh.mesh.triangles };

    std::vector<nosp::camera::OrbitPose> poses;
    std::string poseErr;
    if (!ReadPosesCsv(args.posesPath, poses, poseErr) || poses.empty()) {
        std::fprintf(stderr, "[x72_lbvh] cannot read poses %s: %s\n", args.posesPath.c_str(), poseErr.c_str());
        return 2;
    }

    PartitionConfig cfg{};
    cfg.bucketSize = args.bucket;
    cfg.maxDepth = args.depth;
    cfg.binCount = args.bins;
    cfg.traversalCost = args.ct;
    cfg.intersectionCost = args.ci;

    StructureSelectorOptions options{};
    options.entrantBuilder = &PanelEntrantBuilder;
    options.includeUniformGrid = false;

    StructureSelector selector;
    selector.BuildViewIndependent(tris, cfg, options);

    std::fprintf(stderr, "[x72_lbvh] mesh %s: %zu triangles, %zu views, %ux%u rays, %u threads\n", meshPath.c_str(),
                 tris.size(), poses.size(), args.rays, args.rays, args.threads);
    const ExportResult& flat = selector.ExportResults()[kFlatBvhId];
    const ExportResult& lbvh = selector.ExportResults()[kLbvhId];
    std::fprintf(stderr, "[x72_lbvh]   flatbvh-sah %s%s%s\n", StatusName(flat.status), flat.reason.empty() ? "" : ": ",
                 flat.reason.c_str());
    std::fprintf(stderr, "[x72_lbvh]   lbvh %s%s%s\n", StatusName(lbvh.status), lbvh.reason.empty() ? "" : ": ",
                 lbvh.reason.c_str());

    std::vector<StructureViewResult> results(poses.size());
    std::atomic<std::size_t> claim{ 0 };
    std::atomic<bool> failed{ false };
    std::mutex errMutex;
    std::string workerError;

    auto worker = [&]() {
        try {
            StructureScratch scratch;
            std::vector<Ray> rays;
            while (!failed.load(std::memory_order_relaxed)) {
                const std::size_t idx = claim.fetch_add(1, std::memory_order_relaxed);
                if (idx >= poses.size()) break;
                rays.clear();
                nosp::camera::ViewpointMetricProfiler::GenerateRayGrid(poses[idx].camera, args.rays, 1.0f, rays, 0);
                results[idx] = selector.Evaluate(rays, scratch);
            }
        } catch (const std::exception& e) {
            std::lock_guard<std::mutex> lock(errMutex);
            if (workerError.empty()) workerError = e.what();
            failed.store(true);
        }
    };
    {
        std::vector<std::jthread> pool;
        const std::size_t n = std::min<std::size_t>(args.threads, poses.size());
        for (std::size_t t = 0; t < n; ++t) pool.emplace_back(worker);
    }
    if (failed.load()) {
        std::fprintf(stderr, "[x72_lbvh] FAILED: %s\n", workerError.c_str());
        return 2;
    }

    std::FILE* f = std::fopen(args.outPath.c_str(), "wb");
    if (f == nullptr) {
        std::fprintf(stderr, "[x72_lbvh] cannot write %s\n", args.outPath.c_str());
        return 2;
    }
    std::fprintf(f, "view,flatbvh_sah_composite,flatbvh_sah_status,lbvh_composite,lbvh_status\n");
    for (std::size_t v = 0; v < results.size(); ++v) {
        const EntrantCost& a = results[v].costs[kFlatBvhId];
        const EntrantCost& b = results[v].costs[kLbvhId];
        char ca[40], cb[40];
        if (a.status == ExportStatus::Ok) std::snprintf(ca, sizeof(ca), "%.17g", a.composite);
        else std::snprintf(ca, sizeof(ca), "nan");
        if (b.status == ExportStatus::Ok) std::snprintf(cb, sizeof(cb), "%.17g", b.composite);
        else std::snprintf(cb, sizeof(cb), "nan");
        std::fprintf(f, "%zu,%s,%d,%s,%d\n", v, ca, static_cast<int>(a.status), cb, static_cast<int>(b.status));
    }
    const bool closed = std::fclose(f) == 0;
    if (!closed) {
        std::fprintf(stderr, "[x72_lbvh] cannot finish writing %s\n", args.outPath.c_str());
        return 2;
    }
    std::fprintf(stderr, "[x72_lbvh] wrote %s (%zu views)\n", args.outPath.c_str(), results.size());
    return 0;
}
