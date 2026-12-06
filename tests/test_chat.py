"""Chat tests (phase 3): grounded answers, honest refusals, history,
customisation and save-as-note. All against the temporary test DB."""

SOURCE_A = (
    "پایتون یک زبان برنامه‌نویسی محبوب است. "
    "پایتون برای تحلیل داده استفاده می‌شود. "
    "کتابخانه‌های پایتون کار را ساده می‌کنند."
)
SOURCE_B = (
    "فست‌ای‌پی‌آی یک فریم‌ورک وب برای پایتون است. "
    "فست‌ای‌پی‌آی سرعت بالایی دارد."
)
QUESTION = "پایتون برای چه کاری استفاده می‌شود؟"
OFF_TOPIC = "پایتخت فرانسه کجاست؟"


def make_notebook(client, title="دفترچه آزمون چت"):
    res = client.post("/api/notebooks", json={"title": title})
    assert res.status_code == 201, res.text
    return res.json()["id"]


def add_text_source(client, notebook_id, title, text):
    res = client.post(
        f"/api/notebooks/{notebook_id}/sources/text",
        json={"title": title, "text": text},
    )
    assert res.status_code == 201, res.text
    return res.json()


def ask(client, notebook_id, question):
    return client.post(
        f"/api/notebooks/{notebook_id}/chat", json={"question": question}
    )


def test_ask_returns_verified_citations(client):
    notebook_id = make_notebook(client)
    source_a = add_text_source(client, notebook_id, "منبع پایتون", SOURCE_A)
    source_b = add_text_source(client, notebook_id, "منبع فست‌ای‌پی‌آی", SOURCE_B)

    res = ask(client, notebook_id, QUESTION)
    assert res.status_code == 200, res.text
    data = res.json()
    assert data["found"] is True
    assert data["reason"] is None
    assert data["citations"], "a grounded answer must carry citations"
    assert data["message_id"]
    assert data["suggested_questions"], "follow-up questions must be offered"

    contents = {
        source_a["id"]: source_a["content_text"],
        source_b["id"]: source_b["content_text"],
    }
    for citation in data["citations"]:
        # Every citation must occur word-for-word in its own source.
        assert citation["quote"] in contents[citation["source_id"]]
        assert citation["quote"] in data["answer"]
        assert citation["source_title"]
        assert citation["sentence_index"] >= 0
    # Citations are numbered 1..n in the answer.
    assert "[1]" in data["answer"]


def test_ask_outside_sources_says_not_in_sources(client):
    notebook_id = make_notebook(client)
    add_text_source(client, notebook_id, "منبع پایتون", SOURCE_A)

    res = ask(client, notebook_id, OFF_TOPIC)
    assert res.status_code == 200, res.text
    data = res.json()
    assert data["found"] is False
    assert data["reason"] == "not_in_sources"
    assert data["citations"] == []
    assert "در منابع نیست" in data["answer"]


def test_ask_empty_notebook_gives_persian_error(client):
    notebook_id = make_notebook(client)
    res = ask(client, notebook_id, QUESTION)
    assert res.status_code == 200, res.text
    data = res.json()
    assert data["found"] is False
    assert data["reason"] == "empty_notebook"
    assert "منبعی ندارد" in data["answer"]


def test_ask_no_selected_sources(client):
    notebook_id = make_notebook(client)
    source = add_text_source(client, notebook_id, "منبع پایتون", SOURCE_A)
    res = client.patch(
        f"/api/notebooks/{notebook_id}/sources/{source['id']}",
        json={"selected": False},
    )
    assert res.status_code == 200, res.text

    res = ask(client, notebook_id, QUESTION)
    data = res.json()
    assert data["found"] is False
    assert data["reason"] == "no_selected_sources"
    assert "انتخاب نشده" in data["answer"]


def test_history_saved_and_cleared(client):
    notebook_id = make_notebook(client)
    add_text_source(client, notebook_id, "منبع پایتون", SOURCE_A)
    ask(client, notebook_id, QUESTION)
    ask(client, notebook_id, OFF_TOPIC)

    res = client.get(f"/api/notebooks/{notebook_id}/chat")
    assert res.status_code == 200, res.text
    history = res.json()
    assert [m["role"] for m in history] == [
        "user", "assistant", "user", "assistant",
    ]
    assert history[0]["content"] == QUESTION
    assert history[1]["citations"], "assistant turn stores its citations"
    assert history[3]["content"].startswith("در منابع نیست")

    res = client.delete(f"/api/notebooks/{notebook_id}/chat")
    assert res.status_code == 204, res.text
    res = client.get(f"/api/notebooks/{notebook_id}/chat")
    assert res.json() == []


def test_customization_saved_and_applied(client):
    notebook_id = make_notebook(client)
    add_text_source(client, notebook_id, "منبع پایتون", SOURCE_A)
    add_text_source(client, notebook_id, "منبع فست‌ای‌پی‌آی", SOURCE_B)

    res = client.put(
        f"/api/notebooks/{notebook_id}/chat/customization",
        json={"custom_instruction": "به زبان ساده و خلاصه جواب بده"},
    )
    assert res.status_code == 200, res.text
    assert res.json()["custom_instruction"] == "به زبان ساده و خلاصه جواب بده"

    res = client.get(f"/api/notebooks/{notebook_id}/chat/customization")
    assert res.json()["custom_instruction"] == "به زبان ساده و خلاصه جواب بده"

    res = ask(client, notebook_id, QUESTION)
    data = res.json()
    assert data["custom_instruction_applied"] is True
    assert len(data["citations"]) <= 2, "a short instruction caps the citations"
    assert data["answer"].startswith("به زبان ساده")

    res = client.put(
        f"/api/notebooks/{notebook_id}/chat/customization",
        json={"custom_instruction": None},
    )
    assert res.status_code == 200, res.text
    res = client.get(f"/api/notebooks/{notebook_id}/chat/customization")
    assert res.json()["custom_instruction"] is None


def test_save_answer_as_note(client):
    notebook_id = make_notebook(client)
    add_text_source(client, notebook_id, "منبع پایتون", SOURCE_A)
    answer = ask(client, notebook_id, QUESTION).json()
    history = client.get(f"/api/notebooks/{notebook_id}/chat").json()
    user_message_id = history[0]["id"]

    res = client.post(
        f"/api/notebooks/{notebook_id}/chat/{answer['message_id']}/save-note"
    )
    assert res.status_code == 201, res.text
    note = res.json()
    assert note["created_from"] == "chat"
    assert note["title"].startswith("پاسخ چت")
    assert answer["answer"] in note["content"]
    assert "استنادها" in note["content"]

    # Only an assistant answer can become a note.
    res = client.post(
        f"/api/notebooks/{notebook_id}/chat/{user_message_id}/save-note"
    )
    assert res.status_code == 422, res.text

    res = client.post(f"/api/notebooks/{notebook_id}/chat/999999/save-note")
    assert res.status_code == 404, res.text


def test_ask_validation_and_missing_notebook(client):
    notebook_id = make_notebook(client)
    assert ask(client, notebook_id, "   ").status_code == 422
    assert ask(client, notebook_id, "x" * 2001).status_code == 422
    assert ask(client, 999999, QUESTION).status_code == 404
    assert client.get("/api/notebooks/999999/chat").status_code == 404
    assert client.delete("/api/notebooks/999999/chat").status_code == 404


def test_suggested_questions_come_from_sources(client):
    notebook_id = make_notebook(client)
    add_text_source(client, notebook_id, "منبع پایتون", SOURCE_A)
    data = ask(client, notebook_id, QUESTION).json()
    assert 1 <= len(data["suggested_questions"]) <= 3
    for question in data["suggested_questions"]:
        assert question.endswith("؟")
        # The keyword inside the question must come from the source text.
        assert any(word in SOURCE_A for word in question.replace("«", " ").replace("»", " ").split())
