"""Phase 6 tests: the five advanced Studio outputs.

Like phase 5, generation is extractive, so every sentence inside a
generated output must occur word-for-word in a selected source — the
tests check that for every kind. The video review is slides +
narration text only: no real video is rendered and no video file is
created, so the tests assert ``video_rendered`` is False.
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

HEADING_TEXT = (
    "# فتوسنتز چیست\n"
    "فتوسنتز فرآیندی است که گیاهان با آن نور خورشید را به انرژی تبدیل می‌کنند. "
    "در فتوسنتز، گیاه دی‌اکسید کربن و آب را به گلوکز و اکسیژن تبدیل می‌کند.\n"
    "# نقش کلروفیل\n"
    "کلروفیل رنگدانه‌ای است که نور خورشید را جذب می‌کند. "
    "فتوسنتز در برگ گیاه و در اندامکی به نام کلروپلاست انجام می‌شود. "
    "در سال ۱۷۷۹، جان اینگنهوس نشان داد که نور خورشید برای تولید اکسیژن در گیاهان لازم است."
)

SHORT_TEXT = "فقط یک جمله کوتاه."

ALL_KINDS = (
    "data_table",
    "slide_deck",
    "report",
    "infographic",
    "video_review",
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


def _notebook_with_source(client, text=SOURCE_TEXT):
    notebook_id = _make_notebook(client)
    _add_text_source(client, notebook_id, text=text)
    return notebook_id


def _generate(client, notebook_id, kind, instruction=None):
    body = {"kind": kind}
    if instruction is not None:
        body["custom_instruction"] = instruction
    res = client.post(f"/api/notebooks/{notebook_id}/studio", json=body)
    assert res.status_code == 201, res.text
    return res.json()


def _in_source(text, sentence):
    return sentence in text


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
    if kind == "data_table":
        assert content["headers"] == ["موضوع", "نکته", "منبع"]
        assert len(content["rows"]) >= 3
        for topic, sentence, source_title in content["rows"]:
            assert topic
            assert _in_source(SOURCE_TEXT, sentence)
            assert source_title == "منبع آزمایشی"
        assert "موضوع" in content["csv"]
        assert content["csv"].count("\n") >= len(content["rows"]) + 1
        assert content["markdown"].startswith("| موضوع | نکته | منبع |")
        assert content["markdown"].count("\n") == len(content["rows"]) + 1
    elif kind == "slide_deck":
        assert len(content["slides"]) >= 2
        for slide in content["slides"]:
            assert slide["title"]
            assert slide["bullets"]
            assert all(_in_source(SOURCE_TEXT, b) for b in slide["bullets"])
            assert _in_source(SOURCE_TEXT, slide["notes"]) or slide[
                "notes"
            ].startswith("در این اسلاید")
    elif kind == "report":
        assert content["style"] == "research"
        assert content["title"]
        assert content["sections"]
        assert content["sources"] == ["منبع آزمایشی"]
        assert any(
            _in_source(SOURCE_TEXT, sentence)
            for sentence in content["introduction"].split(". ")
            if sentence
        )
        for section in content["sections"]:
            assert section["heading"]
            assert section["paragraphs"]
            assert all(
                _in_source(SOURCE_TEXT, p) for p in section["paragraphs"]
            )
        assert _in_source(SOURCE_TEXT, content["conclusion"])
    elif kind == "infographic":
        assert content["title"]
        stats = {item["label"]: item["value"] for item in content["stats"]}
        assert stats["تعداد منابع"] == 1
        assert stats["تعداد جمله‌ها"] == 6
        assert stats["تعداد واژه‌ها"] > 20
        assert stats["سال‌های یادشده"] == "1779"
        assert content["items"]
        for item in content["items"]:
            assert item["label"]
            assert _in_source(SOURCE_TEXT, item["text"])
        assert "هیچ عددی ساخته نشده" in content["note"]
    elif kind == "video_review":
        assert content["video_rendered"] is False
        assert "رندر واقعی" in content["note"]
        assert len(content["slides"]) >= 2
        for slide in content["slides"]:
            assert slide["title"]
            assert _in_source(SOURCE_TEXT, slide["text"])
            assert slide["narration"].endswith(slide["text"])
            assert "می‌خوانیم" in slide["narration"]


def test_slide_deck_uses_source_headings_as_titles(client):
    notebook_id = _notebook_with_source(client, text=HEADING_TEXT)
    out = _generate(client, notebook_id, "slide_deck")
    titles = [slide["title"] for slide in out["content"]["slides"]]
    assert "فتوسنتز چیست" in titles
    assert "نقش کلروفیل" in titles


def test_report_blog_style_with_instruction(client):
    notebook_id = _notebook_with_source(client)
    out = _generate(client, notebook_id, "report", instruction="به سبک وبلاگ")
    assert out["content"]["style"] == "blog"
    assert out["content"]["title"].startswith("مقاله")


# ---------------------------------------------------------------------------
# custom instruction: stored and applied


def test_custom_instruction_changes_slide_count(client):
    notebook_id = _notebook_with_source(client)
    brief = _generate(client, notebook_id, "slide_deck", instruction="خلاصه و مختصر")
    assert brief["custom_instruction"] == "خلاصه و مختصر"
    assert len(brief["content"]["slides"]) <= 3
    detailed = _generate(client, notebook_id, "slide_deck", instruction="مفصل و کامل")
    assert len(detailed["content"]["slides"]) > len(brief["content"]["slides"])


def test_custom_instruction_focuses_data_table_on_named_topic(client):
    notebook_id = _notebook_with_source(client)
    out = _generate(client, notebook_id, "data_table", instruction="درباره کلروفیل")
    assert any("کلروفیل" in row[1] for row in out["content"]["rows"])


# ---------------------------------------------------------------------------
# feedback works on the new kinds too


def test_feedback_on_advanced_output_persists(client):
    notebook_id = _notebook_with_source(client)
    out = _generate(client, notebook_id, "infographic")
    res = client.post(
        f"/api/notebooks/{notebook_id}/studio/{out['id']}/feedback",
        json={"feedback": "up"},
    )
    assert res.status_code == 200
    assert res.json()["feedback"] == "up"
    res = client.get(f"/api/notebooks/{notebook_id}/studio/{out['id']}")
    assert res.json()["feedback"] == "up"


# ---------------------------------------------------------------------------
# honest errors


def test_generate_new_kinds_on_empty_notebook(client):
    notebook_id = _make_notebook(client)
    for kind in ALL_KINDS:
        res = client.post(
            f"/api/notebooks/{notebook_id}/studio", json={"kind": kind}
        )
        assert res.status_code == 422
        assert "منبع" in res.json()["detail"]


def test_generate_new_kinds_with_too_little_content(client):
    notebook_id = _make_notebook(client)
    _add_text_source(client, notebook_id, text=SHORT_TEXT)
    for kind in ALL_KINDS:
        res = client.post(
            f"/api/notebooks/{notebook_id}/studio", json={"kind": kind}
        )
        assert res.status_code == 422
        assert "کم است" in res.json()["detail"]


def test_generate_new_kinds_with_no_selected_sources(client):
    notebook_id = _notebook_with_source(client)
    res = client.post(
        f"/api/notebooks/{notebook_id}/sources/select-all",
        json={"selected": False},
    )
    assert res.status_code == 200
    res = client.post(
        f"/api/notebooks/{notebook_id}/studio", json={"kind": "video_review"}
    )
    assert res.status_code == 422
    assert "انتخاب" in res.json()["detail"]
