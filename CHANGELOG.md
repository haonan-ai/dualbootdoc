# Changelog

All notable changes to `dualbootdoc` will be documented in this file.

## [0.1.0] - 2026-12-27

### Added
- **12-rule read-only Windows + Linux dual-boot & laptop sleep diagnostic engine (`dualbootdoc doctor`)**:
  - Clock drift (`DB001`), read-only NTFS / `hiberfil.sys` Fast Startup detection (`DB002`, `DB003`, `DB012`), GRUB `os-prober`/`savedefault`/`timeout` checks (`DB004`–`DB006`), dual-boot Bluetooth LinkKey re-pairing awareness (`DB007`), laptop `s2idle` vs `deep` (S3) & `/proc/acpi/wakeup` USB wakeups & `tlp`/`power-profiles-daemon` conflicts (`DB008`–`DB010`), and low EFI System Partition space warning (`DB011`).
  - Supports English and Chinese (`--lang en|zh`), `--json`, and GitHub-Flavored Markdown (`--markdown` / `--md`) across `apt`, `pacman`, `dnf`, and `zypper` distributions.
- **Safe Windows `.reg` generator (`dualbootdoc winreg` & `dualbootdoc bundle`)**:
  - Generates valid CRLF Windows Registry Editor Version 5.00 `.reg` scripts setting `RealTimeIsUniversal=1` and `HiberbootEnabled=0`, alongside matching `--undo` restore scripts.
