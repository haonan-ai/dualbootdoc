"""Structured 20-rule Windows + Linux dual-boot & laptop sleep diagnostic engine + HTML/Markdown renderers."""

from __future__ import annotations

import html
import json

from dualbootdoc import __version__
from dualbootdoc.i18n import pick
from dualbootdoc.models import DualBootSnapshot, Finding

SUSPECT_WAKEUP_PREFIXES = ("XHC", "EHC", "OHC", "UHC", "USB", "GLAN", "RP")


def _update_grub_cmd(pkg_manager: str) -> str:
    if pkg_manager == "apt":
        return "sudo update-grub"
    if pkg_manager in {"dnf", "zypper"}:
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


def _os_prober_pkg_cmd(pkg_manager: str) -> str:
    if pkg_manager == "pacman":
        return "sudo pacman -S --needed os-prober"
    if pkg_manager == "dnf":
        return "sudo dnf install os-prober"
    if pkg_manager == "zypper":
        return "sudo zypper install os-prober"
    return "sudo apt install os-prober"


def run_diagnostics(snapshot: DualBootSnapshot) -> list[Finding]:
    """Evaluate all 20 dual-boot and laptop sleep/wake diagnostic rules."""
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
                    "Run `dualbootdoc bt-guide` for the exact read-only step-by-step LinkKey sync playbook between Windows "
                    "(`BTHPORT\\Parameters\\Keys`) and `/var/lib/bluetooth/<ADAPTER>/<DEVICE>/info`."
                ),
                suggestion_zh=(
                    "运行 `dualbootdoc bt-guide --lang zh` 查看完整无损同步步骤：将 Windows 注册表 `BTHPORT\\Parameters\\Keys` "
                    "的 LinkKey 同步到 `/var/lib/bluetooth/<适配器MAC>/<设备MAC>/info` 即可双系统无缝秒连。"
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

    # DB015: NVIDIA proprietary driver loaded without VRAM preservation or sleep systemd hooks
    if snapshot.nvidia_driver_loaded and (
        snapshot.nvidia_preserve_vram is False or bool(snapshot.nvidia_disabled_sleep_services)
    ):
        problems_en: list[str] = []
        problems_zh: list[str] = []
        if snapshot.nvidia_preserve_vram is False:
            problems_en.append("`PreserveVideoMemoryAllocations=0`")
            problems_zh.append("`PreserveVideoMemoryAllocations=0`（未保留显存状态）")
        if snapshot.nvidia_disabled_sleep_services:
            svcs = ", ".join(snapshot.nvidia_disabled_sleep_services)
            problems_en.append(f"disabled systemd hooks: {svcs}")
            problems_zh.append(f"未启用的休眠钩子服务：{svcs}")
        findings.append(
            Finding(
                code="DB015",
                severity="WARN",
                title_en=f"NVIDIA suspend/resume black-screen risk ({'; '.join(problems_en)})",
                title_zh=f"检测到 NVIDIA 休眠唤醒黑屏/花屏隐患（{'；'.join(problems_zh)}）",
                detail_en=(
                    "With proprietary NVIDIA drivers on Wayland/X11, waking from suspend often freezes the desktop or corrupts "
                    "OpenGL/Vulkan textures unless `NVreg_PreserveVideoMemoryAllocations=1` and the `nvidia-suspend`/`resume`/`hibernate` "
                    "systemd units are enabled."
                ),
                detail_zh=(
                    "Linux 下使用 NVIDIA 专有驱动时，若未开启 `NVreg_PreserveVideoMemoryAllocations=1` 或未启用 "
                    "`nvidia-suspend`/`nvidia-resume`/`nvidia-hibernate` 服务，合盖/待机唤醒极易黑屏死机或桌面纹理撕裂。"
                ),
                suggestion_en=(
                    "Add `options nvidia NVreg_PreserveVideoMemoryAllocations=1` to `/etc/modprobe.d/nvidia-power.conf`, "
                    "regenerate initramfs, and run `sudo systemctl enable nvidia-suspend nvidia-resume nvidia-hibernate`."
                ),
                suggestion_zh=(
                    "在 `/etc/modprobe.d/nvidia-power.conf` 写入 `options nvidia NVreg_PreserveVideoMemoryAllocations=1` 并更新 initramfs，"
                    "再执行 `sudo systemctl enable nvidia-suspend nvidia-resume nvidia-hibernate`。"
                ),
                category="sleep",
            )
        )

    # DB016: Secure Boot Kernel Lockdown active (blocks Linux hibernation / unsigned DKMS)
    if snapshot.kernel_lockdown_mode in {"integrity", "confidentiality"} and (snapshot.is_dual_boot or snapshot.is_laptop):
        findings.append(
            Finding(
                code="DB016",
                severity="INFO",
                title_en=f"Kernel Lockdown is active (`{snapshot.kernel_lockdown_mode}`, typically enabled by Windows 11 Secure Boot)",
                title_zh=f"内核处于 Secure Boot Lockdown 状态（`{snapshot.kernel_lockdown_mode}`，休眠到磁盘将被内核拦截）",
                detail_en=(
                    "When Windows 11 requires Secure Boot, Linux automatically enforces Kernel Lockdown, which makes "
                    "`systemctl hibernate` fail with `Operation not permitted` and rejects unsigned DKMS kernel modules."
                ),
                detail_zh=(
                    "Windows 11 双系统开启 Secure Boot 后，Linux 会自动启用 Kernel Lockdown，导致 `systemctl hibernate` "
                    "直接报 `Operation not permitted`（且拒绝加载未签名 DKMS 驱动模块）。"
                ),
                suggestion_en=(
                    "This is expected under Secure Boot. Use suspend-to-RAM (`deep`) instead of hibernate, or enroll a MOK key "
                    "(`mokutil`) if you need custom DKMS modules while keeping Windows 11 Secure Boot enabled."
                ),
                suggestion_zh=(
                    "这是 Secure Boot 下的正常安全限制：日常请改用内存待机（`deep`），若需加载自编译驱动请用 `mokutil` 注册 MOK 密钥，无需为省事强关 Secure Boot 影响 Windows 11。"
                ),
                category="sleep",
            )
        )

    # DB017: GRUB os-prober is enabled (or not disabled) on dual-boot, but `os-prober` binary is not installed
    if (
        snapshot.is_dual_boot
        and snapshot.grub.exists
        and snapshot.grub.disable_os_prober.lower() != "true"
        and snapshot.os_prober_installed is False
    ):
        inst_cmd = _os_prober_pkg_cmd(snapshot.pkg_manager)
        upd = _update_grub_cmd(snapshot.pkg_manager)
        findings.append(
            Finding(
                code="DB017",
                severity="WARN",
                title_en="GRUB is configured for dual-boot, but the `os-prober` package is not installed",
                title_zh="GRUB 未禁用 `os-prober`，但系统里根本没有安装 `os-prober` 软件包",
                detail_en=(
                    "Even with `GRUB_DISABLE_OS_PROBER=false`, regenerating `grub.cfg` silently skips Windows Boot Manager "
                    "if the `os-prober` binary is missing (a classic Arch/CachyOS/minimal install trap)."
                ),
                detail_zh=(
                    "即使改了 `GRUB_DISABLE_OS_PROBER=false`，如果没装 `os-prober`（Arch/CachyOS/最小化安装极常见），"
                    "重新生成 GRUB 配置时依然扫不出 Windows 启动项。"
                ),
                suggestion_en=f"Install it first: `{inst_cmd}`, then run `{upd}`.",
                suggestion_zh=f"先安装：`{inst_cmd}`，再运行 `{upd}` 即可扫描出 Windows。",
                category="grub",
            )
        )

    # DB018: `/etc/fstab` hard-mounts NTFS volume without `nofail` (Emergency Mode boot trap)
    if snapshot.fstab_unsafe_ntfs:
        mps = ", ".join(snapshot.fstab_unsafe_ntfs)
        findings.append(
            Finding(
                code="DB018",
                severity="ERROR",
                title_en=f"`/etc/fstab` mounts NTFS partition(s) without `nofail`: {mps}",
                title_zh=f"`/etc/fstab` 挂载了 NTFS 分区但缺少 `nofail` 选项：{mps}",
                detail_en=(
                    "Hard-mounting a Windows NTFS drive in `/etc/fstab` without `nofail` will drop Linux straight into "
                    "Emergency Mode (`Give root password for maintenance`) whenever Windows Fast Startup leaves the disk dirty "
                    "or a secondary drive is unplugged."
                ),
                detail_zh=(
                    "在 `/etc/fstab` 自动挂载 Windows NTFS 分区却不加 `nofail`，一旦 Windows 快速启动锁盘或副盘未接上，"
                    "Linux 开机会直接卡死进入 Emergency Mode 急救命令行！"
                ),
                suggestion_en=(
                    "Append `nofail,x-systemd.device-timeout=5` to the NTFS mount options in `/etc/fstab` and test with "
                    "`sudo mount -a` before rebooting."
                ),
                suggestion_zh=(
                    "请为 `/etc/fstab` 中对应 NTFS 行的挂载选项加上 `nofail,x-systemd.device-timeout=5`，并用 `sudo mount -a` 校验无误后再重启。"
                ),
                category="ntfs",
            )
        )

    # DB019: Hibernation `resume=` / disk swap readiness mismatch
    if snapshot.has_resume_cmdline and (
        snapshot.disk_swap_mb <= 0.0
        or (snapshot.ram_mb is not None and snapshot.ram_mb > 0 and snapshot.disk_swap_mb < snapshot.ram_mb * 0.9)
    ):
        ram_str = f"{snapshot.ram_mb:.0f} MiB" if snapshot.ram_mb is not None else "unknown"
        findings.append(
            Finding(
                code="DB019",
                severity="WARN",
                title_en=(
                    f"Kernel `resume=` is set, but disk swap ({snapshot.disk_swap_mb:.0f} MiB) is smaller than RAM ({ram_str})"
                ),
                title_zh=(
                    f"内核已配置 `resume=` 休眠参数，但磁盘 Swap（{snapshot.disk_swap_mb:.0f} MiB）小于物理内存（{ram_str}）"
                ),
                detail_en=(
                    "Hibernating (`systemctl hibernate`) to disk requires non-zram disk swap roughly matching RAM size; "
                    "otherwise hibernation aborts mid-image or fails to resume cleanly."
                ),
                detail_zh=(
                    "休眠到磁盘（`systemctl hibernate`）需要足够大的非 zram 磁盘交换分区/交换文件；当前磁盘 Swap 不足会导致休眠写入失败或唤醒丢状态。"
                ),
                suggestion_en=(
                    "Resize your disk swap partition/swapfile to at least RAM size (zram does not persist across power-off) "
                    "and update `resume=` / `resume_offset=` in your bootloader config."
                ),
                suggestion_zh=(
                    "请将磁盘 Swap 扩容至不小于物理内存大小（zram 断电即失不能用于休眠），并同步更新引导参数中的 `resume=` / `resume_offset=`。"
                ),
                category="sleep",
            )
        )
    elif (
        snapshot.is_laptop
        and snapshot.kernel_lockdown_mode not in {"integrity", "confidentiality"}
        and (not snapshot.has_resume_cmdline or snapshot.disk_swap_mb <= 0.0)
        and snapshot.ram_mb is not None
    ):
        findings.append(
            Finding(
                code="DB019",
                severity="INFO",
                title_en="Laptop is not configured for disk hibernation (missing `resume=` kernel param or non-zram disk swap)",
                title_zh="笔记本尚未配置磁盘休眠（缺少 `resume=` 内核参数或无非 zram 磁盘 Swap）",
                detail_en=(
                    f"Detected `resume=`={snapshot.has_resume_cmdline}, disk swap={snapshot.disk_swap_mb:.0f} MiB "
                    f"(RAM={snapshot.ram_mb:.0f} MiB). `systemctl hibernate` and low-battery hibernate will fail until both are configured."
                ),
                detail_zh=(
                    f"当前 `resume=`={snapshot.has_resume_cmdline}、磁盘 Swap={snapshot.disk_swap_mb:.0f} MiB（内存={snapshot.ram_mb:.0f} MiB）。"
                    "若希望低电量自动休眠到磁盘，需同时具备足够磁盘 Swap 与 `resume=` 内核参数。"
                ),
                suggestion_en=(
                    "If you only use suspend-to-RAM (`deep`/`s2idle`), you can ignore this. To enable hibernate, create a disk swap "
                    ">= RAM and pass `resume=UUID=...` (plus `resume_offset=` for swapfiles)."
                ),
                suggestion_zh=(
                    "若日常只用内存待机可忽略；如需磁盘休眠，请创建 >= 内存大小的磁盘 Swap 并配置 `resume=UUID=...`。"
                ),
                category="sleep",
            )
        )

    # DB020: UEFI BootOrder hijacked by Windows Boot Manager ahead of Linux bootloader
    if snapshot.is_dual_boot and snapshot.efi_boot_order and snapshot.efi_boot_entries:
        first_id = snapshot.efi_boot_order[0]
        first_label = snapshot.efi_boot_entries.get(first_id, "")
        linux_tokens = (
            "ubuntu",
            "debian",
            "fedora",
            "arch",
            "cachyos",
            "endeavouros",
            "manjaro",
            "opensuse",
            "grub",
            "linux boot manager",
            "systemd-boot",
            "pop!_os",
            "refind",
            "bazzite",
            "nixos",
            "gentoo",
        )
        if "windows boot manager" in first_label.lower():
            linux_id = next(
                (
                    bid
                    for bid in snapshot.efi_boot_order[1:]
                    if any(tok in snapshot.efi_boot_entries.get(bid, "").lower() for tok in linux_tokens)
                ),
                None,
            )
            if linux_id:
                linux_label = snapshot.efi_boot_entries[linux_id]
                reordered = ",".join([linux_id, *[b for b in snapshot.efi_boot_order if b != linux_id]])
                findings.append(
                    Finding(
                        code="DB020",
                        severity="WARN",
                        title_en=(
                            f"UEFI BootOrder puts `{first_label}` ({first_id}) ahead of Linux `{linux_label}` ({linux_id})"
                        ),
                        title_zh=(
                            f"UEFI 启动顺序被 `{first_label}`（{first_id}）排在了 Linux `{linux_label}`（{linux_id}）前面"
                        ),
                        detail_en=(
                            "Windows Update routinely rewrites UEFI `BootOrder` so your machine boots straight into Windows "
                            "and skips GRUB / systemd-boot unless you press F12 every time."
                        ),
                        detail_zh=(
                            "Windows 系统更新常会静默改写主板 UEFI `BootOrder`，把 Windows 顶到第一位导致开机直接进 Windows、看不到 GRUB / systemd-boot 菜单。"
                        ),
                        suggestion_en=f"Restore Linux as first UEFI boot entry: `sudo efibootmgr -o {reordered}`",
                        suggestion_zh=f"一条命令将 Linux 恢复为第一 UEFI 启动项：`sudo efibootmgr -o {reordered}`",
                        category="grub",
                    )
                )

    # DB021: Laptop `/etc/systemd/logind.conf` has `HandleLidSwitch=ignore` (laptop stays awake & overheats in backpack!)
    if snapshot.is_laptop and snapshot.logind_handle_lid_switch in {"ignore", "lock"}:
        findings.append(
            Finding(
                code="DB021",
                severity="WARN",
                title_en=f"Laptop `systemd-logind` sets `HandleLidSwitch={snapshot.logind_handle_lid_switch}` (will NOT sleep when lid closes)",
                title_zh=f"笔记本 `systemd-logind` 配置了 `HandleLidSwitch={snapshot.logind_handle_lid_switch}`（合盖不会休眠，放包极易发烫掉电）",
                detail_en=(
                    "Closing the lid while `HandleLidSwitch=ignore` or `lock` leaves the CPU running at full power inside a closed bag, "
                    "causing thermal shutdowns and rapid battery drain."
                ),
                detail_zh=(
                    "配置为 `ignore` 或 `lock` 时，笔记本合盖后整机仍在全速运行，放进电脑包极易过热烫手甚至耗光电量。"
                ),
                suggestion_en=(
                    "Set `HandleLidSwitch=suspend` (and optionally `HandleLidSwitchExternalPower=ignore` if you want docked clamshell mode) "
                    "in `/etc/systemd/logind.conf`."
                ),
                suggestion_zh=(
                    "建议在 `/etc/systemd/logind.conf` 将 `HandleLidSwitch` 改为 `suspend`（若仅插电外接显示器不休眠，请改设 `HandleLidSwitchExternalPower=ignore`）。"
                ),
                category="sleep",
            )
        )

    # DB022: Stale `/etc/initramfs-tools/conf.d/resume` UUID missing from `/dev/disk/by-uuid` (30-90s Ubuntu/Debian boot hang!)
    if snapshot.stale_initramfs_resume_uuid:
        findings.append(
            Finding(
                code="DB022",
                severity="WARN",
                title_en=(
                    f"Stale `/etc/initramfs-tools/conf.d/resume` UUID `{snapshot.stale_initramfs_resume_uuid}` not found on disk (causes 30–90s boot hang)"
                ),
                title_zh=(
                    f"`/etc/initramfs-tools/conf.d/resume` 指向不存在的旧分区 UUID `{snapshot.stale_initramfs_resume_uuid}`（会导致开机黑屏卡顿 30–90 秒）"
                ),
                detail_en=(
                    "Resizing Windows/Linux partitions or recreating swap changes its UUID. An orphaned `RESUME=UUID=...` entry "
                    "makes initramfs stall at `Gave up waiting for suspend/resume device` on every single boot."
                ),
                detail_zh=(
                    "在双系统下调整分区或重建 Swap 后 UUID 会变化，残留的 `RESUME=UUID=...` 会让 Ubuntu/Debian 每次开机都卡在 `Gave up waiting for suspend/resume device` 长达半分钟以上。"
                ),
                suggestion_en=(
                    "Update `/etc/initramfs-tools/conf.d/resume` to your current swap UUID (or `RESUME=none` if not hibernating) "
                    "and run `sudo update-initramfs -u`."
                ),
                suggestion_zh=(
                    "请将 `/etc/initramfs-tools/conf.d/resume` 更新为当前 Swap UUID（如不用磁盘休眠可写 `RESUME=none`），然后运行 `sudo update-initramfs -u`。"
                ),
                category="sleep",
            )
        )

    # DB023: `/etc/fstab` hard-mounts a missing `UUID=...` without `nofail`/`noauto` (90s boot hang -> Emergency Mode!)
    if snapshot.fstab_missing_uuids:
        listed = ", ".join(snapshot.fstab_missing_uuids[:4])
        findings.append(
            Finding(
                code="DB023",
                severity="ERROR",
                title_en=f"`/etc/fstab` references missing `UUID=` device(s) without `nofail`: {listed}",
                title_zh=f"`/etc/fstab` 中有缺失的 `UUID=` 分区且未加 `nofail`（重启将卡 90 秒掉进 Emergency Mode）：{listed}",
                detail_en=(
                    "After reformatting or deleting a shared partition from Windows Disk Management, stale `UUID=` lines in "
                    "`/etc/fstab` without `nofail` or `noauto` block systemd boot for 90 seconds and drop into Emergency Mode."
                ),
                detail_zh=(
                    "在 Windows 磁盘管理中格式化或删除共享分区后，Linux `/etc/fstab` 中残留的旧 `UUID=` 行若无 `nofail`，重启时会卡满 90 秒并掉入急救命令行。"
                ),
                suggestion_en="Comment out or update the stale `UUID=` line in `/etc/fstab` (or add `nofail`) and verify with `sudo mount -a` before rebooting.",
                suggestion_zh="请注释或更新 `/etc/fstab` 中的旧 `UUID=` 行（或加上 `nofail`），重启前用 `sudo mount -a` 校验无报错。",
                category="ntfs",
            )
        )

    # DB024: Kernel cmdline explicitly pins `mem_sleep_default=s2idle` while hardware supports `deep` (S3)
    if (
        snapshot.is_laptop
        and snapshot.cmdline_mem_sleep_default == "s2idle"
        and "deep" in snapshot.mem_sleep_modes
    ):
        findings.append(
            Finding(
                code="DB024",
                severity="WARN",
                title_en="Kernel boot parameter explicitly forces `mem_sleep_default=s2idle` despite S3 `deep` support",
                title_zh="内核启动参数显式写死了 `mem_sleep_default=s2idle`，强制屏蔽了硬件支持的 S3 `deep` 深度睡眠",
                detail_en=(
                    "`/proc/cmdline` contains `mem_sleep_default=s2idle` while `/sys/power/mem_sleep` lists `deep`. "
                    "This keeps the laptop on Modern Standby (`s2idle`), increasing backpack heat and overnight battery drain."
                ),
                detail_zh=(
                    "`/proc/cmdline` 中存在 `mem_sleep_default=s2idle`，而硬件实际支持真正的 S3 `deep` 睡眠，导致合盖待机耗电发热居高不下。"
                ),
                suggestion_en="Remove `mem_sleep_default=s2idle` (or replace with `mem_sleep_default=deep`) in `/etc/default/grub` and rebuild GRUB config.",
                suggestion_zh="在 `/etc/default/grub` 中移除 `mem_sleep_default=s2idle`（或改为 `mem_sleep_default=deep`）并重新生成 GRUB 配置。",
                category="sleep",
            )
        )

    # DB025: NTP network time sync is inactive on a dual-boot host (clock drifts across reboots)
    if snapshot.is_dual_boot and snapshot.ntp_service_active is False:
        findings.append(
            Finding(
                code="DB025",
                severity="WARN",
                title_en="NTP time synchronization is inactive (`timedatectl`: `NTP service: inactive`) on a dual-boot host",
                title_zh="双系统主机未启用 NTP 自动网络校时（`timedatectl` 显示 `NTP service: inactive`）",
                detail_en=(
                    "Without active NTP sync (`systemd-timesyncd` or `chronyd`), hardware RTC drift after switching between Windows and Linux "
                    "is never corrected automatically and can break TLS certificates or Git/JWT timestamps."
                ),
                detail_zh=(
                    "未开启 NTP 自动校时时，Windows 与 Linux 交替开关机产生的硬件时钟漂移不会自动纠偏，时间偏差过大还会导致 HTTPS/TLS 证书校验失败。"
                ),
                suggestion_en="Enable automatic NTP sync: `sudo timedatectl set-ntp true`.",
                suggestion_zh="开启系统自动网络校时：`sudo timedatectl set-ntp true`。",
                category="clock",
            )
        )

    # DB026: Permanent `nomodeset` / `acpi=off` install workaround left in kernel cmdline
    if snapshot.cmdline_recovery_flags:
        flags = ", ".join(snapshot.cmdline_recovery_flags)
        findings.append(
            Finding(
                code="DB026",
                severity="WARN",
                title_en=f"Recovery kernel boot flag(s) left active in `/proc/cmdline` ({flags})",
                title_zh=f"内核启动参数残留了装机排错选项（{flags}）",
                detail_en=(
                    "Leaving `nomodeset` or `acpi=off` enabled after installing Linux disables GPU kernel mode setting "
                    "(forcing slow software rendering, locking display resolution, and breaking laptop suspend/brightness controls)."
                ),
                detail_zh=(
                    "装完双系统后若忘记删除 `nomodeset` / `acpi=off`，会导致显卡无法启用硬件加速、分辨率/亮度失灵且睡眠唤醒彻底损坏。"
                ),
                suggestion_en=f"Remove `{flags}` from `GRUB_CMDLINE_LINUX_DEFAULT` in `/etc/default/grub` (after installing proper GPU drivers) and rebuild GRUB.",
                suggestion_zh=f"确认显卡驱动已就绪后，从 `/etc/default/grub` 的 `GRUB_CMDLINE_LINUX_DEFAULT` 中移除 `{flags}` 并重新生成 GRUB 配置。",
                category="boot",
            )
        )

    # DB027: `/etc/systemd/sleep.conf` explicitly disables Suspend or Hibernation on a laptop
    if snapshot.is_laptop and snapshot.sleep_conf_disabled_modes:
        modes = ", ".join(snapshot.sleep_conf_disabled_modes)
        findings.append(
            Finding(
                code="DB027",
                severity="WARN",
                title_en=f"`systemd/sleep.conf` explicitly disables laptop sleep/hibernate ({modes})",
                title_zh=f"`/etc/systemd/sleep.conf` 显式禁用了笔记本睡眠/休眠（{modes}）",
                detail_en=(
                    f"Found `{modes}` in `/etc/systemd/sleep.conf` or `sleep.conf.d/*.conf`. "
                    "Laptop lid close and `systemctl suspend` / `hibernate` will silently fail or stay awake."
                ),
                detail_zh=(
                    f"在 `/etc/systemd/sleep.conf` 或 `sleep.conf.d/*.conf` 中检测到 `{modes}`，"
                    "会导致笔记本合盖或执行睡眠/休眠命令时直接拒执行并持续耗电。"
                ),
                suggestion_en="Remove or set the disabled flags back to `yes` in `/etc/systemd/sleep.conf` (or drop-in under `sleep.conf.d/`).",
                suggestion_zh="在 `/etc/systemd/sleep.conf`（或 `sleep.conf.d/`）中移除禁用项或改回 `yes`。",
                category="sleep",
            )
        )

    if not findings:
        findings.append(
            Finding(
                code="DB000",
                severity="OK",
                title_en="Dual-boot and sleep/wake configuration looks healthy!",
                title_zh="双系统与休眠唤醒状态健康！",
                detail_en="No clock drift, NTFS read-only/fstab locks, GRUB hiding traps, NVIDIA suspend bugs, or power daemon conflicts detected.",
                detail_zh="未检测到时间差 8 小时、NTFS 只读/fstab 风险、GRUB 隐藏、NVIDIA 休眠坑或电源服务冲突。",
            )
        )

    return findings


def render_doctor_sarif(snapshot: DualBootSnapshot, findings: list[Finding], *, lang: str = "en") -> str:
    """Report system-wide findings without exporting the machine snapshot or inventing file locations."""
    levels = {"ERROR": "error", "WARN": "warning", "INFO": "note", "OK": "none"}
    home = snapshot.home_dir

    def redact(text: str) -> str:
        if not home.name:  # Do not replace every slash if the home directory is /.
            return text
        return text.replace(str(home), "~").replace(home.as_posix(), "~")

    rules = {}
    results = []
    for finding in findings:
        fields = finding.to_dict(lang=lang)
        title = redact(fields["title"])
        rules.setdefault(finding.code, {"id": finding.code, "shortDescription": {"text": title}})
        parts = (title, redact(fields["detail"]), redact(fields["suggestion"]))
        result = {
            "ruleId": finding.code,
            "level": levels[finding.severity],
            "message": {"text": "\n".join(part for part in parts if part)},
        }
        if finding.severity == "OK":
            result["kind"] = "pass"
        results.append(result)

    driver = {"name": "dualbootdoc", "version": __version__, "rules": list(rules.values())}
    report = {
        "$schema": "https://docs.oasis-open.org/sarif/sarif/v2.1.0/errata01/os/schemas/sarif-schema-2.1.0.json",
        "version": "2.1.0",
        "runs": [{"tool": {"driver": driver}, "language": lang, "results": results}],
    }
    return json.dumps(report, indent=2, ensure_ascii=False)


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
        f"  Lockdown/NV : lockdown={snapshot.kernel_lockdown_mode or 'n/a'} | nvidia={snapshot.nvidia_driver_loaded}",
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
        f"- **RTC Local TZ**: `{snapshot.rtc_in_local_tz}` | **Sleep**: `{snapshot.mem_sleep_active or 'n/a'}` | **Lockdown**: `{snapshot.kernel_lockdown_mode or 'n/a'}`",
        "",
        "| Code | Severity | Finding | Category |",
        "| :--- | :---: | :--- | :---: |",
    ]
    for f in findings:
        title = (f.title_zh if lang == "zh" else f.title_en).replace("|", "\\|")
        lines.append(f"| `{f.code}` | `{f.severity}` | {title} | `{f.category or 'ok'}` |")
    return "\n".join(lines)


def render_doctor_html(snapshot: DualBootSnapshot, findings: list[Finding], *, lang: str = "en") -> str:
    """Render a zero-dependency, self-contained offline HTML5 diagnostic dashboard."""
    e = html.escape
    counts = {"ERROR": 0, "WARN": 0, "INFO": 0, "OK": 0}
    for f in findings:
        counts[f.severity] = counts.get(f.severity, 0) + 1

    title_txt = (
        "dualbootdoc 双系统与休眠体检报告"
        if lang == "zh"
        else "dualbootdoc — Dual-Boot & Sleep Health Report"
    )
    subtitle = (
        "100% 本地只读诊断（未修改任何系统文件或分区表）"
        if lang == "zh"
        else "100% read-only local diagnostic report (no system files or partitions modified)"
    )

    cards_html: list[str] = []
    for f in findings:
        t = f.title_zh if lang == "zh" else f.title_en
        d = f.detail_zh if lang == "zh" else f.detail_en
        s = f.suggestion_zh if lang == "zh" else f.suggestion_en
        sev_cls = f.severity.lower()
        cat_badge = f'<span class="chip">{e(f.category or "ok")}</span>'
        sug_block = (
            f'<div class="sug"><strong>{e(pick(lang, "Suggested Fix:", "修复建议："))}</strong> {e(s)}</div>'
            if s
            else ""
        )
        cards_html.append(
            f"""<article class="card sev-{sev_cls}">
  <div class="card-head">
    <span class="badge sev-{sev_cls}">{e(f.severity)}</span>
    <code class="code">{e(f.code)}</code>
    {cat_badge}
  </div>
  <h3>{e(t)}</h3>
  <p>{e(d)}</p>
  {sug_block}
</article>"""
        )

    esp_str = (
        f"{snapshot.esp_free_mb:.1f} MB ({snapshot.esp_mountpoint})"
        if snapshot.esp_free_mb is not None
        else "n/a"
    )
    return f"""<!DOCTYPE html>
<html lang="{e('zh-CN' if lang == 'zh' else 'en')}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; img-src data:; connect-src 'none';">
<title>{e(title_txt)}</title>
<style>
  :root {{
    --bg: #f8fafc; --fg: #0f172a; --muted: #475569; --card: #ffffff; --border: #e2e8f0;
    --err: #dc2626; --warn: #d97706; --info: #2563eb; --ok: #16a34a;
  }}
  @media (prefers-color-scheme: dark) {{
    :root {{
      --bg: #0b1220; --fg: #e2e8f0; --muted: #94a3b8; --card: #111a2e; --border: #1e293b;
      --err: #f87171; --warn: #fbbf24; --info: #60a5fa; --ok: #4ade80;
    }}
  }}
  * {{ box-sizing: border-box; }}
  body {{ margin: 0; font-family: system-ui, -apple-system, "Noto Sans CJK SC", sans-serif; background: var(--bg); color: var(--fg); line-height: 1.55; }}
  .wrap {{ max-width: 920px; margin: 0 auto; padding: 28px 18px 56px; }}
  header h1 {{ margin: 0 0 4px; font-size: 1.55rem; }}
  header p {{ margin: 0 0 18px; color: var(--muted); font-size: 0.92rem; }}
  .kpis {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(140px, 1fr)); gap: 10px; margin-bottom: 18px; }}
  .kpi {{ background: var(--card); border: 1px solid var(--border); border-radius: 10px; padding: 12px 14px; }}
  .kpi .num {{ font-size: 1.5rem; font-weight: 700; }}
  .kpi .lbl {{ font-size: 0.8rem; color: var(--muted); }}
  .meta {{ background: var(--card); border: 1px solid var(--border); border-radius: 10px; padding: 14px 16px; margin-bottom: 20px; display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 8px 16px; font-size: 0.9rem; }}
  .card {{ background: var(--card); border: 1px solid var(--border); border-left: 4px solid var(--border); border-radius: 10px; padding: 14px 16px; margin-bottom: 12px; }}
  .card.sev-error {{ border-left-color: var(--err); }}
  .card.sev-warn {{ border-left-color: var(--warn); }}
  .card.sev-info {{ border-left-color: var(--info); }}
  .card.sev-ok {{ border-left-color: var(--ok); }}
  .card-head {{ display: flex; align-items: center; gap: 8px; margin-bottom: 6px; }}
  .badge {{ font-size: 0.72rem; font-weight: 700; padding: 2px 8px; border-radius: 999px; color: #fff; }}
  .badge.sev-error {{ background: var(--err); }}
  .badge.sev-warn {{ background: var(--warn); }}
  .badge.sev-info {{ background: var(--info); }}
  .badge.sev-ok {{ background: var(--ok); }}
  .code {{ font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 0.85rem; opacity: 0.85; }}
  .chip {{ font-size: 0.72rem; border: 1px solid var(--border); padding: 1px 7px; border-radius: 999px; color: var(--muted); }}
  .card h3 {{ margin: 4px 0 6px; font-size: 1.02rem; }}
  .card p {{ margin: 0 0 8px; color: var(--muted); font-size: 0.92rem; }}
  .sug {{ background: rgba(37, 99, 235, 0.08); border-radius: 8px; padding: 8px 10px; font-size: 0.88rem; }}
  footer {{ margin-top: 24px; font-size: 0.8rem; color: var(--muted); text-align: center; }}
</style>
</head>
<body>
<div class="wrap">
  <header>
    <h1>{e(title_txt)}</h1>
    <p>{e(subtitle)} · dualbootdoc v{e(__version__)}</p>
  </header>
  <section class="kpis">
    <div class="kpi"><div class="num" style="color:var(--err)">{counts['ERROR']}</div><div class="lbl">ERROR</div></div>
    <div class="kpi"><div class="num" style="color:var(--warn)">{counts['WARN']}</div><div class="lbl">WARN</div></div>
    <div class="kpi"><div class="num" style="color:var(--info)">{counts['INFO']}</div><div class="lbl">INFO</div></div>
    <div class="kpi"><div class="num" style="color:var(--ok)">{counts['OK']}</div><div class="lbl">OK</div></div>
  </section>
  <section class="meta">
    <div><strong>OS:</strong> {e(snapshot.os_name)} ({e(snapshot.pkg_manager)})</div>
    <div><strong>Dual-Boot:</strong> {e('yes' if snapshot.is_dual_boot else 'no')}</div>
    <div><strong>RTC Local TZ:</strong> {e(str(snapshot.rtc_in_local_tz))}</div>
    <div><strong>Sleep Mode:</strong> {e(snapshot.mem_sleep_active or 'n/a')} (laptop={e(str(snapshot.is_laptop))})</div>
    <div><strong>ESP Free:</strong> {e(esp_str)}</div>
    <div><strong>Lockdown / NVIDIA:</strong> {e(snapshot.kernel_lockdown_mode or 'n/a')} / {e(str(snapshot.nvidia_driver_loaded))}</div>
  </section>
  <main>
    {''.join(cards_html)}
  </main>
  <footer>Generated offline by dualbootdoc v{e(__version__)} — zero external requests, zero telemetry.</footer>
</div>
</body>
</html>
"""
