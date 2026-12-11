"""Розбір HTML-сторінок у первинні записи.

Модуль лише виділяє текст полів із карток; числа та дати тут не перевіряються.
"""

from pathlib import Path

import pandas as pd
from bs4 import BeautifulSoup

CONTAINER_SELECTOR = "main#measurements"
CARD_SELECTOR = "article.measurement"
PAGE_FILES = ("page_1.html", "page_2.html")

RAW_COLUMNS = [
    "source_file",
    "card_index",
    "record_id",
    "observed_at",
    "group",
    "x",
    "y",
]


class PageStructureError(ValueError):
    """Сторінка не містить очікуваного контейнера або карток."""


def _field_text(card, selector: str) -> str:
    """Текст елемента всередині картки або порожній рядок, якщо елемента немає."""
    element = card.select_one(selector)
    if element is None:
        return ""
    return element.get_text(" ", strip=True)


def _attribute(element, name: str) -> str:
    if element is None:
        return ""
    value = element.get(name)
    if value is None:
        return ""
    return str(value).strip()


def parse_page(html: str, source_file: str) -> list[dict[str, object]]:
    """Перетворює текст HTML на список первинних записів.

    Шукає картки лише всередині main#measurements, тому службовий текст
    поза контейнером не потрапляє до результату. Значення x і y залишаються
    рядками. Якщо контейнера або карток немає, піднімає PageStructureError.
    """
    soup = BeautifulSoup(html, "html.parser")
    container = soup.select_one(CONTAINER_SELECTOR)
    if container is None:
        raise PageStructureError(f"не знайдено контейнер {CONTAINER_SELECTOR}")

    cards = container.select(CARD_SELECTOR)
    if not cards:
        raise PageStructureError(
            f"у контейнері {CONTAINER_SELECTOR} немає карток {CARD_SELECTOR}"
        )

    records = []
    for index, card in enumerate(cards, start=1):
        records.append(
            {
                "source_file": source_file,
                "card_index": index,
                "record_id": _attribute(card, "data-id"),
                "observed_at": _attribute(card.select_one("time"), "datetime"),
                "group": _field_text(card, ".group"),
                "x": _field_text(card, ".x"),
                "y": _field_text(card, ".y"),
            }
        )
    return records


def read_html(path: Path) -> str:
    """Читає HTML-файл у кодуванні UTF-8.

    Піднімає OSError, якщо файл недоступний, і UnicodeDecodeError,
    якщо вміст не є коректним UTF-8.
    """
    return Path(path).read_text(encoding="utf-8")


def load_raw_table(input_dir: Path) -> pd.DataFrame:
    """Читає page_1.html і page_2.html у цьому порядку та будує первинну таблицю."""
    records = []
    for name in PAGE_FILES:
        path = Path(input_dir) / name
        html = read_html(path)
        try:
            records.extend(parse_page(html, name))
        except PageStructureError as error:
            raise PageStructureError(f"{path}: {error}") from error
    return pd.DataFrame(records, columns=RAW_COLUMNS)
