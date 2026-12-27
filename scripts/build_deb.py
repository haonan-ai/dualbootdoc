#!/usr/bin/env python3
"""Build an architecture-independent Ubuntu/Debian package (dist/dualbootdoc_<ver>_all.deb)."""

from __future__ import annotations

import shutil
import stat
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DIST = ROOT / "dist"


def _load_version() -> str:
    sys.path.insert(0, str(ROOT / "src"))
    from dualbootdoc import __version__

    return __version__


def build_deb() -> Path:
    version = _load_version()
    DIST.mkdir(parents=True, exist_ok=True)
    deb_path = DIST / f"dualbootdoc_{version}_all.deb"

    with tempfile.TemporaryDirectory() as td:
        pkg_root = Path(td) / "pkg"
        debian_dir = pkg_root / "DEBIAN"
        lib_dir = pkg_root / "usr/lib/dualbootdoc/dualbootdoc"
        bin_dir = pkg_root / "usr/bin"
        doc_dir = pkg_root / "usr/share/doc/dualbootdoc"

        debian_dir.mkdir(parents=True)
        bin_dir.mkdir(parents=True)
        doc_dir.mkdir(parents=True)

        shutil.copytree(
            ROOT / "src/dualbootdoc",
            lib_dir,
            ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
        )
        shutil.copy2(ROOT / "LICENSE", doc_dir / "copyright")
        if (ROOT / "README.md").is_file():
            shutil.copy2(ROOT / "README.md", doc_dir / "README.md")

        launcher = bin_dir / "dualbootdoc"
        launcher.write_text(
            "#!/usr/bin/env python3\n"
            "import sys\n"
            "sys.path.insert(0, '/usr/lib/dualbootdoc')\n"
            "from dualbootdoc.cli import main\n"
            "raise SystemExit(main())\n",
            encoding="utf-8",
        )
        launcher.chmod(0o755)

        control = (
            "Package: dualbootdoc\n"
            f"Version: {version}\n"
            "Section: utils\n"
            "Priority: optional\n"
            "Architecture: all\n"
            "Depends: python3 (>= 3.10)\n"
            "Maintainer: haonan-ai <100451453+haonan-ai@users.noreply.github.com>\n"
            "Homepage: https://github.com/haonan-ai/dualbootdoc\n"
            "Description: Windows + Linux dual-boot and laptop sleep/wake health doctor\n"
            " Zero-dependency read-only CLI that diagnoses 8-hour RTC clock drift,\n"
            " NTFS Fast Startup locks, BitLocker volumes, GRUB/systemd-boot hiding,\n"
            " Bluetooth re-pairing traps, and laptop s2idle/ACPI wakeups, plus safe\n"
            " non-destructive Windows .reg and PowerShell fix generators.\n"
        )
        (debian_dir / "control").write_text(control, encoding="utf-8")

        subprocess.run(
            ["dpkg-deb", "--build", "--root-owner-group", str(pkg_root), str(deb_path)],
            check=True,
        )
    deb_path.chmod(deb_path.stat().st_mode | stat.S_IRUSR | stat.S_IRGRP | stat.S_IROTH)
    return deb_path


if __name__ == "__main__":
    p = build_deb()
    print(f"Built deb: {p} ({p.stat().st_size} bytes)")
