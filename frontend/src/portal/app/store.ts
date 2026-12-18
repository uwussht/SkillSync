import { useEffect, useState } from 'react'
import * as seed from './data'
import type {
  EmployerRequirement,
  NotificationItem,
  PracticalAssignment,
  Specialty,
  Task,
  Teacher,
  Vacancy,
} from './data'

export type Session = {
  role: 'college' | 'company'
  org: string
  person: string
  region: string
  city?: string
  specialty: string
  email?: string
  job?: 'methodist' | 'admin'
}
export type Decision = { state: 'accepted' | 'rejected'; text?: string; level?: seed.Level }
export type Version = { id: number; who: string; when: string; why: string; decisions: Record<string, Decision> }
export type Submission = { id: number; kind: 'test' | 'vacancy' | 'review'; company: string; title: string; date: string }

const initial = {
  session: null as Session | null,
  accounts: {} as Record<string, Session>,
  vacancies: seed.vacancies as Vacancy[],
  modules: seed.modules,
  uploadedSyllabus: false,
  teachers: seed.teachers as Teacher[],
  assigned: {} as Record<string, string>,
  decisions: {} as Record<string, Decision>,
  gapStatus: {} as Record<string, { status: string; reason: string }>,
  taskStatus: {} as Record<number, Task['status']>,
  results: {} as Record<string, number>,
  shareResults: false,
  versions: [] as Version[],
  submissions: [] as Submission[],
  profile: { name: '', city: 'Atyrau', field: 'Industrial automation', contact: '' },
  specialties: seed.specialties as Specialty[],
  activeSpecialtyId: 'sp-ia',
  employerRequirements: seed.initialEmployerRequirements as EmployerRequirement[],
  practicalTasks: seed.initialPracticalTasks as PracticalAssignment[],
  notifications: seed.initialNotifications as NotificationItem[],
}
export type State = typeof initial

// Demo storage: the browser only. Passwords are never saved.
export function useStore() {
  const [s, set] = useState<State>(() => {
    try {
      const raw = localStorage.getItem('skillsync')
      if (raw) {
        const parsed = JSON.parse(raw)
        const session =
          parsed?.session && (parsed.session.role === 'college' || parsed.session.role === 'company')
            ? parsed.session
            : null
        const uploadedSyllabus = parsed?.uploadedSyllabus === true
        return {
          ...initial,
          ...parsed,
          session,
          uploadedSyllabus,
          modules: uploadedSyllabus && Array.isArray(parsed?.modules) ? parsed.modules : [],
        }
      }
    } catch { /* storage unavailable */ }
    return initial
  })
  useEffect(() => {
    try { localStorage.setItem('skillsync', JSON.stringify(s)) } catch { /* ignore */ }
  }, [s])
  const patch = (p: Partial<State>) => set((old) => ({ ...old, ...p }))
  const reset = () => set((old) => ({ ...initial, modules: [], uploadedSyllabus: false, session: old.session, accounts: old.accounts }))
  return { s, patch, reset }
}
export type Store = ReturnType<typeof useStore>
