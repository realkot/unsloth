import ast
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


def install():
    built = package / "target/release/unsloth-studio.exe"
    release = ver(app)
    if release != ver(built) or release != os.environ["CPU_VERSION"]:
        raise RuntimeError("Build does not match installed release")
    files = {app: built}
    for rel in ["main.py", "routes/system_live.py"]:
        target = studio / "backend" / rel
        src = root / "studio/backend" / rel
        ast.parse(src.read_bytes())
        if norm(target.read_bytes()) != norm(src.read_bytes()):
            original = subprocess.check_output(
                ["git", "-C", str(root), "show", "v" + release + ":studio/backend/" + rel]
            )
            if norm(target.read_bytes()) != norm(original):
                previous = package / "previous" / target.name
                if not previous.exists() or previous.read_bytes() != target.read_bytes():
                    raise RuntimeError("Unexpected local changes: " + rel)
        files[target] = src
    changes = {p: s for p, s in files.items() if p.read_bytes() != s.read_bytes()}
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
    for dst in changes:
        shutil.copy2(dst, backup / dst.name)
    done = []
    try:
        for dst, src in changes.items():
            tmp = dst.with_suffix(dst.suffix + ".lhm-new")
            shutil.copyfile(src, tmp)
            if dst.read_bytes() != (backup / dst.name).read_bytes():
                raise RuntimeError("Installation changed")
            os.replace(tmp, dst)
            done.append(dst)
    except BaseException:
        for dst in done:
            shutil.copy2(backup / dst.name, dst)
        raise
    print("Installed", release, "backups", backup)


if __name__ == "__main__":
    install()
