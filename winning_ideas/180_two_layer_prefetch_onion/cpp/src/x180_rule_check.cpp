// nosp_x180_rule_check - idea 180: the host decisions of the two-layer cache, printed frame by frame. No GPU, no GL.
// The tests replay the same eyes through scripts/two_layer_rule.py (float32 zone test) and compare every line.
//
//   nosp_x180_rule_check --eyes FILE --mode off|arc|pf158|arc2 [--anchors K] [--zone-deg D] [--shells-per-octave S]
//                        [--store ring|lru] [--lead L] [--split C] [--share X] [--margin M] [--accel 0|1]
//                        [--keep-retired 0|1] [--pf-ahead N] [--sleep-window W] [--sleep-min N] [--sleep-frames F]
//                        [--passes P]
//                        mode arc2: [--miss-ahead 0|1] [--wide-steps N] [--zone-max-deg D] [--chain N]
//                        [--chain-frames N] [--same-frame 0|1] [--retire-miss 0|1]
//
// FILE is the tool's <out>_eyes.csv: "# rig X Y Z unit U", a header line, then "view,frame,x,y,z". The cache is reset
// per view; each view's path is walked `passes` times (cold, then warm), the decision index running on.
// Output (stdout): "view,pass,frame,run,slot,list,spare_hit,retired_hit,started,work,chunk,plist,cmp,px,py,pz", then
// "n,rx,ry,rz,zone" (prefetches started, the anchor of layer 1's run, the serving anchor's zone) and, per possible
// prefetch of the frame (4), "list,x,y,z".
// Exit codes: 0 ok, 2 usage or input error.

#include "x180_two_layer.hpp"

#include <cstdio>
#include <cstdlib>
#include <fstream>
#include <map>
#include <sstream>
#include <stdexcept>
#include <string>
#include <vector>

using namespace nosp::x180;
using nosp::x149::V3;
using nosp::x149::ZoneParams;

namespace {

[[noreturn]] void Fail(const std::string& what) { throw std::runtime_error(what); }

struct View {
    long id = 0;
    std::vector<V3> eyes;
};

std::vector<View> ReadEyes(const std::string& path, V3& rig) {
    std::ifstream in(path);
    if (!in) Fail("cannot open " + path);
    std::vector<View> views;
    std::string line;
    bool haveRig = false;
    while (std::getline(in, line)) {
        if (line.rfind("# rig", 0) == 0) {
            std::istringstream s(line.substr(5));
            if (!(s >> rig.x >> rig.y >> rig.z)) Fail("bad rig line");
            haveRig = true;
            continue;
        }
        if (line.empty() || line[0] == '#' || line[0] == 'v') continue;
        long view = 0, frame = 0;
        float x = 0, y = 0, z = 0;
        if (std::sscanf(line.c_str(), "%ld,%ld,%f,%f,%f", &view, &frame, &x, &y, &z) != 5) Fail("bad eyes line: " + line);
        // frame 0 starts a view: the flow lists its first view twice (a priming copy), as paths.read_eyes reads it
        if (views.empty() || views.back().id != view || frame == 0) views.push_back(View{ view, {} });
        views.back().eyes.push_back(V3{ x, y, z });
    }
    if (!haveRig) Fail("no rig line in " + path);
    return views;
}

} // namespace

int main(int argc, char** argv) {
    try {
        std::map<std::string, std::string> kv;
        for (int i = 1; i + 1 < argc; i += 2) {
            const std::string key = argv[i];
            if (key.rfind("--", 0) != 0) Fail("bad argument " + key);
            kv[key.substr(2)] = argv[i + 1];
        }
        if ((argc - 1) % 2 != 0) Fail("arguments come in --key value pairs");
        const auto num = [&kv](const char* k, double fallback) {
            const auto it = kv.find(k);
            return it == kv.end() ? fallback : std::strtod(it->second.c_str(), nullptr);
        };
        const auto str = [&kv](const char* k, const char* fallback) {
            const auto it = kv.find(k);
            return it == kv.end() ? std::string(fallback) : it->second;
        };
        if (kv.count("eyes") == 0) Fail("--eyes FILE is required");
        TwoCfg cfg;
        const std::string mode = str("mode", "off");
        if (mode == "off") cfg.mode = Mode::Off;
        else if (mode == "arc") cfg.mode = Mode::Arc;
        else if (mode == "pf158") cfg.mode = Mode::Pf158;
        else if (mode == "arc2") cfg.mode = Mode::Arc2;
        else Fail("--mode is off, arc, pf158 or arc2");
        cfg.K = static_cast<std::uint32_t>(num("anchors", 1));
        cfg.lru = str("store", "ring") == "lru";
        cfg.lead = static_cast<int>(num("lead", 2));
        cfg.split = static_cast<int>(num("split", 1));
        cfg.share = num("share", 0.25);
        cfg.margin = num("margin", 0.10);
        cfg.useAccel = num("accel", 1) != 0.0;
        cfg.keepRetired = num("keep-retired", 1) != 0.0;
        cfg.ahead158 = static_cast<int>(num("pf-ahead", 3));
        cfg.window = static_cast<std::uint32_t>(num("sleep-window", 64));
        cfg.minOutcomes = static_cast<std::uint32_t>(num("sleep-min", 8));
        cfg.sleepFrames = static_cast<std::uint32_t>(num("sleep-frames", 64));
        cfg.missAhead = num("miss-ahead", 0) != 0.0;
        cfg.wideSteps = static_cast<int>(num("wide-steps", 0));
        cfg.zoneMaxDeg = num("zone-max-deg", 4.0);
        cfg.chain = static_cast<std::uint32_t>(num("chain", 1));
        cfg.chainFrames = static_cast<int>(num("chain-frames", 8));
        cfg.sameFrame = num("same-frame", 0) != 0.0;
        cfg.retireMiss = num("retire-miss", 0) != 0.0;
        if (cfg.K < 1 || cfg.K > 255 || cfg.lead < 1 || cfg.split < 1 || cfg.window < 1 || cfg.minOutcomes < 1) Fail("bad settings");
        if (cfg.chain < 1 || cfg.chain > kMaxChain || cfg.chainFrames < 0 || cfg.wideSteps < 0) Fail("bad arc2 settings");
        if (cfg.mode == Mode::Arc2 && cfg.split != 1) Fail("mode arc2 needs --split 1");
        ZoneParams zone;
        zone.zoneDeg = static_cast<float>(num("zone-deg", 2.0));
        zone.shellsPerOctave = static_cast<float>(num("shells-per-octave", 2.0));
        const int passes = static_cast<int>(num("passes", 2));
        V3 rig;
        const std::vector<View> views = ReadEyes(kv["eyes"], rig);
        std::printf("view,pass,frame,run,slot,list,spare_hit,retired_hit,started,work,chunk,plist,cmp,px,py,pz,n,rx,ry,rz,zone");
        for (std::uint32_t i = 0; i < kMaxChain; ++i) std::printf(",list%u,x%u,y%u,z%u", i, i, i, i);
        std::printf("\n");
        TwoState st;
        for (const View& v : views) {
            st.Reset(cfg);
            for (int pass = 0; pass < passes; ++pass) {
                for (std::size_t k = 0; k < v.eyes.size(); ++k) {
                    const StepOut o = TwoStepAny(st, cfg, v.eyes[k], rig, zone, st.decisions++);
                    std::printf("%ld,%d,%zu,%d,%u,%u,%d,%d,%d,%d,%u,%u,%u,%.17g,%.17g,%.17g", v.id, pass, k, o.run ? 1 : 0, o.slot,
                                o.drawList, o.spareHit ? 1 : 0, o.retiredHit ? 1 : 0, o.prefetchStarted ? 1 : 0,
                                o.prefetchWork ? 1 : 0, o.chunk, o.prefetchList, o.comparisons, o.prefetchEye.x, o.prefetchEye.y,
                                o.prefetchEye.z);
                    const double servingZone = cfg.mode == Mode::Arc2 ? st.zone[o.slot] : double(zone.zoneDeg);
                    std::printf(",%u,%.17g,%.17g,%.17g,%.17g", o.started, o.runEye.x, o.runEye.y, o.runEye.z, servingZone);
                    for (std::uint32_t i = 0; i < kMaxChain; ++i)
                        std::printf(",%u,%.17g,%.17g,%.17g", o.pfList[i], o.pfEye[i].x, o.pfEye[i].y, o.pfEye[i].z);
                    std::printf("\n");
                }
            }
        }
        return 0;
    } catch (const std::exception& e) {
        std::fprintf(stderr, "[x180-rule] %s\n", e.what());
        return 2;
    }
}
