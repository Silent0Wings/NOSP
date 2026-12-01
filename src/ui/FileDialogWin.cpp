// The native Open dialog (comdlg32), the folder picker (IFileOpenDialog) and the hidden child process of the interactive mode; see nosp/ui/SessionProcess.hpp.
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
#include <shlobj.h>
#include <shobjidl.h>
#include <knownfolders.h>
#include <dxgi1_4.h>
#include <psapi.h>
#endif

#include <algorithm>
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
    static const wchar_t kFilter[] = L"OBJ meshes (*.obj;*.obj.txt)\0*.obj;*.obj.txt\0Splat scenes for ideas 220, 232, 238 and 231 (*.ksplat)\0*.ksplat\0All files\0*.*\0";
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

std::string ChooseFolderDialog(const std::string& title) {
    // The Vista-style folder picker (IFileOpenDialog with FOS_PICKFOLDERS), opening in Documents.
    const HRESULT init = CoInitializeEx(nullptr, COINIT_APARTMENTTHREADED | COINIT_DISABLE_OLE1DDE);
    std::string chosen;
    IFileOpenDialog* dialog = nullptr;
    if (SUCCEEDED(CoCreateInstance(CLSID_FileOpenDialog, nullptr, CLSCTX_INPROC_SERVER, IID_PPV_ARGS(&dialog)))) {
        DWORD flags = 0;
        dialog->GetOptions(&flags);
        dialog->SetOptions(flags | FOS_PICKFOLDERS | FOS_FORCEFILESYSTEM | FOS_PATHMUSTEXIST | FOS_NOCHANGEDIR);
        const std::wstring wideTitle = Widen(title);
        if (!wideTitle.empty()) dialog->SetTitle(wideTitle.c_str());
        IShellItem* documents = nullptr;
        if (SUCCEEDED(SHGetKnownFolderItem(FOLDERID_Documents, KF_FLAG_DEFAULT, nullptr, IID_PPV_ARGS(&documents)))) {
            dialog->SetFolder(documents);
            documents->Release();
        }
        if (SUCCEEDED(dialog->Show(GetActiveWindow()))) {
            IShellItem* item = nullptr;
            if (SUCCEEDED(dialog->GetResult(&item))) {
                PWSTR path = nullptr;
                if (SUCCEEDED(item->GetDisplayName(SIGDN_FILESYSPATH, &path)) && path != nullptr) {
                    chosen = Narrow(path);
                    CoTaskMemFree(path);
                }
                item->Release();
            }
        }
        dialog->Release();
    }
    if (SUCCEEDED(init)) CoUninitialize();
    return chosen;
}

struct ChildProcess::Impl {
    HANDLE job = nullptr;
    HANDLE process = nullptr;
    DWORD exitCode = 0;
    DWORD pid = 0;
    bool started = false;
    bool exited = false;
    bool detached = false; ///< StartConsole: left running when the object goes away
};

ChildProcess::ChildProcess() : impl_(std::make_unique<Impl>()) {}

ChildProcess::~ChildProcess() {
    if (!impl_->detached) Kill();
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

unsigned long ChildProcess::Pid() const noexcept { return static_cast<unsigned long>(impl_->pid); }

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

bool ChildProcess::StartConsole(const std::string& exe, const std::string& arguments, const std::string& workDir,
                                std::string& error) {
    STARTUPINFOW si{};
    si.cb = sizeof(si);
    std::wstring cmd = L"\"" + Widen(exe) + L"\" " + Widen(arguments);
    std::vector<wchar_t> cmdBuf(cmd.begin(), cmd.end());
    cmdBuf.push_back(L'\0');
    PROCESS_INFORMATION pi{};
    const std::wstring dir = Widen(workDir);
    // Suspended first, then into a job WITHOUT kill-on-close: the console outlives the app, yet Kill() (Main menu > Stop the
    // install) can end the whole tree (cmd, PowerShell, pip), not only cmd.
    const BOOL ok = CreateProcessW(nullptr, cmdBuf.data(), nullptr, nullptr, FALSE, CREATE_NEW_CONSOLE | CREATE_SUSPENDED, nullptr,
                                   dir.empty() ? nullptr : dir.c_str(), &si, &pi);
    if (!ok) {
        error = "cannot start " + exe + " (error " + std::to_string(GetLastError()) + ")";
        return false;
    }
    impl_->job = CreateJobObjectW(nullptr, nullptr);
    if (impl_->job != nullptr && !AssignProcessToJobObject(impl_->job, pi.hProcess)) {
        CloseHandle(impl_->job);
        impl_->job = nullptr; // Kill() then ends cmd only
    }
    ResumeThread(pi.hThread);
    CloseHandle(pi.hThread);
    impl_->process = pi.hProcess;
    impl_->pid = pi.dwProcessId;
    impl_->started = true;
    impl_->detached = true;
    return true;
}

bool QueryNvidiaDriver(std::string& version, std::string& gpu, std::string& error) {
    version.clear();
    gpu.clear();
    wchar_t sysDir[MAX_PATH]{};
    const UINT n = GetSystemDirectoryW(sysDir, MAX_PATH);
    std::vector<std::wstring> candidates;
    if (n > 0 && n < MAX_PATH) candidates.push_back(std::wstring(sysDir) + L"\\nvidia-smi.exe");
    candidates.push_back(L"C:\\Program Files\\NVIDIA Corporation\\NVSMI\\nvidia-smi.exe");
    std::wstring smi;
    for (const std::wstring& c : candidates) {
        if (GetFileAttributesW(c.c_str()) != INVALID_FILE_ATTRIBUTES) {
            smi = c;
            break;
        }
    }
    if (smi.empty()) {
        error = "nvidia-smi was not found: no NVIDIA GPU or driver";
        return false;
    }
    SECURITY_ATTRIBUTES sa{ sizeof(sa), nullptr, TRUE };
    HANDLE readEnd = nullptr, writeEnd = nullptr;
    if (!CreatePipe(&readEnd, &writeEnd, &sa, 0)) {
        error = "cannot run nvidia-smi (pipe)";
        return false;
    }
    SetHandleInformation(readEnd, HANDLE_FLAG_INHERIT, 0);
    STARTUPINFOW si{};
    si.cb = sizeof(si);
    si.dwFlags = STARTF_USESTDHANDLES;
    si.hStdInput = INVALID_HANDLE_VALUE;
    si.hStdOutput = writeEnd;
    si.hStdError = writeEnd;
    std::wstring cmd = L"\"" + smi + L"\" --query-gpu=driver_version,name --format=csv,noheader";
    std::vector<wchar_t> cmdBuf(cmd.begin(), cmd.end());
    cmdBuf.push_back(L'\0');
    PROCESS_INFORMATION pi{};
    const BOOL ok = CreateProcessW(nullptr, cmdBuf.data(), nullptr, nullptr, TRUE, CREATE_NO_WINDOW, nullptr, nullptr, &si, &pi);
    CloseHandle(writeEnd);
    if (!ok) {
        CloseHandle(readEnd);
        error = "cannot run nvidia-smi (error " + std::to_string(GetLastError()) + ")";
        return false;
    }
    CloseHandle(pi.hThread);
    std::string out;
    char buf[512];
    const ULONGLONG deadline = GetTickCount64() + 10000;
    for (;;) {
        DWORD avail = 0;
        if (!PeekNamedPipe(readEnd, nullptr, 0, nullptr, &avail, nullptr)) break; // the writer closed: all read
        if (avail > 0) {
            DWORD got = 0;
            if (!ReadFile(readEnd, buf, sizeof(buf), &got, nullptr) || got == 0) break;
            out.append(buf, got);
            continue;
        }
        if (GetTickCount64() > deadline) {
            TerminateProcess(pi.hProcess, 1);
            CloseHandle(pi.hProcess);
            CloseHandle(readEnd);
            error = "nvidia-smi gave no answer within 10 s";
            return false;
        }
        Sleep(20);
    }
    WaitForSingleObject(pi.hProcess, 2000);
    DWORD code = 1;
    GetExitCodeProcess(pi.hProcess, &code);
    CloseHandle(pi.hProcess);
    CloseHandle(readEnd);
    const std::string line = out.substr(0, out.find_first_of("\r\n"));
    const std::size_t comma = line.find(',');
    if (code != 0 || comma == std::string::npos) {
        error = "nvidia-smi found no NVIDIA GPU" + (line.empty() ? std::string() : ": " + line);
        return false;
    }
    const auto trim = [](std::string s) {
        while (!s.empty() && (s.front() == ' ' || s.front() == '\t')) s.erase(s.begin());
        while (!s.empty() && (s.back() == ' ' || s.back() == '\t')) s.pop_back();
        return s;
    };
    version = trim(line.substr(0, comma));
    gpu = trim(line.substr(comma + 1));
    return !version.empty();
}

bool QueryProcessMemory(double& privateMb, double& gpuLocalMb) {
    privateMb = -1.0;
    gpuLocalMb = -1.0;
    PROCESS_MEMORY_COUNTERS_EX pmc{};
    pmc.cb = sizeof(pmc);
    if (K32GetProcessMemoryInfo(GetCurrentProcess(), reinterpret_cast<PROCESS_MEMORY_COUNTERS*>(&pmc), sizeof(pmc))) {
        privateMb = static_cast<double>(pmc.PrivateUsage) / (1024.0 * 1024.0);
    }
    // This process's video memory (all APIs, GL included): DXGI 1.4 QueryVideoMemoryInfo, local segment, the largest over the
    // adapters (the GPU the window draws on). dxgi.dll is loaded here: the app does not link it.
    static HMODULE dxgi = LoadLibraryW(L"dxgi.dll");
    using CreateFactoryFn = HRESULT(WINAPI*)(REFIID, void**);
    const auto create = dxgi != nullptr ? reinterpret_cast<CreateFactoryFn>(reinterpret_cast<void*>(GetProcAddress(dxgi, "CreateDXGIFactory1")))
                                        : nullptr;
    if (create == nullptr) return privateMb >= 0.0;
    IDXGIFactory1* factory = nullptr;
    if (FAILED(create(__uuidof(IDXGIFactory1), reinterpret_cast<void**>(&factory))) || factory == nullptr) return privateMb >= 0.0;
    double best = -1.0;
    IDXGIAdapter1* adapter = nullptr;
    for (UINT i = 0; factory->EnumAdapters1(i, &adapter) != DXGI_ERROR_NOT_FOUND; ++i) {
        IDXGIAdapter3* a3 = nullptr;
        if (SUCCEEDED(adapter->QueryInterface(__uuidof(IDXGIAdapter3), reinterpret_cast<void**>(&a3))) && a3 != nullptr) {
            DXGI_QUERY_VIDEO_MEMORY_INFO info{};
            if (SUCCEEDED(a3->QueryVideoMemoryInfo(0, DXGI_MEMORY_SEGMENT_GROUP_LOCAL, &info))) {
                best = std::max(best, static_cast<double>(info.CurrentUsage) / (1024.0 * 1024.0));
            }
            a3->Release();
        }
        adapter->Release();
    }
    factory->Release();
    gpuLocalMb = best;
    return privateMb >= 0.0;
}

bool RelaunchSelf(std::string& error) {
    std::wstring exe(32768, L'\0');
    const DWORD n = GetModuleFileNameW(nullptr, exe.data(), static_cast<DWORD>(exe.size()));
    if (n == 0 || n >= exe.size()) {
        error = "cannot read this program's path";
        return false;
    }
    exe.resize(n);
    std::wstring cmd = L"\"" + exe + L"\"";
    std::vector<wchar_t> cmdBuf(cmd.begin(), cmd.end());
    cmdBuf.push_back(L'\0');
    STARTUPINFOW si{};
    si.cb = sizeof(si);
    PROCESS_INFORMATION pi{};
    if (!CreateProcessW(exe.c_str(), cmdBuf.data(), nullptr, nullptr, FALSE, DETACHED_PROCESS, nullptr, nullptr, &si, &pi)) {
        error = "cannot start NOSP again (error " + std::to_string(GetLastError()) + ")";
        return false;
    }
    CloseHandle(pi.hThread);
    CloseHandle(pi.hProcess);
    return true;
}

#else // not Windows: the dialog and the runner are not offered

std::string ChooseObjFileDialog() { return {}; }

std::string ChooseFolderDialog(const std::string&) { return {}; }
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
unsigned long ChildProcess::Pid() const noexcept { return 0; }
void ChildProcess::Kill() {}
bool ChildProcess::StartConsole(const std::string&, const std::string&, const std::string&, std::string& error) {
    error = "the installer is started on Windows only";
    return false;
}
bool QueryNvidiaDriver(std::string& version, std::string& gpu, std::string& error) {
    version.clear();
    gpu.clear();
    error = "the driver check runs on Windows only";
    return false;
}
bool RelaunchSelf(std::string& error) {
    error = "restart NOSP by hand";
    return false;
}
bool QueryProcessMemory(double& privateMb, double& gpuLocalMb) {
    privateMb = -1.0;
    gpuLocalMb = -1.0;
    return false;
}

#endif

} // namespace nosp::ui
