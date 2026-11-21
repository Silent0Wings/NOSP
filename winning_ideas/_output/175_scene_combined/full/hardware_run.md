# Measured run: VALID

- command: `cmd /c call C:\Users\Gica\Github_Clones\NOSP-\playground\175_scene_combined\run_all.bat`
- started 2026-11-21T02:21:48+00:00, ended 2026-11-21T03:12:21+00:00, 3033 s; command exit code 0
- mode: record-only; wrapper exit code 0

### Before the run
- collected: 2026-11-21T02:21:48+00:00
- CPU: AMD Ryzen 9 5900HS with Radeon Graphics (8 cores / 16 threads); RAM 31.4 GB
- OS: Microsoft Windows 11 Pro 10.0.26200
- GPUs: Meta Virtual Monitor (driver 11.1.45.729); NVIDIA GeForce RTX 3080 Laptop GPU (driver 32.0.16.1088); AMD Radeon(TM) Graphics (driver 31.0.21924.61)
- power: BatteryStatus 2; plan Turbo

| Check | Status | Detail |
|---|---|---|
| P1 machine | PASS | amd-5900hs-laptop (AMD Ryzen 9 5900HS with Radeon Graphics) |
| P2 gpu | WARN | hybrid machine (NVIDIA GeForce RTX 3080 Laptop GPU, AMD Radeon(TM) Graphics): pass --expect-gpu and check the report's renderer line |
| P3 power | PASS | AC (BatteryStatus 2); plan Turbo = registry |
| P4 load | PASS | foreign CPU load 0.3 % (limit 8 %, provisional); top: claude 1.5 % of a core, OVRServer_x64 0.8 % of a core, claude 0.8 % of a core |
| P6 thermal | PASS | NVIDIA P0 34 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001; CPU performance 132.2 % of base, CPU temperature unreadable (needs admin) |

### During the run

| Check | Status | Detail |
|---|---|---|
| P4 load (during) | PASS | foreign load during #1 0.2 % / during #2 0.2 % / during #3 2.8 % / during #4 0.2 % / during #5 0.4 % / during #6 0.2 % / during #7 0.4 % / during #8 0.2 % / during #9 0.1 % / during #10 0.6 % / during #11 0.3 % / during #12 1.5 % / during #13 0.2 % / during #14 0.2 % / during #15 0.3 % / during #16 0.3 % / during #17 0.5 % / during #18 0 % / during #19 0.2 % / during #20 0.5 % / during #21 0.4 % / during #22 0.2 % / during #23 0.1 % / during #24 0.2 % / end 0.2 % (limit 8 %) |

| Sample | UTC | Foreign load | Top foreign processes | GPU C | SM MHz | Reasons |
|---|---|---|---|---|---|---|
| during #1 | 2026-11-21T02:23:51Z | 0.2 % | OVRServer_x64 0.8 % of a core, tailscale-ipn 0.8 % of a core, ChatGPT 0.8 % of a core | 38.0 | 1245.0 | 0x0000000000000001 |
| during #2 | 2026-11-21T02:25:55Z | 0.2 % | AcPowerNotification 1.6 % of a core, ChatGPT 0.8 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core | 36.0 | 1245.0 | 0x0000000000000001 |
| during #3 | 2026-11-21T02:27:58Z | 2.8 % | BackgroundDownload 41.1 % of a core, ArmouryCrate.UserSessionHelper 1.6 % of a core, OVRServer_x64 0.8 % of a core | 43.0 | 210.0 | 0x0000000000000001 |
| during #4 | 2026-11-21T02:30:02Z | 0.2 % | explorer 1.5 % of a core, AMDRSSrcExt 0.8 % of a core, claude 0.8 % of a core | 42.0 | 285.0 | 0x0000000000000001 |
| during #5 | 2026-11-21T02:32:05Z | 0.4 % | claude 1.5 % of a core, ChatGPT 1.5 % of a core, explorer 0.8 % of a core | 54.0 | 1830.0 | 0x0000000000000004 (SW power cap) |
| during #6 | 2026-11-21T02:34:09Z | 0.2 % | FortiTray 0.8 % of a core, OVRServer_x64 0.8 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core | 47.0 | 1245.0 | 0x0000000000000001 |
| during #7 | 2026-11-21T02:36:12Z | 0.4 % | ArmouryCrate.DenoiseAI 2.3 % of a core, claude 0.8 % of a core, explorer 0.8 % of a core | 42.0 | 210.0 | 0x0000000000000001 |
| during #8 | 2026-11-21T02:38:16Z | 0.2 % | claude 0.8 % of a core, explorer 0.8 % of a core, claude 0.8 % of a core | 46.0 | 210.0 | 0x0000000000000001 |
| during #9 | 2026-11-21T02:40:19Z | 0.1 % | ArmouryCrate.UserSessionHelper 1.6 % of a core, OVRServer_x64 0.8 % of a core | 45.0 | 210.0 | 0x0000000000000001 |
| during #10 | 2026-11-21T02:42:23Z | 0.6 % | sihost 3.1 % of a core, CrossDeviceService 1.6 % of a core, claude 1.6 % of a core | 49.0 | 210.0 | 0x0000000000000001 |
| during #11 | 2026-11-21T02:44:26Z | 0.3 % | syncthing 1.5 % of a core, SpotifyLauncher 0.8 % of a core, AcPowerNotification 0.8 % of a core | 44.0 | 210.0 | 0x0000000000000001 |
| during #12 | 2026-11-21T02:46:30Z | 1.5 % | sihost 18.6 % of a core, OVRServer_x64 2.3 % of a core, ArmouryCrate.DenoiseAI 0.8 % of a core | 50.0 | 1245.0 | 0x0000000000000001 |
| during #13 | 2026-11-21T02:48:33Z | 0.2 % | PowerToys.ColorPickerUI 0.8 % of a core, SpotifyLauncher 0.8 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core | 52.0 | 1830.0 | 0x0000000000000000 |
| during #14 | 2026-11-21T02:50:37Z | 0.2 % | codex 0.8 % of a core, PowerToys.PowerLauncher 0.8 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core | 59.0 | 1830.0 | 0x0000000000000000 |
| during #15 | 2026-11-21T02:52:40Z | 0.3 % | ArmouryCrate.UserSessionHelper 2.3 % of a core, OVRServer_x64 0.8 % of a core, CrossDeviceService 0.8 % of a core | 58.0 | 1830.0 | 0x0000000000000000 |
| during #16 | 2026-11-21T02:54:43Z | 0.3 % | ArmouryCrate.UserSessionHelper 1.6 % of a core, python3.9 0.8 % of a core, SpotifyLauncher 0.8 % of a core | 52.0 | 375.0 | 0x0000000000000001 |
| during #17 | 2026-11-21T02:56:47Z | 0.5 % | nvcontainer 3.1 % of a core, ArmouryCrate.UserSessionHelper 3.1 % of a core, claude 1.6 % of a core | 62.0 | 1830.0 | 0x0000000000000000 |
| during #18 | 2026-11-21T02:58:50Z | 0 % | none | 45.0 | 210.0 | 0x0000000000000001 |
| during #19 | 2026-11-21T03:00:54Z | 0.2 % | ArmouryCrate.DenoiseAI 1.6 % of a core, PowerToys.MouseWithoutBorders 0.8 % of a core, claude 0.8 % of a core | 61.0 | 1830.0 | 0x0000000000000000 |
| during #20 | 2026-11-21T03:02:57Z | 0.5 % | syncthing 1.6 % of a core, AcPowerNotification 1.6 % of a core, OVRServer_x64 0.8 % of a core | 61.0 | 1830.0 | 0x0000000000000000 |
| during #21 | 2026-11-21T03:05:01Z | 0.4 % | explorer 2.3 % of a core, PowerToys.MouseWithoutBorders 1.6 % of a core, syncthing 0.8 % of a core | 46.0 | 210.0 | 0x0000000000000001 |
| during #22 | 2026-11-21T03:07:04Z | 0.2 % | explorer 0.8 % of a core, OVRServer_x64 0.8 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core | 62.0 | 1830.0 | 0x0000000000000000 |
| during #23 | 2026-11-21T03:09:08Z | 0.1 % | claude 1.6 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core | 55.0 | 1830.0 | 0x0000000000000000 |
| during #24 | 2026-11-21T03:11:11Z | 0.2 % | claude 2.3 % of a core, OVRServer_x64 0.8 % of a core, ArmouryCrate.DenoiseAI 0.8 % of a core | 53.0 | 1245.0 | 0x0000000000000001 |
| end | 2026-11-21T03:12:20Z | 0.2 % | explorer 1.5 % of a core, claude 1.5 % of a core, claude 0.8 % of a core | 54.0 | 1245.0 | 0x0000000000000001 |

GPU readings from: nvml ({'nvml': 25, 'nvidia-smi': 0, 'none': 0})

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
| preflight | 2026-11-21T02:21:39.845+00:00 | 2026-11-21T02:21:48.520+00:00 | 8.675 |
| command | 2026-11-21T02:21:48.526+00:00 | 2026-11-21T03:12:16.396+00:00 | 3027.87 |
