/** Typed access to the SkillSync API. */

/** Same origin by default, which is what the nginx image and `vite dev` serve.
 *  A build that sets VITE_API_BASE (a hosted frontend whose API is elsewhere)
 *  points at that instead; a bare hostname is read as https. */
function apiBase(): string {
  const configured = (import.meta.env.VITE_API_BASE ?? "").trim().replace(/\/$/, "");
  if (!configured) return "/api";
  const origin = configured.includes("://") ? configured : `https://${configured}`;
  return origin.endsWith("/api") ? origin : `${origin}/api`;
}

const BASE = apiBase();

export class ApiError extends Error {
  readonly status: number;

  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${BASE}${path}`, {
    headers: { "Content-Type": "application/json", ...(init?.headers ?? {}) },
    ...init,
  });
  if (!res.ok) {
    let detail = res.statusText;
    try {
      detail = (await res.json()).detail ?? detail;
    } catch {
      /* keep statusText */
    }
    throw new ApiError(res.status, String(detail));
  }
  return res.status === 204 ? (undefined as T) : ((await res.json()) as T);
}

export const api = {
  get: <T,>(p: string) => request<T>(p),
  post: <T,>(p: string, body?: unknown) =>
    request<T>(p, { method: "POST", body: JSON.stringify(body ?? {}) }),
  patch: <T,>(p: string, body?: unknown) =>
    request<T>(p, { method: "PATCH", body: JSON.stringify(body ?? {}) }),
  del: <T,>(p: string) => request<T>(p, { method: "DELETE" }),
  downloadUrl: (p: string) => `${BASE}${p}`,
};

/* ------------------------------- types -------------------------------- */

export type Lang = "kk" | "ru" | "en";
export type Level = "Beginner" | "Middle" | "Senior";
export type GapStatus = "covered" | "to_add" | "learned_in_practice" | "not_for_specialty";
export type TaskStatus = "covered" | "partly" | "not_covered";

export interface Skill {
  id: number;
  key: string;
  name: string;
  name_en: string;
  name_ru: string;
  name_kk: string;
  category: string | null;
}

export interface Confidence {
  unique_employers: number;
  employers_points: number;
  recent_vacancies: number;
  counted_vacancies: number;
  recency_points: number;
  mentor_confirmations: number;
  mentor_points: number;
  direct_quotes: number;
  evidence_points: number;
  total: number;
  label: "high" | "medium" | "low";
  max_points: { employers: number; recency: number; mentor: number; evidence: number };
}

export interface MatchScore {
  score: number;
  covered: number;
  total: number;
  covered_skills: string[];
  missing_skills: string[];
  excluded_skills: string[];
}

export interface Readiness {
  score: number;
  earned: number;
  total: number;
  covered: number;
  partly: number;
  not_covered: number;
  equal_weights: boolean;
}

export interface Quote {
  type: string;
  quote: string;
  employer?: string;
  mentor?: string;
  company?: string;
  title?: string;
  date_posted?: string | null;
  date?: string | null;
  source_url?: string | null;
  language?: string;
  level?: string | null;
  task_number?: number;
  status?: string;
  note_key?: string;
}

/** What `/api/status` reports about the model layer. Shown in the workflow
 *  header so the methodist can always see whether answers came from a model,
 *  from the recorded demo answers, or from code alone. */
export interface SystemStatus {
  ai: {
    demo_mode: boolean;
    provider: string;
    model: string | null;
    api_key_configured: boolean;
    cached_tasks: string[];
  };
  defaults: { region: string; specialty: string; language: string };
  data: { syllabi: number; has_sample_data: boolean };
}

export interface ExplanationPoint {
  code: string;
  text: string;
  fact: string;
}

/** The "Why?" answer in sentences. Every number in it was computed in code;
 *  `wording_from` says whether the model was allowed to word it. */
export interface Explanation {
  skill_key: string;
  headline: string;
  paragraph: string;
  why: ExplanationPoint[];
  what_changes: string[];
  what_does_not_change: string[];
  stability_label: string;
  recheck_after: string;
  wording_from: string;
  warnings?: { code: string; severity: string; message: string }[];
}

/** What "Ask AI" may answer with: wording, never a decision. */
export interface AskResult {
  explanation: Explanation | null;
  wording: { topic_title: string; rationale: string } | null;
  warnings: { code: string; severity: string; message: string }[];
  meta: { model: string; demo_mode: boolean; cache_hit: boolean; error: string | null };
}

export interface Evidence {
  skill: { id: number; key: string; name_ru: string; name_en: string; name_kk: string };
  quotes: Quote[];
  mentor_quotes: Quote[];
  test_quotes: Quote[];
  unique_employers: number;
  employer_names: string[];
  vacancies_counted: number;
  duplicates_excluded: { vacancy_id: number; employer: string; reason: string }[];
  confidence: Confidence;
  missing_outcome: { detail: string; detail_key?: string; skill_key: string } | null;
  covered_by_module: { id: number; code: string; title: string } | null;
  explanation?: Explanation;
  changes?: { id: number; title: string; status: string; level: string; hours: number }[];
}

export interface DiffRow {
  kind: "added" | "removed" | "changed" | "unchanged";
  label: string;
  color: string;
  text: string;
  scope?: string;
  module?: string;
  detail?: Record<string, unknown>;
}

export interface Adaptation {
  need: "visual" | "hearing" | "mobility" | "learning";
  adaptation: string;
  same_outcome: boolean;
}

export interface Proposal {
  id: number;
  syllabus_id: number;
  gap_id: number | null;
  origin: string;
  kind: string;
  module_id: number | null;
  title: string;
  rationale: string;
  level: Level | null;
  status: "pending" | "accepted" | "rejected";
  edited: boolean;
  payload: {
    topic_title: string;
    hours: number;
    theory_hours: number;
    practice_hours: number;
    learning_outcome: string;
    lesson_plan: string[];
    assessment_task: string;
    rubric: { criterion: string; levels: Record<string, string> }[];
    adaptations: Adaptation[];
    skill_key: string;
    module_code?: string | null;
    warnings?: { code: string; severity: string; level: string; detail: Record<string, unknown> }[];
    hours_balance?: {
      needs_balancing: boolean;
      module_title?: string;
      current_hours?: number;
      added_hours: number;
      projected_hours?: number;
      candidates: { topic_id: number; title: string; current_hours: number; can_reduce_by: number }[];
      locked_topics_excluded?: { topic_id: number; title: string }[];
      enough_to_balance?: boolean;
    };
  };
  original_payload: Record<string, unknown>;
  evidence: Evidence;
  diff: DiffRow[];
  applied_version_id: number | null;
}

export interface Gap {
  id: number;
  skill: Skill;
  status: GapStatus;
  status_reason: string | null;
  status_overridden: boolean;
  recommended_level: Level | null;
  chosen_level: Level | null;
  module_id: number | null;
  confidence: Confidence;
  analysis: {
    ai_source: string;
    rationale: string;
    demand_levels: { counts: Record<string, number>; recommended: string; employers_per_level: Record<string, number> };
    levels: Record<string, {
      level: Level;
      learning_outcome: string;
      lesson_plan: string[];
      theory_hours: number;
      practice_hours: number;
      assessment_task: string;
      rubric: { criterion: string; levels: Record<string, string> }[];
      prerequisite_skills: string[];
      adaptations: Adaptation[];
    }>;
    warnings: Record<string, { code: string; severity: string; detail: Record<string, unknown> }[]>;
  };
}

export interface Topic {
  id: number;
  title: string;
  hours: number;
  locked: boolean;
  skill_key: string | null;
}

export interface Module {
  id: number;
  code: string | null;
  title: string;
  theory_hours: number;
  practice_hours: number;
  total_hours: number;
  locked: boolean;
  topics: Topic[];
  outcomes: { id: number; text: string; level: string | null; locked: boolean }[];
  assignments: { teacher_id: number; teacher: string; hours: number }[];
}

export interface Syllabus {
  id: number;
  title: string;
  language: string;
  source_type: string;
  source_filename: string | null;
  extraction_confirmed: boolean;
  is_sample: boolean;
  total_hours: number;
  /** What the uploaded document states about itself, kept apart from the sum
   *  of the module hours so the review step can show both. */
  declared_total_hours: number;
  declared_theory_hours: number;
  declared_practice_hours: number;
  hours_match_declared: boolean | null;
  region: { id: number; name_en: string; name_ru: string; name_kk: string } | null;
  specialty: { id: number; name_en: string; name_ru: string; name_kk: string } | null;
  modules: Module[];
}

export interface Vacancy {
  id: number;
  title: string;
  employer: string;
  region: string | null;
  occupation_code: string | null;
  occupation_name: string | null;
  date_posted: string | null;
  experience: string | null;
  required_level: string | null;
  tools: string[];
  certificates: string[];
  source_url: string | null;
  relevant: boolean;
  relevance_reason: string | null;
  relevance_override: boolean;
  duplicate_of_id: number | null;
  duplicate_reason: string | null;
  excluded_from_counts: boolean;
  inclusivity_flags: { category: string; code: string; fragment: string }[];
  is_sample: boolean;
  raw_text: string;
  skills: { skill: Skill | null; raw_name: string; level: string | null; quote: string | null; quote_verified: boolean; quote_language: string | null }[];
}

export interface VacancyOccupation {
  code: string;
  name: string;
}

export interface Forecast {
  code: string;
  profession: string;
  group: string | null;
  years: string;
  demand: { base: number | null; optimistic: number | null; pessimistic: number | null };
  top100_rank: number | null;
  region: string | null;
  regional_demand: { base: number | null; optimistic: number | null; pessimistic: number | null } | null;
  description: string | null;
  requirements: string | null;
  source: string;
}

export interface Teacher {
  id: number;
  name: string;
  skills: string[];
  skill_level: Level;
  languages: Lang[];
  max_hours: number;
  assigned_hours: number;
  free_hours: number;
  overloaded: boolean;
  note: string | null;
  is_sample: boolean;
}

export interface TeacherRecommendation {
  module_id: number;
  module_title: string;
  required_skills: string[];
  required_level: Level;
  hours_needed: number;
  teacher_training_needed: boolean;
  note: string | null;
  decision_by: string;
  recommendations: {
    teacher_id: number;
    name: string;
    score: number;
    skill_level: Level;
    languages: string[];
    max_hours: number;
    assigned_hours: number;
    free_hours: number;
    matched_skills: string[];
    reasons: string[];
    warnings: string[];
  }[];
}

export interface EmployerTest {
  id: number;
  company: string;
  position: string | null;
  date: string | null;
  passing_score: number | null;
  permission_confirmed: boolean;
  permission_note: string | null;
  is_sample: boolean;
  readiness?: Readiness;
  tasks: {
    id: number;
    number: number;
    text: string;
    points: number | null;
    skill: Skill | null;
    level: string | null;
    module_id: number | null;
    quote: string | null;
    quote_verified: boolean;
    status: TaskStatus;
    status_overridden: boolean;
    explanation: string | null;
  }[];
}

export interface Version {
  id: number;
  number: number;
  author: string;
  summary: string;
  reason: string;
  match_score: number | null;
  created_at: string;
  changes: { title: string; kind: string; rationale?: string; level?: string }[];
}

export interface Dashboard {
  syllabus: { id: number; title: string; is_sample: boolean; region: string | null; specialty: string | null; modules: number; versions: number; total_hours: number } | null;
  vacancies: { total: number; counted: number; duplicates: number; irrelevant: number; unique_employers: number; samples: number; inclusivity_flags: number };
  mentor_reviews: number;
  teachers: number;
  in_demand_skills: number;
  gaps: { skill_key: string; skill: string; status: GapStatus; level: string | null }[];
  gap_counts: Record<GapStatus, number>;
  changes: Record<string, number>;
  scores: { match: MatchScore; projected_match: MatchScore } | null;
  employer_tests: { id: number; company: string; tasks: number; readiness: Readiness }[];
  ai: { demo_mode: boolean; provider: string; model: string | null; api_key_configured: boolean; cached_tasks: string[] };
}

// --- stability score --------------------------------------------------------- //
export type SkillType =
  | "general"
  | "mixed"
  | "product_specific"
  | "company_internal"
  | "unclear";
export type Recommendation = "company_training" | "watch_list" | "short_course" | "syllabus";
export type FutureNeed = "yes" | "no" | "not_sure";

export interface SkillClassification {
  id: number;
  skill_id: number;
  stable_part: string;
  changing_part: string | null;
  skill_type: SkillType;
  reason: string | null;
  reason_key: string | null;
  quote: string | null;
  quote_verified: boolean;
  needs_review: boolean;
  source: string;
  methodist_override: boolean;
}

export interface Stability {
  skill: { id: number; key: string; name: string } | null;
  classification: SkillClassification | null;
  points: { demand: number; persistence: number; future: number; generality: number };
  max_points: { demand: number; persistence: number; future: number; generality: number; total: number };
  total: number;
  signals: {
    unique_employers: number;
    distinct_months: number;
    history_months: number;
    enough_history: boolean;
    future_companies: number;
    skill_type: SkillType;
  };
  recommendation: Recommendation;
  decision: Recommendation | null;
  override_reason: string | null;
  calculated_at: string | null;
  not_enough_history_key: string | null;
}

/* --- where a skill goes, and what to do about it (steps 4-6) -------------- */

/** One row of the college's course catalogue, measured against a skill. */
export interface CatalogCourse {
  id: string;
  track: string;
  title: string;
  provider: string;
  skills: string[];
  level: string | null;
  level_key: "beginner" | "middle" | "senior" | null;
  duration: string | null;
  url: string | null;
  score: number;
  matched: string[];
  missing: string[];
}

export interface PlanAction {
  kind: "study_plan" | "courses" | "company_training" | "watch";
  headline_key: string;
  next_step_key: string;
  /* study_plan */
  gap_id?: number | null;
  gap_status?: string | null;
  module?: { id: number; code: string; title: string } | null;
  topic_title?: string | null;
  rationale?: string | null;
  level?: string | null;
  hours?: { theory: number; practice: number; total: number } | null;
  outcomes?: string[];
  steps?: string[];
  proposal?: { id: number; kind: string; title: string; status: string } | null;
  /* courses */
  courses?: CatalogCourse[];
  build_new?: { hours: number; level: string; title_key: string } | null;
  catalog?: { source_file: string; count: number };
  searched_for?: { core: string[]; product: string[] };
  /* company_training */
  companies?: { name: string; source: string; date: string | null; quote: string | null }[];
  /* watch */
  missing?: { key: string; have: number; need: number }[];
  recheck_after?: string;
}

export interface SkillRoutePlan {
  skill: { id: number; key: string; name: string };
  skill_type: SkillType;
  stable_part: string | null;
  changing_part: string | null;
  needs_review: boolean;
  type_source: string | null;
  total: number;
  route: Recommendation;
  recommendation: Recommendation;
  decision: Recommendation | null;
  decided: boolean;
  why_key: string;
  action: PlanAction;
}

export interface SkillRoutePlans {
  items: SkillRoutePlan[];
  counts: Record<Recommendation, number>;
  catalog: { source_file: string; count: number };
}

export interface CompanyRequest {
  id: number;
  company: string;
  position: string | null;
  region: string | null;
  date: string | null;
  text: string;
  future_need: FutureNeed;
  relevant: boolean;
  is_sample: boolean;
  skills: { skill: { id: number; key: string; name: string } | null; quote: string | null; quote_verified: boolean }[];
}
