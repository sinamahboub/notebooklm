"""Pydantic schemas for notebook sharing (phase 7).

A share is only a recorded role — ``viewer`` or ``editor`` — for one
notebook. There is no real multi-user access in this local app; the
role is enforced by the API (a request acting as viewer gets 403 on
every write endpoint) and by the UI (viewer mode hides the edit
controls).
"""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel


class ShareCreate(BaseModel):
    role: Literal["viewer", "editor"]


class ShareOut(BaseModel):
    id: int
    notebook_id: int
    role: str
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}
