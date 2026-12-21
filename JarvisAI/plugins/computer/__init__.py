"""Computer-use plugin (Phase 5 live wiring) + upgrade status."""
from sunday.plugins import SkillPlugin
from . import skills


class Plugin(SkillPlugin):
    skills_module = skills
