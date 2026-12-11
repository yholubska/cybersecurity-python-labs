"""CLI лабораторної роботи №5: HTML-сторінки -> аналітичний звіт.

Запуск з кореня репозиторію:
    python -m labs.lab05.main --input-dir labs/lab05/data/variant_08 \
        --output-dir labs/lab05/results/run_08
"""

import argparse
import json
import sys
from pathlib import Path

from labs.lab05 import analysis
from labs.lab05.parsing import PageStructureError, load_raw_table
from shared.student import VARIANT_NUMBER

EXIT_OK = 0
EXIT_ERROR = 1
EXIT_USAGE_ERROR = 2

VARIANT_SETTINGS = {
    8: {
        "subject": "Спортивні тренування",
        "unit": "тренування",
        "x": "Тривалість, хв",
        "y": "Витрати енергії, ккал",
        "threshold": 500,
    },
}

OUTPUT_FILES = ("clean.csv", "rejected.csv", "group_summary.csv", "summary.json")


def _parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="python -m labs.lab05.main",
        description="Розбір двох HTML-сторінок, очищення даних і аналітичний звіт.",
    )
    parser.add_argument(
        "--input-dir",
        required=True,
        type=Path,
        help="каталог із page_1.html і page_2.html",
    )
    parser.add_argument(
        "--output-dir",
        required=True,
        type=Path,
        help="новий або порожній каталог для результатів",
    )
    return parser.parse_args(argv)


def _error(message: str) -> None:
    print(f"Помилка: {message}", file=sys.stderr)


def _check_output_dir(path: Path) -> str | None:
    """Повертає текст помилки, якщо каталог результатів не можна використати."""
    if not path.exists():
        return None
    if not path.is_dir():
        return f"{path} існує і не є каталогом"
    if any(path.iterdir()):
        return f"каталог {path} непорожній; виберіть новий або порожній каталог"
    return None


def write_outputs(
    output_dir: Path, frames: dict, summary: dict[str, object]
) -> list[Path]:
    """Створює каталог і записує три CSV та summary.json; повертає шляхи файлів."""
    output_dir.mkdir(parents=True, exist_ok=True)
    text = json.dumps(summary, ensure_ascii=False, indent=2, allow_nan=False)
    written = []
    for name, frame in frames.items():
        path = output_dir / name
        frame.to_csv(path, index=False, encoding="utf-8")
        written.append(path)
    path = output_dir / "summary.json"
    path.write_text(text + "\n", encoding="utf-8")
    written.append(path)
    return written


def main(argv: list[str] | None = None) -> int:
    """Точка входу CLI; повертає код завершення 0, 1 або 2."""
    settings = VARIANT_SETTINGS.get(VARIANT_NUMBER)
    if settings is None:
        _error(f"для варіанта {VARIANT_NUMBER!r} немає налаштувань")
        return EXIT_USAGE_ERROR

    args = _parse_args(argv)
    output_problem = _check_output_dir(args.output_dir)
    if output_problem:
        _error(f"{output_problem}. Попередні результати не перезаписано.")
        return EXIT_ERROR

    try:
        raw = load_raw_table(args.input_dir)
    except FileNotFoundError as error:
        _error(f"файл не знайдено: {error.filename}")
        return EXIT_ERROR
    except UnicodeDecodeError:
        _error(f"вхідний файл у {args.input_dir} не є коректним UTF-8")
        return EXIT_ERROR
    except PageStructureError as error:
        _error(f"неправильна структура сторінки: {error}")
        return EXIT_ERROR
    except OSError as error:
        _error(f"не вдалося прочитати {error.filename}: {error.strerror}")
        return EXIT_ERROR

    threshold = settings["threshold"]
    try:
        result = analysis.clean_records(raw)
        if result.clean.empty:
            _error(f"після очищення не залишилося придатних рядків ({args.input_dir})")
            return EXIT_ERROR
        group_summary = analysis.summarize_groups(result.clean, threshold)
        numbers = analysis.numpy_summary(result.clean)
        correlation = analysis.correlations(result.clean)
        summary = analysis.build_summary(
            VARIANT_NUMBER, threshold, result.quality, numbers, correlation
        )
        frames = analysis.to_csv_frames(result, group_summary)
        json.dumps(summary, allow_nan=False)
    except (analysis.CalculationError, ValueError) as error:
        _error(f"помилка обчислення: {error}")
        return EXIT_ERROR

    try:
        write_outputs(args.output_dir, frames, summary)
    except OSError as error:
        _error(
            f"не вдалося записати результати до {args.output_dir} "
            f"({error.strerror or error}); результат неповний"
        )
        return EXIT_ERROR

    quality = result.quality
    print(
        f"Варіант {VARIANT_NUMBER} ({settings['subject']}), поріг y >= {threshold}.\n"
        f"Карток: {quality['raw_count']}, відхилено: {quality['rejected_count']}, "
        f"повторів: {quality['duplicate_count']}, чистих: {quality['clean_count']}, "
        f"пропусків y: {quality['missing_y_count']}.\n"
        f"Результати записано до {args.output_dir}: {', '.join(OUTPUT_FILES)}"
    )
    return EXIT_OK


if __name__ == "__main__":
    raise SystemExit(main())
