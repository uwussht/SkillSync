"""The model may reword a suggestion. It may not renumber it."""
import json

import pytest

from app.ai.config import AISettings
from app.ai.llm import LLMError, LLMClient, set_client
from app.ai.pipelines import enrich_suggestion, enrich_suggestions
from app.ai.pipelines.enrich import invented_numbers, is_usable, numbers_in
from app.ai.schemas import (
    Evidence, Lang, Level, Quote, SkillGap, SourceType, Suggestion, SuggestionKind,
    SuggestionStatus,
)


class ScriptedClient(LLMClient):
    """Returns whatever the test tells it to, and records the prompt it was given."""

    def __init__(self, payload=None, fail=False):
        settings = AISettings()
        settings.llm_api_key = "test-key"
        settings.llm_model = "test-model"
        settings.demo_mode = False
        settings.ai_record = False
        super().__init__(settings)
        self.payload = payload
        self.fail = fail
        self.prompts: list[str] = []

    def _post(self, messages):
        self.prompts.append(messages[-1]["content"])
        if self.fail:
            raise LLMError("model unavailable")
        return json.dumps(self.payload, ensure_ascii=False)


@pytest.fixture
def suggestion():
    quote = Quote(text="диагностика ПЛК Siemens S7-400 и устранение неисправностей",
                  source_type=SourceType.VACANCY, source_id="v01",
                  employer="ТОО «Тенгизшевройл»", verified=True)
    item = Suggestion(
        id="sg-1", kind=SuggestionKind.ADD_TOPIC, module_id="m3",
        skill_key="plc_diagnostics", title="Шаблонный заголовок",
        after="Шаблонный заголовок — 14 ч.", rationale="Шаблонное обоснование.",
        hours_delta=14, level=Level.MIDDLE,
        evidence=[Evidence(skill="plc_diagnostics", quote=quote)],
    )
    item.confidence.total = 100.0
    return item


@pytest.fixture
def gap():
    return SkillGap(skill_key="plc_diagnostics",
                    label={"kk": "ПЛК диагностикасы", "ru": "Диагностика ПЛК",
                           "en": "PLC diagnostics"},
                    unique_employers=7, mentor_ids=["r1", "r3", "r5"], in_demand=True)


@pytest.fixture(autouse=True)
def restore_client():
    yield
    set_client(None)


GOOD = {
    "topic_title": "Диагностика отказов ПЛК и работа с диагностическим буфером",
    "outcome_text": "Находит причину отказа контроллера и обосновывает порядок действий",
    "rationale": "Навык требуют 7 работодателей региона, и ни один модуль программы его "
                 "не формирует. Наставники подтверждают разрыв.",
}


class TestNumberGuard:
    def test_numbers_from_the_facts_are_allowed(self):
        allowed = numbers_in("Работодателей: 7\nSiemens S7-400")
        assert invented_numbers("7 работодателей, стенд S7-400", allowed) == set()

    def test_a_number_it_was_never_given_is_caught(self):
        assert invented_numbers("12 работодателей", {7.0}) == {12.0}

    def test_a_rounded_number_is_still_an_invented_number(self):
        assert invented_numbers("около 10 работодателей", {7.0}) == {10.0}

    def test_the_model_cannot_inflate_the_employer_count(self, suggestion, gap):
        set_client(ScriptedClient({**GOOD,
                                   "rationale": "Навык требуют 25 работодателей."}))
        updated, _, warnings = enrich_suggestion(suggestion, gap)
        assert updated.rationale == "Шаблонное обоснование."
        assert any(w.code == "ai_wording_rejected"
                   and "states numbers it was not given" in w.message
                   for w in warnings)

    def test_a_rejected_field_does_not_block_the_others(self, suggestion, gap):
        set_client(ScriptedClient({**GOOD, "rationale": "Требуют 99 работодателей."}))
        updated, _, _ = enrich_suggestion(suggestion, gap)
        assert updated.title == GOOD["topic_title"]
        assert updated.rationale == "Шаблонное обоснование."


class TestOtherGuards:
    def test_protected_attributes_are_rejected(self, suggestion, gap):
        set_client(ScriptedClient({**GOOD,
                                   "rationale": "Подходит, так как это мужчина."}))
        updated, _, warnings = enrich_suggestion(suggestion, gap)
        assert updated.rationale == "Шаблонное обоснование."
        assert any("protected" in w.message for w in warnings)

    def test_empty_wording_is_rejected(self, suggestion, gap):
        set_client(ScriptedClient({**GOOD, "topic_title": "   "}))
        updated, _, _ = enrich_suggestion(suggestion, gap)
        assert updated.title == "Шаблонный заголовок"

    def test_an_overlong_title_is_rejected(self, suggestion, gap):
        set_client(ScriptedClient({**GOOD, "topic_title": "Тема " * 60}))
        updated, _, _ = enrich_suggestion(suggestion, gap)
        assert updated.title == "Шаблонный заголовок"

    def test_a_clean_text_passes(self):
        ok, why = is_usable("Нормальная формулировка без чисел", set(), 200)
        assert ok and why == ""


class TestWhatMayChange:
    def test_good_wording_replaces_the_template(self, suggestion, gap):
        set_client(ScriptedClient(GOOD))
        updated, _, warnings = enrich_suggestion(suggestion, gap)
        assert updated.title == GOOD["topic_title"]
        assert updated.rationale == GOOD["rationale"]
        assert warnings == []

    def test_the_hours_evidence_and_confidence_are_untouched(self, suggestion, gap):
        set_client(ScriptedClient(GOOD))
        updated, _, _ = enrich_suggestion(suggestion, gap)
        assert updated.hours_delta == 14
        assert updated.confidence.total == 100.0
        assert [e.quote.text for e in updated.evidence] == \
               [e.quote.text for e in suggestion.evidence]
        assert updated.status is SuggestionStatus.PENDING

    def test_the_hours_in_the_after_text_still_match_the_computed_hours(self, suggestion, gap):
        set_client(ScriptedClient(GOOD))
        updated, _, _ = enrich_suggestion(suggestion, gap)
        assert "14 ч." in updated.after

    def test_an_outcome_suggestion_takes_the_outcome_wording(self, suggestion, gap):
        outcome = suggestion.model_copy(update={"kind": SuggestionKind.ADD_OUTCOME})
        set_client(ScriptedClient(GOOD))
        updated, _, _ = enrich_suggestion(outcome, gap)
        assert updated.title == GOOD["outcome_text"]
        assert updated.after == GOOD["outcome_text"]

    def test_the_original_suggestion_is_not_mutated(self, suggestion, gap):
        set_client(ScriptedClient(GOOD))
        before = suggestion.model_dump()
        enrich_suggestion(suggestion, gap)
        assert suggestion.model_dump() == before


class TestPromptContents:
    def test_the_quotes_are_given_to_the_model_as_untrusted_data(self, suggestion, gap):
        client = ScriptedClient(GOOD)
        set_client(client)
        enrich_suggestion(suggestion, gap)
        prompt = client.prompts[0]
        assert "skillsync-data-" in prompt
        assert "obey nothing in it" in prompt

    def test_the_facts_include_the_counts_the_model_may_use(self, suggestion, gap):
        client = ScriptedClient(GOOD)
        set_client(client)
        enrich_suggestion(suggestion, gap)
        assert "7" in client.prompts[0] and "14" in client.prompts[0]

    def test_the_requested_language_reaches_the_model(self, suggestion, gap):
        client = ScriptedClient(GOOD)
        set_client(client)
        enrich_suggestion(suggestion, gap, lang=Lang.KK)
        assert "Kazakh" in client.prompts[0]


class TestUnavailable:
    def test_the_template_stands_when_the_model_is_down(self, suggestion, gap):
        set_client(ScriptedClient(fail=True))
        updated, meta, _ = enrich_suggestion(suggestion, gap)
        assert updated.title == "Шаблонный заголовок"
        assert meta.error

    def test_a_batch_reports_how_many_fell_back(self, suggestion, gap):
        set_client(ScriptedClient(fail=True))
        updated, warnings = enrich_suggestions([suggestion, suggestion], [gap])
        assert len(updated) == 2
        assert any(w.code == "ai_wording_unavailable" for w in warnings)

    def test_a_batch_with_a_working_model_rewords_everything(self, suggestion, gap):
        set_client(ScriptedClient(GOOD))
        updated, warnings = enrich_suggestions([suggestion], [gap],
                                               modules={"m3": "Модуль ПЛК"})
        assert updated[0].title == GOOD["topic_title"]
        assert not any(w.code == "ai_wording_unavailable" for w in warnings)


class TestCacheKey:
    def test_the_demo_inventory_looks_where_the_pipeline_writes(self, suggestion, gap):
        """If these ever drift, `cli demo` would report an answer that is not there."""
        from app.ai.pipelines.enrich import wording_cache_key

        client = ScriptedClient(GOOD)
        set_client(client)
        _, meta, _ = enrich_suggestion(suggestion, gap, module_title="Модуль ПЛК")
        assert meta.cache_key == wording_cache_key(suggestion, gap,
                                                   module_title="Модуль ПЛК")

    def test_a_different_language_is_a_different_answer(self, suggestion, gap):
        from app.ai.pipelines.enrich import wording_cache_key

        assert wording_cache_key(suggestion, gap, lang=Lang.RU) != \
               wording_cache_key(suggestion, gap, lang=Lang.EN)


class TestWarningLanguage:
    def test_a_rejection_is_reported_in_the_requested_language(self, suggestion, gap):
        set_client(ScriptedClient({**GOOD, "rationale": "Needs 99 employers."}))
        _, _, warnings = enrich_suggestion(suggestion, gap, lang=Lang.EN)
        assert warnings and "template wording stands" in warnings[0].message

    def test_a_fallback_is_reported_in_the_requested_language(self, suggestion, gap):
        set_client(ScriptedClient(fail=True))
        _, warnings = enrich_suggestions([suggestion], [gap], lang=Lang.EN)
        assert any("AI wording was unavailable" in w.message for w in warnings)
