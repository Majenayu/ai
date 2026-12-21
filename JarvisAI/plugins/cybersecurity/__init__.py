"""Cybersecurity plugin (agent Aegis): list.txt abilities 0501-0600.

Defensive only. See docs/CYBERSECURITY.md for per-ID coverage.
"""
from sunday.plugins import SkillPlugin
from . import skills


class Plugin(SkillPlugin):
    skills_module = skills
