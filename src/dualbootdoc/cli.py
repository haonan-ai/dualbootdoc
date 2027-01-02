"""Command-line interface for dualbootdoc."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from dualbootdoc import __version__
from dualbootdoc.doctor import (
    render_doctor_html,
    render_doctor_markdown,
    render_doctor_report,
    render_doctor_sarif,
    run_diagnostics,
)
from dualbootdoc.i18n import detect_default_lang, pick
from dualbootdoc.probe import SystemProbe
from dualbootdoc.winreg import (
    build_grub_recommended_diff,
    render_bluetooth_sync_guide,
    render_windows_powershell,
    render_winreg,
    write_winreg_file,
)


def _build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="dualbootdoc",
        description="Zero-dependency Windows + Linux dual-boot & laptop sleep/wake doctor (18 read-only rules) + offline HTML report & safe Windows .reg generator.",
    )
    p.add_argument("--version", action="version", version=f"dualbootdoc {__version__}")
    p.add_argument("--lang", choices=("en", "zh"), default=None, help="Output language (en|zh)")

    sub = p.add_subparsers(dest="cmd")

    p_doc = sub.add_parser("doctor", help="Read-only 18-rule dual-boot & laptop sleep health check.")
    p_doc.add_argument("--lang", choices=("en", "zh"), default=None, help="Output language (en|zh)")
    p_doc.add_argument("--format", choices=("sarif",), help="Print SARIF 2.1.0 JSON to stdout")
    p_doc.add_argument("--json", action="store_true", help="Output structured JSON")
    p_doc.add_argument("--markdown", "--md", action="store_true", help="Output GitHub-Flavored Markdown table")
    p_doc.add_argument("--html", default="", help="Write a self-contained offline HTML report to PATH")

    p_reg = sub.add_parser("winreg", help="Generate a safe Windows .reg file fixing 8h RTC drift & Fast Startup NTFS locks.")
    p_reg.add_argument("--lang", choices=("en", "zh"), default=None, help="Output language (en|zh)")
    p_reg.add_argument("-o", "--out", default="", help="Write .reg file to path (default: print to stdout)")
    p_reg.add_argument("--rtc-only", action="store_true", help="Only include RealTimeIsUniversal=1 (8h clock fix)")
    p_reg.add_argument("--fast-startup-only", action="store_true", help="Only include HiberbootEnabled=0 (NTFS fix)")
    p_reg.add_argument("--undo", action="store_true", help="Generate undo .reg file restoring Windows defaults")

    p_ps = sub.add_parser("winps", help="Print an auditable elevated Windows PowerShell snippet (alternative to .reg).")
    p_ps.add_argument("--rtc-only", action="store_true", help="Only include RealTimeIsUniversal=1")
    p_ps.add_argument("--fast-startup-only", action="store_true", help="Only include HiberbootEnabled=0")
    p_ps.add_argument("--undo", action="store_true", help="Generate undo PowerShell snippet")

    p_gd = sub.add_parser("grub-diff", help="Read-only unified diff preview for safe dual-boot `/etc/default/grub` settings.")
    p_gd.add_argument("--lang", choices=("en", "zh"), default=None, help="Output language (en|zh)")
    p_gd.add_argument("--grub-file", default="/etc/default/grub", help="Path to grub defaults file (default: /etc/default/grub)")

    p_bt = sub.add_parser("bt-guide", help="Print the read-only Windows + Linux Bluetooth LinkKey sync playbook.")
    p_bt.add_argument("--lang", choices=("en", "zh"), default=None, help="Output language (en|zh)")

    p_bun = sub.add_parser("bundle", help="Write apply + undo Windows .reg files, Markdown, and offline HTML report to a folder.")
    p_bun.add_argument("--lang", choices=("en", "zh"), default=None, help="Output language (en|zh)")
    p_bun.add_argument("--out-dir", default="dualbootdoc-bundle", help="Destination directory (default: ./dualbootdoc-bundle)")

    return p


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    if not args.cmd:
        parser.print_help()
        return 0

    lang = detect_default_lang(args.lang)

    if args.cmd == "doctor":
        if args.format and (args.html or args.json or args.markdown):
            parser.error("--format cannot be combined with --html, --json or --markdown")
        snap = SystemProbe().collect()
        findings = run_diagnostics(snap)
        if args.html:
            html_path = Path(args.html)
            html_path.parent.mkdir(parents=True, exist_ok=True)
            html_path.write_text(render_doctor_html(snap, findings, lang=lang), encoding="utf-8")
            print(
                pick(
                    lang,
                    f"Wrote offline HTML diagnostic report: {html_path}",
                    f"已生成离线 HTML 体检报告：{html_path}",
                )
            )
            return 0
        if args.format == "sarif":
            print(render_doctor_sarif(snap, findings, lang=lang))
        elif args.json:
            payload = {
                "version": __version__,
                "system": snap.to_dict(),
                "findings": [f.to_dict(lang=lang) for f in findings],
            }
            print(json.dumps(payload, indent=2, ensure_ascii=False))
        elif args.markdown:
            print(render_doctor_markdown(snap, findings, lang=lang))
        else:
            print(render_doctor_report(snap, findings, lang=lang))
        return 0

    if args.cmd == "winreg":
        fix_rtc = not args.fast_startup_only
        disable_fs = not args.rtc_only
        content = render_winreg(fix_rtc=fix_rtc, disable_fast_startup=disable_fs, undo=args.undo)
        if args.out:
            out_p = write_winreg_file(Path(args.out), content)
            print(
                pick(
                    lang,
                    f"Wrote safe Windows registry script: {out_p}\nDouble-click it on Windows (or run `reg import {out_p.name}` as Administrator) and reboot.",
                    f"已生成 Windows 注册表文件：{out_p}\n切回 Windows 后双击导入（或管理员 PowerShell 执行 `reg import {out_p.name}`）并重启即可生效。",
                )
            )
        else:
            print(content, end="")
        return 0

    if args.cmd == "winps":
        fix_rtc = not args.fast_startup_only
        disable_fs = not args.rtc_only
        print(render_windows_powershell(fix_rtc=fix_rtc, disable_fast_startup=disable_fs, undo=args.undo), end="")
        return 0

    if args.cmd == "grub-diff":
        gp = Path(args.grub_file)
        try:
            raw = gp.read_text(encoding="utf-8", errors="ignore") if gp.is_file() else ""
        except OSError:
            raw = ""
        if not raw:
            print(pick(lang, f"Could not read {gp} (missing or unreadable).", f"未能读取 {gp}（文件不存在或无读权限）。"))
            return 0
        diff_txt = build_grub_recommended_diff(raw, path=str(gp))
        if not diff_txt:
            print(pick(lang, f"{gp} already matches recommended dual-boot GRUB settings!", f"{gp} 已符合推荐双系统配置，无需改动！"))
        else:
            print(diff_txt, end="")
        return 0

    if args.cmd == "bt-guide":
        print(render_bluetooth_sync_guide(lang=lang), end="")
        return 0

    if args.cmd == "bundle":
        out_dir = Path(args.out_dir)
        snap = SystemProbe().collect()
        findings = run_diagnostics(snap)
        fix_p = write_winreg_file(out_dir / "fix-windows-dualboot.reg", render_winreg(undo=False))
        undo_p = write_winreg_file(out_dir / "undo-windows-dualboot.reg", render_winreg(undo=True))
        rep_p = out_dir / "dualboot-report.md"
        rep_p.write_text(render_doctor_markdown(snap, findings, lang=lang) + "\n", encoding="utf-8")
        html_p = out_dir / "dualboot-report.html"
        html_p.write_text(render_doctor_html(snap, findings, lang=lang), encoding="utf-8")
        print(
            pick(
                lang,
                f"Generated dual-boot rescue bundle in {out_dir}:\n  - {fix_p.name}\n  - {undo_p.name}\n  - {rep_p.name}\n  - {html_p.name}",
                f"已生成双系统排障包至 {out_dir}：\n  - {fix_p.name}（Windows 双击导入：修 8 小时时间差 + 关快速启动）\n  - {undo_p.name}（一键还原 Windows 默认值）\n  - {rep_p.name}（Markdown 体检报告）\n  - {html_p.name}（离线 HTML 交互式报告）",
            )
        )
        return 0

    return 0
