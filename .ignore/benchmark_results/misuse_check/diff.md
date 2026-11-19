# Misuse check: two TUs linked without tests/NoAllocTestHarness.cpp (2026-11-04)

Compared with the wording at `tests/NoAllocTestHarness.hpp:44-46` and the `nosp_noalloc_harness_tests` banner in `CMakeLists.txt`.

Sources: `tests/test_noalloc_harness_multitu.cpp`, `tests/test_noalloc_harness_multitu_helper.cpp`. Compiled directly in this folder; `build/` was not touched.
Transcripts: `link_error_msvc.txt` (MSVC, `cl /std:c++20`, exit 2, LNK1120), `link_error_gcc.txt` (MinGW g++ 14.2.0, exit 1).

| symbol | named in the comments | MSVC prints | ld prints (references) |
|---|---|---|---|
| `nosp::test::ResetAllocCounters()` | yes | yes | yes (2) |
| `nosp::test::CaptureAllocSnapshot()` | yes | yes | yes (5) |
| `nosp::test::g_failureCount` | yes | yes | yes (1) |
| `nosp::test::GetFailureCount()` | **no** | **yes** | **yes (5)** |

Result: **no verbatim match.** Every symbol the comments promise is printed, and `g_allocCount` is correctly absent, but both linkers also print `GetFailureCount()`, which the comments do not name. It comes from this test's own `main` (`test_noalloc_harness_multitu.cpp:57`), not from `NOSP_EXPECT_NO_ALLOC`, so the comment's "helpers added to the macro later" clause does not cover it.

## After rewording (2026-11-04)

Both comments now say the linker names "at least" the three macro symbols, plus any harness symbol the test calls itself, and name `GetFailureCount()` from this test's `main`.

MinGW g++ link repeated with the new header: exit 1, undefined references to `CaptureAllocSnapshot()` (5), `GetFailureCount()` (5), `ResetAllocCounters()` (2), `g_failureCount` (1). MSVC was not repeated: a comment-only change cannot alter `link_error_msvc.txt`, which names the same four symbols.

Result: **match.** Every symbol printed is named in the comments, and `g_allocCount` is still absent.
