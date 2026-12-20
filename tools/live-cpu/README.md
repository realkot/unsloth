# Native CPU temperature and package power for Unsloth Studio Desktop on Windows

Base release v0.1.939-beta. Use the normal Unsloth shortcut. Enable Live monitor details, Temperature and Power. The reader must be rebuilt from the V3 source when upgrading from the temperature-only version. The CPU and GPU rows share the temperature unit, bar and thresholds. These colors are display hints, not hardware thermal limits.

The optional reader uses LibreHardwareMonitor 0.9.6 (MPL-2.0) with CPU sensors only. It samples the first CPU package every two seconds and exits within about 90 seconds of leaving Desktop. Windows may request UAC for CpuReader.exe. Check the path before allowing it. Declining leaves Desktop usable without a CPU reading. No service, scheduled task or HTTP endpoint is added. A session-local mapping stores only the timestamp, temperature, package watts and an optional PPT limit in watts (V3). Only explicit watt-valued PPT limit sensors are used. No PPT is inferred from TDP. The factory TDP is shown independently for an exact AMD Ryzen 9 5900X match (105 W per [AMD](https://www.amd.com/en/products/processors/desktops/ryzen/5000-series/amd-ryzen-9-5900x.html)). Other models without verified specifications have no TDP label. The bar uses reported PPT when available, otherwise 150% of rated TDP. The tick marks TDP when within the scale. Only the fill is capped. Without either reference the row shows watts alone. Treat these readings as informational.

## Local build

Use a checkout named unsloth with a sibling build directory. Use the normal Windows Tauri build prerequisites, Node 24, npm 11 at build/npm11/bin/npm-cli.js and the matching installed Desktop backend. Put Reapply.cmd next to the checkout. Obtain LibreHardwareMonitor.zip from the official v0.9.6 release (SHA256 086d9f1b5a99e643edc2cfaaac16051685b551e4c5ac0b32a57c58c0e529c001). From the unpacked release folder in PowerShell, with $repo pointing to the fork, run

    $dest = "$HOME\.unsloth\studio\cpu-reader"
    New-Item -ItemType Directory -Force $dest
    Copy-Item *.dll $dest
    Copy-Item LibreHardwareMonitor.exe.config "$dest\CpuReader.exe.config"
    & C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe /nologo /target:winexe "/out:$dest\CpuReader.exe" "/reference:$dest\LibreHardwareMonitorLib.dll" "$repo\tools\live-cpu\CpuReader.cs"

Quit Desktop from the tray and run Reapply.cmd --rebuild for the initial build. The local executable is unsigned. Keep the checkout and build directory.

## Updates and rollback

After an official update, let Desktop finish updating its backend, quit from the tray and run Reapply.cmd. A changed version requires network access, build tools, disk space and a matching upstream tag. The script checks the patch against a fresh checkout, runs tests, rebuilds and checks installed backend files. Review any conflicts manually. Do not mix releases. Use --check for validation without installation (may still build). A failed build can leave a source directory to move aside before retrying.

Backups of changed files are under backups/native-*. To roll back, quit Desktop, restore the matching executable in the Desktop installation and any saved main.py and system_live.py under studio/backend and studio/backend/routes respectively. Rename the cpu-reader directory after the helper exits to disable it. For a fully stock installation use the official matching release if previous local patches were already present.
