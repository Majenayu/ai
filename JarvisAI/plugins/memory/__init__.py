"""Personal memory, contacts, password manager launcher, and encrypted vault plugin."""

from sunday.plugins import SkillPlugin
from . import skills


class Plugin(SkillPlugin):
    skills_module = skills
