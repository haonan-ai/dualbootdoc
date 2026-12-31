"""Read-only, dependency-injectable prober for Windows + Linux dual-boot and laptop sleep diagnostics."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from collections.abc import Callable
from pathlib import Path

from dualbootdoc.models import DualBootSnapshot, GrubConfig, MountInfo, WakeupEntry

CmdRunner = Callable[[list[str]], tuple[int, str]]
NVIDIA_SLEEP_SERVICES = (
    "nvidia-suspend.service",
    "nvidia-resume.service",
    "nvidia-hibernate.service",
)


def _safe_is_file(path: Path) -> bool:
    try:
        return path.is_file()
    except OSError:
        return False


def _safe_is_dir(path: Path) -> bool:
    try:
        return path.is_dir()
    except OSError:
        return False


def default_run_cmd(cmd: list[str]) -> tuple[int, str]:
    try:
        proc = subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=2, check=False)
        return proc.returncode, proc.stdout
    except (OSError, subprocess.TimeoutExpired):
        return 127, ""


def parse_proc_mounts(text: str) -> list[MountInfo]:
    """Parse `/proc/mounts` into MountInfo records."""
    mounts: list[MountInfo] = []
    for line in text.splitlines():
        parts = line.split()
        if len(parts) < 4:
            continue
        dev, mnt, fstype, opts_raw = parts[0], parts[1], parts[2], parts[3]
        mnt_decoded = mnt.replace("\\040", " ")
        opts = tuple(o.strip() for o in opts_raw.split(",") if o.strip())
        mounts.append(MountInfo(device=dev, mountpoint=mnt_decoded, fstype=fstype, options=opts))
    return mounts


def parse_grub_defaults(text: str, path: str = "/etc/default/grub") -> GrubConfig:
    """Parse `/etc/default/grub` key=value lines cleanly without executing shell code."""
    vals: dict[str, str] = {}
    for line in text.splitlines():
        s = line.strip()
        if not s or s.startswith("#") or "=" not in s:
            continue
        k, v = s.split("=", 1)
        k = k.strip()
        v = v.strip()
        if len(v) >= 2 and v[0] == v[-1] and v[0] in {'"', "'"}:
            v = v[1:-1]
        elif " #" in v:
            v = v.split(" #", 1)[0].strip()
        vals[k] = v
    return GrubConfig(
        exists=True,
        path=path,
        disable_os_prober=vals.get("GRUB_DISABLE_OS_PROBER", ""),
        default_entry=vals.get("GRUB_DEFAULT", ""),
        save_default=vals.get("GRUB_SAVEDEFAULT", ""),
        timeout=vals.get("GRUB_TIMEOUT", ""),
        timeout_style=vals.get("GRUB_TIMEOUT_STYLE", ""),
    )


def parse_mem_sleep(text: str) -> tuple[tuple[str, ...], str]:
    """Parse `/sys/power/mem_sleep` (e.g. `[s2idle] deep` -> (('s2idle', 'deep'), 's2idle'))."""
    modes: list[str] = []
    active = ""
    for tok in text.strip().split():
        if tok.startswith("[") and tok.endswith("]"):
            clean = tok[1:-1]
            modes.append(clean)
            active = clean
        else:
            modes.append(tok)
    return tuple(modes), active


def parse_acpi_wakeup(text: str) -> list[WakeupEntry]:
    """Parse `/proc/acpi/wakeup` table lines."""
    entries: list[WakeupEntry] = []
    for line in text.splitlines():
        s = line.strip()
        if not s or s.lower().startswith("device"):
            continue
        m = re.match(r"^(\S+)\s+(S\d+)\s+\*(enabled|disabled)\s*(.*)$", s)
        if m:
            entries.append(
                WakeupEntry(
                    device=m.group(1),
                    s_state=m.group(2),
                    status=m.group(3),
                    sysfs_node=m.group(4).strip(),
                )
            )
    return entries


def parse_timedatectl_local_rtc(text: str) -> bool | None:
    """Parse `timedatectl status` output for `RTC in local TZ: yes|no`."""
    for line in text.splitlines():
        if "rtc in local tz" in line.lower():
            rhs = line.split(":", 1)[-1].strip().lower()
            if rhs in {"yes", "true", "1"}:
                return True
            if rhs in {"no", "false", "0"}:
                return False
    return None


def parse_systemd_boot_loader(text: str) -> str:
    """Parse `loader.conf` timeout value (e.g., `timeout 0` -> `'0'`)."""
    for line in text.splitlines():
        s = line.strip()
        if not s or s.startswith("#"):
            continue
        parts = s.split()
        if len(parts) >= 2 and parts[0].lower() == "timeout":
            return parts[1].strip()
    return ""


def parse_nvidia_params(text: str) -> bool | None:
    """Parse `/proc/driver/nvidia/params` for `PreserveVideoMemoryAllocations: 0|1`."""
    for line in text.splitlines():
        s = line.strip()
        if s.lower().startswith("preservevideomemoryallocations:"):
            val = s.split(":", 1)[1].strip()
            if val == "1":
                return True
            if val == "0":
                return False
    return None


def parse_kernel_lockdown(text: str) -> str:
    """Parse `/sys/kernel/security/lockdown` (e.g. `none [integrity] confidentiality` -> `'integrity'`)."""
    for tok in text.strip().split():
        if tok.startswith("[") and tok.endswith("]"):
            return tok[1:-1].strip().lower()
    return ""


def parse_fstab_unsafe_ntfs(text: str) -> tuple[str, ...]:
    """Return `/etc/fstab` NTFS mountpoints that omit both `nofail` and `noauto` (boot-hang risk)."""
    unsafe: list[str] = []
    for line in text.splitlines():
        s = line.strip()
        if not s or s.startswith("#"):
            continue
        parts = s.split()
        if len(parts) < 4:
            continue
        mnt = parts[1].replace("\\040", " ")
        fstype = parts[2].lower()
        if fstype not in {"ntfs", "ntfs3", "ntfs-3g"}:
            continue
        opts = {o.strip().lower() for o in parts[3].split(",") if o.strip()}
        if "nofail" not in opts and "noauto" not in opts:
            unsafe.append(mnt)
    return tuple(unsafe)


def parse_cmdline_has_resume(text: str) -> bool:
    """Return True if `/proc/cmdline` configures a hibernation `resume=` parameter."""
    return any(tok.startswith("resume=") and len(tok) > len("resume=") for tok in text.split())


def parse_memtotal_mb(text: str) -> float | None:
    """Parse `MemTotal` in MiB from `/proc/meminfo`."""
    for line in text.splitlines():
        if line.startswith("MemTotal:"):
            parts = line.split()
            if len(parts) >= 2 and parts[1].isdigit():
                return round(int(parts[1]) / 1024.0, 1)
    return None


def parse_disk_swap_mb(text: str) -> float:
    """Sum non-zram disk swap size in MiB from `/proc/swaps`."""
    total_kb = 0
    for idx, line in enumerate(text.splitlines()):
        if idx == 0:
            continue
        parts = line.split()
        if len(parts) < 3:
            continue
        fname = parts[0].lower()
        if "zram" in fname:
            continue
        if parts[2].isdigit():
            total_kb += int(parts[2])
    return round(total_kb / 1024.0, 1)


def parse_efibootmgr(text: str) -> tuple[tuple[str, ...], dict[str, str]]:
    """Parse `efibootmgr` BootOrder and BootXXXX labels (read-only)."""
    order: tuple[str, ...] = ()
    entries: dict[str, str] = {}
    for line in text.splitlines():
        s = line.strip()
        if s.startswith("BootOrder:"):
            raw = s.split(":", 1)[1].strip()
            order = tuple(x.strip().upper() for x in raw.split(",") if x.strip())
        elif s.startswith("Boot") and len(s) >= 9 and s[4:8].isalnum():
            boot_id = s[4:8].upper()
            rest = s[8:].lstrip("* ").strip()
            label = rest.split("\t", 1)[0].strip()
            if label:
                entries[boot_id] = label
    return order, entries


class SystemProbe:
    """Read-only environment collector for dual-boot and laptop sleep diagnostics."""

    def __init__(
        self,
        *,
        root_dir: Path | None = None,
        home_dir: Path | None = None,
        env: dict[str, str] | None = None,
        run_cmd: CmdRunner | None = None,
        esp_free_mb_override: float | None = None,
    ) -> None:
        self.root_dir = Path("/") if root_dir is None else root_dir
        self.home_dir = Path.home() if home_dir is None else home_dir
        self.env = dict(os.environ) if env is None else dict(env)
        self.run_cmd: CmdRunner = default_run_cmd if run_cmd is None else run_cmd
        self.esp_free_mb_override = esp_free_mb_override

    def _sys(self, abs_posix: str) -> Path:
        return self.root_dir / abs_posix.lstrip("/")

    def _read_text(self, path: Path) -> str:
        if not _safe_is_file(path):
            return ""
        try:
            return path.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            return ""

    def _read_os_release(self) -> tuple[str, str, str]:
        txt = self._read_text(self._sys("/etc/os-release"))
        data: dict[str, str] = {}
        for line in txt.splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                k, v = line.split("=", 1)
                data[k.strip()] = v.strip().strip('"').strip("'")
        return (
            data.get("ID", "unknown").lower(),
            data.get("ID_LIKE", "").lower(),
            data.get("PRETTY_NAME", data.get("NAME", "Unknown Linux")),
        )

    def _detect_windows_presence(
        self, mounts: list[MountInfo], efi_entries: dict[str, str]
    ) -> tuple[bool, bool, list[str]]:
        has_win_efi = any(
            _safe_is_file(self._sys(p))
            for p in (
                "/boot/efi/EFI/Microsoft/Boot/bootmgfw.efi",
                "/efi/EFI/Microsoft/Boot/bootmgfw.efi",
                "/boot/EFI/Microsoft/Boot/bootmgfw.efi",
            )
        )
        if not has_win_efi and any("windows boot manager" in v.lower() for v in efi_entries.values()):
            has_win_efi = True
        has_ntfs = any(m.is_ntfs for m in mounts)
        if not has_ntfs:
            rc, out = self.run_cmd(["lsblk", "-nr", "-o", "FSTYPE"])
            if rc == 0 and any(ln.strip().lower() == "ntfs" for ln in out.splitlines()):
                has_ntfs = True

        hiberfils: list[str] = []
        for m in mounts:
            if not m.is_ntfs:
                continue
            mp = self._sys(m.mountpoint) if self.root_dir != Path("/") else Path(m.mountpoint)
            for fname in ("hiberfil.sys", "Hiberfil.sys", "HIBERFIL.SYS"):
                cand = mp / fname
                if _safe_is_file(cand):
                    hiberfils.append(str(cand))
                    break
        return has_win_efi, has_ntfs, hiberfils

    def _detect_rtc_and_ntp(self) -> tuple[bool | None, bool | None]:
        rc, out = self.run_cmd(["timedatectl", "status"])
        rtc_local: bool | None = None
        ntp_active: bool | None = None
        if rc == 0 and out.strip():
            rtc_local = parse_timedatectl_local_rtc(out)
            for ln in out.splitlines():
                low = ln.strip().lower()
                if low.startswith("ntp service:"):
                    val = low.split(":", 1)[1].strip()
                    if val == "active":
                        ntp_active = True
                    elif val in {"inactive", "n/a", "no"}:
                        ntp_active = False
        if rtc_local is None:
            adj = self._read_text(self._sys("/etc/adjtime"))
            lines = [ln.strip().upper() for ln in adj.splitlines() if ln.strip()]
            if len(lines) >= 3:
                if lines[2] == "LOCAL":
                    rtc_local = True
                elif lines[2] == "UTC":
                    rtc_local = False
        return rtc_local, ntp_active

    def _detect_rtc_local(self) -> bool | None:
        return self._detect_rtc_and_ntp()[0]

    def _detect_grub(self) -> GrubConfig:
        p = self._sys("/etc/default/grub")
        if not _safe_is_file(p):
            return GrubConfig(exists=False)
        return parse_grub_defaults(self._read_text(p), path="/etc/default/grub")

    def _detect_bluetooth_paired(self, *, is_dual_boot: bool) -> int:
        bt_dir = self._sys("/var/lib/bluetooth")
        count = 0
        if _safe_is_dir(bt_dir):
            try:
                for adapter in bt_dir.iterdir():
                    if not _safe_is_dir(adapter):
                        continue
                    for dev in adapter.iterdir():
                        if _safe_is_dir(dev) and ":" in dev.name:
                            count += 1
            except OSError:
                pass
        if count > 0 or not is_dual_boot:
            return count
        if self.run_cmd is default_run_cmd:
            bt_sys = self._sys("/sys/class/bluetooth")
            try:
                if not _safe_is_dir(bt_sys) or not any(bt_sys.iterdir()):
                    return 0
            except OSError:
                return 0
            rc_svc, out_svc = self.run_cmd(["systemctl", "is-active", "bluetooth"])
            if rc_svc != 0 or out_svc.strip() != "active":
                return 0
        rc, out = self.run_cmd(["bluetoothctl", "devices", "Paired"])
        if rc == 0 and out.strip():
            return sum(1 for ln in out.splitlines() if ln.strip().startswith("Device "))
        return 0

    def _detect_laptop_and_sleep(self) -> tuple[bool, tuple[str, ...], str, list[WakeupEntry]]:
        ps_dir = self._sys("/sys/class/power_supply")
        is_laptop = False
        if _safe_is_dir(ps_dir):
            try:
                is_laptop = any(p.name.startswith("BAT") for p in ps_dir.iterdir())
            except OSError:
                pass
        if not is_laptop:
            chassis = self._read_text(self._sys("/sys/class/dmi/id/chassis_type")).strip()
            if chassis in {"8", "9", "10", "14", "31", "32"}:
                is_laptop = True

        modes, active = parse_mem_sleep(self._read_text(self._sys("/sys/power/mem_sleep")))
        wakeups = parse_acpi_wakeup(self._read_text(self._sys("/proc/acpi/wakeup")))
        return is_laptop, modes, active, wakeups

    def _detect_power_daemons(self) -> tuple[str, ...]:
        active: list[str] = []
        for svc in ("tlp", "power-profiles-daemon", "auto-cpufreq"):
            rc, out = self.run_cmd(["systemctl", "is-active", svc])
            if rc == 0 and out.strip() == "active":
                active.append(svc)
        return tuple(active)

    def _detect_esp_space(self, mounts: list[MountInfo]) -> tuple[str, float | None]:
        esp_mp = ""
        for m in mounts:
            if m.mountpoint in {"/boot/efi", "/efi"} or (m.mountpoint == "/boot" and m.fstype.lower() == "vfat"):
                esp_mp = m.mountpoint
                break
        if not esp_mp:
            return "", None
        if self.esp_free_mb_override is not None:
            return esp_mp, self.esp_free_mb_override
        if self.root_dir != Path("/"):
            return esp_mp, None
        try:
            st = os.statvfs(esp_mp)
            free_mb = round((st.f_bavail * st.f_frsize) / (1024 * 1024), 1)
            return esp_mp, free_mb
        except OSError:
            return esp_mp, None

    def _detect_bitlocker_devices(self) -> tuple[str, ...]:
        rc, out = self.run_cmd(["lsblk", "-nr", "-o", "NAME,FSTYPE"])
        if rc != 0 or not out.strip():
            return ()
        found: list[str] = []
        for ln in out.splitlines():
            parts = ln.split()
            if len(parts) >= 2 and parts[1].lower() == "bitlocker":
                name = parts[0].lstrip("/")
                found.append(f"/dev/{name}" if not name.startswith("dev/") else f"/{name}")
        return tuple(found)

    def _detect_systemd_boot(self) -> tuple[bool, str]:
        for rel in ("/boot/loader/loader.conf", "/efi/loader/loader.conf", "/boot/efi/loader/loader.conf"):
            p = self._sys(rel)
            if _safe_is_file(p):
                return True, parse_systemd_boot_loader(self._read_text(p))
        return False, ""

    def _detect_nvidia_sleep(self) -> tuple[bool, bool | None, tuple[str, ...]]:
        params_path = self._sys("/proc/driver/nvidia/params")
        if not _safe_is_file(params_path):
            return False, None, ()
        preserve = parse_nvidia_params(self._read_text(params_path))
        disabled: list[str] = []
        for svc in NVIDIA_SLEEP_SERVICES:
            rc, out = self.run_cmd(["systemctl", "is-enabled", svc])
            state = out.strip().splitlines()[0].strip().lower() if out.strip() else ""
            if rc != 0 or state not in {"enabled", "static", "indirect", "alias"}:
                # Ignore returncode 127 when systemctl is absent (e.g. non-systemd/container)
                if rc != 127:
                    disabled.append(svc)
        return True, preserve, tuple(disabled)

    def _detect_os_prober(self) -> bool | None:
        if self.root_dir != Path("/"):
            for rel in ("/usr/bin/os-prober", "/usr/sbin/os-prober", "/sbin/os-prober"):
                if _safe_is_file(self._sys(rel)):
                    return True
            return False
        return bool(shutil.which("os-prober") or _safe_is_file(Path("/usr/bin/os-prober")))

    def collect(self) -> DualBootSnapshot:
        os_id, os_id_like, os_name = self._read_os_release()
        mounts = parse_proc_mounts(self._read_text(self._sys("/proc/mounts")))
        ntfs_mounts = [m for m in mounts if m.is_ntfs]
        rc_efi, out_efi = self.run_cmd(["efibootmgr"])
        efi_boot_order, efi_boot_entries = parse_efibootmgr(out_efi) if rc_efi == 0 else ((), {})
        has_win_efi, has_ntfs, hiberfils = self._detect_windows_presence(mounts, efi_boot_entries)
        bitlocker_devices = self._detect_bitlocker_devices()
        is_dual = has_win_efi or has_ntfs or bool(ntfs_mounts) or bool(bitlocker_devices)
        rtc_local = self._detect_rtc_local()
        grub = self._detect_grub()
        has_sd_boot, sd_boot_timeout = self._detect_systemd_boot()
        bt_count = self._detect_bluetooth_paired(is_dual_boot=is_dual)
        is_laptop, mem_modes, mem_active, wakeups = self._detect_laptop_and_sleep()
        power_daemons = self._detect_power_daemons()
        esp_mp, esp_free_mb = self._detect_esp_space(mounts)
        fs_txt = self._read_text(self._sys("/proc/filesystems"))
        kernel_ntfs3 = "ntfs3" in fs_txt
        ntfs3g = bool(shutil.which("ntfs-3g")) if self.run_cmd is default_run_cmd else False
        nv_loaded, nv_preserve, nv_disabled = self._detect_nvidia_sleep()
        lockdown_mode = parse_kernel_lockdown(self._read_text(self._sys("/sys/kernel/security/lockdown")))
        os_prober_installed = self._detect_os_prober() if grub.exists else None
        fstab_unsafe = parse_fstab_unsafe_ntfs(self._read_text(self._sys("/etc/fstab")))
        cmdline_txt = self._read_text(self._sys("/proc/cmdline"))
        has_resume_cmdline = parse_cmdline_has_resume(cmdline_txt)
        m_sleep_param = re.search(r"\bmem_sleep_default=([A-Za-z0-9_-]+)", cmdline_txt)
        cmdline_mem_sleep = m_sleep_param.group(1).lower() if m_sleep_param else ""
        cmdline_tokens = set(cmdline_txt.split())
        recovery_flags = tuple(
            tok for tok in ("nomodeset", "acpi=off", "noapic", "nolapic") if tok in cmdline_tokens
        )
        sleep_disabled: list[str] = []
        sleep_paths: list[Path] = [self._sys("/etc/systemd/sleep.conf")]
        sleep_d = self._sys("/etc/systemd/sleep.conf.d")
        if _safe_is_dir(sleep_d):
            try:
                sleep_paths.extend(sorted(sleep_d.glob("*.conf")))
            except OSError:
                pass
        sleep_kv: dict[str, str] = {}
        for sp in sleep_paths:
            for ln in self._read_text(sp).splitlines():
                s = ln.strip()
                if not s or s.startswith(("#", ";")) or "=" not in s:
                    continue
                k, v = s.split("=", 1)
                if k.strip() in {"AllowSuspend", "AllowHibernation", "AllowSuspendThenHibernate"}:
                    sleep_kv[k.strip()] = v.strip().lower()
        for k, v in sleep_kv.items():
            if v in {"no", "false", "0"}:
                sleep_disabled.append(f"{k}={v}")
        _, ntp_active = self._detect_rtc_and_ntp()
        ram_mb = parse_memtotal_mb(self._read_text(self._sys("/proc/meminfo")))
        disk_swap_mb = parse_disk_swap_mb(self._read_text(self._sys("/proc/swaps")))
        lid_switch = ""
        logind_paths: list[Path] = [self._sys("/etc/systemd/logind.conf")]
        logind_d = self._sys("/etc/systemd/logind.conf.d")
        if _safe_is_dir(logind_d):
            try:
                logind_paths.extend(sorted(logind_d.glob("*.conf")))
            except OSError:
                pass
        for lp in logind_paths:
            for ln in self._read_text(lp).splitlines():
                s = ln.strip()
                if not s or s.startswith(("#", ";")) or "=" not in s:
                    continue
                k, v = s.split("=", 1)
                if k.strip() == "HandleLidSwitch" and v.strip():
                    lid_switch = v.strip().lower()

        stale_resume_uuid = ""
        missing_fstab_uuids: list[str] = []
        by_uuid_dir = self._sys("/dev/disk/by-uuid")
        known_uuids: set[str] = set()
        if _safe_is_dir(by_uuid_dir):
            try:
                known_uuids = {p.name.lower() for p in by_uuid_dir.iterdir()}
            except OSError:
                known_uuids = set()
        if known_uuids:
            resume_conf = self._read_text(self._sys("/etc/initramfs-tools/conf.d/resume"))
            for ln in resume_conf.splitlines():
                s = ln.strip()
                if not s or s.startswith("#"):
                    continue
                m_res = re.match(r"^RESUME\s*=\s*['\"]?UUID=([^'\"\s#]+)['\"]?", s, flags=re.IGNORECASE)
                if m_res:
                    u = m_res.group(1).strip()
                    if u.lower() not in known_uuids:
                        stale_resume_uuid = u
                        break
            for ln in self._read_text(self._sys("/etc/fstab")).splitlines():
                s = ln.strip()
                if not s or s.startswith("#"):
                    continue
                parts = s.split()
                if len(parts) < 4:
                    continue
                dev_spec, mp, _fstype, opts_str = parts[0], parts[1], parts[2], parts[3]
                opts = {o.strip().lower() for o in opts_str.split(",")}
                if "nofail" in opts or "noauto" in opts:
                    continue
                if dev_spec.upper().startswith("UUID="):
                    u = dev_spec.split("=", 1)[1].strip().strip('"').strip("'")
                    if u and u.lower() not in known_uuids:
                        missing_fstab_uuids.append(f"{u} ({mp})")

        return DualBootSnapshot(
            os_id=os_id,
            os_id_like=os_id_like,
            os_name=os_name,
            has_windows_efi=has_win_efi,
            has_ntfs_partition=has_ntfs,
            ntfs_mounts=ntfs_mounts,
            hiberfil_paths=hiberfils,
            rtc_in_local_tz=rtc_local,
            grub=grub,
            bluetooth_paired_count=bt_count,
            is_laptop=is_laptop,
            mem_sleep_modes=mem_modes,
            mem_sleep_active=mem_active,
            wakeup_entries=wakeups,
            active_power_daemons=power_daemons,
            esp_mountpoint=esp_mp,
            esp_free_mb=esp_free_mb,
            kernel_has_ntfs3=kernel_ntfs3,
            ntfs3g_installed=ntfs3g,
            bitlocker_devices=bitlocker_devices,
            has_systemd_boot=has_sd_boot,
            systemd_boot_timeout=sd_boot_timeout,
            nvidia_driver_loaded=nv_loaded,
            nvidia_preserve_vram=nv_preserve,
            nvidia_disabled_sleep_services=nv_disabled,
            kernel_lockdown_mode=lockdown_mode,
            os_prober_installed=os_prober_installed,
            fstab_unsafe_ntfs=fstab_unsafe,
            has_resume_cmdline=has_resume_cmdline,
            ram_mb=ram_mb,
            disk_swap_mb=disk_swap_mb,
            efi_boot_order=efi_boot_order,
            efi_boot_entries=efi_boot_entries,
            logind_handle_lid_switch=lid_switch,
            stale_initramfs_resume_uuid=stale_resume_uuid,
            fstab_missing_uuids=tuple(missing_fstab_uuids),
            cmdline_mem_sleep_default=cmdline_mem_sleep,
            ntp_service_active=ntp_active,
            cmdline_recovery_flags=recovery_flags,
            sleep_conf_disabled_modes=tuple(sorted(sleep_disabled)),
            home_dir=self.home_dir,
        )
