"""Data models for dualbootdoc read-only diagnostics and safe Windows .reg generation."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

ARCH_FAMILY_IDS = frozenset({"arch", "cachyos", "endeavouros", "manjaro", "garuda", "artix", "archcraft"})
RPM_FAMILY_IDS = frozenset({"fedora", "rhel", "centos", "rocky", "almalinux", "nobara", "bazzite", "ultramarine"})
SUSE_FAMILY_IDS = frozenset({"opensuse", "opensuse-tumbleweed", "opensuse-leap", "opensuse-slowroll", "sles", "suse"})


@dataclass(frozen=True)
class MountInfo:
    device: str
    mountpoint: str
    fstype: str
    options: tuple[str, ...] = ()

    @property
    def is_readonly(self) -> bool:
        return "ro" in self.options

    @property
    def is_ntfs(self) -> bool:
        return self.fstype.lower() in {"ntfs", "ntfs3", "ntfs-3g", "fuseblk"}


@dataclass(frozen=True)
class GrubConfig:
    exists: bool = False
    path: str = "/etc/default/grub"
    disable_os_prober: str = ""
    default_entry: str = ""
    save_default: str = ""
    timeout: str = ""
    timeout_style: str = ""


@dataclass(frozen=True)
class WakeupEntry:
    device: str
    s_state: str
    status: str  # enabled | disabled
    sysfs_node: str = ""


@dataclass
class DualBootSnapshot:
    os_id: str = "unknown"
    os_id_like: str = ""
    os_name: str = "Unknown Linux"
    has_windows_efi: bool = False
    has_ntfs_partition: bool = False
    ntfs_mounts: list[MountInfo] = field(default_factory=list)
    hiberfil_paths: list[str] = field(default_factory=list)
    rtc_in_local_tz: bool | None = None
    grub: GrubConfig = field(default_factory=GrubConfig)
    bluetooth_paired_count: int = 0
    is_laptop: bool = False
    mem_sleep_modes: tuple[str, ...] = ()
    mem_sleep_active: str = ""
    wakeup_entries: list[WakeupEntry] = field(default_factory=list)
    active_power_daemons: tuple[str, ...] = ()
    esp_mountpoint: str = ""
    esp_free_mb: float | None = None
    kernel_has_ntfs3: bool = False
    ntfs3g_installed: bool = False
    bitlocker_devices: tuple[str, ...] = ()
    has_systemd_boot: bool = False
    systemd_boot_timeout: str = ""
    nvidia_driver_loaded: bool = False
    nvidia_preserve_vram: bool | None = None
    nvidia_disabled_sleep_services: tuple[str, ...] = ()
    kernel_lockdown_mode: str = ""
    os_prober_installed: bool | None = None
    fstab_unsafe_ntfs: tuple[str, ...] = ()
    has_resume_cmdline: bool = False
    ram_mb: float | None = None
    disk_swap_mb: float = 0.0
    efi_boot_order: tuple[str, ...] = ()
    efi_boot_entries: dict[str, str] = field(default_factory=dict)
    logind_handle_lid_switch: str = ""  # e.g. "ignore", "suspend", "lock"
    stale_initramfs_resume_uuid: str = ""
    fstab_missing_uuids: tuple[str, ...] = ()
    cmdline_mem_sleep_default: str = ""
    ntp_service_active: bool | None = None
    cmdline_recovery_flags: tuple[str, ...] = ()
    sleep_conf_disabled_modes: tuple[str, ...] = ()
    home_dir: Path = field(default_factory=Path.home)

    @property
    def pkg_manager(self) -> str:
        like_tokens = set(self.os_id_like.lower().split())
        low = self.os_id.lower()
        if low in ARCH_FAMILY_IDS or (like_tokens & ARCH_FAMILY_IDS):
            return "pacman"
        if low in SUSE_FAMILY_IDS or (like_tokens & SUSE_FAMILY_IDS) or low.startswith("opensuse"):
            return "zypper"
        if low in RPM_FAMILY_IDS or (like_tokens & RPM_FAMILY_IDS):
            return "dnf"
        return "apt"

    @property
    def is_dual_boot(self) -> bool:
        return (
            self.has_windows_efi
            or self.has_ntfs_partition
            or bool(self.ntfs_mounts)
            or bool(self.bitlocker_devices)
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "os_id": self.os_id,
            "os_name": self.os_name,
            "pkg_manager": self.pkg_manager,
            "is_dual_boot": self.is_dual_boot,
            "has_windows_efi": self.has_windows_efi,
            "has_ntfs_partition": self.has_ntfs_partition,
            "ntfs_mounts": [asdict(m) for m in self.ntfs_mounts],
            "hiberfil_paths": list(self.hiberfil_paths),
            "rtc_in_local_tz": self.rtc_in_local_tz,
            "ntp_service_active": self.ntp_service_active,
            "cmdline_mem_sleep_default": self.cmdline_mem_sleep_default,
            "grub": asdict(self.grub),
            "bluetooth_paired_count": self.bluetooth_paired_count,
            "is_laptop": self.is_laptop,
            "mem_sleep_modes": list(self.mem_sleep_modes),
            "mem_sleep_active": self.mem_sleep_active,
            "enabled_wakeups": [asdict(w) for w in self.wakeup_entries if w.status == "enabled"],
            "active_power_daemons": list(self.active_power_daemons),
            "esp_mountpoint": self.esp_mountpoint,
            "esp_free_mb": self.esp_free_mb,
            "kernel_has_ntfs3": self.kernel_has_ntfs3,
            "ntfs3g_installed": self.ntfs3g_installed,
            "bitlocker_devices": list(self.bitlocker_devices),
            "has_systemd_boot": self.has_systemd_boot,
            "systemd_boot_timeout": self.systemd_boot_timeout,
            "nvidia_driver_loaded": self.nvidia_driver_loaded,
            "nvidia_preserve_vram": self.nvidia_preserve_vram,
            "nvidia_disabled_sleep_services": list(self.nvidia_disabled_sleep_services),
            "kernel_lockdown_mode": self.kernel_lockdown_mode,
            "os_prober_installed": self.os_prober_installed,
            "fstab_unsafe_ntfs": list(self.fstab_unsafe_ntfs),
            "has_resume_cmdline": self.has_resume_cmdline,
            "ram_mb": self.ram_mb,
            "disk_swap_mb": self.disk_swap_mb,
            "efi_boot_order": list(self.efi_boot_order),
            "efi_boot_entries": dict(self.efi_boot_entries),
            "logind_handle_lid_switch": self.logind_handle_lid_switch,
            "stale_initramfs_resume_uuid": self.stale_initramfs_resume_uuid,
            "fstab_missing_uuids": list(self.fstab_missing_uuids),
        }


@dataclass(frozen=True)
class Finding:
    code: str  # DB000..DB020
    severity: str  # ERROR | WARN | INFO | OK
    title_en: str
    title_zh: str
    detail_en: str
    detail_zh: str
    suggestion_en: str = ""
    suggestion_zh: str = ""
    category: str = ""  # clock | ntfs | grub | bluetooth | sleep | esp

    def to_dict(self, lang: str = "en") -> dict[str, Any]:
        return {
            "code": self.code,
            "severity": self.severity,
            "title": self.title_zh if lang == "zh" else self.title_en,
            "detail": self.detail_zh if lang == "zh" else self.detail_en,
            "suggestion": self.suggestion_zh if lang == "zh" else self.suggestion_en,
            "category": self.category,
        }
