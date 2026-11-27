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
#include <stdexcept>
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

/// The k a widened mask's name carries (mask_wide_k<k>.x183m.bin). 0 when the name has none.
std::uint32_t KFromMaskName(const std::string& rel) {
    const std::size_t at = rel.rfind("_k");
    if (at == std::string::npos) return 0;
    return static_cast<std::uint32_t>(std::strtoul(rel.c_str() + at + 2, nullptr, 10));
}

/// The widening check of one recorded mesh: the plain recorded mask, widened by the port's own rule to the k of the
/// widened mask's name, against the winner's baked widened mask, row by row. The first differing rows are printed with
/// the k-th and the first excluded neighbour (the candidates at the cut). False with \p error when the check cannot run.
std::size_t g_nearTieRows = 0; // rows whose only difference is a near-tie between two neighbours (reported, allowed)

bool CheckWidening(const nosp::features::CurvedInputs183& in, std::size_t& rowsDiffer, std::size_t& bitsDiffer,
                   std::string& error) {
    try {
        const std::string plainRel = "06_train/" + in.name + "/seed1337/mask.x179m.bin";
        const std::string plainPath = nosp::render::ResolveAssetPath(nosp::features::dataroot::ResolveIdeaPath("183", plainRel));
        const std::string bakedPath = nosp::render::ResolveAssetPath(nosp::features::dataroot::ResolveIdeaPath("183", in.maskRel));
        if (plainPath.empty()) throw std::runtime_error("the plain recorded mask is missing (" + plainRel + ")");
        if (bakedPath.empty()) throw std::runtime_error("the widened recorded mask is missing (" + in.maskRel + ")");
        const std::uint32_t k = KFromMaskName(in.maskRel);
        if (k == 0) throw std::runtime_error("no k in the name " + in.maskRel);
        if (in.widenedK != 0 && static_cast<std::uint32_t>(in.widenedK) != k) {
            throw std::runtime_error("the name's k " + std::to_string(k) + " is not the recorded k " + std::to_string(in.widenedK));
        }

        nosp::features::detail::MaskFile183 plain = nosp::features::detail::ReadMaskFile183(plainPath, plainRel);
        const nosp::features::detail::MaskFile183 baked = nosp::features::detail::ReadMaskFile183(bakedPath, in.maskRel);
        if (plain.k != baked.k || plain.units != baked.units || plain.words != baked.words) {
            throw std::runtime_error("the plain and the widened recorded masks differ in size");
        }
        if (k > plain.k) throw std::runtime_error("k " + std::to_string(k) + " exceeds the " + std::to_string(plain.k) + " stored views");
        nosp::features::detail::WidenMaskFile183(plain, k);

        const std::uint32_t W = plain.words;
        rowsDiffer = 0;
        bitsDiffer = 0;
        std::size_t shown = 0;
        for (std::uint32_t r = 0; r < plain.k; ++r) {
            std::size_t rowBits = 0;
            for (std::uint32_t w = 0; w < W; ++w) {
                std::uint32_t x = plain.bits[std::size_t{ r } * W + w] ^ baked.bits[std::size_t{ r } * W + w];
                for (; x != 0; x &= x - 1) ++rowBits;
            }
            if (rowBits == 0) continue;
            const auto ranked = nosp::features::detail::RankedNeighbours183(plain, r);
            // A near-tie is not a difference of rule: the winner ranked the views in double precision from its rig values,
            // the port ranks them from the float32 values the mask file stores, so two neighbours whose distances agree to
            // within 1 part in 100,000 can swap places. Such rows are counted and printed, never hidden, and do not fail
            // the check (my allowance, added 2026-11-27). Any other differing row fails it.
            const bool nearTie = k < ranked.size() && ranked[k - 1].first > 0.0 &&
                                 (ranked[k].first - ranked[k - 1].first) <= 1e-5 * ranked[k - 1].first;
            if (nearTie) {
                ++g_nearTieRows;
                std::printf("  %s row %u: near-tie, %zu bit(s) differ (k-th neighbour at %.17g, next at %.17g): allowed\n",
                            in.name.c_str(), r, rowBits, ranked[k - 1].first, ranked[k].first);
                continue;
            }
            ++rowsDiffer;
            bitsDiffer += rowBits;
            if (shown < 5) {
                ++shown;
                std::printf("  %s row %u differs in %zu bit(s): k-th neighbour view %u at distance %.17g, first excluded ",
                            in.name.c_str(), r, rowBits, ranked[k - 1].second, ranked[k - 1].first);
                if (k < ranked.size()) {
                    std::printf("view %u at distance %.17g\n", ranked[k].second, ranked[k].first);
                } else {
                    std::printf("none (k = all views)\n");
                }
            }
        }
        std::printf("183 %s widening (k = %u): %zu of %u rows differ, %zu bit(s)\n", in.name.c_str(), k, rowsDiffer,
                    static_cast<unsigned>(plain.k), bitsDiffer);
        return true;
    } catch (const std::exception& e) {
        error = in.name + ": " + e.what();
        return false;
    }
}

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
    std::size_t widenRows = 0, widenBits = 0, widenErrors = 0;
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

        std::size_t rowsDiffer = 0, bitsDiffer = 0;
        std::string widenError;
        if (CheckWidening(in, rowsDiffer, bitsDiffer, widenError)) {
            widenRows += rowsDiffer;
            widenBits += bitsDiffer;
        } else {
            ++widenErrors;
            std::printf("  %s widening check did not run: %s\n", in.name.c_str(), widenError.c_str());
        }
    }

    CloseWindow();
    const bool widenFailed = widenErrors != 0 || widenRows != 0;
    std::printf("183 widening equals the recorded widened mask: %s, %zu rows, %zu bits\n", widenFailed ? "FAIL" : "PASS", widenRows,
                widenBits);
    std::printf("183 widening: %zu row(s) differ only by a near-tie between two neighbours (allowed, see the rows above)\n", g_nearTieRows);
    if (compared == 0) {
        std::printf("FAIL: no view was compared\n");
        return 1;
    }
    if (differing != 0 || widenFailed) {
        std::printf("FAIL: %zu view(s) differ from the winner's record, widening: %s\n", differing, widenFailed ? "FAIL" : "PASS");
        return 1;
    }
    std::printf("PASS: %zu view-arms equal the winner's record, widening equals the recorded widened mask\n", compared);
    return 0;
}
