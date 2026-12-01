// The Interactive tab (item 260): start or load a session, pick a mesh and a winner, train it on that mesh with the
// sandboxed Python session runner (tools/sessions_sandbox/train_session.py --sandbox-session, a hidden child process), and
// open the trained winner in the running screen. Sessions live outside the repository, in %LOCALAPPDATA%/NOSP/sessions
// (dr::SessionsRoot()); the app lists, reads and opens sessions only there and never writes a recorded run's file. Everything runs on the main thread; the runner is polled every 250 ms, so the window keeps drawing.
// Windows and raylib code are kept apart: the dialog and the process live in FileDialogWin.cpp.
#include "nosp/ui/GuiApp.hpp"

#include "nosp/features/DataRoot.hpp"
#include "nosp/render/MeshAsset.hpp"
#include "nosp/ui/Raygui.hpp"

#include <nlohmann/json.hpp>

#include <algorithm>
#include <cctype>
#include <chrono>
#include <cmath>
#include <cstdlib>
#include <cstdio>
#include <ctime>
#include <filesystem>
#include <fstream>
#include <functional>
#include <string>
#include <vector>

namespace nosp::ui {

namespace {

namespace fs = std::filesystem;
namespace dr = features::dataroot;

constexpr Color kBackground{ 18, 20, 24, 255 };
constexpr Color kRed{ 240, 120, 110, 255 };
constexpr double kPollS = 0.25;

Rectangle Slot(int x, int y, int w, int h) {
    return Rectangle{ static_cast<float>(x), static_cast<float>(y), static_cast<float>(w), static_cast<float>(h) };
}

/// One winner the interactive mode lists. Enabled: it trains on any single mesh.
struct IdeaOption {
    const char* id;
    const char* title;
    const char* line;   ///< what it does, one plain sentence (enabled) or why it is greyed (disabled)
    bool enabled;
};

constexpr IdeaOption kIdeas[] = {
    { "09", "09 Recursive split predictor", "A network picks every split of a two-level ray-tracing tree from the view.", true },
    { "59", "59 Recursive split predictor, more views", "The same network as 09, trained on more views.", true },
    { "47", "47 Hybrid root split", "One fixed top split, and a network picks the splits under it.", true },
    { "61", "61 Hybrid root split, more views", "The same as 47, trained on more views.", true },
    { "56", "56 Split classifier", "A network picks the root split for each view; SAH builds the rest.", true },
    { "62", "62 Classifier, re-jittered rays", "56's classifier on fresh rays. Reuses a 56 session, else trains one.", true },
    { "75", "75 Nearest-neighbour root split", "Each view takes the best of 153 root splits from its neighbours.", true },
    { "81", "81 Root split timed", "75's pick timed against SAH. Reuses a 75 session, else builds one.", true },
    { "191", "191 Root split timed, fast power mode", "81 timed again in the fast power mode: the same picker as 81 on your mesh (needs a finished 75 session). Minutes on a small mesh; the 75 session takes over an hour above about 165 thousand triangles.", true },
    { "149", "149 GPU visibility", "A network hides the parts you cannot see, on the GPU.", true },
    { "160", "160 GPU visibility, onion cache", "149's network, one stored answer. Reuses a 149 session, else trains one.", true },
    { "165", "165 Configurable onion cache", "149's network, K stored answers and a zone. Reuses a 149 session, else trains one.", true },
    { "14", "14 Structure choice", "The cheapest structure for each view. No training: stores its poses and picks.", true },
    { "145", "145 Mesh table", "A network picks, per camera direction and distance, which groups to draw: stored as a table.", true },
    { "147", "147 Mesh table, normal bins", "145's table, and triangles facing away are skipped. Reuses a 145 session, else trains one.", true },
    { "168", "168 Stored table (scene)", "145's table in a scene of copies of your mesh. Reuses a 145 session, else trains one.", true },
    { "171", "171 Visibility cache (scene)", "149's network and 4 stored answers per object, in a scene of copies of your mesh.", true },
    { "174", "174 GPU bins (scene)", "168's table plus a GPU pass for the normal bins. Reuses a 145 session, else trains one.", true },
    { "125", "125 Live cache", "A cache of nearby camera positions; a new one runs a small network. Reuses a 145 session's network.", true },
    { "169", "169 Sun shadow table (scene)", "A GPU-filled table of which groups cast into the sun map, in a scene of your mesh.", true },
    { "146", "146 Caster table", "A table over light poses lists the groups that can cast a shadow.", true },
    { "162", "162 Caster table, tuned baseline", "146's table against a tuned flat test. Reuses a 146 session, else builds one.", true },
    { "175", "175 Whole frame (scene)", "Sun shadows (169) and the visibility cache (171). Reuses a 149 session, else trains one.", true },
    { "164", "164 Tiled lights", "Light lists per screen tile from a pose table, 128 lights around your mesh. The table is built when opened (about 440 MB).", true },
    { "157", "157 Grid classifier", "A network picks the root plane of the tree from 21 directions and 25 offsets.", true },
    { "180", "180 Two-layer onion (149 mode)", "149's onion cache with a second layer that runs the network ahead of the camera. Reuses a 149 session, else trains one.", true },
    { "183", "183 Curved occlusion field (one mesh)", "A curved field that skips the parts of one large statue the camera cannot see. Trained on the GPU, under a minute on a mesh of up to a million triangles.", true },
    { "190", "190 Curved occlusion field, fast power mode", "183 timed again in the fast power mode: trains the same curved field as 183 on your mesh.", true },
    { "212", "212 Batched shared cache (scene)", "Copies of one mesh share one hidden-part cache; the misses of a frame are answered by one GPU call. Trains on the GPU.", true },
    { "209", "209 Shared cache, timed (scene)", "The shared cache that 212 improves: uses the same training as 212; the app runs 212's batched call.", true },
    { "211", "211 Batched cache, median frames (scene)", "212 judged on median frames: the same training and the same batched call as 212.", true },
    { "213", "213 Mixed scene of trained meshes (scene)", "A mixed scene built from the meshes you trained with 212 (two to nine finished 212 sessions). Nothing is trained.", true },
    { "205", "205 Growth rule (tree update)", "Keeps a tree of moving boxes up to date with no network, under a 5 % quality limit. Prepares the tree and motion, then replays on the CPU.", true },
    // Added 2026-11-29. 222 and 223 train in a session and their features read it (first real sessions run 2026-11-29).
    // 220 trains nothing: the app only runs a splat scene file with six stop levels.
    { "222", "222 Small sine field (one statue)", "A 5 KB sine network that skips the parts of one statue the camera cannot see, in place of 183's stored field. Trained on the GPU.", true },
    { "223", "223 Shadow rays with the learned surface", "Trains the curved surface of one statue (as 183 does), then skips the shadow rays it already answers. Trained on the GPU.", true },
    { "220", "220 Opacity stop (splat scenes)", "Pick a splat scene file (.ksplat): the app runs it with six stop levels. Nothing is trained.", true },
    // Added 2026-11-30. 232 prepares a stop level per view for one splat scene (CPU renders; tens of minutes on a large scene).
    // Added 2026-12-01 (owner: every winner in Interactive mode unless preparing takes an hour or more). 231 runs its own
    // policy stage on the scene: 47 to 75 minutes on the record's scenes, shorter on a small one; the estimate is shown.
    // It needs the tree libraries (tools/tabular/.venv), which the training setup does not install: without them the
    // session stops in its policy stage and says so.
    { "232", "232 Splat cells and stop level per view", "Pick a splat scene file (.ksplat): cells outside the view are skipped and each view gets its own stop level. Prepared on the CPU; see the time estimate.", true },
    { "238", "238 Splat cells and stop level, 28 dB floor", "Pick a splat scene file (.ksplat): winner 232's rule with a looser picture floor (28 dB), so more is skipped. Prepared on the CPU; see the time estimate.", true },
    { "231", "231 One cache for cells and stop level", "Pick a splat scene file (.ksplat): one cache lookup gives the cells to draw and the stop level; two tree models answer on a miss. Needs the tree libraries; long on a large scene, see the time estimate.", true },
};

/// The finished idea a follow-up reuses (160 and 165 the 149 network, 62 the 56 classifier, 81 the 75 pick); empty for the rest.
/// 175 has a second base, its sun table (SecondBaseIdeaOf); this one is the base --base-session names.
const char* BaseIdeaOf(const std::string& idea) {
    if (idea == "160" || idea == "165" || idea == "180") return "149";
    if (idea == "62") return "56";
    if (idea == "81" || idea == "191") return "75";
    if (idea == "162") return "146";
    if (idea == "147" || idea == "125" || idea == "168" || idea == "174") return "145";
    if (idea == "171" || idea == "175") return "149";
    return "";
}

/// The second finished idea a follow-up reuses: 175 copies a 169 session's sun table (the newest on this mesh with the same fill
/// settings; the runner picks it, there is no choice to make here); empty for the rest.
const char* SecondBaseIdeaOf(const std::string& idea) {
    return idea == "175" ? "169" : "";
}

/// True when a done session of `idea` on the picked mesh is in the candidates (RefreshBaseCandidates).
bool HasCandidate(const std::vector<std::pair<std::string, std::string>>& cands, const std::string& idea) {
    return std::any_of(cands.begin(), cands.end(), [&](const auto& c) { return c.first == idea; });
}

/// The picker's sentence for an idea: 175's names the 169 sun table it will copy when a 169 session of this mesh exists.
std::string IdeaLineOf(const IdeaOption& idea, const std::vector<std::pair<std::string, std::string>>& cands) {
    if (std::string(idea.id) == "175" && HasCandidate(cands, "169"))
        return "Sun shadows (169) and the visibility cache (171). Reuses a 149 session and a 169 sun table, else trains/fills them.";
    return idea.line;
}

/// The feature that shows an idea: the confirmations 59 and 61 run in 09's and 47's feature; 190 in 183's, 191 in 75's
/// (as 81), 209 and 211 in 212's; 213 and 220 have their own.
std::string FeatureOfIdea(const std::string& idea) {
    if (idea == "59") return "09";
    if (idea == "61") return "47";
    if (idea == "160" || idea == "165" || idea == "180") return "149";
    if (idea == "190") return "183";
    if (idea == "62") return "56";
    if (idea == "81" || idea == "191") return "75";
    if (idea == "209" || idea == "211") return "212";
    if (idea == "162") return "146";
    if (idea == "147") return "145";
    return idea;
}

/// The idea's title as the picker lists it ("149 GPU visibility"); the id alone for an idea not in the list.
std::string IdeaTitleOf(const std::string& idea) {
    for (const IdeaOption& o : kIdeas) {
        if (idea == o.id) return o.title;
    }
    return idea;
}

/// The root the tools and scripts are found under: the repository (CMakeLists.txt) or an installed NOSP (nosp_root.txt),
/// walking up from the working directory, else from the exe's folder (render::ResolveRootDir).
fs::path RepoRoot() {
    const std::string found = render::ResolveRootDir();
    return found.empty() ? fs::current_path() : fs::path(found);
}

/// %LOCALAPPDATA%/NOSP/python: where tools/install/install_training_deps.bat installs the training Python (per user);
/// empty when LOCALAPPDATA is not set.
fs::path DepsDir() {
    const std::string sessions = dr::SessionsRoot();
    return sessions.empty() ? fs::path() : fs::path(sessions).parent_path() / "python";
}

/// The installed training Python (DepsDir()/venv); empty when LOCALAPPDATA is not set.
fs::path DepsPython() {
    const fs::path d = DepsDir();
    return d.empty() ? d : d / "venv" / "Scripts" / "python.exe";
}

/// The developer setup's Python (the repository's tools/training/.venv).
fs::path DevPython() { return RepoRoot() / "tools" / "training" / ".venv" / "Scripts" / "python.exe"; }

/// The Python the session runner and the estimates run with: the installed one first, then the developer venv;
/// empty when there is neither (the Training dependencies screen offers the install).
std::string DepsStatusState(const fs::path& depsDir);

fs::path TrainingPython() {
    std::error_code ec;
    // an install stopped half way (Main menu > Stop the install) leaves a venv without all its packages: not used
    const bool stopped = DepsStatusState(DepsDir()) == "stopped";
    for (const fs::path& p : { stopped ? fs::path() : DepsPython(), DevPython() }) {
        if (!p.empty() && fs::is_regular_file(p, ec)) return p;
    }
    return {};
}

/// The in-app installer of the training dependencies (it ships with NOSP).
fs::path DepsInstaller() { return RepoRoot() / "tools" / "install" / "install_training_deps.bat"; }

/// The training dependencies need an NVIDIA driver with CUDA 12.6 (torch 2.8.0+cu126): 560 or newer.
constexpr int kMinDriverMajor = 560;

/// The sandboxed runner the app calls (never tools/sessions/train_session.py: that one is for direct runs).
fs::path SandboxRunner() { return RepoRoot() / "tools" / "sessions_sandbox" / "train_session.py"; }

std::string Quoted(const fs::path& p) { return "\"" + p.string() + "\""; }

std::string ShortName(const std::string& path) {
    std::string stem = fs::path(path).filename().string();
    for (const char* ext : { ".txt", ".obj" }) {
        const std::string e = ext;
        if (stem.size() > e.size() && stem.compare(stem.size() - e.size(), e.size(), e) == 0) stem.resize(stem.size() - e.size());
    }
    for (char& c : stem) {
        if (!std::isalnum(static_cast<unsigned char>(c)) && c != '-' && c != '_') c = '_';
    }
    return stem.empty() ? std::string("mesh") : stem;
}

/// "20261123-141500_09_bunny" -> "2026-11-23 14:15"; empty when the name has no stamp.
std::string DateFromFolder(const std::string& name) {
    if (name.size() < 15 || name[8] != '-') return {};
    for (const std::size_t i : { 0u, 1u, 2u, 3u, 4u, 5u, 6u, 7u, 9u, 10u, 11u, 12u, 13u, 14u }) {
        if (!std::isdigit(static_cast<unsigned char>(name[i]))) return {};
    }
    return name.substr(0, 4) + "-" + name.substr(4, 2) + "-" + name.substr(6, 2) + " " + name.substr(9, 2) + ":" +
           name.substr(11, 2);
}

std::string NowStamp() {
    const std::time_t t = std::time(nullptr);
    std::tm local{};
#ifdef _WIN32
    localtime_s(&local, &t);
#else
    localtime_r(&t, &local);
#endif
    char buf[32];
    std::strftime(buf, sizeof(buf), "%Y%m%d-%H%M%S", &local);
    return buf;
}

std::string Seconds(double s) {
    const int total = static_cast<int>(s + 0.5);
    return total >= 60 ? std::string(TextFormat("%d min %02d s", total / 60, total % 60)) : std::string(TextFormat("%d s", total));
}

/// A value of the first of `keys` that is present, as text (strings and numbers); empty when none is.
std::string TextOf(const nlohmann::json& j, std::initializer_list<const char*> keys) {
    for (const char* key : keys) {
        const auto it = j.find(key);
        if (it == j.end()) continue;
        if (it->is_string()) return it->get<std::string>();
        if (it->is_number()) return it->dump();
    }
    return {};
}

double NumberOf(const nlohmann::json& j, std::initializer_list<const char*> keys, double fallback) {
    for (const char* key : keys) {
        const auto it = j.find(key);
        if (it != j.end() && it->is_number()) return it->get<double>();
    }
    return fallback;
}

/// "~12 s", "~4 min", "~1.5 h": a rough time, short enough for a list row.
std::string Approx(double s) {
    if (s < 90.0) return std::string(TextFormat("~%d s", std::max(1, static_cast<int>(s + 0.5))));
    if (s < 5400.0) return std::string(TextFormat("~%d min", static_cast<int>(s / 60.0 + 0.5)));
    return std::string(TextFormat("~%.1f h", s / 3600.0));
}

/// The chosen mesh as the estimates know it: path | triangles.
std::string MeshKey(const InteractiveState& s) { return s.meshPath + "|" + std::to_string(s.meshTriangles); }

std::string EstimateKey(const InteractiveState& s, const std::string& idea, bool quick) {
    return MeshKey(s) + "|" + idea + "|" + (quick ? "quick" : "full");
}

/// The layout scale of this frame (UiScale) and a pixel helper: px(40) is 40 at 1280 x 720, 60 at 1920 x 1080.
struct Px {
    float u = UiScale();
    int operator()(float v) const { return static_cast<int>(std::lround(v * u)); }
};

// The interactive screens' keys (the rest is the mouse): BackButton reads Esc from this table, the shortcut panel lists it.
constexpr Shortcut kInteractiveKeys[] = {
    { kShortcutsKey, "H", "this shortcut list on / off" },
    { KEY_ESCAPE, "Esc", "back (the previous screen)" },
    kMainMenuShortcut, // read by MainMenuControl (GuiApp.cpp)
};
constexpr std::size_t kInteractiveKeyCount = sizeof(kInteractiveKeys) / sizeof(kInteractiveKeys[0]);

/// Back-button row shared by the screens; true when Back is pressed (or Esc).
bool BackButton(int y) {
    const Px px;
    return GuiButton(Slot(px(40), y, px(160), px(44)), "Back") || IsKeyPressed(kInteractiveKeys[1].key);
}

/// The y of the bottom button row (Back, Next, ...).
int ButtonRowY() {
    const Px px;
    return GetScreenHeight() - px(24) - px(44);
}

void Header(const char* title, const char* sub) {
    const Px px;
    DrawText(title, px(40), px(26), px(30), RAYWHITE);
    if (sub != nullptr) DrawText(sub, px(40), px(66), px(18), GRAY);
}

/// `text` cut to fit `maxWidth` at `size`, with "..." when it was cut.
std::string Fit(const std::string& text, int maxWidth, int size) {
    if (MeasureText(text.c_str(), size) <= maxWidth) return text;
    std::string t = text;
    while (!t.empty() && MeasureText((t + "...").c_str(), size) > maxWidth) t.pop_back();
    while (!t.empty() && t.back() == ' ') t.pop_back();
    return t + "...";
}

/// The "error" a failed session's session.json holds, without its Python type ("StageFailed: ..." -> "..."); empty when none.
std::string SessionError(const std::string& folder) {
    try {
        std::ifstream in(fs::path(folder) / "session.json");
        if (!in) return {};
        const nlohmann::json j = nlohmann::json::parse(in, nullptr, false);
        if (!j.is_object() || !j.contains("error") || !j["error"].is_string()) return {};
        std::string e = j["error"].get<std::string>();
        for (const char* prefix : { "StageFailed: ", "RuntimeError: " }) {
            const std::string p = prefix;
            if (e.compare(0, p.size(), p) == 0) e.erase(0, p.size());
        }
        return e;
    } catch (...) {
        return {};
    }
}

/// %LOCALAPPDATA%/NOSP/python/status.json's "state" ("" when there is none or it cannot be read).
std::string DepsStatusState(const fs::path& depsDir) {
    if (depsDir.empty()) return {};
    try {
        std::ifstream in(depsDir / "status.json");
        if (!in) return {};
        const nlohmann::json j = nlohmann::json::parse(in, nullptr, false);
        return j.is_object() ? TextOf(j, { "state" }) : std::string();
    } catch (...) {
        return {};
    }
}

/// True for a splat scene file (.ksplat), by its extension.
bool IsSplatFile(const std::string& path) {
    std::string ext = fs::path(path).extension().string();
    std::transform(ext.begin(), ext.end(), ext.begin(), [](unsigned char c) { return static_cast<char>(std::tolower(c)); });
    return ext == ".ksplat";
}

/// True for the winners that run on a splat scene file and on nothing else.
bool IsSplatIdea(const std::string& id) { return id == "220" || id == "232" || id == "231" || id == "238"; }

/// True when `idea` can be trained on the chosen file: a splat winner on a splat scene, any other winner on a mesh.
bool IdeaFitsFile(const InteractiveState& s, const IdeaOption& idea) { return idea.enabled && IsSplatIdea(idea.id) == s.meshIsSplat; }

/// The unit of the chosen file's count, for the screens: triangles of a mesh, splats of a splat scene.
const char* CountWord(const InteractiveState& s) { return s.meshIsSplat ? "splats" : "triangles"; }

/// The splat count of a .ksplat file (its header, bytes 16 to 19, as the session runner reads it); 0 when it cannot be read.
std::size_t SplatCountOf(const std::string& path) {
    std::ifstream in(fs::path(path), std::ios::binary);
    unsigned char head[20] = {};
    if (!in.read(reinterpret_cast<char*>(head), sizeof(head))) return 0;
    return static_cast<std::size_t>(head[16]) | (static_cast<std::size_t>(head[17]) << 8) |
           (static_cast<std::size_t>(head[18]) << 16) | (static_cast<std::size_t>(head[19]) << 24);
}

/// Loads `absolute` to count its triangles and keeps it as the chosen mesh (the dialog's and the smoke option's way in).
/// A splat scene file is not a mesh: its header gives the splat count, and only the splat winners are offered for it.
void TestLoadMesh(InteractiveState& s, const std::string& absolute, const std::string& label) {
    s.meshPath = absolute;
    s.meshLabel = label;
    s.meshTriangles = 0;
    s.meshIsSplat = IsSplatFile(absolute);
    s.meshError.clear();
    s.ideaSel = -1; // a new file: the winner is chosen again (a splat scene and a mesh take different winners)
    if (s.meshIsSplat) {
        s.meshTriangles = SplatCountOf(absolute);
        if (s.meshTriangles == 0) s.meshError = "The splat scene file could not be read or holds no splats.";
        return;
    }
    const render::MeshLoadResult mesh = render::LoadObjMesh(absolute);
    if (!mesh.ok) s.meshError = "The file could not be read.";
    else if (mesh.mesh.Empty()) s.meshError = "The file has no triangles.";
    else s.meshTriangles = mesh.mesh.triangles.size();
}

} // namespace

// ---- entering ---------------------------------------------------------------------------------

void GuiApp::EnterSessionStart() {
    inter_.loadNote.clear();
    if (!inter_.exportJob.valid()) inter_.exportNote.clear();
    screen_ = Screen::SessionStart;
}

void GuiApp::FrameSessionStart() {
    bool back = false;
    bool newSession = false;
    bool loadSession = false;
    const Px px;
    const int textW = GetScreenWidth() - px(420) - px(40);
    BeginDrawing();
    ClearBackground(kBackground);
    Header("Interactive mode", "Train a winner on a mesh of your own, then use it. Every training is kept as a session.");
    if (GuiButton(Slot(px(40), px(130), px(360), px(70)), "New session")) newSession = true;
    DrawWrapped("Pick a mesh and a winner, train it, then run it.", px(420), px(152), textW, px(18), LIGHTGRAY);
    if (GuiButton(Slot(px(40), px(220), px(360), px(70)), "Load session")) loadSession = true;
    DrawWrapped("Open a session you trained before. No training again.", px(420), px(242), textW, px(18), LIGHTGRAY);
    bool deps = false;
    if (GuiButton(Slot(px(40), px(310), px(360), px(70)), "Training dependencies")) deps = true;
    {
        std::error_code ec;
        const fs::path installed = DepsPython();
        const bool stopped = DepsStatusState(DepsDir()) == "stopped";
        const char* depsText = stopped ? "The last install was stopped before it finished: open this to run it again."
                               : !installed.empty() && fs::is_regular_file(installed, ec)
                                   ? "Installed for you (Python 3.9 and PyTorch with CUDA). Repair or remove them here."
                               : fs::is_regular_file(DevPython(), ec)
                                   ? "Training uses the developer venv (tools/training/.venv). An install for you is optional."
                                   : "Not installed yet: training needs them (about 3 GB download, once).";
        DrawWrapped(depsText, px(420), px(332), textW, px(18), LIGHTGRAY);
    }
    if (!inter_.loadNote.empty()) DrawWrapped(inter_.loadNote, px(40), px(410), GetScreenWidth() - px(80), px(18), kRed);
    back = BackButton(ButtonRowY() - px(20));
    DrawText("Esc: back to the menu", px(40), GetScreenHeight() - px(30), px(16), GRAY);
    MainMenuControl();
    DrawShortcuts(kInteractiveKeys, kInteractiveKeyCount);
    EndDrawing();
    if (mainMenuAsked_) return; // Main menu: nothing else this screen asked for happens (HandleMainMenuAsk follows)

    if (back) {
        screen_ = Screen::Menu;
    } else if (deps) {
        EnterTrainingDeps();
    } else if (newSession) {
        inter_.meshes.clear();
        const auto add = [&](const std::string& label, const std::string& rel) {
            if (!render::ResolveAssetPath(rel).empty()) inter_.meshes.push_back(InteractiveMesh{ label, rel });
        };
        add("Bunny", "external/3d/bunny.obj.txt");
        for (int i = 1; i <= 4; ++i) add("Dragon, resolution " + std::to_string(i), "external/3d/dragon_res" + std::to_string(i) + ".obj.txt");
        std::error_code ec;
        const std::string modelsDir = render::ResolveAssetPath("assets/models/README.md");
        if (!modelsDir.empty()) {
            std::vector<std::string> names;
            for (const auto& e : fs::directory_iterator(fs::path(modelsDir).parent_path(), ec)) {
                const std::string n = e.path().filename().string();
                if (n.size() > 8 && n.compare(n.size() - 8, 8, ".obj.txt") == 0) names.push_back(n);
            }
            std::sort(names.begin(), names.end());
            for (const std::string& n : names) add("Model: " + n.substr(0, n.size() - 8), "assets/models/" + n);
        }
        add("Suzanne, level 0", "assets/canonical/suzane_lvl_0.obj");
        add("Suzanne, level 1", "assets/canonical/suzane_lvl_1.obj");
        inter_.meshSel = -1;
        inter_.meshPath.clear();
        inter_.meshLabel.clear();
        inter_.meshTriangles = 0;
        inter_.meshIsSplat = false;
        inter_.meshError.clear();
        inter_.ideaSel = -1;
        screen_ = Screen::PickMesh;
    } else if (loadSession) {
        RefreshSessions();
        screen_ = Screen::LoadSession;
    }
}

// ---- mesh -------------------------------------------------------------------------------------

void GuiApp::FramePickMesh() {
    bool back = false;
    bool next = false;
    bool choose = false;
    int picked = -1;
    const Px px;
    const int listTop = px(110);
    const int by = ButtonRowY();
    // the rows and the Choose button fit above the button row: the rows shrink (not below 22 px) when there are many meshes
    const int rows = static_cast<int>(inter_.meshes.size());
    const int rowH = std::max(22, std::min(px(38), (by - px(20) - px(48) - listTop) / std::max(1, rows)));
    const int infoX = px(470);
    const int infoW = GetScreenWidth() - infoX - px(40);
    BeginDrawing();
    ClearBackground(kBackground);
    Header("Pick a mesh", "A shipped mesh, or any OBJ file of your own.");
    GuiSetStyle(DEFAULT, TEXT_SIZE, std::min(px(18), rowH - 10));
    for (std::size_t i = 0; i < inter_.meshes.size(); ++i) {
        const int y = listTop + static_cast<int>(i) * rowH;
        bool on = inter_.meshSel == static_cast<int>(i);
        GuiToggle(Slot(px(40), y, px(380), rowH - 4), inter_.meshes[i].label.c_str(), &on);
        if (on && inter_.meshSel != static_cast<int>(i)) picked = static_cast<int>(i);
    }
    GuiSetStyle(DEFAULT, TEXT_SIZE, px(18));
    const int chooseY = listTop + rows * rowH + px(8);
    if (GuiButton(Slot(px(40), chooseY, px(380), px(40)), "Choose a mesh or splat scene file...")) choose = true;

    DrawText("Chosen mesh", infoX, listTop, px(18), GRAY);
    int iy = listTop + px(28);
    if (!inter_.meshLabel.empty()) {
        DrawText(Fit(inter_.meshLabel, infoW, px(22)).c_str(), infoX, iy, px(22), ORANGE);
        iy += px(34);
        iy += DrawWrapped(inter_.meshPath, infoX, iy, infoW, px(14), GRAY) + px(10);
    } else {
        DrawText("None yet.", infoX, iy, px(20), GRAY);
        iy += px(40);
    }
    if (!inter_.meshError.empty()) {
        DrawWrapped(inter_.meshError, infoX, iy, infoW, px(18), kRed);
    } else if (inter_.meshTriangles > 0) {
        DrawText(TextFormat("%zu %s", inter_.meshTriangles, CountWord(inter_)), infoX, iy, px(20), GREEN);
    }
    back = BackButton(by);
    GuiSetState(inter_.meshTriangles > 0 && inter_.meshError.empty() ? STATE_NORMAL : STATE_DISABLED);
    if (GuiButton(Slot(px(220), by, px(240), px(44)), "Next: pick a winner")) next = true;
    GuiSetState(STATE_NORMAL);
    MainMenuControl();
    DrawShortcuts(kInteractiveKeys, kInteractiveKeyCount);
    EndDrawing();
    if (mainMenuAsked_) return; // Main menu: nothing else this screen asked for happens (HandleMainMenuAsk follows)

    const auto testLoad = [&](const std::string& absolute, const std::string& label) { TestLoadMesh(inter_, absolute, label); };
    if (picked >= 0) {
        inter_.meshSel = picked;
        testLoad(render::ResolveAssetPath(inter_.meshes[static_cast<std::size_t>(picked)].relative),
                 inter_.meshes[static_cast<std::size_t>(picked)].label);
    }
    if (choose) {
        const std::string file = ChooseObjFileDialog(); // modal: the window waits while it is open
        if (!file.empty()) {
            inter_.meshSel = -1;
            testLoad(file, fs::path(file).filename().string());
        }
    }
    if (back) screen_ = Screen::SessionStart;
    if (next) {
        RefreshBaseCandidates();
        inter_.baseSel = -1;
        screen_ = Screen::PickIdea;
    }
}

void GuiApp::RefreshBaseCandidates() {
    // The done sessions of this mesh (by short name; the runner checks the file bytes) that a follow-up idea can reuse.
    inter_.baseCands.clear();
    const std::string rootText = dr::SessionsRoot();
    if (rootText.empty()) return;
    const fs::path dir = rootText;
    std::error_code ec;
    if (!fs::is_directory(dir, ec)) return;
    const std::string mesh = ShortName(inter_.meshPath);
    for (const auto& e : fs::directory_iterator(dir, ec)) {
        if (!e.is_directory(ec) || !fs::exists(e.path() / "session.json", ec)) continue;
        dr::Session ses;
        std::string error;
        try {
            if (!dr::ReadSession(e.path().string(), ses, error) || ses.status != "done" || ses.meshName != mesh) continue;
        } catch (...) {
            continue;
        }
        inter_.baseCands.emplace_back(ses.idea, e.path().filename().string());
    }
    std::sort(inter_.baseCands.begin(), inter_.baseCands.end(),
              [](const auto& a, const auto& b) { return a.second > b.second; }); // newest first
}

// ---- idea -------------------------------------------------------------------------------------

void GuiApp::QueueEstimates() {
    // One runner call per mesh (--idea all) answers every idea, quick and full: asked once, unless it is queued, running or done.
    InteractiveState& s = inter_;
    if (s.meshPath.empty() || s.meshTriangles == 0) return;
    const std::string mesh = MeshKey(s);
    if (s.estDone.count(mesh) != 0) return;
    if (std::find(s.estQueue.begin(), s.estQueue.end(), mesh) != s.estQueue.end()) return;
    for (const auto& job : s.estJobs) {
        if (job.key == mesh) return;
    }
    s.estQueue.push_back(mesh);
}

namespace {

/// True while the estimate of `key` can still come: its mesh's runner call is queued or running.
bool EstimatePending(const InteractiveState& s, const std::string& key) {
    if (s.estimates.find(key) != s.estimates.end()) return false;
    const std::string mesh = MeshKey(s);
    if (s.estDone.count(mesh) != 0) return false;
    return true; // queued, running, or about to be queued by this frame's QueueEstimates
}

} // namespace

void GuiApp::PumpEstimates() {
    // `train_session.py --estimate --idea all` in a hidden child per mesh; the UI only reads the finished answers.
    InteractiveState& s = inter_;
    for (std::size_t i = 0; i < s.estJobs.size();) {
        InteractiveState::EstimateJob& job = s.estJobs[i];
        if (job.process->Running()) {
            ++i;
            continue;
        }
        const std::string meshKey = job.key;
        try {
            std::ifstream in(job.file);
            const nlohmann::json j = nlohmann::json::parse(in, nullptr, false);
            if (j.is_object() && j.contains("estimates") && j["estimates"].is_array() && job.process->ExitCode() == 0) {
                for (const auto& e : j["estimates"]) {
                    if (!e.is_object()) continue;
                    const std::string key = meshKey + "|" + e.value("idea", std::string()) + "|" +
                                            (e.value("quick", false) ? "quick" : "full");
                    TimeEstimate est;
                    if (e.contains("stages") && e["stages"].is_array()) {
                        est.total = e.value("total_seconds", 0.0);
                        est.note = e.value("note", std::string());
                        est.source = e.value("source", std::string());
                        for (const auto& st : e["stages"]) est.stages.emplace_back(st.value("name", std::string()), st.value("seconds", 0.0));
                        est.ready = est.total > 0.0;
                    }
                    est.failed = !est.ready;
                    s.estimates[key] = est;
                }
            }
        } catch (...) {
            // an unreadable answer: the keys stay missing, and estDone below makes them "no estimate"
        }
        s.estDone.insert(meshKey);
        std::error_code rec;
        fs::remove(job.file, rec);
        s.estJobs.erase(s.estJobs.begin() + static_cast<std::ptrdiff_t>(i));
    }
    if (s.estQueue.empty() || s.estJobs.size() >= 2) return; // nothing to start (the Python and the root are looked up only then)
    const fs::path python = TrainingPython();
    const std::string sessionsText = dr::SessionsRoot();
    const fs::path sessions = sessionsText;
    while (!s.estQueue.empty() && s.estJobs.size() < 2) {
        const std::string key = s.estQueue.front();
        s.estQueue.erase(s.estQueue.begin());
        // key = mesh path | triangles
        const std::size_t bar = key.rfind('|');
        const std::string mesh = key.substr(0, bar), tris = key.substr(bar + 1);
        std::error_code ec;
        if (!sessionsText.empty()) fs::create_directories(sessions, ec);
        InteractiveState::EstimateJob job;
        job.key = key;
        // one output file per mesh: two meshes asked for at the same time never share a file
        job.file = (sessions / ("estimate_" + std::to_string(std::hash<std::string>{}(key)) + ".tmp.json")).string();
        job.process = std::make_unique<ChildProcess>();
        std::string error;
        const std::string args = "-I " + Quoted(SandboxRunner()) + " --sandbox-session --idea all --mesh \"" + mesh +
                                 "\" --triangles " + tris + " --estimate";
        if (sessionsText.empty() || python.empty() ||
            !job.process->Start(python.string(), args, sessions.string(), job.file, error)) {
            s.estDone.insert(key); // no runner: every key of this mesh shows "no estimate"
            continue;
        }
        s.estJobs.push_back(std::move(job));
    }
}

void GuiApp::FramePickIdea() {
    bool back = false;
    bool start = false;
    int picked = -1;
    QueueEstimates(); // one runner call for this mesh, unless it was asked already
    PumpEstimates();
    const Px px;
    const int screenW = GetScreenWidth();
    const int left = px(40);
    const int right = screenW - px(40);
    const int by = ButtonRowY();
    constexpr int kCount = static_cast<int>(sizeof(kIdeas) / sizeof(kIdeas[0]));
    // Below the list: the hovered (else the selected) winner's full description and its estimate's details, four lines.
    const int dsize = px(15);
    const int dline = dsize + 4;
    const int detailTop = by - px(14) - 4 * dline;
    const int listTop = px(96);
    // Only the winners that take this kind of file are listed: the splat winners for a splat scene, the others for a mesh.
    std::vector<int> rows;
    for (int i = 0; i < kCount; ++i) {
        if (IsSplatIdea(kIdeas[i].id) == inter_.meshIsSplat) rows.push_back(i);
    }
    const int nRows = std::max(1, static_cast<int>(rows.size()));
    const int rowH = std::clamp((detailTop - px(8) - listTop) / nRows, 12, px(30));
    const int fs = std::clamp(rowH - 5, 10, px(16));
    // The estimate column: "~3 min quick, ~20 min full", "estimating..." while the runner works, "no estimate" when it failed.
    const auto rowEstimate = [&](const IdeaOption& idea) {
        const std::string qk = EstimateKey(inter_, idea.id, true), fk = EstimateKey(inter_, idea.id, false);
        if (EstimatePending(inter_, qk) || EstimatePending(inter_, fk)) return std::string("estimating...");
        const auto q = inter_.estimates.find(qk), f = inter_.estimates.find(fk);
        const bool qOk = q != inter_.estimates.end() && q->second.ready, fOk = f != inter_.estimates.end() && f->second.ready;
        if (!qOk && !fOk) return std::string("no estimate");
        return (qOk ? Approx(q->second.total) : std::string("?")) + " quick, " + (fOk ? Approx(f->second.total) : std::string("?")) + " full";
    };
    std::vector<std::string> estTexts(static_cast<std::size_t>(kCount));
    int titleW = 0, estW = MeasureText("estimating...", fs);
    for (const int i : rows) {
        titleW = std::max(titleW, MeasureText(kIdeas[i].title, fs));
        if (IdeaFitsFile(inter_, kIdeas[i])) estTexts[static_cast<std::size_t>(i)] = rowEstimate(kIdeas[i]);
        estW = std::max(estW, MeasureText(estTexts[static_cast<std::size_t>(i)].c_str(), fs));
    }
    titleW += px(24);
    const int estX = left + titleW + px(14);
    const int descX = estX + estW + px(18);
    const int descW = std::max(px(120), right - descX);
    const Vector2 mouse = GetMousePosition();
    int hovered = -1;

    BeginDrawing();
    ClearBackground(kBackground);
    Header("Pick a winner", TextFormat("%s: %s, %zu %s", inter_.meshIsSplat ? "Splat scene" : "Mesh", inter_.meshLabel.c_str(),
                                       inter_.meshTriangles, CountWord(inter_)));
    GuiSetStyle(DEFAULT, TEXT_SIZE, fs);
    for (std::size_t r = 0; r < rows.size(); ++r) {
        const int i = rows[r];
        const IdeaOption& idea = kIdeas[i];
        const int y = listTop + static_cast<int>(r) * rowH;
        const int ty = y + (rowH - 3 - fs) / 2;
        if (CheckCollisionPointRec(mouse, Slot(left, y, right - left, rowH))) hovered = i;
        bool on = inter_.ideaSel == i;
        // a row is greyed out only when the winner itself is switched off (its line says why)
        const bool fits = IdeaFitsFile(inter_, idea);
        GuiSetState(fits ? STATE_NORMAL : STATE_DISABLED);
        GuiToggle(Slot(left, y, titleW, rowH - 3), idea.title, &on);
        GuiSetState(STATE_NORMAL);
        if (fits && on && inter_.ideaSel != i) picked = i;
        if (fits) DrawText(estTexts[static_cast<std::size_t>(i)].c_str(), estX, ty, fs, ORANGE);
        // one line per row: a description longer than the window is cut here and shown whole in the detail below
        DrawText(Fit(IdeaLineOf(idea, inter_.baseCands), descW, fs).c_str(), descX, ty, fs, fits ? RAYWHITE : GRAY);
    }
    GuiSetStyle(DEFAULT, TEXT_SIZE, px(18));

    const int shown = hovered >= 0 ? hovered : inter_.ideaSel;
    if (shown >= 0) {
        const IdeaOption& idea = kIdeas[shown];
        int dy = detailTop;
        std::vector<std::string> lines = WrapText(std::string(idea.title) + ": " + IdeaLineOf(idea, inter_.baseCands), right - left, dsize);
        if (lines.size() > 2) {
            lines.resize(2);
            lines[1] = Fit(lines[1] + " ...", right - left, dsize);
        }
        for (const std::string& l : lines) {
            DrawText(l.c_str(), left, dy, dsize, RAYWHITE);
            dy += dline;
        }
        // the estimate in words: which size the training runs at, where the number comes from, and the remark (a long fill, memory)
        const bool quick = options_.smokeQuick;
        const auto e = inter_.estimates.find(EstimateKey(inter_, idea.id, quick));
        std::string est;
        if (EstimatePending(inter_, EstimateKey(inter_, idea.id, quick))) {
            est = "Estimating the training time...";
        } else if (e == inter_.estimates.end() || !e->second.ready) {
            est = "No time estimate for this winner on this mesh.";
        } else {
            est = std::string("Training here runs the ") + (quick ? "quick" : "full") + " size: about " + Approx(e->second.total).substr(1) +
                  (e->second.source.find("past") != std::string::npos ? " (from your past sessions on a mesh of this size)." : " (from the model).");
            if (!e->second.note.empty()) est += " Note: " + e->second.note + ".";
        }
        std::vector<std::string> estLines = WrapText(est, right - left, dsize);
        const std::size_t room = static_cast<std::size_t>(4 - static_cast<int>(lines.size()));
        if (estLines.size() > room) {
            estLines.resize(room);
            if (!estLines.empty()) estLines.back() = Fit(estLines.back() + " ...", right - left, dsize);
        }
        for (const std::string& l : estLines) {
            DrawText(l.c_str(), left, dy, dsize, ORANGE);
            dy += dline;
        }
    }

    back = BackButton(by);
    GuiSetState(inter_.ideaSel >= 0 ? STATE_NORMAL : STATE_DISABLED);
    if (GuiButton(Slot(px(220), by, px(240), px(44)), "Start training")) start = true;
    GuiSetState(STATE_NORMAL);
    // Follow-up ideas: which finished session they reuse, and idea 165's cache settings.
    bool cycleBase = false;
    int kStep = 0, zStep = 0;
    const std::string chosenIdea = inter_.ideaSel >= 0 ? kIdeas[inter_.ideaSel].id : std::string();
    const std::string baseIdea = BaseIdeaOf(chosenIdea);
    std::vector<std::string> candidates;
    for (const auto& c : inter_.baseCands) {
        if (c.first == baseIdea) candidates.push_back(c.second);
    }
    if (!baseIdea.empty()) {
        const int baseX = px(480), baseW = px(340);
        std::string label = "Idea " + baseIdea + " session: newest on this mesh";
        if (candidates.empty()) label = "Idea " + baseIdea + " session: none, train one first";
        else if (inter_.baseSel >= 0 && inter_.baseSel < static_cast<int>(candidates.size())) label = candidates[static_cast<std::size_t>(inter_.baseSel)];
        GuiSetStyle(DEFAULT, TEXT_SIZE, px(15));
        cycleBase = GuiButton(Slot(baseX, by, baseW, px(44)), Fit(label, baseW - px(12), px(15)).c_str());
        GuiSetStyle(DEFAULT, TEXT_SIZE, px(18));
        const std::string second = SecondBaseIdeaOf(chosenIdea);
        if (!second.empty()) {
            // the second base (175's sun table): shown, not chosen; the runner copies the newest matching one, else fills it
            const int sx = baseX + baseW + px(20), sw = std::max(px(120), right - sx);
            const std::string text = HasCandidate(inter_.baseCands, second)
                                         ? "Idea " + second + " sun table: newest on this mesh, copied"
                                         : "Idea " + second + " sun table: none, filled here";
            DrawText(Fit(text, sw, px(15)).c_str(), sx, by + px(14), px(15), LIGHTGRAY);
        }
        if (chosenIdea == "165") {
            const int kx = baseX + baseW + px(20), zx = kx + px(150), cy = by + px(18), b = px(26);
            DrawText("Stored answers K", kx, by, px(14), LIGHTGRAY);
            if (GuiButton(Slot(kx, cy, b, b), "-")) kStep = -1;
            DrawText(TextFormat("%d", inter_.onionAnchors), kx + b + px(8), cy + px(4), px(18), ORANGE);
            if (GuiButton(Slot(kx + px(70), cy, b, b), "+")) kStep = 1;
            DrawText("Zone (degrees)", zx, by, px(14), LIGHTGRAY);
            if (GuiButton(Slot(zx, cy, b, b), "-")) zStep = -1;
            DrawText(TextFormat("%d", inter_.zoneDeg), zx + b + px(8), cy + px(4), px(18), ORANGE);
            if (GuiButton(Slot(zx + px(70), cy, b, b), "+")) zStep = 1;
        }
    }
    MainMenuControl();
    DrawShortcuts(kInteractiveKeys, kInteractiveKeyCount);
    EndDrawing();
    if (mainMenuAsked_) return; // Main menu: nothing else this screen asked for happens (HandleMainMenuAsk follows)

    if (kStep != 0) inter_.onionAnchors = std::clamp(kStep > 0 ? inter_.onionAnchors * 2 : inter_.onionAnchors / 2, 1, 64);
    if (zStep != 0) inter_.zoneDeg = std::clamp(inter_.zoneDeg + zStep, 1, 8);
    if (cycleBase && !candidates.empty()) {
        ++inter_.baseSel; // -1 (newest) -> 0 -> 1 ... -> back to newest
        if (inter_.baseSel >= static_cast<int>(candidates.size())) inter_.baseSel = -1;
    }
    if (picked >= 0 && picked != inter_.ideaSel) inter_.baseSel = -1;
    if (picked >= 0) inter_.ideaSel = picked;
    if (back) screen_ = Screen::PickMesh;
    if (start && inter_.ideaSel >= 0) StartTraining();
}

// ---- training ---------------------------------------------------------------------------------

void GuiApp::StartTraining() {
    InteractiveState& s = inter_;
    if (s.process) FinishCancel(); // an earlier run still stopping: ended and marked now, before its folder is forgotten
    s.process.reset();
    s.ideaId = kIdeas[s.ideaSel].id;
    s.stage = "Starting";
    s.stageIndex = 0;
    s.stageCount = 0;
    s.fraction = 0.0f;
    s.lastLine.clear();
    s.trainError.clear();
    s.trainDone = false;
    s.trainFailed = false;
    s.trainCancelled = false;
    s.cancelling = false;
    s.quick = options_.smokeQuick;
    QueueEstimates(); // the chosen idea's estimate, if this mesh was not asked yet (the training screen reads it)
    s.stageSeen.clear();
    s.stageStartElapsed = 0.0;
    s.lastOutputS = GetTime();
    s.startS = GetTime();
    s.endS = 0.0;
    s.lastPollS = 0.0;
    screen_ = Screen::Training;

    const fs::path python = TrainingPython();
    const fs::path script = SandboxRunner();
    const std::string sessionsText = dr::SessionsRoot();
    std::error_code ec;
    if (sessionsText.empty()) {
        s.trainFailed = true;
        s.trainError = "LOCALAPPDATA is not set: sessions are kept in %LOCALAPPDATA%\\NOSP\\sessions.";
        return;
    }
    const fs::path sessions = sessionsText;
    if (python.empty()) {
        // no training Python yet: the screen that installs it (Training dependencies), not an error
        s.trainFailed = true;
        s.trainError = "Training needs its Python packages first: Interactive mode > Training dependencies.";
        EnterTrainingDeps();
        return;
    }
    if (!fs::exists(script, ec)) {
        s.trainFailed = true;
        s.trainError = "The session runner is missing: " + script.string();
        return;
    }
    const std::string name = NowStamp() + "_" + s.ideaId + "_" + ShortName(s.meshPath);
    s.outDir = (sessions / name).string();
    fs::create_directories(sessions, ec);
    s.runnerLog = (sessions / (name + ".runner.log")).string();
    std::string args = "-I " + Quoted(script) + " --sandbox-session --idea " + s.ideaId + " --mesh \"" + s.meshPath +
                       "\" --out " + Quoted(fs::path(s.outDir)) + (s.quick ? " --quick" : "");
    if (s.ideaId == "165") args += " --anchors " + std::to_string(s.onionAnchors) + " --zone-deg " + std::to_string(s.zoneDeg);
    const std::string baseIdea = BaseIdeaOf(s.ideaId);
    if (!baseIdea.empty() && s.baseSel >= 0) {
        int n = 0;
        for (const auto& c : s.baseCands) {
            if (c.first != baseIdea) continue;
            if (n++ == s.baseSel) args += " --base-session " + Quoted(sessions / c.second);
        }
    }
    s.process = std::make_unique<ChildProcess>();
    std::string error;
    if (!s.process->Start(python.string(), args, sessions.string(), s.runnerLog, error)) {
        s.trainFailed = true;
        s.trainError = error;
        s.process.reset();
    }
}

void GuiApp::PollTraining() {
    InteractiveState& s = inter_;
    if (GetTime() - s.lastPollS < kPollS) return;
    s.lastPollS = GetTime();
    if (s.outDir.empty()) return;
    try {
        std::ifstream in(fs::path(s.outDir) / "progress.json");
        if (in) {
            const nlohmann::json j = nlohmann::json::parse(in, nullptr, false);
            if (j.is_object()) {
                const std::string stage = TextOf(j, { "stage", "stage_name", "name" });
                if (!stage.empty() && stage != s.stage) {
                    s.stage = stage;
                    s.lastOutputS = GetTime();
                }
                s.stageIndex = static_cast<int>(NumberOf(j, { "stage_index", "index", "stage_idx" }, s.stageIndex));
                s.stageCount = static_cast<int>(NumberOf(j, { "stage_count", "stages", "count" }, s.stageCount));
                double pct = NumberOf(j, { "percent", "pct" }, -1.0); // the runner writes 0..100
                if (pct >= 0.0) pct /= 100.0;
                else pct = NumberOf(j, { "fraction", "progress" }, -1.0);
                if (pct < 0.0 && s.stageCount > 0) pct = static_cast<double>(s.stageIndex) / s.stageCount;
                if (pct >= 0.0) s.fraction = static_cast<float>(std::clamp(pct, 0.0, 1.0));
                const std::string line = TextOf(j, { "last_line", "log", "last_log", "message" });
                if (!line.empty() && line != s.lastLine) {
                    s.lastLine = line;
                    s.lastOutputS = GetTime();
                }
            }
        }
    } catch (...) {
        // a half-written progress file: the next poll reads it whole
    }
    if (s.process && !s.process->Running()) {
        // The runner is over: session.json says how it ended.
        dr::Session ses;
        std::string error;
        if (dr::ReadSession(s.outDir, ses, error) && ses.status == "done") {
            s.trainDone = true;
        } else {
            s.trainFailed = true;
            // The runner's own reason (session.json "error"), in its words, is the message; the log path is drawn below it.
            std::string reason = SessionError(s.outDir);
            if (!reason.empty()) {
                s.trainError = reason;
            } else {
                s.trainError = error.empty() ? "The runner ended with status " + (ses.status.empty() ? std::string("unknown") : ses.status) +
                                                   " (exit code " + std::to_string(s.process->ExitCode()) + ")."
                                             : "The runner ended without a finished session (exit code " +
                                                   std::to_string(s.process->ExitCode()) + "): " + error;
                if (!s.lastLine.empty()) s.trainError += " Last line: " + s.lastLine;
            }
        }
        s.process.reset();
    }
}

void GuiApp::CancelTraining() {
    // Ask the runner to stop itself first (CTRL_BREAK: it ends its child tools and writes status cancelled); FrameTraining
    // kills the tree if it is still running 3 s later.
    InteractiveState& s = inter_;
    if (!s.process || s.cancelling) return;
    s.cancelling = true;
    s.cancelSentS = GetTime();
    if (!s.process->RequestStop()) s.cancelSentS = GetTime() - 3.0; // could not be sent: go straight to the kill
}

void GuiApp::FinishCancel() {
    InteractiveState& s = inter_;
    if (s.process && s.process->Running()) s.process->Kill(); // the whole process tree
    s.process.reset();
    s.cancelling = false;
    s.trainCancelled = true;
    // A runner that ended on its own wrote "cancelled"; a killed one could not, so the app does (only inside the sessions root).
    if (!dr::InsideSessionsRoot(s.outDir)) return;
    try {
        const fs::path file = fs::path(s.outDir) / "session.json";
        nlohmann::json j = nlohmann::json::object();
        {
            std::ifstream in(file);
            if (in) {
                nlohmann::json old = nlohmann::json::parse(in, nullptr, false);
                if (old.is_object()) j = std::move(old);
            }
        }
        // the runner's own end (cancelled, or done / failed just before the kill) stays as it wrote it
        const std::string written = j.value("status", std::string());
        if (written == "cancelled" || written == "done" || written == "failed") return;
        j["status"] = "cancelled";
        if (!j.contains("idea")) j["idea"] = s.ideaId;
        if (!j.contains("mesh_source")) j["mesh_source"] = s.meshPath;
        std::error_code ec;
        fs::create_directories(file.parent_path(), ec);
        std::ofstream out(file);
        out << j.dump(2) << "\n";
    } catch (...) {
    }
}

void GuiApp::FrameTraining() {
    InteractiveState& s = inter_; // the cancel's kill timer runs in PumpBackground (every screen)
    const bool running = s.process != nullptr;
    if (running && !s.cancelling) PollTraining();
    PumpEstimates();
    if (s.trainDone) {
        dr::Session ses;
        std::string error;
        if (dr::ReadSession(s.outDir, ses, error)) {
            s.trainDone = false;
            s.estDone.clear();
            s.estimates.clear(); // a new session changes what the follow-up ideas have to train (their estimates are asked again)
            OpenSession(ses);
            return;
        }
        s.trainDone = false;
        s.trainFailed = true;
        s.trainError = error;
    }
    const bool over = s.trainFailed || s.trainCancelled;
    if (running) s.endS = GetTime();
    const double elapsed = (running || s.endS <= 0.0 ? GetTime() : s.endS) - s.startS; // frozen once it is over

    bool cancel = false;
    bool back = false;
    const Px px;
    const int barW = GetScreenWidth() - 2 * px(40) - px(90);
    BeginDrawing();
    ClearBackground(kBackground);
    Header(TextFormat("Training idea %s on %s", s.ideaId.c_str(), s.meshLabel.c_str()), nullptr);
    const std::string stageText = s.stageCount > 0 ? std::string(TextFormat("Stage %d of %d: %s", std::min(s.stageIndex + 1, s.stageCount), s.stageCount, s.stage.c_str()))
                                                   : s.stage;
    DrawText(over ? (s.trainCancelled ? "Cancelled" : "Stopped") : s.cancelling ? "Cancelling..." : stageText.c_str(), px(40), px(76), px(20), ORANGE);
    float value = s.fraction;
    GuiProgressBar(Slot(px(40), px(120), barW, px(28)), "", "", &value, 0.0f, 1.0f);
    DrawText(TextFormat("%.0f %%", s.fraction * 100.0f), px(40) + barW + px(12), px(124), px(18), RAYWHITE);
    if (s.stage != s.stageSeen) {
        s.stageSeen = s.stage;
        s.stageStartElapsed = elapsed;
    }
    const double inStage = elapsed - s.stageStartElapsed;
    std::string timeText = std::string("Elapsed ") + Seconds(elapsed);
    const auto est = s.estimates.find(EstimateKey(s, s.ideaId, s.quick));
    if (est != s.estimates.end() && est->second.ready && !over) {
        // Time left from the estimate's stages and the stage times seen so far: the stages before this one took
        // stageStartElapsed seconds against their estimate, and that ratio (0.5 to 4) scales what is still ahead.
        double before = 0.0, current = 0.0, after = 0.0;
        bool found = false;
        for (const auto& st : est->second.stages) {
            if (found) after += st.second;
            else if (st.first == s.stage) {
                found = true;
                current = st.second;
            } else {
                before += st.second;
            }
        }
        if (found) {
            const double ratio = before > 5.0 && s.stageStartElapsed > 0.0 ? std::clamp(s.stageStartElapsed / before, 0.5, 4.0) : 1.0;
            const double currentLeft = current * ratio - inStage;
            if (currentLeft < 0.0) {
                // past its estimate: no made-up "left", the clock keeps running
                timeText += "   |   this stage is taking longer than estimated";
                if (after * ratio >= 1.0) timeText += ", then " + Approx(after * ratio) + " for the rest";
            } else {
                const double left = currentLeft + after * ratio;
                timeText += "   |   estimated total " + Approx(elapsed + left) + ", " + Approx(std::max(left, 1.0)) + " left";
            }
        } else if (elapsed < est->second.total) {
            // "Starting" (the runner's own start): the whole estimate is ahead
            timeText += "   |   estimated total " + Approx(est->second.total) + ", " + Approx(est->second.total - elapsed) + " left";
        } else {
            timeText += "   |   taking longer than estimated (" + Approx(est->second.total) + ")";
        }
    }
    const int textW = GetScreenWidth() - 2 * px(40);
    int y = px(162);
    y += DrawWrapped(timeText, px(40), y, textW, px(18), LIGHTGRAY) + px(10);
    // A stage whose tool prints nothing for a long time (the sun-table fill, a long training) still shows it is alive.
    const double silent = GetTime() - s.lastOutputS;
    if (!over && !s.cancelling && silent >= 20.0) {
        const std::string alive = s.stage + ": running for " + Seconds(inStage) + ", no new output for " + Seconds(silent) +
                                  ". Some tools print nothing until they finish; the runner is still working.";
        y += DrawWrapped(alive, px(40), y, textW, px(16), ORANGE) + px(8);
    }
    // a failed run's last line is its error, shown plainly below (not twice)
    if (!s.lastLine.empty() && !s.trainFailed) y += DrawWrapped(s.lastLine, px(40), y, textW, px(16), GRAY) + px(8);
    y = std::max(y + px(16), px(260));
    if (s.trainCancelled) {
        DrawText("Cancelled. The session is marked cancelled and cannot be opened.", px(40), y, px(18), ORANGE);
        y += px(40);
    }
    if (s.trainFailed) {
        y += DrawWrapped(s.trainError, px(40), y, textW, px(18), kRed) + px(6);
        if (!s.runnerLog.empty()) {
            std::error_code lec;
            const fs::path sessionLog = fs::path(s.outDir) / "log.txt";
            const std::string logPath = !s.outDir.empty() && fs::is_regular_file(sessionLog, lec) ? sessionLog.string() : s.runnerLog;
            y += DrawWrapped("Log: " + logPath, px(40), y, textW, px(15), GRAY);
        }
        y += px(16);
    }
    if (running) {
        GuiSetState(s.cancelling ? STATE_DISABLED : STATE_NORMAL);
        cancel = GuiButton(Slot(px(40), y, px(200), px(44)), "Cancel");
        GuiSetState(STATE_NORMAL);
        DrawText("The window stays responsive while the runner works.", px(40), y + px(60), px(16), GRAY);
    } else {
        back = BackButton(y);
    }
    MainMenuControl();
    DrawShortcuts(kInteractiveKeys, kInteractiveKeyCount);
    EndDrawing();
    if (mainMenuAsked_) return; // Main menu: nothing else this screen asked for happens (HandleMainMenuAsk follows)

    if (cancel) CancelTraining();
    if (back) screen_ = Screen::PickIdea;
}

// ---- training dependencies ----------------------------------------------------------------------
// Python 3.9.13 and the pinned packages (torch 2.8.0+cu126), installed per user into %LOCALAPPDATA%/NOSP/python by
// tools/install/install_training_deps.bat in a visible console. The app checks the NVIDIA driver first, then polls the
// installer's status.json; the install never touches the NOSP folder (Program Files stays read-only).

void GuiApp::EnterTrainingDeps() {
    InteractiveState& s = inter_;
    s.depsConfirmRemove = false;
    if (!s.depsProcess) {
        // an install stopped from the main menu (in this run of the app or an earlier one) says so
        if (s.depsState.empty() && DepsStatusState(DepsDir()) == "stopped") s.depsState = "stopped";
        // a finished earlier run: its result stays on the screen until a new one starts
        if (s.depsState != "ok" && s.depsState != "failed" && s.depsState != "removed" && s.depsState != "stopped") {
            s.depsError.clear();
            s.depsLogTail.clear();
        }
    }
    screen_ = Screen::TrainingDeps;
}

void GuiApp::StartDepsInstaller(bool remove) {
    InteractiveState& s = inter_;
    s.depsError.clear();
    s.depsLogTail.clear();
    s.depsState.clear();
    s.depsStep.clear();
    s.depsRestart = false;
    s.depsConfirmRemove = false;
    const fs::path dir = DepsDir();
    if (dir.empty()) {
        s.depsError = "LOCALAPPDATA is not set: the training dependencies are installed in %LOCALAPPDATA%\\NOSP\\python.";
        return;
    }
    const fs::path bat = DepsInstaller();
    std::error_code ec;
    if (!fs::is_regular_file(bat, ec)) {
        s.depsError = "The installer is missing: " + bat.string();
        return;
    }
    if (!remove) {
        std::string version, gpu, error;
        if (!QueryNvidiaDriver(version, gpu, error)) {
            s.depsError = error + ". Training needs an NVIDIA GPU with driver " + std::to_string(kMinDriverMajor) +
                          " or newer, so nothing was installed.";
            return;
        }
        if (std::atoi(version.c_str()) < kMinDriverMajor) {
            s.depsError = "The NVIDIA driver " + version + " (" + gpu + ") is too old: training needs " +
                          std::to_string(kMinDriverMajor) + " or newer (CUDA 12.6). Update the driver, then press Install again.";
            return;
        }
    } else {
        // the venv's python.exe must not be running while its folder is deleted
        s.estJobs.clear();
        s.estQueue.clear();
    }
    fs::create_directories(dir, ec);
    fs::remove(dir / "status.json", ec); // the status the screen reads is this run's
    const char* comspec = std::getenv("ComSpec");
    const std::string cmd = comspec != nullptr && comspec[0] != '\0' ? comspec : "C:\\Windows\\System32\\cmd.exe";
    const std::string args = "/d /c \"" + Quoted(bat) + (remove ? " --remove" : "") + "\"";
    s.depsProcess = std::make_unique<ChildProcess>();
    std::string error;
    if (!s.depsProcess->StartConsole(cmd, args, RepoRoot().string(), error)) {
        s.depsError = error;
        s.depsProcess.reset();
        return;
    }
    s.depsRemoving = remove;
    s.depsState = "running";
    s.depsStep = "starting";
    s.depsPollS = 0.0;
}

void GuiApp::PollDepsInstaller() {
    InteractiveState& s = inter_;
    if (!s.depsProcess || GetTime() - s.depsPollS < 0.5) return;
    s.depsPollS = GetTime();
    const bool alive = s.depsProcess->Running();
    const fs::path dir = DepsDir();
    try {
        std::ifstream in(dir / "status.json");
        if (in) {
            const nlohmann::json j = nlohmann::json::parse(in, nullptr, false);
            if (j.is_object()) {
                s.depsState = TextOf(j, { "state" });
                s.depsStep = TextOf(j, { "step" });
                if (s.depsState == "failed") s.depsError = TextOf(j, { "error" });
            }
        }
    } catch (...) {
        // half written: read again at the next poll
    }
    const bool terminal = s.depsState == "ok" || s.depsState == "failed" || s.depsState == "removed";
    if (!terminal && alive) return;
    if (!terminal) {
        s.depsState = "failed";
        s.depsError = "The installer window was closed before it finished.";
    }
    if (s.depsState == "ok") s.depsRestart = true;
    if (s.depsState == "failed") {
        // the last lines of the log, for the screen
        std::ifstream log(dir / "install.log");
        std::vector<std::string> lines;
        for (std::string line; std::getline(log, line);) {
            if (!line.empty() && line.back() == '\r') line.pop_back();
            if (line.empty()) continue;
            lines.push_back(line);
            if (lines.size() > 6) lines.erase(lines.begin());
        }
        s.depsLogTail.clear();
        for (const std::string& l : lines) s.depsLogTail += l + "\n";
    }
    s.depsProcess.reset(); // detached: the console stays open until its own key press
}

void GuiApp::FrameTrainingDeps() {
    InteractiveState& s = inter_;
    PollDepsInstaller();
    const bool running = s.depsProcess != nullptr;
    std::error_code ec;
    const fs::path installed = DepsPython();
    const bool haveInstalled = !installed.empty() && fs::is_regular_file(installed, ec);
    const bool haveDev = fs::is_regular_file(DevPython(), ec);

    bool install = false, remove = false, restart = false, back = false;
    const Px px;
    const int textW = GetScreenWidth() - 2 * px(40);
    BeginDrawing();
    ClearBackground(kBackground);
    Header("Training dependencies", "Python 3.9 and PyTorch with CUDA: what training a winner on your mesh runs with.");
    int y = px(110);
    const std::string where = DepsDir().empty() ? std::string("%LOCALAPPDATA%\\NOSP\\python") : DepsDir().string();
    std::string state;
    if (haveInstalled) state = "Installed for you in " + where + ".";
    else if (haveDev) state = "Not installed for you; training uses the developer venv: " + DevPython().string() + ".";
    else state = "Not installed. Training a winner needs them; replaying the recorded winners does not.";
    y += DrawWrapped(state, px(40), y, textW, px(18), LIGHTGRAY) + px(12);
    if (running) {
        const std::string what = s.depsRemoving ? "Removing" : "Installing";
        y += DrawWrapped(what + "... see the console window. Step: " + (s.depsStep.empty() ? std::string("starting") : s.depsStep),
                         px(40), y, textW, px(20), ORANGE) + px(12);
    } else if (s.depsRestart) {
        y += DrawWrapped("Done. Restart NOSP to train.", px(40), y, textW, px(22), GREEN) + px(12);
    } else if (s.depsState == "removed") {
        y += DrawWrapped("Removed.", px(40), y, textW, px(20), GREEN) + px(12);
    } else if (s.depsState == "stopped") {
        y += DrawWrapped("Stopped: the last install was stopped from the main menu before it finished, so it is not used. Press "
                         "Install to run it again.", px(40), y, textW, px(20), ORANGE) + px(12);
    }
    if (!s.depsError.empty()) y += DrawWrapped(s.depsError, px(40), y, textW, px(18), kRed) + px(8);
    if (!s.depsLogTail.empty()) {
        y += DrawWrapped("Log: " + (DepsDir() / "install.log").string(), px(40), y, textW, px(16), GRAY) + px(4);
        y += DrawWrapped(s.depsLogTail, px(40), y, textW, px(15), GRAY) + px(8);
    }
    y = std::max(y + px(12), px(230));
    if (!running) {
        if (s.depsRestart) {
            restart = GuiButton(Slot(px(40), y, px(360), px(56)), "Restart NOSP");
            y += px(76);
        }
        install = GuiButton(Slot(px(40), y, px(520), px(56)),
                            haveInstalled ? "Install again (repair)" : "Install training dependencies");
        DrawWrapped("About 3 GB download, 10 to 20 min. Needs an NVIDIA GPU with driver 560 or newer. Installs for you only "
                    "(no admin), from python.org and the PyTorch site, into " + where + ".",
                    px(580), y + px(4), GetScreenWidth() - px(620), px(16), LIGHTGRAY);
        y += px(76);
        if (haveInstalled) {
            remove = GuiButton(Slot(px(40), y, px(520), px(56)),
                               s.depsConfirmRemove ? "Press again to remove them" : "Remove training dependencies");
            // the script empties the folder and keeps it, with one small status file that says "removed" (the app reads it)
            DrawWrapped("Removes the Python and its packages from " + where + " (the folder stays, holding one small status file). Your sessions stay.", px(580), y + px(4),
                        GetScreenWidth() - px(620), px(16), LIGHTGRAY);
        }
    }
    back = BackButton(ButtonRowY());
    MainMenuControl();
    DrawShortcuts(kInteractiveKeys, kInteractiveKeyCount);
    EndDrawing();
    if (mainMenuAsked_) return; // Main menu: nothing else this screen asked for happens (HandleMainMenuAsk follows)

    if (install) StartDepsInstaller(false);
    if (remove) {
        if (!s.depsConfirmRemove) s.depsConfirmRemove = true;
        else StartDepsInstaller(true);
    }
    if (restart) {
        std::string error;
        if (RelaunchSelf(error)) quit_ = true;
        else s.depsError = error + ": start NOSP again by hand.";
    }
    if (back) screen_ = Screen::SessionStart;
}

void GuiApp::StopEstimates() {
    // Each job's runner and its tree end (ChildProcess::Kill: the job object); its half-written answer is deleted. Its mesh
    // is not marked done, so the next pick of that mesh asks again.
    InteractiveState& s = inter_;
    for (InteractiveState::EstimateJob& job : s.estJobs) {
        if (job.process) job.process->Kill();
        std::error_code ec;
        fs::remove(job.file, ec);
    }
    s.estJobs.clear();
    s.estQueue.clear();
}

void GuiApp::StopDepsInstaller() {
    // The console's whole tree (cmd, PowerShell, pip, the Python installer) ends; status.json says "stopped", so the screen
    // shows it and TrainingPython() does not use the half-installed venv.
    InteractiveState& s = inter_;
    if (!s.depsProcess) return;
    s.depsProcess->Kill();
    s.depsProcess.reset();
    const fs::path dir = DepsDir();
    if (!dir.empty()) {
        try {
            nlohmann::json j = nlohmann::json::object();
            j["state"] = "stopped";
            j["step"] = s.depsStep;
            j["error"] = std::string(s.depsRemoving ? "the removal" : "the install") + " was stopped from the app's main menu before it finished";
            std::error_code ec;
            fs::create_directories(dir, ec);
            std::ofstream out(dir / "status.json");
            out << j.dump(1) << "\n";
        } catch (...) {
        }
    }
    s.depsState = "stopped";
    s.depsError.clear();
    s.depsLogTail.clear();
    s.depsRestart = false;
}

// ---- load -------------------------------------------------------------------------------------

void GuiApp::RefreshSessions() {
    inter_.sessions.clear();
    inter_.sessionSel = -1;
    inter_.sessionTop = 0;
    const std::string rootText = dr::SessionsRoot();
    if (rootText.empty()) return;
    const fs::path dir = rootText;
    std::error_code ec;
    if (!fs::is_directory(dir, ec)) return;
    for (const auto& e : fs::directory_iterator(dir, ec)) {
        if (!e.is_directory(ec)) continue;
        if (!fs::exists(e.path() / "session.json", ec)) continue;
        SessionRow row;
        row.folder = e.path().string();
        row.name = e.path().filename().string();
        try {
            row.readable = dr::ReadSession(row.folder, row.session, row.error);
        } catch (const std::exception& ex) {
            row.readable = false;
            row.error = ex.what();
        }
        if (row.readable && row.session.created.empty()) row.session.created = DateFromFolder(row.name);
        inter_.sessions.push_back(std::move(row));
    }
    // The folder names start with their stamp: the newest is the greatest name.
    std::sort(inter_.sessions.begin(), inter_.sessions.end(), [](const SessionRow& a, const SessionRow& b) { return a.name > b.name; });
}

void GuiApp::FrameLoadSession() {
    const Px px;
    const int rowH = px(34);
    const int listTop = px(140);
    const int by = ButtonRowY();
    const int visible = std::max(1, (by - px(50) - listTop) / rowH); // the export's line sits above the buttons
    const int count = static_cast<int>(inter_.sessions.size());
    const float wheel = GetMouseWheelMove();
    if (wheel < 0.0f && inter_.sessionTop + visible < count) ++inter_.sessionTop;
    if (wheel > 0.0f && inter_.sessionTop > 0) --inter_.sessionTop;
    const int fs = px(16);
    const int boxW = std::min(GetScreenWidth() - 2 * px(40), px(1000));
    const int cIdea = px(56), cMesh = px(130), cDate = px(400), cStatus = px(580), cTime = px(720);

    bool back = false;
    bool open = false;
    bool refresh = false;
    bool exportNow = false;
    int picked = -1;
    BeginDrawing();
    ClearBackground(kBackground);
    Header("Load session", "Newest first. Only a finished (done) session can be opened or exported.");
    DrawText("Idea", cIdea, listTop - px(24), px(14), GRAY);
    DrawText("Mesh", cMesh, listTop - px(24), px(14), GRAY);
    DrawText("Date", cDate, listTop - px(24), px(14), GRAY);
    DrawText("Status", cStatus, listTop - px(24), px(14), GRAY);
    DrawText("Training time", cTime, listTop - px(24), px(14), GRAY);
    if (count == 0) DrawText("No session yet. Make one with New session.", px(40), listTop + px(6), px(18), GRAY);
    for (int k = inter_.sessionTop; k < std::min(count, inter_.sessionTop + visible); ++k) {
        const SessionRow& row = inter_.sessions[static_cast<std::size_t>(k)];
        const int y = listTop + (k - inter_.sessionTop) * rowH;
        const int ty = y + (rowH - 3 - fs) / 2;
        const Rectangle box = Slot(px(40), y, boxW, rowH - 3);
        const bool selected = inter_.sessionSel == k;
        const bool hover = CheckCollisionPointRec(GetMousePosition(), box);
        DrawRectangleRec(box, selected ? Color{ 58, 110, 176, 255 } : hover ? Color{ 44, 50, 62, 255 } : Color{ 28, 32, 40, 255 });
        DrawRectangleLinesEx(box, 1.0f, Color{ 60, 68, 85, 255 });
        if (hover && IsMouseButtonPressed(MOUSE_BUTTON_LEFT)) picked = k;
        if (row.readable) {
            const bool done = row.session.status == "done";
            const Color c = done ? RAYWHITE : GRAY;
            std::string date = !row.session.created.empty() ? row.session.created.substr(0, 16) : DateFromFolder(row.name);
            std::replace(date.begin(), date.end(), 'T', ' ');
            DrawText(row.session.idea.c_str(), cIdea, ty, fs, c);
            DrawText(Fit(row.session.meshName, cDate - cMesh - px(12), fs).c_str(), cMesh, ty, fs, c);
            DrawText(date.c_str(), cDate, ty, fs, c);
            DrawText(row.session.status.empty() ? "unknown" : row.session.status.c_str(), cStatus, ty, fs, done ? GREEN : ORANGE);
            DrawText(row.session.trainSeconds > 0.0 ? Seconds(row.session.trainSeconds).c_str() : "-", cTime, ty, fs, c);
        } else {
            DrawText(Fit(row.name + ": unreadable (" + row.error + ")", boxW - px(24), fs).c_str(), cIdea, ty, fs, kRed);
        }
    }
    back = BackButton(by);
    const bool canOpen = inter_.sessionSel >= 0 && inter_.sessionSel < count &&
                         inter_.sessions[static_cast<std::size_t>(inter_.sessionSel)].readable &&
                         inter_.sessions[static_cast<std::size_t>(inter_.sessionSel)].session.status == "done";
    GuiSetState(canOpen ? STATE_NORMAL : STATE_DISABLED);
    if (GuiButton(Slot(px(220), by, px(200), px(44)), "Open session")) open = true;
    GuiSetState(STATE_NORMAL);
    if (GuiButton(Slot(px(440), by, px(160), px(44)), "Refresh")) refresh = true;
    // Export model: the selected finished session's trained files, copied to a folder the user picks
    const bool exporting = inter_.exportJob.valid();
    GuiSetState(canOpen && !exporting ? STATE_NORMAL : STATE_DISABLED);
    if (GuiButton(Slot(px(620), by, px(200), px(44)), "Export model")) exportNow = true;
    GuiSetState(STATE_NORMAL);
    if (!inter_.exportNote.empty()) {
        const Color c = exporting ? ORANGE : inter_.exportOk ? GREEN : kRed;
        // the whole line when it fits, else the folder shortened to its name (so the "not ONNX" part still shows)
        const int noteW = GetScreenWidth() - 2 * px(40);
        const std::string& line = MeasureText(inter_.exportNote.c_str(), fs) <= noteW || inter_.exportNoteShort.empty() ? inter_.exportNote : inter_.exportNoteShort;
        DrawText(Fit(line, noteW, fs).c_str(), px(40), by - px(30), fs, c);
    }
    if (!inter_.loadNote.empty()) {
        DrawText(Fit(inter_.loadNote, GetScreenWidth() - px(840) - px(40), fs).c_str(), px(840), by + px(12), fs, kRed);
    }
    MainMenuControl();
    DrawShortcuts(kInteractiveKeys, kInteractiveKeyCount);
    EndDrawing();
    if (mainMenuAsked_) return; // Main menu: nothing else this screen asked for happens (HandleMainMenuAsk follows)

    if (picked >= 0) inter_.sessionSel = picked;
    if (back) screen_ = Screen::SessionStart;
    if (refresh) RefreshSessions();
    // --gui-smoke-export DIR: the selected session is exported once, as if the picker had returned DIR
    if (!options_.smokeExportTo.empty() && !inter_.smokeExportStarted && canOpen) exportNow = true;
    if (exportNow && canOpen && !exporting) StartExport(inter_.sessions[static_cast<std::size_t>(inter_.sessionSel)].session);
    if (open && canOpen) OpenSession(inter_.sessions[static_cast<std::size_t>(inter_.sessionSel)].session);
}

// ---- export -----------------------------------------------------------------------------------

void GuiApp::StartExport(const dr::Session& session) {
    // The picker blocks like the OBJ dialog; the copy and its hashes run on a worker thread (a session can be ~500 MB).
    InteractiveState& s = inter_;
    if (s.exportJob.valid()) return;
    std::string picked;
    if (!options_.smokeExportTo.empty()) {
        s.smokeExportStarted = true;
        picked = options_.smokeExportTo;
    } else {
        picked = ChooseFolderDialog("Export the trained model of idea " + session.idea + " to...");
    }
    if (picked.empty()) {
        s.exportOk = false;
        s.exportNote = "Export cancelled: no folder was picked.";
        return;
    }
    s.exportOk = false;
    s.exportNoteShort.clear();
    s.exportNote = "Exporting idea " + session.idea + "'s trained files to " + picked + " ...";
    s.exportJob = std::async(std::launch::async, [root = session.root, name = IdeaTitleOf(session.idea), picked]() {
        try {
            return ExportSession(root, name, picked);
        } catch (const std::exception& e) {
            ExportResult r;
            r.message = std::string("Not exported: ") + e.what();
            return r;
        }
    });
}

void GuiApp::PollExport() {
    InteractiveState& s = inter_;
    if (!s.exportJob.valid() || s.exportJob.wait_for(std::chrono::seconds(0)) != std::future_status::ready) return;
    const ExportResult r = s.exportJob.get();
    s.exportOk = r.ok;
    s.exportNote = r.message;
    s.exportNoteShort = r.message;
    if (!r.folder.empty()) {
        const std::size_t at = s.exportNoteShort.find(r.folder);
        if (at != std::string::npos) s.exportNoteShort.replace(at, r.folder.size(), "...\\" + fs::path(r.folder).filename().string());
    }
    std::printf("[NOSP] export: %s\n", r.message.c_str());
    std::fflush(stdout);
}

// ---- open -------------------------------------------------------------------------------------

void GuiApp::OpenSession(const dr::Session& session) {
    const std::string featureId = FeatureOfIdea(session.idea);
    const auto it = std::find_if(features_.begin(), features_.end(),
                                 [&](const features::FeatureInfo& f) { return f.id == featureId; });
    if (it == features_.end() || !it->built) {
        inter_.loadNote = "Idea " + session.idea + " cannot be opened in this build.";
        screen_ = Screen::LoadSession;
        return;
    }
    // session.json lists the files the runner wrote: a session missing one of them is not opened.
    for (const std::string& rel : session.files) {
        std::error_code fec;
        if (!fs::exists(fs::path(session.root) / rel, fec)) {
            inter_.loadNote = "This session is incomplete: " + rel + " is missing.";
            screen_ = Screen::LoadSession;
            return;
        }
    }
    if (!inter_.exportJob.valid()) inter_.exportNote.clear(); // a new session's screen starts without an old export's line
    dr::Session active = session;
    if (active.created.empty()) active.created = DateFromFolder(fs::path(session.root).filename().string());
    if (!dr::SetActiveSession(active)) {
        inter_.loadNote = "This session is not inside " + dr::SessionsRoot() + ": it is not opened.";
        screen_ = Screen::LoadSession;
        return;
    }
    EnterOptions(static_cast<std::size_t>(it - features_.begin()));
    sceneIndex_ = 0;
    cameraIndex_ = features_[feature_].ownScene ? 0 : kPathCount;
    RefreshPathChoices();
    StartLoading(); // skips the options: the session's mesh is the scene
}

// ---- smoke ------------------------------------------------------------------------------------

void GuiApp::OpenSmokeScreen(const std::string& name) {
    // --gui-smoke-screen: the screens with sample content, so each can be photographed without a training run.
    EnterSessionStart();
    if (name == "start") return;
    if (name == "deps") {
        EnterTrainingDeps();
        return;
    }
    if (name == "options") {
        // a scene method's options screen (the first scene feature), for pictures of its buttons
        for (std::size_t i = 0; i < features_.size(); ++i) {
            if (features_[i].built && !features_[i].ownScene) {
                EnterOptions(i);
                break;
            }
        }
        return;
    }
    if (name == "deps-fake") {
        // the Training dependencies screen with a stand-in install running: a console that pings for 2 min (cmd -> ping, a
        // tree like cmd -> PowerShell -> pip), never the real installer; for the Main menu's "Stop the install?" check
        EnterTrainingDeps();
        const char* comspec = std::getenv("ComSpec");
        const std::string cmd = comspec != nullptr && comspec[0] != '\0' ? comspec : "C:\\Windows\\System32\\cmd.exe";
        inter_.depsProcess = std::make_unique<ChildProcess>();
        std::string error;
        if (!inter_.depsProcess->StartConsole(cmd, "/d /c \"ping -n 120 127.0.0.1 >nul\"", RepoRoot().string(), error)) {
            std::fprintf(stderr, "[NOSP] smoke: the stand-in install could not start: %s\n", error.c_str());
            inter_.depsProcess.reset();
            return;
        }
        inter_.depsRemoving = false;
        inter_.depsState = "running";
        inter_.depsStep = "smoke stand-in (ping), not the real install";
        inter_.depsPollS = GetTime(); // its status.json is not written: PollDepsInstaller sees it alive
        return;
    }
    if (name == "open") {
        // opens the newest finished session (or --gui-smoke-session NAME) as if it had been picked in Load session
        RefreshSessions();
        for (const SessionRow& row : inter_.sessions) {
            if (!options_.smokeSession.empty() && row.name != options_.smokeSession) continue;
            if (row.readable && row.session.status == "done") {
                OpenSession(row.session);
                return;
            }
        }
        screen_ = Screen::LoadSession;
        return;
    }
    if (name == "load") {
        RefreshSessions();
        // --gui-smoke-session NAME selects that row; an export smoke without it selects the newest finished session
        for (std::size_t k = 0; k < inter_.sessions.size(); ++k) {
            const SessionRow& row = inter_.sessions[k];
            const bool wanted = !options_.smokeSession.empty() ? row.name == options_.smokeSession
                                                               : !options_.smokeExportTo.empty() && row.readable && row.session.status == "done";
            if (wanted) {
                inter_.sessionSel = static_cast<int>(k);
                inter_.sessionTop = static_cast<int>(k > 2 ? k - 2 : 0);
                break;
            }
        }
        screen_ = Screen::LoadSession;
        return;
    }
    inter_.meshes.clear();
    for (const auto& m : { InteractiveMesh{ "Bunny", "external/3d/bunny.obj.txt" },
                           InteractiveMesh{ "Dragon, resolution 1", "external/3d/dragon_res1.obj.txt" },
                           InteractiveMesh{ "Suzanne, level 0", "assets/canonical/suzane_lvl_0.obj" } }) {
        if (!render::ResolveAssetPath(m.relative).empty()) inter_.meshes.push_back(m);
    }
    if (inter_.meshes.empty()) return;
    inter_.meshSel = 0;
    inter_.meshPath = render::ResolveAssetPath(inter_.meshes[0].relative);
    inter_.meshLabel = inter_.meshes[0].label;
    if (!options_.smokeScreenMesh.empty()) {
        // --gui-smoke-screen-mesh: the screens show that file (as if the dialog had returned it)
        inter_.meshSel = -1;
        inter_.meshPath = options_.smokeScreenMesh;
        inter_.meshLabel = fs::path(options_.smokeScreenMesh).filename().string();
    }
    TestLoadMesh(inter_, std::string(inter_.meshPath), std::string(inter_.meshLabel));
    // the first winner that takes this kind of file, or the one --gui-smoke-idea names when it does
    inter_.ideaSel = -1;
    for (std::size_t i = 0; i < sizeof(kIdeas) / sizeof(kIdeas[0]); ++i) {
        if (!IdeaFitsFile(inter_, kIdeas[i])) continue;
        if (inter_.ideaSel < 0 || (!options_.smokeIdea.empty() && options_.smokeIdea == kIdeas[i].id)) inter_.ideaSel = static_cast<int>(i);
    }
    RefreshBaseCandidates();
    if (name == "mesh") screen_ = Screen::PickMesh;
    else if (name == "idea") screen_ = Screen::PickIdea;
    else if (name == "training") {
        // a sample run 42 s in, in its training stage, quiet for a minute (the "still running" line shows)
        inter_.ideaId = options_.smokeIdea.empty() ? std::string("09") : options_.smokeIdea;
        inter_.quick = options_.smokeQuick;
        inter_.stage = "train";
        inter_.stageIndex = 2;
        inter_.stageCount = 5;
        inter_.fraction = 0.4f;
        inter_.lastLine = "views 96 / 240 labelled";
        inter_.startS = GetTime() - 42.0;
        inter_.lastOutputS = GetTime() - 60.0;
        inter_.process.reset();
        inter_.trainFailed = false;
        inter_.trainCancelled = false;
        QueueEstimates();
        screen_ = Screen::Training;
    }
}

void GuiApp::SmokeStartTraining() {
    // The mesh comes through the same loader as the dialog's answer; the winner is picked by its id.
    EnterSessionStart();
    TestLoadMesh(inter_, options_.smokeMesh, fs::path(options_.smokeMesh).filename().string());
    inter_.ideaSel = -1;
    for (std::size_t i = 0; i < sizeof(kIdeas) / sizeof(kIdeas[0]); ++i) {
        if (options_.smokeIdea == kIdeas[i].id && IdeaFitsFile(inter_, kIdeas[i])) inter_.ideaSel = static_cast<int>(i);
    }
    if (inter_.ideaSel < 0 && inter_.meshError.empty() && inter_.meshTriangles > 0)
        inter_.meshError = inter_.meshIsSplat ? "This winner does not run on a splat scene file." : "This winner needs a splat scene file (.ksplat).";
    if (options_.smokeAnchors > 0) inter_.onionAnchors = options_.smokeAnchors;
    if (options_.smokeZone > 0) inter_.zoneDeg = options_.smokeZone;
    inter_.baseSel = -1;
    trainSmokeStartS_ = GetTime();
    nextTrainShotS_ = options_.smokeShotEvery;
    if (inter_.meshTriangles == 0 || inter_.ideaSel < 0) {
        std::fprintf(stderr, "[NOSP] smoke: cannot train idea '%s' on '%s' (%s)\n", options_.smokeIdea.c_str(),
                     options_.smokeMesh.c_str(), inter_.meshError.c_str());
        smokeDone_ = true;
        return;
    }
    std::printf("[NOSP] smoke: training idea %s on %s (%zu %s)%s\n", options_.smokeIdea.c_str(), options_.smokeMesh.c_str(),
                inter_.meshTriangles, CountWord(inter_), options_.smokeQuick ? ", quick" : "");
    StartTraining();
}

void GuiApp::SmokeTrainTick() {
    const double t = GetTime() - trainSmokeStartS_;
    const std::string base = options_.smokeShot.empty() ? std::string("smoke") : options_.smokeShot;
    const auto shot = [&](const std::string& tag) {
        const std::string name = base + "_" + tag + ".png";
        TakeScreenshot(name.c_str());
        std::printf("[NOSP] smoke: screenshot %s (t = %.1f s, bar %.0f %%)\n", name.c_str(), t, inter_.fraction * 100.0f);
    };
    if (screen_ == Screen::Training && options_.smokeShotEvery > 0.0 && t >= nextTrainShotS_) {
        shot(std::to_string(++trainShotCount_));
        nextTrainShotS_ += options_.smokeShotEvery;
    }
    if (screen_ == Screen::Training && options_.smokeCancelAfter > 0.0 && t >= options_.smokeCancelAfter && inter_.process &&
        !inter_.cancelling) {
        std::printf("[NOSP] smoke: Cancel pressed at t = %.1f s\n", t);
        CancelTraining();
    }
    if (screen_ == Screen::Running) {
        // the running screen's path cycles through near and far views: three shots show different frames
        if (runShotCount_ < 3 && runFrames_ >= 10 + 40 * runShotCount_) shot("running" + std::to_string(++runShotCount_));
        if (runShotCount_ >= 3 && !runShotTaken_) {
            runShotTaken_ = true;
            std::printf("[NOSP] smoke: session open in the running screen\n");
            smokeDone_ = true;
        }
        return;
    }
    // training over without opening: failed, cancelled, or a session that could not be opened
    const bool over = (screen_ == Screen::Training && !inter_.process && (inter_.trainFailed || inter_.trainCancelled)) ||
                      screen_ == Screen::LoadSession || screen_ == Screen::TrainingDeps || failed_;
    if (over) {
        if (endedAtS_ <= 0.0) endedAtS_ = GetTime();
        if (GetTime() - endedAtS_ >= 1.5) {
            shot("end");
            std::printf("[NOSP] smoke: ended: %s%s\n", inter_.trainCancelled ? "cancelled " : "", inter_.trainError.c_str());
            smokeDone_ = true;
        }
    }
    if (t > 900.0) {
        std::printf("[NOSP] smoke: time limit\n");
        smokeDone_ = true;
    }
}

bool GuiApp::MaybeTakeShot() {
    if (shotTaken_ || GetTime() < shotAtS_) return false;
    // an export smoke: the picture shows the export's result line, so it waits for the export to end
    if (!options_.smokeExportTo.empty() && (!inter_.smokeExportStarted || inter_.exportJob.valid())) return false;
    // a --gui-smoke scene run: the picture is of the running screen once it has drawn a while, not of the loading screen
    if (options_.smokeFrames > 0 && (screen_ != Screen::Running || runFrames_ < (options_.smokeSpin ? options_.smokeFrames - 2 : std::min(60, options_.smokeFrames - 2)))) return false; // a spin: the last frame
    shotTaken_ = true;
    TakeScreenshot(options_.smokeShot.c_str());
    std::printf("[NOSP] gui: screenshot %s\n", options_.smokeShot.c_str());
    return true;
}

} // namespace nosp::ui
