# -*- coding: utf-8 -*-
"""Syllabus diff.

Every diff row carries both a color hint AND a text label, so meaning is never
conveyed by color alone (accessibility requirement).
"""
from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from ..models import ChangeProposal, Module, Syllabus

LABELS = {
    "added": {"en": "Added", "ru": "Добавлено", "kk": "Қосылды"},
    "removed": {"en": "Removed", "ru": "Удалено", "kk": "Жойылды"},
    "changed": {"en": "Changed", "ru": "Изменено", "kk": "Өзгертілді"},
    "unchanged": {"en": "Unchanged", "ru": "Без изменений", "kk": "Өзгеріссіз"},
}


def _row(kind: str, text: str, *, lang: str = "ru", **extra: Any) -> dict:
    return {
        "kind": kind,                      # added | removed | changed | unchanged
        "label": LABELS[kind][lang if lang in ("en", "ru", "kk") else "ru"],
        "color": {"added": "green", "removed": "red",
                  "changed": "amber", "unchanged": "neutral"}[kind],
        "text": text,
        **extra,
    }


def snapshot(syllabus: Syllabus) -> dict:
    """Serializable picture of the syllabus - also used for version history."""
    return {
        "title": syllabus.title,
        "language": syllabus.language,
        "modules": [
            {
                "id": m.id,
                "code": m.code,
                "title": m.title,
                "theory_hours": m.theory_hours,
                "practice_hours": m.practice_hours,
                "total_hours": m.total_hours,
                "locked": m.locked,
                "topics": [
                    {"id": t.id, "title": t.title, "hours": t.hours,
                     "locked": t.locked, "skill_key": t.skill_key}
                    for t in m.topics
                ],
                "outcomes": [
                    {"id": o.id, "text": o.text, "level": o.level, "locked": o.locked}
                    for o in m.outcomes
                ],
            }
            for m in syllabus.modules
        ],
    }


def proposal_diff(db: Session, proposal: ChangeProposal, *, lang: str = "ru") -> list[dict]:
    """Diff rows for one proposal, shown next to the syllabus preview."""
    rows: list[dict] = []
    p = proposal.payload or {}
    module = db.get(Module, proposal.module_id) if proposal.module_id else None
    where = f'{module.code} — {module.title}' if module else "—"

    if proposal.kind in ("add_topic", "add_module"):
        rows.append(_row("added", f'{p.get("topic_title", "")} ({p.get("hours", 0)} ч)',
                         lang=lang, scope="topic", module=where,
                         detail={"theory_hours": p.get("theory_hours"),
                                 "practice_hours": p.get("practice_hours")}))
        if p.get("learning_outcome"):
            rows.append(_row("added", p["learning_outcome"], lang=lang,
                             scope="learning_outcome", module=where))
        if module:
            old = module.total_hours
            new = old + int(p.get("hours", 0) or 0)
            rows.append(_row("changed", f'{old} ч → {new} ч', lang=lang,
                             scope="module_hours", module=where,
                             detail={"from": old, "to": new}))
        for cand in (p.get("hours_balance") or {}).get("candidates", [])[:3]:
            rows.append(_row("changed",
                             f'{cand["title"]}: {cand["current_hours"]} ч → '
                             f'{cand["current_hours"] - cand["can_reduce_by"]} ч '
                             f'(предложение по балансу часов)',
                             lang=lang, scope="hours_balance_suggestion",
                             module=where, detail=cand, applied=False))
    elif proposal.kind == "edit_topic":
        rows.append(_row("removed", p.get("old_title", ""), lang=lang, scope="topic", module=where))
        rows.append(_row("added", p.get("topic_title", ""), lang=lang, scope="topic", module=where))
    elif proposal.kind == "remove_topic":
        rows.append(_row("removed", p.get("topic_title", ""), lang=lang, scope="topic", module=where))
    elif proposal.kind == "change_hours":
        rows.append(_row("changed",
                         f'{p.get("from_hours")} ч → {p.get("to_hours")} ч',
                         lang=lang, scope="module_hours", module=where))
    elif proposal.kind == "add_outcome":
        rows.append(_row("added", p.get("learning_outcome", ""), lang=lang,
                         scope="learning_outcome", module=where))
    return rows


def snapshot_diff(before: dict, after: dict, *, lang: str = "ru") -> list[dict]:
    """Compare two snapshots (used by version history)."""
    rows: list[dict] = []
    bmods = {m.get("code") or m.get("title"): m for m in before.get("modules", [])}
    amods = {m.get("code") or m.get("title"): m for m in after.get("modules", [])}

    for key in sorted(set(bmods) | set(amods)):
        b, a = bmods.get(key), amods.get(key)
        if b and not a:
            rows.append(_row("removed", f'Модуль: {b["title"]}', lang=lang, scope="module"))
            continue
        if a and not b:
            rows.append(_row("added", f'Модуль: {a["title"]}', lang=lang, scope="module"))
            continue
        assert a and b
        if a["total_hours"] != b["total_hours"]:
            rows.append(_row("changed",
                             f'{a["title"]}: {b["total_hours"]} ч → {a["total_hours"]} ч',
                             lang=lang, scope="module_hours", module=a["title"]))
        bt = {t["title"]: t for t in b["topics"]}
        at = {t["title"]: t for t in a["topics"]}
        for t in sorted(set(at) - set(bt)):
            rows.append(_row("added", f'{at[t]["title"]} ({at[t]["hours"]} ч)',
                             lang=lang, scope="topic", module=a["title"]))
        for t in sorted(set(bt) - set(at)):
            rows.append(_row("removed", f'{bt[t]["title"]} ({bt[t]["hours"]} ч)',
                             lang=lang, scope="topic", module=a["title"]))
        for t in sorted(set(bt) & set(at)):
            if bt[t]["hours"] != at[t]["hours"]:
                rows.append(_row("changed",
                                 f'{t}: {bt[t]["hours"]} ч → {at[t]["hours"]} ч',
                                 lang=lang, scope="topic_hours", module=a["title"]))
        bo = {o["text"] for o in b["outcomes"]}
        ao = {o["text"] for o in a["outcomes"]}
        for o in sorted(ao - bo):
            rows.append(_row("added", o, lang=lang, scope="learning_outcome", module=a["title"]))
        for o in sorted(bo - ao):
            rows.append(_row("removed", o, lang=lang, scope="learning_outcome", module=a["title"]))
    if not rows:
        rows.append(_row("unchanged", "Различий не найдено", lang=lang, scope="syllabus"))
    return rows
