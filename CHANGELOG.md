# Changelog

All notable changes to `dualbootdoc` will be documented in this file.

## [0.10.0] - 2027-01-02

### Added
- **Read-only SARIF 2.1.0 output (`dualbootdoc doctor --format sarif`)**: Emits OASIS SARIF 2.1.0 JSON for CI and editor integrations, with `~` home-directory redaction, clean rejection of conflicting output flags, and zero external dependencies (contributed by `@ggtom1` in PR #2, closing #1).

## [0.9.0] - 2026-12-31

### Added
- **Forgotten `nomodeset` / `acpi=off` boot flag detector (`DB026`)**: Flags install-time recovery workarounds left active in `/proc/cmdline` that silently lock Linux into software rendering and break brightness/suspend.
- **`/etc/systemd/sleep.conf` disabled sleep/hibernate check (`DB027`)**: Inspects `/etc/systemd/sleep.conf` and `sleep.conf.d/*.conf` on laptops for `AllowSuspend=no` / `AllowHibernation=no` / `AllowSuspendThenHibernate=no`.

## [0.8.0] - 2026-12-30

### Added
- **Explicit `mem_sleep_default=s2idle` kernel cmdline detector (`DB024`)**: Flags laptops whose `/proc/cmdline` explicitly pins `mem_sleep_default=s2idle` even though `/sys/power/mem_sleep` supports hardware S3 `deep` sleep.
- **Inactive NTP clock-sync detector (`DB025`)**: Parses `timedatectl status` for `NTP service: inactive` on dual-boot machines so RTC drift between Windows and Linux gets corrected automatically (`sudo timedatectl set-ntp true`).

## [0.7.0] - 2026-12-29

### Added
- **Stale `/etc/initramfs-tools/conf.d/resume` UUID detector (`DB022`)**: Cross-checks `RESUME=UUID=...` against `/dev/disk/by-uuid/` to catch orphaned swap UUIDs after partition resizing that cause 30–90s `Gave up waiting for suspend/resume device` Ubuntu/Debian boot hangs.
- **Missing `/etc/fstab` `UUID=` Emergency Mode detector (`DB023`)**: Cross-checks hard-mounted `UUID=...` lines in `/etc/fstab` (without `nofail`/`noauto`) against `/dev/disk/by-uuid/` to catch deleted/reformatted partitions before reboot drops into Emergency Mode.

## [0.6.0] - 2026-12-28

### Added
- **Laptop `systemd-logind` lid-switch overheat trap (`DB021`)**: Scans `/etc/systemd/logind.conf` and `/etc/systemd/logind.conf.d/*.conf` for `HandleLidSwitch=ignore`/`lock` on laptops so users avoid leaving their machine running hot inside a closed bag (recommending `HandleLidSwitch=suspend` + `HandleLidSwitchExternalPower=ignore` for docked mode).
- **Strict-CSP offline HTML report hardening**: Adds `Content-Security-Policy: default-src 'none'; style-src 'unsafe-inline'; img-src data:; connect-src 'none';` to `dualbootdoc doctor --html`.

## [0.5.0] - 2026-12-28

### Added
- **Hibernation `resume=` & disk swap readiness check (`DB019`)**: Parses `/proc/cmdline`, `/proc/swaps` (excluding volatile `zram`), and `/proc/meminfo` to flag broken `resume=` setups where disk swap is smaller than RAM (`WARN`) and guide laptops missing disk hibernation config (`INFO`).
- **UEFI `BootOrder` hijack detection (`DB020`)**: Parses `efibootmgr` output (read-only, no root required) to detect when Windows Update pushed `Windows Boot Manager` ahead of Ubuntu/Arch/Fedora/GRUB/`systemd-boot` and emits the exact `sudo efibootmgr -o ...` restore command.

## [0.4.0] - 2026-12-28

### Added
- **NVIDIA suspend/resume black-screen check (`DB015`)**: Inspects `/proc/driver/nvidia/params` (`PreserveVideoMemoryAllocations`) and `nvidia-suspend` / `nvidia-resume` / `nvidia-hibernate` systemd units to catch Wayland/X11 wake freezes before they happen.
- **Windows 11 Secure Boot Kernel Lockdown check (`DB016`)**: Reads `/sys/kernel/security/lockdown` to explain why `systemctl hibernate` fails with `Operation not permitted` on Secure Boot dual-boot hosts.
- **Missing `os-prober` package check (`DB017`)**: Catches Arch/CachyOS/minimal installs where `GRUB_DISABLE_OS_PROBER=false` is set but the `os-prober` binary is not installed.
- **`/etc/fstab` Emergency Mode trap check (`DB018`)**: Flags NTFS entries in `/etc/fstab` missing `nofail`/`noauto` that drop Linux into Emergency Mode when Windows Fast Startup locks the drive or a secondary disk is detached.
- **Self-contained offline HTML5 diagnostic report (`dualbootdoc doctor --html report.html` & `bundle`)**: Zero-dependency dark/light responsive dashboard with strict XSS escaping.
- **Read-only Bluetooth LinkKey sync playbook (`dualbootdoc bt-guide`)**: Bilingual step-by-step guide covering both Classic Bluetooth (`LinkKey`) and BLE (`LTK`/`ERand`/`EDIV`).

## [0.3.0] - 2026-12-27

### Added
- **BitLocker / Windows Device Encryption detection (`DB013`)**: Detects BitLocker-encrypted partitions via `lsblk` and provides clean `cryptsetup open --type bitlk` / Windows Settings remediation guidance.
- **`systemd-boot` dual-boot check (`DB014`)**: Detects `systemd-boot` `loader.conf` (`timeout 0`) across `/boot/loader`, `/efi/loader`, and `/boot/efi/loader` for Arch, CachyOS, Pop!_OS, and Fedora users.
- **Native Ubuntu/Debian `.deb` packaging (`scripts/build_deb.py`)**: GitHub Releases now ship `dualbootdoc_<version>_all.deb` alongside `.whl`, `.tar.gz`, single-file `dualbootdoc.pyz`, and `SHA256SUMS.txt`.

## [0.2.0] - 2026-12-27

### Added
- **`dualbootdoc winps`**: Prints an auditable elevated Windows PowerShell snippet (fixing 8-hour UTC clock drift, disabling Fast Startup, and checking `powercfg /a`) as an alternative to `.reg` files.
- **`dualbootdoc grub-diff`**: Read-only unified diff preview for `/etc/default/grub` (`GRUB_DISABLE_OS_PROBER=false`, `GRUB_DEFAULT=saved`, `GRUB_SAVEDEFAULT=true`, `GRUB_TIMEOUT_STYLE=menu`, `GRUB_TIMEOUT=5`) without modifying system files.
- **Zero-pip `install.sh`** user-local installer (`~/.local/bin/dualbootdoc`) and terminal demo SVG (`assets/demo.svg`).

### Fixed
- **Hardened `umask=0077` `/boot/efi` `PermissionError` handling**: Safely catches `OSError`/`PermissionError` across all filesystem probes and falls back to `efibootmgr` for Windows Boot Manager detection on locked-down EFI partitions.

## [0.1.0] - 2026-12-27

### Added
- **12-rule read-only Windows + Linux dual-boot & laptop sleep diagnostic engine (`dualbootdoc doctor`)**:
  - Clock drift (`DB001`), read-only NTFS / `hiberfil.sys` Fast Startup detection (`DB002`, `DB003`, `DB012`), GRUB `os-prober`/`savedefault`/`timeout` checks (`DB004`–`DB006`), dual-boot Bluetooth LinkKey re-pairing awareness (`DB007`), laptop `s2idle` vs `deep` (S3) & `/proc/acpi/wakeup` USB wakeups & `tlp`/`power-profiles-daemon` conflicts (`DB008`–`DB010`), and low EFI System Partition space warning (`DB011`).
  - Supports English and Chinese (`--lang en|zh`), `--json`, and GitHub-Flavored Markdown (`--markdown` / `--md`) across `apt`, `pacman`, `dnf`, and `zypper` distributions.
- **Safe Windows `.reg` generator (`dualbootdoc winreg` & `dualbootdoc bundle`)**:
  - Generates valid CRLF Windows Registry Editor Version 5.00 `.reg` scripts setting `RealTimeIsUniversal=1` and `HiberbootEnabled=0`, alongside matching `--undo` restore scripts.
