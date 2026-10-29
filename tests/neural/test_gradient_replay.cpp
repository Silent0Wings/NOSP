// Tests for the gradient predictor path of nosp_runtime_replay (backlog
// `partitioner-gradient`, sub-task switch-controller-and-index): neural/GradientReplay.
//
// A tiny records.bin is GENERATED here (the on-disk layout of nosp_partitioner_gradient,
// mirrored from StructureSwitchController.cpp) over a synthetic mesh, with the slot
// table taken from the default bucket, so no collection run is needed.
//
//  ok_ray / ok_cull          setup exit 0; replay rows cover every frame; switch count is
//                            non-zero on an orbit with K=1 and zero on the static path
//  switches_match_rows       telemetry.switches == number of `switched` rows
//  cull_query_agrees         GradientSwitchIndex::Query count == counted visible count
//  deterministic             two runs -> identical CSVs
//  refuse_slot_label         a renamed slot label  -> exit 4
//  refuse_entrant_id         a changed entrant id  -> exit 4
//  refuse_slot_count         one slot fewer        -> exit 4
//  refuse_mesh               different mesh hash   -> exit 4
//  refuse_multi_cell         cellCount 2           -> exit 4
//  refuse_missing / corrupt  no file, bad CRC      -> exit 2
//  harness_gradient_switch   the ComparisonHarness factory: parity vs the oracle on the
//                            bucket's own boxes, a foreign instance set refused at Build

#include "nosp/benchmark/ComparisonHarness.hpp"
#include "nosp/math/Crc32.hpp"
#include "nosp/neural/GradientReplay.hpp"
#include "nosp/spatial/OptimalSliceEvaluator.hpp"
#include "nosp/camera/OrbitRig.hpp"

#include <cmath>
#include <memory>
#include <stdexcept>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <string>
#include <vector>

using namespace nosp;
using namespace nosp::neural;
namespace fs = std::filesystem;

namespace {

int g_failures = 0;
int g_checks = 0;

#define CHECK(cond)                                                              \
    do {                                                                         \
        ++g_checks;                                                              \
        if (!(cond)) {                                                           \
            ++g_failures;                                                        \
            std::fprintf(stderr, "FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond); \
        }                                                                        \
    } while (0)

// ---- mirror of the records.bin layout (src/tools/PartitionerGradientMain.cpp) ----
constexpr std::size_t kMaxSlots = 16;
constexpr std::size_t kMaxLevels = 8;
#pragma pack(push, 1)
struct HeaderDisk {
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
struct PoseDisk {
    float posX, posY, posZ;
    float targetX, targetY, targetZ;
    float distance;
    std::uint8_t depthLevel;
    std::uint8_t lookOffsetIdx;
    std::uint16_t lookAzimuthIdx;
    std::uint32_t poseId;
};
struct CountsDisk {
    std::uint64_t a, b, c, d;
};
struct LabelDisk {
    std::uint16_t winner;
    std::uint32_t tieMask;
    float marginPct;
    double oracleCost;
};
#pragma pack(pop)

struct Lcg {
    std::uint32_t state;
    float Next() {
        state = state * 1664525u + 1013904223u;
        return static_cast<float>(state >> 8) / static_cast<float>(1u << 24) * 2.0f - 1.0f;
    }
};

std::vector<spatial::Triangle> MakeMesh(std::uint32_t count) {
    Lcg rng{ 777u };
    std::vector<spatial::Triangle> tris;
    for (std::uint32_t t = 0; t < count; ++t) {
        const Vector3 c{ rng.Next(), rng.Next(), rng.Next() };
        spatial::Triangle tri{};
        tri.v0 = Vector3{ c.x + 0.1f * rng.Next(), c.y + 0.1f * rng.Next(), c.z + 0.1f * rng.Next() };
        tri.v1 = Vector3{ c.x + 0.1f * rng.Next(), c.y + 0.1f * rng.Next(), c.z + 0.1f * rng.Next() };
        tri.v2 = Vector3{ c.x + 0.1f * rng.Next(), c.y + 0.1f * rng.Next(), c.z + 0.1f * rng.Next() };
        tris.push_back(tri);
    }
    return tris;
}

struct RecordsKnobs {
    std::uint32_t cellCount = 1;
    int slotDelta = 0;               // header slotCount - real slot count (negative: fewer)
    int renameSlot = -1;             // slot whose label gets a suffix
    int changeEntrant = -1;          // slot whose entrant id is bumped
    std::uint64_t meshHashXor = 0;   // flips the mesh hash
    bool corruptCrc = false;
};

/// Writes a records.bin over `tris` labelled on the default bucket. Poses sit on two
/// shells around the mesh centre in 12 directions; the ray winner of pose p is p % slots
/// and the cull winner (p + 1) % slots, so both workloads give an alternating label.
void WriteRecords(const fs::path& file, std::span<const spatial::Triangle> tris, const RecordsKnobs& k) {
    const spatial::PartitionerBucket bucket =
        spatial::PartitionerBucket::Build(tris, spatial::PartitionerBucket::DefaultSpecs(), spatial::PartitionConfig{});
    const std::uint32_t slots = bucket.Size();
    const BoundingBox b = spatial::OptimalSliceEvaluator::ComputeSceneBounds(tris);
    const Vector3 c{ (b.min.x + b.max.x) * 0.5f, (b.min.y + b.max.y) * 0.5f, (b.min.z + b.max.z) * 0.5f };
    const float autoR = camera::OrbitRig::AutoRadius(b, 45.0f, 1.15f);
    const float scales[2] = { 0.8f, 1.6f };
    const std::uint32_t directions = 12;

    HeaderDisk h{};
    std::memcpy(h.magic, "NSPGRD01", 8);
    h.version = 1;
    h.variant = 0;
    h.cellCount = k.cellCount;
    h.slotCount = static_cast<std::uint32_t>(static_cast<int>(slots) + k.slotDelta);
    h.poseCount = directions * 2;
    h.levelCount = 2;
    h.ct = 1.0;
    h.ci = 1.2;
    h.cn = 1.0;
    h.co = 1.0;
    h.meshHash = RecordsMeshHash(tris) ^ k.meshHashXor;
    h.radiusScales[0] = scales[0];
    h.radiusScales[1] = scales[1];
    for (std::uint32_t s = 0; s < slots && s < kMaxSlots; ++s) {
        std::string label = bucket.Labels()[s];
        if (static_cast<int>(s) == k.renameSlot) label += "-x";
        std::snprintf(h.slotLabels[s], sizeof(h.slotLabels[s]), "%s", label.c_str());
        h.slotEntrantIds[s] = static_cast<std::uint16_t>(bucket.EntrantIds()[s] + (static_cast<int>(s) == k.changeEntrant ? 1 : 0));
    }

    std::vector<unsigned char> bytes(sizeof(h));
    std::memcpy(bytes.data(), &h, sizeof(h));
    const std::uint32_t sc = h.slotCount;
    for (std::uint32_t level = 0; level < 2; ++level) {
        for (std::uint32_t d = 0; d < directions; ++d) {
            const std::uint32_t p = level * directions + d;
            const double golden = 2.399963229728653;
            const double y = 1.0 - 2.0 * (d + 0.5) / directions;
            const double r = std::sqrt(1.0 - y * y);
            const float R = autoR * scales[level];
            PoseDisk pose{};
            pose.posX = c.x + R * float(r * std::cos(golden * d));
            pose.posY = c.y + R * float(y);
            pose.posZ = c.z + R * float(r * std::sin(golden * d));
            pose.targetX = c.x;
            pose.targetY = c.y;
            pose.targetZ = c.z;
            pose.distance = R;
            pose.depthLevel = static_cast<std::uint8_t>(level);
            pose.poseId = p;
            const auto* pr = reinterpret_cast<const unsigned char*>(&pose);
            bytes.insert(bytes.end(), pr, pr + sizeof(pose));
            bytes.insert(bytes.end(), std::size_t(k.cellCount) * sc * sizeof(CountsDisk) + k.cellCount * sizeof(CountsDisk), 0);
            for (int workload = 0; workload < 2; ++workload) {
                for (std::uint32_t cell = 0; cell < k.cellCount; ++cell) {
                    LabelDisk l{};
                    l.winner = static_cast<std::uint16_t>((p + workload) % sc);
                    const auto* lr = reinterpret_cast<const unsigned char*>(&l);
                    bytes.insert(bytes.end(), lr, lr + sizeof(l));
                }
            }
        }
    }
    std::uint32_t crc = nosp::math::Crc32(bytes.data(), bytes.size());
    if (k.corruptCrc) crc ^= 0xDEADBEEFu;
    const auto* cr = reinterpret_cast<const unsigned char*>(&crc);
    bytes.insert(bytes.end(), cr, cr + sizeof(crc));
    std::ofstream o(file, std::ios::binary);
    o.write(reinterpret_cast<const char*>(bytes.data()), static_cast<std::streamsize>(bytes.size()));
}

ReplayConfig Cfg(ReplayPath path, std::uint32_t frames = 60) {
    ReplayConfig c;
    c.path = path;
    c.frames = frames;
    c.rayGrid = 16;
    return c;
}

} // namespace

int main() {
    const std::vector<spatial::Triangle> tris = MakeMesh(240);
    const fs::path dir = fs::temp_directory_path() / "nosp_gradient_replay_test";
    fs::create_directories(dir);
    const fs::path good = dir / "records.bin";
    WriteRecords(good, tris, RecordsKnobs{});

    for (const auto workload : { spatial::GradientWorkload::RayTraversal, spatial::GradientWorkload::FrustumCulling }) {
        const bool cull = workload == spatial::GradientWorkload::FrustumCulling;
        const GradientReplaySetup setup = PrepareGradientReplay(tris, good, workload);
        CHECK(setup.exitCode == 0);
        if (setup.exitCode != 0) {
            std::fprintf(stderr, "setup refused: %s\n", setup.error.c_str());
            continue;
        }
        CHECK(setup.bucket.Size() >= 2);
        SwitchConfig k1;
        k1.hysteresis.consecutiveFrameThreshold = 1;

        // ok: an orbit with K=1 switches; the static path never does.
        const GradientReplayRun orbit = RunGradientReplay(tris, Cfg(ReplayPath::FastOrbit), setup, k1);
        CHECK(orbit.rows.size() == 60 && orbit.extra.size() == 60);
        CHECK(orbit.telemetry.switches > 0);
        std::uint64_t switchedRows = 0;
        for (const GradientReplayRow& e : orbit.extra) {
            switchedRows += e.switched;
            CHECK(e.activeSlot < setup.bucket.Size());
            CHECK(!e.queryMismatch);
        }
        CHECK(switchedRows == orbit.telemetry.switches); // switches_match_rows (1 cell)
        for (const ReplayRow& r : orbit.rows) {
            CHECK(r.costTree > 0.0f && r.costSah > 0.0f);
            CHECK(!r.rebuildRan && r.inferenceRan);
        }
        const GradientReplayRun still = RunGradientReplay(tris, Cfg(ReplayPath::Static), setup, k1);
        CHECK(still.telemetry.switches == 0);
        CHECK(still.slotsUsed == 1);

        // K=3 hysteresis never switches more than K=1 on the same path.
        const GradientReplayRun k3 = RunGradientReplay(tris, Cfg(ReplayPath::FastOrbit), setup, SwitchConfig{});
        CHECK(k3.telemetry.switches <= orbit.telemetry.switches);

        // deterministic
        const GradientReplayRun again = RunGradientReplay(tris, Cfg(ReplayPath::FastOrbit), setup, k1);
        CHECK(ReplayCsv(again.rows) == ReplayCsv(orbit.rows));
        CHECK(GradientReplayCsv(again) == GradientReplayCsv(orbit));
        std::printf("%s: orbit switches %llu (K=3: %llu), slots used %u, static switches %llu\n", cull ? "cull" : "ray",
                    (unsigned long long)orbit.telemetry.switches, (unsigned long long)k3.telemetry.switches,
                    orbit.slotsUsed, (unsigned long long)still.telemetry.switches);
    }

    // refusals
    struct Case { const char* name; RecordsKnobs knobs; int exitCode; };
    RecordsKnobs rename; rename.renameSlot = 1;
    RecordsKnobs entrant; entrant.changeEntrant = 1;
    RecordsKnobs fewer; fewer.slotDelta = -1;
    RecordsKnobs mesh; mesh.meshHashXor = 1;
    RecordsKnobs cells; cells.cellCount = 2;
    RecordsKnobs crc; crc.corruptCrc = true;
    const Case cases[] = { { "slot_label", rename, 4 }, { "entrant_id", entrant, 4 }, { "slot_count", fewer, 4 },
                           { "mesh", mesh, 4 },         { "multi_cell", cells, 4 },   { "corrupt_crc", crc, 2 } };
    for (const Case& c : cases) {
        const fs::path f = dir / (std::string("bad_") + c.name + ".bin");
        WriteRecords(f, tris, c.knobs);
        const GradientReplaySetup s = PrepareGradientReplay(tris, f, spatial::GradientWorkload::RayTraversal);
        CHECK(s.exitCode == c.exitCode);
        CHECK(!s.error.empty());
        std::printf("refuse %-12s exit %d: %s\n", c.name, s.exitCode, s.error.c_str());
    }
    const GradientReplaySetup missing = PrepareGradientReplay(tris, dir / "nope.bin", spatial::GradientWorkload::RayTraversal);
    CHECK(missing.exitCode == 2);

    // ComparisonHarness registration
    {
        auto setup = std::make_shared<GradientReplaySetup>(
            PrepareGradientReplay(tris, good, spatial::GradientWorkload::FrustumCulling));
        CHECK(setup->exitCode == 0);
        const std::vector<BoundingBox> boxes(setup->bucket.ObjectBoxes().begin(), setup->bucket.ObjectBoxes().end());
        benchmark::HarnessConfig hc;
        hc.repetitions = 2;
        hc.warmupFrames = 2;
        hc.updateCount = 0;
        hc.orbitRadius = 0.0f;
        std::vector<Camera3D> views;
        const BoundingBox bb = spatial::OptimalSliceEvaluator::ComputeSceneBounds(tris);
        const float R = camera::OrbitRig::AutoRadius(bb, 45.0f, 1.15f);
        for (int v = 0; v < 8; ++v) {
            Camera3D cam{};
            const float a = 0.8f * float(v);
            cam.position = Vector3{ R * std::cos(a), 0.3f * R, R * std::sin(a) };
            cam.target = Vector3{ 0.0f, 0.0f, 0.0f };
            cam.up = Vector3{ 0.0f, 1.0f, 0.0f };
            cam.fovy = 45.0f;
            cam.projection = CAMERA_PERSPECTIVE;
            views.push_back(cam);
        }
        std::vector<benchmark::BackendFactory> backends = benchmark::RegisterDefaultBackends();
        const std::size_t defaults = backends.size();
        backends.push_back(benchmark::MakeGradientSwitchFactory(setup, 1));
        const benchmark::HarnessReport rep = benchmark::RunComparison(hc, backends, boxes, views);
        CHECK(rep.backends.size() == defaults + 1);
        CHECK(rep.backends.back().name == "GradientSwitch");
        CHECK(rep.backends.back().parityPassed);
        CHECK(rep.parityPassed);
        // default registry is untouched
        CHECK(benchmark::RegisterDefaultBackends().size() == defaults);
        // a foreign instance set is refused at Build
        const benchmark::BackendFactory f = benchmark::MakeGradientSwitchFactory(setup);
        auto idx = f.make();
        std::vector<BoundingBox> other = boxes;
        other.pop_back();
        bool threw = false;
        try { idx->Build(other); } catch (const std::invalid_argument&) { threw = true; }
        CHECK(threw);
        CHECK(setup->exitCode == 0);
        bool badSetup = false;
        try { (void)benchmark::MakeGradientSwitchFactory(nullptr); } catch (const std::invalid_argument&) { badSetup = true; }
        CHECK(badSetup);
        std::printf("harness: GradientSwitch parity %s (%zu backends)\n", rep.backends.back().parityPassed ? "ok" : "FAIL",
                    rep.backends.size());
    }

    std::error_code ec;
    fs::remove_all(dir, ec);
    std::printf("gradient_replay: %d checks, %d failures\n", g_checks, g_failures);
    return g_failures == 0 ? 0 : 1;
}
