import uuid

from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.models.site import Site
from app.models.user import User


class NotFoundError(Exception):
    """Raised when a requested record is missing or outside tenant/site scope."""


class ForbiddenOperationError(Exception):
    """Raised when a role/workflow rule forbids the requested action."""


class ConflictError(Exception):
    """Raised when a uniqueness or state conflict occurs."""


def commit_with_rollback(db: Session) -> None:
    try:
        db.commit()
    except SQLAlchemyError:
        db.rollback()
        raise


def validate_site_in_org(
    db: Session,
    *,
    site_id: uuid.UUID | None,
    organisation_id: uuid.UUID,
) -> None:
    if site_id is None:
        return
    exists = db.scalar(
        select(Site.id).where(
            Site.id == site_id,
            Site.organisation_id == organisation_id,
        )
    )
    if exists is None:
        raise NotFoundError("Site not found within the active organisation")


def validate_user_in_org(
    db: Session,
    *,
    user_id: uuid.UUID | None,
    organisation_id: uuid.UUID,
) -> User | None:
    if user_id is None:
        return None
    user = db.scalar(
        select(User).where(
            User.id == user_id,
            User.organisation_id == organisation_id,
            User.is_active.is_(True),
        )
    )
    if user is None:
        raise NotFoundError("User not found or inactive within the active organisation")
    return user
