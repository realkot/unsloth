"""Check Desktop reapplication using only temporary fixture files."""
import os
import tempfile
import unittest
from pathlib import Path

import install_cpu


class Reapply(unittest.TestCase):
    def test_server_cache_includes_all_backend_modules(self):
        import reapply

        with tempfile.TemporaryDirectory(dir=os.environ["CPU_BUILD"]) as temp:
            root = Path(temp)
            self.assertTrue(reapply.server_release("v0.1.942-beta"))
            self.assertFalse(reapply.server_release("v0.1.941-beta"))
            for name in install_cpu.BACKEND:
                path = root / "studio/backend" / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(b"old")
            before = install_cpu.backend_identity(root)
            for name in install_cpu.NEW_BACKEND:
                path = root / "studio/backend" / name
                path.write_bytes(b"change")
                self.assertNotEqual(before, install_cpu.backend_identity(root))
                path.write_bytes(b"old")

    def test_rollback_all_new_modules(self):
        with tempfile.TemporaryDirectory(dir=os.environ["CPU_BUILD"]) as temp:
            root = Path(temp)
            backup = root / "backup"
            backup.mkdir()
            src = root / "fixture"
            src.write_bytes(b"new")
            additions = {root / Path(n).name: src for n in install_cpu.NEW_BACKEND}
            for dst in additions:
                (backup / (dst.name + ".absent")).touch()
            with self.assertRaises(RuntimeError):
                install_cpu.apply_files({**additions, root / "unknown": src}, backup)
            self.assertFalse(any(f.exists() for f in additions))


    def test_previous_941_backend_only_accepts_the_exact_reviewed_file(self):
        for name in ("main.py", "routes/system_live.py"):
            data = b"unexpected edits"
            self.assertFalse(install_cpu.known_power_backend("0.1.941-beta", name, data))
        self.assertFalse(install_cpu.known_power_backend("0.1.940-beta", "main.py", b"unrelated"))

    def test_942_replacement_matches_only_the_reviewed_module(self):
        import subprocess

        release = "a41295b34ed16be7a94fe846ae244b0ddb5b8f8b"
        repo = Path(__file__).resolve().parents[2]
        for module in ("energy_math", "energy_store", "energy_service"):
            name = f"utils/{module}.py"
            original = subprocess.check_output(
                ["git", "show", f"{release}:studio/backend/{name}"], cwd=repo,
            )
            accepted = install_cpu.known_power_backend
            self.assertTrue(accepted("0.1.942-beta", name, original), name)
            self.assertFalse(accepted("0.1.942-beta", name, original + b"# edit"))
            self.assertFalse(accepted("0.1.942-beta", "routes/energy.py", original))
            self.assertFalse(accepted("0.1.941-beta", name, original))

    def test_reject_edits_to_server_modules(self):
        for name in install_cpu.NEW_BACKEND:
            self.assertFalse(install_cpu.known_power_backend("0.1.942-beta", name, b"edited"))

    def test_driver_module_is_rolled_back_and_never_replaces_an_unknown_file(self):
        with tempfile.TemporaryDirectory(dir=os.environ["CPU_BUILD"]) as temp:
            root = Path(temp)
            backup = root / "backup"
            backup.mkdir()
            new = root / "gpu_power.py"
            (backup / "gpu_power.py.absent").touch()
            src = root / "new"
            src.write_bytes(b"added")
            main = root / "main.py"
            main.write_bytes(b"old")
            (backup / main.name).write_bytes(b"old")
            with self.assertRaises(RuntimeError):
                install_cpu.apply_files({main: src, new: src, root / "unknown": src}, backup)
            self.assertEqual(main.read_bytes(), b"old")
            self.assertFalse(new.exists())
            new.write_bytes(b"other")
            with self.assertRaises(FileExistsError):
                install_cpu.apply_files({new: src}, backup)
            self.assertEqual(new.read_bytes(), b"other")

    def test_build_identity_changes_with_patch_and_executable(self):
        with tempfile.TemporaryDirectory(dir=os.environ["CPU_BUILD"]) as temp:
            path = Path(temp) / "fixture"
            path.write_bytes(b"first build")
            self.assertTrue(hasattr(install_cpu, "build_identity"))
            tag = install_cpu.build_identity(path, "v1", b"first patch")
            self.assertNotEqual(tag, install_cpu.build_identity(path, "v1", b"new patch"))
            self.assertNotEqual(tag, install_cpu.build_identity(path, "v2", b"first patch"))
            path.write_bytes(b"different build")
            self.assertNotEqual(tag, install_cpu.build_identity(path, "v1", b"first patch"))


    def test_patch_skips_only_identical_upstream_changes(self):
        import subprocess
        import reapply

        with tempfile.TemporaryDirectory(dir=os.environ["CPU_BUILD"]) as temp:
            root = Path(temp)
            def git(*args):
                return subprocess.check_output(["git", *args], cwd=root)

            git("init", "--quiet")
            git("config", "core.autocrlf", "false")
            for name in ("gear", "meter"):
                (root / name).write_bytes(b"old\n")
            git("add", ".")
            base = git("write-tree").decode().strip()
            for name in ("gear", "meter"):
                (root / name).write_bytes(b"new\n")
            patch = git("diff", "--binary", base)
            (root / "meter").write_bytes(b"old\n")
            reapply.apply_patch(root, patch)
            self.assertEqual((root / "meter").read_bytes(), b"new\n")
            reapply.apply_patch(root, patch)
            (root / "gear").write_bytes(b"unexpected\n")
            (root / "meter").write_bytes(b"old\n")
            with self.assertRaises(RuntimeError):
                reapply.apply_patch(root, patch)
            self.assertEqual((root / "meter").read_bytes(), b"old\n")


    def test_check_does_not_start_a_build_or_touch_another_checkout(self):
        import reapply
        from unittest.mock import patch

        with tempfile.TemporaryDirectory(dir=os.environ["CPU_BUILD"]) as temp:
            root = Path(temp)
            (root / "CpuReader.exe").touch()
            with (
                patch.object(reapply, "build", root),
                patch.object(reapply, "helper", root),
                patch.object(reapply, "ver", return_value="0.1.939-beta"),
                patch.object(reapply.sys, "argv", ["reapply.py", "--check"]),
                patch.object(reapply, "run") as run,
                patch.object(reapply, "version", return_value="1"),
                patch.object(reapply.subprocess, "check_output", return_value=b"fixture"),
            ):
                with self.assertRaisesRegex(RuntimeError, "rebuild required"):
                    reapply.main()
                run.assert_not_called()
                self.assertEqual(list(root.iterdir()), [root / "CpuReader.exe"])

    def test_patch_uses_a_release_snapshot_even_after_an_upstream_merge(self):
        import subprocess
        import reapply
        from unittest.mock import patch

        with tempfile.TemporaryDirectory(dir=os.environ["CPU_BUILD"]) as temp:
            root = Path(temp)
            def git(*args):
                return subprocess.check_output(["git", *args], cwd=root)

            git("init", "--quiet")
            git("config", "core.autocrlf", "false")
            folder = root / "studio/backend"
            folder.mkdir(parents=True)
            file = folder / "main.py"
            file.write_bytes(b"old\n")
            git("add", ".")
            base = git("write-tree").decode().strip()
            file.write_bytes(b"patch\n")
            git("add", ".")
            fixed = git("write-tree").decode().strip()
            file.write_bytes(b"unrelated upstream changes\n")
            with patch.object(reapply, "repo", root):
                patch_data = reapply.release_patch(base, fixed)
            self.assertIn(b"+patch", patch_data)
            self.assertNotIn(b"unrelated", patch_data)

    def test_patch_tracks_the_monitor_layout_in_the_target_release(self):
        import reapply
        from unittest.mock import patch

        with tempfile.TemporaryDirectory(dir=os.environ["CPU_BUILD"]) as temp:
            root = Path(temp)
            page = root / "studio/frontend/src/features/monitor/monitor-page.tsx"
            page.parent.mkdir(parents=True)
            with patch.object(reapply, "release_patch", side_effect=[b"old", b"new", b"base"]) as diff:
                page.write_bytes(b"export function MonitorPage() {}\r\n")
                self.assertEqual(reapply.patch_for_source(root, "v0.1.940-beta"), b"old")
                diff.assert_called_with()
                page.write_bytes(b"export function useMonitorCards(view, paused) {}\r\n")
                self.assertEqual(reapply.patch_for_source(root, "vNext"), b"new")
                diff.assert_called_with(reapply.PANEL_BASE, reapply.PANEL_SOURCE)
                self.assertEqual(reapply.patch_for_source(root, reapply.BASE), b"base")
                diff.assert_called_with()

    def test_interrupted_rebuild_does_not_block_retry_or_reuse_foreign_files(self):
        import reapply
        from unittest.mock import patch

        with tempfile.TemporaryDirectory(dir=os.environ["CPU_BUILD"]) as temp:
            root = Path(temp)
            tag = "v0.1.940-beta"
            (root / "CpuReader.exe").touch()
            clones = []

            def simulate(cwd, *args, **kwargs):
                if args[:2] == ("git", "clone"):
                    path = Path(args[-1])
                    path.mkdir(parents=True)
                    clones.append(path)
                    (path / "local-copy").write_text("keep")
                else:
                    raise RuntimeError("interrupted build")

            with (
                patch.object(reapply, "build", root),
                patch.object(reapply, "helper", root),
                patch.object(reapply, "ver", return_value=tag[1:]),
                patch.object(reapply, "run", side_effect=simulate),
                patch.object(reapply, "apply_patch"),
                patch.object(reapply.subprocess, "check_output", return_value=b"fixture"),
                patch.object(reapply, "version", return_value="1"),
            ):
                for _ in range(2):
                    with self.assertRaisesRegex(RuntimeError, "interrupted build"):
                        reapply.main()
                self.assertEqual(len(set(clones)), 2)
                self.assertEqual((clones[0] / "local-copy").read_text(), "keep")


if __name__ == "__main__":
    unittest.main()
