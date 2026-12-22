"""Reapply the native monitor after an official Windows Desktop update."""

import os
import re
import subprocess
import sys
import json
import tempfile
from pathlib import Path
from importlib.metadata import version

here = Path(__file__).resolve().parent
repo = here.parents[1]
build = repo.parent / "build"
os.environ["CPU_BUILD"] = str(build)
from install_cpu import app, ver, helper, build_identity


def run(cwd, *args, **kwargs):
    subprocess.run(args, cwd=cwd, check=True, **kwargs)


def apply_patch(src, patch):
    """Check all files before writing. A backport can already be upstream."""
    pending = []
    for part in re.split(rb"(?m)(?=^diff --git )", patch):
        if not part:
            continue
        if not part.startswith(b"diff --git "):
            raise RuntimeError("Unexpected patch format")

        def check(*args):
            return subprocess.run(
                ["git", "apply", "--check", *args, "-"], cwd=src, input=part,
                capture_output=True,
            )

        forward = check()
        if forward.returncode == 0:
            pending.append(part)
        elif check("--reverse").returncode:
            raise RuntimeError(forward.stderr.decode(errors="replace").strip())
    if pending:
        changes = b"".join(pending)
        run(src, "git", "apply", "--check", "-", input=changes)
        run(src, "git", "apply", "-", input=changes)


def main():
    release = ver(app)
    if not re.fullmatch(r"\d+\.\d+\.\d+(?:-[a-zA-Z0-9.-]+)?", release):
        raise ValueError("Unexpected Desktop version")
    os.environ["CPU_VERSION"] = release
    if not (helper / "CpuReader.exe").exists():
        raise RuntimeError("Install CpuReader first")
    base = "v0.1.939-beta"
    tag = "v" + release
    binary = build / "target/release/unsloth-studio.exe"
    src = repo if tag == base else build / ("source-" + tag)
    marker = build / ("built-" + tag)
    source_pointer = build / ("built-source-" + tag)
    if tag != base and source_pointer.is_file():
        name = source_pointer.read_text().strip()
        if re.fullmatch("source-" + re.escape(tag) + "-[a-z0-9_]+", name):
            src = build / name / "checkout"
    patch = subprocess.check_output(
        ["git", "diff", "--binary", base, "--", "studio/backend", "studio/frontend", "studio/src-tauri"], cwd=repo
    )
    if not patch:
        raise RuntimeError("Missing monitor changes")
    if (
        "--rebuild" in sys.argv
        or not src.is_dir()
        or not binary.exists()
        or ver(binary) != release
        or not marker.exists()
        or marker.read_text().strip() != build_identity(binary, tag, patch)
    ):
        if tag != base:
            # A failed clone or interrupted build may contain user edits.
            # Only publish the new checkout after a successful release build.
            src = Path(tempfile.mkdtemp(prefix="source-" + tag + "-", dir=build)) / "checkout"
            run(
                build,
                "git",
                "clone",
                "--depth",
                "1",
                "--branch",
                tag,
                "https://github.com/unslothai/unsloth.git",
                src,
            )
            apply_patch(src, patch)
        os.environ.update(
            TEMP=str(build),
            TMP=str(build),
            CARGO_HOME=str(build / "cargo"),
            CARGO_TARGET_DIR=str(build / "target"),
            CARGO_PROFILE_RELEASE_OPT_LEVEL="1",
            CARGO_PROFILE_RELEASE_LTO="false",
            CARGO_PROFILE_RELEASE_CODEGEN_UNITS="64",
            CARGO_PROFILE_RELEASE_DEBUG="0",
            NODE_OPTIONS="--max-old-space-size=6144",
            npm_config_cache=str(build / "npm-cache"),
            TAURI_CONFIG=json.dumps({"version": release}),
            UNSLOTH_DESKTOP_BACKEND_VERSION=version("unsloth"),
        )
        front = src / "studio/frontend"
        npm = build / "npm11/bin/npm-cli.js"
        run(front, "node", npm, "ci", "--ignore-scripts", "--no-audit", "--no-fund")
        run(
            front,
            "node",
            "--experimental-strip-types",
            "--test",
            *sorted((front / "tests").glob("monitor-*.test.ts")),
            *sorted((front / "tests").glob("floating-monitor*.test.ts")),
        )
        run(front, "node", npm, "run", "build")
        run(src / "studio/src-tauri", "cargo", "build", "--locked", "--release", "-j", "10")
        if tag != base:
            source_pointer.write_text(src.parent.name)
        marker.write_text(build_identity(binary, tag, patch))
    os.environ["CPU_REPO"] = str(src)
    run(repo, sys.executable, "-B", here / "test_cpu.py")
    run(repo, sys.executable, "-B", here / "install_cpu.py", *sys.argv[1:])


if __name__ == "__main__":
    main()
