"""Phase 5 tests: the nine basic Studio outputs.

Generation is extractive, so every sentence inside a generated output
must occur word-for-word in a selected source — the tests check that
for every kind. Flashcard progress and quiz best score are stored on
the output and must survive a fresh read.
"""

import pytest

SOURCE_TEXT = (
    "فتوسنتز فرآیندی است که گیاهان با آن نور خورشید را به انرژی تبدیل می‌کنند. "
    "در فتوسنتز، گیاه دی‌اکسید کربن و آب را به گلوکز و اکسیژن تبدیل می‌کند. "
    "کلروفیل رنگدانه‌ای است که نور خورشید را جذب می‌کند. "
    "فتوسنتز در برگ گیاه و در اندامکی به نام کلروپلاست انجام می‌شود. "
    "در سال ۱۷۷۹، جان اینگنهوس نشان داد که نور خورشید برای تولید اکسیژن در گیاهان لازم است. "
    "گلوکز تولیدشده در فتوسنتز منبع انرژی گیاه است و در رشد آن مصرف می‌شود."
)

SHORT_TEXT = "فقط یک جمله کوتاه."

ALL_KINDS = (
    "summary",
    "study_guide",
    "flashcards",
    "quiz",
    "audio_review",
    "mind_map",
    "timeline",
    "faq",
    "briefing_doc",
)


def _make_notebook(client):
    res = client.post("/api/notebooks", json={"title": "دفتر آزمایشی"})
    assert res.status_code == 201, res.text
    return res.json()["id"]


def _add_text_source(client, notebook_id, text=SOURCE_TEXT, title="منبع آزمایشی"):
    res = client.post(
        f"/api/notebooks/{notebook_id}/sources/text",
        json={"title": title, "text": text},
    )
    assert res.status_code == 201, res.text
    return res.json()["id"]


def _notebook_with_source(client):
    notebook_id = _make_notebook(client)
    _add_text_source(client, notebook_id)
    return notebook_id


def _generate(client, notebook_id, kind, instruction=None):
    body = {"kind": kind}
    if instruction is not None:
        body["custom_instruction"] = instruction
    res = client.post(f"/api/notebooks/{notebook_id}/studio", json=body)
    assert res.status_code == 201, res.text
    return res.json()


def _sentences_in_source(text):
    """Every generated sentence must be a verbatim substring of the source."""
    return text in SOURCE_TEXT


# ---------------------------------------------------------------------------
# every kind generates, from known sources, with source-derived content only


@pytest.mark.parametrize("kind", ALL_KINDS)
def test_every_kind_generates_from_known_sources(client, kind):
    notebook_id = _notebook_with_source(client)
    out = _generate(client, notebook_id, kind)
    assert out["kind"] == kind
    assert out["notebook_id"] == notebook_id
    assert out["custom_instruction"] is None
    assert out["feedback"] is None
    content = out["content"]
    if kind == "summary":
        assert len(content["sentences"]) >= 2
        assert all(_sentences_in_source(s) for s in content["sentences"])
    elif kind == "study_guide":
        assert content["outline"] and content["key_points"] and content["questions"]
        assert all(_sentences_in_source(s) for s in content["key_points"])
    elif kind == "flashcards":
        assert len(content["cards"]) >= 3
        for card in content["cards"]:
            assert _sentences_in_source(card["answer"])
            assert card["known"] is False
    elif kind == "quiz":
        assert len(content["questions"]) >= 3
        for question in content["questions"]:
            assert len(question["options"]) == 4
            assert len(set(question["options"])) == 4
            assert question["options"][question["correct_index"]] in SOURCE_TEXT
            assert all(option in SOURCE_TEXT for option in question["options"])
        assert content["best_score"] is None
        assert content["attempts"] == 0
    elif kind == "audio_review":
        assert len(content["turns"]) >= 3
        assert {turn["speaker"] for turn in content["turns"]} == {"سارا", "آرش"}
        assert "فایل صوتی" in content["note"]
    elif kind == "mind_map":
        assert content["root"]
        assert content["children"]
        for child in content["children"]:
            assert child["label"]
            assert all(_sentences_in_source(note) for note in child["notes"])
    elif kind == "timeline":
        assert content["has_dates"] is True
        assert any(event["date"] == "1779" for event in content["events"])
        assert all(_sentences_in_source(event["event"]) for event in content["events"])
    elif kind == "faq":
        assert content["pairs"]
        for pair in content["pairs"]:
            assert _sentences_in_source(pair["answer"])
    elif kind == "briefing_doc":
        assert content["purpose"]
        assert content["key_findings"] and content["open_questions"]
        assert content["next_steps"]
        assert all(_sentences_in_source(s) for s in content["key_findings"])


def test_timeline_without_dates_lists_ordered_events_honestly(client):
    notebook_id = _make_notebook(client)
    _add_text_source(
        client,
        notebook_id,
        text=(
            "گیاهان برای رشد به نور نیاز دارند. "
            "آب از راه ریشه به برگ می‌رسد. "
            "برگ‌ها با نور خورشید غذا می‌سازند. "
            "اکسیژن از راه روزنه‌های برگ خارج می‌شود."
        ),
    )
    out = _generate(client, notebook_id, "timeline")
    assert out["content"]["has_dates"] is False
    assert out["content"]["note"]
    assert all(event["date"] is None for event in out["content"]["events"])
    assert out["content"]["events"]


# ---------------------------------------------------------------------------
# custom instruction: stored and applied


def test_custom_instruction_is_stored_and_applied(client):
    notebook_id = _notebook_with_source(client)
    brief = _generate(client, notebook_id, "summary", instruction="خلاصه و مختصر")
    assert brief["custom_instruction"] == "خلاصه و مختصر"
    assert len(brief["content"]["sentences"]) == 2
    detailed = _generate(client, notebook_id, "summary", instruction="مفصل و کامل")
    assert len(detailed["content"]["sentences"]) == 5


def test_custom_instruction_focuses_on_named_topic(client):
    notebook_id = _notebook_with_source(client)
    out = _generate(client, notebook_id, "summary", instruction="درباره کلروفیل")
    assert any("کلروفیل" in sentence for sentence in out["content"]["sentences"])


# ---------------------------------------------------------------------------
# list / get / delete


def test_list_get_and_delete_output(client):
    notebook_id = _notebook_with_source(client)
    first = _generate(client, notebook_id, "summary")
    second = _generate(client, notebook_id, "faq")
    res = client.get(f"/api/notebooks/{notebook_id}/studio")
    assert res.status_code == 200
    ids = [item["id"] for item in res.json()]
    assert ids == [second["id"], first["id"]]  # newest first

    res = client.get(f"/api/notebooks/{notebook_id}/studio/{first['id']}")
    assert res.status_code == 200
    assert res.json()["kind"] == "summary"

    res = client.delete(f"/api/notebooks/{notebook_id}/studio/{first['id']}")
    assert res.status_code == 204
    res = client.get(f"/api/notebooks/{notebook_id}/studio/{first['id']}")
    assert res.status_code == 404


def test_output_of_another_notebook_is_not_visible(client):
    first_id = _notebook_with_source(client)
    second_id = _notebook_with_source(client)
    out = _generate(client, first_id, "summary")
    res = client.get(f"/api/notebooks/{second_id}/studio/{out['id']}")
    assert res.status_code == 404


# ---------------------------------------------------------------------------
# feedback


@pytest.mark.parametrize("value", ["up", "down"])
def test_feedback_up_and_down_persist(client, value):
    notebook_id = _notebook_with_source(client)
    out = _generate(client, notebook_id, "summary")
    res = client.post(
        f"/api/notebooks/{notebook_id}/studio/{out['id']}/feedback",
        json={"feedback": value},
    )
    assert res.status_code == 200
    assert res.json()["feedback"] == value
    res = client.get(f"/api/notebooks/{notebook_id}/studio/{out['id']}")
    assert res.json()["feedback"] == value


def test_feedback_rejects_other_values(client):
    notebook_id = _notebook_with_source(client)
    out = _generate(client, notebook_id, "summary")
    res = client.post(
        f"/api/notebooks/{notebook_id}/studio/{out['id']}/feedback",
        json={"feedback": "meh"},
    )
    assert res.status_code == 422


# ---------------------------------------------------------------------------
# flashcards: known / not-yet + progress


def test_flashcard_progress_persists(client):
    notebook_id = _notebook_with_source(client)
    out = _generate(client, notebook_id, "flashcards")
    total = len(out["content"]["cards"])

    res = client.post(
        f"/api/notebooks/{notebook_id}/studio/{out['id']}/flashcards/0",
        json={"known": True},
    )
    assert res.status_code == 200
    assert res.json() == {
        "card_index": 0,
        "known": True,
        "known_count": 1,
        "total": total,
        "percent": round(100 / total),
    }
    # Marking the same card not-yet again moves the progress back.
    res = client.post(
        f"/api/notebooks/{notebook_id}/studio/{out['id']}/flashcards/0",
        json={"known": False},
    )
    assert res.json()["known_count"] == 0
    assert res.json()["percent"] == 0

    # Progress survives a fresh read of the stored output.
    res = client.get(f"/api/notebooks/{notebook_id}/studio/{out['id']}")
    assert res.json()["content"]["cards"][0]["known"] is False


def test_flashcard_progress_rejects_bad_index_and_kind(client):
    notebook_id = _notebook_with_source(client)
    out = _generate(client, notebook_id, "flashcards")
    res = client.post(
        f"/api/notebooks/{notebook_id}/studio/{out['id']}/flashcards/99",
        json={"known": True},
    )
    assert res.status_code == 404
    summary = _generate(client, notebook_id, "summary")
    res = client.post(
        f"/api/notebooks/{notebook_id}/studio/{summary['id']}/flashcards/0",
        json={"known": True},
    )
    assert res.status_code == 422


# ---------------------------------------------------------------------------
# quiz: scoring and best score


def test_quiz_scoring_and_best_score(client):
    notebook_id = _notebook_with_source(client)
    out = _generate(client, notebook_id, "quiz")
    questions = out["content"]["questions"]
    correct = [q["correct_index"] for q in questions]

    # All correct: full score, best score set.
    res = client.post(
        f"/api/notebooks/{notebook_id}/studio/{out['id']}/quiz/attempt",
        json={"answers": correct},
    )
    assert res.status_code == 200
    data = res.json()
    assert data["score"] == len(questions)
    assert data["total"] == len(questions)
    assert data["best_score"] == len(questions)
    assert data["correct_indices"] == correct
    assert data["attempts"] == 1

    # All wrong: score 0, best score unchanged.
    wrong = [(c + 1) % 4 for c in correct]
    res = client.post(
        f"/api/notebooks/{notebook_id}/studio/{out['id']}/quiz/attempt",
        json={"answers": wrong},
    )
    assert res.json()["score"] == 0
    assert res.json()["best_score"] == len(questions)
    assert res.json()["attempts"] == 2

    # Best score survives a fresh read.
    res = client.get(f"/api/notebooks/{notebook_id}/studio/{out['id']}")
    assert res.json()["content"]["best_score"] == len(questions)
    assert res.json()["content"]["attempts"] == 2


def test_quiz_attempt_rejects_wrong_answer_count(client):
    notebook_id = _notebook_with_source(client)
    out = _generate(client, notebook_id, "quiz")
    res = client.post(
        f"/api/notebooks/{notebook_id}/studio/{out['id']}/quiz/attempt",
        json={"answers": [0]},
    )
    assert res.status_code == 422
    summary = _generate(client, notebook_id, "summary")
    res = client.post(
        f"/api/notebooks/{notebook_id}/studio/{summary['id']}/quiz/attempt",
        json={"answers": [0]},
    )
    assert res.status_code == 422


# ---------------------------------------------------------------------------
# honest errors


def test_generate_on_empty_notebook(client):
    notebook_id = _make_notebook(client)
    res = client.post(
        f"/api/notebooks/{notebook_id}/studio", json={"kind": "summary"}
    )
    assert res.status_code == 422
    assert "منبع" in res.json()["detail"]


def test_generate_with_no_selected_sources(client):
    notebook_id = _notebook_with_source(client)
    res = client.post(
        f"/api/notebooks/{notebook_id}/sources/select-all",
        json={"selected": False},
    )
    assert res.status_code == 200
    res = client.post(
        f"/api/notebooks/{notebook_id}/studio", json={"kind": "summary"}
    )
    assert res.status_code == 422
    assert "انتخاب" in res.json()["detail"]


def test_generate_with_too_little_content(client):
    notebook_id = _make_notebook(client)
    _add_text_source(client, notebook_id, text=SHORT_TEXT)
    res = client.post(
        f"/api/notebooks/{notebook_id}/studio", json={"kind": "summary"}
    )
    assert res.status_code == 422
    assert "کم است" in res.json()["detail"]


def test_unknown_kind_and_missing_notebook(client):
    notebook_id = _notebook_with_source(client)
    res = client.post(
        f"/api/notebooks/{notebook_id}/studio", json={"kind": "slides"}
    )
    assert res.status_code == 422
    res = client.post("/api/notebooks/99999/studio", json={"kind": "summary"})
    assert res.status_code == 404
    res = client.get("/api/notebooks/99999/studio")
    assert res.status_code == 404


def test_missing_output_is_404(client):
    notebook_id = _notebook_with_source(client)
    res = client.get(f"/api/notebooks/{notebook_id}/studio/99999")
    assert res.status_code == 404
    res = client.delete(f"/api/notebooks/{notebook_id}/studio/99999")
    assert res.status_code == 404


# ---------------------------------------------------------------------------
# cascade: deleting the notebook deletes its studio outputs


def test_studio_outputs_deleted_with_notebook(client, db_session):
    from app.models import StudioOutput

    notebook_id = _notebook_with_source(client)
    out = _generate(client, notebook_id, "summary")
    res = client.delete(f"/api/notebooks/{notebook_id}")
    assert res.status_code == 204
    assert db_session.get(StudioOutput, out["id"]) is None
