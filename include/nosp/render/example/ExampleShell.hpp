#pragma once

// ExampleShell -- the common CLI, window lifecycle, smoke/verify dispatch and
// snapshot export every example shares.
//
// CLI CONTRACT (frozen: CTest and the dashboard depend on it)
// ----------------------------------------------------------
//   --smoke N        run N frames, one step each, tear everything down, then
//                    print "SMOKE OK" on its own line and exit 0. The teardown
//                    happens before the marker, so a crash while unloading a
//                    Model/Mesh fails the gate instead of passing it.
//   --verify         headless (NO window): walk every step of level 0, evaluate
//                    every invariant at every step, print the result table, then
//                    print "VERIFY OK" and exit 0. On any red invariant print the
//                    invariant name, the step index and the offending value, and
//                    exit 1.
//   --delay-ms N     auto-advance delay, 0..10000 (out of range -> exit 3)
//   --step-level N   step granularity (unknown level -> exit 3)
//   --start-step N   first step shown (past the end -> exit 3)
//   --seed N         model seed
//   --snapshot-dir D directory for `S` snapshots, and for the snapshot written at
//                    the end of `--smoke N` (JSON always; PNG only with a window)
//   --mesh NAME|PATH bunny by default; an explicit OBJ path or a catalog name
//
//   Any other flag, or a value that does not parse, exits 3 with a message
//   naming the offending flag and value.
//   A missing/unloadable/empty mesh exits 2, prints an error and NEVER opens a
//   window and NEVER substitutes synthetic geometry.
//
// The shell owns the InvariantRegistry and the NarrationSink so every example
// gets the same panels and the same headless checks; the example only supplies
// the model and its view.

#include "nosp/render/MeshAsset.hpp"
#include "nosp/render/example/StepModel.hpp"
#include "nosp/render/example/StepPlayer.hpp"

#include <cstddef>
#include <cstdint>
#include <ostream>
#include <string>
#include <string_view>

namespace nosp::render::example {

/// Optional configuration channel between the shell and the example's model.
///
/// The shell parses `--mesh` and `--seed` and resolves the mesh BEFORE any window
/// exists; a model that needs real geometry implements this and receives it.
/// Examples that do not need the mesh can pass nullptr and the shell still
/// resolves and validates it (so the no-synthetic-fallback rule holds for every
/// example, whether or not it uses the mesh).
class IExampleHost {
public:
    virtual ~IExampleHost() = default;

    /// Called exactly once with the resolved mesh, before any window is created
    /// and before the first step. Return false to reject it: the shell then
    /// reports the failure and exits 2 without opening a window.
    virtual bool SetMesh(nosp::render::MeshData&& mesh, std::string_view resolvedPath) = 0;

    /// Called exactly once with the validated `--seed`.
    virtual void SetSeed(std::uint64_t seed) { (void)seed; }
};

struct ExampleShellConfig {
    const char* title = "NOSP Example";
    /// Short id used in snapshot file names and in error messages, e.g.
    /// "selftest". Must not contain a path separator.
    const char* exampleId = "example";
    int width = 1280;
    int height = 720;
    /// False by default, so the example starts delay-stepping immediately and the
    /// auto-advance is the first thing a reader sees; `SPACE` pauses it.
    bool startPaused = false;
};

class ExampleShell {
public:
    /// Process exit codes (CLI contract).
    static constexpr int kExitOk = 0;
    static constexpr int kExitVerifyFailed = 1;
    static constexpr int kExitMeshUnavailable = 2;
    static constexpr int kExitBadCli = 3;

    struct Options {
        int smokeSteps = -1; ///< -1 when `--smoke` was not given
        bool verify = false;
        bool verifyAllLevels = false; ///< `--verify-all-levels`: walk every level, not just `level`
        bool help = false;
        double delayMs = StepPlayer::kDefaultDelayMs;
        std::uint32_t level = 0;
        std::size_t startStep = 0;
        std::uint64_t seed = 0;
        std::string snapshotDir;
        std::string mesh; ///< empty = the canonical bunny
        int windowWidth = 0;  ///< `--window WxH`; 0 = the example's configured size
        int windowHeight = 0;
    };

    static int Run(int argc, char** argv, IStepModel& model, IStepView& view);

    static int Run(int argc, char** argv, IStepModel& model, IStepView& view,
                   const ExampleShellConfig& config, IExampleHost* host = nullptr);

    /// As `Run`, but all diagnostics go to `out` / `err`, so a test can pin the
    /// `--verify` table and its failure text without capturing the process
    /// streams.
    static int RunWithStreams(int argc, char** argv, IStepModel& model, IStepView& view,
                              const ExampleShellConfig& config, IExampleHost* host,
                              std::ostream& out, std::ostream& err);

    /// Parse the common flags only. Returns `kExitOk`, or `kExitBadCli` with
    /// `error` naming the offending flag and value. Exposed so the CLI contract
    /// can be pinned without a window.
    static int ParseArgs(int argc, char** argv, Options& out, std::string& error);

    /// Resolve then load the requested mesh. An empty `spec` is the canonical
    /// bunny via `MeshAsset::LoadBunnyMesh()`; otherwise `spec` is used as a path
    /// (absolute, relative to the working directory, repository-relative) or as a
    /// bare catalog name under `external/3d/`. `ok == false` means "no usable
    /// geometry"; the caller must not substitute anything.
    [[nodiscard]] static nosp::render::MeshLoadResult LoadRequestedMesh(const std::string& spec);

    /// One line per flag, for `--help`.
    static void PrintUsage(const ExampleShellConfig& config, std::ostream& out);
};

} // namespace nosp::render::example
