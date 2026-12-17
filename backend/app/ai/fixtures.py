"""Loading sample data. Sample rows are always flagged so the UI can label them."""
from __future__ import annotations

import json
from pathlib import Path

from app.ai.schemas import Vacancy

DEMO_DIR = Path(__file__).resolve().parents[3] / "data" / "demo"


def load_sample_vacancies(path: Path | None = None) -> list[Vacancy]:
    source = path or DEMO_DIR / "vacancies.sample.json"
    payload = json.loads(source.read_text(encoding="utf-8"))
    return [Vacancy.model_validate(row) for row in payload["vacancies"]]
