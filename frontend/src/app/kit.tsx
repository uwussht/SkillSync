import type { ReactNode } from 'react'
import dict from '../i18n/app.json'
import type { Lang } from '../i18n/index'
import type { L } from './data'

export type K = keyof typeof dict
export type Tr = { t: (k: K) => string; l: (v: L | string[]) => string }
export const translator = (lang: Lang): Tr => {
  const i = { en: 0, ru: 1, kk: 2 }[lang]
  return { t: (k) => dict[k][i], l: (v) => v[i] }
}
export const input = 'w-full rounded-lg border border-line bg-white px-3 py-2 text-sm'
export const btn = 'cursor-pointer rounded-full bg-pine px-4 py-2 text-sm font-semibold text-white hover:bg-pine-dark disabled:cursor-not-allowed disabled:opacity-40'
export const ghost = 'cursor-pointer rounded-full border border-line bg-white px-3 py-1.5 text-sm font-semibold hover:border-pine disabled:cursor-not-allowed disabled:opacity-40'

export function Field({ label, children }: { label: string; children: ReactNode }) {
  return <label className="block text-sm font-medium"><span className="mb-1 block">{label}</span>{children}</label>
}
export function Card({ title, children }: { title?: string; children: ReactNode }) {
  return (
    <section className="min-w-0 rounded-2xl border border-line bg-white p-5 shadow-sm">
      {title && <h2 className="mb-3 font-semibold">{title}</h2>}
      {children}
    </section>
  )
}
export function Stat({ label, value, note }: { label: string; value: ReactNode; note?: string }) {
  return (
    <div className="rounded-2xl border border-line bg-white p-5 shadow-sm">
      <p className="text-sm text-muted">{label}</p>
      <p className="mt-1 text-3xl font-bold tabular-nums">{value}</p>
      {note && <p className="mt-1 text-xs text-muted">{note}</p>}
    </div>
  )
}
export function Table({ head, children }: { head: string[]; children: ReactNode }) {
  return (
    <div className="overflow-x-auto" tabIndex={0}>
      <table className="w-full text-left text-sm tabular-nums [&_td]:border-t [&_td]:border-line [&_td]:p-2 [&_td]:align-top [&_th]:p-2 [&_th]:font-semibold">
        <thead><tr>{head.map((h) => <th key={h} scope="col">{h}</th>)}</tr></thead>
        <tbody>{children}</tbody>
      </table>
    </div>
  )
}
