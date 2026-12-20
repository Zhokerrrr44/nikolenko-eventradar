"""Сутності предметної області: незмінні, з інваріантами."""

from dataclasses import dataclass

MIDDLE_THRESHOLD = 1500
SENIOR_THRESHOLD = 3000


@dataclass(frozen=True, slots=True)
class Vacancy:
    title: str
    company: str
    salary: int | None
    city: str

    def __post_init__(self) -> None:
        if not self.title.strip():
            raise ValueError("title must not be empty")
        if not self.company.strip():
            raise ValueError("company must not be empty")
        if self.salary is not None and self.salary <= 0:
            raise ValueError("salary must be positive")

    @property
    def key(self) -> tuple[str, str]:
        return self.title, self.company

    @property
    def is_senior_level(self) -> bool:
        return self.salary is not None and self.salary >= SENIOR_THRESHOLD

    @property
    def salary_band(self) -> str:
        """Рівень за зарплатою: unknown, junior, middle або senior."""
        if self.salary is None:
            return "unknown"
        if self.salary >= SENIOR_THRESHOLD:
            return "senior"
        if self.salary >= MIDDLE_THRESHOLD:
            return "middle"
        return "junior"
