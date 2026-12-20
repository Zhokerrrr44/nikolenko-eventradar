"""Модель межі: сирий запис ззовні -> перевірена доменна модель."""

from pydantic import BaseModel, ConfigDict, Field, field_validator

from ..domain.models import Vacancy
from ..domain.text import normalize_title


class VacancyIn(BaseModel):
    model_config = ConfigDict(populate_by_name=True, str_strip_whitespace=True)

    title: str = Field(min_length=1, max_length=200)
    company: str = Field(min_length=1)
    salary: int | None = Field(default=None, gt=0)
    city: str = Field(default="", alias="location")

    @field_validator("salary", mode="before")
    @classmethod
    def unknown_salary(cls, value: object) -> object:
        if isinstance(value, str):
            try:
                return int(value)
            except ValueError:
                return None  # «за домовленістю» — зарплата невідома
        return value

    @field_validator("company")
    @classmethod
    def strip_spaces(cls, value: str) -> str:
        return " ".join(value.split())

    @field_validator("title")
    @classmethod
    def normalize(cls, value: str) -> str:
        # єдине місце правди: те саме правило, що й у домені
        return normalize_title(value)

    def to_domain(self) -> Vacancy:
        return Vacancy(
            title=self.title,
            company=self.company,
            salary=self.salary,
            city=self.city,
        )
