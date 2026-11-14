// Idea 122: the ONNX runner and the async worker of one network arm. Declarations: x122_net.hpp. Plan:
// .ignore/implementation/plan_occlusion_pooled_masks_async.md, sections 3 and 4.

#include "x122_net.hpp"

#include <algorithm>
#include <array>
#include <chrono>
#include <cmath>
#include <filesystem>
#include <limits>
#include <stdexcept>

namespace nosp::x122 {

namespace {

constexpr const char* kInputName = "camera";      // idea 100's export: input "camera" (batch, 5)
constexpr const char* kOutputName = "keep_prob";  // and output "keep_prob" (batch, N)
const char* const kInputNames[1] = { kInputName };
const char* const kOutputNames[1] = { kOutputName };

std::uint64_t ElapsedNs(std::chrono::steady_clock::time_point from, std::chrono::steady_clock::time_point to) noexcept {
    return static_cast<std::uint64_t>(std::chrono::duration_cast<std::chrono::nanoseconds>(to - from).count());
}

} // namespace

void CameraFeatures(Vector3 camera, Vector3 rig, double unitRadius, std::span<float> out) noexcept {
    if (out.size() < kCameraFeatures) return;
    const double dx = static_cast<double>(camera.x) - static_cast<double>(rig.x);
    const double dy = static_cast<double>(camera.y) - static_cast<double>(rig.y);
    const double dz = static_cast<double>(camera.z) - static_cast<double>(rig.z);
    const double dist = std::sqrt(dx * dx + dy * dy + dz * dz);
    if (!(dist > 0.0) || !(unitRadius > 0.0)) {
        std::fill(out.begin(), out.begin() + kCameraFeatures, std::numeric_limits<float>::quiet_NaN());
        return;
    }
    out[0] = static_cast<float>(dx / dist);
    out[1] = static_cast<float>(dy / dist);
    out[2] = static_cast<float>(dz / dist);
    out[3] = static_cast<float>(std::log(dist / unitRadius));
    out[4] = 1.0f;
}

NetRunner::NetRunner(Ort::Env& env, Ort::MemoryInfo& memInfo, const std::string& onnxPath, std::size_t nodes)
    : features_(kCameraFeatures, 0.0f), probs_(nodes, 0.0f) {
    if (nodes == 0) throw std::runtime_error("network " + onnxPath + ": the tree has no nodes");
    Ort::SessionOptions options;
    options.SetIntraOpNumThreads(1);
    options.SetInterOpNumThreads(1);
    session_ = std::make_unique<Ort::Session>(env, std::filesystem::path(onnxPath).c_str(), options);
    if (session_->GetInputCount() != 1 || session_->GetOutputCount() != 1) {
        throw std::runtime_error("model " + onnxPath + " must have one input and one output");
    }
    Ort::AllocatorWithDefaultOptions allocator;
    const Ort::AllocatedStringPtr inName = session_->GetInputNameAllocated(0, allocator);
    const Ort::AllocatedStringPtr outName = session_->GetOutputNameAllocated(0, allocator);
    if (std::string(inName.get()) != kInputName || std::string(outName.get()) != kOutputName) {
        throw std::runtime_error("model " + onnxPath + " must map camera to keep_prob");
    }
    const auto outShape = session_->GetOutputTypeInfo(0).GetTensorTypeAndShapeInfo().GetShape();
    if (!outShape.empty() && outShape.back() > 0 && static_cast<std::size_t>(outShape.back()) != nodes) {
        throw std::runtime_error("model " + onnxPath + " writes " + std::to_string(outShape.back()) +
                                 " values, the tree has " + std::to_string(nodes) + " nodes");
    }
    const std::array<std::int64_t, 2> inShape = { 1, static_cast<std::int64_t>(kCameraFeatures) };
    const std::array<std::int64_t, 2> outTensorShape = { 1, static_cast<std::int64_t>(nodes) };
    input_ = Ort::Value::CreateTensor<float>(memInfo, features_.data(), features_.size(), inShape.data(), inShape.size());
    output_ = Ort::Value::CreateTensor<float>(memInfo, probs_.data(), probs_.size(), outTensorShape.data(),
                                              outTensorShape.size());
}

void NetRunner::Infer(Vector3 camera, Vector3 rig, double unitRadius) {
    CameraFeatures(camera, rig, unitRadius, features_);
    session_->Run(Ort::RunOptions{ nullptr }, kInputNames, &input_, 1, kOutputNames, &output_, 1);
}

AsyncExactWorker::AsyncExactWorker(std::unique_ptr<NetRunner> runner, const NetTree& tree, Vector3 rig, double unitRadius,
                                   float tau, std::span<const std::uint8_t> removable)
    : runner_(std::move(runner)),
      tree_(&tree),
      rig_(rig),
      unitRadius_(unitRadius),
      tau_(tau),
      removable_(removable.begin(), removable.end()),
      keep_(removable.size(), std::uint8_t{ 0 }),
      stack_(tree.Nodes(), std::int32_t{ 0 }),
      slot_(removable.size()) {
    if (!runner_) throw std::invalid_argument("async worker needs a network runner");
    thread_ = std::thread(&AsyncExactWorker::Loop, this);
}

AsyncExactWorker::~AsyncExactWorker() {
    {
        std::lock_guard<std::mutex> lock(mu_);
        stop_ = true;
    }
    cv_.notify_one();
    if (thread_.joinable()) thread_.join();
}

void AsyncExactWorker::Post(std::uint32_t frame, Vector3 camera) noexcept {
    {
        std::lock_guard<std::mutex> lock(mu_);
        requestFrame_ = frame;
        requestCamera_ = camera;
        pending_ = true;
    }
    cv_.notify_one();
}

void AsyncExactWorker::Loop() {
    for (;;) {
        std::uint32_t frame = 0;
        Vector3 camera{};
        {
            std::unique_lock<std::mutex> lock(mu_);
            cv_.wait(lock, [this] { return pending_ || stop_; });
            if (stop_) return;
            frame = requestFrame_;
            camera = requestCamera_;
            pending_ = false;
        }
        try {
            const auto t0 = std::chrono::steady_clock::now();
            runner_->Infer(camera, rig_, unitRadius_);
            WalkKeep(*tree_, runner_->Probs(), tau_, keep_, stack_);
            ForceNonRemovable(removable_, keep_);
            const auto t1 = std::chrono::steady_clock::now();
            slot_.Publish(frame, ElapsedNs(t0, t1), keep_);
        } catch (const std::exception& e) {
            error_ = e.what();
            failed_.store(true, std::memory_order_release);
            return;
        }
    }
}

} // namespace nosp::x122
