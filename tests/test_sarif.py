"""SARIF output for the read-only doctor command."""

from __future__ import annotations

import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from dualbootdoc import __version__
from dualbootdoc.cli import main
from dualbootdoc.models import DualBootSnapshot, Finding


class TestSarif(unittest.TestCase):
    def _run(self, findings: list[Finding], lang: str = "en") -> dict:
        snapshot = DualBootSnapshot(home_dir=Path("/home/example"), os_name="not-in-report")
        output = io.StringIO()
        with (
            patch("dualbootdoc.cli.SystemProbe") as probe,
            patch("dualbootdoc.cli.run_diagnostics", return_value=findings),
            redirect_stdout(output),
        ):
            probe.return_value.collect.return_value = snapshot
            self.assertEqual(main(["doctor", "--format", "sarif", "--lang", lang]), 0)
        self.assertNotIn("not-in-report", output.getvalue())
        report = json.loads(output.getvalue())
        self.assertEqual(report["version"], "2.1.0")
        self.assertEqual(len(report["runs"]), 1)
        return report["runs"][0]

    def test_levels_and_repeated_rule(self) -> None:
        findings = [
            Finding(code, severity, "Title", "标题", detail, "详情", "Suggested fix")
            for code, severity, detail in [
                ("DB001", "ERROR", "First"),
                ("DB002", "WARN", "Second"),
                ("DB002", "WARN", "Third"),
                ("DB003", "INFO", "Fourth"),
                ("DB000", "OK", "Healthy"),
            ]
        ]
        run = self._run(findings)
        driver = run["tool"]["driver"]
        self.assertEqual((driver["name"], driver["version"]), ("dualbootdoc", __version__))
        self.assertEqual([r["id"] for r in driver["rules"]], ["DB001", "DB002", "DB003", "DB000"])
        results = run["results"]
        self.assertEqual([r["ruleId"] for r in results], [f.code for f in findings])
        self.assertEqual([r["level"] for r in results], ["error", "warning", "warning", "note", "none"])
        self.assertEqual(results[-1]["kind"], "pass")
        for result, finding in zip(results, findings, strict=True):
            text = result["message"]["text"]
            for part in (finding.title_en, finding.detail_en, finding.suggestion_en):
                self.assertIn(part, text)

    def test_redacts_home_in_localized_messages_and_rules(self) -> None:
        home = Path("/home/example")
        finding = Finding(
            "DB001", "WARN", "Title", f"检查 {home}", "Detail", f"详情 {home.as_posix()}/文件",
            "Suggestion", f"建议 {home}/设置",
        )
        run = self._run([finding], lang="zh")
        self.assertEqual(run["language"], "zh")
        self.assertNotIn("example", json.dumps(run))
        self.assertEqual(run["tool"]["driver"]["rules"][0]["shortDescription"]["text"], "检查 ~")
        text = run["results"][0]["message"]["text"]
        self.assertIn("详情 ~/文件", text)
        self.assertIn("建议 ~/设置", text)

    def test_no_findings(self) -> None:
        self.assertEqual(self._run([])["results"], [])

    def test_conflicting_outputs_are_rejected_before_collecting(self) -> None:
        with tempfile.TemporaryDirectory() as tmp, patch("dualbootdoc.cli.SystemProbe") as probe:
            report = Path(tmp) / "report.html"
            for args in (["--html", str(report)], ["--json"], ["--md"]):
                with self.subTest(args=args), redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as exc:
                    main(["doctor", "--format", "sarif", *args])
                self.assertEqual(exc.exception.code, 2)
            probe.assert_not_called()
            self.assertFalse(report.exists())
