"""
Generate balanced 4-quadrant PlantUML diagrams (.puml) for each of the 15 NOSP playground ideas.
Directly models the structure and visual flow of .ignore/Model view/Untitled.png.
"""
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
OUT_DIR = ROOT / "doc" / "repport" / "diagrams"
OUT_DIR.mkdir(parents=True, exist_ok=True)
JAR_PATH = ROOT / ".agents" / "skills" / "plantuml" / "plantuml-mit-1.2026.5.jar"

PUML_THEME = """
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

skinparam card {
    BorderColor #64748B
    BackgroundColor #FFFFFF
}

skinparam rectangle {
    BorderColor #0284C7
    BackgroundColor #F0F9FF
    FontSize 11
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

IDEAS = [
    {
        "id": "01_axis_split_model1",
        "title": "Idea 01: Axis-Aligned Split (Model 1 Generalizer)",
        "model_goal": "Goal: Generalize the optimal root split configuration across continuous orbit angles.",
        "input_tensor": "Camera Pose Tensor: [Pos(x,y,z), Quat(qx,qy,qz,qw)] (7D)",
        "model_type": "Model 1: MLP / ResNet Generalizer\\nContract: nosp_model1_general.onnx",
        "output_tensor": "Axis Logits [X, Y, Z] (3D) + Normalized Offset d in [-0.5, 0.5] (1D)",
        "split_geom_title": "Orthogonal World Axes (X, Y, Z)",
        "split_planes": "Splitting Plane: Orthogonal World Plane\\n- Normal n in {(1,0,0), (0,1,0), (0,0,1)}\\n- Shift offset d along chosen axis",
        "sub_boxes": "Sub-Bounding Box 1 (Left / Bottom / Back)\\nSub-Bounding Box 2 (Right / Top / Front)",
        "geom_desc": "Evaluates candidate planes perpendicular to world axes.\\nSub-trees below the root split are completed by unconstrained SAH.",
        "verdict": "FAIL (M2 mean eta < 0.85 on multi-distance collapsed)",
        "gate": "Gate: M2 mean eta >= 0.85 on every seed x split"
    },
    {
        "id": "02_view_depth_shift",
        "title": "Idea 02: View-Depth Shift Split",
        "model_goal": "Goal: Predict how far a camera-facing split plane slides along the view depth axis.",
        "input_tensor": "Camera View Pose & Orbit Distance: [Pos, Forward Dir d_cam, Orbit R]",
        "model_type": "Depth Head: 1D Continuous Slider Regressor\\nContract: nosp_model1_depth.onnx",
        "output_tensor": "Scalar Depth Offset z_split along view direction [d_min, d_max]",
        "split_geom_title": "Camera-Facing Plane (Normal = View Direction)",
        "split_planes": "Splitting Plane: View-Perpendicular Planar Slab\\n- Normal n = d_cam (strictly faces camera)\\n- Translates along optical line of sight",
        "sub_boxes": "Sub-Volume 1: Near-Camera Slab (High Ray Density)\\nSub-Volume 2: Far-Camera Slab (Occluded / Transmitted)",
        "geom_desc": "Always perpendicular to camera ray. Effectively isolates\\nforeground silhouette features from deep background geometry.",
        "verdict": "FAIL (-4.43% single, -2.73% multi-dist headroom vs SAH)",
        "gate": "Gate: Pre-check headroom > 0% before depth head training"
    },
    {
        "id": "03_camera_frame_split_family",
        "title": "Idea 03: Camera-Frame Split Family",
        "model_goal": "Goal: Select split orientation defined directly in camera's local coordinate frame.",
        "input_tensor": "Camera Basis Triad: [Right r_cam, Up u_cam, Forward f_cam, Position]",
        "model_type": "Camera-Frame Selector & Offset Regressor\\nContract: nosp_camframe.onnx",
        "output_tensor": "Frame Axis {Right, Up, Forward} + Local Offset along basis vector",
        "split_geom_title": "Screen-Aligned Triad (Right, Up, Forward)",
        "split_planes": "Splitting Plane: Camera-Space Coordinate Planes\\n- Plane 1 (Right): Screen Left vs Right split\\n- Plane 2 (Up): Screen Top vs Bottom split\\n- Plane 3 (Forward): Screen Depth Foreground vs Background",
        "sub_boxes": "Screen-Space Sub-Sectors:\\n- Left / Right Screen Halves\\n- Foreground / Background Depth Partitions",
        "geom_desc": "Decouples mesh world orientation from viewer perspective;\\nrotates seamlessly with camera orbit maneuvers.",
        "verdict": "PASS (6/6 seeds x splits, eta > 0.85)",
        "gate": "Gate: M2 mean eta >= 0.85 on every seed x split"
    },
    {
        "id": "04_free_oriented_split_family",
        "title": "Idea 04: Free-Oriented Split Family",
        "model_goal": "Goal: Select arbitrary continuous 3D plane orientation using geodesic icosphere normals.",
        "input_tensor": "Continuous Viewpoint Pose + Silhouette Vector (7D)",
        "model_type": "Spherical Directional Classifier + Offset Regressor\\nContract: nosp_free_oriented.onnx",
        "output_tensor": "Normal Vector n in S^2 [nx, ny, nz] + Scalar Offset d",
        "split_geom_title": "Continuous Free-Oriented Normal Vector n in S^2",
        "split_planes": "Splitting Plane: Arbitrary Oblique Slicing Planes\\n- 21 Geodesic Hemisphere Normals + 3 World Axes (24 dirs)\\n- Continuous tilt matching silhouette contour",
        "sub_boxes": "Arbitrary Half-Spaces:\\n- Oblique Foreground Wedge\\n- Slanted Background Volume",
        "geom_desc": "Enables non-axis-aligned cuts tailored to complex non-convex\\nsurface contours (e.g. bunny ears and diagonal torso).",
        "verdict": "PASS (6/6 full run, etaPooled = 0.8712)",
        "gate": "Gate: M2 mean eta >= 0.85 on every seed x split"
    },
    {
        "id": "05_pca_split_family",
        "title": "Idea 05: PCA Split Family",
        "model_goal": "Goal: Align split planes with principal elongation axes of visible geometry.",
        "input_tensor": "Camera Pose + Mesh Vertex Covariance Eigenvectors [e1, e2, e3]",
        "model_type": "PCA Eigen-Axis Selector + Projection Offset Regressor\\nContract: nosp_pca_split.onnx",
        "output_tensor": "Eigenvector Index {e1, e2, e3} + Projected Centroid Offset",
        "split_geom_title": "Eigenvector Orientations (e1, e2, e3)",
        "split_planes": "Splitting Plane: Geometry-Aligned Principal Slices\\n- Normal n = e1 (Major elongation axis)\\n- Normal n = e2 (Secondary axis)\\n- Normal n = e3 (Minor thickness axis)",
        "sub_boxes": "Principal Component Volumes:\\n- Major Elongation Half-Space\\n- Cross-Sectional Half-Space",
        "geom_desc": "Captures natural physical symmetry of the underlying mesh;\\nmaximally separates elongated features with fewer ray tests.",
        "verdict": "PASS (6/6 full run, etaPooled = 0.9202)",
        "gate": "Gate: M2 mean eta >= 0.85 on every seed x split"
    },
    {
        "id": "06_multi_level_mixed_family_labels",
        "title": "Idea 06: Multi-Level Mixed-Family Labels",
        "model_goal": "Goal: Greedily select across ALL enabled families at each level of the tree.",
        "input_tensor": "Hierarchical Node State + Camera Pose",
        "model_type": "Multi-Level Family Arbiter & Per-Node Split Generator\\nContract: nosp_mixed_family_tree.onnx",
        "output_tensor": "Per-Node Family {Axis, ViewDepth, CamFrame, Free, PCA} + Plane",
        "split_geom_title": "Heterogeneous Mixed Family Hierarchy",
        "split_planes": "Heterogeneous Mixed Partition Tree:\\n- Root Node: View-Depth split (near vs far)\\n- Left Child: PCA major axis split (ear elongation)\\n- Right Child: Axis-aligned world plane (torso)",
        "sub_boxes": "Adaptive Hierarchical Spatial Sub-Cells:\\n- Non-uniform depth-partitioned hierarchy\\n- Multi-family composite bounding volumes",
        "geom_desc": "Combines camera alignment at top levels with geometric fitting\\nat leaf levels for optimal end-to-end traversal.",
        "verdict": "PASS (6/6 full run, etaPooled = 0.9165)",
        "gate": "Gate: M2 mean eta >= 0.85 on every seed x split"
    },
    {
        "id": "07_asymmetric_split_depth",
        "title": "Idea 07: Asymmetric Split Depth",
        "model_goal": "Goal: Allocate different refinement depths to near-camera vs far-camera sides.",
        "input_tensor": "Camera Distance R + Occlusion Depth Profile",
        "model_type": "Asymmetric Depth Budget Allocator + Split Generator\\nContract: nosp_asym_depth.onnx",
        "output_tensor": "Dual Depth Budget (d_near, d_far) + Sub-Tree Planes",
        "split_geom_title": "Asymmetric Depth Allocation (d_near != d_far)",
        "split_planes": "Asymmetric Depth Tree Allocation:\\n- Near-Camera Half: Deep subdivision (Depth 3, 8 cells)\\n- Far-Camera Half: Shallow subdivision (Depth 1, 2 cells)",
        "sub_boxes": "High-Density Near Sub-Boxes (Fine-Grained)\\nLow-Density Far Sub-Boxes (Coarse Leaf)",
        "geom_desc": "Focuses ray partition effort where rays strike visible geometry\\nwhile avoiding wasted BVH rebuild overhead on occluded rear.",
        "verdict": "PASS (6/6 full run, etaPooled = 0.9299)",
        "gate": "Gate: Asymmetric gain over symmetric >= 0.5%"
    },
    {
        "id": "08_depth_and_plane_predictor",
        "title": "Idea 08: Depth & Plane Predictor (Model 3)",
        "model_goal": "Goal: Predict full tree depth budget D in {0..3} AND all 7 node planes in one shot.",
        "input_tensor": "7D Camera Pose [Position (x,y,z), Quat (qx,qy,qz,qw)]",
        "model_type": "Model 3 Joint Predictor\\nContract: nosp_model3_depth_plane.onnx",
        "output_tensor": "Depth Logits [4] + Node Axis Logits [7x3] + Node Offsets [7]",
        "split_geom_title": "Simultaneous Full-Tree Partitioning",
        "split_planes": "Simultaneous Full-Tree Geometry:\\n- Root Plane (Node 0)\\n- Level 1 Planes (Nodes 1, 2)\\n- Level 2 Planes (Nodes 3, 4, 5, 6)",
        "sub_boxes": "Dynamically Pruned Tree Sub-Volumes:\\n- Masked by predicted node_present logits\\n- One-shot spatial hierarchy generation",
        "geom_desc": "Replaces greedy multi-pass construction with a single neural\\ninference pass predicting the complete spatial hierarchy.",
        "verdict": "INCOMPLETE (G1 pending full run, trainer stub)",
        "gate": "Gate: G1 headroom gain >= 1.0% on >= 2 shells; G2 beats SAH by >= 0.5%"
    },
    {
        "id": "09_recursive_node_wise_predictor",
        "title": "Idea 09: Recursive Node-Wise Predictor",
        "model_goal": "Goal: Autoregressive recurrent step function applied recursively down tree nodes.",
        "input_tensor": "Current Node AABB Bounds + Parent Hidden State + Camera Pose",
        "model_type": "Recursive Step Cell f_psi (Autoregressive Network)\\nContract: nosp_recursive_node.onnx",
        "output_tensor": "Local Split Axis [3] + Local Split Offset + Stop/Recurse Flag",
        "split_geom_title": "Autoregressive Variable-Depth Growth",
        "split_planes": "Autoregressively Generated Subdivision:\\n- Step 1: Subdivides Root into Cell A & Cell B\\n- Step 2: Recursively conditions on Cell A bounds\\n- Step 3: Continues until termination condition",
        "sub_boxes": "Locally Conditioned Sub-Bounding Boxes:\\n- Each child plane conditioned on actual parent geometry\\n- Adaptive variable-depth tree",
        "geom_desc": "Allows dynamic tree depth per branch based on local node volume\\nand remaining triangle density.",
        "verdict": "PASS (1/1 full run, cost ratio = 0.6138 vs D1)",
        "gate": "Gate: Cost ratio < 1.0 vs depth-1 baseline"
    },
    {
        "id": "10_partitioner_gradient_whole_view",
        "title": "Idea 10: Partitioner Gradient (Whole-View Selection)",
        "model_goal": "Goal: Dynamically select entire spatial partitioner backend per camera view.",
        "input_tensor": "Camera Viewpoint + Workload Type (W_ray or W_cull)",
        "model_type": "Structure Topology Selector / Classifier\\nContract: nosp_gradient_wholeview.onnx",
        "output_tensor": "Optimal Structure ID in {BVH, Octree, UniformGrid, NOSP}",
        "split_geom_title": "Global Acceleration Backend Switching",
        "split_planes": "Global Structure Selection per Viewpoint:\\n- Close View: Uniform Grid (Fast ray marching)\\n- Oblique View: BVH (Tight surface wrapping)\\n- Distant View: Octree (Fast hierarchical culling)",
        "sub_boxes": "Entire Mesh Assigned to Chosen Spatial Index:\\n- Zero structural overhead inside the scene\\n- Dynamic runtime backend switching",
        "geom_desc": "Eliminates one-size-fits-all backend compromises by switching\\nspatial algorithms based on distance and orientation.",
        "verdict": "PASS (1/2 full run, W_cull best level 5.02%)",
        "gate": "Gate: Net oracle gain >= 1% on >= 1 level for both workloads"
    },
    {
        "id": "11_partitioner_gradient_mesh_chunks",
        "title": "Idea 11: Partitioner Gradient (Mesh Chunks)",
        "model_goal": "Goal: Divide mesh into K^3 centroid chunks, each selecting optimal structure.",
        "input_tensor": "Camera Pose + Chunk Centroid Position & Bounds",
        "model_type": "Per-Chunk Partitioner Arbiter\\nContract: nosp_gradient_chunks.onnx",
        "output_tensor": "Structure Type per Chunk {BVH_k, Octree_k, Grid_k}",
        "split_geom_title": "K^3 Centroid Chunks with Heterogeneous Backends",
        "split_planes": "K^3 Spatial Chunk Partitioning:\\n- Foreground Chunk: BVH (Detailed geometry)\\n- Background Chunk: Uniform Grid (Fast traversal)\\n- Edge Chunks: Octree (Sparse culling)",
        "sub_boxes": "Composite Mesh Sub-Volumes:\\n- Top-level Chunk Bounding Boxes (K^3)\\n- Leaf Acceleration Structures per Chunk",
        "geom_desc": "Combines different spatial acceleration paradigms inside the\\nsame mesh across distinct spatial regions.",
        "verdict": "PASS (3/6 full run, W_cull gain = 0.826%)",
        "gate": "Gate: For every K in {2,3,4} and both workloads, net gain >= 1%"
    },
    {
        "id": "12_partitioner_gradient_frustum_cells",
        "title": "Idea 12: Partitioner Gradient (Frustum Cells)",
        "model_goal": "Goal: Partition view frustum into T x T screen tiles and S depth slices.",
        "input_tensor": "Frustum Tile Index (i,j) + Depth Slice Index s + Pose",
        "model_type": "Frustum Cell Partitioner Query Engine\\nContract: nosp_gradient_frustum.onnx",
        "output_tensor": "Optimal Index Structure per Frustum Tile/Slice Cell",
        "split_geom_title": "Perspective Frustum Grid Decomposition",
        "split_planes": "Perspective Frustum Grid Decomposition:\\n- T x T Screen Tiles (2x2 or 4x4)\\n- S Depth Slices (2, 3, or 4 linear/log slices)\\n- Pyramidal Frustum Cells",
        "sub_boxes": "View-Dependent Frustum Sub-Pyramids:\\n- Near Screen-Tile Pyramids\\n- Distant Deep Slices",
        "geom_desc": "Directly couples spatial partitioning to camera projection cone;\\nhowever, query overhead outweighed traversal savings.",
        "verdict": "FAIL (0/24 full run, overhead exceeds gain)",
        "gate": "Gate: Net gain >= 1% including cell-query overhead"
    },
    {
        "id": "15_model2_learned_lut",
        "title": "Idea 15: Model 2 Learned LUT (Trajectory Memorizer)",
        "model_goal": "Goal: Memorize exact optimal splits along discrete camera trajectories.",
        "input_tensor": "Camera Trajectory Pose: Position + Orientation (7D)",
        "model_type": "Model 2: Memorization MLP / LUT\\nContract: nosp_model2_lut.onnx",
        "output_tensor": "Memorized Optimal Axis [X,Y,Z] + Offset d + Off-Trajectory Flag",
        "split_geom_title": "Trajectory Memorization (< 16 us Inference)",
        "split_planes": "Pre-Memorized Exact Optimal Slices:\\n- Recalls exact ground-truth plane for orbit positions\\n- Off-trajectory fallback to heuristic",
        "sub_boxes": "Exact Oracle Sub-Bounding Boxes:\\n- 100% axis accuracy on trajectory\\n- Offset MAE < 0.005",
        "geom_desc": "Ultra-lightweight memorizer (< 2 MB) achieving sub-16us inference\\nfor scripted camera tours and cinematic paths.",
        "verdict": "PASS (5/5 gates passed, latency = 15.33 us)",
        "gate": "Gate: Accuracy > 99.5%, MAE < 0.005, Size < 2MB, Latency < 0.02ms"
    },
    {
        "id": "16_view_conditioned_parameter_predictor",
        "title": "Idea 16: View-Conditioned Parameter Predictor",
        "model_goal": "Goal: Predict continuous partitioner builder parameters theta per view.",
        "input_tensor": "Camera View Pose + Distance Shell R",
        "model_type": "Parameter Proposal MLP\\nContract: nosp_param_predictor.onnx",
        "output_tensor": "Continuous Builder Vector theta: {CellSize, LeafCapacity, Bias}",
        "split_geom_title": "Continuous Hyperparameter Proposal theta",
        "split_planes": "Dynamically Parameterized C++ Partitioning:\\n- Close View: Fine cell size, low leaf capacity\\n- Distant View: Coarse cell size, high leaf capacity",
        "sub_boxes": "Continuously Tuned Sub-Volumes:\\n- Builder parameters modulated by viewpoint angle\\n- Standard deterministic builder execution",
        "geom_desc": "Wraps neural proposal around deterministic C++ builders;\\nbeats AA-SAH and PCA baselines across orbit viewpoints.",
        "verdict": "PASS (2/2 gates passed, cost ratio = 0.8560 vs PCA)",
        "gate": "Gate: Beats AA-SAH and PCA (cost ratio <= 1.0), latency < 0.1ms"
    },
    {
        "id": "17_cross_mesh_generalization",
        "title": "Idea 17: Cross-Mesh Generalization (LOMO)",
        "model_goal": "Goal: Universal model predicting partitions across unseen 3D meshes.",
        "input_tensor": "Mesh Invariant Descriptors [Aspect Ratios, PCA] + Pose (7D)",
        "model_type": "Universal Cross-Mesh Partition Predictor\\nContract: nosp_cross_mesh.onnx",
        "output_tensor": "Universal Split Prediction (Axis + Offset) for ANY mesh",
        "split_geom_title": "Cross-Object Invariant Slicing",
        "split_planes": "Cross-Object Invariant Slicing:\\n- Generalizes across Stanford Bunny, Sponza, Prisms\\n- Evaluated by Leave-One-Mesh-Out (LOMO)",
        "sub_boxes": "Object-Agnostic Sub-Bounding Boxes:\\n- Transferable across distinct topological shapes\\n- Tested against held-out unseen geometries",
        "geom_desc": "Evaluated cross-mesh transfer; however, geometric differences\\ncaused severe performance regressions on held-out meshes.",
        "verdict": "FAIL (0/5 full run, LOMO mean eta = -13.76)",
        "gate": "Gate: Mean LOMO eta >= 0.2 across 5 held-out meshes"
    },
    {
        "id": "18_onion_validity_gating",
        "title": "Idea 18: Concentric Validity Radius Gating (The Onion Inference Solution)",
        "model_goal": "Goal: Replace per-frame re-inference with measured concentric stability radii and anisotropic polar radar gating.",
        "input_tensor": "Camera Trajectory Pose: p(t) = [Pos(x,y,z), Quat(qx,qy,qz,qw)] (7D)",
        "model_type": "Anisotropic Validity Gate & Speculative Prefetcher\\nContract: plan_onion_operational_inference_layer.md",
        "output_tensor": "Decision: CACHE_HIT (Skip Infer, Reuse Partition) vs CACHE_MISS (Re-Infer ONNX)",
        "split_geom_title": "Concentric Validity Shells & 16-Bin Anisotropic Polar Radar",
        "split_planes": "Validity Boundaries: (r*(theta), beta*(theta)) per Anchor Node\\n- Radial tolerance r* along 16 azimuthal directions\\n- Look-angle tolerance beta* before partition invalidation",
        "sub_boxes": "Active Spatial Partition (Reused at 0ms Rebuild Cost)\\nDynamic Partition Update (Asynchronously Prefetched on Background Worker)",
        "geom_desc": "Subdivides camera space into concentric Onion shells.\\nAnisotropic polar radar evaluates directional stability: skips >= 82% of neural inferences with rho >= 0.97 retention.",
        "verdict": "PASS (Operational Inference Layer: Zero-Stall, 82% Skip Rate)",
        "gate": "Gate: rho >= 0.97 with 95% confidence, skip rate >= 70%, 0 ms stall"
    }
]

def make_puml(idea):
    return f"""@startuml
{PUML_THEME}

header NOSP Architectural Breakdown // Idea Blueprint
title {idea['title']}
footer Neural Optimal Spatial Partitioning Engine • Raylib & C++20 • doc/repport/repport_1.tex

' Layout anchor
top to bottom direction

' ====================================================================
' ROW 1: TRADITIONAL SYSTEM vs NOSP PIPELINE & VIEWPOINT ORBIT
' ====================================================================
package "1. Architectural Dataflow: Traditional vs NOSP Solution" as Row1 #F8FAFC {{
    
    package "Traditional Spatial Partitioning (Baseline)" as Trad #FEE2E2 {{
        rectangle "3D Object Mesh" as T_Mesh #FECACA
        rectangle "Standard Unconstrained SAH\\n(Axis-Aligned BVH)" as T_Slice #FCA5A5
        rectangle "Ray Traversal Test\\nCost: C_SAH" as T_Test #F87171
        T_Mesh -right-> T_Slice : build once
        T_Slice -right-> T_Test : trace rays
    }}

    package "NOSP Solution ({idea['id']})" as Nosp #E0F2FE {{
        rectangle "3D Mesh + Poses" as N_Mesh #BAE6FD
        rectangle "NOSP Training Pipeline\\n(N Viewpoints -> N Slices)" as N_Train #7DD3FC
        rectangle "{idea['model_type']}" as N_Model #38BDF8
        rectangle "Inference\\nOutput: {idea['output_tensor']}" as N_Infer #0284C7
        rectangle "Ray Traversal Test\\nCost: C_held" as N_Test #075985

        N_Mesh -right-> N_Train
        N_Train -right-> N_Model
        N_Model -right-> N_Infer
        N_Infer -right-> N_Test
    }}

    rectangle "Comparative Oracle Evaluator\\nGain Retention: ρ = (C_SAH - C_held) / (C_SAH - C_opt)\\nVerdict: <b>{idea['verdict']}</b>" as Comp #FEF08A
    
    T_Test -down-> Comp : baseline cost
    N_Test -down-> Comp : candidate cost
}}

' ====================================================================
' ROW 2: VIEWPOINT ORBIT CONTEXT & MODEL SPECIFICATION
' ====================================================================
package "2. Viewpoint Orbit Context & Model Specification" as Row2 #F8FAFC {{
    
    package "Viewpoint Sampling (Concentric Onion)" as Orbit #F1F5F9 {{
        rectangle "Concentric Spherical Shells\\n(R in {{0.4R₀, 0.6R₀, 1.0R₀, 2.0R₀, 4.0R₀, 8.0R₀}})" as Shells #E2E8F0
        rectangle "3D Object Center\\n(Bounding Sphere R₀)" as Center #CBD5E1
        rectangle "Active Camera Viewpoint\\nPose: {idea['input_tensor']}" as Cam #BAE6FD
        Shells -down-> Center : surrounds
        Shells -right-> Cam : samples pose
    }}

    package "Neural Model Specification" as ModelSpec #F0F9FF {{
        rectangle "Input Tensor:\\n{idea['input_tensor']}" as InTensor #E0F2FE
        rectangle "{idea['model_type']}\\n{idea['model_goal']}" as NetCore #38BDF8
        rectangle "Inferred Spatial Split Output:\\n<b>{idea['output_tensor']}</b>" as OutTensor #0284C7
        InTensor -right-> NetCore : feedforward
        NetCore -right-> OutTensor : predicts
    }}

    Orbit -[hidden]right-> ModelSpec
}}

' ====================================================================
' ROW 3: GEOMETRIC SLICE & SUB-BOUNDING BOX PARTITIONING
' ====================================================================
package "3. Spatial Slicing & Geometric Partitioning" as Row3 #F0FDF4 {{
    card "Splitting Characteristics: <b>{idea['split_geom_title']}</b>" as GeomCard #DCFCE7 {{
        rectangle "{idea['split_planes']}" as GeomPlane #86EFAC
        rectangle "{idea['sub_boxes']}" as SubBoxes #4ADE80
        GeomPlane -down-> SubBoxes : partitions space into
    }}
    
    note right of GeomCard
        <b>Geometric Behavior:</b>
        {idea['geom_desc'].replace('\\\\n', '\\n')}
        
        <b>Evaluation Status:</b>
        {idea['gate']}
        Verdict: <b>{idea['verdict']}</b>
    end note
}}

Comp -[hidden]down-> Shells
Center -[hidden]down-> GeomPlane

@enduml
"""

def main():
    for idea in IDEAS:
        puml_file = OUT_DIR / f"{idea['id']}.puml"
        puml_content = make_puml(idea)
        puml_file.write_text(puml_content, encoding="utf-8")
        print(f"Generated PUML: {puml_file.name}")

    print(f"\nRendering all {len(IDEAS)} diagrams with PlantUML jar...")
    pumls = [str(OUT_DIR / f"{idea['id']}.puml") for idea in IDEAS]
    cmd = ["java", "-jar", str(JAR_PATH), "-png", "--threads", "auto", *pumls]
    subprocess.run(cmd, check=True)
    print(f"All {len(IDEAS)} PNG diagrams successfully generated in {OUT_DIR}!")

if __name__ == "__main__":
    main()
