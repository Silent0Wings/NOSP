// Idea 180: screenshots. See x180_shots.hpp. Uses raylib's PNG writer and two GL entry points of its own.
#include "x180_shots.hpp"

#include "raylib.h"

#include <algorithm>
#include <vector>

// The loader of GLFW, linked statically into raylib.lib (same declaration as glfw3.h).
extern "C" void (*glfwGetProcAddress(const char* procname))(void);

namespace nosp::x180 {

namespace {
constexpr unsigned kDepthComponent = 0x1902, kFloatType = 0x1406, kPackAlignment = 0x0D05;
using ReadPixelsFn = void (*)(int, int, int, int, unsigned, unsigned, void*);
using PixelStoreFn = void (*)(unsigned, int);
} // namespace

bool SaveDepthPng(const std::string& path, int width, int height, std::uint64_t& covered, std::string& error) {
    static const auto readPixels = reinterpret_cast<ReadPixelsFn>(glfwGetProcAddress("glReadPixels"));
    static const auto pixelStore = reinterpret_cast<PixelStoreFn>(glfwGetProcAddress("glPixelStorei"));
    covered = 0;
    if (readPixels == nullptr || pixelStore == nullptr) {
        error = "GL entry point unavailable: glReadPixels or glPixelStorei";
        return false;
    }
    if (width < 1 || height < 1) {
        error = "bad screenshot size";
        return false;
    }
    const std::size_t n = static_cast<std::size_t>(width) * static_cast<std::size_t>(height);
    std::vector<float> depth(n, 1.0f);
    pixelStore(kPackAlignment, 4);
    readPixels(0, 0, width, height, kDepthComponent, kFloatType, depth.data());
    float lo = 1.0f, hi = 0.0f;
    for (const float d : depth) {
        if (d >= 1.0f) continue;
        lo = std::min(lo, d);
        hi = std::max(hi, d);
        ++covered;
    }
    const float span = hi > lo ? hi - lo : 1.0f;
    std::vector<unsigned char> grey(n, 0);
    for (int y = 0; y < height; ++y) {
        const std::size_t src = static_cast<std::size_t>(height - 1 - y) * static_cast<std::size_t>(width);  // GL rows run bottom-up
        const std::size_t dst = static_cast<std::size_t>(y) * static_cast<std::size_t>(width);
        for (int x = 0; x < width; ++x) {
            const float d = depth[src + static_cast<std::size_t>(x)];
            if (d >= 1.0f) continue;
            const float t = 1.0f - (d - lo) / span;  // 1 near, 0 far
            grey[dst + static_cast<std::size_t>(x)] = static_cast<unsigned char>(60.0f + 195.0f * t);
        }
    }
    Image img;
    img.data = grey.data();
    img.width = width;
    img.height = height;
    img.mipmaps = 1;
    img.format = PIXELFORMAT_UNCOMPRESSED_GRAYSCALE;
    if (!ExportImage(img, path.c_str())) {
        error = "cannot write " + path;
        return false;
    }
    return true;
}

} // namespace nosp::x180
