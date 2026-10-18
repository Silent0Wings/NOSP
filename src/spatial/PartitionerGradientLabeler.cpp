// PartitionerGradientLabeler — see PartitionerGradientLabeler.hpp.
//
// The whole measurement lives in `LabelPose`. Reading it top to bottom:
//   1. the layout turns the pose into ray segments (ray workload) and sub-frusta
//      (culling workload);
//   2. every slot is traced / queried ONCE through the one counted kernel per
//      workload — a layout may split work, but it never counts anything itself;
//   3. the layout's own overhead is counted once per pose and stored SEPARATELY,
//      so the tournament can report a gross gain (overhead excluded) and a net
//      gain (overhead charged) from the same collected numbers;
//   4. the per-cell winner is the argmin of the weighted cost, with ties inside
//      0.1% recorded in a mask instead of being silently resolved.
//
// Nothing after step 1 allocates: every vector was sized by `ReserveScratch` /
// `ResizeRecord`, and both kernels write into those reservations.

#include "nosp/spatial/PartitionerGradientLabeler.hpp"

#include "nosp/render/FrustumExtractor.hpp"

#include <algorithm>
#include <cmath>
#include <limits>

namespace nosp::spatial {
namespace {

constexpr float kPi = 3.14159265358979323846f;

/// Ties inside 0.1% of the winner are recorded, not resolved: two structures
/// that differ by less than measurement noise must not look like a decision.
constexpr double kTieFraction = 0.001;

[[nodiscard]] Vector3 Sub(Vector3 a, Vector3 b) noexcept {
    return Vector3{ a.x - b.x, a.y - b.y, a.z - b.z };
}

[[nodiscard]] float Dot(Vector3 a, Vector3 b) noexcept {
    return a.x * b.x + a.y * b.y + a.z * b.z;
}

[[nodiscard]] Vector3 Cross(Vector3 a, Vector3 b) noexcept {
    return Vector3{ a.y * b.z - a.z * b.y, a.z * b.x - a.x * b.z, a.x * b.y - a.y * b.x };
}

[[nodiscard]] Vector3 NormalizeOr(Vector3 v, Vector3 fallback) noexcept {
    const float len = std::sqrt(Dot(v, v));
    if (!(len > 1e-20f)) return fallback;
    const float inv = 1.0f / len;
    return Vector3{ v.x * inv, v.y * inv, v.z * inv };
}

/// Rodrigues rotation of \p v about the unit axis \p axis by \p radians.
[[nodiscard]] Vector3 RotateAbout(Vector3 v, Vector3 axis, float radians) noexcept {
    const float c = std::cos(radians);
    const float s = std::sin(radians);
    const Vector3 cross = Cross(axis, v);
    const float dot = Dot(axis, v);
    return Vector3{ v.x * c + cross.x * s + axis.x * dot * (1.0f - c),
                    v.y * c + cross.y * s + axis.y * dot * (1.0f - c),
                    v.z * c + cross.z * s + axis.z * dot * (1.0f - c) };
}

/// Weighted cost of one cell/slot block. `overhead` is slot-independent layout
/// cost, already folded in: the tournament removes it again for the gross row.
[[nodiscard]] double BlockCost(const CellCounts& counts, const CellCounts& overhead,
                               const GradientConfig& g, bool ray) noexcept {
    if (ray) {
        const double nodes = static_cast<double>(counts.rayNodeTests + overhead.rayNodeTests);
        const double tris = static_cast<double>(counts.rayTriTests + overhead.rayTriTests);
        return g.ct * nodes + g.ci * tris;
    }
    const double nodes = static_cast<double>(counts.cullNodeTests + overhead.cullNodeTests);
    const double objects = static_cast<double>(counts.cullObjectTests + overhead.cullObjectTests);
    return g.cn * nodes + g.co * objects;
}

/// Argmin over the slots of one cell, plus the tie mask and the margin.
[[nodiscard]] CellLabel ComputeLabel(const std::vector<CellCounts>& counts,
                                     const std::vector<CellCounts>& overhead,
                                     std::uint32_t cell,
                                     std::uint32_t slotCount,
                                     const GradientConfig& g,
                                     bool ray) {
    CellLabel label;
    if (slotCount == 0) return label;

    double best = std::numeric_limits<double>::infinity();
    std::uint32_t bestSlot = 0;
    for (std::uint32_t slot = 0; slot < slotCount; ++slot) {
        const double cost = BlockCost(counts[cell * slotCount + slot], overhead[cell], g, ray);
        // Strict `<` keeps the winner deterministic: the LOWEST slot index wins a
        // tie, so a rerun cannot flip the label.
        if (cost < best) {
            best = cost;
            bestSlot = slot;
        }
    }
    if (!std::isfinite(best)) return label;
    label.winner = static_cast<std::uint16_t>(bestSlot);
    label.oracleCost = best;

    const double tieBand = best * (1.0 + kTieFraction);
    double second = std::numeric_limits<double>::infinity();
    for (std::uint32_t slot = 0; slot < slotCount; ++slot) {
        const double cost = BlockCost(counts[cell * slotCount + slot], overhead[cell], g, ray);
        if (cost <= tieBand && slot < 32u) label.tieMask |= (1u << slot);
        if (slot != bestSlot && cost < second) second = cost;
    }
    if (std::isfinite(second) && best > 0.0) {
        label.marginPct = static_cast<float>(100.0 * (second - best) / best);
    }
    return label;
}

} // namespace

Camera3D ApplyLookOffset(const Camera3D& camera,
                         float offsetDeg,
                         std::uint32_t azimuthIdx,
                         std::uint32_t azimuths) noexcept {
    if (offsetDeg == 0.0f || azimuths == 0) return camera;

    const Vector3 toTarget = Sub(camera.target, camera.position);
    const float distance = std::sqrt(Dot(toTarget, toTarget));
    const Vector3 forward = NormalizeOr(toTarget, Vector3{ 0.0f, 0.0f, -1.0f });

    // The tilt axis must be perpendicular to the view direction. A view straight
    // down the world up axis leaves that cross product degenerate, so a fixed
    // fallback keeps the rotation defined instead of emitting NaNs.
    Vector3 axis = Cross(forward, Vector3{ 0.0f, 1.0f, 0.0f });
    if (Dot(axis, axis) < 1e-12f) axis = Vector3{ 1.0f, 0.0f, 0.0f };
    axis = NormalizeOr(axis, Vector3{ 1.0f, 0.0f, 0.0f });

    const std::uint32_t azimuth = azimuthIdx % azimuths;
    const float roll = 2.0f * kPi * static_cast<float>(azimuth) / static_cast<float>(azimuths);
    // Roll the tilt axis AROUND forward (it stays perpendicular to it), then tilt
    // forward about that rolled axis: the azimuths sweep a cone of half-angle
    // offsetDeg around the view direction. (Rotating forward about the unrolled
    // axis twice tilted by roll+offset in one plane -- up to 170 deg off for
    // 4 azimuths; oracle-integrity `azimuth-cone-rotation`.)
    const Vector3 rolledAxis = RotateAbout(axis, forward, roll);
    const Vector3 tilted = RotateAbout(forward, rolledAxis, offsetDeg * kPi / 180.0f);

    Camera3D out = camera;
    // Only the target moves: the eye stays put, so the depth level (a distance)
    // does not change with the look offset and the two dataset dimensions stay
    // independent, as the plan requires.
    out.target = Vector3{ camera.position.x + tilted.x * distance,
                          camera.position.y + tilted.y * distance,
                          camera.position.z + tilted.z * distance };
    return out;
}

PartitionerGradientLabeler::PartitionerGradientLabeler(std::span<const Triangle> domainTris,
                                                       const GradientCellLayout& layout,
                                                       const PartitionConfig& partitionCfg,
                                                       std::span<const BucketSlotSpec> specs,
                                                       const GradientConfig& gcfg)
    : layout_(layout),
      gcfg_(gcfg),
      bucket_(PartitionerBucket::Build(domainTris, specs, partitionCfg)),
      triangles_(domainTris.begin(), domainTris.end()) {
    cellDomain_.resize(layout_.CellCount());
    for (std::uint32_t cell = 0; cell < layout_.CellCount(); ++cell) {
        const std::uint32_t domain = layout_.DomainOf(cell);
        // A cell pointing at a domain the layout does not declare would silently
        // label from another domain's bucket. Clamp to 0 rather than read out of
        // range; the layout's own contract test pins `DomainCount()`.
        cellDomain_[cell] = (domain < layout_.DomainCount()) ? domain : 0u;
    }

    // Bounding sphere: AABB centre, radius to the farthest vertex. Tight enough
    // for slicing and exact in what matters: no vertex lies outside it.
    const BoundingBox& box = bucket_.DomainBounds();
    sceneCenter_ = Vector3{ 0.5f * (box.min.x + box.max.x), 0.5f * (box.min.y + box.max.y),
                            0.5f * (box.min.z + box.max.z) };
    float r2 = 0.0f;
    for (const Triangle& tri : triangles_) {
        for (const Vector3& v : { tri.v0, tri.v1, tri.v2 }) {
            const Vector3 d = Sub(v, sceneCenter_);
            r2 = std::max(r2, Dot(d, d));
        }
    }
    sceneRadius_ = std::sqrt(r2);

    allSlotsHaveTrees_ = bucket_.Size() > 0;
    for (std::uint16_t slot = 0; slot < bucket_.Size(); ++slot) {
        const CountedTree* tree = bucket_.Tree(slot);
        if (tree == nullptr || tree->nodes.empty()) allSlotsHaveTrees_ = false;
    }
}

void PartitionerGradientLabeler::MakeFrame(const Camera3D& camera, LayoutFrame& out) const noexcept {
    out.camera = camera;
    out.full = nosp::render::MakeFrustumFromCamera(camera, gcfg_.aspect, gcfg_.nearDist,
                                                   gcfg_.farDist);
    out.aspect = gcfg_.aspect;
    // The full ray parameter range. This is what keeps variant A's single
    // segment identical to the bare ray, which is exactly what its
    // bit-parity gate against `StructureSelector` is about.
    out.nearT = 0.0f;
    out.farT = 1e30f;

    // View-depth range the mesh can occupy along the forward axis, clamped to the
    // frustum's own near/far distances: the bounding sphere's entry and exit
    // (default), or the exact vertex-depth extent (GradientConfig::sliceRange).
    const Vector3 forward = NormalizeOr(Sub(camera.target, camera.position), Vector3{ 0.0f, 0.0f, -1.0f });
    if (gcfg_.sliceRange == GradientConfig::SliceRange::Exact && !triangles_.empty()) {
        float lo = std::numeric_limits<float>::infinity();
        float hi = -std::numeric_limits<float>::infinity();
        for (const Triangle& tri : triangles_) {
            for (const Vector3& v : { tri.v0, tri.v1, tri.v2 }) {
                const float depth = Dot(Sub(v, camera.position), forward);
                lo = std::min(lo, depth);
                hi = std::max(hi, depth);
            }
        }
        out.sliceNear = std::max(lo, gcfg_.nearDist);
        out.sliceFar = std::min(hi, gcfg_.farDist);
    } else {
        const float centerDepth = Dot(Sub(sceneCenter_, camera.position), forward);
        out.sliceNear = std::max(centerDepth - sceneRadius_, gcfg_.nearDist);
        out.sliceFar = std::min(centerDepth + sceneRadius_, gcfg_.farDist);
    }
    if (out.sliceFar < out.sliceNear) out.sliceFar = out.sliceNear; // mesh not in depth range
    out.sceneRadius = sceneRadius_;
}

void PartitionerGradientLabeler::BuildRayGrid(const LayoutFrame& frame, std::uint32_t m,
                                              std::span<Ray> out) const noexcept {
    if (m == 0) return;
    const std::size_t needed = static_cast<std::size_t>(m) * m;
    if (out.size() < needed) return;

    const Camera3D& cam = frame.camera;
    const Vector3 forward = NormalizeOr(Sub(cam.target, cam.position), Vector3{ 0.0f, 0.0f, -1.0f });
    const Vector3 right = NormalizeOr(Cross(forward, cam.up), Vector3{ 1.0f, 0.0f, 0.0f });
    const Vector3 up = Cross(right, forward);

    const float tanHalfV = std::tan(cam.fovy * kPi / 180.0f * 0.5f);
    const float tanHalfH = tanHalfV * gcfg_.aspect;

    std::size_t index = 0;
    for (std::uint32_t j = 0; j < m; ++j) {
        const float v = (2.0f * (static_cast<float>(j) + 0.5f) / static_cast<float>(m) - 1.0f) * tanHalfV;
        for (std::uint32_t i = 0; i < m; ++i) {
            const float u = (2.0f * (static_cast<float>(i) + 0.5f) / static_cast<float>(m) - 1.0f) * tanHalfH;
            out[index].position = cam.position;
            out[index].direction = NormalizeOr(Vector3{ forward.x + right.x * u + up.x * v,
                                                        forward.y + right.y * u + up.y * v,
                                                        forward.z + right.z * u + up.z * v },
                                               forward);
            ++index;
        }
    }
}

void PartitionerGradientLabeler::ReserveScratch(GradientScratch& scratch) const {
    const std::size_t cells = layout_.CellCount();
    const std::size_t rayCount = static_cast<std::size_t>(gcfg_.rays) * gcfg_.rays;

    scratch.rays.assign(rayCount, Ray{});
    scratch.segments.assign(cells, CellSegment{});
    scratch.frusta.assign(cells, CellFrustum{});
    scratch.visible.assign(bucket_.ObjectBoxes().size(), 0u);

    // Both scratches are sized for the DEEPEST and WIDEST tree in the bucket,
    // because every slot shares them: sizing per slot would either reallocate
    // mid-pose or degrade silently. The degradation is the dangerous part — an
    // under-reserved stack makes the counted kernels visit the near child only,
    // so the run completes and reports a plausible but WRONG cost. The sizing
    // prototype below carries the bucket's real node count and widest child
    // count, and `IsReservedFor` is what a caller can assert against it.
    CountedTree sizing{};
    sizing.nodes.assign(bucket_.MaxNodeCount(), CountedNode{});
    if (!sizing.nodes.empty()) {
        sizing.nodes[0].childCount = static_cast<std::uint16_t>(bucket_.MaxChildCount());
    }
    scratch.trace.Reserve(sizing);
    scratch.cull.Reserve(sizing, bucket_.ObjectBoxes().size());

    // The union mailbox is its own scratch: sharing the kernel's would lose the
    // union every time a query advances the epoch.
    scratch.unionCull.stamp.assign(bucket_.ObjectBoxes().size(), 0u);
    scratch.unionCull.epoch = 0;
    scratch.unionIds.assign(bucket_.ObjectBoxes().size(), 0u);
    scratch.fullVisible.assign(bucket_.ObjectBoxes().size(), 0u);
}

void PartitionerGradientLabeler::ResizeRecord(GradientPoseRecord& record) const {
    const std::size_t cells = layout_.CellCount();
    const std::size_t slots = bucket_.Size();
    record.counts.assign(cells * slots, CellCounts{});
    record.overhead.assign(cells, CellCounts{});
    record.ray.assign(cells, CellLabel{});
    record.cull.assign(cells, CellLabel{});
}

double PartitionerGradientLabeler::RayCost(const CellCounts& counts,
                                           const CellCounts& overhead) const noexcept {
    return BlockCost(counts, overhead, gcfg_, true);
}

double PartitionerGradientLabeler::CullCost(const CellCounts& counts,
                                            const CellCounts& overhead) const noexcept {
    return BlockCost(counts, overhead, gcfg_, false);
}

void PartitionerGradientLabeler::LabelPose(const LayoutFrame& frame,
                                           std::uint8_t depthLevel,
                                           std::uint8_t lookOffsetIdx,
                                           std::uint16_t lookAzimuthIdx,
                                           std::uint32_t poseId,
                                           GradientPoseRecord& record,
                                           GradientScratch& scratch) const {
    const std::uint32_t cells = layout_.CellCount();
    const std::uint32_t slots = bucket_.Size();

    record.depthLevel = depthLevel;
    record.lookOffsetIdx = lookOffsetIdx;
    record.lookAzimuthIdx = lookAzimuthIdx;
    record.poseId = poseId;
    record.cameraPosition = frame.camera.position;
    record.cameraTarget = frame.camera.target;
    const Vector3 toTarget = Sub(frame.camera.target, frame.camera.position);
    record.distance = std::sqrt(Dot(toTarget, toTarget));

    for (CellCounts& c : record.counts) c = CellCounts{};
    for (CellCounts& o : record.overhead) o = CellCounts{};
    for (CellLabel& l : record.ray) l = CellLabel{};
    for (CellLabel& l : record.cull) l = CellLabel{};
    record.rayRestarts = 0;
    record.cullRestarts = 0;
    record.duplicateVisible = 0;
    record.unionVisible = 0;
    record.fullVisible = 0;
    record.unionMissing = 0;
    record.unionExtra = 0;
    record.rayHitMismatches = 0;

    // Repeat-work bookkeeping (variant C): moves one slot-independent test per
    // restart / duplicate from every slot of a cell to that cell's overhead.
    // It needs every slot to have performed that test, hence the tree check.
    const bool bookRepeats = layout_.ChargesRepeatQueriesAsOverhead() && allSlotsHaveTrees_;

    // Layout dispatch work that no kernel performs, summed over the pose and
    // booked ONCE (on cell 0) — adding it to every cell would charge it
    // `cells` times. A per-pose constant cannot change any cell's argmin.
    TraversalStats rayOverhead{};
    CullStats cullOverhead{};

    // ---- W_ray ---------------------------------------------------------------
    BuildRayGrid(frame, gcfg_.rays, std::span<Ray>(scratch.rays));

    if (slots > 0 && cells > 0) {
        const std::span<const Triangle> tris(triangles_);
        for (const Ray& ray : scratch.rays) {
            layout_.CountOverhead(ray, frame, rayOverhead); // per ray, as the contract says
            const std::uint32_t segmentCount =
                layout_.SegmentRay(ray, frame, std::span<CellSegment>(scratch.segments));

            // Front to back; each segment's tMax is clamped to the closest hit so
            // far, and a segment starting at or beyond it is not traversed (the
            // ray stops at the cell of its first hit; parent plan Stage 2 Item 3).
            // The closest hit is identical for every correct structure, so this
            // clamp never depends on which slot handled an earlier cell.
            float bestT = -1.0f;
            std::uint32_t traversed = 0;
            for (std::uint32_t s = 0; s < segmentCount; ++s) {
                const CellSegment& segment = scratch.segments[s];
                if (segment.cell >= cells) continue;
                float tMax = segment.tMax;
                if (bestT >= 0.0f) {
                    if (bestT <= segment.tMin) continue;
                    if (bestT < tMax) tMax = bestT;
                }
                if (tMax < segment.tMin) continue;

                float segmentHitT = -1.0f;
                bool firstSlot = true;
                for (std::uint32_t slot = 0; slot < slots; ++slot) {
                    const CountedTree* tree = bucket_.Tree(static_cast<std::uint16_t>(slot));
                    if (tree == nullptr) continue;
                    TraversalStats stats{};
                    const nosp::spatial::RayHit hit =
                        TraverseCountedTree<true>(*tree, tris, ray, scratch.trace, &stats,
                                                  segment.tMin, tMax);
                    // Every correct structure finds the same closest hit; a
                    // disagreement is recorded, never silently resolved.
                    if (firstSlot) {
                        segmentHitT = hit.t;
                        firstSlot = false;
                    } else if (hit.t != segmentHitT) {
                        ++record.rayHitMismatches;
                    }
                    CellCounts& out = record.counts[segment.cell * slots + slot];
                    out.rayNodeTests += stats.boxTests;
                    out.rayTriTests += stats.triTests;
                }

                if (bookRepeats && traversed > 0) {
                    // This segment restarted at the root of every slot: that one
                    // root test is the decomposition's, not the structure's.
                    for (std::uint32_t slot = 0; slot < slots; ++slot) {
                        --record.counts[segment.cell * slots + slot].rayNodeTests;
                    }
                    ++record.overhead[segment.cell].rayNodeTests;
                    ++record.rayRestarts;
                }
                ++traversed;
                if (segmentHitT >= 0.0f && (bestT < 0.0f || segmentHitT < bestT)) {
                    bestT = segmentHitT;
                }
            }
        }
    }

    // ---- W_cull --------------------------------------------------------------
    if (slots > 0 && cells > 0) {
        layout_.CellFrusta(frame, std::span<CellFrustum>(scratch.frusta));
        layout_.CountOverhead(frame, cullOverhead);
        BeginCellUnion(scratch.unionCull);
        std::uint32_t unionCount = 0;
        std::uint32_t activeSeen = 0;
        for (std::uint32_t c = 0; c < cells; ++c) {
            const CellFrustum& cellFrustum = scratch.frusta[c];
            if (!cellFrustum.active || cellFrustum.cell >= cells) continue;

            std::uint32_t visibleCount = 0;
            for (std::uint32_t slot = 0; slot < slots; ++slot) {
                const CountedTree* tree = bucket_.Tree(static_cast<std::uint16_t>(slot));
                if (tree == nullptr) continue;
                CullStats stats{};
                QueryCountedTree<true>(*tree, bucket_.ObjectBoxes(), cellFrustum.frustum,
                                       scratch.cull, std::span<std::uint32_t>(scratch.visible),
                                       visibleCount, &stats);
                CellCounts& out = record.counts[cellFrustum.cell * slots + slot];
                out.cullNodeTests += stats.nodeTests;
                out.cullObjectTests += stats.objectTests;
            }

            // The visible set is the same for every slot (oracle parity), so the
            // last slot's answer stands for all of them.
            const std::uint32_t duplicates = AddToCellUnion(
                std::span<const std::uint32_t>(scratch.visible.data(), visibleCount),
                scratch.unionCull, std::span<std::uint32_t>(scratch.unionIds), unionCount);
            record.duplicateVisible += duplicates;

            if (bookRepeats) {
                CellCounts& over = record.overhead[cellFrustum.cell];
                for (std::uint32_t slot = 0; slot < slots; ++slot) {
                    CellCounts& out = record.counts[cellFrustum.cell * slots + slot];
                    // Every slot tested the root once for this cell query, and
                    // object-tested every object it returned.
                    if (activeSeen > 0) --out.cullNodeTests;
                    out.cullObjectTests -= duplicates;
                }
                if (activeSeen > 0) {
                    ++over.cullNodeTests;
                    ++record.cullRestarts;
                }
                over.cullObjectTests += duplicates;
            }
            ++activeSeen;
        }

        // Union vs one query on the full frustum (plan §2 rule 2b): measured,
        // never assumed. Any slot is a correct oracle; slot 0 is used.
        record.unionVisible = unionCount;
        if (const CountedTree* tree = bucket_.Tree(0)) {
            std::uint32_t fullCount = 0;
            QueryCountedTree<false>(*tree, bucket_.ObjectBoxes(), frame.full, scratch.cull,
                                    std::span<std::uint32_t>(scratch.fullVisible), fullCount,
                                    nullptr);
            record.fullVisible = fullCount;
            std::uint32_t missing = 0;
            for (std::uint32_t i = 0; i < fullCount; ++i) {
                const std::uint32_t id = scratch.fullVisible[i];
                if (id >= scratch.unionCull.stamp.size() ||
                    scratch.unionCull.stamp[id] != scratch.unionCull.epoch) {
                    ++missing;
                }
            }
            record.unionMissing = missing;
            record.unionExtra = unionCount - (fullCount - missing);
        }
    }

    // ---- layout dispatch overhead: once per pose, on cell 0 -------------------
    if (cells > 0) {
        record.overhead[0].rayNodeTests += rayOverhead.boxTests;
        record.overhead[0].rayTriTests += rayOverhead.triTests;
        record.overhead[0].cullNodeTests += cullOverhead.nodeTests;
        record.overhead[0].cullObjectTests += cullOverhead.objectTests;
    }

    // ---- per-cell labels ----------------------------------------------------
    for (std::uint32_t c = 0; c < cells; ++c) {
        record.ray[c] = ComputeLabel(record.counts, record.overhead, c, slots, gcfg_, true);
        record.cull[c] = ComputeLabel(record.counts, record.overhead, c, slots, gcfg_, false);
    }
}

} // namespace nosp::spatial
