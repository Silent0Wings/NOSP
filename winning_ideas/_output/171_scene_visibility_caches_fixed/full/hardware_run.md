# Measured run: VALID

- command: `cmd /c call C:\Users\Gica\Github_Clones\NOSP-\playground\171_scene_visibility_caches_fixed\run_all.bat`
- started 2026-11-20T01:11:41+00:00, ended 2026-11-20T01:24:08+00:00, 747 s; command exit code 0
- mode: record-only; wrapper exit code 0

### Before the run
- collected: 2026-11-20T01:11:41+00:00
- CPU: AMD Ryzen 9 5900HS with Radeon Graphics (8 cores / 16 threads); RAM 31.4 GB
- OS: Microsoft Windows 11 Pro 10.0.26200
- GPUs: Meta Virtual Monitor (driver 11.1.45.729); NVIDIA GeForce RTX 3080 Laptop GPU (driver 32.0.16.1088); AMD Radeon(TM) Graphics (driver 31.0.21924.61)
- power: BatteryStatus 2; plan Turbo

| Check | Status | Detail |
|---|---|---|
| P1 machine | PASS | amd-5900hs-laptop (AMD Ryzen 9 5900HS with Radeon Graphics) |
| P2 gpu | WARN | hybrid machine (NVIDIA GeForce RTX 3080 Laptop GPU, AMD Radeon(TM) Graphics): pass --expect-gpu and check the report's renderer line |
| P3 power | PASS | AC (BatteryStatus 2); plan Turbo = registry |
| P4 load | PASS | foreign CPU load 0.6 % (limit 8 %, provisional); top: claude 3.1 % of a core, claude 3.1 % of a core, ArmouryCrate.UserSessionHelper 2.3 % of a core |
| P6 thermal | PASS | NVIDIA P0 35 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001; CPU performance 107.8 % of base, CPU temperature unreadable (needs admin) |

### During the run

| Check | Status | Detail |
|---|---|---|
| P4 load (during) | PASS | foreign load during #1 0.1 % / during #2 0.1 % / during #3 0.2 % / during #4 0.1 % / during #5 0.2 % / during #6 0.3 % / end 0.5 % (limit 8 %) |

| Sample | UTC | Foreign load | Top foreign processes | GPU C | SM MHz | Reasons |
|---|---|---|---|---|---|---|
| during #1 | 2026-11-20T01:13:44Z | 0.1 % | RadeonSoftware 0.8 % of a core, claude 0.8 % of a core | 49.0 | 1815.0 | 0x0000000000000000 |
| during #2 | 2026-11-20T01:15:47Z | 0.1 % | SpotifyLauncher 0.8 % of a core, claude 0.8 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core | 43.0 | 210.0 | 0x0000000000000001 |
| during #3 | 2026-11-20T01:17:51Z | 0.2 % | OneDrive.Sync.Service 0.8 % of a core, pwsh 0.8 % of a core, AMDRSSrcExt 0.8 % of a core | 50.0 | 1800.0 | 0x0000000000000000 |
| during #4 | 2026-11-20T01:19:54Z | 0.1 % | claude 1.5 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core | 44.0 | 1245.0 | 0x0000000000000001 |
| during #5 | 2026-11-20T01:21:58Z | 0.2 % | OVRServer_x64 1.5 % of a core, nvcontainer 1.5 % of a core | 40.0 | 270.0 | 0x0000000000000001 |
| during #6 | 2026-11-20T01:24:01Z | 0.3 % | explorer 1.6 % of a core, ArmouryCrate.UserSessionHelper 1.6 % of a core, RadeonSoftware 0.8 % of a core | 44.0 | 1245.0 | 0x0000000000000001 |
| end | 2026-11-20T01:24:07Z | 0.5 % | claude 3.1 % of a core, claude 1.6 % of a core, RadeonSoftware 0.8 % of a core | 44.0 | 1245.0 | 0x0000000000000001 |

GPU readings from: nvml ({'nvml': 7, 'nvidia-smi': 0, 'none': 0})

NVIDIA after the run: P0 41 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001

| Check | Status | Detail |
|---|---|---|
| P6 thermal (after run) | PASS | NVIDIA P0 41 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001 |

### Thermal pauses

Guard on: pause at or above 78 C, resume below 47 C; 0 pause(s), 0 s paused (never timed; a paused run is not INVALID by itself).

Pinned: child_affinity_mask 0x30, child_priority HIGH on the launched process only (job priority limit refused: WinError 1314, no privilege), wrapper_affinity_mask 0xffcf, wrapper_affinity_before 0xffff

Launcher waits before this run: cooldown_s 2.0, quiet_s 191.0

| Box | Start UTC | End UTC | Seconds |
|---|---|---|---|
| preflight | 2026-11-20T01:11:32.689+00:00 | 2026-11-20T01:11:41.096+00:00 | 8.407 |
| command | 2026-11-20T01:11:41.103+00:00 | 2026-11-20T01:24:03.557+00:00 | 742.454 |
