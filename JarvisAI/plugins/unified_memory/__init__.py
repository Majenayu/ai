"""Unified long-term memory plugin (Phase 3 live wiring)."""
from sunday.plugins import SkillPlugin
from . import skills


class Plugin(SkillPlugin):
    skills_module = skills
