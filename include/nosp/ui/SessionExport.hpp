// "Export model" of a finished interactive session (todo app-session-export-model): copies the session's trained result
// into a folder the user picked, with an export.json that says what it is. Plain std:: code (no raylib, no windows.h), so
// the GUI calls it on a worker thread and a test can call it without a window.
//
// What is copied: the files the runner lists in session.json "files" (what the app itself checks before it opens the
// session: the .onnx networks, or the learned tables, picks and network files of an idea that has no ONNX network),
// plus the session's mesh.obj (the runtime checks it against the session's hash) and a copy of session.json.
// Nothing else is written: one new folder <picked>/NOSP_<idea>_<session name>/ (a "_2", "_3", ... suffix when that
// name is taken), never inside the session; the session's files are only read.
#pragma once

#include <cstdint>
#include <string>
#include <vector>

namespace nosp::ui {

/// One file of an export: its path relative to the session (and to the export folder), what it is, and once copied its
/// size and the SHA-256 of the copy.
struct ExportFile {
    std::string path;          ///< relative, forward slashes
    std::string role;          ///< "onnx network", "network (NOSP format)", "learned data", "mesh", "session record"
    std::uintmax_t bytes = 0;
    std::string sha256;
};

/// What an export of a session would copy, read from its session.json. `error` is set (and nothing may be copied) when
/// the session is not finished, lists a file that is missing or escapes the folder, or cannot be read.
struct ExportPlan {
    std::string idea;
    std::string folderName;    ///< the session folder's name ("20261124-013638_145_dragon_res1")
    std::vector<ExportFile> files;
    bool onnx = false;         ///< at least one .onnx network is in the export
    std::string kind;          ///< "onnx", "network in NOSP's own format", "learned tables and data"
    std::string note;          ///< one plain sentence for the screen and export.json when the result is not an ONNX network
    std::string error;
};

/// The export of `sessionRoot` (a session folder holding session.json). Reads only.
[[nodiscard]] ExportPlan PlanSessionExport(const std::string& sessionRoot);

/// "NOSP_<idea>_<session name>": the session name is the folder name without its "_<idea>" part
/// ("20261124-013638_145_dragon_res1" -> "NOSP_145_20261124-013638_dragon_res1"); characters a folder name cannot hold
/// become '_'.
[[nodiscard]] std::string ExportFolderName(const std::string& idea, const std::string& sessionFolderName);

struct ExportResult {
    bool ok = false;
    std::string folder;        ///< the export folder that was written (absolute)
    std::size_t fileCount = 0; ///< copied files, export.json not counted
    std::uintmax_t bytes = 0;
    bool onnx = false;
    std::string message;       ///< one plain line for the screen: "Exported 4 files (52 KB) to ..." or the error
};

/// Copies the plan's files of `sessionRoot` into a new folder under `pickedFolder` (which must exist) and writes
/// export.json there (`ideaName` is the idea's title in the app; NospVersion() goes in too). A picked folder inside the
/// sessions root is refused. On any failure the new folder is removed again and `message` says why; the session is
/// never written.
[[nodiscard]] ExportResult ExportSession(const std::string& sessionRoot, const std::string& ideaName, const std::string& pickedFolder);

/// NOSP's version as built (tools/package/package_manifest.json's product version, read by CMake), "unknown" without it.
[[nodiscard]] const char* NospVersion() noexcept;

} // namespace nosp::ui
