// nosp_x196_mip_fair - idea 196 (fair re-time of winner 192): a copy of 192's tool with one arm kind added, feedback_fast
//   (float32 score, bucket plan step PlanStepFast). Plans of feedback_fast must equal feedback's on every row, checked
//   before any timing (exit 4). Per view and arm, three separately timed parts:
//   decide_ns   the residency decision in native code on the CPU, once per decide repeat: the learned arm's 16-feature build
//               from the two previous poses, the MLP forward (float32, flat weights from a file), and the greedy plan step;
//               the feedback arm's own score (from the previous view's need and plan) and the same greedy plan step (one
//               shared function, PlanStep). Each sample is the mean over --decide-inner repeats of the decision.
//   stall_ns    one replay of the arm's stall uploads (mips needed and not planned), per replay, mean over --inner replays.
//   prefetch_ns one replay of the arm's prefetch uploads (planned and not present after the previous view), per replay.
// sum_ns is decide_ns + stall_ns for each timed round; the flow gates the median of that per-round sum.
// The decision that is timed is the gated one (no timers inside); the feature, forward, score and plan parts are measured in
// a second pass that is not part of the gated time. The stall and prefetch lists come from the arm's uploads CSV (written
// by the flow from the same plan). The tool writes the plan it computed per view, so the flow can require it to equal the
// Python plan exactly (parity). --plans-only runs the decisions once and writes only the plan (no GL, no timing).
// Copied from idea 113's tool (playground/113_mip_residency_prefetch/cpp), never edited there: round order, AC check, header
// lines, the texture pool and the upload replay (glTexSubImage2D per listed mip, then glFinish) are kept.
//
//   nosp_x196_mip_fair --self-check [--check-features FILE]
//   nosp_x196_mip_fair --view-rows FILE --decide-inputs FILE --need-file FILE --textures N --mips M
//                        --base-side S --budget BYTES --arm NAME=feedback|oracle|learned [--arm ...]
//                        --uploads NAME=UPLOADS.csv [...] [--weights NAME=WEIGHTS.bin [...]] --out PREFIX
//                        [--width 1024] [--height 1024] --warmup W --repeats R [--inner 64] [--decide-inner 8]
//                        --order-seed S [--allow-battery]
//   nosp_x196_mip_fair --plans-only (same inputs, no --uploads needed, no --warmup/--repeats/--inner) --out PREFIX
//
// VIEW_ROWS: one scored view number per line, in replay order. DECIDE_INPUTS: a header line
// "view,p1x,p1y,p1z,f1x,f1y,f1z,p2x,p2y,p2z,f2x,f2y,f2z" (poses of views v-1 and v-2 of each row's view), then one row per
// view in view-rows order; '# rig=x,y,z' and '# radius=r' lines. NEED_FILE: raw uint8, for each row, the need masks of view
// v-1 (textures * mips bytes, texture-major) then of view v. WEIGHTS.bin: three little-endian int32 (inputs, hidden, outputs),
// then float32 arrays W0 (hidden x inputs, row-major), b0, W1 (outputs x hidden), b1. UPLOADS.csv: header
// "view,tex,mip,side,kind", kind stall or prefetch; side is base_side >> mip; bytes are side * side * 4 (RGBA8).
//
// Writes PREFIX_timing.csv (medians per view and arm) and PREFIX_plans.csv (resident entries: arm,view,tex,mip).
// Exit codes: 0 ok, 1 write or GL failure, 2 usage or input error, 3 not on AC power without --allow-battery,
// 4 feedback_fast plan differs from feedback's (parity; nothing is timed).
// Self-check exit codes: 0 ok, 1 failure.

#include "PowerStatus.hpp"

#include "raylib.h"

#include <algorithm>
#include <array>
#include <chrono>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <fstream>
#include <iterator>
#include <limits>
#include <numeric>
#include <random>
#include <sstream>
#include <string>
#include <unordered_map>
#include <utility>
#include <vector>

// Main session fix 2026-11-14 (as idea 113): ask the hybrid laptop's drivers for the discrete GPU.
#if defined(_WIN32)
extern "C" {
__declspec(dllexport) unsigned long NvOptimusEnablement = 1;
__declspec(dllexport) int AmdPowerXpressRequestHighPerformance = 1;
}
#endif

#if defined(_WIN32)
#define NOSP_X196_IMPORT __declspec(dllimport)
#define NOSP_X196_CALL __stdcall
#else
#define NOSP_X196_IMPORT
#define NOSP_X196_CALL
#endif

// OpenGL 1.1 entry points, exported by opengl32 (the same declarations as idea 113's tool). Global scope: C linkage.
extern "C" {
NOSP_X196_IMPORT void NOSP_X196_CALL glFinish(void);
NOSP_X196_IMPORT const unsigned char* NOSP_X196_CALL glGetString(unsigned int name);
NOSP_X196_IMPORT void NOSP_X196_CALL glGenTextures(int n, unsigned int* textures);
NOSP_X196_IMPORT void NOSP_X196_CALL glDeleteTextures(int n, const unsigned int* textures);
NOSP_X196_IMPORT void NOSP_X196_CALL glBindTexture(unsigned int target, unsigned int texture);
NOSP_X196_IMPORT void NOSP_X196_CALL glTexImage2D(unsigned int target, int level, int internalformat, int width, int height,
                                                  int border, unsigned int format, unsigned int type, const void* pixels);
NOSP_X196_IMPORT void NOSP_X196_CALL glTexSubImage2D(unsigned int target, int level, int xoffset, int yoffset, int width,
                                                     int height, unsigned int format, unsigned int type, const void* pixels);
}

namespace {

constexpr const char* kTag = "[x196_mip_fair]";
constexpr std::size_t kNoArm = std::numeric_limits<std::size_t>::max(); // no arm was timed before this round
constexpr unsigned int kGlTexture2D = 0x0DE1;
constexpr unsigned int kGlRgba = 0x1908;
constexpr unsigned int kGlRgba8 = 0x8058;
constexpr unsigned int kGlUnsignedByte = 0x1401;
constexpr unsigned int kGlVendor = 0x1F00;
constexpr unsigned int kGlRenderer = 0x1F01;
constexpr std::uint64_t kBytesPerTexel = 4;
constexpr std::uint32_t kMinInner = 64;      // replays per timed sample: a sample must be long enough to time
constexpr std::uint32_t kDefaultDecideInner = 8;
constexpr std::uint32_t kPoseValues = 12;    // p1 (3), f1 (3), p2 (3), f2 (3)
constexpr std::uint32_t kPoseFeatures = 8;   // unit offset (3), log(distance / radius) (1), forward (3), bias (1)
constexpr std::uint32_t kModelInputs = 16;   // pose features of v-1 (8), their change from v-2 (8)

enum class Kind { Feedback, FeedbackFast, Oracle, Learned };

struct Upload {
    std::uint32_t tex = 0;
    std::uint32_t mip = 0;
    std::uint32_t side = 0;
};

// One hidden layer, float32. w0t is [inputs][hidden] and w1t is [hidden][outputs] (contiguous rows for the loops).
struct Net {
    std::uint32_t in = 0;
    std::uint32_t hid = 0;
    std::uint32_t out = 0;
    std::vector<float> w0t;
    std::vector<float> b0;
    std::vector<float> w1t;
    std::vector<float> b1;
};

struct Arm {
    std::string name;
    Kind kind = Kind::Feedback;
    std::string uploadsPath;
    std::string weightsPath;
    std::vector<std::vector<Upload>> stall;    // per row of the view rows
    std::vector<std::vector<Upload>> prefetch; // per row of the view rows
    Net net;
};

struct Sample {
    double decide = 0.0;
    double feature = 0.0;
    double forward = 0.0;
    double score = 0.0;
    double plan = 0.0;
    double stall = 0.0;
    double prefetch = 0.0;
    double sum = 0.0;
};

struct DecideTimes {
    double feature = 0.0;
    double forward = 0.0;
    double score = 0.0;
    double plan = 0.0;
};

struct Args {
    bool selfCheck = false;
    bool allowBattery = false;
    bool plansOnly = false;
    bool haveSeed = false;
    bool haveBudget = false;
    std::string viewRows;
    std::string decideInputs;
    std::string needFile;
    std::string out;
    std::string checkFeatures;
    std::vector<std::pair<std::string, std::string>> armKinds; // name, kind
    std::vector<std::pair<std::string, std::string>> uploads;  // name, path
    std::vector<std::pair<std::string, std::string>> weights;  // name, path
    std::uint32_t textures = 0;
    std::uint32_t mips = 0;
    std::uint32_t baseSide = 0;
    std::uint32_t width = 1024;
    std::uint32_t height = 1024;
    std::uint32_t warmup = 5;
    std::uint32_t repeats = 20;
    std::uint32_t inner = kMinInner;
    std::uint32_t decideInner = kDefaultDecideInner;
    std::uint32_t orderSeed = 0;
    double budget = 0.0;
};

// Everything one decision reads, sized once before any timing.
struct Inputs {
    std::uint32_t textures = 0;
    std::uint32_t mips = 0;
    std::size_t tm = 0;
    double budget = 0.0;
    double rig[3] = {0.0, 0.0, 0.0};
    double radius = 1.0;
    std::vector<double> bytes;  // bytes of each mip
    std::vector<double> coarse; // coarse weight of each mip
    std::vector<std::array<double, kPoseValues>> poses;
    std::vector<std::uint8_t> need; // per row: need of v-1 (tm bytes), then need of v
};

// Buffers of the fast feedback plan step (arm feedback_fast), sized once by Reserve; PlanStepFast never allocates.
constexpr std::size_t kFastMaxValues = 64;                                     // distinct positive scores handled by buckets
constexpr std::uint32_t kFastNone = std::numeric_limits<std::uint32_t>::max(); // entry never kept (score not positive)

struct FastPlan {
    std::array<float, kFastMaxValues> vals{}; // the distinct positive scores of one view, ascending
    std::vector<std::uint32_t> key;           // per entry: bucket key, or kFastNone
    std::vector<std::uint32_t> start;         // per key: first position in sorted (counting sort)
    std::vector<std::uint32_t> sorted;        // the kept entries in visiting order

    void Reserve(std::size_t tm, std::uint32_t mips) {
        key.assign(tm, kFastNone);
        start.assign(kFastMaxValues * static_cast<std::size_t>(mips) + 1, 0u);
        sorted.assign(tm, 0u);
    }
};

// Scratch buffers, reserved once. The timed loop writes into these and never allocates.
struct Scratch {
    std::vector<double> score;
    std::vector<std::uint32_t> order;
    std::vector<std::uint8_t> prev;
    std::vector<std::uint8_t> cur;
    std::vector<std::uint8_t> prof;
    std::vector<float> feat;
    std::vector<float> hidden;
    std::vector<float> z;
    std::vector<float> scoreF;
    std::vector<float> scoreFast;
    FastPlan fast;

    void Reserve(std::size_t tm, std::uint32_t hid, std::uint32_t out, std::uint32_t mips) {
        score.assign(tm, 0.0);
        order.reserve(tm);
        prev.assign(tm, 0);
        cur.assign(tm, 0);
        prof.assign(tm, 0);
        feat.assign(kModelInputs, 0.0f);
        hidden.assign(hid, 0.0f);
        z.assign(out, 0.0f);
        scoreF.assign(out, 0.0f);
        scoreFast.assign(tm, 0.0f);
        fast.Reserve(tm, mips);
    }
};

void PrintUsage() {
    std::fprintf(stderr,
                 "usage: nosp_x196_mip_fair --self-check [--check-features FILE]\n"
                 "       nosp_x196_mip_fair --view-rows FILE --decide-inputs FILE --need-file FILE --textures N\n"
                 "                 --mips M --base-side S --budget BYTES --arm NAME=feedback|oracle|learned [--arm ...]\n"
                 "                 --uploads NAME=UPLOADS.csv [...] [--weights NAME=WEIGHTS.bin [...]] --out PREFIX\n"
                 "                 [--width 1024] [--height 1024] --warmup W --repeats R [--inner 64] [--decide-inner 8]\n"
                 "                 --order-seed S [--allow-battery]\n"
                 "       nosp_x196_mip_fair --plans-only (same inputs, no uploads, no timing) --out PREFIX\n"
                 "exit codes: 0 ok, 1 write failure, 2 usage or input error, 3 not on AC power without --allow-battery\n");
}

double NowNs() {
    return std::chrono::duration<double, std::nano>(std::chrono::steady_clock::now().time_since_epoch()).count();
}

bool ToU32(const std::string& text, std::uint32_t& out) {
    if (text.empty() || text.find_first_not_of("0123456789") != std::string::npos) return false;
    const unsigned long value = std::strtoul(text.c_str(), nullptr, 10);
    if (value > std::numeric_limits<std::uint32_t>::max()) return false;
    out = static_cast<std::uint32_t>(value);
    return true;
}

bool ToDouble(const std::string& text, double& out) {
    if (text.empty()) return false;
    char* end = nullptr;
    out = std::strtod(text.c_str(), &end);
    return end != nullptr && *end == '\0' && std::isfinite(out);
}

bool ReadWholeFile(const std::string& path, std::string& text) {
    std::ifstream in(path, std::ios::binary);
    if (!in) return false;
    std::ostringstream buffer;
    buffer << in.rdbuf();
    text = buffer.str();
    return true;
}

bool ReadBinaryFile(const std::string& path, std::vector<std::uint8_t>& bytes) {
    std::ifstream in(path, std::ios::binary);
    if (!in) return false;
    bytes.assign(std::istreambuf_iterator<char>(in), std::istreambuf_iterator<char>());
    return true;
}

std::vector<std::string> SplitCommas(const std::string& line) {
    std::vector<std::string> parts;
    std::string token;
    std::istringstream in(line);
    while (std::getline(in, token, ',')) parts.push_back(token);
    if (!line.empty() && line.back() == ',') parts.push_back(std::string());
    return parts;
}

bool ReadViewRows(const std::string& text, std::vector<std::uint32_t>& views, std::string& error) {
    std::istringstream in(text);
    std::string line;
    while (std::getline(in, line)) {
        if (!line.empty() && line.back() == '\r') line.pop_back();
        if (line.empty() || line[0] == '#') continue;
        std::uint32_t view = 0;
        if (!ToU32(line, view)) {
            error = "a view row is not a whole number: " + line;
            return false;
        }
        views.push_back(view);
    }
    if (views.empty()) {
        error = "the view rows file lists no views";
        return false;
    }
    return true;
}

// Reads the decide inputs: rig, radius and one pose row (12 values) per view row, in view-rows order.
bool ReadDecideInputs(const std::string& text, const std::vector<std::uint32_t>& views, double rig[3], double& radius,
                      std::vector<std::array<double, kPoseValues>>& poses, std::string& error) {
    std::istringstream in(text);
    std::string line;
    bool header = false;
    bool haveRig = false;
    bool haveRadius = false;
    std::size_t row = 0;
    while (std::getline(in, line)) {
        if (!line.empty() && line.back() == '\r') line.pop_back();
        if (line.empty()) continue;
        if (line[0] == '#') {
            if (line.rfind("# rig=", 0) == 0) {
                const std::vector<std::string> parts = SplitCommas(line.substr(6));
                if (parts.size() != 3 || !ToDouble(parts[0], rig[0]) || !ToDouble(parts[1], rig[1]) ||
                    !ToDouble(parts[2], rig[2])) {
                    error = "the rig line is not three numbers";
                    return false;
                }
                haveRig = true;
            } else if (line.rfind("# radius=", 0) == 0) {
                if (!ToDouble(line.substr(9), radius) || radius <= 0.0) {
                    error = "the radius line is not a positive number";
                    return false;
                }
                haveRadius = true;
            }
            continue;
        }
        if (!header) {
            if (line != "view,p1x,p1y,p1z,f1x,f1y,f1z,p2x,p2y,p2z,f2x,f2y,f2z") {
                error = "the decide inputs header is wrong";
                return false;
            }
            header = true;
            continue;
        }
        const std::vector<std::string> parts = SplitCommas(line);
        if (parts.size() != kPoseValues + 1) {
            error = "a decide input row does not have 13 fields";
            return false;
        }
        std::uint32_t view = 0;
        if (!ToU32(parts[0], view) || row >= views.size() || views[row] != view) {
            error = "a decide input row does not match the view rows in order";
            return false;
        }
        std::array<double, kPoseValues> values{};
        for (std::size_t k = 0; k < kPoseValues; ++k) {
            if (!ToDouble(parts[k + 1], values[k])) {
                error = "a decide input value is not a number";
                return false;
            }
        }
        poses.push_back(values);
        ++row;
    }
    if (!header || !haveRig || !haveRadius) {
        error = "the decide inputs need a header, a rig line and a radius line";
        return false;
    }
    if (row != views.size()) {
        error = "the decide inputs do not have one row per view";
        return false;
    }
    return true;
}

// Groups the uploads of one arm by view row: kind stall or prefetch. Refuses a view that is not in the view rows, a texture
// or mip out of range, and a side that is not base_side >> mip.
bool ParseUploads(const std::string& text, const std::vector<std::uint32_t>& views, std::uint32_t textures, std::uint32_t mips,
                  std::uint32_t baseSide, std::vector<std::vector<Upload>>& stall, std::vector<std::vector<Upload>>& prefetch,
                  std::string& error) {
    std::unordered_map<std::uint32_t, std::size_t> rowOf;
    for (std::size_t i = 0; i < views.size(); ++i) rowOf[views[i]] = i;
    stall.assign(views.size(), std::vector<Upload>());
    prefetch.assign(views.size(), std::vector<Upload>());
    std::istringstream in(text);
    std::string line;
    bool header = false;
    while (std::getline(in, line)) {
        if (!line.empty() && line.back() == '\r') line.pop_back();
        if (line.empty() || line[0] == '#') continue;
        if (!header) {
            if (line != "view,tex,mip,side,kind") {
                error = "the uploads header must be view,tex,mip,side,kind";
                return false;
            }
            header = true;
            continue;
        }
        const std::vector<std::string> parts = SplitCommas(line);
        std::uint32_t f[4] = {0, 0, 0, 0};
        if (parts.size() != 5 || !ToU32(parts[0], f[0]) || !ToU32(parts[1], f[1]) || !ToU32(parts[2], f[2]) ||
            !ToU32(parts[3], f[3])) {
            error = "a row is not view,tex,mip,side,kind: " + line;
            return false;
        }
        const auto it = rowOf.find(f[0]);
        if (it == rowOf.end()) {
            error = "a row names a view that is not in the view rows: " + line;
            return false;
        }
        if (f[1] >= textures || f[2] >= mips) {
            error = "a row names a texture or mip out of range: " + line;
            return false;
        }
        if (f[3] != (baseSide >> f[2])) {
            error = "a row's side is not base_side >> mip: " + line;
            return false;
        }
        if (parts[4] == "stall") {
            stall[it->second].push_back(Upload{f[1], f[2], f[3]});
        } else if (parts[4] == "prefetch") {
            prefetch[it->second].push_back(Upload{f[1], f[2], f[3]});
        } else {
            error = "a row's kind is not stall or prefetch: " + line;
            return false;
        }
    }
    if (!header) {
        error = "the uploads file has no header";
        return false;
    }
    return true;
}

std::uint64_t UploadBytes(const std::vector<Upload>& uploads) {
    std::uint64_t total = 0;
    for (const Upload& u : uploads) total += static_cast<std::uint64_t>(u.side) * u.side * kBytesPerTexel;
    return total;
}

// Loads the flat float32 weights of one model (one hidden layer) and lays them out for the forward loops.
bool LoadNet(const std::string& path, std::uint32_t textures, std::uint32_t mips, Net& net, std::string& error) {
    std::vector<std::uint8_t> bytes;
    if (!ReadBinaryFile(path, bytes)) {
        error = "cannot read " + path;
        return false;
    }
    if (bytes.size() < 12) {
        error = path + " is too short for its header";
        return false;
    }
    std::uint32_t head[3] = {0, 0, 0};
    for (int k = 0; k < 3; ++k) {
        std::uint32_t v = 0;
        for (int b = 0; b < 4; ++b) v |= static_cast<std::uint32_t>(bytes[static_cast<std::size_t>(4 * k + b)]) << (8 * b);
        head[k] = v;
    }
    net.in = head[0];
    net.hid = head[1];
    net.out = head[2];
    if (net.in != kModelInputs || net.hid == 0 || net.out != textures * mips) {
        error = path + ": the header must be 16 inputs, a hidden width, and textures * mips outputs";
        return false;
    }
    const std::size_t hid = net.hid;
    const std::size_t in = net.in;
    const std::size_t out = net.out;
    const std::size_t floats = hid * in + hid + out * hid + out;
    if (bytes.size() != 12 + 4 * floats) {
        error = path + ": the file size does not match its header";
        return false;
    }
    std::vector<float> raw(floats);
    std::memcpy(raw.data(), bytes.data() + 12, 4 * floats);
    const float* w0 = raw.data();             // hid x in, row-major: w0[j * in + i]
    const float* b0 = w0 + hid * in;          // hid
    const float* w1 = b0 + hid;               // out x hid, row-major: w1[k * hid + j]
    const float* b1 = w1 + out * hid;         // out
    net.w0t.assign(in * hid, 0.0f);
    for (std::size_t i = 0; i < in; ++i) {
        for (std::size_t j = 0; j < hid; ++j) net.w0t[i * hid + j] = w0[j * in + i];
    }
    net.b0.assign(b0, b0 + hid);
    net.w1t.assign(hid * out, 0.0f);
    for (std::size_t k = 0; k < out; ++k) {
        for (std::size_t j = 0; j < hid; ++j) net.w1t[j * out + k] = w1[k * hid + j];
    }
    net.b1.assign(b1, b1 + out);
    return true;
}

// ---- the decision (one plan step for both arms) --------------------------------------------------------------------------

// Greedy plan step, 113's rule: entries by score, highest first; ties go to the coarser mip (the higher mip index), then to
// the lower texture index. Scores of zero or less are never kept; an entry that does not fit the budget is skipped.
// Entry index = tex * mips + mip. The order is selected in blocks (nth_element, then sort of the block), and a block is
// only processed after every earlier entry of the total order: the outcome equals a full sort, tie order included.
template <typename Score>
void PlanStep(const Score* score, std::size_t n, const double* bytes, std::uint32_t mips, double budget,
              std::vector<std::uint8_t>& plan, std::vector<std::uint32_t>& order) {
    plan.assign(n, 0);
    order.resize(n);
    std::iota(order.begin(), order.end(), std::uint32_t{0});
    double minCost = bytes[0];
    for (std::uint32_t m = 1; m < mips; ++m) minCost = std::min(minCost, bytes[m]);
    const auto before = [score, mips](std::uint32_t a, std::uint32_t b) {
        if (score[a] != score[b]) return score[a] > score[b];
        const std::uint32_t ma = a % mips;
        const std::uint32_t mb = b % mips;
        if (ma != mb) return ma > mb;
        return a < b;
    };
    double used = 0.0;
    std::size_t done = 0;
    std::size_t block = std::min<std::size_t>(n, std::max<std::size_t>(64, static_cast<std::size_t>(2.0 * budget / minCost) + 16));
    while (done < n) {
        const std::size_t len = std::min(block, n - done);
        const auto first = order.begin() + static_cast<std::ptrdiff_t>(done);
        if (done + len < n) std::nth_element(first, first + static_cast<std::ptrdiff_t>(len - 1), order.end(), before);
        std::sort(first, first + static_cast<std::ptrdiff_t>(len), before);
        bool stop = false;
        for (std::size_t q = done; q < done + len; ++q) {
            const std::uint32_t idx = order[q];
            if (score[idx] <= 0.0) {
                stop = true;
                break;
            }
            const double cost = bytes[idx % mips];
            if (used + cost <= budget) {
                plan[idx] = 1;
                used += cost;
            }
        }
        if (stop || used + minCost > budget) break; // nothing later can be kept
        done += len;
        block *= 2;
    }
}

// Feedback score in float32: the same three terms as FeedbackScore. Each term is exact in float32 (3, 2, and a weight k / mips
// with k <= mips). The float32 claim rests on the distinct scores differing by at least 1 / mips: the integer parts (0, 2, 3, 5)
// are at least 1 apart and the weights in (0, 1] step by 1 / mips, so float32 keeps every order and tie. The parity check
// verifies this on every run.
void FeedbackScoreF(const std::uint8_t* need, const std::uint8_t* residentPrev, const double* coarse, std::uint32_t mips,
                    std::size_t tm, float* score) {
    for (std::size_t idx = 0; idx < tm; ++idx) {
        score[idx] = 3.0f * static_cast<float>(need[idx]) + 2.0f * static_cast<float>(residentPrev[idx]) +
                     static_cast<float>(coarse[idx % mips]);
    }
}

// Plan step of arm feedback_fast: the same plan as PlanStep on the same scores, without a comparison sort. Pass 1 collects the
// distinct positive scores (at most 64; with more it returns false and the caller runs PlanStep). Pass 2 gives each kept entry
// a key: the value from the highest down, inside one value the mip from the highest down. The entries are counting-sorted by
// key, and inside a key they keep the scan order (ascending entry index). That is PlanStep's order: score, then the coarser
// mip, then the lower entry index. The budget walk is PlanStep's: skip what does not fit, stop when nothing later can fit.
bool PlanStepFast(const float* score, std::size_t n, const double* bytes, std::uint32_t mips, double budget,
                  std::vector<std::uint8_t>& plan, FastPlan& f) {
    std::size_t nv = 0;
    for (std::size_t idx = 0; idx < n; ++idx) {
        const float v = score[idx];
        if (!(v > 0.0f)) continue;
        std::size_t lo = 0;
        std::size_t hi = nv;
        while (lo < hi) {
            const std::size_t mid = (lo + hi) / 2;
            if (f.vals[mid] < v) lo = mid + 1;
            else hi = mid;
        }
        if (lo < nv && f.vals[lo] == v) continue;
        if (nv == kFastMaxValues) return false;
        for (std::size_t k = nv; k > lo; --k) f.vals[k] = f.vals[k - 1];
        f.vals[lo] = v;
        ++nv;
    }
    plan.assign(n, 0);
    if (nv == 0) return true;

    const std::size_t keys = nv * static_cast<std::size_t>(mips);
    std::fill(f.start.begin(), f.start.begin() + static_cast<std::ptrdiff_t>(keys + 1), 0u);
    std::size_t kept = 0;
    for (std::size_t idx = 0; idx < n; ++idx) {
        const float v = score[idx];
        if (!(v > 0.0f)) {
            f.key[idx] = kFastNone;
            continue;
        }
        std::size_t lo = 0;
        std::size_t hi = nv;
        while (lo < hi) {
            const std::size_t mid = (lo + hi) / 2;
            if (f.vals[mid] < v) lo = mid + 1;
            else hi = mid;
        }
        const std::size_t mip = idx % mips;
        const std::size_t k = (nv - 1 - lo) * mips + (mips - 1 - mip);
        f.key[idx] = static_cast<std::uint32_t>(k);
        ++f.start[k + 1];
        ++kept;
    }
    for (std::size_t k = 0; k < keys; ++k) f.start[k + 1] += f.start[k]; // start[k] = first position of key k
    for (std::size_t idx = 0; idx < n; ++idx) {
        const std::uint32_t k = f.key[idx];
        if (k != kFastNone) f.sorted[f.start[k]++] = static_cast<std::uint32_t>(idx);
    }

    double minCost = bytes[0];
    for (std::uint32_t m = 1; m < mips; ++m) minCost = std::min(minCost, bytes[m]);
    double used = 0.0;
    for (std::size_t q = 0; q < kept; ++q) {
        if (used + minCost > budget) break; // nothing later can fit
        const std::uint32_t idx = f.sorted[q];
        const double cost = bytes[idx % mips];
        if (used + cost <= budget) {
            plan[idx] = 1;
            used += cost;
        }
    }
    return true;
}

// Feedback score, 113's baseline_score: 3 * need of the previous view + 2 * the previous plan + the coarse weight.
void FeedbackScore(const std::uint8_t* need, const std::uint8_t* residentPrev, const double* coarse, std::uint32_t mips,
                   std::size_t tm, double* score) {
    for (std::size_t idx = 0; idx < tm; ++idx) {
        score[idx] = 3.0 * static_cast<double>(need[idx]) + 2.0 * static_cast<double>(residentPrev[idx]) + coarse[idx % mips];
    }
}

// Pose features of one pose (113's pose_features): unit offset from the rig (3), log(distance / radius), forward (3), bias.
void PoseFeatures(const double* pos, const double* fwd, const double rig[3], double radius, double* out8) {
    const double rx = pos[0] - rig[0];
    const double ry = pos[1] - rig[1];
    const double rz = pos[2] - rig[2];
    const double dist = std::max(std::sqrt(rx * rx + ry * ry + rz * rz), 1e-12);
    out8[0] = rx / dist;
    out8[1] = ry / dist;
    out8[2] = rz / dist;
    out8[3] = std::log(dist / radius);
    out8[4] = fwd[0];
    out8[5] = fwd[1];
    out8[6] = fwd[2];
    out8[7] = 1.0;
}

// The 16 model inputs of a view (113's path_features): pose features of v-1 and their change from v-2.
void BuildFeatures(const std::array<double, kPoseValues>& row, const double rig[3], double radius, double* feat16) {
    double f1[kPoseFeatures];
    double f2[kPoseFeatures];
    PoseFeatures(&row[0], &row[3], rig, radius, f1);
    PoseFeatures(&row[6], &row[9], rig, radius, f2);
    for (std::uint32_t k = 0; k < kPoseFeatures; ++k) {
        feat16[k] = f1[k];
        feat16[kPoseFeatures + k] = f1[k] - f2[k];
    }
}

// One hidden layer in float32, ReLU, sigmoid output. The summation order is fixed and shared with the flow's numpy forward:
// for each hidden unit, the bias then the inputs in index order; for each output, the bias then the hidden units in order.
void ForwardF(const Net& net, const float* x, float* hidden, float* z, float* score) {
    const std::size_t hid = net.hid;
    const std::size_t out = net.out;
    for (std::size_t j = 0; j < hid; ++j) hidden[j] = net.b0[j];
    for (std::size_t i = 0; i < net.in; ++i) {
        const float xi = x[i];
        const float* w = &net.w0t[i * hid];
        for (std::size_t j = 0; j < hid; ++j) hidden[j] += w[j] * xi;
    }
    for (std::size_t j = 0; j < hid; ++j) hidden[j] = hidden[j] > 0.0f ? hidden[j] : 0.0f;
    for (std::size_t k = 0; k < out; ++k) z[k] = net.b1[k];
    for (std::size_t j = 0; j < hid; ++j) {
        const float hj = hidden[j];
        const float* w = &net.w1t[j * out];
        for (std::size_t k = 0; k < out; ++k) z[k] += w[k] * hj;
    }
    for (std::size_t k = 0; k < out; ++k) score[k] = 1.0f / (1.0f + std::exp(-z[k]));
}

// The feedback_fast decision: float32 score, then the bucket plan step. The reference score and plan step run when
// PlanStepFast declines (more than 64 distinct scores in the view). The plan is written into `plan`.
void DecideFast(const std::uint8_t* need, const std::uint8_t* prev, const Inputs& in, Scratch& s, std::vector<std::uint8_t>& plan) {
    FeedbackScoreF(need, prev, in.coarse.data(), in.mips, in.tm, s.scoreFast.data());
    if (PlanStepFast(s.scoreFast.data(), in.tm, in.bytes.data(), in.mips, in.budget, plan, s.fast)) return;
    FeedbackScore(need, prev, in.coarse.data(), in.mips, in.tm, s.score.data());
    PlanStep(s.score.data(), in.tm, in.bytes.data(), in.mips, in.budget, plan, s.order);
}

// One decision for row i of an arm, from the previous plan; the plan is written into s.cur. No timers, no allocation.
void DecideOnce(const Arm& arm, std::size_t i, const Inputs& in, const std::uint8_t* prev, Scratch& s) {
    const std::size_t tm = in.tm;
    if (arm.kind == Kind::FeedbackFast) {
        DecideFast(&in.need[i * 2 * tm], prev, in, s, s.cur);
        return;
    }
    if (arm.kind == Kind::Learned) {
        double feat[kModelInputs];
        BuildFeatures(in.poses[i], in.rig, in.radius, feat);
        for (std::size_t k = 0; k < kModelInputs; ++k) s.feat[k] = static_cast<float>(feat[k]);
        ForwardF(arm.net, s.feat.data(), s.hidden.data(), s.z.data(), s.scoreF.data());
        PlanStep(s.scoreF.data(), tm, in.bytes.data(), in.mips, in.budget, s.cur, s.order);
        return;
    } else {
        // Feedback: the previous view's need (row i holds view v-1 first). Oracle: the view's own need (second block).
        const std::uint8_t* need = arm.kind == Kind::Feedback ? &in.need[i * 2 * tm] : &in.need[i * 2 * tm + tm];
        FeedbackScore(need, prev, in.coarse.data(), in.mips, tm, s.score.data());
    }
    PlanStep(s.score.data(), tm, in.bytes.data(), in.mips, in.budget, s.cur, s.order);
}

// The same decision with timers around each part. Not part of the gated time: it runs after the replays, on the same inputs.
void DecideProfiled(const Arm& arm, std::size_t i, const Inputs& in, const std::uint8_t* prev, Scratch& s, DecideTimes& t) {
    const std::size_t tm = in.tm;
    if (arm.kind == Kind::FeedbackFast) {
        const std::uint8_t* need = &in.need[i * 2 * tm];
        const double t0 = NowNs();
        FeedbackScoreF(need, prev, in.coarse.data(), in.mips, tm, s.scoreFast.data());
        const double t1 = NowNs();
        t.score += t1 - t0;
        if (!PlanStepFast(s.scoreFast.data(), tm, in.bytes.data(), in.mips, in.budget, s.prof, s.fast)) {
            FeedbackScore(need, prev, in.coarse.data(), in.mips, tm, s.score.data());
            PlanStep(s.score.data(), tm, in.bytes.data(), in.mips, in.budget, s.prof, s.order);
        }
        t.plan += NowNs() - t1;
        return;
    }
    if (arm.kind == Kind::Learned) {
        const double t0 = NowNs();
        double feat[kModelInputs];
        BuildFeatures(in.poses[i], in.rig, in.radius, feat);
        for (std::size_t k = 0; k < kModelInputs; ++k) s.feat[k] = static_cast<float>(feat[k]);
        const double t1 = NowNs();
        ForwardF(arm.net, s.feat.data(), s.hidden.data(), s.z.data(), s.scoreF.data());
        const double t2 = NowNs();
        t.feature += t1 - t0;
        t.forward += t2 - t1;
        const double t4 = NowNs();
        PlanStep(s.scoreF.data(), tm, in.bytes.data(), in.mips, in.budget, s.prof, s.order);
        t.plan += NowNs() - t4;
        return;
    } else {
        const std::uint8_t* need = arm.kind == Kind::Feedback ? &in.need[i * 2 * tm] : &in.need[i * 2 * tm + tm];
        const double t0 = NowNs();
        FeedbackScore(need, prev, in.coarse.data(), in.mips, tm, s.score.data());
        t.score += NowNs() - t0;
    }
    const double t4 = NowNs();
    PlanStep(s.score.data(), tm, in.bytes.data(), in.mips, in.budget, s.prof, s.order);
    t.plan += NowNs() - t4;
}

// Runs the decisions of one arm over all rows (no timers), recording the resident entries of each row.
void RunPlanChain(const Arm& arm, const Inputs& in, const std::vector<std::uint32_t>& views, Scratch& s,
                  std::vector<std::array<std::uint32_t, 3>>& rows) {
    rows.clear();
    std::fill(s.prev.begin(), s.prev.end(), std::uint8_t{0});
    for (std::size_t i = 0; i < views.size(); ++i) {
        DecideOnce(arm, i, in, s.prev.data(), s);
        for (std::uint32_t idx = 0; idx < in.tm; ++idx) {
            if (s.cur[idx]) rows.push_back({views[i], idx / in.mips, idx % in.mips});
        }
        s.prev.swap(s.cur);
    }
}

// The parity gate: every feedback_fast arm must produce the same resident entries as the reference feedback arm, row by row
// (view, then texture, then mip). A difference prints the first row that differs and returns 4 (nothing is timed).
int CheckFastParity(const std::vector<Arm>& arms, const std::vector<std::vector<std::array<std::uint32_t, 3>>>& plans) {
    std::size_t ref = kNoArm;
    for (std::size_t k = 0; k < arms.size() && ref == kNoArm; ++k) {
        if (arms[k].kind == Kind::Feedback) ref = k;
    }
    if (ref == kNoArm) return 0;
    const auto show = [](const std::vector<std::array<std::uint32_t, 3>>& rows, std::size_t at) {
        char buf[96];
        if (at >= rows.size()) {
            std::snprintf(buf, sizeof buf, "none");
        } else {
            std::snprintf(buf, sizeof buf, "view %u tex %u mip %u", static_cast<unsigned int>(rows[at][0]),
                          static_cast<unsigned int>(rows[at][1]), static_cast<unsigned int>(rows[at][2]));
        }
        return std::string(buf);
    };
    for (std::size_t k = 0; k < arms.size(); ++k) {
        if (arms[k].kind != Kind::FeedbackFast || plans[k] == plans[ref]) continue;
        const auto& want = plans[ref];
        const auto& got = plans[k];
        std::size_t at = 0;
        while (at < want.size() && at < got.size() && want[at] == got[at]) ++at;
        std::fprintf(stderr, "%s parity FAILED: arm %s differs from feedback at resident row %zu (feedback: %s; %s: %s); "
                     "nothing is timed\n", kTag, arms[k].name.c_str(), at, show(want, at).c_str(), arms[k].name.c_str(),
                     show(got, at).c_str());
        return 4;
    }
    return 0;
}

// ---- self-check (no window, no GL) --------------------------------------------------------------------------------------

bool ParseCheckFeatures(const std::string& path, int& failures) {
    std::string text;
    if (!ReadWholeFile(path, text)) {
        std::fprintf(stderr, "%s self-check: cannot read %s\n", kTag, path.c_str());
        ++failures;
        return false;
    }
    std::istringstream in(text);
    std::string line;
    double rig[3] = {0.0, 0.0, 0.0};
    double radius = 1.0;
    bool haveRig = false;
    bool haveRadius = false;
    int rows = 0;
    while (std::getline(in, line)) {
        if (!line.empty() && line.back() == '\r') line.pop_back();
        if (line.empty()) continue;
        if (line.rfind("# rig=", 0) == 0) {
            const std::vector<std::string> parts = SplitCommas(line.substr(6));
            haveRig = parts.size() == 3 && ToDouble(parts[0], rig[0]) && ToDouble(parts[1], rig[1]) && ToDouble(parts[2], rig[2]);
            continue;
        }
        if (line.rfind("# radius=", 0) == 0) {
            haveRadius = ToDouble(line.substr(9), radius) && radius > 0.0;
            continue;
        }
        if (line[0] == '#') continue;
        const std::vector<std::string> parts = SplitCommas(line);
        if (parts.size() != kPoseValues + kModelInputs || !haveRig || !haveRadius) {
            ++failures;
            std::fprintf(stderr, "%s self-check FAILED: feature file row or header is malformed\n", kTag);
            return false;
        }
        std::array<double, kPoseValues> row{};
        double expect[kModelInputs] = {};
        bool ok = true;
        for (std::size_t k = 0; k < kPoseValues; ++k) ok = ok && ToDouble(parts[k], row[k]);
        for (std::size_t k = 0; k < kModelInputs; ++k) ok = ok && ToDouble(parts[kPoseValues + k], expect[k]);
        double got[kModelInputs];
        BuildFeatures(row, rig, radius, got);
        for (std::size_t k = 0; k < kModelInputs && ok; ++k) {
            if (std::fabs(got[k] - expect[k]) > 1e-9) ok = false;
        }
        if (!ok) {
            ++failures;
            std::fprintf(stderr, "%s self-check FAILED: feature build differs from the flow's values on row %d\n", kTag, rows);
            return false;
        }
        ++rows;
    }
    std::fprintf(stderr, "%s feature build equals the flow's values on %d rows\n", kTag, rows);
    return rows > 0;
}

int RunSelfCheck(const Args& a) {
    int failures = 0;
    auto check = [&failures](bool ok, const char* what) {
        if (!ok) {
            ++failures;
            std::fprintf(stderr, "%s self-check FAILED: %s\n", kTag, what);
        }
    };

    // Uploads: grouping by view row, kinds, side rule, header.
    const std::vector<std::uint32_t> views{4, 9};
    std::vector<std::vector<Upload>> stall;
    std::vector<std::vector<Upload>> prefetch;
    std::string error;
    const std::string good = "view,tex,mip,side,kind\n4,0,0,512,stall\n4,3,2,128,prefetch\n9,1,1,256,stall\n";
    check(ParseUploads(good, views, 64, 8, 512, stall, prefetch, error), "a valid uploads file parses");
    check(stall.size() == 2 && stall[0].size() == 1 && prefetch[0].size() == 1 && stall[1].size() == 1 && prefetch[1].empty(),
          "uploads split by view row and kind");
    check(UploadBytes(stall[0]) == 512ull * 512ull * 4ull, "bytes are side * side * 4");
    check(!ParseUploads("view,tex,mip,side,kind\n4,0,0,256,stall\n", views, 64, 8, 512, stall, prefetch, error),
          "a side that is not base >> mip is refused");
    check(!ParseUploads("view,tex,mip,side,kind\n5,0,0,512,stall\n", views, 64, 8, 512, stall, prefetch, error),
          "a view outside the view rows is refused");
    check(!ParseUploads("view,tex,mip,side,kind\n4,0,0,512,other\n", views, 64, 8, 512, stall, prefetch, error),
          "a kind other than stall or prefetch is refused");
    check(!ParseUploads("tex,view,mip,side,kind\n4,0,0,512,stall\n", views, 64, 8, 512, stall, prefetch, error),
          "a wrong header is refused");

    // Round order: a permutation, and no arm timed twice in a row across rounds (113's rule).
    std::mt19937 rng(20261313u);
    std::size_t last = kNoArm;
    bool permutation = true;
    bool repeated = false;
    for (int round = 0; round < 50; ++round) {
        const std::size_t before = last;
        std::vector<std::size_t> order(3);
        std::iota(order.begin(), order.end(), std::size_t{0});
        for (int tries = 0; tries < 1000; ++tries) {
            std::shuffle(order.begin(), order.end(), rng);
            if (before == kNoArm || order.front() != before) break;
        }
        last = order.back();
        std::vector<std::size_t> sorted = order;
        std::sort(sorted.begin(), sorted.end());
        if (sorted != std::vector<std::size_t>{0, 1, 2}) permutation = false;
        if (before != kNoArm && order.front() == before) repeated = true;
    }
    check(permutation, "each round is a permutation of the arms");
    check(!repeated, "no arm is timed twice in a row across rounds");

    // Median and minimum (upper middle).
    std::vector<std::uint64_t> samples{5, 1, 3, 7};
    std::sort(samples.begin(), samples.end());
    check(samples[samples.size() / 2] == 5 && samples.front() == 1, "upper middle median and minimum");

    // Forward, hand case: inputs 1, hidden 1 (w 2, b -1), output 1 (w 3, b 0.5). Layout: w0t[i*hid+j], w1t[j*out+k].
    Net hand;
    hand.in = 1;
    hand.hid = 1;
    hand.out = 1;
    hand.w0t = {2.0f};
    hand.b0 = {-1.0f};
    hand.w1t = {3.0f};
    hand.b1 = {0.5f};
    std::vector<float> hidden(1), z(1), out(1);
    const float x1 = 1.0f;
    ForwardF(hand, &x1, hidden.data(), z.data(), out.data());
    check(std::fabs(out[0] - 1.0 / (1.0 + std::exp(-3.5))) < 1e-6, "forward, hand case x = 1");
    const float x0 = 0.0f;
    ForwardF(hand, &x0, hidden.data(), z.data(), out.data());
    check(std::fabs(out[0] - 1.0 / (1.0 + std::exp(-0.5))) < 1e-6, "forward, hand case x = 0 (ReLU)");

    // Plan step, toy: 2 textures x 2 mips, bytes 4 (mip 0) and 1 (mip 1), budget 5. Sorted: 0.9, 0.5 (does not fit), 0.1, 0.
    const double toyScore[4] = {0.9, 0.1, 0.5, 0.0};
    const double toyBytes[2] = {4.0, 1.0};
    std::vector<std::uint8_t> toyPlan;
    std::vector<std::uint32_t> order;
    PlanStep(toyScore, 4, toyBytes, 2, 5.0, toyPlan, order);
    check(toyPlan == std::vector<std::uint8_t>({1, 1, 0, 0}), "plan step on the toy: budget skip and score order");
    const double tieScore[2] = {0.5, 0.5};
    const double tieBytes[2] = {1.0, 1.0};
    std::vector<std::uint8_t> tiePlan;
    PlanStep(tieScore, 2, tieBytes, 2, 1.0, tiePlan, order);
    check(tiePlan == std::vector<std::uint8_t>({0, 1}), "ties go to the coarser mip (the higher index) first");

    // Plan step against a full sort (the reference), on a deterministic score array with many ties and a small budget.
    {
        const std::uint32_t mips = 8;
        const std::size_t n = 1000;
        std::vector<double> score(n);
        for (std::size_t idx = 0; idx < n; ++idx) score[idx] = static_cast<double>((idx * 37u) % 11u) / 11.0;
        std::vector<double> bytes(mips);
        for (std::uint32_t m = 0; m < mips; ++m) bytes[m] = static_cast<double>((128u >> m) * (128u >> m) * 4u);
        const double budget = 9000.0;
        std::vector<std::uint32_t> all(n);
        std::iota(all.begin(), all.end(), std::uint32_t{0});
        std::sort(all.begin(), all.end(), [&score, mips](std::uint32_t a, std::uint32_t b) {
            if (score[a] != score[b]) return score[a] > score[b];
            if (a % mips != b % mips) return a % mips > b % mips;
            return a < b;
        });
        std::vector<std::uint8_t> ref(n, 0);
        double used = 0.0;
        for (const std::uint32_t idx : all) {
            if (score[idx] <= 0.0) break;
            if (used + bytes[idx % mips] <= budget) {
                ref[idx] = 1;
                used += bytes[idx % mips];
            }
        }
        std::vector<std::uint8_t> got;
        PlanStep(score.data(), n, bytes.data(), mips, budget, got, order);
        check(got == ref, "partial selection equals the full sort (tie order included)");
    }

    // Feedback score, by hand: need of v-1 at (0,0), nothing resident; coarse weights 0.5 and 1.0 for mips 0 and 1.
    const double coarse[2] = {0.5, 1.0};
    const std::uint8_t needPrev[4] = {1, 0, 0, 0};
    const std::uint8_t noResident[4] = {0, 0, 0, 0};
    double fbScore[4] = {0.0, 0.0, 0.0, 0.0};
    FeedbackScore(needPrev, noResident, coarse, 2, 4, fbScore);
    check(fbScore[0] == 3.5 && fbScore[1] == 1.0 && fbScore[2] == 0.5 && fbScore[3] == 1.0, "feedback score by hand");

    // Feature build, hand case: rig at the origin, radius 1; view v-1 at (0,0,2) looking at -z; view v-2 at (0,0,4).
    const double rig[3] = {0.0, 0.0, 0.0};
    const std::array<double, kPoseValues> hand16{0.0, 0.0, 2.0, 0.0, 0.0, -1.0, 0.0, 0.0, 4.0, 0.0, 0.0, -1.0};
    double feat[kModelInputs];
    BuildFeatures(hand16, rig, 1.0, feat);
    const double ln2 = std::log(2.0);
    check(std::fabs(feat[2] - 1.0) < 1e-12 && std::fabs(feat[3] - ln2) < 1e-12 && std::fabs(feat[6] + 1.0) < 1e-12 &&
              std::fabs(feat[7] - 1.0) < 1e-12, "feature build, hand case: pose features of v-1");
    check(std::fabs(feat[11] + ln2) < 1e-12 && std::fabs(feat[8]) < 1e-12, "feature build, hand case: change from v-2");

    // Fast feedback plan step (float32 scores, bucket order) against the reference rule, toy and feedback-like cases.
    {
        std::vector<std::uint8_t> p;
        FastPlan fast;
        const float tieF[2] = {0.5f, 0.5f};
        const double tieB[2] = {1.0, 1.0};
        fast.Reserve(2, 2);
        check(PlanStepFast(tieF, 2, tieB, 2, 1.0, p, fast) && p == std::vector<std::uint8_t>({0, 1}),
              "fast plan step: ties go to the coarser mip (the higher index) first");
        const float budF[4] = {0.9f, 0.1f, 0.5f, 0.0f};
        const double budB[2] = {4.0, 1.0};
        fast.Reserve(4, 2);
        check(PlanStepFast(budF, 4, budB, 2, 5.0, p, fast) && p == std::vector<std::uint8_t>({1, 1, 0, 0}),
              "fast plan step: budget skip and score order");
        const float zeroF[3] = {0.0f, 0.0f, 0.3f};
        const double zeroB[1] = {1.0};
        fast.Reserve(3, 1);
        check(PlanStepFast(zeroF, 3, zeroB, 1, 10.0, p, fast) && p == std::vector<std::uint8_t>({0, 0, 1}),
              "fast plan step: zero scores are never kept");
        std::vector<float> many(kFastMaxValues + 1);
        for (std::size_t idx = 0; idx < many.size(); ++idx) many[idx] = static_cast<float>(idx + 1);
        const double manyB[1] = {1.0};
        fast.Reserve(many.size(), 1);
        check(!PlanStepFast(many.data(), many.size(), manyB, 1, 100.0, p, fast),
              "fast plan step declines more than 64 distinct scores (the fallback runs)");
        const std::uint32_t fmips = 8;
        const std::size_t fn = 1000;
        std::vector<double> fscore(fn);
        std::vector<float> fscoreF(fn);
        for (std::size_t idx = 0; idx < fn; ++idx) {
            const double ip = 3.0 * static_cast<double>((idx / 8u) % 2u) + 2.0 * static_cast<double>((idx / 16u) % 2u);
            fscore[idx] = ip + static_cast<double>(idx % fmips + 1) / static_cast<double>(fmips);
            fscoreF[idx] = static_cast<float>(fscore[idx]);
        }
        std::vector<double> fbytes(fmips);
        for (std::uint32_t m = 0; m < fmips; ++m) fbytes[m] = static_cast<double>((128u >> m) * (128u >> m) * 4u);
        std::vector<std::uint8_t> freference;
        std::vector<std::uint32_t> forder;
        PlanStep(fscore.data(), fn, fbytes.data(), fmips, 9000.0, freference, forder);
        std::vector<std::uint8_t> fgot;
        fast.Reserve(fn, fmips);
        check(PlanStepFast(fscoreF.data(), fn, fbytes.data(), fmips, 9000.0, fgot, fast) && fgot == freference,
              "fast plan step equals PlanStep on feedback-like scores (ties and budget included)");
    }

    if (!a.checkFeatures.empty()) {
        if (!ParseCheckFeatures(a.checkFeatures, failures) && failures == 0) ++failures;
    }

    if (failures == 0) std::fprintf(stderr, "%s self-check ok\n", kTag);
    return failures == 0 ? 0 : 1;
}

// ---- argument parsing -----------------------------------------------------------------------------------------------------

bool ParseArgs(int argc, char** argv, Args& a, std::string& error) {
    for (int i = 1; i < argc; ++i) {
        const std::string arg = argv[i];
        if (arg == "--self-check") {
            a.selfCheck = true;
            continue;
        }
        if (arg == "--allow-battery") {
            a.allowBattery = true;
            continue;
        }
        if (arg == "--plans-only") {
            a.plansOnly = true;
            continue;
        }
        if (i + 1 >= argc) {
            error = arg + " needs a value";
            return false;
        }
        const std::string value = argv[++i];
        std::uint32_t n = 0;
        if (arg == "--view-rows") {
            a.viewRows = value;
        } else if (arg == "--decide-inputs") {
            a.decideInputs = value;
        } else if (arg == "--need-file") {
            a.needFile = value;
        } else if (arg == "--check-features") {
            a.checkFeatures = value;
        } else if (arg == "--out") {
            a.out = value;
        } else if (arg == "--budget") {
            if (!ToDouble(value, a.budget) || a.budget < 0.0) {
                error = "--budget wants a non-negative number of bytes";
                return false;
            }
            a.haveBudget = true;
        } else if (arg == "--arm" || arg == "--uploads" || arg == "--weights") {
            const std::size_t eq = value.find('=');
            if (eq == std::string::npos || eq == 0 || eq + 1 == value.size()) {
                error = arg + " wants NAME=VALUE";
                return false;
            }
            const std::pair<std::string, std::string> item(value.substr(0, eq), value.substr(eq + 1));
            if (arg == "--arm") a.armKinds.push_back(item);
            else if (arg == "--uploads") a.uploads.push_back(item);
            else a.weights.push_back(item);
        } else if (arg == "--textures" || arg == "--mips" || arg == "--base-side" || arg == "--width" || arg == "--height" ||
                   arg == "--warmup" || arg == "--repeats" || arg == "--inner" || arg == "--decide-inner" ||
                   arg == "--order-seed") {
            if (!ToU32(value, n)) {
                error = arg + " wants a whole number";
                return false;
            }
            if (arg == "--textures") a.textures = n;
            else if (arg == "--mips") a.mips = n;
            else if (arg == "--base-side") a.baseSide = n;
            else if (arg == "--width") a.width = n;
            else if (arg == "--height") a.height = n;
            else if (arg == "--warmup") a.warmup = n;
            else if (arg == "--repeats") a.repeats = n;
            else if (arg == "--inner") a.inner = n;
            else if (arg == "--decide-inner") a.decideInner = n;
            else {
                a.orderSeed = n;
                a.haveSeed = true;
            }
        } else {
            error = "unknown argument " + arg;
            return false;
        }
    }
    if (a.selfCheck) return true;
    if (a.viewRows.empty() || a.decideInputs.empty() || a.needFile.empty() || a.out.empty() || a.armKinds.empty()) {
        error = "--view-rows, --decide-inputs, --need-file, --out and at least one --arm are required";
        return false;
    }
    if (!a.haveBudget) {
        error = "--budget is required";
        return false;
    }
    if (a.textures == 0 || a.mips == 0 || a.baseSide == 0) {
        error = "--textures, --mips and --base-side must be positive";
        return false;
    }
    if ((a.baseSide >> (a.mips - 1)) == 0) {
        error = "--base-side is too small for --mips levels";
        return false;
    }
    if (a.decideInner == 0) {
        error = "--decide-inner must be at least 1";
        return false;
    }
    if (a.plansOnly) return true;
    if (a.repeats == 0 || a.width == 0 || a.height == 0) {
        error = "--repeats, --width and --height must be positive";
        return false;
    }
    if (a.inner < kMinInner) {
        error = "--inner must be at least 64 (one timed sample replays the uploads that many times)";
        return false;
    }
    if (!a.haveSeed) {
        error = "--order-seed is required";
        return false;
    }
    return true;
}

// ---- the timed run ------------------------------------------------------------------------------------------------------

std::vector<std::size_t> RoundOrder(std::size_t count, std::mt19937& rng, std::size_t& last) {
    std::vector<std::size_t> order(count);
    std::iota(order.begin(), order.end(), std::size_t{0});
    for (int tries = 0; tries < 1000; ++tries) {
        std::shuffle(order.begin(), order.end(), rng);
        if (count < 2 || last == kNoArm || order.front() != last) break;
    }
    last = order.back();
    return order;
}

double MedianOf(std::vector<double> samples) {
    if (samples.empty()) return 0.0;
    std::sort(samples.begin(), samples.end());
    return samples[samples.size() / 2];
}

std::string GlString(unsigned int name) {
    const unsigned char* s = glGetString(name);
    return s != nullptr ? std::string(reinterpret_cast<const char*>(s)) : std::string("unknown");
}

// One upload list replayed `inner` times, then one glFinish. Returns the steady_clock time of the whole call in ns.
double ReplayNs(const std::vector<Upload>& uploads, const std::vector<unsigned int>& ids, const std::vector<std::uint8_t>& host,
                std::uint32_t inner) {
    const double t0 = NowNs();
    for (std::uint32_t rep = 0; rep < inner; ++rep) {
        for (const Upload& u : uploads) {
            glBindTexture(kGlTexture2D, ids[u.tex]);
            glTexSubImage2D(kGlTexture2D, static_cast<int>(u.mip), 0, 0, static_cast<int>(u.side), static_cast<int>(u.side),
                            kGlRgba, kGlUnsignedByte, host.data());
        }
    }
    glFinish();
    return NowNs() - t0;
}

bool LoadInputs(const Args& a, const std::vector<std::uint32_t>& views, Inputs& in, std::string& error) {
    in.textures = a.textures;
    in.mips = a.mips;
    in.tm = static_cast<std::size_t>(a.textures) * a.mips;
    in.budget = a.budget;
    std::string decideText;
    if (!ReadWholeFile(a.decideInputs, decideText) || !ReadDecideInputs(decideText, views, in.rig, in.radius, in.poses, error)) {
        if (error.empty()) error = "cannot read " + a.decideInputs;
        return false;
    }
    std::vector<std::uint8_t> needBytes;
    if (!ReadBinaryFile(a.needFile, needBytes) || needBytes.size() != views.size() * 2ull * in.tm) {
        error = a.needFile + ": the need file must hold 2 * textures * mips bytes per view row";
        return false;
    }
    in.need = std::move(needBytes);
    for (std::uint32_t m = 0; m < a.mips; ++m) {
        const double side = static_cast<double>(a.baseSide >> m);
        in.bytes.push_back(side * side * static_cast<double>(kBytesPerTexel));
        in.coarse.push_back(static_cast<double>(m + 1) / static_cast<double>(a.mips));
    }
    return true;
}

bool LoadArms(const Args& a, const std::vector<std::uint32_t>& views, std::vector<Arm>& arms, std::string& error) {
    arms.clear();
    arms.reserve(a.armKinds.size());
    for (const auto& [name, kindText] : a.armKinds) {
        Arm arm;
        arm.name = name;
        if (kindText == "feedback") arm.kind = Kind::Feedback;
        else if (kindText == "oracle") arm.kind = Kind::Oracle;
        else if (kindText == "learned") arm.kind = Kind::Learned;
        else if (kindText == "feedback_fast") arm.kind = Kind::FeedbackFast;
        else {
            error = "arm " + name + ": the kind must be feedback, feedback_fast, oracle or learned";
            return false;
        }
        if (!a.plansOnly || arm.kind == Kind::Learned) {
            std::string uploadsPath;
            for (const auto& [uname, upath] : a.uploads) {
                if (uname == name) uploadsPath = upath;
            }
            if (uploadsPath.empty() && !a.plansOnly) {
                error = "arm " + name + " has no --uploads";
                return false;
            }
            if (!uploadsPath.empty()) {
                std::string uploads;
                if (!ReadWholeFile(uploadsPath, uploads)) {
                    error = "cannot read " + uploadsPath;
                    return false;
                }
                if (!ParseUploads(uploads, views, a.textures, a.mips, a.baseSide, arm.stall, arm.prefetch, error)) {
                    error = uploadsPath + ": " + error;
                    return false;
                }
            }
        }
        if (arm.kind == Kind::Learned) {
            std::string weightsPath;
            for (const auto& [wname, wpath] : a.weights) {
                if (wname == name) weightsPath = wpath;
            }
            if (weightsPath.empty() || !LoadNet(weightsPath, a.textures, a.mips, arm.net, error)) {
                if (weightsPath.empty()) error = "arm " + name + " has no --weights";
                return false;
            }
        }
        if (arm.stall.empty()) arm.stall.assign(views.size(), std::vector<Upload>());
        if (arm.prefetch.empty()) arm.prefetch.assign(views.size(), std::vector<Upload>());
        arms.push_back(std::move(arm));
    }
    return true;
}

int WritePlans(const Args& a, const std::vector<Arm>& arms, const std::vector<std::vector<std::array<std::uint32_t, 3>>>& plans,
               const std::vector<std::uint32_t>& views, const std::string& header) {
    std::string text = header;
    char buf[160];
    text += "arm,view,tex,mip\n";
    for (std::size_t k = 0; k < arms.size(); ++k) {
        for (const auto& row : plans[k]) {
            std::snprintf(buf, sizeof buf, "%s,%u,%u,%u\n", arms[k].name.c_str(), static_cast<unsigned int>(row[0]),
                          static_cast<unsigned int>(row[1]), static_cast<unsigned int>(row[2]));
            text += buf;
        }
    }
    const std::string planPath = a.out + "_plans.csv";
    std::ofstream planOut(planPath, std::ios::binary);
    if (!planOut) {
        std::fprintf(stderr, "%s cannot write %s\n", kTag, planPath.c_str());
        return 1;
    }
    planOut << text;
    if (!planOut) {
        std::fprintf(stderr, "%s write failed for %s\n", kTag, planPath.c_str());
        return 1;
    }
    (void)views;
    return 0;
}

int RunPlansOnly(const Args& a, const std::vector<std::uint32_t>& views, Inputs& in, std::vector<Arm>& arms) {
    Scratch scratch;
    scratch.Reserve(in.tm, 1u, 1u, in.mips);
    std::vector<std::vector<std::array<std::uint32_t, 3>>> plans(arms.size());
    for (std::size_t k = 0; k < arms.size(); ++k) {
        const Arm& arm = arms[k];
        if (arm.kind == Kind::Learned) scratch.Reserve(in.tm, arm.net.hid, arm.net.out, in.mips);
        RunPlanChain(arm, in, views, scratch, plans[k]);
    }
    if (const int rc = CheckFastParity(arms, plans); rc != 0) return rc;
    std::string header = "# nosp_x196_mip_fair plans-only v1\n# decide_inner=" + std::to_string(a.decideInner) + "\n";
    return WritePlans(a, arms, plans, views, header);
}

int RunTool(const Args& a) {
    std::string text, error;
    if (!ReadWholeFile(a.viewRows, text)) {
        std::fprintf(stderr, "%s cannot read %s\n", kTag, a.viewRows.c_str());
        return 2;
    }
    std::vector<std::uint32_t> views;
    if (!ReadViewRows(text, views, error)) {
        std::fprintf(stderr, "%s %s\n", kTag, error.c_str());
        return 2;
    }
    Inputs in;
    if (!LoadInputs(a, views, in, error)) {
        std::fprintf(stderr, "%s %s\n", kTag, error.c_str());
        return 2;
    }
    std::vector<Arm> arms;
    if (!LoadArms(a, views, arms, error)) {
        std::fprintf(stderr, "%s %s\n", kTag, error.c_str());
        return 2;
    }
    if (a.plansOnly) return RunPlansOnly(a, views, in, arms);

    // The plans of every arm, before any timing (no timers): feedback_fast must equal feedback on every row, or nothing is timed.
    std::vector<std::vector<std::array<std::uint32_t, 3>>> plans(arms.size());
    {
        Scratch planScratch;
        planScratch.Reserve(in.tm, 1u, 1u, in.mips);
        for (std::size_t k = 0; k < arms.size(); ++k) {
            if (arms[k].kind == Kind::Learned) planScratch.Reserve(in.tm, arms[k].net.hid, arms[k].net.out, in.mips);
            RunPlanChain(arms[k], in, views, planScratch, plans[k]);
        }
    }
    if (const int rc = CheckFastParity(arms, plans); rc != 0) return rc;

    // Power: a laptop on battery throttles, so the timing refuses to run unless --allow-battery.
    const int powerStart = nosp::tools::AcLineStatus();
    if (powerStart != 1 && !a.allowBattery) {
        std::fprintf(stderr, "%s not on AC power (%s); plug in or pass --allow-battery\n", kTag,
                     powerStart == 0 ? "on battery" : "unknown");
        return 3;
    }

    SetConfigFlags(FLAG_WINDOW_HIDDEN);
    InitWindow(static_cast<int>(a.width), static_cast<int>(a.height), "nosp_x196_mip_fair");
    if (!IsWindowReady()) {
        std::fprintf(stderr, "%s no window or GL context\n", kTag);
        return 1;
    }
    const std::string renderer = GlString(kGlRenderer);
    const std::string vendor = GlString(kGlVendor);

    // The texture pool: every texture allocated with all its mip levels, once, before any timing.
    std::vector<unsigned int> ids(a.textures, 0u);
    glGenTextures(static_cast<int>(a.textures), ids.data());
    for (std::uint32_t t = 0; t < a.textures; ++t) {
        glBindTexture(kGlTexture2D, ids[t]);
        for (std::uint32_t m = 0; m < a.mips; ++m) {
            const int side = static_cast<int>(a.baseSide >> m);
            glTexImage2D(kGlTexture2D, static_cast<int>(m), static_cast<int>(kGlRgba8), side, side, 0, kGlRgba,
                         kGlUnsignedByte, nullptr);
        }
    }
    // The source pixels: one base-size image, read by every upload (a mip of side s reads its first s * s * 4 bytes).
    const std::size_t hostBytes = static_cast<std::size_t>(a.baseSide) * a.baseSide * kBytesPerTexel;
    std::vector<std::uint8_t> host(hostBytes);
    for (std::size_t i = 0; i < hostBytes; ++i) host[i] = static_cast<std::uint8_t>(i * 31u + 7u);

    // Everything the loop needs is sized here: samples (arm by view by round), scratch buffers, the round order.
    std::vector<std::vector<std::vector<Sample>>> samples(
        arms.size(), std::vector<std::vector<Sample>>(views.size(), std::vector<Sample>(a.repeats)));
    Scratch scratch;
    scratch.Reserve(in.tm, 1u, 1u, in.mips);
    for (const Arm& arm : arms) {
        if (arm.kind == Kind::Learned) scratch.Reserve(in.tm, arm.net.hid, arm.net.out, in.mips);
    }
    std::mt19937 rng(a.orderSeed);
    std::size_t last = kNoArm;
    const std::uint32_t rounds = a.warmup + a.repeats;
    const double innerD = static_cast<double>(a.inner);
    const double decideD = static_cast<double>(a.decideInner);
    for (std::uint32_t r = 0; r < rounds; ++r) {
        const std::vector<std::size_t> order = RoundOrder(arms.size(), rng, last);
        for (const std::size_t k : order) {
            const Arm& arm = arms[k];
            // Scratch sized for the largest network of the run (one scratch per run is enough: the output width is tm).
            std::fill(scratch.prev.begin(), scratch.prev.end(), std::uint8_t{0}); // the chain starts with nothing resident
            for (std::size_t i = 0; i < views.size(); ++i) {
                // Gated: the decision, then the stall and prefetch replays (each per replay). No timers inside the decision.
                const double d0 = NowNs();
                for (std::uint32_t rep = 0; rep < a.decideInner; ++rep) DecideOnce(arm, i, in, scratch.prev.data(), scratch);
                const double d1 = NowNs();
                const double stallNs = ReplayNs(arm.stall[i], ids, host, a.inner) / innerD;
                const double prefetchNs = ReplayNs(arm.prefetch[i], ids, host, a.inner) / innerD;
                // Not gated: the same decision with timers, on the same previous plan (its own plan buffer).
                DecideTimes t;
                for (std::uint32_t rep = 0; rep < a.decideInner; ++rep) {
                    DecideProfiled(arm, i, in, scratch.prev.data(), scratch, t);
                }
                if (r >= a.warmup) {
                    Sample& s = samples[k][i][r - a.warmup];
                    s.decide = (d1 - d0) / decideD;
                    s.feature = t.feature / decideD;
                    s.forward = t.forward / decideD;
                    s.score = t.score / decideD;
                    s.plan = t.plan / decideD;
                    s.stall = stallNs;
                    s.prefetch = prefetchNs;
                    s.sum = s.decide + s.stall;
                }
                // The plan of this view is the one the gated decision wrote into cur: it is the next view's previous plan.
                scratch.prev.swap(scratch.cur);
            }
        }
    }

    const int powerEnd = nosp::tools::AcLineStatus();
    if (powerEnd != 1 && !a.allowBattery) {
        std::fprintf(stderr, "%s power ended %s; the timings are not reported\n", kTag,
                     powerEnd == 0 ? "on battery" : "unknown");
        glDeleteTextures(static_cast<int>(a.textures), ids.data());
        CloseWindow();
        return 3;
    }

    // The plans were computed before the timing (above) and are written below; no plan is computed inside the timed run.

    // One key per header line, so the flow can read every value with a split on the first '='.
    std::string csv = "# nosp_x196_mip_fair v1\n";
    char buf[1024];
    csv += "# renderer=" + renderer + "\n";
    csv += "# vendor=" + vendor + "\n";
    std::snprintf(buf, sizeof buf, "# power_start=%d\n# power_end=%d\n# allow_battery=%d\n", powerStart, powerEnd,
                  a.allowBattery ? 1 : 0);
    csv += buf;
    std::snprintf(buf, sizeof buf, "# order_seed=%u\n# warmup=%u\n# repeats=%u\n# inner=%u\n# decide_inner=%u\n", a.orderSeed,
                  a.warmup, a.repeats, a.inner, a.decideInner);
    csv += buf;
    std::snprintf(buf, sizeof buf, "# width=%u\n# height=%u\n# textures=%u\n# mips=%u\n# base_side=%u\n", a.width, a.height,
                  a.textures, a.mips, a.baseSide);
    csv += buf;
    std::snprintf(buf, sizeof buf, "# budget=%.17g\n# views=%zu\n# arms=%zu\n", a.budget, views.size(), arms.size());
    csv += buf;
    csv += "view,arm,stall_uploads,stall_bytes,prefetch_uploads,prefetch_bytes,decide_ns,feature_ns,forward_ns,score_ns,"
           "plan_ns,stall_ns,prefetch_ns,sum_ns\n";
    for (std::size_t k = 0; k < arms.size(); ++k) {
        for (std::size_t i = 0; i < views.size(); ++i) {
            const auto column = [&samples, k, i](double Sample::*field) {
                std::vector<double> values;
                values.reserve(samples[k][i].size());
                for (const Sample& s : samples[k][i]) values.push_back(s.*field);
                return MedianOf(values);
            };
            std::snprintf(buf, sizeof buf, "%u,%s,%llu,%llu,%llu,%llu,%.3f,%.3f,%.3f,%.3f,%.3f,%.3f,%.3f,%.3f\n",
                          static_cast<unsigned int>(views[i]), arms[k].name.c_str(),
                          static_cast<unsigned long long>(arms[k].stall[i].size()),
                          static_cast<unsigned long long>(UploadBytes(arms[k].stall[i])),
                          static_cast<unsigned long long>(arms[k].prefetch[i].size()),
                          static_cast<unsigned long long>(UploadBytes(arms[k].prefetch[i])), column(&Sample::decide),
                          column(&Sample::feature), column(&Sample::forward), column(&Sample::score), column(&Sample::plan),
                          column(&Sample::stall), column(&Sample::prefetch), column(&Sample::sum));
            csv += buf;
        }
    }
    glDeleteTextures(static_cast<int>(a.textures), ids.data());
    CloseWindow();

    const std::string path = a.out + "_timing.csv";
    std::ofstream out(path, std::ios::binary);
    if (!out) {
        std::fprintf(stderr, "%s cannot write %s\n", kTag, path.c_str());
        return 1;
    }
    out << csv;
    if (!out) {
        std::fprintf(stderr, "%s write failed for %s\n", kTag, path.c_str());
        return 1;
    }
    const std::string header = "# nosp_x196_mip_fair plans v1\n# decide_inner=" + std::to_string(a.decideInner) + "\n";
    if (WritePlans(a, arms, plans, views, header) != 0) return 1;
    std::fprintf(stderr, "%s wrote %s and plans (%zu arms, %zu views, %u timed rounds)\n", kTag, path.c_str(), arms.size(),
                 views.size(), a.repeats);
    return 0;
}

} // namespace

int main(int argc, char** argv) {
    Args a;
    std::string error;
    if (!ParseArgs(argc, argv, a, error)) {
        std::fprintf(stderr, "%s %s\n", kTag, error.c_str());
        PrintUsage();
        return 2;
    }
    if (a.selfCheck) return RunSelfCheck(a);
    return RunTool(a);
}
