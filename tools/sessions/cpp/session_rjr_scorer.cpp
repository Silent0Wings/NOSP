// nosp_session_rjr: winner 62's rjr_scorer on the mesh of an interactive-mode session.
//
// The scorer of winning_ideas/62_classifier_rejittered_rays/cpp/src/rjr_scorer.cpp counts a split tree on rays with other
// jitter seeds. It is hard-wired to the canonical bunny (LoadBunnyMesh and the bunny's sha256). This wrapper includes that
// file unchanged and redirects only those two names to the session's mesh (environment NOSP_SESSION_MESH, the session's
// mesh.obj), so the counting code is byte for byte the winner's. The dataset's recorded mesh sha256 is still checked, now
// against the session mesh.
#include "nosp/render/MeshAsset.hpp"
#include "nosp/spatial/DatasetProvenance.hpp"

#include <cstdlib>
#include <string>

namespace nosp::render {

inline std::string SessionMeshPath() {
    const char* path = std::getenv("NOSP_SESSION_MESH");
    return path != nullptr ? std::string(path) : std::string();
}

inline MeshLoadResult LoadSessionMesh() { return LoadObjMesh(SessionMeshPath()); }

inline const std::string& SessionMeshSha() {
    static const std::string sha = [] {
        std::string hex;
        std::string error;
        if (!spatial::ComputeFileSha256Hex(SessionMeshPath(), hex, &error)) hex.clear();
        return hex;
    }();
    return sha;
}

} // namespace nosp::render

#define LoadBunnyMesh LoadSessionMesh
#define kBunnyAssetSha256 SessionMeshSha()
#define main rjr_scorer_main // the winner's entry point, called below (the build's entry-point guard wants a main here)
#include "../../../winning_ideas/62_classifier_rejittered_rays/cpp/src/rjr_scorer.cpp"
#undef main
#undef LoadBunnyMesh
#undef kBunnyAssetSha256

int main(int argc, char** argv) { return rjr_scorer_main(argc, argv); }
