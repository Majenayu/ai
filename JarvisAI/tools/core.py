"""Compatibility exports for the built-in everyday and system tools."""

import sys
from plugins.core import actions as _implementation

sys.modules[__name__] = _implementation
