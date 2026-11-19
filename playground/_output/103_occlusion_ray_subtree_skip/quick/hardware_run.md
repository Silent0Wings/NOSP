# Measured run: NOT MEASURED: command could not be launched (cmd: SetInformationJobObject failed: [WinError 1314] A required privilege is not held by the client.)

- command: `cmd /c call C:\Users\Gica\Github_Clones\NOSP-\playground\103_occlusion_ray_subtree_skip\run_all.bat --quick`
- started 2026-11-17T04:16:55+00:00; the command could NOT be launched: cmd: SetInformationJobObject failed: [WinError 1314] A required privilege is not held by the client.
- mode: record-only; wrapper exit code 3

### Before the run
- collected: 2026-11-17T04:16:55+00:00
- CPU: AMD Ryzen 9 5900HS with Radeon Graphics (8 cores / 16 threads); RAM 31.4 GB
- OS: Microsoft Windows 11 Pro 10.0.26200
- GPUs: Meta Virtual Monitor (driver 11.1.45.729); NVIDIA GeForce RTX 3080 Laptop GPU (driver 32.0.16.1088); AMD Radeon(TM) Graphics (driver 31.0.21924.61)
- power: BatteryStatus 2; plan Performance

| Check | Status | Detail |
|---|---|---|
| P1 machine | PASS | amd-5900hs-laptop (AMD Ryzen 9 5900HS with Radeon Graphics) |
| P2 gpu | WARN | hybrid machine (NVIDIA GeForce RTX 3080 Laptop GPU, AMD Radeon(TM) Graphics): pass --expect-gpu and check the report's renderer line |
| P3 power | PASS | AC (BatteryStatus 2); plan Performance = registry |
| P4 load | PASS | foreign CPU load 0.5 % (limit 8 %, provisional); top: claude 2.3 % of a core, claude 1.6 % of a core, RemoteDesktopCompanion 1.6 % of a core |
| P6 thermal | PASS | NVIDIA P0 54 C 1245 MHz of 2100 MHz, reasons 0x0000000000000000; CPU performance 115.2 % of base, CPU temperature unreadable (needs admin) |

### During the run

| Check | Status | Detail |
|---|---|---|
| P4 load (during) | PASS | foreign load end 0.4 % (limit 8 %) |

| Sample | UTC | Foreign load | Top foreign processes | GPU C | SM MHz | Reasons |
|---|---|---|---|---|---|---|
| end | 2026-11-17T04:16:59Z | 0.4 % | claude 1.6 % of a core, claude 0.8 % of a core, CrossDeviceService 0.8 % of a core | 55.0 | 1245.0 | 0x0000000000000000 |

GPU readings from: nvml ({'nvml': 1, 'nvidia-smi': 0, 'none': 0})

NVIDIA after the run: P0 55 C 1245 MHz of 2100 MHz, reasons 0x0000000000000000

| Check | Status | Detail |
|---|---|---|
| P6 thermal (after run) | PASS | NVIDIA P0 55 C 1245 MHz of 2100 MHz, reasons 0x0000000000000000 |

### Thermal pauses

Guard on: pause at or above 78 C, resume below 47 C; 0 pause(s), 0 s paused (never timed; a paused run is not INVALID by itself).

Launcher waits before this run: cooldown_s 3002.0, quiet_s 189.0

| Box | Start UTC | End UTC | Seconds |
|---|---|---|---|
| preflight | 2026-11-17T04:16:46.087+00:00 | 2026-11-17T04:16:55.081+00:00 | 8.994 |
| command | 2026-11-17T04:16:55.087+00:00 | 2026-11-17T04:16:55.099+00:00 | 0.012 |
