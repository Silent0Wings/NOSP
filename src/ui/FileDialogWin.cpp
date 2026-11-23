// The native Open dialog (comdlg32) and the hidden child process of the interactive mode; see nosp/ui/SessionProcess.hpp.
#include "nosp/ui/SessionProcess.hpp"

#ifdef _WIN32
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#include <commdlg.h>
#endif

#include <vector>

namespace nosp::ui {

#ifdef _WIN32

namespace {

std::wstring Widen(const std::string& s) {
    if (s.empty()) return {};
    const int n = MultiByteToWideChar(CP_UTF8, 0, s.data(), static_cast<int>(s.size()), nullptr, 0);
    std::wstring w(static_cast<std::size_t>(n), L'\0');
    MultiByteToWideChar(CP_UTF8, 0, s.data(), static_cast<int>(s.size()), w.data(), n);
    return w;
}

std::string Narrow(const std::wstring& w) {
    if (w.empty()) return {};
    const int n = WideCharToMultiByte(CP_UTF8, 0, w.data(), static_cast<int>(w.size()), nullptr, 0, nullptr, nullptr);
    std::string s(static_cast<std::size_t>(n), '\0');
    WideCharToMultiByte(CP_UTF8, 0, w.data(), static_cast<int>(w.size()), s.data(), n, nullptr, nullptr);
    return s;
}

} // namespace

std::string ChooseObjFileDialog() {
    std::vector<wchar_t> file(32768, L'\0');
    // Filter pairs end with a double NUL.
    static const wchar_t kFilter[] = L"OBJ meshes (*.obj;*.obj.txt)\0*.obj;*.obj.txt\0All files\0*.*\0";
    OPENFILENAMEW ofn{};
    ofn.lStructSize = sizeof(ofn);
    ofn.hwndOwner = GetActiveWindow();
    ofn.lpstrFilter = kFilter;
    ofn.nFilterIndex = 1;
    ofn.lpstrFile = file.data();
    ofn.nMaxFile = static_cast<DWORD>(file.size());
    ofn.lpstrTitle = L"Choose an OBJ mesh";
    ofn.Flags = OFN_FILEMUSTEXIST | OFN_PATHMUSTEXIST | OFN_NOCHANGEDIR | OFN_HIDEREADONLY;
    if (!GetOpenFileNameW(&ofn)) return {};
    return Narrow(file.data());
}

struct ChildProcess::Impl {
    HANDLE job = nullptr;
    HANDLE process = nullptr;
    DWORD exitCode = 0;
    DWORD pid = 0;
    bool started = false;
    bool exited = false;
};

ChildProcess::ChildProcess() : impl_(std::make_unique<Impl>()) {}

ChildProcess::~ChildProcess() {
    Kill();
    if (impl_->process != nullptr) CloseHandle(impl_->process);
    if (impl_->job != nullptr) CloseHandle(impl_->job);
}

bool ChildProcess::Start(const std::string& exe, const std::string& arguments, const std::string& workDir,
                         const std::string& outputFile, std::string& error) {
    SECURITY_ATTRIBUTES sa{ sizeof(sa), nullptr, TRUE }; // inheritable, for the output file
    HANDLE out = CreateFileW(Widen(outputFile).c_str(), GENERIC_WRITE, FILE_SHARE_READ | FILE_SHARE_WRITE, &sa, CREATE_ALWAYS,
                             FILE_ATTRIBUTE_NORMAL, nullptr);
    if (out == INVALID_HANDLE_VALUE) {
        error = "cannot create " + outputFile;
        return false;
    }
    STARTUPINFOW si{};
    si.cb = sizeof(si);
    si.dwFlags = STARTF_USESTDHANDLES;
    si.hStdInput = INVALID_HANDLE_VALUE;
    si.hStdOutput = out;
    si.hStdError = out;
    std::wstring cmd = L"\"" + Widen(exe) + L"\" " + Widen(arguments);
    std::vector<wchar_t> cmdBuf(cmd.begin(), cmd.end());
    cmdBuf.push_back(L'\0');
    PROCESS_INFORMATION pi{};
    // Suspended first: the job must hold the process before it can start children that would escape it.
    const BOOL ok = CreateProcessW(nullptr, cmdBuf.data(), nullptr, nullptr, TRUE, CREATE_NO_WINDOW | CREATE_SUSPENDED | CREATE_NEW_PROCESS_GROUP, nullptr,
                                   Widen(workDir).c_str(), &si, &pi);
    CloseHandle(out);
    if (!ok) {
        error = "cannot start " + exe + " (error " + std::to_string(GetLastError()) + ")";
        return false;
    }
    impl_->job = CreateJobObjectW(nullptr, nullptr);
    if (impl_->job != nullptr) {
        JOBOBJECT_EXTENDED_LIMIT_INFORMATION info{};
        info.BasicLimitInformation.LimitFlags = JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE;
        SetInformationJobObject(impl_->job, JobObjectExtendedLimitInformation, &info, sizeof(info));
        AssignProcessToJobObject(impl_->job, pi.hProcess);
    }
    ResumeThread(pi.hThread);
    CloseHandle(pi.hThread);
    impl_->process = pi.hProcess;
    impl_->pid = pi.dwProcessId;
    impl_->started = true;
    return true;
}

bool ChildProcess::Running() {
    if (!impl_->started || impl_->exited) return false;
    if (WaitForSingleObject(impl_->process, 0) == WAIT_TIMEOUT) return true;
    GetExitCodeProcess(impl_->process, &impl_->exitCode);
    impl_->exited = true;
    return false;
}

long ChildProcess::ExitCode() const noexcept { return static_cast<long>(impl_->exitCode); }

bool ChildProcess::RequestStop() {
    if (!Running()) return false;
    // A console control event reaches only processes on the caller's console: the child has a hidden console of its own,
    // so this process leaves its console (if any), attaches to the child's for the call, and goes back.
    const bool hadConsole = GetConsoleWindow() != nullptr || GetConsoleCP() != 0;
    FreeConsole();
    bool sent = false;
    if (AttachConsole(impl_->pid)) {
        SetConsoleCtrlHandler(nullptr, TRUE); // this process ignores the event it is about to send
        sent = GenerateConsoleCtrlEvent(CTRL_BREAK_EVENT, impl_->pid) != 0;
        FreeConsole();
        SetConsoleCtrlHandler(nullptr, FALSE);
    }
    if (hadConsole) AttachConsole(ATTACH_PARENT_PROCESS);
    return sent;
}

void ChildProcess::Kill() {
    if (!impl_->started || impl_->exited) return;
    if (impl_->job != nullptr) TerminateJobObject(impl_->job, 1);
    else TerminateProcess(impl_->process, 1);
    WaitForSingleObject(impl_->process, 5000);
    GetExitCodeProcess(impl_->process, &impl_->exitCode);
    impl_->exited = true;
}

#else // not Windows: the dialog and the runner are not offered

std::string ChooseObjFileDialog() { return {}; }
struct ChildProcess::Impl {};
ChildProcess::ChildProcess() : impl_(std::make_unique<Impl>()) {}
ChildProcess::~ChildProcess() = default;
bool ChildProcess::Start(const std::string&, const std::string&, const std::string&, const std::string&, std::string& error) {
    error = "the session runner is started on Windows only";
    return false;
}
bool ChildProcess::Running() { return false; }
bool ChildProcess::RequestStop() { return false; }
long ChildProcess::ExitCode() const noexcept { return 0; }
void ChildProcess::Kill() {}

#endif

} // namespace nosp::ui
