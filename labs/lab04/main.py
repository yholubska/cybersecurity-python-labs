"""CLI лабораторної роботи №4: перегляд запису CVE з NVD і звіт за варіантом.

Запуск з кореня репозиторію:
    python -m labs.lab04.main --cve CVE-2099-10001 --input labs/lab04/data/nvd_sample.json
    python -m labs.lab04.main --cve CVE-2021-44228
"""

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

import requests

from labs.lab04 import analysis, api_client
from shared.student import VARIANT_NUMBER

CVE_PATTERN = re.compile(r"CVE-[0-9]{4}-[0-9]{4,}")
MAX_VARIANT = 15

EXIT_OK = 0
EXIT_DATA_ERROR = 1
EXIT_USAGE_ERROR = 2


def _cve_id(value: str) -> str:
    """Тип аргументу --cve: повний збіг із шаблоном, з урахуванням регістру."""
    if not CVE_PATTERN.fullmatch(value):
        raise argparse.ArgumentTypeError(
            f"неправильний ідентифікатор {value!r}; очікується CVE-РРРР-NNNN"
        )
    return value


def _parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="python -m labs.lab04.main",
        description="Звіт про вразливість із NVD CVE API 2.0 за правилом варіанта.",
    )
    parser.add_argument("--cve", required=True, type=_cve_id, help="ідентифікатор CVE")
    parser.add_argument(
        "--input", type=Path, help="локальний JSON-файл відповіді NVD (без мережі)"
    )
    return parser.parse_args(argv)


def _is_valid_variant(value: Any) -> bool:
    return (
        isinstance(value, int)
        and not isinstance(value, bool)
        and 1 <= value <= MAX_VARIANT
    )


def _error(message: str) -> None:
    print(f"Помилка: {message}", file=sys.stderr)


def load_response(path: Path) -> Any:
    """Читає локальну відповідь NVD як UTF-8 JSON.

    Піднімає OSError (файл недоступний) або ValueError (не UTF-8 чи не JSON).
    """
    with Path(path).open(encoding="utf-8") as file:
        return json.load(file)


def _obtain_payload(args: argparse.Namespace) -> tuple[bool, Any]:
    """Повертає (успіх, відповідь) з файла або з мережі; за помилки її вже виведено."""
    if args.input is not None:
        try:
            return True, load_response(args.input)
        except OSError as error:
            _error(
                f"не вдалося прочитати файл {args.input}: {error.strerror or 'помилка вводу-виводу'}"
            )
        except ValueError:
            _error(f"файл {args.input} не містить коректного UTF-8 JSON")
        return False, None

    try:
        return True, api_client.fetch_response(args.cve)
    except requests.exceptions.Timeout:
        _error("перевищено час очікування відповіді NVD")
    except requests.exceptions.ConnectionError:
        _error("не вдалося з'єднатися з NVD")
    except requests.exceptions.HTTPError as error:
        status = (
            error.response.status_code if error.response is not None else "невідомий"
        )
        _error(f"NVD повернув HTTP-помилку (статус {status})")
    except api_client.UnexpectedStatusError as error:
        _error(f"NVD повернув неочікуваний статус {error.status_code}")
    except requests.exceptions.JSONDecodeError:
        _error("відповідь NVD не є коректним JSON")
    except requests.exceptions.RequestException:
        _error("мережева помилка під час запиту до NVD")
    return False, None


def main(argv: list[str] | None = None) -> int:
    """Точка входу CLI; повертає код завершення 0, 1 або 2."""
    if not _is_valid_variant(VARIANT_NUMBER):
        _error(
            f"номер варіанта в shared/student.py має бути цілим від 1 до {MAX_VARIANT}"
        )
        return EXIT_USAGE_ERROR

    args = _parse_args(argv)
    ok, payload = _obtain_payload(args)
    if not ok:
        return EXIT_DATA_ERROR

    try:
        record = analysis.extract_record(payload, args.cve)
        report = analysis.build_report(record, args.cve, VARIANT_NUMBER)
    except ValueError as error:
        _error(f"некоректна структура даних: {error}")
        return EXIT_DATA_ERROR

    print(json.dumps(report, ensure_ascii=False, indent=2))
    return EXIT_OK


if __name__ == "__main__":
    raise SystemExit(main())
