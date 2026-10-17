#include "nosp/spatial/LiveViewRescorer.hpp"

#include "nosp/camera/ViewpointMetricProfiler.hpp"
#include "nosp/spatial/MeshSplitter.hpp"

#include <utility>

namespace nosp::spatial {

RescoreResult RescoreView(std::span<const Triangle> tris, const BoundingBox& sceneBounds, const RescoreRequest& req,
                          const EvaluatorConfig& cfg, RescoreScratch& s) {
    RescoreResult r;
    r.tag = req.tag;
    s.rays.clear();
    camera::ViewpointMetricProfiler::GenerateRayGrid(req.camera, cfg.rayGridResolution, cfg.aspectRatio, s.rays, 0);
    if (s.rays.empty()) return r;
    s.hits.assign(s.rays.size(), RayHit{});
    s.idx.resize(tris.size());
    s.arena.Reserve(static_cast<std::uint32_t>(tris.size()));

    const EvaluationResult oracle = OptimalSliceEvaluator::EvaluateViewpointWithCachedRays(
        tris, req.camera, sceneBounds, s.rays, s.hits, s.idx, s.arena, cfg);
    if (!oracle.bestSplit.valid) return r;
    r.optCost = oracle.bestSplit.cost;
    r.optAxis = oracle.bestSplit.axis;
    r.optT = oracle.bestSplit.offset;
    r.sahCost = oracle.sahCost;

    const int axis = (req.axis >= 0 && req.axis <= 2) ? req.axis : 0;
    const SplitPlane plane = SplitPlane::AxisAligned(axis, sceneBounds, req.t);
    s.hits.assign(s.rays.size(), RayHit{});
    const auto fs = OptimalSliceEvaluator::ScoreFixedPlane(tris, plane, s.rays, s.hits, s.idx, s.arena, cfg);
    if (fs.valid) {
        r.predCost = fs.composite;
    } else {
        r.predCost = r.sahCost; // a rejected split builds the SAH tree
        r.predDegenerate = true;
    }
    r.valid = true;
    return r;
}

LiveViewRescorer::LiveViewRescorer(std::span<const Triangle> tris, const BoundingBox& sceneBounds,
                                   EvaluatorConfig cfg, std::size_t capacity)
    : tris_(tris), bounds_(sceneBounds), cfg_(cfg),
      requests_(capacity == 0 ? 1 : capacity), results_(capacity == 0 ? 1 : capacity) {
    worker_ = std::thread(&LiveViewRescorer::Worker, this);
}

LiveViewRescorer::~LiveViewRescorer() {
    {
        std::lock_guard<std::mutex> lock(m_);
        stop_ = true;
    }
    cv_.notify_all();
    if (worker_.joinable()) worker_.join();
}

bool LiveViewRescorer::Submit(const RescoreRequest& req) noexcept {
    {
        std::lock_guard<std::mutex> lock(m_);
        if (reqCount_ == requests_.size()) {
            ++dropped_;
            return false;
        }
        requests_[(reqHead_ + reqCount_) % requests_.size()] = req;
        ++reqCount_;
    }
    cv_.notify_one();
    return true;
}

std::size_t LiveViewRescorer::Drain(std::vector<RescoreResult>& out) {
    std::lock_guard<std::mutex> lock(m_);
    const std::size_t n = resCount_;
    for (std::size_t i = 0; i < n; ++i) out.push_back(results_[(resHead_ + i) % results_.size()]);
    resHead_ = (resHead_ + n) % results_.size();
    resCount_ = 0;
    return n;
}

std::uint64_t LiveViewRescorer::Dropped() const noexcept {
    std::lock_guard<std::mutex> lock(m_);
    return dropped_;
}

std::uint64_t LiveViewRescorer::Completed() const noexcept {
    std::lock_guard<std::mutex> lock(m_);
    return completed_;
}

void LiveViewRescorer::Worker() {
    RescoreScratch scratch;
    for (;;) {
        RescoreRequest req;
        {
            std::unique_lock<std::mutex> lock(m_);
            cv_.wait(lock, [&] { return stop_ || reqCount_ > 0; });
            if (stop_) return;
            req = requests_[reqHead_];
            reqHead_ = (reqHead_ + 1) % requests_.size();
            --reqCount_;
        }
        const RescoreResult r = RescoreView(tris_, bounds_, req, cfg_, scratch);
        std::lock_guard<std::mutex> lock(m_);
        if (resCount_ == results_.size()) {
            ++dropped_; // the caller is not draining: drop the oldest-unread policy is not needed, drop this one
            continue;
        }
        results_[(resHead_ + resCount_) % results_.size()] = r;
        ++resCount_;
        ++completed_;
    }
}

} // namespace nosp::spatial
