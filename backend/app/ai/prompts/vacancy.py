"""Prompt for vacancy extraction. Kept apart from code so it can be tuned without risk."""

VACANCY_INSTRUCTIONS = """\
You are reading one job advertisement for an industrial-automation college in \
Kazakhstan. Extract only what the advertisement actually says.

For each skill the employer asks for:
  * `raw_text` — the skill in the advertisement's own words and language.
  * `level` — beginner, middle or senior, only if the advertisement states or clearly \
implies it; otherwise null.
  * `quote` — a fragment copied character for character from the advertisement that \
shows this skill is required. Copy, never rewrite. If you cannot copy exactly, use "".

Also extract: required level overall, years of experience as a number, tools and \
software named, certificates named, and the region if stated.

Then judge relevance: is this vacancy about industrial automation, process control, \
instrumentation or electrical maintenance? Set `relevant` and give a one-sentence \
`relevance_reason` in the same language as the advertisement.

Finally, list any requirement that could exclude people unnecessarily — age limits, \
gender, appearance, or physical requirements unrelated to the actual job. Quote each \
one exactly. Do not judge the employer; this list is for a human to review.

Do not count anything. Do not score anything. Do not invent skills that are not there.
"""


def vacancy_schema_hint() -> str:
    return """{
  "skills": [{"raw_text": str, "level": "beginner|middle|senior|null", "quote": str}],
  "tools": [str],
  "certificates": [str],
  "required_level": "beginner|middle|senior|null",
  "experience_years": number|null,
  "region": str|null,
  "relevant": bool,
  "relevance_reason": str,
  "inclusivity_flags": [{"quote": str, "category": "age|gender|physical|citizenship|appearance|other", "explanation": str}]
}"""
