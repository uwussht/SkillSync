import { useState, type FormEvent, type ReactNode } from 'react'
import type { Session } from './store'
import { Field, btn, ghost, input, type K, type Tr } from './kit'

type Props = Tr & { mode: 'login' | 'register'; signIn: (s: Session) => void; initialRole: Session['role']; accounts: Record<string, Session> }

export default function Auth({ t, mode, signIn, initialRole, accounts }: Props) {
  const [role, setRole] = useState<Session['role']>(initialRole)
  const [error, setError] = useState('')
  const reg = mode === 'register'

  const enter = (org: string, person: string, region = 'Atyrau', city = 'Atyrau', specialty = '', extra: Partial<Session> = {}) => {
    signIn({ role, org, person, region, city, specialty, ...extra })
    location.hash = role === 'college' ? '#/college/curriculum' : '#/company/overview'
  }
  const demo = () => (role === 'college' ? enter('Atyrau Polytechnic (sample)', 'Demo Methodist', 'Atyrau Region', 'Atyrau') : enter('Ural Automation', 'Demo Contact'))
  const submit = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault()
    const f = new FormData(e.currentTarget)
    const get = (k: string) => String(f.get(k) ?? '').trim()
    const email = get('email').toLowerCase()
    const old = reg ? undefined : accounts[`${role}:${email}`]
    if (old) return enter(old.org, old.person, get('region') || old.region, get('city') || old.city, old.specialty, { email, job: old.job })
    enter(get('org') || get('email').split('@')[1] || 'Demo', get('person') || get('email'), get('region') || undefined, get('city') || undefined, '', { email, job: role === 'college' ? (get('job') as Session['job']) || 'methodist' : undefined })
  }
  const F = (name: string, label: K, type = 'text', required = true): ReactNode => (
    <Field label={t(label)}><input className={input} name={name} type={type} required={required} minLength={type === 'password' ? 8 : undefined} /></Field>
  )
  const where = (
    <div className="grid gap-3 sm:grid-cols-2">
      <Field label={t('region')}><input className={input} name="region" defaultValue="Atyrau" required /></Field>
      <Field label={t('city')}><input className={input} name="city" defaultValue="Atyrau" required /></Field>
    </div>
  )
  const seg = (on: boolean) => `flex-1 cursor-pointer rounded-full px-3 py-1.5 text-sm font-semibold ${on ? 'bg-pine text-white underline' : ''}`

  return (
    <div className="mx-auto w-full max-w-md px-4 py-10">
      <div className="rounded-2xl border border-line bg-white p-6 shadow-sm">
        <h1 className="mb-4 text-2xl font-bold">{t(reg ? 'register' : 'login')}</h1>
        <div className="mb-4 flex rounded-full border border-line p-1">
          {(['college', 'company'] as const).map((r) => (
            <button key={r} type="button" aria-pressed={role === r} className={seg(role === r)} onClick={() => { setRole(r); setError('') }}>
              {t(r === 'college' ? 'methodologistRole' : 'companyRepRole')}
            </button>
          ))}
        </div>
        <form key={`${mode}${role}`} onSubmit={submit} className="space-y-3">
          {(
            <>
              {reg && F('org', role === 'college' ? 'orgName' : 'companyName')}
              {reg && role === 'college' && F('bin', 'bin', 'text', false)}
              {reg && role === 'company' && <>{F('field', 'field')}<Field label={t('region')}><input className={input} name="region" defaultValue="Atyrau" required /></Field><Field label={t('city')}><input className={input} name="city" defaultValue="Atyrau" required /></Field></>}
              {reg && F('person', role === 'college' ? 'fullName' : 'contact')}
              {F('email', 'email', 'email')}
              {F('password', 'password', 'password')}
              {reg && <p className="text-xs text-muted">{t('passHint')}</p>}
              {role === 'college' && where}
              {reg && role === 'college' && (
                <>
                  <Field label={t('role')}><select className={input} name="job"><option value="methodist">{t('methodist')}</option><option value="admin">{t('admin')}</option></select></Field>
                  <label className="flex gap-2 text-sm"><input type="checkbox" required />{t('confirmRole')}</label>
                </>
              )}
            </>
          )}
          {error && <p role="alert" className="text-sm font-semibold text-red-700">⚠ {error}</p>}
          <button className={`${btn} w-full`}>{t(reg ? 'register' : 'login')}</button>
          <button type="button" className={`${ghost} w-full`} onClick={demo}>{t('demo')}</button>
        </form>
        <p className="mt-4 rounded-lg bg-mist p-3 text-xs text-muted">{t('demoNote')}</p>
        <a className="mt-3 block text-center text-sm underline" href={reg ? `#/login/${role}` : `#/register/${role}`}>{t(reg ? 'haveAccount' : 'noAccount')}</a>
      </div>
    </div>
  )
}
