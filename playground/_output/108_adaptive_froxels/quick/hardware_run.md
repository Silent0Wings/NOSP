# Measured run: INVALID: measured under foreign load

- command: `cmd /c call C:\Users\Gica\Github_Clones\NOSP-\playground\108_adaptive_froxels\run_all.bat --quick`
- started 2026-11-15T02:23:24+00:00, ended 2026-11-15T02:29:04+00:00, 340 s; command exit code 0
- mode: record-only; wrapper exit code 0

### Before the run
- collected: 2026-11-15T02:23:24+00:00
- CPU: AMD Ryzen 9 5900HS with Radeon Graphics (8 cores / 16 threads); RAM 31.4 GB
- OS: Microsoft Windows 11 Pro 10.0.26200
- GPUs: Meta Virtual Monitor (driver 11.1.45.729); NVIDIA GeForce RTX 3080 Laptop GPU (driver 32.0.16.1088); AMD Radeon(TM) Graphics (driver 31.0.21924.61)
- power: BatteryStatus 2; plan Performance

| Check | Status | Detail |
|---|---|---|
| P1 machine | PASS | amd-5900hs-laptop (AMD Ryzen 9 5900HS with Radeon Graphics) |
| P2 gpu | WARN | hybrid machine (NVIDIA GeForce RTX 3080 Laptop GPU, AMD Radeon(TM) Graphics): pass --expect-gpu and check the report's renderer line |
| P3 power | PASS | AC (BatteryStatus 2); plan Performance = registry |
| P4 load | PASS | foreign CPU load 1.2 % (limit 8 %, provisional); top: claude 10.8 % of a core, claude 3.9 % of a core, RemoteDesktopCompanion 1.5 % of a core |
| P6 thermal | PASS | NVIDIA P0 56 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001; CPU performance 122.9 % of base, CPU temperature unreadable (needs admin) |

### During the run

| Check | Status | Detail |
|---|---|---|
| P4 load (during) | FAIL | foreign load during #1 1.5 % / during #2 1.2 % / end 10.2 % (limit 8 %); worst at end: git 109.7 % of a core, BackgroundDownload 23.3 % of a core, claude 10.1 % of a core |

| Sample | UTC | Foreign load | Top foreign processes |
|---|---|---|---|
| during #1 | 2026-11-15T02:25:27Z | 1.5 % | claude 14.7 % of a core, claude 5.4 % of a core, OneDrive.Sync.Service 2.3 % of a core |
| during #2 | 2026-11-15T02:27:30Z | 1.2 % | claude 12.4 % of a core, claude 4.6 % of a core, RuntimeBroker 0.8 % of a core |
| end | 2026-11-15T02:29:04Z | 10.2 % | git 109.7 % of a core, BackgroundDownload 23.3 % of a core, claude 10.1 % of a core |

NVIDIA after the run: P0 66 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001

| Check | Status | Detail |
|---|---|---|
| P6 thermal (after run) | PASS | NVIDIA P0 66 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001 |
