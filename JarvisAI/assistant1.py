"""Compatibility wrapper for the Sunday assistant runtime."""

import sys

from sunday.core import runtime


if __name__ == "__main__":
    runtime.main()
else:
    sys.modules[__name__] = runtime
