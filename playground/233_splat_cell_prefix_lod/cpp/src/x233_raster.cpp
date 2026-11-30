// Idea 230: timed copy of nosp::render::SplatRasterizerRef::Render (see x233_raster.hpp). Copy of idea 219's
// x219_raster.cpp in namespace x233, extended with cell skipping, a per-view stop level and the untimed ladder pass.
// Idea 219's file is not edited.
// The blend arithmetic below is idea 219's (and the engine's), expression for expression, so with the same stop level
// the image and the counters match exactly. Differences from idea 219: no depth cut (so no near depth per splat), the
// frustum loop can skip whole cells, and the decision (stop level and cell mask) comes from x233::Decide inside the
// timed frame.
// Idea 233 changes against idea 230's copy: PrepareAndSort takes a prefix share (cells cut to their first share); the
// Knobs arm of RenderFrame reads a per-region stop level and cap per tile from the view's knob row (the per-key loop is
// the same code for every arm, reading a per-tile stop and a per-tile end); RenderKnobTruth is the new untimed truth
// pass. The blend of RenderFrame and RenderLadder is unchanged.

#include "x233_raster.hpp"

#include "nosp/render/FrustumExtractor.hpp"

#include <algorithm>
#include <array>
#include <chrono>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <cstring>
#include <utility>
#include <vector>

namespace x233 {
namespace {

using nosp::render::SplatCloud;
using nosp::render::SplatRenderCounters;
using nosp::render::SplatView;
using nosp::render::SplatViewZNear;

constexpr double kPiD = 3.14159265358979323846;
constexpr std::size_t kRadixPasses = 8;
constexpr std::size_t kRadixBuckets = 256;
/// Same constant as the engine (ln(1/255) rounded down).
constexpr float kSkipPower = -5.6f;

struct DVec {
    double x = 0.0, y = 0.0, z = 0.0;
};

[[nodiscard]] DVec ToDVec(::Vector3 v) noexcept { return DVec{ v.x, v.y, v.z }; }
[[nodiscard]] DVec DSub(DVec a, DVec b) noexcept { return DVec{ a.x - b.x, a.y - b.y, a.z - b.z }; }
[[nodiscard]] double DDot(DVec a, DVec b) noexcept { return a.x * b.x + a.y * b.y + a.z * b.z; }
[[nodiscard]] DVec DCross(DVec a, DVec b) noexcept {
    return DVec{ a.y * b.z - a.z * b.y, a.z * b.x - a.x * b.z, a.x * b.y - a.y * b.x };
}
[[nodiscard]] DVec DUnit(DVec a) noexcept {
    const double inv = 1.0 / std::sqrt(DDot(a, a));
    return DVec{ a.x * inv, a.y * inv, a.z * inv };
}

struct ViewBasis {
    DVec pos{}, r{}, u{}, f{};
};

[[nodiscard]] ViewBasis MakeViewBasis(const ::Camera3D& cam) noexcept {
    ViewBasis b;
    b.pos = ToDVec(cam.position);
    b.f = DUnit(DSub(ToDVec(cam.target), b.pos));
    b.r = DUnit(DCross(b.f, ToDVec(cam.up)));
    b.u = DCross(b.r, b.f);
    return b;
}

/// EWA projection of one splat (the engine's struct, copied).
struct Projection {
    double u = 0.0, v = 0.0;
    double a = 0.0, b = 0.0, c = 0.0;
    double det = 0.0;
    double radius = 0.0;
    double depth = 0.0;
    bool finite = false;
};

[[nodiscard]] Projection ProjectSplat(const SplatCloud& cloud, std::size_t i, const ViewBasis& vb,
                                      double fy, double halfW, double halfH) noexcept {
    Projection out;
    const DVec p = DSub(ToDVec(cloud.mean[i]), vb.pos);
    const double x = DDot(p, vb.r);
    const double y = DDot(p, vb.u);
    const double z = DDot(p, vb.f);
    const double fx = fy;
    const double iz = 1.0 / z;
    out.depth = z;
    out.u = halfW + fx * x * iz;
    out.v = halfH - fy * y * iz;

    const double J[2][3] = { { fx * iz, 0.0, -fx * x * iz * iz },
                             { 0.0, -fy * iz, fy * y * iz * iz } };
    const double W[3][3] = { { vb.r.x, vb.r.y, vb.r.z },
                             { vb.u.x, vb.u.y, vb.u.z },
                             { vb.f.x, vb.f.y, vb.f.z } };
    double G[2][3] = {};
    for (int k = 0; k < 2; ++k) {
        for (int col = 0; col < 3; ++col) {
            for (int m = 0; m < 3; ++m) {
                G[k][col] += J[k][m] * W[m][col];
            }
        }
    }

    const std::array<float, 9> sig = nosp::render::SplatCovariance(cloud, i);
    double T[2][3] = {};
    for (int k = 0; k < 2; ++k) {
        for (int col = 0; col < 3; ++col) {
            for (int m = 0; m < 3; ++m) {
                T[k][col] += G[k][m] * static_cast<double>(sig[static_cast<std::size_t>(m * 3 + col)]);
            }
        }
    }
    double S[2][2] = {};
    for (int k = 0; k < 2; ++k) {
        for (int l = 0; l < 2; ++l) {
            for (int col = 0; col < 3; ++col) {
                S[k][l] += T[k][col] * G[l][col];
            }
        }
    }

    const double lowPass = static_cast<double>(nosp::render::kSplatLowPass);
    out.a = S[0][0] + lowPass;
    out.b = S[0][1];
    out.c = S[1][1] + lowPass;
    out.det = out.a * out.c - out.b * out.b;
    const double mid = 0.5 * (out.a + out.c);
    const double lambda1 = mid + std::sqrt(std::max(0.1, mid * mid - out.det));
    out.radius = std::ceil(static_cast<double>(nosp::render::kSplatSigmaExtent) * std::sqrt(lambda1));

    out.finite = z > 0.0 && std::isfinite(out.u) && std::isfinite(out.v) &&
                 std::isfinite(out.a) && std::isfinite(out.b) && std::isfinite(out.c) &&
                 std::isfinite(out.det) && std::isfinite(out.radius);
    return out;
}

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

[[nodiscard]] std::uint32_t OrderedDepthBits(float depth) noexcept {
    std::uint32_t bits = 0;
    std::memcpy(&bits, &depth, sizeof bits);
    return (bits & 0x80000000u) != 0u ? ~bits : (bits | 0x80000000u);
}

[[nodiscard]] int ClampCell(double coord, double cellSize, int count) noexcept {
    const double cell = std::floor(coord / cellSize);
    return static_cast<int>(std::clamp(cell, 0.0, static_cast<double>(count - 1)));
}

void Stamp(PartTimes* times, std::size_t slot) noexcept {
    if (times != nullptr) {
        times->t[slot] = NowNs();
    }
}

} // namespace

std::uint64_t NowNs() noexcept {
    const auto now = std::chrono::steady_clock::now().time_since_epoch();
    return static_cast<std::uint64_t>(std::chrono::duration_cast<std::chrono::nanoseconds>(now).count());
}

void TimedRaster::Init(std::size_t maxSplats, int maxW, int maxH, std::size_t maxTileKeys, std::size_t ladderRungs) {
    maxSplats_ = maxSplats;
    maxTileKeys_ = maxTileKeys;
    maxW_ = std::max(0, maxW);
    maxH_ = std::max(0, maxH);
    ladderRungs_ = ladderRungs;
    ladderCount_ = 0;

    const std::size_t maxPixels = static_cast<std::size_t>(maxW_) * static_cast<std::size_t>(maxH_);
    maxPixels_ = maxPixels;
    const std::size_t maxTilesX = static_cast<std::size_t>((maxW_ + nosp::render::kSplatTileSize - 1) /
                                                           nosp::render::kSplatTileSize);
    const std::size_t maxTilesY = static_cast<std::size_t>((maxH_ + nosp::render::kSplatTileSize - 1) /
                                                           nosp::render::kSplatTileSize);

    image_.assign(maxPixels * 3, 0.0f);
    transmittance_.assign(maxPixels, 1.0f);
    maxContribution_.assign(maxSplats, 0.0f);
    ladderImage_.assign(maxPixels * 3 * ladderRungs, 0.0f);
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
    splatCount_ = 0;
    sortedKeys_ = nullptr;
    sortedSlot_ = nullptr;
}

bool TimedRaster::PrepareAndSort(const SplatCloud& cloud, const SplatView& view, const nosp::math::Frustum& fr,
                                 const Cells* cells, const std::uint64_t* keep, float prefixFrac, float absDepth,
                                 SplatRenderCounters& out, PartTimes* times, std::uint32_t& walked) {
    const std::size_t n = cloud.Size();
    const int w = view.width;
    const int h = view.height;
    const std::size_t pixels = static_cast<std::size_t>(w) * static_cast<std::size_t>(h);

    // Part 1 -> 2: clear the buffers, then the frustum loop. Without cells every splat is tested, as in idea 219. With
    // cells only the splats of the kept cells are tested (a cell is one contiguous range of the cell-ordered splats),
    // and of each kept cell only its first PrefixLength splats (prefixFrac 1.0 keeps all of them, the old range).
    std::fill_n(image_.begin(), pixels * 3, 0.0f);
    std::fill_n(transmittance_.begin(), pixels, 1.0f);
    std::fill_n(maxContribution_.begin(), n, 0.0f);
    splatCount_ = n;

    // The absolute depth cut, as idea 219's Kind::AbsDepth: the per-splat near depth is read only when the cut is on
    // (a finite absDepth), so with the default +infinity the frustum loop does the same work as before.
    const bool useCut = std::isfinite(absDepth);
    const ViewBasis vb = MakeViewBasis(view.cam);
    const ::Vector3 camPos = view.cam.position;
    const ::Vector3 camFwd{ static_cast<float>(vb.f.x), static_cast<float>(vb.f.y), static_cast<float>(vb.f.z) };
    std::size_t nSurv = 0;
    std::uint32_t walkedCount = 0;
    const auto visit = [&](std::size_t i) noexcept {
        ++walkedCount;
        if (!fr.Intersects(nosp::render::SplatAabb(cloud, i))) {
            return;
        }
        const double z = DDot(DSub(ToDVec(cloud.mean[i]), vb.pos), vb.f);
        if (!(z >= static_cast<double>(view.nearDist))) {
            return;
        }
        survivors_[nSurv] = static_cast<std::uint32_t>(i);
        if (useCut) {
            survivorZNear_[nSurv] = SplatViewZNear(cloud, i, camPos, camFwd);
        }
        ++nSurv;
    };
    if (cells == nullptr) {
        for (std::size_t i = 0; i < n; ++i) {
            visit(i);
        }
    } else {
        for (std::uint32_t c = 0; c < cells->count; ++c) {
            if (((keep[c / 64] >> (c % 64)) & 1u) == 0u) {
                continue;
            }
            const std::uint32_t cellBegin = cells->start[c];
            const std::uint32_t cellEnd = prefixFrac < 1.0f
                ? cellBegin + PrefixLength(cells->start[c + 1] - cellBegin, prefixFrac)
                : cells->start[c + 1];
            for (std::uint32_t i = cellBegin; i < cellEnd; ++i) {
                visit(i);
            }
        }
    }
    walked = walkedCount;
    out.splatsAfterFrustum = static_cast<std::uint32_t>(nSurv);
    Stamp(times, 2);

    // Part 2 -> 3: projection and tile key emit.
    const int tilesX = (w + nosp::render::kSplatTileSize - 1) / nosp::render::kSplatTileSize;
    const int tilesY = (h + nosp::render::kSplatTileSize - 1) / nosp::render::kSplatTileSize;
    const std::size_t tileCount = static_cast<std::size_t>(tilesX) * static_cast<std::size_t>(tilesY);
    std::fill_n(tileRange_.begin(), 2 * tileCount, 0u);

    const ViewIntrinsics K = MakeIntrinsics(view);
    const double halfW = K.halfW;
    const double halfH = K.halfH;
    const double fy = K.fy;

    std::size_t nSlots = 0;
    std::size_t numKeys = 0;
    std::uint32_t nCut = 0;
    const double tile = static_cast<double>(nosp::render::kSplatTileSize);
    for (std::size_t s = 0; s < nSurv; ++s) {
        const std::size_t i = survivors_[s];
        if (useCut && survivorZNear_[s] > absDepth) {
            continue; // dropped before projection, not counted in splatsAfterCutoff (as idea 219)
        }

        const Projection pr = ProjectSplat(cloud, i, vb, fy, halfW, halfH);
        if (!pr.finite) {
            continue;
        }
        ++nCut;
        if (pr.det <= 0.0) {
            continue;
        }
        if (pr.u + pr.radius < 0.0 || pr.u - pr.radius >= static_cast<double>(w) ||
            pr.v + pr.radius < 0.0 || pr.v - pr.radius >= static_cast<double>(h)) {
            continue;
        }

        const int x0 = ClampCell(pr.u - pr.radius, tile, tilesX);
        const int x1 = ClampCell(pr.u + pr.radius, tile, tilesX);
        const int y0 = ClampCell(pr.v - pr.radius, tile, tilesY);
        const int y1 = ClampCell(pr.v + pr.radius, tile, tilesY);
        const std::size_t area = static_cast<std::size_t>(x1 - x0 + 1) * static_cast<std::size_t>(y1 - y0 + 1);
        if (area > maxTileKeys_ - numKeys) {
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
    Stamp(times, 3);

    // Part 3 -> 4: LSD radix sort by (tile, depth), then the tile ranges.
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
                continue;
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
    for (std::size_t k = 0; k < numKeys;) {
        const std::size_t tileIdx = static_cast<std::size_t>(srcKeys[k] >> 32);
        const std::size_t begin = k;
        while (k < numKeys && static_cast<std::size_t>(srcKeys[k] >> 32) == tileIdx) {
            ++k;
        }
        tileRange_[2 * tileIdx] = static_cast<std::uint32_t>(begin);
        tileRange_[2 * tileIdx + 1] = static_cast<std::uint32_t>(k);
    }
    sortedKeys_ = srcKeys;
    sortedSlot_ = srcSlot;
    Stamp(times, 4);
    return true;
}

bool TimedRaster::RenderFrame(const SplatCloud& cloud, const SplatView& view, const FrameArm& arm,
                              SplatRenderCounters& out, PartTimes* times, FrameInfo* info) {
    Stamp(times, 0);
    out = SplatRenderCounters{};
    const std::size_t n = cloud.Size();
    out.splatsInput = static_cast<std::uint32_t>(n);

    const int w = view.width;
    const int h = view.height;
    width_ = 0;
    height_ = 0;
    splatCount_ = 0;
    if (info != nullptr) {
        *info = FrameInfo{};
    }
    if (n > maxSplats_ || w <= 0 || h > maxH_ || h <= 0 || w > maxW_) {
        return false;
    }

    const nosp::math::Frustum fr = nosp::render::MakeFrustumFromCamera(
        view.cam, static_cast<float>(w) / static_cast<float>(h), view.nearDist, view.farDist);
    if (nosp::render::IsDegenerateFrustum(fr)) {
        return false;
    }
    if (arm.kind != ArmKind::Fixed && arm.cells == nullptr) {
        return false;
    }

    // Part 0 -> 1: the decision of this view (the stop level, the cell mask). Inside the timed frame.
    Decide(arm.kind, arm.cut.stopT, arm.policy, arm.oracle, arm.cells, arm.frame, fr, view.cam, arm.viewId,
           decision_);

    // Idea 233: the knob row of a Knobs arm (inside the timed decide part, before the first parts are stamped). A missing
    // table or row, or a table written for another region grid, fails the frame.
    const KnobRow* row = nullptr;
    RegionGrid grid{};
    float prefixFrac = 1.0f;
    if (arm.kind == ArmKind::Knobs) {
        if (arm.knobs == nullptr) {
            return false;
        }
        row = arm.knobs->Find(arm.viewId);
        if (row == nullptr) {
            return false;
        }
        grid = MakeRegionGrid(w, h, arm.knobs->RegionTiles());
        if (arm.knobs->Regions() != grid.Count()) {
            return false;
        }
        prefixFrac = row->prefixFrac;
    }
    Stamp(times, 1);

    width_ = w;
    height_ = h;
    const bool useCells = decision_.useCells;
    std::uint32_t walked = 0;
    if (!PrepareAndSort(cloud, view, fr, useCells ? arm.cells : nullptr, decision_.keep, prefixFrac,
                        arm.cut.absDepth, out, times, walked)) {
        return false;
    }

    // Part 4 -> 5: front-to-back compositing per pixel, walking its tile's keys. The stop level and the end of the key
    // range are per tile: the frame's own level and the tile's whole list, or (Knobs) the level of the tile's region and
    // the tile's list cut to its cap share. The per-key loop below is the same for every arm.
    const float frameStopT = decision_.stopT;
    const int tilesX = (w + nosp::render::kSplatTileSize - 1) / nosp::render::kSplatTileSize;
    const int tilesY = (h + nosp::render::kSplatTileSize - 1) / nosp::render::kSplatTileSize;
    std::uint64_t blendOps = 0;
    std::uint32_t saturated = 0;
    for (int ty = 0; ty < tilesY; ++ty) {
        for (int tx = 0; tx < tilesX; ++tx) {
            const std::size_t tileIdx = static_cast<std::size_t>(ty * tilesX + tx);
            const std::uint32_t begin = tileRange_[2 * tileIdx];
            const std::uint32_t end = tileRange_[2 * tileIdx + 1];
            if (begin == end) {
                continue;
            }
            float tileStop = frameStopT;
            std::uint32_t tileEnd = end;
            if (row != nullptr) {
                const auto region = static_cast<std::size_t>(grid.RegionOfTile(tx, ty));
                tileStop = row->stopT[region];
                tileEnd = begin + CapLength(end - begin, row->capFrac[region]);
            }
            const int px0 = tx * nosp::render::kSplatTileSize;
            const int px1 = std::min(w, px0 + nosp::render::kSplatTileSize);
            const int py0 = ty * nosp::render::kSplatTileSize;
            const int py1 = std::min(h, py0 + nosp::render::kSplatTileSize);
            for (int py = py0; py < py1; ++py) {
                for (int px = px0; px < px1; ++px) {
                    const float sx = static_cast<float>(px) + 0.5f;
                    const float sy = static_cast<float>(py) + 0.5f;
                    float T = 1.0f;
                    float cr = 0.0f, cg = 0.0f, cb = 0.0f;
                    for (std::uint32_t k = begin; k < tileEnd; ++k) {
                        const std::uint32_t slot = sortedSlot_[k];
                        const float dx = sx - projU_[slot];
                        const float dy = sy - projV_[slot];
                        const float* conic = &projConic_[static_cast<std::size_t>(slot) * 3];
                        const float power = -0.5f * (conic[0] * dx * dx + 2.0f * conic[1] * dx * dy +
                                                     conic[2] * dy * dy);
                        if (power > 0.0f || power < kSkipPower) {
                            continue;
                        }
                        const std::uint32_t id = projId_[slot];
                        const float alpha = std::min(nosp::render::kSplatMaxAlpha,
                                                     cloud.opacity[id] * std::exp(power));
                        if (alpha < nosp::render::kSplatMinAlpha) {
                            continue;
                        }
                        ++blendOps;
                        const float contribution = alpha * T;
                        const ::Vector3& c = cloud.rgb[id];
                        cr += c.x * contribution;
                        cg += c.y * contribution;
                        cb += c.z * contribution;
                        if (contribution > maxContribution_[id]) {
                            maxContribution_[id] = contribution;
                        }
                        T *= (1.0f - alpha);
                        if (T < tileStop) {
                            ++saturated;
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
    Stamp(times, 5);

    if (info != nullptr) {
        info->hit = decision_.hit;
        info->rung = decision_.rung;
        info->cellsKept = decision_.cellsKept;
        info->splatsWalked = walked;
    }
    return true;
}

bool TimedRaster::RenderLadder(const SplatCloud& cloud, const SplatView& view, std::span<const float> ladder,
                               SplatRenderCounters& out) {
    out = SplatRenderCounters{};
    const std::size_t n = cloud.Size();
    out.splatsInput = static_cast<std::uint32_t>(n);

    const int w = view.width;
    const int h = view.height;
    width_ = 0;
    height_ = 0;
    splatCount_ = 0;
    ladderCount_ = 0;
    if (n > maxSplats_ || w <= 0 || h > maxH_ || h <= 0 || w > maxW_) {
        return false;
    }
    if (ladder.empty() || ladder.size() > ladderRungs_) {
        return false;
    }
    for (std::size_t r = 1; r < ladder.size(); ++r) {
        if (!(ladder[r] > ladder[r - 1])) {
            return false;
        }
    }

    const nosp::math::Frustum fr = nosp::render::MakeFrustumFromCamera(
        view.cam, static_cast<float>(w) / static_cast<float>(h), view.nearDist, view.farDist);
    if (nosp::render::IsDegenerateFrustum(fr)) {
        return false;
    }

    width_ = w;
    height_ = h;
    ladderCount_ = ladder.size();
    const std::size_t pixels = static_cast<std::size_t>(w) * static_cast<std::size_t>(h);
    for (std::size_t r = 0; r < ladderCount_; ++r) {
        std::fill_n(ladderImage_.data() + r * maxPixels_ * 3, pixels * 3, 0.0f);
    }

    // Same frustum, emit and sort as the timed frame, with every splat (no cells).
    std::uint32_t walked = 0;
    if (!PrepareAndSort(cloud, view, fr, nullptr, nullptr, 1.0f, CutSpec{}.absDepth, out, nullptr, walked)) {
        return false;
    }

    // Blend at the engine's stop level. Each pixel stores its colour so far for each rung, loosest rung first, the
    // moment its transmittance first falls under that rung's level. The ladder is ascending, so the loosest rung
    // (the last one) falls under first and rung 0 falls under last.
    const float stopT = nosp::render::kSplatSaturationT;
    const int tilesX = (w + nosp::render::kSplatTileSize - 1) / nosp::render::kSplatTileSize;
    const int tilesY = (h + nosp::render::kSplatTileSize - 1) / nosp::render::kSplatTileSize;
    const auto storeRung = [this](std::size_t rung, std::size_t pix, float r, float g, float b) noexcept {
        float* dst = ladderImage_.data() + (rung * maxPixels_ + pix) * 3;
        dst[0] = r;
        dst[1] = g;
        dst[2] = b;
    };
    std::uint64_t blendOps = 0;
    std::uint32_t saturated = 0;
    for (int ty = 0; ty < tilesY; ++ty) {
        for (int tx = 0; tx < tilesX; ++tx) {
            const std::size_t tileIdx = static_cast<std::size_t>(ty * tilesX + tx);
            const std::uint32_t begin = tileRange_[2 * tileIdx];
            const std::uint32_t end = tileRange_[2 * tileIdx + 1];
            if (begin == end) {
                continue;
            }
            const int px0 = tx * nosp::render::kSplatTileSize;
            const int px1 = std::min(w, px0 + nosp::render::kSplatTileSize);
            const int py0 = ty * nosp::render::kSplatTileSize;
            const int py1 = std::min(h, py0 + nosp::render::kSplatTileSize);
            for (int py = py0; py < py1; ++py) {
                for (int px = px0; px < px1; ++px) {
                    const float sx = static_cast<float>(px) + 0.5f;
                    const float sy = static_cast<float>(py) + 0.5f;
                    const std::size_t pix = static_cast<std::size_t>(py) * static_cast<std::size_t>(w) +
                                            static_cast<std::size_t>(px);
                    float T = 1.0f;
                    float cr = 0.0f, cg = 0.0f, cb = 0.0f;
                    int pending = static_cast<int>(ladderCount_) - 1; // rungs 0..pending are not stored yet
                    for (std::uint32_t k = begin; k < end; ++k) {
                        const std::uint32_t slot = sortedSlot_[k];
                        const float dx = sx - projU_[slot];
                        const float dy = sy - projV_[slot];
                        const float* conic = &projConic_[static_cast<std::size_t>(slot) * 3];
                        const float power = -0.5f * (conic[0] * dx * dx + 2.0f * conic[1] * dx * dy +
                                                     conic[2] * dy * dy);
                        if (power > 0.0f || power < kSkipPower) {
                            continue;
                        }
                        const std::uint32_t id = projId_[slot];
                        const float alpha = std::min(nosp::render::kSplatMaxAlpha,
                                                     cloud.opacity[id] * std::exp(power));
                        if (alpha < nosp::render::kSplatMinAlpha) {
                            continue;
                        }
                        ++blendOps;
                        const float contribution = alpha * T;
                        const ::Vector3& c = cloud.rgb[id];
                        cr += c.x * contribution;
                        cg += c.y * contribution;
                        cb += c.z * contribution;
                        // Only while rung 0 is not yet stored, the blend that crosses it included.
                        if (pending >= 0 && contribution > maxContribution_[id]) {
                            maxContribution_[id] = contribution;
                        }
                        T *= (1.0f - alpha);
                        while (pending >= 0 && T < ladder[static_cast<std::size_t>(pending)]) {
                            storeRung(static_cast<std::size_t>(pending), pix, cr, cg, cb);
                            --pending;
                        }
                        if (T < stopT) {
                            ++saturated;
                            break;
                        }
                    }
                    for (; pending >= 0; --pending) {
                        storeRung(static_cast<std::size_t>(pending), pix, cr, cg, cb);
                    }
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

bool TimedRaster::RenderKnobTruth(const SplatCloud& cloud, const SplatView& view, const Cells& cells,
                                  const KnobTruthSpec& spec, std::span<const float> refShown, std::span<double> se,
                                  std::span<double> iters, SplatRenderCounters& out, std::uint32_t& walked) {
    out = SplatRenderCounters{};
    const std::size_t n = cloud.Size();
    out.splatsInput = static_cast<std::uint32_t>(n);

    const int w = view.width;
    const int h = view.height;
    width_ = 0;
    height_ = 0;
    splatCount_ = 0;
    if (n > maxSplats_ || w <= 0 || h > maxH_ || h <= 0 || w > maxW_) {
        return false;
    }

    // Input checks (the tool passes ladders it has already read; these keep the arrays below in range).
    const std::size_t T = spec.ladder.size();
    const std::size_t C = spec.capLadder.size();
    if (T < 1 || T > static_cast<std::size_t>(kMaxLadder) || C < 1 || C > static_cast<std::size_t>(kMaxCapRungs)) {
        return false;
    }
    for (std::size_t t = 0; t < T; ++t) {
        if (!(spec.ladder[t] > 0.0f && spec.ladder[t] < 1.0f) || (t > 0 && !(spec.ladder[t] > spec.ladder[t - 1]))) {
            return false;
        }
    }
    for (std::size_t c = 0; c < C; ++c) {
        if (!(spec.capLadder[c] > 0.0f) || (c > 0 && !(spec.capLadder[c] > spec.capLadder[c - 1]))) {
            return false;
        }
    }
    if (!(spec.capLadder[C - 1] >= 1.0f) || !(spec.prefixFrac > 0.0f && spec.prefixFrac <= 1.0f)) {
        return false;
    }
    if (spec.regionTiles < 1 || spec.regionTiles > 64 || cells.count > kMaskWords * 64 ||
        cells.start.size() != static_cast<std::size_t>(cells.count) + 1) {
        return false;
    }
    const RegionGrid grid = MakeRegionGrid(w, h, spec.regionTiles);
    const int regionCount = grid.Count();
    if (regionCount < 1 || regionCount > kMaxRegions) {
        return false;
    }
    const auto regions = static_cast<std::size_t>(regionCount);
    const std::size_t pixels = static_cast<std::size_t>(w) * static_cast<std::size_t>(h);
    if (refShown.size() != pixels * 3 || se.size() != regions * T * C || iters.size() != regions * T * C) {
        return false;
    }

    const nosp::math::Frustum fr = nosp::render::MakeFrustumFromCamera(
        view.cam, static_cast<float>(w) / static_cast<float>(h), view.nearDist, view.farDist);
    if (nosp::render::IsDegenerateFrustum(fr)) {
        return false;
    }

    std::fill(se.begin(), se.end(), 0.0);
    std::fill(iters.begin(), iters.end(), 0.0);

    // The exact frustum cells, then the same frustum, emit and sort as the timed frame, with the prefix share.
    std::uint64_t keep[kMaskWords];
    FrustumCells(fr, cells, keep);
    width_ = w;
    height_ = h;
    std::uint32_t walkedKeys = 0;
    if (!PrepareAndSort(cloud, view, fr, &cells, keep, spec.prefixFrac, CutSpec{}.absDepth, out, nullptr, walkedKeys)) {
        return false;
    }
    walked = walkedKeys;

    // Blend at the engine's stop level, as RenderLadder. Per pixel, the colour and the walked count are kept for every T
    // rung (the moment its transmittance first falls under the rung) and for every cap rung (the colour after capLen
    // keys of its tile). The (t, c) pair takes the T snapshot when the T rung is reached within the cap, else the cap
    // snapshot. Empty tiles are visited too: their pixels stay black with 0 walked keys.
    const float stopT = nosp::render::kSplatSaturationT;
    const int tilesX = (w + nosp::render::kSplatTileSize - 1) / nosp::render::kSplatTileSize;
    const int tilesY = (h + nosp::render::kSplatTileSize - 1) / nosp::render::kSplatTileSize;
    std::uint64_t blendOps = 0;
    std::uint32_t saturated = 0;
    for (int ty = 0; ty < tilesY; ++ty) {
        for (int tx = 0; tx < tilesX; ++tx) {
            const std::size_t tileIdx = static_cast<std::size_t>(ty * tilesX + tx);
            const std::uint32_t begin = tileRange_[2 * tileIdx];
            const std::uint32_t end = tileRange_[2 * tileIdx + 1];
            const std::uint32_t len = end - begin;
            const auto region = static_cast<std::size_t>(grid.RegionOfTile(tx, ty));
            std::uint32_t capLen[kMaxCapRungs] = {};
            for (std::size_t c = 0; c < C; ++c) {
                capLen[c] = CapLength(len, spec.capLadder[c]);
            }
            const int px0 = tx * nosp::render::kSplatTileSize;
            const int px1 = std::min(w, px0 + nosp::render::kSplatTileSize);
            const int py0 = ty * nosp::render::kSplatTileSize;
            const int py1 = std::min(h, py0 + nosp::render::kSplatTileSize);
            for (int py = py0; py < py1; ++py) {
                for (int px = px0; px < px1; ++px) {
                    const float sx = static_cast<float>(px) + 0.5f;
                    const float sy = static_cast<float>(py) + 0.5f;
                    const std::size_t pix = static_cast<std::size_t>(py) * static_cast<std::size_t>(w) +
                                            static_cast<std::size_t>(px);
                    float T_ = 1.0f;
                    float cr = 0.0f, cg = 0.0f, cb = 0.0f;
                    float tCol[kMaxLadder][3] = {};
                    std::uint32_t tIter[kMaxLadder] = {};
                    float cCol[kMaxCapRungs][3] = {};
                    int pending = static_cast<int>(T) - 1; // T rungs 0..pending are not stored yet
                    std::size_t nextCap = 0;               // cap rungs below nextCap are stored
                    std::uint32_t nEnd = len;              // keys walked by this pixel
                    for (std::uint32_t k = begin; k < end; ++k) {
                        // Cap snapshots: the colour before key k once k - begin keys were walked.
                        while (nextCap < C && capLen[nextCap] <= k - begin) {
                            cCol[nextCap][0] = cr;
                            cCol[nextCap][1] = cg;
                            cCol[nextCap][2] = cb;
                            ++nextCap;
                        }
                        const std::uint32_t slot = sortedSlot_[k];
                        const float dx = sx - projU_[slot];
                        const float dy = sy - projV_[slot];
                        const float* conic = &projConic_[static_cast<std::size_t>(slot) * 3];
                        const float power = -0.5f * (conic[0] * dx * dx + 2.0f * conic[1] * dx * dy +
                                                     conic[2] * dy * dy);
                        if (power > 0.0f || power < kSkipPower) {
                            continue;
                        }
                        const std::uint32_t id = projId_[slot];
                        const float alpha = std::min(nosp::render::kSplatMaxAlpha,
                                                     cloud.opacity[id] * std::exp(power));
                        if (alpha < nosp::render::kSplatMinAlpha) {
                            continue;
                        }
                        ++blendOps;
                        const float contribution = alpha * T_;
                        const ::Vector3& c = cloud.rgb[id];
                        cr += c.x * contribution;
                        cg += c.y * contribution;
                        cb += c.z * contribution;
                        T_ *= (1.0f - alpha);
                        while (pending >= 0 && T_ < spec.ladder[static_cast<std::size_t>(pending)]) {
                            const auto t = static_cast<std::size_t>(pending);
                            tCol[t][0] = cr;
                            tCol[t][1] = cg;
                            tCol[t][2] = cb;
                            tIter[t] = k - begin + 1;
                            --pending;
                        }
                        if (T_ < stopT) {
                            ++saturated;
                            nEnd = k - begin + 1;
                            break;
                        }
                    }
                    // Rungs never reached: the final colour, with every walked key of the pixel.
                    for (; pending >= 0; --pending) {
                        const auto t = static_cast<std::size_t>(pending);
                        tCol[t][0] = cr;
                        tCol[t][1] = cg;
                        tCol[t][2] = cb;
                        tIter[t] = nEnd;
                    }
                    for (; nextCap < C; ++nextCap) {
                        cCol[nextCap][0] = cr;
                        cCol[nextCap][1] = cg;
                        cCol[nextCap][2] = cb;
                    }
                    image_[pix * 3 + 0] = cr;
                    image_[pix * 3 + 1] = cg;
                    image_[pix * 3 + 2] = cb;
                    transmittance_[pix] = T_;

                    // Shown values: each snapshot encoded once (the tool's Shown()), then every (t, c) pair.
                    if (spec.colourLinear) {
                        for (std::size_t t = 0; t < T; ++t) {
                            for (int ch = 0; ch < 3; ++ch) {
                                tCol[t][ch] = DisplayEncode(tCol[t][ch]);
                            }
                        }
                        for (std::size_t c = 0; c < C; ++c) {
                            for (int ch = 0; ch < 3; ++ch) {
                                cCol[c][ch] = DisplayEncode(cCol[c][ch]);
                            }
                        }
                    }
                    for (std::size_t t = 0; t < T; ++t) {
                        for (std::size_t c = 0; c < C; ++c) {
                            const bool useT = tIter[t] <= capLen[c];
                            const float* shown = useT ? tCol[t] : cCol[c];
                            const std::uint32_t walkedPair = useT ? tIter[t] : capLen[c];
                            double sq = 0.0;
                            for (std::size_t ch = 0; ch < 3; ++ch) {
                                const double d = static_cast<double>(shown[ch]) -
                                                 static_cast<double>(refShown[pix * 3 + ch]);
                                sq += d * d;
                            }
                            const std::size_t idx = ((region * T) + t) * C + c;
                            se[idx] += sq;
                            iters[idx] += static_cast<double>(walkedPair);
                        }
                    }
                }
            }
        }
    }
    out.blendOps = blendOps;
    out.pixelsSaturated = saturated;
    return true;
}

std::span<const float> TimedRaster::Image() const noexcept {
    return { image_.data(), static_cast<std::size_t>(width_) * static_cast<std::size_t>(height_) * 3 };
}

std::span<const float> TimedRaster::Transmittance() const noexcept {
    return { transmittance_.data(), static_cast<std::size_t>(width_) * static_cast<std::size_t>(height_) };
}

std::span<const float> TimedRaster::LadderImage(std::size_t rung) const noexcept {
    if (rung >= ladderCount_) {
        return {};
    }
    return { ladderImage_.data() + rung * maxPixels_ * 3,
             static_cast<std::size_t>(width_) * static_cast<std::size_t>(height_) * 3 };
}

std::span<const float> TimedRaster::MaxContribution() const noexcept {
    return { maxContribution_.data(), splatCount_ };
}

} // namespace x233
