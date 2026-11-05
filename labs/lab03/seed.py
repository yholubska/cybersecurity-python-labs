"""Початкове заповнення бази даними з seed.json."""

import json
import math
import sqlite3
from contextlib import closing
from pathlib import Path
from typing import Any

from labs.lab03.database import get_connection, initialize_database

SEED_PATH = Path(__file__).resolve().parent / "data" / "seed.json"
STATUSES = {"new", "in_progress", "done"}


def load_seed(path: Path = SEED_PATH) -> dict[str, Any]:
    """Прочитати seed.json і перевірити його дані."""
    data = json.loads(path.read_text(encoding="utf-8"))
    categories = data.get("categories")
    records = data.get("records")
    if not isinstance(categories, list) or len(categories) != 3:
        raise ValueError("У seed.json має бути рівно 3 категорії")
    if not isinstance(records, list) or len(records) != 8:
        raise ValueError("У seed.json має бути рівно 8 записів")

    category_ids = set()
    for category in categories:
        if not isinstance(category, dict):
            raise TypeError("Категорія має бути об’єктом")
        category_id = category.get("id")
        name = category.get("name")
        if not isinstance(category_id, int) or category_id <= 0:
            raise ValueError("id категорії має бути додатним числом")
        if not isinstance(name, str) or not 2 <= len(name.strip()) <= 40:
            raise ValueError("Назва категорії має містити 2-40 символів")
        category_ids.add(category_id)

    for record in records:
        if not isinstance(record, dict):
            raise TypeError("Запис має бути об’єктом")
        value = record.get("value")
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise TypeError("value має бути числом")
        if not math.isfinite(value) or value < 0:
            raise ValueError("value має бути скінченним і не меншим за 0")
        if record.get("category_id") not in category_ids:
            raise ValueError("Запис посилається на невідому категорію")
        if record.get("status") not in STATUSES:
            raise ValueError("Недопустимий статус запису")
    return data


def seed_database(data: dict[str, Any]) -> None:
    """Додати категорії та записи однією транзакцією."""
    with closing(get_connection()) as connection:
        total = connection.execute(
            "SELECT (SELECT COUNT(*) FROM categories) + (SELECT COUNT(*) FROM records)"
        ).fetchone()[0]
        if total > 0:
            print("База вже містить дані. Заповнення пропущено.")
            return
        try:
            with connection:
                connection.executemany(
                    "INSERT INTO categories (id, name) VALUES (?, ?)",
                    [(c["id"], c["name"]) for c in data["categories"]],
                )
                connection.executemany(
                    "INSERT INTO records"
                    " (code, title, category_id, value, status)"
                    " VALUES (?, ?, ?, ?, ?)",
                    [
                        (
                            r["code"],
                            r["title"],
                            r["category_id"],
                            r["value"],
                            r["status"],
                        )
                        for r in data["records"]
                    ],
                )
        except sqlite3.Error as error:
            print(f"Помилка запису, зміни скасовано: {error}")
            return
    print("Додано 3 категорії та 8 записів.")


def main() -> None:
    """Створити таблиці та заповнити базу початковими даними."""
    initialize_database()
    try:
        data = load_seed()
    except (OSError, TypeError, ValueError) as error:
        print(f"Некоректні початкові дані: {error}")
        return
    seed_database(data)


if __name__ == "__main__":
    main()
