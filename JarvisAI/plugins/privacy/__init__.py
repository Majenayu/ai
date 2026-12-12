"""Privacy, per-person profiles, and guest Wi-Fi helper plugin."""

from sunday.plugins import SkillPlugin
from . import skills


class Plugin(SkillPlugin):
    skills_module = skills
