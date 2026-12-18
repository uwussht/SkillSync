import { useState } from 'react'
import { Menu, X } from 'lucide-react'
import { languages, type Dict, type Lang } from '../i18n/index'
import { Button, Container, Logo } from './ui'

type Props = { t: Dict; lang: Lang; setLang: (l: Lang) => void; size: number; setSize: (n: number) => void }

export default function Header({ t, lang, setLang, size, setSize }: Props) {
  const [open, setOpen] = useState(false)
  const links = [
    ['#home', t.nav.home],
    ['#about', t.nav.about],
    ['#how', t.nav.how],
    ['#colleges', t.nav.colleges],
    ['#companies', t.nav.companies],
  ]
  return (
    <header className="sticky top-0 z-20 border-b border-line bg-white/95 backdrop-blur">
      <Container className="flex h-16 max-w-7xl items-center justify-between gap-3">
        <Logo />
        <nav className="hidden gap-5 text-sm text-muted xl:flex">
          {links.map(([href, label]) => (
            <a key={href} href={href} className="whitespace-nowrap hover:text-ink">{label}</a>
          ))}
        </nav>
        <div className="flex items-center gap-2">
          <div role="group" aria-label={t.nav.language} className="flex rounded-full border border-line p-0.5 text-xs font-semibold">
            {languages.map((l) => (
              <button key={l.code} type="button" aria-pressed={lang === l.code} onClick={() => setLang(l.code)}
                className={`cursor-pointer rounded-full px-2 py-1 ${lang === l.code ? 'bg-pine text-white underline' : 'text-muted'}`}>
                {l.label}
              </button>
            ))}
          </div>
          <button type="button" aria-label={`${t.nav.textSize}: ${size}%`} title={t.nav.textSize} onClick={() => setSize(size >= 125 ? 100 : size + 12.5)}
            className="hidden cursor-pointer rounded-full border border-line px-3 py-1 text-sm font-semibold sm:block">
            A<span className="text-base">A</span>
          </button>
          <button type="button" onClick={() => { location.hash = '#/login/college' }} className="hidden cursor-pointer whitespace-nowrap px-2 text-sm font-medium lg:block">{t.nav.signIn}</button>
          <span className="hidden sm:block"><Button className="whitespace-nowrap" onClick={() => { location.hash = '#/register/college' }}>{t.nav.start}</Button></span>
          <button type="button" className="cursor-pointer p-1 xl:hidden" aria-label={t.nav.menu} aria-expanded={open} onClick={() => setOpen(!open)}>
            {open ? <X /> : <Menu />}
          </button>
        </div>
      </Container>
      {open && (
        <nav className="border-t border-line bg-white px-5 py-3 xl:hidden">
          {links.map(([href, label]) => (
            <a key={href} href={href} onClick={() => setOpen(false)} className="block py-2">{label}</a>
          ))}
          <button type="button" onClick={() => { location.hash = '#/login/college' }} className="block cursor-pointer py-2 font-semibold">{t.nav.signIn}</button>
        </nav>
      )}
    </header>
  )
}
