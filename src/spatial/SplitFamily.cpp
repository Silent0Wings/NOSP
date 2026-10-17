#include "nosp/spatial/SplitFamily.hpp"
#include "nosp/spatial/SymmetricEigen3.hpp"
#include "nosp/camera/OrbitRig.hpp"
#include <limits>
#include "nosp/spatial/ViewAlignedSplitter.hpp"

#include <algorithm>
#include <cmath>

namespace nosp::spatial {
namespace {

using detail::SymmetricEigen3; // the shared solver (pca-frame-dedupe)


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

    std::size_t idx = 0;

    for (int axis = 0; axis < 3; ++axis) {
        for (std::uint32_t step = 0; step <= stepCount_; ++step) {
            // Divide, exactly as OptimalSliceEvaluator::GenerateCandidateGrid
            // does: the evaluator scores THESE planes but reports the grid's
            // offsets, so the two must be bit-identical. `step * (1/stepCount)`
            // differed by one float step on 35 of 153 offsets (found 2026-10-17
            // by E04's registry check).
            const float offset = (stepCount_ > 0)
                                     ? static_cast<float>(step) / static_cast<float>(stepCount_)
                                     : 0.5f;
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
ViewDepthFamily::ViewDepthFamily(std::uint32_t viewDepthSteps, ViewDepthRange range) noexcept
    : viewDepthSteps_(viewDepthSteps), range_(range) {}

std::shared_ptr<ISplitFamily> MakeSplitFamilyByName(std::string_view name) {
    if (name == "axis") return std::make_shared<AxisFamily>();
    if (name == "view_depth") return std::make_shared<ViewDepthFamily>(kDefaultViewDepthSteps);
    if (name == "camera_frame") return std::make_shared<CameraFrameFamily>();
    if (name == "free_oriented") return std::make_shared<FreeOrientedFamily>();
    if (name == "pca") return std::make_shared<PcaFamily>();
    return nullptr;
}

std::shared_ptr<ISplitFamily> MakeSplitFamilyById(std::uint16_t id) {
    switch (id) {
        case kFamilyIdAxis: return MakeSplitFamilyByName("axis");
        case kFamilyIdViewDepth: return MakeSplitFamilyByName("view_depth");
        case kFamilyIdCameraFrame: return MakeSplitFamilyByName("camera_frame");
        case kFamilyIdFreeOriented: return MakeSplitFamilyByName("free_oriented");
        case kFamilyIdPca: return MakeSplitFamilyByName("pca");
        default: return nullptr;
    }
}

std::string ViewDepthFamilyToken(const ViewDepthFamily& family) {
    if (family.Range() == ViewDepthRange::Band && family.ViewDepthSteps() == kDefaultViewDepthSteps) {
        return "view_depth";
    }
    return std::string("view_depth:") + (family.Range() == ViewDepthRange::Band ? "band" : "camera_to_far") +
           ":" + std::to_string(family.ViewDepthSteps());
}

std::shared_ptr<ViewDepthFamily> ViewDepthFamilyFromToken(std::string_view token) {
    if (token == "view_depth") return std::make_shared<ViewDepthFamily>(kDefaultViewDepthSteps);
    constexpr std::string_view prefix = "view_depth:";
    if (token.substr(0, prefix.size()) != prefix) return nullptr;
    const std::string_view rest = token.substr(prefix.size());
    const std::size_t colon = rest.find(':');
    if (colon == std::string_view::npos) return nullptr;
    const std::string_view range = rest.substr(0, colon);
    const std::string steps(rest.substr(colon + 1));
    ViewDepthRange r{};
    if (range == "band") r = ViewDepthRange::Band;
    else if (range == "camera_to_far") r = ViewDepthRange::CameraToFar;
    else return nullptr;
    if (steps.empty() || steps.find_first_not_of("0123456789") != std::string::npos || steps.size() > 4) return nullptr;
    const unsigned long n = std::stoul(steps);
    if (n < 1 || n > 1024) return nullptr;
    return std::make_shared<ViewDepthFamily>(std::uint32_t(n), r);
}

/// The family as the labels were collected: family 1's mode comes from the
/// provenance `split_families` token (view-depth-camera-to-object-slide).
std::shared_ptr<ISplitFamily> MakeSplitFamilyAsCollected(std::uint16_t id, std::string_view splitFamilies) {
    switch (id) {
        case kFamilyIdAxis: return std::make_shared<AxisFamily>();
        case kFamilyIdViewDepth: {
            std::size_t start = 0;
            while (start <= splitFamilies.size()) {
                const std::size_t comma = splitFamilies.find(',', start);
                const std::string_view tok = splitFamilies.substr(start, comma == std::string::npos ? std::string::npos
                                                                                                : comma - start);
                if (tok.rfind("view_depth:", 0) == 0) return ViewDepthFamilyFromToken(tok);
                if (comma == std::string::npos) break;
                start = comma + 1;
            }
            return std::make_shared<ViewDepthFamily>();
        }
        case kFamilyIdCameraFrame: return std::make_shared<CameraFrameFamily>();
        case kFamilyIdFreeOriented: return std::make_shared<FreeOrientedFamily>();
        case kFamilyIdPca: return std::make_shared<PcaFamily>();
        default: return nullptr;
    }
}

void ViewDepthFamily::GenerateCameraToFar(const FamilyContext& ctx, std::span<FamilyCandidate> out) const {
    const ViewDepthInterval interval = ComputeViewDepthInterval(ctx.camera, ctx.sceneBounds);
    const float dMin = kViewDepthSlideNearDistance;
    const float dMax = interval.zFar;
    if (interval.degenerate || !(dMax > dMin) || ctx.tris.empty()) {
        for (std::uint32_t k = 0; k < viewDepthSteps_; ++k) {
            out[k].plane = SplitPlane{};
            out[k].params = { 0.0f, 0.0f, 0.0f, 0.0f };
            out[k].degenerate = true;
        }
        return;
    }
    // One index buffer per view, reused by every station (datagen path, not a
    // per-frame path).
    std::vector<std::uint32_t> idx(ctx.tris.size());
    const float invTris = 1.0f / float(ctx.tris.size());
    for (std::uint32_t k = 0; k < viewDepthSteps_; ++k) {
        const float dist = (viewDepthSteps_ == 1)
                               ? 0.5f * (dMin + dMax)
                               : dMin + (dMax - dMin) * float(k) / float(viewDepthSteps_ - 1);
        const float tObject = interval.depthExtent > 0.0f ? (dist - interval.zNear) / interval.depthExtent : 0.0f;
        const SplitPlane plane = BuildViewDepthSplitAtDistance(interval, dist);
        for (std::uint32_t i = 0; i < idx.size(); ++i) idx[i] = i;
        std::uint32_t left = 0;
        MeshSplitter::ClassifyTriangles(plane, ctx.tris, idx, left);
        out[k].plane = plane;
        out[k].params = { dist, tObject, float(left) * invTris, 0.0f };
        out[k].degenerate = (left == 0 || left == ctx.tris.size());
    }
}

std::uint32_t ViewDepthFamily::CandidateCount() const noexcept {
    return viewDepthSteps_;
}

void ViewDepthFamily::Generate(const FamilyContext& ctx, std::span<FamilyCandidate> out) const {
    if (out.size() < viewDepthSteps_) return;
    if (viewDepthSteps_ == 0) return;
    if (range_ == ViewDepthRange::CameraToFar) {
        GenerateCameraToFar(ctx, out);
        return;
    }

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
// Families 2-4: shared generator
// -----------------------------------------------------------------------------
namespace {

constexpr float kFamilyTMin = 0.02f;
constexpr float kFamilyTMax = 0.98f;

Vector3 Normalized(const Vector3& v, bool& ok) noexcept {
    const double len = std::sqrt(double(v.x) * v.x + double(v.y) * v.y + double(v.z) * v.z);
    ok = len > 1e-12 && std::isfinite(len);
    if (!ok) return Vector3{ 0.0f, 0.0f, 0.0f };
    return Vector3{ float(v.x / len), float(v.y / len), float(v.z / len) };
}

Vector3 CrossV(const Vector3& a, const Vector3& b) noexcept {
    return Vector3{ a.y * b.z - a.z * b.y, a.z * b.x - a.x * b.z, a.x * b.y - a.y * b.x };
}

float DotV(const Vector3& a, const Vector3& b) noexcept {
    return a.x * b.x + a.y * b.y + a.z * b.z;
}

void MarkDegenerate(std::span<FamilyCandidate> out, std::size_t first, std::size_t count,
                    float normalIndex) noexcept {
    for (std::size_t k = 0; k < count; ++k) {
        out[first + k].plane = SplitPlane{};
        out[first + k].params = { normalIndex, 0.0f, 0.0f, 0.0f };
        out[first + k].degenerate = true;
    }
}

/// Sweep `offsetCount` planes along each normal over the centroid projection
/// range. Allocation-free: one pass over the triangles per normal.
/// Centroid projection range of `tris` along `n` (the exact loop Generate uses).
bool ProjectionRange(std::span<const Triangle> tris, const Vector3& n, double& lo, double& hi) noexcept {
    lo = std::numeric_limits<double>::infinity();
    hi = -std::numeric_limits<double>::infinity();
    for (const Triangle& t : tris) {
        const double cx = (double(t.v0.x) + t.v1.x + t.v2.x) / 3.0;
        const double cy = (double(t.v0.y) + t.v1.y + t.v2.y) / 3.0;
        const double cz = (double(t.v0.z) + t.v1.z + t.v2.z) / 3.0;
        const double p = cx * n.x + cy * n.y + cz * n.z;
        if (!std::isfinite(p)) continue;
        lo = std::min(lo, p);
        hi = std::max(hi, p);
    }
    return hi - lo > 1e-9;
}

/// The plane at fraction t of that range: d = lo + t (hi - lo), as Generate.
SplitPlane PlaneAtT(const Vector3& n, double lo, double hi, float t) noexcept {
    return SplitPlane::Oriented(n, float(lo + double(t) * (hi - lo)));
}

/// PlaneFromParams for the sweep families: params = {normal index, t, ...}.
bool SweepPlaneFromParams(std::span<const Triangle> tris, std::span<const Vector3> normals,
                          std::span<const float, 4> params, SplitPlane& out) noexcept {
    const float fi = params[0];
    if (!(fi >= 0.0f) || fi != std::floor(fi) || std::size_t(fi) >= normals.size()) return false;
    if (!std::isfinite(params[1])) return false;
    double lo = 0.0, hi = 0.0;
    const Vector3& n = normals[std::size_t(fi)];
    if (!ProjectionRange(tris, n, lo, hi)) return false;
    out = PlaneAtT(n, lo, hi, params[1]);
    return true;
}

void SweepNormals(std::span<const Triangle> tris, std::span<const Vector3> normals,
                  std::uint32_t offsetCount, float extra, std::span<FamilyCandidate> out) noexcept {
    for (std::size_t ni = 0; ni < normals.size(); ++ni) {
        const std::size_t first = ni * offsetCount;
        const Vector3& n = normals[ni];
        double lo = 0.0, hi = 0.0;
        if (!ProjectionRange(tris, n, lo, hi)) {
            MarkDegenerate(out, first, offsetCount, float(ni));
            continue;
        }
        for (std::uint32_t k = 0; k < offsetCount; ++k) {
            const float t = (offsetCount == 1)
                                ? 0.5f
                                : kFamilyTMin + (kFamilyTMax - kFamilyTMin) * float(k) / float(offsetCount - 1);
            out[first + k].plane = PlaneAtT(n, lo, hi, t);
            out[first + k].params = { float(ni), t, out[first + k].plane.d, extra };
            out[first + k].degenerate = false;
        }
    }
}

} // namespace

CameraBasis ComputeCameraBasis(const Camera3D& camera) noexcept {
    CameraBasis b;
    bool ok = false;
    const Vector3 forward = Normalized(Vector3{ camera.target.x - camera.position.x,
                                                camera.target.y - camera.position.y,
                                                camera.target.z - camera.position.z }, ok);
    if (!ok) return b; // position == target: no frame
    bool upOk = false;
    Vector3 right = Normalized(CrossV(forward, camera.up), upOk);
    if (!upOk || std::fabs(double(DotV(forward, camera.up))) >
                     camera::OrbitRig::kPoleThreshold *
                         std::sqrt(double(DotV(camera.up, camera.up)))) {
        // Up (nearly) parallel to forward: the R4 pole-safe alternate.
        const Vector3 offset{ camera.position.x - camera.target.x, camera.position.y - camera.target.y,
                              camera.position.z - camera.target.z };
        const Vector3 safeUp = camera::OrbitRig::PoleSafeUp(offset, true);
        right = Normalized(CrossV(forward, safeUp), upOk);
        if (!upOk) return b;
    }
    b.forward = forward;
    b.right = right;
    b.up = CrossV(right, forward);
    b.valid = true;
    return b;
}

std::vector<Vector3> IcosphereNormals(std::uint32_t level) {
    // Icosahedron (golden-ratio rectangles), then `level` midpoint subdivisions.
    const double phi = (1.0 + std::sqrt(5.0)) / 2.0;
    std::vector<std::array<double, 3>> v = {
        { -1, phi, 0 }, { 1, phi, 0 }, { -1, -phi, 0 }, { 1, -phi, 0 },
        { 0, -1, phi }, { 0, 1, phi }, { 0, -1, -phi }, { 0, 1, -phi },
        { phi, 0, -1 }, { phi, 0, 1 }, { -phi, 0, -1 }, { -phi, 0, 1 },
    };
    std::vector<std::array<int, 3>> f = {
        { 0, 11, 5 }, { 0, 5, 1 }, { 0, 1, 7 }, { 0, 7, 10 }, { 0, 10, 11 },
        { 1, 5, 9 }, { 5, 11, 4 }, { 11, 10, 2 }, { 10, 7, 6 }, { 7, 1, 8 },
        { 3, 9, 4 }, { 3, 4, 2 }, { 3, 2, 6 }, { 3, 6, 8 }, { 3, 8, 9 },
        { 4, 9, 5 }, { 2, 4, 11 }, { 6, 2, 10 }, { 8, 6, 7 }, { 9, 8, 1 },
    };
    auto norm = [](std::array<double, 3> p) {
        const double l = std::sqrt(p[0] * p[0] + p[1] * p[1] + p[2] * p[2]);
        return std::array<double, 3>{ p[0] / l, p[1] / l, p[2] / l };
    };
    for (auto& p : v) p = norm(p);
    for (std::uint32_t s = 0; s < level; ++s) {
        std::vector<std::array<int, 3>> nf;
        std::vector<std::pair<std::pair<int, int>, int>> mids;
        auto mid = [&](int a, int b) {
            const auto key = std::make_pair(std::min(a, b), std::max(a, b));
            for (const auto& m : mids) if (m.first == key) return m.second;
            const auto& pa = v[std::size_t(a)];
            const auto& pb = v[std::size_t(b)];
            v.push_back(norm({ (pa[0] + pb[0]) / 2, (pa[1] + pb[1]) / 2, (pa[2] + pb[2]) / 2 }));
            mids.push_back({ key, int(v.size()) - 1 });
            return int(v.size()) - 1;
        };
        for (const auto& t : f) {
            const int a = mid(t[0], t[1]), b = mid(t[1], t[2]), c = mid(t[2], t[0]);
            nf.push_back({ t[0], a, c });
            nf.push_back({ t[1], b, a });
            nf.push_back({ t[2], c, b });
            nf.push_back({ a, b, c });
        }
        f = std::move(nf);
    }
    // Sign-canonical, antipode-deduplicated, axis-augmented, sorted.
    std::vector<std::array<double, 3>> out;
    auto canon = [](std::array<double, 3> p) {
        for (int k = 0; k < 3; ++k) {
            if (std::fabs(p[std::size_t(k)]) > 1e-9) {
                if (p[std::size_t(k)] < 0) { p[0] = -p[0]; p[1] = -p[1]; p[2] = -p[2]; }
                break;
            }
        }
        return p;
    };
    auto addUnique = [&](std::array<double, 3> p) {
        p = canon(p);
        for (const auto& q : out) {
            if (std::fabs(q[0] - p[0]) < 1e-9 && std::fabs(q[1] - p[1]) < 1e-9 && std::fabs(q[2] - p[2]) < 1e-9) return;
        }
        out.push_back(p);
    };
    for (const auto& p : v) addUnique(p);
    addUnique({ 1, 0, 0 });
    addUnique({ 0, 1, 0 });
    addUnique({ 0, 0, 1 });
    std::sort(out.begin(), out.end());
    std::vector<Vector3> result;
    result.reserve(out.size());
    for (const auto& p : out) result.push_back(Vector3{ float(p[0]), float(p[1]), float(p[2]) });
    return result;
}

std::array<float, 4> NormalAngleDiagnostics(const Vector3& n, const CameraBasis& cam,
                                            const PcaFrame* pca) noexcept {
    auto ang = [&](const Vector3& a) {
        const double c = std::fabs(double(DotV(n, a)));
        return float(std::acos(std::min(1.0, c)) * 180.0 / 3.14159265358979323846);
    };
    std::array<float, 4> r{};
    r[0] = std::min({ ang({ 1, 0, 0 }), ang({ 0, 1, 0 }), ang({ 0, 0, 1 }) });
    r[1] = cam.valid ? ang(cam.forward) : 90.0f;
    r[2] = cam.valid ? std::min(ang(cam.right), ang(cam.up)) : 90.0f;
    r[3] = (pca != nullptr && pca->valid) ? std::min({ ang(pca->axis0), ang(pca->axis1), ang(pca->axis2) })
                                         : 90.0f;
    return r;
}

float PcaFrameStability(const PcaFrame& frame) noexcept {
    if (!frame.valid || !(frame.eigenvalues[0] > 0.0f)) return 0.0f;
    const float g = std::min(frame.eigenvalues[0] - frame.eigenvalues[1],
                             frame.eigenvalues[1] - frame.eigenvalues[2]);
    return std::max(0.0f, g / frame.eigenvalues[0]);
}

void CameraFrameFamily::Generate(const FamilyContext& ctx, std::span<FamilyCandidate> out) const {
    if (out.size() < CandidateCount()) return;
    const CameraBasis b = ComputeCameraBasis(ctx.camera);
    if (!b.valid) {
        for (std::uint32_t i = 0; i < 3; ++i) MarkDegenerate(out, i * offsetCount_, offsetCount_, float(i));
        return;
    }
    const std::array<Vector3, 3> normals{ b.right, b.up, b.forward };
    SweepNormals(ctx.tris, normals, offsetCount_, 0.0f, out);
}

FreeOrientedFamily::FreeOrientedFamily(std::uint32_t level, std::uint32_t offsetCount)
    : normals_(IcosphereNormals(level)), offsetCount_(offsetCount) {}

void FreeOrientedFamily::Generate(const FamilyContext& ctx, std::span<FamilyCandidate> out) const {
    if (out.size() < CandidateCount()) return;
    SweepNormals(ctx.tris, normals_, offsetCount_, 0.0f, out);
}

void PcaFamily::Generate(const FamilyContext& ctx, std::span<FamilyCandidate> out) const {
    if (out.size() < CandidateCount()) return;
    if (ctx.pca == nullptr || !ctx.pca->valid) {
        for (std::uint32_t i = 0; i < 3; ++i) MarkDegenerate(out, i * offsetCount_, offsetCount_, float(i));
        return;
    }
    const std::array<Vector3, 3> normals{ ctx.pca->axis0, ctx.pca->axis1, ctx.pca->axis2 };
    SweepNormals(ctx.tris, normals, offsetCount_, PcaFrameStability(*ctx.pca), out);
}

// -----------------------------------------------------------------------------
// PlaneFromParams (measured-prediction-evaluator): grid identity per family
// -----------------------------------------------------------------------------
bool AxisFamily::PlaneFromParams(const FamilyContext& ctx, std::span<const float, 4> params,
                                 SplitPlane& out) const {
    const float a = params[0];
    if (!(a == 0.0f || a == 1.0f || a == 2.0f) || !std::isfinite(params[1])) return false;
    out = SplitPlane::AxisAligned(int(a), ctx.sceneBounds, params[1]);
    return true;
}

bool ViewDepthFamily::PlaneFromParams(const FamilyContext& ctx, std::span<const float, 4> params,
                                      SplitPlane& out) const {
    if (!std::isfinite(params[0])) return false;
    const ViewDepthInterval interval = ComputeViewDepthInterval(ctx.camera, ctx.sceneBounds);
    if (interval.degenerate) return false;
    if (range_ == ViewDepthRange::CameraToFar) {
        // params[0] is the camera distance, unclamped (the camera-side zone is
        // one-sided and scored as such by the builder's guard).
        out = BuildViewDepthSplitAtDistance(interval, params[0]);
        return true;
    }
    out = BuildViewDepthSplit(interval, ClampViewDepthT(params[0]));
    return true;
}

bool CameraFrameFamily::PlaneFromParams(const FamilyContext& ctx, std::span<const float, 4> params,
                                        SplitPlane& out) const {
    const CameraBasis b = ComputeCameraBasis(ctx.camera);
    if (!b.valid) return false;
    const std::array<Vector3, 3> normals{ b.right, b.up, b.forward };
    return SweepPlaneFromParams(ctx.tris, normals, params, out);
}

bool FreeOrientedFamily::PlaneFromParams(const FamilyContext& ctx, std::span<const float, 4> params,
                                         SplitPlane& out) const {
    return SweepPlaneFromParams(ctx.tris, normals_, params, out);
}

bool PcaFamily::PlaneFromParams(const FamilyContext& ctx, std::span<const float, 4> params,
                                SplitPlane& out) const {
    if (ctx.pca == nullptr || !ctx.pca->valid) return false;
    const std::array<Vector3, 3> normals{ ctx.pca->axis0, ctx.pca->axis1, ctx.pca->axis2 };
    return SweepPlaneFromParams(ctx.tris, normals, params, out);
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
