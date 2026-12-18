# -*- coding: utf-8 -*-
"""End-to-end flow through the HTTP API, the way the demo runs."""
import io
import json

from docx import Document


def _approve_plc_change(client, *, topic_title="Диагностика ПЛК (практикум)"):
    """Run the analysis, accept the PLC-diagnostics change and approve it."""
    syllabus_id = client.get("/api/dashboard").json()["syllabus"]["id"]
    client.post(f"/api/syllabi/{syllabus_id}/analyze")
    changes = client.get(f"/api/syllabi/{syllabus_id}/changes").json()
    proposal = next(c for c in changes["items"]
                    if c["payload"].get("skill_key") == "plc_diagnostics")
    client.patch(f"/api/syllabi/{syllabus_id}/changes/{proposal['id']}",
                 json={"topic_title": topic_title})
    client.post(f"/api/syllabi/{syllabus_id}/changes/{proposal['id']}/decision",
                json={"status": "accepted"})
    r = client.post(f"/api/syllabi/{syllabus_id}/approve",
                    json={"author": "Методист Иванова", "reason": "Спрос работодателей"})
    assert r.status_code == 200, r.text
    return syllabus_id


def test_status_and_i18n(client):
    r = client.get("/api/status")
    assert r.status_code == 200
    body = r.json()
    assert body["ai"]["demo_mode"] is True
    assert "lesson_plan__plc_diagnostics" in body["ai"]["cached_tasks"]

    keys = None
    for lang in ("kk", "ru", "en"):
        r = client.get(f"/api/i18n/{lang}")
        assert r.status_code == 200
        flat = sorted(f"{a}.{b}" for a, sub in r.json().items() for b in sub)
        keys = keys or flat
        assert flat == keys, f"{lang} is missing keys"
    assert client.get("/api/i18n/de").status_code == 404


def test_region_and_specialty_are_data(client):
    regions = client.get("/api/regions").json()
    specialties = client.get("/api/specialties").json()
    assert {r["code"] for r in regions} >= {"atyrau", "astana"}
    assert {s["code"] for s in specialties} >= {"industrial_automation"}
    # more than one of each, so nothing is wired to Atyrau in code
    assert len(regions) > 1 and len(specialties) > 1


def test_dashboard_reports_sample_data(client):
    d = client.get("/api/dashboard").json()
    assert d["syllabus"]["is_sample"] is True
    assert d["vacancies"]["total"] == 25
    assert d["vacancies"]["duplicates"] == 3
    assert d["vacancies"]["irrelevant"] == 4
    assert d["vacancies"]["counted"] == 18
    assert d["mentor_reviews"] == 5
    assert d["teachers"] == 8
    assert d["employer_tests"][0]["readiness"]["total"] == 115.0
    assert d["vacancies"]["inclusivity_flags"] >= 1


def test_full_review_and_approval_flow(client):
    syllabus_id = client.get("/api/dashboard").json()["syllabus"]["id"]

    assert client.post(f"/api/syllabi/{syllabus_id}/analyze").status_code == 200

    gaps = client.get(f"/api/syllabi/{syllabus_id}/gaps").json()
    plc = next(g for g in gaps["items"] if g["skill"]["key"] == "plc_diagnostics")
    assert plc["status"] == "to_add"
    assert plc["confidence"]["label"] == "high"
    assert plc["confidence"]["unique_employers"] >= 5

    why = client.get(f"/api/syllabi/{syllabus_id}/gaps/{plc['id']}/why").json()
    assert why["quotes"] and all(q["quote"] for q in why["quotes"])
    assert why["mentor_quotes"]
    assert why["test_quotes"]
    assert why["missing_outcome"] is not None
    assert why["changes"]

    changes = client.get(f"/api/syllabi/{syllabus_id}/changes").json()
    before_score = changes["match_score"]["score"]
    proposal = next(c for c in changes["items"]
                    if c["payload"].get("skill_key") == "plc_diagnostics")
    kinds = {row["kind"] for row in proposal["diff"]}
    assert "added" in kinds
    assert all(row["label"] for row in proposal["diff"])        # never colour alone

    # Edit, then accept
    r = client.patch(f"/api/syllabi/{syllabus_id}/changes/{proposal['id']}",
                     json={"topic_title": "Диагностика ПЛК (практикум)",
                           "theory_hours": 8, "practice_hours": 18})
    assert r.status_code == 200
    edited = r.json()
    assert edited["edited"] is True
    assert edited["payload"]["hours"] == 26
    assert edited["original_payload"]["topic_title"] != edited["payload"]["topic_title"]

    r = client.post(f"/api/syllabi/{syllabus_id}/changes/{proposal['id']}/decision",
                    json={"status": "accepted"})
    assert r.status_code == 200
    scores = r.json()
    assert scores["match_score"]["score"] == before_score          # not applied yet
    assert scores["projected_match_score"]["score"] > before_score

    # Approval is a separate, explicit step
    r = client.post(f"/api/syllabi/{syllabus_id}/approve",
                    json={"author": "Методист Иванова", "reason": "Спрос работодателей"})
    assert r.status_code == 200
    version = r.json()["version"]
    assert version["number"] >= 2
    assert version["author"] == "Методист Иванова"
    assert any("Диагностика ПЛК" in c["title"] for c in version["changes"])
    assert r.json()["match_score"]["score"] > before_score         # now it counts

    syllabus = client.get(f"/api/syllabi/{syllabus_id}").json()
    titles = [t["title"] for m in syllabus["modules"] for t in m["topics"]]
    assert "Диагностика ПЛК (практикум)" in titles

    # Approving again with nothing accepted is refused, not silently repeated
    assert client.post(f"/api/syllabi/{syllabus_id}/approve", json={}).status_code == 409


def test_versions_compare_and_restore(client):
    syllabus_id = _approve_plc_change(client)
    versions = client.get(f"/api/syllabi/{syllabus_id}/versions").json()
    assert len(versions) >= 2
    newest, oldest = versions[0], versions[-1]

    cmp = client.get(
        f"/api/syllabi/{syllabus_id}/versions/compare/{oldest['id']}/{newest['id']}"
    ).json()
    assert cmp["diff"]
    assert any(row["kind"] == "added" for row in cmp["diff"])
    assert all(row["label"] for row in cmp["diff"])

    r = client.post(f"/api/syllabi/{syllabus_id}/versions/{oldest['id']}/restore",
                    json={"author": "Методист Иванова"})
    assert r.status_code == 200
    restored = r.json()
    assert "Восстановлена" in restored["summary"]

    syllabus = client.get(f"/api/syllabi/{syllabus_id}").json()
    titles = [t["title"] for m in syllabus["modules"] for t in m["topics"]]
    assert "Диагностика ПЛК (практикум)" not in titles      # rolled back


def test_confirmed_syllabus_edits_create_backend_versions(client):
    syllabus_id = client.get("/api/dashboard").json()["syllabus"]["id"]
    initial = client.get(f"/api/syllabi/{syllabus_id}").json()
    first_versions = client.get(f"/api/syllabi/{syllabus_id}/versions").json()
    assert len(first_versions) == 1

    module = initial["modules"][0]
    changed_title = f'{module["topics"][0]["title"]} (обновлено)'
    module["topics"][0]["title"] = changed_title
    confirmed = client.post(
        f"/api/syllabi/{syllabus_id}/confirm",
        json={
            "title": initial["title"],
            "language": initial["language"],
            "modules": initial["modules"],
        },
    )
    assert confirmed.status_code == 200, confirmed.text

    versions = client.get(f"/api/syllabi/{syllabus_id}/versions").json()
    assert len(versions) == 2
    assert versions[0]["number"] == 2
    assert any(changed_title in change["title"] for change in versions[0]["changes"])

    unchanged = client.get(f"/api/syllabi/{syllabus_id}").json()
    confirmed = client.post(
        f"/api/syllabi/{syllabus_id}/confirm",
        json={
            "title": unchanged["title"],
            "language": unchanged["language"],
            "modules": unchanged["modules"],
        },
    )
    assert confirmed.status_code == 200, confirmed.text
    assert len(client.get(f"/api/syllabi/{syllabus_id}/versions").json()) == 2


def test_exports_download(client):
    syllabus_id = _approve_plc_change(client)
    r = client.get(f"/api/syllabi/{syllabus_id}/export/docx")
    assert r.status_code == 200
    assert r.content[:2] == b"PK"                          # a real .docx
    doc = Document(io.BytesIO(r.content))
    assert any(p.text for p in doc.paragraphs)

    r = client.get(f"/api/syllabi/{syllabus_id}/export/justification.docx"
                   "?status=all")
    assert r.status_code == 200
    assert r.content[:2] == b"PK"

    r = client.get(f"/api/syllabi/{syllabus_id}/export/pdf")
    assert r.status_code in (200, 503)
    if r.status_code == 200:
        assert r.content[:5] == b"%PDF-"


def test_import_real_vacancies_replaces_samples(client):
    payload = [
        {
            "id": "real-1", "title": "Инженер АСУ ТП",
            "company": "ТОО «Реальный Работодатель»", "city": "Atyrau",
            "date": "2026-11-20", "experience": "от 2 лет",
            "skills": "диагностика ПЛК; SCADA",
            "url": "https://example.kz/real-1",
            "description": ("Требуется диагностика ПЛК на производстве.\n"
                            "Опыт работы со SCADA обязателен."),
        }
    ]
    r = client.post("/api/vacancies/import",
                    json={"format": "json", "content": json.dumps(payload),
                          "replace_samples": True, "region_name": "Atyrau"})
    assert r.status_code == 200
    result = r.json()
    assert result["imported"] == 1
    assert result["counted"] == 1

    listing = client.get("/api/vacancies").json()
    assert listing["summary"]["samples"] == 0          # samples were replaced
    v = listing["items"][0]
    assert v["employer"] == "ТОО «Реальный Работодатель»"
    assert any(s["quote_verified"] and "диагностика ПЛК" in s["quote"]
               for s in v["skills"])

    # restore the sample dataset for the other tests
    client.post("/api/demo/seed")


def test_csv_and_text_import(client):
    csv_payload = (
        "id,title,company,city,date,skills,description\n"
        "csv-1,Инженер КИПиА,ТОО «CSV Компани»,Atyrau,2026-12-01,"
        "\"диагностика ПЛК;SCADA\",Нужна диагностика ПЛК и настройка SCADA\n"
    )
    r = client.post("/api/vacancies/import",
                    json={"format": "csv", "content": csv_payload})
    assert r.status_code == 200 and r.json()["imported"] == 1

    text_payload = (
        "Должность: Инженер по автоматизации\n"
        "Компания: ТОО «Текст Импорт»\n"
        "Город: Atyrau\n"
        "Дата: 2026-12-05\n"
        "Требуется диагностика ПЛК и обслуживание промышленных сетей.\n"
    )
    r = client.post("/api/vacancies/import",
                    json={"format": "text", "content": text_payload})
    assert r.status_code == 200 and r.json()["imported"] == 1

    assert client.post("/api/vacancies/import",
                       json={"format": "json", "content": "{{{"}).status_code == 400


def test_employer_test_requires_permission(client):
    body = {
        "company": "ТОО «Без Разрешения»",
        "content": "1. Опишите порядок LOTO. (5 баллов)",
        "permission_confirmed": False,
    }
    r = client.post("/api/employer-tests/upload", json=body)
    assert r.status_code == 400
    assert "permission" in r.json()["detail"].lower()

    body["permission_confirmed"] = True
    body["permission_note"] = "Письмо-разрешение от 2026-12-01"
    r = client.post("/api/employer-tests/upload", json=body)
    assert r.status_code == 200
    assert r.json()["permission_confirmed"] is True
    assert len(r.json()["tasks"]) == 1


def test_employer_test_tab_flow(client):
    syllabus_id = client.get("/api/dashboard").json()["syllabus"]["id"]
    tests = client.get("/api/employer-tests").json()
    test = next(t for t in tests if t["is_sample"])

    r = client.post(f"/api/employer-tests/{test['id']}/analyze"
                    f"?syllabus_id={syllabus_id}")
    assert r.status_code == 200
    assert r.json()["readiness"]["total"] == 115.0

    readiness = client.get(f"/api/employer-tests/{test['id']}/readiness"
                           f"?syllabus_id={syllabus_id}").json()
    assert readiness["disclaimer_key"] == "tests.readiness_disclaimer"
    assert 0 <= readiness["before"]["score"] <= 100

    task = next(t for t in test["tasks"] if t["status"] == "not_covered")
    r = client.post(f"/api/employer-tests/{test['id']}/tasks/{task['id']}/status",
                    json={"status": "partly", "explanation": "Частично на практике"})
    assert r.status_code == 200
    assert r.json()["task"]["status_overridden"] is True

    r = client.post(f"/api/employer-tests/{test['id']}/practice-test")
    assert r.status_code == 200
    practice = r.json()
    assert practice["tasks"]
    company_tasks = {t["text"].lower() for t in test["tasks"]}
    for t in practice["tasks"]:
        assert t["text"].lower() not in company_tasks        # never copied

    r = client.post("/api/employer-tests/practice-results",
                    json={"practice_test_id": practice["id"],
                          "results": [{"skill": "plc_diagnostics",
                                       "average_score": 54.5, "students_count": 18}]})
    assert r.status_code == 200 and r.json()["anonymous"] is True
    results = client.get("/api/employer-tests/practice-results/all").json()
    assert results["items"][0]["average_score"] == 54.5


def test_teacher_crud_and_recommendations(client):
    syllabus_id = client.get("/api/dashboard").json()["syllabus"]["id"]
    syllabus = client.get(f"/api/syllabi/{syllabus_id}").json()
    module = next(m for m in syllabus["modules"] if m["code"] == "M3")

    rec = client.get(f"/api/teachers/recommend/{module['id']}?language=kk").json()
    assert len(rec["recommendations"]) == 3
    assert rec["decision_by"] == "methodist"
    for item in rec["recommendations"]:
        assert item["reasons"]
        assert set(item) & {"free_hours", "matched_skills", "warnings"}
    scores = [i["score"] for i in rec["recommendations"]]
    assert scores == sorted(scores, reverse=True)

    created = client.post("/api/teachers", json={
        "name": "Тестов Тест", "skills": ["plc_diagnostics"],
        "skill_level": "Senior", "languages": ["ru"], "max_hours": 100,
        "assigned_hours": 90,
    }).json()
    assert created["free_hours"] == 10

    r = client.post(f"/api/teachers/assign/{module['id']}",
                    json={"teacher_id": created["id"], "hours": 40})
    assert r.status_code == 200
    assert r.json()["overload"] is True
    assert "Превышение" in r.json()["warning"]

    assert client.delete(f"/api/teachers/assign/{module['id']}/{created['id']}"
                         ).status_code == 200
    assert client.delete(f"/api/teachers/{created['id']}").status_code == 200


def test_teacher_training_needed_when_nobody_fits(client, db):
    from app.models import Module, Syllabus

    syllabus = db.query(Syllabus).first()
    module = Module(syllabus_id=syllabus.id, title="Модуль X. Квантовая метрология",
                    position=99, theory_hours=10, practice_hours=10)
    db.add(module)
    db.commit()
    rec = client.get(f"/api/teachers/recommend/{module.id}").json()
    assert rec["teacher_training_needed"] is True
    assert rec["note"]
    db.delete(module)
    db.commit()


def test_gap_exclusion_requires_a_reason(client):
    syllabus_id = client.get("/api/dashboard").json()["syllabus"]["id"]
    client.post(f"/api/syllabi/{syllabus_id}/analyze")
    gaps = client.get(f"/api/syllabi/{syllabus_id}/gaps").json()["items"]
    gap = gaps[0]
    r = client.post(f"/api/syllabi/{syllabus_id}/gaps/{gap['id']}/status",
                    json={"status": "not_for_specialty", "reason": ""})
    assert r.status_code == 400

    r = client.post(f"/api/syllabi/{syllabus_id}/gaps/{gap['id']}/status",
                    json={"status": "not_for_specialty",
                          "reason": "Изучается в другой специальности"})
    assert r.status_code == 200
    assert r.json()["status_reason"] == "Изучается в другой специальности"
    assert r.json()["status_overridden"] is True
    client.post(f"/api/syllabi/{syllabus_id}/gaps/{gap['id']}/status",
                json={"status": "to_add", "reason": "Возвращено"})


def test_vacancy_relevance_override(client):
    listing = client.get("/api/vacancies").json()
    irrelevant = next(v for v in listing["items"] if not v["relevant"])
    r = client.post(f"/api/vacancies/{irrelevant['id']}/relevance",
                    json={"relevant": True, "reason": "Методист счёл профильной"})
    assert r.status_code == 200
    assert r.json()["relevance_override"] is True
    client.post(f"/api/vacancies/{irrelevant['id']}/relevance",
                json={"relevant": False, "reason": "Возвращено"})


def test_mentor_review_crud(client):
    body = {
        "mentor_name": "Тестовый Наставник",
        "employer": "ТОО «Тест»",
        "text": "Студентам не хватает навыка SCADA на практике.",
        "language": "ru",
        "skills": ["SCADA"],
    }
    r = client.post("/api/mentor-reviews", json=body)
    assert r.status_code == 200
    review = r.json()
    assert review["skills"][0]["quote_verified"] is True
    assert client.delete(f"/api/mentor-reviews/{review['id']}").status_code == 200


def test_syllabus_upload_requires_confirmation_before_analysis(client):
    doc = Document()
    doc.add_paragraph("Рабочая программа: Тестовая специальность")
    doc.add_paragraph("Модуль 1. Основы — теория 10, практика 20")
    doc.add_paragraph("Тема: Введение в специальность — 10 ч")
    doc.add_paragraph("Результат обучения: Описывает устройство систем управления.")
    buf = io.BytesIO()
    doc.save(buf)
    buf.seek(0)

    r = client.post("/api/syllabi/upload",
                    files={"file": ("plan.docx", buf.getvalue(),
                                    "application/vnd.openxmlformats-officedocument."
                                    "wordprocessingml.document")},
                    data={"language": "ru"})
    assert r.status_code == 200
    body = r.json()
    assert body["needs_confirmation"] is True
    new_id = body["syllabus"]["id"]
    assert body["syllabus"]["modules"][0]["topics"][0]["hours"] == 10

    # analysis is blocked until the methodist confirms the extraction
    assert client.post(f"/api/syllabi/{new_id}/analyze").status_code == 409

    preview = client.get(f"/api/syllabi/{new_id}/preview").json()
    assert "Модуль 1" in preview["text"]

    modules = body["syllabus"]["modules"]
    modules[0]["title"] = "Модуль 1. Основы специальности (исправлено)"
    modules[0]["topics"][0]["hours"] = 12
    r = client.post(f"/api/syllabi/{new_id}/confirm",
                    json={"modules": modules, "language": "ru"})
    assert r.status_code == 200
    confirmed = r.json()
    assert confirmed["extraction_confirmed"] is True
    assert confirmed["modules"][0]["title"].endswith("(исправлено)")
    assert confirmed["modules"][0]["topics"][0]["hours"] == 12
    assert client.post(f"/api/syllabi/{new_id}/analyze").status_code == 200


def test_scanned_pdf_is_rejected_with_a_clear_message(client):
    from pypdf import PdfWriter
    writer = PdfWriter()
    writer.add_blank_page(width=200, height=200)
    buf = io.BytesIO()
    writer.write(buf)
    r = client.post("/api/syllabi/upload",
                    files={"file": ("scan.pdf", buf.getvalue(), "application/pdf")})
    assert r.status_code == 422
    assert "text layer" in r.json()["detail"]


def test_locking_a_topic_protects_it(client):
    syllabus_id = client.get("/api/dashboard").json()["syllabus"]["id"]
    syllabus = client.get(f"/api/syllabi/{syllabus_id}").json()
    topic = syllabus["modules"][0]["topics"][0]
    r = client.post(f"/api/syllabi/{syllabus_id}/topics/{topic['id']}/lock",
                    json={"locked": True})
    assert r.status_code == 200 and r.json()["locked"] is True
    client.post(f"/api/syllabi/{syllabus_id}/topics/{topic['id']}/lock",
                json={"locked": False})


def test_upload_without_a_region_falls_back_to_the_configured_defaults(client):
    """Region and specialty are data: the default is a name looked up in the DB."""
    from app.config import settings

    files = {"file": ("plan.txt", "Модуль 1. Основы\nТеория: 10 часов\n".encode(), "text/plain")}
    body = client.post("/api/syllabi/upload", files=files).json()["syllabus"]

    region = client.get("/api/regions").json()
    specialties = client.get("/api/specialties").json()
    expected_region = next(r for r in region if r["name_en"] == settings.default_region)
    expected_specialty = next(
        s for s in specialties if s["name_en"] == settings.default_specialty
    )
    assert body["region"]["id"] == expected_region["id"]
    assert body["specialty"]["id"] == expected_specialty["id"]


def test_upload_rejects_a_region_that_does_not_exist(client):
    files = {"file": ("plan.txt", "Модуль 1. Основы\n".encode(), "text/plain")}
    res = client.post("/api/syllabi/upload", files=files, data={"region_id": 9999})
    assert res.status_code == 400
    assert "region" in res.json()["detail"]


def test_confirm_drops_blank_topics_and_outcomes(client):
    """A row the methodist cleared must not reach the analysis as an empty one."""
    files = {"file": ("plan.txt", "Модуль 1. Основы\nТеория: 10 часов\n".encode(), "text/plain")}
    syl = client.post("/api/syllabi/upload", files=files).json()["syllabus"]

    payload = {
        "title": "План",
        "modules": [{
            "code": "M1", "title": "Модуль 1", "theory_hours": 10, "practice_hours": 6,
            "topics": [{"title": "Реальная тема", "hours": 8},
                       {"title": "   ", "hours": 4}],
            "outcomes": [{"text": "Студент читает схемы"}, {"text": ""}],
        }],
    }
    body = client.post(f"/api/syllabi/{syl['id']}/confirm", json=payload).json()
    module = body["modules"][0]
    assert [t["title"] for t in module["topics"]] == ["Реальная тема"]
    assert [o["text"] for o in module["outcomes"]] == ["Студент читает схемы"]


def test_the_dashboard_names_the_region_in_the_chosen_language(client):
    """Region and specialty are catalog rows, shown in the methodist's language."""
    ru = client.get("/api/dashboard?lang=ru").json()["syllabus"]
    en = client.get("/api/dashboard?lang=en").json()["syllabus"]
    assert ru["region"] == "Атырау"
    assert en["region"] == "Atyrau"
    assert ru["specialty"] != en["specialty"]


class TestTheWhyButtonAnswersInWords:
    """Step 5 of the flow: the methodist asks "Why?" and gets an argument.

    The endpoint used to return the evidence chain as data only - six quote rows and
    a confidence breakdown - which is homework, not an explanation. It now carries
    the same chain as sentences, built from the stored numbers, so the prose and the
    table cannot disagree.
    """

    def test_it_explains_a_gap_in_sentences(self, client, seeded):
        client.post("/api/syllabi/1/analyze")
        gaps = client.get("/api/syllabi/1/gaps").json()
        items = gaps if isinstance(gaps, list) else gaps["items"]
        gap_id = items[0]["id"]

        body = client.get(f"/api/syllabi/1/gaps/{gap_id}/why").json()
        explanation = body["explanation"]
        assert explanation["headline"]
        assert explanation["why"]
        assert explanation["what_changes"]
        assert explanation["what_does_not_change"]
        assert explanation["recheck_after"]
        # Built from templates, so it is there with no model and no network.
        assert explanation["wording_from"] == "template"

    def test_the_prose_quotes_the_same_employer_count_as_the_data(self, client, seeded):
        client.post("/api/syllabi/1/analyze")
        gaps = client.get("/api/syllabi/1/gaps").json()
        items = gaps if isinstance(gaps, list) else gaps["items"]

        for item in items[:5]:
            body = client.get(f"/api/syllabi/1/gaps/{item['id']}/why").json()
            counted = body["unique_employers"]
            demand = [p for p in body["explanation"]["why"] if p["code"] == "demand"][0]
            assert demand["fact"] == f"unique_employers={counted}"
            assert str(counted) in demand["text"]

    def test_it_answers_in_each_language(self, client, seeded):
        client.post("/api/syllabi/1/analyze")
        gaps = client.get("/api/syllabi/1/gaps").json()
        items = gaps if isinstance(gaps, list) else gaps["items"]
        gap_id = items[0]["id"]

        headlines = {}
        for lang in ("ru", "kk", "en"):
            body = client.get(f"/api/syllabi/1/gaps/{gap_id}/why?lang={lang}").json()
            headlines[lang] = body["explanation"]["headline"]
            assert headlines[lang]
        assert len(set(headlines.values())) == 3, headlines

    def test_it_never_promises_how_long_a_skill_will_last(self, client, seeded):
        from app.ai.pipelines.explain import promises_a_lifespan

        client.post("/api/syllabi/1/analyze")
        gaps = client.get("/api/syllabi/1/gaps").json()
        items = gaps if isinstance(gaps, list) else gaps["items"]

        for item in items:
            for lang in ("ru", "kk", "en"):
                body = client.get(
                    f"/api/syllabi/1/gaps/{item['id']}/why?lang={lang}").json()
                e = body["explanation"]
                blob = " ".join([e["headline"], e["paragraph"],
                                 *(p["text"] for p in e["why"])])
                assert not promises_a_lifespan(blob), (item["id"], lang, blob[:120])


def test_a_bare_hostname_in_cors_origins_is_read_as_https():
    """Render fills CORS_ORIGINS from another service, which gives no scheme."""
    from app.config import Settings

    s = Settings(cors_origins="skillsync-web.onrender.com, http://localhost:5173/")
    assert s.cors_origin_list == [
        "https://skillsync-web.onrender.com",
        "http://localhost:5173",
    ]


def test_an_empty_cors_setting_allows_no_origin():
    from app.config import Settings

    assert Settings(cors_origins="  ,  ").cors_origin_list == []


class TestExclusionaryWordingReachesAHuman:
    """The spec asks for requirements that may exclude people to be flagged for
    human review. The scanner is covered in the AI layer, but a flag nobody can
    see is not a flag: it has to survive the endpoint the screen reads.
    """

    def test_the_vacancies_endpoint_carries_the_flags(self, client):
        items = client.get("/api/vacancies").json()["items"]
        flagged = [v for v in items if v.get("inclusivity_flags")]
        assert flagged, "no vacancy reached the client with a flag on it"

        for vacancy in flagged:
            for flag in vacancy["inclusivity_flags"]:
                assert flag["category"], flag
                assert flag["fragment"], "a flag must quote what it objects to"
                assert flag["explanation"], "and say why, for the person reading"
                assert flag["needs_human_review"] is True

    def test_the_categories_are_the_ones_the_spec_names(self, client):
        items = client.get("/api/vacancies").json()["items"]
        found = {f["category"] for v in items for f in (v.get("inclusivity_flags") or [])}
        # Gender and age are the two the spec calls out by name.
        assert {"gender", "age"} <= found, found

    def test_a_flag_never_excludes_a_vacancy_by_itself(self, client):
        """Flagging is for review, not filtering - the demand count must not move.

        An advert with an age limit still describes real demand for the skills it
        lists. Dropping it would quietly rewrite the evidence the whole syllabus
        change rests on, and nobody would see it happen.
        """
        items = client.get("/api/vacancies").json()["items"]
        flagged = [v for v in items if v.get("inclusivity_flags")]
        assert flagged

        counted = [v for v in flagged if not v["excluded_from_counts"]]
        assert counted, "every flagged advert was dropped from the counts"

    def test_the_dashboard_shows_how_many_need_review(self, client):
        total = client.get("/api/dashboard").json()["vacancies"]["inclusivity_flags"]
        items = client.get("/api/vacancies").json()["items"]
        assert total == sum(len(v.get("inclusivity_flags") or []) for v in items)


def test_an_empty_extraction_warns_and_cannot_be_confirmed(client):
    """A document the parser cannot read must not become an empty programme.

    This used to pass silently: the upload looked normal, confirming it locked
    in a syllabus with no modules, and the analysis then reported 0 % match
    against the employer skills.
    """
    doc = Document()
    doc.add_paragraph("Какой-то текст без структуры.")
    doc.add_paragraph("Ещё одна строка.")
    buf = io.BytesIO()
    doc.save(buf)
    buf.seek(0)

    r = client.post("/api/syllabi/upload",
                    files={"file": ("plan.docx", buf.getvalue(),
                                    "application/vnd.openxmlformats-officedocument."
                                    "wordprocessingml.document")},
                    data={"language": "ru"})
    assert r.status_code == 200
    body = r.json()
    assert "no_modules_found" in body["warnings"]
    assert "ни одного раздела" in body["note"]

    new_id = body["syllabus"]["id"]
    refused = client.post(f"/api/syllabi/{new_id}/confirm", json={"modules": []})
    assert refused.status_code == 422
    assert "без разделов" in refused.json()["detail"]

    # and the analysis stays blocked, because nothing was confirmed
    assert client.post(f"/api/syllabi/{new_id}/analyze").status_code == 409


def test_a_tup_upload_keeps_the_hours_the_document_declares(client):
    doc = Document()
    doc.add_paragraph("ТИПОВАЯ УЧЕБНАЯ ПРОГРАММА")
    doc.add_paragraph("ИНФОРМАТИКА")
    doc.add_paragraph("Раздел 1. Аппаратное и программное обеспечение")
    doc.add_paragraph("1 Тема 1. Аппаратное обеспечение")
    doc.add_paragraph("Всего по дисциплине 90 60 30")
    buf = io.BytesIO()
    doc.save(buf)
    buf.seek(0)

    body = client.post("/api/syllabi/upload",
                       files={"file": ("tup.docx", buf.getvalue(),
                                       "application/vnd.openxmlformats-officedocument."
                                       "wordprocessingml.document")},
                       data={"language": "ru"}).json()
    syllabus = body["syllabus"]
    assert syllabus["title"] == "ИНФОРМАТИКА"
    assert syllabus["declared_total_hours"] == 90
    assert syllabus["modules"][0]["code"] == "M1"
    # the document spells out no per-section hours, so the sum is still 0 and the
    # mismatch is shown rather than filled in
    assert syllabus["hours_match_declared"] is False
    assert "module_hours_missing" in body["warnings"]
    assert "90" in body["note"]
