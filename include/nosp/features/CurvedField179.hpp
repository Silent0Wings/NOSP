// Idea 183 (idea 179's curved occlusion field on large meshes) as a runnable part of the scene features
// (plan_app_ports_180_183_205_212.md, section 2, "183"). Winners, read only: winning_ideas/183_curved_occlusion_statues
// (its recorded inputs under full/06_train, full/03_tool/views and its timed stats under full/timing) and idea 179's tool
// (playground/179_curved_occlusion_large_meshes/cpp). Two arms of the winner are here: `field` (the gated arm) and
// `stored_mask_wide` (the stored mask widened to the field's wrong pixels), beside the whole-mesh draw.
//
// A mesh is cut into units (clusters of 64 triangles, the engine's TriangleClusterSet). For the camera's eye:
//   Field:       the zone cache (winner 160's ball, 2 degrees, 2 shells per octave). Outside it: the atlas blends the 3
//                nearest anchor views, the closed-form coefficients go to the GPU as a uniform array, and one compute
//                pass writes one indirect command per unit (its index count when the unit is drawn, 0 when skipped).
//   WidenedMask: the same zone cache; outside it: the nearest row of the widened stored mask, a bit per unit, and one
//                compute pass that copies those bits into the commands.
//   Fallbacks (counted, the whole mesh is drawn): no usable file, a camera outside the trained distance shells (Field).
// The decisions equal the winner's for the same camera (tests/features/same_answers_183.cpp checks them against the
// winner's recorded stats). Only the atlas (kind 0) and the widened mask are read.
#pragma once

#include "nosp/Core.hpp"
#include "nosp/features/SceneFeature.hpp" // ProgressFn

#include <cstddef>
#include <cstdint>
#include <memory>
#include <string>
#include <utility>
#include <vector>

namespace nosp::features {

/// The arms of the port. Whole: the whole mesh, one draw. Field: idea 179's curved field. WidenedMask: the stored mask
/// widened to the field's wrong pixels (idea 183's stored_mask_wide).
enum class CurvedArm183 : std::uint8_t { Whole = 0, Field = 1, WidenedMask = 2 };

/// The held-out views of the winner's timed run: 64 frames per view, the view turned about its up axis out to 4 degrees and back.
inline constexpr int kCurvedPathFrames183 = 64;
inline constexpr float kCurvedPathAmpDeg183 = 4.0f;

/// The recorded inputs of one mesh, repo-relative to the idea's recorded folder (winning_ideas/_output/183_.../full/) except
/// the mesh, which is read from its own path. Missing mesh or views: Load fails. Missing atlas or mask: that arm draws the
/// whole mesh, counted (its reason is in WhyNot).
struct CurvedInputs183 {
    std::string name;     ///< "dragon_res1"
    std::string meshRel;  ///< repo-relative OBJ (the winner's own input)
    std::string atlasRel; ///< "06_train/<mesh>/seed1337/atlas.x179f.bin" (idea 179's model, seed 1337)
    std::string maskRel;  ///< "06_train/<mesh>/seed1337/mask_wide_k<k>.x183m.bin" (the widened stored mask, seed 1337)
    std::string viewsRel; ///< "03_tool/views/<mesh>_held.csv" (the held-out poses of the timed run)
    int widenedK = 0;     ///< k of the widened mask (its nearest stored views); recorded masks only
    /// Session only: "06_train/<mesh>/seed1337/equal.json". When set, maskRel is the session's plain stored mask and it is
    /// widened at load to the k that this file holds (widened_k); empty for the recorded, already widened mask.
    std::string equalRel;
    /// Idea 222: the repo-relative sine network file (X218SIN2). When set, the Field arm scores the units with that network
    /// and the atlas is not read; empty (the default): the atlas, as before.
    std::string sineRel;
    /// The idea whose files the relative names above belong to: "183" (the default, as before), or "222" for a 222 session
    /// (dataroot::ResolveIdeaPath reads the session folder while a session of that idea is active).
    std::string idea = "183";
};

/// The two recorded meshes of idea 183 (dragon_res1 and armadillo), in menu order.
[[nodiscard]] std::vector<CurvedInputs183> CurvedRecordedInputs183();

/// One held-out view: the pose of the winner's poses file.
struct HeldView183 {
    Vector3 eye{};
    Vector3 target{};
    Vector3 up{};
    float fovy = 45.0f;
};

/// The camera of frame \p frame (0..63) of a held view's path: the eye turned about the view's up axis through its target
/// (the winner's MakePath and PathOffsetDeg), the target, up and fovy as the pose.
[[nodiscard]] Camera3D CurvedPathCamera183(const HeldView183& view, int frame) noexcept;

/// What one draw needs: the view-projection (raylib layout), the eye (the shading light) and the tint of the mesh.
struct CurvedDraw183 {
    Matrix viewProj{};
    Vector3 eye{};
    float tint[3] = { 1.0f, 1.0f, 1.0f };
};

/// Counts of one frame: units drawn (index count above 0) and their triangles (read back a few frames late).
struct CurvedCounts183 {
    std::uint64_t units = 0;
    std::uint64_t triangles = 0;
};

/// One mesh of idea 183 with its two arms. Needs a window and render::gl::Load.
class CurvedField179 {
public:
    CurvedField179();
    ~CurvedField179();
    CurvedField179(const CurvedField179&) = delete;
    CurvedField179& operator=(const CurvedField179&) = delete;

    /// Reads the mesh (clusters, units, the views) and the two files; uploads the GPU buffers and compiles the passes.
    /// False with \p error when the mesh or the views are missing or wrong.
    [[nodiscard]] bool Load(const CurvedInputs183& inputs, std::string& error, const ProgressFn& progress);
    void Unload();
    [[nodiscard]] bool Loaded() const noexcept;

    /// Whether an arm runs (Whole always does). Field and WidenedMask need their file; WhyNot names what is missing.
    [[nodiscard]] bool Usable(CurvedArm183 arm) const noexcept;
    [[nodiscard]] const std::string& WhyNot(CurvedArm183 arm) const noexcept;
    /// The k the widened mask runs with (its nearest stored views); 0 when the mask is the plain one or not usable.
    [[nodiscard]] int WidenedK() const noexcept;

    [[nodiscard]] const std::string& Name() const noexcept;
    [[nodiscard]] std::uint32_t Units() const noexcept;
    [[nodiscard]] std::uint64_t Triangles() const noexcept;
    [[nodiscard]] const std::vector<HeldView183>& Views() const noexcept;

    /// Counts of the arm since its last ResetZone: frames decided, rescorings (a miss ran the pass), fallbacks (the
    /// whole mesh was drawn because the file or the shells did not allow the arm).
    [[nodiscard]] std::uint64_t Frames(CurvedArm183 arm) const noexcept;
    [[nodiscard]] std::uint64_t Rescorings(CurvedArm183 arm) const noexcept;
    [[nodiscard]] std::uint64_t Fallbacks(CurvedArm183 arm) const noexcept;
    /// Empties the arm's zone cache and counts (the winner's start of a path).
    void ResetZone(CurvedArm183 arm) noexcept;
    /// Starts the lagged count read again (no record, no cached read, no frame count): the next frames read zeros until
    /// their own counts are in, so a switch of mesh or arm never shows the previous state's counts.
    void ResetCounts() noexcept;

    /// CPU part of a frame: the zone test and, on a miss, the blend and the coefficients (Field) or the mask row
    /// (WidenedMask). Sets what DrawArm and CopyCounts use.
    void Decide(CurvedArm183 arm, Vector3 eye);
    /// GPU part: the scoring pass when the frame rescored, then the arm's indirect draw (the whole mesh on a fallback).
    void DrawArm(CurvedArm183 arm, const CurvedDraw183& view);
    /// The whole mesh, one indirect command (the baseline).
    void DrawWhole(const CurvedDraw183& view);
    /// Frame bookkeeping (call after the timed span). The scoring pass sums the counts on the GPU; this records them only
    /// when the drawn list changed (a rescoring, a fallback frame, an arm switch): a 2-word copy, no read-back.
    void CopyCounts(CurvedArm183 arm);
    /// The counts of the frame three submits back (the GPU has finished it), from the newest record at or before it. A
    /// read-back happens only when that record is new; no read waits for the frame in progress.
    [[nodiscard]] CurvedCounts183 ReadBackLagged();
    /// The counts of the arm's current list, read now (waits for the GPU; for checks only).
    [[nodiscard]] CurvedCounts183 ReadBackExact(CurvedArm183 arm);
    /// True when the last Decide fell back to the whole mesh.
    [[nodiscard]] bool LastFallback() const noexcept;

    /// Bytes this feature keeps beyond the scene (tables, masks, command and ring buffers, CPU copies).
    [[nodiscard]] std::size_t ExtraBytes() const noexcept;

private:
    struct Impl;
    std::unique_ptr<Impl> impl_;
};

namespace detail {

/// A mask file as the port reads it (exposed for tests/features/same_answers_183.cpp): K stored views, U units, words per
/// row, the rig's centre and radius, the rho weight, K x 3 anchors and K x words bits (row k, bit u = draw unit u).
struct MaskFile183 {
    std::uint32_t k = 0, units = 0, words = 0;
    Vector3 centre{};
    float radius = 1.0f, rhoWeight = 0.0f;
    std::vector<float> anchors;
    std::vector<std::uint32_t> bits;
};

/// The port's mask reader (the "X179MSK1" magic, the CRC, the sizes). Throws std::runtime_error with the reason.
[[nodiscard]] MaskFile183 ReadMaskFile183(const std::string& path, const std::string& name);

/// The port's widening at load (WidenRows): each row becomes the union of the rows of its k nearest stored views.
void WidenMaskFile183(MaskFile183& mask, std::uint32_t k);

/// Every stored view ranked for row \p row by the widening's distance, nearest first, ties to the lower index (the view
/// itself included). The first k entries are the views WidenMaskFile183 with k unites into that row.
[[nodiscard]] std::vector<std::pair<double, std::uint32_t>> RankedNeighbours183(const MaskFile183& mask, std::uint32_t row);

} // namespace detail

} // namespace nosp::features
