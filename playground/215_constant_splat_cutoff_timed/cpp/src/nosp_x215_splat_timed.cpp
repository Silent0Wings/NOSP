// nosp_x215_splat_timed - idea 215 (constant splat cutoff, timed). The CPU tile renderer only, one thread.
//
//   nosp_x215_splat_timed --mesh OBJ --splats N --res N
//       --emit-views CSV --count N --seed S --scales a,b,c                  (fresh poses, untimed)
//   nosp_x215_splat_timed --mesh OBJ --splats N --res N --views CSV
//       --shell-median m0,m1,m2 --arm name=spec [--arm ...]                (arms: first must be none)
//       --quality-out CSV                                                   (untimed: PSNR, counters, parity)
//       --timing-out CSV --repeats R [--order-seed S]                       (timed frames)
//       --overhead-out TXT                                                  (cost of one clock read)
//       --dump-views ID[,ID...] --dump-dir DIR                              (raw float32 images, untimed)
//
// Arm spec: none (no cutoff, the baseline) | lean (no cutoff, and no per-splat near-depth call: the same image) |
// inf (the cutoff code path, nothing removed) | cut:D (the shell median minus D, clipped to [0, 1], then denormalized
// to a view depth with the view's depth interval, which the timed frame computes itself).
//
// Parity: every quality row compares the timed copy (x215::TimedRaster) with the engine's own
// nosp::render::SplatRasterizerRef::Render on the same view and arm: return value, every counter, every image float.
// The quality row's ok column is 1 only when the copy, the engine and the view's baseline render all succeeded; a
// failed render never leaves an old image to be compared (its PSNR is written as nan).
//
// Timed pass: per (view, repeat) the arms run in a seeded shuffled order (SplitMix64 from --order-seed, the view
// index and the repeat; Fisher-Yates on a buffer made before the loop). The rows are kept in memory and written after
// the last frame. A failed frame is written with ok 0 and zero times, never a wrapped difference.
//
// Exit codes: 0 done, 2 bad arguments, 3 mesh or view file cannot be read, 1 any other failure.
//
// The timed loop never allocates: TimedRaster::Init reserves every buffer before the first frame, and the row buffer
// and the order buffer are sized before the loop. The clock is read inside RenderFrame only (five reads per frame).

#include "nosp/Core.hpp"
#include "nosp/camera/OrbitRig.hpp"
#include "nosp/render/MeshAsset.hpp"
#include "nosp/render/SplatCloud.hpp"
#include "nosp/render/SplatRasterizerRef.hpp"
#include "nosp/spatial/SplatCutoffOracle.hpp"
#include "nosp/spatial/ViewAlignedSplitter.hpp"

#include "x215_raster.hpp"

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <fstream>
#include <limits>
#include <span>
#include <sstream>
#include <string>
#include <vector>

namespace {

constexpr float kFovyDeg = 45.0f;          // idea 33's field of view
constexpr float kNearFracOfRadius = 0.01f; // idea 33's near and far fractions
constexpr float kFarFracOfRadius = 100.0f;
constexpr double kPsnrCapDb = 200.0;       // nosp::render::kSplatPsnrCapDb
constexpr int kExitOk = 0;
constexpr int kExitFail = 1;
constexpr int kExitArgs = 2;
constexpr int kExitInput = 3;

struct ArmSpec {
    std::string name;
    x215::CutSpec::Kind kind = x215::CutSpec::Kind::None;
    double depthDown = 0.0; // D of cut:D
};

struct Options {
    std::string mesh;
    std::size_t splats = 0;
    int res = 0;
    std::string emitViews;
    std::size_t count = 0;
    std::uint64_t seed = 0;
    std::vector<float> scales;
    std::string views;
    std::vector<double> shellMedian;
    std::vector<ArmSpec> arms;
    std::string qualityOut;
    std::string timingOut;
    int repeats = 0;
    std::uint64_t orderSeed = 0;
    std::string overheadOut;
    std::vector<long long> dumpViews;
    std::string dumpDir;
};

struct ViewRow {
    long long viewId = 0;
    int shell = 0;
    ::Camera3D cam{};
    float zNear = 0.0f;
    float zFar = 0.0f;
};

void Usage(const char* why) {
    if (why != nullptr) {
        std::fprintf(stderr, "nosp_x215_splat_timed: %s\n", why);
    }
    std::fprintf(stderr,
                 "usage: nosp_x215_splat_timed --mesh OBJ --splats N --res N\n"
                 "         [--emit-views CSV --count N --seed S --scales a,b,c]\n"
                 "         [--views CSV --shell-median m0,m1,m2 --arm name=none|lean|inf|cut:D ...\n"
                 "          --quality-out CSV | --timing-out CSV --repeats R [--order-seed S] | --overhead-out TXT |\n"
                 "          --dump-views ID,... --dump-dir DIR]\n");
}

std::vector<std::string> Split(const std::string& text, char sep) {
    std::vector<std::string> out;
    std::string cur;
    std::istringstream in(text);
    while (std::getline(in, cur, sep)) {
        out.push_back(cur);
    }
    return out;
}

bool ParseDouble(const std::string& s, double& v) {
    char* end = nullptr;
    v = std::strtod(s.c_str(), &end);
    return end != s.c_str() && end != nullptr && *end == '\0' && std::isfinite(v);
}

bool ParseArm(const std::string& text, ArmSpec& arm) {
    const std::size_t eq = text.find('=');
    if (eq == std::string::npos || eq == 0) {
        return false;
    }
    arm.name = text.substr(0, eq);
    if (arm.name == "none") {
        return false; // reserved word: the baseline's name is the arm name, not "none"
    }
    const std::string spec = text.substr(eq + 1);
    if (spec == "none") {
        arm.kind = x215::CutSpec::Kind::None;
        return true;
    }
    if (spec == "lean") {
        arm.kind = x215::CutSpec::Kind::NoneLean;
        return true;
    }
    if (spec == "inf") {
        arm.kind = x215::CutSpec::Kind::Inf;
        return true;
    }
    if (spec.rfind("cut:", 0) == 0) {
        double d = 0.0;
        if (!ParseDouble(spec.substr(4), d) || d < 0.0) {
            return false;
        }
        arm.kind = x215::CutSpec::Kind::Scalar;
        arm.depthDown = d;
        return true;
    }
    return false;
}

bool ParseOptions(int argc, char** argv, Options& o, std::string& err) {
    for (int i = 1; i < argc; ++i) {
        const std::string a = argv[i];
        auto next = [&](std::string& dst) -> bool {
            if (i + 1 >= argc) {
                err = a + " needs a value";
                return false;
            }
            dst = argv[++i];
            return true;
        };
        std::string v;
        if (a == "--mesh") {
            if (!next(o.mesh)) return false;
        } else if (a == "--splats") {
            if (!next(v)) return false;
            o.splats = static_cast<std::size_t>(std::strtoull(v.c_str(), nullptr, 10));
        } else if (a == "--res") {
            if (!next(v)) return false;
            o.res = std::atoi(v.c_str());
        } else if (a == "--emit-views") {
            if (!next(o.emitViews)) return false;
        } else if (a == "--count") {
            if (!next(v)) return false;
            o.count = static_cast<std::size_t>(std::strtoull(v.c_str(), nullptr, 10));
        } else if (a == "--seed") {
            if (!next(v)) return false;
            o.seed = std::strtoull(v.c_str(), nullptr, 10);
        } else if (a == "--scales") {
            if (!next(v)) return false;
            for (const std::string& part : Split(v, ',')) {
                double d = 0.0;
                if (!ParseDouble(part, d) || d <= 0.0) {
                    err = "bad --scales entry '" + part + "'";
                    return false;
                }
                o.scales.push_back(static_cast<float>(d));
            }
        } else if (a == "--views") {
            if (!next(o.views)) return false;
        } else if (a == "--shell-median") {
            if (!next(v)) return false;
            for (const std::string& part : Split(v, ',')) {
                double d = 0.0;
                if (!ParseDouble(part, d)) {
                    err = "bad --shell-median entry '" + part + "'";
                    return false;
                }
                o.shellMedian.push_back(d);
            }
        } else if (a == "--arm") {
            if (!next(v)) return false;
            ArmSpec arm;
            if (!ParseArm(v, arm)) {
                err = "bad --arm '" + v + "' (name=none|lean|inf|cut:D, D >= 0)";
                return false;
            }
            o.arms.push_back(arm);
        } else if (a == "--quality-out") {
            if (!next(o.qualityOut)) return false;
        } else if (a == "--timing-out") {
            if (!next(o.timingOut)) return false;
        } else if (a == "--repeats") {
            if (!next(v)) return false;
            o.repeats = std::atoi(v.c_str());
        } else if (a == "--order-seed") {
            if (!next(v)) return false;
            o.orderSeed = std::strtoull(v.c_str(), nullptr, 10);
        } else if (a == "--overhead-out") {
            if (!next(o.overheadOut)) return false;
        } else if (a == "--dump-views") {
            if (!next(v)) return false;
            for (const std::string& part : Split(v, ',')) {
                o.dumpViews.push_back(std::atoll(part.c_str()));
            }
        } else if (a == "--dump-dir") {
            if (!next(o.dumpDir)) return false;
        } else {
            err = "unknown argument " + a;
            return false;
        }
    }
    return true;
}

// Argument rules that need the whole command line (returns the reason, or an empty string when valid).
std::string CheckOptions(const Options& o) {
    if (o.mesh.empty()) return "--mesh is required";
    if (o.splats == 0) return "--splats must be a positive number";
    if (o.res <= 0 || o.res > 4096) return "--res must be 1 to 4096";
    const bool emit = !o.emitViews.empty();
    const bool work = !o.qualityOut.empty() || !o.timingOut.empty() || !o.overheadOut.empty() || !o.dumpViews.empty();
    if (!emit && !work) return "nothing to do: give --emit-views or an output option";
    if (emit) {
        if (o.count == 0) return "--count must be a positive number";
        if (o.scales.empty()) return "--scales is required with --emit-views";
    }
    if (work) {
        if (o.views.empty()) return "--views is required for the quality, timing, overhead and dump outputs";
        if (o.arms.empty()) return "at least one --arm is required";
        if (o.arms.front().kind != x215::CutSpec::Kind::None) return "the first --arm must be name=none (the baseline)";
        for (std::size_t i = 0; i < o.arms.size(); ++i) {
            for (std::size_t j = i + 1; j < o.arms.size(); ++j) {
                if (o.arms[i].name == o.arms[j].name) return "arm names must be unique";
            }
        }
        bool anyCut = false;
        for (const ArmSpec& a : o.arms) anyCut = anyCut || a.kind == x215::CutSpec::Kind::Scalar;
        if (anyCut && o.shellMedian.empty()) return "--shell-median is required for cut arms";
    }
    if (!o.timingOut.empty() && o.repeats <= 0) return "--repeats must be a positive number with --timing-out";
    if (!o.dumpViews.empty() && o.dumpDir.empty()) return "--dump-dir is required with --dump-views";
    return "";
}

// The fresh-pose and the old-pose files share one layout: view_id, shell, pos_x..z, tgt_x..z, up_x..z.
bool ReadViews(const std::string& path, std::vector<ViewRow>& rows, std::string& err) {
    std::ifstream in(path);
    if (!in) {
        err = "cannot open " + path;
        return false;
    }
    std::string line;
    if (!std::getline(in, line)) {
        err = "empty views file";
        return false;
    }
    const std::vector<std::string> head = Split(line, ',');
    auto col = [&](const std::string& name) -> int {
        for (std::size_t i = 0; i < head.size(); ++i) {
            if (head[i] == name) return static_cast<int>(i);
        }
        return -1;
    };
    const char* need[] = { "view_id", "shell", "pos_x", "pos_y", "pos_z", "tgt_x", "tgt_y", "tgt_z",
                           "up_x", "up_y", "up_z" };
    int idx[11] = {};
    for (int k = 0; k < 11; ++k) {
        idx[k] = col(need[k]);
        if (idx[k] < 0) {
            err = std::string("views file lacks column ") + need[k];
            return false;
        }
    }
    while (std::getline(in, line)) {
        if (line.empty()) continue;
        const std::vector<std::string> f = Split(line, ',');
        auto num = [&](int k) -> double {
            double v = 0.0;
            if (static_cast<std::size_t>(idx[k]) >= f.size() || !ParseDouble(f[static_cast<std::size_t>(idx[k])], v)) {
                return std::numeric_limits<double>::quiet_NaN();
            }
            return v;
        };
        ViewRow r;
        r.viewId = static_cast<long long>(num(0));
        r.shell = static_cast<int>(num(1));
        r.cam.position = ::Vector3{ static_cast<float>(num(2)), static_cast<float>(num(3)), static_cast<float>(num(4)) };
        r.cam.target = ::Vector3{ static_cast<float>(num(5)), static_cast<float>(num(6)), static_cast<float>(num(7)) };
        r.cam.up = ::Vector3{ static_cast<float>(num(8)), static_cast<float>(num(9)), static_cast<float>(num(10)) };
        r.cam.fovy = kFovyDeg;
        if (!std::isfinite(num(2)) || !std::isfinite(num(5)) || !std::isfinite(num(8)) || r.shell < 0) {
            err = "bad pose row for view " + std::to_string(r.viewId);
            return false;
        }
        rows.push_back(r);
    }
    return !rows.empty();
}

// The cutoff of one arm on one view, as the timed copy receives it (the copy computes the depth interval itself).
x215::CutSpec CutFor(const ArmSpec& arm, const ViewRow& v, const Options& o) {
    x215::CutSpec c;
    c.kind = arm.kind;
    if (arm.kind == x215::CutSpec::Kind::Scalar) {
        const double median = o.shellMedian[static_cast<std::size_t>(v.shell)];
        c.t = static_cast<float>(std::clamp(median - arm.depthDown, 0.0, 1.0));
    }
    return c;
}

// The same cutoff for the engine's renderer (untimed), from the view's depth interval computed outside the frame.
nosp::render::DepthCutoff EngineCutoff(const x215::CutSpec& c, const ViewRow& v) {
    switch (c.kind) {
    case x215::CutSpec::Kind::None:
    case x215::CutSpec::Kind::NoneLean:
        return nosp::render::DepthCutoff::MakeNone();
    case x215::CutSpec::Kind::Inf:
        return nosp::render::DepthCutoff::MakeScalar(std::numeric_limits<float>::infinity());
    case x215::CutSpec::Kind::Scalar:
        break;
    }
    return nosp::render::DepthCutoff::MakeScalar(nosp::spatial::DenormalizeCutoff(c.t, v.zNear, v.zFar));
}

float CutZ(const x215::CutSpec& c, const ViewRow& v) {
    if (c.kind != x215::CutSpec::Kind::Scalar) return std::numeric_limits<float>::infinity();
    return nosp::spatial::DenormalizeCutoff(c.t, v.zNear, v.zFar);
}

// One timed frame, kept in memory until the loop ends.
struct TimingRow {
    long long viewId = 0;
    int shell = 0;
    int repeat = 0;
    std::uint32_t arm = 0;
    std::uint32_t orderPos = 0;
    std::uint64_t totalNs = 0, frustumNs = 0, emitNs = 0, sortNs = 0, blendNs = 0;
    std::uint64_t tileKeys = 0;
    bool ok = false;
};

// SplitMix64: a small fixed generator for the arm order (no library state, no allocation).
std::uint64_t SplitMix64(std::uint64_t& state) noexcept {
    state += 0x9E3779B97F4A7C15ull;
    std::uint64_t z = state;
    z = (z ^ (z >> 30)) * 0xBF58476D1CE4E5B9ull;
    z = (z ^ (z >> 27)) * 0x94D049BB133111EBull;
    return z ^ (z >> 31);
}

// The arm order of one (view, repeat): a Fisher-Yates shuffle of 0..n-1, seeded by the run seed, the view index and
// the repeat, so a rerun gives the same order. Writes into a buffer the caller sized before the loop.
void ShuffleArmOrder(std::vector<std::uint32_t>& order, std::uint64_t seed, std::size_t viewIndex, int repeat) noexcept {
    const std::size_t n = order.size();
    for (std::size_t i = 0; i < n; ++i) {
        order[i] = static_cast<std::uint32_t>(i);
    }
    std::uint64_t state = seed ^ (0xD1B54A32D192ED03ull * (static_cast<std::uint64_t>(viewIndex) + 1ull)) ^
                          (0x8CB92BA72F3D8DD7ull * (static_cast<std::uint64_t>(repeat) + 1ull));
    for (std::size_t i = n; i > 1; --i) {
        const std::size_t j = static_cast<std::size_t>(SplitMix64(state) % static_cast<std::uint64_t>(i));
        std::swap(order[i - 1], order[j]);
    }
}

bool SameCounters(const nosp::render::SplatRenderCounters& a, const nosp::render::SplatRenderCounters& b) {
    return a == b;
}

bool SameImage(std::span<const float> a, std::span<const float> b) {
    if (a.size() != b.size()) return false;
    for (std::size_t i = 0; i < a.size(); ++i) {
        if (!(a[i] == b[i])) return false;
    }
    return true;
}

} // namespace

int main(int argc, char** argv) {
    Options o;
    std::string err;
    if (!ParseOptions(argc, argv, o, err)) {
        Usage(err.c_str());
        return kExitArgs;
    }
    const std::string bad = CheckOptions(o);
    if (!bad.empty()) {
        Usage(bad.c_str());
        return kExitArgs;
    }

    nosp::render::MeshLoadResult lr = nosp::render::LoadObjMesh(o.mesh);
    if (!lr.ok || lr.mesh.Empty()) {
        std::fprintf(stderr, "nosp_x215_splat_timed: mesh cannot be read: %s\n", o.mesh.c_str());
        return kExitInput;
    }
    const float radius = lr.mesh.BoundingRadius();
    if (!(radius > 0.0f) || !std::isfinite(radius)) {
        std::fprintf(stderr, "nosp_x215_splat_timed: mesh has a degenerate bounding radius\n");
        return kExitInput;
    }
    nosp::render::MeshSplatParams params;
    params.splatsPerUnitArea = nosp::render::DensityForSplatCount(lr.mesh, o.splats);
    const nosp::render::SplatCloud cloud = nosp::render::BuildSplatsFromMesh(lr.mesh, params);
    if (cloud.Size() == 0) {
        std::fprintf(stderr, "nosp_x215_splat_timed: splat builder produced no splats\n");
        return kExitInput;
    }
    std::fprintf(stderr, "splats=%zu radius=%.6f\n", cloud.Size(), static_cast<double>(radius));

    const float nearDist = kNearFracOfRadius * radius;
    const float farDist = kFarFracOfRadius * radius;

    if (!o.emitViews.empty()) {
        nosp::camera::OrbitParams orbit;
        orbit.count = static_cast<int>(o.count);
        orbit.fovyDeg = kFovyDeg;
        orbit.relaxSeed = static_cast<decltype(orbit.relaxSeed)>(o.seed);
        orbit.radiusMode = nosp::camera::RadiusMode::Shells;
        orbit.radiusScales = o.scales;
        orbit.radiusAbsolute = false;
        const std::vector<nosp::camera::OrbitPose> poses = nosp::camera::OrbitRig::Generate(cloud.bounds, orbit);
        if (poses.empty()) {
            std::fprintf(stderr, "nosp_x215_splat_timed: orbit generation rejected the parameters\n");
            return kExitFail;
        }
        std::ofstream out(o.emitViews, std::ios::binary | std::ios::trunc);
        if (!out) {
            std::fprintf(stderr, "nosp_x215_splat_timed: cannot write %s\n", o.emitViews.c_str());
            return kExitFail;
        }
        out.precision(9);
        out << "view_id,shell,pos_x,pos_y,pos_z,tgt_x,tgt_y,tgt_z,up_x,up_y,up_z\n";
        for (const nosp::camera::OrbitPose& p : poses) {
            const int shell = p.index / static_cast<int>(o.count);
            out << p.index << ',' << shell << ',' << p.camera.position.x << ',' << p.camera.position.y << ','
                << p.camera.position.z << ',' << p.camera.target.x << ',' << p.camera.target.y << ','
                << p.camera.target.z << ',' << p.camera.up.x << ',' << p.camera.up.y << ',' << p.camera.up.z << '\n';
        }
        std::fprintf(stderr, "wrote %zu poses to %s\n", poses.size(), o.emitViews.c_str());
    }

    if (o.views.empty()) {
        return kExitOk;
    }
    std::vector<ViewRow> views;
    if (!ReadViews(o.views, views, err)) {
        std::fprintf(stderr, "nosp_x215_splat_timed: %s\n", err.c_str());
        return kExitInput;
    }
    for (ViewRow& v : views) {
        if (v.shell >= static_cast<int>(o.shellMedian.size()) && !o.shellMedian.empty()) {
            std::fprintf(stderr, "nosp_x215_splat_timed: view %lld has shell %d, but %zu medians were given\n",
                         v.viewId, v.shell, o.shellMedian.size());
            return kExitInput;
        }
        const nosp::spatial::ViewDepthInterval iv = nosp::spatial::ComputeViewDepthInterval(v.cam, cloud.bounds);
        v.zNear = iv.zNear;
        v.zFar = iv.zFar;
    }
    const int res = o.res;
    const std::size_t pixels3 = static_cast<std::size_t>(res) * static_cast<std::size_t>(res) * 3;
    const std::size_t maxTileKeys = 8000000; // the engine's kMaxTileKeys (idea 33)

    nosp::render::SplatView base;
    base.width = res;
    base.height = res;
    base.nearDist = nearDist;
    base.farDist = farDist;

    // Parity and quality pass (untimed).
    if (!o.qualityOut.empty()) {
        x215::TimedRaster copy;
        copy.Init(cloud.Size(), res, res, maxTileKeys);
        nosp::render::SplatRasterizerRef engine;
        engine.Init(cloud.Size(), res, res, maxTileKeys);
        std::ofstream out(o.qualityOut, std::ios::binary | std::ios::trunc);
        if (!out) {
            std::fprintf(stderr, "nosp_x215_splat_timed: cannot write %s\n", o.qualityOut.c_str());
            return kExitFail;
        }
        out.precision(9);
        out << "view_id,shell,arm,tile_keys,splats_after_frustum,splats_after_cutoff,blend_ops,psnr_vs_full,"
               "parity_ok,cut_z,ok\n";
        std::vector<float> fullImage(pixels3, 0.0f);
        std::size_t failedRows = 0;
        for (const ViewRow& v : views) {
            nosp::render::SplatView view = base;
            view.cam = v.cam;
            bool fullOk = false; // the baseline image of THIS view is in fullImage
            for (std::size_t a = 0; a < o.arms.size(); ++a) {
                const ArmSpec& arm = o.arms[a];
                const x215::CutSpec cut = CutFor(arm, v, o);
                nosp::render::SplatRenderCounters cc{};
                nosp::render::SplatRenderCounters ec{};
                const bool okc = copy.RenderFrame(cloud, view, cut, cc, nullptr);
                const bool oke = engine.Render(cloud, view, EngineCutoff(cut, v), ec);
                const std::span<const float> img = copy.Image();
                const std::span<const float> eimg = engine.Image();
                const bool parity = okc == oke && SameCounters(cc, ec) && SameImage(img, eimg);
                const bool sized = okc && img.size() == pixels3;
                if (a == 0) {
                    fullOk = sized;
                    if (fullOk) {
                        std::copy(img.begin(), img.end(), fullImage.begin());
                    }
                }
                // PSNR only from two images rendered now, for this view: a failed render gives nan, never an old image.
                double psnr = std::numeric_limits<double>::quiet_NaN();
                if (sized && fullOk) {
                    if (a == 0) {
                        psnr = kPsnrCapDb;
                    } else {
                        const double p = nosp::render::Psnr(img, std::span<const float>(fullImage));
                        psnr = std::isnan(p) ? std::numeric_limits<double>::quiet_NaN() : std::min(p, kPsnrCapDb);
                    }
                }
                const bool rowOk = sized && oke && fullOk;
                failedRows += rowOk ? 0u : 1u;
                out << v.viewId << ',' << v.shell << ',' << arm.name << ',' << cc.tileKeys << ','
                    << cc.splatsAfterFrustum << ',' << cc.splatsAfterCutoff << ',' << cc.blendOps << ','
                    << psnr << ',' << (parity ? 1 : 0) << ',' << CutZ(cut, v) << ',' << (rowOk ? 1 : 0) << '\n';
            }
        }
        if (failedRows != 0) {
            std::fprintf(stderr, "quality: %zu rows have ok 0 (a render failed)\n", failedRows);
        }
        std::fprintf(stderr, "quality rows written to %s\n", o.qualityOut.c_str());
    }

    // Raw images for the screenshots (untimed).
    if (!o.dumpViews.empty()) {
        x215::TimedRaster copy;
        copy.Init(cloud.Size(), res, res, maxTileKeys);
        for (const long long id : o.dumpViews) {
            const auto it = std::find_if(views.begin(), views.end(), [id](const ViewRow& r) { return r.viewId == id; });
            if (it == views.end()) {
                std::fprintf(stderr, "nosp_x215_splat_timed: view %lld is not in the views file\n", id);
                return kExitInput;
            }
            nosp::render::SplatView view = base;
            view.cam = it->cam;
            for (const ArmSpec& arm : o.arms) {
                nosp::render::SplatRenderCounters cc{};
                const x215::CutSpec cut = CutFor(arm, *it, o);
                if (!copy.RenderFrame(cloud, view, cut, cc, nullptr)) {
                    std::fprintf(stderr, "nosp_x215_splat_timed: render failed for view %lld\n", id);
                    return kExitFail;
                }
                const std::string path = o.dumpDir + "/view" + std::to_string(id) + "_" + arm.name + ".f32";
                std::FILE* f = std::fopen(path.c_str(), "wb");
                if (f == nullptr) {
                    std::fprintf(stderr, "nosp_x215_splat_timed: cannot write %s\n", path.c_str());
                    return kExitFail;
                }
                const std::span<const float> img = copy.Image();
                std::fwrite(img.data(), sizeof(float), img.size(), f);
                std::fclose(f);
            }
        }
    }

    // Timed pass: per view, repeats of every arm, arms in a seeded shuffled order per (view, repeat). The rows stay
    // in memory (sized before the loop) and are written after the last frame, so no file write sits between frames.
    if (!o.timingOut.empty()) {
        x215::TimedRaster timed;
        timed.Init(cloud.Size(), res, res, maxTileKeys);
        std::ofstream out(o.timingOut, std::ios::binary | std::ios::trunc);
        if (!out) {
            std::fprintf(stderr, "nosp_x215_splat_timed: cannot write %s\n", o.timingOut.c_str());
            return kExitFail;
        }
        const std::size_t na = o.arms.size();
        std::vector<TimingRow> rows(views.size() * static_cast<std::size_t>(o.repeats) * na);
        std::vector<std::uint32_t> order(na, 0u);
        std::size_t nRows = 0;
        std::size_t failedFrames = 0;
        for (std::size_t vi = 0; vi < views.size(); ++vi) {
            const ViewRow& v = views[vi];
            nosp::render::SplatView view = base;
            view.cam = v.cam;
            for (int r = 0; r < o.repeats; ++r) {
                ShuffleArmOrder(order, o.orderSeed, vi, r);
                for (std::size_t k = 0; k < na; ++k) {
                    const std::uint32_t a = order[k];
                    const x215::CutSpec cut = CutFor(o.arms[a], v, o);
                    x215::PartTimes t{};
                    nosp::render::SplatRenderCounters cc{};
                    const bool ok = timed.RenderFrame(cloud, view, cut, cc, &t);
                    TimingRow& row = rows[nRows++];
                    row.viewId = v.viewId;
                    row.shell = v.shell;
                    row.repeat = r;
                    row.arm = a;
                    row.orderPos = static_cast<std::uint32_t>(k);
                    row.tileKeys = cc.tileKeys;
                    // A failed frame returns before its last stamps: its times stay zero (no wrapped difference).
                    const bool stamped = ok && t.t[1] >= t.t[0] && t.t[2] >= t.t[1] && t.t[3] >= t.t[2] &&
                                         t.t[4] >= t.t[3];
                    row.ok = stamped;
                    if (stamped) {
                        row.totalNs = t.t[4] - t.t[0];
                        row.frustumNs = t.t[1] - t.t[0];
                        row.emitNs = t.t[2] - t.t[1];
                        row.sortNs = t.t[3] - t.t[2];
                        row.blendNs = t.t[4] - t.t[3];
                    } else {
                        ++failedFrames;
                    }
                }
            }
        }
        out << "view_id,shell,repeat,arm,total_ns,frustum_ns,emit_ns,sort_ns,blend_ns,tile_keys,ok,order_pos\n";
        for (std::size_t i = 0; i < nRows; ++i) {
            const TimingRow& row = rows[i];
            out << row.viewId << ',' << row.shell << ',' << row.repeat << ',' << o.arms[row.arm].name << ','
                << row.totalNs << ',' << row.frustumNs << ',' << row.emitNs << ',' << row.sortNs << ','
                << row.blendNs << ',' << row.tileKeys << ',' << (row.ok ? 1 : 0) << ',' << row.orderPos << '\n';
        }
        std::fprintf(stderr, "timing rows written to %s (%zu frames, %zu failed, order seed %llu)\n",
                     o.timingOut.c_str(), nRows, failedFrames, static_cast<unsigned long long>(o.orderSeed));
    }

    // Cost of one clock read (the timer's own share), measured back to back.
    if (!o.overheadOut.empty()) {
        constexpr int kReads = 1000000;
        volatile std::uint64_t sink = 0;
        const std::uint64_t t0 = x215::NowNs();
        for (int i = 0; i < kReads; ++i) {
            sink = sink + x215::NowNs();
        }
        const std::uint64_t t1 = x215::NowNs();
        const double perRead = static_cast<double>(t1 - t0) / static_cast<double>(kReads);
        std::ofstream out(o.overheadOut, std::ios::trunc);
        out << "clock_read_ns_mean=" << perRead << "\nreads=" << kReads << "\n";
    }
    return kExitOk;
}
