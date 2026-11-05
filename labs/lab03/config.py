"""Параметри предметної області варіанта 8."""

APP_TITLE = "Облік часу відновлення сервісів"
APP_DESCRIPTION = (
    "Навчальний сервіс обліку вимірювань часу відновлення сервісів. "
    "Категорія визначає сервіс (database, web_service, file_storage), "
    "value містить час відновлення в хвилинах, "
    "status відображає стан перевірки вимірювання."
)
UNIT = "minutes"
THRESHOLD = 60.0
MIN_VALUE = 0.0
BULK_MIN_ITEMS = 1
BULK_MAX_ITEMS = 100
