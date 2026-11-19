#pragma once

#include "nosp/Core.hpp"
#include <array>
#include <memory>
#include <span>
#include <string>
#include <vector>
#include <cstddef>
#include <cstdint>

// Forward declaration for ONNX Runtime types
namespace Ort {
    class Env;
    class Session;
    class SessionOptions;
    class MemoryInfo;
    class Value;
    class RunOptions;
    struct TypeInfo;
}

namespace nosp::neural {

/// ONNX Runtime session configuration
struct OnnxSessionConfig {
    std::string modelPath;              ///< Path to the ONNX model file
    std::uint32_t intraOpNumThreads = 1; ///< Number of threads for intra-op parallelism
    std::uint32_t interOpNumThreads = 1; ///< Number of threads for inter-op parallelism
    bool enableMemoryArena = true;     ///< Enable memory arena for zero-allocation inference
    bool useDirectML = false;          ///< Use DirectML provider (Windows only)
    bool useCUDA = false;              ///< Use CUDA provider
    int loggingLevel = 2;               ///< OrtLoggingLevel: 0=Verbose, 1=Info, 2=Warning (default), 3=Error, 4=Fatal
    /// Serve the Model 2 LUT contract from a deterministic in-process backend
    /// instead of ONNX Runtime (no session, no model file read). Opt-in only:
    /// the default false keeps every existing caller's behaviour (including
    /// nullptr from the factories when ORT is absent). Outputs: axis_offset =
    /// {1/3, 1/3, 1/3, 0.5} and view_depth_distance = 0.5 (the median split).
    bool useMockBackend = false;
};

/// Input tensor specification
struct InputTensorSpec {
    std::string name;                  ///< Input name in the ONNX model
    std::vector<std::int64_t> shape;   ///< Tensor shape (excluding batch dimension)
    int dataType = 1;                  ///< ONNX data type (1 = float32)
};

/// Output tensor specification
struct OutputTensorSpec {
    std::string name;                  ///< Output name in the ONNX model
    std::vector<std::int64_t> shape;   ///< Expected output shape
    int dataType = 1;                  ///< Expected ONNX data type
};

/// Session information and statistics
struct SessionInfo {
    std::string modelPath;
    std::size_t inputCount = 0;
    std::size_t outputCount = 0;
    std::vector<std::string> inputNames;
    std::vector<std::string> outputNames;
    std::vector<std::vector<std::int64_t>> inputShapes;
    std::vector<std::vector<std::int64_t>> outputShapes;
    std::vector<int> inputElementTypes;   ///< ONNX element types per input (1 = float32)
    std::vector<int> outputElementTypes;  ///< ONNX element types per output (1 = float32)
    std::string featureContractVersion;   ///< metadata_props nosp.feature_contract_version; "" when the model has none
    bool isValid = false;
};

/// The input-feature contract this runtime encodes (model-metadata). Keep equal to
/// FEATURE_CONTRACT_VERSION in tools/training/onnx_provenance.py, which stamps it as
/// `nosp.feature_contract_version` on every export. A model stamped with another
/// version is refused at load; a model with no stamp loads with a warning, because
/// every shipped asset predates the key.
inline constexpr const char* kFeatureContractVersion = "1";

/// Inference result containing output tensors
struct InferenceResult {
    std::vector<std::vector<float>> outputs;  ///< Output tensor data (float32)
    std::vector<std::vector<std::int64_t>> outputShapes; ///< Shapes of output tensors
    bool success = false;
    std::string errorMessage;
};

// --- Frozen ONNX output-name contracts (single source of truth) --------------
//
// These lists are the Model 1 / Model 2 expected-output sets consumed by the
// bridge factories (CreateModel1Bridge / CreateModel2Bridge) and the
// controller's ONNX predictors (DynamicPartitionController.cpp). They are
// declared in EXPORT ORDER to mirror the graphs train_model1.py /
// export_model2_onnx.py write, but every consumer binds outputs BY NAME in
// session order, so graph order is never load-bearing.
//
// EXTENDING: a Model 1 output is ONE line appended to `kModel1OutputNames`
// below. Signature validation follows the list automatically (it is
// exact-count), and every binding loop already maps outputs it does not
// consume to a discard slot, so nothing else changes until a decoder wants to
// READ the new output. `mode_logits` was added exactly that way by the
// `view-depth-mode-classification-head` entry and IS decoded (not discarded):
// see RunModel1Inference and DynamicPartitionController's OnnxSplitPredictor.
inline constexpr const char* kModel1OutputNames[] = {
    "axis_logits",         ///< [1, 3] argmax -> split axis
    "split_offset",        ///< [1, 1] normalized split offset
    "view_depth_distance", ///< [1, 1] camera-relative view-aligned split position
    "mode_logits",         ///< [1, 4] split-mode logits, argmax -> class (0=X, 1=Y, 2=Z, 3=VIEW_DEPTH_MODE)
};
inline constexpr const char* kModel2OutputNames[] = {
    "axis_offset",         ///< [1, 4] [axis softmax (3) | normalized split offset]
    "view_depth_distance", ///< [1, 1] camera-relative view-aligned split position
};

/// Expected-output list helpers (cold path: bridge/predictor construction only).
[[nodiscard]] inline std::vector<std::string> Model1ExpectedOutputs() {
    return std::vector<std::string>(kModel1OutputNames,
                                    kModel1OutputNames + sizeof(kModel1OutputNames) / sizeof(kModel1OutputNames[0]));
}
[[nodiscard]] inline std::vector<std::string> Model2ExpectedOutputs() {
    return std::vector<std::string>(kModel2OutputNames,
                                    kModel2OutputNames + sizeof(kModel2OutputNames) / sizeof(kModel2OutputNames[0]));
}

/// Pre-resolved run binding of an OnnxRuntimeBridge (private; see binding_).
struct OnnxRunBinding;

/// ONNX Runtime C++ bridge for neural inference
/// 
/// Provides zero-allocation C++ interface for executing ONNX models
/// with CPU provider and optional DirectML/CUDA acceleration.
class OnnxRuntimeBridge {
public:
    /// Constructor with model path
    /// @param modelPath Path to the ONNX model file
    /// @throws std::runtime_error if ONNX Runtime is not available or model fails to load
    explicit OnnxRuntimeBridge(const std::string& modelPath);
    
    /// Constructor with full configuration
    /// @param config Session configuration
    /// @throws std::runtime_error if initialization fails
    explicit OnnxRuntimeBridge(const OnnxSessionConfig& config);
    
    /// Destructor - RAII cleanup
    ~OnnxRuntimeBridge();
    
    /// Delete copy constructor and assignment operator (non-copyable)
    OnnxRuntimeBridge(const OnnxRuntimeBridge&) = delete;
    OnnxRuntimeBridge& operator=(const OnnxRuntimeBridge&) = delete;
    
    /// Move constructor
    OnnxRuntimeBridge(OnnxRuntimeBridge&& other) noexcept;
    
    /// Move assignment operator
    OnnxRuntimeBridge& operator=(OnnxRuntimeBridge&& other) noexcept;
    
    /// Initialize the ONNX Runtime session
    /// @param config Session configuration
    /// @return true if initialization succeeded
    bool Initialize(const OnnxSessionConfig& config);
    
    /// Check if the session is initialized and ready for inference
    bool IsInitialized() const;
    
    /// Get session information
    const SessionInfo& GetSessionInfo() const;
    
    /// Execute inference with float32 input tensor
    /// @param inputName Name of the input tensor
    /// @param inputData Pointer to input data (must remain valid during execution)
    /// @param inputShape Shape of the input tensor including batch dimension
    /// @param outputNames Names of expected output tensors
    /// @return InferenceResult containing output tensor data
    InferenceResult RunInference(
        const std::string& inputName,
        const float* inputData,
        const std::vector<std::int64_t>& inputShape,
        const std::vector<std::string>& outputNames
    );
    
    /// Execute inference with multiple input tensors
    /// @param inputs Vector of input tensor specifications and data
    /// @param outputNames Names of expected output tensors
    /// @return InferenceResult containing output tensor data
    InferenceResult RunInference(
        const std::vector<std::pair<std::string, const float*>>& inputs,
        const std::vector<std::vector<std::int64_t>>& inputShapes,
        const std::vector<std::string>& outputNames
    );
    
    /// Zero-allocation single-pose inference that returns a view of the
    /// bridge-owned output tensor instead of copying into caller buffers.
    /// Uses the pre-bound output tensors (see binding_), so after the first
    /// call a steady-state call performs no heap allocation.
    /// @param inputName Name of the input tensor (e.g. "camera_pose")
    /// @param inputData Pointer to input data (must remain valid during the call)
    /// @param inputShape Input shape; batch 1 (or a static batch-1 graph)
    /// @param outputIndex Index into GetOutputNames() of the output to view
    /// @return View of the output elements, valid until the next call on this
    ///         bridge; an EMPTY span if the bridge is not ready, the shape is
    ///         not supported by the bound path, or the run failed
    [[nodiscard]] std::span<const float> Infer(
        const std::string& inputName,
        const float* inputData,
        const std::vector<std::int64_t>& inputShape,
        std::size_t outputIndex = 0) const;

    /// Execute inference with pre-allocated output buffers (zero-allocation version)
    /// @param inputName Name of the input tensor
    /// @param inputData Pointer to input data
    /// @param inputShape Shape of the input tensor
    /// @param outputBuffers Pre-allocated buffers for each output
    /// @param outputBufferSizes Size of each output buffer in elements
    /// @return true if inference succeeded
    bool RunInferenceZeroAllocation(
        const std::string& inputName,
        const float* inputData,
        const std::vector<std::int64_t>& inputShape,
        std::vector<float*>& outputBuffers,
        const std::vector<std::size_t>& outputBufferSizes
    ) const;
    
    /// Get the expected input shape for a given input name
    /// @param inputName Name of the input tensor
    /// @return Vector of dimensions or empty if input not found
    std::vector<std::int64_t> GetInputShape(const std::string& inputName) const;
    
    /// Get the expected output shape for a given output name
    /// @param outputName Name of the output tensor
    /// @return Vector of dimensions or empty if output not found
    std::vector<std::int64_t> GetOutputShape(const std::string& outputName) const;
    
    /// Get all input names
    const std::vector<std::string>& GetInputNames() const;
    
    /// Get all output names
    const std::vector<std::string>& GetOutputNames() const;
    
    /// Validate that the model has the expected inputs and outputs
    /// @param expectedInputs Expected input names
    /// @param expectedOutputs Expected output names
    /// @return true if model matches expectations
    bool ValidateModelSignature(
        const std::vector<std::string>& expectedInputs,
        const std::vector<std::string>& expectedOutputs
    ) const;
    
    /// Validate the Model 2 LUT (Learned Lookup Table) signature.
    /// Checks that the model has exactly one "camera_pose" float32 input with
    /// shape [1, 28] (Fourier features) and two float32 outputs: "axis_offset"
    /// with shape [1, 4] (axis_x, axis_y, axis_z, normalized split offset) and
    /// "view_depth_distance" with shape [1, 1] (camera-relative view-aligned
    /// split position, the same name Model 1's depth head emits).
    /// A dynamic batch dimension (-1) is accepted in place of the leading 1.
    /// @return true if the loaded model matches the Model 2 LUT contract
    [[nodiscard]] bool ValidateModel2LUTSignature() const;
    
    /// Run Model 1 inference and parse the axis_logits / split_offset /
    /// view_depth_distance / mode_logits outputs.
    /// Zero-allocation: the model outputs are copied into fixed-size stack
    /// buffers and unpacked into caller-provided references; no heap memory is
    /// allocated for tensor data. Outputs are bound BY NAME in session order;
    /// every contract output (kModel1OutputNames) is REQUIRED and decoded, and
    /// any output outside that list is discarded here.
    /// @param cameraPose Pointer to the frozen pose features (must remain
    ///        valid during execution)
    /// @param poseShape Input tensor shape, must be [1, feature dim]
    /// @param axisLogitX Receives the axis_logits x component (raw logit)
    /// @param axisLogitY Receives the axis_logits y component (raw logit)
    /// @param axisLogitZ Receives the axis_logits z component (raw logit)
    /// @param splitOffset Receives the normalized split offset (0-1)
    /// @param viewDepthDistance Receives the camera-relative view-aligned split
    ///        position (inside the slider band [0.05, 0.95])
    /// @param modeLogits Receives the 4 raw `mode_logits` values; argmax decodes
    ///        the split-mode class (0=X, 1=Y, 2=Z, 3=VIEW_DEPTH_MODE), ties keep
    ///        the lowest index — the same raw-logit convention as axis_logits
    /// @return true if inference succeeded and all outputs were finite
    [[nodiscard]] bool RunModel1Inference(
        const float* cameraPose,
        const std::vector<std::int64_t>& poseShape,
        float& axisLogitX, float& axisLogitY, float& axisLogitZ,
        float& splitOffset, float& viewDepthDistance,
        std::array<float, 4>& modeLogits
    ) const;

    /// Run Model 2 LUT inference and parse the axis_offset / view_depth_distance
    /// outputs.
    /// Zero-allocation: the model outputs are copied into fixed-size stack
    /// buffers and unpacked into caller-provided references; no heap memory is
    /// allocated for tensor data.
    /// @param cameraPose Pointer to 28 float32 Fourier features (must remain
    ///        valid during execution)
    /// @param poseShape Input tensor shape, must be [1, 28]
    /// @param axisX Receives the axis_x component (0-1, softmax-like)
    /// @param axisY Receives the axis_y component (0-1, softmax-like)
    /// @param axisZ Receives the axis_z component (0-1, softmax-like)
    /// @param offset Receives the normalized split offset (0-1)
    /// @param viewDepthDistance Receives the camera-relative view-aligned split
    ///        position (inside the slider band [0.05, 0.95])
    /// @return true if inference succeeded and all outputs were finite
    [[nodiscard]] bool RunModel2Inference(
        const float* cameraPose,
        const std::vector<std::int64_t>& poseShape,
        float& axisX, float& axisY, float& axisZ, float& offset,
        float& viewDepthDistance
    ) const;

    /// Batched Model 2 LUT inference: the dynamic-batch input variant of
    /// RunModel2Inference. One session Run covers `batch` poses; row r of the
    /// outputs is exactly what RunModel2Inference returns for row r of the
    /// inputs (same contract, same finiteness rules, same output names).
    ///
    /// Layout (row-major, one row per pose):
    ///   inputs             : batch x poseWidth float32 (Fourier features, the
    ///                        rows PoseTensorEncoder::Encode writes)
    ///   outAxisOffset      : batch x 4  ("axis_offset": axis_x, axis_y, axis_z, offset)
    ///   outViewDepthDistance: batch x 1 ("view_depth_distance")
    ///
    /// Refusals (return false, errorMessage set, outputs untouched):
    ///   - batch == 0;
    ///   - poseWidth != 28 or != the session's camera_pose width;
    ///   - the session's batch dimension is static (not -1) and batch != 1,
    ///     so a static-batch graph is never looped over silently;
    ///   - any buffer size that does not match batch / poseWidth;
    ///   - a non-finite output value (the same rule as RunModel2Inference).
    ///
    /// Allocation: this path is the startup / populate path, not the frame
    /// path. It allocates the session's output tensors and the input tensor
    /// wrapper per call (the input data itself is zero-copy). Unlike the
    /// single-pose path it does not reuse the pre-allocated binding_ buffers,
    /// because their shapes are pinned to batch 1.
    ///
    /// @return true if inference succeeded and every output was finite
    [[nodiscard]] bool RunModel2InferenceBatch(
        std::span<const float> inputs,
        std::size_t batch,
        std::size_t poseWidth,
        std::span<float> outAxisOffset,
        std::span<float> outViewDepthDistance,
        std::string& errorMessage
    ) const;

    /// Convenience factory for Model 2 LUT models.
    /// Creates a bridge and validates the strict Model 2 LUT signature
    /// (names, shapes, and float32 element types).
    /// @param modelPath Path to the Model 2 LUT ONNX file
    /// @return Unique pointer to the bridge or nullptr if creation or
    ///         validation failed
    [[nodiscard]] static std::unique_ptr<OnnxRuntimeBridge> CreateModel2LUTBridge(
        const std::string& modelPath);
    
    /// Reset the session with a new model
    /// @param modelPath Path to the new ONNX model file
    /// @return true if reset succeeded
    bool ResetModel(const std::string& modelPath);
    
    /// Get the last inference latency in milliseconds
    float GetLastInferenceLatencyMs() const;
    
    /// Get the total number of inference calls made
    std::uint64_t GetInferenceCount() const;

private:
    /// Initialize ONNX Runtime environment and session
    bool InitializeSession(const OnnxSessionConfig& config);
    
    /// Clean up ONNX Runtime resources
    void Cleanup();
    
    /// Extract session information from the loaded model
    void ExtractSessionInfo();

    /// Build `binding_` from `sessionInfo_` (called at the end of
    /// ExtractSessionInfo). Leaves it empty when an output is not float or has
    /// a dynamic dimension other than the batch, so those models keep the
    /// allocating path.
    void BuildRunBinding();

    /// Serve the mock contract (OnnxSessionConfig::useMockBackend): fills
    /// sessionInfo_ with the Model 2 LUT contract and builds binding_ without
    /// creating an ONNX Runtime session.
    void InitializeMockBackend();

    /// True when inference can run: initialized, and either a live session or
    /// the mock backend.
    bool IsReady() const;

    /// Runs the pre-bound single-pose path: writes every output into the
    /// binding's own storage (binding_->discard[i]). Caller holds the checks.
    bool RunBoundPass(const std::string& inputName,
                      const float* inputData,
                      const std::vector<std::int64_t>& inputShape) const;

    // ONNX Runtime objects (unique_ptr for RAII cleanup). The Ort::Env is
    // process-wide (see ProcessEnv in the .cpp) and is not owned here.
    std::unique_ptr<Ort::Session> session_;
    std::unique_ptr<Ort::SessionOptions> sessionOptions_;
    std::unique_ptr<Ort::MemoryInfo> memoryInfo_;
    
    // Configuration and state
    OnnxSessionConfig config_;
    SessionInfo sessionInfo_;

    /// Pre-resolved output names, static shapes and discard targets for
    /// RunInferenceZeroAllocation (runtime-latency-zero-alloc-bridge
    /// `onnx-zeroalloc-binding-cache`); defined in the .cpp. Null = no
    /// binding (fallback path).
    std::unique_ptr<OnnxRunBinding> binding_;

    // Performance tracking
    mutable std::uint64_t inferenceCount_ = 0;
    mutable float lastInferenceLatencyMs_ = 0.0f;
    
    // Flag to track initialization state
    bool initialized_ = false;

    // True when the session was served by the mock backend (no ORT session).
    bool mockBackend_ = false;
};

/// Convenience function to create an ONNX Runtime bridge for NOSP Model 1
/// @param modelPath Path to the Model 1 ONNX file
/// @return Unique pointer to the bridge or nullptr if initialization failed
std::unique_ptr<OnnxRuntimeBridge> CreateModel1Bridge(const std::string& modelPath);

/// Convenience function to create an ONNX Runtime bridge for NOSP Model 2
/// @param modelPath Path to the Model 2 ONNX file
/// @return Unique pointer to the bridge or nullptr if initialization failed
std::unique_ptr<OnnxRuntimeBridge> CreateModel2Bridge(const std::string& modelPath);

} // namespace nosp::neural