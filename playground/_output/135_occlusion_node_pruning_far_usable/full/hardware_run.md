# Measured run: INVALID: measured under foreign load

- command: `cmd /c call C:\Users\Gica\Github_Clones\NOSP-\playground\135_occlusion_node_pruning_far_usable\run_all.bat`
- started 2026-11-16T18:35:16+00:00, ended 2026-11-16T19:45:45+00:00, 4229 s; command exit code 0
- mode: record-only; wrapper exit code 0

### Before the run
- collected: 2026-11-16T18:35:16+00:00
- CPU: AMD Ryzen 9 5900HS with Radeon Graphics (8 cores / 16 threads); RAM 31.4 GB
- OS: Microsoft Windows 11 Pro 10.0.26200
- GPUs: Meta Virtual Monitor (driver 11.1.45.729); NVIDIA GeForce RTX 3080 Laptop GPU (driver 32.0.16.1088); AMD Radeon(TM) Graphics (driver 31.0.21924.61)
- power: BatteryStatus 2; plan Performance

| Check | Status | Detail |
|---|---|---|
| P1 machine | PASS | amd-5900hs-laptop (AMD Ryzen 9 5900HS with Radeon Graphics) |
| P2 gpu | WARN | hybrid machine (NVIDIA GeForce RTX 3080 Laptop GPU, AMD Radeon(TM) Graphics): pass --expect-gpu and check the report's renderer line |
| P3 power | PASS | AC (BatteryStatus 2); plan Performance = registry |
| P4 load | PASS | foreign CPU load 0.4 % (limit 8 %, provisional); top: claude 2.3 % of a core, OVRServer_x64 1.5 % of a core, comet 1.5 % of a core |
| P6 thermal | PASS | NVIDIA P0 55 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001; CPU performance 105.3 % of base, CPU temperature unreadable (needs admin) |

### During the run

| Check | Status | Detail |
|---|---|---|
| P4 load (during) | FAIL | foreign load during #1 31.4 % / during #2 1.5 % / during #3 1.1 % / during #4 1.6 % / during #5 1.3 % / during #6 2.5 % / during #7 1.2 % / during #8 1 % / during #9 1.1 % / during #10 3.2 % / during #11 0.3 % / during #12 0.2 % / during #13 0.2 % / during #14 0.2 % / during #15 1.1 % / during #16 0.7 % / during #17 1.6 % / during #18 0.3 % / during #19 0.4 % / during #20 0.6 % / during #21 0.4 % / during #22 0.7 % / during #23 0.7 % / during #24 0.8 % / during #25 0.7 % / during #26 0.5 % / during #27 0.6 % / during #28 1 % / during #29 0.6 % / during #30 0.4 % / during #31 0.6 % / during #32 7.2 % / during #33 1.2 % / during #34 0.4 % / end 0.1 % (limit 8 %); worst at during #1: git 486.6 % of a core, syncthing 4.6 % of a core, ArmouryCrate.UserSessionHelper 2.3 % of a core |

| Sample | UTC | Foreign load | Top foreign processes |
|---|---|---|---|
| during #1 | 2026-11-16T18:37:21Z | 31.4 % | git 486.6 % of a core, syncthing 4.6 % of a core, ArmouryCrate.UserSessionHelper 2.3 % of a core |
| during #2 | 2026-11-16T18:39:26Z | 1.5 % | comet 3.9 % of a core, ArmouryCrate.UserSessionHelper 3.1 % of a core, OVRServer_x64 2.3 % of a core |
| during #3 | 2026-11-16T18:41:32Z | 1.1 % | ArmouryCrate.UserSessionHelper 3.1 % of a core, nvcontainer 2.3 % of a core, CrossDeviceService 1.5 % of a core |
| during #4 | 2026-11-16T18:43:37Z | 1.6 % | bash 4.6 % of a core, claude 4.6 % of a core, ArmouryCrate.UserSessionHelper 3.1 % of a core |
| during #5 | 2026-11-16T18:45:43Z | 1.3 % | ArmouryCrate.UserSessionHelper 3.8 % of a core, CrossDeviceService 3.8 % of a core, OVRServer_x64 3.1 % of a core |
| during #6 | 2026-11-16T18:47:49Z | 2.5 % | RuntimeBroker 10 % of a core, claude 5.4 % of a core, claude 4.6 % of a core |
| during #7 | 2026-11-16T18:49:54Z | 1.2 % | ArmouryCrate.DenoiseAI 3.9 % of a core, comet 3.1 % of a core, CrossDeviceService 3.1 % of a core |
| during #8 | 2026-11-16T18:52:00Z | 1 % | comet 3.1 % of a core, claude 2.3 % of a core, claude 1.5 % of a core |
| during #9 | 2026-11-16T18:54:06Z | 1.1 % | ArmouryCrate.UserSessionHelper 3.1 % of a core, CrossDeviceService 3.1 % of a core, claude 1.5 % of a core |
| during #10 | 2026-11-16T18:56:11Z | 3.2 % | claude 16.3 % of a core, claude 16.3 % of a core, claude 4.6 % of a core |
| during #11 | 2026-11-16T18:58:15Z | 0.3 % | OVRServer_x64 2.3 % of a core, claude 1.6 % of a core, PowerToys.MouseWithoutBorders 0.8 % of a core |
| during #12 | 2026-11-16T19:00:19Z | 0.2 % | claude 2.3 % of a core, GitHubDesktop 0.8 % of a core, claude 0.8 % of a core |
| during #13 | 2026-11-16T19:02:22Z | 0.2 % | claude 1.6 % of a core, explorer 0.8 % of a core, CrossDeviceService 0.8 % of a core |
| during #14 | 2026-11-16T19:04:26Z | 0.2 % | comet 1.5 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core, claude 0.8 % of a core |
| during #15 | 2026-11-16T19:06:30Z | 1.1 % | claude 7 % of a core, claude 3.9 % of a core, claude 2.3 % of a core |
| during #16 | 2026-11-16T19:08:33Z | 0.7 % | nvcontainer 3.1 % of a core, claude 2.3 % of a core, claude 2.3 % of a core |
| during #17 | 2026-11-16T19:10:37Z | 1.6 % | claude 8.5 % of a core, claude 3.1 % of a core, comet 2.3 % of a core |
| during #18 | 2026-11-16T19:12:41Z | 0.3 % | claude 1.5 % of a core, comet 0.8 % of a core, CrossDeviceService 0.8 % of a core |
| during #19 | 2026-11-16T19:14:45Z | 0.4 % | comet 2.3 % of a core, claude 1.6 % of a core, RuntimeBroker 0.8 % of a core |
| during #20 | 2026-11-16T19:16:48Z | 0.6 % | comet 2.3 % of a core, ArmouryCrate.DenoiseAI 2.3 % of a core, ArmouryCrate.UserSessionHelper 1.6 % of a core |
| during #21 | 2026-11-16T19:18:52Z | 0.4 % | bash 1.5 % of a core, AcPowerNotification 1.5 % of a core, OneDrive.Sync.Service 0.8 % of a core |
| during #22 | 2026-11-16T19:20:56Z | 0.7 % | claude 4.6 % of a core, claude 3.9 % of a core, CrossDeviceService 0.8 % of a core |
| during #23 | 2026-11-16T19:22:59Z | 0.7 % | CrossDeviceService 2.3 % of a core, claude 2.3 % of a core, AcPowerNotification 1.6 % of a core |
| during #24 | 2026-11-16T19:25:03Z | 0.8 % | claude 2.3 % of a core, claude 2.3 % of a core, claude 2.3 % of a core |
| during #25 | 2026-11-16T19:27:07Z | 0.7 % | claude 5.4 % of a core, claude 2.3 % of a core, comet 1.6 % of a core |
| during #26 | 2026-11-16T19:29:11Z | 0.5 % | claude 3.9 % of a core, claude 1.5 % of a core, comet 0.8 % of a core |
| during #27 | 2026-11-16T19:31:14Z | 0.6 % | claude 2.3 % of a core, claude 1.6 % of a core, claude 1.6 % of a core |
| during #28 | 2026-11-16T19:33:18Z | 1 % | claude 6.2 % of a core, claude 2.3 % of a core, claude 1.5 % of a core |
| during #29 | 2026-11-16T19:35:22Z | 0.6 % | claude 3.9 % of a core, claude 2.3 % of a core, claude 0.8 % of a core |
| during #30 | 2026-11-16T19:37:26Z | 0.4 % | claude 2.3 % of a core, comet 0.8 % of a core, OVRServer_x64 0.8 % of a core |
| during #31 | 2026-11-16T19:39:29Z | 0.6 % | AcPowerNotification 2.3 % of a core, claude 1.6 % of a core, bash 1.6 % of a core |
| during #32 | 2026-11-16T19:41:33Z | 7.2 % | git 109.9 % of a core, nvcontainer 1.5 % of a core, claude 1.5 % of a core |
| during #33 | 2026-11-16T19:43:37Z | 1.2 % | comet 2.3 % of a core, claude 2.3 % of a core, comet 1.5 % of a core |
| during #34 | 2026-11-16T19:45:40Z | 0.4 % | claude 2.3 % of a core, CrossDeviceService 1.6 % of a core, SpotifyLauncher 0.8 % of a core |
| end | 2026-11-16T19:45:44Z | 0.1 % | claude 0.8 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core |

NVIDIA after the run: P0 70 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001

| Check | Status | Detail |
|---|---|---|
| P6 thermal (after run) | PASS | NVIDIA P0 70 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001 |
