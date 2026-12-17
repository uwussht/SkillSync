"""Canonical skill vocabulary for the demo specialty.

Each entry carries the Kazakh / Russian / English name plus the real wordings
seen in job ads, so 'диагностика ПЛК', 'PLC troubleshooting' and
'ПЛК ақаулықтарын жою' all merge into one skill.
"""

SKILLS: list[dict] = [
    {
        "key": "plc_programming",
        "name_en": "PLC programming",
        "name_ru": "Программирование ПЛК",
        "name_kk": "ПЛК бағдарламалау",
        "category": "automation",
        "aliases": [
            "программирование контроллеров", "PLC programming", "ladder logic",
            "программирование Siemens S7", "ПЛК бағдарламалау", "LAD/FBD",
            "программирование плк",
        ],
    },
    {
        "key": "plc_diagnostics",
        "name_en": "PLC diagnostics",
        "name_ru": "Диагностика ПЛК",
        "name_kk": "ПЛК диагностикасы",
        "category": "automation",
        "aliases": [
            "диагностика ПЛК", "PLC diagnostics", "PLC troubleshooting",
            "поиск неисправностей ПЛК", "ПЛК ақаулықтарын диагностикалау",
            "диагностика контроллеров", "troubleshooting of PLC faults",
            "диагностика и устранение неисправностей ПЛК",
        ],
    },
    {
        "key": "scada",
        "name_en": "SCADA systems",
        "name_ru": "SCADA-системы",
        "name_kk": "SCADA жүйелері",
        "category": "automation",
        "aliases": ["SCADA", "WinCC", "Ignition", "АСУ ТП SCADA", "скада"],
    },
    {
        "key": "hmi",
        "name_en": "HMI panels",
        "name_ru": "Панели оператора HMI",
        "name_kk": "HMI панельдері",
        "category": "automation",
        "aliases": ["HMI", "панель оператора", "операторлық панель"],
    },
    {
        "key": "industrial_networks",
        "name_en": "Industrial networks",
        "name_ru": "Промышленные сети",
        "name_kk": "Өнеркәсіптік желілер",
        "category": "automation",
        "aliases": [
            "Modbus", "Profibus", "Profinet", "промышленные сети",
            "industrial protocols", "өнеркәсіптік желілер",
        ],
    },
    {
        "key": "instrumentation",
        "name_en": "Instrumentation and sensors",
        "name_ru": "КИПиА и датчики",
        "name_kk": "БАҚ және датчиктер",
        "category": "automation",
        "aliases": ["КИПиА", "датчики", "sensors", "калибровка датчиков", "instrumentation"],
    },
    {
        "key": "vfd",
        "name_en": "Variable frequency drives",
        "name_ru": "Частотные преобразователи",
        "name_kk": "Жиілік түрлендіргіштері",
        "category": "automation",
        "aliases": ["частотные преобразователи", "VFD", "преобразователи частоты", "инвертор"],
    },
    {
        "key": "electrical_drawings",
        "name_en": "Reading electrical drawings",
        "name_ru": "Чтение электрических схем",
        "name_kk": "Электр сұлбаларын оқу",
        "category": "electrical",
        "aliases": ["чтение схем", "electrical schematics", "электр сұлбалары", "принципиальные схемы"],
    },
    {
        "key": "industrial_safety",
        "name_en": "Industrial safety",
        "name_ru": "Промышленная безопасность",
        "name_kk": "Өнеркәсіптік қауіпсіздік",
        "category": "safety",
        "aliases": ["промбезопасность", "HSE", "охрана труда", "еңбек қауіпсіздігі", "LOTO"],
    },
    {
        "key": "pneumatics",
        "name_en": "Pneumatics and hydraulics",
        "name_ru": "Пневматика и гидравлика",
        "name_kk": "Пневматика және гидравлика",
        "category": "mechanical",
        "aliases": ["пневматика", "гидравлика", "pneumatics"],
    },
    {
        "key": "technical_english",
        "name_en": "Technical English",
        "name_ru": "Технический английский",
        "name_kk": "Техникалық ағылшын тілі",
        "category": "soft",
        "aliases": ["технический английский", "technical English", "ағылшын тілі"],
    },
    {
        "key": "report_writing",
        "name_en": "Technical reporting",
        "name_ru": "Техническая документация",
        "name_kk": "Техникалық құжаттама",
        "category": "soft",
        "aliases": ["ведение документации", "отчётность", "техническая документация"],
    },
    # Two wordings that are not general skills. They exist so the stability
    # score has a product-specific and a company-internal case to show, and
    # so the skill split has something real to split.
    {
        "key": "tia_portal_v18",
        "name_en": "Siemens TIA Portal V18",
        "name_ru": "Siemens TIA Portal V18",
        "name_kk": "Siemens TIA Portal V18",
        "category": "automation",
        "aliases": ["TIA Portal", "TIA Portal V18", "ТИА Портал", "Siemens TIA"],
    },
    {
        "key": "internal_reporting",
        "name_en": "The company's own reporting system",
        "name_ru": "Внутренняя система отчётности компании",
        "name_kk": "Компанияның ішкі есептілік жүйесі",
        "category": "company",
        "aliases": ["внутренняя система отчётности", "внутренняя отчётность компании",
                    "ішкі есептілік жүйесі", "internal reporting system"],
    },
]
