"""Моделі читання: те, що потрібно інтерфейсам, але не є частиною домену."""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class VacancyRecord:
    """Вакансія разом з її ідентифікатором у сховищі."""

    id: int
    title: str
    company: str
    salary: int | None
    city: str
