from datetime import date, datetime

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base


class Category(Base):
    """A group that habits can belong to."""

    __tablename__ = "categories"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(50), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), nullable=False
    )

    habits: Mapped[list["Habit"]] = relationship(back_populates="category")


class Habit(Base):
    """A habit tracked by the service."""

    __tablename__ = "habits"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    goal: Mapped[int] = mapped_column(Integer, nullable=False, default=30)
    active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, comment="0 paused, 1 running"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), nullable=False
    )
    category_id: Mapped[int | None] = mapped_column(
        ForeignKey("categories.id", ondelete="SET NULL"), nullable=True, index=True
    )

    category: Mapped["Category | None"] = relationship(back_populates="habits")
    check_ins: Mapped[list["CheckIn"]] = relationship(
        back_populates="habit",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


class CheckIn(Base):
    """One completed day of one habit."""

    __tablename__ = "check_ins"
    __table_args__ = (
        UniqueConstraint("habit_id", "date", name="uq_check_in_habit_date"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    habit_id: Mapped[int] = mapped_column(
        ForeignKey("habits.id", ondelete="CASCADE"), nullable=False, index=True
    )
    date: Mapped[date] = mapped_column(Date, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), nullable=False
    )

    habit: Mapped[Habit] = relationship(back_populates="check_ins")


class AppClock(Base):
    """The date the application treats as today; used by the demo clock."""

    __tablename__ = "app_clock"

    id: Mapped[int] = mapped_column(primary_key=True)
    today: Mapped[date] = mapped_column(Date, nullable=False)
