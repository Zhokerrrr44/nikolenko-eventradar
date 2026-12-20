"""Контракти, які потрібні сервісам від зовнішнього світу (оголошені з боку споживача)."""

from collections.abc import Iterable, Iterator
from typing import Any, Protocol

from ..domain.models import Vacancy


class Source(Protocol):
    """Будь-що, що віддає сирі записи для конвеєра."""

    name: str

    def read(self) -> Iterator[dict[str, Any]]: ...


class VacancyRepository(Protocol):
    """Сховище вакансій: приймає й віддає доменні об'єкти, нічого не кажучи про SQL."""

    def add_many(self, vacancies: Iterable[Vacancy]) -> int: ...
    def count(self) -> int: ...
    def by_city(self, city: str, limit: int = 20) -> list[Vacancy]: ...
    def top_cities(self, limit: int = 5) -> list[tuple[str, int]]: ...
    def average_salary(self) -> float | None: ...
