"""Optional AI wording for change proposals.

What the model is allowed to touch: the topic title, the outcome sentence and the
rationale prose. Nothing else. The skill, the module, the hours, the compensations, the
evidence, the confidence and the status are all computed and stay exactly as computed.

Every generated text passes three checks before it is used:

  1. it mentions no number that was not given to it — the model cannot invent a
     statistic, round one, or turn "7 employers" into "most employers in the region";
  2. it mentions no protected attribute (gender, age, ethnicity, disability);
  3. it is non-empty and of sane length.

A text that fails any check is discarded and the template wording stands. So the worst
case of enabling the AI here is the wording we already had.
"""
from __future__ import annotations

import re

from pydantic import BaseModel

from app.ai.content import LEVEL_NAME
from app.ai.llm import cache_key, get_client, sanitize
from app.ai.normalize.skills import get_registry
from app.ai.pipelines.inclusivity import protected_attributes_in
from app.ai.prompts.suggestion import SUGGESTION_INSTRUCTIONS, suggestion_schema_hint
from app.ai.schemas import (
    AIMeta,
    Lang,
    SkillGap,
    Suggestion,
    SuggestionKind,
    Warning_,
)

NUMBER = re.compile(r"\d+(?:[.,]\d+)?")

MAX_TITLE = 120
MAX_OUTCOME = 300
MAX_RATIONALE = 600

LANGUAGE_NAME = {Lang.RU: "Russian", Lang.KK: "Kazakh", Lang.EN: "English"}

REJECTED = {
    Lang.RU: "ИИ-вариант поля «{field}» отклонён ({why}); оставлена исходная формулировка.",
    Lang.KK: "«{field}» өрісінің ЖИ нұсқасы қабылданбады ({why}); бастапқы тұжырым қалды.",
    Lang.EN: "The AI wording for \u00ab{field}\u00bb was rejected ({why}); "
             "the template wording stands.",
}

UNAVAILABLE = {
    Lang.RU: "ИИ-формулировки недоступны для {n} из {total} изменений — показаны шаблонные.",
    Lang.KK: "{total} өзгерістің {n} үшін ЖИ тұжырымдары қолжетімсіз — үлгі мәтіні көрсетілді.",
    Lang.EN: "AI wording was unavailable for {n} of {total} changes — "
             "the template wording is shown.",
}

FACTS = {
    Lang.RU: "Навык: {skill}\nМодуль: {module}\nУровень: {level}\n"
             "Работодателей, требующих навык: {employers}\n"
             "Подтверждений от наставников: {mentors}\n"
             "Уверенность: {confidence} из 100\n"
             "Часов на изменение: {hours}\n",
    Lang.KK: "Дағды: {skill}\nМодуль: {module}\nДеңгей: {level}\n"
             "Дағдыны талап ететін жұмыс берушілер: {employers}\n"
             "Тәлімгерлердің растауы: {mentors}\n"
             "Сенімділік: 100-ден {confidence}\n"
             "Өзгеріске сағат: {hours}\n",
    Lang.EN: "Skill: {skill}\nModule: {module}\nLevel: {level}\n"
             "Employers requiring the skill: {employers}\n"
             "Mentor confirmations: {mentors}\n"
             "Confidence: {confidence} out of 100\n"
             "Hours for the change: {hours}\n",
}


class SuggestionWording(BaseModel):
    topic_title: str = ""
    outcome_text: str = ""
    rationale: str = ""


def numbers_in(text: str) -> set[float]:
    out: set[float] = set()
    for found in NUMBER.findall(text or ""):
        try:
            out.add(float(found.replace(",", ".")))
        except ValueError:
            continue
    return out


def invented_numbers(text: str, allowed: set[float]) -> set[float]:
    """Numbers the model used that it was never given."""
    return {n for n in numbers_in(text) if n not in allowed}


def is_usable(text: str, allowed: set[float], limit: int) -> tuple[bool, str]:
    """Can this generated text be shown to the methodist?"""
    stripped = (text or "").strip()
    if not stripped:
        return False, "empty"
    if len(stripped) > limit:
        return False, f"longer than {limit} characters"
    leaked = protected_attributes_in(stripped)
    if leaked:
        return False, f"mentions protected attributes: {', '.join(leaked)}"
    invented = invented_numbers(stripped, allowed)
    if invented:
        return False, f"states numbers it was not given: {sorted(invented)}"
    return True, ""


def _facts(suggestion: Suggestion, gap: SkillGap | None, lang: Lang,
           module_title: str) -> str:
    registry = get_registry()
    skill_label = (
        gap.label.get(lang.value)
        if gap and gap.label
        else registry.label(suggestion.skill_key or "", lang)
    )
    block = FACTS[lang].format(
        skill=skill_label,
        module=module_title,
        level=LEVEL_NAME[lang][suggestion.level] if suggestion.level else "-",
        employers=gap.unique_employers if gap else 0,
        mentors=len(gap.mentor_ids) if gap else 0,
        confidence=suggestion.confidence.total,
        hours=f"{suggestion.hours_delta:g}",
    )
    quotes = [
        f"- {e.quote.employer or e.quote.source_id}: {e.quote.text.strip()}"
        for e in suggestion.evidence[:5]
    ]
    if quotes:
        block += "\n" + "\n".join(quotes)
    return block


def wording_prompt(suggestion: Suggestion, gap: SkillGap | None = None, *,
                   lang: Lang = Lang.RU,
                   module_title: str = "") -> tuple[str, str]:
    """The (instructions, facts) pair this pipeline sends for one suggestion."""
    return (
        SUGGESTION_INSTRUCTIONS.format(language=LANGUAGE_NAME[lang]),
        _facts(suggestion, gap, lang, module_title),
    )


def wording_cache_key(suggestion: Suggestion, gap: SkillGap | None = None, *,
                      lang: Lang = Lang.RU, module_title: str = "") -> str:
    """Where a recorded answer for this suggestion lives. Used by the demo inventory."""
    instructions, facts = wording_prompt(suggestion, gap, lang=lang,
                                         module_title=module_title)
    # The client's own model, not the global settings: the two can differ in tests
    # and after a settings reload, and a key that points at the wrong file would make
    # `cli demo` report an answer that is not there.
    return cache_key("suggestion", instructions + "\n" + sanitize(facts),
                     get_client().settings.llm_model)


def enrich_suggestion(
    suggestion: Suggestion,
    gap: SkillGap | None = None,
    *,
    lang: Lang = Lang.RU,
    module_title: str = "",
) -> tuple[Suggestion, AIMeta, list[Warning_]]:
    """Return a reworded copy, or the original when the model cannot be trusted here."""
    instructions, facts = wording_prompt(suggestion, gap, lang=lang,
                                         module_title=module_title)
    allowed = numbers_in(facts)

    parsed, meta_dict = get_client().complete_json(
        task="suggestion",
        instructions=instructions,
        document=facts,
        schema=SuggestionWording,
        schema_hint=suggestion_schema_hint(),
        label="established facts",
    )
    meta = AIMeta(**meta_dict)
    if parsed is None:
        return suggestion, meta, []

    warnings: list[Warning_] = []
    updated = suggestion.model_copy(deep=True)

    checks = [
        ("topic_title", parsed.topic_title, MAX_TITLE),
        ("outcome_text", parsed.outcome_text, MAX_OUTCOME),
        ("rationale", parsed.rationale, MAX_RATIONALE),
    ]
    usable: dict[str, str] = {}
    for field, text, limit in checks:
        ok, why = is_usable(text, allowed, limit)
        if ok:
            usable[field] = text.strip()
        else:
            warnings.append(
                Warning_(
                    code="ai_wording_rejected",
                    severity="info",
                    message=REJECTED[lang].format(field=field, why=why),
                )
            )

    if suggestion.kind in (SuggestionKind.ADD_TOPIC, SuggestionKind.ADD_ASSESSMENT):
        if "topic_title" in usable:
            updated.title = usable["topic_title"]
            updated.after = f"{usable['topic_title']} — {suggestion.hours_delta:g} ч."
    elif suggestion.kind is SuggestionKind.ADD_OUTCOME:
        if "outcome_text" in usable:
            updated.title = usable["outcome_text"]
            updated.after = usable["outcome_text"]

    if "rationale" in usable:
        updated.rationale = usable["rationale"]

    # Nothing but wording may change.
    assert updated.hours_delta == suggestion.hours_delta
    assert updated.skill_key == suggestion.skill_key
    assert updated.module_id == suggestion.module_id
    assert updated.status == suggestion.status
    assert [e.quote.text for e in updated.evidence] == [
        e.quote.text for e in suggestion.evidence
    ]
    assert updated.confidence.total == suggestion.confidence.total
    return updated, meta, warnings


def enrich_suggestions(
    suggestions: list[Suggestion],
    gaps: list[SkillGap] | None = None,
    *,
    lang: Lang = Lang.RU,
    modules: dict[str, str] | None = None,
) -> tuple[list[Suggestion], list[Warning_]]:
    """Reword a whole batch. Falls back silently per suggestion, loudly in warnings."""
    by_skill = {g.skill_key: g for g in (gaps or [])}
    modules = modules or {}
    out: list[Suggestion] = []
    warnings: list[Warning_] = []
    unavailable = 0

    for suggestion in suggestions:
        updated, meta, item_warnings = enrich_suggestion(
            suggestion,
            by_skill.get(suggestion.skill_key or ""),
            lang=lang,
            module_title=modules.get(suggestion.module_id, suggestion.module_id),
        )
        out.append(updated)
        warnings += item_warnings
        if meta.error:
            unavailable += 1

    if unavailable:
        warnings.append(
            Warning_(
                code="ai_wording_unavailable",
                severity="info",
                message=UNAVAILABLE[lang].format(n=unavailable,
                                                 total=len(suggestions)),
            )
        )
    return out, warnings
