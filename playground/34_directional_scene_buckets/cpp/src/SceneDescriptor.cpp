// Directional Scene Buckets (idea 34), Stage 1 Item 6: ComputeSceneDescriptor (35-dim v1).
#include "nosp/dsb/SceneDescriptor.hpp"

#include "nosp/spatial/SymmetricEigen3.hpp"

#include <algorithm>
#include <cmath>
#include <limits>

namespace nosp::dsb {
namespace {

constexpr std::uint32_t kHistBins = 8;
constexpr std::uint32_t kDepthBins = 4;
constexpr std::uint32_t kMaxCrossings = 64;   // per-probe-ray re-hit cap

// Slice offsets inside the 35-dim vector. Face slice: hist 0..7, hit 8, mean 9, std 10,
// depth-complexity 11..14, area ratio 15, facing share 16, reserved 17..21.
constexpr std::uint32_t kOffFace = kDescriptorGlobalDims;                          // 7
constexpr std::uint32_t kOffOneHot = kDescriptorGlobalDims + kDescriptorFaceDims;  // 29

float Comp(const Vector3& v, int a) { return a == 0 ? v.x : (a == 1 ? v.y : v.z); }
void SetComp(Vector3& v, int a, float s) { (a == 0 ? v.x : (a == 1 ? v.y : v.z)) = s; }

bool Finite(const Vector3& v) { return std::isfinite(v.x) && std::isfinite(v.y) && std::isfinite(v.z); }

} // namespace

bool ComputeSceneDescriptor(const DsbScene& scene, const spatial::FlatBVH& staticTree, std::uint8_t face,
                            SceneDescriptor& out, std::string& err) {
    out.fill(0.0f);
    if (face >= kFaceCount) { err = "ComputeSceneDescriptor: face id out of range"; return false; }
    if (scene.tris.empty()) { err = "ComputeSceneDescriptor: empty scene"; return false; }
    if (staticTree.nodes.empty()) { err = "ComputeSceneDescriptor: empty static tree"; return false; }

    // Bounds from the triangles themselves (does not trust scene.bounds).
    Vector3 lo{std::numeric_limits<float>::max(), std::numeric_limits<float>::max(), std::numeric_limits<float>::max()};
    Vector3 hi{-lo.x, -lo.y, -lo.z};
    for (const auto& t : scene.tris) {
        for (const Vector3* p : {&t.v0, &t.v1, &t.v2}) {
            if (!Finite(*p)) { err = "ComputeSceneDescriptor: non-finite vertex"; return false; }
            lo.x = std::min(lo.x, p->x); lo.y = std::min(lo.y, p->y); lo.z = std::min(lo.z, p->z);
            hi.x = std::max(hi.x, p->x); hi.y = std::max(hi.y, p->y); hi.z = std::max(hi.z, p->z);
        }
    }
    const double ext[3] = {double(hi.x) - lo.x, double(hi.y) - lo.y, double(hi.z) - lo.z};
    const double maxExt = std::max({ext[0], ext[1], ext[2]});
    if (!(maxExt > 0.0)) { err = "ComputeSceneDescriptor: degenerate (zero-extent) scene"; return false; }

    const std::size_t nTris = scene.tris.size();
    const int axis = face / 2;
    const double sgn = (face % 2 == 0) ? 1.0 : -1.0;

    // ---- global 7 ----
    out[0] = static_cast<float>(std::log10(static_cast<double>(nTris)));
    out[1] = static_cast<float>(std::log10(static_cast<double>(std::max<std::size_t>(1, scene.instanceBounds.size()))));
    for (int a = 0; a < 3; ++a) out[2 + a] = static_cast<float>(ext[a] / maxExt);

    double mean[3] = {0, 0, 0};
    for (const auto& t : scene.tris) {
        mean[0] += (double(t.v0.x) + t.v1.x + t.v2.x) / 3.0;
        mean[1] += (double(t.v0.y) + t.v1.y + t.v2.y) / 3.0;
        mean[2] += (double(t.v0.z) + t.v1.z + t.v2.z) / 3.0;
    }
    for (double& m : mean) m /= static_cast<double>(nTris);
    double cov[3][3] = {};
    const double span = std::max(ext[axis], 1e-6 * maxExt);
    const double maxProj = sgn > 0 ? double(Comp(hi, axis)) : -double(Comp(lo, axis));   // camera-side plane
    float hist[kHistBins] = {};
    std::size_t facing = 0;
    for (const auto& t : scene.tris) {
        const double c[3] = {(double(t.v0.x) + t.v1.x + t.v2.x) / 3.0, (double(t.v0.y) + t.v1.y + t.v2.y) / 3.0,
                             (double(t.v0.z) + t.v1.z + t.v2.z) / 3.0};
        const double d[3] = {c[0] - mean[0], c[1] - mean[1], c[2] - mean[2]};
        for (int r = 0; r < 3; ++r) for (int s = 0; s < 3; ++s) cov[r][s] += d[r] * d[s];
        // bin 0 = nearest the camera side of the face
        const double u = std::clamp((maxProj - sgn * c[axis]) / span, 0.0, 1.0);
        hist[std::min<std::uint32_t>(kHistBins - 1, static_cast<std::uint32_t>(u * kHistBins))] += 1.0f;
        // geometric normal . faceAxis > 0
        const double e1[3] = {double(t.v1.x) - t.v0.x, double(t.v1.y) - t.v0.y, double(t.v1.z) - t.v0.z};
        const double e2[3] = {double(t.v2.x) - t.v0.x, double(t.v2.y) - t.v0.y, double(t.v2.z) - t.v0.z};
        const double n[3] = {e1[1] * e2[2] - e1[2] * e2[1], e1[2] * e2[0] - e1[0] * e2[2], e1[0] * e2[1] - e1[1] * e2[0]};
        const double len = std::sqrt(n[0] * n[0] + n[1] * n[1] + n[2] * n[2]);
        if (len > 0.0 && sgn * n[axis] / len > 1e-6) ++facing;
    }
    for (int r = 0; r < 3; ++r) for (int s = 0; s < 3; ++s) cov[r][s] /= static_cast<double>(nTris);
    double ev[3], evec[3][3];
    spatial::detail::SymmetricEigen3(cov, ev, evec);   // descending
    out[5] = ev[0] > 0.0 ? static_cast<float>(std::max(0.0, ev[1]) / ev[0]) : 0.0f;
    out[6] = ev[0] > 0.0 ? static_cast<float>(std::max(0.0, ev[2]) / ev[0]) : 0.0f;

    // ---- per face 22 ----
    for (std::uint32_t b = 0; b < kHistBins; ++b) out[kOffFace + b] = hist[b] / static_cast<float>(nTris);

    // 16x16 parallel probe along -faceAxis; rays start on the camera-side plane, offset outward.
    const int ua = (axis + 1) % 3, va = (axis + 2) % 3;
    const double off = 0.01 * maxExt;
    const double eps = 1e-5 * maxExt;
    Vector3 dir{0, 0, 0};
    SetComp(dir, axis, static_cast<float>(-sgn));
    const double startA = sgn > 0 ? double(Comp(hi, axis)) + off : double(Comp(lo, axis)) - off;
    constexpr std::uint32_t G = kDescriptorProbeGrid;
    double sumD = 0, sumD2 = 0;
    std::uint32_t hits = 0;
    std::uint32_t dbin[kDepthBins] = {};
    for (std::uint32_t i = 0; i < G; ++i) {
        for (std::uint32_t j = 0; j < G; ++j) {
            Vector3 o{0, 0, 0};
            SetComp(o, ua, static_cast<float>(double(Comp(lo, ua)) + ext[ua] * (i + 0.5) / G));
            SetComp(o, va, static_cast<float>(double(Comp(lo, va)) + ext[va] * (j + 0.5) / G));
            SetComp(o, axis, static_cast<float>(startA));
            Ray ray{o, dir};
            double travelled = 0.0;
            std::uint32_t crossings = 0;
            double firstDepth = 0.0;
            while (crossings < kMaxCrossings) {
                const spatial::RayHit h = spatial::TraverseRay<false>(staticTree, scene.tris, ray, nullptr);
                if (!(h.t >= 0.0f)) break;
                if (crossings == 0) firstDepth = travelled + h.t;
                ++crossings;
                travelled += double(h.t) + eps;
                SetComp(ray.position, axis, static_cast<float>(startA - sgn * travelled));
            }
            if (crossings > 0) {
                const double dn = std::clamp((firstDepth - off) / span, 0.0, 1.0);
                ++hits; sumD += dn; sumD2 += dn * dn;
            }
            // bins: 0 crossings | 1-2 | 3-4 | >=5
            ++dbin[crossings == 0 ? 0u : (crossings <= 2 ? 1u : (crossings <= 4 ? 2u : 3u))];
        }
    }
    const double nRays = double(G) * G;
    out[kOffFace + 8] = static_cast<float>(hits / nRays);
    if (hits > 0) {
        const double m = sumD / hits;
        out[kOffFace + 9] = static_cast<float>(m);
        out[kOffFace + 10] = static_cast<float>(std::sqrt(std::max(0.0, sumD2 / hits - m * m)));
    }
    for (std::uint32_t b = 0; b < kDepthBins; ++b) out[kOffFace + 11 + b] = static_cast<float>(dbin[b] / nRays);

    // projected AABB area of this face / largest of the three projected areas
    const double areas[3] = {ext[1] * ext[2], ext[0] * ext[2], ext[0] * ext[1]};
    const double maxArea = std::max({areas[0], areas[1], areas[2]});
    out[kOffFace + 15] = maxArea > 0.0 ? static_cast<float>(areas[axis] / maxArea) : 0.0f;
    out[kOffFace + 16] = static_cast<float>(double(facing) / static_cast<double>(nTris));
    // kOffFace + 17 .. +21 reserved = 0

    out[kOffOneHot + face] = 1.0f;

    for (float v : out) {
        if (!std::isfinite(v)) { err = "ComputeSceneDescriptor: non-finite descriptor value"; return false; }
    }
    return true;
}

} // namespace nosp::dsb
