import pytest

from app.ai.fixtures import (
    load_sample_mentor_reviews, load_sample_syllabus, load_sample_vacancies,
)
from app.ai.pipelines import (
    analyze_gaps, analyze_mentor_reviews, analyze_vacancies, suggest_changes,
)
from app.ai.pipelines.gaps import plan_compensations
from app.ai.schemas import (
    GapStatus, Lang, Module, SuggestionKind, SuggestionStatus, Topic,
)
from app.ai.scoring import projected_match_score
from app.ai.cli import SAMPLE_TODAY


@pytest.fixture(scope="module")
def world():
    syllabus = load_sample_syllabus()
    vacancies = analyze_vacancies(load_sample_vacancies()).data["vacancies"]
    reviews = analyze_mentor_reviews(load_sample_mentor_reviews())
    gaps = analyze_gaps(syllabus, vacancies, reviews, today=SAMPLE_TODAY)
    return syllabus, vacancies, reviews, gaps


def gap_for(gaps, key):
    return next(g for g in gaps if g.skill_key == key)


class TestGapDetection:
    def test_the_demo_gap_is_found(self, world):
        gap = gap_for(world[3], "plc_diagnostics")
        assert gap.status is GapStatus.TO_ADD
        assert gap.unique_employers >= 5 and gap.in_demand

    def test_a_skill_the_syllabus_teaches_is_marked_covered(self, world):
        gap = gap_for(world[3], "plc_programming")
        assert gap.status is GapStatus.COVERED
        assert gap.covered_by_module_ids == ["m3"]

    def test_in_demand_needs_three_unique_employers(self, world):
        for gap in world[3]:
            assert gap.in_demand == (gap.unique_employers >= 3)

    def test_gaps_are_ordered_with_the_most_demanded_first(self, world):
        to_add = [g for g in world[3] if g.status is GapStatus.TO_ADD]
        assert to_add[0].skill_key == "plc_diagnostics"

    def test_mentor_confirmation_reaches_the_gap(self, world):
        assert len(gap_for(world[3], "plc_diagnostics").mentor_ids) >= 2

    def test_methodist_exclusion_keeps_the_reason_and_the_evidence(self, world):
        syllabus, vacancies, reviews, _ = world
        gaps = analyze_gaps(
            syllabus, vacancies, reviews, today=SAMPLE_TODAY,
            exclusions={"english_technical": (GapStatus.NOT_FOR_SPECIALTY,
                                              "Преподаётся отдельной дисциплиной")},
        )
        gap = gap_for(gaps, "english_technical")
        assert gap.status is GapStatus.NOT_FOR_SPECIALTY
        assert gap.exclusion_reason and gap.evidence, "an excluded skill stays visible"

    def test_excluding_a_skill_raises_the_match_score_only_through_the_denominator(self, world):
        syllabus, vacancies, reviews, gaps = world
        before = projected_match_score(gaps, []).score
        after = projected_match_score(
            analyze_gaps(syllabus, vacancies, reviews, today=SAMPLE_TODAY,
                         exclusions={"english_technical":
                                     (GapStatus.NOT_FOR_SPECIALTY, "отдельный предмет")}),
            [],
        ).score
        assert after > before


class TestEvidenceChain:
    def test_every_quote_in_evidence_is_verified(self, world):
        for gap in world[3]:
            assert all(e.quote.verified for e in gap.evidence)

    def test_evidence_shows_one_quote_per_employer(self, world):
        gap = gap_for(world[3], "plc_diagnostics")
        employers = [e.quote.employer for e in gap.evidence if e.quote.employer]
        assert len(employers) == len(set(employers))

    def test_evidence_spans_the_three_languages_of_the_sources(self, world):
        texts = " ".join(e.quote.text for e in gap_for(world[3], "plc_diagnostics").evidence)
        assert "troubleshooting of PLC faults" in texts        # English ad
        assert "ақаулықтарын диагностикалау" in texts          # Kazakh ad

    def test_a_skill_nobody_asked_for_produces_no_gap(self, world):
        assert all(g.skill_key != "ex_equipment" or g.unique_employers > 0
                   for g in world[3])


@pytest.fixture(scope="module")
def suggestions(world):
    return suggest_changes(world[0], world[3], lang=Lang.RU)


class TestSuggestions:
    def test_nothing_is_applied_without_the_methodist(self, suggestions):
        assert suggestions
        assert all(s.status is SuggestionStatus.PENDING for s in suggestions)

    def test_each_gap_gets_a_topic_and_an_outcome_to_act_on_separately(self, suggestions):
        kinds = {s.kind for s in suggestions if s.skill_key == "plc_diagnostics"}
        assert kinds == {SuggestionKind.ADD_TOPIC, SuggestionKind.ADD_OUTCOME}

    def test_suggestions_only_target_in_demand_uncovered_skills(self, world, suggestions):
        for suggestion in suggestions:
            gap = gap_for(world[3], suggestion.skill_key)
            assert gap.status is GapStatus.TO_ADD and gap.in_demand

    def test_plc_diagnostics_lands_in_the_plc_module(self, suggestions):
        topic = next(s for s in suggestions
                     if s.skill_key == "plc_diagnostics"
                     and s.kind is SuggestionKind.ADD_TOPIC)
        assert topic.module_id == "m3"

    def test_every_suggestion_carries_the_full_why_chain(self, suggestions):
        for suggestion in suggestions:
            assert suggestion.rationale, "why"
            assert suggestion.evidence, "quotes"
            assert suggestion.after, "the change itself"
            assert suggestion.confidence.total > 0, "confidence breakdown"

    def test_rationale_is_translated_but_quotes_are_not(self, world):
        ru = suggest_changes(world[0], world[3], lang=Lang.RU)[0]
        en = suggest_changes(world[0], world[3], lang=Lang.EN)[0]
        kk = suggest_changes(world[0], world[3], lang=Lang.KK)[0]
        assert ru.rationale != en.rationale != kk.rationale
        assert [e.quote.text for e in ru.evidence] == [e.quote.text for e in en.evidence]

    def test_accepting_every_suggestion_closes_the_in_demand_gaps(self, world, suggestions):
        accepted = [s.model_copy(update={"status": SuggestionStatus.ACCEPTED})
                    for s in suggestions]
        score = projected_match_score(world[3], accepted)
        assert score.score < 100 and score.projected_score == 100.0


class TestHoursBalance:
    def module(self, topics):
        return Module(id="m", title="Модуль", order=1, hours_total=sum(t.hours for t in topics),
                      topics=topics)

    def test_locked_topics_are_never_cut(self):
        module = self.module([Topic(id="a", title="Закреплённая", hours=30, locked=True),
                              Topic(id="b", title="Обычная", hours=30)])
        comps, _ = plan_compensations(module, 10, Lang.RU)
        assert {c.topic_id for c in comps} == {"b"}

    def test_a_topic_is_never_cut_below_half(self):
        module = self.module([Topic(id="b", title="Обычная", hours=10)])
        comps, warnings = plan_compensations(module, 20, Lang.RU)
        assert comps[0].hours_to >= 5
        assert any(w.code == "hours_overflow" for w in warnings)

    def test_all_locked_means_a_warning_not_a_silent_overflow(self):
        module = self.module([Topic(id="a", title="A", hours=30, locked=True)])
        comps, warnings = plan_compensations(module, 10, Lang.RU)
        assert comps == [] and warnings[0].code == "hours_overflow"

    def test_compensation_covers_the_added_hours_when_there_is_room(self):
        module = self.module([Topic(id="a", title="A", hours=40),
                              Topic(id="b", title="B", hours=40)])
        comps, warnings = plan_compensations(module, 14, Lang.RU)
        assert sum(c.hours_from - c.hours_to for c in comps) >= 14
        assert not warnings

    def test_each_cut_explains_itself(self):
        module = self.module([Topic(id="a", title="A", hours=40)])
        comps, _ = plan_compensations(module, 10, Lang.RU)
        assert all(c.reason for c in comps)

    def test_the_real_syllabus_compensates_without_touching_locked_topics(self, world):
        syllabus, _, _, gaps = world
        topic = next(s for s in suggest_changes(syllabus, gaps, lang=Lang.RU)
                     if s.skill_key == "plc_diagnostics"
                     and s.kind is SuggestionKind.ADD_TOPIC)
        locked = {t.id for m in syllabus.modules for t in m.topics if t.locked}
        assert topic.compensations
        assert not ({c.topic_id for c in topic.compensations} & locked)
        assert sum(c.hours_from - c.hours_to for c in topic.compensations) >= topic.hours_delta


class TestPrerequisites:
    def test_a_skill_whose_prerequisite_is_missing_is_flagged(self, world):
        syllabus, vacancies, reviews, _ = world
        stripped = syllabus.model_copy(deep=True)
        module = next(m for m in stripped.modules if m.id == "m3")
        module.topics = [t for t in module.topics if "рограммирование" not in t.title]
        module.outcomes = []
        gaps = analyze_gaps(stripped, vacancies, reviews, today=SAMPLE_TODAY)
        topic = next(s for s in suggest_changes(stripped, gaps, lang=Lang.RU)
                     if s.skill_key == "plc_diagnostics"
                     and s.kind is SuggestionKind.ADD_TOPIC)
        assert any(w.code == "prerequisite_missing" for w in topic.warnings)
