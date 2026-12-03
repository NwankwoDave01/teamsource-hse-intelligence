from dataclasses import dataclass
from typing import Annotated
import uuid

from fastapi import Depends, Header, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models.organisation import Organisation
from app.models.user import User


@dataclass(frozen=True, slots=True)
class TenantContext:
    """Active organisation and optional reporting user for the current request."""

    organisation_id: uuid.UUID
    user_id: uuid.UUID | None = None


def get_tenant_context(
    db: Annotated[Session, Depends(get_db)],
    x_organisation_id: Annotated[
        uuid.UUID,
        Header(
            alias="X-Organisation-Id",
            description=(
                "Temporary development/test organisation identifier. "
                "Replace with verified authenticated-user claims before production."
            ),
        ),
    ],
    x_user_id: Annotated[
        uuid.UUID | None,
        Header(
            alias="X-User-Id",
            description=(
                "Optional temporary development/test reporting user identifier. "
                "Must belong to the active organisation."
            ),
        ),
    ] = None,
) -> TenantContext:
    """Resolve and validate the multi-tenant request context.

    NOTE: Authentication is scheduled for a subsequent task. Until JWT/session
    authentication is introduced, callers pass X-Organisation-Id (and optionally
    X-User-Id). Replacing this dependency with an authenticated-user dependency
    will automatically enforce verified identity without changing routes or services.
    """
    organisation = db.scalar(
        select(Organisation).where(Organisation.id == x_organisation_id)
    )
    if organisation is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Organisation not found",
        )
    if not organisation.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Organisation is inactive",
        )

    if x_user_id is not None:
        user = db.scalar(select(User).where(User.id == x_user_id))
        if user is None or user.organisation_id != organisation.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="User does not belong to the active organisation",
            )
        if not user.is_active:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="User account is inactive",
            )

    return TenantContext(organisation_id=organisation.id, user_id=x_user_id)
