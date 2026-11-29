# Code rules for wave 2 workers (read fully, with RULES.md, before anything else)

Everything in `RULES.md` applies (edit only, no build, no test run, no git, your listed files only, no "agent" word).

## App features (C++20, `src/features/`, `include/nosp/features/`)

1. Read first, fully: `include/nosp/features/SceneFeature.hpp` (the interface every feature implements),
   `src/features/FeatureRegistry.cpp` (how a feature is listed), and one complete small example:
   `include/nosp/features/GrowthRule205.hpp`, `src/features/GrowthRule205.cpp` (the core) and
   `src/features/Feature205GrowthRule.cpp` (the feature that uses the core). Copy that split: a core file with no
   window or drawing code, and a feature file that implements `SceneFeature`.
2. Namespace `nosp::features`. C++20. Headers in `include/nosp/features/`, sources in `src/features/`.
3. No heap allocation inside per-frame code (`Decide`, `Submit`, any loop run every frame): reserve buffers in
   `Load`, `clear()` them per frame. No `new`, no `push_back` that can grow, no `std::string` building per frame.
4. RAII for every raylib or ONNX resource; every `Load*` has its `Unload*` in `Unload()` and in the destructor.
5. A learned or stored answer must have a fallback: if a file is missing or malformed, `Load` returns false with a
   clear `error` text; at run time, a view the stored answer does not cover falls back to the plain path.
6. Inference runs where its answer is used: an answer used by the GPU is evaluated on the GPU (shader), an answer
   used by CPU code is evaluated on the CPU. The app NEVER trains anything.
7. The app is a demo, not proof: the feature's `Summary()` and `Limit()` texts say what the record measured and that
   the app's own numbers are illustrative.
8. You do NOT edit `SceneFeature.hpp`, `FeatureRegistry.cpp`, any `CMakeLists.txt`, any `src/ui/*` file, or any
   existing feature file. Instead, end your report with a block titled `REGISTRATION` that gives exactly: the
   factory declaration line for `SceneFeature.hpp`, the `kEntries` line, the list of new source files for CMake,
   and the data files (repo-relative paths) the feature reads at run time.
9. Data is found through the helpers in `include/nosp/features/DataRoot.hpp` (read it); never hard-code an absolute
   path. Read recorded files from `winning_ideas/` or `playground/_output/` as the existing features do.
10. Every public function has a one-line comment. No dead code, no TODO left behind: if something cannot be done,
    stop and say so in the report.

## Python (idea folders, tools)

- Scripts follow the idea folders' conventions: read `playground/226_drift_picker_keep_better/scripts/` and its
  `run_all.bat`, `configs/`, `tests/` as the model for a new idea folder.
- No `random` or `np.random` outside files named `split*` or `train*`.
- Never edit another idea's folder; call it or read it by path.
