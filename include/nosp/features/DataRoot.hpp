// The data root of the ported winners (interactive mode, item 260): where a feature reads its trained files from.
//
// With no session active, every feature reads the files of the winner's recorded run (winning_ideas/_output/<idea>/full/...),
// byte for byte as before. With a session active for a feature's idea, the same relative names are read from the
// session folder (%LOCALAPPDATA%/NOSP/sessions/<stamp>_<idea>_<mesh>/), and the feature draws the session's mesh.obj instead
// of the bunny.
// Ideas that share a feature count as one: 09 and 59 are the recursive split predictor, 47 and 61 the hybrid root split,
// 160 and 165 are 149's network with a cache, 62 is 56's classifier on re-jittered rays, 81 is 75's pick timed, 162 is
// 146's table with the tuned baseline, 147 is 145's table with normal bins (one feature), 190 is 183's curved field timed,
// 191 is 75's pick timed (as 81), 209 and 211 are 212's training and batched call.
#pragma once

#include <cstddef>
#include <string>
#include <string_view>
#include <vector>

namespace nosp::features::dataroot {

/// One trained session (what session.json holds, as far as the app needs it).
struct Session {
    std::string root;       ///< the session folder (absolute)
    std::string idea;       ///< 09, 59, 47, 61, 56, 75, 149, 160, 165, 62, 81, 14, 157, 146, 162, 145, 147 or 125
    std::string meshPath;   ///< <root>/mesh.obj (absolute)
    std::string meshName;   ///< the mesh's short name, e.g. "bunny"
    std::string meshSha256; ///< the mesh's sha256 from session.json ("" when absent)
    std::string created;    ///< start time as session.json writes it
    std::string status;     ///< running | done | failed | cancelled
    double trainSeconds = 0.0;
    std::vector<std::string> files; ///< the outputs session.json lists as existing (relative to root)
    std::size_t directions = 0;     ///< settings.directions (75) or settings.views (56): view directions of the dataset; 0 = unknown
    std::size_t shells = 0;         ///< radius shells per direction, counted from settings.shells; 0 = unknown
    std::size_t rays = 0;           ///< 14: rays per side the session's tool traced per view (settings.rays); 0 = unknown
    int onionAnchors = 0;           ///< 160, 165: stored answers K of the onion cache (settings.onion_anchors); 0 = not an onion session
    float zoneDeg = 0.0f;           ///< 160, 165: the zone of a stored answer in degrees (settings.zone_deg)
    std::vector<std::string> summary; ///< lines the session wants shown in the live panel (session.json "summary")
};

/// The one folder sessions live in: %LOCALAPPDATA%/NOSP/sessions (outside the repository; the sandboxed runner
/// tools/sessions_sandbox/train_session.py writes there and nowhere else). Empty when LOCALAPPDATA is not set.
[[nodiscard]] std::string SessionsRoot();
/// True when `path` resolves (absolute, weakly canonical: symlinks and .. resolved, case-insensitive on Windows) to a
/// path strictly below `folder`.
[[nodiscard]] bool PathStrictlyInside(const std::string& path, const std::string& folder);
/// PathStrictlyInside(path, SessionsRoot()).
[[nodiscard]] bool InsideSessionsRoot(const std::string& path);

/// Reads <root>/session.json. False with `error` when the folder is not inside SessionsRoot(), or the file is missing,
/// not JSON, lacks the idea, or names the mesh with anything but letters, digits, '-' and '_'.
[[nodiscard]] bool ReadSession(const std::string& root, Session& out, std::string& error);

/// The process-wide active session. Set before a feature loads, cleared when the recorded run is wanted again.
/// False (nothing changes) when the session's root is not inside SessionsRoot(): the app never reads a session from
/// anywhere else, and it only ever reads the recorded runs (it writes none of their files).
[[nodiscard]] bool SetActiveSession(const Session& session);
void ClearActiveSession();
[[nodiscard]] bool HasActiveSession() noexcept;
[[nodiscard]] const Session& ActiveSession() noexcept; ///< an empty Session when none is active

/// True when a session is active and its idea belongs to the same feature as `idea`.
[[nodiscard]] bool ActiveFor(std::string_view idea) noexcept;

/// The file `relative` of idea `idea`: <session>/<relative> when a session is active for it; else the recorded run's
/// file, `recordedPath` when given, otherwise winning_ideas/_output/<idea folder>/full/<relative> (repo-relative,
/// for render::ResolveAssetPath). A session path is absolute, which ResolveAssetPath also accepts.
/// A session file whose name is absolute or escapes the session folder (..) gives "" (nothing is opened).
[[nodiscard]] std::string ResolveIdeaPath(std::string_view idea, std::string_view relative,
                                          std::string_view recordedPath = {});

/// True when the active session is one of the scene winners (168, 169, 171, 174, 175): the app then reads the session's one-mesh
/// scene (scene/S10.scene.txt, scene/S10.mix_1.path.txt ...) in place of idea 166's recorded nine-mesh scene.
[[nodiscard]] bool SceneSessionActive() noexcept;
/// <session>/scene/<name> (absolute, forward slashes) while a scene session is active; empty otherwise.
[[nodiscard]] std::string SceneSessionFile(std::string_view name);
/// The session folder (absolute, forward slashes) while a scene session is active; empty otherwise.
[[nodiscard]] std::string SceneSessionRoot();

/// The mesh a feature draws: the session's mesh.obj when a session is active for `idea`, else `recordedPath` as is.
[[nodiscard]] std::string ResolveMeshPath(std::string_view idea, std::string_view recordedPath);

/// The sha256 the feature expects of its mesh: the session's (from session.json) when active, else `recordedSha`.
[[nodiscard]] std::string ExpectedMeshSha256(std::string_view idea, std::string_view recordedSha);

/// The number of views (directions x shells) the feature expects: the active session's, from session.json settings, else
/// `recorded` (the recorded run's fixed count).
[[nodiscard]] std::size_t ExpectedViewCount(std::string_view idea, std::size_t recorded);

/// The directions per shell the feature expects: the active session's, else `recorded`.
[[nodiscard]] std::size_t ExpectedDirections(std::string_view idea, std::size_t recorded);

} // namespace nosp::features::dataroot
