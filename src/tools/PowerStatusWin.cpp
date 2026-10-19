// PowerStatusWin.cpp -- AC / battery state for timing tools.
//
// Kept in its own translation unit: <windows.h> and raylib.h declare clashing
// names (DEPENDENCIES.md section 3a), so no file that sees raylib may include it.

#include "PowerStatus.hpp"

#if defined(_WIN32)
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#define NOGDI
#define NOUSER
#include <windows.h>
#endif

namespace nosp::tools {

int AcLineStatus() noexcept {
#if defined(_WIN32)
    SYSTEM_POWER_STATUS status{};
    if (!GetSystemPowerStatus(&status)) return -1;
    if (status.ACLineStatus == 1) return 1;
    if (status.ACLineStatus == 0) return 0;
    return -1;
#else
    return -1;
#endif
}

} // namespace nosp::tools
