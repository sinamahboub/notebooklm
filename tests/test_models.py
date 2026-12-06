"""Model tests: all five tables, relationships, cascade delete."""

from app.models import ChatMessage, Note, Notebook, Share, Source


def test_all_models_link_to_notebook_and_cascade_on_delete(db_session):
    notebook = Notebook(title="مدل‌ها")
    db_session.add(notebook)
    db_session.commit()

    db_session.add_all(
        [
            Source(
                notebook_id=notebook.id,
                kind="text",
                title="متن نمونه",
                content_text="متن منبع",
            ),
            Note(notebook_id=notebook.id, title="یادداشت", content="متن یادداشت"),
            ChatMessage(
                notebook_id=notebook.id,
                role="assistant",
                content="پاسخ",
                citations=[{"source_id": 1, "quote": "متن منبع"}],
            ),
            Share(notebook_id=notebook.id, role="viewer"),
        ]
    )
    db_session.commit()

    loaded = db_session.get(Notebook, notebook.id)
    assert len(loaded.sources) == 1
    assert len(loaded.notes) == 1
    assert len(loaded.chat_messages) == 1
    assert len(loaded.shares) == 1
    assert loaded.sources[0].selected is True
    assert loaded.chat_messages[0].citations[0]["quote"] == "متن منبع"

    db_session.delete(loaded)
    db_session.commit()
    assert db_session.query(Source).count() == 0
    assert db_session.query(Note).count() == 0
    assert db_session.query(ChatMessage).count() == 0
    assert db_session.query(Share).count() == 0


def test_source_kind_must_be_a_known_value(db_session):
    # The model stores kind as plain text; the allowed set lives in the
    # model module so services validate against one source of truth.
    from app.models.source import SOURCE_KINDS

    assert set(SOURCE_KINDS) == {"text", "file", "web", "youtube", "image", "audio"}
