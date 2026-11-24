// Two small operating-system helpers of the interactive mode, kept apart from the raylib code (windows.h and raylib
// clash on names): the native "Open OBJ file" dialog, and the session runner as a hidden child process.
#pragma once

#include <memory>
#include <string>

namespace nosp::ui {

/// The native Open dialog filtered to *.obj and *.obj.txt. Blocks until closed; the chosen file as UTF-8, empty when
/// the user cancels (or on a platform without the dialog).
[[nodiscard]] std::string ChooseObjFileDialog();

/// The native folder picker (IFileOpenDialog, FOS_PICKFOLDERS), opening in Documents, titled `title`. Blocks until closed;
/// the chosen folder as UTF-8, empty when the user cancels (or on a platform without it).
[[nodiscard]] std::string ChooseFolderDialog(const std::string& title);

/// A child process with no console window, in its own process group, whose whole process tree dies with Kill() (a job object).
class ChildProcess {
public:
    ChildProcess();
    ~ChildProcess(); ///< kills what is still running
    ChildProcess(const ChildProcess&) = delete;
    ChildProcess& operator=(const ChildProcess&) = delete;

    /// Starts `exe` with `arguments` (the command line after the program), working directory `workDir`, stdout and
    /// stderr into `outputFile`. False with `error` when it cannot start.
    [[nodiscard]] bool Start(const std::string& exe, const std::string& arguments, const std::string& workDir,
                             const std::string& outputFile, std::string& error);
    /// True while the process runs; false once it exited (its code is then in ExitCode()).
    [[nodiscard]] bool Running();
    [[nodiscard]] long ExitCode() const noexcept;
    [[nodiscard]] unsigned long Pid() const noexcept; ///< 0 before Start
    /// Asks the process to stop on its own: a CTRL_BREAK_EVENT to its process group (the runner turns it into status
    /// cancelled and ends its child tools). False when it could not be sent. Check Running() for the exit.
    bool RequestStop();
    /// Terminates the process and everything it started.
    void Kill();
    /// Starts `exe` with `arguments` in a new, visible console window (the training-dependencies installer): no output
    /// file, and it keeps running when this object or the app goes away (its job does not kill on close; Kill() still ends
    /// the whole tree). False with `error` when it cannot start.
    [[nodiscard]] bool StartConsole(const std::string& exe, const std::string& arguments, const std::string& workDir,
                                    std::string& error);

private:
    struct Impl;
    std::unique_ptr<Impl> impl_;
};

/// The NVIDIA driver as nvidia-smi reports it (`version` "560.94", `gpu` the first GPU's name). False with `error` when
/// there is no nvidia-smi or it gives no answer within 10 s (no NVIDIA GPU or driver).
[[nodiscard]] bool QueryNvidiaDriver(std::string& version, std::string& gpu, std::string& error);

/// This process's private memory and its video memory on the GPU (DXGI's per-process local usage), in MB; -1 for a value
/// that cannot be read. False when neither can. For the main-menu smoke cycles' leak check.
bool QueryProcessMemory(double& privateMb, double& gpuLocalMb);

/// Starts this exe again (no arguments, the same working directory), detached. False with `error` when it cannot.
[[nodiscard]] bool RelaunchSelf(std::string& error);

} // namespace nosp::ui
