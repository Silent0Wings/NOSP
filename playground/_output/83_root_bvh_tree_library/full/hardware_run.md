# Measured run: INVALID: measured under foreign load

- command: `cmd /c call C:\Users\Gica\Github_Clones\NOSP-\playground\83_root_bvh_tree_library\run_all.bat --from time`
- started 2026-11-10T16:58:58+00:00, ended 2026-11-10T17:28:54+00:00, 1796 s; command exit code 0
- mode: record-only; wrapper exit code 0

### Before the run
- collected: 2026-11-10T16:58:58+00:00
- CPU: AMD Ryzen 9 5900HS with Radeon Graphics (8 cores / 16 threads); RAM 31.4 GB
- OS: Microsoft Windows 11 Pro 10.0.26200
- GPUs: Meta Virtual Monitor (driver 11.1.45.729); NVIDIA GeForce RTX 3080 Laptop GPU (driver 32.0.16.1088); AMD Radeon(TM) Graphics (driver 31.0.21924.61)
- power: BatteryStatus 2; plan Performance

| Check | Status | Detail |
|---|---|---|
| P1 machine | PASS | amd-5900hs-laptop (AMD Ryzen 9 5900HS with Radeon Graphics) |
| P2 gpu | WARN | hybrid machine (NVIDIA GeForce RTX 3080 Laptop GPU, AMD Radeon(TM) Graphics): pass --expect-gpu and check the report's renderer line |
| P3 power | PASS | AC (BatteryStatus 2); plan Performance = registry |
| P4 load | PASS | foreign CPU load 8 % (limit 8 %, provisional); top: test_ui_goldens 110.4 % of a core, claude 5.4 % of a core, Antigravity IDE 3.9 % of a core |
| P6 thermal | PASS | NVIDIA P0 53 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001; CPU performance 128.2 % of base, CPU temperature unreadable (needs admin) |

### During the run

| Check | Status | Detail |
|---|---|---|
| P4 load (during) | FAIL | foreign load during #1 0.9 % / during #2 3.3 % / during #3 1.1 % / during #4 3.3 % / during #5 1.4 % / during #6 2.3 % / during #7 1.6 % / during #8 1.5 % / during #9 2.4 % / during #10 1.6 % / during #11 3.5 % / during #12 3.4 % / during #13 7.4 % / during #14 15.1 % / end 7.6 % (limit 8 %); worst at during #14: test_ui_goldens 112.8 % of a core, BackgroundDownload 96.6 % of a core, claude 4.6 % of a core |

| Sample | UTC | Foreign load | Top foreign processes |
|---|---|---|---|
| during #1 | 2026-11-10T17:01:01Z | 0.9 % | Antigravity IDE 7 % of a core, Antigravity IDE 6.2 % of a core, claude 0.8 % of a core |
| during #2 | 2026-11-10T17:03:03Z | 3.3 % | Antigravity IDE 14.8 % of a core, Antigravity IDE 8.5 % of a core, comet 4.7 % of a core |
| during #3 | 2026-11-10T17:05:07Z | 1.1 % | Antigravity IDE 4.6 % of a core, Antigravity IDE 3.1 % of a core, MSBuild 2.3 % of a core |
| during #4 | 2026-11-10T17:07:10Z | 3.3 % | Antigravity IDE 7.7 % of a core, claude 4.6 % of a core, MSBuild 3.9 % of a core |
| during #5 | 2026-11-10T17:09:13Z | 1.4 % | Antigravity IDE 5.4 % of a core, claude 1.5 % of a core, claude 1.5 % of a core |
| during #6 | 2026-11-10T17:11:16Z | 2.3 % | Antigravity IDE 20.1 % of a core, Antigravity IDE 6.2 % of a core, Antigravity IDE 3.1 % of a core |
| during #7 | 2026-11-10T17:13:18Z | 1.6 % | pwsh 4.6 % of a core, MSBuild 3.1 % of a core, Antigravity IDE 3.1 % of a core |
| during #8 | 2026-11-10T17:15:21Z | 1.5 % | MSBuild 5.4 % of a core, Antigravity IDE 3.1 % of a core, claude 3.1 % of a core |
| during #9 | 2026-11-10T17:17:24Z | 2.4 % | pwsh 9.3 % of a core, audiodg 7.8 % of a core, Antigravity IDE 5.4 % of a core |
| during #10 | 2026-11-10T17:19:27Z | 1.6 % | Antigravity IDE 14.8 % of a core, Antigravity IDE 3.1 % of a core, claude 1.6 % of a core |
| during #11 | 2026-11-10T17:21:30Z | 3.5 % | Antigravity IDE 20.1 % of a core, Antigravity IDE 6.2 % of a core, MSBuild 5.4 % of a core |
| during #12 | 2026-11-10T17:23:33Z | 3.4 % | Antigravity IDE 21.7 % of a core, pwsh 13.2 % of a core, Antigravity IDE 6.2 % of a core |
| during #13 | 2026-11-10T17:25:36Z | 7.4 % | test_ui_goldens 111.9 % of a core, Antigravity IDE 3.1 % of a core, claude 1.6 % of a core |
| during #14 | 2026-11-10T17:27:39Z | 15.1 % | test_ui_goldens 112.8 % of a core, BackgroundDownload 96.6 % of a core, claude 4.6 % of a core |
| end | 2026-11-10T17:28:53Z | 7.6 % | test_ui_goldens 112.7 % of a core, Antigravity IDE 2.3 % of a core, claude 1.5 % of a core |

NVIDIA after the run: P0 57 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001

| Check | Status | Detail |
|---|---|---|
| P6 thermal (after run) | PASS | NVIDIA P0 57 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001 |
