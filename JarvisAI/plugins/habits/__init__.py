"""Goals, habit streaks, Pomodoro, and sleep coach plugin."""

from sunday.plugins import SkillPlugin
from . import skills


class Plugin(SkillPlugin):
    skills_module = skills
