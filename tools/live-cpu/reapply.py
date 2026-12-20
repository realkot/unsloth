"""Reapply the native monitor after an official Windows Desktop update."""

import os
import re
import subprocess
import sys
import json
from pathlib import Path
from importlib.metadata import version

here = Path(__file__).resolve().parent
repo = here.parents[1]
build = repo.parent / "build"
os.environ["CPU_BUILD"] = str(build)
from install_cpu import app, ver, helper


def run(cwd, *args, **kwargs):
    subprocess.run(args, cwd=cwd, check=True, **kwargs)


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
    if (
        "--rebuild" in sys.argv
        or not binary.exists()
        or ver(binary) != release
        or (tag != base and not marker.exists())
    ):
        if tag != base:
            if src.exists():
                raise RuntimeError(
                    "Preserve and move the previous source directory before rebuilding: " + str(src)
                )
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
            patch = subprocess.check_output(
                ["git", "diff", base, "HEAD", "--", "studio/backend", "studio/frontend"], cwd=repo
            )
            if not patch:
                raise RuntimeError("Missing monitor changes")
            run(src, "git", "apply", "--check", "-", input=patch)
            run(src, "git", "apply", "-", input=patch)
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
            "tests/monitor-details.test.ts",
            *sorted((front / "tests").glob("floating-monitor*.test.ts")),
        )
        run(front, "node", npm, "run", "build")
        run(src / "studio/src-tauri", "cargo", "build", "--locked", "--release", "-j", "10")
        marker.write_text(release)
    os.environ["CPU_REPO"] = str(src)
    run(repo, sys.executable, "-B", here / "test_cpu.py")
    run(repo, sys.executable, "-B", here / "install_cpu.py", *sys.argv[1:])


if __name__ == "__main__":
    main()
