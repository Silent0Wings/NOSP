// Idea 120: the CPU time of the frustum walk over idea 100's tree, with and without the early stops (plan section 3.3).
// Single thread, no GL window: the walk reads the tree boxes and the view's six planes only.
//
// Usage (run by the flow, scripts/run_flow.py):
//   nosp_x120_frustum_early_stop.exe --self-check
//   nosp_x120_frustum_early_stop.exe --tree T.bin --planes P.bin [--probs NAME=PATH]... --arm NAME=KIND ... --out PREFIX
//       [--warmup W] [--repeats R] [--walks K] [--order-seed S]
//   KIND is hier (the baseline), exact (the exact early stop) or learned:PROBSNAME:TAUHI (the learned early stop).
// Output: PREFIX_walk.csv (plan section 3.5). Exit codes: 0 ok, 1 error, 2 usage.
// The header writes "# power,ac|battery|unknown" (the host's AC line state, read once before the timed loops).

#ifdef _WIN32
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#endif

#include "x120_io.hpp"
#include "x120_walk.hpp"

#include <algorithm>
#include <chrono>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <fstream>
#include <string>
#include <vector>

using namespace nosp::x120;

namespace {

constexpr int kExitOk = 0;
constexpr int kExitError = 1;
constexpr int kExitUsage = 2;

enum class ArmKind : std::uint8_t { Hier, Exact, Learned };

struct Arm {
    std::string name;
    ArmKind kind = ArmKind::Hier;
    std::size_t probs = 0;  // index into the probability files (Learned only)
    float tau = 0.0f;       // tau_hi (Learned only)
};

struct ProbFile {
    std::string name;
    std::vector<float> values;  // (views, N) float32, row-major
};

struct Options {
    bool self_check = false;
    std::string tree;
    std::string planes;
    std::string out;
    std::vector<std::string> probs_specs;  // NAME=PATH
    std::vector<std::string> arm_specs;    // NAME=KIND or NAME=learned:PROBSNAME:TAUHI
    int warmup = 5;
    int repeats = 20;
    long long walks = 256;
    std::uint64_t order_seed = 0;
};

// SplitMix64: the order rule's only random source. Deterministic on every platform, unlike std::shuffle.
std::uint64_t SplitMix(std::uint64_t x) {
    x += 0x9E3779B97F4A7C15ull;
    x = (x ^ (x >> 30)) * 0xBF58476D1CE4E5B9ull;
    x = (x ^ (x >> 27)) * 0x94D049BB133111EBull;
    return x ^ (x >> 31);
}

bool ParseOptions(int argc, char** argv, Options& o, std::string& err) {
    for (int i = 1; i < argc; ++i) {
        const std::string a = argv[i];
        if (a == "--self-check") {
            o.self_check = true;
            continue;
        }
        if (i + 1 >= argc) {
            err = "missing value after " + a;
            return false;
        }
        const std::string v = argv[++i];
        if (a == "--tree") o.tree = v;
        else if (a == "--planes") o.planes = v;
        else if (a == "--out") o.out = v;
        else if (a == "--probs") o.probs_specs.push_back(v);
        else if (a == "--arm") o.arm_specs.push_back(v);
        else if (a == "--warmup") o.warmup = std::atoi(v.c_str());
        else if (a == "--repeats") o.repeats = std::atoi(v.c_str());
        else if (a == "--walks") o.walks = std::atoll(v.c_str());
        else if (a == "--order-seed") o.order_seed = std::strtoull(v.c_str(), nullptr, 10);
        else {
            err = "unknown flag " + a;
            return false;
        }
    }
    if (o.self_check) return true;
    if (o.tree.empty() || o.planes.empty() || o.out.empty() || o.arm_specs.empty()) {
        err = "--tree, --planes, --out and at least one --arm are required";
        return false;
    }
    if (o.warmup < 0 || o.repeats < 1 || o.walks < 1) {
        err = "--warmup must be >= 0, --repeats and --walks >= 1";
        return false;
    }
    return true;
}

bool ParseArm(const std::string& spec, const std::vector<ProbFile>& probs, Arm& arm, std::string& err) {
    const auto eq = spec.find('=');
    if (eq == std::string::npos || eq == 0) {
        err = "--arm wants NAME=KIND, got " + spec;
        return false;
    }
    arm.name = spec.substr(0, eq);
    const std::string rest = spec.substr(eq + 1);
    if (rest == "hier") {
        arm.kind = ArmKind::Hier;
        return true;
    }
    if (rest == "exact") {
        arm.kind = ArmKind::Exact;
        return true;
    }
    const std::string prefix = "learned:";
    if (rest.rfind(prefix, 0) == 0) {
        const auto colon = rest.find(':', prefix.size());
        if (colon == std::string::npos) {
            err = "learned arm wants learned:PROBSNAME:TAUHI, got " + spec;
            return false;
        }
        const std::string name = rest.substr(prefix.size(), colon - prefix.size());
        for (std::size_t i = 0; i < probs.size(); ++i) {
            if (probs[i].name == name) {
                arm.probs = i;
                arm.kind = ArmKind::Learned;
                arm.tau = std::strtof(rest.c_str() + colon + 1, nullptr);
                return true;
            }
        }
        err = "no --probs file named " + name;
        return false;
    }
    err = "unknown arm kind in " + spec;
    return false;
}

Frustum LoadFrustum(const float* p) {
    Frustum f{};
    for (int j = 0; j < 6; ++j) {
        f.p[j].n[0] = p[4 * j + 0];
        f.p[j].n[1] = p[4 * j + 1];
        f.p[j].n[2] = p[4 * j + 2];
        f.p[j].d = p[4 * j + 3];
    }
    return f;
}

// The host's AC line state. "unknown" off Windows or when the call fails.
std::string PowerLine() {
#ifdef _WIN32
    SYSTEM_POWER_STATUS status{};
    if (GetSystemPowerStatus(&status)) {
        if (status.ACLineStatus == 1) return "ac";
        if (status.ACLineStatus == 0) return "battery";
    }
#endif
    return "unknown";
}

// The walk on a three-node tree, by hand: root 0 (intersects the plane z >= 0), leaf 1 (z in [1, 2], inside), leaf 2
// (z in [-2, -1], outside). The other five planes contain everything. Expected counts are the ones plan section 3.3 gives.
int RunSelfCheck() {
    const std::int32_t left[3] = {1, -1, -1};
    const std::int32_t right[3] = {2, -1, -1};
    const std::int32_t group[3] = {-1, 0, 1};
    const float bmin[9] = {-2, -2, -2, -1, -1, 1, -1, -1, -2};
    const float bmax[9] = {2, 2, 2, 1, 1, 2, 1, 1, -1};
    const TreeView tree{std::span<const std::int32_t>(left, 3), std::span<const std::int32_t>(right, 3),
                        std::span<const std::int32_t>(group, 3), std::span<const float>(bmin, 9),
                        std::span<const float>(bmax, 9)};
    Frustum f{};
    f.p[0] = Plane{{0.0f, 0.0f, 1.0f}, 0.0f};
    for (int j = 1; j < 6; ++j) f.p[j] = Plane{{0.0f, 0.0f, 0.0f}, 1.0f};
    const float prob[3] = {0.9f, 0.1f, 0.1f};

    FrustumWalker walker(tree, 2);
    std::uint8_t kept[2] = {0, 0};
    bool ok = true;
    // Every walk starts from a cleared kept array (ClearKept), as the tool's counting walks do.
    auto expect = [&](const char* what, WalkCounts c, std::uint64_t box, std::uint64_t acc, std::uint64_t prob_acc,
                      std::uint8_t k0, std::uint8_t k1) {
        const bool good = c.box_tests == box && c.accepted == acc && c.prob_accepts == prob_acc && kept[0] == k0 &&
                          kept[1] == k1;
        if (!good) {
            std::fprintf(stderr, "self-check %s: box %llu accepted %llu prob %llu kept %u %u\n", what,
                         static_cast<unsigned long long>(c.box_tests), static_cast<unsigned long long>(c.accepted),
                         static_cast<unsigned long long>(c.prob_accepts), static_cast<unsigned>(kept[0]),
                         static_cast<unsigned>(kept[1]));
        }
        ok = ok && good;
    };
    walker.ClearKept(kept);
    expect("hier", walker.Walk(f, false, nullptr, 0.0f, kept), 3, 0, 0, 1, 0);
    walker.ClearKept(kept);
    expect("exact", walker.Walk(f, true, nullptr, 0.0f, kept), 3, 1, 0, 1, 0);
    walker.ClearKept(kept);
    expect("learned", walker.Walk(f, true, prob, 0.5f, kept), 0, 1, 1, 1, 1);
    const bool classes = ClassifyBox(f, &bmin[3], &bmax[3]) == BoxClass::Inside &&
                         ClassifyBox(f, &bmin[6], &bmax[6]) == BoxClass::Outside &&
                         ClassifyBox(f, &bmin[0], &bmax[0]) == BoxClass::Intersect;
    ok = ok && classes;
    std::printf("self-check %s\n", ok ? "PASS" : "FAIL");
    return ok ? kExitOk : kExitError;
}

int RunTiming(const Options& o) {
    std::string err;
    TreeData tree;
    if (!ReadTree(o.tree, tree, err)) {
        std::fprintf(stderr, "tree: %s\n", err.c_str());
        return kExitError;
    }
    std::vector<float> planes;
    if (!ReadFloats(o.planes, 24, planes, err)) {
        std::fprintf(stderr, "planes: %s\n", err.c_str());
        return kExitError;
    }
    const std::size_t nodes = tree.left.size();
    const std::size_t views = planes.size() / 24;
    if (views == 0) {
        std::fprintf(stderr, "planes: no view\n");
        return kExitError;
    }

    std::vector<ProbFile> probs;
    for (const std::string& spec : o.probs_specs) {
        const auto eq = spec.find('=');
        if (eq == std::string::npos) {
            std::fprintf(stderr, "--probs wants NAME=PATH, got %s\n", spec.c_str());
            return kExitError;
        }
        ProbFile pf;
        pf.name = spec.substr(0, eq);
        if (!ReadFloats(spec.substr(eq + 1), nodes, pf.values, err) || pf.values.size() / nodes != views) {
            std::fprintf(stderr, "probs %s: %s\n", pf.name.c_str(),
                         err.empty() ? "not one row per view" : err.c_str());
            return kExitError;
        }
        probs.push_back(std::move(pf));
    }
    std::vector<Arm> arms;
    for (const std::string& spec : o.arm_specs) {
        Arm arm;
        if (!ParseArm(spec, probs, arm, err)) {
            std::fprintf(stderr, "%s\n", err.c_str());
            return kExitError;
        }
        arms.push_back(arm);
    }

    const TreeView tv{tree.left, tree.right, tree.group, tree.box_min, tree.box_max};
    FrustumWalker walker(tv, tree.groups);
    std::vector<std::uint8_t> ref(tree.groups), kept(tree.groups);
    std::vector<std::vector<double>> samples(arms.size());
    std::vector<std::size_t> order(arms.size());
    std::vector<WalkCounts> counts(arms.size());
    std::uint64_t sink = 0;  // read at the end, so the timed walks cannot be optimised away
    const std::string power = PowerLine();
    if (power != "ac") std::printf("  power state %s; the flow requires ac\n", power.c_str());

    const std::string path = o.out + "_walk.csv";
    std::ofstream csv(path);
    if (!csv) {
        std::fprintf(stderr, "cannot write %s\n", path.c_str());
        return kExitError;
    }
    csv << "# tool,nosp_x120_frustum_early_stop\n"
        << "# order_seed," << o.order_seed << "\n"
        << "# warmup," << o.warmup << "\n"
        << "# repeats," << o.repeats << "\n"
        << "# walks," << o.walks << "\n"
        << "# nodes," << nodes << "\n"
        << "# groups," << tree.groups << "\n"
        << "# views," << views << "\n"
        << "# power," << power << "\n"
        << "view,arm,box_tests,accepted_nodes,prob_accepts,kept_groups,extra_groups,missed_groups,cpu_ns_median,"
           "cpu_ns_min\n";

    const int total = o.warmup + o.repeats;
    std::size_t prev_last = arms.size();  // the arm that ran last in the previous repeat; none before the first
    for (std::size_t v = 0; v < views; ++v) {
        const Frustum f = LoadFrustum(planes.data() + 24 * v);
        // The reference: the baseline walk, untimed, against which the arms' kept groups are counted.
        walker.ClearKept(ref.data());
        walker.Walk(f, false, nullptr, 0.0f, ref.data());
        for (auto& s : samples) s.assign(static_cast<std::size_t>(o.repeats), 0.0);
        // The kept array is cleared once here, outside the timing; the timed walks only write 1s into it.
        walker.ClearKept(kept.data());
        for (int rep = 0; rep < total; ++rep) {
            // Order rule (idea 80's): a seeded Fisher-Yates shuffle of the arms per (view, repeat). A shuffle whose first
            // arm is the arm that ran last before it is drawn again, so no arm runs twice in a row, across repeats and
            // views too. Every draw comes from SplitMix, so the order is the same on every platform.
            std::uint64_t base = SplitMix(o.order_seed ^ (static_cast<std::uint64_t>(v) * 1000003ull +
                                                            static_cast<std::uint64_t>(rep)));
            for (;;) {
                for (std::size_t a = 0; a < arms.size(); ++a) order[a] = a;
                std::uint64_t state = base;
                for (std::size_t i = arms.size(); i > 1; --i) {
                    state = SplitMix(state);
                    std::swap(order[i - 1], order[state % i]);
                }
                if (arms.size() < 2 || prev_last >= arms.size() || order[0] != prev_last) break;
                base = SplitMix(base);
            }
            prev_last = order[arms.size() - 1];
            for (std::size_t idx : order) {
                const Arm& arm = arms[idx];
                const bool exact = arm.kind != ArmKind::Hier;
                const float* prob = arm.kind == ArmKind::Learned ? probs[arm.probs].values.data() + v * nodes : nullptr;
                const auto t0 = std::chrono::steady_clock::now();
                for (long long w = 0; w < o.walks; ++w) {
                    sink += walker.Walk(f, exact, prob, arm.tau, kept.data()).box_tests;
                }
                const auto t1 = std::chrono::steady_clock::now();
                if (rep >= o.warmup) {
                    const double ns = std::chrono::duration<double, std::nano>(t1 - t0).count();
                    samples[idx][static_cast<std::size_t>(rep - o.warmup)] = ns / static_cast<double>(o.walks);
                }
            }
        }
        // Counts and correctness: one untimed walk per arm from a cleared kept array. Extra groups are kept but not in the
        // reference (overdraw); missed groups are in the reference but not kept (a correctness failure, expected 0).
        for (std::size_t a = 0; a < arms.size(); ++a) {
            const Arm& arm = arms[a];
            const float* prob = arm.kind == ArmKind::Learned ? probs[arm.probs].values.data() + v * nodes : nullptr;
            walker.ClearKept(kept.data());
            counts[a] = walker.Walk(f, arm.kind != ArmKind::Hier, prob, arm.tau, kept.data());
            std::uint64_t kept_n = 0, extra = 0, missed = 0;
            for (std::size_t g = 0; g < tree.groups; ++g) {
                kept_n += kept[g] != 0;
                extra += (kept[g] != 0 && ref[g] == 0);
                missed += (kept[g] == 0 && ref[g] != 0);
            }
            auto& s = samples[a];
            std::sort(s.begin(), s.end());
            const double median = s.empty() ? 0.0
                                            : (s.size() % 2 == 1 ? s[s.size() / 2]
                                                                 : 0.5 * (s[s.size() / 2 - 1] + s[s.size() / 2]));
            const double minimum = s.empty() ? 0.0 : s.front();
            csv << v << ',' << arm.name << ',' << counts[a].box_tests << ',' << counts[a].accepted << ','
                << counts[a].prob_accepts << ',' << kept_n << ',' << extra << ',' << missed << ',' << median << ','
                << minimum << '\n';
        }
        if (v % 64 == 0) std::printf("  view %zu of %zu\n", v, views);
    }
    csv << "# sink," << sink << "\n";
    csv.close();
    std::printf("wrote %s (%zu views, %zu arms)\n", path.c_str(), views, arms.size());
    return kExitOk;
}

}  // namespace

int main(int argc, char** argv) {
    Options o;
    std::string err;
    if (!ParseOptions(argc, argv, o, err)) {
        std::fprintf(stderr, "%s\n", err.c_str());
        return kExitUsage;
    }
    if (o.self_check) return RunSelfCheck();
    return RunTiming(o);
}
