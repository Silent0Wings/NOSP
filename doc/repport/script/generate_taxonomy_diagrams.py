"""
Generate Dataset Collection Pipeline and Model Taxonomy PlantUML diagrams.
"""
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
OUT_DIR = ROOT / "doc" / "repport" / "diagrams"
OUT_DIR.mkdir(parents=True, exist_ok=True)
JAR_PATH = ROOT / ".agents" / "skills" / "plantuml" / "plantuml-mit-1.2026.5.jar"

THEME = """
!theme plain
skinparam backgroundColor #FFFFFF
skinparam defaultFontName "Segoe UI", Arial, sans-serif
skinparam defaultFontSize 11
skinparam roundCorner 8
skinparam shadowing false
skinparam package {
    BorderColor #334155
    BackgroundColor #F8FAFC
    FontSize 12
    FontStyle bold
}
skinparam rectangle {
    BorderColor #0284C7
    BackgroundColor #F0F9FF
    FontSize 11
}
skinparam card {
    BorderColor #64748B
    BackgroundColor #FFFFFF
}
skinparam arrow {
    Color #0284C7
    FontColor #334155
    FontSize 10
}
skinparam note {
    BorderColor #D97706
    BackgroundColor #FEF3C7
    FontSize 10
}
"""

puml_data = f"""@startuml
{THEME}
title NOSP Dataset Collection Pipeline & Schema Specification
footer NOSP Engine Architecture • Data Collection & Binary Contracts • doc/repport/repport_1.tex

left to right direction

package "1. Canonical 3D Geometries" as Geom #FEF2F2 {{
    rectangle "Stanford Bunny (bunny.obj.txt)\\n- 2,503 vertices · 4,968 triangles\\n- Primary non-convex organic benchmark" as Bunny #FEE2E2
    rectangle "Elongated Diagonal Beam\\n- Built for free-oriented cuts\\n- Tests oblique split advantages" as Beam #FEE2E2
    rectangle "Stacked Plates\\n- High depth complexity\\n- Stresses view-depth slicing" as Plates #FEE2E2
}}

package "2. Concentric Orbit Viewpoint Sampling" as Rig #F0FDF4 {{
    rectangle "Concentric Onion Shells\\nR in {{0.4R₀, 0.6R₀, 1.0R₀, 2.0R₀, 4.0R₀, 8.0R₀}}" as Shells #DCFCE7
    rectangle "Fibonacci Sphere Lattice\\n+ Annealed Repulsion Relaxation\\n(N = 48 to 192 views per shell)" as Lattice #DCFCE7
    rectangle "Camera Frustum Ray Grid\\n(16x16 to 64x64 rays cast per viewpoint)" as Rays #BBF7D0
    Shells -down-> Lattice
    Lattice -down-> Rays
}}

package "3. Oracle Evaluation & Ground Truth Scoring" as Oracle #EFF6FF {{
    rectangle "Candidate Sweep (153 to 172 cuts)\\n- 3 World Axes x 51 Offsets\\n- 19 View-Depth Slabs\\n- Free Oblique Geodesic Normals" as Sweep #DBEAFE
    rectangle "Ray Traversal Cost Accounting\\nC_cand vs Unconstrained C_SAH\\nGain Retention: ρ = (C_SAH - C_held)/(C_SAH - C_opt)" as Cost #BFDBFE
    Sweep -down-> Cost
}}

package "4. Binary Dataset Storage (NOSPDS v2)" as Storage #FAF5FF {{
    rectangle "Packed Record (684 bytes)\\n- 7D Pose [x, y, z, qx, qy, qz, qw] + FOV (36B)\\n- Oracle Best Split (Axis + Offset) (12B)\\n- Full Candidate Cost Vector C_k (612B)\\n- Retention Advantage ρ and Valid Masks" as Record #F3E8FF
    rectangle "Standardized Research Datasets:\\n• Single-Distance Orbit (R = 1.0R₀, 192 views)\\n• Multi-Distance Onion (6 Shells, 1152 views)\\n• Continuous 60Hz Fly-Through Trajectories" as Sets #E9D5FF
    Record -down-> Sets
}}

Geom -right-> Rig : bounds & centers
Rig -right-> Oracle : pose & rays
Oracle -right-> Storage : ground truth labels

@enduml
"""

puml_models = f"""@startuml
{THEME}
title NOSP Model Architecture Taxonomy: Five Neural Training Categories
footer NOSP Engine Architecture • Model Classification & Contracts • doc/repport/repport_1.tex

top to bottom direction

package "Category 1: Model 1 Generalizers (Continuous Viewpoint Mapping)" as Cat1 #EFF6FF {{
    rectangle "Input: 7D Camera Pose p(t) on S²" as In1 #DBEAFE
    rectangle "Architecture: Multi-Layer Perceptron (MLP) / ResNet\\nSinusoidal Harmonic Position Encoding" as Arch1 #BFDBFE
    rectangle "Output: Optimal Continuous Split (Normal n in S² + Offset d)\\n• nosp_model1_general.onnx • nosp_camframe.onnx • nosp_free_oriented.onnx" as Out1 #93C5FD
    In1 -right-> Arch1
    Arch1 -right-> Out1
}}

package "Category 2: Model 2 Learned LUTs (High-Frequency Trajectory Memorizers)" as Cat2 #F0FDF4 {{
    rectangle "Input: Scripted Camera Pose (Cutscenes / Tours)" as In2 #DCFCE7
    rectangle "Architecture: Ultra-Compact Memorizer MLP / Hash-Grid\\nParam Count < 45 KB, Loss: Cost-Aware Softmax" as Arch2 #BBF7D0
    rectangle "Output: Exact Oracle Split Reproduction (100% Path Accuracy)\\nSub-16 µs CPU Execution • nosp_model2_lut.onnx" as Out2 #86EFAC
    In2 -right-> Arch2
    Arch2 -right-> Out2
}}

package "Category 3: Partitioner Arbiters (Dynamic Structure Selection)" as Cat3 #FEF2F2 {{
    rectangle "Input: Viewpoint Pose + Workload (Ray vs Cull)" as In3 #FEE2E2
    rectangle "Architecture: Multi-Class Structure Classifier Head\\nSelects: BVH vs Octree vs UniformGrid vs NOSP" as Arch3 #FECACA
    rectangle "Output: Discrete Acceleration Backend per Scene / K³ Chunk\\n• nosp_gradient_wholeview.onnx • nosp_gradient_chunks.onnx" as Out3 #FCA5A5
    In3 -right-> Arch3
    Arch3 -right-> Out3
}}

package "Category 4: Parameter Predictors (Continuous Partitioner Proposals)" as Cat4 #FFFBEB {{
    rectangle "Input: Camera Pose + Shell Distance R" as In4 #FEF3C7
    rectangle "Architecture: Builder Hyperparameter Regression MLP\\nWraps Deterministic C++ Partition Builders" as Arch4 #FDE68A
    rectangle "Output: Hyperparameter Vector θ = {{CellSize, LeafCapacity, Bias}}\\n6.37 µs Latency, Beats Static PCA Baseline • nosp_param_predictor.onnx" as Out4 #FCD34D
    In4 -right-> Arch4
    Arch4 -right-> Out4
}}

package "Category 5: Onion Validity Gating (Operational Inference Optimization)" as Cat5 #FAF5FF {{
    rectangle "Input: Runtime Trajectory Tracking p(t)" as In5 #F3E8FF
    rectangle "Architecture: 16-Bin Anisotropic Polar Radar Gate (r*(θ), β*(θ))\\nConformal Quantile Threshold Calibration (ρ >= 0.97)" as Arch5 #E9D5FF
    rectangle "Output: Runtime Decision: CACHE_HIT (Skip Infer, Reuse Partition, 0 µs)\\nCACHE_MISS (Trigger ONNX Inference + Speculative Prefetch)" as Out5 #D8B4FE
    In5 -right-> Arch5
    Arch5 -right-> Out5
}}

Cat1 -[hidden]down-> Cat2
Cat2 -[hidden]down-> Cat3
Cat3 -[hidden]down-> Cat4
Cat4 -[hidden]down-> Cat5

@enduml
"""

def main():
    p1 = OUT_DIR / "dataset_collection_pipeline.puml"
    p2 = OUT_DIR / "model_taxonomy_categories.puml"
    p1.write_text(puml_data, encoding="utf-8")
    p2.write_text(puml_models, encoding="utf-8")
    print("Wrote PUML files.")

    cmd = ["java", "-jar", str(JAR_PATH), "-png", "--threads", "auto", str(p1), str(p2)]
    subprocess.run(cmd, check=True)
    print("Rendered both diagrams successfully!")

if __name__ == "__main__":
    main()
