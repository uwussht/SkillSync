# SkillSync — designer brief

For the web designer. Read this with `docs/UI_SPEC.md` open: that file lists
what each page must contain field by field; this one gives the order people
move through, the component kit that holds it together, and the checklist of
what to hand over.

For where the AI appears — which stages, which pages, and the five components
it needs — read `docs/AI_IN_THE_UI.md`.

**Out of scope for this design: the Teachers page.** Teacher cards,
recommendations and module assignment are not being designed. Where the
overview currently shows a "teachers" tile, replace it — the fourth tile
should be *mentor reviews collected* instead, which the dashboard already
returns.

---

## 1. Who this is for

One user: a **college methodist** in Kazakhstan. Mid-career, not a designer's
idea of a power user, works in Russian or Kazakh, and has to defend every
change to a curriculum in front of a committee. They are not browsing — they
are assembling an argument.

Three things follow from that, and they drive the whole design:

- **Evidence over polish.** Every number has to be openable into the facts
  behind it. A pretty total that cannot be explained is worse than a plain
  one that can.
- **The methodist decides.** The AI proposes; nothing moves without an
  explicit approval. The interface must never let an approval happen by
  accident, and must never present an AI suggestion as a finished fact.
- **The output is a document.** The session ends with a DOCX or PDF that goes
  to a committee. Design towards that moment.

## 2. The workflow

This is the spine. Eight steps, in order. A first-time user should be able to
walk it without being told what to do next, and a returning user should be
able to jump straight to step 5.

```
  1 Set up            region · specialty · language
         ↓
  2 Upload syllabus   file → parsed preview → correct → confirm → lock
         ↓
  3 Collect demand    vacancies (paste / file) + mentor reviews
                      + company requests + employer tests
         ↓
  4 Analyse           gaps appear, each with confidence
         ↓
  5 Understand        "Why?" — quotes → skill → missing outcome → change
         ↓
  6 Decide            accept / edit / reject each proposed change
         ↓
  7 Approve           new version created; match score moves
         ↓
  8 Export            updated syllabus + justification document
```

Design a **persistent progress indicator** for this, visible on every screen.
Five of the eight are already modelled in the backend as the workflow strip on
the overview (import → check → analyse → review → approve); extend that to the
full eight. Each step is done or to-do, and the state must survive being
printed in grayscale.

Steps 3 and 5 are where the demo is won. Step 3 has to feel like evidence
accumulating, not like data entry. Step 5 is read aloud to a jury.

### The loop inside the workflow

Steps 3–6 repeat. Someone imports twenty more vacancies, re-analyses, and
finds two new gaps. The design has to make re-entry cheap: no wizard that
traps the user, no "start over" as the only way back. Treat 1–2 as setup and
3–6 as a workbench.

## 3. Screens to design

Twelve. Numbers match `docs/UI_SPEC.md`, where the fields are listed.

| # | Screen | Weight | Note |
|---|--------|--------|------|
| 1 | Overview | Large | Entry point; fourth tile = mentor reviews, not teachers |
| 2 | Syllabus (upload / preview / confirmed) | Large | Three distinct states |
| 3 | Vacancies & mentor reviews | Large | Two source types, one workbench |
| 4 | Gap analysis + **Why?** panel | Largest | The centrepiece |
| 5 | Change review | Large | Where approval lives |
| 6 | Stability | Medium | Four-part score, four outcomes |
| 7 | Company requests | Small | A form and a list |
| 8 | Employer tests & readiness | Medium | Permission gate on upload |
| 9 | Practice results | Small | Anonymous averages only |
| 11 | Version history & compare | Medium | Reuses the diff from #5 |
| 12 | Export panel | Small | Four documents |
| 13 | Settings | Small | Language, text size, demo data |

Design them at **1440**, **1024** and **768**. Below 768 the product is not
usable and does not need to be — but nothing may be *lost* at 768, only
rearranged. This is a desktop tool used on a college laptop.

## 4. Component kit to deliver

Build these once; they recur everywhere. The product is roughly twelve
screens made of fifteen components.

**Evidence**
- **Quote card** — the verbatim quote, employer, date, language tag, source
  link. Never translated. The single most repeated component in the product.
- **Evidence chain** — the stacked form used in the Why? panel: quotes grouped
  by source type → skill → missing outcome → proposed change.
- **Source badge** — vacancy / mentor review / employer test / company request.

**Scores** (all computed in code; the UI never calculates)
- **Score meter** — a labelled bar with its numeric value and its maximum.
  Needed in four places with different maxima: confidence (4 parts), match
  (%), readiness (%), stability (30 / 25 / 25 / 20).
- **Score breakdown** — the expanded form showing each component against its
  own maximum. Never stack the components into one bar: the weak signal is
  the actionable part and stacking hides it.
- **Delta** — now vs. projected, e.g. 81.8 % → 90.9 %. Needs a direction that
  is not only an arrow colour.

**Status**
- **Status chip** — one component, several vocabularies: gap status (covered /
  to add / learned in practice / not for this specialty), task coverage
  (covered / partly / not covered), proposal status (pending / accepted /
  rejected / applied), stability outcome (syllabus / short course / company
  training / watch list). Each value is a word plus a shape or icon, with
  colour as the third signal only.
- **Flag** — duplicate, irrelevant, inclusivity flag, needs review, demo data.
  These stack on one row, so they must read when three appear together.
- **Override marker** — "changed by the methodist", with the original kept
  reachable. This appears on gaps, vacancies, proposals and classifications,
  and it is a promise the product makes; it cannot be subtle.

**Editing and decisions**
- **Diff** — before / after, additions and removals marked by symbol *and*
  label, not colour alone. Used in change review and version compare.
- **Decision bar** — accept / edit / reject with an optional reason. Accept is
  never the default click target of a row.
- **Approval dialog** — lists exactly what will change, asks for a reason,
  and is the only path to a new version.
- **Inline editor** — used for topics, outcomes, proposal text and skill
  splits. One pattern, not four.

**Shell**
- **Workflow strip** — the eight steps.
- **Global header** — language (kk / ru / en), text size (3 sizes), DEMO_MODE
  indicator, region and specialty context.
- **Empty / loading / error** states for every list.

## 5. Rules the design must satisfy

Not preferences. A design that breaks one of these cannot be built as drawn.

1. **Never colour alone.** Every status, level, score band and flag carries a
   word or a shape too. Test by printing in grayscale.
2. **Contrast ≥ 4.5:1** for text, 3:1 for borders and large text. Measure it;
   do not eyeball it. Two colours already failed this check in the current
   build and had to be darkened.
3. **Visible focus ring** on every interactive element, and a skip link to
   the main content. The whole product must be operable from the keyboard.
4. **Text size is a control**, in the header, three steps. The layout must not
   break at the largest.
5. **Three languages.** Kazakh and Russian run 20–40 % longer than English.
   No fixed-width buttons, no text inside icons, no truncation of a status
   word. Design the longest language, not the shortest.
6. **Quotes are never translated** and never shortened. If a quote is long,
   the card grows or scrolls; it does not clip with an ellipsis.
7. **No personal attributes.** Age, gender, ethnicity and disability never
   appear as filters, columns, avatars implying a person, or inputs to a
   recommendation. Where a source text mentions them, the UI flags that
   source — that is the only place they belong.
8. **AI output is visibly provisional** until approved. A proposed change and
   an applied change must not look alike at a glance.
9. **Demo data is labelled.** A "demo data" badge wherever sample records
   appear, so nobody mistakes seeded records for collected ones.

## 6. Visual direction

The current build already sets this; match it rather than inventing.

- **Palette** — deep green as the single brand colour (`#24443a`, darker
  `#172f28`, light `#dfe9dc`), near-black ink `#14211c`, paper `#f5f7f2`,
  hairline `#e3e8e1`, focus `#2f7d65`. Amber is reserved for *attention
  needed*, never for decoration. Use at most one accent per screen.
- **Type** — Inter Variable, bundled. It has to carry full Cyrillic plus the
  Kazakh letters (ә ғ қ ң ө ұ ү һ і). Any replacement face must too, and the
  export documents use DejaVu Sans for the same reason.
- **Shape** — generous radii (16px cards, pill buttons, 8px inputs), soft
  shadows, plenty of white space. Calm and institutional, not a startup
  dashboard.
- **Numbers** — tabular figures everywhere a number can change, so bars and
  columns do not jitter.

## 7. Deliverables

1. The twelve screens at 1440, with 1024 and 768 for screens 1, 3, 4 and 5.
2. Every state for each screen: empty, loading, populated, error, and the
   specific states listed per screen in `docs/UI_SPEC.md` (unconfirmed
   syllabus, needs review, not enough history, overridden, approved …).
3. The component kit in section 4, as a library with variants, including the
   long-text Kazakh variant of anything carrying a status word.
4. One screen rendered fully in Kazakh and one in Russian, as proof the
   layout holds.
5. A grayscale export of screens 1, 4 and 6, as proof of rule 1.
6. Contrast figures for every colour pair used for text.

## 8. What not to design

Nothing in the backend supports these; a design for them cannot be built.

- **The Teachers page** — excluded from this brief.
- **A company or employer portal, and any login or roles.** There is no
  authentication in the product. A company's input reaches the methodist
  through company requests and employer tests, which the methodist enters.
  If a portal is wanted later, authentication is a new subsystem to be
  designed and built first — not a new screen.
- **Student accounts, job search, a chatbot, notifications.**
- **Anything that copies an employer's test tasks** into the syllabus or an
  export. The tasks are used to measure coverage and are not ours to reuse.
