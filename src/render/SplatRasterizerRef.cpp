// Headless CPU reference rasterizer for Gaussian splats (declared in
// include/nosp/render/SplatRasterizerRef.hpp; plan
// .ignore/implementation/plan_gaussian_splat_view_culling.md Stage 1 Item 2,
// Stage 2 Items 2-4).
//
// ZERO ALLOCATION IN Render(). Init() sizes every buffer; Render() writes by
// index and records the valid lengths in splatCount_ / survivorCount_.
//
// The sort is an LSD radix sort (8 passes of 8 bits) over the 64-bit keys,
// ping-ponging between keys_/keySlot_ and sortScratch_/slotScratch_. A pass
// whose digit is identical for every key is skipped.

#include "nosp/render/SplatRasterizerRef.hpp"

#include "nosp/render/FrustumExtractor.hpp"

#include <algorithm>
#include <array>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <cstring>
#include <limits>
#include <span>
#include <utility>
#include <vector>

namespace nosp::render {
namespace {

constexpr double kPiD = 3.14159265358979323846;
constexpr std::size_t kRadixPasses = 8;
constexpr std::size_t kRadixBuckets = 256;
/// ln(1/255) rounded down: below this power, exp(power) < 1/255 for opacity <= 1.
constexpr float kSkipPower = -5.6f;

struct DVec {
    double x = 0.0, y = 0.0, z = 0.0;
};

[[nodiscard]] DVec ToDVec(Vector3 v) noexcept {
    return DVec{ v.x, v.y, v.z };
}

[[nodiscard]] DVec DSub(DVec a, DVec b) noexcept {
    return DVec{ a.x - b.x, a.y - b.y, a.z - b.z };
}

[[nodiscard]] double DDot(DVec a, DVec b) noexcept {
    return a.x * b.x + a.y * b.y + a.z * b.z;
}

[[nodiscard]] DVec DCross(DVec a, DVec b) noexcept {
    return DVec{ a.y * b.z - a.z * b.y, a.z * b.x - a.x * b.z, a.x * b.y - a.y * b.x };
}

[[nodiscard]] DVec DUnit(DVec a) noexcept {
    const double inv = 1.0 / std::sqrt(DDot(a, a));
    return DVec{ a.x * inv, a.y * inv, a.z * inv };
}

/// View basis of the header's CONVENTIONS block, in double.
struct ViewBasis {
    DVec pos{}, r{}, u{}, f{};
};

[[nodiscard]] ViewBasis MakeViewBasis(const Camera3D& cam) noexcept {
    ViewBasis b;
    b.pos = ToDVec(cam.position);
    b.f = DUnit(DSub(ToDVec(cam.target), b.pos));
    b.r = DUnit(DCross(b.f, ToDVec(cam.up)));
    b.u = DCross(b.r, b.f);
    return b;
}

/// EWA projection of one splat (header CONVENTIONS, Stage 2 Item 2).
struct Projection {
    double u = 0.0, v = 0.0;          // screen centre, pixels
    double a = 0.0, b = 0.0, c = 0.0; // Sigma' (2x2), low-pass included
    double det = 0.0;
    double radius = 0.0;              // ceil(3 sqrt(lambda_max)), pixels
    double depth = 0.0;               // view z of the mean
    bool finite = false;              // z > 0 and every output finite
};

[[nodiscard]] Projection ProjectSplat(const SplatCloud& cloud, std::size_t i, const ViewBasis& vb,
                                      double fy, double halfW, double halfH) noexcept {
    Projection out;
    const DVec p = DSub(ToDVec(cloud.mean[i]), vb.pos);
    const double x = DDot(p, vb.r);
    const double y = DDot(p, vb.u);
    const double z = DDot(p, vb.f);
    const double fx = fy; // square pixels
    const double iz = 1.0 / z;
    out.depth = z;
    out.u = halfW + fx * x * iz;
    out.v = halfH - fy * y * iz;

    // J (2x3): Jacobian of (x, y, z) -> (u, v) at the mean.
    const double J[2][3] = { { fx * iz, 0.0, -fx * x * iz * iz },
                             { 0.0, -fy * iz, fy * y * iz * iz } };
    // W (3x3) rows (r, u, f).
    const double W[3][3] = { { vb.r.x, vb.r.y, vb.r.z },
                             { vb.u.x, vb.u.y, vb.u.z },
                             { vb.f.x, vb.f.y, vb.f.z } };
    double G[2][3] = {}; // G = J W
    for (int k = 0; k < 2; ++k) {
        for (int col = 0; col < 3; ++col) {
            for (int m = 0; m < 3; ++m) {
                G[k][col] += J[k][m] * W[m][col];
            }
        }
    }

    const std::array<float, 9> sig = SplatCovariance(cloud, i); // row-major, double-cast below
    double T[2][3] = {};                                        // T = G Sigma
    for (int k = 0; k < 2; ++k) {
        for (int col = 0; col < 3; ++col) {
            for (int m = 0; m < 3; ++m) {
                T[k][col] += G[k][m] * static_cast<double>(sig[static_cast<std::size_t>(m * 3 + col)]);
            }
        }
    }
    double S[2][2] = {}; // S = G Sigma G^T
    for (int k = 0; k < 2; ++k) {
        for (int l = 0; l < 2; ++l) {
            for (int col = 0; col < 3; ++col) {
                S[k][l] += T[k][col] * G[l][col];
            }
        }
    }

    const double lowPass = static_cast<double>(kSplatLowPass);
    out.a = S[0][0] + lowPass;
    out.b = S[0][1];
    out.c = S[1][1] + lowPass;
    out.det = out.a * out.c - out.b * out.b;
    const double mid = 0.5 * (out.a + out.c);
    const double lambda1 = mid + std::sqrt(std::max(0.1, mid * mid - out.det));
    out.radius = std::ceil(static_cast<double>(kSplatSigmaExtent) * std::sqrt(lambda1));

    out.finite = z > 0.0 && std::isfinite(out.u) && std::isfinite(out.v) &&
                 std::isfinite(out.a) && std::isfinite(out.b) && std::isfinite(out.c) &&
                 std::isfinite(out.det) && std::isfinite(out.radius);
    return out;
}

/// Pixel-space intrinsics shared by Render and detail::ProjectSplatCov2D.
/// fy = (H/2) / tan(fovy/2) with fx = fy (square pixels).
struct ViewIntrinsics {
    double fy = 0.0, halfW = 0.0, halfH = 0.0;
};

[[nodiscard]] ViewIntrinsics MakeIntrinsics(const SplatView& view) noexcept {
    ViewIntrinsics k;
    k.halfW = 0.5 * static_cast<double>(view.width);
    k.halfH = 0.5 * static_cast<double>(view.height);
    const double fovRad = static_cast<double>(view.cam.fovy) * kPiD / 180.0;
    k.fy = k.halfH / std::tan(0.5 * fovRad);
    return k;
}

/// Order-preserving uint32 image of a float: positive floats get the sign bit
/// set, negative floats are complemented, so unsigned order equals float order.
[[nodiscard]] std::uint32_t OrderedDepthBits(float depth) noexcept {
    std::uint32_t bits = 0;
    std::memcpy(&bits, &depth, sizeof bits);
    return (bits & 0x80000000u) != 0u ? ~bits : (bits | 0x80000000u);
}

/// floor(coord / cellSize) clamped to [0, count - 1]. Caller guarantees finite coord.
[[nodiscard]] int ClampCell(double coord, double cellSize, int count) noexcept {
    const double cell = std::floor(coord / cellSize);
    return static_cast<int>(std::clamp(cell, 0.0, static_cast<double>(count - 1)));
}

} // namespace

// ---------------------------------------------------------------------------
// DepthCutoff
// ---------------------------------------------------------------------------

DepthCutoff DepthCutoff::MakeScalar(float z) noexcept {
    DepthCutoff c;
    c.kind = Kind::Scalar;
    c.scalar = z;
    return c;
}

DepthCutoff DepthCutoff::MakeGridUniform(float z) noexcept {
    DepthCutoff c;
    c.kind = Kind::Grid8x8;
    c.grid.fill(z);
    return c;
}

// ---------------------------------------------------------------------------
// SplatRasterizerRef
// ---------------------------------------------------------------------------

void SplatRasterizerRef::Init(std::size_t maxSplats, int maxW, int maxH, std::size_t maxTileKeys) {
    maxSplats_ = maxSplats;
    maxTileKeys_ = maxTileKeys;
    maxW_ = std::max(0, maxW);
    maxH_ = std::max(0, maxH);

    const std::size_t maxPixels = static_cast<std::size_t>(maxW_) * static_cast<std::size_t>(maxH_);
    const std::size_t maxTilesX = static_cast<std::size_t>((maxW_ + kSplatTileSize - 1) / kSplatTileSize);
    const std::size_t maxTilesY = static_cast<std::size_t>((maxH_ + kSplatTileSize - 1) / kSplatTileSize);

    image_.assign(maxPixels * 3, 0.0f);
    transmittance_.assign(maxPixels, 1.0f);
    maxContribution_.assign(maxSplats, 0.0f);
    survivors_.assign(maxSplats, 0u);
    survivorZNear_.assign(maxSplats, 0.0f);
    projId_.assign(maxSplats, 0u);
    projU_.assign(maxSplats, 0.0f);
    projV_.assign(maxSplats, 0.0f);
    projConic_.assign(maxSplats * 3, 0.0f);
    projDepth_.assign(maxSplats, 0.0f);
    keys_.assign(maxTileKeys, 0u);
    keySlot_.assign(maxTileKeys, 0u);
    sortScratch_.assign(maxTileKeys, 0u);
    slotScratch_.assign(maxTileKeys, 0u);
    tileRange_.assign(2 * maxTilesX * maxTilesY, 0u);

    width_ = 0;
    height_ = 0;
}

bool SplatRasterizerRef::Render(const SplatCloud& cloud, const SplatView& view,
                                const DepthCutoff& cutoff, SplatRenderCounters& out) {
    out = SplatRenderCounters{};
    const std::size_t n = cloud.Size();
    out.splatsInput = static_cast<std::uint32_t>(n);

    const int w = view.width;
    const int h = view.height;
    width_ = 0;
    height_ = 0;
    splatCount_ = 0;
    survivorCount_ = 0;
    if (n > maxSplats_ || w <= 0 || h <= 0 || w > maxW_ || h > maxH_) {
        return false;
    }

    const spatial::Frustum fr = MakeFrustumFromCamera(
        view.cam, static_cast<float>(w) / static_cast<float>(h), view.nearDist, view.farDist);
    if (IsDegenerateFrustum(fr)) {
        return false;
    }

    width_ = w;
    height_ = h;
    const std::size_t pixels = static_cast<std::size_t>(w) * static_cast<std::size_t>(h);
    std::fill_n(image_.begin(), pixels * 3, 0.0f);
    std::fill_n(transmittance_.begin(), pixels, 1.0f);
    std::fill_n(maxContribution_.begin(), n, 0.0f);
    splatCount_ = n;

    const ViewBasis vb = MakeViewBasis(view.cam);
    const Vector3 camPos = view.cam.position;
    const Vector3 camFwd{ static_cast<float>(vb.f.x), static_cast<float>(vb.f.y),
                          static_cast<float>(vb.f.z) };

    // Frustum stage (Stage 2 Item 2): 3-sigma AABB against the shared planes,
    // then the near rejection on the mean's view depth.
    std::size_t nSurv = 0;
    for (std::size_t i = 0; i < n; ++i) {
        if (!fr.Intersects(SplatAabb(cloud, i))) {
            continue;
        }
        const double z = DDot(DSub(ToDVec(cloud.mean[i]), vb.pos), vb.f);
        if (!(z >= static_cast<double>(view.nearDist))) {
            continue;
        }
        survivors_[nSurv] = static_cast<std::uint32_t>(i);
        survivorZNear_[nSurv] = SplatViewZNear(cloud, i, camPos, camFwd);
        ++nSurv;
    }
    survivorCount_ = nSurv;
    out.splatsAfterFrustum = static_cast<std::uint32_t>(nSurv);

    // Projection, cutoff and tile keys (Stage 2 Items 2-4).
    const int tilesX = (w + kSplatTileSize - 1) / kSplatTileSize;
    const int tilesY = (h + kSplatTileSize - 1) / kSplatTileSize;
    const std::size_t tileCount = static_cast<std::size_t>(tilesX) * static_cast<std::size_t>(tilesY);
    std::fill_n(tileRange_.begin(), 2 * tileCount, 0u);

    const ViewIntrinsics K = MakeIntrinsics(view);
    const double halfW = K.halfW;
    const double halfH = K.halfH;
    const double fy = K.fy;
    const double cellW = static_cast<double>(w) / static_cast<double>(kSplatGridDim);
    const double cellH = static_cast<double>(h) / static_cast<double>(kSplatGridDim);

    std::size_t nSlots = 0;
    std::size_t numKeys = 0;
    std::uint32_t nCut = 0;
    for (std::size_t s = 0; s < nSurv; ++s) {
        const std::size_t i = survivors_[s];
        const float zNear = survivorZNear_[s];

        if (cutoff.kind == DepthCutoff::Kind::Scalar && zNear > cutoff.scalar) {
            continue; // dropped before projection
        }
        const Projection pr = ProjectSplat(cloud, i, vb, fy, halfW, halfH);
        if (!pr.finite) {
            continue;
        }
        if (cutoff.kind == DepthCutoff::Kind::Grid8x8) {
            // Cells covered by the 3-sigma rectangle, clamped to the grid.
            const int cx0 = ClampCell(pr.u - pr.radius, cellW, kSplatGridDim);
            const int cx1 = ClampCell(pr.u + pr.radius, cellW, kSplatGridDim);
            const int cy0 = ClampCell(pr.v - pr.radius, cellH, kSplatGridDim);
            const int cy1 = ClampCell(pr.v + pr.radius, cellH, kSplatGridDim);
            float maxCut = -std::numeric_limits<float>::infinity();
            for (int cy = cy0; cy <= cy1; ++cy) {
                for (int cx = cx0; cx <= cx1; ++cx) {
                    maxCut = std::max(maxCut, cutoff.grid[static_cast<std::size_t>(cy * kSplatGridDim + cx)]);
                }
            }
            if (zNear > maxCut) {
                continue;
            }
        }
        // Counted here: passed the depth cutoff. Splats below are not emitted
        // when det <= 0 or when their rectangle misses the image.
        ++nCut;
        if (pr.det <= 0.0) {
            continue;
        }
        if (pr.u + pr.radius < 0.0 || pr.u - pr.radius >= static_cast<double>(w) ||
            pr.v + pr.radius < 0.0 || pr.v - pr.radius >= static_cast<double>(h)) {
            continue;
        }

        const double tile = static_cast<double>(kSplatTileSize);
        const int x0 = ClampCell(pr.u - pr.radius, tile, tilesX);
        const int x1 = ClampCell(pr.u + pr.radius, tile, tilesX);
        const int y0 = ClampCell(pr.v - pr.radius, tile, tilesY);
        const int y1 = ClampCell(pr.v + pr.radius, tile, tilesY);
        const std::size_t area = static_cast<std::size_t>(x1 - x0 + 1) * static_cast<std::size_t>(y1 - y0 + 1);
        if (area > maxTileKeys_ - numKeys) {
            // Overflow: error, never a resize. Clear the image and report.
            std::fill_n(image_.begin(), pixels * 3, 0.0f);
            out.splatsAfterCutoff = nCut;
            out.tileKeys = numKeys;
            return false;
        }

        const std::size_t slot = nSlots++;
        projId_[slot] = static_cast<std::uint32_t>(i);
        projU_[slot] = static_cast<float>(pr.u);
        projV_[slot] = static_cast<float>(pr.v);
        projConic_[slot * 3 + 0] = static_cast<float>(pr.c / pr.det);
        projConic_[slot * 3 + 1] = static_cast<float>(-pr.b / pr.det);
        projConic_[slot * 3 + 2] = static_cast<float>(pr.a / pr.det);
        projDepth_[slot] = static_cast<float>(pr.depth);

        const std::uint64_t depthBits = OrderedDepthBits(projDepth_[slot]);
        for (int ty = y0; ty <= y1; ++ty) {
            for (int tx = x0; tx <= x1; ++tx) {
                const std::uint64_t tileId = static_cast<std::uint64_t>(ty * tilesX + tx);
                keys_[numKeys] = (tileId << 32) | depthBits;
                keySlot_[numKeys] = static_cast<std::uint32_t>(slot);
                ++numKeys;
            }
        }
    }
    out.splatsAfterCutoff = nCut;
    out.tileKeys = static_cast<std::uint64_t>(numKeys);

    // Sort by (tile, depth). LSD radix, 8 passes of 8 bits, ping-pong buffers.
    std::uint64_t* srcKeys = keys_.data();
    std::uint32_t* srcSlot = keySlot_.data();
    std::uint64_t* dstKeys = sortScratch_.data();
    std::uint32_t* dstSlot = slotScratch_.data();
    if (numKeys > 1) {
        for (std::size_t pass = 0; pass < kRadixPasses; ++pass) {
            const unsigned shift = static_cast<unsigned>(8 * pass);
            std::size_t count[kRadixBuckets] = {};
            for (std::size_t k = 0; k < numKeys; ++k) {
                ++count[(srcKeys[k] >> shift) & 0xFFu];
            }
            if (count[(srcKeys[0] >> shift) & 0xFFu] == numKeys) {
                continue; // every key has the same digit: nothing to move
            }
            std::size_t offset[kRadixBuckets] = {};
            std::size_t running = 0;
            for (std::size_t d = 0; d < kRadixBuckets; ++d) {
                offset[d] = running;
                running += count[d];
            }
            for (std::size_t k = 0; k < numKeys; ++k) {
                const std::size_t d = (srcKeys[k] >> shift) & 0xFFu;
                const std::size_t dst = offset[d]++;
                dstKeys[dst] = srcKeys[k];
                dstSlot[dst] = srcSlot[k];
            }
            std::swap(srcKeys, dstKeys);
            std::swap(srcSlot, dstSlot);
        }
    }

    // Tile ranges over the sorted keys.
    for (std::size_t k = 0; k < numKeys;) {
        const std::size_t tile = static_cast<std::size_t>(srcKeys[k] >> 32);
        const std::size_t begin = k;
        while (k < numKeys && static_cast<std::size_t>(srcKeys[k] >> 32) == tile) {
            ++k;
        }
        tileRange_[2 * tile] = static_cast<std::uint32_t>(begin);
        tileRange_[2 * tile + 1] = static_cast<std::uint32_t>(k);
    }

    // Front-to-back compositing per pixel, walking its tile's keys.
    std::uint64_t blendOps = 0;
    std::uint32_t saturated = 0;
    for (int ty = 0; ty < tilesY; ++ty) {
        for (int tx = 0; tx < tilesX; ++tx) {
            const std::size_t tile = static_cast<std::size_t>(ty * tilesX + tx);
            const std::uint32_t begin = tileRange_[2 * tile];
            const std::uint32_t end = tileRange_[2 * tile + 1];
            if (begin == end) {
                continue;
            }
            const int px0 = tx * kSplatTileSize;
            const int px1 = std::min(w, px0 + kSplatTileSize);
            const int py0 = ty * kSplatTileSize;
            const int py1 = std::min(h, py0 + kSplatTileSize);
            for (int py = py0; py < py1; ++py) {
                for (int px = px0; px < px1; ++px) {
                    const float sx = static_cast<float>(px) + 0.5f;
                    const float sy = static_cast<float>(py) + 0.5f;
                    float T = 1.0f;
                    float cr = 0.0f, cg = 0.0f, cb = 0.0f;
                    for (std::uint32_t k = begin; k < end; ++k) {
                        const std::uint32_t slot = srcSlot[k];
                        const float dx = sx - projU_[slot];
                        const float dy = sy - projV_[slot];
                        const float* conic = &projConic_[static_cast<std::size_t>(slot) * 3];
                        const float power = -0.5f * (conic[0] * dx * dx + 2.0f * conic[1] * dx * dy +
                                                     conic[2] * dy * dy);
                        if (power > 0.0f || power < kSkipPower) {
                            // kSkipPower: exp(power) < 1/255 already, and opacity <= 1,
                            // so the alpha test below would skip it too. This avoids exp().
                            continue;
                        }
                        const std::uint32_t id = projId_[slot];
                        const float alpha = std::min(kSplatMaxAlpha, cloud.opacity[id] * std::exp(power));
                        if (alpha < kSplatMinAlpha) {
                            continue;
                        }
                        ++blendOps;
                        const float contribution = alpha * T;
                        const Vector3& c = cloud.rgb[id];
                        cr += c.x * contribution;
                        cg += c.y * contribution;
                        cb += c.z * contribution;
                        if (contribution > maxContribution_[id]) {
                            maxContribution_[id] = contribution;
                        }
                        T *= (1.0f - alpha);
                        if (T < kSplatSaturationT) {
                            ++saturated; // counted once per pixel: the loop breaks here
                            break;
                        }
                    }
                    const std::size_t pix = static_cast<std::size_t>(py) * static_cast<std::size_t>(w) +
                                            static_cast<std::size_t>(px);
                    image_[pix * 3 + 0] = cr;
                    image_[pix * 3 + 1] = cg;
                    image_[pix * 3 + 2] = cb;
                    transmittance_[pix] = T;
                }
            }
        }
    }

    out.blendOps = blendOps;
    out.pixelsSaturated = saturated;
    return true;
}

std::span<const float> SplatRasterizerRef::Image() const noexcept {
    return { image_.data(), static_cast<std::size_t>(width_) * static_cast<std::size_t>(height_) * 3 };
}

std::span<const float> SplatRasterizerRef::MaxContribution() const noexcept {
    return { maxContribution_.data(), splatCount_ };
}

std::span<const std::uint32_t> SplatRasterizerRef::FrustumSurvivors() const noexcept {
    return { survivors_.data(), survivorCount_ };
}

std::span<const float> SplatRasterizerRef::SurvivorZNear() const noexcept {
    return { survivorZNear_.data(), survivorCount_ };
}

// ---------------------------------------------------------------------------
// detail::ProjectSplatCov2D (projection-convention test entry point)
// ---------------------------------------------------------------------------

namespace detail {

bool ProjectSplatCov2D(const SplatCloud& cloud, std::size_t i, const SplatView& view,
                       float& u, float& v, float& a, float& b, float& c) noexcept {
    const ViewBasis vb = MakeViewBasis(view.cam);
    const ViewIntrinsics k = MakeIntrinsics(view);
    const Projection pr = ProjectSplat(cloud, i, vb, k.fy, k.halfW, k.halfH);
    if (!(pr.depth > 0.0)) {
        return false;
    }
    u = static_cast<float>(pr.u);
    v = static_cast<float>(pr.v);
    a = static_cast<float>(pr.a);
    b = static_cast<float>(pr.b);
    c = static_cast<float>(pr.c);
    return true;
}

} // namespace detail

// ---------------------------------------------------------------------------
// Psnr
// ---------------------------------------------------------------------------

double Psnr(std::span<const float> a, std::span<const float> b) noexcept {
    if (a.size() != b.size() || a.empty()) {
        return std::numeric_limits<double>::quiet_NaN();
    }
    double sum = 0.0;
    for (std::size_t i = 0; i < a.size(); ++i) {
        const double d = static_cast<double>(a[i]) - static_cast<double>(b[i]);
        sum += d * d;
    }
    const double mse = sum / static_cast<double>(a.size());
    if (mse == 0.0) {
        return std::numeric_limits<double>::infinity();
    }
    return 10.0 * std::log10(1.0 / mse);
}

} // namespace nosp::render
