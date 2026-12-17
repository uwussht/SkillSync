from app.ai.pipelines.vacancies import analyze_vacancies, extract_vacancy  # noqa: F401
from app.ai.pipelines.mentors import analyze_mentor_reviews  # noqa: F401
from app.ai.pipelines.coverage import best_module_for, modules_covering  # noqa: F401
from app.ai.pipelines.gaps import (  # noqa: F401
    analyze_gaps,
    plan_compensations,
    suggest_changes,
)
