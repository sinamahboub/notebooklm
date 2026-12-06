"""Studio API — the Studio outputs (phases 5–6).

All outputs are generated only from the notebook's selected sources;
generation is extractive, so no content is invented. Errors return a
status code and a short Persian message, never a traceback. Validation
is a 422 from Pydantic; a missing notebook or output is a 404.
"""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.deps import require_editor_role
from app.core.database import get_db
from app.schemas.studio import (
    FeedbackRequest,
    FlashcardProgressOut,
    FlashcardProgressRequest,
    QuizAttemptOut,
    QuizAttemptRequest,
    StudioGenerateRequest,
    StudioOutputOut,
)
from app.services.notebook_service import NotebookNotFoundError
from app.services.studio_service import (
    FlashcardNotFoundError,
    StudioGenerationError,
    StudioOutputNotFoundError,
    StudioService,
)

router = APIRouter(prefix="/api/notebooks/{notebook_id}/studio", tags=["studio"])


def _service(db: Session = Depends(get_db)) -> StudioService:
    return StudioService(db)


def _to_out(output) -> StudioOutputOut:
    return StudioOutputOut.model_validate(output)


@router.post(
    "",
    response_model=StudioOutputOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_editor_role)],
)
def generate_output(
    notebook_id: int,
    data: StudioGenerateRequest,
    service: StudioService = Depends(_service),
):
    try:
        output = service.generate(notebook_id, data.kind, data.custom_instruction)
    except NotebookNotFoundError:
        raise HTTPException(status_code=404, detail="دفترچه پیدا نشد")
    except StudioGenerationError as err:
        raise HTTPException(status_code=422, detail=str(err))
    except ValueError:
        raise HTTPException(status_code=422, detail="نوع خروجی ناشناخته است")
    return _to_out(output)


@router.get("", response_model=list[StudioOutputOut])
def list_outputs(
    notebook_id: int,
    service: StudioService = Depends(_service),
):
    try:
        outputs = service.list_outputs(notebook_id)
    except NotebookNotFoundError:
        raise HTTPException(status_code=404, detail="دفترچه پیدا نشد")
    return [_to_out(output) for output in outputs]


@router.get("/{output_id}", response_model=StudioOutputOut)
def get_output(
    notebook_id: int,
    output_id: int,
    service: StudioService = Depends(_service),
):
    try:
        output = service.get_output(notebook_id, output_id)
    except NotebookNotFoundError:
        raise HTTPException(status_code=404, detail="دفترچه پیدا نشد")
    except StudioOutputNotFoundError:
        raise HTTPException(status_code=404, detail="خروجی پیدا نشد")
    return _to_out(output)


@router.delete(
    "/{output_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_editor_role)],
)
def delete_output(
    notebook_id: int,
    output_id: int,
    service: StudioService = Depends(_service),
):
    try:
        service.delete_output(notebook_id, output_id)
    except NotebookNotFoundError:
        raise HTTPException(status_code=404, detail="دفترچه پیدا نشد")
    except StudioOutputNotFoundError:
        raise HTTPException(status_code=404, detail="خروجی پیدا نشد")
    return None


@router.post(
    "/{output_id}/feedback",
    response_model=StudioOutputOut,
    dependencies=[Depends(require_editor_role)],
)
def set_feedback(
    notebook_id: int,
    output_id: int,
    data: FeedbackRequest,
    service: StudioService = Depends(_service),
):
    try:
        output = service.set_feedback(notebook_id, output_id, data.feedback)
    except NotebookNotFoundError:
        raise HTTPException(status_code=404, detail="دفترچه پیدا نشد")
    except StudioOutputNotFoundError:
        raise HTTPException(status_code=404, detail="خروجی پیدا نشد")
    return _to_out(output)


@router.post(
    "/{output_id}/flashcards/{card_index}",
    response_model=FlashcardProgressOut,
    dependencies=[Depends(require_editor_role)],
)
def set_flashcard_known(
    notebook_id: int,
    output_id: int,
    card_index: int,
    data: FlashcardProgressRequest,
    service: StudioService = Depends(_service),
):
    try:
        return service.set_flashcard_known(
            notebook_id, output_id, card_index, data.known
        )
    except NotebookNotFoundError:
        raise HTTPException(status_code=404, detail="دفترچه پیدا نشد")
    except StudioOutputNotFoundError:
        raise HTTPException(status_code=404, detail="خروجی پیدا نشد")
    except FlashcardNotFoundError:
        raise HTTPException(status_code=404, detail="کارت پیدا نشد")
    except ValueError:
        raise HTTPException(
            status_code=422, detail="فقط خروجی فلش‌کارت کارت دارد"
        )


@router.post(
    "/{output_id}/quiz/attempt",
    response_model=QuizAttemptOut,
    dependencies=[Depends(require_editor_role)],
)
def quiz_attempt(
    notebook_id: int,
    output_id: int,
    data: QuizAttemptRequest,
    service: StudioService = Depends(_service),
):
    try:
        return service.quiz_attempt(notebook_id, output_id, data.answers)
    except NotebookNotFoundError:
        raise HTTPException(status_code=404, detail="دفترچه پیدا نشد")
    except StudioOutputNotFoundError:
        raise HTTPException(status_code=404, detail="خروجی پیدا نشد")
    except ValueError:
        raise HTTPException(
            status_code=422, detail="پاسخ‌ها با سؤال‌های آزمون هم‌خوانی ندارند"
        )
