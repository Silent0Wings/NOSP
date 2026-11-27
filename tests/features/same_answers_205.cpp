// Same-answers check of idea 205's growth rule port (.ignore/implementation/plan_app_ports_180_183_205_212.md, section 205).
// GrowthRule205 plays paths 64 to 95 of the record's motion (F1_T100k_1, 32 frames each) and, frame by frame, its decisions are
// compared with the winner's own replay output (idea 205's tool, run in its record):
//   winning_ideas/_output/205_growth_rule_five_percent/full/07_timing/F1_T100k_1/run_update.csv
// Rows "path,frame,arm,rebuilt_roots,rebuilt_nodes,sah_sum,...", arms "growth" (tau 2.5, the growth rule) and "baseline"
// (the engine rule). Compared per frame: the subtrees rebuilt and their nodes (exact), and the SAH sum after the frame (the CSV
// prints 6 decimals: a difference above 1e-6 fails). Exit 0 when all match, 1 on any difference, 2 on a missing input.
//
//   SameAnswers205 [repo-root]      (default: the current folder; the inputs are read from it)
//
// Not built by this step: the main session adds the test target in CMakeLists.txt (it links the core library).
#include "nosp/features/GrowthRule205.hpp"

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <fstream>
#include <map>
#include <sstream>
#include <string>
#include <vector>

namespace {

constexpr const char* kTreeRel = "winning_ideas/_output/205_growth_rule_five_percent/full/04_tree/F1_T100k_1/tree.bin";
constexpr const char* kMotionRel = "playground/_output/205_growth_rule_five_percent/full/05_motion/F1_T100k_1/motion.bin";
constexpr const char* kCutRel = "tools/package/replay_data/205/F1_T100k_1_motion_paths64_95.bin"; // paths 64 to 95 only, when packaged
constexpr const char* kUpdateRel = "winning_ideas/_output/205_growth_rule_five_percent/full/07_timing/F1_T100k_1/run_update.csv";
constexpr double kSahTolerance = 1.0e-6; ///< the CSV's sah_sum has 6 decimals

/// One CSV row's decisions.
struct Row {
    std::uint64_t rebuiltRoots = 0;
    std::uint64_t rebuiltNodes = 0;
    double sah = 0.0;
};

/// Reads the winner's update rows into a map keyed "path:frame:arm". False with \p error on a missing or malformed file.
bool ReadUpdateCsv(const std::string& path, std::map<std::string, Row>& rows, std::string& error) {
    std::ifstream in(path);
    if (!in) {
        error = "cannot read " + path;
        return false;
    }
    std::string line;
    while (std::getline(in, line)) {
        if (line.empty() || line[0] < '0' || line[0] > '9') continue; // comments and the header
        std::vector<std::string> f;
        std::stringstream ss(line);
        std::string cell;
        while (std::getline(ss, cell, ',')) f.push_back(cell);
        if (f.size() < 6) {
            error = "malformed row in " + path + ": " + line;
            return false;
        }
        Row r;
        r.rebuiltRoots = std::stoull(f[3]);
        r.rebuiltNodes = std::stoull(f[4]);
        r.sah = std::stod(f[5]);
        rows[f[0] + ":" + f[1] + ":" + f[2]] = r;
    }
    return true;
}

} // namespace

int main(int argc, char** argv) {
    const std::string root = argc > 1 ? argv[1] : ".";
    std::map<std::string, Row> rows;
    std::string error;
    if (!ReadUpdateCsv(root + "/" + kUpdateRel, rows, error)) {
        std::fprintf(stderr, "SameAnswers205: %s\n", error.c_str());
        return 2;
    }
    // The cut (paths 64 to 95, the same frames) when it is packaged, else the full recorded motion; both give the same decisions.
    std::string motion = root + "/" + kCutRel;
    {
        std::ifstream probe(motion, std::ios::binary);
        if (!probe) motion = root + "/" + kMotionRel;
    }
    nosp::features::GrowthRule205 rule;
    if (!rule.Load(root + "/" + kTreeRel, motion, error)) {
        std::fprintf(stderr, "SameAnswers205: %s\n", error.c_str());
        return 2;
    }

    const std::size_t paths = nosp::features::GrowthRule205::kLastPath - nosp::features::GrowthRule205::kFirstPath + 1;
    const std::size_t steps = paths * rule.Frames();
    std::size_t checked = 0, missing = 0, badRoots = 0, badNodes = 0, badSah = 0;
    std::uint64_t growthRebuilds = 0, engineRebuilds = 0;
    double worstSah = 0.0;
    for (std::size_t s = 0; s < steps; ++s) {
        nosp::features::GrowthRule205::FrameUpdate u;
        if (!rule.Advance(u)) {
            std::fprintf(stderr, "SameAnswers205: the port could not advance at step %zu\n", s);
            return 2;
        }
        const std::string key = std::to_string(u.path) + ":" + std::to_string(u.frame) + ":";
        const auto growth = rows.find(key + "growth");
        const auto engine = rows.find(key + "baseline");
        if (growth == rows.end() || engine == rows.end()) {
            ++missing;
            continue;
        }
        ++checked;
        growthRebuilds += u.growthRoots;
        engineRebuilds += u.engineRebuilds;
        if (static_cast<std::uint64_t>(u.growthRoots) != growth->second.rebuiltRoots) ++badRoots;
        if (static_cast<std::uint64_t>(u.growthNodes) != growth->second.rebuiltNodes) ++badNodes;
        if (static_cast<std::uint64_t>(u.engineRebuilds) != engine->second.rebuiltRoots) ++badRoots;
        if (static_cast<std::uint64_t>(u.engineNodes) != engine->second.rebuiltNodes) ++badNodes;
        const double dg = std::fabs(u.growthSah - growth->second.sah);
        const double de = std::fabs(u.engineSah - engine->second.sah);
        worstSah = std::max(worstSah, std::max(dg, de));
        if (dg > kSahTolerance || de > kSahTolerance) ++badSah;
    }

    std::printf("SameAnswers205: %zu frames compared (paths %zu to %zu, %zu frames each)\n", checked,
                nosp::features::GrowthRule205::kFirstPath, nosp::features::GrowthRule205::kLastPath, rule.Frames());
    std::printf("  rebuilt subtrees: growth %llu, engine %llu (whole-tree rebuilds)\n",
                static_cast<unsigned long long>(growthRebuilds), static_cast<unsigned long long>(engineRebuilds));
    std::printf("  frames without a winner row: %zu\n", missing);
    std::printf("  differences: rebuilt roots %zu, rebuilt nodes %zu, SAH sum %zu (worst %.3g)\n", badRoots, badNodes, badSah,
                worstSah);
    const bool same = checked == steps && missing == 0 && badRoots == 0 && badNodes == 0 && badSah == 0;
    std::printf("%s\n", same ? "SAME ANSWERS: yes" : "SAME ANSWERS: NO");
    return same ? 0 : 1;
}
