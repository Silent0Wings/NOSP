// MeshAssetModel -- see include/nosp/render/example/models/MeshAssetModel.hpp.
//
// REAL CODE PATH. Every number this model narrates, checks or serialises comes
// from the production MeshAsset module:
//   * `ComputeFileSha256Hex` (nosp/spatial/DatasetProvenance) hashes the file;
//   * `ParseObjMesh`             (nosp/render/MeshAsset) parses the bytes;
//   * `MeshData::bounds` / `Center()` / `BoundingRadius()` are the loader's own
//     AABB and bounding sphere.
// There is no private OBJ parser and no synthetic fallback anywhere in this file.

#include "nosp/render/example/models/MeshAssetModel.hpp"

#include "nosp/spatial/DatasetProvenance.hpp"

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <fstream>
#include <istream>
#include <iterator>
#include <ostream>
#include <span>
#include <string>
#include <utility>

namespace nosp::render::example {

namespace {

/// Deterministic fixed-precision formatting for the snapshot JSON: fixed key
/// order plus a fixed float format, so the same step serialises byte-identically.
void WriteFloat(std::ostream& os, float value) {
    char buffer[64];
    std::snprintf(buffer, sizeof(buffer), "%.9g", static_cast<double>(value));
    os << buffer;
}

/// Read a whole file as bytes. Plumbing only -- the parsing itself is the
/// production `ParseObjMesh`.
bool ReadFileBytes(const std::string& path, std::string& outBytes) {
    std::ifstream in(path, std::ios::binary);
    if (!in) return false;
    if (in.seekg(0, std::ios::end)) {
        const std::streamoff size = in.tellg();
        if (size > 0) outBytes.reserve(static_cast<std::size_t>(size));
    }
    in.seekg(0, std::ios::beg);
    outBytes.assign(std::istreambuf_iterator<char>(in), std::istreambuf_iterator<char>());
    return !in.bad();
}

bool IsLowerHex64(std::string_view text) {
    if (text.size() != 64) return false;
    for (const char c : text) {
        const bool digit = (c >= '0' && c <= '9');
        const bool lower = (c >= 'a' && c <= 'f');
        if (!digit && !lower) return false;
    }
    return true;
}

/// Local re-derivation of the AABB from the triangles themselves, used by the
/// "AABB == recomputed from triangles" invariant. Deliberately independent of
/// `MeshData::bounds` (it walks the triangle soup itself).
BoundingBox RecomputeBounds(std::span<const nosp::spatial::Triangle> triangles) {
    BoundingBox box{};
    bool seen = false;
    for (const nosp::spatial::Triangle& triangle : triangles) {
        for (const Vector3& vertex : { triangle.v0, triangle.v1, triangle.v2 }) {
            if (!seen) {
                box.min = vertex;
                box.max = vertex;
                seen = true;
                continue;
            }
            box.min.x = std::min(box.min.x, vertex.x);
            box.min.y = std::min(box.min.y, vertex.y);
            box.min.z = std::min(box.min.z, vertex.z);
            box.max.x = std::max(box.max.x, vertex.x);
            box.max.y = std::max(box.max.y, vertex.y);
            box.max.z = std::max(box.max.z, vertex.z);
        }
    }
    return box;
}

bool SameBox(const BoundingBox& a, const BoundingBox& b) {
    return a.min.x == b.min.x && a.min.y == b.min.y && a.min.z == b.min.z &&
           a.max.x == b.max.x && a.max.y == b.max.y && a.max.z == b.max.z;
}

std::string FileNameOf(const std::string& path) {
    const std::size_t slash = path.find_last_of("/\\");
    return (slash == std::string::npos) ? path : path.substr(slash + 1);
}

} // namespace

// ---------------------------------------------------------------------------
// Stage names
// ---------------------------------------------------------------------------

std::string_view MeshAssetModel::StageName(Stage stage) noexcept {
    switch (stage) {
        case Stage::Read: return "read";
        case Stage::Parse: return "parse";
        case Stage::Triangles: return "triangles";
        case Stage::Bounds: return "bounds";
        case Stage::BoundingSphere: return "bounding sphere";
    }
    return "read";
}

// ---------------------------------------------------------------------------
// IExampleHost
// ---------------------------------------------------------------------------

bool MeshAssetModel::SetMesh(nosp::render::MeshData&& mesh, std::string_view resolvedPath) {
    if (mesh.Empty()) return false; // real geometry only, never a fallback shape
    mesh_ = std::move(mesh);
    filePath_ = std::string(resolvedPath);
    canonicalBunny_ = (FileNameOf(filePath_) == "bunny.obj.txt");
    loaded_ = false;
    Reset();
    return true;
}

void MeshAssetModel::SetSeed(std::uint64_t seed) {
    seed_ = seed;
    Reset();
}

// ---------------------------------------------------------------------------
// Staged real load
// ---------------------------------------------------------------------------

void MeshAssetModel::EnsureLoaded() {
    if (loaded_) return;
    loaded_ = true;

    // --- stage 1: read the bytes and hash them (production SHA-256) ---------
    std::string bytes;
    const bool readOk = ReadFileBytes(filePath_, bytes);
    fileByteCount_ = readOk ? bytes.size() : 0;
    sha256Hex_.clear();
    sha256Computed_ = nosp::spatial::ComputeFileSha256Hex(filePath_, sha256Hex_, nullptr);
    sha256MatchesPin_ =
        sha256Computed_ && (sha256Hex_ == std::string(nosp::render::kBunnyAssetSha256));

    // --- stage 2: parse with the production parser --------------------------
    stagedMesh_ = readOk ? nosp::render::ParseObjMesh(bytes) : nosp::render::MeshData{};
    vertexRecords_ = stagedMesh_.stats.vertexRecords;
    faceRecords_ = stagedMesh_.stats.faceRecords;
    rejectedFaces_ = stagedMesh_.stats.rejectedFaces;
    fanTriangulatedFaces_ = stagedMesh_.stats.fanTriangulatedFaces;
    malformedVertices_ = stagedMesh_.stats.malformedVertices;

    // --- stage 3/4/5: triangles, AABB and bounding sphere ------------------
    stagedTriangleCount_ = stagedMesh_.TriangleCount();
    stagedVertexCount_ = stagedMesh_.VertexCount();
    stagedBounds_ = stagedMesh_.bounds;
    bounds_ = mesh_.bounds;                 // the loader's own AABB
    sphereCenter_ = mesh_.Center();
    sphereRadius_ = mesh_.BoundingRadius();

    // Cross-check: an independent re-read + re-parse of the same file must
    // reproduce the shell-loaded mesh exactly (counts and triangle bytes).
    const bool sameCounts =
        stagedMesh_.TriangleCount() == mesh_.TriangleCount() &&
        stagedMesh_.VertexCount() == mesh_.VertexCount();
    const bool sameTriangles =
        sameCounts &&
        (mesh_.triangles.empty() ||
         std::memcmp(mesh_.triangles.data(), stagedMesh_.triangles.data(),
                     mesh_.triangles.size() * sizeof(nosp::spatial::Triangle)) == 0);
    stagedMatchesShell_ = readOk && sameCounts && sameTriangles && SameBox(bounds_, stagedBounds_);
}

// ---------------------------------------------------------------------------
// IStepModel
// ---------------------------------------------------------------------------

std::size_t MeshAssetModel::StepCount(std::uint32_t level) const {
    return (level == kLevelWholeLoad) ? 1 : kStageCount;
}

std::string_view MeshAssetModel::LevelName(std::uint32_t level) const {
    return (level == kLevelWholeLoad) ? std::string_view("whole-load")
                                      : std::string_view("per-stage");
}

void MeshAssetModel::Reset() {
    level_ = kLevelPerStage;
    step_ = 0;
    stage_ = Stage::Read;
}

MeshAssetModel::Stage MeshAssetModel::StageOfStep(std::uint32_t level, std::size_t k) const noexcept {
    if (level == kLevelWholeLoad) return Stage::BoundingSphere;
    const std::size_t index = std::min(k, kStageCount - 1);
    return static_cast<Stage>(index);
}

void MeshAssetModel::Apply(std::uint32_t level, std::size_t k) {
    level_ = level;
    step_ = k;
    EnsureLoaded();
    stage_ = StageOfStep(level, k);
}

std::int64_t MeshAssetModel::CanonicalIndexOf(std::uint32_t level, std::size_t k) const noexcept {
    if (level == kLevelWholeLoad) return static_cast<std::int64_t>(kStageCount - 1);
    return static_cast<std::int64_t>(std::min(k, kStageCount - 1));
}

StepInfo MeshAssetModel::Describe(std::uint32_t level, std::size_t k) const {
    static constexpr std::string_view kFunctions[kStageCount] = {
        "MeshAsset::ReadFileBytes + ComputeFileSha256Hex",
        "MeshAsset::ParseObjMesh",
        "MeshData::triangles",
        "MeshData::bounds",
        "MeshData::Center + MeshData::BoundingRadius",
    };
    const Stage stage = StageOfStep(level, k);
    return StepInfo{ "mesh", kFunctions[static_cast<std::size_t>(stage)], level };
}

void MeshAssetModel::Narrate(NarrationSink& out) const {
    const Stage stage = stage_;
    out.Field("stage", "mesh");
    out.Field("step stage", StageName(stage));
    out.Field("mesh file", filePath_);
    out.FieldF("seed", "%llu", static_cast<unsigned long long>(seed_));

    // Stage 1: read + identity.
    out.FieldF("file bytes", "%zu", fileByteCount_);
    out.Field("sha256", sha256Hex_);
    out.Field("sha256 expected", nosp::render::kBunnyAssetSha256);
    const char* matchBadge = "yes (pinned bunny)";
    if (!sha256MatchesPin_) {
        matchBadge = canonicalBunny_ ? "NO -- asset drifted" : "n/a (--mesh)";
    }
    out.FieldF("sha256 match", "%s", matchBadge);

    if (!StageRevealed(Stage::Parse)) return;
    out.FieldF("obj v records", "%zu", vertexRecords_);
    out.FieldF("obj f records", "%zu", faceRecords_);
    out.FieldF("rejected faces", "%zu", rejectedFaces_);
    out.FieldF("fan-triangulated", "%zu", fanTriangulatedFaces_);
    out.FieldF("malformed v records", "%zu", malformedVertices_);

    if (!StageRevealed(Stage::Triangles)) return;
    out.FieldF("triangles", "%zu", mesh_.TriangleCount());
    out.FieldF("vertices", "%zu", mesh_.VertexCount());

    if (!StageRevealed(Stage::Bounds)) return;
    out.FieldF("aabb min", "%.6f %.6f %.6f", static_cast<double>(bounds_.min.x),
               static_cast<double>(bounds_.min.y), static_cast<double>(bounds_.min.z));
    out.FieldF("aabb max", "%.6f %.6f %.6f", static_cast<double>(bounds_.max.x),
               static_cast<double>(bounds_.max.y), static_cast<double>(bounds_.max.z));

    if (!StageRevealed(Stage::BoundingSphere)) return;
    out.FieldF("sphere center", "%.6f %.6f %.6f", static_cast<double>(sphereCenter_.x),
               static_cast<double>(sphereCenter_.y), static_cast<double>(sphereCenter_.z));
    out.FieldF("sphere radius", "%.6f", static_cast<double>(sphereRadius_));
}

void MeshAssetModel::WriteSnapshotJson(std::ostream& os) const {
    os << "{";
    os << "\"stage\": \"" << StageName(stage_) << "\", ";
    os << "\"mesh_file\": \"" << FileNameOf(filePath_) << "\", ";
    os << "\"file_bytes\": " << fileByteCount_ << ", ";
    os << "\"sha256\": \"" << sha256Hex_ << "\", ";
    os << "\"sha256_computed\": " << (sha256Computed_ ? "true" : "false") << ", ";
    os << "\"sha256_matches_pin\": " << (sha256MatchesPin_ ? "true" : "false") << ", ";
    os << "\"canonical_bunny\": " << (canonicalBunny_ ? "true" : "false") << ", ";
    os << "\"vertex_records\": " << vertexRecords_ << ", ";
    os << "\"face_records\": " << faceRecords_ << ", ";
    os << "\"rejected_faces\": " << rejectedFaces_ << ", ";
    os << "\"fan_triangulated_faces\": " << fanTriangulatedFaces_ << ", ";
    os << "\"triangles\": " << mesh_.TriangleCount() << ", ";
    os << "\"vertices\": " << mesh_.VertexCount() << ", ";
    os << "\"staged_triangles\": " << stagedTriangleCount_ << ", ";
    os << "\"staged_vertices\": " << stagedVertexCount_ << ", ";
    os << "\"staged_matches_shell\": " << (stagedMatchesShell_ ? "true" : "false") << ", ";
    os << "\"aabb_min\": [";
    WriteFloat(os, bounds_.min.x); os << ", ";
    WriteFloat(os, bounds_.min.y); os << ", ";
    WriteFloat(os, bounds_.min.z); os << "], ";
    os << "\"aabb_max\": [";
    WriteFloat(os, bounds_.max.x); os << ", ";
    WriteFloat(os, bounds_.max.y); os << ", ";
    WriteFloat(os, bounds_.max.z); os << "], ";
    os << "\"sphere_center\": [";
    WriteFloat(os, sphereCenter_.x); os << ", ";
    WriteFloat(os, sphereCenter_.y); os << ", ";
    WriteFloat(os, sphereCenter_.z); os << "], ";
    os << "\"sphere_radius\": ";
    WriteFloat(os, sphereRadius_);
    os << "}";
}

// ---------------------------------------------------------------------------
// Invariants
// ---------------------------------------------------------------------------

void MeshAssetModel::RegisterInvariants(InvariantRegistry& reg) {
    // 1. The file hash equals the pinned canonical digest (for the canonical
    //    asset). With an explicit `--mesh` the example reports a well-formed
    //    digest instead of claiming a false identity.
    reg.Add("sha256 == kBunnyAssetSha256", [this]() -> CheckResult {
        char detail[192];
        if (!sha256Computed_) {
            std::snprintf(detail, sizeof(detail), "no digest: '%s' is unreadable",
                          filePath_.c_str());
            return CheckResult::Fail(detail);
        }
        if (!canonicalBunny_) {
            if (!IsLowerHex64(sha256Hex_)) {
                std::snprintf(detail, sizeof(detail), "digest '%s' is not 64 lowercase hex digits",
                              sha256Hex_.c_str());
                return CheckResult::Fail(detail);
            }
            std::snprintf(detail, sizeof(detail), "non-canonical --mesh: %s", sha256Hex_.c_str());
            return CheckResult::Pass(detail);
        }
        if (!sha256MatchesPin_) {
            std::snprintf(detail, sizeof(detail), "computed %s != pinned %s", sha256Hex_.c_str(),
                          nosp::render::kBunnyAssetSha256);
            return CheckResult::Fail(detail);
        }
        std::snprintf(detail, sizeof(detail), "%s == pinned digest", sha256Hex_.c_str());
        return CheckResult::Pass(detail);
    });

    // 2. The counts equal the real bunny's loader pins (canonical asset), or are
    //    non-zero for an explicit `--mesh`.
    reg.Add("counts == the loader's bunny pin", [this]() -> CheckResult {
        char detail[192];
        const std::size_t vertices = mesh_.VertexCount();
        const std::size_t triangles = mesh_.TriangleCount();
        if (!canonicalBunny_) {
            if (vertices == 0 || triangles == 0) {
                std::snprintf(detail, sizeof(detail), "non-canonical --mesh has %zu v / %zu tri",
                              vertices, triangles);
                return CheckResult::Fail(detail);
            }
            std::snprintf(detail, sizeof(detail), "non-canonical --mesh: %zu vertices / %zu triangles",
                          vertices, triangles);
            return CheckResult::Pass(detail);
        }
        if (vertices != nosp::render::kBunnyVertexCount ||
            triangles != nosp::render::kBunnyTriangleCount) {
            std::snprintf(detail, sizeof(detail),
                          "loader gave %zu vertices / %zu triangles, pin is %u / %u", vertices,
                          triangles, nosp::render::kBunnyVertexCount,
                          nosp::render::kBunnyTriangleCount);
            return CheckResult::Fail(detail);
        }
        std::snprintf(detail, sizeof(detail), "%zu vertices / %zu triangles == the loader pin",
                      vertices, triangles);
        return CheckResult::Pass(detail);
    });

    // 3. The AABB is exactly the one recomputed from the triangle soup.
    reg.Add("aabb == recomputed from triangles", [this]() -> CheckResult {
        const BoundingBox recomputed = RecomputeBounds(mesh_.triangles);
        char detail[192];
        if (!SameBox(recomputed, bounds_)) {
            std::snprintf(detail, sizeof(detail),
                          "loader [%.6f %.6f %.6f]-[%.6f %.6f %.6f] != recomputed "
                          "[%.6f %.6f %.6f]-[%.6f %.6f %.6f]",
                          static_cast<double>(bounds_.min.x), static_cast<double>(bounds_.min.y),
                          static_cast<double>(bounds_.min.z), static_cast<double>(bounds_.max.x),
                          static_cast<double>(bounds_.max.y), static_cast<double>(bounds_.max.z),
                          static_cast<double>(recomputed.min.x),
                          static_cast<double>(recomputed.min.y),
                          static_cast<double>(recomputed.min.z),
                          static_cast<double>(recomputed.max.x),
                          static_cast<double>(recomputed.max.y),
                          static_cast<double>(recomputed.max.z));
            return CheckResult::Fail(detail);
        }
        std::snprintf(detail, sizeof(detail), "[%.6f %.6f %.6f]-[%.6f %.6f %.6f]",
                      static_cast<double>(bounds_.min.x), static_cast<double>(bounds_.min.y),
                      static_cast<double>(bounds_.min.z), static_cast<double>(bounds_.max.x),
                      static_cast<double>(bounds_.max.y), static_cast<double>(bounds_.max.z));
        return CheckResult::Pass(detail);
    });

    // 4. The staged re-read + re-parse reproduces the shell-loaded mesh.
    reg.Add("staged load == shell-loaded mesh", [this]() -> CheckResult {
        char detail[192];
        if (!stagedMatchesShell_) {
            std::snprintf(detail, sizeof(detail),
                          "staged %zu triangles / %zu vertices != shell %zu / %zu",
                          stagedTriangleCount_, stagedVertexCount_, mesh_.TriangleCount(),
                          mesh_.VertexCount());
            return CheckResult::Fail(detail);
        }
        std::snprintf(detail, sizeof(detail), "re-parsed %zu triangles byte-identically",
                      stagedTriangleCount_);
        return CheckResult::Pass(detail);
    });

    // 5. The bounding sphere really contains every triangle vertex.
    reg.Add("bounding sphere contains every vertex", [this]() -> CheckResult {
        double worst = 0.0;
        for (const nosp::spatial::Triangle& triangle : mesh_.triangles) {
            for (const Vector3& vertex : { triangle.v0, triangle.v1, triangle.v2 }) {
                const double dx = static_cast<double>(vertex.x - sphereCenter_.x);
                const double dy = static_cast<double>(vertex.y - sphereCenter_.y);
                const double dz = static_cast<double>(vertex.z - sphereCenter_.z);
                const double distance = std::sqrt(dx * dx + dy * dy + dz * dz);
                const double excess = distance - static_cast<double>(sphereRadius_);
                if (excess > worst) worst = excess;
            }
        }
        char detail[192];
        if (worst > 1e-6) {
            std::snprintf(detail, sizeof(detail), "a vertex is %.3e beyond radius %.6f", worst,
                          static_cast<double>(sphereRadius_));
            return CheckResult::Fail(detail);
        }
        std::snprintf(detail, sizeof(detail), "max excess %.3e over radius %.6f", worst,
                      static_cast<double>(sphereRadius_));
        return CheckResult::Pass(detail);
    });
}

} // namespace nosp::render::example
