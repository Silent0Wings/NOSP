# Measured run: VALID

- command: `cmd /c call C:\Users\Gica\Github_Clones\NOSP-\playground\162_shadow_caster_table_tuned_baseline\run_all.bat`
- started 2026-11-19T09:09:06+00:00, ended 2026-11-19T09:19:11+00:00, 605 s; command exit code 0
- mode: record-only; wrapper exit code 0

### Before the run
- collected: 2026-11-19T09:09:06+00:00
- CPU: AMD Ryzen 9 5900HS with Radeon Graphics (8 cores / 16 threads); RAM 31.4 GB
- OS: Microsoft Windows 11 Pro 10.0.26200
- GPUs: Meta Virtual Monitor (driver 11.1.45.729); NVIDIA GeForce RTX 3080 Laptop GPU (driver 32.0.16.1088); AMD Radeon(TM) Graphics (driver 31.0.21924.61)
- power: BatteryStatus 2; plan Turbo

| Check | Status | Detail |
|---|---|---|
| P1 machine | PASS | amd-5900hs-laptop (AMD Ryzen 9 5900HS with Radeon Graphics) |
| P2 gpu | WARN | hybrid machine (NVIDIA GeForce RTX 3080 Laptop GPU, AMD Radeon(TM) Graphics): pass --expect-gpu and check the report's renderer line |
| P3 power | PASS | AC (BatteryStatus 2); plan Turbo = registry |
| P4 load | PASS | foreign CPU load 0.9 % (limit 8 %, provisional); top: AcPowerNotification 4.7 % of a core, ArmouryCrate.UserSessionHelper 2.3 % of a core, CrossDeviceService 1.6 % of a core |
| P6 thermal | PASS | NVIDIA P0 32 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001; CPU performance 119.2 % of base, CPU temperature unreadable (needs admin) |

### During the run

| Check | Status | Detail |
|---|---|---|
| P4 load (during) | PASS | foreign load during #1 0.2 % / during #2 0 % / during #3 0.5 % / during #4 0.2 % / end 0.4 % (limit 8 %) |

| Sample | UTC | Foreign load | Top foreign processes | GPU C | SM MHz | Reasons |
|---|---|---|---|---|---|---|
| during #1 | 2026-11-19T09:11:09Z | 0.2 % | explorer 0.8 % of a core, msedgewebview2 0.8 % of a core, claude 0.8 % of a core | 52.0 | 1350.0 | 0x0000000000000001 |
| during #2 | 2026-11-19T09:13:13Z | 0 % | claude 0.8 % of a core | 65.0 | 1665.0 | 0x0000000000000004 (SW power cap) |
| during #3 | 2026-11-19T09:15:17Z | 0.5 % | claude 1.5 % of a core, OVRServer_x64 1.5 % of a core, ArmouryCrate.DenoiseAI 1.5 % of a core | 68.0 | 1650.0 | 0x0000000000000004 (SW power cap) |
| during #4 | 2026-11-19T09:17:20Z | 0.2 % | RadeonSoftware 1.5 % of a core, SpotifyLauncher 0.8 % of a core, explorer 0.8 % of a core | 70.0 | 1635.0 | 0x0000000000000004 (SW power cap) |
| end | 2026-11-19T09:19:11Z | 0.4 % | CrossDeviceService 3.1 % of a core, PowerToys.ColorPickerUI 0.8 % of a core, RadeonSoftware 0.8 % of a core | 60.0 | 1245.0 | 0x0000000000000001 |

GPU readings from: nvml ({'nvml': 5, 'nvidia-smi': 0, 'none': 0})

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
| preflight | 2026-11-19T09:08:58.138+00:00 | 2026-11-19T09:09:06.520+00:00 | 8.381 |
| command | 2026-11-19T09:09:06.527+00:00 | 2026-11-19T09:19:06.917+00:00 | 600.39 |
