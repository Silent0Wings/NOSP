# Measured run: VALID

- command: `cmd /c call C:\Users\Gica\Github_Clones\NOSP-\playground\102_occlusion_node_lod\run_all.bat --from draw`
- started 2026-11-14T18:05:55+00:00, ended 2026-11-14T18:36:35+00:00, 1840 s; command exit code 4
- mode: record-only; wrapper exit code 4

### Before the run
- collected: 2026-11-14T18:05:55+00:00
- CPU: AMD Ryzen 9 5900HS with Radeon Graphics (8 cores / 16 threads); RAM 31.4 GB
- OS: Microsoft Windows 11 Pro 10.0.26200
- GPUs: Meta Virtual Monitor (driver 11.1.45.729); NVIDIA GeForce RTX 3080 Laptop GPU (driver 32.0.16.1088); AMD Radeon(TM) Graphics (driver 31.0.21924.61)
- power: BatteryStatus 2; plan Performance

| Check | Status | Detail |
|---|---|---|
| P1 machine | PASS | amd-5900hs-laptop (AMD Ryzen 9 5900HS with Radeon Graphics) |
| P2 gpu | WARN | hybrid machine (NVIDIA GeForce RTX 3080 Laptop GPU, AMD Radeon(TM) Graphics): pass --expect-gpu and check the report's renderer line |
| P3 power | PASS | AC (BatteryStatus 2); plan Performance = registry |
| P4 load | PASS | foreign CPU load 0.1 % (limit 8 %, provisional); top: OVRServer_x64 0.8 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core |
| P6 thermal | PASS | NVIDIA P0 49 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001; CPU performance 123.8 % of base, CPU temperature unreadable (needs admin) |

### During the run

| Check | Status | Detail |
|---|---|---|
| P4 load (during) | PASS | foreign load during #1 0.2 % / during #2 0.4 % / during #3 0.2 % / during #4 0.2 % / during #5 0.2 % / during #6 0.2 % / during #7 0.4 % / during #8 0.5 % / during #9 0.8 % / during #10 0.2 % / during #11 0.2 % / during #12 0.2 % / during #13 0.2 % / during #14 0.5 % / end 6.8 % (limit 8 %) |

| Sample | UTC | Foreign load | Top foreign processes |
|---|---|---|---|
| during #1 | 2026-11-14T18:07:58Z | 0.2 % | claude 2.3 % of a core, SpotifyLauncher 0.8 % of a core, OVRServer_x64 0.8 % of a core |
| during #2 | 2026-11-14T18:10:00Z | 0.4 % | RadeonSoftware 0.8 % of a core, OVRServer_x64 0.8 % of a core, tail 0.8 % of a core |
| during #3 | 2026-11-14T18:12:03Z | 0.2 % | OVRServer_x64 0.8 % of a core, RemoteDesktopCompanion 0.8 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core |
| during #4 | 2026-11-14T18:14:06Z | 0.2 % | claude 2.3 % of a core, claude 0.8 % of a core |
| during #5 | 2026-11-14T18:16:09Z | 0.2 % | PowerToys.PowerLauncher 0.8 % of a core, tail 0.8 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core |
| during #6 | 2026-11-14T18:18:12Z | 0.2 % | syncthing 1.6 % of a core, bash 1.6 % of a core, OVRServer_x64 0.8 % of a core |
| during #7 | 2026-11-14T18:20:14Z | 0.4 % | OVRServer_x64 1.5 % of a core, ArmouryCrate.UserSessionHelper 1.5 % of a core, SpotifyLauncher 0.8 % of a core |
| during #8 | 2026-11-14T18:22:17Z | 0.5 % | claude 2.3 % of a core, RadeonSoftware 1.5 % of a core, ArmouryCrate.DenoiseAI 1.5 % of a core |
| during #9 | 2026-11-14T18:24:20Z | 0.8 % | claude 2.3 % of a core, grep 1.6 % of a core, grep 1.6 % of a core |
| during #10 | 2026-11-14T18:26:23Z | 0.2 % | OVRServer_x64 1.6 % of a core, claude 0.8 % of a core, nvcontainer 0.8 % of a core |
| during #11 | 2026-11-14T18:28:26Z | 0.2 % | grep 0.8 % of a core, SpotifyLauncher 0.8 % of a core, claude 0.8 % of a core |
| during #12 | 2026-11-14T18:30:29Z | 0.2 % | grep 0.8 % of a core, grep 0.8 % of a core, explorer 0.8 % of a core |
| during #13 | 2026-11-14T18:32:31Z | 0.2 % | claude 1.5 % of a core, SpotifyLauncher 0.8 % of a core, PowerToys.MouseWithoutBorders 0.8 % of a core |
| during #14 | 2026-11-14T18:34:34Z | 0.5 % | OVRServer_x64 1.6 % of a core, AcPowerNotification 1.6 % of a core, grep 0.8 % of a core |
| end | 2026-11-14T18:36:35Z | 6.8 % | git 107 % of a core, OneDrive.Sync.Service 0.8 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core |

NVIDIA after the run: P0 68 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001

| Check | Status | Detail |
|---|---|---|
| P6 thermal (after run) | PASS | NVIDIA P0 68 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001 |
