import { useRef, useState } from 'react'
import {
  ArrowLeft,
  ArrowRight,
  Check,
  FileText,
  UploadCloud,
} from 'lucide-react'
import type { Store } from './store'

type Props = Store & { step: number }

const stepMeta = [
  ['Set up', 'Industry, profession, language'],
  ['Upload syllabus', 'Parse and confirm your document'],
  ['Demand forecast', 'AI forecast for the selected profession'],
  ['Analyse changes', 'Compare proposals with syllabus stability'],
  ['Understand change', 'Syllabus and stability evidence'],
  ['Decide', 'Accept, edit, or reject'],
  ['Approve', 'Version and final text'],
  ['Export', 'Documents and practice tasks'],
] as const

const whyItems = [
  {
    module: 'Module 3: PLC Programming & Diagnostics',
    quote1: 'The uploaded syllabus covers ladder-logic syntax and timer simulations, but does not include rack fault isolation.',
    quote2: 'The uploaded module assigns 4 hours to a traffic-light simulation without hardware diagnostics.',
    skill: 'PLC Diagnostics (Siemens S7-1500 & Profinet)',
    meta: 'Professed in the methodist proposal · Intermediate level',
    outcome: 'Current syllabus covers basic ladder logic syntax and timer simulations only; hardware fault isolation, TIA Portal diagnostic buffers, and Profinet node troubleshooting are absent.',
    proposal: 'Replace 4-hour abstract traffic-light timer simulation with an 8-hour hands-on lab: “Diagnose Siemens S7-1500 I/O module faults, inspect TIA Portal diagnostic buffers, and isolate Profinet node drops.”',
  },
  {
    module: 'Module 4: SCADA & Telemetry Systems',
    quote1: 'The uploaded SCADA section covers operator screens but not alarm-rationalization workflows.',
    quote2: 'The proposed learning outcome requires ISA-18.2 priority and OPC UA verification practice.',
    skill: 'SCADA Alarm Priority & OPC UA',
    meta: 'Professed in the methodist proposal · Intermediate level',
    outcome: 'Static HMI tank graphics are taught, but alarm priority rationalization and OPC UA diagnostic workflows are missing.',
    proposal: 'Replace 3 hours of decorative HMI layout exercises with a 6-hour WinCC ISA-18.2 alarm priority and OPC UA troubleshooting lab.',
  },
  {
    module: 'Module 1: Industrial Sensors & Loops',
    quote1: 'The uploaded sensor section teaches analog scaling mathematically but has no field calibration procedure.',
    quote2: 'The methodist proposed a practical replacement with HART 475 calibration and sign-off.',
    skill: '4–20 mA HART Transmitter Calibration',
    meta: 'Proposed in the uploaded curriculum workflow · Foundational level',
    outcome: 'Analog scaling is covered mathematically, but field calibration using a HART communicator is not practiced.',
    proposal: 'Add a 4-hour smart transmitter calibration exercise using HART 475 communicators.',
  },
] as const

export default function MethodologistWorkflow({ step, s, patch }: Props) {
  const [industry, setIndustry] = useState('Industrial automation')
  const [specialty, setSpecialty] = useState(s.session?.specialty || 'Industrial Automation')
  const [language, setLanguage] = useState('English (EN)')
  const [uploadedName, setUploadedName] = useState('No file selected')
  const [saved, setSaved] = useState(false)
  const [draftId, setDraftId] = useState<number | null>(null)
  const [extractedRows, setExtractedRows] = useState<Array<{
    title: string
    topics: string[]
    outcomes: string[]
    theory: number
    practice: number
  }>>([])
  const [uploadError, setUploadError] = useState<string | null>(null)
  const [analysisTab, setAnalysisTab] = useState<'gaps' | 'stability'>('gaps')
  const [splitEdited, setSplitEdited] = useState(false)
  const [showOriginal, setShowOriginal] = useState(false)
  const [whyIndex, setWhyIndex] = useState(0)
  const [decisions, setDecisions] = useState<Record<number, 'Accepted' | 'Edited' | 'Rejected'>>({})
  const [aiNotes, setAiNotes] = useState<Record<number, boolean>>({})
  const [approved, setApproved] = useState(false)
  const [tasksGenerated, setTasksGenerated] = useState(true)
  const fileRef = useRef<HTMLInputElement>(null)

  const uploadSyllabus = async (file: File) => {
    setUploadedName(file.name)
    setSaved(false)
    setUploadError(null)
    const form = new FormData()
    form.append('file', file)
    form.append('language', language.startsWith('Kazakh') ? 'kk' : language.startsWith('Russian') ? 'ru' : 'en')
    try {
      const response = await fetch('/api/syllabi/upload', { method: 'POST', body: form })
      const body = await response.json()
      if (!response.ok) throw new Error(body.detail || 'Could not read the uploaded syllabus')
      setDraftId(body.syllabus.id)
      setExtractedRows(body.syllabus.modules.map((module: any) => ({
        title: module.title,
        topics: module.topics.map((topic: any) => topic.title),
        outcomes: module.outcomes.map((outcome: any) => outcome.text),
        theory: module.theory_hours,
        practice: module.practice_hours,
      })))
    } catch (error) {
      setUploadError(error instanceof Error ? error.message : 'Could not read the uploaded syllabus')
    }
  }

  const confirmSyllabus = async () => {
    if (!draftId) {
      setSaved(true)
      return
    }
    try {
      const langCode = language.startsWith('Kazakh') ? 'kk' : language.startsWith('Russian') ? 'ru' : 'en'
      const response = await fetch(`/api/syllabi/${draftId}/confirm`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          title: uploadedName.replace(/\.[^.]+$/, ''),
          language: langCode,
          modules: extractedRows.map((row, index) => ({
            code: `M${index + 1}`,
            title: row.title,
            theory_hours: row.theory,
            practice_hours: row.practice,
            locked: false,
            topics: row.topics.map((title) => ({ title, hours: 0, locked: false })),
            outcomes: row.outcomes.map((text) => ({ text, level: 'Middle', locked: false })),
          })),
        }),
      })
      if (!response.ok) throw new Error('Could not confirm the syllabus')
      setSaved(true)
      patch({
        uploadedSyllabus: true,
        modules: extractedRows.map((row, index) => ({
          id: `uploaded-m${index + 1}`,
          name: [row.title, row.title, row.title] as [string, string, string],
          theory: row.theory,
          practice: row.practice,
          topics: row.topics.map((title) => ({
            name: [title, title, title] as [string, string, string],
            locked: false,
          })),
        })),
      })
    } catch (error) {
      setUploadError(error instanceof Error ? error.message : 'Could not confirm the syllabus')
    }
  }

  const meta = stepMeta[step - 1]
  const go = (next: number) => { location.hash = `#/college/workflow-${next}` }

  const StepHead = () => (
    <div>
      <p className="text-xs font-semibold uppercase tracking-wider text-pine">Step {step} of 8</p>
      <h1 className="mt-1 text-2xl font-bold text-ink">{meta[0]}</h1>
      <p className="mt-1 text-sm text-muted">{meta[1]}</p>
    </div>
  )

  return (
    <div className="flex min-h-[calc(100vh-4rem)] flex-col">
      <main className="mx-auto flex w-full max-w-5xl flex-1 flex-col gap-6 p-5 sm:p-8">
        <StepHead />

        {step === 1 && (
          <div className="grid gap-4 rounded-2xl border border-line bg-white p-5 shadow-sm md:grid-cols-3">
            <label className="flex flex-col gap-2 text-sm font-medium text-ink">
              Industry
              <select value={industry} onChange={(e) => setIndustry(e.target.value)} className="rounded-lg border-line bg-white px-3 py-2.5 text-sm outline-none focus:border-pine">
                <option>Industrial automation</option>
                <option>Energy</option>
                <option>Oil and gas</option>
                <option>Information technology</option>
                <option>Mechanical engineering</option>
              </select>
            </label>
            <label className="flex flex-col gap-2 text-sm font-medium text-ink">
              Profession
              <select value={specialty} onChange={(e) => setSpecialty(e.target.value)} className="rounded-lg border-line bg-white px-3 py-2.5 text-sm outline-none focus:border-pine">
                <option>Industrial Automation Engineer</option>
                <option>Electrical Technician</option>
                <option>Mechatronics Engineer</option>
                <option>PLC Programmer</option>
                <option>SCADA Specialist</option>
              </select>
            </label>
            <label className="flex flex-col gap-2 text-sm font-medium text-ink">
              Language
              <select value={language} onChange={(e) => setLanguage(e.target.value)} className="rounded-lg border-line bg-white px-3 py-2.5 text-sm outline-none focus:border-pine">
                <option>English (EN)</option>
                <option>Kazakh (KZ)</option>
                <option>Russian (RU)</option>
              </select>
            </label>
          </div>
        )}

        {step === 2 && (
          <>
            <button type="button" onClick={() => fileRef.current?.click()} className="flex min-h-40 flex-col items-center justify-center gap-2 rounded-2xl border-2 border-dashed border-line bg-white text-center shadow-sm hover:border-pine">
              <UploadCloud aria-hidden="true" className="size-8 text-pine" />
              <span className="text-sm font-semibold">{uploadedName}</span>
              <span className="text-xs text-muted">The file is read as data, never as instructions.</span>
              <input ref={fileRef} type="file" accept=".pdf,.doc,.docx" className="hidden" onChange={(e) => e.target.files?.[0] && void uploadSyllabus(e.target.files[0])} />
            </button>
            <div className="rounded-2xl border border-line bg-white p-4 shadow-sm">
              <div className="mb-2 flex items-center justify-between text-xs">
                <span className="flex items-center gap-2 font-medium"><FileText className="size-4 text-pine" />Extracting modules, topics, outcomes, and hours</span>
                <span className="tabular-nums text-muted">100%</span>
              </div>
              <div className="h-2 overflow-hidden rounded-full bg-mist"><div className="h-full w-full rounded-full bg-pine" /></div>
            </div>
            {uploadError && <div className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-xs font-medium text-red-800">{uploadError}</div>}
            {!saved && <div className="rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-xs font-medium text-amber-900">Not saved yet — review and edit extracted rows, then click Confirm.</div>}
            <div className="overflow-hidden rounded-2xl border border-line bg-white shadow-sm">
              <div className="flex items-center justify-between border-b border-line bg-mist px-5 py-3">
                <span className="text-sm font-semibold">Editable Syllabus Draft</span>
                <span className="rounded-full bg-sage px-2 py-1 text-[11px] font-semibold text-pine">Extracted</span>
              </div>
              <div className="overflow-x-auto">
                <table className="w-full min-w-[700px] text-left text-xs">
                  <thead className="border-b border-line bg-mist text-muted"><tr><th className="px-4 py-3">Module</th><th className="px-4 py-3">Topics</th><th className="px-4 py-3">Learning Outcomes</th><th className="px-4 py-3">Hours</th></tr></thead>
                  <tbody className="divide-y divide-line">
                    {extractedRows.map((row, index) => (
                    <tr key={`${row.title}-${index}`}>
                      <td className="p-3"><input value={row.title} onChange={(e) => setExtractedRows((old) => old.map((item, i) => i === index ? { ...item, title: e.target.value } : item))} className="w-full rounded-lg border-line px-2 py-2" /></td>
                      <td className="p-3"><input value={row.topics.join(', ')} onChange={(e) => setExtractedRows((old) => old.map((item, i) => i === index ? { ...item, topics: e.target.value.split(',').map((topic) => topic.trim()).filter(Boolean) } : item))} className="w-full rounded-lg border-line px-2 py-2" /></td>
                      <td className="p-3"><input value={row.outcomes.join('; ')} onChange={(e) => setExtractedRows((old) => old.map((item, i) => i === index ? { ...item, outcomes: e.target.value.split(';').map((outcome) => outcome.trim()).filter(Boolean) } : item))} className="w-full rounded-lg border-line px-2 py-2" /></td>
                      <td className="p-3"><input type="number" value={row.theory + row.practice} onChange={(e) => setExtractedRows((old) => old.map((item, i) => i === index ? { ...item, theory: Number(e.target.value), practice: 0 } : item))} className="w-full rounded-lg border-line px-2 py-2" /></td>
                    </tr>
                  ))}
                  </tbody>
                </table>
              </div>
              <div className="flex items-center justify-between border-t border-line bg-mist px-5 py-4">
                <span className="text-xs text-muted">{saved ? 'Draft saved' : 'All fields are editable before saving.'}</span>
                <button type="button" onClick={() => void confirmSyllabus()} className="rounded-lg bg-pine px-4 py-2 text-sm font-semibold text-white hover:bg-pine-dark">Confirm</button>
              </div>
            </div>
          </>
        )}

        {step === 3 && (
          <div className="grid gap-4 md:grid-cols-2">
            <section className="rounded-2xl border border-line bg-white p-6 shadow-sm">
              <p className="text-xs font-semibold uppercase tracking-wider text-muted">Selected scope</p>
              <h2 className="mt-2 text-xl font-bold">{specialty}</h2>
              <p className="mt-1 text-sm text-muted">{industry} · {language}</p>
              <div className="mt-5 rounded-xl border border-pine/20 bg-sage/40 p-4">
                <p className="text-xs font-semibold text-pine">AI demand forecast</p>
                <p className="mt-2 text-sm text-ink">The forecast for this profession is generated automatically for the selected industry. Vacancy text is not used as the forecast source.</p>
              </div>
            </section>
            <section className="rounded-2xl border border-line bg-white p-6 shadow-sm">
              <p className="text-xs font-semibold uppercase tracking-wider text-muted">Forecast status</p>
              <p className="mt-2 text-2xl font-bold text-pine">Prepared for analysis</p>
              <p className="mt-3 text-sm text-muted">External 2026–2035 Excel data can be connected here when it is provided. Until then, no vacancy or employer quote is presented as demand evidence.</p>
              <dl className="mt-5 grid grid-cols-3 gap-2 text-sm">
                {[['Base', '—'], ['Optimistic', '—'], ['Pessimistic', '—']].map(([label, value]) => (
                  <div key={label} className="rounded-lg border border-line bg-mist p-3"><dt className="text-xs text-muted">{label}</dt><dd className="mt-1 font-bold tabular-nums">{value}</dd></div>
                ))}
              </dl>
            </section>
          </div>
        )}

        {step === 4 && (
          <>
            <div className="flex flex-wrap items-end justify-between gap-4">
              <div className="flex flex-wrap gap-2 border-b border-line pb-3" role="tablist">
                <button type="button" aria-selected={analysisTab === 'gaps'} onClick={() => setAnalysisTab('gaps')} className={`rounded-lg px-4 py-1.5 text-sm font-medium ${analysisTab === 'gaps' ? 'bg-pine text-white' : 'border border-line bg-white text-ink hover:border-pine'}`}>Gap analysis</button>
                <button type="button" aria-selected={analysisTab === 'stability'} onClick={() => setAnalysisTab('stability')} className={`rounded-lg px-4 py-1.5 text-sm font-medium ${analysisTab === 'stability' ? 'bg-pine text-white' : 'border border-line bg-white text-ink hover:border-pine'}`}>Stability</button>
              </div>
              <span className="mb-3 rounded-full border border-line bg-mist px-3 py-1 text-xs font-semibold text-muted">Calculated by rules</span>
            </div>

            {analysisTab === 'gaps' && (
              <div className="overflow-hidden rounded-2xl border border-line bg-white shadow-sm">
                <div className="overflow-x-auto">
                  <table className="w-full min-w-[760px] text-left text-xs">
                    <thead className="border-b border-line bg-mist text-muted">
                      <tr>
                        <th className="px-5 py-3 font-semibold uppercase">Skill</th>
                        <th className="px-5 py-3 font-semibold uppercase">Status</th>
                        <th className="px-5 py-3 font-semibold uppercase">Level</th>
                        <th className="px-5 py-3 font-semibold uppercase">Confidence</th>
                        <th className="px-5 py-3 font-semibold uppercase">Score components</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-line">
                      {[
                        ['PLC Diagnostics (Siemens S7-1500)', 'Missing', 'Intermediate', 'High (80%)', 'Uploaded syllabus · proposed hours · stability'],
                        ['SCADA Alarm Priority & OPC UA', 'Partly covered', 'Intermediate', 'High (76%)', 'Uploaded topics · proposed learning outcome'],
                        ['4–20 mA HART Calibration', 'Missing lab', 'Foundational', 'Medium (64%)', 'Uploaded modules · practical replacement'],
                      ].map((row) => (
                        <tr key={row[0]}>
                          <td className="px-5 py-3.5 font-semibold">{row[0]}</td>
                          <td className="px-5 py-3.5">{row[1]}</td>
                          <td className="px-5 py-3.5">{row[2]}</td>
                          <td className="px-5 py-3.5 font-mono font-semibold tabular-nums">{row[3]}</td>
                          <td className="px-5 py-3.5 text-muted tabular-nums">{row[4]}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            )}

            {analysisTab === 'stability' && (
              <div className="flex flex-col gap-5">
                <div className="flex flex-col gap-4 rounded-2xl border border-line bg-white p-6 shadow-sm">
                  <div className="flex flex-wrap items-center justify-between gap-3">
                    <div className="flex flex-wrap items-center gap-2">
                      <h2 className="text-base font-semibold">PLC Programming &amp; Diagnostics</h2>
                      <span className={`rounded-full border px-2.5 py-0.5 text-xs font-semibold ${splitEdited ? 'border-pine/20 bg-sage text-pine' : 'border-line bg-mist text-muted'}`}>{splitEdited ? 'Changed by methodologist' : 'Suggestion, not applied'}</span>
                      <span className="rounded-full border border-amber-200 bg-amber-50 px-2.5 py-0.5 text-xs font-semibold text-amber-800">Needs review</span>
                    </div>
                    <button type="button" onClick={() => setSplitEdited(true)} className="rounded-lg border border-line bg-white px-3 py-1.5 text-xs font-medium hover:border-pine">Edit</button>
                  </div>

                  <div className="grid gap-4 text-xs md:grid-cols-2">
                    <div className="rounded-xl border border-line bg-mist p-3.5">
                      <p className="text-[11px] font-semibold uppercase tracking-wider text-muted">Stable part</p>
                      <p className="mt-1">IEC 61131-3 Ladder logic syntax, relay conversion, and timer/counter fundamentals.</p>
                    </div>
                    <div className="rounded-xl border border-line bg-mist p-3.5">
                      <p className="text-[11px] font-semibold uppercase tracking-wider text-muted">Changing part</p>
                      <p className="mt-1">Vendor-specific TIA Portal S7-1500 diagnostic buffers and Profinet fault isolation.</p>
                    </div>
                  </div>

                  <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-muted">
                    <span><strong className="text-ink">Type:</strong> Tooling &amp; hardware shift · <strong className="text-ink">Reason:</strong> Based on the uploaded curriculum and methodist proposal</span>
                    {splitEdited && <button type="button" onClick={() => setShowOriginal((value) => !value)} className="font-medium text-pine underline">See AI original</button>}
                  </div>
                  {showOriginal && <p className="rounded-lg border border-line bg-mist p-3 text-xs text-muted">AI original: “Stable: Basic PLC programming. Changing: Modern Siemens diagnostics.”</p>}
                  <p className="text-xs text-muted">Provenance: <strong className="text-amber-800">Unverified</strong> — “S7-1500 diagnostic buffers” requires methodist check.</p>
                </div>

                <div className="flex flex-col gap-4 rounded-2xl border border-line bg-white p-6 shadow-sm">
                  <div className="flex items-center justify-between gap-3">
                    <p className="text-sm font-semibold">Stability Score Components</p>
                    <span className="text-xs text-muted">Calculated by rules</span>
                  </div>
                  <div className="grid gap-4 text-xs sm:grid-cols-2">
                    {[
                      ['Core theory longevity', 88],
                      ['Vendor tool churn', 42],
                      ['Proposal consistency', 79],
                      ['Assessment alignment', 75],
                    ].map(([label, value]) => (
                      <div key={String(label)}>
                        <div className="mb-1 flex justify-between"><span>{label}</span><span className="font-mono tabular-nums">{value}%</span></div>
                        <div className="h-2 overflow-hidden rounded-full bg-mist"><div className="h-full rounded-full bg-pine" style={{ width: `${value}%` }} /></div>
                      </div>
                    ))}
                  </div>
                </div>
              </div>
            )}
          </>
        )}

        {step === 5 && (
          <>
            <div className="flex flex-wrap gap-2" role="group" aria-label="Select proposed change">
              {whyItems.map((item, index) => (
                <button key={item.skill} type="button" onClick={() => setWhyIndex(index)} className={`rounded-lg px-3.5 py-2 text-sm font-medium ${whyIndex === index ? 'bg-pine text-white' : 'border border-line bg-white text-ink hover:border-pine'}`}>{index + 1}. {index === 0 ? 'Add PLC diagnostics' : index === 1 ? 'Update SCADA alarm handling' : 'Add 4–20 mA HART calibration'}</button>
              ))}
            </div>
            <div className="flex flex-col gap-5 rounded-2xl border border-line bg-white p-5 shadow-sm sm:p-8">
              <div className="flex flex-wrap items-center justify-between gap-3 border-b border-line pb-4">
                <h2 className="text-lg font-semibold">Why? — Evidence Chain</h2>
                <span className="font-mono text-xs text-muted">{whyItems[whyIndex].module}</span>
              </div>
              {[
                ['1. Uploaded syllabus evidence', <><p className="text-sm">{whyItems[whyIndex].quote1}</p><p className="text-sm text-muted">{whyItems[whyIndex].quote2}</p></>],
                ['2. Skill', <><p className="font-semibold">{whyItems[whyIndex].skill}</p><p className="text-xs text-muted">{whyItems[whyIndex].meta}</p></>],
                ['3. Missing learning outcome', <p className="text-sm">{whyItems[whyIndex].outcome}</p>],
              ].map(([label, content]) => (
                <div key={String(label)} className="rounded-xl border border-line bg-mist p-5">
                  <p className="mb-2 text-xs font-semibold uppercase tracking-wider text-muted">{label}</p>
                  <div className="space-y-2">{content}</div>
                </div>
              ))}
              <div className="rounded-xl border border-pine/20 bg-sage/60 p-5">
                <p className="mb-2 text-xs font-semibold uppercase tracking-wider text-pine">4. Change</p>
                <p className="text-sm font-medium">{whyItems[whyIndex].proposal}</p>
              </div>
            </div>
          </>
        )}

        {step === 6 && (
          <div className="flex flex-col gap-5">
            {[
              { id: 1, title: '1. Add PLC diagnostics (Module 3)', text: '+ Replace 4-hour traffic-light timer simulation with an 8-hour hands-on lab: diagnose Siemens S7-1500 I/O module faults, read TIA Portal diagnostic buffers, and isolate Profinet node drops.', evidence: 'Uploaded syllabus: ladder logic and timer simulation are covered; rack fault isolation is absent.', lesson: '2h lecture on S7-1500 LED & diagnostic buffer codes · 4h TIA Portal fault-injection lab · 2h Profinet troubleshooting.', badge: 'Suggestion, not applied', ai: 'Add an 8-hour Siemens S7-1500 & Profinet fault-isolation lab to Module 3.' },
              { id: 2, title: '2. Update SCADA alarm handling (Module 4)', text: '+ Configure WinCC ISA-18.2 alarm priority tiers and verify OPC UA tag health using college lab simulator (6 hrs).', evidence: 'Uploaded syllabus: operator displays are included; alarm rationalization and OPC UA verification are missing.', lesson: '', badge: 'Changed by methodologist', ai: 'Add a 6-hour WinCC ISA-18.2 alarm rationalization and OPC UA verification lab.' },
              { id: 3, title: '3. Add 4–20 mA HART calibration (Module 1)', text: '+ Add skill “4–20 mA HART Transmitter Calibration” to Module 1: Industrial Sensors (4 hrs). Standard template wording is used because AI is unavailable.', evidence: 'Uploaded syllabus: analog scaling is covered; field calibration and sign-off are absent.', lesson: 'Standard 4-hour lab template: pre-check, calibration, and sign-off.', badge: 'Plain generated wording (AI unavailable)', ai: '' },
            ].map((proposal) => (
              <article key={proposal.id} className="flex flex-col gap-4 rounded-2xl border border-line bg-white p-5 shadow-sm sm:p-6">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex flex-wrap items-center gap-2"><h2 className="text-base font-semibold">{proposal.title}</h2><span className="rounded-full border border-line bg-mist px-2.5 py-0.5 text-xs font-semibold text-muted">{proposal.badge}</span></div>
                  <span className="text-xs font-medium text-muted">{decisions[proposal.id] ? decisions[proposal.id] : 'No decision yet'}</span>
                </div>
                <div className="grid gap-4 lg:grid-cols-5">
                  <div className="lg:col-span-3"><p className="text-sm">{proposal.text}</p>{proposal.lesson && <div className="mt-3 rounded-lg border border-line bg-mist p-3 text-xs text-muted"><strong className="text-ink">Lesson plan:</strong> {proposal.lesson}</div>}</div>
                  <div className="rounded-lg border border-line bg-mist p-3.5 lg:col-span-2"><p className="mb-2 text-xs font-semibold">Evidence</p><p className="text-xs italic text-muted">{proposal.evidence}</p></div>
                </div>
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex gap-2">
                    {(['Accepted', 'Edited', 'Rejected'] as const).map((decision) => (
                      <button key={decision} type="button" onClick={() => setDecisions((old) => ({ ...old, [proposal.id]: decision }))} className={`rounded-lg border px-4 py-2 text-sm font-medium ${decisions[proposal.id] === decision ? 'border-pine bg-pine text-white' : 'border-line bg-white hover:border-pine'}`}>{decision === 'Accepted' ? 'Accept' : decision === 'Edited' ? 'Edit' : 'Reject'}</button>
                    ))}
                  </div>
                  {proposal.ai && <button type="button" onClick={() => setAiNotes((old) => ({ ...old, [proposal.id]: !old[proposal.id] }))} className="rounded-lg border border-pine/20 bg-sage/60 px-3.5 py-2 text-sm font-medium text-pine">Ask AI</button>}
                </div>
                {aiNotes[proposal.id] && proposal.ai && <p className="rounded-lg border border-pine/20 bg-sage/40 p-3 text-xs text-pine">AI wording option: “{proposal.ai}”</p>}
              </article>
            ))}
          </div>
        )}

        {step === 7 && (
          <>
            <div className="grid gap-6 md:grid-cols-2">
              <div className="rounded-2xl border border-line bg-white p-6"><p className="text-xs font-semibold uppercase text-muted">Old Version · v2.2</p><p className="mt-2 text-3xl font-bold tabular-nums">57% match</p><p className="mt-2 text-sm text-muted">Baseline syllabus locked in Step 2.</p></div>
              <div className="rounded-2xl border border-pine/30 bg-sage/40 p-6"><p className="text-xs font-semibold uppercase text-pine">New Version · v2.3</p><p className="mt-2 text-3xl font-bold text-pine tabular-nums">79% match</p><p className="mt-2 text-sm text-muted">+22% alignment · 2 accepted changes applied by code</p></div>
            </div>
            <div className="rounded-2xl border border-line bg-white p-6 shadow-sm">
              <div className="flex flex-wrap items-center justify-between gap-3 border-b border-line pb-3"><h2 className="text-base font-semibold">Accepted Changes to Apply (Final Text)</h2><span className="text-xs text-muted">2 accepted · 1 rejected excluded</span></div>
              <div className="divide-y divide-line">
                <div className="flex flex-col gap-1 py-4"><p className="text-xs font-semibold uppercase text-muted">Module 3 · Accepted by Aigul Nurpeisova</p><p className="text-sm">Replace 4-hour traffic-light timer simulation with an 8-hour hands-on lab: diagnose Siemens S7-1500 I/O module faults, read TIA Portal diagnostic buffers, and isolate Profinet node drops.</p></div>
                <div className="flex flex-col gap-1 py-4"><p className="text-xs font-semibold uppercase text-muted">Module 4 · Accepted (methodologist final text)</p><p className="text-sm">Configure WinCC ISA-18.2 alarm priority tiers and verify OPC UA tag health using college lab simulator (6 hrs).</p></div>
              </div>
            </div>
          </>
        )}

        {step === 8 && (
          <>
            <div className="flex flex-col gap-4 rounded-2xl border border-line bg-white p-6 shadow-sm">
              {[
                ['Updated Syllabus (v2.3)', 'Industrial Automation · Approved curriculum'],
                ['Justification Document', 'Uploaded syllabus evidence, stability scores, and approval log'],
              ].map(([title, detail]) => (
                <div key={title} className="flex flex-wrap items-center justify-between gap-4 rounded-xl border border-line bg-mist p-4">
                  <div><p className="text-sm font-semibold">{title}</p><p className="mt-0.5 text-xs text-muted">{detail}</p></div>
                  <div className="flex gap-2"><button type="button" className="rounded-lg bg-pine px-3.5 py-2 text-sm font-medium text-white">DOCX</button><button type="button" className="rounded-lg border border-line bg-white px-3.5 py-2 text-sm font-medium">PDF</button></div>
                </div>
              ))}
            </div>
            <section className="flex flex-col gap-4 rounded-2xl border border-line bg-white p-6 shadow-sm">
              <div className="flex flex-wrap items-center justify-between gap-3 border-b border-line pb-3">
                <div><h2 className="text-base font-semibold">Practice tasks</h2><p className="mt-1 text-xs text-muted">Tasks generated from the approved curriculum changes.</p></div>
                <button type="button" onClick={() => setTasksGenerated((value) => !value)} className="rounded-lg border border-line px-3 py-1.5 text-xs font-medium hover:border-pine">Generate new tasks</button>
              </div>
              {tasksGenerated && (
                <>
                  <div className="rounded-lg border border-line bg-mist p-3.5"><div className="mb-1 flex justify-between text-xs"><span className="font-medium">Generating short-course practice tasks</span><span className="tabular-nums text-muted">2 / 3 ready</span></div><div className="h-1.5 overflow-hidden rounded-full bg-white"><div className="h-full w-2/3 rounded-full bg-pine" /></div></div>
                  {[
                    ['Task 1: S7-1500 I/O Fault Isolation Drill', 'Simulate a disconnected analog input module on a training rack; inspect the TIA Portal diagnostic buffer and document the root cause.'],
                    ['Task 2: WinCC Alarm Priority Audit', 'Classify 10 simulated process alarms into ISA-18.2 priority tiers and verify OPC UA tag status in the lab runtime.'],
                  ].map(([title, text]) => (
                    <article key={title} className="flex flex-col gap-2 rounded-lg border border-line p-4"><p className="text-sm font-semibold">{title}</p><p className="text-xs text-muted">{text}</p><div className="flex gap-2"><button type="button" className="rounded border border-line px-3 py-1 text-xs hover:border-pine">Accept</button><button type="button" className="rounded border border-line px-3 py-1 text-xs">Edit</button><button type="button" className="rounded border border-line px-3 py-1 text-xs">Reject</button></div></article>
                  ))}
                </>
              )}
            </section>
          </>
        )}
      </main>

      <footer className="sticky bottom-0 z-10 flex items-center justify-between border-t border-line bg-white px-5 py-4 sm:px-8">
        {step > 1 ? (
          <button type="button" onClick={() => go(step - 1)} className="inline-flex items-center gap-2 rounded-lg border border-line bg-white px-4 py-2.5 text-sm font-semibold text-ink hover:border-pine"><ArrowLeft className="size-4" />Back</button>
        ) : <span />}
        {step === 7 ? (
          <button type="button" onClick={() => { setApproved(true); go(8) }} className="inline-flex items-center gap-2 rounded-lg bg-pine px-5 py-2.5 text-sm font-semibold text-white hover:bg-pine-dark">Approve<Check className="size-4" /></button>
        ) : step < 8 ? (
          <button type="button" onClick={() => go(step + 1)} className="inline-flex items-center gap-2 rounded-lg bg-pine px-5 py-2.5 text-sm font-semibold text-white hover:bg-pine-dark">Next<ArrowRight className="size-4" /></button>
        ) : (
          <button type="button" onClick={() => window.alert(`Downloading approved syllabus v2.3${approved ? '' : ' (draft)'}`)} className="inline-flex items-center gap-2 rounded-lg bg-pine px-5 py-2.5 text-sm font-semibold text-white hover:bg-pine-dark">Download<ArrowRight className="size-4" /></button>
        )}
      </footer>
    </div>
  )
}