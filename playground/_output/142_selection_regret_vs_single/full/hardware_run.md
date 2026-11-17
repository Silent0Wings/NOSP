# Measured run: PREFLIGHT FAIL (P3 power), ran anyway

- command: `cmd /c call C:\Users\Gica\Github_Clones\NOSP-\playground\142_selection_regret_vs_single\run_all.bat`
- started 2026-11-17T05:55:56+00:00, ended 2026-11-17T06:28:31+00:00, 1955 s; command exit code 0
- mode: record-only; wrapper exit code 0

### Before the run
- collected: 2026-11-17T05:55:56+00:00
- CPU: AMD Ryzen 9 5900HS with Radeon Graphics (8 cores / 16 threads); RAM 31.4 GB
- OS: Microsoft Windows 11 Pro 10.0.26200
- GPUs: Meta Virtual Monitor (driver 11.1.45.729); NVIDIA GeForce RTX 3080 Laptop GPU (driver 32.0.16.1088); AMD Radeon(TM) Graphics (driver 31.0.21924.61)
- power: BatteryStatus 2; plan Turbo

| Check | Status | Detail |
|---|---|---|
| P1 machine | PASS | amd-5900hs-laptop (AMD Ryzen 9 5900HS with Radeon Graphics) |
| P2 gpu | WARN | hybrid machine (NVIDIA GeForce RTX 3080 Laptop GPU, AMD Radeon(TM) Graphics): pass --expect-gpu and check the report's renderer line |
| P3 power | FAIL | power plan 'Turbo', this machine's runs use 'Performance' (machines.json) |
| P4 load | PASS | foreign CPU load 0 % (limit 8 %, provisional); top: claude 0.8 % of a core |
| P6 thermal | PASS | NVIDIA P0 35 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001; CPU performance 124.1 % of base, CPU temperature unreadable (needs admin) |

### During the run

| Check | Status | Detail |
|---|---|---|
| P4 load (during) | PASS | foreign load during #1 0.6 % / during #2 0.2 % / during #3 6.9 % / during #4 0.4 % / during #5 0.7 % / during #6 0.9 % / during #7 0.9 % / during #8 0.7 % / during #9 1 % / during #10 1 % / during #11 1 % / during #12 1 % / during #13 3.1 % / during #14 0.7 % / during #15 0.2 % / end 0.4 % (limit 8 %) |

| Sample | UTC | Foreign load | Top foreign processes | GPU C | SM MHz | Reasons |
|---|---|---|---|---|---|---|
| during #1 | 2026-11-17T05:58:00Z | 0.6 % | claude 1.6 % of a core, RemoteDesktopCompanion 1.6 % of a core, ArmouryCrate.DenoiseAI 1.6 % of a core | 37.0 | 1245.0 | 0x0000000000000001 |
| during #2 | 2026-11-17T06:00:05Z | 0.2 % | ArmouryCrate.UserSessionHelper 1.5 % of a core, SpotifyLauncher 0.8 % of a core, RemoteDesktopCompanion 0.8 % of a core | 37.0 | 1245.0 | 0x0000000000000001 |
| during #3 | 2026-11-17T06:02:10Z | 6.9 % | claude 81.6 % of a core, claude 10.9 % of a core, claude 10.1 % of a core | 37.0 | 1245.0 | 0x0000000000000001 |
| during #4 | 2026-11-17T06:04:14Z | 0.4 % | claude 3.9 % of a core, claude 2.3 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core | 38.0 | 1245.0 | 0x0000000000000001 |
| during #5 | 2026-11-17T06:06:18Z | 0.7 % | claude 7 % of a core, claude 3.9 % of a core, CrossDeviceService 0.8 % of a core | 37.0 | 1245.0 | 0x0000000000000001 |
| during #6 | 2026-11-17T06:08:22Z | 0.9 % | claude 5.4 % of a core, claude 3.1 % of a core, claude 1.5 % of a core | 37.0 | 1245.0 | 0x0000000000000001 |
| during #7 | 2026-11-17T06:10:26Z | 0.9 % | claude 7 % of a core, claude 3.9 % of a core, ArmouryCrate.DenoiseAI 1.6 % of a core | 37.0 | 1245.0 | 0x0000000000000001 |
| during #8 | 2026-11-17T06:12:31Z | 0.7 % | claude 6.2 % of a core, claude 3.9 % of a core, RemoteDesktopCompanion 0.8 % of a core | 37.0 | 1245.0 | 0x0000000000000001 |
| during #9 | 2026-11-17T06:14:36Z | 1 % | claude 4.7 % of a core, claude 3.9 % of a core, claude 3.1 % of a core | 37.0 | 1245.0 | 0x0000000000000001 |
| during #10 | 2026-11-17T06:16:40Z | 1 % | claude 6.2 % of a core, claude 4.6 % of a core, ArmouryCrate.UserSessionHelper 1.5 % of a core | 37.0 | 1245.0 | 0x0000000000000001 |
| during #11 | 2026-11-17T06:18:46Z | 1 % | claude 6.2 % of a core, ArmouryCrate.DenoiseAI 2.3 % of a core, claude 2.3 % of a core | 37.0 | 1245.0 | 0x0000000000000001 |
| during #12 | 2026-11-17T06:20:51Z | 1 % | claude 6.2 % of a core, claude 2.3 % of a core, syncthing 1.5 % of a core | 37.0 | 1245.0 | 0x0000000000000001 |
| during #13 | 2026-11-17T06:22:56Z | 3.1 % | claude 26.2 % of a core, claude 10.8 % of a core, claude 5.4 % of a core | 37.0 | 1245.0 | 0x0000000000000001 |
| during #14 | 2026-11-17T06:25:01Z | 0.7 % | claude 7 % of a core, claude 3.9 % of a core, SpotifyLauncher 0.8 % of a core | 37.0 | 1245.0 | 0x0000000000000001 |
| during #15 | 2026-11-17T06:27:05Z | 0.2 % | claude 1.6 % of a core, OVRServer_x64 0.8 % of a core, claude 0.8 % of a core | 37.0 | 1245.0 | 0x0000000000000001 |
| end | 2026-11-17T06:28:30Z | 0.4 % | claude 2.3 % of a core, RemoteDesktopCompanion 0.8 % of a core, SpotifyLauncher 0.8 % of a core | 39.0 | 1245.0 | 0x0000000000000001 |

GPU readings from: nvml ({'nvml': 16, 'nvidia-smi': 0, 'none': 0})

NVIDIA after the run: P0 39 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001

| Check | Status | Detail |
|---|---|---|
| P6 thermal (after run) | PASS | NVIDIA P0 39 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001 |

### Thermal pauses

Guard on: pause at or above 78 C, resume below 47 C; 0 pause(s), 0 s paused (never timed; a paused run is not INVALID by itself).

Pinned: child_affinity_mask 0x30, child_priority HIGH on the launched process only (job priority limit refused: WinError 1314, no privilege), wrapper_affinity_mask 0xffcf, wrapper_affinity_before 0xffff

Launcher waits before this run: cooldown_s 1.0, quiet_s 189.0

| Box | Start UTC | End UTC | Seconds |
|---|---|---|---|
| preflight | 2026-11-17T05:55:48.209+00:00 | 2026-11-17T05:55:56.705+00:00 | 8.496 |
| command | 2026-11-17T05:55:56.712+00:00 | 2026-11-17T06:28:27.142+00:00 | 1950.43 |
