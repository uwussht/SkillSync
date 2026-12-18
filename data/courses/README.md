# Course catalog (external courses, 2026)

Canonical dataset of external online courses mapped to professional tracks.

Read by `backend/app/services/course_catalog.py`, which matches a skill against
it in code and serves `GET /api/courses`. It is what the app suggests when a
skill turns out to be the *changing* kind — tied to a product or a release — so
it goes to a short course rather than into the syllabus.

## Files

| File | What it is |
|---|---|
| `courses_all_professions_2026_v3.xlsx` | Source workbook as delivered (do not edit by hand; replace with a new version instead). |
| `courses_all_professions_2026_v3.json` | Flat machine-readable export of the `Все курсы (204)` sheet — **use this one in code/AI pipelines**. |

## Workbook structure

- `Сводка` — summary: track → number of courses.
- `Все курсы (204)` — all 204 courses in one table (the export is built from this sheet).
- One sheet per track (`Программирование и IT`, `Нефтегаз и добыча`, `Автоматизация и управление`,
  `Химическая промышленность`, `Охрана труда и стандарты`, `Управление и софт-скиллы`,
  `Сельское хозяйство и агро`, `Сервис и HoReCa`, `Логистика и транспорт`,
  `Медицина и образование`, `Строительство и рабочие`, `Финансы, бухучет и HR`).

Sheet columns: `Направление`, `Название программы`, `Платформа`, `Какие скилы`, `Левел`,
`Продолжительность`, `Ссылка на курс`.

## JSON schema

```jsonc
{
  "source_file": "courses_all_professions_2026_v3.xlsx",
  "source_sheet": "Все курсы (204)",
  "count": 204,
  "tracks": { "<track name>": <course count> },
  "courses": [
    {
      "id": "x001",            // stable row id within this export
      "track": "Программирование и IT",
      "title": "Python for Everybody Specialization",
      "provider": "Coursera (Univ. of Michigan)",
      "skills": ["Python", "структуры данных", "SQL"],   // split from "Какие скилы"
      "level": "Beginner",     // Beginner | Intermediate | Advanced
      "duration": "~2 мес. (10 ч/нед)",  // free text
      "url": "https://www.coursera.org/specializations/python"
    }
  ]
}
```

## Regenerating the JSON

After replacing the workbook, re-run:

```bash
python scripts/export_courses.py
```
