"""Репозиторій вакансій на SQLAlchemy: ідемпотентний запис пачками й запити."""

from collections.abc import Iterable

from sqlalchemy import ColumnElement, func, select
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from ..domain.models import Vacancy
from ..errors import ConflictError

# Єдиний дозволений імпорт із services: модель читання — частина контракту VacancyRepository
# (див. ignore_imports у pyproject.toml). Логіки сервісів сховище не знає.
from ..services.read_models import VacancyRecord
from .models import VacancyRow


def _to_row(vacancy: Vacancy) -> dict[str, object]:
    return {
        "title": vacancy.title,
        "company": vacancy.company,
        "salary": vacancy.salary,
        "city": vacancy.city,
    }


def _to_record(row: VacancyRow) -> VacancyRecord:
    return VacancyRecord(
        id=row.id, title=row.title, company=row.company, salary=row.salary, city=row.city
    )


def _filters(city: str | None, min_salary: int | None) -> list[ColumnElement[bool]]:
    """Умови відбору, спільні для вибірки й підрахунку."""
    conditions: list[ColumnElement[bool]] = []
    if city is not None:
        conditions.append(VacancyRow.city == city)
    if min_salary is not None:
        conditions.append(VacancyRow.salary >= min_salary)
    return conditions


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

    def get(self, vacancy_id: int) -> VacancyRecord | None:
        row = self._session.get(VacancyRow, vacancy_id)
        return None if row is None else _to_record(row)

    def search(
        self,
        city: str | None = None,
        min_salary: int | None = None,
        limit: int = 20,
        offset: int = 0,
    ) -> list[VacancyRecord]:
        statement = select(VacancyRow)
        for condition in _filters(city, min_salary):
            statement = statement.where(condition)
        rows = self._session.scalars(
            statement.order_by(VacancyRow.id).limit(limit).offset(offset)
        ).all()
        return [_to_record(row) for row in rows]

    def count_matching(self, city: str | None = None, min_salary: int | None = None) -> int:
        statement = select(func.count()).select_from(VacancyRow)
        for condition in _filters(city, min_salary):
            statement = statement.where(condition)
        return int(self._session.scalar(statement) or 0)

    def add_one(self, vacancy: Vacancy) -> VacancyRecord:
        """Додає одну вакансію; дублікат за парою «назва + компанія» — ConflictError."""
        statement = (
            sqlite_insert(VacancyRow)
            .values(_to_row(vacancy))
            .on_conflict_do_nothing(index_elements=["title", "company"])
            .returning(VacancyRow.id)
        )
        new_id = self._session.scalar(statement)
        if new_id is None:
            raise ConflictError(
                f"вакансія «{vacancy.title}» у компанії «{vacancy.company}» уже існує"
            )
        return VacancyRecord(new_id, vacancy.title, vacancy.company, vacancy.salary, vacancy.city)
