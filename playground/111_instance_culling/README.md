# Idea 111 - per-instance culling of many copies of one mesh (extends idea 37)

**Status:** PLANNED, implementation only; gate proposed; not built, not run.

The gate is PROPOSED 2026-11-13 and must be confirmed by the owner before any run (plan section 2). The C++ tool is a draft: it is not built, the GPU timer, the OBJ loader and the `--labels` mode are TODO(main session). The per-instance network is not trained; the train stage ends the run INCOMPLETE until it is wired to idea 100's trainer.

**Idea:** one mesh drawn many times (trees, rocks, crowds). A small network reads the camera position and says, per instance, whether it is surely visible (drawn with no test) or surely hidden (dropped with no test). Only the unsure instances get the CPU bounding-sphere frustum test. The baseline is that test on every instance, then the same instanced draw.

- **Plan:** [`plan_instance_culling.md`](../../.ignore/implementation/plan_instance_culling.md)
- **Flow:** [`scripts/run_flow.py`](./scripts/run_flow.py) (stages: source, tool, data, train, timing, score, summary)
- **Core:** [`scripts/instance_culling_core.py`](./scripts/instance_culling_core.py) (gate, `split_*` synthetic layout with fixed seeds, frustum, threshold band, per-view rule, statistics, CSV checks)
- **Tool:** [`cpp/`](./cpp) (`build_tool.bat` builds `build-variants/x111`)
- **Config:** [`configs/instance_culling.json`](./configs/instance_culling.json) (pins empty)
- **Tests:** [`tests/test_instance_culling.py`](./tests/test_instance_culling.py) (pure tests only)
- **Runner:** `run_all.bat [--quick | --list]`

Reused by path, not copied: idea 96's flow (meshes, idea 95's configs), idea 100's camera features and trainer, idea 93's pooled core, idea 92's tool and timing recipe, idea 80's order rule, the engine's `gate_spec`.

Open items are the `TODO(main session)` markers in the files: the GPU timer, the OBJ loader, the `--labels` mode, the trainer wiring, idea 89's cap views in place of the synthetic orbit, and the renderer string in the CSV header.
