# Measured run: VALID

- command: `cmd /c call C:\Users\Gica\Github_Clones\NOSP-\playground\147_one_mesh_table_normal_bins\run_all.bat`
- started 2026-11-18T19:29:45+00:00, ended 2026-11-18T20:21:04+00:00, 3079 s; command exit code 0
- mode: record-only; wrapper exit code 0

### Before the run
- collected: 2026-11-18T19:29:45+00:00
- CPU: AMD Ryzen 9 5900HS with Radeon Graphics (8 cores / 16 threads); RAM 31.4 GB
- OS: Microsoft Windows 11 Pro 10.0.26200
- GPUs: Meta Virtual Monitor (driver 11.1.45.729); NVIDIA GeForce RTX 3080 Laptop GPU (driver 32.0.16.1088); AMD Radeon(TM) Graphics (driver 31.0.21924.61)
- power: BatteryStatus 2; plan Turbo

| Check | Status | Detail |
|---|---|---|
| P1 machine | PASS | amd-5900hs-laptop (AMD Ryzen 9 5900HS with Radeon Graphics) |
| P2 gpu | WARN | hybrid machine (NVIDIA GeForce RTX 3080 Laptop GPU, AMD Radeon(TM) Graphics): pass --expect-gpu and check the report's renderer line |
| P3 power | PASS | AC (BatteryStatus 2); plan Turbo = registry |
| P4 load | PASS | foreign CPU load 1.3 % (limit 8 %, provisional); top: claude 8.5 % of a core, claude 8.5 % of a core, claude 2.3 % of a core |
| P6 thermal | PASS | NVIDIA P0 35 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001; CPU performance 113.3 % of base, CPU temperature unreadable (needs admin) |

### During the run

| Check | Status | Detail |
|---|---|---|
| P4 load (during) | PASS | foreign load during #1 0.6 % / during #2 0.7 % / during #3 0.3 % / during #4 0.4 % / during #5 0.2 % / during #6 0.2 % / during #7 0.6 % / during #8 0.4 % / during #9 0.2 % / during #10 0.1 % / during #11 0.3 % / during #12 1 % / during #13 0.5 % / during #14 0.2 % / during #15 0.4 % / during #16 0.4 % / during #17 0.3 % / during #18 0.2 % / during #19 0.2 % / during #20 1.9 % / during #21 0.1 % / during #22 0.3 % / during #23 0.7 % / during #24 0.4 % / end 0.1 % (limit 8 %) |

| Sample | UTC | Foreign load | Top foreign processes | GPU C | SM MHz | Reasons |
|---|---|---|---|---|---|---|
| during #1 | 2026-11-18T19:31:48Z | 0.6 % | claude 4.6 % of a core, claude 3.9 % of a core, claude 1.5 % of a core | 56.0 | 1830.0 | 0x0000000000000000 |
| during #2 | 2026-11-18T19:33:52Z | 0.7 % | claude 4.6 % of a core, claude 3.1 % of a core, python3.9 0.8 % of a core | 63.0 | 1830.0 | 0x0000000000000000 |
| during #3 | 2026-11-18T19:35:55Z | 0.3 % | claude 1.6 % of a core, CrossDeviceService 0.8 % of a core, claude 0.8 % of a core | 66.0 | 1830.0 | 0x0000000000000000 |
| during #4 | 2026-11-18T19:37:59Z | 0.4 % | claude 3.1 % of a core, MSPCManagerService 0.8 % of a core, SpotifyLauncher 0.8 % of a core | 63.0 | 1800.0 | 0x0000000000000004 (SW power cap) |
| during #5 | 2026-11-18T19:40:02Z | 0.2 % | explorer 1.6 % of a core, AcPowerNotification 1.6 % of a core | 64.0 | 1830.0 | 0x0000000000000000 |
| during #6 | 2026-11-18T19:42:06Z | 0.2 % | claude 1.6 % of a core, syncthing 0.8 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core | 65.0 | 1830.0 | 0x0000000000000004 (SW power cap) |
| during #7 | 2026-11-18T19:44:09Z | 0.6 % | explorer 2.3 % of a core, CrossDeviceService 0.8 % of a core, RadeonSoftware 0.8 % of a core | 61.0 | 1830.0 | 0x0000000000000000 |
| during #8 | 2026-11-18T19:46:13Z | 0.4 % | claude 2.3 % of a core, AcPowerNotification 1.5 % of a core, explorer 0.8 % of a core | 61.0 | 1830.0 | 0x0000000000000000 |
| during #9 | 2026-11-18T19:48:16Z | 0.2 % | OVRServer_x64 1.6 % of a core, RadeonSoftware 0.8 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core | 66.0 | 1830.0 | 0x0000000000000004 (SW power cap) |
| during #10 | 2026-11-18T19:50:20Z | 0.1 % | OVRServer_x64 0.8 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core | 59.0 | 1830.0 | 0x0000000000000000 |
| during #11 | 2026-11-18T19:52:23Z | 0.3 % | claude 1.5 % of a core, OVRServer_x64 0.8 % of a core, RadeonSoftware 0.8 % of a core | 65.0 | 1740.0 | 0x0000000000000004 (SW power cap) |
| during #12 | 2026-11-18T19:54:27Z | 1 % | claude 5.4 % of a core, claude 3.1 % of a core, chrome 1.6 % of a core | 67.0 | 1755.0 | 0x0000000000000004 (SW power cap) |
| during #13 | 2026-11-18T19:56:31Z | 0.5 % | claude 3.1 % of a core, ArmouryCrate.UserSessionHelper 2.3 % of a core, ArmouryCrate.DenoiseAI 2.3 % of a core | 64.0 | 1800.0 | 0x0000000000000004 (SW power cap) |
| during #14 | 2026-11-18T19:58:35Z | 0.2 % | RadeonSoftware 0.8 % of a core, syncthing 0.8 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core | 67.0 | 1830.0 | 0x0000000000000004 (SW power cap) |
| during #15 | 2026-11-18T20:00:38Z | 0.4 % | ArmouryCrate.UserSessionHelper 1.6 % of a core, PowerToys.PowerLauncher 1.6 % of a core, AcPowerNotification 1.6 % of a core | 62.0 | 1830.0 | 0x0000000000000000 |
| during #16 | 2026-11-18T20:02:42Z | 0.4 % | ArmouryCrate.UserSessionHelper 1.5 % of a core, claude 1.5 % of a core, AcPowerNotification 1.5 % of a core | 67.0 | 1725.0 | 0x0000000000000004 (SW power cap) |
| during #17 | 2026-11-18T20:04:46Z | 0.3 % | claude 3.1 % of a core, explorer 0.8 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core | 64.0 | 1830.0 | 0x0000000000000004 (SW power cap) |
| during #18 | 2026-11-18T20:06:49Z | 0.2 % | PowerToys.ColorPickerUI 0.8 % of a core, RadeonSoftware 0.8 % of a core, msedgewebview2 0.8 % of a core | 65.0 | 1815.0 | 0x0000000000000004 (SW power cap) |
| during #19 | 2026-11-18T20:08:53Z | 0.2 % | ArmouryCrate.UserSessionHelper 1.5 % of a core, RadeonSoftware 0.8 % of a core, ArmouryCrate.DenoiseAI 0.8 % of a core | 67.0 | 1830.0 | 0x0000000000000004 (SW power cap) |
| during #20 | 2026-11-18T20:10:57Z | 1.9 % | chrome 6.2 % of a core, claude 4.6 % of a core, claude 4.6 % of a core | 63.0 | 1755.0 | 0x0000000000000004 (SW power cap) |
| during #21 | 2026-11-18T20:13:00Z | 0.1 % | PowerToys.MouseWithoutBorders 0.8 % of a core, claude 0.8 % of a core, claude 0.8 % of a core | 67.0 | 1770.0 | 0x0000000000000004 (SW power cap) |
| during #22 | 2026-11-18T20:15:04Z | 0.3 % | claude 1.5 % of a core, ArmouryCrate.DenoiseAI 1.5 % of a core, AMDRSSrcExt 0.8 % of a core | 63.0 | 1785.0 | 0x0000000000000004 (SW power cap) |
| during #23 | 2026-11-18T20:17:07Z | 0.7 % | claude 7.8 % of a core, AcPowerNotification 1.6 % of a core, claude 0.8 % of a core | 65.0 | 1800.0 | 0x0000000000000004 (SW power cap) |
| during #24 | 2026-11-18T20:19:11Z | 0.4 % | claude 2.3 % of a core, CrossDeviceService 1.6 % of a core, claude 1.6 % of a core | 62.0 | 1815.0 | 0x0000000000000004 (SW power cap) |
| end | 2026-11-18T20:21:03Z | 0.1 % | conhost 0.8 % of a core, claude 0.8 % of a core | 57.0 | 1245.0 | 0x0000000000000001 |

GPU readings from: nvml ({'nvml': 25, 'nvidia-smi': 0, 'none': 0})

NVIDIA after the run: P0 52 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001

| Check | Status | Detail |
|---|---|---|
| P6 thermal (after run) | PASS | NVIDIA P0 52 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001 |

### Thermal pauses

Guard on: pause at or above 78 C, resume below 47 C; 0 pause(s), 0 s paused (never timed; a paused run is not INVALID by itself).

Pinned: child_affinity_mask 0x30, child_priority HIGH on the launched process only (job priority limit refused: WinError 1314, no privilege), wrapper_affinity_mask 0xffcf, wrapper_affinity_before 0xffff

Launcher waits before this run: cooldown_s 1.0, quiet_s 190.0

| Box | Start UTC | End UTC | Seconds |
|---|---|---|---|
| preflight | 2026-11-18T19:29:36.743+00:00 | 2026-11-18T19:29:45.253+00:00 | 8.51 |
| command | 2026-11-18T19:29:45.259+00:00 | 2026-11-18T20:20:59.440+00:00 | 3074.18 |
