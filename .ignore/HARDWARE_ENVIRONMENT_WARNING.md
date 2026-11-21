# ⚠️ HARDWARE ENVIRONMENT WARNING — read before any timing run

> **Every timing number in this repository is a property of one machine, one GPU and one driver.**
> On 2026-10-11 we measured on the wrong GPU, on a different machine than the evidence we compared against, and nearly
> published a conclusion that was an artifact of the hardware. Nothing in the tooling stopped it. Run the preflight
> below before every benchmark, `--bench-frames` run, playground full run with timings, or perf test you intend to cite.

## 1. What went wrong (2026-10-11, `gpu-timer-queries-demo`)

| # | Mistake | How it was caught | Consequence |
|---|---|---|---|
| 1 | **Different machine, unnoticed.** The 2026-10-07 evidence (`neural_index_demo_bunny_instances.md` §1-3) was measured on an **Intel Core Ultra 7 155U** laptop. The 2026-10-11 runs were on an **AMD Ryzen 9 5900HS** laptop. The evidence file records its machine; nobody compared it before running. | Only when the new GPU timer report printed `GL_RENDERER`. | The new numbers could not answer the old questions (A2 plateau, A6 `glFinish` growth): the phenomena were Intel-specific and did not reproduce. |
| 2 | **Wrong GPU on a hybrid laptop.** The machine has an **RTX 3080 Laptop GPU**, but OpenGL ran on the **integrated Radeon** — the Windows/driver default for an unlisted program. Every number of the first pass was the iGPU. | `renderer=AMD Radeon(TM) Graphics` in the report. | A1 was "answered" for a GPU nobody intended to measure. |
| 3 | **A verdict that depended on the hardware.** On the Radeon the A6 rule said LINEAR. On the RTX 3080 the same rule said SUPERLINEAR — but there the GPU was **starved by the CPU** (CPU draw submission 6.7 ms > GPU interval 4.4 ms at cap 2000), so the timestamp interval measured CPU submission, not GPU work. | Comparing `GPU Bunnies` with `Draw Submit` of the same run. | The instrument is only valid when the GPU is the bottleneck. `tools/bench/gpu_timer_a6.py` now refuses a verdict when a configuration is GPU-STARVED. |
| 4 | **A false caveat about old data.** The agent claimed the 2026-10-07 tables were inflated by the bench-only no-cull draw loop. That loop arrived in commit `a9cb701` (2026-10-08), after those runs; the raw reports have no `Draw All` row. | `git log -S DrawAll` + the raw file. | Corrected before it spread. Lesson: check *when* the code that produced a number existed. |

## 2. Preflight checklist (every timing run)

**Automated (2026-10-11).** Use the wrapper; the checks alone are not enough, because a job that starts **during** a run passes a check made before it (07:23 on 2026-10-11: `model1_tune.py` started 7 minutes after the last GPU run; later a compiler started in the middle of a test matrix and only the mid-run sample caught it).

| Tool | What it does |
|---|---|
| `tools/bench/preflight.py` | The checks: P1 machine, P2 GPU, P3 power (AC + the machine's pinned plan), P4 **foreign** CPU load (everything outside the tool's own process tree; the top processes are recorded so a FAIL names its cause), P5 bottleneck, P6 thermal (NVIDIA clocks / temperature / slowdown reasons, CPU performance counter; WARN only). Any FAIL exits 4. |
| `tools/bench/run_measured.py --record-dir DIR -- COMMAND...` | Preflight, then the command, with foreign load sampled every `--sample-interval` s (default 120) and once at the end. Record `DIR/<prefix>.md/.json`. Exit 4 = preflight FAIL, not launched (`DIR/<prefix>.PREFLIGHT_FAILED`); exit 6 = measured under foreign load, numbers INVALID (`DIR/<prefix>.LOAD_INVALID`); otherwise the command's own exit code. The markers survive a lost exit code. |
| `playground\run_measured.bat <idea> [args]` | The same wrapper for a playground idea; the record lands next to `verdict.json` as `hardware_run.md/.json`. It sits outside every hashed folder, so no verdict goes stale. **Record-only by default** (most verdicts are deterministic counters that load cannot change); `set NOSP_MEASURED_ENFORCE=1` gates a timing-based idea. |
| `scripts\run_benchmarks.ps1` (and the thin `.bat`) | The microbenchmarks run through the wrapper (`benchmark_latest_run.md`); exit 4 / 6 as above. |
| `tools/bench/gpu_timer_a6.py` | Preflight before launching, load sampled during the matrix (exit 6 + `LOAD_INVALID`), reports from another GPU rejected. |

```powershell
# a quick check by hand
python tools/bench/preflight.py --baseline-machine amd-5900hs-laptop --expect-gpu "RTX 3080"
# after a demo run: did it render on that GPU, and is the GPU the bottleneck for a GPU-cost claim?
python tools/bench/preflight.py --expect-gpu "RTX 3080" --report <demo report.txt> --claim gpu
# any other measured command, e.g. the headless view-depth A/B harness
python tools/bench/run_measured.py --record-dir .ignore/benchmark_results/view_depth_ab -- build/bin/nosp_view_depth_ab.exe <args>
```

Each load sample costs about 2.5 s of one core in PowerShell. It is excluded from the measurement, but it is real work on the machine, so keep `--sample-interval` long for timing-sensitive runs. `ctest -R hardware_preflight_selftest` checks the logic on the recorded 2026-10-11 data. Known machines, their load limits and pinned power plans live in `.ignore/benchmark_results/machines.json`.

The manual version, if the script cannot run:

```powershell
# 1. Which machine is this?  (CPU, cores, RAM, OS)
(Get-CimInstance Win32_Processor) | Select-Object Name, NumberOfCores, NumberOfLogicalProcessors
[math]::Round((Get-CimInstance Win32_ComputerSystem).TotalPhysicalMemory/1GB,1)
(Get-CimInstance Win32_OperatingSystem) | Select-Object Caption, Version
# 2. Which GPUs exist, with drivers?  (more than one real GPU = hybrid: see check 4)
Get-CimInstance Win32_VideoController | Select-Object Name, DriverVersion
# 3. Power: must be AC (BatteryStatus 2) and a fixed plan
(Get-CimInstance Win32_Battery).BatteryStatus
powercfg /getactivescheme
```

| Check | Pass condition | If it fails |
|---|---|---|
| **1. Same machine as the baseline** | The CPU / GPU / driver match the machine named in the evidence you will compare against. | Do not compare. Record the new machine as a new data point (`cross-gpu-transfer-benchmark`), never as a re-measurement. |
| **2. The renderer is the intended GPU** | The report's `renderer:` line (`nosp_neural_index_demo`, every bench report since 2026-10-11) names the GPU the claim is about. | Hybrid laptop: build the discrete-GPU variant (`cmake --preset release -B build-variants/dgpu -DNOSP_DEMO_PREFER_DISCRETE_GPU=ON`), or set the exe to *High performance* in Windows Settings → System → Display → Graphics. Re-run; check the line again. |
| **3. AC power, fixed plan** | `BatteryStatus` = 2 and the plan is recorded. | Plug in. Battery runs throttle (the perf budgets of `perf-budget-tests-serial` were measured on battery at ~3× throttling). |
| **4. The right bottleneck for the claim** | GPU-cost claims: `GPU Bunnies` > `Draw Submit` (GPU-bound). CPU-cost claims: the opposite, or a headless harness. | The instrument measures the other side. Change the configuration (draw cap, instance count) or the claim; never cite a starved interval as GPU cost. |
| **5. Quiet machine** | No other heavy job (builds, training, another flow) running; the report's spread is in line with earlier runs. | Wait or stop the other job. Note any concurrent load in the evidence. |
| **6. The code is the code you think** | `git log` shows the code path that produced the compared numbers existed when they were measured. | Re-measure the baseline with the current code before comparing. |

## 3. "Good enough" hardware (CONFIRMED by the owner 2026-10-11; P4 PROVISIONAL)

Confirmed. One exception: the **P4 load limit (per machine in `machines.json`: 8 % foreign CPU load on the Ryzen 5900HS laptop, 15 % on the Intel 155U laptop; the Ryzen value is from owner_decisions round 1) stays provisional** until a few clean baseline runs show what an idle machine reads; tune it in the registry, not in code.

- **Thermal / power state** (P6): recorded before and after every wrapped run. An active NVIDIA power or thermal slowdown is a WARN, not a FAIL. Note that the laptop RTX 3080 reports "SW power cap" even at idle (P3, 60 C), so treat P6 as context unless the GPU is actually loaded. The CPU temperature needs admin rights and is recorded as unreadable otherwise.

- **GPU-cost claims** (A1, A6, per-pass GPU times): a GPU-bound configuration on the named GPU (check 4). On the Ryzen laptop the Radeon iGPU is GPU-bound at all caps; the RTX 3080 is CPU-starved at every cap tested with this demo, so this demo **cannot** measure the 3080's GPU cost as it is.
- **Frame-time claims** (Total Frame, plateaus): the same machine as the baseline (check 1), AC power, and the GPU a user of the demo would get. Report both GPUs on a hybrid laptop.
- **CPU-side claims** (index query, SetView): headless harnesses (`nosp_view_depth_ab`), pinned thread, AC power; the GPU does not matter, the CPU model does.
- **Minimum to cite anything:** the preflight output is in the evidence file. A number without its machine block is not evidence.

## 4. Known machines

| Machine | CPU | GPU(s) and driver | RAM / OS | Used for |
|---|---|---|---|---|
| Intel laptop | Intel Core Ultra 7 155U | Intel Graphics, driver 32.0.101.6881 | — / Windows 11 Home 10.0.26200 | 2026-10-07 evidence (`neural_index_demo_bunny_instances.md` §1-3); open questions A2, A6 |
| AMD laptop | AMD Ryzen 9 5900HS (8 cores / 16 threads) | AMD Radeon iGPU, driver 31.0.21924.61 (GL 26.1.1.251211) — **OpenGL default**; NVIDIA GeForce RTX 3080 Laptop GPU, driver 32.0.16.1088 (GL 610.88) — only with `NOSP_DEMO_PREFER_DISCRETE_GPU=ON` | 31.4 GB / Windows 11 Pro 10.0.26200; plan "Performance" | 2026-10-11 GPU timer evidence (§4 Radeon, §5 RTX 3080) |

Add a row whenever a new machine produces evidence.
