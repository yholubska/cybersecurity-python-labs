# Лабораторна робота №4. Інтеграція з NVD API та тестування pytest

Варіант 8: **зміна меж впливу** (scope).

Консольна утиліта шукає запис CVE у NVD CVE API 2.0 (або читає збережену відповідь із файла),
перевіряє структуру відповіді, вибирає оцінку CVSS v3.1 і формує JSON-звіт за правилом варіанта.

## Правило варіанта 8

```
score >= 9.0  і  cvssData.scope == "CHANGED"   ->  decision = "review"
```

Обидва значення беруться з однієї вибраної оцінки v3.1: перша з `type="Primary"`,
а якщо такої немає, то перша в списку `metrics.cvssMetricV31`.

`scope` показує, чи виходить вплив вразливості за межі повноважень уразливого компонента
(`CHANGED`), чи залишається в них (`UNCHANGED`).

Стани `decision` (перевіряються в цьому порядку):

| Умова | decision |
|---|---|
| Запис не знайдено | `not_found` |
| `vulnStatus` = `Rejected` | `rejected` |
| Немає статусу, немає оцінки v3.1 або немає поля `scope` | `insufficient_data` |
| `score >= 9.0` і `scope == "CHANGED"` | `review` |
| Даних достатньо, але умова не виконується | `other` |

`other` та `insufficient_data` **не означають**, що вразливість безпечна.

## Структура

- `main.py`: аргументи CLI, виклик функцій, повідомлення та коди завершення;
- `api_client.py`: заголовки (`build_headers`) і один GET-запит (`fetch_response`);
- `analysis.py`: перевірка відповіді (`extract_record`) і правило варіанта (`build_report`);
- `data/nvd_sample.json`: синтетична відповідь NVD для запуску без мережі (CVE-2099-10001);
- `tests/`: тести аналізу, клієнта та CLI (`conftest.py` забороняє реальні запити).

## Встановлення

Усі команди виконуються з кореня репозиторію.

```
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

## Запуск

Локальний режим (без мережі):

```
python -m labs.lab04.main --cve CVE-2099-10001 --input labs/lab04/data/nvd_sample.json
```

Запит до NVD (лише поодинокі ручні запити):

```
python -m labs.lab04.main --cve CVE-2021-44228
```

Ключ NVD API необов'язковий. Якщо задано змінну середовища `NVD_API_KEY`, ключ передається
в заголовку `apiKey` (не в URL). Ключ не зберігається у файлах проєкту.

Коди завершення: `0` — звіт сформовано (зокрема `not_found`, `insufficient_data`);
`1` — помилка мережі, HTTP, читання файла чи структури даних; `2` — неправильні аргументи
або номер варіанта.

## Формат звіту

```json
{
  "cve_id": "CVE-2099-10001",
  "variant": 8,
  "description": "Synthetic vulnerability for offline API testing.",
  "vuln_status": "Analyzed",
  "cvss_version": "3.1",
  "score": 9.8,
  "score_source": "nvd@nist.gov",
  "vector": "CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H",
  "rule": {"threshold": 9.0, "field": "scope", "expected": "CHANGED"},
  "observed": "UNCHANGED",
  "decision": "other"
}
```

Для синтетичного файла варіант 8 дає `other`: оцінка 9.8 вища за поріг, але `scope = UNCHANGED`.

## Тести та стиль

```
python -m pytest labs/lab04/tests -q
ruff check labs/lab04
ruff format --check labs/lab04
```

Тест на межі порога (`test_threshold_with_changed_scope`) перевіряє оцінки 8.9, 9.0, 9.1 і 10
за `scope = CHANGED`. Якщо в правилі замінити `>=` на `>`, падає випадок `9.0`.
