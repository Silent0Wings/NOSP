# Model Architecture & C++ Training Specification

This directory contains the architecture design, evaluation matrix, and native C++ training pipelines for the NOSP neural models.

---

### Core Documents

1. [model_architecture.md](file:///c:/Users/silent/Github/NOSP-/.ignore/Model%20architecture/model_architecture.md)
   - **Recommendation**: Fourier-encoded MLP with dual classification + regression heads
   - **Formulation**: Mathematical definition of input pose mapping and frequency expansion
   - **Comparison Matrix**: Evaluation against RNNs, Transformers, GNNs, and Hierarchical nets
   - **Tree Slicing & Loss**: Non-unique ground truth handling with cost-based surrogate loss (SAH)
   - **Academic Citations**: CVPR 2024, NeRF continuous pose, and spatial hierarchy literature

2. [cpp_training_pipeline.md](file:///c:/Users/silent/Github/NOSP-/.ignore/Model%20architecture/cpp_training_pipeline.md)
   - **Triggering from C++**: Methods for initiating model training dynamically from the renderer
   - **Option 1: LibTorch (PyTorch C++)**: Complete C++ implementation of `FourierEncoderImpl`, `SpatialSplitNetImpl`, Adam optimizer training loop, and checkpointing
   - **Option 2: ONNX Runtime Training**: C/C++ training API using pre-compiled training artifacts
   - **Option 3: Subprocess Trigger**: Asynchronous C++ process trigger running offline Python training
   - **Retraining Criteria**: Sample collection limits and telemetry cost-divergence thresholding
   - **References**: 15 authoritative references for C++ machine learning and automated retraining
