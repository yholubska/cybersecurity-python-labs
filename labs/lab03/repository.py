"""Параметризовані SQL-запити до бази даних."""

import sqlite3
from contextlib import closing
from typing import Any

from labs.lab03.database import get_connection

RECORD_SELECT = (
    "SELECT r.id, r.code, r.title, r.category_id,"
    " c.name AS category_name, r.value, r.status"
    " FROM records AS r JOIN categories AS c ON c.id = r.category_id"
)
INSERT_RECORD = (
    "INSERT INTO records (code, title, category_id, value, status)"
    " VALUES (?, ?, ?, ?, ?)"
)


class NotFoundError(Exception):
    """Запис або категорія не існують."""


class ConflictError(Exception):
    """Дублікат унікального значення або порушення зв’язку."""


def _open() -> sqlite3.Connection:
    """Відкрити з’єднання, яке повертає рядки як словники."""
    connection = get_connection()
    connection.row_factory = sqlite3.Row
    return connection


def _category_exists(connection: sqlite3.Connection, category_id: int) -> bool:
    row = connection.execute(
        "SELECT 1 FROM categories WHERE id = ?", (category_id,)
    ).fetchone()
    return row is not None


def _fetch_record(connection: sqlite3.Connection, record_id: int) -> dict[str, Any]:
    row = connection.execute(RECORD_SELECT + " WHERE r.id = ?", (record_id,)).fetchone()
    if row is None:
        raise NotFoundError("Запис не знайдено")
    return dict(row)


def _params(data: dict[str, Any]) -> tuple[Any, ...]:
    return (
        data["code"],
        data["title"],
        data["category_id"],
        data["value"],
        data["status"],
    )


def create_category(name: str) -> dict[str, Any]:
    """Створити категорію."""
    with closing(_open()) as connection:
        try:
            with connection:
                cursor = connection.execute(
                    "INSERT INTO categories (name) VALUES (?)", (name,)
                )
        except sqlite3.IntegrityError as error:
            raise ConflictError("Категорія з такою назвою вже існує") from error
        return {"id": cursor.lastrowid, "name": name}


def list_categories() -> list[dict[str, Any]]:
    """Повернути категорії за зростанням id."""
    with closing(_open()) as connection:
        rows = connection.execute(
            "SELECT id, name FROM categories ORDER BY id ASC"
        ).fetchall()
        return [dict(row) for row in rows]


def delete_category(category_id: int) -> None:
    """Видалити порожню категорію."""
    with closing(_open()) as connection:
        if not _category_exists(connection, category_id):
            raise NotFoundError("Категорію не знайдено")
        try:
            with connection:
                connection.execute(
                    "DELETE FROM categories WHERE id = ?", (category_id,)
                )
        except sqlite3.IntegrityError as error:
            raise ConflictError("Категорія містить записи") from error


def create_record(data: dict[str, Any]) -> dict[str, Any]:
    """Додати запис."""
    with closing(_open()) as connection:
        if not _category_exists(connection, data["category_id"]):
            raise NotFoundError("Категорію не знайдено")
        try:
            with connection:
                cursor = connection.execute(INSERT_RECORD, _params(data))
        except sqlite3.IntegrityError as error:
            raise ConflictError("Запис з таким code вже існує") from error
        return _fetch_record(connection, cursor.lastrowid)


def get_record(record_id: int) -> dict[str, Any]:
    """Отримати запис за id."""
    with closing(_open()) as connection:
        return _fetch_record(connection, record_id)


def list_records(
    category_id: int | None = None,
    status: str | None = None,
    min_value: float | None = None,
    q: str | None = None,
    limit: int = 20,
    offset: int = 0,
) -> list[dict[str, Any]]:
    """Повернути записи з фільтрами та поділом на сторінки."""
    conditions: list[str] = []
    params: list[Any] = []
    if category_id is not None:
        conditions.append("r.category_id = ?")
        params.append(category_id)
    if status is not None:
        conditions.append("r.status = ?")
        params.append(status)
    if min_value is not None:
        conditions.append("r.value >= ?")
        params.append(min_value)
    if q is not None:
        conditions.append("instr(r.title, ?) > 0")
        params.append(q)
    query = RECORD_SELECT
    if conditions:
        query += " WHERE " + " AND ".join(conditions)
    query += " ORDER BY r.id ASC LIMIT ? OFFSET ?"
    params.extend([limit, offset])
    with closing(_open()) as connection:
        rows = connection.execute(query, params).fetchall()
        return [dict(row) for row in rows]


def replace_record(record_id: int, data: dict[str, Any]) -> dict[str, Any]:
    """Повністю замінити змінювані поля запису."""
    with closing(_open()) as connection:
        _fetch_record(connection, record_id)
        if not _category_exists(connection, data["category_id"]):
            raise NotFoundError("Категорію не знайдено")
        try:
            with connection:
                connection.execute(
                    "UPDATE records SET code = ?, title = ?, category_id = ?,"
                    " value = ?, status = ? WHERE id = ?",
                    (*_params(data), record_id),
                )
        except sqlite3.IntegrityError as error:
            raise ConflictError("Запис з таким code вже існує") from error
        return _fetch_record(connection, record_id)


def delete_record(record_id: int) -> None:
    """Видалити запис."""
    with closing(_open()) as connection, connection:
        cursor = connection.execute("DELETE FROM records WHERE id = ?", (record_id,))
        if cursor.rowcount == 0:
            raise NotFoundError("Запис не знайдено")


def create_records_bulk(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Додати пакет записів в одній транзакції."""
    codes = [item["code"] for item in items]
    if len(set(codes)) != len(codes):
        raise ConflictError("У пакеті є повторювані code")
    with closing(_open()) as connection:
        for category_id in {item["category_id"] for item in items}:
            if not _category_exists(connection, category_id):
                raise NotFoundError("Категорію не знайдено")
        new_ids: list[int] = []
        try:
            with connection:
                for item in items:
                    cursor = connection.execute(INSERT_RECORD, _params(item))
                    new_ids.append(cursor.lastrowid)
        except sqlite3.IntegrityError as error:
            raise ConflictError("Запис з таким code вже існує") from error
        return [_fetch_record(connection, new_id) for new_id in new_ids]
