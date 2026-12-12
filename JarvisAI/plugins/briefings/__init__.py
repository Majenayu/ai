"""Briefings, routines, focus blocking, work mode, and event planning plugin."""

from sunday.plugins import SkillPlugin
from . import skills


class Plugin(SkillPlugin):
    skills_module = skills
