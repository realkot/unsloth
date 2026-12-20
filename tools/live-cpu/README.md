# Native CPU temperature and package power for Unsloth Studio Desktop on Windows

Base release v0.1.939-beta. Use the normal Unsloth shortcut. Enable Live monitor details, Temperature and Power. The reader must be rebuilt from the V4 source when upgrading from the temperature-only version. The CPU and GPU rows share the temperature unit, bar and thresholds. These colors are display hints, not hardware thermal limits.

The optional reader uses LibreHardwareMonitor 0.9.6 (MPL-2.0) with CPU sensors only. It samples all CPU packages every two seconds and exits within about 90 seconds of leaving Desktop. Windows may request UAC for CpuReader.exe. Check the path before allowing it. Declining leaves Desktop usable without a CPU reading. No service, scheduled task or HTTP endpoint is added.

The optional V4 reader publishes a session-local snapshot every two seconds. Its 48 bytes are little-endian Unix milliseconds (int64), four doubles (hottest package °C, total package W, PPT limit W, nominal W), then two int32 values (package count and nominal type, 0 unknown, 1 TDP, 2 PBP). Missing values use NaN. Power totals require readings from every package. The consumer also accepts legacy V3 single-package snapshots. It opens existing mappings read-only and ignores future timestamps and samples older than eight seconds. Readings are informational, other local processes could spoof them.

After a sensor exception the reader invalidates the snapshot, retries hardware discovery after 4–30 seconds and records the last error class and time in reader-status.txt. Only explicit watt-valued PPT limits set the scale. Otherwise the display uses 150% of the nominal value for headroom. The tick marks the nominal value if in range. Without either reference the display shows watts alone.

An explicit TDP or Processor Base Power sensor takes precedence. For one package with measured power, exact model fallbacks are [Ryzen 9 5900X](https://www.amd.com/en/products/processors/desktops/ryzen/5000-series/amd-ryzen-9-5900x.html) (105 W TDP), [i7-10700](https://www.intel.com/content/www/us/en/products/sku/199316/intel-core-i710700-processor-16m-cache-up-to-4-80-ghz/specifications.html) (65 W TDP), [i5-12400](https://www.intel.com/content/www/us/en/products/sku/134586/intel-core-i512400-processor-18m-cache-up-to-4-40-ghz/specifications.html) (65 W PBP), [i7-13700K](https://www.intel.com/content/www/us/en/products/sku/230500/intel-core-i713700k-processor-30m-cache-up-to-5-40-ghz/specifications.html) and [i9-14900K](https://www.intel.com/content/www/us/en/products/sku/236773/intel-core-i9-processor-14900k-36m-cache-up-to-6-00-ghz/specifications.html) (125 W PBP). Suffixes matter. Neither rating implies a turbo limit.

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

For an isolated Windows test of aggregation, missing sensors and rediscovery, run from tools/live-cpu with the .NET Framework compiler on PATH. The test substitutes hardware fixtures and uses anonymous memory.

    csc /main:ReaderTest /out:ReaderTest.exe CpuReader.cs ReaderTest.cs
    .\ReaderTest.exe
