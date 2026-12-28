import ast
import hashlib
import sys
import shutil
import subprocess
import os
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


NEW_BACKEND = ("utils/gpu_power.py", "routes/energy.py", "utils/energy_math.py",
               "utils/energy_store.py", "utils/energy_service.py")
BACKEND = ("main.py", "routes/system_live.py", "routes/inference.py", "core/inference/api_monitor.py",
           *NEW_BACKEND)


def backend_identity(src):
    """Include the actual Python files, even when reusing an existing Desktop EXE."""
    digest = hashlib.sha256()
    for name in BACKEND:
        file = src / "studio/backend" / name
        if not file.exists() and name in NEW_BACKEND[1:] and not (src / "studio/backend/routes/energy.py").exists():
            continue  # Older browser-meter releases.
        digest.update(name.encode() + b"\0" + hashlib.sha256(norm(file.read_bytes())).digest())
    return digest.digest()


def build_identity(binary, tag, patch):
    digest = hashlib.sha256(tag.encode() + patch)
    with binary.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def known_power_backend(release, name, data):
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
        return hashlib.sha256(norm(data)).hexdigest() in (
            previous.get(name), settled.get(name), desktop_27686.get(name),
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
    original_repo = Path(os.environ.get("CPU_ORIGINAL_REPO", root))
    files = {app: built}
    changes = {app: built} if app.read_bytes() != built.read_bytes() else {}
    for rel in BACKEND:
        target = studio / "backend" / rel
        src = root / "studio/backend" / rel
        if rel in NEW_BACKEND[1:] and not (root / "studio/backend/routes/energy.py").exists():
            continue
        ast.parse(src.read_bytes())
        if rel in NEW_BACKEND:
            if target.is_symlink():
                raise RuntimeError("Unexpected local changes: " + rel)
            if not target.exists():
                changes[target] = src
            elif norm(target.read_bytes()) != norm(src.read_bytes()):
                if not known_power_backend(release, rel, target.read_bytes()):
                    raise RuntimeError("Unexpected local changes: " + rel)
                changes[target] = src
            files[target] = src
            continue
        if norm(target.read_bytes()) != norm(src.read_bytes()):
            changes[target] = src
            original = subprocess.check_output(
                ["git", "-C", str(original_repo), "show", "v" + release + ":studio/backend/" + rel]
            )
            if norm(target.read_bytes()) != norm(original):
                previous = package / "previous" / target.name
                allowed = previous.exists() and previous.read_bytes() == target.read_bytes()
                if not allowed:
                    allowed = known_power_backend(release, rel, target.read_bytes())
                # Known pre-history release of the meter on the 940 Desktop tag.
                if not allowed and release == "0.1.940-beta" and rel == "main.py":
                    allowed = hashlib.sha256(norm(target.read_bytes())).hexdigest() == (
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
                        if known.returncode == 0 and norm(known.stdout) == norm(target.read_bytes()):
                            allowed = True
                            break
                if not allowed:
                    raise RuntimeError("Unexpected local changes: " + rel)
        files[target] = src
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
    for dst in files:
        if dst.exists():
            shutil.copy2(dst, backup / dst.name)
        elif dst in {studio / "backend" / name for name in NEW_BACKEND}:
            (backup / (dst.name + ".absent")).touch()
        else:
            raise RuntimeError("Missing installation file: " + dst.name)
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
