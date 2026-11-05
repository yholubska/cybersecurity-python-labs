"""FastAPI-застосунок: облік часу відновлення сервісів."""

import logging
import sqlite3
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from labs.lab03 import config
from labs.lab03.database import initialize_database
from labs.lab03.repository import ConflictError, NotFoundError
from labs.lab03.routers import categories, records
from labs.lab03.schemas import StudentRead
from shared import student

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    """Створити відсутні таблиці під час запуску."""
    initialize_database()
    yield


app = FastAPI(
    title=config.APP_TITLE,
    description=config.APP_DESCRIPTION,
    lifespan=lifespan,
)
app.include_router(categories.router)
app.include_router(records.router)


@app.exception_handler(NotFoundError)
async def not_found_handler(_request: Request, error: NotFoundError) -> JSONResponse:
    """Перетворити NotFoundError на HTTP 404."""
    return JSONResponse(status_code=404, content={"detail": str(error)})


@app.exception_handler(ConflictError)
async def conflict_handler(_request: Request, error: ConflictError) -> JSONResponse:
    """Перетворити ConflictError на HTTP 409."""
    return JSONResponse(status_code=409, content={"detail": str(error)})


@app.exception_handler(sqlite3.Error)
async def database_error_handler(
    _request: Request, error: sqlite3.Error
) -> JSONResponse:
    """Записати технічну помилку в журнал і повернути зрозуміле повідомлення."""
    logger.error("Помилка бази даних: %s", error)
    return JSONResponse(
        status_code=500,
        content={"detail": "Внутрішня помилка роботи з базою даних"},
    )


@app.get("/ping", summary="Перевірка доступності API")
def ping() -> dict[str, str]:
    """Повернути статус сервісу."""
    return {"status": "ok"}


@app.get("/student", response_model=StudentRead, summary="Дані студента")
def get_student() -> dict[str, str | int]:
    """Повернути ПІБ, групу та номер варіанта."""
    return {
        "student_name": student.STUDENT_NAME,
        "group_name": student.GROUP_NAME,
        "variant_number": student.VARIANT_NUMBER,
    }
