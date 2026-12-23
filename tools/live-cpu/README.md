# Native CPU temperature and package power for Unsloth Studio Desktop on Windows

Base release v0.1.939-beta. Use the normal Unsloth shortcut. Enable Live monitor details, Temperature and Power. The reader must be rebuilt from the V4 source when upgrading from the temperature-only version. The CPU and GPU rows share the temperature unit, bar and thresholds. These colors are display hints, not hardware thermal limits.

The optional reader uses LibreHardwareMonitor 0.9.6 (MPL-2.0) with CPU sensors only. It samples all CPU packages every two seconds and exits within about 90 seconds of leaving Desktop. Windows may request UAC for CpuReader.exe. Check the path before allowing it. Declining leaves Desktop usable without a CPU reading. No service, scheduled task or HTTP endpoint is added.

Live monitor displays package watts as text. Detailed Monitor graphs power and estimates Wh from consecutive raw readings in the selected window. Missing data, pauses and gaps over 15 seconds break integration. No model database or power limits are required.

The V4 reader samples every two seconds and reports the hottest package and total watts when all packages report power. Older limit fields are reserved and ignored. The backend accepts legacy V3 and V4 data and rejects readings older than eight seconds. Treat local readings as informational.

## Local build

Use a checkout named unsloth with a sibling build directory. Use the normal Windows Tauri build prerequisites, Node 24, npm 11 at build/npm11/bin/npm-cli.js and the matching installed Desktop backend. Put Reapply.cmd next to the checkout. Obtain LibreHardwareMonitor.zip from the official v0.9.6 release (SHA256 086d9f1b5a99e643edc2cfaaac16051685b551e4c5ac0b32a57c58c0e529c001). From the unpacked release folder in PowerShell, with $repo pointing to the fork, run

    $dest = "$HOME\.unsloth\studio\cpu-reader"
    New-Item -ItemType Directory -Force $dest
    Copy-Item *.dll $dest
    Copy-Item LibreHardwareMonitor.exe.config "$dest\CpuReader.exe.config"
    & C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe /nologo /target:winexe "/out:$dest\CpuReader.exe" "/reference:$dest\LibreHardwareMonitorLib.dll" "$repo\tools\live-cpu\CpuReader.cs"

Quit Desktop from the tray and run Reapply.cmd --rebuild for the initial build. The local executable is unsigned. Keep the checkout and build directory.

## Updates and rollback

After an official update, let Desktop finish updating its backend, quit from the tray and run Reapply.cmd. A changed version requires network access, build tools, disk space and a matching upstream tag. The script checks the patch against a fresh checkout, runs tests, rebuilds and checks installed backend files. Review any conflicts manually. Do not mix releases. Use --check for validation only. A missing or mismatched build reports that a rebuild is required without starting one. The patch is preflighted one file at a time. Files whose entire change is already present upstream (for example the Connected apps gear) are skipped only if the reverse patch checks cleanly. A genuine conflict stops the operation before any files are patched. Each retry uses a separate directory and preserves earlier interrupted checkouts. The source pointer changes only after a successful build.

Reapply selects a pinned patch from the target source. Releases with the original Monitor page use BASE and RELEASE_SOURCE. Versions that share useMonitorCards with the chat side panel use PANEL_BASE and PANEL_SOURCE. Keep the Git history and the base release tag. When updating a patch, test it on a matching tree and advance both references of that pair together. The two paths prevent unrelated upstream changes from entering an older Desktop installation. Even --rebuild excludes uncommitted changes. A successful patch check on a development branch does not guarantee that a future Desktop release will build.

Backups of changed files are under backups/native-*. To roll back, quit Desktop, restore the executable and all four backend files from the same backup as listed below. Rename the cpu-reader directory after the helper exits to disable it. For a fully stock installation use the official matching release if previous local patches were already present.

For an isolated Windows test of aggregation, missing sensors and rediscovery, run from tools/live-cpu with the .NET Framework compiler on PATH. The test substitutes hardware fixtures and uses anonymous memory.

    csc /main:ReaderTest /out:ReaderTest.exe CpuReader.cs ReaderTest.cs
    .\ReaderTest.exe

CPU and GPU energy use the same selected window. Integration clips valid segments at the left edge, uses package sample age when available and excludes pauses. Chart reduction retains observed power and temperature extrema separately from the Wh calculation. With multiple packages, a failed package update suppresses aggregate watts while working packages still report temperature.

The optional sampled_at_ms field identifies each hardware measurement. A stable offset maps it onto the chart clock. Duplicate and out-of-order observations add no energy. Missing temperature and power readings break only the affected series. GPU identifiers are collected across the full selected window.

The dashboard and electricity meter can request up to eight seconds of GPU power history on a single NVIDIA CUDA device. A shared, short-lived reader in the existing server copies the driver readings before they expire. It stops after ten seconds without a history request. Cost, tariff schedules and statistics remain in the browser. The meter keeps its three-second cadence. The dashboard keeps its own refresh rate. To compare GPU Wh use matching windows, excluding time before the monitor opened. Other devices and unavailable driver history use the endpoint estimate.

In the integrated fork, run `node --test tools/live-cpu/test-gpu-energy.mjs` from the repository root with Node 24 to compare one-second dashboard and three-second meter polls against the analytic energy of short and repeated pulses.

Windows keeps up to 16 timestamped CPU publications (16 seconds) in the running server while a history client is active. The reader samples the existing LibreHardwareMonitor mapping and stops after ten seconds without a request. The meter and dashboard use the intermediate package readings when available. They continue to accept older endpoints. A completion inside a missing measurement interval contributes known tokens without a generation price.

Reapply checks the binary, release and source patches before reusing a build. It applies the GPU change after creating the monitor files. A native backup contains the executable and the original backend files. For rollback, close Studio and restore main.py, routes/system_live.py, routes/inference.py and core/inference/api_monitor.py under studio/backend, plus the executable from the same backup. Backups use file basenames. Restore utils/gpu_power.py if present. A gpu_power.py.absent marker means that file was added during installation and should be removed when rolling back. Browser history is independent of this backup.
