"""Shared API dependencies (phase 7).

The app is a local single-user app, so sharing is a *recorded* role
(``viewer`` / ``editor``) plus a full-Markdown export — not real
multi-user access. A request that acts with the viewer role identifies
itself with the ``X-Share-Role: viewer`` header (the UI sends it when
the notebook is opened in viewer mode); every write endpoint refuses
such a request with 403, so a viewer can read but never edit.
"""

from fastapi import HTTPException, Request

SHARE_ROLES = ("viewer", "editor")


def require_editor_role(request: Request) -> None:
    """Refuse write access for requests acting with the viewer role."""
    role = request.headers.get("X-Share-Role", "editor")
    if role not in SHARE_ROLES:
        raise HTTPException(
            status_code=422, detail="نقش اشتراک‌گذاری معتبر نیست"
        )
    if role == "viewer":
        raise HTTPException(
            status_code=403, detail="نقش بیننده اجازه ویرایش ندارد"
        )
