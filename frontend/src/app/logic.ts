// Scores are calculated here, never by a language model.
import { skills, type Skill, type Task, type Vacancy } from './data'

export const supporting = (vs: Vacancy[], id: string) => vs.filter((v) => v.status === 'relevant' && v.skills.includes(id))
export const employerCount = (vs: Vacancy[], id: string) => new Set(supporting(vs, id).map((v) => v.employer.trim().toLowerCase())).size

export function confidence(vs: Vacancy[], s: Skill) {
  const list = supporting(vs, s.id)
  const recentShare = list.length ? list.filter((v) => Date.now() - Date.parse(v.date) <= 90 * 864e5).length / list.length : 0
  const parts = [
    Math.round((Math.min(employerCount(vs, s.id), 5) / 5) * 40),
    Math.round(recentShare * 20),
    s.mentor ? 20 : 0,
    list.some((v) => v.quote.includes(s.quote)) ? 20 : 0,
  ]
  const total = parts.reduce((a, b) => a + b, 0)
  return { total, parts, label: total >= 75 ? 'high' : total >= 50 ? 'medium' : 'low' }
}

// Estimate that a skill stays in demand, 0-100. A transparent rule, not a trained forecast.
export function stability(vs: Vacancy[], s: Skill, tasks: Task[]) {
  const ages = supporting(vs, s.id).map((v) => (Date.now() - Date.parse(v.date)) / 864e5)
  const recent = ages.length ? ages.filter((a) => a <= 90).length / ages.length : 0
  const span = ages.length ? Math.max(...ages) - Math.min(...ages) : 0
  const parts = [
    Math.round((Math.min(employerCount(vs, s.id), 5) / 5) * 35), // how many employers ask
    Math.round(recent * 25), // share of vacancies from the last 90 days
    Math.round(Math.min(span / 90, 1) * 20), // demand lasting over time
    s.mentor ? 10 : 0,
    tasks.some((t) => t.skill === s.id) ? 10 : 0,
  ]
  return { total: parts.reduce((a, b) => a + b, 0), parts }
}

export function matchScore(vs: Vacancy[], accepted: string[]) {
  const demand = skills.filter((s) => employerCount(vs, s.id) >= 3)
  const covered = demand.filter((s) => s.covered || accepted.includes(s.id))
  return demand.length ? Math.round((covered.length / demand.length) * 100) : 0
}

const weight = { covered: 1, partly: 0.5, none: 0 }
export function readiness(tasks: Task[], override: Record<number, Task['status']>, accepted: string[]) {
  const equal = tasks.every((t) => !t.points)
  const pts = (t: Task) => (equal ? 1 : t.points)
  const total = tasks.reduce((a, t) => a + pts(t), 0)
  const earned = tasks.reduce((a, t) => a + pts(t) * weight[accepted.includes(t.skill) ? 'covered' : (override[t.n] ?? t.status)], 0)
  return total ? Math.round((earned / total) * 100) : 0
}
