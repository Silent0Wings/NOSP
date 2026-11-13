# Measured run: VALID

- command: `cmd /c call C:\Users\Gica\Github_Clones\NOSP-\playground\98_occlusion_real_model\run_all.bat`
- started 2026-11-13T12:49:08+00:00, ended 2026-11-13T12:59:10+00:00, 602 s; command exit code 0
- mode: record-only; wrapper exit code 0

### Before the run
- collected: 2026-11-13T12:49:08+00:00
- CPU: AMD Ryzen 9 5900HS with Radeon Graphics (8 cores / 16 threads); RAM 31.4 GB
- OS: Microsoft Windows 11 Pro 10.0.26200
- GPUs: Meta Virtual Monitor (driver 11.1.45.729); NVIDIA GeForce RTX 3080 Laptop GPU (driver 32.0.16.1088); AMD Radeon(TM) Graphics (driver 31.0.21924.61)
- power: BatteryStatus 2; plan Performance

| Check | Status | Detail |
|---|---|---|
| P1 machine | PASS | amd-5900hs-laptop (AMD Ryzen 9 5900HS with Radeon Graphics) |
| P2 gpu | WARN | hybrid machine (NVIDIA GeForce RTX 3080 Laptop GPU, AMD Radeon(TM) Graphics): pass --expect-gpu and check the report's renderer line |
| P3 power | PASS | AC (BatteryStatus 2); plan Performance = registry |
| P4 load | PASS | foreign CPU load 1.5 % (limit 8 %, provisional); top: Antigravity IDE 13.2 % of a core, Antigravity IDE 8.6 % of a core, syncthing 1.6 % of a core |
| P6 thermal | PASS | NVIDIA P0 55 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001; CPU performance 126.5 % of base, CPU temperature unreadable (needs admin) |

### During the run

| Check | Status | Detail |
|---|---|---|
| P4 load (during) | PASS | foreign load during #1 0.5 % / during #2 0.6 % / during #3 0.5 % / during #4 0.3 % / end 1.3 % (limit 8 %) |

| Sample | UTC | Foreign load | Top foreign processes |
|---|---|---|---|
| during #1 | 2026-11-13T12:51:11Z | 0.5 % | Antigravity IDE 3.1 % of a core, claude 2.3 % of a core, Antigravity IDE 1.6 % of a core |
| during #2 | 2026-11-13T12:53:14Z | 0.6 % | Antigravity IDE 3.9 % of a core, claude 2.3 % of a core, OVRServer_x64 0.8 % of a core |
| during #3 | 2026-11-13T12:55:17Z | 0.5 % | Antigravity IDE 4.7 % of a core, claude 2.3 % of a core, explorer 0.8 % of a core |
| during #4 | 2026-11-13T12:57:20Z | 0.3 % | Antigravity IDE 3.1 % of a core, claude 0.8 % of a core, Antigravity IDE 0.8 % of a core |
| end | 2026-11-13T12:59:10Z | 1.3 % | Antigravity IDE 6.2 % of a core, Antigravity IDE 5.4 % of a core, claude 2.3 % of a core |

NVIDIA after the run: P0 73 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001

| Check | Status | Detail |
|---|---|---|
| P6 thermal (after run) | PASS | NVIDIA P0 73 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001 |
