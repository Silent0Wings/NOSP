#pragma once

#include "nosp/Core.hpp"
#include <array>
#include <memory>
#include <string>
#include <vector>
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
    int loggingLevel = 0;               ///< ONNX Runtime logging level (0=Warning, 1=Info, 2=Verbose)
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
    bool isValid = false;
};

/// Inference result containing output tensors
struct InferenceResult {
    std::vector<std::vector<float>> outputs;  ///< Output tensor data (float32)
    std::vector<std::vector<std::int64_t>> outputShapes; ///< Shapes of output tensors
    bool success = false;
    std::string errorMessage;
};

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
        std::vector<std::size_t>& outputBufferSizes
    );
    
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
    
    // ONNX Runtime objects (unique_ptr for RAII cleanup)
    std::unique_ptr<Ort::Env> env_;
    std::unique_ptr<Ort::Session> session_;
    std::unique_ptr<Ort::SessionOptions> sessionOptions_;
    std::unique_ptr<Ort::MemoryInfo> memoryInfo_;
    
    // Configuration and state
    OnnxSessionConfig config_;
    SessionInfo sessionInfo_;
    
    // Performance tracking
    mutable std::uint64_t inferenceCount_ = 0;
    mutable float lastInferenceLatencyMs_ = 0.0f;
    
    // Flag to track initialization state
    bool initialized_ = false;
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