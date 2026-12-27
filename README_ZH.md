# dualbootdoc — Windows + Linux 双系统与笔记本休眠体检工具

[![CI](https://github.com/haonan-ai/dualbootdoc/actions/workflows/ci.yml/badge.svg)](https://github.com/haonan-ai/dualbootdoc/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

[English README](README.md) · [同系列 Linux 装机工具：`imedoc`（中文输入法）](https://github.com/haonan-ai/imedoc) · [`crispdesk`（高分屏缩放与中文字体）](https://github.com/haonan-ai/crispdesk)

零第三方依赖 Python 3 命令行工具，一次只读排查 **Windows + Linux（Ubuntu / Debian / Arch / CachyOS / Fedora / openSUSE）双系统与笔记本休眠 14 大高频坑**：

1. **双系统时间差 8 小时（`DB001`）**：检测 Windows 双系统与 `RTC in local TZ`，一键生成 Windows 注册表（`RealTimeIsUniversal=1`），不破坏 Linux UTC 规范；
2. **NTFS 数据盘变只读 / `hiberfil.sys` 锁盘 / BitLocker 加密卷（`DB002`/`DB003`/`DB012`/`DB013`）**：拒绝盲目 `ntfsfix` 毁数据，安全生成关闭 Windows 快速启动（`HiberbootEnabled=0`）的 `.reg` 与一键还原 `.reg`，并识别 Windows 11 BitLocker 加密分区给出 `cryptsetup --type bitlk` 安全解锁命令；
3. **GRUB 与 `systemd-boot` 隐藏菜单 / 找不到 Windows（`DB004`–`DB006`/`DB014`）**：只读检查 `/etc/default/grub` 与 `loader.conf`（兼容 Arch/CachyOS/Pop!_OS/Fedora `systemd-boot`），并提供 `grub-diff` 只读预览；
4. **蓝牙耳机/鼠标切系统反复重配对（`DB007`）**：检测双系统已配对蓝牙设备并给出 LinkKey 同步路径；
5. **笔记本合盖放包发烫掉电（`DB008`–`DB010`）**：排查 `s2idle` vs `deep`（S3）、`/proc/acpi/wakeup` USB 瞬间唤醒源及 `tlp` 与 `power-profiles-daemon` 冲突；
6. **EFI 分区空间不足（`DB011`）**：预警 100MB 默认 ESP 剩余 `< 30 MB` 导致的内核/系统更新失败。

## 三步上手

```bash
# 1. 只读体检（不改系统任何文件）
uvx --from git+https://github.com/haonan-ai/dualbootdoc dualbootdoc doctor --lang zh

# 2. 一键生成 Windows 双击修复注册表 + 一键还原注册表 + Markdown 报告
uvx --from git+https://github.com/haonan-ai/dualbootdoc dualbootdoc bundle --out-dir ./dualboot-fix --lang zh
```

## 安全红线

`dualbootdoc` **绝不自动修改 `/etc/default/grub`、分区表或盲跑 `ntfsfix`**，零变砖风险；所有 Windows 侧注册表修改均配对生成 `undo-windows-dualboot.reg` 可随时恢复默认。
