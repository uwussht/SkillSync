# SkillSync frontend

React + TypeScript + Vite. Two parts behind one hash router:

| Route | What it is |
| --- | --- |
| `#` (and `#home`, `#about`, `#how`, `#colleges`, `#companies`) | the public landing page, `src/landing/` |
| `#/dashboard`, `#/syllabus`, `#/vacancies`, `#/gaps`, `#/review`, `#/teachers`, `#/versions` | the methodist's workspace, `src/screens/` |

The language (kk / ru / en) and the text size are chosen once and apply to
both, so whatever a visitor picks on the landing page follows them into the
workspace.

## Run

```bash
npm install
```

```bash
npm run dev
```

The dev server proxies `/api` to `http://localhost:8000`, so start the backend
too. The landing page works without it: the figures under "Platform impact"
fall back to the demo numbers and the badge says they are samples. They turn
into live figures from this installation once a syllabus has been analysed.

## The landing page

- Texts: `src/landing/dict/{en,ru,kk}.json`. They live in the frontend, not in
  the backend i18n files, because the front door has to render before (and
  without) any API call.
- Palette: the brand green (`pine`, `sage`, `mist`) in `tailwind.config.js`.
  The workspace screens still use the blue `brand` tokens - the two have not
  been unified yet.
- Icons are inline SVG in `src/landing/icons.tsx`, so the build needs no icon
  package and works offline.
