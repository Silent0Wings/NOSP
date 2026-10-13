#include "nosp/spatial/SplitFamily.hpp"
#include "nosp/spatial/ViewAlignedSplitter.hpp"

#include <algorithm>
#include <cmath>

namespace nosp::spatial {
namespace {

constexpr int kMaxJacobiSweeps = 8;

void SymmetricEigen3(double a[3][3], double eval[3], double evec[3][3]) noexcept {
    double v[3][3] = { { 1.0, 0.0, 0.0 }, { 0.0, 1.0, 0.0 }, { 0.0, 0.0, 1.0 } };

    double scale = 0.0;
    for (int r = 0; r < 3; ++r) {
        for (int c = 0; c < 3; ++c) scale = std::max(scale, std::abs(a[r][c]));
    }

    for (int sweep = 0; sweep < kMaxJacobiSweeps; ++sweep) {
        const double off = std::abs(a[0][1]) + std::abs(a[0][2]) + std::abs(a[1][2]);
        if (off <= 1e-15 * scale) break;

        for (int p = 0; p < 2; ++p) {
            for (int q = p + 1; q < 3; ++q) {
                const double apq = a[p][q];
                if (std::abs(apq) <= 1e-16 * scale) continue;

                const double app = a[p][p];
                const double aqq = a[q][q];
                const double tau = (aqq - app) / (2.0 * apq);
                const double t = (tau >= 0.0)
                    ? 1.0 / (tau + std::sqrt(1.0 + tau * tau))
                    : -1.0 / (-tau + std::sqrt(1.0 + tau * tau));
                const double c = 1.0 / std::sqrt(1.0 + t * t);
                const double s = t * c;

                a[p][p] = app - t * apq;
                a[q][q] = aqq + t * apq;
                a[p][q] = 0.0;

                for (int k = 0; k < 3; ++k) {
                    if (k != p && k != q) {
                        const double akp = a[std::min(k, p)][std::max(k, p)];
                        const double akq = a[std::min(k, q)][std::max(k, q)];
                        const double newKp = c * akp - s * akq;
                        const double newKq = s * akp + c * akq;
                        a[std::min(k, p)][std::max(k, p)] = newKp;
                        a[std::min(k, q)][std::max(k, q)] = newKq;
                    }
                }

                for (int k = 0; k < 3; ++k) {
                    const double vkp = v[k][p];
                    const double vkq = v[k][q];
                    v[k][p] = c * vkp - s * vkq;
                    v[k][q] = s * vkp + c * vkq;
                }
            }
        }
    }

    eval[0] = a[0][0];
    eval[1] = a[1][1];
    eval[2] = a[2][2];

    int order[3] = { 0, 1, 2 };
    if (eval[order[0]] < eval[order[1]]) std::swap(order[0], order[1]);
    if (eval[order[1]] < eval[order[2]]) std::swap(order[1], order[2]);
    if (eval[order[0]] < eval[order[1]]) std::swap(order[0], order[1]);

    for (int i = 0; i < 3; ++i) {
        const int src = order[i];
        eval[i] = a[src][src];
        for (int r = 0; r < 3; ++r) {
            evec[r][i] = v[r][src];
        }
    }
}

} // namespace

PcaFrame ComputePcaFrame(std::span<const Triangle> tris) noexcept {
    PcaFrame frame{};
    if (tris.empty()) return frame;

    double meanX = 0.0;
    double meanY = 0.0;
    double meanZ = 0.0;

    for (const auto& tri : tris) {
        const double cx = (tri.v0.x + tri.v1.x + tri.v2.x) / 3.0;
        const double cy = (tri.v0.y + tri.v1.y + tri.v2.y) / 3.0;
        const double cz = (tri.v0.z + tri.v1.z + tri.v2.z) / 3.0;
        meanX += cx;
        meanY += cy;
        meanZ += cz;
    }

    const double invN = 1.0 / static_cast<double>(tris.size());
    meanX *= invN;
    meanY *= invN;
    meanZ *= invN;

    frame.center = { static_cast<float>(meanX), static_cast<float>(meanY), static_cast<float>(meanZ) };

    double cov[3][3] = { { 0.0, 0.0, 0.0 }, { 0.0, 0.0, 0.0 }, { 0.0, 0.0, 0.0 } };
    for (const auto& tri : tris) {
        const double dx = (tri.v0.x + tri.v1.x + tri.v2.x) / 3.0 - meanX;
        const double dy = (tri.v0.y + tri.v1.y + tri.v2.y) / 3.0 - meanY;
        const double dz = (tri.v0.z + tri.v1.z + tri.v2.z) / 3.0 - meanZ;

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

    double evals[3] = { 0.0, 0.0, 0.0 };
    double evecs[3][3] = { { 0.0, 0.0, 0.0 }, { 0.0, 0.0, 0.0 }, { 0.0, 0.0, 0.0 } };
    SymmetricEigen3(cov, evals, evecs);

    frame.eigenvalues[0] = static_cast<float>(evals[0]);
    frame.eigenvalues[1] = static_cast<float>(evals[1]);
    frame.eigenvalues[2] = static_cast<float>(evals[2]);

    frame.axis0 = { static_cast<float>(evecs[0][0]), static_cast<float>(evecs[1][0]), static_cast<float>(evecs[2][0]) };
    frame.axis1 = { static_cast<float>(evecs[0][1]), static_cast<float>(evecs[1][1]), static_cast<float>(evecs[2][1]) };
    frame.axis2 = { static_cast<float>(evecs[0][2]), static_cast<float>(evecs[1][2]), static_cast<float>(evecs[2][2]) };
    frame.valid = true;

    return frame;
}

// -----------------------------------------------------------------------------
// AxisFamily
// -----------------------------------------------------------------------------
AxisFamily::AxisFamily(std::uint32_t stepCount) noexcept
    : stepCount_(stepCount) {}

std::uint32_t AxisFamily::CandidateCount() const noexcept {
    return 3 * (stepCount_ + 1);
}

void AxisFamily::Generate(const FamilyContext& ctx, std::span<FamilyCandidate> out) const {
    const std::uint32_t total = CandidateCount();
    if (out.size() < total) return;

    const float dt = 1.0f / static_cast<float>(stepCount_);
    std::size_t idx = 0;

    for (int axis = 0; axis < 3; ++axis) {
        for (std::uint32_t step = 0; step <= stepCount_; ++step) {
            const float offset = static_cast<float>(step) * dt;
            out[idx].plane = SplitPlane::AxisAligned(axis, ctx.sceneBounds, offset);
            out[idx].params = { static_cast<float>(axis), offset, 0.0f, 0.0f };
            out[idx].degenerate = false;
            ++idx;
        }
    }
}

// -----------------------------------------------------------------------------
// ViewDepthFamily
// -----------------------------------------------------------------------------
ViewDepthFamily::ViewDepthFamily(std::uint32_t viewDepthSteps) noexcept
    : viewDepthSteps_(viewDepthSteps) {}

std::uint32_t ViewDepthFamily::CandidateCount() const noexcept {
    return viewDepthSteps_;
}

void ViewDepthFamily::Generate(const FamilyContext& ctx, std::span<FamilyCandidate> out) const {
    if (out.size() < viewDepthSteps_) return;
    if (viewDepthSteps_ == 0) return;

    const ViewDepthInterval interval = ComputeViewDepthInterval(ctx.camera, ctx.sceneBounds);
    if (interval.degenerate) {
        for (std::size_t k = 0; k < viewDepthSteps_; ++k) {
            out[k].plane = SplitPlane{};
            out[k].params = { 0.5f, 0.0f, 0.0f, 0.0f };
            out[k].degenerate = true;
        }
        return;
    }

    const ViewDepthBand band = ComputeViewDepthBand(interval, ctx.tris, ctx.minTriangleRatio);
    if (band.degenerate) {
        for (std::size_t k = 0; k < viewDepthSteps_; ++k) {
            out[k].plane = SplitPlane{};
            out[k].params = { 0.5f, 0.0f, 0.0f, 0.0f };
            out[k].degenerate = true;
        }
        return;
    }

    std::array<float, 64> stackSweep{};
    std::vector<float> heapSweep;
    std::span<float> sweepSpan;

    if (viewDepthSteps_ <= stackSweep.size()) {
        sweepSpan = std::span<float>(stackSweep.data(), viewDepthSteps_);
    } else {
        heapSweep.resize(viewDepthSteps_);
        sweepSpan = std::span<float>(heapSweep.data(), viewDepthSteps_);
    }

    const std::uint32_t written = BuildViewDepthSweep(sweepSpan, viewDepthSteps_, band);
    for (std::uint32_t k = 0; k < written; ++k) {
        const float tDepth = ClampViewDepthT(sweepSpan[k]);
        out[k].plane = BuildViewDepthSplit(interval, tDepth);
        const float dist = interval.DepthAt(tDepth);
        out[k].params = { tDepth, dist, 0.0f, 0.0f };
        out[k].degenerate = false;
    }
    for (std::uint32_t k = written; k < viewDepthSteps_; ++k) {
        out[k].plane = SplitPlane{};
        out[k].params = { 0.5f, 0.0f, 0.0f, 0.0f };
        out[k].degenerate = true;
    }
}

// -----------------------------------------------------------------------------
// SplitFamilyRegistry
// -----------------------------------------------------------------------------
bool SplitFamilyRegistry::Register(std::shared_ptr<ISplitFamily> family) {
    if (!family) return false;
    for (const auto& existing : families_) {
        if (existing->Id() == family->Id() || std::string_view(existing->Name()) == family->Name()) {
            return false;
        }
    }
    families_.push_back(std::move(family));
    return true;
}

const ISplitFamily* SplitFamilyRegistry::FindById(std::uint16_t id) const noexcept {
    for (const auto& fam : families_) {
        if (fam && fam->Id() == id) return fam.get();
    }
    return nullptr;
}

const ISplitFamily* SplitFamilyRegistry::FindByName(std::string_view name) const noexcept {
    for (const auto& fam : families_) {
        if (fam && std::string_view(fam->Name()) == name) return fam.get();
    }
    return nullptr;
}

SplitFamilyRegistry SplitFamilyRegistry::CreateDefault(std::uint32_t axisStepCount,
                                                       std::uint32_t viewDepthSteps) {
    SplitFamilyRegistry reg;
    reg.Register(std::make_shared<AxisFamily>(axisStepCount));
    if (viewDepthSteps > 0) {
        reg.Register(std::make_shared<ViewDepthFamily>(viewDepthSteps));
    }
    return reg;
}

} // namespace nosp::spatial
