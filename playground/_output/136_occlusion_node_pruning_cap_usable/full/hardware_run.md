# Measured run: INVALID: measured under foreign load

- command: `cmd /c call C:\Users\Gica\Github_Clones\NOSP-\playground\136_occlusion_node_pruning_cap_usable\run_all.bat`
- started 2026-11-16T23:08:49+00:00, ended 2026-11-17T00:20:04+00:00, 4276 s; command exit code 0
- mode: record-only; wrapper exit code 0

### Before the run
- collected: 2026-11-16T23:08:49+00:00
- CPU: AMD Ryzen 9 5900HS with Radeon Graphics (8 cores / 16 threads); RAM 31.4 GB
- OS: Microsoft Windows 11 Pro 10.0.26200
- GPUs: Meta Virtual Monitor (driver 11.1.45.729); NVIDIA GeForce RTX 3080 Laptop GPU (driver 32.0.16.1088); AMD Radeon(TM) Graphics (driver 31.0.21924.61)
- power: BatteryStatus 2; plan Performance

| Check | Status | Detail |
|---|---|---|
| P1 machine | PASS | amd-5900hs-laptop (AMD Ryzen 9 5900HS with Radeon Graphics) |
| P2 gpu | WARN | hybrid machine (NVIDIA GeForce RTX 3080 Laptop GPU, AMD Radeon(TM) Graphics): pass --expect-gpu and check the report's renderer line |
| P3 power | PASS | AC (BatteryStatus 2); plan Performance = registry |
| P4 load | PASS | foreign CPU load 1.8 % (limit 8 %, provisional); top: claude 7.8 % of a core, claude 6.2 % of a core, MicrosoftStartFeedProvider 5.4 % of a core |
| P6 thermal | PASS | NVIDIA P0 54 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001; CPU performance 109.8 % of base, CPU temperature unreadable (needs admin) |

### During the run

| Check | Status | Detail |
|---|---|---|
| P4 load (during) | FAIL | foreign load during #1 1.5 % / during #2 0.5 % / during #3 1.5 % / during #4 1.2 % / during #5 3.7 % / during #6 3.4 % / during #7 10.8 % / during #8 27.9 % / during #9 26.3 % / during #10 20.2 % / during #11 1.9 % / during #12 0.2 % / during #13 0.7 % / during #14 0.4 % / during #15 7.5 % / during #16 0.6 % / during #17 0.2 % / during #18 0.3 % / during #19 0.4 % / during #20 0.3 % / during #21 0.5 % / during #22 0.5 % / during #23 0.4 % / during #24 1.1 % / during #25 2.7 % / during #26 0.6 % / during #27 0.2 % / during #28 0.6 % / during #29 0.3 % / during #30 0.1 % / during #31 0.7 % / during #32 0.6 % / during #33 0.6 % / during #34 1 % / end 0.9 % (limit 8 %); worst at during #8: comet 182.5 % of a core, comet 148.3 % of a core, comet 51 % of a core |

| Sample | UTC | Foreign load | Top foreign processes |
|---|---|---|---|
| during #1 | 2026-11-16T23:10:54Z | 1.5 % | claude 5.4 % of a core, ArmouryCrate.UserSessionHelper 3.9 % of a core, claude 2.3 % of a core |
| during #2 | 2026-11-16T23:12:59Z | 0.5 % | RemoteDesktopCompanion 1.5 % of a core, claude 1.5 % of a core, CrossDeviceService 0.8 % of a core |
| during #3 | 2026-11-16T23:15:04Z | 1.5 % | comet 4.6 % of a core, claude 4.6 % of a core, SpotifyLauncher 2.3 % of a core |
| during #4 | 2026-11-16T23:17:09Z | 1.2 % | OVRServer_x64 4.6 % of a core, comet 3.1 % of a core, SpotifyLauncher 1.5 % of a core |
| during #5 | 2026-11-16T23:19:15Z | 3.7 % | claude 23.7 % of a core, claude 8.4 % of a core, comet 6.9 % of a core |
| during #6 | 2026-11-16T23:21:21Z | 3.4 % | claude 16.3 % of a core, claude 14 % of a core, ArmouryCrate.UserSessionHelper 5.4 % of a core |
| during #7 | 2026-11-16T23:23:26Z | 10.8 % | git 123 % of a core, claude 14.7 % of a core, claude 13.9 % of a core |
| during #8 | 2026-11-16T23:25:33Z | 27.9 % | comet 182.5 % of a core, comet 148.3 % of a core, comet 51 % of a core |
| during #9 | 2026-11-16T23:27:39Z | 26.3 % | comet 155.4 % of a core, BackgroundDownload 114 % of a core, comet 98 % of a core |
| during #10 | 2026-11-16T23:29:46Z | 20.2 % | comet 138.1 % of a core, comet 121.2 % of a core, comet 27.8 % of a core |
| during #11 | 2026-11-16T23:31:51Z | 1.9 % | claude 7 % of a core, ArmouryCrate.UserSessionHelper 4.6 % of a core, CrossDeviceService 3.1 % of a core |
| during #12 | 2026-11-16T23:33:55Z | 0.2 % | comet 2.3 % of a core, SpotifyLauncher 0.8 % of a core, CrossDeviceService 0.8 % of a core |
| during #13 | 2026-11-16T23:35:59Z | 0.7 % | claude 1.6 % of a core, comet 1.6 % of a core, ArmouryCrate.DenoiseAI 1.6 % of a core |
| during #14 | 2026-11-16T23:38:02Z | 0.4 % | claude 3.1 % of a core, claude 2.3 % of a core, OneDrive.Sync.Service 0.8 % of a core |
| during #15 | 2026-11-16T23:40:06Z | 7.5 % | OneDrive.Sync.Service 109.3 % of a core, claude 5.4 % of a core, comet 1.5 % of a core |
| during #16 | 2026-11-16T23:42:10Z | 0.6 % | claude 4.7 % of a core, claude 3.1 % of a core, claude 1.6 % of a core |
| during #17 | 2026-11-16T23:44:13Z | 0.2 % | AcPowerNotification 1.5 % of a core, OVRServer_x64 0.8 % of a core, comet 0.8 % of a core |
| during #18 | 2026-11-16T23:46:17Z | 0.3 % | comet 1.5 % of a core, CrossDeviceService 1.5 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core |
| during #19 | 2026-11-16T23:48:20Z | 0.4 % | syncthing 2.3 % of a core, ArmouryCrate.UserSessionHelper 1.6 % of a core, tailscale-ipn 0.8 % of a core |
| during #20 | 2026-11-16T23:50:24Z | 0.3 % | CrossDeviceService 1.6 % of a core, explorer 0.8 % of a core, RadeonSoftware 0.8 % of a core |
| during #21 | 2026-11-16T23:52:28Z | 0.5 % | claude 2.3 % of a core, claude 0.8 % of a core, RuntimeBroker 0.8 % of a core |
| during #22 | 2026-11-16T23:54:32Z | 0.5 % | claude 3.9 % of a core, RuntimeBroker 0.8 % of a core, RuntimeBroker 0.8 % of a core |
| during #23 | 2026-11-16T23:56:35Z | 0.4 % | claude 3.9 % of a core, claude 1.5 % of a core, RuntimeBroker 0.8 % of a core |
| during #24 | 2026-11-16T23:58:39Z | 1.1 % | claude 8.5 % of a core, claude 3.9 % of a core, claude 1.6 % of a core |
| during #25 | 2026-11-17T00:00:44Z | 2.7 % | claude 27 % of a core, claude 4.6 % of a core, claude 4.6 % of a core |
| during #26 | 2026-11-17T00:02:47Z | 0.6 % | claude 3.1 % of a core, claude 2.3 % of a core, claude 1.6 % of a core |
| during #27 | 2026-11-17T00:04:51Z | 0.2 % | syncthing 2.3 % of a core, OVRServer_x64 0.8 % of a core |
| during #28 | 2026-11-17T00:06:54Z | 0.6 % | comet 3.1 % of a core, CrossDeviceService 1.6 % of a core, claude 1.6 % of a core |
| during #29 | 2026-11-17T00:08:58Z | 0.3 % | CrossDeviceService 2.3 % of a core, bash 1.6 % of a core, PowerToys.ColorPickerUI 0.8 % of a core |
| during #30 | 2026-11-17T00:11:01Z | 0.1 % | explorer 0.8 % of a core, claude 0.8 % of a core, claude 0.8 % of a core |
| during #31 | 2026-11-17T00:13:05Z | 0.7 % | claude 5.4 % of a core, claude 3.1 % of a core, PowerToys.MouseWithoutBorders 0.8 % of a core |
| during #32 | 2026-11-17T00:15:09Z | 0.6 % | claude 3.9 % of a core, claude 3.1 % of a core, OVRServer_x64 0.8 % of a core |
| during #33 | 2026-11-17T00:17:12Z | 0.6 % | claude 6.2 % of a core, claude 2.3 % of a core, comet 0.8 % of a core |
| during #34 | 2026-11-17T00:19:16Z | 1 % | claude 7 % of a core, comet 3.9 % of a core, claude 2.3 % of a core |
| end | 2026-11-17T00:20:04Z | 0.9 % | ArmouryCrate.DenoiseAI 3.1 % of a core, claude 2.3 % of a core, ArmouryCrate.UserSessionHelper 2.3 % of a core |

NVIDIA after the run: P0 61 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001

| Check | Status | Detail |
|---|---|---|
| P6 thermal (after run) | PASS | NVIDIA P0 61 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001 |
