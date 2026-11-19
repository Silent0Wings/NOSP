# Measured run: VALID

- command: `cmd /c call C:\Users\Gica\Github_Clones\NOSP-\playground\88_scene_type_pooled_control\run_all.bat`
- started 2026-11-11T03:29:35+00:00, ended 2026-11-11T03:59:05+00:00, 1770 s; command exit code 4
- mode: record-only; wrapper exit code 4

### Before the run
- collected: 2026-11-11T03:29:35+00:00
- CPU: AMD Ryzen 9 5900HS with Radeon Graphics (8 cores / 16 threads); RAM 31.4 GB
- OS: Microsoft Windows 11 Pro 10.0.26200
- GPUs: Meta Virtual Monitor (driver 11.1.45.729); NVIDIA GeForce RTX 3080 Laptop GPU (driver 32.0.16.1088); AMD Radeon(TM) Graphics (driver 31.0.21924.61); Microsoft Remote Display Adapter (driver 10.0.26100.9711)
- power: BatteryStatus 2; plan Performance

| Check | Status | Detail |
|---|---|---|
| P1 machine | PASS | amd-5900hs-laptop (AMD Ryzen 9 5900HS with Radeon Graphics) |
| P2 gpu | WARN | hybrid machine (NVIDIA GeForce RTX 3080 Laptop GPU, AMD Radeon(TM) Graphics): pass --expect-gpu and check the report's renderer line |
| P3 power | PASS | AC (BatteryStatus 2); plan Performance = registry |
| P4 load | PASS | foreign CPU load 4.8 % (limit 8 %, provisional); top: claude 15.6 % of a core, Antigravity IDE 12.5 % of a core, Antigravity IDE 8.6 % of a core |
| P6 thermal | PASS | NVIDIA P0 51 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001; CPU performance 122 % of base, CPU temperature unreadable (needs admin) |

### During the run

| Check | Status | Detail |
|---|---|---|
| P4 load (during) | PASS | foreign load during #1 1.2 % / during #2 0.5 % / during #3 7.5 % / during #4 1.6 % / during #5 0.5 % / during #6 0.8 % / during #7 0.9 % / during #8 2.8 % / during #9 1.5 % / during #10 1.9 % / during #11 4.1 % / during #12 3 % / during #13 4.3 % / during #14 0.6 % / end 0.7 % (limit 8 %) |

| Sample | UTC | Foreign load | Top foreign processes |
|---|---|---|---|
| during #1 | 2026-11-11T03:31:38Z | 1.2 % | claude 7.8 % of a core, Antigravity IDE 4.7 % of a core, ArmouryCrate.UserSessionHelper 1.6 % of a core |
| during #2 | 2026-11-11T03:33:41Z | 0.5 % | claude 2.3 % of a core, CrossDeviceService 1.5 % of a core, AcPowerNotification 1.5 % of a core |
| during #3 | 2026-11-11T03:35:44Z | 7.5 % | SDXHelper 74.4 % of a core, Antigravity IDE 24.8 % of a core, Antigravity IDE 3.1 % of a core |
| during #4 | 2026-11-11T03:37:47Z | 1.6 % | Antigravity IDE 4.6 % of a core, ArmouryCrate.UserSessionHelper 3.1 % of a core, Antigravity IDE 2.3 % of a core |
| during #5 | 2026-11-11T03:39:49Z | 0.5 % | claude 2.3 % of a core, claude 1.6 % of a core, explorer 0.8 % of a core |
| during #6 | 2026-11-11T03:41:52Z | 0.8 % | claude 2.3 % of a core, ArmouryCrate.UserSessionHelper 2.3 % of a core, Antigravity IDE 1.6 % of a core |
| during #7 | 2026-11-11T03:43:55Z | 0.9 % | CrossDeviceService 3.1 % of a core, claude 1.5 % of a core, msedge 0.8 % of a core |
| during #8 | 2026-11-11T03:45:58Z | 2.8 % | claude 12.4 % of a core, Antigravity IDE 8.5 % of a core, CrossDeviceService 6.2 % of a core |
| during #9 | 2026-11-11T03:48:01Z | 1.5 % | Antigravity IDE 10.1 % of a core, claude 3.1 % of a core, OneDrive.Sync.Service 1.5 % of a core |
| during #10 | 2026-11-11T03:50:04Z | 1.9 % | Antigravity IDE 10.1 % of a core, CrossDeviceService 7 % of a core, grep 1.6 % of a core |
| during #11 | 2026-11-11T03:52:07Z | 4.1 % | Antigravity IDE 10.1 % of a core, Antigravity IDE 8.5 % of a core, Antigravity IDE 7.7 % of a core |
| during #12 | 2026-11-11T03:54:10Z | 3 % | Antigravity IDE 37.7 % of a core, claude 1.5 % of a core, Antigravity IDE 1.5 % of a core |
| during #13 | 2026-11-11T03:56:13Z | 4.3 % | Antigravity IDE 22.5 % of a core, Antigravity IDE 15.5 % of a core, Antigravity IDE 4.7 % of a core |
| during #14 | 2026-11-11T03:58:16Z | 0.6 % | Antigravity IDE 2.3 % of a core, claude 1.6 % of a core, Antigravity IDE 0.8 % of a core |
| end | 2026-11-11T03:59:05Z | 0.7 % | Antigravity IDE 1.6 % of a core, ArmouryCrate.UserSessionHelper 1.6 % of a core, cut 0.8 % of a core |

NVIDIA after the run: P0 53 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001

| Check | Status | Detail |
|---|---|---|
| P6 thermal (after run) | PASS | NVIDIA P0 53 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001 |
