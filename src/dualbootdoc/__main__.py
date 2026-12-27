"""Module entrypoint for `python -m dualbootdoc`."""

from __future__ import annotations

import sys

from dualbootdoc.cli import main

if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
