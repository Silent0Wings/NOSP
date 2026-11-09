---
name: delegator
description: Delegates tasks, creates subagent sessions, and controls execution in DeepSeek Harness via dsh-ctl IPC CLI. Use to provision sessions, dispatch prompts synchronously or asynchronously, attach context files, monitor progress, and manage multi-agent workflows.
---

# Delegator: DeepSeek Harness Task Delegation & Control

Use this skill to delegate, orchestrate, and supervise subagent tasks executed by the running **DeepSeek Harness** desktop application or background host via the `dsh-ctl` local IPC CLI.

## Overview & Architecture

`dsh-ctl` communicates with the DeepSeek Harness runtime over local IPC:
- **Windows**: Local Named Pipe (`\\.\pipe\dsh-ctl-<username>`, e.g., `\\.\pipe\dsh-ctl-silent`)
- **POSIX (Linux / macOS)**: Unix Domain Socket (`/tmp/dsh-ctl-<username>.sock`)

Delegation allows an orchestrating agent to offload heavy coding, auditing, research, or long-running sub-tasks to dedicated harness sessions while retaining steering, monitoring, and cancellation control.

---

## Execution Context & Working Directory

> [!IMPORTANT]
> `dsh-ctl` is a workspace package inside `deepseek-harness-private`. Running `pnpm dsh-ctl` from external directories (such as `NOSP-`) will fail with:
> `[ERR_PNPM_NO_IMPORTER_MANIFEST_FOUND] No package.json found`.

To execute commands correctly, always use one of the two patterns:

### Method A: Execute from deepseek-harness-private Root (Recommended for interactive terminals)
```powershell
cd C:\Users\Gica\Github_Clones\deepseek-harness-private
pnpm dsh-ctl ping
```

### Method B: Cross-Directory Execution via `--dir` (Recommended for scripts and agent tools)
```powershell
pnpm --dir "C:\Users\Gica\Github_Clones\deepseek-harness-private" dsh-ctl ping
```

---

## Command Reference

| Command | Purpose | Common Flags |
|---|---|---|
| `dsh-ctl ping` | Verify host IPC connection & readiness | `--timeout <s>` |
| `dsh-ctl new` | Create a new session and dispatch task | `-p`, `-f`, `-w`, `-W`, `-m`, `-e`, `-a`, `--wait`, `--background`, `--json` |
| `dsh-ctl send <id>` | Send follow-up prompt to active session | `-p`, `-f`, `-a`, `--wait` |
| `dsh-ctl status <id>` | Inspect session state, event log, queue | `--json` |
| `dsh-ctl cancel <id>` | Abort active generation/turn in session | |
| `dsh-ctl models` | List available models, providers & limits | `--json` |
| `dsh-ctl workspaces` | List registered workspaces & sessions | `--json` |

---

## Core Delegation Workflows

### 1. Pre-Flight Health Check
Always verify the harness host is running, the desktop window is loaded, and the IPC pipe is responding:
```bash
pnpm --dir "C:\Users\Gica\Github_Clones\deepseek-harness-private" dsh-ctl ping
```
*Expected response:*
```json
{
  "ok": true,
  "ready": true
}
```

To inspect registered workspaces and copy the workspace ID:
```bash
pnpm --dir "C:\Users\Gica\Github_Clones\deepseek-harness-private" dsh-ctl workspaces --json
```

To inspect available models and reasoning support:
```bash
pnpm --dir "C:\Users\Gica\Github_Clones\deepseek-harness-private" dsh-ctl models --json
```

### 2. Synchronous Delegation (Blocking Wait)
Dispatch a task, wait for the agent turn to settle, and retrieve the assistant outcome:
```bash
pnpm --dir "C:\Users\Gica\Github_Clones\deepseek-harness-private" dsh-ctl new \
  -w "bc2caf70-eb27-455c-b6e5-4a2fe60f3fab" \
  -t "Unit Test Generation" \
  -m "k3" \
  -e "high" \
  -a "C:/Users/Gica/Github_Clones/NOSP-/include/nosp/camera/PoseSerializer.hpp" \
  -p "Implement unit tests for PoseSerializer in tests/camera/test_pose_serializer.cpp" \
  --wait
```

### 3. Background Delegation (Asynchronous Multi-Agent)
Launch a session in the background without stealing window focus:
```bash
pnpm --dir "C:\Users\Gica\Github_Clones\deepseek-harness-private" dsh-ctl new \
  -w "bc2caf70-eb27-455c-b6e5-4a2fe60f3fab" \
  -t "Task 26: Compact BVH Node Compressor" \
  -m "k3" \
  -e "high" \
  -a "C:/Users/Gica/Github_Clones/NOSP-/include/nosp/Core.hpp" \
  -a "C:/Users/Gica/Github_Clones/NOSP-/include/nosp/spatial/SpatialIndex.hpp" \
  -p "Implement CompactBVHCompressor in include/nosp/spatial/CompactBVHCompressor.hpp and src/spatial/CompactBVHCompressor.cpp." \
  --background \
  --json
```
This returns a JSON object with `sessionId`. You can then monitor progress:
```bash
pnpm --dir "C:\Users\Gica\Github_Clones\deepseek-harness-private" dsh-ctl status <sessionId>
```

### 4. Steering & Follow-Ups
Send guidance, bug fixes, or next steps to an existing session:
```bash
pnpm --dir "C:\Users\Gica\Github_Clones\deepseek-harness-private" dsh-ctl send <sessionId> \
  -p "Fix compiler error on line 591: add const qualifier to outputBufferSizes" \
  --wait
```

### 5. Cancelling Stalled Tasks
If an agent is trapped in a loop or stalled:
```bash
pnpm --dir "C:\Users\Gica\Github_Clones\deepseek-harness-private" dsh-ctl cancel <sessionId>
```

### 6. Declarative JSON Task Spec (`-f task.json`)
For complex tasks with multiple context attachments and configurations:
```json
{
  "prompt": "Implement Task 5 IndexiconAdapters with KDTree and RTree MBR backends",
  "title": "Task 5 Indexicon Adapters",
  "workspace": "bc2caf70-eb27-455c-b6e5-4a2fe60f3fab",
  "model": "k3",
  "effort": "high",
  "attachments": [
    "C:/Users/Gica/Github_Clones/NOSP-/include/nosp/spatial/SpatialIndex.hpp",
    "C:/Users/Gica/Github_Clones/NOSP-/external/Indexicon-Spatial-Library-main/indexes/kdtree.hpp",
    "C:/Users/Gica/Github_Clones/NOSP-/external/Indexicon-Spatial-Library-main/indexes/rtree_mbr.hpp"
  ],
  "send": true,
  "focus": false,
  "wait": true
}
```
Dispatch via:
```bash
pnpm --dir "C:\Users\Gica\Github_Clones\deepseek-harness-private" dsh-ctl new -f task.json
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
| `--model <id>` | `-m` | Model ID (e.g., `k3`, `deepseek-v4-pro`, `deepseek-reasoner`) | Host default |
| `--effort <level>` | `-e` | Reasoning effort: `low`, `medium`, `high`, `max` | `high` |
| `--attach <path>` | `-a` | Attach file context (can be repeated, use absolute paths for cross-repo) | None |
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
2. **Target Workspace Specification**: Use `-w "<workspace-id>"` (e.g. `bc2caf70-eb27-455c-b6e5-4a2fe60f3fab` for `NOSP-`) so the session operates in the correct workspace.
3. **Absolute Attachment Paths**: When referencing files outside `deepseek-harness-private`, pass full paths with forward slashes (e.g., `-a "C:/Users/Gica/Github_Clones/NOSP-/include/nosp/Core.hpp"`).
4. **Lineage Tracking**: Pass `--parent-session <id>` and `--delegation-depth <n>` so the harness tree visualizer correctly groups child sessions.
5. **Non-Blocking Spawn**: Use `--background --json` when launching concurrent batches, then poll with `dsh-ctl status`.
6. **Always Ping First**: Use `pnpm dsh-ctl ping` to guarantee the harness IPC endpoint is alive before launching sessions.

---

## Troubleshooting

- **`[ERR_PNPM_NO_IMPORTER_MANIFEST_FOUND]`**: Occurs when running `pnpm dsh-ctl` outside the `deepseek-harness-private` repository. Fix: either `cd C:\Users\Gica\Github_Clones\deepseek-harness-private` or use `pnpm --dir "C:\Users\Gica\Github_Clones\deepseek-harness-private" dsh-ctl ...`.
- **`connect ENOENT \\.\pipe\dsh-ctl-<user>`**: The DeepSeek Harness host is not currently running or its backend process has not finished starting. Ensure `launch-desktop.bat -b` has completed building and the desktop window is open, then retry `dsh-ctl ping`.
- **`Error calling IPC control channel: IPC request timed out after 30000ms`**: The host backend received the request but took longer than 30s to respond (e.g., during workspace indexing or heavy load). Increase timeout with `--timeout 60`.
- **`Failed to parse attachments`**: Ensure paths passed to `-a` exist on disk and use forward slashes (`/`) or escaped backslashes (`\\`).
