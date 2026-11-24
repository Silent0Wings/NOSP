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
#include <cstdio>
#include <ctime>
#include <filesystem>
#include <fstream>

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
};

/// The finished idea a follow-up reuses (160 and 165 the 149 network, 62 the 56 classifier, 81 the 75 pick); empty for the rest.
const char* BaseIdeaOf(const std::string& idea) {
    if (idea == "160" || idea == "165") return "149";
    if (idea == "62") return "56";
    if (idea == "81") return "75";
    if (idea == "162") return "146";
    if (idea == "147" || idea == "125" || idea == "168" || idea == "174") return "145";
    if (idea == "171" || idea == "175") return "149";
    return "";
}

/// The feature that shows an idea: the confirmations 59 and 61 run in 09's and 47's feature.
std::string FeatureOfIdea(const std::string& idea) {
    if (idea == "59") return "09";
    if (idea == "61") return "47";
    if (idea == "160" || idea == "165") return "149";
    if (idea == "62") return "56";
    if (idea == "81") return "75";
    if (idea == "162") return "146";
    if (idea == "147") return "145";
    return idea;
}

/// The repository root: the folder holding CMakeLists.txt, found by walking up from the working directory.
fs::path RepoRoot() {
    const std::string found = render::ResolveAssetPath("CMakeLists.txt");
    return found.empty() ? fs::current_path() : fs::path(found).parent_path();
}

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

/// "12 s", "4 min", "1.5 h": a rough time for a label.
std::string Approx(double s) {
    if (s < 90.0) return std::string(TextFormat("%d s", std::max(1, static_cast<int>(s + 0.5))));
    if (s < 5400.0) return std::string(TextFormat("%d min", static_cast<int>(s / 60.0 + 0.5)));
    return std::string(TextFormat("%.1f h", s / 3600.0));
}

std::string EstimateKey(const InteractiveState& s, const std::string& idea, bool quick) {
    return s.meshPath + "|" + std::to_string(s.meshTriangles) + "|" + idea + "|" + (quick ? "quick" : "full");
}

/// Back-button row shared by the screens; true when Back is pressed (or Esc).
bool BackButton(int y) { return GuiButton(Slot(40, y, 160, 44), "Back") || IsKeyPressed(KEY_ESCAPE); }

void Header(const char* title, const char* sub) {
    DrawText(title, 40, 26, 30, RAYWHITE);
    if (sub != nullptr) DrawText(sub, 40, 68, 18, GRAY);
}

/// Loads `absolute` to count its triangles and keeps it as the chosen mesh (the dialog's and the smoke option's way in).
void TestLoadMesh(InteractiveState& s, const std::string& absolute, const std::string& label) {
    s.meshPath = absolute;
    s.meshLabel = label;
    s.meshTriangles = 0;
    s.meshError.clear();
    const render::MeshLoadResult mesh = render::LoadObjMesh(absolute);
    if (!mesh.ok) s.meshError = "The file could not be read.";
    else if (mesh.mesh.Empty()) s.meshError = "The file has no triangles.";
    else s.meshTriangles = mesh.mesh.triangles.size();
}

} // namespace

// ---- entering ---------------------------------------------------------------------------------

void GuiApp::EnterSessionStart() {
    inter_.loadNote.clear();
    screen_ = Screen::SessionStart;
}

void GuiApp::FrameSessionStart() {
    bool back = false;
    bool newSession = false;
    bool loadSession = false;
    BeginDrawing();
    ClearBackground(kBackground);
    Header("Interactive mode", "Train a winner on a mesh of your own, then use it. Every training is kept as a session.");
    if (GuiButton(Slot(40, 130, 360, 70), "New session")) newSession = true;
    DrawWrapped("Pick a mesh and a winner, train it, then run it.", 420, 150, 760, 18, LIGHTGRAY);
    if (GuiButton(Slot(40, 220, 360, 70), "Load session")) loadSession = true;
    DrawWrapped("Open a session you trained before. No training again.", 420, 240, 760, 18, LIGHTGRAY);
    if (!inter_.loadNote.empty()) DrawWrapped(inter_.loadNote, 40, 320, 1100, 18, kRed);
    back = BackButton(GetScreenHeight() - 100);
    DrawText("Esc: back to the menu", 40, GetScreenHeight() - 34, 16, GRAY);
    EndDrawing();

    if (back) {
        screen_ = Screen::Menu;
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
    BeginDrawing();
    ClearBackground(kBackground);
    Header("Pick a mesh", "A shipped mesh, or any OBJ file of your own.");
    const int rowH = 38;
    for (std::size_t i = 0; i < inter_.meshes.size(); ++i) {
        const int y = 110 + static_cast<int>(i) * rowH;
        bool on = inter_.meshSel == static_cast<int>(i);
        GuiToggle(Slot(40, y, 380, rowH - 4), inter_.meshes[i].label.c_str(), &on);
        if (on && inter_.meshSel != static_cast<int>(i)) picked = static_cast<int>(i);
    }
    const int chooseY = 110 + static_cast<int>(inter_.meshes.size()) * rowH + 8;
    if (GuiButton(Slot(40, chooseY, 380, 40), "Choose OBJ file...")) choose = true;

    DrawText("Chosen mesh", 470, 110, 18, GRAY);
    if (!inter_.meshLabel.empty()) {
        DrawText(inter_.meshLabel.c_str(), 470, 138, 22, ORANGE);
        DrawWrapped(inter_.meshPath, 470, 172, 760, 14, GRAY);
    } else {
        DrawText("None yet.", 470, 138, 20, GRAY);
    }
    if (!inter_.meshError.empty()) {
        DrawWrapped(inter_.meshError, 470, 214, 760, 18, kRed);
    } else if (inter_.meshTriangles > 0) {
        DrawText(TextFormat("%zu triangles", inter_.meshTriangles), 470, 214, 20, GREEN);
    }
    back = BackButton(GetScreenHeight() - 100);
    GuiSetState(inter_.meshTriangles > 0 && inter_.meshError.empty() ? STATE_NORMAL : STATE_DISABLED);
    if (GuiButton(Slot(220, GetScreenHeight() - 100, 200, 44), "Next: pick a winner")) next = true;
    GuiSetState(STATE_NORMAL);
    EndDrawing();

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
    InteractiveState& s = inter_;
    s.estQueue.clear();
    for (const IdeaOption& idea : kIdeas) {
        if (!idea.enabled) continue;
        for (const bool quick : { true, false }) {
            const std::string key = EstimateKey(s, idea.id, quick);
            if (s.estimates.find(key) == s.estimates.end()) s.estQueue.push_back(key);
        }
    }
}

void GuiApp::PumpEstimates() {
    // `train_session.py --estimate` in hidden children, four at a time; the UI only reads the finished answers.
    InteractiveState& s = inter_;
    for (std::size_t i = 0; i < s.estJobs.size();) {
        InteractiveState::EstimateJob& job = s.estJobs[i];
        if (job.process->Running()) {
            ++i;
            continue;
        }
        TimeEstimate est;
        try {
            std::ifstream in(job.file);
            const nlohmann::json j = nlohmann::json::parse(in, nullptr, false);
            if (j.is_object() && j.contains("stages") && job.process->ExitCode() == 0) {
                est.total = j.value("total_seconds", 0.0);
                est.cold = j.value("total_seconds_cold", 0.0);
                est.note = j.value("note", std::string());
                for (const auto& st : j["stages"]) est.stages.emplace_back(st.value("name", std::string()), st.value("seconds", 0.0));
                est.ready = est.total > 0.0;
            }
        } catch (...) {
        }
        est.failed = !est.ready;
        s.estimates[job.key] = est;
        std::error_code rec;
        fs::remove(job.file, rec);
        s.estJobs.erase(s.estJobs.begin() + static_cast<std::ptrdiff_t>(i));
    }
    const fs::path root = RepoRoot();
    const fs::path python = root / "tools" / "training" / ".venv" / "Scripts" / "python.exe";
    const std::string sessionsText = dr::SessionsRoot();
    const fs::path sessions = sessionsText;
    while (!s.estQueue.empty() && s.estJobs.size() < 4) {
        const std::string key = s.estQueue.back();
        s.estQueue.pop_back();
        if (s.estimates.find(key) != s.estimates.end()) continue;
        bool running = false;
        for (const auto& job : s.estJobs) running = running || job.key == key;
        if (running) continue;
        // key = mesh | triangles | idea | quick or full
        const std::size_t a = key.rfind('|'), b = key.rfind('|', a - 1), c = key.rfind('|', b - 1);
        const std::string mesh = key.substr(0, c), idea = key.substr(b + 1, a - b - 1), mode = key.substr(a + 1);
        std::error_code ec;
        if (!sessionsText.empty()) fs::create_directories(sessions, ec);
        InteractiveState::EstimateJob job;
        job.key = key;
        job.file = (sessions / ("estimate_" + idea + "_" + mode + ".tmp.json")).string();
        job.process = std::make_unique<ChildProcess>();
        std::string error;
        const std::string args = "-I " + Quoted(SandboxRunner()) + " --sandbox-session --idea " + idea + " --mesh \"" + mesh +
                                 "\" --estimate" + (mode == "quick" ? " --quick" : "");
        if (sessionsText.empty() || !fs::exists(python, ec) ||
            !job.process->Start(python.string(), args, sessions.string(), job.file, error)) {
            s.estimates[key] = TimeEstimate{ false, true, 0.0, {} };
            continue;
        }
        s.estJobs.push_back(std::move(job));
    }
}

void GuiApp::FramePickIdea() {
    bool back = false;
    bool start = false;
    int picked = -1;
    if (inter_.estQueue.empty() && inter_.estJobs.empty()) QueueEstimates();
    PumpEstimates();
    BeginDrawing();
    ClearBackground(kBackground);
    Header("Pick a winner", TextFormat("Mesh: %s, %zu triangles", inter_.meshLabel.c_str(), inter_.meshTriangles));
    constexpr int rowH = 23;
    for (std::size_t i = 0; i < sizeof(kIdeas) / sizeof(kIdeas[0]); ++i) {
        const IdeaOption& idea = kIdeas[i];
        const int y = 96 + static_cast<int>(i) * rowH;
        bool on = inter_.ideaSel == static_cast<int>(i);
        GuiSetState(idea.enabled ? STATE_NORMAL : STATE_DISABLED);
        GuiToggle(Slot(40, y, 420, rowH - 3), idea.title, &on);
        GuiSetState(STATE_NORMAL);
        if (idea.enabled && on && inter_.ideaSel != static_cast<int>(i)) picked = static_cast<int>(i);
        if (idea.enabled) {
            const auto q = inter_.estimates.find(EstimateKey(inter_, idea.id, true));
            const auto f = inter_.estimates.find(EstimateKey(inter_, idea.id, false));
            const auto text = [](const std::map<std::string, TimeEstimate>::const_iterator& it,
                                 const std::map<std::string, TimeEstimate>& all) {
                if (it == all.end()) return std::string("...");
                if (!it->second.ready) return std::string("?");
                std::string t = Approx(it->second.total);
                if (it->second.cold > it->second.total + 1.0) t += " (first run of the day up to " + Approx(it->second.cold) + ")";
                return t;
            };
            DrawText(("about " + text(q, inter_.estimates) + " quick, " + text(f, inter_.estimates) + " full").c_str(),
                     470, y + 4, 13, ORANGE);
        }
        DrawText(idea.line, 700, y + 4, 13, idea.enabled ? RAYWHITE : GRAY);
    }
    back = BackButton(GetScreenHeight() - 100);
    GuiSetState(inter_.ideaSel >= 0 ? STATE_NORMAL : STATE_DISABLED);
    if (GuiButton(Slot(220, GetScreenHeight() - 100, 200, 44), "Start training")) start = true;
    GuiSetState(STATE_NORMAL);
    // Follow-up ideas: which finished session they reuse, and idea 165's cache settings.
    // What the chosen winner costs beyond the time (a long table fill, a table's memory, a first-run warm-up).
    if (inter_.ideaSel >= 0) {
        const auto e = inter_.estimates.find(EstimateKey(inter_, kIdeas[inter_.ideaSel].id, options_.smokeQuick));
        if (e != inter_.estimates.end() && !e->second.note.empty()) DrawWrapped(e->second.note, 40, GetScreenHeight() - 150, 1100, 14, ORANGE);
    }
    bool cycleBase = false;
    int kStep = 0, zStep = 0;
    const std::string chosenIdea = inter_.ideaSel >= 0 ? kIdeas[inter_.ideaSel].id : std::string();
    const std::string baseIdea = BaseIdeaOf(chosenIdea);
    std::vector<std::string> candidates;
    for (const auto& c : inter_.baseCands) {
        if (c.first == baseIdea) candidates.push_back(c.second);
    }
    if (!baseIdea.empty()) {
        const int by = GetScreenHeight() - 100;
        std::string label = "Idea " + baseIdea + " session: newest on this mesh";
        if (candidates.empty()) label = "Idea " + baseIdea + " session: none, train one first";
        else if (inter_.baseSel >= 0 && inter_.baseSel < static_cast<int>(candidates.size())) label = candidates[static_cast<std::size_t>(inter_.baseSel)];
        if (label.size() > 40) label = label.substr(0, 40);
        cycleBase = GuiButton(Slot(440, by, 330, 44), label.c_str());
        if (chosenIdea == "165") {
            DrawText("Stored answers K", 790, by - 2, 14, LIGHTGRAY);
            if (GuiButton(Slot(790, by + 16, 28, 28), "-")) kStep = -1;
            DrawText(TextFormat("%d", inter_.onionAnchors), 826, by + 21, 18, ORANGE);
            if (GuiButton(Slot(860, by + 16, 28, 28), "+")) kStep = 1;
            DrawText("Zone (degrees)", 930, by - 2, 14, LIGHTGRAY);
            if (GuiButton(Slot(930, by + 16, 28, 28), "-")) zStep = -1;
            DrawText(TextFormat("%d", inter_.zoneDeg), 966, by + 21, 18, ORANGE);
            if (GuiButton(Slot(1000, by + 16, 28, 28), "+")) zStep = 1;
        }
    }
    EndDrawing();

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
    if (s.estimates.find(EstimateKey(s, s.ideaId, s.quick)) == s.estimates.end()) s.estQueue.push_back(EstimateKey(s, s.ideaId, s.quick));
    s.stageSeen.clear();
    s.stageStartElapsed = 0.0;
    s.startS = GetTime();
    s.endS = 0.0;
    s.lastPollS = 0.0;
    screen_ = Screen::Training;

    const fs::path root = RepoRoot();
    const fs::path python = root / "tools" / "training" / ".venv" / "Scripts" / "python.exe";
    const fs::path script = SandboxRunner();
    const std::string sessionsText = dr::SessionsRoot();
    std::error_code ec;
    if (sessionsText.empty()) {
        s.trainFailed = true;
        s.trainError = "LOCALAPPDATA is not set: sessions are kept in %LOCALAPPDATA%\\NOSP\\sessions.";
        return;
    }
    const fs::path sessions = sessionsText;
    if (!fs::exists(python, ec)) {
        s.trainFailed = true;
        s.trainError = "The training Python is missing: " + python.string();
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
                if (!stage.empty()) s.stage = stage;
                s.stageIndex = static_cast<int>(NumberOf(j, { "stage_index", "index", "stage_idx" }, s.stageIndex));
                s.stageCount = static_cast<int>(NumberOf(j, { "stage_count", "stages", "count" }, s.stageCount));
                double pct = NumberOf(j, { "percent", "pct" }, -1.0); // the runner writes 0..100
                if (pct >= 0.0) pct /= 100.0;
                else pct = NumberOf(j, { "fraction", "progress" }, -1.0);
                if (pct < 0.0 && s.stageCount > 0) pct = static_cast<double>(s.stageIndex) / s.stageCount;
                if (pct >= 0.0) s.fraction = static_cast<float>(std::clamp(pct, 0.0, 1.0));
                const std::string line = TextOf(j, { "last_line", "log", "last_log", "message" });
                if (!line.empty()) s.lastLine = line;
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
            s.trainError = error.empty() ? "The runner ended with status " + (ses.status.empty() ? std::string("unknown") : ses.status) +
                                               " (exit code " + std::to_string(s.process->ExitCode()) + ")."
                                         : "The runner ended without a finished session (exit code " +
                                               std::to_string(s.process->ExitCode()) + "): " + error;
            if (!s.lastLine.empty()) s.trainError += " Last line: " + s.lastLine;
            s.trainError += " Output: " + s.runnerLog;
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
        if (j.value("status", std::string()) == "cancelled") return;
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
    InteractiveState& s = inter_;
    if (s.cancelling && (!s.process || !s.process->Running() || GetTime() - s.cancelSentS >= 3.0)) FinishCancel();
    const bool running = s.process != nullptr;
    if (running && !s.cancelling) PollTraining();
    PumpEstimates();
    if (s.trainDone) {
        dr::Session ses;
        std::string error;
        if (dr::ReadSession(s.outDir, ses, error)) {
            s.trainDone = false;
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
    BeginDrawing();
    ClearBackground(kBackground);
    Header(TextFormat("Training idea %s on %s", s.ideaId.c_str(), s.meshLabel.c_str()), nullptr);
    const std::string stageText = s.stageCount > 0 ? std::string(TextFormat("Stage %d of %d: %s", std::min(s.stageIndex + 1, s.stageCount), s.stageCount, s.stage.c_str()))
                                                   : s.stage;
    DrawText(over ? (s.trainCancelled ? "Cancelled" : "Stopped") : s.cancelling ? "Cancelling..." : stageText.c_str(), 40, 76, 20, ORANGE);
    float value = s.fraction;
    GuiProgressBar(Slot(40, 120, 880, 28), "", "", &value, 0.0f, 1.0f);
    DrawText(TextFormat("%.0f %%", s.fraction * 100.0f), 930, 124, 18, RAYWHITE);
    if (s.stage != s.stageSeen) {
        s.stageSeen = s.stage;
        s.stageStartElapsed = elapsed;
    }
    std::string timeText = std::string("Elapsed ") + Seconds(elapsed);
    const auto est = s.estimates.find(EstimateKey(s, s.ideaId, s.quick));
    if (est != s.estimates.end() && est->second.ready && !over) {
        // time left: the estimated stages not yet started, plus what is left of the stage running now
        double after = 0.0, current = 0.0;
        bool found = false;
        for (const auto& st : est->second.stages) {
            if (found) after += st.second;
            else if (st.first == s.stage) {
                found = true;
                current = st.second;
            }
        }
        if (!found) after = est->second.total; // "Starting": the whole run is ahead
        const double left = after + std::max(0.0, current - (elapsed - s.stageStartElapsed)) + (found ? 0.0 : 0.0);
        timeText += TextFormat("   |   estimated total about %s, about %s left", Approx(est->second.total).c_str(),
                               Approx(std::max(left, 1.0)).c_str());
    }
    DrawText(timeText.c_str(), 40, 162, 18, LIGHTGRAY);
    if (!s.lastLine.empty()) DrawWrapped(s.lastLine, 40, 196, 1100, 16, GRAY);
    if (s.trainCancelled) DrawText("Cancelled. The session is marked cancelled and cannot be opened.", 40, 260, 18, ORANGE);
    if (s.trainFailed) DrawWrapped(s.trainError, 40, 260, 1100, 18, kRed);
    if (running) {
        GuiSetState(s.cancelling ? STATE_DISABLED : STATE_NORMAL);
        cancel = GuiButton(Slot(40, 320, 200, 44), "Cancel");
        GuiSetState(STATE_NORMAL);
        DrawText("The window stays responsive while the runner works.", 40, 380, 16, GRAY);
    } else {
        back = BackButton(320);
    }
    EndDrawing();

    if (cancel) CancelTraining();
    if (back) screen_ = Screen::PickIdea;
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
    constexpr int rowH = 34;
    const int listTop = 140;
    const int visible = std::max(1, (GetScreenHeight() - 100 - 20 - listTop) / rowH);
    const int count = static_cast<int>(inter_.sessions.size());
    const float wheel = GetMouseWheelMove();
    if (wheel < 0.0f && inter_.sessionTop + visible < count) ++inter_.sessionTop;
    if (wheel > 0.0f && inter_.sessionTop > 0) --inter_.sessionTop;

    bool back = false;
    bool open = false;
    bool refresh = false;
    int picked = -1;
    BeginDrawing();
    ClearBackground(kBackground);
    Header("Load session", "Newest first. Only a finished (done) session can be opened.");
    DrawText("Idea", 56, listTop - 24, 14, GRAY);
    DrawText("Mesh", 130, listTop - 24, 14, GRAY);
    DrawText("Date", 400, listTop - 24, 14, GRAY);
    DrawText("Status", 580, listTop - 24, 14, GRAY);
    DrawText("Training time", 720, listTop - 24, 14, GRAY);
    if (count == 0) DrawText("No session yet. Make one with New session.", 40, listTop + 6, 18, GRAY);
    for (int k = inter_.sessionTop; k < std::min(count, inter_.sessionTop + visible); ++k) {
        const SessionRow& row = inter_.sessions[static_cast<std::size_t>(k)];
        const int y = listTop + (k - inter_.sessionTop) * rowH;
        const Rectangle box = Slot(40, y, 1000, rowH - 3);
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
            DrawText(row.session.idea.c_str(), 56, y + 8, 16, c);
            DrawText(row.session.meshName.c_str(), 130, y + 8, 16, c);
            DrawText(date.c_str(), 400, y + 8, 16, c);
            DrawText(row.session.status.empty() ? "unknown" : row.session.status.c_str(), 580, y + 8, 16,
                     done ? GREEN : ORANGE);
            DrawText(row.session.trainSeconds > 0.0 ? Seconds(row.session.trainSeconds).c_str() : "-", 720, y + 8, 16, c);
        } else {
            std::string why = row.error;
            if (why.size() > 70) why = why.substr(0, 70) + "...";
            DrawText(TextFormat("%s: unreadable (%s)", row.name.c_str(), why.c_str()), 56, y + 8, 16, kRed);
        }
    }
    back = BackButton(GetScreenHeight() - 100);
    const bool canOpen = inter_.sessionSel >= 0 && inter_.sessionSel < count &&
                         inter_.sessions[static_cast<std::size_t>(inter_.sessionSel)].readable &&
                         inter_.sessions[static_cast<std::size_t>(inter_.sessionSel)].session.status == "done";
    GuiSetState(canOpen ? STATE_NORMAL : STATE_DISABLED);
    if (GuiButton(Slot(220, GetScreenHeight() - 100, 200, 44), "Open session")) open = true;
    GuiSetState(STATE_NORMAL);
    if (GuiButton(Slot(440, GetScreenHeight() - 100, 160, 44), "Refresh")) refresh = true;
    if (!inter_.loadNote.empty()) DrawText(inter_.loadNote.c_str(), 620, GetScreenHeight() - 88, 16, kRed);
    EndDrawing();

    if (picked >= 0) inter_.sessionSel = picked;
    if (back) screen_ = Screen::SessionStart;
    if (refresh) RefreshSessions();
    if (open && canOpen) OpenSession(inter_.sessions[static_cast<std::size_t>(inter_.sessionSel)].session);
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
    if (name == "open") {
        // opens the newest finished session as if it had been picked in Load session
        RefreshSessions();
        for (const SessionRow& row : inter_.sessions) {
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
    inter_.meshTriangles = render::LoadObjMesh(inter_.meshPath).mesh.triangles.size();
    inter_.ideaSel = 0;
    for (std::size_t i = 0; i < sizeof(kIdeas) / sizeof(kIdeas[0]); ++i) {
        if (!options_.smokeIdea.empty() && options_.smokeIdea == kIdeas[i].id && kIdeas[i].enabled) inter_.ideaSel = static_cast<int>(i);
    }
    RefreshBaseCandidates();
    if (name == "mesh") screen_ = Screen::PickMesh;
    else if (name == "idea") screen_ = Screen::PickIdea;
    else if (name == "training") {
        inter_.ideaId = "09";
        inter_.stage = "Collecting the views";
        inter_.stageIndex = 2;
        inter_.stageCount = 5;
        inter_.fraction = 0.4f;
        inter_.lastLine = "views 96 / 240 labelled";
        inter_.startS = GetTime() - 42.0;
        inter_.process.reset();
        inter_.trainFailed = false;
        inter_.trainCancelled = false;
        screen_ = Screen::Training;
    }
}

void GuiApp::SmokeStartTraining() {
    // The mesh comes through the same loader as the dialog's answer; the winner is picked by its id.
    EnterSessionStart();
    TestLoadMesh(inter_, options_.smokeMesh, fs::path(options_.smokeMesh).filename().string());
    inter_.ideaSel = -1;
    for (std::size_t i = 0; i < sizeof(kIdeas) / sizeof(kIdeas[0]); ++i) {
        if (options_.smokeIdea == kIdeas[i].id && kIdeas[i].enabled) inter_.ideaSel = static_cast<int>(i);
    }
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
    std::printf("[NOSP] smoke: training idea %s on %s (%zu triangles)%s\n", options_.smokeIdea.c_str(), options_.smokeMesh.c_str(),
                inter_.meshTriangles, options_.smokeQuick ? ", quick" : "");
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
                      screen_ == Screen::LoadSession || failed_;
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
    shotTaken_ = true;
    TakeScreenshot(options_.smokeShot.c_str());
    std::printf("[NOSP] gui: screenshot %s\n", options_.smokeShot.c_str());
    return true;
}

} // namespace nosp::ui
