// NOSPNeuralIndexDemo: the neural-index demo on canonical-bunny instances
// (neural-index-demo-bunny-instances). Retires the 500 synthetic random boxes:
// the scene is now the canonical Stanford Bunny instanced through
// nosp::benchmark::GenerateScene, every visible instance draws the real bunny,
// the HUD names the partitioner honestly ("dominant-axis heuristic, no
// network"), and the parity check is set-exact (|A △ B|) against
// BruteForceIndex.
//
// Controls:
//   SPACE  : pause/resume the orbit
//   H      : toggle help
//   G      : toggle wireframe (culled instances drawn as dim AABBs)
//   TAB    : toggle view-depth slicing mode
//   D      : cycle the scene distribution (refused while the Oracle is active)
//   C      : toggle 1k <-> 10k instances (refused while the Oracle is active)
//   P      : cycle the predictor DominantAxis <-> NOSPOracle. The Oracle is
//            available only with --labels, and only for the scene the labels
//            were made from; otherwise P says so on screen and changes nothing.
//   [ / ]  : decrease / increase view-depth split t
//   R      : reset camera
//
// CLI (every flag takes exactly one value; an unknown flag, a missing value or
// a value with trailing junk such as "12abc" exits 3 before any window opens):
//   --smoke FRAMES        render FRAMES frames, then clean-exit and print "SMOKE OK".
//   --bench-frames N      60 warm-up frames, then time N frames with vsync off and
//                         print the phase report after the window closes:
//                         set-view, index query, oracle query, compare, draw
//                         submit, [gpu draw], present, total frame.
//                         Every bench frame also runs the bench-only no-cull
//                         DrawMesh loop ("Draw All"), so Total Frame and Forced
//                         Sync include it; the report labels this and prints an
//                         estimate of the interactive frame without it.
//   --instances 1000|10000   scene size at start-up (default 1000). The scene is
//                         the canonical bunny instanced by BuildBunnyInstanceScene
//                         with its GAUSSIAN_CLUSTER default (seed 20261006, extent
//                         20); a .nospinst for it is made with
//                         `nosp_instance_label --distribution gaussian`.
//   --labels FILE         a .nospinst file (nosp_instance_label). Loads the labels
//                         and makes the NOSPOracle predictor available (P key).
//                         Unreadable or corrupt files exit 3.
//   --predictor dominant|oracle   predictor at start-up (default dominant).
//                         oracle needs --labels and a matching scene, else exit 3.
//   --view-depth on|off   view-depth slicing at start-up (default off).
//   --path orbit|flythrough|pan   camera path (default orbit; flythrough is an
//                         interior spline through the densest k-means cells,
//                         pan a fixed narrow-FOV sweep; both cull, orbit is the
//                         see-everything baseline).
//   --fov DEG             camera FOV in degrees (1..179); defaults per path:
//                         orbit 45, flythrough 35 (clamped to the designed
//                         30-45 band), pan 30.
//   --draw-cap N|all      max bunny DrawMesh calls per frame (default 2000).
//   --bench-gpu off|timer|finish   bench only (default off; plan_gpu_timer_queries_demo.md).
//                         timer : non-blocking GL_TIMESTAMP markers at the render
//                                 pass boundaries (clear / grid / bunnies / no-cull
//                                 bunnies / sub-volumes / HUD, plus an empty
//                                 baseline interval) in an 8-frame query ring,
//                                 read 2 or more frames late. Prints a GPU table:
//                                 per-pass times, the in-frame sum and the GPU
//                                 frame period t0(n+1) - t0(n). Exits 3 when timer
//                                 queries are unavailable.
//                         finish: flush + glFinish() before and after the bunny
//                                 draws. "Forced Sync" is forced-sync completion
//                                 latency, NOT GPU execution time, and the two
//                                 sync points make Total Frame incomparable with
//                                 an off run.
//                         on    : alias of finish (older command lines).
//   Diagnostic flags (plan_frame_plateau_diagnosis.md; none changes a default path,
//   every one is inert unless passed; Total Frame under them is NOT a benchmark row):
//   --swap-interval 0|1   glfwSwapInterval via raylib's FLAG_VSYNC_HINT (1 = forced
//                         vsync contrast run; 0 = the default made explicit).
//   --fullscreen on|off   ToggleFullscreen after InitWindow; the report logs
//                         IsWindowFullscreen() and the render size.
//   --phase-finish on|off bench only, exclusive with --bench-gpu: glFinish after
//                         each CPU phase; the wait is printed per phase and is
//                         NOT added to the existing phase rows.
//   --frame-histogram PATH   bench only: at exit writes PATH (0.5 ms bins of Total
//                         Frame + counts near 16.7 / 33.3 ms) and PATH.frames.csv
//                         (per-frame Total Frame, CPU-phase sum, gap).
//   --gpu-load N          0..1000 synthetic full-screen quads per frame into an
//                         off-screen target (GPU-clock scaling test).
//   --shot-frame K --shot PATH   after drawing frame K (0-based), write the frame
//                         to PATH (full path honoured). The FPS counter is not
//                         drawn on that frame so a --smoke shot and a
//                         --bench-frames shot of the same frame can be compared.
// Exit codes: 0 ok, 2 canonical bunny unavailable, 3 bad CLI, unreadable or
// mismatched labels, or GPU timer queries unavailable.

#include "nosp/spatial/DominantAxisIndex.hpp" // the demo's view-driven split is the baseline heuristic (NOSPNeuralIndex needs a predictor)
#include "nosp/spatial/InstanceCullingLabeler.hpp" // .nospinst reader, SceneFingerprint
#include "nosp/spatial/OracleSplitPredictor.hpp"   // NOSPOracleIndex: nearest labelled pose's argmin split
#include "nosp/spatial/SpatialIndex.hpp"
#include "nosp/spatial/PartitionConfigSchema.hpp"
#include "nosp/camera/OrbitRig.hpp"
#include "nosp/render/FrustumExtractor.hpp"
#include "nosp/render/MeshAsset.hpp"
#include "NeuralIndexDemoScene.hpp"
#include "FrameDiagnostics.hpp"

#if defined(__GNUC__)
#pragma GCC diagnostic push
#pragma GCC diagnostic ignored "-Wall"
#pragma GCC diagnostic ignored "-Wextra"
#pragma GCC diagnostic ignored "-Wmissing-field-initializers"
#endif
#include "raylib.h"
#include "raymath.h"
#include "rlgl.h"
#if defined(__GNUC__)
#pragma GCC diagnostic pop
#endif

#include <algorithm>
#include <array>
#include <charconv>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <filesystem>
#include <memory>
#include <numeric>
#include <span>
#include <string>
#include <string_view>
#include <system_error>
#include <vector>

// glFinish is OpenGL 1.1, exported by the system GL library raylib already links
// (opengl32 on Windows). Declared here rather than through <GL/gl.h> so the
// Windows headers (which collide with raylib's CloseWindow/Rectangle) stay out.
#if defined(_WIN32)
#define NOSP_GLAPI __stdcall
extern "C" __declspec(dllimport) void __stdcall glFinish(void);
extern "C" __declspec(dllimport) const unsigned char* __stdcall glGetString(unsigned int name);
#else
#define NOSP_GLAPI
extern "C" void glFinish(void);
extern "C" const unsigned char* glGetString(unsigned int name);
#endif

// -DNOSP_DEMO_PREFER_DISCRETE_GPU=ON (off by default): ask hybrid-graphics
// drivers (NVIDIA Optimus, AMD PowerXpress) for the discrete GPU. Off, the
// driver picks (usually the integrated GPU), so a default build's numbers
// stay comparable; the report prints GL_RENDERER either way.
#if defined(NOSP_PREFER_DISCRETE_GPU) && defined(_WIN32)
extern "C" {
__declspec(dllexport) unsigned long NvOptimusEnablement = 1;
__declspec(dllexport) int AmdPowerXpressRequestHighPerformance = 1;
}
#endif

// The timer-query entry points are core in the OpenGL 3.3 context raylib
// creates, but opengl32 only exports GL 1.1, so they are loaded at run time
// through GLFW, which raylib links statically (same declaration as glfw3.h).
extern "C" void (*glfwGetProcAddress(const char* procname))(void);

using namespace nosp::spatial;
using namespace nosp::camera;
using nosp::benchmark::SceneDistribution;
using nosp::benchmark::SceneSpec;

namespace {

/// Per-frame phase samples, one vector per phase, each reserved to the bench
/// frame count before the loop so recording never allocates.
enum class Phase : std::size_t {
    SetView,      ///< activeIndex->SetView: the per-frame view-dependent re-partition
    IndexQuery,   ///< NOSPNeuralIndex::Query only
    OracleQuery,  ///< BruteForceIndex::Query only (the parity oracle, not the index)
    Compare,      ///< sort both visible sets + set-exact comparison
    DrawSubmit,   ///< CPU time of the capped bunny DrawMesh loop (GPU time excluded)
    DrawAll,      ///< bench only: CPU time of drawing min(instances, cap) bunnies (no culling)
    ForcedSync,   ///< --bench-gpu finish: flush + glFinish around the draws (forced-sync latency)
    Present,      ///< EndDrawing: swap / present / compositor wait
    Total,        ///< top of the loop body to after EndDrawing
    Count
};

constexpr const char* kPhaseNames[] = {
    "Set View", "Index Query", "Oracle Query", "Compare",
    "Draw Submit", "Draw All", "Forced Sync", "Present", "Total Frame",
};
static_assert(sizeof(kPhaseNames) / sizeof(kPhaseNames[0]) ==
              static_cast<std::size_t>(Phase::Count));

struct BenchResults {
    std::vector<double> samples[static_cast<std::size_t>(Phase::Count)];
    // Per recorded frame, summed: how many instances the index returned and how
    // many were actually drawn -- whether the draw cap binds is read from these.
    std::uint64_t visibleSum = 0;
    std::uint64_t drawnSum = 0;
    std::uint64_t cappedFrames = 0;

    // Culling metrics (plan_culling_camera_paths.md Stage 2, Item 2): the
    // visible fraction per recorded frame and the index's precision/recall
    // against the oracle. Precision/recall are 1.0 by construction while
    // parity is exact; they are reported anyway and become meaningful with
    // the learned predictor.
    double visibleFracSum = 0.0;
    double visibleFracMin = 1.0;
    double visibleFracMax = 0.0;
    std::uint64_t visibleFracCount = 0;
    double precisionSum = 0.0;
    double recallSum = 0.0;

    void Reserve(std::size_t n) {
        for (auto& v : samples) v.reserve(n);
    }
    std::vector<double>& operator[](Phase p) { return samples[static_cast<std::size_t>(p)]; }
};

struct Stats {
    double mean, p50, p95, max;
};

/// Nearest-rank percentile on a sorted sample: the value at rank ceil(q * n)
/// (1-based), so p95 of 120 samples is the 114th value and p95 of 20 samples
/// is the 19th, not the maximum.
double NearestRank(const std::vector<double>& sorted, double q) {
    const std::size_t n = sorted.size();
    std::size_t rank = static_cast<std::size_t>(std::ceil(q * static_cast<double>(n)));
    rank = std::clamp<std::size_t>(rank, 1, n);
    return sorted[rank - 1];
}

Stats CalculateStats(std::vector<double>& values) {
    if (values.empty()) return { 0, 0, 0, 0 };
    std::sort(values.begin(), values.end());
    const double sum = std::accumulate(values.begin(), values.end(), 0.0);
    Stats s;
    s.mean = sum / static_cast<double>(values.size());
    s.p50 = NearestRank(values, 0.50);
    s.p95 = NearestRank(values, 0.95);
    s.max = values.back();
    return s;
}

/// Which SplitPredictor drives NOSPNeuralIndex::SetView. DominantAxis is the
/// closed-form heuristic (always available); Oracle is NOSPOracleIndex, which
/// needs --labels and a scene the labels were made from.
enum class PredictorKind { DominantAxis, Oracle };

const char* PredictorKindName(PredictorKind kind) {
    return kind == PredictorKind::Oracle ? "NOSPOracle" : "DominantAxis";
}

/// How long a status message (predictor switch refusals and results) stays on screen.
constexpr double kStatusSeconds = 4.0;

/// --bench-gpu: how (and whether) GPU time is measured in bench mode.
enum class BenchGpu { Off, Timer, Finish };

const char* BenchGpuName(BenchGpu mode) {
    switch (mode) {
        case BenchGpu::Timer: return "timer";
        case BenchGpu::Finish: return "finish";
        case BenchGpu::Off: break;
    }
    return "off";
}

// --- GPU timer queries (--bench-gpu timer; plan_gpu_timer_queries_demo.md) ---
// GL_TIMESTAMP markers (glQueryCounter) at the render-pass boundaries; a pass
// time is t[i+1] - t[i]. No nested GL_TIME_ELAPSED and no glFinish: results
// are read from a ring of kRing frames, 2 or more frames late, only once
// GL_QUERY_RESULT_AVAILABLE says so for every marker of that frame.

constexpr unsigned int kGlTimestamp = 0x8E28;
constexpr unsigned int kGlQueryCounterBits = 0x8864;
constexpr unsigned int kGlQueryResult = 0x8866;
constexpr unsigned int kGlQueryResultAvailable = 0x8867;
constexpr unsigned int kGlVendor = 0x1F00;
constexpr unsigned int kGlRenderer = 0x1F01;
constexpr unsigned int kGlVersion = 0x1F02;

/// Marker positions inside one frame, in submission order.
enum class GpuMark : std::size_t {
    FrameStart,  ///< after BeginDrawing, before the clear
    Clear,       ///< after ClearBackground
    Grid,        ///< after DrawGrid
    Bunnies,     ///< after the culled (visible) bunny DrawMesh loop
    NoCull,      ///< after the bench-only no-cull DrawMesh loop
    SubVolumes,  ///< after wireframe AABBs, sub-volume boxes and EndMode3D
    Hud,         ///< after the HUD and the FPS counter
    Baseline,    ///< empty marker right after Hud: baseline = t(Baseline) - t(Hud)
    Count
};

/// Reported GPU intervals; the first seven are t[i+1] - t[i] of GpuMark.
enum class GpuInterval : std::size_t {
    Clear, Grid, Bunnies, NoCull, SubVolumes, Hud, Baseline,
    InFrame,  ///< t(Hud) - t(FrameStart): GPU time inside one frame
    Period,   ///< t0(n+1) - t0(n): includes present and idle gaps
    Count
};

constexpr const char* kGpuIntervalNames[] = {
    "GPU Clear", "GPU Grid", "GPU Bunnies", "GPU No-Cull", "GPU Sub-Vol",
    "GPU HUD", "GPU Baseline", "GPU In-Frame", "GPU Period",
};
static_assert(sizeof(kGpuIntervalNames) / sizeof(kGpuIntervalNames[0]) ==
              static_cast<std::size_t>(GpuInterval::Count));

/// Probe faults selected by NOSP_GPU_TIMER_FORCE_UNAVAILABLE (CTest / HTP N).
/// Shortcut skips probing entirely (kept for the existing CTest regex);
/// NullEntry and ZeroBits drop the value a real probe would return, so the
/// same refusal branches in GpuTimer::Init report them.
enum class TimerProbeFault { None, Shortcut, NullEntry, ZeroBits };

TimerProbeFault TimerProbeFaultFromEnv() {
    const char* force = std::getenv("NOSP_GPU_TIMER_FORCE_UNAVAILABLE");
    if (force == nullptr) return TimerProbeFault::None;
    if (std::strcmp(force, "1") == 0) return TimerProbeFault::Shortcut;
    if (std::strcmp(force, "null-entry") == 0) return TimerProbeFault::NullEntry;
    if (std::strcmp(force, "zero-bits") == 0) return TimerProbeFault::ZeroBits;
    return TimerProbeFault::None;
}

class GpuTimer {
public:
    static constexpr std::uint64_t kRing = 8;
    static constexpr std::uint64_t kReadLag = 2;
    static constexpr std::size_t kMarks = static_cast<std::size_t>(GpuMark::Count);

    GpuTimer() = default;
    GpuTimer(const GpuTimer&) = delete;
    GpuTimer& operator=(const GpuTimer&) = delete;
    // Deleting queries needs the GL context; after CloseWindow the context
    // (and its queries) is already gone, so only a live window releases here.
    ~GpuTimer() {
        if (IsWindowReady()) Release();
    }

    /// Loads the entry points and creates the query ring. Call with a live
    /// window. On failure `error` names the missing piece and nothing is created.
    bool Init(std::string& error) {
        // Test hooks for the refusal path (HTP N). "1" is a shortcut that
        // skips the probe; "null-entry" and "zero-bits" inject the faults
        // below into the real checks.
        const TimerProbeFault fault = TimerProbeFaultFromEnv();
        if (fault == TimerProbeFault::Shortcut) {
            error = "GPU timer unavailable: forced by NOSP_GPU_TIMER_FORCE_UNAVAILABLE=1";
            return false;
        }
        genQueries_ = reinterpret_cast<PfnGenQueries>(glfwGetProcAddress("glGenQueries"));
        deleteQueries_ = reinterpret_cast<PfnDeleteQueries>(glfwGetProcAddress("glDeleteQueries"));
        queryCounter_ = reinterpret_cast<PfnQueryCounter>(glfwGetProcAddress("glQueryCounter"));
        getQueryObjectiv_ =
            reinterpret_cast<PfnGetQueryObjectiv>(glfwGetProcAddress("glGetQueryObjectiv"));
        getQueryObjectui64v_ =
            reinterpret_cast<PfnGetQueryObjectui64v>(glfwGetProcAddress("glGetQueryObjectui64v"));
        getQueryiv_ = reinterpret_cast<PfnGetQueryiv>(glfwGetProcAddress("glGetQueryiv"));
        // Simulates glfwGetProcAddress("glQueryCounter") returning null.
        if (fault == TimerProbeFault::NullEntry) queryCounter_ = nullptr;
        const struct { bool loaded; const char* name; } required[] = {
            { genQueries_ != nullptr, "glGenQueries" },
            { deleteQueries_ != nullptr, "glDeleteQueries" },
            { queryCounter_ != nullptr, "glQueryCounter" },
            { getQueryObjectiv_ != nullptr, "glGetQueryObjectiv" },
            { getQueryObjectui64v_ != nullptr, "glGetQueryObjectui64v" },
            { getQueryiv_ != nullptr, "glGetQueryiv" },
        };
        for (const auto& r : required) {
            if (!r.loaded) {
                error = std::string("GPU timer unavailable: ") + r.name + " could not be loaded";
                return false;
            }
        }
        int bits = 0;
        getQueryiv_(kGlTimestamp, kGlQueryCounterBits, &bits);
        // Simulates a driver that reports 0 counter bits for GL_TIMESTAMP.
        if (fault == TimerProbeFault::ZeroBits) bits = 0;
        if (bits <= 0) {
            error = "GPU timer unavailable: GL_TIMESTAMP has 0 counter bits";
            return false;
        }
        counterBits_ = bits;
        const auto glString = [](unsigned int name) {
            const unsigned char* s = glGetString(name);
            return s != nullptr ? std::string(reinterpret_cast<const char*>(s)) : std::string("unknown");
        };
        vendor_ = glString(kGlVendor);
        renderer_ = glString(kGlRenderer);
        version_ = glString(kGlVersion);
        genQueries_(static_cast<int>(ids_.size()), ids_.data());
        created_ = true;
        return true;
    }

    bool Active() const { return created_; }

    /// Reserves every sample vector to `frames`, so recording never allocates.
    void Reserve(std::size_t frames) {
        for (auto& v : samples_) v.reserve(frames);
        pollMs_.reserve(frames);
    }

    /// Start of frame `frame` (frames are consecutive from 0): reads every slot
    /// that is at least kReadLag frames old and whose markers are ALL available,
    /// in frame order; if this frame's slot still holds an unread frame, that
    /// read blocks and is counted as a stalled read (expected 0). The CPU cost
    /// of the poll is recorded for recorded frames.
    void BeginFrame(std::uint64_t frame, bool record) {
        const auto t0 = std::chrono::steady_clock::now();
        while (nextToRead_ < issued_ && nextToRead_ + kReadLag <= frame) {
            Slot& slot = slots_[nextToRead_ % kRing];
            if (!AllMarkersAvailable(nextToRead_ % kRing)) break;
            ReadSlot(slot);
        }
        Slot& mine = slots_[frame % kRing];
        while (mine.pending) {
            ++stalledReads_;
            ReadSlot(slots_[nextToRead_ % kRing]);
        }
        const auto t1 = std::chrono::steady_clock::now();
        if (record) pollMs_.push_back(std::chrono::duration<double, std::milli>(t1 - t0).count());

        mine.frame = frame;
        mine.pending = true;
        mine.record = record;
        current_ = frame % kRing;
        issued_ = frame + 1;
    }

    /// Flushes raylib's batch (so batched lines / text land in their own
    /// interval) and writes the timestamp marker `m` of the current frame.
    void Mark(GpuMark m) {
        rlDrawRenderBatchActive();
        queryCounter_(Id(current_, m), kGlTimestamp);
    }

    /// After the loop: reads every pending frame (blocking; not a stall).
    void Drain() {
        while (nextToRead_ < issued_) ReadSlot(slots_[nextToRead_ % kRing]);
    }

    /// Deletes the queries; must run before CloseWindow. Idempotent.
    void Release() {
        if (!created_) return;
        deleteQueries_(static_cast<int>(ids_.size()), ids_.data());
        created_ = false;
    }

    std::vector<double>& operator[](GpuInterval i) { return samples_[static_cast<std::size_t>(i)]; }
    std::vector<double>& PollMs() { return pollMs_; }
    std::uint64_t StalledReads() const { return stalledReads_; }
    std::uint64_t FramesRead() const { return framesRead_; }
    std::uint64_t NonMonotonic() const { return nonMonotonic_; }
    int CounterBits() const { return counterBits_; }
    const std::string& Vendor() const { return vendor_; }
    const std::string& Renderer() const { return renderer_; }
    const std::string& Version() const { return version_; }

private:
    using PfnGenQueries = void(NOSP_GLAPI*)(int, unsigned int*);
    using PfnDeleteQueries = void(NOSP_GLAPI*)(int, const unsigned int*);
    using PfnQueryCounter = void(NOSP_GLAPI*)(unsigned int, unsigned int);
    using PfnGetQueryObjectiv = void(NOSP_GLAPI*)(unsigned int, unsigned int, int*);
    using PfnGetQueryObjectui64v = void(NOSP_GLAPI*)(unsigned int, unsigned int, std::uint64_t*);
    using PfnGetQueryiv = void(NOSP_GLAPI*)(unsigned int, unsigned int, int*);

    struct Slot {
        std::uint64_t frame = 0;
        bool pending = false;
        bool record = false;
    };

    unsigned int Id(std::uint64_t slot, GpuMark m) const {
        return ids_[static_cast<std::size_t>(slot) * kMarks + static_cast<std::size_t>(m)];
    }

    /// True when GL_QUERY_RESULT_AVAILABLE is set for every marker of the ring
    /// slot. Checked per marker, not just on the last one: the spec gives no
    /// guarantee that a later query object becoming available implies that an
    /// earlier one has, so a last-marker check could let ReadSlot block on an
    /// earlier marker. Cost: kMarks availability queries per read attempt.
    bool AllMarkersAvailable(std::uint64_t ringIndex) {
        for (std::size_t m = 0; m < kMarks; ++m) {
            int available = 0;
            getQueryObjectiv_(Id(ringIndex, static_cast<GpuMark>(m)), kGlQueryResultAvailable,
                              &available);
            if (available == 0) return false;
        }
        return true;
    }

    /// Reads one slot (it must be the oldest pending one, nextToRead_) with
    /// GL_QUERY_RESULT, which waits if the result is not ready yet.
    void ReadSlot(Slot& slot) {
        const std::uint64_t ringIndex = slot.frame % kRing;
        std::array<std::uint64_t, kMarks> t{};
        for (std::size_t m = 0; m < kMarks; ++m) {
            getQueryObjectui64v_(Id(ringIndex, static_cast<GpuMark>(m)), kGlQueryResult, &t[m]);
        }
        const auto span = [&](std::uint64_t from, std::uint64_t to) {
            if (to < from) {
                ++nonMonotonic_;
                return 0.0;
            }
            return static_cast<double>(to - from) * 1e-6; // ns -> ms
        };
        if (slot.record) {
            for (std::size_t i = 0; i + 1 < kMarks; ++i) samples_[i].push_back(span(t[i], t[i + 1]));
            (*this)[GpuInterval::InFrame].push_back(
                span(t[static_cast<std::size_t>(GpuMark::FrameStart)],
                     t[static_cast<std::size_t>(GpuMark::Hud)]));
        }
        // The period needs the previous frame's start, which was read just
        // before this one (slots are read strictly in frame order).
        const std::uint64_t start = t[static_cast<std::size_t>(GpuMark::FrameStart)];
        if (slot.record && havePrevStart_ && prevStartFrame_ + 1 == slot.frame) {
            (*this)[GpuInterval::Period].push_back(span(prevStart_, start));
        }
        prevStart_ = start;
        prevStartFrame_ = slot.frame;
        havePrevStart_ = true;

        slot.pending = false;
        ++framesRead_;
        ++nextToRead_;
    }

    PfnGenQueries genQueries_ = nullptr;
    PfnDeleteQueries deleteQueries_ = nullptr;
    PfnQueryCounter queryCounter_ = nullptr;
    PfnGetQueryObjectiv getQueryObjectiv_ = nullptr;
    PfnGetQueryObjectui64v getQueryObjectui64v_ = nullptr;
    PfnGetQueryiv getQueryiv_ = nullptr;

    std::array<unsigned int, kRing * kMarks> ids_{};
    std::array<Slot, kRing> slots_{};
    std::uint64_t current_ = 0;     ///< ring slot of the frame being drawn
    std::uint64_t issued_ = 0;      ///< frames whose markers were issued
    std::uint64_t nextToRead_ = 0;  ///< oldest unread frame
    bool created_ = false;

    std::vector<double> samples_[static_cast<std::size_t>(GpuInterval::Count)];
    std::vector<double> pollMs_;
    std::uint64_t prevStart_ = 0;
    std::uint64_t prevStartFrame_ = 0;
    bool havePrevStart_ = false;
    std::uint64_t stalledReads_ = 0;
    std::uint64_t framesRead_ = 0;
    std::uint64_t nonMonotonic_ = 0;
    int counterBits_ = 0;
    std::string vendor_, renderer_, version_;
};

struct BenchConfig {
    std::uint64_t instances = 0;
    bool viewDepth = false;
    std::size_t drawCap = 0; ///< SIZE_MAX = all
    BenchGpu gpu = BenchGpu::Off;
    int frames = 0;
    const char* path = "orbit"; ///< camera path (--path)
    float fovDeg = 45.0f;       ///< effective camera FOV after per-path defaults
    const char* renderer = "";  ///< GL_RENDERER, so every report names its GPU
    const char* predictor = "DominantAxis"; ///< predictor active when the run ended
};

void PrintBenchReport(BenchResults& res, const BenchConfig& cfg) {
    // The configuration is echoed so a pasted report is self-describing.
    char cap[32];
    if (cfg.drawCap == SIZE_MAX) std::snprintf(cap, sizeof(cap), "all");
    else std::snprintf(cap, sizeof(cap), "%zu", cfg.drawCap);
    std::printf("\n--- BENCHMARK REPORT ---\n");
    std::printf("config: instances=%llu view-depth=%s draw-cap=%s bench-gpu=%s frames=%d path=%s fov=%.1f predictor=%s\n",
                static_cast<unsigned long long>(cfg.instances), cfg.viewDepth ? "on" : "off",
                cap, BenchGpuName(cfg.gpu), cfg.frames, cfg.path, (double)cfg.fovDeg, cfg.predictor);
    std::printf("renderer: %s\n", cfg.renderer);
    std::printf("frames: culled + no-cull (Total Frame, Forced Sync and GPU Period include "
                "the bench-only no-cull loop, \"Draw All\")\n");
    const double frames = static_cast<double>(res.samples[0].size());
    if (frames > 0.0) {
        std::printf("per frame: visible %.1f  drawn %.1f  (cap bound on %llu of %.0f frames)\n",
                    static_cast<double>(res.visibleSum) / frames,
                    static_cast<double>(res.drawnSum) / frames,
                    static_cast<unsigned long long>(res.cappedFrames), frames);
    }
    std::printf("Phase        | Mean (ms) | P50 (ms)  | P95 (ms)  | Max (ms)\n");
    std::printf("-------------|-----------|-----------|-----------|-----------\n");
    for (std::size_t i = 0; i < static_cast<std::size_t>(Phase::Count); ++i) {
        if (static_cast<Phase>(i) == Phase::ForcedSync && cfg.gpu != BenchGpu::Finish) continue;
        const Stats s = CalculateStats(res.samples[i]);
        std::printf("%-12s | %9.4f | %9.4f | %9.4f | %9.4f\n", kPhaseNames[i], s.mean, s.p50,
                    s.p95, s.max);
    }
    std::printf("------------------------\n");
    {
        // 1 % / 0.1 % low and CV of Total Frame (cross-gpu-transfer-benchmark): a pure
        // addition; the rows above are unchanged.
        const auto lows = nosp::spatial::demo::ComputeLowStats(
            res.samples[static_cast<std::size_t>(Phase::Total)]);
        if (lows.n > 0) {
            std::printf("Total Frame lows (n=%zu): 1%% low %.4f ms = %.1f FPS (mean of worst %zu)",
                        lows.n, lows.low1Ms, lows.low1Fps, lows.k1);
            if (lows.low01Valid) {
                std::printf(" | 0.1%% low %.4f ms = %.1f FPS (worst %zu)", lows.low01Ms,
                            lows.low01Fps, lows.k01);
            } else {
                std::printf(" | 0.1%% low n/a (needs >= 1000 frames)");
            }
            std::printf(" | SD %.4f ms CV %.4f\n", lows.sd, lows.cv);
        }
    }

    // Culling summary (plan Stage 2, Item 2): visible fraction, no-cull vs
    // with-cull submission, and index precision/recall against the oracle.
    if (res.visibleFracCount > 0) {
        const double n = static_cast<double>(res.visibleFracCount);
        const double mean = res.visibleFracSum / n;
        std::printf("culling: visible fraction mean %.3f min %.3f max %.3f over %llu frames\n",
                    mean, res.visibleFracMin, res.visibleFracMax,
                    static_cast<unsigned long long>(res.visibleFracCount));
        std::printf("index vs oracle: precision %.4f recall %.4f (mean per frame)\n",
                    res.precisionSum / n, res.recallSum / n);
    }
    if (!res.samples[static_cast<std::size_t>(Phase::DrawAll)].empty()) {
        const Stats sAll = CalculateStats(res.samples[static_cast<std::size_t>(Phase::DrawAll)]);
        const Stats sCull = CalculateStats(res.samples[static_cast<std::size_t>(Phase::DrawSubmit)]);
        const double speedup = sCull.mean > 0.0 ? sAll.mean / sCull.mean : 0.0;
        std::printf("draw no-cull vs with-cull: %.4f vs %.4f ms (speedup %.2fx, same cap)\n",
                    sAll.mean, sCull.mean, speedup);
        // Estimate only: removes the measured CPU no-cull loop from Total Frame.
        const Stats sTotal = CalculateStats(res.samples[static_cast<std::size_t>(Phase::Total)]);
        std::printf("estimate (not measured): interactive Total Frame ~ %.4f ms "
                    "(Total Frame %.4f - Draw All %.4f)\n",
                    sTotal.mean - sAll.mean, sTotal.mean, sAll.mean);
    }
    std::printf("------------------------\n");
}

/// --bench-gpu timer report: per-pass pipelined GPU times plus the frame period.
/// `drawnPerFrame` / `noCullPerFrame` are the DrawMesh counts behind the
/// Bunnies / No-Cull rows (the inputs of the A6 per-draw linearity check).
void PrintGpuTimerReport(GpuTimer& timer, double drawnPerFrame, std::size_t noCullPerFrame) {
    std::printf("\n--- GPU TIMER REPORT (GL_TIMESTAMP markers, read >= %llu frames late) ---\n",
                static_cast<unsigned long long>(GpuTimer::kReadLag));
    std::printf("gpu: vendor=%s renderer=%s version=%s timestamp-bits=%d\n",
                timer.Vendor().c_str(), timer.Renderer().c_str(), timer.Version().c_str(),
                timer.CounterBits());
    std::printf("frames read %llu  recorded %zu  stalled reads %llu  non-monotonic %llu\n",
                static_cast<unsigned long long>(timer.FramesRead()),
                timer[GpuInterval::InFrame].size(),
                static_cast<unsigned long long>(timer.StalledReads()),
                static_cast<unsigned long long>(timer.NonMonotonic()));
    std::printf("draws per frame: bunnies %.1f  no-cull %zu\n", drawnPerFrame, noCullPerFrame);
    std::printf("frames: culled + no-cull (GPU Period includes the bench-only GPU No-Cull pass)\n");
    std::printf("Phase        | Mean (ms) | P50 (ms)  | P95 (ms)  | Max (ms)\n");
    std::printf("-------------|-----------|-----------|-----------|-----------\n");
    for (std::size_t i = 0; i < static_cast<std::size_t>(GpuInterval::Count); ++i) {
        const Stats s = CalculateStats(timer[static_cast<GpuInterval>(i)]);
        std::printf("%-12s | %9.4f | %9.4f | %9.4f | %9.4f\n", kGpuIntervalNames[i], s.mean, s.p50,
                    s.p95, s.max);
    }
    const Stats poll = CalculateStats(timer.PollMs());
    std::printf("%-12s | %9.4f | %9.4f | %9.4f | %9.4f\n", "Poll CPU", poll.mean, poll.p50, poll.p95,
                poll.max);
    std::printf("note: GPU In-Frame is GPU time inside one frame (no present, no idle);\n"
                "      GPU Period = t0(n+1) - t0(n) is the number comparable with Total Frame.\n");
    if (!timer[GpuInterval::Period].empty() && !timer[GpuInterval::NoCull].empty()) {
        // Estimate only: removes the measured GPU no-cull pass from the GPU period.
        const Stats period = CalculateStats(timer[GpuInterval::Period]);
        const Stats noCull = CalculateStats(timer[GpuInterval::NoCull]);
        std::printf("estimate (not measured): interactive GPU frame ~ %.4f ms "
                    "(GPU Period %.4f - GPU No-Cull %.4f)\n",
                    period.mean - noCull.mean, period.mean, noCull.mean);
    }
    std::printf("------------------------\n");
}

/// Whole-string unsigned parse: "12abc", "", "-3" and overflow are rejected.
bool ParseUnsigned(std::string_view text, std::uint64_t& out) {
    if (text.empty()) return false;
    const char* first = text.data();
    const char* last = first + text.size();
    const auto [ptr, ec] = std::from_chars(first, last, out);
    return ec == std::errc() && ptr == last;
}

/// Whole-string float parse (strtof, so all finite formats are accepted) with
/// the same no-trailing-junk rule as ParseUnsigned; NaN/Inf are rejected.
bool ParseFloat(std::string_view text, float& out) {
    if (text.empty()) return false;
    const std::string tmp(text);
    char* end = nullptr;
    const float value = std::strtof(tmp.c_str(), &end);
    if (end != tmp.c_str() + tmp.size()) return false;
    if (!std::isfinite(value)) return false;
    out = value;
    return true;
}

constexpr int kScreenW = 1280;
constexpr int kScreenH = 720;
constexpr std::uint32_t kSeed = 20261006u;
constexpr float kExtent = 20.0f;
constexpr std::uint64_t kSmallInstances = 1000;
constexpr std::uint64_t kLargeInstances = 10000;
constexpr std::size_t kDefaultDrawCap = 2000; // bunny DrawMesh calls per frame (--draw-cap)
constexpr int kBenchWarmupFrames = 60;


// raylib defines MAGENTA but not CYAN in this version; the plan names the NEAR
// sub-volume Cyan and the FAR sub-volume Magenta, so pin Cyan explicitly here.
constexpr Color kCyan = { 0, 255, 255, 255 };

/// Build a raylib `Model` from the unit-sphere bunny triangle soup (flat-normals
/// plus a baked two-light shade, so it renders without any texture or material
/// setup). Uploaded once at startup; drawn per instance via `DrawMesh`.
nosp::render::ModelHandle BuildBunnyGpuModel(std::span<const nosp::spatial::Triangle> tris) {
    if (tris.empty() || !IsWindowReady()) return nosp::render::ModelHandle{};

    const int triCount = static_cast<int>(tris.size());
    Mesh m{};
    m.triangleCount = triCount;
    m.vertexCount = triCount * 3;
    m.vertices = static_cast<float*>(MemAlloc(static_cast<unsigned>(m.vertexCount) * 3u * sizeof(float)));
    m.normals = static_cast<float*>(MemAlloc(static_cast<unsigned>(m.vertexCount) * 3u * sizeof(float)));
    m.colors = static_cast<unsigned char*>(MemAlloc(static_cast<unsigned>(m.vertexCount) * 4u));

    const Vector3 key = Vector3Normalize({ 0.5f, 1.0f, 0.7f });
    const Vector3 fill = Vector3Normalize({ -0.6f, 0.2f, -0.5f });
    for (int t = 0; t < triCount; ++t) {
        const auto& tri = tris[static_cast<std::size_t>(t)];
        const Vector3 p[3] = { tri.v0, tri.v1, tri.v2 };
        const Vector3 n = Vector3Normalize(
            Vector3CrossProduct(Vector3Subtract(p[1], p[0]), Vector3Subtract(p[2], p[0])));
        const float shade = std::min(1.0f, 0.18f + 0.65f * std::fabs(Vector3DotProduct(n, key)) +
                                               0.25f * std::max(0.0f, Vector3DotProduct(n, fill)));
        for (int k = 0; k < 3; ++k) {
            const int i = 3 * t + k;
            m.vertices[3 * i + 0] = p[k].x;
            m.vertices[3 * i + 1] = p[k].y;
            m.vertices[3 * i + 2] = p[k].z;
            m.normals[3 * i + 0] = n.x;
            m.normals[3 * i + 1] = n.y;
            m.normals[3 * i + 2] = n.z;
            m.colors[4 * i + 0] = static_cast<unsigned char>(20.0f + 90.0f * shade);
            m.colors[4 * i + 1] = static_cast<unsigned char>(20.0f + 200.0f * shade);
            m.colors[4 * i + 2] = static_cast<unsigned char>(20.0f + 150.0f * shade);
            m.colors[4 * i + 3] = 255;
        }
    }
    UploadMesh(&m, false);
    Model model = LoadModelFromMesh(m);
    return nosp::render::ModelHandle(model);
}

void DrawSubVolume(const BoundingBox& box, Color color, const Frustum& frustum) {
    const bool intersects = frustum.Intersects(box);
    const Color drawColor = intersects ? color : ColorAlpha(color, 0.2f);
    DrawBoundingBox(box, drawColor);

    if (intersects) {
        const Vector3 center = Vector3Scale(Vector3Add(box.min, box.max), 0.5f);
        const Vector3 size = Vector3Subtract(box.max, box.min);
        DrawCubeV(center, size, ColorAlpha(color, 0.1f));
    }
}

void DrawHUD(const nosp::spatial::demo::DemoScene& scene, SceneDistribution distribution,
             bool showHelp, bool viewDepthMode, PredictorKind predictor, float viewT,
             float splitDist, const nosp::spatial::demo::ParityResult& parity,
             std::size_t visibleCount, std::size_t bruteCount, std::size_t drawnCount,
             std::size_t cappedCount, const char* status) {
    const int panelH = 190;
    DrawRectangle(10, 10, 460, panelH, ColorAlpha(BLACK, 0.6f));
    DrawRectangleLines(10, 10, 460, panelH, GRAY);

    DrawText("NOSP Neural Index Demo", 20, 18, 20, GOLD);

    char buf[192];
    std::snprintf(buf, sizeof(buf), "instances: %zu  dist: %s  seed: %u",
                  scene.instances.size(),
                  nosp::benchmark::SceneDistributionName(distribution), kSeed);
    DrawText(buf, 20, 44, 17, RAYWHITE);

    // "brute-force" is the parity reference (BruteForceIndex), not the predictor.
    std::snprintf(buf, sizeof(buf), "visible: index %zu  brute-force %zu", visibleCount, bruteCount);
    DrawText(buf, 20, 66, 17, SKYBLUE);

    // Honest predictor label (todo finding F8): the active predictor is named
    // as it is; neither has a network.
    const char* predictorLine = predictor == PredictorKind::Oracle
        ? "predictor: NOSPOracle (nearest labelled pose, no network)"
        : "predictor: DominantAxis heuristic (no network)";
    DrawText(predictorLine, 20, 88, 16, GRAY);

    if (viewDepthMode) {
        DrawText("mode: view-aligned depth slicing", 20, 108, 16, SKYBLUE);
    } else {
        std::snprintf(buf, sizeof(buf), "t: %.2f  Split Dist: %.2f", (double)viewT, (double)splitDist);
        DrawText(buf, 20, 108, 16, SKYBLUE);
    }

    const std::size_t diff = parity.SymmetricDifference();
    if (diff == 0) {
        DrawRectangle(20, 130, 210, 26, DARKGREEN);
        DrawText("parity |A^B| = 0", 30, 135, 17, RAYWHITE);
    } else {
        DrawRectangle(20, 130, 250, 26, RED);
        std::snprintf(buf, sizeof(buf), "parity |A^B| = %zu", diff);
        DrawText(buf, 30, 135, 17, RAYWHITE);
    }

    std::snprintf(buf, sizeof(buf), "mesh SHA: %.8s", scene.meshSha256.c_str());
    DrawText(buf, 20, 164, 15, LIGHTGRAY);

    if (cappedCount > 0) {
        std::snprintf(buf, sizeof(buf), "drawing %zu of %zu visible", drawnCount, cappedCount);
        DrawText(buf, 250, 164, 16, YELLOW);
    }

    if (showHelp) {
        DrawRectangle(kScreenW - 400, 10, 390, 260, ColorAlpha(BLACK, 0.6f));
        DrawRectangleLines(kScreenW - 400, 10, 390, 260, GRAY);
        DrawText("CONTROLS", kScreenW - 390, 20, 18, GOLD);
        DrawText("SPACE: Pause Orbit", kScreenW - 390, 50, 16, RAYWHITE);
        DrawText("TAB: Toggle View-Depth Mode", kScreenW - 390, 75, 16, RAYWHITE);
        DrawText("D: Cycle Distribution", kScreenW - 390, 100, 16, RAYWHITE);
        DrawText("C: Toggle 1k / 10k Instances", kScreenW - 390, 125, 16, RAYWHITE);
        DrawText("G: Toggle Wireframe (culled AABBs)", kScreenW - 390, 150, 16, RAYWHITE);
        DrawText("[: Decrease View T", kScreenW - 390, 175, 16, RAYWHITE);
        DrawText("]: Increase View T", kScreenW - 390, 200, 16, RAYWHITE);
        DrawText("R: Reset Camera", kScreenW - 390, 225, 16, RAYWHITE);
        DrawText("P: Cycle Predictor (DominantAxis / Oracle)", kScreenW - 390, 250, 16, RAYWHITE);
    } else {
        DrawText("Press H for Help", kScreenW - 150, 20, 16, GRAY);
    }

    if (status != nullptr) {
        const int width = MeasureText(status, 18) + 24;
        DrawRectangle(10, kScreenH - 44, width, 32, ColorAlpha(BLACK, 0.75f));
        DrawText(status, 22, kScreenH - 38, 18, YELLOW);
    }
}

} // namespace

int main(int argc, char** argv) {
    int smokeFrames = -1;
    int benchFrames = -1;
    std::uint64_t instanceCountArg = kSmallInstances;
    bool viewDepthArg = false;
    std::size_t drawCap = kDefaultDrawCap;
    BenchGpu benchGpu = BenchGpu::Off;
    long long shotFrame = -1;
    std::string shotPath;
    std::string pathArg = "orbit"; ///< orbit | flythrough | pan
    float fovArg = 0.0f;           ///< 0 = unset: each path keeps its designed default
    std::string labelsPath;        ///< --labels: .nospinst file (empty = no Oracle)
    PredictorKind startPredictor = PredictorKind::DominantAxis; ///< --predictor
    nosp::spatial::demo::FrameDiagnosticsOptions diag; ///< diagnostic flags; default = all inert

    // Every flag takes one value; the whole value must parse (no "12abc").
    const auto badCli = [](const char* message, const char* value) {
        std::fprintf(stderr, "Error: %s (got '%s')\n", message, value ? value : "<missing>");
        return 3;
    };
    const auto onOff = [](const char* value, bool& out) {
        if (std::strcmp(value, "on") == 0) { out = true; return true; }
        if (std::strcmp(value, "off") == 0) { out = false; return true; }
        return false;
    };
    for (int i = 1; i < argc; ++i) {
        const char* flag = argv[i];
        const bool known = std::strcmp(flag, "--smoke") == 0 ||
                           std::strcmp(flag, "--bench-frames") == 0 ||
                           std::strcmp(flag, "--instances") == 0 ||
                           std::strcmp(flag, "--view-depth") == 0 ||
                           std::strcmp(flag, "--draw-cap") == 0 ||
                           std::strcmp(flag, "--bench-gpu") == 0 ||
                           std::strcmp(flag, "--path") == 0 ||
                           std::strcmp(flag, "--fov") == 0 ||
                           std::strcmp(flag, "--shot-frame") == 0 ||
                           std::strcmp(flag, "--shot") == 0 ||
                           std::strcmp(flag, "--labels") == 0 ||
                           std::strcmp(flag, "--predictor") == 0 ||
                           std::strcmp(flag, "--swap-interval") == 0 ||
                           std::strcmp(flag, "--fullscreen") == 0 ||
                           std::strcmp(flag, "--phase-finish") == 0 ||
                           std::strcmp(flag, "--frame-histogram") == 0 ||
                           std::strcmp(flag, "--gpu-load") == 0;
        if (!known) return badCli("unknown flag", flag);
        if (i + 1 >= argc) return badCli("flag needs a value", nullptr);
        const char* val = argv[++i];
        std::uint64_t n = 0;
        float f = 0.0f;
        if (std::strcmp(flag, "--smoke") == 0) {
            if (!ParseUnsigned(val, n) || n == 0 || n > 1000000) {
                return badCli("--smoke needs a positive frame count", val);
            }
            smokeFrames = static_cast<int>(n);
        } else if (std::strcmp(flag, "--bench-frames") == 0) {
            if (!ParseUnsigned(val, n) || n == 0 || n > 1000000) {
                return badCli("--bench-frames needs a positive frame count", val);
            }
            benchFrames = static_cast<int>(n);
        } else if (std::strcmp(flag, "--instances") == 0) {
            if (!ParseUnsigned(val, n) || (n != kSmallInstances && n != kLargeInstances)) {
                return badCli("--instances must be 1000 or 10000", val);
            }
            instanceCountArg = n;
        } else if (std::strcmp(flag, "--view-depth") == 0) {
            if (!onOff(val, viewDepthArg)) return badCli("--view-depth must be on or off", val);
        } else if (std::strcmp(flag, "--draw-cap") == 0) {
            if (std::strcmp(val, "all") == 0) {
                drawCap = SIZE_MAX;
            } else if (!ParseUnsigned(val, n) || n == 0 || n > kLargeInstances) {
                return badCli("--draw-cap must be 1..10000 or 'all'", val);
            } else {
                drawCap = static_cast<std::size_t>(n);
            }
        } else if (std::strcmp(flag, "--bench-gpu") == 0) {
            if (std::strcmp(val, "off") == 0) {
                benchGpu = BenchGpu::Off;
            } else if (std::strcmp(val, "timer") == 0) {
                benchGpu = BenchGpu::Timer;
            } else if (std::strcmp(val, "finish") == 0 || std::strcmp(val, "on") == 0) {
                benchGpu = BenchGpu::Finish; // "on" kept as an alias of finish
            } else {
                return badCli("--bench-gpu must be off, timer or finish", val);
            }
        } else if (std::strcmp(flag, "--swap-interval") == 0) {
            if (!nosp::spatial::demo::ParseSwapInterval(val, diag.swapInterval)) {
                return badCli("--swap-interval must be 0 or 1", val);
            }
        } else if (std::strcmp(flag, "--fullscreen") == 0) {
            if (!nosp::spatial::demo::ParseOnOffValue(val, diag.fullscreen)) {
                return badCli("--fullscreen must be on or off", val);
            }
        } else if (std::strcmp(flag, "--phase-finish") == 0) {
            if (!nosp::spatial::demo::ParseOnOffValue(val, diag.phaseFinish)) {
                return badCli("--phase-finish must be on or off", val);
            }
        } else if (std::strcmp(flag, "--frame-histogram") == 0) {
            if (val[0] == '\0') return badCli("--frame-histogram needs a path", val);
            diag.histogramPath = val;
        } else if (std::strcmp(flag, "--gpu-load") == 0) {
            if (!nosp::spatial::demo::ParseGpuLoad(val, diag.gpuLoad)) {
                return badCli("--gpu-load must be an integer 0..1000", val);
            }
        } else if (std::strcmp(flag, "--path") == 0) {
            if (std::strcmp(val, "orbit") != 0 && std::strcmp(val, "flythrough") != 0 &&
                std::strcmp(val, "pan") != 0) {
                return badCli("--path must be orbit, flythrough or pan", val);
            }
            pathArg = val;
        } else if (std::strcmp(flag, "--fov") == 0) {
            if (!ParseFloat(val, f) || f <= 1.0f || f >= 179.0f) {
                return badCli("--fov needs a degree value in (1, 179)", val);
            }
            fovArg = f;
        } else if (std::strcmp(flag, "--shot-frame") == 0) {
            if (!ParseUnsigned(val, n) || n > 1000000) {
                return badCli("--shot-frame needs a frame index", val);
            }
            shotFrame = static_cast<long long>(n);
        } else if (std::strcmp(flag, "--labels") == 0) {
            if (val[0] == '\0') return badCli("--labels needs a .nospinst path", val);
            labelsPath = val;
        } else if (std::strcmp(flag, "--predictor") == 0) {
            if (std::strcmp(val, "dominant") == 0) {
                startPredictor = PredictorKind::DominantAxis;
            } else if (std::strcmp(val, "oracle") == 0) {
                startPredictor = PredictorKind::Oracle;
            } else {
                return badCli("--predictor must be dominant or oracle", val);
            }
        } else { // --shot
            if (val[0] == '\0') return badCli("--shot needs a path", val);
            shotPath = val;
        }
    }
    if ((shotFrame >= 0) != !shotPath.empty()) {
        return badCli("--shot-frame and --shot must be given together", nullptr);
    }
    if (benchGpu != BenchGpu::Off && benchFrames <= 0) {
        return badCli("--bench-gpu only applies with --bench-frames", nullptr);
    }
    if (const char* diagError = nosp::spatial::demo::ValidateDiagnostics(
            diag, benchFrames > 0, benchGpu != BenchGpu::Off)) {
        return badCli(diagError, nullptr);
    }
    if (startPredictor == PredictorKind::Oracle && labelsPath.empty()) {
        std::fprintf(stderr, "Error: --predictor oracle needs --labels <file.nospinst>\n");
        return 3;
    }

    // --labels is read before any window opens: an unreadable or corrupt file
    // is a refusal (exit 3), never a silently missing Oracle. The Oracle is
    // built from the labels; it is used only while the scene matches them.
    std::shared_ptr<const InstanceLabelSet> labels;
    std::unique_ptr<NOSPOracleIndex> oracleIndex;
    if (!labelsPath.empty()) {
        std::string labelError;
        InstanceLabelSet loaded;
        if (!ReadInstanceLabels(labelsPath, loaded, labelError)) {
            std::fprintf(stderr, "Error: --labels %s: %s\n", labelsPath.c_str(), labelError.c_str());
            return 3;
        }
        if (loaded.poses.empty()) {
            std::fprintf(stderr, "Error: --labels %s holds no labelled poses\n", labelsPath.c_str());
            return 3;
        }
        labels = std::make_shared<InstanceLabelSet>(std::move(loaded));
        oracleIndex = std::make_unique<NOSPOracleIndex>(labels);
    }

    InitWindow(kScreenW, kScreenH, "NOSP Neural Index Demo");
    // Read while the context exists; hybrid-graphics laptops can render on
    // either GPU, and a report must say which one it measured.
    const unsigned char* rendererGl = glGetString(kGlRenderer);
    const std::string renderer =
        rendererGl != nullptr ? reinterpret_cast<const char*>(rendererGl) : "unknown";
    if (benchFrames > 0) {
        SetTargetFPS(0);
    } else {
        SetTargetFPS(60);
    }
    // Diagnostic flags (inert unless passed). raylib maps FLAG_VSYNC_HINT to
    // glfwSwapInterval(1) and clearing it to glfwSwapInterval(0).
    if (diag.swapInterval == 1) SetWindowState(FLAG_VSYNC_HINT);
    else if (diag.swapInterval == 0) ClearWindowState(FLAG_VSYNC_HINT);
    if (diag.fullscreen) ToggleFullscreen();
    RenderTexture2D gpuLoadTarget{};
    if (diag.gpuLoad > 0) gpuLoadTarget = LoadRenderTexture(kScreenW, kScreenH);

    // --- Load the canonical bunny once; no synthetic fallback --------------
    std::string error;
    const nosp::spatial::demo::BunnyInstanceMesh bunnyMesh =
        nosp::spatial::demo::LoadBunnyInstanceMesh(error);
    if (!bunnyMesh.ok) {
        std::fprintf(stderr, "NOSP Neural Index Demo: %s\n", error.c_str());
        CloseWindow();
        return 2;
    }
    const nosp::render::ModelHandle bunnyModel = BuildBunnyGpuModel(bunnyMesh.triangles);

    // --- Scene state and the tested window-free builder ---------------------
    // The demo keeps its original GAUSSIAN_CLUSTER default (its frame-parity
    // CTest is pinned to that scene); labels for it come from
    // `nosp_instance_label --distribution gaussian`.
    SceneDistribution distribution = SceneDistribution::GAUSSIAN_CLUSTER;
    std::uint64_t instanceCount = instanceCountArg;

    // Predictors. neuralIndex (DominantAxis) is always there; oracleIndex exists
    // only with --labels. activeIndex is the one SetView / Query / the view-depth
    // calls run on, and it always matches `predictor`.
    DominantAxisIndex neuralIndex;
    BruteForceIndex bruteIndex;
    PredictorKind predictor = PredictorKind::DominantAxis;
    NOSPNeuralIndex* activeIndex = &neuralIndex;
    std::string statusText;   ///< on-screen message for the last predictor / scene key
    double statusUntil = 0.0; ///< GetTime() until which statusText is drawn

    // The camera path: built window-free by NeuralIndexDemoScene.hpp so the
    // unit test checks the exact same poses. Orbit is the see-everything
    // baseline; flythrough and pan actually exercise frustum culling. Near/far
    // come from the path itself: the derived 0.01R/2R planes for the culling
    // paths, the legacy 0.1/1000 for the orbit baseline (an auto-fit orbit
    // sits ~3R out, so far = 2R would clip the very scene the baseline must
    // keep fully visible).
    std::vector<Camera3D> pathCameras;
    float pathNear = 0.1f;
    float pathFar = 1000.0f;
    nosp::spatial::demo::DemoScene scene;

    // The labels fit exactly one scene: same instance count and same box fingerprint.
    const auto labelsFitScene = [&]() {
        return labels != nullptr &&
               static_cast<std::size_t>(labels->instanceCount) == scene.instances.size() &&
               labels->sceneFingerprint == SceneFingerprint(scene.worldBounds);
    };

    // --fov overrides the path's designed default (orbit 45, flythrough 35,
    // pan 30); the flythrough clamps anything into its 30-45 deg band.
    const auto FovFor = [&]() {
        if (fovArg > 0.0f) return fovArg;
        if (pathArg == "flythrough") return nosp::spatial::demo::kFlythroughFovDeg;
        if (pathArg == "pan") return 30.0f;
        return 45.0f;
    };

    auto rebuildScene = [&]() -> bool {
        const SceneSpec spec{ distribution, instanceCount, kSeed, kExtent, bunnyMesh.localBounds };
        scene = nosp::spatial::demo::BuildBunnyInstanceScene(spec, error);
        if (scene.instances.empty()) {
            std::fprintf(stderr, "NOSP Neural Index Demo: %s\n", error.c_str());
            return false;
        }
        neuralIndex.Build(scene.worldBounds);
        bruteIndex.Build(scene.worldBounds);
        // The Oracle is rebuilt only for a scene its labels describe; for any
        // other scene it is left unbuilt and P refuses to select it.
        if (oracleIndex && labelsFitScene()) oracleIndex->Build(scene.worldBounds);

        pathCameras.clear();
        pathNear = 0.1f;
        pathFar = 1000.0f;
        const float fov = FovFor();
        if (pathArg == "flythrough") {
            const nosp::spatial::demo::CameraPath path =
                nosp::spatial::demo::BuildFlythroughPath(scene, kSeed, 20.0f, 30.0f, fov);
            pathCameras = path.cameras;
            pathNear = path.nearPlane;
            pathFar = path.farPlane;
        } else if (pathArg == "pan") {
            const nosp::spatial::demo::CameraPath path =
                nosp::spatial::demo::BuildNarrowPanPath(scene, fov, 60.0f);
            pathCameras = path.cameras;
            pathNear = path.nearPlane;
            pathFar = path.farPlane;
        } else {
            OrbitParams orbitParams;
            orbitParams.count = 512;
            orbitParams.radius = 0.0f; // auto-fit from the scene bounds
            orbitParams.fovyDeg = fov;
            const std::vector<OrbitPose> poses = OrbitRig::Generate(scene.sceneBounds, orbitParams);
            pathCameras.reserve(poses.size());
            for (const OrbitPose& pose : poses) pathCameras.push_back(pose.camera);
        }
        if (pathCameras.empty()) {
            std::fprintf(stderr, "NOSP Neural Index Demo: camera path '%s' produced no poses\n",
                         pathArg.c_str());
            return false;
        }
        return true;
    };

    if (!rebuildScene()) {
        CloseWindow();
        return 2;
    }

    int currentPoseIdx = 0;
    bool paused = false;
    bool showHelp = false;
    bool wireframe = false;
    bool viewDepthMode = viewDepthArg;
    neuralIndex.SetViewDepthEnabled(viewDepthMode);
    float viewDepthT = 0.5f;

    // Switching predictors hands the demo's current view state to the new index,
    // so the Oracle never runs with the DominantAxis index's stale settings.
    const auto applyViewState = [&](NOSPNeuralIndex& index) {
        index.SetViewDepthEnabled(viewDepthMode);
        index.SetViewDepthT(viewDepthT);
    };
    if (startPredictor == PredictorKind::Oracle) {
        if (!labelsFitScene()) {
            std::fprintf(stderr,
                         "Error: --predictor oracle: --labels describe a different scene "
                         "(%u instances, this run has %zu); use the default flags of nosp_instance_label\n",
                         labels->instanceCount, scene.instances.size());
            CloseWindow();
            return 3;
        }
        predictor = PredictorKind::Oracle;
        activeIndex = oracleIndex.get();
        applyViewState(*activeIndex);
    }

    // Refuses a scene change while the Oracle is active (its labels fit one scene).
    const auto oracleRefusesSceneChange = [&]() {
        if (predictor != PredictorKind::Oracle) return false;
        statusText = "oracle is active: press P for DominantAxis before changing the scene";
        statusUntil = GetTime() + kStatusSeconds;
        return true;
    };

    // Every per-frame buffer is reserved once to the largest scene so the query,
    // compare and draw-list fill never allocate.
    std::vector<std::size_t> visibleNeural;
    std::vector<std::size_t> visibleBrute;
    std::vector<unsigned char> visibleFlags;
    visibleNeural.reserve(kLargeInstances);
    visibleBrute.reserve(kLargeInstances);
    visibleFlags.resize(kLargeInstances, 0);

    BenchResults benchResults;
    if (benchFrames > 0) benchResults.Reserve(static_cast<std::size_t>(benchFrames));

    // --bench-gpu timer: queries are created once here and deleted before
    // CloseWindow; an unusable timer is a refusal (exit 3), never a fallback.
    GpuTimer gpuTimer;
    if (benchGpu == BenchGpu::Timer) {
        if (!gpuTimer.Init(error)) {
            std::fprintf(stderr, "Error: %s\n", error.c_str());
            CloseWindow();
            return 3;
        }
        gpuTimer.Reserve(static_cast<std::size_t>(benchFrames));
    }
    const bool gpuTimed = gpuTimer.Active();

    using Clock = std::chrono::steady_clock;
    const auto toMs = [](Clock::duration d) {
        return std::chrono::duration<double, std::milli>(d).count();
    };
    // --bench-gpu finish: drain everything queued so far, so the next interval
    // holds only the work issued inside it.
    const auto gpuSync = []() {
        rlDrawRenderBatchActive();
        glFinish();
    };

    // --phase-finish: glFinish after each CPU phase; the wait is recorded apart
    // from the phase rows. Points: after Set View / Index Query / Oracle Query /
    // Compare / Draw Submit / Draw All / HUD.
    constexpr std::size_t kFinishPoints = 7;
    constexpr const char* kFinishNames[kFinishPoints] = {
        "after Set View", "after Index Query", "after Oracle Query", "after Compare",
        "after Draw Submit", "after Draw All", "after HUD" };
    std::array<std::vector<double>, kFinishPoints> finishSamples;
    std::array<double, kFinishPoints> finishMs{};
    if (diag.phaseFinish) {
        for (auto& v : finishSamples) v.reserve(static_cast<std::size_t>(benchFrames));
    }
    const auto finishPoint = [&](std::size_t point, bool flushBatch) {
        if (!diag.phaseFinish) return;
        const auto t0 = Clock::now();
        if (flushBatch) rlDrawRenderBatchActive();
        glFinish();
        finishMs[point] = toMs(Clock::now() - t0);
    };

    int frameCount = 0;
    bool shotWritten = false;
    const bool interactive = smokeFrames <= 0 && benchFrames <= 0 && shotPath.empty();

    while (!WindowShouldClose()) {
        // Total Frame starts here, before input and the per-frame index update,
        // so it covers everything the frame does.
        const auto tFrameStart = Clock::now();

        // Smoke, bench and shot runs ignore the keyboard: each run opens a window
        // that takes focus, and a stray key (SPACE pauses, C switches the scene
        // size, D the distribution) would silently change what is measured.
        if (interactive) {
            if (IsKeyPressed(KEY_SPACE)) paused = !paused;
            if (IsKeyPressed(KEY_H)) showHelp = !showHelp;
            if (IsKeyPressed(KEY_G)) wireframe = !wireframe;
            if (IsKeyPressed(KEY_TAB)) {
                viewDepthMode = !viewDepthMode;
                activeIndex->SetViewDepthEnabled(viewDepthMode);
            }
            if (IsKeyPressed(KEY_P)) {
                if (predictor == PredictorKind::DominantAxis) {
                    // Each refusal names its reason on screen; the predictor is unchanged.
                    if (!labels) {
                        statusText = "oracle unavailable: pass --labels <file.nospinst>";
                    } else if (!labelsFitScene()) {
                        statusText = "oracle unavailable: --labels were made for a different "
                                     "scene (" + std::to_string(labels->instanceCount) + " instances)";
                    } else {
                        predictor = PredictorKind::Oracle;
                        activeIndex = oracleIndex.get();
                        applyViewState(*activeIndex);
                        statusText = "predictor: NOSPOracle";
                    }
                } else {
                    predictor = PredictorKind::DominantAxis;
                    activeIndex = &neuralIndex;
                    applyViewState(*activeIndex);
                    statusText = "predictor: DominantAxis";
                }
                statusUntil = GetTime() + kStatusSeconds;
            }
            if (IsKeyPressed(KEY_D) && !oracleRefusesSceneChange()) {
                distribution = static_cast<SceneDistribution>(
                    (static_cast<int>(distribution) + 1) % 4);
                if (!rebuildScene()) { CloseWindow(); return 2; }
                currentPoseIdx = 0;
            }
            if (IsKeyPressed(KEY_C) && !oracleRefusesSceneChange()) {
                instanceCount = (instanceCount == kSmallInstances) ? kLargeInstances : kSmallInstances;
                if (!rebuildScene()) { CloseWindow(); return 2; }
                currentPoseIdx = 0;
            }
            if (IsKeyPressed(KEY_R)) {
                currentPoseIdx = 0;
                viewDepthT = 0.5f;
                activeIndex->SetViewDepthT(viewDepthT);
            }
            if (IsKeyDown(KEY_LEFT_BRACKET)) {
                viewDepthT = std::max(0.0f, viewDepthT - 0.01f);
                activeIndex->SetViewDepthT(viewDepthT);
            }
            if (IsKeyDown(KEY_RIGHT_BRACKET)) {
                viewDepthT = std::min(1.0f, viewDepthT + 0.01f);
                activeIndex->SetViewDepthT(viewDepthT);
            }
        }

        // The pose advances once per frame, never by wall-clock time, so frame k
        // shows the same pose in --smoke and --bench-frames runs.
        if (!paused && !pathCameras.empty()) {
            currentPoseIdx = (currentPoseIdx + 1) % static_cast<int>(pathCameras.size());
        }

        const Camera3D cam = pathCameras[static_cast<std::size_t>(currentPoseIdx)];
        const auto tSetViewStart = Clock::now();
        activeIndex->SetView(cam);
        const auto tSetViewEnd = Clock::now();
        finishPoint(0, false);

        const Frustum frustum = nosp::render::MakeFrustumFromCamera(cam, static_cast<float>(kScreenW) / kScreenH,
                                                                    pathNear, pathFar);

        const bool recording = (benchFrames > 0 && frameCount >= kBenchWarmupFrames);

        visibleNeural.clear();
        visibleBrute.clear();

        // The index and the oracle are timed separately: the oracle is the parity
        // reference, not part of the index's cost.
        const auto tIndexStart = Clock::now();
        activeIndex->Query(frustum, visibleNeural);
        const auto tIndexEnd = Clock::now();
        finishPoint(1, false);
        // Oracle starts at tIndexEnd as always; under --phase-finish it starts after the wait.
        const auto tOracleStart = diag.phaseFinish ? Clock::now() : tIndexEnd;
        bruteIndex.Query(frustum, visibleBrute);
        const auto tOracleEnd = Clock::now();
        finishPoint(2, false);

        const auto tCompareStart = Clock::now();
        std::sort(visibleNeural.begin(), visibleNeural.end());
        std::sort(visibleBrute.begin(), visibleBrute.end());
        const nosp::spatial::demo::ParityResult parity =
            nosp::spatial::demo::CompareVisibleSets(visibleNeural, visibleBrute);
        const auto tCompareEnd = Clock::now();
        finishPoint(3, false);

        // Wireframe overlay: mark the visible ids so culled instances can be
        // drawn as dim AABBs (opt-in, so the frame cost is off by default).
        if (wireframe) {
            std::fill(visibleFlags.begin(), visibleFlags.end(), static_cast<unsigned char>(0));
            for (const std::size_t id : visibleNeural) {
                if (id < visibleFlags.size()) visibleFlags[id] = 1;
            }
        }

        // Timer mode only: every Mark flushes raylib's batch before its
        // timestamp, which changes submission order (checked pixel-exact by
        // neural_index_demo_bench_shot_parity).
        if (gpuTimed) gpuTimer.BeginFrame(static_cast<std::uint64_t>(frameCount), recording);
        if (diag.gpuLoad > 0) {
            // Synthetic GPU work (diagnostic only): N alpha-blended full-screen quads
            // into an off-screen target; never visible, never a benchmark row.
            BeginTextureMode(gpuLoadTarget);
            for (std::uint32_t q = 0; q < diag.gpuLoad; ++q) {
                DrawRectangle(0, 0, kScreenW, kScreenH, Color{ 40, 80, 120, 8 });
            }
            EndTextureMode();
        }
        BeginDrawing();
        if (gpuTimed) gpuTimer.Mark(GpuMark::FrameStart);
        ClearBackground(Color{ 20, 20, 25, 255 });
        if (gpuTimed) gpuTimer.Mark(GpuMark::Clear);

        BeginMode3D(cam);
        DrawGrid(20, 5.0f);
        if (gpuTimed) gpuTimer.Mark(GpuMark::Grid);

        // Draw the real bunny for every visible instance, capped for
        // interactivity. The exact stored transform maps the unit-sphere bunny
        // to world, so the drawn mesh and the culled AABB are the same object.
        if (benchGpu == BenchGpu::Finish) gpuSync();
        const auto tDrawStart = Clock::now();
        const std::size_t drawnCount = std::min(visibleNeural.size(), drawCap);
        for (std::size_t i = 0; i < drawnCount; ++i) {
            const std::size_t id = visibleNeural[i];
            DrawMesh(bunnyModel.Get().meshes[0], bunnyModel.Get().materials[0],
                     scene.instances[id].transform);
        }
        const auto tDrawEnd = Clock::now();
        if (diag.phaseFinish) finishPoint(4, true);
        if (gpuTimed) gpuTimer.Mark(GpuMark::Bunnies);

        // T_no-cull: bench only, so interactive frames never pay for it. The
        // same draw cap applies; only the candidate list differs (everything
        // instead of the frustum-visible set). Runs after the visible draws so
        // the on-screen result of a bench frame still shows the culled set.
        const auto tDrawAllStart = Clock::now();
        if (benchFrames > 0) {
            const std::size_t allCount = std::min(scene.instances.size(), drawCap);
            for (std::size_t i = 0; i < allCount; ++i) {
                DrawMesh(bunnyModel.Get().meshes[0], bunnyModel.Get().materials[0],
                         scene.instances[i].transform);
            }
        }
        const auto tDrawAllEnd = Clock::now();
        if (diag.phaseFinish) finishPoint(5, true);
        if (gpuTimed) gpuTimer.Mark(GpuMark::NoCull);

        if (benchGpu == BenchGpu::Finish) gpuSync();
        const auto tGpuEnd = Clock::now();

        if (wireframe) {
            for (std::size_t id = 0; id < scene.instances.size(); ++id) {
                if (visibleFlags[id] != 0) continue;
                DrawBoundingBox(scene.instances[id].worldBounds, ColorAlpha(DARKGRAY, 0.35f));
            }
        }

        if (viewDepthMode) {
            DrawSubVolume(activeIndex->GetNearBounds(), kCyan, frustum);
            DrawSubVolume(activeIndex->GetFarBounds(), MAGENTA, frustum);
        } else {
            DrawSubVolume(activeIndex->GetLeftBounds(), kCyan, frustum);
            DrawSubVolume(activeIndex->GetRightBounds(), MAGENTA, frustum);
        }

        EndMode3D();
        if (gpuTimed) gpuTimer.Mark(GpuMark::SubVolumes);

        const char* statusLine =
            (!statusText.empty() && GetTime() < statusUntil) ? statusText.c_str() : nullptr;
        DrawHUD(scene, distribution, showHelp, viewDepthMode, predictor,
                activeIndex->GetViewDepthT(),
                activeIndex->GetViewDepthPartition().splitDistance, parity, visibleNeural.size(),
                visibleBrute.size(), drawnCount,
                (visibleNeural.size() > drawCap) ? visibleNeural.size() : 0, statusLine);

        // The live FPS counter is the one thing that depends on wall-clock time,
        // so it is left off the frame a --shot captures.
        const bool shotThisFrame = !shotPath.empty() && frameCount == shotFrame;
        if (!shotThisFrame) DrawFPS(kScreenW - 80, kScreenH - 30);
        if (gpuTimed) {
            gpuTimer.Mark(GpuMark::Hud);
            gpuTimer.Mark(GpuMark::Baseline); // empty interval: the marker overhead
        }
        if (shotThisFrame) {
            rlDrawRenderBatchActive();
            Image frame = LoadImageFromScreen();
            shotWritten = ExportImage(frame, shotPath.c_str());
            UnloadImage(frame);
            if (!shotWritten) std::fprintf(stderr, "Error: could not write %s\n", shotPath.c_str());
        }

        finishPoint(6, true);
        const auto tPresentStart = Clock::now();
        EndDrawing();
        const auto tFrameEnd = Clock::now();

        if (recording) {
            benchResults[Phase::SetView].push_back(toMs(tSetViewEnd - tSetViewStart));
            benchResults[Phase::IndexQuery].push_back(toMs(tIndexEnd - tIndexStart));
            benchResults[Phase::OracleQuery].push_back(toMs(tOracleEnd - tOracleStart));
            benchResults[Phase::Compare].push_back(toMs(tCompareEnd - tCompareStart));
            benchResults[Phase::DrawSubmit].push_back(toMs(tDrawEnd - tDrawStart));
            benchResults[Phase::DrawAll].push_back(toMs(tDrawAllEnd - tDrawAllStart));
            benchResults[Phase::ForcedSync].push_back(toMs(tGpuEnd - tDrawStart));
            benchResults[Phase::Present].push_back(toMs(tFrameEnd - tPresentStart));
            benchResults[Phase::Total].push_back(toMs(tFrameEnd - tFrameStart));
            if (diag.phaseFinish) {
                for (std::size_t k = 0; k < kFinishPoints; ++k) finishSamples[k].push_back(finishMs[k]);
            }
            benchResults.visibleSum += visibleNeural.size();
            benchResults.drawnSum += drawnCount;
            if (drawnCount < visibleNeural.size()) ++benchResults.cappedFrames;

            // Culling metrics: visible fraction and oracle precision/recall.
            const double totalInstances = static_cast<double>(scene.instances.size());
            if (totalInstances > 0.0) {
                const double frac = static_cast<double>(visibleNeural.size()) / totalInstances;
                benchResults.visibleFracSum += frac;
                benchResults.visibleFracMin = std::min(benchResults.visibleFracMin, frac);
                benchResults.visibleFracMax = std::max(benchResults.visibleFracMax, frac);
                ++benchResults.visibleFracCount;
            }
            const std::size_t intersection =
                (visibleNeural.size() + visibleBrute.size() - parity.SymmetricDifference()) / 2;
            benchResults.precisionSum += visibleNeural.empty()
                ? 1.0 : static_cast<double>(intersection) / static_cast<double>(visibleNeural.size());
            benchResults.recallSum += visibleBrute.empty()
                ? 1.0 : static_cast<double>(intersection) / static_cast<double>(visibleBrute.size());
        }

        frameCount++;
        if (benchFrames > 0 &&
            static_cast<int>(benchResults[Phase::Total].size()) >= benchFrames) break;
        if (smokeFrames > 0 && frameCount >= smokeFrames) break;
    }

    // Pending timer slots are read (blocking is fine after the loop) and the
    // queries deleted while the GL context still exists.
    if (gpuTimed) {
        gpuTimer.Drain();
        gpuTimer.Release();
    }
    // Read before the window closes, printed with the report below.
    const bool fullscreenNow = diag.fullscreen && IsWindowFullscreen();
    const int renderW = GetRenderWidth();
    const int renderH = GetRenderHeight();
    const bool vsyncHintNow = IsWindowState(FLAG_VSYNC_HINT);
    if (diag.gpuLoad > 0) UnloadRenderTexture(gpuLoadTarget);
    CloseWindow();
    if (smokeFrames > 0) std::printf("SMOKE OK\n");
    // PrintBenchReport sorts the samples in place, so the in-order Total Frame and
    // CPU-phase-sum series are copied first (only when --frame-histogram asked).
    std::vector<double> frameTotals, frameCpuSums;
    if (!diag.histogramPath.empty()) {
        frameTotals = benchResults[Phase::Total];
        const Phase cpuPhases[] = { Phase::SetView, Phase::IndexQuery, Phase::OracleQuery,
                                    Phase::Compare, Phase::DrawSubmit, Phase::DrawAll };
        frameCpuSums.assign(frameTotals.size(), 0.0);
        for (const Phase ph : cpuPhases) {
            const auto& series = benchResults[ph];
            for (std::size_t k = 0; k < frameCpuSums.size() && k < series.size(); ++k) {
                frameCpuSums[k] += series[k];
            }
        }
    }
    if (benchFrames > 0) {
        PrintBenchReport(benchResults,
                         BenchConfig{ instanceCountArg, viewDepthArg, drawCap, benchGpu, benchFrames,
                                      pathArg.c_str(), FovFor(), renderer.c_str(),
                                      PredictorKindName(predictor) });
    }
    int exitCode = 0;
    if (diag.AnyActive()) {
        std::printf("\n--- DIAGNOSTICS (frame-plateau-diagnosis; synthetic/diagnostic runs, not benchmark rows) ---\n");
        std::printf("flags: swap-interval=%s fullscreen=%s phase-finish=%s gpu-load=%u frame-histogram=%s\n",
                    diag.swapInterval < 0 ? "unset" : (diag.swapInterval ? "1" : "0"),
                    diag.fullscreen ? "on" : "off", diag.phaseFinish ? "on" : "off", diag.gpuLoad,
                    diag.histogramPath.empty() ? "off" : diag.histogramPath.c_str());
        std::printf("window: FLAG_VSYNC_HINT=%s IsWindowFullscreen=%s render=%dx%d\n",
                    vsyncHintNow ? "set" : "clear", fullscreenNow ? "yes" : "no", renderW, renderH);
        if (diag.gpuLoad > 0) {
            std::printf("gpu-load: %u full-screen %dx%d quads per frame (synthetic work)\n",
                        diag.gpuLoad, kScreenW, kScreenH);
        }
        if (diag.phaseFinish) {
            std::printf("phase-finish: glFinish wait per boundary (NOT included in the phase rows; Total Frame includes it)\n");
            std::printf("Boundary           | Mean (ms) | P50 (ms)  | P95 (ms)  | Max (ms)\n");
            for (std::size_t k = 0; k < kFinishPoints; ++k) {
                const Stats fs = CalculateStats(finishSamples[k]);
                std::printf("%-18s | %9.4f | %9.4f | %9.4f | %9.4f\n", kFinishNames[k], fs.mean,
                            fs.p50, fs.p95, fs.max);
            }
        }
        if (!diag.histogramPath.empty()) {
            // frameTotals / frameCpuSums are the in-order copies taken before the report sorted the samples.
            const std::string& hp = diag.histogramPath;
            const bool okHist = nosp::spatial::demo::WriteTextFile(
                hp, nosp::spatial::demo::FormatHistogramCsv(frameTotals));
            const bool okFrames = nosp::spatial::demo::WriteTextFile(
                hp + ".frames.csv", nosp::spatial::demo::FormatFramesCsv(frameTotals, frameCpuSums));
            if (!okHist || !okFrames) {
                std::fprintf(stderr, "Error: could not write %s (or %s.frames.csv)\n", hp.c_str(), hp.c_str());
                exitCode = 1;
            } else {
                std::printf("frame histogram: %s (+ .frames.csv), near 16.7 ms: %llu, near 33.3 ms: %llu of %zu frames\n",
                            hp.c_str(),
                            static_cast<unsigned long long>(nosp::spatial::demo::CountNear(
                                frameTotals, nosp::spatial::demo::kVsync60Ms)),
                            static_cast<unsigned long long>(nosp::spatial::demo::CountNear(
                                frameTotals, nosp::spatial::demo::kVsync30Ms)),
                            frameTotals.size());
            }
        }
    }
    if (gpuTimed) {
        const double recorded = static_cast<double>(benchResults[Phase::Total].size());
        const double drawnPerFrame =
            recorded > 0.0 ? static_cast<double>(benchResults.drawnSum) / recorded : 0.0;
        PrintGpuTimerReport(gpuTimer, drawnPerFrame, std::min(scene.instances.size(), drawCap));
    }
    if (!shotPath.empty()) {
        if (!shotWritten) {
            std::fprintf(stderr, "Error: frame %lld was never drawn or not written; no shot\n",
                         shotFrame);
            return 1;
        }
        std::printf("SHOT %s (frame %lld)\n", shotPath.c_str(), shotFrame);
    }

    return exitCode;
}
