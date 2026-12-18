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

from app.ai.normalize.skills import get_registry, get_specialty_registries


def load_skills() -> list[dict]:
    """Every specialty's dictionary, in the shape `app/seed/loader.py` stores.

    The Skill table is one catalog for the whole college, so it holds the
    vocabulary of every specialty taught. That is not the same as merging the
    dictionaries: each one keeps its own alias index for *matching* (see
    `get_specialty_registries`), and a skill nobody's adverts ask for is simply
    never in demand, so carrying it here costs nothing.

    The deployment's own specialty is listed first, so a key defined twice keeps
    the primary dictionary's wording.
    """
    rows: list[dict] = []
    seen: set[str] = set()
    primary = get_registry()
    others = [r for code, r in sorted(get_specialty_registries().items())
              if code != primary.specialty]
    for registry in (primary, *others):
        for key, skill in sorted(registry.skills.items()):
            if key in seen:
                continue
            seen.add(key)
            rows.append({
                "key": key,
                "name_en": skill.label.get("en", key),
                "name_ru": skill.label.get("ru", key),
                "name_kk": skill.label.get("kk", key),
                "category": skill.category,
                "aliases": list(skill.aliases),
            })
    return rows


SKILLS: list[dict] = load_skills()
