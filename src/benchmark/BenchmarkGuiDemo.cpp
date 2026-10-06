// BenchmarkGuiDemo — live side-by-side comparison of the five spatial-index
// backends (Task 25). Runs BruteForce, UniformGrid, Octree, BVH and
// PCAOriented over one deterministic box scene every frame, times each Query
// with std::chrono::steady_clock, checks parity against the BruteForce oracle,
// and draws rolling frame-time / per-backend-latency graphs, memory bars, a
// culling meter and an interactive backend toggle UI. A --selftest mode runs
// the whole comparison headlessly (no window) so it can be verified without a
// GPU/display. A --smoke <frames> flag bounds the interactive loop to exactly
// N frames before the clean-teardown path prints the "SMOKE OK" marker.
//
// Controls:
//   mouse drag = orbit            wheel = zoom
//   1..5       = toggle backends (BruteForce, UniformGrid, Octree, BVH, PCA)
//   TAB        = cycle camera between free orbit and automatic orbit
//   +/-        = change instance count (500 .. 20000)
//   P          = pause / resume the benchmark loop
//   R          = reset statistics
//   H          = toggle the HUD overlay
//   ESC        = quit
//
// Headless contract: with --selftest present in argv this translation unit
// never calls InitWindow and never executes a raylib draw call. Every drawing
// helper additionally early-returns unless IsWindowReady() is true, so a
// headless environment can never reach the aspect/width divide-by-zero path
// that PartitionGizmoVisualizer.cpp documents.

#include "nosp/benchmark/ProfilingHooks.hpp"
#include "nosp/render/TelemetryOverlayHUD.hpp"
#include "nosp/spatial/PCAOrientedIndex.hpp"
#include "nosp/spatial/PartitionConfigSchema.hpp"
#include "nosp/spatial/SpatialIndex.hpp"

#include "raylib.h"
#include "raymath.h"

#include <algorithm>
#include <array>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <memory>
#include <random>
#include <string>
#include <vector>

using nosp::render::TelemetryMetrics;
using nosp::render::TelemetryOverlayConfig;
using nosp::render::TelemetryOverlayHUD;
using nosp::spatial::Frustum;
using nosp::spatial::SpatialIndex;

namespace {

constexpr int kScreenW = 1280;
constexpr int kScreenH = 720;
constexpr std::uint32_t kSceneSeed = 20261025u; // fixed seed: runs are reproducible
constexpr std::size_t kHistCap = 256;           // ~4 s of history at 60 FPS
constexpr std::size_t kBackendCount = 5;
constexpr std::size_t kMinInstances = 500;
constexpr std::size_t kMaxInstances = 20000;
constexpr std::size_t kInstanceStep = 500;
constexpr std::size_t kDefaultInstances = 4000;
constexpr std::size_t kFullDrawCap = 4000; // draw wire boxes up to this N, points beyond
constexpr float kNearD = 0.1f;
constexpr float kFarD = 120.0f;
constexpr float kAspect = 16.0f / 9.0f;

const Color kBackendColors[kBackendCount] = {
    GOLD, LIME, SKYBLUE, ORANGE, MAGENTA
};

// Compact labels for the cramped graph legend; the panels and the self-test
// use the backends' full Name() instead.
const char* const kShortNames[kBackendCount] = {
    "BruteForce", "UniformGrid", "Octree", "BVH", "PCA"
};

// ---------------------------------------------------------------------------
// Ring buffer (fixed capacity, preallocated; no allocation after construction)
// ---------------------------------------------------------------------------
struct RingBuffer {
    std::vector<double> buf;
    std::size_t head = 0;  ///< next write position
    std::size_t count = 0; ///< number of valid samples currently retained

    explicit RingBuffer(std::size_t cap) : buf(cap, 0.0) {}

    void Push(double v) noexcept {
        buf[head] = v;
        head = (head + 1) % buf.size();
        if (count < buf.size()) ++count;
    }
    void Clear() noexcept {
        head = 0;
        count = 0;
    }

    [[nodiscard]] std::size_t Size() const noexcept { return count; }

    /// Chronological access: At(0) is the oldest retained sample.
    [[nodiscard]] double At(std::size_t i) const noexcept {
        const std::size_t start = (head + buf.size() - count) % buf.size();
        return buf[(start + i) % buf.size()];
    }
    [[nodiscard]] double Latest() const noexcept { return count != 0 ? At(count - 1) : 0.0; }
    [[nodiscard]] double Mean() const noexcept {
        if (count == 0) return 0.0;
        double s = 0.0;
        for (std::size_t i = 0; i < count; ++i) s += At(i);
        return s / static_cast<double>(count);
    }
    [[nodiscard]] double Max() const noexcept {
        double m = 0.0;
        for (std::size_t i = 0; i < count; ++i) m = std::max(m, At(i));
        return m;
    }
    /// Nearest-rank percentile over the retained window. Copies into a fixed
    /// stack buffer so the read path stays allocation-free (rule 6: no throw).
    [[nodiscard]] double Percentile(double pct) const noexcept {
        if (count == 0) return 0.0;
        std::array<double, kHistCap> copy{};
        for (std::size_t i = 0; i < count; ++i) copy[i] = At(i);
        std::sort(copy.begin(), copy.begin() + static_cast<std::ptrdiff_t>(count));
        std::size_t idx = static_cast<std::size_t>(std::ceil(pct * static_cast<double>(count)));
        if (idx < 1) idx = 1;
        if (idx > count) idx = count;
        return copy[idx - 1];
    }
};

// ---------------------------------------------------------------------------
// One benchmarkable backend plus its live state.
// ---------------------------------------------------------------------------
struct BackendEntry {
    std::unique_ptr<SpatialIndex> index;
    bool enabled = true;
    bool built = false;
    double buildMs = 0.0;
    double lastLatencyUs = 0.0;
    std::uint64_t mismatchFrames = 0;   ///< frames whose result differed from the oracle
    std::int64_t lastMismatchDelta = 0; ///< oracle size - this size on the last mismatch
    std::size_t memoryBytes = 0;
    std::size_t lastVisible = 0;
    RingBuffer latencyUs;

    explicit BackendEntry(std::unique_ptr<SpatialIndex> idx)
        : index(std::move(idx)), latencyUs(kHistCap) {}
};

[[nodiscard]] std::array<BackendEntry, kBackendCount>
MakeBackends(const nosp::spatial::PartitionConfig& cfg) {
    std::array<BackendEntry, kBackendCount> a{
        BackendEntry(std::make_unique<nosp::spatial::BruteForceIndex>(cfg)),
        BackendEntry(std::make_unique<nosp::spatial::UniformGridIndex>(cfg)),
        BackendEntry(std::make_unique<nosp::spatial::OctreeIndex>(cfg)),
        BackendEntry(std::make_unique<nosp::spatial::BVHIndex>(cfg)),
        BackendEntry(std::make_unique<nosp::spatial::PCAOrientedIndex>(cfg)),
    };
    return a;
}

// ---------------------------------------------------------------------------
// Deterministic synthetic scene: a few dense clusters plus a scattered
// background. The clusters give the hierarchical backends structure to
// exploit; the background keeps the brute-force path honest.
// ---------------------------------------------------------------------------
[[nodiscard]] std::vector<BoundingBox> BuildScene(std::size_t n, std::uint32_t seed) {
    std::mt19937 rng(seed);
    std::uniform_real_distribution<float> unit(-1.0f, 1.0f);
    std::uniform_real_distribution<float> halfExtent(0.15f, 0.6f);

    const Vector3 centers[4] = {
        { -8.0f, 0.0f, -4.0f },
        { 6.0f, 3.0f, 5.0f },
        { -3.0f, -6.0f, 7.0f },
        { 9.0f, -4.0f, -6.0f },
    };
    constexpr float kClusterRadius = 3.0f;
    constexpr float kBackgroundExtent = 20.0f;

    std::vector<BoundingBox> boxes;
    boxes.reserve(n);
    const std::size_t clustered = (n * 7) / 10; // 70% clustered, 30% scattered

    for (std::size_t i = 0; i < n; ++i) {
        Vector3 c{};
        if (i < clustered) {
            const Vector3& k = centers[i % 4];
            c = { k.x + unit(rng) * kClusterRadius,
                  k.y + unit(rng) * kClusterRadius,
                  k.z + unit(rng) * kClusterRadius };
        } else {
            c = { unit(rng) * kBackgroundExtent,
                  unit(rng) * kBackgroundExtent,
                  unit(rng) * kBackgroundExtent };
        }
        const Vector3 e = { halfExtent(rng), halfExtent(rng), halfExtent(rng) };
        boxes.push_back({ { c.x - e.x, c.y - e.y, c.z - e.z },
                          { c.x + e.x, c.y + e.y, c.z + e.z } });
    }
    return boxes;
}

[[nodiscard]] BoundingBox ComputeSceneAabb(const std::vector<BoundingBox>& boxes) {
    BoundingBox aabb{ { 0.0f, 0.0f, 0.0f }, { 0.0f, 0.0f, 0.0f } };
    if (boxes.empty()) return aabb;
    aabb = boxes.front();
    for (const BoundingBox& b : boxes) {
        aabb.min.x = std::min(aabb.min.x, b.min.x);
        aabb.min.y = std::min(aabb.min.y, b.min.y);
        aabb.min.z = std::min(aabb.min.z, b.min.z);
        aabb.max.x = std::max(aabb.max.x, b.max.x);
        aabb.max.y = std::max(aabb.max.y, b.max.y);
        aabb.max.z = std::max(aabb.max.z, b.max.z);
    }
    return aabb;
}

// ---------------------------------------------------------------------------
// Camera <-> Frustum (own copy of the PartitionGizmoDemo helper).
// Planes use INWARD normals (inside => SignedDistance >= 0), matching
// nosp::spatial::Frustum::Intersects.
// ---------------------------------------------------------------------------
[[nodiscard]] Frustum FrustumFromCamera(const Camera3D& cam, float aspect, float nearD, float farD) {
    const Vector3 f = Vector3Normalize(Vector3Subtract(cam.target, cam.position));
    const Vector3 r = Vector3Normalize(Vector3CrossProduct(f, cam.up));
    const Vector3 u = Vector3CrossProduct(r, f);
    const float tanHalfV = tanf(cam.fovy * DEG2RAD * 0.5f);
    const float tanHalfH = tanHalfV * aspect;

    Frustum fr{};
    fr.planes[0].normal = f;
    fr.planes[0].distance = -Vector3DotProduct(f, cam.position) - nearD;
    fr.planes[1].normal = Vector3Negate(f);
    fr.planes[1].distance = Vector3DotProduct(f, cam.position) + farD;
    const Vector3 nL = Vector3Normalize(Vector3Add(r, Vector3Scale(f, tanHalfH)));
    const Vector3 nR = Vector3Normalize(Vector3Add(Vector3Negate(r), Vector3Scale(f, tanHalfH)));
    fr.planes[2].normal = nL;
    fr.planes[2].distance = -Vector3DotProduct(nL, cam.position);
    fr.planes[3].normal = nR;
    fr.planes[3].distance = -Vector3DotProduct(nR, cam.position);
    const Vector3 nB = Vector3Normalize(Vector3Add(u, Vector3Scale(f, tanHalfV)));
    const Vector3 nT = Vector3Normalize(Vector3Add(Vector3Negate(u), Vector3Scale(f, tanHalfV)));
    fr.planes[4].normal = nB;
    fr.planes[4].distance = -Vector3DotProduct(nB, cam.position);
    fr.planes[5].normal = nT;
    fr.planes[5].distance = -Vector3DotProduct(nT, cam.position);
    return fr;
}

using Clock = std::chrono::steady_clock;

[[nodiscard]] double Micros(Clock::time_point a, Clock::time_point b) {
    return std::chrono::duration<double, std::micro>(b - a).count();
}

// ---------------------------------------------------------------------------
// Mouse orbit / zoom (own copy of the PartitionGizmoDemo idiom).
// ---------------------------------------------------------------------------
void HandleMouseOrbit(Camera3D& cam) {
    if (IsMouseButtonDown(MOUSE_BUTTON_LEFT) || IsMouseButtonDown(MOUSE_BUTTON_RIGHT) ||
        IsMouseButtonDown(MOUSE_BUTTON_MIDDLE)) {
        const Vector2 delta = GetMouseDelta();
        if (delta.x != 0.0f || delta.y != 0.0f) {
            const Vector3 v = Vector3Subtract(cam.position, cam.target);
            float radius = Vector3Length(v);
            if (radius < 1e-4f) radius = 1e-4f;
            float yaw = std::atan2(v.z, v.x) - delta.x * 0.005f;
            float pitch = std::asin(std::clamp(v.y / radius, -0.999f, 0.999f)) + delta.y * 0.005f;
            pitch = std::clamp(pitch, -1.4f, 1.4f);
            cam.position = {
                cam.target.x + radius * std::cos(pitch) * std::cos(yaw),
                cam.target.y + radius * std::sin(pitch),
                cam.target.z + radius * std::cos(pitch) * std::sin(yaw)
            };
        }
    }
    const float wheel = GetMouseWheelMove();
    if (wheel != 0.0f) {
        const Vector3 v = Vector3Subtract(cam.position, cam.target);
        float radius = Vector3Length(v);
        radius = std::max(0.2f, radius - wheel * 0.4f);
        const Vector3 dir = Vector3Normalize(v);
        cam.position = {
            cam.target.x + dir.x * radius,
            cam.target.y + dir.y * radius,
            cam.target.z + dir.z * radius
        };
    }
}

/// Index of the enabled, built backend with the lowest mean query latency, or
/// kBackendCount when none qualifies.
[[nodiscard]] std::size_t BestBackend(const std::array<BackendEntry, kBackendCount>& backends) {
    std::size_t best = kBackendCount;
    double bestMean = 0.0;
    for (std::size_t i = 0; i < kBackendCount; ++i) {
        const BackendEntry& be = backends[i];
        if (!be.enabled || !be.built || be.latencyUs.Size() == 0) continue;
        const double m = be.latencyUs.Mean();
        if (best == kBackendCount || m < bestMean) {
            best = i;
            bestMean = m;
        }
    }
    return best;
}

// ---------------------------------------------------------------------------
// 2D / 3D drawing helpers. Every one early-returns unless IsWindowReady(), so
// none of them can run headlessly (the documented aspect divide-by-zero risk).
// ---------------------------------------------------------------------------

void FormatMemory(std::size_t bytes, char* buf, std::size_t bufSize) {
    if (bytes >= 1024u * 1024u) {
        std::snprintf(buf, bufSize, "%.2f MB", static_cast<double>(bytes) / (1024.0 * 1024.0));
    } else {
        std::snprintf(buf, bufSize, "%.0f KB", static_cast<double>(bytes) / 1024.0);
    }
}

void DrawScene(const std::vector<BoundingBox>& boxes, const std::vector<std::uint8_t>& visibleMask) {
    if (!IsWindowReady()) return;
    const bool full = boxes.size() <= kFullDrawCap;
    for (std::size_t i = 0; i < boxes.size(); ++i) {
        const Color c = visibleMask[i] ? Color{ 80, 220, 120, 220 } : Color{ 200, 60, 60, 160 };
        if (full) {
            DrawBoundingBox(boxes[i], c);
        } else {
            // Above the full-draw cap, wireframes would dominate the frame time
            // and pollute the benchmark; draw box centers as points instead.
            const Vector3 center = {
                (boxes[i].min.x + boxes[i].max.x) * 0.5f,
                (boxes[i].min.y + boxes[i].max.y) * 0.5f,
                (boxes[i].min.z + boxes[i].max.z) * 0.5f
            };
            DrawPoint3D(center, c);
        }
    }
}

void DrawFrustumWire(const Camera3D& cam, float aspect, float nearD, float farD, Color color) {
    if (!IsWindowReady()) return;
    const Vector3 f = Vector3Normalize(Vector3Subtract(cam.target, cam.position));
    const Vector3 r = Vector3Normalize(Vector3CrossProduct(f, cam.up));
    const Vector3 u = Vector3CrossProduct(r, f);
    const float tanHalfV = tanf(cam.fovy * DEG2RAD * 0.5f);
    const float tanHalfH = tanHalfV * aspect;

    const Vector3 nc = Vector3Add(cam.position, Vector3Scale(f, nearD));
    const Vector3 fc = Vector3Add(cam.position, Vector3Scale(f, farD));
    const float nh = nearD * tanHalfH;
    const float nv = nearD * tanHalfV;
    const float fh = farD * tanHalfH;
    const float fv = farD * tanHalfV;

    const Vector3 n[4] = {
        Vector3Add(Vector3Add(nc, Vector3Scale(r, -nh)), Vector3Scale(u, -nv)),
        Vector3Add(Vector3Add(nc, Vector3Scale(r, nh)), Vector3Scale(u, -nv)),
        Vector3Add(Vector3Add(nc, Vector3Scale(r, nh)), Vector3Scale(u, nv)),
        Vector3Add(Vector3Add(nc, Vector3Scale(r, -nh)), Vector3Scale(u, nv)),
    };
    const Vector3 farP[4] = {
        Vector3Add(Vector3Add(fc, Vector3Scale(r, -fh)), Vector3Scale(u, -fv)),
        Vector3Add(Vector3Add(fc, Vector3Scale(r, fh)), Vector3Scale(u, -fv)),
        Vector3Add(Vector3Add(fc, Vector3Scale(r, fh)), Vector3Scale(u, fv)),
        Vector3Add(Vector3Add(fc, Vector3Scale(r, -fh)), Vector3Scale(u, fv)),
    };
    for (int i = 0; i < 4; ++i) {
        DrawLine3D(n[i], n[(i + 1) % 4], color);
        DrawLine3D(farP[i], farP[(i + 1) % 4], color);
        DrawLine3D(n[i], farP[i], color);
    }
}

void DrawSeriesGraph(const RingBuffer& r, const Rectangle& rect, const char* label,
                     const char* unit, Color color) {
    if (!IsWindowReady()) return;
    DrawRectangleRec(rect, Fade(BLACK, 0.4f));
    DrawRectangleLinesEx(rect, 1.0f, Fade(DARKGRAY, 0.7f));

    char buf[96];
    std::snprintf(buf, sizeof(buf), "%s: %.2f %s (max %.2f)", label, r.Latest(), unit, r.Max());
    DrawText(buf, static_cast<int>(rect.x) + 4, static_cast<int>(rect.y) + 2, 12, color);

    const std::size_t n = r.Size();
    if (n < 2) return;
    const double mx = std::max(r.Max(), 1e-9);
    const float top = rect.y + 18.0f;
    const float bot = rect.y + rect.height - 4.0f;
    const float h = bot - top;
    auto toY = [&](double v) { return bot - static_cast<float>(v / mx) * h; };

    const float stepX = rect.width / static_cast<float>(n - 1);
    Vector2 prev{ rect.x, toY(r.At(0)) };
    for (std::size_t i = 1; i < n; ++i) {
        const Vector2 cur{ rect.x + stepX * static_cast<float>(i), toY(r.At(i)) };
        DrawLineV(prev, cur, color);
        prev = cur;
    }
}

void DrawMultiLatencyGraph(const std::array<BackendEntry, kBackendCount>& backends,
                           const Rectangle& rect) {
    if (!IsWindowReady()) return;
    DrawRectangleRec(rect, Fade(BLACK, 0.4f));
    DrawRectangleLinesEx(rect, 1.0f, Fade(DARKGRAY, 0.7f));

    double sharedMax = 1e-6;
    for (const BackendEntry& be : backends) {
        if (be.enabled && be.built) sharedMax = std::max(sharedMax, be.latencyUs.Max());
    }

    char buf[64];
    std::snprintf(buf, sizeof(buf), "query latency us (max %.1f)", sharedMax);
    DrawText(buf, static_cast<int>(rect.x) + 4, static_cast<int>(rect.y) + 2, 12, SKYBLUE);

    // Legend (color dot + short name) on the title row.
    float lx = rect.x + 180.0f;
    for (std::size_t i = 0; i < kBackendCount; ++i) {
        const bool on = backends[i].enabled && backends[i].built;
        const Color c = on ? kBackendColors[i] : Fade(kBackendColors[i], 0.3f);
        DrawRectangleRec({ lx, rect.y + 3.0f, 8.0f, 8.0f }, c);
        lx += 12.0f;
        DrawText(kShortNames[i], static_cast<int>(lx), static_cast<int>(rect.y) + 2, 12, c);
        lx += 14.0f + 6.0f * static_cast<float>(std::strlen(kShortNames[i]));
    }

    const float top = rect.y + 18.0f;
    const float bot = rect.y + rect.height - 4.0f;
    const float h = bot - top;
    auto toY = [&](double v) { return bot - static_cast<float>(v / sharedMax) * h; };

    for (std::size_t i = 0; i < kBackendCount; ++i) {
        const BackendEntry& be = backends[i];
        if (!be.enabled || !be.built) continue;
        const RingBuffer& r = be.latencyUs;
        const std::size_t n = r.Size();
        if (n < 2) continue;
        const float stepX = rect.width / static_cast<float>(n - 1);
        Vector2 prev{ rect.x, toY(r.At(0)) };
        for (std::size_t j = 1; j < n; ++j) {
            const Vector2 cur{ rect.x + stepX * static_cast<float>(j), toY(r.At(j)) };
            DrawLineV(prev, cur, kBackendColors[i]);
            prev = cur;
        }
    }
}

/// Bounding box of the on-screen toggle checkbox for backend i. Shared by the
/// input handler and the panel so clicks and glyphs cannot drift apart.
[[nodiscard]] Rectangle CheckboxRect(std::size_t i) {
    return { 332.0f, 12.0f + 30.0f + static_cast<float>(i) * 27.0f + 5.0f, 16.0f, 16.0f };
}

void DrawBackendPanel(const std::array<BackendEntry, kBackendCount>& backends,
                      std::size_t bestIdx, std::size_t visible, std::size_t total, bool paused) {
    if (!IsWindowReady()) return;

    constexpr float px = 320.0f;
    constexpr float py = 12.0f;
    constexpr float w = 1280.0f - px - 12.0f;
    constexpr float titleH = 30.0f;
    constexpr float rowH = 27.0f;
    constexpr float footerH = 40.0f;
    constexpr float h = titleH + kBackendCount * rowH + footerH;

    DrawRectangleRec({ px, py, w, h }, Fade(BLACK, 0.55f));
    DrawRectangleLinesEx({ px, py, w, h }, 1.0f, Fade(DARKGRAY, 0.8f));
    DrawText("BACKEND COMPARISON (best highlighted)", static_cast<int>(px + 10), static_cast<int>(py + 8), 14, GOLD);
    if (paused) DrawText("[PAUSED]", static_cast<int>(px + w - 96), static_cast<int>(py + 8), 14, RED);

    constexpr float xName = px + 36.0f;
    constexpr float xLat = px + 452.0f;
    constexpr float xSpd = px + 592.0f;
    constexpr float xPar = px + 668.0f;
    constexpr float xMem = px + 788.0f;
    constexpr float memBarW = 90.0f;

    const float yHdr = py + titleH - 8.0f;
    DrawText("mean/p95 us", static_cast<int>(xLat), static_cast<int>(yHdr), 11, LIGHTGRAY);
    DrawText("speedup", static_cast<int>(xSpd), static_cast<int>(yHdr), 11, LIGHTGRAY);
    DrawText("parity", static_cast<int>(xPar), static_cast<int>(yHdr), 11, LIGHTGRAY);
    DrawText("memory", static_cast<int>(xMem), static_cast<int>(yHdr), 11, LIGHTGRAY);

    std::size_t maxMem = 1;
    for (const BackendEntry& be : backends) {
        if (be.built) maxMem = std::max(maxMem, be.memoryBytes);
    }
    const double bruteMean = backends[0].latencyUs.Mean();

    for (std::size_t i = 0; i < kBackendCount; ++i) {
        const BackendEntry& be = backends[i];
        const float y = py + titleH + static_cast<float>(i) * rowH;
        if (i == bestIdx) {
            DrawRectangleRec({ px, y, w, rowH }, Fade(GOLD, 0.16f));
        }

        const Rectangle cb = CheckboxRect(i);
        if (be.enabled) {
            DrawRectangleRec(cb, kBackendColors[i]);
            DrawRectangleLinesEx(cb, 1.0f, RAYWHITE);
        } else {
            DrawRectangleLinesEx(cb, 1.0f, Fade(GRAY, 0.7f));
        }

        const bool dim = !be.enabled;
        const Color nameColor = dim ? Fade(RAYWHITE, 0.4f) : kBackendColors[i];

        char nameBuf[96];
        std::snprintf(nameBuf, sizeof(nameBuf), "%zu %s", i + 1, be.index->Name());
        DrawText(nameBuf, static_cast<int>(xName), static_cast<int>(y + 6), 11, nameColor);

        char latBuf[48];
        std::snprintf(latBuf, sizeof(latBuf), "%.1f / %.1f", be.latencyUs.Mean(), be.latencyUs.Percentile(0.95));
        DrawText(latBuf, static_cast<int>(xLat), static_cast<int>(y + 6), 11, dim ? Fade(SKYBLUE, 0.5f) : SKYBLUE);

        char spdBuf[32];
        if (i == 0) {
            std::snprintf(spdBuf, sizeof(spdBuf), "x1.00");
        } else if (be.built && be.latencyUs.Size() > 0 && bruteMean > 0.0) {
            std::snprintf(spdBuf, sizeof(spdBuf), "x%.2f", bruteMean / be.latencyUs.Mean());
        } else {
            std::snprintf(spdBuf, sizeof(spdBuf), "-");
        }
        DrawText(spdBuf, static_cast<int>(xSpd), static_cast<int>(y + 6), 11, dim ? Fade(LIGHTGRAY, 0.5f) : LIGHTGRAY);

        char parBuf[40];
        Color parColor;
        if (!be.built) {
            std::snprintf(parBuf, sizeof(parBuf), "-");
            parColor = GRAY;
        } else if (i == 0) {
            std::snprintf(parBuf, sizeof(parBuf), "oracle");
            parColor = LIME;
        } else if (be.mismatchFrames == 0) {
            std::snprintf(parBuf, sizeof(parBuf), "OK");
            parColor = LIME;
        } else {
            std::snprintf(parBuf, sizeof(parBuf), "MISMATCH %llu", static_cast<unsigned long long>(be.mismatchFrames));
            parColor = RED;
        }
        DrawText(parBuf, static_cast<int>(xPar), static_cast<int>(y + 6), 11, dim ? Fade(parColor, 0.5f) : parColor);

        const float barY = y + 8.0f;
        DrawRectangleRec({ xMem, barY, memBarW, 10.0f }, Fade(DARKGRAY, 0.6f));
        if (maxMem > 0 && be.memoryBytes > 0) {
            const float frac = static_cast<float>(be.memoryBytes) / static_cast<float>(maxMem);
            DrawRectangleRec({ xMem, barY, memBarW * frac, 10.0f }, kBackendColors[i]);
        }
        char memBuf[32];
        FormatMemory(be.memoryBytes, memBuf, sizeof(memBuf));
        DrawText(memBuf, static_cast<int>(xMem + memBarW + 6.0f), static_cast<int>(y + 5), 10, dim ? Fade(LIGHTGRAY, 0.5f) : LIGHTGRAY);
    }

    // Culling meter in the footer: visible / total and the culled percentage.
    const float fy = py + titleH + kBackendCount * rowH + 8.0f;
    const double cullPct = (total > 0)
        ? (1.0 - static_cast<double>(visible) / static_cast<double>(total)) * 100.0
        : 0.0;
    char cullBuf[96];
    std::snprintf(cullBuf, sizeof(cullBuf), "culling: %zu / %zu visible (%.0f%% culled)",
                  visible, total, cullPct);
    DrawText(cullBuf, static_cast<int>(px + 10), static_cast<int>(fy), 12, ORANGE);
    const float cullBarX = px + 10.0f;
    const float cullBarY = fy + 16.0f;
    const float cullBarW = w - 20.0f;
    DrawRectangleRec({ cullBarX, cullBarY, cullBarW, 12.0f }, Fade(DARKGRAY, 0.6f));
    if (total > 0) {
        const float frac = static_cast<float>(visible) / static_cast<float>(total);
        DrawRectangleRec({ cullBarX, cullBarY, cullBarW * frac, 12.0f }, Color{ 80, 220, 120, 220 });
    }
}

void DrawKeyMap(bool autoOrbit, bool paused, bool showHud, std::size_t instanceCount) {
    if (!IsWindowReady()) return;
    DrawRectangle(0, kScreenH - 32, kScreenW, 32, Color{ 0, 0, 0, 170 });
    char buf[512];
    std::snprintf(buf, sizeof(buf),
                  "1-5 toggle backends | TAB orbit %s | +/- instances (%zu) | P %s | R reset | H HUD %s | drag orbit / wheel zoom | ESC quit",
                  autoOrbit ? "AUTO" : "FREE", instanceCount, paused ? "resume" : "pause",
                  showHud ? "on" : "off");
    DrawText(buf, 10, kScreenH - 26, 14, GOLD);
}

// ---------------------------------------------------------------------------
// Headless self-test. No window, no draw calls: builds every backend at a
// fixed instance / viewpoint count, runs timed queries, checks parity against
// the BruteForce oracle, and reports the zero-allocation contract via
// MemoryUsage() before/after the timed run.
// ---------------------------------------------------------------------------
int RunSelfTest() {
    constexpr std::size_t kSelfTestInstances = 10000;
    constexpr std::size_t kSelfTestViewpoints = 64;

    const nosp::spatial::PartitionConfig cfg{};
    const std::vector<BoundingBox> boxes = BuildScene(kSelfTestInstances, kSceneSeed);
    const BoundingBox aabb = ComputeSceneAabb(boxes);

    const Vector3 center = {
        (aabb.min.x + aabb.max.x) * 0.5f,
        (aabb.min.y + aabb.max.y) * 0.5f,
        (aabb.min.z + aabb.max.z) * 0.5f
    };
    const float sceneExtent = std::max({ aabb.max.x - aabb.min.x,
                                         aabb.max.y - aabb.min.y,
                                         aabb.max.z - aabb.min.z });
    const float radius = sceneExtent * 0.85f + 1.0f;

    std::vector<Frustum> frusta;
    frusta.reserve(kSelfTestViewpoints);
    for (std::size_t v = 0; v < kSelfTestViewpoints; ++v) {
        const float t = static_cast<float>(v) / static_cast<float>(kSelfTestViewpoints) * 2.0f * PI;
        Camera3D cam{};
        cam.target = center;
        cam.up = { 0.0f, 1.0f, 0.0f };
        cam.fovy = 45.0f;
        cam.projection = CAMERA_PERSPECTIVE;
        cam.position = {
            center.x + radius * std::cos(t),
            center.y + radius * 0.3f * std::sin(2.0f * t),
            center.z + radius * std::sin(t)
        };
        frusta.push_back(FrustumFromCamera(cam, kAspect, kNearD, kFarD));
    }

    auto backends = MakeBackends(cfg);

    std::vector<std::size_t> out;
    out.reserve(kSelfTestInstances);
    std::vector<std::vector<std::size_t>> oracle(kSelfTestViewpoints);
    for (std::vector<std::size_t>& o : oracle) o.reserve(kSelfTestInstances);

    std::printf("NOSP spatial-index backend self-test\n");
    std::printf("instances=%zu viewpoints=%zu scene AABB extent=%.1f\n",
                kSelfTestInstances, kSelfTestViewpoints, sceneExtent);

    // Build the oracle first and record its per-viewpoint result so every
    // other backend is compared against the same ground truth.
    {
        const Clock::time_point t0 = Clock::now();
        backends[0].index->Build(boxes);
        const Clock::time_point t1 = Clock::now();
        backends[0].buildMs = Micros(t0, t1) / 1000.0;
        backends[0].built = true;
        backends[0].index->Query(frusta[0], out); // warm-up (reserve settles here)
        for (std::size_t v = 0; v < kSelfTestViewpoints; ++v) {
            backends[0].index->Query(frusta[v], oracle[v]);
        }
    }

    std::printf("%-46s %10s %9s %9s %9s %10s %9s %10s  %s\n",
                "backend", "build_ms", "mean_us", "median_us", "p95_us",
                "visible", "parity", "memory_B", "alloc");

    bool allParityOk = true;

    for (std::size_t i = 0; i < kBackendCount; ++i) {
        BackendEntry& be = backends[i];

        const Clock::time_point b0 = Clock::now();
        be.index->Build(boxes);
        const Clock::time_point b1 = Clock::now();
        be.buildMs = Micros(b0, b1) / 1000.0;
        be.built = true;

        be.index->Query(frusta[0], out); // warm-up
        const std::size_t memBefore = be.index->MemoryUsage();

        std::vector<double> latencies;
        latencies.reserve(kSelfTestViewpoints);
        std::size_t visibleTotal = 0;
        std::uint64_t mismatches = 0;

        for (std::size_t v = 0; v < kSelfTestViewpoints; ++v) {
            const Clock::time_point q0 = Clock::now();
            be.index->Query(frusta[v], out);
            const Clock::time_point q1 = Clock::now();
            latencies.push_back(Micros(q0, q1));
            visibleTotal += out.size();
            if (i != 0 && out != oracle[v]) {
                ++mismatches;
            }
        }

        const std::size_t memAfter = be.index->MemoryUsage();
        const bool allocStable = (memAfter == memBefore);

        double meanUs = 0.0;
        for (double x : latencies) meanUs += x;
        meanUs /= static_cast<double>(latencies.size());

        std::sort(latencies.begin(), latencies.end());
        double medianUs = 0.0;
        const std::size_t ln = latencies.size();
        if (ln % 2 == 1) {
            medianUs = latencies[ln / 2];
        } else if (ln > 0) {
            medianUs = (latencies[ln / 2 - 1] + latencies[ln / 2]) * 0.5;
        }
        std::size_t p95Idx = static_cast<std::size_t>(std::ceil(0.95 * static_cast<double>(ln)));
        if (p95Idx < 1) p95Idx = 1;
        if (p95Idx > ln) p95Idx = ln;
        const double p95Us = latencies[p95Idx - 1];

        const bool parityOk = (mismatches == 0);
        allParityOk = allParityOk && parityOk;

        char allocBuf[32];
        if (allocStable) {
            std::snprintf(allocBuf, sizeof(allocBuf), "stable");
        } else {
            std::snprintf(allocBuf, sizeof(allocBuf), "+%zu", memAfter - memBefore);
        }

        std::printf("%-46s %10.2f %9.2f %9.2f %9.2f %10zu %9s %10zu  %s\n",
                    be.index->Name(), be.buildMs, meanUs, medianUs, p95Us,
                    visibleTotal, parityOk ? "OK" : "MISMATCH", memAfter, allocBuf);
    }

    if (allParityOk) {
        std::printf("RESULT: all backends report parity OK\n");
        return 0;
    }
    std::printf("RESULT: parity MISMATCH detected (see rows above)\n");
    return 1;
}

// ---------------------------------------------------------------------------
// Interactive raylib application.
// ---------------------------------------------------------------------------
int RunGui(int smokeFrames) {
    // PartitionConfig defaults are valid by construction. Clamp against the
    // schema's header-only bounds defensively. Note the schema's Validate()
    // lives in PartitionConfigSchema.cpp, which this demo target deliberately
    // does not link, so we use the inline constexpr bounds instead.
    nosp::spatial::PartitionConfig cfg{};
    using nosp::spatial::PartitionConfigSchema;
    cfg.bucketSize = std::clamp(cfg.bucketSize, PartitionConfigSchema::kMinBucketSize, PartitionConfigSchema::kMaxBucketSize);
    cfg.maxDepth = std::clamp(cfg.maxDepth, PartitionConfigSchema::kMinMaxDepth, PartitionConfigSchema::kMaxMaxDepth);
    cfg.binCount = std::clamp(cfg.binCount, PartitionConfigSchema::kMinBinCount, PartitionConfigSchema::kMaxBinCount);

    auto backends = MakeBackends(cfg);

    std::size_t instanceCount = kDefaultInstances;
    std::vector<BoundingBox> boxes = BuildScene(instanceCount, kSceneSeed);
    BoundingBox sceneAabb = ComputeSceneAabb(boxes);
    std::vector<std::uint8_t> visibleMask(instanceCount, 0u);
    std::vector<std::size_t> oracleVisible;
    oracleVisible.reserve(instanceCount);
    std::vector<std::size_t> queryOut;
    queryOut.reserve(instanceCount);

    auto SceneCenter = [&sceneAabb]() -> Vector3 {
        return {
            (sceneAabb.min.x + sceneAabb.max.x) * 0.5f,
            (sceneAabb.min.y + sceneAabb.max.y) * 0.5f,
            (sceneAabb.min.z + sceneAabb.max.z) * 0.5f
        };
    };
    Vector3 center = SceneCenter();

    Camera3D cam{};
    cam.position = { center.x + 24.0f, center.y + 16.0f, center.z + 24.0f };
    cam.target = center;
    cam.up = { 0.0f, 1.0f, 0.0f };
    cam.fovy = 45.0f;
    cam.projection = CAMERA_PERSPECTIVE;

    bool autoOrbit = false;
    float autoRadius = Vector3Length(Vector3Subtract(cam.position, cam.target));
    const float autoPitch = 0.35f;
    float autoAngle = 0.0f;

    bool paused = false;
    bool showHud = true;

    RingBuffer frameTimeMs(kHistCap);

    TelemetryOverlayConfig hudCfg;
    TelemetryOverlayHUD hud(hudCfg);

    SetConfigFlags(FLAG_MSAA_4X_HINT | FLAG_VSYNC_HINT);
    InitWindow(kScreenW, kScreenH, "NOSP Backend Comparison (Task 25)");
    SetTargetFPS(60);

    int frameIdx = 0;
    while (!WindowShouldClose()) {
        // ---- input -------------------------------------------------------
        if (!autoOrbit) HandleMouseOrbit(cam);

        if (IsKeyPressed(KEY_ONE)) backends[0].enabled = !backends[0].enabled;
        if (IsKeyPressed(KEY_TWO)) backends[1].enabled = !backends[1].enabled;
        if (IsKeyPressed(KEY_THREE)) backends[2].enabled = !backends[2].enabled;
        if (IsKeyPressed(KEY_FOUR)) backends[3].enabled = !backends[3].enabled;
        if (IsKeyPressed(KEY_FIVE)) backends[4].enabled = !backends[4].enabled;
        if (IsKeyPressed(KEY_TAB)) autoOrbit = !autoOrbit;
        if (IsKeyPressed(KEY_P)) paused = !paused;
        if (IsKeyPressed(KEY_H)) {
            showHud = !showHud;
            hud.SetVisible(showHud);
        }
        if (IsKeyPressed(KEY_ESCAPE)) break;

        if (IsMouseButtonPressed(MOUSE_BUTTON_LEFT)) {
            const Vector2 mp = GetMousePosition();
            for (std::size_t i = 0; i < kBackendCount; ++i) {
                if (CheckCollisionPointRec(mp, CheckboxRect(i))) {
                    backends[i].enabled = !backends[i].enabled;
                }
            }
        }

        const bool inc = IsKeyPressed(KEY_KP_ADD) || IsKeyPressed(KEY_EQUAL);
        const bool dec = IsKeyPressed(KEY_KP_SUBTRACT) || IsKeyPressed(KEY_MINUS);
        if (inc || dec) {
            const std::size_t prev = instanceCount;
            if (inc) instanceCount = std::min(instanceCount + kInstanceStep, kMaxInstances);
            if (dec) instanceCount = std::max(instanceCount - kInstanceStep, kMinInstances);
            if (instanceCount != prev) {
                boxes = BuildScene(instanceCount, kSceneSeed);
                sceneAabb = ComputeSceneAabb(boxes);
                center = SceneCenter();
                cam.target = center;
                visibleMask.assign(instanceCount, 0u);
                oracleVisible.clear();
                oracleVisible.reserve(instanceCount);
                queryOut.clear();
                queryOut.reserve(instanceCount);
                for (BackendEntry& be : backends) be.built = false; // lazy rebuild next frame
            }
        }

        if (IsKeyPressed(KEY_R)) {
            for (BackendEntry& be : backends) {
                be.latencyUs.Clear();
                be.mismatchFrames = 0;
                be.lastMismatchDelta = 0;
                be.lastLatencyUs = 0.0;
            }
            frameTimeMs.Clear();
            hud = TelemetryOverlayHUD(hudCfg);
            hud.SetVisible(showHud);
        }

        // ---- update ------------------------------------------------------
        const float dt = GetFrameTime();
        frameTimeMs.Push(static_cast<double>(dt) * 1000.0);

        if (autoOrbit) {
            autoAngle += dt * 0.4f;
            const float wheel = GetMouseWheelMove();
            if (wheel != 0.0f) autoRadius = std::max(1.0f, autoRadius - wheel * 0.5f);
            cam.position = {
                center.x + autoRadius * std::cos(autoPitch) * std::cos(autoAngle),
                center.y + autoRadius * std::sin(autoPitch),
                center.z + autoRadius * std::cos(autoPitch) * std::sin(autoAngle)
            };
            cam.target = center;
        }

        const Frustum frustum = FrustumFromCamera(cam, kAspect, kNearD, kFarD);

        if (!paused) {
            // The oracle must be built and queried every frame parity is
            // checked, which is every frame any backend is enabled. Its toggle
            // gates only whether it is timed/displayed as a benchmarked
            // backend below, not whether the correctness reference runs.
            if (!backends[0].built) {
                const Clock::time_point t0 = Clock::now();
                backends[0].index->Build(boxes);
                const Clock::time_point t1 = Clock::now();
                backends[0].buildMs = Micros(t0, t1) / 1000.0;
                backends[0].built = true;
            }

            for (std::size_t i = 1; i < kBackendCount; ++i) {
                BackendEntry& be = backends[i];
                if (be.enabled && !be.built) {
                    const Clock::time_point t0 = Clock::now();
                    be.index->Build(boxes);
                    const Clock::time_point t1 = Clock::now();
                    be.buildMs = Micros(t0, t1) / 1000.0;
                    be.built = true;
                }
            }

            // Query phase: one Tracy zone spans the oracle query and every
            // enabled backend query, so the whole per-frame partition-query
            // cost shows up as a single separable region (no per-backend
            // nesting). The extra scope is only a label carrier: no variable
            // declared here escapes it.
            {
                NOSP_PROFILE_ZONE("Partition Query");

                {
                    const Clock::time_point t0 = Clock::now();
                    backends[0].index->Query(frustum, oracleVisible);
                    const Clock::time_point t1 = Clock::now();
                    const double us = Micros(t0, t1);
                    if (backends[0].enabled) {
                        backends[0].lastLatencyUs = us;
                        backends[0].latencyUs.Push(us);
                    }
                    backends[0].lastVisible = oracleVisible.size();
                    backends[0].memoryBytes = backends[0].index->MemoryUsage();
                    std::fill(visibleMask.begin(), visibleMask.end(), 0u);
                    for (std::size_t id : oracleVisible) visibleMask[id] = 1u;
                }

                for (std::size_t i = 1; i < kBackendCount; ++i) {
                    BackendEntry& be = backends[i];
                    if (!be.enabled || !be.built) {
                        be.lastLatencyUs = 0.0;
                        continue;
                    }
                    const Clock::time_point t0 = Clock::now();
                    be.index->Query(frustum, queryOut);
                    const Clock::time_point t1 = Clock::now();
                    const double us = Micros(t0, t1);
                    be.lastLatencyUs = us;
                    be.latencyUs.Push(us);
                    be.lastVisible = queryOut.size();
                    be.memoryBytes = be.index->MemoryUsage();
                    if (queryOut != oracleVisible) {
                        ++be.mismatchFrames;
                        be.lastMismatchDelta = static_cast<std::int64_t>(oracleVisible.size()) -
                                               static_cast<std::int64_t>(queryOut.size());
                    }
                }
            }

            const std::size_t best = BestBackend(backends);
            TelemetryMetrics m{};
            m.fps = static_cast<float>(GetFPS());
            m.frameTimeMs = frameTimeMs.Latest();
            if (best < kBackendCount) {
                m.queryLatencyUs = backends[best].lastLatencyUs;
                m.memoryBytes = backends[best].memoryBytes;
                m.activeBackendName = backends[best].index->Name();
            } else {
                m.queryLatencyUs = 0.0;
                m.memoryBytes = 0;
                m.activeBackendName = "none";
            }
            m.visibleInstances = oracleVisible.size();
            m.totalInstances = instanceCount;
            m.boxTests = instanceCount; // the oracle tests every box
            hud.Update(m, dt);
        }

        // ---- draw --------------------------------------------------------
        if (IsWindowReady()) {
            const std::size_t best = BestBackend(backends);

            BeginDrawing();
            ClearBackground(Color{ 24, 26, 30, 255 });

            BeginMode3D(cam);
            DrawGrid(24, 2.0f);
            DrawBoundingBox(sceneAabb, Fade(DARKGRAY, 0.5f));
            DrawScene(boxes, visibleMask);
            DrawFrustumWire(cam, kAspect, kNearD, kFarD, SKYBLUE);
            EndMode3D();

            if (showHud) hud.Draw(kScreenW, kScreenH);

            DrawBackendPanel(backends, best, oracleVisible.size(), instanceCount, paused);

            const Rectangle frameRect{ 12.0f, 414.0f, 1256.0f, 110.0f };
            const Rectangle latRect{ 12.0f, 532.0f, 1256.0f, 132.0f };
            DrawSeriesGraph(frameTimeMs, frameRect, "Frame time", "ms", YELLOW);
            DrawMultiLatencyGraph(backends, latRect);

            DrawKeyMap(autoOrbit, paused, showHud, instanceCount);
            DrawFPS(kScreenW - 90, 10);
            EndDrawing();
        }

        ++frameIdx;
        if (smokeFrames > 0 && frameIdx >= smokeFrames) break;
    }

    CloseWindow();

    if (smokeFrames > 0) {
        std::printf("SMOKE OK\n");
        std::fflush(stdout);
    }
    return 0;
}

} // namespace

int main(int argc, char** argv) {
    int smokeFrames = -1;
    for (int i = 1; i < argc; ++i) {
        if (std::strcmp(argv[i], "--smoke") == 0 && i + 1 < argc) {
            const long v = std::strtol(argv[++i], nullptr, 10);
            smokeFrames = (v > 0) ? static_cast<int>(v) : 1;
        }
    }

    for (int i = 1; i < argc; ++i) {
        if (std::strcmp(argv[i], "--selftest") == 0) {
            return RunSelfTest();
        }
    }
    return RunGui(smokeFrames);
}
