import uuid
from typing import TYPE_CHECKING

from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin

if TYPE_CHECKING:
    from app.models.capa import CapaAction
    from app.models.hazard import Hazard
    from app.models.incident import Incident
    from app.models.inspection import Inspection
    from app.models.notification import Notification
    from app.models.site import Site
    from app.models.user import User


class Organisation(TimestampMixin, Base):
    __tablename__ = "organisations"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(200), unique=True)
    is_active: Mapped[bool] = mapped_column(default=True)

    sites: Mapped[list["Site"]] = relationship(back_populates="organisation")
    users: Mapped[list["User"]] = relationship(back_populates="organisation")
    incidents: Mapped[list["Incident"]] = relationship(back_populates="organisation")
    hazards: Mapped[list["Hazard"]] = relationship(back_populates="organisation")
    inspections: Mapped[list["Inspection"]] = relationship(back_populates="organisation")
    capa_actions: Mapped[list["CapaAction"]] = relationship(back_populates="organisation")
    notifications: Mapped[list["Notification"]] = relationship(back_populates="organisation")
