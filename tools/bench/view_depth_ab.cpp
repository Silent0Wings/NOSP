// nosp_view_depth_ab -- headless, CPU-only, window-free A/B micro-harness
// (view-depth-headless-ab-benchmark; plan_view_depth_headless_ab_benchmark.md).
//
// QUESTION (todo A4): the index's visible set is set-exact against the
// BruteForceIndex oracle in BOTH modes, so view-depth mode cannot reduce the
// candidates reaching rendering -- any extra cost is pure overhead. Is the
// windowed 0.77 ms (off) vs 0.88 ms (on) @10k difference real?
//
// METHOD (Golden Rules of the plan, decided BEFORE any result is observed):
//   1. Same seeded poses for both modes -- ONE OrbitRig::Generate per scene,
//      shared by every mode and repeat.
//   2. Warm-up first -- `--warmup` full untimed passes over all poses, per
//      mode, before any measurement.
//   3. Alternate A/B/A/B across repeats -- repeat r uses view-depth
//      (r % 2 == 1), i.e. off,on,off,on,..., so linear drift cancels.
//   4. Compare medians -- the analysis script's unit of comparison is the
//      per-repeat median over poses (SetView and Query timed SEPARATELY).
//   5. Threshold decided before results -- max(0.05 ms, 5% of the
//      view-depth-OFF median); enforced by tools/bench/view_depth_ab_analyze.py.
//
// HTP checks executed INSIDE this harness (nonzero exit when violated):
//   * parity      -- on every pose, each mode's visible set must equal the
//                    BruteForceIndex oracle's set EXACTLY (view-depth changes
//                    ORDER only; copies are sorted before CompareVisibleSets).
//                    exit 3.
//   * determinism -- same seed => same poses (regenerated and compared),
//                    byte-identical scene rebuild, and identical per-pose
//                    visible counts + sorted-set hashes when the pass is run
//                    twice per mode. exit 4.
//   * no window   -- this translation unit never calls InitWindow or any
//                    other windowing/GPU raylib function; the binary runs
//                    headless (verify by code inspection + running it in a
//                    console session).
//
// Exit codes: 0 OK | 1 usage/IO | 2 bunny/scene failure | 3 parity | 4 determinism.
//
// CSV: one row per (repeat, pose) with per-call milliseconds for SetView and
// Query; machine info, power plan and check results live in '#' comment lines.
// after_toggle=1 marks the first timed call after a mode toggle (pose 0 of every
// repeat): the analysis script reports it separately, outside the statistics.

#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#ifndef NOMINMAX
#define NOMINMAX
#endif

#include <algorithm>
#include <charconv>
#include <chrono>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <ctime>
#include <filesystem>
#include <fstream>
#include <iomanip>
#include <string>
#include <string_view>
#include <sstream>
#include <system_error>
#include <thread>
#include <utility>
#include <vector>

#ifdef _WIN32
// windows.h must precede raylib.h and skip the headers that collide with it
// on MinGW: wingdi.h declares a Rectangle() function (NOGDI) and winuser.h
// declares CloseWindow(HWND)/ShowCursor(WINBOOL) (NOUSER), both of which
// conflict with raylib.h's declarations. Same pattern as RenderDocHook.cpp.
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#ifndef NOGDI
#define NOGDI
#endif
#ifndef NOUSER
#define NOUSER
#endif
#include <windows.h>
#endif
#include "raylib.h"
#ifdef _WIN32
#if defined(_MSC_VER)
#include <intrin.h>
#elif defined(__GNUC__) && (defined(__x86_64__) || defined(__i386__))
#include <cpuid.h>
#endif
#else
#include <sys/utsname.h>
#endif

#include "../../src/spatial/NeuralIndexDemoScene.hpp"
#include "nosp/camera/OrbitRig.hpp"
#include "nosp/render/FrustumExtractor.hpp"
#include "nosp/spatial/DominantAxisIndex.hpp"

namespace {

using Clock = std::chrono::steady_clock;

// Frustum extraction is the shared nosp::render::MakeFrustumFromCamera.
// Inside-frustum = SignedDistance >= 0.
constexpr float kAspect = 1280.0f / 720.0f;
constexpr float kNearD = 0.1f;
constexpr float kFarD = 1000.0f;
// Scene constants mirrored from NOSPNeuralIndexDemo.cpp.
constexpr float kExtent = 20.0f;
constexpr float kViewDepthT = 0.5f;
constexpr std::uint64_t kDefaultSeed = 20261006ULL;
constexpr std::size_t kCsvReserveBytes = 8u * 1024u * 1024u;

[[nodiscard]] double ToMs(Clock::duration d) {
    return std::chrono::duration<double, std::milli>(d).count();
}

// --- CLI --------------------------------------------------------------------

struct Options {
    std::vector<std::uint64_t> instances{ 1000ULL, 10000ULL };
    std::size_t poses = 512;
    int repeats = 30;
    int warmup = 3;
    std::uint64_t seed = kDefaultSeed;
    std::string out = "view_depth_ab.csv";
};

enum class ParseResult { Ok, Help, Error };

void PrintUsage(std::FILE* to) {
    std::fprintf(to,
        "nosp_view_depth_ab -- headless view-depth A/B micro-harness\n"
        "\n"
        "Usage: nosp_view_depth_ab [options]\n"
        "  --instances <list>  comma-separated instance counts (default: 1000,10000)\n"
        "  --poses <n>         seeded orbit poses per pass (default: 512)\n"
        "  --repeats <n>       A/B repeats, alternating off/on (default: 30, min 2)\n"
        "  --warmup <n>        untimed full passes per mode before timing (default: 3)\n"
        "  --seed <u64>        scene seed (default: 20261006, the demo seed)\n"
        "  --out <path>        CSV output path (default: view_depth_ab.csv)\n"
        "  --help              this text\n"
        "\n"
        "Exit: 0 OK | 1 usage/IO | 2 bunny/scene failure | 3 parity | 4 determinism\n");
}

[[nodiscard]] bool ParseI64(std::string_view text, long long& out) {
    if (text.empty()) return false;
    const char* first = text.data();
    const char* last = first + text.size();
    const auto [ptr, ec] = std::from_chars(first, last, out);
    return ec == std::errc() && ptr == last;
}

[[nodiscard]] bool ParseU64(std::string_view text, std::uint64_t& out) {
    if (text.empty()) return false;
    const char* first = text.data();
    const char* last = first + text.size();
    const auto [ptr, ec] = std::from_chars(first, last, out);
    return ec == std::errc() && ptr == last;
}

[[nodiscard]] bool ParseInstanceList(std::string_view text, std::vector<std::uint64_t>& out) {
    out.clear();
    std::size_t start = 0;
    for (;;) {
        const std::size_t comma = text.find(',', start);
        const std::string_view tok = text.substr(start, comma == std::string_view::npos
                                                            ? std::string_view::npos
                                                            : comma - start);
        std::uint64_t v = 0;
        if (tok.empty() || !ParseU64(tok, v) || v == 0) return false;
        out.push_back(v);
        if (comma == std::string_view::npos) break;
        start = comma + 1;
    }
    return !out.empty();
}

ParseResult ParseArgs(int argc, char** argv, Options& opt) {
    // Parameter deliberately NOT named `i` (it is bound to the loop index at
    // the call site): a same-named parameter would hide the loop local under
    // MSVC /W4 (C4456, an error with /WX).
    auto needValue = [&](int& slot, const char* flag) -> const char* {
        if (slot + 1 >= argc) {
            std::fprintf(stderr, "nosp_view_depth_ab: missing value for %s\n", flag);
            return nullptr;
        }
        return argv[++slot];
    };
    for (int i = 1; i < argc; ++i) {
        const std::string_view a = argv[i];
        if (a == "--help" || a == "-h") {
            PrintUsage(stdout);
            return ParseResult::Help;
        } else if (a == "--out") {
            const char* v = needValue(i, "--out");
            if (!v) return ParseResult::Error;
            opt.out = v;
        } else if (a == "--poses") {
            const char* v = needValue(i, "--poses");
            if (!v) return ParseResult::Error;
            long long n = 0;
            if (!ParseI64(v, n) || n < 1 || n > 100000) {
                std::fprintf(stderr, "nosp_view_depth_ab: --poses must be in [1, 100000]\n");
                return ParseResult::Error;
            }
            opt.poses = static_cast<std::size_t>(n);
        } else if (a == "--repeats") {
            const char* v = needValue(i, "--repeats");
            if (!v) return ParseResult::Error;
            long long n = 0;
            if (!ParseI64(v, n) || n < 2 || n > 100000) {
                std::fprintf(stderr, "nosp_view_depth_ab: --repeats must be in [2, 100000]\n");
                return ParseResult::Error;
            }
            opt.repeats = static_cast<int>(n);
        } else if (a == "--warmup") {
            const char* v = needValue(i, "--warmup");
            if (!v) return ParseResult::Error;
            long long n = 0;
            if (!ParseI64(v, n) || n < 0 || n > 10000) {
                std::fprintf(stderr, "nosp_view_depth_ab: --warmup must be in [0, 10000]\n");
                return ParseResult::Error;
            }
            opt.warmup = static_cast<int>(n);
        } else if (a == "--seed") {
            const char* v = needValue(i, "--seed");
            if (!v) return ParseResult::Error;
            std::uint64_t n = 0;
            if (!ParseU64(v, n)) {
                std::fprintf(stderr, "nosp_view_depth_ab: --seed must be an unsigned integer\n");
                return ParseResult::Error;
            }
            opt.seed = n;
        } else if (a == "--instances") {
            const char* v = needValue(i, "--instances");
            if (!v) return ParseResult::Error;
            if (!ParseInstanceList(v, opt.instances)) {
                std::fprintf(stderr, "nosp_view_depth_ab: --instances must be a comma-separated "
                                     "list of positive integers\n");
                return ParseResult::Error;
            }
        } else {
            std::fprintf(stderr, "nosp_view_depth_ab: unknown argument: %s\n",
                         std::string(a).c_str());
            PrintUsage(stderr);
            return ParseResult::Error;
        }
    }
    return ParseResult::Ok;
}

// --- machine / environment metadata -----------------------------------------

[[nodiscard]] std::string CompilerId() {
#if defined(__clang__)
    return std::string("Clang ") + __clang_version__;
#elif defined(_MSC_VER)
    return std::string("MSVC ") + std::to_string(_MSC_VER);
#elif defined(__GNUC__)
    return std::string("GCC ") + __VERSION__;
#else
    return "unknown";
#endif
}

[[nodiscard]] std::string QueryCpuBrand() {
    std::string brand = "unknown";
#if defined(__x86_64__) || defined(__i386__) || defined(_M_X64) || defined(_M_IX86)
    unsigned int regs[12] = { 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0 };
    bool ok = false;
#if defined(_MSC_VER)
    int out[4] = { 0, 0, 0, 0 };
    __cpuid(out, static_cast<int>(0x80000000u));
    if (static_cast<unsigned int>(out[0]) >= 0x80000004u) {
        for (unsigned int leaf = 0; leaf < 3u; ++leaf) {
            __cpuid(out, static_cast<int>(0x80000002u + leaf));
            for (int k = 0; k < 4; ++k) {
                regs[leaf * 4u + static_cast<unsigned int>(k)] =
                    static_cast<unsigned int>(out[k]);
            }
        }
        ok = true;
    }
#elif defined(__GNUC__)
    unsigned int maxExt = 0, a = 0, b = 0, c = 0, d = 0;
    if (__get_cpuid(0x80000000u, &maxExt, &b, &c, &d) && maxExt >= 0x80000004u) {
        for (unsigned int leaf = 0; leaf < 3u; ++leaf) {
            a = b = c = d = 0;
            __get_cpuid(0x80000002u + leaf, &a, &b, &c, &d);
            regs[leaf * 4u + 0] = a;
            regs[leaf * 4u + 1] = b;
            regs[leaf * 4u + 2] = c;
            regs[leaf * 4u + 3] = d;
        }
        ok = true;
    }
#endif
    if (ok) {
        char buf[49];
        std::memcpy(buf, regs, 48);
        buf[48] = '\0';
        brand = buf;
        const std::size_t first = brand.find_first_not_of(' ');
        const std::size_t last = brand.find_last_not_of(' ');
        brand = (first == std::string::npos) ? std::string("unknown")
                                             : brand.substr(first, last - first + 1);
    }
#endif
    return brand;
}

[[nodiscard]] std::string QueryOsName() {
#ifdef _WIN32
    // Local mirror of RTL_OSVERSIONINFOW (ULONG + WCHAR[128]): avoids depending
    // on where the Windows SDK / MinGW headers place that typedef, and the
    // function pointer is copied with memcpy instead of reinterpret_cast so
    // -Wcast-function-type (-Wextra, -Werror) stays silent.
    struct RtlOsVersionInfo {
        unsigned long dwOSVersionInfoSize;
        unsigned long dwMajorVersion;
        unsigned long dwMinorVersion;
        unsigned long dwBuildNumber;
        unsigned long dwPlatformId;
        wchar_t szCSDVersion[128];
    };
    using RtlGetVersionFn = LONG(WINAPI*)(RtlOsVersionInfo*);

    std::string os = "Windows";
    const HMODULE ntdll = GetModuleHandleA("ntdll.dll");
    if (ntdll != nullptr) {
        const FARPROC proc = GetProcAddress(ntdll, "RtlGetVersion");
        RtlGetVersionFn fn = nullptr;
        static_assert(sizeof(fn) == sizeof(proc),
                      "function pointer sizes must match for the RtlGetVersion lookup");
        std::memcpy(&fn, &proc, sizeof(fn));
        if (fn != nullptr) {
            RtlOsVersionInfo v{};
            v.dwOSVersionInfoSize = static_cast<unsigned long>(sizeof(v));
            if (fn(&v) == 0) {
                char buf[96];
                std::snprintf(buf, sizeof(buf), "Windows %lu.%lu (build %lu)",
                              v.dwMajorVersion, v.dwMinorVersion, v.dwBuildNumber);
                os = buf;
            }
        }
    }
    return os;
#else
    struct utsname u {};
    if (uname(&u) == 0) {
        return std::string(u.sysname) + " " + u.release + " " + u.machine;
    }
    return "unknown";
#endif
}

struct ThreadPin {
    std::string affinity;
    std::string processorNumber = "n/a"; // GetCurrentProcessorNumber() after pinning
    std::string coreType = "n/a";
};

#ifdef _WIN32
struct PinChoice {
    DWORD_PTR mask = 0;
    std::string coreType;
};

// Picks the first logical CPU of a physical core that does NOT hold logical CPU 0
// (it services interrupts, and on an SMT machine logical CPU 1 is its sibling), among
// the highest EfficiencyClass present. That class is the P-cores on a hybrid CPU; on a
// non-hybrid CPU all cores share one class and the choice is simply the next core.
[[nodiscard]] PinChoice ChoosePinCpu(DWORD_PTR processMask) {
    PinChoice choice;
    choice.mask = processMask & (~processMask + 1); // lowest set bit, the fallback
    choice.coreType = "unknown (processor topology unavailable; lowest allowed CPU kept)";

    DWORD bytes = 0;
    (void)GetLogicalProcessorInformationEx(RelationProcessorCore, nullptr, &bytes);
    if (bytes == 0) return choice;
    std::vector<char> topology(bytes);
    if (GetLogicalProcessorInformationEx(
            RelationProcessorCore,
            reinterpret_cast<PSYSTEM_LOGICAL_PROCESSOR_INFORMATION_EX>(topology.data()),
            &bytes) == 0) {
        return choice;
    }
    PROCESSOR_NUMBER here{};
    GetCurrentProcessorNumberEx(&here);

    int cores = 0;
    int minClass = 256;
    int maxClass = -1;
    int chosenClass = -1;
    bool chosenAvoidsCpu0 = false;
    DWORD_PTR chosenCore = 0;
    for (DWORD offset = 0; offset < bytes;) {
        const auto* info = reinterpret_cast<const SYSTEM_LOGICAL_PROCESSOR_INFORMATION_EX*>(
            topology.data() + offset);
        offset += info->Size;
        if (info->Processor.GroupMask[0].Group != here.Group) continue;
        const DWORD_PTR coreMask = info->Processor.GroupMask[0].Mask;
        const DWORD_PTR allowed = coreMask & processMask;
        if (allowed == 0) continue;
        const int cls = info->Processor.EfficiencyClass;
        ++cores;
        minClass = std::min(minClass, cls);
        maxClass = std::max(maxClass, cls);
        const bool avoidsCpu0 = (coreMask & 1u) == 0;
        if (chosenClass < 0 || (avoidsCpu0 && !chosenAvoidsCpu0) ||
            (avoidsCpu0 == chosenAvoidsCpu0 && cls > chosenClass)) {
            choice.mask = allowed & (~allowed + 1);
            chosenClass = cls;
            chosenAvoidsCpu0 = avoidsCpu0;
            chosenCore = coreMask;
        }
    }
    if (cores == 0) return choice;

    char text[160];
    if (minClass == maxClass) {
        std::snprintf(text, sizeof(text),
                      "no P/E distinction (%d physical cores, all EfficiencyClass %d); "
                      "core logical CPUs mask=0x%llX",
                      cores, maxClass, static_cast<unsigned long long>(chosenCore));
    } else {
        std::snprintf(text, sizeof(text),
                      "%s (EfficiencyClass %d, classes %d..%d); core logical CPUs mask=0x%llX",
                      chosenClass == maxClass ? "P-core" : "E-core", chosenClass, minClass,
                      maxClass, static_cast<unsigned long long>(chosenCore));
    }
    choice.coreType = text;
    return choice;
}
#endif

// Pin the calling thread to a single logical CPU so both A and B sides see the
// same core; Windows-only per the plan (SetThreadAffinityMask). Recorded in
// the CSV header either way.
[[nodiscard]] ThreadPin PinThreadAffinity() {
    ThreadPin pin;
#ifdef _WIN32
    DWORD_PTR processMask = 0;
    DWORD_PTR systemMask = 0;
    if (GetProcessAffinityMask(GetCurrentProcess(), &processMask, &systemMask) == 0 ||
        processMask == 0) {
        pin.affinity = "FAILED (GetProcessAffinityMask)";
        return pin;
    }
    const PinChoice choice = ChoosePinCpu(processMask);
    if (SetThreadAffinityMask(GetCurrentThread(), choice.mask) == 0) {
        pin.affinity = "FAILED (SetThreadAffinityMask, error " +
                       std::to_string(static_cast<unsigned long>(GetLastError())) + ")";
        return pin;
    }
    char buf[96];
    std::snprintf(buf, sizeof(buf), "pinned to logical CPU mask=0x%llX",
                  static_cast<unsigned long long>(choice.mask));
    pin.affinity = buf;
    pin.processorNumber = std::to_string(GetCurrentProcessorNumber());
    pin.coreType = choice.coreType;
#else
    pin.affinity = "not pinned (SetThreadAffinityMask is Windows-only; plan targets Windows)";
#endif
    return pin;
}

[[nodiscard]] std::string QueryPowerPlan() {
#ifdef _WIN32
    std::string out;
    std::FILE* pipe = _popen("powercfg /getactivescheme", "r");
    if (pipe == nullptr) return "unavailable (popen failed)";
    char buf[512];
    while (std::fgets(buf, sizeof(buf), pipe) != nullptr) out += buf;
    _pclose(pipe);
    // Collapse newlines so the value stays on one '# key=value' CSV comment line.
    for (char& ch : out) {
        if (ch == '\n' || ch == '\r' || ch == '\t') ch = ' ';
    }
    const std::size_t first = out.find_first_not_of(' ');
    const std::size_t last = out.find_last_not_of(' ');
    if (first == std::string::npos) return "unavailable (empty powercfg output)";
    return out.substr(first, last - first + 1);
#else
    std::ifstream in("/sys/devices/system/cpu/cpu0/cpufreq/scaling_governor");
    std::string gov;
    if (in >> gov) return "cpu0 scaling_governor=" + gov;
    return "n/a (non-Windows; power plan not queried)";
#endif
}

[[nodiscard]] std::string NowLocal() {
    const std::time_t t = std::chrono::system_clock::to_time_t(std::chrono::system_clock::now());
    std::tm tm{};
#ifdef _MSC_VER
    // MSVC deprecates localtime (C4996, an error under the /WX gate); its
    // argument order is (tm*, time_t*). MinGW GCC does not define _MSC_VER.
    (void)localtime_s(&tm, &t);
#else
    if (const std::tm* local = std::localtime(&t)) { // single-threaded; copied immediately
        tm = *local;
    }
#endif
    std::ostringstream ss;
    ss << std::put_time(&tm, "%Y-%m-%d %H:%M:%S");
    return ss.str();
}

// Repo root derived from this file's path (tools/bench/view_depth_ab.cpp), as
// a build-directory-independent fallback for bunny asset resolution.
[[nodiscard]] std::string RepoRootFromSource() {
    std::error_code ec;
    std::filesystem::path p = std::filesystem::absolute(std::filesystem::path(__FILE__), ec);
    if (ec) return {};
    p = p.parent_path().parent_path().parent_path();
    if (p.empty()) return {};
    if (!std::filesystem::is_regular_file(p / "external" / "3d" / "bunny.obj.txt", ec)) return {};
    return p.string();
}

// --- CSV sink ----------------------------------------------------------------

struct CsvOutput {
    std::string path;
    std::vector<std::string> meta; // pre-formatted "# key=value" lines
    std::string rows;
    std::size_t rowCount = 0;

    std::size_t parityComparisons = 0;
    std::size_t parityMismatches = 0;
    std::string parityDetail; // first failure context, empty when none

    std::size_t determinismChecks = 0;
    std::size_t determinismFailures = 0;
    std::string determinismDetail; // first failure context, empty when none

    void Meta(const std::string& key, const std::string& value) {
        meta.push_back("# " + key + "=" + value);
    }

    void Row(int repeat, std::size_t pose, std::uint64_t instances, bool viewDepth,
             double setviewMs, double queryMs, std::size_t visible, bool afterToggle) {
        char buf[192];
        std::snprintf(buf, sizeof(buf), "%d,%zu,%llu,%s,%.6f,%.6f,%zu,%d\n", repeat, pose,
                      static_cast<unsigned long long>(instances), viewDepth ? "on" : "off",
                      setviewMs, queryMs, visible, afterToggle ? 1 : 0);
        rows += buf;
        ++rowCount;
    }

    [[nodiscard]] const char* ParityStatus() const {
        if (parityComparisons == 0) return "NOT-RUN";
        return parityMismatches == 0 ? "PASS" : "FAIL";
    }

    [[nodiscard]] const char* DeterminismStatus() const {
        if (determinismChecks == 0) return "NOT-RUN";
        return determinismFailures == 0 ? "PASS" : "FAIL";
    }

    [[nodiscard]] bool Write() const {
        std::error_code ec;
        const std::filesystem::path p(path);
        if (p.has_parent_path()) std::filesystem::create_directories(p.parent_path(), ec);
        std::ofstream out(path, std::ios::out | std::ios::binary);
        if (!out.is_open()) return false;
        out << "# nosp_view_depth_ab=1 (headless CPU-only view-depth A/B harness)\n";
        for (const std::string& line : meta) out << line << '\n';
        out << "# check.parity=" << ParityStatus() << " (comparisons=" << parityComparisons
            << " mismatches=" << parityMismatches << " set-exact vs BruteForceIndex";
        if (!parityDetail.empty()) out << "; first=" << parityDetail;
        out << ")\n";
        out << "# check.determinism=" << DeterminismStatus() << " (checks=" << determinismChecks
            << " failures=" << determinismFailures
            << " poses-regen+scene-rebuild+pass-rerun-per-mode+cross-mode-counts";
        if (!determinismDetail.empty()) out << "; first=" << determinismDetail;
        out << ")\n";
        out << "repeat,pose,instances,view_depth,setview_ms,query_ms,visible_count,after_toggle\n";
        out << rows;
        out.flush();
        return out.good();
    }
};

// --- helpers -----------------------------------------------------------------

[[nodiscard]] bool VecEq(const Vector3& a, const Vector3& b) {
    return a.x == b.x && a.y == b.y && a.z == b.z;
}

[[nodiscard]] bool PoseEqual(const nosp::camera::OrbitPose& a, const nosp::camera::OrbitPose& b) {
    if (!VecEq(a.position, b.position) || !VecEq(a.target, b.target) || !VecEq(a.up, b.up)) {
        return false;
    }
    if (a.azimuthDeg != b.azimuthDeg || a.elevationDeg != b.elevationDeg ||
        a.radius != b.radius) {
        return false;
    }
    if (a.camera.fovy != b.camera.fovy || a.camera.projection != b.camera.projection) {
        return false;
    }
    return VecEq(a.camera.position, b.camera.position) && VecEq(a.camera.target, b.camera.target) &&
           VecEq(a.camera.up, b.camera.up);
}

[[nodiscard]] bool ScenesByteIdentical(const nosp::spatial::demo::DemoScene& a,
                                       const nosp::spatial::demo::DemoScene& b) {
    if (a.instances.size() != b.instances.size()) return false;
    if (a.worldBounds.size() != b.worldBounds.size()) return false;
    if (a.meshSha256 != b.meshSha256) return false;
    for (std::size_t i = 0; i < a.instances.size(); ++i) {
        if (std::memcmp(&a.instances[i].transform, &b.instances[i].transform, sizeof(Matrix)) != 0) {
            return false;
        }
        if (std::memcmp(&a.instances[i].worldBounds, &b.instances[i].worldBounds,
                        sizeof(BoundingBox)) != 0) {
            return false;
        }
        if (std::memcmp(&a.worldBounds[i], &b.worldBounds[i], sizeof(BoundingBox)) != 0) {
            return false;
        }
    }
    return true;
}

/// Per-pose fingerprint of the SORTED visible set: count + FNV-1a over ids.
struct PoseDigest {
    std::size_t count = 0;
    std::uint64_t hash = 0;
    bool operator==(const PoseDigest&) const = default;
};

// --- one scene size ----------------------------------------------------------

/// Runs checks + warm-up + timed repeats for ONE instance count. Returns a
/// process exit code (0 ok, 1 IO, 2 scene, 3 parity, 4 determinism); fills
/// `csv` with meta and per-call rows.
int RunScene(const Options& opt, std::uint64_t instanceCount, const BoundingBox& meshBounds,
             CsvOutput& csv) {
    std::printf("scene instances=%llu poses=%zu repeats=%d mode: off,on alternating\n",
                static_cast<unsigned long long>(instanceCount), opt.poses, opt.repeats);
    std::fflush(stdout);

    // --- build the canonical bunny scene (no synthetic fallback, ever) ------
    std::string error;
    const nosp::benchmark::SceneSpec spec{ nosp::benchmark::SceneDistribution::GAUSSIAN_CLUSTER,
                                           instanceCount, opt.seed, kExtent, meshBounds };
    const std::string repoRoot = RepoRootFromSource();
    nosp::spatial::demo::DemoScene scene =
        nosp::spatial::demo::BuildBunnyInstanceScene(spec, error);
    if (scene.instances.empty() && !repoRoot.empty()) {
        scene = nosp::spatial::demo::BuildBunnyInstanceScene(spec, error, repoRoot);
    }
    if (scene.instances.empty()) {
        std::fprintf(stderr, "nosp_view_depth_ab: BuildBunnyInstanceScene failed: %s\n",
                     error.c_str());
        csv.Meta("scene.error", error);
        return 2;
    }

    nosp::spatial::DominantAxisIndex index;
    nosp::spatial::BruteForceIndex oracle;
    index.Build(scene.worldBounds);
    oracle.Build(scene.worldBounds);
    index.SetViewDepthT(kViewDepthT);

    // --- rule 1: ONE seeded pose set shared by both modes -------------------
    nosp::camera::OrbitParams orbit;
    orbit.count = static_cast<int>(opt.poses);
    orbit.radius = 0.0f; // auto-fit from the scene bounds (demo behaviour)
    const std::vector<nosp::camera::OrbitPose> poses =
        nosp::camera::OrbitRig::Generate(scene.sceneBounds, orbit);
    if (poses.size() != opt.poses) {
        std::fprintf(stderr, "nosp_view_depth_ab: OrbitRig::Generate returned %zu poses, "
                             "expected %zu\n",
                     poses.size(), opt.poses);
        return 1;
    }

    // Frusta are precomputed: frustum extraction is not part of SetView or
    // Query and must not pollute either side's timing.
    std::vector<nosp::spatial::Frustum> frusta;
    frusta.reserve(poses.size());
    for (const nosp::camera::OrbitPose& pose : poses) {
        frusta.push_back(nosp::render::MakeFrustumFromCamera(pose.camera, kAspect, kNearD, kFarD));
    }

    // Zero-alloc query loop: buffers reserved once, cleared per call.
    std::vector<std::size_t> visA;
    std::vector<std::size_t> visB;
    visA.reserve(static_cast<std::size_t>(instanceCount));
    visB.reserve(static_cast<std::size_t>(instanceCount));

    // --- HTP parity: set-exact vs the BruteForceIndex oracle, both modes ----
    for (int m = 0; m < 2; ++m) {
        const bool viewDepth = (m == 1);
        index.SetViewDepthEnabled(viewDepth);
        for (std::size_t i = 0; i < poses.size(); ++i) {
            index.SetView(poses[i].camera);
            visA.clear();
            index.Query(frusta[i], visA);
            visB.clear();
            oracle.Query(frusta[i], visB);
            std::sort(visA.begin(), visA.end());
            std::sort(visB.begin(), visB.end());
            const nosp::spatial::demo::ParityResult pr =
                nosp::spatial::demo::CompareVisibleSets(visA, visB);
            ++csv.parityComparisons;
            if (!pr.Exact()) {
                ++csv.parityMismatches;
                char buf[256];
                std::snprintf(buf, sizeof(buf),
                              "instances=%llu pose=%zu mode=%s |A\\B|=%zu |B\\A|=%zu",
                              static_cast<unsigned long long>(instanceCount), i,
                              viewDepth ? "on" : "off", pr.onlyIndex, pr.onlyOracle);
                csv.parityDetail = buf;
                std::fprintf(stderr, "nosp_view_depth_ab: PARITY FAIL: %s\n", buf);
                return 3;
            }
        }
    }
    std::printf("  parity PASS (%zu set-exact comparisons so far)\n", csv.parityComparisons);
    std::fflush(stdout);

    // --- HTP determinism -----------------------------------------------------
    auto failDeterminism = [&](const std::string& what) {
        ++csv.determinismFailures;
        char head[96];
        std::snprintf(head, sizeof(head), "instances=%llu: ",
                      static_cast<unsigned long long>(instanceCount));
        csv.determinismDetail = std::string(head) + what;
        std::fprintf(stderr, "nosp_view_depth_ab: DETERMINISM FAIL: %s\n",
                     csv.determinismDetail.c_str());
    };

    // (a) same seed => same poses (generated twice, every pose field compared)
    {
        ++csv.determinismChecks;
        const std::vector<nosp::camera::OrbitPose> poses2 =
            nosp::camera::OrbitRig::Generate(scene.sceneBounds, orbit);
        if (poses2.size() != poses.size()) {
            failDeterminism("regenerated pose count differs");
            return 4;
        }
        for (std::size_t i = 0; i < poses.size(); ++i) {
            if (!PoseEqual(poses[i], poses2[i])) {
                failDeterminism("regenerated pose differs at index " + std::to_string(i));
                return 4;
            }
        }
    }

    // (b) same seed => byte-identical scene (rebuilt from the same spec)
    {
        ++csv.determinismChecks;
        std::string rebuildError;
        nosp::spatial::demo::DemoScene scene2 =
            nosp::spatial::demo::BuildBunnyInstanceScene(spec, rebuildError);
        if (scene2.instances.empty() && !repoRoot.empty()) {
            scene2 = nosp::spatial::demo::BuildBunnyInstanceScene(spec, rebuildError, repoRoot);
        }
        if (scene2.instances.empty()) {
            failDeterminism("scene rebuild failed: " + rebuildError);
            return 4;
        }
        if (!ScenesByteIdentical(scene, scene2)) {
            failDeterminism("scene rebuild is not byte-identical for the same seed");
            return 4;
        }
    }

    // (c)(d)(e) same seed => same visible counts + sorted-set hashes: run the
    // pass twice per mode and compare digests; then assert the two modes saw
    // identical per-pose counts (membership itself is set-exact via parity).
    auto digestPass = [&](bool viewDepth) {
        index.SetViewDepthEnabled(viewDepth);
        std::vector<PoseDigest> digests;
        digests.reserve(poses.size());
        for (std::size_t i = 0; i < poses.size(); ++i) {
            index.SetView(poses[i].camera);
            visA.clear();
            index.Query(frusta[i], visA);
            std::sort(visA.begin(), visA.end());
            std::uint64_t h = 14695981039346656037ull; // FNV-1a 64 offset basis
            h ^= static_cast<std::uint64_t>(i);
            h *= 1099511628211ull; // FNV-1a 64 prime
            for (const std::size_t id : visA) {
                h ^= static_cast<std::uint64_t>(id);
                h *= 1099511628211ull;
            }
            digests.push_back(PoseDigest{ visA.size(), h });
        }
        return digests;
    };

    std::vector<PoseDigest> offCounts;
    std::vector<PoseDigest> onCounts;
    {
        ++csv.determinismChecks;
        std::vector<PoseDigest> off1 = digestPass(false);
        const std::vector<PoseDigest> off2 = digestPass(false);
        if (off1 != off2) {
            bool located = false;
            for (std::size_t i = 0; i < off1.size() && i < off2.size(); ++i) {
                if (!(off1[i] == off2[i])) {
                    failDeterminism("view-depth OFF pass rerun differs at pose " +
                                    std::to_string(i));
                    located = true;
                    break;
                }
            }
            if (!located) failDeterminism("view-depth OFF pass rerun differs in size");
            return 4;
        }
        offCounts = std::move(off1);
    }
    {
        ++csv.determinismChecks;
        onCounts = digestPass(true);
        const std::vector<PoseDigest> on2 = digestPass(true);
        if (onCounts != on2) {
            bool located = false;
            for (std::size_t i = 0; i < onCounts.size() && i < on2.size(); ++i) {
                if (!(onCounts[i] == on2[i])) {
                    failDeterminism("view-depth ON pass rerun differs at pose " +
                                    std::to_string(i));
                    located = true;
                    break;
                }
            }
            if (!located) failDeterminism("view-depth ON pass rerun differs in size");
            return 4;
        }
        // (e) cross-mode: identical visible COUNTS per pose.
        ++csv.determinismChecks;
        if (offCounts.size() != onCounts.size()) {
            failDeterminism("cross-mode digest sizes differ");
            return 4;
        }
        for (std::size_t i = 0; i < offCounts.size(); ++i) {
            if (offCounts[i].count != onCounts[i].count) {
                failDeterminism("visible count differs between modes at pose " +
                                std::to_string(i));
                return 4;
            }
        }
    }
    std::printf("  determinism PASS (%zu checks so far)\n", csv.determinismChecks);
    std::fflush(stdout);

    // --- rule 2: warm-up, `warmup` full passes per mode, untimed ------------
    std::size_t warmSum = 0;
    for (int w = 0; w < opt.warmup; ++w) {
        for (int m = 0; m < 2; ++m) {
            const bool viewDepth = (m == 1);
            index.SetViewDepthEnabled(viewDepth);
            for (std::size_t i = 0; i < poses.size(); ++i) {
                index.SetView(poses[i].camera);
                visA.clear();
                index.Query(frusta[i], visA);
                warmSum += visA.size();
            }
        }
    }
    if (opt.warmup > 0) {
        std::printf("  warmup PASS (%d passes x 2 modes, visible-sum=%zu)\n", opt.warmup, warmSum);
        std::fflush(stdout);
    }

    // --- rules 1+3: timed repeats over the SAME poses, alternating modes ----
    for (int r = 0; r < opt.repeats; ++r) {
        const bool viewDepth = (r % 2) == 1; // off,on,off,on,...
        index.SetViewDepthEnabled(viewDepth);
        for (std::size_t i = 0; i < poses.size(); ++i) {
            const Camera3D& cam = poses[i].camera;
            const auto t0 = Clock::now();
            index.SetView(cam);
            const auto t1 = Clock::now();
            visA.clear();
            const auto t2 = Clock::now();
            index.Query(frusta[i], visA);
            const auto t3 = Clock::now();
            csv.Row(r, i, instanceCount, viewDepth, ToMs(t1 - t0), ToMs(t3 - t2), visA.size(),
                    i == 0);
        }
        if ((r + 1) % 10 == 0 || (r + 1) == opt.repeats) {
            std::printf("  repeat %d/%d done (%s)\n", r + 1, opt.repeats,
                        viewDepth ? "on" : "off");
            std::fflush(stdout);
        }
    }

    std::printf("scene instances=%llu COMPLETE (%d repeats x %zu poses x 2 timings)\n\n",
                static_cast<unsigned long long>(instanceCount), opt.repeats, opt.poses);
    std::fflush(stdout);
    return 0;
}

} // namespace

int main(int argc, char** argv) {
    Options opt;
    const ParseResult parsed = ParseArgs(argc, argv, opt);
    if (parsed == ParseResult::Help) return 0;
    if (parsed == ParseResult::Error) return 1;

    // --- environment metadata (recorded before any measurement) -------------
    const std::string osName = QueryOsName();
    const std::string cpuBrand = QueryCpuBrand();
    const unsigned int logicalCpus = std::thread::hardware_concurrency();
    const std::string compilerId = CompilerId();
    const ThreadPin pin = PinThreadAffinity();
    const std::string powerPlan = QueryPowerPlan();
    const std::string timestamp = NowLocal();

    CsvOutput csv;
    csv.path = opt.out;
    csv.rows.reserve(kCsvReserveBytes);

    csv.Meta("generated", timestamp);
    csv.Meta("machine.os", osName);
    csv.Meta("machine.cpu", cpuBrand);
    csv.Meta("machine.cpu_logical", std::to_string(logicalCpus));
    csv.Meta("machine.compiler", compilerId);
    csv.Meta("machine.cpp_standard", std::to_string(__cplusplus));
    csv.Meta("thread.affinity", pin.affinity);
    csv.Meta("thread.processor_number", pin.processorNumber);
    csv.Meta("thread.core_type", pin.coreType);
    csv.Meta("power.plan", powerPlan);
    csv.Meta("config.poses", std::to_string(opt.poses));
    csv.Meta("config.repeats", std::to_string(opt.repeats));
    csv.Meta("config.warmup_passes_per_mode", std::to_string(opt.warmup));
    csv.Meta("config.seed", std::to_string(opt.seed));
    {
        std::string list;
        for (std::size_t i = 0; i < opt.instances.size(); ++i) {
            if (i > 0) list += ",";
            list += std::to_string(opt.instances[i]);
        }
        csv.Meta("config.instances", list);
    }
    csv.Meta("config.scene_distribution",
             std::string(nosp::benchmark::SceneDistributionName(
                 nosp::benchmark::SceneDistribution::GAUSSIAN_CLUSTER)) +
                 " extent=" + std::to_string(kExtent));
    csv.Meta("config.frustum", "aspect=1280/720 near=0.1 far=1000 (precomputed, untimed)");
    csv.Meta("config.view_depth_t", std::to_string(kViewDepthT));
    csv.Meta("config.clock", "std::chrono::steady_clock");
    csv.Meta("config.timing", "per-call SetView and Query measured separately");
    csv.Meta("config.alternation", "repeat%2==0 -> view_depth off, repeat%2==1 -> on");
    csv.Meta("config.toggle_isolation",
             "SetViewDepthEnabled and its Repartition run outside the timers; pose 0 of each "
             "repeat is the first timed call after the toggle, marked after_toggle=1, excluded "
             "from the per-repeat medians and reported separately");
    csv.Meta("threshold.rule", "max(0.05 ms, 5% of view-depth-OFF median), decided before "
                               "results (plan golden rule 5)");

    std::printf("nosp_view_depth_ab: headless view-depth A/B\n");
    std::printf("  out=%s poses=%zu repeats=%zu warmup=%d seed=%llu\n", opt.out.c_str(),
                opt.poses, static_cast<std::size_t>(opt.repeats), opt.warmup,
                static_cast<unsigned long long>(opt.seed));
    std::printf("  os=%s\n  cpu=%s (logical=%u)\n  compiler=%s\n  thread=%s, processor %s, %s\n",
                osName.c_str(), cpuBrand.c_str(), logicalCpus, compilerId.c_str(),
                pin.affinity.c_str(), pin.processorNumber.c_str(), pin.coreType.c_str());
    std::printf("  power plan=%s\n", powerPlan.c_str());
    std::fflush(stdout);

    // --- canonical bunny: never substituted ---------------------------------
    nosp::spatial::demo::BunnyInstanceMesh mesh;
    {
        std::string error;
        mesh = nosp::spatial::demo::LoadBunnyInstanceMesh(error);
        if (!mesh.ok) {
            const std::string root = RepoRootFromSource();
            if (!root.empty()) mesh = nosp::spatial::demo::LoadBunnyInstanceMesh(error, root);
        }
        if (!mesh.ok) {
            std::fprintf(stderr, "nosp_view_depth_ab: %s\n", error.c_str());
            csv.Meta("scene.error", error);
            if (!csv.Write()) {
                std::fprintf(stderr, "nosp_view_depth_ab: failed to write %s\n",
                             csv.path.c_str());
                return 1;
            }
            return 2;
        }
    }
    const BoundingBox meshBounds = mesh.localBounds;
    std::printf("  bunny loaded (sha=%.8s)\n\n", mesh.meshSha256.c_str());
    std::fflush(stdout);

    int rc = 0;
    for (std::size_t s = 0; s < opt.instances.size() && rc == 0; ++s) {
        rc = RunScene(opt, opt.instances[s], meshBounds, csv);
    }
    if (rc == 0 && std::strcmp(csv.ParityStatus(), "PASS") != 0) rc = 3;
    if (rc == 0 && std::strcmp(csv.DeterminismStatus(), "PASS") != 0) rc = 4;

    if (!csv.Write()) {
        std::fprintf(stderr, "nosp_view_depth_ab: failed to write CSV: %s\n", csv.path.c_str());
        if (rc == 0) rc = 1;
    }

    std::printf("nosp_view_depth_ab: %s  rows=%zu  parity=%s  determinism=%s  csv=%s\n",
                rc == 0 ? "OK" : "FAILED", csv.rowCount, csv.ParityStatus(),
                csv.DeterminismStatus(), csv.path.c_str());
    std::fflush(stdout);
    return rc;
}
