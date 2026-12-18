import { useState, type FormEvent } from 'react'
import { CheckCircle2, ExternalLink } from 'lucide-react'
import {
  reviews,
  skills,
  suggestions,
  supplementaryResources,
  tasks,
  type Level,
  type PracticalAssignment,
  type Specialty,
} from './data'
import { confidence, employerCount, matchScore, readiness, stability, supporting } from './logic'
import type { Decision, Store } from './store'
import { Card, Field, Stat, Table, btn, ghost, input, type K, type Tr } from './kit'
import MethodologistDashboard from './MethodologistDashboard'
import demand from '../data/demand.json'

type P = Tr & Store
const accepted = (d: Record<string, Decision>) => Object.keys(d).filter((k) => d[k].state === 'accepted')
const skillOf = (id: string) => skills.find((s) => s.id === id)!
const levels: Level[] = ['Beginner', 'Middle', 'Senior']

function Scores({ t, s }: P) {
  const acc = accepted(s.decisions)
  return (
    <div className="grid gap-3 sm:grid-cols-2" aria-live="polite">
      <Stat label={t('match')} value={`${matchScore(s.vacancies, [])}% → ${matchScore(s.vacancies, acc)}%`} note={`${t('now')} → ${t('projected')}`} />
      <Stat label={t('readiness')} value={`${readiness(tasks, s.taskStatus, [])}% → ${readiness(tasks, s.taskStatus, acc)}%`} note={t('readyNote')} />
    </div>
  )
}

function StabilityBar({ t, s, id }: P & { id: string }) {
  const { total, parts } = stability(s.vacancies, skillOf(id), tasks)
  const color = total >= 75 ? 'bg-green-600' : total >= 50 ? 'bg-amber-500' : 'bg-red-600'
  return (
    <div className="min-w-32" title={`${t('stabilityHow')} ${parts.join(' + ')}`}>
      <p><strong>{total}%</strong> · {t(total >= 75 ? 'high' : total >= 50 ? 'medium' : 'low')}</p>
      <div aria-hidden="true" className="mt-1 h-2 rounded-full bg-mist"><div className={`h-2 rounded-full ${color}`} style={{ width: `${total}%` }} /></div>
    </div>
  )
}

function Overview(p: P) {
  return <MethodologistDashboard {...p} />
}

function Specialties({ t, l, s, patch }: P) {
  const addSpecialty = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault()
    const f = new FormData(e.currentTarget)
    const get = (k: string) => String(f.get(k) ?? '').trim()
    const name = get('name')
    const dept = get('department')
    const outcome = get('outcome')
    const item: Specialty = {
      id: `sp-${Date.now()}`,
      code: get('code'),
      name: [name, name, name],
      region: s.session?.region ?? 'Atyrau',
      department: [dept, dept, dept],
      outcomes: outcome ? [[outcome, outcome, outcome]] : [],
      moduleIds: s.modules.map((m) => m.id),
    }
    patch({
      specialties: [item, ...s.specialties],
      activeSpecialtyId: item.id,
      session: s.session ? { ...s.session, specialty: name } : s.session,
    })
    e.currentTarget.reset()
  }

  return (
    <div className="space-y-5">
      <div className="grid gap-4 md:grid-cols-2">
        {s.specialties.map((sp) => {
          const active = sp.id === s.activeSpecialtyId
          const mods = s.modules.filter((m) => sp.moduleIds.includes(m.id))
          const hours = mods.reduce((a, m) => a + m.theory + m.practice, 0)
          return (
            <Card key={sp.id}>
              <div className="flex items-start justify-between gap-3">
                <div>
                  <p className="text-xs font-semibold text-muted tabular-nums">{sp.code} · {sp.region}</p>
                  <h2 className="mt-1 text-lg font-bold text-ink">{l(sp.name)}</h2>
                  <p className="text-xs text-muted">{l(sp.department)}</p>
                </div>
                {active ? (
                  <span className="inline-flex items-center gap-1 rounded-full bg-sage px-3 py-1 text-xs font-semibold text-pine">
                    <CheckCircle2 className="size-3.5" />
                    {t('activeSpecialtyTag')}
                  </span>
                ) : (
                  <button
                    type="button"
                    className={ghost}
                    onClick={() => patch({
                      activeSpecialtyId: sp.id,
                      session: s.session ? { ...s.session, specialty: l(sp.name) } : s.session,
                    })}
                  >
                    {t('activeSpecialtyBtn')}
                  </button>
                )}
              </div>

              <p className="mt-4 text-xs font-semibold text-ink">{t('learningOutcomesLabel')}</p>
              <ul className="mt-1.5 list-disc space-y-1 pl-4 text-xs text-muted">
                {sp.outcomes.map((o, i) => <li key={i}>{l(o)}</li>)}
              </ul>
              <p className="mt-3 border-t border-line pt-2 text-xs text-muted tabular-nums">
                {mods.length} {t('curriculum').toLowerCase()} · {hours} h
              </p>
            </Card>
          )
        })}
      </div>

      <Card title={t('addSpecialty')}>
        <form onSubmit={addSpecialty} className="grid gap-3 text-sm sm:grid-cols-2">
          <Field label={t('specialtyCode')}><input name="code" required className={input} placeholder="07140900" /></Field>
          <Field label={t('specialty')}><input name="name" required className={input} /></Field>
          <Field label={t('departmentLabel')}><input name="department" required className={input} /></Field>
          <Field label={t('learningOutcomesLabel')}><input name="outcome" required className={input} /></Field>
          <div className="sm:col-span-2">
            <button className={btn}>{t('addSpecialty')}</button>
          </div>
        </form>
      </Card>
    </div>
  )
}

function Curriculum({ t, l, s, patch }: P) {
  const [file, setFile] = useState('')
  const setHours = (id: string, key: 'theory' | 'practice', v: number) => patch({ modules: s.modules.map((m) => (m.id === id ? { ...m, [key]: Math.max(0, v || 0) } : m)) })
  const lock = (id: string, i: number) => patch({ modules: s.modules.map((m) => (m.id === id ? { ...m, topics: m.topics.map((x, j) => (j === i ? { ...x, locked: !x.locked } : x)) } : m)) })
  return (
    <>
      <Card title={t('upload')}>
        <input type="file" aria-label={t('upload')} accept=".docx,.pdf" onChange={(e) => setFile(e.target.files?.[0]?.name ?? '')} className="text-sm" />
        {file && <p className="mt-2 text-sm">{t('selected')}: {file}</p>}
        <p className="mt-2 text-sm text-muted">{t('needServer')}</p>
        <div className="mt-3 flex flex-wrap gap-2">
          {(['exportDocx', 'exportPdf', 'exportWhy'] as const).map((k) => <button key={k} className={ghost} disabled>{t(k)}</button>)}
        </div>
      </Card>
      {!s.uploadedSyllabus && (
        <Card title={t('curriculum')}>
          <p className="text-sm text-muted">Upload and confirm a PDF or DOCX syllabus to create the working curriculum.</p>
        </Card>
      )}
      {s.uploadedSyllabus && s.modules.map((m) => {
        const addedHere = accepted(s.decisions).filter((k) => skillOf(k).module === m.id)
        return (
          <Card key={m.id} title={l(m.name)}>
            <div className="mb-3 flex flex-wrap gap-3">
              {(['theory', 'practice'] as const).map((k) => (
                <Field key={k} label={t(k)}><input type="number" min={0} className={`${input} !w-28`} value={m[k]} onChange={(e) => setHours(m.id, k, +e.target.value)} /></Field>
              ))}
            </div>
            <p className="text-sm font-medium">{t('topics')}</p>
            <ul className="mt-1 space-y-1 text-sm">
              {m.topics.map((x, i) => (
                <li key={i} className="flex flex-wrap items-center justify-between gap-2 border-t border-line pt-1">
                  {l(x.name)}
                  <label className="flex gap-2 text-muted"><input type="checkbox" checked={x.locked} onChange={() => lock(m.id, i)} />{t('locked')}</label>
                </li>
              ))}
              {addedHere.map((k) => (
                <li key={k} className="border-t border-line pt-1 font-medium text-emerald-700">
                  + {t('added')}: {s.decisions[k].text ?? l(suggestions[k].add)}
                </li>
              ))}
            </ul>
          </Card>
        )
      })}
    </>
  )
}

function ChangeHistory({ t, l, s }: P) {
  const [specialty, setSpecialty] = useState('all')
  const [date, setDate] = useState('all')
  const [openId, setOpenId] = useState<number | null>(null)

  const specialtyNames = s.specialties.map((item) => l(item.name))
  const allChanges = [
    { id: 1, date: '2026-12-18', specialty: specialtyNames[0] ?? l(s.specialties[0].name), title: t('historyPllcTitle'), author: s.session?.person ?? 'Aigul Nurpeisova', status: t('statusApproved'), details: t('historyPllcDetails') },
    { id: 2, date: '2026-12-16', specialty: specialtyNames[0] ?? l(s.specialties[0].name), title: t('historyScadaTitle'), author: s.session?.person ?? 'Aigul Nurpeisova', status: t('statusAccepted'), details: t('historyScadaDetails') },
    { id: 3, date: '2026-12-12', specialty: specialtyNames[1] ?? specialtyNames[0] ?? l(s.specialties[0].name), title: t('historyHartTitle'), author: s.session?.person ?? 'Aigul Nurpeisova', status: t('statusPending'), details: t('historyHartDetails') },
  ]

  const filtered = allChanges.filter((change) => {
    if (specialty !== 'all' && change.specialty !== specialty) return false
    if (date !== 'all' && change.date !== date) return false
    return true
  })

  return (
    <div className="space-y-5">
      <section>
        <h1 className="text-2xl font-bold">{t('changeHistory')}</h1>
        <div className="mt-4 grid gap-3 rounded-2xl border border-line bg-white p-4 shadow-sm sm:grid-cols-2">
          <label className="text-sm">
            <span className="mb-1.5 block font-medium">{t('filterBySpecialty')}</span>
            <select value={specialty} onChange={(e) => setSpecialty(e.target.value)} className="w-full rounded-lg border border-line px-3 py-2.5 text-sm">
              <option value="all">{t('allProfessions')}</option>
              {specialtyNames.map((name) => <option key={name} value={name}>{name}</option>)}
            </select>
          </label>
          <label className="text-sm">
            <span className="mb-1.5 block font-medium">{t('filterByDate')}</span>
            <select value={date} onChange={(e) => setDate(e.target.value)} className="w-full rounded-lg border border-line px-3 py-2.5 text-sm">
              <option value="all">{t('allDates')}</option>
              {[...new Set(allChanges.map((change) => change.date))].map((value) => <option key={value} value={value}>{value}</option>)}
            </select>
          </label>
        </div>
      </section>

      <section className="space-y-3">
        {filtered.map((change) => {
          const open = openId === change.id
          return (
            <article key={change.id} className="overflow-hidden rounded-2xl border border-line bg-white shadow-sm">
              <button type="button" onClick={() => setOpenId(open ? null : change.id)} className="flex w-full items-start justify-between gap-4 p-5 text-left hover:bg-mist/50">
                <div className="min-w-0">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="rounded-full bg-sage/70 px-2.5 py-1 text-xs font-semibold text-pine">{change.specialty}</span>
                    <span className="text-xs text-muted tabular-nums">{change.date}</span>
                  </div>
                  <h2 className="mt-2 font-semibold">{change.title}</h2>
                  <p className="mt-1 text-xs text-muted">{change.author} · {change.status}</p>
                </div>
                <span className={`mt-1 text-xl text-muted transition-transform ${open ? 'rotate-45' : ''}`} aria-hidden="true">+</span>
              </button>
              {open && <div className="border-t border-line px-5 py-4 text-sm text-muted">{change.details}</div>}
            </article>
          )
        })}
        {filtered.length === 0 && <p className="rounded-2xl border border-line bg-white p-8 text-center text-sm text-muted">{t('empty')}</p>}
      </section>
    </div>
  )
}

function EmployerVacancies({ t, l, s }: P) {
  const [search, setSearch] = useState('')
  const [employment, setEmployment] = useState('all')
  const [locationFilter, setLocationFilter] = useState('all')
  const [experience, setExperience] = useState('all')
  const [testOpen, setTestOpen] = useState(false)
  const [testAnswers, setTestAnswers] = useState<Record<number, number>>({})
  const [testSubmitted, setTestSubmitted] = useState(false)
  const relevant = s.vacancies.filter((v) => v.status === 'relevant')
  const [selectedId, setSelectedId] = useState('')
  const selected = relevant.find((v) => v.id === selectedId)
  const locations = [...new Set(relevant.map((v) => v.employer.includes('Atyrau') ? t('regionAtyrau') : t('regionKazakhstan')))]
  const filtered = relevant.filter((v) => {
    const text = `${v.employer} ${v.title} ${v.quote} ${v.skills.map((id) => l(skillOf(id).name)).join(' ')}`.toLowerCase()
    if (search && !text.includes(search.toLowerCase())) return false
    if (locationFilter !== 'all' && !(locationFilter === t('regionAtyrau') ? v.employer.toLowerCase().includes('atyrau') : true)) return false
    if (employment !== 'all') {
      const title = v.title.toLowerCase()
      const type = title.includes('intern') ? 'internship' : title.includes('technician') || title.includes('specialist') ? 'full-time' : 'full-time'
      if (employment === 'full-time' && (type.includes('intern') || type.includes('rotat'))) return false
      if (employment === 'internship' && !type.includes('intern')) return false
      if (employment === 'rotational' && !type.includes('specialist') && !type.includes('technician')) return false
    }
    if (experience !== 'all') {
      const level = v.title.toLowerCase().includes('intern') ? '0-1 years' : v.title.toLowerCase().includes('senior') ? '3+ years' : '1-3 years'
      if (experience === '0-1 years' && level !== '0-1 years') return false
      if (experience === '1-3 years' && level !== '1-3 years') return false
      if (experience === '3+ years' && level !== '3+ years') return false
    }
    return true
  })
  const testQuestions = [
    {
      question: t('testQuestion1'),
      options: [t('testAnswer11'), t('testAnswer12'), t('testAnswer13'), t('testAnswer14')],
      correct: 0,
    },
    {
      question: t('testQuestion2'),
      options: [t('testAnswer21'), t('testAnswer22'), t('testAnswer23'), t('testAnswer24')],
      correct: 0,
    },
    {
      question: t('testQuestion3'),
      options: [t('testAnswer31'), t('testAnswer32'), t('testAnswer33'), t('testAnswer34')],
      correct: 0,
    },
  ]
  const vacancyTitle = (title: string) => {
    const lower = title.toLowerCase()
    if (lower.includes('instrument')) return t('jobInstrumentTechnician')
    if (lower.includes('maintenance') || lower.includes('control room')) return t('jobMaintenanceTechnician')
    return t('jobAutomationTechnician')
  }
  const experienceLabel = (title: string) => {
    const lower = title.toLowerCase()
    if (lower.includes('intern')) return t('experience0to1')
    if (lower.includes('senior')) return t('experience3plus')
    return t('experience1to3')
  }
  return (
    <div className="space-y-5">
      <section>
        <p className="text-sm text-muted">{t('vacancyPageIntro')}</p>
        <div className="mt-4 flex flex-col gap-3 rounded-2xl border border-line bg-white p-3 shadow-sm sm:flex-row">
          <input
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder={t('vacancySearch')}
            className="min-w-0 flex-1 rounded-lg border border-line px-3 py-2 text-sm outline-none focus:border-pine"
          />
          <select value={employment} onChange={(e) => setEmployment(e.target.value)} className="rounded-lg border border-line px-3 py-2 text-sm">
            <option value="all">{t('allEmploymentTypes')}</option>
            <option value="full-time">{t('fullTime')}</option>
            <option value="rotational">{t('rotational')}</option>
            <option value="internship">{t('internship')}</option>
          </select>
          <select value={locationFilter} onChange={(e) => setLocationFilter(e.target.value)} className="rounded-lg border border-line px-3 py-2 text-sm">
            <option value="all">{t('allLocations')}</option>
            {locations.map((loc) => <option key={loc} value={loc}>{loc}</option>)}
          </select>
          <select value={experience} onChange={(e) => setExperience(e.target.value)} className="rounded-lg border border-line px-3 py-2 text-sm">
            <option value="all">{t('allExperienceLevels')}</option>
            <option value="0-1 years">{t('experience0to1')}</option>
            <option value="1-3 years">{t('experience1to3')}</option>
            <option value="3+ years">{t('experience3plus')}</option>
          </select>
        </div>
      </section>

      <div className={`grid items-start gap-5 ${selected ? 'xl:grid-cols-[minmax(0,1fr)_420px]' : ''}`}>
        <section>
          <div className="mb-3 flex items-center justify-between gap-3">
            <p className="text-sm text-muted">{t('showing')} {filtered.length} {t('publishedRoles')}</p>
          </div>
          <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-1 2xl:grid-cols-2">
            {filtered.map((v, index) => {
              const active = (selected?.id ?? '') === v.id
              const skillLabels = v.skills.map((id) => l(skillOf(id).name))
              return (
                <button
                  key={v.id}
                  type="button"
                  onClick={() => setSelectedId(v.id)}
                  className={`w-full rounded-2xl border p-5 text-left transition-colors ${active ? 'border-pine bg-white ring-1 ring-pine/10' : 'border-line bg-white hover:border-pine/60'}`}
                >
                  <div className="flex items-start justify-between gap-3">
                    <div className="min-w-0">
                      <p className="text-xs font-medium text-muted">{v.employer} · {t('locationAtyrau')}</p>
                      <h2 className="mt-1 text-base font-bold">{vacancyTitle(v.title)}</h2>
                    </div>
                    <span className="shrink-0 rounded-full border border-line bg-mist px-2.5 py-1 text-[11px] font-semibold">{index % 3 === 1 ? t('rotational') : t('fullTime')}</span>
                  </div>
                  {skillLabels.length > 0 && (
                    <p className="mt-3 line-clamp-2 text-xs text-muted">
                      {skillLabels.join('; ')}
                    </p>
                  )}
                  <div className="mt-3 flex flex-wrap gap-1.5">
                    {skillLabels.slice(0, 4).map((skill) => <span key={skill} className="rounded-full bg-sage/70 px-2 py-1 text-[11px] font-semibold text-pine">{skill}</span>)}
                  </div>
                  <p className="mt-3 text-right text-xs text-muted tabular-nums">{experienceLabel(v.title)}</p>
                </button>
              )
            })}
          </div>
          {filtered.length === 0 && <p className="rounded-2xl border border-line bg-white p-8 text-center text-sm text-muted">{t('noMatchingSkills')}</p>}
        </section>

        {selected && (
          <aside className="sticky top-20 animate-[fadeIn_220ms_ease-out] rounded-2xl border border-line bg-white p-5 shadow-sm">
            <div className="flex items-start justify-between gap-3">
              <div>
                <p className="text-xs font-semibold uppercase tracking-wide text-pine">{selected.employer}</p>
                <h2 className="mt-1 text-xl font-bold">{vacancyTitle(selected.title)}</h2>
              </div>
              <div className="flex shrink-0 items-center gap-2">
                <span className="rounded-full border border-line bg-mist px-2.5 py-1 text-[11px] font-semibold">{t('fullTime')}</span>
                <button
                  type="button"
                  onClick={() => setSelectedId('')}
                  aria-label={t('close')}
                  className="flex size-8 items-center justify-center rounded-full border border-line bg-white text-xl leading-none text-muted transition-colors hover:border-pine hover:bg-mist hover:text-pine"
                >
                  ×
                </button>
              </div>
              {testOpen && selected && (
                <div className="fixed inset-0 z-[80] flex items-start justify-center bg-ink/25 px-4 pb-4 pt-20 backdrop-blur-[1px]" role="dialog" aria-modal="true" aria-labelledby="vacancy-test-title">
                  <div className="flex max-h-[calc(100vh-96px)] w-full max-w-lg flex-col overflow-hidden rounded-2xl border border-pine/10 bg-white shadow-2xl">
                    <header className="flex items-start justify-between gap-4 border-b border-line px-5 py-4">
                      <div className="min-w-0">
                        <p className="truncate text-xs font-semibold uppercase tracking-wider text-pine">{selected.employer}</p>
                        <h1 id="vacancy-test-title" className="mt-1 text-lg font-bold">{t('vacancyTest')}</h1>
                        <p className="mt-0.5 truncate text-sm text-muted">{vacancyTitle(selected.title)}</p>
                      </div>
                      <button type="button" aria-label={t('closeTest')} onClick={() => setTestOpen(false)} className="flex size-8 shrink-0 items-center justify-center rounded-full border border-line text-lg text-muted hover:border-pine hover:text-pine">×</button>
                    </header>

                    {!testSubmitted ? (
                      <>
                        <div className="overflow-y-auto px-5 py-4">
                          <div className="mb-4 flex items-center gap-3">
                            <div className="h-1.5 flex-1 overflow-hidden rounded-full bg-mist"><div className="h-full rounded-full bg-pine transition-all" style={{ width: `${(Object.keys(testAnswers).length / testQuestions.length) * 100}%` }} /></div>
                            <span className="text-xs font-semibold text-muted tabular-nums">{Object.keys(testAnswers).length}/{testQuestions.length}</span>
                          </div>
                          <div className="space-y-3">
                            {testQuestions.map((item, questionIndex) => (
                              <fieldset key={item.question} className="rounded-xl border border-line p-4">
                                <legend className="px-1 text-sm font-semibold">{questionIndex + 1}. {item.question}</legend>
                                <div className="mt-2 grid gap-2">
                                  {item.options.map((option, optionIndex) => (
                                    <label key={option} className={`flex cursor-pointer items-center gap-2 rounded-lg border px-3 py-2 text-sm ${testAnswers[questionIndex] === optionIndex ? 'border-pine bg-sage/60 font-semibold' : 'border-line hover:border-pine/50'}`}>
                                      <input type="radio" name={`question-${questionIndex}`} checked={testAnswers[questionIndex] === optionIndex} onChange={() => setTestAnswers((old) => ({ ...old, [questionIndex]: optionIndex }))} />
                                      <span>{option}</span>
                                    </label>
                                  ))}
                                </div>
                              </fieldset>
                            ))}
                          </div>
                        </div>
                        <footer className="flex justify-end border-t border-line bg-white px-5 py-3">
                          <button type="button" disabled={Object.keys(testAnswers).length !== testQuestions.length} onClick={() => setTestSubmitted(true)} className="rounded-lg bg-pine px-5 py-2.5 text-sm font-semibold text-white shadow-sm disabled:cursor-not-allowed disabled:opacity-40">{t('submitTest')}</button>
                        </footer>
                      </>
                    ) : (
                      <div className="px-6 py-8 text-center">
                        <div className="mx-auto flex size-16 items-center justify-center rounded-full bg-sage text-2xl font-bold text-pine">{testQuestions.filter((item, index) => testAnswers[index] === item.correct).length}/{testQuestions.length}</div>
                        <h2 className="mt-4 text-lg font-bold">{t('testCompleted')}</h2>
                        <p className="mt-1 text-sm text-muted">{t('testSaved')}</p>
                        <button type="button" onClick={() => setTestOpen(false)} className="mt-5 rounded-lg bg-pine px-5 py-2.5 text-sm font-semibold text-white">{t('close')}</button>
                      </div>
                    )}
                  </div>
                </div>
              )}
            </div>

            <div className="mt-5 grid grid-cols-2 gap-3">
              <div className="rounded-xl border border-line bg-mist/70 p-3">
                <p className="text-[11px] text-muted">{t('location')}</p>
                <p className="mt-1 text-sm font-semibold">{t('regionAtyrau')}</p>
              </div>
              <div className="rounded-xl border border-line bg-mist/70 p-3">
                <p className="text-[11px] text-muted">{t('requiredExperience')}</p>
                <p className="mt-1 text-sm font-semibold">{experienceLabel(selected.title)}</p>
              </div>
            </div>

            <div className="mt-5">
              <h3 className="text-sm font-semibold">{t('companyInformation')}</h3>
              <p className="mt-2 text-sm leading-6 text-muted">
                {selected.employer} {selected.title.toLowerCase().includes('instrument') ? t('vacancyCompanyInfoInstrument') : t('vacancyCompanyInfo1')}
              </p>
            </div>

            <div className="mt-5">
              <h3 className="text-sm font-semibold">{t('jobDescription')}</h3>
              <p className="mt-2 text-sm leading-6 text-muted">
                {selected.skills.length > 0
                  ? selected.skills.map((id) => l(skillOf(id).name)).join('; ')
                  : t('vacancyDescriptionFallback')}
              </p>
            </div>

            <div className="mt-5 border-t border-line pt-4">
              <h3 className="text-sm font-semibold">{t('linkedModules')}</h3>
              <div className="mt-3 flex flex-wrap gap-2">
                {selected.skills.map((id) => <button key={id} type="button" className="rounded-lg border border-line bg-white px-3 py-1.5 text-xs font-semibold hover:border-pine">{l(skillOf(id).name)}</button>)}
              </div>
              <button
                type="button"
                onClick={() => { setTestOpen(true); setTestSubmitted(false); setTestAnswers({}) }}
                className="mt-4 rounded-lg bg-pine px-4 py-2.5 text-sm font-semibold text-white transition-colors hover:bg-pine-dark"
              >
                {t('takeTest')}
              </button>
            </div>

            <div className="mt-4 flex gap-2">
              <span className="rounded-lg bg-sage/70 px-3 py-2 text-xs font-semibold text-pine">{selected.skills.length} {t('viewRequiredSkills')}</span>
              <span className="rounded-lg border border-line px-3 py-2 text-xs font-semibold">{Math.max(2, selected.skills.length)} {t('practicalTasksCount')}</span>
            </div>
          </aside>
        )}
      </div>
    </div>
  )
}

type DemandRow = { code: string; rank: number | null; base: number | null; best: number | null; worst: number | null }
type Profession = { name: string; group: string; what: string; needs: string }
const demandRegions = demand.regions as Record<string, DemandRow[]>
const demandProfessions = demand.professions as Record<string, Profession>
const demandLatin = demand.regionLatin as Record<string, string>

/** The region whose forecast to open first: the one this session is set to, if
 *  the data has it. The session may spell it in Latin, the data is Cyrillic. */
function defaultRegion(sessionRegion?: string): string {
  const names = Object.keys(demandRegions)
  const word = (sessionRegion ?? '').trim().split(/\s+/)[0].toLowerCase()
  const hit = word && names.find((r) => r.toLowerCase().includes(word) || (demandLatin[r] ?? '').includes(word))
  return hit || names[0]
}

const count = (n: number | null) => (n === null ? '—' : n.toLocaleString('ru-RU'))

function DemandForecast({ t, s }: P) {
  const [region, setRegion] = useState(() => defaultRegion(s.session?.region))
  const [query, setQuery] = useState('')
  const [open, setOpen] = useState<string | null>(null)
  const rows = demandRegions[region] ?? []
  const q = query.trim().toLowerCase()
  const shown = q
    ? rows.filter((r) => r.code.toLowerCase().includes(q) || (demandProfessions[r.code]?.name ?? '').toLowerCase().includes(q))
    : rows

  return (
    <div className="space-y-4">
      <p className="text-sm text-muted">{t('forecastIntro')}</p>

      <div className="flex flex-col gap-3 rounded-2xl border border-line bg-white p-3 shadow-sm sm:flex-row">
        <label className="text-sm sm:w-72">
          <span className="mb-1 block font-medium">{t('forecastRegion')}</span>
          <select value={region} onChange={(e) => { setRegion(e.target.value); setOpen(null) }} className="w-full rounded-lg border border-line px-3 py-2 text-sm">
            {Object.keys(demandRegions).map((r) => <option key={r} value={r}>{r}</option>)}
          </select>
        </label>
        <label className="min-w-0 flex-1 text-sm">
          <span className="mb-1 block font-medium">{t('forecastSearch')}</span>
          <input value={query} onChange={(e) => setQuery(e.target.value)} placeholder={t('forecastSearch')}
            className="w-full rounded-lg border border-line px-3 py-2 text-sm outline-none focus:border-pine" />
        </label>
      </div>

      <p className="text-sm text-muted tabular-nums">{t('showing')} {shown.length} {t('forecastShowing')}</p>

      <ul className="space-y-2">
        {shown.map((r) => {
          const prof = demandProfessions[r.code]
          const isOpen = open === r.code
          return (
            <li key={r.code} className="overflow-hidden rounded-2xl border border-line bg-white shadow-sm">
              <button type="button" aria-expanded={isOpen} onClick={() => setOpen(isOpen ? null : r.code)}
                className="flex w-full flex-wrap items-start justify-between gap-4 p-4 text-left hover:bg-mist/50">
                <div className="min-w-0">
                  <p className="text-xs text-muted tabular-nums">{t('forecastRank')} {r.rank ?? '—'} · {t('nkzCode')} {r.code}</p>
                  <h3 className="mt-1 font-semibold text-ink">{prof?.name ?? r.code}</h3>
                  <p className="text-xs text-muted">{prof?.group}</p>
                </div>
                <div className="flex shrink-0 items-start gap-4 text-right tabular-nums">
                  <div>
                    <p className="text-[11px] text-muted">{t('demandBase')}</p>
                    <p className="text-lg font-bold text-ink">{count(r.base)}</p>
                    <p className="text-[11px] text-muted">{t('demandPeople')}</p>
                  </div>
                  <div className="hidden sm:block">
                    <p className="text-[11px] text-muted">{t('demandWorst')} / {t('demandBest')}</p>
                    <p className="mt-1 text-sm font-semibold text-muted">{count(r.worst)} – {count(r.best)}</p>
                  </div>
                  <span aria-hidden="true" className={`mt-1 text-xl text-muted transition-transform ${isOpen ? 'rotate-45' : ''}`}>+</span>
                </div>
              </button>
              {isOpen && prof && (
                <div className="border-t border-line px-4 py-4 text-sm">
                  <div className="grid gap-4 sm:grid-cols-2">
                    <div>
                      <p className="text-xs font-semibold text-muted">{t('whatToDo')}</p>
                      <p className="mt-1 text-ink">{prof.what}</p>
                    </div>
                    <div>
                      <p className="text-xs font-semibold text-muted">{t('whatToKnow')}</p>
                      <p className="mt-1 text-ink">{prof.needs}</p>
                    </div>
                  </div>
                  <p className="mt-3 border-t border-line pt-2 text-xs text-muted">
                    {t('forecastSource')}: {demand.source} · {demand.years}
                  </p>
                </div>
              )}
            </li>
          )
        })}
      </ul>
      {shown.length === 0 && <p className="rounded-2xl border border-line bg-white p-8 text-center text-sm text-muted">{t('forecastNoMatch')}</p>}
    </div>
  )
}

function EmployerInsights(p: P) {
  const { t } = p
  const [source, setSource] = useState<'vacancies' | 'forecast'>('vacancies')
  return (
    <div className="space-y-5">
      <section>
        <h1 className="text-2xl font-bold">{t('vacancies')}</h1>
        <div className="mt-3 flex flex-wrap gap-2">
          {([['vacancies', 'tabEmployerVacancies'], ['forecast', 'tabDemandForecast']] as const).map(([key, label]) => (
            <button key={key} type="button" aria-pressed={source === key} onClick={() => setSource(key)}
              className={source === key ? `${btn} underline` : ghost}>
              {t(label)}
            </button>
          ))}
        </div>
      </section>
      {source === 'vacancies' ? <EmployerVacancies {...p} /> : <DemandForecast {...p} />}
    </div>
  )
}

function Why({ t, l, s, id }: P & { id: string }) {
  const sug = suggestions[id]
  const quotes = [...new Map(supporting(s.vacancies, id).map((v) => [v.employer, v])).values()]
  const skill = skillOf(id)
  const fromTest = tasks.find((x) => x.skill === id)
  return (
    <details className="text-sm">
      <summary className="cursor-pointer font-semibold underline">{t('why')}</summary>
      <p className="mt-2 font-medium">{t('quotes')}:</p>
      <ul className="list-disc pl-5">
        {quotes.filter((v) => v.quote.includes(skill.quote)).map((v) => <li key={v.id}>«{skill.quote}» — {v.employer}</li>)}
        {fromTest && <li>«{fromTest.quote}» — {t('kindTest')}</li>}
      </ul>
      <p className="mt-2">↓ {t('skill')}: <strong>{l(skill.name)}</strong></p>
      {sug && <><p>↓ {t('outcome')}: {l(sug.outcome)}</p><p>↓ {t('change')}: {l(sug.add)}</p></>}
    </details>
  )
}

function GapAnalysis(p: P) {
  const { t, l, s, patch } = p
  const [tab, setTab] = useState<'skills' | 'tests'>('skills')
  const [practice, setPractice] = useState(false)
  const statuses: K[] = ['covered', 'toAdd', 'inPractice', 'notSpec']
  const totalUniqueEmployers = Math.max(1, new Set(s.vacancies.filter((v) => v.status === 'relevant').map((v) => v.employer.toLowerCase())).size)

  return (
    <>
      <div className="flex gap-2">
        {(['skills', 'tests'] as const).map((k) => <button key={k} aria-pressed={tab === k} onClick={() => setTab(k)} className={tab === k ? `${btn} underline` : ghost}>{t(k === 'skills' ? 'skillTab' : 'testTab')}</button>)}
      </div>
      {tab === 'skills' ? (
        <>
          <Card title={t('demandVsCoverage')}>
            <div className="space-y-3 text-sm tabular-nums">
              {skills.map((sk) => {
                const emp = employerCount(s.vacancies, sk.id)
                const pct = Math.round((emp / totalUniqueEmployers) * 100)
                const isCovered = sk.covered || accepted(s.decisions).includes(sk.id)
                return (
                  <div key={sk.id}>
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-medium text-ink">{l(sk.name)}</span>
                      <span className="text-xs text-muted">
                        {emp}/{totalUniqueEmployers} {t('employers').toLowerCase()} ({pct}%) ·{' '}
                        <strong className={isCovered ? 'text-emerald-700' : sk.statusHint === 'improve' ? 'text-amber-700' : 'text-red-700'}>
                          {t(isCovered ? 'covered' : sk.statusHint === 'improve' ? 'needsImprovement' : 'missingLabel')}
                        </strong>
                      </span>
                    </div>
                    <div aria-hidden="true" className="mt-1 h-2 overflow-hidden rounded-full bg-mist">
                      <div className={`h-2 rounded-full ${isCovered ? 'bg-pine' : sk.statusHint === 'improve' ? 'bg-amber-500' : 'bg-red-600'}`} style={{ width: `${pct}%` }} />
                    </div>
                  </div>
                )
              })}
            </div>
          </Card>

          <Card>
            <Table head={[t('skill'), t('employers'), t('status'), t('confidence'), 'Stability score', t('why')]}>
              {skills.map((k) => {
                const c = confidence(s.vacancies, k)
                const g = s.gapStatus[k.id] ?? { status: k.covered ? 'covered' : 'toAdd', reason: '' }
                const set = (v: Partial<typeof g>) => patch({ gapStatus: { ...s.gapStatus, [k.id]: { ...g, ...v } } })
                return (
                  <tr key={k.id}>
                    <td className="font-medium">{l(k.name)}</td><td>{employerCount(s.vacancies, k.id)}</td>
                    <td>
                      <select aria-label={`${t('status')}: ${l(k.name)}`} className={input} value={g.status} onChange={(e) => set({ status: e.target.value })}>{statuses.map((x) => <option key={x} value={x}>{t(x)}</option>)}</select>
                      {g.status === 'notSpec' && <input className={`${input} mt-1`} aria-label={t('reason')} placeholder={t('reason')} aria-invalid={!g.reason} value={g.reason} onChange={(e) => set({ reason: e.target.value })} />}
                    </td>
                    <td><strong>{c.total}</strong> · {t(c.label as K)}<p className="text-xs text-muted" title={t('breakdown')}>{c.parts.join(' + ')}</p></td>
                    <td><StabilityBar {...p} id={k.id} /></td>
                    <td><Why {...p} id={k.id} /></td>
                  </tr>
                )
              })}
            </Table>
            <p className="mt-2 text-xs text-muted">{t('breakdown')}</p>
          </Card>
        </>
      ) : (
        <>
          <Scores {...p} />
          <Card title={t('testTab')}>
            <p className="mb-2 text-sm text-muted">Ural Automation · {t('sample')}</p>
            <Table head={['№', t('task'), t('skill'), t('level'), t('points'), t('status')]}>
              {tasks.map((x) => (
                <tr key={x.n}>
                  <td>{x.n}</td><td>«{x.quote}»</td><td>{l(skillOf(x.skill).name)}<p className="text-xs text-muted">{l(s.modules.find((m) => m.id === skillOf(x.skill).module)!.name)}</p></td><td>{x.level}</td><td>{x.points}</td>
                  <td><select aria-label={`${t('status')} ${x.n}`} className={input} value={s.taskStatus[x.n] ?? x.status} onChange={(e) => patch({ taskStatus: { ...s.taskStatus, [x.n]: e.target.value as typeof x.status } })}>
                    <option value="covered">{t('covered')}</option><option value="partly">{t('partly')}</option><option value="none">{t('notCovered')}</option>
                  </select></td>
                </tr>
              ))}
            </Table>
          </Card>
          <Card title={t('results')}>
            <div className="grid gap-3 sm:grid-cols-3">
              {skills.map((k) => <Field key={k.id} label={l(k.name)}><input type="number" min={0} max={100} className={input} value={s.results[k.id] ?? ''} onChange={(e) => patch({ results: { ...s.results, [k.id]: Math.min(100, Math.max(0, +e.target.value)) } })} /></Field>)}
            </div>
            <label className="mt-3 flex gap-2 text-sm"><input type="checkbox" checked={s.shareResults} onChange={(e) => patch({ shareResults: e.target.checked })} />{t('share')}</label>
          </Card>
          <Card>
            <button className={btn} onClick={() => setPractice(true)}>{t('genPractice')}</button>
            {practice && <ul className="mt-3 space-y-2 text-sm">{skills.map((k) => <li key={k.id}><strong>{l(k.name)}:</strong> {t('practiceTask')}</li>)}</ul>}
          </Card>
        </>
      )}
      {s.submissions.length > 0 && (
        <Card title={t('fromCompanies')}>
          <ul className="space-y-1 text-sm">{s.submissions.map((x) => <li key={x.id}>{x.date} · {x.company} · {x.title}</li>)}</ul>
        </Card>
      )}
    </>
  )
}

function RecommendationCard(p: P & { id: string }) {
  const { t, l, s, patch, id } = p
  const sug = suggestions[id]
  const skill = skillOf(id)
  const d = s.decisions[id]
  const recommended: Level = 'Middle'
  const [level, setLevel] = useState<Level>(d?.level ?? recommended)
  const [editing, setEditing] = useState<string | null>(null)
  const text = d?.text ?? l(sug.add)
  const module = s.modules.find((m) => m.id === skill.module)!
  const extra = level === 'Beginner' ? -2 : level === 'Senior' ? 6 : 0
  const practice = sug.practice + extra
  const decide = (v?: Decision) => {
    const next = { ...s.decisions }
    if (v) next[id] = v
    else delete next[id]
    patch({ decisions: next })
  }
  const balance = sug.theory + practice - sug.cut
  const resources = supplementaryResources.filter((r) => r.skillIds.includes(id))

  return (
    <Card>
      {/* Structured 5-step trace chain */}
      <div className="mb-4 grid gap-2 rounded-xl border border-line bg-mist/60 p-3 text-xs sm:grid-cols-5">
        <div>
          <p className="font-semibold text-muted">{t('currentModuleLabel')}</p>
          <p className="mt-1 font-bold text-ink">{l(module.name)}</p>
        </div>
        <div>
          <p className="font-semibold text-muted">{t('identifiedGapLabel')}</p>
          <p className="mt-1 font-bold text-amber-800">{l(skill.name)}</p>
        </div>
        <div>
          <p className="font-semibold text-muted">{t('proposedChangeLabel')}</p>
          <p className="mt-1 font-bold text-emerald-800">{text}</p>
        </div>
        <div>
          <p className="font-semibold text-muted">{t('practicalTaskLabel')}</p>
          <p className="mt-1 text-ink">{l(sug.practicalTask)}</p>
        </div>
        <div>
          <p className="font-semibold text-muted">{t('expectedOutcomeLabel')}</p>
          <p className="mt-1 font-medium text-ink">{l(sug.outcome)}</p>
        </div>
      </div>

      {/* Editable Proposed Change & Removal */}
      <div className="space-y-1.5 text-sm">
        {editing === null ? (
          <p className="rounded-lg bg-green-50 p-2.5 text-green-900"><strong>+ {t('added')}:</strong> {text}</p>
        ) : (
          <div className="flex gap-2">
            <input autoFocus aria-label={t('change')} className={input} value={editing} onChange={(e) => setEditing(e.target.value)} />
            <button className={btn} disabled={!editing.trim()} onClick={() => { decide({ state: 'accepted', text: editing.trim(), level }); setEditing(null) }}>{t('save')}</button>
          </div>
        )}
        {sug.remove && <p className="rounded-lg bg-red-50 p-2.5 text-red-900"><strong>− {t('removed')}:</strong> <del>{l(sug.remove)}</del></p>}
      </div>

      {/* Explanation of why each change is recommended */}
      <div className="mt-3 rounded-xl border border-line bg-white p-3 text-xs">
        <p className="font-semibold text-ink">{t('whyRecommended')}</p>
        <p className="mt-1 text-muted">{l(sug.why)}</p>
      </div>

      <div className="my-3 flex flex-wrap items-end gap-3 text-sm">
        <Field label={t('level')}>
          <select className={`${input} !w-56`} value={level} onChange={(e) => { setLevel(e.target.value as Level); if (d?.state === 'accepted') decide({ ...d, level: e.target.value as Level }) }}>
            {levels.map((x) => <option key={x} value={x}>{x}{x === recommended ? ` (${t('recommended')})` : ''}</option>)}
          </select>
        </Field>
        <p className="tabular-nums">{t('theory')}: <strong>{sug.theory}</strong> · {t('practice')}: <strong>{practice}</strong> · {t('hours')}: <strong>{balance > 0 ? '+' : ''}{balance}</strong></p>
      </div>

      {level === 'Senior' && <p className="mb-2 text-sm font-semibold text-amber-800">⚠ {t('senior')}</p>}
      {balance > 0 && <p className="mb-2 text-sm text-amber-800">⚠ {t('shorten')} {module.topics.filter((x) => !x.locked).map((x) => l(x.name)).join(', ')}</p>}

      <details className="mb-2 text-sm">
        <summary className="cursor-pointer font-semibold underline">{t('lesson')}</summary>
        <p className="mt-1">{t('outcome')}: {l(sug.outcome)}</p>
        <p>{t('lessonText')}</p>
        <p className="mt-1 font-medium">{t('assessment')}</p>
        <p>{t('rubric')}</p>
        <p className="mt-1 font-medium">{t('adapt')}</p>
        <p>{t('adaptText')}</p>
      </details>

      <Why {...p} id={id} />

      {/* Supplementary external learning resources */}
      {resources.length > 0 && (
        <div className="mt-3 border-t border-line pt-3">
          <p className="text-xs font-semibold text-muted">{t('supplementaryResources')}</p>
          <div className="mt-2 grid gap-2 sm:grid-cols-2">
            {resources.map((res) => (
              <a
                key={res.id}
                href={res.url}
                target="_blank"
                rel="noopener noreferrer"
                className="flex items-start justify-between gap-2 rounded-lg border border-line bg-mist/40 p-2.5 text-xs transition-colors hover:border-pine hover:bg-white"
              >
                <div className="min-w-0">
                  <p className="font-semibold text-pine">{res.platform} · {res.title}</p>
                  <p className="mt-0.5 text-muted">{l(res.description)}</p>
                </div>
                <ExternalLink aria-hidden="true" className="mt-0.5 size-3.5 shrink-0 text-pine" />
              </a>
            ))}
          </div>
        </div>
      )}

      <div className="mt-4 flex flex-wrap items-center gap-2 border-t border-line pt-3">
        <button className={btn} aria-pressed={d?.state === 'accepted'} onClick={() => decide({ state: 'accepted', text: d?.text, level })}>✓ {t('accept')}</button>
        <button className={ghost} onClick={() => setEditing(text)}>✎ {t('edit')}</button>
        <button className={ghost} aria-pressed={d?.state === 'rejected'} onClick={() => decide({ state: 'rejected' })}>✕ {t('rejectB')}</button>
        {d && <><strong className="text-sm" role="status">{t(d.state)}</strong><button className="cursor-pointer text-sm underline" onClick={() => decide()}>{t('undo')}</button></>}
      </div>
    </Card>
  )
}

function AIRecommendations(p: P) {
  const { t, l, s, patch } = p
  const [why, setWhy] = useState('')
  const [done, setDone] = useState(false)
  const activeSpecialty = s.specialties.find((sp) => sp.id === s.activeSpecialtyId) ?? s.specialties[0]
  const relevantCount = s.vacancies.filter((v) => v.status === 'relevant').length
  const uniqueEmployers = new Set(s.vacancies.filter((v) => v.status === 'relevant').map((v) => v.employer.toLowerCase())).size
  const totalHours = s.modules.reduce((a, m) => a + m.theory + m.practice, 0)

  const coveredSkills = skills.filter((sk) => sk.covered || accepted(s.decisions).includes(sk.id))
  const improveSkills = skills.filter((sk) => !coveredSkills.includes(sk) && sk.statusHint === 'improve')
  const missingSkills = skills.filter((sk) => !coveredSkills.includes(sk) && !improveSkills.includes(sk))

  const save = () => {
    patch({
      versions: [{ id: s.versions.length + 1, who: s.session!.person, when: new Date().toLocaleString(), why: why.trim(), decisions: s.decisions }, ...s.versions],
      notifications: [
        {
          id: `n-${Date.now()}`,
          audience: 'all',
          title: [`Curriculum version v${s.versions.length + 1} approved`, `Утверждена версия программы v${s.versions.length + 1}`, `Бағдарламаның v${s.versions.length + 1} нұсқасы бекітілді`],
          body: [why.trim(), why.trim(), why.trim()],
          date: new Date().toISOString().slice(0, 10),
          read: false,
        },
        ...s.notifications,
      ],
    })
    setWhy('')
    setDone(true)
  }

  return (
    <div className="space-y-5">
      <div className="z-10 bg-mist py-2 lg:sticky lg:top-16"><Scores {...p} /></div>

      {/* Top Context: Specialty, Employer Demand, Current Curriculum */}
      <div className="grid gap-4 lg:grid-cols-3">
        <Card title={t('selectedSpecialty')}>
          <p className="text-xs font-semibold text-muted tabular-nums">{activeSpecialty.code} · {activeSpecialty.region}</p>
          <p className="mt-1 font-bold text-ink">{l(activeSpecialty.name)}</p>
          <ul className="mt-2 list-disc space-y-1 pl-4 text-xs text-muted">
            {activeSpecialty.outcomes.map((o, i) => <li key={i}>{l(o)}</li>)}
          </ul>
        </Card>

        <Card title={t('employerDemandOverview')}>
          <p className="text-2xl font-bold tabular-nums">{uniqueEmployers} {t('employers').toLowerCase()}</p>
          <p className="mt-1 text-xs text-muted tabular-nums">{relevantCount} {t('relevantVac')} · {s.employerRequirements.length} {t('skillsReqTab').toLowerCase()}</p>
          <p className="mt-3 text-xs text-muted">{reviews[0].mentor}: «{reviews[0].text}»</p>
        </Card>

        <Card title={t('currentCurriculumOverview')}>
          <p className="text-2xl font-bold tabular-nums">{s.modules.length} {t('curriculum').toLowerCase()} · {totalHours} h</p>
          <ul className="mt-2 space-y-1 text-xs text-muted">
            {s.modules.map((m) => (
              <li key={m.id} className="flex justify-between">
                <span>{l(m.name)}</span>
                <span className="tabular-nums font-medium text-ink">{m.theory + m.practice} h</span>
              </li>
            ))}
          </ul>
        </Card>
      </div>

      {/* Skills Gap Breakdown: Covered vs Needs Improvement vs Missing */}
      <Card title={t('gapAnalysis')}>
        <div className="grid gap-4 sm:grid-cols-3 text-sm">
          <div className="rounded-xl border border-line bg-mist/40 p-3.5">
            <p className="text-xs font-semibold text-emerald-700">{t('covered')} ({coveredSkills.length})</p>
            <ul className="mt-2 space-y-1 text-xs">
              {coveredSkills.map((sk) => <li key={sk.id} className="font-medium text-ink">✓ {l(sk.name)}</li>)}
            </ul>
          </div>
          <div className="rounded-xl border border-line bg-mist/40 p-3.5">
            <p className="text-xs font-semibold text-amber-700">{t('needsImprovement')} ({improveSkills.length})</p>
            <ul className="mt-2 space-y-1 text-xs">
              {improveSkills.length ? improveSkills.map((sk) => <li key={sk.id} className="font-medium text-ink">• {l(sk.name)}</li>) : <li className="text-muted">—</li>}
            </ul>
          </div>
          <div className="rounded-xl border border-line bg-mist/40 p-3.5">
            <p className="text-xs font-semibold text-red-700">{t('missingLabel')} ({missingSkills.length})</p>
            <ul className="mt-2 space-y-1 text-xs">
              {missingSkills.length ? missingSkills.map((sk) => <li key={sk.id} className="font-medium text-ink">! {l(sk.name)}</li>) : <li className="text-muted">—</li>}
            </ul>
          </div>
        </div>
      </Card>

      {/* Recommendations Chain */}
      {Object.keys(suggestions).map((id) => <RecommendationCard key={id} {...p} id={id} />)}

      {/* Save Approved Version */}
      <Card>
        <Field label={t('why2')}><textarea className={input} rows={2} value={why} onChange={(e) => { setWhy(e.target.value); setDone(false) }} /></Field>
        <button className={`${btn} mt-3`} disabled={!why.trim() || !accepted(s.decisions).length} onClick={save}>{t('saveVersion')}</button>
        {done && <p role="status" className="mt-2 text-sm font-semibold">✓ {t('saved')}</p>}
      </Card>
    </div>
  )
}

function PracticalTasks({ t, l, s, patch }: P) {
  const addTask = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault()
    const f = new FormData(e.currentTarget)
    const get = (k: string) => String(f.get(k) ?? '').trim()
    const title = get('title')
    const taskText = get('taskText')
    const outcome = get('outcome')
    const skillId = get('skillId')
    const sk = skillOf(skillId)
    const nextTask: PracticalAssignment = {
      id: `pt-${Date.now()}`,
      skillId,
      moduleId: sk.module,
      title: [title, title, title],
      taskText: [taskText, taskText, taskText],
      tools: get('tools'),
      durationHours: Math.max(1, Number(get('hours')) || 2),
      expectedOutcome: [outcome, outcome, outcome],
      approved: true,
    }
    patch({ practicalTasks: [nextTask, ...s.practicalTasks] })
    e.currentTarget.reset()
  }

  const toggleApprove = (id: string) => {
    patch({
      practicalTasks: s.practicalTasks.map((pt) => (pt.id === id ? { ...pt, approved: !pt.approved } : pt)),
    })
  }

  return (
    <div className="space-y-5">
      <div className="grid gap-4 md:grid-cols-2">
        {s.practicalTasks.map((pt) => {
          const sk = skillOf(pt.skillId)
          const mod = s.modules.find((m) => m.id === pt.moduleId)
          return (
            <Card key={pt.id}>
              <div className="flex items-start justify-between gap-2">
                <div>
                  <p className="text-xs font-medium text-muted">
                    {mod ? l(mod.name) : ''} · {l(sk.name)} · {pt.durationHours} h
                  </p>
                  <h2 className="mt-1 font-bold text-ink">{l(pt.title)}</h2>
                </div>
                <button
                  type="button"
                  onClick={() => toggleApprove(pt.id)}
                  className={pt.approved ? btn : ghost}
                >
                  {pt.approved ? `✓ ${t('approvedLabel')}` : t('approveTask')}
                </button>
              </div>
              <p className="mt-3 text-sm text-ink">{l(pt.taskText)}</p>
              <p className="mt-2 text-xs text-muted"><strong>{t('toolsTech').split(' (')[0]}:</strong> {pt.tools}</p>
              <p className="mt-1 text-xs text-muted"><strong>{t('expectedOutcomeLabel')}:</strong> {l(pt.expectedOutcome)}</p>
            </Card>
          )
        })}
      </div>

      <Card title={t('addPracticalTask')}>
        <form onSubmit={addTask} className="grid gap-3 text-sm sm:grid-cols-2">
          <Field label={t('skill')}>
            <select name="skillId" className={input}>
              {skills.map((sk) => <option key={sk.id} value={sk.id}>{l(sk.name)}</option>)}
            </select>
          </Field>
          <Field label={t('hours')}><input name="hours" type="number" min={1} defaultValue={4} className={input} /></Field>
          <Field label={t('practicalTaskLabel')}><input name="title" required className={input} /></Field>
          <Field label={t('toolsTech')}><input name="tools" required className={input} /></Field>
          <div className="sm:col-span-2">
            <Field label={t('task')}><textarea name="taskText" required rows={2} className={input} /></Field>
          </div>
          <div className="sm:col-span-2">
            <Field label={t('expectedOutcomeLabel')}><input name="outcome" required className={input} /></Field>
          </div>
          <div className="sm:col-span-2">
            <button className={btn}>{t('addPracticalTask')}</button>
          </div>
        </form>
      </Card>
    </div>
  )
}

function CompanyPartners({ t, l, s }: P) {
  const partnerNames = [...new Set([
    ...s.vacancies.filter((v) => v.status === 'relevant').map((v) => v.employer),
    ...s.employerRequirements.map((e) => e.company),
  ])]

  return (
    <Card title={`${t('partners')} (${partnerNames.length})`}>
      <Table head={[t('employer'), t('jobRoles'), t('technicalSkills'), t('toolsTech'), t('practicalTaskLabel')]}>
        {partnerNames.map((name) => {
          const vs = s.vacancies.filter((v) => v.employer === name && v.status === 'relevant')
          const reqs = s.employerRequirements.filter((r) => r.company === name)
          const roles = [...new Set([...vs.map((v) => v.title), ...reqs.map((r) => r.position)])]
          const techIds = [...new Set([...vs.flatMap((v) => v.skills), ...reqs.flatMap((r) => r.technicalSkills)])]
          const tools = [...new Set(reqs.flatMap((r) => r.tools))]
          return (
            <tr key={name}>
              <td className="font-semibold text-ink">{name}</td>
              <td>{roles.join(', ') || '—'}</td>
              <td>{techIds.map((id) => (skills.find((x) => x.id === id) ? l(skillOf(id).name) : id)).join(', ') || '—'}</td>
              <td className="text-xs">{tools.join(', ') || '—'}</td>
              <td className="text-xs">{reqs[0]?.practicalTask ?? '—'}</td>
            </tr>
          )
        })}
      </Table>
    </Card>
  )
}

function Reports({ t, l, s, patch }: P) {
  const [pick, setPick] = useState<number[]>([])
  const toggle = (id: number) => setPick(pick.includes(id) ? pick.filter((x) => x !== id) : [...pick.slice(-1), id])
  const what = (d: Record<string, Decision>) => accepted(d).map((k) => d[k].text ?? l(suggestions[k].add))
  const [a, b] = pick.map((id) => s.versions.find((v) => v.id === id)!)
  const maxModuleHours = Math.max(1, ...s.modules.map((m) => m.theory + m.practice))

  return (
    <div className="space-y-5">
      <Scores {...p_or_props(t, l, s, patch)} />

      <div className="grid gap-5 lg:grid-cols-2">
        <Card title={t('moduleHoursChart')}>
          <div className="space-y-3 text-sm tabular-nums">
            {s.modules.map((m) => {
              const theoryPct = Math.round((m.theory / maxModuleHours) * 100)
              const practicePct = Math.round((m.practice / maxModuleHours) * 100)
              return (
                <div key={m.id}>
                  <div className="flex justify-between text-xs">
                    <span className="font-medium text-ink">{l(m.name)}</span>
                    <span className="text-muted">{m.theory}h theory · {m.practice}h practice</span>
                  </div>
                  <div aria-hidden="true" className="mt-1 flex h-2.5 overflow-hidden rounded-full bg-mist">
                    <div className="bg-slate-400" style={{ width: `${theoryPct}%` }} />
                    <div className="bg-pine" style={{ width: `${practicePct}%` }} />
                  </div>
                </div>
              )
            })}
          </div>
        </Card>

        <Card title={t('demandVsCoverage')}>
          <div className="space-y-3 text-sm tabular-nums">
            {skills.map((sk) => {
              const st = stability(s.vacancies, sk, tasks)
              return (
                <div key={sk.id} className="flex items-center justify-between gap-3">
                  <span className="w-44 truncate text-xs font-medium text-ink">{l(sk.name)}</span>
                  <div aria-hidden="true" className="h-2 flex-1 overflow-hidden rounded-full bg-mist">
                    <div className="h-2 rounded-full bg-pine" style={{ width: `${st.total}%` }} />
                  </div>
                  <span className="w-10 text-right text-xs font-semibold">{st.total}%</span>
                </div>
              )
            })}
          </div>
        </Card>
      </div>

      <Card title={t('history')}>
        {!s.versions.length ? (
          <p className="text-sm text-muted">{t('empty')}</p>
        ) : (
          <Table head={[t('compare'), t('who'), t('when'), t('what'), t('whyCol'), '']}>
            {s.versions.map((v) => (
              <tr key={v.id}>
                <td><input type="checkbox" aria-label={`${t('compare')} v${v.id}`} checked={pick.includes(v.id)} onChange={() => toggle(v.id)} /> v{v.id}</td>
                <td>{v.who}</td><td>{v.when}</td><td>{what(v.decisions).join('; ')}</td><td>{v.why}</td>
                <td><button className={ghost} onClick={() => patch({ decisions: v.decisions })}>{t('restore')}</button></td>
              </tr>
            ))}
          </Table>
        )}
      </Card>

      {a && b && (
        <Card title={`${t('diffOnly')}: v${a.id} ↔ v${b.id}`}>
          <ul className="text-sm">
            {what(b.decisions).filter((x) => !what(a.decisions).includes(x)).map((x) => <li key={x} className="text-green-800">+ v{b.id}: {x}</li>)}
            {what(a.decisions).filter((x) => !what(b.decisions).includes(x)).map((x) => <li key={x} className="text-red-800">− v{a.id}: {x}</li>)}
          </ul>
        </Card>
      )}
    </div>
  )
}

function p_or_props(t: P['t'], l: P['l'], s: P['s'], patch: P['patch']): P {
  return { t, l, s, patch, reset: () => {} }
}

function Notifications({ t, l, s, patch }: P) {
  const list = s.notifications.filter((n) => n.audience === 'college' || n.audience === 'all')
  const markRead = (id: string) => {
    patch({ notifications: s.notifications.map((n) => (n.id === id ? { ...n, read: true } : n)) })
  }
  return (
    <Card title={t('notifications')}>
      {list.length === 0 ? (
        <p className="text-sm text-muted">{t('empty')}</p>
      ) : (
        <ul className="divide-y divide-line text-sm">
          {list.map((n) => (
            <li key={n.id} className="flex flex-wrap items-start justify-between gap-3 py-3 first:pt-1 last:pb-1">
              <div>
                <p className={`font-semibold ${n.read ? 'text-muted' : 'text-ink'}`}>{l(n.title)}</p>
                <p className="mt-1 text-xs text-muted">{l(n.body)}</p>
                <p className="mt-1 text-xs text-muted tabular-nums">{n.date}</p>
              </div>
              {!n.read && (
                <button type="button" className={ghost} onClick={() => markRead(n.id)}>
                  {t('markRead')}
                </button>
              )}
            </li>
          ))}
        </ul>
      )}
    </Card>
  )
}

function Settings({ t, s, patch, reset }: P) {
  const [saved, setSaved] = useState(false)
  const submit = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault()
    const f = new FormData(e.currentTarget)
    const get = (k: string) => String(f.get(k) ?? '').trim()
    if (!s.session) return
    patch({
      session: {
        ...s.session,
        org: get('org') || s.session.org,
        region: get('region') || s.session.region,
        person: get('person') || s.session.person,
        email: get('email') || s.session.email,
      },
    })
    setSaved(true)
  }

  return (
    <div className="space-y-5">
      <Card title={t('settings')}>
        <form onSubmit={submit} className="grid gap-3 text-sm sm:grid-cols-2">
          <Field label={t('orgName')}><input name="org" className={input} defaultValue={s.session?.org} required /></Field>
          <Field label={t('region')}><input name="region" className={input} defaultValue={s.session?.region} required /></Field>
          <Field label={t('fullName')}><input name="person" className={input} defaultValue={s.session?.person} required /></Field>
          <Field label={t('email')}><input name="email" type="email" className={input} defaultValue={s.session?.email ?? ''} /></Field>
          <div className="flex items-center gap-3 sm:col-span-2">
            <button className={btn}>{t('save')}</button>
            {saved && <span role="status" className="text-sm font-semibold text-emerald-700">✓ {t('save')}</span>}
          </div>
        </form>
      </Card>

      <Card>
        <p className="text-sm text-muted">{t('backendReadyNote')}</p>
        <button type="button" onClick={reset} className={`${ghost} mt-3`}>
          {t('reset')}
        </button>
      </Card>
    </div>
  )
}

export const collegePages = {
  overview: Overview,
  specialties: Specialties,
  curriculum: Curriculum,
  insights: EmployerInsights,
  changeHistory: ChangeHistory,
  gapAnalysis: GapAnalysis,
  recommendations: AIRecommendations,
  practicalTasks: PracticalTasks,
  partners: CompanyPartners,
  reports: Reports,
  notifications: Notifications,
  settings: Settings,
}
