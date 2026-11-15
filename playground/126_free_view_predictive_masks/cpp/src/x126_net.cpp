// Idea 126: the network runner and the mask worker (declarations and contracts: x126_net.hpp). Plan:
// .ignore/implementation/plan_free_view_predictive_masks.md.

#include "x126_net.hpp"

#include <array>
#include <filesystem>
#include <stdexcept>

namespace nosp::x126 {

namespace {

constexpr const char* kInputName = "features";
constexpr const char* kOutputName = "keep_prob";

} // namespace

NetRunner::NetRunner(Ort::Env& env, const std::string& onnxPath, std::size_t cells)
    : memInfo_(Ort::MemoryInfo::CreateCpu(OrtArenaAllocator, OrtMemTypeDefault)),
      features_(kNetInputs, 0.0f),
      probs_(cells, 0.0f) {
    if (cells == 0) throw std::runtime_error("network " + onnxPath + ": the tree has no cells");
    Ort::SessionOptions options;
    options.SetIntraOpNumThreads(1);
    options.SetInterOpNumThreads(1);
    session_ = std::make_unique<Ort::Session>(env, std::filesystem::path(onnxPath).c_str(), options);
    if (session_->GetInputCount() != 1 || session_->GetOutputCount() != 1) {
        throw std::runtime_error("model " + onnxPath + " must have one input and one output");
    }
    const std::array<std::int64_t, 2> inShape{ 1, static_cast<std::int64_t>(kNetInputs) };
    const std::array<std::int64_t, 2> outShape{ 1, static_cast<std::int64_t>(cells) };
    input_ = Ort::Value::CreateTensor<float>(memInfo_, features_.data(), features_.size(), inShape.data(), inShape.size());
    output_ = Ort::Value::CreateTensor<float>(memInfo_, probs_.data(), probs_.size(), outShape.data(), outShape.size());
}

void NetRunner::Infer(const Pose& pose, V3 rig, float unitRadius) {
    const float inv = unitRadius > 0.0f ? 1.0f / unitRadius : 1.0f;
    const V3 rel = (pose.pos - rig) * inv;
    features_[0] = rel.x;
    features_[1] = rel.y;
    features_[2] = rel.z;
    features_[3] = pose.fwd.x;
    features_[4] = pose.fwd.y;
    features_[5] = pose.fwd.z;
    const V3 up = UpFromForward(pose.fwd);
    features_[6] = up.x;
    features_[7] = up.y;
    features_[8] = up.z;
    const char* const inNames[1] = { kInputName };
    const char* const outNames[1] = { kOutputName };
    session_->Run(Ort::RunOptions{ nullptr }, inNames, &input_, 1, outNames, &output_, 1);
}

MaskMessage MaskWorker::ProtoMessage(std::size_t cells) {
    MaskMessage m;
    m.keep.assign(cells, 0);
    return m;
}

MaskWorker::MaskWorker(std::unique_ptr<NetRunner> runner, std::span<const std::uint8_t> removable, float tau, V3 rig,
                       float unitRadius)
    : runner_(std::move(runner)),
      removable_(removable.begin(), removable.end()),
      tau_(tau),
      rig_(rig),
      unitRadius_(unitRadius),
      requests_(MaskRequest{}),
      masks_(ProtoMessage(removable.size())) {
    thread_ = std::thread([this] { Loop(); });
}

MaskWorker::~MaskWorker() {
    stop_.store(true, std::memory_order_release);
    if (thread_.joinable()) thread_.join();
}

void MaskWorker::Post(std::uint32_t epoch, std::uint32_t targetFrame, const Pose& predicted) noexcept {
    MaskRequest& r = requests_.Writable();
    r.epoch = epoch;
    r.targetFrame = targetFrame;
    r.predicted = predicted;
    requests_.Publish();
}

void MaskWorker::Loop() {
    try {
        const std::size_t cells = removable_.size();
        while (!stop_.load(std::memory_order_acquire)) {
            bool fresh = false;
            const MaskRequest* latest = requests_.Acquire(fresh);
            if (latest == nullptr || !fresh) {
                std::this_thread::yield();
                continue;
            }
            const MaskRequest req = *latest;
            const std::uint64_t t0 = NowNs();
            runner_->Infer(req.predicted, rig_, unitRadius_);
            const std::span<const float> p = runner_->Probs();
            MaskMessage& m = masks_.Writable();
            m.epoch = req.epoch;
            m.targetFrame = req.targetFrame;
            m.predicted = req.predicted;
            for (std::size_t c = 0; c < cells; ++c) {
                m.keep[c] = (p[c] >= tau_ || removable_[c] == 0) ? 1 : 0;
            }
            m.inferNs = NowNs() - t0;
            masks_.Publish();
            inferCalls_.fetch_add(1, std::memory_order_acq_rel);
        }
    } catch (const std::exception& e) {
        error_ = e.what();
        failed_.store(true, std::memory_order_release);
    }
}

} // namespace nosp::x126
