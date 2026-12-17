import pytest

from app.ai.cli import SAMPLE_TODAY
from app.ai.fixtures import (
    load_sample_mentor_reviews, load_sample_syllabus, load_sample_vacancies,
)
from app.ai.pipelines import (
    analyze_gaps, analyze_mentor_reviews, analyze_vacancies, apply_suggestions,
    compare_versions, create_version, diff_syllabi, next_number, restore_version,
    suggest_changes, total_hours,
)
from app.ai.schemas import (
    Compensation, DiffKind, Lang, Suggestion, SuggestionKind, SuggestionStatus,
)


@pytest.fixture(scope="module")
def world():
    syllabus = load_sample_syllabus()
    vacancies = analyze_vacancies(load_sample_vacancies()).data["vacancies"]
    reviews = analyze_mentor_reviews(load_sample_mentor_reviews())
    gaps = analyze_gaps(syllabus, vacancies, reviews, today=SAMPLE_TODAY)
    return syllabus, gaps, suggest_changes(syllabus, gaps)


def accepted_for(suggestions, skill):
    return [s.model_copy(update={"status": SuggestionStatus.ACCEPTED})
            for s in suggestions if s.skill_key == skill]


class TestApplying:
    def test_only_approved_changes_are_applied(self, world):
        syllabus, _, suggestions = world
        after, _ = apply_suggestions(syllabus, suggestions)   # all still PENDING
        assert after.model_dump() == syllabus.model_dump()

    def test_a_rejected_change_does_nothing(self, world):
        syllabus, _, suggestions = world
        rejected = [s.model_copy(update={"status": SuggestionStatus.REJECTED})
                    for s in suggestions]
        after, _ = apply_suggestions(syllabus, rejected)
        assert total_hours(after) == total_hours(syllabus)

    def test_an_accepted_topic_is_added_and_marked_new(self, world):
        syllabus, _, suggestions = world
        after, _ = apply_suggestions(syllabus, accepted_for(suggestions, "plc_diagnostics"))
        module = next(m for m in after.modules if m.id == "m3")
        new = [t for t in module.topics if t.is_new]
        assert len(new) == 1 and "Диагностика ПЛК" in new[0].title

    def test_an_accepted_outcome_is_added_and_marked_new(self, world):
        syllabus, _, suggestions = world
        after, _ = apply_suggestions(syllabus, accepted_for(suggestions, "plc_diagnostics"))
        module = next(m for m in after.modules if m.id == "m3")
        assert any(o.is_new for o in module.outcomes)

    def test_an_edited_change_uses_the_methodists_wording(self, world):
        syllabus, _, suggestions = world
        edited = [
            s.model_copy(update={"status": SuggestionStatus.EDITED,
                                 "edited_text": "Диагностика ПЛК на стенде Siemens"})
            for s in suggestions
            if s.skill_key == "plc_diagnostics" and s.kind is SuggestionKind.ADD_TOPIC
        ]
        after, _ = apply_suggestions(syllabus, edited)
        module = next(m for m in after.modules if m.id == "m3")
        assert any(t.title == "Диагностика ПЛК на стенде Siemens" for t in module.topics)

    def test_the_original_syllabus_is_never_mutated(self, world):
        syllabus, _, suggestions = world
        before = syllabus.model_dump()
        apply_suggestions(syllabus, accepted_for(suggestions, "plc_diagnostics"))
        assert syllabus.model_dump() == before

    def test_compensations_free_the_hours_they_promised(self, world):
        syllabus, _, suggestions = world
        accepted = accepted_for(suggestions, "plc_diagnostics")
        after, _ = apply_suggestions(syllabus, accepted)
        topic_suggestion = next(s for s in accepted if s.kind is SuggestionKind.ADD_TOPIC)
        module = next(m for m in after.modules if m.id == "m3")
        for compensation in topic_suggestion.compensations:
            topic = next(t for t in module.topics if t.id == compensation.topic_id)
            assert topic.hours == compensation.hours_to

    def test_a_locked_topic_is_never_shortened_even_as_compensation(self, world):
        syllabus, _, suggestions = world
        locked = syllabus.model_copy(deep=True)
        for module in locked.modules:
            for topic in module.topics:
                topic.locked = True
        accepted = accepted_for(suggestions, "plc_diagnostics")
        after, warnings = apply_suggestions(locked, accepted)
        for module_before, module_after in zip(locked.modules, after.modules):
            for a, b in zip(module_before.topics, module_after.topics):
                assert a.hours == b.hours
        assert any(w.code == "topic_locked" for w in warnings)

    def test_a_change_aimed_at_a_missing_module_warns_instead_of_failing(self, world):
        syllabus, _, _ = world
        orphan = Suggestion(id="x", kind=SuggestionKind.ADD_TOPIC, module_id="nope",
                            title="Тема", status=SuggestionStatus.ACCEPTED)
        after, warnings = apply_suggestions(syllabus, [orphan])
        assert any(w.code == "module_missing" for w in warnings)
        assert len(after.modules) == len(syllabus.modules)

    def test_removing_a_locked_topic_is_refused_with_a_warning(self, world):
        syllabus, _, _ = world
        locked_title = next(
            t.title for m in syllabus.modules for t in m.topics if t.locked
        )
        module_id = next(
            m.id for m in syllabus.modules
            for t in m.topics if t.title == locked_title
        )
        removal = Suggestion(id="x", kind=SuggestionKind.REMOVE_TOPIC,
                             module_id=module_id, title="Убрать", before=locked_title,
                             status=SuggestionStatus.ACCEPTED)
        after, warnings = apply_suggestions(syllabus, [removal])
        assert any(w.code == "topic_locked" for w in warnings)
        assert any(t.title == locked_title
                   for m in after.modules for t in m.topics)


class TestDiff:
    def test_it_reports_what_was_added(self, world):
        syllabus, _, suggestions = world
        after, _ = apply_suggestions(syllabus, accepted_for(suggestions, "plc_diagnostics"))
        diff = diff_syllabi(syllabus, after)
        added = [e for e in diff.entries if e.kind is DiffKind.ADDED]
        assert {e.target for e in added} == {"topic", "outcome"}

    def test_it_reports_the_hours_it_moved(self, world):
        syllabus, _, suggestions = world
        after, _ = apply_suggestions(
            syllabus, accepted_for(suggestions, "plc_diagnostics"))
        diff = diff_syllabi(syllabus, after)
        hours = [e for e in diff.entries if e.target == "hours"]
        assert hours and all(e.hours_delta for e in hours)

    def test_every_entry_carries_a_text_label_not_only_a_colour(self, world):
        syllabus, _, suggestions = world
        after, _ = apply_suggestions(syllabus, accepted_for(suggestions, "plc_diagnostics"))
        assert all(e.label for e in diff_syllabi(syllabus, after).entries)

    def test_labels_follow_the_interface_language(self, world):
        syllabus, _, suggestions = world
        after, _ = apply_suggestions(syllabus, accepted_for(suggestions, "plc_diagnostics"))
        labels = {
            lang: diff_syllabi(syllabus, after, lang=lang).entries[0].label
            for lang in (Lang.RU, Lang.KK, Lang.EN)
        }
        assert len(set(labels.values())) == 3

    def test_identical_syllabi_produce_an_empty_diff(self, world):
        syllabus, _, _ = world
        assert diff_syllabi(syllabus, syllabus).is_empty

    def test_a_removed_module_is_reported_as_removed(self, world):
        syllabus, _, _ = world
        shorter = syllabus.model_copy(deep=True)
        shorter.modules = shorter.modules[:-1]
        entries = diff_syllabi(syllabus, shorter).entries
        assert any(e.kind is DiffKind.REMOVED and e.target == "module" for e in entries)

    def test_a_renamed_topic_is_reported_as_changed_with_both_texts(self, world):
        syllabus, _, _ = world
        renamed = syllabus.model_copy(deep=True)
        topic = renamed.modules[0].topics[0]
        original = topic.title
        topic.title = "Новое название темы"
        entry = next(e for e in diff_syllabi(syllabus, renamed).entries
                     if e.target == "topic")
        assert entry.kind is DiffKind.CHANGED
        assert entry.before == original and entry.after == "Новое название темы"

    def test_counts_summarise_the_diff(self, world):
        syllabus, _, suggestions = world
        after, _ = apply_suggestions(syllabus, accepted_for(suggestions, "plc_diagnostics"))
        diff = diff_syllabi(syllabus, after)
        assert sum(diff.counts.values()) == len(diff.entries)


class TestVersions:
    def test_a_version_records_who_when_what_and_why(self, world):
        syllabus, gaps, suggestions = world
        accepted = accepted_for(suggestions, "plc_diagnostics")
        after, _ = apply_suggestions(syllabus, accepted)
        version = create_version(syllabus, after, accepted,
                                 author="Методист А.", number=2)
        assert version.author == "Методист А."
        assert version.created_at is not None
        assert version.applied_suggestion_ids == [s.id for s in accepted]
        assert version.reasons and version.summary

    def test_pending_suggestions_are_not_recorded_as_applied(self, world):
        syllabus, _, suggestions = world
        version = create_version(syllabus, syllabus, suggestions,
                                 author="М", number=2)
        assert version.applied_suggestion_ids == []

    def test_the_snapshot_is_independent_of_later_edits(self, world):
        syllabus, _, suggestions = world
        after, _ = apply_suggestions(syllabus, accepted_for(suggestions, "plc_diagnostics"))
        version = create_version(syllabus, after, [], author="М", number=2)
        after.modules[0].title = "Переименовано позже"
        assert version.snapshot.modules[0].title != "Переименовано позже"

    def test_numbers_increment(self, world):
        syllabus, _, _ = world
        v1 = create_version(syllabus, syllabus, [], author="М", number=1)
        assert next_number([v1]) == 2
        assert next_number([]) == 1

    def test_any_two_versions_can_be_compared(self, world):
        syllabus, _, suggestions = world
        after, _ = apply_suggestions(syllabus, accepted_for(suggestions, "plc_diagnostics"))
        v1 = create_version(syllabus, syllabus, [], author="М", number=1)
        v2 = create_version(syllabus, after, [], author="М", number=2)
        diff = compare_versions(v1, v2)
        assert diff.from_label == "v1" and diff.to_label == "v2"
        assert not diff.is_empty


class TestRestore:
    def test_restoring_brings_back_the_old_content(self, world):
        syllabus, _, suggestions = world
        after, _ = apply_suggestions(syllabus, accepted_for(suggestions, "plc_diagnostics"))
        v1 = create_version(syllabus, syllabus, [], author="М", number=1)
        v2 = create_version(syllabus, after, [], author="М", number=2)
        restored, _ = restore_version(v1, [v1, v2], author="М")
        assert restored.model_dump() == syllabus.model_dump()

    def test_restoring_adds_a_version_instead_of_erasing_history(self, world):
        syllabus, _, suggestions = world
        after, _ = apply_suggestions(syllabus, accepted_for(suggestions, "plc_diagnostics"))
        v1 = create_version(syllabus, syllabus, [], author="М", number=1)
        v2 = create_version(syllabus, after, [], author="М", number=2)
        _, v3 = restore_version(v1, [v1, v2], author="Методист Б.")
        assert v3.number == 3
        assert v3.restored_from == v1.id
        assert v3.author == "Методист Б."
        assert v2.snapshot is not None, "the version restored over is still there"

    def test_the_restore_is_described_in_the_history(self, world):
        syllabus, _, _ = world
        v1 = create_version(syllabus, syllabus, [], author="М", number=1)
        _, v2 = restore_version(v1, [v1], author="М")
        assert "Восстановлена версия 1" in v2.summary

    def test_a_version_without_a_snapshot_cannot_be_restored(self, world):
        syllabus, _, _ = world
        version = create_version(syllabus, syllabus, [], author="М", number=1)
        version.snapshot = None
        with pytest.raises(ValueError):
            restore_version(version, [version], author="М")
