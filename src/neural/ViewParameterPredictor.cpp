#include "nosp/neural/ViewParameterPredictor.hpp"

#include <algorithm>
#include <array>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <exception>
#include <limits>
#include <vector>

#ifdef NOSP_ENABLE_ONNXRUNTIME
#include <onnxruntime_cxx_api.h>
#define HAS_ORT 1
#else
#define HAS_ORT 0
#endif

namespace nosp::neural {

namespace {

constexpr int kMaxJacobiSweeps = 8;
constexpr double kAmbiguousEigenGapRatio = 1e-3;

[[nodiscard]] inline Vector3 BoxCentroid(const BoundingBox& b) noexcept {
    return {
        (b.min.x + b.max.x) * 0.5f,
        (b.min.y + b.max.y) * 0.5f,
        (b.min.z + b.max.z) * 0.5f
    };
}

[[nodiscard]] inline float DotProduct(const Vector3& a, const Vector3& b) noexcept {
    return a.x * b.x + a.y * b.y + a.z * b.z;
}

[[nodiscard]] inline Vector3 NormalizeSafe(const Vector3& v, const Vector3& fallback) noexcept {
    const float lenSq = DotProduct(v, v);
    if (lenSq < 1e-12f || !std::isfinite(lenSq)) {
        return fallback;
    }
    const float invLen = 1.0f / std::sqrt(lenSq);
    return { v.x * invLen, v.y * invLen, v.z * invLen };
}

/// Self-contained symmetric 3x3 cyclic Jacobi solver.
/// Outputs eigenvalues sorted descending, and corresponding orthonormal eigenvectors in columns.
void SymmetricEigen3(double a[3][3], double eval[3], double evec[3][3]) noexcept {
    double v[3][3] = { { 1.0, 0.0, 0.0 }, { 0.0, 1.0, 0.0 }, { 0.0, 0.0, 1.0 } };

    double scale = 0.0;
    for (int r = 0; r < 3; ++r) {
        for (int c = 0; c < 3; ++c) {
            scale = std::max(scale, std::abs(a[r][c]));
        }
    }

    for (int sweep = 0; sweep < kMaxJacobiSweeps; ++sweep) {
        const double off = std::abs(a[0][1]) + std::abs(a[0][2]) + std::abs(a[1][2]);
        if (off <= 1e-15 * scale) {
            break;
        }

        static constexpr int kPairs[3][2] = { { 0, 1 }, { 0, 2 }, { 1, 2 } };
        for (const auto& pair : kPairs) {
            const int p = pair[0];
            const int q = pair[1];
            if (!(std::abs(a[p][q]) > 1e-16 * scale)) {
                continue;
            }

            const double tau = (a[q][q] - a[p][p]) / (2.0 * a[p][q]);
            const double mag = std::abs(tau);
            const double t = (tau >= 0.0 ? 1.0 : -1.0) / (mag + std::sqrt(mag * mag + 1.0));
            const double c = 1.0 / std::sqrt(t * t + 1.0);
            const double s = t * c;

            for (int i = 0; i < 3; ++i) {
                if (i == p || i == q) continue;
                const double aip = a[i][p];
                const double aiq = a[i][q];
                a[i][p] = a[p][i] = c * aip - s * aiq;
                a[i][q] = a[q][i] = s * aip + c * aiq;
            }
            const double apq = a[p][q];
            a[p][p] -= t * apq;
            a[q][q] += t * apq;
            a[p][q] = a[q][p] = 0.0;

            for (int i = 0; i < 3; ++i) {
                const double vip = v[i][p];
                const double viq = v[i][q];
                v[i][p] = c * vip - s * viq;
                v[i][q] = s * vip + c * viq;
            }
        }
    }

    const double diag[3] = { a[0][0], a[1][1], a[2][2] };
    int order[3] = { 0, 1, 2 };
    for (int i = 1; i < 3; ++i) {
        const int key = order[i];
        int j = i;
        while (j > 0 && diag[order[j - 1]] < diag[key]) {
            order[j] = order[j - 1];
            --j;
        }
        order[j] = key;
    }

    for (int k = 0; k < 3; ++k) {
        eval[k] = diag[order[k]];
        for (int r = 0; r < 3; ++r) {
            evec[r][k] = v[r][order[k]];
        }
    }
}

} // namespace

struct ViewParameterPredictor::Impl {
#if HAS_ORT
    std::unique_ptr<Ort::Env> env;
    std::unique_ptr<Ort::Session> session;
    std::unique_ptr<Ort::SessionOptions> sessionOptions;
    std::unique_ptr<Ort::MemoryInfo> memoryInfo;
    std::vector<std::string> inputNames;
    std::vector<std::string> outputNames;
    std::vector<const char*> inputNamePtrs;
    std::vector<const char*> outputNamePtrs;
    bool ortReady = false;

    // Pre-bound I/O for the 3-output contract (normal, offset, split_prob):
    // tensors are created once in Initialize() over these buffers, so Predict()
    // calls the Run() overload that writes into them and allocates nothing on
    // the exe side. The buffers live in Impl (heap, stable address) rather than
    // in the predictor, whose members move with it.
    std::array<float, kViewParamInputDim> inputBuf{};
    std::array<float, 3> outNormal{};
    std::array<float, 1> outOffset{};
    std::array<float, 1> outProb{};
    Ort::Value boundInput{ nullptr };
    std::array<Ort::Value, 3> boundOutputs{ Ort::Value{ nullptr }, Ort::Value{ nullptr }, Ort::Value{ nullptr } };
    bool ioBound = false;
#endif
};

ViewParameterPredictor::ViewParameterPredictor()
    : impl_(std::make_unique<Impl>()) {
    ViewParameterPredictorConfig defaultCfg{};
    Initialize(defaultCfg);
}

ViewParameterPredictor::ViewParameterPredictor(const ViewParameterPredictorConfig& config)
    : impl_(std::make_unique<Impl>()) {
    Initialize(config);
}

ViewParameterPredictor::~ViewParameterPredictor() = default;

ViewParameterPredictor::ViewParameterPredictor(ViewParameterPredictor&&) noexcept = default;
ViewParameterPredictor& ViewParameterPredictor::operator=(ViewParameterPredictor&&) noexcept = default;

bool ViewParameterPredictor::Initialize(const ViewParameterPredictorConfig& config) {
    config_ = config;
    initialized_ = true;
    hasLoadedOnnxModel_ = false;

#if HAS_ORT
    if (!config.onnxModelPath.empty() && !config.useDirectPcaFallback) {
        try {
            impl_->env = std::make_unique<Ort::Env>(ORT_LOGGING_LEVEL_WARNING, "ViewParameterPredictor");
            impl_->sessionOptions = std::make_unique<Ort::SessionOptions>();
            impl_->sessionOptions->SetIntraOpNumThreads(1);
            impl_->sessionOptions->SetInterOpNumThreads(1);

            std::wstring widePath(config.onnxModelPath.begin(), config.onnxModelPath.end());
            impl_->session = std::make_unique<Ort::Session>(*impl_->env, widePath.c_str(), *impl_->sessionOptions);
            impl_->memoryInfo = std::make_unique<Ort::MemoryInfo>(
                Ort::MemoryInfo::CreateCpu(OrtArenaAllocator, OrtMemTypeDefault));

            Ort::AllocatorWithDefaultOptions allocator;
            const std::size_t inCount = impl_->session->GetInputCount();
            const std::size_t outCount = impl_->session->GetOutputCount();

            impl_->inputNames.clear();
            impl_->inputNamePtrs.clear();
            for (std::size_t i = 0; i < inCount; ++i) {
                auto nameAlloc = impl_->session->GetInputNameAllocated(i, allocator);
                impl_->inputNames.emplace_back(nameAlloc.get());
            }
            for (const auto& name : impl_->inputNames) {
                impl_->inputNamePtrs.push_back(name.c_str());
            }

            impl_->outputNames.clear();
            impl_->outputNamePtrs.clear();
            for (std::size_t i = 0; i < outCount; ++i) {
                auto nameAlloc = impl_->session->GetOutputNameAllocated(i, allocator);
                impl_->outputNames.emplace_back(nameAlloc.get());
            }
            for (const auto& name : impl_->outputNames) {
                impl_->outputNamePtrs.push_back(name.c_str());
            }

            impl_->ortReady = true;
            hasLoadedOnnxModel_ = true;

            impl_->ioBound = false;
            if (inCount == 1 && outCount == 3) {
                const std::array<int64_t, 2> inShape = { 1, static_cast<int64_t>(kViewParamInputDim) };
                const std::array<int64_t, 2> normalShape = { 1, 3 };
                const std::array<int64_t, 2> scalarShape = { 1, 1 };
                impl_->boundInput = Ort::Value::CreateTensor<float>(
                    *impl_->memoryInfo, impl_->inputBuf.data(), impl_->inputBuf.size(),
                    inShape.data(), inShape.size());
                impl_->boundOutputs[0] = Ort::Value::CreateTensor<float>(
                    *impl_->memoryInfo, impl_->outNormal.data(), impl_->outNormal.size(),
                    normalShape.data(), normalShape.size());
                impl_->boundOutputs[1] = Ort::Value::CreateTensor<float>(
                    *impl_->memoryInfo, impl_->outOffset.data(), impl_->outOffset.size(),
                    scalarShape.data(), scalarShape.size());
                impl_->boundOutputs[2] = Ort::Value::CreateTensor<float>(
                    *impl_->memoryInfo, impl_->outProb.data(), impl_->outProb.size(),
                    scalarShape.data(), scalarShape.size());
                impl_->ioBound = true;
            }
        } catch (const std::exception& e) {
            // Never a silent fallback: say why the analytical path is used.
            std::fprintf(stderr, "ViewParameterPredictor: ONNX load failed for '%s' (%s); "
                                 "using the analytical PCA proposal\n",
                         config.onnxModelPath.c_str(), e.what());
            impl_->ortReady = false;
            impl_->ioBound = false;
            hasLoadedOnnxModel_ = false;
        } catch (...) {
            std::fprintf(stderr, "ViewParameterPredictor: ONNX load failed for '%s' (unknown error); "
                                 "using the analytical PCA proposal\n",
                         config.onnxModelPath.c_str());
            impl_->ortReady = false;
            impl_->ioBound = false;
            hasLoadedOnnxModel_ = false;
        }
    }
#endif

    return true;
}

GeometryDescriptors ViewParameterPredictor::ComputeGeometryDescriptors(
    std::span<const BoundingBox> boxes) noexcept {
    GeometryDescriptors desc{};
    if (boxes.empty()) {
        return desc;
    }

    desc.primitiveCount = boxes.size();
    desc.minBox = boxes[0].min;
    desc.maxBox = boxes[0].max;

    double sumX = 0.0;
    double sumY = 0.0;
    double sumZ = 0.0;

    for (const auto& b : boxes) {
        desc.minBox.x = std::min(desc.minBox.x, b.min.x);
        desc.minBox.y = std::min(desc.minBox.y, b.min.y);
        desc.minBox.z = std::min(desc.minBox.z, b.min.z);
        desc.maxBox.x = std::max(desc.maxBox.x, b.max.x);
        desc.maxBox.y = std::max(desc.maxBox.y, b.max.y);
        desc.maxBox.z = std::max(desc.maxBox.z, b.max.z);

        const Vector3 c = BoxCentroid(b);
        sumX += static_cast<double>(c.x);
        sumY += static_cast<double>(c.y);
        sumZ += static_cast<double>(c.z);
    }

    const double invN = 1.0 / static_cast<double>(boxes.size());
    desc.centroid = {
        static_cast<float>(sumX * invN),
        static_cast<float>(sumY * invN),
        static_cast<float>(sumZ * invN)
    };

    desc.extents = {
        desc.maxBox.x - desc.minBox.x,
        desc.maxBox.y - desc.minBox.y,
        desc.maxBox.z - desc.minBox.z
    };

    double cov[3][3] = { { 0.0, 0.0, 0.0 }, { 0.0, 0.0, 0.0 }, { 0.0, 0.0, 0.0 } };
    for (const auto& b : boxes) {
        const Vector3 c = BoxCentroid(b);
        const double dx = static_cast<double>(c.x) - static_cast<double>(desc.centroid.x);
        const double dy = static_cast<double>(c.y) - static_cast<double>(desc.centroid.y);
        const double dz = static_cast<double>(c.z) - static_cast<double>(desc.centroid.z);

        cov[0][0] += dx * dx;
        cov[0][1] += dx * dy;
        cov[0][2] += dx * dz;
        cov[1][1] += dy * dy;
        cov[1][2] += dy * dz;
        cov[2][2] += dz * dz;
    }

    cov[0][0] *= invN;
    cov[0][1] *= invN;
    cov[0][2] *= invN;
    cov[1][0] = cov[0][1];
    cov[1][1] *= invN;
    cov[1][2] *= invN;
    cov[2][0] = cov[0][2];
    cov[2][1] = cov[1][2];
    cov[2][2] *= invN;

    for (int r = 0; r < 3; ++r) {
        for (int c = 0; c < 3; ++c) {
            desc.covariance[r * 3 + c] = static_cast<float>(cov[r][c]);
        }
    }

    double eval[3] = { 0.0, 0.0, 0.0 };
    double evec[3][3] = { { 0.0, 0.0, 0.0 }, { 0.0, 0.0, 0.0 }, { 0.0, 0.0, 0.0 } };
    SymmetricEigen3(cov, eval, evec);

    desc.lambdaMax = static_cast<float>(eval[0]);
    desc.lambda2   = static_cast<float>(eval[1]);
    desc.lambda3   = static_cast<float>(eval[2]);

    if (std::abs(eval[0] - eval[1]) <= kAmbiguousEigenGapRatio * std::abs(eval[0])) {
        // Ambiguous eigen-gap fallback: largest extent axis
        if (desc.extents.x >= desc.extents.y && desc.extents.x >= desc.extents.z) {
            desc.pcaAxis = { 1.0f, 0.0f, 0.0f };
        } else if (desc.extents.y >= desc.extents.z) {
            desc.pcaAxis = { 0.0f, 1.0f, 0.0f };
        } else {
            desc.pcaAxis = { 0.0f, 0.0f, 1.0f };
        }
    } else {
        Vector3 rawAxis{
            static_cast<float>(evec[0][0]),
            static_cast<float>(evec[1][0]),
            static_cast<float>(evec[2][0])
        };
        desc.pcaAxis = NormalizeSafe(rawAxis, { 1.0f, 0.0f, 0.0f });
    }

    return desc;
}

GeometryDescriptors ViewParameterPredictor::ComputeGeometryDescriptors(
    std::span<const Vector3> points) noexcept {
    GeometryDescriptors desc{};
    if (points.empty()) {
        return desc;
    }

    desc.primitiveCount = points.size();
    desc.minBox = points[0];
    desc.maxBox = points[0];

    double sumX = 0.0;
    double sumY = 0.0;
    double sumZ = 0.0;

    for (const auto& p : points) {
        desc.minBox.x = std::min(desc.minBox.x, p.x);
        desc.minBox.y = std::min(desc.minBox.y, p.y);
        desc.minBox.z = std::min(desc.minBox.z, p.z);
        desc.maxBox.x = std::max(desc.maxBox.x, p.x);
        desc.maxBox.y = std::max(desc.maxBox.y, p.y);
        desc.maxBox.z = std::max(desc.maxBox.z, p.z);

        sumX += static_cast<double>(p.x);
        sumY += static_cast<double>(p.y);
        sumZ += static_cast<double>(p.z);
    }

    const double invN = 1.0 / static_cast<double>(points.size());
    desc.centroid = {
        static_cast<float>(sumX * invN),
        static_cast<float>(sumY * invN),
        static_cast<float>(sumZ * invN)
    };

    desc.extents = {
        desc.maxBox.x - desc.minBox.x,
        desc.maxBox.y - desc.minBox.y,
        desc.maxBox.z - desc.minBox.z
    };

    double cov[3][3] = { { 0.0, 0.0, 0.0 }, { 0.0, 0.0, 0.0 }, { 0.0, 0.0, 0.0 } };
    for (const auto& p : points) {
        const double dx = static_cast<double>(p.x) - static_cast<double>(desc.centroid.x);
        const double dy = static_cast<double>(p.y) - static_cast<double>(desc.centroid.y);
        const double dz = static_cast<double>(p.z) - static_cast<double>(desc.centroid.z);

        cov[0][0] += dx * dx;
        cov[0][1] += dx * dy;
        cov[0][2] += dx * dz;
        cov[1][1] += dy * dy;
        cov[1][2] += dy * dz;
        cov[2][2] += dz * dz;
    }

    cov[0][0] *= invN;
    cov[0][1] *= invN;
    cov[0][2] *= invN;
    cov[1][0] = cov[0][1];
    cov[1][1] *= invN;
    cov[1][2] *= invN;
    cov[2][0] = cov[0][2];
    cov[2][1] = cov[1][2];
    cov[2][2] *= invN;

    for (int r = 0; r < 3; ++r) {
        for (int c = 0; c < 3; ++c) {
            desc.covariance[r * 3 + c] = static_cast<float>(cov[r][c]);
        }
    }

    double eval[3] = { 0.0, 0.0, 0.0 };
    double evec[3][3] = { { 0.0, 0.0, 0.0 }, { 0.0, 0.0, 0.0 }, { 0.0, 0.0, 0.0 } };
    SymmetricEigen3(cov, eval, evec);

    desc.lambdaMax = static_cast<float>(eval[0]);
    desc.lambda2   = static_cast<float>(eval[1]);
    desc.lambda3   = static_cast<float>(eval[2]);

    if (std::abs(eval[0] - eval[1]) <= kAmbiguousEigenGapRatio * std::abs(eval[0])) {
        if (desc.extents.x >= desc.extents.y && desc.extents.x >= desc.extents.z) {
            desc.pcaAxis = { 1.0f, 0.0f, 0.0f };
        } else if (desc.extents.y >= desc.extents.z) {
            desc.pcaAxis = { 0.0f, 1.0f, 0.0f };
        } else {
            desc.pcaAxis = { 0.0f, 0.0f, 1.0f };
        }
    } else {
        Vector3 rawAxis{
            static_cast<float>(evec[0][0]),
            static_cast<float>(evec[1][0]),
            static_cast<float>(evec[2][0])
        };
        desc.pcaAxis = NormalizeSafe(rawAxis, { 1.0f, 0.0f, 0.0f });
    }

    return desc;
}

void ViewParameterPredictor::EncodeFeatures(
    const Camera3D& camera,
    const GeometryDescriptors& geom,
    std::span<float> outFeatures) noexcept {
    if (outFeatures.size() < kViewParamInputDim) {
        return;
    }

    const Vector3 dirRaw = {
        camera.target.x - camera.position.x,
        camera.target.y - camera.position.y,
        camera.target.z - camera.position.z
    };
    const float radius = std::sqrt(DotProduct(dirRaw, dirRaw));
    const Vector3 dir = NormalizeSafe(dirRaw, { 0.0f, 0.0f, -1.0f });
    const Vector3 up = NormalizeSafe(camera.up, { 0.0f, 1.0f, 0.0f });

    const float normR = radius > 1e-4f ? radius : 1.0f;
    const Vector3 posNorm = {
        camera.position.x / normR,
        camera.position.y / normR,
        camera.position.z / normR
    };

    const float fovNorm = camera.fovy / 90.0f;
    const float theta = std::atan2(dir.z, dir.x);
    const float sinTheta = std::sin(theta);
    const float cosTheta = std::cos(theta);
    const float sin2Theta = std::sin(2.0f * theta);
    const float cos2Theta = std::cos(2.0f * theta);

    // 0..2: Camera Position Normalized
    outFeatures[0] = posNorm.x;
    outFeatures[1] = posNorm.y;
    outFeatures[2] = posNorm.z;

    // 3..5: Camera Direction
    outFeatures[3] = dir.x;
    outFeatures[4] = dir.y;
    outFeatures[5] = dir.z;

    // 6..8: Camera Up
    outFeatures[6] = up.x;
    outFeatures[7] = up.y;
    outFeatures[8] = up.z;

    // 9: Radius Normalized
    outFeatures[9] = radius * 0.1f;

    // 10: FOV Normalized
    outFeatures[10] = fovNorm;

    // 11..14: Fourier / Angular Harmonics
    outFeatures[11] = sinTheta;
    outFeatures[12] = cosTheta;
    outFeatures[13] = sin2Theta;
    outFeatures[14] = cos2Theta;

    // 15..17: Centroid Normalized
    outFeatures[15] = geom.centroid.x / normR;
    outFeatures[16] = geom.centroid.y / normR;
    outFeatures[17] = geom.centroid.z / normR;

    // 18..20: Extents Normalized
    outFeatures[18] = geom.extents.x / normR;
    outFeatures[19] = geom.extents.y / normR;
    outFeatures[20] = geom.extents.z / normR;

    // 21..26: Covariance upper triangular elements (normalized)
    const float covScale = 1.0f / (normR * normR);
    outFeatures[21] = geom.covariance[0] * covScale; // xx
    outFeatures[22] = geom.covariance[4] * covScale; // yy
    outFeatures[23] = geom.covariance[8] * covScale; // zz
    outFeatures[24] = geom.covariance[1] * covScale; // xy
    outFeatures[25] = geom.covariance[2] * covScale; // xz
    outFeatures[26] = geom.covariance[5] * covScale; // yz

    // 27..29: PCA Dominant Axis
    outFeatures[27] = geom.pcaAxis.x;
    outFeatures[28] = geom.pcaAxis.y;
    outFeatures[29] = geom.pcaAxis.z;
}

PredictedSplitPlane ViewParameterPredictor::Predict(
    const Camera3D& camera,
    const GeometryDescriptors& geom) const {
    const auto startTime = std::chrono::steady_clock::now();
    ++inferenceCount_;

    PredictedSplitPlane split{};

#if HAS_ORT
    if (impl_ && impl_->ortReady && impl_->ioBound && !config_.useDirectPcaFallback) {
        // Zero-allocation path: write features into the bound input buffer and
        // let Run() fill the pre-bound output tensors in place.
        EncodeFeatures(camera, geom, std::span<float>(impl_->inputBuf.data(), kViewParamInputDim));
        impl_->session->Run(Ort::RunOptions{ nullptr },
                            impl_->inputNamePtrs.data(), &impl_->boundInput, 1,
                            impl_->outputNamePtrs.data(), impl_->boundOutputs.data(),
                            impl_->boundOutputs.size());

        split.normal = NormalizeSafe({ impl_->outNormal[0], impl_->outNormal[1], impl_->outNormal[2] },
                                     geom.pcaAxis);
        split.offset = std::clamp(impl_->outOffset[0], 0.01f, 0.99f);
        split.splitProbability = std::clamp(impl_->outProb[0], 0.0f, 1.0f);
        split.shouldSplit = (split.splitProbability >= config_.stopThreshold);

        const auto endTime = std::chrono::steady_clock::now();
        lastLatencyMs_ = std::chrono::duration<float, std::milli>(endTime - startTime).count();
        return split;
    }
    // Other output layouts (e.g. a single packed output) keep the allocating
    // Run() overload; only the 3-output contract is pre-bound.
    if (impl_ && impl_->ortReady && !config_.useDirectPcaFallback) {
        EncodeFeatures(camera, geom, std::span<float>(featureScratch_.data(), kViewParamInputDim));

        const std::array<int64_t, 2> inputShape = { 1, static_cast<int64_t>(kViewParamInputDim) };
        Ort::Value inputTensor = Ort::Value::CreateTensor<float>(
            *impl_->memoryInfo,
            featureScratch_.data(),
            kViewParamInputDim,
            inputShape.data(),
            inputShape.size());

        auto outputTensors = impl_->session->Run(
            Ort::RunOptions{ nullptr },
            impl_->inputNamePtrs.data(),
            &inputTensor,
            1,
            impl_->outputNamePtrs.data(),
            impl_->outputNamePtrs.size());

        // Extract outputs: normal (3), offset (1), split_prob (1)
        if (outputTensors.size() >= 3) {
            const float* nPtr = outputTensors[0].GetTensorData<float>();
            const float* dPtr = outputTensors[1].GetTensorData<float>();
            const float* pPtr = outputTensors[2].GetTensorData<float>();

            split.normal = NormalizeSafe({ nPtr[0], nPtr[1], nPtr[2] }, geom.pcaAxis);
            split.offset = std::clamp(*dPtr, 0.01f, 0.99f);
            split.splitProbability = std::clamp(*pPtr, 0.0f, 1.0f);
            split.shouldSplit = (split.splitProbability >= config_.stopThreshold);
        } else if (!outputTensors.empty()) {
            const float* outPtr = outputTensors[0].GetTensorData<float>();
            split.normal = NormalizeSafe({ outPtr[0], outPtr[1], outPtr[2] }, geom.pcaAxis);
            split.offset = std::clamp(outPtr[3], 0.01f, 0.99f);
            split.splitProbability = (outputTensors[0].GetTensorTypeAndShapeInfo().GetElementCount() >= 5)
                                         ? std::clamp(outPtr[4], 0.0f, 1.0f)
                                         : 1.0f;
            split.shouldSplit = (split.splitProbability >= config_.stopThreshold);
        }

        const auto endTime = std::chrono::steady_clock::now();
        lastLatencyMs_ = std::chrono::duration<float, std::milli>(endTime - startTime).count();
        return split;
    }
#endif

    // Deterministic analytical proposal fallback (PCA / view-aligned hybrid)
    const Vector3 dirRaw = {
        camera.target.x - camera.position.x,
        camera.target.y - camera.position.y,
        camera.target.z - camera.position.z
    };
    const Vector3 camDir = NormalizeSafe(dirRaw, { 0.0f, 0.0f, -1.0f });

    // Align split normal primarily with PCA dominant axis; if nearly parallel to view ray,
    // cross with camera up to produce an optimal view-perpendicular slice
    Vector3 splitNormal = geom.pcaAxis;
    const float viewAlignment = std::abs(DotProduct(splitNormal, camDir));
    if (viewAlignment > 0.85f) {
        Vector3 perp = {
            camDir.y * camera.up.z - camDir.z * camera.up.y,
            camDir.z * camera.up.x - camDir.x * camera.up.z,
            camDir.x * camera.up.y - camDir.y * camera.up.x
        };
        splitNormal = NormalizeSafe(perp, geom.pcaAxis);
    }

    if (config_.enforceUnitNormal) {
        split.normal = NormalizeSafe(splitNormal, { 1.0f, 0.0f, 0.0f });
    } else {
        split.normal = splitNormal;
    }

    split.offset = 0.5f; // Median split along normal
    split.splitProbability = (geom.primitiveCount > 4) ? 1.0f : 0.0f;
    split.shouldSplit = (split.splitProbability >= config_.stopThreshold);

    const auto endTime = std::chrono::steady_clock::now();
    lastLatencyMs_ = std::chrono::duration<float, std::milli>(endTime - startTime).count();
    return split;
}

PredictedSplitPlane ViewParameterPredictor::Predict(
    const Camera3D& camera,
    std::span<const BoundingBox> boxes) const {
    const GeometryDescriptors geom = ComputeGeometryDescriptors(boxes);
    return Predict(camera, geom);
}

void ViewParameterPredictor::PartitionPrimitives(
    std::span<const BoundingBox> primitives,
    const PredictedSplitPlane& split,
    std::vector<std::size_t>& leftIndices,
    std::vector<std::size_t>& rightIndices) const {
    leftIndices.clear();
    rightIndices.clear();

    if (primitives.empty()) {
        return;
    }

    float minProj = std::numeric_limits<float>::infinity();
    float maxProj = -std::numeric_limits<float>::infinity();

    for (const auto& box : primitives) {
        const Vector3 c = BoxCentroid(box);
        const float proj = DotProduct(split.normal, c);
        minProj = std::min(minProj, proj);
        maxProj = std::max(maxProj, proj);
    }

    const float spread = maxProj - minProj;
    const float splitPlane = (spread > 1e-6f)
                                 ? (minProj + split.offset * spread)
                                 : minProj;

    for (std::size_t i = 0; i < primitives.size(); ++i) {
        const Vector3 c = BoxCentroid(primitives[i]);
        const float proj = DotProduct(split.normal, c);
        if (proj <= splitPlane) {
            leftIndices.push_back(i);
        } else {
            rightIndices.push_back(i);
        }
    }

    // Mathematical guarantee: non-empty child nodes
    if (leftIndices.empty() && !rightIndices.empty()) {
        leftIndices.push_back(rightIndices.back());
        rightIndices.pop_back();
    } else if (rightIndices.empty() && !leftIndices.empty()) {
        rightIndices.push_back(leftIndices.back());
        leftIndices.pop_back();
    }
}

float ViewParameterPredictor::EvaluateTraversalCost(
    std::span<const BoundingBox> primitives,
    const PredictedSplitPlane& split,
    const Ray& ray,
    float costTraversal,
    float costIntersect) const noexcept {
    if (primitives.empty()) {
        return 0.0f;
    }

    // Compute root bounds
    BoundingBox rootBox = primitives[0];
    for (std::size_t i = 1; i < primitives.size(); ++i) {
        rootBox.min.x = std::min(rootBox.min.x, primitives[i].min.x);
        rootBox.min.y = std::min(rootBox.min.y, primitives[i].min.y);
        rootBox.min.z = std::min(rootBox.min.z, primitives[i].min.z);
        rootBox.max.x = std::max(rootBox.max.x, primitives[i].max.x);
        rootBox.max.y = std::max(rootBox.max.y, primitives[i].max.y);
        rootBox.max.z = std::max(rootBox.max.z, primitives[i].max.z);
    }

    const RayCollision rootHit = GetRayCollisionBox(ray, rootBox);
    if (!rootHit.hit) {
        return costTraversal; // Visited root only
    }

    float minProj = std::numeric_limits<float>::infinity();
    float maxProj = -std::numeric_limits<float>::infinity();

    for (const auto& box : primitives) {
        const Vector3 c = BoxCentroid(box);
        const float proj = DotProduct(split.normal, c);
        minProj = std::min(minProj, proj);
        maxProj = std::max(maxProj, proj);
    }

    const float spread = maxProj - minProj;
    const float splitPlane = (spread > 1e-6f)
                                 ? (minProj + split.offset * spread)
                                 : minProj;

    BoundingBox leftBox{};
    BoundingBox rightBox{};
    bool hasLeft = false;
    bool hasRight = false;
    std::size_t leftPrims = 0;
    std::size_t rightPrims = 0;

    for (const auto& box : primitives) {
        const Vector3 c = BoxCentroid(box);
        const float proj = DotProduct(split.normal, c);
        if (proj <= splitPlane) {
            if (!hasLeft) {
                leftBox = box;
                hasLeft = true;
            } else {
                leftBox.min.x = std::min(leftBox.min.x, box.min.x);
                leftBox.min.y = std::min(leftBox.min.y, box.min.y);
                leftBox.min.z = std::min(leftBox.min.z, box.min.z);
                leftBox.max.x = std::max(leftBox.max.x, box.max.x);
                leftBox.max.y = std::max(leftBox.max.y, box.max.y);
                leftBox.max.z = std::max(leftBox.max.z, box.max.z);
            }
            ++leftPrims;
        } else {
            if (!hasRight) {
                rightBox = box;
                hasRight = true;
            } else {
                rightBox.min.x = std::min(rightBox.min.x, box.min.x);
                rightBox.min.y = std::min(rightBox.min.y, box.min.y);
                rightBox.min.z = std::min(rightBox.min.z, box.min.z);
                rightBox.max.x = std::max(rightBox.max.x, box.max.x);
                rightBox.max.y = std::max(rightBox.max.y, box.max.y);
                rightBox.max.z = std::max(rightBox.max.z, box.max.z);
            }
            ++rightPrims;
        }
    }

    float cost = costTraversal; // Root node test
    if (hasLeft) {
        cost += costTraversal;
        const RayCollision leftHit = GetRayCollisionBox(ray, leftBox);
        if (leftHit.hit) {
            cost += static_cast<float>(leftPrims) * costIntersect;
        }
    }
    if (hasRight) {
        cost += costTraversal;
        const RayCollision rightHit = GetRayCollisionBox(ray, rightBox);
        if (rightHit.hit) {
            cost += static_cast<float>(rightPrims) * costIntersect;
        }
    }

    return cost;
}

} // namespace nosp::neural
