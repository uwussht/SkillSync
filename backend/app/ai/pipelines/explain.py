"""The answer to "Why?" - in sentences a methodist can read, not a data dump.

The review screen already shows the chain: quote -> skill -> missing outcome ->
change. This turns that chain into prose, because "6 employers ask for this and your
syllabus has no outcome for it" is an argument, while a table of six rows is homework.

Two rules hold here, and the tests enforce both:

  * **Every number is computed elsewhere.** This module reads `SkillGap`,
    `SkillSplit` and `Suggestion` and never counts anything itself. The model, when
    there is one, may only choose words; `is_usable` rejects wording that introduces
    a number the facts do not contain, and the templated answer is used instead.
  * **It answers with no model at all.** The templates below say everything the
    model would say, in all three languages. The "Why?" button is the heart of the
    review screen, so it cannot be the part that needs the network.

What it deliberately does NOT do is predict how long a skill will stay relevant.
Twenty-five adverts over twelve months cannot support "this skill lasts six years",
and a number like that would be the one invented thing on an otherwise evidenced
screen. `recheck_after` says when to look again instead, which is a claim the data
does support.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, timedelta

from pydantic import BaseModel as _BaseModel

from app.ai.llm import get_client
from app.ai.pipelines.enrich import is_usable
from app.ai.schemas import (
    AIMeta,
    AIResult,
    Explanation,
    ExplanationPoint,
    GapStatus,
    Lang,
    Route,
    SkillGap,
    SkillKind,
    SkillSplit,
    Suggestion,
    Warning_,
)
from app.ai.scoring import (
    IN_DEMAND_MIN_EMPLOYERS,
    SHIFTING_FROM,
    STABLE_FROM,
    employers_phrase,
)

# How soon to look at this skill again, by how steady the demand looks. These are
# review intervals, not predictions: a volatile skill is re-read sooner because we
# know less about it, not because it is known to expire.
RECHECK_MONTHS = {"volatile": 6, "shifting": 12, "stable": 24}
DEFAULT_RECHECK_MONTHS = 12

UNAVAILABLE = {
    Lang.RU: "ИИ-формулировка недоступна ({why}) — показан шаблонный ответ.",
    Lang.KK: "ЖИ тұжырымы қолжетімсіз ({why}) — үлгі жауабы көрсетілді.",
    Lang.EN: "AI wording was unavailable ({why}) \u2014 the templated answer is shown.",
}

REJECTED_WORDING = {
    Lang.RU: "ИИ-вариант поля «{field}» отклонён ({why}); оставлен шаблонный ответ.",
    Lang.KK: "«{field}» өрісінің ЖИ нұсқасы қабылданбады ({why}); үлгі жауабы қалды.",
    Lang.EN: "The AI wording for \u00ab{field}\u00bb was rejected ({why}); "
             "the templated answer stands.",
}


def _meta_fields(meta: dict) -> dict:
    """Only the keys AIMeta declares, so a client change cannot break this."""
    return {k: v for k, v in meta.items() if k in AIMeta.model_fields}


@dataclass
class Facts:
    """Everything the sentences may mention. Assembled from the gap, never counted."""

    skill: str
    employers: int
    quotes: int
    in_demand: bool
    covered: bool
    confidence: int
    confidence_label: str
    stability: int
    stability_label: str
    route: Route
    route_reason: str
    kind: SkillKind
    stable_core: str
    changing: str
    asked_by: list[str]
    hours_delta: float
    change_title: str
    locked_untouched: int

    def allowed_numbers(self) -> set[float]:
        """The numbers wording may contain. Anything else was invented."""
        allowed = {
            float(self.employers), float(self.quotes), float(self.confidence),
            float(self.stability), float(IN_DEMAND_MIN_EMPLOYERS),
            float(STABLE_FROM), float(SHIFTING_FROM), 100.0,
        }
        if self.hours_delta:
            allowed.add(float(self.hours_delta))
        if self.locked_untouched:
            allowed.add(float(self.locked_untouched))
        return allowed


WORDS: dict[Lang, dict[str, str]] = {
    Lang.RU: {
        "headline_add": "«{skill}» просят {n} работодателей, а в программе нет результата обучения по этому навыку.",
        "headline_covered": "«{skill}» просят {n} работодателей, и программа это уже покрывает.",
        "headline_thin": "«{skill}» встречается у {n} работодателей — этого мало, чтобы менять программу.",
        "demand": "Навык просят {n} работодателей; это считается спросом с {min}.",
        "demand_thin": "Навык просят {n} работодателей, порог спроса — {min}.",
        "quotes": "Основание — {q} проверенных цитат: каждая найдена в источнике дословно.",
        "asked_by": "Компании написали напрямую: {who}.",
        "coverage_missing": "Ни один результат обучения в программе не покрывает этот навык.",
        "coverage_ok": "Навык уже встречается в программе — менять нечего, кроме уровня.",
        "confidence": "Уверенность {c} из 100 ({label}): считается в коде по числу работодателей, свежести вакансий, отзывам наставников и прямым цитатам.",
        "stability": "Устойчивость {s} из 100 ({label}): сколько работодателей, сколько месяцев подряд, спрашивают ли о будущем и насколько навык общий.",
        "route_syllabus": "Устойчивый навык, не привязанный к продукту — его место в программе.",
        "route_course": "Навык меняется вместе с «{changing}»: короткий курс можно переписать, когда выйдет новая версия, программу — нет.",
        "route_course_unsteady": "Навык меняется вместе с продуктом — это короткий курс, а не программа.",
        "route_watch": "Пока неясно, что это за навык: доказательств на изменение программы не хватает. Наблюдаем.",
        "route_company": "Это внутренний порядок компании — обучение на стороне работодателя.",
        "change_hours": "Добавляется {h} ч.",
        "change_none": "Конкретное изменение ещё не предложено.",
        "locked": "Темы, закреплённые методистом, не трогаются ({n}).",
        "nothing_applied": "Ничего не изменится, пока вы не нажмёте «Принять».",
        "quotes_original": "Цитаты показаны на языке источника и не переводились.",
        "recheck": "Вернуться к навыку: {d}.",
    },
    Lang.KK: {
        "headline_add": "«{skill}» дағдысын {n} жұмыс беруші сұрайды, ал бағдарламада бұл бойынша оқу нәтижесі жоқ.",
        "headline_covered": "«{skill}» дағдысын {n} жұмыс беруші сұрайды, бағдарлама мұны қамтиды.",
        "headline_thin": "«{skill}» дағдысы {n} жұмыс берушіде кездеседі — бағдарламаны өзгертуге бұл аз.",
        "demand": "Дағдыны {n} жұмыс беруші сұрайды; сұраныс {min} жұмыс берушіден басталады.",
        "demand_thin": "Дағдыны {n} жұмыс беруші сұрайды, сұраныс шегі — {min}.",
        "quotes": "Негіз — {q} тексерілген дәйексөз: әрқайсысы дереккөзде сөзбе-сөз табылған.",
        "asked_by": "Компаниялар тікелей жазды: {who}.",
        "coverage_missing": "Бағдарламадағы бірде-бір оқу нәтижесі бұл дағдыны қамтымайды.",
        "coverage_ok": "Дағды бағдарламада бар — деңгейден басқа өзгертетін нәрсе жоқ.",
        "confidence": "Сенімділік 100-ден {c} ({label}): жұмыс берушілер саны, вакансиялардың жаңалығы, тәлімгер пікірлері және тікелей дәйексөздер бойынша кодта есептеледі.",
        "stability": "Тұрақтылық 100-ден {s} ({label}): қанша жұмыс беруші, қатарынан қанша ай, болашақ туралы сұрай ма және дағдының жалпылығы.",
        "route_syllabus": "Өнімге байланбаған тұрақты дағды — оның орны бағдарламада.",
        "route_course": "Дағды «{changing}» нұсқасымен бірге өзгереді: жаңа нұсқа шыққанда қысқа курсты қайта жазуға болады, бағдарламаны — жоқ.",
        "route_course_unsteady": "Дағды өніммен бірге өзгереді — бұл қысқа курс, бағдарлама емес.",
        "route_watch": "Бұл дағдының түрі әзірге белгісіз: бағдарламаны өзгертуге дәлел жеткіліксіз. Бақылаймыз.",
        "route_company": "Бұл компанияның ішкі тәртібі — оқыту жұмыс беруші тарапында.",
        "change_hours": "{h} сағат қосылады.",
        "change_none": "Нақты өзгеріс әлі ұсынылған жоқ.",
        "locked": "Әдіскер бекіткен тақырыптарға тиіспейміз ({n}).",
        "nothing_applied": "«Қабылдау» батырмасын баспайынша ештеңе өзгермейді.",
        "quotes_original": "Дәйексөздер дереккөз тілінде берілген, аударылмаған.",
        "recheck": "Дағдыға қайта оралу: {d}.",
    },
    Lang.EN: {
        "headline_add": "{n} employers ask for \u201c{skill}\u201d and the syllabus has no learning outcome for it.",
        "headline_covered": "{n} employers ask for \u201c{skill}\u201d, and the syllabus already covers it.",
        "headline_thin": "\u201c{skill}\u201d appears at {n} employers \u2014 too few to change the syllabus on.",
        "demand": "{n} employers ask for this skill; demand starts at {min}.",
        "demand_thin": "{n} employers ask for this skill; the demand threshold is {min}.",
        "quotes": "It rests on {q} verified quotes, each found word for word in its source.",
        "asked_by": "Companies wrote in directly: {who}.",
        "coverage_missing": "No learning outcome in the syllabus covers this skill.",
        "coverage_ok": "The syllabus already teaches this skill; only the level is in question.",
        "confidence": "Confidence {c} of 100 ({label}), computed in code from the number of employers, how recent the adverts are, mentor reviews and direct quotes.",
        "stability": "Stability {s} of 100 ({label}): how many employers, how many months running, whether anyone asks about the future, and how general the skill is.",
        "route_syllabus": "A stable skill, tied to no product, so it belongs in the syllabus itself.",
        "route_course": "This skill moves with \u201c{changing}\u201d: a short course can be rewritten when the next release lands, a syllabus cannot.",
        "route_course_unsteady": "This skill moves with its product, so it is a short course rather than a syllabus change.",
        "route_watch": "What kind of skill this is is not clear yet: too little evidence to change the syllabus. Watching.",
        "route_company": "This is one company's internal procedure, so the training belongs with the employer.",
        "change_hours": "Adds {h} h.",
        "change_none": "No specific change has been proposed yet.",
        "locked": "Topics you locked are left alone ({n}).",
        "nothing_applied": "Nothing changes until you press Accept.",
        "quotes_original": "Quotes are shown in their source language and were not translated.",
        "recheck": "Look at this skill again by {d}.",
    },
}


def _label(labels: dict[str, str], lang: Lang, fallback: str) -> str:
    return labels.get(lang.value) or labels.get("ru") or labels.get("en") or fallback


def collect_facts(
    gap: SkillGap,
    split: SkillSplit | None = None,
    suggestion: Suggestion | None = None,
    *,
    asked_by: list[str] | None = None,
    locked_untouched: int = 0,
    lang: Lang = Lang.RU,
) -> Facts:
    """Read the facts off what code already computed. Counts nothing itself."""
    route = gap.route.route if gap.route else Route.WATCH_LIST
    return Facts(
        skill=_label(gap.label, lang, gap.skill_key),
        employers=gap.unique_employers,
        quotes=len(gap.evidence),
        in_demand=gap.in_demand,
        covered=gap.status is GapStatus.COVERED,
        # Both scores are whole numbers on the screen: code computes them to a
        # fraction, but "confidence 100.0 of 100" reads like a measurement error.
        confidence=round(gap.confidence.total),
        confidence_label=gap.confidence.label.value,
        stability=round(gap.stability.total),
        stability_label=getattr(gap.stability.label, "value", gap.stability.label),
        route=route,
        route_reason=gap.route.reason if gap.route else "",
        kind=(split.kind if split else SkillKind.GENERAL),
        stable_core=(split.stable_core if split else gap.skill_key),
        changing=(split.changing if split else ""),
        asked_by=list(asked_by or []),
        hours_delta=(suggestion.hours_delta if suggestion else 0.0),
        change_title=(suggestion.title if suggestion else ""),
        locked_untouched=locked_untouched,
    )


def recheck_date(stability_label: str, *, today: date | None = None) -> str:
    """When to read this skill again - a review interval, not an expiry date."""
    months = RECHECK_MONTHS.get(stability_label, DEFAULT_RECHECK_MONTHS)
    return ((today or date.today()) + timedelta(days=round(months * 30.44))).isoformat()


def _points(facts: Facts, words: dict[str, str]) -> list[ExplanationPoint]:
    points: list[ExplanationPoint] = []

    if facts.in_demand:
        points.append(ExplanationPoint(
            code="demand",
            text=words["demand"].format(n=facts.employers, min=IN_DEMAND_MIN_EMPLOYERS),
            fact=f"unique_employers={facts.employers}",
        ))
    else:
        points.append(ExplanationPoint(
            code="demand",
            text=words["demand_thin"].format(n=facts.employers,
                                             min=IN_DEMAND_MIN_EMPLOYERS),
            fact=f"unique_employers={facts.employers}",
        ))

    if facts.quotes:
        points.append(ExplanationPoint(
            code="demand",
            text=words["quotes"].format(q=facts.quotes),
            fact=f"verified_quotes={facts.quotes}",
        ))
    if facts.asked_by:
        points.append(ExplanationPoint(
            code="demand",
            text=words["asked_by"].format(who=", ".join(facts.asked_by)),
            fact=f"requests={len(facts.asked_by)}",
        ))

    points.append(ExplanationPoint(
        code="coverage",
        text=words["coverage_ok"] if facts.covered else words["coverage_missing"],
        fact=f"covered={facts.covered}",
    ))
    points.append(ExplanationPoint(
        code="confidence",
        text=words["confidence"].format(c=facts.confidence,
                                        label=facts.confidence_label),
        fact=f"confidence={facts.confidence}",
    ))
    points.append(ExplanationPoint(
        code="stability",
        text=words["stability"].format(s=facts.stability, label=facts.stability_label),
        fact=f"stability={facts.stability}",
    ))

    if facts.route is Route.SYLLABUS:
        route_text = words["route_syllabus"]
    elif facts.route is Route.COURSE:
        # Two quite different reasons end in a course, and saying the wrong one is
        # worse than saying nothing: a skill tied to a product version, or a general
        # skill the evidence is not yet steady enough to put in the syllabus.
        if facts.changing:
            route_text = words["route_course"].format(changing=facts.changing)
        else:
            route_text = words["route_course_unsteady"]
    elif facts.route is Route.COMPANY_TRAINING:
        route_text = words["route_company"]
    else:
        route_text = words["route_watch"]
    points.append(ExplanationPoint(
        code="route", text=route_text, fact=f"route={facts.route.value}",
    ))
    return points


def explain_gap(
    gap: SkillGap,
    split: SkillSplit | None = None,
    suggestion: Suggestion | None = None,
    *,
    asked_by: list[str] | None = None,
    locked_untouched: int = 0,
    lang: Lang = Lang.RU,
    today: date | None = None,
) -> AIResult:
    """One skill, explained. Works with no model; the model only rewords."""
    facts = collect_facts(gap, split, suggestion, asked_by=asked_by,
                          locked_untouched=locked_untouched, lang=lang)
    words = WORDS.get(lang, WORDS[Lang.RU])

    if not facts.in_demand:
        headline = words["headline_thin"].format(skill=facts.skill, n=facts.employers)
    elif facts.covered:
        headline = words["headline_covered"].format(skill=facts.skill,
                                                    n=facts.employers)
    else:
        headline = words["headline_add"].format(skill=facts.skill, n=facts.employers)

    changes: list[str] = []
    if facts.change_title:
        changes.append(facts.change_title)
    if facts.hours_delta:
        changes.append(words["change_hours"].format(h=facts.hours_delta))
    if not changes:
        changes.append(words["change_none"])

    unchanged = [words["nothing_applied"], words["quotes_original"]]
    if facts.locked_untouched:
        unchanged.insert(0, words["locked"].format(n=facts.locked_untouched))

    explanation = Explanation(
        skill_key=gap.skill_key,
        headline=headline,
        why=_points(facts, words),
        what_changes=changes,
        what_does_not_change=unchanged,
        sources=list(gap.evidence),
        stability_label=facts.stability_label,
        recheck_after=recheck_date(facts.stability_label, today=today),
        lang=lang,
    )
    return AIResult(
        ok=True,
        meta=AIMeta(model="template", demo_mode=False, cache_hit=False),
        data={"explanation": explanation, "facts": facts},
        warnings=[],
    )


def explain_decision(decision, *, locked_untouched: int = 0, lang: Lang = Lang.RU,
                     today: date | None = None) -> AIResult:
    """The same answer, from a routing Decision, which already carries the split."""
    return explain_gap(
        decision.gap,
        decision.split,
        asked_by=list(decision.asked_by),
        locked_untouched=locked_untouched,
        lang=lang,
        today=today,
    )


# ------------------------------------------------------------------- the model

HEADLINE_LIMIT = 240
PARAGRAPH_LIMIT = 700

# "This skill will stay relevant for six years" is the one sentence this screen must
# never produce. The number guard cannot catch it - the digit is often a number the
# facts do contain, as "6 verified quotes" and "6 years" share a 6 - so the claim
# itself is what gets refused, in the three languages the screen speaks.
LIFESPAN_CLAIM = re.compile(
    r"(?:\b\d+\s*(?:year|years|yrs?)\b"
    r"|\d+\s*(?:год|года|годa|лет|году|годов)\b"
    r"|\d+\s*(?:жыл|жылға|жылдан)\b"
    r"|\b(?:next|coming)\s+\w+\s+years?\b"
    r"|(?:ещё|еще)\s+\w*\s*(?:год|года|лет)\b)",
    re.IGNORECASE,
)


def promises_a_lifespan(text: str) -> bool:
    """Does this wording claim how long the skill will stay relevant?"""
    return bool(LIFESPAN_CLAIM.search(text or ""))

EXPLAIN_INSTRUCTIONS = (
    "You are helping a college methodist understand one proposed syllabus change.\n"
    "You are given FACTS that an application computed. Rewrite them as a short, "
    "plain explanation a busy teacher can read in fifteen seconds.\n"
    "Rules:\n"
    "1. Use only the facts given. Never add a number, a date, a percentage or an "
    "employer that is not in them. Never estimate how many years a skill will "
    "stay relevant: nobody measured that.\n"
    "2. Never mention gender, age, ethnicity, disability or any personal "
    "characteristic.\n"
    "3. Do not translate or alter quotes.\n"
    "4. Say what changes and that nothing is applied until the methodist accepts.\n"
    "5. Answer in the language code given, and in JSON only."
)


class ExplanationWording(_BaseModel):
    """What the model is allowed to replace: the wording, and nothing else."""

    headline: str = ""
    paragraph: str = ""


def wording_prompt(facts: Facts, lang: Lang) -> str:
    """The facts, as text. Nothing here is the model's to recompute."""
    lines = [
        f"language: {lang.value}",
        f"skill: {facts.skill}",
        f"employers asking: {facts.employers} (demand threshold {IN_DEMAND_MIN_EMPLOYERS})",
        f"verified quotes: {facts.quotes}",
        f"already in the syllabus: {'yes' if facts.covered else 'no'}",
        f"confidence: {facts.confidence} of 100 ({facts.confidence_label})",
        f"stability: {facts.stability} of 100 ({facts.stability_label})",
        f"decision: {facts.route.value}",
        f"reason the application gives: {facts.route_reason}",
        f"skill type: {facts.kind.value}",
    ]
    if facts.changing:
        lines.append(f"the part that changes: {facts.changing}")
    if facts.asked_by:
        lines.append(f"companies that wrote in: {', '.join(facts.asked_by)}")
    if facts.change_title:
        lines.append(f"proposed change: {facts.change_title}")
    if facts.hours_delta:
        lines.append(f"hours added: {facts.hours_delta}")
    if facts.locked_untouched:
        lines.append(f"locked topics left alone: {facts.locked_untouched}")
    return "\n".join(lines)


def explain_gap_with_ai(
    gap: SkillGap,
    split: SkillSplit | None = None,
    suggestion: Suggestion | None = None,
    *,
    asked_by: list[str] | None = None,
    locked_untouched: int = 0,
    lang: Lang = Lang.RU,
    today: date | None = None,
) -> AIResult:
    """The templated answer, then the model's wording where the guards allow it.

    The structure, the facts and the quotes never come from the model. If it is
    unavailable, or says anything the guards reject, the templated answer stands and
    a warning says so - the methodist is never shown wording nobody checked.
    """
    result = explain_gap(gap, split, suggestion, asked_by=asked_by,
                        locked_untouched=locked_untouched, lang=lang, today=today)
    explanation: Explanation = result.data["explanation"]
    facts: Facts = result.data["facts"]

    parsed, meta = get_client().complete_json(
        task="explain",
        instructions=EXPLAIN_INSTRUCTIONS,
        document=wording_prompt(facts, lang),
        schema=ExplanationWording,
        label="facts",
    )
    warnings: list[Warning_] = []
    if parsed is None:
        warnings.append(Warning_(
            code="ai_wording_unavailable",
            severity="info",
            message=UNAVAILABLE[lang].format(why=meta.get("error") or "no model"),
        ))
        return AIResult(ok=True, meta=AIMeta(**_meta_fields(meta)),
                        data=result.data, warnings=warnings)

    allowed = facts.allowed_numbers()
    for field, limit in (("headline", HEADLINE_LIMIT), ("paragraph", PARAGRAPH_LIMIT)):
        value = getattr(parsed, field, "") or ""
        ok, why = is_usable(value, allowed, limit)
        if ok and promises_a_lifespan(value):
            ok, why = False, "claims how long the skill will stay relevant"
        if not ok:
            if value.strip():
                warnings.append(Warning_(
                    code="ai_wording_rejected",
                    severity="warning",
                    message=REJECTED_WORDING[lang].format(field=field, why=why),
                ))
            continue
        if field == "headline":
            explanation.headline = value.strip()
        else:
            explanation.paragraph = value.strip()
        explanation.wording_from = "model"

    return AIResult(ok=True, meta=AIMeta(**_meta_fields(meta)),
                    data={"explanation": explanation, "facts": facts},
                    warnings=warnings)
