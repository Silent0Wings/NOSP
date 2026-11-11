# Measured run: INVALID: measured under foreign load; PREFLIGHT FAIL (P4 load), ran anyway

- command: `cmd /c call C:\Users\Gica\Github_Clones\NOSP-\playground\92_gpu_draw_batched\run_all.bat`
- started 2026-11-11T13:30:25+00:00, ended 2026-11-11T13:56:26+00:00, 1561 s; command exit code 3
- mode: record-only; wrapper exit code 3

### Before the run
- collected: 2026-11-11T13:30:25+00:00
- CPU: AMD Ryzen 9 5900HS with Radeon Graphics (8 cores / 16 threads); RAM 31.4 GB
- OS: Microsoft Windows 11 Pro 10.0.26200
- GPUs: Meta Virtual Monitor (driver 11.1.45.729); NVIDIA GeForce RTX 3080 Laptop GPU (driver 32.0.16.1088); AMD Radeon(TM) Graphics (driver 31.0.21924.61)
- power: BatteryStatus 2; plan Performance

| Check | Status | Detail |
|---|---|---|
| P1 machine | PASS | amd-5900hs-laptop (AMD Ryzen 9 5900HS with Radeon Graphics) |
| P2 gpu | WARN | hybrid machine (NVIDIA GeForce RTX 3080 Laptop GPU, AMD Radeon(TM) Graphics): pass --expect-gpu and check the report's renderer line |
| P3 power | PASS | AC (BatteryStatus 2); plan Performance = registry |
| P4 load | FAIL | foreign CPU load 8.1 % (limit 8 %, provisional); top: Antigravity IDE 107.1 % of a core, Antigravity IDE 10.1 % of a core, Antigravity IDE 7 % of a core |
| P6 thermal | PASS | NVIDIA P0 55 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001; CPU performance 126.6 % of base, CPU temperature unreadable (needs admin) |

### During the run

| Check | Status | Detail |
|---|---|---|
| P4 load (during) | FAIL | foreign load during #1 7.9 % / during #2 8.4 % / during #3 8.4 % / during #4 8.4 % / during #5 8.8 % / during #6 8.5 % / during #7 8.8 % / during #8 8.1 % / during #9 8.7 % / during #10 8.8 % / during #11 8.1 % / during #12 8.9 % / end 8.4 % (limit 8 %); worst at during #12: Antigravity IDE 106.1 % of a core, Antigravity IDE 13.9 % of a core, CrossDeviceService 7 % of a core |

| Sample | UTC | Foreign load | Top foreign processes |
|---|---|---|---|
| during #1 | 2026-11-11T13:32:27Z | 7.9 % | Antigravity IDE 103.3 % of a core, Antigravity IDE 16.3 % of a core, Antigravity IDE 3.9 % of a core |
| during #2 | 2026-11-11T13:34:30Z | 8.4 % | Antigravity IDE 106.6 % of a core, Antigravity IDE 16.2 % of a core, Antigravity IDE 7 % of a core |
| during #3 | 2026-11-11T13:36:33Z | 8.4 % | Antigravity IDE 106.6 % of a core, Antigravity IDE 16.3 % of a core, Antigravity IDE 9.3 % of a core |
| during #4 | 2026-11-11T13:38:36Z | 8.4 % | Antigravity IDE 109.7 % of a core, Antigravity IDE 14.8 % of a core, Antigravity IDE 7.8 % of a core |
| during #5 | 2026-11-11T13:40:39Z | 8.8 % | Antigravity IDE 107.3 % of a core, Antigravity IDE 23.2 % of a core, Antigravity IDE 6.2 % of a core |
| during #6 | 2026-11-11T13:42:42Z | 8.5 % | Antigravity IDE 110.6 % of a core, Antigravity IDE 16.2 % of a core, Antigravity IDE 6.2 % of a core |
| during #7 | 2026-11-11T13:44:45Z | 8.8 % | Antigravity IDE 108.7 % of a core, Antigravity IDE 16.3 % of a core, Antigravity IDE 7 % of a core |
| during #8 | 2026-11-11T13:46:48Z | 8.1 % | Antigravity IDE 108.2 % of a core, Antigravity IDE 9.3 % of a core, Antigravity IDE 4.6 % of a core |
| during #9 | 2026-11-11T13:48:51Z | 8.7 % | Antigravity IDE 112.2 % of a core, Antigravity IDE 12.4 % of a core, Antigravity IDE 4.6 % of a core |
| during #10 | 2026-11-11T13:50:54Z | 8.8 % | Antigravity IDE 110.5 % of a core, Antigravity IDE 10.1 % of a core, Antigravity IDE 5.4 % of a core |
| during #11 | 2026-11-11T13:52:57Z | 8.1 % | Antigravity IDE 110.3 % of a core, Antigravity IDE 9.3 % of a core, Antigravity IDE 6.2 % of a core |
| during #12 | 2026-11-11T13:55:00Z | 8.9 % | Antigravity IDE 106.1 % of a core, Antigravity IDE 13.9 % of a core, CrossDeviceService 7 % of a core |
| end | 2026-11-11T13:56:26Z | 8.4 % | Antigravity IDE 107 % of a core, Antigravity IDE 9.3 % of a core, Antigravity IDE 7 % of a core |

NVIDIA after the run: P0 66 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001

| Check | Status | Detail |
|---|---|---|
| P6 thermal (after run) | PASS | NVIDIA P0 66 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001 |
