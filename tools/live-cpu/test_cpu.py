from __future__ import annotations
import os
import ast
import struct
import time
import mmap
import unittest
from unittest.mock import patch
from pathlib import Path

module = ast.parse(
    (
        Path(os.environ.get("CPU_REPO", Path(__file__).parents[2]))
        / "studio/backend/routes/system_live.py"
    ).read_bytes()
)
exec(
    compile(
        ast.Module(
            [node for node in module.body if getattr(node, "name", "") == "_lhm_temperature"], []
        ),
        "system_live.py",
        "exec",
    )
)


class Samples(unittest.TestCase):
    def test_samples(self):
        with patch.object(mmap, "mmap") as m:
            for age, v, want in [
                (0, 44.31, 44.3),
                (15, 45, None),
                (-9, 55, None),
                (1, 0, None),
                (0, float("nan"), None),
                (0, 222, None),
                (1, 47, 47),
            ]:
                with self.subTest(age=age, v=v):
                    m.return_value.__enter__.return_value = struct.pack(
                        "<qd", int(time.time()) - age, v
                    )
                    self.assertEqual(_lhm_temperature(), want)

    def test_unavailable(self):
        with patch.object(mmap, "mmap", side_effect=OSError):
            self.assertIsNone(_lhm_temperature())


if __name__ == "__main__":
    unittest.main()
