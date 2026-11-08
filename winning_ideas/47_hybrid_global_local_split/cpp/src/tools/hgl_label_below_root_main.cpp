// hgl_label_below_root: label trees below one fixed root, on a flat dataset's own poses
// (playground idea 47). nosp_hier_datagen has no forced-root flag.
//
//   hgl_label_below_root --dataset P.nospds --axis A --t T --out X.hier [--max-depth 3] [--threads N]
//
// The settings are the ones nosp_hier_datagen gives its labeler, from the dataset's provenance.
// The poses are the dataset's records, so the file lines up with nosp_pred_eval --labels.
//
// Exit codes: 0 ok, 1 write failure, 2 unreadable input, 3 usage or a root that cannot split.

#include "nosp/hgl/LabelBelowRoot.hpp"
#include "nosp/render/MeshAsset.hpp"
#include "nosp/spatial/DatasetProvenance.hpp"
#include "nosp/spatial/DatasetSchema.hpp"
#include "nosp/spatial/PredictionEvaluator.hpp"

#include <algorithm>
#include <cerrno>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <exception>
#include <string>
#include <thread>
#include <vector>

namespace {

using namespace nosp;

void Usage() {
    std::fprintf(stderr,
                 "usage: hgl_label_below_root --dataset P.nospds --axis A --t T --out X.hier [--max-depth 3] [--threads N]\n");
}

[[nodiscard]] bool ParseU32(const char* text, std::uint32_t& out) {
    if (text == nullptr || *text == '\0' || *text == '-') return false;
    errno = 0;
    char* end = nullptr;
    const unsigned long v = std::strtoul(text, &end, 10);
    if (end == text || *end != '\0' || errno == ERANGE || v > 0xFFFFFFFFul) return false;
    out = static_cast<std::uint32_t>(v);
    return true;
}

[[nodiscard]] bool ParseFloat(const char* text, float& out) {
    if (text == nullptr || *text == '\0') return false;
    char* end = nullptr;
    const float v = std::strtof(text, &end);
    if (end == text || *end != '\0' || !std::isfinite(v)) return false;
    out = v;
    return true;
}

} // namespace

int main(int argc, char** argv) {
    std::string dataset, outPath;
    std::uint32_t axis = 3u;
    float t = -1.0f;
    std::uint32_t maxDepth = 3u;
    std::uint32_t threads = std::max(1u, std::thread::hardware_concurrency());
    for (int i = 1; i < argc; ++i) {
        const std::string arg = argv[i];
        const char* value = (i + 1 < argc) ? argv[i + 1] : nullptr;
        if (value == nullptr) {
            Usage();
            return 3;
        }
        ++i;
        bool ok = true;
        if (arg == "--dataset") dataset = value;
        else if (arg == "--out") outPath = value;
        else if (arg == "--axis") ok = ParseU32(value, axis) && axis <= 2u;
        else if (arg == "--t") ok = ParseFloat(value, t);
        else if (arg == "--max-depth") ok = ParseU32(value, maxDepth) && maxDepth >= 1u && maxDepth <= 3u;
        else if (arg == "--threads") ok = ParseU32(value, threads) && threads >= 1u;
        else ok = false;
        if (!ok) {
            std::fprintf(stderr, "hgl_label_below_root: bad argument %s %s\n", arg.c_str(), value);
            Usage();
            return 3;
        }
    }
    if (dataset.empty() || outPath.empty() || axis > 2u) {
        Usage();
        return 3;
    }

    try {
        spatial::DatasetHeader header{};
        std::vector<spatial::DatasetRecord> records;
        spatial::DatasetProvenance prov;
        std::vector<camera::OrbitPose> poses;
        std::string err;
        if (!spatial::DatasetFile::Read(dataset, header, records, &err) ||
            !spatial::ReadProvenance(spatial::ProvenancePathFor(dataset), prov, &err) ||
            !spatial::RegenerateCollectorPoses(prov, poses, err)) {
            std::fprintf(stderr, "hgl_label_below_root: %s: %s\n", dataset.c_str(), err.c_str());
            return 2;
        }
        if (poses.size() != records.size()) {
            std::fprintf(stderr, "hgl_label_below_root: regenerated %zu poses for %zu records\n", poses.size(), records.size());
            return 2;
        }
        std::string sha;
        if (prov.meshPath.empty() || !spatial::ComputeFileSha256Hex(prov.meshPath, sha, &err) || sha != prov.meshSha256) {
            std::fprintf(stderr, "hgl_label_below_root: mesh '%s' missing or not the collected bytes\n", prov.meshPath.c_str());
            return 2;
        }
        const render::MeshLoadResult mesh = render::LoadObjMesh(prov.meshPath);
        if (!mesh.ok || mesh.mesh.triangles.size() != prov.triangleCount) {
            std::fprintf(stderr, "hgl_label_below_root: cannot load the %u triangles of %s\n",
                         static_cast<unsigned>(prov.triangleCount), prov.meshPath.c_str());
            return 2;
        }

        spatial::HierarchicalLabelerConfig cfg{};
        cfg.minDepth = maxDepth;
        cfg.maxDepth = maxDepth;
        cfg.evaluator.rayGridResolution = prov.rayGrid;
        cfg.evaluator.aspectRatio = prov.aspectRatio;
        cfg.evaluator.ct = prov.ct;
        cfg.evaluator.ci = prov.ci;

        const spatial::hgl::FixedRoot root{ static_cast<std::uint8_t>(axis), t };
        if (!spatial::hgl::RootCandidateIndex(root, cfg.evaluator.stepCount)) {
            std::fprintf(stderr, "hgl_label_below_root: axis %u, t %.9g is not a sweep candidate\n",
                         static_cast<unsigned>(axis), static_cast<double>(t));
            return 3;
        }
        spatial::hgl::HierDataset views =
            spatial::hgl::LabelBelowRoot(std::span<const spatial::Triangle>(mesh.mesh.triangles), root, poses, cfg, threads);

        std::uint64_t nodes = 0;
        for (std::size_t v = 0; v < views.size(); ++v) {
            if (!views[v].label.valid) {
                std::fprintf(stderr, "hgl_label_below_root: axis %u, t %.9g cannot label view %zu\n",
                             static_cast<unsigned>(axis), static_cast<double>(t), v);
                return 3;
            }
            views[v].pose = records[v].pose; // the dataset's own record: the pose parity is exact
            nodes += views[v].label.nodes.size();
        }
        if (!spatial::HierarchicalDatasetFile::Write(outPath, views, prov.ct, prov.ci, &err)) {
            std::fprintf(stderr, "hgl_label_below_root: write failed: %s: %s\n", outPath.c_str(), err.c_str());
            return 1;
        }
        std::printf("axis=%u t=%.9g views=%zu nodes=%llu maxDepth=%u\n", static_cast<unsigned>(axis), static_cast<double>(t),
                    views.size(), static_cast<unsigned long long>(nodes), static_cast<unsigned>(maxDepth));
        return 0;
    } catch (const std::exception& e) {
        std::fprintf(stderr, "hgl_label_below_root: EXCEPTION: %s\n", e.what());
        return 1;
    }
}
