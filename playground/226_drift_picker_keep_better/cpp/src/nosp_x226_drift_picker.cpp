// nosp_x226_drift_picker - idea 226 (the drift picker that keeps the better subtree): a COPY of idea 224's tool
// (nosp_x224_drift_picker.cpp, itself a copy of idea 217's) with one more addition, the keep-better rule below. Idea 217's
// picker files (x217_picker.cpp / x217_picker.hpp) and idea 184's tree source are compiled by path from their own folders.
// Plan: .ignore/implementation/plan_226_drift_picker_keep_better.md.
//
// THE KEEP-BETTER RULE (idea 226). An arm spec of a learned arm or of the growth rule may end in  :keep  (for example
// mlp:FILE:0.4055:keep or growth:2.5:keep); it cannot be combined with :net=. On a frame where subtrees are rebuilt, each
// rebuild root (after ChooseRoots, boxes already refit to this frame) is judged on its own:
//   a. old_cost = SubtreeSah(root);  b. the subtree is copied aside (KeepSave);  c. RebuildSubtree, RefreshTriangles, a refit of
//   the subtree's own boxes, new_cost = SubtreeSah(root);  d. new_cost > old_cost (plain comparison; a non-finite new_cost counts
//   as worse; a non-finite old_cost never rejects): the copy is written back (KeepRestore), the rebuild is "rejected";
//   e. accepted or rejected, the references of the covered candidates are reset as after any rebuild (ResetCovered / ref_area).
// WHAT A REBUILD CHANGES. RebuildSubtree never changes left/right: it only moves groups between the leaves under the root.
// So the saved state is, per node of the subtree: group (leaves), tri, box_min, box_max. Nothing outside the subtree changes:
// ancestors hold the same set of groups, so their boxes (exact min/max of the same boxes) and triangle sums are the same
// after the rebuild and after the restore. No ancestor needs touching; the full RefitAll that the plain path runs after the
// rebuild is still run by a keep arm (it changes nothing, but the arm then pays what the other arms pay: the honest side).
// The scratch (KeepScratch) is sized once per mesh in Run (and the dump and bench paths), next to ReserveScratch.
// WITHOUT the suffix the tool behaves as idea 224's tool without a net: the only addition on the hot path is one bool test per
// rebuild frame; the output files gain columns at the END of the rows (keep_* in PREFIX_totals.csv and PREFIX_fallback.csv,
// keep_ns in PREFIX_profile.csv). The self-check has the keep cases (9a to 9d at the end of SelfCheck).
//
// What follows is idea 224's own header (names of the tool changed), kept as it was.
//
// nosp_x226_drift_picker - idea 224 (the drift picker with a safety net): a COPY of idea 217's tool
// (nosp_x217_drift_picker.cpp) with one addition, the run-time safety net described below.
//
// THE SAFETY NET (idea 224). An arm spec of a learned arm or of the growth rule may end in  :net=M,K,R  (for example
// mlp:FILE:0.4055:net=0.25,16,3 or growth:2.5:net=0.25,16,3). On a frame where a candidate subtree root is rebuilt, the
// SAH sum of that subtree (SubtreeSah) is read just before the rebuild and just after it (after the second refit). If the
// cost after is more than (1 + M) times the cost before, the root is marked poor, its good cost (the cost before) is
// remembered, and it is rebuilt again K frames later whatever the score or the growth rule says, at most R times. A retry is
// judged against (1 + M) times the good cost: within it, the mark is cleared (repaired); else, when retries are left, the next
// retry is K frames later; else the mark is cleared (gave up). A poor root covered by a larger rebuild chosen on the same
// frame loses its mark (the ancestor's rebuild is the event). The state is per arm and per candidate and is reset with the arm.
// WITHOUT the suffix the tool behaves bit for bit as idea 217's tool: the net code is behind a null pointer test in
// GrowthUpdate and LearnedUpdate, adds no read, no write and no clock call when it is off, and the output files only gain
// columns at the END of the rows (net_* in PREFIX_totals.csv and PREFIX_fallback.csv, net_ns in PREFIX_profile.csv).
// The self-check has the net's cases (8a to 8c at the end of SelfCheck).
//
// What follows is idea 217's own header, kept as it was.
//
// nosp_x217_drift_picker - idea 217 (a learned per-node rebuild picker for drifting motion; follows winner 205 and idea
// 203): the time of one tree update over a moving-object path, single thread, for the timed arms, plus untimed replays, the
// label dump and the inference bench. Plan: .ignore/implementation/plan_217_drift_node_picker.md, sections 4, 6, 7 and 9.
//
//   nosp_x226_drift_picker --self-check
//   nosp_x217_drift_picker --tree FILE --motion FILE (--arm NAME=SPEC... | --arms-file FILE) --path-ids a,b,c
//                          --warmup W --repeats R --order-seed S --max-root-depth D --out PREFIX
//                          [--profile] [--tau-replay] [--replay-only] [--write-roots] [--no-update-csv]
//                          [--safety-ratio 6.0] [--growth-tau 2.5] [--allow-battery]
//   nosp_x217_drift_picker --dump [--no-truth] --tree FILE --motion FILE (--arm ... | --arms-file FILE) --path-ids a,b,c
//                          --max-root-depth D --out PREFIX
//   nosp_x217_drift_picker --infer-bench --tree FILE --motion FILE (--arm ... | --arms-file FILE) --path-ids a,b,c
//                          --max-root-depth D --out PREFIX [--bench-reps N]
//
// SPEC is one of:
//   baseline | always_refit | always_rebuild | interval:K | growth:TAU | oracle:R        (idea 184's arms, same rules)
//   rf:FILE:TAU | gbt:FILE:TAU      a flat forest (x217_picker.hpp); a candidate is rebuilt when its score is above TAU
//   gnn:FILE:TAU | mlp:FILE:TAU     the graph network file (mlp: zero rounds, a per-node network)
//   one:K:TAU                       no model: input K (0 to 11) above TAU
//   replay:FILE                     the rebuild roots recorded by --write-roots, applied with no decision cost
// always_rebuild and oracle are replay only (never timed). A name ending in _b shares the family of its twin (A/A control).
//
// The 12 inputs of a candidate (raw ratios, float32, read from the boxes the refit already made; nothing is allocated):
//   0 triangles under the node / mean triangles per group     6 the parent candidate's input 2 (1 at the root)
//   1 depth / max depth                                        7 overlap area of the two children's boxes / the node's area
//   2 box area / area at the last rebuild                      8 summed area of the two children / the node's area
//   3 centre move since the previous frame / diagonal at       9 input 8 at the last rebuild
//     the last rebuild                                        10 the larger area growth of the two children
//   4 frames since the last rebuild                           11 centre travel since the last rebuild / diagonal at the
//   5 box area / area at the previous frame                      last rebuild
// "Last rebuild" resets for every candidate under a rebuilt root (idea 184's reset). A child that is a candidate uses its
// own reference in input 10; a deeper child uses the area it had when its parent's reference was last set.
//
// The learned update: refit every box; the inputs; the scores; then per candidate, in this order: the SAFETY rule (area above
// --safety-ratio times its area at the last rebuild: rebuild whatever the score says), a non-finite score (the growth
// rule's answer at --growth-tau), else score above TAU. The top-most chosen candidates are the rebuild roots. A missing or bad
// model file, or a graph network with rounds on a tree whose top five levels are not full, runs the growth rule at
// --growth-tau for the whole arm; PREFIX_fallback.csv counts every one of these cases.
//
// Timing: as idea 184's tool. Each (round, path, arm) is one timed block: the path's frames run K times (K per path, chosen
// before the rounds so that every timed arm's block lasts at least 5 ms). The reset of the tree is outside the timer; the
// inputs and the inference are inside it.
// Output: PREFIX_timing.csv (path, arm, K, median and minimum block time), PREFIX_update.csv (per path, frame and arm, from
// one untimed replay: rebuilt roots and nodes, SAH sum, min and max score), PREFIX_totals.csv (the same summed per path and
// arm), PREFIX_fallback.csv (the fallback counts of the replay), with --profile PREFIX_profile.csv (phase timers of one
// pass), with --write-roots PREFIX_roots_ARM.bin per arm. --replay-only writes the replay files only (nothing is timed).
// --dump writes PREFIX_rows.bin (float32 rows: arm, path, frame, cand, 12 inputs, refit SAH, fresh-split SAH, log ratio,
// own_root, covered, score) and PREFIX_rows.txt (the column names, the arms and the candidates' parents); the arms are the
// trajectories whose states are labelled. --infer-bench writes PREFIX_infer.csv (per path and learned arm: the input build per
// frame, and the model alone per frame: p50, p95, p99 over blocks of 32 frames).
// Exit codes: 0 written, 1 error, 2 bad input or usage, 3 on battery without --allow-battery.
//
// The tree and its update live in idea 184's x184_tree.hpp/.cpp, compiled by path and not edited. The engine-rule,
// growth-rule and oracle updates below are copies of the functions in idea 184's main file (they live there, not in its
// tree file); the flow checks them against the pinned x184 tool on the same paths.

#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <initializer_list>
#include <limits>
#include <memory>
#include <random>
#include <span>
#include <stdexcept>
#include <string>
#include <utility>
#include <vector>

#include "PowerStatus.hpp"
#include "x184_tree.hpp"
#include "x217_picker.hpp"

namespace {

using nosp::x184::Scratch;
using nosp::x184::Shape;
using nosp::x184::Tree;
namespace px = nosp::x217;

constexpr const char* kTag = "[x226_drift_picker]";
constexpr double kSahFactor = 1.2;     // the engine rule's rebuild factor (idea 184)
constexpr double kBlockNs = 5.0e6;     // every timed block lasts at least 5 ms (K runs of the path)
constexpr std::size_t kMaxOrderDraws = 100000;
constexpr std::size_t kBoxFloats = 6;
constexpr std::size_t kC = px::kTopNodes;   // candidates at most: the top five levels
constexpr std::size_t kF = px::kFeatures;   // inputs per candidate
constexpr double kEps = 1e-6;
constexpr std::int32_t kRootsMagic = 2172;
constexpr std::int32_t kRowsMagic = 2173;
constexpr std::size_t kRowCols = 4 + kF + 6;  // arm, path, frame, cand, inputs, refit, fresh, log ratio, own_root, covered, score
constexpr std::size_t kBenchBlock = 32;

enum class Kind { Baseline, AlwaysRefit, AlwaysRebuild, Interval, Growth, Oracle, Learned, Replay };
enum class Model { None, Forest, Gnn, One };

struct Args {
    std::string tree;
    std::string motion;
    std::string out;
    std::string arms_file;
    std::vector<std::string> arms;  // "NAME=SPEC"
    std::vector<std::size_t> path_ids;
    std::size_t warmup = 3;
    std::size_t repeats = 20;
    std::size_t bench_reps = 20;
    std::uint32_t order_seed = 0;
    std::int32_t max_root_depth = 4;
    double safety_ratio = 6.0;
    float growth_tau = 2.5f;
    bool allow_battery = false;
    bool self_check = false;
    bool dump = false;
    bool no_truth = false;
    bool tau_replay = false;
    bool profile = false;
    bool replay_only = false;
    bool write_roots = false;
    bool no_update = false;
    bool infer_bench = false;
};

struct Motion {
    std::size_t paths = 0;
    std::size_t frames = 0;
    std::size_t groups = 0;
    std::vector<float> boxes;  // (paths, frames, groups, 6)
};

/// The safety net's setting of one arm (idea 224): the suffix :net=M,K,R of the arm spec. Off by default.
struct NetSpec {
    bool on = false;
    double margin = 0.0;        // M: poor when the cost after a rebuild is above (1 + M) times the cost before
    std::int32_t gap = 0;       // K: frames from a poor rebuild to its retry
    std::int32_t retries = 0;   // R: retries at most, in a row
};

struct ArmSpec {
    std::string name;
    NetSpec net;
    bool keep = false;                // idea 226: the :keep suffix (keep the better of the old and the rebuilt subtree)
    std::string model_name = "none";  // rf, gbt, gnn, mlp, one, none
    Kind kind = Kind::Baseline;
    Model model = Model::None;
    float tau = 0.0f;          // growth: area ratio; learned: score threshold; oracle: fresh-split ratio
    std::int32_t interval = 0;
    std::size_t one_index = 0;
    bool replay_only = false;  // untimed: always_rebuild and oracle
    bool model_ok = true;      // false: the model file is missing or bad
    bool use_growth = false;   // the whole arm runs the growth rule (bad file, or a network with rounds on a top that is not full)
    int family = 0;
    std::string model_error;
    px::Forest forest;
    px::Gnn gnn;
    // replay
    std::vector<std::size_t> replay_paths;
    std::size_t replay_frames = 0;
    std::size_t replay_cands = 0;
    std::vector<std::uint32_t> masks;  // (paths, frames): bit c set = candidate c is a rebuild root
};

/// The fallback counts of one arm on one path (filled by the learned update; read after the untimed replay).
struct Counters {
    std::uint64_t growth_frames = 0;     // frames run by the growth rule for the whole arm
    std::uint64_t safety_frames = 0;
    std::uint64_t safety_nodes = 0;
    std::uint64_t nonfinite_frames = 0;
    std::uint64_t nonfinite_nodes = 0;
    // The safety net (idea 224); all zero when the arm has no net.
    std::uint64_t net_checks = 0;        // rebuilds checked (SAH read before and after)
    std::uint64_t net_poor = 0;          // rebuilds marked poor
    std::uint64_t net_retries = 0;       // rebuilds of a poor-marked root
    std::uint64_t net_repaired = 0;      // marks cleared because the rebuilt cost came back within the margin
    std::uint64_t net_gave_up = 0;       // marks cleared because the retries ran out
    // The keep-better rule (idea 226); all zero when the arm has no :keep.
    std::uint64_t keep_checks = 0;           // rebuilds judged
    std::uint64_t keep_rejected = 0;         // rebuilds undone (the new cost was above the old)
    std::uint64_t keep_rejected_nodes = 0;   // nodes of the rejected rebuilds
};

/// Scratch of the keep-better rule (idea 226), sized once per mesh: nothing is allocated in the frame loop. Holds the node ids
/// of one subtree (parents before children) and its saved group, triangle sum and box per node.
struct KeepScratch {
    std::vector<std::int32_t> node;
    std::vector<std::int32_t> group;
    std::vector<std::int32_t> tri;
    std::vector<float> box;          // 6 floats per saved node: min xyz, max xyz
    std::size_t count = 0;           // nodes saved by the last KeepSave
    bool swap_costs = false;         // SELF-CHECK ONLY: judge the new cost as the old and the old as the new
    void Reserve(std::size_t nodes) {
        node.assign(nodes, 0);
        group.assign(nodes, 0);
        tri.assign(nodes, 0);
        box.assign(6 * nodes, 0.0f);
    }
};

/// The net's state of one arm, per candidate (idea 224). Fixed size; nothing is allocated.
struct NetState {
    std::uint8_t poor[kC] = {};          // 1: marked poor
    double good_cost[kC] = {};           // the subtree cost before the first poor rebuild
    std::int64_t retry_frame[kC] = {};   // the frame of the next retry
    std::int32_t left[kC] = {};          // retries still allowed
    std::uint8_t is_root[kC] = {};       // scratch of one frame: candidate is a rebuild root
    double before[kC] = {};              // scratch of one frame: its cost before the rebuild
};

struct ArmState {
    NetState net;
    Tree tree;
    Tree fresh;                       // scratch copy for the fresh-split SAH (oracle and dump)
    double sah_at_rebuild = 0.0;      // baseline
    double prev_centre[3 * kC] = {};  // the centres at the end of the previous frame
    double prev_area[kC] = {};
    double ref_area[kC] = {};         // the box area at the last rebuild (reset under a rebuilt root)
    double ref_diag[kC] = {};
    double ref_frame[kC] = {};
    double ref_centre[3 * kC] = {};
    double ref_child_sum[kC] = {};    // input 8 at the last rebuild
    double ref_child_area[2 * kC] = {};
    const std::uint32_t* replay = nullptr;  // the recorded masks of the bound path (replay arm)
    Counters cnt;
};

/// The static layout of the candidates (the tree's shape never changes; only which group sits in which leaf).
struct Topo {
    std::size_t n = 0;                 // candidates
    std::int32_t node[kC] = {};
    std::int32_t parent[kC] = {};      // parent candidate, -1 at the root
    std::int32_t lnode[kC] = {};
    std::int32_t rnode[kC] = {};
    std::int32_t lcand[kC] = {};       // the child's candidate index, -1 when the child is deeper than the cap or a leaf
    std::int32_t rcand[kC] = {};
    float depth_norm[kC] = {};
    double inv_mean_tri = 1.0;
    std::int32_t cand_of_heap[kC] = {};  // breadth-first slot -> candidate (-1 when absent)
    bool heap_full = false;              // the top five levels are a full binary tree of 31 inner nodes
    bool heap_identity = false;          // and candidate i sits at slot i
    std::vector<std::int32_t> cand_of_node;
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
    std::uint64_t net = 0;   // idea 224: the two SAH reads and the net's bookkeeping (0 when the arm has no net)
    std::uint64_t keep = 0;  // idea 226: the two SAH reads, the copy aside and the copy back (0 when the arm has no :keep)
};

/// Per update, reused, fixed size: nothing here is allocated in the frame loop.
struct Work {
    double area[kC] = {};
    double centre[3 * kC] = {};
    double growth[kC] = {};
    double refit[kC] = {};   // the oracle's labels
    double fresh[kC] = {};
    float feat[kC * kF] = {};
    float score[kC] = {};
    float keep[kC] = {};
    float perm_feat[kC * kF] = {};
    float perm_score[kC] = {};
    Phases ph;
    bool profile = false;
    KeepScratch* ks = nullptr;  // idea 226: set by the run for keep arms (null: no keep arm can run)
};

struct Cfg {
    double safety = 6.0;
    float growth_tau = 2.5f;
};

struct Outcome {
    std::size_t roots = 0;
    std::size_t nodes = 0;
    double sah_sum = 0.0;  // filled by the replay only
    float score_min = 0.0f;
    float score_max = 0.0f;
    std::uint32_t mask = 0;  // filled by the replay only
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
        else if (flag == "--no-truth") a.no_truth = true;
        else if (flag == "--tau-replay") a.tau_replay = true;
        else if (flag == "--profile") a.profile = true;
        else if (flag == "--replay-only") a.replay_only = true;
        else if (flag == "--write-roots") a.write_roots = true;
        else if (flag == "--no-update-csv") a.no_update = true;
        else if (flag == "--infer-bench") a.infer_bench = true;
        else if (flag == "--allow-battery") a.allow_battery = true;
        else if (flag == "--tree") a.tree = next();
        else if (flag == "--motion") a.motion = next();
        else if (flag == "--out") a.out = next();
        else if (flag == "--arms-file") a.arms_file = next();
        else if (flag == "--arm") a.arms.push_back(next());
        else if (flag == "--warmup") a.warmup = std::strtoull(next().c_str(), nullptr, 10);
        else if (flag == "--repeats") a.repeats = std::strtoull(next().c_str(), nullptr, 10);
        else if (flag == "--bench-reps") a.bench_reps = std::strtoull(next().c_str(), nullptr, 10);
        else if (flag == "--order-seed") a.order_seed = static_cast<std::uint32_t>(std::strtoul(next().c_str(), nullptr, 10));
        else if (flag == "--max-root-depth") a.max_root_depth = static_cast<std::int32_t>(std::strtol(next().c_str(), nullptr, 10));
        else if (flag == "--safety-ratio") a.safety_ratio = std::strtod(next().c_str(), nullptr);
        else if (flag == "--growth-tau") a.growth_tau = std::strtof(next().c_str(), nullptr);
        else if (flag == "--path-ids") a.path_ids = ParseList(next());
        else Usage("unknown flag " + flag);
    }
    return a;
}

/// The arms of --arms-file: one NAME=SPEC per line; empty lines and lines starting with # are skipped.
void ReadArmsFile(const std::string& path, std::vector<std::string>& out) {
    std::FILE* f = std::fopen(path.c_str(), "rb");
    if (f == nullptr) throw std::runtime_error("cannot open arms file " + path);
    std::string text;
    char buf[1 << 14];
    std::size_t got = 0;
    while ((got = std::fread(buf, 1, sizeof buf, f)) > 0) text.append(buf, got);
    std::fclose(f);
    std::size_t start = 0;
    while (start < text.size()) {
        auto end = text.find('\n', start);
        if (end == std::string::npos) end = text.size();
        std::string line = text.substr(start, end - start);
        while (!line.empty() && (line.back() == '\r' || line.back() == ' ' || line.back() == '\t')) line.pop_back();
        std::size_t lead = 0;
        while (lead < line.size() && (line[lead] == ' ' || line[lead] == '\t')) ++lead;
        line = line.substr(lead);
        if (!line.empty() && line[0] != '#') out.push_back(line);
        start = end + 1;
    }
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

/// The roots file of --write-roots: int32 [magic, paths, frames, candidates], int32 path ids, uint32 masks (paths, frames).
void LoadRoots(const std::string& path, ArmSpec& a) {
    std::FILE* f = std::fopen(path.c_str(), "rb");
    if (f == nullptr) throw std::runtime_error("cannot open roots file " + path);
    std::int32_t head[4] = { 0, 0, 0, 0 };
    if (std::fread(head, sizeof(std::int32_t), 4, f) != 4 || head[0] != kRootsMagic || head[1] <= 0 || head[2] <= 0 ||
        head[3] < 0 || head[3] > static_cast<std::int32_t>(kC)) {
        std::fclose(f);
        throw std::runtime_error("roots file " + path + " has no valid header");
    }
    const auto paths = static_cast<std::size_t>(head[1]);
    a.replay_frames = static_cast<std::size_t>(head[2]);
    a.replay_cands = static_cast<std::size_t>(head[3]);
    std::vector<std::int32_t> ids(paths);
    a.masks.resize(paths * a.replay_frames);
    const bool ok = std::fread(ids.data(), sizeof(std::int32_t), paths, f) == paths &&
                    std::fread(a.masks.data(), sizeof(std::uint32_t), a.masks.size(), f) == a.masks.size();
    std::fclose(f);
    if (!ok) throw std::runtime_error("roots file " + path + " is short");
    a.replay_paths.clear();
    for (const std::int32_t v : ids) a.replay_paths.push_back(static_cast<std::size_t>(v));
}

/// The text after ":net=": M,K,R (margin of at least 0, gap of at least 1 frame, retries of at least 1).
NetSpec ParseNet(const std::string& v, const std::string& whole) {
    const auto c1 = v.find(',');
    const auto c2 = c1 == std::string::npos ? std::string::npos : v.find(',', c1 + 1);
    if (c1 == std::string::npos || c2 == std::string::npos || v.find(',', c2 + 1) != std::string::npos) {
        Usage("the net suffix wants :net=M,K,R, got " + whole);
    }
    NetSpec n;
    n.on = true;
    n.margin = std::strtod(v.substr(0, c1).c_str(), nullptr);
    n.gap = static_cast<std::int32_t>(std::strtol(v.substr(c1 + 1, c2 - c1 - 1).c_str(), nullptr, 10));
    n.retries = static_cast<std::int32_t>(std::strtol(v.substr(c2 + 1).c_str(), nullptr, 10));
    if (!std::isfinite(n.margin) || n.margin < 0.0 || n.gap < 1 || n.retries < 1) {
        Usage("the net wants M of at least 0, K of at least 1 and R of at least 1, got " + whole);
    }
    return n;
}

ArmSpec ParseArm(const std::string& text, const std::vector<ArmSpec>& earlier) {
    const auto eq = text.find('=');
    if (eq == std::string::npos) Usage("--arm wants NAME=SPEC, got " + text);
    ArmSpec a;
    a.name = text.substr(0, eq);
    if (a.name.empty() || a.name.find(',') != std::string::npos) Usage("an arm name must not be empty or hold a comma: " + text);
    std::string spec_text = text.substr(eq + 1);
    // Idea 226: an optional last suffix ":keep" (keep the better of the old and the rebuilt subtree); not with ":net=".
    constexpr const char* kKeepSuffix = ":keep";
    constexpr std::size_t kKeepLen = 5;
    if (spec_text.size() > kKeepLen && spec_text.compare(spec_text.size() - kKeepLen, kKeepLen, kKeepSuffix) == 0) {
        a.keep = true;
        spec_text.resize(spec_text.size() - kKeepLen);
    }
    // Idea 224: an optional suffix ":net=M,K,R" (the safety net) ends the spec of a learned arm or a growth arm.
    const auto net_at = spec_text.rfind(":net=");
    if (net_at != std::string::npos) {
        a.net = ParseNet(spec_text.substr(net_at + 5), text);
        spec_text.resize(net_at);
    }
    const std::string spec = spec_text;
    // FILE:TAU after a model prefix; the file may hold a drive colon, the tau follows the last one.
    auto file_tau = [&](std::size_t skip, std::string& file) {
        const std::string rest = spec.substr(skip);
        const auto colon = rest.rfind(':');
        if (colon == std::string::npos || colon == 0) Usage("a model arm wants KIND:FILE:TAU, got " + spec);
        file = rest.substr(0, colon);
        a.tau = std::strtof(rest.c_str() + colon + 1, nullptr);
    };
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
    } else if (spec.rfind("oracle:", 0) == 0) {
        a.kind = Kind::Oracle;
        a.replay_only = true;
        a.tau = std::strtof(spec.c_str() + 7, nullptr);
        if (!(a.tau > 0.0f)) Usage("oracle wants a ratio above 0, got " + spec);
    } else if (spec.rfind("rf:", 0) == 0 || spec.rfind("gbt:", 0) == 0) {
        const bool rf = spec[0] == 'r';
        a.kind = Kind::Learned;
        a.model = Model::Forest;
        a.model_name = rf ? "rf" : "gbt";
        std::string file;
        file_tau(rf ? 3 : 4, file);
        try {
            px::LoadForest(file, a.forest);
        } catch (const std::exception& e) {
            a.model_ok = false;
            a.model_error = e.what();
        }
    } else if (spec.rfind("gnn:", 0) == 0 || spec.rfind("mlp:", 0) == 0) {
        const bool mlp = spec[0] == 'm';
        a.kind = Kind::Learned;
        a.model = Model::Gnn;
        a.model_name = mlp ? "mlp" : "gnn";
        std::string file;
        file_tau(4, file);
        try {
            px::LoadGnn(file, a.gnn);
            if (mlp && a.gnn.rounds != 0) throw std::runtime_error("an mlp arm wants a network file with zero rounds: " + file);
        } catch (const std::exception& e) {
            a.model_ok = false;
            a.model_error = e.what();
        }
    } else if (spec.rfind("one:", 0) == 0) {
        const std::string rest = spec.substr(4);
        const auto colon = rest.find(':');
        if (colon == std::string::npos) Usage("one wants one:K:TAU, got " + spec);
        a.kind = Kind::Learned;
        a.model = Model::One;
        a.model_name = "one";
        a.one_index = std::strtoull(rest.substr(0, colon).c_str(), nullptr, 10);
        if (a.one_index >= kF) Usage("one wants an input index of 0 to 11, got " + spec);
        a.tau = std::strtof(rest.c_str() + colon + 1, nullptr);
    } else if (spec.rfind("replay:", 0) == 0) {
        a.kind = Kind::Replay;
        LoadRoots(spec.substr(7), a);  // a missing roots file is an error: there is no rule to fall back to
    } else {
        Usage("arm spec must be baseline, always_refit, always_rebuild, interval:K, growth:TAU, oracle:R, rf:FILE:TAU, "
              "gbt:FILE:TAU, gnn:FILE:TAU, mlp:FILE:TAU, one:K:TAU or replay:FILE, got " + spec);
    }
    if (a.kind == Kind::Learned && !std::isfinite(a.tau)) Usage("the threshold of a model arm must be finite: " + spec);
    if (a.net.on && a.kind != Kind::Learned && a.kind != Kind::Growth) {
        Usage("the :net=M,K,R suffix is for learned arms and growth arms only, got " + text);
    }
    if (a.keep && a.net.on) Usage("the :keep suffix cannot be combined with :net=, got " + text);
    if (a.keep && a.kind != Kind::Learned && a.kind != Kind::Growth) {
        Usage("the :keep suffix is for learned arms and growth arms only, got " + text);
    }
    // NAME_b is the A/A twin of NAME: the same family, so the order rule never draws the two back to back.
    a.family = -1;
    if (a.name.size() > 2 && a.name.compare(a.name.size() - 2, 2, "_b") == 0) {
        const std::string twin = a.name.substr(0, a.name.size() - 2);
        for (const ArmSpec& e : earlier) {
            if (e.name == twin) a.family = e.family;
        }
    }
    return a;
}

// ---- order (idea 80's rule, as idea 184's tool copies it) --------------------------------------------------------------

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

// ---- box helpers (idea 184's) --------------------------------------------------------------------------------------------

inline double BoxSah(const Tree& t, std::size_t k) {
    const double dx = std::max(0.0f, t.box_max[3 * k] - t.box_min[3 * k]);
    const double dy = std::max(0.0f, t.box_max[3 * k + 1] - t.box_min[3 * k + 1]);
    const double dz = std::max(0.0f, t.box_max[3 * k + 2] - t.box_min[3 * k + 2]);
    return 2.0 * (dx * dy + dy * dz + dz * dx);
}

inline double BoxDiag(const Tree& t, std::size_t k) {
    double sum = 0.0;
    for (std::size_t a = 0; a < 3; ++a) {
        const double d = static_cast<double>(t.box_max[3 * k + a]) - static_cast<double>(t.box_min[3 * k + a]);
        sum += d * d;
    }
    return std::sqrt(sum) + 1e-6;
}

inline void BoxCentre(const Tree& t, std::size_t k, double* out) {
    for (std::size_t a = 0; a < 3; ++a) {
        out[a] = 0.5 * (static_cast<double>(t.box_min[3 * k + a]) + static_cast<double>(t.box_max[3 * k + a]));
    }
}

/// The surface area of the box shared by nodes a and b (0 when they do not overlap along an axis).
inline double OverlapArea(const Tree& t, std::size_t a, std::size_t b) {
    double d[3];
    for (std::size_t x = 0; x < 3; ++x) {
        const double lo = std::max(t.box_min[3 * a + x], t.box_min[3 * b + x]);
        const double hi = std::min(t.box_max[3 * a + x], t.box_max[3 * b + x]);
        d[x] = hi - lo;
        if (d[x] < 0.0) return 0.0;
    }
    return 2.0 * (d[0] * d[1] + d[1] * d[2] + d[2] * d[0]);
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

// ---- layout ----------------------------------------------------------------------------------------------------------------

Topo MakeTopo(const Tree& t, const Shape& shape) {
    Topo tp;
    tp.n = shape.cand.size();
    if (tp.n > kC) Usage("this tool takes at most 31 candidates (--max-root-depth of 4 or less)");
    tp.cand_of_node.assign(t.left.size(), -1);
    for (std::size_t c = 0; c < tp.n; ++c) tp.cand_of_node[static_cast<std::size_t>(shape.cand[c])] = static_cast<std::int32_t>(c);
    for (std::size_t c = 0; c < kC; ++c) {
        tp.parent[c] = -1;
        tp.lcand[c] = -1;
        tp.rcand[c] = -1;
        tp.cand_of_heap[c] = -1;
    }
    for (std::size_t c = 0; c < tp.n; ++c) {
        const auto k = static_cast<std::size_t>(shape.cand[c]);
        tp.node[c] = shape.cand[c];
        tp.parent[c] = shape.parent[c];
        tp.lnode[c] = t.left[k];
        tp.rnode[c] = t.right[k];
        tp.lcand[c] = tp.cand_of_node[static_cast<std::size_t>(t.left[k])];
        tp.rcand[c] = tp.cand_of_node[static_cast<std::size_t>(t.right[k])];
        tp.depth_norm[c] = static_cast<float>(shape.depth_norm[c]);
    }
    tp.inv_mean_tri = 1.0 / shape.mean_group_tri;
    // The breadth-first slots of the network: slot 0 is the root candidate, the children of slot i are 2i+1 and 2i+2.
    if (tp.n > 0 && shape.parent[0] < 0) tp.cand_of_heap[0] = 0;
    for (std::size_t slot = 0; slot < kC; ++slot) {
        const std::int32_t c = tp.cand_of_heap[slot];
        if (c < 0 || 2 * slot + 2 >= kC) continue;
        tp.cand_of_heap[2 * slot + 1] = tp.lcand[static_cast<std::size_t>(c)];
        tp.cand_of_heap[2 * slot + 2] = tp.rcand[static_cast<std::size_t>(c)];
    }
    tp.heap_full = tp.n == kC;
    tp.heap_identity = tp.heap_full;
    for (std::size_t slot = 0; slot < kC; ++slot) {
        if (tp.cand_of_heap[slot] < 0) tp.heap_full = false;
        if (tp.cand_of_heap[slot] != static_cast<std::int32_t>(slot)) tp.heap_identity = false;
    }
    if (!tp.heap_full) tp.heap_identity = false;
    return tp;
}

// ---- the references (idea 184's reset, with the added inputs) ---------------------------------------------------------

/// Candidate c takes its present box as its reference: area, diagonal, centre, the children's areas, and the frame number.
inline void SetRef(ArmState& st, const Topo& tp, std::size_t c, double frame) {
    const Tree& t = st.tree;
    const auto k = static_cast<std::size_t>(tp.node[c]);
    const double a = BoxSah(t, k);
    const double al = BoxSah(t, static_cast<std::size_t>(tp.lnode[c]));
    const double ar = BoxSah(t, static_cast<std::size_t>(tp.rnode[c]));
    st.ref_area[c] = a;
    st.ref_diag[c] = BoxDiag(t, k);
    st.ref_frame[c] = frame;
    BoxCentre(t, k, &st.ref_centre[3 * c]);
    st.ref_child_area[2 * c] = al;
    st.ref_child_area[2 * c + 1] = ar;
    st.ref_child_sum[c] = (al + ar) / (a + kEps);
}

/// Untimed: the arm's tree back to frame 0 (initial tree refit to frame0, triangle sums) and every reference at frame 0.
void ResetArm(ArmState& st, const Tree& initial, std::span<const float> frame0, const Topo& tp) {
    st.tree = initial;
    nosp::x184::RefitAll(st.tree, frame0);
    nosp::x184::SumTriangles(st.tree);
    st.sah_at_rebuild = nosp::x184::SahSum(st.tree);
    st.net = NetState{};  // idea 224: the net's marks start empty for every new path (untimed; the state exists for every arm)
    for (std::size_t c = 0; c < tp.n; ++c) {
        const auto k = static_cast<std::size_t>(tp.node[c]);
        BoxCentre(st.tree, k, &st.prev_centre[3 * c]);
        st.prev_area[c] = BoxSah(st.tree, k);
        SetRef(st, tp, c, 0.0);
    }
}

/// Every candidate under a rebuilt root (the root included, as ChooseRoots marks them) takes its new reference.
inline void ResetCovered(ArmState& st, const Topo& tp, const std::uint8_t* covered, std::size_t frame) {
    for (std::size_t c = 0; c < tp.n; ++c) {
        if (covered[c]) SetRef(st, tp, c, static_cast<double>(frame));
    }
}

/// End of a frame: the centres and areas the next frame compares with. Without a rebuild this frame the values the inputs
/// already computed are copied; after a rebuild they are read again from the tree.
inline void EndFrame(ArmState& st, const Topo& tp, const Work& w, bool rebuilt) {
    if (!rebuilt) {
        std::memcpy(st.prev_centre, w.centre, 3 * tp.n * sizeof(double));
        std::memcpy(st.prev_area, w.area, tp.n * sizeof(double));
        return;
    }
    for (std::size_t c = 0; c < tp.n; ++c) {
        const auto k = static_cast<std::size_t>(tp.node[c]);
        BoxCentre(st.tree, k, &st.prev_centre[3 * c]);
        st.prev_area[c] = BoxSah(st.tree, k);
    }
}

/// The 12 inputs of every candidate from the live tree, which must be refit to this frame already (see the file header).
void ComputeInputs(const ArmState& st, const Topo& tp, std::size_t frame, Work& w) {
    const Tree& t = st.tree;
    std::uint64_t clock = w.profile ? NowNs() : 0;
    for (std::size_t c = 0; c < tp.n; ++c) {
        const auto k = static_cast<std::size_t>(tp.node[c]);
        BoxCentre(t, k, &w.centre[3 * c]);
        w.area[c] = BoxSah(t, k);
    }
    clock = Lap(w.profile, w.ph.sah_terms, clock);
    const double fr = static_cast<double>(frame);
    for (std::size_t c = 0; c < tp.n; ++c) {
        const auto k = static_cast<std::size_t>(tp.node[c]);
        const auto l = static_cast<std::size_t>(tp.lnode[c]);
        const auto r = static_cast<std::size_t>(tp.rnode[c]);
        const std::int32_t lc = tp.lcand[c];
        const std::int32_t rc = tp.rcand[c];
        const double a = w.area[c];
        const double inv_a = 1.0 / (a + kEps);
        const double inv_diag = 1.0 / st.ref_diag[c];
        const double g = (a + kEps) / (st.ref_area[c] + kEps);
        w.growth[c] = g;
        double moved = 0.0;
        double travel = 0.0;
        for (std::size_t x = 0; x < 3; ++x) {
            const double d = w.centre[3 * c + x] - st.prev_centre[3 * c + x];
            const double e = w.centre[3 * c + x] - st.ref_centre[3 * c + x];
            moved += d * d;
            travel += e * e;
        }
        const double al = lc >= 0 ? w.area[static_cast<std::size_t>(lc)] : BoxSah(t, l);
        const double ar = rc >= 0 ? w.area[static_cast<std::size_t>(rc)] : BoxSah(t, r);
        const double gl = (al + kEps) / ((lc >= 0 ? st.ref_area[static_cast<std::size_t>(lc)] : st.ref_child_area[2 * c]) + kEps);
        const double gr = (ar + kEps) / ((rc >= 0 ? st.ref_area[static_cast<std::size_t>(rc)] : st.ref_child_area[2 * c + 1]) + kEps);
        const std::int32_t p = tp.parent[c];
        float* x = &w.feat[c * kF];
        x[0] = static_cast<float>(static_cast<double>(t.tri[k]) * tp.inv_mean_tri);
        x[1] = tp.depth_norm[c];
        x[2] = static_cast<float>(g);
        x[3] = static_cast<float>(std::sqrt(moved) * inv_diag);
        x[4] = static_cast<float>(fr - st.ref_frame[c]);
        x[5] = static_cast<float>((a + kEps) / (st.prev_area[c] + kEps));
        x[6] = p >= 0 ? static_cast<float>(w.growth[static_cast<std::size_t>(p)]) : 1.0f;
        x[7] = static_cast<float>(OverlapArea(t, l, r) * inv_a);
        x[8] = static_cast<float>((al + ar) * inv_a);
        x[9] = static_cast<float>(st.ref_child_sum[c]);
        x[10] = static_cast<float>(std::max(gl, gr));
        x[11] = static_cast<float>(std::sqrt(travel) * inv_diag);
    }
    Lap(w.profile, w.ph.features, clock);
}

/// The scores of the candidates from their inputs (candidate order in, candidate order out). No allocation.
inline void ScoreRows(const ArmSpec& arm, const Topo& tp, const float* feat, float* score, Work& w) {
    switch (arm.model) {
        case Model::Forest:
            for (std::size_t c = 0; c < tp.n; ++c) score[c] = px::ForestScore(arm.forest, feat + c * kF);
            break;
        case Model::One:
            for (std::size_t c = 0; c < tp.n; ++c) score[c] = feat[c * kF + arm.one_index];
            break;
        case Model::Gnn:
            if (arm.gnn.rounds == 0 || tp.heap_identity) {
                // Rows past the last candidate are zero (never written), so a short top is safe with zero rounds.
                float all[kC];
                px::GnnScoreAvx2(arm.gnn, feat, all);
                for (std::size_t c = 0; c < tp.n; ++c) score[c] = all[c];
            } else {
                for (std::size_t slot = 0; slot < kC; ++slot) {
                    std::memcpy(w.perm_feat + slot * kF, feat + static_cast<std::size_t>(tp.cand_of_heap[slot]) * kF,
                                kF * sizeof(float));
                }
                px::GnnScoreAvx2(arm.gnn, w.perm_feat, w.perm_score);
                for (std::size_t slot = 0; slot < kC; ++slot) score[static_cast<std::size_t>(tp.cand_of_heap[slot])] = w.perm_score[slot];
            }
            break;
        case Model::None:
            for (std::size_t c = 0; c < tp.n; ++c) score[c] = std::numeric_limits<float>::quiet_NaN();
            break;
    }
}

// ---- the safety net (idea 224; see the file header) ------------------------------------------------------------------------
// Used only by an arm whose spec has the :net=M,K,R suffix. GrowthUpdate and LearnedUpdate call these behind a null test, so
// an arm without the suffix runs exactly the code of idea 217's tool.

/// A poor-marked candidate whose retry frame has come is a rebuild candidate whatever its score or growth says (keep below 0.5).
inline void NetForce(const NetState& net, std::size_t n, std::size_t frame, float* keep) {
    const auto fr = static_cast<std::int64_t>(frame);
    for (std::size_t c = 0; c < n; ++c) {
        if (net.poor[c] && fr >= net.retry_frame[c]) keep[c] = 0.0f;
    }
}

/// The verdict on one checked rebuild of candidate c at \p frame, from the subtree cost before and after it (pure: no tree).
/// An unmarked root is marked poor when after > (1 + M) * before (the good cost is the cost before, R retries are allowed).
/// A marked root that is rebuilt (the retry, or any earlier rebuild of it) is a retry: it uses one of the R, and is judged
/// against (1 + M) times the good cost: within it the mark is cleared (repaired); else with retries left the next retry is
/// K frames later; else the mark is cleared (gave up). A cost that is not a number is never within the margin.
inline void NetJudge(const NetSpec& spec, NetState& net, Counters& cnt, std::size_t c, std::size_t frame, double before,
                     double after) {
    ++cnt.net_checks;
    const double limit = 1.0 + spec.margin;
    if (net.poor[c]) {
        ++cnt.net_retries;
        --net.left[c];
        if (after <= limit * net.good_cost[c]) {
            net.poor[c] = 0;
            ++cnt.net_repaired;
        } else if (net.left[c] > 0) {
            net.retry_frame[c] = static_cast<std::int64_t>(frame) + spec.gap;
        } else {
            net.poor[c] = 0;
            ++cnt.net_gave_up;
        }
        return;
    }
    if (after > limit * before) {
        net.poor[c] = 1;
        net.good_cost[c] = before;
        net.retry_frame[c] = static_cast<std::int64_t>(frame) + spec.gap;
        net.left[c] = spec.retries;
        ++cnt.net_poor;
    }
}

/// After ChooseRoots, before the rebuild: which candidates are rebuild roots (covered, and no covered parent), and the SAH
/// sum of each root's subtree. The tree is refit to this frame already.
inline void NetBefore(NetState& net, const Shape& shape, const Tree& t, Scratch& s) {
    const std::size_t n = shape.cand.size();
    for (std::size_t c = 0; c < n; ++c) {
        const std::int32_t p = shape.parent[c];
        const bool root = s.covered[c] != 0 && (p < 0 || s.covered[static_cast<std::size_t>(p)] == 0);
        net.is_root[c] = root ? 1 : 0;
        if (root) net.before[c] = SubtreeSah(t, shape.cand[c], s);
    }
}

/// After the rebuild and the second refit: the cost after of each root, the verdict, and the clearing of a poor mark that sits
/// under a larger rebuild chosen on this frame (the ancestor's rebuild is the event).
inline void NetAfter(const NetSpec& spec, NetState& net, Counters& cnt, const Shape& shape, const Tree& t, Scratch& s,
                     std::size_t frame) {
    const std::size_t n = shape.cand.size();
    for (std::size_t c = 0; c < n; ++c) {
        if (net.is_root[c]) {
            NetJudge(spec, net, cnt, c, frame, net.before[c], SubtreeSah(t, shape.cand[c], s));
        } else if (s.covered[c] != 0) {
            net.poor[c] = 0;
        }
    }
}

// ---- the keep-better rule (idea 226; see the file header) -------------------------------------------------------------------
// Used only by an arm whose spec has the :keep suffix; GrowthUpdate and LearnedUpdate reach it through one bool test.

/// Copies the subtree under \p root aside: the node ids (breadth-first from the root, so parents come before children) and, per
/// node, the group, the triangle sum and the box. left and right are never changed by a rebuild, so they are not saved.
inline void KeepSave(const Tree& t, std::int32_t root, KeepScratch& ks) {
    ks.node[0] = root;
    std::size_t count = 1;
    for (std::size_t i = 0; i < count; ++i) {
        const auto k = static_cast<std::size_t>(ks.node[i]);
        ks.group[i] = t.group[k];
        ks.tri[i] = t.tri[k];
        std::memcpy(&ks.box[6 * i], &t.box_min[3 * k], 3 * sizeof(float));
        std::memcpy(&ks.box[6 * i + 3], &t.box_max[3 * k], 3 * sizeof(float));
        if (t.left[k] >= 0) {
            ks.node[count++] = t.left[k];
            ks.node[count++] = t.right[k];
        }
    }
    ks.count = count;
}

/// Writes the saved subtree back: the tree is then exactly what it was when KeepSave ran.
inline void KeepRestore(Tree& t, const KeepScratch& ks) {
    for (std::size_t i = 0; i < ks.count; ++i) {
        const auto k = static_cast<std::size_t>(ks.node[i]);
        t.group[k] = ks.group[i];
        t.tri[k] = ks.tri[i];
        std::memcpy(&t.box_min[3 * k], &ks.box[6 * i], 3 * sizeof(float));
        std::memcpy(&t.box_max[3 * k], &ks.box[6 * i + 3], 3 * sizeof(float));
    }
}

/// Refit of the saved subtree's own boxes (the body of RefitAll, over the subtree's nodes only, children first). Ancestors keep
/// the boxes they have: the same groups sit under them, so their union does not change.
inline void KeepRefit(Tree& t, const KeepScratch& ks, std::span<const float> gb) {
    for (std::size_t i = ks.count; i-- > 0;) {
        const auto k = static_cast<std::size_t>(ks.node[i]);
        if (t.left[k] < 0) {
            const std::size_t base = static_cast<std::size_t>(t.group[k]) * kBoxFloats;
            for (std::size_t a = 0; a < 3; ++a) {
                t.box_min[3 * k + a] = gb[base + a];
                t.box_max[3 * k + a] = gb[base + 3 + a];
            }
        } else {
            const auto l = static_cast<std::size_t>(t.left[k]);
            const auto r = static_cast<std::size_t>(t.right[k]);
            for (std::size_t a = 0; a < 3; ++a) {
                t.box_min[3 * k + a] = std::min(t.box_min[3 * l + a], t.box_min[3 * r + a]);
                t.box_max[3 * k + a] = std::max(t.box_max[3 * l + a], t.box_max[3 * r + a]);
            }
        }
    }
}

/// True when the rebuild is rejected: the new cost is above the old (plain comparison, no margin); a new cost that is not a
/// number counts as worse; an old cost that is not a number never rejects.
inline bool KeepRejects(double old_cost, double new_cost) {
    if (!std::isfinite(old_cost)) return false;
    return !std::isfinite(new_cost) || new_cost > old_cost;
}

/// Rebuilds every root of s.roots, each judged on its own (the roots are top-most, so their subtrees are disjoint). Returns the
/// nodes re-split (rejected rebuilds included: their build was paid). The boxes must be refit to this frame already. After
/// it every root's subtree has current boxes and triangle sums, accepted or restored; the caller still runs the same RefitAll
/// as the plain path (it changes nothing here, and keeps the cost the same as the other arms pay) and resets the references.
/// Phase laps: the reads, the copy aside and the copy back go to ph.keep; the build (rejected builds included) to ph.rebuild;
/// the triangle refresh and the subtree refit to ph.second_refit.
std::size_t KeepRebuild(ArmState& st, std::span<const float> gb, Work& w, Scratch& s, std::uint64_t& clock) {
    if (w.ks == nullptr) throw std::runtime_error("a :keep arm needs the keep scratch");
    Tree& t = st.tree;
    KeepScratch& ks = *w.ks;
    std::size_t built = 0;
    for (const std::int32_t root : s.roots) {
        const double old_cost = SubtreeSah(t, root, s);   // uses s.stack only (s.roots is not touched)
        KeepSave(t, root, ks);
        clock = Lap(w.profile, w.ph.keep, clock);
        const std::size_t nodes = nosp::x184::RebuildSubtree(t, gb, root, s);
        built += nodes;
        clock = Lap(w.profile, w.ph.rebuild, clock);
        nosp::x184::RefreshTriangles(t, root, s);
        KeepRefit(t, ks, gb);
        clock = Lap(w.profile, w.ph.second_refit, clock);
        const double new_cost = SubtreeSah(t, root, s);
        ++st.cnt.keep_checks;
        const bool reject = ks.swap_costs ? KeepRejects(new_cost, old_cost) : KeepRejects(old_cost, new_cost);
        if (reject) {
            KeepRestore(t, ks);
            ++st.cnt.keep_rejected;
            st.cnt.keep_rejected_nodes += nodes;
        }
        clock = Lap(w.profile, w.ph.keep, clock);
    }
    return built;
}

// ---- the updates -----------------------------------------------------------------------------------------------------------

/// The engine rule (copy of idea 184's BaselineUpdate): refit every box, rebuild the whole tree when the SAH sum has grown
/// past 1.2 times its value after the last rebuild, then refit again and record the new value.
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

Outcome AlwaysRefitUpdate(ArmState& st, std::span<const float> gb) {
    nosp::x184::RefitAll(st.tree, gb);
    return {};
}

Outcome AlwaysRebuildUpdate(ArmState& st, std::span<const float> gb, Scratch& s) {
    const std::size_t nodes = nosp::x184::RebuildSubtree(st.tree, gb, 0, s);
    nosp::x184::RefitAll(st.tree, gb);
    Outcome out;
    out.roots = nodes > 0 ? 1 : 0;
    out.nodes = nodes;
    return out;
}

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

/// The growth rule (copy of idea 184's GrowthUpdate): refit every frame; a candidate whose box area is above tau times its
/// reference area is a rebuild root (the top-most such). Only the area reference is reset: the growth rule pays for no more.
/// \p net is null for an arm without the :net suffix (idea 217's code path, unchanged); \p frame is read only by the net.
Outcome GrowthUpdate(ArmState& st, std::span<const float> gb, float tau, const Shape& shape, Work& w, Scratch& s,
                     const NetSpec* net = nullptr, std::size_t frame = 0, bool keep_better = false) {
    Tree& t = st.tree;
    std::uint64_t clock = w.profile ? NowNs() : 0;
    nosp::x184::RefitAll(t, gb);
    clock = Lap(w.profile, w.ph.refit, clock);
    const std::size_t c_count = shape.cand.size();
    for (std::size_t c = 0; c < c_count; ++c) {
        const auto k = static_cast<std::size_t>(shape.cand[c]);
        const bool grown = BoxSah(t, k) > static_cast<double>(tau) * st.ref_area[c];
        w.keep[c] = grown ? 0.0f : 1.0f;  // ChooseRoots picks the candidates with keep below 0.5
    }
    if (net != nullptr) NetForce(st.net, c_count, frame, w.keep);  // a poor root whose retry frame has come is rebuilt
    clock = Lap(w.profile, w.ph.sah_terms, clock);
    nosp::x184::ChooseRoots(shape, std::span<const float>(w.keep, c_count), 0.5f, s);
    clock = Lap(w.profile, w.ph.roots, clock);
    Outcome out;
    out.roots = s.roots.size();
    if (!s.roots.empty()) {
        if (net != nullptr) {
            NetBefore(st.net, shape, t, s);   // the cost of each root's subtree before the rebuild
            clock = Lap(w.profile, w.ph.net, clock);
        }
        if (keep_better) {
            out.nodes += KeepRebuild(st, gb, w, s, clock);   // idea 226: each root judged; laps are taken inside
        } else {
            for (const std::int32_t root : s.roots) out.nodes += nosp::x184::RebuildSubtree(t, gb, root, s);
            clock = Lap(w.profile, w.ph.rebuild, clock);
            for (const std::int32_t root : s.roots) nosp::x184::RefreshTriangles(t, root, s);
        }
        nosp::x184::RefitAll(t, gb);
        for (std::size_t c = 0; c < c_count; ++c) {
            if (s.covered[c]) st.ref_area[c] = BoxSah(t, static_cast<std::size_t>(shape.cand[c]));
        }
        clock = Lap(w.profile, w.ph.second_refit, clock);
        if (net != nullptr) {
            NetAfter(*net, st.net, st.cnt, shape, t, s, frame);   // the cost after, the verdict, the marks
            Lap(w.profile, w.ph.net, clock);
        }
    }
    return out;
}

/// The learned update (see the file header): inputs and inference are inside whatever times this call.
Outcome LearnedUpdate(ArmState& st, std::span<const float> gb, const ArmSpec& arm, std::size_t frame, const Shape& shape,
                      const Topo& tp, const Cfg& cfg, Work& w, Scratch& s) {
    if (arm.use_growth) {
        ++st.cnt.growth_frames;
        return GrowthUpdate(st, gb, cfg.growth_tau, shape, w, s, arm.net.on ? &arm.net : nullptr, frame, arm.keep);
    }
    const NetSpec* net = arm.net.on ? &arm.net : nullptr;  // idea 224: null = idea 217's code path, unchanged
    Tree& t = st.tree;
    const std::size_t n = tp.n;
    std::uint64_t clock = w.profile ? NowNs() : 0;
    nosp::x184::RefitAll(t, gb);
    Lap(w.profile, w.ph.refit, clock);
    ComputeInputs(st, tp, frame, w);
    clock = w.profile ? NowNs() : 0;
    ScoreRows(arm, tp, w.feat, w.score, w);
    Outcome out;
    const double growth_tau = static_cast<double>(cfg.growth_tau);
    float lo = 0.0f;
    float hi = 0.0f;
    bool first = true;
    std::uint32_t safety = 0;
    std::uint32_t nonfinite = 0;
    for (std::size_t c = 0; c < n; ++c) {
        const float score = w.score[c];
        const double a = w.area[c];
        const double ra = st.ref_area[c];
        bool rebuild;
        if (a > cfg.safety * ra) {            // the safety rule: rebuilt whatever the score says
            rebuild = true;
            ++safety;
        } else if (!std::isfinite(score)) {   // no usable score: the growth rule's answer for this node
            rebuild = a > growth_tau * ra;
            ++nonfinite;
        } else {
            rebuild = score > arm.tau;
            if (first || score < lo) lo = score;
            if (first || score > hi) hi = score;
            first = false;
        }
        w.keep[c] = rebuild ? 0.0f : 1.0f;
    }
    out.score_min = lo;
    out.score_max = hi;
    if (safety) {
        ++st.cnt.safety_frames;
        st.cnt.safety_nodes += safety;
    }
    if (nonfinite) {
        ++st.cnt.nonfinite_frames;
        st.cnt.nonfinite_nodes += nonfinite;
    }
    clock = Lap(w.profile, w.ph.inference, clock);
    if (net != nullptr) NetForce(st.net, n, frame, w.keep);  // a poor root whose retry frame has come is rebuilt
    nosp::x184::ChooseRoots(shape, std::span<const float>(w.keep, n), 0.5f, s);
    clock = Lap(w.profile, w.ph.roots, clock);
    out.roots = s.roots.size();
    const bool rebuilt = !s.roots.empty();
    if (rebuilt) {
        if (net != nullptr) {
            NetBefore(st.net, shape, t, s);   // the cost of each root's subtree before the rebuild
            clock = Lap(w.profile, w.ph.net, clock);
        }
        if (arm.keep) {
            out.nodes += KeepRebuild(st, gb, w, s, clock);   // idea 226: each root judged; laps are taken inside
        } else {
            for (const std::int32_t root : s.roots) out.nodes += nosp::x184::RebuildSubtree(t, gb, root, s);
            clock = Lap(w.profile, w.ph.rebuild, clock);
            for (const std::int32_t root : s.roots) nosp::x184::RefreshTriangles(t, root, s);
        }
        nosp::x184::RefitAll(t, gb);
        ResetCovered(st, tp, s.covered.data(), frame);
        clock = Lap(w.profile, w.ph.second_refit, clock);
        if (net != nullptr) {
            NetAfter(*net, st.net, st.cnt, shape, t, s, frame);   // the cost after, the verdict, the marks
            Lap(w.profile, w.ph.net, clock);
        }
    }
    clock = w.profile ? NowNs() : 0;  // the end-of-frame bookkeeping is counted as inputs
    EndFrame(st, tp, w, rebuilt);
    Lap(w.profile, w.ph.features, clock);
    return out;
}

/// The oracle's labels: per candidate the refit SAH of its subtree and the SAH of a fresh split of the same groups (a scratch
/// copy of the tree per candidate, as idea 184's oracle). The tree must be refit to this frame already.
void Truth(ArmState& st, std::span<const float> gb, const Topo& tp, Work& w, Scratch& s) {
    for (std::size_t c = 0; c < tp.n; ++c) {
        const std::int32_t k = tp.node[c];
        w.refit[c] = SubtreeSah(st.tree, k, s);
        st.fresh = st.tree;  // copy, reusing the scratch capacity
        nosp::x184::RebuildSubtree(st.fresh, gb, k, s);
        nosp::x184::RefitAll(st.fresh, gb);
        w.fresh[c] = SubtreeSah(st.fresh, k, s);
    }
}

inline float LogRatio(double refit, double fresh) {
    return static_cast<float>(std::log(std::max(refit, 1e-9)) - std::log(std::max(fresh, 1e-9)));
}

/// The oracle's choice from the labels in w (copy of the second half of idea 184's OracleUpdate, same expressions).
Outcome OracleApply(ArmState& st, std::span<const float> gb, const ArmSpec& arm, const Shape& shape, Work& w, Scratch& s) {
    Tree& t = st.tree;
    const std::size_t c_count = shape.cand.size();
    for (std::size_t c = 0; c < c_count; ++c) {
        w.keep[c] = static_cast<float>(-(std::log(std::max(w.refit[c], 1e-9)) - std::log(std::max(w.fresh[c], 1e-9))));
    }
    nosp::x184::ChooseRoots(shape, std::span<const float>(w.keep, c_count), static_cast<float>(-std::log(arm.tau)), s);
    Outcome out;
    out.roots = s.roots.size();
    if (!s.roots.empty()) {
        for (const std::int32_t root : s.roots) out.nodes += nosp::x184::RebuildSubtree(t, gb, root, s);
        for (const std::int32_t root : s.roots) nosp::x184::RefreshTriangles(t, root, s);
        nosp::x184::RefitAll(t, gb);
    }
    return out;
}

Outcome OracleUpdate(ArmState& st, std::span<const float> gb, const ArmSpec& arm, const Shape& shape, const Topo& tp, Work& w,
                     Scratch& s) {
    nosp::x184::RefitAll(st.tree, gb);
    Truth(st, gb, tp, w, s);
    return OracleApply(st, gb, arm, shape, w, s);
}

/// The recorded roots of this frame, applied with no decision: refit, re-split the recorded subtrees, refresh, refit.
Outcome ReplayUpdate(ArmState& st, std::span<const float> gb, std::size_t frame, const Topo& tp, Work& w, Scratch& s) {
    Tree& t = st.tree;
    std::uint64_t clock = w.profile ? NowNs() : 0;
    nosp::x184::RefitAll(t, gb);
    clock = Lap(w.profile, w.ph.refit, clock);
    Outcome out;
    const std::uint32_t mask = st.replay[frame];
    if (mask != 0) {
        for (std::size_t c = 0; c < tp.n; ++c) {
            if ((mask >> c) & 1u) {
                ++out.roots;
                out.nodes += nosp::x184::RebuildSubtree(t, gb, tp.node[c], s);
            }
        }
        clock = Lap(w.profile, w.ph.rebuild, clock);
        for (std::size_t c = 0; c < tp.n; ++c) {
            if ((mask >> c) & 1u) nosp::x184::RefreshTriangles(t, tp.node[c], s);
        }
        nosp::x184::RefitAll(t, gb);
        Lap(w.profile, w.ph.second_refit, clock);
    }
    return out;
}

Outcome Step(const ArmSpec& arm, ArmState& st, std::span<const float> gb, std::size_t frame, const Shape& shape, const Topo& tp,
             const Cfg& cfg, Work& w, Scratch& s) {
    switch (arm.kind) {
        case Kind::Baseline: return BaselineUpdate(st, gb, w, s);
        case Kind::AlwaysRefit: return AlwaysRefitUpdate(st, gb);
        case Kind::AlwaysRebuild: return AlwaysRebuildUpdate(st, gb, s);
        case Kind::Interval: return IntervalUpdate(st, gb, frame, arm.interval, s);
        case Kind::Growth: return GrowthUpdate(st, gb, arm.tau, shape, w, s, arm.net.on ? &arm.net : nullptr, frame, arm.keep);
        case Kind::Oracle: return OracleUpdate(st, gb, arm, shape, tp, w, s);
        case Kind::Learned: return LearnedUpdate(st, gb, arm, frame, shape, tp, cfg, w, s);
        case Kind::Replay: return ReplayUpdate(st, gb, frame, tp, w, s);
    }
    return {};
}

/// The rebuild roots of the frame just stepped, as a bit per candidate (untimed callers only).
std::uint32_t MaskOf(const ArmSpec& arm, const Outcome& out, const ArmState& st, std::size_t frame, const Topo& tp,
                     const Scratch& s) {
    if (out.roots == 0) return 0;
    switch (arm.kind) {
        case Kind::Baseline:
        case Kind::AlwaysRebuild:
        case Kind::Interval:
            return 1u;  // the whole tree: candidate 0 is the root
        case Kind::Replay:
            return st.replay[frame];
        case Kind::AlwaysRefit:
            return 0;
        case Kind::Growth:
        case Kind::Oracle:
        case Kind::Learned: {
            std::uint32_t mask = 0;
            for (const std::int32_t root : s.roots) {
                const std::int32_t c = tp.cand_of_node[static_cast<std::size_t>(root)];
                if (c >= 0) mask |= 1u << static_cast<unsigned>(c);
            }
            return mask;
        }
    }
    return 0;
}

/// Runs every frame of one path for one arm. With a record the outcome of each frame is kept (the replay, untimed).
void RunBlock(const ArmSpec& arm, ArmState& st, const float* base, std::size_t frames, std::size_t groups, const Shape& shape,
              const Topo& tp, const Cfg& cfg, Work& w, Scratch& s, Outcome* record, std::size_t stride) {
    for (std::size_t f = 0; f < frames; ++f) {
        const std::span<const float> gb(base + f * groups * kBoxFloats, groups * kBoxFloats);
        Outcome out = Step(arm, st, gb, f, shape, tp, cfg, w, s);
        if (record != nullptr) {
            out.sah_sum = nosp::x184::SahSum(st.tree);
            out.mask = MaskOf(arm, out, st, f, tp, s);
            record[f * stride] = out;
        }
    }
}

/// Untimed: binds a replay arm to the recorded masks of one path of the motion file.
void BindPath(const ArmSpec& arm, ArmState& st, std::size_t path_id) {
    st.replay = nullptr;
    if (arm.kind != Kind::Replay) return;
    for (std::size_t i = 0; i < arm.replay_paths.size(); ++i) {
        if (arm.replay_paths[i] == path_id) {
            st.replay = arm.masks.data() + i * arm.replay_frames;
            return;
        }
    }
    throw std::runtime_error("the roots file of arm " + arm.name + " has no path " + std::to_string(path_id));
}

// ---- self-check --------------------------------------------------------------------------------------------------------

/// Idea 184's hand case: four groups under a root with two inner nodes (1 and 2) and four leaves (3 to 6).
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

/// The hand case's frame f: group 0 stretches in x, group 2's min x falls (idea 184's motion of its check 2).
std::vector<float> HandFrame(const std::vector<float>& gb0, std::size_t f) {
    std::vector<float> g = gb0;
    g[3] = 1.0f + 0.6f * static_cast<float>(f);
    g[12] = -0.4f * static_cast<float>(f);
    return g;
}

/// A per-node network (zero rounds) whose score is input `index` (through hidden unit 0), plus `bias` on the output.
px::Gnn HandNet(std::size_t index, float out_weight, float bias) {
    px::Gnn g;
    g.hidden = 8;
    g.rounds = 0;
    g.body.assign(8 * kF + 8 + 8 + 1, 0.0f);
    g.body[index] = 1.0f;            // w_in row 0, column index
    g.body[8 * kF + 8] = out_weight; // w_out[0]
    g.body[8 * kF + 8 + 8] = bias;   // b_out
    px::FinishGnn(g);
    return g;
}

/// True when the two arms hold the same tree and the same area references.
bool SameState(const ArmState& a, const ArmState& b, std::size_t n) {
    return a.tree.box_min == b.tree.box_min && a.tree.box_max == b.tree.box_max && a.tree.group == b.tree.group &&
           std::memcmp(a.ref_area, b.ref_area, n * sizeof(double)) == 0;
}

int SelfCheck() {
    const auto fail = [](const char* what) {
        std::fprintf(stderr, "%s self-check failed: %s\n", kTag, what);
        return 1;
    };
    // (1) Idea 184's tree checks, on its hand case.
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
    if (nosp::x184::RebuildSubtree(t, gb, 0, s) != 7) return fail("the root rebuild did not re-split 7 nodes");

    std::vector<float> gb0;
    const Tree initial = HandTree(gb0);
    const Shape shape = nosp::x184::MakeShape(initial, 2);
    const Topo tp = MakeTopo(initial, shape);
    if (tp.n != 3 || tp.node[0] != 0 || tp.node[1] != 1 || tp.node[2] != 2 || tp.parent[1] != 0 || tp.lcand[0] != 1 ||
        tp.rcand[0] != 2 || tp.lcand[1] != -1 || tp.heap_full) {
        return fail("the candidate layout of the hand case is wrong");
    }

    // (2) The inputs of the hand case at frame 0 and after one stretched frame.
    {
        ArmState st;
        ResetArm(st, initial, gb0, tp);
        Work w;
        ComputeInputs(st, tp, 0, w);
        // root: 4 triangles over a mean of 1; depth 0; no growth; no move; children 26 + 26 over 96; no overlap.
        if (std::abs(w.feat[0] - 4.0f) > 1e-5f || w.feat[1] != 0.0f || std::abs(w.feat[2] - 1.0f) > 1e-6f ||
            w.feat[3] != 0.0f || w.feat[4] != 0.0f || std::abs(w.feat[5] - 1.0f) > 1e-6f || w.feat[6] != 1.0f ||
            w.feat[7] != 0.0f || std::abs(w.feat[8] - 52.0f / 96.0f) > 1e-5f || std::abs(w.feat[9] - w.feat[8]) > 1e-6f ||
            std::abs(w.feat[10] - 1.0f) > 1e-6f || w.feat[11] != 0.0f) {
            return fail("the inputs of the root at frame 0 are wrong");
        }
        const std::vector<float> g1 = HandFrame(gb0, 4);  // group 2 reaches x = -1.6: node 2 and the root grow
        nosp::x184::RefitAll(st.tree, g1);
        ComputeInputs(st, tp, 4, w);
        const float root_growth = w.feat[2];
        if (!(root_growth > 1.2f) || !(w.feat[2 * kF + 2] > 1.2f) || std::abs(w.feat[1 * kF + 6] - root_growth) > 1e-6f ||
            w.feat[4] != 4.0f || !(w.feat[11] > 0.0f) || !(w.feat[10] >= w.feat[2 * kF + 2] - 1e-6f)) {
            return fail("the inputs after a stretched frame are wrong (growth, parent growth, frames, travel, child growth)");
        }
        // A reference reset on a rebuild frame: growth back to 1, frames back to 0, travel back to 0.
        std::uint8_t covered[kC] = { 1, 1, 1 };
        ResetCovered(st, tp, covered, 4);
        ComputeInputs(st, tp, 4, w);
        if (std::abs(w.feat[2] - 1.0f) > 1e-6f || w.feat[4] != 0.0f || w.feat[11] != 0.0f) {
            return fail("the inputs of a rebuilt candidate did not reset");
        }
    }

    // (3) Hand models that must choose the growth rule's roots over 10 frames: a forest with one split on input 2, a per-node
    // network that copies input 2, a model that never rebuilds under a safety ratio of 1.2, a network whose scores are not
    // finite (fallback), and a network with rounds on this short top (the whole arm falls back).
    Cfg cfg;
    cfg.safety = 1e30;
    cfg.growth_tau = 1.2f;
    ArmSpec growth;
    growth.kind = Kind::Growth;
    growth.tau = 1.2f;
    std::vector<ArmSpec> hand(5);
    for (ArmSpec& a : hand) a.kind = Kind::Learned;
    hand[0].model = Model::Forest;  // score 1 when input 2 is above 1.2, else 0; rebuilt when above 0.5
    hand[0].forest.mode = px::kModeMean;
    hand[0].forest.roots = { 0 };
    hand[0].forest.feature = { 2, -1, -1 };
    hand[0].forest.threshold = { 1.2f, 0.0f, 0.0f };
    hand[0].forest.left = { 1, -1, -1 };
    hand[0].forest.right = { 2, -1, -1 };
    hand[0].forest.value = { 0.0f, 0.0f, 1.0f };
    hand[0].tau = 0.5f;
    px::CheckForest(hand[0].forest);
    hand[1].model = Model::Gnn;     // score = input 2; rebuilt when above 1.2
    hand[1].gnn = HandNet(2, 1.0f, 0.0f);
    hand[1].tau = 1.2f;
    hand[2].model = Model::Gnn;     // score = -1 always: never rebuilds by itself (checked with the safety ratio 1.2)
    hand[2].gnn = HandNet(2, 0.0f, -1.0f);
    hand[2].tau = 0.0f;
    hand[3].model = Model::Gnn;     // scores are not finite: the growth rule's answer per node
    hand[3].gnn = HandNet(2, 1.0f, std::numeric_limits<float>::quiet_NaN());
    hand[3].tau = 0.0f;
    hand[4].model = Model::Gnn;     // a network with one round on a top that is not full: the growth rule for the arm
    hand[4].gnn.hidden = 8;
    hand[4].gnn.rounds = 1;
    hand[4].gnn.body.assign(8 * kF + 8 + (3 * 64 + 8) + 8 + 1, 0.0f);
    px::FinishGnn(hand[4].gnn);
    hand[4].use_growth = !tp.heap_full;
    hand[4].tau = 0.0f;
    const char* names[5] = { "the hand forest", "the hand network", "the safety rule", "the non-finite fallback",
                             "the fallback of a network on a short top" };
    std::vector<std::uint32_t> recorded;  // the growth arm's roots, for the replay check
    for (std::size_t m = 0; m < hand.size(); ++m) {
        Cfg c = cfg;
        if (m == 2) c.safety = static_cast<double>(1.2f);
        ArmState a;
        ArmState b;
        ResetArm(a, initial, gb0, tp);
        ResetArm(b, initial, gb0, tp);
        Work wa;
        Work wb;
        std::size_t total_roots = 0;
        for (std::size_t f = 1; f <= 10; ++f) {
            const std::vector<float> gbf = HandFrame(gb0, f);
            const Outcome oa = Step(growth, a, gbf, f, shape, tp, cfg, wa, s);
            if (m == 0) recorded.push_back(MaskOf(growth, oa, a, f, tp, s));
            const Outcome ob = Step(hand[m], b, gbf, f, shape, tp, c, wb, s);
            total_roots += oa.roots;
            if (oa.roots != ob.roots || oa.nodes != ob.nodes || !SameState(a, b, tp.n)) {
                std::fprintf(stderr, "%s self-check: %s differs from the growth rule at frame %zu\n", kTag, names[m], f);
                return 1;
            }
        }
        if (total_roots < 2) return fail("the hand case rebuilt fewer than 2 times in 10 frames");
        if (m == 2 && b.cnt.safety_frames == 0) return fail("the safety rule fired on no frame");
        if (m == 3 && b.cnt.nonfinite_frames != 10) return fail("the non-finite fallback did not fire on every frame");
        if (m == 4 && b.cnt.growth_frames != 10) return fail("the arm-wide fallback did not run on every frame");
    }

    // (4) The replay of the growth arm's recorded roots gives the growth arm's tree on every frame.
    {
        ArmSpec replay;
        replay.kind = Kind::Replay;
        ArmState a;
        ArmState b;
        ResetArm(a, initial, gb0, tp);
        ResetArm(b, initial, gb0, tp);
        std::vector<std::uint32_t> masks(11, 0);
        for (std::size_t f = 1; f <= 10; ++f) masks[f] = recorded[f - 1];
        b.replay = masks.data();
        Work wa;
        Work wb;
        for (std::size_t f = 1; f <= 10; ++f) {
            const std::vector<float> gbf = HandFrame(gb0, f);
            const Outcome oa = Step(growth, a, gbf, f, shape, tp, cfg, wa, s);
            const Outcome ob = Step(replay, b, gbf, f, shape, tp, cfg, wb, s);
            if (oa.roots != ob.roots || oa.nodes != ob.nodes || a.tree.box_min != b.tree.box_min ||
                a.tree.box_max != b.tree.box_max || a.tree.group != b.tree.group || a.tree.tri != b.tree.tri) {
                return fail("the replay of recorded roots does not give the recorded arm's tree");
            }
        }
    }

    // (5) The network's two paths agree, and a zero network returns its output bias (the Python test's case).
    for (const std::size_t hidden : { std::size_t{8}, std::size_t{16} }) {
        for (const std::size_t rounds : { std::size_t{0}, std::size_t{1}, std::size_t{2} }) {
            px::Gnn g;
            g.hidden = hidden;
            g.rounds = rounds;
            g.body.resize(hidden * kF + hidden + rounds * (3 * hidden * hidden + hidden) + hidden + 1);
            std::uint32_t state = 12345u + static_cast<std::uint32_t>(hidden * 10 + rounds);
            auto draw = [&state]() {
                state = state * 1664525u + 1013904223u;
                return (static_cast<float>(state >> 8) / 16777216.0f - 0.5f) * 0.6f;
            };
            for (float& v : g.body) v = draw();
            px::FinishGnn(g);
            float x[kC * kF];
            for (float& v : x) v = draw() * 3.0f;
            float ref[kC];
            float fast[kC];
            px::GnnScore(g, x, ref);
            px::GnnScoreAvx2(g, x, fast);
            for (std::size_t i = 0; i < kC; ++i) {
                if (!(std::abs(ref[i] - fast[i]) <= 1e-4f * (1.0f + std::abs(ref[i])))) {
                    return fail("the AVX2 network path differs from the scalar path");
                }
            }
            std::fill(g.body.begin(), g.body.end(), 0.0f);
            g.body.back() = 0.25f;
            px::FinishGnn(g);
            px::GnnScoreAvx2(g, x, fast);
            for (std::size_t i = 0; i < kC; ++i) {
                if (fast[i] != 0.25f) return fail("a zero network does not return its output bias");
            }
        }
    }

    // (6) The rule for one node (the Python mirror's cases).
    const char* why = nullptr;
    if (!px::NodeDecision(6.5f, -100.0f, 0.0f, 6.0f, 2.5f, &why) || std::strcmp(why, "safety") != 0 ||
        !px::NodeDecision(3.0f, std::numeric_limits<float>::quiet_NaN(), 0.0f, 6.0f, 2.5f, &why) ||
        std::strcmp(why, "fallback_growth") != 0 ||
        px::NodeDecision(2.0f, std::numeric_limits<float>::quiet_NaN(), 0.0f, 6.0f, 2.5f, &why) ||
        !px::NodeDecision(1.5f, 0.3f, 0.2f, 6.0f, 2.5f, &why) || px::NodeDecision(1.5f, 0.1f, 0.2f, 6.0f, 2.5f, &why)) {
        return fail("the rule for one node does not match the Python mirror");
    }
    // (7) A forest file with a child id out of order is refused.
    {
        px::Forest bad = hand[0].forest;
        bad.left[0] = 0;
        bool refused = false;
        try {
            px::CheckForest(bad);
        } catch (const std::runtime_error&) {
            refused = true;
        }
        if (!refused) return fail("a forest whose child id is not a later node was accepted");
    }
    // (8) The safety net (idea 224).
    // 8a: an arm with a net of a huge margin checks every rebuild, marks none, and holds the tree of the same arm without a net.
    {
        ArmSpec plain;
        plain.kind = Kind::Growth;
        plain.tau = 1.2f;
        ArmSpec guarded = plain;
        guarded.net = NetSpec{ true, 1e30, 4, 3 };
        ArmState a;
        ArmState b;
        ResetArm(a, initial, gb0, tp);
        ResetArm(b, initial, gb0, tp);
        Work wa;
        Work wb;
        for (std::size_t f = 1; f <= 10; ++f) {
            const std::vector<float> gbf = HandFrame(gb0, f);
            const Outcome oa = Step(plain, a, gbf, f, shape, tp, cfg, wa, s);
            const Outcome ob = Step(guarded, b, gbf, f, shape, tp, cfg, wb, s);
            if (oa.roots != ob.roots || oa.nodes != ob.nodes || !SameState(a, b, tp.n)) {
                return fail("an arm with an idle net differs from the same arm without a net");
            }
        }
        if (a.cnt.net_checks != 0 || b.cnt.net_checks == 0 || b.cnt.net_poor != 0) {
            return fail("the net counters are wrong: none without a net, checks and no poor mark with an idle net");
        }
    }
    // 8b: the retry rule alone, on made-up costs: M 0.25, K 4, R 3.
    {
        const NetSpec spec{ true, 0.25, 4, 3 };
        NetState ns;
        Counters cn;
        NetJudge(spec, ns, cn, 2, 10, 100.0, 124.0);  // within 1.25 times: not poor
        if (ns.poor[2] || cn.net_poor != 0 || cn.net_checks != 1) return fail("a rebuild within the margin was marked poor");
        NetJudge(spec, ns, cn, 1, 10, 100.0, 200.0);  // above 125: poor, retry at frame 14
        if (!ns.poor[1] || ns.retry_frame[1] != 14 || ns.left[1] != 3 || cn.net_poor != 1) return fail("a poor rebuild was not marked");
        float keep[kC];
        std::fill(keep, keep + kC, 1.0f);
        for (std::size_t f = 11; f <= 13; ++f) {
            NetForce(ns, kC, f, keep);
            if (keep[1] != 1.0f) return fail("a poor root was forced before its retry frame");
        }
        NetForce(ns, kC, 14, keep);
        if (keep[1] != 0.0f || keep[0] != 1.0f || keep[2] != 1.0f) return fail("a poor root was not forced exactly K frames later");
        NetJudge(spec, ns, cn, 1, 14, 150.0, 190.0);  // retry 1, still above 1.25 times the good cost (100): next at 18
        if (!ns.poor[1] || ns.retry_frame[1] != 18 || ns.left[1] != 2 || ns.good_cost[1] != 100.0) return fail("retry 1 was not scheduled");
        NetJudge(spec, ns, cn, 1, 18, 150.0, 190.0);  // retry 2: next at 22
        if (!ns.poor[1] || ns.retry_frame[1] != 22 || ns.left[1] != 1) return fail("retry 2 was not scheduled");
        NetJudge(spec, ns, cn, 1, 22, 150.0, 190.0);  // retry 3: the last one; the mark is given up
        if (ns.poor[1] || cn.net_retries != 3 || cn.net_gave_up != 1 || cn.net_repaired != 0) return fail("the retries did not stop at R");
        std::fill(keep, keep + kC, 1.0f);
        for (std::size_t f = 23; f <= 60; ++f) NetForce(ns, kC, f, keep);
        if (keep[1] != 1.0f) return fail("a root was forced after the net gave up");
        NetJudge(spec, ns, cn, 3, 30, 100.0, 300.0);  // a new poor mark at 30, repaired by its first retry at 34
        NetJudge(spec, ns, cn, 3, 34, 300.0, 125.0);  // 125 is within 1.25 times the good cost 100
        if (ns.poor[3] || cn.net_repaired != 1 || cn.net_retries != 4 || cn.net_poor != 2) return fail("a repaired root was not cleared");
    }
    // 8c: on the hand tree, a poor mark at candidate 1 with its retry at frame 3 and K = 2: the growth threshold is so high that
    // the arm never rebuilds by itself, so the only rebuilds are the retries, at frames 3, 5 and 7 (R = 3), then it gives up.
    {
        ArmSpec idle;
        idle.kind = Kind::Growth;
        idle.tau = 1.0e9f;
        idle.net = NetSpec{ true, 0.25, 2, 3 };
        ArmState a;
        ResetArm(a, initial, gb0, tp);
        a.net.poor[1] = 1;
        a.net.retry_frame[1] = 3;
        a.net.left[1] = 3;
        a.net.good_cost[1] = 0.0;  // no rebuilt cost is within the margin of zero: every retry fails
        Work wa;
        std::size_t seen = 0;
        for (std::size_t f = 1; f <= 12; ++f) {
            const Outcome o = Step(idle, a, HandFrame(gb0, f), f, shape, tp, cfg, wa, s);
            const bool want = f == 3 || f == 5 || f == 7;
            if ((o.roots > 0) != want) return fail("the forced retries did not land on frames 3, 5 and 7");
            seen += o.roots;
        }
        if (seen != 3 || a.cnt.net_retries != 3 || a.cnt.net_gave_up != 1 || a.cnt.net_checks != 3 || a.net.poor[1]) {
            return fail("the forced retries were not counted (3 retries, 1 give-up)");
        }
        // A poor mark under a larger rebuild chosen on the same frame is cleared (the ancestor's rebuild is the event).
        ArmSpec all;
        all.kind = Kind::Growth;
        all.tau = 1.0e-9f;
        all.net = NetSpec{ true, 0.25, 2, 3 };
        ArmState b;
        ResetArm(b, initial, gb0, tp);
        b.net.poor[1] = 1;
        b.net.retry_frame[1] = 1000;
        b.net.left[1] = 3;
        const Outcome o = Step(all, b, HandFrame(gb0, 1), 1, shape, tp, cfg, wa, s);
        if (o.roots != 1 || b.net.poor[1] || b.cnt.net_checks != 1) return fail("a poor mark under a larger rebuild was not cleared");
    }
    // (9) The keep-better rule (idea 226). The hand frame "bad" puts the groups so that the tree is poor and a rebuild is better:
    // g0 at (0,0), g1 at (5,5), g2 at (5,0), g3 at (0,5). Old tree: nodes 1 and 2 are both 96, the root 96: subtree cost 288.
    // The builder splits on x: {g0, g3} and {g1, g2}: 26 + 26 + 96 = 148, so the rebuild is better (accepted).
    {
        const std::vector<float> bad = { 0.0f, 0.0f, 0.0f, 1.0f, 1.0f, 1.0f,  5.0f, 5.0f, 0.0f, 6.0f, 6.0f, 1.0f,
                                         5.0f, 0.0f, 0.0f, 6.0f, 1.0f, 1.0f,  0.0f, 5.0f, 0.0f, 1.0f, 6.0f, 1.0f };
        KeepScratch ks;
        ks.Reserve(initial.left.size());
        Work wk;
        wk.ks = &ks;
        ArmSpec plain;
        plain.kind = Kind::Growth;
        plain.tau = 1.0e-9f;   // every candidate is "grown": the root candidate is the rebuild root on frame 1
        ArmSpec kept = plain;
        kept.keep = true;
        ArmState before;       // the tree before the rebuild, with this frame's boxes
        ResetArm(before, initial, gb0, tp);
        nosp::x184::RefitAll(before.tree, bad);
        const double cost_before = SubtreeSah(before.tree, 0, s);
        if (std::abs(cost_before - 288.0) > 1e-6) return fail("keep: the hand frame's old subtree cost is not 288");

        // 9a: a better rebuild is accepted: the keep arm holds the tree of the same arm without :keep, the tree changed, nothing is
        // rejected, and the arm without :keep counts nothing (the path of idea 224).
        {
            ArmState a;
            ArmState b;
            ResetArm(a, initial, gb0, tp);
            ResetArm(b, initial, gb0, tp);
            Work wa;
            const Outcome oa = Step(plain, a, bad, 1, shape, tp, cfg, wa, s);
            const Outcome ob = Step(kept, b, bad, 1, shape, tp, cfg, wk, s);
            if (oa.roots != 1 || ob.roots != 1 || oa.nodes != ob.nodes || !SameState(a, b, tp.n) || a.tree.tri != b.tree.tri) {
                return fail("keep: an accepted rebuild differs from the same arm without :keep");
            }
            if (a.cnt.keep_checks != 0 || a.cnt.keep_rejected != 0 || a.cnt.keep_rejected_nodes != 0) {
                return fail("keep: an arm without :keep counted keep events");
            }
            if (b.cnt.keep_checks != 1 || b.cnt.keep_rejected != 0 || b.cnt.keep_rejected_nodes != 0) {
                return fail("keep: a better rebuild was not counted as one check and no rejection");
            }
            if (b.tree.group == before.tree.group) return fail("keep: the accepted rebuild did not change the tree");
            if (!(SubtreeSah(b.tree, 0, s) < cost_before) || std::abs(SubtreeSah(b.tree, 0, s) - 148.0) > 1e-6) {
                return fail("keep: the accepted rebuild's cost is not the better 148");
            }
        }
        // 9b: the comparison swapped by the self-check hook makes the same rebuild "worse": the tree after the frame is bit for
        // bit the tree before the rebuild, and the counters say one rejection of 7 nodes.
        {
            ArmState c;
            ResetArm(c, initial, gb0, tp);
            ks.swap_costs = true;
            const Outcome oc = Step(kept, c, bad, 1, shape, tp, cfg, wk, s);
            ks.swap_costs = false;
            if (oc.roots != 1 || oc.nodes != 7) return fail("keep: the forced case did not rebuild the whole hand tree");
            if (c.tree.group != before.tree.group || c.tree.tri != before.tree.tri || c.tree.left != before.tree.left ||
                c.tree.right != before.tree.right ||
                std::memcmp(c.tree.box_min.data(), before.tree.box_min.data(), before.tree.box_min.size() * sizeof(float)) != 0 ||
                std::memcmp(c.tree.box_max.data(), before.tree.box_max.data(), before.tree.box_max.size() * sizeof(float)) != 0) {
                return fail("keep: a rejected rebuild did not leave the tree exactly as it was before the rebuild");
            }
            if (c.cnt.keep_checks != 1 || c.cnt.keep_rejected != 1 || c.cnt.keep_rejected_nodes != 7) {
                return fail("keep: a rejection was not counted (1 check, 1 rejection, 7 nodes)");
            }
            // 9c: after the rejection the references of every covered candidate are reset to the present boxes (growth arm: the
            // area reference), so the same rebuild is not asked for on the next frame.
            for (std::size_t i = 0; i < tp.n; ++i) {
                const double area = BoxSah(c.tree, static_cast<std::size_t>(tp.node[i]));
                if (std::abs(c.ref_area[i] - area) > 1e-9) return fail("keep: the area references were not reset after a rejection");
            }
            if (std::abs(c.ref_area[1] - 96.0) > 1e-9) return fail("keep: the reference of candidate 1 is not the new area 96");
        }
        // 9d: the same for a learned arm (hand network: score = input 2, rebuilt above 0.5): the swap forces a rejection, the full
        // reference set (area, frame, centre) is reset by ResetCovered, and the arm without :keep rebuilds, with no keep counts.
        {
            ArmSpec lp;
            lp.kind = Kind::Learned;
            lp.model = Model::Gnn;
            lp.gnn = HandNet(2, 1.0f, 0.0f);
            lp.tau = 0.5f;
            ArmSpec lk = lp;
            lk.keep = true;
            ArmState d;
            ResetArm(d, initial, gb0, tp);
            ks.swap_costs = true;
            const Outcome od = Step(lk, d, bad, 1, shape, tp, cfg, wk, s);
            ks.swap_costs = false;
            if (od.roots != 1 || d.cnt.keep_checks != 1 || d.cnt.keep_rejected != 1 || d.cnt.keep_rejected_nodes != 7) {
                return fail("keep: the learned arm's forced rejection was not counted");
            }
            if (d.tree.group != before.tree.group || d.tree.tri != before.tree.tri) {
                return fail("keep: the learned arm's rejected rebuild changed the tree");
            }
            for (std::size_t i = 0; i < tp.n; ++i) {
                const double area = BoxSah(d.tree, static_cast<std::size_t>(tp.node[i]));
                if (std::abs(d.ref_area[i] - area) > 1e-9 || d.ref_frame[i] != 1.0) {
                    return fail("keep: the learned arm's references were not reset after a rejection");
                }
            }
            ArmState e;
            ResetArm(e, initial, gb0, tp);
            Work we;
            const Outcome oe = Step(lp, e, bad, 1, shape, tp, cfg, we, s);
            if (oe.roots != 1 || e.tree.group == before.tree.group || e.cnt.keep_checks != 0) {
                return fail("keep: the learned arm without :keep did not rebuild with no keep counts");
            }
        }
        // 9e: the judgement alone: a worse or non-finite new cost rejects; equal does not; a non-finite old cost never rejects.
        const double inf = std::numeric_limits<double>::infinity();
        const double nan = std::numeric_limits<double>::quiet_NaN();
        if (!KeepRejects(100.0, 100.0001) || KeepRejects(100.0, 100.0) || KeepRejects(100.0, 99.0) || !KeepRejects(100.0, nan) ||
            !KeepRejects(100.0, inf) || KeepRejects(nan, 5.0) || KeepRejects(inf, 5.0)) {
            return fail("keep: the rejection rule is wrong");
        }
    }
    std::printf("%s self-check OK (tree checks of idea 184, candidate layout, the 12 inputs and their reset, hand forest and "
                "hand network equal to the growth rule, safety rule, non-finite fallback, arm-wide fallback, replay of recorded "
                "roots, AVX2 against scalar network, node rule, forest check, safety net, keep-better rule)\n", kTag);
    return 0;
}

// ---- output helpers ------------------------------------------------------------------------------------------------------

std::string HeaderCommon(const Args& args, std::int32_t interval, std::size_t frames, std::size_t groups, std::size_t nodes,
                         std::size_t arm_count, std::size_t rounds, int ac, const Topo& tp, const char* mode) {
    std::string h = "# tool=nosp_x226_drift_picker\n";
    char buf[400];
    std::snprintf(buf, sizeof buf, "# order_seed=%u\n# warmup=%zu\n# repeats=%zu\n# max_root_depth=%d\n# interval=%d\n",
                  args.order_seed, args.warmup, args.repeats, static_cast<int>(args.max_root_depth), static_cast<int>(interval));
    h += buf;
    std::snprintf(buf, sizeof buf, "# frames=%zu\n# groups=%zu\n# nodes=%zu\n# arms=%zu\n# rounds=%zu\n# block_min_ns=%.0f\n"
                  "# mode=%s\n# ac_power=%d\n# allow_battery=%d\n# timer=steady_clock_single_thread\n",
                  frames, groups, nodes, arm_count, rounds, kBlockNs, mode, ac, args.allow_battery ? 1 : 0);
    h += buf;
    std::snprintf(buf, sizeof buf, "# safety_ratio=%.9g\n# growth_tau=%.9g\n# candidates=%zu\n# top_full=%d\n",
                  args.safety_ratio, static_cast<double>(args.growth_tau), tp.n, tp.heap_full ? 1 : 0);
    h += buf;
    return h;
}

std::FILE* OpenOut(const std::string& path, const char* mode) {
    std::FILE* f = std::fopen(path.c_str(), mode);
    if (f == nullptr) throw std::runtime_error("cannot write " + path);
    return f;
}

std::vector<ArmSpec> BuildArms(const Args& args, const Topo& tp, std::int32_t& interval) {
    std::vector<std::string> texts = args.arms;
    if (!args.arms_file.empty()) ReadArmsFile(args.arms_file, texts);
    if (texts.empty()) Usage("at least one --arm (or an --arms-file with one arm) is required");
    std::vector<ArmSpec> arms;
    arms.reserve(texts.size());
    interval = 0;
    for (const std::string& text : texts) {
        ArmSpec a = ParseArm(text, arms);
        for (const ArmSpec& e : arms) {
            if (e.name == a.name) Usage("two arms are named " + a.name);
        }
        if (a.family < 0) a.family = static_cast<int>(arms.size());
        if (a.kind == Kind::Interval && interval == 0) interval = a.interval;
        if (a.kind == Kind::Learned) {
            a.use_growth = !a.model_ok || (a.model == Model::Gnn && a.gnn.rounds > 0 && !tp.heap_full);
            if (!a.model_ok) {
                std::fprintf(stderr, "%s arm %s: model not usable (%s); the arm runs the growth rule at %g\n", kTag,
                             a.name.c_str(), a.model_error.c_str(), static_cast<double>(args.growth_tau));
            } else if (a.use_growth) {
                std::fprintf(stderr, "%s arm %s: the top five levels are not full; the arm runs the growth rule at %g\n", kTag,
                             a.name.c_str(), static_cast<double>(args.growth_tau));
            }
        }
        arms.push_back(std::move(a));
    }
    return arms;
}

// ---- the dump (inputs and labels from live trees) ----------------------------------------------------------------------

int RunDump(const Args& args, const Tree& initial, const Motion& motion, const Shape& shape, const Topo& tp, std::size_t groups,
            const Cfg& cfg) {
    std::int32_t interval = 0;
    const std::vector<ArmSpec> arms = BuildArms(args, tp, interval);
    for (const ArmSpec& a : arms) {
        if (a.kind == Kind::Replay || a.kind == Kind::AlwaysRebuild || a.kind == Kind::Interval) {
            Usage("--dump takes baseline, always_refit, growth, oracle and model arms as trajectories, not " + a.name);
        }
    }
    const bool truth = !args.no_truth;
    const std::size_t frames = motion.frames;
    const std::size_t n = tp.n;
    const std::string rows_path = args.out + "_rows.bin";
    std::FILE* fo = OpenOut(rows_path, "wb");
    const std::int32_t head[4] = { kRowsMagic, static_cast<std::int32_t>(kRowCols), static_cast<std::int32_t>(n),
                                   static_cast<std::int32_t>(arms.size()) };
    std::fwrite(head, sizeof(std::int32_t), 4, fo);
    auto st = std::make_unique<ArmState>();
    auto w = std::make_unique<Work>();
    Scratch s;
    nosp::x184::ReserveScratch(s, initial.left.size(), groups);
    KeepScratch keep_scratch;      // idea 226
    keep_scratch.Reserve(initial.left.size());
    w->ks = &keep_scratch;
    std::vector<float> rows(n * kRowCols);
    const float nan = std::numeric_limits<float>::quiet_NaN();
    std::size_t written = 0;
    for (std::size_t ai = 0; ai < arms.size(); ++ai) {
        const ArmSpec& arm = arms[ai];
        const bool own_books = arm.kind == Kind::Learned && !arm.use_growth;  // the learned update keeps its own references
        for (const std::size_t p : args.path_ids) {
            const float* base = motion.boxes.data() + p * frames * groups * kBoxFloats;
            ResetArm(*st, initial, std::span<const float>(base, groups * kBoxFloats), tp);
            st->cnt = Counters{};
            for (std::size_t fr = 0; fr < frames; ++fr) {
                const std::span<const float> gb(base + fr * groups * kBoxFloats, groups * kBoxFloats);
                nosp::x184::RefitAll(st->tree, gb);
                ComputeInputs(*st, tp, fr, *w);
                if (truth) Truth(*st, gb, tp, *w, s);
                for (std::size_t c = 0; c < n; ++c) {
                    float* r = rows.data() + c * kRowCols;
                    r[0] = static_cast<float>(ai);
                    r[1] = static_cast<float>(p);
                    r[2] = static_cast<float>(fr);
                    r[3] = static_cast<float>(c);
                    std::memcpy(r + 4, w->feat + c * kF, kF * sizeof(float));
                    r[4 + kF] = truth ? static_cast<float>(w->refit[c]) : nan;
                    r[5 + kF] = truth ? static_cast<float>(w->fresh[c]) : nan;
                    r[6 + kF] = truth ? LogRatio(w->refit[c], w->fresh[c]) : nan;
                }
                Outcome out;
                if (arm.kind == Kind::Oracle && truth) {
                    out = OracleApply(*st, gb, arm, shape, *w, s);  // the labels of this frame are in w already
                } else {
                    out = Step(arm, *st, gb, fr, shape, tp, cfg, *w, s);
                }
                std::uint8_t covered[kC] = {};
                if (arm.kind == Kind::Baseline) {
                    if (out.roots > 0) std::fill(covered, covered + n, std::uint8_t{1});
                } else if (arm.kind != Kind::AlwaysRefit) {
                    for (std::size_t c = 0; c < n; ++c) covered[c] = s.covered[c];  // set by ChooseRoots in this frame
                }
                const std::uint32_t mask = MaskOf(arm, out, *st, fr, tp, s);
                for (std::size_t c = 0; c < n; ++c) {
                    float* r = rows.data() + c * kRowCols;
                    r[7 + kF] = ((mask >> c) & 1u) ? 1.0f : 0.0f;
                    r[8 + kF] = covered[c] ? 1.0f : 0.0f;
                    r[9 + kF] = own_books ? w->score[c] : nan;
                }
                if (std::fwrite(rows.data(), sizeof(float), rows.size(), fo) != rows.size()) {
                    std::fclose(fo);
                    throw std::runtime_error("cannot write " + rows_path);
                }
                written += n;
                if (!own_books) {  // the references every input needs (the plain rules keep only the area)
                    if (out.roots > 0) ResetCovered(*st, tp, covered, fr);
                    EndFrame(*st, tp, *w, out.roots > 0);
                }
            }
        }
    }
    std::fclose(fo);
    const std::string meta_path = args.out + "_rows.txt";
    std::FILE* fm = OpenOut(meta_path, "w");
    std::fprintf(fm, "tool=nosp_x226_drift_picker\nrows=%zu\ncolumns=arm,path,frame,cand", written);
    for (std::size_t i = 0; i < kF; ++i) std::fprintf(fm, ",f%zu", i);
    std::fprintf(fm, ",refit_sah,fresh_sah,log_ratio,own_root,covered,score\ncandidates=%zu\nframes=%zu\ntruth=%d\ntop_full=%d\n"
                 "top_identity=%d\nsafety_ratio=%.9g\ngrowth_tau=%.9g\narms=", n, frames, truth ? 1 : 0, tp.heap_full ? 1 : 0,
                 tp.heap_identity ? 1 : 0, args.safety_ratio, static_cast<double>(args.growth_tau));
    for (std::size_t i = 0; i < arms.size(); ++i) std::fprintf(fm, "%s%s", i ? "," : "", arms[i].name.c_str());
    std::fprintf(fm, "\nmodel_ok=");
    for (std::size_t i = 0; i < arms.size(); ++i) std::fprintf(fm, "%s%d", i ? "," : "", arms[i].use_growth ? 0 : 1);
    std::fprintf(fm, "\npaths=");
    for (std::size_t i = 0; i < args.path_ids.size(); ++i) std::fprintf(fm, "%s%zu", i ? "," : "", args.path_ids[i]);
    std::fprintf(fm, "\nparents=");
    for (std::size_t c = 0; c < n; ++c) std::fprintf(fm, "%s%d", c ? "," : "", static_cast<int>(tp.parent[c]));
    std::fprintf(fm, "\nheap_slots=");  // the candidate at each breadth-first slot of the network
    for (std::size_t c = 0; c < kC; ++c) std::fprintf(fm, "%s%d", c ? "," : "", static_cast<int>(tp.cand_of_heap[c]));
    std::fprintf(fm, "\n");
    std::fclose(fm);
    std::printf("%s wrote %s and %s (%zu arms, %zu paths, %zu frames, %zu candidates, %zu rows)\n", kTag, rows_path.c_str(),
                meta_path.c_str(), arms.size(), args.path_ids.size(), frames, n, written);
    return 0;
}

// ---- the inference bench (the model alone, and the input build) ------------------------------------------------------

int RunInferBench(const Args& args, const Tree& initial, const Motion& motion, const Shape& shape, const Topo& tp,
                  std::size_t groups, const Cfg& cfg) {
    std::int32_t interval = 0;
    const std::vector<ArmSpec> arms = BuildArms(args, tp, interval);
    const std::size_t frames = motion.frames;
    const std::size_t blocks = (frames + kBenchBlock - 1) / kBenchBlock;
    const std::size_t reps = std::max<std::size_t>(args.bench_reps, 1);
    std::vector<float> feats(frames * kC * kF, 0.0f);
    std::vector<double> samples(blocks * reps);
    auto st = std::make_unique<ArmState>();
    auto w = std::make_unique<Work>();
    Scratch s;
    nosp::x184::ReserveScratch(s, initial.left.size(), groups);
    KeepScratch keep_scratch;      // idea 226
    keep_scratch.Reserve(initial.left.size());
    w->ks = &keep_scratch;
    const std::string path = args.out + "_infer.csv";
    std::FILE* fo = OpenOut(path, "w");
    std::fprintf(fo, "%s", HeaderCommon(args, 0, frames, groups, initial.left.size(), arms.size(), reps, 1, tp, "infer_bench").c_str());
    std::fprintf(fo, "# block_frames=%zu\n", kBenchBlock);
    std::fprintf(fo, "path,arm,model,model_ok,frames,samples,inputs_ns_per_frame,infer_ns_p50,infer_ns_p95,infer_ns_p99,"
                     "infer_ns_mean\n");
    double sink = 0.0;
    for (const ArmSpec& arm : arms) {
        if (arm.kind != Kind::Learned) continue;
        for (const std::size_t p : args.path_ids) {
            const float* base = motion.boxes.data() + p * frames * groups * kBoxFloats;
            if (arm.use_growth) {
                std::fprintf(fo, "%zu,%s,%s,0,%zu,0,nan,nan,nan,nan,nan\n", p, arm.name.c_str(), arm.model_name.c_str(), frames);
                continue;
            }
            // One pass with the phase timers on: the inputs of every frame are kept, and the time of the input build (area
            // terms, the 12 inputs, the end-of-frame bookkeeping) is summed. Each lap adds one clock read to what it times.
            ResetArm(*st, initial, std::span<const float>(base, groups * kBoxFloats), tp);
            w->ph = Phases{};
            w->profile = true;
            for (std::size_t f = 0; f < frames; ++f) {
                const std::span<const float> gb(base + f * groups * kBoxFloats, groups * kBoxFloats);
                Step(arm, *st, gb, f, shape, tp, cfg, *w, s);
                std::memcpy(feats.data() + f * kC * kF, w->feat, kC * kF * sizeof(float));
            }
            w->profile = false;
            const double inputs_ns = static_cast<double>(w->ph.sah_terms + w->ph.features) / static_cast<double>(frames);
            float score[kC] = {};
            for (std::size_t rep = 0; rep < reps; ++rep) {
                for (std::size_t b = 0; b < blocks; ++b) {
                    const std::size_t f0 = b * kBenchBlock;
                    const std::size_t f1 = std::min(frames, f0 + kBenchBlock);
                    const std::uint64_t t0 = NowNs();
                    for (std::size_t f = f0; f < f1; ++f) {
                        ScoreRows(arm, tp, feats.data() + f * kC * kF, score, *w);
                        sink += static_cast<double>(score[0]);
                    }
                    const std::uint64_t t1 = NowNs();
                    samples[rep * blocks + b] = static_cast<double>(t1 - t0) / static_cast<double>(f1 - f0);
                }
            }
            std::sort(samples.begin(), samples.end());
            const std::size_t count = samples.size();
            auto q = [&](double share) { return samples[std::min(count - 1, static_cast<std::size_t>(share * static_cast<double>(count)))]; };
            double mean = 0.0;
            for (const double v : samples) mean += v;
            mean /= static_cast<double>(count);
            std::fprintf(fo, "%zu,%s,%s,1,%zu,%zu,%.3f,%.3f,%.3f,%.3f,%.3f\n", p, arm.name.c_str(), arm.model_name.c_str(), frames,
                         count, inputs_ns, q(0.50), q(0.95), q(0.99), mean);
        }
    }
    std::fclose(fo);
    std::printf("%s wrote %s (checksum %.6g)\n", kTag, path.c_str(), sink);
    return 0;
}

// ---- the run -------------------------------------------------------------------------------------------------------------

int Run(const Args& args) {
    if (args.tree.empty() || args.motion.empty() || args.out.empty() || args.path_ids.empty()) {
        Usage("--tree, --motion, --out and --path-ids are required");
    }
    if (args.repeats == 0) Usage("--repeats must be at least 1");
    if (args.max_root_depth < 0 || args.max_root_depth > 4) Usage("--max-root-depth must be 0 to 4");
    if (!(args.safety_ratio > 1.0)) Usage("--safety-ratio must be above 1");
    if (!(args.growth_tau > 0.0f)) Usage("--growth-tau must be above 0");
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
    const Topo tp = MakeTopo(initial, shape);
    Cfg cfg;
    cfg.safety = args.safety_ratio;
    cfg.growth_tau = args.growth_tau;
    if (args.dump) return RunDump(args, initial, motion, shape, tp, groups, cfg);
    if (args.infer_bench) return RunInferBench(args, initial, motion, shape, tp, groups, cfg);

    std::int32_t interval = 0;
    const std::vector<ArmSpec> arms = BuildArms(args, tp, interval);
    const std::size_t frames = motion.frames;
    for (const ArmSpec& a : arms) {
        if (a.kind != Kind::Replay) continue;
        if (a.replay_frames != frames) throw std::runtime_error("the roots file of arm " + a.name + " has another frame count");
        if (a.replay_cands != tp.n) throw std::runtime_error("the roots file of arm " + a.name + " has another candidate count");
    }
    std::vector<std::size_t> timed;  // indexes into arms of the arms that are timed
    if (!args.replay_only) {
        for (std::size_t a = 0; a < arms.size(); ++a) {
            if (!arms[a].replay_only) timed.push_back(a);
        }
        if (timed.empty()) Usage("no timed arm; pass --replay-only for a replay of untimed arms");
    }

    int ac = 1;
    if (!args.replay_only) {
        ac = nosp::tools::AcLineStatus();
        if (ac == 0 && !args.allow_battery) {
            std::fprintf(stderr, "%s the laptop is on battery; plug in or pass --allow-battery\n", kTag);
            return 3;
        }
    }

    const std::size_t path_count = args.path_ids.size();
    const std::size_t arm_count = arms.size();
    const std::size_t timed_count = timed.size();
    const std::size_t rounds = args.replay_only ? 0 : args.warmup + args.repeats;
    std::vector<ArmState> states(arm_count);
    auto work_holder = std::make_unique<Work>();
    Work& work = *work_holder;
    Scratch scratch;
    nosp::x184::ReserveScratch(scratch, nodes, groups);
    KeepScratch keep_scratch;      // idea 226: reserved once per mesh, next to the scratch above
    keep_scratch.Reserve(nodes);
    work.ks = &keep_scratch;

    auto path_base = [&](std::size_t slot) { return motion.boxes.data() + args.path_ids[slot] * frames * groups * kBoxFloats; };
    auto reset = [&](std::size_t a, std::size_t slot) {
        ResetArm(states[a], initial, std::span<const float>(path_base(slot), groups * kBoxFloats), tp);
        BindPath(arms[a], states[a], args.path_ids[slot]);
    };

    // K per path: the runs of the path inside one timed block, so that every timed arm's block lasts at least 5 ms.
    std::vector<std::size_t> kpath(path_count, 1);
    for (std::size_t slot = 0; slot < path_count && !args.replay_only; ++slot) {
        for (const std::size_t a : timed) {
            reset(a, slot);
            const std::uint64_t t0 = NowNs();
            RunBlock(arms[a], states[a], path_base(slot), frames, groups, shape, tp, cfg, work, scratch, nullptr, 1);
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
            std::mt19937 rng(MixSeed(args.order_seed, round, slot));
            const auto order = DrawOrder(rng, families, previous);
            previous = families[order.back()];
            for (const std::size_t ti : order) {
                const std::size_t a = timed[ti];
                std::uint64_t block = 0;
                for (std::size_t k = 0; k < kpath[slot]; ++k) {
                    reset(a, slot);
                    const std::uint64_t t0 = NowNs();
                    RunBlock(arms[a], states[a], path_base(slot), frames, groups, shape, tp, cfg, work, scratch, nullptr, 1);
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
    if (args.profile && !args.replay_only) {
        for (std::size_t slot = 0; slot < path_count; ++slot) {
            for (std::size_t ti = 0; ti < timed_count; ++ti) {
                const std::size_t a = timed[ti];
                work.ph = Phases{};
                work.profile = true;
                std::uint64_t total = 0;
                for (std::size_t k = 0; k < kpath[slot]; ++k) {
                    reset(a, slot);
                    const std::uint64_t t0 = NowNs();
                    RunBlock(arms[a], states[a], path_base(slot), frames, groups, shape, tp, cfg, work, scratch, nullptr, 1);
                    total += NowNs() - t0;
                }
                work.profile = false;
                phases[slot * timed_count + ti] = work.ph;
                phase_total[slot * timed_count + ti] = total;
            }
        }
    }

    // Untimed replay: each arm over each path once more, from the same reset state, keeping every frame's outcome and the
    // fallback counts of that one pass.
    std::vector<Outcome> replay(path_count * frames * arm_count);
    std::vector<Counters> counts(path_count * arm_count);
    for (std::size_t slot = 0; slot < path_count; ++slot) {
        for (std::size_t a = 0; a < arm_count; ++a) {
            reset(a, slot);
            states[a].cnt = Counters{};
            RunBlock(arms[a], states[a], path_base(slot), frames, groups, shape, tp, cfg, work, scratch,
                     replay.data() + slot * frames * arm_count + a, arm_count);
            counts[slot * arm_count + a] = states[a].cnt;
        }
    }

    const char* mode = args.replay_only ? "replay_only" : (args.tau_replay ? "tau_replay" : "timed");
    const std::string header_common = HeaderCommon(args, interval, frames, groups, nodes, arm_count, rounds, ac, tp, mode);
    std::string timing_path = "(none)";
    if (!args.replay_only) {
        timing_path = args.out + "_timing.csv";
        std::FILE* ft = OpenOut(timing_path, "w");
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
    }

    if (args.profile && !args.replay_only) {
        const std::string profile_path = args.out + "_profile.csv";
        std::FILE* fp = OpenOut(profile_path, "w");
        std::fprintf(fp, "%s", header_common.c_str());
        std::fprintf(fp, "path,arm,k_repeats,total_ns,refit_ns,sah_terms_ns,features_ns,inference_ns,roots_ns,rebuild_ns,"
                         "second_refit_ns,net_ns,keep_ns\n");
        for (std::size_t slot = 0; slot < path_count; ++slot) {
            for (std::size_t ti = 0; ti < timed_count; ++ti) {
                const std::size_t at = slot * timed_count + ti;
                const Phases& p = phases[at];
                std::fprintf(fp, "%zu,%s,%zu,%llu,%llu,%llu,%llu,%llu,%llu,%llu,%llu,%llu,%llu\n", args.path_ids[slot],
                             arms[timed[ti]].name.c_str(), kpath[slot], static_cast<unsigned long long>(phase_total[at]),
                             static_cast<unsigned long long>(p.refit), static_cast<unsigned long long>(p.sah_terms),
                             static_cast<unsigned long long>(p.features), static_cast<unsigned long long>(p.inference),
                             static_cast<unsigned long long>(p.roots), static_cast<unsigned long long>(p.rebuild),
                             static_cast<unsigned long long>(p.second_refit), static_cast<unsigned long long>(p.net),
                             static_cast<unsigned long long>(p.keep));
            }
        }
        std::fclose(fp);
    }

    if (!args.no_update) {
        const std::string update_path = args.out + "_update.csv";
        std::FILE* fu = OpenOut(update_path, "w");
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
    }

    const std::string totals_path = args.out + "_totals.csv";
    std::FILE* fs = OpenOut(totals_path, "w");
    std::fprintf(fs, "%s", header_common.c_str());
    std::fprintf(fs, "path,arm,rebuilt_roots,rebuilt_nodes,sah_total,frames_rebuilt,net_checks,net_poor,net_retries,net_repaired,"
                     "net_gave_up,keep_checks,keep_rejected,keep_rejected_nodes\n");
    for (std::size_t slot = 0; slot < path_count; ++slot) {
        for (std::size_t a = 0; a < arm_count; ++a) {
            std::size_t roots = 0;
            std::size_t rebuilt_nodes = 0;
            std::size_t rebuilt_frames = 0;
            double sah = 0.0;
            for (std::size_t fr = 0; fr < frames; ++fr) {
                const Outcome& o = replay[(slot * frames + fr) * arm_count + a];
                roots += o.roots;
                rebuilt_nodes += o.nodes;
                rebuilt_frames += o.roots > 0 ? 1 : 0;
                sah += o.sah_sum;
            }
            const Counters& nc = counts[slot * arm_count + a];
            std::fprintf(fs, "%zu,%s,%zu,%zu,%.6f,%zu,%llu,%llu,%llu,%llu,%llu,%llu,%llu,%llu\n", args.path_ids[slot], arms[a].name.c_str(), roots,
                         rebuilt_nodes, sah, rebuilt_frames, static_cast<unsigned long long>(nc.net_checks),
                         static_cast<unsigned long long>(nc.net_poor), static_cast<unsigned long long>(nc.net_retries),
                         static_cast<unsigned long long>(nc.net_repaired), static_cast<unsigned long long>(nc.net_gave_up),
                         static_cast<unsigned long long>(nc.keep_checks), static_cast<unsigned long long>(nc.keep_rejected),
                         static_cast<unsigned long long>(nc.keep_rejected_nodes));
        }
    }
    std::fclose(fs);

    const std::string fallback_path = args.out + "_fallback.csv";
    std::FILE* ff = OpenOut(fallback_path, "w");
    std::fprintf(ff, "%s", header_common.c_str());
    std::fprintf(ff, "path,arm,model,model_ok,growth_rule_frames,safety_frames,safety_nodes,nonfinite_frames,nonfinite_nodes,net_checks,net_poor,net_retries,net_repaired,net_gave_up,keep_checks,keep_rejected,keep_rejected_nodes\n");
    for (std::size_t slot = 0; slot < path_count; ++slot) {
        for (std::size_t a = 0; a < arm_count; ++a) {
            if (arms[a].kind != Kind::Learned) continue;
            const Counters& c = counts[slot * arm_count + a];
            std::fprintf(ff, "%zu,%s,%s,%d,%llu,%llu,%llu,%llu,%llu,%llu,%llu,%llu,%llu,%llu,%llu,%llu,%llu\n", args.path_ids[slot], arms[a].name.c_str(),
                         arms[a].model_name.c_str(), arms[a].use_growth ? 0 : 1,
                         static_cast<unsigned long long>(c.growth_frames), static_cast<unsigned long long>(c.safety_frames),
                         static_cast<unsigned long long>(c.safety_nodes), static_cast<unsigned long long>(c.nonfinite_frames),
                         static_cast<unsigned long long>(c.nonfinite_nodes), static_cast<unsigned long long>(c.net_checks),
                         static_cast<unsigned long long>(c.net_poor), static_cast<unsigned long long>(c.net_retries),
                         static_cast<unsigned long long>(c.net_repaired), static_cast<unsigned long long>(c.net_gave_up),
                         static_cast<unsigned long long>(c.keep_checks), static_cast<unsigned long long>(c.keep_rejected),
                         static_cast<unsigned long long>(c.keep_rejected_nodes));
        }
    }
    std::fclose(ff);

    if (args.write_roots) {
        std::vector<std::int32_t> ids(path_count);
        for (std::size_t slot = 0; slot < path_count; ++slot) ids[slot] = static_cast<std::int32_t>(args.path_ids[slot]);
        std::vector<std::uint32_t> masks(path_count * frames);
        for (std::size_t a = 0; a < arm_count; ++a) {
            for (std::size_t slot = 0; slot < path_count; ++slot) {
                for (std::size_t fr = 0; fr < frames; ++fr) {
                    masks[slot * frames + fr] = replay[(slot * frames + fr) * arm_count + a].mask;
                }
            }
            const std::string roots_path = args.out + "_roots_" + arms[a].name + ".bin";
            std::FILE* fr = OpenOut(roots_path, "wb");
            const std::int32_t head[4] = { kRootsMagic, static_cast<std::int32_t>(path_count), static_cast<std::int32_t>(frames),
                                           static_cast<std::int32_t>(tp.n) };
            std::fwrite(head, sizeof(std::int32_t), 4, fr);
            std::fwrite(ids.data(), sizeof(std::int32_t), ids.size(), fr);
            std::fwrite(masks.data(), sizeof(std::uint32_t), masks.size(), fr);
            std::fclose(fr);
        }
    }
    std::printf("%s wrote %s, %s and %s (%zu paths, %zu frames, %zu timed arms, %zu arms in replay, %zu timed rounds)\n", kTag,
                timing_path.c_str(), totals_path.c_str(), fallback_path.c_str(), path_count, frames, timed_count, arm_count,
                args.replay_only ? std::size_t{0} : args.repeats);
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
