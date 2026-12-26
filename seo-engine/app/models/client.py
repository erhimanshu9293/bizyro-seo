"""Multi-tenant Client, ClientMember, and Website SQLAlchemy models."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Client(Base):
    """Represents a client managed by an agency, with soft-delete support."""

    __tablename__ = "clients"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    agency_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("agencies.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    external_id: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    email: Mapped[str] = mapped_column(String(255), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False, index=True)
    deleted_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False
    )

    agency: Mapped[Optional["Agency"]] = relationship("Agency", back_populates="clients")
    websites: Mapped[list["Website"]] = relationship("Website", back_populates="client")
    members: Mapped[list["ClientMember"]] = relationship(
        "ClientMember", back_populates="client", cascade="all, delete-orphan"
    )


class ClientMember(Base):
    """Maps users/team members and permissions to specific clients."""

    __tablename__ = "client_members"
    __table_args__ = (
        UniqueConstraint("client_id", "user_id", name="uq_client_member_user"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    client_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("clients.id", ondelete="CASCADE"), nullable=False, index=True
    )
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    role_name: Mapped[str] = mapped_column(String(64), default="viewer", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)

    client: Mapped["Client"] = relationship("Client", back_populates="members")


class Website(Base):
    """Represents a client website; supports multiple websites per client and soft deletion."""

    __tablename__ = "websites"
    __table_args__ = (
        UniqueConstraint("client_id", "domain", name="uq_website_client_domain"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    agency_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("agencies.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    external_id: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    client_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("clients.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    domain: Mapped[str] = mapped_column(String(255), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False, index=True)
    deleted_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False
    )

    client: Mapped["Client"] = relationship("Client", back_populates="websites")
