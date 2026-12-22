import uuid
from typing import TYPE_CHECKING

from sqlalchemy import ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin

if TYPE_CHECKING:
    from app.models.capa import CapaAction
    from app.models.hazard import Hazard
    from app.models.incident import Incident
    from app.models.inspection import Inspection
    from app.models.organisation import Organisation
    from app.models.user import User


class Site(TimestampMixin, Base):
    __tablename__ = "sites"
    __table_args__ = (
        UniqueConstraint("organisation_id", "name", name="uq_sites_org_name"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    organisation_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("organisations.id", ondelete="RESTRICT"), index=True
    )
    name: Mapped[str] = mapped_column(String(200))
    location: Mapped[str | None] = mapped_column(String(300))

    organisation: Mapped["Organisation"] = relationship(back_populates="sites")
    users: Mapped[list["User"]] = relationship(back_populates="site")
    incidents: Mapped[list["Incident"]] = relationship(back_populates="site")
    hazards: Mapped[list["Hazard"]] = relationship(back_populates="site")
    inspections: Mapped[list["Inspection"]] = relationship(back_populates="site")
    capa_actions: Mapped[list["CapaAction"]] = relationship(back_populates="site")
