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


if __name__ == "__main__":
    unittest.main()
