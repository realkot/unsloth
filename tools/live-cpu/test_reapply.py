"""Check Desktop reapplication using only temporary fixture files."""
import os
import tempfile
import unittest
from pathlib import Path

import install_cpu


class Reapply(unittest.TestCase):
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
