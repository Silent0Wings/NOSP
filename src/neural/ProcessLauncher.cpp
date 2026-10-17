#include "nosp/neural/ProcessLauncher.hpp"

#include <utility>

#ifdef _WIN32
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#ifndef NOMINMAX
#define NOMINMAX
#endif
#ifndef NOGDI
#define NOGDI
#endif
#ifndef NOUSER
#define NOUSER
#endif
#include <windows.h>
#else
#include <cerrno>
#include <cstring>
#include <fcntl.h>
#include <signal.h>
#include <spawn.h>
#include <sys/wait.h>
#include <unistd.h>
extern char** environ;
#endif

namespace nosp::neural {
namespace {

#ifdef _WIN32
/// Quote one argument for CreateProcessW's command line (the MSVC CRT parsing
/// rules: backslashes are literal unless they precede a quote).
std::wstring QuoteArg(const std::wstring& arg) {
    if (!arg.empty() && arg.find_first_of(L" \t\"") == std::wstring::npos) return arg;
    std::wstring out = L"\"";
    std::size_t backslashes = 0;
    for (const wchar_t c : arg) {
        if (c == L'\\') {
            ++backslashes;
        } else if (c == L'"') {
            out.append(backslashes * 2 + 1, L'\\');
            out.push_back(L'"');
            backslashes = 0;
        } else {
            out.append(backslashes, L'\\');
            out.push_back(c);
            backslashes = 0;
        }
    }
    out.append(backslashes * 2, L'\\');
    out.push_back(L'"');
    return out;
}

std::string LastWin32Error(const char* what) {
    return std::string(what) + " failed (GetLastError " + std::to_string(GetLastError()) + ")";
}
#endif

} // namespace

ProcessLauncher::~ProcessLauncher() {
    Kill();
    Release();
}

ProcessLauncher::ProcessLauncher(ProcessLauncher&& other) noexcept {
    *this = std::move(other);
}

ProcessLauncher& ProcessLauncher::operator=(ProcessLauncher&& other) noexcept {
    if (this != &other) {
        Kill();
        Release();
        state_ = other.state_;
        exitCode_ = other.exitCode_;
        lastError_ = std::move(other.lastError_);
#ifdef _WIN32
        process_ = std::exchange(other.process_, nullptr);
#else
        pid_ = std::exchange(other.pid_, -1);
#endif
        other.state_ = ProcessState::NotStarted;
        other.exitCode_ = -1;
    }
    return *this;
}

bool ProcessLauncher::Launch(const std::filesystem::path& exe, const std::vector<std::string>& args,
                             const std::filesystem::path& logPath) {
    if (Poll() == ProcessState::Running) {
        lastError_ = "a child is still running";
        return false;
    }
    Release();
    state_ = ProcessState::Failed;
    exitCode_ = -1;
    lastError_.clear();

#ifdef _WIN32
    // CreateProcessW's command-line search does not resolve a relative path with
    // '/' separators ("build/bin/x.exe" -> ERROR_FILE_NOT_FOUND): a path with a
    // directory part is made absolute with native separators; a bare name is
    // left for the PATH search.
    std::filesystem::path resolved = exe;
    if (exe.has_parent_path()) {
        std::error_code aec;
        resolved = std::filesystem::absolute(exe, aec);
        if (aec) resolved = exe;
        resolved.make_preferred();
    }
    std::wstring cmd = QuoteArg(resolved.wstring());
    for (const std::string& a : args) {
        cmd += L' ';
        cmd += QuoteArg(std::filesystem::path(a).wstring());
    }

    SECURITY_ATTRIBUTES sa{};
    sa.nLength = sizeof(sa);
    sa.bInheritHandle = TRUE;
    HANDLE log = INVALID_HANDLE_VALUE;
    if (!logPath.empty()) {
        log = CreateFileW(logPath.c_str(), GENERIC_WRITE, FILE_SHARE_READ | FILE_SHARE_WRITE, &sa,
                          CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, nullptr);
        if (log == INVALID_HANDLE_VALUE) {
            lastError_ = LastWin32Error("CreateFileW(log)");
            return false;
        }
    }
    STARTUPINFOW si{};
    si.cb = sizeof(si);
    if (log != INVALID_HANDLE_VALUE) {
        si.dwFlags = STARTF_USESTDHANDLES;
        si.hStdInput = GetStdHandle(STD_INPUT_HANDLE);
        si.hStdOutput = log;
        si.hStdError = log;
    }
    PROCESS_INFORMATION pi{};
    const BOOL ok = CreateProcessW(nullptr, cmd.data(), nullptr, nullptr,
                                   log != INVALID_HANDLE_VALUE ? TRUE : FALSE, CREATE_NO_WINDOW, nullptr,
                                   nullptr, &si, &pi);
    if (log != INVALID_HANDLE_VALUE) CloseHandle(log);
    if (!ok) {
        lastError_ = LastWin32Error("CreateProcessW");
        return false;
    }
    CloseHandle(pi.hThread);
    process_ = pi.hProcess;
#else
    posix_spawn_file_actions_t actions;
    posix_spawn_file_actions_init(&actions);
    if (!logPath.empty()) {
        posix_spawn_file_actions_addopen(&actions, 1, logPath.c_str(), O_WRONLY | O_CREAT | O_TRUNC, 0644);
        posix_spawn_file_actions_adddup2(&actions, 1, 2);
    }
    std::vector<std::string> owned;
    owned.reserve(args.size() + 1);
    owned.push_back(exe.string());
    owned.insert(owned.end(), args.begin(), args.end());
    std::vector<char*> argv;
    argv.reserve(owned.size() + 1);
    for (std::string& s : owned) argv.push_back(s.data());
    argv.push_back(nullptr);
    pid_t pid = -1;
    const int rc = posix_spawn(&pid, owned[0].c_str(), &actions, nullptr, argv.data(), environ);
    posix_spawn_file_actions_destroy(&actions);
    if (rc != 0) {
        lastError_ = std::string("posix_spawn failed: ") + std::strerror(rc);
        return false;
    }
    pid_ = static_cast<int>(pid);
#endif
    state_ = ProcessState::Running;
    return true;
}

ProcessState ProcessLauncher::Poll() noexcept {
    if (state_ != ProcessState::Running) return state_;
#ifdef _WIN32
    const DWORD wait = WaitForSingleObject(static_cast<HANDLE>(process_), 0);
    if (wait == WAIT_TIMEOUT) return state_;
    DWORD code = 0;
    if (wait == WAIT_OBJECT_0 && GetExitCodeProcess(static_cast<HANDLE>(process_), &code)) {
        exitCode_ = static_cast<int>(code);
        state_ = ProcessState::Exited;
    } else {
        state_ = ProcessState::Failed;
    }
    Release();
#else
    int status = 0;
    const pid_t r = waitpid(static_cast<pid_t>(pid_), &status, WNOHANG);
    if (r == 0) return state_;
    if (r == static_cast<pid_t>(pid_) && WIFEXITED(status)) {
        exitCode_ = WEXITSTATUS(status);
        state_ = ProcessState::Exited;
    } else {
        state_ = ProcessState::Failed;
    }
    pid_ = -1;
#endif
    return state_;
}

void ProcessLauncher::Kill() noexcept {
    if (Poll() != ProcessState::Running) return;
#ifdef _WIN32
    TerminateProcess(static_cast<HANDLE>(process_), 1);
    WaitForSingleObject(static_cast<HANDLE>(process_), INFINITE);
#else
    kill(static_cast<pid_t>(pid_), SIGKILL);
    int status = 0;
    waitpid(static_cast<pid_t>(pid_), &status, 0);
    pid_ = -1;
#endif
    state_ = ProcessState::Failed;
    lastError_ = "killed";
    Release();
}

void ProcessLauncher::Release() noexcept {
#ifdef _WIN32
    if (process_) {
        CloseHandle(static_cast<HANDLE>(process_));
        process_ = nullptr;
    }
#endif
}

} // namespace nosp::neural
