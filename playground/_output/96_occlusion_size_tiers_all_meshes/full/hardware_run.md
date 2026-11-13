# Measured run: VALID

- command: `cmd /c call C:\Users\Gica\Github_Clones\NOSP-\playground\96_occlusion_size_tiers_all_meshes\run_all.bat`
- started 2026-11-13T06:29:53+00:00, ended 2026-11-13T07:21:44+00:00, 3111 s; command exit code 0
- mode: record-only; wrapper exit code 0

### Before the run
- collected: 2026-11-13T06:29:53+00:00
- CPU: AMD Ryzen 9 5900HS with Radeon Graphics (8 cores / 16 threads); RAM 31.4 GB
- OS: Microsoft Windows 11 Pro 10.0.26200
- GPUs: Meta Virtual Monitor (driver 11.1.45.729); NVIDIA GeForce RTX 3080 Laptop GPU (driver 32.0.16.1088); AMD Radeon(TM) Graphics (driver 31.0.21924.61)
- power: BatteryStatus 2; plan Performance

| Check | Status | Detail |
|---|---|---|
| P1 machine | PASS | amd-5900hs-laptop (AMD Ryzen 9 5900HS with Radeon Graphics) |
| P2 gpu | WARN | hybrid machine (NVIDIA GeForce RTX 3080 Laptop GPU, AMD Radeon(TM) Graphics): pass --expect-gpu and check the report's renderer line |
| P3 power | PASS | AC (BatteryStatus 2); plan Performance = registry |
| P4 load | PASS | foreign CPU load 1.6 % (limit 8 %, provisional); top: Antigravity IDE 13.2 % of a core, Antigravity IDE 8.5 % of a core, sihost 0.8 % of a core |
| P6 thermal | PASS | NVIDIA P0 58 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001; CPU performance 124 % of base, CPU temperature unreadable (needs admin) |

### During the run

| Check | Status | Detail |
|---|---|---|
| P4 load (during) | PASS | foreign load during #1 3.6 % / during #2 1.9 % / during #3 1.2 % / during #4 1.7 % / during #5 1.1 % / during #6 2.4 % / during #7 1.5 % / during #8 1.4 % / during #9 1.1 % / during #10 1.2 % / during #11 2.4 % / during #12 1.4 % / during #13 1.5 % / during #14 1.7 % / during #15 1.4 % / during #16 1.2 % / during #17 1.4 % / during #18 1.6 % / during #19 0.9 % / during #20 1.1 % / during #21 1.4 % / during #22 1.4 % / during #23 1.5 % / during #24 1.4 % / during #25 1.5 % / end 2 % (limit 8 %) |

| Sample | UTC | Foreign load | Top foreign processes |
|---|---|---|---|
| during #1 | 2026-11-13T06:31:56Z | 3.6 % | Antigravity IDE 30.2 % of a core, Antigravity IDE 19.4 % of a core, Antigravity IDE 5.4 % of a core |
| during #2 | 2026-11-13T06:33:59Z | 1.9 % | Antigravity IDE 15.6 % of a core, Antigravity IDE 4.7 % of a core, claude 2.3 % of a core |
| during #3 | 2026-11-13T06:36:02Z | 1.2 % | Antigravity IDE 14.8 % of a core, Antigravity IDE 3.1 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core |
| during #4 | 2026-11-13T06:38:05Z | 1.7 % | Antigravity IDE 17.1 % of a core, Antigravity IDE 6.2 % of a core, SpotifyLauncher 0.8 % of a core |
| during #5 | 2026-11-13T06:40:07Z | 1.1 % | Antigravity IDE 10.1 % of a core, Antigravity IDE 3.1 % of a core, Antigravity IDE 1.6 % of a core |
| during #6 | 2026-11-13T06:42:10Z | 2.4 % | Antigravity IDE 13.2 % of a core, Antigravity IDE 11.6 % of a core, Antigravity IDE 3.1 % of a core |
| during #7 | 2026-11-13T06:44:13Z | 1.5 % | Antigravity IDE 16.3 % of a core, Antigravity IDE 2.3 % of a core, syncthing 1.6 % of a core |
| during #8 | 2026-11-13T06:46:16Z | 1.4 % | Antigravity IDE 14.8 % of a core, Antigravity IDE 4.7 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core |
| during #9 | 2026-11-13T06:48:19Z | 1.1 % | Antigravity IDE 12.4 % of a core, Antigravity IDE 5.4 % of a core |
| during #10 | 2026-11-13T06:50:22Z | 1.2 % | Antigravity IDE 11.6 % of a core, Antigravity IDE 6.2 % of a core, OVRServer_x64 0.8 % of a core |
| during #11 | 2026-11-13T06:52:25Z | 2.4 % | Antigravity IDE 15.5 % of a core, Antigravity IDE 13.1 % of a core, Antigravity IDE 4.6 % of a core |
| during #12 | 2026-11-13T06:54:28Z | 1.4 % | Antigravity IDE 14 % of a core, Antigravity IDE 6.2 % of a core, OVRServer_x64 0.8 % of a core |
| during #13 | 2026-11-13T06:56:31Z | 1.5 % | Antigravity IDE 11.6 % of a core, Antigravity IDE 7 % of a core, ArmouryCrate.UserSessionHelper 2.3 % of a core |
| during #14 | 2026-11-13T06:58:33Z | 1.7 % | Antigravity IDE 17.1 % of a core, Antigravity IDE 3.9 % of a core, OVRServer_x64 2.3 % of a core |
| during #15 | 2026-11-13T07:00:36Z | 1.4 % | Antigravity IDE 14 % of a core, Antigravity IDE 5.4 % of a core, SpotifyLauncher 0.8 % of a core |
| during #16 | 2026-11-13T07:02:39Z | 1.2 % | Antigravity IDE 12.4 % of a core, Antigravity IDE 6.2 % of a core |
| during #17 | 2026-11-13T07:04:42Z | 1.4 % | Antigravity IDE 13.9 % of a core, Antigravity IDE 3.9 % of a core, OVRServer_x64 1.5 % of a core |
| during #18 | 2026-11-13T07:06:45Z | 1.6 % | Antigravity IDE 14.8 % of a core, Antigravity IDE 6.2 % of a core, ArmouryCrate.UserSessionHelper 1.6 % of a core |
| during #19 | 2026-11-13T07:08:48Z | 0.9 % | Antigravity IDE 8.5 % of a core, Antigravity IDE 5.4 % of a core, claude 0.8 % of a core |
| during #20 | 2026-11-13T07:10:51Z | 1.1 % | Antigravity IDE 9.3 % of a core, Antigravity IDE 4.7 % of a core, explorer 0.8 % of a core |
| during #21 | 2026-11-13T07:12:54Z | 1.4 % | Antigravity IDE 12.5 % of a core, Antigravity IDE 5.4 % of a core, grep 0.8 % of a core |
| during #22 | 2026-11-13T07:14:57Z | 1.4 % | Antigravity IDE 13.2 % of a core, Antigravity IDE 4.7 % of a core, ArmouryCrate.UserSessionHelper 1.6 % of a core |
| during #23 | 2026-11-13T07:17:00Z | 1.5 % | Antigravity IDE 13.9 % of a core, Antigravity IDE 5.4 % of a core, Antigravity IDE 1.5 % of a core |
| during #24 | 2026-11-13T07:19:03Z | 1.4 % | Antigravity IDE 8.5 % of a core, Antigravity IDE 7.7 % of a core, grep 1.5 % of a core |
| during #25 | 2026-11-13T07:21:05Z | 1.5 % | Antigravity IDE 14.8 % of a core, Antigravity IDE 4.7 % of a core, RuntimeBroker 0.8 % of a core |
| end | 2026-11-13T07:21:44Z | 2 % | Antigravity IDE 14.7 % of a core, Antigravity IDE 8.5 % of a core, Antigravity IDE 5.4 % of a core |

NVIDIA after the run: P0 72 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001

| Check | Status | Detail |
|---|---|---|
| P6 thermal (after run) | PASS | NVIDIA P0 72 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001 |
