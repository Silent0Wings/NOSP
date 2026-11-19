# Measured run: VALID

- command: `cmd /c call C:\Users\Gica\Github_Clones\NOSP-\playground\159_part_lod_table\run_all.bat`
- started 2026-11-19T19:17:27+00:00, ended 2026-11-19T20:39:44+00:00, 4937 s; command exit code 4
- mode: record-only; wrapper exit code 4

### Before the run
- collected: 2026-11-19T19:17:27+00:00
- CPU: AMD Ryzen 9 5900HS with Radeon Graphics (8 cores / 16 threads); RAM 31.4 GB
- OS: Microsoft Windows 11 Pro 10.0.26200
- GPUs: Meta Virtual Monitor (driver 11.1.45.729); NVIDIA GeForce RTX 3080 Laptop GPU (driver 32.0.16.1088); AMD Radeon(TM) Graphics (driver 31.0.21924.61)
- power: BatteryStatus 2; plan Turbo

| Check | Status | Detail |
|---|---|---|
| P1 machine | PASS | amd-5900hs-laptop (AMD Ryzen 9 5900HS with Radeon Graphics) |
| P2 gpu | WARN | hybrid machine (NVIDIA GeForce RTX 3080 Laptop GPU, AMD Radeon(TM) Graphics): pass --expect-gpu and check the report's renderer line |
| P3 power | PASS | AC (BatteryStatus 2); plan Turbo = registry |
| P4 load | PASS | foreign CPU load 0.2 % (limit 8 %, provisional); top: claude 0.8 % of a core, RuntimeBroker 0.8 % of a core, claude 0.8 % of a core |
| P6 thermal | PASS | NVIDIA P0 39 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001; CPU performance 134.8 % of base, CPU temperature unreadable (needs admin) |

### During the run

| Check | Status | Detail |
|---|---|---|
| P4 load (during) | PASS | foreign load during #1 0.7 % / during #2 0.1 % / during #3 0.1 % / during #4 0.4 % / during #5 0.1 % / during #6 0.2 % / during #7 0.2 % / during #8 0.2 % / during #9 0.9 % / during #10 0.6 % / during #11 1.1 % / during #12 0.2 % / during #13 0.4 % / during #14 0.4 % / during #15 0.4 % / during #16 0 % / during #17 0.7 % / during #18 1.1 % / during #19 0.3 % / during #20 0.8 % / during #21 0.7 % / during #22 0.3 % / during #23 0.1 % / during #24 0.2 % / during #25 0.5 % / during #26 0.2 % / during #27 0.2 % / during #28 0.2 % / during #29 0.2 % / during #30 0.5 % / during #31 0.3 % / during #32 0.1 % / during #33 0.2 % / during #34 0.1 % / during #35 2 % / during #36 0.3 % / during #37 0.6 % / during #38 0.2 % / during #39 0.1 % / end 0.4 % (limit 8 %) |

| Sample | UTC | Foreign load | Top foreign processes | GPU C | SM MHz | Reasons |
|---|---|---|---|---|---|---|
| during #1 | 2026-11-19T19:19:31Z | 0.7 % | nvcontainer 3.9 % of a core, claude 1.6 % of a core, ArmouryCrate.UserSessionHelper 1.6 % of a core | 41.0 | 1815.0 | 0x0000000000000000 |
| during #2 | 2026-11-19T19:21:34Z | 0.1 % | ArmouryCrate.UserSessionHelper 1.6 % of a core, syncthing 0.8 % of a core | 41.0 | 1245.0 | 0x0000000000000001 |
| during #3 | 2026-11-19T19:23:38Z | 0.1 % | claude 0.8 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core | 41.0 | 1815.0 | 0x0000000000000000 |
| during #4 | 2026-11-19T19:25:42Z | 0.4 % | claude 1.6 % of a core, ArmouryCrate.UserSessionHelper 1.6 % of a core, OVRServer_x64 0.8 % of a core | 41.0 | 1245.0 | 0x0000000000000001 |
| during #5 | 2026-11-19T19:27:46Z | 0.1 % | SpotifyLauncher 0.8 % of a core, explorer 0.8 % of a core, claude 0.8 % of a core | 41.0 | 1815.0 | 0x0000000000000000 |
| during #6 | 2026-11-19T19:29:49Z | 0.2 % | claude 0.8 % of a core, RadeonSoftware 0.8 % of a core, claude 0.8 % of a core | 41.0 | 1140.0 | 0x0000000000000001 |
| during #7 | 2026-11-19T19:31:53Z | 0.2 % | claude 2.3 % of a core, SpotifyLauncher 0.8 % of a core, OVRServer_x64 0.8 % of a core | 40.0 | 1410.0 | 0x0000000000000001 |
| during #8 | 2026-11-19T19:33:56Z | 0.2 % | claude 1.5 % of a core, OVRServer_x64 0.8 % of a core, OneDrive.Sync.Service 0.8 % of a core | 42.0 | 1260.0 | 0x0000000000000001 |
| during #9 | 2026-11-19T19:36:00Z | 0.9 % | CrossDeviceService 2.3 % of a core, PhoneExperienceHost 2.3 % of a core, claude 2.3 % of a core | 43.0 | 1815.0 | 0x0000000000000000 |
| during #10 | 2026-11-19T19:38:04Z | 0.6 % | claude 4.7 % of a core, claude 1.6 % of a core, SpotifyLauncher 0.8 % of a core | 39.0 | 1245.0 | 0x0000000000000001 |
| during #11 | 2026-11-19T19:40:09Z | 1.1 % | ArmouryCrate.UserSessionHelper 3.9 % of a core, claude 2.3 % of a core, ArmouryCrate.DenoiseAI 1.5 % of a core | 43.0 | 1815.0 | 0x0000000000000000 |
| during #12 | 2026-11-19T19:42:12Z | 0.2 % | OVRServer_x64 0.8 % of a core, RadeonSoftware 0.8 % of a core, claude 0.8 % of a core | 41.0 | 1815.0 | 0x0000000000000000 |
| during #13 | 2026-11-19T19:44:16Z | 0.4 % | OVRServer_x64 1.6 % of a core, claude 1.6 % of a core, claude 0.8 % of a core | 55.0 | 1830.0 | 0x0000000000000000 |
| during #14 | 2026-11-19T19:46:19Z | 0.4 % | PowerToys.ColorPickerUI 0.8 % of a core, CrossDeviceService 0.8 % of a core, TextInputHost 0.8 % of a core | 59.0 | 1830.0 | 0x0000000000000000 |
| during #15 | 2026-11-19T19:48:23Z | 0.4 % | explorer 2.3 % of a core, RuntimeBroker 0.8 % of a core, OVRServer_x64 0.8 % of a core | 65.0 | 1785.0 | 0x0000000000000000 |
| during #16 | 2026-11-19T19:50:26Z | 0 % | claude 0.8 % of a core | 63.0 | 1575.0 | 0x0000000000000004 (SW power cap) |
| during #17 | 2026-11-19T19:52:30Z | 0.7 % | AcPowerNotification 3.1 % of a core, ArmouryCrate.UserSessionHelper 2.3 % of a core, MSPCManagerService 0.8 % of a core | 67.0 | 1710.0 | 0x0000000000000004 (SW power cap) |
| during #18 | 2026-11-19T19:54:33Z | 1.1 % | claude 5.4 % of a core, claude 3.9 % of a core, syncthing 2.3 % of a core | 63.0 | 1590.0 | 0x0000000000000004 (SW power cap) |
| during #19 | 2026-11-19T19:56:37Z | 0.3 % | CrossDeviceService 0.8 % of a core, OVRServer_x64 0.8 % of a core, SpotifyLauncher 0.8 % of a core | 67.0 | 1575.0 | 0x0000000000000004 (SW power cap) |
| during #20 | 2026-11-19T19:58:40Z | 0.8 % | claude 5.4 % of a core, CrossDeviceService 2.3 % of a core, RadeonSoftware 0.8 % of a core | 68.0 | 1695.0 | 0x0000000000000004 (SW power cap) |
| during #21 | 2026-11-19T20:00:44Z | 0.7 % | sihost 3.9 % of a core, CrossDeviceService 1.5 % of a core, explorer 1.5 % of a core | 66.0 | 1725.0 | 0x0000000000000004 (SW power cap) |
| during #22 | 2026-11-19T20:02:47Z | 0.3 % | ArmouryCrate.UserSessionHelper 1.6 % of a core, RadeonSoftware 0.8 % of a core, SpotifyLauncher 0.8 % of a core | 68.0 | 1680.0 | 0x0000000000000004 (SW power cap) |
| during #23 | 2026-11-19T20:04:51Z | 0.1 % | explorer 0.8 % of a core, claude 0.8 % of a core | 65.0 | 1830.0 | 0x0000000000000004 (SW power cap) |
| during #24 | 2026-11-19T20:06:54Z | 0.2 % | RadeonSoftware 0.8 % of a core, SpotifyLauncher 0.8 % of a core, claude 0.8 % of a core | 68.0 | 1590.0 | 0x0000000000000004 (SW power cap) |
| during #25 | 2026-11-19T20:08:58Z | 0.5 % | ArmouryCrate.UserSessionHelper 1.6 % of a core, msedgewebview2 0.8 % of a core, explorer 0.8 % of a core | 65.0 | 1680.0 | 0x0000000000000004 (SW power cap) |
| during #26 | 2026-11-19T20:11:01Z | 0.2 % | explorer 0.8 % of a core, RuntimeBroker 0.8 % of a core, claude 0.8 % of a core | 67.0 | 1815.0 | 0x0000000000000004 (SW power cap) |
| during #27 | 2026-11-19T20:13:05Z | 0.2 % | claude 1.6 % of a core, RadeonSoftware 0.8 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core | 65.0 | 1620.0 | 0x0000000000000004 (SW power cap) |
| during #28 | 2026-11-19T20:15:08Z | 0.2 % | claude 1.6 % of a core, ArmouryCrate.UserSessionHelper 1.6 % of a core, explorer 0.8 % of a core | 68.0 | 1725.0 | 0x0000000000000004 (SW power cap) |
| during #29 | 2026-11-19T20:17:12Z | 0.2 % | msedgewebview2 0.8 % of a core, RadeonSoftware 0.8 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core | 68.0 | 1620.0 | 0x0000000000000004 (SW power cap) |
| during #30 | 2026-11-19T20:19:15Z | 0.5 % | claude 3.1 % of a core, OVRServer_x64 1.5 % of a core, AcPowerNotification 1.5 % of a core | 65.0 | 1665.0 | 0x0000000000000004 (SW power cap) |
| during #31 | 2026-11-19T20:21:19Z | 0.3 % | ArmouryCrate.DenoiseAI 2.3 % of a core, RadeonSoftware 0.8 % of a core, claude 0.8 % of a core | 67.0 | 1590.0 | 0x0000000000000004 (SW power cap) |
| during #32 | 2026-11-19T20:23:23Z | 0.1 % | claude 1.6 % of a core, OVRServer_x64 0.8 % of a core | 65.0 | 1620.0 | 0x0000000000000004 (SW power cap) |
| during #33 | 2026-11-19T20:25:26Z | 0.2 % | OneDrive.Sync.Service 0.8 % of a core, SpotifyLauncher 0.8 % of a core, AcPowerNotification 0.8 % of a core | 68.0 | 1575.0 | 0x0000000000000004 (SW power cap) |
| during #34 | 2026-11-19T20:27:30Z | 0.1 % | ArmouryCrate.UserSessionHelper 1.6 % of a core | 67.0 | 1755.0 | 0x0000000000000004 (SW power cap) |
| during #35 | 2026-11-19T20:29:33Z | 2 % | BackgroundDownload 24.9 % of a core, claude 1.6 % of a core, ArmouryCrate.DenoiseAI 1.6 % of a core | 65.0 | 1545.0 | 0x0000000000000004 (SW power cap) |
| during #36 | 2026-11-19T20:31:37Z | 0.3 % | ArmouryCrate.UserSessionHelper 1.5 % of a core, RadeonSoftware 0.8 % of a core, syncthing 0.8 % of a core | 69.0 | 1575.0 | 0x0000000000000004 (SW power cap) |
| during #37 | 2026-11-19T20:33:41Z | 0.6 % | ArmouryCrate.DenoiseAI 2.3 % of a core, AcPowerNotification 2.3 % of a core, claude 1.5 % of a core | 65.0 | 1620.0 | 0x0000000000000004 (SW power cap) |
| during #38 | 2026-11-19T20:35:44Z | 0.2 % | PhoneExperienceHost 1.6 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core, CrossDeviceService 0.8 % of a core | 67.0 | 1650.0 | 0x0000000000000004 (SW power cap) |
| during #39 | 2026-11-19T20:37:48Z | 0.1 % | OVRServer_x64 1.6 % of a core, claude 0.8 % of a core | 69.0 | 1650.0 | 0x0000000000000004 (SW power cap) |
| end | 2026-11-19T20:39:43Z | 0.4 % | claude 1.5 % of a core, ArmouryCrate.DenoiseAI 1.5 % of a core, SpotifyLauncher 0.8 % of a core | 66.0 | 1245.0 | 0x0000000000000001 |

GPU readings from: nvml ({'nvml': 40, 'nvidia-smi': 0, 'none': 0})

NVIDIA after the run: P0 54 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001

| Check | Status | Detail |
|---|---|---|
| P6 thermal (after run) | PASS | NVIDIA P0 54 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001 |

### Thermal pauses

Guard on: pause at or above 78 C, resume below 47 C; 0 pause(s), 0 s paused (never timed; a paused run is not INVALID by itself).

Pinned: child_affinity_mask 0x30, child_priority HIGH on the launched process only (job priority limit refused: WinError 1314, no privilege), wrapper_affinity_mask 0xffcf, wrapper_affinity_before 0xffff

Launcher waits before this run: cooldown_s 1.0, quiet_s 189.0

| Box | Start UTC | End UTC | Seconds |
|---|---|---|---|
| preflight | 2026-11-19T19:17:18.525+00:00 | 2026-11-19T19:17:27.854+00:00 | 9.329 |
| command | 2026-11-19T19:17:27.863+00:00 | 2026-11-19T20:39:39.911+00:00 | 4932.05 |
