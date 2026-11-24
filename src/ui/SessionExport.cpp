// "Export model" of a finished interactive session; see nosp/ui/SessionExport.hpp.
#include "nosp/ui/SessionExport.hpp"

#include "nosp/features/DataRoot.hpp"
#include "nosp/spatial/DatasetProvenance.hpp"

#include <nlohmann/json.hpp>

#include <algorithm>
#include <cctype>
#include <cstdio>
#include <ctime>
#include <filesystem>
#include <fstream>
#include <set>

#ifndef NOSP_VERSION
#define NOSP_VERSION "unknown"
#endif

namespace nosp::ui {

namespace {

namespace fs = std::filesystem;

bool EndsWith(const std::string& s, const char* tail) {
    const std::string t = tail;
    return s.size() >= t.size() && s.compare(s.size() - t.size(), t.size(), t) == 0;
}

std::string Lower(std::string s) {
    for (char& c : s) c = static_cast<char>(std::tolower(static_cast<unsigned char>(c)));
    return s;
}

std::string RoleOf(const std::string& rel) {
    const std::string l = Lower(rel);
    if (EndsWith(l, ".onnx")) return "onnx network";
    if (EndsWith(l, ".x149net") || EndsWith(l, ".x157w")) return "network (NOSP format)";
    if (l == "mesh.obj") return "mesh";
    if (l == "session.json") return "session record";
    return "learned data";
}

/// A session-relative name that stays inside the session: not empty, not absolute, no "..", no drive or stream colon.
bool SafeRelative(const std::string& rel) {
    if (rel.empty() || rel.find(':') != std::string::npos) return false;
    const fs::path p(rel);
    if (p.has_root_name() || p.has_root_directory()) return false;
    for (const fs::path& part : p.lexically_normal()) {
        if (part == "..") return false;
    }
    return true;
}

std::string SizeText(std::uintmax_t bytes) {
    char buf[32];
    if (bytes >= 1024ull * 1024ull) std::snprintf(buf, sizeof(buf), "%.1f MB", static_cast<double>(bytes) / (1024.0 * 1024.0));
    else std::snprintf(buf, sizeof(buf), "%.0f KB", std::max(1.0, static_cast<double>(bytes) / 1024.0));
    return buf;
}

std::string NowIso() {
    const std::time_t t = std::time(nullptr);
    std::tm local{};
#ifdef _WIN32
    localtime_s(&local, &t);
#else
    localtime_r(&t, &local);
#endif
    char buf[40];
    std::strftime(buf, sizeof(buf), "%Y-%m-%dT%H:%M:%S", &local);
    return buf;
}

nlohmann::json ValueOr(const nlohmann::json& j, const char* key) {
    const auto it = j.find(key);
    return it == j.end() ? nlohmann::json() : *it;
}

} // namespace

const char* NospVersion() noexcept { return NOSP_VERSION; }

std::string ExportFolderName(const std::string& idea, const std::string& sessionFolderName) {
    std::string name = sessionFolderName;
    const std::string mid = "_" + idea + "_";
    const std::size_t at = name.find(mid);
    if (!idea.empty() && at != std::string::npos) name = name.substr(0, at) + "_" + name.substr(at + mid.size());
    std::string out = "NOSP_" + idea + "_" + name;
    for (char& c : out) {
        const auto u = static_cast<unsigned char>(c);
        if (!(std::isalnum(u) || c == '-' || c == '_' || c == '.')) c = '_';
    }
    return out;
}

ExportPlan PlanSessionExport(const std::string& sessionRoot) {
    ExportPlan plan;
    const fs::path root(sessionRoot);
    plan.folderName = root.filename().string();
    nlohmann::json j;
    try {
        std::ifstream in(root / "session.json");
        if (!in) {
            plan.error = "This session has no session.json.";
            return plan;
        }
        j = nlohmann::json::parse(in);
    } catch (const std::exception&) {
        plan.error = "This session's session.json cannot be read.";
        return plan;
    }
    if (!j.is_object()) {
        plan.error = "This session's session.json cannot be read.";
        return plan;
    }
    const nlohmann::json idea = ValueOr(j, "idea");
    plan.idea = idea.is_string() ? idea.get<std::string>() : idea.is_number() ? idea.dump() : std::string();
    const nlohmann::json status = ValueOr(j, "status");
    if (!status.is_string() || status.get<std::string>() != "done") {
        plan.error = "Only a finished (done) session can be exported.";
        return plan;
    }
    std::vector<std::string> rels;
    if (const auto f = j.find("files"); f != j.end() && f->is_array()) {
        for (const auto& v : *f) {
            if (v.is_string()) rels.push_back(v.get<std::string>());
        }
    }
    if (rels.empty()) {
        plan.error = "This session lists no trained files.";
        return plan;
    }
    rels.push_back("mesh.obj");
    rels.push_back("session.json");
    std::set<std::string> seen;
    std::error_code ec;
    for (std::string rel : rels) {
        std::replace(rel.begin(), rel.end(), '\\', '/');
        if (!seen.insert(Lower(rel)).second) continue;
        if (!SafeRelative(rel)) {
            plan.error = "This session lists a file outside its folder: " + rel;
            return plan;
        }
        const fs::path src = root / fs::path(rel);
        if (fs::is_symlink(src, ec) || !fs::is_regular_file(src, ec)) {
            plan.error = "This session is incomplete: " + rel + " is missing.";
            return plan;
        }
        ExportFile file;
        file.path = rel;
        file.role = RoleOf(rel);
        file.bytes = fs::file_size(src, ec);
        if (file.role == "onnx network") plan.onnx = true;
        plan.files.push_back(std::move(file));
    }
    const bool ownNet = std::any_of(plan.files.begin(), plan.files.end(), [](const ExportFile& f) { return f.role == "network (NOSP format)"; });
    if (plan.onnx) {
        plan.kind = "onnx";
    } else if (ownNet) {
        plan.kind = "network in NOSP's own format";
        plan.note = "Idea " + plan.idea + "'s network is stored in NOSP's own format (" +
                    (plan.idea == "157" ? std::string(".x157w") : std::string(".x149net")) +
                    "), not ONNX: the export holds it with the tables it runs with.";
    } else if (plan.idea == "164") {
        plan.kind = "learned tables and data";
        plan.note = "Idea 164 has no network: the export holds its light scene; its light table is built again when the session is opened.";
    } else {
        plan.kind = "learned tables and data";
        plan.note = "Idea " + plan.idea + " learns tables and picks, not a network: the export holds those learned files, not an ONNX model.";
    }
    return plan;
}

ExportResult ExportSession(const std::string& sessionRoot, const std::string& ideaName, const std::string& pickedFolder) {
    ExportResult result;
    ExportPlan plan = PlanSessionExport(sessionRoot);
    if (!plan.error.empty()) {
        result.message = "Not exported: " + plan.error;
        return result;
    }
    std::error_code ec;
    const fs::path picked(pickedFolder);
    if (pickedFolder.empty() || !fs::is_directory(picked, ec)) {
        result.message = "Not exported: the folder " + pickedFolder + " does not exist.";
        return result;
    }
    const std::string sessions = features::dataroot::SessionsRoot();
    // the sessions folder itself, or anything in it (a session's own folder), is never written
    if (!sessions.empty() && (features::dataroot::PathStrictlyInside(pickedFolder, sessions) || fs::equivalent(picked, fs::path(sessions), ec))) {
        result.message = "Not exported: pick a folder outside the sessions folder " + sessions + ".";
        return result;
    }
    // A new folder of its own: the first free NOSP_<idea>_<name>, _2, _3, ...
    const std::string base = ExportFolderName(plan.idea, plan.folderName);
    fs::path out;
    for (int n = 1; n <= 99 && out.empty(); ++n) {
        const fs::path candidate = picked / (n == 1 ? base : base + "_" + std::to_string(n));
        if (fs::exists(candidate, ec)) continue;
        if (fs::create_directory(candidate, ec) && !ec) out = candidate;
    }
    if (out.empty()) {
        result.message = "Not exported: cannot make a new folder in " + pickedFolder + ".";
        return result;
    }
    const auto fail = [&](const std::string& why) {
        std::error_code rec;
        fs::remove_all(out, rec); // only the folder made above
        result.ok = false;
        result.message = "Not exported: " + why;
        return result;
    };
    const fs::path root(sessionRoot);
    for (ExportFile& f : plan.files) {
        const fs::path src = root / fs::path(f.path);
        const fs::path dst = (out / fs::path(f.path)).lexically_normal();
        if (!features::dataroot::PathStrictlyInside(dst.string(), out.string())) return fail("a file name leaves the export folder: " + f.path);
        fs::create_directories(dst.parent_path(), ec);
        if (ec) return fail("cannot make " + dst.parent_path().string() + ".");
        if (!fs::copy_file(src, dst, fs::copy_options::none, ec) || ec) return fail("cannot copy " + f.path + " (" + ec.message() + ").");
        std::string err;
        if (!spatial::ComputeFileSha256Hex(dst, f.sha256, &err)) return fail(err);
        f.bytes = fs::file_size(dst, ec);
        result.bytes += f.bytes;
    }
    try {
        nlohmann::json s;
        {
            std::ifstream in(root / "session.json");
            s = nlohmann::json::parse(in);
        }
        nlohmann::json j;
        j["format"] = "nosp-session-export";
        j["schema"] = 1;
        j["nosp_version"] = NospVersion();
        j["exported"] = NowIso();
        j["idea"] = { { "id", plan.idea }, { "name", ideaName } };
        j["session"] = { { "name", plan.folderName },
                         { "started", ValueOr(s, "started") },
                         { "ended", ValueOr(s, "ended") },
                         { "status", ValueOr(s, "status") } };
        j["mesh"] = { { "name", ValueOr(s, "mesh_name") },
                      { "triangles", ValueOr(s, "triangles") },
                      { "sha256", ValueOr(s, "mesh_sha256") },
                      { "file", "mesh.obj" } };
        j["settings"] = ValueOr(s, "settings");
        j["model"] = { { "onnx", plan.onnx }, { "kind", plan.kind }, { "note", plan.note } };
        nlohmann::json files = nlohmann::json::array();
        for (const ExportFile& f : plan.files) {
            files.push_back({ { "path", f.path }, { "role", f.role }, { "bytes", f.bytes }, { "sha256", f.sha256 } });
        }
        j["files"] = std::move(files);
        std::ofstream o(out / "export.json");
        o << j.dump(2) << "\n";
        if (!o) return fail("cannot write export.json.");
    } catch (const std::exception& e) {
        return fail(std::string("cannot write export.json: ") + e.what());
    }
    result.ok = true;
    result.folder = out.string();
    result.fileCount = plan.files.size();
    result.onnx = plan.onnx;
    result.message = "Exported " + std::to_string(result.fileCount) + " files (" + SizeText(result.bytes) + ") to " + result.folder +
                     (plan.onnx ? std::string(".") : ". Not an ONNX network: " + plan.kind + " (see export.json).");
    return result;
}

} // namespace nosp::ui
