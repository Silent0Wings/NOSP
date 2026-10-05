#include "nosp/benchmark/RenderDocHook.hpp"

#include <cstdio>
#include <cstdlib>
#include <filesystem>

using nosp::benchmark::RenderDocHook;

namespace {

int g_failures = 0;
int g_checks = 0;

#define CHECK(cond)                                                                  \
    do {                                                                             \
        ++g_checks;                                                                  \
        if (!(cond)) {                                                               \
            ++g_failures;                                                            \
            std::fprintf(stderr, "FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond);     \
        }                                                                            \
    } while (0)

void TestInitializationAndFallback() {
    std::filesystem::path tempDir = std::filesystem::temp_directory_path() / "nosp_test_renderdoc";

    RenderDocHook hook;
    CHECK(!hook.IsAvailable());
    CHECK(!hook.IsCapturing());

    hook.Initialize(tempDir);
    CHECK(std::filesystem::exists(tempDir));
    CHECK(hook.GetCaptureDirectory() == tempDir);

    // Calling capture methods when DLL is not injected must be safe no-ops
    hook.StartCapture();
    CHECK(hook.IsCapturing());
    hook.EndCapture();
    CHECK(!hook.IsCapturing());
    hook.TriggerCapture();

    hook.Shutdown();
    CHECK(!hook.IsCapturing());

    std::filesystem::remove_all(tempDir);
}

void TestMoveSemantics() {
    std::filesystem::path tempDir = std::filesystem::temp_directory_path() / "nosp_test_renderdoc_move";

    RenderDocHook hook1;
    hook1.Initialize(tempDir);

    RenderDocHook hook2 = std::move(hook1);
    CHECK(hook2.GetCaptureDirectory() == tempDir);

    RenderDocHook hook3;
    hook3 = std::move(hook2);
    CHECK(hook3.GetCaptureDirectory() == tempDir);

    hook3.Shutdown();
    std::filesystem::remove_all(tempDir);
}

} // namespace

int main() {
    std::printf("=== RenderDocHook Unit Tests ===\n");
    TestInitializationAndFallback();
    TestMoveSemantics();

    std::printf("Summary: %d checks, %d failures\n", g_checks, g_failures);
    return g_failures == 0 ? 0 : 1;
}
