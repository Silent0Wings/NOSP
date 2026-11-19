# Measured run: VALID

- command: `cmd /c call C:\Users\Gica\Github_Clones\NOSP-\playground\149_gpu_resident_visibility\run_all.bat --from timing`
- started 2026-11-19T13:21:21+00:00, ended 2026-11-19T14:49:26+00:00, 5285 s; command exit code 0
- mode: record-only; wrapper exit code 0

### Before the run
- collected: 2026-11-19T13:21:21+00:00
- CPU: AMD Ryzen 9 5900HS with Radeon Graphics (8 cores / 16 threads); RAM 31.4 GB
- OS: Microsoft Windows 11 Pro 10.0.26200
- GPUs: Meta Virtual Monitor (driver 11.1.45.729); NVIDIA GeForce RTX 3080 Laptop GPU (driver 32.0.16.1088); AMD Radeon(TM) Graphics (driver 31.0.21924.61)
- power: BatteryStatus 2; plan Turbo

| Check | Status | Detail |
|---|---|---|
| P1 machine | PASS | amd-5900hs-laptop (AMD Ryzen 9 5900HS with Radeon Graphics) |
| P2 gpu | WARN | hybrid machine (NVIDIA GeForce RTX 3080 Laptop GPU, AMD Radeon(TM) Graphics): pass --expect-gpu and check the report's renderer line |
| P3 power | PASS | AC (BatteryStatus 2); plan Turbo = registry |
| P4 load | PASS | foreign CPU load 0.5 % (limit 8 %, provisional); top: claude 3.9 % of a core, OVRServer_x64 1.5 % of a core, SpotifyLauncher 0.8 % of a core |
| P6 thermal | PASS | NVIDIA P0 31 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001; CPU performance 107.4 % of base, CPU temperature unreadable (needs admin) |

### During the run

| Check | Status | Detail |
|---|---|---|
| P4 load (during) | PASS | foreign load during #1 0.2 % / during #2 0.2 % / during #3 0 % / during #4 0.3 % / during #5 0.2 % / during #6 0.1 % / during #7 0.4 % / during #8 0.3 % / during #9 0.1 % / during #10 0.1 % / during #11 0.4 % / during #12 0.1 % / during #13 0.4 % / during #14 0.2 % / during #15 0.2 % / during #16 0.2 % / during #17 0.5 % / during #18 0.3 % / during #19 0.2 % / during #20 0.6 % / during #21 0.4 % / during #22 0.5 % / during #23 0 % / during #24 0.1 % / during #25 0 % / during #26 0.2 % / during #27 0.9 % / during #28 0.5 % / during #29 0.4 % / during #30 0.2 % / during #31 0.2 % / during #32 0.3 % / during #33 2.1 % / during #34 0.5 % / during #35 0.5 % / during #36 0.5 % / during #37 0.4 % / during #38 0.2 % / during #39 0.3 % / during #40 0.3 % / during #41 0 % / during #42 0 % / end 0.4 % (limit 8 %) |

| Sample | UTC | Foreign load | Top foreign processes | GPU C | SM MHz | Reasons |
|---|---|---|---|---|---|---|
| during #1 | 2026-11-19T13:23:24Z | 0.2 % | claude 1.6 % of a core, OVRServer_x64 0.8 % of a core, claude 0.8 % of a core | 53.0 | 1800.0 | 0x0000000000000000 |
| during #2 | 2026-11-19T13:25:28Z | 0.2 % | claude 0.8 % of a core, claude 0.8 % of a core, AcPowerNotification 0.8 % of a core | 54.0 | 1830.0 | 0x0000000000000000 |
| during #3 | 2026-11-19T13:27:31Z | 0 % | OVRServer_x64 0.8 % of a core | 49.0 | 1800.0 | 0x0000000000000000 |
| during #4 | 2026-11-19T13:29:35Z | 0.3 % | syncthing 3.9 % of a core, claude 0.8 % of a core | 55.0 | 1830.0 | 0x0000000000000000 |
| during #5 | 2026-11-19T13:31:38Z | 0.2 % | ArmouryCrate.UserSessionHelper 1.6 % of a core, tailscale-ipn 0.8 % of a core, claude 0.8 % of a core | 55.0 | 1830.0 | 0x0000000000000000 |
| during #6 | 2026-11-19T13:33:42Z | 0.1 % | claude 0.8 % of a core, claude 0.8 % of a core | 50.0 | 1830.0 | 0x0000000000000000 |
| during #7 | 2026-11-19T13:35:45Z | 0.4 % | claude 3.9 % of a core, PowerToys.MouseWithoutBorders 0.8 % of a core, claude 0.8 % of a core | 52.0 | 1830.0 | 0x0000000000000000 |
| during #8 | 2026-11-19T13:37:48Z | 0.3 % | claude 1.6 % of a core, CrossDeviceService 0.8 % of a core, OVRServer_x64 0.8 % of a core | 53.0 | 1830.0 | 0x0000000000000000 |
| during #9 | 2026-11-19T13:39:52Z | 0.1 % | CrossDeviceService 1.5 % of a core, claude 0.8 % of a core | 49.0 | 1800.0 | 0x0000000000000000 |
| during #10 | 2026-11-19T13:41:55Z | 0.1 % | claude 1.6 % of a core, OVRServer_x64 0.8 % of a core | 57.0 | 1830.0 | 0x0000000000000000 |
| during #11 | 2026-11-19T13:43:59Z | 0.4 % | syncthing 1.5 % of a core, RadeonSoftware 0.8 % of a core, syncthing 0.8 % of a core | 57.0 | 1830.0 | 0x0000000000000000 |
| during #12 | 2026-11-19T13:46:02Z | 0.1 % | RadeonSoftware 0.8 % of a core, explorer 0.8 % of a core, AcPowerNotification 0.8 % of a core | 54.0 | 1830.0 | 0x0000000000000000 |
| during #13 | 2026-11-19T13:48:06Z | 0.4 % | AcPowerNotification 2.3 % of a core, claude 1.5 % of a core, SpotifyLauncher 0.8 % of a core | 56.0 | 1830.0 | 0x0000000000000000 |
| during #14 | 2026-11-19T13:50:09Z | 0.2 % | OVRServer_x64 1.6 % of a core, ArmouryCrate.DenoiseAI 0.8 % of a core, OneDrive 0.8 % of a core | 57.0 | 1830.0 | 0x0000000000000000 |
| during #15 | 2026-11-19T13:52:13Z | 0.2 % | claude 0.8 % of a core, claude 0.8 % of a core, claude 0.8 % of a core | 55.0 | 1830.0 | 0x0000000000000000 |
| during #16 | 2026-11-19T13:54:16Z | 0.2 % | claude 3.1 % of a core, nvcontainer 0.8 % of a core | 56.0 | 1830.0 | 0x0000000000000000 |
| during #17 | 2026-11-19T13:56:20Z | 0.5 % | claude 3.9 % of a core, OneDrive.Sync.Service 0.8 % of a core, RuntimeBroker 0.8 % of a core | 55.0 | 1830.0 | 0x0000000000000000 |
| during #18 | 2026-11-19T13:58:23Z | 0.3 % | claude 0.8 % of a core, RadeonSoftware 0.8 % of a core, RuntimeBroker 0.8 % of a core | 55.0 | 1830.0 | 0x0000000000000000 |
| during #19 | 2026-11-19T14:00:26Z | 0.2 % | ArmouryCrate.DenoiseAI 1.6 % of a core, AcPowerNotification 1.6 % of a core, PowerToys.MouseWithoutBorders 0.8 % of a core | 58.0 | 1830.0 | 0x0000000000000000 |
| during #20 | 2026-11-19T14:02:30Z | 0.6 % | CrossDeviceService 1.6 % of a core, explorer 1.6 % of a core, claude 1.6 % of a core | 54.0 | 1830.0 | 0x0000000000000000 |
| during #21 | 2026-11-19T14:04:33Z | 0.4 % | syncthing 3.9 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core, claude 0.8 % of a core | 54.0 | 1830.0 | 0x0000000000000000 |
| during #22 | 2026-11-19T14:06:37Z | 0.5 % | claude 2.3 % of a core, ArmouryCrate.UserSessionHelper 1.5 % of a core, OVRServer_x64 0.8 % of a core | 55.0 | 1830.0 | 0x0000000000000000 |
| during #23 | 2026-11-19T14:08:40Z | 0 % | none | 59.0 | 1830.0 | 0x0000000000000000 |
| during #24 | 2026-11-19T14:10:44Z | 0.1 % | RadeonSoftware 0.8 % of a core, claude 0.8 % of a core, claude 0.8 % of a core | 60.0 | 1830.0 | 0x0000000000000000 |
| during #25 | 2026-11-19T14:12:47Z | 0 % | none | 61.0 | 1830.0 | 0x0000000000000000 |
| during #26 | 2026-11-19T14:14:50Z | 0.2 % | claude 1.6 % of a core, CrossDeviceService 0.8 % of a core, asus_framework 0.8 % of a core | 58.0 | 1830.0 | 0x0000000000000000 |
| during #27 | 2026-11-19T14:16:54Z | 0.9 % | claude 3.1 % of a core, claude 1.5 % of a core, TextInputHost 1.5 % of a core | 60.0 | 1830.0 | 0x0000000000000000 |
| during #28 | 2026-11-19T14:18:57Z | 0.5 % | claude 3.9 % of a core, RadeonSoftware 0.8 % of a core, SpotifyLauncher 0.8 % of a core | 59.0 | 1830.0 | 0x0000000000000000 |
| during #29 | 2026-11-19T14:21:01Z | 0.4 % | explorer 1.6 % of a core, ArmouryCrate.DenoiseAI 1.6 % of a core, RadeonSoftware 0.8 % of a core | 59.0 | 1830.0 | 0x0000000000000004 (SW power cap) |
| during #30 | 2026-11-19T14:23:04Z | 0.2 % | OneDrive.Sync.Service 0.8 % of a core, syncthing 0.8 % of a core, claude 0.8 % of a core | 63.0 | 1830.0 | 0x0000000000000000 |
| during #31 | 2026-11-19T14:25:08Z | 0.2 % | claude 0.8 % of a core, CrossDeviceService 0.8 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core | 59.0 | 1800.0 | 0x0000000000000000 |
| during #32 | 2026-11-19T14:27:11Z | 0.3 % | claude 1.6 % of a core, ArmouryCrate.UserSessionHelper 1.6 % of a core, claude 0.8 % of a core | 61.0 | 1830.0 | 0x0000000000000000 |
| during #33 | 2026-11-19T14:29:15Z | 2.1 % | BackgroundDownload 27.2 % of a core, claude 1.6 % of a core, claude 1.6 % of a core | 62.0 | 1830.0 | 0x0000000000000000 |
| during #34 | 2026-11-19T14:31:18Z | 0.5 % | claude 1.5 % of a core, RadeonSoftware 0.8 % of a core, PowerToys.MouseWithoutBorders 0.8 % of a core | 60.0 | 1830.0 | 0x0000000000000000 |
| during #35 | 2026-11-19T14:33:21Z | 0.5 % | claude 1.5 % of a core, syncthing 1.5 % of a core, ArmouryCrate.UserSessionHelper 1.5 % of a core | 60.0 | 1830.0 | 0x0000000000000000 |
| during #36 | 2026-11-19T14:35:25Z | 0.5 % | syncthing 2.3 % of a core, CrossDeviceService 2.3 % of a core, OVRServer_x64 0.8 % of a core | 58.0 | 1830.0 | 0x0000000000000000 |
| during #37 | 2026-11-19T14:37:28Z | 0.4 % | claude 3.9 % of a core, ArmouryCrate.UserSessionHelper 2.3 % of a core, explorer 0.8 % of a core | 60.0 | 1830.0 | 0x0000000000000000 |
| during #38 | 2026-11-19T14:39:32Z | 0.2 % | claude 3.1 % of a core | 58.0 | 1830.0 | 0x0000000000000000 |
| during #39 | 2026-11-19T14:41:35Z | 0.3 % | claude 2.3 % of a core, SpotifyLauncher 0.8 % of a core, PowerToys.PowerLauncher 0.8 % of a core | 59.0 | 1830.0 | 0x0000000000000000 |
| during #40 | 2026-11-19T14:43:39Z | 0.3 % | claude 3.9 % of a core, RadeonSoftware 0.8 % of a core, PowerToys.MouseWithoutBorders 0.8 % of a core | 59.0 | 1830.0 | 0x0000000000000000 |
| during #41 | 2026-11-19T14:45:42Z | 0 % | claude 0.8 % of a core | 58.0 | 1830.0 | 0x0000000000000000 |
| during #42 | 2026-11-19T14:47:46Z | 0 % | claude 0.8 % of a core | 60.0 | 1830.0 | 0x0000000000000000 |
| end | 2026-11-19T14:49:25Z | 0.4 % | claude 2.3 % of a core, claude 0.8 % of a core, OVRServer_x64 0.8 % of a core | 57.0 | 1245.0 | 0x0000000000000001 |

GPU readings from: nvml ({'nvml': 43, 'nvidia-smi': 0, 'none': 0})

NVIDIA after the run: P0 48 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001

| Check | Status | Detail |
|---|---|---|
| P6 thermal (after run) | PASS | NVIDIA P0 48 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001 |

### Thermal pauses

Guard on: pause at or above 78 C, resume below 47 C; 0 pause(s), 0 s paused (never timed; a paused run is not INVALID by itself).

Pinned: child_affinity_mask 0x30, child_priority HIGH on the launched process only (job priority limit refused: WinError 1314, no privilege), wrapper_affinity_mask 0xffcf, wrapper_affinity_before 0xffff

| Box | Start UTC | End UTC | Seconds |
|---|---|---|---|
| preflight | 2026-11-19T13:21:12.406+00:00 | 2026-11-19T13:21:21.487+00:00 | 9.081 |
| command | 2026-11-19T13:21:21.493+00:00 | 2026-11-19T14:49:21.261+00:00 | 5279.77 |
