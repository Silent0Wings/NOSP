# Measured run: VALID

- command: `cmd /c call C:\Users\Gica\Github_Clones\NOSP-\playground\104_occlusion_draw_order\run_all.bat --from draw`
- started 2026-11-14T14:44:10+00:00, ended 2026-11-14T15:47:59+00:00, 3829 s; command exit code 4
- mode: record-only; wrapper exit code 4

### Before the run
- collected: 2026-11-14T14:44:10+00:00
- CPU: AMD Ryzen 9 5900HS with Radeon Graphics (8 cores / 16 threads); RAM 31.4 GB
- OS: Microsoft Windows 11 Pro 10.0.26200
- GPUs: Meta Virtual Monitor (driver 11.1.45.729); NVIDIA GeForce RTX 3080 Laptop GPU (driver 32.0.16.1088); AMD Radeon(TM) Graphics (driver 31.0.21924.61)
- power: BatteryStatus 2; plan Performance

| Check | Status | Detail |
|---|---|---|
| P1 machine | PASS | amd-5900hs-laptop (AMD Ryzen 9 5900HS with Radeon Graphics) |
| P2 gpu | WARN | hybrid machine (NVIDIA GeForce RTX 3080 Laptop GPU, AMD Radeon(TM) Graphics): pass --expect-gpu and check the report's renderer line |
| P3 power | PASS | AC (BatteryStatus 2); plan Performance = registry |
| P4 load | PASS | foreign CPU load 1.5 % (limit 8 %, provisional); top: AcPowerNotification 3.9 % of a core, ArmouryCrate.UserSessionHelper 3.1 % of a core, grep 2.3 % of a core |
| P6 thermal | PASS | NVIDIA P0 53 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001; CPU performance 117.8 % of base, CPU temperature unreadable (needs admin) |

### During the run

| Check | Status | Detail |
|---|---|---|
| P4 load (during) | PASS | foreign load during #1 0.2 % / during #2 0.1 % / during #3 0.3 % / during #4 0.1 % / during #5 0.5 % / during #6 0.3 % / during #7 0.3 % / during #8 0.5 % / during #9 0.2 % / during #10 0.4 % / during #11 0.5 % / during #12 0.5 % / during #13 0.7 % / during #14 0.3 % / during #15 0.1 % / during #16 0.1 % / during #17 0.1 % / during #18 0.2 % / during #19 0.3 % / during #20 0.2 % / during #21 0.2 % / during #22 0.2 % / during #23 0 % / during #24 0.1 % / during #25 0.3 % / during #26 0.1 % / during #27 0.1 % / during #28 0.5 % / during #29 0.4 % / during #30 0.7 % / during #31 0.3 % / end 7 % (limit 8 %) |

| Sample | UTC | Foreign load | Top foreign processes |
|---|---|---|---|
| during #1 | 2026-11-14T14:46:13Z | 0.2 % | claude 2.3 % of a core, OVRServer_x64 1.6 % of a core |
| during #2 | 2026-11-14T14:48:16Z | 0.1 % | nvcontainer 0.8 % of a core, claude 0.8 % of a core |
| during #3 | 2026-11-14T14:50:19Z | 0.3 % | ArmouryCrate.UserSessionHelper 2.3 % of a core, MSPCManagerService 1.5 % of a core, SearchHost 0.8 % of a core |
| during #4 | 2026-11-14T14:52:21Z | 0.1 % | OVRServer_x64 0.8 % of a core, claude 0.8 % of a core |
| during #5 | 2026-11-14T14:54:24Z | 0.5 % | bash 3.1 % of a core, RemoteDesktopCompanion 2.3 % of a core, taskhostw 0.8 % of a core |
| during #6 | 2026-11-14T14:56:27Z | 0.3 % | bash 2.3 % of a core, tail 0.8 % of a core, explorer 0.8 % of a core |
| during #7 | 2026-11-14T14:58:30Z | 0.3 % | ArmouryCrate.DenoiseAI 1.6 % of a core, AcPowerNotification 1.6 % of a core, OVRServer_x64 0.8 % of a core |
| during #8 | 2026-11-14T15:00:33Z | 0.5 % | claude 2.3 % of a core, AcPowerNotification 2.3 % of a core, claude 0.8 % of a core |
| during #9 | 2026-11-14T15:02:35Z | 0.2 % | claude 1.6 % of a core, tail 0.8 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core |
| during #10 | 2026-11-14T15:04:38Z | 0.4 % | grep 0.8 % of a core, grep 0.8 % of a core, PowerToys.ColorPickerUI 0.8 % of a core |
| during #11 | 2026-11-14T15:06:41Z | 0.5 % | syncthing 2.3 % of a core, OVRServer_x64 1.6 % of a core, SpotifyLauncher 0.8 % of a core |
| during #12 | 2026-11-14T15:08:44Z | 0.5 % | OVRServer_x64 1.6 % of a core, RemoteDesktopCompanion 1.6 % of a core, tail 0.8 % of a core |
| during #13 | 2026-11-14T15:10:47Z | 0.7 % | bash 1.5 % of a core, OneDrive.Sync.Service 1.5 % of a core, claude 1.5 % of a core |
| during #14 | 2026-11-14T15:12:50Z | 0.3 % | grep 0.8 % of a core, grep 0.8 % of a core, PowerToys.PowerLauncher 0.8 % of a core |
| during #15 | 2026-11-14T15:14:52Z | 0.1 % | OVRServer_x64 0.8 % of a core, claude 0.8 % of a core |
| during #16 | 2026-11-14T15:16:55Z | 0.1 % | tail 0.8 % of a core, claude 0.8 % of a core |
| during #17 | 2026-11-14T15:18:58Z | 0.1 % | grep 0.8 % of a core, grep 0.8 % of a core, claude 0.8 % of a core |
| during #18 | 2026-11-14T15:21:01Z | 0.2 % | ArmouryCrate.DenoiseAI 1.6 % of a core, AcPowerNotification 1.6 % of a core, claude 0.8 % of a core |
| during #19 | 2026-11-14T15:23:04Z | 0.3 % | grep 0.8 % of a core, grep 0.8 % of a core, syncthing 0.8 % of a core |
| during #20 | 2026-11-14T15:25:07Z | 0.2 % | OVRServer_x64 2.3 % of a core, claude 1.6 % of a core |
| during #21 | 2026-11-14T15:27:09Z | 0.2 % | ArmouryCrate.DenoiseAI 1.5 % of a core, SpotifyLauncher 0.8 % of a core, AMDRSSrcExt 0.8 % of a core |
| during #22 | 2026-11-14T15:29:12Z | 0.2 % | syncthing 1.6 % of a core, claude 0.8 % of a core, OVRServer_x64 0.8 % of a core |
| during #23 | 2026-11-14T15:31:15Z | 0 % | claude 0.8 % of a core |
| during #24 | 2026-11-14T15:33:18Z | 0.1 % | AcPowerNotification 1.5 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core |
| during #25 | 2026-11-14T15:35:21Z | 0.3 % | AcPowerNotification 1.5 % of a core, RuntimeBroker 0.8 % of a core, syncthing 0.8 % of a core |
| during #26 | 2026-11-14T15:37:24Z | 0.1 % | tail 0.8 % of a core, claude 0.8 % of a core, AcPowerNotification 0.8 % of a core |
| during #27 | 2026-11-14T15:39:27Z | 0.1 % | RemoteDesktopCompanion 0.8 % of a core, ArmouryCrate.DenoiseAI 0.8 % of a core |
| during #28 | 2026-11-14T15:41:29Z | 0.5 % | claude 3.9 % of a core, ArmouryCrate.DenoiseAI 1.6 % of a core, OVRServer_x64 0.8 % of a core |
| during #29 | 2026-11-14T15:43:32Z | 0.4 % | claude 2.3 % of a core, grep 1.6 % of a core, ArmouryCrate.UserSessionHelper 1.6 % of a core |
| during #30 | 2026-11-14T15:45:35Z | 0.7 % | bash 1.6 % of a core, claude 1.6 % of a core, ArmouryCrate.DenoiseAI 1.6 % of a core |
| during #31 | 2026-11-14T15:47:38Z | 0.3 % | ArmouryCrate.UserSessionHelper 2.3 % of a core, RemoteDesktopCompanion 0.8 % of a core, grep 0.8 % of a core |
| end | 2026-11-14T15:47:59Z | 7 % | git 107.3 % of a core, PowerToys.MouseWithoutBorders 0.8 % of a core, pwsh 0.8 % of a core |

NVIDIA after the run: P0 67 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001

| Check | Status | Detail |
|---|---|---|
| P6 thermal (after run) | PASS | NVIDIA P0 67 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001 |
