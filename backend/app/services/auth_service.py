from datetime import datetime, timezone
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import create_access_token, hash_password, verify_password
from app.models.organisation import Organisation
from app.models.site import Site
from app.models.user import User, UserRole
from app.schemas.auth import (
    OrganisationUpdate,
    RegisterRequest,
    SiteCreate,
    SiteUpdate,
    UserCreate,
    UserUpdate,
)
from app.services.common import (
    ConflictError,
    ForbiddenOperationError,
    NotFoundError,
    commit_with_rollback,
    validate_site_in_org,
)


def register_organisation(
    db: Session, payload: RegisterRequest
) -> tuple[str, User, Organisation]:
    normalized_email = str(payload.email).lower().strip()
    existing_user = db.scalar(select(User).where(User.email == normalized_email))
    if existing_user is not None:
        raise ConflictError("An account with this email already exists.")

    existing_org = db.scalar(
        select(Organisation).where(Organisation.name == payload.organisation_name)
    )
    if existing_org is not None:
        raise ConflictError("An organisation with this name already exists.")

    org = Organisation(name=payload.organisation_name, is_active=True)
    db.add(org)
    db.flush()

    user = User(
        organisation_id=org.id,
        email=normalized_email,
        full_name=payload.full_name,
        password_hash=hash_password(payload.password),
        role=UserRole.ORG_ADMIN.value,
        is_active=True,
        last_login_at=datetime.now(timezone.utc),
    )
    db.add(user)
    commit_with_rollback(db)
    db.refresh(org)
    db.refresh(user)

    token = create_access_token(
        subject=user.id,
        organisation_id=org.id,
        role=user.role,
    )
    return token, user, org


def authenticate_user(
    db: Session, *, email: str, password: str
) -> tuple[str, User, Organisation]:
    normalized_email = email.lower().strip()
    user = db.scalar(select(User).where(User.email == normalized_email))
    if user is None or not verify_password(password, user.password_hash):
        raise ForbiddenOperationError("Invalid email or password.")
    if not user.is_active:
        raise ForbiddenOperationError("User account is inactive.")

    org = db.scalar(select(Organisation).where(Organisation.id == user.organisation_id))
    if org is None or not org.is_active:
        raise ForbiddenOperationError("Organisation is inactive.")

    user.last_login_at = datetime.now(timezone.utc)
    commit_with_rollback(db)
    db.refresh(user)

    token = create_access_token(
        subject=user.id,
        organisation_id=org.id,
        role=user.role,
    )
    return token, user, org


def change_password(
    db: Session, *, user: User, current_password: str, new_password: str
) -> None:
    if not verify_password(current_password, user.password_hash):
        raise ForbiddenOperationError("Current password is incorrect.")
    user.password_hash = hash_password(new_password)
    commit_with_rollback(db)


def list_organisations(
    db: Session, *, role: UserRole, organisation_id: uuid.UUID
) -> list[Organisation]:
    if role == UserRole.TEAMSOURCE_ADMIN:
        return list(db.scalars(select(Organisation).order_by(Organisation.name)).all())
    org = db.scalar(select(Organisation).where(Organisation.id == organisation_id))
    return [org] if org is not None else []


def get_organisation(db: Session, *, organisation_id: uuid.UUID) -> Organisation:
    org = db.scalar(select(Organisation).where(Organisation.id == organisation_id))
    if org is None:
        raise NotFoundError("Organisation not found")
    return org


def update_organisation(
    db: Session, *, organisation_id: uuid.UUID, payload: OrganisationUpdate
) -> Organisation:
    org = get_organisation(db, organisation_id=organisation_id)
    updates = payload.model_dump(exclude_unset=True)
    if "name" in updates and updates["name"] is not None:
        conflict = db.scalar(
            select(Organisation.id).where(
                Organisation.name == updates["name"],
                Organisation.id != organisation_id,
            )
        )
        if conflict is not None:
            raise ConflictError("An organisation with this name already exists.")
        org.name = updates["name"]
    commit_with_rollback(db)
    db.refresh(org)
    return org


def list_sites(
    db: Session,
    *,
    organisation_id: uuid.UUID,
    scoped_site_id: uuid.UUID | None = None,
) -> list[Site]:
    filters = [Site.organisation_id == organisation_id]
    if scoped_site_id is not None:
        filters.append(Site.id == scoped_site_id)
    return list(db.scalars(select(Site).where(*filters).order_by(Site.name)).all())


def create_site(
    db: Session, *, organisation_id: uuid.UUID, payload: SiteCreate
) -> Site:
    existing = db.scalar(
        select(Site.id).where(
            Site.organisation_id == organisation_id,
            Site.name == payload.name,
        )
    )
    if existing is not None:
        raise ConflictError("A site with this name already exists in this organisation.")
    site = Site(
        organisation_id=organisation_id,
        name=payload.name,
        location=payload.location,
    )
    db.add(site)
    commit_with_rollback(db)
    db.refresh(site)
    return site


def update_site(
    db: Session,
    *,
    site_id: uuid.UUID,
    organisation_id: uuid.UUID,
    payload: SiteUpdate,
) -> Site:
    site = db.scalar(
        select(Site).where(Site.id == site_id, Site.organisation_id == organisation_id)
    )
    if site is None:
        raise NotFoundError("Site not found")
    updates = payload.model_dump(exclude_unset=True)
    if "name" in updates and updates["name"] is not None:
        conflict = db.scalar(
            select(Site.id).where(
                Site.organisation_id == organisation_id,
                Site.name == updates["name"],
                Site.id != site_id,
            )
        )
        if conflict is not None:
            raise ConflictError("A site with this name already exists in this organisation.")
    for field_name, value in updates.items():
        setattr(site, field_name, value)
    commit_with_rollback(db)
    db.refresh(site)
    return site


def delete_site(
    db: Session, *, site_id: uuid.UUID, organisation_id: uuid.UUID
) -> None:
    site = db.scalar(
        select(Site).where(Site.id == site_id, Site.organisation_id == organisation_id)
    )
    if site is None:
        raise NotFoundError("Site not found")
    # Deleting would null users.site_id and silently widen their access to every site.
    if db.scalar(select(User.id).where(User.site_id == site_id).limit(1)) is not None:
        raise ConflictError("Reassign the people on this site before deleting it.")
    db.delete(site)
    commit_with_rollback(db)


def list_users(
    db: Session,
    *,
    organisation_id: uuid.UUID,
    scoped_site_id: uuid.UUID | None = None,
) -> list[User]:
    filters = [User.organisation_id == organisation_id]
    if scoped_site_id is not None:
        filters.append(User.site_id == scoped_site_id)
    return list(db.scalars(select(User).where(*filters).order_by(User.full_name)).all())


def create_user(
    db: Session,
    *,
    organisation_id: uuid.UUID,
    actor_role: UserRole,
    payload: UserCreate,
) -> User:
    if payload.role == UserRole.TEAMSOURCE_ADMIN and actor_role != UserRole.TEAMSOURCE_ADMIN:
        raise ForbiddenOperationError("Only Teamsource Administrators can assign this role.")
    normalized_email = str(payload.email).lower().strip()
    existing = db.scalar(select(User.id).where(User.email == normalized_email))
    if existing is not None:
        raise ConflictError("A user with this email already exists.")
    validate_site_in_org(db, site_id=payload.site_id, organisation_id=organisation_id)

    user = User(
        organisation_id=organisation_id,
        site_id=payload.site_id,
        email=normalized_email,
        full_name=payload.full_name,
        password_hash=hash_password(payload.password),
        role=payload.role.value,
        is_active=True,
    )
    db.add(user)
    commit_with_rollback(db)
    db.refresh(user)
    return user


def update_user(
    db: Session,
    *,
    user_id: uuid.UUID,
    organisation_id: uuid.UUID,
    actor_role: UserRole,
    payload: UserUpdate,
) -> User:
    user = db.scalar(
        select(User).where(User.id == user_id, User.organisation_id == organisation_id)
    )
    if user is None:
        raise NotFoundError("User not found")
    updates = payload.model_dump(exclude_unset=True)
    if "role" in updates and updates["role"] is not None:
        if updates["role"] == UserRole.TEAMSOURCE_ADMIN and actor_role != UserRole.TEAMSOURCE_ADMIN:
            raise ForbiddenOperationError("Only Teamsource Administrators can assign this role.")
    if "site_id" in updates:
        validate_site_in_org(db, site_id=updates["site_id"], organisation_id=organisation_id)
    for field_name, value in updates.items():
        if hasattr(value, "value"):
            value = value.value
        setattr(user, field_name, value)
    commit_with_rollback(db)
    db.refresh(user)
    return user
