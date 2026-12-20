"""Контракти, які потрібні сервісам від зовнішнього світу (оголошені з боку споживача)."""

from collections.abc import Iterable, Iterator
from typing import Any, Protocol

from ..domain.models import Vacancy
from .read_models import VacancyRecord


class Source(Protocol):
    """Будь-що, що віддає сирі записи для конвеєра."""

    name: str

    def read(self) -> Iterator[dict[str, Any]]: ...


class VacancySink(Protocol):
    """Будь-що, куди можна скласти вакансії. Більшого конвеєру не треба."""

    def add_many(self, vacancies: Iterable[Vacancy]) -> int: ...


class VacancyRepository(VacancySink, Protocol):
    """Повне сховище: запис плюс усі запити, потрібні API."""

    def count(self) -> int: ...
    def get(self, vacancy_id: int) -> VacancyRecord | None: ...
    def search(
        self,
        city: str | None = None,
        min_salary: int | None = None,
        limit: int = 20,
        offset: int = 0,
    ) -> list[VacancyRecord]: ...
    def count_matching(self, city: str | None = None, min_salary: int | None = None) -> int: ...
    def add_one(self, vacancy: Vacancy) -> VacancyRecord: ...
    def top_cities(self, limit: int = 5) -> list[tuple[str, int]]: ...
    def average_salary(self) -> float | None: ...
