from collections.abc import Callable, Iterable
from dataclasses import dataclass
from typing import Annotated
import uuid

from fastapi import Depends, Header, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
import jwt
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import decode_access_token
from app.db.session import get_db
from app.models.organisation import Organisation
from app.models.user import ORG_WIDE_ROLES, User, UserRole

bearer_scheme = HTTPBearer(auto_error=False)


@dataclass(frozen=True, slots=True)
class TenantContext:
    """Verified multi-tenant request context with role and site scope."""

    organisation_id: uuid.UUID
    user_id: uuid.UUID | None
    role: UserRole
    site_id: uuid.UUID | None = None
    is_dev_header_auth: bool = False

    @property
    def is_site_restricted(self) -> bool:
        """True when the user is scoped to a single assigned site."""
        return self.role not in ORG_WIDE_ROLES and self.site_id is not None

    @property
    def effective_site_id(self) -> uuid.UUID | None:
        """The site_id enforced for all reads/writes, or None for org-wide access."""
        return self.site_id if self.is_site_restricted else None

    def ensure_site_access(self, site_id: uuid.UUID | None) -> None:
        """Raise 403 if a site-restricted user targets another site or org-wide record."""
        if not self.is_site_restricted:
            return
        if site_id != self.site_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied: record is outside your assigned site.",
            )

    def resolve_write_site_id(self, requested_site_id: uuid.UUID | None) -> uuid.UUID | None:
        """Default site_id to the user's assigned site when site-restricted, or reject foreign sites."""
        if not self.is_site_restricted:
            return requested_site_id
        if requested_site_id is None:
            return self.site_id
        if requested_site_id != self.site_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied: you can only operate within your assigned site.",
            )
        return requested_site_id

    def resolve_filter_site_id(self, requested_site_id: uuid.UUID | None) -> uuid.UUID | None:
        """Enforce site filter for site-restricted users."""
        if not self.is_site_restricted:
            return requested_site_id
        if requested_site_id is not None and requested_site_id != self.site_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied: requested site is outside your assigned site.",
            )
        return self.site_id


def _load_active_organisation(db: Session, organisation_id: uuid.UUID) -> Organisation:
    organisation = db.scalar(
        select(Organisation).where(Organisation.id == organisation_id)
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
    return organisation


def get_tenant_context(
    db: Annotated[Session, Depends(get_db)],
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)] = None,
    x_organisation_id: Annotated[
        uuid.UUID | None,
        Header(
            alias="X-Organisation-Id",
            description=(
                "DEVELOPMENT ONLY (requires ALLOW_DEV_HEADERS=true when unauthenticated), "
                "or verified teamsource_admin active organisation switch header."
            ),
        ),
    ] = None,
    x_user_id: Annotated[
        uuid.UUID | None,
        Header(
            alias="X-User-Id",
            description=(
                "DEVELOPMENT ONLY (requires ALLOW_DEV_HEADERS=true when unauthenticated): "
                "Optional reporting user identifier belonging to the active organisation."
            ),
        ),
    ] = None,
) -> TenantContext:
    """Resolve authenticated JWT user context with organisation, role and site scope.

    DEVELOPMENT ONLY fallback: X-Organisation-Id / X-User-Id headers are accepted ONLY
    when ALLOW_DEV_HEADERS=true (never allowed in production). All real traffic must
    authenticate with a Bearer JWT token.
    """
    if credentials is not None:
        try:
            payload = decode_access_token(credentials.credentials)
            user_id = uuid.UUID(str(payload["sub"]))
        except (jwt.PyJWTError, KeyError, ValueError) as exc:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid or expired authentication token",
                headers={"WWW-Authenticate": "Bearer"},
            ) from exc

        user = db.scalar(select(User).where(User.id == user_id))
        if user is None or not user.is_active:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="User account not found or inactive",
                headers={"WWW-Authenticate": "Bearer"},
            )

        role = UserRole(user.role)
        target_org_id = user.organisation_id
        # Platform admins may explicitly switch tenant context via X-Organisation-Id
        if role == UserRole.TEAMSOURCE_ADMIN and x_organisation_id is not None:
            target_org_id = x_organisation_id
        elif (
            x_organisation_id is not None
            and x_organisation_id != user.organisation_id
        ):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied: cannot access another organisation.",
            )

        organisation = _load_active_organisation(db, target_org_id)
        effective_site = None if target_org_id != user.organisation_id else user.site_id

        return TenantContext(
            organisation_id=organisation.id,
            user_id=user.id,
            role=role,
            site_id=effective_site,
            is_dev_header_auth=False,
        )

    # DEVELOPMENT ONLY opt-in header path
    settings = get_settings()
    if settings.allow_dev_headers and x_organisation_id is not None:
        organisation = _load_active_organisation(db, x_organisation_id)
        role = UserRole.ORG_ADMIN
        site_id: uuid.UUID | None = None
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
            role = UserRole(user.role)
            site_id = user.site_id

        return TenantContext(
            organisation_id=organisation.id,
            user_id=x_user_id,
            role=role,
            site_id=site_id,
            is_dev_header_auth=True,
        )

    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Authentication required",
        headers={"WWW-Authenticate": "Bearer"},
    )


def require_roles(allowed_roles: Iterable[UserRole]) -> Callable[..., TenantContext]:
    """FastAPI dependency factory enforcing role-based access control."""
    allowed = frozenset(allowed_roles)

    def _checker(
        context: Annotated[TenantContext, Depends(get_tenant_context)],
    ) -> TenantContext:
        if context.role not in allowed:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have permission to perform this action.",
            )
        return context

    return _checker


def get_current_user(
    db: Annotated[Session, Depends(get_db)],
    context: Annotated[TenantContext, Depends(get_tenant_context)],
) -> User:
    """Return the authenticated User ORM entity (rejects anonymous dev-header calls)."""
    if context.user_id is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User authentication required",
            headers={"WWW-Authenticate": "Bearer"},
        )
    user = db.scalar(select(User).where(User.id == context.user_id))
    if user is None or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User account not found or inactive",
        )
    return user
