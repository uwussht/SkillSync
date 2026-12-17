"""Applying approved changes, versioning them, comparing versions, restoring one.

Three rules:

  * only a suggestion the methodist ACCEPTED or EDITED is applied — pending and
    rejected ones change nothing;
  * a locked topic is never touched, not even as compensation. If a change would
    require it, the change is applied without that compensation and a warning says so;
  * restoring an older version does not erase history: it creates a new version whose
    content is the old one, recorded as a restore.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone

from app.ai.schemas import (
    DiffEntry,
    DiffKind,
    Lang,
    MatchScore,
    Module,
    Outcome,
    Suggestion,
    SuggestionKind,
    SuggestionStatus,
    Syllabus,
    SyllabusDiff,
    SyllabusVersion,
    Topic,
    Warning_,
)

APPLIED_STATUSES = {SuggestionStatus.ACCEPTED, SuggestionStatus.EDITED}

LABELS = {
    DiffKind.ADDED: {Lang.RU: "Добавлено", Lang.KK: "Қосылды", Lang.EN: "Added"},
    DiffKind.REMOVED: {Lang.RU: "Удалено", Lang.KK: "Жойылды", Lang.EN: "Removed"},
    DiffKind.CHANGED: {Lang.RU: "Изменено", Lang.KK: "Өзгертілді", Lang.EN: "Changed"},
}

SUMMARY = {
    Lang.RU: "Принято изменений: {n}. Часы: {before:g} → {after:g}.",
    Lang.KK: "Қабылданған өзгерістер: {n}. Сағаттар: {before:g} → {after:g}.",
    Lang.EN: "{n} change(s) approved. Hours: {before:g} → {after:g}.",
}
RESTORE_SUMMARY = {
    Lang.RU: "Восстановлена версия {number} от {when}.",
    Lang.KK: "{when} нұсқасы {number} қалпына келтірілді.",
    Lang.EN: "Restored version {number} of {when}.",
}
LOCKED_WARNING = {
    Lang.RU: "Тема «{title}» закреплена методистом — часы из неё не сокращались.",
    Lang.KK: "«{title}» тақырыбын методист бекіткен — одан сағат қысқартылмады.",
    Lang.EN: "«{title}» is locked by the methodist — no hours were taken from it.",
}
MISSING_WARNING = {
    Lang.RU: "Изменение «{title}»: целевой модуль не найден, изменение пропущено.",
    Lang.KK: "«{title}» өзгерісі: мақсатты модуль табылмады, өткізіп жіберілді.",
    Lang.EN: "«{title}»: target module not found, change skipped.",
}


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _module(syllabus: Syllabus, module_id: str) -> Module | None:
    return next((m for m in syllabus.modules if m.id == module_id), None)


def total_hours(syllabus: Syllabus) -> float:
    return round(sum(m.hours_total for m in syllabus.modules), 1)


# ------------------------------------------------------------------ applying


def apply_suggestions(
    syllabus: Syllabus,
    suggestions: list[Suggestion],
    *,
    lang: Lang = Lang.RU,
) -> tuple[Syllabus, list[Warning_]]:
    """Return a NEW syllabus with the approved changes applied. The input is untouched."""
    updated = syllabus.model_copy(deep=True)
    warnings: list[Warning_] = []
    applied = [s for s in suggestions if s.status in APPLIED_STATUSES]

    for suggestion in applied:
        module = _module(updated, suggestion.module_id)
        if module is None:
            warnings.append(
                Warning_(code="module_missing", severity="warning",
                         message=MISSING_WARNING[lang].format(title=suggestion.title))
            )
            continue

        text = suggestion.edited_text or suggestion.title

        if suggestion.kind in (SuggestionKind.ADD_TOPIC, SuggestionKind.ADD_ASSESSMENT):
            freed = _apply_compensations(updated, suggestion, warnings, lang)
            module.topics.append(
                Topic(
                    id=f"{module.id}t{len(module.topics) + 1}-new",
                    title=text,
                    hours=suggestion.hours_delta,
                    is_new=True,
                )
            )
            module.hours_practice = round(
                module.hours_practice + suggestion.hours_delta, 1
            )
            module.hours_total = round(
                module.hours_total + suggestion.hours_delta - freed, 1
            )

        elif suggestion.kind is SuggestionKind.ADD_OUTCOME:
            module.outcomes.append(
                Outcome(
                    id=f"{module.id}o{len(module.outcomes) + 1}-new",
                    text=text,
                    level=suggestion.level,
                    is_new=True,
                )
            )

        elif suggestion.kind is SuggestionKind.EDIT_TOPIC:
            topic = next(
                (t for t in module.topics if t.title == suggestion.before), None
            )
            if topic is None:
                warnings.append(
                    Warning_(code="topic_missing", severity="info",
                             message=MISSING_WARNING[lang].format(title=suggestion.title))
                )
            elif topic.locked:
                warnings.append(
                    Warning_(code="topic_locked", severity="warning",
                             message=LOCKED_WARNING[lang].format(title=topic.title))
                )
            else:
                topic.title = text

        elif suggestion.kind is SuggestionKind.REMOVE_TOPIC:
            topic = next(
                (t for t in module.topics if t.title == suggestion.before), None
            )
            if topic is None:
                continue
            if topic.locked:
                warnings.append(
                    Warning_(code="topic_locked", severity="warning",
                             message=LOCKED_WARNING[lang].format(title=topic.title))
                )
            else:
                module.topics.remove(topic)
                module.hours_total = round(module.hours_total - topic.hours, 1)

        elif suggestion.kind is SuggestionKind.REALLOCATE_HOURS:
            freed = _apply_compensations(updated, suggestion, warnings, lang)
            module.hours_total = round(module.hours_total - freed, 1)

    return updated, warnings


def _apply_compensations(
    syllabus: Syllabus, suggestion: Suggestion, warnings: list[Warning_], lang: Lang
) -> float:
    """Shorten the topics the suggestion named. Locked topics are skipped, loudly."""
    freed = 0.0
    for compensation in suggestion.compensations:
        module = _module(syllabus, compensation.module_id)
        if module is None:
            continue
        topic = next((t for t in module.topics if t.id == compensation.topic_id), None)
        if topic is None:
            continue
        if topic.locked:
            warnings.append(
                Warning_(code="topic_locked", severity="warning",
                         message=LOCKED_WARNING[lang].format(title=topic.title))
            )
            continue
        freed += topic.hours - compensation.hours_to
        topic.hours = compensation.hours_to
    return round(freed, 1)


# --------------------------------------------------------------------- diff


def diff_syllabi(
    before: Syllabus,
    after: Syllabus,
    *,
    lang: Lang = Lang.RU,
    from_label: str = "",
    to_label: str = "",
) -> SyllabusDiff:
    """Compare two syllabi. Every entry carries a text label, not only a colour."""
    entries: list[DiffEntry] = []

    before_modules = {m.id: m for m in before.modules}
    after_modules = {m.id: m for m in after.modules}

    for module_id in list(before_modules) + [
        m for m in after_modules if m not in before_modules
    ]:
        old = before_modules.get(module_id)
        new = after_modules.get(module_id)
        title = (new or old).title

        if old is None:
            entries.append(_entry(DiffKind.ADDED, "module", lang, module_id, title,
                                  title=title, after=title))
            continue
        if new is None:
            entries.append(_entry(DiffKind.REMOVED, "module", lang, module_id, title,
                                  title=title, before=title))
            continue

        if old.title != new.title:
            entries.append(_entry(DiffKind.CHANGED, "module", lang, module_id, title,
                                  title=new.title, before=old.title, after=new.title))
        if old.hours_total != new.hours_total:
            entries.append(
                _entry(DiffKind.CHANGED, "hours", lang, module_id, new.title,
                       title=new.title,
                       before=f"{old.hours_total:g} ч.",
                       after=f"{new.hours_total:g} ч.",
                       hours_delta=round(new.hours_total - old.hours_total, 1))
            )

        entries += _diff_items(
            {t.id: t for t in old.topics}, {t.id: t for t in new.topics},
            "topic", lang, module_id, new.title,
            text=lambda t: t.title, hours=lambda t: t.hours,
        )
        entries += _diff_items(
            {o.id: o for o in old.outcomes}, {o.id: o for o in new.outcomes},
            "outcome", lang, module_id, new.title,
            text=lambda o: o.text,
        )

    counts = {kind.value: sum(1 for e in entries if e.kind is kind) for kind in DiffKind}
    return SyllabusDiff(
        from_label=from_label,
        to_label=to_label,
        entries=entries,
        hours_before=total_hours(before),
        hours_after=total_hours(after),
        counts=counts,
    )


def _entry(kind, target, lang, module_id, module_title, **kwargs) -> DiffEntry:
    return DiffEntry(
        kind=kind, target=target, module_id=module_id, module_title=module_title,
        label=LABELS[kind][lang], **kwargs,
    )


def _diff_items(old, new, target, lang, module_id, module_title, *, text, hours=None):
    entries: list[DiffEntry] = []
    for item_id, item in old.items():
        if item_id not in new:
            entries.append(
                _entry(DiffKind.REMOVED, target, lang, module_id, module_title,
                       item_id=item_id, title=text(item), before=text(item),
                       hours_delta=-(hours(item) if hours else 0),
                       locked=getattr(item, "locked", False))
            )
    for item_id, item in new.items():
        if item_id not in old:
            entries.append(
                _entry(DiffKind.ADDED, target, lang, module_id, module_title,
                       item_id=item_id, title=text(item), after=text(item),
                       hours_delta=(hours(item) if hours else 0))
            )
            continue
        previous = old[item_id]
        if text(previous) != text(item):
            entries.append(
                _entry(DiffKind.CHANGED, target, lang, module_id, module_title,
                       item_id=item_id, title=text(item),
                       before=text(previous), after=text(item),
                       locked=getattr(item, "locked", False))
            )
        if hours and hours(previous) != hours(item):
            entries.append(
                _entry(DiffKind.CHANGED, "hours", lang, module_id, module_title,
                       item_id=item_id, title=text(item),
                       before=f"{hours(previous):g} ч.", after=f"{hours(item):g} ч.",
                       hours_delta=round(hours(item) - hours(previous), 1),
                       locked=getattr(item, "locked", False))
            )
    return entries


# ----------------------------------------------------------------- versions


def create_version(
    before: Syllabus,
    after: Syllabus,
    suggestions: list[Suggestion],
    *,
    author: str,
    number: int,
    lang: Lang = Lang.RU,
    match_score: MatchScore | None = None,
    summary: str | None = None,
    restored_from: str | None = None,
) -> SyllabusVersion:
    """Record who, when, what and why. The snapshot is the full syllabus after."""
    applied = [s for s in suggestions if s.status in APPLIED_STATUSES]
    return SyllabusVersion(
        id=f"v-{uuid.uuid4().hex[:8]}",
        syllabus_id=after.id,
        number=number,
        created_at=_now(),
        author=author,
        summary=summary
        or SUMMARY[lang].format(
            n=len(applied), before=total_hours(before), after=total_hours(after)
        ),
        applied_suggestion_ids=[s.id for s in applied],
        reasons=[s.rationale for s in applied if s.rationale],
        snapshot=after.model_copy(deep=True),
        match_score=match_score,
        restored_from=restored_from,
        hours_total=total_hours(after),
    )


def next_number(versions: list[SyllabusVersion]) -> int:
    return max((v.number for v in versions), default=0) + 1


def compare_versions(
    a: SyllabusVersion, b: SyllabusVersion, *, lang: Lang = Lang.RU
) -> SyllabusDiff:
    """Compare any two saved versions."""
    if a.snapshot is None or b.snapshot is None:
        raise ValueError("both versions must carry a snapshot to be compared")
    return diff_syllabi(
        a.snapshot, b.snapshot, lang=lang,
        from_label=f"v{a.number}", to_label=f"v{b.number}",
    )


def restore_version(
    version: SyllabusVersion,
    versions: list[SyllabusVersion],
    *,
    author: str,
    lang: Lang = Lang.RU,
) -> tuple[Syllabus, SyllabusVersion]:
    """Restore an older version as a NEW version. Nothing in history is erased."""
    if version.snapshot is None:
        raise ValueError("this version has no snapshot to restore")
    current = max(versions, key=lambda v: v.number)
    restored = version.snapshot.model_copy(deep=True)
    record = create_version(
        current.snapshot or restored,
        restored,
        [],
        author=author,
        number=next_number(versions),
        lang=lang,
        summary=RESTORE_SUMMARY[lang].format(
            number=version.number, when=version.created_at.date().isoformat()
        ),
        restored_from=version.id,
    )
    return restored, record
