# Directive: `example-step-player-framework`

You are a senior C++20 engineer specialising in interactive visualization and
testable simulation design. Your repository is `C:\Users\silent\Github\NOSP-` on
Windows. The shell is Windows PowerShell 5.1 (no `pwsh`); the compiler is MSYS2
UCRT64 g++ at `C:/msys64/ucrt64/bin/c++.exe`; the CMake generator is Ninja.

## Your goal

Build the shared **delay-stepped, self-verifying example framework** described by
the approved plan `.ignore/implementation/plan_example_step_player_framework.md`.
It is the machinery every pipeline-stage example will be built on, so its
interfaces matter more than its polish.

## Read these first, in order

1. `C:\Users\silent\Github\NOSP-\.ignore\implementation\plan_example_step_player_framework.md` — the authoritative specification.
2. `C:\Users\silent\Github\NOSP-\.agents\execute_prompt.md` — execution protocol and the hard architectural invariants (zero allocation in hot loops, strict RAII, `nosp::*` namespaces, C++20 idioms, zero warnings).
3. `C:\Users\silent\Github\NOSP-\.agents\AGENTS.md` — repository layout rules.
4. `C:\Users\silent\Github\NOSP-\cmake\NospExamples.cmake` — the frozen `nosp_add_example()` interface you will use to register your self-test example.
5. `C:\Users\silent\Github\NOSP-\include\nosp\render\ViewerPresets.hpp` and `C:\Users\silent\Github\NOSP-\include\nosp\render\MeshAsset.hpp` — existing components you must reuse, not replace. `MeshAsset::LoadBunnyMesh()` and `kBunnyAssetSha256` are already implemented.

## Hard constraints

- **NEVER run a mutating git command** (`add`, `commit`, `push`, `checkout`, `branch`, `merge`, `rebase`, `reset`, `stash`, `clean`, `tag`, `pull`). `git status` / `git diff` are fine.
- All code comments, docs and test assertions in **English**.
- Production C++ only in `include/nosp/` and `src/`, under namespace `nosp::render::example`.
- **Build only in `build-b/`** — create it with `cmake -B build-b -S . -DNOSP_BUILD_BENCHMARKS=OFF`. Do **not** configure or build in `build/` or any other `build*` directory: another agent is using `build/` concurrently and two Ninja processes in one tree corrupt it. Build only the targets you need
  (`cmake --build build-b --target <your targets>`) — a full build of every test target is not required of you and wastes time.
- If a configure fails with an error inside a file you do not own (`CMakeLists.txt`, `cmake/NospExamples.cmake` public interface, `cmake/examples/2*.cmake`, `scripts/*`), wait 30 seconds and retry. That is a transient concurrent edit by another agent.

## Exclusive file ownership

You may create and edit **only** these paths:

- `include/nosp/render/example/*.hpp` (files directly in that folder, not in `models/`)
- `src/render/example/*.cpp` (files directly in that folder, not in `models/`)
- `tests/render/test_step_player.cpp`
- `tests/render/test_invariant_panel.cpp`
- `tests/render/test_scene_draw_math.cpp`
- `tests/render/test_example_noalloc.cpp`
- `cmake/examples/10_example_framework.cmake`

Do **not** edit `CMakeLists.txt` (another agent owns it), `cmake/NospExamples.cmake`
(read-only for you), `scripts/*`, or anything under `src/examples/`. A later agent
owns `src/render/example/models/**`, so do not create files there.

## CMake fragment

`CMakeLists.txt` already glob-includes every `cmake/examples/*.cmake` before its
link-dependency guard, so your fragment is picked up automatically with no edit to
`CMakeLists.txt`. It must:

- define a static library target named exactly `nosp_example_framework` built from
  `src/render/example/*.cpp`, with `PUBLIC` include dirs for the repo `include/`
  and `external/`, linking `raylib` (and `winmm` on Windows) `PUBLIC`;
- build your unit-test executables and register CTest entries named exactly
  `step_player`, `invariant_panel`, `scene_draw_math` and `example_noalloc`;
- register the self-test example through the frozen helper, e.g.

  ```cmake
  nosp_add_example(nosp_example_framework_selftest
      CATEGORY "Render Engine"
      TITLE "Example Framework Self-Test"
      SUMMARY "A toy step model that proves delay-stepping, the narration and invariant panels, snapshots and headless verification end to end."
      KEYS "SPACE pause  N/B step  +/- delay  [/] level  S snapshot  H help  ESC quit"
      ORDER 50
      SOURCES src/render/example/FrameworkSelftestExample.cpp
      LIBS nosp_example_framework raylib
      VERIFY
  )
  ```

  (`nosp_add_example` gives you `smoke_nosp_example_framework_selftest` for free and
  `verify_nosp_example_framework_selftest` from `VERIFY`.)

Guard the fragment so it does nothing harmful if the source files are absent.

## Interface contract other agents will build against — treat as FROZEN

Names and semantics below are what the pipeline-stage examples will call. Choose
the exact signatures, but do not rename these types or change what they mean.
Publish them in headers under `include/nosp/render/example/`.

```cpp
namespace nosp::render::example {

struct StepInfo {
    std::string_view stage;      // pipeline stage label, e.g. "candidate scoring"
    std::string_view function;   // the real function being exercised this step
    std::uint32_t    level;      // step-granularity level this describes
};

// A fixed-capacity line sink: narration must not allocate per frame.
class NarrationSink {
public:
    void Line(std::string_view text);
    void Field(std::string_view key, std::string_view value);
    // ... expose the accumulated lines for drawing / snapshot writing
};

struct CheckResult { bool ok; std::string detail; };

class InvariantRegistry {
public:
    void Add(std::string_view name, std::function<CheckResult()> check);
    // evaluate all, in registration order; stable across runs
};

class IStepModel {
public:
    virtual ~IStepModel() = default;
    virtual std::size_t StepCount(std::uint32_t level) const = 0;
    virtual std::uint32_t LevelCount() const = 0;
    virtual std::string_view LevelName(std::uint32_t level) const = 0;
    virtual void Reset() = 0;
    virtual void Apply(std::uint32_t level, std::size_t k) = 0;
    virtual bool Rewindable() const noexcept = 0;
    virtual void Narrate(NarrationSink& out) const = 0;
    virtual void RegisterInvariants(InvariantRegistry& reg) = 0;
    virtual void WriteSnapshotJson(std::ostream& os) const = 0;
    virtual StepInfo Describe(std::uint32_t level, std::size_t k) const = 0;
};

class IStepView {
public:
    virtual ~IStepView() = default;
    virtual void Draw(const IStepModel& model, const StepPlayer& player,
                      const NarrationSink& narration,
                      const InvariantRegistry& invariants) = 0;
    virtual void OnResize(int width, int height) {}
    virtual void OnSnapshot(const IStepModel& model, const StepPlayer& player) {}
};

// Pure logic, no Raylib. Drives Apply() from a millisecond clock.
class StepPlayer { /* delayMs, paused, level, step, Tick(dtMs), StepForward(),
                      StepBack(), SetDelayMs(), NudgeDelay(), SetLevel(),
                      StepIndex(), StepCount(), ... */ };

// Parses the common flags, dispatches smoke / verify / interactive.
class ExampleShell {
public:
    static int Run(int argc, char** argv, IStepModel& model, IStepView& view);
};
}
```

### CLI contract — exact, because CTest depends on it

- `--smoke N` — headless, run N steps, unload everything, then print **`SMOKE OK`** on its own line and exit 0. (`nosp_add_example` gates the smoke test on that exact substring.)
- `--verify` — headless, run **every** step of level 0, evaluate **every** invariant at every step, print a table of results, then print **`VERIFY OK`** and exit 0. On any failure print the invariant name, the step index and the offending value, and exit **1**. (`nosp_add_example`'s `verify_<target>` test gates on `VERIFY OK`.)
- `--delay-ms N` (0..10000), `--step-level N`, `--start-step N`, `--seed N`, `--snapshot-dir D`, `--mesh NAME|PATH`.
- Invalid CLI value (delay out of range, unknown level, start-step past the end) → exit **3** with a message naming the offending flag and value.
- Missing/unloadable mesh → print an error, **exit 2, never open a window, never substitute synthetic geometry**. This is a hard requirement: the plan forbids any synthetic fallback. Default mesh is the bunny via `MeshAsset::LoadBunnyMesh()`; `--mesh` overrides it.
- Keys: `Space` pause/resume, `N`/`→` step forward, `B`/`←` step back, `+`/`-` halve/double the delay, `[`/`]` change step level, `Home` restart, `End` run to completion, `S` write a snapshot, `H` toggle help, `ESC` quit.
- Default auto-advance delay is **500 ms**; the step index and total are always visible.

### Behaviour requirements

- **Narration is generated from model state**, never hand-written prose: for the current step it names the real function being exercised and prints its live inputs and outputs with real numbers.
- **A red invariant auto-pauses auto-advance** on the step that broke it, and the failing check is visually flagged.
- **Panels:** narration, live invariants (green/red with the offending value), a pipeline strip showing the whole pipeline with the current stage highlighted, and a help overlay.
- **`--verify` must evaluate exactly the same invariants the user sees on screen.** The visual claim and the headless check must be the same code path; that is the entire point of the framework.
- **Determinism:** `Apply(k)` after `Apply(0..k-1)` is a pure function of (seed, mesh, config, k). Stepping back from a non-rewindable model replays from 0 deterministically. Snapshot JSON for a given step is byte-identical across runs — so do not embed timestamps, pointers or hash-map iteration order.
- **Zero heap allocation per frame after warm-up** in the view loop: fixed-capacity text buffers, preallocated geometry, reusable vertex vectors.
- **RAII** for every Raylib resource (`Model`, `Mesh`, `RenderTexture`, `Font`), unloaded in the destructor; `SMOKE OK` must be printed *after* teardown so a shutdown crash fails the gate.
- `SceneDraw` must implement the hoisted helpers once, replacing the copy-paste currently in ~10 demos: build a Raylib `Model` from CPU triangles, mouse orbit, a plane quad clipped to an AABB, side-coloured mesh drawing, frustum wireframe, ray fan, child boxes. The plane-quad clipping and the frustum-corner math must be **pure, Raylib-free functions** so they can be unit-tested.
- There is an allocation guard in this repo: `tests/NoAllocTestHarness.hpp` provides `NOSP_EXPECT_NO_ALLOC`. Use it around ~300 view frames of a toy model after warm-up.

## Tests you must write and make pass

- `step_player` (name the CTest `step_player`): delay 500 ms over 10 s of synthetic dt advances exactly 20 steps; delay 0 is budgeted and never unbounded; pause holds; single step advances exactly one; step back from k+1 equals a fresh replay to k (compare snapshot JSON byte-for-byte) for k in {1, 7, 63, 64, 65, 500}; the delay clamps to 0..10000; changing level preserves the underlying position.
- `invariant_panel`: a failing invariant auto-pauses at the step that broke it; `--verify` exits 1 and names it; all green exits 0.
- `scene_draw_math`: for 200 random plane/box pairs every produced quad vertex lies on the plane (|n·x − d| < 1e-5·R) and inside the box; a plane that misses the box yields an empty quad; frustum corners are consistent with the camera fovy/aspect.
- `example_noalloc`: `NOSP_EXPECT_NO_ALLOC` around 300 view frames of a toy model after warm-up.

## Verification you must perform and report

1. `cmake -B build-b -S . -DNOSP_BUILD_BENCHMARKS=OFF` configures cleanly.
2. `cmake --build build-b --target nosp_example_framework nosp_step_player_tests nosp_invariant_panel_tests nosp_scene_draw_math_tests nosp_example_noalloc_tests nosp_example_framework_selftest` (adjust target names to yours) builds with **zero new warnings**.
3. `ctest --test-dir build-b -R "step_player|invariant_panel|scene_draw_math|example_noalloc" --output-on-failure` — all pass.
4. `ctest --test-dir build-b -R "smoke_nosp_example_framework_selftest|verify_nosp_example_framework_selftest" --output-on-failure` — both pass.
5. Run the self-test's `--verify` **and** `--smoke 30` directly from the repository root and paste the tail of both outputs.
6. Prove the no-synthetic-fallback rule: run the self-test with `--mesh does_not_exist.obj` and report the exit code (must be 2) and that no window opened.
7. Prove snapshot determinism: write a snapshot for the same step twice into two different directories and report both SHA-256 hashes (they must be equal).
8. Prove bad CLI handling: `--delay-ms 99999` and `--start-step 999999` and report the exit codes (must be 3).

## Reporting

Finish with a summary beginning with the line `AGENT RESULT: agent_framework`,
then for each of the 8 verification steps the exact command and its observed
result. If a step failed and you could not fix it, state which one, the error
text, and what you tried. An honest blocker is far more useful than a claim of
success. Also list the final public header names and the exact signatures you
settled on, because the next round of agents builds examples against them.
