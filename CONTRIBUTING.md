# Contributing to `dualbootdoc`

Thank you for helping make Linux HiDPI desktops and CJK typography razor-sharp!

## Local Development

```bash
git clone https://github.com/haonan-ai/dualbootdoc.git
cd dualbootdoc
ruff check src tests scripts
PYTHONPATH=src python3 -W error -m unittest discover -s tests -v
python3 scripts/build_zipapp.py
```

## Guidelines
- Keep `src/dualbootdoc/` 100% pure Python 3.10+ standard library (zero third-party runtime dependencies).
- Never mutate `/usr/share/applications/` or system-wide `/etc/fonts/` — keep all fixes strictly user-local and reversible via `dualbootdoc restore`.
- Include unit tests covering any new desktop environment, distro package manager, or fontconfig edge case.
