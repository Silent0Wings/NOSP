#include "nosp/neural/StructureSwitchController.hpp"

#include "nosp/math/Crc32.hpp"
#include "nosp/spatial/GradientRecordsV2.hpp"

#include <algorithm>
#include <cmath>
#include <cstring>
#include <fstream>
#include <limits>
#include <stdexcept>

namespace nosp::neural {

namespace {

/// Unit vector of (p - c); false for a non-finite or zero-length direction.
bool DirectionFrom(Vector3 c, Vector3 p, Vector3& out) noexcept {
    const float dx = p.x - c.x;
    const float dy = p.y - c.y;
    const float dz = p.z - c.z;
    const float len2 = dx * dx + dy * dy + dz * dz;
    if (!std::isfinite(len2) || len2 <= 1e-20f) return false;
    const float inv = 1.0f / std::sqrt(len2);
    out = Vector3{ dx * inv, dy * inv, dz * inv };
    return true;
}

/// p(a) - p(b) of a softmax over the finite scores of one cell.
float SoftmaxMargin(std::span<const float> scores, std::size_t a, std::size_t b) noexcept {
    float maxScore = -std::numeric_limits<float>::infinity();
    for (const float s : scores) {
        if (std::isfinite(s) && s > maxScore) maxScore = s;
    }
    if (!std::isfinite(maxScore)) return 0.0f;
    double denom = 0.0;
    for (const float s : scores) {
        if (std::isfinite(s)) denom += std::exp(static_cast<double>(s - maxScore));
    }
    auto prob = [&](std::size_t i) {
        return std::isfinite(scores[i])
                   ? std::exp(static_cast<double>(scores[i] - maxScore)) / denom
                   : 0.0;
    };
    return static_cast<float>(prob(a) - prob(b));
}

// records.bin layout of src/tools/PartitionerGradientMain.cpp, mirrored here
// (that file is an executable, so its structs cannot be included). The size
// asserts catch a drift in the mirror, not in the writer: if the writer
// changes, bump the magic there and update this loader.
constexpr std::size_t kMaxSlots = 16;
constexpr std::size_t kMaxLevels = 8;
constexpr char kMagic[8] = { 'N', 'S', 'P', 'G', 'R', 'D', '0', '1' };

#pragma pack(push, 1)
struct RecordHeaderDisk {
    char magic[8];
    std::uint32_t version, variant, cellCount, slotCount, poseCount, levelCount;
    std::uint32_t directions, rays, lookOffsetCount, lookAzimuths;
    double ct, ci, cn, co;
    std::uint64_t meshHash;
    float radiusScales[kMaxLevels];
    char slotLabels[kMaxSlots][48];
    std::uint16_t slotEntrantIds[kMaxSlots];
    std::uint16_t pad;
};
struct PoseRecordDisk {
    float posX, posY, posZ;
    float targetX, targetY, targetZ;
    float distance;
    std::uint8_t depthLevel;
    std::uint8_t lookOffsetIdx;
    std::uint16_t lookAzimuthIdx;
    std::uint32_t poseId;
};
struct CellCountsDisk {
    std::uint64_t a, b, c, d;
};
struct CellLabelDisk {
    std::uint16_t winner;
    std::uint32_t tieMask;
    float marginPct;
    double oracleCost;
};
#pragma pack(pop)
static_assert(sizeof(RecordHeaderDisk) == 922, "records.bin header mirror drifted");
static_assert(sizeof(PoseRecordDisk) == 36, "records.bin pose mirror drifted");
static_assert(sizeof(CellCountsDisk) == 32, "records.bin counts mirror drifted");
static_assert(sizeof(CellLabelDisk) == 18, "records.bin label mirror drifted");

} // namespace

// ---------------------------------------------------------------------------
// LabelTable
// ---------------------------------------------------------------------------

LabelTable::LabelTable(std::uint32_t cellCount, std::uint32_t slotCount, std::uint32_t levelCount,
                       Vector3 center)
    : cellCount_(cellCount), slotCount_(slotCount), levelCount_(levelCount), center_(center) {
    if (cellCount == 0 || slotCount == 0 || levelCount == 0) {
        throw std::invalid_argument("LabelTable: cell, slot and level counts must be non-zero");
    }
    if (slotCount > 0xFFFFu || levelCount > 0xFFu) {
        throw std::invalid_argument("LabelTable: slot count exceeds uint16 or level count exceeds uint8");
    }
}

void LabelTable::AddPose(std::uint8_t depthLevel, Vector3 cameraPosition,
                         std::span<const std::uint16_t> winners) {
    if (depthLevel >= levelCount_) {
        throw std::invalid_argument("LabelTable::AddPose: depth level out of range");
    }
    if (winners.size() != cellCount_) {
        throw std::invalid_argument("LabelTable::AddPose: winner count differs from the cell count");
    }
    for (const std::uint16_t w : winners) {
        if (w >= slotCount_) {
            throw std::invalid_argument("LabelTable::AddPose: unknown slot " + std::to_string(w) +
                                        " (slot count " + std::to_string(slotCount_) + ")");
        }
    }
    Vector3 dir{};
    if (!DirectionFrom(center_, cameraPosition, dir)) {
        throw std::invalid_argument("LabelTable::AddPose: camera position is non-finite or at the centre");
    }
    levels_.push_back(depthLevel);
    directions_.push_back(dir);
    winners_.insert(winners_.end(), winners.begin(), winners.end());
}

bool LoadLabelTableFromRecords(const std::filesystem::path& recordsFile,
                               spatial::GradientWorkload workload,
                               LabelTable& out, std::string& error) {
    RecordsInfo info;
    return LoadLabelTableFromRecords(recordsFile, workload, out, info, error);
}

bool LoadLabelTableFromRecords(const std::filesystem::path& recordsFile,
                               spatial::GradientWorkload workload,
                               LabelTable& out, RecordsInfo& infoOut, std::string& error) {
    std::ifstream in(recordsFile, std::ios::binary);
    if (!in) {
        error = "cannot open " + recordsFile.string();
        return false;
    }
    in.seekg(0, std::ios::end);
    const std::streamoff size = in.tellg();
    in.seekg(0);
    if (size < static_cast<std::streamoff>(sizeof(RecordHeaderDisk) + sizeof(std::uint32_t))) {
        error = recordsFile.string() + " is too small to be a record stream";
        return false;
    }
    std::vector<unsigned char> bytes(static_cast<std::size_t>(size));
    in.read(reinterpret_cast<char*>(bytes.data()), size);
    if (!in) {
        error = "short read on " + recordsFile.string();
        return false;
    }

    std::uint32_t stored = 0;
    std::memcpy(&stored, bytes.data() + bytes.size() - sizeof(stored), sizeof(stored));
    if (math::Crc32(bytes.data(), bytes.size() - sizeof(stored)) != stored) {
        error = recordsFile.string() + ": CRC32 mismatch (truncated or edited)";
        return false;
    }
    RecordHeaderDisk header{};
    std::memcpy(&header, bytes.data(), sizeof(header));
    if (std::memcmp(header.magic, kMagic, sizeof(kMagic)) != 0) {
        error = recordsFile.string() + ": bad magic";
        return false;
    }
    if (header.version != 1 && header.version != spatial::records::kVersionPairs) {
        error = recordsFile.string() + ": unsupported records version " + std::to_string(header.version);
        return false;
    }
    // Version 2 (pair slots, see GradientRecordsV2.hpp): a larger header and two
    // extra u8 tables per pose. The first 120 header bytes are shared with v1.
    const bool pairs = (header.version == spatial::records::kVersionPairs);
    spatial::records::RecordHeaderV2 h2{};
    std::size_t headerBytes = sizeof(RecordHeaderDisk);
    std::size_t entrantCount = 0;
    if (pairs) {
        headerBytes = sizeof(spatial::records::RecordHeaderV2);
        if (bytes.size() < headerBytes + sizeof(stored)) {
            error = recordsFile.string() + " is too small to be a v2 record stream";
            return false;
        }
        std::memcpy(&h2, bytes.data(), sizeof(h2));
        entrantCount = h2.entrantCount;
        if (entrantCount == 0 || entrantCount > spatial::records::kMaxEntrants) {
            error = recordsFile.string() + ": v2 entrant count is zero or exceeds the layout limits";
            return false;
        }
    }
    const std::size_t slotLimit = pairs ? spatial::records::kMaxPairSlots : kMaxSlots;
    if (header.cellCount == 0 || header.slotCount == 0 || header.levelCount == 0 ||
        header.slotCount > slotLimit || header.levelCount > kMaxLevels) {
        error = recordsFile.string() + ": header counts are zero or exceed the layout limits";
        return false;
    }
    const std::size_t perPose = sizeof(PoseRecordDisk) +
                                static_cast<std::size_t>(header.cellCount) * header.slotCount * sizeof(CellCountsDisk) +
                                static_cast<std::size_t>(header.cellCount) * sizeof(CellCountsDisk) +
                                2u * static_cast<std::size_t>(header.cellCount) * sizeof(CellLabelDisk) +
                                (pairs ? 2u * static_cast<std::size_t>(header.cellCount) * entrantCount : 0u);
    const std::size_t payload = bytes.size() - sizeof(stored) - headerBytes;
    // Compare by division: `perPose * poseCount` can wrap for a crafted header
    // (cellCount near 2^32) and land on `payload`, which the memcpy below trusts.
    if (perPose == 0 || payload % perPose != 0 || payload / perPose != header.poseCount) {
        error = recordsFile.string() + ": payload size does not match poseCount x per-pose size";
        return false;
    }

    // Pass 1: rig centre = mean look target. Pass 2: rows.
    const unsigned char* base = bytes.data() + headerBytes;
    Vector3 center{ 0.0f, 0.0f, 0.0f };
    for (std::uint32_t p = 0; p < header.poseCount; ++p) {
        PoseRecordDisk pose{};
        std::memcpy(&pose, base + perPose * p, sizeof(pose));
        center.x += pose.targetX;
        center.y += pose.targetY;
        center.z += pose.targetZ;
    }
    if (header.poseCount > 0) {
        const float inv = 1.0f / static_cast<float>(header.poseCount);
        center = Vector3{ center.x * inv, center.y * inv, center.z * inv };
    }

    try {
        LabelTable table(header.cellCount, header.slotCount, header.levelCount, center);
        std::vector<std::uint16_t> winners(header.cellCount);
        const std::size_t labelsOffset =
            sizeof(PoseRecordDisk) +
            (static_cast<std::size_t>(header.cellCount) * header.slotCount + header.cellCount) * sizeof(CellCountsDisk);
        const std::size_t workloadOffset =
            (workload == spatial::GradientWorkload::RayTraversal ? 0u : header.cellCount * sizeof(CellLabelDisk));
        std::vector<std::uint8_t> bestRungs;
        const std::size_t bestOffset = labelsOffset + 2u * static_cast<std::size_t>(header.cellCount) * sizeof(CellLabelDisk) +
            (workload == spatial::GradientWorkload::RayTraversal ? 0u : header.cellCount * entrantCount);
        for (std::uint32_t p = 0; p < header.poseCount; ++p) {
            const unsigned char* rec = base + perPose * p;
            PoseRecordDisk pose{};
            std::memcpy(&pose, rec, sizeof(pose));
            for (std::uint32_t c = 0; c < header.cellCount; ++c) {
                CellLabelDisk label{};
                std::memcpy(&label, rec + labelsOffset + workloadOffset + c * sizeof(CellLabelDisk), sizeof(label));
                winners[c] = label.winner;
            }
            if (pairs) {
                const std::size_t n = static_cast<std::size_t>(header.cellCount) * entrantCount;
                bestRungs.insert(bestRungs.end(), rec + bestOffset, rec + bestOffset + n);
            }
            table.AddPose(pose.depthLevel, Vector3{ pose.posX, pose.posY, pose.posZ }, winners);
        }
        RecordsInfo info;
        info.version = header.version;
        info.variant = header.variant;
        info.cellCount = header.cellCount;
        info.slotCount = header.slotCount;
        info.poseCount = header.poseCount;
        info.levelCount = header.levelCount;
        info.ct = header.ct;
        info.ci = header.ci;
        info.cn = header.cn;
        info.co = header.co;
        info.meshHash = header.meshHash;
        for (std::uint32_t l = 0; l < header.levelCount; ++l) info.radiusScales.push_back(header.radiusScales[l]);
        if (pairs) {
            // Same cross-checks as the Python reader: every pair slot names an
            // entrant of the ladder table and a rung inside that entrant's ladder.
            for (std::uint32_t s = 0; s < header.slotCount; ++s) {
                std::size_t e = 0;
                while (e < entrantCount && h2.entrantIds[e] != h2.slotEntrantIds[s]) ++e;
                if (e == entrantCount) {
                    error = recordsFile.string() + ": pair slot " + std::to_string(s) + " names an entrant outside the ladder table";
                    return false;
                }
                if (h2.slotRung[s] >= h2.entrantRungCount[e]) {
                    error = recordsFile.string() + ": pair slot " + std::to_string(s) + " has a rung outside its ladder";
                    return false;
                }
            }
        }
        for (std::uint32_t s = 0; s < header.slotCount; ++s) {
            const char* label = pairs ? h2.slotLabels[s] : header.slotLabels[s];
            const std::size_t cap = pairs ? sizeof(h2.slotLabels[s]) : sizeof(header.slotLabels[s]);
            std::size_t len = 0;
            while (len < cap && label[len] != '\0') ++len;
            info.slotLabels.emplace_back(label, len);
            info.slotEntrantIds.push_back(pairs ? h2.slotEntrantIds[s] : header.slotEntrantIds[s]);
            info.slotRungs.push_back(pairs ? h2.slotRung[s] : std::uint16_t{ 0 });
            info.slotRequested.push_back(pairs ? h2.slotRequested[s] : std::uint16_t{ 0 });
            info.slotEffectiveDepth.push_back(pairs ? h2.slotEffectiveDepth[s] : std::uint16_t{ 0 });
            info.slotIsDefaultRung.push_back(
                pairs ? static_cast<std::uint8_t>((h2.slotFlags[s] & spatial::records::kSlotFlagDefaultRung) != 0)
                      : std::uint8_t{ 1 });
            info.slotMemoryBytes.push_back(pairs ? h2.slotMemoryBytes[s] : std::uint64_t{ 0 });
        }
        if (pairs) {
            for (std::size_t e = 0; e < entrantCount; ++e) {
                info.entrantIds.push_back(h2.entrantIds[e]);
                info.entrantDefaultRung.push_back(h2.entrantDefaultRung[e]);
                info.entrantRungCount.push_back(h2.entrantRungCount[e]);
            }
            info.bestRungPerEntrant = std::move(bestRungs);
        }
        out = std::move(table);
        infoOut = std::move(info);
    } catch (const std::invalid_argument& e) {
        error = recordsFile.string() + ": " + e.what();
        return false;
    }
    return true;
}

// ---------------------------------------------------------------------------
// LookupStructurePredictor
// ---------------------------------------------------------------------------

LookupStructurePredictor::LookupStructurePredictor(const LabelTable& table)
    : cellCount_(table.CellCount()), slotCount_(table.SlotCount()), center_(table.Center()) {
    if (table.PoseCount() == 0) {
        throw std::invalid_argument("LookupStructurePredictor: label table is empty");
    }
    const std::size_t rows = table.PoseCount();
    const auto levels = table.Levels();
    levelBegin_.assign(table.LevelCount() + 1u, 0u);
    for (const std::uint8_t l : levels) ++levelBegin_[l + 1u];
    for (std::size_t l = 0; l < table.LevelCount(); ++l) levelBegin_[l + 1] += levelBegin_[l];

    directions_.resize(rows);
    winners_.resize(rows * cellCount_);
    originalIndex_.resize(rows);
    std::vector<std::uint32_t> cursor(levelBegin_.begin(), levelBegin_.end() - 1);
    for (std::size_t i = 0; i < rows; ++i) { // stable regroup by level
        const std::uint32_t dst = cursor[levels[i]]++;
        directions_[dst] = table.Directions()[i];
        originalIndex_[dst] = static_cast<std::uint32_t>(i);
        std::copy_n(table.Winners().data() + i * cellCount_, cellCount_,
                    winners_.data() + static_cast<std::size_t>(dst) * cellCount_);
    }
}

std::int64_t LookupStructurePredictor::NearestPose(const Camera3D& camera,
                                                   std::uint8_t depthLevel) const noexcept {
    if (static_cast<std::size_t>(depthLevel) + 1u >= levelBegin_.size()) return -1;
    Vector3 dir{};
    if (!DirectionFrom(center_, camera.position, dir)) return -1;
    const std::uint32_t begin = levelBegin_[depthLevel];
    const std::uint32_t end = levelBegin_[depthLevel + 1u];
    if (begin == end) return -1;
    std::uint32_t best = begin;
    float bestDot = -2.0f;
    for (std::uint32_t i = begin; i < end; ++i) {
        const Vector3& d = directions_[i];
        const float dot = d.x * dir.x + d.y * dir.y + d.z * dir.z;
        if (dot > bestDot) { // strict: ties keep the earliest-inserted pose
            bestDot = dot;
            best = i;
        }
    }
    return static_cast<std::int64_t>(best);
}

bool LookupStructurePredictor::Predict(const Camera3D& camera, std::uint8_t depthLevel,
                                       std::span<float> scoresOut) noexcept {
    if (scoresOut.size() < static_cast<std::size_t>(cellCount_) * slotCount_) return false;
    const std::int64_t row = NearestPose(camera, depthLevel);
    if (row < 0) return false;
    std::fill(scoresOut.begin(), scoresOut.begin() + static_cast<std::size_t>(cellCount_) * slotCount_, 0.0f);
    const std::uint16_t* w = winners_.data() + static_cast<std::size_t>(row) * cellCount_;
    for (std::uint32_t c = 0; c < cellCount_; ++c) {
        scoresOut[static_cast<std::size_t>(c) * slotCount_ + w[c]] = kLookupWinnerLogit;
    }
    return true;
}

std::uint8_t DepthLevelForDistance(float distance, std::span<const float> shellRadii,
                                   bool* outOfBand) noexcept {
    if (outOfBand) *outOfBand = false;
    if (shellRadii.empty() || !(distance > 0.0f) || !std::isfinite(distance)) return 0;
    const float logD = std::log(distance);
    std::size_t best = 0;
    float bestGap = std::numeric_limits<float>::infinity();
    for (std::size_t i = 0; i < shellRadii.size(); ++i) {
        if (!(shellRadii[i] > 0.0f)) continue;
        const float gap = std::fabs(logD - std::log(shellRadii[i]));
        if (gap < bestGap) {
            bestGap = gap;
            best = i;
        }
    }
    if (outOfBand) {
        const auto [lo, hi] = std::minmax_element(shellRadii.begin(), shellRadii.end());
        *outOfBand = distance < *lo || distance > *hi;
    }
    return static_cast<std::uint8_t>(best);
}

// ---------------------------------------------------------------------------
// StructureSwitchController
// ---------------------------------------------------------------------------

StructureSwitchController::StructureSwitchController(StructurePredictor& predictor,
                                                     std::uint32_t slotCount,
                                                     const SwitchConfig& config)
    : predictor_(&predictor),
      config_(config),
      cellCount_(predictor.CellCount()),
      slotCount_(slotCount) {
    if (slotCount == 0 || slotCount > 0xFFFFu) {
        throw std::invalid_argument("StructureSwitchController: slot count must be in [1, 65535]");
    }
    if (cellCount_ == 0) {
        throw std::invalid_argument("StructureSwitchController: predictor reports zero cells");
    }
    if (predictor.SlotCount() != slotCount) {
        throw std::invalid_argument("StructureSwitchController: predictor slot count (" +
                                    std::to_string(predictor.SlotCount()) +
                                    ") differs from the bucket slot count (" +
                                    std::to_string(slotCount) + ")");
    }
    scores_.assign(static_cast<std::size_t>(cellCount_) * slotCount_, 0.0f);
    active_.assign(cellCount_, 0);
    pending_.assign(cellCount_, 0);
    run_.assign(cellCount_, 0);
}

std::int32_t StructureSwitchController::ArgBest(std::span<const float> cellScores,
                                                ScoreKind kind) noexcept {
    std::int32_t best = -1;
    float bestScore = 0.0f;
    for (std::size_t i = 0; i < cellScores.size(); ++i) {
        float s = cellScores[i];
        if (!std::isfinite(s)) continue;
        if (kind == ScoreKind::Costs) s = -s;
        if (best < 0 || s > bestScore) { // strict: ties keep the lowest slot
            best = static_cast<std::int32_t>(i);
            bestScore = s;
        }
    }
    return best;
}

std::uint32_t StructureSwitchController::Update(const Camera3D& camera,
                                                std::uint8_t depthLevel) noexcept {
    ++telemetry_.frames;
    if (!predictor_->Predict(camera, depthLevel, scores_)) {
        ++telemetry_.noPrediction;
        return 0;
    }
    ++telemetry_.inferences;
    if (predictor_->Kind() == ScoreKind::Costs) {
        for (float& s : scores_) s = -s; // from here on higher is better
    }

    const std::uint32_t needed = std::max<std::uint32_t>(1u, config_.hysteresis.consecutiveFrameThreshold);
    std::uint32_t switched = 0;
    for (std::uint32_t cell = 0; cell < cellCount_; ++cell) {
        const std::span<const float> cs(scores_.data() + static_cast<std::size_t>(cell) * slotCount_, slotCount_);
        const std::int32_t cand = ArgBest(cs, ScoreKind::Logits);
        if (cand < 0) continue; // nothing finite: hold
        const auto candSlot = static_cast<std::uint16_t>(cand);

        if (!initialised_) { // first prediction: adopt, no history to protect
            active_[cell] = candSlot;
            pending_[cell] = candSlot;
            run_[cell] = 0;
            continue;
        }
        if (candSlot == active_[cell]) {
            pending_[cell] = candSlot;
            run_[cell] = 0;
            continue;
        }
        if (run_[cell] > 0 && pending_[cell] == candSlot) {
            if (run_[cell] < 0xFFFFFFFFu) ++run_[cell];
        } else {
            pending_[cell] = candSlot;
            run_[cell] = 1;
        }
        if (run_[cell] < needed) {
            ++telemetry_.heldFrames;
            continue;
        }
        if (config_.marginThreshold > 0.0f &&
            SoftmaxMargin(cs, candSlot, active_[cell]) < config_.marginThreshold) {
            ++telemetry_.heldFrames;
            ++telemetry_.marginHolds;
            continue;
        }
        active_[cell] = candSlot; // the whole switch: one index write
        run_[cell] = 0;
        ++telemetry_.switches;
        ++switched;
    }
    initialised_ = true;
    return switched;
}

} // namespace nosp::neural
