// ComparisonHarness runner: see include/nosp/benchmark/ComparisonHarness.hpp for
// the contract. Headless: no InitWindow, no rlgl, no GPU.

// Windows headers must come first in this translation unit: <windows.h> declares
// Rectangle / CloseWindow / ShowCursor, which clash with raylib (DEPENDENCIES.md §3a).
// NOGDI and NOUSER drop those; the thread-affinity API needed here is kernel32.
#ifdef _WIN32
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#ifndef NOMINMAX
#define NOMINMAX
#endif
#ifndef NOGDI
#define NOGDI
#endif
#ifndef NOUSER
#define NOUSER
#endif
#include <windows.h>
#endif

#include "nosp/benchmark/ComparisonHarness.hpp"

#include "nosp/neural/GradientReplay.hpp"
#include "nosp/render/FrustumExtractor.hpp"
#include "nosp/spatial/GradientSwitchIndex.hpp"
#include "nosp/spatial/IndexiconAdapters.hpp"
#include "nosp/spatial/DominantAxisIndex.hpp"
#include "nosp/spatial/OracleSplitPredictor.hpp"
#include "nosp/spatial/PCAOrientedIndex.hpp"
#include "nosp/spatial/SpatialIndex.hpp" // BruteForce, UniformGrid, Octree, BVH

#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <cstring>
#include <exception>
#include <numeric>
#include <random>
#include <stdexcept>
#include <utility>

namespace nosp::benchmark {

namespace {

using Clock = std::chrono::steady_clock;

double MicrosBetween(Clock::time_point start, Clock::time_point finish) noexcept {
    return std::chrono::duration<double, std::micro>(finish - start).count();
}

/// Two-pointer diff of two ascending id sequences. Returns the number of ids in
/// exactly one of them; when the output pointers are non-null, the differing ids
/// are appended to them (failure path only; the counting call allocates nothing).
std::size_t DiffSorted(std::span<const std::size_t> a, std::span<const std::size_t> b,
                       std::vector<std::size_t>* onlyInA, std::vector<std::size_t>* onlyInB) {
    std::size_t i = 0;
    std::size_t j = 0;
    std::size_t difference = 0;
    while (i < a.size() && j < b.size()) {
        if (a[i] == b[j]) {
            ++i;
            ++j;
        } else if (a[i] < b[j]) {
            ++difference;
            if (onlyInA != nullptr) onlyInA->push_back(a[i]);
            ++i;
        } else {
            ++difference;
            if (onlyInB != nullptr) onlyInB->push_back(b[j]);
            ++j;
        }
    }
    for (; i < a.size(); ++i) {
        ++difference;
        if (onlyInA != nullptr) onlyInA->push_back(a[i]);
    }
    for (; j < b.size(); ++j) {
        ++difference;
        if (onlyInB != nullptr) onlyInB->push_back(b[j]);
    }
    return difference;
}

/// Fills every statistic of `result` from its queryTimesUs. Runs after timing.
void FillQueryStats(BackendBenchmark& result) {
    const std::vector<double>& samples = result.queryTimesUs;
    if (samples.empty()) return;

    const double count = static_cast<double>(samples.size());
    double sum = 0.0;
    for (double sample : samples) sum += sample;
    result.meanQueryUs = sum / count;

    double squaredDeviation = 0.0;
    for (double sample : samples) {
        const double deviation = sample - result.meanQueryUs;
        squaredDeviation += deviation * deviation;
    }
    result.stdDevQueryUs = std::sqrt(squaredDeviation / count);

    std::vector<double> sorted = samples;
    std::sort(sorted.begin(), sorted.end());
    const std::size_t n = sorted.size();
    result.medianQueryUs = (n % 2 == 1) ? sorted[n / 2] : 0.5 * (sorted[n / 2 - 1] + sorted[n / 2]);

    const double rank = 0.95 * static_cast<double>(n - 1);
    const auto lower = static_cast<std::size_t>(std::floor(rank));
    const auto upper = static_cast<std::size_t>(std::ceil(rank));
    const double fraction = rank - static_cast<double>(lower);
    result.p95QueryUs = sorted[lower] + (sorted[upper] - sorted[lower]) * fraction;
}

/// Pins the calling thread for the lifetime of the object and restores the
/// previous affinity mask on destruction. Only the Windows build does anything.
class ThreadPin {
public:
    ThreadPin(bool requested, std::size_t cpu) {
        if (!requested) {
            status_ = AffinityStatus::NotRequested;
            return;
        }
#ifdef _WIN32
        constexpr std::size_t kMaskBits = sizeof(DWORD_PTR) * 8;
        if (cpu >= kMaskBits) {
            status_ = AffinityStatus::Failed;
            return;
        }
        const DWORD_PTR mask = DWORD_PTR{ 1 } << cpu;
        const DWORD_PTR previous = SetThreadAffinityMask(GetCurrentThread(), mask);
        if (previous == 0) {
            status_ = AffinityStatus::Failed;
        } else {
            previous_ = previous;
            status_ = AffinityStatus::Pinned;
        }
#else
        (void)cpu;
        status_ = AffinityStatus::Unsupported;
#endif
    }

    ~ThreadPin() {
#ifdef _WIN32
        if (status_ == AffinityStatus::Pinned) {
            SetThreadAffinityMask(GetCurrentThread(), previous_);
        }
#endif
    }

    ThreadPin(const ThreadPin&) = delete;
    ThreadPin& operator=(const ThreadPin&) = delete;

    [[nodiscard]] AffinityStatus Status() const noexcept { return status_; }

private:
#ifdef _WIN32
    DWORD_PTR previous_ = 0;
#endif
    AffinityStatus status_ = AffinityStatus::NotRequested;
};

/// Factory helper: default-constructed backend of type Index.
template <class Index>
BackendFactory MakeFactory(const char* name) {
    return BackendFactory{
        name,
        [] () -> std::unique_ptr<nosp::spatial::SpatialIndex> { return std::make_unique<Index>(); }
    };
}

/// Per-backend working state for one RunComparison call.
struct BackendSlot {
    std::unique_ptr<nosp::spatial::SpatialIndex> index;
    std::vector<std::size_t> visible; ///< Reused Query output (reserved to the object count)
    BackendBenchmark result;
};

/// One scheduled bounds change: instance `id` takes the value `bounds`. The
/// update phase builds one list per repetition; the oracle and every backend
/// consume the identical list, in order.
struct BoundsUpdate {
    std::size_t id = 0;
    BoundingBox bounds{};
};

/// Offset in [-step, step) from one raw mt19937 draw. The 32-bit output is read
/// as a fraction in [0, 1), so the value is identical across standard libraries.
float SeededOffset(std::mt19937& rng, float step) {
    const double unit = static_cast<double>(rng()) / 4294967296.0;
    return static_cast<float>((2.0 * unit - 1.0) * static_cast<double>(step));
}

/// Offset magnitude for one update: a tenth of the largest extent of the
/// scene's union box, so moves scale with the scene and are large enough to
/// change visibility. Zero for an empty scene.
float UpdateStep(std::span<const BoundingBox> instances) {
    if (instances.empty()) return 0.0f;
    Vector3 lo = instances.front().min;
    Vector3 hi = instances.front().max;
    for (const BoundingBox& box : instances) {
        lo.x = std::min(lo.x, box.min.x);
        lo.y = std::min(lo.y, box.min.y);
        lo.z = std::min(lo.z, box.min.z);
        hi.x = std::max(hi.x, box.max.x);
        hi.y = std::max(hi.y, box.max.y);
        hi.z = std::max(hi.z, box.max.z);
    }
    const float extent = std::max({ hi.x - lo.x, hi.y - lo.y, hi.z - lo.z });
    return 0.1f * extent;
}

/// Draws one repetition's moves into `updates` (reserved once by the caller; no
/// growth here) and advances `working`, the cumulative box state, by the same
/// moves. Per move the raw draws are: id = raw % n, then dx, dy, dz. `working`
/// must be non-empty.
void BuildRepetitionUpdates(std::vector<BoundsUpdate>& updates, std::vector<BoundingBox>& working,
                            std::size_t count, unsigned updateSeed, std::size_t repetition,
                            float step) {
    updates.clear();
    const auto seed = static_cast<std::mt19937::result_type>(
        updateSeed + static_cast<unsigned>(repetition));
    std::mt19937 rng(seed);
    const std::size_t n = working.size();
    for (std::size_t k = 0; k < count; ++k) {
        const std::size_t id = static_cast<std::size_t>(rng()) % n;
        const float dx = SeededOffset(rng, step);
        const float dy = SeededOffset(rng, step);
        const float dz = SeededOffset(rng, step);
        BoundingBox& box = working[id];
        box.min.x += dx;
        box.min.y += dy;
        box.min.z += dz;
        box.max.x += dx;
        box.max.y += dy;
        box.max.z += dz;
        updates.push_back(BoundsUpdate{ id, box });
    }
}

/// FNV-1a over the bit pattern of every box coordinate: a cheap fingerprint of
/// the scene state so two runs can be shown to have moved the same boxes.
std::uint64_t SceneChecksum(std::span<const BoundingBox> boxes) {
    std::uint64_t hash = 1469598103934665603ull;
    const auto mixFloat = [&hash](float value) {
        std::uint32_t bits = 0;
        std::memcpy(&bits, &value, sizeof bits);
        for (int shift = 0; shift < 32; shift += 8) {
            hash ^= (bits >> shift) & 0xFFu;
            hash *= 1099511628211ull;
        }
    };
    for (const BoundingBox& box : boxes) {
        mixFloat(box.min.x);
        mixFloat(box.min.y);
        mixFloat(box.min.z);
        mixFloat(box.max.x);
        mixFloat(box.max.y);
        mixFloat(box.max.z);
    }
    return hash;
}

/// Sorts the backend's visible ids (Query order is unspecified) and diffs them
/// against the oracle's. A mismatch is counted, and recorded while under the
/// cap. Runs outside every timed window; allocates only on the failure path.
void CheckFrame(BackendSlot& slot, std::span<const std::size_t> expected, const Camera3D& camera,
                std::size_t repetition, std::size_t viewIndex, bool afterUpdate,
                std::size_t maxRecords, HarnessReport& report) {
    std::sort(slot.visible.begin(), slot.visible.end());
    const std::span<const std::size_t> actual = slot.visible;
    if (DiffSorted(expected, actual, nullptr, nullptr) == 0) return;

    ++slot.result.parityMismatches;
    if (afterUpdate) ++slot.result.postUpdateParityMismatches;
    ++report.parityFailureCount;
    if (report.parityFailures.size() < maxRecords) {
        ParityFailure failure;
        failure.backend = slot.result.name;
        failure.repetition = repetition;
        failure.viewIndex = viewIndex;
        failure.position = camera.position;
        failure.target = camera.target;
        failure.afterUpdate = afterUpdate;
        DiffSorted(expected, actual, &failure.onlyInOracle, &failure.onlyInBackend);
        report.parityFailures.push_back(std::move(failure));
    }
}

} // namespace

std::vector<BackendFactory> RegisterDefaultBackends() {
    using namespace nosp::spatial;
    std::vector<BackendFactory> backends;
    backends.reserve(9);
    backends.push_back(MakeFactory<BruteForceIndex>("BruteForce"));
    backends.push_back(MakeFactory<UniformGridIndex>("UniformGrid"));
    backends.push_back(MakeFactory<OctreeIndex>("Octree"));
    backends.push_back(MakeFactory<BVHIndex>("BVH"));
    backends.push_back(MakeFactory<PCAOrientedIndex>("PCAOriented"));
    // NOSPNeuralIndex is not registered: it refuses SetView() without an
    // injected predictor, and the harness calls SetView() on every view-dependent
    // backend. The dominant-axis baseline stands in until an oracle or model
    // predictor is wired (neural-index-real-predictor, oracle-predictor-and-benchmark).
    backends.push_back(MakeFactory<DominantAxisIndex>("DominantAxis"));
    backends.push_back(MakeFactory<IndexiconKDTreeIndex>("IndexiconKDTree"));
    backends.push_back(MakeFactory<IndexiconQuadtreeIndex>("IndexiconQuadtree"));
    backends.push_back(MakeFactory<IndexiconRTreeMBRIndex>("IndexiconRTreeMBR"));
    return backends;
}

namespace {

/// GradientSwitchIndex + the harness's view hook (see MakeGradientSwitchFactory).
class GradientSwitchBackend final : public nosp::spatial::SpatialIndex, public nosp::spatial::IViewDependent {
public:
    GradientSwitchBackend(const nosp::neural::GradientReplaySetup& setup, const nosp::neural::SwitchConfig& cfg)
        : shellRadii_(setup.shellRadii),
          index_(setup.bucket, std::make_unique<nosp::neural::LookupStructurePredictor>(setup.table), cfg) {
        const BoundingBox& d = index_.Bucket().DomainBounds();
        centre_ = Vector3{ (d.min.x + d.max.x) * 0.5f, (d.min.y + d.max.y) * 0.5f, (d.min.z + d.max.z) * 0.5f };
    }

    void Build(std::span<const BoundingBox> objects) override {
        const auto own = index_.Bucket().ObjectBoxes();
        bool same = objects.size() == own.size();
        for (std::size_t i = 0; same && i < own.size(); ++i) {
            same = std::memcmp(&objects[i], &own[i], sizeof(BoundingBox)) == 0;
        }
        if (!same) {
            throw std::invalid_argument(
                "GradientSwitch: the instance set is not the boxes of the triangles the bucket was built over");
        }
    }
    void Update(std::size_t, const BoundingBox&) override {
        throw std::logic_error("GradientSwitch: the bucket is static (no Update)");
    }
    void Query(const nosp::spatial::Frustum& f, std::vector<std::size_t>& out) const override { index_.Query(f, out); }
    std::size_t MemoryUsage() const override { return index_.MemoryUsage(); }
    const char* Name() const noexcept override { return index_.Name(); }

    void SetView(const Camera3D& camera) override {
        const float dx = camera.position.x - centre_.x, dy = camera.position.y - centre_.y,
                    dz = camera.position.z - centre_.z;
        const std::uint8_t level = nosp::neural::DepthLevelForDistance(std::sqrt(dx * dx + dy * dy + dz * dz), shellRadii_);
        index_.SetView(camera, level);
    }
    void SetSplit(const SpatialSplit&) override {} // no split plane: the slot is the structure

private:
    std::vector<float> shellRadii_;
    nosp::spatial::GradientSwitchIndex index_;
    Vector3 centre_{};
};

} // namespace

BackendFactory MakeGradientSwitchFactory(std::shared_ptr<const nosp::neural::GradientReplaySetup> setup,
                                         std::uint32_t hysteresisK, float marginThreshold) {
    if (!setup || setup->exitCode != 0) {
        throw std::invalid_argument("MakeGradientSwitchFactory: setup is null or was refused");
    }
    nosp::neural::SwitchConfig cfg;
    cfg.hysteresis.consecutiveFrameThreshold = hysteresisK;
    cfg.marginThreshold = marginThreshold;
    BackendFactory factory;
    factory.name = "GradientSwitch";
    factory.make = [setup, cfg]() -> std::unique_ptr<nosp::spatial::SpatialIndex> {
        return std::make_unique<GradientSwitchBackend>(*setup, cfg);
    };
    return factory;
}

BackendFactory MakeNOSPOracleFactory(std::shared_ptr<const nosp::spatial::InstanceLabelSet> labels) {
    BackendFactory factory;
    factory.name = "NOSPOracle";
    factory.make = [labels]() -> std::unique_ptr<nosp::spatial::SpatialIndex> {
        return std::make_unique<nosp::spatial::NOSPOracleIndex>(labels);
    };
    return factory;
}

std::vector<std::size_t> ShuffledBackendOrder(std::size_t backendCount, unsigned shuffleSeed,
                                              std::size_t repetition) {
    std::vector<std::size_t> order(backendCount);
    std::iota(order.begin(), order.end(), std::size_t{ 0 });
    // Hand-written Fisher-Yates over raw mt19937 output: std::shuffle and
    // std::uniform_int_distribution are not specified bit-for-bit, so this keeps
    // the order identical across standard libraries.
    const auto seed = static_cast<std::mt19937::result_type>(
        shuffleSeed + static_cast<unsigned>(repetition));
    std::mt19937 rng(seed);
    for (std::size_t i = backendCount; i > 1; --i) {
        const auto j = static_cast<std::size_t>(rng() % i);
        std::swap(order[i - 1], order[j]);
    }
    return order;
}

HarnessReport RunComparison(const HarnessConfig& config,
                            std::span<const BackendFactory> backends,
                            std::span<const BoundingBox> instances,
                            std::span<const Camera3D> views) {
    HarnessReport report;
    report.objectCount = instances.size();
    report.viewpointCount = views.size();
    report.backendCount = backends.size();
    report.repetitions = std::max<std::size_t>(config.repetitions, 1);
    report.warmupFrames = config.warmupFrames;
    report.shuffleSeed = config.shuffleSeed;

    // Pin for the whole run; the guard restores the mask when this function returns.
    const ThreadPin pin(config.pinThread, config.pinCpu);
    report.affinityStatus = pin.Status();

    // One Frustum per view, shared by the oracle and every backend. Cameras do
    // not move during the update phase, so these stay valid for the whole run.
    std::vector<nosp::spatial::Frustum> frusta;
    frusta.reserve(views.size());
    for (const Camera3D& camera : views) {
        frusta.push_back(nosp::render::MakeFrustumFromCamera(
            camera, config.aspect, config.nearDist, config.farDist));
    }

    // Update-phase state, reserved once. `working` is the cumulative box state
    // that the oracle and every backend are moved to; `updates` holds one
    // repetition's moves. Both stay empty when the phase is off.
    const bool updatesEnabled = config.updateCount > 0 && !instances.empty();
    const float updateStep = updatesEnabled ? UpdateStep(instances) : 0.0f;
    std::vector<BoundingBox> working;
    std::vector<BoundsUpdate> updates;
    if (updatesEnabled) {
        working.assign(instances.begin(), instances.end());
        updates.reserve(config.updateCount);
    }

    // Oracle: BruteForceIndex built here, independent of the factories.
    nosp::spatial::BruteForceIndex oracle;
    oracle.Build(instances);
    std::vector<std::vector<std::size_t>> oracleIds(views.size());
    for (std::size_t v = 0; v < views.size(); ++v) {
        oracleIds[v].reserve(instances.size());
        oracle.QuerySorted(frusta[v], oracleIds[v]);
        if (oracleIds[v].empty()) {
            ++report.emptyViewpoints;
        } else {
            ++report.nonEmptyViewpoints;
        }
    }

    // Build every backend once, outside any query timing.
    const std::size_t sampleCapacity = views.size() * report.repetitions;
    std::vector<BackendSlot> slots(backends.size());
    for (std::size_t b = 0; b < backends.size(); ++b) {
        BackendSlot& slot = slots[b];
        slot.index = backends[b].make();
        if (!slot.index) {
            throw std::invalid_argument("RunComparison: factory '" + backends[b].name +
                                        "' returned no index");
        }
        slot.visible.reserve(instances.size());
        slot.result.queryTimesUs.reserve(sampleCapacity);
        slot.result.name = slot.index->Name();
        slot.result.isOracle =
            dynamic_cast<const nosp::spatial::BruteForceIndex*>(slot.index.get()) != nullptr;

        const auto start = Clock::now();
        slot.index->Build(instances);
        const auto finish = Clock::now();
        slot.result.buildTimeUs = MicrosBetween(start, finish);
        slot.result.memoryUsageBytes = slot.index->MemoryUsage();
    }

    report.repetitionOrders.reserve(report.repetitions);
    report.parityFailures.reserve(config.maxParityFailures);

    for (std::size_t repetition = 0; repetition < report.repetitions; ++repetition) {
        const std::vector<std::size_t> order =
            ShuffledBackendOrder(backends.size(), config.shuffleSeed, repetition);
        report.repetitionOrders.push_back(order);

        // Phase 1: query pass against the scene as it stands. Each backend is
        // timed and parity-checked against the oracle in that same state.
        for (const std::size_t b : order) {
            BackendSlot& slot = slots[b];
            if (views.empty()) continue;

            // Warm-up: untimed, cycling through the views so caches and any
            // view-dependent state are primed the same way the timed pass sees them.
            for (std::size_t w = 0; w < config.warmupFrames; ++w) {
                const std::size_t v = w % views.size();
                PrepareBackendForView(*slot.index, views[v]);
                slot.visible.clear();
                slot.index->Query(frusta[v], slot.visible);
            }

            for (std::size_t v = 0; v < views.size(); ++v) {
                // Outside the timed window: view-dependent repartition.
                PrepareBackendForView(*slot.index, views[v]);

                slot.visible.clear();
                const auto start = Clock::now();
                slot.index->Query(frusta[v], slot.visible);
                const auto finish = Clock::now();
                slot.result.queryTimesUs.push_back(MicrosBetween(start, finish));
                slot.result.totalVisible += slot.visible.size();

                // Parity after timing.
                CheckFrame(slot, oracleIds[v], views[v], repetition, v, false,
                           config.maxParityFailures, report);
            }
        }

        if (!updatesEnabled) continue;

        // Phase 2: update. The same moves go to the oracle and to every backend,
        // so every structure is moved to an identical scene; the oracle is then
        // re-queried so each backend's re-check runs against the updated truth.
        BuildRepetitionUpdates(updates, working, config.updateCount, config.updateSeed,
                               repetition, updateStep);
        for (const BoundsUpdate& update : updates) {
            oracle.Update(update.id, update.bounds);
        }
        for (std::size_t v = 0; v < views.size(); ++v) {
            oracleIds[v].clear();
            oracle.QuerySorted(frusta[v], oracleIds[v]);
        }

        for (const std::size_t b : order) {
            BackendSlot& slot = slots[b];
            if (!slot.result.updateSupported) continue;

            // Timed: only the Update() calls. A throw is recorded, not propagated.
            bool applied = true;
            const auto start = Clock::now();
            try {
                for (const BoundsUpdate& update : updates) {
                    slot.index->Update(update.id, update.bounds);
                    ++slot.result.updateCalls;
                }
            } catch (const std::exception&) {
                applied = false;
            }
            const auto finish = Clock::now();
            slot.result.updateTimeUs += MicrosBetween(start, finish);
            if (!applied) {
                slot.result.updateSupported = false;
                continue;
            }

            // Untimed re-check on every view against the updated oracle.
            for (std::size_t v = 0; v < views.size(); ++v) {
                PrepareBackendForView(*slot.index, views[v]);
                slot.visible.clear();
                slot.index->Query(frusta[v], slot.visible);
                CheckFrame(slot, oracleIds[v], views[v], repetition, v, true,
                           config.maxParityFailures, report);
            }
        }
    }

    report.updateCount = updatesEnabled ? config.updateCount * report.repetitions : 0;
    report.sceneChecksum = SceneChecksum(updatesEnabled
                                             ? std::span<const BoundingBox>(working)
                                             : instances);

    report.backends.reserve(slots.size());
    for (BackendSlot& slot : slots) {
        FillQueryStats(slot.result);
        slot.result.parityPassed = (slot.result.parityMismatches == 0);
        if (!slot.result.parityPassed) report.parityPassed = false;
        report.backends.push_back(std::move(slot.result));
    }
    return report;
}

} // namespace nosp::benchmark
