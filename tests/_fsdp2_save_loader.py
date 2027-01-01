# SPDX-License-Identifier: AGPL-3.0-only
# Copyright 2026-present the Unsloth AI Inc. team. All rights reserved.

import importlib.util
import sys
import types
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]


def _load(name):
    path = _ROOT / "unsloth" / "models" / f"{name}.py"
    # Resolve sibling imports (tp_native) without running unsloth's GPU initializer.
    package = "_fsdp2_save_test_models"
    if package not in sys.modules:
        models = types.ModuleType(package)
        models.__path__ = [str(path.parent)]
        sys.modules[package] = models
    spec = importlib.util.spec_from_file_location(f"{package}.{name}", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module
