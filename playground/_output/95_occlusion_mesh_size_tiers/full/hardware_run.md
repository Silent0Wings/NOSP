# Measured run: VALID

- command: `cmd /c call C:\Users\Gica\Github_Clones\NOSP-\playground\95_occlusion_mesh_size_tiers\run_all.bat --from closure`
- started 2026-11-13T03:58:35+00:00, ended 2026-11-13T04:28:13+00:00, 1777 s; command exit code 3
- mode: record-only; wrapper exit code 3

### Before the run
- collected: 2026-11-13T03:58:35+00:00
- CPU: AMD Ryzen 9 5900HS with Radeon Graphics (8 cores / 16 threads); RAM 31.4 GB
- OS: Microsoft Windows 11 Pro 10.0.26200
- GPUs: Meta Virtual Monitor (driver 11.1.45.729); NVIDIA GeForce RTX 3080 Laptop GPU (driver 32.0.16.1088); AMD Radeon(TM) Graphics (driver 31.0.21924.61)
- power: BatteryStatus 2; plan Performance

| Check | Status | Detail |
|---|---|---|
| P1 machine | PASS | amd-5900hs-laptop (AMD Ryzen 9 5900HS with Radeon Graphics) |
| P2 gpu | WARN | hybrid machine (NVIDIA GeForce RTX 3080 Laptop GPU, AMD Radeon(TM) Graphics): pass --expect-gpu and check the report's renderer line |
| P3 power | PASS | AC (BatteryStatus 2); plan Performance = registry |
| P4 load | PASS | foreign CPU load 1 % (limit 8 %, provisional); top: Antigravity IDE 7.8 % of a core, Antigravity IDE 3.9 % of a core, grep 0.8 % of a core |
| P6 thermal | PASS | NVIDIA P0 57 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001; CPU performance 123 % of base, CPU temperature unreadable (needs admin) |

### During the run

| Check | Status | Detail |
|---|---|---|
| P4 load (during) | PASS | foreign load during #1 2.2 % / during #2 2.9 % / during #3 1.7 % / during #4 2.9 % / during #5 2.2 % / during #6 2.3 % / during #7 2.5 % / during #8 2.8 % / during #9 1.8 % / during #10 3.3 % / during #11 2.3 % / during #12 2.9 % / during #13 2.8 % / during #14 3.3 % / end 1.9 % (limit 8 %) |

| Sample | UTC | Foreign load | Top foreign processes |
|---|---|---|---|
| during #1 | 2026-11-13T04:00:40Z | 2.2 % | Antigravity IDE 23.1 % of a core, Antigravity IDE 7.7 % of a core, OVRServer_x64 0.8 % of a core |
| during #2 | 2026-11-13T04:02:43Z | 2.9 % | Antigravity IDE 24.7 % of a core, Antigravity IDE 8.5 % of a core, syncthing 3.9 % of a core |
| during #3 | 2026-11-13T04:04:46Z | 1.7 % | Antigravity IDE 16.2 % of a core, Antigravity IDE 9.3 % of a core, claude 0.8 % of a core |
| during #4 | 2026-11-13T04:06:50Z | 2.9 % | Antigravity IDE 24.8 % of a core, Antigravity IDE 10.9 % of a core, ArmouryCrate.UserSessionHelper 2.3 % of a core |
| during #5 | 2026-11-13T04:08:53Z | 2.2 % | Antigravity IDE 20.9 % of a core, Antigravity IDE 7 % of a core, Antigravity IDE 1.5 % of a core |
| during #6 | 2026-11-13T04:10:55Z | 2.3 % | Antigravity IDE 23.3 % of a core, Antigravity IDE 8.6 % of a core, OVRServer_x64 1.6 % of a core |
| during #7 | 2026-11-13T04:12:59Z | 2.5 % | Antigravity IDE 27.1 % of a core, Antigravity IDE 7.8 % of a core, RemoteDesktopCompanion 1.6 % of a core |
| during #8 | 2026-11-13T04:15:01Z | 2.8 % | Antigravity IDE 20.1 % of a core, Antigravity IDE 7 % of a core, claude 2.3 % of a core |
| during #9 | 2026-11-13T04:17:04Z | 1.8 % | Antigravity IDE 19.4 % of a core, Antigravity IDE 8.5 % of a core, OVRServer_x64 0.8 % of a core |
| during #10 | 2026-11-13T04:19:07Z | 3.3 % | Antigravity IDE 27.9 % of a core, Antigravity IDE 8.5 % of a core, Antigravity IDE 3.9 % of a core |
| during #11 | 2026-11-13T04:21:10Z | 2.3 % | Antigravity IDE 20.1 % of a core, Antigravity IDE 5.4 % of a core, ArmouryCrate.DenoiseAI 3.1 % of a core |
| during #12 | 2026-11-13T04:23:13Z | 2.9 % | Antigravity IDE 23.3 % of a core, Antigravity IDE 7.8 % of a core, ArmouryCrate.UserSessionHelper 2.3 % of a core |
| during #13 | 2026-11-13T04:25:19Z | 2.8 % | Antigravity IDE 24.8 % of a core, Antigravity IDE 10.1 % of a core, sihost 3.1 % of a core |
| during #14 | 2026-11-13T04:27:23Z | 3.3 % | Antigravity IDE 32.4 % of a core, Antigravity IDE 11.6 % of a core, RemoteDesktopCompanion 1.5 % of a core |
| end | 2026-11-13T04:28:12Z | 1.9 % | Antigravity IDE 19.4 % of a core, MSPCManagerCore 4.7 % of a core, Antigravity IDE 4.7 % of a core |

NVIDIA after the run: P0 58 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001

| Check | Status | Detail |
|---|---|---|
| P6 thermal (after run) | PASS | NVIDIA P0 58 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001 |
