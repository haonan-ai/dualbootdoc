# dualbootdoc

[![CI](https://github.com/haonan-ai/dualbootdoc/actions/workflows/ci.yml/badge.svg)](https://github.com/haonan-ai/dualbootdoc/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/haonan-ai/dualbootdoc)](https://github.com/haonan-ai/dualbootdoc/releases)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-3776ab.svg)](https://www.python.org/)
[![Zero Dependencies](https://img.shields.io/badge/dependencies-0-brightgreen.svg)](pyproject.toml)

**Zero-dependency Windows + Linux dual-boot & laptop sleep/wake health doctor (`Ubuntu/Debian`, `Arch/CachyOS`, `Fedora`, `openSUSE`) + safe non-destructive Windows `.reg` fix generator.**

[简体中文文档 (README_ZH.md)](README_ZH.md) · [Releases (`.deb` / `.pyz` / wheel)](https://github.com/haonan-ai/dualbootdoc/releases) · [Linux Day-1 Trilogy: `imedoc` (IME)](https://github.com/haonan-ai/imedoc) · [`crispdesk` (HiDPI & CJK Fonts)](https://github.com/haonan-ai/crispdesk)

![dualbootdoc terminal demo](https://raw.githubusercontent.com/haonan-ai/dualbootdoc/main/assets/demo.svg)

---

## Why `dualbootdoc`?

Almost everyone who dual-boots **Windows + Linux** (or runs Linux on a modern laptop) hits the exact same 5 frustrating day-1 traps:

1. **8-hour clock drift (`DB001`)**: Linux keeps the hardware RTC in UTC while Windows assumes Local Time — every reboot jumps the clock by your UTC offset.
2. **Shared NTFS drives locked read-only (`DB002`/`DB003`)**: Windows Fast Startup leaves `hiberfil.sys` dirty, so Linux refuses to write — and old blog posts tell people to blindly run `ntfsfix` (risking data corruption!).
3. **GRUB hides Windows or skips the menu (`DB004`/`DB005`/`DB006`)**: Ubuntu 22.04+/Debian/Arch disable `os-prober` by default, hide the menu (`timeout=0`), and forget your last-booted OS during Windows Updates.
4. **Bluetooth mice & headphones require re-pairing every reboot (`DB007`)**: Shared adapter MAC addresses generate conflicting LinkKeys across Windows and Linux.
5. **Laptops cook inside backpacks (`DB008`/`DB009`/`DB010`)**: Modern Standby `s2idle` instead of `deep` (S3), noisy `XHC*` USB wakeup lines in `/proc/acpi/wakeup`, and `tlp` fighting `power-profiles-daemon`.

**Safety-First Design**: `dualbootdoc doctor` is **100% read-only** (never auto-rewrites `/etc/default/grub` or runs destructive `ntfsfix`), and `dualbootdoc winreg` / `bundle` generates clean, inspectable Windows `.reg` files (plus matching `--undo` scripts) that fix RTC UTC + Fast Startup safely on Windows.

---

## QuickStart (≤ 3 steps)

> Requires **Python 3.10+** (pre-installed on Ubuntu, Debian, Arch, CachyOS, Fedora, and openSUSE; zero pip dependencies).

```bash
# 1. Run instant read-only 12-rule health check (touches nothing)
uvx --from git+https://github.com/haonan-ai/dualbootdoc dualbootdoc doctor

# 2. Export GitHub/forum-ready Markdown or JSON report
uvx --from git+https://github.com/haonan-ai/dualbootdoc dualbootdoc doctor --markdown

# 3. Generate safe Windows fix + undo .reg bundle (fixes 8h clock drift & Fast Startup NTFS lock)
uvx --from git+https://github.com/haonan-ai/dualbootdoc dualbootdoc bundle --out-dir ./dualboot-fix

# 4. Preview read-only GRUB diff or Windows PowerShell snippet (never mutates /etc)
uvx --from git+https://github.com/haonan-ai/dualbootdoc dualbootdoc grub-diff
uvx --from git+https://github.com/haonan-ai/dualbootdoc dualbootdoc winps

# Or zero-pip user-local install (~/.local/bin/dualbootdoc):
curl -fsSL https://raw.githubusercontent.com/haonan-ai/dualbootdoc/main/install.sh | bash
```

Or download the single-file `dualbootdoc.pyz` from [GitHub Releases](https://github.com/haonan-ai/dualbootdoc/releases) and run `python3 dualbootdoc.pyz doctor`.

---

## 14 Diagnostic Rules (`DB001`–`DB014`)

| Code | Category | What it detects |
| :--- | :---: | :--- |
| `DB001` | Clock | Windows dual-boot detected with Linux `RTC in local TZ: no` (8-hour clock drift risk) |
| `DB002` | NTFS | Windows NTFS partition mounted read-only (`ro`) due to Fast Startup / dirty bit |
| `DB003` | NTFS | Active `hiberfil.sys` hibernation file on mounted Windows volume |
| `DB004` | GRUB | `GRUB_DISABLE_OS_PROBER=true` hiding Windows Boot Manager |
| `DB005` | GRUB | Missing `GRUB_DEFAULT=saved` / `GRUB_SAVEDEFAULT=true` |
| `DB006` | GRUB | `GRUB_TIMEOUT=0` or `GRUB_TIMEOUT_STYLE=hidden` |
| `DB007` | Bluetooth | Paired Bluetooth devices on dual-boot host (LinkKey re-pairing trap) |
| `DB008` | Sleep | Laptop suspend on `s2idle` while hardware supports `deep` (S3) |
| `DB009` | Sleep | Enabled USB/PCIe ACPI wakeup sources (`XHC*`, `GLAN`, `RP*`) on laptop |
| `DB010` | Sleep | Conflicting `tlp` and `power-profiles-daemon` running simultaneously |
| `DB011` | ESP | EFI System Partition critically low on free space (`< 30 MB`) |
| `DB012` | NTFS | NTFS volumes present without kernel `ntfs3` or `ntfs-3g` |
| `DB013` | NTFS | Windows BitLocker / Device Encryption volumes (`unknown filesystem type 'BitLocker'`) |
| `DB014` | Boot | `systemd-boot` (`Arch`/`CachyOS`/`Pop!_OS`/`Fedora`) `loader.conf` has `timeout 0` |

---

## Companion Linux Desktop Day-1 Tools

- **[`imedoc`](https://github.com/haonan-ai/imedoc)** — Linux CJK IME doctor, one-command Fcitx5/IBus + Rime setup, 28-app compatibility fixer, and SHA-256 rollback.
- **[`crispdesk`](https://github.com/haonan-ai/crispdesk)** — Linux HiDPI fractional scaling & CJK font rendering doctor (20 rules), offline sharpness check card, and SHA-256 rollback.

## License

MIT — see [LICENSE](LICENSE).
