"""Turn the national profession-demand forecast workbook into the JSON the app reads.

Source: professions_forecast_2026_2035_with_descriptions.xlsx (Kazakhstan,
demand forecast 2026-2035, per profession, per region).

Run it from the repository root:
    python scripts/build_demand.py data/forecast/professions_forecast_2026_2035.xlsx

It writes frontend/src/portal/data/demand.json. Every string is copied from
the workbook unchanged, so quotes shown in the app can be checked against it.
"""

import json
import sys
from pathlib import Path

import openpyxl

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "frontend" / "src" / "portal" / "data" / "demand.json"


CYRILLIC_TO_LATIN = str.maketrans({
    "а": "a", "б": "b", "в": "v", "г": "g", "ғ": "g", "д": "d", "е": "e", "ё": "e",
    "ж": "zh", "з": "z", "и": "i", "й": "y", "к": "k", "қ": "q", "л": "l", "м": "m",
    "н": "n", "ң": "n", "о": "o", "ө": "o", "п": "p", "р": "r", "с": "s", "т": "t",
    "у": "u", "ұ": "u", "ү": "u", "ф": "f", "х": "h", "һ": "h", "ц": "ts", "ч": "ch",
    "ш": "sh", "щ": "sch", "ъ": "", "ы": "y", "і": "i", "ь": "", "э": "e", "ю": "yu",
    "я": "ya",
})


def latin(name: str) -> str:
    """A rough Latin spelling of a region name, so a session that stores the
    region in Latin ("Atyrau Region") can still be matched to its row here."""
    return name.lower().translate(CYRILLIC_TO_LATIN)


def text(value) -> str:
    return "" if value is None else str(value).strip()


def number(value) -> int | None:
    try:
        return int(str(value).strip())
    except (TypeError, ValueError):
        return None


def build(workbook_path: Path) -> dict:
    book = openpyxl.load_workbook(workbook_path, read_only=True, data_only=True)

    professions: dict[str, dict] = {}
    for row in list(book["Все профессии"].iter_rows(values_only=True))[1:]:
        code = text(row[0])
        if not code:
            continue
        professions[code] = {
            "name": text(row[1]),
            "group": text(row[2]),
            "what": text(row[12]),
            "needs": text(row[13]),
        }

    regions: dict[str, list[dict]] = {}
    for row in list(book["По регионам"].iter_rows(values_only=True))[1:]:
        region, code = text(row[0]), text(row[2])
        if not region or code not in professions:
            continue
        regions.setdefault(region, []).append({
            "code": code,
            "rank": number(row[1]),
            "base": number(row[4]),
            "best": number(row[5]),
            "worst": number(row[6]),
        })

    used = {entry["code"] for rows in regions.values() for entry in rows}
    return {
        "source": workbook_path.name,
        "years": "2026-2035",
        "professions": {code: professions[code] for code in sorted(used)},
        "regions": {region: regions[region] for region in sorted(regions)},
        "regionLatin": {region: latin(region) for region in sorted(regions)},
    }


def main() -> int:
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    data = build(Path(sys.argv[1]))
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    print(
        f"{OUT.relative_to(ROOT)}: "
        f"{len(data['professions'])} professions, {len(data['regions'])} regions, "
        f"{OUT.stat().st_size // 1024} KiB"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
