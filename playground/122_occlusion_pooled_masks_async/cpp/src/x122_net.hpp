#pragma once

// Idea 122 (pooled region masks, exact mask one frame late): the ONNX side. NetRunner is one idea 100 network session with
// its tensors bound to its own buffers (RAII: Ort owns the session, the runner owns the buffers). AsyncExactWorker is the
// second thread of one arm: it takes the camera of a frame, runs the network and the walk, and publishes the exact mask
// through a HandoffSlot. The render thread never waits for it. Plan: .ignore/implementation/plan_occlusion_pooled_masks_async.md,
// sections 3 and 4.
//
// Network contract (idea 100, train_nodes.py): input "camera" (1, 5) float32 = unit(camera - rig) (3), log(|camera - rig| /
// unit radius) (1), 1.0 (bias); output "keep_prob" (1, N) float32, one value per tree node.

#include "x122_pool.hpp"

#include "nosp/Core.hpp"

#include "onnxruntime_cxx_api.h"

#include <atomic>
#include <condition_variable>
#include <cstddef>
#include <cstdint>
#include <memory>
#include <mutex>
#include <span>
#include <string>
#include <thread>
#include <vector>

namespace nosp::x122 {

/// Length of the network's camera row (idea 100's N_FEATURES).
constexpr std::size_t kCameraFeatures = 5;

/// The network's camera row for one camera: unit(camera - rig), log(|camera - rig| / unitRadius), 1.0. NaN values when the
/// camera is at the rig centre (the tool refuses such a path before any run). Writes kCameraFeatures floats; allocates nothing.
void CameraFeatures(Vector3 camera, Vector3 rig, double unitRadius, std::span<float> out) noexcept;

/// One idea 100 network session with its input and output bound to its own buffers. Owned by one thread at a time: the
/// render thread (exact_now arm) or the async worker of its arm. Throws std::runtime_error when the model does not match.
class NetRunner {
public:
    NetRunner(Ort::Env& env, Ort::MemoryInfo& memInfo, const std::string& onnxPath, std::size_t nodes);
    ~NetRunner() = default;
    NetRunner(const NetRunner&) = delete;
    NetRunner& operator=(const NetRunner&) = delete;

    /// Writes the camera row and runs the session; the N probabilities are then in Probs(). Allocates nothing of its own.
    void Infer(Vector3 camera, Vector3 rig, double unitRadius);

    [[nodiscard]] std::span<const float> Probs() const noexcept { return probs_; }

private:
    std::unique_ptr<Ort::Session> session_;
    std::vector<float> features_; ///< kCameraFeatures floats, bound to the input tensor
    std::vector<float> probs_;    ///< N floats, bound to the output tensor
    Ort::Value input_{ nullptr };
    Ort::Value output_{ nullptr };
};

/// The async thread of one network arm (one std::thread, started in the constructor, stopped and joined in the destructor).
/// Post hands it the camera of a frame as the pending request: a request that is still unread is replaced (latest wins). The
/// worker computes the exact mask of the request (features, network, walk, non-removable groups kept) and publishes it into
/// its slot. The render thread reads the slot with TryTake and never waits for the network.
class AsyncExactWorker {
public:
    /// \p tree and \p removable must outlive the worker. The runner is moved in; the worker is its only user from now on.
    AsyncExactWorker(std::unique_ptr<NetRunner> runner, const NetTree& tree, Vector3 rig, double unitRadius, float tau,
                     std::span<const std::uint8_t> removable);
    ~AsyncExactWorker();
    AsyncExactWorker(const AsyncExactWorker&) = delete;
    AsyncExactWorker& operator=(const AsyncExactWorker&) = delete;

    /// Render thread. Replaces the pending request with the camera of frame \p frame and wakes the worker. Holds the request
    /// lock only to copy four values, so it never waits for the network.
    void Post(std::uint32_t frame, Vector3 camera) noexcept;

    /// Render thread. Takes the exact mask published for an earlier request, if one is ready (see HandoffSlot::TryTake).
    [[nodiscard]] bool TryTake(std::span<std::uint8_t> out, std::uint32_t& frame, std::uint64_t& busyNs) noexcept {
        return slot_.TryTake(out, frame, busyNs);
    }

    /// True once the worker has stopped on an error; Error() then names it. Safe to call from any thread.
    [[nodiscard]] bool Failed() const noexcept { return failed_.load(std::memory_order_acquire); }
    [[nodiscard]] const std::string& Error() const noexcept { return error_; }

private:
    void Loop();

    std::unique_ptr<NetRunner> runner_;
    const NetTree* tree_ = nullptr;
    Vector3 rig_{};
    double unitRadius_ = 1.0;
    float tau_ = 0.0f;
    std::vector<std::uint8_t> removable_; ///< G bytes, copied at construction
    std::vector<std::uint8_t> keep_;      ///< G bytes: the worker's exact mask before it is published
    std::vector<std::int32_t> stack_;     ///< N indices: the walk's stack
    HandoffSlot slot_;

    std::mutex mu_;
    std::condition_variable cv_;
    bool pending_ = false;
    bool stop_ = false;
    std::uint32_t requestFrame_ = 0;
    Vector3 requestCamera_{};

    std::atomic<bool> failed_{ false };
    std::string error_;
    std::thread thread_;
};

} // namespace nosp::x122
