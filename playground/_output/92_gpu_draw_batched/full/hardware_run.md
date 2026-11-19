# Measured run: INVALID: measured under foreign load; PREFLIGHT FAIL (P4 load), ran anyway

- command: `cmd /c call C:\Users\Gica\Github_Clones\NOSP-\playground\92_gpu_draw_batched\run_all.bat`
- started 2026-11-11T21:28:18+00:00, ended 2026-11-11T21:54:29+00:00, 1571 s; command exit code 3
- mode: record-only; wrapper exit code 3

### Before the run
- collected: 2026-11-11T21:28:18+00:00
- CPU: AMD Ryzen 9 5900HS with Radeon Graphics (8 cores / 16 threads); RAM 31.4 GB
- OS: Microsoft Windows 11 Pro 10.0.26200
- GPUs: Meta Virtual Monitor (driver 11.1.45.729); NVIDIA GeForce RTX 3080 Laptop GPU (driver 32.0.16.1088); AMD Radeon(TM) Graphics (driver 31.0.21924.61)
- power: BatteryStatus 2; plan Performance

| Check | Status | Detail |
|---|---|---|
| P1 machine | PASS | amd-5900hs-laptop (AMD Ryzen 9 5900HS with Radeon Graphics) |
| P2 gpu | WARN | hybrid machine (NVIDIA GeForce RTX 3080 Laptop GPU, AMD Radeon(TM) Graphics): pass --expect-gpu and check the report's renderer line |
| P3 power | PASS | AC (BatteryStatus 2); plan Performance = registry |
| P4 load | FAIL | foreign CPU load 8.4 % (limit 8 %, provisional); top: Antigravity IDE 110.5 % of a core, Antigravity IDE 15.6 % of a core, Antigravity IDE 3.1 % of a core |
| P6 thermal | PASS | NVIDIA P0 56 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001; CPU performance 125.8 % of base, CPU temperature unreadable (needs admin) |

### During the run

| Check | Status | Detail |
|---|---|---|
| P4 load (during) | FAIL | foreign load during #1 8.6 % / during #2 8.2 % / during #3 8 % / during #4 7.9 % / during #5 9.2 % / during #6 8.3 % / during #7 8 % / during #8 8.3 % / during #9 8.4 % / during #10 8.4 % / during #11 8.6 % / during #12 7.9 % / end 9.1 % (limit 8 %); worst at during #5: Antigravity IDE 109.4 % of a core, Antigravity IDE 11.6 % of a core, CrossDeviceService 7 % of a core |

| Sample | UTC | Foreign load | Top foreign processes |
|---|---|---|---|
| during #1 | 2026-11-11T21:30:21Z | 8.6 % | Antigravity IDE 105.9 % of a core, Antigravity IDE 14.7 % of a core, Antigravity IDE 7 % of a core |
| during #2 | 2026-11-11T21:32:24Z | 8.2 % | Antigravity IDE 110.1 % of a core, Antigravity IDE 12.4 % of a core, Antigravity IDE 7 % of a core |
| during #3 | 2026-11-11T21:34:27Z | 8 % | Antigravity IDE 106.5 % of a core, Antigravity IDE 13.2 % of a core, Antigravity IDE 4.7 % of a core |
| during #4 | 2026-11-11T21:36:29Z | 7.9 % | Antigravity IDE 106.1 % of a core, Antigravity IDE 14.7 % of a core, Antigravity IDE 3.1 % of a core |
| during #5 | 2026-11-11T21:38:32Z | 9.2 % | Antigravity IDE 109.4 % of a core, Antigravity IDE 11.6 % of a core, CrossDeviceService 7 % of a core |
| during #6 | 2026-11-11T21:40:35Z | 8.3 % | Antigravity IDE 109.5 % of a core, Antigravity IDE 14 % of a core, Antigravity IDE 5.4 % of a core |
| during #7 | 2026-11-11T21:42:38Z | 8 % | Antigravity IDE 108.4 % of a core, Antigravity IDE 11.6 % of a core, Antigravity IDE 3.1 % of a core |
| during #8 | 2026-11-11T21:44:42Z | 8.3 % | Antigravity IDE 111.4 % of a core, Antigravity IDE 15.5 % of a core, Antigravity IDE 4.6 % of a core |
| during #9 | 2026-11-11T21:46:44Z | 8.4 % | Antigravity IDE 107.8 % of a core, Antigravity IDE 14 % of a core, Antigravity IDE 5.4 % of a core |
| during #10 | 2026-11-11T21:48:47Z | 8.4 % | Antigravity IDE 109.7 % of a core, Antigravity IDE 10.8 % of a core, Antigravity IDE 7.7 % of a core |
| during #11 | 2026-11-11T21:50:50Z | 8.6 % | Antigravity IDE 108.8 % of a core, Antigravity IDE 15.5 % of a core, Antigravity IDE 4.7 % of a core |
| during #12 | 2026-11-11T21:52:53Z | 7.9 % | Antigravity IDE 107.3 % of a core, Antigravity IDE 10.9 % of a core, Antigravity IDE 7.8 % of a core |
| end | 2026-11-11T21:54:29Z | 9.1 % | Antigravity IDE 106.6 % of a core, Antigravity IDE 11.6 % of a core, Antigravity IDE 9.3 % of a core |

NVIDIA after the run: P0 72 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001

| Check | Status | Detail |
|---|---|---|
| P6 thermal (after run) | PASS | NVIDIA P0 72 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001 |
