// nosp_x219_splat_scenes - idea 219 (the constant splat cutoff of idea 215 on real captured scenes).
// The CPU tile renderer only, one thread. One scene (.ksplat file) per run.
//
//   nosp_x219_splat_scenes --scene FILE --res N --look-at x,y,z --up x,y,z --demo-pos x,y,z
//       [--rot-order wxyz|xyzw] [--colour display|linear] [--robust-radius R] [--near-frac F] [--max-keys N]
//     --decode-report JSON                                   (header, round numbers, value sanity; untimed)
//     --look-dir DIR [--look-near-scale F]                   (six pictures: the demo camera and five orbit views;
//                                                             with F, six more from F x the demo distance)
//   --near-frac F: the near distance is F x the demo camera distance (default 0.02), never a share of the robust
//   radius (the radius is set by the background; it is the depth scale of the cut only).
//     --emit-views CSV --count N --seed S --id-base B --set NAME --bands a,b,c
//         [--elev-band DEG] [--elev-min DEG] [--avoid CSV --min-angle DEG] [--guard-res N] [--guard-fog-share F]
//         [--guard-fog-depth F] [--guard-filled F] [--guard-boxes N] [--emit-log CSV] [--emit-dump-dir DIR]
//     --views CSV
//       --tune-out CSV [--stations N] [--floor DB]           (the engine's oracle sweep per view; untimed)
//       --arm name=spec [--arm ...]                          (the first arm must be name=none)
//       --quality-out CSV [--bad-level F]                    (untimed: PSNR, lost parts, counters, parity)
//       --timing-out CSV --repeats R [--order-seed S]        (timed frames)
//       --dump-views ID[,ID...] --dump-dir DIR               (raw float32 pictures, untimed)
//     --pilot-out TXT [--pilot-frames N]                     (seconds per full frame; --views or the look views)
//     --overhead-out TXT                                     (cost of one clock read)
//
// Arm spec: none (no cutoff, the baseline) | lean (no cutoff and no per-splat near-depth call: the same image) |
// inf (the cutoff code path, nothing removed) | cut:T (the constant T: view depth (d - R) + T x 2R, computed inside
// the timed frame; T may be "inf") | stop:S (no depth cut; a pixel stops when its transmittance is below S).
//
// The two readings the plan could not confirm are switches:
//   --rot-order wxyz (default: the first stored rotation value is w) | xyzw (the last one is w)
//   --colour display (default: colour bytes are display values, used as they are) | linear (colour bytes are linear
//     light: every written picture and every quality measure uses the display-encoded picture)
//
// Parity: every quality row of an arm the engine can draw compares the timed copy (x219::TimedRaster) with the
// engine's nosp::render::SplatRasterizerRef::Render on the same view and cut depth: return value, every counter,
// every image float. The stop arm has no engine twin (parity -1). The ok column is 1 only when every render of the
// row succeeded; a failed render never leaves an old image to be compared (its measures are written as nan).
//
// Timed pass: per (view, repeat) the arms run in a seeded shuffled order (SplitMix64 from --order-seed, the view
// index and the repeat; Fisher-Yates on a buffer made before the loop). The rows are kept in memory and written after
// the last frame. A failed frame is written with ok 0 and zero times. One progress line per view goes to stderr,
// between views, never inside a frame.
//
// Exit codes: 0 done, 2 bad arguments, 3 scene or view file cannot be read, 1 any other failure (also: a camera band
// that cannot be filled).
//
// The timed loop never allocates: TimedRaster::Init reserves every buffer before the first frame, and the row buffer
// and the order buffer are sized before the loop. The clock is read inside RenderFrame only (five reads per frame).

#include "nosp/Core.hpp"
#include "nosp/render/SplatCloud.hpp"
#include "nosp/render/SplatRasterizerRef.hpp"
#include "nosp/spatial/SplatCutoffOracle.hpp"
#include "nosp/spatial/ViewAlignedSplitter.hpp"

#include "x219_ksplat.hpp"
#include "x219_raster.hpp"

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
#include <utility>
#include <vector>

namespace {

constexpr float kFovyDeg = 45.0f;    // as idea 215
constexpr double kPsnrCapDb = 200.0; // nosp::render::kSplatPsnrCapDb
constexpr double kPi = 3.14159265358979323846;
constexpr int kExitOk = 0;
constexpr int kExitFail = 1;
constexpr int kExitArgs = 2;
constexpr int kExitInput = 3;
constexpr int kLookViews = 6;
constexpr const char* kTool = "nosp_x219_splat_scenes";

struct DV {
    double x = 0.0, y = 0.0, z = 0.0;
};
DV Sub(DV a, DV b) { return DV{ a.x - b.x, a.y - b.y, a.z - b.z }; }
DV Add(DV a, DV b) { return DV{ a.x + b.x, a.y + b.y, a.z + b.z }; }
DV Mul(DV a, double s) { return DV{ a.x * s, a.y * s, a.z * s }; }
double Dot(DV a, DV b) { return a.x * b.x + a.y * b.y + a.z * b.z; }
DV Cross(DV a, DV b) { return DV{ a.y * b.z - a.z * b.y, a.z * b.x - a.x * b.z, a.x * b.y - a.y * b.x }; }
double Len(DV a) { return std::sqrt(Dot(a, a)); }
::Vector3 ToV3(DV a) { return ::Vector3{ static_cast<float>(a.x), static_cast<float>(a.y), static_cast<float>(a.z) }; }

struct ArmSpec {
    std::string name;
    x219::CutSpec::Kind kind = x219::CutSpec::Kind::None;
    float t = 0.0f;                                  // cut:T
    float stopT = nosp::render::kSplatSaturationT;   // stop:S
    bool engineTwin = true;                          // false for stop arms: the engine cannot draw them
};

struct Options {
    std::string scene;
    x219::RotOrder rot = x219::RotOrder::WXYZ;
    std::string rotName = "wxyz";
    bool colourLinear = false;
    int res = 0;
    bool haveLookAt = false, haveUp = false, haveDemoPos = false;
    DV lookAt{}, up{}, demoPos{};
    double robustRadius = 0.0; // 0: computed from the splats
    double nearFrac = 0.02;      // near distance as a share of the demo camera distance
    double lookNearScale = 0.0;  // above 0: the look pictures get a second ring at this share of the demo distance
    std::size_t maxKeys = 40000000;
    std::string decodeReport;
    std::string lookDir;
    // camera sets
    std::string emitViews;
    std::size_t count = 0;
    std::uint64_t seed = 0;
    long long idBase = 0;
    std::string setName = "set";
    std::vector<double> bands;
    double elevBandDeg = 10.0;
    double elevMinDeg = 8.0;
    std::string avoid;
    double minAngleDeg = 0.0;
    int guardRes = 128;
    double guardFogShare = 0.05;
    double guardFogDepth = 0.15;
    double guardFilled = 0.70;
    int guardBoxes = 3;
    std::string emitLog;
    std::string emitDumpDir;
    // work on a view list
    std::string views;
    std::string tuneOut;
    int stations = 24;
    double floorDb = 30.0;
    std::vector<ArmSpec> arms;
    std::string qualityOut;
    double badLevel = 0.1;
    std::string timingOut;
    int repeats = 0;
    std::uint64_t orderSeed = 0;
    std::string overheadOut;
    std::vector<long long> dumpViews;
    std::string dumpDir;
    std::string pilotOut;
    int pilotFrames = 3;
};

struct ViewRow {
    long long viewId = 0;
    int band = 0;
    ::Camera3D cam{};
};

/// What is fixed per scene: the look-at point, the orbit frame, the robust radius and the clip distances.
struct SceneFrame {
    DV lookAt{}, up{}, e1{}, e2{};
    double demoDist = 0.0;
    double demoElevDeg = 0.0;
    float robustRadius = 0.0f;
    float nearDist = 0.0f;
    float farDist = 0.0f;
};

void Usage(const char* why) {
    if (why != nullptr) {
        std::fprintf(stderr, "%s: %s\n", kTool, why);
    }
    std::fprintf(stderr,
                 "usage: %s --scene FILE --res N --look-at x,y,z --up x,y,z --demo-pos x,y,z\n"
                 "         [--rot-order wxyz|xyzw] [--colour display|linear] [--robust-radius R] [--near-frac F]\n"
                 "         [--max-keys N] [--decode-report JSON] [--look-dir DIR]\n"
                 "         [--emit-views CSV --count N --seed S --id-base B --set NAME --bands a,b,c ...]\n"
                 "         [--views CSV [--tune-out CSV] [--arm name=none|lean|inf|cut:T|stop:S ...\n"
                 "          --quality-out CSV | --timing-out CSV --repeats R [--order-seed S] |\n"
                 "          --dump-views ID,... --dump-dir DIR]]\n"
                 "         [--pilot-out TXT] [--overhead-out TXT]\n",
                 kTool);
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

bool ParseVec3(const std::string& s, DV& v) {
    const std::vector<std::string> p = Split(s, ',');
    return p.size() == 3 && ParseDouble(p[0], v.x) && ParseDouble(p[1], v.y) && ParseDouble(p[2], v.z);
}

/// A number for a CSV or JSON cell: nan and inf are written as fixed words, never the runtime's own spelling.
std::string Num(double v, bool json = false) {
    if (std::isnan(v)) return json ? "null" : "nan";
    if (std::isinf(v)) return json ? "null" : (v > 0.0 ? "inf" : "-inf");
    char buf[64];
    std::snprintf(buf, sizeof buf, "%.9g", v);
    return buf;
}

bool ParseArm(const std::string& text, ArmSpec& arm) {
    const std::size_t eq = text.find('=');
    if (eq == std::string::npos || eq == 0) {
        return false;
    }
    arm.name = text.substr(0, eq);
    if (arm.name == "none") {
        return false; // reserved word
    }
    const std::string spec = text.substr(eq + 1);
    if (spec == "none") {
        arm.kind = x219::CutSpec::Kind::None;
        return true;
    }
    if (spec == "lean") {
        arm.kind = x219::CutSpec::Kind::NoneLean;
        return true;
    }
    if (spec == "inf") {
        arm.kind = x219::CutSpec::Kind::Inf;
        return true;
    }
    if (spec.rfind("cut:", 0) == 0) {
        const std::string value = spec.substr(4);
        arm.kind = x219::CutSpec::Kind::Scalar;
        if (value == "inf") {
            arm.t = std::numeric_limits<float>::infinity();
            return true;
        }
        double t = 0.0;
        if (!ParseDouble(value, t)) {
            return false;
        }
        arm.t = static_cast<float>(t);
        return true;
    }
    if (spec.rfind("stop:", 0) == 0) {
        double s = 0.0;
        if (!ParseDouble(spec.substr(5), s) || !(s > 0.0) || !(s < 1.0)) {
            return false;
        }
        arm.kind = x219::CutSpec::Kind::None;
        arm.stopT = static_cast<float>(s);
        arm.engineTwin = false;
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
        auto number = [&](double& dst) -> bool {
            std::string v;
            if (!next(v)) return false;
            if (!ParseDouble(v, dst)) {
                err = "bad number for " + a + ": '" + v + "'";
                return false;
            }
            return true;
        };
        auto vec3 = [&](DV& dst, bool& have) -> bool {
            std::string v;
            if (!next(v)) return false;
            if (!ParseVec3(v, dst)) {
                err = "bad x,y,z for " + a + ": '" + v + "'";
                return false;
            }
            have = true;
            return true;
        };
        std::string v;
        double d = 0.0;
        if (a == "--scene") {
            if (!next(o.scene)) return false;
        } else if (a == "--rot-order") {
            if (!next(v)) return false;
            if (v == "wxyz") {
                o.rot = x219::RotOrder::WXYZ;
            } else if (v == "xyzw") {
                o.rot = x219::RotOrder::XYZW;
            } else {
                err = "--rot-order must be wxyz or xyzw";
                return false;
            }
            o.rotName = v;
        } else if (a == "--colour") {
            if (!next(v)) return false;
            if (v != "display" && v != "linear") {
                err = "--colour must be display or linear";
                return false;
            }
            o.colourLinear = v == "linear";
        } else if (a == "--res") {
            if (!number(d)) return false;
            o.res = static_cast<int>(d);
        } else if (a == "--look-at") {
            if (!vec3(o.lookAt, o.haveLookAt)) return false;
        } else if (a == "--up") {
            if (!vec3(o.up, o.haveUp)) return false;
        } else if (a == "--demo-pos") {
            if (!vec3(o.demoPos, o.haveDemoPos)) return false;
        } else if (a == "--robust-radius") {
            if (!number(o.robustRadius)) return false;
        } else if (a == "--near-frac") {
            if (!number(o.nearFrac)) return false;
        } else if (a == "--look-near-scale") {
            if (!number(o.lookNearScale)) return false;
        } else if (a == "--max-keys") {
            if (!number(d)) return false;
            o.maxKeys = static_cast<std::size_t>(d);
        } else if (a == "--decode-report") {
            if (!next(o.decodeReport)) return false;
        } else if (a == "--look-dir") {
            if (!next(o.lookDir)) return false;
        } else if (a == "--emit-views") {
            if (!next(o.emitViews)) return false;
        } else if (a == "--count") {
            if (!number(d)) return false;
            o.count = static_cast<std::size_t>(d);
        } else if (a == "--seed") {
            if (!next(v)) return false;
            o.seed = std::strtoull(v.c_str(), nullptr, 10);
        } else if (a == "--id-base") {
            if (!number(d)) return false;
            o.idBase = static_cast<long long>(d);
        } else if (a == "--set") {
            if (!next(o.setName)) return false;
        } else if (a == "--bands") {
            if (!next(v)) return false;
            for (const std::string& part : Split(v, ',')) {
                double s = 0.0;
                if (!ParseDouble(part, s) || s <= 0.0) {
                    err = "bad --bands entry '" + part + "'";
                    return false;
                }
                o.bands.push_back(s);
            }
        } else if (a == "--elev-band") {
            if (!number(o.elevBandDeg)) return false;
        } else if (a == "--elev-min") {
            if (!number(o.elevMinDeg)) return false;
        } else if (a == "--avoid") {
            if (!next(o.avoid)) return false;
        } else if (a == "--min-angle") {
            if (!number(o.minAngleDeg)) return false;
        } else if (a == "--guard-res") {
            if (!number(d)) return false;
            o.guardRes = static_cast<int>(d);
        } else if (a == "--guard-fog-share") {
            if (!number(o.guardFogShare)) return false;
        } else if (a == "--guard-fog-depth") {
            if (!number(o.guardFogDepth)) return false;
        } else if (a == "--guard-filled") {
            if (!number(o.guardFilled)) return false;
        } else if (a == "--guard-boxes") {
            if (!number(d)) return false;
            o.guardBoxes = static_cast<int>(d);
        } else if (a == "--emit-log") {
            if (!next(o.emitLog)) return false;
        } else if (a == "--emit-dump-dir") {
            if (!next(o.emitDumpDir)) return false;
        } else if (a == "--views") {
            if (!next(o.views)) return false;
        } else if (a == "--tune-out") {
            if (!next(o.tuneOut)) return false;
        } else if (a == "--stations") {
            if (!number(d)) return false;
            o.stations = static_cast<int>(d);
        } else if (a == "--floor") {
            if (!number(o.floorDb)) return false;
        } else if (a == "--arm") {
            if (!next(v)) return false;
            ArmSpec arm;
            if (!ParseArm(v, arm)) {
                err = "bad --arm '" + v + "' (name=none|lean|inf|cut:T|stop:S, 0 < S < 1)";
                return false;
            }
            o.arms.push_back(arm);
        } else if (a == "--quality-out") {
            if (!next(o.qualityOut)) return false;
        } else if (a == "--bad-level") {
            if (!number(o.badLevel)) return false;
        } else if (a == "--timing-out") {
            if (!next(o.timingOut)) return false;
        } else if (a == "--repeats") {
            if (!number(d)) return false;
            o.repeats = static_cast<int>(d);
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
        } else if (a == "--pilot-out") {
            if (!next(o.pilotOut)) return false;
        } else if (a == "--pilot-frames") {
            if (!number(d)) return false;
            o.pilotFrames = static_cast<int>(d);
        } else {
            err = "unknown argument " + a;
            return false;
        }
    }
    return true;
}

// Argument rules that need the whole command line (returns the reason, or an empty string when valid).
std::string CheckOptions(const Options& o) {
    if (o.scene.empty()) return "--scene is required";
    const bool emit = !o.emitViews.empty();
    const bool armWork = !o.qualityOut.empty() || !o.timingOut.empty() || !o.dumpViews.empty();
    const bool viewWork = armWork || !o.tuneOut.empty();
    const bool look = !o.lookDir.empty();
    const bool pilot = !o.pilotOut.empty();
    const bool renders = emit || viewWork || look || pilot;
    if (!renders && o.decodeReport.empty() && o.overheadOut.empty()) {
        return "nothing to do: give --decode-report, --look-dir, --emit-views or an output option";
    }
    if (renders) {
        if (o.res <= 0 || o.res > 4096) return "--res must be 1 to 4096";
        if (!o.haveLookAt || !o.haveUp || !o.haveDemoPos) return "--look-at, --up and --demo-pos are required";
        if (!(o.nearFrac > 0.0)) return "--near-frac must be above 0";
        if (o.maxKeys == 0) return "--max-keys must be a positive number";
    }
    if (o.robustRadius < 0.0) return "--robust-radius must not be negative";
    if (emit) {
        if (o.count == 0) return "--count must be a positive number";
        if (o.bands.empty()) return "--bands is required with --emit-views";
        if (o.guardRes <= 0 || o.guardRes > 4096) return "--guard-res must be 1 to 4096";
        if (!o.avoid.empty() && !(o.minAngleDeg > 0.0)) return "--min-angle must be above 0 with --avoid";
    }
    if (viewWork && o.views.empty()) return "--views is required for the tune, quality, timing and dump outputs";
    if (!o.tuneOut.empty() && (o.stations < 1 || !(o.floorDb > 0.0))) return "--stations and --floor must be positive";
    if (armWork) {
        if (o.arms.empty()) return "at least one --arm is required";
        if (o.arms.front().kind != x219::CutSpec::Kind::None || !o.arms.front().engineTwin) {
            return "the first --arm must be name=none (the baseline)";
        }
        for (std::size_t i = 0; i < o.arms.size(); ++i) {
            for (std::size_t j = i + 1; j < o.arms.size(); ++j) {
                if (o.arms[i].name == o.arms[j].name) return "arm names must be unique";
            }
        }
    }
    if (!o.timingOut.empty() && o.repeats <= 0) return "--repeats must be a positive number with --timing-out";
    if (!o.dumpViews.empty() && o.dumpDir.empty()) return "--dump-dir is required with --dump-views";
    if (pilot && o.pilotFrames <= 0) return "--pilot-frames must be a positive number";
    return "";
}

// View files: view_id, band, pos_x..z, tgt_x..z, up_x..z (other columns are ignored).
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
    if (!line.empty() && line.back() == '\r') line.pop_back();
    const std::vector<std::string> head = Split(line, ',');
    auto col = [&](const std::string& name) -> int {
        for (std::size_t i = 0; i < head.size(); ++i) {
            if (head[i] == name) return static_cast<int>(i);
        }
        return -1;
    };
    const char* need[] = { "view_id", "band", "pos_x", "pos_y", "pos_z", "tgt_x", "tgt_y", "tgt_z",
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
        if (!line.empty() && line.back() == '\r') line.pop_back();
        if (line.empty()) continue;
        const std::vector<std::string> f = Split(line, ',');
        double val[11] = {};
        bool good = true;
        for (int k = 0; k < 11; ++k) {
            const std::size_t c = static_cast<std::size_t>(idx[k]);
            good = good && c < f.size() && ParseDouble(f[c], val[k]);
        }
        ViewRow r;
        r.viewId = static_cast<long long>(val[0]);
        r.band = static_cast<int>(val[1]);
        if (!good || r.band < 0) {
            err = "bad pose row for view " + std::to_string(r.viewId);
            return false;
        }
        r.cam.position = ::Vector3{ static_cast<float>(val[2]), static_cast<float>(val[3]), static_cast<float>(val[4]) };
        r.cam.target = ::Vector3{ static_cast<float>(val[5]), static_cast<float>(val[6]), static_cast<float>(val[7]) };
        r.cam.up = ::Vector3{ static_cast<float>(val[8]), static_cast<float>(val[9]), static_cast<float>(val[10]) };
        r.cam.fovy = kFovyDeg;
        rows.push_back(r);
    }
    if (rows.empty()) {
        err = "no pose rows in " + path;
        return false;
    }
    return true;
}

// SplitMix64: a small fixed generator for the arm order and the camera draws (no library state, no allocation).
std::uint64_t SplitMix64(std::uint64_t& state) noexcept {
    state += 0x9E3779B97F4A7C15ull;
    std::uint64_t z = state;
    z = (z ^ (z >> 30)) * 0xBF58476D1CE4E5B9ull;
    z = (z ^ (z >> 27)) * 0x94D049BB133111EBull;
    return z ^ (z >> 31);
}

/// A double in [0, 1) from the generator.
double Unit(std::uint64_t& state) noexcept {
    return static_cast<double>(SplitMix64(state) >> 11) * (1.0 / 9007199254740992.0);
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

bool SameImage(std::span<const float> a, std::span<const float> b) {
    if (a.size() != b.size()) return false;
    for (std::size_t i = 0; i < a.size(); ++i) {
        if (!(a[i] == b[i])) return false;
    }
    return true;
}

/// Linear light to a display value (the sRGB curve), clamped to [0, 1].
float DisplayEncode(float v) noexcept {
    const float c = std::clamp(v, 0.0f, 1.0f);
    return c <= 0.0031308f ? 12.92f * c : 1.055f * std::pow(c, 1.0f / 2.4f) - 0.055f;
}

/// The picture as it is shown and measured: the render itself (display reading) or its display encoding (linear).
void Shown(std::span<const float> image, bool colourLinear, std::vector<float>& out) {
    out.assign(image.begin(), image.end());
    if (colourLinear) {
        for (float& v : out) {
            v = DisplayEncode(v);
        }
    }
}

bool WriteRaw(const std::string& path, std::span<const float> data) {
    std::FILE* f = std::fopen(path.c_str(), "wb");
    if (f == nullptr) {
        return false;
    }
    const std::size_t n = std::fwrite(data.data(), sizeof(float), data.size(), f);
    std::fclose(f);
    return n == data.size();
}

/// A camera on the scene's orbit frame: azimuth about the up vector (0 = the demo camera's side), elevation above
/// the ground plane, at \p dist from the look-at point.
::Camera3D OrbitCamera(const SceneFrame& sf, double azDeg, double elDeg, double dist) {
    const double az = azDeg * kPi / 180.0;
    const double el = elDeg * kPi / 180.0;
    const DV flat = Add(Mul(sf.e1, std::cos(az)), Mul(sf.e2, std::sin(az)));
    const DV dir = Add(Mul(flat, std::cos(el)), Mul(sf.up, std::sin(el)));
    ::Camera3D cam{};
    cam.position = ToV3(Add(sf.lookAt, Mul(dir, dist)));
    cam.target = ToV3(sf.lookAt);
    cam.up = ToV3(sf.up);
    cam.fovy = kFovyDeg;
    return cam;
}

/// The distance of look view \p viewId: the demo distance for the first six, the near ring's for the next six.
double LookDistance(const SceneFrame& sf, long long viewId, double nearScale) {
    return viewId < kLookViews ? sf.demoDist : nearScale * sf.demoDist;
}

/// The pictures of the decode check: the demo camera, then five views round the orbit at the demo's elevation
/// (ids 0 to 5). With \p nearScale above 0, six more at the same azimuths from nearScale x the demo distance (ids 6
/// to 11): the closest camera band, which shows what the near plane does to the foreground.
std::vector<ViewRow> LookViews(const SceneFrame& sf, double nearScale) {
    std::vector<ViewRow> rows;
    const int rings = nearScale > 0.0 ? 2 : 1;
    for (int k = 0; k < rings * kLookViews; ++k) {
        ViewRow r;
        r.viewId = k;
        r.band = k < kLookViews ? 1 : 0;
        r.cam = OrbitCamera(sf, 60.0 * (k % kLookViews), sf.demoElevDeg, LookDistance(sf, k, nearScale));
        rows.push_back(r);
    }
    return rows;
}

void WriteViewHeader(std::ofstream& out) {
    out << "view_id,band,set,pos_x,pos_y,pos_z,tgt_x,tgt_y,tgt_z,up_x,up_y,up_z,azimuth_deg,elevation_deg,distance,"
           "guard_fog_share,guard_filled_share,guard_boxes\n";
}

void WriteViewRow(std::ofstream& out, const ViewRow& r, const std::string& set, double az, double el, double dist,
                  double fog, double filled, int boxes) {
    out << r.viewId << ',' << r.band << ',' << set << ',' << Num(r.cam.position.x) << ',' << Num(r.cam.position.y)
        << ',' << Num(r.cam.position.z) << ',' << Num(r.cam.target.x) << ',' << Num(r.cam.target.y) << ','
        << Num(r.cam.target.z) << ',' << Num(r.cam.up.x) << ',' << Num(r.cam.up.y) << ',' << Num(r.cam.up.z) << ','
        << Num(az) << ',' << Num(el) << ',' << Num(dist) << ',' << Num(fog) << ',' << Num(filled) << ',' << boxes
        << '\n';
}

/// The share of pixels at most half see-through (at least half opaque).
double HalfOpaqueShare(std::span<const float> transmittance) {
    if (transmittance.empty()) return 0.0;
    std::size_t hit = 0;
    for (const float t : transmittance) {
        hit += t <= 0.5f ? 1u : 0u;
    }
    return static_cast<double>(hit) / static_cast<double>(transmittance.size());
}

struct Measures {
    double psnr = std::numeric_limits<double>::quiet_NaN();
    double badShare = std::numeric_limits<double>::quiet_NaN();
    double largestRegionShare = std::numeric_limits<double>::quiet_NaN();
    double lostCoverageShare = std::numeric_limits<double>::quiet_NaN();
};

/// The picture measures of one arm against the full picture of the same view.
///   bad pixel: the largest channel error is above \p badLevel
///   largest lost region: the largest 4-connected group of bad pixels, as a share of the picture
///   lost coverage: at least half opaque in the full picture and under half opaque in the arm's
Measures Measure(std::span<const float> arm, std::span<const float> full, std::span<const float> armT,
                 std::span<const float> fullT, int w, int h, double badLevel, std::vector<std::uint8_t>& mask,
                 std::vector<std::uint32_t>& stack) {
    Measures m;
    const std::size_t pixels = static_cast<std::size_t>(w) * static_cast<std::size_t>(h);
    if (arm.size() != pixels * 3 || full.size() != pixels * 3 || armT.size() != pixels || fullT.size() != pixels) {
        return m;
    }
    const double p = nosp::render::Psnr(arm, full);
    m.psnr = std::isnan(p) ? p : std::min(p, kPsnrCapDb);

    mask.assign(pixels, 0u);
    std::size_t bad = 0;
    std::size_t lost = 0;
    const float level = static_cast<float>(badLevel);
    for (std::size_t i = 0; i < pixels; ++i) {
        const float e = std::max({ std::fabs(arm[i * 3] - full[i * 3]), std::fabs(arm[i * 3 + 1] - full[i * 3 + 1]),
                                   std::fabs(arm[i * 3 + 2] - full[i * 3 + 2]) });
        if (e > level) {
            mask[i] = 1u;
            ++bad;
        }
        if (fullT[i] <= 0.5f && armT[i] > 0.5f) {
            ++lost;
        }
    }
    std::size_t largest = 0;
    stack.clear();
    for (std::size_t start = 0; start < pixels; ++start) {
        if (mask[start] != 1u) continue;
        std::size_t size = 0;
        mask[start] = 2u;
        stack.push_back(static_cast<std::uint32_t>(start));
        while (!stack.empty()) {
            const std::size_t cur = stack.back();
            stack.pop_back();
            ++size;
            const std::size_t x = cur % static_cast<std::size_t>(w);
            const std::size_t y = cur / static_cast<std::size_t>(w);
            if (x > 0 && mask[cur - 1] == 1u) {
                mask[cur - 1] = 2u;
                stack.push_back(static_cast<std::uint32_t>(cur - 1));
            }
            if (x + 1 < static_cast<std::size_t>(w) && mask[cur + 1] == 1u) {
                mask[cur + 1] = 2u;
                stack.push_back(static_cast<std::uint32_t>(cur + 1));
            }
            if (y > 0 && mask[cur - static_cast<std::size_t>(w)] == 1u) {
                mask[cur - static_cast<std::size_t>(w)] = 2u;
                stack.push_back(static_cast<std::uint32_t>(cur - static_cast<std::size_t>(w)));
            }
            if (y + 1 < static_cast<std::size_t>(h) && mask[cur + static_cast<std::size_t>(w)] == 1u) {
                mask[cur + static_cast<std::size_t>(w)] = 2u;
                stack.push_back(static_cast<std::uint32_t>(cur + static_cast<std::size_t>(w)));
            }
        }
        largest = std::max(largest, size);
    }
    const double total = static_cast<double>(pixels);
    m.badShare = static_cast<double>(bad) / total;
    m.largestRegionShare = static_cast<double>(largest) / total;
    m.lostCoverageShare = static_cast<double>(lost) / total;
    return m;
}

/// The value at quantile q (0 to 1) of \p values (changed in place).
float Quantile(std::vector<float>& values, double q) {
    if (values.empty()) return std::numeric_limits<float>::quiet_NaN();
    const std::size_t k = std::min(values.size() - 1, static_cast<std::size_t>(q * static_cast<double>(values.size())));
    std::nth_element(values.begin(), values.begin() + static_cast<std::ptrdiff_t>(k), values.end());
    return values[k];
}

/// The value at which the running weight reaches \p share of the total weight (pairs are sorted in place).
double WeightedQuantile(std::vector<std::pair<float, float>>& valueWeight, double share) {
    if (valueWeight.empty()) return std::numeric_limits<double>::quiet_NaN();
    std::sort(valueWeight.begin(), valueWeight.end());
    double total = 0.0;
    for (const auto& vw : valueWeight) total += static_cast<double>(vw.second);
    if (!(total > 0.0)) return std::numeric_limits<double>::quiet_NaN();
    double run = 0.0;
    for (const auto& vw : valueWeight) {
        run += static_cast<double>(vw.second);
        if (run >= share * total) return static_cast<double>(vw.first);
    }
    return static_cast<double>(valueWeight.back().first);
}

/// The robust radius: the distance from the look-at point that holds 95 % of the opacity-weighted splats.
double RobustRadius(const nosp::render::SplatCloud& cloud, DV lookAt) {
    std::vector<std::pair<float, float>> dw;
    dw.reserve(cloud.Size());
    for (std::size_t i = 0; i < cloud.Size(); ++i) {
        const DV p{ cloud.mean[i].x, cloud.mean[i].y, cloud.mean[i].z };
        dw.emplace_back(static_cast<float>(Len(Sub(p, lookAt))), cloud.opacity[i]);
    }
    return WeightedQuantile(dw, 0.95);
}

x219::CutSpec CutFor(const ArmSpec& arm, const SceneFrame& sf) {
    x219::CutSpec c;
    c.kind = arm.kind;
    c.t = arm.t;
    c.lookAt = ToV3(sf.lookAt);
    c.robustRadius = sf.robustRadius;
    c.stopT = arm.stopT;
    return c;
}

/// The view depth an arm cuts at on a view (infinity: nothing is cut by depth).
float CutZ(const x219::CutSpec& c, const ::Camera3D& cam) {
    if (c.kind != x219::CutSpec::Kind::Scalar) return std::numeric_limits<float>::infinity();
    return x219::CutDepth(cam, c.lookAt, c.robustRadius, c.t);
}

/// The same cutoff for the engine's renderer (untimed).
nosp::render::DepthCutoff EngineCutoff(const x219::CutSpec& c, const ::Camera3D& cam) {
    switch (c.kind) {
    case x219::CutSpec::Kind::None:
    case x219::CutSpec::Kind::NoneLean:
        return nosp::render::DepthCutoff::MakeNone();
    case x219::CutSpec::Kind::Inf:
        return nosp::render::DepthCutoff::MakeScalar(std::numeric_limits<float>::infinity());
    case x219::CutSpec::Kind::AbsDepth:
        return nosp::render::DepthCutoff::MakeScalar(c.absDepth);
    case x219::CutSpec::Kind::Scalar:
        break;
    }
    return nosp::render::DepthCutoff::MakeScalar(CutZ(c, cam));
}

// One timed frame, kept in memory until the loop ends.
struct TimingRow {
    long long viewId = 0;
    int band = 0;
    int repeat = 0;
    std::uint32_t arm = 0;
    std::uint32_t orderPos = 0;
    std::uint64_t totalNs = 0, frustumNs = 0, emitNs = 0, sortNs = 0, blendNs = 0;
    std::uint64_t tileKeys = 0;
    bool ok = false;
};

bool WriteDecodeReport(const Options& o, const x219::KsplatLoad& load, const SceneFrame& sf, bool haveFrame,
                       double loadSeconds) {
    const nosp::render::SplatCloud& cloud = load.cloud;
    const std::size_t n = cloud.Size();
    std::vector<float> xs(n), ys(n), zs(n), smax(n), smin(n);
    std::size_t opacityHist[10] = {};
    std::size_t opacityZero = 0;
    DV lo{ 1e300, 1e300, 1e300 }, hi{ -1e300, -1e300, -1e300 };
    for (std::size_t i = 0; i < n; ++i) {
        const ::Vector3& m = cloud.mean[i];
        xs[i] = m.x;
        ys[i] = m.y;
        zs[i] = m.z;
        lo.x = std::min(lo.x, static_cast<double>(m.x));
        lo.y = std::min(lo.y, static_cast<double>(m.y));
        lo.z = std::min(lo.z, static_cast<double>(m.z));
        hi.x = std::max(hi.x, static_cast<double>(m.x));
        hi.y = std::max(hi.y, static_cast<double>(m.y));
        hi.z = std::max(hi.z, static_cast<double>(m.z));
        const ::Vector3& s = cloud.scale[i];
        smax[i] = std::max({ s.x, s.y, s.z });
        smin[i] = std::min({ s.x, s.y, s.z });
        const float op = cloud.opacity[i];
        opacityZero += op <= 0.0f ? 1u : 0u;
        const int bin = std::clamp(static_cast<int>(op * 10.0f), 0, 9);
        ++opacityHist[bin];
    }
    const float x01 = Quantile(xs, 0.01), x99 = Quantile(xs, 0.99);
    const float y01 = Quantile(ys, 0.01), y99 = Quantile(ys, 0.99);
    const float z01 = Quantile(zs, 0.01), z99 = Quantile(zs, 0.99);
    const float scaleMedian = Quantile(smax, 0.5);
    const float scaleMax = n > 0 ? *std::max_element(smax.begin(), smax.end()) : 0.0f;
    const float scaleMin = n > 0 ? *std::min_element(smin.begin(), smin.end()) : 0.0f;

    // The opacity-weighted median centre, per axis (a cross-check of the look-at point; reported, not used).
    double centre[3] = {};
    for (int axis = 0; axis < 3; ++axis) {
        std::vector<std::pair<float, float>> vw;
        vw.reserve(n);
        for (std::size_t i = 0; i < n; ++i) {
            const ::Vector3& m = cloud.mean[i];
            vw.emplace_back(axis == 0 ? m.x : (axis == 1 ? m.y : m.z), cloud.opacity[i]);
        }
        centre[axis] = WeightedQuantile(vw, 0.5);
    }
    // The opacity-weighted spread of the centres inside the robust radius, about the look-at point (the flow reads
    // the direction of least spread from it and compares it with the up vector; reported, not used).
    double cov[6] = {};
    double covWeight = 0.0;
    if (haveFrame) {
        for (std::size_t i = 0; i < n; ++i) {
            const DV p = Sub(DV{ cloud.mean[i].x, cloud.mean[i].y, cloud.mean[i].z }, sf.lookAt);
            if (Len(p) > static_cast<double>(sf.robustRadius)) continue;
            const double wgt = cloud.opacity[i];
            cov[0] += wgt * p.x * p.x;
            cov[1] += wgt * p.x * p.y;
            cov[2] += wgt * p.x * p.z;
            cov[3] += wgt * p.y * p.y;
            cov[4] += wgt * p.y * p.z;
            cov[5] += wgt * p.z * p.z;
            covWeight += wgt;
        }
    }

    std::ofstream out(o.decodeReport, std::ios::binary | std::ios::trunc);
    if (!out) {
        return false;
    }
    const x219::KsplatHeader& hd = load.header;
    auto J = [](double v) { return Num(v, true); };
    out << "{\n";
    out << "  \"file_bytes\": " << load.fileBytes << ",\n";
    out << "  \"expected_file_bytes\": " << hd.expectedFileBytes << ",\n";
    out << "  \"version\": \"" << static_cast<int>(hd.versionMajor) << '.' << static_cast<int>(hd.versionMinor)
        << "\",\n";
    out << "  \"compression_level\": " << hd.compressionLevel << ",\n";
    out << "  \"max_section_count\": " << hd.maxSectionCount << ",\n";
    out << "  \"section_count\": " << hd.sectionCount << ",\n";
    out << "  \"max_splat_count\": " << hd.maxSplatCount << ",\n";
    out << "  \"splat_count\": " << hd.splatCount << ",\n";
    out << "  \"scene_centre\": [" << J(hd.sceneCentre[0]) << ", " << J(hd.sceneCentre[1]) << ", "
        << J(hd.sceneCentre[2]) << "],\n";
    out << "  \"sh_min\": " << J(hd.shMin) << ",\n  \"sh_max\": " << J(hd.shMax) << ",\n";
    out << "  \"sections\": [\n";
    for (std::size_t s = 0; s < hd.sections.size(); ++s) {
        const x219::KsplatSection& sec = hd.sections[s];
        out << "    {\"splat_count\": " << sec.splatCount << ", \"max_splat_count\": " << sec.maxSplatCount
            << ", \"bucket_size\": " << sec.bucketSize << ", \"bucket_count\": " << sec.bucketCount
            << ", \"bucket_block_size\": " << J(sec.bucketBlockSize) << ", \"bucket_storage_bytes\": "
            << sec.bucketStorageBytes << ", \"compression_scale_range\": " << sec.compressionScaleRange
            << ", \"full_bucket_count\": " << sec.fullBucketCount << ", \"partial_bucket_count\": "
            << sec.partialBucketCount << ", \"sh_degree\": " << sec.shDegree << ", \"bytes_per_splat\": "
            << sec.bytesPerSplat << ", \"data_offset\": " << sec.dataOffset << ", \"size_bytes\": " << sec.sizeBytes
            << ", \"partial_length_sum\": " << sec.partialLengthSum << "}" << (s + 1 < hd.sections.size() ? "," : "")
            << "\n";
    }
    out << "  ],\n";
    out << "  \"round_numbers_ok\": true,\n";
    out << "  \"rot_order\": \"" << o.rotName << "\",\n";
    out << "  \"colour_bytes\": \"" << (o.colourLinear ? "linear" : "display") << "\",\n";
    out << "  \"decoded_splats\": " << n << ",\n";
    out << "  \"non_finite_values\": " << load.nonFiniteValues << ",\n";
    out << "  \"rot_length_in_range\": " << load.rotLengthInRange << ",\n";
    out << "  \"rot_length_in_range_share\": "
        << J(n > 0 ? static_cast<double>(load.rotLengthInRange) / static_cast<double>(n) : 0.0) << ",\n";
    out << "  \"repaired_quats\": " << load.repairedQuats << ",\n";
    out << "  \"non_positive_scales\": " << load.nonPositiveScales << ",\n";
    out << "  \"scale_min\": " << J(scaleMin) << ",\n  \"scale_median_of_largest_axis\": " << J(scaleMedian)
        << ",\n  \"scale_max\": " << J(scaleMax) << ",\n";
    out << "  \"opacity_histogram_tenths\": [";
    for (int k = 0; k < 10; ++k) {
        out << opacityHist[k] << (k < 9 ? ", " : "");
    }
    out << "],\n";
    out << "  \"opacity_zero\": " << opacityZero << ",\n";
    out << "  \"centre_box_min\": [" << J(lo.x) << ", " << J(lo.y) << ", " << J(lo.z) << "],\n";
    out << "  \"centre_box_max\": [" << J(hi.x) << ", " << J(hi.y) << ", " << J(hi.z) << "],\n";
    out << "  \"centre_box_mid98_min\": [" << J(x01) << ", " << J(y01) << ", " << J(z01) << "],\n";
    out << "  \"centre_box_mid98_max\": [" << J(x99) << ", " << J(y99) << ", " << J(z99) << "],\n";
    out << "  \"bounds_3sigma_min\": [" << J(cloud.bounds.min.x) << ", " << J(cloud.bounds.min.y) << ", "
        << J(cloud.bounds.min.z) << "],\n";
    out << "  \"bounds_3sigma_max\": [" << J(cloud.bounds.max.x) << ", " << J(cloud.bounds.max.y) << ", "
        << J(cloud.bounds.max.z) << "],\n";
    out << "  \"opacity_weighted_median_centre\": [" << J(centre[0]) << ", " << J(centre[1]) << ", " << J(centre[2])
        << "],\n";
    out << "  \"have_scene_frame\": " << (haveFrame ? "true" : "false") << ",\n";
    out << "  \"robust_radius\": " << J(haveFrame ? static_cast<double>(sf.robustRadius) : std::nan("")) << ",\n";
    out << "  \"demo_distance\": " << J(haveFrame ? sf.demoDist : std::nan("")) << ",\n";
    out << "  \"demo_elevation_deg\": " << J(haveFrame ? sf.demoElevDeg : std::nan("")) << ",\n";
    out << "  \"near_dist\": " << J(haveFrame ? static_cast<double>(sf.nearDist) : std::nan("")) << ",\n";
    out << "  \"far_dist\": " << J(haveFrame ? static_cast<double>(sf.farDist) : std::nan("")) << ",\n";
    out << "  \"spread_about_look_at_xx_xy_xz_yy_yz_zz\": [" << J(cov[0]) << ", " << J(cov[1]) << ", " << J(cov[2])
        << ", " << J(cov[3]) << ", " << J(cov[4]) << ", " << J(cov[5]) << "],\n";
    out << "  \"spread_weight\": " << J(covWeight) << ",\n";
    out << "  \"load_seconds\": " << J(loadSeconds) << "\n";
    out << "}\n";
    return static_cast<bool>(out);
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

    // Cost of one clock read (the timer's own share), measured back to back. Needs no scene.
    if (!o.overheadOut.empty()) {
        constexpr int kReads = 1000000;
        volatile std::uint64_t sink = 0;
        const std::uint64_t t0 = x219::NowNs();
        for (int i = 0; i < kReads; ++i) {
            sink = sink + x219::NowNs();
        }
        const std::uint64_t t1 = x219::NowNs();
        const double perRead = static_cast<double>(t1 - t0) / static_cast<double>(kReads);
        std::ofstream out(o.overheadOut, std::ios::trunc);
        out << "clock_read_ns_mean=" << perRead << "\nreads=" << kReads << "\n";
    }

    const std::uint64_t loadStart = x219::NowNs();
    x219::KsplatLoad load = x219::LoadKsplat(o.scene, o.rot);
    const double loadSeconds = static_cast<double>(x219::NowNs() - loadStart) * 1e-9;
    if (!load.Ok()) {
        std::fprintf(stderr, "%s: scene cannot be read: %s (%s)\n", kTool, load.error.c_str(), o.scene.c_str());
        return kExitInput;
    }
    const nosp::render::SplatCloud& cloud = load.cloud;
    if (cloud.Size() == 0) {
        std::fprintf(stderr, "%s: the scene holds no splats\n", kTool);
        return kExitInput;
    }
    std::fprintf(stderr, "splats=%zu sections=%u level=%u load_s=%.2f rot_order=%s colour=%s\n", cloud.Size(),
                 load.header.sectionCount, static_cast<unsigned>(load.header.compressionLevel), loadSeconds,
                 o.rotName.c_str(), o.colourLinear ? "linear" : "display");

    // The scene frame: look-at point, orbit frame, robust radius, clip distances.
    SceneFrame sf;
    const bool haveFrame = o.haveLookAt && o.haveUp && o.haveDemoPos;
    if (haveFrame) {
        const double upLen = Len(o.up);
        const DV demoDir = Sub(o.demoPos, o.lookAt);
        const double demoDist = Len(demoDir);
        if (!(upLen > 1e-9) || !(demoDist > 1e-9)) {
            std::fprintf(stderr, "%s: --up or --demo-pos is degenerate\n", kTool);
            return kExitArgs;
        }
        sf.lookAt = o.lookAt;
        sf.up = Mul(o.up, 1.0 / upLen);
        sf.demoDist = demoDist;
        const double sinEl = std::clamp(Dot(demoDir, sf.up) / demoDist, -1.0, 1.0);
        sf.demoElevDeg = std::asin(sinEl) * 180.0 / kPi;
        DV flat = Sub(demoDir, Mul(sf.up, Dot(demoDir, sf.up)));
        if (!(Len(flat) > 1e-9 * demoDist)) {
            // The demo camera sits straight above the look-at point: any ground direction serves as azimuth 0.
            const DV axis = std::fabs(sf.up.x) < 0.9 ? DV{ 1.0, 0.0, 0.0 } : DV{ 0.0, 1.0, 0.0 };
            flat = Sub(axis, Mul(sf.up, Dot(axis, sf.up)));
        }
        sf.e1 = Mul(flat, 1.0 / Len(flat));
        sf.e2 = Cross(sf.up, sf.e1);
        const double radius = o.robustRadius > 0.0 ? o.robustRadius : RobustRadius(cloud, sf.lookAt);
        if (!(radius > 0.0) || !std::isfinite(radius)) {
            std::fprintf(stderr, "%s: the robust radius is not a positive number\n", kTool);
            return kExitInput;
        }
        sf.robustRadius = static_cast<float>(radius);
        // Near distance: a share of the demo camera distance, not of the robust radius. The radius is set by the
        // background and can be most of the closest camera's distance, which would drop the foreground.
        sf.nearDist = static_cast<float>(o.nearFrac * demoDist);
        // Far distance: beyond every splat from any camera of the orbit (the 3-sigma bounds, twice over).
        const DV bmin{ cloud.bounds.min.x, cloud.bounds.min.y, cloud.bounds.min.z };
        const DV bmax{ cloud.bounds.max.x, cloud.bounds.max.y, cloud.bounds.max.z };
        const double diag = Len(Sub(bmax, bmin));
        const double reach = std::max(Len(Sub(bmin, sf.lookAt)), Len(Sub(bmax, sf.lookAt)));
        const double farDist = 2.0 * (diag + reach) + 4.0 * demoDist + 4.0 * radius;
        if (!std::isfinite(farDist) || !(farDist > static_cast<double>(sf.nearDist))) {
            std::fprintf(stderr, "%s: the scene bounds are not finite\n", kTool);
            return kExitInput;
        }
        sf.farDist = static_cast<float>(farDist);
        const nosp::spatial::ViewDepthInterval iv = nosp::spatial::ComputeViewDepthInterval(
            OrbitCamera(sf, 0.0, sf.demoElevDeg, sf.demoDist), cloud.bounds);
        std::fprintf(stderr,
                     "robust_radius=%.9g demo_distance=%.9g demo_elevation_deg=%.4f near=%.6g far=%.6g "
                     "interval_radius=[%.6g,%.6g] interval_bounds_215=[%.6g,%.6g]\n",
                     static_cast<double>(sf.robustRadius), sf.demoDist, sf.demoElevDeg,
                     static_cast<double>(sf.nearDist), static_cast<double>(sf.farDist),
                     sf.demoDist - static_cast<double>(sf.robustRadius),
                     sf.demoDist + static_cast<double>(sf.robustRadius), static_cast<double>(iv.zNear),
                     static_cast<double>(iv.zFar));
    }

    if (!o.decodeReport.empty()) {
        if (!WriteDecodeReport(o, load, sf, haveFrame, loadSeconds)) {
            std::fprintf(stderr, "%s: cannot write %s\n", kTool, o.decodeReport.c_str());
            return kExitFail;
        }
        std::fprintf(stderr, "decode report written to %s\n", o.decodeReport.c_str());
    }

    const int res = o.res;
    nosp::render::SplatView base;
    base.width = res;
    base.height = res;
    base.nearDist = sf.nearDist;
    base.farDist = sf.farDist;
    std::vector<float> shown;

    // The decode check: six pictures with the full sort (untimed).
    if (!o.lookDir.empty()) {
        x219::TimedRaster raster;
        raster.Init(cloud.Size(), res, res, o.maxKeys);
        const std::vector<ViewRow> looks = LookViews(sf, o.lookNearScale);
        std::ofstream csv(o.lookDir + "/look_views.csv", std::ios::binary | std::ios::trunc);
        if (!csv) {
            std::fprintf(stderr, "%s: cannot write into %s\n", kTool, o.lookDir.c_str());
            return kExitFail;
        }
        WriteViewHeader(csv);
        for (const ViewRow& r : looks) {
            nosp::render::SplatView view = base;
            view.cam = r.cam;
            nosp::render::SplatRenderCounters cc{};
            if (!raster.RenderFrame(cloud, view, x219::CutSpec{}, cc, nullptr)) {
                std::fprintf(stderr, "%s: look view %lld failed to render (%llu tile keys, reserve %zu)\n", kTool,
                             r.viewId, static_cast<unsigned long long>(cc.tileKeys), o.maxKeys);
                return kExitFail;
            }
            Shown(raster.Image(), o.colourLinear, shown);
            const std::string path = o.lookDir + "/look_" + std::to_string(r.viewId) + ".f32";
            if (!WriteRaw(path, shown)) {
                std::fprintf(stderr, "%s: cannot write %s\n", kTool, path.c_str());
                return kExitFail;
            }
            WriteViewRow(csv, r, "look", 60.0 * static_cast<double>(r.viewId % kLookViews), sf.demoElevDeg,
                         LookDistance(sf, r.viewId, o.lookNearScale), std::nan(""),
                         HalfOpaqueShare(raster.Transmittance()), 0);
            std::fprintf(stderr, "look view %lld: %llu tile keys, %llu blends\n", r.viewId,
                         static_cast<unsigned long long>(cc.tileKeys), static_cast<unsigned long long>(cc.blendOps));
        }
    }

    // Camera sets: seeded candidates on the orbit, each kept only when the clutter guard holds (untimed).
    if (!o.emitViews.empty()) {
        std::vector<DV> avoidDirs;
        if (!o.avoid.empty()) {
            std::vector<ViewRow> avoidRows;
            if (!ReadViews(o.avoid, avoidRows, err)) {
                std::fprintf(stderr, "%s: %s\n", kTool, err.c_str());
                return kExitInput;
            }
            for (const ViewRow& r : avoidRows) {
                const DV d = Sub(DV{ r.cam.position.x, r.cam.position.y, r.cam.position.z },
                                 DV{ r.cam.target.x, r.cam.target.y, r.cam.target.z });
                avoidDirs.push_back(Mul(d, 1.0 / std::max(Len(d), 1e-30)));
            }
        }
        const std::size_t nBands = o.bands.size();
        std::vector<std::size_t> need(nBands, 0), have(nBands, 0);
        for (std::size_t b = 0; b < nBands; ++b) {
            need[b] = o.count / nBands + (b < o.count % nBands ? 1u : 0u);
        }
        const int gres = o.guardRes;
        x219::TimedRaster guard;
        guard.Init(cloud.Size(), gres, gres, o.maxKeys);
        nosp::render::SplatView gbase = base;
        gbase.width = gres;
        gbase.height = gres;

        std::ofstream out(o.emitViews, std::ios::binary | std::ios::trunc);
        if (!out) {
            std::fprintf(stderr, "%s: cannot write %s\n", kTool, o.emitViews.c_str());
            return kExitFail;
        }
        WriteViewHeader(out);
        std::ofstream candLog;
        if (!o.emitLog.empty()) {
            candLog.open(o.emitLog, std::ios::binary | std::ios::trunc);
            candLog << "candidate,band,azimuth_deg,elevation_deg,distance,boxes,fog_share,filled_share,result\n";
        }
        std::uint64_t state = o.seed ^ 0xA0761D6478BD642Full;
        // Three times the views needed; candidate j belongs to band j mod (number of bands).
        const std::size_t total = std::max<std::size_t>(3 * o.count, nBands);
        std::size_t accepted = 0;
        const double cosMin = std::cos(o.minAngleDeg * kPi / 180.0);
        for (std::size_t j = 0; j < total && accepted < o.count; ++j) {
            const std::size_t b = j % nBands;
            // The draws are made for every candidate, used or not, so the sequence does not depend on the guard.
            const double az = 360.0 * Unit(state);
            const double elRaw = sf.demoElevDeg - o.elevBandDeg + 2.0 * o.elevBandDeg * Unit(state);
            const double el = std::clamp(elRaw, o.elevMinDeg, 89.0);
            const double dist = o.bands[b] * sf.demoDist;
            if (have[b] >= need[b]) {
                continue;
            }
            ViewRow r;
            r.viewId = o.idBase + static_cast<long long>(accepted);
            r.band = static_cast<int>(b);
            r.cam = OrbitCamera(sf, az, el, dist);
            const char* result = "accepted";
            int boxes = 0;
            double fog = std::nan("");
            double filled = std::nan("");

            const DV pos{ r.cam.position.x, r.cam.position.y, r.cam.position.z };
            const DV dirRaw = Sub(pos, DV{ r.cam.target.x, r.cam.target.y, r.cam.target.z });
            const DV dir = Mul(dirRaw, 1.0 / std::max(Len(dirRaw), 1e-30));
            for (const DV& a : avoidDirs) {
                if (Dot(a, dir) > cosMin) {
                    result = "too_close_to_a_tuning_view";
                    break;
                }
            }
            if (std::strcmp(result, "accepted") == 0) {
                // Not inside a big splat: at most guardBoxes 3-sigma boxes hold the camera position.
                for (std::size_t i = 0; i < cloud.Size() && boxes <= o.guardBoxes; ++i) {
                    const ::BoundingBox box = nosp::render::SplatAabb(cloud, i);
                    if (r.cam.position.x >= box.min.x && r.cam.position.x <= box.max.x &&
                        r.cam.position.y >= box.min.y && r.cam.position.y <= box.max.y &&
                        r.cam.position.z >= box.min.z && r.cam.position.z <= box.max.z) {
                        ++boxes;
                    }
                }
                if (boxes > o.guardBoxes) {
                    result = "inside_a_splat";
                }
            }
            nosp::render::SplatView view = gbase;
            view.cam = r.cam;
            if (std::strcmp(result, "accepted") == 0) {
                // No fog in front of the lens: pixels made half opaque by splats nearer than a share of the demo
                // distance (a render that keeps only those splats).
                x219::CutSpec nearOnly;
                nearOnly.kind = x219::CutSpec::Kind::AbsDepth;
                nearOnly.absDepth = static_cast<float>(o.guardFogDepth * sf.demoDist);
                nosp::render::SplatRenderCounters cc{};
                if (!guard.RenderFrame(cloud, view, nearOnly, cc, nullptr)) {
                    result = "render_failed";
                } else {
                    fog = HalfOpaqueShare(guard.Transmittance());
                    if (fog >= o.guardFogShare) {
                        result = "fog_in_front";
                    }
                }
            }
            if (std::strcmp(result, "accepted") == 0) {
                nosp::render::SplatRenderCounters cc{};
                if (!guard.RenderFrame(cloud, view, x219::CutSpec{}, cc, nullptr)) {
                    result = "render_failed";
                } else {
                    filled = HalfOpaqueShare(guard.Transmittance());
                    if (filled < o.guardFilled) {
                        result = "picture_not_filled";
                    }
                }
            }
            if (candLog.is_open()) {
                candLog << j << ',' << b << ',' << Num(az) << ',' << Num(el) << ',' << Num(dist) << ',' << boxes
                        << ',' << Num(fog) << ',' << Num(filled) << ',' << result << '\n';
            }
            if (std::strcmp(result, "accepted") != 0) {
                continue;
            }
            WriteViewRow(out, r, o.setName, az, el, dist, fog, filled, boxes);
            if (!o.emitDumpDir.empty()) {
                Shown(guard.Image(), o.colourLinear, shown);
                const std::string path = o.emitDumpDir + "/view" + std::to_string(r.viewId) + ".f32";
                if (!WriteRaw(path, shown)) {
                    std::fprintf(stderr, "%s: cannot write %s\n", kTool, path.c_str());
                    return kExitFail;
                }
            }
            ++have[b];
            ++accepted;
            std::fprintf(stderr, "set %s: view %lld accepted (band %zu, candidate %zu)\n", o.setName.c_str(),
                         r.viewId, b, j);
        }
        if (accepted != o.count) {
            std::fprintf(stderr, "%s: set %s: only %zu of %zu views passed the guard in %zu candidates; a band "
                                 "cannot be filled\n",
                         kTool, o.setName.c_str(), accepted, o.count, total);
            return kExitFail;
        }
        std::fprintf(stderr, "wrote %zu poses to %s\n", accepted, o.emitViews.c_str());
    }

    std::vector<ViewRow> views;
    if (!o.views.empty()) {
        if (!ReadViews(o.views, views, err)) {
            std::fprintf(stderr, "%s: %s\n", kTool, err.c_str());
            return kExitInput;
        }
    }
    const std::size_t pixels = static_cast<std::size_t>(res) * static_cast<std::size_t>(res);
    const std::size_t pixels3 = pixels * 3;

    // The tuning sweep: the engine's own oracle per view, scalar family only (untimed).
    if (!o.tuneOut.empty()) {
        nosp::render::SplatRasterizerRef engine;
        engine.Init(cloud.Size(), res, res, o.maxKeys);
        std::ofstream out(o.tuneOut, std::ios::binary | std::ios::trunc);
        if (!out) {
            std::fprintf(stderr, "%s: cannot write %s\n", kTool, o.tuneOut.c_str());
            return kExitFail;
        }
        out << "view_id,band,cut_lo,cut_span,station,z,psnr,tile_keys,splats_after_cutoff,blend_ops,full_tile_keys,"
               "full_splats_after_frustum,full_blend_ops,ok\n";
        nosp::spatial::SplatOracleParams params;
        params.psnrFloorDb = static_cast<float>(o.floorDb);
        params.scalarStations = o.stations;
        params.runGrid = false;
        const ::Vector3 lookAt = ToV3(sf.lookAt);
        std::size_t failed = 0;
        for (std::size_t vi = 0; vi < views.size(); ++vi) {
            const ViewRow& v = views[vi];
            nosp::render::SplatView view = base;
            view.cam = v.cam;
            const nosp::spatial::SplatOracleResult r = nosp::spatial::FindOracleCutoffs(engine, cloud, view, params);
            const float cutLo = x219::CutDepth(v.cam, lookAt, sf.robustRadius, 0.0f);
            const float cutSpan = 2.0f * sf.robustRadius;
            const std::string head = std::to_string(v.viewId) + "," + std::to_string(v.band) + "," + Num(cutLo) +
                                     "," + Num(cutSpan) + ",";
            if (!r.ok) {
                ++failed;
                out << head << "-1,nan,nan,0,0,0," << r.full.tileKeys << ',' << r.full.splatsAfterFrustum << ','
                    << r.full.blendOps << ",0\n";
            } else {
                // Station -1 is the full render (no cut); the visited stations follow, far to near.
                out << head << "-1,inf," << Num(kPsnrCapDb) << ',' << r.full.tileKeys << ','
                    << r.full.splatsAfterCutoff << ',' << r.full.blendOps << ',' << r.full.tileKeys << ','
                    << r.full.splatsAfterFrustum << ',' << r.full.blendOps << ",1\n";
                for (std::size_t s = 0; s < r.stations.size(); ++s) {
                    const nosp::spatial::SplatStationRecord& st = r.stations[s];
                    const double psnr = std::isnan(st.psnrDb) ? st.psnrDb : std::min(st.psnrDb, kPsnrCapDb);
                    out << head << s << ',' << Num(st.z) << ',' << Num(psnr) << ',' << st.counters.tileKeys << ','
                        << st.counters.splatsAfterCutoff << ',' << st.counters.blendOps << ',' << r.full.tileKeys
                        << ',' << r.full.splatsAfterFrustum << ',' << r.full.blendOps << ",1\n";
                }
            }
            out.flush();
            std::fprintf(stderr, "tune: view %lld done (%zu of %zu, %zu stations, ok %d)\n", v.viewId, vi + 1,
                         views.size(), r.stations.size(), r.ok ? 1 : 0);
        }
        if (failed != 0) {
            std::fprintf(stderr, "tune: %zu views have ok 0 (a render failed or the view is degenerate)\n", failed);
        }
    }

    // Parity and quality pass (untimed).
    if (!o.qualityOut.empty()) {
        x219::TimedRaster copy;
        copy.Init(cloud.Size(), res, res, o.maxKeys);
        nosp::render::SplatRasterizerRef engine;
        engine.Init(cloud.Size(), res, res, o.maxKeys);
        std::ofstream out(o.qualityOut, std::ios::binary | std::ios::trunc);
        if (!out) {
            std::fprintf(stderr, "%s: cannot write %s\n", kTool, o.qualityOut.c_str());
            return kExitFail;
        }
        out << "view_id,band,arm,tile_keys,splats_after_frustum,splats_after_cutoff,blend_ops,psnr_vs_full,"
               "bad_pixel_share,largest_lost_region_share,lost_coverage_share,parity,equal_full,cut_z,ok\n";
        std::vector<float> fullRaw(pixels3, 0.0f), fullShown, fullT(pixels, 1.0f), armShown;
        std::vector<std::uint8_t> mask;
        std::vector<std::uint32_t> stack;
        stack.reserve(pixels);
        std::size_t failedRows = 0;
        for (std::size_t vi = 0; vi < views.size(); ++vi) {
            const ViewRow& v = views[vi];
            nosp::render::SplatView view = base;
            view.cam = v.cam;
            bool fullOk = false; // the baseline image of THIS view is in fullRaw
            for (std::size_t a = 0; a < o.arms.size(); ++a) {
                const ArmSpec& arm = o.arms[a];
                const x219::CutSpec cut = CutFor(arm, sf);
                nosp::render::SplatRenderCounters cc{};
                const bool okc = copy.RenderFrame(cloud, view, cut, cc, nullptr);
                const std::span<const float> img = copy.Image();
                const bool sized = okc && img.size() == pixels3;
                int parity = -1; // no engine twin (stop arms)
                bool oke = true;
                if (arm.engineTwin) {
                    nosp::render::SplatRenderCounters ec{};
                    oke = engine.Render(cloud, view, EngineCutoff(cut, v.cam), ec);
                    parity = (okc == oke && cc == ec && SameImage(img, engine.Image())) ? 1 : 0;
                }
                if (a == 0) {
                    fullOk = sized;
                    if (fullOk) {
                        std::copy(img.begin(), img.end(), fullRaw.begin());
                        Shown(img, o.colourLinear, fullShown);
                        const std::span<const float> tr = copy.Transmittance();
                        std::copy(tr.begin(), tr.end(), fullT.begin());
                    }
                }
                // Measures only from two images rendered now, for this view: a failed render gives nan.
                Measures m;
                bool equalFull = false;
                if (sized && fullOk) {
                    equalFull = SameImage(img, std::span<const float>(fullRaw));
                    Shown(img, o.colourLinear, armShown);
                    m = Measure(armShown, fullShown, copy.Transmittance(), fullT, res, res, o.badLevel, mask, stack);
                }
                const bool rowOk = sized && oke && fullOk;
                failedRows += rowOk ? 0u : 1u;
                out << v.viewId << ',' << v.band << ',' << arm.name << ',' << cc.tileKeys << ','
                    << cc.splatsAfterFrustum << ',' << cc.splatsAfterCutoff << ',' << cc.blendOps << ','
                    << Num(m.psnr) << ',' << Num(m.badShare) << ',' << Num(m.largestRegionShare) << ','
                    << Num(m.lostCoverageShare) << ',' << parity << ',' << (equalFull ? 1 : 0) << ','
                    << Num(CutZ(cut, v.cam)) << ',' << (rowOk ? 1 : 0) << '\n';
            }
            out.flush();
            std::fprintf(stderr, "quality: view %lld done (%zu of %zu)\n", v.viewId, vi + 1, views.size());
        }
        if (failedRows != 0) {
            std::fprintf(stderr, "quality: %zu rows have ok 0 (a render failed)\n", failedRows);
        }
        std::fprintf(stderr, "quality rows written to %s\n", o.qualityOut.c_str());
    }

    // Raw pictures for the screenshots (untimed): the shown picture of every arm, for the chosen views.
    if (!o.dumpViews.empty()) {
        x219::TimedRaster copy;
        copy.Init(cloud.Size(), res, res, o.maxKeys);
        for (const long long id : o.dumpViews) {
            const auto it = std::find_if(views.begin(), views.end(), [id](const ViewRow& r) { return r.viewId == id; });
            if (it == views.end()) {
                std::fprintf(stderr, "%s: view %lld is not in the views file\n", kTool, id);
                return kExitInput;
            }
            nosp::render::SplatView view = base;
            view.cam = it->cam;
            for (const ArmSpec& arm : o.arms) {
                nosp::render::SplatRenderCounters cc{};
                if (!copy.RenderFrame(cloud, view, CutFor(arm, sf), cc, nullptr)) {
                    std::fprintf(stderr, "%s: render failed for view %lld\n", kTool, id);
                    return kExitFail;
                }
                Shown(copy.Image(), o.colourLinear, shown);
                const std::string path = o.dumpDir + "/view" + std::to_string(id) + "_" + arm.name + ".f32";
                if (!WriteRaw(path, shown)) {
                    std::fprintf(stderr, "%s: cannot write %s\n", kTool, path.c_str());
                    return kExitFail;
                }
            }
        }
    }

    // Timed pass: per view, repeats of every arm, arms in a seeded shuffled order per (view, repeat). The rows stay
    // in memory (sized before the loop) and are written after the last frame.
    if (!o.timingOut.empty()) {
        x219::TimedRaster timed;
        timed.Init(cloud.Size(), res, res, o.maxKeys);
        std::ofstream out(o.timingOut, std::ios::binary | std::ios::trunc);
        if (!out) {
            std::fprintf(stderr, "%s: cannot write %s\n", kTool, o.timingOut.c_str());
            return kExitFail;
        }
        const std::size_t na = o.arms.size();
        std::vector<TimingRow> rows(views.size() * static_cast<std::size_t>(o.repeats) * na);
        std::vector<std::uint32_t> order(na, 0u);
        std::vector<x219::CutSpec> cuts(na);
        for (std::size_t a = 0; a < na; ++a) {
            cuts[a] = CutFor(o.arms[a], sf);
        }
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
                    x219::PartTimes t{};
                    nosp::render::SplatRenderCounters cc{};
                    const bool ok = timed.RenderFrame(cloud, view, cuts[a], cc, &t);
                    TimingRow& row = rows[nRows++];
                    row.viewId = v.viewId;
                    row.band = v.band;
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
            // Progress, between views only (never inside a frame, never between the arms of one repeat).
            std::fprintf(stderr, "time: view %lld done (%zu of %zu)\n", v.viewId, vi + 1, views.size());
        }
        out << "view_id,band,repeat,arm,total_ns,frustum_ns,emit_ns,sort_ns,blend_ns,tile_keys,ok,order_pos\n";
        for (std::size_t i = 0; i < nRows; ++i) {
            const TimingRow& row = rows[i];
            out << row.viewId << ',' << row.band << ',' << row.repeat << ',' << o.arms[row.arm].name << ','
                << row.totalNs << ',' << row.frustumNs << ',' << row.emitNs << ',' << row.sortNs << ','
                << row.blendNs << ',' << row.tileKeys << ',' << (row.ok ? 1 : 0) << ',' << row.orderPos << '\n';
        }
        std::fprintf(stderr, "timing rows written to %s (%zu frames, %zu failed, order seed %llu)\n",
                     o.timingOut.c_str(), nRows, failedFrames, static_cast<unsigned long long>(o.orderSeed));
    }

    // Pilot: seconds per full frame at this size (the figure behind the 512 or 384 choice). One warm frame per
    // view, then --pilot-frames timed ones. Uses --views when given, else the six look views.
    if (!o.pilotOut.empty()) {
        const std::vector<ViewRow> pilotViews = views.empty() ? LookViews(sf, 0.0) : views;
        x219::TimedRaster timed;
        timed.Init(cloud.Size(), res, res, o.maxKeys);
        std::vector<double> seconds;
        seconds.reserve(pilotViews.size() * static_cast<std::size_t>(o.pilotFrames));
        std::uint64_t maxKeysSeen = 0;
        for (const ViewRow& v : pilotViews) {
            nosp::render::SplatView view = base;
            view.cam = v.cam;
            for (int r = 0; r <= o.pilotFrames; ++r) {
                x219::PartTimes t{};
                nosp::render::SplatRenderCounters cc{};
                if (!timed.RenderFrame(cloud, view, x219::CutSpec{}, cc, &t)) {
                    std::fprintf(stderr, "%s: pilot render failed for view %lld (%llu tile keys, reserve %zu)\n",
                                 kTool, v.viewId, static_cast<unsigned long long>(cc.tileKeys), o.maxKeys);
                    return kExitFail;
                }
                maxKeysSeen = std::max(maxKeysSeen, cc.tileKeys);
                if (r > 0) {
                    seconds.push_back(static_cast<double>(t.t[4] - t.t[0]) * 1e-9);
                }
            }
        }
        std::sort(seconds.begin(), seconds.end());
        const double median = seconds.empty() ? std::nan("") : seconds[seconds.size() / 2];
        const double worst = seconds.empty() ? std::nan("") : seconds.back();
        std::ofstream out(o.pilotOut, std::ios::trunc);
        out << "frame_s_median=" << Num(median) << "\nframe_s_max=" << Num(worst) << "\nframes=" << seconds.size()
            << "\nviews=" << pilotViews.size() << "\nres=" << res << "\nsplats=" << cloud.Size()
            << "\nmax_tile_keys=" << maxKeysSeen << "\n";
        std::fprintf(stderr, "pilot: median %.3f s per full frame at %d x %d (%zu frames)\n", median, res, res,
                     seconds.size());
    }
    return kExitOk;
}
