# -*- coding: utf-8 -*-
"""Applying approved changes and keeping version history.

Nothing is written to the syllabus until the methodist approves: `apply_accepted`
is only reachable from the explicit approval endpoint.
"""
from __future__ import annotations

import datetime as dt

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import (
    ChangeProposal,
    LearningOutcome,
    Module,
    SkillGap,
    Syllabus,
    SyllabusVersion,
    Topic,
)
from .diff import snapshot, snapshot_diff
from .scoring import match_score


def next_number(db: Session, syllabus_id: int) -> int:
    last = db.scalar(
        select(SyllabusVersion.number)
        .where(SyllabusVersion.syllabus_id == syllabus_id)
        .order_by(SyllabusVersion.number.desc())
        .limit(1)
    )
    return (last or 0) + 1


def ensure_initial_version(db: Session, syllabus: Syllabus, *, author: str = "system") -> SyllabusVersion:
    existing = db.scalar(
        select(SyllabusVersion).where(SyllabusVersion.syllabus_id == syllabus.id)
    )
    if existing:
        return existing
    v = SyllabusVersion(
        syllabus_id=syllabus.id, number=1, author=author,
        summary="Исходная версия учебной программы",
        reason="Загрузка исходного документа",
        snapshot=snapshot(syllabus), changes=[],
        match_score=match_score(db, syllabus).score,
    )
    db.add(v)
    db.commit()
    return v


def _version_content(snap: dict) -> dict:
    """Return syllabus content without database IDs or derived values."""
    return {
        "title": snap.get("title"),
        "language": snap.get("language"),
        "modules": [
            {
                "code": module.get("code"),
                "title": module.get("title"),
                "theory_hours": module.get("theory_hours"),
                "practice_hours": module.get("practice_hours"),
                "locked": module.get("locked"),
                "topics": [
                    {
                        "title": topic.get("title"),
                        "hours": topic.get("hours"),
                        "locked": topic.get("locked"),
                        "skill_key": topic.get("skill_key"),
                    }
                    for topic in module.get("topics", [])
                ],
                "outcomes": [
                    {
                        "text": outcome.get("text"),
                        "level": outcome.get("level"),
                        "locked": outcome.get("locked"),
                    }
                    for outcome in module.get("outcomes", [])
                ],
            }
            for module in snap.get("modules", [])
        ],
    }


def record_confirmed_version(
    db: Session,
    syllabus: Syllabus,
    *,
    author: str = "methodist",
) -> SyllabusVersion:
    """Record a meaningful confirmed syllabus edit without ID-only revisions."""
    ensure_initial_version(db, syllabus, author=author)
    latest = db.query(SyllabusVersion).filter(
        SyllabusVersion.syllabus_id == syllabus.id
    ).order_by(SyllabusVersion.number.desc()).first()
    if latest is None:
        raise RuntimeError("initial syllabus version was not created")

    current_snapshot = snapshot(syllabus)
    if _version_content(latest.snapshot or {}) == _version_content(current_snapshot):
        return latest

    diff = snapshot_diff(latest.snapshot or {}, current_snapshot)
    changes = [
        {"title": row["text"], "kind": row["kind"]}
        for row in diff
        if row["kind"] != "unchanged"
    ]
    if not changes:
        changes = [{"title": "Изменены данные учебной программы", "kind": "changed"}]

    version = SyllabusVersion(
        syllabus_id=syllabus.id,
        number=next_number(db, syllabus.id),
        author=author,
        summary="; ".join(change["title"] for change in changes)[:2000],
        reason="Изменения подтверждены методистом",
        snapshot=current_snapshot,
        changes=changes,
        match_score=match_score(db, syllabus).score,
    )
    db.add(version)
    db.commit()
    return version


def _apply_one(db: Session, syllabus: Syllabus, p: ChangeProposal) -> dict:
    """Write a single accepted proposal into the syllabus."""
    payload = p.payload or {}
    module = db.get(Module, p.module_id) if p.module_id else None
    applied: dict = {"proposal_id": p.id, "kind": p.kind, "title": p.title}

    if p.kind in ("add_topic", "add_module"):
        if module is None:
            module = Module(
                syllabus_id=syllabus.id,
                code=payload.get("module_code") or f"M{len(syllabus.modules) + 1}",
                title=payload.get("module_title") or payload.get("topic_title", "Новый модуль"),
                position=len(syllabus.modules),
            )
            db.add(module)
            db.flush()
            applied["created_module"] = module.id
        topic = Topic(
            module_id=module.id,
            title=payload.get("topic_title", ""),
            hours=int(payload.get("hours", 0) or 0),
            position=len(module.topics),
            skill_key=payload.get("skill_key"),
        )
        db.add(topic)
        module.theory_hours = (module.theory_hours or 0) + int(payload.get("theory_hours", 0) or 0)
        module.practice_hours = (module.practice_hours or 0) + int(payload.get("practice_hours", 0) or 0)
        if payload.get("learning_outcome"):
            db.add(LearningOutcome(
                module_id=module.id, text=payload["learning_outcome"],
                level=p.level, position=len(module.outcomes),
            ))
        # hour reductions the methodist explicitly approved
        for red in payload.get("approved_reductions", []):
            t = db.get(Topic, red.get("topic_id"))
            if t and not t.locked:
                t.hours = max(0, (t.hours or 0) - int(red.get("hours", 0) or 0))
                module_of = db.get(Module, t.module_id)
                if module_of:
                    module_of.practice_hours = max(
                        0, (module_of.practice_hours or 0) - int(red.get("hours", 0) or 0)
                    )
        applied["topic_id"] = topic.id
        applied["module_id"] = module.id

    elif p.kind == "edit_topic" and p.topic_id:
        t = db.get(Topic, p.topic_id)
        if t and not t.locked:
            applied["old_title"] = t.title
            t.title = payload.get("topic_title", t.title)
            t.hours = int(payload.get("hours", t.hours) or 0)

    elif p.kind == "remove_topic" and p.topic_id:
        t = db.get(Topic, p.topic_id)
        if t and not t.locked:
            applied["removed_title"] = t.title
            db.delete(t)

    elif p.kind == "change_hours" and module:
        module.theory_hours = int(payload.get("theory_hours", module.theory_hours) or 0)
        module.practice_hours = int(payload.get("practice_hours", module.practice_hours) or 0)

    elif p.kind == "add_outcome" and module:
        db.add(LearningOutcome(
            module_id=module.id, text=payload.get("learning_outcome", ""),
            level=p.level, position=len(module.outcomes),
        ))

    db.flush()
    return applied


def apply_accepted(
    db: Session,
    syllabus: Syllabus,
    *,
    author: str = "methodist",
    reason: str = "",
) -> SyllabusVersion:
    """Apply every accepted-but-unapplied proposal and store a new version."""
    ensure_initial_version(db, syllabus, author="system")
    pending = db.query(ChangeProposal).filter(
        ChangeProposal.syllabus_id == syllabus.id,
        ChangeProposal.status == "accepted",
        ChangeProposal.applied_version_id.is_(None),
    ).all()
    if not pending:
        raise ValueError("no accepted changes to apply")

    changes = []
    for p in pending:
        entry = _apply_one(db, syllabus, p)
        # the syllabus now teaches this skill, so the gap is closed
        gap = db.get(SkillGap, p.gap_id) if p.gap_id else None
        if gap is not None and gap.status == "to_add":
            gap.status = "covered"
            gap.status_reason = (
                f"Покрыто утверждённым изменением: {p.title}"
            )
            entry["gap_closed"] = gap.id
        entry["rationale"] = p.rationale
        entry["level"] = p.level
        entry["edited_by_methodist"] = p.edited
        entry["evidence_summary"] = {
            "unique_employers": (p.evidence or {}).get("unique_employers"),
            "confidence": (p.evidence or {}).get("confidence", {}).get("total"),
            "quotes": len((p.evidence or {}).get("quotes", [])),
        }
        changes.append(entry)

    db.flush()
    db.refresh(syllabus)
    version = SyllabusVersion(
        syllabus_id=syllabus.id,
        number=next_number(db, syllabus.id),
        author=author,
        summary="; ".join(c["title"] for c in changes)[:2000],
        reason=reason or "Утверждено методистом на основе спроса работодателей",
        snapshot=snapshot(syllabus),
        changes=changes,
        match_score=match_score(db, syllabus).score,
    )
    db.add(version)
    db.flush()
    for p in pending:
        p.applied_version_id = version.id
        p.decided_by = author
        p.decided_at = dt.datetime.now(dt.timezone.utc)
    db.commit()
    return version


def restore(db: Session, syllabus: Syllabus, version: SyllabusVersion, *,
            author: str = "methodist") -> SyllabusVersion:
    """Restore an older version by rebuilding modules from its snapshot."""
    snap = version.snapshot or {}
    for m in list(syllabus.modules):
        db.delete(m)
    db.flush()
    syllabus.title = snap.get("title", syllabus.title)
    for mi, m in enumerate(snap.get("modules", [])):
        module = Module(
            syllabus_id=syllabus.id, code=m.get("code"), title=m["title"],
            position=mi, theory_hours=m.get("theory_hours", 0),
            practice_hours=m.get("practice_hours", 0), locked=m.get("locked", False),
        )
        db.add(module)
        db.flush()
        for ti, t in enumerate(m.get("topics", [])):
            db.add(Topic(module_id=module.id, title=t["title"], hours=t.get("hours", 0),
                         position=ti, locked=t.get("locked", False),
                         skill_key=t.get("skill_key")))
        for oi, o in enumerate(m.get("outcomes", [])):
            db.add(LearningOutcome(module_id=module.id, text=o["text"],
                                   level=o.get("level"), position=oi,
                                   locked=o.get("locked", False)))
    db.flush()
    db.refresh(syllabus)
    new_version = SyllabusVersion(
        syllabus_id=syllabus.id, number=next_number(db, syllabus.id), author=author,
        summary=f"Восстановлена версия {version.number}",
        reason=f"Откат к версии {version.number} от "
               f"{version.created_at:%Y-%m-%d %H:%M}",
        snapshot=snapshot(syllabus),
        changes=[{"kind": "restore", "title": f"Восстановлена версия {version.number}",
                  "restored_version_id": version.id}],
        match_score=match_score(db, syllabus).score,
    )
    db.add(new_version)
    db.commit()
    return new_version
