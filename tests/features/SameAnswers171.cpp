// Same-answers check of winner 171's cache (plan_app_runnable_winners.md, step 4; brief: frames run in order from 0).
// For S40 mix_1 and each checkpoint k, the cache is run on frames 0..k-1 from empty caches (aspect 1, as the winner's
// 1024 x 1024 target), and the per-frame means are printed in the winner's stats format: kept objects, objects drawn,
// parts (groups), triangles and network runs. They are compared with the tracked reference
// tests/features/data/ref_171_s40_mix1.txt (path overridable with the environment variable NOSP_REF_171): one row per
// checkpoint, holding the winner's onion4 means as its stats file prints them. Any difference beyond 1e-6 relative
// (plus the reference's own printing rounding: half a unit of its 6th significant digit) fails with exit 1.
//
//   SameAnswers171 [S40 [mix_1 [checkpoint ...]]]     (default: checkpoint 32, the reference's frame count)
#include "nosp/features/PlainPipeline.hpp"
#include "nosp/features/VisibilityCache171.hpp"
#include "nosp/render/gl/GlApi.hpp"
#include "nosp/scene/WinnerScene.hpp"

#include "raylib.h"

#include <cmath>
#include <cstdint>
#include <cstdlib>
#include <cstdio>
#include <fstream>
#include <iostream>
#include <map>
#include <sstream>
#include <string>
#include <vector>

namespace {

constexpr const char* kDefaultReference171 = "tests/features/data/ref_171_s40_mix1.txt";
constexpr const char* kKeys[] = { "kept", "drawn", "parts", "tris", "runs" };

/// One checkpoint's means, as computed here or read from the reference.
struct Means {
    int frames = 0;
    double kept = 0.0, drawn = 0.0, parts = 0.0, tris = 0.0, runs = 0.0;
};

/// The reference rows: "frames <k> kept <v> drawn <v> parts <v> tris <v> runs <v>" ('#' lines are comments).
bool ReadReference(const std::string& path, std::vector<Means>& rows, std::string& error) {
    std::ifstream in(path);
    if (!in) {
        error = "cannot read reference " + path;
        return false;
    }
    std::string line;
    while (std::getline(in, line)) {
        if (line.empty() || line[0] == '#') continue;
        std::istringstream fields(line);
        std::map<std::string, double> values;
        std::string key;
        double value = 0.0;
        while (fields >> key) {
            if (!(fields >> value)) {
                error = "malformed reference row: " + line;
                return false;
            }
            values[key] = value;
        }
        Means m;
        m.frames = static_cast<int>(values["frames"]);
        m.kept = values["kept"];
        m.drawn = values["drawn"];
        m.parts = values["parts"];
        m.tris = values["tris"];
        m.runs = values["runs"];
        for (const char* k : kKeys) {
            if (values.count(k) == 0) {
                error = std::string("reference row without '") + k + "': " + line;
                return false;
            }
        }
        rows.push_back(m);
    }
    if (rows.empty()) {
        error = "reference has no rows: " + path;
        return false;
    }
    return true;
}

/// True when \p got matches \p want: 1e-6 relative, plus half a unit of the reference's 6th significant digit (the
/// winner's stats file prints six significant digits, so its own rounding is not a difference).
bool SameValue(double got, double want) {
    double tolerance = 1.0e-6;
    if (want != 0.0) {
        tolerance = 1.0e-6 * std::fabs(want) + 0.5 * std::pow(10.0, std::floor(std::log10(std::fabs(want))) - 5.0);
    }
    return std::fabs(got - want) <= tolerance;
}

} // namespace

int main(int argc, char** argv) {
    const std::string sceneName = argc > 1 ? argv[1] : "S40";
    const std::string pathName = argc > 2 ? argv[2] : "mix_1";
    std::vector<int> checkpoints;
    for (int i = 3; i < argc; ++i) checkpoints.push_back(std::atoi(argv[i]));
    if (checkpoints.empty()) checkpoints = { 32 };

    const char* refEnv = std::getenv("NOSP_REF_171");
    const std::string refPath = refEnv != nullptr ? refEnv : kDefaultReference171;
    std::vector<Means> reference;
    std::string error;
    if (!ReadReference(refPath, reference, error)) {
        std::fprintf(stderr, "%s\n", error.c_str());
        return 1;
    }

    SetConfigFlags(FLAG_WINDOW_HIDDEN);
    InitWindow(64, 64, "171 same answers");
    if (!nosp::render::gl::Load(error)) {
        std::fprintf(stderr, "gl: %s\n", error.c_str());
        CloseWindow();
        return 1;
    }
    std::vector<nosp::scene::PathFrame> path;
    if (!nosp::scene::ReadCameraPath(nosp::scene::CameraPathFilePath(sceneName, pathName), path, error)) {
        std::fprintf(stderr, "%s\n", error.c_str());
        CloseWindow();
        return 1;
    }
    nosp::scene::WinnerScene scene;
    if (!nosp::scene::LoadWinnerScene(sceneName, scene, error)) {
        std::fprintf(stderr, "scene: %s\n", error.c_str());
        CloseWindow();
        return 1;
    }
    nosp::features::VisibilityCache171 cache;
    if (!cache.Load(scene, error, nullptr)) {
        std::fprintf(stderr, "cache: %s\n", error.c_str());
        CloseWindow();
        return 1;
    }
    std::cout << "scene " << sceneName << " path " << pathName << " objects " << cache.ObjectCount() << "\n";
    std::size_t differing = 0;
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
        const Means got = { frames, static_cast<double>(kept) / n, static_cast<double>(drawn) / n,
                            static_cast<double>(parts) / n, static_cast<double>(tris) / n,
                            static_cast<double>(misses) / n };
        // The winner's stats file prints each mean with the default stream precision; the same here.
        std::cout << "frames " << frames << " kept " << got.kept << " drawn " << got.drawn << " parts " << got.parts
                  << " tris " << got.tris << " runs " << got.runs << "\n";
        std::cout << "  totals kept " << kept << " drawn " << drawn << " parts " << parts << " tris " << tris << " runs "
                  << misses << "\n";

        const Means* want = nullptr;
        for (const Means& r : reference) {
            if (r.frames == frames) want = &r;
        }
        if (want == nullptr) {
            std::printf("frames %d: no reference row in %s\n", frames, refPath.c_str());
            ++differing;
            continue;
        }
        const struct {
            const char* name;
            double got, want;
        } pairs[] = { { "kept", got.kept, want->kept }, { "drawn", got.drawn, want->drawn },
                      { "parts", got.parts, want->parts }, { "tris", got.tris, want->tris },
                      { "runs", got.runs, want->runs } };
        for (const auto& p : pairs) {
            if (!SameValue(p.got, p.want)) {
                ++differing;
                std::printf("frames %d %s differs: %.9g (reference %.9g)\n", frames, p.name, p.got, p.want);
            }
        }
    }
    cache.Unload();
    CloseWindow();
    if (differing != 0) {
        std::printf("FAIL: %zu value(s) differ from %s\n", differing, refPath.c_str());
        return 1;
    }
    std::printf("PASS: %zu checkpoint(s) match %s\n", checkpoints.size(), refPath.c_str());
    return 0;
}
