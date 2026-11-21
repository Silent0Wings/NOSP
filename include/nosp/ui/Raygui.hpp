// raygui v5.0 (external/raygui/raygui.h, zlib licence) with its warnings held back: third-party code has no
// warning budget in this repository (CMakeLists.txt, nosp_warnings). Include this, never raygui.h directly.
#pragma once

#if defined(_MSC_VER)
#pragma warning(push, 0)
#elif defined(__GNUC__)
#pragma GCC diagnostic push
#pragma GCC diagnostic ignored "-Wall"
#pragma GCC diagnostic ignored "-Wextra"
#pragma GCC diagnostic ignored "-Wpedantic"
#endif

#include "../../../external/raygui/raygui.h"

#if defined(_MSC_VER)
#pragma warning(pop)
#elif defined(__GNUC__)
#pragma GCC diagnostic pop
#endif
