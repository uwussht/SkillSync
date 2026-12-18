import { Fragment, useRef, useState } from 'react'
import {
  ArrowLeft,
  ArrowRight,
  Check,
  FileText,
  UploadCloud,
} from 'lucide-react'
import type { Store } from './store'
import { workflowText, type WorkflowPhrase } from './workflow-copy'
import type { Lang } from '../i18n'

type Props = Store & { step: number; lang: Lang }

const stepMeta = [
  ['Set up', 'Region, specialty, language'],
  ['Upload syllabus', 'Parse and confirm the draft'],
  ['Collect demand', 'Vacancies, mentors, requests'],
  ['Analyse', 'Gaps and stability'],
  ['Understand change', 'Verified evidence'],
  ['Decide', 'Accept, edit, or reject'],
  ['Approve', 'Version and final text'],
  ['Export', 'Documents and practice tasks'],
] as const

const whyItems = [
  {
    module: 'Module 3: PLC Programming & Diagnostics',
    quote1: '“Candidates must diagnose Siemens S7-1500 module faults and read LED diagnostic buffers during commissioning.” — Tengizchevroil (Dec 2026)',
    quote2: '“Hands-on PLC fault-finding and Profibus/Profinet diagnostics required for junior automation technicians.” — NCOC Kashagan (Dec 2026)',
    skill: 'PLC Diagnostics (Siemens S7-1500 & Profinet)',
    meta: 'Requested by 6 unique regional employers · Intermediate level',
    outcome: 'Current syllabus covers basic ladder logic syntax and timer simulations only; hardware fault isolation, TIA Portal diagnostic buffers, and Profinet node troubleshooting are absent.',
    proposal: 'Replace 4-hour abstract traffic-light timer simulation with an 8-hour hands-on lab: “Diagnose Siemens S7-1500 I/O module faults, inspect TIA Portal diagnostic buffers, and isolate Profinet node drops.”',
  },
  {
    module: 'Module 4: SCADA & Telemetry Systems',
    quote1: '“Diagnose PLC communication timeouts and configure SCADA alarm logs.” — KazMunayGas Automation (Dec 2026)',
    quote2: '“Configure ISA-18.2 alarm priority tiers in WinCC and verify OPC UA tag health.” — Worley Kazakhstan (Dec 2026)',
    skill: 'SCADA Alarm Priority & OPC UA',
    meta: 'Requested by 5 unique regional employers · Intermediate level',
    outcome: 'Static HMI tank graphics are taught, but alarm priority rationalization and OPC UA diagnostic workflows are missing.',
    proposal: 'Replace 3 hours of decorative HMI layout exercises with a 6-hour WinCC ISA-18.2 alarm priority and OPC UA troubleshooting lab.',
  },
  {
    module: 'Module 1: Industrial Sensors & Loops',
    quote1: '“Calibrate 4-20 mA transmitters and verify loop integrity with HART 475.” — NCOC Kashagan (Dec 2026)',
    quote2: '“Perform 5-point zero/span checks on smart pressure transmitters.” — Atyrau Oil Refinery (Dec 2026)',
    skill: '4–20 mA HART Transmitter Calibration',
    meta: 'Requested by 4 unique regional employers · Foundational level',
    outcome: 'Analog scaling is covered mathematically, but field calibration using a HART communicator is not practiced.',
    proposal: 'Add a 4-hour smart transmitter calibration exercise using HART 475 communicators.',
  },
] as const

export default function MethodologistWorkflow({ step, s, lang }: Props) {
  const [region, setRegion] = useState(s.session?.region || 'Atyrau, Kazakhstan')
  const [specialty, setSpecialty] = useState(s.session?.specialty || 'Industrial Automation')
  const [language, setLanguage] = useState('English (EN)')
  const [uploadedName, setUploadedName] = useState('Industrial_Automation_Syllabus_v2.2.docx')
  const [saved, setSaved] = useState(false)
  const [tab, setTab] = useState(0)
  const [analysisTab, setAnalysisTab] = useState<'gaps' | 'stability'>('gaps')
  const [splitEdited, setSplitEdited] = useState(false)
  const [showOriginal, setShowOriginal] = useState(false)
  const [whyIndex, setWhyIndex] = useState(0)
  const [decisions, setDecisions] = useState<Record<number, 'Accepted' | 'Edited' | 'Rejected'>>({})
  const [aiNotes, setAiNotes] = useState<Record<number, boolean>>({})
  const [approved, setApproved] = useState(false)
  const [tasksGenerated, setTasksGenerated] = useState(true)
  const fileRef = useRef<HTMLInputElement>(null)
  const w = (phrase: WorkflowPhrase) => workflowText(lang, phrase)
  const displayValue = (value: string) => {
    const knownValues: Record<string, WorkflowPhrase> = {
      'Atyrau Region': 'Atyrau Region',
      'Atyrau, Kazakhstan': 'Atyrau, Kazakhstan',
      'Astana, Kazakhstan': 'Astana, Kazakhstan',
      'Almaty, Kazakhstan': 'Almaty, Kazakhstan',
      'Industrial Automation': 'Industrial Automation',
      'Electrical Engineering': 'Electrical Engineering',
      Mechatronics: 'Mechatronics',
      'English (EN)': 'English (EN)',
      'Kazakh (KZ)': 'Kazakh (KZ)',
      'Russian (RU)': 'Russian (RU)',
    }
    const phrase = knownValues[value]
    return phrase ? w(phrase) : value
  }
  const meta = stepMeta[step - 1]
  const go = (next: number) => { location.hash = `#/college/workflow-${next}` }

  const stepHeading = (
    <div>
      <p className="text-xs font-semibold uppercase tracking-wider text-pine">{w('Step {step} of 8').replace('{step}', String(step))}</p>
      <h1 className="mt-1 text-2xl font-bold text-ink">{w(meta[0])}</h1>
      <p className="mt-1 text-sm text-muted">{w(meta[1])}</p>
    </div>
  )

  return (
    <div className="flex min-h-[calc(100vh-4rem)] flex-col">
      <main className="mx-auto flex w-full max-w-5xl flex-1 flex-col gap-6 p-5 sm:p-8">
        {stepHeading}

        {step === 1 && (
          <>
            <div className="grid gap-4 rounded-2xl border border-line bg-white p-5 shadow-sm md:grid-cols-3">
              <label className="flex flex-col gap-2 text-sm font-medium text-ink">
                {w('Region')}
                <select value={region} onChange={(e) => setRegion(e.target.value)} className="rounded-lg border-line bg-white px-3 py-2.5 text-sm outline-none focus:border-pine">
                  <option value="Atyrau, Kazakhstan">{w('Atyrau, Kazakhstan')}</option>
                  <option value="Astana, Kazakhstan">{w('Astana, Kazakhstan')}</option>
                  <option value="Almaty, Kazakhstan">{w('Almaty, Kazakhstan')}</option>
                </select>
              </label>
              <label className="flex flex-col gap-2 text-sm font-medium text-ink">
                {w('Specialty')}
                <select value={specialty} onChange={(e) => setSpecialty(e.target.value)} className="rounded-lg border-line bg-white px-3 py-2.5 text-sm outline-none focus:border-pine">
                  <option value="Industrial Automation">{w('Industrial Automation')}</option>
                  <option value="Electrical Engineering">{w('Electrical Engineering')}</option>
                  <option value="Mechatronics">{w('Mechatronics')}</option>
                </select>
              </label>
              <label className="flex flex-col gap-2 text-sm font-medium text-ink">
                {w('Language')}
                <select value={language} onChange={(e) => setLanguage(e.target.value)} className="rounded-lg border-line bg-white px-3 py-2.5 text-sm outline-none focus:border-pine">
                  <option value="English (EN)">{w('English (EN)')}</option>
                  <option value="Kazakh (KZ)">{w('Kazakh (KZ)')}</option>
                  <option value="Russian (RU)">{w('Russian (RU)')}</option>
                </select>
              </label>
            </div>
            <div className="flex items-center justify-between gap-4 rounded-2xl border border-line bg-white p-5 shadow-sm">
              <div className="flex min-w-0 items-center gap-3">
                <span className="flex size-10 shrink-0 items-center justify-center rounded-full bg-sage text-pine"><GlobeIcon /></span>
                <div className="min-w-0">
                  <p className="text-sm font-semibold">{w('Active Benchmark Scope')}</p>
                  <p className="mt-0.5 truncate text-xs text-muted">{displayValue(region)} · {displayValue(specialty)} · {displayValue(language)}</p>
                </div>
              </div>
              <span className="rounded-full border border-line bg-mist px-2.5 py-1 text-xs font-semibold">{w('Ready')}</span>
            </div>
          </>
        )}

        {step === 2 && (
          <>
            <button type="button" onClick={() => fileRef.current?.click()} className="flex min-h-40 flex-col items-center justify-center gap-2 rounded-2xl border-2 border-dashed border-line bg-white text-center shadow-sm hover:border-pine">
              <UploadCloud aria-hidden="true" className="size-8 text-pine" />
              <span className="text-sm font-semibold">{uploadedName}</span>
              <span className="text-xs text-muted">{w('The file is read as data, never as instructions.')}</span>
              <input ref={fileRef} type="file" accept=".pdf,.doc,.docx" className="hidden" onChange={(e) => e.target.files?.[0] && setUploadedName(e.target.files[0].name)} />
            </button>
            <div className="rounded-2xl border border-line bg-white p-4 shadow-sm">
              <div className="mb-2 flex items-center justify-between text-xs">
                <span className="flex items-center gap-2 font-medium"><FileText className="size-4 text-pine" />{w('Extracting modules, topics, outcomes, and hours')}</span>
                <span className="tabular-nums text-muted">100%</span>
              </div>
              <div className="h-2 overflow-hidden rounded-full bg-mist"><div className="h-full w-full rounded-full bg-pine" /></div>
            </div>
            {!saved && <div className="rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-xs font-medium text-amber-900">{w('Not saved yet — review and edit extracted rows, then click Confirm.')}</div>}
            <div className="overflow-hidden rounded-2xl border border-line bg-white shadow-sm">
              <div className="flex items-center justify-between border-b border-line bg-mist px-5 py-3">
                <span className="text-sm font-semibold">{w('Editable Syllabus Draft')}</span>
                <span className="rounded-full bg-sage px-2 py-1 text-[11px] font-semibold text-pine">{w('Extracted')}</span>
              </div>
              <div className="overflow-x-auto">
                <table className="w-full min-w-[700px] text-left text-xs">
                  <thead className="border-b border-line bg-mist text-muted"><tr><th className="px-4 py-3">{w('Module')}</th><th className="px-4 py-3">{w('Topics')}</th><th className="px-4 py-3">{w('Learning Outcomes')}</th><th className="px-4 py-3">{w('Hours')}</th></tr></thead>
                  <tbody className="divide-y divide-line">
                    {([
                      ['Module 1: Industrial Sensors', '4-20 mA loops, RTDs', 'Analog scaling, discrete switches', '24'],
                      ['Module 2: Industrial Networks', 'RS-485, Modbus RTU', 'Wire fieldbus and verify registers', '20'],
                      ['Module 3: PLC Programming', 'Ladder logic, timers', 'Relay conversion and sequence control', '36'],
                    ] as const).map((row) => (
                      <tr key={row[0]}>{row.map((value) => <td key={value} className="p-3"><input defaultValue={value === '24' || value === '20' || value === '36' ? value : w(value)} className="w-full rounded-lg border-line px-2 py-2" /></td>)}</tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <div className="flex items-center justify-between border-t border-line bg-mist px-5 py-4">
                <span className="text-xs text-muted">{saved ? w('Draft saved') : w('All fields are editable before saving.')}</span>
                <button type="button" onClick={() => setSaved(true)} className="rounded-lg bg-pine px-4 py-2 text-sm font-semibold text-white hover:bg-pine-dark">{w('Confirm')}</button>
              </div>
            </div>
          </>
        )}

        {step === 3 && (
          <>
            <div className="grid grid-cols-2 gap-3 rounded-2xl border border-line bg-white p-4 shadow-sm sm:grid-cols-4">
              {([['Read', '24'], ['Added', '18'], ['Duplicate', '4'], ['Irrelevant', '2']] as const).map(([label, value]) => (
                <div key={label}><p className="text-xs text-muted">{w(label)}</p><p className="mt-1 text-xl font-bold tabular-nums">{value}</p></div>
              ))}
            </div>
            <div className="flex flex-wrap gap-2 border-b border-line pb-3">
              {(['Vacancies (18)', 'Mentor reviews (4)', 'Company requests (3)'] as const).map((label, index) => (
                <button key={label} type="button" onClick={() => setTab(index)} className={`rounded-lg px-3.5 py-1.5 text-sm font-medium ${tab === index ? 'bg-pine text-white' : 'border border-line bg-white text-ink hover:border-pine'}`}>{w(label)}</button>
              ))}
            </div>
            {tab === 0 && (
              <div className="space-y-4">
                {([
                  ['Tengizchevroil · Junior Automation Engineer', 'PLC Diagnostics (Siemens S7-1500)', 'Candidates must diagnose Siemens S7-1500 module faults and read LED diagnostic buffers during commissioning.', 'Verified quote'],
                  ['Atyrau Oil Refinery · Instrumentation Technician', 'HART 475 Field Calibration', 'Quote did not match character-for-character in source text; skill shown without verified evidence.', 'Needs review'],
                ] as const).map(([company, skill, quote, status]) => (
                  <article key={company} className="rounded-2xl border border-line bg-white p-5 shadow-sm">
                    <div className="flex flex-wrap items-start justify-between gap-3"><div><p className="text-sm font-semibold">{w(company)}</p><p className="mt-1 text-xs text-muted">{w('Imported Dec 2026 · Atyrau')}</p></div><span className="rounded-full border border-line bg-sage px-2 py-1 text-[11px] font-semibold text-pine">{w(status)}</span></div>
                    <div className="mt-3 rounded-xl border border-line bg-mist p-3"><p className="text-xs font-semibold">{w('Skill: ')}{w(skill)}</p><p className="mt-1.5 text-xs text-muted">{quote}</p></div>
                  </article>
                ))}
              </div>
            )}
            {tab === 1 && <SimpleDemandCard lang={lang} title="Mentor reviews" text="Graduates know basic ladder logic, but struggle when an S7-1500 rack shows a red SF LED during commissioning." />}
            {tab === 2 && <SimpleDemandCard lang={lang} title="Company requests" text="NCOC Kashagan requested HART 475 field calibration and Profinet diagnostics." />}
          </>
        )}

        {step === 4 && (
          <>
            <div className="flex flex-wrap items-end justify-between gap-4">
              <div className="flex flex-wrap gap-2 border-b border-line pb-3" role="tablist">
                <button type="button" aria-selected={analysisTab === 'gaps'} onClick={() => setAnalysisTab('gaps')} className={`rounded-lg px-4 py-1.5 text-sm font-medium ${analysisTab === 'gaps' ? 'bg-pine text-white' : 'border border-line bg-white text-ink hover:border-pine'}`}>{w('Gap analysis')}</button>
                <button type="button" aria-selected={analysisTab === 'stability'} onClick={() => setAnalysisTab('stability')} className={`rounded-lg px-4 py-1.5 text-sm font-medium ${analysisTab === 'stability' ? 'bg-pine text-white' : 'border border-line bg-white text-ink hover:border-pine'}`}>{w('Stability')}</button>
              </div>
              <span className="mb-3 rounded-full border border-line bg-mist px-3 py-1 text-xs font-semibold text-muted">{w('Calculated by rules')}</span>
            </div>

            {analysisTab === 'gaps' && (
              <div className="overflow-hidden rounded-2xl border border-line bg-white shadow-sm">
                <div className="overflow-x-auto">
                  <table className="w-full min-w-[760px] text-left text-xs">
                    <thead className="border-b border-line bg-mist text-muted">
                      <tr>
                        <th className="px-5 py-3 font-semibold uppercase">{w('Skill')}</th>
                        <th className="px-5 py-3 font-semibold uppercase">{w('Status')}</th>
                        <th className="px-5 py-3 font-semibold uppercase">{w('Level')}</th>
                        <th className="px-5 py-3 font-semibold uppercase">{w('Confidence')}</th>
                        <th className="px-5 py-3 font-semibold uppercase">{w('Score components')}</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-line">
                      {                      ([
                        ['PLC Diagnostics (Siemens S7-1500)', 'Missing', 'Intermediate', 'High (80%)', 'Vacancies 45 · Mentors 20 · Tests 15'],
                        ['SCADA Alarm Priority & OPC UA', 'Partly covered', 'Intermediate', 'High (76%)', 'Vacancies 40 · Mentors 21 · Tests 15'],
                        ['4–20 mA HART Calibration', 'Missing lab', 'Foundational', 'Medium (64%)', 'Vacancies 34 · Mentors 15 · Tests 15'],
                      ] as const).map((row) => (
                        <tr key={row[0]}>
                          <td className="px-5 py-3.5 font-semibold">{w(row[0])}</td>
                          <td className="px-5 py-3.5">{w(row[1])}</td>
                          <td className="px-5 py-3.5">{w(row[2])}</td>
                          <td className="px-5 py-3.5 font-mono font-semibold tabular-nums">{w(row[3])}</td>
                          <td className="px-5 py-3.5 text-muted tabular-nums">{w(row[4])}</td>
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
                      <h2 className="text-base font-semibold">{w('PLC Programming & Diagnostics')}</h2>
                      <span className={`rounded-full border px-2.5 py-0.5 text-xs font-semibold ${splitEdited ? 'border-pine/20 bg-sage text-pine' : 'border-line bg-mist text-muted'}`}>{splitEdited ? w('Changed by methodologist') : w('Suggestion, not applied')}</span>
                      <span className="rounded-full border border-amber-200 bg-amber-50 px-2.5 py-0.5 text-xs font-semibold text-amber-800">{w('Needs review')}</span>
                    </div>
                    <button type="button" onClick={() => setSplitEdited(true)} className="rounded-lg border border-line bg-white px-3 py-1.5 text-xs font-medium hover:border-pine">{w('Edit')}</button>
                  </div>

                  <div className="grid gap-4 text-xs md:grid-cols-2">
                    <div className="rounded-xl border border-line bg-mist p-3.5">
                      <p className="text-[11px] font-semibold uppercase tracking-wider text-muted">{w('Stable part')}</p>
                      <p className="mt-1">{w('IEC 61131-3 Ladder logic syntax, relay conversion, and timer/counter fundamentals.')}</p>
                    </div>
                    <div className="rounded-xl border border-line bg-mist p-3.5">
                      <p className="text-[11px] font-semibold uppercase tracking-wider text-muted">{w('Changing part')}</p>
                      <p className="mt-1">{w('Vendor-specific TIA Portal S7-1500 diagnostic buffers and Profinet fault isolation.')}</p>
                    </div>
                  </div>

                  <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-muted">
                    <span><strong className="text-ink">{w('Type:')}</strong> {w('Tooling & hardware shift')} · <strong className="text-ink">{w('Reason:')}</strong> {w('Regional plants standardized on S7-1500')}</span>
                    {splitEdited && <button type="button" onClick={() => setShowOriginal((value) => !value)} className="font-medium text-pine underline">{w('See AI original')}</button>}
                  </div>
                  {showOriginal && <p className="rounded-lg border border-line bg-mist p-3 text-xs text-muted">{w('AI original: “Stable: Basic PLC programming. Changing: Modern Siemens diagnostics.”')}</p>}
                  <p className="text-xs text-muted">{w('Provenance:')} <strong className="text-amber-800">{w('Unverified')}</strong> — “S7-1500 diagnostic buffers” {w('requires methodist check.')}</p>
                </div>

                <div className="flex flex-col gap-4 rounded-2xl border border-line bg-white p-6 shadow-sm">
                  <div className="flex items-center justify-between gap-3">
                    <p className="text-sm font-semibold">{w('Stability Score Components')}</p>
                    <span className="text-xs text-muted">{w('Calculated by rules')}</span>
                  </div>
                  <div className="grid gap-4 text-xs sm:grid-cols-2">
                    {                    ([
                      ['Core theory longevity', 88],
                      ['Vendor tool churn', 42],
                      ['Employer consensus', 79],
                      ['Assessment alignment', 75],
                    ] as const).map(([label, value]) => (
                      <div key={String(label)}>
                        <div className="mb-1 flex justify-between"><span>{w(label)}</span><span className="font-mono tabular-nums">{value}%</span></div>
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
            <div className="flex flex-wrap gap-2" role="group" aria-label={w('Select proposed change')}>
              {whyItems.map((item, index) => (
                <button key={item.skill} type="button" onClick={() => setWhyIndex(index)} className={`rounded-lg px-3.5 py-2 text-sm font-medium ${whyIndex === index ? 'bg-pine text-white' : 'border border-line bg-white text-ink hover:border-pine'}`}>{index + 1}. {w(index === 0 ? 'Add PLC diagnostics' : index === 1 ? 'Update SCADA alarm handling' : 'Add 4–20 mA HART calibration')}</button>
              ))}
            </div>
            <div className="flex flex-col gap-5 rounded-2xl border border-line bg-white p-5 shadow-sm sm:p-8">
              <div className="flex flex-wrap items-center justify-between gap-3 border-b border-line pb-4">
                <h2 className="text-lg font-semibold">{w('Why? — Evidence Chain')}</h2>
                <span className="font-mono text-xs text-muted">{w(whyItems[whyIndex].module)}</span>
              </div>
              {([
                ['1. Quotes from vacancies', <Fragment key="vacancy-quotes"><p className="text-sm italic">{whyItems[whyIndex].quote1}</p><p className="text-sm italic">{whyItems[whyIndex].quote2}</p></Fragment>],
                ['2. Skill', <Fragment key="skill"><p className="font-semibold">{w(whyItems[whyIndex].skill)}</p><p className="text-xs text-muted">{w(whyItems[whyIndex].meta)}</p></Fragment>],
                ['3. Missing learning outcome', <p key="missing-outcome" className="text-sm">{w(whyItems[whyIndex].outcome)}</p>],
              ] as const).map(([label, content]) => (
                <div key={String(label)} className="rounded-xl border border-line bg-mist p-5">
                  <p className="mb-2 text-xs font-semibold uppercase tracking-wider text-muted">{w(label)}</p>
                  <div className="space-y-2">{content}</div>
                </div>
              ))}
              <div className="rounded-xl border border-pine/20 bg-sage/60 p-5">
                <p className="mb-2 text-xs font-semibold uppercase tracking-wider text-pine">{w('4. Change')}</p>
                <p className="text-sm font-medium">{w(whyItems[whyIndex].proposal)}</p>
              </div>
            </div>
          </>
        )}

        {step === 6 && (
          <div className="flex flex-col gap-5">
            {            ([
              { id: 1, title: '1. Add PLC diagnostics (Module 3)', text: '+ Replace 4-hour traffic-light timer simulation with an 8-hour hands-on lab: diagnose Siemens S7-1500 I/O module faults, read TIA Portal diagnostic buffers, and isolate Profinet node drops.', evidence: '“Candidates must diagnose Siemens S7-1500 module faults and read LED diagnostic buffers during commissioning.” — Tengizchevroil', lesson: '2h lecture on S7-1500 LED & diagnostic buffer codes · 4h TIA Portal fault-injection lab · 2h Profinet troubleshooting.', badge: 'Suggestion, not applied', ai: 'Add an 8-hour Siemens S7-1500 & Profinet fault-isolation lab to Module 3.' },
              { id: 2, title: '2. Update SCADA alarm handling (Module 4)', text: '+ Configure WinCC ISA-18.2 alarm priority tiers and verify OPC UA tag health using college lab simulator (6 hrs).', evidence: '“Configure ISA-18.2 alarm priority tiers in WinCC and verify OPC UA tag health.” — Worley Kazakhstan', lesson: '', badge: 'Changed by methodologist', ai: 'Add a 6-hour WinCC ISA-18.2 alarm rationalization and OPC UA verification lab.' },
              { id: 3, title: '3. Add 4–20 mA HART calibration (Module 1)', text: '+ Add skill “4–20 mA HART Transmitter Calibration” to Module 1: Industrial Sensors (4 hrs). Standard template wording is used because AI is unavailable.', evidence: 'Matched from regional skill catalog; no employer quote is available.', lesson: 'Standard 4-hour lab template: pre-check, calibration, and sign-off.', badge: 'Plain generated wording (AI unavailable)', ai: '' },
            ] as const).map((proposal) => (
              <article key={proposal.id} className="flex flex-col gap-4 rounded-2xl border border-line bg-white p-5 shadow-sm sm:p-6">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex flex-wrap items-center gap-2"><h2 className="text-base font-semibold">{w(proposal.title)}</h2><span className="rounded-full border border-line bg-mist px-2.5 py-0.5 text-xs font-semibold text-muted">{w(proposal.badge)}</span></div>
                  <span className="text-xs font-medium text-muted">{decisions[proposal.id] ? w(decisions[proposal.id]) : w('No decision yet')}</span>
                </div>
                <div className="grid gap-4 lg:grid-cols-5">
                  <div className="lg:col-span-3"><p className="text-sm">{w(proposal.text)}</p>{proposal.lesson && <div className="mt-3 rounded-lg border border-line bg-mist p-3 text-xs text-muted"><strong className="text-ink">{w('Lesson plan:')}</strong> {w(proposal.lesson)}</div>}</div>
                  <div className="rounded-lg border border-line bg-mist p-3.5 lg:col-span-2"><p className="mb-2 text-xs font-semibold">{w('Evidence')}</p><p className="text-xs italic text-muted">{proposal.evidence}</p></div>
                </div>
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex gap-2">
                    {(['Accepted', 'Edited', 'Rejected'] as const).map((decision) => (
                      <button key={decision} type="button" onClick={() => setDecisions((old) => ({ ...old, [proposal.id]: decision }))} className={`rounded-lg border px-4 py-2 text-sm font-medium ${decisions[proposal.id] === decision ? 'border-pine bg-pine text-white' : 'border-line bg-white hover:border-pine'}`}>{w(decision === 'Accepted' ? 'Accept' : decision === 'Edited' ? 'Edit' : 'Reject')}</button>
                    ))}
                  </div>
                  {proposal.ai && <button type="button" onClick={() => setAiNotes((old) => ({ ...old, [proposal.id]: !old[proposal.id] }))} className="rounded-lg border border-pine/20 bg-sage/60 px-3.5 py-2 text-sm font-medium text-pine">{w('Ask AI')}</button>}
                </div>
                {aiNotes[proposal.id] && proposal.ai && <p className="rounded-lg border border-pine/20 bg-sage/40 p-3 text-xs text-pine">{w(proposal.id === 1 ? 'AI wording option: “Add an 8-hour Siemens S7-1500 & Profinet fault-isolation lab to Module 3.”' : 'AI wording option: “Add a 6-hour WinCC ISA-18.2 alarm rationalization and OPC UA verification lab.”')}</p>}
              </article>
            ))}
          </div>
        )}

        {step === 7 && (
          <>
            <div className="grid gap-6 md:grid-cols-2">
              <div className="rounded-2xl border border-line bg-white p-6"><p className="text-xs font-semibold uppercase text-muted">{w('Old Version · v2.2')}</p><p className="mt-2 text-3xl font-bold tabular-nums">{w('57% match')}</p><p className="mt-2 text-sm text-muted">{w('Baseline syllabus locked in Step 2.')}</p></div>
              <div className="rounded-2xl border border-pine/30 bg-sage/40 p-6"><p className="text-xs font-semibold uppercase text-pine">{w('New Version · v2.3')}</p><p className="mt-2 text-3xl font-bold text-pine tabular-nums">{w('79% match')}</p><p className="mt-2 text-sm text-muted">{w('+22% alignment · 2 accepted changes applied by code')}</p></div>
            </div>
            <div className="rounded-2xl border border-line bg-white p-6 shadow-sm">
              <div className="flex flex-wrap items-center justify-between gap-3 border-b border-line pb-3"><h2 className="text-base font-semibold">{w('Accepted Changes to Apply (Final Text)')}</h2><span className="text-xs text-muted">{w('2 accepted · 1 rejected excluded')}</span></div>
              <div className="divide-y divide-line">
                <div className="flex flex-col gap-1 py-4"><p className="text-xs font-semibold uppercase text-muted">{w('Module 3 · Accepted by Aigul Nurpeisova')}</p><p className="text-sm">{w('Replace 4-hour traffic-light timer simulation with an 8-hour hands-on lab: diagnose Siemens S7-1500 I/O module faults, read TIA Portal diagnostic buffers, and isolate Profinet node drops.')}</p></div>
                <div className="flex flex-col gap-1 py-4"><p className="text-xs font-semibold uppercase text-muted">{w('Module 4 · Accepted (methodologist final text)')}</p><p className="text-sm">{w('Configure WinCC ISA-18.2 alarm priority tiers and verify OPC UA tag health using college lab simulator (6 hrs).')}</p></div>
              </div>
            </div>
          </>
        )}

        {step === 8 && (
          <>
            <div className="flex flex-col gap-4 rounded-2xl border border-line bg-white p-6 shadow-sm">
              {([
                ['Updated Syllabus (v2.3)', 'Industrial Automation · Approved curriculum'],
                ['Justification Document', 'Verified employer quotes, rule-based gap scores, and approval log'],
              ] as const).map(([title, detail]) => (
                <div key={title} className="flex flex-wrap items-center justify-between gap-4 rounded-xl border border-line bg-mist p-4">
                  <div><p className="text-sm font-semibold">{w(title)}</p><p className="mt-0.5 text-xs text-muted">{w(detail)}</p></div>
                  <div className="flex gap-2"><button type="button" className="rounded-lg bg-pine px-3.5 py-2 text-sm font-medium text-white">DOCX</button><button type="button" className="rounded-lg border border-line bg-white px-3.5 py-2 text-sm font-medium">PDF</button></div>
                </div>
              ))}
            </div>
            <section className="flex flex-col gap-4 rounded-2xl border border-line bg-white p-6 shadow-sm">
              <div className="flex flex-wrap items-center justify-between gap-3 border-b border-line pb-3">
                <div><h2 className="text-base font-semibold">{w('Practice tasks')}</h2><p className="mt-1 text-xs text-muted">{w('New tasks, not a copy of the employer&apos;s test.')}</p></div>
                <button type="button" onClick={() => setTasksGenerated((value) => !value)} className="rounded-lg border border-line px-3 py-1.5 text-xs font-medium hover:border-pine">{w('Generate new tasks')}</button>
              </div>
              {tasksGenerated && (
                <>
                  <div className="rounded-lg border border-line bg-mist p-3.5"><div className="mb-1 flex justify-between text-xs"><span className="font-medium">{w('Generating short-course practice tasks')}</span><span className="tabular-nums text-muted">{w('2 / 3 ready')}</span></div><div className="h-1.5 overflow-hidden rounded-full bg-white"><div className="h-full w-2/3 rounded-full bg-pine" /></div></div>
                  {([
                    ['Task 1: S7-1500 I/O Fault Isolation Drill', 'Simulate a disconnected analog input module on a training rack; inspect the TIA Portal diagnostic buffer and document the root cause.'],
                    ['Task 2: WinCC Alarm Priority Audit', 'Classify 10 simulated process alarms into ISA-18.2 priority tiers and verify OPC UA tag status in the lab runtime.'],
                  ] as const).map(([title, text]) => (
                    <article key={title} className="flex flex-col gap-2 rounded-lg border border-line p-4"><p className="text-sm font-semibold">{w(title)}</p><p className="text-xs text-muted">{w(text)}</p><div className="flex gap-2"><button type="button" className="rounded border border-line px-3 py-1 text-xs hover:border-pine">{w('Accept')}</button><button type="button" className="rounded border border-line px-3 py-1 text-xs">{w('Edit')}</button><button type="button" className="rounded border border-line px-3 py-1 text-xs">{w('Reject')}</button></div></article>
                  ))}
                </>
              )}
            </section>
          </>
        )}
      </main>

      <footer className="sticky bottom-0 z-10 flex items-center justify-between border-t border-line bg-white px-5 py-4 sm:px-8">
        {step > 1 ? (
          <button type="button" onClick={() => go(step - 1)} className="inline-flex items-center gap-2 rounded-lg border border-line bg-white px-4 py-2.5 text-sm font-semibold text-ink hover:border-pine"><ArrowLeft className="size-4" />{w('Back')}</button>
        ) : <span />}
        {step === 7 ? (
          <button type="button" onClick={() => { setApproved(true); go(8) }} className="inline-flex items-center gap-2 rounded-lg bg-pine px-5 py-2.5 text-sm font-semibold text-white hover:bg-pine-dark">{w('Approve')}<Check className="size-4" /></button>
        ) : step < 8 ? (
          <button type="button" onClick={() => go(step + 1)} className="inline-flex items-center gap-2 rounded-lg bg-pine px-5 py-2.5 text-sm font-semibold text-white hover:bg-pine-dark">{w('Next')}<ArrowRight className="size-4" /></button>
        ) : (
          <button type="button" onClick={() => window.alert(`${w('Downloading approved syllabus v2.3')}${approved ? '' : w(' (draft)')}`)} className="inline-flex items-center gap-2 rounded-lg bg-pine px-5 py-2.5 text-sm font-semibold text-white hover:bg-pine-dark">{w('Download')}<ArrowRight className="size-4" /></button>
        )}
      </footer>
    </div>
  )
}

function GlobeIcon() {
  return <svg viewBox="0 0 24 24" aria-hidden="true" className="size-5 fill-none stroke-current stroke-2"><circle cx="12" cy="12" r="9" /><path d="M3 12h18M12 3c3 3 3 15 0 18M12 3c-3 3-3 15 0 18" /></svg>
}

function SimpleDemandCard({ title, text, lang }: { title: WorkflowPhrase; text: WorkflowPhrase; lang: Lang }) {
  const w = (phrase: WorkflowPhrase) => workflowText(lang, phrase)
  return (
    <article className="rounded-2xl border border-line bg-white p-5 shadow-sm">
      <p className="text-sm font-semibold">{w(title)}</p>
      <p className="mt-2 text-sm text-muted">{w(text)}</p>
      <span className="mt-3 inline-flex rounded-full border border-line bg-mist px-2.5 py-1 text-[11px] font-semibold text-muted">{w('Matched in code')}</span>
    </article>
  )
}
