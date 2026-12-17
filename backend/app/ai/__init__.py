"""SkillSync AI layer.

Owned by the AI engineer. Depends on nothing from FastAPI or SQLAlchemy so it can be
developed and tested standalone. Everything in here follows one rule:

    the LLM extracts and proposes; code counts, scores and verifies.
"""
from app.ai.schemas import *  # noqa: F401,F403
