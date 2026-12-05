# Серверна частина програмної системи для моніторингу стану виноградників

Лабораторна робота № 2: база даних і прикладний програмний інтерфейс (REST API).

## Технології

Python 3.12, FastAPI, SQLAlchemy 2 (ORM), Alembic (міграції), PostgreSQL 16, Pydantic 2,
JWT (PyJWT), Argon2id (argon2-cffi), pytest, Ruff.

## Структура

```
app/
  api/            рівень API: маршрутизатори REST /api/v1, залежності
  services/       сценарії використання, права доступу, транзакції
  repositories/   доступ до даних (запити SQLAlchemy ORM)
  models/         моделі ORM (19 таблиць)
  schemas/        схеми запитів і відповідей (Pydantic)
  core/           налаштування, безпека, локалізація, одиниці вимірювання
alembic/          міграції схеми бази даних
scripts/          демонстраційні дані
tests/            автоматизовані тести (PostgreSQL)
docs/             специфікація OpenAPI та вихідні тексти діаграм PlantUML
```

## Запуск у Docker

```bash
cp .env.example .env            # замінити VCMS_JWT_SECRET власним значенням
docker compose up --build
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
```

Демонстраційні користувачі (пароль `Demo-Vine-2026`): `owner@demo.vineyard.ua`,
`agronomist@demo.vineyard.ua`, `inspector@demo.vineyard.ua`. Ключі пристроїв виводить сценарій заповнення.

## Тести

Потрібна порожня база даних PostgreSQL:

```bash
export VCMS_TEST_DATABASE_URL=postgresql+psycopg://vcms:vcms@localhost:5432/vcms_test
pytest
ruff check .
```
