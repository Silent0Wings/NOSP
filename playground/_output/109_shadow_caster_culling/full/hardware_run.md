# Measured run: VALID

- command: `cmd /c call C:\Users\Gica\Github_Clones\NOSP-\playground\109_shadow_caster_culling\run_all.bat`
- started 2026-11-15T06:37:52+00:00, ended 2026-11-15T07:02:22+00:00, 1470 s; command exit code 3
- mode: record-only; wrapper exit code 3

### Before the run
- collected: 2026-11-15T06:37:52+00:00
- CPU: AMD Ryzen 9 5900HS with Radeon Graphics (8 cores / 16 threads); RAM 31.4 GB
- OS: Microsoft Windows 11 Pro 10.0.26200
- GPUs: Meta Virtual Monitor (driver 11.1.45.729); NVIDIA GeForce RTX 3080 Laptop GPU (driver 32.0.16.1088); AMD Radeon(TM) Graphics (driver 31.0.21924.61)
- power: BatteryStatus 2; plan Performance

| Check | Status | Detail |
|---|---|---|
| P1 machine | PASS | amd-5900hs-laptop (AMD Ryzen 9 5900HS with Radeon Graphics) |
| P2 gpu | WARN | hybrid machine (NVIDIA GeForce RTX 3080 Laptop GPU, AMD Radeon(TM) Graphics): pass --expect-gpu and check the report's renderer line |
| P3 power | PASS | AC (BatteryStatus 2); plan Performance = registry |
| P4 load | PASS | foreign CPU load 1.2 % (limit 8 %, provisional); top: claude 7 % of a core, claude 6.2 % of a core, pwsh 0.8 % of a core |
| P6 thermal | PASS | NVIDIA P0 56 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001; CPU performance 108.6 % of base, CPU temperature unreadable (needs admin) |

### During the run

| Check | Status | Detail |
|---|---|---|
| P4 load (during) | PASS | foreign load during #1 1.3 % / during #2 3.9 % / during #3 4.2 % / during #4 7.5 % / during #5 4.7 % / during #6 5.4 % / during #7 1 % / during #8 0.7 % / during #9 1.4 % / during #10 1.1 % / during #11 1.2 % / end 1.2 % (limit 8 %) |

| Sample | UTC | Foreign load | Top foreign processes |
|---|---|---|---|
| during #1 | 2026-11-15T06:39:55Z | 1.3 % | claude 14 % of a core, claude 4.7 % of a core, ArmouryCrate.UserSessionHelper 1.6 % of a core |
| during #2 | 2026-11-15T06:41:59Z | 3.9 % | claude 29.3 % of a core, claude 12.3 % of a core, ArmouryCrate.DenoiseAI 3.1 % of a core |
| during #3 | 2026-11-15T06:44:02Z | 4.2 % | claude 32.5 % of a core, claude 17.8 % of a core, claude 2.3 % of a core |
| during #4 | 2026-11-15T06:46:06Z | 7.5 % | claude 61.8 % of a core, claude 18.5 % of a core, ArmouryCrate.UserSessionHelper 5.4 % of a core |
| during #5 | 2026-11-15T06:48:10Z | 4.7 % | claude 46.7 % of a core, claude 18.4 % of a core, syncthing 4.6 % of a core |
| during #6 | 2026-11-15T06:50:14Z | 5.4 % | claude 47 % of a core, claude 22.4 % of a core, RemoteDesktopCompanion 3.1 % of a core |
| during #7 | 2026-11-15T06:52:16Z | 1 % | claude 11.7 % of a core, claude 1.6 % of a core, explorer 0.8 % of a core |
| during #8 | 2026-11-15T06:54:19Z | 0.7 % | claude 7 % of a core, claude 2.3 % of a core, SpotifyLauncher 0.8 % of a core |
| during #9 | 2026-11-15T06:56:22Z | 1.4 % | claude 11.6 % of a core, claude 4.6 % of a core, claude 2.3 % of a core |
| during #10 | 2026-11-15T06:58:25Z | 1.1 % | claude 10.9 % of a core, claude 6.2 % of a core, explorer 0.8 % of a core |
| during #11 | 2026-11-15T07:00:28Z | 1.2 % | claude 7.8 % of a core, claude 3.9 % of a core, OVRServer_x64 1.6 % of a core |
| end | 2026-11-15T07:02:22Z | 1.2 % | claude 12.4 % of a core, claude 3.9 % of a core, explorer 0.8 % of a core |

NVIDIA after the run: P0 67 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001

| Check | Status | Detail |
|---|---|---|
| P6 thermal (after run) | PASS | NVIDIA P0 67 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001 |
