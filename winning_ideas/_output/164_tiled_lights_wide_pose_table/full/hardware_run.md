# Measured run: VALID

- command: `cmd /c call C:\Users\Gica\Github_Clones\NOSP-\playground\164_tiled_lights_wide_pose_table\run_all.bat`
- started 2026-11-19T21:07:02+00:00, ended 2026-11-19T21:36:20+00:00, 1759 s; command exit code 0
- mode: record-only; wrapper exit code 0

### Before the run
- collected: 2026-11-19T21:07:02+00:00
- CPU: AMD Ryzen 9 5900HS with Radeon Graphics (8 cores / 16 threads); RAM 31.4 GB
- OS: Microsoft Windows 11 Pro 10.0.26200
- GPUs: Meta Virtual Monitor (driver 11.1.45.729); NVIDIA GeForce RTX 3080 Laptop GPU (driver 32.0.16.1088); AMD Radeon(TM) Graphics (driver 31.0.21924.61)
- power: BatteryStatus 2; plan Turbo

| Check | Status | Detail |
|---|---|---|
| P1 machine | PASS | amd-5900hs-laptop (AMD Ryzen 9 5900HS with Radeon Graphics) |
| P2 gpu | WARN | hybrid machine (NVIDIA GeForce RTX 3080 Laptop GPU, AMD Radeon(TM) Graphics): pass --expect-gpu and check the report's renderer line |
| P3 power | PASS | AC (BatteryStatus 2); plan Turbo = registry |
| P4 load | PASS | foreign CPU load 0.2 % (limit 8 %, provisional); top: claude 1.6 % of a core, claude 1.6 % of a core |
| P6 thermal | PASS | NVIDIA P0 34 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001; CPU performance 115.9 % of base, CPU temperature unreadable (needs admin) |

### During the run

| Check | Status | Detail |
|---|---|---|
| P4 load (during) | PASS | foreign load during #1 0.8 % / during #2 0.2 % / during #3 0.2 % / during #4 0.4 % / during #5 0.2 % / during #6 1.8 % / during #7 0.4 % / during #8 0.2 % / during #9 0.2 % / during #10 0.3 % / during #11 0.2 % / during #12 0.3 % / during #13 0.6 % / during #14 0.5 % / end 0.3 % (limit 8 %) |

| Sample | UTC | Foreign load | Top foreign processes | GPU C | SM MHz | Reasons |
|---|---|---|---|---|---|---|
| during #1 | 2026-11-19T21:09:05Z | 0.8 % | ArmouryCrate.UserSessionHelper 2.3 % of a core, CrossDeviceService 2.3 % of a core, PhoneExperienceHost 1.6 % of a core | 35.0 | 1245.0 | 0x0000000000000001 |
| during #2 | 2026-11-19T21:11:08Z | 0.2 % | claude 1.5 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core, claude 0.8 % of a core | 36.0 | 1170.0 | 0x0000000000000004 (SW power cap) |
| during #3 | 2026-11-19T21:13:13Z | 0.2 % | claude 1.6 % of a core, RadeonSoftware 0.8 % of a core, PowerToys.ColorPickerUI 0.8 % of a core | 35.0 | 525.0 | 0x0000000000000001 |
| during #4 | 2026-11-19T21:15:17Z | 0.4 % | CrossDeviceService 2.3 % of a core, claude 1.5 % of a core, explorer 0.8 % of a core | 36.0 | 450.0 | 0x0000000000000001 |
| during #5 | 2026-11-19T21:17:20Z | 0.2 % | CrossDeviceService 0.8 % of a core, SpotifyLauncher 0.8 % of a core, claude 0.8 % of a core | 35.0 | 1245.0 | 0x0000000000000001 |
| during #6 | 2026-11-19T21:19:25Z | 1.8 % | explorer 25.6 % of a core, claude 2.3 % of a core, RadeonSoftware 0.8 % of a core | 38.0 | 1245.0 | 0x0000000000000001 |
| during #7 | 2026-11-19T21:21:28Z | 0.4 % | OneDrive.Sync.Service 3.1 % of a core, claude 1.6 % of a core, RadeonSoftware 0.8 % of a core | 35.0 | 480.0 | 0x0000000000000001 |
| during #8 | 2026-11-19T21:23:32Z | 0.2 % | pwsh 0.8 % of a core, SpotifyLauncher 0.8 % of a core, ArmouryCrate.DenoiseAI 0.8 % of a core | 37.0 | 1170.0 | 0x0000000000000004 (SW power cap) |
| during #9 | 2026-11-19T21:25:37Z | 0.2 % | pwsh 0.8 % of a core, SpotifyLauncher 0.8 % of a core, OneDrive.Sync.Service 0.8 % of a core | 35.0 | 450.0 | 0x0000000000000001 |
| during #10 | 2026-11-19T21:27:40Z | 0.3 % | claude 1.6 % of a core, CrossDeviceService 1.6 % of a core, claude 0.8 % of a core | 36.0 | 1245.0 | 0x0000000000000001 |
| during #11 | 2026-11-19T21:29:43Z | 0.2 % | OVRServer_x64 0.8 % of a core, SpotifyLauncher 0.8 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core | 35.0 | 1245.0 | 0x0000000000000001 |
| during #12 | 2026-11-19T21:31:48Z | 0.3 % | AcPowerNotification 1.5 % of a core, claude 0.8 % of a core, claude 0.8 % of a core | 37.0 | 480.0 | 0x0000000000000001 |
| during #13 | 2026-11-19T21:33:52Z | 0.6 % | ArmouryCrate.UserSessionHelper 2.3 % of a core, explorer 1.6 % of a core, claude 1.6 % of a core | 38.0 | 1245.0 | 0x0000000000000001 |
| during #14 | 2026-11-19T21:35:56Z | 0.5 % | nvcontainer 3.1 % of a core, claude 1.6 % of a core, ArmouryCrate.DenoiseAI 1.6 % of a core | 36.0 | 510.0 | 0x0000000000000001 |
| end | 2026-11-19T21:36:20Z | 0.3 % | claude 3.9 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core | 36.0 | 1245.0 | 0x0000000000000001 |

GPU readings from: nvml ({'nvml': 15, 'nvidia-smi': 0, 'none': 0})

NVIDIA after the run: P0 38 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001

| Check | Status | Detail |
|---|---|---|
| P6 thermal (after run) | PASS | NVIDIA P0 38 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001 |

### Thermal pauses

Guard on: pause at or above 78 C, resume below 47 C; 0 pause(s), 0 s paused (never timed; a paused run is not INVALID by itself).

Pinned: child_affinity_mask 0x30, child_priority HIGH on the launched process only (job priority limit refused: WinError 1314, no privilege), wrapper_affinity_mask 0xffcf, wrapper_affinity_before 0xffff

Launcher waits before this run: cooldown_s 2.0, quiet_s 190.0

| Box | Start UTC | End UTC | Seconds |
|---|---|---|---|
| preflight | 2026-11-19T21:06:53.648+00:00 | 2026-11-19T21:07:02.137+00:00 | 8.489 |
| command | 2026-11-19T21:07:02.144+00:00 | 2026-11-19T21:36:16.112+00:00 | 1753.97 |
