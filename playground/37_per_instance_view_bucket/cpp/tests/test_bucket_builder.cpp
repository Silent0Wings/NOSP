// Per-Instance View Bucket (idea 37), Stage 3 Item 1: the bucket build, its determinism, rebuild and parity.
#include "NoAllocTestHarness.hpp"
#include "PivbTestMesh.hpp"
#include "nosp/pivb/InstanceRef.hpp"
#include "nosp/pivb/SharedBucket.hpp"
#include "nosp/pivb/ViewWorkload.hpp"

#include <cstdio>
#include <string>
#include <vector>

using namespace nosp;
using namespace nosp::pivb;

PIVB_TEST_PREAMBLE

int main() {
    const std::vector<spatial::Triangle> tris = testing::MakeLumpySphere();
    const BucketBuildConfig cfg = testing::SmallBuildConfig();
    std::string err;

    SharedBucket a, b;
    BucketBuildReport ra, rb;
    CHECK(BuildBucket(tris, cfg, a, ra, err));
    CHECK(BuildBucket(tris, cfg, b, rb, err));
    const std::string ja = BucketJsonText(cfg, a, ra), jb = BucketJsonText(cfg, b, rb);

    // ---- determinism ----
    CHECK(ja == jb);
    CHECK(ViewTableCsv(ra.table) == ViewTableCsv(rb.table));

    // ---- shape: every variant indexes the same triangles ----
    CHECK(a.localTris.size() == tris.size());
    CHECK(a.localTriBoxes.size() == tris.size());
    std::vector<std::uint8_t> seen(tris.size());
    for (std::uint32_t k = 0; k < kVariantCount; ++k) {
        CHECK(!a.variants[k].nodes.empty());
        std::fill(seen.begin(), seen.end(), std::uint8_t(0));
        for (const std::uint32_t p : a.variants[k].primIndices) {
            CHECK(p < tris.size());
            if (p < tris.size()) seen[p] = 1;
        }
        std::size_t covered = 0;
        for (const std::uint8_t s : seen) covered += s;
        CHECK(covered == tris.size());
        CHECK(ra.rows[k].searched.size() == 12);   // 3 + 3 * 3 candidates
        CHECK(std::isfinite(ra.rows[k].rayComposite) && ra.rows[k].rayComposite > 0.0);
        CHECK(ra.rows[k].staticRay > 0.0);
    }
    CHECK(ra.table.directions.size() == cfg.viewDirections);
    CHECK(ra.analysis.bestSingleVariant < kVariantCount);
    CHECK(a.bestSingleVariant == ra.analysis.bestSingleVariant);
    // Off-centre fixture: the local centre is the bounds' centre, not the origin.
    CHECK(std::fabs(a.localCentre.x - BoxCentre(a.localBounds).x) == 0.0f);
    CHECK(std::fabs(a.localCentre.x) > 0.05f);

    // ---- every variant has parity with brute force, and the check is not vacuous ----
    CHECK(ra.parity.rayChecks > 0);
    CHECK(ra.parity.Full());
    CHECK(ra.parity.rayHits > 0);
    CHECK(ra.parity.cullChecks == 2 * kVariantCount * cfg.radiusScale.size());

    // ---- the parity check can fail: a tree missing a triangle ----
    {
        SharedBucket broken = a;
        broken.variants[3].primIndices.assign(broken.variants[3].primIndices.size(), 0u);
        BucketParity p;
        CHECK(CheckBucketParity(broken, cfg.gridM, cfg.radiusScale, cfg.parityRayStride, p, err));
        CHECK(!p.Full());
    }

    // ---- round trip: the rebuild reproduces each stored score and the trees ----
    BucketParamsFile params;
    CHECK(ParseBucketJson(ja, params, err));
    CHECK(params.meshSha256 == "test");
    CHECK(params.triangles == tris.size());
    CHECK(params.gridM == cfg.gridM);
    CHECK(params.bestSingleVariant == a.bestSingleVariant);
    SharedBucket rebuilt;
    CHECK(RebuildBucketFromParams(tris, params, rebuilt, err));
    for (std::uint32_t k = 0; k < kVariantCount; ++k) {
        CHECK(params.rayComposite[k] == ra.rows[k].rayComposite);
        CHECK(params.cosKeep[k] == a.cosKeep[k]);
        CHECK(rebuilt.cosKeep[k] == a.cosKeep[k]);
        CHECK(rebuilt.variants[k].nodes.size() == a.variants[k].nodes.size());
        CHECK(rebuilt.variants[k].primIndices == a.variants[k].primIndices);
    }
    CHECK(rebuilt.PartitionBytes() == a.PartitionBytes());
    CHECK(rebuilt.bestSingleVariant == a.bestSingleVariant);

    // A tampered score, or another mesh, is refused.
    {
        BucketParamsFile tampered = params;
        tampered.rayComposite[2] *= 1.001;
        SharedBucket out;
        err.clear();
        CHECK(!RebuildBucketFromParams(tris, tampered, out, err));
        CHECK(!err.empty());
        std::vector<spatial::Triangle> fewer(tris.begin(), tris.end() - 1);
        CHECK(!RebuildBucketFromParams(fewer, params, out, err));
        CHECK(!ParseBucketJson("{\"schema\": \"other\"}", params, err));
        CHECK(!ParseBucketJson("not json", params, err));
    }

    // ---- bucket bytes do not depend on instance count, and instances hold no partition data ----
    {
        const std::size_t before = a.PartitionBytes();
        std::vector<InstanceRef> many(1024);
        for (InstanceRef& inst : many) inst.bucket = &a;
        CHECK(a.PartitionBytes() == before);
        std::size_t sum = 0;
        for (const spatial::CountedTree& t : a.variants) sum += TreeBytes(t);
        CHECK(sum == before);
    }

    // ---- a refused candidate never wins ----
    {
        // Nearly every triangle sits in a small cluster, with one far triangle along the diagonal: on each axis every
        // searched forced root (t 0.23, 0.5, 0.77) leaves one side below the 5 % guard, so those candidates are refused.
        std::vector<spatial::Triangle> skewed = testing::MakeLumpySphere(12, 16, {0.0f, 0.0f, 0.0f});
        skewed.push_back({{30.0f, 30.0f, 30.0f}, {30.5f, 30.0f, 30.0f}, {30.0f, 30.5f, 30.0f}});
        SharedBucket s;
        BucketBuildReport rs;
        BucketBuildConfig small = cfg;
        small.parityRayStride = 16;
        CHECK(BuildBucket(skewed, small, s, rs, err));
        CHECK(rs.refusedCandidates > 0);
        for (std::uint32_t k = 0; k < kVariantCount; ++k) {
            bool anyRefused = false, winnerFound = false;
            for (const dsb::DsbCandidateCost& c : rs.rows[k].searched) {
                if (c.refused) {
                    anyRefused = true;
                    CHECK(c.candidateId != rs.rows[k].candidateId);
                    for (const std::uint32_t tie : rs.rows[k].ties) CHECK(c.candidateId != tie);
                }
                if (c.candidateId == rs.rows[k].candidateId) winnerFound = !c.refused;
            }
            CHECK(anyRefused);
            CHECK(winnerFound);
        }
        // A refused row is stored without a cost, and the file still parses.
        const std::string js = BucketJsonText(small, s, rs);
        CHECK(js.find("\"refused\": true") != std::string::npos);
        CHECK(js.find("\"ray\": null") != std::string::npos);
        BucketParamsFile ps;
        CHECK(ParseBucketJson(js, ps, err));
    }

    // ---- refusals ----
    {
        SharedBucket out;
        BucketBuildReport r;
        err.clear();
        CHECK(!BuildBucket({}, cfg, out, r, err));
        CHECK(!err.empty());
        BucketBuildConfig badGrid = cfg;
        badGrid.gridM = 8;
        CHECK(!BuildBucket(tris, badGrid, out, r, err));
    }

    std::printf("pivb_bucket_builder: %d checks, %d failures\n", g_checks, g_fail);
    return g_fail ? 1 : 0;
}
