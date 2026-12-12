"""Discover and run all Section 1 plugin test suites under tests/plugins/."""

import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def load_tests(loader, standard_tests, pattern):
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    plugins_tests_dir = ROOT / "tests" / "plugins"
    for subdir in sorted(plugins_tests_dir.iterdir()):
        if subdir.is_dir() and not subdir.name.startswith("_"):
            standard_tests.addTests(
                unittest.TestLoader().discover(
                    start_dir=str(subdir),
                    pattern="test_*.py",
                    top_level_dir=str(subdir),
                )
            )
    return standard_tests
