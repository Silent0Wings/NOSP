# Measured run: INVALID: measured under foreign load

- command: `cmd /c call C:\Users\Gica\Github_Clones\NOSP-\playground\112_state_sort_order\run_all.bat --from timing`
- started 2026-11-15T11:15:00+00:00, ended 2026-11-15T11:39:51+00:00, 1492 s; command exit code 4
- mode: record-only; wrapper exit code 4

### Before the run
- collected: 2026-11-15T11:15:00+00:00
- CPU: AMD Ryzen 9 5900HS with Radeon Graphics (8 cores / 16 threads); RAM 31.4 GB
- OS: Microsoft Windows 11 Pro 10.0.26200
- GPUs: Meta Virtual Monitor (driver 11.1.45.729); NVIDIA GeForce RTX 3080 Laptop GPU (driver 32.0.16.1088); AMD Radeon(TM) Graphics (driver 31.0.21924.61)
- power: BatteryStatus 2; plan Performance

| Check | Status | Detail |
|---|---|---|
| P1 machine | PASS | amd-5900hs-laptop (AMD Ryzen 9 5900HS with Radeon Graphics) |
| P2 gpu | WARN | hybrid machine (NVIDIA GeForce RTX 3080 Laptop GPU, AMD Radeon(TM) Graphics): pass --expect-gpu and check the report's renderer line |
| P3 power | PASS | AC (BatteryStatus 2); plan Performance = registry |
| P4 load | PASS | foreign CPU load 0.3 % (limit 8 %, provisional); top: claude 1.5 % of a core, claude 1.5 % of a core, claude 1.5 % of a core |
| P6 thermal | PASS | NVIDIA P0 55 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001; CPU performance 113.6 % of base, CPU temperature unreadable (needs admin) |

### During the run

| Check | Status | Detail |
|---|---|---|
| P4 load (during) | FAIL | foreign load during #1 0.4 % / during #2 0.3 % / during #3 1 % / during #4 0.6 % / during #5 0.2 % / during #6 13.7 % / during #7 2.2 % / during #8 8.7 % / during #9 2.8 % / during #10 0.5 % / during #11 0.4 % / during #12 0.3 % / end 7.7 % (limit 8 %); worst at during #6: git 112.6 % of a core, claude 35.7 % of a core, claude 27.2 % of a core |

| Sample | UTC | Foreign load | Top foreign processes |
|---|---|---|---|
| during #1 | 2026-11-15T11:17:03Z | 0.4 % | claude 2.3 % of a core, ArmouryCrate.UserSessionHelper 1.5 % of a core, grep 0.8 % of a core |
| during #2 | 2026-11-15T11:19:06Z | 0.3 % | OVRServer_x64 0.8 % of a core, PowerToys.MouseWithoutBorders 0.8 % of a core, SpotifyLauncher 0.8 % of a core |
| during #3 | 2026-11-15T11:21:09Z | 1 % | syncthing 6.2 % of a core, claude 1.5 % of a core, ArmouryCrate.UserSessionHelper 1.5 % of a core |
| during #4 | 2026-11-15T11:23:12Z | 0.6 % | claude 2.3 % of a core, OVRServer_x64 1.5 % of a core, explorer 1.5 % of a core |
| during #5 | 2026-11-15T11:25:15Z | 0.2 % | MSPCManagerService 0.8 % of a core, nvcontainer 0.8 % of a core, claude 0.8 % of a core |
| during #6 | 2026-11-15T11:27:19Z | 13.7 % | git 112.6 % of a core, claude 35.7 % of a core, claude 27.2 % of a core |
| during #7 | 2026-11-15T11:29:22Z | 2.2 % | BackgroundDownload 31.6 % of a core, explorer 0.8 % of a core, SpotifyLauncher 0.8 % of a core |
| during #8 | 2026-11-15T11:31:25Z | 8.7 % | BackgroundDownload 53.3 % of a core, claude 44.1 % of a core, claude 19.3 % of a core |
| during #9 | 2026-11-15T11:33:28Z | 2.8 % | claude 12.4 % of a core, claude 10.8 % of a core, claude 10 % of a core |
| during #10 | 2026-11-15T11:35:31Z | 0.5 % | claude 4.7 % of a core, claude 0.8 % of a core, claude 0.8 % of a core |
| during #11 | 2026-11-15T11:37:34Z | 0.4 % | claude 1.6 % of a core, AcPowerNotification 1.6 % of a core, OneDrive.Sync.Service 0.8 % of a core |
| during #12 | 2026-11-15T11:39:37Z | 0.3 % | claude 0.8 % of a core, explorer 0.8 % of a core, OVRServer_x64 0.8 % of a core |
| end | 2026-11-15T11:39:51Z | 7.7 % | git 108.2 % of a core, ArmouryCrate.DenoiseAI 2.3 % of a core, claude 2.3 % of a core |

NVIDIA after the run: P0 66 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001

| Check | Status | Detail |
|---|---|---|
| P6 thermal (after run) | PASS | NVIDIA P0 66 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001 |
