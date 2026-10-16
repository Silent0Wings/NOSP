#include "nosp/neural/DepthPlanePredictor.hpp"

#include "nosp/neural/OnnxMetadata.hpp"
#include "nosp/neural/OnnxRuntimeBridge.hpp"

#include <algorithm>
#include <chrono>
#include <cstdio>
#include <exception>
#include <map>
#include <vector>

namespace nosp::neural {

namespace {

constexpr std::uint32_t kNodes = spatial::kDepthPlaneMaxNodes;
constexpr std::uint32_t kBudgets = spatial::kDepthPlaneBudgetCount;
constexpr float kOffsetMin = 0.05f;
constexpr float kOffsetMax = 0.95f;

/// Decode one pose's raw outputs (contract decode rules). False when the
/// model's node_present disagrees with the depth-derived rule.
bool DecodeOne(const float* depthLogits, const float* axisLogits, const float* offset, const float* present,
               DepthPlanePrediction& out) {
    std::uint32_t depth = 0;
    for (std::uint32_t d = 0; d < kBudgets; ++d) {
        out.depthLogits[d] = depthLogits[d];
        if (depthLogits[d] > depthLogits[depth]) depth = d; // strict: ties keep the lowest budget
    }
    out.depth = depth;
    out.planeCount = spatial::PlaneCountForBudget(depth);
    bool agree = true;
    for (std::uint32_t i = 0; i < kNodes; ++i) {
        const bool active = i < out.planeCount;
        if ((present[i] > 0.5f) != active) agree = false;
        out.present[i] = active;
        int axis = 0;
        for (int a = 1; a < 3; ++a) {
            if (axisLogits[i * 3 + a] > axisLogits[i * 3 + axis]) axis = a; // ties keep the lowest axis
        }
        out.axis[i] = active ? axis : -1;
        out.offset[i] = std::clamp(offset[i], kOffsetMin, kOffsetMax);
    }
    return agree;
}

} // namespace

struct DepthPlanePredictor::Impl {
    std::unique_ptr<OnnxRuntimeBridge> bridge;
    DepthPlaneStatus status = DepthPlaneStatus::Uninitialized;
    std::string error;
    std::map<std::string, std::string> meta;
    std::string empty;
    // Output scratch for ONE pose, in session output order (bound by name at load).
    std::vector<float> depthLogits = std::vector<float>(kBudgets);
    std::vector<float> axisLogits = std::vector<float>(kNodes * 3);
    std::vector<float> offset = std::vector<float>(kNodes);
    std::vector<float> present = std::vector<float>(kNodes);
    std::vector<float*> buffers;
    std::vector<std::size_t> sizes;
    std::vector<std::int64_t> inputShape{ 1, 7 };
    std::array<float, 7> input{};
    float latencyMs = 0.0f;
    std::uint64_t inferences = 0;

    void Fail(DepthPlaneStatus s, std::string msg) {
        status = s;
        error = std::move(msg);
        bridge.reset();
    }

    void Load(const std::string& path, const std::string& expectedSha) {
        for (const char* key : { kMetaDatasetSha, kMetaMeshSha, kMetaCkptSha, kMetaScene, kMetaBudgetMode }) {
            meta[key] = ReadOnnxMetadataStampFromFile(path, key);
        }
        for (const char* key : { kMetaDatasetSha, kMetaMeshSha, kMetaCkptSha, kMetaScene, kMetaBudgetMode }) {
            // mesh / checkpoint sha may legitimately be "" (no sidecar / in-memory export), but
            // the KEY must exist; ReadOnnxMetadataStamp returns "" for both, so require the
            // binding keys to be non-empty and the budget mode to be the frozen value.
            if ((std::string(key) == kMetaDatasetSha || std::string(key) == kMetaBudgetMode) && meta[key].empty()) {
                Fail(DepthPlaneStatus::MissingMetadata,
                     std::string("model metadata lacks ") + key + " (unbound model refused, no fallback)");
                return;
            }
        }
        if (meta[kMetaBudgetMode] != "symmetric") {
            Fail(DepthPlaneStatus::MissingMetadata,
                 std::string("nosp.budget_mode is '") + meta[kMetaBudgetMode] + "', the contract allows 'symmetric'");
            return;
        }
        if (!expectedSha.empty() && meta[kMetaDatasetSha] != expectedSha) {
            Fail(DepthPlaneStatus::Unbound, "model trained on dataset " + meta[kMetaDatasetSha] + ", expected " +
                                                expectedSha);
            return;
        }
        try {
            OnnxSessionConfig cfg;
            cfg.modelPath = path;
            bridge = std::make_unique<OnnxRuntimeBridge>(cfg);
        } catch (const std::exception& e) {
            Fail(DepthPlaneStatus::Uninitialized, std::string("cannot load the ONNX session: ") + e.what());
            return;
        }
        if (!bridge->IsInitialized()) {
            Fail(DepthPlaneStatus::Uninitialized, "ONNX Runtime unavailable or the session failed to load");
            return;
        }
        const auto& outs = bridge->GetOutputNames();
        const std::map<std::string, std::pair<float*, std::vector<std::int64_t>>> want = {
            { kDepthLogitsName, { depthLogits.data(), { kBudgets } } },
            { kAxisLogitsName, { axisLogits.data(), { kNodes, 3 } } },
            { kOffsetName, { offset.data(), { kNodes } } },
            { kPresentName, { present.data(), { kNodes } } },
        };
        if (bridge->GetInputNames().size() != 1 || bridge->GetInputNames()[0] != kInputName || outs.size() != 4) {
            Fail(DepthPlaneStatus::BadShapes, "expected input camera_pose and exactly the 4 contract outputs");
            return;
        }
        for (const std::string& name : outs) {
            const auto it = want.find(name);
            if (it == want.end()) {
                Fail(DepthPlaneStatus::BadShapes, "unexpected output '" + name + "'");
                return;
            }
            const std::vector<std::int64_t> shape = bridge->GetOutputShape(name);
            const auto& tail = it->second.second;
            if (shape.size() != tail.size() + 1 || !std::equal(tail.begin(), tail.end(), shape.begin() + 1)) {
                Fail(DepthPlaneStatus::BadShapes, "output '" + name + "' has the wrong shape");
                return;
            }
            buffers.push_back(it->second.first);
            std::size_t n = 1;
            for (std::int64_t d : tail) n *= static_cast<std::size_t>(d);
            sizes.push_back(n);
        }
        // Load-time contract probe: node_present must equal the depth-derived rule.
        DepthPlanePrediction probe{};
        input.fill(0.0f);
        if (!bridge->RunInferenceZeroAllocation(kInputName, input.data(), inputShape, buffers, sizes)) {
            Fail(DepthPlaneStatus::InferenceFailed, "the load-time probe inference failed");
            return;
        }
        if (!DecodeOne(depthLogits.data(), axisLogits.data(), offset.data(), present.data(), probe)) {
            Fail(DepthPlaneStatus::BadShapes, "node_present disagrees with i < 2^argmax(depth_logits) - 1");
            return;
        }
        status = DepthPlaneStatus::Ok;
        error.clear();
    }
};

DepthPlanePredictor::DepthPlanePredictor(const std::string& onnxPath) : DepthPlanePredictor(onnxPath, "") {}

DepthPlanePredictor::DepthPlanePredictor(const std::string& onnxPath, const std::string& expectedDatasetSha256)
    : impl_(std::make_unique<Impl>()) {
    impl_->Load(onnxPath, expectedDatasetSha256);
}

DepthPlanePredictor::~DepthPlanePredictor() = default;
DepthPlanePredictor::DepthPlanePredictor(DepthPlanePredictor&&) noexcept = default;
DepthPlanePredictor& DepthPlanePredictor::operator=(DepthPlanePredictor&&) noexcept = default;

bool DepthPlanePredictor::IsReady() const noexcept { return impl_ && impl_->status == DepthPlaneStatus::Ok; }
DepthPlaneStatus DepthPlanePredictor::Status() const noexcept {
    return impl_ ? impl_->status : DepthPlaneStatus::Uninitialized;
}
const std::string& DepthPlanePredictor::LastError() const noexcept { return impl_->error; }
const std::string& DepthPlanePredictor::Metadata(const std::string& key) const {
    const auto it = impl_->meta.find(key);
    return it == impl_->meta.end() ? impl_->empty : it->second;
}
float DepthPlanePredictor::LastInferenceLatencyMs() const noexcept { return impl_->latencyMs; }
std::uint64_t DepthPlanePredictor::InferenceCount() const noexcept { return impl_->inferences; }

bool DepthPlanePredictor::Predict(std::span<const float> pose, DepthPlanePrediction& out) {
    if (!IsReady() || pose.size() != 7) return false;
    Impl& m = *impl_;
    std::copy(pose.begin(), pose.end(), m.input.begin());
    const auto t0 = std::chrono::steady_clock::now();
    const bool ok = m.bridge->RunInferenceZeroAllocation(kInputName, m.input.data(), m.inputShape, m.buffers, m.sizes);
    m.latencyMs = std::chrono::duration<float, std::milli>(std::chrono::steady_clock::now() - t0).count();
    if (!ok) {
        m.error = "inference failed";
        return false;
    }
    ++m.inferences;
    if (!DecodeOne(m.depthLogits.data(), m.axisLogits.data(), m.offset.data(), m.present.data(), out)) {
        m.error = "node_present disagrees with the depth-derived rule";
        return false;
    }
    return true;
}

bool DepthPlanePredictor::PredictBatch(std::span<const float> poses, std::uint32_t batch,
                                       std::span<DepthPlanePrediction> out) {
    // One pose per bound zero-allocation call: the bridge's pre-bound path is
    // batch-1, and a dynamic batch would take its allocating general path.
    if (poses.size() != std::size_t(batch) * 7 || out.size() < batch) return false;
    for (std::uint32_t b = 0; b < batch; ++b) {
        if (!Predict(poses.subspan(std::size_t(b) * 7, 7), out[b])) return false;
    }
    return true;
}

std::uint32_t DepthPlanePredictor::ToPreorderPlanes(const DepthPlanePrediction& p,
                                                    std::span<spatial::SplitConstrainedBuilder::PlaneNode> out) noexcept {
    if (out.size() < kNodes) return 0;
    for (std::uint32_t i = 0; i < kNodes; ++i) {
        spatial::SplitConstrainedBuilder::PlaneNode n{};
        n.present = p.NodeActive(i) && p.axis[i] >= 0;
        n.axis = n.present ? p.axis[i] : -1;
        n.t = p.offset[i];
        out[i] = n;
    }
    return kNodes;
}

spatial::FlatBVH DepthPlanePredictor::BuildPredictedTree(std::span<const spatial::Triangle> tris,
                                                         const DepthPlanePrediction& p,
                                                         const spatial::BuildConfig& cfg,
                                                         spatial::BuildArena& arena) {
    std::array<spatial::SplitConstrainedBuilder::PlaneNode, kNodes> planes{};
    (void)ToPreorderPlanes(p, planes);
    return spatial::SplitConstrainedBuilder::BuildWithSplitTree(tris, planes, cfg, arena);
}

bool DepthPlaneSplitPredictor::Predict(std::span<const float> features, SplitPrediction& out) {
    out.valid = false;
    if (predictor_ == nullptr || !predictor_->Predict(features, last_)) return false;
    if (!last_.NodeActive(0)) return false; // budget 0: no root plane -> the controller evaluates SAH
    out.axis = last_.axis[0];
    out.offset = last_.offset[0];
    out.valid = true;
    return true;
}

} // namespace nosp::neural
