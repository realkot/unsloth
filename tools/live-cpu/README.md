# Native CPU temperature and package power for Unsloth Studio Desktop on Windows

The cd1b84586 revision keeps the last uncommitted daily totals next to SQLite in `electricity.pending` if a final write fails. The writer validates the revision and the previous commit before replay. A crash or full disk may still lose the last interval. If you see the interrupted-session warning, check the last saved timestamp. Before rolling back, allow this version to recover and quit cleanly. Keep the latest database and any pending file together. Older builds cannot replay that file.

Revision 9575e6afe keeps measured readings across short interruptions, applies observed tariff boundaries, and preserves new account activity after a clock rollback. Archive summaries and exports request totals only. Detailed activity loads when a day is expanded. Reapply accepts each reviewed previous file only on its original path and version.

Revision 4bfb41559 stages each meter poll before publishing its results and retains measured CPU and GPU samples across short read failures. The graph uses the GPU clock for integration. Cold reads of a managed account's old history run outside the sampling lock. An unreadable archive summary stays on disk. CSV exports with damaged days add a damaged column and leave unavailable measurements empty. The upgrade accepts only known module hashes for the matching release.

Revision 13effac2d protects pending totals during failed shutdown reads, retries a busy database on startup and loads detailed historical samples on demand. A warning identifies damaged days. Keep the original database and pending file together before any manual repair. The CPU and GPU load chart tooltips now show simultaneous power where available.

Desktop v0.1.943-beta adds daily measurement coverage and interpolation diagnostics to server accounting. The revision based on b5b96796e preserves activity across interrupted server sessions, separates partial measurement from interpolation, and reads fresh prices when reopening settings. The installer accepts exact earlier coverage-build modules at their original paths and rejects unrecognized edits. The first server start derives the estimate flag from archived days without changing their totals. When rolling back, keep the current database to retain subsequent samples. Replacing it with an older snapshot loses all newer records. Reapplying on v0.1.942-beta still uses its own earlier release patch. The upstream proposal reads an existing mapping and never launches a privileged process. Automatic reader startup belongs to this local Desktop fork only. Use the normal Unsloth shortcut. Enable Live monitor details, Temperature and Power. The reader must be rebuilt from the V4 source when upgrading from the temperature-only version. The CPU and GPU rows share the temperature unit, bar and thresholds. These colors are display hints, not hardware thermal limits.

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

Set the optional CPU_BUILD environment variable to an absolute path on a drive with enough free space to keep build outputs outside the default build folder. Use the same path for installation and verification. Keep the version marker, source checkout and target directory together.

After an official update, let Desktop finish updating its backend, quit from the tray and run Reapply.cmd. A changed version requires network access, build tools, disk space and a matching upstream tag. The script checks the patch against a fresh checkout, runs tests, rebuilds and checks installed backend files. Review any conflicts manually. Do not mix releases. Use --check for validation only. A missing or mismatched build reports that a rebuild is required without starting one. The patch is preflighted one file at a time. Files whose entire change is already present upstream (for example the Connected apps gear) are skipped only if the reverse patch checks cleanly. A genuine conflict stops the operation before any files are patched. Each retry uses a separate directory and preserves earlier interrupted checkouts. The source pointer changes only after a successful build.

Reapply selects a patch for the exact installed Desktop version. It does not upgrade Desktop. Keep each release tag and its matching integration commit in the local Git checkout.

| Desktop version | Patch references | Python files checked |
| --- | --- | --- |
| `0.1.944-beta` | `SERVER_944`, based on upstream commit `286bf614d873407cbeff6c5cd54a4abe1c7eedd6` | 15 |
| `0.1.943-beta` | `SERVER_BASE` and `SERVER_SOURCE` in `studio-backend-accounting-943` | 13 |
| `0.1.942-beta` | `SERVER_942` in `studio-backend-accounting-942` | 12 |

For 944, Reapply checks the local release tag and the commit of a freshly cloned checkout before applying the patch. A missing integration SHA, an unexpected base commit or an unreviewed newer release stops the operation. For a new Desktop release, review the backend file list and the release delta on a matching tree, then add a separate tag and commit pair. The build marker covers the patch, executable and Python files in the release manifest. Even `--rebuild` excludes uncommitted changes.

Earlier browser-meter releases with the original Monitor page use `BASE` and `RELEASE_SOURCE`. Versions that share `useMonitorCards` with the chat side panel use `PANEL_BASE` and `PANEL_SOURCE`. A successful patch check on a development branch does not guarantee that a future Desktop release will build.

Backups of changed files are under backups/native-*. To roll back, quit Desktop, restore the executable and each backend file from the same backup as listed below. Rename the cpu-reader directory after the helper exits to disable it. For a fully stock installation use the official matching release if previous local patches were already present.

For an isolated Windows test of aggregation, missing sensors and rediscovery, run from tools/live-cpu with the .NET Framework compiler on PATH. The test substitutes hardware fixtures and uses anonymous memory.

    csc /main:ReaderTest /out:ReaderTest.exe CpuReader.cs ReaderTest.cs
    .\ReaderTest.exe

CPU and GPU energy use the same selected window. Integration clips valid segments at the left edge, uses package sample age when available and excludes pauses. Chart reduction retains observed power and temperature extrema separately from the Wh calculation. With multiple packages, a failed package update suppresses aggregate watts while working packages still report temperature.

The optional sampled_at_ms field identifies each hardware measurement. A stable offset maps it onto the chart clock. Duplicate and out-of-order observations add no energy. Missing temperature and power readings break only the affected series. GPU identifiers are collected across the full selected window.

The dashboard and electricity meter can request up to eight seconds of GPU power history on a single NVIDIA CUDA device. A shared, short-lived reader in the existing server copies the driver readings before they expire. It stops after ten seconds without a history request. Cost, tariff schedules and statistics remain in the browser. The meter keeps its three-second cadence. The dashboard keeps its own refresh rate. To compare GPU Wh use matching windows, excluding time before the monitor opened. Other devices and unavailable driver history use the endpoint estimate.

In the integrated fork, run `node --test tools/live-cpu/test-gpu-energy.mjs` from the repository root with Node 24 to compare one-second dashboard and three-second meter polls against the analytic energy of short and repeated pulses.

Windows keeps up to 16 timestamped CPU publications (16 seconds) in the running server while a history client is active. The reader samples the existing LibreHardwareMonitor mapping and stops after ten seconds without a request. The meter and dashboard use the intermediate package readings when available. They continue to accept older endpoints. A completion inside a missing measurement interval contributes known tokens without a generation price.

## Server meter and recovery

The native shell and the Python backend must match the installed Desktop release. The first signed-in local owner session imports the browser meter once. Leave the old profile intact as a rollback source. Restoring an old executable does not copy new readings back to local storage.

Backups use file basenames. Restore the executable and the following files from the same backup relative to the installed studio/backend directory.

- main.py
- routes/system_live.py, routes/inference.py and routes/accounts.py
- routes/managed_engine_chat.py on Desktop 0.1.943-beta and 0.1.944-beta
- core/monitor_history.py and storage/monitor_history_db.py on Desktop 0.1.944-beta
- core/inference/api_monitor.py
- utils/gpu_power.py
- routes/energy.py
- utils/energy_math.py, utils/energy_service.py and utils/energy_store.py
- utils/energy_archives.py and utils/energy_usage.py

An .absent marker identifies a module added by this installation. Remove only the corresponding added module during a manual rollback. The installer rolls back file replacements if a write fails. The SQLite database in the Studio data directory is independent of the program backup. Preserve the whole energy directory with Studio stopped before a manual restoration.

The archive upgrade requires all twelve Python modules on Desktop 0.1.942-beta. An incomplete cached checkout requires a rebuild. The installer accepts the stock accounts route or an already matching copy. It rejects local edits to that route, even when a copy exists in the previous directory. On earlier browser-meter releases it leaves account management and server meter files alone.

Desktop 0.1.943-beta includes a thirteenth module, `routes/managed_engine_chat.py`, for requests sent through the managed chat engine. Its contents are part of the build marker. Rebuild a cached Desktop if this file is missing or has changed. The 0.1.942-beta marker still covers its original twelve files in the same order.

Desktop 0.1.944-beta keeps the stock managed chat route in the manifest and adds both upstream Monitor history modules. The installer checks the history files against the 944 tag or the matching build before replacing anything. A missing or locally edited one stops installation. Restore both from the same backup when rolling back. The two files are Python code. Recorded data stays in the user profile.

When upgrading from `9575e6afe`, the installer checks the managed chat route against the stock 0.1.943-beta tag or the new build. Only the six previously modified files being replaced (`main.py`, `routes/inference.py`, `core/inference/api_monitor.py` and the three `utils/energy_{math,service,usage}.py` modules) have additional path-specific checksums for this revision. A missing or locally edited chat route stops installation before any files are replaced. Include the backed-up `managed_engine_chat.py` when restoring this release.

Before upgrading, keep a separate copy of the energy directory with Desktop fully closed. The new meter registers historical data as account archives and keeps live readings separately. Older builds cannot display the new archive and usage data. Restoring a pre-upgrade database replaces later readings and settings. Preserve the newer directory separately before reverting.

The electricity card uses the backend session. The monitor charts still show the selected viewing window. A tray session continues to account for the whole machine while the backend runs. A full quit ends the session. See [the electricity guide](../../studio/frontend/src/features/monitor/electricity.md) for storage, tariffs, old clients and measurement boundaries.
