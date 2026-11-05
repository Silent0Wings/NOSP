// spp_build_timer: wall time of what nosp_structsel builds and traces (playground idea 55).
// nosp_structsel keeps counters only, on purpose: its sidecar must be byte-identical across runs.
//
//   spp_build_timer --poses CSV --out JSON --rays M --views K --build-repeats N --trace-repeats N
//                   [--bucket N] [--depth N] [--bins N] [--ct X] [--ci X]
//
// Entrants come from StructureSelector with the options nosp_structsel gives it, so the ones with an
// Ok row here are the ones with an Ok view-independent row in its sidecar. nosp-oracle is not one: it
// is built per view, and the dispatch reports it Uncounted.
//
// Build: BuildCountedEntrantWithVendored or BuildCountedGrid, the calls the selector makes, repeated
// round robin so a slow drift falls on every entrant. It holds the structure's own build and its
// translation to the counted form. The AABB list every entrant shares and the validator are outside.
//
// Trace: K views spread evenly over the pose list, the same ray grids, one entrant at a time, through
// the uncounted kernel (Count = false, the query path). The counted pass is apart and untimed: it is
// StructureSelector::Evaluate, so a flow can compare its composites to the sidecar's, which proves
// that the timed structures and rays are the sidecar's.
//
// One thread. The caller owns the quiet machine: this tool does not look at the load.
//
// Exit codes: 0 ok, 1 write failure, 2 unreadable input, 3 usage or a --rays the generator would change.

#include "nosp/camera/OrbitRig.hpp"
#include "nosp/camera/ViewpointMetricProfiler.hpp"
#include "nosp/render/MeshAsset.hpp"
#include "nosp/spatial/DatasetProvenance.hpp"
#include "nosp/spatial/GridDdaTraversal.hpp"
#include "nosp/spatial/PartitionConfigSchema.hpp"
#include "nosp/spatial/StructureDatasetSchema.hpp"
#include "nosp/spatial/StructureSelector.hpp"
#include "nosp/spatial/VendoredExporters.hpp"

#include <algorithm>
#include <chrono>
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <exception>
#include <fstream>
#include <limits>
#include <span>
#include <string>
#include <vector>

using namespace nosp::spatial;

namespace {

// ViewpointMetricProfiler::GenerateRayGrid clamps to this range and says nothing, while a caller
// (nosp_structsel's sidecar header) goes on writing the number it asked for.
constexpr std::uint32_t kMinRays = 16;
constexpr std::uint32_t kMaxRays = 128;

struct Args {
    std::string posesPath;
    std::string outPath;
    std::uint32_t rays = 0;
    std::uint32_t views = 0;
    std::uint32_t buildRepeats = 0;
    std::uint32_t traceRepeats = 0;
    std::size_t bucket = 8;
    std::size_t depth = 12;
    std::size_t bins = 16;
    float ct = 1.0f;
    float ci = 1.2f;
};

void Usage() {
    std::fprintf(stderr,
                 "usage: spp_build_timer --poses CSV --out JSON --rays M --views K --build-repeats N --trace-repeats N\n"
                 "                       [--bucket N] [--depth N] [--bins N] [--ct X] [--ci X]\n"
                 "  --rays M  M x M rays per view, M in [%u, %u]; the generator would silently change any other\n",
                 kMinRays, kMaxRays);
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
    for (int i = 1; i < argc; ++i) {
        const std::string arg = argv[i];
        if (i + 1 >= argc) return false;
        const char* v = argv[++i];
        std::uint32_t u = 0;
        if (arg == "--poses") a.posesPath = v;
        else if (arg == "--out") a.outPath = v;
        else if (arg == "--ct") { if (!ParseF(v, a.ct)) return false; }
        else if (arg == "--ci") { if (!ParseF(v, a.ci)) return false; }
        else if (!ParseU32(v, u)) return false;
        else if (arg == "--rays") a.rays = u;
        else if (arg == "--views") a.views = u;
        else if (arg == "--build-repeats") a.buildRepeats = u;
        else if (arg == "--trace-repeats") a.traceRepeats = u;
        else if (arg == "--bucket") a.bucket = u;
        else if (arg == "--depth") a.depth = u;
        else if (arg == "--bins") a.bins = u;
        else return false;
    }
    return !a.posesPath.empty() && !a.outPath.empty() && a.rays >= kMinRays && a.rays <= kMaxRays && a.views > 0 &&
           a.buildRepeats > 0 && a.traceRepeats > 0 && a.bucket > 0 && a.depth > 0 && a.bins >= 2;
}

double MillisSince(std::chrono::steady_clock::time_point start) {
    return std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - start).count();
}

double Median(std::vector<double> values) {
    std::sort(values.begin(), values.end());
    const std::size_t n = values.size();
    return n % 2 == 1 ? values[n / 2] : 0.5 * (values[n / 2 - 1] + values[n / 2]);
}

std::string JsonString(const std::string& text) {
    std::string out = "\"";
    for (const char c : text) {
        if (c == '"' || c == '\\') out += '\\';
        out += (static_cast<unsigned char>(c) < 0x20) ? ' ' : c;
    }
    return out + "\"";
}

std::string JsonNumber(double value) {
    char buf[64];
    std::snprintf(buf, sizeof(buf), "%.17g", value);
    return buf;
}

std::string JsonList(const std::vector<double>& values) {
    std::string out = "[";
    for (std::size_t i = 0; i < values.size(); ++i) out += (i ? "," : "") + JsonNumber(values[i]);
    return out + "]";
}

/// One entrant's measurements, all in the same order as the entrant list.
struct Timed {
    std::uint16_t id = 0;
    std::vector<double> buildMs;
    std::vector<double> traceMs;   ///< One total over the K views per repeat
    std::vector<double> composite; ///< Counted pass, per view
};

} // namespace

int main(int argc, char** argv) {
    Args args;
    if (!ParseArgs(argc, argv, args)) {
        Usage();
        return 3;
    }
    try {
        // --- the canonical mesh, SHA-256 verified like nosp_structsel's default ---
        const std::string meshPath = nosp::render::ResolveBunnyAssetPath();
        std::string sha;
        std::string shaErr;
        if (meshPath.empty() || !ComputeFileSha256Hex(meshPath, sha, &shaErr) || sha != nosp::render::kBunnyAssetSha256) {
            std::fprintf(stderr, "[spp_build_timer] no verified canonical bunny: %s\n", nosp::render::kBunnyAssetRelativePath);
            return 2;
        }
        const nosp::render::MeshLoadResult mesh = nosp::render::LoadObjMesh(meshPath);
        if (!mesh.ok || mesh.mesh.Empty()) {
            std::fprintf(stderr, "[spp_build_timer] mesh has no usable triangles: %s\n", meshPath.c_str());
            return 2;
        }
        const std::span<const Triangle> tris{ mesh.mesh.triangles };

        std::vector<nosp::camera::OrbitPose> poses;
        std::string poseErr;
        if (!ReadPosesCsv(args.posesPath, poses, poseErr) || poses.empty()) {
            std::fprintf(stderr, "[spp_build_timer] cannot read poses %s: %s\n", args.posesPath.c_str(), poseErr.c_str());
            return 2;
        }

        // --- the entrants, as nosp_structsel builds them ---
        PartitionConfig cfg{};
        cfg.bucketSize = args.bucket;
        cfg.maxDepth = args.depth;
        cfg.binCount = args.bins;
        cfg.traversalCost = args.ct;
        cfg.intersectionCost = args.ci;
        StructureSelectorOptions options{};
        options.entrantBuilder = &BuildCountedEntrantWithVendored;
        options.includeUniformGrid = true;
        StructureSelector selector;
        selector.BuildViewIndependent(tris, cfg, options);

        const auto gridId = static_cast<std::uint16_t>(EntrantId::UniformGrid);
        std::vector<Timed> timed;
        for (std::uint16_t id = 0; id < static_cast<std::uint16_t>(kEntrantCount); ++id) {
            if (selector.ExportResults()[id].ok()) {
                Timed one;
                one.id = id;
                timed.push_back(std::move(one));
            }
        }

        // --- build ---
        std::vector<BoundingBox> objectBoxes;
        ComputeTriangleBounds(tris, objectBoxes);
        const float gridCell = DefaultGridCellSize(objectBoxes);
        ExportInputs in{};
        in.triangles = tris;
        in.objectBoxes = objectBoxes;
        in.bucketSize = cfg.bucketSize;
        in.maxDepth = cfg.maxDepth;
        in.binCount = cfg.binCount;
        in.traversalCost = cfg.traversalCost;
        in.intersectionCost = cfg.intersectionCost;
        for (std::uint32_t r = 0; r < args.buildRepeats; ++r) {
            for (Timed& one : timed) {
                CountedTree tree{};
                CountedGrid grid{};
                const auto start = std::chrono::steady_clock::now();
                const ExportResult built = one.id == gridId ? BuildCountedGrid(objectBoxes, gridCell, grid)
                                                            : BuildCountedEntrantWithVendored(one.id, in, tree);
                const double ms = MillisSince(start);
                if (!built.ok()) {
                    std::fprintf(stderr, "[spp_build_timer] %s failed to rebuild: %s\n",
                                 std::string(EntrantName(one.id)).c_str(), built.reason.c_str());
                    return 2;
                }
                one.buildMs.push_back(ms);
            }
        }

        // --- trace: K ray grids, picked evenly and fixed before any clock starts ---
        std::vector<std::vector<Ray>> viewRays;
        std::vector<std::uint32_t> viewIds;
        const std::size_t sampled = std::min<std::size_t>(args.views, poses.size());
        for (std::size_t k = 0; k < sampled; ++k) {
            const std::size_t index = k * poses.size() / sampled;
            std::vector<Ray> rays;
            nosp::camera::ViewpointMetricProfiler::GenerateRayGrid(poses[index].camera, args.rays, 1.0f, rays, 0);
            if (rays.size() != static_cast<std::size_t>(args.rays) * args.rays) {
                std::fprintf(stderr, "[spp_build_timer] view %zu has %zu rays, not %u x %u\n", index, rays.size(), args.rays, args.rays);
                return 2;
            }
            viewIds.push_back(static_cast<std::uint32_t>(index));
            viewRays.push_back(std::move(rays));
        }

        // One scratch per entrant, sized before the clocks: only the kernel is on the clock.
        std::vector<CountedScratch> treeScratch(selector.Size());
        for (std::uint16_t slot = 0; slot < selector.Size(); ++slot) treeScratch[slot].Reserve(*selector.Tree(slot));
        GridScratch gridScratch;
        if (selector.ExportResults()[gridId].ok()) gridScratch.Reserve(selector.Grid());
        const std::span<const std::uint16_t> slotIds = selector.EntrantIds();

        volatile float sink = 0.0f; // the traversals' results must stay observable
        for (std::uint32_t r = 0; r < args.traceRepeats; ++r) {
            std::vector<double> totals(timed.size(), 0.0);
            for (const std::vector<Ray>& rays : viewRays) {
                for (std::size_t e = 0; e < timed.size(); ++e) {
                    const std::uint16_t id = timed[e].id;
                    float last = 0.0f;
                    const auto slotAt = std::find(slotIds.begin(), slotIds.end(), id);
                    const bool isTree = slotAt != slotIds.end();
                    const auto slot = static_cast<std::uint16_t>(slotAt - slotIds.begin());
                    const auto start = std::chrono::steady_clock::now();
                    if (isTree) {
                        const CountedTree& tree = *selector.Tree(slot);
                        for (const Ray& ray : rays) last = TraverseCountedTree<false>(tree, tris, ray, treeScratch[slot]).t;
                    } else {
                        for (const Ray& ray : rays) last = TraverseCountedGrid<false>(selector.Grid(), tris, ray, gridScratch).t;
                    }
                    totals[e] += MillisSince(start);
                    sink = last;
                }
            }
            for (std::size_t e = 0; e < timed.size(); ++e) timed[e].traceMs.push_back(totals[e]);
        }
        (void)sink;

        // --- the counted pass, off the clock ---
        StructureScratch scratch;
        for (const std::vector<Ray>& rays : viewRays) {
            const StructureViewResult result = selector.Evaluate(rays, scratch);
            for (Timed& one : timed) one.composite.push_back(result.costs[one.id].composite);
        }

        // --- report ---
        std::ofstream out(args.outPath, std::ios::binary);
        out << "{\n  \"triangles\": " << tris.size() << ",\n  \"rays_per_view\": " << args.rays * args.rays
            << ",\n  \"threads\": 1,\n  \"ct\": " << JsonNumber(args.ct) << ",\n  \"ci\": " << JsonNumber(args.ci)
            << ",\n  \"build_repeats\": " << args.buildRepeats << ",\n  \"trace_repeats\": " << args.traceRepeats << ",\n  \"views\": [";
        for (std::size_t k = 0; k < viewIds.size(); ++k) out << (k ? "," : "") << viewIds[k];
        out << "],\n  \"entrants\": [\n";
        for (std::size_t e = 0; e < timed.size(); ++e) {
            const Timed& one = timed[e];
            out << "    {\"id\": " << one.id << ", \"name\": " << JsonString(std::string(EntrantName(one.id)))
                << ", \"build_ms_median\": " << JsonNumber(Median(one.buildMs)) << ", \"build_ms\": " << JsonList(one.buildMs)
                << ", \"trace_ms_median\": " << JsonNumber(Median(one.traceMs)) << ", \"trace_ms\": " << JsonList(one.traceMs)
                << ", \"composite_per_view\": " << JsonList(one.composite) << "}" << (e + 1 < timed.size() ? "," : "") << "\n";
        }
        out << "  ],\n  \"not_timed\": [\n";
        bool first = true;
        for (std::uint16_t id = 0; id < static_cast<std::uint16_t>(kEntrantCount); ++id) {
            const ExportResult& result = selector.ExportResults()[id];
            if (result.ok()) continue;
            out << (first ? "" : ",\n") << "    {\"id\": " << id << ", \"name\": " << JsonString(std::string(EntrantName(id)))
                << ", \"reason\": " << JsonString(result.reason) << "}";
            first = false;
        }
        out << "\n  ]\n}\n";
        out.close();
        if (!out) {
            std::fprintf(stderr, "[spp_build_timer] cannot write %s\n", args.outPath.c_str());
            return 1;
        }
    } catch (const std::exception& e) {
        std::fprintf(stderr, "[spp_build_timer] FAILED: %s\n", e.what());
        return 2;
    }
    return 0;
}
