// Same-answers check of the app's port of winners 232 and 231 (the splat line; Feature232SplatCells.cpp).
// The app rebuilds the scene's 4096 cells at load and takes each frame's decision with a copy of the winners' own code
// (X231Cells, X231Policy, X231Onion). This check loads the bonsai scene the same way, replays the winners' judged views
// and compares each decision with the winner's recorded row:
//   232 (arm frustum_level): cache hit, ladder rung, cells kept, splats walked (the sum of the kept cells' splats)
//   231 (arm onion):         the route (own zone or neighbour zone), ladder rung, cells kept, splats walked
// Equal cell counts and splat counts on every view also show that the rebuilt cells are the winner's cells.
// References: tests/features/data/ref_232_bonsai.txt and ref_231_bonsai.txt (written from the full runs of 2026-11-30).
// Recorded files: assets/splat_winners/<id>/bonsai/.
//
//   nosp_check_232 232|231        (run from the repository root)
//
// Exit 0 when every view matches, 1 on any difference, 2 on a missing input, 77 when the full bonsai scene is not on disk
// (it is 198 MB with the other scenes and is not part of every copy).
#include "nosp/features/OpacityStop220.hpp"
#include "nosp/features/X231Cells.hpp"
#include "nosp/features/X231Onion.hpp"
#include "nosp/features/X231Policy.hpp"
#include "nosp/render/MeshAsset.hpp"

#include "raylib.h"

#include <cmath>
#include <cstdint>
#include <cstdio>
#include <fstream>
#include <memory>
#include <sstream>
#include <string>
#include <vector>

namespace {

using namespace nosp::features;

constexpr const char* kScene = "external/splat_scenes/markkellogg/bonsai/bonsai.ksplat";
constexpr int kViewSize = 512;    ///< the record's picture size (the frustum's aspect)
constexpr float kFovyDeg = 45.0f; ///< the record's field of view
constexpr int kDepth = 12;        ///< 4096 cells
constexpr int kSkip = 77;         ///< ctest's skip code

/// One reference row.
struct RefRow {
    long long viewId = 0;
    float v[9] = {};
    int hit = 0;
    int rung = 0;
    unsigned cellsKept = 0;
    unsigned long long walked = 0;
    int route = -1;
};

/// Reads a reference file; lines starting with # are comments.
bool ReadRef(const std::string& path, std::vector<RefRow>& rows) {
    std::ifstream in(path);
    if (!in) return false;
    std::string line;
    while (std::getline(in, line)) {
        if (line.empty() || line[0] == '#') continue;
        std::istringstream s(line);
        RefRow r;
        s >> r.viewId;
        for (float& x : r.v) s >> x;
        s >> r.hit >> r.rung >> r.cellsKept >> r.walked >> r.route;
        if (!s) return false;
        rows.push_back(r);
    }
    return !rows.empty();
}

/// The orbit frame of the bonsai scene, built as the winners' tool builds it (unit up, e1 under the demo camera, e2 = up x e1).
x231::OrbitFrame BonsaiOrbit(const double look[3], const double pos[3], const double upIn[3]) {
    x231::OrbitFrame f{};
    const double upLen = std::sqrt(upIn[0] * upIn[0] + upIn[1] * upIn[1] + upIn[2] * upIn[2]);
    double d[3];
    double flat[3];
    for (int k = 0; k < 3; ++k) {
        f.up[k] = upIn[k] / upLen;
        f.lookAt[k] = look[k];
        d[k] = pos[k] - look[k];
    }
    const double along = d[0] * f.up[0] + d[1] * f.up[1] + d[2] * f.up[2];
    for (int k = 0; k < 3; ++k) flat[k] = d[k] - f.up[k] * along;
    const double flatLen = std::sqrt(flat[0] * flat[0] + flat[1] * flat[1] + flat[2] * flat[2]);
    for (int k = 0; k < 3; ++k) f.e1[k] = flat[k] / flatLen;
    f.e2[0] = f.up[1] * f.e1[2] - f.up[2] * f.e1[1];
    f.e2[1] = f.up[2] * f.e1[0] - f.up[0] * f.e1[2];
    f.e2[2] = f.up[0] * f.e1[1] - f.up[1] * f.e1[0];
    f.demoDist = std::sqrt(d[0] * d[0] + d[1] * d[1] + d[2] * d[2]);
    return f;
}

} // namespace

int main(int argc, char** argv) {
    const std::string id = argc > 1 ? argv[1] : "232";
    if (id != "232" && id != "231" && id != "238") {
        std::fprintf(stderr, "usage: nosp_check_232 232|231|238\n");
        return 2;
    }
    const bool is232 = id != "231"; // winner 238 is winner 232's rule with its own recorded files (28 dB floor)
    if (nosp::render::ResolveAssetPath(kScene).empty()) {
        std::printf("%s same answers: SKIPPED, the full bonsai scene is not on disk (%s)\n", id.c_str(), kScene);
        return kSkip;
    }
    std::vector<RefRow> rows;
    const std::string refPath = "tests/features/data/ref_" + id + "_bonsai.txt";
    if (!ReadRef(refPath, rows)) {
        std::fprintf(stderr, "%s same answers: cannot read %s\n", id.c_str(), refPath.c_str());
        return 2;
    }

    // The scene, loaded as the feature loads it (the record's camera of bonsai).
    const double look[3] = { 0.45622, 1.95338, 1.51278 };
    const double pos[3] = { 1.54163, 2.68515, -6.37228 };
    const double up[3] = { 0.01933, -0.7583, -0.65161 };
    auto core = std::make_unique<OpacityStop220>();
    OpacityStopLoadOptions options;
    options.scenePath = kScene;
    options.lookAt = ::Vector3{ static_cast<float>(look[0]), static_cast<float>(look[1]), static_cast<float>(look[2]) };
    options.demoPos = ::Vector3{ static_cast<float>(pos[0]), static_cast<float>(pos[1]), static_cast<float>(pos[2]) };
    options.maxTileKeys = 2000000;
    std::string error;
    if (!core->Load(options, error)) {
        std::fprintf(stderr, "%s same answers: scene not loaded: %s\n", id.c_str(), error.c_str());
        return 2;
    }
    x231::Cells cells;
    if (!x231::BuildCells(core->MutableCloud(), kDepth, cells, error)) {
        std::fprintf(stderr, "%s same answers: cells not built: %s\n", id.c_str(), error.c_str());
        return 2;
    }
    const x231::OrbitFrame orbit = BonsaiOrbit(look, pos, up);

    auto policy = std::make_unique<x231::Policy>();
    auto onion = std::make_unique<x231::OnionRuntime>();
    const std::string dir = "assets/splat_winners/" + id + "/bonsai/";
    if (is232) {
        if (!policy->Load(nosp::render::ResolveAssetPath(dir + "policy.bin"), cells.count, error)) {
            std::fprintf(stderr, "232 same answers: policy not loaded: %s\n", error.c_str());
            return 2;
        }
    } else {
        if (!policy->Load(nosp::render::ResolveAssetPath(dir + "model.bin"), cells.count, error) ||
            !onion->table.Load(nosp::render::ResolveAssetPath(dir + "onion.bin"), cells.count, false, error)) {
            std::fprintf(stderr, "231 same answers: cache or models not loaded: %s\n", error.c_str());
            return 2;
        }
        onion->model = policy.get();
    }

    std::size_t differing = 0;
    for (const RefRow& r : rows) {
        Camera3D cam{};
        cam.position = ::Vector3{ r.v[0], r.v[1], r.v[2] };
        cam.target = ::Vector3{ r.v[3], r.v[4], r.v[5] };
        cam.up = ::Vector3{ r.v[6], r.v[7], r.v[8] };
        cam.fovy = kFovyDeg;
        cam.projection = CAMERA_PERSPECTIVE;
        x231::Decision dec{};
        x231::OnionInfo info{};
        if (is232) {
            const nosp::math::Frustum fr = core->ViewFrustum(cam, kViewSize, kViewSize);
            x231::Decide(x231::ArmKind::Both, 0.03f, policy.get(), nullptr, &cells, &orbit, fr, cam, -1, dec);
        } else {
            x231::OnionDecide(x231::ArmKind::Onion, *onion, cells, orbit, cam, -1, dec, info);
        }
        unsigned long long walked = 0;
        if (dec.useCells) {
            for (std::uint32_t c = 0; c < cells.count; ++c) {
                if ((dec.keep[c / 64] >> (c % 64)) & 1u) walked += cells.start[c + 1] - cells.start[c];
            }
        }
        const bool same = dec.rung == r.rung && dec.cellsKept == r.cellsKept && walked == r.walked &&
                          (is232 ? dec.hit == r.hit : static_cast<int>(info.route) == r.route);
        if (!same) {
            ++differing;
            if (differing <= 8) {
                std::printf("  view %lld: got rung %d cells %u walked %llu %s %d; recorded rung %d cells %u walked %llu %s %d\n",
                            r.viewId, dec.rung, static_cast<unsigned>(dec.cellsKept), walked, is232 ? "hit" : "route",
                            is232 ? dec.hit : static_cast<int>(info.route), r.rung, r.cellsKept, r.walked,
                            is232 ? "hit" : "route", is232 ? r.hit : r.route);
            }
        }
    }
    std::printf("%s same answers: %zu views, %zu differing\n", id.c_str(), rows.size(), differing);
    return differing == 0 ? 0 : 1;
}
