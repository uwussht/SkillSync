from app.ai.pipelines.vacancies import analyze_vacancies, extract_vacancy  # noqa: F401
from app.ai.pipelines.mentors import analyze_mentor_reviews  # noqa: F401
from app.ai.pipelines.coverage import best_module_for, modules_covering  # noqa: F401
from app.ai.pipelines.gaps import (  # noqa: F401
    analyze_gaps,
    plan_compensations,
    suggest_changes,
)
from app.ai.pipelines.employer_tests import (  # noqa: F401
    analyze_employer_test,
    attach_test_evidence,
    generate_practice_test,
    readiness_with_suggestions,
    set_task_coverage,
    suggest_from_test,
)
from app.ai.pipelines.levels import (  # noqa: F401
    build_lesson_plan,
    build_level_options,
    detect_levels,
    level_summary,
    recommend_level,
)
from app.ai.pipelines.inclusivity import (  # noqa: F401
    adaptations_for,
    find_exclusionary_requirements,
    protected_attributes_in,
)
from app.ai.pipelines.teachers import (  # noqa: F401
    assign_teacher,
    module_required_skills,
    recommend_teachers,
    required_level_for,
    score_teacher,
)
from app.ai.pipelines.syllabus import (  # noqa: F401
    apply_corrections,
    extraction_confidence,
    parse_syllabus,
    validate_syllabus,
)
from app.ai.pipelines.versions import (  # noqa: F401
    apply_suggestions,
    compare_versions,
    create_version,
    diff_syllabi,
    next_number,
    restore_version,
    total_hours,
)
from app.ai.pipelines.enrich import (  # noqa: F401
    enrich_suggestion,
    enrich_suggestions,
    invented_numbers,
    is_usable,
    wording_cache_key,
    wording_prompt,
)

from app.ai.pipelines.requests import (  # noqa: F401
    analyze_request,
    analyze_requests,
    request_employers,
)
from app.ai.pipelines.courses import (  # noqa: F401
    build_course,
    build_practical_test,
    match_courses,
    recommend_course,
)
from app.ai.pipelines.routing import (  # noqa: F401
    Decision,
    decide,
    decide_all,
    summary,
)
