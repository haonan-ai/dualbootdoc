"""Tests for dualbootdoc v0.9.0: DB026 nomodeset/acpi=off & DB027 sleep.conf disabled modes."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from dualbootdoc.doctor import run_diagnostics
from dualbootdoc.models import DualBootSnapshot
from dualbootdoc.probe import SystemProbe


class TestV090NomodesetAndSleepConf(unittest.TestCase):
    def test_db026_nomodeset_recovery_flag(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "proc").mkdir(parents=True)
            (root / "proc/cmdline").write_text("BOOT_IMAGE=/vmlinuz root=UUID=abc ro quiet splash nomodeset\n", encoding="utf-8")
            snap = SystemProbe(root_dir=root, home_dir=root, run_cmd=lambda _c: (1, "")).collect()
            self.assertIn("nomodeset", snap.cmdline_recovery_flags)
            self.assertIn("DB026", {f.code for f in run_diagnostics(snap)})

    def test_db027_sleep_conf_disabled_on_laptop(self) -> None:
        snap = DualBootSnapshot(is_laptop=True, sleep_conf_disabled_modes=("AllowSuspend=no",))
        self.assertIn("DB027", {f.code for f in run_diagnostics(snap)})

        snap_desk = DualBootSnapshot(is_laptop=False, sleep_conf_disabled_modes=("AllowSuspend=no",))
        self.assertNotIn("DB027", {f.code for f in run_diagnostics(snap_desk)})


if __name__ == "__main__":
    unittest.main()
