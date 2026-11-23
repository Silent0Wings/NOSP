// Reader of idea 166's scene and camera path files and loader of the nine meshes. See WinnerScene.hpp.
#include "nosp/scene/WinnerScene.hpp"

#include "nosp/features/DataRoot.hpp"
#include "nosp/render/MeshAsset.hpp"
#include "nosp/spatial/DatasetProvenance.hpp" // ComputeSha256Hex

#include <chrono>
#include <cstdint>
#include <fstream>
#include <future>
#include <span>
#include <sstream>

namespace nosp::scene {

namespace {

double MsSince(std::chrono::steady_clock::time_point t0) {
    return std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - t0).count();
}

bool ReadBytes(const std::string& path, std::string& out) {
    std::ifstream in(path, std::ios::binary | std::ios::ate);
    if (!in) return false;
    const std::streamoff size = in.tellg();
    if (size < 0) return false;
    out.resize(static_cast<std::size_t>(size));
    in.seekg(0);
    return static_cast<bool>(in.read(out.data(), size));
}

/// One mesh, on a worker: read, check, parse, group, lay out. Empty string on success, else the reason.
std::string LoadOneMesh(const std::string& relPath, const std::string& sha, std::uint32_t maxGroup, SceneMesh& out) {
    const auto t0 = std::chrono::steady_clock::now();
    const std::string path = render::ResolveAssetPath(relPath);
    if (path.empty()) {
        return "mesh file missing: " + relPath + " (idea 95's generated meshes, untracked; regenerate them with idea 95's flow)";
    }
    std::string bytes;
    if (!ReadBytes(path, bytes)) return "cannot read mesh file: " + path;
    const std::string got = spatial::ComputeSha256Hex(
        std::span<const std::uint8_t>(reinterpret_cast<const std::uint8_t*>(bytes.data()), bytes.size()));
    if (got != sha) return "mesh " + relPath + " sha256 " + got + " differs from the scene file's " + sha;
    const render::MeshData mesh = render::ParseObjMesh(bytes);
    bytes.clear();
    bytes.shrink_to_fit();
    if (mesh.Empty()) return "mesh has no usable triangles: " + path;
    const Topology topo = AnalyseTopology(mesh.triangles);
    const Groups groups = BuildGroups(mesh.triangles, topo, maxGroup);
    out.path = relPath;
    out.groupCount = groups.desc.size();
    out.grouped = BuildGroupedMesh(mesh.triangles, groups.groupOf, groups.desc.size());
    out.loadMs = MsSince(t0);
    return {};
}

} // namespace

std::string SceneFilePath(const std::string& sceneName) {
    // Interactive mode: the session's one-mesh scene (tools/sessions/ideas/scene.py) takes the place of the recorded one.
    if (features::dataroot::SceneSessionActive()) return features::dataroot::SceneSessionFile(sceneName + ".scene.txt");
    return std::string(kWinnerSceneDir) + "/" + sceneName + ".scene.txt";
}

std::string CameraPathFilePath(const std::string& sceneName, const std::string& pathName) {
    if (features::dataroot::SceneSessionActive()) {
        return features::dataroot::SceneSessionFile(sceneName + "." + pathName + ".path.txt");
    }
    return std::string(kWinnerSceneDir) + "/" + sceneName + "." + pathName + ".path.txt";
}

bool ReadSceneFile(const std::string& relativePath, SceneFile& out, std::string& error) {
    out = SceneFile{};
    const std::string path = render::ResolveAssetPath(relativePath);
    std::ifstream in(path);
    if (path.empty() || !in) {
        error = "scene file missing: " + relativePath;
        return false;
    }
    out.path = path;
    std::string line;
    while (std::getline(in, line)) {
        std::istringstream ss(line);
        std::string tag;
        if (!(ss >> tag) || tag[0] == '#') continue;
        if (tag == "mesh") {
            std::size_t k = 0;
            std::string p, hash, shaTag, sha;
            if (!(ss >> k >> p >> hash >> shaTag >> sha) || hash != "#" || shaTag != "sha256" || sha.size() != 64 ||
                k > 64) {
                error = "bad mesh line in " + relativePath + ": " + line;
                return false;
            }
            if (out.meshPaths.size() <= k) {
                out.meshPaths.resize(k + 1);
                out.meshSha256.resize(k + 1);
            }
            out.meshPaths[k] = p;
            out.meshSha256[k] = sha;
        } else if (tag == "obj") {
            SceneObject o;
            float t[16], b[6];
            bool ok = static_cast<bool>(ss >> o.mesh);
            for (float& v : t) ok = ok && static_cast<bool>(ss >> v);
            for (float& v : b) ok = ok && static_cast<bool>(ss >> v);
            if (!ok) {
                error = "bad obj line in " + relativePath + ": " + line;
                return false;
            }
            // Row-major file -> raylib's named fields (m0 m4 m8 m12 is the first row).
            Matrix& m = o.model;
            m.m0 = t[0];  m.m4 = t[1];  m.m8 = t[2];   m.m12 = t[3];
            m.m1 = t[4];  m.m5 = t[5];  m.m9 = t[6];   m.m13 = t[7];
            m.m2 = t[8];  m.m6 = t[9];  m.m10 = t[10]; m.m14 = t[11];
            m.m3 = t[12]; m.m7 = t[13]; m.m11 = t[14]; m.m15 = t[15];
            o.world = BoundingBox{ { b[0], b[1], b[2] }, { b[3], b[4], b[5] } };
            out.objects.push_back(o);
        } else {
            error = "unknown line in " + relativePath + ": " + tag;
            return false;
        }
    }
    if (out.objects.empty()) {
        error = "scene has no objects: " + relativePath;
        return false;
    }
    if (features::dataroot::SceneSessionActive()) {
        // a session's scene names its mesh relative to the session folder (the session is self-contained)
        for (std::string& p : out.meshPaths) {
            if (!p.empty() && p.find(':') == std::string::npos && p[0] != '/') p = features::dataroot::SceneSessionRoot() + "/" + p;
        }
    }
    for (std::size_t k = 0; k < out.meshPaths.size(); ++k) {
        if (out.meshPaths[k].empty()) {
            error = "scene file has no line for mesh " + std::to_string(k) + ": " + relativePath;
            return false;
        }
    }
    for (const SceneObject& o : out.objects) {
        if (o.mesh >= out.meshPaths.size()) {
            error = "an object names mesh " + std::to_string(o.mesh) + ", not in " + relativePath;
            return false;
        }
    }
    return true;
}

bool ReadCameraPath(const std::string& relativePath, std::vector<PathFrame>& out, std::string& error) {
    out.clear();
    const std::string path = render::ResolveAssetPath(relativePath);
    std::ifstream in(path);
    if (path.empty() || !in) {
        error = "camera path file missing: " + relativePath;
        return false;
    }
    std::string line;
    while (std::getline(in, line)) {
        std::istringstream ss(line);
        PathFrame f;
        if (!(ss >> f.eye.x >> f.eye.y >> f.eye.z >> f.view.x >> f.view.y >> f.view.z)) continue;
        out.push_back(f);
    }
    if (out.empty()) {
        error = "camera path has no frames: " + relativePath;
        return false;
    }
    return true;
}

bool LoadWinnerScene(const std::string& sceneName, WinnerScene& out, std::string& error, std::uint32_t maxGroup) {
    const auto t0 = std::chrono::steady_clock::now();
    out = WinnerScene{};
    out.name = sceneName;
    if (!ReadSceneFile(SceneFilePath(sceneName), out.file, error)) return false;

    const std::size_t n = out.file.meshPaths.size();
    out.meshes.resize(n);
    std::vector<std::future<std::string>> jobs;
    jobs.reserve(n);
    for (std::size_t k = 0; k < n; ++k) {
        jobs.push_back(std::async(std::launch::async, [&, k] {
            try {
                return LoadOneMesh(out.file.meshPaths[k], out.file.meshSha256[k], maxGroup, out.meshes[k]);
            } catch (const std::exception& e) {
                return std::string("loading ") + out.file.meshPaths[k] + " failed: " + e.what();
            }
        }));
    }
    std::string first;
    for (auto& j : jobs) {
        std::string why = j.get();
        if (first.empty() && !why.empty()) first = std::move(why);
    }
    if (!first.empty()) {
        error = first;
        out.meshes.clear();
        return false;
    }
    out.loadMs = MsSince(t0);
    return true;
}

} // namespace nosp::scene
