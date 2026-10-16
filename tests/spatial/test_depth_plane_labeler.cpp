// Tests for the Model 3 depth-and-plane labeler and its `.nospdp` file format
// (backlog `depth-and-plane-predictor`, idea 08). Rows are the plan's Heightened
// Test Protocol entries for this component:
//
//   budget_prefix_property          budget D forces exactly nodes [0, 2^D - 1)
//   label_argmin_with_lambda        D* = argmin_D [C(D)/C_SAH + lambda*planes(D)]
//   depth0_equals_sah               costByBudget[0] IS sahCost, bit-exactly
//   depth1_equals_root_only         budget 1 reproduces the evaluator's root-only best
//   build_with_split_tree_contract  empty == DefaultSAH; root-only == BuildWithSplit;
//                                   degenerate forced node keeps the subtree
//   dataset_roundtrip               write/read is bit-exact, including +infinity
//   dataset_rejects_bad_record      a broken record is refused BEFORE any file exists
//
// Style follows tests/spatial/test_hierarchical_labeler.cpp: self-contained CHECK
// harness, own main(), no raylib FUNCTION calls. Scene-dependent rows use the
// canonical bunny through the shared asset loader and SKIP (loudly, never
// silently passing) when the asset is absent, so the suite is meaningful on a
// full checkout and still runs on a bare one.

#include "nosp/spatial/DepthPlaneAudit.hpp"
#include "nosp/spatial/DepthPlaneDatasetFile.hpp"
#include "nosp/spatial/DepthPlaneLabeler.hpp"
#include "nosp/spatial/SplitConstrainedBuilder.hpp"

#include "nosp/camera/ViewpointMetricProfiler.hpp"
#include "nosp/render/MeshAsset.hpp"
#include "nosp/spatial/OptimalSliceEvaluator.hpp"

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <filesystem>
#include <limits>
#include <string>
#include <vector>

using nosp::spatial::DepthPlaneConfig;
using nosp::spatial::DepthPlaneDatasetFile;
using nosp::spatial::DepthPlaneExportView;
using nosp::spatial::DepthPlaneHeader;
using nosp::spatial::DepthPlaneLabel;
using nosp::spatial::DepthPlaneLabeler;
using nosp::spatial::DepthPlaneNode;
using nosp::spatial::DepthPlaneRecord;
using nosp::spatial::kCandidateCount;
using nosp::spatial::kDepthPlaneBudgetCount;
using nosp::spatial::kDepthPlaneLambdaCount;
using nosp::spatial::kDepthPlaneLambdaGrid;
using nosp::spatial::kDepthPlaneMaxNodes;
using nosp::spatial::PlaneCountForBudget;
using nosp::spatial::SplitConstrainedBuilder;
using nosp::spatial::Triangle;

namespace {

int g_failures = 0;
int g_checks = 0;

#define CHECK(cond)                                                                  \
    do {                                                                             \
        ++g_checks;                                                                  \
        if (!(cond)) {                                                               \
            ++g_failures;                                                            \
            std::fprintf(stderr, "FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond);     \
        }                                                                            \
    } while (0)

// --- fixtures ---------------------------------------------------------------

/// Deterministic two-cluster scene: axis-0 splits are non-trivial, which is what
/// the depth recursion needs in order to expand at all. Mirrors the fixture
/// test_hierarchical_labeler.cpp uses, at a size that keeps the runtime sane.
[[nodiscard]] std::vector<Triangle> SyntheticScene(std::uint32_t count = 256) {
    std::vector<Triangle> tris;
    tris.reserve(count);
    // A minute of thought says the two clusters must be far enough apart that a
    // t in [0.05, 0.95] plane can separate them along X, and each cluster must be
    // large enough that its own AABB is not degenerate (a zero-extent box would
    // give AxisAligned a zero-width slab and a meaningless offset).
    for (std::uint32_t i = 0; i < count; ++i) {
        const float t = static_cast<float>(i) / static_cast<float>(count);
        const float side = (i % 2u == 0u) ? -1.0f : 1.0f;
        const float jitter = 0.35f * std::sin(37.0f * t) ;
        const Vector3 base{ side * 1.2f + 0.1f * jitter, 0.25f * std::cos(11.0f * t),
                            0.25f * std::sin(7.0f * t) };
        const float s = 0.05f;
        Triangle tri{};
        tri.v0 = base;
        tri.v1 = Vector3{ base.x + s, base.y + s, base.z };
        tri.v2 = Vector3{ base.x, base.y + s, base.z + s };
        tris.push_back(tri);
    }
    return tris;
}

[[nodiscard]] Camera3D SyntheticCamera(const BoundingBox& bounds, float radius) {
    Camera3D cam{};
    const Vector3 c{ 0.5f * (bounds.min.x + bounds.max.x),
                     0.5f * (bounds.min.y + bounds.max.y),
                     0.5f * (bounds.min.z + bounds.max.z) };
    cam.position = Vector3{ c.x + radius, c.y + 0.3f * radius, c.z + radius };
    cam.target = c;
    cam.up = Vector3{ 0.0f, 1.0f, 0.0f };
    cam.fovy = 45.0f;
    cam.projection = CAMERA_PERSPECTIVE;
    return cam;
}

/// An all-+infinity cost vector is the EXPECTED content of an unscored node, and
/// it is also the value most likely to be silently mangled by a serializer, so a
/// round-trip test that ignores it would be testing the easy half.
[[nodiscard]] DepthPlaneLabel MakeSyntheticLabel() {
    DepthPlaneLabel label;
    label.valid = true;
    label.sahCost = 1000.0f;
    label.footprint = 0.5f;
    label.appliedDepth = 3;
    label.costByBudget = { 1000.0f, 950.0f, 940.0f,
                           std::numeric_limits<float>::infinity() };
    for (std::uint32_t d = 0; d < kDepthPlaneBudgetCount; ++d) {
        label.planesByBudget[d] = static_cast<std::uint8_t>(PlaneCountForBudget(d));
    }
    for (std::uint32_t s = 0; s < kDepthPlaneMaxNodes; ++s) {
        DepthPlaneNode& n = label.nodes[s];
        n.axis = (s < 6u) ? static_cast<std::int32_t>(s % 3u) : -1;   // slot 6 absent
        n.t = 0.5f + 0.01f * static_cast<float>(s);
        n.cost = 90.0f + static_cast<float>(s);
        n.headroomPct = 1.0f * static_cast<float>(s);
        n.costVector.fill(std::numeric_limits<float>::infinity());
        n.costVector[0] = 1.0f;
    }
    std::uint8_t present = 0;
    for (std::uint32_t s = 0; s < kDepthPlaneMaxNodes; ++s) {
        if (label.nodes[s].Present()) ++present;
    }
    label.nodeCount = present;
    DepthPlaneLabeler::RecomputeBestBudgets(label, kDepthPlaneLambdaGrid);
    return label;
}

// --- rows -------------------------------------------------------------------

void TestPlaneCounts() {
    CHECK(PlaneCountForBudget(0) == 0u);
    CHECK(PlaneCountForBudget(1) == 1u);
    CHECK(PlaneCountForBudget(2) == 3u);
    CHECK(PlaneCountForBudget(3) == 7u);
    // The prefix property is a consequence of this arithmetic: budget D + 1
    // forces every node D forced, plus a whole extra level.
    for (std::uint32_t d = 1; d < kDepthPlaneBudgetCount; ++d) {
        CHECK(PlaneCountForBudget(d) == 2u * PlaneCountForBudget(d - 1) + 1u);
    }
}

/// Budget D's slot prefix [0, 2^D - 1) is ancestor-closed: every forced
/// non-root slot's PARENT is also forced at D, and every slot forced at D - 1
/// is still forced at D. Arithmetic only; the label-level prefix row runs on
/// real bunny labels in TestBunnyReplayPrefixArgmin.
void TestBudgetPrefixProperty() {
    for (std::uint32_t d = 0; d < kDepthPlaneBudgetCount; ++d) {
        const std::uint32_t n = PlaneCountForBudget(d);
        for (std::uint32_t s = 1; s < n; ++s) {
            CHECK((s - 1u) / 2u < n);
        }
        if (d > 0u) {
            CHECK(PlaneCountForBudget(d - 1u) < n);
        }
    }
}

/// D* = argmin over D of [C(D)/C_SAH + lambda * planes(D)], ties to lowest D,
/// checked against an independent brute-force scan. A disagreement here would
/// silently mislabel every training row.
void TestBestBudgetArgmin() {
    DepthPlaneLabel label = MakeSyntheticLabel();
    for (std::uint32_t li = 0; li < kDepthPlaneLambdaCount; ++li) {
        const float lambda = kDepthPlaneLambdaGrid[li];
        std::uint32_t brute = 0;
        float bestObjective = std::numeric_limits<float>::infinity();
        for (std::uint32_t d = 0; d < kDepthPlaneBudgetCount; ++d) {
            const float cost = label.costByBudget[d];
            if (!std::isfinite(cost)) continue;
            const float objective =
                cost / label.sahCost + lambda * static_cast<float>(PlaneCountForBudget(d));
            if (objective < bestObjective) {
                bestObjective = objective;
                brute = d;
            }
        }
        CHECK(label.bestBudgetByLambda[li] == static_cast<std::uint8_t>(brute));
        CHECK(DepthPlaneLabeler::BestBudget(label, lambda) == brute);
    }

    // An unmeasurable baseline must not produce a ratio built on a division by
    // zero: budget 0 is the only defensible answer.
    DepthPlaneLabel zeroSah = MakeSyntheticLabel();
    zeroSah.sahCost = 0.0f;
    CHECK(DepthPlaneLabeler::BestBudget(zeroSah, 0.0f) == 0u);

    // A view with nothing finite measured likewise falls back to budget 0.
    DepthPlaneLabel noCosts = MakeSyntheticLabel();
    noCosts.costByBudget.fill(std::numeric_limits<float>::infinity());
    CHECK(DepthPlaneLabeler::BestBudget(noCosts, 0.0f) == 0u);
}

/// The writer refuses a record that violates the format contract, and leaves no
/// file behind when it does.
void TestDatasetRejectsBadRecord() {
    const std::filesystem::path dir = std::filesystem::temp_directory_path() /
                                      "nosp_dp_test_reject";
    std::error_code ec;
    std::filesystem::create_directories(dir, ec);

    // (a) costByBudget[0] drifting from sahCost.
    {
        DepthPlaneExportView view;
        view.label = MakeSyntheticLabel();
        view.label.costByBudget[0] = view.label.sahCost + 1.0f;
        const std::filesystem::path p = dir / "bad_budget0.nospdp";
        std::string err;
        CHECK(!DepthPlaneDatasetFile::Write(p, { &view, 1 }, 1.0f, 1.2f, &err));
        CHECK(!err.empty());
        CHECK(!std::filesystem::exists(p));   // validated BEFORE the file is opened
    }

    // (b) ancestor-closure violation: slot 3 present while its parent slot 1 is not.
    {
        DepthPlaneExportView view;
        view.label = MakeSyntheticLabel();
        view.label.nodes[1].axis = -1;                 // parent gone
        view.label.nodeCount = static_cast<std::uint8_t>(view.label.nodeCount - 1u);
        const std::filesystem::path p = dir / "bad_closure.nospdp";
        std::string err;
        CHECK(!DepthPlaneDatasetFile::Write(p, { &view, 1 }, 1.0f, 1.2f, &err));
        CHECK(!err.empty());
        CHECK(!std::filesystem::exists(p));
    }

    // (c) nodeCount disagreeing with the actual present slots.
    {
        DepthPlaneExportView view;
        view.label = MakeSyntheticLabel();
        view.label.nodeCount = static_cast<std::uint8_t>(view.label.nodeCount + 1u);
        const std::filesystem::path p = dir / "bad_count.nospdp";
        std::string err;
        CHECK(!DepthPlaneDatasetFile::Write(p, { &view, 1 }, 1.0f, 1.2f, &err));
        CHECK(!err.empty());
    }
}

/// Write -> read must be bit-exact for EVERY float, +infinity included, and a
/// single flipped payload byte must be caught by the CRC rather than parsed.
void TestDatasetRoundTrip() {
    const std::filesystem::path dir = std::filesystem::temp_directory_path() /
                                      "nosp_dp_test_roundtrip";
    std::error_code ec;
    std::filesystem::create_directories(dir, ec);
    const std::filesystem::path p = dir / "roundtrip.nospdp";

    std::vector<DepthPlaneExportView> views(3);
    for (std::uint32_t i = 0; i < views.size(); ++i) {
        views[i].label = MakeSyntheticLabel();
        views[i].label.sahCost = 100.0f + 10.0f * static_cast<float>(i);
        views[i].label.costByBudget[0] = views[i].label.sahCost;
        views[i].pose.viewpointId = i;
        views[i].pose.posX = 0.5f * static_cast<float>(i);
        // One view deliberately carries an unmeasured budget, so the +infinity
        // path is exercised end to end.
        if (i == 1u) views[i].label.costByBudget[3] = std::numeric_limits<float>::infinity();
    }

    std::string err;
    CHECK(DepthPlaneDatasetFile::Write(p, views, 1.0f, 1.2f, &err));
    CHECK(err.empty());

    CHECK(std::filesystem::file_size(p) == 64u + 3u * sizeof(DepthPlaneRecord));

    DepthPlaneHeader header{};
    std::vector<DepthPlaneRecord> records;
    CHECK(DepthPlaneDatasetFile::Read(p, header, records, &err));
    CHECK(err.empty());
    CHECK(records.size() == 3u);
    CHECK(header.recordCount == 3u);
    CHECK(header.candidateCount == kCandidateCount);
    CHECK(header.maxNodes == kDepthPlaneMaxNodes);

    for (std::size_t i = 0; i < records.size(); ++i) {
        const DepthPlaneRecord& r = records[i];
        CHECK(r.pose.viewpointId == i);
        // Bit-exact, not approximately equal: the format's whole determinism
        // claim rests on floats being copied and never recomputed.
        CHECK(std::memcmp(&r.sahCost, &views[i].label.sahCost, sizeof(float)) == 0);
        for (std::uint32_t d = 0; d < kDepthPlaneBudgetCount; ++d) {
            CHECK(std::memcmp(&r.costByBudget[d], &views[i].label.costByBudget[d],
                              sizeof(float)) == 0);
        }
        for (std::uint32_t s = 0; s < kDepthPlaneMaxNodes; ++s) {
            CHECK(r.nodes[s].axis == views[i].label.nodes[s].axis);
            CHECK(std::memcmp(&r.nodes[s].t, &views[i].label.nodes[s].t, sizeof(float)) == 0);
            CHECK(std::memcmp(&r.nodes[s].cost, &views[i].label.nodes[s].cost, sizeof(float)) == 0);
            CHECK(std::memcmp(r.nodes[s].costVector, views[i].label.nodes[s].costVector.data(),
                              sizeof(float) * kCandidateCount) == 0);
        }
    }
    // The unmeasured budget survived as +infinity, not as 0 or a clamp.
    CHECK(std::isinf(records[1].costByBudget[3]));

    // Corrupt one payload byte: the CRC must catch it and refuse the file rather
    // than hand back a silently wrong node table.
    {
        std::vector<char> bytes;
        {
            std::FILE* f = std::fopen(p.string().c_str(), "rb");
            CHECK(f != nullptr);
            if (f != nullptr) {
                std::fseek(f, 0, SEEK_END);
                const long n = std::ftell(f);
                std::fseek(f, 0, SEEK_SET);
                bytes.resize(static_cast<std::size_t>(n));
                const std::size_t got = std::fread(bytes.data(), 1, bytes.size(), f);
                CHECK(got == bytes.size());
                std::fclose(f);
            }
        }
        if (!bytes.empty()) {
            bytes[bytes.size() / 2] = static_cast<char>(bytes[bytes.size() / 2] ^ 0x01);
            std::FILE* f = std::fopen(p.string().c_str(), "wb");
            CHECK(f != nullptr);
            if (f != nullptr) {
                std::fwrite(bytes.data(), 1, bytes.size(), f);
                std::fclose(f);
            }
            DepthPlaneHeader h2{};
            std::vector<DepthPlaneRecord> r2;
            std::string err2;
            CHECK(!DepthPlaneDatasetFile::Read(p, h2, r2, &err2));
            CHECK(!err2.empty());
            CHECK(r2.empty());
        }
    }
    std::filesystem::remove(p, ec);
}

/// BuildWithSplitTree's pinned equivalences, on a synthetic scene so this row
/// never depends on the mesh asset being present.
void TestBuildWithSplitTreeContract() {
    const std::vector<Triangle> scene = SyntheticScene(256);
    const nosp::spatial::BuildConfig cfg{};
    const std::uint32_t n = static_cast<std::uint32_t>(scene.size());

    // (a) An empty table IS BuildDefaultSAH -- not merely equivalent in cost.
    {
        nosp::spatial::BuildArena arenaA;
        nosp::spatial::BuildArena arenaB;
        const auto sah = SplitConstrainedBuilder::BuildDefaultSAH(scene, cfg, arenaA);
        const auto tree = SplitConstrainedBuilder::BuildWithSplitTree(
            scene, std::span<const SplitConstrainedBuilder::PlaneNode>{}, cfg, arenaB);
        CHECK(sah.nodes.size() == tree.nodes.size());
        if (sah.nodes.size() == tree.nodes.size()) {
            CHECK(std::memcmp(sah.nodes.data(), tree.nodes.data(),
                              sah.nodes.size() * sizeof(nosp::spatial::BvhNode)) == 0);
            CHECK(sah.primIndices == tree.primIndices);
        }
    }

    // (b) An all-inactive table is also BuildDefaultSAH.
    {
        std::array<SplitConstrainedBuilder::PlaneNode, kDepthPlaneMaxNodes> inactive{};
        nosp::spatial::BuildArena arenaA;
        nosp::spatial::BuildArena arenaB;
        const auto sah = SplitConstrainedBuilder::BuildDefaultSAH(scene, cfg, arenaA);
        const auto tree = SplitConstrainedBuilder::BuildWithSplitTree(scene, inactive, cfg, arenaB);
        CHECK(sah.nodes.size() == tree.nodes.size());
        if (sah.nodes.size() == tree.nodes.size()) {
            CHECK(std::memcmp(sah.nodes.data(), tree.nodes.data(),
                              sah.nodes.size() * sizeof(nosp::spatial::BvhNode)) == 0);
        }
    }

    // (c) Root-only through the TREE path equals root-only through the ROOT path.
    // This is the structural parity the plan's height-1 row asserts, and it holds
    // by construction because the tree path routes the root through the same
    // forced branch -- but "by construction" is exactly the kind of claim that
    // stops being true after a refactor, so it is pinned here.
    {
        const BoundingBox bounds = nosp::spatial::OptimalSliceEvaluator::ComputeSceneBounds(scene);
        const nosp::spatial::SplitPlane root =
            nosp::spatial::SplitPlane::AxisAligned(0, bounds, 0.5f);

        std::array<SplitConstrainedBuilder::PlaneNode, kDepthPlaneMaxNodes> one{};
        one[0] = SplitConstrainedBuilder::PlaneNode{ 0, 0.5f, true };

        nosp::spatial::BuildArena arenaA;
        nosp::spatial::BuildArena arenaB;
        const auto viaRoot = SplitConstrainedBuilder::BuildWithSplit(scene, root, cfg, arenaA);
        const auto viaTree = SplitConstrainedBuilder::BuildWithSplitTree(scene, one, cfg, arenaB);
        CHECK(viaRoot.nodes.size() == viaTree.nodes.size());
        if (viaRoot.nodes.size() == viaTree.nodes.size()) {
            CHECK(std::memcmp(viaRoot.nodes.data(), viaTree.nodes.data(),
                              viaRoot.nodes.size() * sizeof(nosp::spatial::BvhNode)) == 0);
        }
    }

    // (d) Regardless of how many nodes are forced, every input triangle appears
    // exactly once across the leaves -- the R7 contract. A forced node that
    // duplicated or dropped primitives would still produce a plausible-looking
    // tree, which is why this is checked rather than assumed.
    for (std::uint32_t budget = 0; budget < kDepthPlaneBudgetCount; ++budget) {
        std::array<SplitConstrainedBuilder::PlaneNode, kDepthPlaneMaxNodes> planes{};
        const std::uint32_t slotCount = PlaneCountForBudget(budget);
        for (std::uint32_t s = 0; s < slotCount; ++s) {
            planes[s] = SplitConstrainedBuilder::PlaneNode{
                static_cast<int>(s % 3u), 0.5f, true };
        }
        nosp::spatial::BuildArena arena;
        const auto bvh = SplitConstrainedBuilder::BuildWithSplitTree(scene, planes, cfg, arena);

        std::vector<std::uint32_t> seen(n, 0u);
        std::size_t leafTotal = 0;
        for (const auto& node : bvh.nodes) {
            if (node.count == 0u) continue;
            leafTotal += node.count;
            for (std::uint32_t k = 0; k < node.count; ++k) {
                const std::uint32_t idx = bvh.primIndices[node.leftOrFirst + k];
                CHECK(idx < n);
                if (idx < n) ++seen[idx];
            }
        }
        CHECK(leafTotal == n);
        for (std::uint32_t i = 0; i < n; ++i) CHECK(seen[i] == 1u);
    }

    // (e) Explicit-plane node kind (multi-level-mixed-family-labels): a
    // root-only explicit node equals BuildWithSplit with the same plane.
    const Vector3 nrm{ 0.48f, 0.6f, 0.64f }; // unit: 0.2304 + 0.36 + 0.4096 = 1
    {
        double lo = INFINITY, hi = -INFINITY;
        for (const Triangle& tr : scene) {
            const double cx = (double(tr.v0.x) + tr.v1.x + tr.v2.x) / 3.0;
            const double cy = (double(tr.v0.y) + tr.v1.y + tr.v2.y) / 3.0;
            const double cz = (double(tr.v0.z) + tr.v1.z + tr.v2.z) / 3.0;
            const double p = cx * nrm.x + cy * nrm.y + cz * nrm.z;
            lo = std::min(lo, p);
            hi = std::max(hi, p);
        }
        const nosp::spatial::SplitPlane root =
            nosp::spatial::SplitPlane::Oriented(nrm, float(lo + 0.4 * (hi - lo)));
        std::array<SplitConstrainedBuilder::PlaneNode, kDepthPlaneMaxNodes> one{};
        one[0] = SplitConstrainedBuilder::PlaneNode{ SplitConstrainedBuilder::kOrientedAxis, 0.5f, true, nrm, root.d };
        nosp::spatial::BuildArena arenaA;
        nosp::spatial::BuildArena arenaB;
        const auto viaRoot = SplitConstrainedBuilder::BuildWithSplit(scene, root, cfg, arenaA);
        const auto viaTree = SplitConstrainedBuilder::BuildWithSplitTree(scene, one, cfg, arenaB);
        CHECK(viaRoot.nodes.size() == viaTree.nodes.size());
        if (viaRoot.nodes.size() == viaTree.nodes.size()) {
            CHECK(std::memcmp(viaRoot.nodes.data(), viaTree.nodes.data(),
                              viaRoot.nodes.size() * sizeof(nosp::spatial::BvhNode)) == 0);
            CHECK(viaRoot.primIndices == viaTree.primIndices);
        }
        // and it is not the default tree (the forcing took effect)
        nosp::spatial::BuildArena arenaC;
        const auto sah = SplitConstrainedBuilder::BuildDefaultSAH(scene, cfg, arenaC);
        CHECK(sah.primIndices != viaTree.primIndices);
    }

    // (f) An explicit node with a zero normal is inactive -> BuildDefaultSAH.
    {
        std::array<SplitConstrainedBuilder::PlaneNode, kDepthPlaneMaxNodes> zero{};
        zero[0] = SplitConstrainedBuilder::PlaneNode{ SplitConstrainedBuilder::kOrientedAxis, 0.5f, true,
                                                      Vector3{ 0.0f, 0.0f, 0.0f } };
        CHECK(!zero[0].Active());
        nosp::spatial::BuildArena arenaA;
        nosp::spatial::BuildArena arenaB;
        const auto sah = SplitConstrainedBuilder::BuildDefaultSAH(scene, cfg, arenaA);
        const auto tree = SplitConstrainedBuilder::BuildWithSplitTree(scene, zero, cfg, arenaB);
        CHECK(sah.nodes.size() == tree.nodes.size() && sah.primIndices == tree.primIndices);
    }

    // (g) R7 with explicit nodes at every forced slot (mixed with axis nodes; a
    // fixed d is one-sided for many nodes, which exercises the SAH fallback).
    for (std::uint32_t budget = 0; budget < kDepthPlaneBudgetCount; ++budget) {
        std::array<SplitConstrainedBuilder::PlaneNode, kDepthPlaneMaxNodes> planes{};
        const std::uint32_t slotCount = PlaneCountForBudget(budget);
        for (std::uint32_t s = 0; s < slotCount; ++s) {
            planes[s] = (s % 2u == 0u)
                            ? SplitConstrainedBuilder::PlaneNode{ SplitConstrainedBuilder::kOrientedAxis, 0.5f, true, nrm, 0.0f }
                            : SplitConstrainedBuilder::PlaneNode{ static_cast<int>(s % 3u), 0.5f, true };
        }
        nosp::spatial::BuildArena arena;
        const auto bvh = SplitConstrainedBuilder::BuildWithSplitTree(scene, planes, cfg, arena);
        std::vector<std::uint32_t> seen(n, 0u);
        std::size_t leafTotal = 0;
        for (const auto& node : bvh.nodes) {
            if (node.count == 0u) continue;
            leafTotal += node.count;
            for (std::uint32_t k = 0; k < node.count; ++k) {
                const std::uint32_t idx = bvh.primIndices[node.leftOrFirst + k];
                if (idx < n) ++seen[idx];
            }
        }
        CHECK(leafTotal == n);
        std::uint32_t bad = 0;
        for (std::uint32_t i = 0; i < n; ++i) bad += (seen[i] != 1u);
        CHECK(bad == 0);
    }
    std::printf("BuildWithSplitTree explicit-plane nodes: root parity with BuildWithSplit, zero-normal inactive, "
                "R7 over every budget with mixed explicit/axis nodes\n");
}

/// Labeler rows on the canonical bunny: the budget ladder must reproduce the SAH
/// baseline at D = 0 and the evaluator's root-only optimum at D = 1.
///
/// SKIPS (with a loud notice, no pass recorded) when the asset is missing: a
/// silent skip would let this suite report green on a bare checkout while never
/// having measured anything.
void TestLabelerOnBunny() {
    const std::string path = nosp::render::ResolveBunnyAssetPath();
    if (path.empty()) {
        std::fprintf(stderr,
                     "SKIP TestLabelerOnBunny: canonical bunny asset not found (%s); "
                     "run scripts/setup_dependencies.ps1 for the full suite\n",
                     nosp::render::kBunnyAssetRelativePath);
        return;
    }
    const nosp::render::MeshLoadResult loaded = nosp::render::LoadObjMesh(path);
    if (!loaded.ok || loaded.mesh.Empty()) {
        std::fprintf(stderr, "SKIP TestLabelerOnBunny: could not load/parse %s\n", path.c_str());
        return;
    }
    const std::vector<Triangle>& scene = loaded.mesh.triangles;
    const BoundingBox bounds = loaded.mesh.bounds;
    const Camera3D camera = SyntheticCamera(bounds, 2.5f * loaded.mesh.BoundingRadius());

    DepthPlaneConfig cfg{};
    cfg.maxBudget = 3;
    cfg.evaluator.rayGridResolution = 16;   // small: this row is about correctness

    const DepthPlaneLabel label = DepthPlaneLabeler::LabelViewpoint(scene, camera, cfg);
    CHECK(label.valid);
    if (!label.valid) return;

    // depth0_equals_sah: bit-exact, because budget 0 IS BuildDefaultSAH and the
    // writer refuses any record where the two differ.
    CHECK(std::memcmp(&label.costByBudget[0], &label.sahCost, sizeof(float)) == 0);

    // Every budget is either measured (finite) or explicitly unmeasured (+inf);
    // nothing in between, and never a silent 0.
    for (std::uint32_t d = 0; d < kDepthPlaneBudgetCount; ++d) {
        CHECK(std::isfinite(label.costByBudget[d]) || std::isinf(label.costByBudget[d]));
        CHECK(label.planesByBudget[d] == PlaneCountForBudget(d));
    }
    CHECK(label.costByBudget[0] > 0.0f);

    // The node table must be ancestor-closed, which is what makes a forced plane
    // replayable: it is always resolved under the same forced ancestors the
    // labeler measured.
    for (std::uint32_t s = 1; s < kDepthPlaneMaxNodes; ++s) {
        if (label.nodes[s].Present()) {
            CHECK(label.nodes[(s - 1u) / 2u].Present());
        }
    }
    // nodeCount is the COUNT of present slots, not a prefix length.
    std::uint8_t present = 0;
    for (std::uint32_t s = 0; s < kDepthPlaneMaxNodes; ++s) {
        if (label.nodes[s].Present()) ++present;
    }
    CHECK(label.nodeCount == present);

    // depth1_equals_root_only: the labeler's root plane is the evaluator's
    // argmin over the frozen 153-candidate sweep, so the two must agree on both
    // the plane and the cost. A drift here would mean the label is not the
    // optimum it claims to be.
    std::vector<Ray> rays;
    nosp::camera::ViewpointMetricProfiler::GenerateRayGrid(
        camera, cfg.evaluator.rayGridResolution, cfg.evaluator.aspectRatio, rays, 0);
    std::vector<nosp::spatial::RayHit> hits(rays.size());
    std::vector<std::uint32_t> indices(scene.size());
    nosp::spatial::BuildArena arena;
    nosp::spatial::EvaluatorConfig eval = cfg.evaluator;    eval.viewDepthSteps = 0;
    eval.minTriangleRatio = cfg.labeler.minTriangleRatio;
    const nosp::spatial::EvaluationResult result =
        nosp::spatial::OptimalSliceEvaluator::EvaluateViewpointWithCachedRays(
            scene, camera, bounds, rays, hits, indices, arena, eval);

    if (result.bestSplit.valid && label.nodes[0].Present()) {
        CHECK(label.nodes[0].axis == result.bestSplit.axis);
        CHECK(std::fabs(label.nodes[0].t - result.bestSplit.offset) < 1e-6f);
        // Cost equality holds because budget 1 forces exactly this plane through
        // BuildWithSplitTree, which must reproduce BuildWithSplit's root partition.
        // Plan HTP: "budget 1 cost == the root-only best cost EXACTLY".
        CHECK(std::memcmp(&label.costByBudget[1], &result.bestSplit.cost, sizeof(float)) == 0);
    }

    // Deeper budgets are allowed to be WORSE than budget 1 -- that is the whole
    // point of the audit -- so no monotonicity is asserted here. What IS asserted
    // is that the ladder is a real measurement rather than a repeat: at least one
    // budget must differ from budget 1 on this scene, or the labeler is not
    // actually varying the tree.
    bool anyDiffers = false;
    for (std::uint32_t d = 2; d < kDepthPlaneBudgetCount; ++d) {
        if (std::fabs(label.costByBudget[d] - label.costByBudget[1]) > 1e-6f) anyDiffers = true;
    }
    CHECK(anyDiffers);
}

/// Tight AABB and primitive count of the subtree rooted at BVH node \p root.
void SubtreeTriangles(const nosp::spatial::FlatBVH& bvh, std::span<const Triangle> scene,
                      std::uint32_t root, BoundingBox& box, std::uint32_t& count) {
    box.min = Vector3{ std::numeric_limits<float>::infinity(),
                       std::numeric_limits<float>::infinity(),
                       std::numeric_limits<float>::infinity() };
    box.max = Vector3{ -box.min.x, -box.min.y, -box.min.z };
    count = 0;
    std::vector<std::uint32_t> stack{ root };
    while (!stack.empty()) {
        const nosp::spatial::BvhNode& node = bvh.nodes[stack.back()];
        stack.pop_back();
        if (node.count == 0u) {
            stack.push_back(node.leftOrFirst);
            stack.push_back(node.leftOrFirst + 1u);
            continue;
        }
        for (std::uint32_t k = 0; k < node.count; ++k) {
            const Triangle& t = scene[bvh.primIndices[node.leftOrFirst + k]];
            for (const Vector3& v : { t.v0, t.v1, t.v2 }) {
                box.min = Vector3{ std::min(box.min.x, v.x), std::min(box.min.y, v.y),
                                   std::min(box.min.z, v.z) };
                box.max = Vector3{ std::max(box.max.x, v.x), std::max(box.max.y, v.y),
                                   std::max(box.max.z, v.z) };
            }
            ++count;
        }
    }
}

[[nodiscard]] bool SameBox(const BoundingBox& a, const BoundingBox& b) {
    const float tol = 1e-5f;
    return std::fabs(a.min.x - b.min.x) <= tol && std::fabs(a.min.y - b.min.y) <= tol &&
           std::fabs(a.min.z - b.min.z) <= tol && std::fabs(a.max.x - b.max.x) <= tol &&
           std::fabs(a.max.y - b.max.y) <= tol && std::fabs(a.max.z - b.max.z) <= tol;
}

/// HTP rows on REAL labels: 16 bunny directions x 4 distance shells = 64 views.
///   replay (audit B1/W3): at D = 2 the builder's root children own exactly the
///     triangles the labeler measured slots 1 and 2 on (same tight box, same
///     count). Mapping labeler child order instead of geometric side would put
///     each child's plane on its sibling -- that shipped once, green.
///   budget_prefix_property: the active PlaneNode set at D is a subset of D + 1's
///     with identical (axis, t).
///   label_argmin_with_lambda: bestBudgetByLambda == brute argmin on every view.
void TestBunnyReplayPrefixArgmin() {
    const std::string path = nosp::render::ResolveBunnyAssetPath();
    if (path.empty()) {
        std::fprintf(stderr, "SKIP TestBunnyReplayPrefixArgmin: bunny asset not found (%s)\n",
                     nosp::render::kBunnyAssetRelativePath);
        return;
    }
    const nosp::render::MeshLoadResult loaded = nosp::render::LoadObjMesh(path);
    if (!loaded.ok || loaded.mesh.Empty()) {
        std::fprintf(stderr, "SKIP TestBunnyReplayPrefixArgmin: could not load %s\n", path.c_str());
        return;
    }
    const std::vector<Triangle>& scene = loaded.mesh.triangles;
    const BoundingBox b = loaded.mesh.bounds;
    const Vector3 c{ 0.5f * (b.min.x + b.max.x), 0.5f * (b.min.y + b.max.y),
                     0.5f * (b.min.z + b.max.z) };
    const float baseRadius = 2.5f * loaded.mesh.BoundingRadius();

    DepthPlaneConfig cfg{};
    cfg.maxBudget = 3;
    cfg.evaluator.rayGridResolution = 16;

    constexpr int kDirections = 16;
    constexpr float kShells[] = { 0.6f, 1.0f, 2.0f, 4.0f };
    int replayChecked = 0;
    for (const float shell : kShells) {
        for (int i = 0; i < kDirections; ++i) {
            const float y = 1.0f - 2.0f * (static_cast<float>(i) + 0.5f) / kDirections;
            const float r = std::sqrt(1.0f - y * y);
            const float phi = 2.39996323f * static_cast<float>(i);
            const float dist = shell * baseRadius;
            Camera3D cam{};
            cam.position = Vector3{ c.x + dist * r * std::cos(phi), c.y + dist * y,
                                    c.z + dist * r * std::sin(phi) };
            cam.target = c;
            cam.up = std::fabs(y) > 0.99f ? Vector3{ 1.0f, 0.0f, 0.0f } : Vector3{ 0.0f, 1.0f, 0.0f };
            cam.fovy = 45.0f;
            cam.projection = CAMERA_PERSPECTIVE;

            const DepthPlaneLabel label = DepthPlaneLabeler::LabelViewpoint(scene, cam, cfg);
            CHECK(label.valid);
            if (!label.valid) continue;

            // label_argmin_with_lambda, against an independent scan.
            for (std::uint32_t li = 0; li < kDepthPlaneLambdaCount; ++li) {
                std::uint32_t brute = 0;
                float bestObjective = std::numeric_limits<float>::infinity();
                for (std::uint32_t d = 0; d < kDepthPlaneBudgetCount; ++d) {
                    if (!std::isfinite(label.costByBudget[d])) continue;
                    const float objective = label.costByBudget[d] / label.sahCost +
                        kDepthPlaneLambdaGrid[li] * static_cast<float>(PlaneCountForBudget(d));
                    if (objective < bestObjective) { bestObjective = objective; brute = d; }
                }
                CHECK(label.bestBudgetByLambda[li] == static_cast<std::uint8_t>(brute));
            }

            // budget_prefix_property on the tables the labeler actually builds.
            std::array<std::array<SplitConstrainedBuilder::PlaneNode, kDepthPlaneMaxNodes>,
                       kDepthPlaneBudgetCount> tables{};
            for (std::uint32_t d = 0; d < kDepthPlaneBudgetCount; ++d) {
                for (std::uint32_t s = 0; s < kDepthPlaneMaxNodes; ++s) {
                    const DepthPlaneNode& n = label.nodes[s];
                    tables[d][s] = SplitConstrainedBuilder::PlaneNode{
                        n.axis, n.t, s < PlaneCountForBudget(d) && n.Present() };
                }
            }
            for (std::uint32_t d = 0; d + 1u < kDepthPlaneBudgetCount; ++d) {
                for (std::uint32_t s = 0; s < kDepthPlaneMaxNodes; ++s) {
                    if (!tables[d][s].Active()) continue;
                    CHECK(tables[d + 1u][s].Active());
                    CHECK(tables[d + 1u][s].axis == tables[d][s].axis);
                    CHECK(tables[d + 1u][s].t == tables[d][s].t);
                }
            }

            // Replay: slot 1 / slot 2 are the root's left / right BVH children.
            if (!(label.nodes[1].Present() && label.nodes[2].Present())) continue;
            nosp::spatial::BuildArena arena;
            const nosp::spatial::FlatBVH bvh =
                SplitConstrainedBuilder::BuildWithSplitTree(scene, tables[2], cfg.build, arena);
            CHECK(nosp::spatial::HasUsableRoot(bvh));
            if (!nosp::spatial::HasUsableRoot(bvh)) continue;
            for (std::uint32_t side = 0; side < 2u; ++side) {
                BoundingBox box{};
                std::uint32_t count = 0;
                SubtreeTriangles(bvh, scene, bvh.nodes[0].leftOrFirst + side, box, count);
                const DepthPlaneNode& labelled = label.nodes[1u + side];
                CHECK(count == labelled.triCount);
                CHECK(SameBox(box, labelled.bounds));
            }
            ++replayChecked;
        }
    }
    // The replay row must actually have run, or it proves nothing.
    CHECK(replayChecked > 0);
    std::printf("bunny replay/prefix/argmin: %d views with both D=2 children replay-checked\n",
                replayChecked);
}

/// Audit gain is like-for-like at every lambda (audit B2): identical views give
/// zero gain, and a hand-computed heterogeneous case gives its exact gain.
void TestAuditLambdaConsistency() {
    const auto makeRecord = [](float c0, float c1, float c2, float c3) {
        DepthPlaneRecord r{};
        r.sahCost = 1.0f;
        r.costByBudget[0] = c0; r.costByBudget[1] = c1;
        r.costByBudget[2] = c2; r.costByBudget[3] = c3;
        return r;
    };
    const nosp::spatial::AuditConfig cfg{};

    // (a) Two identical views: per-view choice cannot beat a fixed depth.
    {
        const std::vector<DepthPlaneRecord> recs{ makeRecord(1.0f, 0.98f, 0.97f, 0.95f),
                                                  makeRecord(1.0f, 0.98f, 0.97f, 0.95f) };
        const auto rep = nosp::spatial::AuditDepthPlanes(recs, cfg, false);
        CHECK(rep.pooledRows.size() == kDepthPlaneLambdaCount);
        for (const auto& row : rep.pooledRows) CHECK(std::fabs(row.gainPct) < 1e-4);
    }
    // (b) View A wants D1, view B wants D3.
    //   lambda 0:     oracle (0.90 + 0.90)/2 = 0.90; fixed D1 = 0.95        -> 5.0
    //   lambda 0.005: oracle (0.905 + 0.935)/2 = 0.92; fixed D1 0.95+0.005 -> 3.5
    {
        const std::vector<DepthPlaneRecord> recs{ makeRecord(1.0f, 0.90f, 1.0f, 1.0f),
                                                  makeRecord(1.0f, 1.0f, 1.0f, 0.90f) };
        const auto rep = nosp::spatial::AuditDepthPlanes(recs, cfg, false);
        CHECK(rep.pooledRows.size() == kDepthPlaneLambdaCount);
        if (rep.pooledRows.size() == kDepthPlaneLambdaCount) {
            CHECK(std::fabs(rep.pooledRows[0].gainPct - 5.0) < 1e-3);
            CHECK(rep.pooledRows[4].bestFixedDepth == 1u);
            CHECK(std::fabs(rep.pooledRows[4].gainPct - 3.5) < 1e-3);
        }
    }
}

} // namespace

int main() {
    TestPlaneCounts();
    TestBudgetPrefixProperty();
    TestBestBudgetArgmin();
    TestDatasetRejectsBadRecord();
    TestDatasetRoundTrip();
    TestBuildWithSplitTreeContract();
    TestLabelerOnBunny();
    TestBunnyReplayPrefixArgmin();
    TestAuditLambdaConsistency();

    std::printf("depth_plane_labeler: %d checks, %d failures\n", g_checks, g_failures);
    return g_failures == 0 ? 0 : 1;
}
