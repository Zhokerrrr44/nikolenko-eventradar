"""Маршрути REST API: ресурс /vacancies, статистика й перевірка здоров'я."""

from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, status

from ..errors import ConflictError
from .deps import Repo
from .schemas import CityStat, Health, Page, Stats, VacancyCreate, VacancyOut

router = APIRouter()


@router.get("/health", response_model=Health, tags=["service"])
def health(repo: Repo) -> Health:
    """Сервіс живий і бачить сховище."""
    return Health(status="ok", vacancies=repo.count())


@router.get("/vacancies", response_model=Page, tags=["vacancies"])
def list_vacancies(
    repo: Repo,
    city: Annotated[str | None, Query(description="точна назва міста")] = None,
    min_salary: Annotated[int | None, Query(ge=0, description="мінімальна зарплата")] = None,
    limit: Annotated[int, Query(ge=1, le=100, description="розмір сторінки")] = 20,
    offset: Annotated[int, Query(ge=0, description="зсув від початку")] = 0,
) -> Page:
    """Перелік вакансій посторінково, з фільтрами; total рахується тими самими фільтрами."""
    records = repo.search(city=city, min_salary=min_salary, limit=limit, offset=offset)
    return Page(
        items=[VacancyOut.of(r) for r in records],
        total=repo.count_matching(city=city, min_salary=min_salary),
        limit=limit,
        offset=offset,
    )


@router.get(
    "/vacancies/{vacancy_id}",
    response_model=VacancyOut,
    tags=["vacancies"],
    responses={404: {"description": "вакансії не існує"}},
)
def get_vacancy(vacancy_id: int, repo: Repo) -> VacancyOut:
    """Одна вакансія за ідентифікатором."""
    record = repo.get(vacancy_id)
    if record is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=f"вакансії {vacancy_id} не існує"
        )
    return VacancyOut.of(record)


@router.post(
    "/vacancies",
    response_model=VacancyOut,
    status_code=status.HTTP_201_CREATED,
    tags=["vacancies"],
    responses={409: {"description": "вакансія з такою парою «назва + компанія» вже є"}},
)
def create_vacancy(payload: VacancyCreate, repo: Repo) -> VacancyOut:
    """Створює вакансію; назва нормалізується тим самим правилом, що й у конвеєрі."""
    try:
        record = repo.add_one(payload.to_domain())
    except ConflictError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    return VacancyOut.of(record)


@router.get("/stats/cities", response_model=Stats, tags=["stats"])
def city_stats(
    repo: Repo,
    limit: Annotated[int, Query(ge=1, le=50, description="скільки міст показати")] = 5,
) -> Stats:
    """Найбільші міста за кількістю вакансій і середня зарплата."""
    return Stats(
        total=repo.count(),
        average_salary=repo.average_salary(),
        top_cities=[CityStat(city=c, vacancies=n) for c, n in repo.top_cities(limit)],
    )
