from datetime import datetime
from enum import StrEnum
import uuid
from typing import TYPE_CHECKING

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin

if TYPE_CHECKING:
    from app.models.incident import Incident
    from app.models.notification import Notification
    from app.models.organisation import Organisation
    from app.models.site import Site


class UserRole(StrEnum):
    TEAMSOURCE_ADMIN = "teamsource_admin"
    ORG_ADMIN = "org_admin"
    HSE_MANAGER = "hse_manager"
    HSE_OFFICER = "hse_officer"
    SUPERVISOR = "supervisor"
    EMPLOYEE = "employee"


def _role_values_sql() -> str:
    return ", ".join(f"'{member.value}'" for member in UserRole)


ORG_WIDE_ROLES: frozenset[UserRole] = frozenset(
    {UserRole.TEAMSOURCE_ADMIN, UserRole.ORG_ADMIN, UserRole.HSE_MANAGER}
)
ADMIN_ROLES: frozenset[UserRole] = frozenset(
    {UserRole.TEAMSOURCE_ADMIN, UserRole.ORG_ADMIN}
)
HSE_STAFF_ROLES: frozenset[UserRole] = frozenset(
    {
        UserRole.TEAMSOURCE_ADMIN,
        UserRole.ORG_ADMIN,
        UserRole.HSE_MANAGER,
        UserRole.HSE_OFFICER,
    }
)
OPERATIONAL_ROLES: frozenset[UserRole] = frozenset(
    {
        UserRole.TEAMSOURCE_ADMIN,
        UserRole.ORG_ADMIN,
        UserRole.HSE_MANAGER,
        UserRole.HSE_OFFICER,
        UserRole.SUPERVISOR,
    }
)


class User(TimestampMixin, Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint(f"role IN ({_role_values_sql()})", name="ck_users_role"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    organisation_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("organisations.id", ondelete="RESTRICT"), index=True
    )
    site_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("sites.id", ondelete="SET NULL"), nullable=True, index=True
    )
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    full_name: Mapped[str] = mapped_column(String(200))
    password_hash: Mapped[str | None] = mapped_column(String(255), nullable=True)
    role: Mapped[str] = mapped_column(
        String(50),
        default=UserRole.EMPLOYEE.value,
        server_default=UserRole.EMPLOYEE.value,
    )
    is_active: Mapped[bool] = mapped_column(default=True)
    last_login_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    organisation: Mapped["Organisation"] = relationship(back_populates="users")
    site: Mapped["Site | None"] = relationship(back_populates="users")
    reported_incidents: Mapped[list["Incident"]] = relationship(
        back_populates="reporter",
        foreign_keys="Incident.reported_by",
    )
    notifications: Mapped[list["Notification"]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
    )
