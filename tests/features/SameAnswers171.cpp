// Same-answers check of winner 171's cache (plan_app_runnable_winners.md, step 4; brief: frames run in order from 0).
// For S40 mix_1 and each checkpoint k, the cache is run on frames 0..k-1 from empty caches (aspect 1, as the winner's
// 1024 x 1024 target), and prints the per-frame means in the winner's stats format: kept objects, objects drawn,
// parts (groups), triangles and network runs. The winner's own numbers come from its --mode scene stats file for
// the same k (see the report). Not in the CMake build (step 4 has no test target); built by hand for the check.
#include "nosp/features/PlainPipeline.hpp"
#include "nosp/features/VisibilityCache171.hpp"
#include "nosp/render/gl/GlApi.hpp"
#include "nosp/scene/WinnerScene.hpp"

#include "raylib.h"

#include <cstdint>
#include <cstdlib>
#include <cstdio>
#include <iostream>
#include <string>
#include <vector>

int main(int argc, char** argv) {
    const std::string sceneName = argc > 1 ? argv[1] : "S40";
    const std::string pathName = argc > 2 ? argv[2] : "mix_1";
    std::vector<int> checkpoints;
    for (int i = 3; i < argc; ++i) checkpoints.push_back(std::atoi(argv[i]));
    if (checkpoints.empty()) checkpoints = { 1, 101, 201, 301 };

    SetConfigFlags(FLAG_WINDOW_HIDDEN);
    InitWindow(64, 64, "171 same answers");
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
        std::fprintf(stderr, "scene: %s\n", error.c_str());
        return 1;
    }
    nosp::features::VisibilityCache171 cache;
    if (!cache.Load(scene, error, nullptr)) {
        std::fprintf(stderr, "cache: %s\n", error.c_str());
        return 1;
    }
    std::cout << "scene " << sceneName << " path " << pathName << " objects " << cache.ObjectCount() << "\n";
    for (const int frames : checkpoints) {
        cache.ResetCaches();
        std::uint64_t kept = 0, drawn = 0, misses = 0, parts = 0, tris = 0;
        for (int i = 0; i < frames; ++i) {
            const Camera3D camera = nosp::features::PlainPipeline::PathCamera(path[static_cast<std::size_t>(i) % path.size()]);
            cache.Decide(camera, 1.0f);
            cache.Submit();
            for (const std::uint32_t k : cache.Kept()) {
                ++kept;
                if (cache.DecisionOf(k).miss) ++misses;
            }
            const nosp::features::VisibilityFrameCounts c = cache.ReadBack();
            drawn += c.objectsDrawn;
            parts += c.groupsDrawn;
            tris += c.trianglesDrawn;
        }
        const double n = frames;
        // The winner's stats file prints each mean with the default stream precision; the same here.
        std::cout << "frames " << frames << " kept " << static_cast<double>(kept) / n << " drawn "
                  << static_cast<double>(drawn) / n << " parts " << static_cast<double>(parts) / n << " tris "
                  << static_cast<double>(tris) / n << " runs " << static_cast<double>(misses) / n << "\n";
        std::cout << "  totals kept " << kept << " drawn " << drawn << " parts " << parts << " tris " << tris << " runs "
                  << misses << "\n";
    }
    cache.Unload();
    CloseWindow();
    return 0;
}
