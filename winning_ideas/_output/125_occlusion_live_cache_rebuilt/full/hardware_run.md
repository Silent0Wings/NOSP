# Measured run: VALID

- command: `cmd /c call C:\Users\Gica\Github_Clones\NOSP-\playground\125_occlusion_live_cache_rebuilt\run_all.bat`
- started 2026-11-17T21:07:52+00:00, ended 2026-11-17T22:46:56+00:00, 5947 s; command exit code 0
- mode: record-only; wrapper exit code 0

### Before the run
- collected: 2026-11-17T21:07:52+00:00
- CPU: AMD Ryzen 9 5900HS with Radeon Graphics (8 cores / 16 threads); RAM 31.4 GB
- OS: Microsoft Windows 11 Pro 10.0.26200
- GPUs: Meta Virtual Monitor (driver 11.1.45.729); NVIDIA GeForce RTX 3080 Laptop GPU (driver 32.0.16.1088); AMD Radeon(TM) Graphics (driver 31.0.21924.61)
- power: BatteryStatus 2; plan Turbo

| Check | Status | Detail |
|---|---|---|
| P1 machine | PASS | amd-5900hs-laptop (AMD Ryzen 9 5900HS with Radeon Graphics) |
| P2 gpu | WARN | hybrid machine (NVIDIA GeForce RTX 3080 Laptop GPU, AMD Radeon(TM) Graphics): pass --expect-gpu and check the report's renderer line |
| P3 power | PASS | AC (BatteryStatus 2); plan Turbo = registry |
| P4 load | PASS | foreign CPU load 1.3 % (limit 8 %, provisional); top: CrossDeviceService 3.1 % of a core, ArmouryCrate.DenoiseAI 3.1 % of a core, claude 2.3 % of a core |
| P6 thermal | PASS | NVIDIA P8 33 C 210 MHz of 2100 MHz, reasons 0x0000000000000001; CPU performance 123.3 % of base, CPU temperature unreadable (needs admin) |

### During the run

| Check | Status | Detail |
|---|---|---|
| P4 load (during) | PASS | foreign load during #1 0.1 % / during #2 0.8 % / during #3 0.2 % / during #4 0.2 % / during #5 0.2 % / during #6 0.2 % / during #7 0 % / during #8 0.4 % / during #9 0.3 % / during #10 0.6 % / during #11 0.1 % / during #12 0.3 % / during #13 0.7 % / during #14 0.2 % / during #15 0 % / during #16 0.5 % / during #17 0.1 % / during #18 0.2 % / during #19 0 % / during #20 0.2 % / during #21 0.2 % / during #22 0.5 % / during #23 0.1 % / during #24 0.3 % / during #25 0.5 % / during #26 0.5 % / during #27 0.1 % / during #28 0.3 % / during #29 0.2 % / during #30 0.9 % / during #31 0.3 % / during #32 0.2 % / during #33 1.3 % / during #34 0.4 % / during #35 0.3 % / during #36 0.3 % / during #37 0.3 % / during #38 0.2 % / during #39 0.1 % / during #40 0.6 % / during #41 0.2 % / during #42 0 % / during #43 0.2 % / during #44 0.2 % / during #45 0.6 % / during #46 0.5 % / during #47 0.7 % / during #48 0.4 % / end 0.2 % (limit 8 %) |

| Sample | UTC | Foreign load | Top foreign processes | GPU C | SM MHz | Reasons |
|---|---|---|---|---|---|---|
| during #1 | 2026-11-17T21:09:55Z | 0.1 % | claude 0.8 % of a core, ArmouryCrate.DenoiseAI 0.8 % of a core, AMDRSSrcExt 0.8 % of a core | 35.0 | 210.0 | 0x0000000000000001 |
| during #2 | 2026-11-17T21:11:59Z | 0.8 % | claude 3.9 % of a core, CrossDeviceService 2.3 % of a core, AcPowerNotification 1.5 % of a core | 36.0 | 210.0 | 0x0000000000000001 |
| during #3 | 2026-11-17T21:14:02Z | 0.2 % | claude 1.6 % of a core, OVRServer_x64 0.8 % of a core, explorer 0.8 % of a core | 36.0 | 210.0 | 0x0000000000000001 |
| during #4 | 2026-11-17T21:16:06Z | 0.2 % | claude 1.6 % of a core, msedgewebview2 0.8 % of a core, FortiTray 0.8 % of a core | 36.0 | 210.0 | 0x0000000000000001 |
| during #5 | 2026-11-17T21:18:09Z | 0.2 % | syncthing 1.6 % of a core, ArmouryCrate.DenoiseAI 0.8 % of a core, SpotifyLauncher 0.8 % of a core | 36.0 | 210.0 | 0x0000000000000001 |
| during #6 | 2026-11-17T21:20:13Z | 0.2 % | FortiTray 0.8 % of a core, OVRServer_x64 0.8 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core | 48.0 | 1815.0 | 0x0000000000000000 |
| during #7 | 2026-11-17T21:22:16Z | 0 % | python3.9 0.8 % of a core | 63.0 | 1830.0 | 0x0000000000000000 |
| during #8 | 2026-11-17T21:24:20Z | 0.4 % | claude 3.1 % of a core, OneDrive.Sync.Service 0.8 % of a core, syncthing 0.8 % of a core | 66.0 | 1830.0 | 0x0000000000000000 |
| during #9 | 2026-11-17T21:26:23Z | 0.3 % | claude 1.6 % of a core, MSPCManagerService 0.8 % of a core, RadeonSoftware 0.8 % of a core | 66.0 | 1830.0 | 0x0000000000000000 |
| during #10 | 2026-11-17T21:28:26Z | 0.6 % | claude 2.3 % of a core, claude 1.6 % of a core, claude 1.6 % of a core | 67.0 | 1830.0 | 0x0000000000000000 |
| during #11 | 2026-11-17T21:30:30Z | 0.1 % | ArmouryCrate.DenoiseAI 1.6 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core | 65.0 | 1815.0 | 0x0000000000000000 |
| during #12 | 2026-11-17T21:32:33Z | 0.3 % | claude 1.5 % of a core, claude 1.5 % of a core, RadeonSoftware 0.8 % of a core | 65.0 | 1830.0 | 0x0000000000000000 |
| during #13 | 2026-11-17T21:34:37Z | 0.7 % | syncthing 1.6 % of a core, OneDrive.Sync.Service 0.8 % of a core, codex 0.8 % of a core | 68.0 | 1815.0 | 0x0000000000000000 |
| during #14 | 2026-11-17T21:36:40Z | 0.2 % | syncthing 2.3 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core, claude 0.8 % of a core | 66.0 | 1815.0 | 0x0000000000000000 |
| during #15 | 2026-11-17T21:38:44Z | 0 % | claude 0.8 % of a core | 67.0 | 1815.0 | 0x0000000000000000 |
| during #16 | 2026-11-17T21:40:45Z | 0.5 % | claude 3.1 % of a core, claude 2.3 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core | 66.0 | 1830.0 | 0x0000000000000000 |
| during #17 | 2026-11-17T21:42:48Z | 0.1 % | claude 1.6 % of a core, RadeonSoftware 0.8 % of a core | 69.0 | 1815.0 | 0x0000000000000000 |
| during #18 | 2026-11-17T21:44:52Z | 0.2 % | claude 0.8 % of a core, OVRServer_x64 0.8 % of a core, claude 0.8 % of a core | 67.0 | 1815.0 | 0x0000000000000000 |
| during #19 | 2026-11-17T21:46:55Z | 0 % | none | 67.0 | 1815.0 | 0x0000000000000000 |
| during #20 | 2026-11-17T21:48:59Z | 0.2 % | claude 2.3 % of a core, SpotifyLauncher 0.8 % of a core, RadeonSoftware 0.8 % of a core | 68.0 | 1815.0 | 0x0000000000000004 (SW power cap) |
| during #21 | 2026-11-17T21:51:03Z | 0.2 % | claude 1.5 % of a core, RadeonSoftware 0.8 % of a core, AMDRSSrcExt 0.8 % of a core | 71.0 | 1785.0 | 0x0000000000000004 (SW power cap) |
| during #22 | 2026-11-17T21:53:06Z | 0.5 % | syncthing 1.5 % of a core, AcPowerNotification 1.5 % of a core, claude 0.8 % of a core | 67.0 | 1815.0 | 0x0000000000000000 |
| during #23 | 2026-11-17T21:55:10Z | 0.1 % | RadeonSoftware 0.8 % of a core, claude 0.8 % of a core, claude 0.8 % of a core | 69.0 | 1815.0 | 0x0000000000000000 |
| during #24 | 2026-11-17T21:57:13Z | 0.3 % | claude 4.7 % of a core, ChatGPT 0.8 % of a core | 69.0 | 1815.0 | 0x0000000000000000 |
| during #25 | 2026-11-17T21:59:17Z | 0.5 % | CrossDeviceService 3.9 % of a core, ArmouryCrate.UserSessionHelper 1.5 % of a core, RadeonSoftware 0.8 % of a core | 71.0 | 1785.0 | 0x0000000000000004 (SW power cap) |
| during #26 | 2026-11-17T22:01:21Z | 0.5 % | claude 3.1 % of a core, ArmouryCrate.UserSessionHelper 1.6 % of a core, RadeonSoftware 0.8 % of a core | 71.0 | 1770.0 | 0x0000000000000004 (SW power cap) |
| during #27 | 2026-11-17T22:03:24Z | 0.1 % | RuntimeBroker 0.8 % of a core, AcPowerNotification 0.8 % of a core | 70.0 | 1755.0 | 0x0000000000000004 (SW power cap) |
| during #28 | 2026-11-17T22:05:28Z | 0.3 % | claude 1.6 % of a core, explorer 0.8 % of a core, nvcontainer 0.8 % of a core | 71.0 | 1800.0 | 0x0000000000000004 (SW power cap) |
| during #29 | 2026-11-17T22:07:31Z | 0.2 % | OVRServer_x64 1.6 % of a core, RuntimeBroker 0.8 % of a core, RadeonSoftware 0.8 % of a core | 70.0 | 1815.0 | 0x0000000000000004 (SW power cap) |
| during #30 | 2026-11-17T22:09:35Z | 0.9 % | ChatGPT 3.1 % of a core, claude 1.6 % of a core, ChatGPT 1.6 % of a core | 71.0 | 1815.0 | 0x0000000000000004 (SW power cap) |
| during #31 | 2026-11-17T22:11:39Z | 0.3 % | FortiTray 1.6 % of a core, ArmouryCrate.DenoiseAI 1.6 % of a core, PowerToys.ColorPickerUI 0.8 % of a core | 70.0 | 1815.0 | 0x0000000000000000 |
| during #32 | 2026-11-17T22:13:42Z | 0.2 % | OVRServer_x64 1.5 % of a core, SpotifyLauncher 0.8 % of a core, claude 0.8 % of a core | 71.0 | 1770.0 | 0x0000000000000004 (SW power cap) |
| during #33 | 2026-11-17T22:15:46Z | 1.3 % | sihost 14.7 % of a core, claude 2.3 % of a core, tailscale-ipn 0.8 % of a core | 70.0 | 1770.0 | 0x0000000000000004 (SW power cap) |
| during #34 | 2026-11-17T22:17:50Z | 0.4 % | CrossDeviceService 2.3 % of a core, claude 2.3 % of a core, OVRServer_x64 0.8 % of a core | 70.0 | 1770.0 | 0x0000000000000004 (SW power cap) |
| during #35 | 2026-11-17T22:19:53Z | 0.3 % | claude 1.6 % of a core, claude 0.8 % of a core, RadeonSoftware 0.8 % of a core | 70.0 | 1815.0 | 0x0000000000000004 (SW power cap) |
| during #36 | 2026-11-17T22:21:57Z | 0.3 % | ArmouryCrate.UserSessionHelper 1.5 % of a core, explorer 0.8 % of a core, RadeonSoftware 0.8 % of a core | 71.0 | 1815.0 | 0x0000000000000004 (SW power cap) |
| during #37 | 2026-11-17T22:24:01Z | 0.3 % | explorer 0.8 % of a core, RadeonSoftware 0.8 % of a core, SpotifyLauncher 0.8 % of a core | 70.0 | 1815.0 | 0x0000000000000000 |
| during #38 | 2026-11-17T22:26:04Z | 0.2 % | ArmouryCrate.UserSessionHelper 1.6 % of a core, explorer 0.8 % of a core, claude 0.8 % of a core | 71.0 | 1815.0 | 0x0000000000000004 (SW power cap) |
| during #39 | 2026-11-17T22:28:08Z | 0.1 % | syncthing 0.8 % of a core, claude 0.8 % of a core, claude 0.8 % of a core | 70.0 | 1815.0 | 0x0000000000000004 (SW power cap) |
| during #40 | 2026-11-17T22:30:11Z | 0.6 % | claude 1.6 % of a core, CrossDeviceService 1.6 % of a core, ArmouryCrate.DenoiseAI 1.6 % of a core | 71.0 | 1815.0 | 0x0000000000000004 (SW power cap) |
| during #41 | 2026-11-17T22:32:15Z | 0.2 % | claude 1.5 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core, ChatGPT 0.8 % of a core | 70.0 | 1770.0 | 0x0000000000000004 (SW power cap) |
| during #42 | 2026-11-17T22:34:19Z | 0 % | ArmouryCrate.UserSessionHelper 0.8 % of a core | 70.0 | 1770.0 | 0x0000000000000004 (SW power cap) |
| during #43 | 2026-11-17T22:36:22Z | 0.2 % | PowerToys.MouseWithoutBorders 0.8 % of a core, SpotifyLauncher 0.8 % of a core, claude 0.8 % of a core | 70.0 | 1755.0 | 0x0000000000000004 (SW power cap) |
| during #44 | 2026-11-17T22:38:26Z | 0.2 % | claude 1.6 % of a core, claude 0.8 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core | 70.0 | 1785.0 | 0x0000000000000004 (SW power cap) |
| during #45 | 2026-11-17T22:40:30Z | 0.6 % | ArmouryCrate.UserSessionHelper 1.6 % of a core, claude 1.6 % of a core, CrossDeviceService 0.8 % of a core | 71.0 | 1800.0 | 0x0000000000000004 (SW power cap) |
| during #46 | 2026-11-17T22:42:33Z | 0.5 % | claude 2.3 % of a core, OVRServer_x64 1.6 % of a core, syncthing 0.8 % of a core | 70.0 | 1815.0 | 0x0000000000000000 |
| during #47 | 2026-11-17T22:44:37Z | 0.7 % | syncthing 1.5 % of a core, CrossDeviceService 1.5 % of a core, claude 1.5 % of a core | 71.0 | 1800.0 | 0x0000000000000004 (SW power cap) |
| during #48 | 2026-11-17T22:46:40Z | 0.4 % | CrossDeviceService 1.5 % of a core, claude 1.5 % of a core, SpotifyLauncher 0.8 % of a core | 70.0 | 1800.0 | 0x0000000000000004 (SW power cap) |
| end | 2026-11-17T22:46:56Z | 0.2 % | OVRServer_x64 3.9 % of a core | 53.0 | 210.0 | 0x0000000000000001 |

GPU readings from: nvml ({'nvml': 49, 'nvidia-smi': 0, 'none': 0})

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
| preflight | 2026-11-17T21:07:44.537+00:00 | 2026-11-17T21:07:52.155+00:00 | 7.618 |
| command | 2026-11-17T21:07:52.162+00:00 | 2026-11-17T22:46:53.020+00:00 | 5940.86 |
