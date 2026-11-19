// nosp_x118_refit_or_rebuild - idea 118 (a learned refit-or-rebuild decision per tree node, REDESIGNED 2026-11-13): the time of
// one tree update over a moving-object path, single thread, for the baseline rule, the learned rule and the constant ablations.
// Plan: .ignore/implementation/plan_refit_or_rebuild.md, sections 3.3, 3.4, 3.6 and 3.8.
//
//   nosp_x118_refit_or_rebuild --self-check
//   nosp_x118_refit_or_rebuild --tree FILE --motion FILE [--arm NAME=SPEC]...
//                              --path-ids a,b,c --warmup W --repeats R --order-seed S --max-root-depth D --out PREFIX
//                              [--allow-battery]
//
// SPEC is one of: baseline | always_refit | always_rebuild | interval:K | growth:TAU | learned:W0,W1,W2,W3,W4,W5:TAU
// (the five features of plan 3.5 then the bias; the learned arm computes its features from its own live tree).
// Each (round, path, arm) is one timed block of all the path's frames. Output: PREFIX_timing.csv (one row per path and arm: the
// median and minimum block time over the timed rounds) and PREFIX_update.csv (one row per path, frame and arm: the rebuilt
// roots and nodes, the SAH sum after the update, and for learned arms the min and max refit-ok probability of the candidates),
// both from one untimed replay. Exit codes: 0 written, 1 error, 2 bad input or usage, 3 on battery without --allow-battery.
//
// The tree and its update live in x118_tree.hpp/.cpp. The AC-power check is src/tools/PowerStatusWin.cpp, compiled by path.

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
#include "x118_tree.hpp"

// Main session fix 2026-11-14: ask the hybrid laptop's drivers for the discrete GPU (the gate requires the RTX 3080 renderer;
// without these exports the quick run of idea 106 drew on the integrated AMD GPU).
#if defined(_WIN32)
extern "C" {
__declspec(dllexport) unsigned long NvOptimusEnablement = 1;
__declspec(dllexport) int AmdPowerXpressRequestHighPerformance = 1;
}
#endif

namespace {

constexpr const char* kTag = "[x118_refit_or_rebuild]";
constexpr double kSahFactor = 1.2;  // the baseline rebuilds the whole tree past this factor times the SAH sum after the last rebuild
constexpr std::size_t kMaxOrderDraws = 100000;
constexpr std::size_t kBoxFloats = 6;

enum class Kind { Baseline, Learned, AlwaysRefit, AlwaysRebuild, Interval, Growth };

struct Args {
    std::string tree;
    std::string motion;
    std::string out;
    std::vector<std::string> arms;  // "NAME=SPEC"
    std::vector<std::size_t> path_ids;
    std::size_t warmup = 5;
    std::size_t repeats = 20;
    std::uint32_t order_seed = 0;
    std::int32_t max_root_depth = 4;
    bool allow_battery = false;
    bool self_check = false;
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
    nosp::x118::Logistic net;
    float tau = 0.0f;
    std::int32_t interval = 0;
    int family = 0;  // the order rule keeps two draws of one family apart; baseline_b shares baseline's family
};

struct ArmState {
    nosp::x118::Tree tree;
    double sah_at_rebuild = 0.0;
    std::vector<double> prev;  // 3N: the box centres of the previous frame, before any rebuild of that frame
    std::vector<double> ref;   // per candidate: the surface area of its box at its last rebuild (or at the frame-0 reset)
};

/// Per path, untimed: the frame-0 SAH, box diagonal and centre of each candidate (in Shape::cand order).
struct Frame0 {
    std::vector<double> sah0;
    std::vector<double> diag;
    std::vector<double> centre0;  // 3 per candidate
    nosp::x118::Tree scratch;
};

/// Per update, reused: the keep probability of each candidate.
struct Work {
    std::vector<float> keep;
};

struct Outcome {
    std::size_t roots = 0;
    std::size_t nodes = 0;
    double sah_sum = 0.0;  // filled by the replay only
    float refit_min = -1.0f;
    float refit_max = -1.0f;
};

[[noreturn]] void Usage(const std::string& why) {
    throw std::invalid_argument(why);
}

std::uint64_t NowNs() {
    return static_cast<std::uint64_t>(std::chrono::duration_cast<std::chrono::nanoseconds>(
        std::chrono::steady_clock::now().time_since_epoch()).count());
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
            const std::string v = next();
            std::size_t start = 0;
            while (start <= v.size()) {
                const auto comma = v.find(',', start);
                const std::string item = v.substr(start, comma == std::string::npos ? std::string::npos : comma - start);
                if (!item.empty()) a.path_ids.push_back(std::strtoull(item.c_str(), nullptr, 10));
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
        const auto colon = rest.rfind(':');
        if (colon == std::string::npos) Usage("learned arm wants learned:W0,...,W5:TAU, got " + spec);
        a.kind = Kind::Learned;
        a.tau = std::strtof(rest.c_str() + colon + 1, nullptr);
        std::string weights = rest.substr(0, colon);
        std::size_t count = 0;
        std::size_t start = 0;
        while (true) {
            const auto comma = weights.find(',', start);
            const std::string item = weights.substr(start, comma == std::string::npos ? std::string::npos : comma - start);
            if (count >= 6) Usage("learned arm wants six weights (five features and the bias), got " + spec);
            a.net.w[count++] = std::strtod(item.c_str(), nullptr);
            if (comma == std::string::npos) break;
            start = comma + 1;
        }
        if (count != 6) Usage("learned arm wants six weights (five features and the bias), got " + spec);
    } else {
        Usage("arm spec must be baseline, always_refit, always_rebuild, interval:K, growth:TAU or learned:W0,...,W5:TAU, got " + spec);
    }
    // baseline_b is the A/A twin of baseline: the same family, so the order rule never draws the two back to back.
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

// ---- the updates (plan 3.3, 3.4 and 3.8) ---------------------------------------------------------------------------

/// The baseline: refit every box, then rebuild the whole tree when the SAH sum has grown past kSahFactor times its value
/// after the last rebuild, then refit again and record the new value.
Outcome BaselineUpdate(ArmState& st, std::span<const float> gb, nosp::x118::Scratch& s) {
    nosp::x118::RefitAll(st.tree, gb);
    Outcome out;
    if (nosp::x118::SahSum(st.tree) > kSahFactor * st.sah_at_rebuild) {
        const std::size_t nodes = nosp::x118::RebuildSubtree(st.tree, gb, 0, s);
        out.roots = nodes > 0 ? 1 : 0;
        out.nodes = nodes;
        nosp::x118::RefitAll(st.tree, gb);
        st.sah_at_rebuild = nosp::x118::SahSum(st.tree);
    }
    return out;
}

/// Constant ablation: refit every frame, never rebuild.
Outcome AlwaysRefitUpdate(ArmState& st, std::span<const float> gb) {
    nosp::x118::RefitAll(st.tree, gb);
    return {};
}

/// Constant ablation: rebuild the whole tree every frame.
Outcome AlwaysRebuildUpdate(ArmState& st, std::span<const float> gb, nosp::x118::Scratch& s) {
    const std::size_t nodes = nosp::x118::RebuildSubtree(st.tree, gb, 0, s);
    nosp::x118::RefitAll(st.tree, gb);
    Outcome out;
    out.roots = nodes > 0 ? 1 : 0;
    out.nodes = nodes;
    return out;
}

/// Fixed-interval ablation: refit every frame, rebuild the whole tree after every K-th frame.
Outcome IntervalUpdate(ArmState& st, std::span<const float> gb, std::size_t frame, std::int32_t k,
                                   nosp::x118::Scratch& s) {
    nosp::x118::RefitAll(st.tree, gb);
    Outcome out;
    if ((frame + 1) % static_cast<std::size_t>(k) == 0) {
        const std::size_t nodes = nosp::x118::RebuildSubtree(st.tree, gb, 0, s);
        nosp::x118::RefitAll(st.tree, gb);
        out.roots = nodes > 0 ? 1 : 0;
        out.nodes = nodes;
    }
    return out;
}

/// The centre of node k's box along each axis.
void BoxCentre(const nosp::x118::Tree& t, std::size_t k, double* out) {
    for (std::size_t a = 0; a < 3; ++a) {
        out[a] = 0.5 * (static_cast<double>(t.box_min[3 * k + a]) + static_cast<double>(t.box_max[3 * k + a]));
    }
}

/// The surface area of node k's box.
double BoxSah(const nosp::x118::Tree& t, std::size_t k) {
    const double dx = std::max(0.0f, t.box_max[3 * k] - t.box_min[3 * k]);
    const double dy = std::max(0.0f, t.box_max[3 * k + 1] - t.box_min[3 * k + 1]);
    const double dz = std::max(0.0f, t.box_max[3 * k + 2] - t.box_min[3 * k + 2]);
    return 2.0 * (dx * dy + dy * dz + dz * dx);
}

/// Growth ablation (no model, plan 3.8 note, idea 118 backlog): refit every frame; a candidate whose box area has grown past
/// tau times its area at its last rebuild is a rebuild root (the top-most such, as ChooseRoots walks them); the roots are
/// re-split and refit, and every candidate under a chosen root takes its new area as its reference.
Outcome GrowthUpdate(ArmState& st, std::span<const float> gb, const ArmSpec& arm, const nosp::x118::Shape& shape,
                     Work& w, nosp::x118::Scratch& s) {
    nosp::x118::Tree& t = st.tree;
    nosp::x118::RefitAll(t, gb);
    const std::size_t c_count = shape.cand.size();
    for (std::size_t c = 0; c < c_count; ++c) {
        const auto k = static_cast<std::size_t>(shape.cand[c]);
        const bool grown = BoxSah(t, k) > static_cast<double>(arm.tau) * st.ref[c];
        w.keep[c] = grown ? 0.0f : 1.0f;  // ChooseRoots picks the candidates with keep below 0.5
    }
    nosp::x118::ChooseRoots(shape, std::span<const float>(w.keep.data(), c_count), 0.5f, s);
    Outcome out;
    out.roots = s.roots.size();
    if (!s.roots.empty()) {
        for (const std::int32_t root : s.roots) out.nodes += nosp::x118::RebuildSubtree(t, gb, root, s);
        for (const std::int32_t root : s.roots) nosp::x118::RefreshTriangles(t, root, s);
        nosp::x118::RefitAll(t, gb);
        for (std::size_t c = 0; c < c_count; ++c) {
            if (s.covered[c]) st.ref[c] = BoxSah(t, static_cast<std::size_t>(shape.cand[c]));
        }
    }
    return out;
}

/// The learned rule (plan 3.8), on the candidates only: refit every box; for each candidate, the five features from the live
/// tree (its triangle sum, its SAH and centre after the refit, its move since the previous frame's final centre) and its
/// refit-ok probability; the rebuild roots are the top-most candidates below tau. Their subtrees are re-split and their
/// triangle sums refreshed, and the boxes are refit once more (only when a root was chosen). Then every candidate's centre is
/// stored as the previous centre of the next frame.
Outcome LearnedUpdate(ArmState& st, std::span<const float> gb, const ArmSpec& arm, std::size_t frame,
                      const nosp::x118::Shape& shape, const Frame0& f0, Work& w, nosp::x118::Scratch& s) {
    nosp::x118::Tree& t = st.tree;
    nosp::x118::RefitAll(t, gb);
    const std::size_t c_count = shape.cand.size();
    const double log_frame = std::log1p(static_cast<double>(frame));
    float lo = 0.0f;
    float hi = 0.0f;
    for (std::size_t c = 0; c < c_count; ++c) {
        const auto k = static_cast<std::size_t>(shape.cand[c]);
        double now[3];
        BoxCentre(t, k, now);
        double moved = 0.0;
        for (std::size_t a = 0; a < 3; ++a) {
            const double d = now[a] - st.prev[3 * c + a];
            moved += d * d;
        }
        const double x0 = std::log1p(static_cast<double>(t.tri[k]) / shape.mean_group_tri);
        const double x1 = shape.depth_norm[c];
        const double x2 = std::log((BoxSah(t, k) + 1e-6) / (f0.sah0[c] + 1e-6));
        const double x3 = std::sqrt(moved) / f0.diag[c];
        const double z = arm.net.w[0] * x0 + arm.net.w[1] * x1 + arm.net.w[2] * x2 + arm.net.w[3] * x3 +
                         arm.net.w[4] * log_frame + arm.net.w[5];
        const float p = static_cast<float>(1.0 / (1.0 + std::exp(-std::clamp(z, -30.0, 30.0))));
        w.keep[c] = p;
        if (c == 0 || p < lo) lo = p;
        if (c == 0 || p > hi) hi = p;
    }
    nosp::x118::ChooseRoots(shape, std::span<const float>(w.keep.data(), c_count), arm.tau, s);
    Outcome out;
    out.roots = s.roots.size();
    out.refit_min = lo;
    out.refit_max = hi;
    if (!s.roots.empty()) {
        for (const std::int32_t root : s.roots) out.nodes += nosp::x118::RebuildSubtree(t, gb, root, s);
        for (const std::int32_t root : s.roots) nosp::x118::RefreshTriangles(t, root, s);
        nosp::x118::RefitAll(t, gb);
    }
    for (std::size_t c = 0; c < c_count; ++c) BoxCentre(t, static_cast<std::size_t>(shape.cand[c]), &st.prev[3 * c]);
    return out;
}

Outcome Step(const ArmSpec& arm, ArmState& st, std::span<const float> gb, std::size_t frame,
                         const nosp::x118::Shape& shape, const Frame0& f0, Work& w, nosp::x118::Scratch& s) {
    switch (arm.kind) {
        case Kind::Baseline: return BaselineUpdate(st, gb, s);
        case Kind::AlwaysRefit: return AlwaysRefitUpdate(st, gb);
        case Kind::AlwaysRebuild: return AlwaysRebuildUpdate(st, gb, s);
        case Kind::Interval: return IntervalUpdate(st, gb, frame, arm.interval, s);
        case Kind::Growth: return GrowthUpdate(st, gb, arm, shape, w, s);
        case Kind::Learned: return LearnedUpdate(st, gb, arm, frame, shape, f0, w, s);
    }
    return {};
}

/// Runs every frame of one path for one arm. With a record the outcome of each frame is kept (the replay, untimed).
void RunBlock(const ArmSpec& arm, ArmState& st, const float* base, std::size_t frames, std::size_t groups,
              const nosp::x118::Shape& shape, const Frame0& f0, Work& w, nosp::x118::Scratch& s, Outcome* record,
              std::size_t stride) {
    for (std::size_t f = 0; f < frames; ++f) {
        const std::span<const float> gb(base + f * groups * kBoxFloats, groups * kBoxFloats);
        Outcome out = Step(arm, st, gb, f, shape, f0, w, s);
        if (record != nullptr) {
            out.sah_sum = nosp::x118::SahSum(st.tree);
            record[f * stride] = out;
        }
    }
}

/// Untimed: the arm's tree back to the frame-0 state (the initial tree refit to frame 0, triangle sums), its SAH and its
/// previous centres (the candidates' frame-0 centres).
void ResetArm(ArmState& st, const nosp::x118::Tree& initial, std::span<const float> frame0, const Frame0& f0,
              const nosp::x118::Shape& shape) {
    st.tree = initial;
    nosp::x118::RefitAll(st.tree, frame0);
    nosp::x118::SumTriangles(st.tree);
    st.sah_at_rebuild = nosp::x118::SahSum(st.tree);
    st.prev = f0.centre0;
    st.ref.resize(shape.cand.size());
    for (std::size_t c = 0; c < shape.cand.size(); ++c) st.ref[c] = BoxSah(st.tree, static_cast<std::size_t>(shape.cand[c]));
}

/// Untimed: the per-path constants of plan 3.5 for the candidates (frame-0 SAH, diagonal and centres), from the initial tree.
void ComputeFrame0(const nosp::x118::Tree& initial, const nosp::x118::Shape& shape, std::span<const float> frame0, Frame0& f0) {
    f0.scratch = initial;
    nosp::x118::RefitAll(f0.scratch, frame0);
    for (std::size_t c = 0; c < shape.cand.size(); ++c) {
        const auto k = static_cast<std::size_t>(shape.cand[c]);
        f0.sah0[c] = BoxSah(f0.scratch, k);
        BoxCentre(f0.scratch, k, &f0.centre0[3 * c]);
        double sum = 0.0;
        for (std::size_t a = 0; a < 3; ++a) {
            const double d = static_cast<double>(f0.scratch.box_max[3 * k + a]) - static_cast<double>(f0.scratch.box_min[3 * k + a]);
            sum += d * d;
        }
        f0.diag[c] = std::sqrt(sum) + 1e-6;
    }
}

// ---- self-check ----------------------------------------------------------------------------------------------------

/// Hand case: four groups under a root with two inner nodes and four leaves. Checks the refit boxes and SAH sum, the triangle
/// sums and their refresh, that a subtree rebuild keeps the groups and the shape, the candidate shape with its parents, and
/// the learned roots (top-most candidates, the root included, and the depth cap).
int SelfCheck() {
    using nosp::x118::Scratch;
    using nosp::x118::Tree;
    Tree t;
    t.left = { 1, 3, 5, -1, -1, -1, -1 };
    t.right = { 2, 4, 6, -1, -1, -1, -1 };
    t.group = { -1, -1, -1, 0, 1, 2, 3 };
    t.box_min.assign(21, 0.0f);
    t.box_max.assign(21, 0.0f);
    t.group_tri = { 1, 1, 1, 1 };
    t.tri.assign(7, 0);
    const std::vector<float> gb = {
        0.0f, 0.0f, 0.0f, 1.0f, 1.0f, 1.0f,  // group 0
        5.0f, 0.0f, 0.0f, 6.0f, 1.0f, 1.0f,  // group 1
        0.0f, 5.0f, 0.0f, 1.0f, 6.0f, 1.0f,  // group 2
        5.0f, 5.0f, 0.0f, 6.0f, 6.0f, 1.0f,  // group 3
    };
    Scratch s;
    nosp::x118::ReserveScratch(s, t.left.size(), 4);
    nosp::x118::RefitAll(t, gb);
    const auto fail = [](const char* what) {
        std::fprintf(stderr, "%s self-check failed: %s\n", kTag, what);
        return 1;
    };
    if (t.box_min[0] != 0.0f || t.box_max[0] != 6.0f || t.box_max[1] != 6.0f || t.box_max[2] != 1.0f) {
        return fail("the root box is not the union of the groups");
    }
    if (std::abs(nosp::x118::SahSum(t) - 148.0) > 1e-6) return fail("the SAH sum is not 148");
    nosp::x118::SumTriangles(t);
    if (t.tri[0] != 4 || t.tri[1] != 2 || t.tri[3] != 1) return fail("the triangle sums are not 4, 2, 1");
    const std::size_t nodes = nosp::x118::RebuildSubtree(t, gb, 0, s);
    if (nodes != 7) return fail("the root rebuild did not re-split 7 nodes");
    bool seen[4] = { false, false, false, false };
    for (std::size_t k = 3; k < 7; ++k) {
        const auto g = static_cast<std::size_t>(t.group[k]);
        if (g >= 4 || seen[g]) return fail("the rebuild did not keep each group in one leaf");
        seen[g] = true;
    }
    nosp::x118::RefitAll(t, gb);
    if (t.box_max[0] != 6.0f || t.box_max[1] != 6.0f) return fail("the refit after the rebuild lost the root box");
    nosp::x118::RefreshTriangles(t, 1, s);
    if (t.tri[1] != 2 || t.tri[0] != 4) return fail("the triangle refresh under node 1 changed the wrong sums");
    const nosp::x118::Shape deep = nosp::x118::MakeShape(t, 2);
    if (deep.max_depth != 2 || deep.cand.size() != 3 || deep.cand[0] != 0 || deep.cand[1] != 1 || deep.cand[2] != 2 ||
        deep.parent[0] != -1 || deep.parent[1] != 0 || deep.parent[2] != 0) {
        return fail("the candidates are not the inner nodes at depth 2 or less, with their parents");
    }
    const std::vector<float> low = { 0.1f, 0.1f, 0.1f };
    nosp::x118::ChooseRoots(deep, low, 0.5f, s);
    if (s.roots.size() != 1 || s.roots[0] != 0) return fail("a low root probability did not choose the top-most node");
    const std::vector<float> split = { 0.9f, 0.1f, 0.1f };
    nosp::x118::ChooseRoots(deep, split, 0.5f, s);
    if (s.roots.size() != 2 || s.roots[0] != 1 || s.roots[1] != 2) return fail("the learned roots are not the two inner nodes");
    const nosp::x118::Shape top = nosp::x118::MakeShape(t, 0);
    if (top.cand.size() != 1) return fail("a depth cap of 0 does not leave only the root as candidate");
    nosp::x118::ChooseRoots(top, std::vector<float>{ 0.9f }, 0.5f, s);
    if (!s.roots.empty()) return fail("a depth cap of 0 chose a root whose probability is above tau");
    nosp::x118::ChooseRoots(top, std::vector<float>{ 0.1f }, 0.5f, s);
    if (s.roots.size() != 1 || s.roots[0] != 0) return fail("a depth cap of 0 did not choose the root");
    std::printf("%s self-check OK (refit, SAH sum, triangle sums and refresh, subtree rebuild, candidate shape, learned roots)\n", kTag);
    return 0;
}

// ---- the run -------------------------------------------------------------------------------------------------------

int Run(const Args& args) {
    if (args.tree.empty() || args.motion.empty() || args.out.empty() || args.path_ids.empty() || args.arms.empty()) {
        Usage("--tree, --motion, --out, --path-ids and at least one --arm are required");
    }
    if (args.repeats == 0) Usage("--repeats must be at least 1");
    if (args.max_root_depth < 0) Usage("--max-root-depth must not be negative");
    nosp::x118::Tree initial;
    std::size_t groups = 0;
    nosp::x118::LoadTree(args.tree, initial, groups);
    const std::size_t nodes = initial.left.size();
    const Motion motion = LoadMotion(args.motion);
    if (motion.groups != groups) {
        throw std::runtime_error("the motion file has " + std::to_string(motion.groups) + " groups, the tree " +
                                 std::to_string(groups));
    }
    for (const std::size_t p : args.path_ids) {
        if (p >= motion.paths) throw std::runtime_error("path id " + std::to_string(p) + " is not in the motion file");
    }
    const nosp::x118::Shape shape = nosp::x118::MakeShape(initial, args.max_root_depth);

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

    const int ac = nosp::tools::AcLineStatus();
    if (ac == 0 && !args.allow_battery) {
        std::fprintf(stderr, "%s the laptop is on battery; plug in or pass --allow-battery\n", kTag);
        return 3;
    }

    const std::size_t frames = motion.frames;
    const std::size_t path_count = args.path_ids.size();
    const std::size_t arm_count = arms.size();
    const std::size_t rounds = args.warmup + args.repeats;
    std::vector<ArmState> states(arm_count);
    const std::size_t cands = shape.cand.size();
    for (auto& st : states) {
        st.tree = initial;
        st.prev.assign(3 * cands, 0.0);
    }
    Work work;
    work.keep.assign(cands, 1.0f);
    Frame0 f0;
    f0.sah0.assign(cands, 0.0);
    f0.diag.assign(cands, 0.0);
    f0.centre0.assign(3 * cands, 0.0);
    nosp::x118::Scratch scratch;
    nosp::x118::ReserveScratch(scratch, nodes, groups);
    std::vector<std::uint64_t> ns(path_count * arm_count * args.repeats, 0);
    std::vector<int> families(arm_count);
    for (std::size_t a = 0; a < arm_count; ++a) families[a] = arms[a].family;
    std::vector<Outcome> replay(path_count * frames * arm_count);

    int previous = -1;  // the family of the last block of the previous path or round: never repeated first
    for (std::size_t round = 0; round < rounds; ++round) {
        const bool recorded = round >= args.warmup;
        const std::size_t rep = round - args.warmup;
        for (std::size_t slot = 0; slot < path_count; ++slot) {
            const std::size_t path = args.path_ids[slot];
            const float* base = motion.boxes.data() + path * frames * groups * kBoxFloats;
            const std::span<const float> frame0(base, groups * kBoxFloats);
            ComputeFrame0(initial, shape, frame0, f0);
            std::mt19937 rng(MixSeed(args.order_seed, round, slot));
            const auto order = DrawOrder(rng, families, previous);
            previous = families[order.back()];
            for (const std::size_t a : order) {
                ResetArm(states[a], initial, frame0, f0, shape);
                const std::uint64_t t0 = NowNs();
                RunBlock(arms[a], states[a], base, frames, groups, shape, f0, work, scratch, nullptr, 1);
                const std::uint64_t t1 = NowNs();
                if (recorded) ns[(slot * arm_count + a) * args.repeats + rep] = t1 - t0;
            }
        }
    }

    // Untimed replay: each arm over each path once more, from the same reset state, keeping every frame's outcome.
    for (std::size_t slot = 0; slot < path_count; ++slot) {
        const std::size_t path = args.path_ids[slot];
        const float* base = motion.boxes.data() + path * frames * groups * kBoxFloats;
        const std::span<const float> frame0(base, groups * kBoxFloats);
        ComputeFrame0(initial, shape, frame0, f0);
        for (std::size_t a = 0; a < arm_count; ++a) {
            ResetArm(states[a], initial, frame0, f0, shape);
            RunBlock(arms[a], states[a], base, frames, groups, shape, f0, work, scratch,
                     replay.data() + slot * frames * arm_count + a, arm_count);
        }
    }

    const std::string header_common = [&] {
        std::string h = "# tool=nosp_x118_refit_or_rebuild\n";
        char buf[256];
        std::snprintf(buf, sizeof buf, "# order_seed=%u\n# warmup=%zu\n# repeats=%zu\n# max_root_depth=%d\n# interval=%d\n",
                      args.order_seed, args.warmup, args.repeats, static_cast<int>(args.max_root_depth), static_cast<int>(interval));
        h += buf;
        h += "# path_ids=";
        for (std::size_t i = 0; i < path_count; ++i) h += (i ? "," : "") + std::to_string(args.path_ids[i]);
        std::snprintf(buf, sizeof buf, "\n# frames=%zu\n# groups=%zu\n# nodes=%zu\n# arms=%zu\n# rounds=%zu\n# sah_factor=%.3f\n"
                      "# ac_power=%d\n# allow_battery=%d\n# timer=steady_clock_single_thread\n",
                      frames, groups, nodes, arm_count, rounds, kSahFactor, ac, args.allow_battery ? 1 : 0);
        h += buf;
        return h;
    }();

    const std::string timing_path = args.out + "_timing.csv";
    std::FILE* ft = std::fopen(timing_path.c_str(), "w");
    if (ft == nullptr) throw std::runtime_error("cannot write " + timing_path);
    std::fprintf(ft, "%s", header_common.c_str());
    std::fprintf(ft, "path,arm,update_ns_median,update_ns_min\n");
    std::vector<std::uint64_t> sorted(args.repeats);
    for (std::size_t slot = 0; slot < path_count; ++slot) {
        for (std::size_t a = 0; a < arm_count; ++a) {
            const std::size_t at = (slot * arm_count + a) * args.repeats;
            std::copy(ns.begin() + static_cast<std::ptrdiff_t>(at), ns.begin() + static_cast<std::ptrdiff_t>(at + args.repeats),
                      sorted.begin());
            std::sort(sorted.begin(), sorted.end());
            std::fprintf(ft, "%zu,%s,%llu,%llu\n", args.path_ids[slot], arms[a].name.c_str(),
                         static_cast<unsigned long long>(sorted[args.repeats / 2]),
                         static_cast<unsigned long long>(sorted.front()));
        }
    }
    std::fclose(ft);

    const std::string update_path = args.out + "_update.csv";
    std::FILE* fu = std::fopen(update_path.c_str(), "w");
    if (fu == nullptr) throw std::runtime_error("cannot write " + update_path);
    std::fprintf(fu, "%s", header_common.c_str());
    std::fprintf(fu, "path,frame,arm,rebuilt_roots,rebuilt_nodes,sah_sum,refit_min,refit_max\n");
    for (std::size_t slot = 0; slot < path_count; ++slot) {
        for (std::size_t fr = 0; fr < frames; ++fr) {
            for (std::size_t a = 0; a < arm_count; ++a) {
                const Outcome& o = replay[(slot * frames + fr) * arm_count + a];
                std::fprintf(fu, "%zu,%zu,%s,%zu,%zu,%.6f,%.6f,%.6f\n", args.path_ids[slot], fr, arms[a].name.c_str(),
                             o.roots, o.nodes, o.sah_sum, static_cast<double>(o.refit_min), static_cast<double>(o.refit_max));
            }
        }
    }
    std::fclose(fu);
    std::printf("%s wrote %s and %s (%zu paths, %zu frames, %zu arms, %zu timed rounds)\n", kTag, timing_path.c_str(),
                update_path.c_str(), path_count, frames, arm_count, args.repeats);
    return 0;
}

} // namespace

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
