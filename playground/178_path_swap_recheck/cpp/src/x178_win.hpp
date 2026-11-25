#pragma once

// Idea 178: the two things nosp_x178_swap_cost needs from Windows and OpenGL headers, kept in their own
// translation unit because <windows.h> and raylib.h declare clashing names (Rectangle, CloseWindow, ShowCursor).

#include <cstddef>
#include <cstdint>

namespace x178 {

/// Unbuffered reads go through 4096-byte blocks (a multiple of every common sector size).
inline constexpr std::uint64_t kUnbufferedBlock = 4096;

/// Opens `pathUtf8` for reading with the Windows file cache bypassed (FILE_FLAG_NO_BUFFERING), so every read
/// comes from the drive. nullptr when the file cannot be opened that way.
[[nodiscard]] void* OpenUnbuffered(const char* pathUtf8) noexcept;

/// Reads the bytes [offset, offset + size) of the file. `buffer` must come from AllocAligned and hold
/// UnbufferedCapacity(size) bytes. On success `*dataOffset` is where the wanted bytes start inside `buffer`.
[[nodiscard]] bool ReadUnbuffered(void* handle, std::uint64_t offset, std::uint64_t size, std::byte* buffer,
                                  std::uint64_t bufferBytes, std::uint64_t* dataOffset) noexcept;

void CloseUnbuffered(void* handle) noexcept;

/// Buffer size that ReadUnbuffered needs for any `size` bytes at any offset.
[[nodiscard]] constexpr std::uint64_t UnbufferedCapacity(std::uint64_t size) noexcept {
    return ((size + kUnbufferedBlock - 1) / kUnbufferedBlock + 1) * kUnbufferedBlock;
}

[[nodiscard]] std::byte* AllocAligned(std::uint64_t bytes) noexcept;
void FreeAligned(std::byte* p) noexcept;

/// glFinish on the current OpenGL context: returns when the driver has run every queued command.
void GlFinish() noexcept;

/// GL_RENDERER of the current context ("" when there is none).
[[nodiscard]] const char* GlRenderer() noexcept;

} // namespace x178
