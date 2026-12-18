import { useState, type ButtonHTMLAttributes, type ReactNode } from 'react'

export function Button({ variant = 'solid', className = '', ...props }: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: 'solid' | 'outline' }) {
  const look =
    variant === 'solid'
      ? 'bg-pine text-white hover:bg-pine-dark'
      : 'border border-line bg-white text-ink hover:border-pine'
  return <button type="button" className={`inline-flex cursor-pointer items-center justify-center gap-2 rounded-full px-5 py-2.5 text-sm font-semibold transition-colors ${look} ${className}`} {...props} />
}

export function Heading({ title, text }: { title: string; text: string }) {
  return (
    <div className="mx-auto mb-10 max-w-2xl text-center">
      <h2 className="text-2xl font-bold tracking-tight sm:text-3xl">{title}</h2>
      <p className="mt-3 text-muted">{text}</p>
    </div>
  )
}

export function Container({ children, className = '' }: { children: ReactNode; className?: string }) {
  return <div className={`mx-auto w-full max-w-6xl px-5 ${className}`}>{children}</div>
}

export function Logo() {
  const [missing, setMissing] = useState(false)
  return (
    <a href="#home" className="flex shrink-0 items-center gap-2 whitespace-nowrap" aria-label="SkillSync">
      {!missing ? (
        <img
          src="/assets/aistudio/________SkillSync___________________________1__802658aa.png"
          alt="SkillSync — Where Education Meets Industry"
          onError={() => setMissing(true)}
          className="h-[6.25rem] w-auto max-w-[460px] object-contain"
        />
      ) : (
        <span className="inline-flex items-center gap-2 text-xl font-bold tracking-tight text-ink">
          <svg viewBox="0 0 28 28" aria-hidden="true" className="size-8 shrink-0">
            <rect width="28" height="28" rx="8" fill="#24443a" />
            <path d="M8.5 14.5l3.5 3.5 7.5-8" stroke="#dfe9dc" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round" fill="none" />
          </svg>
          <span>SkillSync</span>
        </span>
      )}
    </a>
  )
}
