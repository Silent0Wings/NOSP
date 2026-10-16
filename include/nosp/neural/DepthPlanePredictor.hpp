#pragma once

// DepthPlanePredictor — Model 3 runtime decoder (backlog
// `depth-and-plane-predictor`, idea 08, plan Stage 1 Item 4 / Stage 2 Item 6).
//
// STATUS: implemented 2026-10-16 (src/neural/DepthPlanePredictor.cpp), tested in
// tests/neural/test_depth_plane_predictor.cpp against a real exported Model 3.
//
// Contract: `.ignore/implementation/depthplane_frozen_contract.md` section 4.
//
// ONNX contract (`assets/neural/nosp_model3_depth_plane.onnx`):
//   input   camera_pose      float32 [B, 7]
//   outputs depth_logits     float32 [B, 4]
//           node_axis_logits float32 [B, 7, 3]
//           node_offset      float32 [B, 7]   already rescaled into [0.1, 0.9]
//           node_present     float32 [B, 7]   1.0 iff i < 2^argmax(depth) - 1
//
// Model 1 and Model 2 contracts are untouched: separate file, separate tensors.
//
// DECODE RULES (pinned)
//   * depth = argmax(depth_logits); ties keep the LOWEST budget.
//   * node i is ACTIVE iff i < PlaneCountForBudget(depth). `node_present` is
//     cross-checked against that derivation and a disagreement is a load-time
//     contract violation, not a silent clamp.
//   * axis = argmax(node_axis_logits[b][i]); ties keep the lowest axis.
//   * offset = clamp(node_offset[b][i], 0.05, 0.95).
//
// REFUSAL CONTRACT (HTP `unbound_model_refused`)
//   A model whose metadata lacks `nosp.dataset_sha256` is REFUSED at
//   construction (IsReady() == false, LastError() names the missing key). There
//   is no fallback path that runs an unbound model.
//
// ZERO-ALLOCATION CONTRACT
//   All output tensor scratch is owned by the predictor and reused across
//   calls; Predict()/PredictBatch() into caller-provided DepthPlanePrediction
//   storage allocate nothing after warm-up. DepthPlanePrediction holds only
//   std::array members, so the caller can keep one on the stack.

#include "nosp/Core.hpp"
#include "nosp/neural/DynamicPartitionController.hpp" // SplitPredictor, SplitPrediction
#include "nosp/spatial/DepthPlaneLabeler.hpp"        // budget / node-table constants
#include "nosp/spatial/SplitConstrainedBuilder.hpp"  // BuildArena, BuildConfig, PlaneNode
#include "nosp/spatial/TraversalKernel.hpp"          // FlatBVH, Triangle

#include <array>
#include <cstdint>
#include <memory>
#include <span>
#include <string>

namespace nosp::neural {

/// Why a DepthPlanePredictor is not usable. `Ok` is the only usable value.
enum class DepthPlaneStatus : std::uint8_t {
    Ok = 0,
    Uninitialized,    ///< ONNX Runtime unavailable or the session failed to load
    MissingMetadata,  ///< a required `nosp.*` metadata key is absent (refused)
    BadShapes,        ///< an output tensor has the wrong shape (named in LastError)
    Unbound,          ///< `nosp.dataset_sha256` present but the caller's dataset differs
    InferenceFailed,  ///< RunInference returned nothing usable
};

/// One decoded Model 3 prediction for ONE pose.
///
/// POD-only (`std::array`), so it is stack-allocatable and free of hidden
/// allocations exactly as the zero-allocation contract requires.
struct DepthPlanePrediction {
    std::uint32_t depth = 0;   ///< argmax over depth_logits, in [0, 3]
    std::array<std::int32_t, spatial::kDepthPlaneMaxNodes> axis{ -1, -1, -1, -1, -1, -1, -1 };
    std::array<float, spatial::kDepthPlaneMaxNodes> offset{ 0.5f, 0.5f, 0.5f, 0.5f, 0.5f, 0.5f, 0.5f };
    std::array<bool, spatial::kDepthPlaneMaxNodes> present{ false, false, false, false, false, false, false };
    std::array<float, spatial::kDepthPlaneBudgetCount> depthLogits{ 0.0f, 0.0f, 0.0f, 0.0f };
    std::uint32_t planeCount = 0; ///< == PlaneCountForBudget(depth)

    /// True when node \p i is part of this prediction's budget.
    [[nodiscard]] bool NodeActive(std::uint32_t i) const noexcept {
        return i < spatial::kDepthPlaneMaxNodes && present[i];
    }
};

/// RAII ONNX-backed decoder for Model 3 (nosp::neural).
///
/// Non-copyable, movable. Owns exactly one Ort::Session through
/// OnnxRuntimeBridge and reuses its output buffers across calls.
class DepthPlanePredictor {
public:
    // -- frozen ONNX names (contract section 4) -----------------------------
    static constexpr const char* kInputName       = "camera_pose";
    static constexpr const char* kDepthLogitsName = "depth_logits";
    static constexpr const char* kAxisLogitsName  = "node_axis_logits";
    static constexpr const char* kOffsetName      = "node_offset";
    static constexpr const char* kPresentName     = "node_present";
    /// Required metadata keys, in the order LastError() reports them.
    static constexpr const char* kMetaDatasetSha = "nosp.dataset_sha256";
    static constexpr const char* kMetaMeshSha    = "nosp.mesh_sha256";
    static constexpr const char* kMetaCkptSha    = "nosp.checkpoint_sha256";
    static constexpr const char* kMetaScene      = "nosp.scene_source";
    static constexpr const char* kMetaBudgetMode = "nosp.budget_mode";

    /// Loads \p onnxPath and validates the full contract BEFORE returning.
    /// On any violation the object is constructed but not ready:
    /// IsReady() == false and LastError() names the offending tensor or key.
    explicit DepthPlanePredictor(const std::string& onnxPath);

    /// Same, with an expected dataset fingerprint for the `Unbound` check.
    /// An empty \p expectedDatasetSha256 skips that check.
    DepthPlanePredictor(const std::string& onnxPath, const std::string& expectedDatasetSha256);

    ~DepthPlanePredictor();

    DepthPlanePredictor(const DepthPlanePredictor&) = delete;
    DepthPlanePredictor& operator=(const DepthPlanePredictor&) = delete;
    DepthPlanePredictor(DepthPlanePredictor&&) noexcept;
    DepthPlanePredictor& operator=(DepthPlanePredictor&&) noexcept;

    [[nodiscard]] bool IsReady() const noexcept;
    [[nodiscard]] DepthPlaneStatus Status() const noexcept;
    /// One actionable sentence; empty when ready.
    [[nodiscard]] const std::string& LastError() const noexcept;
    /// Value of one `nosp.*` metadata key, or "" when absent.
    [[nodiscard]] const std::string& Metadata(const std::string& key) const;

    /// Decode ONE normalized 7-D pose (the Model 1 encoding; reusing a second
    /// normalizer here is forbidden by the contract).
    [[nodiscard]] bool Predict(std::span<const float> pose, DepthPlanePrediction& out);

    /// Decode \p batch poses laid out row-major as batch * 7 floats.
    /// \p out must hold at least \p batch entries. One bound zero-allocation ORT
    /// call PER POSE: the bridge's pre-bound path is batch 1, and a dynamic batch
    /// would take its allocating general path.
    [[nodiscard]] bool PredictBatch(std::span<const float> poses, std::uint32_t batch,
                                    std::span<DepthPlanePrediction> out);

    /// Wall time of the last ORT call (ms), for the runtime replay report.
    [[nodiscard]] float LastInferenceLatencyMs() const noexcept;
    [[nodiscard]] std::uint64_t InferenceCount() const noexcept;

    /// Convert a prediction into the preorder forced-plane list
    /// SplitConstrainedBuilder::BuildWithSplitTree consumes. `out` must hold at
    /// least spatial::kDepthPlaneMaxNodes entries; returns the number written
    /// (always kDepthPlaneMaxNodes, with inactive nodes carrying present=false
    /// so the preorder indexing stays exact).
    [[nodiscard]] static std::uint32_t ToPreorderPlanes(
        const DepthPlanePrediction& p,
        std::span<spatial::SplitConstrainedBuilder::PlaneNode> out) noexcept;

    /// Convenience tree build: decode -> ToPreorderPlanes -> BuildWithSplitTree.
    /// Predictions change cost, never correctness (oracle parity is enforced by
    /// `oracle_parity_predicted_trees`, not by this function).
    [[nodiscard]] static spatial::FlatBVH BuildPredictedTree(
        std::span<const spatial::Triangle> tris, const DepthPlanePrediction& p,
        const spatial::BuildConfig& cfg, spatial::BuildArena& arena);

private:
    struct Impl;
    std::unique_ptr<Impl> impl_;
};

/// Adapts DepthPlanePredictor onto the existing SplitPredictor seam so the
/// controller can select Model 3 with its own slot.
///
/// IMPORTANT: this adapter publishes the ROOT plane only, which keeps the
/// controller's existing root-only path bit-identical (plan section 1.2 item 5:
/// "the root-only path stays bit-identical"). The multi-level tree is produced
/// by BuildPredictedTree / BuildWithSplitTree, not through this seam.
class DepthPlaneSplitPredictor final : public SplitPredictor {
public:
    explicit DepthPlaneSplitPredictor(DepthPlanePredictor& predictor) noexcept
        : predictor_(&predictor) {}

    bool Predict(std::span<const float> features, SplitPrediction& out) override;
    [[nodiscard]] const char* Name() const noexcept override { return "Model3DepthPlane"; }

    /// The full decode of the most recent Predict() call, for consumers that
    /// want the tree rather than the root plane.
    [[nodiscard]] const DepthPlanePrediction& LastPrediction() const noexcept { return last_; }

private:
    DepthPlanePredictor* predictor_;   ///< BORROWED (RAII owner is the caller)
    DepthPlanePrediction last_{};
};

} // namespace nosp::neural
