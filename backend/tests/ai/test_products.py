# -*- coding: utf-8 -*-
"""Splitting a demanded skill into the part that lasts and the part that moves."""
import pytest

from app.ai.normalize.products import get_products, split_skill
from app.ai.schemas import SkillKind


class TestTheHeadlineCase:
    def test_siemens_tia_portal_v18_splits_into_core_and_release(self):
        s = split_skill("Siemens TIA Portal V18")
        assert s.stable_core == "plc_programming"
        assert s.changing == "TIA Portal V18"
        # The wording is the product and nothing else, so it is PRODUCT_SPECIFIC;
        # `version` records that it is pinned to a release on top of that.
        assert s.kind is SkillKind.PRODUCT_SPECIFIC
        assert s.vendor == "Siemens" and s.version == "V18"

    def test_the_stable_core_carries_its_three_languages(self):
        s = split_skill("Siemens TIA Portal V18")
        assert set(s.stable_label) == {"kk", "ru", "en"}
        assert s.stable_label["en"] == "PLC programming"


class TestWhatCountsAsChanging:
    @pytest.mark.parametrize("wording,changing", [
        ("опыт работы с WinCC 7.5", "WinCC 7.5"),
        ("CODESYS 3.5", "CODESYS 3.5"),
        ("настройка SINAMICS G120", "SINAMICS G120"),
        ("Allen-Bradley ControlLogix 1756-L83E", "ControlLogix 1756-L83E"),
    ])
    def test_a_release_or_model_is_part_of_what_moves(self, wording, changing):
        assert split_skill(wording).changing == changing

    def test_a_product_without_a_release_is_still_product_specific(self):
        s = split_skill("TIA Portal")
        assert s.kind is SkillKind.PRODUCT_SPECIFIC and s.version is None

    def test_a_public_standard_is_general_and_nothing_moves(self):
        for wording in ("Modbus RTU", "IEC 61131-3", "PROFINET", "OPC UA"):
            s = split_skill(wording)
            assert s.kind is SkillKind.GENERAL, wording
            assert s.changing == "", wording

    def test_a_plain_skill_is_general(self):
        s = split_skill("диагностика ПЛК")
        assert s.stable_core == "plc_diagnostics"
        assert s.kind is SkillKind.GENERAL and s.changing == ""

    def test_a_standard_number_is_not_read_as_a_release(self):
        assert split_skill("IEC 61131-3").version is None


class TestTheDictionary:
    def test_every_product_points_at_a_real_skill(self):
        from app.ai.normalize.skills import get_registry

        registry = get_registry()
        products = get_products()
        for item in list(products.products) + list(products.standards):
            assert item.stable_core in registry.skills, item.stable_core

    def test_the_same_wording_always_splits_the_same_way(self):
        first = split_skill("Siemens TIA Portal V18")
        second = split_skill("Siemens TIA Portal V18")
        assert first.model_dump() == second.model_dump()

    def test_a_caller_supplied_canonical_key_is_used_when_no_product_is_named(self):
        s = split_skill("общая работа с контроллерами", canonical="plc_programming")
        assert s.stable_core == "plc_programming"
