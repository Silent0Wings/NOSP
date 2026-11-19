// nosp_datagen — headless ground-truth dataset generator CLI.
// plan_batch_data_collector.md §3. Own main(): excluded from nosp_app via
// the CMake `.*DatagenMain\.cpp$` glob filter.
//
//   nosp_datagen --out PATH [--mesh OBJ] [--views N] [--threads N] [--rays M]
//                [--steps K] [--radius R] [--seed S] [--checkpoint K] [--resume]
//                Collects ground truth on a REAL mesh: the canonical Stanford
//                Bunny (SHA-256 verified) unless --mesh names another OBJ file.
//                There is deliberately no synthetic-scene option
//                (bunny-ground-truth-dataset). Writes PATH, PATH.ckpt and
//                PATH.provenance.json (mesh + geometry SHA-256, parameters).
//   nosp_datagen --check-mesh
//                headless mesh-report mode: loads the canonical Stanford Bunny
//                and prints its triangle count and bounds, then exits. Creates
//                no window and collects no dataset (mesh-asset-pipeline).
//
//   nosp_datagen --config FILE.json [flags]   (run-config-and-determinism)
//                FILE is a JSON object of flag names without "--" (string /
//                number values; true for a switch). Its flags are applied
//                BEFORE the command-line ones, so defaults < file < command
//                line whatever the position of --config. Keys starting with
//                "_" are metadata and ignored. Every successful collection
//                writes PATH.config.json in this format (without "out"), so
//                `--config PATH.config.json --out NEW` regenerates the run.
//                `--key=value` is accepted for every valued flag.
//                Limits: the radius-mode flags (--radius, --radius-scales,
//                --radius-range) stay mutually exclusive ACROSS file and
//                command line (a file with radius-scales plus --radius on the
//                command line exits 3); --mesh / --poses paths are recorded as
//                given, so replay from the same directory or pass absolute
//                paths.
//
// Exit codes: 0 = success, 2 = collection/validation failure (including a
// missing, unreadable or hash-mismatched mesh), 3 = usage error.

#include "nosp/spatial/BatchDataCollector.hpp"
#include "nosp/spatial/DatasetProvenance.hpp"
#include "nosp/render/MeshAsset.hpp"

#include "nlohmann/json.hpp"

#include <cerrno>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <ctime>
#include <exception>
#include <filesystem>
#include <fstream>
#include <map>
#include <string>
#include <vector>

namespace {

/// The commit the collection RAN at (provenance `build_git_commit`): `git rev-parse
/// HEAD` in the current directory, or "unknown". Read at run time on purpose
/// (owner decision 2026-10-17, `unexplained-tool-relinks`): a configure-time
/// define changed the binary on every commit and voided every playground verdict
/// that recorded nosp_datagen's sha256.
std::string RunTimeGitHead() {
#ifdef _WIN32
    FILE* pipe = _popen("git rev-parse HEAD 2>nul", "r");
#else
    FILE* pipe = popen("git rev-parse HEAD 2>/dev/null", "r");
#endif
    if (!pipe) return "unknown";
    char buf[128] = {};
    std::string head;
    if (std::fgets(buf, sizeof(buf), pipe)) head = buf;
#ifdef _WIN32
    _pclose(pipe);
#else
    pclose(pipe);
#endif
    while (!head.empty() && (head.back() == '\n' || head.back() == '\r' || head.back() == ' ')) head.pop_back();
    if (head.size() != 40 || head.find_first_not_of("0123456789abcdef") != std::string::npos) return "unknown";
    return head;
}

void PrintUsage() {
    std::fprintf(stderr,
                 "usage: nosp_datagen --out PATH [--mesh OBJ] [--views N] [--threads N]\n"
                 "                    [--rays M] [--steps K] [--radius R] [--seed S]\n"
                 "                    [--radius-scales S1,S2,...] [--radius-range MIN:MAX\n"
                 "                    --radius-dist log-uniform] [--radius-absolute]\n"
                 "                    [--radius-seed S] [--checkpoint K] [--resume]\n"
                 "                    [--path great_circle[:INCL[:PHASE]] | helix[:TURNS[:BAND]]]\n"
                 "\n"
                 "  --out PATH       output .nospds file (required); PATH.provenance.json\n"
                 "                   is written beside it\n"
                 "  --mesh OBJ       mesh to collect on (default: the canonical Stanford Bunny,\n"
                 "                   SHA-256 verified). There is no synthetic-scene option.\n"
                 "  --views N        orbit direction count (default 64): the pose count in\n"
                 "                   Fixed/LogUniform mode, directions PER SHELL in Shells mode\n"
                 "  --threads N      worker threads, 0 = hardware (default 0)\n"
                 "  --rays M         M x M ray grid per view, clamped [16,128] (default 64)\n"
                 "  --steps K        candidate offset steps; schema v2 requires 50 (default 50)\n"
                 "  --radius R       Fixed mode orbit radius, 0 = auto-fit (default 0); mutually\n"
                 "                   exclusive with --radius-scales / --radius-range\n"
                 "  --radius-scales S1,S2,...\n"
                 "                   Shells mode: one shell per scale (of the auto-fit radius\n"
                 "                   unless --radius-absolute); pose index = shell*views+direction\n"
                 "  --radius-range MIN:MAX --radius-dist log-uniform\n"
                 "                   LogUniform mode: --views poses, each at its own stratified\n"
                 "                   log-uniform radius in [MIN, MAX] (scale units unless\n"
                 "                   --radius-absolute)\n"
                 "  --radius-absolute\n"
                 "                   --radius-scales / --radius-range are absolute world-unit\n"
                 "                   radii, not multiples of the auto-fit radius\n"
                 "  --radius-seed S  LogUniform per-pose stratified-jitter seed (default 2027)\n"
                 "  --families LIST  extra split families scored per view and written to\n"
                 "                   PATH.nospfam: camera_frame,free_oriented,pca (axis and\n"
                 "                   view_depth are always in the main file). Not with --resume.\n"
                 "  --view-depth-range R  the sidecar view_depth family's slide: band (default,\n"
                 "                   the frozen 19-step band) or camera_to_far (stations from\n"
                 "                   the camera to the object's far side; one-sided ones kept\n"
                 "                   as degenerate). Needs view_depth in --families.\n"
                 "  --view-depth-steps N  its station count (default 19 band / 64 camera_to_far)\n"
                 "  --path P         ordered pose path instead of the Fibonacci scatter; record\n"
                 "                   order = path order; Fixed radius only. great_circle[:INCL\n"
                 "                   [:PHASE]] (deg, defaults 0:0) or helix[:TURNS[:BAND]]\n"
                 "                   (defaults 4:80 deg). --views is the pose count.\n"
                 "  --fovy D         vertical field of view, degrees, in (1,179) (default 45)\n"
                 "  --aspect A       ray-grid / viewport aspect in [0.25,4] (default 1)\n"
                 "  --roll-deg R     camera roll about the view axis, [-180,180] (default 0);\n"
                 "                   non-zero records basis quaternions. Scatter orbit only\n"
                 "  --target-offset F  pan the aim point F bounding-sphere radii across the image\n"
                 "                   plane, [0,2] (default 0); refused if the object leaves the frame\n"
                 "  --target-bearing-deg B  direction of that pan, [0,360) (default 0)\n"
                 "  --fit-mode M     fixed_radius (radius = auto-fit at 45 deg whatever --fovy) |\n"
                 "                   refit (auto-fit recomputed from --fovy; default)\n"
                 "  --seed S         recorded in the provenance; the Fixed / Shells / LogUniform scatter is deterministic and does not use it\n"
                 "  --checkpoint K   records per checkpoint flush (default 16)\n"
                 "  --poses F        collect exactly the poses of F (the --dump-poses CSV format;\n"
                 "                   its sha256 is recorded in the provenance)\n"
                 "  --dump-poses P   write the collector's pose list (CSV, same orbit flags) to P\n"
                 "                   and exit without collecting (no --out needed)\n"
                 "  --check-mesh     load the canonical Stanford Bunny, print its vertex and\n"
                 "                   triangle counts and its bounds, then exit 0. Creates no\n"
                 "                   window and collects no dataset; ignores --out.\n"
                 "  --smoke          smoke test mode: runs collection and cleans up scratch\n"
                 "                   output on exit (no stray artefacts left in build tree)\n"
                 "  --resume         continue from an existing checkpoint\n"
                 "  --hier           also write PATH.hier: the NOSPHIE label tree of every view\n"
                 "                   (HierarchicalLabeler on the same cached ray grid), in pose order.\n"
                 "                   Resume and checkpoints cover it. Off by default: without it the\n"
                 "                   .nospds, .ckpt and provenance bytes are unchanged\n"
                 "  --hier-max-depth D  deepest label tree per view, [1,3] (default 3); needs --hier\n");
}

[[nodiscard]] bool ParseU32(const char* text, std::uint32_t& out) {
    if (text == nullptr || *text == '\0') return false;
    // strtoul wraps "-1" to 0xFFFFFFFF WITHOUT setting ERANGE, and on
    // Windows (32-bit unsigned long) the range check below can never fire —
    // so reject sign-prefixed input outright: a negative value must be a
    // usage error, not a 4-billion-view config.
    if (*text == '-') return false;
    errno = 0;
    char* end = nullptr;
    const unsigned long v = std::strtoul(text, &end, 10);
    if (end == text || *end != '\0') return false;
    if (errno == ERANGE || v > 0xFFFFFFFFul) return false;
    out = static_cast<std::uint32_t>(v);
    return true;
}

[[nodiscard]] bool ParseU64(const char* text, std::uint64_t& out) {
    if (text == nullptr || *text == '\0') return false;
    if (*text == '-') return false; // same wrap hazard as ParseU32
    errno = 0;
    char* end = nullptr;
    const unsigned long long v = std::strtoull(text, &end, 10);
    if (end == text || *end != '\0') return false;
    if (errno == ERANGE) return false;
    out = static_cast<std::uint64_t>(v);
    return true;
}

[[nodiscard]] bool ParseFloat(const char* text, float& out) {
    if (text == nullptr || *text == '\0') return false;
    char* end = nullptr;
    const float v = std::strtof(text, &end);
    if (end == text || *end != '\0') return false;
    out = v;
    return true;
}

/// "0.4,0.6,1,2,4,8" -> {0.4f, 0.6f, 1.0f, 2.0f, 4.0f, 8.0f}. Empty entries
/// (e.g. a trailing comma) are rejected, never silently skipped.
[[nodiscard]] bool ParseFloatList(const char* text, std::vector<float>& out) {
    if (text == nullptr || *text == '\0') return false;
    out.clear();
    std::string s(text);
    std::size_t start = 0;
    while (start <= s.size()) {
        const std::size_t comma = s.find(',', start);
        const std::string tok = s.substr(start, comma == std::string::npos ? std::string::npos
                                                                            : comma - start);
        float v = 0.0f;
        if (!ParseFloat(tok.c_str(), v)) return false;
        out.push_back(v);
        if (comma == std::string::npos) break;
        start = comma + 1;
    }
    return !out.empty();
}

/// "0.4:8" -> (0.4f, 8.0f).
[[nodiscard]] bool ParseFloatRange(const char* text, float& lo, float& hi) {
    if (text == nullptr || *text == '\0') return false;
    const std::string s(text);
    const std::size_t colon = s.find(':');
    if (colon == std::string::npos) return false;
    return ParseFloat(s.substr(0, colon).c_str(), lo) &&
           ParseFloat(s.substr(colon + 1).c_str(), hi);
}

/// PATH.config.json: the replayable flag set of the run that wrote PATH.
std::filesystem::path ConfigPathFor(const std::filesystem::path& out) {
    return std::filesystem::path(out.string() + ".config.json");
}

/// Flags that select a mode or name a scratch output rather than describe the
/// collection; never written to, nor accepted from, a config file.
bool IsNonReplayFlag(const std::string& key) {
    return key == "config" || key == "out" || key == "smoke" || key == "resume" ||
           key == "check-mesh" || key == "dump-poses" || key == "help";
}

/// Expands --config FILE (its flags first) and --key=value (two tokens) into
/// the token list the flag parser reads. Returns false with `err` set on a
/// usage error.
[[nodiscard]] bool ExpandArgs(int argc, char** argv, std::vector<std::string>& out, std::string& err) {
    std::vector<std::string> fromFile;
    std::vector<std::string> fromCli;
    bool configSeen = false;
    for (int i = 1; i < argc; ++i) {
        std::string arg = argv[i];
        if (arg == "--config" || arg.rfind("--config=", 0) == 0) {
            std::string path;
            if (arg == "--config") {
                if (i + 1 >= argc) { err = "missing value for --config"; return false; }
                path = argv[++i];
            } else {
                path = arg.substr(std::strlen("--config="));
            }
            if (configSeen) { err = "--config may be given once"; return false; }
            configSeen = true;
            std::ifstream in(path, std::ios::binary);
            if (!in) { err = "cannot open --config file: " + path; return false; }
            nlohmann::json j = nlohmann::json::parse(in, nullptr, /*allow_exceptions=*/false);
            if (j.is_discarded() || !j.is_object()) {
                err = "--config file is not a JSON object: " + path;
                return false;
            }
            for (const auto& [key, value] : j.items()) {
                if (!key.empty() && key[0] == '_') continue; // metadata
                if (IsNonReplayFlag(key)) {
                    err = "--config file may not set '" + key + "': " + path;
                    return false;
                }
                if (value.is_boolean()) {
                    if (value.get<bool>()) fromFile.push_back("--" + key);
                } else if (value.is_string()) {
                    fromFile.push_back("--" + key);
                    fromFile.push_back(value.get<std::string>());
                } else if (value.is_number()) {
                    fromFile.push_back("--" + key);
                    fromFile.push_back(value.dump());
                } else {
                    err = "--config key '" + key + "' must be a string, number or true: " + path;
                    return false;
                }
            }
            continue;
        }
        const std::size_t eq = arg.find('=');
        if (arg.rfind("--", 0) == 0 && eq != std::string::npos) {
            fromCli.push_back(arg.substr(0, eq));
            fromCli.push_back(arg.substr(eq + 1));
        } else {
            fromCli.push_back(std::move(arg));
        }
    }
    out = std::move(fromFile);
    out.insert(out.end(), fromCli.begin(), fromCli.end());
    return true;
}

/// Writes PATH.config.json: every replayable flag the run used (last value
/// wins, as in the parser) plus "_"-prefixed metadata the replay ignores.
[[nodiscard]] bool WriteRunConfig(const std::filesystem::path& out, const std::vector<std::string>& tokens,
                                  const std::string& gitHead, std::string& err) {
    std::map<std::string, nlohmann::json> flags;
    for (std::size_t i = 0; i < tokens.size(); ++i) {
        if (tokens[i].rfind("--", 0) != 0) continue;
        const std::string key = tokens[i].substr(2);
        const bool hasValue = i + 1 < tokens.size() && tokens[i + 1].rfind("--", 0) != 0;
        if (!IsNonReplayFlag(key)) {
            flags[key] = hasValue ? nlohmann::json(tokens[i + 1]) : nlohmann::json(true);
        }
        if (hasValue) ++i;
    }
    nlohmann::json j = nlohmann::json::object();
    for (const auto& [key, value] : flags) j[key] = value;
#if defined(_MSC_VER)
    j["_compiler"] = "MSVC " + std::to_string(_MSC_FULL_VER);
#elif defined(__clang__) || defined(__GNUC__)
    j["_compiler"] = std::string(__VERSION__);
#else
    j["_compiler"] = "unknown";
#endif
    j["_build_git_commit"] = gitHead;
    const std::time_t now = std::time(nullptr);
    char stamp[32] = {};
    std::tm utc{};
#ifdef _WIN32
    gmtime_s(&utc, &now);
#else
    gmtime_r(&now, &utc);
#endif
    std::strftime(stamp, sizeof(stamp), "%Y-%m-%dT%H:%M:%SZ", &utc);
    j["_written_utc"] = stamp;
    j["_tool"] = "nosp_datagen";
    j["_replay"] = "nosp_datagen --config <this file> --out NEW.nospds";

    std::ofstream f(ConfigPathFor(out), std::ios::binary | std::ios::trunc);
    if (!f) { err = "cannot write " + ConfigPathFor(out).string(); return false; }
    f << j.dump(2) << '\n';
    return static_cast<bool>(f);
}

/// --smoke cleanup: the dataset, its checkpoint and its provenance and config
/// sidecars. Only reached for paths the startup check proved did not exist.
void RemoveSmokeScratch(const std::filesystem::path& out) {
    std::error_code ec;
    std::filesystem::remove(out, ec);
    std::filesystem::remove(out.string() + ".ckpt", ec);
    std::filesystem::remove(nosp::spatial::ProvenancePathFor(out), ec);
    std::filesystem::remove(ConfigPathFor(out), ec);
    std::filesystem::remove(out.string() + ".hier", ec);
    std::filesystem::remove(out.string() + ".hier.ckpt", ec);
    std::filesystem::remove(out.string() + ".hier.journal", ec);
}

} // namespace

int main(int rawArgc, char** rawArgv) {
    std::vector<std::string> tokens;
    {
        std::string expandErr;
        if (!ExpandArgs(rawArgc, rawArgv, tokens, expandErr)) {
            std::fprintf(stderr, "[datagen] %s\n", expandErr.c_str());
            return 3;
        }
    }
    // The parser below reads argv[1..argc); point it at the expanded tokens.
    std::vector<char*> argvStore;
    argvStore.reserve(tokens.size() + 2);
    argvStore.push_back(rawArgv[0]);
    for (std::string& t : tokens) argvStore.push_back(t.data());
    argvStore.push_back(nullptr);
    const int argc = static_cast<int>(argvStore.size()) - 1;
    char** argv = argvStore.data();

    nosp::spatial::DatasetGenConfig cfg;
    bool outGiven = false;
    bool checkMeshOnly = false;
    std::string dumpPosesPath;
    std::string meshArg; // empty = canonical bunny
    bool radiusScalesGiven = false;
    bool radiusRangeGiven = false;
    std::string radiusDistArg; // "" or "log-uniform"
    bool smokeMode = false;
    bool hierDepthGiven = false;

    for (int i = 1; i < argc; ++i) {
        const std::string arg = argv[i];
        auto needValue = [&](const char* flag) -> const char* {
            if (i + 1 >= argc) {
                std::fprintf(stderr, "[datagen] missing value for %s\n", flag);
                return nullptr;
            }
            return argv[++i];
        };

        if (arg == "--mesh") {
            const char* v = needValue("--mesh");
            if (!v) return 3;
            meshArg = v;
        } else if (arg == "--out") {
            const char* v = needValue("--out");
            if (!v) return 3;
            cfg.outputPath = v;
            outGiven = true;
        } else if (arg == "--fovy" || arg == "--aspect" || arg == "--roll-deg" ||
                   arg == "--target-offset" || arg == "--target-bearing-deg") {
            // orbit-target-fov-roll-sweeps: camera dimensions. Validated ranges; a bad
            // value is a usage error (exit 3), never coerced. Defaults are the
            // pre-existing constants, so omitting these flags changes no byte.
            const char* v = needValue(arg.c_str());
            if (!v) return 3;
            float x = 0.0f;
            float lo = 0.0f, hi = 0.0f;
            bool loOpen = false, hiOpen = false;
            float* dst = nullptr;
            if (arg == "--fovy") { dst = &cfg.fovyDeg; lo = 1.0f; hi = 179.0f; loOpen = hiOpen = true; }
            else if (arg == "--aspect") { dst = &cfg.aspectRatio; lo = 0.25f; hi = 4.0f; }
            else if (arg == "--roll-deg") { dst = &cfg.rollDeg; lo = -180.0f; hi = 180.0f; }
            else if (arg == "--target-offset") { dst = &cfg.targetOffsetFrac; lo = 0.0f; hi = 2.0f; }
            else { dst = &cfg.targetBearingDeg; lo = 0.0f; hi = 360.0f; hiOpen = true; }
            const bool ok = ParseFloat(v, x) && std::isfinite(x) &&
                            (loOpen ? x > lo : x >= lo) && (hiOpen ? x < hi : x <= hi);
            if (!ok) {
                std::fprintf(stderr, "[datagen] invalid %s value: %s (must be in %c%g, %g%c)\n",
                             arg.c_str(), v, loOpen ? '(' : '[', double(lo), double(hi), hiOpen ? ')' : ']');
                return 3;
            }
            *dst = x;
        } else if (arg == "--fit-mode") {
            const char* v = needValue("--fit-mode");
            if (!v) return 3;
            const std::string m = v;
            if (m == "fixed_radius") cfg.fitMode = nosp::spatial::FitMode::FixedRadius;
            else if (m == "refit") cfg.fitMode = nosp::spatial::FitMode::Refit;
            else {
                std::fprintf(stderr, "[datagen] invalid --fit-mode value: %s (fixed_radius | refit)\n", v);
                return 3;
            }
        } else if (arg == "--views") {
            const char* v = needValue("--views");
            if (!v) return 3;
            if (!ParseU32(v, cfg.viewCount)) {
                std::fprintf(stderr, "[datagen] invalid --views value: %s\n", v);
                return 3;
            }
        } else if (arg == "--threads") {
            const char* v = needValue("--threads");
            if (!v) return 3;
            if (!ParseU32(v, cfg.threadCount)) {
                std::fprintf(stderr, "[datagen] invalid --threads value: %s\n", v);
                return 3;
            }
        } else if (arg == "--rays") {
            const char* v = needValue("--rays");
            if (!v) return 3;
            if (!ParseU32(v, cfg.rayGrid)) {
                std::fprintf(stderr, "[datagen] invalid --rays value: %s\n", v);
                return 3;
            }
        } else if (arg == "--steps") {
            const char* v = needValue("--steps");
            if (!v) return 3;
            if (!ParseU32(v, cfg.gridSteps)) {
                std::fprintf(stderr, "[datagen] invalid --steps value: %s\n", v);
                return 3;
            }
        } else if (arg == "--radius") {
            const char* v = needValue("--radius");
            if (!v) return 3;
            if (!ParseFloat(v, cfg.orbitRadius)) {
                std::fprintf(stderr, "[datagen] invalid --radius value: %s\n", v);
                return 3;
            }
        } else if (arg == "--radius-scales") {
            const char* v = needValue("--radius-scales");
            if (!v) return 3;
            if (!ParseFloatList(v, cfg.radiusScales)) {
                std::fprintf(stderr, "[datagen] invalid --radius-scales value: %s\n", v);
                return 3;
            }
            radiusScalesGiven = true;
        } else if (arg == "--radius-range") {
            const char* v = needValue("--radius-range");
            if (!v) return 3;
            if (!ParseFloatRange(v, cfg.radiusMin, cfg.radiusMax)) {
                std::fprintf(stderr, "[datagen] invalid --radius-range value: %s (want MIN:MAX)\n", v);
                return 3;
            }
            radiusRangeGiven = true;
        } else if (arg == "--radius-dist") {
            const char* v = needValue("--radius-dist");
            if (!v) return 3;
            radiusDistArg = v;
        } else if (arg == "--path") {
            // orbit-generator-reconciliation `stage3-trajectory-mode`.
            const char* v = needValue("--path");
            if (!v) return 3;
            std::string spec = v;
            std::vector<std::string> parts;
            std::size_t start = 0;
            while (true) {
                const std::size_t colon = spec.find(':', start);
                parts.push_back(spec.substr(start, colon == std::string::npos ? std::string::npos
                                                                               : colon - start));
                if (colon == std::string::npos) break;
                start = colon + 1;
            }
            const std::string& kind = parts[0];
            float a = 0.0f;
            float b = 0.0f;
            const bool aOk = parts.size() < 2 || ParseFloat(parts[1].c_str(), a);
            const bool bOk = parts.size() < 3 || ParseFloat(parts[2].c_str(), b);
            if ((kind != "great_circle" && kind != "helix" && kind != "scatter") || !aOk || !bOk ||
                parts.size() > 3) {
                std::fprintf(stderr, "[datagen] invalid --path value: %s\n", v);
                return 3;
            }
            cfg.orbitPath = kind;
            if (kind == "great_circle") {
                if (parts.size() >= 2) cfg.pathInclinationDeg = a;
                if (parts.size() >= 3) cfg.pathPhaseDeg = b;
                if (!(cfg.pathInclinationDeg >= 0.0f && cfg.pathInclinationDeg <= 90.0f)) {
                    std::fprintf(stderr, "[datagen] --path great_circle inclination must be in [0, 90]\n");
                    return 3;
                }
            } else if (kind == "helix") {
                if (parts.size() >= 2) cfg.pathTurns = a;
                if (parts.size() >= 3) cfg.pathBandDeg = b;
                if (!(cfg.pathTurns > 0.0f) || !(cfg.pathBandDeg > 0.0f && cfg.pathBandDeg < 90.0f)) {
                    std::fprintf(stderr, "[datagen] --path helix needs TURNS > 0 and BAND in (0, 90)\n");
                    return 3;
                }
            } else if (parts.size() > 1) {
                std::fprintf(stderr, "[datagen] --path scatter takes no parameters\n");
                return 3;
            }
        } else if (arg == "--view-depth-steps") {
            // view-depth-camera-to-object-slide: the sidecar view_depth family's step count.
            const char* v = needValue("--view-depth-steps");
            if (!v) return 3;
            if (!ParseU32(v, cfg.extraViewDepthSteps) || cfg.extraViewDepthSteps == 0 ||
                cfg.extraViewDepthSteps > 1024) {
                std::fprintf(stderr, "[datagen] --view-depth-steps must be in [1, 1024]\n");
                return 3;
            }
        } else if (arg == "--view-depth-range") {
            const char* v = needValue("--view-depth-range");
            if (!v) return 3;
            cfg.extraViewDepthRange = v;
            if (cfg.extraViewDepthRange != "band" && cfg.extraViewDepthRange != "camera_to_far") {
                std::fprintf(stderr, "[datagen] --view-depth-range must be band or camera_to_far\n");
                return 3;
            }
        } else if (arg == "--families") {
            // families-register-and-cli: extra split families -> PATH.nospfam.
            const char* v = needValue("--families");
            if (!v) return 3;
            std::string list = v;
            std::size_t start = 0;
            while (start <= list.size()) {
                const std::size_t comma = list.find(',', start);
                const std::string name = list.substr(start, comma == std::string::npos ? std::string::npos : comma - start);
                if (name == "axis") {
                    // the full 153-cost axis vector is always in the main dataset
                } else if (name == "view_depth" || name == "camera_frame" ||
                           name == "free_oriented" || name == "pca") {
                    // view_depth here stores its per-candidate costs in the sidecar
                    // (the main record keeps only its best); used by nosp_family_compare.
                    cfg.extraFamilies.push_back(name);
                } else {
                    std::fprintf(stderr, "[datagen] unknown split family '%s' in --families\n", name.c_str());
                    return 3;
                }
                if (comma == std::string::npos) break;
                start = comma + 1;
            }
        } else if (arg == "--radius-absolute") {
            cfg.radiusAbsolute = true;
        } else if (arg == "--radius-seed") {
            const char* v = needValue("--radius-seed");
            if (!v) return 3;
            if (!ParseU64(v, cfg.radiusSeed)) {
                std::fprintf(stderr, "[datagen] invalid --radius-seed value: %s\n", v);
                return 3;
            }
        } else if (arg == "--seed") {
            const char* v = needValue("--seed");
            if (!v) return 3;
            if (!ParseU64(v, cfg.seed)) {
                std::fprintf(stderr, "[datagen] invalid --seed value: %s\n", v);
                return 3;
            }
        } else if (arg == "--checkpoint") {
            const char* v = needValue("--checkpoint");
            if (!v) return 3;
            if (!ParseU32(v, cfg.checkpointEvery)) {
                std::fprintf(stderr, "[datagen] invalid --checkpoint value: %s\n", v);
                return 3;
            }
        } else if (arg == "--check-mesh") {
            checkMeshOnly = true;
        } else if (arg == "--poses") {
            const char* v = needValue("--poses");
            if (!v) return 3;
            cfg.orbitPath = "poses_file";
            cfg.posesFile = v;
        } else if (arg == "--dump-poses") {
            const char* v = needValue("--dump-poses");
            if (!v) return 3;
            dumpPosesPath = v;
        } else if (arg == "--smoke") {
            smokeMode = true;
        } else if (arg == "--resume") {
            cfg.resume = true;
        } else if (arg == "--hier") {
            cfg.hierarchical = true;
        } else if (arg == "--hier-max-depth") {
            const char* v = needValue("--hier-max-depth");
            if (!v) return 3;
            if (!ParseU32(v, cfg.hierMaxDepth) || cfg.hierMaxDepth < 1 || cfg.hierMaxDepth > 3) {
                std::fprintf(stderr, "[datagen] --hier-max-depth must be in [1, 3], got: %s\n", v);
                return 3;
            }
            hierDepthGiven = true;
        } else if (arg == "--help" || arg == "-h") {
            PrintUsage();
            return 0;
        } else {
            std::fprintf(stderr, "[datagen] unknown flag: %s\n", arg.c_str());
            PrintUsage();
            return 3;
        }
    }

    // mesh-asset-pipeline Done-when: "nosp_datagen loads the bunny and reports
    // the triangle count and bounds with no window created." This exits BEFORE
    // the --out requirement, before any OrbitRig or collection work, and before
    // any window could be created, so the claim is checkable by running it.
    if (checkMeshOnly) {
        const std::string resolved = nosp::render::ResolveBunnyAssetPath();
        if (resolved.empty()) {
            std::fprintf(stderr,
                         "[datagen] mesh asset not found: %s\n"
                         "          run scripts/setup_dependencies.ps1 to fetch it\n",
                         nosp::render::kBunnyAssetRelativePath);
            return 2;
        }
        const nosp::render::MeshLoadResult mesh = nosp::render::LoadObjMesh(resolved);
        if (!mesh.ok) {
            std::fprintf(stderr, "[datagen] could not read mesh: %s\n", resolved.c_str());
            return 2;
        }
        if (mesh.mesh.Empty()) {
            std::fprintf(stderr, "[datagen] mesh has no triangles: %s\n", resolved.c_str());
            return 2;
        }

        const BoundingBox& b = mesh.mesh.bounds;
        const Vector3 c = mesh.mesh.Center();
        std::printf("mesh          %s\n", mesh.path.c_str());
        std::printf("vertices      %zu\n", mesh.mesh.VertexCount());
        std::printf("triangles     %zu\n", mesh.mesh.TriangleCount());
        std::printf("rejectedFaces %zu\n", mesh.mesh.stats.rejectedFaces);
        std::printf("aabb min      (%.6f, %.6f, %.6f)\n", double(b.min.x), double(b.min.y), double(b.min.z));
        std::printf("aabb max      (%.6f, %.6f, %.6f)\n", double(b.max.x), double(b.max.y), double(b.max.z));
        std::printf("aabb center   (%.6f, %.6f, %.6f)\n", double(c.x), double(c.y), double(c.z));
        std::printf("radius        %.6f\n", double(mesh.mesh.BoundingRadius()));
        std::printf("window        none (headless)\n");
        return 0;
    }

    // Plan §3 synopsis: --out is the only mandatory flag (--dump-poses writes
    // the pose list instead of a dataset).
    if (!outGiven && dumpPosesPath.empty()) {
        std::fprintf(stderr, "[datagen] missing required --out PATH\n");
        PrintUsage();
        return 3;
    }
    // --smoke deletes its output on exit, so it may only ever delete a file it
    // created itself: refuse to resume, and refuse any pre-existing output,
    // checkpoint or provenance sidecar (it could be a real dataset).
    if (smokeMode) {
        if (cfg.resume) {
            std::fprintf(stderr, "[datagen] --smoke cannot be combined with --resume\n");
            return 3;
        }
        std::error_code ec;
        const std::filesystem::path sidecars[] = {
            cfg.outputPath,
            std::filesystem::path(cfg.outputPath.string() + ".ckpt"),
            nosp::spatial::ProvenancePathFor(cfg.outputPath),
            ConfigPathFor(cfg.outputPath),
            std::filesystem::path(cfg.outputPath.string() + ".hier"),
            std::filesystem::path(cfg.outputPath.string() + ".hier.ckpt"),
            std::filesystem::path(cfg.outputPath.string() + ".hier.journal"),
        };
        for (const std::filesystem::path& p : sidecars) {
            if (std::filesystem::exists(p, ec)) {
                std::fprintf(stderr,
                             "[datagen] --smoke refuses to run: %s already exists and would be "
                             "deleted on exit; pass a fresh --out path\n",
                             p.string().c_str());
                return 3;
            }
        }
    }
    if (hierDepthGiven && !cfg.hierarchical) {
        std::fprintf(stderr, "[datagen] --hier-max-depth needs --hier\n");
        return 3;
    }
    // OrbitRig would silently auto-fit a negative radius; reject it here so
    // an impossible config is a usage error, never a silent coercion.
    if (!std::isfinite(cfg.orbitRadius) || cfg.orbitRadius < 0.0f) {
        std::fprintf(stderr, "[datagen] invalid --radius value: %g (must be >= 0)\n",
                     double(cfg.orbitRadius));
        return 3;
    }

    // --- Radius mode resolution (multi-distance-orbit-sampling.md §1.2) ----
    // Exactly one of {--radius, --radius-scales, --radius-range} may select
    // the distance-sampling mode; mixing them is a usage error, never a
    // silent "last flag wins".
    if (radiusScalesGiven && radiusRangeGiven) {
        std::fprintf(stderr, "[datagen] --radius-scales and --radius-range are mutually exclusive\n");
        return 3;
    }
    if (cfg.orbitRadius > 0.0f && (radiusScalesGiven || radiusRangeGiven)) {
        std::fprintf(stderr, "[datagen] --radius cannot be combined with --radius-scales/--radius-range\n");
        return 3;
    }
    if (radiusRangeGiven && radiusDistArg != "log-uniform") {
        std::fprintf(stderr,
                     "[datagen] --radius-range requires --radius-dist log-uniform (got %s)\n",
                     radiusDistArg.empty() ? "nothing" : radiusDistArg.c_str());
        return 3;
    }
    if (!radiusRangeGiven && !radiusDistArg.empty()) {
        std::fprintf(stderr, "[datagen] --radius-dist requires --radius-range\n");
        return 3;
    }
    if (cfg.orbitPath == "poses_file" && !dumpPosesPath.empty()) {
        std::fprintf(stderr, "[datagen] --poses and --dump-poses are mutually exclusive\n");
        return 3;
    }
    if (cfg.orbitPath != "scatter" && (radiusScalesGiven || radiusRangeGiven)) {
        std::fprintf(stderr, "[datagen] --path uses the Fixed radius only; drop --radius-scales/--radius-range\n");
        return 3;
    }
    if (radiusScalesGiven) {
        cfg.radiusMode = nosp::camera::RadiusMode::Shells;
    } else if (radiusRangeGiven) {
        cfg.radiusMode = nosp::camera::RadiusMode::LogUniform;
    } else {
        cfg.radiusMode = nosp::camera::RadiusMode::Fixed;
    }

    // --- Scene: a real mesh file, identified by SHA-256 ----------------------
    // No fallback of any kind: a missing, unreadable, empty or (for the
    // canonical bunny) hash-mismatched mesh is a collection failure (exit 2),
    // and no dataset file is created.
    std::string meshPath;
    if (meshArg.empty()) {
        meshPath = nosp::render::ResolveBunnyAssetPath();
        if (meshPath.empty()) {
            std::fprintf(stderr,
                         "[datagen] canonical mesh not found: %s\n"
                         "          run scripts/setup_dependencies.ps1 to fetch it, or pass --mesh\n",
                         nosp::render::kBunnyAssetRelativePath);
            return 2;
        }
    } else {
        meshPath = meshArg;
        std::error_code ec;
        if (!std::filesystem::is_regular_file(meshPath, ec)) {
            std::fprintf(stderr, "[datagen] mesh not found: %s\n", meshPath.c_str());
            return 2;
        }
    }

    std::string meshSha;
    std::string shaErr;
    if (!nosp::spatial::ComputeFileSha256Hex(meshPath, meshSha, &shaErr)) {
        std::fprintf(stderr, "[datagen] cannot hash mesh: %s\n", shaErr.c_str());
        return 2;
    }
    if (meshArg.empty() && meshSha != nosp::render::kBunnyAssetSha256) {
        std::fprintf(stderr,
                     "[datagen] canonical bunny at %s has SHA-256 %s\n"
                     "          expected %s -- refusing to collect on an unverified mesh\n",
                     meshPath.c_str(), meshSha.c_str(), nosp::render::kBunnyAssetSha256);
        return 2;
    }

    const nosp::render::MeshLoadResult mesh = nosp::render::LoadObjMesh(meshPath);
    if (!mesh.ok || mesh.mesh.Empty()) {
        std::fprintf(stderr, "[datagen] mesh has no usable triangles: %s\n", meshPath.c_str());
        return 2;
    }

    cfg.meshPath = mesh.path.empty() ? meshPath : mesh.path;
    cfg.meshSha256 = meshSha;
    cfg.tool = "nosp_datagen";
    cfg.buildGitCommit = RunTimeGitHead();

    std::fprintf(stderr,
                 "[datagen] mesh %s\n"
                 "[datagen]   sha256 %s  triangles %zu  vertices %zu\n",
                 cfg.meshPath.c_str(), meshSha.c_str(), mesh.mesh.TriangleCount(),
                 mesh.mesh.VertexCount());

    if (!dumpPosesPath.empty()) {
        // pipeline-runner-orchestrator `orbit` stage: the exact poses Collect
        // would use (BatchDataCollector::GeneratePoses), no evaluation.
        const BoundingBox bounds = nosp::spatial::OptimalSliceEvaluator::ComputeSceneBounds(mesh.mesh.triangles);
        nosp::spatial::CollectorPoses gen;
        std::string poseErr;
        if (!nosp::spatial::BatchDataCollector::GeneratePoses(cfg, bounds, gen, poseErr)) {
            std::fprintf(stderr, "[datagen] FAILED: %s\n", poseErr.c_str());
            return 2;
        }
        char comment[512];
        std::snprintf(comment, sizeof(comment),
                      "poses=%zu mesh_sha256=%s min_nn_raw_deg=%.9g min_nn_relaxed_deg=%.9g path=%s path_params=%s",
                      gen.poses.size(), meshSha.c_str(), gen.minNnRaw, gen.minNnRelaxed, cfg.orbitPath.c_str(),
                      gen.pathParams.c_str());
        std::string writeErr;
        if (!nosp::spatial::WritePosesCsv(dumpPosesPath, gen.poses, comment, writeErr)) {
            std::fprintf(stderr, "[datagen] %s\n", writeErr.c_str());
            return 2;
        }
        std::fprintf(stderr, "[datagen] poses: %zu written to %s\n", gen.poses.size(), dumpPosesPath.c_str());
        return 0;
    }

    try {
        const auto& scene = mesh.mesh.triangles;
        const nosp::spatial::CollectStats stats =
            nosp::spatial::BatchDataCollector::Collect(cfg, scene, nullptr);

        if (!stats.ok) {
            if (smokeMode) RemoveSmokeScratch(cfg.outputPath);
            std::fprintf(stderr, "[datagen] FAILED: %s\n", stats.errorMessage.c_str());
            return 2;
        }

        std::fprintf(stderr,
                     "[datagen] ok: file=%s views=%u skipped=%u records=%llu "
                     "crc32=0x%08X elapsed=%.1f ms\n"
                     "[datagen] provenance: %s\n",
                     cfg.outputPath.string().c_str(), stats.viewsCompleted,
                     stats.viewsSkipped,
                     static_cast<unsigned long long>(stats.recordsWritten),
                     stats.crc32, stats.elapsedMs,
                     nosp::spatial::ProvenancePathFor(cfg.outputPath).string().c_str());

        if (cfg.hierarchical) {
            std::fprintf(stderr,
                         "[datagen] hier: file=%s.hier nodes=%llu crc32=0x%08X root_demoted=%u (labelled this run)\n",
                         cfg.outputPath.string().c_str(),
                         static_cast<unsigned long long>(stats.hierNodesWritten), stats.hierCrc32,
                         stats.hierRootDemoted);
        }

        std::string configErr;
        if (!WriteRunConfig(cfg.outputPath, tokens, cfg.buildGitCommit, configErr)) {
            if (smokeMode) RemoveSmokeScratch(cfg.outputPath);
            std::fprintf(stderr, "[datagen] FAILED: %s\n", configErr.c_str());
            return 2;
        }
        std::fprintf(stderr, "[datagen] config: %s\n", ConfigPathFor(cfg.outputPath).string().c_str());

        if (smokeMode) {
            RemoveSmokeScratch(cfg.outputPath);
            std::fprintf(stderr, "[datagen] smoke mode: verified collection and cleaned up scratch output.\n");
        }
        return 0;
    } catch (const std::exception& e) {
        if (smokeMode) RemoveSmokeScratch(cfg.outputPath);
        std::fprintf(stderr, "[datagen] EXCEPTION: %s\n", e.what());
        return 2;
    }
}
