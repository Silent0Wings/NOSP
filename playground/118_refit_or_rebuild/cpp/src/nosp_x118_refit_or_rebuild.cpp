// nosp_x118_refit_or_rebuild - idea 118 (a learned refit-or-rebuild decision per tree node in moving scenes): the CPU time of
// one tree update per frame, single thread, for the baseline rule and for the learned rule, on moving-object paths.
// Plan: .ignore/implementation/plan_refit_or_rebuild.md, sections 3.3, 3.4 and 3.6.
//
//   nosp_x118_refit_or_rebuild --self-check
//   nosp_x118_refit_or_rebuild --tree FILE --motion FILE [--probs NAME=PATH]... [--arm NAME=SPEC]...
//                              --path-ids a,b,c --warmup W --repeats R --order-seed S --out PREFIX [--allow-battery]
//
// SPEC is `baseline` or `learned:PROBSNAME:TAU`. Output: PREFIX_update.csv (plan 3.6). Exit codes: 0 written, 1 error,
// 2 bad input or usage, 3 on battery without --allow-battery.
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

namespace {

constexpr const char* kTag = "[x118_refit_or_rebuild]";
constexpr double kSahFactor = 1.2;  // the baseline rebuilds the whole tree past this factor times the SAH sum after the last rebuild
constexpr std::size_t kMaxOrderDraws = 100000;
constexpr std::size_t kBoxFloats = 6;

struct Args {
    std::string tree;
    std::string motion;
    std::string out;
    std::vector<std::pair<std::string, std::string>> probs;  // name, path
    std::vector<std::string> arms;                           // "NAME=SPEC"
    std::vector<std::size_t> path_ids;
    std::size_t warmup = 5;
    std::size_t repeats = 20;
    std::uint32_t order_seed = 0;
    bool allow_battery = false;
    bool self_check = false;
};

struct Motion {
    std::size_t paths = 0;
    std::size_t frames = 0;
    std::size_t groups = 0;
    std::vector<float> boxes;  // (paths, frames, groups, 6)
};

struct Probs {
    std::size_t paths = 0;
    std::size_t frames = 0;
    std::size_t nodes = 0;
    std::vector<float> values;  // (paths, frames, nodes)
};

struct ArmSpec {
    std::string name;
    bool learned = false;
    std::string probs_name;
    float tau = 0.0f;
    int family = 0;  // the order rule keeps two draws of one family apart; baseline_b shares baseline's family
};

struct ArmState {
    nosp::x118::Tree tree;
    double sah_at_rebuild = 0.0;
};

struct Outcome {
    std::size_t roots = 0;
    std::size_t nodes = 0;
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
        else if (flag == "--arm") a.arms.push_back(next());
        else if (flag == "--probs") {
            const std::string v = next();
            const auto eq = v.find('=');
            if (eq == std::string::npos) Usage("--probs wants NAME=PATH, got " + v);
            a.probs.emplace_back(v.substr(0, eq), v.substr(eq + 1));
        } else if (flag == "--path-ids") {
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

Probs LoadProbs(const std::string& path) {
    std::FILE* f = std::fopen(path.c_str(), "rb");
    if (f == nullptr) throw std::runtime_error("cannot open probability file " + path);
    std::int32_t head[3] = { 0, 0, 0 };
    if (std::fread(head, sizeof(std::int32_t), 3, f) != 3 || head[0] <= 0 || head[1] <= 0 || head[2] <= 0) {
        std::fclose(f);
        throw std::runtime_error("probability file " + path + " has no valid (paths, frames, nodes) header");
    }
    Probs p;
    p.paths = static_cast<std::size_t>(head[0]);
    p.frames = static_cast<std::size_t>(head[1]);
    p.nodes = static_cast<std::size_t>(head[2]);
    p.values.resize(p.paths * p.frames * p.nodes);
    const bool ok = std::fread(p.values.data(), sizeof(float), p.values.size(), f) == p.values.size();
    std::fclose(f);
    if (!ok) throw std::runtime_error("probability file " + path + " is short");
    return p;
}

ArmSpec ParseArm(const std::string& text, const std::vector<std::string>& earlier_names,
                 const std::vector<ArmSpec>& earlier) {
    const auto eq = text.find('=');
    if (eq == std::string::npos) Usage("--arm wants NAME=SPEC, got " + text);
    ArmSpec a;
    a.name = text.substr(0, eq);
    const std::string spec = text.substr(eq + 1);
    if (spec == "baseline") {
        a.learned = false;
    } else if (spec.rfind("learned:", 0) == 0) {
        const auto colon = spec.find(':', 8);
        if (colon == std::string::npos) Usage("learned arm wants learned:PROBSNAME:TAU, got " + spec);
        a.learned = true;
        a.probs_name = spec.substr(8, colon - 8);
        a.tau = std::strtof(spec.c_str() + colon + 1, nullptr);
    } else {
        Usage("arm spec must be baseline or learned:PROBSNAME:TAU, got " + spec);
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

/// One round's arm order for one path: a shuffle, redrawn until no two arms of one family are adjacent and the first is not
/// the family of the previous frame's last arm (\p previous, -1 for none).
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

// ---- the two updates (plan 3.3 and 3.4) ----------------------------------------------------------------------------

/// The baseline: refit every box, then rebuild the whole tree when the SAH sum has grown past kSahFactor times its value
/// after the last rebuild, then refit again and record the new value. Everything is timed by the caller.
Outcome BaselineUpdate(ArmState& st, std::span<const float> gb, nosp::x118::Scratch& s) {
    nosp::x118::RefitAll(st.tree, gb);
    Outcome out;
    if (nosp::x118::SahSum(st.tree) > kSahFactor * st.sah_at_rebuild) {
        const std::size_t nodes = nosp::x118::RebuildSubtree(st.tree, gb, 0, s);
        if (nodes > 0) {
            out.roots = 1;
            out.nodes = nodes;
        }
        nosp::x118::RefitAll(st.tree, gb);
        st.sah_at_rebuild = nosp::x118::SahSum(st.tree);
    }
    return out;
}

/// The learned rule: the network's rebuild roots for this frame, each root's subtree re-split, then every box refit.
Outcome LearnedUpdate(ArmState& st, std::span<const float> gb, std::span<const float> prob, float tau,
                      nosp::x118::Scratch& s) {
    nosp::x118::ChooseRoots(st.tree, prob, tau, s);
    Outcome out;
    out.roots = s.roots.size();
    for (const std::int32_t root : s.roots) out.nodes += nosp::x118::RebuildSubtree(st.tree, gb, root, s);
    nosp::x118::RefitAll(st.tree, gb);
    return out;
}

void ResetArm(ArmState& st, const nosp::x118::Tree& initial, std::span<const float> frame0) {
    st.tree = initial;
    nosp::x118::RefitAll(st.tree, frame0);
    st.sah_at_rebuild = nosp::x118::SahSum(st.tree);
}

// ---- self-check ----------------------------------------------------------------------------------------------------

/// Hand case: four groups under a root with two inner nodes and four leaves. Checks the refit boxes and SAH sum, that a
/// subtree rebuild keeps the groups and the shape, and the learned roots (top-most, leaves never).
int SelfCheck() {
    using nosp::x118::Scratch;
    using nosp::x118::Tree;
    Tree t;
    t.left = { 1, 3, 5, -1, -1, -1, -1 };
    t.right = { 2, 4, 6, -1, -1, -1, -1 };
    t.group = { -1, -1, -1, 0, 1, 2, 3 };
    t.box_min.assign(21, 0.0f);
    t.box_max.assign(21, 0.0f);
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
    const std::vector<float> low = { 0.1f, 0.1f, 0.1f, 0.1f, 0.1f, 0.1f, 0.1f };
    nosp::x118::ChooseRoots(t, low, 0.5f, s);
    if (s.roots.size() != 1 || s.roots[0] != 0) return fail("a low root probability did not choose the top-most node");
    const std::vector<float> split = { 0.9f, 0.1f, 0.1f, 0.0f, 0.0f, 0.0f, 0.0f };
    nosp::x118::ChooseRoots(t, split, 0.5f, s);
    if (s.roots.size() != 2 || s.roots[0] != 1 || s.roots[1] != 2) return fail("the learned roots are not the two inner nodes");
    std::printf("%s self-check OK (refit, SAH sum, subtree rebuild, learned roots)\n", kTag);
    return 0;
}

// ---- the run -------------------------------------------------------------------------------------------------------

int Run(const Args& args) {
    if (args.tree.empty() || args.motion.empty() || args.out.empty() || args.path_ids.empty() || args.arms.empty()) {
        Usage("--tree, --motion, --out, --path-ids and at least one --arm are required");
    }
    if (args.repeats == 0) Usage("--repeats must be at least 1");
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

    std::vector<std::pair<std::string, Probs>> probsets;
    for (const auto& [name, path] : args.probs) {
        Probs p = LoadProbs(path);
        if (p.nodes != nodes || p.paths != motion.paths || p.frames != motion.frames) {
            throw std::runtime_error("probability file " + path + " does not match the tree and the motion file");
        }
        probsets.emplace_back(name, std::move(p));
    }

    std::vector<ArmSpec> arms;
    std::vector<std::string> names;
    for (const std::string& text : args.arms) {
        ArmSpec a = ParseArm(text, names, arms);
        if (a.family < 0) a.family = static_cast<int>(arms.size());
        if (a.learned) {
            const auto found = std::find_if(probsets.begin(), probsets.end(),
                                            [&](const auto& ps) { return ps.first == a.probs_name; });
            if (found == probsets.end()) throw std::runtime_error("arm " + a.name + " names no --probs " + a.probs_name);
        }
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
    const std::size_t cells = path_count * frames * arm_count;
    const std::size_t rounds = args.warmup + args.repeats;
    std::vector<ArmState> states(arm_count);
    nosp::x118::Scratch scratch;
    nosp::x118::ReserveScratch(scratch, nodes, groups);
    std::vector<std::uint64_t> ns(cells * args.repeats, 0);
    std::vector<Outcome> first(cells);
    std::vector<double> sah(cells, 0.0);
    std::vector<int> families(arm_count);
    std::vector<const float*> arm_probs(arm_count, nullptr);  // resolved before any timing
    for (std::size_t a = 0; a < arm_count; ++a) {
        families[a] = arms[a].family;
        if (!arms[a].learned) continue;
        const auto found = std::find_if(probsets.begin(), probsets.end(),
                                        [&](const auto& ps) { return ps.first == arms[a].probs_name; });
        arm_probs[a] = found->second.values.data();
    }

    for (std::size_t round = 0; round < rounds; ++round) {
        const bool recorded = round >= args.warmup;
        const std::size_t rep = round - args.warmup;
        for (std::size_t slot = 0; slot < path_count; ++slot) {
            const std::size_t path = args.path_ids[slot];
            const float* base = motion.boxes.data() + path * frames * groups * kBoxFloats;
            const std::span<const float> frame0(base, groups * kBoxFloats);
            for (auto& st : states) ResetArm(st, initial, frame0);
            std::mt19937 rng(MixSeed(args.order_seed, round, slot));
            int previous = -1;
            for (std::size_t f = 0; f < frames; ++f) {
                const std::span<const float> gb(base + f * groups * kBoxFloats, groups * kBoxFloats);
                const auto order = DrawOrder(rng, families, previous);
                previous = families[order.back()];
                for (const std::size_t a : order) {
                    const std::size_t cell = (slot * frames + f) * arm_count + a;
                    Outcome out;
                    const std::uint64_t t0 = NowNs();
                    if (arms[a].learned) {
                        const std::span<const float> prob(arm_probs[a] + (path * frames + f) * nodes, nodes);
                        out = LearnedUpdate(states[a], gb, prob, arms[a].tau, scratch);
                    } else {
                        out = BaselineUpdate(states[a], gb, scratch);
                    }
                    const std::uint64_t t1 = NowNs();
                    if (recorded) {
                        ns[cell * args.repeats + rep] = t1 - t0;
                        if (rep == 0) {
                            first[cell] = out;
                            sah[cell] = nosp::x118::SahSum(states[a].tree);  // untimed quality figure
                        }
                    }
                }
            }
        }
    }

    const std::string csv_path = args.out + "_update.csv";
    std::FILE* f = std::fopen(csv_path.c_str(), "w");
    if (f == nullptr) throw std::runtime_error("cannot write " + csv_path);
    std::fprintf(f, "# tool=nosp_x118_refit_or_rebuild\n# order_seed=%u\n# warmup=%zu\n# repeats=%zu\n", args.order_seed,
                 args.warmup, args.repeats);
    std::fprintf(f, "# path_ids=");
    for (std::size_t i = 0; i < path_count; ++i) std::fprintf(f, "%s%zu", i ? "," : "", args.path_ids[i]);
    std::fprintf(f, "\n# frames=%zu\n# groups=%zu\n# nodes=%zu\n# sah_factor=%.3f\n# ac_power=%d\n# allow_battery=%d\n",
                 frames, groups, nodes, kSahFactor, ac, args.allow_battery ? 1 : 0);
    std::fprintf(f, "# timer=steady_clock_cpu_single_thread\n");
    std::fprintf(f, "path,frame,arm,rebuilt_roots,rebuilt_nodes,update_ns_median,update_ns_min,sah_sum\n");
    std::vector<std::uint64_t> sorted(args.repeats);
    for (std::size_t slot = 0; slot < path_count; ++slot) {
        for (std::size_t fr = 0; fr < frames; ++fr) {
            for (std::size_t a = 0; a < arm_count; ++a) {
                const std::size_t cell = (slot * frames + fr) * arm_count + a;
                std::copy(ns.begin() + static_cast<std::ptrdiff_t>(cell * args.repeats),
                          ns.begin() + static_cast<std::ptrdiff_t>((cell + 1) * args.repeats), sorted.begin());
                std::sort(sorted.begin(), sorted.end());
                std::fprintf(f, "%zu,%zu,%s,%zu,%zu,%llu,%llu,%.6f\n", args.path_ids[slot], fr, arms[a].name.c_str(),
                             first[cell].roots, first[cell].nodes,
                             static_cast<unsigned long long>(sorted[args.repeats / 2]),
                             static_cast<unsigned long long>(sorted.front()), sah[cell]);
            }
        }
    }
    std::fclose(f);
    std::printf("%s wrote %s (%zu paths, %zu frames, %zu arms, %zu timed rounds)\n", kTag, csv_path.c_str(), path_count,
                frames, arm_count, args.repeats);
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
