// The real nine-mesh scene the scene winners (168, 169, 171, 174, 175) were measured on, read from
// idea 166's tracked scene files (plan_app_runnable_winners.md, step 2):
//   playground/_output/166_real_scene_harness/scene_build/S{10,40,160}.scene.txt
//     "mesh K PATH  # sha256 H" lines, then "obj K m00..m33 wminx wminy wminz wmaxx wmaxy wmaxz"
//     (mesh index, the 4 x 4 transform row-major, the world box), '#' lines are comments;
//   ...scene_build/S*.<path>.path.txt: one camera frame per line, "ex ey ez vx vy vz" (eye, view direction).
// The meshes are idea 95's generated OBJs (read only, untracked); each is checked against the scene
// file's sha256. A missing or different mesh is an error: no stand-in geometry. Nothing is cached.
#pragma once

#include "nosp/Core.hpp"
#include "nosp/scene/MeshGroups.hpp"

#include <cstdint>
#include <string>
#include <vector>

namespace nosp::scene {

/// One placed copy of a mesh.
struct SceneObject {
    std::uint32_t mesh = 0;
    Matrix model{};       ///< raylib layout (column-major m0..m15), from the file's row-major transform
    BoundingBox world{};  ///< the world box written in the file
};

/// The parsed scene file (no mesh read yet).
struct SceneFile {
    std::string path;
    std::vector<std::string> meshPaths;  ///< repo-relative, as written
    std::vector<std::string> meshSha256; ///< lowercase hex, as written
    std::vector<SceneObject> objects;
};

/// One recorded camera frame.
struct PathFrame {
    Vector3 eye{};
    Vector3 view{}; ///< view direction (unit in the files)
};

/// One mesh of the scene, grouped and laid out for draws.
struct SceneMesh {
    std::string path;
    GroupedMesh grouped;
    std::size_t groupCount = 0;
    double loadMs = 0.0; ///< read + sha256 + parse + topology + groups + layout, on its worker
};

/// A loaded scene: the file, its meshes, and the load time.
struct WinnerScene {
    std::string name; ///< "S10", "S40" or "S160"
    SceneFile file;
    std::vector<SceneMesh> meshes;
    double loadMs = 0.0; ///< wall time of LoadWinnerScene
};

/// Repo-relative folder of idea 166's scene files.
inline constexpr const char* kWinnerSceneDir = "playground/_output/166_real_scene_harness/scene_build";

/// "S10" -> "<dir>/S10.scene.txt"; "S10", "mix_1" -> "<dir>/S10.mix_1.path.txt" (repo-relative).
[[nodiscard]] std::string SceneFilePath(const std::string& sceneName);
[[nodiscard]] std::string CameraPathFilePath(const std::string& sceneName, const std::string& pathName);

/// Parse a scene file (resolved with ResolveAssetPath). False with \p error on a missing file or a bad line.
[[nodiscard]] bool ReadSceneFile(const std::string& relativePath, SceneFile& out, std::string& error);

/// Parse a camera path file. False with \p error when missing or without frames.
[[nodiscard]] bool ReadCameraPath(const std::string& relativePath, std::vector<PathFrame>& out, std::string& error);

/// Read the scene \p sceneName ("S10", "S40", "S160") and its meshes: each mesh on its own worker
/// thread (read, sha256 check, OBJ parse with the engine loader, idea 79's groups at max group
/// \p maxGroup, the winners' draw layout). False with \p error naming the first failing input.
[[nodiscard]] bool LoadWinnerScene(const std::string& sceneName, WinnerScene& out, std::string& error,
                                   std::uint32_t maxGroup = kWinnerMaxGroup);

} // namespace nosp::scene
