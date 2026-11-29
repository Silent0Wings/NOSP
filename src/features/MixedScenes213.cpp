// Idea 213's mixed-scene core (see include/nosp/features/MixedScenes213.hpp for the scene, the two fixes and the known gap).
// The scene files are read with scene::ReadSceneFile (the app's reader for idea 166's format); each file is checked against its
// sha256 pin first. Every mesh keeps its own SharedBatchCache212, so neither the GL store nor the key table is shared across
// meshes (fix A and fix B of idea 213). No allocation per frame: the per-copy vectors are sized in Load and only written later.
#include "nosp/features/MixedScenes213.hpp"

#include "nosp/features/DataRoot.hpp"
#include "nosp/render/MeshAsset.hpp"
#include "nosp/spatial/DatasetProvenance.hpp" // ComputeSha256Hex

#include <nlohmann/json.hpp>

#include <algorithm>
#include <cstdint>
#include <filesystem>
#include <fstream>
#include <iterator>
#include <span>
#include <stdexcept>

namespace nosp::features {

namespace {

// The two recorded scenes (repo-relative; winner 213's configs/source_pins.json and SKIPPED.sha256 hold the pins).
constexpr const char* kScene160 = "playground/_output/209_many_copies_shared_cache_timed/full/02_scenes/S160_mixed/S160_mixed.scene.txt";
constexpr const char* kScene640 = "playground/_output/213_batched_cache_mixed_scenes/full/02_scenes/S640_mixed/S640_mixed.scene.txt";
constexpr const char* kPin160 = "f65b76e1aef55983907d40f216a8fc6b1da5be2453b9c331a755a1091c41ecbd";
constexpr const char* kPin640 = "4d51d1950d948de2c6a3738570f2a0c5ff4a81c221663273382ca6887d242682";
constexpr const char* kSessionIdea = "213";                ///< the idea a session of this feature is made for
constexpr const char* kSessionCollect = "01_collect/meshes.json"; ///< the session's mesh list (x213.py's collect stage)
constexpr const char* kSessionPoolKey = "mesh";            ///< the pool key of each idea 212 session's manifest (x212.py)

/// One mesh's network (repo-relative path and its sha256 pin), in the scene's mesh order. Winner 213's configs/many_copies_timed.json
/// "networks": T100k_1 takes idea 209's retrained network, the other eight take idea 149's originals, seed 1337 (as the pins there).
struct NetworkOf213 {
    const char* path;
    const char* sha256;
};
constexpr NetworkOf213 kNetworks[MixedScenes213::kMeshes] = {
    { "playground/_output/209_many_copies_shared_cache_timed/full/04_export/T100k_1/seed1337_all.x149net",
      "f3c16afc80e69357c79067351ae4126b33cdd4971383a5095afc43e3e66a42dd" },
    { "playground/_output/149_gpu_resident_visibility/full/05_export/T100k_2/seed1337_all.x149net",
      "2f14b41553c7104e6a9dbdb235cbf7ebbc38bed9557888dd9dbc68ef6380b07f" },
    { "playground/_output/149_gpu_resident_visibility/full/05_export/T100k_3/seed1337_all.x149net",
      "ea6e5ee71e44997465fd40b83ccd36905b0358510e0ce4139640a2b3eb713d4c" },
    { "playground/_output/149_gpu_resident_visibility/full/05_export/T250k_1/seed1337_all.x149net",
      "08b09b5c035ed3068f2ce07652f1ecc76ac2986f2b7766f5ee6286f47362f44e" },
    { "playground/_output/149_gpu_resident_visibility/full/05_export/T250k_2/seed1337_all.x149net",
      "9c11e7a41bb13ba6d9042de20c368767b98caff3640a0ecd3594a175332f482c" },
    { "playground/_output/149_gpu_resident_visibility/full/05_export/T250k_3/seed1337_all.x149net",
      "09ddf5cab9074ef4c1ebe28278d6e16fce052d04ea33d93d699f975e4b37f14d" },
    { "playground/_output/149_gpu_resident_visibility/full/05_export/T500k_1/seed1337_all.x149net",
      "e382d02f6968095580505fcb2908b603d1ae62ceea45473de694d9fe68c7d31f" },
    { "playground/_output/149_gpu_resident_visibility/full/05_export/T500k_2/seed1337_all.x149net",
      "df20cbc1ad1108cb785c093f610feca827c5aadc5f5150c9c881cb0b82df65f1" },
    { "playground/_output/149_gpu_resident_visibility/full/05_export/T500k_3/seed1337_all.x149net",
      "3f9c41a380cddbef2bef6774f0c5a6d1e7dd248d50b6f2872d3d92caed928862" },
};

/// Reads a whole file; throws std::runtime_error when it cannot be opened.
std::vector<std::uint8_t> ReadFileBytes(const std::string& path) {
    std::ifstream in(path, std::ios::binary);
    if (!in) throw std::runtime_error("cannot open " + path);
    return std::vector<std::uint8_t>((std::istreambuf_iterator<char>(in)), std::istreambuf_iterator<char>());
}

/// sha256 (lowercase hex) of a byte buffer, through the engine's helper.
std::string Sha256Of(std::span<const std::uint8_t> bytes) { return spatial::ComputeSha256Hex(bytes); }

/// The file stem of a mesh path: "playground/.../T100k_1.obj" gives "T100k_1".
std::string StemOf(const std::string& path) {
    const std::size_t slash = path.find_last_of("/\\");
    std::string name = slash == std::string::npos ? path : path.substr(slash + 1);
    const std::size_t dot = name.rfind(".obj");
    if (dot != std::string::npos && dot + 4 == name.size()) name.resize(dot);
    return name;
}

} // namespace

MixedScenes213::MixedScenes213() = default;

bool MixedScenes213::Load(const std::vector<std::string>& meshNames, std::uint32_t copies, std::uint32_t seed, std::string& error,
                          const ProgressFn& progress) {
    Unload();
    try {
        const bool big = copies == 640;
        if (!big && copies != 160) throw std::runtime_error("a mixed scene has 160 or 640 copies, not " + std::to_string(copies));
        if (dataroot::ActiveFor(kSessionIdea)) {
            // a session of 213 (interactive mode): its own meshes and scene, in place of the recorded ones
            LoadSession(big, progress);
            loaded_ = true;
            if (progress) progress("ready", 1.0f);
            return true;
        }
        const std::uint32_t wantSeed = big ? kSeed640 : kSeed160;
        if (seed != wantSeed) {
            throw std::runtime_error("the layout seed of the " + std::to_string(copies) + "-copy mixed scene is " +
                                     std::to_string(wantSeed) + ", not " + std::to_string(seed));
        }
        if (meshNames.size() != kMeshes) {
            throw std::runtime_error("a mixed scene has " + std::to_string(kMeshes) + " meshes, got " + std::to_string(meshNames.size()));
        }

        // The scene file: its sha256 pin first, then the scene format (mesh lines with their pins, then one line per copy).
        if (progress) progress("mixed scene " + std::to_string(copies), 0.1f);
        const char* rel = big ? kScene640 : kScene160;
        const char* pin = big ? kPin640 : kPin160;
        const std::string scenePath = render::ResolveAssetPath(rel);
        if (scenePath.empty()) throw std::runtime_error(std::string("scene file missing: ") + rel);
        if (Sha256Of(ReadFileBytes(scenePath)) != pin) throw std::runtime_error(std::string("scene file ") + rel + " differs from its pin");
        scene::SceneFile file;
        std::string why;
        if (!scene::ReadSceneFile(scenePath, file, why)) throw std::runtime_error(why);
        if (file.meshPaths.size() != kMeshes || file.meshSha256.size() != kMeshes) {
            throw std::runtime_error(std::string(rel) + " does not name nine meshes with their sha256");
        }
        if (file.objects.size() != copies) {
            throw std::runtime_error(std::string(rel) + " does not hold " + std::to_string(copies) + " copies");
        }

        // The mesh names must be the scene's mesh files, in the scene's order.
        for (std::size_t m = 0; m < kMeshes; ++m) {
            const std::string stem = StemOf(file.meshPaths[m]);
            if (stem != meshNames[m]) {
                throw std::runtime_error("mesh " + std::to_string(m) + " of the scene is " + stem + ", not " + meshNames[m]);
            }
            names_[m] = meshNames[m];
        }

        // Each copy's mesh; the copies of every mesh in scene order (the order of that mesh's cache).
        copyMesh_.assign(copies, 0u);
        keptFlag_.assign(copies, std::uint8_t{ 0 });
        for (auto& list : globalOf_) {
            list.clear();
            list.reserve(copies);
        }
        for (std::size_t g = 0; g < file.objects.size(); ++g) {
            const std::uint32_t m = file.objects[g].mesh;
            if (m >= kMeshes) throw std::runtime_error(std::string(rel) + " names mesh " + std::to_string(m) + " for copy " + std::to_string(g));
            copyMesh_[g] = m;
            globalOf_[m].push_back(static_cast<std::uint32_t>(g));
        }
        for (std::size_t m = 0; m < kMeshes; ++m) {
            if (globalOf_[m].empty()) throw std::runtime_error("mesh " + names_[m] + " has no copy in " + rel);
        }

        // One cache per mesh: its copies in scene order, its mesh (the scene's pin), its manifest entry (rig, unit) and its network.
        // The first input that is missing or differs stops the load, and the error names its file.
        meshes_ = kMeshes;
        for (std::size_t m = 0; m < kMeshes; ++m) {
            SharedBatchCache212::CopySet212 copySet;
            copySet.name = names_[m];
            copySet.objects.reserve(globalOf_[m].size());
            for (const std::uint32_t g : globalOf_[m]) copySet.objects.push_back(file.objects[g]);
            copySet.meshPath = file.meshPaths[m];
            copySet.meshSha256 = file.meshSha256[m];
            copySet.poolKey = names_[m];
            copySet.networkPath = kNetworks[m].path;
            copySet.networkSha256 = kNetworks[m].sha256;
            // One store budget for the whole scene, shared by the meshes (a full store per mesh kept about 563 MB of GPU
            // buffers; the cache still holds at least kMinSlots answers per mesh).
            copySet.storeBytes = SharedBatchCache212::kStoreBytes / kMeshes;
            std::string meshError;
            if (!caches_[m].LoadCopySet(copySet, meshError, ProgressFn{})) {
                throw std::runtime_error("mesh " + names_[m] + ": " + meshError);
            }
            if (progress) progress("mesh " + names_[m], 0.2f + 0.7f * static_cast<float>(m + 1) / static_cast<float>(kMeshes));
        }
        loaded_ = true;
        if (progress) progress("ready", 1.0f);
        return true;
    } catch (const std::exception& e) {
        error = e.what();
        Unload();
        return false;
    }
}

void MixedScenes213::LoadSession(bool big, const ProgressFn& progress) {
    namespace fs = std::filesystem;
    const std::string sizeName = big ? "S640" : "S160";
    const std::uint32_t copies = big ? 640u : 160u;

    // 01_collect/meshes.json: the session's meshes, and for each the idea 212 session folder and its three files.
    const std::string collectPath = dataroot::ResolveIdeaPath(kSessionIdea, kSessionCollect);
    if (collectPath.empty() || !fs::is_regular_file(collectPath)) {
        throw std::runtime_error("collect file missing: " + (collectPath.empty() ? std::string(kSessionCollect) : collectPath));
    }
    nlohmann::json doc;
    try {
        std::ifstream in(collectPath);
        doc = nlohmann::json::parse(in);
    } catch (const std::exception& e) {
        throw std::runtime_error("cannot read " + collectPath + ": " + e.what());
    }
    if (!doc.is_object() || !doc.contains("meshes") || !doc["meshes"].is_array()) {
        throw std::runtime_error("the collect file has no meshes list: " + collectPath);
    }
    const nlohmann::json& listed = doc["meshes"];
    if (listed.size() < 2 || listed.size() > kMeshes) {
        throw std::runtime_error("the session has " + std::to_string(listed.size()) + " meshes; 2 to " + std::to_string(kMeshes) +
                                 " are allowed (" + collectPath + ")");
    }
    meshes_ = listed.size();

    std::vector<SharedBatchCache212::CopySet212> sets(meshes_);
    for (std::size_t m = 0; m < meshes_; ++m) {
        const nlohmann::json& e = listed[m];
        const std::string name = e.value("name", std::string());
        if (name.empty()) throw std::runtime_error("mesh " + std::to_string(m) + " of the session has no name (" + collectPath + ")");
        const fs::path folder = fs::path(e.value("session", std::string())).lexically_normal();
        if (!dataroot::InsideSessionsRoot(folder.string())) {
            throw std::runtime_error("mesh " + name + ": its session folder is not inside the sessions root: " + folder.string());
        }
        {
            // The folder must be a finished session of idea 212 (a hand-edited list cannot point at another idea's files).
            dataroot::Session base;
            std::string why;
            if (!dataroot::ReadSession(folder.string(), base, why)) {
                throw std::runtime_error("mesh " + name + ": its session cannot be read (" + why + ")");
            }
            if (base.idea != "212" || base.status != "done") {
                throw std::runtime_error("mesh " + name + ": its session is not a finished session of idea 212: " + folder.string());
            }
        }
        // A file of the mesh's session: its name must stay inside the folder, and it must exist (else the load stops, named).
        auto fileOf = [&](const char* key) -> std::string {
            const std::string rel = e.value(key, std::string());
            const fs::path joined = (folder / rel).lexically_normal();
            if (rel.empty() || !dataroot::PathStrictlyInside(joined.string(), folder.string())) {
                throw std::runtime_error("mesh " + name + ": the " + key + " file name is not allowed: " + rel);
            }
            if (!fs::is_regular_file(joined)) {
                throw std::runtime_error("mesh " + name + ": the " + key + " file is missing (its idea 212 session may be deleted): " +
                                         joined.string());
            }
            return joined.string();
        };
        SharedBatchCache212::CopySet212& set = sets[m];
        set.name = name;
        set.meshPath = fileOf("mesh");
        set.meshSha256 = e.value("mesh_sha256", std::string());
        set.poolKey = kSessionPoolKey;
        set.manifestPath = fileOf("manifest");
        set.networkPath = fileOf("network");
        set.networkSha256 = e.value("network_sha256", std::string());
        set.storeBytes = SharedBatchCache212::kStoreBytes / meshes_; // one store budget shared by the session's meshes
        names_[m] = name;
    }

    // The scene file (02_scenes): the mesh lines name each mesh (stem and sha256 checked), the copies name their mesh.
    const std::string sceneRel = "02_scenes/" + sizeName + ".scene.txt";
    const std::string scenePath = dataroot::ResolveIdeaPath(kSessionIdea, sceneRel);
    if (scenePath.empty() || !fs::is_regular_file(scenePath)) {
        throw std::runtime_error("scene file missing: " + (scenePath.empty() ? sceneRel : scenePath));
    }
    scene::SceneFile file;
    std::string why;
    if (!scene::ReadSceneFile(scenePath, file, why)) throw std::runtime_error(why);
    if (file.meshPaths.size() != meshes_ || file.meshSha256.size() != meshes_) {
        throw std::runtime_error(scenePath + " names " + std::to_string(file.meshPaths.size()) + " meshes, not " +
                                 std::to_string(meshes_));
    }
    if (file.objects.size() != copies) throw std::runtime_error(scenePath + " does not hold " + std::to_string(copies) + " copies");
    for (std::size_t m = 0; m < meshes_; ++m) {
        const std::string stem = StemOf(file.meshPaths[m]);
        if (stem != names_[m]) throw std::runtime_error("mesh " + std::to_string(m) + " of the scene is " + stem + ", not " + names_[m]);
        if (file.meshSha256[m] != sets[m].meshSha256) throw std::runtime_error("mesh " + names_[m] + " has another sha256 in " + scenePath);
    }

    // Each copy's mesh; the copies of every mesh in scene order (the order of that mesh's cache).
    copyMesh_.assign(copies, 0u);
    keptFlag_.assign(copies, std::uint8_t{ 0 });
    for (auto& copiesOf : globalOf_) {
        copiesOf.clear();
        copiesOf.reserve(copies);
    }
    for (std::size_t g = 0; g < file.objects.size(); ++g) {
        const std::uint32_t m = file.objects[g].mesh;
        if (m >= meshes_) throw std::runtime_error(scenePath + " names mesh " + std::to_string(m) + " for copy " + std::to_string(g));
        copyMesh_[g] = m;
        globalOf_[m].push_back(static_cast<std::uint32_t>(g));
    }
    for (std::size_t m = 0; m < meshes_; ++m) {
        if (globalOf_[m].empty()) throw std::runtime_error("mesh " + names_[m] + " has no copy in " + scenePath);
        sets[m].objects.reserve(globalOf_[m].size());
        for (const std::uint32_t g : globalOf_[m]) sets[m].objects.push_back(file.objects[g]);
    }

    // One cache per mesh, from its session's mesh, manifest and network (each checked by the cache's own loader).
    for (std::size_t m = 0; m < meshes_; ++m) {
        std::string meshError;
        if (!caches_[m].LoadCopySet(sets[m], meshError, ProgressFn{})) {
            throw std::runtime_error("mesh " + names_[m] + ": " + meshError);
        }
        if (progress) progress("mesh " + names_[m], 0.2f + 0.7f * static_cast<float>(m + 1) / static_cast<float>(meshes_));
    }
}

void MixedScenes213::Unload() {
    for (SharedBatchCache212& c : caches_) c.Unload();
    for (auto& n : names_) n.clear();
    for (auto& list : globalOf_) list.clear();
    copyMesh_.clear();
    keptFlag_.clear();
    counts_ = Counts{};
    meshes_ = 0;
    loaded_ = false;
}

void MixedScenes213::SetMode(SharedBatchCache212::Mode m) noexcept {
    mode_ = m;
    for (SharedBatchCache212& c : caches_) c.SetMode(m);
}

void MixedScenes213::Decide(const Camera3D& camera, float aspect) {
    if (!loaded_) return;
    counts_ = Counts{};
    std::fill(keptFlag_.begin(), keptFlag_.end(), std::uint8_t{ 0 });
    for (std::size_t m = 0; m < meshes_; ++m) {
        SharedBatchCache212& c = caches_[m];
        c.Decide(camera, aspect);
        const SharedBatchCache212::Counts& k = c.LastCounts();
        counts_.kept += k.kept;
        counts_.hits += k.hits;
        counts_.heldHits += k.heldHits;
        counts_.misses += k.misses;
        counts_.answers += k.answers;
        counts_.served += k.served;
        counts_.whole += k.whole;
        if (k.answers > 0) ++counts_.batchedCalls; // one batched network call for this mesh
        // The cache's kept indices are its own copies (local order = globalOf_[m]).
        for (const std::uint32_t local : c.Kept()) keptFlag_[globalOf_[m][local]] = 1;
    }
}

void MixedScenes213::Submit() {
    if (!loaded_) return;
    for (std::size_t m = 0; m < meshes_; ++m) caches_[m].Submit();
}

MixedScenes213::Live MixedScenes213::SubmitWhole() {
    Live total;
    if (!loaded_) return total;
    for (std::size_t m = 0; m < meshes_; ++m) {
        const Live l = caches_[m].SubmitWhole();
        total.groups += l.groups;
        total.triangles += l.triangles;
    }
    return total;
}

MixedScenes213::Live MixedScenes213::ReadBackLagged() {
    Live total;
    if (!loaded_) return total;
    for (std::size_t m = 0; m < meshes_; ++m) {
        const Live l = caches_[m].ReadBackLagged();
        total.groups += l.groups;
        total.triangles += l.triangles;
    }
    return total;
}

std::uint32_t MixedScenes213::CopyMesh(std::size_t copy) const noexcept {
    return copy < copyMesh_.size() ? copyMesh_[copy] : 0u;
}

bool MixedScenes213::CopyKept(std::size_t copy) const noexcept {
    return copy < keptFlag_.size() && keptFlag_[copy] != 0;
}

std::size_t MixedScenes213::MeshCopyCount(std::size_t mesh) const noexcept {
    return mesh < kMeshes ? globalOf_[mesh].size() : 0;
}

const std::string& MixedScenes213::MeshName(std::size_t mesh) const noexcept {
    static const std::string kNone;
    return mesh < kMeshes ? names_[mesh] : kNone;
}

std::size_t MixedScenes213::ExtraBytes() const noexcept {
    std::size_t total = copyMesh_.capacity() * sizeof(std::uint32_t) + keptFlag_.capacity();
    for (const SharedBatchCache212& c : caches_) total += c.ExtraBytes();
    for (const auto& list : globalOf_) total += list.capacity() * sizeof(std::uint32_t);
    return total;
}

} // namespace nosp::features
