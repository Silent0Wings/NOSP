#pragma once

// Idea 125 (header-only): idea 100's camera network and its tree walk, for ONE camera position per miss.
//   CameraFeatures  node_core.camera_features for one pose: unit direction (camera - rig) (3), log(|camera - rig| / unit radius)
//                   (1), and 1.0 (bias). Five floats, no per-group work.
//   CameraNet       idea 100's exported graph (input "camera" (batch, 5), output "keep_prob" (batch, N), sigmoid, one keep
//                   probability per TREE NODE) in onnxruntime: one session, the input and output tensors bound once to
//                   fixed buffers (fixed shape (1, 5) -> (1, N)), so a call holds no allocation of ours. The session is opened
//                   before the timed loop. Rework 2026-11-16 (owner request): the intra-op thread count is EXPLICIT (the flow
//                   measures 1, 4 and 8 in its infer stage and passes the pick), inter-op 1, sequential execution, graph
//                   optimisation ORT_ENABLE_ALL.
//   WalkTree        node_core.walk_batch for one pose: a tested node with keep_prob >= tau tests its children (an inner node) or
//                   keeps its group (a leaf); a node below tau drops its subtree. Groups are written as 0/1 per group.
// Plan: .ignore/implementation/plan_occlusion_live_cache_rebuilt.md, section 3. Idea 100's rule, not a port of its tool.

#include <onnxruntime_cxx_api.h>

#include <algorithm>
#include <array>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <filesystem>
#include <memory>
#include <stdexcept>
#include <string>
#include <vector>

namespace nosp::x125 {

inline constexpr std::size_t kCameraFeatureDim = 5;
inline constexpr const char* kNetInputName = "camera";      // idea 100's export: input "camera" (batch, 5)
inline constexpr const char* kNetOutputName = "keep_prob";  // and output "keep_prob" (batch, N), N = tree nodes

/// The five camera features of one position (idea 100's camera_features, one row). False when the camera is at the rig centre
/// (no direction) or the unit radius is not positive.
inline bool CameraFeatures(double cx, double cy, double cz, double rx, double ry, double rz, double unitRadius,
                           float* out) noexcept {
    const double dx = cx - rx;
    const double dy = cy - ry;
    const double dz = cz - rz;
    const double r = std::sqrt(dx * dx + dy * dy + dz * dz);
    if (!(r > 0.0) || !(unitRadius > 0.0)) return false;
    out[0] = static_cast<float>(dx / r);
    out[1] = static_cast<float>(dy / r);
    out[2] = static_cast<float>(dz / r);
    out[3] = static_cast<float>(std::log(r / unitRadius));
    out[4] = 1.0f;
    return true;
}

/// Idea 100's walk for one pose. \p kp holds N keep probabilities (node order, breadth-first: children have larger ids), \p left,
/// \p right, \p group the tree (left -1 for a leaf, group -1 for an inner node). \p tested is N scratch bytes and \p keptGroup
/// groupCount bytes; both are overwritten. Returns the number of nodes whose probability was read (idea 100's nodes_tested).
/// Groups that are not kept are 0; the caller adds the non-removable cells (always drawn).
inline std::size_t WalkTree(const float* kp, std::size_t nodes, double tau, const std::int32_t* left, const std::int32_t* right,
                            const std::int32_t* group, std::uint8_t* tested, std::uint8_t* keptGroup,
                            std::size_t groupCount) noexcept {
    std::fill_n(tested, nodes, std::uint8_t{ 0 });
    std::fill_n(keptGroup, groupCount, std::uint8_t{ 0 });
    tested[0] = 1;
    std::size_t visited = 0;
    for (std::size_t k = 0; k < nodes; ++k) {
        if (tested[k] == 0) continue;
        ++visited;
        const bool ok = static_cast<double>(kp[k]) >= tau;
        if (left[k] < 0) {
            if (ok) keptGroup[static_cast<std::size_t>(group[k])] = 1;
        } else if (ok) {
            tested[static_cast<std::size_t>(left[k])] = 1;
            tested[static_cast<std::size_t>(right[k])] = 1;
        }
    }
    return visited;
}

/// One opened network: its session and the bound tensors. Owns the feature and probability buffers; Run() writes Probs().
class CameraNet {
public:
    /// Opens \p onnxPath with \p intraThreads intra-op threads (one inter-op thread, sequential, ORT_ENABLE_ALL), checks the
    /// names and the output width against \p nodes, binds the tensors and runs once (untimed warm-up). False with \p err on any
    /// failure.
    [[nodiscard]] bool Open(Ort::Env& env, const Ort::MemoryInfo& mem, const std::string& onnxPath, std::size_t nodes,
                            int intraThreads, std::string& err) {
        try {
            if (intraThreads < 1) {
                err = "the onnxruntime intra-op thread count must be at least 1";
                return false;
            }
            threads_ = intraThreads;
            Ort::SessionOptions options;
            options.SetIntraOpNumThreads(intraThreads);
            options.SetInterOpNumThreads(1);
            options.SetExecutionMode(ExecutionMode::ORT_SEQUENTIAL);
            options.SetGraphOptimizationLevel(GraphOptimizationLevel::ORT_ENABLE_ALL);
            session_ = std::make_unique<Ort::Session>(env, std::filesystem::path(onnxPath).c_str(), options);
            if (session_->GetInputCount() != 1 || session_->GetOutputCount() != 1) {
                err = "model " + onnxPath + " must have one input and one output";
                return false;
            }
            Ort::AllocatorWithDefaultOptions allocator;
            const Ort::AllocatedStringPtr inName = session_->GetInputNameAllocated(0, allocator);
            const Ort::AllocatedStringPtr outName = session_->GetOutputNameAllocated(0, allocator);
            if (std::string(inName.get()) != kNetInputName || std::string(outName.get()) != kNetOutputName) {
                err = "model " + onnxPath + " must map camera to keep_prob";
                return false;
            }
            in_.assign(kCameraFeatureDim, 0.0f);
            out_.assign(nodes, 0.0f);
            const std::array<std::int64_t, 2> inShape = { 1, static_cast<std::int64_t>(kCameraFeatureDim) };
            const std::array<std::int64_t, 2> outShape = { 1, static_cast<std::int64_t>(nodes) };
            input_ = Ort::Value::CreateTensor<float>(mem, in_.data(), in_.size(), inShape.data(), inShape.size());
            output_ = Ort::Value::CreateTensor<float>(mem, out_.data(), out_.size(), outShape.data(), outShape.size());
            Run();
            // [ambigious] [need revision]: the output-shape check uses onnxruntime's GetTensorTypeAndShapeInfo, not compiled yet.
            const auto shape = output_.GetTensorTypeAndShapeInfo().GetShape();
            if (shape.empty() || shape.back() != static_cast<std::int64_t>(nodes)) {
                err = "model " + onnxPath + " does not output one probability per tree node (" + std::to_string(nodes) + ")";
                return false;
            }
        } catch (const std::exception& e) {
            err = std::string("onnxruntime: ") + e.what();
            return false;
        }
        return true;
    }

    /// The five feature inputs of the next call (write them before Run()).
    [[nodiscard]] float* Features() noexcept { return in_.data(); }
    /// The keep probabilities of the last Run() (one per tree node).
    [[nodiscard]] const float* Probs() const noexcept { return out_.data(); }
    /// The intra-op thread count the session was opened with.
    [[nodiscard]] int Threads() const noexcept { return threads_; }

    /// One inference on the bound tensors. Allocates nothing of ours.
    void Run() {
        static const char* const kIn[1] = { kNetInputName };
        static const char* const kOut[1] = { kNetOutputName };
        session_->Run(Ort::RunOptions{ nullptr }, kIn, &input_, 1, kOut, &output_, 1);
    }

private:
    std::unique_ptr<Ort::Session> session_;
    std::vector<float> in_;
    std::vector<float> out_;
    Ort::Value input_{ nullptr };
    Ort::Value output_{ nullptr };
    int threads_ = 1;
};

} // namespace nosp::x125
