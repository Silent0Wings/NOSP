// Idea 79 (view-culled imposter buckets): measured from-region visibility labels (ComputeLabels).
// Contract: x79_contract.hpp, section "x79_labels.cpp". Plan: .ignore/implementation/plan_view_culled_imposter_buckets.md.

#include "x79_contract.hpp"

#include "nosp/camera/ViewpointMetricProfiler.hpp"

#include <algorithm>
#include <atomic>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <exception>
#include <limits>
#include <mutex>
#include <random>
#include <stdexcept>
#include <string>
#include <thread>
#include <vector>

namespace nosp::x79 {
namespace {

/// Per-worker storage, sized once before the entry loop and only reused afterwards.
struct WorkerScratch {
    std::vector<Ray> rays;                       ///< one ray grid, regenerated per pose
    nosp::spatial::CountedScratch traversal;     ///< reserved once for the full tree
    std::vector<std::uint32_t> hits;             ///< per group, hit rays of the current pose; zero between poses
    std::vector<std::uint32_t> touched;          ///< group ids with hits in the current pose
    std::vector<double> sumHits;                 ///< per group, summed over the poses of the current entry
    std::vector<double> shareMaxRow;             ///< per group, largest per-pose share of the current entry
    std::vector<std::uint32_t> order;            ///< candidate groups for measuredRemove

    WorkerScratch(const CountedTree& full, std::size_t groupCount, std::uint32_t raysPerSide) {
        traversal.Reserve(full);
        if (!traversal.IsReservedFor(full)) {
            throw std::runtime_error("ComputeLabels: traversal scratch is not reserved for the full tree");
        }
        const std::uint32_t side = std::clamp(raysPerSide, 16u, 128u);
        rays.reserve(static_cast<std::size_t>(side) * side);
        hits.assign(groupCount, 0u);
        touched.reserve(groupCount);
        sumHits.assign(groupCount, 0.0);
        shareMaxRow.assign(groupCount, 0.0);
        order.reserve(groupCount);
    }
};

/// Measures one entry: traces its poses and writes that entry's rows of the result. Each entry is written by exactly
/// one worker, so no two workers touch the same element.
void ProcessEntry(std::size_t e, const CountedTree& full, std::span<const Triangle> tris, const Groups& groups,
                  const Bucket& bucket, const LabelParams& params, WorkerScratch& ws, LabelResult& out) {
    const std::size_t groupCount = out.groupCount;
    const BucketEntry& entry = bucket.entries[e];
    const std::size_t base = e * groupCount;

    std::fill(ws.sumHits.begin(), ws.sumHits.end(), 0.0);
    std::fill(ws.shareMaxRow.begin(), ws.shareMaxRow.end(), 0.0);
    std::uint64_t sumHitRays = 0;
    std::uint32_t traced = 0;
    std::uint32_t rejected = 0;

    for (std::uint32_t a = 0; a < params.posesPerEntry; ++a) {
        // Eye: uniform in the unit ball, one rng per attempt. A rejected attempt is not retried.
        std::mt19937 rng(static_cast<std::uint32_t>(params.seed + static_cast<std::uint32_t>(e) * 65537u + a));
        const auto draw = [&rng]() {
            return 2.0 * (static_cast<double>(rng()) / 4294967296.0) - 1.0;
        };
        double x = 0.0;
        double y = 0.0;
        double z = 0.0;
        do {
            x = draw();
            y = draw();
            z = draw();
        } while (x * x + y * y + z * z > 1.0);

        const Vector3 eye{
            entry.centre.x + entry.radius * static_cast<float>(x),
            entry.centre.y + entry.radius * static_cast<float>(y),
            entry.centre.z + entry.radius * static_cast<float>(z),
        };
        const Vector3 d = Vector3Normalize(Vector3Subtract(eye, params.rigTarget));
        if (d.y >= params.capMinY) {
            ++rejected;
            continue;
        }

        Camera3D camera{};
        camera.position = eye;
        camera.target = params.rigTarget;
        camera.up = (std::fabs(d.y) > 1.0f - 1e-3f) ? Vector3{ 1.0f, 0.0f, 0.0f } : Vector3{ 0.0f, 1.0f, 0.0f };
        camera.fovy = TightFovy(eye, params.rigTarget, params.meshRadius, params.fovy);
        camera.projection = CAMERA_PERSPECTIVE;
        ++traced;

        nosp::camera::ViewpointMetricProfiler::GenerateRayGrid(camera, params.rays, 1.0f, ws.rays, 0u);

        std::uint32_t hitRays = 0;
        for (const Ray& ray : ws.rays) {
            const nosp::spatial::RayHit hit =
                nosp::spatial::TraverseCountedTree<false>(full, tris, ray, ws.traversal);
            if (hit.t < 0.0f) continue;
            if (static_cast<std::size_t>(hit.prim) >= groups.groupOf.size()) {
                throw std::runtime_error("ComputeLabels: hit primitive is outside groupOf");
            }
            const std::uint32_t g = groups.groupOf[hit.prim];
            if (static_cast<std::size_t>(g) >= groupCount) {
                throw std::runtime_error("ComputeLabels: group id is outside the group table");
            }
            if (ws.hits[g] == 0u) ws.touched.push_back(g);
            ++ws.hits[g];
            ++hitRays;
        }

        if (hitRays > 0) {
            const double total = static_cast<double>(hitRays);
            for (const std::uint32_t g : ws.touched) {
                const double hits = static_cast<double>(ws.hits[g]);
                const double share = hits / total;
                if (share > ws.shareMaxRow[g]) ws.shareMaxRow[g] = share;
                ws.sumHits[g] += hits;
            }
            sumHitRays += hitRays;
        }
        for (const std::uint32_t g : ws.touched) ws.hits[g] = 0u;
        ws.touched.clear();
    }

    out.posesTraced[e] = traced;
    out.posesRejected[e] = rejected;

    const float nan = std::numeric_limits<float>::quiet_NaN();
    if (sumHitRays == 0) {
        for (std::size_t g = 0; g < groupCount; ++g) {
            out.shareMean[base + g] = nan;
            out.shareMax[base + g] = nan;
        }
    } else {
        const double denom = static_cast<double>(sumHitRays);
        for (std::size_t g = 0; g < groupCount; ++g) {
            out.shareMean[base + g] = static_cast<float>(ws.sumHits[g] / denom);
            out.shareMax[base + g] = static_cast<float>(ws.shareMaxRow[g]);
        }
    }

    // measuredRemove: removable groups with a finite shareMax, ascending (shareMax, group id), taken while the
    // cumulative shareMax stays within the budget. Stop at the first group that would exceed it.
    for (std::size_t g = 0; g < groupCount; ++g) out.measuredRemove[base + g] = 0;
    ws.order.clear();
    for (std::size_t g = 0; g < groupCount; ++g) {
        if (groups.desc[g].removable != 0 && std::isfinite(out.shareMax[base + g])) {
            ws.order.push_back(static_cast<std::uint32_t>(g));
        }
    }
    const float* shareMax = out.shareMax.data() + base;
    std::sort(ws.order.begin(), ws.order.end(), [shareMax](std::uint32_t lhs, std::uint32_t rhs) {
        if (shareMax[lhs] != shareMax[rhs]) return shareMax[lhs] < shareMax[rhs];
        return lhs < rhs;
    });
    const double budget = static_cast<double>(params.budget);
    double cumulative = 0.0;
    for (const std::uint32_t g : ws.order) {
        cumulative += static_cast<double>(shareMax[g]);
        if (cumulative > budget) break;
        out.measuredRemove[base + g] = 1;
    }
}

} // namespace

LabelResult ComputeLabels(const CountedTree& full, std::span<const Triangle> tris, const Groups& groups,
                          const Bucket& bucket, const LabelParams& params) {
    if (groups.groupOf.size() != tris.size()) {
        throw std::runtime_error("ComputeLabels: groupOf does not match the triangle count");
    }
    if (!(params.meshRadius > 0.0f)) {
        throw std::runtime_error("ComputeLabels: meshRadius must be > 0 (MeshRadiusAround of the mesh)");
    }

    LabelResult res;
    const std::size_t entryCount = bucket.entries.size();
    const std::size_t groupCount = groups.desc.size();
    res.entryCount = entryCount;
    res.groupCount = groupCount;
    res.shareMean.assign(entryCount * groupCount, 0.0f);
    res.shareMax.assign(entryCount * groupCount, 0.0f);
    res.measuredRemove.assign(entryCount * groupCount, std::uint8_t{ 0 });
    res.posesTraced.assign(entryCount, 0u);
    res.posesRejected.assign(entryCount, 0u);
    if (entryCount == 0) return res;

    const std::size_t threadCount =
        std::max<std::size_t>(1, std::min<std::size_t>(params.threads, entryCount));

    std::atomic<std::size_t> claim{ 0 };
    std::atomic<bool> failed{ false };
    std::mutex errMutex;
    std::string workerError;
    const auto fail = [&](const std::string& msg) {
        std::lock_guard<std::mutex> lock(errMutex);
        if (workerError.empty()) workerError = msg;
        failed.store(true);
    };

    const auto work = [&]() {
        try {
            WorkerScratch ws(full, groupCount, params.rays);
            while (!failed.load(std::memory_order_relaxed)) {
                const std::size_t e = claim.fetch_add(1, std::memory_order_relaxed);
                if (e >= entryCount) break;
                ProcessEntry(e, full, tris, groups, bucket, params, ws, res);
            }
        } catch (const std::exception& ex) {
            fail(ex.what());
        } catch (...) {
            fail("unknown error");
        }
    };

    {
        std::vector<std::jthread> pool;
        pool.reserve(threadCount);
        for (std::size_t t = 0; t < threadCount; ++t) pool.emplace_back(work);
    } // jthreads join here
    if (failed.load()) throw std::runtime_error("ComputeLabels: " + workerError);
    return res;
}

} // namespace nosp::x79
