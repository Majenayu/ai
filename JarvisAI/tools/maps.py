"""Compatibility exports for the maps plugin implementation."""

import sys
from plugins.maps import actions as _implementation

sys.modules[__name__] = _implementation
