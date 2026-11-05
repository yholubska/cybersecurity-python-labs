# Лабораторна робота №3. Web API на FastAPI та SQLite

Варіант 8: облік часу відновлення сервісів.

## Предметна область

Сервіс зберігає навчальні вимірювання часу відновлення сервісів після збою.

- **categories** — сервіс, який відновлювали: `database`, `web_service`, `file_storage`.
- **records** — одне вимірювання.
  - `code` — унікальний код запису (наприклад, `V08-01`);
  - `title` — назва вимірювання;
  - `category_id` — посилання на категорію;
  - `value` — час відновлення в **хвилинах** (число не менше 0);
  - `status` — стан перевірки: `new`, `in_progress` або `done`.
- Поріг для варіанта: **60.0 хвилин**.

## Структура

- `main.py` — застосунок FastAPI, обробка помилок;
- `database.py` — з'єднання з SQLite і створення таблиць;
- `schema.sql` — готова схема бази;
- `repository.py` — параметризовані SQL-запити;
- `schemas.py` — моделі Pydantic;
- `config.py` — параметри варіанта;
- `seed.py` — початкове заповнення з `data/seed.json`;
- `routers/` — маршрути категорій і записів.

## Встановлення

Усі команди виконуються з кореня репозиторію.

```
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

## Початкове заповнення бази

```
python -m labs.lab03.seed
```

Створює 3 категорії та 8 записів. Повторний запуск нічого не змінює.

## Запуск API

```
uvicorn labs.lab03.main:app --reload --host 127.0.0.1 --port 8000
```

Документація Swagger UI: http://127.0.0.1:8000/docs

## Приклади запитів

Перевірка доступності:

```
curl -i "http://127.0.0.1:8000/ping"
```

Список записів з фільтрами:

```
curl -i "http://127.0.0.1:8000/records?category_id=1&status=new&limit=5&offset=0"
```

Створення запису:

```
curl -i -X POST "http://127.0.0.1:8000/records" \
  -H "Content-Type: application/json" \
  -d '{"code":"V08-TEST","title":"Тестове вимірювання","category_id":1,"value":42.5,"status":"new"}'
```

Пакетне створення (якщо `V08-01` вже є в базі, не збережеться жоден запис):

```
curl -i -X POST "http://127.0.0.1:8000/records/bulk" \
  -H "Content-Type: application/json" \
  -d '[{"code":"V08-ROLLBACK","title":"Перший елемент","category_id":1,"value":4.0,"status":"new"},{"code":"V08-01","title":"Дублікат коду","category_id":2,"value":5.0,"status":"new"}]'
```

Очікується `409 Conflict`.

## Перевірка стилю

```
ruff check .
ruff format --check .
```