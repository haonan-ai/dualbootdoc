"""Comprehensive unit, adversarial, and CLI end-to-end tests for dualbootdoc."""

from __future__ import annotations

import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from dualbootdoc import __version__
from dualbootdoc.cli import main
from dualbootdoc.doctor import render_doctor_html, render_doctor_markdown, render_doctor_report, run_diagnostics
from dualbootdoc.models import DualBootSnapshot
from dualbootdoc.probe import (
    SystemProbe,
    parse_acpi_wakeup,
    parse_cmdline_has_resume,
    parse_disk_swap_mb,
    parse_efibootmgr,
    parse_fstab_unsafe_ntfs,
    parse_grub_defaults,
    parse_kernel_lockdown,
    parse_mem_sleep,
    parse_memtotal_mb,
    parse_nvidia_params,
    parse_proc_mounts,
    parse_systemd_boot_loader,
    parse_timedatectl_local_rtc,
)
from dualbootdoc.winreg import (
    build_grub_recommended_diff,
    render_bluetooth_sync_guide,
    render_windows_powershell,
    render_winreg,
    write_winreg_file,
)

SAMPLE_MOUNTS = """/dev/nvme0n1p5 / ext4 rw,relatime 0 0
/dev/nvme0n1p1 /boot/efi vfat rw,relatime 0 0
/dev/nvme0n1p3 /mnt/Windows\\040Data ntfs3 ro,relatime 0 0
"""

SAMPLE_GRUB = """# Commented line
GRUB_DEFAULT=0
GRUB_TIMEOUT_STYLE=hidden
GRUB_TIMEOUT=0
GRUB_DISABLE_OS_PROBER=true
"""

SAMPLE_WAKEUP = """Device\tS-state\t  Status   Sysfs node
LID0\t  S4\t*enabled   platform:PNP0C0D:00
XHC0\t  S3\t*enabled   pci:0000:00:14.0
GLAN\t  S4\t*enabled   pci:0000:00:1f.6
PBTN\t  S4\t*disabled  platform:PNP0C0C:00
"""

SAMPLE_FSTAB = """# /etc/fstab
UUID=1111 / ext4 errors=remount-ro 0 1
UUID=2222 /mnt/SafeWin ntfs3 defaults,nofail,uid=1000 0 0
UUID=3333 /mnt/NoAuto ntfs-3g defaults,noauto 0 0
UUID=4444 /mnt/Shared\\040NTFS ntfs3 defaults,uid=1000 0 0
"""


class DualBootDocTests(unittest.TestCase):
    def test_parsers_handle_spaces_quotes_and_wakeup_table(self) -> None:
        mounts = parse_proc_mounts(SAMPLE_MOUNTS)
        ntfs = [m for m in mounts if m.is_ntfs]
        self.assertEqual(len(ntfs), 1)
        self.assertEqual(ntfs[0].mountpoint, "/mnt/Windows Data")
        self.assertTrue(ntfs[0].is_readonly)

        grub = parse_grub_defaults(SAMPLE_GRUB)
        self.assertEqual(grub.disable_os_prober, "true")
        self.assertEqual(grub.timeout, "0")
        self.assertEqual(grub.timeout_style, "hidden")

        modes, active = parse_mem_sleep("[s2idle] deep")
        self.assertEqual(modes, ("s2idle", "deep"))
        self.assertEqual(active, "s2idle")

        wakeups = parse_acpi_wakeup(SAMPLE_WAKEUP)
        enabled = [w.device for w in wakeups if w.status == "enabled"]
        self.assertEqual(enabled, ["LID0", "XHC0", "GLAN"])

        self.assertIs(parse_timedatectl_local_rtc("               RTC in local TZ: no\n"), False)
        self.assertIs(parse_timedatectl_local_rtc("               RTC in local TZ: yes\n"), True)

        self.assertIs(parse_nvidia_params("ResmanDebugLevel: 0\nPreserveVideoMemoryAllocations: 0\n"), False)
        self.assertIs(parse_nvidia_params("PreserveVideoMemoryAllocations: 1\n"), True)
        self.assertIsNone(parse_nvidia_params("OtherParam: 1\n"))

        self.assertEqual(parse_kernel_lockdown("[none] integrity confidentiality\n"), "none")
        self.assertEqual(parse_kernel_lockdown("none [integrity] confidentiality\n"), "integrity")
        self.assertEqual(parse_kernel_lockdown("none integrity [confidentiality]\n"), "confidentiality")

        self.assertEqual(parse_fstab_unsafe_ntfs(SAMPLE_FSTAB), ("/mnt/Shared NTFS",))

    def test_all_12_core_rules_trigger_on_broken_dualboot_laptop(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "root"
            home = Path(tmp) / "home"
            home.mkdir()
            (root / "etc/default").mkdir(parents=True)
            (root / "proc/acpi").mkdir(parents=True)
            (root / "sys/power").mkdir(parents=True)
            (root / "sys/class/power_supply/BAT0").mkdir(parents=True)
            (root / "boot/efi/EFI/Microsoft/Boot").mkdir(parents=True)
            (root / "mnt/Windows Data").mkdir(parents=True)

            (root / "etc/os-release").write_text('ID="ubuntu"\nPRETTY_NAME="Ubuntu 24.04 LTS"\n', encoding="utf-8")
            (root / "boot/efi/EFI/Microsoft/Boot/bootmgfw.efi").write_bytes(b"MZ")
            (root / "mnt/Windows Data/hiberfil.sys").write_bytes(b"hiber")
            (root / "proc/mounts").write_text(SAMPLE_MOUNTS, encoding="utf-8")
            (root / "proc/filesystems").write_text("nodev\tsysfs\n\text4\n", encoding="utf-8")
            (root / "etc/default/grub").write_text(SAMPLE_GRUB, encoding="utf-8")
            (root / "sys/power/mem_sleep").write_text("[s2idle] deep\n", encoding="utf-8")
            (root / "proc/acpi/wakeup").write_text(SAMPLE_WAKEUP, encoding="utf-8")

            def fake_cmd(cmd: list[str]) -> tuple[int, str]:
                if cmd == ["timedatectl", "status"]:
                    return 0, "RTC in local TZ: no\n"
                if cmd == ["bluetoothctl", "devices", "Paired"]:
                    return 0, "Device AA:BB:CC:DD:EE:FF MX Master 3S\nDevice 11:22:33:44:55:66 AirPods\n"
                if cmd == ["systemctl", "is-active", "tlp"]:
                    return 0, "active\n"
                if cmd == ["systemctl", "is-active", "power-profiles-daemon"]:
                    return 0, "active\n"
                return 1, ""

            snap = SystemProbe(
                root_dir=root,
                home_dir=home,
                run_cmd=fake_cmd,
                esp_free_mb_override=14.2,
            ).collect()

            self.assertTrue(snap.is_dual_boot)
            self.assertEqual(snap.pkg_manager, "apt")
            self.assertEqual(snap.bluetooth_paired_count, 2)
            findings = run_diagnostics(snap)
            codes = {f.code for f in findings}
            for expected in (
                "DB001",
                "DB002",
                "DB003",
                "DB004",
                "DB005",
                "DB006",
                "DB007",
                "DB008",
                "DB009",
                "DB010",
                "DB011",
                "DB012",
            ):
                self.assertIn(expected, codes, f"Expected {expected} in {codes}")

            report_zh = render_doctor_report(snap, findings, lang="zh")
            self.assertIn("双系统时间差 8 小时", report_zh)
            md = render_doctor_markdown(snap, findings, lang="en")
            self.assertIn("| Code | Severity | Finding | Category |", md)

    def test_v040_nvidia_lockdown_os_prober_and_fstab_rules(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "root"
            home = Path(tmp) / "home"
            home.mkdir()
            (root / "etc/default").mkdir(parents=True)
            (root / "proc/driver/nvidia").mkdir(parents=True)
            (root / "sys/kernel/security").mkdir(parents=True)
            (root / "boot/efi/EFI/Microsoft/Boot").mkdir(parents=True)

            (root / "etc/os-release").write_text('ID="arch"\nPRETTY_NAME="Arch Linux"\n', encoding="utf-8")
            (root / "boot/efi/EFI/Microsoft/Boot/bootmgfw.efi").write_bytes(b"MZ")
            (root / "etc/default/grub").write_text(
                "GRUB_DEFAULT=saved\nGRUB_SAVEDEFAULT=true\nGRUB_TIMEOUT=5\nGRUB_DISABLE_OS_PROBER=false\n",
                encoding="utf-8",
            )
            (root / "proc/driver/nvidia/params").write_text("PreserveVideoMemoryAllocations: 0\n", encoding="utf-8")
            (root / "sys/kernel/security/lockdown").write_text("none [integrity] confidentiality\n", encoding="utf-8")
            (root / "etc/fstab").write_text(SAMPLE_FSTAB, encoding="utf-8")

            def fake_cmd(cmd: list[str]) -> tuple[int, str]:
                if cmd == ["timedatectl", "status"]:
                    return 0, "RTC in local TZ: yes\n"
                if cmd[:2] == ["systemctl", "is-enabled"]:
                    if cmd[2] == "nvidia-suspend.service":
                        return 1, "disabled\n"
                    return 0, "enabled\n"
                return 1, ""

            snap = SystemProbe(root_dir=root, home_dir=home, run_cmd=fake_cmd).collect()
            self.assertTrue(snap.nvidia_driver_loaded)
            self.assertIs(snap.nvidia_preserve_vram, False)
            self.assertEqual(snap.nvidia_disabled_sleep_services, ("nvidia-suspend.service",))
            self.assertEqual(snap.kernel_lockdown_mode, "integrity")
            self.assertIs(snap.os_prober_installed, False)
            self.assertEqual(snap.fstab_unsafe_ntfs, ("/mnt/Shared NTFS",))

            findings = run_diagnostics(snap)
            codes = {f.code for f in findings}
            for expected in ("DB015", "DB016", "DB017", "DB018"):
                self.assertIn(expected, codes, f"Expected {expected} in {codes}")

            # Verify Arch pacman install suggestion in DB017
            db017 = next(f for f in findings if f.code == "DB017")
            self.assertIn("pacman -S --needed os-prober", db017.suggestion_en)

    def test_v040_html_report_xss_escaping_and_bt_guide(self) -> None:
        snap = DualBootSnapshot(
            os_id="ubuntu",
            os_name='Ubuntu <script>alert("xss")</script>',
            has_windows_efi=True,
            rtc_in_local_tz=False,
            fstab_unsafe_ntfs=("/mnt/<img src=x onerror=alert(1)>",),
        )
        findings = run_diagnostics(snap)
        doc_html = render_doctor_html(snap, findings, lang="zh")
        self.assertIn("<!DOCTYPE html>", doc_html)
        self.assertNotIn("<script>alert(", doc_html)
        self.assertNotIn("<img src=x", doc_html)
        self.assertIn("&lt;script&gt;", doc_html)
        self.assertIn("DB001", doc_html)
        self.assertIn("DB018", doc_html)

        guide_zh = render_bluetooth_sync_guide(lang="zh")
        self.assertIn("psexec -s -i regedit.exe", guide_zh)
        self.assertIn("/var/lib/bluetooth/", guide_zh)
        guide_en = render_bluetooth_sync_guide(lang="en")
        self.assertIn("BTHPORT\\Parameters\\Keys", guide_en)

    def test_healthy_single_os_reports_db000(self) -> None:
        snap = DualBootSnapshot(
            os_id="cachyos",
            os_id_like="arch",
            os_name="CachyOS",
            is_laptop=True,
            mem_sleep_modes=("s2idle", "deep"),
            mem_sleep_active="deep",
            esp_mountpoint="/boot/efi",
            esp_free_mb=320.0,
            nvidia_driver_loaded=True,
            nvidia_preserve_vram=True,
            nvidia_disabled_sleep_services=(),
            kernel_lockdown_mode="none",
        )
        self.assertEqual(snap.pkg_manager, "pacman")
        findings = run_diagnostics(snap)
        self.assertEqual(len(findings), 1)
        self.assertEqual(findings[0].code, "DB000")
        self.assertEqual(findings[0].severity, "OK")

    def test_winreg_crlf_generation_and_undo(self) -> None:
        fix_reg = render_winreg(fix_rtc=True, disable_fast_startup=True, undo=False)
        self.assertTrue(fix_reg.startswith("Windows Registry Editor Version 5.00\r\n"))
        self.assertIn('"RealTimeIsUniversal"=dword:00000001\r\n', fix_reg)
        self.assertIn('"HiberbootEnabled"=dword:00000000\r\n', fix_reg)

        undo_reg = render_winreg(fix_rtc=True, disable_fast_startup=True, undo=True)
        self.assertIn('"RealTimeIsUniversal"=-\r\n', undo_reg)
        self.assertIn('"HiberbootEnabled"=dword:00000001\r\n', undo_reg)

        with tempfile.TemporaryDirectory() as tmp:
            p = write_winreg_file(Path(tmp) / "fix.reg", fix_reg)
            raw = p.read_bytes()
            self.assertIn(b"\r\n", raw)

    def test_cli_doctor_html_bt_guide_and_bundle_e2e(self) -> None:
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = main(["doctor", "--json", "--lang", "en"])
        self.assertEqual(rc, 0)
        parsed = json.loads(buf.getvalue())
        self.assertEqual(parsed["version"], __version__)
        self.assertIn("findings", parsed)

        with tempfile.TemporaryDirectory() as tmp:
            html_out = Path(tmp) / "report.html"
            buf_html = io.StringIO()
            with redirect_stdout(buf_html):
                rc_h = main(["doctor", "--html", str(html_out), "--lang", "en"])
            self.assertEqual(rc_h, 0)
            self.assertTrue(html_out.is_file())
            self.assertIn("<!DOCTYPE html>", html_out.read_text(encoding="utf-8"))

            buf_bt = io.StringIO()
            with redirect_stdout(buf_bt):
                rc_bt = main(["bt-guide", "--lang", "zh"])
            self.assertEqual(rc_bt, 0)
            self.assertIn("LinkKey", buf_bt.getvalue())

            out_dir = Path(tmp) / "rescue"
            buf2 = io.StringIO()
            with redirect_stdout(buf2):
                rc2 = main(["bundle", "--out-dir", str(out_dir), "--lang", "zh"])
            self.assertEqual(rc2, 0)
            self.assertTrue((out_dir / "fix-windows-dualboot.reg").is_file())
            self.assertTrue((out_dir / "undo-windows-dualboot.reg").is_file())
            self.assertTrue((out_dir / "dualboot-report.md").is_file())
            self.assertTrue((out_dir / "dualboot-report.html").is_file())

    def test_v020_locked_boot_efi_permission_error_and_winps_and_grub_diff(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "root"
            home = Path(tmp) / "home"
            home.mkdir()
            efi_dir = root / "boot/efi"
            efi_dir.mkdir(parents=True)
            (root / "etc").mkdir(parents=True)
            (root / "etc/os-release").write_text('ID="ubuntu"\nPRETTY_NAME="Ubuntu 24.04"\n', encoding="utf-8")
            # Simulate umask=0077 root-only /boot/efi causing PermissionError on stat
            efi_dir.chmod(0o000)
            try:
                snap = SystemProbe(
                    root_dir=root,
                    home_dir=home,
                    run_cmd=lambda cmd: (0, "Boot0001* Windows Boot Manager\n") if cmd == ["efibootmgr"] else (1, ""),
                ).collect()
                self.assertTrue(snap.has_windows_efi)
                self.assertTrue(snap.is_dual_boot)
            finally:
                efi_dir.chmod(0o755)

        ps = render_windows_powershell(fix_rtc=True, disable_fast_startup=True, undo=False)
        self.assertIn("RealTimeIsUniversal", ps)
        self.assertIn("HiberbootEnabled", ps)
        self.assertIn("powercfg /a", ps)
        ps_undo = render_windows_powershell(undo=True)
        self.assertIn("Remove-ItemProperty", ps_undo)

        diff = build_grub_recommended_diff(SAMPLE_GRUB)
        self.assertIn("+GRUB_DEFAULT=saved", diff)
        self.assertIn("+GRUB_SAVEDEFAULT=true", diff)
        self.assertIn("+GRUB_DISABLE_OS_PROBER=false", diff)
        self.assertIn("+GRUB_TIMEOUT=5", diff)

    def test_v030_bitlocker_and_systemd_boot_detection(self) -> None:
        self.assertEqual(parse_systemd_boot_loader("# loader\ndefault arch.conf\ntimeout 0\n"), "0")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "root"
            home = Path(tmp) / "home"
            home.mkdir()
            (root / "etc").mkdir(parents=True)
            (root / "boot/loader").mkdir(parents=True)
            (root / "etc/os-release").write_text('ID="cachyos"\nID_LIKE="arch"\nPRETTY_NAME="CachyOS"\n', encoding="utf-8")
            (root / "boot/loader/loader.conf").write_text("default cachyos.conf\ntimeout 0\n", encoding="utf-8")

            def fake_cmd(cmd: list[str]) -> tuple[int, str]:
                if cmd == ["lsblk", "-nr", "-o", "NAME,FSTYPE"]:
                    return 0, "nvme0n1p1 vfat\nnvme0n1p3 BitLocker\nnvme0n1p5 btrfs\n"
                if cmd == ["timedatectl", "status"]:
                    return 0, "RTC in local TZ: yes\n"
                return 1, ""

            snap = SystemProbe(root_dir=root, home_dir=home, run_cmd=fake_cmd).collect()
            self.assertTrue(snap.is_dual_boot)
            self.assertEqual(snap.bitlocker_devices, ("/dev/nvme0n1p3",))
            self.assertTrue(snap.has_systemd_boot)
            self.assertEqual(snap.systemd_boot_timeout, "0")
            codes = {f.code for f in run_diagnostics(snap)}
            self.assertIn("DB013", codes)
            self.assertIn("DB014", codes)

    def test_v050_hibernation_swap_and_efi_bootorder(self) -> None:
        self.assertTrue(parse_cmdline_has_resume("BOOT_IMAGE=/vmlinuz root=UUID=abc resume=UUID=def quiet"))
        self.assertFalse(parse_cmdline_has_resume("BOOT_IMAGE=/vmlinuz root=UUID=abc quiet"))
        self.assertEqual(parse_memtotal_mb("MemTotal:       16384000 kB\n"), 16000.0)
        swaps_txt = (
            "Filename\t\t\t\tType\t\tSize\t\tUsed\t\tPriority\n"
            "/dev/zram0                              partition\t8388608\t\t0\t\t100\n"
            "/swapfile                               file\t\t2097152\t\t0\t\t-2\n"
        )
        self.assertEqual(parse_disk_swap_mb(swaps_txt), 2048.0)

        efi_txt = (
            "BootCurrent: 0000\n"
            "BootOrder: 0004,0000,0005\n"
            "Boot0000* Ubuntu\tHD(1,GPT,abc)/File(\\EFI\\ubuntu\\shimx64.efi)\n"
            "Boot0004* Windows Boot Manager\tHD(1,GPT,abc)/File(\\EFI\\Microsoft\\Boot\\bootmgfw.efi)\n"
            "Boot0005* UEFI:Network\tBBS(131)\n"
        )
        order, entries = parse_efibootmgr(efi_txt)
        self.assertEqual(order, ("0004", "0000", "0005"))
        self.assertEqual(entries["0000"], "Ubuntu")
        self.assertEqual(entries["0004"], "Windows Boot Manager")

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "root"
            home = Path(tmp) / "home"
            home.mkdir()
            (root / "etc").mkdir(parents=True)
            (root / "proc").mkdir(parents=True)
            (root / "etc/os-release").write_text('ID="ubuntu"\nPRETTY_NAME="Ubuntu 24.04"\n', encoding="utf-8")
            (root / "proc/cmdline").write_text("root=UUID=abc resume=UUID=def\n", encoding="utf-8")
            (root / "proc/meminfo").write_text("MemTotal:       16384000 kB\n", encoding="utf-8")
            (root / "proc/swaps").write_text(swaps_txt, encoding="utf-8")

            def fake_cmd(cmd: list[str]) -> tuple[int, str]:
                if cmd == ["efibootmgr"]:
                    return 0, efi_txt
                if cmd == ["timedatectl", "status"]:
                    return 0, "RTC in local TZ: yes\n"
                return 1, ""

            snap = SystemProbe(root_dir=root, home_dir=home, run_cmd=fake_cmd).collect()
            findings = run_diagnostics(snap)
            by_code = {f.code: f for f in findings}
            self.assertIn("DB019", by_code)
            self.assertEqual(by_code["DB019"].severity, "WARN")
            self.assertIn("DB020", by_code)
            self.assertIn("efibootmgr -o 0000,0004,0005", by_code["DB020"].suggestion_en)

        # Clean BootOrder (Ubuntu first) + healthy swap should NOT fire DB019 or DB020
        healthy = DualBootSnapshot(
            has_windows_efi=True,
            rtc_in_local_tz=True,
            is_laptop=True,
            has_resume_cmdline=True,
            ram_mb=16000.0,
            disk_swap_mb=16384.0,
            efi_boot_order=("0000", "0004"),
            efi_boot_entries={"0000": "Ubuntu", "0004": "Windows Boot Manager"},
        )
        clean_codes = {f.code for f in run_diagnostics(healthy)}
        self.assertNotIn("DB019", clean_codes)
        self.assertNotIn("DB020", clean_codes)

    def test_v060_db021_laptop_handle_lid_switch_ignore(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "root"
            home = Path(td) / "home"
            home.mkdir(parents=True)
            (root / "sys/class/power_supply/BAT0").mkdir(parents=True)
            (root / "etc/systemd/logind.conf.d").mkdir(parents=True)
            (root / "etc/systemd/logind.conf").write_text("[Login]\nHandleLidSwitch=suspend\n", encoding="utf-8")
            (root / "etc/systemd/logind.conf.d/99-lid.conf").write_text("[Login]\nHandleLidSwitch=ignore\n", encoding="utf-8")
            snap = SystemProbe(root_dir=root, home_dir=home, run_cmd=lambda _c: (1, "")).collect()
            self.assertEqual(snap.logind_handle_lid_switch, "ignore")
            self.assertIn("DB021", {f.code for f in run_diagnostics(snap)})

    def test_v070_db022_stale_resume_and_db023_missing_fstab_uuid(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "root"
            home = Path(td) / "home"
            home.mkdir(parents=True)
            (root / "dev/disk/by-uuid").mkdir(parents=True)
            (root / "dev/disk/by-uuid/1111-2222").write_text("", encoding="utf-8")
            (root / "etc/initramfs-tools/conf.d").mkdir(parents=True)
            (root / "etc/initramfs-tools/conf.d/resume").write_text("RESUME=UUID=dead-beef-9999\n", encoding="utf-8")
            (root / "etc/fstab").write_text(
                "UUID=1111-2222 / ext4 errors=remount-ro 0 1\n"
                "UUID=gone-part-7777 /mnt/win ntfs3 defaults 0 0\n"
                "UUID=opt-gone-8888 /mnt/usb exfat defaults,nofail 0 0\n",
                encoding="utf-8",
            )
            snap = SystemProbe(root_dir=root, home_dir=home, run_cmd=lambda _c: (1, "")).collect()
            self.assertEqual(snap.stale_initramfs_resume_uuid, "dead-beef-9999")
            self.assertEqual(snap.fstab_missing_uuids, ("gone-part-7777 (/mnt/win)",))
            codes = {f.code for f in run_diagnostics(snap)}
            self.assertIn("DB022", codes)
            self.assertIn("DB023", codes)


if __name__ == "__main__":
    unittest.main()
