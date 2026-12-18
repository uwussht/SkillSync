"""Merge different wordings of one skill across Kazakh, Russian and English.

Pure code. The LLM may *propose* a canonical key, but this module decides, so employer
counts cannot be inflated by the model inventing two names for one skill.
"""
from __future__ import annotations

import json
import re
import unicodedata
from difflib import SequenceMatcher
from functools import lru_cache
from pathlib import Path

from app.ai.config import DATA_DIR
from app.ai.schemas import CanonicalSkill, Lang

_PUNCT = re.compile(r"[^\w\s]", re.UNICODE)
_WS = re.compile(r"\s+")

# Cyrillic letters that are visually identical to Latin ones: a common source of
# duplicate skill names in pasted vacancy text.
_HOMOGLYPHS = str.maketrans(
    {"а": "a", "е": "e", "о": "o", "р": "p", "с": "c", "х": "x", "у": "y", "к": "k",
     "в": "b", "м": "m", "н": "h", "т": "t"}
)

# Naming is not matching. `_skeleton` folds the Cyrillic letters that LOOK Latin
# and leaves the rest, which is right for comparing two phrases and wrong for
# making a name out of one: "конфигурирование мнемосхем SCADA WinCC" came out as
# "koh_yp_pobah_e_mhemocxem_scada_wincc", with every unfolded letter dropped as
# punctuation. A provisional skill is shown to the methodist, so its key has to
# be readable. This transliterates the whole alphabet, Kazakh letters included.
_TRANSLIT = {
    "а": "a", "ә": "a", "б": "b", "в": "v", "г": "g", "ғ": "g", "д": "d",
    "е": "e", "ё": "e", "ж": "zh", "з": "z", "и": "i", "й": "i", "к": "k",
    "қ": "q", "л": "l", "м": "m", "н": "n", "ң": "ng", "о": "o", "ө": "o",
    "п": "p", "р": "r", "с": "s", "т": "t", "у": "u", "ұ": "u", "ү": "u",
    "ф": "f", "х": "h", "һ": "h", "ц": "ts", "ч": "ch", "ш": "sh", "щ": "sch",
    "ъ": "", "ы": "y", "і": "i", "ь": "", "э": "e", "ю": "yu", "я": "ya",
}


def transliterate(value: str) -> str:
    """Latin letters for a Cyrillic phrase, for naming rather than matching."""
    return "".join(_TRANSLIT.get(ch, ch) for ch in value.lower())


FUZZY_THRESHOLD = 0.88

# Which categories in the dictionary are the specialty's own work, and which are
# the general skills that come with any job. An advert that matches only technical
# English, teamwork or report writing is not an automation vacancy, and counting it
# would inflate the demand for every skill in the programme.
#
# Written as the exceptions, so a category added to the dictionary later counts as
# core until someone decides otherwise - the safer default for a demand count.
NON_CORE_CATEGORIES = frozenset({"soft", "company", "documentation"})


def is_core_category(category: str | None) -> bool:
    """Is a skill of this category part of the specialty itself?"""
    return (category or "") not in NON_CORE_CATEGORIES


def normalize_text(value: str) -> str:
    """Lowercase, strip punctuation, collapse whitespace, fold NFKC."""
    value = unicodedata.normalize("NFKC", value or "").lower().strip()
    value = value.replace("ё", "е").replace("і", "и").replace("ә", "а")
    value = _PUNCT.sub(" ", value)
    return _WS.sub(" ", value).strip()


def _skeleton(value: str) -> str:
    """Normalized form with homoglyphs folded, for near-duplicate detection."""
    return normalize_text(value).translate(_HOMOGLYPHS)


# Russian and Kazakh job ads inflect every noun, so an alias stored as "датчики" has
# to match "датчиками", and "диагностика ПЛК" has to match "диагностики ПЛК".
#
# This is a suffix stripper, not a morphology engine: it removes only the endings a
# vacancy text actually varies, never shortens a token below MIN_STEM characters, and
# leaves Latin tokens alone so "vfd", "plc" and "scada" keep their exact spelling.
# It replaced a blunt truncation to five characters, which folded "контроллер" and
# "контроль" onto one stem - fine until the dictionary gains a skill about quality
# control, and then silently one skill with the PLC ones.
MIN_STEM = 4

# Kazakh plural, possessive and case endings. They are stripped only from a token
# carrying a Kazakh-specific letter: "лер" is also the tail of Russian words such as
# "контроллер", which must not be cut back to the stem of "контроль".
_KK_SUFFIXES = (
    "лары", "лері", "дары", "дері", "тары", "тері",
    "ның", "нің", "дың", "дің", "тың", "тің",
    "лар", "лер", "дар", "дер", "тар", "тер",
    "мен", "бен", "пен", "ға", "ге", "қа", "ке",
    # Accusative and genitive singular. The curated list this stemmer came from was
    # written for Russian vacancy text and never met a Kazakh sentence, so these were
    # missing: "жоспарлы жөндеуді" has to reach the alias "жоспарлы жөндеу".
    "ді", "ды", "ті", "ты", "ні", "ны", "нда", "нде", "дан", "ден", "тан", "тен",
)

# Russian endings, longest first. "-ка" is deliberately absent: it is part of the
# stem in "диагностика", "разработка", "наладка".
_RU_SUFFIXES = (
    "иями", "ями", "ами", "ого", "ему", "ыми", "ими",
    "ов", "ев", "ей", "ой", "ый", "ий", "ая", "яя", "ое", "ее",
    "ые", "ие", "ых", "их", "ам", "ям", "ах", "ях", "ом", "ем",
    "ую", "юю",
    "а", "я", "ы", "и", "е", "о", "у", "ю", "ь",
)

_HAS_CYRILLIC = re.compile(r"[а-яёәғқңөұүһі]")
_HAS_KAZAKH = re.compile(r"[әғқңөұүһі]")


def _with_folded(suffixes: tuple[str, ...]) -> tuple[str, ...]:
    """Each ending, plus its homoglyph-folded twin.

    `_skeleton` rewrites Cyrillic а/е/о/р/с/х/у as their Latin look-alikes, so the
    stemmer has to recognise both "ами" and "aми". Longest first, so the fullest
    ending wins.
    """
    both = set(suffixes)
    both.update(_skeleton(x) for x in suffixes)
    return tuple(sorted(both, key=len, reverse=True))


_RU_FOLDED = _with_folded(_RU_SUFFIXES)
_KK_FOLDED = _with_folded(_KK_SUFFIXES)


_MAX_STRIPS = 3


def stem_token(token: str) -> str:
    """Strip inflectional endings from a Cyrillic token, down to a stable stem.

    Stripping repeats, because Kazakh stacks endings: "жөндеуді" has to reach the
    same stem as "жөндеу", and one pass would leave the two a letter apart. Each
    pass still refuses to shorten the token below MIN_STEM, and Latin tokens are
    returned untouched, so "vfd", "plc" and "scada" keep their exact spelling.
    """
    if not token or not _HAS_CYRILLIC.search(token):
        return token
    suffixes = _KK_FOLDED + _RU_FOLDED if _HAS_KAZAKH.search(token) else _RU_FOLDED
    for _ in range(_MAX_STRIPS):
        for suffix in suffixes:
            if token.endswith(suffix) and len(token) - len(suffix) >= MIN_STEM:
                token = token[: -len(suffix)]
                break
        else:
            break
    return token


def _stem(value: str) -> str:
    return " ".join(stem_token(token) for token in _skeleton(value).split())


def contains_tokens(haystack: str, needle: str) -> bool:
    """Public name for whole-token containment. See `_contains_tokens`."""
    return _contains_tokens(haystack, needle)


def stem_phrase(value: str) -> str:
    """Public name for the stemmed, homoglyph-folded form of a phrase."""
    return _stem(value)


def skeleton(value: str) -> str:
    """Public name for the normalized, homoglyph-folded form of a phrase."""
    return _skeleton(value)


def _contains_tokens(haystack: str, needle: str) -> bool:
    """Whole-token containment, so "плк" never matches inside another word."""
    big, small = haystack.split(), needle.split()
    if not small or len(small) > len(big):
        return False
    return any(
        big[i : i + len(small)] == small for i in range(len(big) - len(small) + 1)
    )


class SkillRegistry:
    """Alias dictionary -> canonical skill keys."""

    def __init__(self, payload: dict) -> None:
        self.specialty: str = payload.get("specialty", "")
        self.skills: dict[str, CanonicalSkill] = {}
        self._alias_index: dict[str, str] = {}
        self._stem_index: dict[str, str] = {}
        self._employer_aliases: dict[str, str] = {
            normalize_text(k): v for k, v in payload.get("employer_aliases", {}).items()
        }
        for raw in payload.get("skills", []):
            skill = CanonicalSkill(
                key=raw["key"],
                label=raw["label"],
                aliases=raw.get("aliases", []),
                category=raw.get("category"),
                prerequisites=raw.get("prerequisites", []),
                specialty=self.specialty,
            )
            self.skills[skill.key] = skill
            forms = [skill.key.replace("_", " "), *skill.label.values(), *skill.aliases]
            for form in forms:
                self._alias_index.setdefault(_skeleton(form), skill.key)
                self._stem_index.setdefault(_stem(form), skill.key)

    # --------------------------------------------------------------- resolution
    def resolve(self, raw_text: str) -> str | None:
        """Return the canonical key for a raw skill mention, or None."""
        if not raw_text or not raw_text.strip():
            return None
        probe = _skeleton(raw_text)
        if probe in self._alias_index:
            return self._alias_index[probe]

        stemmed = _stem(raw_text)
        if stemmed in self._stem_index:
            return self._stem_index[stemmed]

        # containment: "требуется опыт диагностики ПЛК" contains a known alias.
        # Matched on stems so Russian/Kazakh case endings do not break it.
        best_key, best_len = None, 0
        for alias, key in self._stem_index.items():
            if len(alias) >= 7 and _contains_tokens(stemmed, alias) and len(alias) > best_len:
                best_key, best_len = key, len(alias)
        if best_key:
            return best_key

        # fuzzy: typos and declension endings
        best_key, best_ratio = None, 0.0
        for alias, key in self._stem_index.items():
            ratio = SequenceMatcher(None, stemmed, alias).ratio()
            if ratio > best_ratio:
                best_key, best_ratio = key, ratio
        return best_key if best_ratio >= FUZZY_THRESHOLD else None

    def resolve_or_new(self, raw_text: str) -> str:
        """Resolve, or mint a provisional key so unknown skills are never dropped.

        Provisional keys are prefixed so the UI can show "new skill, not in dictionary"
        and the methodist can confirm it.
        """
        key = self.resolve(raw_text)
        if key:
            return key
        slug = re.sub(r"[^a-z0-9]+", "_",
                      transliterate(normalize_text(raw_text))).strip("_")[:40]
        return f"new:{slug.rstrip('_')}" if slug else "new:unnamed"

    def label(self, key: str, lang: Lang | str = Lang.RU) -> str:
        lang_value = lang.value if isinstance(lang, Lang) else str(lang)
        skill = self.skills.get(key)
        if skill:
            return skill.label.get(lang_value) or skill.label.get("en") or key
        return key.removeprefix("new:").replace("_", " ")

    def labels(self, key: str) -> dict[str, str]:
        skill = self.skills.get(key)
        if skill:
            return dict(skill.label)
        text = self.label(key)
        return {"kk": text, "ru": text, "en": text}

    def is_known(self, key: str) -> bool:
        return key in self.skills

    # ---------------------------------------------------------------- employers
    def normalize_employer(self, name: str) -> str:
        probe = normalize_text(name)
        if not probe:
            return ""
        if probe in self._employer_aliases:
            return self._employer_aliases[probe]
        for alias, key in self._employer_aliases.items():
            if alias and alias in probe:
                return key
        # strip legal forms so "ТОО X" and "X LLP" count as one employer
        probe = re.sub(
            r"\b(тоо|ао|оао|зао|ип|жшс|ақ|llp|llc|ltd|inc|jsc|kz|компания|company)\b",
            " ",
            probe,
        )
        return _WS.sub("_", probe.strip()) or ""


@lru_cache
def get_registry(path: str | None = None) -> SkillRegistry:
    """The deployment's own specialty dictionary: `skills.json`.

    Deliberately one specialty, not all of them. The vocabularies overlap in
    wording while meaning different things - "инвертор" is a frequency inverter
    to an automation engineer and a logic gate to a programmer - so merging them
    into one alias index re-points existing wordings and changes what the demand
    counts mean. Other specialties are read separately, by
    `get_specialty_registries`, for deciding which specialty a document is.
    """
    source = Path(path) if path else DATA_DIR / "skills.json"
    return SkillRegistry(json.loads(source.read_text(encoding="utf-8")))


@lru_cache
def get_specialty_registries() -> dict[str, SkillRegistry]:
    """Every specialty's dictionary the deployment holds, keyed by its code.

    `skills.json` is the deployment's own specialty; each `skills.<name>.json`
    beside it is another specialty the college teaches. Each stays a dictionary
    of its own: they are compared against a document, never merged.
    """
    registries: dict[str, SkillRegistry] = {}
    for path in [DATA_DIR / "skills.json", *sorted(DATA_DIR.glob("skills.*.json"))]:
        registry = SkillRegistry(json.loads(path.read_text(encoding="utf-8")))
        if registry.specialty:
            registries.setdefault(registry.specialty, registry)
    return registries


def normalize_employer(name: str) -> str:
    return get_registry().normalize_employer(name)


# --------------------------------------------------------------- loose matching

_STOPWORD_DF = 3          # a token shared by this many skills carries no signal
_MIN_TOKEN_LEN = 3
_MIN_UNIQUE_TOKEN_LEN = 5


def _tokens(value: str) -> set[str]:
    return {t for t in _stem(value).split() if len(t) >= _MIN_TOKEN_LEN}


class _LooseIndex:
    """Distinctive tokens per skill, for matching free-form text like test tasks.

    Alias containment works well on job ads, which list skills as phrases. A test task
    is a sentence ("Контроллер ушёл в STOP, локализуйте неисправность ПЛК"), so the
    phrase never appears whole. Here a skill is matched by how many of *its own*
    distinctive tokens the text uses — distinctive meaning the token belongs to few
    skills, which is measured from the dictionary rather than hand-listed.
    """

    def __init__(self, registry: "SkillRegistry") -> None:
        per_skill: dict[str, set[str]] = {}
        for key, skill in registry.skills.items():
            tokens: set[str] = set()
            for form in [key.replace("_", " "), *skill.label.values(), *skill.aliases]:
                tokens |= _tokens(form)
            per_skill[key] = tokens
        document_frequency: dict[str, int] = {}
        for tokens in per_skill.values():
            for token in tokens:
                document_frequency[token] = document_frequency.get(token, 0) + 1
        self.distinctive = {
            key: {t for t in tokens if document_frequency[t] < _STOPWORD_DF}
            for key, tokens in per_skill.items()
        }
        self.unique = {
            key: {t for t in tokens if document_frequency[t] == 1}
            for key, tokens in per_skill.items()
        }
        # Tokens from a skill's own name carry more signal than tokens from its
        # aliases: aliases hold vendor and product names ("Siemens", "TIA Portal")
        # that say who made the equipment, not what the task is about.
        self.label_tokens = {
            key: set().union(
                *(_tokens(f) for f in [key.replace("_", " "), *skill.label.values()])
            )
            for key, skill in registry.skills.items()
        }


def _loose_index(registry: "SkillRegistry") -> _LooseIndex:
    if getattr(registry, "_loose", None) is None:
        registry._loose = _LooseIndex(registry)
    return registry._loose


def best_match(text: str, registry: "SkillRegistry | None" = None) -> tuple[str | None, int]:
    """Best skill for a free-form sentence, as (key, matched distinctive tokens).

    Two or more distinctive tokens is a confident match. A single token counts only if
    it is long enough to mean something on its own, and the caller is told the match
    rests on one signal (score == 1) so it can be shown as needing review. Below that
    the function returns None rather than guessing.
    """
    registry = registry or get_registry()
    exact = registry.resolve(text)
    if exact:
        return exact, 99
    index = _loose_index(registry)
    probe = _tokens(text)
    ranked: list[tuple[int, int, int, int, str]] = []
    for key, tokens in index.distinctive.items():
        hits = probe & tokens
        if not hits:
            continue
        if len(hits) == 1 and len(next(iter(hits))) < _MIN_UNIQUE_TOKEN_LEN:
            continue
        label_hits = len(hits & index.label_tokens[key])
        unique_hits = len(hits & index.unique[key])
        # rank: most distinctive tokens, then how many came from the skill's own name,
        # then tokens unique to this skill, then the weight of the evidence; the key
        # breaks any remaining tie so the result is stable across runs.
        ranked.append(
            (len(hits), label_hits, unique_hits, sum(len(h) for h in hits), key)
        )
    if not ranked:
        return None, 0
    best = max(ranked, key=lambda row: row[:4] + (row[4],))
    return best[4], best[0]
