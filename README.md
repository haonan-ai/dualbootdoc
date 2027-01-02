# dualbootdoc

[![CI](https://github.com/haonan-ai/dualbootdoc/actions/workflows/ci.yml/badge.svg)](https://github.com/haonan-ai/dualbootdoc/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/haonan-ai/dualbootdoc)](https://github.com/haonan-ai/dualbootdoc/releases)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-3776ab.svg)](https://www.python.org/)
[![Zero Dependencies](https://img.shields.io/badge/dependencies-0-brightgreen.svg)](pyproject.toml)

**Zero-dependency Windows + Linux dual-boot & laptop sleep/wake health doctor (`Ubuntu/Debian`, `Arch/CachyOS`, `Fedora`, `openSUSE`) + offline HTML report & safe non-destructive Windows `.reg` fix generator.**

[简体中文文档 (README_ZH.md)](README_ZH.md) · [Releases (`.deb` / `.pyz` / wheel)](https://github.com/haonan-ai/dualbootdoc/releases) · [Linux Day-1 Trilogy: `imedoc` (IME)](https://github.com/haonan-ai/imedoc) · [`crispdesk` (HiDPI & CJK Fonts)](https://github.com/haonan-ai/crispdesk)

![dualbootdoc terminal demo](https://raw.githubusercontent.com/haonan-ai/dualbootdoc/main/assets/demo.svg)

---

## Why `dualbootdoc`?

Almost everyone who dual-boots **Windows + Linux** (or runs Linux on a modern laptop) hits the exact same frustrating day-1 traps:

1. **8-hour clock drift (`DB001`)**: Linux keeps the hardware RTC in UTC while Windows assumes Local Time — every reboot jumps the clock by your UTC offset.
2. **Shared NTFS drives locked read-only or bricking boot (`DB002`/`DB003`/`DB013`/`DB018`)**: Windows Fast Startup leaves `hiberfil.sys` dirty, BitLocker triggers `unknown filesystem type 'BitLocker'`, and mounting NTFS in `/etc/fstab` without `nofail` drops Ubuntu/Arch into Emergency Mode.
3. **GRUB / `systemd-boot` hides Windows (`DB004`–`DB006`/`DB014`/`DB017`)**: Ubuntu 22.04+/Debian/Arch disable `os-prober`, omit the `os-prober` package, or set `timeout=0`.
4. **Bluetooth mice & headphones require re-pairing every reboot (`DB007` + `bt-guide`)**: Shared adapter MAC addresses generate conflicting LinkKeys across Windows and Linux.
5. **Laptops cook inside backpacks or wake to a black screen (`DB008`–`DB010`/`DB015`/`DB016`)**: `s2idle` instead of `deep` (S3), noisy `XHC*` USB wakeups, `tlp` vs `power-profiles-daemon` conflicts, NVIDIA `PreserveVideoMemoryAllocations=0` / disabled `nvidia-suspend` hooks, and Windows 11 Secure Boot Kernel Lockdown blocking `systemctl hibernate`.

**Safety-First Design**: `dualbootdoc doctor` is **100% read-only** (never auto-rewrites `/etc/default/grub`, `/etc/fstab`, or runs destructive `ntfsfix`), and `dualbootdoc winreg` / `bundle` generates clean, inspectable Windows `.reg` files (plus matching `--undo` scripts) and an offline HTML report.

---

## QuickStart (≤ 3 steps)

> Requires **Python 3.10+** (pre-installed on Ubuntu, Debian, Arch, CachyOS, Fedora, and openSUSE; zero pip dependencies).

```bash
# 1. Run instant read-only 25-rule health check (touches nothing)
uvx dualbootdoc doctor

# 2. Export offline HTML dashboard, GitHub/forum-ready Markdown, or JSON report
uvx dualbootdoc doctor --html ./dualboot-report.html
uvx dualbootdoc doctor --markdown

# Print SARIF 2.1.0 for editor and CI integrations. Home directory paths appear as ~.
uvx dualbootdoc doctor --format sarif

# 3. Generate safe Windows fix + undo .reg bundle + HTML/Markdown reports
uvx dualbootdoc bundle --out-dir ./dualboot-fix

# 4. Read-only GRUB diff preview, Windows PowerShell snippet, or Bluetooth LinkKey sync playbook
uvx dualbootdoc grub-diff
uvx dualbootdoc winps
uvx dualbootdoc bt-guide

# Or zero-pip user-local install (~/.local/bin/dualbootdoc):
curl -fsSL https://raw.githubusercontent.com/haonan-ai/dualbootdoc/main/install.sh | bash
```

Or download the single-file `dualbootdoc.pyz` or `.deb` from [GitHub Releases](https://github.com/haonan-ai/dualbootdoc/releases).

---

## 25 Read-Only Diagnostic Rules (`DB001`–`DB025`)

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
| `DB015` | Sleep | NVIDIA proprietary driver missing `PreserveVideoMemoryAllocations=1` or `nvidia-suspend/resume/hibernate` units |
| `DB016` | Sleep | Secure Boot Kernel Lockdown (`integrity`/`confidentiality`) blocking `systemctl hibernate` |
| `DB017` | GRUB | GRUB dual-boot active without the `os-prober` package installed |
| `DB018` | NTFS | `/etc/fstab` hard-mounting an NTFS drive without `nofail` (Emergency Mode boot trap) |
| `DB019` | Sleep | Hibernation `resume=` / non-zram disk swap smaller than RAM (or laptop missing disk hibernate setup) |
| `DB020` | UEFI/GRUB | UEFI `BootOrder` hijacked by `Windows Boot Manager` ahead of Linux (`efibootmgr -o` exact fix) |
| `DB021` | Sleep | Laptop `systemd-logind` sets `HandleLidSwitch=ignore` (will not sleep when lid closes) |
| `DB022` | Boot | Stale `/etc/initramfs-tools/conf.d/resume` UUID not found on disk (30–90s boot hang) |
| `DB023` | Boot | `/etc/fstab` references missing `UUID=` device(s) without `nofail` (Emergency Mode trap) |
| `DB024` | Sleep | Kernel boot parameter explicitly forces `mem_sleep_default=s2idle` despite S3 `deep` support |
| `DB025` | Clock | NTP time synchronization inactive (`timedatectl`: `NTP service: inactive`) on a dual-boot host |

---

## Companion Linux Desktop Day-1 Tools

- **[`imedoc`](https://github.com/haonan-ai/imedoc)** — Linux CJK IME doctor (29 rules), composable Fcitx5/IBus + Rime setup & local Web UI (`imedoc ui`), 34-app compatibility fixer, and SHA-256 rollback.
- **[`crispdesk`](https://github.com/haonan-ai/crispdesk)** — Linux HiDPI fractional scaling & CJK font rendering doctor (28 rules / 28 apps), offline `calc` scaling planner, sharpness check card, and SHA-256 rollback.

## License

MIT — see [LICENSE](LICENSE).
