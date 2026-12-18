import { useEffect, type ComponentType } from 'react'
import {
  BarChart3,
  Bell,
  BookOpen,
  Briefcase,
  Building2,
  ClipboardList,
  Compass,
  FileCheck2,
  LayoutDashboard,
  Layers,
  Settings,
  Sparkles,
  Target,
  UserCheck,
  History,
  Wrench,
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
  const { s, patch, reset } = store
  const tr = translator(lang)
  const { t } = tr
  const [, area, page] = route.split('/')
  const auth = area === 'login' || area === 'register'
  const session = s.session ?? (area === 'college'
    ? { role: 'college' as const, org: 'College', person: 'College Methodologist', region: 'Atyrau', specialty: '', job: 'methodist' as const }
    : null)

  useEffect(() => { window.scrollTo(0, 0) }, [route])
  useEffect(() => {
    if (!auth && area === 'company' && !session) location.hash = '#/login/company'
  }, [auth, area, session])
  if (!auth && area === 'company' && !session) return null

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
        <header className="sticky top-0 z-40 border-b border-line bg-white/95 backdrop-blur">
          <div className="mx-auto flex h-16 max-w-7xl items-center justify-between gap-3 px-4">
          <Logo />
          <nav aria-label="College sections" className="flex gap-2">
            {[
              ['insights', 'Вакансии'],
              ['curriculum', 'Учебная программа'],
              ['changeHistory', 'История версий'],
            ].map(([key, label]) => {
              const active = key === 'insights'
                ? page === 'insights'
                : key === 'curriculum'
                  ? page === 'curriculum' || page?.startsWith('workflow-')
                  : page === 'changeHistory'
              // Nothing has been uploaded yet: send the methodist into the
              // guided wizard rather than the empty curriculum tab it leads to.
              const href = key === 'curriculum' && !s.uploadedSyllabus
                ? '#/college/workflow-1'
                : `#/college/${key}`
              return (
                <a
                  key={key}
                  href={href}
                  aria-current={active ? 'page' : undefined}
                  className={`whitespace-nowrap rounded-lg px-3 py-2 text-sm font-medium ${active ? 'bg-pine text-white' : 'text-ink hover:bg-mist'}`}
                >
                  {label}
                </a>
              )
            })}
          </nav>
          <div className="flex items-center gap-2 text-sm">
            <div role="group" aria-label="Language" className="flex rounded-full border border-line p-0.5 text-xs font-semibold">
              {languages.map((x) => <button key={x.code} aria-pressed={lang === x.code} onClick={() => setLang(x.code)} className={`cursor-pointer rounded-full px-2 py-1 ${lang === x.code ? 'bg-pine text-white underline' : 'text-muted'}`}>{x.label}</button>)}
            </div>
            <button className={ghost} aria-label={`A ${size}%`} onClick={() => setSize(size >= 125 ? 100 : size + 12.5)}>AA</button>
            <button className={ghost} onClick={() => { patch({ session: null }); location.hash = '#home' }}>{t('logout')}</button>
          </div>
          </div>
        </header>
      ) : (
        <header className="sticky top-0 z-20 flex h-16 items-center justify-between gap-2 border-b border-line bg-white px-4">
          <Logo />
          <div className="flex items-center gap-2 text-sm">
            <div role="group" aria-label="Language" className="flex rounded-full border border-line p-0.5 text-xs font-semibold">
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
          // Landing directly on the curriculum tab with nothing uploaded yet
          // (a bookmark, a refresh) should open the wizard, not a dead end.
          const inWizard = !!workflowMatch || (page === 'curriculum' && !s.uploadedSyllabus)
          const workflowStep = workflowMatch ? Number(workflowMatch[1]) : 1
          return (
            <div className="min-h-screen">
              <div className="min-w-0 flex-1">
                {inWizard
                  ? <MethodologistWorkflow {...store} step={workflowStep} />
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
