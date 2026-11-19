# Measured run: VALID

- command: `cmd /c call C:\Users\Gica\Github_Clones\NOSP-\playground\154_part_lod_margin_gpu\run_all.bat --quick`
- started 2026-11-18T18:53:49+00:00, ended 2026-11-18T19:03:13+00:00, 564 s; command exit code 4
- mode: record-only; wrapper exit code 4

### Before the run
- collected: 2026-11-18T18:53:49+00:00
- CPU: AMD Ryzen 9 5900HS with Radeon Graphics (8 cores / 16 threads); RAM 31.4 GB
- OS: Microsoft Windows 11 Pro 10.0.26200
- GPUs: Meta Virtual Monitor (driver 11.1.45.729); NVIDIA GeForce RTX 3080 Laptop GPU (driver 32.0.16.1088); AMD Radeon(TM) Graphics (driver 31.0.21924.61)
- power: BatteryStatus 2; plan Turbo

| Check | Status | Detail |
|---|---|---|
| P1 machine | PASS | amd-5900hs-laptop (AMD Ryzen 9 5900HS with Radeon Graphics) |
| P2 gpu | WARN | hybrid machine (NVIDIA GeForce RTX 3080 Laptop GPU, AMD Radeon(TM) Graphics): pass --expect-gpu and check the report's renderer line |
| P3 power | PASS | AC (BatteryStatus 2); plan Turbo = registry |
| P4 load | PASS | foreign CPU load 0.3 % (limit 8 %, provisional); top: claude 0.8 % of a core, OVRServer_x64 0.8 % of a core, RadeonSoftware 0.8 % of a core |
| P6 thermal | PASS | NVIDIA P0 34 C 1245 MHz of 2100 MHz, reasons 0x0000000000000000; CPU performance 126 % of base, CPU temperature unreadable (needs admin) |

### During the run

| Check | Status | Detail |
|---|---|---|
| P4 load (during) | PASS | foreign load during #1 0.8 % / during #2 0.4 % / during #3 0.1 % / during #4 0.5 % / end 0.2 % (limit 8 %) |

| Sample | UTC | Foreign load | Top foreign processes | GPU C | SM MHz | Reasons |
|---|---|---|---|---|---|---|
| during #1 | 2026-11-18T18:55:52Z | 0.8 % | claude 6.2 % of a core, claude 2.3 % of a core, claude 1.6 % of a core | 55.0 | 1830.0 | 0x0000000000000004 (SW power cap) |
| during #2 | 2026-11-18T18:57:56Z | 0.4 % | claude 2.3 % of a core, AcPowerNotification 2.3 % of a core, RuntimeBroker 0.8 % of a core | 56.0 | 1830.0 | 0x0000000000000000 |
| during #3 | 2026-11-18T18:59:59Z | 0.1 % | claude 0.8 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core | 56.0 | 1830.0 | 0x0000000000000000 |
| during #4 | 2026-11-18T19:02:02Z | 0.5 % | claude 2.3 % of a core, MicrosoftStartFeedProvider 0.8 % of a core, OVRServer_x64 0.8 % of a core | 51.0 | 1830.0 | 0x0000000000000000 |
| end | 2026-11-18T19:03:12Z | 0.2 % | RadeonSoftware 1.5 % of a core, SpotifyLauncher 0.8 % of a core, OVRServer_x64 0.8 % of a core | 56.0 | 1245.0 | 0x0000000000000001 |

GPU readings from: nvml ({'nvml': 5, 'nvidia-smi': 0, 'none': 0})

NVIDIA after the run: P8 44 C 210 MHz of 2100 MHz, reasons 0x0000000000000001

| Check | Status | Detail |
|---|---|---|
| P6 thermal (after run) | PASS | NVIDIA P8 44 C 210 MHz of 2100 MHz, reasons 0x0000000000000001 |

### Thermal pauses

Guard on: pause at or above 78 C, resume below 47 C; 0 pause(s), 0 s paused (never timed; a paused run is not INVALID by itself).

Pinned: child_affinity_mask 0x30, child_priority HIGH on the launched process only (job priority limit refused: WinError 1314, no privilege), wrapper_affinity_mask 0xffcf, wrapper_affinity_before 0xffff

Launcher waits before this run: cooldown_s 1.0, quiet_s 191.0

| Box | Start UTC | End UTC | Seconds |
|---|---|---|---|
| preflight | 2026-11-18T18:53:40.815+00:00 | 2026-11-18T18:53:49.274+00:00 | 8.459 |
| command | 2026-11-18T18:53:49.281+00:00 | 2026-11-18T19:03:09.306+00:00 | 560.025 |
