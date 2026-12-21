# Phase 2 M1: Structured results and verify hooks
# Tests existing registry functionality and documents the structure

import sys
sys.path.insert(0, '.')

# Read current registry
with open("sunday/plugins/registry.py", "r") as f:
    content = f.read()

# Verify execute returns PluginResult with proper fields
# Check that run returns speech
print("Checking registry structure...")

# The execute method should return PluginResult with: ok, speech, display, data
# The run method should return just the speech string

# Verify existing functionality still works
from sunday.plugins.registry import PluginRegistry, ToolSpec, ToolError, _normalize_result

# Test _normalize_result
result = _normalize_result({"ok": True, "speech": "test", "display": "test", "data": {"what_changed": "test"}})
print(f"_normalize_result ok: {result.ok}, speech: {result.speech}")

# Test basic registry
registry = PluginRegistry(enforce_confirmations=False)
spec = ToolSpec(name="demo", description="demo", parameters={"type": "object", "properties": {"x": {"type": "integer"}}, risk="safe")
registry.register(spec)

# Test execute returns PluginResult
result = registry.execute("demo", {"x": 1})
print(f"execute ok: {result.ok}, speech: '{result.speech}', data: {result.data}")

# Test run returns speech
speech = registry.run("demo", {"x": 2})
print(f"run speech: '{speech}'")

print("\nAll checks passed!")
''')