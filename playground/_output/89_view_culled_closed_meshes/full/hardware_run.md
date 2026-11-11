# Measured run: INVALID: measured under foreign load; PREFLIGHT FAIL (P4 load), ran anyway

- command: `cmd /c call C:\Users\Gica\Github_Clones\NOSP-\playground\89_view_culled_closed_meshes\run_all.bat`
- started 2026-11-11T04:06:22+00:00, ended 2026-11-11T05:36:34+00:00, 5411 s; command exit code 4
- mode: record-only; wrapper exit code 4

### Before the run
- collected: 2026-11-11T04:06:22+00:00
- CPU: AMD Ryzen 9 5900HS with Radeon Graphics (8 cores / 16 threads); RAM 31.4 GB
- OS: Microsoft Windows 11 Pro 10.0.26200
- GPUs: Meta Virtual Monitor (driver 11.1.45.729); NVIDIA GeForce RTX 3080 Laptop GPU (driver 32.0.16.1088); AMD Radeon(TM) Graphics (driver 31.0.21924.61); Microsoft Remote Display Adapter (driver 10.0.26100.9711)
- power: BatteryStatus 2; plan Performance

| Check | Status | Detail |
|---|---|---|
| P1 machine | PASS | amd-5900hs-laptop (AMD Ryzen 9 5900HS with Radeon Graphics) |
| P2 gpu | WARN | hybrid machine (NVIDIA GeForce RTX 3080 Laptop GPU, AMD Radeon(TM) Graphics): pass --expect-gpu and check the report's renderer line |
| P3 power | PASS | AC (BatteryStatus 2); plan Performance = registry |
| P4 load | FAIL | foreign CPU load 14.6 % (limit 8 %, provisional); top: test_storage 111.1 % of a core, test_app_shell 92.4 % of a core, Antigravity IDE 9.3 % of a core |
| P6 thermal | PASS | NVIDIA P3 58 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001; CPU performance 124.3 % of base, CPU temperature unreadable (needs admin) |

### During the run

| Check | Status | Detail |
|---|---|---|
| P4 load (during) | FAIL | foreign load during #1 21.4 % / during #2 13.9 % / during #3 92.8 % / during #4 100 % / during #5 1.7 % / during #6 14.9 % / during #7 10.9 % / during #8 100 % / during #9 100 % / during #10 22.3 % / during #11 100 % / during #12 52.2 % / during #13 100 % / during #14 14.6 % / during #15 18.6 % / during #16 21.9 % / during #17 100 % / during #18 19 % / during #19 100 % / during #20 10.7 % / during #21 17.1 % / during #22 98.1 % / during #23 19.7 % / during #24 27 % / during #25 100 % / during #26 19.8 % / during #27 21.4 % / during #28 23.4 % / during #29 32.5 % / during #30 6.7 % / during #31 19.3 % / during #32 40.3 % / during #33 36.1 % / during #34 38.5 % / during #35 13.1 % / during #36 13.1 % / during #37 11.8 % / during #38 7.9 % / during #39 14.9 % / during #40 6.8 % / during #41 9.6 % / during #42 6.7 % / during #43 11.3 % / end 15.2 % (limit 8 %); worst at during #4: cl 343.9 % of a core, cl 188.7 % of a core, cl 121.1 % of a core |

| Sample | UTC | Foreign load | Top foreign processes |
|---|---|---|---|
| during #1 | 2026-11-11T04:08:26Z | 21.4 % | cp 122.6 % of a core, Antigravity IDE 100.2 % of a core, OneDrive.Sync.Service 40.1 % of a core |
| during #2 | 2026-11-11T04:10:29Z | 13.9 % | cmake 114.4 % of a core, Antigravity IDE 77.9 % of a core, CrossDeviceService 10.1 % of a core |
| during #3 | 2026-11-11T04:12:38Z | 92.8 % | cl 296.2 % of a core, cl 126 % of a core, cl 110.7 % of a core |
| during #4 | 2026-11-11T04:14:47Z | 100 % | cl 343.9 % of a core, cl 188.7 % of a core, cl 121.1 % of a core |
| during #5 | 2026-11-11T04:16:51Z | 1.7 % | claude 17 % of a core, Antigravity IDE 3.1 % of a core, Antigravity IDE 2.3 % of a core |
| during #6 | 2026-11-11T04:18:55Z | 14.9 % | cl 197.9 % of a core, Antigravity IDE 7 % of a core, Antigravity IDE 5.4 % of a core |
| during #7 | 2026-11-11T04:20:59Z | 10.9 % | python 36.1 % of a core, Antigravity IDE 31.5 % of a core, Antigravity IDE 26.9 % of a core |
| during #8 | 2026-11-11T04:23:08Z | 100 % | cl 149.3 % of a core, cl 125.6 % of a core, cl 123.3 % of a core |
| during #9 | 2026-11-11T04:25:19Z | 100 % | cl 239.8 % of a core, cl 139.8 % of a core, cl 130.6 % of a core |
| during #10 | 2026-11-11T04:27:23Z | 22.3 % | python 157.3 % of a core, Antigravity IDE 60.6 % of a core, Antigravity IDE 40.7 % of a core |
| during #11 | 2026-11-11T04:29:29Z | 100 % | comet 179.8 % of a core, Antigravity IDE 127.7 % of a core, comet 116.3 % of a core |
| during #12 | 2026-11-11T04:31:35Z | 52.2 % | comet 416.5 % of a core, cl 115.4 % of a core, Antigravity IDE 80 % of a core |
| during #13 | 2026-11-11T04:33:46Z | 100 % | cl 145.2 % of a core, cl 121.3 % of a core, cl 121.3 % of a core |
| during #14 | 2026-11-11T04:35:50Z | 14.6 % | Antigravity IDE 61.1 % of a core, Antigravity IDE 45 % of a core, claude 22.9 % of a core |
| during #15 | 2026-11-11T04:37:53Z | 18.6 % | powershell 151.2 % of a core, Antigravity IDE 53.2 % of a core, Antigravity IDE 37.8 % of a core |
| during #16 | 2026-11-11T04:39:58Z | 21.9 % | Antigravity IDE 68.2 % of a core, MSBuild 46 % of a core, Antigravity IDE 43.7 % of a core |
| during #17 | 2026-11-11T04:42:07Z | 100 % | cl 226.9 % of a core, cl 193.8 % of a core, cl 173.8 % of a core |
| during #18 | 2026-11-11T04:44:12Z | 19 % | Antigravity IDE 63.9 % of a core, Antigravity IDE 28.2 % of a core, Antigravity IDE 28.2 % of a core |
| during #19 | 2026-11-11T04:46:22Z | 100 % | cl 121.8 % of a core, cl 115.6 % of a core, cl 114.9 % of a core |
| during #20 | 2026-11-11T04:48:25Z | 10.7 % | Antigravity IDE 55.7 % of a core, Antigravity IDE 21.4 % of a core, Antigravity IDE 19.8 % of a core |
| during #21 | 2026-11-11T04:50:29Z | 17.1 % | Antigravity IDE 71.3 % of a core, Antigravity IDE 65.1 % of a core, Antigravity IDE 26.4 % of a core |
| during #22 | 2026-11-11T04:52:37Z | 98.1 % | cl 133.9 % of a core, cl 111.6 % of a core, cl 110.8 % of a core |
| during #23 | 2026-11-11T04:54:42Z | 19.7 % | test_app_shell 119.4 % of a core, Antigravity IDE 51.7 % of a core, Taskmgr 36.5 % of a core |
| during #24 | 2026-11-11T04:56:46Z | 27 % | Antigravity IDE 75.8 % of a core, Antigravity IDE 71.9 % of a core, Antigravity IDE 58.8 % of a core |
| during #25 | 2026-11-11T04:59:02Z | 100 % | cl 384.4 % of a core, cl 143.9 % of a core, cl 143.2 % of a core |
| during #26 | 2026-11-11T05:01:07Z | 19.8 % | InkKitab 226.8 % of a core, Antigravity IDE 22.8 % of a core, node 9.1 % of a core |
| during #27 | 2026-11-11T05:03:11Z | 21.4 % | Antigravity IDE 67.1 % of a core, chrome-headless-shell 27.8 % of a core, chrome-headless-shell 24.7 % of a core |
| during #28 | 2026-11-11T05:05:16Z | 23.4 % | InkKitab 80.6 % of a core, Antigravity IDE 68.2 % of a core, chrome-headless-shell 34.1 % of a core |
| during #29 | 2026-11-11T05:07:20Z | 32.5 % | InkKitab 149.4 % of a core, Antigravity IDE 63.7 % of a core, Taskmgr 23.5 % of a core |
| during #30 | 2026-11-11T05:09:23Z | 6.7 % | InkKitab 40.4 % of a core, Antigravity IDE 13 % of a core, Taskmgr 12.2 % of a core |
| during #31 | 2026-11-11T05:11:28Z | 19.3 % | Antigravity IDE 55.6 % of a core, comet 52.6 % of a core, comet 41.9 % of a core |
| during #32 | 2026-11-11T05:13:32Z | 40.3 % | AUEPMaster 128.3 % of a core, node 78.9 % of a core, OneDrive.Sync.Service 75 % of a core |
| during #33 | 2026-11-11T05:15:36Z | 36.1 % | InkKitab 307.9 % of a core, Antigravity IDE 72.8 % of a core, Antigravity IDE 43.2 % of a core |
| during #34 | 2026-11-11T05:17:40Z | 38.5 % | InkKitab 177.2 % of a core, node 75 % of a core, Antigravity IDE 57.6 % of a core |
| during #35 | 2026-11-11T05:19:43Z | 13.1 % | Antigravity IDE 56.5 % of a core, comet 31 % of a core, Taskmgr 20.9 % of a core |
| during #36 | 2026-11-11T05:21:47Z | 13.1 % | node 72.9 % of a core, Antigravity IDE 58.1 % of a core, Antigravity IDE 17.8 % of a core |
| during #37 | 2026-11-11T05:23:50Z | 11.8 % | Antigravity IDE 41.9 % of a core, comet 34.2 % of a core, comet 12.2 % of a core |
| during #38 | 2026-11-11T05:25:54Z | 7.9 % | Antigravity IDE 51.7 % of a core, Antigravity IDE 17.7 % of a core, Taskmgr 15.4 % of a core |
| during #39 | 2026-11-11T05:27:57Z | 14.9 % | Antigravity IDE 53.6 % of a core, Antigravity IDE 39.8 % of a core, Antigravity IDE 29.1 % of a core |
| during #40 | 2026-11-11T05:30:01Z | 6.8 % | Antigravity IDE 29.7 % of a core, Taskmgr 19.8 % of a core, ArmouryCrate 13 % of a core |
| during #41 | 2026-11-11T05:32:05Z | 9.6 % | comet 54.2 % of a core, Antigravity IDE 20.9 % of a core, BackgroundDownload 17.8 % of a core |
| during #42 | 2026-11-11T05:34:09Z | 6.7 % | Antigravity IDE 26.4 % of a core, Antigravity IDE 17.3 % of a core, Antigravity IDE 14.3 % of a core |
| during #43 | 2026-11-11T05:36:13Z | 11.3 % | Antigravity IDE 37 % of a core, Antigravity IDE 36.2 % of a core, Antigravity IDE 34.6 % of a core |
| end | 2026-11-11T05:36:33Z | 15.2 % | node 47.1 % of a core, node 44.8 % of a core, Antigravity IDE 31.7 % of a core |

NVIDIA after the run: P3 59 C 1245 MHz of 2100 MHz, reasons 0x0000000000000024 -- slowdown: SW power cap

| Check | Status | Detail |
|---|---|---|
| P6 thermal (after run) | PASS | NVIDIA P3 59 C 1245 MHz of 2100 MHz, reasons 0x0000000000000024 (pstate P3, idle: SW power cap not judged) |
