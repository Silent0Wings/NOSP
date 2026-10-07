#pragma once

// MeshAssetModel -- the window-free half of example E01 (`nosp_ex_mesh_asset`).
//
// Pipeline piece: the MESH LOAD stage. The model runs the real MeshAsset code
// path -- it reads the resolved file, hashes it, parses it with ParseObjMesh and
// takes the AABB / bounding sphere from the parsed MeshData -- and exposes the
// five stages of that load as delay-stepped states, so the user watches one
// stage at a time and `--verify` checks the same numbers headlessly.
//
// The five stages (level 0, one step each):
//   Read           -> file path, byte count, SHA-256 of the file bytes
//   Parse          -> OBJ record counts (vertices, faces, rejected faces)
//   Triangles      -> the triangle soup the parser emitted
//   Bounds         -> the AABB of the parsed triangles
//   BoundingSphere -> the sphere (bounds centre, bounds radius)
//
// Level 1 is the whole load in a single step, so the player's `[` / `]` level
// switch has a coarse counterpart. `CanonicalIndexOf` maps both levels onto the
// stage index, so switching levels keeps the same stage under the cursor.
//
// NOTHING here is synthetic: the geometry comes from the shell-resolved mesh
// (`MeshAsset::LoadBunnyMesh` / an explicit `--mesh`), which is cross-checked
// against an independent staged re-read + re-parse of the same file.

#include "nosp/render/MeshAsset.hpp"
#include "nosp/render/example/ExampleShell.hpp"  // IExampleHost
#include "nosp/render/example/StepModel.hpp"

#include <cstddef>
#include <cstdint>
#include <ostream>
#include <span>
#include <string>
#include <string_view>
#include <vector>

namespace nosp::render::example {

class MeshAssetModel final : public IStepModel, public IExampleHost {
public:
    // -----------------------------------------------------------------------
    // Step levels
    // -----------------------------------------------------------------------

    /// Level 0: one step per loader stage (the level `--verify` walks).
    static constexpr std::uint32_t kLevelPerStage = 0;
    /// Level 1: the whole load in one step.
    static constexpr std::uint32_t kLevelWholeLoad = 1;
    static constexpr std::uint32_t kLevelCount = 2;

    /// The five stages of the mesh load, in pipeline order.
    enum class Stage : std::uint32_t {
        Read = 0,
        Parse = 1,
        Triangles = 2,
        Bounds = 3,
        BoundingSphere = 4,
    };

    static constexpr std::size_t kStageCount = 5;

    [[nodiscard]] static std::string_view StageName(Stage stage) noexcept;

    // -----------------------------------------------------------------------
    // IExampleHost (called once by ExampleShell before any window exists)
    // -----------------------------------------------------------------------

    bool SetMesh(nosp::render::MeshData&& mesh, std::string_view resolvedPath) override;
    void SetSeed(std::uint64_t seed) override;

    // -----------------------------------------------------------------------
    // IStepModel
    // -----------------------------------------------------------------------

    [[nodiscard]] std::size_t StepCount(std::uint32_t level) const override;
    [[nodiscard]] std::uint32_t LevelCount() const override { return kLevelCount; }
    [[nodiscard]] std::string_view LevelName(std::uint32_t level) const override;

    void Reset() override;
    void Apply(std::uint32_t level, std::size_t k) override;
    [[nodiscard]] bool Rewindable() const noexcept override { return true; }

    void Narrate(NarrationSink& out) const override;
    void RegisterInvariants(InvariantRegistry& reg) override;
    void WriteSnapshotJson(std::ostream& os) const override;
    [[nodiscard]] StepInfo Describe(std::uint32_t level, std::size_t k) const override;

    /// The underlying object of step `k` is the stage index, at every level.
    [[nodiscard]] std::int64_t CanonicalIndexOf(std::uint32_t level,
                                                std::size_t k) const noexcept override;

    // -----------------------------------------------------------------------
    // Accessors used by the view and by the unit test
    // -----------------------------------------------------------------------

    [[nodiscard]] Stage CurrentStage() const noexcept { return stage_; }
    [[nodiscard]] std::uint32_t CurrentLevel() const noexcept { return level_; }
    [[nodiscard]] std::size_t CurrentStep() const noexcept { return step_; }

    [[nodiscard]] const std::string& FilePath() const noexcept { return filePath_; }
    [[nodiscard]] const std::string& Sha256Hex() const noexcept { return sha256Hex_; }
    [[nodiscard]] bool Sha256MatchesPin() const noexcept { return sha256MatchesPin_; }
    /// True when the resolved asset is the canonical bunny (basename match).
    [[nodiscard]] bool CanonicalBunny() const noexcept { return canonicalBunny_; }

    [[nodiscard]] std::size_t FileByteCount() const noexcept { return fileByteCount_; }
    [[nodiscard]] std::size_t VertexRecords() const noexcept { return vertexRecords_; }
    [[nodiscard]] std::size_t FaceRecords() const noexcept { return faceRecords_; }
    [[nodiscard]] std::size_t RejectedFaces() const noexcept { return rejectedFaces_; }
    [[nodiscard]] std::size_t FanTriangulatedFaces() const noexcept {
        return fanTriangulatedFaces_;
    }
    [[nodiscard]] std::size_t VertexCount() const noexcept { return mesh_.VertexCount(); }
    [[nodiscard]] std::size_t TriangleCount() const noexcept { return mesh_.TriangleCount(); }

    [[nodiscard]] const BoundingBox& Bounds() const noexcept { return bounds_; }
    [[nodiscard]] Vector3 SphereCenter() const noexcept { return sphereCenter_; }
    [[nodiscard]] float SphereRadius() const noexcept { return sphereRadius_; }

    /// The parsed triangle soup (real geometry only; empty before `SetMesh`).
    [[nodiscard]] std::span<const nosp::spatial::Triangle> Triangles() const noexcept {
        return mesh_.triangles;
    }

    /// True when the staged re-read + re-parse of the file agreed with the mesh
    /// the shell loaded.
    [[nodiscard]] bool StagedMatchesShell() const noexcept { return stagedMatchesShell_; }

private:
    /// Run the real staged load once (idempotent): read bytes -> SHA-256 ->
    /// ParseObjMesh -> triangles -> AABB -> bounding sphere.
    void EnsureLoaded();

    [[nodiscard]] bool StageRevealed(Stage stage) const noexcept {
        return static_cast<std::uint32_t>(stage_) >= static_cast<std::uint32_t>(stage);
    }

    /// The stage a `(level, k)` step reveals.
    [[nodiscard]] Stage StageOfStep(std::uint32_t level, std::size_t k) const noexcept;

    nosp::render::MeshData mesh_{};
    std::string filePath_{};
    std::string sha256Hex_{};
    std::uint64_t seed_ = 0;

    std::size_t fileByteCount_ = 0;
    std::size_t vertexRecords_ = 0;
    std::size_t faceRecords_ = 0;
    std::size_t rejectedFaces_ = 0;
    std::size_t fanTriangulatedFaces_ = 0;
    std::size_t malformedVertices_ = 0;

    BoundingBox bounds_{};
    Vector3 sphereCenter_{};
    float sphereRadius_ = 0.0f;

    /// Independent re-parse of the same file (production ParseObjMesh), compared
    /// against the shell-provided mesh by the "staged load == shell load"
    /// invariant.
    nosp::render::MeshData stagedMesh_{};
    std::size_t stagedTriangleCount_ = 0;
    std::size_t stagedVertexCount_ = 0;
    BoundingBox stagedBounds_{};

    bool loaded_ = false;
    bool sha256Computed_ = false;
    bool sha256MatchesPin_ = false;
    bool canonicalBunny_ = false;
    bool stagedMatchesShell_ = false;

    std::uint32_t level_ = kLevelPerStage;
    std::size_t step_ = 0;
    Stage stage_ = Stage::Read;
};

} // namespace nosp::render::example
