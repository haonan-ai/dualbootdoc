# dualbootdoc — Windows + Linux 双系统与笔记本休眠体检工具

[![CI](https://github.com/haonan-ai/dualbootdoc/actions/workflows/ci.yml/badge.svg)](https://github.com/haonan-ai/dualbootdoc/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

[English README](README.md) · [同系列 Linux 装机工具：`imedoc`（中文输入法）](https://github.com/haonan-ai/imedoc) · [`crispdesk`（高分屏缩放与中文字体）](https://github.com/haonan-ai/crispdesk)

零第三方依赖 Python 3 命令行工具，一次只读排查 **Windows + Linux（Ubuntu / Debian / Arch / CachyOS / Fedora / openSUSE）双系统与笔记本休眠 25 大高频坑（`DB001`–`DB025`）**：

1. **双系统时间差 8 小时与未开 NTP（`DB001`/`DB025`）**：检测 Windows 双系统、`RTC in local TZ` 与 `timedatectl` NTP 状态，一键生成 Windows 注册表（`RealTimeIsUniversal=1`），不破坏 Linux UTC 规范；
2. **NTFS 数据盘只读 / `fstab` 缺失 UUID 进急救模式 / BitLocker 加密卷（`DB002`/`DB003`/`DB012`/`DB013`/`DB018`/`DB023`）**：拒绝盲目 `ntfsfix` 毁数据，安全生成关闭 Windows 快速启动（`HiberbootEnabled=0`）的 `.reg` 与一键还原 `.reg`，识别 Windows 11 BitLocker 加密分区，并预警 `/etc/fstab` 挂载 NTFS 或缺失 `UUID=` 漏写 `nofail` 导致的开机卡死 Emergency Mode 惨案；
3. **GRUB、`systemd-boot` 与 UEFI `BootOrder` 劫持 / `initramfs` 失效 resume 拖慢开机 30–90 秒（`DB004`–`DB006`/`DB014`/`DB017`/`DB020`/`DB022`）**：只读检查 `/etc/default/grub`、`os-prober`、`loader.conf`、`efibootmgr` 启动顺序与 `/etc/initramfs-tools/conf.d/resume`，并提供 `grub-diff` 只读预览；
4. **蓝牙耳机/鼠标切系统反复重配对（`DB007` + `bt-guide`）**：检测双系统已配对蓝牙设备，并提供完整无损的 Windows `BTHPORT\Parameters\Keys` → BlueZ LinkKey 同步指南；
5. **笔记本合盖放包发烫 / NVIDIA 唤醒黑屏 / Secure Boot 禁休眠（`DB008`–`DB010`/`DB015`/`DB016`/`DB019`/`DB021`/`DB024`）**：排查 `s2idle` / `mem_sleep_default=s2idle` vs `deep`（S3）、`logind` `HandleLidSwitch=ignore`、`/proc/acpi/wakeup` USB 唤醒源、`tlp` 冲突、NVIDIA `PreserveVideoMemoryAllocations` 与 `nvidia-suspend` 服务，以及 Windows 11 Secure Boot Kernel Lockdown 导致 `systemctl hibernate` 报 `Operation not permitted` 的根因；
6. **EFI 分区空间不足（`DB011`）**：预警 100MB 默认 ESP 剩余 `< 30 MB` 导致的内核/系统更新失败。

## 三步上手

```bash
# 1. 只读 25 项体检（不改系统任何文件），支持 --html 导出单文件离线报告
uvx dualbootdoc doctor --lang zh
uvx dualbootdoc doctor --html ./dualboot-report.html --lang zh

# 向标准输出写入 SARIF 2.1.0 报告，供编辑器和持续集成工具读取。用户主目录显示为 ~。
uvx dualbootdoc doctor --format sarif --lang zh

# 2. 一键生成 Windows 双击修复/还原注册表 + Markdown + 离线 HTML 体检包
uvx dualbootdoc bundle --out-dir ./dualboot-fix --lang zh

# 3. 查看双系统蓝牙 LinkKey 同步手册或只读 GRUB diff
uvx dualbootdoc bt-guide --lang zh
uvx dualbootdoc grub-diff
```

## 安全红线

`dualbootdoc` **绝不自动修改 `/etc/default/grub`、`/etc/fstab`、分区表或盲跑 `ntfsfix`**，零变砖风险；所有 Windows 侧注册表修改均配对生成 `undo-windows-dualboot.reg` 可随时恢复默认。
