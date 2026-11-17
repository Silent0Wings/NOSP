# Measured run: PREFLIGHT FAIL (P3 power), ran anyway

- command: `cmd /c call C:\Users\Gica\Github_Clones\NOSP-\playground\141_selection_calibrated_fallback\run_all.bat`
- started 2026-11-17T05:16:52+00:00, ended 2026-11-17T05:48:19+00:00, 1887 s; command exit code 4
- mode: record-only; wrapper exit code 4

### Before the run
- collected: 2026-11-17T05:16:52+00:00
- CPU: AMD Ryzen 9 5900HS with Radeon Graphics (8 cores / 16 threads); RAM 31.4 GB
- OS: Microsoft Windows 11 Pro 10.0.26200
- GPUs: Meta Virtual Monitor (driver 11.1.45.729); NVIDIA GeForce RTX 3080 Laptop GPU (driver 32.0.16.1088); AMD Radeon(TM) Graphics (driver 31.0.21924.61)
- power: BatteryStatus 2; plan Turbo

| Check | Status | Detail |
|---|---|---|
| P1 machine | PASS | amd-5900hs-laptop (AMD Ryzen 9 5900HS with Radeon Graphics) |
| P2 gpu | WARN | hybrid machine (NVIDIA GeForce RTX 3080 Laptop GPU, AMD Radeon(TM) Graphics): pass --expect-gpu and check the report's renderer line |
| P3 power | FAIL | power plan 'Turbo', this machine's runs use 'Performance' (machines.json) |
| P4 load | PASS | foreign CPU load 0.3 % (limit 8 %, provisional); top: RemoteDesktopCompanion 1.5 % of a core, SpotifyLauncher 0.8 % of a core, OVRServer_x64 0.8 % of a core |
| P6 thermal | PASS | NVIDIA P0 35 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001; CPU performance 125.7 % of base, CPU temperature unreadable (needs admin) |

### During the run

| Check | Status | Detail |
|---|---|---|
| P4 load (during) | PASS | foreign load during #1 0.2 % / during #2 0.2 % / during #3 0.1 % / during #4 0.3 % / during #5 0.3 % / during #6 2.1 % / during #7 0.2 % / during #8 0.1 % / during #9 0.1 % / during #10 0.1 % / during #11 0.2 % / during #12 0.2 % / during #13 0.2 % / during #14 0.2 % / during #15 0.3 % / end 0.1 % (limit 8 %) |

| Sample | UTC | Foreign load | Top foreign processes | GPU C | SM MHz | Reasons |
|---|---|---|---|---|---|---|
| during #1 | 2026-11-17T05:18:56Z | 0.2 % | explorer 0.8 % of a core, syncthing 0.8 % of a core, claude 0.8 % of a core | 37.0 | 1245.0 | 0x0000000000000001 |
| during #2 | 2026-11-17T05:21:00Z | 0.2 % | AcPowerNotification 1.5 % of a core, RuntimeBroker 0.8 % of a core, RuntimeBroker 0.8 % of a core | 37.0 | 1245.0 | 0x0000000000000001 |
| during #3 | 2026-11-17T05:23:04Z | 0.1 % | pwsh 0.8 % of a core, claude 0.8 % of a core | 37.0 | 1245.0 | 0x0000000000000001 |
| during #4 | 2026-11-17T05:25:09Z | 0.3 % | OVRServer_x64 0.8 % of a core, RemoteDesktopCompanion 0.8 % of a core, SpotifyLauncher 0.8 % of a core | 37.0 | 1245.0 | 0x0000000000000001 |
| during #5 | 2026-11-17T05:27:14Z | 0.3 % | claude 1.5 % of a core, RemoteDesktopCompanion 0.8 % of a core, StartMenuExperienceHost 0.8 % of a core | 37.0 | 1245.0 | 0x0000000000000001 |
| during #6 | 2026-11-17T05:29:19Z | 2.1 % | BackgroundDownload 28.6 % of a core, syncthing 1.5 % of a core, CrossDeviceService 1.5 % of a core | 37.0 | 1245.0 | 0x0000000000000001 |
| during #7 | 2026-11-17T05:31:24Z | 0.2 % | explorer 0.8 % of a core, RemoteDesktopCompanion 0.8 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core | 37.0 | 1245.0 | 0x0000000000000001 |
| during #8 | 2026-11-17T05:33:29Z | 0.1 % | pwsh 0.8 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core, AcPowerNotification 0.8 % of a core | 37.0 | 1245.0 | 0x0000000000000001 |
| during #9 | 2026-11-17T05:35:33Z | 0.1 % | syncthing 0.8 % of a core, CrossDeviceService 0.8 % of a core | 37.0 | 1245.0 | 0x0000000000000001 |
| during #10 | 2026-11-17T05:37:38Z | 0.1 % | claude 1.5 % of a core | 37.0 | 1170.0 | 0x0000000000000004 (SW power cap) |
| during #11 | 2026-11-17T05:39:43Z | 0.2 % | claude 0.8 % of a core, OVRServer_x64 0.8 % of a core, AMDRSSrcExt 0.8 % of a core | 37.0 | 1245.0 | 0x0000000000000001 |
| during #12 | 2026-11-17T05:41:48Z | 0.2 % | RemoteDesktopCompanion 2.3 % of a core, RuntimeBroker 0.8 % of a core | 37.0 | 1245.0 | 0x0000000000000001 |
| during #13 | 2026-11-17T05:43:53Z | 0.2 % | RuntimeBroker 1.6 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core, RuntimeBroker 0.8 % of a core | 37.0 | 1245.0 | 0x0000000000000001 |
| during #14 | 2026-11-17T05:45:58Z | 0.2 % | ArmouryCrate.DenoiseAI 1.6 % of a core, SpotifyLauncher 0.8 % of a core, claude 0.8 % of a core | 37.0 | 1245.0 | 0x0000000000000001 |
| during #15 | 2026-11-17T05:48:03Z | 0.3 % | claude 1.6 % of a core, RuntimeBroker 0.8 % of a core, SpotifyLauncher 0.8 % of a core | 39.0 | 1245.0 | 0x0000000000000001 |
| end | 2026-11-17T05:48:19Z | 0.1 % | OVRServer_x64 1.6 % of a core, SpotifyLauncher 0.8 % of a core | 39.0 | 1245.0 | 0x0000000000000001 |

GPU readings from: nvml ({'nvml': 16, 'nvidia-smi': 0, 'none': 0})

NVIDIA after the run: P0 39 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001

| Check | Status | Detail |
|---|---|---|
| P6 thermal (after run) | PASS | NVIDIA P0 39 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001 |

### Thermal pauses

Guard on: pause at or above 78 C, resume below 47 C; 0 pause(s), 0 s paused (never timed; a paused run is not INVALID by itself).

Pinned: child_affinity_mask 0x30, child_priority HIGH on the launched process only (job priority limit refused: WinError 1314, no privilege), wrapper_affinity_mask 0xffcf, wrapper_affinity_before 0xffff

Launcher waits before this run: cooldown_s 1.0, quiet_s 191.0

| Box | Start UTC | End UTC | Seconds |
|---|---|---|---|
| preflight | 2026-11-17T05:16:44.121+00:00 | 2026-11-17T05:16:52.638+00:00 | 8.518 |
| command | 2026-11-17T05:16:52.645+00:00 | 2026-11-17T05:48:15.721+00:00 | 1883.08 |
