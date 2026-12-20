"""Підставний API для занять № 10 і № 12.

Розробляти інтеграцію, «стукаючи» в чужий сервіс, незручно й нечемно: ви не керуєте його
відповідями й швидко впираєтесь в обмеження частоти. Цей сервер уміє відтворювати потрібні
ситуації на вимогу.

Маршрути:
    /vacancies?page=1&per_page=100   нормальна посторінкова видача, 250 записів
    /flaky                           500, 500, далі 200
    /throttled                       429 з заголовком Retry-After: 1, далі 200
    /missing                         завжди 404
    /slow                            відповідає через 5 секунд
    /broken                          200 з тілом, яке не є JSON
    /stats                           скільки запитів і зʼєднань отримав сервер
    /reset                           обнулити лічильники, не перезапускаючи сервер

Запуск:
    python scripts/fake_api.py --port 8099
    python scripts/fake_api.py --port 8099 --total 2000 --latency 0.1   # заняття № 12

Жодних залежностей: усе зі стандартної бібліотеки. Сервер запускають в окремому вікні
термінала й лишають працювати на весь час заняття.
"""

from __future__ import annotations

import argparse
import json
import sys
import threading
import time
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, ClassVar
from urllib.parse import parse_qs, urlparse

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8099
DEFAULT_COUNT = 250
DEFAULT_SLOW = 5.0
DEFAULT_PER_PAGE = 100
MAX_PER_PAGE = 1000

# Маршрути, які обслуговують саму демонстрацію, а не імітують API.
# До лічильників вони не потрапляють, інакше /stats рахував би сам себе.
SERVICE_PATHS = frozenset({"/stats", "/reset"})


# ───────────────────────────────────────────────────────────────────── дані


def _titles() -> list[str]:
    """Тридцять назв посад: три рівні × десять напрямів."""
    roles = [
        "python developer",
        "data analyst",
        "qa engineer",
        "devops engineer",
        "backend developer",
        "frontend developer",
        "ml engineer",
        "support engineer",
        "system administrator",
        "security analyst",
    ]
    levels = ["junior", "middle", "senior"]
    return [f"{level} {role}" for role in roles for level in levels]


COMPANIES = [
    "Northwind",
    "Globex",
    "Initech",
    "Umbrella",
    "Stark Industries",
    "Wayne Enterprises",
    "Aperture",
    "Cyberdyne",
    "Tyrell",
    "Soylent",
    "Massive Dynamic",
    "Vehement Capital",
]

# Розподіл за містами задано явно, а не випадково: у методичних
# вказівках наведено конкретні числа, і вони мають збігатися в кожного.
CITY_PLAN: list[tuple[str, int]] = [
    ("Дніпро", 57),
    ("Київ", 53),
    ("Львів", 47),
    ("Харків", 38),
    ("Одеса", 30),
    ("Вінниця", 15),
    ("Івано-Франківськ", 10),
]


def build_vacancies(count: int = DEFAULT_COUNT) -> list[dict[str, Any]]:
    """Готує набір вакансій.

    Набір детермінований: той самий `count` завжди дає ті самі записи, тому числа в
    методичці збігаються в усіх студентів. Пара «назва + компанія» унікальна, тому конвеєр
    не знайде жодного дубліката, а всі поля валідні — жодного відхиленого запису.

    Поле міста зветься `location`, а не `city`: модель межі `VacancyIn` із заняття № 5 має
    саме такий псевдонім, і це нагода показати, для чого він потрібен.
    """
    titles = _titles()
    cities = _plan_cities(count)
    pairs = len(titles) * len(COMPANIES)
    items: list[dict[str, Any]] = []
    for index in range(count):
        title = titles[index % len(titles)]
        company = COMPANIES[(index // len(titles)) % len(COMPANIES)]
        lap = index // pairs
        if lap:  # набір більший за 360 пар: додаємо номер кола, щоб пари лишались унікальні
            title = f"{title} {lap + 1}"
        items.append(
            {
                "id": index + 1,
                "title": title,
                "company": company,
                # кожен сьомий запис — «за домовленістю»
                "salary": None if index % 7 == 6 else 900 + (index * 37) % 4200,
                "location": cities[index],
                "url": f"https://example.test/vacancies/{index + 1}",
            }
        )
    _check_unique(items)
    return items


def _plan_cities(count: int) -> list[str]:
    """Розкладає міста за планом і перемішує їх без модуля random."""
    planned: list[str] = []
    for city, share in CITY_PLAN:
        planned.extend([city] * share)
    if count <= len(planned):
        planned = planned[:count]
    else:  # набір більший за план
        names = [city for city, _ in CITY_PLAN]
        while len(planned) < count:
            planned.append(names[len(planned) % len(names)])
    # Рівномірно розкладаємо міста по набору: інакше перша сторінка
    # складалася б з одного Дніпра, і посторінкове читання виглядало б
    # підозріло охайним.
    step = 7  # взаємно просте з довжиною
    spread: list[str] = [""] * len(planned)
    position = 0
    for city in planned:
        while spread[position]:
            position = (position + 1) % len(spread)
        spread[position] = city
        position = (position + step) % len(spread)
    return spread


def _check_unique(items: list[dict[str, Any]]) -> None:
    """Пара «назва + компанія» має бути унікальною.

    Інакше конвеєр порахує дублікати, і числа в методичці розійдуться.
    """
    keys = {(item["title"], item["company"]) for item in items}
    if len(keys) != len(items):
        raise RuntimeError(
            f"набір містить дублікати: {len(items)} записів, "
            f"{len(keys)} унікальних пар «назва + компанія»"
        )


# ─────────────────────────────────────────────────────────────── лічильники


class Counters:
    """Лічильники запитів і зʼєднань. Один екземпляр на сервер."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.requests = 0
        self.connections = 0
        self.routes: dict[str, int] = {}

    def count_connection(self) -> None:
        with self._lock:
            self.connections += 1

    def count_request(self, path: str) -> int:
        """Рахує звернення й повертає його порядковий номер для цього шляху.

        Номер потрібен маршрутам, поведінка яких залежить від спроби: /flaky віддає 500 на
        першу й другу, /throttled — 429 на першу.
        """
        with self._lock:
            self.requests += 1
            number = self.routes.get(path, 0) + 1
            self.routes[path] = number
            return number

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            return {
                "routes": dict(self.routes),
                "requests": self.requests,
                "connections": self.connections,
            }

    def reset(self) -> None:
        with self._lock:
            self.requests = 0
            self.connections = 0
            self.routes.clear()


# ───────────────────────────────────────────────────────────────── обробник


class FakeApiHandler(BaseHTTPRequestHandler):
    """Обробник запитів. Один екземпляр на зʼєднання, не на запит."""

    # HTTP/1.1 обовʼязковий: без нього кожен запит відкривав би нове
    # зʼєднання, і дослід «ціна клієнта» завжди показував би
    # connections == requests.
    protocol_version = "HTTP/1.1"
    server_version = "FakeJobRadarAPI/1.0"
    sys_version = ""

    # Без TCP_NODELAY алгоритм Нейгла притримує другий запис (тіло
    # відповіді) до підтвердження першого (заголовків). На триманому
    # зʼєднанні це дає затримку близько 40 мс на кожну відповідь — і
    # дослід «ціна клієнта» показав би, що тримати зʼєднання
    # невигідно, хоча насправді навпаки.
    disable_nagle_algorithm = True

    # Проставляються під час створення сервера.
    vacancies: ClassVar[list[dict[str, Any]]] = []
    counters: ClassVar[Counters] = Counters()
    slow_seconds: ClassVar[float] = DEFAULT_SLOW
    latency: ClassVar[float] = 0.0
    quiet: ClassVar[bool] = False

    #: чи зараховано це зʼєднання до лічильника
    counted: bool = False

    # ------------------------------------------------------------ службове

    def log_request(self, code: int | str = "-", size: int | str = "-") -> None:
        """Один рядок на запит: час, код відповіді, маршрут.

        Стандартний вивід BaseHTTPRequestHandler займає три рядки й не показує коду. А саме
        код тут і цікавий: на занятті видно, як зʼявляються 500, 429 і 404.
        """
        if self.quiet:
            return
        sys.stderr.write(f"{time.strftime('%H:%M:%S')} {code} {self.requestline}\n")
        sys.stderr.flush()

    def log_error(self, format: str, *args: Any) -> None:  # noqa: A002
        """Помилки розбору запиту виводяться тим самим рядком."""
        if not self.quiet:
            sys.stderr.write(f"{time.strftime('%H:%M:%S')} {format % args}\n")
            sys.stderr.flush()

    def setup(self) -> None:
        super().setup()
        # setup() викликається раз на зʼєднання, а handle() всередині
        # себе обробляє всі запити цього зʼєднання. Та рахувати
        # зʼєднання просто тут не можна: звернення по /stats відкрило б
        # своє власне й зіпсувало б показник. Тому зʼєднання
        # зараховують під час першого ж запиту до справжнього маршруту.
        self.counted = False

    def handle_one_request(self) -> None:
        """Обгортка, яка не дає обриву клієнта засипати екран трасуванням."""
        try:
            super().handle_one_request()
        except (ConnectionResetError, BrokenPipeError, TimeoutError):
            self.close_connection = True

    # ------------------------------------------------------------ маршрути
    # імʼя методу визначає BaseHTTPRequestHandler: do_<МЕТОД>

    def do_GET(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        path = parsed.path.rstrip("/") or "/"
        if path in SERVICE_PATHS:
            self._service(path)
            return
        if not self.counted:
            self.counted = True
            self.counters.count_connection()
        number = self.counters.count_request(path)
        query = parse_qs(parsed.query)

        if path == "/vacancies":
            self._vacancies(query)
        elif path == "/flaky":
            self._flaky(number)
        elif path == "/throttled":
            self._throttled(number)
        elif path == "/missing":
            self._json(HTTPStatus.NOT_FOUND, {"error": "not found"})
        elif path == "/slow":
            self._slow()
        elif path == "/broken":
            self._broken()
        elif path == "/":
            self._json(HTTPStatus.OK, {"routes": sorted(self._known())})
        else:
            self._json(HTTPStatus.NOT_FOUND, {"error": f"unknown route: {path}"})

    def _known(self) -> list[str]:
        return ["/vacancies", "/flaky", "/throttled", "/missing", "/slow", "/broken",
                "/stats", "/reset"]  # fmt: skip

    def _service(self, path: str) -> None:
        if path == "/stats":
            self._json(HTTPStatus.OK, self.counters.snapshot())
        else:
            self.counters.reset()
            self._json(HTTPStatus.OK, {"reset": True})

    # --------------------------------------------------- нормальна видача

    def _vacancies(self, query: dict[str, list[str]]) -> None:
        page = _positive(query, "page", default=1)
        per_page = _positive(query, "per_page", default=DEFAULT_PER_PAGE)
        if page is None or per_page is None:
            self._json(HTTPStatus.BAD_REQUEST, {"error": "page і per_page мають бути цілими > 0"})
            return
        if self.latency:
            time.sleep(self.latency)  # імітація мережевої затримки (заняття № 12)
        per_page = min(per_page, MAX_PER_PAGE)
        start = (page - 1) * per_page
        items = self.vacancies[start : start + per_page]
        self._json(
            HTTPStatus.OK,
            {"items": items, "page": page, "per_page": per_page, "total": len(self.vacancies)},
        )

    # ---------------------------------------------------- імітація збоїв

    def _flaky(self, number: int) -> None:
        """500, 500, далі 200 — і так по колу, щоб дослід можна було повторити."""
        if number % 3 in (1, 2):
            self._json(
                HTTPStatus.INTERNAL_SERVER_ERROR, {"error": "тимчасовий збій", "attempt": number}
            )
        else:
            self._json(HTTPStatus.OK, {"items": self.vacancies[:3], "attempt": number})

    def _throttled(self, number: int) -> None:
        """429 з Retry-After: 1, далі 200 — теж по колу."""
        if number % 2 == 1:
            self._json(
                HTTPStatus.TOO_MANY_REQUESTS,
                {"error": "забагато запитів", "attempt": number},
                extra={"Retry-After": "1"},
            )
        else:
            self._json(HTTPStatus.OK, {"items": self.vacancies[:3], "attempt": number})

    def _slow(self) -> None:
        """Відповідає із затримкою — щоб спрацював таймаут клієнта.

        Сервер багатопотоковий, тому ця пауза не блокує інші маршрути: поки одне вікно чекає
        на /slow, друге спокійно читає /vacancies.
        """
        time.sleep(self.slow_seconds)
        self._json(HTTPStatus.OK, {"items": [], "slept": self.slow_seconds})

    def _broken(self) -> None:
        """200, але тіло не є JSON: клієнт має впасти на розборі, а не на коді."""
        body = b"{'items': [ this is not JSON at all "
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    # --------------------------------------------------------- надсилання

    def _json(
        self, status: HTTPStatus, payload: dict[str, Any], extra: dict[str, str] | None = None
    ) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        # Content-Length обовʼязковий: без нього HTTP/1.1 не зможе
        # лишити зʼєднання відкритим, і лічильник зʼєднань зросте.
        self.send_header("Content-Length", str(len(body)))
        for name, value in (extra or {}).items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(body)


def _positive(query: dict[str, list[str]], name: str, default: int) -> int | None:
    """Ціле число з рядка запиту; None означає некоректне значення."""
    values = query.get(name)
    if not values:
        return default
    try:
        number = int(values[0])
    except ValueError:
        return None
    return number if number > 0 else None


# ──────────────────────────────────────────────────────────────────── запуск


class FakeApiServer(ThreadingHTTPServer):
    """Сервер із довшою чергою очікування.

    У ThreadingHTTPServer черга за замовчуванням — лише п'ять з'єднань: для дослідів із
    паралельністю (заняття № 12) сервер став би вузьким місцем.
    """

    request_queue_size = 128
    daemon_threads = True


def make_server(
    host: str, port: int, count: int, slow: float, quiet: bool, latency: float = 0.0
) -> ThreadingHTTPServer:
    """Збирає сервер. Винесено окремо, щоб його можна було запустити з тесту."""
    vacancies = build_vacancies(count)
    counters = Counters()

    class Handler(FakeApiHandler):
        pass

    Handler.vacancies = vacancies
    Handler.counters = counters
    Handler.slow_seconds = slow
    Handler.latency = latency
    Handler.quiet = quiet
    return FakeApiServer((host, port), Handler)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Підставний API для заняття № 10")
    parser.add_argument("--host", default=DEFAULT_HOST, help=f"адреса (усталено {DEFAULT_HOST})")
    parser.add_argument(
        "--port", type=int, default=DEFAULT_PORT,
        help=f"порт (усталено {DEFAULT_PORT}); 0 — обере система",
    )  # fmt: skip
    parser.add_argument(
        "--count", "--total", dest="count", type=int, default=DEFAULT_COUNT,
        help=f"скільки вакансій у наборі (усталено {DEFAULT_COUNT})",
    )  # fmt: skip
    parser.add_argument(
        "--slow", type=float, default=DEFAULT_SLOW,
        help=f"затримка маршруту /slow у секундах (усталено {DEFAULT_SLOW:g})",
    )  # fmt: skip
    parser.add_argument(
        "--latency", type=float, default=0.0,
        help="затримка кожної відповіді /vacancies у секундах (заняття № 12)",
    )  # fmt: skip
    parser.add_argument("--quiet", action="store_true", help="не друкувати кожен запит")
    args = parser.parse_args(argv)
    if args.count < 1:
        parser.error("--count має бути додатним")

    try:
        server = make_server(args.host, args.port, args.count, args.slow, args.quiet, args.latency)
    except OSError as exc:
        print(f"не вдалося зайняти {args.host}:{args.port} — {exc}", file=sys.stderr)
        print(
            "порт уже зайнятий попереднім запуском; зупиніть його або візьміть інший номер "
            "ключем --port",
            file=sys.stderr,
        )
        return 1

    bound = server.socket.getsockname()
    host, port = str(bound[0]), int(bound[1])
    print(f"Підставний API слухає http://{host}:{port}")
    print(f"Вакансій у наборі: {args.count}")
    if args.latency:
        print(f"Затримка відповіді: {args.latency * 1000:.0f} мс")
    sys.stdout.flush()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nсервер зупинено")
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
