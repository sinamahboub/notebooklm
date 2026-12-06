"""Chat API — ask, history, save-as-note, notebook personalisation (phase 3).

Answers come only from the notebook's selected sources; a question the
sources do not answer gets the honest Persian "not in the sources"
reply instead of an invented answer. Errors return a status code and a
short Persian message, never a traceback. Validation is a 422 from
Pydantic; a missing notebook or message is a 404.
"""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.deps import require_editor_role
from app.core.database import get_db
from app.models import Source
from app.schemas.chat import (
    ChatAnswerOut,
    ChatAskRequest,
    ChatMessageOut,
    CustomInstructionOut,
    CustomInstructionRequest,
    NoteOut,
    StoredCitationOut,
)
from app.services.chat_service import ChatMessageNotFoundError, ChatService
from app.services.notebook_service import NotebookNotFoundError

router = APIRouter(prefix="/api/notebooks/{notebook_id}/chat", tags=["chat"])


def _service(db: Session = Depends(get_db)) -> ChatService:
    return ChatService(db)


@router.post(
    "",
    response_model=ChatAnswerOut,
    dependencies=[Depends(require_editor_role)],
)
def ask_question(
    notebook_id: int,
    data: ChatAskRequest,
    service: ChatService = Depends(_service),
):
    try:
        return service.ask(notebook_id, data.question)
    except NotebookNotFoundError:
        raise HTTPException(status_code=404, detail="دفترچه پیدا نشد")


@router.get("", response_model=list[ChatMessageOut])
def get_history(
    notebook_id: int,
    service: ChatService = Depends(_service),
    db: Session = Depends(get_db),
):
    try:
        messages = service.history(notebook_id)
    except NotebookNotFoundError:
        raise HTTPException(status_code=404, detail="دفترچه پیدا نشد")
    out: list[ChatMessageOut] = []
    for message in messages:
        citations = None
        if message.citations:
            citations = []
            for stored in message.citations:
                title = None
                source = db.get(Source, stored.get("source_id"))
                if source is not None:
                    title = source.title
                citations.append(
                    StoredCitationOut(
                        source_id=stored.get("source_id"),
                        quote=stored.get("quote", ""),
                        source_title=title,
                    )
                )
        out.append(
            ChatMessageOut(
                id=message.id,
                role=message.role,
                content=message.content,
                citations=citations,
                created_at=message.created_at,
            )
        )
    return out


@router.delete(
    "",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_editor_role)],
)
def clear_history(notebook_id: int, service: ChatService = Depends(_service)):
    try:
        service.clear_history(notebook_id)
    except NotebookNotFoundError:
        raise HTTPException(status_code=404, detail="دفترچه پیدا نشد")
    return None


@router.post(
    "/{message_id}/save-note",
    response_model=NoteOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_editor_role)],
)
def save_answer_as_note(
    notebook_id: int,
    message_id: int,
    service: ChatService = Depends(_service),
):
    try:
        return service.save_answer_as_note(notebook_id, message_id)
    except NotebookNotFoundError:
        raise HTTPException(status_code=404, detail="دفترچه پیدا نشد")
    except ChatMessageNotFoundError:
        raise HTTPException(status_code=404, detail="پیام پیدا نشد")
    except ValueError:
        raise HTTPException(
            status_code=422,
            detail="فقط پاسخ دستیار را می‌توان به‌عنوان یادداشت ذخیره کرد",
        )


@router.get("/customization", response_model=CustomInstructionOut)
def get_customization(
    notebook_id: int,
    service: ChatService = Depends(_service),
):
    try:
        notebook = service._notebook(notebook_id)
    except NotebookNotFoundError:
        raise HTTPException(status_code=404, detail="دفترچه پیدا نشد")
    return CustomInstructionOut(
        notebook_id=notebook.id, custom_instruction=notebook.custom_instruction
    )


@router.put(
    "/customization",
    response_model=CustomInstructionOut,
    dependencies=[Depends(require_editor_role)],
)
def set_customization(
    notebook_id: int,
    data: CustomInstructionRequest,
    service: ChatService = Depends(_service),
):
    try:
        notebook = service.set_custom_instruction(
            notebook_id, data.custom_instruction
        )
    except NotebookNotFoundError:
        raise HTTPException(status_code=404, detail="دفترچه پیدا نشد")
    return CustomInstructionOut(
        notebook_id=notebook.id, custom_instruction=notebook.custom_instruction
    )
