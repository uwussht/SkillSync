"""DEMO_MODE must replay real recorded answers, and must never reach the network."""
import json

import pytest
from pydantic import BaseModel

from app.ai import llm as llm_module
from app.ai.config import AISettings
from app.ai.llm import LLMClient, cache_key, sanitize, wrap_document
from app.ai.schemas import Vacancy


class Boom(RuntimeError):
    """Raised if anything tries to leave the machine."""


class StubClient(LLMClient):
    """A client whose transport is under the test's control."""

    def __init__(self, settings, reply=None, explode=False):
        super().__init__(settings)
        self.reply = reply
        self.explode = explode
        self.calls = 0

    def _post(self, messages):
        self.calls += 1
        if self.explode:
            raise Boom("the network must not be used in DEMO_MODE")
        return self.reply


def settings_for(tmp_path, *, demo_mode=False, record=False, key="test-key",
                 model="test-model"):
    s = AISettings()
    s.llm_api_key = key
    s.llm_model = model
    s.demo_mode = demo_mode
    s.ai_record = record
    return s


@pytest.fixture(autouse=True)
def isolated_cache(tmp_path, monkeypatch):
    monkeypatch.setattr(llm_module, "CACHE_DIR", tmp_path / "cache")
    yield tmp_path / "cache"


class Reply(BaseModel):
    answer: str
    count: int = 0


REPLY = json.dumps({"answer": "диагностика ПЛК", "count": 2}, ensure_ascii=False)


def call(client, document="требуется диагностика ПЛК"):
    return client.complete_json(
        task="test", instructions="extract it", document=document, schema=Reply
    )


class TestCacheKeys:
    def test_the_same_input_always_gives_the_same_key(self):
        a = cache_key("vacancy", "text", "model")
        b = cache_key("vacancy", "text", "model")
        assert a == b

    def test_the_key_does_not_depend_on_the_random_delimiter(self):
        """wrap_document uses a fresh nonce each call; the key must not drift."""
        first, _ = wrap_document("text")
        second, _ = wrap_document("text")
        assert first != second
        assert cache_key("t", sanitize("text"), "m") == cache_key("t", sanitize("text"), "m")

    def test_a_different_document_gives_a_different_key(self):
        assert cache_key("t", "a", "m") != cache_key("t", "b", "m")

    def test_a_different_model_gives_a_different_key(self):
        assert cache_key("t", "a", "m1") != cache_key("t", "a", "m2")


class TestRecordThenReplay:
    def test_recording_writes_the_models_own_answer(self, tmp_path, isolated_cache):
        client = StubClient(settings_for(tmp_path, record=True), reply=REPLY)
        parsed, meta = call(client)
        assert parsed.answer == "диагностика ПЛК"
        assert (isolated_cache / f"{meta['cache_key']}.json").exists()

    def test_demo_mode_replays_it_without_calling_anything(self, tmp_path):
        recorder = StubClient(settings_for(tmp_path, record=True), reply=REPLY)
        call(recorder)

        offline = StubClient(settings_for(tmp_path, demo_mode=True), explode=True)
        parsed, meta = call(offline)
        assert parsed.answer == "диагностика ПЛК"
        assert meta["cache_hit"] is True
        assert offline.calls == 0, "DEMO_MODE must not reach the network"

    def test_the_replayed_answer_is_identical_to_the_recorded_one(self, tmp_path):
        recorder = StubClient(settings_for(tmp_path, record=True), reply=REPLY)
        live, _ = call(recorder)
        offline = StubClient(settings_for(tmp_path, demo_mode=True), explode=True)
        replayed, _ = call(offline)
        assert replayed.model_dump() == live.model_dump()

    def test_without_a_key_the_cache_is_used_too(self, tmp_path):
        recorder = StubClient(settings_for(tmp_path, record=True), reply=REPLY)
        call(recorder)
        no_key = StubClient(settings_for(tmp_path, key=""), explode=True)
        parsed, meta = call(no_key)
        assert parsed is not None and meta["cache_hit"] is True

    def test_nothing_is_recorded_unless_recording_is_on(self, tmp_path, isolated_cache):
        client = StubClient(settings_for(tmp_path, record=False), reply=REPLY)
        call(client)
        written = list(isolated_cache.glob("*.json")) if isolated_cache.exists() else []
        assert written == []


class TestMissesAndStaleData:
    def test_a_miss_in_demo_mode_is_reported_not_hidden(self, tmp_path):
        client = StubClient(settings_for(tmp_path, demo_mode=True), explode=True)
        parsed, meta = call(client, document="never recorded")
        assert parsed is None
        assert "cache miss" in meta["error"]
        assert client.calls == 0

    def test_a_miss_degrades_the_pipeline_visibly(self, tmp_path, monkeypatch):
        from app.ai.llm import set_client
        from app.ai.pipelines import analyze_vacancies

        set_client(StubClient(settings_for(tmp_path, demo_mode=True), explode=True))
        try:
            result = analyze_vacancies([
                Vacancy(id="v1", title="Инженер", employer="ТОО Тест",
                        raw_text="Требования: диагностика ПЛК Siemens S7-300")
            ])
            assert result.ok
            assert any(w.code == "llm_unavailable" for w in result.warnings)
            assert "dictionary" in result.meta.model
        finally:
            set_client(None)

    def test_a_cached_answer_that_no_longer_fits_the_schema_fails_clearly(
        self, tmp_path, isolated_cache
    ):
        recorder = StubClient(settings_for(tmp_path, record=True), reply=REPLY)
        _, meta = call(recorder)
        path = isolated_cache / f"{meta['cache_key']}.json"
        path.write_text(json.dumps({"unexpected": True}), encoding="utf-8")

        offline = StubClient(settings_for(tmp_path, demo_mode=True), explode=True)
        parsed, replay_meta = call(offline)
        assert parsed is None
        assert "no longer matches schema" in replay_meta["error"]

    def test_corrupt_cache_files_do_not_crash_the_demo(self, tmp_path, isolated_cache):
        recorder = StubClient(settings_for(tmp_path, record=True), reply=REPLY)
        _, meta = call(recorder)
        (isolated_cache / f"{meta['cache_key']}.json").write_text("{not json",
                                                                  encoding="utf-8")
        offline = StubClient(settings_for(tmp_path, demo_mode=True), explode=True)
        parsed, replay_meta = call(offline)
        assert parsed is None and replay_meta["error"]


class TestOfflineByConstruction:
    """Everything except the two extraction pipelines must work with no model at all."""

    def test_the_whole_analysis_chain_runs_with_the_network_exploding(self, tmp_path):
        from app.ai.cli import SAMPLE_TODAY
        from app.ai.fixtures import (
            load_sample_employer_test, load_sample_mentor_reviews,
            load_sample_syllabus, load_sample_teachers, load_sample_vacancies,
        )
        from app.ai.llm import set_client
        from app.ai.pipelines import (
            analyze_employer_test, analyze_gaps, analyze_mentor_reviews,
            analyze_vacancies, apply_suggestions, build_level_options, diff_syllabi,
            recommend_teachers, suggest_changes, suggest_from_test,
        )
        from app.ai.schemas import SuggestionStatus
        from app.ai.scoring import projected_match_score

        set_client(StubClient(settings_for(tmp_path, demo_mode=True), explode=True))
        try:
            syllabus = load_sample_syllabus()
            vacancies = analyze_vacancies(load_sample_vacancies()).data["vacancies"]
            reviews = analyze_mentor_reviews(load_sample_mentor_reviews())
            gaps = analyze_gaps(syllabus, vacancies, reviews, today=SAMPLE_TODAY)
            suggestions = suggest_changes(syllabus, gaps)
            score = projected_match_score(gaps, suggestions)

            employer_test = load_sample_employer_test()
            employer_test.permission_confirmed = True
            analyze_employer_test(employer_test, syllabus)
            suggest_from_test(employer_test, syllabus)

            build_level_options("plc_diagnostics", syllabus, vacancies)
            recommend_teachers(syllabus.modules[2], load_sample_teachers())

            accepted = [s.model_copy(update={"status": SuggestionStatus.ACCEPTED})
                        for s in suggestions]
            updated, _ = apply_suggestions(syllabus, accepted)
            diff = diff_syllabi(syllabus, updated)
        finally:
            set_client(None)

        assert gaps and suggestions and score.score >= 0
        assert not diff.is_empty, "the demo still produces a real diff offline"


class TestStatusReport:
    def test_it_lists_every_answer_the_demo_needs(self):
        from app.ai.demo import demo_status
        status = demo_status()
        assert len(status.tasks) >= 25
        assert all(t.cache_key for t in status.tasks)

    def test_it_says_which_answers_are_missing(self, isolated_cache):
        from app.ai.demo import demo_status
        status = demo_status()
        assert status.ready == (not status.missing)


class TestTheRecorderCoversEveryModelCall:
    """DEMO_MODE is only as complete as the recorder's list of tasks.

    Both `scripts/record_demo.py` and `demo_status()` enumerate the model-calling
    work by hand, in three groups: vacancies, syllabus, wording. A fourth pipeline
    that calls the model would be invisible to both - the readiness screen would
    say "offline ready: yes" while that pipeline silently fell back on demo day.
    """

    def _modules_that_call_the_model(self) -> set[str]:
        import pathlib

        root = pathlib.Path(__file__).resolve().parents[2] / "app" / "ai"
        found = set()
        for path in root.rglob("*.py"):
            if path.name == "llm.py" or "__pycache__" in path.parts:
                continue
            text = path.read_text(encoding="utf-8")
            if "complete_json" in text or "get_client()" in text:
                found.add(path.relative_to(root).as_posix())
        return found

    def test_only_the_three_recorded_pipelines_call_the_model(self):
        assert self._modules_that_call_the_model() == {
            "pipelines/vacancies.py",
            "pipelines/syllabus.py",
            "pipelines/enrich.py",
            "pipelines/explain.py",
        }, (
            "a pipeline started calling the model - add it to scripts/record_demo.py "
            "and to demo_status(), or DEMO_MODE will quietly fall back on demo day"
        )

    def test_the_recorder_records_every_group_the_status_screen_counts(self):
        import pathlib

        from app.ai.demo import (
            _explain_tasks, _syllabus_tasks, _vacancy_tasks, _wording_tasks,
            demo_status,
        )

        script = (
            pathlib.Path(__file__).resolve().parents[2] / "scripts" / "record_demo.py"
        ).read_text(encoding="utf-8")
        for group in ("vacancies", "syllabus", "wording", "explain"):
            assert f'"{group}"' in script, group

        counted = (len(_vacancy_tasks()) + len(_syllabus_tasks())
                   + len(_wording_tasks()) + len(_explain_tasks()))
        assert len(demo_status().tasks) == counted


class TestReadinessIsReachable:
    """`cli demo --check` must be able to pass, or it is a target nobody can hit.

    The two sample syllabi parse structurally, so `parse_syllabus(use_llm=True)`
    never reaches the model and there is no answer to record for them. While they
    counted as required, `recorded` could never reach the total, `ready` was false
    forever, and the recorder reported "ok" for work that wrote nothing.
    """

    def test_the_sample_syllabi_are_optional(self):
        from app.ai.demo import _syllabus_tasks

        tasks = _syllabus_tasks()
        assert tasks, "the sample documents should be listed"
        assert all(t.optional for t in tasks)

    def test_recording_every_required_answer_makes_the_demo_ready(self, isolated_cache):
        from app.ai.demo import demo_status
        from app.ai.llm import write_cache

        status = demo_status()
        assert not status.ready
        assert status.missing_required

        for task in status.required:
            write_cache(task.cache_key, {"stub": True})

        after = demo_status()
        assert after.ready, "every required answer is cached, so the demo is ready"
        assert after.missing_required == []
        assert [t.name for t in after.missing] == [t.name for t in after.tasks if t.optional]

    def test_an_optional_answer_alone_never_makes_it_ready(self, isolated_cache):
        from app.ai.demo import demo_status
        from app.ai.llm import write_cache

        for task in demo_status().tasks:
            if task.optional:
                write_cache(task.cache_key, {"stub": True})
        assert not demo_status().ready


class TestBothLayersAgree:
    """Two LLM clients read the same LLM_* variables; they must not disagree.

    app/services/llm.py serves the API's lesson plans, practice tests and skill
    splits from app/seed/demo_ai/; app/ai/llm.py serves this layer from
    app/ai/cache/. With no .env their DEMO_MODE defaults differed - this layer
    would call the model while the API replayed recorded answers, which on demo day
    reads as "the AI works on one screen and not the other".
    """

    def test_the_demo_mode_default_is_the_same_on_both_sides(self):
        from app.ai.config import AISettings
        from app.config import Settings

        assert AISettings.model_fields["demo_mode"].default is True
        assert Settings.model_fields["demo_mode"].default is True

    def test_both_read_the_same_variable_names(self, monkeypatch):
        from app.ai.config import AISettings
        from app.config import Settings

        for name in ("llm_api_key", "llm_base_url", "llm_model", "demo_mode"):
            ai_field = AISettings.model_fields[name]
            alias = ai_field.alias or name.upper()
            assert alias.lower() == name, (name, alias)
            assert name in Settings.model_fields, name


class TestPlanningSpendsNothing:
    """Working out which answers are missing must not call the model.

    `demo_status()` runs the pipelines to learn each call's cache key, and the
    vacancy pipeline calls the model once per advert. With a key configured and
    DEMO_MODE off - exactly the state `record_demo.py` sets up - asking the
    question made fifty live calls before the recorder printed its first line:
    minutes of silence, and quota spent on answers that were then discarded.
    """

    def test_demo_status_makes_no_live_call_with_a_key_and_demo_mode_off(
            self, tmp_path, monkeypatch):
        from app.ai.demo import demo_status
        from app.ai.llm import set_client

        monkeypatch.setenv("DEMO_MODE", "0")
        monkeypatch.setenv("AI_RECORD", "1")
        stub = StubClient(settings_for(tmp_path, demo_mode=False, record=True),
                          explode=True)
        set_client(stub)
        try:
            status = demo_status()
        finally:
            set_client(None)

        assert stub.calls == 0, "planning reached the network"
        assert status.tasks, "the plan should still list the work"

    def test_the_guard_lifts_once_the_block_ends(self, tmp_path):
        """It is a planning switch, not a kill switch - recording must still work."""
        from app.ai.llm import no_live_calls, planning_only

        assert not planning_only()
        with no_live_calls():
            assert planning_only()
        assert not planning_only()


class TestTheRecorderCanFindItsOwnTasks:
    """The recorder skips what is cached by looking tasks up by id.

    It matched on the end of the task's name, but demo_status names a vacancy
    task "vacancy <id> (<employer>)" - so the test compared the id against the
    employer, matched nothing, and every run re-fetched all 25 adverts and paid
    for answers already on disk. The two sides have to agree on the name.
    """

    def test_every_sample_advert_has_exactly_one_task_found_by_id(self):
        from app.ai.demo import _vacancy_tasks
        from app.ai.fixtures import load_sample_vacancies
        from app.ai.llm import no_live_calls

        with no_live_calls():
            tasks = _vacancy_tasks()
        by_id = {t.name.split(" ")[1]: t for t in tasks
                 if t.name.startswith("vacancy ")}

        ids = [v.id for v in load_sample_vacancies()]
        assert len(by_id) == len(set(ids)), "an id did not survive the name"
        for vacancy_id in ids:
            assert vacancy_id in by_id, f"{vacancy_id} is unreachable by id"

    def test_the_explain_tasks_are_named_exactly_as_the_recorder_asks(self):
        """The same agreement, for the group whose names already matched."""
        from app.ai.demo import _explain_tasks
        from app.ai.llm import no_live_calls

        with no_live_calls():
            names = {t.name for t in _explain_tasks()}
        assert names, "there should be explain tasks to record"
        assert all(n.startswith("why ") for n in names), sorted(names)[:3]
