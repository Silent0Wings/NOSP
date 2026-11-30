// App copy of winner 231's x231_policy.hpp (winning_ideas/231_splat_single_onion_cache/cpp/src, sha256 e716627423f0a50c...): only the include lines and the namespace differ.
// Used by the app features 231 and 232 (Feature232SplatCells.cpp). Do not edit the logic here: the record is the winner's file.
// x231_policy - idea 231 (copy of idea 230's policy: splat cells and a per-view stop level on top of winner 220): the per-view decision.
// Run-time parts never allocate and are noexcept. Each view gets one Decision: which cells to keep (a stored mask from a
// zone cache, or a tree model on a miss, AND an exact box test against the view frustum) and the pixel stop level (a
// stored rung from the same cache, or a tree model on a miss). Policy file layout and the decision table: plan_230
// sections 2.3, 2.4 and 3.4 (the parent's plan; the four onion kinds are decided in x231_onion, not here).
// Loaders are the only code that allocates; they check every id before the first frame.
#pragma once

#include "nosp/math/Frustum.hpp"
#include "raylib.h"
#include "nosp/features/X231Cells.hpp"

#include <cstddef>
#include <cstdint>
#include <string>
#include <vector>

namespace nosp::features::x231 {

inline constexpr int kViewFeatures = 8, kCellFeatures = 5, kMaskInputs = 14, kMaxLadder = 8;

/// Orbit frame of the scene: look-at point, up vector, the horizontal basis e1, e2 and the demo distance.
struct OrbitFrame {
    double lookAt[3], up[3], e1[3], e2[3];
    double demoDist = 0.0;
};

/// Camera pose in the orbit frame and in the camera basis (f forward, r right, u up), all in double.
struct ViewPose {
    double azDeg, elDeg, distRatio, offAxisDeg;
    double fwd[3];
    double pos[3], r[3], u[3], f[3];
};

/// Pose of a camera for the orbit frame (plan 3.4: azimuth, elevation, distance ratio, off-axis angle, basis).
[[nodiscard]] ViewPose MakeViewPose(const OrbitFrame& orbit, const ::Camera3D& cam) noexcept;

/// The eight view inputs of the tree models: sin and cos of the azimuth, elevation / 90, ln distance ratio, forward
/// vector in the orbit frame, off-axis angle / 45.
void ViewFeatures(const ViewPose& pose, float out[kViewFeatures]) noexcept;

/// The five cell inputs of the gbt_cell mask model for one cell (centre in camera space, radius, distances).
void CellFeatures(const ViewPose& pose, const OrbitFrame& orbit, const Cells& cells, std::uint32_t cell,
                  float out[kCellFeatures]) noexcept;

/// Arms of the study: which decision rule a frame uses. The four onion kinds are decided by x231_onion (OnionDecide).
enum class ArmKind : std::uint8_t { Fixed, Frustum, Cells, Level, Both, BothModel, OracleBoth, Onion, OnionCold, OnionNet, NoLayers };

/// One frame's decision. keep: the cells to draw (valid when useCells); stopT: the pixel stop level; rung: the ladder rung
/// (-1 when no level is chosen); hit: 1 when the zone cache answered, 0 on a miss, -1 when no cache is used.
struct Decision {
    std::uint64_t keep[kMaskWords];
    bool useCells;
    float stopT;
    int rung;
    int hit;
    std::uint32_t cellsKept;
};

/// Oracle file: per judged view its own measured cell mask and its loosest rung (reported ceiling, never judged).
struct Oracle {
    std::vector<std::int64_t> viewId;   // ascending
    std::vector<std::int32_t> rung;
    std::vector<std::uint64_t> mask;    // kMaskWords per view

    /// Reads the oracle file (magic 2302). Returns false and sets err on a wrong magic, size or order.
    [[nodiscard]] bool Load(const std::string& path, std::string& err);
    /// Row index of a view id, or -1 when the view is not in the file.
    [[nodiscard]] int Find(long long id) const noexcept;
};

/// Policy file: zone cache, the two mask models (rf_union, gbt_cell), the level model and the calibrated parameters.
class Policy {
public:
    /// Reads and checks the policy file (magic 2301) for a scene of cellCount cells. Returns false and sets err on any
    /// wrong magic, version, count, size, child or feature id.
    [[nodiscard]] bool Load(const std::string& path, std::uint32_t cellCount, std::string& err);

    /// Cache key of a pose: azimuth bin | elevation bin << 8 | distance bin << 16 | view direction bin << 24.
    [[nodiscard]] std::uint32_t Key(const ViewPose& pose) const noexcept;
    /// Index of a key in the cache, or -1 when the zone has no entry.
    [[nodiscard]] int FindKey(std::uint32_t key) const noexcept;
    /// Mask model 0 (rf_union): OR of the leaf masks of the 16 trees, written to keep (64 words).
    void MaskRf(const float f[kViewFeatures], std::uint64_t* keep) const noexcept;
    /// Mask model 1 (gbt_cell): keeps a cell that has its inFrustum bit and a boosted score >= gbt_tau.
    void MaskGbt(const ViewPose& pose, const OrbitFrame& orbit, const Cells& cells, const float f[kViewFeatures],
                 const std::uint64_t* inFrustum, std::uint64_t* keep) const noexcept;
    /// The boosted score of one cell (the number MaskGbt compares with gbt_tau), by the same code.
    [[nodiscard]] float ScoreGbt(const ViewPose& pose, const OrbitFrame& orbit, const Cells& cells,
                                 const float f[kViewFeatures], std::uint32_t cell) const noexcept;
    /// Level model: mean (or sum) of the leaves of the level trees, in log10 of the stop level.
    [[nodiscard]] float LevelPred(const float f[kViewFeatures]) const noexcept;
    /// Largest ladder rung r with log10(ladder[r]) <= pred - level_margin, at least 0.
    [[nodiscard]] int RungOf(float pred) const noexcept;
    /// Stop level of a rung (the rung is clamped into the ladder).
    [[nodiscard]] float Level(int rung) const noexcept;

    /// Cell count the file was written for.
    [[nodiscard]] std::uint32_t CellCount() const noexcept;
    /// Mask model in use: 0 rf_union, 1 gbt_cell.
    [[nodiscard]] int MaskModel() const noexcept;
    /// Rungs the both arms step down from the level model's rung.
    [[nodiscard]] int BothExtraRungs() const noexcept;
    /// Rung stored for a cache entry.
    [[nodiscard]] int CacheRung(int entry) const noexcept;
    /// Mask of a cache entry (kMaskWords words).
    [[nodiscard]] const std::uint64_t* CacheMask(int entry) const noexcept;

private:
    std::uint32_t cells_ = 0;
    int ladderN_ = 0, cacheN_ = 0, maskModel_ = 0, bothExtra_ = 0, lvlMode_ = 0;
    int azBins_ = 0;
    float azStep_ = 0.0f, elStep_ = 0.0f, distLogStep_ = 0.0f, offAxisDeg_ = 0.0f, levelMargin_ = 0.0f, gbtTau_ = 0.0f;
    float ladder_[kMaxLadder] = {};
    double ladderLog_[kMaxLadder] = {};

    std::vector<std::uint32_t> key_;
    std::vector<std::int32_t> cacheRung_;
    std::vector<std::uint64_t> cacheMask_;

    std::vector<std::int32_t> rfRoots_, rfFeature_, rfLeft_, rfRight_, rfLeafRow_;
    std::vector<float> rfThr_;
    std::vector<std::uint64_t> rfLeafMask_;

    std::vector<std::int32_t> gbtRoots_, gbtFeature_, gbtLeft_, gbtRight_;
    std::vector<float> gbtThr_, gbtValue_, prior_;

    std::vector<std::int32_t> lvlRoots_, lvlFeature_, lvlLeft_, lvlRight_;
    std::vector<float> lvlThr_, lvlValue_;
};

/// Bit mask of the cells of a frustum: a cell is set when the frustum meets its 3-sigma box (exact box test).
void FrustumCells(const nosp::math::Frustum& fr, const Cells& cells, std::uint64_t* keep) noexcept;

/// The decision of one frame for an arm (plan 3.4). Missing pointers fall back to the fixed stop level (no cells).
void Decide(ArmKind kind, float fixedStop, const Policy* policy, const Oracle* oracle, const Cells* cells,
            const OrbitFrame* orbit, const nosp::math::Frustum& fr, const ::Camera3D& cam, long long viewId,
            Decision& out) noexcept;

}  // namespace nosp::features::x231
