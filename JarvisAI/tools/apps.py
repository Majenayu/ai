"""Compatibility exports for the desktop-control plugin implementation."""

import sys
from plugins.apps import actions as _implementation

sys.modules[__name__] = _implementation
