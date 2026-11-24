// nosp::render::MeshAsset — headless CPU-side mesh loading
// (backlog entry `mesh-asset-pipeline`, plan_mesh_asset_pipeline.md).
//
// WHY THIS IS NOT RAYLIB. `LoadModel` dispatches on the file extension, so it
// rejects `bunny.obj.txt`, and it uploads to the GPU, so it needs
// `InitWindow`. Slicing, traversal and offline dataset generation need the
// opposite. The parse below is therefore extension-blind by construction: the
// caller hands in bytes, so the file name never influences the result, and
// nothing here creates a window or touches the GPU.
//
// The parser is deliberately paranoid in one specific way: every `f` record is
// either emitted as at least one triangle or counted as rejected. A loader that
// silently drops geometry would make any "measured on the bunny" claim
// unfalsifiable, which is the failure mode this module exists to remove.

#include "nosp/render/MeshAsset.hpp"

#include <algorithm>
#include <array>
#include <charconv>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <filesystem>
#include <fstream>
#include <iterator>
#include <string>
#include <utility>
#include <system_error>
#include <vector>

#ifdef _WIN32
// kernel32 (no <windows.h> here: it clashes with raylib's names); used for the exe-folder fallback.
extern "C" __declspec(dllimport) unsigned long __stdcall GetModuleFileNameW(void* module, wchar_t* fileName, unsigned long size);
#endif

namespace nosp::render {
namespace {

namespace fs = std::filesystem;


/// Upper bound on one face's corner count. Guards a malformed `f` record with
/// thousands of tokens from growing the corner buffer without limit; a face
/// beyond this is rejected rather than silently truncated.
constexpr std::size_t kMaxFaceCorners = 64;

constexpr bool IsSpace(char c) noexcept {
    return c == ' ' || c == '\t' || c == '\r' || c == '\n' || c == '\f' || c == '\v';
}

[[nodiscard]] std::string_view Trim(std::string_view s) noexcept {
    std::size_t b = 0;
    std::size_t e = s.size();
    while (b < e && IsSpace(s[b])) ++b;
    while (e > b && IsSpace(s[e - 1])) --e;
    return s.substr(b, e - b);
}

/// Whitespace-delimited token walk over one line.
[[nodiscard]] bool NextToken(std::string_view line, std::size_t& pos,
                             std::string_view& out) noexcept {
    while (pos < line.size() && IsSpace(line[pos])) ++pos;
    if (pos >= line.size()) return false;
    const std::size_t start = pos;
    while (pos < line.size() && !IsSpace(line[pos])) ++pos;
    out = line.substr(start, pos - start);
    return true;
}

/// Strict float token: the whole token must be one number. Rejecting partial
/// parses is what turns "v 1.0 abc 3.0" into a counted malformed vertex instead
/// of a plausible-looking (1.0, 0.0, 3.0).
[[nodiscard]] bool ParseFloatToken(std::string_view tok, float& out) noexcept {
    if (tok.empty()) return false;
    const char* b = tok.data();
    const char* e = b + tok.size();
    float v = 0.0f;
    const std::from_chars_result r = std::from_chars(b, e, v);
    if (r.ec != std::errc{} || r.ptr != e) return false;
    out = v;
    return true;
}

/// Strict integer token for a face corner. OBJ writes a corner as `v`, `v/vt`,
/// `v//vn` or `v/vt/vn`; only the position index is used, so the token is cut at
/// the first '/'. Index 0 is not a valid OBJ index and is rejected by the
/// caller (it would otherwise alias vertex 0 through the negative-index rule).
[[nodiscard]] bool ParseVertexIndexToken(std::string_view tok, long long& out) noexcept {
    const std::size_t slash = tok.find('/');
    if (slash != std::string_view::npos) tok = tok.substr(0, slash);
    if (tok.empty()) return false;
    const char* b = tok.data();
    const char* e = b + tok.size();
    long long v = 0;
    const std::from_chars_result r = std::from_chars(b, e, v);
    if (r.ec != std::errc{} || r.ptr != e) return false;
    out = v;
    return true;
}

void ExpandBounds(BoundingBox& box, bool& seen, const Vector3& v) noexcept {
    if (!seen) {
        box.min = v;
        box.max = v;
        seen = true;
        return;
    }
    if (v.x < box.min.x) box.min.x = v.x;
    if (v.y < box.min.y) box.min.y = v.y;
    if (v.z < box.min.z) box.min.z = v.z;
    if (v.x > box.max.x) box.max.x = v.x;
    if (v.y > box.max.y) box.max.y = v.y;
    if (v.z > box.max.z) box.max.z = v.z;
}

/// Bounds of a triangle soup; zeroed when there is none.
[[nodiscard]] BoundingBox BoundsOf(std::span<const spatial::Triangle> tris) noexcept {
    BoundingBox box{};
    bool seen = false;
    for (const spatial::Triangle& t : tris) {
        ExpandBounds(box, seen, t.v0);
        ExpandBounds(box, seen, t.v1);
        ExpandBounds(box, seen, t.v2);
    }
    return seen ? box : BoundingBox{};
}

} // namespace

// ---------------------------------------------------------------------------
// ObjParseStats reconciliation note
//
// faceRecords == emitted-faces + rejectedFaces, where an emitted face produced
// either one triangle (3 corners) or a fan of (corners - 2) triangles.
// fanTriangulatedFaces counts the emitted faces that took the fan path.
// ---------------------------------------------------------------------------

// ---------------------------------------------------------------------------
// MeshData
// ---------------------------------------------------------------------------

Vector3 MeshData::Center() const noexcept {
    return Vector3{
        (bounds.min.x + bounds.max.x) * 0.5f,
        (bounds.min.y + bounds.max.y) * 0.5f,
        (bounds.min.z + bounds.max.z) * 0.5f
    };
}

float MeshData::BoundingRadius() const noexcept {
    if (triangles.empty()) return 0.0f;
    const float dx = bounds.max.x - bounds.min.x;
    const float dy = bounds.max.y - bounds.min.y;
    const float dz = bounds.max.z - bounds.min.z;
    return 0.5f * std::sqrt(dx * dx + dy * dy + dz * dz);
}

// ---------------------------------------------------------------------------
// Parsing
// ---------------------------------------------------------------------------

MeshData ParseObjMesh(std::string_view text) {
    MeshData mesh;

    std::size_t pos = 0;
    while (pos <= text.size()) {
        const std::size_t nl = text.find('\n', pos);
        const std::size_t lineEnd = (nl == std::string_view::npos) ? text.size() : nl;
        const std::string_view line = Trim(text.substr(pos, lineEnd - pos));
        pos = (nl == std::string_view::npos) ? text.size() + 1 : nl + 1;

        if (line.empty() || line[0] == '#') continue;

        std::size_t p = 0;
        std::string_view keyword;
        if (!NextToken(line, p, keyword)) continue;

        if (keyword == "v") {
            std::string_view sx, sy, sz;
            float x = 0.0f, y = 0.0f, z = 0.0f;
            if (!NextToken(line, p, sx) || !NextToken(line, p, sy) || !NextToken(line, p, sz) ||
                !ParseFloatToken(sx, x) || !ParseFloatToken(sy, y) || !ParseFloatToken(sz, z) ||
                !std::isfinite(x) || !std::isfinite(y) || !std::isfinite(z)) {
                ++mesh.stats.malformedVertices;
                continue;
            }
            mesh.positions.push_back(Vector3{ x, y, z });
            ++mesh.stats.vertexRecords;
            continue;
        }

        if (keyword == "f") {
            ++mesh.stats.faceRecords;

            std::array<std::uint32_t, kMaxFaceCorners> corners{};
            std::size_t cornerCount = 0;
            bool bad = false;

            std::string_view tok;
            while (NextToken(line, p, tok)) {
                long long raw = 0;
                if (!ParseVertexIndexToken(tok, raw) || raw == 0) {
                    bad = true;
                    break;
                }
                // OBJ indices are 1-based; negative ones count back from the
                // end of the vertex list as it stands at this point in the file.
                const long long resolved = (raw > 0)
                    ? (raw - 1)
                    : (static_cast<long long>(mesh.positions.size()) + raw);
                if (resolved < 0 ||
                    resolved >= static_cast<long long>(mesh.positions.size())) {
                    bad = true;
                    break;
                }
                if (cornerCount >= kMaxFaceCorners) {
                    bad = true;
                    break;
                }
                corners[cornerCount++] = static_cast<std::uint32_t>(resolved);
            }

            if (bad || cornerCount < 3) {
                ++mesh.stats.rejectedFaces;
                continue;
            }
            if (cornerCount > 3) ++mesh.stats.fanTriangulatedFaces;

            // Fan triangulation: (c0, ci, ci+1) for i in 1..cornerCount-2.
            for (std::size_t i = 1; i + 1 < cornerCount; ++i) {
                spatial::Triangle tri{};
                tri.v0 = mesh.positions[corners[0]];
                tri.v1 = mesh.positions[corners[i]];
                tri.v2 = mesh.positions[corners[i + 1]];
                mesh.triangles.push_back(tri);
            }
            continue;
        }

        // Every other record type (vn, vt, g, o, s, mtllib, usemtl, ...) is
        // irrelevant to a position-only triangle soup and is ignored.
    }

    mesh.stats.triangles = mesh.triangles.size();
    mesh.bounds = BoundsOf(mesh.triangles);
    return mesh;
}

MeshLoadResult LoadObjMesh(const std::string& path) {
    MeshLoadResult result;

    std::ifstream in(path, std::ios::binary);
    if (!in) return result;

    std::string text;
    if (in.seekg(0, std::ios::end)) {
        const std::streamoff size = in.tellg();
        if (size > 0) text.reserve(static_cast<std::size_t>(size));
    }
    in.seekg(0, std::ios::beg);

    text.assign(std::istreambuf_iterator<char>(in), std::istreambuf_iterator<char>());
    if (in.bad()) return result; // a partial read must not look like a valid mesh

    result.mesh = ParseObjMesh(text);
    result.path = path;
    result.ok = true;
    return result;
}

// ---------------------------------------------------------------------------
// Asset path resolution
// ---------------------------------------------------------------------------

namespace {

/// The folder of the running exe; empty when it cannot be read.
fs::path ExeDir() {
#ifdef _WIN32
    std::wstring buf(1024, L'\0');
    for (;;) {
        const unsigned long n = GetModuleFileNameW(nullptr, buf.data(), static_cast<unsigned long>(buf.size()));
        if (n == 0) return {};
        if (n < buf.size()) {
            buf.resize(n);
            break;
        }
        buf.resize(buf.size() * 2); // truncated: a longer path
    }
    return fs::path(buf).parent_path();
#else
    std::error_code ec;
    const fs::path exe = fs::read_symlink("/proc/self/exe", ec);
    return ec ? fs::path() : exe.parent_path();
#endif
}

/// Walks up from \p dir (inclusive) until \p rel exists under it; stops at an install root (kInstallRootMarker).
std::string WalkUp(fs::path dir, const fs::path& rel) {
    std::error_code ec;
    for (;;) {
        const fs::path candidate = dir / rel;
        if (fs::is_regular_file(candidate, ec)) {
            return candidate.string();
        }
        ec.clear();
        if (fs::is_regular_file(dir / kInstallRootMarker, ec)) break; // never above an install root
        ec.clear();

        const fs::path parent = dir.parent_path();
        if (parent.empty() || parent == dir) break;
        dir = parent;
    }
    return {};
}

/// The nearest folder at or above \p dir holding CMakeLists.txt or the install-root marker; empty when none.
fs::path RootFrom(fs::path dir) {
    std::error_code ec;
    for (;;) {
        if (fs::is_regular_file(dir / kInstallRootMarker, ec) || fs::is_regular_file(dir / "CMakeLists.txt", ec)) return dir;
        ec.clear();
        const fs::path parent = dir.parent_path();
        if (parent.empty() || parent == dir) break;
        dir = parent;
    }
    return {};
}

} // namespace

std::string ResolveAssetPath(const std::string& relativePath, const std::string& startDir) {
    if (relativePath.empty()) return {};

    std::error_code ec;
    const fs::path rel(relativePath);
    if (!startDir.empty()) {
        const fs::path dir = fs::absolute(fs::path(startDir), ec);
        if (ec) return {};
        return WalkUp(dir, rel);
    }
    const fs::path cwd = fs::current_path(ec);
    if (!ec) {
        std::string found = WalkUp(cwd, rel);
        if (!found.empty()) return found;
    }
    // Not found from the working directory: an installed app started elsewhere finds its data from its own folder.
    static const fs::path exeDir = ExeDir();
    if (exeDir.empty()) return {};
    return WalkUp(exeDir, rel);
}

std::string ResolveRootDir() {
    std::error_code ec;
    const fs::path cwd = fs::current_path(ec);
    if (!ec) {
        const fs::path root = RootFrom(cwd);
        if (!root.empty()) return root.string();
    }
    static const fs::path exeDir = ExeDir();
    if (exeDir.empty()) return {};
    const fs::path root = RootFrom(exeDir);
    return root.empty() ? std::string() : root.string();
}

std::string ResolveBunnyAssetPath(const std::string& startDir) {
    return ResolveAssetPath(kBunnyAssetRelativePath, startDir);
}

MeshLoadResult LoadBunnyMesh(const std::string& startDir) {
    const std::string resolved = ResolveBunnyAssetPath(startDir);
    if (resolved.empty()) return MeshLoadResult{};
    return LoadObjMesh(resolved);
}

std::vector<spatial::Triangle> LoadDemoBunnyNormalized(float targetExtent) {
    MeshLoadResult loaded = LoadBunnyMesh();
    if (!loaded.ok || loaded.mesh.triangles.empty() || loaded.mesh.positions.empty()) {
        std::fprintf(stderr,
                     "canonical mesh unavailable: %s (run scripts/setup_dependencies.ps1); "
                     "refusing to substitute synthetic geometry\n",
                     kBunnyAssetRelativePath);
        return {};
    }
    // Same framing the demos' former private loaders computed: the AABB of ALL
    // `v` records, centred at the origin, largest extent -> targetExtent.
    Vector3 minP{ 1e9f, 1e9f, 1e9f };
    Vector3 maxP{ -1e9f, -1e9f, -1e9f };
    for (const Vector3& v : loaded.mesh.positions) {
        minP.x = std::min(minP.x, v.x); minP.y = std::min(minP.y, v.y); minP.z = std::min(minP.z, v.z);
        maxP.x = std::max(maxP.x, v.x); maxP.y = std::max(maxP.y, v.y); maxP.z = std::max(maxP.z, v.z);
    }
    const Vector3 c{ (minP.x + maxP.x) * 0.5f, (minP.y + maxP.y) * 0.5f, (minP.z + maxP.z) * 0.5f };
    const float extent = std::max({ maxP.x - minP.x, maxP.y - minP.y, maxP.z - minP.z });
    const float scale = (extent > 1e-6f) ? (targetExtent / extent) : 1.0f;
    std::vector<spatial::Triangle> tris = std::move(loaded.mesh.triangles);
    for (auto& t : tris) {
        t.v0 = { (t.v0.x - c.x) * scale, (t.v0.y - c.y) * scale, (t.v0.z - c.z) * scale };
        t.v1 = { (t.v1.x - c.x) * scale, (t.v1.y - c.y) * scale, (t.v1.z - c.z) * scale };
        t.v2 = { (t.v2.x - c.x) * scale, (t.v2.y - c.y) * scale, (t.v2.z - c.z) * scale };
    }
    return tris;
}

// ---------------------------------------------------------------------------
// Normalization
// ---------------------------------------------------------------------------

Vector3 MeshNormalization::Apply(const Vector3& v) const noexcept {
    return Vector3{
        (v.x - translation.x) * scale,
        (v.y - translation.y) * scale,
        (v.z - translation.z) * scale
    };
}

Vector3 MeshNormalization::Invert(const Vector3& v) const noexcept {
    const float invScale = (scale != 0.0f) ? (1.0f / scale) : 0.0f;
    return Vector3{
        v.x * invScale + translation.x,
        v.y * invScale + translation.y,
        v.z * invScale + translation.z
    };
}

MeshNormalization NormalizeToUnitSphere(MeshData& mesh) {
    MeshNormalization transform{};
    if (mesh.Empty()) return transform; // identity

    const float radius = mesh.BoundingRadius();
    if (!std::isfinite(radius) || radius <= 0.0f) return transform; // nothing to scale

    transform.translation = mesh.Center();
    transform.scale = 1.0f / radius;

    for (Vector3& p : mesh.positions) p = transform.Apply(p);
    for (spatial::Triangle& t : mesh.triangles) {
        t.v0 = transform.Apply(t.v0);
        t.v1 = transform.Apply(t.v1);
        t.v2 = transform.Apply(t.v2);
    }
    mesh.bounds = BoundsOf(mesh.triangles);
    return transform;
}

// ---------------------------------------------------------------------------
// Scale-aware epsilons
// ---------------------------------------------------------------------------

// MakeScaleAwareEpsilons is header-inline: nosp/render/ScaleAwareEpsilons.hpp.

// ---------------------------------------------------------------------------
// CPU triangle soup from a raylib Mesh
// ---------------------------------------------------------------------------

std::vector<spatial::Triangle> ExtractTriangles(const Mesh& mesh) {
    std::vector<spatial::Triangle> out;
    if (mesh.vertices == nullptr || mesh.vertexCount <= 0) return out;

    const long long vertexCount = static_cast<long long>(mesh.vertexCount);
    const long long maxTriangles = vertexCount / 3; // trailing vertices are ignored
    long long triangleCount = static_cast<long long>(mesh.triangleCount);
    if (triangleCount <= 0 || triangleCount > maxTriangles) triangleCount = maxTriangles;

    out.reserve(static_cast<std::size_t>(triangleCount));
    for (long long t = 0; t < triangleCount; ++t) {
        spatial::Triangle tri{};
        Vector3* dst[3] = { &tri.v0, &tri.v1, &tri.v2 };
        for (long long k = 0; k < 3; ++k) {
            const long long slot = t * 3 + k;
            long long index = slot;
            if (mesh.indices != nullptr) {
                index = static_cast<long long>(mesh.indices[slot]);
                if (index < 0 || index >= vertexCount) index = 0; // malformed index guard
            }
            const float* p = mesh.vertices + index * 3;
            *dst[k] = Vector3{ p[0], p[1], p[2] };
        }
        out.push_back(tri);
    }
    return out;
}

MeshData MeshDataFromRaylibMesh(const Mesh& mesh) {
    MeshData data;
    data.triangles = ExtractTriangles(mesh);

    if (mesh.vertices != nullptr && mesh.vertexCount > 0) {
        data.positions.reserve(static_cast<std::size_t>(mesh.vertexCount));
        for (long long i = 0; i < static_cast<long long>(mesh.vertexCount); ++i) {
            const float* p = mesh.vertices + i * 3;
            data.positions.push_back(Vector3{ p[0], p[1], p[2] });
        }
    }

    data.stats.vertexRecords = data.positions.size();
    data.stats.faceRecords = data.triangles.size();
    data.stats.triangles = data.triangles.size();
    data.bounds = BoundsOf(data.triangles);
    return data;
}

// ---------------------------------------------------------------------------
// ModelHandle
// ---------------------------------------------------------------------------

ModelHandle::ModelHandle(Model model) noexcept : model_(model), owned_(true) {}

ModelHandle::~ModelHandle() {
    Reset();
}

ModelHandle::ModelHandle(ModelHandle&& other) noexcept
    : model_(other.model_), owned_(other.owned_) {
    other.model_ = Model{};
    other.owned_ = false;
}

ModelHandle& ModelHandle::operator=(ModelHandle&& other) noexcept {
    if (this != &other) {
        Reset();
        model_ = other.model_;
        owned_ = other.owned_;
        other.model_ = Model{};
        other.owned_ = false;
    }
    return *this;
}

bool ModelHandle::Valid() const noexcept {
    return owned_ && model_.meshCount > 0;
}

Model ModelHandle::Release() noexcept {
    const Model model = model_;
    model_ = Model{};
    owned_ = false;
    return model;
}

void ModelHandle::Reset() noexcept {
    if (owned_) UnloadModel(model_);
    model_ = Model{};
    owned_ = false;
}

} // namespace nosp::render
