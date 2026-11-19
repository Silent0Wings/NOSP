# Measured run: INVALID: measured under foreign load

- command: `cmd /c call C:\Users\Gica\Github_Clones\NOSP-\playground\84_root_bvh_low_ray_twins\run_all.bat`
- started 2026-11-10T17:39:12+00:00, ended 2026-11-10T17:54:58+00:00, 947 s; command exit code 0
- mode: record-only; wrapper exit code 0

### Before the run
- collected: 2026-11-10T17:39:12+00:00
- CPU: AMD Ryzen 9 5900HS with Radeon Graphics (8 cores / 16 threads); RAM 31.4 GB
- OS: Microsoft Windows 11 Pro 10.0.26200
- GPUs: Meta Virtual Monitor (driver 11.1.45.729); NVIDIA GeForce RTX 3080 Laptop GPU (driver 32.0.16.1088); AMD Radeon(TM) Graphics (driver 31.0.21924.61)
- power: BatteryStatus 2; plan Performance

| Check | Status | Detail |
|---|---|---|
| P1 machine | PASS | amd-5900hs-laptop (AMD Ryzen 9 5900HS with Radeon Graphics) |
| P2 gpu | WARN | hybrid machine (NVIDIA GeForce RTX 3080 Laptop GPU, AMD Radeon(TM) Graphics): pass --expect-gpu and check the report's renderer line |
| P3 power | PASS | AC (BatteryStatus 2); plan Performance = registry |
| P4 load | PASS | foreign CPU load 3.3 % (limit 8 %, provisional); top: Antigravity IDE 21.7 % of a core, Antigravity IDE 9.3 % of a core, claude 6.2 % of a core |
| P6 thermal | PASS | NVIDIA P0 53 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001; CPU performance 116.7 % of base, CPU temperature unreadable (needs admin) |

### During the run

| Check | Status | Detail |
|---|---|---|
| P4 load (during) | FAIL | foreign load during #1 1.8 % / during #2 7.8 % / during #3 1.4 % / during #4 3.2 % / during #5 1.3 % / during #6 1.5 % / during #7 7.2 % / end 10.1 % (limit 8 %); worst at end: python 113.6 % of a core, python 17.8 % of a core, claude 11.6 % of a core |

| Sample | UTC | Foreign load | Top foreign processes |
|---|---|---|---|
| during #1 | 2026-11-10T17:41:14Z | 1.8 % | Antigravity IDE 14.7 % of a core, Antigravity IDE 7 % of a core, Antigravity IDE 3.1 % of a core |
| during #2 | 2026-11-10T17:43:17Z | 7.8 % | test_ui_goldens 111.7 % of a core, Antigravity IDE 3.1 % of a core, claude 1.6 % of a core |
| during #3 | 2026-11-10T17:45:20Z | 1.4 % | audiodg 4.6 % of a core, Antigravity IDE 3.9 % of a core, Antigravity IDE 3.9 % of a core |
| during #4 | 2026-11-10T17:47:23Z | 3.2 % | Antigravity IDE 15.5 % of a core, Antigravity IDE 9.3 % of a core, Antigravity IDE 5.4 % of a core |
| during #5 | 2026-11-10T17:49:26Z | 1.3 % | Antigravity IDE 3.9 % of a core, Antigravity IDE 2.3 % of a core, claude 1.5 % of a core |
| during #6 | 2026-11-10T17:51:29Z | 1.5 % | Antigravity IDE 4.6 % of a core, CrossDeviceService 3.1 % of a core, ArmouryCrate.UserSessionHelper 2.3 % of a core |
| during #7 | 2026-11-10T17:53:31Z | 7.2 % | grep 75.2 % of a core, Antigravity IDE 20.2 % of a core, Antigravity IDE 7 % of a core |
| end | 2026-11-10T17:54:58Z | 10.1 % | python 113.6 % of a core, python 17.8 % of a core, claude 11.6 % of a core |

NVIDIA after the run: P0 56 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001

| Check | Status | Detail |
|---|---|---|
| P6 thermal (after run) | PASS | NVIDIA P0 56 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001 |
