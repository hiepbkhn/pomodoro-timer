"""Entry point for ``python -m pomodoro`` and the ``pomodoro`` console script."""

from __future__ import annotations

import sys

from pomodoro.app import main

__all__ = ["main"]


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
