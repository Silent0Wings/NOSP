// The data root of the ported winners; see nosp/features/DataRoot.hpp.
#include "nosp/features/DataRoot.hpp"

#include <nlohmann/json.hpp>

#include <algorithm>
#include <filesystem>
#include <fstream>

namespace nosp::features::dataroot {

namespace {

Session g_session;
bool g_active = false;

/// The feature an idea belongs to: 59 is shown by feature 09, 61 by feature 47.
std::string_view FeatureOf(std::string_view idea) noexcept {
    if (idea == "59") return "09";
    if (idea == "61") return "47";
    if (idea == "160" || idea == "165") return "149";
    if (idea == "162") return "146"; // 162 reads 146's table
    if (idea == "147") return "145"; // 147 draws 145's table with normal bins (one feature)
    if (idea == "62") return "56";
    if (idea == "81") return "75";
    return idea;
}

/// The recorded run's folder of an idea (the ported winners' fixed locations).
std::string RecordedDir(std::string_view idea) {
    if (idea == "09") return "winning_ideas/_output/09_recursive_node_wise_predictor/full";
    if (idea == "59") return "winning_ideas/_output/59_recursive_node_wise_confirm/full";
    if (idea == "47") return "winning_ideas/_output/47_hybrid_global_local_split/full";
    if (idea == "61") return "winning_ideas/_output/61_hybrid_root_confirm/full";
    if (idea == "56") return "winning_ideas/_output/56_classifier_vs_sah/full";
    if (idea == "75") return "winning_ideas/_output/75_root_split_bvh_index/full";
    return "winning_ideas/_output/" + std::string(idea) + "/full";
}

std::string StringOf(const nlohmann::json& j, const char* a, const char* b = nullptr) {
    for (const char* key : { a, b }) {
        if (key == nullptr) continue;
        const auto it = j.find(key);
        if (it != j.end() && it->is_string()) return it->get<std::string>();
        if (it != j.end() && it->is_number()) return it->dump();
    }
    return {};
}

} // namespace

bool ReadSession(const std::string& root, Session& out, std::string& error) {
    namespace fs = std::filesystem;
    std::error_code ec;
    const fs::path folder = fs::absolute(fs::path(root), ec);
    const fs::path file = folder / "session.json";
    std::ifstream in(file);
    if (!in) {
        error = "cannot open " + file.string();
        return false;
    }
    nlohmann::json j;
    try {
        j = nlohmann::json::parse(in);
    } catch (const std::exception& e) {
        error = std::string("not valid JSON: ") + e.what();
        return false;
    }
    if (!j.is_object()) {
        error = "session.json is not an object";
        return false;
    }
    Session s;
    s.root = folder.string();
    s.idea = StringOf(j, "idea", "idea_id");
    if (s.idea.empty()) {
        error = "session.json has no idea";
        return false;
    }
    s.status = StringOf(j, "status");
    s.created = StringOf(j, "started", "start_time");
    if (s.created.empty()) s.created = StringOf(j, "created", "start");
    s.meshSha256 = StringOf(j, "mesh_sha256", "meshSha256");
    std::string meshSource = StringOf(j, "mesh_source", "mesh");
    if (meshSource.empty()) meshSource = StringOf(j, "mesh_path");
    s.meshName = StringOf(j, "mesh_name");
    if (s.meshName.empty()) {
        std::string stem = fs::path(meshSource).filename().string();
        for (const char* ext : { ".txt", ".obj" }) {
            const std::string e = ext;
            if (stem.size() > e.size() && stem.compare(stem.size() - e.size(), e.size(), e) == 0) stem.resize(stem.size() - e.size());
        }
        s.meshName = stem.empty() ? std::string("mesh") : stem;
    }
    s.meshPath = (folder / "mesh.obj").string();
    const auto secs = j.find("train_seconds");
    if (secs != j.end() && secs->is_number()) {
        s.trainSeconds = secs->get<double>();
    } else if (const auto st = j.find("stage_seconds"); st != j.end() && st->is_object()) {
        for (const auto& kv : st->items()) {
            if (kv.value().is_number()) s.trainSeconds += kv.value().get<double>();
        }
    }
    if (const auto f = j.find("files"); f != j.end() && f->is_array()) {
        for (const auto& v : *f) {
            if (v.is_string()) s.files.push_back(v.get<std::string>());
        }
    }
    if (const auto st = j.find("settings"); st != j.end() && st->is_object()) {
        for (const char* key : { "directions", "views" }) {
            const auto d = st->find(key);
            if (d != st->end() && d->is_number_unsigned()) {
                s.directions = d->get<std::size_t>();
                break;
            }
        }
        const auto rays = st->find("rays");
        if (rays != st->end() && rays->is_number_unsigned()) s.rays = rays->get<std::size_t>();
        const auto anchors = st->find("onion_anchors");
        if (anchors != st->end() && anchors->is_number_integer()) s.onionAnchors = anchors->get<int>();
        const auto zone = st->find("zone_deg");
        if (zone != st->end() && zone->is_number()) s.zoneDeg = zone->get<float>();
        const auto sh = st->find("shells");
        if (sh != st->end() && sh->is_string() && !sh->get<std::string>().empty()) {
            const std::string text = sh->get<std::string>();
            s.shells = static_cast<std::size_t>(std::count(text.begin(), text.end(), ',')) + 1;
        }
    }
    if (const auto sm = j.find("summary"); sm != j.end() && sm->is_array()) {
        for (const auto& v : *sm) {
            if (v.is_string()) s.summary.push_back(v.get<std::string>());
        }
    }
    out = std::move(s);
    return true;
}

void SetActiveSession(const Session& session) {
    g_session = session;
    g_active = true;
}

void ClearActiveSession() {
    g_session = Session{};
    g_active = false;
}

bool HasActiveSession() noexcept { return g_active; }

const Session& ActiveSession() noexcept { return g_session; }

bool ActiveFor(std::string_view idea) noexcept {
    if (!g_active) return false;
    // a 175 session holds 169's sun tables and 171's network (feature 175 reads both through their own loaders)
    if (g_session.idea == "175" && (idea == "169" || idea == "171")) return true;
    return FeatureOf(g_session.idea) == FeatureOf(idea);
}

bool SceneSessionActive() noexcept {
    return g_active && (g_session.idea == "168" || g_session.idea == "169" || g_session.idea == "171" ||
                        g_session.idea == "174" || g_session.idea == "175");
}

std::string SceneSessionRoot() {
    if (!SceneSessionActive()) return {};
    std::string root = g_session.root;
    std::replace(root.begin(), root.end(), '\\', '/');
    return root;
}

std::string SceneSessionFile(std::string_view name) {
    if (!SceneSessionActive()) return {};
    return SceneSessionRoot() + "/scene/" + std::string(name);
}

std::string ResolveIdeaPath(std::string_view idea, std::string_view relative, std::string_view recordedPath) {
    if (ActiveFor(idea)) return (std::filesystem::path(g_session.root) / std::filesystem::path(std::string(relative))).string();
    if (!recordedPath.empty()) return std::string(recordedPath);
    return RecordedDir(idea) + "/" + std::string(relative);
}

std::string ResolveMeshPath(std::string_view idea, std::string_view recordedPath) {
    return ActiveFor(idea) ? g_session.meshPath : std::string(recordedPath);
}

std::string ExpectedMeshSha256(std::string_view idea, std::string_view recordedSha) {
    return ActiveFor(idea) ? g_session.meshSha256 : std::string(recordedSha);
}

std::size_t ExpectedViewCount(std::string_view idea, std::size_t recorded) {
    if (!ActiveFor(idea) || g_session.directions == 0 || g_session.shells == 0) return recorded;
    return g_session.directions * g_session.shells;
}

std::size_t ExpectedDirections(std::string_view idea, std::size_t recorded) {
    return ActiveFor(idea) && g_session.directions > 0 ? g_session.directions : recorded;
}

} // namespace nosp::features::dataroot
