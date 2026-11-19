# Measured run: INVALID: measured under foreign load

- command: `cmd /c call C:\Users\Gica\Github_Clones\NOSP-\playground\165_configurable_onion_cache\run_all.bat`
- started 2026-11-19T06:34:31+00:00, ended 2026-11-19T09:00:48+00:00, 8777 s; command exit code 0
- mode: record-only; wrapper exit code 0

**THERMAL SLOWDOWN seen** at load samples during #71 (throttle bits 0x20 / 0x40): timings taken then may be slowed; the run is marked, not INVALID.

### Before the run
- collected: 2026-11-19T06:34:31+00:00
- CPU: AMD Ryzen 9 5900HS with Radeon Graphics (8 cores / 16 threads); RAM 31.4 GB
- OS: Microsoft Windows 11 Pro 10.0.26200
- GPUs: Meta Virtual Monitor (driver 11.1.45.729); NVIDIA GeForce RTX 3080 Laptop GPU (driver 32.0.16.1088); AMD Radeon(TM) Graphics (driver 31.0.21924.61)
- power: BatteryStatus 2; plan Turbo

| Check | Status | Detail |
|---|---|---|
| P1 machine | PASS | amd-5900hs-laptop (AMD Ryzen 9 5900HS with Radeon Graphics) |
| P2 gpu | WARN | hybrid machine (NVIDIA GeForce RTX 3080 Laptop GPU, AMD Radeon(TM) Graphics): pass --expect-gpu and check the report's renderer line |
| P3 power | PASS | AC (BatteryStatus 2); plan Turbo = registry |
| P4 load | PASS | foreign CPU load 0.2 % (limit 8 %, provisional); top: claude 3.1 % of a core |
| P6 thermal | PASS | NVIDIA P0 34 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001; CPU performance 123 % of base, CPU temperature unreadable (needs admin) |

### During the run

| Check | Status | Detail |
|---|---|---|
| P4 load (during) | FAIL | foreign load during #1 2.8 % / during #2 0.3 % / during #3 0.1 % / during #4 0.5 % / during #5 0.4 % / during #6 0.4 % / during #7 0.1 % / during #8 0.5 % / during #9 0.3 % / during #10 0.7 % / during #11 0.1 % / during #12 0.2 % / during #13 0.2 % / during #14 0.3 % / during #15 0 % / during #16 0.2 % / during #17 0.3 % / during #18 0.6 % / during #19 0.5 % / during #20 0.1 % / during #21 0.6 % / during #22 0.3 % / during #23 2.4 % / during #24 0 % / during #25 0.1 % / during #26 8.5 % / during #27 6.9 % / during #28 0.4 % / during #29 0.1 % / during #30 0.4 % / during #31 0.3 % / during #32 0.3 % / during #33 0.4 % / during #34 0.3 % / during #35 0.8 % / during #36 0.1 % / during #37 0.2 % / during #38 0.5 % / during #39 0.1 % / during #40 1 % / during #41 0.2 % / during #42 0.2 % / during #43 0.9 % / during #44 1.2 % / during #45 1.2 % / during #46 0.4 % / during #47 0.3 % / during #48 0.6 % / during #49 0.4 % / during #50 0.4 % / during #51 0.1 % / during #52 0.3 % / during #53 0 % / during #54 0.3 % / during #55 2 % / during #56 0.3 % / during #57 0.3 % / during #58 0.2 % / during #59 0 % / during #60 0.2 % / during #61 0.6 % / during #62 0.5 % / during #63 0.1 % / during #64 1 % / during #65 0.3 % / during #66 0.4 % / during #67 0.2 % / during #68 0.3 % / during #69 0.2 % / during #70 0.3 % / during #71 1.6 % / end 0.2 % (limit 8 %); worst at during #26: OneDrive.Sync.Service 130.4 % of a core, OVRServer_x64 1.6 % of a core, claude 1.6 % of a core |

| Sample | UTC | Foreign load | Top foreign processes | GPU C | SM MHz | Reasons |
|---|---|---|---|---|---|---|
| during #1 | 2026-11-19T06:36:34Z | 2.8 % | claude 41.2 % of a core, claude 3.9 % of a core | 53.0 | 1830.0 | 0x0000000000000000 |
| during #2 | 2026-11-19T06:38:37Z | 0.3 % | CrossDeviceService 1.6 % of a core, ArmouryCrate.UserSessionHelper 1.6 % of a core, SpotifyLauncher 0.8 % of a core | 53.0 | 1830.0 | 0x0000000000000000 |
| during #3 | 2026-11-19T06:40:41Z | 0.1 % | RuntimeBroker 0.8 % of a core, claude 0.8 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core | 53.0 | 1830.0 | 0x0000000000000000 |
| during #4 | 2026-11-19T06:42:44Z | 0.5 % | nvcontainer 4.6 % of a core, OVRServer_x64 0.8 % of a core, taskhostw 0.8 % of a core | 53.0 | 1830.0 | 0x0000000000000000 |
| during #5 | 2026-11-19T06:44:48Z | 0.4 % | AcPowerNotification 3.1 % of a core, claude 1.6 % of a core, RadeonSoftware 0.8 % of a core | 54.0 | 1830.0 | 0x0000000000000000 |
| during #6 | 2026-11-19T06:46:51Z | 0.4 % | claude 2.3 % of a core, RuntimeBroker 0.8 % of a core, ShellHost 0.8 % of a core | 51.0 | 1545.0 | 0x0000000000000001 |
| during #7 | 2026-11-19T06:48:55Z | 0.1 % | claude 0.8 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core | 55.0 | 1830.0 | 0x0000000000000000 |
| during #8 | 2026-11-19T06:50:58Z | 0.5 % | claude 4.7 % of a core, CrossDeviceService 1.6 % of a core, claude 0.8 % of a core | 55.0 | 1830.0 | 0x0000000000000000 |
| during #9 | 2026-11-19T06:53:02Z | 0.3 % | explorer 1.6 % of a core, SpotifyLauncher 0.8 % of a core, CrossDeviceService 0.8 % of a core | 57.0 | 1830.0 | 0x0000000000000000 |
| during #10 | 2026-11-19T06:55:05Z | 0.7 % | syncthing 6.2 % of a core, CrossDeviceService 0.8 % of a core, SpotifyLauncher 0.8 % of a core | 58.0 | 1830.0 | 0x0000000000000000 |
| during #11 | 2026-11-19T06:57:08Z | 0.1 % | CrossDeviceService 0.8 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core | 56.0 | 1830.0 | 0x0000000000000000 |
| during #12 | 2026-11-19T06:59:12Z | 0.2 % | RadeonSoftware 0.8 % of a core, SpotifyLauncher 0.8 % of a core, OVRServer_x64 0.8 % of a core | 58.0 | 1830.0 | 0x0000000000000000 |
| during #13 | 2026-11-19T07:01:15Z | 0.2 % | bash 3.1 % of a core | 57.0 | 1830.0 | 0x0000000000000000 |
| during #14 | 2026-11-19T07:03:19Z | 0.3 % | claude 1.6 % of a core, CrossDeviceService 0.8 % of a core, nvcontainer 0.8 % of a core | 56.0 | 1830.0 | 0x0000000000000000 |
| during #15 | 2026-11-19T07:05:22Z | 0 % | AcPowerNotification 0.8 % of a core | 56.0 | 1830.0 | 0x0000000000000000 |
| during #16 | 2026-11-19T07:07:26Z | 0.2 % | MicrosoftStartFeedProvider 0.8 % of a core, nvcontainer 0.8 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core | 52.0 | 1245.0 | 0x0000000000000001 |
| during #17 | 2026-11-19T07:09:29Z | 0.3 % | claude 3.1 % of a core, AcPowerNotification 1.5 % of a core | 56.0 | 1830.0 | 0x0000000000000000 |
| during #18 | 2026-11-19T07:11:33Z | 0.6 % | ArmouryCrate.UserSessionHelper 2.3 % of a core, OVRServer_x64 1.6 % of a core, CrossDeviceService 1.6 % of a core | 56.0 | 1830.0 | 0x0000000000000000 |
| during #19 | 2026-11-19T07:13:36Z | 0.5 % | ArmouryCrate.UserSessionHelper 1.6 % of a core, AcPowerNotification 1.6 % of a core, PowerToys.MouseWithoutBorders 0.8 % of a core | 60.0 | 1830.0 | 0x0000000000000000 |
| during #20 | 2026-11-19T07:15:40Z | 0.1 % | claude 1.6 % of a core, SpotifyLauncher 0.8 % of a core | 61.0 | 1830.0 | 0x0000000000000000 |
| during #21 | 2026-11-19T07:17:43Z | 0.6 % | claude 3.1 % of a core, ArmouryCrate.UserSessionHelper 1.6 % of a core, claude 1.6 % of a core | 62.0 | 1830.0 | 0x0000000000000000 |
| during #22 | 2026-11-19T07:19:47Z | 0.3 % | claude 2.3 % of a core, nvcontainer 0.8 % of a core, explorer 0.8 % of a core | 56.0 | 1830.0 | 0x0000000000000000 |
| during #23 | 2026-11-19T07:21:50Z | 2.4 % | OneDrive.Sync.Service 33.4 % of a core, ArmouryCrate.UserSessionHelper 2.3 % of a core, SpotifyLauncher 0.8 % of a core | 58.0 | 1830.0 | 0x0000000000000000 |
| during #24 | 2026-11-19T07:23:53Z | 0 % | RadeonSoftware 0.8 % of a core | 60.0 | 1830.0 | 0x0000000000000000 |
| during #25 | 2026-11-19T07:25:57Z | 0.1 % | SpotifyLauncher 0.8 % of a core, ArmouryCrate.DenoiseAI 0.8 % of a core | 59.0 | 1830.0 | 0x0000000000000000 |
| during #26 | 2026-11-19T07:28:00Z | 8.5 % | OneDrive.Sync.Service 130.4 % of a core, OVRServer_x64 1.6 % of a core, claude 1.6 % of a core | 57.0 | 1830.0 | 0x0000000000000000 |
| during #27 | 2026-11-19T07:30:04Z | 6.9 % | OneDrive.Sync.Service 108.8 % of a core, OVRServer_x64 0.8 % of a core, claude 0.8 % of a core | 59.0 | 1830.0 | 0x0000000000000000 |
| during #28 | 2026-11-19T07:32:07Z | 0.4 % | ArmouryCrate.UserSessionHelper 1.5 % of a core, sihost 1.5 % of a core, OVRServer_x64 0.8 % of a core | 60.0 | 1830.0 | 0x0000000000000000 |
| during #29 | 2026-11-19T07:34:11Z | 0.1 % | claude 0.8 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core | 59.0 | 1830.0 | 0x0000000000000000 |
| during #30 | 2026-11-19T07:36:14Z | 0.4 % | ArmouryCrate.UserSessionHelper 1.6 % of a core, claude 0.8 % of a core, MicrosoftStartFeedProvider 0.8 % of a core | 54.0 | 1830.0 | 0x0000000000000000 |
| during #31 | 2026-11-19T07:38:17Z | 0.3 % | claude 3.1 % of a core, SpotifyLauncher 0.8 % of a core, RadeonSoftware 0.8 % of a core | 57.0 | 1830.0 | 0x0000000000000000 |
| during #32 | 2026-11-19T07:40:21Z | 0.3 % | claude 3.1 % of a core, explorer 0.8 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core | 58.0 | 1830.0 | 0x0000000000000000 |
| during #33 | 2026-11-19T07:42:24Z | 0.4 % | claude 3.9 % of a core, AcPowerNotification 1.5 % of a core, RadeonSoftware 0.8 % of a core | 60.0 | 1830.0 | 0x0000000000000000 |
| during #34 | 2026-11-19T07:44:28Z | 0.3 % | claude 3.1 % of a core, RuntimeBroker 0.8 % of a core, explorer 0.8 % of a core | 57.0 | 1830.0 | 0x0000000000000000 |
| during #35 | 2026-11-19T07:46:31Z | 0.8 % | claude 4.7 % of a core, ArmouryCrate.UserSessionHelper 2.3 % of a core, ArmouryCrate.DenoiseAI 1.6 % of a core | 59.0 | 1830.0 | 0x0000000000000000 |
| during #36 | 2026-11-19T07:48:35Z | 0.1 % | claude 0.8 % of a core, ArmouryCrate.DenoiseAI 0.8 % of a core | 60.0 | 1830.0 | 0x0000000000000000 |
| during #37 | 2026-11-19T07:50:38Z | 0.2 % | ArmouryCrate.DenoiseAI 1.5 % of a core, RadeonSoftware 0.8 % of a core, claude 0.8 % of a core | 63.0 | 1830.0 | 0x0000000000000000 |
| during #38 | 2026-11-19T07:52:41Z | 0.5 % | claude 3.1 % of a core, ArmouryCrate.UserSessionHelper 2.3 % of a core, RuntimeBroker 0.8 % of a core | 62.0 | 1830.0 | 0x0000000000000000 |
| during #39 | 2026-11-19T07:54:45Z | 0.1 % | claude 0.8 % of a core, claude 0.8 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core | 63.0 | 1830.0 | 0x0000000000000000 |
| during #40 | 2026-11-19T07:56:48Z | 1 % | claude 10 % of a core, nvcontainer 3.1 % of a core, ArmouryCrate.DenoiseAI 1.5 % of a core | 61.0 | 1830.0 | 0x0000000000000000 |
| during #41 | 2026-11-19T07:58:52Z | 0.2 % | RadeonSoftware 0.8 % of a core, SpotifyLauncher 0.8 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core | 61.0 | 1830.0 | 0x0000000000000000 |
| during #42 | 2026-11-19T08:00:55Z | 0.2 % | ArmouryCrate.UserSessionHelper 2.3 % of a core, claude 0.8 % of a core | 63.0 | 1830.0 | 0x0000000000000000 |
| during #43 | 2026-11-19T08:02:59Z | 0.9 % | claude 10.1 % of a core, ArmouryCrate.UserSessionHelper 1.6 % of a core, AcPowerNotification 1.6 % of a core | 64.0 | 1830.0 | 0x0000000000000000 |
| during #44 | 2026-11-19T08:05:02Z | 1.2 % | claude 9.3 % of a core, claude 3.1 % of a core, CrossDeviceService 2.3 % of a core | 65.0 | 1830.0 | 0x0000000000000000 |
| during #45 | 2026-11-19T08:07:06Z | 1.2 % | claude 7.7 % of a core, claude 3.9 % of a core, claude 3.1 % of a core | 56.0 | 1830.0 | 0x0000000000000000 |
| during #46 | 2026-11-19T08:09:09Z | 0.4 % | claude 2.3 % of a core, claude 1.6 % of a core, SpotifyLauncher 0.8 % of a core | 63.0 | 1830.0 | 0x0000000000000000 |
| during #47 | 2026-11-19T08:11:13Z | 0.3 % | CrossDeviceService 1.6 % of a core, OneDrive.Sync.Service 0.8 % of a core, OVRServer_x64 0.8 % of a core | 65.0 | 1830.0 | 0x0000000000000000 |
| during #48 | 2026-11-19T08:13:16Z | 0.6 % | claude 2.3 % of a core, CrossDeviceService 1.6 % of a core, ArmouryCrate.DenoiseAI 1.6 % of a core | 65.0 | 1830.0 | 0x0000000000000004 (SW power cap) |
| during #49 | 2026-11-19T08:15:19Z | 0.4 % | ArmouryCrate.DenoiseAI 1.5 % of a core, RadeonSoftware 1.5 % of a core, nvcontainer 0.8 % of a core | 63.0 | 1815.0 | 0x0000000000000004 (SW power cap) |
| during #50 | 2026-11-19T08:17:23Z | 0.4 % | claude 1.6 % of a core, explorer 0.8 % of a core, nvcontainer 0.8 % of a core | 64.0 | 1830.0 | 0x0000000000000004 (SW power cap) |
| during #51 | 2026-11-19T08:19:26Z | 0.1 % | OVRServer_x64 0.8 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core | 66.0 | 1830.0 | 0x0000000000000004 (SW power cap) |
| during #52 | 2026-11-19T08:21:30Z | 0.3 % | claude 1.6 % of a core, CrossDeviceService 0.8 % of a core, explorer 0.8 % of a core | 61.0 | 1830.0 | 0x0000000000000000 |
| during #53 | 2026-11-19T08:23:33Z | 0 % | claude 0.8 % of a core | 64.0 | 1830.0 | 0x0000000000000000 |
| during #54 | 2026-11-19T08:25:36Z | 0.3 % | OneDrive.Sync.Service 0.8 % of a core, OVRServer_x64 0.8 % of a core, tailscale-ipn 0.8 % of a core | 67.0 | 1830.0 | 0x0000000000000000 |
| during #55 | 2026-11-19T08:27:40Z | 2 % | BackgroundDownload 28.7 % of a core, msedgewebview2 0.8 % of a core, OneDrive.Sync.Service 0.8 % of a core | 65.0 | 1815.0 | 0x0000000000000004 (SW power cap) |
| during #56 | 2026-11-19T08:29:43Z | 0.3 % | OVRServer_x64 0.8 % of a core, PowerToys.MouseWithoutBorders 0.8 % of a core, RadeonSoftware 0.8 % of a core | 65.0 | 1830.0 | 0x0000000000000000 |
| during #57 | 2026-11-19T08:31:47Z | 0.3 % | claude 1.6 % of a core, SpotifyLauncher 0.8 % of a core, pwsh 0.8 % of a core | 66.0 | 1830.0 | 0x0000000000000000 |
| during #58 | 2026-11-19T08:33:50Z | 0.2 % | OVRServer_x64 0.8 % of a core, RadeonSoftware 0.8 % of a core, MSPCManagerService 0.8 % of a core | 68.0 | 1830.0 | 0x0000000000000000 |
| during #59 | 2026-11-19T08:35:54Z | 0 % | AcPowerNotification 0.8 % of a core | 65.0 | 1830.0 | 0x0000000000000004 (SW power cap) |
| during #60 | 2026-11-19T08:37:57Z | 0.2 % | claude 1.5 % of a core, ArmouryCrate.UserSessionHelper 1.5 % of a core, claude 0.8 % of a core | 64.0 | 1815.0 | 0x0000000000000004 (SW power cap) |
| during #61 | 2026-11-19T08:40:00Z | 0.6 % | claude 3.1 % of a core, AcPowerNotification 1.6 % of a core, explorer 0.8 % of a core | 65.0 | 1830.0 | 0x0000000000000000 |
| during #62 | 2026-11-19T08:42:04Z | 0.5 % | claude 3.1 % of a core, RadeonSoftware 1.6 % of a core, OVRServer_x64 0.8 % of a core | 66.0 | 1830.0 | 0x0000000000000000 |
| during #63 | 2026-11-19T08:44:07Z | 0.1 % | claude 0.8 % of a core, claude 0.8 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core | 65.0 | 1830.0 | 0x0000000000000004 (SW power cap) |
| during #64 | 2026-11-19T08:46:11Z | 1 % | claude 3.9 % of a core, ArmouryCrate.UserSessionHelper 3.1 % of a core, claude 1.6 % of a core | 64.0 | 1830.0 | 0x0000000000000000 |
| during #65 | 2026-11-19T08:48:14Z | 0.3 % | claude 3.1 % of a core, OneDrive.Sync.Service 0.8 % of a core, CrossDeviceService 0.8 % of a core | 61.0 | 1830.0 | 0x0000000000000000 |
| during #66 | 2026-11-19T08:50:17Z | 0.4 % | claude 2.3 % of a core, AcPowerNotification 1.6 % of a core, RuntimeBroker 0.8 % of a core | 62.0 | 1830.0 | 0x0000000000000000 |
| during #67 | 2026-11-19T08:52:21Z | 0.2 % | explorer 0.8 % of a core, OVRServer_x64 0.8 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core | 66.0 | 1830.0 | 0x0000000000000004 (SW power cap) |
| during #68 | 2026-11-19T08:54:24Z | 0.3 % | claude 1.5 % of a core, CrossDeviceService 0.8 % of a core, RadeonSoftware 0.8 % of a core | 65.0 | 1830.0 | 0x0000000000000000 |
| during #69 | 2026-11-19T08:56:28Z | 0.2 % | claude 0.8 % of a core, PowerToys.PowerLauncher 0.8 % of a core, claude 0.8 % of a core | 63.0 | 1830.0 | 0x0000000000000000 |
| during #70 | 2026-11-19T08:58:31Z | 0.3 % | RadeonSoftware 0.8 % of a core, SpotifyLauncher 0.8 % of a core, svchost 0.8 % of a core | 62.0 | 1830.0 | 0x0000000000000000 |
| during #71 | 2026-11-19T09:00:35Z | 1.6 % | claude 21 % of a core, claude 1.6 % of a core, OVRServer_x64 0.8 % of a core | 61.0 | 1245.0 | 0x0000000000000024 (SW thermal slowdown, SW power cap) |
| end | 2026-11-19T09:00:47Z | 0.2 % | claude 1.5 % of a core, OVRServer_x64 0.8 % of a core, claude 0.8 % of a core | 61.0 | 1245.0 | 0x0000000000000001 |

GPU readings from: nvml ({'nvml': 72, 'nvidia-smi': 0, 'none': 0})

NVIDIA after the run: P0 51 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001

| Check | Status | Detail |
|---|---|---|
| P6 thermal (after run) | PASS | NVIDIA P0 51 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001 |

### Thermal pauses

Guard on: pause at or above 78 C, resume below 47 C; 0 pause(s), 0 s paused (never timed; a paused run is not INVALID by itself).

Pinned: child_affinity_mask 0x30, child_priority HIGH on the launched process only (job priority limit refused: WinError 1314, no privilege), wrapper_affinity_mask 0xffcf, wrapper_affinity_before 0xffff

Launcher waits before this run: cooldown_s 2.0, quiet_s 189.0

| Box | Start UTC | End UTC | Seconds |
|---|---|---|---|
| preflight | 2026-11-19T06:34:22.740+00:00 | 2026-11-19T06:34:31.235+00:00 | 8.495 |
| command | 2026-11-19T06:34:31.242+00:00 | 2026-11-19T09:00:43.524+00:00 | 8772.28 |
