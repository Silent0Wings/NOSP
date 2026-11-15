# Measured run: VALID

- command: `cmd /c call C:\Users\Gica\Github_Clones\NOSP-\playground\118_refit_or_rebuild\run_all.bat --from timing`
- started 2026-11-15T21:09:43+00:00, ended 2026-11-15T22:06:48+00:00, 3425 s; command exit code 3
- mode: record-only; wrapper exit code 3

### Before the run
- collected: 2026-11-15T21:09:43+00:00
- CPU: AMD Ryzen 9 5900HS with Radeon Graphics (8 cores / 16 threads); RAM 31.4 GB
- OS: Microsoft Windows 11 Pro 10.0.26200
- GPUs: Meta Virtual Monitor (driver 11.1.45.729); NVIDIA GeForce RTX 3080 Laptop GPU (driver 32.0.16.1088); AMD Radeon(TM) Graphics (driver 31.0.21924.61)
- power: BatteryStatus 2; plan Performance

| Check | Status | Detail |
|---|---|---|
| P1 machine | PASS | amd-5900hs-laptop (AMD Ryzen 9 5900HS with Radeon Graphics) |
| P2 gpu | WARN | hybrid machine (NVIDIA GeForce RTX 3080 Laptop GPU, AMD Radeon(TM) Graphics): pass --expect-gpu and check the report's renderer line |
| P3 power | PASS | AC (BatteryStatus 2); plan Performance = registry |
| P4 load | PASS | foreign CPU load 0.9 % (limit 8 %, provisional); top: claude 6.2 % of a core, claude 5.4 % of a core, ArmouryCrate.UserSessionHelper 1.5 % of a core |
| P6 thermal | PASS | NVIDIA P0 56 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001; CPU performance 125 % of base, CPU temperature unreadable (needs admin) |

### During the run

| Check | Status | Detail |
|---|---|---|
| P4 load (during) | PASS | foreign load during #1 1.2 % / during #2 1.5 % / during #3 1.3 % / during #4 1.8 % / during #5 1.1 % / during #6 1.2 % / during #7 1 % / during #8 0.7 % / during #9 1.1 % / during #10 1.2 % / during #11 1.1 % / during #12 0.9 % / during #13 1 % / during #14 1.7 % / during #15 1.4 % / during #16 1.6 % / during #17 1.3 % / during #18 0.9 % / during #19 1.9 % / during #20 1.3 % / during #21 1.2 % / during #22 1.3 % / during #23 0.9 % / during #24 1.5 % / during #25 1.1 % / during #26 1 % / during #27 1.2 % / end 1.5 % (limit 8 %) |

| Sample | UTC | Foreign load | Top foreign processes |
|---|---|---|---|
| during #1 | 2026-11-15T21:11:45Z | 1.2 % | claude 11.6 % of a core, claude 6.2 % of a core, RemoteDesktopCompanion 0.8 % of a core |
| during #2 | 2026-11-15T21:13:48Z | 1.5 % | claude 14.7 % of a core, claude 2.3 % of a core, grep 1.6 % of a core |
| during #3 | 2026-11-15T21:15:51Z | 1.3 % | claude 14.7 % of a core, claude 3.9 % of a core, RemoteDesktopCompanion 0.8 % of a core |
| during #4 | 2026-11-15T21:17:54Z | 1.8 % | claude 14.8 % of a core, claude 4.7 % of a core, ArmouryCrate.UserSessionHelper 1.6 % of a core |
| during #5 | 2026-11-15T21:19:56Z | 1.1 % | claude 13.2 % of a core, claude 3.1 % of a core, ArmouryCrate.DenoiseAI 1.6 % of a core |
| during #6 | 2026-11-15T21:21:59Z | 1.2 % | claude 9.3 % of a core, claude 3.1 % of a core, RemoteDesktopCompanion 1.6 % of a core |
| during #7 | 2026-11-15T21:24:02Z | 1 % | claude 6.2 % of a core, claude 5.4 % of a core, claude 2.3 % of a core |
| during #8 | 2026-11-15T21:26:05Z | 0.7 % | claude 6.2 % of a core, claude 4.7 % of a core, SpotifyLauncher 0.8 % of a core |
| during #9 | 2026-11-15T21:28:07Z | 1.1 % | claude 10.8 % of a core, claude 2.3 % of a core, PhoneExperienceHost 0.8 % of a core |
| during #10 | 2026-11-15T21:30:10Z | 1.2 % | claude 8.5 % of a core, syncthing 3.1 % of a core, claude 3.1 % of a core |
| during #11 | 2026-11-15T21:32:13Z | 1.1 % | claude 8.5 % of a core, MSPCManagerCore 4.6 % of a core, claude 3.1 % of a core |
| during #12 | 2026-11-15T21:34:16Z | 0.9 % | claude 10.9 % of a core, claude 1.6 % of a core, SpotifyLauncher 0.8 % of a core |
| during #13 | 2026-11-15T21:36:19Z | 1 % | claude 10.1 % of a core, claude 3.9 % of a core, tail 0.8 % of a core |
| during #14 | 2026-11-15T21:38:21Z | 1.7 % | claude 13.2 % of a core, claude 3.9 % of a core, grep 0.8 % of a core |
| during #15 | 2026-11-15T21:40:24Z | 1.4 % | claude 17.9 % of a core, claude 3.9 % of a core, claude 0.8 % of a core |
| during #16 | 2026-11-15T21:42:27Z | 1.6 % | claude 11.6 % of a core, claude 3.9 % of a core, claude 3.1 % of a core |
| during #17 | 2026-11-15T21:44:30Z | 1.3 % | claude 12.4 % of a core, claude 4.7 % of a core, tail 0.8 % of a core |
| during #18 | 2026-11-15T21:46:32Z | 0.9 % | claude 10.1 % of a core, claude 3.1 % of a core, SpotifyLauncher 0.8 % of a core |
| during #19 | 2026-11-15T21:48:35Z | 1.9 % | claude 10.9 % of a core, claude 5.4 % of a core, claude 3.9 % of a core |
| during #20 | 2026-11-15T21:50:38Z | 1.3 % | claude 8.5 % of a core, claude 4.6 % of a core, OVRServer_x64 1.5 % of a core |
| during #21 | 2026-11-15T21:52:41Z | 1.2 % | claude 13.2 % of a core, claude 3.9 % of a core, claude 0.8 % of a core |
| during #22 | 2026-11-15T21:54:44Z | 1.3 % | claude 13.2 % of a core, claude 2.3 % of a core, asus_framework 1.6 % of a core |
| during #23 | 2026-11-15T21:56:46Z | 0.9 % | claude 7.7 % of a core, syncthing 2.3 % of a core, RemoteDesktopCompanion 1.5 % of a core |
| during #24 | 2026-11-15T21:58:49Z | 1.5 % | claude 10.8 % of a core, claude 3.9 % of a core, bash 3.9 % of a core |
| during #25 | 2026-11-15T22:00:52Z | 1.1 % | claude 7.8 % of a core, claude 3.1 % of a core, AcPowerNotification 2.3 % of a core |
| during #26 | 2026-11-15T22:02:55Z | 1 % | claude 7.8 % of a core, claude 3.9 % of a core, PowerToys.MouseWithoutBorders 1.6 % of a core |
| during #27 | 2026-11-15T22:04:57Z | 1.2 % | claude 8.5 % of a core, claude 5.4 % of a core, grep 0.8 % of a core |
| end | 2026-11-15T22:06:47Z | 1.5 % | claude 14.8 % of a core, claude 3.9 % of a core, claude 2.3 % of a core |

NVIDIA after the run: P0 56 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001

| Check | Status | Detail |
|---|---|---|
| P6 thermal (after run) | PASS | NVIDIA P0 56 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001 |
