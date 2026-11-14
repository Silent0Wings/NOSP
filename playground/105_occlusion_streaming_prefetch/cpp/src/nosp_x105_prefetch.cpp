// nosp_x105_prefetch - idea 105 (predictive loading of tree nodes for scenes larger than GPU memory): the upload-time tool.
// Plan: .ignore/implementation/plan_occlusion_streaming_prefetch.md, sections 3 and 4. Idea 100's tool, copied and reduced.
// The simulation (scripts/prefetch_core.py) decides WHAT is uploaded; this tool times HOW LONG the GPU takes to take it.
//
//   nosp_x105_prefetch --self-check
//   nosp_x105_prefetch --schedule CSV --budget-bytes B --warmup W --repeats R --order-seed S --out PREFIX
//                      [--no-discrete] [--allow-battery]
//
// The schedule CSV has the header frame,path,policy,kind,bytes (x105_schedule.hpp). Each run (path, policy) replays its
// frames in order. A frame's critical uploads run first, timed; its prefetch uploads are issued once after them, untimed
// (no glFinish, so the next frame's glFinish before its span waits for them). Each
// upload is a glBufferSubData of its bytes (raylib's rlUpdateVertexBuffer) into one of 4 vertex buffers of --budget-bytes
// each, used in turn. Every timed span is steady_clock from before the first upload to after the glFinish, with the finish
// before it outside the span. A critical span replays its uploads kSamplesPerSpan (64) times, so one sample holds enough work
// to outlast the glFinish cost; the reported ns are the span divided by 64 (per single pass). Only the critical path is
// timed (the gate's quantity); prefNs is written as 0. The CPU fill of the source bytes
// is done once, before the rounds.
//
// Rounds: --warmup + --repeats rounds. Each round shuffles the runs with one std::mt19937 stream seeded by --order-seed, so
// no policy keeps a fixed place in the GPU's state. A round's first run never equals the previous round's last run (idea
// 80's order rule; a reshuffle draws from the same stream). The warmup rounds are discarded.
//
// Writes PREFIX_frames.csv: columns frame,path,policy,critical_bytes,prefetch_bytes,critical_ns,prefetch_ns,
// critical_uploads,prefetch_uploads. The ns columns are the median over the --repeats rounds of that frame (per single pass).
// The upload columns count the uploads of nonzero bytes (a 0-byte marker row counts 0). Header lines start with '#'. The
// bytes columns come from the schedule, so the file pairs with the simulation's own counts.
//
// Exit codes: 0 ok, 1 write failure, 2 usage or input error, 3 not on AC power without --allow-battery.
// --no-discrete only records the request in the header. The discrete-GPU exports are compiled in (NOSP_X105_DISCRETE_EXPORTS,
// set by CMake), and the driver reads them when the exe starts, so this binary cannot drop them at run time. The renderer
// line of the header is the record of which GPU drew.

#include "x105_gl_sync.hpp"
#include "x105_schedule.hpp"

#include "PowerStatus.hpp"

#include "raylib.h"
#include "rlgl.h"

#include <algorithm>
#include <array>
#include <chrono>
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <exception>
#include <fstream>
#include <iterator>
#include <random>
#include <set>
#include <span>
#include <string>
#include <vector>

using namespace nosp::x105;

// Hybrid-graphics hints. NvOptimusEnablement and AmdPowerXpressRequestHighPerformance are read by the NVIDIA and AMD
// drivers when the exe starts (the same exports as idea 100's tool). They are compiled in only when CMake sets
// NOSP_X105_DISCRETE_EXPORTS to 1, which is the default.
#if !defined(NOSP_X105_DISCRETE_EXPORTS)
#define NOSP_X105_DISCRETE_EXPORTS 0
#endif
#if NOSP_X105_DISCRETE_EXPORTS && defined(_WIN32)
extern "C" {
__declspec(dllexport) unsigned long NvOptimusEnablement = 1;
__declspec(dllexport) int AmdPowerXpressRequestHighPerformance = 1;
}
constexpr int kDiscreteExportsCompiled = 1;
#else
constexpr int kDiscreteExportsCompiled = 0;
#endif

namespace {

constexpr const char* kTag = "[x105_prefetch]";
constexpr std::size_t kRingBuffers = 4;          ///< vertex buffers the uploads rotate through
constexpr int kWindowSide = 64;                  ///< the hidden window only provides a GL context
constexpr std::uint64_t kMaxBudget = 2147483647; ///< rlLoadVertexBuffer takes an int size
constexpr std::size_t kSamplesPerSpan = 64;      ///< a timed span replays its uploads this many times (at least 64)

// ---- arguments -----------------------------------------------------------------------------------------

struct Args {
    bool selfCheck = false;
    bool noDiscrete = false;
    bool allowBattery = false;
    std::set<std::string> given; ///< every value flag that appeared, for the required-argument checks
    std::string schedulePath;
    std::string outPrefix;
    std::uint64_t budgetBytes = 0; ///< the ring buffer size, and the largest single upload
    std::uint32_t warmup = 0;
    std::uint32_t repeats = 0;
    std::uint32_t orderSeed = 0;
};

void Usage() {
    std::fprintf(stderr,
                 "usage: nosp_x105_prefetch --self-check\n"
                 "       nosp_x105_prefetch --schedule CSV --budget-bytes B --warmup W --repeats R --order-seed S --out PREFIX\n"
                 "                        [--no-discrete] [--allow-battery]\n"
                 "exit codes: 0 ok, 1 write failure, 2 usage or input error, 3 not on AC power without --allow-battery\n");
}

bool Bad(const std::string& flag, const char* what) {
    std::fprintf(stderr, "%s %s needs %s\n", kTag, flag.c_str(), what);
    return false;
}

bool SetArg(const std::string& flag, const std::string& v, Args& a) {
    if (flag == "--schedule") { a.schedulePath = v; return true; }
    if (flag == "--out") { a.outPrefix = v; return true; }
    if (flag == "--budget-bytes") {
        std::uint64_t b = 0;
        if (!ParseU64(v, b) || b == 0 || b > kMaxBudget) return Bad(flag, "an integer in 1..2147483647");
        a.budgetBytes = b;
        return true;
    }
    std::uint32_t u = 0;
    if (!ParseU32(v, u)) return Bad(flag, "a non-negative integer");
    if (flag == "--warmup") { a.warmup = u; return true; }
    if (flag == "--order-seed") { a.orderSeed = u; return true; }
    if (flag == "--repeats") {
        if (u == 0) return Bad(flag, "an integer > 0");
        a.repeats = u;
        return true;
    }
    return Bad(flag, "a known flag");
}

bool ParseArgs(int argc, char** argv, Args& a) {
    static const char* const kValueFlags[] = {"--schedule", "--budget-bytes", "--warmup", "--repeats", "--order-seed",
                                              "--out"};
    for (int i = 1; i < argc; ++i) {
        const std::string arg = argv[i];
        if (arg == "--help" || arg == "-h") return false;
        if (arg == "--self-check") { a.selfCheck = true; continue; }
        if (arg == "--no-discrete") { a.noDiscrete = true; continue; }
        if (arg == "--allow-battery") { a.allowBattery = true; continue; }
        const bool known = std::any_of(std::begin(kValueFlags), std::end(kValueFlags),
                                       [&arg](const char* f) { return arg == f; });
        if (!known) {
            std::fprintf(stderr, "%s unknown argument: %s\n", kTag, arg.c_str());
            return false;
        }
        if (i + 1 >= argc) {
            std::fprintf(stderr, "%s %s needs a value\n", kTag, arg.c_str());
            return false;
        }
        const std::string v = argv[++i];
        a.given.insert(arg);
        if (!SetArg(arg, v, a)) return false;
    }
    return true;
}

bool Need(const Args& a, const char* flag) {
    if (a.given.count(flag) != 0) return true;
    std::fprintf(stderr, "%s %s is required\n", kTag, flag);
    return false;
}

bool ValidateArgs(const Args& a) {
    if (a.selfCheck) return true;
    bool ok = true;
    for (const char* f : {"--schedule", "--budget-bytes", "--warmup", "--repeats", "--order-seed", "--out"}) {
        ok = Need(a, f) && ok;
    }
    return ok;
}

// ---- file helpers --------------------------------------------------------------------------------------

bool ReadFileText(const std::string& path, std::string& text, std::string& err) {
    std::ifstream in(path, std::ios::binary);
    if (!in) {
        err = "cannot open " + path;
        return false;
    }
    text.assign(std::istreambuf_iterator<char>(in), std::istreambuf_iterator<char>());
    return true;
}

bool WriteText(const std::string& path, const std::string& text) {
    std::FILE* f = std::fopen(path.c_str(), "wb");
    if (f == nullptr) {
        std::fprintf(stderr, "%s cannot write %s\n", kTag, path.c_str());
        return false;
    }
    const bool wrote = std::fwrite(text.data(), 1, text.size(), f) == text.size();
    const bool closed = std::fclose(f) == 0;
    if (!(wrote && closed)) {
        std::fprintf(stderr, "%s failed writing %s\n", kTag, path.c_str());
        return false;
    }
    return true;
}

// ---- raylib and GL owners (created after the schedule is read, destroyed before CloseWindow) ----------------

/// Hidden window with a current GL context. Its destructor is the last resource released.
class RaylibWindow {
public:
    RaylibWindow(int width, int height) {
        SetConfigFlags(FLAG_WINDOW_HIDDEN);
        InitWindow(width, height, "nosp_x105_prefetch");
    }
    ~RaylibWindow() {
        if (IsWindowReady()) CloseWindow();
    }
    RaylibWindow(const RaylibWindow&) = delete;
    RaylibWindow& operator=(const RaylibWindow&) = delete;
};

/// The ring of GPU vertex buffers the uploads rotate through (strict RAII: rlUnloadVertexBuffer while the window is alive).
/// Every buffer holds the full budget, so any single upload fits in any of them.
class UploadRing {
public:
    UploadRing() = default;
    ~UploadRing() { Release(); }
    UploadRing(const UploadRing&) = delete;
    UploadRing& operator=(const UploadRing&) = delete;

    /// Creates kRingBuffers buffers of \p bytes each, with no initial data. False when the GPU refuses one.
    [[nodiscard]] bool Init(std::uint64_t bytes) {
        for (unsigned int& id : ids_) {
            id = rlLoadVertexBuffer(nullptr, static_cast<int>(bytes), true);
            if (id == 0) {
                Release();
                return false;
            }
        }
        return true;
    }

    /// glBufferSubData of \p bytes from \p data into the next buffer of the ring, at offset 0.
    void Upload(const void* data, std::uint64_t bytes) noexcept {
        rlUpdateVertexBuffer(ids_[next_], data, static_cast<int>(bytes), 0);
        next_ = (next_ + 1) % kRingBuffers;
    }

private:
    void Release() noexcept {
        for (unsigned int& id : ids_) {
            if (id != 0 && IsWindowReady()) rlUnloadVertexBuffer(id);
            id = 0;
        }
    }
    std::array<unsigned int, kRingBuffers> ids_{};
    std::size_t next_ = 0;
};

// ---- the timed replay ----------------------------------------------------------------------------------

/// Uploads \p sizes into \p ring from \p source (the first bytes of it), kSamplesPerSpan times over, then waits for the GPU.
/// Returns the nanoseconds of the whole span, from before the first upload to after the glFinish. The glFinish before the
/// first upload is outside the span, so the span holds the uploads alone. An empty list is not timed and reports 0.
std::uint64_t TimeUploads(UploadRing& ring, const void* source, std::span<const std::uint64_t> sizes) noexcept {
    if (sizes.empty()) return 0;
    GlFinish();
    const auto t0 = std::chrono::steady_clock::now();
    for (std::size_t rep = 0; rep < kSamplesPerSpan; ++rep) {
        for (const std::uint64_t bytes : sizes) {
            if (bytes > 0) ring.Upload(source, bytes);
        }
    }
    GlFinish();
    const auto t1 = std::chrono::steady_clock::now();
    return static_cast<std::uint64_t>(std::chrono::duration_cast<std::chrono::nanoseconds>(t1 - t0).count());
}

/// Issues \p sizes once into \p ring with no timer and no wait: the next TimeUploads starts with a glFinish, which waits for
/// them outside its span. Prefetch uploads of a frame use this.
void IssueUploads(UploadRing& ring, const void* source, std::span<const std::uint64_t> sizes) noexcept {
    for (const std::uint64_t bytes : sizes) {
        if (bytes > 0) ring.Upload(source, bytes);
    }
}

/// The number of uploads of nonzero bytes in \p sizes.
std::uint64_t CountUploads(std::span<const std::uint64_t> sizes) noexcept {
    std::uint64_t n = 0;
    for (const std::uint64_t bytes : sizes) n += bytes > 0 ? 1 : 0;
    return n;
}

int Run(const Args& a) {
    std::string text;
    std::string err;
    if (!ReadFileText(a.schedulePath, text, err)) {
        std::fprintf(stderr, "%s %s\n", kTag, err.c_str());
        return 2;
    }
    Schedule sched;
    if (!ReadScheduleText(text, a.budgetBytes, sched, err)) {
        std::fprintf(stderr, "%s schedule %s: %s\n", kTag, a.schedulePath.c_str(), err.c_str());
        return 2;
    }
    const std::size_t runCount = sched.runs.size();
    const std::size_t frameCount = sched.frames.size();
    const std::size_t repeats = a.repeats;
    std::fprintf(stderr, "%s %zu runs, %zu frames, %zu rows, ring of %zu buffers x %llu bytes\n", kTag, runCount, frameCount,
                 sched.rowCount, kRingBuffers, static_cast<unsigned long long>(a.budgetBytes));

    // Power: a laptop on battery throttles about 3x, so the timing refuses to run unless --allow-battery.
    const int powerStart = nosp::tools::AcLineStatus();
    if (powerStart != 1 && !a.allowBattery) {
        std::fprintf(stderr, "%s power: %s -- refusing to time (about 3x throttling); plug in or pass --allow-battery\n",
                     kTag, powerStart == 0 ? "on battery" : "unknown");
        return 3;
    }
    if (a.noDiscrete && kDiscreteExportsCompiled != 0) {
        std::fprintf(stderr, "%s note: --no-discrete only records the request; this exe still exports the discrete-GPU "
                             "hints (build with NOSP_X105_DISCRETE_EXPORTS=OFF for a binary without them)\n", kTag);
    }

    RaylibWindow window(kWindowSide, kWindowSide);
    if (!IsWindowReady()) {
        std::fprintf(stderr, "%s cannot open the hidden window\n", kTag);
        return 2;
    }
    UploadRing ring; // declared after the window, so it is released first
    const auto budget = static_cast<std::size_t>(a.budgetBytes);
    if (!ring.Init(a.budgetBytes)) {
        std::fprintf(stderr, "%s cannot create the %zu ring buffers of %llu bytes\n", kTag, kRingBuffers,
                     static_cast<unsigned long long>(a.budgetBytes));
        return 2;
    }
    const std::string renderer = GlString(kGlRenderer);
    const std::string vendor = GlString(kGlVendor);
    std::fprintf(stderr, "%s renderer: %s\n", kTag, renderer.c_str());

    // The source bytes are filled once, outside the rounds. Their values do not matter to the GPU's copy cost.
    const std::vector<std::uint8_t> source(budget, std::uint8_t{ 0x5A });

    // Every sample is preallocated: slot = frame * repeats + (round - warmup). The rounds write into them and allocate nothing.
    std::vector<std::uint64_t> critNs(frameCount * repeats, 0);
    std::vector<std::uint64_t> prefNs(frameCount * repeats, 0);
    std::vector<std::size_t> runOrder(runCount);
    std::mt19937 rng(a.orderSeed);
    const std::span<const std::uint64_t> uploads(sched.uploadBytes);
    const std::uint32_t rounds = a.warmup + a.repeats;

    const auto clock0 = std::chrono::steady_clock::now();
    std::size_t prevLast = 0;
    for (std::uint32_t rd = 0; rd < rounds; ++rd) {
        ShuffleIndices(rng, runOrder);
        // Idea 80's order rule: a round's first run is never the previous round's last run (reshuffle from the same stream).
        while (runCount > 1 && rd > 0 && runOrder.front() == prevLast) ShuffleIndices(rng, runOrder);
        prevLast = runOrder.back();
        for (const std::size_t r : runOrder) {
            const RunSpec& run = sched.runs[r];
            for (std::size_t f = run.frameBegin; f < run.frameBegin + run.frameCount; ++f) {
                const FrameSpec& fs = sched.frames[f];
                const std::uint64_t cNs = TimeUploads(ring, source.data(), uploads.subspan(fs.critBegin, fs.critCount));
                IssueUploads(ring, source.data(), uploads.subspan(fs.prefBegin, fs.prefCount)); // untimed, once
                if (rd >= a.warmup) {
                    const std::size_t slot = f * repeats + (rd - a.warmup);
                    critNs[slot] = cNs;
                }
            }
        }
    }
    const double seconds = std::chrono::duration<double>(std::chrono::steady_clock::now() - clock0).count();

    const int powerEnd = nosp::tools::AcLineStatus();
    if (powerEnd != 1 && !a.allowBattery) {
        std::fprintf(stderr, "%s power ended %s; the timings are not reported\n", kTag,
                     powerEnd == 0 ? "on battery" : "unknown");
        return 3;
    }

    // Report (allocates, so it runs after the rounds): per run, per frame, the median over the recorded rounds.
    std::string csv = "# nosp_x105_prefetch v1\n";
    char buf[512];
    csv += "# renderer=" + renderer + "\n# vendor=" + vendor + "\n";
    std::snprintf(buf, sizeof buf, "# discrete_requested=%d discrete_exports_compiled=%d\n", a.noDiscrete ? 0 : 1,
                  kDiscreteExportsCompiled);
    csv += buf;
    std::snprintf(buf, sizeof buf, "# power_start=%d power_end=%d allow_battery=%d\n", powerStart, powerEnd,
                  a.allowBattery ? 1 : 0);
    csv += buf;
    std::snprintf(buf, sizeof buf, "# order_seed=%u\n", a.orderSeed);
    csv += buf;
    std::snprintf(buf, sizeof buf, "# warmup=%u repeats=%u budget_bytes=%llu ring_buffers=%zu samples_per_span=%zu\n", a.warmup,
                  a.repeats, static_cast<unsigned long long>(a.budgetBytes), kRingBuffers, kSamplesPerSpan);
    csv += buf;
    std::snprintf(buf, sizeof buf, "# runs=%zu frames=%zu rows=%zu seconds=%.3f\n", runCount, frameCount, sched.rowCount,
                  seconds);
    csv += buf;
    csv += "frame,path,policy,critical_bytes,prefetch_bytes,critical_ns,prefetch_ns,critical_uploads,prefetch_uploads\n";

    std::vector<double> samples;
    samples.reserve(repeats);
    const double perPass = static_cast<double>(kSamplesPerSpan);
    const auto medianOf = [&samples, repeats, perPass](const std::vector<std::uint64_t>& all, std::size_t f) {
        samples.clear();
        for (std::size_t k = 0; k < repeats; ++k) samples.push_back(static_cast<double>(all[f * repeats + k]) / perPass);
        return Median(samples);
    };
    for (const RunSpec& run : sched.runs) {
        for (std::size_t f = run.frameBegin; f < run.frameBegin + run.frameCount; ++f) {
            const FrameSpec& fs = sched.frames[f];
            const double cMed = medianOf(critNs, f);
            const double pMed = medianOf(prefNs, f);
            const std::uint64_t cUploads = CountUploads(uploads.subspan(fs.critBegin, fs.critCount));
            const std::uint64_t pUploads = CountUploads(uploads.subspan(fs.prefBegin, fs.prefCount));
            std::snprintf(buf, sizeof buf, ",%llu,%llu,%.3f,%.3f,%llu,%llu\n", static_cast<unsigned long long>(fs.criticalBytes),
                          static_cast<unsigned long long>(fs.prefetchBytes), cMed, pMed,
                          static_cast<unsigned long long>(cUploads), static_cast<unsigned long long>(pUploads));
            csv += std::to_string(fs.frame) + "," + run.path + "," + run.policy + buf;
        }
    }

    if (!WriteText(a.outPrefix + "_frames.csv", csv)) return 1;
    std::fprintf(stderr, "%s done: %zu runs, %zu frames, %.3f s, renderer %s\n", kTag, runCount, frameCount, seconds,
                 renderer.c_str());
    return 0;
}

// ---- self-check (no window, no GL) ---------------------------------------------------------------------

int RunToolSelfCheck() {
    int failures = 0;
    const auto expect = [&failures](bool ok, const char* what) {
        if (ok) return;
        ++failures;
        std::fprintf(stderr, "%s self-check FAILED: %s\n", kTag, what);
    };

    // Unsigned parsing: edges, overflow, signs, spaces.
    std::uint64_t u64 = 0;
    std::uint32_t u32 = 0;
    expect(ParseU64("0", u64) && u64 == 0, "0 parses as an unsigned integer");
    expect(ParseU64("18446744073709551615", u64) && u64 == 18446744073709551615ull, "the 64-bit maximum parses");
    expect(!ParseU64("18446744073709551616", u64), "a 64-bit overflow is rejected");
    expect(!ParseU64("", u64), "an empty value is rejected");
    expect(!ParseU64("-1", u64) && !ParseU64("+1", u64), "a signed value is rejected");
    expect(!ParseU64("1 ", u64) && !ParseU64("12a", u64), "a value with a trailing character is rejected");
    expect(ParseU32("4294967295", u32) && u32 == 4294967295u, "the 32-bit maximum parses");
    expect(!ParseU32("4294967296", u32), "a 32-bit overflow is rejected");

    // Schedule lines: the five fields, the kinds, the budget and the frame number.
    const std::uint64_t budget = 4096;
    ScheduleRow row;
    std::string err;
    expect(ParseScheduleLine("3,C:/tmp/a.path,lru_demand,critical,1024", budget, row, err) && row.frame == 3 &&
               row.path == "C:/tmp/a.path" && row.policy == "lru_demand" && row.kind == UploadKind::Critical &&
               row.bytes == 1024,
           "a critical row parses with a drive-letter path");
    expect(ParseScheduleLine("0,p,learned_seed1337,prefetch,0", budget, row, err) && row.kind == UploadKind::Prefetch &&
               row.bytes == 0,
           "a prefetch row with zero bytes parses");
    expect(!ParseScheduleLine("0,p,l,sideways,1", budget, row, err), "an unknown kind is rejected");
    expect(!ParseScheduleLine("0,p,l,critical", budget, row, err), "a row with four fields is rejected");
    expect(!ParseScheduleLine("0,p,l,critical,1,2", budget, row, err), "a row with six fields is rejected");
    expect(!ParseScheduleLine("0,p,l,critical,4097", budget, row, err), "bytes above the ring buffer size are rejected");
    expect(ParseScheduleLine("0,p,l,critical,4096", budget, row, err), "bytes equal to the ring buffer size are accepted");
    expect(!ParseScheduleLine("-1,p,l,critical,1", budget, row, err), "a negative frame is rejected");
    expect(!ParseScheduleLine(",p,l,critical,1", budget, row, err), "an empty frame is rejected");
    expect(!ParseScheduleLine("0,,l,critical,1", budget, row, err), "an empty path is rejected");
    expect(!ParseScheduleLine("0,p,,critical,1", budget, row, err), "an empty policy is rejected");

    // A whole text: comments, CRLF, the header check, grouping into runs and frames, the bytes sums.
    const std::string text = "# a comment\n"
                             "frame,path,policy,kind,bytes\r\n"
                             "0,p1,lru,critical,100\n"
                             "0,p1,lru,prefetch,50\n"
                             "1,p1,lru,critical,0\n"
                             "0,p2,lru,critical,10\n";
    Schedule sched;
    expect(ReadScheduleText(text, budget, sched, err), "a valid schedule text is read");
    expect(sched.runs.size() == 2 && sched.runs[0].path == "p1" && sched.runs[0].frameCount == 2 &&
               sched.runs[1].path == "p2" && sched.runs[1].frameCount == 1,
           "rows group into runs by (path, policy), frames in order");
    expect(sched.frames.size() == 3 && sched.frames[0].criticalBytes == 100 && sched.frames[0].prefetchBytes == 50 &&
               sched.frames[0].critCount == 1 && sched.frames[0].prefCount == 1 && sched.frames[1].criticalBytes == 0,
           "frame sums and upload counts are right");
    expect(sched.uploadBytes.size() == 4 && sched.rowCount == 4, "every row is stored once");

    // Within a frame, critical uploads come first whatever the file order.
    Schedule order;
    expect(ReadScheduleText("frame,path,policy,kind,bytes\n0,p,l,prefetch,7\n0,p,l,critical,3\n", budget, order, err) &&
               order.uploadBytes.size() == 2 && order.uploadBytes[0] == 3 && order.uploadBytes[1] == 7 &&
               order.frames[0].critCount == 1 && order.frames[0].prefCount == 1,
           "critical uploads precede prefetch uploads within a frame");

    // A header that is not exact, a missing header, no rows, and a bad line named by its number.
    expect(!ReadScheduleText("frame,path,kind,policy,bytes\n0,p,critical,l,1\n", budget, sched, err),
           "a wrong header is rejected");
    expect(!ReadScheduleText("0,p,l,critical,1\n", budget, sched, err), "a schedule without the header is rejected");
    expect(!ReadScheduleText("frame,path,policy,kind,bytes\n", budget, sched, err), "a schedule with no rows is rejected");
    expect(!ReadScheduleText("frame,path,policy,kind,bytes\n0,p,l,critical,1\n0,p,l,bogus,1\n", budget, sched, err) &&
               err.find("line 3") != std::string::npos,
           "a bad row is rejected and named by its line");
    expect(ReadScheduleText("frame,path,policy,kind,bytes\n0,p,l,critical,5", budget, sched, err) && sched.rowCount == 1,
           "a schedule without a final newline is read");

    // The order rule: a permutation each round, and the same seed gives the same order.
    std::mt19937 rngA(20261113u);
    std::mt19937 rngB(20261113u);
    std::vector<std::size_t> ordA(10);
    std::vector<std::size_t> ordB(10);
    bool permutation = true;
    bool same = true;
    for (int r = 0; r < 200; ++r) {
        ShuffleIndices(rngA, ordA);
        ShuffleIndices(rngB, ordB);
        if (ordA != ordB) same = false;
        std::vector<std::size_t> sorted = ordA;
        std::sort(sorted.begin(), sorted.end());
        for (std::size_t k = 0; k < sorted.size(); ++k) {
            if (sorted[k] != k) permutation = false;
        }
    }
    expect(permutation, "every shuffled round is a permutation of the runs");
    expect(same, "the same seed gives the same round order");

    // The median: empty, odd, even.
    std::vector<double> m;
    expect(Median(m) == 0.0, "the median of nothing is 0");
    m = { 3.0, 1.0, 2.0 };
    expect(Median(m) == 2.0, "the median of an odd count is the middle value");
    m = { 4.0, 1.0, 3.0, 2.0 };
    expect(Median(m) == 2.5, "the median of an even count is the mean of the two middle values");

    if (failures == 0) std::fprintf(stderr, "%s self-check ok\n", kTag);
    return failures == 0 ? 0 : 2;
}

} // namespace

int main(int argc, char** argv) {
    Args args;
    if (!ParseArgs(argc, argv, args) || !ValidateArgs(args)) {
        Usage();
        return 2;
    }
    try {
        if (args.selfCheck) return RunToolSelfCheck();
        return Run(args);
    } catch (const std::exception& e) {
        std::fprintf(stderr, "%s %s\n", kTag, e.what());
        return 2;
    }
}
