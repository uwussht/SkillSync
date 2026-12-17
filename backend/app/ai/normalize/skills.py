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

FUZZY_THRESHOLD = 0.88


def normalize_text(value: str) -> str:
    """Lowercase, strip punctuation, collapse whitespace, fold NFKC."""
    value = unicodedata.normalize("NFKC", value or "").lower().strip()
    value = value.replace("ё", "е").replace("і", "и").replace("ә", "а")
    value = _PUNCT.sub(" ", value)
    return _WS.sub(" ", value).strip()


def _skeleton(value: str) -> str:
    """Normalized form with homoglyphs folded, for near-duplicate detection."""
    return normalize_text(value).translate(_HOMOGLYPHS)


# Russian and Kazakh are heavily inflected: "поиск" / "поиска" / "поиску" are one word.
# A full stemmer is overkill here; truncating long tokens folds the case endings that
# actually appear in job ads without merging unrelated words.
_STEM_LEN = 5


def _stem(value: str) -> str:
    return " ".join(
        token[:_STEM_LEN] if len(token) > _STEM_LEN else token
        for token in _skeleton(value).split()
    )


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
        slug = re.sub(r"[^a-z0-9]+", "_", _skeleton(raw_text)).strip("_")[:40]
        return f"new:{slug}" if slug else "new:unnamed"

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
    source = Path(path) if path else DATA_DIR / "skills.json"
    return SkillRegistry(json.loads(source.read_text(encoding="utf-8")))


def normalize_employer(name: str) -> str:
    return get_registry().normalize_employer(name)
