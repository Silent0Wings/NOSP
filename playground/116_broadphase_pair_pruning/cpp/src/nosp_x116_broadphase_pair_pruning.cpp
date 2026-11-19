// Playground idea 116 (a collision broad phase with learned pair pruning per region): the CPU timing tool. Per (scene, frame)
// it times sort-and-sweep over every body (the baseline, arm `sap`) and the learned pass (arm `learned:PROBS:TAU`: region
// lookup by the tree descent, keep the bodies whose region is kept, sort-and-sweep over them), counts the candidate pairs
// and the overlapping pairs each finds, and writes PREFIX_broadphase.csv. No GPU, no engine library: the network runs
// offline in the flow. Plan: .ignore/implementation/plan_broadphase_pair_pruning.md, sections 3.6 and 4.
//
//   nosp_x116_broadphase_pair_pruning --regions R.bin --bodies B.bin --probs NAME=P.bin [--probs ...]
//       --arm NAME=sap [--arm NAME=learned:NAME:TAU ...] --warmup W --repeats R --order-seed S --out PREFIX
//       [--dump-regions PATH] [--self-check]
//
// Timing: one sample is kBlock passes back to back, divided by kBlock (one pass is 10 to 100 microseconds, too short for
// the clock). The arm order of each round is seeded and never repeats the previous round's last arm.
#include <intrin.h>

#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <map>
#include <string>
#include <utility>
#include <vector>

#include "x116_broadphase.hpp"
#include "x116_io.hpp"

namespace {

using nosp::broadphase::Bodies;
using nosp::broadphase::Box;
using nosp::broadphase::CountOverlaps;
using nosp::broadphase::LearnedPass;
using nosp::broadphase::PassCounts;
using nosp::broadphase::Probs;
using nosp::broadphase::Regions;
using nosp::broadphase::RegionOf;
using nosp::broadphase::SapPass;
using nosp::broadphase::Scratch;
using nosp::broadphase::SortOnlyPass;

constexpr const char* kToolName = "nosp_x116_broadphase_pair_pruning";
constexpr int kExitOk = 0;
constexpr int kExitError = 1;
constexpr int kExitSelfCheck = 2;
constexpr int kBlock = 8;  // passes timed back to back per sample

// One timed arm: the baseline, or the learned pass at one probability file and one threshold.
struct Arm {
    std::string name;
    bool sort_only = false;       // the sort of the baseline alone (reported, no sweep)
    bool learned = false;
    std::size_t probs_index = 0;  // learned only: index into the probability files
    float tau = 0.0f;             // learned only: keep a region when its probability is at least tau (float32)
};

struct Options {
    std::string regions_path;
    std::string bodies_path;
    std::string out_prefix;
    std::string dump_path;
    std::vector<std::pair<std::string, std::string>> probs;  // name, path
    std::vector<std::string> arm_specs;
    int warmup = 5;
    int repeats = 20;
    unsigned long long order_seed = 0;
    bool self_check = false;
};

// splitmix64: the arm order of one timing round, independent of the standard library's generators.
std::uint64_t SplitMix64(std::uint64_t& state) {
    std::uint64_t z = (state += 0x9E3779B97F4A7C15ULL);
    z = (z ^ (z >> 30)) * 0xBF58476D1CE4E5B9ULL;
    z = (z ^ (z >> 27)) * 0x94D049BB133111EBULL;
    return z ^ (z >> 31);
}

std::vector<std::string> Split(const std::string& text, char sep) {
    std::vector<std::string> parts;
    std::string current;
    for (char c : text) {
        if (c == sep) {
            parts.push_back(current);
            current.clear();
        } else {
            current.push_back(c);
        }
    }
    parts.push_back(current);
    return parts;
}

// The CPU brand string, recorded in the CSV header so the flow can check the timing host.
std::string HostCpuName() {
    char brand[49] = {};
    for (unsigned leaf = 0; leaf < 3; ++leaf) {
        int regs[4] = {0, 0, 0, 0};
        __cpuid(regs, static_cast<int>(0x80000002u + leaf));
        std::memcpy(brand + 16 * leaf, regs, 16);
    }
    std::string name(brand);
    const std::size_t first = name.find_first_not_of(' ');
    return first == std::string::npos ? std::string() : name.substr(first);
}

bool ParseArgs(int argc, char** argv, Options& o, std::string& error) {
    for (int i = 1; i < argc; ++i) {
        const std::string flag = argv[i];
        std::string text;
        auto value = [&](std::string& dst) -> bool {
            if (i + 1 >= argc) {
                error = flag + " needs a value";
                return false;
            }
            dst = argv[++i];
            return true;
        };
        if (flag == "--self-check") {
            o.self_check = true;
        } else if (flag == "--regions") {
            if (!value(o.regions_path)) return false;
        } else if (flag == "--bodies") {
            if (!value(o.bodies_path)) return false;
        } else if (flag == "--out") {
            if (!value(o.out_prefix)) return false;
        } else if (flag == "--dump-regions") {
            if (!value(o.dump_path)) return false;
        } else if (flag == "--probs") {
            if (!value(text)) return false;
            const std::size_t eq = text.find('=');
            if (eq == std::string::npos || eq == 0) {
                error = "--probs wants NAME=PATH";
                return false;
            }
            o.probs.emplace_back(text.substr(0, eq), text.substr(eq + 1));
        } else if (flag == "--arm") {
            if (!value(text)) return false;
            o.arm_specs.push_back(text);
        } else if (flag == "--warmup") {
            if (!value(text)) return false;
            o.warmup = std::atoi(text.c_str());
        } else if (flag == "--repeats") {
            if (!value(text)) return false;
            o.repeats = std::atoi(text.c_str());
        } else if (flag == "--order-seed") {
            if (!value(text)) return false;
            o.order_seed = std::strtoull(text.c_str(), nullptr, 10);
        } else {
            error = "unknown argument " + flag;
            return false;
        }
    }
    return true;
}

// NAME=sap, NAME=sort, or NAME=learned:PROBSNAME:TAU.
bool ParseArm(const std::string& spec, const std::map<std::string, std::size_t>& probs_index, Arm& arm,
              std::string& error) {
    const std::size_t eq = spec.find('=');
    if (eq == std::string::npos || eq == 0) {
        error = "--arm wants NAME=sap, NAME=sort or NAME=learned:PROBSNAME:TAU, got " + spec;
        return false;
    }
    arm.name = spec.substr(0, eq);
    const std::string kind = spec.substr(eq + 1);
    if (kind == "sap") {
        arm.learned = false;
        arm.sort_only = false;
        return true;
    }
    if (kind == "sort") {
        arm.learned = false;
        arm.sort_only = true;
        return true;
    }
    if (kind.rfind("learned:", 0) == 0) {
        const std::vector<std::string> parts = Split(kind.substr(8), ':');
        if (parts.size() != 2) {
            error = "learned arm wants learned:PROBSNAME:TAU, got " + spec;
            return false;
        }
        const auto found = probs_index.find(parts[0]);
        if (found == probs_index.end()) {
            error = "learned arm names no --probs file: " + parts[0];
            return false;
        }
        char* end = nullptr;
        arm.tau = std::strtof(parts[1].c_str(), &end);
        if (end == parts[1].c_str() || !std::isfinite(arm.tau)) {
            error = "learned arm has a bad TAU: " + parts[1];
            return false;
        }
        arm.learned = true;
        arm.probs_index = found->second;
        return true;
    }
    error = "unknown arm kind in " + spec;
    return false;
}

// A hand tree over two regions: the root splits on x at 5.0 (x <= 5.0 goes left); the left leaf is region 0, the right
// leaf region 1. Used only by the self-check; the flow's regions file is read by ReadRegions.
Regions HandTree() {
    Regions tree;
    tree.count = 2;
    tree.left = {1, -1, -1};
    tree.right = {2, -1, -1};
    tree.region = {-1, 0, 1};
    tree.axis = {0, -1, -1};
    tree.split = {5.0f, 0.0f, 0.0f};
    return tree;
}

// A fixed four-body scene, checked by hand: A and B overlap (region 0), C and D overlap (region 1). The sweep reports both
// pairs; the learned pass with region 0 kept and region 1 dropped reports A-B only; a body centred exactly on the split
// (x = 5.0) goes to the left child, region 0, and a body at x = 5.5 to region 1.
int RunSelfCheck() {
    const std::vector<Box> bodies = {
        {{0.0f, 0.0f, 0.0f}, {1.0f, 1.0f, 1.0f}},
        {{0.5f, 0.5f, 0.5f}, {1.5f, 1.5f, 1.5f}},
        {{10.0f, 0.0f, 0.0f}, {11.0f, 1.0f, 1.0f}},
        {{10.5f, 0.5f, 0.5f}, {11.5f, 1.5f, 1.5f}}};
    const Regions tree = HandTree();
    const Box on_split = {{5.0f, 0.5f, 0.5f}, {5.0f, 0.5f, 0.5f}};
    const Box right_of_split = {{5.5f, 0.5f, 0.5f}, {5.5f, 0.5f, 0.5f}};
    const int count = static_cast<int>(bodies.size());
    const float probs_row[2] = {1.0f, 0.0f};

    Scratch scratch;
    scratch.Size(count);
    const long long truth = CountOverlaps(bodies.data(), count);
    const PassCounts sap = SapPass(bodies.data(), count, scratch);
    const PassCounts learned = LearnedPass(bodies.data(), count, tree, probs_row, 0.5f, scratch);
    const int region_b = RegionOf(bodies[1], tree);
    const int region_c = RegionOf(bodies[2], tree);
    const int region_d = RegionOf(bodies[3], tree);
    const int region_tie = RegionOf(on_split, tree);
    const int region_right = RegionOf(right_of_split, tree);

    const bool ok = truth == 2 && sap.reported == 2 && sap.candidates == 2 && learned.kept == 2 &&
                    learned.reported == 1 && region_b == 0 && region_c == 1 && region_d == 1 && region_tie == 0 && region_right == 1;
    if (!ok) {
        std::cerr << kToolName << ": self-check failed (truth " << truth << ", sap reported " << sap.reported
                  << ", learned reported " << learned.reported << ", learned kept " << learned.kept << ")\n";
        return kExitSelfCheck;
    }
    std::cout << kToolName << ": self-check ok\n";
    return kExitOk;
}

}  // namespace

int main(int argc, char** argv) {
    Options o;
    std::string error;
    if (!ParseArgs(argc, argv, o, error)) {
        std::cerr << kToolName << ": " << error << "\n";
        return kExitError;
    }
    if (o.self_check) {
        return RunSelfCheck();
    }
    if (o.regions_path.empty() || o.bodies_path.empty() || o.out_prefix.empty() || o.arm_specs.empty()) {
        std::cerr << kToolName << ": --regions, --bodies, --arm and --out are required\n";
        return kExitError;
    }
    if (o.warmup < 0 || o.repeats < 1) {
        std::cerr << kToolName << ": --warmup must be 0 or more and --repeats 1 or more\n";
        return kExitError;
    }

    Regions regions;
    if (!nosp::broadphase::ReadRegions(o.regions_path, regions, error)) {
        std::cerr << kToolName << ": " << error << "\n";
        return kExitError;
    }
    Bodies bodies;
    if (!nosp::broadphase::ReadBodies(o.bodies_path, bodies, error)) {
        std::cerr << kToolName << ": " << error << "\n";
        return kExitError;
    }
    const int scenes = bodies.scenes;
    const int frames = bodies.frames;
    const int count = bodies.count;
    const int region_count = regions.count;

    std::vector<Probs> probs(o.probs.size());
    std::map<std::string, std::size_t> probs_index;
    for (std::size_t k = 0; k < o.probs.size(); ++k) {
        const std::string& name = o.probs[k].first;
        if (probs_index.count(name) != 0) {
            std::cerr << kToolName << ": --probs name repeated: " << name << "\n";
            return kExitError;
        }
        if (!nosp::broadphase::ReadProbs(o.probs[k].second, probs[k], error)) {
            std::cerr << kToolName << ": " << error << "\n";
            return kExitError;
        }
        if (probs[k].scenes != scenes || probs[k].frames != frames || probs[k].regions != region_count) {
            std::cerr << kToolName << ": " << name << " has " << probs[k].scenes << "x" << probs[k].frames << "x"
                      << probs[k].regions << ", the bodies and regions say " << scenes << "x" << frames << "x"
                      << region_count << "\n";
            return kExitError;
        }
        probs_index[name] = k;
    }

    std::vector<Arm> arms(o.arm_specs.size());
    std::map<std::string, int> seen;
    for (std::size_t a = 0; a < o.arm_specs.size(); ++a) {
        if (!ParseArm(o.arm_specs[a], probs_index, arms[a], error)) {
            std::cerr << kToolName << ": " << error << "\n";
            return kExitError;
        }
        if (seen[arms[a].name]++ != 0) {
            std::cerr << kToolName << ": arm name repeated: " << arms[a].name << "\n";
            return kExitError;
        }
    }

    // Everything the timed loop touches is allocated here, once.
    Scratch scratch;
    scratch.Size(count);
    const std::size_t arm_count = arms.size();
    const int rounds = o.warmup + o.repeats;
    std::vector<std::vector<double>> samples(arm_count, std::vector<double>(static_cast<std::size_t>(o.repeats), 0.0));
    std::vector<std::size_t> order(arm_count, 0);
    std::vector<PassCounts> counts(arm_count);
    std::vector<std::int32_t> dump;
    const bool want_dump = !o.dump_path.empty();
    if (want_dump) {
        dump.assign(static_cast<std::size_t>(scenes) * frames * count, 0);
    }

    std::ofstream out(o.out_prefix + "_broadphase.csv");
    if (!out) {
        std::cerr << kToolName << ": cannot write " << o.out_prefix << "_broadphase.csv\n";
        return kExitError;
    }
    const std::string host = HostCpuName();
    out << "# tool=" << kToolName << "\n";
    out << "# host_cpu=" << host << "\n";
    out << "# order_seed=" << o.order_seed << "\n";
    out << "# warmup=" << o.warmup << "\n";
    out << "# repeats=" << o.repeats << "\n";
    out << "# scenes=" << scenes << "\n";
    out << "# frames=" << frames << "\n";
    out << "# bodies=" << count << "\n";
    out << "# regions=" << region_count << "\n";
    out << "scene,frame,arm,candidates,reported_pairs,true_pairs,kept_bodies,cpu_ns_median,cpu_ns_min\n";
    out << std::fixed << std::setprecision(3);

    volatile long long sink = 0;
    std::size_t last_arm = arm_count;  // no arm timed yet: the first round may start with any arm
    for (int s = 0; s < scenes; ++s) {
        for (int t = 0; t < frames; ++t) {
            const std::size_t frame = static_cast<std::size_t>(s) * static_cast<std::size_t>(frames) +
                                      static_cast<std::size_t>(t);
            const Box* body_ptr = bodies.boxes.data() + frame * static_cast<std::size_t>(count);
            const long long true_pairs = CountOverlaps(body_ptr, count);
            if (want_dump) {
                for (int i = 0; i < count; ++i) {
                    dump[frame * static_cast<std::size_t>(count) + static_cast<std::size_t>(i)] =
                        RegionOf(body_ptr[i], regions);
                }
            }
            auto run = [&](const Arm& arm) -> PassCounts {
                if (arm.sort_only) {
                    return SortOnlyPass(body_ptr, count, scratch);
                }
                if (!arm.learned) {
                    return SapPass(body_ptr, count, scratch);
                }
                const float* row = probs[arm.probs_index].values.data() + frame * static_cast<std::size_t>(region_count);
                return LearnedPass(body_ptr, count, regions, row, arm.tau, scratch);
            };
            for (std::size_t a = 0; a < arm_count; ++a) {
                counts[a] = run(arms[a]);
            }
            for (int round = 0; round < rounds; ++round) {
                for (std::size_t a = 0; a < arm_count; ++a) {
                    order[a] = a;
                }
                std::uint64_t state = o.order_seed ^ (static_cast<std::uint64_t>(s) << 40) ^
                                      (static_cast<std::uint64_t>(t) << 20) ^ static_cast<std::uint64_t>(round);
                for (std::size_t i = arm_count - 1; i > 0; --i) {
                    const std::size_t j = static_cast<std::size_t>(SplitMix64(state) % (i + 1));
                    std::swap(order[i], order[j]);
                }
                // No arm twice in a row, across rounds and frames: a round that would start with the previous last arm
                // rotates by one (still a permutation).
                if (arm_count > 1 && order[0] == last_arm) {
                    std::rotate(order.begin(), order.begin() + 1, order.end());
                }
                for (std::size_t k = 0; k < arm_count; ++k) {
                    const std::size_t a = order[k];
                    PassCounts c;
                    const auto t0 = std::chrono::steady_clock::now();
                    for (int b = 0; b < kBlock; ++b) {
                        c = run(arms[a]);
                    }
                    const auto t1 = std::chrono::steady_clock::now();
                    sink = c.reported;
                    last_arm = a;
                    if (round >= o.warmup) {
                        const double ns = static_cast<double>(
                                              std::chrono::duration_cast<std::chrono::nanoseconds>(t1 - t0).count()) /
                                          static_cast<double>(kBlock);
                        samples[a][static_cast<std::size_t>(round - o.warmup)] = ns;
                    }
                }
            }
            for (std::size_t a = 0; a < arm_count; ++a) {
                std::vector<double>& v = samples[a];
                std::sort(v.begin(), v.end());
                const PassCounts& c = counts[a];
                out << s << "," << t << "," << arms[a].name << "," << c.candidates << "," << c.reported << ","
                    << true_pairs << "," << c.kept << "," << v[v.size() / 2] << "," << v.front() << "\n";
            }
        }
    }
    out.close();

    if (want_dump) {
        std::ofstream dump_file(o.dump_path, std::ios::binary);
        if (!dump_file) {
            std::cerr << kToolName << ": cannot write " << o.dump_path << "\n";
            return kExitError;
        }
        const std::int32_t head[3] = {static_cast<std::int32_t>(scenes), static_cast<std::int32_t>(frames),
                                      static_cast<std::int32_t>(count)};
        dump_file.write(reinterpret_cast<const char*>(head), sizeof(head));
        dump_file.write(reinterpret_cast<const char*>(dump.data()),
                        static_cast<std::streamsize>(dump.size() * sizeof(std::int32_t)));
    }
    std::cout << kToolName << ": " << scenes << " scenes, " << frames << " frames, " << arm_count << " arms, "
              << rounds << " rounds, sink " << static_cast<long long>(sink) << "\n";
    return kExitOk;
}
