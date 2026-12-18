# -*- coding: utf-8 -*-
"""Occupation-aware vacancy listing, analysis, and export."""
import json


def test_occupation_import_filter_analysis_and_csv_export(client):
    payload = [{
        "id": "occupation-1",
        "title": "Инженер автоматизации",
        "employer": "ТОО «Проверка профессии»",
        "region": "Атырау",
        "occupation_code": "nkz_5414-9",
        "occupation_name": "Охранники",
        "description": "Вакансия для проверки привязки профессии.",
    }, {
        "id": "occupation-name-only",
        "title": "Техник по обслуживанию",
        "employer": "ТОО «Проверка названия»",
        "occupation_name": "Техник",
        "description": "Вакансия с названием профессии без кода.",
    }]
    imported = client.post(
        "/api/vacancies/import",
        json={"format": "json", "content": json.dumps(payload, ensure_ascii=False)},
    )
    assert imported.status_code == 200
    assert imported.json()["imported"] == 2

    listing = client.get("/api/vacancies?occupation_code=5414-9").json()
    assert listing["summary"]["total"] == 1
    assert listing["occupations"] == [
        {"code": "5414-9", "name": "Охранники"},
        {"code": "name:Техник", "name": "Техник"},
    ]
    assert listing["items"][0]["occupation_code"] == "5414-9"
    by_name = client.get("/api/vacancies?occupation_code=name%3A%D0%A2%D0%B5%D1%85%D0%BD%D0%B8%D0%BA").json()
    assert by_name["summary"]["total"] == 1
    assert by_name["occupations"] == [{"code": "5414-9", "name": "Охранники"}, {"code": "name:Техник", "name": "Техник"}]

    analyzed = client.post("/api/vacancies/analyze?occupation_code=5414-9", json={})
    assert analyzed.status_code == 200
    assert analyzed.json()["summary"]["read"] == 1

    exported = client.get("/api/vacancies/export.csv?occupation_code=5414-9")
    assert exported.status_code == 200
    assert "occupation-1" in exported.text
    assert "occupation-name-only" not in exported.text
    assert "Охранники" in exported.text
    assert "Инженер автоматизации" in exported.text