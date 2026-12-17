"""Does the syllabus already teach a skill? Decided in code, from the syllabus text.

Matching a skill to a module is the one place where a wrong answer is invisible to the
methodist (a skill wrongly marked "covered" simply never appears as a gap), so it does
not go through the model. It is alias matching over topic titles and learning outcomes,
with the same stemming used everywhere else.
"""
from __future__ import annotations

from app.ai.normalize.skills import _contains_tokens, _stem, get_registry
from app.ai.schemas import Module, Syllabus

MIN_ALIAS_TOKENS = 1
MIN_ALIAS_CHARS = 5


def _skill_forms(skill_key: str) -> list[str]:
    registry = get_registry()
    skill = registry.skills.get(skill_key)
    forms = [skill_key.removeprefix("new:").replace("_", " ")]
    if skill:
        forms += list(skill.label.values()) + skill.aliases
    return [f for f in forms if len(f) >= MIN_ALIAS_CHARS]


def module_text(module: Module) -> str:
    parts = [module.title]
    parts += [t.title for t in module.topics]
    parts += [o.text for o in module.outcomes]
    return "\n".join(parts)


def modules_covering(skill_key: str, syllabus: Syllabus) -> list[str]:
    """Module ids whose topics or outcomes name this skill."""
    forms = [_stem(f) for f in _skill_forms(skill_key)]
    hits: list[str] = []
    for module in syllabus.modules:
        haystack = _stem(module_text(module))
        if any(_contains_tokens(haystack, form) for form in forms if form):
            hits.append(module.id)
    return hits


def best_module_for(skill_key: str, syllabus: Syllabus) -> Module | None:
    """Where a new topic for this skill belongs.

    Preference order: a module that already touches the same skill, then the module
    whose existing skills share this skill's category, then the largest practical module.
    """
    if not syllabus.modules:
        return None
    covering = modules_covering(skill_key, syllabus)
    if covering:
        return next(m for m in syllabus.modules if m.id == covering[0])

    registry = get_registry()
    skill = registry.skills.get(skill_key)
    category = skill.category if skill else None
    if category:
        scored: list[tuple[int, Module]] = []
        for module in syllabus.modules:
            haystack = _stem(module_text(module))
            score = 0
            for other in registry.skills.values():
                if other.category != category or other.key == skill_key:
                    continue
                forms = [_stem(f) for f in _skill_forms(other.key)]
                if any(_contains_tokens(haystack, f) for f in forms if f):
                    score += 1
            scored.append((score, module))
        best = max(scored, key=lambda pair: (pair[0], pair[1].hours_practice))
        if best[0] > 0:
            return best[1]
    return max(syllabus.modules, key=lambda m: m.hours_practice)
