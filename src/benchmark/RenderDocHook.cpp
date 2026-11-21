#include "nosp/benchmark/RenderDocHook.hpp"

#include <cstdint>
#include <cstdio>

#ifdef _WIN32
#define WIN32_LEAN_AND_MEAN
#define NOGDI
#define NOUSER
#include <windows.h>
#endif

namespace nosp::benchmark {

namespace {

// Standard RenderDoc In-Application API version 1.5.0 function pointer table
typedef int (*pRENDERDOC_GetAPI)(int version, void** outAPIPointers);

// Layout copied member for member from RenderDoc's official renderdoc_app.h (RENDERDOC_API_1_7_0, which every 1.x
// version shares up to its own last member). The order matters: the table is read by position. The previous version
// of this struct left out nine members (SetCaptureOptionU32 ... UnloadCrashHandler), so TriggerCapture called the
// wrong function and F9 wrote no capture (found 2026-11-21 under RenderDoc 1.47). Members this hook never calls are
// kept as untyped slots so the positions stay right.
struct RENDERDOC_API_1_5_0 {
    void (*GetAPIVersion)(int* major, int* minor, int* patch);
    void* SetCaptureOptionU32;
    void* SetCaptureOptionF32;
    void* GetCaptureOptionU32;
    void* GetCaptureOptionF32;
    void* SetFocusToggleKeys;
    void* SetCaptureKeys;
    void* GetOverlayBits;
    void* MaskOverlayBits;
    void* Shutdown;
    void* UnloadCrashHandler;
    void (*SetCaptureFilePathTemplate)(const char* v);
    const char* (*GetCaptureFilePathTemplate)();
    uint32_t (*GetNumCaptures)();
    uint32_t (*GetCapture)(uint32_t idx, char* filename, uint32_t* pathlength, uint64_t* timestamp);
    void (*TriggerCapture)();
    uint32_t (*IsTargetControlConnected)();
    uint32_t (*LaunchReplayUI)(uint32_t connectTargetControl, const char* cmdline);
    void (*SetActiveWindow)(void* device, void* wndHandle);
    void (*StartFrameCapture)(void* device, void* wndHandle);
    uint32_t (*IsFrameCapturing)();
    uint32_t (*EndFrameCapture)(void* device, void* wndHandle);
    uint32_t (*TriggerMultiFrameCapture)(uint32_t numFrames);
    void* SetCaptureFileComments;
    void* DiscardFrameCapture;
    void* ShowReplayUI;
};

constexpr int eRENDERDOC_API_Version_1_5_0 = 10500;

} // namespace

RenderDocHook::~RenderDocHook() {
    Shutdown();
}

RenderDocHook::RenderDocHook(RenderDocHook&& other) noexcept
    : api_(other.api_),
      moduleHandle_(other.moduleHandle_),
      captureDirectory_(std::move(other.captureDirectory_)),
      isCapturing_(other.isCapturing_) {
    other.api_ = nullptr;
    other.moduleHandle_ = nullptr;
    other.isCapturing_ = false;
}

RenderDocHook& RenderDocHook::operator=(RenderDocHook&& other) noexcept {
    if (this != &other) {
        Shutdown();
        api_ = other.api_;
        moduleHandle_ = other.moduleHandle_;
        captureDirectory_ = std::move(other.captureDirectory_);
        isCapturing_ = other.isCapturing_;
        other.api_ = nullptr;
        other.moduleHandle_ = nullptr;
        other.isCapturing_ = false;
    }
    return *this;
}

bool RenderDocHook::Initialize(const std::filesystem::path& captureDirectory) {
    captureDirectory_ = captureDirectory;

    std::error_code ec;
    std::filesystem::create_directories(captureDirectory_, ec);

#ifdef _WIN32
    HMODULE mod = GetModuleHandleA("renderdoc.dll");
    if (!mod) {
        mod = LoadLibraryA("renderdoc.dll");
        if (mod) {
            moduleHandle_ = mod;
        }
    }

    if (mod) {
        auto getApi = reinterpret_cast<pRENDERDOC_GetAPI>(reinterpret_cast<void*>(GetProcAddress(mod, "RENDERDOC_GetAPI")));
        if (getApi) {
            void* rdocApi = nullptr;
            if (getApi(eRENDERDOC_API_Version_1_5_0, &rdocApi) == 1 && rdocApi) {
                api_ = rdocApi;
                auto* rdoc = reinterpret_cast<RENDERDOC_API_1_5_0*>(api_);
                auto templatePath = (captureDirectory_ / "nosp_capture").string();
                rdoc->SetCaptureFilePathTemplate(templatePath.c_str());
                return true;
            }
        }
    }
#endif

    return false;
}

bool RenderDocHook::IsAvailable() const noexcept {
    return api_ != nullptr;
}

bool RenderDocHook::IsCapturing() const noexcept {
    if (!api_) return isCapturing_;
    auto* rdoc = reinterpret_cast<RENDERDOC_API_1_5_0*>(api_);
    return rdoc->IsFrameCapturing() != 0;
}

void RenderDocHook::StartCapture() {
    if (!api_) {
        isCapturing_ = true;
        return;
    }
    auto* rdoc = reinterpret_cast<RENDERDOC_API_1_5_0*>(api_);
    rdoc->StartFrameCapture(nullptr, nullptr);
    isCapturing_ = true;
}

void RenderDocHook::EndCapture() {
    if (!api_) {
        isCapturing_ = false;
        return;
    }
    auto* rdoc = reinterpret_cast<RENDERDOC_API_1_5_0*>(api_);
    rdoc->EndFrameCapture(nullptr, nullptr);
    isCapturing_ = false;
}

void RenderDocHook::TriggerCapture() {
    if (!api_) return;
    auto* rdoc = reinterpret_cast<RENDERDOC_API_1_5_0*>(api_);
    rdoc->TriggerCapture();
}

void RenderDocHook::Shutdown() noexcept {
    api_ = nullptr;
#ifdef _WIN32
    if (moduleHandle_) {
        FreeLibrary(reinterpret_cast<HMODULE>(moduleHandle_));
        moduleHandle_ = nullptr;
    }
#endif
    isCapturing_ = false;
}

} // namespace nosp::benchmark
