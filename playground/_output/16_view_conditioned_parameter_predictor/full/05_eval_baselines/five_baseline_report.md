# Five-Baseline Benchmark Report: View-Conditioned Parameter Predictor

Evaluated across 30 held-out camera viewpoints on diagonal-band geometry.

| Baseline | Traversal Cost (Mean) | vs AA-SAH | vs PCA | Beats Rate |
|---|---:|---:|---:|---:|
| **1. AA-SAH** | 235.728 | 1.000 | 0.864 | - |
| **2. Median Split** | 288.050 | 1.222 | 1.056 | - |
| **3. PCA-Oriented** | 272.874 | 1.158 | 1.000 | - |
| **4. Exhaustive Search (Oracle)** | 230.013 | 0.976 | 0.843 | 100.0% |
| **5. NOSP Neural Proposal** | **233.587** | **0.9909** | **0.8560** | **96.7%** |

- Inference latency: **6.37 µs** (< 100 µs target).
- NOSP vs AA-SAH cost ratio: **0.9909** (lower is better).
- NOSP vs PCA cost ratio: **0.8560**.
