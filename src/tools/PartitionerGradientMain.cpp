// nosp_partitioner_gradient — collect the partitioner-gradient dataset for one
// cell-layout variant and run the Gate 1 tournament over collected directories.
//
// Two modes, one binary, because the tournament must read exactly what the
// collection wrote and nothing else:
//
//   nosp_partitioner_gradient --variant whole-view --workload both --out DIR [...]
//   nosp_partitioner_gradient --tournament DIR [DIR ...] --out DIR
//
// WHY A BINARY RECORD FILE. The raw counters are the whole point of the entry:
// weights can be swept, gains recomputed and the tournament re-run without
// re-tracing a single ray. `records.bin` is a fixed-layout POD stream with a CRC
// trailer (not JSON) so that it is byte-identical across reruns and thread
// counts, and so the tournament reads it without a parser that could silently
// accept a truncated file. `cells.csv` / `costs.csv` are the human- and
// plot-facing views of the same numbers.
//
// SCOPE HONESTY. This stage implements variant A (`whole-view`) completely,
// through Gate 1. It does NOT implement the `.nospgrad` container of the parent
// plan (same payload, different framing), Model 4, the switch controller, or the
// scripted-path switch rate — those are later stages, and the tournament report
// says which columns are absent and why rather than printing a zero.

#include "nosp/camera/OrbitRig.hpp"
#include "nosp/render/FrustumExtractor.hpp"
#include "nosp/render/MeshAsset.hpp"
#include "nosp/spatial/DepthAudit.hpp"
#include "nosp/spatial/DepthLadder.hpp"
#include "nosp/spatial/FrustumCellLayout.hpp"
#include "nosp/spatial/GradientRecordsV2.hpp"
#include "nosp/spatial/GradientCellLayout.hpp"
#include "nosp/spatial/GradientTournament.hpp"
#include "nosp/spatial/MeshChunkLayout.hpp"
#include "nosp/spatial/PartitionConfigSchema.hpp"
#include "nosp/spatial/PartitionerGradientLabeler.hpp"
#include "nosp/math/Crc32.hpp"

#include <algorithm>
#include <atomic>
#include <chrono>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <iterator>
#include <limits>
#include <memory>
#include <sstream>
#include <span>
#include <string>
#include <thread>
#include <vector>

namespace fs = std::filesystem;
using nosp::spatial::CellCounts;
using nosp::spatial::CellLabel;
using nosp::spatial::GradientCellLayout;
using nosp::spatial::GradientConfig;
using nosp::spatial::GradientPoseRecord;
using nosp::spatial::GradientScratch;
using nosp::spatial::GradientVariant;
using nosp::spatial::GradientWorkload;
using nosp::spatial::LayoutFrame;
using nosp::spatial::MeshChunkConfig;
using nosp::spatial::MeshChunkLayout;
using nosp::spatial::PartitionerGradientLabeler;
using nosp::spatial::WholeViewLayout;

namespace {

constexpr std::size_t kMaxSlots = 16;  ///< Fixed in the record file layout
constexpr std::size_t kMaxLevels = 8;  ///< Fixed in the record file layout
constexpr char kMagic[8] = { 'N', 'S', 'P', 'G', 'R', 'D', '0', '1' };

#pragma pack(push, 1)
struct RecordHeader {
    char magic[8];
    std::uint32_t version;
    std::uint32_t variant;
    std::uint32_t cellCount;
    std::uint32_t slotCount;
    std::uint32_t poseCount;
    std::uint32_t levelCount;
    std::uint32_t directions;
    std::uint32_t rays;
    std::uint32_t lookOffsetCount;
    std::uint32_t lookAzimuths;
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
    // Followed by: cellCount*slotCount CellCounts, cellCount CellCounts overhead,
    // cellCount CellLabel ray, cellCount CellLabel cull.
};

struct CellCountsDisk {
    std::uint64_t rayNodeTests, rayTriTests, cullNodeTests, cullObjectTests;
};

struct CellLabelDisk {
    std::uint16_t winner;
    std::uint32_t tieMask;
    float marginPct;
    double oracleCost;
};
#pragma pack(pop)

/// FNV-1a over the mesh triangles' raw bytes: the fingerprint chain's mesh link.
[[nodiscard]] std::uint64_t HashTriangles(std::span<const nosp::spatial::Triangle> tris) {
    const auto* bytes = reinterpret_cast<const unsigned char*>(tris.data());
    const std::size_t size = tris.size() * sizeof(nosp::spatial::Triangle);
    std::uint64_t hash = 1469598103934665603ull;
    for (std::size_t i = 0; i < size; ++i) {
        hash ^= bytes[i];
        hash *= 1099511628211ull;
    }
    return hash;
}

[[nodiscard]] std::uint32_t Crc32(const void* data, std::size_t size) {
    return ::nosp::math::Crc32(data, size);
}

void WriteAll(std::ofstream& out, const void* data, std::size_t size) {
    out.write(static_cast<const char*>(data), static_cast<std::streamsize>(size));
}

/// Escape a string for a JSON double-quoted value.
///
/// This exists because a Windows path written verbatim produces
/// `"C:\Users\..."`, where `\U` is not a valid JSON escape: the parse fails and
/// every `bucket_table.json` / `manifest.json` consumer breaks. Forward slashes
/// remove the common case and the explicit escapes cover the rest (a quote or a
/// control character in a directory name would break the file just as badly).
[[nodiscard]] std::string JsonEscape(std::string_view text) {
    std::string out;
    out.reserve(text.size() + 8);
    for (const char ch : text) {
        switch (ch) {
            case '\\': out += '/'; break; // path separator, and valid JSON either way
            case '"':  out += "\\\""; break;
            case '\n': out += "\\n"; break;
            case '\r': out += "\\r"; break;
            case '\t': out += "\\t"; break;
            default:
                if (static_cast<unsigned char>(ch) < 0x20) {
                    char buffer[8]{};
                    std::snprintf(buffer, sizeof(buffer), "\\u%04x", ch);
                    out += buffer;
                } else {
                    out += ch;
                }
                break;
        }
    }
    return out;
}

struct Options {
    std::string variant = "whole-view";
    std::string workload = "both";
    fs::path out;
    std::vector<fs::path> tournamentDirs;
    fs::path baselineDir; ///< --baseline: whole-view collection over the same poses
    std::vector<std::uint32_t> chunks{ 2 };
    nosp::spatial::FrustumCellConfig frustumCells{}; ///< --tiles / --slices / --spacing
    std::uint32_t threads = 1;                       ///< Pose-parallel workers; output order is fixed
    bool tournament = false;
    bool smoke = false;
    bool pairs = false;              ///< --pairs: (entrant, rung) pair slots, records v2
    fs::path depthAuditDir;          ///< --depth-audit DIR: Gate D over a v2 collection
    GradientConfig config{};
};

[[nodiscard]] bool ParseArgs(int argc, char** argv, Options& options) {
    for (int i = 1; i < argc; ++i) {
        const std::string arg = argv[i];
        const auto next = [&](std::string& target) {
            if (i + 1 >= argc) return false;
            target = argv[++i];
            return true;
        };
        if (arg == "--tournament") {
            options.tournament = true;
            // Every following non-flag argument is a directory to read.
            while (i + 1 < argc && argv[i + 1][0] != '-') {
                options.tournamentDirs.emplace_back(argv[++i]);
            }
        } else if (arg == "--variant") {
            if (!next(options.variant)) return false;
        } else if (arg == "--workload") {
            if (!next(options.workload)) return false;
        } else if (arg == "--out") {
            std::string value;
            if (!next(value)) return false;
            options.out = value;
        } else if (arg == "--chunks" || arg == "--chunk-k") {
            std::string value;
            if (!next(value)) return false;
            options.chunks.clear();
            std::string item;
            for (std::istringstream stream(value); std::getline(stream, item, ',');) {
                if (!item.empty()) options.chunks.push_back(static_cast<std::uint32_t>(std::stoul(item)));
            }
        } else if (arg == "--baseline") {
            std::string value;
            if (!next(value)) return false;
            options.baselineDir = value;
        } else if (arg == "--tiles") {
            std::string value;
            if (!next(value)) return false;
            options.frustumCells.tiles = static_cast<std::uint32_t>(std::stoul(value));
        } else if (arg == "--slices") {
            std::string value;
            if (!next(value)) return false;
            options.frustumCells.slices = static_cast<std::uint32_t>(std::stoul(value));
        } else if (arg == "--spacing") {
            std::string value;
            if (!next(value)) return false;
            if (value == "uniform") {
                options.frustumCells.spacing = nosp::spatial::SliceSpacing::Uniform;
            } else if (value == "log") {
                options.frustumCells.spacing = nosp::spatial::SliceSpacing::Log;
            } else {
                std::cerr << "--spacing must be uniform or log (got '" << value << "')\n";
                return false;
            }
        } else if (arg == "--threads") {
            std::string value;
            if (!next(value)) return false;
            options.threads = static_cast<std::uint32_t>(std::stoul(value));
            if (options.threads == 0) {
                options.threads = std::max(1u, std::thread::hardware_concurrency());
            }
        } else if (arg == "--smoke") {
            options.smoke = true;
        } else if (arg == "--pairs") {
            options.pairs = true;
        } else if (arg == "--depth-audit") {
            std::string value;
            if (!next(value)) return false;
            options.depthAuditDir = value;
        } else if (arg == "--radius-scales") {
            std::string value;
            if (!next(value)) return false;
            options.config.radiusScales.clear();
            std::string item;
            for (std::istringstream stream(value); std::getline(stream, item, ',');) {
                if (!item.empty()) options.config.radiusScales.push_back(std::stof(item));
            }
        } else if (arg == "--directions") {
            std::string value;
            if (!next(value)) return false;
            options.config.directions = static_cast<std::uint32_t>(std::stoul(value));
        } else if (arg == "--rays") {
            std::string value;
            if (!next(value)) return false;
            options.config.rays = static_cast<std::uint32_t>(std::stoul(value));
        } else if (arg == "--look-offsets") {
            std::string value;
            if (!next(value)) return false;
            options.config.lookOffsetsDeg.clear();
            std::string item;
            for (std::istringstream stream(value); std::getline(stream, item, ',');) {
                if (!item.empty()) options.config.lookOffsetsDeg.push_back(std::stof(item));
            }
        } else if (arg == "--look-azimuths") {
            std::string value;
            if (!next(value)) return false;
            options.config.lookAzimuths = static_cast<std::uint32_t>(std::stoul(value));
        } else if (arg == "--seed") {
            std::string value;
            if (!next(value)) return false;
            options.config.seed = std::stoull(value);
        } else if (arg == "--slice-range") {
            std::string value;
            if (!next(value)) return false;
            if (value == "sphere") {
                options.config.sliceRange = GradientConfig::SliceRange::Sphere;
            } else if (value == "exact") {
                options.config.sliceRange = GradientConfig::SliceRange::Exact;
            } else {
                std::cerr << "--slice-range must be sphere or exact, got '" << value << "'\n";
                return false;
            }
        } else if (arg == "-h" || arg == "--help") {
            std::cout
                << "nosp_partitioner_gradient — partitioner-gradient dataset + Gate 1 tournament\n\n"
                << "  --variant <whole-view|mesh-chunks|frustum-cells>   cell layout (default whole-view)\n"
                << "  --chunks K[,K...]                                   chunk grid K for mesh-chunks (default 2)\n"
                << "  --tiles T --slices S --spacing <uniform|log>        frustum-cells layout (default 2, 2, uniform)\n"
                << "  --threads N                                         pose-parallel workers (0 = all cores; output identical)\n"
                << "  --workload <ray|cull|both>                          which workloads to count (default both)\n"
                << "  --out DIR                                           output directory\n"
                << "  --radius-scales a,b,c                               depth levels (multiples of the auto-fit radius)\n"
                << "  --directions N                                      poses per depth level\n"
                << "  --rays M                                            M x M ray grid per pose\n"
                << "  --look-offsets a,b                                  look-direction offsets in degrees\n"
                << "  --look-azimuths N                                   azimuths per non-zero look offset\n"
                << "  --seed N                                            framework relaxation seed\n"
                << "  --slice-range <sphere|exact>                        frustum-cell depth range (default sphere)\n"
                << "  --smoke                                             tiny collection (wiring check)\n"
                << "  --pairs                                             label (entrant, depth rung) pair slots; writes records v2\n"
                << "                                                      (without it: v1, unchanged)\n"
                << "  --depth-audit DIR                                   Gate D over a --pairs collection; writes\n"
                << "                                                      depth_audit_W_*.md/json (to --out, default DIR)\n"
                << "  --tournament DIR [DIR ...]                          run Gate 1 over collected dirs\n"
                << "  --baseline DIR                                      tournament: whole-view collection over the\n"
                << "                                                      same poses/bucket; global best taken from it\n\n"
                << "Exit codes: 0 ok, 1 usage/IO error.\n";
            return false;
        } else {
            std::cerr << "unknown argument: " << arg << "\n";
            return false;
        }
    }
    return true;
}

// ---- --pairs: (entrant, rung) pair slots (records v2) ------------------------

/// The pair-slot plan: which (entrant, rung) slots exist and what they mean.
/// Built from the depth ladders (DepthLadder.hpp) BEFORE the bucket, because a
/// rung that builds a tree identical to its predecessor's collapses into it and
/// gets no slot. Only entrants whose every rung exports today (BruteForce,
/// FlatBvhSah, PcaOriented) are kept; the rest are listed with the exporter's
/// reason and never given a slot.
struct PairPlan {
    std::vector<nosp::spatial::BucketSlotSpec> specs;  ///< One per slot, entrant id then rung
    std::vector<std::uint16_t> slotEntrantIdx;         ///< Index into `ladders`
    std::vector<std::uint16_t> slotRung;               ///< Ladder rung index
    std::vector<std::uint16_t> slotRequested;
    std::vector<std::uint16_t> slotEffective;
    std::vector<std::uint8_t> slotDefault;             ///< 1 = the Phase 1 setting
    std::vector<nosp::spatial::EntrantLadder> ladders; ///< Kept entrants, ascending id
    std::vector<std::string> excluded;                 ///< "name: reason"
};

[[nodiscard]] PairPlan BuildPairPlan(std::span<const nosp::spatial::Triangle> triangles,
                                     const nosp::spatial::PartitionConfig& cfg, bool smoke) {
    using namespace nosp::spatial;
    PairPlan plan;
    std::vector<BoundingBox> boxes;
    ComputeTriangleBounds(triangles, boxes);
    ExportInputs base{};
    base.triangles = triangles;
    base.objectBoxes = boxes;
    base.bucketSize = cfg.bucketSize;
    base.maxDepth = cfg.maxDepth;
    base.binCount = cfg.binCount;
    base.traversalCost = cfg.traversalCost;
    base.intersectionCost = cfg.intersectionCost;

    for (EntrantLadder ladder : DefaultLadders(cfg)) {
        if (smoke && ladder.rungs.size() > 2) {
            // Wiring check: the default rung plus one neighbour (the lowest rung, or
            // the second one when the default IS the lowest).
            const std::uint16_t keepA = ladder.defaultRung;
            const std::uint16_t keepB = (keepA == 0) ? 1 : 0;
            std::vector<DepthRung> trimmed;
            std::uint16_t newDefault = 0;
            for (std::uint16_t i = 0; i < ladder.rungs.size(); ++i) {
                if (i != keepA && i != keepB) continue;
                if (i == keepA) newDefault = static_cast<std::uint16_t>(trimmed.size());
                DepthRung r;
                r.requested = ladder.rungs[i].requested;
                trimmed.push_back(r);
            }
            ladder.rungs = std::move(trimmed);
            ladder.defaultRung = newDefault;
        }
        const std::uint32_t built = MeasureLadder(ladder, base);
        if (built != ladder.rungs.size()) {
            plan.excluded.push_back(std::string(EntrantName(ladder.entrantId)) + ": " +
                                    (ladder.exportNote.empty() ? "not exportable" : ladder.exportNote));
            continue;
        }
        std::uint16_t defaultSlotRung = ladder.defaultRung;
        while (defaultSlotRung > 0 && ladder.rungs[defaultSlotRung].collapsedIntoPrevious) {
            --defaultSlotRung;
        }
        const std::uint16_t entrantIdx = static_cast<std::uint16_t>(plan.ladders.size());
        for (std::uint16_t r = 0; r < ladder.rungs.size(); ++r) {
            const DepthRung& rung = ladder.rungs[r];
            if (rung.collapsedIntoPrevious) continue;
            BucketSlotSpec spec{};
            spec.entrantId = ladder.entrantId;
            spec.bucketSize = cfg.bucketSize; // the leaf size MeasureLadder measured with
            spec.maxDepth = (ladder.knob == DepthKnob::MaxDepth) ? rung.requested : 0;
            spec.label = std::string(EntrantName(ladder.entrantId));
            if (ladder.knob != DepthKnob::None) spec.label += "-d" + std::to_string(rung.requested);
            plan.specs.push_back(std::move(spec));
            plan.slotEntrantIdx.push_back(entrantIdx);
            plan.slotRung.push_back(r);
            plan.slotRequested.push_back(rung.requested);
            plan.slotEffective.push_back(rung.effectiveDepth);
            plan.slotDefault.push_back(r == defaultSlotRung ? 1u : 0u);
        }
        plan.ladders.push_back(std::move(ladder));
    }
    return plan;
}

/// bestRungPerEntrant for one cell, one workload: per kept entrant, the ladder
/// rung of its cheapest slot (strict `<`, so ties go to the lower slot / rung).
void BestRungsForCell(const GradientPoseRecord& record, const PairPlan& plan,
                      const PartitionerGradientLabeler& labeler, std::uint32_t cell, bool ray,
                      std::uint8_t* out) {
    const std::size_t slots = plan.specs.size();
    const std::size_t entrants = plan.ladders.size();
    std::vector<double> best(entrants, std::numeric_limits<double>::infinity());
    for (std::size_t e = 0; e < entrants; ++e) out[e] = 0;
    for (std::size_t slot = 0; slot < slots; ++slot) {
        const CellCounts& c = record.counts[cell * slots + slot];
        const double cost = ray ? labeler.RayCost(c, record.overhead[cell])
                                : labeler.CullCost(c, record.overhead[cell]);
        const std::uint16_t e = plan.slotEntrantIdx[slot];
        if (cost < best[e]) {
            best[e] = cost;
            out[e] = static_cast<std::uint8_t>(plan.slotRung[slot]);
        }
    }
}

namespace v2 = nosp::spatial::records;

void FillHeaderV2(v2::RecordHeaderV2& h, const RecordHeader& common, const PairPlan& plan,
                  const std::vector<std::string>& labels,
                  const std::vector<std::size_t>& slotMemory) {
    std::memset(&h, 0, sizeof(h));
    std::memcpy(h.magic, common.magic, sizeof(h.magic));
    h.version = v2::kVersionPairs;
    h.variant = common.variant;
    h.cellCount = common.cellCount;
    h.slotCount = common.slotCount;
    h.poseCount = common.poseCount;
    h.levelCount = common.levelCount;
    h.directions = common.directions;
    h.rays = common.rays;
    h.lookOffsetCount = common.lookOffsetCount;
    h.lookAzimuths = common.lookAzimuths;
    h.ct = common.ct;
    h.ci = common.ci;
    h.cn = common.cn;
    h.co = common.co;
    h.meshHash = common.meshHash;
    for (std::size_t i = 0; i < kMaxLevels; ++i) h.radiusScales[i] = common.radiusScales[i];
    h.entrantCount = static_cast<std::uint32_t>(plan.ladders.size());
    for (std::size_t e = 0; e < plan.ladders.size() && e < v2::kMaxEntrants; ++e) {
        const nosp::spatial::EntrantLadder& l = plan.ladders[e];
        h.entrantIds[e] = l.entrantId;
        h.entrantKnob[e] = static_cast<std::uint16_t>(l.knob);
        h.entrantDefaultRung[e] = l.defaultRung;
        h.entrantRungCount[e] = static_cast<std::uint16_t>(l.rungs.size());
    }
    for (std::size_t s = 0; s < plan.specs.size() && s < v2::kMaxPairSlots; ++s) {
        std::snprintf(h.slotLabels[s], sizeof(h.slotLabels[s]), "%s", labels[s].c_str());
        h.slotEntrantIds[s] = plan.specs[s].entrantId;
        h.slotRung[s] = plan.slotRung[s];
        h.slotRequested[s] = plan.slotRequested[s];
        h.slotEffectiveDepth[s] = plan.slotEffective[s];
        h.slotFlags[s] = static_cast<std::uint16_t>(
            v2::kSlotFlagMeasured | (plan.slotDefault[s] ? v2::kSlotFlagDefaultRung : 0u));
        h.slotMemoryBytes[s] = slotMemory[s];
    }
}

/// The one workload list a `--workload` value selects.
[[nodiscard]] bool IsKnownWorkload(const std::string& value) {
    return value == "ray" || value == "cull" || value == "both";
}

[[nodiscard]] int RunSingleCollection(const Options& options, std::uint32_t chunkK) {
    if (!IsKnownWorkload(options.workload)) {
        std::cerr << "--workload must be ray, cull or both (got '" << options.workload << "')\n";
        return 1;
    }
    nosp::render::MeshLoadResult loaded = nosp::render::LoadBunnyMesh();
    if (!loaded.ok || loaded.mesh.Empty()) {
        std::cerr << "failed to load the canonical bunny (external/3d/bunny.obj.txt); "
                     "run from inside the repository\n";
        return 1;
    }
    const std::span<const nosp::spatial::Triangle> triangles(loaded.mesh.triangles);

    std::unique_ptr<GradientCellLayout> layout;
    if (options.variant == "whole-view") {
        layout = std::make_unique<WholeViewLayout>();
    } else if (options.variant == "mesh-chunks") {
        layout = std::make_unique<MeshChunkLayout>(triangles, MeshChunkConfig{ chunkK });
    } else if (options.variant == "frustum-cells") {
        layout = std::make_unique<nosp::spatial::FrustumCellLayout>(options.frustumCells);
    } else {
        std::cerr << "unknown variant '" << options.variant
                  << "' (whole-view | mesh-chunks | frustum-cells)\n";
        return 1;
    }
    // The configuration actually used (the layout clamps out-of-range values).
    nosp::spatial::FrustumCellConfig cellCfg{};
    if (const auto* fc = dynamic_cast<const nosp::spatial::FrustumCellLayout*>(layout.get())) {
        cellCfg = fc->Config();
    }
    const char* spacingName = (cellCfg.spacing == nosp::spatial::SliceSpacing::Log) ? "log" : "uniform";

    GradientConfig config = options.config;
    if (options.smoke) {
        config.radiusScales = { 0.6f, 2.0f };
        config.directions = 16;
        config.rays = 16;
        config.lookOffsetsDeg = { 0.0f };
    }
    if (config.radiusScales.size() > kMaxLevels) {
        std::cerr << "too many depth levels (" << config.radiusScales.size() << " > " << kMaxLevels
                  << "): the record layout is fixed\n";
        return 1;
    }

    const nosp::spatial::PartitionConfig partitionCfg{};
    PairPlan pairPlan;
    if (options.pairs) pairPlan = BuildPairPlan(triangles, partitionCfg, options.smoke);
    const std::span<const nosp::spatial::BucketSlotSpec> specs =
        options.pairs ? std::span<const nosp::spatial::BucketSlotSpec>(pairPlan.specs)
                      : nosp::spatial::PartitionerBucket::DefaultSpecs();
    PartitionerGradientLabeler labeler(triangles, *layout, partitionCfg, specs, config);

    if (labeler.SlotCount() == 0) {
        std::cerr << "bucket has no exportable structure: nothing can be labeled\n";
        return 1;
    }
    const std::size_t slotLimit = options.pairs ? v2::kMaxPairSlots : kMaxSlots;
    if (labeler.SlotCount() > slotLimit) {
        std::cerr << "bucket has " << labeler.SlotCount() << " slots > " << slotLimit
                  << ": raise the slot limit and the record layout together\n";
        return 1;
    }
    if (options.pairs && (labeler.SlotCount() != pairPlan.specs.size() ||
                          pairPlan.ladders.size() > v2::kMaxEntrants)) {
        std::cerr << "a pair slot failed to build or validate (" << labeler.SlotCount() << " of "
                  << pairPlan.specs.size() << "): refusing to write a partial pair table\n";
        return 1;
    }

    // ---- poses: OrbitRig in Shells mode IS the depth-level contract -----------
    nosp::camera::OrbitParams orbit{};
    orbit.count = static_cast<int>(config.directions);
    orbit.fovyDeg = 45.0f;
    orbit.radiusMode = nosp::camera::RadiusMode::Shells;
    orbit.radiusScales = config.radiusScales;
    orbit.relaxSeed = config.seed;
    const BoundingBox bounds = loaded.mesh.bounds;
    const std::vector<nosp::camera::OrbitPose> poses = nosp::camera::OrbitRig::Generate(bounds, orbit);
    if (poses.empty()) {
        std::cerr << "OrbitRig produced no poses\n";
        return 1;
    }

    // ---- the job list, in the one fixed order the output is written in ----------
    // Shells mode lays poses out as shell * count + direction.
    struct PoseJob {
        Camera3D camera{};
        std::uint32_t level = 0;
        std::uint32_t direction = 0;
        std::uint8_t offsetIdx = 0;
        std::uint16_t azimuth = 0;
    };
    std::vector<PoseJob> jobs;
    jobs.reserve(poses.size() * config.lookOffsetsDeg.size() * config.lookAzimuths);
    for (std::size_t p = 0; p < poses.size(); ++p) {
        const std::uint32_t level = static_cast<std::uint32_t>(p / config.directions);
        if (level >= config.radiusScales.size()) break;
        for (std::size_t offsetIdx = 0; offsetIdx < config.lookOffsetsDeg.size(); ++offsetIdx) {
            const float offsetDeg = config.lookOffsetsDeg[offsetIdx];
            const std::uint32_t azimuthCount = (offsetDeg == 0.0f) ? 1u : config.lookAzimuths;
            for (std::uint32_t azimuth = 0; azimuth < azimuthCount; ++azimuth) {
                PoseJob job;
                job.camera = nosp::spatial::ApplyLookOffset(poses[p].camera, offsetDeg, azimuth,
                                                            azimuthCount);
                job.level = level;
                job.direction = static_cast<std::uint32_t>(p % config.directions);
                job.offsetIdx = static_cast<std::uint8_t>(offsetIdx);
                job.azimuth = static_cast<std::uint16_t>(azimuth);
                jobs.push_back(job);
            }
        }
    }

    // A degenerate camera accepts EVERY box in a culling query, so the run would
    // complete with a silently tied measurement. Refused BEFORE any labeling, in
    // job order, so the reported pose is the same whatever the thread count.
    for (std::size_t i = 0; i < jobs.size(); ++i) {
        LayoutFrame frame{};
        labeler.MakeFrame(jobs[i].camera, frame);
        if (nosp::render::IsDegenerateFrustum(frame.full)) {
            std::cerr << "degenerate camera at pose " << i << " (level " << jobs[i].level
                      << ", direction " << jobs[i].direction
                      << "): refusing to publish a tied measurement\n";
            return 1;
        }
    }

    // Every record is sized up front; workers only fill them. Each pose is a pure
    // function of its job, so the output is byte-identical for any --threads.
    std::vector<GradientPoseRecord> records(jobs.size());
    for (GradientPoseRecord& record : records) labeler.ResizeRecord(record);

    const std::uint32_t workers = std::max<std::uint32_t>(
        1u, std::min<std::uint32_t>(options.threads, static_cast<std::uint32_t>(jobs.size())));
    std::atomic<std::size_t> nextJob{ 0 };
    const auto worker = [&]() {
        GradientScratch scratch;
        labeler.ReserveScratch(scratch);
        for (std::size_t i = nextJob.fetch_add(1); i < jobs.size(); i = nextJob.fetch_add(1)) {
            LayoutFrame frame{};
            labeler.MakeFrame(jobs[i].camera, frame);
            labeler.LabelPose(frame, static_cast<std::uint8_t>(jobs[i].level), jobs[i].offsetIdx,
                              jobs[i].azimuth, static_cast<std::uint32_t>(i), records[i], scratch);
        }
    };

    const auto t0 = std::chrono::steady_clock::now();
    if (workers == 1) {
        worker();
    } else {
        std::vector<std::thread> pool;
        pool.reserve(workers);
        for (std::uint32_t w = 0; w < workers; ++w) pool.emplace_back(worker);
        for (std::thread& thread : pool) thread.join();
    }
    const auto t1 = std::chrono::steady_clock::now();
    const double seconds = std::chrono::duration<double>(t1 - t0).count();

    // ---- write the record stream ---------------------------------------------
    std::error_code ec;
    fs::create_directories(options.out, ec);
    if (ec) {
        std::cerr << "cannot create output directory " << options.out << ": " << ec.message() << "\n";
        return 1;
    }

    std::vector<unsigned char> bytes;
    {
        RecordHeader header{};
        std::memcpy(header.magic, kMagic, sizeof(kMagic));
        header.version = 1;
        header.variant = static_cast<std::uint32_t>(layout->Variant());
        header.cellCount = layout->CellCount();
        header.slotCount = labeler.SlotCount();
        header.poseCount = static_cast<std::uint32_t>(records.size());
        header.levelCount = static_cast<std::uint32_t>(config.radiusScales.size());
        header.directions = config.directions;
        header.rays = config.rays;
        header.lookOffsetCount = static_cast<std::uint32_t>(config.lookOffsetsDeg.size());
        header.lookAzimuths = config.lookAzimuths;
        header.ct = config.ct;
        header.ci = config.ci;
        header.cn = config.cn;
        header.co = config.co;
        header.meshHash = HashTriangles(triangles);
        for (std::size_t i = 0; i < config.radiusScales.size() && i < kMaxLevels; ++i) {
            header.radiusScales[i] = config.radiusScales[i];
        }
        const std::span<const std::string> labels = labeler.Bucket().Labels();
        const std::span<const std::uint16_t> entrantIds = labeler.Bucket().EntrantIds();
        for (std::size_t i = 0; i < labels.size() && i < kMaxSlots; ++i) {
            std::snprintf(header.slotLabels[i], sizeof(header.slotLabels[i]), "%s", labels[i].c_str());
            header.slotEntrantIds[i] = entrantIds[i];
        }
        if (options.pairs) {
            std::vector<std::size_t> slotMemory;
            for (const nosp::spatial::BucketEntry& entry : labeler.Bucket().Entries()) {
                slotMemory.push_back(entry.memoryBytes);
            }
            v2::RecordHeaderV2 header2{};
            FillHeaderV2(header2, header, pairPlan,
                         std::vector<std::string>(labels.begin(), labels.end()), slotMemory);
            const auto* raw2 = reinterpret_cast<const unsigned char*>(&header2);
            bytes.insert(bytes.end(), raw2, raw2 + sizeof(header2));
        } else {
            const auto* raw = reinterpret_cast<const unsigned char*>(&header);
            bytes.insert(bytes.end(), raw, raw + sizeof(header));
        }
    }

    {
        // Re-serialize poses into the same byte buffer through a memory stream so
        // the file write and the CRC see identical bytes.
        std::vector<unsigned char> tail;
        for (const GradientPoseRecord& record : records) {
            PoseRecordDisk disk{};
            disk.posX = record.cameraPosition.x;
            disk.posY = record.cameraPosition.y;
            disk.posZ = record.cameraPosition.z;
            disk.targetX = record.cameraTarget.x;
            disk.targetY = record.cameraTarget.y;
            disk.targetZ = record.cameraTarget.z;
            disk.distance = record.distance;
            disk.depthLevel = record.depthLevel;
            disk.lookOffsetIdx = record.lookOffsetIdx;
            disk.lookAzimuthIdx = record.lookAzimuthIdx;
            disk.poseId = record.poseId;
            const auto* p = reinterpret_cast<const unsigned char*>(&disk);
            tail.insert(tail.end(), p, p + sizeof(disk));
            for (const CellCounts& c : record.counts) {
                CellCountsDisk d{ c.rayNodeTests, c.rayTriTests, c.cullNodeTests, c.cullObjectTests };
                const auto* q = reinterpret_cast<const unsigned char*>(&d);
                tail.insert(tail.end(), q, q + sizeof(d));
            }
            for (const CellCounts& c : record.overhead) {
                CellCountsDisk d{ c.rayNodeTests, c.rayTriTests, c.cullNodeTests, c.cullObjectTests };
                const auto* q = reinterpret_cast<const unsigned char*>(&d);
                tail.insert(tail.end(), q, q + sizeof(d));
            }
            for (const CellLabel& l : record.ray) {
                CellLabelDisk d{ l.winner, l.tieMask, l.marginPct, l.oracleCost };
                const auto* q = reinterpret_cast<const unsigned char*>(&d);
                tail.insert(tail.end(), q, q + sizeof(d));
            }
            for (const CellLabel& l : record.cull) {
                CellLabelDisk d{ l.winner, l.tieMask, l.marginPct, l.oracleCost };
                const auto* q = reinterpret_cast<const unsigned char*>(&d);
                tail.insert(tail.end(), q, q + sizeof(d));
            }
            if (options.pairs) {
                // bestRungPerEntrant: W_ray table then W_cull table, [cell][entrant].
                const std::size_t entrants = pairPlan.ladders.size();
                std::vector<std::uint8_t> best(entrants);
                for (const bool ray : { true, false }) {
                    for (std::uint32_t cell = 0; cell < layout->CellCount(); ++cell) {
                        BestRungsForCell(record, pairPlan, labeler, cell, ray, best.data());
                        tail.insert(tail.end(), best.begin(), best.end());
                    }
                }
            }
        }
        bytes.insert(bytes.end(), tail.begin(), tail.end());
    }

    const std::uint32_t crc = Crc32(bytes.data(), bytes.size());
    {
        std::ofstream out(options.out / "records.bin", std::ios::binary | std::ios::trunc);
        if (!out) {
            std::cerr << "cannot write records.bin\n";
            return 1;
        }
        WriteAll(out, bytes.data(), bytes.size());
        WriteAll(out, &crc, sizeof(crc));
    }

    // ---- human-facing tables -------------------------------------------------
    {
        std::ofstream cells(options.out / "cells.csv", std::ios::trunc);
        cells << "workload,depthLevel,poseId,cell,posX,posY,posZ,winnerSlot,tieMask,marginPct,"
                 "oracleCost,globalBestSlot,globalBestCost\n";
        for (const GradientPoseRecord& record : records) {
            for (std::uint32_t cell = 0; cell < layout->CellCount(); ++cell) {
                const CellLabel& ray = record.ray[cell];
                cells << "W_ray," << static_cast<int>(record.depthLevel) << "," << record.poseId
                      << "," << cell << "," << record.cameraPosition.x << ","
                      << record.cameraPosition.y << "," << record.cameraPosition.z << ","
                      << ray.winner << "," << ray.tieMask << "," << ray.marginPct << ","
                      << ray.oracleCost << ",,\n";
                const CellLabel& cull = record.cull[cell];
                cells << "W_cull," << static_cast<int>(record.depthLevel) << "," << record.poseId
                      << "," << cell << "," << record.cameraPosition.x << ","
                      << record.cameraPosition.y << "," << record.cameraPosition.z << ","
                      << cull.winner << "," << cull.tieMask << "," << cull.marginPct << ","
                      << cull.oracleCost << ",,\n";
            }
        }
    }
    {
        std::ofstream costs(options.out / "costs.csv", std::ios::trunc);
        costs << "workload,depthLevel,poseId,cell,slot,nodeTests,triTests,composite,"
                 "overheadNodeTests,overheadObjectTests\n";
        for (const GradientPoseRecord& record : records) {
            const std::size_t slots = labeler.SlotCount();
            for (std::uint32_t cell = 0; cell < layout->CellCount(); ++cell) {
                for (std::size_t slot = 0; slot < slots; ++slot) {
                    const CellCounts& c = record.counts[cell * slots + slot];
                    costs << "W_ray," << static_cast<int>(record.depthLevel) << ","
                          << record.poseId << "," << cell << "," << slot << ","
                          << c.rayNodeTests << "," << c.rayTriTests << ","
                          << labeler.RayCost(c, record.overhead[cell]) << ","
                          << record.overhead[cell].rayNodeTests << ","
                          << record.overhead[cell].rayTriTests << "\n";
                    costs << "W_cull," << static_cast<int>(record.depthLevel) << ","
                          << record.poseId << "," << cell << "," << slot << ","
                          << c.cullNodeTests << "," << c.cullObjectTests << ","
                          << labeler.CullCost(c, record.overhead[cell]) << ","
                          << record.overhead[cell].cullNodeTests << ","
                          << record.overhead[cell].cullObjectTests << "\n";
                }
            }
        }
    }
    {
        // Per-pose layout diagnostics: repeat work booked as overhead, and the
        // union of the cell visible sets against one full-frustum query.
        std::ofstream diag(options.out / "union_vs_full.csv", std::ios::trunc);
        diag << "depthLevel,poseId,rayRestarts,cullRestarts,duplicateVisible,unionVisible,"
                "fullVisible,unionMissing,unionExtra,rayHitMismatches\n";
        for (const GradientPoseRecord& record : records) {
            diag << static_cast<int>(record.depthLevel) << "," << record.poseId << ","
                 << record.rayRestarts << "," << record.cullRestarts << ","
                 << record.duplicateVisible << "," << record.unionVisible << ","
                 << record.fullVisible << "," << record.unionMissing << ","
                 << record.unionExtra << "," << record.rayHitMismatches << "\n";
        }
    }
    {
        std::ofstream bucket(options.out / "bucket_table.json", std::ios::trunc);
        bucket << "{\n  \"variant\": \"" << options.variant << "\",\n";
        if (options.variant == "mesh-chunks") {
            bucket << "  \"k\": " << chunkK << ",\n";
        }
        if (options.variant == "frustum-cells") {
            bucket << "  \"tiles\": " << cellCfg.tiles << ", \"slices\": " << cellCfg.slices
                   << ", \"spacing\": \"" << spacingName << "\",\n";
        }
        bucket << "  \"domain\": \"whole mesh (Stanford Bunny)\",\n";
        bucket << "  \"mesh\": \"" << JsonEscape(loaded.path) << "\",\n";
        bucket << "  \"triangles\": " << triangles.size() << ",\n";
        bucket << "  \"domainBounds\": {\"min\": [" << bounds.min.x << ", " << bounds.min.y << ", "
               << bounds.min.z << "], \"max\": [" << bounds.max.x << ", " << bounds.max.y << ", "
               << bounds.max.z << "]},\n";
        std::size_t totalMemoryBytes = labeler.Bucket().TotalMemoryBytes();
        if (const auto* mc = dynamic_cast<const MeshChunkLayout*>(layout.get())) {
            totalMemoryBytes += mc->MemoryBytes();
        }
        bucket << "  \"totalMemoryBytes\": " << totalMemoryBytes << ",\n";
        bucket << "  \"slots\": [\n";
        const std::span<const std::string> labels = labeler.Bucket().Labels();
        const std::span<const std::uint16_t> ids = labeler.Bucket().EntrantIds();
        for (std::size_t i = 0; i < labels.size(); ++i) {
            bucket << "    {\"slot\": " << i << ", \"label\": \"" << JsonEscape(labels[i])
                   << "\", \"entrantId\": " << ids[i] << "}"
                   << (i + 1 == labels.size() ? "\n" : ",\n");
        }
        bucket << "  ],\n  \"excluded\": [\n";
        bool first = true;
        for (const nosp::spatial::BucketEntry& entry : labeler.Bucket().Entries()) {
            if (entry.status == nosp::spatial::ExportStatus::Ok) continue;
            if (!first) bucket << ",\n";
            first = false;
            bucket << "    {\"label\": \"" << JsonEscape(entry.label) << "\", \"entrantId\": "
                   << entry.entrantId << ", \"status\": \""
                   << (entry.status == nosp::spatial::ExportStatus::Uncounted ? "uncounted"
                                                                              : "not_applicable")
                   << "\", \"reason\": \"" << JsonEscape(entry.reason) << "\"}";
        }
        bucket << "\n  ]\n}\n";
    }
    {
        std::ofstream manifest(options.out / "manifest.json", std::ios::trunc);
        manifest << "{\n";
        manifest << "  \"tool\": \"nosp_partitioner_gradient\",\n";
        if (options.pairs) {
            manifest << "  \"recordsVersion\": 2,\n  \"pairs\": true,\n  \"pairsLadders\": \"ladders.json\",\n";
        }
        manifest << "  \"stage\": \"variant collection (Gate 1 inputs)\",\n";
        manifest << "  \"variant\": \"" << options.variant << "\",\n";
        if (options.variant == "mesh-chunks") {
            manifest << "  \"k\": " << chunkK << ",\n";
        }
        if (options.variant == "frustum-cells") {
            manifest << "  \"tiles\": " << cellCfg.tiles << ",\n  \"slices\": " << cellCfg.slices
                     << ",\n  \"spacing\": \"" << spacingName << "\",\n"
                     << "  \"logSliceEpsilon\": " << nosp::spatial::kLogSliceEpsilon << ",\n"
                     << "  \"overheadBooking\": \"one root test per ray-segment restart and per cell "
                        "query after the first, one object test per duplicate visible object; moved "
                        "from every slot's count to the cell's overhead (net cost unchanged)\",\n";
        }
        std::uint64_t rayRestarts = 0, cullRestarts = 0, duplicates = 0, missing = 0, extra = 0,
                      posesWithMissing = 0, hitMismatches = 0;
        for (const GradientPoseRecord& record : records) {
            rayRestarts += record.rayRestarts;
            cullRestarts += record.cullRestarts;
            duplicates += record.duplicateVisible;
            missing += record.unionMissing;
            extra += record.unionExtra;
            posesWithMissing += (record.unionMissing > 0) ? 1u : 0u;
            hitMismatches += record.rayHitMismatches;
        }
        manifest << "  \"diagnostics\": {\"rayRestarts\": " << rayRestarts
                 << ", \"cullRestarts\": " << cullRestarts
                 << ", \"duplicateVisible\": " << duplicates
                 << ", \"unionMissingTotal\": " << missing
                 << ", \"unionExtraTotal\": " << extra
                 << ", \"posesWithUnionMissing\": " << posesWithMissing
                 << ", \"rayHitMismatches\": " << hitMismatches
                 << ", \"table\": \"union_vs_full.csv\"},\n";
        manifest << "  \"threads\": " << workers << ",\n";
        manifest << "  \"focusWorkload\": \"" << options.workload << "\",\n";
        manifest << "  \"workloadsCounted\": [\"W_ray\", \"W_cull\"],\n";
        manifest << "  \"workloadsCountedNote\": \"both workloads are always counted in the same "
                    "pass and stored separately; --workload only selects what the report focuses on\",\n";
        manifest << "  \"depthLevels\": [";
        for (std::size_t i = 0; i < config.radiusScales.size(); ++i) {
            manifest << config.radiusScales[i] << (i + 1 == config.radiusScales.size() ? "" : ", ");
        }
        manifest << "],\n";
        manifest << "  \"directions\": " << config.directions << ",\n";
        manifest << "  \"rays\": " << config.rays << ",\n";
        manifest << "  \"rayGrid\": \"" << config.rays << "x" << config.rays << "\",\n";
        manifest << "  \"lookOffsetsDeg\": [";
        for (std::size_t i = 0; i < config.lookOffsetsDeg.size(); ++i) {
            manifest << config.lookOffsetsDeg[i] << (i + 1 == config.lookOffsetsDeg.size() ? "" : ", ");
        }
        manifest << "],\n  \"lookAzimuths\": " << config.lookAzimuths << ",\n";
        manifest << "  \"seed\": " << config.seed << ",\n";
        manifest << "  \"sliceRange\": \""
                 << (config.sliceRange == GradientConfig::SliceRange::Exact ? "exact" : "sphere") << "\",\n";
        manifest << "  \"weights\": {\"ct\": " << config.ct << ", \"ci\": " << config.ci
                 << ", \"cn\": " << config.cn << ", \"co\": " << config.co << "},\n";
        manifest << "  \"mesh\": \"" << JsonEscape(loaded.path) << "\",\n";
        manifest << "  \"meshHashFnv1a\": " << HashTriangles(triangles) << ",\n";
        manifest << "  \"triangles\": " << triangles.size() << ",\n";
        manifest << "  \"poses\": " << records.size() << ",\n";
        manifest << "  \"cellsPerPose\": " << layout->CellCount() << ",\n";
        manifest << "  \"slots\": " << labeler.SlotCount() << ",\n";
        manifest << "  \"rayTraces\": " << records.size() * config.rays * config.rays *
                                             labeler.SlotCount() << ",\n";
        manifest << "  \"collectionSeconds\": " << seconds << ",\n";
        manifest << "  \"recordsCrc32\": " << crc << ",\n";
        manifest << "  \"recordsBytes\": " << bytes.size() << ",\n";
        manifest << "  \"notImplementedInThisStage\": [\"Model 4 training\", \"StructureSwitchController\", "
                    "\"GradientSwitchIndex\", \"scripted-path switch rate (needs runtime-inference-replay-runner)\", "
                    "\"orientation ablation run\", \"weight-ratio sweep\", \".nospgrad container framing\"],\n";
        manifest << "  \"recordsFile\": \"records.bin\"\n}\n";
    }

    if (options.pairs) {
        std::ofstream lad(options.out / "ladders.json", std::ios::trunc);
        lad << "{\n  \"recordsVersion\": 2,\n  \"smoke\": " << (options.smoke ? "true" : "false")
            << ",\n  \"entrants\": [\n";
        for (std::size_t e = 0; e < pairPlan.ladders.size(); ++e) {
            const nosp::spatial::EntrantLadder& l = pairPlan.ladders[e];
            lad << "    {\"entrantId\": " << l.entrantId << ", \"name\": \""
                << nosp::spatial::EntrantName(l.entrantId) << "\", \"knob\": \""
                << nosp::spatial::DepthKnobName(l.knob) << "\", \"defaultRung\": " << l.defaultRung
                << ", \"reason\": \"" << JsonEscape(l.reason) << "\", \"rungs\": [";
            for (std::size_t r = 0; r < l.rungs.size(); ++r) {
                const nosp::spatial::DepthRung& rung = l.rungs[r];
                lad << "{\"requested\": " << rung.requested << ", \"effectiveDepth\": "
                    << rung.effectiveDepth << ", \"collapsedIntoPrevious\": "
                    << (rung.collapsedIntoPrevious ? "true" : "false") << "}"
                    << (r + 1 == l.rungs.size() ? "" : ", ");
            }
            lad << "]}" << (e + 1 == pairPlan.ladders.size() ? "\n" : ",\n");
        }
        lad << "  ],\n  \"slots\": [\n";
        for (std::size_t s = 0; s < pairPlan.specs.size(); ++s) {
            lad << "    {\"slot\": " << s << ", \"label\": \"" << JsonEscape(pairPlan.specs[s].label)
                << "\", \"entrantId\": " << pairPlan.specs[s].entrantId << ", \"rung\": "
                << pairPlan.slotRung[s] << ", \"requested\": " << pairPlan.slotRequested[s]
                << ", \"effectiveDepth\": " << pairPlan.slotEffective[s] << ", \"defaultRung\": "
                << (pairPlan.slotDefault[s] ? "true" : "false") << "}"
                << (s + 1 == pairPlan.specs.size() ? "\n" : ",\n");
        }
        lad << "  ],\n  \"excluded\": [\n";
        for (std::size_t i = 0; i < pairPlan.excluded.size(); ++i) {
            lad << "    \"" << JsonEscape(pairPlan.excluded[i]) << "\""
                << (i + 1 == pairPlan.excluded.size() ? "\n" : ",\n");
        }
        lad << "  ]\n}\n";
    }

    std::cout << "collected " << records.size() << " poses x " << layout->CellCount() << " cell(s) x "
              << labeler.SlotCount() << " slot(s); both workloads counted; "
              << seconds << " s\n";
    std::cout << "bucket: " << labeler.SlotCount() << " slots, "
              << labeler.Bucket().TotalMemoryBytes() << " bytes; "
              << labeler.Bucket().Entries().size() - labeler.SlotCount()
              << " entrant(s) excluded with a reason (see bucket_table.json)\n";
    return 0;
}

[[nodiscard]] int RunCollection(const Options& options) {
    if (options.variant == "mesh-chunks" && options.chunks.size() > 1) {
        for (std::uint32_t k : options.chunks) {
            Options sub = options;
            sub.out = options.out / ("k" + std::to_string(k));
            int rc = RunSingleCollection(sub, k);
            if (rc != 0) return rc;
        }
        return 0;
    }
    const std::uint32_t k = options.chunks.empty() ? 2u : options.chunks.front();
    return RunSingleCollection(options, k);
}

/// Read one collected directory back into the in-memory form the tournament wants.
struct LoadedVariant {
    std::string name;
    RecordHeader header{};
    std::vector<GradientPoseRecord> records;
    std::vector<std::string> slotLabels;
    bool ok = false;
};

[[nodiscard]] LoadedVariant LoadRecords(const fs::path& dir, const std::string& name) {
    LoadedVariant loaded;
    loaded.name = name;

    const fs::path file = dir / "records.bin";
    std::ifstream in(file, std::ios::binary);
    if (!in) {
        std::cerr << "missing " << file << "\n";
        return loaded;
    }
    in.seekg(0, std::ios::end);
    const std::streamoff size = in.tellg();
    in.seekg(0);
    if (size < static_cast<std::streamoff>(sizeof(RecordHeader) + sizeof(std::uint32_t))) {
        std::cerr << file << " is too small to be a record stream\n";
        return loaded;
    }
    std::vector<unsigned char> bytes(static_cast<std::size_t>(size));
    in.read(reinterpret_cast<char*>(bytes.data()), size);
    if (!in) {
        std::cerr << "short read on " << file << "\n";
        return loaded;
    }

    std::uint32_t stored = 0;
    std::memcpy(&stored, bytes.data() + bytes.size() - sizeof(std::uint32_t), sizeof(stored));
    if (Crc32(bytes.data(), bytes.size() - sizeof(std::uint32_t)) != stored) {
        std::cerr << file << ": CRC32 mismatch — the file is truncated or was edited\n";
        return loaded;
    }

    std::memcpy(&loaded.header, bytes.data(), sizeof(RecordHeader));
    if (std::memcmp(loaded.header.magic, kMagic, sizeof(kMagic)) != 0) {
        std::cerr << file << ": bad magic\n";
        return loaded;
    }
    if (loaded.header.version != 1) {
        std::cerr << file << ": records version " << loaded.header.version
                  << " is not readable by --tournament (pair slots: use --depth-audit)\n";
        return loaded;
    }
    if (loaded.header.slotCount > kMaxSlots || loaded.header.levelCount > kMaxLevels) {
        std::cerr << file << ": header claims more slots/levels than the layout allows\n";
        return loaded;
    }

    for (std::size_t i = 0; i < loaded.header.slotCount; ++i) {
        loaded.slotLabels.emplace_back(loaded.header.slotLabels[i]);
    }

    const std::size_t perPose = sizeof(PoseRecordDisk) +
                                loaded.header.cellCount * loaded.header.slotCount * sizeof(CellCountsDisk) +
                                loaded.header.cellCount * sizeof(CellCountsDisk) +
                                2 * loaded.header.cellCount * sizeof(CellLabelDisk);
    const std::size_t payload = bytes.size() - sizeof(std::uint32_t) - sizeof(RecordHeader);
    if (perPose == 0 || payload != perPose * loaded.header.poseCount) {
        std::cerr << file << ": payload size does not match poseCount x per-pose size "
                  << "(payload " << payload << ", expected " << perPose * loaded.header.poseCount << ")\n";
        return loaded;
    }

    const unsigned char* cursor = bytes.data() + sizeof(RecordHeader);
    loaded.records.reserve(loaded.header.poseCount);
    for (std::uint32_t p = 0; p < loaded.header.poseCount; ++p) {
        GradientPoseRecord record;
        PoseRecordDisk disk{};
        std::memcpy(&disk, cursor, sizeof(disk));
        cursor += sizeof(disk);

        record.cameraPosition = { disk.posX, disk.posY, disk.posZ };
        record.cameraTarget = { disk.targetX, disk.targetY, disk.targetZ };
        record.distance = disk.distance;
        record.depthLevel = disk.depthLevel;
        record.lookOffsetIdx = disk.lookOffsetIdx;
        record.lookAzimuthIdx = disk.lookAzimuthIdx;
        record.poseId = disk.poseId;

        record.counts.resize(loaded.header.cellCount * loaded.header.slotCount);
        for (CellCounts& c : record.counts) {
            CellCountsDisk d{};
            std::memcpy(&d, cursor, sizeof(d));
            cursor += sizeof(d);
            c = CellCounts{ d.rayNodeTests, d.rayTriTests, d.cullNodeTests, d.cullObjectTests };
        }
        record.overhead.resize(loaded.header.cellCount);
        for (CellCounts& c : record.overhead) {
            CellCountsDisk d{};
            std::memcpy(&d, cursor, sizeof(d));
            cursor += sizeof(d);
            c = CellCounts{ d.rayNodeTests, d.rayTriTests, d.cullNodeTests, d.cullObjectTests };
        }
        record.ray.resize(loaded.header.cellCount);
        for (CellLabel& l : record.ray) {
            CellLabelDisk d{};
            std::memcpy(&d, cursor, sizeof(d));
            cursor += sizeof(d);
            l = CellLabel{ d.winner, d.tieMask, d.marginPct, d.oracleCost };
        }
        record.cull.resize(loaded.header.cellCount);
        for (CellLabel& l : record.cull) {
            CellLabelDisk d{};
            std::memcpy(&d, cursor, sizeof(d));
            cursor += sizeof(d);
            l = CellLabel{ d.winner, d.tieMask, d.marginPct, d.oracleCost };
        }
        loaded.records.push_back(std::move(record));
    }

    loaded.ok = true;
    return loaded;
}

[[nodiscard]] int RunTournament(const Options& options) {
    if (options.tournamentDirs.empty()) {
        std::cerr << "--tournament needs at least one collected directory\n";
        return 1;
    }

    std::vector<fs::path> dirsToLoad;
    for (const fs::path& dir : options.tournamentDirs) {
        if (fs::exists(dir / "records.bin")) {
            dirsToLoad.push_back(dir);
        } else if (fs::is_directory(dir)) {
            bool foundSub = false;
            std::vector<fs::path> subs;
            for (const auto& entry : fs::directory_iterator(dir)) {
                if (entry.is_directory() && fs::exists(entry.path() / "records.bin")) {
                    subs.push_back(entry.path());
                    foundSub = true;
                }
            }
            std::sort(subs.begin(), subs.end());
            for (const auto& s : subs) dirsToLoad.push_back(s);
            if (!foundSub) {
                dirsToLoad.push_back(dir);
            }
        } else {
            dirsToLoad.push_back(dir);
        }
    }

    std::vector<LoadedVariant> loaded;
    for (const fs::path& dir : dirsToLoad) {
        LoadedVariant variant = LoadRecords(dir, dir.filename().string());
        if (!variant.ok) return 1;
        loaded.push_back(std::move(variant));
    }

    std::vector<nosp::spatial::TournamentVariant> variants;
    variants.reserve(loaded.size());
    for (LoadedVariant& lv : loaded) {
        nosp::spatial::TournamentVariant tv{};
        tv.name = lv.name;
        tv.cellCount = lv.header.cellCount;
        tv.slotCount = lv.header.slotCount;
        tv.memoryBytes = 0; // filled below from the bucket table when available
        tv.slotLabels = std::span<const std::string>(lv.slotLabels);
        tv.records = std::span<const GradientPoseRecord>(lv.records);
        tv.config.ct = lv.header.ct;
        tv.config.ci = lv.header.ci;
        tv.config.cn = lv.header.cn;
        tv.config.co = lv.header.co;
        for (std::size_t i = 0; i < lv.header.levelCount && i < kMaxLevels; ++i) {
            tv.config.radiusScales.push_back(lv.header.radiusScales[i]);
        }
        variants.push_back(tv);
    }

    // Whole-view baseline: refused (exit 1), never silently ignored, unless it
    // covers exactly the same poses with exactly the same bucket and mesh.
    LoadedVariant baseline;
    if (!options.baselineDir.empty()) {
        baseline = LoadRecords(options.baselineDir, options.baselineDir.filename().string());
        if (!baseline.ok) return 1;
        if (baseline.header.variant != static_cast<std::uint32_t>(GradientVariant::WholeView) ||
            baseline.header.cellCount != 1) {
            std::cerr << "--baseline must be a whole-view collection (1 cell)\n";
            return 1;
        }
        for (std::size_t v = 0; v < variants.size(); ++v) {
            const LoadedVariant& lv = loaded[v];
            bool same = lv.header.poseCount == baseline.header.poseCount &&
                        lv.header.slotCount == baseline.header.slotCount &&
                        lv.header.meshHash == baseline.header.meshHash &&
                        lv.slotLabels == baseline.slotLabels;
            for (std::size_t i = 0; same && i < lv.records.size(); ++i) {
                const GradientPoseRecord& a = lv.records[i];
                const GradientPoseRecord& b = baseline.records[i];
                same = std::memcmp(&a.cameraPosition, &b.cameraPosition, sizeof(Vector3)) == 0 &&
                       std::memcmp(&a.cameraTarget, &b.cameraTarget, sizeof(Vector3)) == 0 &&
                       a.depthLevel == b.depthLevel;
            }
            if (!same) {
                std::cerr << "--baseline " << options.baselineDir << " does not cover the same poses, "
                          << "bucket and mesh as " << dirsToLoad[v] << "; refusing to compare\n";
                return 1;
            }
            variants[v].baseline = std::span<const GradientPoseRecord>(baseline.records);
            variants[v].baselineCellCount = 1;
        }
    }

    // Sum the exported-tree memory from each directory's bucket table so the
    // memory column is a measured number, not a re-derivation.
    for (std::size_t i = 0; i < variants.size(); ++i) {
        std::ifstream table(dirsToLoad[i] / "bucket_table.json");
        std::string text((std::istreambuf_iterator<char>(table)), std::istreambuf_iterator<char>());
        const std::string key = "\"totalMemoryBytes\":";
        const std::size_t at = text.find(key);
        if (at != std::string::npos) {
            variants[i].memoryBytes = static_cast<std::size_t>(std::stoull(text.substr(at + key.size())));
        }
    }

    const nosp::spatial::Gate1Result result = nosp::spatial::RunGate1(variants);

    std::error_code ec;
    fs::create_directories(options.out, ec);
    if (ec) {
        std::cerr << "cannot create output directory " << options.out << ": " << ec.message() << "\n";
        return 1;
    }
    {
        std::ofstream md(options.out / "tournament.md", std::ios::trunc);
        md << nosp::spatial::Gate1Markdown(variants, result);
    }
    {
        std::ofstream js(options.out / "tournament.json", std::ios::trunc);
        js << nosp::spatial::Gate1Json(variants, result);
    }

    std::cout << nosp::spatial::Gate1Markdown(variants, result);
    return 0;
}

/// --depth-audit DIR: Gate D (plan Stage 2 Item 3) over a records v2 directory,
/// once per workload. Reads only records.bin (raw counters), so the verdict is
/// recomputed from what the collection stored and nothing else.
[[nodiscard]] int RunDepthAuditMode(const Options& options) {
    const fs::path dir = options.depthAuditDir;
    const fs::path file = fs::is_directory(dir) ? dir / "records.bin" : dir;
    const fs::path outDir = options.out.empty() ? (fs::is_directory(dir) ? dir : dir.parent_path())
                                                : options.out;
    std::ifstream in(file, std::ios::binary);
    if (!in) {
        std::cerr << "missing " << file << "\n";
        return 1;
    }
    std::vector<unsigned char> bytes((std::istreambuf_iterator<char>(in)), std::istreambuf_iterator<char>());
    if (bytes.size() < sizeof(RecordHeader) + sizeof(std::uint32_t)) {
        std::cerr << file << " is too small to be a record stream\n";
        return 1;
    }
    std::uint32_t stored = 0;
    std::memcpy(&stored, bytes.data() + bytes.size() - sizeof(stored), sizeof(stored));
    if (Crc32(bytes.data(), bytes.size() - sizeof(stored)) != stored) {
        std::cerr << file << ": CRC32 mismatch - the file is truncated or was edited\n";
        return 1;
    }
    std::uint32_t version = 0;
    std::memcpy(&version, bytes.data() + sizeof(kMagic), sizeof(version));
    if (std::memcmp(bytes.data(), kMagic, sizeof(kMagic)) != 0) {
        std::cerr << file << ": bad magic\n";
        return 1;
    }
    if (version != v2::kVersionPairs) {
        std::cerr << file << ": records version " << version
                  << " has no pair slots; --depth-audit needs a --pairs collection (version 2)\n";
        return 1;
    }
    if (bytes.size() < sizeof(v2::RecordHeaderV2) + sizeof(stored)) {
        std::cerr << file << " is too small to be a v2 record stream\n";
        return 1;
    }
    v2::RecordHeaderV2 h{};
    std::memcpy(&h, bytes.data(), sizeof(h));
    if (h.slotCount == 0 || h.slotCount > v2::kMaxPairSlots || h.cellCount == 0 ||
        h.entrantCount == 0 || h.entrantCount > v2::kMaxEntrants) {
        std::cerr << file << ": header counts are zero or exceed the layout limits\n";
        return 1;
    }
    const std::size_t perPose = sizeof(PoseRecordDisk) +
        (static_cast<std::size_t>(h.cellCount) * h.slotCount + h.cellCount) * sizeof(CellCountsDisk) +
        2u * static_cast<std::size_t>(h.cellCount) * sizeof(CellLabelDisk) +
        2u * static_cast<std::size_t>(h.cellCount) * h.entrantCount;
    const std::size_t payload = bytes.size() - sizeof(stored) - sizeof(h);
    if (payload % perPose != 0 || payload / perPose != h.poseCount) {
        std::cerr << file << ": payload size does not match poseCount x per-pose size\n";
        return 1;
    }

    std::error_code ec;
    fs::create_directories(outDir, ec);
    if (ec) {
        std::cerr << "cannot create output directory " << outDir << ": " << ec.message() << "\n";
        return 1;
    }

    const std::string name = (fs::is_directory(dir) ? dir : dir.parent_path()).filename().string();
    const unsigned char* base = bytes.data() + sizeof(h);
    for (int w = 0; w < 2; ++w) {
        const bool ray = (w == 0);
        nosp::spatial::DepthAuditInput input;
        input.name = name;
        input.workload = ray ? GradientWorkload::RayTraversal : GradientWorkload::FrustumCulling;
        for (std::uint32_t s = 0; s < h.slotCount; ++s) {
            nosp::spatial::DepthAuditSlot slot;
            slot.entrantId = h.slotEntrantIds[s];
            slot.rung = h.slotRung[s];
            slot.isDefaultRung = (h.slotFlags[s] & v2::kSlotFlagDefaultRung) != 0;
            slot.memoryBytes = static_cast<std::size_t>(h.slotMemoryBytes[s]);
            input.slots.push_back(slot);
        }
        input.cells.reserve(static_cast<std::size_t>(h.poseCount) * h.cellCount);
        for (std::uint32_t p = 0; p < h.poseCount; ++p) {
            const unsigned char* rec = base + perPose * p;
            PoseRecordDisk pose{};
            std::memcpy(&pose, rec, sizeof(pose));
            const unsigned char* counts = rec + sizeof(PoseRecordDisk);
            const unsigned char* overhead = counts + static_cast<std::size_t>(h.cellCount) * h.slotCount * sizeof(CellCountsDisk);
            for (std::uint32_t c = 0; c < h.cellCount; ++c) {
                CellCountsDisk ov{};
                std::memcpy(&ov, overhead + c * sizeof(CellCountsDisk), sizeof(ov));
                nosp::spatial::DepthAuditCell cell;
                cell.depthLevel = pose.depthLevel;
                cell.poseId = pose.poseId;
                cell.cost.resize(h.slotCount);
                for (std::uint32_t s = 0; s < h.slotCount; ++s) {
                    CellCountsDisk d{};
                    std::memcpy(&d, counts + (static_cast<std::size_t>(c) * h.slotCount + s) * sizeof(CellCountsDisk), sizeof(d));
                    // Same arithmetic as BlockCost in PartitionerGradientLabeler.cpp.
                    if (ray) {
                        cell.cost[s] = h.ct * static_cast<double>(d.rayNodeTests + ov.rayNodeTests) +
                                       h.ci * static_cast<double>(d.rayTriTests + ov.rayTriTests);
                    } else {
                        cell.cost[s] = h.cn * static_cast<double>(d.cullNodeTests + ov.cullNodeTests) +
                                       h.co * static_cast<double>(d.cullObjectTests + ov.cullObjectTests);
                    }
                }
                input.cells.push_back(std::move(cell));
            }
        }
        const nosp::spatial::DepthAuditResult result = nosp::spatial::RunDepthAudit(input);
        const char* tag = ray ? "W_ray" : "W_cull";
        {
            std::ofstream md(outDir / (std::string("depth_audit_") + tag + ".md"), std::ios::trunc);
            md << nosp::spatial::DepthAuditMarkdown(input, result);
        }
        {
            std::ofstream js(outDir / (std::string("depth_audit_") + tag + ".json"), std::ios::trunc);
            js << nosp::spatial::DepthAuditJson(input, result);
        }
        std::cout << nosp::spatial::DepthAuditMarkdown(input, result) << "\n";
    }
    return 0;
}

} // namespace

int main(int argc, char** argv) {
    Options options;
    if (!ParseArgs(argc, argv, options)) {
        return 1;
    }
    if (!options.depthAuditDir.empty()) {
        return RunDepthAuditMode(options);
    }
    if (options.out.empty()) {
        std::cerr << "--out DIR is required\n";
        return 1;
    }
    return options.tournament ? RunTournament(options) : RunCollection(options);
}
