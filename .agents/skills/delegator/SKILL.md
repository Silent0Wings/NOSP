---
name: delegator
description: Delegates tasks, creates subagent sessions, and controls execution in DeepSeek Harness via dsh-ctl IPC CLI. Use to provision sessions, dispatch prompts synchronously or asynchronously, attach context files, monitor progress, and manage multi-agent workflows.
---

# Delegator: DeepSeek Harness Task Delegation & Control

Use this skill to delegate, orchestrate, and supervise subagent tasks executed by the running **DeepSeek Harness** desktop application or background host via the `dsh-ctl` local IPC CLI.

## Overview & Architecture

`dsh-ctl` communicates with the DeepSeek Harness runtime over local IPC:
- **Windows**: Local Named Pipe (`\\.\pipe\dsh-ipc-...`)
- **POSIX (Linux / macOS)**: Unix Domain Socket (`/tmp/dsh-ipc-...`)

Delegation allows an orchestrating agent to offload heavy coding, auditing, research, or long-running sub-tasks to dedicated harness sessions while retaining steering, monitoring, and cancellation control.

---

## Command Reference

| Command | Purpose | Common Flags |
|---|---|---|
| `dsh-ctl ping` | Verify host IPC connection & readiness | `--timeout <s>` |
| `dsh-ctl new` | Create a new session and dispatch task | `-p`, `-f`, `-W`, `-m`, `-e`, `-a`, `--wait`, `--background`, `--json` |
| `dsh-ctl send <id>` | Send follow-up prompt to active session | `-p`, `-f`, `-a`, `--wait` |
| `dsh-ctl status <id>` | Inspect session state, event log, queue | `--json` |
| `dsh-ctl cancel <id>` | Abort active generation/turn in session | |
| `dsh-ctl models` | List available models, providers & limits | `--json` |
| `dsh-ctl workspaces` | List registered workspaces & sessions | `--json` |

---

## Core Delegation Workflows

### 1. Pre-Flight Health Check
Always verify the harness host is running and responsive before creating sessions:
```bash
pnpm dsh-ctl ping
```
To inspect available models and reasoning support:
```bash
pnpm dsh-ctl models --json
```

### 2. Synchronous Delegation (Blocking Wait)
Dispatch a task, wait for the agent turn to settle, and retrieve the assistant outcome:
```bash
pnpm dsh-ctl new \
  -W "C:/Users/silent/Github/NOSP-" \
  -t "Unit Test Generation" \
  -m "deepseek-reasoner" \
  -e "high" \
  -p "Implement unit tests for PoseSerializer in tests/camera/test_pose_serializer.cpp" \
  --wait
```

### 3. Background Delegation (Asynchronous Multi-Agent)
Launch a session in the background without stealing window focus:
```bash
pnpm dsh-ctl new \
  -W "C:/Users/silent/Github/NOSP-" \
  -t "Model 2 ONNX Export" \
  -m "deepseek-reasoner" \
  -e "high" \
  -p "Execute tools/training/export_model2_onnx.py and verify output graph" \
  --background \
  --json
```
This returns a JSON object with `sessionId`. You can then monitor progress:
```bash
pnpm dsh-ctl status <sessionId>
```

### 4. Steering & Follow-Ups
Send guidance, bug fixes, or next steps to an existing session:
```bash
pnpm dsh-ctl send <sessionId> \
  -p "Fix compiler error on line 591: add const qualifier to outputBufferSizes" \
  --wait
```

### 5. Cancelling Stalled Tasks
If an agent is trapped in a loop or stalled:
```bash
pnpm dsh-ctl cancel <sessionId>
```

### 6. Declarative JSON Task Spec (`-f task.json`)
For complex tasks with multiple context attachments and configurations:
```json
{
  "prompt": "Implement Task 5 IndexiconAdapters with KDTree and RTree MBR backends",
  "title": "Task 5 Indexicon Adapters",
  "workspacePath": "C:/Users/silent/Github/NOSP-",
  "model": "deepseek-reasoner",
  "effort": "high",
  "attachments": [
    "include/nosp/spatial/SpatialIndex.hpp",
    "external/Indexicon-Spatial-Library-main/indexes/kdtree.hpp",
    "external/Indexicon-Spatial-Library-main/indexes/rtree_mbr.hpp"
  ],
  "send": true,
  "focus": false,
  "wait": true
}
```
Dispatch via:
```bash
pnpm dsh-ctl new -f task.json
```

---

## Options for `dsh-ctl new`

| Option | Flag | Description | Default |
|---|---|---|---|
| `--prompt <text>` | `-p` | Literal prompt instruction | Required (or `-f`) |
| `--prompt-file <path>` | `-f` | Path to prompt file (`.md`, `.txt`, `.json`) | None |
| `--workspace <name\|id>` | `-w` | Target workspace name or ID | Current |
| `--workspace-path <path>` | `-W` | Explicit directory path to set as workspace root | Current directory |
| `--title <text>` | `-t` | Session title displayed in UI | Auto-generated |
| `--model <id>` | `-m` | Model ID (e.g., `deepseek-reasoner`, `deepseek-chat`) | Host default |
| `--effort <level>` | `-e` | Reasoning effort: `low`, `medium`, `high`, `max` | `high` |
| `--attach <path>` | `-a` | Attach file context (can be repeated) | None |
| `--wait` | | Block until turn completes and print result | `false` |
| `--parent-session <id>` | | Lineage ID for nested subagents | None |
| `--delegation-depth <n>` | | Subagent recursion depth tracking | `0` |
| `--no-send` | | Stage prompt in UI without immediate dispatch | `false` |
| `--background` | | Keep harness in background without window focus | `false` |
| `--json` | | Output response as structured JSON | `false` |
| `--timeout <s>` | | Connection startup timeout in seconds | `20` |
| `-` | | Read prompt content from standard input (`stdin`) | None |

---

## Multi-Agent Concurrency & Isolation Rules

When running multiple concurrent subagents via `delegator`:
1. **Zero File Overlap**: Assign disjoint target files to each subagent to prevent concurrent write collisions.
2. **Dedicated Workspaces / Subdirectories**: Point `-W` to the root workspace or isolate working paths per subagent.
3. **Lineage Tracking**: Pass `--parent-session <id>` and `--delegation-depth <n>` so the harness tree visualizer correctly groups child sessions.
4. **Non-Blocking Spawn**: Use `--background --json` when launching concurrent batches, then poll with `dsh-ctl status`.
5. **Always Ping First**: Use `pnpm dsh-ctl ping` to guarantee the harness IPC endpoint is alive before launching sessions.

---

## Troubleshooting

- **Connection Refused / Pipe Not Found**: Ensure DeepSeek Harness desktop application or background daemon (`.\launch-desktop.bat -b`) is running.
- **Session Timeout**: Increase `--timeout 60` for large workspaces or when host is under heavy load.
- **Parse Error in Attachments**: Verify file paths passed to `-a` exist on disk and use forward slashes or escaped backslashes.
