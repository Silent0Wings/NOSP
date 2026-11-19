// Per-Instance View Bucket (idea 37), Stage 1 Item 7 and Stage 2 Item 9: scenes, instances and scripted paths.
#include "nosp/pivb/PivbScene.hpp"

#include "nosp/camera/OrbitRig.hpp"
#include "nosp/math/Geometry.hpp"
#include "nosp/pivb/SharedBucket.hpp"
#include "nosp/pivb/ViewWorkload.hpp"
#include "nosp/spatial/DatasetProvenance.hpp"

#include <nlohmann/json.hpp>

#include <cmath>
#include <fstream>
#include <random>
#include <set>
#include <sstream>

namespace nosp::pivb {

namespace {
constexpr double kPi = 3.14159265358979323846;
constexpr double kOrbitElevationDeg = 25.0;   // idea 34's scripted orbit
constexpr double kSlowOrbitDeg = 30.0;
constexpr double kFastOrbitDeg = 360.0;
} // namespace

bool LoadPivbScenes(const std::filesystem::path& file, std::vector<PivbSceneSpec>& out, std::string& err) {
    out.clear();
    std::ifstream in(file, std::ios::binary);
    if (!in) {
        err = "cannot read " + file.string();
        return false;
    }
    std::ostringstream text;
    text << in.rdbuf();
    try {
        const nlohmann::json j = nlohmann::json::parse(text.str());
        if (j.at("schema").get<std::string>() != "pivb-scenes-v1") {
            err = file.string() + ": unknown schema";
            return false;
        }
        std::set<std::string> ids;
        for (const nlohmann::json& s : j.at("scenes")) {
            PivbSceneSpec spec;
            spec.id = s.at("id").get<std::string>();
            if (!ids.insert(spec.id).second) {
                err = file.string() + ": duplicate scene id " + spec.id;
                return false;
            }
            spec.mesh = s.at("mesh").get<std::string>();
            spec.path = s.at("path").get<std::string>();
            spec.sha256 = s.at("sha256").get<std::string>();
            const std::string layout = s.at("distribution").get<std::string>();
            if (layout == "UNIFORM_BOX") {
                spec.distribution = benchmark::SceneDistribution::UNIFORM_BOX;
            } else if (layout == "GAUSSIAN_CLUSTER") {
                spec.distribution = benchmark::SceneDistribution::GAUSSIAN_CLUSTER;
            } else {
                err = spec.id + ": unknown distribution " + layout;
                return false;
            }
            spec.instanceCount = s.at("instanceCount").get<std::uint64_t>();
            spec.layoutSeed = s.at("layoutSeed").get<std::uint64_t>();
            spec.extentInMeshRadii = s.at("extentInMeshRadii").get<float>();
            if (spec.instanceCount == 0 || !(spec.extentInMeshRadii > 0.0f)) {
                err = spec.id + ": instanceCount and extentInMeshRadii must be positive";
                return false;
            }
            out.push_back(std::move(spec));
        }
    } catch (const std::exception& e) {
        err = file.string() + ": " + e.what();
        return false;
    }
    if (out.empty()) {
        err = file.string() + ": no scenes";
        return false;
    }
    return true;
}

bool LoadPivbMesh(const std::filesystem::path& meshPath, const std::string& sha256, render::MeshData& out,
                  std::string& err) {
    std::error_code ec;
    if (!std::filesystem::is_regular_file(meshPath, ec)) {
        err = "missing mesh file " + meshPath.string();
        return false;
    }
    std::string hex, herr;
    if (!spatial::ComputeFileSha256Hex(meshPath, hex, &herr)) {
        err = "cannot hash " + meshPath.string() + ": " + herr;
        return false;
    }
    if (hex != sha256) {
        err = "sha256 mismatch for " + meshPath.string() + " (file " + hex + ", spec " + sha256 + ")";
        return false;
    }
    render::MeshLoadResult r = render::LoadObjMesh(meshPath.string());
    if (!r.ok || r.mesh.Empty()) {
        err = "mesh load failed or empty: " + meshPath.string();
        return false;
    }
    out = std::move(r.mesh);
    return true;
}

bool MakeSceneInstances(const PivbSceneSpec& spec, const SharedBucket& bucket, std::vector<InstanceRef>& out,
                        std::string& err) {
    benchmark::SceneSpec ss;
    ss.distribution = spec.distribution;
    ss.instanceCount = spec.instanceCount;
    ss.seed = spec.layoutSeed;
    const float meshRadius = 0.5f * Vector3Length(Vector3Subtract(bucket.localBounds.max, bucket.localBounds.min));
    ss.extent = spec.extentInMeshRadii * meshRadius;
    ss.meshLocalBounds = bucket.localBounds;
    const std::vector<benchmark::SceneInstance> generated = benchmark::GenerateScene(ss);
    out.clear();
    out.reserve(generated.size());
    for (const benchmark::SceneInstance& g : generated) {
        InstanceRef ref;
        if (!MakeInstanceRef(g, bucket, ref, err)) {
            err = spec.id + ": " + err;
            return false;
        }
        out.push_back(ref);
    }
    return true;
}

BoundingBox SceneBounds(std::span<const InstanceRef> instances) noexcept {
    BoundingBox b = math::EmptyBox();
    for (const InstanceRef& inst : instances) b = math::UnionBox(b, inst.worldBounds);
    return b;
}

const char* PathName(PathKind kind) noexcept {
    switch (kind) {
        case PathKind::SlowOrbit: return "slow_orbit";
        case PathKind::FastOrbit: return "fast_orbit";
        case PathKind::PoleCrossing: return "pole_crossing";
        default: return "teleport";
    }
}

bool ParsePathKind(const std::string& name, PathKind& out) noexcept {
    for (std::uint32_t i = 0; i < kPathCount; ++i) {
        const auto kind = static_cast<PathKind>(i);
        if (name == PathName(kind)) {
            out = kind;
            return true;
        }
    }
    return false;
}

float PathRadius(const BoundingBox& sceneBounds) {
    const camera::OrbitParams op;
    return camera::OrbitRig::AutoRadius(sceneBounds, op.fovyDeg, op.fitMargin);
}

void MakePathFrames(const BoundingBox& sceneBounds, PathKind kind, std::uint32_t frames, std::uint64_t seed,
                    std::vector<Camera3D>& out) {
    out.clear();
    out.reserve(frames);
    const Vector3 centre = BoxCentre(sceneBounds);
    const float radius = PathRadius(sceneBounds);
    const double elevation = kOrbitElevationDeg * kPi / 180.0;
    const auto toVec = [](double x, double y, double z) {
        return Vector3{static_cast<float>(x), static_cast<float>(y), static_cast<float>(z)};
    };

    std::mt19937_64 rng(seed);
    const auto uniform = [&rng] { return double(rng() >> 11) * (1.0 / 9007199254740992.0); };
    Vector3 jump{1.0f, 0.0f, 0.0f};

    for (std::uint32_t i = 0; i < frames; ++i) {
        const double u = frames > 1 ? double(i) / double(frames - 1) : 0.0;
        Vector3 dir{};
        switch (kind) {
            case PathKind::SlowOrbit:
            case PathKind::FastOrbit: {
                const double total = kind == PathKind::SlowOrbit ? kSlowOrbitDeg : kFastOrbitDeg;
                const double az = total * u * kPi / 180.0;
                dir = toVec(std::cos(elevation) * std::cos(az), std::sin(elevation), std::cos(elevation) * std::sin(az));
                break;
            }
            case PathKind::PoleCrossing: {
                // A great circle through the +Y pole, from -150 to +150 degrees, tilted 20 degrees off the XY plane.
                const double psi = (-150.0 + 300.0 * u) * kPi / 180.0, tilt = 20.0 * kPi / 180.0;
                dir = toVec(std::sin(psi) * std::cos(tilt), std::cos(psi), std::sin(psi) * std::sin(tilt));
                break;
            }
            default: {
                if (i % kTeleportEvery == 0) {   // uniform on the sphere, from raw words
                    const double y = 1.0 - 2.0 * uniform();
                    const double phi = 2.0 * kPi * uniform();
                    const double r = std::sqrt(std::max(0.0, 1.0 - y * y));
                    jump = toVec(r * std::cos(phi), y, r * std::sin(phi));
                }
                dir = jump;
                break;
            }
        }
        out.push_back(MakeLookAtCamera(centre, Vector3Normalize(dir), radius));
    }
}

} // namespace nosp::pivb
