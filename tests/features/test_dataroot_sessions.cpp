// The app's session guard (item 260, todo app-interactive-guard-recorded): sessions are read only from
// %LOCALAPPDATA%/NOSP/sessions, a session root anywhere else (the repository, a recorded run, a path with ..) is never
// read or activated, and a session file name cannot escape the session folder. CPU only, writes only under the temp folder.
#include "nosp/features/DataRoot.hpp"

#include <cstdio>
#include <cstdlib>
#include <filesystem>
#include <fstream>
#include <string>

namespace fs = std::filesystem;
namespace dr = nosp::features::dataroot;

namespace {

int g_failures = 0;

void Check(bool ok, const char* what) {
    std::printf("%s %s\n", ok ? "ok  " : "FAIL", what);
    if (!ok) ++g_failures;
}

void WriteSession(const fs::path& folder, const std::string& meshName) {
    fs::create_directories(folder);
    std::ofstream(folder / "session.json") << "{\"idea\": \"09\", \"status\": \"done\", \"mesh_name\": \"" << meshName
                                            << "\", \"files\": []}\n";
}

bool SetLocalAppData(const fs::path& value) {
#ifdef _WIN32
    return _wputenv_s(L"LOCALAPPDATA", value.wstring().c_str()) == 0;
#else
    return setenv("LOCALAPPDATA", value.string().c_str(), 1) == 0;
#endif
}

} // namespace

int main() {
    std::error_code ec;
    const fs::path base = fs::temp_directory_path(ec) / "nosp_dataroot_sessions_test";
    fs::remove_all(base, ec);
    const fs::path root = base / "NOSP" / "sessions";
    const fs::path good = root / "20261123-120000_09_torus";
    WriteSession(good, "curved_torus");
    WriteSession(root / "20261123-120001_09_bad", "../escape");
    WriteSession(base / "outside_09", "curved_torus");
    if (!SetLocalAppData(base)) {
        std::printf("FAIL cannot set LOCALAPPDATA\n");
        return 2;
    }

    Check(!dr::SessionsRoot().empty() && dr::PathStrictlyInside((root / "x").string(), dr::SessionsRoot()),
          "SessionsRoot is %LOCALAPPDATA%/NOSP/sessions");
    dr::Session ses;
    std::string error;
    Check(dr::ReadSession(good.string(), ses, error), "a session inside the root is read");
    Check(dr::SetActiveSession(ses), "a session inside the root is activated");
    const std::string inside = dr::ResolveIdeaPath("09", "05_eval/rows.json");
    Check(dr::PathStrictlyInside(inside, good.string()), "a session file resolves inside the session folder");
    Check(dr::ResolveIdeaPath("09", "../20261123-120001_09_bad/session.json").empty(), "a .. name is refused");
    Check(dr::ResolveIdeaPath("09", "../../../../winning_ideas/_output/x").empty(), "a .. name into the repository is refused");
    Check(dr::ResolveIdeaPath("09", (base / "outside_09" / "session.json").string()).empty(), "an absolute name is refused");
    dr::ClearActiveSession();
    Check(dr::ResolveIdeaPath("09", "05_eval/rows.json") == "winning_ideas/_output/09_recursive_node_wise_predictor/full/05_eval/rows.json",
          "without a session the recorded path is given (read only)");

    dr::Session other;
    Check(!dr::ReadSession((base / "outside_09").string(), other, error), "a session outside the root is not read");
    Check(!dr::ReadSession((root / ".." / "..").string() + "/outside_09", other, error), "a .. path out of the root is not read");
    Check(!dr::ReadSession(root.string(), other, error), "the root itself is not a session");
    Check(!dr::ReadSession("winning_ideas/_output/09_recursive_node_wise_predictor/full", other, error),
          "a recorded run folder is not read as a session");
    Check(!dr::ReadSession((root / "20261123-120001_09_bad").string(), other, error), "a mesh name with .. is refused");
    dr::Session forged = ses;
    forged.root = (base / "outside_09").string();
    Check(!dr::SetActiveSession(forged) && !dr::HasActiveSession(), "a session root outside the root is never activated");
    forged.root = fs::current_path(ec).string();
    Check(!dr::SetActiveSession(forged) && !dr::HasActiveSession(), "the working folder (the repository) is never a session");

    fs::remove_all(base, ec);
    std::printf("%s: %d failure(s)\n", g_failures == 0 ? "PASS" : "FAIL", g_failures);
    return g_failures == 0 ? 0 : 1;
}
