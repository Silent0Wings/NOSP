// App copy of winner 231's x231_onion.hpp (winning_ideas/231_splat_single_onion_cache/cpp/src, sha256 8c0350d15cb113ca...): only the include lines and the namespace differ.
// Used by the app features 231 and 232 (Feature232SplatCells.cpp). Do not edit the logic here: the record is the winner's file.
// x231_onion - idea 231: the onion cache (one five-part key, three layers, a write-back) and its miss models (plan_231
// sections 2.B and 3.4). Run-time parts are noexcept and do not allocate; loaders allocate and check every id.
#pragma once

#include "raylib.h"
#include "nosp/features/X231Cells.hpp"
#include "nosp/features/X231Net.hpp"
#include "nosp/features/X231Policy.hpp"

#include <cstddef>
#include <cstdint>
#include <string>
#include <vector>

namespace nosp::features::x231 {

inline constexpr int kOnionMagic = 2311, kMaxProbes = 18, kTableCapacity = 1024;
inline constexpr std::uint32_t kEmptyKey = 0xFFFFFFFFu;

/// Where a frame's answer came from: layer 0, layer 1, a write-back, a model on a miss, the layer 2 whole-scene entry,
/// or the plain baseline frame (Outside).
enum class Route : std::int8_t { None = -1, L0 = 0, L1 = 1, L2 = 2, Written = 3, Model = 4, Outside = 5 };

/// Per-frame facts of the onion decision: the route, the zone probes used, the model time in ns and the zone key.
struct OnionInfo {
    Route route = Route::None;
    int probes = 0;
    std::uint64_t modelNs = 0;
    std::uint32_t zkey = 0;
};

/// The onion file (onion.bin, plan 3.4): the zone entries, the layer 2 mask, the domain, the extra rungs and flags.
class OnionTable {
public:
    /// Reads and checks onion.bin for a scene of cellCount cells. With dropLayer1 the tag 1 entries are not inserted.
    [[nodiscard]] bool Load(const std::string& path, std::uint32_t cellCount, bool dropLayer1, std::string& err);
    /// Five-part zone key of a pose: azimuth, elevation, distance and the two look bins (look bins from the orbit frame).
    [[nodiscard]] std::uint32_t ZoneKey(const ViewPose& pose, const OrbitFrame& orbit) const noexcept;
    /// True when the zone key lies in the domain of the train views (and the look bins are the centre bin).
    [[nodiscard]] bool InDomain(std::uint32_t zkey) const noexcept;
    /// Slot of a zone key in the table, or -1 when the key has no entry.
    [[nodiscard]] int Find(std::uint32_t zkey) const noexcept;
    /// Stores a written entry (tag 3) for a missing key; refuses a full table, a bad rung or a key already present.
    [[nodiscard]] bool Store(std::uint32_t zkey, int rung, const std::uint64_t* mask) noexcept;
    /// Removes every written entry, back to the state after Load (untimed, called by the main loop).
    void ResetWritten() noexcept;
    /// Tag of a slot: 0 layer 0, 1 layer 1, 3 written at run time.
    [[nodiscard]] int Tag(int slot) const noexcept;
    /// Ladder rung of a slot.
    [[nodiscard]] int Rung(int slot) const noexcept;
    /// Mask of a slot (kMaskWords words).
    [[nodiscard]] const std::uint64_t* Mask(int slot) const noexcept;
    /// Layer 2 mask, the whole-scene entry (kMaskWords words).
    [[nodiscard]] const std::uint64_t* Layer2Mask() const noexcept;
    /// True when the tree models were flagged clean on the calibration views.
    [[nodiscard]] bool ModelOk() const noexcept;
    /// True when the network was flagged clean on the calibration views.
    [[nodiscard]] bool NetOk() const noexcept;
    /// True when layer 2 became "all cells" (the baseline frame) on the calibration views.
    [[nodiscard]] bool Layer2All() const noexcept;
    /// Number of probes per zone answer (3 x 3 x 2).
    [[nodiscard]] int Probes() const noexcept;
    /// Extra rungs: which 0 layer 0, 1 layer 1, 2 tree model, 3 network.
    [[nodiscard]] int Extra(int which) const noexcept;
    /// Ladder rung of a network level prediction (log10), with the file's net level margin, at least 0.
    [[nodiscard]] int RungOfNet(float levelPred) const noexcept;
    /// Network cell threshold: a cell is kept when its logit is at least this value.
    [[nodiscard]] float NetTau() const noexcept;
    /// Stop level of a rung (the rung is clamped into the ladder).
    [[nodiscard]] float Level(int rung) const noexcept;
    /// Occupied slots (loaded entries and written ones).
    [[nodiscard]] std::size_t Used() const noexcept;
    /// Bytes of the table arrays at full capacity.
    [[nodiscard]] std::size_t Bytes() const noexcept;

private:
    std::uint32_t cells_ = 0;
    int ladderN_ = 0, used_ = 0, writtenN_ = 0, modelOk_ = 0, netOk_ = 0, l2All_ = 0;
    int dom_[4] = {}, extra_[4] = {};
    float ladder_[kMaxLadder] = {};
    double ladderLog_[kMaxLadder] = {};
    float netTau_ = 0.0f, netLevelMargin_ = 0.0f;
    std::uint64_t l2_[kMaskWords] = {};

    std::vector<std::uint32_t> key_;
    std::vector<std::int32_t> tag_, rung_;
    std::vector<std::uint64_t> mask_;   // capacity x kMaskWords
    std::vector<std::uint16_t> written_;  // slots of the written entries, sized at load (no growth at run time)
};

/// Run-time state of the onion arms: the table, the tree models, the network and its output buffer.
struct OnionRuntime {
    OnionTable table;
    const Policy* model = nullptr;
    const Net* net = nullptr;
    std::vector<float> netOut;      // sized by the caller to net->Outputs() before the first frame
    std::uint64_t storeFull = 0;    // decisions that could not be stored because the table was full
};

/// Pose of probe p of a zone (3 x 3 x 2 probes: azimuth low/middle/high edge, elevation, distance low/high edge),
/// looking at the scene centre. The probe layout is fixed and checked at Load, so the table is not read here.
[[nodiscard]] ViewPose ProbePose(const OnionTable&, const OrbitFrame& orbit, std::uint32_t zkey, int probe) noexcept;

/// Zone answer of the tree models: the OR of the mask over the probes and the smallest predicted level (log10).
void ZoneTrees(const OnionRuntime& rt, const OrbitFrame& orbit, const Cells& cells, std::uint32_t zkey,
               std::uint64_t* mask, float& levelMin) noexcept;

/// Zone answer of the network: the cells whose logit reaches the threshold over the probes, and the smallest level.
void ZoneNet(OnionRuntime& rt, const OrbitFrame& orbit, std::uint32_t zkey, std::uint64_t* mask, float& levelMin) noexcept;

/// One frame's onion decision for an onion arm (plan 3.4 steps 1 to 4): sets out and info; forceRoute is for the
/// quality pass only (-1 none, 0 l0, 1 l1, 2 l2, 4 model).
void OnionDecide(ArmKind kind, OnionRuntime& rt, const Cells& cells, const OrbitFrame& orbit, const ::Camera3D& cam,
                 int forceRoute, Decision& out, OnionInfo& info) noexcept;

}  // namespace nosp::features::x231
