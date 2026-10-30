# DSB test fixtures

- `dsb_model_tiny.onnx`: a tiny Model D (hidden/depth from `scripts/model/dsb_model.py`), trained 150 epochs (seed 0) on a
  48-row synthetic `.nospdsb` whose labels depend only on the face one-hot (so each face gets a different forced root,
  alpha and leaf), exported with `scripts/model/export_dsb_onnx.py` (parity vs torch <= 1e-5 checked there).
- `dsb_tiny_scene_descriptors.bin`: the 6 x 35 float32 descriptors `RunSceneStart` computes for the hand-built scene in
  `test_dsb_scene_start.cpp` (dumped with `NOSP_DSB_DUMP_DESCRIPTORS=<path>`). The test fails if they drift (regenerate).
- `dsb_model_tiny_expected.txt`: Python/onnxruntime decode of the model on those descriptors (`face mode rootT alpha leaf`).
- `make_dsb_model_tiny.py`: regenerates all of the above (see its docstring for the 3 steps).
