# Learned impostor visibility: questions for the owner (options file)

Status: options only. Nothing built, run or changed. For the main session to ask the owner by multiple choice (todo entry `learned-impostor-visibility`, owner question 2026-11-17).

Context in one paragraph: the todo entry asks for a learned visibility set over impostor cells, checked with a depth pyramid. Since then the owner fixed a direction for idea 149 (GPU-resident visibility, four variants, see `.ignore/implementation/` and `playground/149_gpu_resident_visibility/`). Idea 149 is the nearest sibling. Idea 79 (imposter buckets) is closed: it was superseded by idea 89, which FAILED.

Correction to the todo entry: it says a Hi-Z pyramid is missing. It is not. Idea 149's tool already builds one (`playground/149_gpu_resident_visibility/configs/gpu_resident_visibility.json`: `hiz_base` 512, `hiz_levels` 4), and its pre-check times it (about 10.6 microseconds per frame at T100k). Real billboard impostors are also absent: no file in `playground/` has a billboard or impostor render path (idea 79 spells it "imposter" and was never built as one).

---

## Question 1: separate idea, or part of idea 149?

Ask: Is this still its own idea, or a variant of idea 149?

Options:
- **(recommended) Variant of 149, own folder.** A new folder that reads 149's cache, network and pyramid code and adds only the impostor step. It is a new variant, so it keeps the one-folder rule.
- **Separate idea.** Its own design, its own gate, and its own tool. More work, and it repeats 149's pyramid and network.
- **Drop it.** Leave it to 149 alone. Choose this if 149's full run shows no room for far-object stand-ins.

What impostors would add that 149 does not have: 149 only removes hidden parts of one mesh and draws the rest exactly. Impostors would replace whole far objects with a cheaper stand-in. That changes the picture, so it is a lossy step. Holes would then count as errors in the picture, not only as extra draws.

Evidence:
- `playground/149_gpu_resident_visibility/precheck/precheck.md`: the cull share of the frame is 76.2 %, 57.2 % and 46.0 % at T100k, T250k and T500k.
- `playground/149_gpu_resident_visibility/scripts/run_flow.py` and `scripts/visibility_core.py` already hold the cache, the network and the pyramid tests.
- `playground/79_view_culled_imposter_buckets/README.md`: closed 2026-11-18; the design was superseded by idea 89, which FAILED (`playground/89_view_culled_closed_meshes/`).

## Question 2: which scene?

Ask: Which scene does the impostor test use?

Options:
- **(recommended) New many-object scene.** Many objects, built like idea 111's instance scene. Impostors only make sense with many objects.
- **The existing 9 merged meshes.** Each tier is one object per mesh. Impostors would only split one object into parts, which 149 already does.
- **Both.** The 9 merged meshes as the single-object check, and a many-object scene as the target.

What the repo has: the only many-object scene is idea 111's instance scene, 1024 copies of one mesh per mesh, placed by `split_scene` (`playground/111_instance_culling/README.md`, PASS 2026-11-15). The 9 merged meshes come from idea 96 (`playground/96_occlusion_size_tiers_all_meshes/README.md`, PASS 2026-11-13). Each one is a single merged object, so the scene does not fit impostors as it is.

Evidence:
- `playground/111_instance_culling/README.md`: `split_scene`, 1024 instances per mesh.
- `playground/96_occlusion_size_tiers_all_meshes/README.md`: 9 merged meshes in three tiers.
- `playground/149_gpu_resident_visibility/configs/gpu_resident_visibility.json`: `quick_mesh` T100k_1, one mesh per tier.

## Question 3: what is an impostor here?

Ask: What does an impostor draw?

Options:
- **(recommended) Culling proxy only.** One bounding volume per object is tested first. The picture stays exact, and no stand-in is drawn. Cheapest, and it does not create holes.
- **Billboard texture per group.** A texture rendered once per group and per view cell, then drawn flat. Most saving on far views, but it needs a new render-to-texture pass and loses exact shape. Not in the repo.
- **Low-detail mesh.** A simpler copy of each object, drawn in place of the full one. Needs a mesh simplifier, which the repo does not have.

Why the culling proxy first: the owner's standing rule is that holes are never pass or fail, so a lossy stand-in should earn its place by a measured saving. The proxy route tests that without changing the picture.

Evidence:
- `playground/111_instance_culling/README.md`: per-instance bounding-sphere frustum test, already a culling proxy.
- No billboard or low-detail path exists under `playground/` (search of all README files, 2026-11-18).

## Question 4: what does the network do?

Ask: What does the network predict, and where does it run?

Options:
- **(recommended) Small GPU MLP per cell mask.** Three layers of 32 to 64 units, weights on the GPU, input is the camera pose. It is the same design as the paste's variant B and as idea 149's network. Its inference runs on the GPU as a compute pass.
- **Wider MLP, 3 x 256.** The width used by idea 100 and idea 123. More accurate, but more work per frame; idea 100 runs it on the CPU, which the owner's rule now forbids for live use.
- **Table lookup, no network.** A table keyed by direction and distance, like idea 145's table. Cheapest, with no learning; it is the baseline a network must beat.

Owner's rules that apply: network work on the GPU, including live inference (`playground/PLAYGROUND_RULES.md` section 14). Every cost counts inside the gate.

Evidence:
- `playground/100_occlusion_node_pruning/README.md`: 3 x 256 MLP, inference on the CPU, 80 to 370 microseconds per view.
- `playground/123_occlusion_gpu_driven_culling/README.md`: the same network moved to a compute shader on the GPU (proposed, not run).
- `playground/PLAYGROUND_RULES.md` section 14: training and build-time inference on the GPU.

## Question 5: which baseline must it beat?

Ask: Which baseline does the impostor arm have to beat?

Options:
- **(recommended) Faster of the live GPU culls and one whole draw.** Per tier, the better of the three live culls (frustum, back-face, occlusion with the pyramid) and drawing the whole mesh in one call. This is the honest bar.
- **Live GPU culls only.** Beats the current engine path, but leaves the whole-mesh draw out. Easier to pass, and misleading.
- **Per-instance CPU frustum test.** The baseline of idea 111. Only fits a many-object scene.

Evidence:
- `playground/149_gpu_resident_visibility/precheck/precheck.md`: live baseline frame 43.11 microseconds at T100k; one whole-mesh draw 12.03 microseconds, which is 72.1 % faster. At T250k the whole draw is 48.0 % faster, at T500k 23.6 % faster.
- So a large part of the saving comes from not culling at all. Any impostor arm has to beat that single draw, not only the live culls.
- `playground/145_table_vs_live_occlusion/` and `playground/125_occlusion_live_cache_rebuilt/`: both PASS 2026-11-17, and they are the live-path bar for a cached answer.

## Question 6: build now, or wait for idea 149's result?

Ask: Should this be built now, or after idea 149's full run?

Options:
- **(recommended) Wait for 149's full run.** Its gate is still PROPOSED and not declared (`configs/gpu_resident_visibility.json`, `gate.declared` false). Its result sets the room and the network that impostors would reuse.
- **Build a variant now, do not run.** Write the folder, the tool and the tests now, and run it after 149 is decided. Costs time, and the design may change.
- **Build and run now.** Only if the owner accepts a separate, earlier gate. Highest risk; the pre-check comes first in any case.

Evidence:
- `playground/149_gpu_resident_visibility/configs/gpu_resident_visibility.json`: gate PROPOSED, `declared` false, the run stays INCOMPLETE until the owner fixes it.
- `playground/PLAYGROUND_RULES.md` section 13 and the standing rule: no idea runs with under 2 % room; a pre-check comes before any build.

---

## Recommended path (main session's own call)

1. Make it a variant of idea 149 in its own folder, reading 149's code.
2. Use a new many-object scene built from idea 111's instance scene.
3. Start with the culling proxy only, so the picture stays exact.
4. Use a small GPU MLP, reusing 149's network, and measure the room first.
5. Wait for 149's full run and its declared gate before any build; the baseline is the faster of the live culls and one whole draw.
