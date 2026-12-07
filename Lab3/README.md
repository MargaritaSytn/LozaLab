# Серверна частина програмної системи для моніторингу стану виноградників

Лабораторна робота № 3: бізнес-логіка та функції адміністрування серверної частини
(продовження лабораторної роботи № 2, код якої лежить у теці `Lab2/`).

## Технології

Python 3.12, FastAPI, SQLAlchemy 2 (ORM), Alembic (міграції), PostgreSQL 16, Pydantic 2,
JWT (PyJWT), Argon2id (argon2-cffi), pytest, Ruff.

## Структура

```
app/
  api/            рівень API: маршрутизатори REST /api/v1, залежності
  services/       бізнес-логіка, сценарії використання, права доступу, транзакції
  repositories/   доступ до даних (запити SQLAlchemy ORM)
  models/         моделі ORM (21 таблиця)
  schemas/        схеми запитів і відповідей (Pydantic)
  core/           налаштування, безпека, локалізація, одиниці вимірювання
alembic/          міграції схеми бази даних
scripts/          фоновий процес, демонстраційні дані, призначення адміністратора
tests/            автоматизовані тести (PostgreSQL)
```

## Бізнес-логіка

| Модуль `app/services/` | Що робить |
|---|---|
| `aggregation_service`, `agro_metrics`, `descriptive_stats` | погодинні агрегати, повнота даних, точка роси, VPD, GDD, тривалість змочування листя |
| `comparison_service`, `plot_comparison` | порівняння ділянок (z-оцінка), сезонна норма |
| `detection_service`, `rule_engine`, `rule_params` | правила R-01 – R-09, події з серйозністю |
| `task_planning_service`, `priority` | завдання з подій, пріоритет P, захист від повторів, сповіщення |
| `route_planner` | оптимізація маршруту обходу (найближчий сусід + 2-opt) |
| `summary_service`, `summary_builder`, `summary_validation` | шаблонний підсумок змін із перевіркою посилань і заборонених понять, чернетки завдань |
| `processing_service` | ланцюжок обробки: агрегати → правила → завдання |

## Адміністрування

Маршрути `/api/v1/admin/...` доступні лише адміністратору системи: користувачі та блокування,
господарства, статистика, журнал аудиту, системні налаштування, резервні копії, вік ключів
пристроїв, ручний запуск обробки. Першого адміністратора призначають з консолі:

```bash
python -m scripts.create_admin owner@demo.vineyard.ua
```

## Запуск у Docker

```bash
cp .env.example .env            # замінити VCMS_JWT_SECRET власним значенням
docker compose up --build       # база даних, API і фоновий процес обробки
docker compose exec api python -m scripts.seed_demo   # демонстраційні дані
```

API: http://localhost:8000/api/v1, документація Swagger UI: http://localhost:8000/docs

## Локальний запуск

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env            # вказати VCMS_DATABASE_URL і VCMS_JWT_SECRET
alembic upgrade head
python -m scripts.seed_demo
uvicorn app.main:app --reload
python -m scripts.worker        # фонова обробка; --once — один прохід
```

Демонстраційні користувачі (пароль `Demo-Vine-2026`): `admin@demo.vineyard.ua` (адміністратор
системи), `owner@demo.vineyard.ua`, `agronomist@demo.vineyard.ua`, `inspector@demo.vineyard.ua`.
Ключі пристроїв виводить сценарій заповнення. Демонстраційні дані містять історію трьох
попередніх сезонів і сценарії, на які спрацьовують правила: пересихання ґрунту на SH-02,
тривале змочування листя на SH-04 і завмерлий датчик температури на SH-05.

## Тести

Потрібна порожня база даних PostgreSQL:

```bash
export VCMS_TEST_DATABASE_URL=postgresql+psycopg://vcms:vcms@localhost:5432/vcms_test
pytest
ruff check .
```
