# -*- coding: utf-8 -*-
"""One sample employer test: 20 tasks, points given, PLC diagnostics included.

`status` here is the AI suggestion in DEMO_MODE; the methodist can override it.
"""

EMPLOYER_TEST: dict = {
    "company": "ТОО «Тенгизшевройл-Сервис»",
    "position": "Инженер КИПиА (входной тест)",
    "days_ago": 30,
    "passing_score": 70.0,
    "language": "ru",
    "permission_note": "Разрешение на использование теста получено письмом от 2025-11-03 (образец данных).",
    "tasks": [
        {"n": 1,  "text": "Расшифруйте условные обозначения на принципиальной схеме щита управления и укажите назначение элементов KM1, SB1, HL1.", "points": 5, "skill": "electrical_drawings", "level": "Beginner", "module": "M1", "status": "covered", "explanation": "Тема «Условные обозначения и чтение принципиальных схем» в модуле 1."},
        {"n": 2,  "text": "Перечислите порядок действий по блокировке и маркировке оборудования (LOTO) перед работой в щите.", "points": 5, "skill": "hse_industrial_safety", "level": "Beginner", "module": "M1", "status": "covered", "explanation": "Тема «Охрана труда и промышленная безопасность»."},
        {"n": 3,  "text": "Выберите тип датчика для измерения уровня в закрытом резервуаре с нефтепродуктом и обоснуйте выбор.", "points": 5, "skill": "sensors_actuators", "level": "Middle", "module": "M2", "status": "covered", "explanation": "Тема «Типы датчиков и преобразователей»."},
        {"n": 4,  "text": "Опишите процедуру калибровки датчика давления по пяти точкам и оформление протокола.", "points": 5, "skill": "sensors_actuators", "level": "Middle", "module": "M2", "status": "covered", "explanation": "Тема «Калибровка и поверка датчиков» + «Ведение технической документации»."},
        {"n": 5,  "text": "Составьте программу на языке LAD для пуска насоса с самоудержанием и аварийным остановом.", "points": 10, "skill": "plc_programming", "level": "Middle", "module": "M3", "status": "covered", "explanation": "Тема «Программирование на языке LAD», 28 часов практики."},
        {"n": 6,  "text": "Контроллер Siemens S7-1200 находится в режиме STOP, индикатор ERROR горит красным. Опишите последовательность диагностики и поиска причины.", "points": 10, "skill": "plc_diagnostics", "level": "Middle", "module": "M3", "status": "not_covered", "explanation": "В модуле 3 нет темы по диагностике ПЛК и работе с диагностическим буфером."},
        {"n": 7,  "text": "По диагностическому буферу ПЛК определите причину отказа модуля ввода и предложите порядок устранения.", "points": 10, "skill": "plc_diagnostics", "level": "Middle", "module": "M3", "status": "not_covered", "explanation": "Работа с диагностическим буфером не изучается."},
        {"n": 8,  "text": "Дискретный вход контроллера не меняет состояние при срабатывании датчика. Укажите, как локализовать неисправность: датчик, линия, модуль или программа.", "points": 10, "skill": "plc_diagnostics", "level": "Middle", "module": "M3", "status": "not_covered", "explanation": "Методика локализации неисправности в контуре не отрабатывается."},
        {"n": 9,  "text": "Опишите действия при циклической перезагрузке ПЛК после замены модуля питания.", "points": 5, "skill": "plc_diagnostics", "level": "Senior", "module": "M3", "status": "not_covered", "explanation": "Отказы уровня Senior не входят в программу."},
        {"n": 10, "text": "Настройте экран оператора HMI для отображения состояния двух насосов и аварий.", "points": 5, "skill": "hmi", "level": "Middle", "module": "M3", "status": "covered", "explanation": "Тема «Панели оператора HMI», 18 часов."},
        {"n": 11, "text": "Задайте параметры разгона и торможения частотного преобразователя для вентилятора и объясните влияние на пусковой ток.", "points": 5, "skill": "vfd_drives", "level": "Middle", "module": "M3", "status": "partly", "explanation": "Тема «Частотные преобразователи» есть, но параметрирование под нагрузкой не отрабатывается."},
        {"n": 12, "text": "Опишите структуру SCADA-системы и назначение сервера тревог.", "points": 5, "skill": "scada", "level": "Beginner", "module": "M4", "status": "covered", "explanation": "Тема «Назначение и структура SCADA-систем»."},
        {"n": 13, "text": "Создайте мнемосхему участка с тремя аналоговыми параметрами и привязкой тегов.", "points": 5, "skill": "scada", "level": "Middle", "module": "M4", "status": "covered", "explanation": "Тема «Конфигурирование мнемосхем», 16 часов."},
        {"n": 14, "text": "Настройте обмен Modbus RTU между ПЛК и расходомером: адрес, скорость, чётность, регистры.", "points": 5, "skill": "industrial_networks", "level": "Middle", "module": "M4", "status": "covered", "explanation": "Тема «Промышленные протоколы Modbus и Profinet»."},
        {"n": 15, "text": "Определите причину потери связи по Profinet с удалённой станцией ввода-вывода.", "points": 5, "skill": "industrial_networks", "level": "Senior", "module": "M4", "status": "partly", "explanation": "Протокол изучается, диагностика обрыва связи — нет."},
        {"n": 16, "text": "Проверьте работоспособность пневматического позиционера клапана и опишите признаки износа.", "points": 5, "skill": "pneumatics", "level": "Middle", "module": "M2", "status": "partly", "explanation": "Пневматика изучается обзорно, 14 часов, без диагностики позиционера."},
        {"n": 17, "text": "Переведите фрагмент инструкции вендора на английском языке и объясните требование по заземлению экрана кабеля.", "points": 3, "skill": "english_technical", "level": "Beginner", "module": None, "status": "not_covered", "explanation": "Технический английский не включён в данный учебный план."},
        {"n": 18, "text": "Оформите акт выполненных работ по замене датчика с указанием причин и результатов проверки.", "points": 2, "skill": "technical_documentation", "level": "Beginner", "module": "M2", "status": "covered", "explanation": "Тема «Ведение технической документации»."},
        {"n": 19, "text": "Соберите схему управления реверсивным пускателем по заданной принципиальной схеме.", "points": 5, "skill": "electrical_drawings", "level": "Middle", "module": "M1", "status": "covered", "explanation": "Тема «Монтаж щитов управления», 20 часов практики."},
        {"n": 20, "text": "По журналу тревог SCADA определите, какой контур управления вызвал ложное срабатывание, и предложите проверку.", "points": 5, "skill": "plc_diagnostics", "level": "Senior", "module": "M4", "status": "not_covered", "explanation": "Анализ причин ложных срабатываний не изучается."},
    ],
}
