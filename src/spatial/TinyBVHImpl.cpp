// tinybvh-backend: the one translation unit that compiles the vendored
// jbikker/tinybvh implementation (external/tinybvh, see its VENDOR.md).
// Every other file includes "tinybvh/tiny_bvh.h" for the interface only.
// No raylib header here: tiny_bvh_base.h includes <windows.h>, whose GDI/USER
// declarations collide with raylib's (Rectangle, CloseWindow, ...).

#define TINYBVH_IMPLEMENTATION
#include "tinybvh/tiny_bvh.h"
