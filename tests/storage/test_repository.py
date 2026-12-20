from sqlalchemy.orm import Session

from jobradar.domain.models import Vacancy
from jobradar.storage.repository import SqlVacancyRepository


def vac(
    title: str, company: str = "Acme", salary: int | None = 1500, city: str = "Київ"
) -> Vacancy:
    return Vacancy(title, company, salary, city)


def test_empty_repository(session: Session) -> None:
    repo = SqlVacancyRepository(session)

    assert repo.count() == 0
    assert repo.top_cities() == []
    assert repo.average_salary() is None


def test_add_many_writes_rows(session: Session) -> None:
    repo = SqlVacancyRepository(session)

    written = repo.add_many([vac("dev"), vac("qa")])

    assert written == 2
    assert repo.count() == 2


def test_second_write_is_idempotent(session: Session) -> None:
    repo = SqlVacancyRepository(session)
    repo.add_many([vac("dev"), vac("qa")])

    assert repo.add_many([vac("dev"), vac("qa")]) == 0
    assert repo.count() == 2


def test_duplicate_inside_one_batch(session: Session) -> None:
    repo = SqlVacancyRepository(session)

    assert repo.add_many([vac("dev"), vac("dev", salary=2000)]) == 1


def test_same_title_other_company_is_another_row(session: Session) -> None:
    repo = SqlVacancyRepository(session)

    assert repo.add_many([vac("dev", "Acme"), vac("dev", "Beta")]) == 2


def test_batches_are_flushed_including_tail(session: Session) -> None:
    repo = SqlVacancyRepository(session, batch_size=3)

    assert repo.add_many(vac(f"dev {i}") for i in range(7)) == 7


def test_by_city_filters_and_sorts_by_salary(session: Session) -> None:
    repo = SqlVacancyRepository(session)
    repo.add_many(
        [
            vac("a", salary=1000),
            vac("b", salary=None),
            vac("c", salary=3000),
            vac("d", city="Львів", salary=9000),
        ]
    )

    titles = [v.title for v in repo.by_city("Київ")]

    assert titles == ["c", "a", "b"]  # NULL — у кінці
    assert len(repo.by_city("Київ", limit=1)) == 1


def test_top_cities(session: Session) -> None:
    repo = SqlVacancyRepository(session)
    repo.add_many([vac("a"), vac("b"), vac("c", city="Львів")])

    assert repo.top_cities() == [("Київ", 2), ("Львів", 1)]
    assert repo.top_cities(limit=1) == [("Київ", 2)]


def test_average_salary_ignores_null(session: Session) -> None:
    repo = SqlVacancyRepository(session)
    repo.add_many([vac("a", salary=1000), vac("b", salary=3000), vac("c", salary=None)])

    assert repo.average_salary() == 2000.0


def test_get_returns_record_with_id(session: Session) -> None:
    repo = SqlVacancyRepository(session)
    repo.add_many([vac("dev")])

    record = repo.get(1)

    assert record is not None and (record.id, record.title) == (1, "dev")
    assert repo.get(999) is None


def test_search_filters_sorts_and_pages(session: Session) -> None:
    repo = SqlVacancyRepository(session)
    repo.add_many(
        [
            vac("a", salary=1000),
            vac("b", salary=4000),
            vac("c", city="Львів"),
            vac("d", salary=5000),
        ]
    )

    assert [r.title for r in repo.search(city="Київ", min_salary=3000)] == ["b", "d"]
    assert [r.title for r in repo.search(limit=2, offset=1)] == ["b", "c"]
    assert repo.count_matching(city="Київ") == 3
    assert repo.count_matching(min_salary=3000) == 2


def test_add_one_and_conflict(session: Session) -> None:
    import pytest

    from jobradar.errors import ConflictError

    repo = SqlVacancyRepository(session)
    record = repo.add_one(vac("dev"))

    assert record.id == 1
    with pytest.raises(ConflictError, match="уже існує"):
        repo.add_one(vac("dev", salary=9999))
    assert repo.count() == 1
