from datetime import date, datetime

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base, utcnow


class User(Base):
    """A registered account. Every habit and category belongs to one user."""

    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(30), unique=True)
    password_hash: Mapped[str]
    is_admin: Mapped[bool] = mapped_column(default=False)
    created_at: Mapped[datetime] = mapped_column(default=utcnow)

    habits: Mapped[list["Habit"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )
    categories: Mapped[list["Category"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )


class Category(Base):
    """A group that habits can belong to; a name is unique within one user."""

    __tablename__ = "categories"
    __table_args__ = (UniqueConstraint("user_id", "name"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    name: Mapped[str] = mapped_column(String(50), nullable=False)
    created_at: Mapped[datetime] = mapped_column(default=utcnow)

    user: Mapped[User] = relationship(back_populates="categories")
    habits: Mapped[list["Habit"]] = relationship(back_populates="category")


class Habit(Base):
    """A habit tracked by the service. goal is the weekly target, 1-7 days."""

    __tablename__ = "habits"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    goal: Mapped[int] = mapped_column(Integer, nullable=False, default=7)
    active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, comment="0 paused, 1 running"
    )
    created_at: Mapped[datetime] = mapped_column(default=utcnow)
    category_id: Mapped[int | None] = mapped_column(
        ForeignKey("categories.id", ondelete="SET NULL"), nullable=True, index=True
    )

    user: Mapped[User] = relationship(back_populates="habits")
    category: Mapped["Category | None"] = relationship(back_populates="habits")
    check_ins: Mapped[list["CheckIn"]] = relationship(
        back_populates="habit",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    # the weekly target as it was in each week; a later change of the goal only
    # affects the current week, the earlier weeks keep their own target
    targets: Mapped[list["HabitTarget"]] = relationship(
        back_populates="habit",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


class HabitTarget(Base):
    """The weekly target of one habit during one week (Monday date)."""

    __tablename__ = "habit_targets"
    __table_args__ = (UniqueConstraint("habit_id", "week_start"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    habit_id: Mapped[int] = mapped_column(
        ForeignKey("habits.id", ondelete="CASCADE"), nullable=False, index=True
    )
    week_start: Mapped[date] = mapped_column(Date, nullable=False)
    target: Mapped[int] = mapped_column(Integer, nullable=False)

    habit: Mapped[Habit] = relationship(back_populates="targets")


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
    created_at: Mapped[datetime] = mapped_column(default=utcnow)

    habit: Mapped[Habit] = relationship(back_populates="check_ins")


class AppClock(Base):
    """The date the application treats as today; used by the demo clock."""

    __tablename__ = "app_clock"

    id: Mapped[int] = mapped_column(primary_key=True)
    today: Mapped[date] = mapped_column(Date, nullable=False)
