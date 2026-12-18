import { useState, type FormEvent } from 'react'
import { ArrowRight, CheckCircle2 } from 'lucide-react'
import { skills, type EmployerRequirement, type Level, type Vacancy } from './data'
import type { Store, Submission } from './store'
import { Card, Field, Stat, Table, btn, ghost, input, type K, type Tr } from './kit'

type P = Tr & Store
const today = () => new Date().toISOString().slice(0, 10)
const org = (p: P) => p.s.profile.name || p.s.session?.org || 'Company Partner'
const skillOf = (id: string) => skills.find((x) => x.id === id)
const splitList = (raw: string) =>
  raw
    .split(',')
    .map((x) => x.trim())
    .filter(Boolean)

const makeSubmission = (p: P, kind: Submission['kind'], title: string): Submission => ({
  id: Date.now(),
  kind,
  company: org(p),
  title,
  date: today(),
})

const collegeNotif = (company: string, en: string, ru: string, kk: string, bodyEn: string, bodyRu: string, bodyKk: string) => ({
  id: `n-${Date.now()}-${Math.random().toString(36).slice(2, 6)}`,
  audience: 'college' as const,
  title: [`${company}: ${en}`, `${company}: ${ru}`, `${company}: ${kk}`] as [string, string, string],
  body: [bodyEn, bodyRu, bodyKk] as [string, string, string],
  date: today(),
  read: false,
})

function Overview(p: P) {
  const { t, l, s } = p
  const company = org(p)
  const myReqs = s.employerRequirements.filter((r) => r.company === company)
  const myVacancies = s.vacancies.filter((v) => v.employer === company && v.status === 'relevant')
  const mySubs = s.submissions.filter((x) => x.company === company)
  const myPracticalCount =
    myReqs.filter((r) => r.kind === 'practical').length + mySubs.filter((x) => x.kind === 'test').length
  const summaryRows = skills.filter((k) => s.results[k.id] !== undefined)
  const unreadNotifs = s.notifications.filter((n) => (n.audience === 'company' || n.audience === 'all') && !n.read)

  return (
    <div className="space-y-5">
      <section className="rounded-2xl border border-line bg-white p-5 shadow-sm">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <p className="text-xs font-semibold uppercase tracking-wide text-pine">{t('companyRepRole')}</p>
            <h2 className="mt-1 text-xl font-bold text-ink">{company}</h2>
            <p className="mt-1 text-sm text-muted">
              {s.profile.city || s.session?.region || 'Atyrau'} · {s.profile.field || 'Industrial automation'}
              {s.profile.contact ? ` · ${s.profile.contact}` : ''}
            </p>
          </div>
          <a href="#/company/profile" className={ghost}>
            {t('profile')}
          </a>
        </div>
      </section>

      <div className="grid gap-4 sm:grid-cols-3">
        <Stat
          label={t('skillsReqTab')}
          value={myReqs.length}
          note={t('companySubmitted')}
        />
        <Stat
          label={t('jobRoles')}
          value={myVacancies.length}
          note={t('relevantVac')}
        />
        <Stat
          label={t('practicalExpectations')}
          value={myPracticalCount}
          note={t('sentList')}
        />
      </div>

      <section className="grid gap-3 md:grid-cols-3">
        {[
          { href: '#/company/skillsReqTab', title: t('skillsReqTab'), sub: `${t('technicalSkills')} · ${t('toolsTech').split(' (')[0]}` },
          { href: '#/company/jobRoles', title: t('jobRoles'), sub: `${t('kindVacancy')} · ${t('kindReview')}` },
          { href: '#/company/practicalExpectations', title: t('practicalExpectations'), sub: `${t('practicalTasksPerformed')} · ${t('kindTest')}` },
        ].map((item) => (
          <a
            key={item.href}
            href={item.href}
            className="flex items-center justify-between gap-3 rounded-2xl border border-line bg-white p-4 shadow-sm transition-colors hover:border-pine"
          >
            <div className="min-w-0">
              <p className="font-semibold text-ink">{item.title}</p>
              <p className="mt-0.5 truncate text-xs text-muted">{item.sub}</p>
            </div>
            <ArrowRight aria-hidden="true" className="size-4 shrink-0 text-pine" />
          </a>
        ))}
      </section>

      <div className="grid gap-5 lg:grid-cols-2">
        <Card title={t('sentList')}>
          {!mySubs.length && !myReqs.length ? (
            <p className="text-sm text-muted">{t('empty')}</p>
          ) : (
            <Table head={[t('date'), t('position'), t('technicalSkills'), t('status')]}>
              {myReqs.slice(0, 5).map((r) => (
                <tr key={r.id}>
                  <td className="whitespace-nowrap text-xs text-muted">{r.date}</td>
                  <td className="font-medium text-ink">{r.position}</td>
                  <td className="text-xs">
                    {r.technicalSkills.map((id) => (skillOf(id) ? l(skillOf(id)!.name) : id)).join(', ')}
                  </td>
                  <td className="text-xs font-semibold text-emerald-700">✓ {t('companySubmitted')}</td>
                </tr>
              ))}
            </Table>
          )}
        </Card>

        <Card title={t('summary')}>
          {!s.shareResults || !summaryRows.length ? (
            <p className="text-sm text-muted">{t('notShared')}</p>
          ) : (
            <Table head={[t('skill'), '%']}>
              {summaryRows.map((k) => (
                <tr key={k.id}>
                  <td>{l(k.name)}</td>
                  <td className="font-semibold">{s.results[k.id]}%</td>
                </tr>
              ))}
            </Table>
          )}
          {unreadNotifs.length > 0 && (
            <div className="mt-4 border-t border-line pt-3">
              <p className="text-xs font-semibold text-muted">{t('notifications')} ({unreadNotifs.length})</p>
              <p className="mt-1 text-sm font-medium text-ink">{l(unreadNotifs[0].title)}</p>
              <a href="#/company/notifications" className="mt-1 inline-block text-xs font-semibold text-pine underline">
                {t('notifications')}
              </a>
            </div>
          )}
        </Card>
      </div>
    </div>
  )
}

function SkillsRequirements(p: P) {
  const { t, l, s, patch } = p
  const [msg, setMsg] = useState<K | ''>('')
  const company = org(p)

  const submit = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault()
    const form = e.currentTarget
    const f = new FormData(form)
    const chosen = f.getAll('skill').map(String)
    if (!chosen.length) return setMsg('pickSkill')
    const position = String(f.get('position') ?? '').trim()
    const level = (String(f.get('level')) || 'Middle') as Level
    const soft = splitList(String(f.get('softSkills') ?? ''))
    const tools = splitList(String(f.get('tools') ?? ''))
    const competencies = String(f.get('competencies') ?? '').trim()
    const practicalTask = String(f.get('practicalTask') ?? '').trim() || competencies

    const req: EmployerRequirement = {
      id: `er-${Date.now()}`,
      company,
      date: today(),
      kind: 'skills',
      position,
      technicalSkills: chosen,
      softSkills: soft,
      tools,
      competencies,
      practicalTask,
      level,
    }

    patch({
      employerRequirements: [req, ...s.employerRequirements],
      submissions: [makeSubmission(p, 'vacancy', `${position} (${t('skillsReqTab')})`), ...s.submissions],
      notifications: [
        collegeNotif(
          company,
          `Updated skills requirements (${position})`,
          `Обновлены требования к навыкам (${position})`,
          `Дағды талаптары жаңартылды (${position})`,
          competencies,
          competencies,
          competencies,
        ),
        ...s.notifications,
      ],
    })
    setMsg('sent')
    form.reset()
  }

  return (
    <div className="space-y-5">
      <Card title={t('skillsReqTab')}>
        <form onSubmit={submit} className="space-y-4">
          <div className="grid gap-3 sm:grid-cols-2">
            <Field label={t('position')}>
              <input name="position" required className={input} placeholder="Automation Technician" />
            </Field>
            <Field label={t('level')}>
              <select name="level" defaultValue="Middle" className={input}>
                <option value="Beginner">Beginner</option>
                <option value="Middle">Middle</option>
                <option value="Senior">Senior</option>
              </select>
            </Field>
          </div>

          <fieldset>
            <legend className="mb-1.5 text-sm font-medium">{t('technicalSkills')}</legend>
            <div className="flex flex-wrap gap-3 text-sm">
              {skills.map((k) => (
                <label key={k.id} className="flex items-center gap-1.5 rounded-lg border border-line px-2.5 py-1.5">
                  <input type="checkbox" name="skill" value={k.id} />
                  <span>{l(k.name)}</span>
                </label>
              ))}
            </div>
          </fieldset>

          <div className="grid gap-3 sm:grid-cols-2">
            <Field label={t('softSkills')}>
              <input name="softSkills" className={input} placeholder="Team communication, Safety reporting" />
            </Field>
            <Field label={t('toolsTech')}>
              <input name="tools" className={input} placeholder="TIA Portal, WinCC SCADA, Modbus Poll" />
            </Field>
          </div>

          <Field label={t('expectedCompetencies')}>
            <textarea name="competencies" required rows={3} className={input} />
          </Field>

          <Field label={t('practicalTasksPerformed')}>
            <textarea name="practicalTask" rows={2} className={input} />
          </Field>

          <div className="flex flex-wrap items-center gap-3">
            <button className={btn}>{t('add')}</button>
            {msg && (
              <span role="status" className="inline-flex items-center gap-1 text-sm font-semibold text-emerald-700">
                <CheckCircle2 className="size-4" />
                {t(msg)}
              </span>
            )}
          </div>
        </form>
      </Card>

      <Card title={t('companySubmitted')}>
        <Table head={[t('employer'), t('position'), t('technicalSkills'), t('softSkills'), t('toolsTech'), t('expectedCompetencies')]}>
          {s.employerRequirements.map((er) => (
            <tr key={er.id}>
              <td className="font-semibold">
                {er.company}
                <p className="text-xs text-muted">{er.date}</p>
              </td>
              <td>
                {er.position}
                <p className="text-xs text-muted">{er.level}</p>
              </td>
              <td className="text-xs">
                {er.technicalSkills.map((id) => (skillOf(id) ? l(skillOf(id)!.name) : id)).join(', ')}
              </td>
              <td className="text-xs">{er.softSkills.join(', ') || '—'}</td>
              <td className="text-xs">{er.tools.join(', ') || '—'}</td>
              <td className="text-xs">{er.competencies}</td>
            </tr>
          ))}
        </Table>
      </Card>
    </div>
  )
}

function JobRoles(p: P) {
  const { t, l, s, patch } = p
  const [kind, setKind] = useState<'vacancy' | 'review'>('vacancy')
  const [msg, setMsg] = useState<K | ''>('')
  const company = org(p)

  const submit = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault()
    const form = e.currentTarget
    const f = new FormData(form)
    const chosen = f.getAll('skill').map(String)
    if (kind === 'vacancy' && !chosen.length) return setMsg('pickSkill')
    const title = String(f.get('position') ?? '').trim()
    const quote = String(f.get('text') ?? '').trim()
    const level = (String(f.get('level')) || 'Middle') as Level
    const tools = splitList(String(f.get('tools') ?? ''))

    const v: Vacancy = {
      id: `c${Date.now()}`,
      employer: company,
      title,
      date: today(),
      skills: chosen,
      quote,
      status: 'relevant',
    }

    const er: EmployerRequirement | null =
      kind === 'vacancy'
        ? {
            id: `er-${Date.now()}`,
            company,
            date: today(),
            kind: 'role',
            position: title,
            technicalSkills: chosen,
            softSkills: [],
            tools,
            competencies: quote,
            practicalTask: quote,
            level,
          }
        : null

    patch({
      submissions: [makeSubmission(p, kind, title), ...s.submissions],
      ...(kind === 'vacancy' ? { vacancies: [v, ...s.vacancies] } : {}),
      ...(er ? { employerRequirements: [er, ...s.employerRequirements] } : {}),
      notifications: [
        collegeNotif(
          company,
          `New ${kind === 'vacancy' ? 'job role' : 'mentor review'}: ${title}`,
          `${kind === 'vacancy' ? 'Новая должность' : 'Отзыв ментора'}: ${title}`,
          `${kind === 'vacancy' ? 'Жаңа лауазым' : 'Тәлімгер пікірі'}: ${title}`,
          quote,
          quote,
          quote,
        ),
        ...s.notifications,
      ],
    })
    setMsg('sent')
    form.reset()
  }

  const companyVacancies = s.vacancies.filter((v) => v.employer === company && v.status === 'relevant')

  return (
    <div className="space-y-5">
      <Card title={t('sendReq')}>
        <form onSubmit={submit} className="space-y-3">
          <div className="flex gap-4 text-sm">
            {(['vacancy', 'review'] as const).map((k) => (
              <label key={k} className="flex items-center gap-1.5 font-medium">
                <input type="radio" name="kind" checked={kind === k} onChange={() => setKind(k)} />
                {t(k === 'vacancy' ? 'kindVacancy' : 'kindReview')}
              </label>
            ))}
          </div>
          <div className="grid gap-3 sm:grid-cols-2">
            <Field label={t('position')}>
              <input name="position" required className={input} />
            </Field>
            <Field label={t('level')}>
              <select name="level" defaultValue="Middle" className={input}>
                <option value="Beginner">Beginner</option>
                <option value="Middle">Middle</option>
                <option value="Senior">Senior</option>
              </select>
            </Field>
          </div>
          <Field label={t('text')}>
            <textarea name="text" required rows={4} className={input} />
          </Field>
          <Field label={t('tools')}>
            <input name="tools" className={input} placeholder="Siemens S7-1200, SCADA, Modbus" />
          </Field>
          <fieldset>
            <legend className="mb-1 text-sm font-medium">{t('skillsReq')}</legend>
            <div className="flex flex-wrap gap-3 text-sm">
              {skills.map((k) => (
                <label key={k.id} className="flex items-center gap-1">
                  <input type="checkbox" name="skill" value={k.id} />
                  {l(k.name)}
                </label>
              ))}
            </div>
          </fieldset>
          <button className={btn}>{t('add')}</button>
          {msg && (
            <p role="status" className="text-sm font-semibold text-emerald-700">
              ✓ {t(msg)}
            </p>
          )}
        </form>
      </Card>

      <Card title={`${t('jobRoles')} (${companyVacancies.length})`}>
        {!companyVacancies.length ? (
          <p className="text-sm text-muted">{t('empty')}</p>
        ) : (
          <Table head={[t('date'), t('position'), t('skillsReq'), t('text')]}>
            {companyVacancies.map((v) => (
              <tr key={v.id}>
                <td className="whitespace-nowrap text-xs text-muted">{v.date}</td>
                <td className="font-semibold text-ink">{v.title}</td>
                <td className="text-xs">
                  {v.skills.map((k) => (skillOf(k) ? l(skillOf(k)!.name) : k)).join(', ') || '—'}
                </td>
                <td className="text-xs text-muted">{v.quote}</td>
              </tr>
            ))}
          </Table>
        )}
      </Card>
    </div>
  )
}

function PracticalExpectations(p: P) {
  const { t, l, s, patch } = p
  const [taskMsg, setTaskMsg] = useState<K | ''>('')
  const [testMsg, setTestMsg] = useState<K | ''>('')
  const company = org(p)

  const submitPractical = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault()
    const form = e.currentTarget
    const f = new FormData(form)
    const chosen = f.getAll('skill').map(String)
    if (!chosen.length) return setTaskMsg('pickSkill')
    const position = String(f.get('position') ?? '').trim()
    const practicalTask = String(f.get('practicalTask') ?? '').trim()
    const tools = splitList(String(f.get('tools') ?? ''))
    const level = (String(f.get('level')) || 'Middle') as Level

    const req: EmployerRequirement = {
      id: `er-p-${Date.now()}`,
      company,
      date: today(),
      kind: 'practical',
      position,
      technicalSkills: chosen,
      softSkills: [],
      tools,
      competencies: practicalTask,
      practicalTask,
      level,
    }

    patch({
      employerRequirements: [req, ...s.employerRequirements],
      submissions: [makeSubmission(p, 'review', `${position} — ${t('practicalTasksPerformed')}`), ...s.submissions],
      notifications: [
        collegeNotif(
          company,
          `Practical workplace task (${position})`,
          `Практическая задача от работодателя (${position})`,
          `Жұмыс орнындағы практикалық тапсырма (${position})`,
          practicalTask,
          practicalTask,
          practicalTask,
        ),
        ...s.notifications,
      ],
    })
    setTaskMsg('sent')
    form.reset()
  }

  const submitTest = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault()
    const form = e.currentTarget
    const f = new FormData(form)
    const tasksText = String(f.get('tasks') ?? '').trim()
    const fileObj = f.get('file') as File | null
    if (!tasksText && !fileObj?.name) return setTestMsg('needContent')
    const position = String(f.get('position') ?? '').trim()
    patch({
      submissions: [makeSubmission(p, 'test', position), ...s.submissions],
      notifications: [
        collegeNotif(
          company,
          `New employer assessment test (${position})`,
          `Загружен тест работодателя (${position})`,
          `Жұмыс беруші тесті жүктелді (${position})`,
          tasksText || fileObj?.name || position,
          tasksText || fileObj?.name || position,
          tasksText || fileObj?.name || position,
        ),
        ...s.notifications,
      ],
    })
    setTestMsg('sent')
    form.reset()
  }

  const mineSubs = s.submissions.filter((x) => x.company === company)
  const kinds = { test: 'kindTest', vacancy: 'kindVacancy', review: 'kindReview' } as const

  return (
    <div className="space-y-5">
      <div className="grid gap-5 lg:grid-cols-2">
        <Card title={t('practicalTasksPerformed')}>
          <form onSubmit={submitPractical} className="space-y-3">
            <div className="grid gap-3 sm:grid-cols-2">
              <Field label={t('position')}>
                <input name="position" required className={input} placeholder="Instrumentation Technician" />
              </Field>
              <Field label={t('level')}>
                <select name="level" defaultValue="Middle" className={input}>
                  <option value="Beginner">Beginner</option>
                  <option value="Middle">Middle</option>
                  <option value="Senior">Senior</option>
                </select>
              </Field>
            </div>
            <Field label={t('toolsTech')}>
              <input name="tools" className={input} placeholder="PLC Stand, Multimeter, SCADA Runtime" />
            </Field>
            <Field label={t('practicalTasksPerformed')}>
              <textarea name="practicalTask" required rows={3} className={input} />
            </Field>
            <fieldset>
              <legend className="mb-1 text-sm font-medium">{t('technicalSkills')}</legend>
              <div className="flex flex-wrap gap-3 text-sm">
                {skills.map((k) => (
                  <label key={k.id} className="flex items-center gap-1">
                    <input type="checkbox" name="skill" value={k.id} />
                    {l(k.name)}
                  </label>
                ))}
              </div>
            </fieldset>
            <button className={btn}>{t('add')}</button>
            {taskMsg && (
              <p role="status" className="text-sm font-semibold text-emerald-700">
                ✓ {t(taskMsg)}
              </p>
            )}
          </form>
        </Card>

        <Card title={t('sendTest')}>
          <form onSubmit={submitTest} className="space-y-3">
            <div className="grid gap-3 sm:grid-cols-2">
              <Field label={t('position')}>
                <input name="position" required className={input} />
              </Field>
              <Field label={t('date')}>
                <input name="date" type="date" required defaultValue={today()} className={input} />
              </Field>
              <Field label={t('points')}>
                <input name="points" type="number" min={0} className={input} />
              </Field>
              <Field label={t('passing')}>
                <input name="passing" type="number" min={0} className={input} />
              </Field>
            </div>
            <Field label={t('file')}>
              <input name="file" type="file" accept=".docx,.pdf,.txt" className="text-sm" />
            </Field>
            <Field label={t('tasksField')}>
              <textarea name="tasks" rows={4} className={input} />
            </Field>
            <label className="flex gap-2 text-sm font-medium">
              <input type="checkbox" required />
              {t('consent')}
            </label>
            <button className={btn}>{t('sendTest')}</button>
            {testMsg && (
              <p role="status" className="text-sm font-semibold text-emerald-700">
                ✓ {t(testMsg)}
              </p>
            )}
          </form>
        </Card>
      </div>

      <Card title={t('sentList')}>
        {!mineSubs.length ? (
          <p className="text-sm text-muted">{t('empty')}</p>
        ) : (
          <Table head={[t('date'), t('what'), t('position'), t('status')]}>
            {mineSubs.map((x) => (
              <tr key={x.id}>
                <td>{x.date}</td>
                <td>{t(kinds[x.kind])}</td>
                <td>{x.title}</td>
                <td className="font-semibold text-emerald-700">✓ {t('sent')}</td>
              </tr>
            ))}
          </Table>
        )}
      </Card>
    </div>
  )
}

function Profile({ t, l, s, patch }: P) {
  const [ok, setOk] = useState(false)
  const fields = [['name', 'companyName'], ['city', 'city'], ['field', 'field'], ['contact', 'contact']] as const
  const summaryRows = skills.filter((k) => s.results[k.id] !== undefined)

  return (
    <div className="space-y-5">
      <Card title={t('profile')}>
        <form
          className="space-y-3"
          onSubmit={(e) => {
            e.preventDefault()
            if (s.session && s.profile.name.trim()) {
              patch({ session: { ...s.session, org: s.profile.name.trim(), person: s.profile.contact || s.session.person } })
            }
            setOk(true)
          }}
        >
          <div className="grid gap-3 sm:grid-cols-2">
            {fields.map(([k, label]) => (
              <Field key={k} label={t(label)}>
                <input
                  className={input}
                  required
                  value={s.profile[k]}
                  onChange={(e) => {
                    setOk(false)
                    patch({ profile: { ...s.profile, [k]: e.target.value } })
                  }}
                />
              </Field>
            ))}
          </div>
          <div className="flex items-center gap-3">
            <button className={btn}>{t('save')}</button>
            {ok && (
              <span role="status" className="text-sm font-semibold text-emerald-700">
                ✓ {t('save')}
              </span>
            )}
          </div>
        </form>
      </Card>

      <Card title={t('summary')}>
        {!s.shareResults || !summaryRows.length ? (
          <p className="text-sm text-muted">{t('notShared')}</p>
        ) : (
          <Table head={[t('skill'), '%']}>
            {summaryRows.map((k) => (
              <tr key={k.id}>
                <td>{l(k.name)}</td>
                <td>{s.results[k.id]}%</td>
              </tr>
            ))}
          </Table>
        )}
      </Card>
    </div>
  )
}

function Notifications({ t, l, s, patch }: P) {
  const list = s.notifications.filter((n) => n.audience === 'company' || n.audience === 'all')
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

export const companyPages = {
  overview: Overview,
  skillsReqTab: SkillsRequirements,
  jobRoles: JobRoles,
  practicalExpectations: PracticalExpectations,
  profile: Profile,
  notifications: Notifications,
}
