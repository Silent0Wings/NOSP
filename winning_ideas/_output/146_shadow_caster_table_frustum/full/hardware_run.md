# Measured run: VALID

- command: `cmd /c call C:\Users\Gica\Github_Clones\NOSP-\playground\146_shadow_caster_table_frustum\run_all.bat`
- started 2026-11-19T01:05:20+00:00, ended 2026-11-19T01:32:52+00:00, 1653 s; command exit code 0
- mode: record-only; wrapper exit code 0

### Before the run
- collected: 2026-11-19T01:05:20+00:00
- CPU: AMD Ryzen 9 5900HS with Radeon Graphics (8 cores / 16 threads); RAM 31.4 GB
- OS: Microsoft Windows 11 Pro 10.0.26200
- GPUs: Meta Virtual Monitor (driver 11.1.45.729); NVIDIA GeForce RTX 3080 Laptop GPU (driver 32.0.16.1088); AMD Radeon(TM) Graphics (driver 31.0.21924.61)
- power: BatteryStatus 2; plan Turbo

| Check | Status | Detail |
|---|---|---|
| P1 machine | PASS | amd-5900hs-laptop (AMD Ryzen 9 5900HS with Radeon Graphics) |
| P2 gpu | WARN | hybrid machine (NVIDIA GeForce RTX 3080 Laptop GPU, AMD Radeon(TM) Graphics): pass --expect-gpu and check the report's renderer line |
| P3 power | PASS | AC (BatteryStatus 2); plan Turbo = registry |
| P4 load | PASS | foreign CPU load 0.8 % (limit 8 %, provisional); top: claude 2.3 % of a core, claude 2.3 % of a core, OVRServer_x64 1.6 % of a core |
| P6 thermal | PASS | NVIDIA P0 34 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001; CPU performance 124.5 % of base, CPU temperature unreadable (needs admin) |

### During the run

| Check | Status | Detail |
|---|---|---|
| P4 load (during) | PASS | foreign load during #1 0.1 % / during #2 0.2 % / during #3 0.4 % / during #4 0.5 % / during #5 0.2 % / during #6 0.1 % / during #7 0.2 % / during #8 0.2 % / during #9 0.3 % / during #10 0.5 % / during #11 0.1 % / during #12 0.6 % / during #13 0.3 % / end 1.5 % (limit 8 %) |

| Sample | UTC | Foreign load | Top foreign processes | GPU C | SM MHz | Reasons |
|---|---|---|---|---|---|---|
| during #1 | 2026-11-19T01:07:23Z | 0.1 % | RadeonSoftware 0.8 % of a core, claude 0.8 % of a core, ArmouryCrate.DenoiseAI 0.8 % of a core | 53.0 | 1830.0 | 0x0000000000000000 |
| during #2 | 2026-11-19T01:09:27Z | 0.2 % | claude 0.8 % of a core, PowerToys.PowerLauncher 0.8 % of a core, AcPowerNotification 0.8 % of a core | 43.0 | 1815.0 | 0x0000000000000000 |
| during #3 | 2026-11-19T01:11:30Z | 0.4 % | claude 3.1 % of a core, claude 1.6 % of a core, PowerToys.ColorPickerUI 0.8 % of a core | 45.0 | 1815.0 | 0x0000000000000000 |
| during #4 | 2026-11-19T01:13:33Z | 0.5 % | ArmouryCrate.UserSessionHelper 2.3 % of a core, CrossDeviceService 1.6 % of a core, SpotifyLauncher 0.8 % of a core | 46.0 | 1815.0 | 0x0000000000000000 |
| during #5 | 2026-11-19T01:15:37Z | 0.2 % | ArmouryCrate.UserSessionHelper 1.6 % of a core, CrossDeviceService 0.8 % of a core, chrome 0.8 % of a core | 41.0 | 1815.0 | 0x0000000000000000 |
| during #6 | 2026-11-19T01:17:40Z | 0.1 % | MSPCManagerService 0.8 % of a core, ArmouryCrate.DenoiseAI 0.8 % of a core | 44.0 | 1815.0 | 0x0000000000000000 |
| during #7 | 2026-11-19T01:19:44Z | 0.2 % | RadeonSoftware 0.8 % of a core, SpotifyLauncher 0.8 % of a core, claude 0.8 % of a core | 46.0 | 1815.0 | 0x0000000000000000 |
| during #8 | 2026-11-19T01:21:47Z | 0.2 % | claude 2.3 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core | 47.0 | 1815.0 | 0x0000000000000000 |
| during #9 | 2026-11-19T01:23:50Z | 0.3 % | claude 0.8 % of a core, claude 0.8 % of a core, SpotifyLauncher 0.8 % of a core | 42.0 | 1815.0 | 0x0000000000000000 |
| during #10 | 2026-11-19T01:25:54Z | 0.5 % | ArmouryCrate.UserSessionHelper 2.3 % of a core, AcPowerNotification 2.3 % of a core, claude 1.6 % of a core | 61.0 | 1725.0 | 0x0000000000000004 (SW power cap) |
| during #11 | 2026-11-19T01:27:58Z | 0.1 % | bash 1.6 % of a core, OVRServer_x64 0.8 % of a core | 66.0 | 1755.0 | 0x0000000000000004 (SW power cap) |
| during #12 | 2026-11-19T01:30:01Z | 0.6 % | ArmouryCrate.UserSessionHelper 3.9 % of a core, ArmouryCrate.DenoiseAI 3.1 % of a core, MSPCManagerService 0.8 % of a core | 61.0 | 1680.0 | 0x0000000000000004 (SW power cap) |
| during #13 | 2026-11-19T01:32:05Z | 0.3 % | syncthing 1.6 % of a core, ArmouryCrate.UserSessionHelper 1.6 % of a core, claude 0.8 % of a core | 65.0 | 1665.0 | 0x0000000000000004 (SW power cap) |
| end | 2026-11-19T01:32:52Z | 1.5 % | claude 6.2 % of a core, ArmouryCrate.UserSessionHelper 3.1 % of a core, AUEPMaster 2.3 % of a core | 55.0 | 1245.0 | 0x0000000000000001 |

GPU readings from: nvml ({'nvml': 14, 'nvidia-smi': 0, 'none': 0})

NVIDIA after the run: P0 53 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001

| Check | Status | Detail |
|---|---|---|
| P6 thermal (after run) | PASS | NVIDIA P0 53 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001 |

### Thermal pauses

Guard on: pause at or above 78 C, resume below 47 C; 0 pause(s), 0 s paused (never timed; a paused run is not INVALID by itself).

Pinned: child_affinity_mask 0x30, child_priority HIGH on the launched process only (job priority limit refused: WinError 1314, no privilege), wrapper_affinity_mask 0xffcf, wrapper_affinity_before 0xffff

Launcher waits before this run: cooldown_s 1.0, quiet_s 189.0

| Box | Start UTC | End UTC | Seconds |
|---|---|---|---|
| preflight | 2026-11-19T01:05:11.776+00:00 | 2026-11-19T01:05:20.240+00:00 | 8.463 |
| command | 2026-11-19T01:05:20.247+00:00 | 2026-11-19T01:32:48.033+00:00 | 1647.79 |
