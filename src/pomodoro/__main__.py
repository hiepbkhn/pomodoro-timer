"""Entry point for ``python -m pomodoro`` and the ``pomodoro`` console script."""

from __future__ import annotations

import sys


def main(argv: list[str] | None = None) -> int:
    """Run the application. Returns the process exit code."""
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
