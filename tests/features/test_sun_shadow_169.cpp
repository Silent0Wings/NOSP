// Same-answers check of winner 169's sun pass (plan_app_runnable_winners.md, step 5). Not in CMake yet (the owner's
// CMake is not edited by the feature workers): build it by hand against nosp_core, as the step-5 report describes.
//
//   test_sun_shadow_169 <S10|S40|S160> <azimuth deg> <elevation deg> <out.txt>
//
// For every object of the scene, in order, one line: "<object> <mesh> <cell> <groups> <g1> <g2> ...": the object's
// octahedral cell for the sun (towards the sun, in the object's frame) and the groups its row draws, decoded from the
// same draw commands the GPU reads. The reference is written by an independent script from the winner's own files
// (the .sun.bin rows and the scene file), and the two files are compared line by line.
//
// No GL: the rows are built on the CPU (BuildSunRows) and the commands decoded (DecodeCasterGroups).
#include "nosp/features/SunShadow169.hpp"
#include "nosp/scene/WinnerScene.hpp"

#include <cstdio>
#include <cstdlib>
#include <string>
#include <vector>

int main(int argc, char** argv) {
    if (argc != 5) {
        std::fprintf(stderr, "usage: %s <S10|S40|S160> <azimuth deg> <elevation deg> <out.txt>\n", argv[0]);
        return 2;
    }
    namespace sun = nosp::features::sun169;
    nosp::scene::WinnerScene scene;
    std::string error;
    if (!nosp::scene::LoadWinnerScene(argv[1], scene, error)) {
        std::fprintf(stderr, "scene %s: %s\n", argv[1], error.c_str());
        return 3;
    }
    sun::SunRowSet rows;
    if (!sun::BuildSunRows(scene, rows, error, nullptr)) {
        std::fprintf(stderr, "sun rows: %s\n", error.c_str());
        return 3;
    }
    const Vector3 towardsSun = sun::SunDirAt(std::strtod(argv[2], nullptr), std::strtod(argv[3], nullptr));
    std::vector<std::uint32_t> cells(scene.file.objects.size());
    for (std::size_t k = 0; k < cells.size(); ++k) {
        const sun::Mat4 model = sun::ToMat4(scene.file.objects[k].model);
        cells[k] = static_cast<std::uint32_t>(sun::OctaCell(sun::ObjectDirOf(model, towardsSun)));
    }
    std::vector<std::vector<std::uint32_t>> perObject;
    if (!sun::DecodeCasterGroups(rows, scene, cells, perObject, error)) {
        std::fprintf(stderr, "decode: %s\n", error.c_str());
        return 4;
    }
    std::FILE* out = std::fopen(argv[4], "w");
    if (out == nullptr) {
        std::fprintf(stderr, "cannot write %s\n", argv[4]);
        return 1;
    }
    std::size_t casting = 0, groups = 0;
    for (std::size_t k = 0; k < cells.size(); ++k) {
        std::fprintf(out, "%zu %u %u %zu", k, scene.file.objects[k].mesh, cells[k], perObject[k].size());
        for (const std::uint32_t g : perObject[k]) std::fprintf(out, " %u", g);
        std::fprintf(out, "\n");
        casting += perObject[k].empty() ? 0 : 1;
        groups += perObject[k].size();
    }
    std::fclose(out);
    std::printf("objects %zu casting %zu caster groups %zu (sun %.4f,%.4f,%.4f)\n", cells.size(), casting, groups,
                towardsSun.x, towardsSun.y, towardsSun.z);
    return 0;
}
