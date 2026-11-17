# Measured run: VALID

- command: `cmd /c call C:\Users\Gica\Github_Clones\NOSP-\playground\127_onion_inference_hysteresis\run_all.bat`
- started 2026-11-17T18:23:02+00:00, ended 2026-11-17T18:33:34+00:00, 632 s; command exit code 3
- mode: record-only; wrapper exit code 3

### Before the run
- collected: 2026-11-17T18:23:02+00:00
- CPU: AMD Ryzen 9 5900HS with Radeon Graphics (8 cores / 16 threads); RAM 31.4 GB
- OS: Microsoft Windows 11 Pro 10.0.26200
- GPUs: Meta Virtual Monitor (driver 11.1.45.729); NVIDIA GeForce RTX 3080 Laptop GPU (driver 32.0.16.1088); AMD Radeon(TM) Graphics (driver 31.0.21924.61)
- power: BatteryStatus 2; plan Turbo

| Check | Status | Detail |
|---|---|---|
| P1 machine | PASS | amd-5900hs-laptop (AMD Ryzen 9 5900HS with Radeon Graphics) |
| P2 gpu | WARN | hybrid machine (NVIDIA GeForce RTX 3080 Laptop GPU, AMD Radeon(TM) Graphics): pass --expect-gpu and check the report's renderer line |
| P3 power | PASS | AC (BatteryStatus 2); plan Turbo = registry |
| P4 load | PASS | foreign CPU load 0.5 % (limit 8 %, provisional); top: claude 2.3 % of a core, claude 1.6 % of a core, OVRServer_x64 0.8 % of a core |
| P6 thermal | PASS | NVIDIA P8 33 C 210 MHz of 2100 MHz, reasons 0x0000000000000001; CPU performance 129.8 % of base, CPU temperature unreadable (needs admin) |

### During the run

| Check | Status | Detail |
|---|---|---|
| P4 load (during) | PASS | foreign load during #1 0.3 % / during #2 0.3 % / during #3 0 % / during #4 0.4 % / during #5 0.3 % / end 1.7 % (limit 8 %) |

| Sample | UTC | Foreign load | Top foreign processes | GPU C | SM MHz | Reasons |
|---|---|---|---|---|---|---|
| during #1 | 2026-11-17T18:25:05Z | 0.3 % | MSPCManagerService 1.5 % of a core, RadeonSoftware 0.8 % of a core, RuntimeBroker 0.8 % of a core | 36.0 | 210.0 | 0x0000000000000001 |
| during #2 | 2026-11-17T18:27:09Z | 0.3 % | syncthing 1.5 % of a core, ArmouryCrate.UserSessionHelper 1.5 % of a core, claude 0.8 % of a core | 36.0 | 210.0 | 0x0000000000000001 |
| during #3 | 2026-11-17T18:29:12Z | 0 % | FortiTray 0.8 % of a core | 36.0 | 210.0 | 0x0000000000000001 |
| during #4 | 2026-11-17T18:31:16Z | 0.4 % | claude 2.3 % of a core, ArmouryCrate.DenoiseAI 1.5 % of a core, OVRServer_x64 0.8 % of a core | 36.0 | 210.0 | 0x0000000000000001 |
| during #5 | 2026-11-17T18:33:19Z | 0.3 % | claude 1.6 % of a core, CrossDeviceService 0.8 % of a core, SpotifyLauncher 0.8 % of a core | 36.0 | 210.0 | 0x0000000000000001 |
| end | 2026-11-17T18:33:34Z | 1.7 % | ChatGPT 24.8 % of a core, claude 2.3 % of a core, ChatGPT 0.8 % of a core | 37.0 | 210.0 | 0x0000000000000001 |

GPU readings from: nvml ({'nvml': 6, 'nvidia-smi': 0, 'none': 0})

NVIDIA after the run: P8 37 C 210 MHz of 2100 MHz, reasons 0x0000000000000001

| Check | Status | Detail |
|---|---|---|
| P6 thermal (after run) | PASS | NVIDIA P8 37 C 210 MHz of 2100 MHz, reasons 0x0000000000000001 |

### Thermal pauses

Guard on: pause at or above 78 C, resume below 47 C; 0 pause(s), 0 s paused (never timed; a paused run is not INVALID by itself).

Pinned: child_affinity_mask 0x30, child_priority HIGH on the launched process only (job priority limit refused: WinError 1314, no privilege), wrapper_affinity_mask 0xffcf, wrapper_affinity_before 0xffff

Launcher waits before this run: cooldown_s 0.0, quiet_s 182.0

| Box | Start UTC | End UTC | Seconds |
|---|---|---|---|
| preflight | 2026-11-17T18:22:54.402+00:00 | 2026-11-17T18:23:02.025+00:00 | 7.623 |
| command | 2026-11-17T18:23:02.032+00:00 | 2026-11-17T18:33:30.942+00:00 | 628.91 |
