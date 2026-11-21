// Same-answers check of feature 175 (plan_app_runnable_winners.md, step 6; brief: frames run in order from 0).
// For S40 mix_1, frames 0..last (default 300), the features 169, 171 and 175 run on the same cameras, in order, each with
// its own state. Per frame it compares:
//   - the sun pass: 175's sun casters (its groups and triangles, through its whole-frame stats) minus 171's camera
//     groups and triangles must equal 169's casters (169 draws the same sun, seed 1337);
//   - the camera pass: 175's kept objects, groups and triangles must equal 171's (the same cache logic, shaded).
// Prints the mismatching frames (none expected) and the checkpoint frames 0, 100, 200, 300.
//
// Not in the CMake build (step 6 has no test target; the owner's CMake is not edited by the feature workers). Build it by
// hand against nosp_core.lib, the same libraries as nosp_app (see the step-6 report).
#include "nosp/features/Combined175.hpp"
#include "nosp/features/PlainPipeline.hpp"
#include "nosp/features/SceneFeature.hpp"
#include "nosp/render/gl/GlApi.hpp"
#include "nosp/scene/WinnerScene.hpp"

#include "raylib.h"

#include <cstdio>
#include <cstdlib>
#include <memory>
#include <string>
#include <vector>

int main(int argc, char** argv) {
    const std::string sceneName = argc > 1 ? argv[1] : "S40";
    const std::string pathName = argc > 2 ? argv[2] : "mix_1";
    const int last = argc > 3 ? std::atoi(argv[3]) : 300;

    SetConfigFlags(FLAG_WINDOW_HIDDEN);
    InitWindow(64, 64, "175 same answers");
    std::string error;
    if (!nosp::render::gl::Load(error)) {
        std::fprintf(stderr, "gl: %s\n", error.c_str());
        return 1;
    }
    std::vector<nosp::scene::PathFrame> path;
    if (!nosp::scene::ReadCameraPath(nosp::scene::CameraPathFilePath(sceneName, pathName), path, error)) {
        std::fprintf(stderr, "%s\n", error.c_str());
        return 1;
    }
    nosp::scene::WinnerScene scene;
    if (!nosp::scene::LoadWinnerScene(sceneName, scene, error)) {
        std::fprintf(stderr, "scene %s: %s\n", sceneName.c_str(), error.c_str());
        return 1;
    }
    auto f169 = nosp::features::MakeFeature("169");
    auto f171 = nosp::features::MakeFeature("171");
    auto f175 = nosp::features::MakeFeature("175");
    for (nosp::features::SceneFeature* f : { f169.get(), f171.get(), f175.get() }) {
        if (!f->Load(scene, error, nullptr)) {
            std::fprintf(stderr, "%s: %s\n", f->Title(), error.c_str());
            return 1;
        }
    }

    int mismatches = 0;
    const float aspect = 1.0f; // the winner's 1024 x 1024 camera target
    for (int frame = 0; frame <= last && frame < static_cast<int>(path.size()); ++frame) {
        const Camera3D camera = nosp::features::PlainPipeline::PathCamera(path[frame]);
        for (nosp::features::SceneFeature* f : { f169.get(), f171.get(), f175.get() }) {
            f->Decide(camera, aspect);
            f->Submit();
        }
        const auto& s169 = f169->Stats();
        const auto& s171 = f171->Stats();
        nosp::features::CombinedParts175 p;
        if (!nosp::features::CombinedPartsOf(*f175, p)) {
            std::fprintf(stderr, "feature 175 has no parts\n");
            return 1;
        }
        const bool sunSame = p.sunGroups == s169.groupsDrawn && p.sunTriangles == s169.trianglesDrawn;
        const bool camSame = p.camKept == s171.objectsKept && p.camGroups == s171.groupsDrawn &&
                             p.camTriangles == s171.trianglesDrawn;
        if (!sunSame || !camSame) ++mismatches;
        if (frame % 100 == 0 || !sunSame || !camSame) {
            std::printf("frame %d: sun 175 %zu groups %llu tris, 169 %zu groups %llu tris | camera 175 kept %zu groups %llu "
                        "tris %llu, 171 kept %zu groups %zu tris %llu | sun %s camera %s\n",
                        frame, p.sunGroups, static_cast<unsigned long long>(p.sunTriangles), s169.groupsDrawn,
                        static_cast<unsigned long long>(s169.trianglesDrawn), p.camKept,
                        static_cast<unsigned long long>(p.camGroups), static_cast<unsigned long long>(p.camTriangles),
                        s171.objectsKept, s171.groupsDrawn, static_cast<unsigned long long>(s171.trianglesDrawn),
                        sunSame ? "SAME" : "DIFF", camSame ? "SAME" : "DIFF");
        }
    }
    std::printf("same answers: %d frames compared, %d with a difference\n",
                last + 1 < static_cast<int>(path.size()) ? last + 1 : static_cast<int>(path.size()), mismatches);

    f175->Unload();
    f171->Unload();
    f169->Unload();
    CloseWindow();
    return mismatches == 0 ? 0 : 2;
}
