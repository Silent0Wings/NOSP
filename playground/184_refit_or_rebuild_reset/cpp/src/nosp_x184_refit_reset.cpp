// nosp_x184_refit_reset - idea 184 (refit or rebuild with features that reset on rebuild; retry of loser 118): the time of
// one tree update over a moving-object path, single thread, for the timed arms, plus untimed replays and the label dump.
// Plan: .ignore/implementation/plan_184_refit_or_rebuild_reset.md, sections 3 to 6 and 9.
//
//   nosp_x184_refit_reset --self-check
//   nosp_x184_refit_reset --tree FILE --motion FILE --arm NAME=SPEC... --path-ids a,b,c --warmup W --repeats R
//                         --order-seed S --max-root-depth D --out PREFIX [--profile] [--tau-replay] [--allow-battery]
//   nosp_x184_refit_reset --dump --tree FILE --motion FILE --path-ids a,b,c --thresholds t1,t2,t3
//                         --max-root-depth D --out PREFIX
//
// SPEC is one of: baseline | always_refit | always_rebuild | interval:K | growth:TAU | learned:WEIGHTS_FILE:TAU | oracle:R
// always_rebuild and oracle are replay only (never timed). The learned arm reads its 7 features from its own live tree, its
// score is the MLP output (WEIGHTS_FILE, see x184_tree.hpp), and the candidates whose score is above TAU are the rebuild roots.
// Growth: a candidate is a root when its box area is above TAU times its area at its last rebuild. Oracle: a candidate is a
// root when its refit SAH is above R times the SAH of a fresh split of its groups (replay only, untimed).
//
// Timing: each (round, path, arm) is one timed block: the path's frames run K times (K per path, chosen before the rounds so
// that every timed arm's block lasts at least 5 ms), and the block time is the sum of the K runs' update times. The reset of
// the tree before each run is outside the timer. Output: PREFIX_timing.csv (per path and timed arm: median and minimum block
// time over the timed rounds), PREFIX_update.csv (per path, frame and arm, from one untimed replay: rebuilt roots and nodes,
// the SAH sum after the update, and the min and max score of the candidates), and with --profile PREFIX_profile.csv (per
// path and timed arm: the phase timers of one pass of K runs). --tau-replay marks the header as a calibration replay (same
// CSVs). --dump writes PREFIX_rows.csv: per threshold (growth rule), path, frame and candidate, the 7 features from the live
// tree, the refit SAH of the candidate's subtree, the SAH of a fresh split of the same groups (a scratch copy), and the target
// log(refit / fresh).
// Exit codes: 0 written, 1 error, 2 bad input or usage, 3 on battery without --allow-battery.
//
// The tree and its update live in x184_tree.hpp/.cpp. The AC-power check is src/tools/PowerStatusWin.cpp, compiled by path.

#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <random>
#include <span>
#include <stdexcept>
#include <string>
#include <utility>
#include <vector>

#include "PowerStatus.hpp"
#include "x184_tree.hpp"

namespace {

using nosp::x184::Mlp;
using nosp::x184::Scratch;
using nosp::x184::Shape;
using nosp::x184::Tree;

constexpr const char* kTag = "[x184_refit_reset]";
constexpr double kSahFactor = 1.2;     // the engine rule's rebuild factor: rebuild the whole tree past 1.2 x the last rebuild's SAH
constexpr double kBlockNs = 5.0e6;     // every timed block lasts at least 5 ms (K runs of the path)
constexpr std::size_t kMaxOrderDraws = 100000;
constexpr std::size_t kBoxFloats = 6;
constexpr std::size_t kIn = Mlp::kIn;  // the features per candidate

enum class Kind { Baseline, AlwaysRefit, AlwaysRebuild, Interval, Growth, Learned, Oracle };

struct Args {
    std::string tree;
    std::string motion;
    std::string out;
    std::vector<std::string> arms;  // "NAME=SPEC"
    std::vector<std::size_t> path_ids;
    std::vector<double> thresholds;  // --dump: the growth thresholds
    std::size_t warmup = 5;
    std::size_t repeats = 150;
    std::uint32_t order_seed = 0;
    std::int32_t max_root_depth = 4;
    bool allow_battery = false;
    bool self_check = false;
    bool dump = false;
    bool tau_replay = false;
    bool profile = false;
};

struct Motion {
    std::size_t paths = 0;
    std::size_t frames = 0;
    std::size_t groups = 0;
    std::vector<float> boxes;  // (paths, frames, groups, 6)
};

struct ArmSpec {
    std::string name;
    Kind kind = Kind::Baseline;
    float tau = 0.0f;          // growth: area ratio; learned: score threshold; oracle: fresh-split ratio
    std::int32_t interval = 0;
    bool replay_only = false;  // untimed: always_rebuild and oracle
    int family = 0;            // the order rule keeps two draws of one family apart; baseline_b shares baseline's family
    Mlp net;                   // learned only
};

struct ArmState {
    Tree tree;
    Tree fresh;                       // scratch copy for the fresh-split SAH (oracle and dump)
    double sah_at_rebuild = 0.0;      // baseline
    std::vector<double> prev_centre;  // 3 per candidate: the centres at the end of the previous frame
    std::vector<double> prev_area;    // per candidate: the box area at the end of the previous frame
    std::vector<double> ref_area;     // per candidate: the box area at its last rebuild (reset under a rebuilt root)
    std::vector<double> ref_diag;     // per candidate: the box diagonal at its last rebuild (reset under a rebuilt root)
    std::vector<double> ref_frame;    // per candidate: the frame number at its last rebuild (reset under a rebuilt root)
};

/// Phase timers of the profile pass (nanoseconds, summed over the K runs of one path and arm).
struct Phases {
    std::uint64_t refit = 0;
    std::uint64_t sah_terms = 0;
    std::uint64_t features = 0;
    std::uint64_t inference = 0;
    std::uint64_t roots = 0;
    std::uint64_t rebuild = 0;
    std::uint64_t second_refit = 0;
};

/// Per update, reused: the per-candidate work arrays and the phase timers (only read when profile is on).
struct Work {
    std::vector<double> area;
    std::vector<double> moved;
    std::vector<float> feat;  // 7 per candidate
    std::vector<float> keep;
    Phases ph;
    bool profile = false;
};

struct Outcome {
    std::size_t roots = 0;
    std::size_t nodes = 0;
    double sah_sum = 0.0;  // filled by the replay only
    float score_min = 0.0f;
    float score_max = 0.0f;
};

[[noreturn]] void Usage(const std::string& why) {
    throw std::invalid_argument(why);
}

std::uint64_t NowNs() {
    return static_cast<std::uint64_t>(std::chrono::duration_cast<std::chrono::nanoseconds>(
        std::chrono::steady_clock::now().time_since_epoch()).count());
}

/// Phase timer: adds the time since \p from to \p slot when on, and returns the new mark (0 when off).
inline std::uint64_t Lap(bool on, std::uint64_t& slot, std::uint64_t from) {
    if (!on) return 0;
    const std::uint64_t now = NowNs();
    slot += now - from;
    return now;
}

std::vector<std::size_t> ParseList(const std::string& v) {
    std::vector<std::size_t> out;
    std::size_t start = 0;
    while (start <= v.size()) {
        const auto comma = v.find(',', start);
        const std::string item = v.substr(start, comma == std::string::npos ? std::string::npos : comma - start);
        if (!item.empty()) out.push_back(std::strtoull(item.c_str(), nullptr, 10));
        if (comma == std::string::npos) break;
        start = comma + 1;
    }
    return out;
}

Args ParseArgs(int argc, char** argv) {
    Args a;
    for (int i = 1; i < argc; ++i) {
        const std::string flag = argv[i];
        auto next = [&]() -> std::string {
            if (i + 1 >= argc) Usage("missing value after " + flag);
            return argv[++i];
        };
        if (flag == "--self-check") a.self_check = true;
        else if (flag == "--dump") a.dump = true;
        else if (flag == "--tau-replay") a.tau_replay = true;
        else if (flag == "--profile") a.profile = true;
        else if (flag == "--tree") a.tree = next();
        else if (flag == "--motion") a.motion = next();
        else if (flag == "--out") a.out = next();
        else if (flag == "--allow-battery") a.allow_battery = true;
        else if (flag == "--warmup") a.warmup = std::strtoull(next().c_str(), nullptr, 10);
        else if (flag == "--repeats") a.repeats = std::strtoull(next().c_str(), nullptr, 10);
        else if (flag == "--order-seed") a.order_seed = static_cast<std::uint32_t>(std::strtoul(next().c_str(), nullptr, 10));
        else if (flag == "--max-root-depth") a.max_root_depth = static_cast<std::int32_t>(std::strtol(next().c_str(), nullptr, 10));
        else if (flag == "--arm") a.arms.push_back(next());
        else if (flag == "--path-ids") {
            a.path_ids = ParseList(next());
        } else if (flag == "--thresholds") {
            const std::string v = next();
            std::size_t start = 0;
            while (start <= v.size()) {
                const auto comma = v.find(',', start);
                const std::string item = v.substr(start, comma == std::string::npos ? std::string::npos : comma - start);
                if (!item.empty()) a.thresholds.push_back(std::strtod(item.c_str(), nullptr));
                if (comma == std::string::npos) break;
                start = comma + 1;
            }
        } else {
            Usage("unknown flag " + flag);
        }
    }
    return a;
}

Motion LoadMotion(const std::string& path) {
    std::FILE* f = std::fopen(path.c_str(), "rb");
    if (f == nullptr) throw std::runtime_error("cannot open motion file " + path);
    std::int32_t head[3] = { 0, 0, 0 };
    if (std::fread(head, sizeof(std::int32_t), 3, f) != 3 || head[0] <= 0 || head[1] <= 0 || head[2] <= 0) {
        std::fclose(f);
        throw std::runtime_error("motion file " + path + " has no valid (paths, frames, groups) header");
    }
    Motion m;
    m.paths = static_cast<std::size_t>(head[0]);
    m.frames = static_cast<std::size_t>(head[1]);
    m.groups = static_cast<std::size_t>(head[2]);
    m.boxes.resize(m.paths * m.frames * m.groups * kBoxFloats);
    const bool ok = std::fread(m.boxes.data(), sizeof(float), m.boxes.size(), f) == m.boxes.size();
    std::fclose(f);
    if (!ok) throw std::runtime_error("motion file " + path + " is short");
    return m;
}

ArmSpec ParseArm(const std::string& text, const std::vector<std::string>& earlier_names, const std::vector<ArmSpec>& earlier) {
    const auto eq = text.find('=');
    if (eq == std::string::npos) Usage("--arm wants NAME=SPEC, got " + text);
    ArmSpec a;
    a.name = text.substr(0, eq);
    const std::string spec = text.substr(eq + 1);
    if (spec == "baseline") {
        a.kind = Kind::Baseline;
    } else if (spec == "always_refit") {
        a.kind = Kind::AlwaysRefit;
    } else if (spec == "always_rebuild") {
        a.kind = Kind::AlwaysRebuild;
        a.replay_only = true;
    } else if (spec.rfind("interval:", 0) == 0) {
        a.kind = Kind::Interval;
        a.interval = static_cast<std::int32_t>(std::strtol(spec.c_str() + 9, nullptr, 10));
        if (a.interval < 1) Usage("interval wants a count of at least 1, got " + spec);
    } else if (spec.rfind("growth:", 0) == 0) {
        a.kind = Kind::Growth;
        a.tau = std::strtof(spec.c_str() + 7, nullptr);
        if (!(a.tau > 0.0f)) Usage("growth wants a threshold above 0, got " + spec);
    } else if (spec.rfind("learned:", 0) == 0) {
        const std::string rest = spec.substr(8);
        const auto colon = rest.rfind(':');  // the weights path may hold a drive colon; the tau follows the last one
        if (colon == std::string::npos) Usage("learned arm wants learned:WEIGHTS_FILE:TAU, got " + spec);
        a.kind = Kind::Learned;
        a.tau = std::strtof(rest.c_str() + colon + 1, nullptr);
        nosp::x184::LoadMlp(rest.substr(0, colon), a.net);
    } else if (spec.rfind("oracle:", 0) == 0) {
        a.kind = Kind::Oracle;
        a.replay_only = true;
        a.tau = std::strtof(spec.c_str() + 7, nullptr);
        if (!(a.tau > 0.0f)) Usage("oracle wants a ratio above 0, got " + spec);
    } else {
        Usage("arm spec must be baseline, always_refit, always_rebuild, interval:K, growth:TAU, learned:WEIGHTS:TAU or "
              "oracle:R, got " + spec);
    }
    // baseline_b is the A/A twin of baseline (and growth_b of growth): the same family, so the order rule never draws the
    // two back to back.
    a.family = -1;
    if (a.name.size() > 2 && a.name.compare(a.name.size() - 2, 2, "_b") == 0) {
        const std::string twin = a.name.substr(0, a.name.size() - 2);
        for (std::size_t i = 0; i < earlier_names.size(); ++i) {
            if (earlier_names[i] == twin) a.family = earlier[i].family;
        }
    }
    return a;
}

// ---- order (idea 80's rule as idea 92 copies it) -------------------------------------------------------------------

/// One block order for one path and round: a shuffle, redrawn until no two arms of one family are adjacent and the first is
/// not the family of the previous block's arm (\p previous, -1 for none, carried across paths and rounds).
std::vector<std::size_t> DrawOrder(std::mt19937& rng, const std::vector<int>& families, int previous) {
    const std::size_t n = families.size();
    std::vector<std::size_t> order(n);
    for (std::size_t attempt = 0; attempt < kMaxOrderDraws; ++attempt) {
        for (std::size_t i = 0; i < n; ++i) order[i] = i;
        for (std::size_t i = n; i > 1; --i) std::swap(order[i - 1], order[rng() % i]);
        bool ok = families[order[0]] != previous;
        for (std::size_t k = 1; ok && k < n; ++k) ok = families[order[k]] != families[order[k - 1]];
        if (ok) return order;
    }
    throw std::runtime_error("no arm order keeps the arms of one family apart");
}

std::uint32_t MixSeed(std::uint32_t seed, std::size_t round, std::size_t path_slot) {
    std::uint64_t h = static_cast<std::uint64_t>(seed) * 0x9E3779B97F4A7C15ull;
    h ^= static_cast<std::uint64_t>(round) * 0xBF58476D1CE4E5B9ull;
    h ^= static_cast<std::uint64_t>(path_slot) * 0x94D049BB133111EBull;
    return static_cast<std::uint32_t>(h ^ (h >> 32));
}

// ---- box helpers ---------------------------------------------------------------------------------------------------------

/// The surface area of node k's box.
double BoxSah(const Tree& t, std::size_t k) {
    const double dx = std::max(0.0f, t.box_max[3 * k] - t.box_min[3 * k]);
    const double dy = std::max(0.0f, t.box_max[3 * k + 1] - t.box_min[3 * k + 1]);
    const double dz = std::max(0.0f, t.box_max[3 * k + 2] - t.box_min[3 * k + 2]);
    return 2.0 * (dx * dy + dy * dz + dz * dx);
}

/// The diagonal of node k's box, plus a small constant (never zero).
double BoxDiag(const Tree& t, std::size_t k) {
    double sum = 0.0;
    for (std::size_t a = 0; a < 3; ++a) {
        const double d = static_cast<double>(t.box_max[3 * k + a]) - static_cast<double>(t.box_min[3 * k + a]);
        sum += d * d;
    }
    return std::sqrt(sum) + 1e-6;
}

/// The centre of node k's box along each axis.
void BoxCentre(const Tree& t, std::size_t k, double* out) {
    for (std::size_t a = 0; a < 3; ++a) {
        out[a] = 0.5 * (static_cast<double>(t.box_min[3 * k + a]) + static_cast<double>(t.box_max[3 * k + a]));
    }
}

/// The SAH sum of the inner nodes under \p root (root included when inner). Uses s.stack only.
double SubtreeSah(const Tree& t, std::int32_t root, Scratch& s) {
    double sum = 0.0;
    s.stack.clear();
    s.stack.push_back(root);
    while (!s.stack.empty()) {
        const auto k = static_cast<std::size_t>(s.stack.back());
        s.stack.pop_back();
        if (t.left[k] >= 0) {
            sum += BoxSah(t, k);
            s.stack.push_back(t.left[k]);
            s.stack.push_back(t.right[k]);
        }
    }
    return sum;
}

// ---- the feature reset (plan 184 section 3) -------------------------------------------------------------------------------

/// Untimed: the arm's tree back to frame 0 (initial tree refit to frame0, triangle sums), the previous centres and areas, and
/// every candidate's reference: its area and diagonal at frame 0, frame number 0.
void ResetArm(ArmState& st, const Tree& initial, std::span<const float> frame0, const Shape& shape) {
    st.tree = initial;
    nosp::x184::RefitAll(st.tree, frame0);
    nosp::x184::SumTriangles(st.tree);
    st.sah_at_rebuild = nosp::x184::SahSum(st.tree);
    const std::size_t c_count = shape.cand.size();
    st.prev_centre.assign(3 * c_count, 0.0);
    st.prev_area.assign(c_count, 0.0);
    st.ref_area.assign(c_count, 0.0);
    st.ref_diag.assign(c_count, 0.0);
    st.ref_frame.assign(c_count, 0.0);
    for (std::size_t c = 0; c < c_count; ++c) {
        const auto k = static_cast<std::size_t>(shape.cand[c]);
        double centre[3];
        BoxCentre(st.tree, k, centre);
        for (std::size_t a = 0; a < 3; ++a) st.prev_centre[3 * c + a] = centre[a];
        st.prev_area[c] = BoxSah(st.tree, k);
        st.ref_area[c] = st.prev_area[c];
        st.ref_diag[c] = BoxDiag(st.tree, k);
    }
}

/// The reset of plan 184 section 3: every candidate under a rebuilt root (the root included, as ChooseRoots marks them in
/// \p covered) takes its box area, its diagonal and this frame's number as its reference. The bug of 118 was to keep these
/// from frame 0.
void ResetCovered(ArmState& st, const Shape& shape, const std::vector<std::uint8_t>& covered, std::size_t frame) {
    const std::size_t c_count = shape.cand.size();
    for (std::size_t c = 0; c < c_count; ++c) {
        if (!covered[c]) continue;
        const auto k = static_cast<std::size_t>(shape.cand[c]);
        st.ref_area[c] = BoxSah(st.tree, k);
        st.ref_diag[c] = BoxDiag(st.tree, k);
        st.ref_frame[c] = static_cast<double>(frame);
    }
}

/// End of a frame: the centres and areas the next frame's move and area-change features compare with.
void EndFrame(ArmState& st, const Shape& shape) {
    const std::size_t c_count = shape.cand.size();
    for (std::size_t c = 0; c < c_count; ++c) {
        const auto k = static_cast<std::size_t>(shape.cand[c]);
        double centre[3];
        BoxCentre(st.tree, k, centre);
        for (std::size_t a = 0; a < 3; ++a) st.prev_centre[3 * c + a] = centre[a];
        st.prev_area[c] = BoxSah(st.tree, k);
    }
}

/// The 7 features of every candidate from the live tree, which must be refit to this frame already. Order (plan 184 section
/// 4): x0 log(1 + triangles under the node / mean triangles per group); x1 depth / max depth; x2 log area growth since the
/// last rebuild; x3 centre move since the previous frame / diagonal at the last rebuild; x4 log(1 + frames since the last
/// rebuild); x5 log area growth since the previous frame; x6 the parent candidate's x2 (0 at the root).
void ComputeFeatures(ArmState& st, const Shape& shape, std::size_t frame, Work& w) {
    const Tree& t = st.tree;
    const std::size_t c_count = shape.cand.size();
    std::uint64_t clock = w.profile ? NowNs() : 0;
    for (std::size_t c = 0; c < c_count; ++c) {
        const auto k = static_cast<std::size_t>(shape.cand[c]);
        double now[3];
        BoxCentre(t, k, now);
        double moved = 0.0;
        for (std::size_t a = 0; a < 3; ++a) {
            const double d = now[a] - st.prev_centre[3 * c + a];
            moved += d * d;
        }
        w.moved[c] = std::sqrt(moved);
        w.area[c] = BoxSah(t, k);
    }
    clock = Lap(w.profile, w.ph.sah_terms, clock);
    for (std::size_t c = 0; c < c_count; ++c) {
        const auto k = static_cast<std::size_t>(shape.cand[c]);
        double x[kIn];
        x[0] = std::log1p(static_cast<double>(t.tri[k]) / shape.mean_group_tri);
        x[1] = shape.depth_norm[c];
        x[2] = std::log((w.area[c] + 1e-6) / (st.ref_area[c] + 1e-6));
        x[3] = w.moved[c] / st.ref_diag[c];
        x[4] = std::log1p(static_cast<double>(frame) - st.ref_frame[c]);
        x[5] = std::log((w.area[c] + 1e-6) / (st.prev_area[c] + 1e-6));
        const std::int32_t p = shape.parent[c];
        x[6] = p >= 0 ? static_cast<double>(w.feat[static_cast<std::size_t>(p) * kIn + 2]) : 0.0;
        for (std::size_t i = 0; i < kIn; ++i) w.feat[c * kIn + i] = static_cast<float>(x[i]);
    }
    Lap(w.profile, w.ph.features, clock);
}

// ---- the updates ---------------------------------------------------------------------------------------------------------

/// The baseline: refit every box, then rebuild the whole tree when the SAH sum has grown past kSahFactor-times its value after
/// the last rebuild (1.2 in the engine rule), then refit again and record the new value.
Outcome BaselineUpdate(ArmState& st, std::span<const float> gb, Work& w, Scratch& s) {
    std::uint64_t clock = w.profile ? NowNs() : 0;
    nosp::x184::RefitAll(st.tree, gb);
    clock = Lap(w.profile, w.ph.refit, clock);
    Outcome out;
    const double sah = nosp::x184::SahSum(st.tree);
    clock = Lap(w.profile, w.ph.sah_terms, clock);
    if (sah > kSahFactor * st.sah_at_rebuild) {
        const std::size_t nodes = nosp::x184::RebuildSubtree(st.tree, gb, 0, s);
        out.roots = nodes > 0 ? 1 : 0;
        out.nodes = nodes;
        clock = Lap(w.profile, w.ph.rebuild, clock);
        nosp::x184::RefitAll(st.tree, gb);
        st.sah_at_rebuild = nosp::x184::SahSum(st.tree);
        Lap(w.profile, w.ph.second_refit, clock);
    }
    return out;
}

/// Constant ablation: refit every frame, never rebuild.
Outcome AlwaysRefitUpdate(ArmState& st, std::span<const float> gb) {
    nosp::x184::RefitAll(st.tree, gb);
    return {};
}

/// Constant ablation: rebuild the whole tree every frame.
Outcome AlwaysRebuildUpdate(ArmState& st, std::span<const float> gb, Scratch& s) {
    const std::size_t nodes = nosp::x184::RebuildSubtree(st.tree, gb, 0, s);
    nosp::x184::RefitAll(st.tree, gb);
    Outcome out;
    out.roots = nodes > 0 ? 1 : 0;
    out.nodes = nodes;
    return out;
}

/// Fixed-interval ablation: refit every frame, rebuild the whole tree after every K-th frame.
Outcome IntervalUpdate(ArmState& st, std::span<const float> gb, std::size_t frame, std::int32_t k, Scratch& s) {
    nosp::x184::RefitAll(st.tree, gb);
    Outcome out;
    if ((frame + 1) % static_cast<std::size_t>(k) == 0) {
        const std::size_t nodes = nosp::x184::RebuildSubtree(st.tree, gb, 0, s);
        nosp::x184::RefitAll(st.tree, gb);
        out.roots = nodes > 0 ? 1 : 0;
        out.nodes = nodes;
    }
    return out;
}

/// Growth (no model): refit every frame; a candidate whose box area is above tau times its reference area is a rebuild root
/// (the top-most such). Rebuilt roots are re-split, refit, and every candidate under them takes its new reference.
Outcome GrowthUpdate(ArmState& st, std::span<const float> gb, const ArmSpec& arm, std::size_t frame, const Shape& shape,
                     Work& w, Scratch& s) {
    Tree& t = st.tree;
    std::uint64_t clock = w.profile ? NowNs() : 0;
    nosp::x184::RefitAll(t, gb);
    clock = Lap(w.profile, w.ph.refit, clock);
    const std::size_t c_count = shape.cand.size();
    for (std::size_t c = 0; c < c_count; ++c) {
        const auto k = static_cast<std::size_t>(shape.cand[c]);
        const bool grown = BoxSah(t, k) > static_cast<double>(arm.tau) * st.ref_area[c];
        w.keep[c] = grown ? 0.0f : 1.0f;  // ChooseRoots picks the candidates with keep below 0.5
    }
    clock = Lap(w.profile, w.ph.sah_terms, clock);
    nosp::x184::ChooseRoots(shape, std::span<const float>(w.keep.data(), c_count), 0.5f, s);
    clock = Lap(w.profile, w.ph.roots, clock);
    Outcome out;
    out.roots = s.roots.size();
    if (!s.roots.empty()) {
        for (const std::int32_t root : s.roots) out.nodes += nosp::x184::RebuildSubtree(t, gb, root, s);
        clock = Lap(w.profile, w.ph.rebuild, clock);
        for (const std::int32_t root : s.roots) nosp::x184::RefreshTriangles(t, root, s);
        nosp::x184::RefitAll(t, gb);
        // The growth rule needs only the area reference (118's rule): the frame and diagonal resets are not paid for here.
        for (std::size_t c = 0; c < c_count; ++c) {
            if (s.covered[c]) st.ref_area[c] = BoxSah(t, static_cast<std::size_t>(shape.cand[c]));
        }
        Lap(w.profile, w.ph.second_refit, clock);
    }
    return out;
}

/// The learned rule (plan 184 section 4): refit every box; the 7 features of every candidate from the live tree; the MLP
/// score of each; the rebuild roots are the top-most candidates whose score is above tau. Their subtrees are re-split, their
/// triangle sums refreshed, the boxes refit once more and the references of the covered candidates reset. Then the frame ends.
Outcome LearnedUpdate(ArmState& st, std::span<const float> gb, const ArmSpec& arm, std::size_t frame, const Shape& shape,
                      Work& w, Scratch& s) {
    Tree& t = st.tree;
    const std::size_t c_count = shape.cand.size();
    std::uint64_t clock = w.profile ? NowNs() : 0;
    nosp::x184::RefitAll(t, gb);
    clock = Lap(w.profile, w.ph.refit, clock);
    ComputeFeatures(st, shape, frame, w);
    clock = w.profile ? NowNs() : 0;
    Outcome out;
    float lo = 0.0f;
    float hi = 0.0f;
    for (std::size_t c = 0; c < c_count; ++c) {
        const float score = nosp::x184::MlpForward(arm.net, &w.feat[c * kIn]);
        w.keep[c] = -score;  // ChooseRoots takes keep below tau: a root when -score < -tau, i.e. score > tau
        if (c == 0 || score < lo) lo = score;
        if (c == 0 || score > hi) hi = score;
    }
    out.score_min = lo;
    out.score_max = hi;
    clock = Lap(w.profile, w.ph.inference, clock);
    nosp::x184::ChooseRoots(shape, std::span<const float>(w.keep.data(), c_count), -arm.tau, s);
    clock = Lap(w.profile, w.ph.roots, clock);
    out.roots = s.roots.size();
    if (!s.roots.empty()) {
        for (const std::int32_t root : s.roots) out.nodes += nosp::x184::RebuildSubtree(t, gb, root, s);
        clock = Lap(w.profile, w.ph.rebuild, clock);
        for (const std::int32_t root : s.roots) nosp::x184::RefreshTriangles(t, root, s);
        nosp::x184::RefitAll(t, gb);
        ResetCovered(st, shape, s.covered, frame);
        clock = Lap(w.profile, w.ph.second_refit, clock);
    }
    clock = w.profile ? NowNs() : 0;  // the end-of-frame bookkeeping is counted as features
    EndFrame(st, shape);
    Lap(w.profile, w.ph.features, clock);
    return out;
}

/// Oracle (replay only): refit every box; a candidate is a root when its refit SAH is above arm.tau times the SAH of a fresh
/// split of its own groups (scratch copy), top-most first. Uses the true labels of the live tree, so it is not a timed rule.
Outcome OracleUpdate(ArmState& st, std::span<const float> gb, const ArmSpec& arm, const Shape& shape, Work& w, Scratch& s) {
    Tree& t = st.tree;
    const std::size_t c_count = shape.cand.size();
    nosp::x184::RefitAll(t, gb);
    for (std::size_t c = 0; c < c_count; ++c) {
        const auto k = static_cast<std::int32_t>(shape.cand[c]);
        const double refit = SubtreeSah(t, k, s);
        st.fresh = t;  // copy, reusing the scratch capacity
        nosp::x184::RebuildSubtree(st.fresh, gb, k, s);
        nosp::x184::RefitAll(st.fresh, gb);
        const double fresh = SubtreeSah(st.fresh, k, s);
        w.keep[c] = static_cast<float>(-(std::log(std::max(refit, 1e-9)) - std::log(std::max(fresh, 1e-9))));
    }
    nosp::x184::ChooseRoots(shape, std::span<const float>(w.keep.data(), c_count), static_cast<float>(-std::log(arm.tau)), s);
    Outcome out;
    out.roots = s.roots.size();
    if (!s.roots.empty()) {
        for (const std::int32_t root : s.roots) out.nodes += nosp::x184::RebuildSubtree(t, gb, root, s);
        for (const std::int32_t root : s.roots) nosp::x184::RefreshTriangles(t, root, s);
        nosp::x184::RefitAll(t, gb);
    }
    return out;
}

Outcome Step(const ArmSpec& arm, ArmState& st, std::span<const float> gb, std::size_t frame, const Shape& shape, Work& w,
             Scratch& s) {
    switch (arm.kind) {
        case Kind::Baseline: return BaselineUpdate(st, gb, w, s);
        case Kind::AlwaysRefit: return AlwaysRefitUpdate(st, gb);
        case Kind::AlwaysRebuild: return AlwaysRebuildUpdate(st, gb, s);
        case Kind::Interval: return IntervalUpdate(st, gb, frame, arm.interval, s);
        case Kind::Growth: return GrowthUpdate(st, gb, arm, frame, shape, w, s);
        case Kind::Learned: return LearnedUpdate(st, gb, arm, frame, shape, w, s);
        case Kind::Oracle: return OracleUpdate(st, gb, arm, shape, w, s);
    }
    return {};
}

/// Runs every frame of one path for one arm. With a record the outcome of each frame is kept (the replay, untimed).
void RunBlock(const ArmSpec& arm, ArmState& st, const float* base, std::size_t frames, std::size_t groups, const Shape& shape,
              Work& w, Scratch& s, Outcome* record, std::size_t stride) {
    for (std::size_t f = 0; f < frames; ++f) {
        const std::span<const float> gb(base + f * groups * kBoxFloats, groups * kBoxFloats);
        Outcome out = Step(arm, st, gb, f, shape, w, s);
        if (record != nullptr) {
            out.sah_sum = nosp::x184::SahSum(st.tree);
            record[f * stride] = out;
        }
    }
}

// ---- self-check ----------------------------------------------------------------------------------------------------------

/// Hand case: four groups under a root with two inner nodes (1 and 2) and four leaves (3 to 6). Groups 0 and 1 sit under node
/// 1, groups 2 and 3 under node 2.
Tree HandTree(std::vector<float>& gb) {
    Tree t;
    t.left = { 1, 3, 5, -1, -1, -1, -1 };
    t.right = { 2, 4, 6, -1, -1, -1, -1 };
    t.group = { -1, -1, -1, 0, 1, 2, 3 };
    t.box_min.assign(21, 0.0f);
    t.box_max.assign(21, 0.0f);
    t.group_tri = { 1, 1, 1, 1 };
    t.tri.assign(7, 0);
    gb = {
        0.0f, 0.0f, 0.0f, 1.0f, 1.0f, 1.0f,  // group 0
        5.0f, 0.0f, 0.0f, 6.0f, 1.0f, 1.0f,  // group 1
        0.0f, 5.0f, 0.0f, 1.0f, 6.0f, 1.0f,  // group 2
        5.0f, 5.0f, 0.0f, 6.0f, 6.0f, 1.0f,  // group 3
    };
    return t;
}

/// Hand case checks: refit, SAH, triangle sums and their refresh, the subtree rebuild and the shape (the 118 checks), then the
/// two additions of plan 184 section 10: the reset of the features under a rebuilt root, and a hand network that copies the
/// area-growth feature choosing the same roots as the growth arm over several frames.
int SelfCheck() {
    const auto fail = [](const char* what) {
        std::fprintf(stderr, "%s self-check failed: %s\n", kTag, what);
        return 1;
    };
    std::vector<float> gb;
    Tree t = HandTree(gb);
    Scratch s;
    nosp::x184::ReserveScratch(s, t.left.size(), 4);
    nosp::x184::RefitAll(t, gb);
    if (t.box_min[0] != 0.0f || t.box_max[0] != 6.0f || t.box_max[1] != 6.0f || t.box_max[2] != 1.0f) {
        return fail("the root box is not the union of the groups");
    }
    if (std::abs(nosp::x184::SahSum(t) - 148.0) > 1e-6) return fail("the SAH sum is not 148");
    nosp::x184::SumTriangles(t);
    if (t.tri[0] != 4 || t.tri[1] != 2 || t.tri[3] != 1) return fail("the triangle sums are not 4, 2, 1");
    const std::size_t nodes = nosp::x184::RebuildSubtree(t, gb, 0, s);
    if (nodes != 7) return fail("the root rebuild did not re-split 7 nodes");
    bool seen[4] = { false, false, false, false };
    for (std::size_t k = 3; k < 7; ++k) {
        const auto g = static_cast<std::size_t>(t.group[k]);
        if (g >= 4 || seen[g]) return fail("the rebuild did not keep each group in one leaf");
        seen[g] = true;
    }
    nosp::x184::RefitAll(t, gb);
    if (t.box_max[0] != 6.0f || t.box_max[1] != 6.0f) return fail("the refit after the rebuild lost the root box");
    nosp::x184::RefreshTriangles(t, 1, s);
    if (t.tri[1] != 2 || t.tri[0] != 4) return fail("the triangle refresh under node 1 changed the wrong sums");
    const Shape deep = nosp::x184::MakeShape(t, 2);
    if (deep.max_depth != 2 || deep.cand.size() != 3 || deep.cand[0] != 0 || deep.cand[1] != 1 || deep.cand[2] != 2 ||
        deep.parent[0] != -1 || deep.parent[1] != 0 || deep.parent[2] != 0) {
        return fail("the candidates are not the inner nodes at depth 2 or less, with their parents");
    }
    const std::vector<float> low = { 0.1f, 0.1f, 0.1f };
    nosp::x184::ChooseRoots(deep, low, 0.5f, s);
    if (s.roots.size() != 1 || s.roots[0] != 0) return fail("a low keep value did not choose the top-most node");
    const std::vector<float> split = { 0.9f, 0.1f, 0.1f };
    nosp::x184::ChooseRoots(deep, split, 0.5f, s);
    if (s.roots.size() != 2 || s.roots[0] != 1 || s.roots[1] != 2) return fail("the roots are not the two inner nodes");

    // (1) The reset under a rebuilt root: node 1 is the only root; its candidate and nothing else resets.
    std::vector<float> gb0;
    const Tree initial = HandTree(gb0);
    const Shape shape = nosp::x184::MakeShape(initial, 2);
    const std::size_t c_count = shape.cand.size();
    ArmState st;
    ResetArm(st, initial, gb0, shape);
    const double root_ref0 = st.ref_area[0];
    std::vector<float> gb1 = gb0;
    gb1[3] = 8.0f;  // group 0 stretched in x (max x 1 to 8) at frame 1: node 1 and the root grow
    Work w;
    w.area.assign(c_count, 0.0);
    w.moved.assign(c_count, 0.0);
    w.feat.assign(c_count * kIn, 0.0f);
    w.keep.assign(c_count, 1.0f);
    nosp::x184::RefitAll(st.tree, gb1);
    w.keep = { 1.0f, 0.0f, 1.0f };  // a keep value under tau marks a node: candidate 1 (node 1) is marked; the root and node 2 are kept
    nosp::x184::ChooseRoots(shape, std::span<const float>(w.keep.data(), c_count), 0.5f, s);
    if (s.roots.size() != 1 || s.roots[0] != 1) return fail("the reset case did not choose node 1 as the only root");
    nosp::x184::RebuildSubtree(st.tree, gb1, 1, s);
    nosp::x184::RefitAll(st.tree, gb1);
    ResetCovered(st, shape, s.covered, 1);
    if (st.ref_frame[1] != 1.0 || st.ref_frame[0] != 0.0 || st.ref_frame[2] != 0.0) {
        return fail("the frame number of the rebuilt candidate did not reset (or an uncovered one did)");
    }
    if (std::abs(st.ref_area[1] - BoxSah(st.tree, 1)) > 1e-9) return fail("the area reference of the rebuilt candidate did not reset");
    if (std::abs(st.ref_area[0] - root_ref0) > 1e-9) return fail("the area reference of an uncovered candidate changed");
    ComputeFeatures(st, shape, 1, w);
    if (std::abs(w.feat[1 * kIn + 2]) > 1e-6 || std::abs(w.feat[1 * kIn + 4]) > 1e-6) {
        return fail("the area-growth or frame feature of a rebuilt candidate is not 0 on its rebuild frame");
    }
    if (!(w.feat[0 * kIn + 4] > 0.0f)) return fail("the frame feature of an uncovered candidate did not carry on");

    // (2) A hand network that copies the area-growth feature (x2 through its hidden unit 0) chooses the same roots as the
    // growth arm at tau 1.2: score = max(x2, 0) > log(1.2) exactly when x2 > log(1.2) = growth's area ratio test.
    ArmSpec growth;
    growth.kind = Kind::Growth;
    growth.tau = 1.2f;
    ArmSpec learned;
    learned.kind = Kind::Learned;
    learned.tau = std::log(1.2f);
    learned.net.w1[2] = 1.0f;
    learned.net.w2[0] = 1.0f;
    ArmState a;
    ArmState b;
    ResetArm(a, initial, gb0, shape);
    ResetArm(b, initial, gb0, shape);
    Work wa;
    Work wb;
    for (Work* x : { &wa, &wb }) {
        x->area.assign(c_count, 0.0);
        x->moved.assign(c_count, 0.0);
        x->feat.assign(c_count * kIn, 0.0f);
        x->keep.assign(c_count, 1.0f);
    }
    std::size_t total_roots = 0;
    for (std::size_t f = 1; f <= 10; ++f) {
        std::vector<float> gbf = gb0;
        gbf[3] = 1.0f + 0.6f * static_cast<float>(f);     // group 0 max x grows from 1.6 on: node 1 grows
        gbf[12] = -0.4f * static_cast<float>(f);          // group 2 min x falls: node 2 grows
        const Outcome oa = Step(growth, a, gbf, f, shape, wa, s);
        const Outcome ob = Step(learned, b, gbf, f, shape, wb, s);
        total_roots += oa.roots;
        if (oa.roots != ob.roots || oa.nodes != ob.nodes || a.tree.box_min != b.tree.box_min ||
            a.tree.box_max != b.tree.box_max || a.ref_area != b.ref_area) {
            return fail("the hand network with the area-growth feature does not choose the growth arm's roots");
        }
    }
    if (total_roots < 2) return fail("the hand case rebuilt fewer than 2 times in 10 frames, so no behaviour after a reset is compared");
    std::printf("%s self-check OK (refit, SAH sum, triangle sums and refresh, subtree rebuild, candidate shape, learned roots, "
                "feature reset under a rebuilt root, hand network equal to growth)\n", kTag);
    return 0;
}

// ---- the dump (labels from live trees) ------------------------------------------------------------------------------------

std::string HeaderCommon(const Args& args, std::int32_t interval, std::size_t frames, std::size_t groups, std::size_t nodes,
                         std::size_t arm_count, std::size_t rounds, int ac) {
    std::string h = "# tool=nosp_x184_refit_reset\n";
    char buf[320];
    std::snprintf(buf, sizeof buf, "# order_seed=%u\n# warmup=%zu\n# repeats=%zu\n# max_root_depth=%d\n# interval=%d\n",
                  args.order_seed, args.warmup, args.repeats, static_cast<int>(args.max_root_depth), static_cast<int>(interval));
    h += buf;
    std::snprintf(buf, sizeof buf, "# frames=%zu\n# groups=%zu\n# nodes=%zu\n# arms=%zu\n# rounds=%zu\n# block_min_ns=%.0f\n"
                  "# mode=%s\n# ac_power=%d\n# allow_battery=%d\n# timer=steady_clock_single_thread\n",
                  frames, groups, nodes, arm_count, rounds, kBlockNs, args.tau_replay ? "tau_replay" : "timed", ac,
                  args.allow_battery ? 1 : 0);
    h += buf;
    return h;
}

/// Writes PREFIX_rows.csv: per growth threshold, path, frame and candidate: the 7 features (live tree, before the frame's
/// decision), the refit SAH of the candidate's subtree, the fresh-split SAH of the same groups, and the target.
int RunDump(const Args& args, const Tree& initial, const Motion& motion, const Shape& shape, std::size_t groups) {
    if (args.thresholds.empty()) Usage("--dump wants --thresholds");
    for (const double th : args.thresholds) {
        if (!(th > 0.0)) Usage("--thresholds must be above 0");
    }
    const std::size_t frames = motion.frames;
    const std::size_t c_count = shape.cand.size();
    const std::string path = args.out + "_rows.csv";
    std::FILE* f_out = std::fopen(path.c_str(), "w");
    if (f_out == nullptr) throw std::runtime_error("cannot write " + path);
    const std::string header = HeaderCommon(args, 0, frames, groups, initial.left.size(), 0, 0, 1);
    std::fprintf(f_out, "%s", header.c_str());
    std::fprintf(f_out, "# thresholds=");
    for (std::size_t i = 0; i < args.thresholds.size(); ++i) std::fprintf(f_out, "%s%.6g", i ? "," : "", args.thresholds[i]);
    std::fprintf(f_out, "\npath,threshold,frame,cand,f0,f1,f2,f3,f4,f5,f6,refit_sah,fresh_sah,target\n");
    ArmState st;
    Work w;
    w.area.assign(c_count, 0.0);
    w.moved.assign(c_count, 0.0);
    w.feat.assign(c_count * kIn, 0.0f);
    w.keep.assign(c_count, 1.0f);
    Scratch s;
    nosp::x184::ReserveScratch(s, initial.left.size(), groups);
    for (const std::size_t p : args.path_ids) {
        const float* base = motion.boxes.data() + p * frames * groups * kBoxFloats;
        const std::span<const float> frame0(base, groups * kBoxFloats);
        for (const double th : args.thresholds) {
            ArmSpec growth;
            growth.kind = Kind::Growth;
            growth.tau = static_cast<float>(th);
            ResetArm(st, initial, frame0, shape);
            for (std::size_t fr = 0; fr < frames; ++fr) {
                const std::span<const float> gb(base + fr * groups * kBoxFloats, groups * kBoxFloats);
                nosp::x184::RefitAll(st.tree, gb);
                ComputeFeatures(st, shape, fr, w);
                for (std::size_t c = 0; c < c_count; ++c) {
                    const auto k = static_cast<std::int32_t>(shape.cand[c]);
                    const double refit = SubtreeSah(st.tree, k, s);
                    st.fresh = st.tree;
                    nosp::x184::RebuildSubtree(st.fresh, gb, k, s);
                    nosp::x184::RefitAll(st.fresh, gb);
                    const double fresh = SubtreeSah(st.fresh, k, s);
                    const double target = std::log(std::max(refit, 1e-9) / std::max(fresh, 1e-9));
                    std::fprintf(f_out, "%zu,%.6g,%zu,%zu", p, th, fr, c);
                    for (std::size_t i = 0; i < kIn; ++i) std::fprintf(f_out, ",%.9g", static_cast<double>(w.feat[c * kIn + i]));
                    std::fprintf(f_out, ",%.9g,%.9g,%.9g\n", refit, fresh, target);
                }
                const Outcome grown = GrowthUpdate(st, gb, growth, fr, shape, w, s);
                if (grown.roots > 0) ResetCovered(st, shape, s.covered, fr);  // the dump's features need all references
                EndFrame(st, shape);
            }
        }
    }
    std::fclose(f_out);
    std::printf("%s wrote %s (%zu paths, %zu thresholds, %zu frames, %zu candidates)\n", kTag, path.c_str(),
                args.path_ids.size(), args.thresholds.size(), frames, c_count);
    return 0;
}

// ---- the run -------------------------------------------------------------------------------------------------------------

int Run(const Args& args) {
    if (args.tree.empty() || args.motion.empty() || args.out.empty() || args.path_ids.empty()) {
        Usage("--tree, --motion, --out and --path-ids are required");
    }
    if (args.repeats == 0) Usage("--repeats must be at least 1");
    if (args.max_root_depth < 0) Usage("--max-root-depth must not be negative");
    Tree initial;
    std::size_t groups = 0;
    nosp::x184::LoadTree(args.tree, initial, groups);
    const std::size_t nodes = initial.left.size();
    const Motion motion = LoadMotion(args.motion);
    if (motion.groups != groups) {
        throw std::runtime_error("the motion file has " + std::to_string(motion.groups) + " groups, the tree " +
                                 std::to_string(groups));
    }
    for (const std::size_t p : args.path_ids) {
        if (p >= motion.paths) throw std::runtime_error("path id " + std::to_string(p) + " is not in the motion file");
    }
    const Shape shape = nosp::x184::MakeShape(initial, args.max_root_depth);
    if (args.dump) return RunDump(args, initial, motion, shape, groups);
    if (args.arms.empty()) Usage("at least one --arm is required");

    std::vector<ArmSpec> arms;
    std::vector<std::string> names;
    std::int32_t interval = 0;
    for (const std::string& text : args.arms) {
        ArmSpec a = ParseArm(text, names, arms);
        if (a.family < 0) a.family = static_cast<int>(arms.size());
        if (a.kind == Kind::Interval && interval == 0) interval = a.interval;
        names.push_back(a.name);
        arms.push_back(a);
    }
    std::vector<std::size_t> timed;  // indexes into arms of the arms that are timed
    for (std::size_t a = 0; a < arms.size(); ++a) {
        if (!arms[a].replay_only) timed.push_back(a);
    }

    const int ac = nosp::tools::AcLineStatus();
    if (ac == 0 && !args.allow_battery) {
        std::fprintf(stderr, "%s the laptop is on battery; plug in or pass --allow-battery\n", kTag);
        return 3;
    }

    const std::size_t frames = motion.frames;
    const std::size_t path_count = args.path_ids.size();
    const std::size_t arm_count = arms.size();
    const std::size_t timed_count = timed.size();
    const std::size_t rounds = args.warmup + args.repeats;
    const std::size_t cands = shape.cand.size();
    std::vector<ArmState> states(arm_count);
    Work work;
    work.area.assign(cands, 0.0);
    work.moved.assign(cands, 0.0);
    work.feat.assign(cands * kIn, 0.0f);
    work.keep.assign(cands, 1.0f);
    Scratch scratch;
    nosp::x184::ReserveScratch(scratch, nodes, groups);

    // K per path: the runs of the path inside one timed block, so that every timed arm's block lasts at least 5 ms. Chosen
    // once, untimed in the tables, from one run of each timed arm on the path (the largest K wins).
    std::vector<std::size_t> kpath(path_count, 1);
    for (std::size_t slot = 0; slot < path_count; ++slot) {
        const std::size_t path = args.path_ids[slot];
        const float* base = motion.boxes.data() + path * frames * groups * kBoxFloats;
        const std::span<const float> frame0(base, groups * kBoxFloats);
        for (const std::size_t a : timed) {
            ResetArm(states[a], initial, frame0, shape);
            const std::uint64_t t0 = NowNs();
            RunBlock(arms[a], states[a], base, frames, groups, shape, work, scratch, nullptr, 1);
            const std::uint64_t t1 = NowNs();
            const auto one = static_cast<double>(std::max<std::uint64_t>(t1 - t0, 1));
            kpath[slot] = std::max(kpath[slot], static_cast<std::size_t>(std::ceil(kBlockNs / one)));
        }
    }

    std::vector<std::uint64_t> block_ns(path_count * timed_count * args.repeats, 0);
    std::vector<int> families(timed_count);
    for (std::size_t ti = 0; ti < timed_count; ++ti) families[ti] = arms[timed[ti]].family;

    int previous = -1;  // the family of the last block of the previous path or round: never repeated first
    for (std::size_t round = 0; round < rounds; ++round) {
        const bool recorded = round >= args.warmup;
        const std::size_t rep = round - args.warmup;
        for (std::size_t slot = 0; slot < path_count; ++slot) {
            const std::size_t path = args.path_ids[slot];
            const float* base = motion.boxes.data() + path * frames * groups * kBoxFloats;
            const std::span<const float> frame0(base, groups * kBoxFloats);
            std::mt19937 rng(MixSeed(args.order_seed, round, slot));
            const auto order = DrawOrder(rng, families, previous);
            previous = families[order.back()];
            for (const std::size_t ti : order) {
                const std::size_t a = timed[ti];
                std::uint64_t block = 0;
                for (std::size_t k = 0; k < kpath[slot]; ++k) {
                    ResetArm(states[a], initial, frame0, shape);
                    const std::uint64_t t0 = NowNs();
                    RunBlock(arms[a], states[a], base, frames, groups, shape, work, scratch, nullptr, 1);
                    const std::uint64_t t1 = NowNs();
                    block += t1 - t0;
                }
                if (recorded) block_ns[(slot * timed_count + ti) * args.repeats + rep] = block;
            }
        }
    }

    // Profile pass (--profile): one pass of K runs per path and timed arm, with the phase timers on.
    std::vector<Phases> phases(path_count * timed_count);
    std::vector<std::uint64_t> phase_total(path_count * timed_count, 0);
    if (args.profile) {
        for (std::size_t slot = 0; slot < path_count; ++slot) {
            const std::size_t path = args.path_ids[slot];
            const float* base = motion.boxes.data() + path * frames * groups * kBoxFloats;
            const std::span<const float> frame0(base, groups * kBoxFloats);
            for (std::size_t ti = 0; ti < timed_count; ++ti) {
                const std::size_t a = timed[ti];
                work.ph = Phases{};
                work.profile = true;
                std::uint64_t total = 0;
                for (std::size_t k = 0; k < kpath[slot]; ++k) {
                    ResetArm(states[a], initial, frame0, shape);
                    const std::uint64_t t0 = NowNs();
                    RunBlock(arms[a], states[a], base, frames, groups, shape, work, scratch, nullptr, 1);
                    total += NowNs() - t0;
                }
                work.profile = false;
                phases[slot * timed_count + ti] = work.ph;
                phase_total[slot * timed_count + ti] = total;
            }
        }
    }

    // Untimed replay: each arm over each path once more, from the same reset state, keeping every frame's outcome.
    std::vector<Outcome> replay(path_count * frames * arm_count);
    for (std::size_t slot = 0; slot < path_count; ++slot) {
        const std::size_t path = args.path_ids[slot];
        const float* base = motion.boxes.data() + path * frames * groups * kBoxFloats;
        const std::span<const float> frame0(base, groups * kBoxFloats);
        for (std::size_t a = 0; a < arm_count; ++a) {
            ResetArm(states[a], initial, frame0, shape);
            RunBlock(arms[a], states[a], base, frames, groups, shape, work, scratch,
                     replay.data() + slot * frames * arm_count + a, arm_count);
        }
    }

    const std::string header_common = HeaderCommon(args, interval, frames, groups, nodes, arm_count, rounds, ac);
    const std::string timing_path = args.out + "_timing.csv";
    std::FILE* ft = std::fopen(timing_path.c_str(), "w");
    if (ft == nullptr) throw std::runtime_error("cannot write " + timing_path);
    std::fprintf(ft, "%s", header_common.c_str());
    std::fprintf(ft, "path,arm,k_repeats,block_ns_median,block_ns_min\n");
    std::vector<std::uint64_t> sorted(args.repeats);
    for (std::size_t slot = 0; slot < path_count; ++slot) {
        for (std::size_t ti = 0; ti < timed_count; ++ti) {
            const std::size_t at = (slot * timed_count + ti) * args.repeats;
            std::copy(block_ns.begin() + static_cast<std::ptrdiff_t>(at),
                      block_ns.begin() + static_cast<std::ptrdiff_t>(at + args.repeats), sorted.begin());
            std::sort(sorted.begin(), sorted.end());
            std::fprintf(ft, "%zu,%s,%zu,%llu,%llu\n", args.path_ids[slot], arms[timed[ti]].name.c_str(), kpath[slot],
                         static_cast<unsigned long long>(sorted[args.repeats / 2]),
                         static_cast<unsigned long long>(sorted.front()));
        }
    }
    std::fclose(ft);

    if (args.profile) {
        const std::string profile_path = args.out + "_profile.csv";
        std::FILE* fp = std::fopen(profile_path.c_str(), "w");
        if (fp == nullptr) throw std::runtime_error("cannot write " + profile_path);
        std::fprintf(fp, "%s", header_common.c_str());
        std::fprintf(fp, "path,arm,k_repeats,total_ns,refit_ns,sah_terms_ns,features_ns,inference_ns,roots_ns,rebuild_ns,"
                         "second_refit_ns\n");
        for (std::size_t slot = 0; slot < path_count; ++slot) {
            for (std::size_t ti = 0; ti < timed_count; ++ti) {
                const std::size_t at = slot * timed_count + ti;
                const Phases& p = phases[at];
                std::fprintf(fp, "%zu,%s,%zu,%llu,%llu,%llu,%llu,%llu,%llu,%llu,%llu\n", args.path_ids[slot],
                             arms[timed[ti]].name.c_str(), kpath[slot], static_cast<unsigned long long>(phase_total[at]),
                             static_cast<unsigned long long>(p.refit), static_cast<unsigned long long>(p.sah_terms),
                             static_cast<unsigned long long>(p.features), static_cast<unsigned long long>(p.inference),
                             static_cast<unsigned long long>(p.roots), static_cast<unsigned long long>(p.rebuild),
                             static_cast<unsigned long long>(p.second_refit));
            }
        }
        std::fclose(fp);
    }

    const std::string update_path = args.out + "_update.csv";
    std::FILE* fu = std::fopen(update_path.c_str(), "w");
    if (fu == nullptr) throw std::runtime_error("cannot write " + update_path);
    std::fprintf(fu, "%s", header_common.c_str());
    std::fprintf(fu, "path,frame,arm,rebuilt_roots,rebuilt_nodes,sah_sum,score_min,score_max\n");
    for (std::size_t slot = 0; slot < path_count; ++slot) {
        for (std::size_t fr = 0; fr < frames; ++fr) {
            for (std::size_t a = 0; a < arm_count; ++a) {
                const Outcome& o = replay[(slot * frames + fr) * arm_count + a];
                std::fprintf(fu, "%zu,%zu,%s,%zu,%zu,%.6f,%.6f,%.6f\n", args.path_ids[slot], fr, arms[a].name.c_str(),
                             o.roots, o.nodes, o.sah_sum, static_cast<double>(o.score_min), static_cast<double>(o.score_max));
            }
        }
    }
    std::fclose(fu);
    std::printf("%s wrote %s and %s (%zu paths, %zu frames, %zu timed arms, %zu arms in replay, %zu timed rounds)\n", kTag,
                timing_path.c_str(), update_path.c_str(), path_count, frames, timed_count, arm_count, args.repeats);
    return 0;
}

}  // namespace

int main(int argc, char** argv) {
    try {
        const Args args = ParseArgs(argc, argv);
        if (args.self_check) return SelfCheck();
        return Run(args);
    } catch (const std::invalid_argument& e) {
        std::fprintf(stderr, "%s usage: %s\n", kTag, e.what());
        return 2;
    } catch (const std::exception& e) {
        std::fprintf(stderr, "%s error: %s\n", kTag, e.what());
        return 1;
    }
}
