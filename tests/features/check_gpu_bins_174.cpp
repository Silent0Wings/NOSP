// Same-answers check of winner 174 (arm t147_gpu), CPU only: per frame the kept set, the keys, the entries of the kept rows,
// and per kept object and group the index counts the pass draws (the winner's shader rule, float32) against winner 147's host
// bin test (BuildBinRanges), see GpuBins174.hpp. Not in CMake (a target needs CMakeLists.txt, which this step does not edit).
// Build by hand against nosp_core.lib like check_stored_table_168.cpp; run from the repository root: check S40 mix_1.
#include "nosp/features/GpuBins174.hpp"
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
    GpuBinTables174 tables;
    if (!BuildGpuBinTables174(sc, set, tables, error)) {
        std::printf("BIN TABLE BUILD FAILED: %s\n", error.c_str());
        return 4;
    }
    std::printf("bin tables: %zu bins, %zu row entries, %zu binned indices, worst commands %zu (limit %u)\n", tables.bins,
                tables.entries.size(), tables.binIndices.size(), tables.WorstCommands(sc.file.objects),
                kGpuBinsDispatchLimit174);
    std::vector<scene::PathFrame> path;
    if (!scene::ReadCameraPath(scene::CameraPathFilePath(sceneName, pathName), path, error)) {
        std::printf("PATH FAILED: %s\n", error.c_str());
        return 5;
    }
    const std::vector<std::size_t> frames = { 0, 100, 200, 300 };
    std::string report;
    const bool ok = CheckGpuBinAnswers174(sc, set, tables, path, frames, report);
    std::printf("%s", report.c_str());
    std::printf("SAME ANSWERS 174 %s %s: %s\n", sceneName.c_str(), pathName.c_str(), ok ? "OK" : "DIFFERENT");
    return ok ? 0 : 1;
}
