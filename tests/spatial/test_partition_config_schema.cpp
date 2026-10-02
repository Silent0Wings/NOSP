#include "nosp/spatial/PartitionConfigSchema.hpp"

#include <cmath>
#include <cstdio>
#include <limits>

using namespace nosp::spatial;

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

void TestDefaultConfiguration() {
    PartitionConfig cfg{};
    CHECK(cfg.bucketSize == 8);
    CHECK(cfg.maxDepth == 12);
    CHECK(cfg.binCount == 16);
    CHECK(cfg.traversalCost == 1.0f);
    CHECK(cfg.intersectionCost == 1.2f);
    CHECK(cfg.loosenessFactor == 1.0f);
    CHECK(cfg.spatialSplitAlpha == 0.5f);
    CHECK(cfg.splitAngleRadians == 0.0f);

    ValidationResult res = PartitionConfigSchema::Validate(cfg);
    CHECK(res.valid);
    CHECK(res.errorMessage.empty());

    std::printf("test_default_configuration: default values valid (PASS)\n");
}

void TestBoundaryValidation() {
    PartitionConfig cfg{};

    // Lower boundaries
    cfg.bucketSize = 1;
    cfg.maxDepth = 1;
    cfg.binCount = 2;
    cfg.loosenessFactor = 1.0f;
    cfg.spatialSplitAlpha = 0.0f;
    CHECK(PartitionConfigSchema::Validate(cfg).valid);

    // Upper boundaries
    cfg.bucketSize = 1024;
    cfg.maxDepth = 64;
    cfg.binCount = 256;
    cfg.spatialSplitAlpha = 1.0f;
    CHECK(PartitionConfigSchema::Validate(cfg).valid);

    std::printf("test_boundary_validation: valid boundaries pass (PASS)\n");
}

void TestInvalidRejections() {
    // Bucket size out of bounds
    {
        PartitionConfig cfg{};
        cfg.bucketSize = 0;
        ValidationResult res = PartitionConfigSchema::Validate(cfg);
        CHECK(!res.valid);
        CHECK(!res.errorMessage.empty());

        cfg.bucketSize = 1025;
        CHECK(!PartitionConfigSchema::Validate(cfg).valid);
    }

    // Max depth out of bounds
    {
        PartitionConfig cfg{};
        cfg.maxDepth = 0;
        CHECK(!PartitionConfigSchema::Validate(cfg).valid);

        cfg.maxDepth = 65;
        CHECK(!PartitionConfigSchema::Validate(cfg).valid);
    }

    // Bin count out of bounds
    {
        PartitionConfig cfg{};
        cfg.binCount = 1;
        CHECK(!PartitionConfigSchema::Validate(cfg).valid);

        cfg.binCount = 257;
        CHECK(!PartitionConfigSchema::Validate(cfg).valid);
    }

    // Traversal cost invalid
    {
        PartitionConfig cfg{};
        cfg.traversalCost = 0.0f;
        CHECK(!PartitionConfigSchema::Validate(cfg).valid);

        cfg.traversalCost = -1.0f;
        CHECK(!PartitionConfigSchema::Validate(cfg).valid);

        cfg.traversalCost = std::numeric_limits<float>::quiet_NaN();
        CHECK(!PartitionConfigSchema::Validate(cfg).valid);
    }

    // Intersection cost invalid
    {
        PartitionConfig cfg{};
        cfg.intersectionCost = 0.0f;
        CHECK(!PartitionConfigSchema::Validate(cfg).valid);

        cfg.intersectionCost = -0.5f;
        CHECK(!PartitionConfigSchema::Validate(cfg).valid);
    }

    // Looseness factor invalid
    {
        PartitionConfig cfg{};
        cfg.loosenessFactor = 0.99f;
        CHECK(!PartitionConfigSchema::Validate(cfg).valid);
    }

    // Spatial split alpha invalid
    {
        PartitionConfig cfg{};
        cfg.spatialSplitAlpha = -0.01f;
        CHECK(!PartitionConfigSchema::Validate(cfg).valid);

        cfg.spatialSplitAlpha = 1.01f;
        CHECK(!PartitionConfigSchema::Validate(cfg).valid);
    }

    std::printf("test_invalid_rejections: out of bounds rejected without silent clamping (PASS)\n");
}

class MockIndex : public IConfigurable {
public:
    void Configure(const PartitionConfig& config) override {
        m_config = config;
    }
    [[nodiscard]] PartitionConfig GetConfig() const override {
        return m_config;
    }
private:
    PartitionConfig m_config{};
};

void TestIConfigurableMixin() {
    MockIndex index;
    CHECK(index.GetConfig().bucketSize == 8);

    PartitionConfig custom{};
    custom.bucketSize = 32;
    custom.maxDepth = 24;
    custom.spatialSplitAlpha = 0.75f;

    IConfigurable* iface = &index;
    iface->Configure(custom);

    CHECK(iface->GetConfig().bucketSize == 32);
    CHECK(iface->GetConfig().maxDepth == 24);
    CHECK(iface->GetConfig().spatialSplitAlpha == 0.75f);

    std::printf("test_iconfigurable_mixin: mixin interface works polymorphically (PASS)\n");
}

} // namespace

int main() {
    std::printf("Running partition-config-schema tests...\n");
    TestDefaultConfiguration();
    TestBoundaryValidation();
    TestInvalidRejections();
    TestIConfigurableMixin();

    std::printf("Checks: %d, Failures: %d\n", g_checks, g_failures);
    return g_failures == 0 ? 0 : 1;
}
