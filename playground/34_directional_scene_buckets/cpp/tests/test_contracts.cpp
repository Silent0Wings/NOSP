// Header-level contract checks for idea 34 (no implementation required).
#include "nosp/dsb/DirectionalBuildParams.hpp"
#include "nosp/dsb/DirectionalTreeBuilder.hpp"
#include "nosp/dsb/DsbBucketRuntime.hpp"
#include "nosp/dsb/DsbDatasetFile.hpp"
#include "nosp/dsb/DsbScene.hpp"
#include "nosp/dsb/DsbSceneStart.hpp"
#include "nosp/dsb/DsbScorer.hpp"
#include "nosp/dsb/FaceWorkload.hpp"
#include "nosp/dsb/SceneDescriptor.hpp"

#include <cstdio>
#include <type_traits>

using namespace nosp::dsb;

static_assert(kFaceCount == 6);
static_assert(kAlphaSteps.size() == 5 && kLeafSteps.size() == 3);
static_assert(kRootTSteps == 19);
static_assert(kCandidateSpace == 870);
static_assert(kCandidateSpace == (1 + 3 * kRootTSteps) * 5 * 3);
static_assert(kDescriptorV1Dims == 35);
static_assert(kDsbTriangleBudget == 262144);
static_assert(kLeafSteps[1] == 4 && kAlphaSteps[0] == 0.0f);
static_assert(static_cast<int>(RootMode::Sah) == 0 && static_cast<int>(RootMode::ForceZ) == 3);
static_assert(std::is_same_v<SceneDescriptor, std::array<float, 35>>);
static_assert(std::is_default_constructible_v<DirectionalBuildParams>);
static_assert(!std::is_default_constructible_v<DsbBucketRuntime>);

int main() {
    int fails = 0;
    const DirectionalBuildParams base{};
    if (base.rootMode != RootMode::Sah || base.alphaIdx != 0 || base.leafIdx != 1) { std::puts("baseline params wrong"); ++fails; }
    if (kDsbMagic[0] != 'N' || kDsbMagic[7] != '\0' || kDsbDatasetVersion != 1) { std::puts("magic wrong"); ++fails; }
    const DsbRuntimeConfig cfg{};
    if (cfg.hysteresisFrames != 3 || cfg.marginFlip != 1.0f / 32.0f) { std::puts("runtime cfg wrong"); ++fails; }
    const PoseSetConfig pc{};
    if (pc.directions != 256 || pc.gridM != 32 || pc.seed != 1 || pc.relaxSteps != 75 ||
        pc.cullFovyScale != 1.0f / 3.0f || pc.cullPanFrac != 0.5f) { std::puts("pose cfg wrong"); ++fails; }
    FaceWorkload w;
    if (w.raysPerPose != 0 || !w.poses.empty()) { std::puts("workload wrong"); ++fails; }
    std::puts(fails == 0 ? "dsb contracts OK" : "dsb contracts FAILED");
    return fails == 0 ? 0 : 1;
}
