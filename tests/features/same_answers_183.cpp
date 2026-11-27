// Same-answers check of idea 183's port (plan_app_ports_180_183_205_212.md, section 2). For each recorded mesh (dragon_res1
// and armadillo, seed 1337) and the two arms the winner's stats file counts (`field`, the gated arm, and `stored_mask_wide`,
// the widened stored mask), each held-out view's 64-frame path is decided from a cleared zone cache, frame after frame,
// as the winner's stats pass did (its MakePath, its Init per arm and view). Per view the decisions are compared with the
// winner's own record, winning_ideas/_output/183_curved_occlusion_statues/full/timing/<mesh>_seed1337_stats.csv:
// the rescorings, the fallback frames, and the triangles drawn over the sampled frames (every 16th frame, the record's
// stats_stride). The units are drawn by the GPU pass, read back exactly (checks only), so the comparison is of the
// GPU's own answers. Exit 0 when every view equals the record; 1 otherwise (each difference is printed).
//
//   SameAnswers183 [dragon_res1] [armadillo]     (default: both)
#include "nosp/features/CurvedField179.hpp"
#include "nosp/features/DataRoot.hpp"
#include "nosp/features/PlainPipeline.hpp"
#include "nosp/render/MeshAsset.hpp"
#include "nosp/render/gl/GlApi.hpp"

#include "raylib.h"

#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <fstream>
#include <map>
#include <sstream>
#include <string>
#include <utility>
#include <vector>

namespace {

constexpr int kStride = 16;   ///< the record's sampled frames: every 16th of the 64 (configs/field.yaml stats_stride)
constexpr std::uint64_t kSampledFrames = 4; ///< 64 frames / kStride: the record's sampled_frames per view and arm

/// One record row: a view's arm over its path.
struct RecordRow {
    std::uint64_t frames = 0, rescorings = 0, fallbacks = 0, sampled = 0, triangles = 0;
};

/// The record's rows keyed by (view, arm name). Header and '#' lines are skipped.
bool ReadRecord(const std::string& path, std::map<std::pair<int, std::string>, RecordRow>& rows, std::string& error) {
    std::ifstream in(path);
    if (!in) {
        error = "cannot read the record " + path;
        return false;
    }
    std::string line;
    while (std::getline(in, line)) {
        if (line.empty() || line[0] == '#' || line[0] == 'v') continue;
        std::vector<std::string> c;
        std::istringstream fields(line);
        std::string item;
        while (std::getline(fields, item, ',')) c.push_back(item);
        if (c.size() < 7) {
            error = "malformed record line: " + line;
            return false;
        }
        RecordRow r;
        r.frames = std::strtoull(c[2].c_str(), nullptr, 10);
        r.rescorings = std::strtoull(c[3].c_str(), nullptr, 10);
        r.fallbacks = std::strtoull(c[4].c_str(), nullptr, 10);
        r.sampled = std::strtoull(c[5].c_str(), nullptr, 10);
        r.triangles = std::strtoull(c[6].c_str(), nullptr, 10);
        if (r.sampled != kSampledFrames) {
            error = "the record's sampled frames are " + std::to_string(r.sampled) + ", not " + std::to_string(kSampledFrames) +
                    " (64 frames every 16th): " + line;
            return false;
        }
        rows[{ std::atoi(c[0].c_str()), c[1] }] = r;
    }
    if (rows.empty()) {
        error = "the record has no rows: " + path;
        return false;
    }
    return true;
}

/// The arm of the port that a record arm name stands for (the winner's stats names).
struct ArmCase {
    nosp::features::CurvedArm183 arm;
    const char* recordName;
};

} // namespace

int main(int argc, char** argv) {
    std::vector<std::string> only;
    for (int i = 1; i < argc; ++i) only.emplace_back(argv[i]);

    SetConfigFlags(FLAG_WINDOW_HIDDEN);
    InitWindow(64, 64, "183 same answers");
    std::string error;
    if (!nosp::render::gl::Load(error)) {
        std::fprintf(stderr, "gl: %s\n", error.c_str());
        CloseWindow();
        return 1;
    }

    const ArmCase arms[] = {
        { nosp::features::CurvedArm183::Field, "field" },
        { nosp::features::CurvedArm183::WidenedMask, "stored_mask_wide" },
    };
    std::size_t differing = 0, compared = 0;
    for (const nosp::features::CurvedInputs183& in : nosp::features::CurvedRecordedInputs183()) {
        if (!only.empty()) {
            bool wanted = false;
            for (const std::string& name : only) wanted = wanted || name == in.name;
            if (!wanted) continue;
        }
        const std::string recordPath = nosp::render::ResolveAssetPath(nosp::features::dataroot::ResolveIdeaPath(
            "183", std::string("timing/") + in.name + "_seed1337_stats.csv"));
        std::map<std::pair<int, std::string>, RecordRow> record;
        if (recordPath.empty() || !ReadRecord(recordPath, record, error)) {
            std::fprintf(stderr, "%s: %s\n", in.name.c_str(), recordPath.empty() ? "the record is missing" : error.c_str());
            CloseWindow();
            return 1;
        }

        nosp::features::CurvedField179 field;
        if (!field.Load(in, error, nullptr)) {
            std::fprintf(stderr, "%s: %s\n", in.name.c_str(), error.c_str());
            CloseWindow();
            return 1;
        }
        const std::vector<nosp::features::HeldView183>& views = field.Views();
        std::printf("183 %s: %zu units, %llu triangles, %zu views (field: %s; widened mask: %s)\n", in.name.c_str(),
                    static_cast<std::size_t>(field.Units()), static_cast<unsigned long long>(field.Triangles()), views.size(),
                    field.Usable(nosp::features::CurvedArm183::Field) ? "usable" : field.WhyNot(nosp::features::CurvedArm183::Field).c_str(),
                    field.Usable(nosp::features::CurvedArm183::WidenedMask)
                        ? "usable"
                        : field.WhyNot(nosp::features::CurvedArm183::WidenedMask).c_str());

        for (const ArmCase& ac : arms) {
            std::size_t armDiffering = 0;
            for (std::size_t v = 0; v < views.size(); ++v) {
                const auto found = record.find({ static_cast<int>(v), ac.recordName });
                if (found == record.end()) {
                    std::printf("  %s %s view %zu: no record row\n", in.name.c_str(), ac.recordName, v);
                    ++armDiffering;
                    continue;
                }
                const RecordRow& want = found->second;

                field.ResetZone(ac.arm);
                std::uint64_t triangles = 0;
                for (int k = 0; k < nosp::features::kCurvedPathFrames183; ++k) {
                    const Camera3D camera = nosp::features::CurvedPathCamera183(views[v], k);
                    nosp::features::CurvedDraw183 draw;
                    draw.viewProj = nosp::features::PlainPipeline::ViewProjection(camera, 1.0f);
                    draw.eye = camera.position;
                    field.Decide(ac.arm, camera.position);
                    field.DrawArm(ac.arm, draw);
                    if (k % kStride == 0) triangles += field.ReadBackExact(ac.arm).triangles;
                }
                const std::uint64_t frames = field.Frames(ac.arm);
                const std::uint64_t rescorings = field.Rescorings(ac.arm);
                const std::uint64_t fallbacks = field.Fallbacks(ac.arm);
                ++compared;
                if (frames != want.frames || rescorings != want.rescorings || fallbacks != want.fallbacks ||
                    triangles != want.triangles) {
                    ++armDiffering;
                    std::printf("  %s %s view %zu differs: frames %llu (record %llu), rescorings %llu (record %llu), "
                                "fallbacks %llu (record %llu), triangles %llu (record %llu)\n",
                                in.name.c_str(), ac.recordName, v, static_cast<unsigned long long>(frames),
                                static_cast<unsigned long long>(want.frames), static_cast<unsigned long long>(rescorings),
                                static_cast<unsigned long long>(want.rescorings), static_cast<unsigned long long>(fallbacks),
                                static_cast<unsigned long long>(want.fallbacks), static_cast<unsigned long long>(triangles),
                                static_cast<unsigned long long>(want.triangles));
                }
            }
            std::printf("183 %s %s: %zu of %zu views equal the record\n", in.name.c_str(), ac.recordName,
                        views.size() - armDiffering, views.size());
            differing += armDiffering;
        }
        field.Unload();
    }

    CloseWindow();
    if (compared == 0) {
        std::printf("FAIL: no view was compared\n");
        return 1;
    }
    if (differing != 0) {
        std::printf("FAIL: %zu view(s) differ from the winner's record\n", differing);
        return 1;
    }
    std::printf("PASS: %zu view-arms equal the winner's record\n", compared);
    return 0;
}
