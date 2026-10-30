#include "nosp/dsb/DsbScene.hpp"
#include "nosp/render/MeshAsset.hpp"
#include "nosp/spatial/DatasetProvenance.hpp"

#include <cmath>
#include <cstdio>
#include <cstring>
#include <fstream>

using namespace nosp;
using namespace nosp::dsb;
namespace fs = std::filesystem;

static int g_fails = 0;
#define CHECK(c) do { if (!(c)) { std::printf("FAIL %s:%d %s\n", __FILE__, __LINE__, #c); ++g_fails; } } while (0)

static DsbSceneSpec BunnySpec(std::uint64_t n, const char* id = "T") {
    DsbSceneSpec s;
    s.id = id;
    DsbMeshPart p;
    p.catalogName = "bunny";
    p.path = render::kBunnyAssetRelativePath;
    p.sha256 = render::kBunnyAssetSha256;
    p.instanceCount = n;
    p.layout = benchmark::SceneDistribution::GAUSSIAN_CLUSTER;
    p.layoutSeed = 2002;
    p.extent = 10.0f;
    s.parts.push_back(p);
    return s;
}

int main() {
    const fs::path root = fs::current_path();   // tests run from the repo root
    std::string err;

    // S01 from the real bunny
    DsbScene s1;
    CHECK(AssembleScene(BunnySpec(1, "S01"), root, s1, err));
    CHECK(s1.tris.size() == render::kBunnyTriangleCount);
    CHECK(s1.triInstance.size() == s1.tris.size() && s1.instanceBounds.size() == 1);
    const render::MeshLoadResult bun = render::LoadObjMesh((root / render::kBunnyAssetRelativePath).string());
    CHECK(bun.ok && s1.tris.size() > 100 &&
          std::memcmp(&bun.mesh.triangles[100], &s1.tris[100], sizeof(spatial::Triangle)) == 0);   // identity transform

    // determinism
    DsbScene s1b;
    CHECK(AssembleScene(BunnySpec(1, "S01"), root, s1b, err));
    CHECK(s1.sceneHash == s1b.sceneHash);
    CHECK(std::memcmp(s1.tris.data(), s1b.tris.data(), s1.tris.size() * sizeof(spatial::Triangle)) == 0);
    DsbScene sOther;
    CHECK(AssembleScene(BunnySpec(1, "S99"), root, sOther, err));
    CHECK(s1.sceneHash != sOther.sceneHash);

    // instanced: 40 x 4968, deterministic
    DsbScene s2, s2b;
    CHECK(AssembleScene(BunnySpec(40, "S02"), root, s2, err));
    CHECK(AssembleScene(BunnySpec(40, "S02"), root, s2b, err));
    CHECK(s2.tris.size() == 40u * render::kBunnyTriangleCount);
    CHECK(s2.instanceBounds.size() == 40);
    CHECK(s2.sceneHash == s2b.sceneHash);
    CHECK(!s2.triInstance.empty() && s2.triInstance.back() == 39);

    // budget refusal (60 * 4968 > 262144)
    DsbScene sb;
    CHECK(!AssembleScene(BunnySpec(60), root, sb, err));
    CHECK(err.find("budget") != std::string::npos);

    // sha refusal
    DsbSceneSpec bad = BunnySpec(1);
    bad.parts[0].sha256[0] = (bad.parts[0].sha256[0] == '0') ? '1' : '0';
    CHECK(!AssembleScene(bad, root, sb, err));
    CHECK(err.find("sha256") != std::string::npos);

    // missing file refusal
    DsbSceneSpec miss = BunnySpec(1);
    miss.parts[0].path = "external/3d/does_not_exist.obj.txt";
    CHECK(!AssembleScene(miss, root, sb, err));
    CHECK(err.find("missing") != std::string::npos);

    // rotation + scale about the union centre
    DsbSceneSpec rs = BunnySpec(1, "S01");
    const float h = std::sqrt(0.5f);
    rs.rotation = {0, h, 0, h};   // 90 deg about Y
    rs.scale = {2, 1, 1};
    DsbScene sr;
    CHECK(AssembleScene(rs, root, sr, err));
    const Vector3 e0 = Vector3Subtract(s1.bounds.max, s1.bounds.min);
    const Vector3 e1 = Vector3Subtract(sr.bounds.max, sr.bounds.min);
    // scale doubles X, then 90 deg about Y moves the X extent onto Z and Z onto X
    CHECK(std::fabs(e1.z - 2.0f * e0.x) < 1e-3f * e0.x);
    CHECK(std::fabs(e1.x - e0.z) < 1e-3f * e0.z);
    CHECK(std::fabs(e1.y - e0.y) < 1e-3f * e0.y);
    CHECK(sr.sceneHash != s1.sceneHash);

    // zero-volume refusal: a flat triangle in a temp OBJ
    const fs::path tmp = fs::temp_directory_path() / "dsb_flat_test.obj.txt";
    {
        std::ofstream o(tmp);
        o << "v 0 0 0\nv 1 0 0\nv 0 1 0\nf 1 2 3\n";
    }
    std::string hex;
    CHECK(spatial::ComputeFileSha256Hex(tmp, hex, nullptr));
    DsbSceneSpec flat = BunnySpec(1, "FLAT");
    flat.parts[0].path = tmp;     // absolute path
    flat.parts[0].sha256 = hex;
    CHECK(!AssembleScene(flat, root, sb, err));
    CHECK(err.find("degenerate") != std::string::npos);
    fs::remove(tmp);

    // scenes.json parses and S01 assembles
    std::vector<DsbSceneSpec> specs;
    CHECK(LoadSceneSpecs(root / "playground/34_directional_scene_buckets/configs/scenes.json", specs, err));
    CHECK(specs.size() == 10 && specs[0].id == "S01" && specs[1].parts[0].instanceCount == 40);
    CHECK(specs[1].parts[0].layout == benchmark::SceneDistribution::GAUSSIAN_CLUSTER);
    if (!specs.empty()) {
        DsbScene fromJson;
        CHECK(AssembleScene(specs[0], root, fromJson, err));
        CHECK(fromJson.tris.size() == 4968);
        CHECK(fromJson.bounds.max.x == s1.bounds.max.x && fromJson.bounds.min.y == s1.bounds.min.y);   // same geometry; hash differs (spec fields)
    }
    CHECK(!LoadSceneSpecs(root / "no_such.json", specs, err));

    std::puts(g_fails == 0 ? "dsb dsb_scene OK" : "dsb dsb_scene FAILED");
    return g_fails == 0 ? 0 : 1;
}
