#pragma once

// nosp_svm_surface mode registry (plan_svm_curved_occlusion_split.md Stage 2).
//
// SvmSurfaceMain.cpp is a thin dispatcher: `nosp_svm_surface <mode> [args...]`.
// Each mode lives in its own file src/tools/svm_surface/Mode<Name>.cpp and
// registers itself with one line at namespace scope:
//
//     NOSP_SVM_SURFACE_MODE(query, "U2 surface-pruned query counts (G-Q)", RunQuery);
//
// where `int RunQuery(int argc, char** argv)` receives the arguments AFTER the
// mode name (argv[0] is the mode name). Every Mode*.cpp in this directory is
// globbed into the target, so a mode that has not landed yet simply does not
// appear in `--help`; nothing has to be stubbed.
//
// Ownership: labels / audit / eval = U1; query = U2; occluders = U3;
// envelope = U4. Extra library sources a mode needs: add them with
// `target_sources(nosp_svm_surface PRIVATE ...)` in the owning agent's own
// CMake block, BELOW the U1 block that creates the target.
//
// Exit codes follow the playground convention: 0 PASS / ok, 4 gate FAIL,
// 3 incomplete, 1 error, 2 bad usage or missing input.

#include <cstddef>
#include <span>

namespace nosp::tools::svm_surface {

using ModeFn = int (*)(int argc, char** argv);

struct ModeEntry {
    const char* name;
    const char* help;
    ModeFn fn;
};

/// Static-initialisation registrar; use the macro below.
struct ModeRegistrar {
    ModeRegistrar(const char* name, const char* help, ModeFn fn) noexcept;
};

/// All registered modes, sorted by name (stable across link orders).
[[nodiscard]] std::span<const ModeEntry> RegisteredModes() noexcept;

inline constexpr int kExitOk = 0;
inline constexpr int kExitError = 1;
inline constexpr int kExitUsage = 2;
inline constexpr int kExitIncomplete = 3;
inline constexpr int kExitGateFail = 4;

} // namespace nosp::tools::svm_surface

#define NOSP_SVM_SURFACE_MODE(modeName, helpText, fnName)                              \
    static const ::nosp::tools::svm_surface::ModeRegistrar                              \
        g_nospSvmSurfaceMode_##modeName{ #modeName, helpText, &fnName }
