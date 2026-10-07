#include "nosp/benchmark/SceneGenerator.hpp"

#include <cmath>
#include <cstdio>
#include <cstring>
#include <fstream>
#include <random>
#include <utility>

namespace nosp::benchmark {

namespace {

// ---------------------------------------------------------------------------
// Explicit bit -> value mapping (no `std::` distributions)
// ---------------------------------------------------------------------------
// `std::uniform_real_distribution` / `std::normal_distribution` are not
// required to produce identical streams across standard libraries or platforms,
// which would silently give two benchmarks different inputs. Each helper below
// consumes one or more raw `std::mt19937_64` words and maps them with a fixed,
// documented formula. `std::mt19937_64` itself IS part of the standard's
// contract (its output sequence is fully specified), so a single seeded engine
// guarantees a portable, byte-identical draw order.

/// One uniform float in [0, 1): the top 53 bits of one 64-bit word.
[[nodiscard]] float NextUnit01(std::mt19937_64& rng) noexcept {
    const std::uint64_t x = rng();
    // 0x1.0p-53 == 1 / 2^53; the shift drops the low 11 bits so the result is
    // exactly representable and never reaches 1.0.
    return static_cast<float>(static_cast<double>(x >> 11) * 0x1.0p-53);
}

/// One uniform float in [lo, hi).
[[nodiscard]] float NextUniform(std::mt19937_64& rng, float lo, float hi) noexcept {
    return lo + (hi - lo) * NextUnit01(rng);
}

/// One standard-normal sample via Box-Muller from two uniform draws. The pair
/// (u1, u2) is consumed left-to-right; only the cosine branch is used so the
/// draw count is fixed (two uniforms per Gaussian).
[[nodiscard]] float NextGaussian(std::mt19937_64& rng) noexcept {
    float u1 = NextUnit01(rng);
    const float u2 = NextUnit01(rng);
    // Guard ln(0): u1 == 0 has measure zero but is reachable in principle, and
    // -inf would poison the transform with NaN.
    if (u1 < 1e-12f) u1 = 1e-12f;
    return std::sqrt(-2.0f * std::log(u1)) * std::cos(6.28318530718f * u2);
}

/// Arvo's exact AABB of an affine-transformed AABB. The linear part is the
/// upper-left 3x3 of the (column-major) raylib matrix; the translation is in
/// m12/m13/m14. Exact for any affine transform, so the precomputed world AABB
/// is the true AABB of the transformed local box, not an approximation.
[[nodiscard]] BoundingBox TransformAABB(const BoundingBox& local, const Matrix& m) noexcept {
    Vector3 lo{ m.m12, m.m13, m.m14 };
    Vector3 hi{ m.m12, m.m13, m.m14 };

    const float a[3] = { local.min.x, local.min.y, local.min.z };
    const float b[3] = { local.max.x, local.max.y, local.max.z };

    // Column-major linear part: row i of the 3x3 is { m.mi, m.m(i+4), m.m(i+8) }.
    const float mat[3][3] = {
        { m.m0, m.m4, m.m8 },
        { m.m1, m.m5, m.m9 },
        { m.m2, m.m6, m.m10 }
    };

    for (int i = 0; i < 3; ++i) {
        for (int j = 0; j < 3; ++j) {
            const float e = mat[i][j] * a[j];
            const float f = mat[i][j] * b[j];
            float loTerm = 0.0f;
            float hiTerm = 0.0f;
            if (e < f) { loTerm = e; hiTerm = f; } else { loTerm = f; hiTerm = e; }
            if (i == 0) { lo.x += loTerm; hi.x += hiTerm; }
            else if (i == 1) { lo.y += loTerm; hi.y += hiTerm; }
            else { lo.z += loTerm; hi.z += hiTerm; }
        }
    }
    return BoundingBox{ lo, hi };
}

/// Per-instance uniform scale range, relative to the mesh's local frame.
constexpr float kInstanceScaleMin = 0.5f;
constexpr float kInstanceScaleMax = 1.5f;

/// Normalize an arbitrary axis; a near-zero axis falls back to +Y so a
/// degenerate draw can never produce a NaN rotation matrix.
[[nodiscard]] Vector3 NormalizeAxis(Vector3 axis) noexcept {
    const float lenSq = axis.x * axis.x + axis.y * axis.y + axis.z * axis.z;
    if (lenSq < 1e-6f) return Vector3{ 0.0f, 1.0f, 0.0f };
    const float inv = 1.0f / std::sqrt(lenSq);
    return Vector3{ axis.x * inv, axis.y * inv, axis.z * inv };
}

} // namespace

const char* SceneDistributionName(SceneDistribution distribution) noexcept {
    switch (distribution) {
        case SceneDistribution::UNIFORM_BOX: return "UNIFORM_BOX";
        case SceneDistribution::GAUSSIAN_CLUSTER: return "GAUSSIAN_CLUSTER";
        case SceneDistribution::DIAGONAL_BAND: return "DIAGONAL_BAND";
        case SceneDistribution::TOWER_STACK: return "TOWER_STACK";
    }
    return "UNIFORM_BOX";
}

SceneSpec MakeScenePreset(SceneDistribution distribution, std::uint64_t instanceCount,
                          std::uint64_t seed, float extent,
                          const BoundingBox& meshLocalBounds) {
    return SceneSpec{ distribution, instanceCount, seed, extent, meshLocalBounds };
}

std::vector<SceneInstance> GenerateScene(const SceneSpec& spec) {
    std::vector<SceneInstance> instances;
    instances.reserve(spec.instanceCount);

    std::mt19937_64 rng(spec.seed);
    const float extent = spec.extent;

    // -------------------------------------------------------------------------
    // Documented draw order (part of the determinism contract).
    // -------------------------------------------------------------------------
    // GAUSSIAN_CLUSTER first draws its four cluster centers (three uniforms
    // each), THEN the per-instance stream begins. Every other mode starts the
    // per-instance stream immediately. Per instance the order is fixed:
    //   [mode-dependent position draws] -> axis (3) -> angle (1) -> scale (1).
    // -------------------------------------------------------------------------

    Vector3 clusterCenters[4] = {};
    if (spec.distribution == SceneDistribution::GAUSSIAN_CLUSTER) {
        for (int c = 0; c < 4; ++c) {
            clusterCenters[c] = Vector3{
                NextUniform(rng, -0.7f * extent, 0.7f * extent),
                NextUniform(rng, -0.35f * extent, 0.35f * extent),
                NextUniform(rng, -0.7f * extent, 0.7f * extent)
            };
        }
    }

    for (std::uint64_t i = 0; i < spec.instanceCount; ++i) {
        Vector3 pos{ 0.0f, 0.0f, 0.0f };

        switch (spec.distribution) {
            case SceneDistribution::UNIFORM_BOX:
                pos = Vector3{ NextUniform(rng, -extent, extent),
                               NextUniform(rng, -0.5f * extent, 0.5f * extent),
                               NextUniform(rng, -extent, extent) };
                break;

            case SceneDistribution::GAUSSIAN_CLUSTER: {
                const Vector3 center = clusterCenters[static_cast<std::size_t>(i % 4)];
                pos = Vector3{ center.x + NextGaussian(rng) * 0.25f * extent,
                               center.y + NextGaussian(rng) * 0.125f * extent,
                               center.z + NextGaussian(rng) * 0.25f * extent };
                break;
            }

            case SceneDistribution::DIAGONAL_BAND: {
                const float t = NextUniform(rng, -extent, extent);
                pos = Vector3{ t + NextGaussian(rng) * 0.2f * extent,
                               t * 0.5f + NextGaussian(rng) * 0.2f * extent,
                               t + NextGaussian(rng) * 0.2f * extent };
                break;
            }

            case SceneDistribution::TOWER_STACK: {
                // Deterministic placement (no rng for height or azimuth): the
                // height and spiral angle are pure functions of the index, and
                // only the per-instance radial jitter is random.
                const float h = (static_cast<float>(i) / static_cast<float>(spec.instanceCount))
                                    * 2.0f * extent - extent;
                const float angle = static_cast<float>(i) * 0.1f;
                const float rad = 0.2f * extent;
                pos = Vector3{ std::cos(angle) * rad + NextGaussian(rng) * 0.1f * extent,
                               h,
                               std::sin(angle) * rad + NextGaussian(rng) * 0.1f * extent };
                break;
            }
        }

        // Rotation axis (3 draws), angle (1), scale (1). Fixed order for every
        // mode so the stream cannot silently diverge when a mode changes.
        const Vector3 axis = NormalizeAxis(Vector3{ NextUniform(rng, -1.0f, 1.0f),
                                                    NextUniform(rng, -1.0f, 1.0f),
                                                    NextUniform(rng, -1.0f, 1.0f) });
        const float angle = NextUniform(rng, 0.0f, 6.28318530718f);
        const float scale = NextUniform(rng, kInstanceScaleMin, kInstanceScaleMax);

        // scale -> rotate -> translate (raylib MatrixMultiply(a, b) applies a first).
        const Matrix transform = MatrixMultiply(
            MatrixMultiply(MatrixScale(scale, scale, scale), MatrixRotate(axis, angle)),
            MatrixTranslate(pos.x, pos.y, pos.z));

        instances.push_back(SceneInstance{ transform, TransformAABB(spec.meshLocalBounds, transform) });
    }

    return instances;
}

// ---------------------------------------------------------------------------
// Binary IO
// ---------------------------------------------------------------------------
// Layout (little-endian): 8-byte magic | uint32 version | uint64 count | then
// `count` records of (16 matrix floats, 6 AABB floats). The matrix is written
// in row-major logical order m0..m15; the AABB as min.xyz then max.xyz.
// ---------------------------------------------------------------------------

namespace {

[[nodiscard]] bool WriteFloats(std::ofstream& out, const float* f, std::size_t n) {
    out.write(reinterpret_cast<const char*>(f), static_cast<std::streamsize>(n * sizeof(float)));
    return static_cast<bool>(out);
}

[[nodiscard]] bool ReadFloats(std::ifstream& in, float* f, std::size_t n) {
    in.read(reinterpret_cast<char*>(f), static_cast<std::streamsize>(n * sizeof(float)));
    return static_cast<bool>(in);
}

} // namespace

bool SaveSceneBinary(const std::filesystem::path& path,
                     std::span<const SceneInstance> instances) {
    std::ofstream out(path, std::ios::binary | std::ios::trunc);
    if (!out) return false;

    out.write(kSceneMagic, sizeof(kSceneMagic));
    const std::uint32_t version = kSceneVersion;
    const std::uint64_t count = static_cast<std::uint64_t>(instances.size());
    out.write(reinterpret_cast<const char*>(&version), sizeof(version));
    out.write(reinterpret_cast<const char*>(&count), sizeof(count));

    for (const SceneInstance& inst : instances) {
        const float m[16] = {
            inst.transform.m0, inst.transform.m1, inst.transform.m2, inst.transform.m3,
            inst.transform.m4, inst.transform.m5, inst.transform.m6, inst.transform.m7,
            inst.transform.m8, inst.transform.m9, inst.transform.m10, inst.transform.m11,
            inst.transform.m12, inst.transform.m13, inst.transform.m14, inst.transform.m15
        };
        const float b[6] = {
            inst.worldBounds.min.x, inst.worldBounds.min.y, inst.worldBounds.min.z,
            inst.worldBounds.max.x, inst.worldBounds.max.y, inst.worldBounds.max.z
        };
        if (!WriteFloats(out, m, 16) || !WriteFloats(out, b, 6)) return false;
    }

    return out.good();
}

bool LoadSceneBinary(const std::filesystem::path& path,
                     std::vector<SceneInstance>& outInstances) {
    std::ifstream in(path, std::ios::binary);
    if (!in) {
        std::fprintf(stderr, "[SceneGenerator] cannot open scene file '%s'\n", path.string().c_str());
        return false;
    }

    char magic[8];
    in.read(magic, sizeof(magic));
    if (std::memcmp(magic, kSceneMagic, sizeof(magic)) != 0) {
        std::fprintf(stderr, "[SceneGenerator] wrong scene magic in '%s'\n", path.string().c_str());
        return false;
    }

    std::uint32_t version = 0;
    std::uint64_t count = 0;
    in.read(reinterpret_cast<char*>(&version), sizeof(version));
    in.read(reinterpret_cast<char*>(&count), sizeof(count));
    if (version != kSceneVersion) {
        std::fprintf(stderr, "[SceneGenerator] unsupported scene version %u in '%s'\n",
                     version, path.string().c_str());
        return false;
    }

    std::vector<SceneInstance> loaded;
    loaded.reserve(count);
    for (std::uint64_t i = 0; i < count; ++i) {
        float m[16];
        float b[6];
        if (!ReadFloats(in, m, 16) || !ReadFloats(in, b, 6)) {
            std::fprintf(stderr, "[SceneGenerator] truncated scene file '%s'\n", path.string().c_str());
            return false;
        }
        SceneInstance inst{};
        inst.transform = Matrix{ m[0], m[4], m[8], m[12], m[1], m[5], m[9], m[13],
                                 m[2], m[6], m[10], m[14], m[3], m[7], m[11], m[15] };
        inst.worldBounds = BoundingBox{ Vector3{ b[0], b[1], b[2] }, Vector3{ b[3], b[4], b[5] } };
        loaded.push_back(inst);
    }

    outInstances = std::move(loaded);
    return true;
}

} // namespace nosp::benchmark
