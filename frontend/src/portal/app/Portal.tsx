import { useEffect, useState, type ComponentType } from 'react'
import {
  BarChart3,
  Bell,
  BookOpen,
  Briefcase,
  Building2,
  ClipboardList,
  Compass,
  FileCheck2,
  Check,
  LayoutDashboard,
  Layers,
  Lock,
  Menu,
  Settings,
  Sparkles,
  Target,
  UserCheck,
  History,
  Wrench,
  X,
} from 'lucide-react'
import { languages, type Lang } from '../i18n'
import { Logo } from '../components/ui'
import Auth from './Auth'
import { collegePages } from './College'
import { companyPages } from './Company'
import { suggestions } from './data'
import { ghost, translator, type K, type Tr } from './kit'
import { useStore, type Store } from './store'
import MethodologistWorkflow from './MethodologistWorkflow'
import { workflowText, type WorkflowPhrase } from './workflow-copy'

type Props = { route: string; lang: Lang; setLang: (l: Lang) => void; size: number; setSize: (n: number) => void }

const navIcons: Record<string, ComponentType<{ className?: string }>> = {
  overview: LayoutDashboard,
  specialties: Layers,
  curriculum: BookOpen,
  insights: Briefcase,
  changeHistory: History,
  gapAnalysis: Target,
  recommendations: Sparkles,
  practicalTasks: Wrench,
  partners: Building2,
  reports: BarChart3,
  notifications: Bell,
  settings: Settings,
  skillsReqTab: Compass,
  jobRoles: ClipboardList,
  practicalExpectations: FileCheck2,
  profile: UserCheck,
}

export default function Portal({ route, lang, setLang, size, setSize }: Props) {
  const store = useStore()
  const [mobileNav, setMobileNav] = useState(false)
  const { s, patch, reset } = store
  const tr = translator(lang)
  const { t } = tr
  const w = (phrase: WorkflowPhrase) => workflowText(lang, phrase)
  const [, area, page] = route.split('/')
  const auth = area === 'login' || area === 'register'
  const session = s.session

  useEffect(() => { window.scrollTo(0, 0) }, [route])
  useEffect(() => {
    if (!auth && (area === 'college' || area === 'company') && !session) location.hash = '#/login/college'
  }, [auth, area, session])
  if (!auth && (area === 'college' || area === 'company') && !session) return null

  const pages: Record<string, ComponentType<Tr & Store>> = area === 'company' ? companyPages : collegePages
  const current = page in pages ? page : Object.keys(pages)[0]
  const Page = pages[current]

  const pendingRecs = Object.keys(suggestions).filter((k) => !s.decisions[k]).length
  const unreadNotifs = s.notifications.filter(
    (n) => (n.audience === area || n.audience === 'all') && !n.read,
  ).length

  return (
    <div className="min-h-screen bg-mist">
      {area === 'college' && !auth ? (
        <header className="sticky top-0 z-40 flex h-16 items-center justify-between gap-2 border-b border-line bg-white px-4">
          <Logo />
          <div className="flex items-center gap-2 text-sm">
            <div role="group" aria-label={t('languagesT')} className="flex rounded-full border border-line p-0.5 text-xs font-semibold">
              {languages.map((x) => <button key={x.code} aria-pressed={lang === x.code} onClick={() => setLang(x.code)} className={`cursor-pointer rounded-full px-2 py-1 ${lang === x.code ? 'bg-pine text-white underline' : 'text-muted'}`}>{x.label}</button>)}
            </div>
            <button className={ghost} aria-label={`A ${size}%`} onClick={() => setSize(size >= 125 ? 100 : size + 12.5)}>AA</button>
            <button className={ghost} onClick={() => { patch({ session: null }); location.hash = '#home' }}>{t('logout')}</button>
          </div>
        </header>
      ) : (
        <header className="sticky top-0 z-20 flex h-16 items-center justify-between gap-2 border-b border-line bg-white px-4">
          <Logo />
          <div className="flex items-center gap-2 text-sm">
            <div role="group" aria-label={t('languagesT')} className="flex rounded-full border border-line p-0.5 text-xs font-semibold">
              {languages.map((x) => <button key={x.code} aria-pressed={lang === x.code} onClick={() => setLang(x.code)} className={`cursor-pointer rounded-full px-2 py-1 ${lang === x.code ? 'bg-pine text-white underline' : ''}`}>{x.label}</button>)}
            </div>
            <button className={ghost} aria-label={`A ${size}%`} onClick={() => setSize(size >= 125 ? 100 : size + 12.5)}>AA</button>
            {!auth && <button className={ghost} onClick={() => { patch({ session: null }); location.hash = '#home' }}>{t('logout')}</button>}
          </div>
        </header>
      )}
      {auth ? (
        <main>
          <Auth
            key={route}
            {...tr}
            mode={area as 'login' | 'register'}
            initialRole={page === 'company' ? 'company' : 'college'}
            accounts={s.accounts}
            signIn={(v) => patch({ session: v, accounts: v.email ? { ...s.accounts, [`${v.role}:${v.email}`]: v } : s.accounts, profile: v.role === 'company' ? { ...s.profile, name: v.org, contact: v.person } : s.profile })}
          />
          <a href="#home" className="block pb-8 text-center text-sm underline">{t('site')}</a>
        </main>
      ) : area === 'college' ? (
        (() => {
          const workflowMatch = page?.match(/^workflow-(\d)$/)
          const workflowStep = workflowMatch ? Number(workflowMatch[1]) : 1
          const steps = [
            ['Set up', 'Region, specialty, language'],
            ['Upload syllabus', 'Parse and confirm the draft'],
            ['Collect demand', 'Vacancies, mentors, requests'],
            ['Analyse', 'Gaps and stability'],
            ['Understand change', 'Verified evidence'],
            ['Decide', 'Accept, edit, or reject'],
            ['Approve', 'Version and final text'],
            ['Export', 'Documents and practice tasks'],
          ] as const
          const initials = (session?.person || 'Aigul Nurpeisova').split(/\s+/).map((part) => part[0]).join('').slice(0, 2).toUpperCase()

          return (
            <div className="min-h-screen lg:flex">
              {mobileNav && (
                <button type="button" aria-label={w('Close navigation')} className="fixed inset-0 z-40 bg-ink/30 lg:hidden" onClick={() => setMobileNav(false)} />
              )}
              <aside className={`fixed inset-y-0 left-0 z-50 flex w-80 flex-col justify-between border-r border-line bg-white transition-transform duration-200 lg:sticky lg:top-16 lg:h-[calc(100vh-4rem)] lg:translate-x-0 ${mobileNav ? 'translate-x-0' : '-translate-x-full'}`}>
                <div className="flex flex-col gap-7 p-6">
                  <div className="flex items-center justify-between">
                    <div className="text-sm font-bold text-ink">{w('Curriculum update flow')}</div>
                    <button type="button" className="rounded-lg p-1.5 text-muted hover:bg-mist lg:hidden" aria-label={w('Close navigation')} onClick={() => setMobileNav(false)}><X className="size-5" /></button>
                  </div>
                  <nav aria-label={w('Curriculum update steps')} className="flex flex-col gap-1.5">
                    {steps.map(([label, detail], index) => {
                      const step = index + 1
                      const active = step === workflowStep
                      const done = step < workflowStep
                      const locked = step > workflowStep
                      return (
                        <a
                          key={label}
                          href={locked ? undefined : `#/college/workflow-${step}`}
                          aria-current={active ? 'step' : undefined}
                          aria-disabled={locked}
                          onClick={(event) => { if (locked) event.preventDefault(); setMobileNav(false) }}
                          className={`flex items-center gap-3 rounded-xl border px-3 py-2.5 ${active ? 'border-pine/30 bg-sage/70' : locked ? 'cursor-not-allowed border-transparent opacity-70' : 'border-transparent hover:bg-mist'}`}
                        >
                          <span className={`flex size-7 shrink-0 items-center justify-center rounded-full text-xs font-bold ${active ? 'bg-pine text-white' : done ? 'bg-sage text-pine' : 'bg-mist text-muted'}`}>
                            {done ? <Check className="size-4" /> : locked ? <Lock className="size-3.5" /> : step}
                          </span>
                          <span className="min-w-0"><span className={`block truncate text-sm ${active ? 'font-semibold text-pine' : 'font-medium text-ink'}`}>{step}. {w(label)}</span><span className="mt-0.5 block truncate text-xs text-muted">{w(detail)}</span></span>
                        </a>
                      )
                    })}
                  </nav>
                </div>
                <div className="flex items-center gap-3 border-t border-line p-5">
                  <span className="flex size-9 shrink-0 items-center justify-center rounded-full border border-pine/20 bg-sage text-xs font-bold text-pine">{initials}</span>
                  <div className="min-w-0"><p className="truncate text-sm font-semibold">{session?.person}</p><p className="truncate text-xs text-muted">{w('College Methodologist')}</p></div>
                </div>
              </aside>
              <div className="min-w-0 flex-1">
                <button type="button" className="fixed left-3 top-20 z-30 rounded-lg border border-line bg-white p-2 text-muted shadow-sm lg:hidden" aria-label={w('Open navigation')} onClick={() => setMobileNav(true)}><Menu className="size-5" /></button>
                {workflowMatch
                  ? <MethodologistWorkflow {...store} step={workflowStep} lang={lang} />
                  : (
                    <main className="mx-auto flex w-full max-w-6xl flex-col gap-4 p-5 sm:p-8">
                      <div><h1 className="text-2xl font-bold">{t(current as K)}</h1><p className="text-sm text-muted">{session!.org} · {session!.region} · {session!.specialty} · {t('sample')}</p></div>
                      <Page key={current} {...tr} {...store} />
                    </main>
                  )}
              </div>
            </div>
          )
        })()
      ) : (
        <div className="mx-auto flex max-w-7xl flex-col gap-5 p-4 lg:flex-row">
          <nav className="flex shrink-0 gap-1 overflow-x-auto lg:w-64 lg:flex-col lg:self-start">
            {Object.keys(pages).map((k) => {
              const Icon = navIcons[k]
              const active = k === current
              const badge =
                area === 'college' && k === 'recommendations' && pendingRecs > 0
                  ? pendingRecs
                  : k === 'notifications' && unreadNotifs > 0
                    ? unreadNotifs
                    : 0
              return (
                <a
                  key={k}
                  href={`#/${area}/${k}`}
                  aria-current={active ? 'page' : undefined}
                  className={`flex items-center justify-between gap-2 whitespace-nowrap rounded-xl px-3 py-2 text-sm font-medium transition-colors ${active ? 'bg-pine text-white' : 'text-ink hover:bg-white'}`}
                >
                  <span className="flex items-center gap-2.5 truncate">
                    {Icon && <Icon aria-hidden="true" className={`size-4 shrink-0 ${active ? 'text-white' : 'text-muted'}`} />}
                    <span className="truncate">{t(k as K)}</span>
                  </span>
                  {badge > 0 && (
                    <span className={`text-xs font-semibold tabular-nums ${active ? 'text-sage' : 'text-muted'}`}>
                      {badge}
                    </span>
                  )}
                </a>
              )
            })}
            {area === 'college' && (
              <button onClick={reset} className="mt-2 cursor-pointer whitespace-nowrap px-3 py-2 text-left text-xs text-muted underline hover:text-ink">
                {t('reset')}
              </button>
            )}
          </nav>
          <main className="flex min-w-0 flex-1 flex-col gap-4">
            <div>
              <h1 className="text-2xl font-bold">{t(current as K)}</h1>
              <p className="text-sm text-muted">
                {session!.org} · {area === 'college' && `${session!.region} · ${session!.specialty} · `}{t('sample')}
              </p>
            </div>
            <Page key={current} {...tr} {...store} />
          </main>
        </div>
      )}
    </div>
  )
}
