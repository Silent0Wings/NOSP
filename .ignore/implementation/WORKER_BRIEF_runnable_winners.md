# Brief for the runnable-winners workers (owner, 2026-11-21; plan_app_runnable_winners.md)

You port ONE scene winner (or the GUI) into the engine as a runnable feature of `nosp_app`. You work in the
MAIN checkout `C:\Users\Gica\Github_Clones\NOSP-` (no worktree: a copy is 8.6 GB and the disk is nearly
full), at the same time as three other workers, each on its own files. Read first, in this order:

1. `.ignore/implementation/plan_app_runnable_winners.md` (the plan; the "Added" section: the GUI).
2. `include/nosp/features/SceneFeature.hpp` (THE interface every feature implements) and
   `src/features/FeatureRegistry.cpp`, `src/features/FeaturePlain.cpp` (the plain baseline as a feature).
3. `include/nosp/features/PlainPipeline.hpp` + `src/features/PlainPipeline.cpp` (how the scene is put on the
   GPU: one vertex/index buffer, groups in order, per-object instanced matrices, indirect multi-draw).
4. `include/nosp/scene/WinnerScene.hpp`, `include/nosp/scene/MeshGroups.hpp` (the scene and its groups;
   "max group 64" = at most 64 triangles per group; 1,372 to 6,889 groups per mesh).
5. `include/nosp/render/gl/GlApi.hpp` (the ~11 GL calls rlgl lacks; use raylib/rlgl for everything else:
   rlLoadShaderProgram, rlLoadComputeShaderProgram, rlLoadShaderBuffer, rlBindShaderBuffer, rlLoadVertexArray,
   rlSetVertexAttribute, rlEnableShader, rlSetUniform*, framebuffers, depth textures).
6. Your winner's own code, READ ONLY: `winning_ideas/<id>/cpp/src/*` and `README.md`, `GRADUATION.md`,
   and its records in `.ignore/owner_decisions.md` (search the idea number).

## Hard rules

- **Edit only your own files**: your `src/features/Feature<ID>*.cpp` (replace the placeholder), any NEW
  files you add under `src/features/`, `include/nosp/features/`, `tests/features/`, and (GUI worker only)
  `src/main.cpp` + new `src/ui/`, `include/nosp/ui/` files. Do NOT edit SceneFeature.hpp, the registry,
  PlainPipeline, WinnerScene, MeshGroups, GlApi, CMakeLists.txt (src/features/*.cpp is already in the core
  glob; if you need a test target, say so in your report instead of editing CMake), or any other file.
- **Never edit `playground/` or `winning_ideas/`.** Port the winning ARM's logic (copy and clean it); never
  `#include` or link playground or winning_ideas files from the engine.
- **Same answers as the winner.** Your feature must make the same decisions as the winner's winning arm for
  the same camera (same objects / groups / casters). Prove it: write a small check (a function or a
  `--selfcheck` path inside your feature file, or a test file under tests/features/ that you report) that
  compares your decisions for S40 mix_1 frames 0, 100, 200, 300 with the winner's logic run on the same
  inputs. Report the numbers. Any difference: find out why before finishing.
- **Inputs read-only from where the winner reads them** (its pinned tables / networks under
  `winning_ideas/<id>/` or `playground/_output/...`); check what its README "Inputs" says. Missing input =
  a clear error in Load, never a stand-in.
- **GPU work on the GPU, CPU work on the CPU, as the winner did.** No training. No timed runs. No
  `tools/runq` runs.
- **Shared folder:** other workers edit their own files in the same folder at the same time. Never touch,
  revert, format or "fix" a file that is not yours, even if it breaks your build: if your build fails in
  another worker's file, wait 2 minutes and build again (up to 10 times), then report it. Never run
  `git checkout`, `git stash`, `git reset`, `git clean` or any command that changes other files.
- **Builds:** use your OWN build folder `build-<step>` (e.g. `build-s3`), never `build/`. Configure once:
  write a .bat (with Python, to avoid shell escaping) that calls
  `"C:\Program Files\Microsoft Visual Studio\2022\Community\VC\Auxiliary\Build\vcvars64.bat"`, then
  `cmake -S . -B build-<step> -G Ninja -DCMAKE_BUILD_TYPE=Release -DFETCHCONTENT_SOURCE_DIR_RAYLIB=C:/Users/Gica/Github_Clones/NOSP-/build/_deps/raylib-src`
  then `cmake --build build-<step> --target nosp_app -j 4` (only that target; -j 4 so the owner's machine stays
  usable). Re-run only the build line after edits.
- **Pictures (owner's rule: every run that draws gets screenshots, read and checked):**
  `python tools/runq/pictures.py grab --exe build-<step>/bin/nosp_app.exe --args-json "[\"--winners\",\"S40\",\"--feature\",\"<ID>\"]" --out .ignore/benchmark_results/app_feature_<ID>/S40 --count 2 --wait 120 --prefix w`
  for S10, S40, S160; OPEN every PNG (Read tool) and check: the scene draws, nothing black, the panel numbers
  are plausible, and compare with the plain feature (`--feature plain`): the same view, fewer groups drawn.
  Keep app windows short (`--smoke 120` for smoke runs); the owner is working on the machine.
- Never search the whole drive. Stop every background shell you start. Do not commit or push (the main session
  commits). Leave your build folder; the main session removes it.

## Report (under 350 words)

Files added/changed (line counts); the same-answers check and its numbers; smoke results (S10/S40/S160:
load time, kept objects, groups or casters, decide us, GPU us); the pictures you opened and what they showed;
where your port differs from the winner's code and why; anything not done.
