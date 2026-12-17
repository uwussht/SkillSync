"""Canonical skill vocabulary - a projection of the one dictionary.

The skills live in `app/ai/data/skills.json`, with their Kazakh / Russian /
English names and the real wordings seen in job ads, so "диагностика ПЛК",
"PLC troubleshooting" and "ПЛК ақаулықтарын жою" all merge into one skill.

This module existed as a second list of 14 skills against that file's 20, and
only 6 keys were shared: "industrial_safety" here was "hse_industrial_safety"
there, "vfd" was "vfd_drives", "instrumentation" was "sensors_actuators". A gap
on one screen was therefore a different gap on the other, and the two agreed only
where the keys happened to coincide. Its wordings were merged into the dictionary
and it now reads from it.

One entry did not survive the merge: "tia_portal_v18". A product version is not a
skill - that is the whole point of the stable/changing split - so TIA Portal V18
is matched by `app/ai/normalize/products.py` and routed to a course, rather than
sitting in the syllabus vocabulary as if a programme could teach it for years.
"""
from __future__ import annotations

from app.ai.normalize.skills import get_registry


def load_skills() -> list[dict]:
    """The dictionary in the shape `app/seed/loader.py` stores."""
    registry = get_registry()
    return [
        {
            "key": key,
            "name_en": skill.label.get("en", key),
            "name_ru": skill.label.get("ru", key),
            "name_kk": skill.label.get("kk", key),
            "category": skill.category,
            "aliases": list(skill.aliases),
        }
        for key, skill in sorted(registry.skills.items())
    ]


SKILLS: list[dict] = load_skills()
