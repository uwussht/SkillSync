import { useState } from 'react'
import {
  ArrowRight,
  Bell,
  BookOpen,
  Building2,
  Check,
  ClipboardCheck,
  Layers,
  Sparkles,
  Target,
  Undo2,
  Wrench,
} from 'lucide-react'
import { reviews, skills, suggestions, tasks } from './data'
import { confidence, employerCount, matchScore, readiness, stability } from './logic'
import type { Decision, Store } from './store'
import { btn, ghost, type K, type Tr } from './kit'

type Props = Tr & Store

export default function MethodologistDashboard({ t, l, s, patch }: Props) {
  const [skillFilter, setSkillFilter] = useState<'all' | 'missing' | 'covered'>('all')

  const acceptedIds = Object.keys(s.decisions).filter((k) => s.decisions[k].state === 'accepted')
  const rejectedIds = Object.keys(s.decisions).filter((k) => s.decisions[k].state === 'rejected')
  const suggestionIds = Object.keys(suggestions)
  const pendingIds = suggestionIds.filter((k) => !s.decisions[k])

  const currentMatch = matchScore(s.vacancies, [])
  const projectedMatch = matchScore(s.vacancies, acceptedIds)
  const matchDelta = projectedMatch - currentMatch

  const currentReady = readiness(tasks, s.taskStatus, [])
  const projectedReady = readiness(tasks, s.taskStatus, acceptedIds)
  const readyDelta = projectedReady - currentReady

  const relevantVacancies = s.vacancies.filter((v) => v.status === 'relevant')
  const uniqueEmployers = new Set(relevantVacancies.map((v) => v.employer.trim().toLowerCase())).size
  const totalCurriculumHours = s.modules.reduce((sum, m) => sum + m.theory + m.practice, 0)
  const activeSpecialty = s.specialties.find((sp) => sp.id === s.activeSpecialtyId) ?? s.specialties[0]
  const latestVersion = s.versions[0]

  const getSkillClassification = (sk: (typeof skills)[number]): { labelKey: K; isGap: boolean } => {
    if (acceptedIds.includes(sk.id)) return { labelKey: 'covered', isGap: false }
    const override = s.gapStatus[sk.id]?.status
    if (override) {
      if (override === 'covered') return { labelKey: 'covered', isGap: false }
      if (override === 'inPractice') return { labelKey: 'needsImprovement', isGap: true }
      return { labelKey: override as K, isGap: override === 'toAdd' }
    }
    if (sk.statusHint === 'improve') return { labelKey: 'needsImprovement', isGap: true }
    if (sk.covered) return { labelKey: 'covered', isGap: false }
    return { labelKey: 'missingLabel', isGap: true }
  }

  const sortedSkills = [...skills]
    .sort((a, b) => employerCount(s.vacancies, b.id) - employerCount(s.vacancies, a.id))
    .filter((sk) => {
      if (skillFilter === 'all') return true
      const { isGap } = getSkillClassification(sk)
      return skillFilter === 'missing' ? isGap : !isGap
    })

  const quickDecide = (id: string, decision?: Decision) => {
    const next = { ...s.decisions }
    if (decision) next[id] = decision
    else delete next[id]
    patch({ decisions: next })
  }

  const workflowSteps = [
    { label: t('wf1'), href: '#/college/insights', icon: Building2, done: relevantVacancies.length > 0 },
    { label: t('wf2'), href: '#/college/specialties', icon: Layers, done: !!activeSpecialty },
    { label: t('wf3'), href: '#/college/gapAnalysis', icon: Target, done: true },
    { label: t('wf4'), href: '#/college/gapAnalysis', icon: Target, done: true },
    { label: t('wf5'), href: '#/college/recommendations', icon: Sparkles, done: suggestionIds.length > 0 },
    { label: t('wf6'), href: '#/college/curriculum', icon: BookOpen, done: acceptedIds.length > 0 },
    { label: t('wf7'), href: '#/college/practicalTasks', icon: Wrench, done: s.practicalTasks.some((pt) => pt.approved) },
    { label: t('wf8'), href: '#/college/recommendations', icon: ClipboardCheck, done: s.versions.length > 0 },
  ]

  const unreadNotifs = s.notifications.filter((n) => (n.audience === 'college' || n.audience === 'all') && !n.read)

  return (
    <div className="space-y-5">
      {/* 1. Methodologist & Active Specialty Header */}
      {s.session && (
        <section className="rounded-2xl border border-line bg-white p-5 shadow-sm">
          <div className="flex flex-col gap-4 lg:flex-row lg:items-center lg:justify-between">
            <div className="flex items-start gap-4">
              <span
                aria-hidden="true"
                className="flex size-12 shrink-0 items-center justify-center rounded-xl bg-pine text-lg font-bold text-white"
              >
                {s.session.person.charAt(0).toUpperCase()}
              </span>
              <div className="min-w-0">
                <div className="flex flex-wrap items-baseline gap-x-2.5 gap-y-1">
                  <h2 className="text-lg font-bold text-ink">{s.session.person}</h2>
                  <span className="text-sm text-muted">
                    {t('methodologistRole')}
                    {s.session.email ? ` · ${s.session.email}` : ''}
                  </span>
                </div>
                <p className="mt-1 flex flex-wrap items-center gap-x-2 gap-y-0.5 text-sm text-muted">
                  <span className="font-medium text-ink">{s.session.org}</span>
                  <span aria-hidden="true">·</span>
                  <span>{s.session.region}</span>
                  <span aria-hidden="true">·</span>
                  <span>
                    {activeSpecialty.code} {l(activeSpecialty.name)}
                  </span>
                </p>
                <p className="mt-1.5 text-xs text-muted tabular-nums">
                  {s.modules.length} {t('curriculum').toLowerCase()} ({totalCurriculumHours} h)
                  <span aria-hidden="true"> · </span>
                  {latestVersion
                    ? `${t('latestVersion')}: v${latestVersion.id} (${latestVersion.when})`
                    : t('currentDraft')}
                </p>
              </div>
            </div>

            <div className="flex shrink-0 flex-wrap items-center gap-2">
              <a href="#/college/gapAnalysis" className={`${ghost} whitespace-nowrap`}>
                {t('gapAnalysis')}
              </a>
              <a href="#/college/recommendations" className={`${btn} inline-flex items-center gap-2 whitespace-nowrap`}>
                <Sparkles aria-hidden="true" className="size-4" />
                <span>{t('recommendations')}</span>
              </a>
            </div>
          </div>
        </section>
      )}

      {/* 2. Executive KPI Strip */}
      <section aria-live="polite" className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <div className="rounded-2xl border border-line bg-white p-5 shadow-sm">
          <div className="flex items-center justify-between gap-2">
            <p className="text-sm text-muted">{t('match')}</p>
            {matchDelta > 0 && <span className="text-xs font-semibold text-emerald-700 tabular-nums">+{matchDelta}%</span>}
          </div>
          <p className="mt-1.5 text-2xl font-bold tracking-tight tabular-nums">
            {currentMatch}% <span className="font-normal text-muted">→</span> {projectedMatch}%
          </p>
          <div aria-hidden="true" className="relative mt-3 h-2 overflow-hidden rounded-full bg-mist">
            <div className="absolute inset-y-0 left-0 rounded-full bg-sage transition-all duration-200" style={{ width: `${projectedMatch}%` }} />
            <div className="absolute inset-y-0 left-0 rounded-full bg-pine transition-all duration-200" style={{ width: `${currentMatch}%` }} />
          </div>
          <p className="mt-2 text-xs text-muted">{t('now')} → {t('projected')}</p>
        </div>

        <div className="rounded-2xl border border-line bg-white p-5 shadow-sm">
          <div className="flex items-center justify-between gap-2">
            <p className="text-sm text-muted">{t('readiness')}</p>
            {readyDelta > 0 && <span className="text-xs font-semibold text-emerald-700 tabular-nums">+{readyDelta}%</span>}
          </div>
          <p className="mt-1.5 text-2xl font-bold tracking-tight tabular-nums">
            {currentReady}% <span className="font-normal text-muted">→</span> {projectedReady}%
          </p>
          <div aria-hidden="true" className="relative mt-3 h-2 overflow-hidden rounded-full bg-mist">
            <div className="absolute inset-y-0 left-0 rounded-full bg-sage transition-all duration-200" style={{ width: `${projectedReady}%` }} />
            <div className="absolute inset-y-0 left-0 rounded-full bg-pine transition-all duration-200" style={{ width: `${currentReady}%` }} />
          </div>
          <p className="mt-2 text-xs text-muted line-clamp-1" title={t('readyNote')}>
            {tasks.length} {t('task').toLowerCase()} · {t('now')} → {t('projected')}
          </p>
        </div>

        <a
          href="#/college/insights"
          className="group block rounded-2xl border border-line bg-white p-5 shadow-sm transition-colors hover:border-pine"
        >
          <div className="flex items-center justify-between gap-2">
            <p className="text-sm text-muted">{t('employers')}</p>
            <ArrowRight aria-hidden="true" className="size-4 text-muted transition-transform group-hover:translate-x-0.5 group-hover:text-pine" />
          </div>
          <p className="mt-1.5 text-2xl font-bold tracking-tight tabular-nums">{uniqueEmployers}</p>
          <p className="mt-3 text-xs text-muted tabular-nums">
            {relevantVacancies.length} {t('relevantVac')} · {s.employerRequirements.length} {t('skillsReqTab').toLowerCase()}
          </p>
        </a>

        <a
          href="#/college/recommendations"
          className="group block rounded-2xl border border-line bg-white p-5 shadow-sm transition-colors hover:border-pine"
        >
          <div className="flex items-center justify-between gap-2">
            <p className="text-sm text-muted">{t('pending')}</p>
            <ArrowRight aria-hidden="true" className="size-4 text-muted transition-transform group-hover:translate-x-0.5 group-hover:text-pine" />
          </div>
          <p className="mt-1.5 text-2xl font-bold tracking-tight tabular-nums">{pendingIds.length}</p>
          <p className="mt-3 text-xs text-muted tabular-nums">
            {acceptedIds.length} {t('accepted').toLowerCase()} · {rejectedIds.length} {t('rejected').toLowerCase()}
          </p>
        </a>
      </section>

      {/* 3. 8-Step Curriculum Alignment Workflow */}
      <section className="rounded-2xl border border-line bg-white p-5 shadow-sm">
        <h2 className="mb-3 text-sm font-semibold text-ink">{t('workflow8Title')}</h2>
        <div className="grid gap-2.5 sm:grid-cols-2 lg:grid-cols-4">
          {workflowSteps.map((step) => {
            const Icon = step.icon
            return (
              <a
                key={step.label}
                href={step.href}
                className="group flex items-center gap-3 rounded-xl border border-line bg-mist/40 px-3 py-2.5 transition-colors hover:border-pine hover:bg-white"
              >
                <span className={`flex size-8 shrink-0 items-center justify-center rounded-lg border ${step.done ? 'border-pine bg-pine text-white' : 'border-line bg-white text-muted'}`}>
                  <Icon aria-hidden="true" className="size-4" />
                </span>
                <span className="min-w-0 truncate text-xs font-semibold text-ink group-hover:text-pine">{step.label}</span>
              </a>
            )
          })}
        </div>
      </section>

      {/* 4. Main Two-Column Analytical Workspace */}
      <div className="grid gap-5 lg:grid-cols-12">
        {/* Left: Skill Demand vs Coverage Visualization & Modules */}
        <div className="space-y-5 lg:col-span-7">
          <section className="rounded-2xl border border-line bg-white p-5 shadow-sm">
            <div className="mb-4 flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
              <h2 className="font-semibold text-ink">{t('demandVsCoverage')}</h2>
              <div role="group" aria-label={t('skill')} className="flex w-fit rounded-lg border border-line bg-mist p-0.5 text-xs font-medium">
                {([
                  ['all', 'allSkills'],
                  ['missing', 'missingSkills'],
                  ['covered', 'coveredSkills'],
                ] as const).map(([key, labelKey]) => (
                  <button
                    key={key}
                    type="button"
                    aria-pressed={skillFilter === key}
                    onClick={() => setSkillFilter(key)}
                    className={`cursor-pointer whitespace-nowrap rounded-md px-2.5 py-1 transition-colors ${
                      skillFilter === key ? 'bg-white font-semibold text-ink shadow-xs' : 'text-muted hover:text-ink'
                    }`}
                  >
                    {t(labelKey)}
                  </button>
                ))}
              </div>
            </div>

            {sortedSkills.length === 0 ? (
              <p className="py-6 text-center text-sm text-muted">{t('noMatchingSkills')}</p>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-sm tabular-nums [&_td]:border-t [&_td]:border-line [&_td]:py-2.5 [&_td]:pr-3 [&_th]:pb-2 [&_th]:pr-3 [&_th]:text-xs [&_th]:font-semibold [&_th]:text-muted">
                  <thead>
                    <tr>
                      <th scope="col">{t('skill')}</th>
                      <th scope="col">{t('demandCol')}</th>
                      <th scope="col">{t('status')}</th>
                      <th scope="col" className="min-w-36">{t('stability')}</th>
                    </tr>
                  </thead>
                  <tbody>
                    {sortedSkills.map((sk) => {
                      const stab = stability(s.vacancies, sk, tasks)
                      const conf = confidence(s.vacancies, sk)
                      const empCount = employerCount(s.vacancies, sk.id)
                      const mod = s.modules.find((m) => m.id === sk.module)
                      const cls = getSkillClassification(sk)
                      const barColor = stab.total >= 75 ? 'bg-emerald-600' : stab.total >= 50 ? 'bg-amber-500' : 'bg-red-600'
                      return (
                        <tr key={sk.id} className="hover:bg-mist/40">
                          <td className="align-top">
                            <p className="font-medium text-ink">{l(sk.name)}</p>
                            {mod && <p className="text-xs text-muted">{l(mod.name)}</p>}
                          </td>
                          <td className="align-top whitespace-nowrap">
                            <p className="font-medium text-ink">{empCount} / {uniqueEmployers}</p>
                            <p className="text-xs text-muted">{t(conf.label as K)} ({conf.total})</p>
                          </td>
                          <td className="align-top whitespace-nowrap">
                            <span className={`text-xs font-semibold ${cls.isGap ? 'text-amber-700' : 'text-emerald-700'}`}>
                              {t(cls.labelKey)}
                            </span>
                          </td>
                          <td className="align-top" title={`${t('stabilityHow')} ${stab.parts.join(' + ')}`}>
                            <div className="flex items-center justify-between gap-2 text-xs">
                              <strong className="text-ink">{stab.total}%</strong>
                              <span className="text-muted">{t(stab.total >= 75 ? 'high' : stab.total >= 50 ? 'medium' : 'low')}</span>
                            </div>
                            <div aria-hidden="true" className="mt-1.5 h-1.5 rounded-full bg-mist">
                              <div className={`h-1.5 rounded-full ${barColor}`} style={{ width: `${stab.total}%` }} />
                            </div>
                          </td>
                        </tr>
                      )
                    })}
                  </tbody>
                </table>
              </div>
            )}
            <p className="mt-3 border-t border-line pt-3 text-xs text-muted">{t('stabilityHow')}</p>
          </section>

          <section className="rounded-2xl border border-line bg-white p-5 shadow-sm">
            <div className="mb-3 flex items-center justify-between gap-2">
              <h2 className="font-semibold text-ink">{t('modulesOverview')}</h2>
              <a href="#/college/curriculum" className="whitespace-nowrap text-xs font-semibold text-pine hover:underline">
                {t('curriculum')} →
              </a>
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm tabular-nums [&_td]:border-t [&_td]:border-line [&_td]:py-2.5 [&_td]:pr-3 [&_th]:pb-2 [&_th]:pr-3 [&_th]:text-xs [&_th]:font-semibold [&_th]:text-muted">
                <thead>
                  <tr>
                    <th scope="col">{t('moduleCol')}</th>
                    <th scope="col">{t('theory')}</th>
                    <th scope="col">{t('practice')}</th>
                    <th scope="col">{t('totalHours')}</th>
                  </tr>
                </thead>
                <tbody>
                  {s.modules.map((m) => (
                    <tr key={m.id} className="hover:bg-mist/40">
                      <td className="font-medium text-ink">{l(m.name)}</td>
                      <td>{m.theory} h</td>
                      <td>{m.practice} h</td>
                      <td className="font-semibold">{m.theory + m.practice} h</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
        </div>

        {/* Right: Quick AI Recommendations, Notifications & Recent Employer Submissions */}
        <div className="space-y-5 lg:col-span-5">
          <section className="rounded-2xl border border-line bg-white p-5 shadow-sm">
            <div className="mb-3 flex items-center justify-between gap-2">
              <h2 className="font-semibold text-ink">{t('recommendations')}</h2>
              <a href="#/college/recommendations" className="whitespace-nowrap text-xs font-semibold text-pine hover:underline">
                {t('reviewAll')} →
              </a>
            </div>
            <ul className="divide-y divide-line text-sm">
              {suggestionIds.map((id) => {
                const sk = skills.find((x) => x.id === id)!
                const mod = s.modules.find((m) => m.id === sk.module)!
                const sug = suggestions[id]
                const d = s.decisions[id]
                return (
                  <li key={id} className="py-3 first:pt-1 last:pb-1">
                    <div className="flex items-start justify-between gap-2">
                      <div className="min-w-0">
                        <p className="text-xs text-muted">{l(mod.name)}</p>
                        <p className="font-semibold text-ink">{l(sk.name)}</p>
                        <p className="mt-0.5 text-xs text-muted">→ {d?.text ?? l(sug.add)}</p>
                      </div>
                      <div className="shrink-0">
                        {d ? (
                          <div className="flex items-center gap-2">
                            <span className={`text-xs font-semibold ${d.state === 'accepted' ? 'text-emerald-700' : 'text-red-700'}`}>
                              {t(d.state)}
                            </span>
                            <button
                              type="button"
                              title={t('undo')}
                              onClick={() => quickDecide(id)}
                              className="cursor-pointer rounded-md p-1 text-muted hover:bg-mist hover:text-ink"
                              aria-label={`${t('undo')}: ${l(sk.name)}`}
                            >
                              <Undo2 className="size-3.5" />
                            </button>
                          </div>
                        ) : (
                          <button
                            type="button"
                            onClick={() => quickDecide(id, { state: 'accepted', level: 'Middle' })}
                            className="inline-flex cursor-pointer items-center gap-1 whitespace-nowrap rounded-full border border-line bg-white px-2.5 py-1 text-xs font-semibold text-pine transition-colors hover:border-pine hover:bg-mist"
                          >
                            <Check className="size-3.5" />
                            <span>{t('accept')}</span>
                          </button>
                        )}
                      </div>
                    </div>
                  </li>
                )
              })}
            </ul>
          </section>

          <section className="rounded-2xl border border-line bg-white p-5 shadow-sm">
            <div className="mb-3 flex items-center justify-between gap-2">
              <h2 className="flex items-center gap-2 font-semibold text-ink">
                <Bell aria-hidden="true" className="size-4 text-pine" />
                <span>{t('notifications')}</span>
                {unreadNotifs.length > 0 && <span className="text-xs text-muted tabular-nums">({unreadNotifs.length})</span>}
              </h2>
              <a href="#/college/notifications" className="whitespace-nowrap text-xs font-semibold text-pine hover:underline">
                {t('notifications')} →
              </a>
            </div>
            <ul className="divide-y divide-line text-xs">
              {s.notifications
                .filter((n) => n.audience === 'college' || n.audience === 'all')
                .slice(0, 3)
                .map((n) => (
                  <li key={n.id} className="py-2.5 first:pt-1 last:pb-1">
                    <p className={`font-semibold ${n.read ? 'text-muted' : 'text-ink'}`}>{l(n.title)}</p>
                    <p className="mt-0.5 text-muted">{l(n.body)}</p>
                  </li>
                ))}
            </ul>
          </section>

          <section className="rounded-2xl border border-line bg-white p-5 shadow-sm">
            <div className="mb-3 flex items-center justify-between gap-2">
              <h2 className="font-semibold text-ink">{t('partners')}</h2>
              <a href="#/college/partners" className="whitespace-nowrap text-xs font-semibold text-pine hover:underline">
                {t('partners')} →
              </a>
            </div>
            <ul className="divide-y divide-line text-xs">
              {s.employerRequirements.slice(0, 3).map((er) => (
                <li key={er.id} className="py-2.5 first:pt-1 last:pb-1">
                  <p className="font-semibold text-ink">{er.company} · {er.position}</p>
                  <p className="mt-0.5 text-muted">{er.tools.join(', ')}</p>
                </li>
              ))}
            </ul>
            <p className="mt-3 border-t border-line pt-2 text-xs text-muted">
              {reviews[0].mentor}: «{reviews[0].text}»
            </p>
          </section>
        </div>
      </div>
    </div>
  )
}
