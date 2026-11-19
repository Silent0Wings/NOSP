# Triggering and Running Model Training Purely from C++

> **Context**: Architectural extension for triggering and executing neural spatial partition training directly within the C++ / Raylib engine.

---

## 1. Overview & Strategy Selection

You can trigger and even run model training purely from C++. The optimal workflow depends on whether you require **native C++ training (no Python runtime at all)** or a **C++ application that launches an offline training process** when a performance condition is met.

For NOSP (low-dimensional camera pose $\to$ spatial split decision, MLP with Fourier feature mapping), the practical approaches are ranked below.

---

## 2. Approach 1: Native C++ Training with LibTorch (PyTorch C++ Frontend)

LibTorch is the closest approach to "pure C++" while maintaining the PyTorch ecosystem semantics (autograd, modular layers, optimizers).

### 2.1. Complete Architecture Definition (`torch::nn::Module`)

```cpp
#include <torch/torch.h>

// Fourier Feature Positional Encoder Layer
struct FourierEncoderImpl : torch::nn::Module {
    int num_bands;
    torch::Tensor freq_bands;

    FourierEncoderImpl(int bands = 6) : num_bands(bands) {
        freq_bands = register_buffer("freq_bands", 
            torch::pow(2.0, torch::arange(0, bands, torch::kFloat32)) * M_PI);
    }

    torch::Tensor forward(torch::Tensor x) {
        // x shape: [B, D] (e.g. 7: pos_x, pos_y, pos_z, quat_w, quat_x, quat_y, quat_z)
        // Expand: [B, D, 1] * [1, 1, num_bands] -> [B, D, num_bands]
        auto x_expanded = x.unsqueeze(-1) * freq_bands.view({1, 1, -1});
        auto sin_feat = torch::sin(x_expanded).flatten(1);
        auto cos_feat = torch::cos(x_expanded).flatten(1);
        return torch::cat({x, sin_feat, cos_feat}, /*dim=*/1);
    }
};
TORCH_MODULE(FourierEncoder);

// Dual-Head Spatial Split Network
struct SpatialSplitNetImpl : torch::nn::Module {
    FourierEncoder encoder{nullptr};
    torch::nn::Sequential backbone{nullptr};
    torch::nn::Linear axis_head{nullptr};
    torch::nn::Linear offset_head{nullptr};

    SpatialSplitNetImpl(int in_dim = 7, int bands = 6, int hidden_dim = 256) {
        encoder = register_module("encoder", FourierEncoder(bands));
        int encoded_dim = in_dim + 2 * in_dim * bands;

        backbone = register_module("backbone", torch::nn::Sequential(
            torch::nn::Linear(encoded_dim, hidden_dim),
            torch::nn::GELU(),
            torch::nn::Linear(hidden_dim, hidden_dim),
            torch::nn::GELU(),
            torch::nn::Linear(hidden_dim, hidden_dim),
            torch::nn::GELU(),
            torch::nn::Linear(hidden_dim, hidden_dim),
            torch::nn::GELU()
        ));

        // Head 1: Axis Classification ({X, Y, Z} -> 3 logits)
        axis_head = register_module("axis_head", torch::nn::Linear(hidden_dim, 3));
        
        // Head 2: Plane Offset Regression ([0, 1] bounded split position)
        offset_head = register_module("offset_head", torch::nn::Linear(hidden_dim, 1));
    }

    std::pair<torch::Tensor, torch::Tensor> forward(torch::Tensor pose) {
        auto feat = encoder->forward(pose);
        auto latent = backbone->forward(feat);
        
        auto axis_logits = axis_head->forward(latent);
        auto offset = torch::sigmoid(offset_head->forward(latent));
        
        return {axis_logits, offset};
    }
};
TORCH_MODULE(SpatialSplitNet);
```

---

### 2.2. Native C++ Training Loop

```cpp
#include <iostream>

void TrainModelNative(
    SpatialSplitNet& model,
    torch::data::datasets::Dataset& dataset,
    int epochs = 50,
    float lr = 1e-3f,
    float w_cls = 1.0f,
    float w_reg = 2.0f)
{
    torch::optim::Adam optimizer(model->parameters(), torch::optim::AdamOptions(lr));
    auto data_loader = torch::data::make_data_loader(
        std::move(dataset),
        torch::data::DataLoaderOptions().batch_size(64).shuffle(true)
    );

    model->train();
    for (int epoch = 1; epoch <= epochs; ++epoch) {
        float epoch_loss = 0.0f;
        int batch_count = 0;

        for (auto& batch : *data_loader) {
            optimizer.zero_grad();

            auto poses = batch.data;          // [B, 7]
            auto targets_axis = batch.target.select(1, 0).to(torch::kLong); // [B] class 0,1,2
            auto targets_offset = batch.target.select(1, 1).unsqueeze(-1);  // [B, 1]

            auto [pred_axis, pred_offset] = model->forward(poses);

            // Multi-task Loss: Cross Entropy on Axis + Smooth L1 on Offset
            auto loss_cls = torch::nn::functional::cross_entropy(pred_axis, targets_axis);
            auto loss_reg = torch::nn::functional::smooth_l1_loss(pred_offset, targets_offset);
            auto total_loss = w_cls * loss_cls + w_reg * loss_reg;

            total_loss.backward();
            optimizer.step();

            epoch_loss += total_loss.item<float>();
            batch_count++;
        }

        if (epoch % 10 == 0 || epoch == epochs) {
            std::cout << "[Epoch " << epoch << "/" << epochs 
                      << "] Loss: " << (epoch_loss / batch_count) << "\n";
        }
    }
}
```

---

### 2.3. Checkpointing & Model Export

```cpp
// Save checkpoint
torch::save(model, "assets/neural/nosp_model1_checkpoint.pt");

// Load checkpoint for inference or continued training
torch::load(model, "assets/neural/nosp_model1_checkpoint.pt");

// Export to TorchScript / ONNX format for zero-overhead inference
model->eval();
torch::NoGradGuard no_grad;
auto dummy_input = torch::randn({1, 7});
auto traced_cell = torch::jit::trace(model, dummy_input);
traced_cell.save("assets/neural/nosp_model1_traced.pt");
```

---

### 2.4. Triggering from Renderer / Telemetry Loop

The training pipeline can be invoked automatically by the renderer when specific telemetry conditions are satisfied:

```cpp
struct TrainTriggerConfig {
    std::size_t min_new_samples = 1000;
    float max_allowed_cost_divergence = 0.25f; // 25% degradation triggers retrain
    bool background_thread = true;
};

void check_and_trigger_training(
    const std::string& dataset_path,
    const TrainTriggerConfig& cfg,
    std::size_t accumulated_samples,
    float current_cost_divergence)
{
    if (accumulated_samples >= cfg.min_new_samples || 
        current_cost_divergence > cfg.max_allowed_cost_divergence) 
    {
        std::cout << "[NOSP Engine] Retraining triggered! Samples: " 
                  << accumulated_samples << ", Divergence: " << current_cost_divergence << "\n";
        
        if (cfg.background_thread) {
            std::thread([=]() {
                train_split_net(dataset_path, cfg);
            }).detach();
        } else {
            train_split_net(dataset_path, cfg);
        }
    }
}
```

#### Pros:
- **100% Native C++**: Once LibTorch is integrated, no Python runtime or external process launching is required.
- **Autograd & Optimizer Parity**: Identical autograd and optimizer semantics to PyTorch.
- **Continuous Learning**: Model can be retrained or fine-tuned on newly discovered camera viewpoints dynamically.

#### Cons:
- LibTorch binaries are large (~200MB+).
- C++ data loading pipelines require more boilerplate than Python PyTorch.

---

## 3. Approach 2: ONNX Runtime Training (C++ API)

For applications already utilizing **ONNX Runtime** for inference (as configured in `external/onnxruntime/`):
- ONNX Runtime provides an official C/C++ Training API (`onnxruntime_training_c_api.h`).
- Operates on pre-generated training artifacts (`training_model.onnx`, `eval_model.onnx`, `optimizer_model.onnx`, `checkpoint`).
- Can execute forward, backward, optimizer step, and checkpoint export through `Ort::TrainingSession`.

---

## 4. Approach 3: Asynchronous Process Trigger (C++ App $\to$ Python Subprocess)

If minimizing runtime binary size is desired:
- C++ Engine dumps newly captured `(Pose, Slice)` pairs into a thread-safe CSV or binary buffer.
- When sample threshold is hit, C++ spawns offline Python trainer via non-blocking process launcher:
  ```cpp
  // Windows non-blocking process spawn
  std::system("python tools/training/train_model1.py --data assets/data/orbit_samples.csv --export assets/neural/nosp_model1.onnx &");
  ```
- Hot-swaps the new `.onnx` model inside `OnnxRuntimeBridge` once the file timestamp changes.

> **Implementation note (2026-11-09):** the engine does not call `std::system`. It spawns the trainer with `nosp::neural::ProcessLauncher` (`include/nosp/neural/ProcessLauncher.hpp`: non-blocking, `CreateProcessW` on Windows, `posix_spawn` elsewhere). `RetrainCoordinator` and `DriftMonitor` (`RetrainCoordinator.hpp`, `RetrainTrigger.hpp`) decide when to retrain, and `ModelHotReload.hpp` swaps the new model in. The `std::system` line above is an illustration only. The paths in it (`assets/data/orbit_samples.csv`, `nosp_model1.onnx`) are examples, not files in the repo.

---

## 5. References & Documentation

1. [PyTorch C++ Frontend Official Tutorial](https://docs.pytorch.org/tutorials/advanced/cpp_frontend.html)
2. [Machine Learning with C++ (Number Analytics)](https://www.numberanalytics.com/blog/machine-learning-cpp)
3. [From PyTorch to LibTorch: Tips and Tricks](https://www.crim.ca/en/blogue/from-pytorch-to-libtorch-tips-and-tricks/)
4. [Embed PyTorch Model Trained in Python](https://naveenmarthala.substack.com/p/embed-pytorch-model-trained-in-python)
5. [C++ Artificial Intelligence Guide (CodeZup)](https://codezup.com/c-artificial-intelligence-guide/)
6. [GPTlite-cpp (LibTorch Minimal Implementations)](https://brunomaga.github.io/GPTlite-cpp)
7. [Automated Retraining Updates in Production (APXML)](https://apxml.com/courses/monitoring-managing-ml-models-production/chapter-4-automated-retraining-updates/practice-automated-retraining-trigger)
8. [How to Train Models in Azure ML (Microsoft Learn)](https://learn.microsoft.com/en-us/azure/machine-learning/how-to-train-model?view=azureml-api-2)
9. [Automated Retraining Triggers (Microsoft Learn)](https://learn.microsoft.com/en-us/azure/machine-learning/how-to-train-with-ui?view=azureml-api-2)
10. [ONNX Runtime Training C/C++ API Documentation](https://onnxruntime.ai/docs/api/c/training_c_cpp_api.html)
11. [Simplify C++ ML Guide](https://www.simplifycpp.org/?id=a0406)
12. [Training in C++ using PyTorch TorchScript Models (PyTorch Discuss)](https://discuss.pytorch.org/t/how-can-i-train-in-c-using-a-pytorch-torchscript-model/109384)
13. [DeepWiki: PyTorch C++ Model Building & Training](https://deepwiki.com/pytorch/examples/8.1-c++-model-building-and-training)
14. [Difference Between Model Training in PyTorch and LibTorch (StackOverflow)](https://stackoverflow.com/questions/77075515/difference-between-model-training-in-pytorch-and-libtorch)
15. [Retraining Triggers & Drift Detection](https://apxml.com/courses/monitoring-managing-ml-models-production/chapter-4-automated-retraining-updates/retraining-triggers)
