"""Опис таблиць: як покласти вакансію в базу (не плутати з доменною Vacancy)."""

from datetime import UTC, datetime

from sqlalchemy import DateTime, Index, Integer, String, UniqueConstraint
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


def utcnow() -> datetime:
    """SQLite не зберігає часових поясів, тому — момент за UTC без зсуву."""
    return datetime.now(UTC).replace(tzinfo=None)


class Base(DeclarativeBase):
    """Спільний предок усіх таблиць: тримає метадані схеми."""


class VacancyRow(Base):
    __tablename__ = "vacancies"
    __table_args__ = (
        UniqueConstraint("title", "company", name="uq_vacancies_title_company"),
        Index("ix_vacancies_city", "city"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    company: Mapped[str] = mapped_column(String(200), nullable=False)
    salary: Mapped[int | None] = mapped_column(Integer, nullable=True)
    city: Mapped[str] = mapped_column(String(100), nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow)
