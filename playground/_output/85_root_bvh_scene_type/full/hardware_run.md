# Measured run: VALID

- command: `cmd /c call C:\Users\Gica\Github_Clones\NOSP-\playground\85_root_bvh_scene_type\run_all.bat --from time`
- started 2026-11-10T23:03:42+00:00, ended 2026-11-10T23:32:15+00:00, 1714 s; command exit code 3
- mode: record-only; wrapper exit code 3

### Before the run
- collected: 2026-11-10T23:03:42+00:00
- CPU: AMD Ryzen 9 5900HS with Radeon Graphics (8 cores / 16 threads); RAM 31.4 GB
- OS: Microsoft Windows 11 Pro 10.0.26200
- GPUs: Meta Virtual Monitor (driver 11.1.45.729); NVIDIA GeForce RTX 3080 Laptop GPU (driver 32.0.16.1088); AMD Radeon(TM) Graphics (driver 31.0.21924.61)
- power: BatteryStatus 2; plan Performance

| Check | Status | Detail |
|---|---|---|
| P1 machine | PASS | amd-5900hs-laptop (AMD Ryzen 9 5900HS with Radeon Graphics) |
| P2 gpu | WARN | hybrid machine (NVIDIA GeForce RTX 3080 Laptop GPU, AMD Radeon(TM) Graphics): pass --expect-gpu and check the report's renderer line |
| P3 power | PASS | AC (BatteryStatus 2); plan Performance = registry |
| P4 load | PASS | foreign CPU load 2.7 % (limit 8 %, provisional); top: Antigravity IDE 11.6 % of a core, Antigravity IDE 5.4 % of a core, claude 4.6 % of a core |
| P6 thermal | PASS | NVIDIA P0 52 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001; CPU performance 122.7 % of base, CPU temperature unreadable (needs admin) |

### During the run

| Check | Status | Detail |
|---|---|---|
| P4 load (during) | PASS | foreign load during #1 0.2 % / during #2 0.4 % / during #3 3.3 % / during #4 0.6 % / during #5 0.1 % / during #6 1.3 % / during #7 0.8 % / during #8 0.6 % / during #9 0.2 % / during #10 1 % / during #11 1.1 % / during #12 3.5 % / during #13 0.6 % / end 1.8 % (limit 8 %) |

| Sample | UTC | Foreign load | Top foreign processes |
|---|---|---|---|
| during #1 | 2026-11-10T23:05:44Z | 0.2 % | agy 1.6 % of a core, SpotifyLauncher 0.8 % of a core, claude 0.8 % of a core |
| during #2 | 2026-11-10T23:07:47Z | 0.4 % | agy 1.5 % of a core, claude 0.8 % of a core, claude 0.8 % of a core |
| during #3 | 2026-11-10T23:09:50Z | 3.3 % | claude 14.8 % of a core, CrossDeviceService 4.7 % of a core, claude 3.9 % of a core |
| during #4 | 2026-11-10T23:11:53Z | 0.6 % | claude 3.1 % of a core, CrossDeviceService 2.3 % of a core, claude 0.8 % of a core |
| during #5 | 2026-11-10T23:13:55Z | 0.1 % | OVRServer_x64 0.8 % of a core, claude 0.8 % of a core, claude 0.8 % of a core |
| during #6 | 2026-11-10T23:15:58Z | 1.3 % | Antigravity IDE 3.9 % of a core, agy 3.1 % of a core, ArmouryCrate.UserSessionHelper 1.5 % of a core |
| during #7 | 2026-11-10T23:18:01Z | 0.8 % | claude 2.3 % of a core, CrossDeviceService 2.3 % of a core, explorer 1.5 % of a core |
| during #8 | 2026-11-10T23:20:04Z | 0.6 % | CrossDeviceService 1.6 % of a core, claude 1.6 % of a core, claude 0.8 % of a core |
| during #9 | 2026-11-10T23:22:07Z | 0.2 % | OVRServer_x64 1.5 % of a core, claude 1.5 % of a core, claude 0.8 % of a core |
| during #10 | 2026-11-10T23:24:09Z | 1 % | claude 2.3 % of a core, claude 2.3 % of a core, ArmouryCrate.UserSessionHelper 1.5 % of a core |
| during #11 | 2026-11-10T23:26:12Z | 1.1 % | claude 2.3 % of a core, ArmouryCrate.UserSessionHelper 1.5 % of a core, PhoneExperienceHost 1.5 % of a core |
| during #12 | 2026-11-10T23:28:15Z | 3.5 % | BackgroundDownload 34.9 % of a core, claude 4.7 % of a core, Antigravity IDE 3.9 % of a core |
| during #13 | 2026-11-10T23:30:18Z | 0.6 % | Antigravity IDE 1.6 % of a core, claude 0.8 % of a core, claude 0.8 % of a core |
| end | 2026-11-10T23:32:15Z | 1.8 % | Antigravity IDE 17.8 % of a core, Antigravity IDE 3.1 % of a core, Antigravity IDE 2.3 % of a core |

NVIDIA after the run: P0 53 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001

| Check | Status | Detail |
|---|---|---|
| P6 thermal (after run) | PASS | NVIDIA P0 53 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001 |
