# Five-Baseline Benchmark Report: View-Conditioned Parameter Predictor

Evaluated across 10 held-out camera viewpoints on diagonal-band geometry.

| Baseline | Traversal Cost (Mean) | vs AA-SAH | vs PCA | Beats Rate |
|---|---:|---:|---:|---:|
| **1. AA-SAH** | 235.547 | 1.000 | 0.863 | - |
| **2. Median Split** | 288.050 | 1.223 | 1.055 | - |
| **3. PCA-Oriented** | 273.085 | 1.159 | 1.000 | - |
| **4. Exhaustive Search (Oracle)** | 230.835 | 0.980 | 0.845 | 100.0% |
| **5. NOSP Neural Proposal** | **248.338** | **1.0543** | **0.9094** | **90.0%** |

- Inference latency: **5.09 µs** (< 100 µs target).
- NOSP vs AA-SAH cost ratio: **1.0543** (lower is better).
- NOSP vs PCA cost ratio: **0.9094**.
