# Measured run: VALID

- command: `cmd /c call C:\Users\Gica\Github_Clones\NOSP-\playground\174_scene_table_gpu_bins_pass\run_all.bat`
- started 2026-11-20T05:25:19+00:00, ended 2026-11-20T05:38:39+00:00, 801 s; command exit code 0
- mode: record-only; wrapper exit code 0

### Before the run
- collected: 2026-11-20T05:25:19+00:00
- CPU: AMD Ryzen 9 5900HS with Radeon Graphics (8 cores / 16 threads); RAM 31.4 GB
- OS: Microsoft Windows 11 Pro 10.0.26200
- GPUs: Meta Virtual Monitor (driver 11.1.45.729); NVIDIA GeForce RTX 3080 Laptop GPU (driver 32.0.16.1088); AMD Radeon(TM) Graphics (driver 31.0.21924.61)
- power: BatteryStatus 2; plan Turbo

| Check | Status | Detail |
|---|---|---|
| P1 machine | PASS | amd-5900hs-laptop (AMD Ryzen 9 5900HS with Radeon Graphics) |
| P2 gpu | WARN | hybrid machine (NVIDIA GeForce RTX 3080 Laptop GPU, AMD Radeon(TM) Graphics): pass --expect-gpu and check the report's renderer line |
| P3 power | PASS | AC (BatteryStatus 2); plan Turbo = registry |
| P4 load | PASS | foreign CPU load 0.2 % (limit 8 %, provisional); top: claude 1.6 % of a core, RadeonSoftware 0.8 % of a core, claude 0.8 % of a core |
| P6 thermal | PASS | NVIDIA P0 35 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001; CPU performance 118.3 % of base, CPU temperature unreadable (needs admin) |

### During the run

| Check | Status | Detail |
|---|---|---|
| P4 load (during) | PASS | foreign load during #1 0.3 % / during #2 1.7 % / during #3 1 % / during #4 0.3 % / during #5 0.4 % / during #6 0.6 % / end 0.3 % (limit 8 %) |

| Sample | UTC | Foreign load | Top foreign processes | GPU C | SM MHz | Reasons |
|---|---|---|---|---|---|---|
| during #1 | 2026-11-20T05:27:22Z | 0.3 % | ArmouryCrate.UserSessionHelper 1.6 % of a core, OVRServer_x64 0.8 % of a core, PowerToys.MouseWithoutBorders 0.8 % of a core | 43.0 | 1245.0 | 0x0000000000000001 |
| during #2 | 2026-11-20T05:29:26Z | 1.7 % | BackgroundDownload 23.2 % of a core, CrossDeviceService 0.8 % of a core, OVRServer_x64 0.8 % of a core | 55.0 | 1800.0 | 0x0000000000000004 (SW power cap) |
| during #3 | 2026-11-20T05:31:29Z | 1 % | claude 10.8 % of a core, claude 2.3 % of a core, ArmouryCrate.DenoiseAI 1.5 % of a core | 53.0 | 1800.0 | 0x0000000000000000 |
| during #4 | 2026-11-20T05:33:33Z | 0.3 % | RadeonSoftware 1.6 % of a core, claude 1.6 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core | 56.0 | 1830.0 | 0x0000000000000004 (SW power cap) |
| during #5 | 2026-11-20T05:35:36Z | 0.4 % | claude 1.5 % of a core, ArmouryCrate.DenoiseAI 1.5 % of a core, RadeonSoftware 0.8 % of a core | 56.0 | 1830.0 | 0x0000000000000000 |
| during #6 | 2026-11-20T05:37:40Z | 0.6 % | nvcontainer 3.9 % of a core, claude 2.3 % of a core, grep 0.8 % of a core | 54.0 | 1830.0 | 0x0000000000000004 (SW power cap) |
| end | 2026-11-20T05:38:39Z | 0.3 % | nvcontainer 3.1 % of a core, OVRServer_x64 1.5 % of a core | 42.0 | 1245.0 | 0x0000000000000001 |

GPU readings from: nvml ({'nvml': 7, 'nvidia-smi': 0, 'none': 0})

NVIDIA after the run: P0 42 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001

| Check | Status | Detail |
|---|---|---|
| P6 thermal (after run) | PASS | NVIDIA P0 42 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001 |

### Thermal pauses

Guard on: pause at or above 78 C, resume below 47 C; 0 pause(s), 0 s paused (never timed; a paused run is not INVALID by itself).

Pinned: child_affinity_mask 0x30, child_priority HIGH on the launched process only (job priority limit refused: WinError 1314, no privilege), wrapper_affinity_mask 0xffcf, wrapper_affinity_before 0xffff

Launcher waits before this run: cooldown_s 1.0, quiet_s 189.0

| Box | Start UTC | End UTC | Seconds |
|---|---|---|---|
| preflight | 2026-11-20T05:25:11.039+00:00 | 2026-11-20T05:25:19.401+00:00 | 8.363 |
| command | 2026-11-20T05:25:19.408+00:00 | 2026-11-20T05:38:35.768+00:00 | 796.36 |
