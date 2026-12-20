"""Схеми HTTP-рівня: що приймає й повертає інтерфейс (не плутати з доменом і таблицею)."""

from pydantic import BaseModel, ConfigDict, Field

from ..domain.models import Vacancy
from ..services.read_models import VacancyRecord
from ..services.schemas import VacancyIn


class VacancyOut(BaseModel):
    """Вакансія у відповіді API."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    company: str
    salary: int | None = None
    city: str

    @classmethod
    def of(cls, record: VacancyRecord) -> "VacancyOut":
        return cls.model_validate(record)


class VacancyCreate(BaseModel):
    """Тіло POST /vacancies: що клієнт має право надіслати."""

    model_config = ConfigDict(str_strip_whitespace=True)

    title: str = Field(min_length=1, max_length=200, examples=["Lead Python Developer"])
    company: str = Field(min_length=1, max_length=200, examples=["Nova"])
    salary: int | None = Field(default=None, gt=0, examples=[4200])
    city: str = Field(default="", max_length=100, examples=["Київ"])

    def to_domain(self) -> Vacancy:
        """Ті самі правила нормалізації, що й у конвеєрі: API не вводить власних."""
        return VacancyIn.model_validate(self.model_dump()).to_domain()


class Page(BaseModel):
    """Сторінка результатів разом із загальною кількістю."""

    items: list[VacancyOut]
    total: int
    limit: int
    offset: int


class CityStat(BaseModel):
    city: str
    vacancies: int


class Stats(BaseModel):
    """Зведення: найбільші міста й середня зарплата (без урахування «за домовленістю»)."""

    total: int
    average_salary: float | None
    top_cities: list[CityStat]


class Health(BaseModel):
    status: str
    vacancies: int
