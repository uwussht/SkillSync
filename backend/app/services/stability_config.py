# -*- coding: utf-8 -*-
"""Every number behind the stability score - re-exported from one place.

The weights, thresholds and rules live in `app/ai/scoring.py`, next to the
confidence, match and readiness scores, because the four are shown side by side
and must never disagree. This module keeps the names the router, the seeds and
the screens already use, so changing a weight means changing one line in the AI
layer and nothing here.

The LLM only splits and classifies a skill; it never returns points, a total or
a recommendation.
"""
from __future__ import annotations

from app.ai import scoring as _s
from app.ai.schemas import FutureNeed, Route, SkillKind

# --------------------------------------------------------------------------- #
# Window
# --------------------------------------------------------------------------- #
WINDOW_MONTHS = _s.WINDOW_MONTHS       # evidence older than this feeds no signal

# --------------------------------------------------------------------------- #
# Signal 1 - demand (max 30): 6 points per unique employer, full at 5
# --------------------------------------------------------------------------- #
DEMAND_MAX = _s.DEMAND_MAX
DEMAND_POINTS_PER_EMPLOYER = _s.DEMAND_POINTS_PER_EMPLOYER
DEMAND_EMPLOYERS_FOR_FULL = _s.DEMAND_EMPLOYERS_FOR_FULL

# --------------------------------------------------------------------------- #
# Signal 2 - persistence (max 25): 25 x distinct months / 6, full at 6 months.
# Under MIN_HISTORY_MONTHS of data the signal is 0 and the UI says so.
# --------------------------------------------------------------------------- #
PERSISTENCE_MAX = _s.PERSISTENCE_MAX
PERSISTENCE_MONTHS_FOR_FULL = _s.PERSISTENCE_MONTHS_FOR_FULL
MIN_HISTORY_MONTHS = _s.MIN_HISTORY_MONTHS

# --------------------------------------------------------------------------- #
# Signal 3 - future need (max 25): companies that answered "yes" to
# "Will you need this skill in 2-3 years?"
# --------------------------------------------------------------------------- #
FUTURE_MAX = _s.FUTURE_MAX
FUTURE_POINTS_BY_COMPANIES = dict(_s.FUTURE_POINTS_BY_COMPANIES)   # 3 or more -> FUTURE_MAX
FUTURE_NEED_YES = FutureNeed.YES.value
FUTURE_NEED_CHOICES = tuple(n.value for n in FutureNeed)

# --------------------------------------------------------------------------- #
# Signal 4 - generality (max 20), by skill type
# --------------------------------------------------------------------------- #
GENERALITY_MAX = _s.GENERALITY_MAX
SKILL_TYPES = tuple(k.value for k in SkillKind)
GENERALITY_POINTS = {k.value: v for k, v in _s.GENERALITY_POINTS.items()}

TOTAL_MAX = _s.TOTAL_MAX

# --------------------------------------------------------------------------- #
# Recommendation, applied in this order
# --------------------------------------------------------------------------- #
# The API spells a short course "short_course"; the AI layer calls the same thing
# Route.COURSE. Route.api_value is the one spelling, so neither side translates
# by hand.
RECOMMENDATIONS = (
    Route.COMPANY_TRAINING.api_value,
    Route.WATCH_LIST.api_value,
    Route.COURSE.api_value,
    Route.SYLLABUS.api_value,
)
WATCH_LIST_BELOW = _s.WATCH_LIST_BELOW
SYLLABUS_FROM = _s.SYLLABUS_FROM       # 40..69 -> short course

DECISION_CHOICES = RECOMMENDATIONS
