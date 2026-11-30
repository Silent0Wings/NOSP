// nosp_x236_onion_frame - idea 236 (a check of winner 231: its onion arms timed inside a frame, with a miss and a read
// on a second visit). A copy of idea 231's tool, with the pair arms and --onion-miss added. Idea 231 is a variant of
// idea 230, itself on winner 220. The CPU tile renderer only, one thread. One scene (.ksplat file) per run.
// Plan: .ignore/implementation/plan_236_onion_models_in_frame.md (section 3.2), on
// .ignore/implementation/plan_231_splat_single_onion_cache.md (sections 3.1 and 3.6).
//
//   nosp_x236_onion_frame --scene FILE --res N --look-at x,y,z --up x,y,z --demo-pos x,y,z
//       [--rot-order wxyz|xyzw] [--colour display|linear] [--robust-radius R] [--near-frac F] [--max-keys N]
//       [--cells-depth D [--cells-out JSON] [--policy FILE] [--oracle FILE] [--onion FILE] [--model FILE] [--net FILE]]
//     --decode-report JSON                                  (header, round numbers, value sanity; untimed)
//     --look-dir DIR [--look-near-scale F]                   (six pictures: the demo camera and five orbit views;
//                                                             with F, six more from F x the demo distance)
//   --near-frac F: the near distance is F x the demo camera distance (default 0.02), never a share of the robust
//   radius (the radius is set by the background; it is the depth scale of the cut only).
//     --emit-views CSV --count N --seed S --id-base B --set NAME --bands a,b,c
//         [--elev-band DEG] [--elev-min DEG] [--avoid CSV --min-angle DEG] [--guard-res N] [--guard-fog-share F]
//         [--guard-fog-depth F] [--guard-filled F] [--guard-boxes N] [--emit-log CSV] [--emit-dump-dir DIR]
//     --views CSV
//       --reorder-check-out TXT                              (needs --cells-depth; full sort, file order against
//                                                             cell order, first 2 views; untimed)
//       --truth-out DIR --ladder a,b,.. [--truth-cellfeat 0|1]   (one ladder pass per view; untimed)
//       --infer-out TXT --infer-dump CSV [--infer-calls N]   (per part inference timing; needs --policy)
//       --zone-out DIR                                       (zone answers per view, untimed; needs --onion --model)
//       --net-dump FILE                                      (network outputs per view, untimed; needs --net)
//       --onion-miss FILE  (idea 236: the table of the pair arms miss_trees, read_trees, miss_net, read_net)
//       --arm name=spec [--arm ...]                          (the first arm must be name=none)
//       --force-route l0|l1|l2|model                         (quality pass only: forces the route of every onion arm)
//       --quality-out CSV [--bad-level F] [--keep-dump DIR]  (untimed: PSNR, lost parts, counters, parity, routes)
//       --timing-out CSV --repeats R [--order-seed S]        (timed frames)
//       --dump-views ID[,ID...] --dump-dir DIR               (raw float32 pictures, untimed)
//     --pilot-out TXT [--pilot-frames N]                     (seconds per full frame; --views or the look views)
//     --overhead-out TXT                                     (cost of one clock read)
//
// Arm spec: none (the engine's full sort, stop 0.0001, the reference) | stop:S (no cells, stop S, winner 220's
// arm for S = 0.03) | frustum:S (cells skipped by the exact box test against the frustum only) | cells:S (cache or
// model cell mask AND the exact box test, stop S) | level (stop level per view from the cache or the model) |
// both (cells and level together) | both_model (both, with the cache switched off) | oracle_both (this view's own
// measured mask and rung, a reported ceiling) | onion (one cache lookup per frame for the mask and the level, with the
// trees or the network on a miss and a write-back; the judged arm) | onion_cold (onion with its written entries cleared
// before each frame) | onion_net (onion with the network as the fall-back) | no_layers (layer 0 only, then the trees on a miss).
// Only none has an engine twin (parity 1 or 0); the others write -1.
//
// Parity: a quality row of the arm none compares the timed copy (x231::TimedRaster) with the engine's
// nosp::render::SplatRasterizerRef::Render on the same view: return value, every counter, every image float. The
// ok column is 1 only when every render of the row succeeded; a failed render never leaves an old image to be
// compared (its measures are written as nan).
//
// The two readings the plan could not confirm are switches:
//   --rot-order wxyz (default: the first stored rotation value is w) | xyzw (the last one is w)
//   --colour display (default: colour bytes are display values, used as they are) | linear (colour bytes are linear
//     light: every written picture and every quality measure uses the display-encoded picture)
//
// Timed pass: per (view, repeat) the arms run in a seeded shuffled order (SplitMix64 from --order-seed, the view
// index and the repeat; Fisher-Yates on a buffer made before the loop). The rows are kept in memory and written after
// the last frame. A failed frame is written with ok 0 and zero times. One progress line per view goes to stderr,
// between views, never inside a frame.
//
// Exit codes: 0 done, 2 bad arguments (also: an arm or mode that needs --cells-depth, --policy or --oracle that is
// not given), 3 scene, view, policy or oracle file cannot be read, 1 any other failure (also: a camera band that
// cannot be filled).
//
// The timed loop never allocates: TimedRaster::Init reserves every buffer before the first frame, and the row buffer
// and the order buffer are sized before the loop. The clock is read inside RenderFrame only (six reads per frame).

#include "nosp/Core.hpp"
#include "nosp/render/FrustumExtractor.hpp"
#include "nosp/render/SplatCloud.hpp"
#include "nosp/render/SplatRasterizerRef.hpp"
#include "nosp/spatial/ViewAlignedSplitter.hpp"

#include "x231_cells.hpp"
#include "x231_ksplat.hpp"
#include "x231_net.hpp"
#include "x231_onion.hpp"
#include "x231_policy.hpp"
#include "x231_raster.hpp"

#include <algorithm>
#include <array>
#include <bit>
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
constexpr int kWarmCalls = 20;                 // inference calls left out before the timed ones (per view)
constexpr std::size_t kMaxLadder = 8;          // x231::kMaxLadder
constexpr double kDistLogStep = 0.18232156;    // ln 1.2: the distance bin of the cache key
constexpr const char* kTool = "nosp_x236_onion_frame";

using Mask = std::array<std::uint64_t, x231::kMaskWords>;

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

/// One --arm: its name, its kind, its stop level and whether the engine can draw it (only the arm none).
struct ArmSpec {
    std::string name;
    x231::ArmKind kind = x231::ArmKind::Fixed;
    float stopT = nosp::render::kSplatSaturationT;
    bool engineTwin = false;
    int onionSlot = -1; // index into Runtime::onion for the onion kinds, -1 otherwise (set before the first frame)
    int pairId = -1;    // idea 236: the pair of a miss or read arm (0 trees, 1 network), -1 for every other arm
    int pairRole = 0;   // 0 none, 1 miss (the entry is stored inside the frame), 2 read (finds the entry of its miss arm)
};

struct Options {
    std::string scene;
    x231::RotOrder rot = x231::RotOrder::WXYZ;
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
    // cells, policy and oracle
    int cellsDepth = 0;
    std::string cellsOut;
    std::string policyPath;
    std::string oraclePath;
    std::string reorderOut;
    std::vector<float> ladder;
    std::string truthDir;
    int truthCellFeat = 0;
    std::string inferOut;
    std::string inferDump;
    int inferCalls = 200;
    // work on a view list
    std::string views;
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
    // onion cache, models, zone and network outputs
    std::string onionPath;
    std::string onionMissPath; // idea 236: the onion file without its entries, the table of the pair arms
    std::string modelPath;
    std::string netPath;
    int forceRoute = -1;          // -1 none, 0 l0, 1 l1, 2 l2, 4 model (quality pass only)
    std::string zoneOut;
    std::string netDump;
    std::string keepDump;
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

/// The cells, the policy, the oracle, the onion caches, the models and the orbit frame of this run (built or loaded
/// before the first frame; no vector here is resized after that).
struct Runtime {
    x231::Cells cells;
    x231::Policy policy;
    x231::Oracle oracle;
    x231::OrbitFrame orbit{};
    x231::Policy model;  // the two tree models of the onion cache (a 2301 file with an empty cache)
    x231::Net net;       // the one network of the onion cache (2312 file)
    std::vector<x231::OnionRuntime> onion; // one per onion arm (in arm order), then the aux slot when --infer-out or --zone-out
    int auxSlot = -1;    // index of the aux slot in onion, -1 when there is none
    int forceRoute = -1;
    bool haveCells = false;
    bool havePolicy = false;
    bool haveOracle = false;
    bool haveModel = false;
    bool haveNet = false;
};

void Usage(const char* why) {
    if (why != nullptr) {
        std::fprintf(stderr, "%s: %s\n", kTool, why);
    }
    std::fprintf(stderr,
                 "usage: %s --scene FILE --res N --look-at x,y,z --up x,y,z --demo-pos x,y,z\n"
                 "         [--rot-order wxyz|xyzw] [--colour display|linear] [--robust-radius R] [--near-frac F]\n"
                 "         [--max-keys N] [--decode-report JSON] [--look-dir DIR]\n"
                 "         [--cells-depth D [--cells-out JSON] [--policy FILE] [--oracle FILE]\n"
                 "          [--onion FILE] [--onion-miss FILE] [--model FILE] [--net FILE]]\n"
                 "         [--emit-views CSV --count N --seed S --id-base B --set NAME --bands a,b,c ...]\n"
                 "         [--views CSV [--reorder-check-out TXT | --truth-out DIR --ladder a,b,... |\n"
                 "          --infer-out TXT --infer-dump CSV | --zone-out DIR | --net-dump FILE |\n"
                 "          --arm name=none|stop:S|frustum:S|cells:S|level|both|both_model|oracle_both|\n"
                 "                 onion|onion_cold|onion_net|no_layers|miss_trees|read_trees|miss_net|read_net ...\n"
                 "          [--force-route l0|l1|l2|model]\n"
                 "          --quality-out CSV [--keep-dump DIR] | --timing-out CSV --repeats R [--order-seed S] |\n"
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

/// A stop level S with 0 < S < 1.
bool StopValue(const std::string& text, double& s) {
    return ParseDouble(text, s) && s > 0.0 && s < 1.0;
}

// Arm spec: name=spec. The name is not "none" (a reserved word for the baseline).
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
        arm.kind = x231::ArmKind::Fixed;
        arm.stopT = nosp::render::kSplatSaturationT;
        arm.engineTwin = true;
        return true;
    }
    if (spec == "level") {
        arm.kind = x231::ArmKind::Level;
        return true;
    }
    if (spec == "both") {
        arm.kind = x231::ArmKind::Both;
        return true;
    }
    if (spec == "both_model") {
        arm.kind = x231::ArmKind::BothModel;
        return true;
    }
    if (spec == "oracle_both") {
        arm.kind = x231::ArmKind::OracleBoth;
        return true;
    }
    if (spec == "onion") {
        arm.kind = x231::ArmKind::Onion;
        return true;
    }
    if (spec == "onion_cold") {
        arm.kind = x231::ArmKind::OnionCold;
        return true;
    }
    if (spec == "onion_net") {
        arm.kind = x231::ArmKind::OnionNet;
        return true;
    }
    if (spec == "no_layers") {
        arm.kind = x231::ArmKind::NoLayers;
        return true;
    }
    // Pair arms (idea 236): the miss arm stores its answer inside its frame, the read arm finds it on the next frame.
    struct Paired {
        const char* spec;
        x231::ArmKind kind;
        int pairId;
        int role;
    };
    const Paired pairs[] = { { "miss_trees", x231::ArmKind::Onion, 0, 1 },
                             { "read_trees", x231::ArmKind::Onion, 0, 2 },
                             { "miss_net", x231::ArmKind::OnionNet, 1, 1 },
                             { "read_net", x231::ArmKind::OnionNet, 1, 2 } };
    for (const Paired& p : pairs) {
        if (spec == p.spec) {
            arm.kind = p.kind;
            arm.pairId = p.pairId;
            arm.pairRole = p.role;
            return true;
        }
    }
    struct Stopped {
        const char* prefix;
        x231::ArmKind kind;
    };
    const Stopped table[] = { { "stop:", x231::ArmKind::Fixed },
                              { "frustum:", x231::ArmKind::Frustum },
                              { "cells:", x231::ArmKind::Cells } };
    for (const Stopped& row : table) {
        const std::size_t n = std::strlen(row.prefix);
        if (spec.compare(0, n, row.prefix) == 0) {
            double s = 0.0;
            if (!StopValue(spec.substr(n), s)) {
                return false;
            }
            arm.kind = row.kind;
            arm.stopT = static_cast<float>(s);
            arm.engineTwin = false;
            return true;
        }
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
                o.rot = x231::RotOrder::WXYZ;
            } else if (v == "xyzw") {
                o.rot = x231::RotOrder::XYZW;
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
        } else if (a == "--cells-depth") {
            if (!number(d)) return false;
            o.cellsDepth = static_cast<int>(d);
        } else if (a == "--cells-out") {
            if (!next(o.cellsOut)) return false;
        } else if (a == "--policy") {
            if (!next(o.policyPath)) return false;
        } else if (a == "--oracle") {
            if (!next(o.oraclePath)) return false;
        } else if (a == "--reorder-check-out") {
            if (!next(o.reorderOut)) return false;
        } else if (a == "--ladder") {
            if (!next(v)) return false;
            for (const std::string& part : Split(v, ',')) {
                double s = 0.0;
                if (!ParseDouble(part, s)) {
                    err = "bad --ladder entry '" + part + "'";
                    return false;
                }
                o.ladder.push_back(static_cast<float>(s));
            }
        } else if (a == "--truth-out") {
            if (!next(o.truthDir)) return false;
        } else if (a == "--truth-cellfeat") {
            if (!number(d)) return false;
            o.truthCellFeat = static_cast<int>(d);
        } else if (a == "--infer-out") {
            if (!next(o.inferOut)) return false;
        } else if (a == "--infer-dump") {
            if (!next(o.inferDump)) return false;
        } else if (a == "--infer-calls") {
            if (!number(d)) return false;
            o.inferCalls = static_cast<int>(d);
        } else if (a == "--views") {
            if (!next(o.views)) return false;
        } else if (a == "--arm") {
            if (!next(v)) return false;
            ArmSpec arm;
            if (!ParseArm(v, arm)) {
                err = "bad --arm '" + v +
                      "' (name=none|stop:S|frustum:S|cells:S|level|both|both_model|oracle_both|onion|onion_cold|"
                      "onion_net|no_layers|miss_trees|read_trees|miss_net|read_net)";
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
        } else if (a == "--onion") {
            if (!next(o.onionPath)) return false;
        } else if (a == "--onion-miss") {
            if (!next(o.onionMissPath)) return false;
        } else if (a == "--model") {
            if (!next(o.modelPath)) return false;
        } else if (a == "--net") {
            if (!next(o.netPath)) return false;
        } else if (a == "--force-route") {
            if (!next(v)) return false;
            if (v == "l0") {
                o.forceRoute = 0;
            } else if (v == "l1") {
                o.forceRoute = 1;
            } else if (v == "l2") {
                o.forceRoute = 2;
            } else if (v == "model") {
                o.forceRoute = 4;
            } else {
                err = "--force-route must be l0, l1, l2 or model";
                return false;
            }
        } else if (a == "--zone-out") {
            if (!next(o.zoneOut)) return false;
        } else if (a == "--net-dump") {
            if (!next(o.netDump)) return false;
        } else if (a == "--keep-dump") {
            if (!next(o.keepDump)) return false;
        } else {
            err = "unknown argument " + a;
            return false;
        }
    }
    return true;
}

/// The arms that read the onion cache (the four onion kinds).
bool IsOnionKind(x231::ArmKind k) noexcept {
    return k == x231::ArmKind::Onion || k == x231::ArmKind::OnionCold || k == x231::ArmKind::OnionNet ||
           k == x231::ArmKind::NoLayers;
}

// Argument rules that need the whole command line (returns the reason, or an empty string when valid).
std::string CheckOptions(const Options& o) {
    if (o.scene.empty()) return "--scene is required";
    const bool emit = !o.emitViews.empty();
    const bool armWork = !o.qualityOut.empty() || !o.timingOut.empty() || !o.dumpViews.empty();
    const bool cellWork = !o.truthDir.empty() || !o.inferOut.empty() || !o.reorderOut.empty() ||
                          !o.zoneOut.empty() || !o.netDump.empty();
    const bool viewWork = armWork || cellWork;
    const bool look = !o.lookDir.empty();
    const bool pilot = !o.pilotOut.empty();
    const bool renders = emit || viewWork || look || pilot;
    if (!renders && o.decodeReport.empty() && o.overheadOut.empty() && o.cellsOut.empty()) {
        return "nothing to do: give --decode-report, --look-dir, --emit-views, --cells-out or an output option";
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
    if (viewWork && o.views.empty()) {
        return "--views is required for the quality, timing, dump, truth, inference and reorder outputs";
    }
    if (armWork) {
        if (o.arms.empty()) return "at least one --arm is required";
        if (o.arms.front().kind != x231::ArmKind::Fixed || !o.arms.front().engineTwin) {
            return "the first --arm must be name=none (the baseline)";
        }
        for (std::size_t i = 0; i < o.arms.size(); ++i) {
            for (std::size_t j = i + 1; j < o.arms.size(); ++j) {
                if (o.arms[i].name == o.arms[j].name) return "arm names must be unique";
            }
        }
    }
    if (!o.timingOut.empty() && o.repeats <= 0) return "--repeats must be a positive number with --timing-out";
    if (o.forceRoute >= 0 && !o.timingOut.empty()) return "--force-route is refused with --timing-out";
    if (!o.keepDump.empty() && o.qualityOut.empty()) return "--keep-dump needs --quality-out";
    if (!o.zoneOut.empty() && (o.onionPath.empty() || o.modelPath.empty())) return "--zone-out needs --onion and --model";
    if (!o.netDump.empty() && o.netPath.empty()) return "--net-dump needs --net";
    if (!o.dumpViews.empty() && o.dumpDir.empty()) return "--dump-dir is required with --dump-views";
    if (pilot && o.pilotFrames <= 0) return "--pilot-frames must be a positive number";

    // Cells, policy and oracle.
    if (o.cellsDepth != 0 && (o.cellsDepth < 1 || o.cellsDepth > 12)) return "--cells-depth must be 1 to 12";
    const bool cellOption = !o.cellsOut.empty() || !o.policyPath.empty() || !o.oraclePath.empty() ||
                            !o.onionPath.empty() || !o.modelPath.empty() || !o.netPath.empty() || cellWork;
    if (cellOption && o.cellsDepth == 0) {
        return "--cells-out, --policy, --oracle, --onion, --model, --net, --reorder-check-out, --truth-out, "
               "--infer-out, --zone-out and --net-dump need --cells-depth";
    }
    for (const ArmSpec& a : o.arms) {
        if (a.kind == x231::ArmKind::Fixed) continue;
        if (o.cellsDepth == 0) return "arm " + a.name + " needs --cells-depth";
        const bool needsPolicy = a.kind == x231::ArmKind::Cells || a.kind == x231::ArmKind::Level ||
                                 a.kind == x231::ArmKind::Both || a.kind == x231::ArmKind::BothModel;
        if (needsPolicy && o.policyPath.empty()) return "arm " + a.name + " needs --policy";
        if (a.kind == x231::ArmKind::OracleBoth && o.oraclePath.empty()) return "arm " + a.name + " needs --oracle";
        if (IsOnionKind(a.kind)) {
            if (o.onionPath.empty()) return "arm " + a.name + " needs --onion";
            if (o.modelPath.empty()) return "arm " + a.name + " needs --model";
            if (a.kind == x231::ArmKind::OnionNet && o.netPath.empty()) return "arm " + a.name + " needs --net";
            if (a.pairId >= 0 && o.onionMissPath.empty()) return "arm " + a.name + " needs --onion-miss";
        }
    }
    // Pair arms (idea 236): refused with --force-route or --keep-dump; each (pair, role) given once; a read arm after its miss arm.
    for (std::size_t i = 0; i < o.arms.size(); ++i) {
        const ArmSpec& a = o.arms[i];
        if (a.pairId < 0) continue;
        if (o.forceRoute >= 0) return "pair arm " + a.name + " is refused with --force-route";
        if (!o.keepDump.empty()) return "pair arm " + a.name + " is refused with --keep-dump";
        for (std::size_t j = i + 1; j < o.arms.size(); ++j) {
            if (o.arms[j].pairId == a.pairId && o.arms[j].pairRole == a.pairRole) {
                return "pair arm " + a.name + " is given twice";
            }
        }
        if (a.pairRole == 2) {
            bool missFirst = false;
            for (std::size_t j = 0; j < i; ++j) {
                missFirst = missFirst || (o.arms[j].pairId == a.pairId && o.arms[j].pairRole == 1);
            }
            if (!missFirst) return "read arm " + a.name + " needs its miss arm earlier in the --arm list";
        }
    }
    if (!o.inferOut.empty()) {
        if (o.policyPath.empty()) return "--infer-out needs --policy";
        if (o.inferDump.empty()) return "--infer-dump is required with --infer-out";
        if (o.inferCalls <= 0) return "--infer-calls must be a positive number";
    }
    if (!o.truthDir.empty()) {
        if (o.ladder.empty() || o.ladder.size() > kMaxLadder) return "--truth-out needs --ladder with 1 to 8 levels";
        for (std::size_t r = 0; r < o.ladder.size(); ++r) {
            if (!(o.ladder[r] > 0.0f) || !(o.ladder[r] < 1.0f)) return "--ladder levels must be above 0 and below 1";
            if (r > 0 && !(o.ladder[r] > o.ladder[r - 1])) return "--ladder levels must rise";
        }
        if (o.truthCellFeat != 0 && o.truthCellFeat != 1) return "--truth-cellfeat must be 0 or 1";
    }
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


/// The frame arm of one spec on one view: its kind and stop level, and the cells, policy, oracle and orbit frame of
/// this run (pointers only, no allocation).
x231::FrameArm ArmFrame(const ArmSpec& arm, Runtime& rt, long long viewId) {
    x231::FrameArm fa;
    fa.cut.stopT = arm.stopT;
    fa.kind = arm.kind;
    fa.cells = rt.haveCells ? &rt.cells : nullptr;
    fa.policy = rt.havePolicy ? &rt.policy : nullptr;
    fa.oracle = rt.haveOracle ? &rt.oracle : nullptr;
    fa.frame = &rt.orbit;
    fa.viewId = viewId;
    fa.onion = arm.onionSlot >= 0 ? &rt.onion[static_cast<std::size_t>(arm.onionSlot)] : nullptr;
    fa.forceRoute = rt.forceRoute;
    return fa;
}

/// Untimed, before the frames of a view: one decision per warm onion arm, so its zone holds its entry (not with a
/// forced route). The cold arm is left out; its table is cleared before each of its frames instead.
void WarmOnionArms(const std::vector<ArmSpec>& arms, Runtime& rt, const ::Camera3D& cam) noexcept {
    if (rt.forceRoute >= 0) {
        return;
    }
    for (const ArmSpec& a : arms) {
        if (a.onionSlot < 0 || a.kind == x231::ArmKind::OnionCold || a.pairRole != 0) {
            continue;
        }
        x231::Decision dec{};
        x231::OnionInfo inf{};
        x231::OnionDecide(a.kind, rt.onion[static_cast<std::size_t>(a.onionSlot)], rt.cells, rt.orbit, cam, -1, dec,
                          inf);
    }
}

/// Untimed, before a frame of the cold onion arm: its written entries are cleared.
void ClearColdArm(const ArmSpec& a, Runtime& rt) noexcept {
    if (a.kind == x231::ArmKind::OnionCold && a.onionSlot >= 0) {
        rt.onion[static_cast<std::size_t>(a.onionSlot)].table.ResetWritten();
    }
}

/// Untimed, before the frames of a view: the written entries of every pair table are cleared (once per pair, by its miss arm).
void ResetPairs(const std::vector<ArmSpec>& arms, Runtime& rt) noexcept {
    for (const ArmSpec& a : arms) {
        if (a.pairRole == 1 && a.onionSlot >= 0) {
            rt.onion[static_cast<std::size_t>(a.onionSlot)].table.ResetWritten();
        }
    }
}

/// Untimed, after the shuffle: in each pair the miss arm is placed before its read arm (swaps the two positions).
void FixPairOrder(std::vector<std::uint32_t>& order, const std::vector<ArmSpec>& arms) noexcept {
    for (std::uint32_t m = 0; m < arms.size(); ++m) {
        if (arms[m].pairRole != 1) continue;
        for (std::uint32_t r = 0; r < arms.size(); ++r) {
            if (arms[r].pairRole != 2 || arms[r].pairId != arms[m].pairId) continue;
            std::size_t pm = 0;
            std::size_t pr = 0;
            for (std::size_t k = 0; k < order.size(); ++k) {
                if (order[k] == m) pm = k;
                if (order[k] == r) pr = k;
            }
            if (pr < pm) std::swap(order[pr], order[pm]);
        }
    }
}

/// Entries in the table of an arm after its frame (-1 for an arm without a table).
long long UsedOf(const ArmSpec& a, const Runtime& rt) noexcept {
    return a.onionSlot >= 0 ? static_cast<long long>(rt.onion[static_cast<std::size_t>(a.onionSlot)].table.Used()) : -1;
}

/// The count of decisions that the table of an arm could not store (0 for an arm without a table).
std::uint64_t StoreFullOf(const ArmSpec& a, const Runtime& rt) noexcept {
    return a.onionSlot >= 0 ? rt.onion[static_cast<std::size_t>(a.onionSlot)].storeFull : 0u;
}

/// Sets bits 0 to count-1 of a cell mask (every cell drawn).
void FillAllCells(Mask& w, std::size_t count) noexcept {
    w.fill(0u);
    for (std::size_t c = 0; c < count; ++c) {
        w[c / 64] |= std::uint64_t{ 1 } << (c % 64);
    }
}

/// The kept cells of the decision of one frame of an arm (the rows of --keep-dump). An arm that draws every cell of
/// the frame (useCells 0) writes every cell bit.
Mask KeptCells(const x231::Decision& dec, std::size_t cells) noexcept {
    Mask w{};
    if (dec.useCells) {
        std::copy(dec.keep, dec.keep + x231::kMaskWords, w.begin());
    } else {
        FillAllCells(w, cells);
    }
    return w;
}

/// The arms whose frame draws a cell subset (their keep rows go to --keep-dump).
bool DrawsSubset(x231::ArmKind k) noexcept {
    return k == x231::ArmKind::Frustum || k == x231::ArmKind::Cells || k == x231::ArmKind::Both ||
           k == x231::ArmKind::BothModel || k == x231::ArmKind::OracleBoth || IsOnionKind(k);
}

/// The decision of an arm again, untimed, after its frame (--keep-dump only). An onion arm reads its entry again (the
/// same answer as its frame, since the frame wrote it); the other arms decide again from the same inputs.
x231::Decision DecideAgain(const ArmSpec& a, Runtime& rt, const ::Camera3D& cam, const nosp::math::Frustum& fr,
                           long long viewId) {
    x231::Decision dec{};
    if (a.onionSlot >= 0) {
        x231::OnionInfo inf{};
        x231::OnionDecide(a.kind, rt.onion[static_cast<std::size_t>(a.onionSlot)], rt.cells, rt.orbit, cam,
                          rt.forceRoute, dec, inf);
    } else {
        x231::Decide(a.kind, a.stopT, rt.havePolicy ? &rt.policy : nullptr, rt.haveOracle ? &rt.oracle : nullptr,
                     rt.haveCells ? &rt.cells : nullptr, &rt.orbit, fr, cam, viewId, dec);
    }
    return dec;
}

/// The orbit frame of the scene as the policy reads it (look-at point, up, the two ground axes, demo distance).
x231::OrbitFrame OrbitOf(const SceneFrame& sf) {
    x231::OrbitFrame f;
    const DV axes[4] = { sf.lookAt, sf.up, sf.e1, sf.e2 };
    double* dst[4] = { f.lookAt, f.up, f.e1, f.e2 };
    for (int k = 0; k < 4; ++k) {
        dst[k][0] = axes[k].x;
        dst[k][1] = axes[k].y;
        dst[k][2] = axes[k].z;
    }
    f.demoDist = sf.demoDist;
    return f;
}

/// The view frustum with the square picture of the run (the same planes the raster uses).
nosp::math::Frustum FrustumOf(const ::Camera3D& cam, const nosp::render::SplatView& base) {
    return nosp::render::MakeFrustumFromCamera(cam, static_cast<float>(base.width) / static_cast<float>(base.height),
                                               base.nearDist, base.farDist);
}

/// The number of set bits of a cell mask.
std::size_t CountBits(const Mask& w) noexcept {
    std::size_t n = 0;
    for (const std::uint64_t x : w) {
        n += static_cast<std::size_t>(std::popcount(x));
    }
    return n;
}

/// The view key with the default steps, for the truth file when no policy is given (15 and 10 degrees, one distance
/// bin per ln 1.2, 2.5 degrees off axis).
std::uint32_t DefaultKey(const x231::ViewPose& p, const float f[x231::kViewFeatures]) {
    const std::uint32_t az = static_cast<std::uint32_t>(std::min(23.0, std::floor(p.azDeg / 15.0)));
    const std::uint32_t el = static_cast<std::uint32_t>(std::clamp(static_cast<int>(std::floor((p.elDeg + 90.0) / 10.0)), 0, 255));
    const std::uint32_t di = static_cast<std::uint32_t>(
        std::clamp(static_cast<int>(std::lround(static_cast<double>(f[3]) / kDistLogStep)) + 128, 0, 255));
    const std::uint32_t dir = p.offAxisDeg < 2.5
                                  ? 0u
                                  : 1u + (p.fwd[0] >= 0.0 ? 1u : 0u) + (p.fwd[1] >= 0.0 ? 2u : 0u) +
                                        (p.fwd[2] >= 0.0 ? 4u : 0u);
    return az | (el << 8) | (di << 16) | (dir << 24);
}

/// Full pictures (full sort, file or cell order as the cloud is now) of the first \p n views, untimed.
bool FullPictures(const nosp::render::SplatCloud& cloud, const nosp::render::SplatView& base,
                  const std::vector<ViewRow>& views, std::size_t n, std::size_t maxKeys,
                  std::vector<std::vector<float>>& out) {
    x231::TimedRaster raster;
    raster.Init(cloud.Size(), base.width, base.height, maxKeys, 0);
    out.assign(n, std::vector<float>());
    for (std::size_t i = 0; i < n; ++i) {
        nosp::render::SplatView view = base;
        view.cam = views[i].cam;
        nosp::render::SplatRenderCounters cc{};
        if (!raster.RenderFrame(cloud, view, x231::FrameArm{}, cc, nullptr, nullptr)) {
            return false;
        }
        const std::span<const float> img = raster.Image();
        out[i].assign(img.begin(), img.end());
    }
    return true;
}

/// Writes the reorder check: the full sort in cell order against the file order (\p before), for the first \p n views.
bool WriteReorderCheck(const Options& o, const nosp::render::SplatCloud& cloud, const nosp::render::SplatView& base,
                       const std::vector<ViewRow>& views, const std::vector<std::vector<float>>& before, std::size_t n) {
    std::vector<std::vector<float>> after;
    if (!FullPictures(cloud, base, views, n, o.maxKeys, after)) {
        return false;
    }
    double psnrMin = std::numeric_limits<double>::infinity();
    float maxAbs = 0.0f;
    for (std::size_t i = 0; i < n; ++i) {
        if (before[i].size() != after[i].size()) {
            return false;
        }
        const double p = nosp::render::Psnr(std::span<const float>(before[i]), std::span<const float>(after[i]));
        const double capped = std::isnan(p) ? p : std::min(p, kPsnrCapDb);
        if (std::isnan(capped) || capped < psnrMin) {
            psnrMin = capped;
        }
        for (std::size_t k = 0; k < before[i].size(); ++k) {
            maxAbs = std::max(maxAbs, std::fabs(before[i][k] - after[i][k]));
        }
    }
    std::ofstream out(o.reorderOut, std::ios::trunc);
    if (!out) {
        return false;
    }
    out << "views=" << n << "\npsnr_min=" << Num(psnrMin) << "\nmax_abs_diff=" << Num(static_cast<double>(maxAbs))
        << "\n";
    return static_cast<bool>(out);
}

/// The ladder pass of every view of --views: the truth file, the cell maxima and, with --truth-cellfeat 1, the cell
/// numbers. Untimed. Returns the exit code.
int RunTruth(const Options& o, const nosp::render::SplatCloud& cloud, const nosp::render::SplatView& base,
             const Runtime& rt, const std::vector<ViewRow>& views) {
    const std::size_t rungs = o.ladder.size();
    const std::size_t cells = rt.cells.count;
    const std::size_t pixels3 = static_cast<std::size_t>(base.width) * static_cast<std::size_t>(base.height) * 3;
    x231::TimedRaster raster;
    raster.Init(cloud.Size(), base.width, base.height, o.maxKeys, rungs);
    std::ofstream csv(o.truthDir + "/truth.csv", std::ios::binary | std::ios::trunc);
    std::ofstream cellMax(o.truthDir + "/cellmax.f32", std::ios::binary | std::ios::trunc);
    std::ofstream cellFeat;
    if (o.truthCellFeat != 0) {
        cellFeat.open(o.truthDir + "/cellfeat.f32", std::ios::binary | std::ios::trunc);
    }
    if (!csv || !cellMax || (o.truthCellFeat != 0 && !cellFeat)) {
        std::fprintf(stderr, "%s: cannot write into %s\n", kTool, o.truthDir.c_str());
        return kExitFail;
    }
    csv << "view_id,band,key,zkey,hit,f0,f1,f2,f3,f4,f5,f6,f7,";
    // The zone key of the onion cache: the default steps (the table has none yet at this stage of the flow).
    std::vector<x231::OnionTable> keyTable(1);
    for (std::size_t r = 0; r < rungs; ++r) {
        csv << (r > 0 ? "," : "") << "psnr_" << r;
    }
    csv << ",full_tile_keys,splats_after_frustum,splats_contributing,cells_needed,splats_in_needed_cells,"
           "cells_in_frustum,splats_in_frustum_cells,ok\n";

    std::vector<float> fullShown, rungShown;
    std::vector<float> cellMaxRow(cells), cellFeatRow(cells * static_cast<std::size_t>(x231::kCellFeatures));
    Mask inFr{};
    std::size_t failedViews = 0;
    for (const ViewRow& v : views) {
        nosp::render::SplatView view = base;
        view.cam = v.cam;
        const x231::ViewPose pose = x231::MakeViewPose(rt.orbit, v.cam);
        float f[x231::kViewFeatures];
        x231::ViewFeatures(pose, f);
        const std::uint32_t key = rt.havePolicy ? rt.policy.Key(pose) : DefaultKey(pose, f);
        const int hit = rt.havePolicy ? (rt.policy.FindKey(key) >= 0 ? 1 : 0) : -1;

        nosp::render::SplatRenderCounters cc{};
        const bool okc = raster.RenderLadder(cloud, view, std::span<const float>(o.ladder), cc);
        const std::span<const float> full = raster.Image();
        const bool sized = okc && full.size() == pixels3;
        failedViews += sized ? 0u : 1u;

        const std::uint32_t zkey = keyTable[0].ZoneKey(pose, rt.orbit);
        csv << v.viewId << ',' << v.band << ',' << key << ',' << zkey << ',' << hit;
        for (int k = 0; k < x231::kViewFeatures; ++k) {
            csv << ',' << Num(f[k]);
        }
        if (sized) {
            Shown(full, o.colourLinear, fullShown);
        }
        for (std::size_t r = 0; r < rungs; ++r) {
            double psnr = std::numeric_limits<double>::quiet_NaN();
            if (sized) {
                Shown(raster.LadderImage(r), o.colourLinear, rungShown);
                const double p = nosp::render::Psnr(std::span<const float>(rungShown), std::span<const float>(fullShown));
                psnr = std::isnan(p) ? p : std::min(p, kPsnrCapDb);
            }
            csv << ',' << Num(psnr);
        }

        // Per splat contributions: the largest of each cell, the cells that can show, and the counts of the row.
        const std::span<const float> mc = raster.MaxContribution();
        std::size_t contributing = 0;
        if (sized) {
            for (const float m : mc) {
                contributing += m > 0.0f ? 1u : 0u;
            }
        }
        x231::FrustumCells(FrustumOf(v.cam, base), rt.cells, inFr.data());
        std::size_t cellsNeeded = 0, splatsNeeded = 0, cellsInFr = 0, splatsInFr = 0;
        for (std::size_t c = 0; c < cells; ++c) {
            const std::uint32_t s0 = rt.cells.start[c];
            const std::uint32_t s1 = rt.cells.start[c + 1];
            const std::size_t count = static_cast<std::size_t>(s1 - s0);
            float best = 0.0f;
            if (sized) {
                for (std::uint32_t i = s0; i < s1; ++i) {
                    best = std::max(best, mc[i]);
                }
            }
            cellMaxRow[c] = sized ? best : std::numeric_limits<float>::quiet_NaN();
            if (sized && best > 0.0f) {
                ++cellsNeeded;
                splatsNeeded += count;
            }
            if (((inFr[c / 64] >> (c % 64)) & 1u) != 0u) {
                ++cellsInFr;
                splatsInFr += count;
            }
        }
        cellMax.write(reinterpret_cast<const char*>(cellMaxRow.data()),
                      static_cast<std::streamsize>(cells * sizeof(float)));
        if (o.truthCellFeat != 0) {
            for (std::size_t c = 0; c < cells; ++c) {
                float cf[x231::kCellFeatures];
                if (sized) {
                    x231::CellFeatures(pose, rt.orbit, rt.cells, static_cast<std::uint32_t>(c), cf);
                } else {
                    for (float& x : cf) x = std::numeric_limits<float>::quiet_NaN();
                }
                for (int k = 0; k < x231::kCellFeatures; ++k) {
                    cellFeatRow[c * static_cast<std::size_t>(x231::kCellFeatures) + static_cast<std::size_t>(k)] = cf[k];
                }
            }
            cellFeat.write(reinterpret_cast<const char*>(cellFeatRow.data()),
                           static_cast<std::streamsize>(cellFeatRow.size() * sizeof(float)));
        }
        csv << ',' << cc.tileKeys << ',' << cc.splatsAfterFrustum << ',' << contributing << ',' << cellsNeeded << ','
            << splatsNeeded << ',' << cellsInFr << ',' << splatsInFr << ',' << (sized ? 1 : 0) << '\n';
        std::fprintf(stderr, "truth: view %lld done (%s)\n", v.viewId, sized ? "ok" : "failed");
    }
    csv.flush();
    cellMax.flush();
    if (failedViews != 0) {
        std::fprintf(stderr, "truth: %zu views have ok 0 (a render failed)\n", failedViews);
    }
    return csv && cellMax && (o.truthCellFeat == 0 || cellFeat) ? kExitOk : kExitFail;
}

/// The inference timing of each part, per view (20 calls left out, then --infer-calls timed calls). Untimed for the
/// frame: it is the figure the summary reads. Returns the exit code.
int RunInfer(const Options& o, const nosp::render::SplatView& base, Runtime& rt,
             const std::vector<ViewRow>& views) {
    enum Part : std::size_t { KeyLookup, FrustumCellsPart, MaskRfPart, MaskGbtPart, LevelPart, OnionLookupPart,
                              ZoneRfPart, ZoneGbtPart, ZoneNetPart, NetForwardPart, StorePart, PartCount };
    static const char* const kPartNames[PartCount] = { "key_lookup", "frustum_cells", "mask_rf", "mask_gbt",
                                                       "level", "onion_lookup", "zone_rf", "zone_gbt", "zone_net",
                                                       "net_forward", "store" };
    const std::size_t calls = static_cast<std::size_t>(o.inferCalls);
    std::ofstream csv(o.inferDump, std::ios::binary | std::ios::trunc);
    if (!csv) {
        std::fprintf(stderr, "%s: cannot write %s\n", kTool, o.inferDump.c_str());
        return kExitFail;
    }
    csv << "view_id,key,hit,level_pred,rung_model,rf_bits,gbt_bits,frustum_bits\n";
    // The onion parts need the aux slot (--onion with --model); the network parts also need --net.
    const bool haveAux = rt.auxSlot >= 0;
    bool active[PartCount] = {};
    for (std::size_t p = 0; p < PartCount; ++p) {
        const bool onionPart = p >= OnionLookupPart;
        const bool netPart = p == ZoneNetPart || p == NetForwardPart;
        active[p] = !onionPart || haveAux;
        active[p] = active[p] && (!netPart || rt.haveNet);
    }
    std::vector<std::uint64_t> samples[PartCount];
    for (std::vector<std::uint64_t>& s : samples) {
        s.reserve(views.size() * calls);
    }
    volatile std::uint64_t sink = 0;
    Mask inFr{}, scratch{}, orr{}, allIn{};
    FillAllCells(allIn, rt.cells.count);
    x231::OnionRuntime* aux = haveAux ? &rt.onion[static_cast<std::size_t>(rt.auxSlot)] : nullptr;
    for (const ViewRow& v : views) {
        const x231::ViewPose pose = x231::MakeViewPose(rt.orbit, v.cam);
        float f[x231::kViewFeatures];
        x231::ViewFeatures(pose, f);
        const nosp::math::Frustum fr = FrustumOf(v.cam, base);
        x231::FrustumCells(fr, rt.cells, inFr.data());
        const std::uint32_t key = rt.policy.Key(pose);
        const int hit = rt.policy.FindKey(key) >= 0 ? 1 : 0;
        const float pred = rt.policy.LevelPred(f);
        const int rungModel = rt.policy.RungOf(pred);
        Mask rfKeep{}, gbtKeep{};
        rt.policy.MaskRf(f, rfKeep.data());
        rt.policy.MaskGbt(pose, rt.orbit, rt.cells, f, inFr.data(), gbtKeep.data());
        for (std::size_t w = 0; w < x231::kMaskWords; ++w) {
            gbtKeep[w] &= inFr[w];
        }
        csv << v.viewId << ',' << key << ',' << hit << ',' << Num(pred) << ',' << rungModel << ','
            << CountBits(rfKeep) << ',' << CountBits(gbtKeep) << ',' << CountBits(inFr) << '\n';

        // Each part: warm calls left out, then timed calls, one clock pair per call.
        auto timeCalls = [&](Part p, auto&& body) {
            for (int i = 0; i < kWarmCalls; ++i) {
                body();
            }
            for (std::size_t i = 0; i < calls; ++i) {
                const std::uint64_t t0 = x231::NowNs();
                body();
                samples[p].push_back(x231::NowNs() - t0);
            }
        };
        timeCalls(KeyLookup, [&] {
            sink = sink + static_cast<std::uint64_t>(rt.policy.FindKey(rt.policy.Key(pose)));
        });
        timeCalls(FrustumCellsPart, [&] {
            x231::FrustumCells(fr, rt.cells, scratch.data());
            sink = sink + scratch[0];
        });
        timeCalls(MaskRfPart, [&] {
            rt.policy.MaskRf(f, scratch.data());
            sink = sink + scratch[0];
        });
        timeCalls(MaskGbtPart, [&] {
            rt.policy.MaskGbt(pose, rt.orbit, rt.cells, f, inFr.data(), scratch.data());
            sink = sink + scratch[0];
        });
        timeCalls(LevelPart, [&] {
            const float p = rt.policy.LevelPred(f);
            sink = sink + static_cast<std::uint64_t>(rt.policy.RungOf(p));
        });

        if (aux != nullptr) {
            // The onion parts: the zone key, the table lookup, the zone answers of the models over the probes.
            const x231::OnionTable& tab = aux->table;
            const std::uint32_t zkey = tab.ZoneKey(pose, rt.orbit);
            const int np = tab.Probes();
            timeCalls(OnionLookupPart, [&] {
                sink = sink + static_cast<std::uint64_t>(tab.Find(zkey) + 1);
            });
            timeCalls(ZoneRfPart, [&] {
                orr.fill(0u);
                for (int p = 0; p < np; ++p) {
                    const x231::ViewPose pp = x231::ProbePose(tab, rt.orbit, zkey, p);
                    float fp[x231::kViewFeatures];
                    x231::ViewFeatures(pp, fp);
                    rt.model.MaskRf(fp, scratch.data());
                    for (std::size_t w = 0; w < x231::kMaskWords; ++w) {
                        orr[w] |= scratch[w];
                    }
                }
                sink = sink + orr[0];
            });
            timeCalls(ZoneGbtPart, [&] {
                orr.fill(0u);
                for (int p = 0; p < np; ++p) {
                    const x231::ViewPose pp = x231::ProbePose(tab, rt.orbit, zkey, p);
                    float fp[x231::kViewFeatures];
                    x231::ViewFeatures(pp, fp);
                    rt.model.MaskGbt(pp, rt.orbit, rt.cells, fp, allIn.data(), scratch.data());
                    for (std::size_t w = 0; w < x231::kMaskWords; ++w) {
                        orr[w] |= scratch[w];
                    }
                }
                sink = sink + orr[0];
            });
            if (rt.haveNet) {
                timeCalls(ZoneNetPart, [&] {
                    float lm = 0.0f;
                    x231::ZoneNet(*aux, rt.orbit, zkey, scratch.data(), lm);
                    sink = sink + scratch[0] + static_cast<std::uint64_t>(lm > 0.0f);
                });
                float fv[x231::kViewFeatures];
                x231::ViewFeatures(pose, fv);
                timeCalls(NetForwardPart, [&] {
                    rt.net.Forward(fv, aux->netOut.data());
                    sink = sink + static_cast<std::uint64_t>(aux->netOut[0] > 0.0f);
                });
            }
            // The store: one write of a zone entry, then the table is cleared again outside the clock.
            for (int i = 0; i < kWarmCalls; ++i) {
                static_cast<void>(aux->table.Store(zkey, 0, scratch.data()));
                aux->table.ResetWritten();
            }
            for (std::size_t i = 0; i < calls; ++i) {
                const std::uint64_t t0 = x231::NowNs();
                const bool stored = aux->table.Store(zkey, 0, scratch.data());
                samples[StorePart].push_back(x231::NowNs() - t0);
                sink = sink + static_cast<std::uint64_t>(stored);
                aux->table.ResetWritten();
            }
        }
    }
    csv.flush();

    std::ofstream out(o.inferOut, std::ios::trunc);
    if (!out) {
        std::fprintf(stderr, "%s: cannot write %s\n", kTool, o.inferOut.c_str());
        return kExitFail;
    }
    for (std::size_t p = 0; p < PartCount; ++p) {
        if (!active[p]) {
            continue; // a part left out (no onion file, or no network)
        }
        std::vector<std::uint64_t>& s = samples[p];
        std::sort(s.begin(), s.end());
        const double median = s.empty() ? std::numeric_limits<double>::quiet_NaN() : static_cast<double>(s[s.size() / 2]);
        const double worst = s.empty() ? std::numeric_limits<double>::quiet_NaN() : static_cast<double>(s.back());
        out << kPartNames[p] << "_ns_median=" << Num(median) << "\n" << kPartNames[p] << "_ns_max=" << Num(worst)
            << "\n";
    }
    out << "views=" << views.size() << "\ncalls=" << calls << "\n";
    std::fprintf(stderr, "infer: %zu views, %zu calls per part (sink %llu)\n", views.size(), calls,
                 static_cast<unsigned long long>(sink));
    return out ? kExitOk : kExitFail;
}

/// The zone answers of the models for every view of --views (untimed): zone.csv, zone_rf.u64 (the OR of the rf masks
/// over the probes, 64 words per view) and, with --net, zone_net.f32 (the largest logit over the probes, cells per
/// view). A view outside the domain gets no answer: ok 0, zero words in zone_rf.u64, nan in the other two.
int RunZone(const Options& o, Runtime& rt, const std::vector<ViewRow>& views) {
    const x231::OnionTable& tab = rt.onion[static_cast<std::size_t>(rt.auxSlot)].table;
    const std::size_t cells = rt.cells.count;
    std::ofstream csv(o.zoneOut + "/zone.csv", std::ios::binary | std::ios::trunc);
    std::ofstream rfOut(o.zoneOut + "/zone_rf.u64", std::ios::binary | std::ios::trunc);
    // zone_gbt.f32: per view and cell the largest boosted score over the probes (nan outside the domain)
    std::ofstream gbtOut(o.zoneOut + "/zone_gbt.f32", std::ios::binary | std::ios::trunc);
    std::ofstream netOut;
    if (rt.haveNet) {
        netOut.open(o.zoneOut + "/zone_net.f32", std::ios::binary | std::ios::trunc);
    }
    if (!csv || !rfOut || !gbtOut || (rt.haveNet && !netOut)) {
        std::fprintf(stderr, "%s: cannot write into %s\n", kTool, o.zoneOut.c_str());
        return kExitFail;
    }
    csv << "view_id,zkey,in_domain,probes,lvl_min,net_lvl_min,rf_bits,ok\n";
    const float nan = std::numeric_limits<float>::quiet_NaN();
    std::vector<float> netBuf(cells + 1), netMax(cells), gbtMax(cells);
    for (const ViewRow& v : views) {
        const x231::ViewPose pose = x231::MakeViewPose(rt.orbit, v.cam);
        const std::uint32_t zkey = tab.ZoneKey(pose, rt.orbit);
        const bool inDom = tab.InDomain(zkey);
        Mask rf{}, one{};
        int probes = 0;
        float lvlMin = nan, netLvlMin = nan;
        if (inDom) {
            probes = tab.Probes();
            lvlMin = std::numeric_limits<float>::infinity();
            netLvlMin = std::numeric_limits<float>::infinity();
            std::fill(netMax.begin(), netMax.end(), -std::numeric_limits<float>::infinity());
            std::fill(gbtMax.begin(), gbtMax.end(), -std::numeric_limits<float>::infinity());
            for (int p = 0; p < probes; ++p) {
                const x231::ViewPose pp = x231::ProbePose(tab, rt.orbit, zkey, p);
                float fp[x231::kViewFeatures];
                x231::ViewFeatures(pp, fp);
                lvlMin = std::min(lvlMin, rt.model.LevelPred(fp));
                rt.model.MaskRf(fp, one.data());
                for (std::size_t w = 0; w < x231::kMaskWords; ++w) {
                    rf[w] |= one[w];
                }
                for (std::size_t c = 0; c < cells; ++c) {
                    gbtMax[c] = std::max(gbtMax[c], rt.model.ScoreGbt(pp, rt.orbit, rt.cells, fp,
                                                                     static_cast<std::uint32_t>(c)));
                }
                if (rt.haveNet) {
                    rt.net.Forward(fp, netBuf.data());
                    for (std::size_t c = 0; c < cells; ++c) {
                        netMax[c] = std::max(netMax[c], netBuf[c]);
                    }
                    netLvlMin = std::min(netLvlMin, netBuf[cells]);
                }
            }
        } else {
            rf.fill(0u);
        }
        csv << v.viewId << ',' << zkey << ',' << (inDom ? 1 : 0) << ',' << probes << ',' << Num(lvlMin) << ','
            << Num(netLvlMin) << ',' << (inDom ? CountBits(rf) : 0u) << ',' << (inDom ? 1 : 0) << '\n';
        rfOut.write(reinterpret_cast<const char*>(rf.data()), static_cast<std::streamsize>(sizeof(rf)));
        if (!inDom) {
            std::fill(gbtMax.begin(), gbtMax.end(), nan);
        }
        gbtOut.write(reinterpret_cast<const char*>(gbtMax.data()), static_cast<std::streamsize>(cells * sizeof(float)));
        if (rt.haveNet) {
            if (!inDom) {
                std::fill(netMax.begin(), netMax.end(), nan);
            }
            netOut.write(reinterpret_cast<const char*>(netMax.data()),
                         static_cast<std::streamsize>(cells * sizeof(float)));
        }
    }
    csv.flush();
    rfOut.flush();
    gbtOut.flush();
    if (!csv || !rfOut || !gbtOut || (rt.haveNet && !netOut)) {
        return kExitFail;
    }
    std::fprintf(stderr, "zone: %zu views written to %s\n", views.size(), o.zoneOut.c_str());
    return kExitOk;
}

/// The network outputs at each view's own numbers (untimed): float32, one row per view of cells + 1 values.
int RunNetDump(const Options& o, const Runtime& rt, const std::vector<ViewRow>& views) {
    std::ofstream out(o.netDump, std::ios::binary | std::ios::trunc);
    if (!out) {
        std::fprintf(stderr, "%s: cannot write %s\n", kTool, o.netDump.c_str());
        return kExitFail;
    }
    std::vector<float> row(static_cast<std::size_t>(rt.net.Outputs()));
    for (const ViewRow& v : views) {
        const x231::ViewPose pose = x231::MakeViewPose(rt.orbit, v.cam);
        float f[x231::kViewFeatures];
        x231::ViewFeatures(pose, f);
        rt.net.Forward(f, row.data());
        out.write(reinterpret_cast<const char*>(row.data()), static_cast<std::streamsize>(row.size() * sizeof(float)));
    }
    out.flush();
    std::fprintf(stderr, "net dump: %zu views written to %s\n", views.size(), o.netDump.c_str());
    return out ? kExitOk : kExitFail;
}

// One timed frame, kept in memory until the loop ends.
struct TimingRow {
    long long viewId = 0;
    int band = 0;
    int repeat = 0;
    std::uint32_t arm = 0;
    std::uint32_t orderPos = 0;
    std::uint64_t totalNs = 0, decideNs = 0, frustumNs = 0, emitNs = 0, sortNs = 0, blendNs = 0;
    std::uint64_t tileKeys = 0;
    bool ok = false;
    int hit = -1;
    int rung = -1;
    std::uint32_t cellsKept = 0;
    std::uint32_t splatsWalked = 0;
    int route = -1;
    int probes = 0;
    std::uint64_t modelNs = 0;
    long long usedAfter = -1; // entries in the arm's table after the frame (-1 without a table)
    int storeFull = 0;        // 1 when the table could not store a decision during the frame
};

bool WriteDecodeReport(const Options& o, const x231::KsplatLoad& load, const SceneFrame& sf, bool haveFrame,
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
    const x231::KsplatHeader& hd = load.header;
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
        const x231::KsplatSection& sec = hd.sections[s];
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
        const std::uint64_t t0 = x231::NowNs();
        for (int i = 0; i < kReads; ++i) {
            sink = sink + x231::NowNs();
        }
        const std::uint64_t t1 = x231::NowNs();
        const double perRead = static_cast<double>(t1 - t0) / static_cast<double>(kReads);
        std::ofstream out(o.overheadOut, std::ios::trunc);
        out << "clock_read_ns_mean=" << perRead << "\nreads=" << kReads << "\n";
    }

    const std::uint64_t loadStart = x231::NowNs();
    x231::KsplatLoad load = x231::LoadKsplat(o.scene, o.rot);
    const double loadSeconds = static_cast<double>(x231::NowNs() - loadStart) * 1e-9;
    if (!load.Ok()) {
        std::fprintf(stderr, "%s: scene cannot be read: %s (%s)\n", kTool, load.error.c_str(), o.scene.c_str());
        return kExitInput;
    }
    nosp::render::SplatCloud& cloud = load.cloud;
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

    std::vector<ViewRow> views;
    if (!o.views.empty()) {
        if (!ReadViews(o.views, views, err)) {
            std::fprintf(stderr, "%s: %s\n", kTool, err.c_str());
            return kExitInput;
        }
    }

    // Cells, policy and oracle. The reorder check renders the first two views in file order before the cells reorder
    // the splats, and again after (untimed).
    Runtime rt;
    rt.orbit = OrbitOf(sf);
    if (o.cellsDepth > 0) {
        const std::size_t nCheck = std::min<std::size_t>(2, views.size());
        std::vector<std::vector<float>> before;
        if (!o.reorderOut.empty() && !FullPictures(cloud, base, views, nCheck, o.maxKeys, before)) {
            std::fprintf(stderr, "%s: reorder check: a render failed before the reorder\n", kTool);
            return kExitFail;
        }
        std::string cellErr;
        if (!x231::BuildCells(cloud, o.cellsDepth, rt.cells, cellErr)) {
            std::fprintf(stderr, "%s: cells: %s\n", kTool, cellErr.c_str());
            return kExitFail;
        }
        rt.haveCells = true;
        std::fprintf(stderr, "cells: %u cells at depth %d (%zu splats)\n", rt.cells.count, rt.cells.depth, cloud.Size());
        if (!o.cellsOut.empty()) {
            if (!x231::WriteCellsJson(rt.cells, o.cellsOut)) {
                std::fprintf(stderr, "%s: cannot write %s\n", kTool, o.cellsOut.c_str());
                return kExitFail;
            }
        }
        if (!o.reorderOut.empty() && !WriteReorderCheck(o, cloud, base, views, before, nCheck)) {
            std::fprintf(stderr, "%s: cannot write the reorder check %s\n", kTool, o.reorderOut.c_str());
            return kExitFail;
        }
        if (!o.policyPath.empty()) {
            if (!rt.policy.Load(o.policyPath, rt.cells.count, cellErr)) {
                std::fprintf(stderr, "%s: policy %s: %s\n", kTool, o.policyPath.c_str(), cellErr.c_str());
                return kExitInput;
            }
            rt.havePolicy = true;
        }
        if (!o.oraclePath.empty()) {
            if (!rt.oracle.Load(o.oraclePath, cellErr)) {
                std::fprintf(stderr, "%s: oracle %s: %s\n", kTool, o.oraclePath.c_str(), cellErr.c_str());
                return kExitInput;
            }
            rt.haveOracle = true;
        }
        if (!o.modelPath.empty()) {
            if (!rt.model.Load(o.modelPath, rt.cells.count, cellErr)) {
                std::fprintf(stderr, "%s: model %s: %s\n", kTool, o.modelPath.c_str(), cellErr.c_str());
                return kExitInput;
            }
            rt.haveModel = true;
        }
        if (!o.netPath.empty()) {
            if (!rt.net.Load(o.netPath, rt.cells.count, cellErr)) {
                std::fprintf(stderr, "%s: net %s: %s\n", kTool, o.netPath.c_str(), cellErr.c_str());
                return kExitInput;
            }
            rt.haveNet = true;
        }
        // The onion caches: one table per onion arm (its own state; no_layers loads without layer 1), and the aux
        // slot after them for the zone answers and the inference parts. Built here, before the first frame.
        std::size_t nOnion = 0;
        int pairSlot[2] = { -1, -1 }; // one table per pair: its miss and read arms share it
        for (ArmSpec& a : o.arms) {
            if (a.pairId >= 0) {
                if (pairSlot[a.pairId] < 0) pairSlot[a.pairId] = static_cast<int>(nOnion++);
                a.onionSlot = pairSlot[a.pairId];
            } else if (IsOnionKind(a.kind)) {
                a.onionSlot = static_cast<int>(nOnion++);
            }
        }
        const bool wantAux = !o.onionPath.empty() && rt.haveModel && (!o.inferOut.empty() || !o.zoneOut.empty());
        rt.onion.resize(nOnion + (wantAux ? 1u : 0u));
        auto loadSlot = [&](std::size_t slot, const std::string& path, bool dropLayer1) -> bool {
            x231::OnionRuntime& orr = rt.onion[slot];
            if (!orr.table.Load(path, rt.cells.count, dropLayer1, cellErr)) {
                std::fprintf(stderr, "%s: onion %s: %s\n", kTool, path.c_str(), cellErr.c_str());
                return false;
            }
            orr.model = rt.haveModel ? &rt.model : nullptr;
            orr.net = rt.haveNet ? &rt.net : nullptr;
            orr.netOut.assign(static_cast<std::size_t>(rt.cells.count) + 1u, 0.0f);
            return true;
        };
        for (const ArmSpec& a : o.arms) {
            if (a.onionSlot < 0 || a.pairRole == 2) {
                continue; // a read arm shares the table that its miss arm loads
            }
            const std::string& path = a.pairId >= 0 ? o.onionMissPath : o.onionPath;
            if (!loadSlot(static_cast<std::size_t>(a.onionSlot), path, a.kind == x231::ArmKind::NoLayers)) {
                return kExitInput;
            }
        }
        if (wantAux) {
            rt.auxSlot = static_cast<int>(nOnion);
            if (!loadSlot(nOnion, o.onionPath, false)) {
                return kExitInput;
            }
        }
        rt.forceRoute = o.forceRoute;
    }

    // The decode check: six pictures with the full sort (untimed).
    if (!o.lookDir.empty()) {
        x231::TimedRaster raster;
        raster.Init(cloud.Size(), res, res, o.maxKeys, 0);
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
            if (!raster.RenderFrame(cloud, view, x231::FrameArm{}, cc, nullptr, nullptr)) {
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
        x231::TimedRaster guard;
        guard.Init(cloud.Size(), gres, gres, o.maxKeys, 0);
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
        // Up to twenty times the views needed (avoid sets from ideas 219, 220 and earlier sets reject over half of
        // random candidates before the clutter guard); candidate j belongs to band j mod (number of bands).
        const std::size_t total = std::max<std::size_t>(20 * o.count, nBands);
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
                x231::FrameArm nearOnly;
                nearOnly.cut.absDepth = static_cast<float>(o.guardFogDepth * sf.demoDist);
                nosp::render::SplatRenderCounters cc{};
                if (!guard.RenderFrame(cloud, view, nearOnly, cc, nullptr, nullptr)) {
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
                if (!guard.RenderFrame(cloud, view, x231::FrameArm{}, cc, nullptr, nullptr)) {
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

    const std::size_t pixels = static_cast<std::size_t>(res) * static_cast<std::size_t>(res);
    const std::size_t pixels3 = pixels * 3;

    // Truth pass, inference timing (untimed for the frame; both need the cells, the second the policy too).
    if (!o.truthDir.empty()) {
        const int code = RunTruth(o, cloud, base, rt, views);
        if (code != kExitOk) {
            return code;
        }
    }
    if (!o.inferOut.empty()) {
        const int code = RunInfer(o, base, rt, views);
        if (code != kExitOk) {
            return code;
        }
    }
    if (!o.zoneOut.empty()) {
        const int code = RunZone(o, rt, views);
        if (code != kExitOk) {
            return code;
        }
    }
    if (!o.netDump.empty()) {
        const int code = RunNetDump(o, rt, views);
        if (code != kExitOk) {
            return code;
        }
    }

    // Parity and quality pass (untimed).
    if (!o.qualityOut.empty()) {
        x231::TimedRaster copy;
        copy.Init(cloud.Size(), res, res, o.maxKeys, 0);
        nosp::render::SplatRasterizerRef engine;
        engine.Init(cloud.Size(), res, res, o.maxKeys);
        std::ofstream out(o.qualityOut, std::ios::binary | std::ios::trunc);
        if (!out) {
            std::fprintf(stderr, "%s: cannot write %s\n", kTool, o.qualityOut.c_str());
            return kExitFail;
        }
        out << "view_id,band,arm,tile_keys,splats_after_frustum,splats_after_cutoff,blend_ops,psnr_vs_full,bad_pixel_share,largest_lost_region_share,lost_coverage_share,parity,equal_full,cut_z,ok,hit,rung,cells_kept,splats_walked,route,probes,used_after,store_full\n";
        std::vector<float> fullRaw(pixels3, 0.0f), fullShown, fullT(pixels, 1.0f), armShown;
        std::vector<std::uint8_t> mask;
        std::vector<std::uint32_t> stack;
        stack.reserve(pixels);
        // --keep-dump: one file per arm that draws a cell subset (rows of --views order, 64 words each).
        std::vector<std::ofstream> keepFiles(o.arms.size());
        if (!o.keepDump.empty()) {
            for (std::size_t a = 0; a < o.arms.size(); ++a) {
                if (!DrawsSubset(o.arms[a].kind)) {
                    continue;
                }
                keepFiles[a].open(o.keepDump + "/keep_" + o.arms[a].name + ".u64", std::ios::binary | std::ios::trunc);
                if (!keepFiles[a]) {
                    std::fprintf(stderr, "%s: cannot write into %s\n", kTool, o.keepDump.c_str());
                    return kExitFail;
                }
            }
        }
        std::size_t failedRows = 0;
        for (std::size_t vi = 0; vi < views.size(); ++vi) {
            const ViewRow& v = views[vi];
            nosp::render::SplatView view = base;
            view.cam = v.cam;
            bool fullOk = false; // the baseline image of THIS view is in fullRaw
            WarmOnionArms(o.arms, rt, v.cam);
            ResetPairs(o.arms, rt);
            for (std::size_t a = 0; a < o.arms.size(); ++a) {
                const ArmSpec& arm = o.arms[a];
                ClearColdArm(arm, rt);
                const x231::FrameArm fa = ArmFrame(arm, rt, v.viewId);
                const std::uint64_t full0 = StoreFullOf(arm, rt);
                nosp::render::SplatRenderCounters cc{};
                x231::FrameInfo info{};
                const bool okc = copy.RenderFrame(cloud, view, fa, cc, nullptr, &info);
                const long long usedAfter = UsedOf(arm, rt);
                const int storeFull = StoreFullOf(arm, rt) > full0 ? 1 : 0;
                const std::span<const float> img = copy.Image();
                const bool sized = okc && img.size() == pixels3;
                int parity = -1; // no engine twin (every arm but none)
                bool oke = true;
                if (arm.engineTwin) {
                    nosp::render::SplatRenderCounters ec{};
                    oke = engine.Render(cloud, view, nosp::render::DepthCutoff::MakeNone(), ec);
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
                    << "inf" << ',' << (rowOk ? 1 : 0) << ',' << info.hit << ',' << info.rung << ','
                    << info.cellsKept << ',' << info.splatsWalked << ',' << info.route << ',' << info.probes << ',' << usedAfter << ',' << storeFull << '\n';
                if (keepFiles[a].is_open()) {
                    // The kept cells of this frame, decided again untimed (the same answer as the frame).
                    const x231::Decision dec = DecideAgain(arm, rt, v.cam, FrustumOf(v.cam, base), v.viewId);
                    const Mask kept = KeptCells(dec, rt.cells.count);
                    keepFiles[a].write(reinterpret_cast<const char*>(kept.data()),
                                       static_cast<std::streamsize>(sizeof(Mask)));
                }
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
        x231::TimedRaster copy;
        copy.Init(cloud.Size(), res, res, o.maxKeys, 0);
        for (const long long id : o.dumpViews) {
            const auto it = std::find_if(views.begin(), views.end(), [id](const ViewRow& r) { return r.viewId == id; });
            if (it == views.end()) {
                std::fprintf(stderr, "%s: view %lld is not in the views file\n", kTool, id);
                return kExitInput;
            }
            nosp::render::SplatView view = base;
            view.cam = it->cam;
            WarmOnionArms(o.arms, rt, it->cam);
            ResetPairs(o.arms, rt);
            for (const ArmSpec& arm : o.arms) {
                nosp::render::SplatRenderCounters cc{};
                ClearColdArm(arm, rt);
                if (!copy.RenderFrame(cloud, view, ArmFrame(arm, rt, id), cc, nullptr, nullptr)) {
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
        x231::TimedRaster timed;
        timed.Init(cloud.Size(), res, res, o.maxKeys, 0);
        std::ofstream out(o.timingOut, std::ios::binary | std::ios::trunc);
        if (!out) {
            std::fprintf(stderr, "%s: cannot write %s\n", kTool, o.timingOut.c_str());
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
            WarmOnionArms(o.arms, rt, v.cam);
            for (int r = 0; r < o.repeats; ++r) {
                ResetPairs(o.arms, rt);
                ShuffleArmOrder(order, o.orderSeed, vi, r);
                FixPairOrder(order, o.arms);
                for (std::size_t k = 0; k < na; ++k) {
                    const std::uint32_t a = order[k];
                    x231::PartTimes t{};
                    x231::FrameInfo info{};
                    nosp::render::SplatRenderCounters cc{};
                    ClearColdArm(o.arms[a], rt);
                    const std::uint64_t full0 = StoreFullOf(o.arms[a], rt);
                    const bool ok = timed.RenderFrame(cloud, view, ArmFrame(o.arms[a], rt, v.viewId), cc, &t, &info);
                    TimingRow& row = rows[nRows++];
                    row.viewId = v.viewId;
                    row.band = v.band;
                    row.repeat = r;
                    row.arm = a;
                    row.orderPos = static_cast<std::uint32_t>(k);
                    row.tileKeys = cc.tileKeys;
                    row.hit = info.hit;
                    row.rung = info.rung;
                    row.cellsKept = info.cellsKept;
                    row.splatsWalked = info.splatsWalked;
                    row.route = info.route;
                    row.probes = info.probes;
                    row.modelNs = info.modelNs;
                    row.usedAfter = UsedOf(o.arms[a], rt);
                    row.storeFull = StoreFullOf(o.arms[a], rt) > full0 ? 1 : 0;
                    // A failed frame returns before its last stamps: its times stay zero (no wrapped difference).
                    const bool stamped = ok && t.t[1] >= t.t[0] && t.t[2] >= t.t[1] && t.t[3] >= t.t[2] &&
                                         t.t[4] >= t.t[3] && t.t[5] >= t.t[4];
                    row.ok = stamped;
                    if (stamped) {
                        row.totalNs = t.t[5] - t.t[0];
                        row.decideNs = t.t[1] - t.t[0];
                        row.frustumNs = t.t[2] - t.t[1];
                        row.emitNs = t.t[3] - t.t[2];
                        row.sortNs = t.t[4] - t.t[3];
                        row.blendNs = t.t[5] - t.t[4];
                    } else {
                        ++failedFrames;
                    }
                }
            }
            // Progress, between views only (never inside a frame, never between the arms of one repeat).
            std::fprintf(stderr, "time: view %lld done (%zu of %zu)\n", v.viewId, vi + 1, views.size());
        }
        out << "view_id,band,repeat,arm,total_ns,decide_ns,frustum_ns,emit_ns,sort_ns,blend_ns,tile_keys,ok,order_pos,hit,rung,cells_kept,splats_walked,route,probes,model_ns,used_after,store_full\n";
        for (std::size_t i = 0; i < nRows; ++i) {
            const TimingRow& row = rows[i];
            out << row.viewId << ',' << row.band << ',' << row.repeat << ',' << o.arms[row.arm].name << ','
                << row.totalNs << ',' << row.decideNs << ',' << row.frustumNs << ',' << row.emitNs << ','
                << row.sortNs << ',' << row.blendNs << ',' << row.tileKeys << ',' << (row.ok ? 1 : 0) << ','
                << row.orderPos << ',' << row.hit << ',' << row.rung << ',' << row.cellsKept << ','
                << row.splatsWalked << ',' << row.route << ',' << row.probes << ',' << row.modelNs << ',' << row.usedAfter << ',' << row.storeFull << '\n';
        }
        std::fprintf(stderr, "timing rows written to %s (%zu frames, %zu failed, order seed %llu)\n",
                     o.timingOut.c_str(), nRows, failedFrames, static_cast<unsigned long long>(o.orderSeed));
    }

    // Pilot: seconds per full frame at this size (the figure behind the 512 or 384 choice). One warm frame per
    // view, then --pilot-frames timed ones. Uses --views when given, else the six look views.
    if (!o.pilotOut.empty()) {
        const std::vector<ViewRow> pilotViews = views.empty() ? LookViews(sf, 0.0) : views;
        x231::TimedRaster timed;
        timed.Init(cloud.Size(), res, res, o.maxKeys, 0);
        std::vector<double> seconds;
        seconds.reserve(pilotViews.size() * static_cast<std::size_t>(o.pilotFrames));
        std::uint64_t maxKeysSeen = 0;
        for (const ViewRow& v : pilotViews) {
            nosp::render::SplatView view = base;
            view.cam = v.cam;
            for (int r = 0; r <= o.pilotFrames; ++r) {
                x231::PartTimes t{};
                nosp::render::SplatRenderCounters cc{};
                if (!timed.RenderFrame(cloud, view, x231::FrameArm{}, cc, &t, nullptr)) {
                    std::fprintf(stderr, "%s: pilot render failed for view %lld (%llu tile keys, reserve %zu)\n",
                                 kTool, v.viewId, static_cast<unsigned long long>(cc.tileKeys), o.maxKeys);
                    return kExitFail;
                }
                maxKeysSeen = std::max(maxKeysSeen, cc.tileKeys);
                if (r > 0) {
                    seconds.push_back(static_cast<double>(t.t[5] - t.t[0]) * 1e-9);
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
