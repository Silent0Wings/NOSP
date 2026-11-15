#pragma once

// Idea 126: the network side. NetRunner is one per-cell network session (ONNX Runtime, one session per seed, tensors bound to
// its own buffers). MaskWorker is the second thread of one predictive arm: the render thread posts the predicted pose of a
// frame, the worker runs the network and publishes the mask through a triple slot; neither side waits for the other. Plan:
// .ignore/implementation/plan_free_view_predictive_masks.md, sections 3 and 4.
//
// Network contract [ambigious] [need revision]: input "features" (1, 9) float32 = (position - rig) / unit radius (3),
// forward (3), up (3); output "keep_prob" (1, cells) float32, one probability per cell in tree order. A cell is kept when its
// probability is at least tau, or when it is not removable (never culled by the mask).

#include "x126_core.hpp"

#include "onnxruntime_cxx_api.h"

#include <atomic>
#include <cstddef>
#include <cstdint>
#include <memory>
#include <span>
#include <string>
#include <thread>
#include <vector>

namespace nosp::x126 {

constexpr std::size_t kNetInputs = 9;

class NetRunner {
public:
    /// Loads the session at \p onnxPath and binds its input and output. Throws std::runtime_error on a failure.
    NetRunner(Ort::Env& env, const std::string& onnxPath, std::size_t cells);
    ~NetRunner() = default;
    NetRunner(const NetRunner&) = delete;
    NetRunner& operator=(const NetRunner&) = delete;

    /// Writes the features of \p pose and runs the session; the probabilities are then in Probs(). Allocates nothing of its
    /// own (ONNX Runtime may allocate inside Run).
    void Infer(const Pose& pose, V3 rig, float unitRadius);

    [[nodiscard]] std::span<const float> Probs() const noexcept { return probs_; }

private:
    Ort::MemoryInfo memInfo_; ///< set in the constructor's initializer list (declared first: the tensors bind to it)
    std::unique_ptr<Ort::Session> session_;
    std::vector<float> features_;
    std::vector<float> probs_;
    Ort::Value input_{ nullptr };
    Ort::Value output_{ nullptr };
};

/// The async thread of one predictive arm (started in the constructor, stopped and joined in the destructor).
class MaskWorker {
public:
    /// \p removable: one byte per cell (non-removable cells are kept in every mask). The runner is moved in.
    MaskWorker(std::unique_ptr<NetRunner> runner, std::span<const std::uint8_t> removable, float tau, V3 rig, float unitRadius);
    ~MaskWorker();
    MaskWorker(const MaskWorker&) = delete;
    MaskWorker& operator=(const MaskWorker&) = delete;

    /// Render thread. Posts the pose predicted for \p targetFrame in epoch \p epoch (latest wins). Never waits.
    void Post(std::uint32_t epoch, std::uint32_t targetFrame, const Pose& predicted) noexcept;

    /// Render thread. The newest published mask (nullptr before the first one). \p fresh: published since the last call.
    [[nodiscard]] const MaskMessage* Latest(bool& fresh) noexcept { return masks_.Acquire(fresh); }

    /// Number of inferences the worker has finished (read by the render thread for the profile pass).
    [[nodiscard]] std::uint64_t InferCalls() const noexcept { return inferCalls_.load(std::memory_order_acquire); }

    /// True once the worker stopped on an error; Error() names it.
    [[nodiscard]] bool Failed() const noexcept { return failed_.load(std::memory_order_acquire); }
    [[nodiscard]] const std::string& Error() const noexcept { return error_; }

private:
    void Loop();
    /// A mask message whose keep array is sized once, so the worker never allocates while publishing.
    [[nodiscard]] static MaskMessage ProtoMessage(std::size_t cells);

    std::unique_ptr<NetRunner> runner_;
    std::vector<std::uint8_t> removable_;
    float tau_ = 0.0f;
    V3 rig_{};
    float unitRadius_ = 1.0f;
    std::uint64_t seq_ = 0;             ///< render thread only
    TripleSlot<MaskRequest> requests_;
    TripleSlot<MaskMessage> masks_;
    std::atomic<bool> stop_{ false };
    std::atomic<bool> failed_{ false };
    std::atomic<std::uint64_t> inferCalls_{ 0 };
    std::string error_;
    std::thread thread_;
};

} // namespace nosp::x126
