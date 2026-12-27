"""Lightweight EN/ZH localization helper for dualbootdoc."""

from __future__ import annotations

import os


def detect_default_lang(explicit: str | None = None) -> str:
    if explicit in {"en", "zh"}:
        return explicit
    for key in ("LC_ALL", "LC_MESSAGES", "LANG", "LANGUAGE"):
        val = (os.environ.get(key) or "").lower()
        if val.startswith("zh"):
            return "zh"
    return "en"


def pick(lang: str, en: str, zh: str) -> str:
    return zh if lang == "zh" else en
