# Measured run: VALID

- command: `cmd /c call C:\Users\Gica\Github_Clones\NOSP-\playground\85_root_bvh_scene_type\run_all.bat --from time`
- started 2026-11-11T00:12:09+00:00, ended 2026-11-11T00:40:59+00:00, 1731 s; command exit code 3
- mode: record-only; wrapper exit code 3

### Before the run
- collected: 2026-11-11T00:12:09+00:00
- CPU: AMD Ryzen 9 5900HS with Radeon Graphics (8 cores / 16 threads); RAM 31.4 GB
- OS: Microsoft Windows 11 Pro 10.0.26200
- GPUs: Meta Virtual Monitor (driver 11.1.45.729); NVIDIA GeForce RTX 3080 Laptop GPU (driver 32.0.16.1088); AMD Radeon(TM) Graphics (driver 31.0.21924.61)
- power: BatteryStatus 2; plan Performance

| Check | Status | Detail |
|---|---|---|
| P1 machine | PASS | amd-5900hs-laptop (AMD Ryzen 9 5900HS with Radeon Graphics) |
| P2 gpu | WARN | hybrid machine (NVIDIA GeForce RTX 3080 Laptop GPU, AMD Radeon(TM) Graphics): pass --expect-gpu and check the report's renderer line |
| P3 power | PASS | AC (BatteryStatus 2); plan Performance = registry |
| P4 load | PASS | foreign CPU load 4 % (limit 8 %, provisional); top: Antigravity IDE 17.9 % of a core, Antigravity IDE 11.7 % of a core, claude 3.9 % of a core |
| P6 thermal | PASS | NVIDIA P0 53 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001; CPU performance 122.2 % of base, CPU temperature unreadable (needs admin) |

### During the run

| Check | Status | Detail |
|---|---|---|
| P4 load (during) | PASS | foreign load during #1 0.5 % / during #2 0.9 % / during #3 1.5 % / during #4 0.6 % / during #5 2 % / during #6 1.7 % / during #7 1.9 % / during #8 1.4 % / during #9 0.1 % / during #10 1.4 % / during #11 2.1 % / during #12 6.8 % / during #13 2.3 % / during #14 1.5 % / end 2.2 % (limit 8 %) |

| Sample | UTC | Foreign load | Top foreign processes |
|---|---|---|---|
| during #1 | 2026-11-11T00:14:11Z | 0.5 % | ArmouryCrate.UserSessionHelper 1.6 % of a core, claude 1.6 % of a core, claude 0.8 % of a core |
| during #2 | 2026-11-11T00:16:14Z | 0.9 % | claude 1.6 % of a core, Antigravity IDE 1.6 % of a core, tail 0.8 % of a core |
| during #3 | 2026-11-11T00:18:17Z | 1.5 % | claude 6.2 % of a core, Antigravity IDE 2.3 % of a core, ArmouryCrate.UserSessionHelper 1.6 % of a core |
| during #4 | 2026-11-11T00:20:20Z | 0.6 % | Antigravity IDE 2.3 % of a core, claude 1.6 % of a core, claude 0.8 % of a core |
| during #5 | 2026-11-11T00:22:22Z | 2 % | Antigravity IDE 12.4 % of a core, Antigravity IDE 11.7 % of a core, claude 5.4 % of a core |
| during #6 | 2026-11-11T00:24:25Z | 1.7 % | Antigravity IDE 12.4 % of a core, Antigravity IDE 7 % of a core, ArmouryCrate.UserSessionHelper 2.3 % of a core |
| during #7 | 2026-11-11T00:26:28Z | 1.9 % | Antigravity IDE 16.3 % of a core, Antigravity IDE 6.2 % of a core, claude 1.6 % of a core |
| during #8 | 2026-11-11T00:28:31Z | 1.4 % | AUEPMaster 7.8 % of a core, CrossDeviceService 3.1 % of a core, StartMenuExperienceHost 1.6 % of a core |
| during #9 | 2026-11-11T00:30:33Z | 0.1 % | claude 0.8 % of a core, claude 0.8 % of a core, claude 0.8 % of a core |
| during #10 | 2026-11-11T00:32:36Z | 1.4 % | Antigravity IDE 10 % of a core, Antigravity IDE 9.3 % of a core, bash 1.5 % of a core |
| during #11 | 2026-11-11T00:34:39Z | 2.1 % | Antigravity IDE 10.1 % of a core, Antigravity IDE 7.8 % of a core, claude 2.3 % of a core |
| during #12 | 2026-11-11T00:36:42Z | 6.8 % | Antigravity IDE 26.3 % of a core, Antigravity IDE 22.4 % of a core, Antigravity IDE 20.9 % of a core |
| during #13 | 2026-11-11T00:38:45Z | 2.3 % | Antigravity IDE 17 % of a core, Antigravity IDE 7.7 % of a core, Antigravity IDE 3.1 % of a core |
| during #14 | 2026-11-11T00:40:48Z | 1.5 % | Antigravity IDE 13.2 % of a core, Antigravity IDE 5.4 % of a core, claude 1.6 % of a core |
| end | 2026-11-11T00:40:59Z | 2.2 % | Antigravity IDE 18.6 % of a core, Antigravity IDE 7.7 % of a core, claude 2.3 % of a core |

NVIDIA after the run: P0 56 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001

| Check | Status | Detail |
|---|---|---|
| P6 thermal (after run) | PASS | NVIDIA P0 56 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001 |
