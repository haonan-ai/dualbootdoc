"""Tests for dualbootdoc v0.8.0: DB024 (mem_sleep_default=s2idle) and DB025 (NTP service inactive)."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from dualbootdoc.doctor import run_diagnostics
from dualbootdoc.probe import SystemProbe


class TestV080SleepCmdlineAndNtp(unittest.TestCase):
    def test_db024_and_db025_trigger_cleanly(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "root"
            home = Path(td) / "home"
            (root / "proc").mkdir(parents=True)
            (root / "sys/power").mkdir(parents=True)
            (root / "sys/class/power_supply/BAT0").mkdir(parents=True)
            (root / "boot/efi/EFI/Microsoft/Boot").mkdir(parents=True)
            (root / "boot/efi/EFI/Microsoft/Boot/bootmgfw.efi").write_bytes(b"EFI")
            (root / "proc/cmdline").write_text("BOOT_IMAGE=/vmlinuz mem_sleep_default=s2idle quiet\n", encoding="utf-8")
            (root / "sys/power/mem_sleep").write_text("[s2idle] deep\n", encoding="utf-8")

            def fake_cmd(cmd: list[str]) -> tuple[int, str]:
                if cmd[:2] == ["timedatectl", "status"]:
                    return 0, "RTC in local TZ: no\nNTP service: inactive\n"
                return 1, ""

            snap = SystemProbe(root_dir=root, home_dir=home, run_cmd=fake_cmd).collect()
            self.assertEqual(snap.cmdline_mem_sleep_default, "s2idle")
            self.assertIs(snap.ntp_service_active, False)
            codes = {f.code for f in run_diagnostics(snap)}
            self.assertIn("DB024", codes)
            self.assertIn("DB025", codes)


if __name__ == "__main__":
    unittest.main()
