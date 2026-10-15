#include "nosp/neural/OnnxRuntimeBridge.hpp"

#include "nosp/benchmark/ProfilingHooks.hpp"

// Check if ONNX Runtime is available
#ifdef NOSP_ENABLE_ONNXRUNTIME
#include <onnxruntime_cxx_api.h>
#define HAS_ONNXRUNTIME 1
#else
#define HAS_ONNXRUNTIME 0
#endif

#include <algorithm>
#include <array>
#include <chrono>
#include <cmath>
#include <cstring>
#include <stdexcept>
#include <vector>
#include <string>

namespace nosp::neural {

/// Everything RunInferenceZeroAllocation used to rebuild per call, resolved
/// once at session load (runtime-latency-zero-alloc-bridge
/// `onnx-zeroalloc-binding-cache`). The names are an OWN copy, so `namePtrs`
/// stays valid when the bridge is moved (the struct lives behind a unique_ptr
/// and never moves itself). `values` holds one output tensor per session
/// output; a call points each at the caller's buffer (or at `discard[i]` when
/// the caller passed none), runs the in-place `Session::Run` overload and
/// releases the tensors again, so no output Ort::Value outlives the call.
struct OnnxRunBinding {
#if HAS_ONNXRUNTIME
    std::vector<std::string> names;
    std::vector<const char*> namePtrs;
    std::vector<std::vector<std::int64_t>> shapes; ///< dynamic batch pinned to 1
    std::vector<std::size_t> elements;              ///< product of `shapes[i]`
    std::vector<std::vector<float>> discard;        ///< targets for null buffers
    std::vector<Ort::Value> values;
    bool dynamicBatch = false; ///< some output's dim 0 was dynamic
#endif
};

// --- Constructors and Destructor -----------------------------------------------

OnnxRuntimeBridge::OnnxRuntimeBridge(const std::string& modelPath) {
    OnnxSessionConfig config;
    config.modelPath = modelPath;
    config.loggingLevel = 0; // Warning level
    
    if (!Initialize(config)) {
        throw std::runtime_error("Failed to initialize ONNX Runtime session for model: " + modelPath);
    }
}

OnnxRuntimeBridge::OnnxRuntimeBridge(const OnnxSessionConfig& config) {
    if (!Initialize(config)) {
        throw std::runtime_error("Failed to initialize ONNX Runtime session with provided config");
    }
}

OnnxRuntimeBridge::~OnnxRuntimeBridge() {
    Cleanup();
}

OnnxRuntimeBridge::OnnxRuntimeBridge(OnnxRuntimeBridge&& other) noexcept
    : env_(std::move(other.env_)),
      session_(std::move(other.session_)),
      sessionOptions_(std::move(other.sessionOptions_)),
      memoryInfo_(std::move(other.memoryInfo_)),
      config_(std::move(other.config_)),
      sessionInfo_(std::move(other.sessionInfo_)),
      binding_(std::move(other.binding_)),
      inferenceCount_(other.inferenceCount_),
      lastInferenceLatencyMs_(other.lastInferenceLatencyMs_),
      initialized_(other.initialized_) {
    other.initialized_ = false;
    other.inferenceCount_ = 0;
    other.lastInferenceLatencyMs_ = 0.0f;
}

OnnxRuntimeBridge& OnnxRuntimeBridge::operator=(OnnxRuntimeBridge&& other) noexcept {
    if (this != &other) {
        Cleanup();
        
        env_ = std::move(other.env_);
        session_ = std::move(other.session_);
        sessionOptions_ = std::move(other.sessionOptions_);
        memoryInfo_ = std::move(other.memoryInfo_);
        config_ = std::move(other.config_);
        sessionInfo_ = std::move(other.sessionInfo_);
        binding_ = std::move(other.binding_);
        inferenceCount_ = other.inferenceCount_;
        lastInferenceLatencyMs_ = other.lastInferenceLatencyMs_;
        initialized_ = other.initialized_;
        
        other.initialized_ = false;
        other.inferenceCount_ = 0;
        other.lastInferenceLatencyMs_ = 0.0f;
    }
    return *this;
}

// --- Initialization and Cleanup -------------------------------------------------

bool OnnxRuntimeBridge::Initialize(const OnnxSessionConfig& config) {
    Cleanup();
    config_ = config;
    
    return InitializeSession(config);
}

bool OnnxRuntimeBridge::InitializeSession(const OnnxSessionConfig& config) {
#if HAS_ONNXRUNTIME
    try {
        // Create ONNX Runtime environment
        env_ = std::make_unique<Ort::Env>(
            static_cast<OrtLoggingLevel>(config.loggingLevel),
            "NOSP");
        
        // Create session options
        sessionOptions_ = std::make_unique<Ort::SessionOptions>();
        
        // Configure thread counts
        sessionOptions_->SetIntraOpNumThreads(config.intraOpNumThreads);
        sessionOptions_->SetInterOpNumThreads(config.interOpNumThreads);
        
        // Enable memory arena for zero-allocation inference
        if (config.enableMemoryArena) {
            sessionOptions_->SetExecutionMode(ExecutionMode::ORT_SEQUENTIAL);
        }
        
        // Set provider based on configuration
        // Note: CPU provider is used by default if no other providers are specified
        // For this version, we'll use the default CPU provider
        // DirectML, CUDA, and other providers are not available in this build
        
        // Create memory info for CPU allocation
        memoryInfo_ = std::make_unique<Ort::MemoryInfo>(
            Ort::MemoryInfo::CreateCpu(
                OrtArenaAllocator, 
                OrtMemTypeDefault));
        
        // Convert model path to wide string for ONNX Runtime
        std::wstring modelPathWide;
        modelPathWide.resize(config.modelPath.size());
        std::copy(config.modelPath.begin(), config.modelPath.end(), modelPathWide.begin());
        
        // Create session from model file
        session_ = std::make_unique<Ort::Session>(
            *env_, 
            modelPathWide.c_str(), 
            *sessionOptions_);
        
        // Extract session information
        ExtractSessionInfo();
        
        initialized_ = true;
        return true;
        
    } catch (const Ort::Exception& e) {
        std::fprintf(stderr, "[OnnxRuntimeBridge] ONNX Runtime error: %s\n", e.what());
        Cleanup();
        return false;
    } catch (const std::exception& e) {
        std::fprintf(stderr, "[OnnxRuntimeBridge] Standard exception: %s\n", e.what());
        Cleanup();
        return false;
    }
#else
    std::fprintf(stderr, "[OnnxRuntimeBridge] ONNX Runtime not available. "
                  "Neural inference will be disabled.\n");
    return false;
#endif
}

void OnnxRuntimeBridge::Cleanup() {
    binding_.reset(); // its tensors reference memoryInfo_-described buffers
    session_.reset();
    sessionOptions_.reset();
    memoryInfo_.reset();
    env_.reset();
    
    initialized_ = false;
    inferenceCount_ = 0;
    lastInferenceLatencyMs_ = 0.0f;
    
    sessionInfo_.isValid = false;
    sessionInfo_.inputCount = 0;
    sessionInfo_.outputCount = 0;
    sessionInfo_.inputNames.clear();
    sessionInfo_.outputNames.clear();
    sessionInfo_.inputShapes.clear();
    sessionInfo_.outputShapes.clear();
    sessionInfo_.inputElementTypes.clear();
    sessionInfo_.outputElementTypes.clear();
}

// --- Session Information --------------------------------------------------------

void OnnxRuntimeBridge::ExtractSessionInfo() {
#if HAS_ONNXRUNTIME
    if (!session_) return;
    
    try {
        // Get input count
        sessionInfo_.inputCount = static_cast<std::size_t>(
            session_->GetInputCount());
        
        // Get output count
        sessionInfo_.outputCount = static_cast<std::size_t>(
            session_->GetOutputCount());
        
        // Extract input information using modern API
        auto inputNames = session_->GetInputNames();
        sessionInfo_.inputNames = std::vector<std::string>(inputNames.begin(), inputNames.end());
        sessionInfo_.inputShapes.resize(sessionInfo_.inputCount);
        sessionInfo_.inputElementTypes.resize(sessionInfo_.inputCount);
        
        for (std::size_t i = 0; i < sessionInfo_.inputCount; ++i) {
            Ort::TypeInfo typeInfo = session_->GetInputTypeInfo(i);
            auto tensorInfo = typeInfo.GetTensorTypeAndShapeInfo();
            
            // Get shape using GetShape method
            std::vector<int64_t> shape = tensorInfo.GetShape();
            sessionInfo_.inputShapes[i] = std::vector<std::int64_t>(shape.begin(), shape.end());
            sessionInfo_.inputElementTypes[i] = static_cast<int>(tensorInfo.GetElementType());
        }
        
        // Extract output information using modern API
        auto outputNames = session_->GetOutputNames();
        sessionInfo_.outputNames = std::vector<std::string>(outputNames.begin(), outputNames.end());
        sessionInfo_.outputShapes.resize(sessionInfo_.outputCount);
        sessionInfo_.outputElementTypes.resize(sessionInfo_.outputCount);
        
        for (std::size_t i = 0; i < sessionInfo_.outputCount; ++i) {
            Ort::TypeInfo typeInfo = session_->GetOutputTypeInfo(i);
            auto tensorInfo = typeInfo.GetTensorTypeAndShapeInfo();
            
            // Get shape using GetShape method
            std::vector<int64_t> shape = tensorInfo.GetShape();
            sessionInfo_.outputShapes[i] = std::vector<std::int64_t>(shape.begin(), shape.end());
            sessionInfo_.outputElementTypes[i] = static_cast<int>(tensorInfo.GetElementType());
        }
        
        sessionInfo_.modelPath = config_.modelPath;
        sessionInfo_.isValid = true;
        BuildRunBinding();

    } catch (const Ort::Exception& e) {
        std::fprintf(stderr, "[OnnxRuntimeBridge] Error extracting session info: %s\n", e.what());
        sessionInfo_.isValid = false;
    }
#endif
}

void OnnxRuntimeBridge::BuildRunBinding() {
    binding_.reset();
#if HAS_ONNXRUNTIME
    const std::size_t count = sessionInfo_.outputCount;
    if (count == 0 || sessionInfo_.outputShapes.size() != count ||
        sessionInfo_.outputNames.size() != count ||
        sessionInfo_.outputElementTypes.size() != count) {
        return;
    }
    auto b = std::make_unique<OnnxRunBinding>();
    b->names = sessionInfo_.outputNames;
    b->shapes.resize(count);
    b->elements.resize(count);
    b->discard.resize(count);
    for (std::size_t i = 0; i < count; ++i) {
        if (sessionInfo_.outputElementTypes[i] !=
            static_cast<int>(ONNX_TENSOR_ELEMENT_DATA_TYPE_FLOAT)) {
            return; // non-float output: fallback path
        }
        std::vector<std::int64_t> shape = sessionInfo_.outputShapes[i];
        std::size_t elements = 1;
        for (std::size_t d = 0; d < shape.size(); ++d) {
            if (shape[d] < 0) {
                if (d != 0) return; // dynamic non-batch dim: size unknown until run
                shape[d] = 1;
                b->dynamicBatch = true;
            }
            elements *= static_cast<std::size_t>(shape[d]);
        }
        b->shapes[i] = std::move(shape);
        b->elements[i] = elements;
        b->discard[i].assign(elements, 0.0f);
    }
    b->namePtrs.reserve(count);
    for (const std::string& name : b->names) b->namePtrs.push_back(name.c_str());
    b->values.reserve(count);
    for (std::size_t i = 0; i < count; ++i) b->values.emplace_back(nullptr);
    binding_ = std::move(b);
#endif
}

// --- Public Methods ------------------------------------------------------------

bool OnnxRuntimeBridge::IsInitialized() const {
    return initialized_;
}

const SessionInfo& OnnxRuntimeBridge::GetSessionInfo() const {
    return sessionInfo_;
}

std::vector<std::int64_t> OnnxRuntimeBridge::GetInputShape(const std::string& inputName) const {
    for (std::size_t i = 0; i < sessionInfo_.inputNames.size(); ++i) {
        if (sessionInfo_.inputNames[i] == inputName) {
            return sessionInfo_.inputShapes[i];
        }
    }
    return {};
}

std::vector<std::int64_t> OnnxRuntimeBridge::GetOutputShape(const std::string& outputName) const {
    for (std::size_t i = 0; i < sessionInfo_.outputNames.size(); ++i) {
        if (sessionInfo_.outputNames[i] == outputName) {
            return sessionInfo_.outputShapes[i];
        }
    }
    return {};
}

const std::vector<std::string>& OnnxRuntimeBridge::GetInputNames() const {
    return sessionInfo_.inputNames;
}

const std::vector<std::string>& OnnxRuntimeBridge::GetOutputNames() const {
    return sessionInfo_.outputNames;
}

bool OnnxRuntimeBridge::ValidateModelSignature(
    const std::vector<std::string>& expectedInputs,
    const std::vector<std::string>& expectedOutputs) const {
    
    if (sessionInfo_.inputNames.size() != expectedInputs.size()) {
        return false;
    }
    
    if (sessionInfo_.outputNames.size() != expectedOutputs.size()) {
        return false;
    }
    
    for (const auto& expectedInput : expectedInputs) {
        if (std::find(sessionInfo_.inputNames.begin(), 
                      sessionInfo_.inputNames.end(), 
                      expectedInput) == sessionInfo_.inputNames.end()) {
            return false;
        }
    }
    
    for (const auto& expectedOutput : expectedOutputs) {
        if (std::find(sessionInfo_.outputNames.begin(), 
                      sessionInfo_.outputNames.end(), 
                      expectedOutput) == sessionInfo_.outputNames.end()) {
            return false;
        }
    }
    
    return true;
}

bool OnnxRuntimeBridge::ValidateModel2LUTSignature() const {
    // Model 2 LUT contract:
    //   input  "camera_pose"         float32 [1, 28] (Fourier features)
    //   output "axis_offset"         float32 [1, 4]  (axis_x, axis_y, axis_z, split offset)
    //   output "view_depth_distance" float32 [1, 1]  (camera-relative
    //                                view-aligned split position; the same
    //                                name/shape Model 1's depth head emits)
    constexpr std::int64_t kPoseFeatureCount = 28;
    constexpr std::int64_t kAxisOffsetCount = 4;
    constexpr std::int64_t kViewDepthDistanceCount = 1;
    constexpr int kOnnxFloat32 = 1; // ONNX_TENSOR_ELEMENT_DATA_TYPE_FLOAT
    
    if (!initialized_ || !sessionInfo_.isValid) {
        std::fprintf(stderr, "[ValidateModel2LUTSignature] Session not initialized\n");
        return false;
    }
    
    // Check tensor names first
    if (!ValidateModelSignature({"camera_pose"},
                                {"axis_offset", "view_depth_distance"})) {
        std::fprintf(stderr, "[ValidateModel2LUTSignature] Expected input \"camera_pose\" "
                     "and outputs \"axis_offset\" and \"view_depth_distance\" for model: %s\n",
                     sessionInfo_.modelPath.c_str());
        return false;
    }
    
    const auto findIndex = [](const std::vector<std::string>& names,
                              const std::string& target) -> std::size_t {
        for (std::size_t i = 0; i < names.size(); ++i) {
            if (names[i] == target) return i;
        }
        return names.size();
    };
    
    // A dimension matches if it equals the expected value, or if it is the
    // batch dimension and the model was exported with a dynamic batch (-1).
    const auto shapeMatches = [](const std::vector<std::int64_t>& shape,
                                 std::int64_t expectedFeatureCount) {
        return shape.size() == 2 &&
               (shape[0] == 1 || shape[0] == -1) &&
               shape[1] == expectedFeatureCount;
    };
    
    // Validate camera_pose input shape [1, 28]
    const std::size_t inputIndex = findIndex(sessionInfo_.inputNames, "camera_pose");
    if (inputIndex >= sessionInfo_.inputShapes.size() ||
        !shapeMatches(sessionInfo_.inputShapes[inputIndex], kPoseFeatureCount)) {
        std::fprintf(stderr, "[ValidateModel2LUTSignature] \"camera_pose\" input must have "
                     "shape [1, %lld] for model: %s\n",
                     static_cast<long long>(kPoseFeatureCount),
                     sessionInfo_.modelPath.c_str());
        return false;
    }
    
    // Validate float32 element types when type information is available
    if (inputIndex < sessionInfo_.inputElementTypes.size() &&
        sessionInfo_.inputElementTypes[inputIndex] != kOnnxFloat32) {
        std::fprintf(stderr, "[ValidateModel2LUTSignature] \"camera_pose\" input must be "
                     "float32 (element type %d) for model: %s\n",
                     sessionInfo_.inputElementTypes[inputIndex],
                     sessionInfo_.modelPath.c_str());
        return false;
    }
    
    // Validate the two contract outputs: "axis_offset" [1, 4] and
    // "view_depth_distance" [1, 1], both float32.
    struct OutputContract {
        const char* name;
        std::int64_t featureCount;
    };
    constexpr OutputContract kOutputs[] = {
        {"axis_offset", kAxisOffsetCount},
        {"view_depth_distance", kViewDepthDistanceCount},
    };
    for (const OutputContract& output : kOutputs) {
        const std::size_t outputIndex = findIndex(sessionInfo_.outputNames, output.name);
        if (outputIndex >= sessionInfo_.outputShapes.size() ||
            !shapeMatches(sessionInfo_.outputShapes[outputIndex], output.featureCount)) {
            std::fprintf(stderr, "[ValidateModel2LUTSignature] \"%s\" output must have "
                         "shape [1, %lld] for model: %s\n",
                         output.name,
                         static_cast<long long>(output.featureCount),
                         sessionInfo_.modelPath.c_str());
            return false;
        }
        
        if (outputIndex < sessionInfo_.outputElementTypes.size() &&
            sessionInfo_.outputElementTypes[outputIndex] != kOnnxFloat32) {
            std::fprintf(stderr, "[ValidateModel2LUTSignature] \"%s\" output must be "
                         "float32 (element type %d) for model: %s\n",
                         output.name,
                         sessionInfo_.outputElementTypes[outputIndex],
                         sessionInfo_.modelPath.c_str());
            return false;
        }
    }
    
    return true;
}

bool OnnxRuntimeBridge::ResetModel(const std::string& modelPath) {
    Cleanup();
    config_.modelPath = modelPath;
    return InitializeSession(config_);
}

float OnnxRuntimeBridge::GetLastInferenceLatencyMs() const {
    return lastInferenceLatencyMs_;
}

std::uint64_t OnnxRuntimeBridge::GetInferenceCount() const {
    return inferenceCount_;
}

// --- Inference Methods ---------------------------------------------------------

InferenceResult OnnxRuntimeBridge::RunInference(
    const std::string& inputName,
    const float* inputData,
    const std::vector<std::int64_t>& inputShape,
    const std::vector<std::string>& outputNames) {
    NOSP_PROFILE_ZONE("Neural Inference");

    InferenceResult result;
    result.success = false;
    
#if HAS_ONNXRUNTIME
    if (!initialized_ || !session_) {
        result.errorMessage = "ONNX Runtime session not initialized";
        return result;
    }
    
    try {
        auto startTime = std::chrono::high_resolution_clock::now();
        
        // Create input tensor
        std::vector<std::int64_t> inputDims = inputShape;
        
        // Calculate total number of elements
        std::size_t inputSize = 1;
        for (auto dim : inputDims) {
            inputSize *= static_cast<std::size_t>(dim);
        }
        
        // Create tensor with external data (zero-copy)
        Ort::Value inputTensor = Ort::Value::CreateTensor<float>(
            *memoryInfo_,
            const_cast<float*>(inputData), // Note: const_cast needed for external data
            inputSize,
            inputDims.data(),
            static_cast<int>(inputDims.size()));
        
        // Prepare output tensor names as C-style strings
        std::vector<const char*> outputNameChars;
        for (const auto& name : outputNames) {
            outputNameChars.push_back(name.c_str());
        }
        
        // Execute inference - use C-style string for input name
        const char* inputNameCStr = inputName.c_str();
        auto outputTensors = session_->Run(
            Ort::RunOptions{nullptr},
            &inputNameCStr, // Convert std::string to const char*
            &inputTensor,
            1,
            outputNameChars.data(),
            static_cast<int>(outputNameChars.size()));
        
        // Process outputs
        result.outputs.resize(outputTensors.size());
        result.outputShapes.resize(outputTensors.size());
        
        for (std::size_t i = 0; i < outputTensors.size(); ++i) {
            auto& outputTensor = outputTensors[i];
            auto typeInfo = outputTensor.GetTypeInfo();
            auto tensorInfo = typeInfo.GetTensorTypeAndShapeInfo();
            
            // Get output shape
            std::vector<int64_t> shape = tensorInfo.GetShape();
            result.outputShapes[i] = std::vector<std::int64_t>(shape.begin(), shape.end());
            
            // Get output data using template method
            const float* outputData = outputTensor.GetTensorData<float>();
            std::size_t outputSize = tensorInfo.GetElementCount();
            
            result.outputs[i].assign(outputData, outputData + outputSize);
        }
        
        // Calculate latency
        auto endTime = std::chrono::high_resolution_clock::now();
        auto duration = std::chrono::duration_cast<std::chrono::microseconds>(endTime - startTime);
        lastInferenceLatencyMs_ = static_cast<float>(duration.count()) / 1000.0f;
        inferenceCount_++;
        
        result.success = true;
        
    } catch (const Ort::Exception& e) {
        result.errorMessage = e.what();
        std::fprintf(stderr, "[OnnxRuntimeBridge] Inference error: %s\n", e.what());
    } catch (const std::exception& e) {
        result.errorMessage = e.what();
        std::fprintf(stderr, "[OnnxRuntimeBridge] Inference error: %s\n", e.what());
    }
#endif
    
    return result;
}

InferenceResult OnnxRuntimeBridge::RunInference(
    const std::vector<std::pair<std::string, const float*>>& inputs,
    const std::vector<std::vector<std::int64_t>>& inputShapes,
    const std::vector<std::string>& outputNames) {
    NOSP_PROFILE_ZONE("Neural Inference");

    InferenceResult result;
    result.success = false;
    
#if HAS_ONNXRUNTIME
    if (!initialized_ || !session_) {
        result.errorMessage = "ONNX Runtime session not initialized";
        return result;
    }
    
    if (inputs.size() != inputShapes.size()) {
        result.errorMessage = "Input data and shape count mismatch";
        return result;
    }
    
    try {
        auto startTime = std::chrono::high_resolution_clock::now();
        
        // Create input tensors
        std::vector<Ort::Value> inputTensors;
        std::vector<const char*> inputNames;
        
        for (std::size_t i = 0; i < inputs.size(); ++i) {
            const auto& [name, data] = inputs[i];
            const auto& shape = inputShapes[i];
            
            inputNames.push_back(name.c_str());
            
            // Calculate total number of elements
            std::size_t inputSize = 1;
            for (auto dim : shape) {
                inputSize *= static_cast<std::size_t>(dim);
            }
            
            // Create tensor with external data
            Ort::Value inputTensor = Ort::Value::CreateTensor<float>(
                *memoryInfo_,
                const_cast<float*>(data),
                inputSize,
                shape.data(),
                static_cast<int>(shape.size()));
            
            inputTensors.push_back(std::move(inputTensor));
        }
        
        // Prepare output tensor names
        std::vector<const char*> outputNameChars;
        for (const auto& name : outputNames) {
            outputNameChars.push_back(name.c_str());
        }
        
        // Execute inference
        auto outputTensors = session_->Run(
            Ort::RunOptions{nullptr},
            inputNames.data(),
            inputTensors.data(),
            static_cast<int>(inputTensors.size()),
            outputNameChars.data(),
            static_cast<int>(outputNameChars.size()));
        
        // Process outputs
        result.outputs.resize(outputTensors.size());
        result.outputShapes.resize(outputTensors.size());
        
        for (std::size_t i = 0; i < outputTensors.size(); ++i) {
            auto& outputTensor = outputTensors[i];
            auto typeInfo = outputTensor.GetTypeInfo();
            auto tensorInfo = typeInfo.GetTensorTypeAndShapeInfo();
            
            // Get output shape
            std::vector<int64_t> shape = tensorInfo.GetShape();
            result.outputShapes[i] = std::vector<std::int64_t>(shape.begin(), shape.end());
            
            // Get output data using template method
            const float* outputData = outputTensor.GetTensorData<float>();
            std::size_t outputSize = tensorInfo.GetElementCount();
            
            result.outputs[i].assign(outputData, outputData + outputSize);
        }
        
        // Calculate latency
        auto endTime = std::chrono::high_resolution_clock::now();
        auto duration = std::chrono::duration_cast<std::chrono::microseconds>(endTime - startTime);
        lastInferenceLatencyMs_ = static_cast<float>(duration.count()) / 1000.0f;
        inferenceCount_++;
        
        result.success = true;
        
    } catch (const Ort::Exception& e) {
        result.errorMessage = e.what();
        std::fprintf(stderr, "[OnnxRuntimeBridge] Multi-input inference error: %s\n", e.what());
    } catch (const std::exception& e) {
        result.errorMessage = e.what();
        std::fprintf(stderr, "[OnnxRuntimeBridge] Multi-input inference error: %s\n", e.what());
    }
#endif
    
    return result;
}

bool OnnxRuntimeBridge::RunInferenceZeroAllocation(
    const std::string& inputName,
    const float* inputData,
    const std::vector<std::int64_t>& inputShape,
    std::vector<float*>& outputBuffers,
    const std::vector<std::size_t>& outputBufferSizes) const {
    NOSP_PROFILE_ZONE("Neural Inference");
    
#if HAS_ONNXRUNTIME
    if (!initialized_ || !session_) {
        return false;
    }
    
    if (outputBuffers.size() != outputBufferSizes.size()) {
        return false;
    }
    
    try {
        auto startTime = std::chrono::high_resolution_clock::now();
        
        // Create input tensor
        std::size_t inputSize = 1;
        for (auto dim : inputShape) {
            inputSize *= static_cast<std::size_t>(dim);
        }
        
        Ort::Value inputTensor = Ort::Value::CreateTensor<float>(
            *memoryInfo_,
            const_cast<float*>(inputData),
            inputSize,
            inputShape.data(),
            static_cast<int>(inputShape.size()));

        // Bound path: names, shapes and discard targets were resolved at load,
        // and Run writes straight into the caller's buffers -- no name vector,
        // no returned std::vector<Ort::Value>, no copy. A batch other than 1
        // against a dynamic-batch graph cannot use the static shapes, so it
        // takes the general path below.
        const bool batchOne = inputShape.empty() || inputShape[0] == 1;
        if (binding_ && (batchOne || !binding_->dynamicBatch)) {
            OnnxRunBinding& b = *binding_;
            const std::size_t count = b.values.size();
            for (std::size_t i = 0; i < count; ++i) {
                float* target = b.discard[i].data();
                if (i < outputBuffers.size() && outputBuffers[i] != nullptr) {
                    if (outputBufferSizes[i] < b.elements[i]) {
                        std::fprintf(stderr,
                                     "[OnnxRuntimeBridge] Output buffer %zu too small: %zu < %zu\n",
                                     i, outputBufferSizes[i], b.elements[i]);
                        for (std::size_t k = 0; k < i; ++k) b.values[k] = Ort::Value{ nullptr };
                        return false;
                    }
                    target = outputBuffers[i];
                }
                b.values[i] = Ort::Value::CreateTensor<float>(*memoryInfo_, target, b.elements[i],
                                                              b.shapes[i].data(),
                                                              b.shapes[i].size());
            }
            const char* boundInputName = inputName.c_str();
            try {
                session_->Run(Ort::RunOptions{ nullptr }, &boundInputName, &inputTensor, 1,
                              b.namePtrs.data(), b.values.data(), count);
            } catch (...) {
                for (Ort::Value& v : b.values) v = Ort::Value{ nullptr };
                throw; // reported by the handlers below
            }
            for (Ort::Value& v : b.values) v = Ort::Value{ nullptr };

            auto endTime = std::chrono::high_resolution_clock::now();
            auto duration =
                std::chrono::duration_cast<std::chrono::microseconds>(endTime - startTime);
            lastInferenceLatencyMs_ = static_cast<float>(duration.count()) / 1000.0f;
            inferenceCount_++;
            return true;
        }

        // Get output names
        auto outputNames = session_->GetOutputNames();
        std::vector<const char*> outputNameChars;
        for (const auto& name : outputNames) {
            outputNameChars.push_back(name.c_str());
        }
        
        // Execute inference
        const char* inputNameCStr = inputName.c_str();
        auto outputTensors = session_->Run(
            Ort::RunOptions{nullptr},
            &inputNameCStr,
            &inputTensor,
            1,
            outputNameChars.data(),
            static_cast<int>(outputNameChars.size()));
        
        // Copy outputs to pre-allocated buffers
        for (std::size_t i = 0; i < outputTensors.size(); ++i) {
            auto& outputTensor = outputTensors[i];
            auto typeInfo = outputTensor.GetTypeInfo();
            auto tensorInfo = typeInfo.GetTensorTypeAndShapeInfo();
            
            const float* outputData = outputTensor.GetTensorData<float>();
            std::size_t outputSize = tensorInfo.GetElementCount();
            
            if (i < outputBuffers.size() && outputBuffers[i] != nullptr) {
                if (i < outputBufferSizes.size() && outputBufferSizes[i] < outputSize) {
                    std::fprintf(stderr, "[OnnxRuntimeBridge] Output buffer %zu too small: %zu < %zu\n",
                                 i, outputBufferSizes[i], outputSize);
                    return false;
                }
                std::memcpy(outputBuffers[i], outputData, outputSize * sizeof(float));
            }
        }
        
        // Calculate latency
        auto endTime = std::chrono::high_resolution_clock::now();
        auto duration = std::chrono::duration_cast<std::chrono::microseconds>(endTime - startTime);
        lastInferenceLatencyMs_ = static_cast<float>(duration.count()) / 1000.0f;
        inferenceCount_++;
        
        return true;
        
    } catch (const Ort::Exception& e) {
        std::fprintf(stderr, "[OnnxRuntimeBridge] Zero-allocation inference error: %s\n", e.what());
        return false;
    } catch (const std::exception& e) {
        std::fprintf(stderr, "[OnnxRuntimeBridge] Zero-allocation inference error: %s\n", e.what());
        return false;
    }
#else
    return false;
#endif
}

// --- Model 1 Inference ----------------------------------------------------------

bool OnnxRuntimeBridge::RunModel1Inference(
    const float* cameraPose,
    const std::vector<std::int64_t>& poseShape,
    float& axisLogitX, float& axisLogitY, float& axisLogitZ,
    float& splitOffset, float& viewDepthDistance,
    std::array<float, 4>& modeLogits) const {
    
    if (!initialized_ || !session_) {
        std::fprintf(stderr, "[RunModel1Inference] Session not initialized\n");
        return false;
    }
    
    if (cameraPose == nullptr) {
        std::fprintf(stderr, "[RunModel1Inference] cameraPose must not be null\n");
        return false;
    }
    
    // Enforce the Model 1 input contract [1, feature dim]; Model 1 exports
    // either the 12D base or 28D Fourier feature vector depending on
    // Config::featureMode, so the width is checked against the session.
    if (poseShape.size() != 2 || poseShape[0] != 1 || poseShape[1] < 1) {
        std::fprintf(stderr, "[RunModel1Inference] poseShape must be [1, feature dim]\n");
        return false;
    }
    const std::vector<std::int64_t> inputShape = GetInputShape("camera_pose");
    if (inputShape.size() == 2 && inputShape[1] > 0 && inputShape[1] != poseShape[1]) {
        std::fprintf(stderr, "[RunModel1Inference] pose feature dim %lld does not match "
                     "the model's %lld\n",
                     static_cast<long long>(poseShape[1]),
                     static_cast<long long>(inputShape[1]));
        return false;
    }
    
    // Fixed-size stack buffers for the contract outputs: "axis_logits" [1, 3],
    // "split_offset" [1, 1], "view_depth_distance" [1, 1] and "mode_logits"
    // [1, 4]. The tensor data itself never touches the heap:
    // RunInferenceZeroAllocation copies each model output directly into these
    // caller-owned buffers.
    std::array<float, 3> axisLogits{};
    std::array<float, 1> splitOffsetOut{};
    std::array<float, 1> depthOutput{};
    std::array<float, 4> modeLogitsOut{};
    
    // RunInferenceZeroAllocation copies outputs in SESSION ORDER, so the
    // buffers are arranged BY NAME to match the session's output order instead
    // of assuming fixed indices. Every contract output (kModel1OutputNames) is
    // required and decoded; an output outside that list is bound to a discard
    // slot the copy step skips.
    const std::size_t outputCount = sessionInfo_.outputNames.size();
    std::vector<float*> outputBuffers(outputCount, nullptr);
    std::vector<std::size_t> outputBufferSizes(outputCount, 0);
    bool boundAxisLogits = false;
    bool boundSplitOffset = false;
    bool boundViewDepth = false;
    bool boundModeLogits = false;
    for (std::size_t i = 0; i < outputCount; ++i) {
        const std::string& name = sessionInfo_.outputNames[i];
        if (name == kModel1OutputNames[0]) {
            outputBuffers[i] = axisLogits.data();
            outputBufferSizes[i] = axisLogits.size();
            boundAxisLogits = true;
        } else if (name == kModel1OutputNames[1]) {
            outputBuffers[i] = splitOffsetOut.data();
            outputBufferSizes[i] = splitOffsetOut.size();
            boundSplitOffset = true;
        } else if (name == kModel1OutputNames[2]) {
            outputBuffers[i] = depthOutput.data();
            outputBufferSizes[i] = depthOutput.size();
            boundViewDepth = true;
        } else if (name == kModel1OutputNames[3]) {
            outputBuffers[i] = modeLogitsOut.data();
            outputBufferSizes[i] = modeLogitsOut.size();
            boundModeLogits = true;
        }
    }
    if (!boundAxisLogits || !boundSplitOffset || !boundViewDepth || !boundModeLogits) {
        std::fprintf(stderr, "[RunModel1Inference] model must expose the outputs "
                     "\"axis_logits\", \"split_offset\", \"view_depth_distance\" and "
                     "\"mode_logits\"\n");
        return false;
    }
    
    const bool success = RunInferenceZeroAllocation(
        "camera_pose",
        cameraPose,
        poseShape,
        outputBuffers,
        outputBufferSizes);
    
    if (!success) {
        std::fprintf(stderr, "[RunModel1Inference] Zero-allocation inference failed\n");
        return false;
    }
    
    // Reject non-finite outputs rather than propagating NaN/Inf
    for (float value : axisLogits) {
        if (!std::isfinite(value)) {
            std::fprintf(stderr, "[RunModel1Inference] Non-finite value in axis_logits output\n");
            return false;
        }
    }
    if (!std::isfinite(splitOffsetOut[0])) {
        std::fprintf(stderr, "[RunModel1Inference] Non-finite value in split_offset output\n");
        return false;
    }
    if (!std::isfinite(depthOutput[0])) {
        std::fprintf(stderr, "[RunModel1Inference] Non-finite value in view_depth_distance output\n");
        return false;
    }
    for (float value : modeLogitsOut) {
        if (!std::isfinite(value)) {
            std::fprintf(stderr, "[RunModel1Inference] Non-finite value in mode_logits output\n");
            return false;
        }
    }
    
    // Parse the outputs: raw axis logits (argmax decodes the split axis), the
    // normalized split offset, the camera-relative view-aligned split position
    // (squashed into the slider band by the depth head), and the raw mode
    // logits (argmax decodes the split-mode class 0=X, 1=Y, 2=Z,
    // 3=VIEW_DEPTH_MODE, ties keep the lowest index).
    axisLogitX = axisLogits[0];
    axisLogitY = axisLogits[1];
    axisLogitZ = axisLogits[2];
    splitOffset = splitOffsetOut[0];
    viewDepthDistance = depthOutput[0];
    modeLogits = modeLogitsOut;
    
    return true;
}

// --- Model 2 LUT Inference ------------------------------------------------------

bool OnnxRuntimeBridge::RunModel2Inference(
    const float* cameraPose,
    const std::vector<std::int64_t>& poseShape,
    float& axisX, float& axisY, float& axisZ, float& offset,
    float& viewDepthDistance) const {
    
    constexpr std::int64_t kPoseFeatureCount = 28;
    
    if (!initialized_ || !session_) {
        std::fprintf(stderr, "[RunModel2Inference] Session not initialized\n");
        return false;
    }
    
    if (cameraPose == nullptr) {
        std::fprintf(stderr, "[RunModel2Inference] cameraPose must not be null\n");
        return false;
    }
    
    // Enforce the Model 2 LUT input contract [1, 28]
    if (poseShape.size() != 2 || poseShape[0] != 1 || poseShape[1] != kPoseFeatureCount) {
        std::fprintf(stderr, "[RunModel2Inference] poseShape must be [1, %lld]\n",
                     static_cast<long long>(kPoseFeatureCount));
        return false;
    }
    
    // Fixed-size stack buffers for the two contract outputs: "axis_offset"
    // [1, 4] and "view_depth_distance" [1, 1]. The tensor data itself never
    // touches the heap: RunInferenceZeroAllocation copies each model output
    // directly into these caller-owned buffers.
    std::array<float, 4> lutOutput{};
    std::array<float, 1> depthOutput{};
    
    // RunInferenceZeroAllocation copies outputs in SESSION ORDER, so the
    // buffers are arranged to match the session's output order (the order the
    // exported graph declares) instead of assuming a fixed index. The model
    // must expose exactly the two contract outputs.
    const std::size_t outputCount = sessionInfo_.outputNames.size();
    const auto findOutput = [this](const char* name) -> std::size_t {
        for (std::size_t i = 0; i < sessionInfo_.outputNames.size(); ++i) {
            if (sessionInfo_.outputNames[i] == name) return i;
        }
        return sessionInfo_.outputNames.size();
    };
    const std::size_t axisIndex = findOutput("axis_offset");
    const std::size_t depthIndex = findOutput("view_depth_distance");
    if (outputCount != 2 ||
        axisIndex >= outputCount ||
        depthIndex >= outputCount ||
        axisIndex == depthIndex) {
        std::fprintf(stderr, "[RunModel2Inference] model must expose exactly the outputs "
                     "\"axis_offset\" and \"view_depth_distance\"\n");
        return false;
    }
    
    std::vector<float*> outputBuffers(2, nullptr);
    std::vector<std::size_t> outputBufferSizes(2, 0);
    outputBuffers[axisIndex] = lutOutput.data();
    outputBufferSizes[axisIndex] = lutOutput.size();
    outputBuffers[depthIndex] = depthOutput.data();
    outputBufferSizes[depthIndex] = depthOutput.size();
    
    const bool success = RunInferenceZeroAllocation(
        "camera_pose",
        cameraPose,
        poseShape,
        outputBuffers,
        outputBufferSizes);
    
    if (!success) {
        std::fprintf(stderr, "[RunModel2Inference] Zero-allocation inference failed\n");
        return false;
    }
    
    // Reject non-finite LUT outputs rather than propagating NaN/Inf
    for (float value : lutOutput) {
        if (!std::isfinite(value)) {
            std::fprintf(stderr, "[RunModel2Inference] Non-finite value in axis_offset output\n");
            return false;
        }
    }
    if (!std::isfinite(depthOutput[0])) {
        std::fprintf(stderr, "[RunModel2Inference] Non-finite value in view_depth_distance output\n");
        return false;
    }
    
    // Parse the LUT output: [axis_x, axis_y, axis_z, normalized split offset]
    axisX = lutOutput[0];
    axisY = lutOutput[1];
    axisZ = lutOutput[2];
    offset = lutOutput[3];
    // Camera-relative view-aligned split position, squashed into the slider
    // band by the head (same contract as Model 1's "view_depth_distance").
    viewDepthDistance = depthOutput[0];
    
    return true;
}

// --- Convenience Functions ------------------------------------------------------

std::unique_ptr<OnnxRuntimeBridge> CreateModel1Bridge(const std::string& modelPath) {
    try {
        auto bridge = std::make_unique<OnnxRuntimeBridge>(modelPath);
        
        // Validate Model 1 signature: "camera_pose" input plus the four
        // outputs the real train_model1.py export writes — "axis_logits",
        // "split_offset", "view_depth_distance" and "mode_logits". The frozen
        // list lives in kModel1OutputNames (OnnxRuntimeBridge.hpp); the exact
        // count check follows it automatically.
        if (!bridge->ValidateModelSignature(
                {"camera_pose"},
                Model1ExpectedOutputs())) {
            std::fprintf(stderr, "[CreateModel1Bridge] Model signature validation failed for Model 1\n");
            return nullptr;
        }
        
        return bridge;
    } catch (const std::exception& e) {
        std::fprintf(stderr, "[CreateModel1Bridge] Failed to create bridge: %s\n", e.what());
        return nullptr;
    }
}

std::unique_ptr<OnnxRuntimeBridge> CreateModel2Bridge(const std::string& modelPath) {
    try {
        auto bridge = std::make_unique<OnnxRuntimeBridge>(modelPath);
        
        // Validate Model 2 signature (supports both original and LUT variants):
        // expects "camera_pose" input plus the "axis_offset" and
        // "view_depth_distance" outputs (the LUT variant adds the
        // camera-relative view-aligned split position beside the unchanged
        // "axis_offset" output; frozen list in kModel2OutputNames)
        if (!bridge->ValidateModelSignature(
                {"camera_pose"},
                Model2ExpectedOutputs())) {
            std::fprintf(stderr, "[CreateModel2Bridge] Model signature validation failed for Model 2: %s\n",
                         modelPath.c_str());
            return nullptr;
        }
        
        return bridge;
    } catch (const std::exception& e) {
        std::fprintf(stderr, "[CreateModel2Bridge] Failed to create bridge: %s\n", e.what());
        return nullptr;
    }
}

std::unique_ptr<OnnxRuntimeBridge> OnnxRuntimeBridge::CreateModel2LUTBridge(
    const std::string& modelPath) {
    try {
        auto bridge = std::make_unique<OnnxRuntimeBridge>(modelPath);
        
        // Strict Model 2 LUT validation: names, [1, 28]/[1, 4]/[1, 1] shapes,
        // float32 types ("axis_offset" + "view_depth_distance" outputs)
        if (!bridge->ValidateModel2LUTSignature()) {
            std::fprintf(stderr, "[CreateModel2LUTBridge] Model 2 LUT signature validation failed for: %s\n",
                         modelPath.c_str());
            return nullptr;
        }
        
        return bridge;
    } catch (const std::exception& e) {
        std::fprintf(stderr, "[CreateModel2LUTBridge] Failed to create bridge: %s\n", e.what());
        return nullptr;
    }
}

} // namespace nosp::neural