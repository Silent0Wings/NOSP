# Measured run: INVALID: measured under foreign load

- command: `cmd /c call C:\Users\Gica\Github_Clones\NOSP-\playground\149_gpu_resident_visibility\run_all.bat`
- started 2026-11-19T02:59:57+00:00, ended 2026-11-19T04:28:32+00:00, 5316 s; command exit code 0
- mode: record-only; wrapper exit code 0

### Before the run
- collected: 2026-11-19T02:59:57+00:00
- CPU: AMD Ryzen 9 5900HS with Radeon Graphics (8 cores / 16 threads); RAM 31.4 GB
- OS: Microsoft Windows 11 Pro 10.0.26200
- GPUs: Meta Virtual Monitor (driver 11.1.45.729); NVIDIA GeForce RTX 3080 Laptop GPU (driver 32.0.16.1088); AMD Radeon(TM) Graphics (driver 31.0.21924.61)
- power: BatteryStatus 2; plan Turbo

| Check | Status | Detail |
|---|---|---|
| P1 machine | PASS | amd-5900hs-laptop (AMD Ryzen 9 5900HS with Radeon Graphics) |
| P2 gpu | WARN | hybrid machine (NVIDIA GeForce RTX 3080 Laptop GPU, AMD Radeon(TM) Graphics): pass --expect-gpu and check the report's renderer line |
| P3 power | PASS | AC (BatteryStatus 2); plan Turbo = registry |
| P4 load | PASS | foreign CPU load 0.8 % (limit 8 %, provisional); top: claude 4.6 % of a core, CrossDeviceService 2.3 % of a core, AMDRSSrcExt 1.5 % of a core |
| P6 thermal | PASS | NVIDIA P0 35 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001; CPU performance 124.9 % of base, CPU temperature unreadable (needs admin) |

### During the run

| Check | Status | Detail |
|---|---|---|
| P4 load (during) | FAIL | foreign load during #1 0.4 % / during #2 2.1 % / during #3 6.2 % / during #4 0 % / during #5 0.1 % / during #6 0.3 % / during #7 0.2 % / during #8 4 % / during #9 0.5 % / during #10 0.4 % / during #11 0.2 % / during #12 0 % / during #13 0.2 % / during #14 0.1 % / during #15 0.4 % / during #16 0.2 % / during #17 0.4 % / during #18 0.2 % / during #19 38.1 % / during #20 0.1 % / during #21 0.3 % / during #22 0.2 % / during #23 0.2 % / during #24 0.3 % / during #25 0.2 % / during #26 0 % / during #27 0.3 % / during #28 0.3 % / during #29 0.1 % / during #30 0 % / during #31 0 % / during #32 0.1 % / during #33 0.2 % / during #34 0.1 % / during #35 8.4 % / during #36 0.3 % / during #37 0.2 % / during #38 0.2 % / during #39 0.3 % / during #40 0.1 % / during #41 0.1 % / during #42 0.3 % / during #43 0.6 % / end 0 % (limit 8 %); worst at during #19: git 532.4 % of a core, GitHubDesktop 29.4 % of a core, GitHubDesktop 28.7 % of a core |

| Sample | UTC | Foreign load | Top foreign processes | GPU C | SM MHz | Reasons |
|---|---|---|---|---|---|---|
| during #1 | 2026-11-19T03:02:00Z | 0.4 % | claude 2.3 % of a core, explorer 1.5 % of a core, OVRServer_x64 0.8 % of a core | 49.0 | 1815.0 | 0x0000000000000000 |
| during #2 | 2026-11-19T03:04:03Z | 2.1 % | claude 6.2 % of a core, claude 5.4 % of a core, claude 4.6 % of a core | 54.0 | 1830.0 | 0x0000000000000000 |
| during #3 | 2026-11-19T03:06:08Z | 6.2 % | claude 28.4 % of a core, GitHubDesktop 27.7 % of a core, GitHubDesktop 25.4 % of a core | 54.0 | 1830.0 | 0x0000000000000000 |
| during #4 | 2026-11-19T03:08:11Z | 0 % | claude 0.8 % of a core | 53.0 | 1830.0 | 0x0000000000000000 |
| during #5 | 2026-11-19T03:10:15Z | 0.1 % | claude 0.8 % of a core, claude 0.8 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core | 53.0 | 1830.0 | 0x0000000000000000 |
| during #6 | 2026-11-19T03:12:18Z | 0.3 % | ArmouryCrate.UserSessionHelper 3.1 % of a core, explorer 0.8 % of a core, chrome 0.8 % of a core | 53.0 | 1830.0 | 0x0000000000000000 |
| during #7 | 2026-11-19T03:14:21Z | 0.2 % | OVRServer_x64 1.6 % of a core, syncthing 0.8 % of a core, claude 0.8 % of a core | 48.0 | 1815.0 | 0x0000000000000000 |
| during #8 | 2026-11-19T03:16:25Z | 4 % | RuntimeBroker 36.4 % of a core, sihost 19.4 % of a core, claude 3.1 % of a core | 51.0 | 1830.0 | 0x0000000000000000 |
| during #9 | 2026-11-19T03:18:28Z | 0.5 % | claude 3.1 % of a core, RadeonSoftware 0.8 % of a core, claude 0.8 % of a core | 51.0 | 1830.0 | 0x0000000000000000 |
| during #10 | 2026-11-19T03:20:32Z | 0.4 % | claude 2.3 % of a core, OVRServer_x64 1.5 % of a core, PowerToys.MouseWithoutBorders 0.8 % of a core | 57.0 | 1830.0 | 0x0000000000000000 |
| during #11 | 2026-11-19T03:22:36Z | 0.2 % | GitHubDesktop 0.8 % of a core, GitHubDesktop 0.8 % of a core, explorer 0.8 % of a core | 53.0 | 1830.0 | 0x0000000000000000 |
| during #12 | 2026-11-19T03:24:39Z | 0 % | none | 55.0 | 1830.0 | 0x0000000000000000 |
| during #13 | 2026-11-19T03:26:42Z | 0.2 % | claude 0.8 % of a core, OVRServer_x64 0.8 % of a core, AcPowerNotification 0.8 % of a core | 55.0 | 1830.0 | 0x0000000000000000 |
| during #14 | 2026-11-19T03:28:46Z | 0.1 % | RadeonSoftware 0.8 % of a core, claude 0.8 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core | 53.0 | 1830.0 | 0x0000000000000000 |
| during #15 | 2026-11-19T03:30:49Z | 0.4 % | claude 2.3 % of a core, ArmouryCrate.UserSessionHelper 2.3 % of a core, nvcontainer 0.8 % of a core | 54.0 | 1830.0 | 0x0000000000000000 |
| during #16 | 2026-11-19T03:32:53Z | 0.2 % | PowerToys 0.8 % of a core, SpotifyLauncher 0.8 % of a core, GitHubDesktop 0.8 % of a core | 55.0 | 1830.0 | 0x0000000000000000 |
| during #17 | 2026-11-19T03:34:56Z | 0.4 % | claude 2.3 % of a core, GitHubDesktop 1.6 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core | 55.0 | 1830.0 | 0x0000000000000000 |
| during #18 | 2026-11-19T03:37:00Z | 0.2 % | CrossDeviceResume 0.8 % of a core, GitHubDesktop 0.8 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core | 50.0 | 1830.0 | 0x0000000000000000 |
| during #19 | 2026-11-19T03:39:04Z | 38.1 % | git 532.4 % of a core, GitHubDesktop 29.4 % of a core, GitHubDesktop 28.7 % of a core | 53.0 | 1830.0 | 0x0000000000000004 (SW power cap) |
| during #20 | 2026-11-19T03:41:08Z | 0.1 % | claude 0.8 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core | 56.0 | 1830.0 | 0x0000000000000000 |
| during #21 | 2026-11-19T03:43:11Z | 0.3 % | claude 2.3 % of a core, AcPowerNotification 1.6 % of a core, explorer 0.8 % of a core | 56.0 | 1830.0 | 0x0000000000000000 |
| during #22 | 2026-11-19T03:45:15Z | 0.2 % | AcPowerNotification 2.3 % of a core, SpotifyLauncher 0.8 % of a core, OVRServer_x64 0.8 % of a core | 51.0 | 1830.0 | 0x0000000000000000 |
| during #23 | 2026-11-19T03:47:18Z | 0.2 % | ArmouryCrate.UserSessionHelper 1.5 % of a core, claude 0.8 % of a core, claude 0.8 % of a core | 58.0 | 1830.0 | 0x0000000000000000 |
| during #24 | 2026-11-19T03:49:21Z | 0.3 % | CrossDeviceService 1.6 % of a core, OVRServer_x64 1.6 % of a core, chrome 0.8 % of a core | 60.0 | 1830.0 | 0x0000000000000000 |
| during #25 | 2026-11-19T03:51:25Z | 0.2 % | claude 3.1 % of a core | 60.0 | 1830.0 | 0x0000000000000000 |
| during #26 | 2026-11-19T03:53:28Z | 0 % | none | 57.0 | 1830.0 | 0x0000000000000000 |
| during #27 | 2026-11-19T03:55:32Z | 0.3 % | claude 1.6 % of a core, SpotifyLauncher 0.8 % of a core, sihost 0.8 % of a core | 57.0 | 1830.0 | 0x0000000000000000 |
| during #28 | 2026-11-19T03:57:35Z | 0.3 % | syncthing 3.1 % of a core, claude 2.3 % of a core | 60.0 | 1830.0 | 0x0000000000000000 |
| during #29 | 2026-11-19T03:59:39Z | 0.1 % | claude 1.5 % of a core, explorer 0.8 % of a core | 59.0 | 1830.0 | 0x0000000000000000 |
| during #30 | 2026-11-19T04:01:42Z | 0 % | claude 0.8 % of a core | 57.0 | 1830.0 | 0x0000000000000000 |
| during #31 | 2026-11-19T04:03:46Z | 0 % | chrome 0.8 % of a core | 60.0 | 1830.0 | 0x0000000000000000 |
| during #32 | 2026-11-19T04:05:49Z | 0.1 % | ArmouryCrate.UserSessionHelper 1.6 % of a core, RadeonSoftware 0.8 % of a core | 61.0 | 1830.0 | 0x0000000000000000 |
| during #33 | 2026-11-19T04:07:52Z | 0.2 % | chrome 0.8 % of a core, GitHubDesktop 0.8 % of a core, ArmouryCrate.DenoiseAI 0.8 % of a core | 61.0 | 1830.0 | 0x0000000000000000 |
| during #34 | 2026-11-19T04:09:56Z | 0.1 % | claude 0.8 % of a core, chrome 0.8 % of a core, AMDRSSrcExt 0.8 % of a core | 59.0 | 1830.0 | 0x0000000000000000 |
| during #35 | 2026-11-19T04:11:59Z | 8.4 % | git 108.4 % of a core, GitHubDesktop 12.4 % of a core, GitHubDesktop 10.8 % of a core | 63.0 | 1830.0 | 0x0000000000000000 |
| during #36 | 2026-11-19T04:14:03Z | 0.3 % | PowerToys.ColorPickerUI 0.8 % of a core, RuntimeBroker 0.8 % of a core, syncthing 0.8 % of a core | 63.0 | 1830.0 | 0x0000000000000000 |
| during #37 | 2026-11-19T04:16:06Z | 0.2 % | OVRServer_x64 1.5 % of a core, RadeonSoftware 0.8 % of a core, CrossDeviceService 0.8 % of a core | 63.0 | 1830.0 | 0x0000000000000004 (SW power cap) |
| during #38 | 2026-11-19T04:18:10Z | 0.2 % | claude 3.1 % of a core | 61.0 | 1830.0 | 0x0000000000000000 |
| during #39 | 2026-11-19T04:20:13Z | 0.3 % | CrossDeviceService 1.5 % of a core, claude 1.5 % of a core, pwsh 0.8 % of a core | 59.0 | 1830.0 | 0x0000000000000000 |
| during #40 | 2026-11-19T04:22:17Z | 0.1 % | claude 1.6 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core | 60.0 | 1830.0 | 0x0000000000000000 |
| during #41 | 2026-11-19T04:24:20Z | 0.1 % | RemoteDesktopCompanion 0.8 % of a core, claude 0.8 % of a core, ArmouryCrate.DenoiseAI 0.8 % of a core | 60.0 | 1830.0 | 0x0000000000000000 |
| during #42 | 2026-11-19T04:26:24Z | 0.3 % | CrossDeviceService 2.3 % of a core, claude 2.3 % of a core, RadeonSoftware 0.8 % of a core | 61.0 | 1830.0 | 0x0000000000000000 |
| during #43 | 2026-11-19T04:28:27Z | 0.6 % | claude 6.2 % of a core, claude 3.1 % of a core, SpotifyLauncher 0.8 % of a core | 58.0 | 1245.0 | 0x0000000000000001 |
| end | 2026-11-19T04:28:31Z | 0 % | OVRServer_x64 0.8 % of a core | 58.0 | 1245.0 | 0x0000000000000001 |

GPU readings from: nvml ({'nvml': 44, 'nvidia-smi': 0, 'none': 0})

NVIDIA after the run: P0 52 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001

| Check | Status | Detail |
|---|---|---|
| P6 thermal (after run) | PASS | NVIDIA P0 52 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001 |

### Thermal pauses

Guard on: pause at or above 78 C, resume below 47 C; 0 pause(s), 0 s paused (never timed; a paused run is not INVALID by itself).

Pinned: child_affinity_mask 0x30, child_priority HIGH on the launched process only (job priority limit refused: WinError 1314, no privilege), wrapper_affinity_mask 0xffcf, wrapper_affinity_before 0xffff

Launcher waits before this run: cooldown_s 2.0, quiet_s 189.0

| Box | Start UTC | End UTC | Seconds |
|---|---|---|---|
| preflight | 2026-11-19T02:59:48.580+00:00 | 2026-11-19T02:59:57.017+00:00 | 8.438 |
| command | 2026-11-19T02:59:57.024+00:00 | 2026-11-19T04:28:24.375+00:00 | 5307.35 |
