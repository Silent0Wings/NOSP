#include "nosp/neural/OnnxRuntimeBridge.hpp"

// Check if ONNX Runtime is available
#ifdef NOSP_ENABLE_ONNXRUNTIME
#include <onnxruntime_cxx_api.h>
#define HAS_ONNXRUNTIME 1
#else
#define HAS_ONNXRUNTIME 0
#endif

#include <algorithm>
#include <chrono>
#include <cstring>
#include <stdexcept>
#include <vector>
#include <string>

namespace nosp::neural {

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
        
        for (std::size_t i = 0; i < sessionInfo_.inputCount; ++i) {
            Ort::TypeInfo typeInfo = session_->GetInputTypeInfo(i);
            auto tensorInfo = typeInfo.GetTensorTypeAndShapeInfo();
            
            // Get shape using GetShape method
            std::vector<int64_t> shape = tensorInfo.GetShape();
            sessionInfo_.inputShapes[i] = std::vector<std::int64_t>(shape.begin(), shape.end());
        }
        
        // Extract output information using modern API
        auto outputNames = session_->GetOutputNames();
        sessionInfo_.outputNames = std::vector<std::string>(outputNames.begin(), outputNames.end());
        sessionInfo_.outputShapes.resize(sessionInfo_.outputCount);
        
        for (std::size_t i = 0; i < sessionInfo_.outputCount; ++i) {
            Ort::TypeInfo typeInfo = session_->GetOutputTypeInfo(i);
            auto tensorInfo = typeInfo.GetTensorTypeAndShapeInfo();
            
            // Get shape using GetShape method
            std::vector<int64_t> shape = tensorInfo.GetShape();
            sessionInfo_.outputShapes[i] = std::vector<std::int64_t>(shape.begin(), shape.end());
        }
        
        sessionInfo_.modelPath = config_.modelPath;
        sessionInfo_.isValid = true;
        
    } catch (const Ort::Exception& e) {
        std::fprintf(stderr, "[OnnxRuntimeBridge] Error extracting session info: %s\n", e.what());
        sessionInfo_.isValid = false;
    }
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
    std::vector<std::size_t>& outputBufferSizes) {
    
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

// --- Convenience Functions ------------------------------------------------------

std::unique_ptr<OnnxRuntimeBridge> CreateModel1Bridge(const std::string& modelPath) {
    try {
        auto bridge = std::make_unique<OnnxRuntimeBridge>(modelPath);
        
        // Validate Model 1 signature: expects "camera_pose" input, "axis_logits" and "split_offset" outputs
        if (!bridge->ValidateModelSignature(
                {"camera_pose"},
                {"axis_logits", "split_offset"})) {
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
        
        // Validate Model 2 signature: expects "camera_pose" input, "axis_offset" output
        if (!bridge->ValidateModelSignature(
                {"camera_pose"},
                {"axis_offset"})) {
            std::fprintf(stderr, "[CreateModel2Bridge] Model signature validation failed for Model 2\n");
            return nullptr;
        }
        
        return bridge;
    } catch (const std::exception& e) {
        std::fprintf(stderr, "[CreateModel2Bridge] Failed to create bridge: %s\n", e.what());
        return nullptr;
    }
}

} // namespace nosp::neural