// tinybvh-backend: the one translation unit that compiles the vendored
// jbikker/tinybvh implementation (external/tinybvh, see its VENDOR.md).
// Every other file includes "tinybvh/tiny_bvh.h" for the interface only.
// No raylib header here: tiny_bvh_base.h includes <windows.h>, whose GDI/USER
// declarations collide with raylib's (Rectangle, CloseWindow, ...).

#define TINYBVH_IMPLEMENTATION
// MSVC raises C4702 (unreachable code) inside tinybvh from the optimizer,
// which /external:W0 does not cover; silence it for the vendored code only.
#if defined(_MSC_VER)
#pragma warning(push)
#pragma warning(disable : 4702)
#endif
#include "tinybvh/tiny_bvh.h"
#if defined(_MSC_VER)
#pragma warning(pop)
#endif
