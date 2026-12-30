import ast
import hashlib
import sys
import shutil
import subprocess
import os
import re
import time
from pathlib import Path

root = Path(os.environ.get("CPU_REPO", Path(__file__).resolve().parents[2]))
home = Path.home() / ".unsloth/studio"
studio = home / "unsloth_studio/Lib/site-packages/studio"
app = Path(os.environ["LOCALAPPDATA"]) / "Unsloth Studio (Desktop)/unsloth-studio.exe"
package = Path(os.environ["CPU_BUILD"])
helper = home / "cpu-reader"


def ver(path):
    return subprocess.check_output(
        [
            "powershell.exe",
            "-NoProfile",
            "-Command",
            "(Get-Item -LiteralPath $env:CHECK_EXE).VersionInfo.ProductVersion",
        ],
        env=dict(os.environ, CHECK_EXE=str(path)),
        text=True,
    ).strip()


def norm(b):
    return b.replace(b"\r\n", b"\n")


LEGACY_BACKEND = (
    "main.py", "routes/system_live.py", "routes/inference.py",
    "core/inference/api_monitor.py", "utils/gpu_power.py",
)
SERVER_ADDITIONS = (
    "routes/energy.py", "utils/energy_math.py", "utils/energy_store.py",
    "utils/energy_service.py", "utils/energy_archives.py", "utils/energy_usage.py",
)
NEW_BACKEND = ("utils/gpu_power.py", *SERVER_ADDITIONS)
BACKEND_942 = (*LEGACY_BACKEND, "routes/accounts.py", *SERVER_ADDITIONS)
BACKEND = (*BACKEND_942, "routes/managed_engine_chat.py")
BACKEND_944 = (*BACKEND, "core/monitor_history.py", "storage/monitor_history_db.py")
STOCK_944 = "286bf614d873407cbeff6c5cd54a4abe1c7eedd6"


def backend_modules(tag):
    """Keep the original file order for previously published build markers."""
    if tag == "v0.1.944-beta":
        return BACKEND_944
    if tag == "v0.1.943-beta":
        return BACKEND
    if tag == "v0.1.942-beta":
        return BACKEND_942
    match = re.match(r"^v([0-9]+)\.([0-9]+)\.([0-9]+)", tag)
    if match and tuple(map(int, match.groups())) >= (0, 1, 942):
        raise RuntimeError("Unsupported Desktop release: " + tag)
    return LEGACY_BACKEND


def verify_944_base(checkout, ref):
    commit = subprocess.check_output(
        ["git", "rev-parse", "--verify", ref + "^{commit}"], cwd=checkout,
    ).decode("ascii").strip()
    if commit != STOCK_944:
        raise RuntimeError("Unexpected Desktop base for v0.1.944-beta: " + commit)


def server_release(tag):
    return backend_modules(tag) != LEGACY_BACKEND


def backend_identity(src, modules=BACKEND):
    """Include the actual Python files, even when reusing an existing Desktop EXE."""
    digest = hashlib.sha256()
    for name in modules:
        file = src / "studio/backend" / name
        digest.update(name.encode() + b"\0" + hashlib.sha256(norm(file.read_bytes())).digest())
    return digest.digest()


def build_identity(binary, tag, patch):
    digest = hashlib.sha256(tag.encode() + patch)
    with binary.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def known_power_backend(release, name, data):
    if release == "0.1.944-beta":
        # Only the four modules superseded by the compact meter on top of d3dd9192e.
        previous = {
            "routes/energy.py": "5eabce02aa73520ad5b86bf55339ae50aa8d11f4e416b55890013810e634ccbe",
            "utils/energy_archives.py": "4ccb41fc96376b01f52a56a64e957b7cce20b43290bffaf8c78e14070d989150",
            "utils/energy_service.py": "a309827f90062a512f656b0e4638bbbb1e5331299db2b29c25b068712bf76b02",
            "utils/energy_store.py": "894f5658b49d5fd94e9fcc5cb0bdb2cb9c830a0bc098046c58a57a11d6b3a91d",
        }
        return hashlib.sha256(norm(data)).hexdigest() == previous.get(name)
    if release == "0.1.943-beta":
        # The installed coverage build can be upgraded in place. Reject local edits.
        coverage = {
            "core/inference/api_monitor.py": "3b1392ffa0dc620180fc0cba189aff61dae69f08e5c8f627511462daa0b5de90",
            "utils/energy_archives.py": "9e588d0cc2487e2dc41a65a5ab91487edd48b628ef0d87d906065fd8cb15da29",
            "utils/energy_math.py": "1047a5886f3365d6ea0cc296d8dcbbd6094a53f2799ce8bb4b8bbf4c4c3835e3",
            "utils/energy_service.py": "575b9e04a771e4087e9a47b930e9b897b9eb945195279d488fe97bde494bacf9",
            "utils/energy_store.py": "af7f2346f773688bafca2c08d9d6954cb8bfb6d41e1de182b2f0cdcfa80b9cf3",
            "utils/energy_usage.py": "f8dec2b31f6082233f6f05976bfba434588446feb4d24478fab060b4207c4b07",
        }
        # Keep both the coverage and pre-recovery Desktop builds upgradeable.
        previous = {
            "core/inference/api_monitor.py": "042f5e236aa94c4de9f3ceec3e6e8c8d832917fb17ba77aacaf7d676cc664f52",
            "utils/energy_archives.py": "faa246078e324cba7d40a189a01a545b7d02551f5adf38702143b78832d24341",
            "utils/energy_math.py": "da6c71afa2c0863269bdba76ef53cb40bf6c70186df873db90aeb8bdb484ac76",
            "utils/energy_service.py": "1c6528111068d523524b2fa0a6e52335a45ee66c1e5c0529fb552710bfa8aec4",
            "utils/energy_store.py": "793ec56c10a84f2d835b2216c6e5f687272fa8407b4dc76e785ce2a094ff494d",
            "utils/energy_usage.py": "c5eb87ed00f00c53dd83a1500a61dd9ea7647d39048bc7d728fa817d10d5f4f3",
        }
        recovery = {
            "core/inference/api_monitor.py": "4f5e8cbc837f694a34cec9db1f141764a657b42d362f53527c42e521de91dfb1",
            "routes/energy.py": "e7e3a19ea8ff94af921670442047b08f856a2e97c89aefbc3d0fb4833729ab7e",
            "utils/energy_math.py": "75aaffd3473be622d9b8221d27f5836a7e1e0279d00e5eb470cc89c14b7fe4ba",
            "utils/energy_service.py": "362bcd4865d0e386ffefcfbb92a59eef88d260c7de98d5efef276b440c604fdb",
            "utils/energy_store.py": "faa44fb547c6f46d0faf169d6548b3ae78579d4664cab2bb0ba9c3c98830c112",
            "utils/energy_usage.py": "56c11148429d1f17d8a54e216bee647fac0b97dbdfa9f4a6c4502de0ef44fb43",
        }
        before_atomic_poll = {
            "routes/energy.py": "4b2d96c5c72b2085625b1b81ee381e13c98ce601b0c0c42cd8b72e5ef214285a",
            "routes/system_live.py": "84dc8845ccd0a89b0db1e17dc514064cf2c705fc2fb583919228c5cc68fc7894",
            "utils/energy_archives.py": "756a7f5aeb0ef2863c5374ed7fb25abca437a22d0c56557042db1f76dc25604c",
            "utils/energy_math.py": "3a8db4d54175552bfcf9bdcfe53476cf20be487d9bf66d63c6a648677f8bb4c0",
            "utils/energy_service.py": "2ccd750ac3a2d4752ca423acba4f19cb64dbe94367b3eba8c5480ca2ee2fd98d",
            "utils/energy_store.py": "05ea9f75dfa4b5f9af2402a25cddebf175b344d7e8dc19dc70a89886679b242b",
            "utils/energy_usage.py": "565e8da7bdc200e7352603076e507e5ba6f1316c6b13e433f9b14ec51b2025a5",
            "utils/gpu_power.py": "ae8de081f930342713fc69b6f243e720ac6de5be3f8bb3c65acda37d1aaf63be",
        }
        before_clock_and_archive = {
            "routes/energy.py": "b9dbe3bfb83daa4ee5b277101ea6da43d66f0fea10f4eb24f9f223ddda2a9ac7",
            "utils/energy_archives.py": "f7eaaa7ecae8e2508157115e7e496e4b15486c15add00acfca0a6d7d66ea9bd6",
            "utils/energy_math.py": "0eb81cd7e08a050101f416c17c611acc7ca917aca0200cc2d1ee864b1c770977",
            "utils/energy_service.py": "0a4c8c037f6f91ce5299c515c8824aed0b3393f0d128fe6fb70e86ccaeb9c786",
            "utils/energy_store.py": "4220f770d3a889c1b21cbb5412bcb2c9c0db639a2f5a6df8dd9011555f89b344",
            "utils/energy_usage.py": "8d3100d624400ee8436cb4743e81775db6370d7765754a55e8080914bd9ed970",
            "utils/gpu_power.py": "e15ef34d829739566de37a8aa73da451b0a15df28c512407e76537cea12d4cda",
        }
        # 9575e6afe shipped the stock managed chat route. Check that route
        # against the release tag, never against a local backup or this list.
        before_managed_chat = {
            "main.py": "7b59b9840d0b19a1c868e620153a3a4a8112fd39afd7e0cc4614ccc42abe7934",
            "routes/inference.py": "17ee96212ca72d4919bf99462d097caa94d01ba1ce488cbbc75ef34b61af3352",
            "core/inference/api_monitor.py": "f97aeeb827bf776f8261bcbfb057af20260d6c8d7b44a556cabcdd7d89fb81f7",
            "utils/energy_math.py": "e6efd8d2fb897bf3aeda59706d29efc24b239e95f9577bc827be3ca9a71b2c12",
            "utils/energy_service.py": "50da6cd6e49ae5f36bd07846bb9ad14020735ba77b0e3ff4fd9f5ad65930b6e4",
            "utils/energy_usage.py": "5fdfaacdead5efa71fb834ff33b6e6dc43837c21c9a9ee229b29406be99db324",
        }
        digest = hashlib.sha256(norm(data)).hexdigest()
        return digest in (
            coverage.get(name), previous.get(name), recovery.get(name), before_atomic_poll.get(name),
            before_clock_and_archive.get(name), before_managed_chat.get(name),
        )
    if release == "0.1.942-beta":
        # Accept only reviewed 942 modules at their original paths.
        previous = {
            "routes/energy.py": "6ceb4467fb79f00df1488c0a3c82db262c73b72135d71357cf51ff334b8f17d6",
            "utils/energy_service.py": "d5a595fed7fb3989cb7152f87826690ddb115899136a4638239fc90d073c90d7",
        }
        settled = {
            "main.py": "9c6484239a25fcd62f8adfc92df6f2d8b6068350e0f4ca0b146dee7627d652ba",
            "routes/system_live.py": "817511c10f09516a22954e376fa9f0d379e3b7128a7349181feba3743d32dfa2",
            "utils/gpu_power.py": "e179e86a182c7843a873807a5801d134819466969e917740c765ee6e75f9efe5",
            "routes/energy.py": "e9525f6e2c275048a281874e77a39f246df91243d9fa695e2246df07492af18e",
            "utils/energy_math.py": "bfbab5321ad1a6de0f68ffa687c3c7f30133995ccfd46204cd841cf7686fe0ca",
            "utils/energy_store.py": "8a6ffedbed68f276eee7117f8f3adb14b3c073a46f129f327a1e52e51153ceed",
            "utils/energy_service.py": "075f480565eebb54016f477e7b9bb7606f9a6cc2ab699f2b3c4a9c2f2fe430cf",
        }
        desktop_27686 = {
            "utils/energy_math.py": "f7c31ffdf05198df05097bcb08a21635dfe3e1750ff41c80b89170382b59fbc5",
            "utils/energy_store.py": "1269197b1c5252091a139e34834da1a98b9812b6e6d9a6e3767a721e60f0c8d3",
            "utils/energy_service.py": "b1db071f36119e50a46080b7394797bcd28dcf2da34706af715a5a724deae9ea",
        }
        # Last 942 Desktop build before per-account archives (14ead442).
        before_archives = {
            "main.py": "bfe9489483a22e4a84224ab23a29edbccbefacb216245bd15978b200d85b8c4b",
            "core/inference/api_monitor.py": "70153ff9274273f6a38a8a277b065203aa1014466ad666c163243ed3a3949fb4",
            "routes/energy.py": "ffcfbba49e92e7894e7373c3ac641c01e1d217496b7110cd52d47a8de512fba8",
            "utils/energy_math.py": "49614eb34293998125f7102166cef0b36fe6c89301141b19534ab22e3897f153",
            "utils/energy_store.py": "910eb5ee4eaf4abedf7d02d78b3ce3e65d08403d0329f702a7581502ecc741c3",
            "utils/energy_service.py": "18e7c43bb96279ae8aa26f47cd83e344eebb570f068a44068b286926402898bf",
        }
        # Exact modules in the last Desktop build before diagnostics (05c7343ab).
        before_diagnostics = {
            "core/inference/api_monitor.py": "1d56ac126f1c51544aac0cebae42cdb1bb67d7835044dc5d1a029e0e255d07ac",
            "routes/energy.py": "6d169f4f3ffd837167507ba2e92e35ef480e09b40bb8e56d069f1f77fb779a00",
            "utils/energy_usage.py": "22769595f4344af7d5f08f6ecee9c4e46a6989dbfb0f0efe2b4a842e634c6079",
            "utils/energy_math.py": "14a4f11a562e9be5d3031b338e6c24ea8e0ebf24429d32a68f1db6b6d6677205",
            "utils/energy_store.py": "d7b946052523ef20376dc30fe71fa05dbd47fc96e60d2591a7a3766e0517b5ff",
            "utils/energy_service.py": "3bec4ff3c09faff8888a1b7dad529718d49e6b8715b181f9e4bb1dab812c567b",
        }
        return hashlib.sha256(norm(data)).hexdigest() in (
            # Exact service shipped with the diagnostics update (6c8d2ff31).
            {"utils/energy_service.py": "623d8d21ca66bf8580a4266cca2506862db1b26bf02c7dc36e0ad02bff3e53ba"}.get(name),
            before_diagnostics.get(name),
            previous.get(name), settled.get(name), desktop_27686.get(name), before_archives.get(name),
        )
    # Only the two files replaced by the CPU history update on this release.
    previous = {
        "main.py": "8a561d10ebb71d1d07917aea2cf4f4d7426655218f6a2f06456c6b278202e3df",
        "routes/system_live.py": "a5b00232417d17e89e95fb561963e4e387f693a4b5dd8b7a293bed7d71e82f24",
    }
    return release == "0.1.941-beta" and hashlib.sha256(norm(data)).hexdigest() == previous.get(name)


def install():
    built = package / "target/release/unsloth-studio.exe"
    release = ver(app)
    if release != ver(built) or release != os.environ["CPU_VERSION"]:
        raise RuntimeError("Build does not match installed release")
    if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+(?:-[a-zA-Z0-9.-]+)?", release):
        raise RuntimeError("Unexpected Desktop version")
    tag = "v" + release
    modules = backend_modules(tag)
    server = modules != LEGACY_BACKEND
    original_repo = Path(os.environ.get("CPU_ORIGINAL_REPO", root))
    if tag == "v0.1.944-beta":
        verify_944_base(original_repo, tag)
    before = {app: app.read_bytes()}
    changes = {app: built} if before[app] != built.read_bytes() else {}
    for rel in modules:
        target = studio / "backend" / rel
        src = root / "studio/backend" / rel
        if not src.is_file() or src.is_symlink():
            raise RuntimeError("Missing or linked build file: " + rel)
        if target.is_symlink():
            raise RuntimeError("Unexpected local changes: " + rel)
        ast.parse(src.read_bytes())
        current = target.read_bytes() if target.exists() else None
        before[target] = current
        if rel in NEW_BACKEND:
            if current is None:
                changes[target] = src
            elif norm(current) != norm(src.read_bytes()):
                if not known_power_backend(release, rel, current):
                    raise RuntimeError("Unexpected local changes: " + rel)
                changes[target] = src
            continue
        if current is None:
            raise RuntimeError("Missing installation file: " + rel)
        if norm(current) != norm(src.read_bytes()):
            changes[target] = src
            original = subprocess.check_output(
                ["git", "-C", str(original_repo), "show", "v" + release + ":studio/backend/" + rel]
            )
            if norm(current) != norm(original):
                previous = package / "previous" / target.name
                # The unversioned fallback predates server accounting and must
                # never authorize replacing an edited account-management route.
                allowed = not server and previous.exists() and previous.read_bytes() == current
                if not allowed:
                    allowed = known_power_backend(release, rel, current)
                # Known pre-history release of the meter on the 940 Desktop tag.
                if not allowed and release == "0.1.940-beta" and rel == "main.py":
                    allowed = hashlib.sha256(norm(current)).hexdigest() == (
                        "08a9daa256b7efe8b1146b747ec706d5820b75f5c6b2c01b9c9f270aac5bab19"
                    )
                if not allowed and release == "0.1.939-beta":
                    # Accept only byte-identical backend files from known prior Desktop builds.
                    for revision in (
                        "2c74eafac1a0059abb13feaa1f9b102c0080947a",
                        "6babe89d357479a1178f435840415e7d218d5e69",
                        "f4f4699276ee4e64a04119d3fb653b7d0b6e669a",
                    ):
                        known = subprocess.run(
                            ["git", "-C", str(original_repo), "show", revision + ":studio/backend/" + rel],
                            capture_output=True,
                        )
                        if known.returncode == 0 and norm(known.stdout) == norm(current):
                            allowed = True
                            break
                if not allowed:
                    raise RuntimeError("Unexpected local changes: " + rel)
    if not changes:
        print("Already applied")
        return
    if "--check" in sys.argv:
        print("Ready", list(changes))
        return
    if (
        "unsloth-studio.exe"
        in subprocess.check_output(
            ["tasklist", "/FI", "IMAGENAME eq unsloth-studio.exe", "/FO", "CSV"],
            encoding="oem",
            errors="replace",
        ).lower()
    ):
        raise RuntimeError("Quit Unsloth from its tray first")
    if not (helper / "CpuReader.exe").is_file():
        raise RuntimeError("CPU reader missing")
    backup = (
        package.parent / "backups" / ("native-" + release + "-" + time.strftime("%Y%m%d-%H%M%S"))
    )
    backup.mkdir(parents=True)
    for dst, snapshot in before.items():
        # A file created or edited after preflight is not a trusted original.
        if dst.is_symlink() or (snapshot is None and dst.exists()):
            raise RuntimeError("Installation changed: " + dst.name)
        if snapshot is None:
            (backup / (dst.name + ".absent")).touch()
        else:
            saved = backup / dst.name
            shutil.copy2(dst, saved)
            if saved.read_bytes() != snapshot:
                raise RuntimeError("Installation changed: " + dst.name)
    apply_files(changes, backup)
    print("Installed", release, "backups", backup)


def apply_files(changes, backup):
    done = []
    try:
        for dst, src in changes.items():
            tmp = dst.with_suffix(dst.suffix + ".lhm-new")
            original = backup / dst.name
            if not original.exists():
                if not (backup / (dst.name + ".absent")).exists():
                    raise RuntimeError("Missing rollback data")
                with dst.open("xb") as out:
                    done.append(dst)
                    out.write(src.read_bytes())
            else:
                if dst.read_bytes() != original.read_bytes():
                    raise RuntimeError("Installation changed")
                with tmp.open("xb") as out:
                    try:
                        out.write(src.read_bytes())
                    except BaseException:
                        out.close()
                        tmp.unlink()
                        raise
                try:
                    os.replace(tmp, dst)
                finally:
                    tmp.unlink(missing_ok=True)
                done.append(dst)
            if dst.read_bytes() != src.read_bytes():
                raise RuntimeError("Verification failed: " + dst.name)
    except BaseException:
        for dst in reversed(done):
            original = backup / dst.name
            if original.exists():
                shutil.copy2(original, dst)
            else:
                dst.unlink(missing_ok=True)
        raise


if __name__ == "__main__":
    install()
