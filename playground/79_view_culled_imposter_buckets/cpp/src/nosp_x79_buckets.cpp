// nosp_x79_buckets - idea 79 (view-culled imposter buckets): the bucket, label, measure and self-check tool.
// Plan: .ignore/implementation/plan_view_culled_imposter_buckets.md, section 12 (tool command line).
// Frozen contract: playground/79_view_culled_imposter_buckets/cpp/src/x79_contract.hpp.
//
//   nosp_x79_buckets --self-check
//   nosp_x79_buckets --mode prepare --out-dir D [--mesh OBJ] --target x,y,z --shell-distances a,b,c
//                    --directions N --max-group N --margin X --bucket N --bins N --ct X --ci X
//   nosp_x79_buckets --mode labels --out-dir D [geometry as above] --poses-per-entry N --rays M --seed S
//                    --cap-min-y Y --fovy F --budget B --threads T
//   nosp_x79_buckets --mode measure --poses CSV --view-rows FILE --out PREFIX [geometry as above]
//                    --rays M --fovy F --threads T --stress-poses N --stress-seed S --path-frames N
//                    [--arm NAME=backface | NAME=view_exact | NAME=mask:PATH | NAME=backface+mask:PATH]...
//
// Every file is written here and nowhere else; the x79_*.cpp files hold the in-memory work. The canonical bunny is
// SHA-256 verified when --mesh is absent, as idea 75's tool does. Exit codes: 0 ok, 1 usage, 2 failure.

#include "x79_contract.hpp"

#include "nosp/camera/OrbitRig.hpp"
#include "nosp/render/MeshAsset.hpp"
#include "nosp/spatial/DatasetProvenance.hpp"
#include "nosp/spatial/StructureExporters.hpp"

#include <algorithm>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <exception>
#include <filesystem>
#include <fstream>
#include <initializer_list>
#include <iterator>
#include <limits>
#include <set>
#include <span>
#include <string>
#include <utility>
#include <vector>

using namespace nosp::x79;

namespace {

constexpr const char* kTag = "[x79_buckets]";

struct Args {
    std::string mode;
    std::string meshPath;
    std::set<std::string> given; ///< every value flag that appeared, for the required-argument checks
    bool selfCheck = false;
    Vector3 target{};
    std::vector<float> shells;
    std::uint32_t directions = 0;
    std::uint32_t maxGroup = 0;
    float margin = 0.0f;
    std::uint32_t bucket = 0;
    std::uint32_t bins = 0;
    float ct = 0.0f;
    float ci = 0.0f;
    std::string outDir;
    std::uint32_t posesPerEntry = 0;
    std::uint32_t rays = 0;
    std::uint32_t seed = 0;
    float capMinY = 0.0f;
    float fovy = 0.0f;
    float budget = 0.0f;
    std::uint32_t threads = 0;
    std::string posesPath;
    std::string viewRowsPath;
    std::string outPrefix;
    std::vector<std::string> armSpecs;
    std::uint32_t stressPoses = 0;
    std::uint32_t stressSeed = 0;
    std::uint32_t pathFrames = 0;
};

void Usage() {
    std::fprintf(stderr,
                 "usage: nosp_x79_buckets --self-check\n"
                 "       nosp_x79_buckets --mode prepare|labels|measure [--mesh OBJ] --target x,y,z\n"
                 "                        --shell-distances a,b,c --directions N --max-group N --margin X\n"
                 "                        --bucket N --bins N --ct X --ci X [mode arguments]\n"
                 "  prepare: --out-dir D\n"
                 "  labels:  --out-dir D --poses-per-entry N --rays M --seed S --cap-min-y Y --fovy F\n"
                 "           --budget B --threads T\n"
                 "  measure: --poses CSV --view-rows FILE --out PREFIX --rays M --fovy F --threads T\n"
                 "           --stress-poses N --stress-seed S --path-frames N\n"
                 "           [--arm NAME=backface | NAME=view_exact | NAME=mask:PATH | NAME=backface+mask:PATH]...\n"
                 "  --mesh OBJ  mesh (default: the canonical bunny, SHA-256 verified)\n");
}

// ---- argument parsing ----------------------------------------------------------------------------------

bool Bad(const std::string& flag, const char* what) {
    std::fprintf(stderr, "%s %s needs %s\n", kTag, flag.c_str(), what);
    return false;
}

bool ParseU32(const std::string& s, std::uint32_t& out) {
    if (s.empty() || s[0] == '-' || s[0] == '+') return false;
    char* end = nullptr;
    const unsigned long long v = std::strtoull(s.c_str(), &end, 10);
    if (end == s.c_str() || *end != '\0' || v > std::numeric_limits<std::uint32_t>::max()) return false;
    out = static_cast<std::uint32_t>(v);
    return true;
}

bool ParseFloat(const std::string& s, float& out) {
    char* end = nullptr;
    const float v = std::strtof(s.c_str(), &end);
    if (end == s.c_str() || *end != '\0' || !std::isfinite(v)) return false;
    out = v;
    return true;
}

std::vector<std::string> Split(const std::string& s, char sep) {
    std::vector<std::string> parts;
    std::size_t start = 0;
    for (;;) {
        const std::size_t at = s.find(sep, start);
        parts.push_back(s.substr(start, at == std::string::npos ? std::string::npos : at - start));
        if (at == std::string::npos) break;
        start = at + 1;
    }
    return parts;
}

std::string Trim(const std::string& s) {
    const std::size_t b = s.find_first_not_of(" \t\r\n");
    if (b == std::string::npos) return {};
    const std::size_t e = s.find_last_not_of(" \t\r\n");
    return s.substr(b, e - b + 1);
}

bool ParseVec3(const std::string& s, Vector3& out) {
    const std::vector<std::string> parts = Split(s, ',');
    if (parts.size() != 3) return false;
    float c[3] = {};
    for (std::size_t i = 0; i < 3; ++i) {
        if (!ParseFloat(parts[i], c[i])) return false;
    }
    out.x = c[0];
    out.y = c[1];
    out.z = c[2];
    return true;
}

bool ParseShells(const std::string& s, std::vector<float>& out) {
    out.clear();
    for (const std::string& part : Split(s, ',')) {
        float d = 0.0f;
        if (!ParseFloat(part, d) || !(d > 0.0f)) return false;
        out.push_back(d);
    }
    return !out.empty();
}

bool SetArg(const std::string& flag, const std::string& v, Args& a) {
    if (flag == "--mode") { a.mode = v; return true; }
    if (flag == "--mesh") { a.meshPath = v; return true; }
    if (flag == "--out-dir") { a.outDir = v; return true; }
    if (flag == "--poses") { a.posesPath = v; return true; }
    if (flag == "--view-rows") { a.viewRowsPath = v; return true; }
    if (flag == "--out") { a.outPrefix = v; return true; }
    if (flag == "--arm") { a.armSpecs.push_back(v); return true; }
    if (flag == "--target") return ParseVec3(v, a.target) || Bad(flag, "x,y,z with three finite values");
    if (flag == "--shell-distances") return ParseShells(v, a.shells) || Bad(flag, "a,b,c positive distances");
    if (flag == "--margin") {
        float f = 0.0f;
        if (!ParseFloat(v, f) || f < 0.0f) return Bad(flag, "a finite value >= 0");
        a.margin = f;
        return true;
    }
    if (flag == "--budget") {
        float f = 0.0f;
        if (!ParseFloat(v, f) || f < 0.0f) return Bad(flag, "a finite value >= 0");
        a.budget = f;
        return true;
    }
    if (flag == "--cap-min-y") return ParseFloat(v, a.capMinY) || Bad(flag, "a finite value");
    if (flag == "--ct" || flag == "--ci" || flag == "--fovy") {
        float f = 0.0f;
        if (!ParseFloat(v, f) || !(f > 0.0f)) return Bad(flag, "a finite value > 0");
        if (flag == "--ct") a.ct = f;
        else if (flag == "--ci") a.ci = f;
        else a.fovy = f;
        return true;
    }

    std::uint32_t u = 0;
    if (!ParseU32(v, u)) return Bad(flag, "a non-negative integer");
    const bool zeroOk = flag == "--seed" || flag == "--stress-seed" || flag == "--stress-poses" || flag == "--path-frames";
    if (u == 0 && !zeroOk) return Bad(flag, "an integer > 0");
    if (flag == "--directions") a.directions = u;
    else if (flag == "--max-group") a.maxGroup = u;
    else if (flag == "--bucket") a.bucket = u;
    else if (flag == "--bins") {
        if (u < 2) return Bad(flag, "an integer >= 2");
        a.bins = u;
    }
    else if (flag == "--poses-per-entry") a.posesPerEntry = u;
    else if (flag == "--rays") a.rays = u;
    else if (flag == "--seed") a.seed = u;
    else if (flag == "--threads") a.threads = u;
    else if (flag == "--stress-poses") a.stressPoses = u;
    else if (flag == "--stress-seed") a.stressSeed = u;
    else if (flag == "--path-frames") a.pathFrames = u;
    else return Bad(flag, "a known flag");
    return true;
}

bool ParseArgs(int argc, char** argv, Args& a) {
    static const char* const kFlags[] = {
        "--mode", "--mesh", "--target", "--shell-distances", "--directions", "--max-group", "--margin", "--bucket",
        "--bins", "--ct", "--ci", "--out-dir", "--poses-per-entry", "--rays", "--seed", "--cap-min-y", "--fovy",
        "--budget", "--threads", "--poses", "--view-rows", "--out", "--arm", "--stress-poses", "--stress-seed",
        "--path-frames"};
    for (int i = 1; i < argc; ++i) {
        const std::string arg = argv[i];
        if (arg == "--help" || arg == "-h") return false;
        if (arg == "--self-check") {
            a.selfCheck = true;
            continue;
        }
        const bool known = std::any_of(std::begin(kFlags), std::end(kFlags),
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

bool NeedAll(const Args& a, std::initializer_list<const char*> flags) {
    bool ok = true;
    for (const char* f : flags) ok = Need(a, f) && ok;
    return ok;
}

bool ValidateArgs(const Args& a) {
    if (a.selfCheck) return true;
    if (!NeedAll(a, {"--mode", "--target", "--shell-distances", "--directions", "--max-group", "--margin", "--bucket",
                     "--bins", "--ct", "--ci"})) {
        return false;
    }
    if (a.mode == "prepare") return NeedAll(a, {"--out-dir"});
    if (a.mode == "labels") {
        return NeedAll(a, {"--out-dir", "--poses-per-entry", "--rays", "--seed", "--cap-min-y", "--fovy", "--budget",
                           "--threads"});
    }
    if (a.mode == "measure") {
        return NeedAll(a, {"--poses", "--view-rows", "--out", "--rays", "--fovy", "--threads", "--stress-poses",
                           "--stress-seed", "--path-frames"});
    }
    std::fprintf(stderr, "%s --mode must be prepare, labels or measure\n", kTag);
    return false;
}

// ---- mesh ----------------------------------------------------------------------------------------------

bool LoadMesh(const Args& a, nosp::render::MeshLoadResult& out) {
    std::string meshPath = a.meshPath;
    if (meshPath.empty()) {
        meshPath = nosp::render::ResolveBunnyAssetPath();
        if (meshPath.empty()) {
            std::fprintf(stderr, "%s canonical mesh not found: %s\n", kTag, nosp::render::kBunnyAssetRelativePath);
            return false;
        }
        std::string sha;
        std::string shaErr;
        if (!nosp::spatial::ComputeFileSha256Hex(meshPath, sha, &shaErr) || sha != nosp::render::kBunnyAssetSha256) {
            std::fprintf(stderr, "%s refusing an unverified canonical bunny at %s\n", kTag, meshPath.c_str());
            return false;
        }
    }
    out = nosp::render::LoadObjMesh(meshPath);
    if (!out.ok || out.mesh.Empty()) {
        std::fprintf(stderr, "%s mesh has no usable triangles: %s\n", kTag, meshPath.c_str());
        return false;
    }
    return true;
}

// ---- output formatting ---------------------------------------------------------------------------------

std::string FmtG(double v) {
    if (std::isnan(v)) return "nan";
    char buf[64];
    std::snprintf(buf, sizeof buf, "%.17g", v);
    return buf;
}

std::string FmtU(std::uint64_t v) { return std::to_string(v); }

std::string FmtI(std::int64_t v) { return std::to_string(v); }

void AppendRow(std::string& out, const std::vector<std::string>& cells) {
    for (std::size_t i = 0; i < cells.size(); ++i) {
        if (i != 0) out += ',';
        out += cells[i];
    }
    out += '\n';
}

// Little-endian float32 bytes, independent of the host byte order.
void AppendLeFloat(std::string& out, float v) {
    std::uint32_t bits = 0;
    std::memcpy(&bits, &v, sizeof bits);
    for (std::uint32_t i = 0; i < 4; ++i) out.push_back(static_cast<char>((bits >> (8 * i)) & 0xFFu));
}

std::string Join(const std::string& dir, const char* name) {
    return (std::filesystem::path(dir) / name).string();
}

bool WriteBytes(const std::string& path, const std::string& bytes) {
    std::FILE* f = std::fopen(path.c_str(), "wb");
    if (f == nullptr) {
        std::fprintf(stderr, "%s cannot write %s\n", kTag, path.c_str());
        return false;
    }
    const bool wrote = std::fwrite(bytes.data(), 1, bytes.size(), f) == bytes.size();
    const bool closed = std::fclose(f) == 0;
    if (!(wrote && closed)) {
        std::fprintf(stderr, "%s failed writing %s\n", kTag, path.c_str());
        return false;
    }
    return true;
}

// ---- modes ---------------------------------------------------------------------------------------------

int RunPrepare(const Args& a, std::span<const Triangle> tris, const Topology& topo, const Groups& groups,
               const Bucket& bucket) {
    std::string bucketCsv = "entry,cx,cy,cz,radius,shell,direction\n";
    for (std::size_t e = 0; e < bucket.entries.size(); ++e) {
        const BucketEntry& be = bucket.entries[e];
        AppendRow(bucketCsv, {FmtU(e), FmtG(be.centre.x), FmtG(be.centre.y), FmtG(be.centre.z), FmtG(be.radius),
                              FmtU(be.shell), FmtU(be.direction)});
    }

    std::string groupsCsv = "group,removable,cx,cy,cz,nx,ny,nz,cone,area,triangles\n";
    for (std::size_t g = 0; g < groups.desc.size(); ++g) {
        const GroupDesc& gd = groups.desc[g];
        AppendRow(groupsCsv, {FmtU(g), FmtU(gd.removable), FmtG(gd.centroid.x), FmtG(gd.centroid.y),
                              FmtG(gd.centroid.z), FmtG(gd.meanNormal.x), FmtG(gd.meanNormal.y),
                              FmtG(gd.meanNormal.z), FmtG(gd.coneHalfAngle), FmtG(gd.area), FmtU(gd.triangles)});
    }

    std::uint64_t closedComponents = 0;
    for (const std::uint8_t c : topo.closedComponent) closedComponents += c;
    std::string json = "{\n";
    json += "  \"triangles\": " + FmtU(tris.size()) + ",\n";
    json += "  \"components\": " + FmtU(topo.closedComponent.size()) + ",\n";
    json += "  \"closed_components\": " + FmtU(closedComponents) + ",\n";
    json += "  \"closed_triangles\": " + FmtU(topo.closedTriangles) + ",\n";
    json += "  \"boundary_edges\": " + FmtU(topo.boundaryEdges) + ",\n";
    json += "  \"non_manifold_edges\": " + FmtU(topo.nonManifoldEdges) + ",\n";
    json += "  \"misoriented_edges\": " + FmtU(topo.misorientedEdges) + ",\n";
    json += "  \"degenerate_triangles\": " + FmtU(topo.degenerateTriangles) + ",\n";
    json += "  \"negative_volume_components\": " + FmtU(topo.negativeVolumeComponents) + ",\n";
    json += "  \"covering_radius_rad\": " + FmtG(bucket.coveringRadius) + ",\n";
    json += "  \"entries\": " + FmtU(bucket.entries.size()) + ",\n";
    json += "  \"groups\": " + FmtU(groups.desc.size()) + "\n";
    json += "}\n";

    if (!WriteBytes(Join(a.outDir, "bucket.csv"), bucketCsv)) return 2;
    if (!WriteBytes(Join(a.outDir, "groups.csv"), groupsCsv)) return 2;
    if (!WriteBytes(Join(a.outDir, "topology.json"), json)) return 2;
    std::fprintf(stderr, "%s prepare: %zu entries, %zu groups, %llu closed components\n", kTag, bucket.entries.size(),
                 groups.desc.size(), static_cast<unsigned long long>(closedComponents));
    return 0;
}

int RunLabels(const Args& a, std::span<const Triangle> tris, const CountedTree& full, const Groups& groups,
              const Bucket& bucket) {
    LabelParams lp;
    lp.rigTarget = a.target;
    lp.fovy = a.fovy;
    lp.meshRadius = MeshRadiusAround(tris, a.target);
    lp.posesPerEntry = a.posesPerEntry;
    lp.rays = a.rays;
    lp.seed = a.seed;
    lp.capMinY = a.capMinY;
    lp.budget = a.budget;
    lp.threads = a.threads;
    const LabelResult res = ComputeLabels(full, tris, groups, bucket, lp);

    const std::size_t cells = res.entryCount * res.groupCount;
    if (res.shareMean.size() != cells || res.shareMax.size() != cells || res.measuredRemove.size() != cells ||
        res.posesTraced.size() != res.entryCount || res.posesRejected.size() != res.entryCount) {
        std::fprintf(stderr, "%s label result has an inconsistent shape\n", kTag);
        return 2;
    }

    std::string meanBin;
    std::string maxBin;
    std::string maskBin;
    meanBin.reserve(cells * sizeof(float));
    maxBin.reserve(cells * sizeof(float));
    maskBin.reserve(cells);
    for (const float v : res.shareMean) AppendLeFloat(meanBin, v);
    for (const float v : res.shareMax) AppendLeFloat(maxBin, v);
    for (const std::uint8_t m : res.measuredRemove) maskBin.push_back(static_cast<char>(m));

    std::string poseCsv = "entry,traced,rejected\n";
    for (std::size_t e = 0; e < res.entryCount; ++e) {
        AppendRow(poseCsv, {FmtU(e), FmtU(res.posesTraced[e]), FmtU(res.posesRejected[e])});
    }

    if (!WriteBytes(Join(a.outDir, "labels_mean.bin"), meanBin)) return 2;
    if (!WriteBytes(Join(a.outDir, "labels_max.bin"), maxBin)) return 2;
    if (!WriteBytes(Join(a.outDir, "measured_remove.bin"), maskBin)) return 2;
    if (!WriteBytes(Join(a.outDir, "label_poses.csv"), poseCsv)) return 2;
    std::fprintf(stderr, "%s labels: %zu entries x %zu groups\n", kTag, res.entryCount, res.groupCount);
    return 0;
}

bool ReadViewRows(const std::string& path, std::size_t poseCount, std::vector<std::uint32_t>& rows,
                  std::string& err) {
    std::ifstream in(path);
    if (!in) {
        err = "cannot open view rows " + path;
        return false;
    }
    std::string line;
    while (std::getline(in, line)) {
        const std::string t = Trim(line);
        if (t.empty()) continue;
        std::uint32_t row = 0;
        if (!ParseU32(t, row)) {
            err = "bad view row '" + t + "' in " + path;
            return false;
        }
        if (row >= poseCount) {
            err = "view row " + t + " is outside the " + std::to_string(poseCount) + " poses";
            return false;
        }
        rows.push_back(row);
    }
    if (rows.empty()) {
        err = "no view rows in " + path;
        return false;
    }
    return true;
}

bool NameIsValid(const std::string& name) {
    return !name.empty() && std::all_of(name.begin(), name.end(), [](char c) {
        return (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || (c >= '0' && c <= '9') || c == '_' || c == '-' ||
               c == '.';
    });
}

// Reads a mask file (one byte per entry x group, 1 = remove) into spec.removeGroup and sets spec.kind. Shared by
// NAME=mask:PATH (GroupMask) and NAME=backface+mask:PATH (BackfaceGroupMask). Returns 0 ok, 2 failure.
int ReadMaskArm(const std::string& path, ArmKind kind, std::size_t entries, std::size_t groupCount, ArmSpec& spec) {
    std::ifstream in(path, std::ios::binary);
    if (!in) {
        std::fprintf(stderr, "%s cannot open mask %s\n", kTag, path.c_str());
        return 2;
    }
    const std::string bytes((std::istreambuf_iterator<char>(in)), std::istreambuf_iterator<char>());
    const std::uint64_t expected = static_cast<std::uint64_t>(entries) * static_cast<std::uint64_t>(groupCount);
    if (static_cast<std::uint64_t>(bytes.size()) != expected) {
        std::fprintf(stderr, "%s mask %s has %llu bytes, expected %llu\n", kTag, path.c_str(),
                     static_cast<unsigned long long>(bytes.size()), static_cast<unsigned long long>(expected));
        return 2;
    }
    spec.kind = kind;
    spec.removeGroup.resize(bytes.size());
    for (std::size_t i = 0; i < bytes.size(); ++i) spec.removeGroup[i] = static_cast<std::uint8_t>(bytes[i]);
    return 0;
}

// NAME=backface | NAME=view_exact | NAME=mask:PATH | NAME=backface+mask:PATH. Returns 0 ok, 1 usage, 2 failure
// (unreadable or missized mask).
int ParseArmSpec(const std::string& text, std::size_t entries, std::size_t groupCount, ArmSpec& spec) {
    const std::size_t eq = text.find('=');
    if (eq == std::string::npos || !NameIsValid(text.substr(0, eq))) {
        std::fprintf(stderr,
                     "%s --arm needs NAME=backface, NAME=view_exact, NAME=mask:PATH or NAME=backface+mask:PATH "
                     "(NAME: [A-Za-z0-9_.-]+)\n",
                     kTag);
        return 1;
    }
    spec.name = text.substr(0, eq);
    const std::string kind = text.substr(eq + 1);
    if (kind == "backface") {
        spec.kind = ArmKind::Backface;
        return 0;
    }
    if (kind == "view_exact") {
        spec.kind = ArmKind::ViewExact;
        return 0;
    }
    if (kind.rfind("backface+mask:", 0) == 0) {
        return ReadMaskArm(kind.substr(std::string("backface+mask:").size()), ArmKind::BackfaceGroupMask, entries,
                           groupCount, spec);
    }
    if (kind.rfind("mask:", 0) == 0) {
        return ReadMaskArm(kind.substr(std::string("mask:").size()), ArmKind::GroupMask, entries, groupCount, spec);
    }
    std::fprintf(stderr, "%s unknown arm kind in --arm %s\n", kTag, text.c_str());
    return 1;
}

int RunMeasure(const Args& a, std::span<const Triangle> tris, std::span<const BoundingBox> boxes,
               const Topology& topo, const Groups& groups, const Bucket& bucket, const CountedTree& full) {
    const std::size_t entries = bucket.entries.size();
    const std::size_t groupCount = groups.desc.size();

    // Arms first, so that a usage error is reported before any file is read.
    std::vector<ArmSpec> specs;
    ArmSpec plain;
    plain.name = "plain";
    plain.kind = ArmKind::Plain;
    specs.push_back(plain);
    std::set<std::string> names{ "plain" };
    for (const std::string& text : a.armSpecs) {
        ArmSpec spec;
        const int code = ParseArmSpec(text, entries, groupCount, spec);
        if (code != 0) return code;
        if (!names.insert(spec.name).second) {
            std::fprintf(stderr, "%s duplicate arm name %s (plain is implicit)\n", kTag, spec.name.c_str());
            return 1;
        }
        specs.push_back(std::move(spec));
    }

    std::vector<nosp::camera::OrbitPose> poses;
    std::string err;
    if (!nosp::spatial::ReadPosesCsv(a.posesPath, poses, err) || poses.empty()) {
        std::fprintf(stderr, "%s cannot read poses %s: %s\n", kTag, a.posesPath.c_str(), err.c_str());
        return 2;
    }
    std::vector<std::uint32_t> rows;
    if (!ReadViewRows(a.viewRowsPath, poses.size(), rows, err)) {
        std::fprintf(stderr, "%s %s\n", kTag, err.c_str());
        return 2;
    }

    MeasureInputs in;
    in.tris = tris;
    in.boxes = boxes;
    in.topo = &topo;
    in.groups = &groups;
    in.bucket = &bucket;
    in.full = &full;
    in.params.bucket = a.bucket;
    in.params.bins = a.bins;
    in.params.ct = a.ct;
    in.params.ci = a.ci;
    in.rays = a.rays;
    in.fovy = a.fovy;
    in.rigTarget = a.target;
    in.meshRadius = MeshRadiusAround(tris, a.target);
    in.threads = a.threads;
    in.stressPoses = a.stressPoses;
    in.stressSeed = a.stressSeed;
    in.pathFrames = a.pathFrames;

    const std::vector<ViewData> views = PrepareViews(in, poses, rows);
    std::vector<ArmResult> arms;
    arms.reserve(specs.size());
    for (const ArmSpec& spec : specs) arms.push_back(MeasureArm(in, views, spec));
    const std::vector<NormalConeRow> cone = MeasureNormalCone(in, views);

    std::string viewsCsv =
        "arm,view,entry,cost,box_tests,tri_tests,hit_rays,holes,cull_node_tests,cull_object_tests,cull_visible\n";
    std::string entriesCsv = "arm,entry,nodes,prims,bytes,removed_triangles,build_seconds\n";
    std::string stressCsv = "arm,entry,poses,cost,hit_rays,holes,worst_hole_share\n";
    std::string pathsCsv = "arm,shell,frames,swaps,fallback_frames,cost,worst_hole_share\n";
    for (const ArmResult& arm : arms) {
        for (const ViewRow& r : arm.views) {
            AppendRow(viewsCsv, {arm.name, FmtU(r.view), FmtI(r.entry), FmtG(r.cost), FmtU(r.boxTests),
                                 FmtU(r.triTests), FmtU(r.hitRays), FmtU(r.holes), FmtU(r.cullNodeTests),
                                 FmtU(r.cullObjectTests), FmtU(r.cullVisible)});
        }
        for (const EntryRow& r : arm.entries) {
            AppendRow(entriesCsv, {arm.name, FmtI(r.entry), FmtU(r.nodes), FmtU(r.prims), FmtU(r.bytes),
                                   FmtU(r.removedTriangles), FmtG(r.buildSeconds)});
        }
        for (const StressRow& r : arm.stress) {
            AppendRow(stressCsv, {arm.name, FmtI(r.entry), FmtU(r.poses), FmtG(r.cost), FmtU(r.hitRays),
                                  FmtU(r.holes), FmtG(r.worstHoleShare)});
        }
        for (const PathRow& r : arm.paths) {
            AppendRow(pathsCsv, {arm.name, FmtU(r.shell), FmtU(r.frames), FmtU(r.swaps), FmtU(r.fallbackFrames),
                                 FmtG(r.cost), FmtG(r.worstHoleShare)});
        }
    }
    std::string coneCsv = "view,triangles_submitted,groups_culled\n";
    for (const NormalConeRow& r : cone) {
        AppendRow(coneCsv, {FmtU(r.view), FmtU(r.trianglesSubmitted), FmtU(r.groupsCulled)});
    }

    if (!WriteBytes(a.outPrefix + "_views.csv", viewsCsv)) return 2;
    if (!WriteBytes(a.outPrefix + "_entries.csv", entriesCsv)) return 2;
    if (!WriteBytes(a.outPrefix + "_stress.csv", stressCsv)) return 2;
    if (!WriteBytes(a.outPrefix + "_paths.csv", pathsCsv)) return 2;
    if (!WriteBytes(a.outPrefix + "_normal_cone.csv", coneCsv)) return 2;
    std::fprintf(stderr, "%s measure: %zu arms, %zu views, %zu entries, %zu groups, %llu closed triangles\n", kTag,
                 arms.size(), views.size(), entries, groupCount,
                 static_cast<unsigned long long>(topo.closedTriangles));
    return 0;
}

int Run(const Args& a, std::span<const Triangle> tris) {
    std::vector<BoundingBox> boxes;
    nosp::spatial::ComputeTriangleBounds(tris, boxes);
    const Topology topo = AnalyseTopology(tris);
    const Groups groups = BuildGroups(tris, topo, a.maxGroup);
    const Bucket bucket = BuildBucket(a.target, a.shells, a.directions, a.margin);

    TreeParams params;
    params.bucket = a.bucket;
    params.bins = a.bins;
    params.ct = a.ct;
    params.ci = a.ci;
    const std::vector<std::uint8_t> keepAll(tris.size(), static_cast<std::uint8_t>(0));
    CountedTree full;
    std::string why;
    if (!BuildKeptTree(boxes, tris, keepAll, params, full, why)) {
        std::fprintf(stderr, "%s full tree failed: %s\n", kTag, why.c_str());
        return 2;
    }
    std::fprintf(stderr, "%s %zu triangles, %zu groups, %zu entries, mode %s\n", kTag, tris.size(), groups.desc.size(),
                 bucket.entries.size(), a.mode.c_str());

    if (a.mode == "prepare") return RunPrepare(a, tris, topo, groups, bucket);
    if (a.mode == "labels") return RunLabels(a, tris, full, groups, bucket);
    return RunMeasure(a, tris, boxes, topo, groups, bucket, full);
}

}  // namespace

int main(int argc, char** argv) {
    Args args;
    if (!ParseArgs(argc, argv, args) || !ValidateArgs(args)) {
        Usage();
        return 1;
    }
    try {
        if (args.selfCheck) return RunSelfCheck();
        nosp::render::MeshLoadResult mesh;
        if (!LoadMesh(args, mesh)) return 2;
        return Run(args, std::span<const Triangle>{ mesh.mesh.triangles });
    } catch (const std::exception& e) {
        std::fprintf(stderr, "%s %s\n", kTag, e.what());
        return 2;
    }
}
