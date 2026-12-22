from typing import Annotated
import uuid

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.dependencies import (
    TenantContext,
    get_current_user,
    get_tenant_context,
    require_roles,
)
from app.db.session import get_db
from app.models.organisation import Organisation
from app.models.site import Site
from app.models.user import ADMIN_ROLES, OPERATIONAL_ROLES, ORG_WIDE_ROLES, User
from app.schemas.auth import (
    AuthTokenResponse,
    ChangePasswordRequest,
    LoginRequest,
    MeResponse,
    OrganisationResponse,
    OrganisationUpdate,
    RegisterRequest,
    SiteCreate,
    SiteResponse,
    SiteUpdate,
    UserCreate,
    UserResponse,
    UserUpdate,
)
from app.services.auth_service import (
    authenticate_user,
    change_password,
    create_site,
    create_user,
    delete_site,
    get_organisation,
    list_organisations,
    list_sites,
    list_users,
    register_organisation,
    update_organisation,
    update_site,
    update_user,
)
from app.services.common import ConflictError, ForbiddenOperationError, NotFoundError

auth_router = APIRouter(prefix="/auth", tags=["Authentication"])
org_router = APIRouter(prefix="/organisations", tags=["Organisations"])
site_router = APIRouter(prefix="/sites", tags=["Sites"])
user_router = APIRouter(prefix="/users", tags=["Users"])


@auth_router.post(
    "/register",
    response_model=AuthTokenResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register a new organisation and its initial org_admin user",
)
def register_endpoint(
    payload: RegisterRequest,
    db: Annotated[Session, Depends(get_db)],
) -> AuthTokenResponse:
    try:
        token, user, org = register_organisation(db, payload)
    except ConflictError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    return AuthTokenResponse(
        access_token=token,
        user=UserResponse.model_validate(user),
        organisation=OrganisationResponse.model_validate(org),
    )


@auth_router.post(
    "/login",
    response_model=AuthTokenResponse,
    status_code=status.HTTP_200_OK,
    summary="Authenticate and obtain a JWT access token",
)
def login_endpoint(
    payload: LoginRequest,
    db: Annotated[Session, Depends(get_db)],
) -> AuthTokenResponse:
    try:
        token, user, org = authenticate_user(
            db, email=str(payload.email), password=payload.password
        )
    except ForbiddenOperationError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(exc),
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc
    return AuthTokenResponse(
        access_token=token,
        user=UserResponse.model_validate(user),
        organisation=OrganisationResponse.model_validate(org),
    )


@auth_router.get(
    "/me",
    response_model=MeResponse,
    status_code=status.HTTP_200_OK,
    summary="Get the currently authenticated user profile",
)
def me_endpoint(
    db: Annotated[Session, Depends(get_db)],
    current_user: Annotated[User, Depends(get_current_user)],
    context: Annotated[TenantContext, Depends(get_tenant_context)],
) -> MeResponse:
    org = db.scalar(select(Organisation).where(Organisation.id == context.organisation_id))
    site = (
        db.scalar(select(Site).where(Site.id == current_user.site_id))
        if current_user.site_id is not None
        else None
    )
    return MeResponse(
        user=UserResponse.model_validate(current_user),
        organisation=OrganisationResponse.model_validate(org),
        site=SiteResponse.model_validate(site) if site else None,
    )


@auth_router.post(
    "/change-password",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Change the current user's password",
)
def change_password_endpoint(
    payload: ChangePasswordRequest,
    db: Annotated[Session, Depends(get_db)],
    current_user: Annotated[User, Depends(get_current_user)],
) -> Response:
    try:
        change_password(
            db,
            user=current_user,
            current_password=payload.current_password,
            new_password=payload.new_password,
        )
    except ForbiddenOperationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# --- Organisations ---

@org_router.get("", response_model=list[OrganisationResponse])
def list_organisations_endpoint(
    db: Annotated[Session, Depends(get_db)],
    context: Annotated[TenantContext, Depends(get_tenant_context)],
) -> list[OrganisationResponse]:
    orgs = list_organisations(db, role=context.role, organisation_id=context.organisation_id)
    return [OrganisationResponse.model_validate(o) for o in orgs]


@org_router.get("/current", response_model=OrganisationResponse)
def get_current_org_endpoint(
    db: Annotated[Session, Depends(get_db)],
    context: Annotated[TenantContext, Depends(get_tenant_context)],
) -> OrganisationResponse:
    org = get_organisation(db, organisation_id=context.organisation_id)
    return OrganisationResponse.model_validate(org)


@org_router.patch("/current", response_model=OrganisationResponse)
def update_current_org_endpoint(
    payload: OrganisationUpdate,
    db: Annotated[Session, Depends(get_db)],
    context: Annotated[TenantContext, Depends(require_roles(ADMIN_ROLES))],
) -> OrganisationResponse:
    try:
        org = update_organisation(db, organisation_id=context.organisation_id, payload=payload)
    except ConflictError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    return OrganisationResponse.model_validate(org)


# --- Sites ---

@site_router.get("", response_model=list[SiteResponse])
def list_sites_endpoint(
    db: Annotated[Session, Depends(get_db)],
    context: Annotated[TenantContext, Depends(get_tenant_context)],
) -> list[SiteResponse]:
    sites = list_sites(
        db,
        organisation_id=context.organisation_id,
        scoped_site_id=context.effective_site_id,
    )
    return [SiteResponse.model_validate(s) for s in sites]


@site_router.post("", response_model=SiteResponse, status_code=status.HTTP_201_CREATED)
def create_site_endpoint(
    payload: SiteCreate,
    db: Annotated[Session, Depends(get_db)],
    context: Annotated[TenantContext, Depends(require_roles(ORG_WIDE_ROLES))],
) -> SiteResponse:
    try:
        site = create_site(db, organisation_id=context.organisation_id, payload=payload)
    except ConflictError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    return SiteResponse.model_validate(site)


@site_router.patch("/{site_id}", response_model=SiteResponse)
def update_site_endpoint(
    site_id: uuid.UUID,
    payload: SiteUpdate,
    db: Annotated[Session, Depends(get_db)],
    context: Annotated[TenantContext, Depends(require_roles(ORG_WIDE_ROLES))],
) -> SiteResponse:
    try:
        site = update_site(
            db, site_id=site_id, organisation_id=context.organisation_id, payload=payload
        )
    except NotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ConflictError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    return SiteResponse.model_validate(site)


@site_router.delete("/{site_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_site_endpoint(
    site_id: uuid.UUID,
    db: Annotated[Session, Depends(get_db)],
    context: Annotated[TenantContext, Depends(require_roles(ADMIN_ROLES))],
) -> Response:
    try:
        delete_site(db, site_id=site_id, organisation_id=context.organisation_id)
    except ConflictError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    except NotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# --- Users ---

@user_router.get("", response_model=list[UserResponse])
def list_users_endpoint(
    db: Annotated[Session, Depends(get_db)],
    context: Annotated[TenantContext, Depends(require_roles(OPERATIONAL_ROLES))],
) -> list[UserResponse]:
    users = list_users(
        db,
        organisation_id=context.organisation_id,
        scoped_site_id=context.effective_site_id,
    )
    return [UserResponse.model_validate(u) for u in users]


@user_router.post("", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
def create_user_endpoint(
    payload: UserCreate,
    db: Annotated[Session, Depends(get_db)],
    context: Annotated[TenantContext, Depends(require_roles(ADMIN_ROLES))],
) -> UserResponse:
    try:
        user = create_user(
            db,
            organisation_id=context.organisation_id,
            actor_role=context.role,
            payload=payload,
        )
    except ConflictError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    except ForbiddenOperationError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    except NotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return UserResponse.model_validate(user)


@user_router.patch("/{user_id}", response_model=UserResponse)
def update_user_endpoint(
    user_id: uuid.UUID,
    payload: UserUpdate,
    db: Annotated[Session, Depends(get_db)],
    context: Annotated[TenantContext, Depends(require_roles(ADMIN_ROLES))],
) -> UserResponse:
    try:
        user = update_user(
            db,
            user_id=user_id,
            organisation_id=context.organisation_id,
            actor_role=context.role,
            payload=payload,
        )
    except ForbiddenOperationError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    except NotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return UserResponse.model_validate(user)
