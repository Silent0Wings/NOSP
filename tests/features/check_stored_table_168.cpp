// Same-answers check of winner 168 (table arm t145), CPU only: the table reader and keys against winner 168's own
// table check outputs (seed 1337), and per frame the kept set, keys, row runs and drawn groups of the feature against an
// independent reference. Not in CMake yet (a target needs CMakeLists.txt, which this step does not edit). Build by hand
// against nosp_core.lib (see plan_app_runnable_winners.md step 3); run from the repository root: check S40 mix_1.
#include "nosp/features/StoredTable168Io.hpp"
#include "nosp/scene/WinnerScene.hpp"

#include <cstdio>
#include <string>
#include <vector>

using namespace nosp;
using namespace nosp::features;

int main(int argc, char** argv) {
    const std::string sceneName = argc > 1 ? argv[1] : "S40";
    const std::string pathName = argc > 2 ? argv[2] : "mix_1";
    std::string error;
    scene::WinnerScene sc;
    if (!scene::LoadWinnerScene(sceneName, sc, error)) {
        std::printf("LOAD FAILED: %s\n", error.c_str());
        return 2;
    }
    std::printf("scene %s: %zu objects, %zu meshes, load %.1f ms\n", sceneName.c_str(), sc.file.objects.size(),
                sc.meshes.size(), sc.loadMs);
    StoredTableSet168 set;
    if (!LoadStoredTableSet168(sc, kStoredMeshTable168, set, error)) {
        std::printf("TABLE LOAD FAILED: %s\n", error.c_str());
        return 3;
    }
    std::string report;
    const bool tablesOk = CheckStoredTablesAgainstWinner168(set, report);
    std::printf("%s [%s]\n", report.c_str(), tablesOk ? "OK" : "DIFFERENT");
    std::vector<scene::PathFrame> path;
    if (!scene::ReadCameraPath(scene::CameraPathFilePath(sceneName, pathName), path, error)) {
        std::printf("PATH FAILED: %s\n", error.c_str());
        return 4;
    }
    const std::vector<std::size_t> frames = { 0, 100, 200, 300 };
    const bool answersOk = CheckStoredAnswers168(sc, set, path, frames, report);
    std::printf("%s", report.c_str());
    std::printf("SAME ANSWERS %s %s: %s\n", sceneName.c_str(), pathName.c_str(), answersOk ? "OK" : "DIFFERENT");
    return (tablesOk && answersOk) ? 0 : 1;
}
