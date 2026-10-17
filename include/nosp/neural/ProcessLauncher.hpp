#pragma once
// Non-blocking child-process launcher (online-retraining-trigger, plan Stage 1
// Item 3). Launch returns at once; Poll never waits; the destructor kills a child
// that is still running, so no trainer outlives its owner. Windows uses
// CreateProcessW (never std::system), POSIX uses posix_spawn.

#include <cstdint>
#include <filesystem>
#include <string>
#include <vector>

namespace nosp::neural {

enum class ProcessState : std::uint8_t {
    NotStarted, ///< Launch was never called or failed before a child existed
    Running,    ///< The child has not exited yet
    Exited,     ///< The child exited; ExitCode() holds its code
    Failed      ///< Launch failed or the child's state could not be read
};

/// One child process. Move-only; RAII.
class ProcessLauncher {
public:
    ProcessLauncher() = default;
    ~ProcessLauncher();

    ProcessLauncher(const ProcessLauncher&) = delete;
    ProcessLauncher& operator=(const ProcessLauncher&) = delete;
    ProcessLauncher(ProcessLauncher&& other) noexcept;
    ProcessLauncher& operator=(ProcessLauncher&& other) noexcept;

    /// Start \p exe with \p args. stdout and stderr go to \p logPath (truncated)
    /// when it is non-empty. Returns false (state Failed, LastError set) when the
    /// child could not be created. A launcher that still owns a running child
    /// refuses to launch another.
    bool Launch(const std::filesystem::path& exe, const std::vector<std::string>& args,
                const std::filesystem::path& logPath = {});

    /// Non-blocking state query; reaps the child once it has exited.
    ProcessState Poll() noexcept;

    /// Exit code of an Exited child, -1 otherwise.
    [[nodiscard]] int ExitCode() const noexcept { return exitCode_; }

    /// Kill a running child and reap it. No-op otherwise.
    void Kill() noexcept;

    [[nodiscard]] const std::string& LastError() const noexcept { return lastError_; }

private:
    void Release() noexcept;

    ProcessState state_ = ProcessState::NotStarted;
    int exitCode_ = -1;
    std::string lastError_;
#ifdef _WIN32
    void* process_ = nullptr; ///< HANDLE
#else
    int pid_ = -1;
#endif
};

} // namespace nosp::neural
