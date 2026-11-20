# Measured run: VALID

- command: `cmd /c call C:\Users\Gica\Github_Clones\NOSP-\playground\173_scene_table_gpu_bins\run_all.bat`
- started 2026-11-20T04:01:26+00:00, ended 2026-11-20T04:11:18+00:00, 592 s; command exit code 3
- mode: record-only; wrapper exit code 3

### Before the run
- collected: 2026-11-20T04:01:26+00:00
- CPU: AMD Ryzen 9 5900HS with Radeon Graphics (8 cores / 16 threads); RAM 31.4 GB
- OS: Microsoft Windows 11 Pro 10.0.26200
- GPUs: Meta Virtual Monitor (driver 11.1.45.729); NVIDIA GeForce RTX 3080 Laptop GPU (driver 32.0.16.1088); AMD Radeon(TM) Graphics (driver 31.0.21924.61)
- power: BatteryStatus 2; plan Turbo

| Check | Status | Detail |
|---|---|---|
| P1 machine | PASS | amd-5900hs-laptop (AMD Ryzen 9 5900HS with Radeon Graphics) |
| P2 gpu | WARN | hybrid machine (NVIDIA GeForce RTX 3080 Laptop GPU, AMD Radeon(TM) Graphics): pass --expect-gpu and check the report's renderer line |
| P3 power | PASS | AC (BatteryStatus 2); plan Turbo = registry |
| P4 load | PASS | foreign CPU load 0.4 % (limit 8 %, provisional); top: RadeonSoftware 1.6 % of a core, claude 1.6 % of a core, tailscale-ipn 0.8 % of a core |
| P6 thermal | PASS | NVIDIA P0 33 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001; CPU performance 126 % of base, CPU temperature unreadable (needs admin) |

### During the run

| Check | Status | Detail |
|---|---|---|
| P4 load (during) | PASS | foreign load during #1 0.3 % / during #2 0.1 % / during #3 0.3 % / during #4 0.4 % / end 0.3 % (limit 8 %) |

| Sample | UTC | Foreign load | Top foreign processes | GPU C | SM MHz | Reasons |
|---|---|---|---|---|---|---|
| during #1 | 2026-11-20T04:03:29Z | 0.3 % | PowerToys.MouseWithoutBorders 1.5 % of a core, grep 0.8 % of a core, ArmouryCrate.DenoiseAI 0.8 % of a core | 43.0 | 1245.0 | 0x0000000000000001 |
| during #2 | 2026-11-20T04:05:33Z | 0.1 % | syncthing 1.5 % of a core, RadeonSoftware 0.8 % of a core | 50.0 | 1800.0 | 0x0000000000000000 |
| during #3 | 2026-11-20T04:07:36Z | 0.3 % | ArmouryCrate.UserSessionHelper 1.6 % of a core, explorer 0.8 % of a core, PowerToys.FancyZones 0.8 % of a core | 48.0 | 1830.0 | 0x0000000000000000 |
| during #4 | 2026-11-20T04:09:40Z | 0.4 % | msedgewebview2 0.8 % of a core, grep 0.8 % of a core, RadeonSoftware 0.8 % of a core | 52.0 | 1830.0 | 0x0000000000000000 |
| end | 2026-11-20T04:11:18Z | 0.3 % | grep 1.6 % of a core, claude 1.6 % of a core, ArmouryCrate.UserSessionHelper 1.6 % of a core | 38.0 | 1245.0 | 0x0000000000000001 |

GPU readings from: nvml ({'nvml': 5, 'nvidia-smi': 0, 'none': 0})

NVIDIA after the run: P0 39 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001

| Check | Status | Detail |
|---|---|---|
| P6 thermal (after run) | PASS | NVIDIA P0 39 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001 |

### Thermal pauses

Guard on: pause at or above 78 C, resume below 47 C; 0 pause(s), 0 s paused (never timed; a paused run is not INVALID by itself).

Pinned: child_affinity_mask 0x30, child_priority HIGH on the launched process only (job priority limit refused: WinError 1314, no privilege), wrapper_affinity_mask 0xffcf, wrapper_affinity_before 0xffff

Launcher waits before this run: cooldown_s 1.0, quiet_s 190.0

| Box | Start UTC | End UTC | Seconds |
|---|---|---|---|
| preflight | 2026-11-20T04:01:18.034+00:00 | 2026-11-20T04:01:26.452+00:00 | 8.418 |
| command | 2026-11-20T04:01:26.459+00:00 | 2026-11-20T04:11:13.996+00:00 | 587.537 |
