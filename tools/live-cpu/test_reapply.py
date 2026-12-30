"""Check Desktop reapplication using only temporary fixture files."""
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import install_cpu


PREVIOUS_943 = "9575e6afea59dd1ab8ca96756683088ec7fc1e5d"
CHANGED_943 = (
    "main.py", "routes/inference.py", "core/inference/api_monitor.py",
    "utils/energy_math.py", "utils/energy_service.py", "utils/energy_usage.py",
)
MANAGED_CHAT = "routes/managed_engine_chat.py"
HISTORY_944 = ("core/monitor_history.py", "storage/monitor_history_db.py")


class DesktopUpgrade(unittest.TestCase):
    """Run the actual installer on a separate Studio tree and a fake executable."""

    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory(dir=os.environ["CPU_BUILD"])))
        self.repo = Path(__file__).resolve().parents[2]
        self.src = root / "checkout/studio/backend"
        self.dst = root / "studio/backend"
        self.backups = root / "backups"
        self.app = root / "unsloth-studio.exe"
        self.app.write_bytes(b"old")
        (root / "CpuReader.exe").touch()
        built = root / "build/target/release" / self.app.name
        built.parent.mkdir(parents=True)
        built.write_bytes(b"new")
        self.enterContext(patch.multiple(
            install_cpu, app=self.app, studio=self.dst.parent, package=root / "build",
            root=root / "checkout", helper=root,
        ))
        environment = dict(os.environ, CPU_ORIGINAL_REPO=str(self.repo), CPU_VERSION="0.1.942-beta")
        self.enterContext(patch.object(os, "environ", environment))
        self.enterContext(patch.object(install_cpu, "ver", side_effect=lambda _: os.environ["CPU_VERSION"]))
        self.enterContext(patch.object(install_cpu.sys, "argv", ["install_cpu.py"]))
        check_output = subprocess.check_output

        def commands(args, **kwargs):
            if args[0] == "tasklist":
                return ""
            return check_output(args, **kwargs)

        self.enterContext(patch.object(subprocess, "check_output", side_effect=commands))
        for name in (
            "main.py", "routes/system_live.py", "routes/inference.py", "core/inference/api_monitor.py",
            "utils/gpu_power.py", "routes/energy.py", "utils/energy_math.py",
            "utils/energy_store.py", "utils/energy_service.py", "routes/accounts.py",
        ):
            for folder in (self.src, self.dst):
                (folder / name).parent.mkdir(parents=True, exist_ok=True)
                (folder / name).write_bytes(b"# unchanged")
        for name in ("utils/energy_archives.py", "utils/energy_usage.py"):
            (self.src / name).write_bytes(b"# new")

    def prepare_944(self):
        os.environ["CPU_VERSION"] = "0.1.944-beta"
        originals = {}
        for name in (MANAGED_CHAT, *HISTORY_944):
            original = subprocess.check_output(
                ["git", "show", "v0.1.944-beta:studio/backend/" + name], cwd=self.repo,
            )
            originals[name] = original.replace(b"\n", b"\r\n")
            for folder in (self.src, self.dst):
                (folder / name).parent.mkdir(parents=True, exist_ok=True)
            (self.dst / name).write_bytes(originals[name])
            (self.src / name).write_bytes(original if name == MANAGED_CHAT else b"# new history")
        return originals

    def test_944_compact_meter_upgrades_only_reviewed_files_and_backs_up_originals(self):
        self.prepare_944()
        revision = "d3dd9192e0fe612999f12fb975ec2e83f8b46d9d"
        names = ("routes/energy.py", "utils/energy_archives.py",
                 "utils/energy_service.py", "utils/energy_store.py")
        originals = {}
        for name in names:
            with self.subTest(name=name):
                data = subprocess.check_output(
                    ["git", "show", f"{revision}:studio/backend/{name}"], cwd=self.repo,
                )
                accepted = install_cpu.known_power_backend
                self.assertTrue(accepted("0.1.944-beta", name, data))
                self.assertFalse(accepted("0.1.943-beta", name, data))
                self.assertFalse(accepted("0.1.944-beta", MANAGED_CHAT, data))
                originals[name] = data.replace(b"\n", b"\r\n")
                (self.src / name).write_bytes(b"# new meter")
                target = self.dst / name
                target.write_bytes(originals[name] + b"# local edit")
                with self.assertRaisesRegex(RuntimeError, name):
                    install_cpu.install()
                self.assertEqual(self.app.read_bytes(), b"old")
                self.assertFalse(self.backups.exists())
                target.write_bytes(originals[name])

        install_cpu.install()
        backup, = self.backups.iterdir()
        for name in names:
            self.assertEqual((self.dst / name).read_bytes(), b"# new meter")
            self.assertEqual((backup / Path(name).name).read_bytes(), originals[name])

    def test_944_verifies_and_backs_up_both_history_modules(self):
        originals = self.prepare_944()
        with patch.object(install_cpu.sys, "argv", ["install_cpu.py", "--check"]):
            install_cpu.install()
        self.assertFalse(self.backups.exists())
        self.assertEqual(self.app.read_bytes(), b"old")
        install_cpu.install()
        backup, = self.backups.iterdir()
        for name in HISTORY_944:
            self.assertEqual((self.dst / name).read_bytes(), b"# new history")
            self.assertEqual((backup / Path(name).name).read_bytes(), originals[name])
        self.assertEqual((self.dst / MANAGED_CHAT).read_bytes(), originals[MANAGED_CHAT])
        install_cpu.install()
        self.assertEqual(list(self.backups.iterdir()), [backup])

    def test_944_rejects_missing_or_edited_history_before_writing(self):
        originals = self.prepare_944()
        for name in HISTORY_944:
            with self.subTest(name=name):
                target = self.dst / name
                target.unlink()
                with self.assertRaisesRegex(RuntimeError, name):
                    install_cpu.install()
                target.write_bytes(originals[name] + b"# local")
                with self.assertRaisesRegex(RuntimeError, name):
                    install_cpu.install()
                target.write_bytes(originals[name])
                self.assertEqual(self.app.read_bytes(), b"old")
                self.assertFalse(self.backups.exists())

    def test_944_history_failure_rolls_back_executable_and_all_prior_modules(self):
        originals = self.prepare_944()
        replace = os.replace

        def lock_history(src, dst):
            if dst == self.dst / HISTORY_944[-1]:
                raise PermissionError("locked history")
            replace(src, dst)

        with patch.object(os, "replace", side_effect=lock_history):
            with self.assertRaisesRegex(PermissionError, "locked history"):
                install_cpu.install()
        for name, data in originals.items():
            self.assertEqual((self.dst / name).read_bytes(), data)
        self.assertEqual(self.app.read_bytes(), b"old")
        self.assertFalse((self.dst / "utils/energy_usage.py").exists())

    def test_unknown_release_rejected_by_direct_installer(self):
        os.environ["CPU_VERSION"] = "0.1.945-beta"
        with self.assertRaisesRegex(RuntimeError, "Unsupported Desktop"):
            install_cpu.install()
        self.assertFalse(self.backups.exists())
        self.assertEqual(self.app.read_bytes(), b"old")

    def test_943_upgrades_reviewed_files_and_backs_up_the_stock_chat_route(self):
        os.environ["CPU_VERSION"] = "0.1.943-beta"
        originals = {}
        for name in (*CHANGED_943, MANAGED_CHAT):
            original = subprocess.check_output(
                ["git", "show", f"{PREVIOUS_943}:studio/backend/{name}"], cwd=self.repo,
            )
            # Use Windows endings to verify the backup preserves the actual bytes.
            originals[name] = original.replace(b"\n", b"\r\n")
            (self.dst / name).write_bytes(originals[name])
            (self.src / name).write_bytes(b"# updated")
        with patch.object(install_cpu.sys, "argv", ["install_cpu.py", "--check"]):
            install_cpu.install()
        self.assertFalse(self.backups.exists())
        self.assertEqual(self.app.read_bytes(), b"old")
        install_cpu.install()
        backup, = self.backups.iterdir()
        for name, original in originals.items():
            with self.subTest(name=name):
                self.assertEqual((self.dst / name).read_bytes(), b"# updated")
                self.assertEqual((backup / Path(name).name).read_bytes(), original)
        install_cpu.install()
        self.assertEqual(list(self.backups.iterdir()), [backup])

    def test_943_requires_the_chat_route_and_rejects_an_untrusted_previous_copy(self):
        os.environ["CPU_VERSION"] = "0.1.943-beta"
        with self.assertRaisesRegex(RuntimeError, "Missing or linked build file: " + MANAGED_CHAT):
            install_cpu.install()
        (self.src / MANAGED_CHAT).write_bytes(b"# updated")
        with self.assertRaisesRegex(RuntimeError, "Missing installation file: " + MANAGED_CHAT):
            install_cpu.install()
        previous = install_cpu.package / "previous"
        previous.mkdir()
        (previous / Path(MANAGED_CHAT).name).write_bytes(b"# local")
        (self.dst / MANAGED_CHAT).write_bytes(b"# local")
        with self.assertRaisesRegex(RuntimeError, "Unexpected local changes: " + MANAGED_CHAT):
            install_cpu.install()
        self.assertEqual((self.dst / MANAGED_CHAT).read_bytes(), b"# local")
        self.assertEqual(self.app.read_bytes(), b"old")
        self.assertFalse(self.backups.exists())

    def test_locked_943_chat_route_rolls_back_the_executable_and_new_files(self):
        os.environ["CPU_VERSION"] = "0.1.943-beta"
        route = self.dst / MANAGED_CHAT
        original = subprocess.check_output(
            ["git", "show", "v0.1.943-beta:studio/backend/" + MANAGED_CHAT], cwd=self.repo,
        )
        route.write_bytes(original)
        (self.src / MANAGED_CHAT).write_bytes(b"# updated")
        replace = os.replace

        def lock_route(src, dst):
            if dst == route:
                raise PermissionError("locked route")
            return replace(src, dst)

        with patch.object(os, "replace", side_effect=lock_route):
            with self.assertRaisesRegex(PermissionError, "locked route"):
                install_cpu.install()
        self.assertEqual(self.app.read_bytes(), b"old")
        self.assertEqual(route.read_bytes(), original)
        self.assertFalse(route.with_suffix(".py.lhm-new").exists())
        self.assertFalse((self.dst / "utils/energy_archives.py").exists())
        self.assertFalse((self.dst / "utils/energy_usage.py").exists())

    def test_account_upgrade_backs_up_original_and_marks_both_new_modules(self):
        name = "routes/accounts.py"
        original = subprocess.check_output(
            ["git", "show", "v0.1.942-beta:studio/backend/" + name], cwd=self.repo,
        )
        (self.dst / name).write_bytes(original)
        (self.src / name).write_bytes(b"# account retirement")
        with patch.object(install_cpu.sys, "argv", ["install_cpu.py", "--check"]):
            install_cpu.install()
        self.assertEqual(self.app.read_bytes(), b"old")
        self.assertFalse(self.backups.exists())
        install_cpu.install()
        backup, = self.backups.iterdir()
        self.assertEqual((self.dst / name).read_bytes(), b"# account retirement")
        self.assertEqual((backup / "accounts.py").read_bytes(), original)
        for module in ("energy_archives.py", "energy_usage.py"):
            self.assertEqual((self.dst / "utils" / module).read_bytes(), b"# new")
            self.assertTrue((backup / (module + ".absent")).is_file())
        install_cpu.install()
        self.assertEqual(list(self.backups.iterdir()), [backup])

    def test_reject_account_edits_even_if_copied_to_previous(self):
        previous = install_cpu.package / "previous"
        previous.mkdir()
        (previous / "accounts.py").write_bytes(b"# local")
        (self.dst / "routes/accounts.py").write_bytes(b"# local")
        with self.assertRaisesRegex(RuntimeError, "routes/accounts.py"):
            install_cpu.install()
        self.assertEqual(self.app.read_bytes(), b"old")
        self.assertFalse(self.backups.exists())

    def test_reject_unrecognized_added_modules_before_changing_anything(self):
        for name in ("utils/energy_archives.py", "utils/energy_usage.py"):
            with self.subTest(name=name):
                target = self.dst / name
                target.write_bytes(b"# local")
                with self.assertRaisesRegex(RuntimeError, name):
                    install_cpu.install()
                self.assertEqual(target.read_bytes(), b"# local")
                self.assertEqual(self.app.read_bytes(), b"old")
                self.assertFalse(self.backups.exists())
                target.unlink()

    def test_missing_server_sources_never_downgrade_to_browser_meter(self):
        for name in ("routes/energy.py", "routes/accounts.py", "utils/energy_archives.py", "utils/energy_usage.py"):
            with self.subTest(name=name):
                path = self.src / name
                original = path.read_bytes()
                path.unlink()
                with self.assertRaisesRegex(RuntimeError, name):
                    install_cpu.install()
                self.assertEqual(self.app.read_bytes(), b"old")
                self.assertFalse(self.backups.exists())
                path.write_bytes(original)

    def test_browser_meter_does_not_require_or_install_server_modules(self):
        os.environ["CPU_VERSION"] = "0.1.941-beta"
        (self.src / "routes/energy.py").unlink()
        (self.src / "routes/accounts.py").unlink()
        install_cpu.install()
        self.assertEqual(self.app.read_bytes(), b"new")
        self.assertFalse((self.dst / "utils/energy_usage.py").exists())
        backup, = self.backups.iterdir()
        self.assertFalse((backup / "accounts.py").exists())

    def test_module_created_after_preflight_is_never_overwritten(self):
        target = self.dst / "utils/energy_archives.py"

        def finish_process_check(*args, **kwargs):
            target.write_bytes(b"# local")
            return ""

        with patch.object(subprocess, "check_output", side_effect=finish_process_check):
            with self.assertRaises((RuntimeError, FileExistsError)):
                install_cpu.install()
        self.assertEqual(self.app.read_bytes(), b"old")
        self.assertEqual(target.read_bytes(), b"# local")


class Reapply(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.object(os, "environ", dict(os.environ)))

    def test_check_reports_rebuild_for_a_cached_pre_archive_checkout(self):
        import reapply

        with tempfile.TemporaryDirectory(dir=os.environ["CPU_BUILD"]) as temp:
            root = Path(temp)
            tag = "v0.1.942-beta"
            backend = root / ("source-" + tag) / "studio/backend"
            for name in install_cpu.backend_modules(tag):
                if name == "utils/energy_archives.py":
                    continue
                file = backend / name
                file.parent.mkdir(parents=True, exist_ok=True)
                file.touch()
            binary = root / "target/release/unsloth-studio.exe"
            binary.parent.mkdir(parents=True)
            binary.touch()
            (root / "CpuReader.exe").touch()
            (root / ("built-" + tag)).write_text("stale")
            with (
                patch.object(reapply, "build", root),
                patch.object(reapply, "helper", root),
                patch.object(reapply, "ver", return_value=tag[1:]),
                patch.object(reapply.sys, "argv", ["reapply.py", "--check"]),
                patch.object(reapply, "patch_for_source", return_value=b"fixture"),
                self.assertRaisesRegex(RuntimeError, "rebuild required"),
            ):
                reapply.main()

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
            for name in install_cpu.BACKEND:
                path = root / "studio/backend" / name
                path.write_bytes(b"change")
                self.assertNotEqual(before, install_cpu.backend_identity(root))
                path.write_bytes(b"old")

    def test_cached_install_uses_the_backend_manifest_of_its_own_release(self):
        import reapply

        with tempfile.TemporaryDirectory(dir=os.environ["CPU_BUILD"]) as temp:
            root = Path(temp)
            (root / "CpuReader.exe").touch()
            binary = root / "target/release/unsloth-studio.exe"
            binary.parent.mkdir(parents=True)
            binary.touch()
            for tag in ("v0.1.942-beta", "v0.1.943-beta", "v0.1.944-beta"):
                with (
                    self.subTest(tag=tag),
                    patch.object(reapply, "build", root),
                    patch.object(reapply, "helper", root),
                    patch.object(reapply, "ver", return_value=tag[1:]),
                    patch.object(reapply.sys, "argv", ["reapply.py", "--check"]),
                    patch.object(reapply, "patch_for_source", return_value=b"fixture"),
                    patch.object(reapply, "install_from") as install,
                ):
                    src = root / ("source-" + tag)
                    modules = install_cpu.backend_modules(tag)
                    self.assertEqual(MANAGED_CHAT in modules, tag != "v0.1.942-beta")
                    for name in HISTORY_944:
                        self.assertEqual(name in modules, tag == "v0.1.944-beta")
                    if tag == "v0.1.942-beta":
                        # The legacy cache hashes each path and file in this order.
                        self.assertEqual(modules, (
                            "main.py", "routes/system_live.py", "routes/inference.py",
                            "core/inference/api_monitor.py", "utils/gpu_power.py",
                            "routes/accounts.py", "routes/energy.py", "utils/energy_math.py",
                            "utils/energy_store.py", "utils/energy_service.py",
                            "utils/energy_archives.py", "utils/energy_usage.py",
                        ))
                    for name in modules:
                        file = src / "studio/backend" / name
                        file.parent.mkdir(parents=True, exist_ok=True)
                        file.write_bytes(b"old")
                    identity = install_cpu.backend_identity(src, modules)
                    (root / ("built-" + tag)).write_text(
                        install_cpu.build_identity(binary, tag, b"fixture" + identity)
                    )
                    reapply.main()
                    install.assert_called_once()
                    route = src / "studio/backend" / MANAGED_CHAT
                    if tag == "v0.1.944-beta":
                        self.assertEqual(modules, (*install_cpu.BACKEND, *HISTORY_944))
                        for name in HISTORY_944:
                            history = src / "studio/backend" / name
                            history.write_bytes(b"edited")
                            with self.assertRaisesRegex(RuntimeError, "rebuild required"):
                                reapply.main()
                            history.unlink()
                            with self.assertRaisesRegex(RuntimeError, "rebuild required"):
                                reapply.main()
                            history.write_bytes(b"old")
                    route.write_bytes(b"changed")
                    if tag != "v0.1.942-beta":
                        with self.assertRaisesRegex(RuntimeError, "rebuild required"):
                            reapply.main()
                        route.unlink()
                        with self.assertRaisesRegex(RuntimeError, "rebuild required"):
                            reapply.main()
                        install.assert_called_once()
                    else:
                        reapply.main()
                        self.assertEqual(install.call_count, 2)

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

    def test_943_managed_chat_upgrade_restricts_exceptions_to_reviewed_modules(self):
        accepted = install_cpu.known_power_backend
        for name in CHANGED_943:
            with self.subTest(name=name):
                data = subprocess.check_output(
                    ["git", "show", f"{PREVIOUS_943}:studio/backend/{name}"],
                    cwd=Path(__file__).resolve().parents[2],
                )
                self.assertTrue(accepted("0.1.943-beta", name, data))
                self.assertTrue(accepted("0.1.943-beta", name, data.replace(b"\n", b"\r\n")))
                self.assertFalse(accepted("0.1.943-beta", name, data + b"# local edit"))
                self.assertFalse(accepted("0.1.943-beta", MANAGED_CHAT, data))
                self.assertFalse(accepted("0.1.942-beta", name, data))
                self.assertFalse(accepted("0.1.944-beta", name, data))

    def test_943_clock_and_archive_upgrade_checks_version_path_and_bytes(self):
        accepted = install_cpu.known_power_backend
        for name in (
            "routes/energy.py",
            "utils/energy_archives.py",
            "utils/energy_math.py",
            "utils/energy_service.py",
            "utils/energy_store.py",
            "utils/energy_usage.py",
            "utils/gpu_power.py",
        ):
            with self.subTest(name=name):
                data = subprocess.check_output(
                    ["git", "show", f"4bfb41559293814d60ecb02c853f2ff16191b24e:studio/backend/{name}"],
                    cwd=Path(__file__).resolve().parents[2],
                )
                self.assertTrue(accepted("0.1.943-beta", name, data))
                self.assertTrue(accepted("0.1.943-beta", name, data.replace(b"\n", b"\r\n")))
                self.assertFalse(accepted("0.1.943-beta", name, data + b"# local edit"))
                self.assertFalse(accepted("0.1.943-beta", "other.py", data))
                self.assertFalse(accepted("0.1.944-beta", name, data))

    def test_943_atomic_poll_upgrade_checks_version_path_and_bytes(self):
        accepted = install_cpu.known_power_backend
        for name in (
            "routes/energy.py",
            "routes/system_live.py",
            "utils/energy_archives.py",
            "utils/energy_math.py",
            "utils/energy_service.py",
            "utils/energy_store.py",
            "utils/energy_usage.py",
            "utils/gpu_power.py",
        ):
            with self.subTest(name=name):
                data = subprocess.check_output(
                    ["git", "show", f"13effac2d31da0efaff477cb9c0ce589257b4673:studio/backend/{name}"],
                    cwd=Path(__file__).resolve().parents[2],
                )
                self.assertTrue(accepted("0.1.943-beta", name, data))
                self.assertTrue(accepted("0.1.943-beta", name, data.replace(b"\n", b"\r\n")))
                self.assertFalse(accepted("0.1.943-beta", name, data + b"# local edit"))
                self.assertFalse(accepted("0.1.943-beta", "other.py", data))
                self.assertFalse(accepted("0.1.944-beta", name, data))

    def test_943_recovery_upgrade_checks_version_path_and_bytes(self):
        accepted = install_cpu.known_power_backend
        for name in (
            "core/inference/api_monitor.py", "routes/energy.py", "utils/energy_math.py",
            "utils/energy_service.py", "utils/energy_store.py", "utils/energy_usage.py",
        ):
            with self.subTest(name=name):
                data = subprocess.check_output(
                    ["git", "show", f"cd1b845861f127f52af0fc2aebc66e8354cce3eb:studio/backend/{name}"],
                    cwd=Path(__file__).resolve().parents[2],
                )
                self.assertTrue(accepted("0.1.943-beta", name, data))
                self.assertTrue(accepted("0.1.943-beta", name, data.replace(b"\n", b"\r\n")))
                self.assertFalse(accepted("0.1.943-beta", name, data + b"# local edit"))
                self.assertFalse(accepted("0.1.943-beta", "other.py", data))
                self.assertFalse(accepted("0.1.944-beta", name, data))

    def test_943_pre_recovery_upgrade_checks_version_path_and_bytes(self):
        accepted = install_cpu.known_power_backend
        for name in (
            "core/inference/api_monitor.py", "utils/energy_archives.py", "utils/energy_math.py",
            "utils/energy_service.py", "utils/energy_store.py", "utils/energy_usage.py",
        ):
            with self.subTest(name=name):
                data = subprocess.check_output(
                    ["git", "show", f"b5b96796e8310ac2369d6651bd678af052b51c52:studio/backend/{name}"],
                    cwd=Path(__file__).resolve().parents[2],
                )
                self.assertTrue(accepted("0.1.943-beta", name, data))
                self.assertTrue(accepted("0.1.943-beta", name, data.replace(b"\n", b"\r\n")))
                self.assertFalse(accepted("0.1.943-beta", name, data + b"# local edit"))
                self.assertFalse(accepted("0.1.943-beta", "other.py", data))
                self.assertFalse(accepted("0.1.944-beta", name, data))

    def test_943_coverage_upgrade_checks_version_path_and_bytes(self):
        accepted = install_cpu.known_power_backend
        for name in (
            "core/inference/api_monitor.py", "utils/energy_archives.py", "utils/energy_math.py",
            "utils/energy_service.py", "utils/energy_store.py", "utils/energy_usage.py",
        ):
            with self.subTest(name=name):
                data = subprocess.check_output(
                    ["git", "show", f"0afd70f55f27eccaed8fc6fccca3bbfe58d982f9:studio/backend/{name}"],
                    cwd=Path(__file__).resolve().parents[2],
                )
                self.assertTrue(accepted("0.1.943-beta", name, data))
                self.assertTrue(accepted("0.1.943-beta", name, data.replace(b"\n", b"\r\n")))
                self.assertFalse(accepted("0.1.943-beta", name, data + b"# local edit"))
                self.assertFalse(accepted("0.1.943-beta", "other.py", data))
                self.assertFalse(accepted("0.1.944-beta", name, data))

    def test_942_health_upgrade_checks_version_module_and_contents(self):
        for name in (
            "core/inference/api_monitor.py", "routes/energy.py", "utils/energy_usage.py",
            "utils/energy_math.py", "utils/energy_store.py", "utils/energy_service.py",
        ):
            with self.subTest(name=name):
                data = subprocess.check_output(
                    ["git", "show", f"05c7343ab30673f1bee2da83f2a2648fda4f7b04:studio/backend/{name}"],
                    cwd=Path(__file__).resolve().parents[2],
                )
                accepted = install_cpu.known_power_backend
                self.assertTrue(accepted("0.1.942-beta", name, data))
                self.assertFalse(accepted("0.1.942-beta", name, data+b"# changed"))
                self.assertFalse(accepted("0.1.942-beta", "other.py", data))
                self.assertFalse(accepted("0.1.943-beta", name, data))

    def test_942_interpolation_upgrade_checks_version_module_and_contents(self):
        name = "utils/energy_service.py"
        data = subprocess.check_output(
            ["git", "show", f"6c8d2ff31dd97941d0c0ab59f51250f13a37eaa4:studio/backend/{name}"],
            cwd=Path(__file__).resolve().parents[2],
        )
        accepted = install_cpu.known_power_backend
        self.assertTrue(accepted("0.1.942-beta", name, data))
        self.assertTrue(accepted("0.1.942-beta", name, install_cpu.norm(data).replace(b"\n", b"\r\n")))
        self.assertFalse(accepted("0.1.942-beta", name, data+b"# changed"))
        self.assertFalse(accepted("0.1.942-beta", "other.py", data))
        self.assertFalse(accepted("0.1.943-beta", name, data))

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

    def test_942_upgrade_only_accepts_reviewed_pre_archive_files_at_original_paths(self):
        repo = Path(__file__).resolve().parents[2]
        revision = "14ead442ea5d00f0f9ada44f5deb9245c3519576"
        for name in (
            "main.py", "core/inference/api_monitor.py", "routes/energy.py",
            "utils/energy_math.py", "utils/energy_store.py", "utils/energy_service.py",
        ):
            with self.subTest(name=name):
                data = subprocess.check_output(
                    ["git", "show", f"{revision}:studio/backend/{name}"], cwd=repo,
                )
                accepted = install_cpu.known_power_backend
                self.assertTrue(accepted("0.1.942-beta", name, data))
                self.assertFalse(accepted("0.1.942-beta", name, data + b"# edited"))
                self.assertFalse(accepted("0.1.942-beta", "routes/accounts.py", data))
                self.assertFalse(accepted("0.1.943-beta", name, data))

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

    def test_server_patches_follow_the_installed_release(self):
        import reapply

        with patch.object(reapply, "release_patch", return_value=b"server") as diff:
            root = Path(__file__).parent
            self.assertEqual(reapply.patch_for_source(root, "v0.1.942-beta"), b"server")
            diff.assert_called_with("v0.1.942-beta", reapply.SERVER_942[1])
            self.assertEqual(reapply.patch_for_source(root, "v0.1.943-beta"), b"server")
            diff.assert_called_with("v0.1.943-beta", reapply.SERVER_SOURCE)
            self.assertNotEqual(reapply.SERVER_SOURCE, reapply.SERVER_942[1])
            self.assertEqual(reapply.patch_for_source(root, "v0.1.944-beta"), b"server")
            diff.assert_called_with("v0.1.944-beta", reapply.SERVER_944[1])
            self.assertNotIn(reapply.SERVER_944[1], (reapply.SERVER_942[1], reapply.SERVER_SOURCE))

    def test_future_and_unreviewed_server_tags_cannot_select_an_older_patch(self):
        import reapply

        with patch.object(reapply, "release_patch") as diff:
            for tag in ("v0.1.943-rc", "v0.1.944", "v0.1.944-beta.1", "v0.1.945-beta", "v1.0.0"):
                with self.subTest(tag=tag), self.assertRaisesRegex(RuntimeError, "Unsupported Desktop"):
                    reapply.patch_for_source(Path(__file__).parent, tag)
            diff.assert_not_called()

    def test_944_requires_a_pinned_revision_and_the_exact_upstream_commit(self):
        import reapply

        with patch.object(reapply.subprocess, "check_output", return_value=b"0" * 40) as git:
            with self.assertRaisesRegex(RuntimeError, "not pinned"):
                reapply.release_patch("v0.1.944-beta", "not-a-commit")
            git.assert_not_called()
            with self.assertRaisesRegex(RuntimeError, "Unexpected Desktop base"):
                reapply.release_patch("v0.1.944-beta", "1" * 40)
            self.assertEqual(git.call_count, 1)
            self.assertIn("rev-parse", git.call_args.args[0])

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
