// nosp_svm_surface — CLI of plan_svm_curved_occlusion_split.md (Stage 2).
//
//   nosp_svm_surface <mode> [args...]      run one mode
//   nosp_svm_surface --help                list the registered modes
//
// This file only dispatches. Every mode registers itself from its own
// src/tools/svm_surface/Mode<Name>.cpp (see svm_surface/Modes.hpp).

#include "svm_surface/Modes.hpp"

#include <algorithm>
#include <cstdio>
#include <cstring>
#include <vector>

namespace nosp::tools::svm_surface {

namespace {

std::vector<ModeEntry>& Registry() {
    static std::vector<ModeEntry> modes;
    return modes;
}

} // namespace

ModeRegistrar::ModeRegistrar(const char* name, const char* help, ModeFn fn) noexcept {
    try {
        Registry().push_back({ name, help, fn });
    } catch (...) {
        std::fprintf(stderr, "nosp_svm_surface: failed to register mode '%s'\n", name);
    }
}

std::span<const ModeEntry> RegisteredModes() noexcept {
    auto& r = Registry();
    std::sort(r.begin(), r.end(),
              [](const ModeEntry& a, const ModeEntry& b) { return std::strcmp(a.name, b.name) < 0; });
    return r;
}

} // namespace nosp::tools::svm_surface

namespace {

void PrintHelp() {
    std::printf("usage: nosp_svm_surface <mode> [args...]\n\nmodes:\n");
    for (const auto& m : nosp::tools::svm_surface::RegisteredModes()) {
        std::printf("  %-10s %s\n", m.name, m.help);
    }
}

} // namespace

int main(int argc, char** argv) {
    using namespace nosp::tools::svm_surface;
    if (argc < 2 || std::strcmp(argv[1], "--help") == 0 || std::strcmp(argv[1], "-h") == 0) {
        PrintHelp();
        return argc < 2 ? kExitUsage : kExitOk;
    }
    for (const auto& m : RegisteredModes()) {
        if (std::strcmp(m.name, argv[1]) == 0) return m.fn(argc - 1, argv + 1);
    }
    std::fprintf(stderr, "nosp_svm_surface: unknown mode '%s'\n", argv[1]);
    PrintHelp();
    return kExitUsage;
}
