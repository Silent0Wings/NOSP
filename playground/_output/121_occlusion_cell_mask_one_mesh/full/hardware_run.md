# Measured run: VALID

- command: `cmd /c call C:\Users\Gica\Github_Clones\NOSP-\playground\121_occlusion_cell_mask_one_mesh\run_all.bat`
- started 2026-11-17T19:36:30+00:00, ended 2026-11-17T20:50:58+00:00, 4468 s; command exit code 4
- mode: record-only; wrapper exit code 4

### Before the run
- collected: 2026-11-17T19:36:30+00:00
- CPU: AMD Ryzen 9 5900HS with Radeon Graphics (8 cores / 16 threads); RAM 31.4 GB
- OS: Microsoft Windows 11 Pro 10.0.26200
- GPUs: Meta Virtual Monitor (driver 11.1.45.729); NVIDIA GeForce RTX 3080 Laptop GPU (driver 32.0.16.1088); AMD Radeon(TM) Graphics (driver 31.0.21924.61)
- power: BatteryStatus 2; plan Turbo

| Check | Status | Detail |
|---|---|---|
| P1 machine | PASS | amd-5900hs-laptop (AMD Ryzen 9 5900HS with Radeon Graphics) |
| P2 gpu | WARN | hybrid machine (NVIDIA GeForce RTX 3080 Laptop GPU, AMD Radeon(TM) Graphics): pass --expect-gpu and check the report's renderer line |
| P3 power | PASS | AC (BatteryStatus 2); plan Turbo = registry |
| P4 load | PASS | foreign CPU load 0.3 % (limit 8 %, provisional); top: MSPCManagerCore 1.6 % of a core, ArmouryCrate.UserSessionHelper 1.6 % of a core, PowerToys.MouseWithoutBorders 0.8 % of a core |
| P6 thermal | PASS | NVIDIA P8 33 C 210 MHz of 2100 MHz, reasons 0x0000000000000001; CPU performance 115.6 % of base, CPU temperature unreadable (needs admin) |

### During the run

| Check | Status | Detail |
|---|---|---|
| P4 load (during) | PASS | foreign load during #1 0.8 % / during #2 0.4 % / during #3 0.8 % / during #4 0 % / during #5 0.2 % / during #6 0.1 % / during #7 0.1 % / during #8 0.3 % / during #9 0 % / during #10 0.4 % / during #11 0.3 % / during #12 0.3 % / during #13 0.2 % / during #14 0.3 % / during #15 0.1 % / during #16 0.2 % / during #17 0.3 % / during #18 0.5 % / during #19 0.1 % / during #20 0.5 % / during #21 0.4 % / during #22 0.1 % / during #23 0.5 % / during #24 0.1 % / during #25 2.3 % / during #26 2 % / during #27 0.3 % / during #28 0.3 % / during #29 0.5 % / during #30 0.3 % / during #31 0.2 % / during #32 0.4 % / during #33 0.5 % / during #34 0.3 % / during #35 0.1 % / during #36 0.3 % / end 0.2 % (limit 8 %) |

| Sample | UTC | Foreign load | Top foreign processes | GPU C | SM MHz | Reasons |
|---|---|---|---|---|---|---|
| during #1 | 2026-11-17T19:38:33Z | 0.8 % | MSPCManagerCore 2.3 % of a core, CrossDeviceService 2.3 % of a core, MSPCManagerService 1.5 % of a core | 61.0 | 1830.0 | 0x0000000000000000 |
| during #2 | 2026-11-17T19:40:37Z | 0.4 % | ArmouryCrate.DenoiseAI 2.3 % of a core, OVRServer_x64 0.8 % of a core, SpotifyLauncher 0.8 % of a core | 64.0 | 1830.0 | 0x0000000000000000 |
| during #3 | 2026-11-17T19:42:40Z | 0.8 % | OneDrive.Sync.Service 1.5 % of a core, ArmouryCrate.DenoiseAI 1.5 % of a core, AcPowerNotification 1.5 % of a core | 64.0 | 1725.0 | 0x0000000000000004 (SW power cap) |
| during #4 | 2026-11-17T19:44:44Z | 0 % | PowerToys.MouseWithoutBorders 0.8 % of a core | 65.0 | 1830.0 | 0x0000000000000000 |
| during #5 | 2026-11-17T19:46:47Z | 0.2 % | claude 1.6 % of a core, SpotifyLauncher 0.8 % of a core, claude 0.8 % of a core | 64.0 | 1830.0 | 0x0000000000000000 |
| during #6 | 2026-11-17T19:48:51Z | 0.1 % | claude 0.8 % of a core, AMDRSSrcExt 0.8 % of a core | 67.0 | 1830.0 | 0x0000000000000000 |
| during #7 | 2026-11-17T19:50:54Z | 0.1 % | claude 1.6 % of a core, RadeonSoftware 0.8 % of a core | 64.0 | 1830.0 | 0x0000000000000000 |
| during #8 | 2026-11-17T19:52:58Z | 0.3 % | claude 2.3 % of a core, OVRServer_x64 1.6 % of a core, AcPowerNotification 0.8 % of a core | 60.0 | 1830.0 | 0x0000000000000000 |
| during #9 | 2026-11-17T19:55:01Z | 0 % | claude 0.8 % of a core | 65.0 | 1830.0 | 0x0000000000000004 (SW power cap) |
| during #10 | 2026-11-17T19:57:05Z | 0.4 % | claude 1.5 % of a core, ChatGPT 1.5 % of a core, SpotifyLauncher 0.8 % of a core | 66.0 | 1830.0 | 0x0000000000000000 |
| during #11 | 2026-11-17T19:59:08Z | 0.3 % | claude 1.5 % of a core, explorer 0.8 % of a core, claude 0.8 % of a core | 63.0 | 1830.0 | 0x0000000000000000 |
| during #12 | 2026-11-17T20:01:11Z | 0.3 % | claude 0.8 % of a core, explorer 0.8 % of a core, SpotifyLauncher 0.8 % of a core | 66.0 | 1800.0 | 0x0000000000000004 (SW power cap) |
| during #13 | 2026-11-17T20:03:15Z | 0.2 % | OVRServer_x64 1.6 % of a core, SpotifyLauncher 0.8 % of a core, RadeonSoftware 0.8 % of a core | 69.0 | 1740.0 | 0x0000000000000004 (SW power cap) |
| during #14 | 2026-11-17T20:05:18Z | 0.3 % | claude 2.3 % of a core, OVRServer_x64 0.8 % of a core, explorer 0.8 % of a core | 66.0 | 1830.0 | 0x0000000000000000 |
| during #15 | 2026-11-17T20:07:22Z | 0.1 % | SpotifyLauncher 0.8 % of a core, OVRServer_x64 0.8 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core | 64.0 | 1830.0 | 0x0000000000000000 |
| during #16 | 2026-11-17T20:09:25Z | 0.2 % | claude 1.5 % of a core, PowerToys.MouseWithoutBorders 0.8 % of a core, nvcontainer 0.8 % of a core | 68.0 | 1770.0 | 0x0000000000000004 (SW power cap) |
| during #17 | 2026-11-17T20:11:29Z | 0.3 % | claude 1.5 % of a core, claude 0.8 % of a core, CrossDeviceService 0.8 % of a core | 68.0 | 1770.0 | 0x0000000000000004 (SW power cap) |
| during #18 | 2026-11-17T20:13:32Z | 0.5 % | AcPowerNotification 2.3 % of a core, claude 1.6 % of a core, OneDrive.Sync.Service 0.8 % of a core | 69.0 | 1815.0 | 0x0000000000000004 (SW power cap) |
| during #19 | 2026-11-17T20:15:36Z | 0.1 % | FortiTray 0.8 % of a core, ChatGPT 0.8 % of a core | 69.0 | 1770.0 | 0x0000000000000004 (SW power cap) |
| during #20 | 2026-11-17T20:17:39Z | 0.5 % | syncthing 3.1 % of a core, RadeonSoftware 1.6 % of a core, bash 1.6 % of a core | 69.0 | 1785.0 | 0x0000000000000000 |
| during #21 | 2026-11-17T20:19:43Z | 0.4 % | ChatGPT 1.5 % of a core, claude 0.8 % of a core, CrossDeviceService 0.8 % of a core | 67.0 | 1815.0 | 0x0000000000000000 |
| during #22 | 2026-11-17T20:21:46Z | 0.1 % | OVRServer_x64 0.8 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core | 69.0 | 1725.0 | 0x0000000000000004 (SW power cap) |
| during #23 | 2026-11-17T20:23:50Z | 0.5 % | ArmouryCrate.UserSessionHelper 1.6 % of a core, codex-computer-use-swift 0.8 % of a core, codex 0.8 % of a core | 70.0 | 1785.0 | 0x0000000000000004 (SW power cap) |
| during #24 | 2026-11-17T20:25:54Z | 0.1 % | RadeonSoftware 0.8 % of a core, claude 0.8 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core | 69.0 | 1815.0 | 0x0000000000000004 (SW power cap) |
| during #25 | 2026-11-17T20:27:57Z | 2.3 % | BackgroundDownload 31.8 % of a core, AcPowerNotification 1.6 % of a core, claude 0.8 % of a core | 69.0 | 1785.0 | 0x0000000000000004 (SW power cap) |
| during #26 | 2026-11-17T20:30:01Z | 2 % | BackgroundDownload 24.8 % of a core, CrossDeviceService 3.1 % of a core, ArmouryCrate.UserSessionHelper 1.6 % of a core | 70.0 | 1815.0 | 0x0000000000000000 |
| during #27 | 2026-11-17T20:32:05Z | 0.3 % | ChatGPT 1.6 % of a core, OneDrive 0.8 % of a core, OVRServer_x64 0.8 % of a core | 69.0 | 1815.0 | 0x0000000000000004 (SW power cap) |
| during #28 | 2026-11-17T20:34:08Z | 0.3 % | OVRServer_x64 1.5 % of a core, AcPowerNotification 1.5 % of a core, syncthing 0.8 % of a core | 69.0 | 1815.0 | 0x0000000000000000 |
| during #29 | 2026-11-17T20:36:12Z | 0.5 % | ArmouryCrate.UserSessionHelper 1.6 % of a core, ArmouryCrate.DenoiseAI 1.6 % of a core, CrossDeviceService 0.8 % of a core | 69.0 | 1710.0 | 0x0000000000000004 (SW power cap) |
| during #30 | 2026-11-17T20:38:15Z | 0.3 % | ArmouryCrate.UserSessionHelper 1.5 % of a core, PowerToys.MouseWithoutBorders 0.8 % of a core, RadeonSoftware 0.8 % of a core | 70.0 | 1785.0 | 0x0000000000000004 (SW power cap) |
| during #31 | 2026-11-17T20:40:19Z | 0.2 % | claude 0.8 % of a core, SpotifyLauncher 0.8 % of a core, ChatGPT 0.8 % of a core | 70.0 | 1800.0 | 0x0000000000000004 (SW power cap) |
| during #32 | 2026-11-17T20:42:22Z | 0.4 % | claude 2.3 % of a core, claude 1.5 % of a core, claude 0.8 % of a core | 70.0 | 1785.0 | 0x0000000000000004 (SW power cap) |
| during #33 | 2026-11-17T20:44:26Z | 0.5 % | claude 2.3 % of a core, ChatGPT 1.6 % of a core, ChatGPT 1.6 % of a core | 69.0 | 1785.0 | 0x0000000000000004 (SW power cap) |
| during #34 | 2026-11-17T20:46:30Z | 0.3 % | claude 0.8 % of a core, claude 0.8 % of a core, RadeonSoftware 0.8 % of a core | 69.0 | 1785.0 | 0x0000000000000004 (SW power cap) |
| during #35 | 2026-11-17T20:48:33Z | 0.1 % | syncthing 0.8 % of a core, OVRServer_x64 0.8 % of a core, claude 0.8 % of a core | 69.0 | 1785.0 | 0x0000000000000004 (SW power cap) |
| during #36 | 2026-11-17T20:50:37Z | 0.3 % | RadeonSoftware 1.5 % of a core, RuntimeBroker 0.8 % of a core, claude 0.8 % of a core | 68.0 | 1815.0 | 0x0000000000000004 (SW power cap) |
| end | 2026-11-17T20:50:58Z | 0.2 % | OVRServer_x64 0.8 % of a core, RadeonSoftware 0.8 % of a core, claude 0.8 % of a core | 53.0 | 210.0 | 0x0000000000000001 |

GPU readings from: nvml ({'nvml': 37, 'nvidia-smi': 0, 'none': 0})

NVIDIA after the run: P8 55 C 210 MHz of 2100 MHz, reasons 0x0000000000000001

| Check | Status | Detail |
|---|---|---|
| P6 thermal (after run) | PASS | NVIDIA P8 55 C 210 MHz of 2100 MHz, reasons 0x0000000000000001 |

### Thermal pauses

Guard on: pause at or above 78 C, resume below 47 C; 0 pause(s), 0 s paused (never timed; a paused run is not INVALID by itself).

Pinned: child_affinity_mask 0x30, child_priority HIGH on the launched process only (job priority limit refused: WinError 1314, no privilege), wrapper_affinity_mask 0xffcf, wrapper_affinity_before 0xffff

Launcher waits before this run: cooldown_s 0.0, quiet_s 182.0

| Box | Start UTC | End UTC | Seconds |
|---|---|---|---|
| preflight | 2026-11-17T19:36:22.816+00:00 | 2026-11-17T19:36:30.404+00:00 | 7.588 |
| command | 2026-11-17T19:36:30.410+00:00 | 2026-11-17T20:50:55.338+00:00 | 4464.93 |
