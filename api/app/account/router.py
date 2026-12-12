"""Download everything we hold about the signed-in user, and delete the account."""

import json
from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel, ConfigDict
from sqlalchemy import Table, delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import get_current_user
from app.auth.models import Session, User
from app.auth.security import clear_auth_cookies
from app.db.base import Base
from app.db.session import get_db
from app.fit.ratelimit import limited

router = APIRouter(prefix="/account", tags=["account"])
account_limit = limited("account")

# What the user can download. Derived data (caches, search indexes) and credentials are left out.
EXPORT_TABLES = (
    "preferences",
    "resumes",
    "user_internship_actions",
    "tracker_cards",
    "tracker_status_history",
    "requirement_feedback",
)
NEVER_EXPORT_COLUMNS = {"password_hash", "csrf_token", "google_sub"}


class DeleteAccountRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    confirm: str


def _json_safe(value: Any) -> Any:
    if isinstance(value, datetime):
        return value.isoformat()
    return value


def _tables_with_user_id() -> list[Table]:
    return [table for table in Base.metadata.sorted_tables if "user_id" in table.c]


@router.get("/export")
async def export_my_data(
    response: Response,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Everything we keep about the signed-in user, as one JSON document."""
    data: dict[str, Any] = {
        "exported_at": datetime.now(UTC).isoformat(),
        "account": {
            "name": user.name,
            "email": user.email,
            "created_at": user.created_at.isoformat(),
        },
    }
    for name in EXPORT_TABLES:
        table = Base.metadata.tables[name]
        columns = [c for c in table.c if c.name not in NEVER_EXPORT_COLUMNS]
        rows = (await db.execute(select(*columns).where(table.c.user_id == user.id))).mappings()
        data[name] = [{k: _json_safe(v) for k, v in row.items()} for row in rows]
    response.headers["Content-Disposition"] = 'attachment; filename="jobcopilot-my-data.json"'
    response.headers["Cache-Control"] = "no-store"
    json.dumps(data)  # fail loudly here, not in the client, if something is not serialisable
    return data


@router.delete("", status_code=status.HTTP_204_NO_CONTENT)
async def delete_my_account(
    payload: DeleteAccountRequest,
    response: Response,
    session: Session = Depends(account_limit),
    db: AsyncSession = Depends(get_db),
) -> None:
    """Permanently delete the account and everything linked to it."""
    if payload.confirm != "DELETE":
        raise HTTPException(
            status_code=422,
            detail="Type DELETE to confirm that you want to delete your account.",
        )
    user_id = session.user_id
    for table in reversed(_tables_with_user_id()):
        await db.execute(delete(table).where(table.c.user_id == user_id))
    await db.execute(delete(User).where(User.id == user_id))
    await db.commit()
    clear_auth_cookies(response)
