# Measured run: INVALID: measured under foreign load

- command: `cmd /c call C:\Users\Gica\Github_Clones\NOSP-\playground\102_occlusion_node_lod\run_all.bat --from draw`
- started 2026-11-14T09:58:03+00:00, ended 2026-11-14T10:28:56+00:00, 1854 s; command exit code 4
- mode: record-only; wrapper exit code 4

### Before the run
- collected: 2026-11-14T09:58:03+00:00
- CPU: AMD Ryzen 9 5900HS with Radeon Graphics (8 cores / 16 threads); RAM 31.4 GB
- OS: Microsoft Windows 11 Pro 10.0.26200
- GPUs: Meta Virtual Monitor (driver 11.1.45.729); NVIDIA GeForce RTX 3080 Laptop GPU (driver 32.0.16.1088); AMD Radeon(TM) Graphics (driver 31.0.21924.61)
- power: BatteryStatus 2; plan Performance

| Check | Status | Detail |
|---|---|---|
| P1 machine | PASS | amd-5900hs-laptop (AMD Ryzen 9 5900HS with Radeon Graphics) |
| P2 gpu | WARN | hybrid machine (NVIDIA GeForce RTX 3080 Laptop GPU, AMD Radeon(TM) Graphics): pass --expect-gpu and check the report's renderer line |
| P3 power | PASS | AC (BatteryStatus 2); plan Performance = registry |
| P4 load | PASS | foreign CPU load 1 % (limit 8 %, provisional); top: ArmouryCrate.UserSessionHelper 2.3 % of a core, asus_framework 1.6 % of a core, ArmouryCrate.DenoiseAI 1.6 % of a core |
| P6 thermal | PASS | NVIDIA P0 54 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001; CPU performance 113.4 % of base, CPU temperature unreadable (needs admin) |

### During the run

| Check | Status | Detail |
|---|---|---|
| P4 load (during) | FAIL | foreign load during #1 0.1 % / during #2 0.1 % / during #3 0.4 % / during #4 7.7 % / during #5 0 % / during #6 0.8 % / during #7 0.3 % / during #8 0.1 % / during #9 7.5 % / during #10 8.5 % / during #11 4.7 % / during #12 3.7 % / during #13 8.7 % / during #14 2.6 % / during #15 5.8 % / end 8.8 % (limit 8 %); worst at end: git 109.1 % of a core, claude 14.7 % of a core, claude 9.3 % of a core |

| Sample | UTC | Foreign load | Top foreign processes |
|---|---|---|---|
| during #1 | 2026-11-14T10:00:05Z | 0.1 % | claude 1.6 % of a core |
| during #2 | 2026-11-14T10:02:08Z | 0.1 % | tail 0.8 % of a core, SearchHost 0.8 % of a core |
| during #3 | 2026-11-14T10:04:11Z | 0.4 % | OVRServer_x64 1.6 % of a core, bash 1.6 % of a core, ArmouryCrate.UserSessionHelper 1.6 % of a core |
| during #4 | 2026-11-14T10:06:14Z | 7.7 % | git 112.3 % of a core, claude 6.2 % of a core, claude 3.1 % of a core |
| during #5 | 2026-11-14T10:08:17Z | 0 % | bash 0.8 % of a core |
| during #6 | 2026-11-14T10:10:20Z | 0.8 % | AUEPMaster 2.3 % of a core, AcPowerNotification 2.3 % of a core, bash 1.6 % of a core |
| during #7 | 2026-11-14T10:12:22Z | 0.3 % | RemoteDesktopCompanion 3.1 % of a core, claude 1.6 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core |
| during #8 | 2026-11-14T10:14:25Z | 0.1 % | RemoteDesktopCompanion 0.8 % of a core, claude 0.8 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core |
| during #9 | 2026-11-14T10:16:28Z | 7.5 % | git 108.9 % of a core, claude 3.9 % of a core, claude 2.3 % of a core |
| during #10 | 2026-11-14T10:18:31Z | 8.5 % | git 110.9 % of a core, claude 11.6 % of a core, claude 7 % of a core |
| during #11 | 2026-11-14T10:20:34Z | 4.7 % | claude 61.2 % of a core, claude 14 % of a core, claude 0.8 % of a core |
| during #12 | 2026-11-14T10:22:37Z | 3.7 % | claude 20.2 % of a core, claude 10.1 % of a core, claude 10.1 % of a core |
| during #13 | 2026-11-14T10:24:40Z | 8.7 % | git 111.1 % of a core, claude 11.7 % of a core, claude 11.7 % of a core |
| during #14 | 2026-11-14T10:26:42Z | 2.6 % | claude 12.4 % of a core, claude 10.8 % of a core, syncthing 6.2 % of a core |
| during #15 | 2026-11-14T10:28:45Z | 5.8 % | claude 37.2 % of a core, claude 20.2 % of a core, claude 4.7 % of a core |
| end | 2026-11-14T10:28:56Z | 8.8 % | git 109.1 % of a core, claude 14.7 % of a core, claude 9.3 % of a core |

NVIDIA after the run: P0 72 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001

| Check | Status | Detail |
|---|---|---|
| P6 thermal (after run) | PASS | NVIDIA P0 72 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001 |
