// SAMPLE DATA. All organizations and people are fictional.
// Structured for straightforward replacement with backend API endpoints.
export type L = [string, string, string] // en, ru, kk
export type Level = 'Beginner' | 'Middle' | 'Senior'
export type Skill = { id: string; name: L; module: string; covered: boolean; quote: string; mentor: boolean; statusHint?: 'covered' | 'improve' | 'missing' }
export type Vacancy = { id: string; employer: string; title: string; date: string; skills: string[]; quote: string; status: 'relevant' | 'irrelevant' | 'duplicate'; note?: L }
export type Module = { id: string; name: L; theory: number; practice: number; topics: { name: L; locked: boolean }[] }
export type Teacher = { id: string; name: string; skills: string[]; level: Level; languages: string[]; max: number; assigned: number }
export type Task = { n: number; skill: string; level: Level; points: number; quote: string; status: 'covered' | 'partly' | 'none' }

export type Specialty = {
  id: string
  code: string
  name: L
  region: string
  department: L
  outcomes: L[]
  moduleIds: string[]
}

export type EmployerRequirement = {
  id: string
  company: string
  date: string
  kind: 'skills' | 'role' | 'practical'
  position: string
  technicalSkills: string[]
  softSkills: string[]
  tools: string[]
  competencies: string
  practicalTask: string
  level: Level
}

export type PracticalAssignment = {
  id: string
  skillId: string
  moduleId: string
  title: L
  taskText: L
  tools: string
  durationHours: number
  expectedOutcome: L
  approved: boolean
}

export type SupplementaryResource = {
  id: string
  platform: 'Astana Hub' | 'Coursera' | 'Alison' | 'freeCodeCamp'
  title: string
  skillIds: string[]
  description: L
  url: string
}

export type NotificationItem = {
  id: string
  audience: 'college' | 'company' | 'all'
  title: L
  body: L
  date: string
  read: boolean
}

export const specialties: Specialty[] = [
  {
    id: 'sp-ia',
    code: '07140900',
    name: ['Industrial Automation & Control', 'Автоматизация и управление (промышленность)', 'Өнеркәсіптік автоматтандыру және басқару'],
    region: 'Atyrau',
    department: ['Faculty of Automation & Engineering', 'Кафедра автоматизации и инженерии', 'Автоматтандыру және инженерия кафедрасы'],
    outcomes: [
      ['Calibrate industrial sensors and transducers', 'Калибровать промышленные датчики и преобразователи', 'Өнеркәсіптік датчиктерді калибрлеу'],
      ['Develop basic Ladder Logic (LAD) control programs', 'Разрабатывать базовые программы управления на языке LAD', 'LAD тілінде базалық басқару бағдарламаларын жазу'],
      ['Apply electrical safety standards on industrial equipment', 'Применять стандарты электробезопасности на оборудовании', 'Жабдықта электр қауіпсіздігі стандарттарын қолдану'],
    ],
    moduleIds: ['m1', 'm2', 'm3', 'm4'],
  },
  {
    id: 'sp-cs',
    code: '06130100',
    name: ['Software & Industrial IT Systems', 'Программное обеспечение и промышленные ИТ-системы', 'Бағдарламалық қамтамасыз ету және өнеркәсіптік АТ жүйелері'],
    region: 'Atyrau',
    department: ['Department of Applied Computing', 'Кафедра прикладной информатики', 'Қолданбалы информатика кафедрасы'],
    outcomes: [
      ['Configure industrial telemetry protocols and data logging', 'Настраивать протоколы промышленной телеметрии и сбор данных', 'Өнеркәсіптік телеметрия хаттамаларын баптау'],
      ['Build operator HMI/SCADA dashboards and alerts', 'Создавать операторские панели HMI/SCADA и сигналы тревоги', 'HMI/SCADA оператор панельдерін жасау'],
    ],
    moduleIds: ['m2', 'm3'],
  },
]

export const skills: Skill[] = [
  { id: 'plcdiag', name: ['PLC diagnostics', 'Диагностика ПЛК', 'ПЛК диагностикасы'], module: 'm2', covered: false, quote: 'PLC diagnostics', mentor: true, statusHint: 'missing' },
  { id: 'scada', name: ['SCADA systems', 'SCADA-системы', 'SCADA жүйелері'], module: 'm3', covered: false, quote: 'работа со SCADA', mentor: true, statusHint: 'improve' },
  { id: 'modbus', name: ['Industrial networks (Modbus)', 'Промышленные сети (Modbus)', 'Өнеркәсіптік желілер (Modbus)'], module: 'm3', covered: false, quote: 'Modbus', mentor: false, statusHint: 'missing' },
  { id: 'ladder', name: ['Ladder programming', 'Программирование LAD', 'LAD бағдарламалау'], module: 'm2', covered: true, quote: 'Ladder programming', mentor: true, statusHint: 'covered' },
  { id: 'sensor', name: ['Sensor calibration', 'Калибровка датчиков', 'Датчиктерді калибрлеу'], module: 'm1', covered: true, quote: 'калибровка датчиков', mentor: false, statusHint: 'covered' },
  { id: 'safety', name: ['Electrical safety', 'Электробезопасность', 'Электр қауіпсіздігі'], module: 'm4', covered: true, quote: 'электр қауіпсіздігі', mentor: true, statusHint: 'covered' },
]

export const modules: Module[] = [
  { id: 'm1', name: ['Sensors and measurement', 'Датчики и измерения', 'Датчиктер және өлшеулер'], theory: 30, practice: 42, topics: [
    { name: ['Sensor types', 'Типы датчиков', 'Датчик түрлері'], locked: true }, { name: ['Calibration', 'Калибровка', 'Калибрлеу'], locked: false }] },
  { id: 'm2', name: ['Automation and PLC', 'Автоматизация и ПЛК', 'Автоматтандыру және ПЛК'], theory: 36, practice: 54, topics: [
    { name: ['PLC architecture', 'Архитектура ПЛК', 'ПЛК архитектурасы'], locked: true }, { name: ['Ladder logic', 'Язык LAD', 'LAD тілі'], locked: false }, { name: ['Relay logic history', 'История релейной логики', 'Релелік логика тарихы'], locked: false }] },
  { id: 'm3', name: ['Process control', 'Управление процессами', 'Процестерді басқару'], theory: 32, practice: 40, topics: [
    { name: ['PID control', 'ПИД-регулирование', 'ПИД реттеу'], locked: true }, { name: ['Analog recorders', 'Аналоговые самописцы', 'Аналогтық өзіжазғыштар'], locked: false }] },
  { id: 'm4', name: ['Safety and maintenance', 'Безопасность и обслуживание', 'Қауіпсіздік және қызмет көрсету'], theory: 24, practice: 30, topics: [
    { name: ['Electrical safety', 'Электробезопасность', 'Электр қауіпсіздігі'], locked: true }] },
]

const employers = ['Caspian Energy', 'Ural Automation', 'Steppe Control Systems', 'West Instruments', 'Delta Process', 'Aral Engineering', 'Sagyz Service']
const day = (ago: number) => new Date(Date.now() - ago * 864e5).toISOString().slice(0, 10)
const rows: [number, number, string][] = [
  [0, 10, 'plcdiag scada'], [1, 20, 'plcdiag ladder'], [2, 35, 'plcdiag modbus'], [3, 40, 'plcdiag sensor'], [4, 55, 'plcdiag scada'], [5, 120, 'plcdiag safety'],
  [0, 15, 'scada modbus'], [1, 25, 'scada'], [6, 30, 'scada safety'], [2, 45, 'modbus ladder'], [3, 60, 'ladder sensor'], [4, 70, 'sensor safety'],
  [5, 100, 'ladder'], [6, 12, 'sensor'], [0, 80, 'safety'], [1, 95, 'ladder safety'], [2, 8, 'sensor'], [3, 130, 'modbus'],
]
const jobs = ['Automation technician', 'Техник КИПиА', 'Электрик-автоматчик']
const real: Vacancy[] = rows.map(([e, ago, s], i) => ({
  id: `v${i + 1}`, employer: employers[e], title: jobs[i % 3], date: day(ago), skills: s.split(' '),
  quote: s.split(' ').map((k) => skills.find((x) => x.id === k)!.quote).join('; '), status: 'relevant',
}))
const dups: Vacancy[] = [0, 1, 6].map((n, i) => ({ ...real[n], id: `d${i + 1}`, status: 'duplicate', note: ['Same employer, title and text', 'Тот же работодатель, должность и текст', 'Жұмыс беруші, лауазым және мәтін бірдей'] }))
const other: Vacancy[] = ['Бухгалтер', 'Sales manager', 'Аспаз', 'Водитель'].map((title, i) => ({
  id: `x${i + 1}`, employer: employers[i], title, date: day(20 + i), skills: [], quote: '', status: 'irrelevant',
  note: ['Not an automation role', 'Не относится к автоматизации', 'Автоматтандыруға қатысы жоқ'],
}))
export const vacancies = [...real, ...dups, ...other]

export const reviews = [
  { mentor: 'Mentor A', text: 'Graduates cannot do PLC diagnostics on site.' },
  { mentor: 'Mentor B', text: 'Практикантам не хватает опыта работы со SCADA.' },
  { mentor: 'Mentor C', text: 'Ladder programming is taught well.' },
  { mentor: 'Mentor D', text: 'Студенттер электр қауіпсіздігін жақсы біледі.' },
  { mentor: 'Mentor E', text: 'More fault finding practice with PLC diagnostics is needed.' },
]

const T = (name: string, s: string, level: Level, languages: string, max: number, assigned: number, id: string): Teacher => ({ id, name, skills: s.split(' '), level, languages: languages.split(' '), max, assigned })
export const teachers: Teacher[] = [
  T('Teacher 1', 'plcdiag ladder', 'Senior', 'KK RU', 720, 600, 't1'), T('Teacher 2', 'ladder sensor', 'Middle', 'KK', 720, 500, 't2'),
  T('Teacher 3', 'scada modbus', 'Middle', 'RU EN', 720, 640, 't3'), T('Teacher 4', 'sensor safety', 'Senior', 'KK RU', 720, 700, 't4'),
  T('Teacher 5', 'safety', 'Middle', 'RU', 600, 300, 't5'), T('Teacher 6', 'plcdiag scada', 'Middle', 'KK RU EN', 720, 420, 't6'),
  T('Teacher 7', 'sensor', 'Beginner', 'KK', 600, 200, 't7'), T('Teacher 8', 'ladder modbus', 'Middle', 'RU', 720, 560, 't8'),
]

const taskText: Record<string, string> = { plcdiag: 'Find the fault using PLC diagnostics', scada: 'Настройте аварийный сигнал в SCADA', modbus: 'Configure a Modbus connection', ladder: 'Write a Ladder program', sensor: 'Откалибруйте датчик давления', safety: 'Электр қауіпсіздігі ережесін түсіндіріңіз' }
const order = 'plcdiag ladder sensor safety scada plcdiag ladder sensor modbus safety plcdiag ladder sensor scada safety plcdiag ladder modbus sensor plcdiag'.split(' ')
export const tasks: Task[] = order.map((s, i) => ({
  n: i + 1, skill: s, level: i % 7 === 0 ? 'Senior' : i % 2 ? 'Middle' : 'Beginner', points: 5,
  quote: `${taskText[s]} (№${i + 1})`, status: skills.find((x) => x.id === s)!.covered ? 'covered' : s === 'scada' ? 'partly' : 'none',
}))

export const suggestions: Record<string, { add: L; outcome: L; theory: number; practice: number; remove?: L; cut: number; practicalTask: L; why: L }> = {
  plcdiag: {
    add: ['PLC fault finding and diagnostics', 'Поиск неисправностей и диагностика ПЛК', 'ПЛК ақауларын іздеу және диагностика'],
    outcome: ['Student locates and fixes a PLC fault', 'Студент находит и устраняет неисправность ПЛК', 'Студент ПЛК ақауын тауып, жояды'],
    theory: 4,
    practice: 8,
    remove: ['Relay logic history', 'История релейной логики', 'Релелік логика тарихы'],
    cut: 8,
    practicalTask: [
      'Lab stand fault-finding task: inspect PLC diagnostic buffer, identify input/output module fault code, and restore loop.',
      'Лабораторный стенд: изучите буфер диагностики ПЛК, определите код ошибки модуля ввода/вывода и восстановите цепь.',
      'Зертханалық стенд: ПЛК диагностика буферін тексеріп, енгізу/шығару модулінің қате кодын табыңыз және тізбекті қалпына келтіріңіз.',
    ],
    why: [
      'Requested by 6 regional employers (Caspian Energy, Ural Automation, Steppe Control Systems, etc.) and 2 mentor reviews citing on-site PLC troubleshooting gaps.',
      'Запрошено 6 работодателями региона (Caspian Energy, Ural Automation, Steppe Control Systems и др.) и отмечено в 2 отзывах менторов.',
      'Аймақтағы 6 жұмыс беруші сұранысы (Caspian Energy, Ural Automation, Steppe Control Systems т.б.) және 2 тәлімгер пікірі негізінде ұсынылды.',
    ],
  },
  scada: {
    add: ['SCADA screens and alarms', 'Экраны и аварии SCADA', 'SCADA экрандары мен дабылдары'],
    outcome: ['Student configures a SCADA alarm', 'Студент настраивает аварийный сигнал SCADA', 'Студент SCADA дабылын баптайды'],
    theory: 4,
    practice: 6,
    remove: ['Analog recorders', 'Аналоговые самописцы', 'Аналогтық өзіжазғыштар'],
    cut: 8,
    practicalTask: [
      'Build an operator HMI/SCADA mimic panel with high/low threshold alarms and alarm acknowledgment logging.',
      'Создайте операторскую мнемосхему HMI/SCADA с верхним/нижним порогами аварий и журналом квитирования.',
      'Жоғарғы/төменгі шекті дабылдары және тіркеу журналы бар HMI/SCADA оператор панелін жасаңыз.',
    ],
    why: [
      'Requested across 4 employers and Mentor B feedback; existing curriculum covers only partial PID concepts without SCADA alarm configuration.',
      'Востребовано у 4 работодателей и в отзыве ментора B; текущая программа охватывает только теорию ПИД без настройки аварий SCADA.',
      '4 жұмыс беруші талап етеді және тәлімгер B пікірінде көрсетілген; қазіргі бағдарламада SCADA дабылын баптау жоқ.',
    ],
  },
  modbus: {
    add: ['Modbus network setup', 'Настройка сети Modbus', 'Modbus желісін баптау'],
    outcome: ['Student connects two devices over Modbus', 'Студент соединяет два устройства по Modbus', 'Студент екі құрылғыны Modbus арқылы қосады'],
    theory: 2,
    practice: 4,
    cut: 0,
    practicalTask: [
      'Configure Modbus RTU/TCP register polling between a PLC controller and field sensor simulator.',
      'Настройте опрос регистров Modbus RTU/TCP между контроллером ПЛК и симулятором датчика.',
      'ПЛК контроллері мен датчик симуляторы арасында Modbus RTU/TCP регистрлерін сұрауды баптаңыз.',
    ],
    why: [
      'Required by Caspian Energy, Steppe Control Systems, West Instruments, and employer tests (tasks №9 & №18); currently missing from Process Control.',
      'Требуется компаниями Caspian Energy, Steppe Control Systems, West Instruments и тестами (задачи №9 и №18); сейчас отсутствует в модуле.',
      'Caspian Energy, Steppe Control Systems, West Instruments және тест тапсырмаларында (№9, №18) бар; қазіргі модульде жоқ.',
    ],
  },
}

export const initialEmployerRequirements: EmployerRequirement[] = [
  {
    id: 'er1',
    company: 'Caspian Energy',
    date: day(6),
    kind: 'skills',
    position: 'Automation Technician',
    technicalSkills: ['plcdiag', 'scada', 'modbus'],
    softSkills: ['Shift handover communication', 'Safety incident reporting'],
    tools: ['TIA Portal / Step 7', 'WinCC SCADA', 'Modbus Poll'],
    competencies: 'Read electrical wiring diagrams, diagnose fieldbus loops, and document root causes.',
    practicalTask: 'Diagnose an unresponsive PLC digital input channel and verify alarm status on SCADA.',
    level: 'Middle',
  },
  {
    id: 'er2',
    company: 'Ural Automation',
    date: day(11),
    kind: 'practical',
    position: 'Техник КИПиА',
    technicalSkills: ['plcdiag', 'ladder', 'scada'],
    softSkills: ['Team troubleshooting', 'Technical English reading'],
    tools: ['Siemens S7-1200', 'Multimeter', 'HART Communicator'],
    competencies: 'Calibrate pressure transmitters and trace Ladder logic interlocks safely.',
    practicalTask: 'Identify faulty sensor scaling in Ladder block and restore 4–20 mA calibration.',
    level: 'Middle',
  },
  {
    id: 'er3',
    company: 'Steppe Control Systems',
    date: day(15),
    kind: 'role',
    position: 'Industrial Network Junior Specialist',
    technicalSkills: ['modbus', 'plcdiag', 'ladder'],
    softSkills: ['Structured documentation', 'Analytical thinking'],
    tools: ['Modbus RTU/TCP', 'RS-485 Analyzer', 'CoDeSys'],
    competencies: 'Configure serial RS-485 parameters, baud rates, and register maps.',
    practicalTask: 'Establish Modbus TCP communication between two controllers and log register values.',
    level: 'Beginner',
  },
]

export const initialPracticalTasks: PracticalAssignment[] = [
  {
    id: 'pt1',
    skillId: 'plcdiag',
    moduleId: 'm2',
    title: ['PLC Diagnostic Buffer & Fault Isolation', 'Диагностика буфера ПЛК и локализация сбоя', 'ПЛК диагностика буферін талдау'],
    taskText: suggestions.plcdiag.practicalTask,
    tools: 'PLC Training Stand, Diagnostic Software, Multimeter',
    durationHours: 4,
    expectedOutcome: suggestions.plcdiag.outcome,
    approved: false,
  },
  {
    id: 'pt2',
    skillId: 'scada',
    moduleId: 'm3',
    title: ['SCADA Alarm Threshold & HMI Screen', 'Экран HMI и настройка аварий SCADA', 'SCADA дабыл шектері және HMI экраны'],
    taskText: suggestions.scada.practicalTask,
    tools: 'SCADA Runtime / HMI Simulator',
    durationHours: 4,
    expectedOutcome: suggestions.scada.outcome,
    approved: false,
  },
  {
    id: 'pt3',
    skillId: 'modbus',
    moduleId: 'm3',
    title: ['Modbus RTU/TCP Device Polling Lab', 'Лабораторная работа: опрос по Modbus RTU/TCP', 'Modbus RTU/TCP құрылғыларын баптау'],
    taskText: suggestions.modbus.practicalTask,
    tools: 'PLC Controller, Modbus Simulator, RS-485 Cable',
    durationHours: 3,
    expectedOutcome: suggestions.modbus.outcome,
    approved: false,
  },
]

// Verified supplementary learning platforms placed inside AI Recommendations
export const supplementaryResources: SupplementaryResource[] = [
  {
    id: 'sr-astana-techorda',
    platform: 'Astana Hub',
    title: 'Tech Orda — IT & Engineering Programs',
    skillIds: ['plcdiag', 'scada', 'modbus'],
    description: [
      'Kazakhstan IT & digital engineering training portal connecting learners with accredited schools.',
      'Портал ИТ-подготовки в Казахстане (аккредитованные школы по разработке, данным и автоматизации).',
      'Қазақстандағы аккредиттелген АТ-мектептерде даярлау бағдарламалары.',
    ],
    url: 'https://astanahub.com',
  },
  {
    id: 'sr-coursera-cyber',
    platform: 'Coursera',
    title: 'Python & Network Fundamentals (Coursera Catalog)',
    skillIds: ['modbus', 'scada'],
    description: [
      'Verified industry courses on Python scripting, networking, and industrial/IT systems.',
      'Верифицированные курсы по Python, сетям и работе с техническими системами.',
      'Python, желілер және техникалық жүйелер бойынша ресми курстар.',
    ],
    url: 'https://www.coursera.org/courses?query=python',
  },
  {
    id: 'sr-alison-soft',
    platform: 'Alison',
    title: 'Soft Skills for Professionals & Technical Communication',
    skillIds: ['plcdiag', 'safety'],
    description: [
      'Free online modules on workplace communication, troubleshooting teamwork, and reporting.',
      'Бесплатные онлайн-модули по деловой коммуникации и командной работе.',
      'Кәсіби коммуникация және командалық жұмыс бойынша тегін модульдер.',
    ],
    url: 'https://alison.com/course/soft-skills-for-professionals',
  },
  {
    id: 'sr-fcc-learn',
    platform: 'freeCodeCamp',
    title: 'freeCodeCamp Programming & Logic Curriculum',
    skillIds: ['ladder', 'modbus', 'scada'],
    description: [
      'Free interactive programming exercises building structured logic, scripting, and problem-solving.',
      'Бесплатные интерактивные упражнения по алгоритмической логике и программированию.',
      'Алгоритмдік логика мен бағдарламалау бойынша тегін интерактивті жаттығулар.',
    ],
    url: 'https://www.freecodecamp.org/learn/',
  },
]

export const initialNotifications: NotificationItem[] = [
  {
    id: 'n1',
    audience: 'college',
    title: ['New employer requirement from Caspian Energy', 'Новое требование от Caspian Energy', 'Caspian Energy жаңа талабы'],
    body: ['Submitted PLC diagnostics, SCADA alarms, and Modbus RTU/TCP practical expectations.', 'Переданы требования по диагностике ПЛК, авариям SCADA и Modbus RTU/TCP.', 'ПЛК диагностикасы, SCADA дабылдары және Modbus RTU/TCP талаптары жіберілді.'],
    date: day(1),
    read: false,
  },
  {
    id: 'n2',
    audience: 'college',
    title: ['3 skill gaps detected in Industrial Automation', 'Выявлено 3 пробела в программе «Автоматизация»', '«Автоматтандыру» бағдарламасында 3 олқылық анықталды'],
    body: ['Review AI Recommendations to approve module updates and practical assignments.', 'Проверьте AI-рекомендации для утверждения изменений модулей и практических задач.', 'Модуль өзгерістері мен практикалық тапсырмаларды бекіту үшін AI ұсыныстарын қараңыз.'],
    date: day(2),
    read: false,
  },
  {
    id: 'n3',
    audience: 'company',
    title: ['Practice summary readiness updated', 'Обновлена сводка готовности программы', 'Бағдарлама дайындығы жаңартылды'],
    body: ['College methodist is reviewing your submitted technical skills and assessment tasks.', 'Методист колледжа изучает переданные вашей компанией навыки и тестовые задания.', 'Колледж әдіскері компанияңыз жіберген дағдылар мен тапсырмаларды қарауда.'],
    date: day(2),
    read: false,
  },
]
