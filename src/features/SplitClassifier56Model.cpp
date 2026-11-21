// Winner 56's pose encoder, normalization reader and classifier, as the feature 56 uses them (see the header).
#include "nosp/features/SplitClassifier56.hpp"

#include "nosp/neural/OnnxRuntimeBridge.hpp"

#include <nlohmann/json.hpp>

#include <cmath>
#include <exception>
#include <fstream>
#include <sstream>

namespace nosp::features::split56 {

namespace {

constexpr const char* kPoseInput = "pose_enc"; // the winner's graph (train_surrogate.py, R.POSE_INPUT)
constexpr const char* kScoreOutput = "score";  // R.OUTPUT

} // namespace

bool ReadNormalization(const std::filesystem::path& path, Normalization& out, std::string& err) {
    std::ifstream in(path);
    if (!in) {
        err = "cannot open the normalization " + path.string();
        return false;
    }
    try {
        const nlohmann::json j = nlohmann::json::parse(in);
        const auto& c = j.at("center");
        if (!c.is_array() || c.size() != 3) {
            err = path.string() + ": center must have 3 values";
            return false;
        }
        for (std::size_t i = 0; i < 3; ++i) out.center[i] = c.at(i).get<double>();
        out.radius = j.at("radius").get<double>();
    } catch (const std::exception& e) {
        err = path.string() + ": " + e.what();
        return false;
    }
    if (!(out.radius > 0.0) || !std::isfinite(out.radius)) {
        err = path.string() + ": the radius must be a positive number";
        return false;
    }
    return true;
}

void EncodePose(const CameraPoseRecord& pose, const Normalization& norm, std::array<float, kPoseDim>& out) {
    // direction from the center, the log of the distance over the radius, and the rotation as six numbers.
    const double dx = double(pose.posX) - norm.center[0];
    const double dy = double(pose.posY) - norm.center[1];
    const double dz = double(pose.posZ) - norm.center[2];
    const double dist = std::sqrt(dx * dx + dy * dy + dz * dz);
    const double safe = dist > 1e-12 ? dist : 1e-12;
    out[0] = static_cast<float>(dx / safe);
    out[1] = static_cast<float>(dy / safe);
    out[2] = static_cast<float>(dz / safe);
    out[3] = static_cast<float>(std::log(safe / norm.radius));

    // canonical quaternion: unit length, qw >= 0 (a zero quaternion is the identity)
    double w = pose.rotW, x = pose.rotX, y = pose.rotY, z = pose.rotZ;
    const double n = std::sqrt(w * w + x * x + y * y + z * z);
    if (n <= 1e-12) {
        w = 1.0;
        x = y = z = 0.0;
    } else {
        w /= n;
        x /= n;
        y /= n;
        z /= n;
    }
    if (w < 0.0) {
        w = -w;
        x = -x;
        y = -y;
        z = -z;
    }
    // the first two columns of the rotation matrix, as the winner's quat_to_rot6d writes them
    const double r00 = 1 - 2 * (y * y + z * z);
    const double r10 = 2 * (x * y + w * z);
    const double r20 = 2 * (x * z - w * y);
    const double r01 = 2 * (x * y - w * z);
    const double r11 = 1 - 2 * (x * x + z * z);
    const double r21 = 2 * (y * z + w * x);
    out[4] = static_cast<float>(r00);
    out[5] = static_cast<float>(r10);
    out[6] = static_cast<float>(r20);
    out[7] = static_cast<float>(r01);
    out[8] = static_cast<float>(r11);
    out[9] = static_cast<float>(r21);
}

Classifier::Classifier() = default;
Classifier::~Classifier() = default;

bool Classifier::Open(const std::filesystem::path& onnx, std::string& err) {
    bridge_.reset();
    std::error_code ec;
    bytes_ = static_cast<std::size_t>(std::filesystem::file_size(onnx, ec));
    if (ec) {
        err = "cannot read the classifier " + onnx.string();
        return false;
    }
    neural::OnnxSessionConfig cfg;
    cfg.modelPath = onnx.string();
    cfg.intraOpNumThreads = 1; // the winner's inference: one thread, CPU
    cfg.interOpNumThreads = 1;
    try {
        bridge_ = std::make_unique<neural::OnnxRuntimeBridge>(cfg);
    } catch (const std::exception& e) {
        err = std::string("the classifier ") + onnx.string() + " did not open: " + e.what();
        return false;
    }
    if (!bridge_ || !bridge_->IsInitialized()) {
        err = "the classifier " + onnx.string() + " did not open (ONNX Runtime missing?)";
        return false;
    }
    return true;
}

bool Classifier::Pick(const std::array<float, kPoseDim>& pose, std::uint32_t& cell, std::string& err) {
    if (!bridge_) {
        err = "the classifier is not open";
        return false;
    }
    const std::vector<std::int64_t> shape{ 1, kPoseDim };
    const neural::InferenceResult r = bridge_->RunInference(kPoseInput, pose.data(), shape, { kScoreOutput });
    if (!r.success || r.outputs.empty() || r.outputs[0].size() != kCells) {
        err = "classifier inference failed: " + r.errorMessage;
        return false;
    }
    const std::vector<float>& logits = r.outputs[0];
    std::size_t best = 0;
    for (std::size_t i = 1; i < logits.size(); ++i) {
        if (logits[i] > logits[best]) best = i;
    }
    cell = static_cast<std::uint32_t>(best);
    return true;
}

} // namespace nosp::features::split56
