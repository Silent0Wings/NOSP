#include "nosp/dsb/DsbScene.hpp"

#include "nosp/render/MeshAsset.hpp"
#include "nosp/spatial/DatasetProvenance.hpp"

#include <nlohmann/json.hpp>

#include <cmath>
#include <cstring>
#include <fstream>
#include <limits>

namespace nosp::dsb {

namespace {

using Triangle = spatial::Triangle;

void Append(std::vector<std::uint8_t>& buf, const void* p, std::size_t n) {
    const auto* b = static_cast<const std::uint8_t*>(p);
    buf.insert(buf.end(), b, b + n);
}
void AppendU64(std::vector<std::uint8_t>& buf, std::uint64_t v) { Append(buf, &v, sizeof v); }
void AppendF(std::vector<std::uint8_t>& buf, float v) { Append(buf, &v, sizeof v); }
void AppendStr(std::vector<std::uint8_t>& buf, const std::string& s) {
    AppendU64(buf, s.size());
    Append(buf, s.data(), s.size());
}

[[nodiscard]] Vector3 XformPoint(const Matrix& m, const Vector3& v) noexcept {
    return {m.m0 * v.x + m.m4 * v.y + m.m8 * v.z + m.m12,
            m.m1 * v.x + m.m5 * v.y + m.m9 * v.z + m.m13,
            m.m2 * v.x + m.m6 * v.y + m.m10 * v.z + m.m14};
}

void Grow(BoundingBox& b, const Vector3& v) noexcept {
    b.min = {std::fmin(b.min.x, v.x), std::fmin(b.min.y, v.y), std::fmin(b.min.z, v.z)};
    b.max = {std::fmax(b.max.x, v.x), std::fmax(b.max.y, v.y), std::fmax(b.max.z, v.z)};
}
[[nodiscard]] BoundingBox EmptyBox() noexcept {
    const float inf = std::numeric_limits<float>::infinity();
    return {{inf, inf, inf}, {-inf, -inf, -inf}};
}
void GrowTri(BoundingBox& b, const Triangle& t) noexcept {
    Grow(b, t.v0);
    Grow(b, t.v1);
    Grow(b, t.v2);
}

[[nodiscard]] bool HexToBytes(const std::string& hex, std::array<std::uint8_t, 32>& out) {
    if (hex.size() != 64) return false;
    auto nib = [](char c) -> int {
        if (c >= '0' && c <= '9') return c - '0';
        if (c >= 'a' && c <= 'f') return c - 'a' + 10;
        return -1;
    };
    for (std::size_t i = 0; i < 32; ++i) {
        const int a = nib(hex[2 * i]);
        const int b = nib(hex[2 * i + 1]);
        if (a < 0 || b < 0) return false;
        out[i] = std::uint8_t(a * 16 + b);
    }
    return true;
}

[[nodiscard]] bool LayoutFromName(const std::string& s, benchmark::SceneDistribution& out) {
    using D = benchmark::SceneDistribution;
    for (const D d : {D::UNIFORM_BOX, D::GAUSSIAN_CLUSTER, D::DIAGONAL_BAND, D::TOWER_STACK}) {
        if (s == benchmark::SceneDistributionName(d)) {
            out = d;
            return true;
        }
    }
    return false;
}

} // namespace

bool AssembleScene(const DsbSceneSpec& spec, const std::filesystem::path& repoRoot,
                   DsbScene& out, std::string& err) {
    out = DsbScene{};
    err.clear();
    if (spec.parts.empty()) {
        err = spec.id + ": scene has no parts";
        return false;
    }

    // ---- load + verify every part ----
    std::vector<render::MeshData> meshes;
    meshes.reserve(spec.parts.size());
    std::uint64_t total = 0;
    float maxRadius = 0.0f;
    for (const DsbMeshPart& part : spec.parts) {
        const std::filesystem::path full = part.path.is_absolute() ? part.path : repoRoot / part.path;
        std::error_code ec;
        if (!std::filesystem::is_regular_file(full, ec)) {
            err = spec.id + ": missing mesh file " + full.string();
            return false;
        }
        std::string hex, herr;
        if (!spatial::ComputeFileSha256Hex(full, hex, &herr)) {
            err = spec.id + ": cannot hash " + full.string() + ": " + herr;
            return false;
        }
        if (hex != part.sha256) {
            err = spec.id + ": sha256 mismatch for " + full.string() + " (file " + hex + ", spec " + part.sha256 + ")";
            return false;
        }
        render::MeshLoadResult r = render::LoadObjMesh(full.string());
        if (!r.ok || r.mesh.Empty()) {
            err = spec.id + ": mesh load failed or empty: " + full.string();
            return false;
        }
        if (part.instanceCount == 0) {
            err = spec.id + ": instanceCount 0 for " + part.catalogName;
            return false;
        }
        const std::uint64_t tc = std::uint64_t(r.mesh.TriangleCount());
        if (part.instanceCount > kDsbTriangleBudget || tc * part.instanceCount > kDsbTriangleBudget ||
            total + tc * part.instanceCount > kDsbTriangleBudget) {
            err = spec.id + ": triangle budget " + std::to_string(kDsbTriangleBudget) + " exceeded";
            return false;
        }
        total += tc * part.instanceCount;
        maxRadius = std::fmax(maxRadius, r.mesh.BoundingRadius());
        meshes.push_back(std::move(r.mesh));
    }

    // ---- instance layouts + world-space triangles ----
    out.tris.reserve(std::size_t(total));
    out.triInstance.reserve(std::size_t(total));
    for (std::size_t pi = 0; pi < spec.parts.size(); ++pi) {
        const DsbMeshPart& part = spec.parts[pi];
        const render::MeshData& mesh = meshes[pi];
        std::vector<Matrix> transforms;
        if (part.instanceCount == 1) {
            transforms.push_back(MatrixIdentity());
        } else {
            benchmark::SceneSpec ss;
            ss.distribution = part.layout;
            ss.instanceCount = part.instanceCount;
            ss.seed = part.layoutSeed;
            ss.extent = part.extent * maxRadius;
            ss.meshLocalBounds = mesh.bounds;
            for (const benchmark::SceneInstance& inst : benchmark::GenerateScene(ss)) {
                transforms.push_back(inst.transform);
            }
        }
        for (const Matrix& m : transforms) {
            const auto instId = std::uint32_t(out.instanceBounds.size());
            BoundingBox ib = EmptyBox();
            for (const Triangle& t : mesh.triangles) {
                const Triangle w{XformPoint(m, t.v0), XformPoint(m, t.v1), XformPoint(m, t.v2)};
                out.tris.push_back(w);
                out.triInstance.push_back(instId);
                GrowTri(ib, w);
            }
            out.instanceBounds.push_back(ib);
        }
    }

    // ---- scene scale then rotation about the union centre ----
    BoundingBox ub = EmptyBox();
    for (const Triangle& t : out.tris) GrowTri(ub, t);
    const Vector3 c{(ub.min.x + ub.max.x) * 0.5f, (ub.min.y + ub.max.y) * 0.5f, (ub.min.z + ub.max.z) * 0.5f};
    const bool identity = spec.rotation.x == 0 && spec.rotation.y == 0 && spec.rotation.z == 0 &&
                          spec.rotation.w == 1 && spec.scale.x == 1 && spec.scale.y == 1 && spec.scale.z == 1;
    if (!identity) {
        const Quaternion q = QuaternionNormalize(spec.rotation);
        auto xf = [&](const Vector3& v) {
            const Vector3 s{(v.x - c.x) * spec.scale.x, (v.y - c.y) * spec.scale.y, (v.z - c.z) * spec.scale.z};
            return Vector3Add(c, Vector3RotateByQuaternion(s, q));
        };
        for (Triangle& t : out.tris) t = Triangle{xf(t.v0), xf(t.v1), xf(t.v2)};
        for (BoundingBox& ib : out.instanceBounds) ib = EmptyBox();
        for (std::size_t i = 0; i < out.tris.size(); ++i) {
            GrowTri(out.instanceBounds[out.triInstance[i]], out.tris[i]);
        }
    }
    out.bounds = EmptyBox();
    for (const Triangle& t : out.tris) GrowTri(out.bounds, t);
    const Vector3 e = Vector3Subtract(out.bounds.max, out.bounds.min);
    if (!(e.x > 0.0f && e.y > 0.0f && e.z > 0.0f) || !std::isfinite(e.x + e.y + e.z)) {
        err = spec.id + ": degenerate scene (zero-volume or non-finite bounds)";
        out = DsbScene{};
        return false;
    }

    // ---- hash: spec + triangle bytes ----
    std::vector<std::uint8_t> buf;
    buf.reserve(out.tris.size() * sizeof(Triangle) + 256);
    AppendStr(buf, spec.id);
    AppendU64(buf, spec.parts.size());
    for (const DsbMeshPart& p : spec.parts) {
        AppendStr(buf, p.catalogName);
        AppendStr(buf, p.path.generic_string());
        AppendStr(buf, p.sha256);
        AppendU64(buf, p.instanceCount);
        AppendU64(buf, std::uint64_t(p.layout));
        AppendU64(buf, p.layoutSeed);
        AppendF(buf, p.extent);
    }
    for (const float f : {spec.rotation.x, spec.rotation.y, spec.rotation.z, spec.rotation.w,
                          spec.scale.x, spec.scale.y, spec.scale.z}) {
        AppendF(buf, f);
    }
    AppendU64(buf, out.tris.size());
    for (const Triangle& t : out.tris) {
        for (const Vector3& v : {t.v0, t.v1, t.v2}) {
            AppendF(buf, v.x);
            AppendF(buf, v.y);
            AppendF(buf, v.z);
        }
    }
    if (!HexToBytes(spatial::ComputeSha256Hex(buf), out.sceneHash)) {
        err = "internal: bad sha256 hex";
        out = DsbScene{};
        return false;
    }
    return true;
}

bool LoadSceneSpecs(const std::filesystem::path& json, std::vector<DsbSceneSpec>& out, std::string& err) {
    out.clear();
    err.clear();
    std::ifstream in(json, std::ios::binary);
    if (!in) {
        err = "cannot open " + json.string();
        return false;
    }
    try {
        const nlohmann::json j = nlohmann::json::parse(in);
        if (j.at("schema").get<std::string>() != "dsb-scenes-v1") {
            err = "unsupported schema (want dsb-scenes-v1)";
            return false;
        }
        for (const auto& js : j.at("scenes")) {
            DsbSceneSpec s;
            s.id = js.at("id").get<std::string>();
            if (s.id.empty()) throw std::runtime_error("scene with empty id");
            const auto& r = js.at("rotation");
            const auto& sc = js.at("scale");
            if (r.size() != 4 || sc.size() != 3) throw std::runtime_error(s.id + ": rotation needs 4 and scale 3 numbers");
            s.rotation = {r[0].get<float>(), r[1].get<float>(), r[2].get<float>(), r[3].get<float>()};
            s.scale = {sc[0].get<float>(), sc[1].get<float>(), sc[2].get<float>()};
            for (const auto& jp : js.at("parts")) {
                DsbMeshPart p;
                p.catalogName = jp.at("catalogName").get<std::string>();
                p.path = jp.at("path").get<std::string>();
                p.sha256 = jp.at("sha256").get<std::string>();
                p.instanceCount = jp.at("instanceCount").get<std::uint64_t>();
                p.layoutSeed = jp.at("layoutSeed").get<std::uint64_t>();
                p.extent = jp.at("extent").get<float>();
                const std::string layoutName = jp.at("layout").get<std::string>();
                if (!LayoutFromName(layoutName, p.layout)) {
                    throw std::runtime_error(s.id + ": unknown layout " + layoutName);
                }
                s.parts.push_back(std::move(p));
            }
            if (s.parts.empty()) throw std::runtime_error(s.id + ": no parts");
            out.push_back(std::move(s));
        }
    } catch (const std::exception& ex) {
        err = std::string("scenes json: ") + ex.what();
        out.clear();
        return false;
    }
    if (out.empty()) {
        err = "scenes json has no scenes";
        return false;
    }
    return true;
}

} // namespace nosp::dsb
