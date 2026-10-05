Viewed todo.md:1-800
Viewed plan_prompt.md:1-800
Viewed WORKFLOW_PROMPTS.md:1-128
Listed directory .agents
Viewed AGENTS.md:1-60
Listed directory skills
Ran command: `Get-Content -Path "C:\Users\silent\Github\deepseek-harness-private\.agents\todo.md" -Head 40`
Ran command: `Get-ChildItem -Path "C:\Users\silent\Github\deepseek-harness-private\.agents\*.md" | Select-Object Name`
Ran command: `Get-Content -Path "C:\Users\silent\Github\deepseek-harness-private\.agents\plan_prompt.md" -Raw`
Ran command: `Get-Content -Path "C:\Users\silent\Github\deepseek-harness-private\.agents\plan_prompt.md" -TotalCount 70`
Ran command: `Get-Content -Path "C:\Users\silent\Github\deepseek-harness-private\.agents\execute_prompt.md" -TotalCount 60`
Ran command: `Get-Content -Path "C:\Users\silent\Github\deepseek-harness-private\.agents\debug.md" -TotalCount 50`
Ran command: `Get-Content -Path "C:\Users\silent\Github\deepseek-harness-private\.agents\dependencies.md" -TotalCount 50`
Ran command: `Get-Content -Path "C:\Users\silent\Github\deepseek-harness-private\.agents\bugfix_prompt.md" -TotalCount 50`
Ran command: `Get-Content -Path "C:\Users\silent\Github\deepseek-harness-private\.agents\grade_prompt.md" -TotalCount 50`
Ran command: `Get-Content -Path "C:\Users\silent\Github\deepseek-harness-private\.agents\loop_prompt.md" -TotalCount 50`
Created plan_prompt.md
Created execute_prompt.md
Created todo.md
Created bugfix_prompt.md
Created grade_prompt.md
Created loop_prompt.md
Created debug.md
Created dependencies.md
Listed directory .agents

I have created and adapted the complete suite of agent workflow, prompt, and task management files inside [`.agents/`](file:///c:/Users/silent/Github/NOSP-/.agents/) tailored specifically to the **NOSP (Neural Optimal Spatial Partitioning - Raylib & C++20)** architecture.

---

### Created Workflow & Prompt Files in `.agents/`

| File | Purpose in NOSP Engine Architecture |
|---|---|
| [**`.agents/plan_prompt.md`**](file:///c:/Users/silent/Github/NOSP-/.agents/plan_prompt.md) | **Strict Planning Directive**: Zero-code-mutation policy. Enforces the 4-way traceability lifecycle (`architectural_solution.md` $\to$ `.ignore/todo/` $\to$ `.ignore/implementation/plan_*.md` $\to$ `src/`), C++20 namespaces, zero-allocation guarantees, and RAII resource management. |
| [**`.agents/execute_prompt.md`**](file:///c:/Users/silent/Github/NOSP-/.agents/execute_prompt.md) | **Execution Directive**: Guided implementation protocol stage-by-stage (Contracts $\to$ Core Implementation $\to$ Verification). Strictly guards zero heap allocations in query/render hot paths, enforces 100% oracle parity against `BruteForceIndex`, and handles build verification with CMake & CTest. |
| [**`.agents/todo.md`**](file:///c:/Users/silent/Github/NOSP-/.agents/todo.md) | **Agent Backlog & Task Slices**: Active operational directives, domain subcategory file routing, and the 15 modular, disjoint parallel task slices ready for multi-agent dispatch. |
| [**`.agents/bugfix_prompt.md`**](file:///c:/Users/silent/Github/NOSP-/.agents/bugfix_prompt.md) | **Surgical Bug Fixing**: Diagnostic protocol requiring root-cause reproduction unit tests before patching, zero speculative refactoring, and regression gate checks. |
| [**`.agents/grade_prompt.md`**](file:///c:/Users/silent/Github/NOSP-/.agents/grade_prompt.md) | **Backlog Triage & Complexity Grading**: Calibrated Difficulty (Low/Medium/Hard), Effort, and Multi-Agent Parallel Isolation Grading (P0: Disjoint, P1: Frozen Interface, P2: Sequential). |
| [**`.agents/loop_prompt.md`**](file:///c:/Users/silent/Github/NOSP-/.agents/loop_prompt.md) | **Autonomous Batch Loop**: 5-stage unbroken execution cycle (`Ingest Context` $\to$ `Plan` $\to$ `Execute` $\to$ `Verify/Benchmark` $\to$ `Synchronize Backlog`) for running through task batches autonomously. |
| [**`.agents/debug.md`**](file:///c:/Users/silent/Github/NOSP-/.agents/debug.md) | **Debugging & Diagnostics Protocols**: Step-by-step instructions for diagnosing unintended allocations (`NOSP_EXPECT_NO_ALLOC`), spatial oracle parity mismatches, headless vs. windowed Raylib execution, RenderDoc frame captures (`F12`), and Tracy CPU/GPU timeline hooks. |
| [**`.agents/dependencies.md`**](file:///c:/Users/silent/Github/NOSP-/.agents/dependencies.md) | **Dependency & Asset Registry**: Tracks all third-party C++ libraries (Raylib, ONNX Runtime, OrthoTree, `bvh`, `sparse_spatial_hash`, `Indexicon`, Google Benchmark/Test, Tracy), canonical 3D meshes (Stanford Bunny `bunny.obj.txt`), and neural `.onnx` artifacts. |

---

### How to Dispatch the 15 Parallel Tasks

Each parallel agent can now be launched with:
1. One entry from the 15 disjoint tasks defined in [`.agents/todo.md`](file:///c:/Users/silent/Github/NOSP-/.agents/todo.md).
2. The operating protocol from [`.agents/plan_prompt.md`](file:///c:/Users/silent/Github/NOSP-/.agents/plan_prompt.md) (for planning) or [`.agents/execute_prompt.md`](file:///c:/Users/silent/Github/NOSP-/.agents/execute_prompt.md) (for execution).
3. Their **exclusive file ownership list**, ensuring zero merge collisions across headers, implementations, and unit test files.
