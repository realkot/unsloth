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
build = Path(os.environ.get("CPU_BUILD") or repo.parent / "build").resolve()
os.environ.setdefault("CPU_BUILD", str(build))
from install_cpu import (
    app, ver, helper, build_identity, backend_identity, backend_modules, server_release,
    verify_944_base,
)

# Keep the release delta independent of upstream merges on cpu-live-monitor.
# Each pair describes an upstream tree and its corresponding Desktop changes.
SERVER_942 = ("v0.1.942-beta", "dd08d34b5b4569629975670018200f81fe689539")
SERVER_944 = ("v0.1.944-beta", "6f5a53e7e1d2769692970e2522ca64edb8d14b01")
SERVER_BASE = "v0.1.943-beta"
SERVER_SOURCE = "011c48c9d203467280714691c3fee07c30db552f"
BASE = "v0.1.939-beta"
RELEASE_SOURCE = "ee3dd8404021e0dc7089fdaf1dd220ebff5fd0f7"
POWER_BASE = "9bb2741057a05ed6aa184ef46ff8948b9a454256"
POWER_SOURCE = "fd624bdb1aa3e12d49788938f69d7465a9cd559c"
HISTORY_SOURCE = "f1561678dc57902dade672685a456b667d35d40e"
REVIEW_BASE = "5bb73d90070f5bb2e5156a6757ddbc868735e0c1"
REVIEW_SOURCE = "918ab87bfeea2a13467f3239e3cca6cc6ea08619"
PANEL_BASE = "9d1e45d10c673df962682fd3bfe253c49ee0a7da"
PANEL_SOURCE = "6b793363b764a46de3e405720e109444cd4993f5"


def patch_for_source(src, tag):
    """Use the monitor structure of the release, including a cached checkout."""
    if server_release(tag):
        for base, revision in (SERVER_942, (SERVER_BASE, SERVER_SOURCE), SERVER_944):
            if tag == base:
                return release_patch(base, revision)
        raise RuntimeError("Unsupported Desktop release: " + tag)
    page = src / "studio/frontend/src/features/monitor/monitor-page.tsx"
    if tag != BASE and page.is_file() and b"export function useMonitorCards(" in page.read_bytes():
        return release_patch(PANEL_BASE, PANEL_SOURCE)
    return release_patch()


def release_patch(base=BASE, revision=RELEASE_SOURCE):
    if base == SERVER_944[0]:
        if not re.fullmatch("[0-9a-f]{40}", revision) or revision in (SERVER_SOURCE, SERVER_942[1]):
            raise RuntimeError("Desktop 944 patch is not pinned to its own revision")
        verify_944_base(repo, base)
    return subprocess.check_output(
        ["git", "diff", "--binary", base, revision, "--",
         "studio/backend", "studio/frontend", "studio/src-tauri"], cwd=repo,
    )


def install_from(src, original_repo):
    os.environ["CPU_BUILD"] = str(build)
    os.environ["CPU_REPO"] = str(src)
    os.environ["CPU_ORIGINAL_REPO"] = str(original_repo)
    run(repo, sys.executable, "-B", here / "test_cpu.py")
    run(repo, sys.executable, "-B", here / "install_cpu.py", *sys.argv[1:])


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
    if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+(?:-[a-zA-Z0-9.-]+)?", release):
        raise ValueError("Unexpected Desktop version")
    os.environ["CPU_VERSION"] = release
    if not (helper / "CpuReader.exe").exists():
        raise RuntimeError("Install CpuReader first")
    tag = "v" + release
    binary = build / "target/release/unsloth-studio.exe"
    src = build / ("source-" + tag)
    marker = build / ("built-" + tag)
    source_pointer = build / ("built-source-" + tag)
    if source_pointer.is_file():
        name = source_pointer.read_text().strip()
        if re.fullmatch("source-" + re.escape(tag) + "-[a-z0-9_]+", name):
            src = build / name / "checkout"
    patch = patch_for_source(src, tag)
    # The meter builds on either layout. Apply its patch after the monitor files exist.
    server = server_release(tag)
    power = b"" if server else release_patch(POWER_BASE, POWER_SOURCE)
    history = b"" if server else release_patch(POWER_SOURCE, HISTORY_SOURCE)
    review = b"" if server else release_patch(REVIEW_BASE, REVIEW_SOURCE)
    if not patch or (not server and not (power and history and review)):
        raise RuntimeError("Missing monitor changes")
    modules = backend_modules(tag)

    def expected_identity():
        sources = backend_identity(src, modules) if server else b""
        return build_identity(binary, tag, patch + power + history + review + sources)

    if (
        "--rebuild" in sys.argv
        or any(not (src / "studio/backend" / name).is_file() for name in modules)
        or not binary.exists()
        or ver(binary) != release
        or not marker.exists()
        or marker.read_text().strip() != expected_identity()
    ):
        if "--check" in sys.argv:
            raise RuntimeError("Desktop rebuild required. Run Reapply.cmd without --check.")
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
        if tag == SERVER_944[0]:
            verify_944_base(src, "HEAD")
        patch = patch_for_source(src, tag)
        if not patch:
            raise RuntimeError("Missing monitor changes")
        apply_patch(src, patch)
        apply_patch(src, power)
        apply_patch(src, history)
        apply_patch(src, review)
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
            NODE_PATH=str(src / "studio/frontend/node_modules"),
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
        identity = expected_identity()
        source_pointer.write_text(src.parent.name)
        marker.write_text(identity)
    install_from(src, src if (src / ".git").exists() else repo)


if __name__ == "__main__":
    main()
