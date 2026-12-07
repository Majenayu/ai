"""Compatibility exports for the Gmail plugin implementation."""

import sys
from plugins.mail import actions as _implementation

sys.modules[__name__] = _implementation
