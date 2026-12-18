# -*- coding: utf-8 -*-
"""«Спросить ИИ» on the review screen.

The endpoint may offer wording. It may not decide, may not save, and may not
invent a number: with no model and no recording the templated answer stands and
says so, which is the state the offline demo runs in.
"""
from __future__ import annotations


def _first_proposal(client) -> tuple[int, dict]:
    syllabus_id = client.get("/api/syllabi").json()[0]["id"]
    client.post(f"/api/syllabi/{syllabus_id}/analyze")
    changes = client.get(f"/api/syllabi/{syllabus_id}/changes").json()
    return syllabus_id, changes["items"][0]


class TestAskAI:
    def test_it_answers_with_the_explanation_behind_the_proposal(self, client):
        syllabus_id, proposal = _first_proposal(client)

        answer = client.post(
            f"/api/syllabi/{syllabus_id}/changes/{proposal['id']}/ask?lang=ru"
        )

        assert answer.status_code == 200
        body = answer.json()
        assert body["explanation"]["headline"]
        assert body["explanation"]["why"], "every sentence carries the fact under it"

    def test_offline_it_says_the_wording_is_templated(self, client):
        syllabus_id, proposal = _first_proposal(client)

        body = client.post(
            f"/api/syllabi/{syllabus_id}/changes/{proposal['id']}/ask"
        ).json()

        # No key and no recorded answer: the templates answer, and the warning
        # says why - the methodist is never shown wording nobody checked.
        assert body["explanation"]["wording_from"] == "template"
        assert body["wording"] is None
        assert any(w["code"] == "ai_wording_unavailable" for w in body["warnings"])

    def test_asking_changes_nothing(self, client):
        syllabus_id, proposal = _first_proposal(client)

        client.post(f"/api/syllabi/{syllabus_id}/changes/{proposal['id']}/ask")

        after = client.get(f"/api/syllabi/{syllabus_id}/changes").json()
        same = next(c for c in after["items"] if c["id"] == proposal["id"])
        assert same["title"] == proposal["title"]
        assert same["rationale"] == proposal["rationale"]
        assert same["status"] == proposal["status"] == "pending"
        assert same["edited"] is False

    def test_a_proposal_from_another_syllabus_is_not_found(self, client):
        syllabus_id, proposal = _first_proposal(client)

        answer = client.post(
            f"/api/syllabi/{syllabus_id + 999}/changes/{proposal['id']}/ask"
        )

        assert answer.status_code == 404
