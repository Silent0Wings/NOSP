// Same-answers check of winner 169's sun pass (plan_app_runnable_winners.md, step 5).
//
//   test_sun_shadow_169 <S10|S40|S160> <azimuth deg> <elevation deg> <out.txt>
//
// For every object of the scene, in order, the object's octahedral cell for the sun (towards the sun, in the object's
// frame) and the caster groups its row draws, decoded from the same draw commands the GPU reads. The decisions are
// compared with the tracked reference tests/features/data/ref_169_s40_seed1337.txt (path overridable with the
// environment variable NOSP_REF_169). Per object the reference holds: index, caster group count, and the sha256 of
// the object's caster group ids (sorted, decimal, joined by single spaces). Any difference prints the object and
// fails (exit 1). <out.txt> also gets the full per-object list, for looking at a failure.
//
// No GL: the rows are built on the CPU (BuildSunRows) and the commands decoded (DecodeCasterGroups).
#include "nosp/features/SunShadow169.hpp"
#include "nosp/scene/WinnerScene.hpp"
#include "nosp/spatial/DatasetProvenance.hpp"

#include <algorithm>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <fstream>
#include <span>
#include <sstream>
#include <string>
#include <vector>

namespace {

constexpr const char* kDefaultReference169 = "tests/features/data/ref_169_s40_seed1337.txt";

struct ReferenceRow {
    std::size_t index = 0;
    std::size_t groups = 0;
    std::string hash;
};

/// sha256 (hex) of the caster group ids: sorted, decimal, joined by single spaces (no trailing space).
std::string CasterHash(std::vector<std::uint32_t> ids) {
    std::sort(ids.begin(), ids.end());
    std::string text;
    for (std::size_t i = 0; i < ids.size(); ++i) {
        if (i != 0) text += ' ';
        text += std::to_string(ids[i]);
    }
    const auto* bytes = reinterpret_cast<const std::uint8_t*>(text.data());
    return nosp::spatial::ComputeSha256Hex(std::span<const std::uint8_t>(bytes, text.size()));
}

/// The reference's rows ('#' lines are comments). False when the file cannot be read or a row is malformed.
bool ReadReference(const std::string& path, std::vector<ReferenceRow>& rows, std::string& error) {
    std::ifstream in(path);
    if (!in) {
        error = "cannot read reference " + path;
        return false;
    }
    std::string line;
    while (std::getline(in, line)) {
        if (line.empty() || line[0] == '#') continue;
        std::istringstream fields(line);
        ReferenceRow row;
        if (!(fields >> row.index >> row.groups >> row.hash)) {
            error = "malformed reference row: " + line;
            return false;
        }
        rows.push_back(row);
    }
    if (rows.empty()) {
        error = "reference has no rows: " + path;
        return false;
    }
    return true;
}

} // namespace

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

    const char* refEnv = std::getenv("NOSP_REF_169");
    const std::string refPath = refEnv != nullptr ? refEnv : kDefaultReference169;
    std::vector<ReferenceRow> reference;
    if (!ReadReference(refPath, reference, error)) {
        std::fprintf(stderr, "%s\n", error.c_str());
        return 3;
    }
    std::size_t differing = 0;
    if (reference.size() != cells.size()) {
        std::printf("object count differs: %zu (reference %zu)\n", cells.size(), reference.size());
        ++differing;
    }
    for (std::size_t k = 0; k < cells.size() && k < reference.size(); ++k) {
        const ReferenceRow& ref = reference[k];
        const std::string hash = CasterHash(perObject[k]);
        if (ref.index != k || ref.groups != perObject[k].size() || ref.hash != hash) {
            ++differing;
            std::printf("object %zu differs: caster groups %zu (reference %zu), hash %s (reference %s)\n", k,
                        perObject[k].size(), ref.groups, hash.c_str(), ref.hash.c_str());
        }
    }
    if (differing != 0) {
        std::printf("FAIL: %zu object(s) differ from %s\n", differing, refPath.c_str());
        return 1;
    }
    std::printf("PASS: all %zu objects match %s\n", cells.size(), refPath.c_str());
    return 0;
}
