"""Structured 12-rule Windows + Linux dual-boot & laptop sleep diagnostic engine."""

from __future__ import annotations

from dualbootdoc.i18n import pick
from dualbootdoc.models import DualBootSnapshot, Finding

SUSPECT_WAKEUP_PREFIXES = ("XHC", "EHC", "OHC", "UHC", "USB", "GLAN", "RP")


def _update_grub_cmd(pkg_manager: str) -> str:
    if pkg_manager == "apt":
        return "sudo update-grub"
    if pkg_manager == "dnf":
        return "sudo grub2-mkconfig -o /boot/grub2/grub.cfg"
    if pkg_manager == "zypper":
        return "sudo grub2-mkconfig -o /boot/grub2/grub.cfg"
    return "sudo grub-mkconfig -o /boot/grub/grub.cfg"


def _ntfs_pkg_cmd(pkg_manager: str) -> str:
    if pkg_manager == "pacman":
        return "sudo pacman -S --needed ntfs-3g"
    if pkg_manager == "dnf":
        return "sudo dnf install ntfs-3g"
    if pkg_manager == "zypper":
        return "sudo zypper install ntfs-3g"
    return "sudo apt install ntfs-3g"


def run_diagnostics(snapshot: DualBootSnapshot) -> list[Finding]:
    """Evaluate all 12 dual-boot and laptop sleep/wake diagnostic rules."""
    findings: list[Finding] = []

    # DB001: Windows + Linux 8-hour RTC clock drift
    if snapshot.is_dual_boot and snapshot.rtc_in_local_tz is False:
        findings.append(
            Finding(
                code="DB001",
                severity="WARN",
                title_en="Dual-boot clock drift risk: Linux uses UTC hardware clock while Windows defaults to Local Time",
                title_zh="检测到双系统时间差 8 小时隐患：Linux 使用 UTC 硬件时钟，而 Windows 默认按本地时间读取",
                detail_en=(
                    "Windows is detected alongside `RTC in local TZ: no`. Every time you boot Windows and switch back, "
                    "the system clock jumps by your UTC offset (e.g. ±8 hours in China)."
                ),
                detail_zh=(
                    "系统存在 Windows 双系统环境且 Linux 硬件时钟为 UTC。每次切回 Windows 后系统时间都会快/慢 8 小时。"
                ),
                suggestion_en=(
                    "Recommended (keeps Linux UTC clean): run `dualbootdoc winreg --out fix-windows-dualboot.reg` and "
                    "double-click it on Windows (sets `RealTimeIsUniversal=1`). Quick Linux-side fallback: "
                    "`sudo timedatectl set-local-rtc 1 --adjust-system-clock`."
                ),
                suggestion_zh=(
                    "推荐方案（不破坏 Linux UTC 规范）：运行 `dualbootdoc winreg --out fix-windows-dualboot.reg` 生成注册表，"
                    "切回 Windows 双击导入即可；临时在 Linux 侧绕过可运行 `sudo timedatectl set-local-rtc 1 --adjust-system-clock`。"
                ),
                category="clock",
            )
        )

    # DB002: NTFS partition mounted read-only (Windows Fast Startup / dirty bit)
    ro_ntfs = [m for m in snapshot.ntfs_mounts if m.is_readonly]
    if ro_ntfs:
        mps = ", ".join(f"{m.mountpoint} ({m.device})" for m in ro_ntfs)
        findings.append(
            Finding(
                code="DB002",
                severity="ERROR",
                title_en=f"NTFS partition(s) mounted read-only: {mps}",
                title_zh=f"检测到 NTFS 分区以只读（ro）挂载：{mps}",
                detail_en=(
                    "Linux mounts Windows NTFS partitions read-only when Windows Fast Startup / hibernation left the volume "
                    "dirty. Do NOT blindly run `ntfsfix` on a hibernated drive—it can corrupt open Windows files."
                ),
                detail_zh=(
                    "Windows 开启「快速启动」或休眠关机后，NTFS 分区带有休眠脏标记，Linux 为防数据损坏会强制只读挂载。"
                    "切勿盲目执行 `ntfsfix` 强清脏位，以免损坏 Windows 未保存数据。"
                ),
                suggestion_en=(
                    "Boot Windows -> run `dualbootdoc winreg` `.reg` file (disables Fast Startup) -> perform a full Restart "
                    "(or `shutdown /s /t 0`) instead of normal Shutdown."
                ),
                suggestion_zh=(
                    "生成并导入 `dualbootdoc winreg` 注册表关闭 Windows 快速启动，或切回 Windows 执行一次「重启」（不要点普通关机）即可恢复可写。"
                ),
                category="ntfs",
            )
        )

    # DB003: Windows hibernation file (`hiberfil.sys`) detected on mounted NTFS volume
    if snapshot.hiberfil_paths:
        paths = ", ".join(snapshot.hiberfil_paths)
        findings.append(
            Finding(
                code="DB003",
                severity="WARN",
                title_en=f"Windows Fast Startup / hibernation file detected (`hiberfil.sys`): {paths}",
                title_zh=f"检测到 Windows 快速启动/休眠文件 `hiberfil.sys`：{paths}",
                detail_en=(
                    "Having Windows Fast Startup enabled keeps NTFS metadata cached in `hiberfil.sys`, causing read-only mounts "
                    "or silent data loss if files are edited from Linux."
                ),
                detail_zh=(
                    "保留 Windows 快速启动会导致 NTFS 元数据滞留在 `hiberfil.sys` 中，在 Linux 下读写该分区极易触发只读锁定或文件丢失。"
                ),
                suggestion_en="Disable Fast Startup cleanly on Windows via `dualbootdoc winreg` (`HiberbootEnabled=0`) or `powercfg /h off`.",
                suggestion_zh="在 Windows 下导入 `dualbootdoc winreg` 生成的注册表关闭快速启动（或管理员运行 `powercfg /h off`）。",
                category="ntfs",
            )
        )

    # DB004: GRUB disables os-prober while Windows EFI/NTFS is present
    if (
        snapshot.is_dual_boot
        and snapshot.grub.exists
        and snapshot.grub.disable_os_prober.lower() == "true"
    ):
        upd = _update_grub_cmd(snapshot.pkg_manager)
        findings.append(
            Finding(
                code="DB004",
                severity="WARN",
                title_en="GRUB has `GRUB_DISABLE_OS_PROBER=true` (Windows Boot Manager may be hidden from boot menu)",
                title_zh="GRUB 配置了 `GRUB_DISABLE_OS_PROBER=true`（开机菜单可能找不到 Windows 启动项）",
                detail_en=(
                    "Ubuntu 22.04+/Debian/Arch disable `os-prober` by default, so `update-grub` skips Windows Boot Manager "
                    "unless explicitly re-enabled."
                ),
                detail_zh=(
                    "现代 Ubuntu/Debian/Arch 的 GRUB 默认禁用 `os-prober`，导致更新内核后开机菜单里消失了 Windows 启动项。"
                ),
                suggestion_en=f"Set `GRUB_DISABLE_OS_PROBER=false` in `/etc/default/grub` and run `{upd}`.",
                suggestion_zh=f"在 `/etc/default/grub` 中改为 `GRUB_DISABLE_OS_PROBER=false` 后执行 `{upd}`。",
                category="grub",
            )
        )

    # DB005: GRUB does not remember last-booted OS on dual-boot machines
    if (
        snapshot.is_dual_boot
        and snapshot.grub.exists
        and (snapshot.grub.default_entry.lower() != "saved" or snapshot.grub.save_default.lower() != "true")
    ):
        upd = _update_grub_cmd(snapshot.pkg_manager)
        findings.append(
            Finding(
                code="DB005",
                severity="INFO",
                title_en="GRUB does not remember your last-selected OS (`GRUB_DEFAULT=saved` / `GRUB_SAVEDEFAULT=true`)",
                title_zh="GRUB 未开启「记住上次选择的系统」（Windows 重启更新时容易自动切回 Linux）",
                detail_en=(
                    "Without `GRUB_DEFAULT=saved` and `GRUB_SAVEDEFAULT=true`, rebooting during a Windows Update drops you back into Linux."
                ),
                detail_zh=(
                    "未开启记住上次启动项时，Windows 更新中途自动重启会直接跳回 Linux；开启后两端互不打扰。"
                ),
                suggestion_en=f"Set `GRUB_DEFAULT=saved` and `GRUB_SAVEDEFAULT=true` in `/etc/default/grub`, then run `{upd}`.",
                suggestion_zh=f"在 `/etc/default/grub` 添加 `GRUB_DEFAULT=saved` 与 `GRUB_SAVEDEFAULT=true`，再运行 `{upd}`。",
                category="grub",
            )
        )

    # DB006: GRUB timeout=0 or hidden on dual-boot machines
    if (
        snapshot.is_dual_boot
        and snapshot.grub.exists
        and (snapshot.grub.timeout == "0" or snapshot.grub.timeout_style.lower() == "hidden")
    ):
        upd = _update_grub_cmd(snapshot.pkg_manager)
        findings.append(
            Finding(
                code="DB006",
                severity="WARN",
                title_en=f"GRUB menu is hidden or 0s timeout (`GRUB_TIMEOUT={snapshot.grub.timeout or '?'}`, style=`{snapshot.grub.timeout_style or '?'}`)",
                title_zh=f"GRUB 开机菜单被隐藏或倒计时为 0 秒（`TIMEOUT={snapshot.grub.timeout or '?'}`, style=`{snapshot.grub.timeout_style or '?'}`）",
                detail_en="Hidden or 0-second GRUB menus force you to mash Shift/Esc blindly to pick Windows.",
                detail_zh="菜单隐藏或 0 秒跳过会导致双系统切换非常痛苦，需要盲按 Shift/Esc。",
                suggestion_en=f"Set `GRUB_TIMEOUT_STYLE=menu` and `GRUB_TIMEOUT=5` in `/etc/default/grub`, then run `{upd}`.",
                suggestion_zh=f"在 `/etc/default/grub` 中设为 `GRUB_TIMEOUT_STYLE=menu` 与 `GRUB_TIMEOUT=5`，再运行 `{upd}`。",
                category="grub",
            )
        )

    # DB007: Dual-boot Bluetooth re-pairing trap
    if snapshot.is_dual_boot and snapshot.bluetooth_paired_count > 0:
        findings.append(
            Finding(
                code="DB007",
                severity="INFO",
                title_en=f"{snapshot.bluetooth_paired_count} Bluetooth device(s) paired on a dual-boot system (shared MAC LinkKey conflict)",
                title_zh=f"双系统下检测到 {snapshot.bluetooth_paired_count} 个已配对蓝牙设备（切系统后需反复重新配对隐患）",
                detail_en=(
                    "Windows and Linux generate different Bluetooth LinkKeys for the same adapter MAC address, so pairing headphones/mice "
                    "on one OS kicks them off the other."
                ),
                detail_zh=(
                    "同一块蓝牙网卡在 Windows 和 Linux 下会生成不同的 LinkKey，导致耳机/鼠标每次切换系统都要删除重配。"
                ),
                suggestion_en=(
                    "Pair on Linux first, then on Windows, and copy the Windows `HKLM\\SYSTEM\\CurrentControlSet\\Services\\BTHPORT\\Parameters\\Keys` "
                    "LinkKey into `/var/lib/bluetooth/<ADAPTER>/<DEVICE>/info` (or use `bt-dualboot`)."
                ),
                suggestion_zh=(
                    "先在 Linux 配对再在 Windows 配对，然后将 Windows 注册表 `BTHPORT\\Parameters\\Keys` 里的 LinkKey 同步到 "
                    "`/var/lib/bluetooth/<适配器MAC>/<设备MAC>/info` 并重启 bluetooth 服务即可双系统无缝秒连。"
                ),
                category="bluetooth",
            )
        )

    # DB008: Laptop suspend stuck on s2idle when deep (S3) is available
    if snapshot.is_laptop and snapshot.mem_sleep_active == "s2idle" and "deep" in snapshot.mem_sleep_modes:
        findings.append(
            Finding(
                code="DB008",
                severity="WARN",
                title_en="Laptop suspend uses `s2idle` (Modern Standby) while hardware supports `deep` (S3) sleep",
                title_zh="笔记本当前休眠模式为 `s2idle`（浅睡眠），但硬件原生支持 `deep`（S3 深度睡眠）",
                detail_en=(
                    "`s2idle` frequently causes overnight battery drain (10–30%) and hot laptops inside backpacks when "
                    "NVMe/USB/Wi-Fi drivers fail to enter deep C-states."
                ),
                detail_zh=(
                    "`s2idle` 在部分笔记本上极易引发合盖放包里发烫、一晚掉电 15–30% 的问题；硬件已支持 `deep`（S3）时切换后待机功耗通常大幅下降。"
                ),
                suggestion_en=(
                    "Test `echo deep | sudo tee /sys/power/mem_sleep` before suspending; if wake works cleanly, "
                    "persist `mem_sleep_default=deep` in `GRUB_CMDLINE_LINUX_DEFAULT`."
                ),
                suggestion_zh=(
                    "可先临时测试 `echo deep | sudo tee /sys/power/mem_sleep` 后合盖测试唤醒，确认稳定后在内核启动参数加入 `mem_sleep_default=deep`。"
                ),
                category="sleep",
            )
        )

    # DB009: Spurious ACPI wakeup sources enabled on laptop
    if snapshot.is_laptop and snapshot.wakeup_entries:
        suspects = [
            w.device
            for w in snapshot.wakeup_entries
            if w.status == "enabled" and w.device.upper().startswith(SUSPECT_WAKEUP_PREFIXES)
        ]
        if suspects:
            joined = ", ".join(suspects[:8])
            findings.append(
                Finding(
                    code="DB009",
                    severity="INFO",
                    title_en=f"{len(suspects)} USB/PCIe ACPI wakeup source(s) enabled on laptop ({joined})",
                    title_zh=f"笔记本开启了 {len(suspects)} 个 USB/PCIe ACPI 唤醒源（{joined}）",
                    detail_en=(
                        "Enabled XHC/USB/RP wakeup lines in `/proc/acpi/wakeup` let a jostled wireless mouse receiver or dock "
                        "wake your laptop inside a backpack right after closing the lid."
                    ),
                    detail_zh=(
                        "`/proc/acpi/wakeup` 中启用的 XHC/USB 唤醒源常导致合盖放包后被鼠标接收器微震瞬间唤醒，引起包内狂转发热耗电。"
                    ),
                    suggestion_en="If your laptop wakes unexpectedly after closing the lid, toggle noisy `XHC*` entries via a systemd tmpfiles/udev rule.",
                    suggestion_zh="若遇到合盖放包后莫名唤醒发烫，可通过 udev / systemd 规则关闭对应 `XHC*` 设备的 wakeup。",
                    category="sleep",
                )
            )

    # DB010: Conflicting power management daemons (TLP vs power-profiles-daemon)
    if "tlp" in snapshot.active_power_daemons and "power-profiles-daemon" in snapshot.active_power_daemons:
        findings.append(
            Finding(
                code="DB010",
                severity="ERROR",
                title_en="Conflicting power daemons running simultaneously: `tlp` and `power-profiles-daemon`",
                title_zh="检测到冲突电源管理服务同时运行：`tlp` 与 `power-profiles-daemon`",
                detail_en="Running both causes competing CPU governor / PCIe ASPM writes and erratic fan/battery behavior.",
                detail_zh="两者同时运行会互相覆盖 CPU 调频策略与节能阈值，导致续航不升反降、风扇异常狂转。",
                suggestion_en="Keep only one: disable `power-profiles-daemon` if you prefer `tlp`, or uninstall `tlp` to keep desktop GUI power modes.",
                suggestion_zh="二选一保留一个：喜欢精细调优就屏蔽 `power-profiles-daemon`；想用桌面自带电源模式则卸载 `tlp`。",
                category="sleep",
            )
        )

    # DB011: EFI System Partition critically low on space (< 30 MB)
    if snapshot.esp_free_mb is not None and snapshot.esp_free_mb < 30.0:
        findings.append(
            Finding(
                code="DB011",
                severity="ERROR",
                title_en=f"EFI System Partition ({snapshot.esp_mountpoint}) has only {snapshot.esp_free_mb:.1f} MB free",
                title_zh=f"EFI 系统分区（{snapshot.esp_mountpoint}）仅剩 {snapshot.esp_free_mb:.1f} MB 可用空间",
                detail_en=(
                    "Windows creates a tiny 100 MB ESP by default; running out of ESP space breaks Linux kernel/initrd upgrades "
                    "and Windows security updates."
                ),
                detail_zh=(
                    "Windows 默认只分 100 MB ESP 分区，剩余空间低于 30 MB 会导致 Ubuntu/Fedora 内核更新或 Windows 补丁直接失败。"
                ),
                suggestion_en=f"Inspect unused old firmware/bootloader files under `{snapshot.esp_mountpoint}/EFI/` before the next kernel update.",
                suggestion_zh=f"下次更新内核前请先检查 `{snapshot.esp_mountpoint}/EFI/` 清理遗留旧引导或多余固件文件。",
                category="esp",
            )
        )

    # DB012: NTFS partitions present without kernel ntfs3 or ntfs-3g
    if (snapshot.has_ntfs_partition or snapshot.ntfs_mounts) and not snapshot.kernel_has_ntfs3 and not snapshot.ntfs3g_installed:
        cmd = _ntfs_pkg_cmd(snapshot.pkg_manager)
        findings.append(
            Finding(
                code="DB012",
                severity="WARN",
                title_en="NTFS partition detected, but neither kernel `ntfs3` nor `ntfs-3g` was detected",
                title_zh="检测到 NTFS 分区，但系统未检测到内核 `ntfs3` 驱动或 `ntfs-3g`",
                detail_en="Without `ntfs3` (Linux 5.15+) or `ntfs-3g`, mounting Windows drives read-write will fail.",
                detail_zh="缺少 `ntfs3` 或 `ntfs-3g` 会导致无法正常挂载读写 Windows 分区。",
                suggestion_en=f"Install NTFS userspace driver: `{cmd}`",
                suggestion_zh=f"安装 NTFS 驱动：`{cmd}`",
                category="ntfs",
            )
        )

    # DB013: BitLocker / Windows Device Encryption partitions detected
    if snapshot.bitlocker_devices:
        devs = ", ".join(snapshot.bitlocker_devices)
        findings.append(
            Finding(
                code="DB013",
                severity="INFO",
                title_en=f"Windows BitLocker-encrypted partition(s) detected: {devs}",
                title_zh=f"检测到 Windows BitLocker 加密分区：{devs}",
                detail_en=(
                    "Mounting a BitLocker partition directly as NTFS fails with `unknown filesystem type 'BitLocker'`. "
                    "Modern Windows 11 laptops often enable Device Encryption automatically."
                ),
                detail_zh=(
                    "现代 Windows 11 笔记本默认常开启设备加密/BitLocker，在 Linux 下直接按 NTFS 挂载会报 "
                    "`unknown filesystem type 'BitLocker'`。"
                ),
                suggestion_en=(
                    "Unlock cleanly on Linux with `sudo cryptsetup open --type bitlk <dev> win_data` (requires your 48-digit "
                    "BitLocker recovery key) or disable Device Encryption cleanly inside Windows Settings."
                ),
                suggestion_zh=(
                    "在 Linux 侧可用 `sudo cryptsetup open --type bitlk <设备> win_data` 配合 48 位恢复密钥安全解锁，或在 Windows "
                    "设置中关闭设备加密后再跨系统共享。"
                ),
                category="ntfs",
            )
        )

    # DB014: systemd-boot with timeout 0 on dual-boot machines (Arch/CachyOS/Pop!_OS/Fedora)
    if snapshot.is_dual_boot and snapshot.has_systemd_boot and snapshot.systemd_boot_timeout == "0":
        findings.append(
            Finding(
                code="DB014",
                severity="WARN",
                title_en="`systemd-boot` has `timeout 0` in `loader.conf` (boot menu skipped on dual-boot)",
                title_zh="检测到 `systemd-boot` 的 `loader.conf` 设置了 `timeout 0`（双系统开机菜单被跳过）",
                detail_en=(
                    "With `timeout 0`, `systemd-boot` jumps straight into Linux unless you hold Space during POST."
                ),
                detail_zh=(
                    "`timeout 0` 会让 `systemd-boot` 直接跳过开机选择界面（除非开机狂按空格键）。"
                ),
                suggestion_en="Set `timeout 5` in your ESP's `loader/loader.conf` (e.g. `/boot/loader/loader.conf` or `/efi/loader/loader.conf`).",
                suggestion_zh="将 ESP 分区下 `loader/loader.conf` 中的 `timeout 0` 改为 `timeout 5` 即可正常显示 Windows / Linux 启动菜单。",
                category="grub",
            )
        )

    if not findings:
        findings.append(
            Finding(
                code="DB000",
                severity="OK",
                title_en="Dual-boot and sleep/wake configuration looks healthy!",
                title_zh="双系统与休眠唤醒状态健康！",
                detail_en="No clock drift, NTFS read-only locks, GRUB hiding traps, or power daemon conflicts detected.",
                detail_zh="未检测到时间差 8 小时、NTFS 只读锁、GRUB 隐藏或电源服务冲突。",
            )
        )

    return findings


def render_doctor_report(snapshot: DualBootSnapshot, findings: list[Finding], *, lang: str = "en") -> str:
    lines: list[str] = [
        "=" * 70,
        pick(lang, "  dualbootdoc — Windows + Linux Dual-Boot & Sleep Health Report", "  dualbootdoc — Windows + Linux 双系统与休眠体检报告"),
        "=" * 70,
        "",
        pick(lang, "[System Summary]", "[系统概览]"),
        f"  OS          : {snapshot.os_name} ({snapshot.pkg_manager})",
        f"  Dual-Boot   : {'yes' if snapshot.is_dual_boot else 'no'} (Windows EFI={snapshot.has_windows_efi}, NTFS={snapshot.has_ntfs_partition})",
        f"  RTC LocalTZ : {snapshot.rtc_in_local_tz}",
        f"  Sleep Mode  : {snapshot.mem_sleep_active or 'n/a'} (modes: {', '.join(snapshot.mem_sleep_modes) or 'n/a'}) | laptop={snapshot.is_laptop}",
        f"  ESP Space   : {f'{snapshot.esp_free_mb:.1f} MB free ({snapshot.esp_mountpoint})' if snapshot.esp_free_mb is not None else 'n/a'}",
        "",
        pick(lang, f"[Diagnostic Findings ({len(findings)})]", f"[诊断结果（共 {len(findings)} 项）]"),
    ]
    for f in findings:
        title = f.title_zh if lang == "zh" else f.title_en
        detail = f.detail_zh if lang == "zh" else f.detail_en
        sug = f.suggestion_zh if lang == "zh" else f.suggestion_en
        lines.append(f"  [{f.severity:<5}] {f.code}: {title}")
        lines.append(f"          {detail}")
        if sug:
            lines.append(f"          -> {sug}")
    return "\n".join(lines)


def render_doctor_markdown(snapshot: DualBootSnapshot, findings: list[Finding], *, lang: str = "en") -> str:
    header = (
        "## dualbootdoc 双系统与休眠体检报告"
        if lang == "zh"
        else "## dualbootdoc Dual-Boot & Sleep Health Report"
    )
    lines = [
        header,
        "",
        f"- **OS**: `{snapshot.os_name}` (`{snapshot.pkg_manager}`)",
        f"- **Dual-Boot Detected**: `{'yes' if snapshot.is_dual_boot else 'no'}` (Windows EFI=`{snapshot.has_windows_efi}`, NTFS=`{snapshot.has_ntfs_partition}`)",
        f"- **RTC Local TZ**: `{snapshot.rtc_in_local_tz}` | **Sleep**: `{snapshot.mem_sleep_active or 'n/a'}`",
        "",
        "| Code | Severity | Finding | Category |",
        "| :--- | :---: | :--- | :---: |",
    ]
    for f in findings:
        title = (f.title_zh if lang == "zh" else f.title_en).replace("|", "\\|")
        lines.append(f"| `{f.code}` | `{f.severity}` | {title} | `{f.category or 'ok'}` |")
    return "\n".join(lines)
