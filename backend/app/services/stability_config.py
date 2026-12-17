# -*- coding: utf-8 -*-
"""Every number behind the stability score lives here.

The score itself is computed in app/services/stability.py, in code. The LLM
only splits and classifies a skill; it never returns points, a total or a
recommendation.
"""
from __future__ import annotations

# --------------------------------------------------------------------------- #
# Window
# --------------------------------------------------------------------------- #
WINDOW_MONTHS = 12            # vacancies and company requests older than this
                              # do not feed any signal

# --------------------------------------------------------------------------- #
# Signal 1 - demand (max 30): 6 points per unique employer, full at 5
# --------------------------------------------------------------------------- #
DEMAND_MAX = 30
DEMAND_POINTS_PER_EMPLOYER = 6
DEMAND_EMPLOYERS_FOR_FULL = 5

# --------------------------------------------------------------------------- #
# Signal 2 - persistence (max 25): 25 x distinct months / 6, full at 6 months.
# Under MIN_HISTORY_MONTHS of data the signal is 0 and the UI says so.
# --------------------------------------------------------------------------- #
PERSISTENCE_MAX = 25
PERSISTENCE_MONTHS_FOR_FULL = 6
MIN_HISTORY_MONTHS = 3

# --------------------------------------------------------------------------- #
# Signal 3 - future need (max 25): companies that answered "yes" to
# "Will you need this skill in 2-3 years?"
# --------------------------------------------------------------------------- #
FUTURE_MAX = 25
FUTURE_POINTS_BY_COMPANIES = {0: 0, 1: 9, 2: 17}   # 3 or more -> FUTURE_MAX
FUTURE_NEED_YES = "yes"
FUTURE_NEED_CHOICES = ("yes", "no", "not_sure")

# --------------------------------------------------------------------------- #
# Signal 4 - generality (max 20), by skill type
# --------------------------------------------------------------------------- #
GENERALITY_MAX = 20
SKILL_TYPES = ("general", "mixed", "product_specific", "company_internal")
GENERALITY_POINTS = {
    "general": 20,
    "mixed": 10,
    "product_specific": 0,
    "company_internal": 0,
}

TOTAL_MAX = DEMAND_MAX + PERSISTENCE_MAX + FUTURE_MAX + GENERALITY_MAX   # 100

# --------------------------------------------------------------------------- #
# Recommendation, applied in this order
# --------------------------------------------------------------------------- #
RECOMMENDATIONS = ("company_training", "watch_list", "short_course", "syllabus")
WATCH_LIST_BELOW = 40
SYLLABUS_FROM = 70            # 40..69 -> short course

DECISION_CHOICES = RECOMMENDATIONS
