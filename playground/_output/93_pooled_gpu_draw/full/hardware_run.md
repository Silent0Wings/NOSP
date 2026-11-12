# Measured run: VALID

- command: `cmd /c call C:\Users\Gica\Github_Clones\NOSP-\playground\93_pooled_gpu_draw\run_all.bat`
- started 2026-11-12T15:50:27+00:00, ended 2026-11-12T16:16:17+00:00, 1550 s; command exit code 0
- mode: record-only; wrapper exit code 0

### Before the run
- collected: 2026-11-12T15:50:27+00:00
- CPU: AMD Ryzen 9 5900HS with Radeon Graphics (8 cores / 16 threads); RAM 31.4 GB
- OS: Microsoft Windows 11 Pro 10.0.26200
- GPUs: Meta Virtual Monitor (driver 11.1.45.729); NVIDIA GeForce RTX 3080 Laptop GPU (driver 32.0.16.1088); AMD Radeon(TM) Graphics (driver 31.0.21924.61)
- power: BatteryStatus 2; plan Performance

| Check | Status | Detail |
|---|---|---|
| P1 machine | PASS | amd-5900hs-laptop (AMD Ryzen 9 5900HS with Radeon Graphics) |
| P2 gpu | WARN | hybrid machine (NVIDIA GeForce RTX 3080 Laptop GPU, AMD Radeon(TM) Graphics): pass --expect-gpu and check the report's renderer line |
| P3 power | PASS | AC (BatteryStatus 2); plan Performance = registry |
| P4 load | PASS | foreign CPU load 5.7 % (limit 8 %, provisional); top: OneDrive.Sync.Service 31.8 % of a core, Antigravity IDE 18.6 % of a core, Antigravity IDE 18.6 % of a core |
| P6 thermal | PASS | NVIDIA P8 55 C 210 MHz of 2100 MHz, reasons 0x0000000000000001; CPU performance 124.5 % of base, CPU temperature unreadable (needs admin) |

### During the run

| Check | Status | Detail |
|---|---|---|
| P4 load (during) | PASS | foreign load during #1 2.2 % / during #2 1.6 % / during #3 1.4 % / during #4 2.7 % / during #5 1.3 % / during #6 1.8 % / during #7 1.4 % / during #8 1.5 % / during #9 1.6 % / during #10 1.2 % / during #11 1.9 % / during #12 1.1 % / end 3.1 % (limit 8 %) |

| Sample | UTC | Foreign load | Top foreign processes |
|---|---|---|---|
| during #1 | 2026-11-12T15:52:29Z | 2.2 % | Antigravity IDE 14.7 % of a core, Antigravity IDE 11.6 % of a core, Antigravity IDE 4.7 % of a core |
| during #2 | 2026-11-12T15:54:32Z | 1.6 % | Antigravity IDE 17 % of a core, Antigravity IDE 3.9 % of a core, OneDrive.Sync.Service 1.5 % of a core |
| during #3 | 2026-11-12T15:56:35Z | 1.4 % | Antigravity IDE 13.1 % of a core, Antigravity IDE 6.2 % of a core, OVRServer_x64 1.5 % of a core |
| during #4 | 2026-11-12T15:58:38Z | 2.7 % | Antigravity IDE 19.4 % of a core, Antigravity IDE 7.7 % of a core, ArmouryCrate.UserSessionHelper 2.3 % of a core |
| during #5 | 2026-11-12T16:00:41Z | 1.3 % | Antigravity IDE 13.2 % of a core, Antigravity IDE 3.9 % of a core, claude 1.5 % of a core |
| during #6 | 2026-11-12T16:02:44Z | 1.8 % | Antigravity IDE 17 % of a core, Antigravity IDE 8.5 % of a core, syncthing 1.5 % of a core |
| during #7 | 2026-11-12T16:04:47Z | 1.4 % | Antigravity IDE 13.9 % of a core, Antigravity IDE 6.2 % of a core, grep 0.8 % of a core |
| during #8 | 2026-11-12T16:06:50Z | 1.5 % | Antigravity IDE 15.6 % of a core, Antigravity IDE 4.7 % of a core, claude 1.6 % of a core |
| during #9 | 2026-11-12T16:08:53Z | 1.6 % | Antigravity IDE 13.9 % of a core, Antigravity IDE 4.6 % of a core, OVRServer_x64 2.3 % of a core |
| during #10 | 2026-11-12T16:10:56Z | 1.2 % | Antigravity IDE 14 % of a core, Antigravity IDE 3.9 % of a core, OVRServer_x64 0.8 % of a core |
| during #11 | 2026-11-12T16:12:59Z | 1.9 % | Antigravity IDE 14 % of a core, claude 6.2 % of a core, Antigravity IDE 4.7 % of a core |
| during #12 | 2026-11-12T16:15:02Z | 1.1 % | Antigravity IDE 13.2 % of a core, Antigravity IDE 3.1 % of a core, claude 0.8 % of a core |
| end | 2026-11-12T16:16:17Z | 3.1 % | Antigravity IDE 14.7 % of a core, Antigravity IDE 11.6 % of a core, Antigravity IDE 7.7 % of a core |

NVIDIA after the run: P8 71 C 210 MHz of 2100 MHz, reasons 0x0000000000000001

| Check | Status | Detail |
|---|---|---|
| P6 thermal (after run) | PASS | NVIDIA P8 71 C 210 MHz of 2100 MHz, reasons 0x0000000000000001 |
