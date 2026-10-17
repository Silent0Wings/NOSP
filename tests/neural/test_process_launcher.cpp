// online-retraining-trigger, plan Stage 3 Item 1: ProcessLauncher is
// non-blocking, reports the child's exit code, redirects its output, refuses a
// second launch while busy, fails cleanly on a missing executable, and kills a
// still-running child (explicitly and on destruction). The child is this test
// executable itself, re-run with `--child <sleep ms> <exit code>`.

#include "nosp/neural/ProcessLauncher.hpp"
#include "../PerfHarness.hpp"

#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <filesystem>
#include <fstream>
#include <iterator>
#include <string>
#include <thread>

using nosp::neural::ProcessLauncher;
using nosp::neural::ProcessState;

namespace {

int g_failures = 0;
int g_checks = 0;
/// --perf (perf-budget-tests-serial): wall-clock bounds are asserted only then.
bool g_perf = false;

#define CHECK(cond)                                                              \
    do {                                                                         \
        ++g_checks;                                                              \
        if (!(cond)) {                                                           \
            ++g_failures;                                                        \
            std::fprintf(stderr, "FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond); \
        }                                                                        \
    } while (0)

using Clock = std::chrono::steady_clock;

double MsSince(Clock::time_point t0) {
    return std::chrono::duration<double, std::milli>(Clock::now() - t0).count();
}

ProcessState WaitFor(ProcessLauncher& p, int timeoutMs) {
    const auto t0 = Clock::now();
    ProcessState s = p.Poll();
    while (s == ProcessState::Running && MsSince(t0) < timeoutMs) {
        std::this_thread::sleep_for(std::chrono::milliseconds(5));
        s = p.Poll();
    }
    return s;
}

void TestExitCodeAndNonBlocking(const std::filesystem::path& self, const std::filesystem::path& dir) {
    ProcessLauncher p;
    const std::filesystem::path log = dir / "child_exit.log";
    const auto t0 = Clock::now();
    CHECK(p.Launch(self, { "--child", "300", "3" }, log));
    const ProcessState first = p.Poll();
    const double launchMs = MsSince(t0);
    CHECK(first == ProcessState::Running);
    // Non-blocking is proven by `first == Running` while the child sleeps 300 ms;
    // the wall-clock bound is a perf-only assertion.
    if (g_perf) CHECK(launchMs < 250.0);
    // A second launch while the child runs is refused.
    CHECK(!p.Launch(self, { "--child", "0", "0" }));
    CHECK(WaitFor(p, 10000) == ProcessState::Exited);
    CHECK(p.ExitCode() == 3);
    std::string text;
    {
        std::ifstream in(log, std::ios::binary);
        text.assign(std::istreambuf_iterator<char>(in), std::istreambuf_iterator<char>());
    }
    CHECK(text.find("child: slept 300 ms, exiting 3") != std::string::npos);
    // Reusable once the child has exited.
    CHECK(p.Launch(self, { "--child", "0", "0" }));
    CHECK(WaitFor(p, 10000) == ProcessState::Exited);
    CHECK(p.ExitCode() == 0);
    std::printf("exit-code: Launch+Poll %.2f ms while the child slept 300 ms; exit 3 reported; output "
                "redirected; busy launcher refused; reuse OK (PASS)\n", launchMs);
}

void TestMissingExecutable(const std::filesystem::path& dir) {
    ProcessLauncher p;
    CHECK(!p.Launch(dir / "definitely_not_here.exe", {}));
    CHECK(p.Poll() == ProcessState::Failed);
    CHECK(!p.LastError().empty());
    std::printf("missing-exe: Launch false, state Failed, error \"%s\" (PASS)\n", p.LastError().c_str());
}

void TestKill(const std::filesystem::path& self) {
    {
        ProcessLauncher p;
        CHECK(p.Launch(self, { "--child", "60000", "0" }));
        CHECK(p.Poll() == ProcessState::Running);
        const auto t0 = Clock::now();
        p.Kill();
        const double killMs = MsSince(t0);
        CHECK(p.Poll() == ProcessState::Failed);
        if (g_perf) CHECK(killMs < 5000.0);
        std::printf("kill: a 60 s child killed and reaped in %.1f ms (PASS)\n", killMs);
    }
    // Destruction kills too: the scope ends long before the child's 60 s sleep,
    // and the destructor must return only after the child is gone.
    const auto t0 = Clock::now();
    {
        ProcessLauncher p;
        CHECK(p.Launch(self, { "--child", "60000", "0" }));
    }
    const double dtorMs = MsSince(t0);
    if (g_perf) CHECK(dtorMs < 5000.0);
    std::printf("dtor-kill: scope with a 60 s child left in %.1f ms (PASS)\n", dtorMs);
}

} // namespace

int main(int argc, char** argv) {
    if (argc == 4 && std::string(argv[1]) == "--child") {
        const int ms = std::atoi(argv[2]);
        const int code = std::atoi(argv[3]);
        std::this_thread::sleep_for(std::chrono::milliseconds(ms));
        std::printf("child: slept %d ms, exiting %d\n", ms, code);
        std::fflush(stdout);
        return code;
    }
    g_perf = nosp::test::HasPerfFlag(argc, argv);
    const std::filesystem::path self = std::filesystem::absolute(argv[0]);
    std::error_code ec;
    const std::filesystem::path dir = std::filesystem::temp_directory_path() / "nosp_process_launcher";
    std::filesystem::create_directories(dir, ec);

    TestExitCodeAndNonBlocking(self, dir);
    TestMissingExecutable(dir);
    TestKill(self);

    std::filesystem::remove_all(dir, ec);
    std::printf("Summary: %d checks, %d failures\n", g_checks, g_failures);
    return g_failures == 0 ? 0 : 1;
}
