# -*- coding: utf-8 -*-
"""The external Excel forecast is available without adding forecast rows to the DB."""


def test_forecast_returns_national_and_region_scenarios(client):
    response = client.get("/api/forecast/5414-9?region=Atyrau")

    assert response.status_code == 200
    data = response.json()
    assert data["profession"] == "Охранники"
    assert data["years"] == "2026-2035"
    assert data["demand"] == {
        "base": 129797,
        "optimistic": 157886,
        "pessimistic": 98047,
    }
    assert data["top100_rank"] == 1
    assert data["regional_demand"] == {
        "base": 9338,
        "optimistic": 12453,
        "pessimistic": 5887,
    }
    assert data["description"]
    assert data["requirements"]


def test_forecast_accepts_prefixed_code_and_rejects_unknown(client):
    assert client.get("/api/forecast/nkz_5414-9?region=Атырау").status_code == 200
    unsupported = client.get("/api/forecast/industrial_automation")
    assert unsupported.status_code == 422
    assert "NKZ-2017 occupation code" in unsupported.json()["detail"]
    assert client.get("/api/forecast/9999-9").status_code == 404