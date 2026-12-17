"""Inclusivity: adaptations that keep the outcome, and requirements worth a human look.

Two separate jobs:

  * `adaptations_for` — for every lesson plan and assessment, ways a student with a
    visual, hearing, mobility or learning need reaches *the same* learning outcome. Not
    an easier outcome: the same one, assessed the same way.
  * `find_exclusionary_requirements` — requirements in a vacancy that may exclude people
    unnecessarily. These are flagged for a human to review, never acted on
    automatically, and never used to reject a vacancy or an employer.

And one guard used across the whole AI layer: `protected_attributes_in` finds gender,
age, ethnicity or disability wording in any text SkillSync generates. Recommendations
must never rest on those; the tests assert it.
"""
from __future__ import annotations

import re

from app.ai.schemas import Adaptation, InclusivityFlag, Lang, Quote, SourceType
from app.ai.verify.quotes import verify_quote

# --------------------------------------------------------------- adaptations

_ADAPTATIONS = {
    "visual": {
        Lang.RU: "Тактильная маркировка клемм и органов управления, увеличенные схемы "
                 "и электронные материалы для экранного диктора; состояния индикаторов "
                 "дублируются звуком или комментарием преподавателя.",
        Lang.KK: "Клеммалар мен басқару органдарын тактильді таңбалау, ұлғайтылған "
                 "сұлбалар және экран оқығышқа арналған электрондық материалдар; "
                 "индикатор күйлері дыбыспен қайталанады.",
        Lang.EN: "Tactile marking of terminals and controls, enlarged diagrams and "
                 "screen-reader friendly files; indicator states are also given as "
                 "sound or spoken by the teacher.",
    },
    "hearing": {
        Lang.RU: "Письменная инструкция к каждому шагу, визуальная сигнализация вместо "
                 "звуковой, субтитры к видео, место в аудитории с хорошим обзором.",
        Lang.KK: "Әр қадамға жазбаша нұсқаулық, дыбыстық дабылдың орнына визуалды "
                 "дабыл, бейнеге субтитр, аудиторияда жақсы көрінетін орын.",
        Lang.EN: "Written instructions for every step, visual alarms instead of audible "
                 "ones, captions on video, and a seat with a clear line of sight.",
    },
    "mobility": {
        Lang.RU: "Стенд на регулируемой высоте и доступ к нему без ступеней; "
                 "физические операции выполняет ассистент под руководством студента — "
                 "оценивается решение и последовательность действий.",
        Lang.KK: "Биіктігі реттелетін стенд және баспалдақсыз қолжетімділік; "
                 "физикалық әрекеттерді студенттің нұсқауымен ассистент орындайды — "
                 "шешім мен әрекет реті бағаланады.",
        Lang.EN: "Bench at adjustable height with step-free access; physical steps are "
                 "carried out by an assistant under the student's direction — the "
                 "decision and the sequence are what is assessed.",
    },
    "learning": {
        Lang.RU: "Задание разбито на шаги с чек-листом, дополнительное время, "
                 "образец оформления отчёта, возможность устного ответа вместо "
                 "письменного при том же критерии оценки.",
        Lang.KK: "Тапсырма чек-парақпен қадамдарға бөлінген, қосымша уақыт, есеп "
                 "үлгісі, бірдей баға критерийімен жазбаша жауаптың орнына ауызша "
                 "жауап беру мүмкіндігі.",
        Lang.EN: "The task is split into steps with a checklist, extra time, a sample "
                 "report to follow, and the option to answer orally instead of in "
                 "writing against the same criteria.",
    },
}


def adaptations_for(lang: Lang = Lang.RU) -> list[Adaptation]:
    """The four adaptations attached to every lesson plan and assessment."""
    return [
        Adaptation(need=need, description=texts[lang], same_outcome=True)
        for need, texts in _ADAPTATIONS.items()
    ]


# ------------------------------------------------- exclusionary requirements

_PATTERNS: list[tuple[str, str, str]] = [
    # (category, regex, explanation key)
    ("age", r"(?:возраст[а-я]*\s*(?:до|от)\s*\d+|не\s+старше\s*\d+|до\s*\d+\s*лет|"
            r"\bage\s*(?:under|below)\s*\d+|under\s*\d+\s*years\s*old|"
            r"жас[ыі]?\s*\d+\s*(?:дейін|жасқа дейін))", "age"),
    ("gender", r"(?:только\s+(?:мужчин|женщин)[а-я]*|мужчин[а-я]*\s+до|"
               r"\b(?:male|female)\s+only\b|предпочтительно\s+мужчин[а-я]*|"
               r"тек\s+(?:ер|әйел)\s*адам)", "gender"),
    ("physical", r"(?:без\s+ограничений\s+по\s+здоровь[юя]|крепк[а-я]*\s+здоровь[ея]|"
                 r"физическ[а-я]*\s+здоров|отличн[а-я]*\s+физическ[а-я]*\s+форм)",
     "physical"),
    ("appearance", r"(?:приятн[а-я]*\s+внешност[ьи]|презентабельн[а-я]*\s+внешност[ьи]|"
                   r"\bpresentable\s+appearance\b)", "appearance"),
    ("citizenship", r"(?:только\s+граждан[а-я]*|\bcitizens?\s+only\b|"
                    r"гражданство\s+(?:рк|кз)\s+обязательно|национальност[ьи]|"
                    r"\bұлты\b|\bnationality\b|славянск[а-я]*\s+внешност[ьи])",
     "citizenship"),
    # The four below came from the database-side checker, which the API and the
    # importer used. Each catches something this list did not.
    ("disability", r"(?:\bинвалид[а-я]*|\bмүгедек\w*|\bdisabilit(?:y|ies)\b|"
                   r"\bdisabled\b)", "disability"),
    ("marital", r"(?:семейн[а-я]*\s+положени[ея]|не\s+замужем|не\s+женат|"
                r"\bmarital\s+status\b)", "marital"),
    ("driving", r"(?:личн[а-я]*\s+(?:авто|автомобил[ья])|собственн[а-я]*\s+авто|"
                r"\bown\s+car\b)", "driving"),
    # Both word orders: "медицинских противопоказаний нет" and "отсутствие
    # медицинских противопоказаний" say the same thing.
    ("health", r"(?:медицинск[а-я]*\s+противопоказани[а-я]*|"
               r"полностью\s+здоров[а-я]*|\bno\s+health\s+restrictions\b)",
     "health"),
]

_EXPLANATIONS = {
    "age": {
        Lang.RU: "Возрастное ограничение. Проверьте, связано ли оно с реальными "
                 "требованиями работы.",
        Lang.KK: "Жас шектеуі. Оның жұмыстың нақты талаптарына қатысы бар-жоғын "
                 "тексеріңіз.",
        Lang.EN: "Age limit. Check whether it reflects a real requirement of the job.",
    },
    "gender": {
        Lang.RU: "Требование по полу. Проверьте, обосновано ли оно характером работ.",
        Lang.KK: "Жынысқа қатысты талап. Жұмыс сипатымен негізделген бе, тексеріңіз.",
        Lang.EN: "Gender requirement. Check whether the work itself justifies it.",
    },
    "physical": {
        Lang.RU: "Требование к состоянию здоровья. Возможно, задача выполнима с "
                 "адаптацией рабочего места.",
        Lang.KK: "Денсаулық жағдайына қойылатын талап. Жұмыс орнын бейімдеу арқылы "
                 "орындалуы мүмкін.",
        Lang.EN: "Health requirement. The task may be achievable with an adapted "
                 "workplace.",
    },
    "appearance": {
        Lang.RU: "Требование к внешности. Обычно не связано с выполнением работы.",
        Lang.KK: "Сыртқы келбетке қойылатын талап. Әдетте жұмысты орындауға қатысы жоқ.",
        Lang.EN: "Appearance requirement. Usually unrelated to doing the job.",
    },
    "citizenship": {
        Lang.RU: "Ограничение по гражданству или национальности. Проверьте правовое основание.",
        Lang.KK: "Азаматтық немесе ұлты бойынша шектеу. Құқықтық негізін тексеріңіз.",
        Lang.EN: "Citizenship or nationality restriction. Check the legal basis.",
    },
    "disability": {
        Lang.RU: "Упоминание инвалидности в требованиях. Проверьте, о чём идёт речь: "
                 "это может быть и квота, и ограничение.",
        Lang.KK: "Талаптарда мүгедектік туралы айтылған. Не айтылғанын тексеріңіз: "
                 "бұл квота да, шектеу де болуы мүмкін.",
        Lang.EN: "Disability is mentioned in the requirements. Check what is meant: "
                 "this can be a quota as easily as a restriction.",
    },
    "marital": {
        Lang.RU: "Требование к семейному положению. Обычно не связано с работой.",
        Lang.KK: "Отбасы жағдайына қойылатын талап. Әдетте жұмысқа қатысы жоқ.",
        Lang.EN: "Marital-status requirement. Usually unrelated to the work.",
    },
    "driving": {
        Lang.RU: "Требование иметь личный автомобиль. Проверьте, нужен ли он для работы "
                 "или это способ отсеять кандидатов.",
        Lang.KK: "Жеке автокөлік болуы туралы талап. Ол жұмысқа қажет пе, әлде "
                 "кандидаттарды іріктеу тәсілі ме, тексеріңіз.",
        Lang.EN: "Requirement to own a car. Check whether the work needs one or it is "
                 "a way of filtering candidates out.",
    },
    "health": {
        Lang.RU: "Заявление об отсутствии ограничений по здоровью. Возможно, задача "
                 "выполнима с адаптацией рабочего места.",
        Lang.KK: "Денсаулық шектеулерінің жоқтығы туралы талап. Жұмыс орнын бейімдеу "
                 "арқылы орындалуы мүмкін.",
        Lang.EN: "A declaration of no health restrictions. The task may be achievable "
                 "with an adapted workplace.",
    },
}

_LINE = re.compile(r"[^\n.;]+")

# What the API's flags are keyed by. The two checkers grew different names for the
# same categories (health / physical, nationality / citizenship); these are the
# codes the database and the screens already store, mapped onto the categories
# above so the two can never drift again.
FLAG_CODES = {
    "age": "age_limit",
    "gender": "gender_requirement",
    "physical": "health_requirement",
    "health": "health_requirement",
    "appearance": "appearance_requirement",
    "citizenship": "nationality_requirement",
    "disability": "disability_mention",
    "marital": "marital_status",
    "driving": "own_car_requirement",
}


def scan_requirements(text: str) -> list[tuple[str, str, str]]:
    """Every exclusionary requirement in `text`, as (category, code, fragment).

    The plain-value form of `find_exclusionary_requirements`, for callers that
    store flags on a database row rather than building a verified Quote. Unlike
    that function it reports every match, not the first per category, because the
    methodist reviewing a vacancy wants to see each requirement.
    """
    found: list[tuple[str, str, str]] = []
    seen: set[str] = set()
    for category, pattern, _key in _PATTERNS:
        for match in re.finditer(pattern, (text or "").lower(), re.IGNORECASE | re.UNICODE):
            fragment = match.group(0).strip()
            code = FLAG_CODES[category]
            if (code, fragment) in seen:
                continue
            seen.add((code, fragment))
            found.append((category, code, fragment))
    return found


def find_exclusionary_requirements(
    text: str, source_id: str, *, lang: Lang = Lang.RU, employer: str | None = None
) -> list[InclusivityFlag]:
    """Flag requirements that may exclude people unnecessarily, for human review.

    The quote is the whole line the phrase sits on, verified against the source, so the
    reviewer sees the requirement in context rather than a fragment.
    """
    flags: list[InclusivityFlag] = []
    seen: set[str] = set()
    for fragment in _LINE.findall(text or ""):
        line = fragment.strip()
        if not line:
            continue
        lowered = line.lower()
        for category, pattern, key in _PATTERNS:
            if category in seen or not re.search(pattern, lowered):
                continue
            check = verify_quote(line, text)
            if not check.ok:
                continue
            seen.add(category)
            flags.append(
                InclusivityFlag(
                    quote=Quote(
                        text=check.matched_text or line,
                        source_type=SourceType.VACANCY,
                        source_id=source_id,
                        employer=employer,
                        char_start=check.char_start,
                        char_end=check.char_end,
                        verified=True,
                    ),
                    category=category,
                    explanation=_EXPLANATIONS[key][lang],
                    reviewed=False,
                )
            )
    return flags


# ------------------------------------------------------------------- guard

_PROTECTED = {
    "gender": r"\b(?:мужчин|женщин|male|female|ер\s*адам|әйел\s*адам)",
    "age": r"\b(?:возраст|лет\s+от\s+роду|не\s+старше|age\s+\d|жас\s+шектеу)",
    "ethnicity": r"\b(?:национальн|этническ|ethnic|nationalit)",
    "disability": r"\b(?:инвалид|disabilit|disabled|мүгедек)",
}


def protected_attributes_in(text: str) -> list[str]:
    """Which protected attributes a generated text mentions. Should always be empty.

    Recommendations (teachers, levels, changes) must rest on skills, hours and language
    only. This is the check, not a promise in a prompt.
    """
    lowered = (text or "").lower()
    return sorted(
        name for name, pattern in _PROTECTED.items() if re.search(pattern, lowered)
    )
