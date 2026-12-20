"""Репозиторій вакансій на SQLAlchemy: ідемпотентний запис пачками й запити."""

from collections.abc import Iterable

from sqlalchemy import func, select
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from ..domain.models import Vacancy
from .models import VacancyRow


def _to_row(vacancy: Vacancy) -> dict[str, object]:
    return {
        "title": vacancy.title,
        "company": vacancy.company,
        "salary": vacancy.salary,
        "city": vacancy.city,
    }


def _to_domain(row: VacancyRow) -> Vacancy:
    return Vacancy(title=row.title, company=row.company, salary=row.salary, city=row.city)


class SqlVacancyRepository:
    def __init__(self, session: Session, batch_size: int = 500) -> None:
        self._session = session
        self._batch_size = batch_size

    def add_many(self, vacancies: Iterable[Vacancy]) -> int:
        """Записує пачками; повторний запуск не створює дублікатів."""
        written = 0
        batch: list[dict[str, object]] = []
        for vacancy in vacancies:
            batch.append(_to_row(vacancy))
            if len(batch) >= self._batch_size:
                written += self._flush(batch)
                batch = []
        if batch:
            written += self._flush(batch)
        return written

    def _flush(self, batch: list[dict[str, object]]) -> int:
        statement = sqlite_insert(VacancyRow).values(batch)
        statement = statement.on_conflict_do_nothing(index_elements=["title", "company"])
        result = self._session.execute(statement)
        return int(result.rowcount)  # type: ignore[attr-defined]

    def count(self) -> int:
        return int(self._session.scalar(select(func.count()).select_from(VacancyRow)) or 0)

    def by_city(self, city: str, limit: int = 20) -> list[Vacancy]:
        rows = self._session.scalars(
            select(VacancyRow)
            .where(VacancyRow.city == city)
            .order_by(VacancyRow.salary.desc().nulls_last(), VacancyRow.id)
            .limit(limit)
        ).all()
        return [_to_domain(row) for row in rows]

    def top_cities(self, limit: int = 5) -> list[tuple[str, int]]:
        rows = self._session.execute(
            select(VacancyRow.city, func.count().label("n"))
            .group_by(VacancyRow.city)
            .order_by(func.count().desc())
            .limit(limit)
        ).all()
        return [(city, int(n)) for city, n in rows]

    def average_salary(self) -> float | None:
        """AVG ігнорує NULL: зарплата «за домовленістю» не тягне середнє вниз."""
        value = self._session.scalar(select(func.avg(VacancyRow.salary)))
        return None if value is None else float(value)
