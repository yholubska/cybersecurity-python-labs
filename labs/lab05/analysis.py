"""Очищення первинної таблиці, групові зведення, NumPy та кореляція."""

import math
from dataclasses import dataclass

import numpy as np
import pandas as pd
from scipy import stats

from labs.lab05.parsing import RAW_COLUMNS

VALID_GROUPS = ("group-1", "group-2", "group-3", "group-4")
MISSING_Y_MARKERS = ("", "—")
DATE_PATTERN = r"\d{4}-\d{2}-\d{2}"
NUMBER_PATTERN = r"\d+(?:[.,]\d+)?"
MIN_PAIRS = 3

CLEAN_COLUMNS = [
    "source_file",
    "card_index",
    "record_id",
    "observed_at",
    "group",
    "x",
    "y",
]
SUMMARY_COLUMNS = [
    "group",
    "rows",
    "known_y",
    "missing_y",
    "mean_y",
    "median_y",
    "above_count",
]

STATUS_OK = "ok"
STATUS_INSUFFICIENT = "insufficient_data"
STATUS_CONSTANT = "constant_input"


class CalculationError(ValueError):
    """Обчислення дало NaN або нескінченність там, де очікується число."""


@dataclass
class CleaningResult:
    clean: pd.DataFrame
    rejected: pd.DataFrame
    quality: dict[str, int]


def _to_number(text: pd.Series) -> pd.Series:
    """Перетворює рядки з десятковою комою або крапкою на числа (інакше NaN)."""
    return pd.to_numeric(text.str.replace(",", ".", regex=False), errors="coerce")


def _set_reason(reason: pd.Series, mask: pd.Series, message) -> None:
    """Записує причину лише тим рядкам, які ще не мають причини."""
    target = mask & (reason == "")
    if callable(message):
        reason.loc[target] = message(target)
    else:
        reason.loc[target] = message


def clean_records(raw: pd.DataFrame) -> CleaningResult:
    """Застосовує правила очищення в заданому порядку.

    1) обов'язкові поля record_id, observed_at, group;
    2) x та відомий y — скінченні невід'ємні числа, y може бути пропущений;
    3) непридатні рядки переходять до таблиці відхилень із причиною;
    4) серед придатних рядків видаляються повтори record_id (лишається перша поява).
    """
    table = raw.reindex(columns=RAW_COLUMNS).copy()
    for column in ("record_id", "observed_at", "group", "x", "y"):
        table[column] = table[column].fillna("").astype(str).str.strip()

    reason = pd.Series("", index=table.index, dtype=object)

    _set_reason(reason, table["record_id"] == "", "порожній record_id")

    dates = pd.to_datetime(table["observed_at"], format="%Y-%m-%d", errors="coerce")
    bad_date = ~table["observed_at"].str.fullmatch(DATE_PATTERN) | dates.isna()
    _set_reason(
        reason,
        bad_date,
        lambda m: "неправильна дата observed_at: '" + table.loc[m, "observed_at"] + "'",
    )

    _set_reason(
        reason,
        ~table["group"].isin(VALID_GROUPS),
        lambda m: "невідома група: '" + table.loc[m, "group"] + "'",
    )

    x_values = _to_number(table["x"])
    _set_reason(reason, table["x"] == "", "відсутнє значення x")
    bad_x = ~table["x"].str.fullmatch(NUMBER_PATTERN) | ~np.isfinite(x_values)
    _set_reason(
        reason,
        bad_x,
        lambda m: "x не є невід'ємним числом: '" + table.loc[m, "x"] + "'",
    )

    y_missing = table["y"].isin(MISSING_Y_MARKERS)
    y_values = _to_number(table["y"]).where(~y_missing)
    bad_y = ~y_missing & (
        ~table["y"].str.fullmatch(NUMBER_PATTERN) | ~np.isfinite(y_values)
    )
    _set_reason(
        reason,
        bad_y,
        lambda m: "y не є невід'ємним числом: '" + table.loc[m, "y"] + "'",
    )

    is_rejected = reason != ""
    rejected = table.loc[is_rejected, RAW_COLUMNS].copy()
    rejected["reason"] = reason[is_rejected]

    valid = table.loc[~is_rejected].copy()
    valid["observed_at"] = dates[~is_rejected]
    valid["x"] = x_values[~is_rejected].astype(float)
    valid["y"] = y_values[~is_rejected].astype(float)

    duplicated = valid.duplicated(subset="record_id", keep="first")
    clean = valid.loc[~duplicated, CLEAN_COLUMNS].reset_index(drop=True)

    quality = {
        "raw_count": len(table),
        "rejected_count": int(is_rejected.sum()),
        "duplicate_count": int(duplicated.sum()),
        "clean_count": len(clean),
        "missing_y_count": int(clean["y"].isna().sum()),
    }
    lost = (
        quality["rejected_count"] + quality["duplicate_count"] + quality["clean_count"]
    )
    if quality["raw_count"] != lost:
        raise CalculationError(
            "кількість рядків не збігається: "
            f"raw_count={quality['raw_count']}, сума категорій={lost}"
        )

    return CleaningResult(
        clean=clean, rejected=rejected.reset_index(drop=True), quality=quality
    )


def summarize_groups(clean: pd.DataFrame, threshold: float) -> pd.DataFrame:
    """Зведення по групах: кількості, середнє, медіана та записи з y >= threshold."""
    if clean.empty:
        return pd.DataFrame(columns=SUMMARY_COLUMNS)

    summary = (
        clean.groupby("group")
        .agg(
            rows=("y", "size"),
            known_y=("y", "count"),
            mean_y=("y", "mean"),
            median_y=("y", "median"),
            above_count=("y", lambda values: int((values >= threshold).sum())),
        )
        .reset_index()
    )
    summary["missing_y"] = summary["rows"] - summary["known_y"]
    summary = summary.sort_values("group").reset_index(drop=True)
    return summary[SUMMARY_COLUMNS]


def numpy_summary(clean: pd.DataFrame) -> dict[str, float | None]:
    """Середнє та стандартне відхилення (ddof=0) усіх відомих y.

    Якщо відомих y немає, обидва значення None.
    """
    values = clean["y"].dropna().to_numpy(dtype=float)
    if values.size == 0:
        return {"mean_y": None, "std_y": None}
    if not np.all(np.isfinite(values)):
        raise CalculationError("масив y містить нескінченні значення")

    mean_y = float(np.mean(values))
    std_y = float(np.std(values, ddof=0))
    if not (math.isfinite(mean_y) and math.isfinite(std_y)):
        raise CalculationError("середнє або стандартне відхилення не є скінченним")
    return {"mean_y": mean_y, "std_y": std_y}


def correlate(x: pd.Series, y: pd.Series) -> dict[str, object]:
    """Коефіцієнт Пірсона для повних пар (x, y) з тих самих рядків."""
    complete = x.notna() & y.notna()
    x_values = x[complete].to_numpy(dtype=float)
    y_values = y[complete].to_numpy(dtype=float)
    pairs = int(complete.sum())

    if pairs < MIN_PAIRS:
        return {"pairs": pairs, "r": None, "status": STATUS_INSUFFICIENT}
    if np.ptp(x_values) == 0 or np.ptp(y_values) == 0:
        return {"pairs": pairs, "r": None, "status": STATUS_CONSTANT}

    r = float(stats.pearsonr(x_values, y_values).statistic)
    if not math.isfinite(r):
        raise CalculationError(f"коефіцієнт кореляції не є скінченним ({pairs} пар)")
    return {"pairs": pairs, "r": r, "status": STATUS_OK}


def correlations(clean: pd.DataFrame) -> dict[str, object]:
    """Кореляція для всього чистого набору та окремо для кожної групи."""
    by_group = {
        str(group): correlate(part["x"], part["y"])
        for group, part in sorted(clean.groupby("group"), key=lambda item: item[0])
    }
    return {"overall": correlate(clean["x"], clean["y"]), "by_group": by_group}


def build_summary(
    variant: int,
    threshold: float,
    quality: dict[str, int],
    numbers: dict[str, float | None],
    correlation: dict[str, object],
) -> dict[str, object]:
    """Збирає вміст summary.json лише з чисел Python, рядків і None."""
    threshold_value = float(threshold)
    if threshold_value.is_integer():
        threshold_value = int(threshold_value)
    return {
        "variant": int(variant),
        "threshold": threshold_value,
        "quality": {key: int(value) for key, value in quality.items()},
        "numpy_summary": dict(numbers),
        "correlation": correlation,
    }


def to_csv_frames(
    result: CleaningResult, summary: pd.DataFrame
) -> dict[str, pd.DataFrame]:
    """Готує таблиці до запису: дати як YYYY-MM-DD, пропуски як порожні комірки."""
    clean = result.clean.copy()
    clean["observed_at"] = clean["observed_at"].dt.strftime("%Y-%m-%d")
    return {
        "clean.csv": clean,
        "rejected.csv": result.rejected,
        "group_summary.csv": summary,
    }
