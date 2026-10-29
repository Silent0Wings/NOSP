// Tests for the kNN prototype predictor path of nosp_runtime_replay (backlog
// `knn-proto-runtime-replay-predictor`): neural/KnnProtoReplay.
//
// A tiny .nospknn is GENERATED here over a synthetic mesh (prototypes on the replay orbit,
// winner bin by azimuth half), so no collection run is needed.
//
//  ok_fast_orbit      setup exit 0; one row per frame; both bins used; builds only on bin changes
//  static_one_build   a static camera builds exactly one tree
//  all_miss           distMax 0 -> every frame a miss, tree = SAH, cost ratio exactly 1
//  deterministic      two runs -> identical CSVs
//  refuse_missing     no file                 -> exit 2
//  refuse_corrupt     flipped payload byte    -> exit 2 (CRC)
//  refuse_stale_mesh  file for another mesh   -> exit 4
//  bin_matches_plane  a hit frame builds the plane DecodePlaneBin(bin) names (axis / offset columns)

#include "nosp/neural/KnnProtoReplay.hpp"
#include "nosp/neural/ValidityRadiusMap.hpp"
#include "nosp/spatial/OptimalSliceEvaluator.hpp"
#include "nosp/spatial/PlaneBinCodec.hpp"

#include <cmath>
#include <cstdint>
#include <cstdio>
#include <filesystem>
#include <fstream>
#include <iterator>
#include <limits>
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

struct Lcg {
    std::uint32_t s;
    float Next() {
        s = s * 1664525u + 1013904223u;
        return float(s >> 8) / float(1u << 24);
    }
};

std::vector<spatial::Triangle> MakeMesh(std::uint32_t count, std::uint32_t seed) {
    Lcg rng{ seed };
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

constexpr std::uint16_t kBinA = 12;       // axis 0, offset 12/50
constexpr std::uint16_t kBinB = 51 + 25;  // axis 1, offset 25/50
constexpr float kInf = std::numeric_limits<float>::infinity();

/// Prototypes on the replay orbit every 15 degrees (elevation 20): azimuth < 180 -> kBinA, else kBinB.
std::vector<KnnPrototype> MakePrototypes(std::span<const spatial::Triangle> tris) {
    const BoundingBox bounds = spatial::OptimalSliceEvaluator::ComputeSceneBounds(tris);
    const Vector3 c{ 0.5f * (bounds.min.x + bounds.max.x), 0.5f * (bounds.min.y + bounds.max.y),
                     0.5f * (bounds.min.z + bounds.max.z) };
    const float dx = bounds.max.x - bounds.min.x, dy = bounds.max.y - bounds.min.y, dz = bounds.max.z - bounds.min.z;
    const float radius = 0.5f * std::sqrt(dx * dx + dy * dy + dz * dz);
    ReplayConfig cfg;
    cfg.path = ReplayPath::FastOrbit;  // az = 30 + 3 * frame
    std::vector<KnnPrototype> out;
    for (std::uint32_t f = 0; f < 120; f += 5) {  // 15 degree steps
        float az = 0.0f;
        const Camera3D cam = ReplayCamera(bounds, cfg, f, &az, nullptr);
        KnnPrototype p;
        p.key = MakePoseKey(cam.position, c, radius);
        const float azn = std::fmod(az, 360.0f);
        p.planeBin = azn < 180.0f ? kBinA : kBinB;
        p.costs.fill(kInf);
        p.costs[p.planeBin] = 10.0f;
        p.sah = 20.0f;
        p.sourceRecordId = f;
        out.push_back(p);
    }
    return out;
}

KnnGateThresholds Thresholds(float distMax) {
    KnnGateThresholds t;
    t.k = 3;
    t.agreeMin = 0.5f;
    t.marginMin = 0.5f;
    t.distMax = distMax;
    return t;
}

void WriteProtos(const fs::path& file, std::span<const spatial::Triangle> tris, std::uint64_t hashXor,
                 float distMax = kInf) {
    const KnnPrototypeSolver solver(MakePrototypes(tris), Thresholds(distMax), ComputeMeshHash(tris) ^ hashXor, 1u);
    solver.Save(file);
}

} // namespace

int main() {
    const fs::path dir = fs::temp_directory_path() / "nosp_knn_proto_replay_test";
    std::error_code ec;
    fs::remove_all(dir, ec);
    fs::create_directories(dir);
    const std::vector<spatial::Triangle> tris = MakeMesh(240, 777u);
    const BoundingBox bounds = spatial::OptimalSliceEvaluator::ComputeSceneBounds(tris);

    const fs::path good = dir / "good.nospknn";
    WriteProtos(good, tris, 0);

    {  // ok_fast_orbit + bin_matches_plane
        const KnnProtoReplaySetup setup = PrepareKnnProtoReplay(tris, good);
        CHECK(setup.exitCode == 0);
        CHECK(setup.solver && setup.solver->Size() == 24);
        ReplayConfig cfg;
        cfg.path = ReplayPath::FastOrbit;
        cfg.frames = 120;
        cfg.rayGrid = 8;
        const KnnProtoReplayRun run = RunKnnProtoReplay(tris, cfg, setup);
        CHECK(run.rows.size() == 120 && run.extra.size() == 120);
        CHECK(run.hits + run.misses == 120);
        CHECK(run.hits > 90);
        CHECK(run.distinctBins == 2);
        // builds happen only when the live bin changes (and after misses)
        std::uint32_t changes = 0, prev = 0xFFFFu;
        for (std::size_t i = 0; i < run.extra.size(); ++i) {
            const KnnProtoReplayRow& e = run.extra[i];
            CHECK(run.rows[i].cacheHit == e.hit);
            CHECK(run.rows[i].inferenceRan == !e.hit);
            CHECK(run.rows[i].rebuildRan == e.binChanged);
            if (e.hit && e.bin != prev) ++changes;
            if (e.hit) prev = e.bin;
            if (!e.hit) prev = 0xFFFFu;
            if (e.binChanged && !e.degenerate) {
                const spatial::SplitPlane want = spatial::DecodePlaneBin(spatial::PlaneBin{ e.bin }, bounds);
                CHECK(run.rows[i].axis == int(spatial::PlaneBinAxis(spatial::PlaneBin{ e.bin })));
                CHECK(std::fabs(run.rows[i].offset - float(spatial::PlaneBinOffsetIndex(spatial::PlaneBin{ e.bin })) / 50.0f) < 1e-6f);
                CHECK(want.d >= bounds.min.x - 1.0f);
            }
        }
        CHECK(run.rebuilds == changes);
        CHECK(run.rebuilds >= 2);
        for (const ReplayRow& r : run.rows) CHECK(std::isfinite(r.costTree) && r.costTree > 0.0f && r.costSah > 0.0f);
        const ReplaySummary sum = Summarize(cfg, run.rows);
        CHECK(sum.inferences == run.misses);
        CHECK(sum.cacheHits == run.hits);
        CHECK(!KnnProtoReplayMarkdown(setup, std::span<const ReplaySummary>(&sum, 1),
                                      std::span<const KnnProtoReplayRun>(&run, 1), good.string()).empty());
        std::printf("knn_proto_replay: fast_orbit hits %u misses %u builds %u bins %u\n", run.hits, run.misses,
                    run.rebuilds, run.distinctBins);
    }

    {  // static_one_build
        const KnnProtoReplaySetup setup = PrepareKnnProtoReplay(tris, good);
        ReplayConfig cfg;
        cfg.path = ReplayPath::Static;
        cfg.frames = 30;
        cfg.rayGrid = 8;
        const KnnProtoReplayRun run = RunKnnProtoReplay(tris, cfg, setup);
        CHECK(run.hits == 30 && run.misses == 0);
        CHECK(run.rebuilds == 1 && run.distinctBins == 1);
    }

    {  // all_miss
        const fs::path f = dir / "miss.nospknn";
        WriteProtos(f, tris, 0, 0.0f);
        const KnnProtoReplaySetup setup = PrepareKnnProtoReplay(tris, f);
        CHECK(setup.exitCode == 0);
        ReplayConfig cfg;
        cfg.path = ReplayPath::SlowOrbit;
        cfg.frames = 20;
        cfg.rayGrid = 8;
        const KnnProtoReplayRun run = RunKnnProtoReplay(tris, cfg, setup);
        CHECK(run.hits == 0 && run.misses == 20 && run.rebuilds == 0);
        for (const ReplayRow& r : run.rows) CHECK(r.costTree == r.costSah && r.inferenceRan && !r.rebuildRan);
    }

    {  // deterministic
        const KnnProtoReplaySetup setup = PrepareKnnProtoReplay(tris, good);
        ReplayConfig cfg;
        cfg.path = ReplayPath::Teleport;
        cfg.frames = 60;
        cfg.rayGrid = 8;
        const KnnProtoReplayRun a = RunKnnProtoReplay(tris, cfg, setup);
        const KnnProtoReplayRun b = RunKnnProtoReplay(tris, cfg, setup);
        CHECK(ReplayCsv(a.rows) == ReplayCsv(b.rows));
        CHECK(KnnProtoReplayCsv(a) == KnnProtoReplayCsv(b));
    }

    {  // refusals
        CHECK(PrepareKnnProtoReplay(tris, dir / "missing.nospknn").exitCode == 2);

        const fs::path corrupt = dir / "corrupt.nospknn";
        std::vector<char> bytes;
        {
            std::ifstream in(good, std::ios::binary);
            bytes.assign(std::istreambuf_iterator<char>(in), std::istreambuf_iterator<char>());
        }
        bytes[bytes.size() / 2] = char(bytes[bytes.size() / 2] ^ 0x5A);
        {
            std::ofstream o(corrupt, std::ios::binary);
            o.write(bytes.data(), std::streamsize(bytes.size()));
        }
        const KnnProtoReplaySetup c = PrepareKnnProtoReplay(tris, corrupt);
        CHECK(c.exitCode == 2 && !c.error.empty());

        const fs::path stale = dir / "stale.nospknn";
        WriteProtos(stale, tris, 1u);
        const KnnProtoReplaySetup st = PrepareKnnProtoReplay(tris, stale);
        CHECK(st.exitCode == 4 && st.error.find("STALE") != std::string::npos);

        // the same file against a different mesh is stale too
        const std::vector<spatial::Triangle> other = MakeMesh(240, 4242u);
        CHECK(PrepareKnnProtoReplay(other, good).exitCode == 4);
        CHECK(PrepareKnnProtoReplay(std::span<const spatial::Triangle>{}, good).exitCode == 3);
    }

    fs::remove_all(dir, ec);
    std::printf("knn_proto_replay: %d checks, %d failures\n", g_checks, g_failures);
    return g_failures == 0 ? 0 : 1;
}
