#pragma once

// Mesh asset pipeline: CPU-side mesh loading and triangle extraction that work
// with NO OpenGL context.
//
// WHY THIS EXISTS. Raylib's `LoadModel` dispatches on the file extension, so it
// refuses `bunny.obj.txt`, and it uploads to the GPU, so it needs
// `InitWindow`. Every spatial suite and the offline dataset generator need the
// opposite: a triangle soup on the CPU, in a process that never creates a
// window. This header owns that path and nothing else.
//
// The canonical asset is the Stanford Bunny at `external/3d/bunny.obj.txt`
// (2,503 vertices / 4,968 triangles, positions only, +Y up, R ~ 0.1247). Its
// geometry is pinned by `design_intent.md` section 3 and re-verified against
// the real file by `tests/render/test_mesh_asset.cpp`; the constants below are
// that pin, so a drifted or truncated asset fails a test instead of silently
// retraining a model on the wrong mesh.

#include "nosp/Core.hpp"
#include "nosp/render/ScaleAwareEpsilons.hpp"
#include "nosp/spatial/TraversalKernel.hpp" // Triangle

#include <cstddef>
#include <cstdint>
#include <string>
#include <string_view>
#include <vector>

namespace nosp::render {

// ---------------------------------------------------------------------------
// Canonical asset identity (design_intent.md section 3)
// ---------------------------------------------------------------------------

/// Repository-relative path of the canonical Stanford Bunny. The `.txt`
/// extension is deliberate: `.gitignore` excludes `*.obj` because those are
/// MSVC object files, and `external/*` is not version-controlled at all.
inline constexpr const char* kBunnyAssetRelativePath = "external/3d/bunny.obj.txt";

/// Lowercase hex SHA-256 of the canonical bunny. `scripts/setup_dependencies.ps1`
/// verifies the download against this, and the load test verifies the file on
/// disk against the same digest so both sides cannot drift.
inline constexpr const char* kBunnyAssetSha256 =
    "e4bfe098950c61c42190fefe8f23ad7b469da8d5d488c8f8e28a0e0b00c4c88c";

/// Pin on the canonical bunny's vertex count.
inline constexpr std::uint32_t kBunnyVertexCount = 2503;

/// Pin on the canonical bunny's triangle count.
inline constexpr std::uint32_t kBunnyTriangleCount = 4968;

/// Bounding-sphere radius of the canonical bunny: half the diagonal of its AABB.
inline constexpr float kBunnyBoundingRadius = 0.1247f;

// ---------------------------------------------------------------------------
// OBJ parsing
// ---------------------------------------------------------------------------

/// What `ParseObjMesh` accepted and what it refused. Every face in the file is
/// accounted for exactly once: `triangles + fanTriangulatedFaces-derived output
/// + rejectedFaces` reconciles with `faceRecords`. Silent dropping is the one
/// behaviour that would make a load test lie, so it is counted, never ignored.
struct ObjParseStats {
    std::size_t vertexRecords = 0;      ///< Well-formed `v` records
    std::size_t faceRecords = 0;        ///< `f` records seen
    std::size_t triangles = 0;          ///< Triangles emitted (== mesh.triangles.size())
    std::size_t fanTriangulatedFaces = 0; ///< Faces with >3 corners, fan-triangulated
    std::size_t rejectedFaces = 0;      ///< <3 corners, malformed, or bad vertex index
    std::size_t malformedVertices = 0;  ///< `v` records with non-finite components
};

/// A parsed mesh: the source vertex list exactly as the file holds it, plus a
/// triangle soup. No recentering and no rescaling happen here -- call
/// `NormalizeToUnitSphere` if the caller wants that, so the transform is
/// explicit and recordable.
struct MeshData {
    std::vector<Vector3> positions;   ///< `v` records, in file order
    std::vector<spatial::Triangle> triangles; ///< One Triangle per emitted face
    ObjParseStats stats{};
    BoundingBox bounds{};             ///< Union of triangle vertices; zeroed when empty

    [[nodiscard]] bool Empty() const noexcept { return triangles.empty(); }
    [[nodiscard]] std::size_t TriangleCount() const noexcept { return triangles.size(); }
    [[nodiscard]] std::size_t VertexCount() const noexcept { return positions.size(); }

    /// Centre of `bounds`; the origin for an empty mesh.
    [[nodiscard]] Vector3 Center() const noexcept;

    /// Half the diagonal of `bounds`, the `R` MakeScaleAwareEpsilons consumes. Returns 0 when `triangles` is EMPTY
    /// even though `bounds` stays valid: call it BEFORE moving `triangles` out (example models' SetMesh do).
    [[nodiscard]] float BoundingRadius() const noexcept;
};

/// Parse OBJ text into a triangle soup.
///
/// Extension-agnostic by construction -- the caller supplies the bytes, so
/// `bunny.obj.txt` parses exactly like `bunny.obj`, and Raylib's extension
/// dispatch is never consulted.
///
/// Tolerated: CRLF and LF, `#` comments, blank lines and leading whitespace,
/// `v x y z` with extra components ignored, and face vertices written as
/// `v`, `v/vt`, `v//vn` or `v/vt/vn` (only the position index is used).
/// Negative (relative-to-end) indices are resolved.
/// Faces with more than three corners are fan-triangulated.
/// Faces with fewer than three corners, malformed indices, or an index outside
/// the vertex list are counted in `stats.rejectedFaces` and skipped.
[[nodiscard]] MeshData ParseObjMesh(std::string_view text);

/// Outcome of reading and parsing a file. `ok` is false only when the file could
/// not be opened or could not be read to the end; a file that parses to zero
/// triangles is still `ok` with an empty mesh, so the caller can distinguish
/// "missing asset" from "asset has no geometry".
struct MeshLoadResult {
    MeshData mesh;
    std::string path;   ///< Resolved path actually read; empty when open failed
    bool ok = false;
};

/// Read \p path and parse it as OBJ. Never throws for I/O reasons.
[[nodiscard]] MeshLoadResult LoadObjMesh(const std::string& path);

// ---------------------------------------------------------------------------
// Asset path resolution
// ---------------------------------------------------------------------------

/// Resolve a repository-relative asset path by walking UP from \p startDir
/// (default: the current working directory) until the relative path exists.
///
/// CTest runs every suite with the working directory set to the build tree, so
/// a suite that hardcoded `external/3d/bunny.obj.txt` would pass when run
/// by hand from the repository root and fail under CTest. Resolving by walking
/// up makes the same test work in both places.
///
/// An installed NOSP (tools/package) has no CMakeLists.txt: its root holds
/// kInstallRootMarker instead. The walk never goes above a folder holding that
/// marker (an install or a staged copy finds its own files, never a parent
/// repository's). With the default start (the working directory), when the
/// walk finds nothing, it is repeated from the folder of the running exe, so an
/// installed app started from any working directory still finds its data.
///
/// Returns an empty string when no ancestor holds the asset.
[[nodiscard]] std::string ResolveAssetPath(const std::string& relativePath,
                                           const std::string& startDir = {});

/// The file that marks an install root (written by tools/package/collect_files.py).
inline constexpr const char* kInstallRootMarker = "nosp_root.txt";

/// The root the app's repo-relative paths start from: the nearest folder holding
/// CMakeLists.txt or kInstallRootMarker, walking up from the working directory,
/// else from the exe's folder; empty when neither has one.
[[nodiscard]] std::string ResolveRootDir();

/// `ResolveAssetPath(kBunnyAssetRelativePath, startDir)`.
[[nodiscard]] std::string ResolveBunnyAssetPath(const std::string& startDir = {});

/// Load the canonical Stanford Bunny. `result.ok == false` when the asset is
/// absent -- callers that must not silently substitute different geometry
/// should treat that as an error, not fall back to a synthetic mesh.
[[nodiscard]] MeshLoadResult LoadBunnyMesh(const std::string& startDir = {});

/// The canonical bunny for interactive demos: loaded through LoadBunnyMesh,
/// centred on its vertex AABB and uniformly scaled so the largest extent equals
/// \p targetExtent (the framing every demo's former private loader applied).
/// Returns an EMPTY vector -- and prints why to stderr -- when the asset is
/// missing or unreadable: there is no synthetic fallback (audit_20261006-182259,
/// W4: this replaces eight private OBJ parsers, seven of which silently
/// substituted synthetic geometry).
[[nodiscard]] std::vector<spatial::Triangle> LoadDemoBunnyNormalized(float targetExtent = 3.0f);

// ---------------------------------------------------------------------------
// Normalization
// ---------------------------------------------------------------------------

/// The transform `NormalizeToUnitSphere` applied, kept so the mesh's original
/// frame stays recoverable and can be recorded in a dataset manifest.
struct MeshNormalization {
    Vector3 translation{ 0.0f, 0.0f, 0.0f }; ///< Subtracted from every vertex
    float scale = 1.0f;                      ///< Applied after the translation

    /// Transform a point expressed in the ORIGINAL frame.
    [[nodiscard]] Vector3 Apply(const Vector3& v) const noexcept;

    /// Inverse of `Apply`, for mapping a normalized point back.
    [[nodiscard]] Vector3 Invert(const Vector3& v) const noexcept;
};

/// Recenter \p mesh on its bounds centre and scale it so its bounding-sphere
/// radius is exactly 1. Modifies positions, triangles and bounds in place.
///
/// The bunny's radius is ~0.1247, so absolute epsilons and near planes tuned for
/// unit-scale scenes are ~8x off for it (design_intent.md section 3.1); this is
/// the alternative to scaling every tolerance. An empty mesh is left untouched
/// and yields the identity transform.
[[nodiscard]] MeshNormalization NormalizeToUnitSphere(MeshData& mesh);

// ---------------------------------------------------------------------------
// Scale-aware epsilons
// ---------------------------------------------------------------------------

// ScaleAwareEpsilons / MakeScaleAwareEpsilons live in the raylib-free
// nosp/render/ScaleAwareEpsilons.hpp (included above) so spatial code can use them.

// ---------------------------------------------------------------------------
// CPU triangle soup from a raylib Mesh
// ---------------------------------------------------------------------------

/// Extract a triangle soup from a raylib \p mesh, handling both indexed
/// (`mesh.indices != nullptr`) and non-indexed layouts. Reads vertex positions
/// only. Needs no OpenGL context and uploads nothing.
/// A mesh whose vertex count is not a whole number of triangles has its trailing
/// vertices ignored rather than read out of bounds.
[[nodiscard]] std::vector<spatial::Triangle> ExtractTriangles(const Mesh& mesh);

/// `ExtractTriangles` plus the same bounds/stats bookkeeping `ParseObjMesh`
/// produces, so a GPU-side mesh and a file both feed `MeshData` consumers.
[[nodiscard]] MeshData MeshDataFromRaylibMesh(const Mesh& mesh);

// ---------------------------------------------------------------------------
// RAII model ownership
// ---------------------------------------------------------------------------

/// Move-only owner of a raylib `Model`. Calls `UnloadModel` exactly once, and
/// only for a model it actually owns.
///
/// A default-constructed or released handle is inert: it unloads nothing, so
/// the "no window was ever created" path through a program stays safe.
class ModelHandle {
public:
    ModelHandle() noexcept = default;

    /// Take ownership of \p model. Pass `Model{}` to own nothing.
    explicit ModelHandle(Model model) noexcept;

    ~ModelHandle();

    ModelHandle(const ModelHandle&) = delete;
    ModelHandle& operator=(const ModelHandle&) = delete;
    ModelHandle(ModelHandle&& other) noexcept;
    ModelHandle& operator=(ModelHandle&& other) noexcept;

    /// True when this handle owns a model with at least one mesh.
    [[nodiscard]] bool Valid() const noexcept;

    /// True when this handle owns a model, even a zero-mesh one.
    [[nodiscard]] bool Owns() const noexcept { return owned_; }

    [[nodiscard]] const Model& Get() const noexcept { return model_; }
    [[nodiscard]] Model& Get() noexcept { return model_; }

    /// Relinquish ownership and return the raw model WITHOUT unloading it.
    [[nodiscard]] Model Release() noexcept;

    /// Unload now and become inert.
    void Reset() noexcept;

private:
    Model model_{};
    bool owned_ = false;
};

} // namespace nosp::render
