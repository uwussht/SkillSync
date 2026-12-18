import json, re, openpyxl
SRC = "data/courses/courses_all_professions_2026_v3.xlsx"
wb = openpyxl.load_workbook(SRC, read_only=True)
ws = [w for w in wb.worksheets if w.title.startswith("Все курсы")][0]
rows = list(ws.iter_rows(values_only=True))
hdr = rows[0]
out = []
for i, r in enumerate(rows[1:], 1):
    if not r or not r[1]:
        continue
    skills = [s.strip() for s in re.split(r"[,;]", str(r[3] or "")) if s.strip()]
    out.append({
        "id": f"x{i:03d}",
        "track": r[0],
        "title": r[1],
        "provider": r[2],
        "skills": skills,
        "level": r[4],
        "duration": r[5],
        "url": r[6],
    })
tracks = {}
for c in out:
    tracks[c["track"]] = tracks.get(c["track"], 0) + 1
doc = {
    "source_file": "courses_all_professions_2026_v3.xlsx",
    "source_sheet": ws.title,
    "count": len(out),
    "tracks": tracks,
    "courses": out,
}
with open("data/courses/courses_all_professions_2026_v3.json", "w", encoding="utf-8") as f:
    json.dump(doc, f, ensure_ascii=False, indent=2)
print(len(out), len(tracks))
