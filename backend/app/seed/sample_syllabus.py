"""Sample syllabus: 4 modules, Industrial Automation, Atyrau.

PLC diagnostics is deliberately absent from the automation module - that is
the gap the demo finds.
"""

SYLLABUS: dict = {
    "title": "Рабочая учебная программа: Автоматизация технологических процессов",
    "language": "ru",
    "modules": [
        {
            "code": "M1",
            "title": "Модуль 1. Электротехника и чтение схем",
            "theory_hours": 24,
            "practice_hours": 36,
            "topics": [
                {"title": "Основы электротехники и измерения", "hours": 12, "skill_key": None},
                {"title": "Условные обозначения и чтение принципиальных схем", "hours": 16,
                 "skill_key": "electrical_drawings"},
                {"title": "Монтаж щитов управления", "hours": 20, "skill_key": None},
                {"title": "Охрана труда и промышленная безопасность", "hours": 12,
                 "skill_key": "hse_industrial_safety"},
            ],
            "outcomes": [
                {"text": "Читает принципиальные и монтажные электрические схемы.", "level": "Beginner"},
                {"text": "Соблюдает требования промышленной безопасности при работе в щите.",
                 "level": "Beginner"},
            ],
        },
        {
            "code": "M2",
            "title": "Модуль 2. Датчики и КИПиА",
            "theory_hours": 20,
            "practice_hours": 40,
            "topics": [
                {"title": "Типы датчиков и преобразователей", "hours": 16, "skill_key": "sensors_actuators"},
                {"title": "Калибровка и поверка датчиков", "hours": 20, "skill_key": "sensors_actuators"},
                {"title": "Пневматические и гидравлические исполнительные механизмы", "hours": 14,
                 "skill_key": "pneumatics"},
                {"title": "Ведение технической документации", "hours": 10, "skill_key": "technical_documentation"},
            ],
            "outcomes": [
                {"text": "Подбирает и калибрует датчики технологических параметров.", "level": "Middle"},
                {"text": "Оформляет протоколы калибровки.", "level": "Beginner"},
            ],
        },
        {
            "code": "M3",
            "title": "Модуль 3. Программируемые логические контроллеры и автоматизация",
            "theory_hours": 28,
            "practice_hours": 52,
            "topics": [
                {"title": "Архитектура ПЛК и модули ввода-вывода", "hours": 16,
                 "skill_key": "plc_programming"},
                {"title": "Программирование на языке LAD", "hours": 28, "skill_key": "plc_programming"},
                {"title": "Панели оператора HMI", "hours": 18, "skill_key": "hmi"},
                {"title": "Частотные преобразователи в системах управления", "hours": 18,
                 "skill_key": "vfd_drives"},
            ],
            "outcomes": [
                {"text": "Разрабатывает программу управления на языке LAD для типовой установки.",
                 "level": "Middle"},
                {"text": "Настраивает экраны оператора HMI.", "level": "Middle"},
            ],
        },
        {
            "code": "M4",
            "title": "Модуль 4. SCADA и промышленные сети",
            "theory_hours": 18,
            "practice_hours": 30,
            "topics": [
                {"title": "Назначение и структура SCADA-систем", "hours": 14, "skill_key": "scada"},
                {"title": "Конфигурирование мнемосхем", "hours": 16, "skill_key": "scada"},
                {"title": "Промышленные протоколы Modbus и Profinet", "hours": 18,
                 "skill_key": "industrial_networks"},
            ],
            "outcomes": [
                {"text": "Конфигурирует мнемосхемы SCADA для технологического участка.",
                 "level": "Middle"},
                {"text": "Подключает устройства по протоколу Modbus RTU.", "level": "Middle"},
            ],
        },
    ],
}
