"""Фабрика застосунку FastAPI та обробники помилок рівня застосунку."""

import logging

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from ..errors import StorageError
from .routes import router

logger = logging.getLogger(__name__)

DESCRIPTION = """
HTTP-інтерфейс до зібраних вакансій JobRadar.

* `GET /vacancies` — посторінковий перелік із фільтрами `city`, `min_salary`;
* `GET /vacancies/{id}` — одна вакансія (404, якщо немає);
* `POST /vacancies` — створення (201; 409 на дублікат «назва + компанія»);
* `GET /stats/cities` — найбільші міста й середня зарплата;
* `GET /health` — стан сервісу.

Збій сховища повертається як 503 — клієнту варто повторити запит пізніше.
"""


def create_app() -> FastAPI:
    """Фабрика застосунку: зручно для тестів і для різних конфігурацій."""
    app = FastAPI(title="JobRadar API", version="0.1.0", description=DESCRIPTION)
    app.include_router(router)

    @app.exception_handler(StorageError)
    def storage_is_unavailable(request: Request, exc: StorageError) -> JSONResponse:
        """Збій сховища — це 503, а не 500: клієнту варто спробувати пізніше."""
        logger.error("сховище недоступне: %s", exc)
        return JSONResponse(status_code=503, content={"detail": "сховище тимчасово недоступне"})

    return app


app = create_app()
