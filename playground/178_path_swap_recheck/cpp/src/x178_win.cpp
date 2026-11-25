// Idea 178: Windows and OpenGL calls of nosp_x178_swap_cost (see x178_win.hpp for why they live here).

#include "x178_win.hpp"

#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>

#include <GL/gl.h>

#include <malloc.h>

#include <string>

namespace x178 {

void* OpenUnbuffered(const char* pathUtf8) noexcept {
    if (pathUtf8 == nullptr) return nullptr;
    const int wide = MultiByteToWideChar(CP_UTF8, 0, pathUtf8, -1, nullptr, 0);
    if (wide <= 0) return nullptr;
    std::wstring path;
    try {
        path.resize(static_cast<std::size_t>(wide));
    } catch (...) {
        return nullptr;
    }
    if (MultiByteToWideChar(CP_UTF8, 0, pathUtf8, -1, path.data(), wide) <= 0) return nullptr;
    const HANDLE h = CreateFileW(path.c_str(), GENERIC_READ, FILE_SHARE_READ, nullptr, OPEN_EXISTING,
                                 FILE_ATTRIBUTE_NORMAL | FILE_FLAG_NO_BUFFERING, nullptr);
    return h == INVALID_HANDLE_VALUE ? nullptr : static_cast<void*>(h);
}

bool ReadUnbuffered(void* handle, std::uint64_t offset, std::uint64_t size, std::byte* buffer,
                    std::uint64_t bufferBytes, std::uint64_t* dataOffset) noexcept {
    if (handle == nullptr || buffer == nullptr || dataOffset == nullptr) return false;
    const std::uint64_t first = offset / kUnbufferedBlock * kUnbufferedBlock;
    const std::uint64_t delta = offset - first;
    const std::uint64_t want = (delta + size + kUnbufferedBlock - 1) / kUnbufferedBlock * kUnbufferedBlock;
    if (want > bufferBytes || want > 0x7FFFF000ull) return false;
    LARGE_INTEGER pos;
    pos.QuadPart = static_cast<LONGLONG>(first);
    if (!SetFilePointerEx(static_cast<HANDLE>(handle), pos, nullptr, FILE_BEGIN)) return false;
    DWORD got = 0;
    if (!ReadFile(static_cast<HANDLE>(handle), buffer, static_cast<DWORD>(want), &got, nullptr)) return false;
    if (static_cast<std::uint64_t>(got) < delta + size) return false;  // the last block may end at the end of the file
    *dataOffset = delta;
    return true;
}

void CloseUnbuffered(void* handle) noexcept {
    if (handle != nullptr) CloseHandle(static_cast<HANDLE>(handle));
}

std::byte* AllocAligned(std::uint64_t bytes) noexcept {
    return static_cast<std::byte*>(_aligned_malloc(static_cast<std::size_t>(bytes), static_cast<std::size_t>(kUnbufferedBlock)));
}

void FreeAligned(std::byte* p) noexcept {
    if (p != nullptr) _aligned_free(p);
}

void GlFinish() noexcept { glFinish(); }

const char* GlRenderer() noexcept {
    const GLubyte* s = glGetString(GL_RENDERER);
    return s == nullptr ? "" : reinterpret_cast<const char*>(s);
}

} // namespace x178
