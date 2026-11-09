# NOSP Workflow & Operating Protocols (`WORKFLOW_PROMPTS.md`)
> Master reference for feature planning, execution prompts, and the Todo $\leftrightarrow$ Plan $\leftrightarrow$ Code linking lifecycle for the Raylib & C++20 NOSP Engine.

---

## 1. Feature Planning Prompt Template (Plan Prompt)

Use this prompt to instruct an agent to draft, refine, or expand an implementation plan for any todo item:

```markdown
You are an expert systems engineer and graphics programmer specializing in C++20 and Raylib. 
Your task is to plan the implementation for the following feature from our project roadmap:

Feature: <FEATURE_NAME> (e.g. `camera-orbit-generator`)
Todo Reference: .ignore/todo/<TODO_FILE>.md (e.g. `.ignore/todo/todo_camera_rig.md`)
Target Plan File: .ignore/implementation/plan_<FEATURE_NAME>.md
Architecture Reference: .ignore/architectural_solution.md

Instructions:
1. Read the feature entry in `.ignore/todo/<TODO_FILE>.md` and its referenced section in `.ignore/architectural_solution.md`.
2. Review any existing code or contracts in `include/nosp/` and `src/` relevant to this feature.
3. Update/expand `.ignore/implementation/plan_<FEATURE_NAME>.md` with:
   - Explicit C++20 architectural contracts, data schemas (Raylib / STL), and mathematical formulations.
   - Staged implementation breakdown (Stage 1: Architecture & Header Contracts, Stage 2: Core Algorithm/Implementation, Stage 3: Verification & Benchmarking).
   - Concrete, atomic, numbered items (e.g., Stage 1, Item 1; Stage 1, Item 2).
   - Definite acceptance criteria and measurable verification checks.
4. Update the corresponding todo entry in `.ignore/todo/<TODO_FILE>.md` to link to the exact plan file and starting stage:
   `— plan: .ignore/implementation/plan_<FEATURE_NAME>.md (Stage 1, Item 1)`
5. Set the plan status to: 🟡 Planned.
```

---

## 2. Feature Execution Prompt Template (Execution Prompt)

Use this prompt to instruct an agent to implement and code a feature following its approved implementation plan:

```markdown
You are an expert systems engineer and graphics programmer specializing in C++20, Raylib, and ONNX Runtime.
Your task is to execute the implementation plan for the following feature:

Plan File: .ignore/implementation/plan_<FEATURE_NAME>.md
Todo Reference: .ignore/todo/<TODO_FILE>.md
Target Code Paths: <TARGET_CODE_PATHS> (e.g. `src/camera/OrbitRig.cpp`, `include/nosp/camera/OrbitRig.hpp`)

Execution Protocol:
1. Read `.ignore/implementation/plan_<FEATURE_NAME>.md` thoroughly.
2. Claim and reserve the task: Add `[task occupied by [<session-id>]]` to the todo entry.
3. Update the plan status to: 🔵 In Progress.
4. Implement the required code stage-by-stage:
   - Strictly follow the classes, data schemas, and algorithms defined in the plan.
   - Ensure clean, production-grade C++20 code with zero compiler/linter warnings.
   - Guarantee zero dynamic heap allocations in per-frame update, query, or render loops.
   - Encapsulate native and Raylib resources using RAII.
5. Execute verification checks:
   - Compile via CMake (`cmake --preset release`, then `cmake --build build`; `build/` is the canonical MSVC tree and other builds go in `build-variants/`).
   - Run unit tests or Google Benchmark microbenchmarks.
   - Verify that mathematical bounds and acceptance criteria are satisfied.
6. Update documentation:
   - Check off each completed item in `.ignore/implementation/plan_<FEATURE_NAME>.md` (`- [x]`).
   - Change plan status to: 🟢 Completed.
   - Check off the feature entry in `.ignore/todo/<TODO_FILE>.md` and the master `.ignore/todo/todo.md` (`- [x]`) and update tag to `[completed by [<session-id>]]`.
```

---

## 3. Todo Completion, Planning & Linking Protocol

### 3.1. Bidirectional Traceability Architecture
Every feature in the repository maintains a strict 4-way link:

```
┌─────────────────────────────────┐
│   architectural_solution.md     │ (System Design & C++20 Blueprint Specifications)
└───────────────┬─────────────────┘
                │ references
                ▼
┌─────────────────────────────────┐
│     .ignore/todo/todo*.md       │ (Feature Checklist & High-Level Scope)
└───────────────┬─────────────────┘
                │ links: "— plan: .ignore/implementation/plan_*.md (Stage X, Item Y)"
                ▼
┌─────────────────────────────────┐
│ .ignore/implementation/plan_*.md│ (Staged Engineering Blueprint & Acceptance Criteria)
└───────────────┬─────────────────┘
                │ writes/tests
                ▼
┌─────────────────────────────────┐
│       Production Source         │ (C++20 Headers/Sources, PyTorch ML Modules, ONNX)
└─────────────────────────────────┘
```

### 3.2. Standard Todo Entry Format
All entries in `.ignore/todo/todo.md` and sub-category files must adhere to this exact schema:

```markdown
- [ ] **<component>**: <action description> (e.g. `<concrete parameters>`) (Difficulty: <Level>, Effort: <Level> — `<target_code_path>`) — plan: `.ignore/implementation/plan_<feature_name>.md` (Stage <S>, Item <I>)
  - **Targeted Goals:**
    - <Abstracted architectural intent & outcomes>
  - **Behaviors to Implement:**
    - <Concrete mechanics, algorithms, and acceptance behaviors>
  - **Sub-Tasks & Implementation Steps:**
    - [ ] `<sub-task-1>`: <Specific engineering step>
      - [ ] <Atomic action / assertion / tensor dimension>
```

### 3.3. Lifecycle & State Transitions

1. **State 1: Planning (`🟡 Planned`)**
   - The feature is cataloged in `.ignore/todo/` and has a corresponding plan in `.ignore/implementation/plan_<name>.md`.
   - The todo checkbox remains unchecked: `- [ ]`.
   - The plan status is marked: `🟡 Planned`.

2. **State 2: Execution & Task Occupancy (`🔵 In Progress`)**
   - **Task Reservation Protocol (`[task occupied by [session id]]`)**: Before writing code, the claiming agent MUST mark the entry in the todo file:
     `- [ ] **<component>**: ... [task occupied by [<session-id>]]`
   - If an entry already contains `[task occupied by [session ...]]`, other concurrent sessions must skip it.
   - Development starts.
   - Plan status transitions to `🔵 In Progress`.
   - Code is written in the designated source target paths (`include/nosp/...`, `src/...`, or `tools/training/...`).

3. **State 3: Verification & Gatekeeping**
   - CMake compilation succeeds with 0 warnings.
   - Unit tests, Oracle parity tests against `BruteForceIndex`, and memory checks pass.
   - Acceptance criteria defined in Section 3 of the plan must pass completely.

4. **State 4: Completion (`🟢 Completed`)**
   - The plan items are checked off: `- [x]`.
   - Plan status transitions to `🟢 Completed`.
   - The corresponding todo entry in the sub-category file (e.g. `.ignore/todo/todo_camera_rig.md`) is marked complete: `- [x]` and the reservation updated: `[completed by [<session-id>]]`.
   - The master tracker `.ignore/todo/todo.md` is updated to `- [x]`.

---

## 4. Multi-Agent Parallel Delegation Prompt Template (`.agents/parallel_prompt.md`)

Use `.agents/parallel_prompt.md` to instruct the orchestrator to decompose a large goal into isolated parallel worker sub-tasks and an independent auditor:

```markdown
Role: Master Orchestrator
Workers: 1..N Worker Sub-Agents (Model: haiku 5.5 medium)
Auditor: 1 Auditor + Conformity Agent (Model: opus 5.5 medium)
Build Authority: MAIN SESSION EXCLUSIVE (Sub-agents strictly forbidden from building/running).
Git Policy: ABSOLUTE BAN ON `git push` AND `git commit` (Code remains as working copy diffs; commits and pushes are strictly reserved for the human user).
Protocol:
1. Decompose goal into disjoint P0/P1 sub-tasks with strict Exclusive File Ownership.
2. Claim and reserve tasks in todo with `[task occupied by [session id]]`.
3. Dispatch workers (haiku 5.5 medium) to edit only assigned files (NO BUILDS).
4. Gather completed deliverables.
5. Dispatch Auditor (opus 5.5 medium) to certify zero-allocation, RAII, and NOSP invariants.
6. Main session compiles via CMake and executes CTest suites.
7. Mark todo entries `[completed by [session id]]` and synchronize backlog.
```
