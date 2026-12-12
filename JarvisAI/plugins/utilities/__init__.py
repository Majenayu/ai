"""Everyday utilities, converters, calculators, and reference plugin."""

from sunday.plugins import SkillPlugin
from . import skills


class Plugin(SkillPlugin):
    skills_module = skills
