# Measured run: VALID

- command: `cmd /c call C:\Users\Gica\Github_Clones\NOSP-\playground\86_wide_bvh_cpu\run_all.bat`
- started 2026-11-11T01:31:09+00:00, ended 2026-11-11T01:36:15+00:00, 306 s; command exit code 0
- mode: record-only; wrapper exit code 0

### Before the run
- collected: 2026-11-11T01:31:09+00:00
- CPU: AMD Ryzen 9 5900HS with Radeon Graphics (8 cores / 16 threads); RAM 31.4 GB
- OS: Microsoft Windows 11 Pro 10.0.26200
- GPUs: Meta Virtual Monitor (driver 11.1.45.729); NVIDIA GeForce RTX 3080 Laptop GPU (driver 32.0.16.1088); AMD Radeon(TM) Graphics (driver 31.0.21924.61); Microsoft Remote Display Adapter (driver 10.0.26100.9711)
- power: BatteryStatus 2; plan Performance

| Check | Status | Detail |
|---|---|---|
| P1 machine | PASS | amd-5900hs-laptop (AMD Ryzen 9 5900HS with Radeon Graphics) |
| P2 gpu | WARN | hybrid machine (NVIDIA GeForce RTX 3080 Laptop GPU, AMD Radeon(TM) Graphics): pass --expect-gpu and check the report's renderer line |
| P3 power | PASS | AC (BatteryStatus 2); plan Performance = registry |
| P4 load | PASS | foreign CPU load 0.6 % (limit 8 %, provisional); top: claude 3.9 % of a core, claude 3.1 % of a core, agy 1.5 % of a core |
| P6 thermal | PASS | NVIDIA P0 51 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001; CPU performance 124.5 % of base, CPU temperature unreadable (needs admin) |

### During the run

| Check | Status | Detail |
|---|---|---|
| P4 load (during) | PASS | foreign load during #1 0.8 % / during #2 0.3 % / end 0.9 % (limit 8 %) |

| Sample | UTC | Foreign load | Top foreign processes |
|---|---|---|---|
| during #1 | 2026-11-11T01:33:12Z | 0.8 % | claude 7 % of a core, claude 2.3 % of a core, claude 1.6 % of a core |
| during #2 | 2026-11-11T01:35:15Z | 0.3 % | ArmouryCrate.UserSessionHelper 1.5 % of a core, RuntimeBroker 0.8 % of a core, SpotifyLauncher 0.8 % of a core |
| end | 2026-11-11T01:36:15Z | 0.9 % | Antigravity IDE 11.6 % of a core, claude 0.8 % of a core, SpotifyLauncher 0.8 % of a core |

NVIDIA after the run: P0 53 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001

| Check | Status | Detail |
|---|---|---|
| P6 thermal (after run) | PASS | NVIDIA P0 53 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001 |
