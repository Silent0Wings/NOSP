// The app's GUI (owner, item 232; plan_app_runnable_winners.md, "Added"): entry menu -> scene options -> loading
// screen -> running scene with a live side-by-side panel; Esc returns to the menu. Drawn with raygui
// (external/raygui). Everything runs on the main thread (GL included), except the scene's file reading, which
// LoadWinnerScene does on its own worker threads while the loading screen waits. Numbers are shown, never recorded.
#pragma once

#include "nosp/features/DataRoot.hpp"
#include "nosp/features/SceneFeature.hpp"
#include "nosp/ui/FlyCamera.hpp"
#include "nosp/ui/SessionExport.hpp"
#include "nosp/ui/SessionProcess.hpp"
#include "nosp/scene/WinnerScene.hpp"
#include "raylib.h"

#include <array>
#include <cstddef>
#include <functional>
#include <future>
#include <map>
#include <memory>
#include <set>
#include <utility>
#include <string>
#include <vector>

namespace nosp::ui {

/// The recorded camera paths of the winners' scenes (idea 166's files): mix_1..mix_4, slow_5, slow_6, fast_7,
/// fast_8, inplace_9. One choice after them is the free camera.
inline constexpr int kPathCount = 9;

/// The GUI's own command-line options: --gui-smoke N [--gui-smoke-view full|split].
struct GuiOptions {
    int smokeFrames = 0;      ///< > 0: the app makes the menu's choices (smokeFeature, S10, mix_1), runs N frames, exits 0
    bool smokeSplit = false;  ///< the smoke run starts in the split view
    std::string smokeFeature = "plain"; ///< --gui-smoke-feature ID
    std::string smokeDiagram;           ///< --gui-smoke-diagram ID: the menu opens that diagram (held 10 s), then exits 0
    bool smokeKeyD = false;             ///< --gui-smoke-key-d: the running screen opens its diagram at frame 30 (held 10 s)
    bool smokeShortcuts = false;        ///< --gui-smoke-shortcuts: the shortcut panel starts open (pictures of it)
    bool smokeSpin = false;             ///< --gui-smoke-spin: the smoke run uses the free camera and turns it 2 degrees a frame, logging the yaw
    bool smokeClean = false;            ///< --gui-smoke-clean: the running screen draws the scene only (no text panel, buttons or shortcut line), for pictures
    bool smokeDebug = false;            ///< --gui-smoke-debug: the running screen switches the method's debug view on at frame 2 (as the G key)
    std::string smokeTab;               ///< --gui-smoke-tab KEY: the menu opens on that category, held 5 s, then exits 0
    std::string smokeScreen;            ///< --gui-smoke-screen NAME (start, mesh, idea, training, load): opens that interactive screen
    std::string smokeScreenMesh;        ///< --gui-smoke-screen-mesh PATH: the mesh those screens show (default: the bunny)
    std::string smokeShot;              ///< --gui-smoke-shot PATH: a screenshot of the smoke tab or screen, taken after ~1 s
    std::string smokeMesh;              ///< --gui-smoke-mesh PATH: the mesh path the file dialog would return (the dialog is not opened)
    std::string smokeIdea;              ///< --gui-smoke-idea ID: with --gui-smoke-mesh, trains that winner, then opens the session
    bool smokeQuick = false;            ///< --gui-smoke-quick: the runner gets --quick (9 to 20 s runs)
    int smokeAnchors = 0;               ///< --gui-smoke-anchors K: idea 165's stored answers (0 = the screen's default)
    int smokeZone = 0;                  ///< --gui-smoke-zone DEG: idea 165's zone in degrees (0 = the screen's default)
    double smokeShotEvery = 0.0;        ///< --gui-smoke-shot-every S: during training, a screenshot <shot>_<n>.png every S seconds
    double smokeCancelAfter = 0.0;      ///< --gui-smoke-cancel-after S: presses Cancel S seconds after training started
    bool startDebugView = false;        ///< --debug-view: the running screen starts with the debug view on (G still toggles)
    double smokeMainMenuAfter = 0.0;    ///< --gui-smoke-main-menu-after S: presses Main menu S s after the smoke screen or training began
    std::string smokeConfirm = "yes";   ///< --gui-smoke-confirm yes|no|keep: the answer to the confirm (keep: the install keeps running)
    int smokeCycles = 0;                ///< --gui-smoke-cycles N: N rounds of open winner -> Main menu (leak check), then exits 0
    std::string smokeCycleIds;          ///< --gui-smoke-cycle-ids A,B,C: the winners those rounds open, in turn (default 149,169,164)
    std::string smokeSession;           ///< --gui-smoke-session NAME: --gui-smoke-screen load/open picks that session folder (default: the newest done)
    std::string smokeExportTo;          ///< --gui-smoke-export DIR: on the load or running screen, Export model as if the folder picker returned DIR
};

/// The bunny/dragon viewer, run from the menu in the same window. Returns when Esc is pressed: its exit code.
using BunnyViewerFn = std::function<int()>;

/// The scale of the menu's and the interactive screens' layout: 1 at the default 1280 x 720 window, larger when the window is
/// larger (a maximized window), so text and rows grow with it instead of staying in the top-left corner. Clamped to [1, 3].
float UiScale();

/// One keyboard shortcut of a screen. Each screen's handlers read its table, and the shortcut panel (H) lists the same table,
/// so the two cannot drift apart.
struct Shortcut {
    int key;           ///< raylib KEY_*
    const char* label; ///< as shown: "G", "F1", "Esc"
    const char* what;  ///< what it does, in a few words
};

/// H opens and closes the shortcut panel on every GUI screen (its state is kept across screens for the session).
inline constexpr int kShortcutsKey = KEY_H;

/// Backspace (and the "Main menu" button at the top right) on every screen but the menu: back to the main menu, stopping
/// all work (a training run, the estimates, the running winner; a running install after a confirm). Not a camera key.
inline constexpr int kMainMenuKey = KEY_BACKSPACE;
inline constexpr Shortcut kMainMenuShortcut{ kMainMenuKey, "Backspace", "main menu (stops all work)" };

/// Word-wrapped lines of `text` that fit `maxWidth` pixels at `size` pixels.
std::vector<std::string> WrapText(const std::string& text, int maxWidth, int size);

/// Word-wrapped text at (x, y), size in pixels; returns the height it took.
int DrawWrapped(const std::string& text, int x, int y, int maxWidth, int size, Color color);

/// One line of a text panel.
struct TextRow {
    std::string text;
    int size = 16;
    Color color{ 255, 255, 255, 255 };
};

/// A panel at (x, y) holding `rows`: its width is the longest row (plus padding), never more than `maxWidth`;
/// longer rows wrap. Returns the panel's height.
int DrawTextPanel(int x, int y, int maxWidth, const std::vector<TextRow>& rows);

/// One shipped mesh the interactive mode offers.
struct InteractiveMesh {
    std::string label;
    std::string relative; ///< repository-relative path, resolved with render::ResolveAssetPath
};

/// One row of the Load session list.
struct SessionRow {
    std::string folder;   ///< absolute
    std::string name;     ///< the folder's name
    bool readable = false;
    std::string error;    ///< why it is unreadable
    features::dataroot::Session session;
};

/// The runner's time estimate of one idea on one mesh (train_session.py --estimate).
struct TimeEstimate {
    bool ready = false;
    bool failed = false;
    double total = 0.0;
    std::vector<std::pair<std::string, double>> stages; ///< "device check" first, then the idea's stages
    std::string note;   ///< a plain remark of the estimate (memory, a long fill)
    std::string source; ///< "model" or "model + median of past sessions"
};

/// What the interactive screens keep between frames.
struct InteractiveState {
    std::vector<InteractiveMesh> meshes;
    int meshSel = -1;
    std::string meshPath;       ///< the chosen mesh, absolute
    std::string meshLabel;
    std::size_t meshTriangles = 0; ///< triangles of the mesh; for a splat scene file, its splat count
    bool meshIsSplat = false;      ///< the chosen file is a splat scene (.ksplat): only the splat winners take it
    std::string meshError;
    int ideaSel = -1;
    std::vector<SessionRow> sessions;
    int sessionSel = -1;
    int sessionTop = 0;
    std::string loadNote;
    // training
    std::unique_ptr<ChildProcess> process;
    std::string outDir;         ///< the session folder being trained (absolute)
    std::string ideaId;
    double startS = 0.0;
    double endS = 0.0;
    double lastPollS = 0.0;
    std::string stage;
    int stageIndex = 0;
    int stageCount = 0;
    float fraction = 0.0f;
    std::string lastLine;
    std::string runnerLog;      ///< the runner's console output file
    std::string trainError;
    bool trainDone = false;
    bool trainFailed = false;
    bool trainCancelled = false;
    bool quick = false;         ///< the runner gets --quick
    int onionAnchors = 4;       ///< idea 165: stored answers K of the onion cache (the runner gets --anchors)
    int zoneDeg = 4;            ///< idea 165: the zone of a stored answer in degrees (the runner gets --zone-deg)
    /// finished sessions of this mesh that 160, 165, 62 and 81 can reuse: (idea, folder name); filled when the idea screen opens
    std::vector<std::pair<std::string, std::string>> baseCands;
    int baseSel = -1;           ///< -1: the runner takes the newest of the base idea on this mesh; else an index into the matching baseCands
    // time estimates: every idea, quick and full, for the chosen mesh; one runner call per mesh (--idea all) in the background
    std::map<std::string, TimeEstimate> estimates; ///< key: mesh path | triangles | idea | quick/full
    std::vector<std::string> estQueue;             ///< meshes (mesh path | triangles) still to ask for
    std::set<std::string> estDone;                 ///< meshes whose call ended: a key still missing then has no estimate
    struct EstimateJob {
        std::unique_ptr<ChildProcess> process;
        std::string key;  ///< the mesh being asked for (mesh path | triangles)
        std::string file; ///< its output file
    };
    std::vector<EstimateJob> estJobs;              ///< at most 2 runner calls at once
    std::string stageSeen;                         ///< the stage the training screen last saw
    double stageStartElapsed = 0.0;                ///< elapsed seconds when that stage began
    double lastOutputS = 0.0;                      ///< GetTime() when the runner's stage or last line last changed
    bool cancelling = false;    ///< CTRL_BREAK sent, waiting for the runner to end (3 s, then the tree is killed)
    double cancelSentS = 0.0;
    // training dependencies (tools/install/install_training_deps.bat into %LOCALAPPDATA%/NOSP/python)
    std::unique_ptr<ChildProcess> depsProcess; ///< the installer's console (install or remove)
    bool depsRemoving = false;  ///< the running console is --remove
    std::string depsState;      ///< status.json "state" once read: running, ok, failed, removed
    std::string depsStep;       ///< status.json "step"
    std::string depsError;      ///< a check or start failure, or status.json "error"
    std::string depsLogTail;    ///< the last lines of install.log after a failure
    bool depsConfirmRemove = false; ///< Remove pressed once: the second press removes
    bool depsRestart = false;   ///< the install finished: offer Restart
    double depsPollS = 0.0;
    // Export model (a finished session's result copied to a folder the user picks; SessionExport.hpp), on a worker thread
    std::future<ExportResult> exportJob;
    std::string exportNote;     ///< the last export's one-line result (or "Exporting ...")
    bool exportOk = false;
    std::string exportNoteShort; ///< the same line with the export folder as "...\<its name>" (for a narrow screen)
    bool smokeExportStarted = false; ///< --gui-smoke-export: the one export of the run has been started
};

class GuiApp {
public:
    GuiApp(GuiOptions options, bool glReady, std::string glError, BunnyViewerFn bunnyViewer);
    ~GuiApp();
    GuiApp(const GuiApp&) = delete;
    GuiApp& operator=(const GuiApp&) = delete;

    /// Runs until the window closes, Quit is chosen, or the smoke run is done. Returns the exit code.
    [[nodiscard]] int Run();

private:
    enum class Screen { Menu, Options, Loading, Running, SessionStart, PickMesh, PickIdea, Training, LoadSession, TrainingDeps };
    enum class Stage { WaitScene, LoadChosen, LoadPlain, ReadPath };
    struct SceneLoad {
        bool ok = false;
        std::string error;
        scene::WinnerScene scene;
    };

    // GuiApp.cpp: menu, options, loading
    void FrameMenu(bool& runBunny);
    void FrameOptions();
    void EnterOptions(std::size_t featureIndex);
    void RefreshPathChoices();
    void FrameLoading();
    void StartLoading();
    void StepLoading();
    void FailLoading(const std::string& error);
    features::ProgressFn ProgressFor(float base, float span);
    bool DrawLoadingScreen(); // true when its Back button is pressed
    void EnterRunning();
    void ReleaseLoaded();

    // GuiInteractive.cpp: the Interactive tab's screens (item 260)
    void EnterSessionStart();
    void FrameSessionStart();
    void FramePickMesh();
    void FramePickIdea();
    void PumpEstimates();
    void QueueEstimates();
    void RefreshBaseCandidates();
    void FrameTraining();
    void FrameLoadSession();
    void StartTraining();
    void PollTraining();
    void CancelTraining();
    void RefreshSessions();
    void OpenSession(const features::dataroot::Session& session); ///< sets the active session, loads that idea's feature
    bool MaybeTakeShot();   ///< --gui-smoke-shot: a screenshot once per run, ~1 s after the screen opened
    void OpenSmokeScreen(const std::string& name);
    void SmokeStartTraining();  ///< --gui-smoke-mesh/--gui-smoke-idea: the mesh and winner picks, then Start training
    void SmokeTrainTick();      ///< screenshots, the timed Cancel and the end of such a run
    void FinishCancel();        ///< the runner is over (or killed): the session is marked cancelled
    void EnterTrainingDeps();   ///< the "Training dependencies" screen (install, remove, restart)
    void FrameTrainingDeps();
    void StartDepsInstaller(bool remove);
    void PollDepsInstaller();

    // Main menu from anywhere (GuiApp.cpp): the button and key, the confirm, the full stop
    void MainMenuControl();     ///< draws the top-right "Main menu" button (inside a frame) and reads its key; sets mainMenuAsked_
    void StartExport(const features::dataroot::Session& session); ///< Export model: the folder picker, then the copy on a worker thread
    void PollExport();          ///< every frame: the export's result once its worker is done
    bool ExportControl();       ///< the running screen of a session: "Export model" under Main menu; true when pressed
    void HandleMainMenuAsk();   ///< after a frame: asks to confirm (training, install) or goes to the menu at once
    void FrameConfirm();        ///< the confirm dialog, drawn instead of the screen while it is open
    void AnswerConfirm(int choice); ///< 0: Yes / Stop the install, 1: Keep the install running (Deps only), 2: No / Stay here
    void GoToMainMenu(bool stopDeps); ///< stops the runner, estimates, (the install), unloads the scene, resets Interactive
    void StopEstimates();       ///< ends every estimate job (their processes are killed) and empties the queue
    void StopDepsInstaller();   ///< kills the install console's tree and records status "stopped"
    void PumpBackground();      ///< every frame: the cancel's kill timer, the abandoned scene reads
    void SmokeMainMenuTick();   ///< --gui-smoke-main-menu-after: the timed press, the confirm's answer, the shots, the end
    void SmokeCycleTick();      ///< --gui-smoke-cycles: open winner -> Main menu rounds, memory printed after each

    // mechanism diagrams (GuiApp.cpp): assets/ideas/<id>_mechanism.png, one per feature entry
    void LoadDiagrams();
    bool HasDiagram(std::size_t index) const;
    void OpenDiagram(std::size_t index);
    void UpdateDiagram(); ///< closes it when its time is up or the mouse is pressed
    void DrawDiagram();   ///< the overlay, fading out over its last 0.3 s
    /// The "H: shortcuts" hint at the bottom right and, when open, the panel listing `keys` (plus `extra` lines) above it.
    void DrawShortcuts(const Shortcut* keys, std::size_t count, const std::vector<std::string>& extra = {});

    // GuiRunning.cpp: the running screen
    void FrameRunning();
    void EnsureTargets(int width, int height);
    void UnloadTargets();
    void SubmitTo(RenderTexture2D& target, features::SceneFeature& feature);
    const features::FrameStats& PlainStats() const;
    RenderTexture2D& PlainTarget();

    GuiOptions options_;
    bool glReady_ = false;
    std::string glError_;
    BunnyViewerFn bunny_;
    std::vector<features::FeatureInfo> features_;
    std::string menuNote_;
    Screen screen_ = Screen::Menu;
    bool quit_ = false;
    bool smokeDone_ = false;

    // the entry menu: the selected category (tab), and the keyboard's entry within it
    int tab_ = 0;
    std::size_t entrySel_ = 0;
    std::size_t entryTop_ = 0;  ///< the first entry shown (the list scrolls)
    bool tabSmoke_ = false;     ///< --gui-smoke-tab: the menu holds its tab for the grab, then the run ends
    double tabSmokeStartS_ = 0.0;

    // the options
    std::size_t feature_ = 0; ///< index into features_
    int sceneIndex_ = 0;      ///< S10, S40, S160
    int cameraIndex_ = 0;     ///< 0..kPathCount-1 the recorded paths, kPathCount the free camera
    std::array<bool, kPathCount + 1> pathAvailable_{};
    std::size_t ownFrames_ = 0; ///< an own-scene method's path length (0: free camera only)

    // loading
    std::string sceneName_;
    std::string pathName_;
    bool freeCamera_ = false;
    std::future<SceneLoad> sceneFuture_;
    Stage stage_ = Stage::WaitScene;
    bool failed_ = false;
    bool cancel_ = false;
    std::string loadError_;
    std::string loadLabel_;
    float loadFraction_ = 0.0f;
    double loadStartS_ = 0.0;

    // loaded: the scene, the chosen method, the plain pipeline (null when the chosen one is the plain pipeline)
    scene::WinnerScene scene_;
    std::unique_ptr<features::SceneFeature> chosen_;
    std::unique_ptr<features::SceneFeature> plain_;
    std::vector<scene::PathFrame> path_;
    bool ownPath_ = false;       ///< the own-scene method's own path (its CameraAt), not path_
    std::size_t pathSize_ = 0;   ///< frames of the path in use (path_ or the own path)
    Camera3D camera_{};
    std::size_t pathFrame_ = 0;

    // running
    bool showPlain_ = false; ///< P: the full view shows the plain pipeline
    bool split_ = false;     ///< V: plain on the left, chosen on the right
    RenderTexture2D targetChosen_{};
    RenderTexture2D targetPlain_{};
    int targetW_ = 0;
    int targetH_ = 0;
    int runFrames_ = 0;
    /// The live comparison averages the GPU times over the last ~2 s (120 frames at 60 fps): one frame's GPU
    /// timer is noisy and a cache-miss frame of 171 can read several times slower than its average.
    double avgChosenGpuUs_ = -1.0;
    double avgBaseGpuUs_ = -1.0;
    bool debugView_ = false; ///< G: the chosen method's debug view (SceneFeature::SetDebugView), off by default
    FlyCamera fly_;          ///< the free camera's angles (yaw wraps, pitch clamped); reset when a scene starts
    bool mouseLook_ = false; ///< the right mouse button is held: the cursor is hidden and locked, mouse moves turn the camera
    bool showShortcuts_ = false; ///< H: the shortcut panel is open (kept across screens)

    // interactive mode
    InteractiveState inter_;
    double shotAtS_ = 0.0;
    bool shotTaken_ = false;
    bool trainSmoke_ = false;
    double trainSmokeStartS_ = 0.0;
    double nextTrainShotS_ = 0.0;
    int trainShotCount_ = 0;
    double endedAtS_ = 0.0;
    bool runShotTaken_ = false;
    int runShotCount_ = 0;

    // Main menu from anywhere
    enum class Confirm { None, Training, Deps };
    bool mainMenuAsked_ = false;        ///< the button or Backspace this frame
    Confirm confirm_ = Confirm::None;   ///< the open confirm dialog
    bool confirmTraining_ = false;      ///< the training confirm was answered Yes (the runner stops with the rest)
    std::vector<std::future<SceneLoad>> abandonedLoads_; ///< scene reads left mid-way: dropped once they finish (never waited on)
    double smokeMenuStartS_ = 0.0;
    bool smokeMenuPressed_ = false;
    bool smokeConfirmShot_ = false;
    double smokeMenuAtS_ = 0.0;         ///< when the menu came back (the smoke's end shot follows)
    int cycleRound_ = 0;
    int cycleMode_ = 0;                 ///< 0: leave after 60 running frames, 1: during the scene read, 2: during the method's Load
    double cycleMenuS_ = 0.0;           ///< when the menu came back in this round
    bool cycleInRound_ = false;
    bool cycleLoadAsk_ = false;         ///< mode 2: Main menu pressed from the loading screen's progress callback
    std::vector<std::string> cycleIds_;

    // mechanism diagrams: one texture per features_ entry (id 0 when its PNG is missing)
    std::vector<Texture2D> diagrams_;
    int diagramIndex_ = -1; ///< the features_ entry shown, -1 for none
    double diagramUntil_ = 0.0;
    double diagramHold_ = 2.0;
    bool diagramSmoke_ = false;
};

} // namespace nosp::ui
