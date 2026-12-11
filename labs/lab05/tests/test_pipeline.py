"""Тести парсингу, очищення, зведень, кореляції та запуску CLI."""

import json
import math
from pathlib import Path

import pandas as pd
import pytest

from labs.lab05 import analysis, main
from labs.lab05.parsing import PageStructureError, parse_page

DATA_DIR = Path(__file__).resolve().parent.parent / "data" / "variant_08"


def card(
    record_id="T-001", date="2026-10-19", group="group-1", x=" 10 ", y=" 25,50 "
) -> str:
    y_element = "" if y is None else f'<span class="y">{y}</span>'
    return (
        f'<article class="measurement" data-id="{record_id}">'
        f"<h2>Спостереження <span>1</span></h2>"
        f'<time datetime="{date}">Дата: {date}</time>'
        f'<span class="group"> {group} </span>'
        f'<span class="x">{x}</span>'
        f"{y_element}"
        f"</article>"
    )


def page(*cards: str) -> str:
    return (
        "<html><body>"
        '<aside><span class="y">999999</span>Це не запис.</aside>'
        '<article class="measurement" data-id="OUT-1"><span class="x">1</span></article>'
        f'<main id="measurements">{"".join(cards)}</main>'
        "</body></html>"
    )


def raw_table(*records: dict) -> pd.DataFrame:
    rows = []
    for index, record in enumerate(records, start=1):
        row = {
            "source_file": "page_1.html",
            "card_index": index,
            "record_id": f"T-{index:03d}",
            "observed_at": "2026-10-19",
            "group": "group-1",
            "x": "1",
            "y": "1",
        }
        row.update(record)
        rows.append(row)
    return pd.DataFrame(rows)


# --- Розбір HTML ---------------------------------------------------------------


def test_card_inside_container_is_parsed_and_outside_is_skipped():
    records = parse_page(page(card()), "page_1.html")

    assert records == [
        {
            "source_file": "page_1.html",
            "card_index": 1,
            "record_id": "T-001",
            "observed_at": "2026-10-19",
            "group": "group-1",
            "x": "10",
            "y": "25,50",
        }
    ]


def test_missing_y_element_gives_empty_string():
    records = parse_page(page(card(y=None)), "page_2.html")
    assert records[0]["y"] == ""


def test_page_without_container_is_structure_error():
    with pytest.raises(PageStructureError):
        parse_page("<html><body><p>немає даних</p></body></html>", "page_1.html")


def test_container_without_cards_is_structure_error():
    with pytest.raises(PageStructureError):
        parse_page('<main id="measurements"><p>порожньо</p></main>', "page_1.html")


# --- Очищення ------------------------------------------------------------------


def test_decimal_comma_is_converted_to_number():
    result = analysis.clean_records(raw_table({"x": " 2,5 ", "y": "12.75"}))
    assert result.clean.loc[0, "x"] == pytest.approx(2.5)
    assert result.clean.loc[0, "y"] == pytest.approx(12.75)


def test_missing_y_is_kept_and_wrong_y_is_rejected():
    raw = raw_table({"y": ""}, {"y": "—"}, {"y": "abc"}, {"y": "0"})
    result = analysis.clean_records(raw)

    assert list(result.clean["record_id"]) == ["T-001", "T-002", "T-004"]
    assert result.clean["y"].isna().tolist() == [True, True, False]
    assert result.clean.loc[2, "y"] == 0
    assert list(result.rejected["record_id"]) == ["T-003"]
    assert "y" in result.rejected.loc[0, "reason"]
    assert result.quality["missing_y_count"] == 2


@pytest.mark.parametrize(
    "field, value",
    [
        ("record_id", "  "),
        ("observed_at", "2026-02-30"),
        ("observed_at", "2026-1-05"),
        ("group", "group-5"),
        ("x", ""),
        ("x", "-1"),
        ("x", "nan"),
        ("x", "inf"),
        ("y", "-3,5"),
    ],
)
def test_invalid_required_fields_are_rejected(field, value):
    result = analysis.clean_records(raw_table({field: value}))

    assert result.clean.empty
    assert result.quality["rejected_count"] == 1
    assert result.rejected.loc[0, "reason"] != ""


def test_empty_rejected_table_keeps_headers():
    result = analysis.clean_records(raw_table({}))
    assert result.rejected.empty
    assert list(result.rejected.columns)[-1] == "reason"


def test_duplicate_id_keeps_first_valid_record():
    raw = raw_table(
        {"record_id": "D-1", "y": "10"},
        {"record_id": "D-1", "y": "abc"},
        {"record_id": "D-1", "y": "20", "source_file": "page_2.html"},
        {"record_id": "D-2", "y": "30"},
    )
    result = analysis.clean_records(raw)

    assert list(result.clean["record_id"]) == ["D-1", "D-2"]
    assert result.clean.loc[0, "y"] == 10
    assert result.clean.loc[0, "card_index"] == 1
    assert result.quality == {
        "raw_count": 4,
        "rejected_count": 1,
        "duplicate_count": 1,
        "clean_count": 2,
        "missing_y_count": 0,
    }


# --- Контрольний приклад із розділу 6.2 ----------------------------------------


@pytest.fixture
def control_result():
    raw = raw_table({"x": "1", "y": "10"}, {"x": "2", "y": ""}, {"x": "3", "y": "30"})
    return analysis.clean_records(raw)


def test_control_group_summary(control_result):
    summary = analysis.summarize_groups(control_result.clean, threshold=30)

    assert summary.to_dict("records") == [
        {
            "group": "group-1",
            "rows": 3,
            "known_y": 2,
            "missing_y": 1,
            "mean_y": pytest.approx(20.0),
            "median_y": pytest.approx(20.0),
            "above_count": 1,
        }
    ]


def test_control_numpy_and_correlation(control_result):
    numbers = analysis.numpy_summary(control_result.clean)
    correlation = analysis.correlations(control_result.clean)
    summary = analysis.build_summary(
        1, 30, control_result.quality, numbers, correlation
    )

    assert summary == {
        "variant": 1,
        "threshold": 30,
        "quality": {
            "raw_count": 3,
            "rejected_count": 0,
            "duplicate_count": 0,
            "clean_count": 3,
            "missing_y_count": 1,
        },
        "numpy_summary": {"mean_y": pytest.approx(20.0), "std_y": pytest.approx(10.0)},
        "correlation": {
            "overall": {"pairs": 2, "r": None, "status": "insufficient_data"},
            "by_group": {
                "group-1": {"pairs": 2, "r": None, "status": "insufficient_data"}
            },
        },
    }
    json.dumps(summary, allow_nan=False)


def test_group_without_known_y_has_empty_mean_and_zero_above():
    result = analysis.clean_records(raw_table({"y": ""}, {"y": "—"}))
    summary = analysis.summarize_groups(result.clean, threshold=1)

    assert math.isnan(summary.loc[0, "mean_y"])
    assert math.isnan(summary.loc[0, "median_y"])
    assert summary.loc[0, "above_count"] == 0
    assert analysis.numpy_summary(result.clean) == {"mean_y": None, "std_y": None}


@pytest.mark.parametrize("y, expected", [("499,99", 0), ("500", 1), ("500,01", 1)])
def test_threshold_is_inclusive(y, expected):
    result = analysis.clean_records(raw_table({"y": y}))
    summary = analysis.summarize_groups(result.clean, threshold=500)
    assert summary.loc[0, "above_count"] == expected


# --- Кореляція -----------------------------------------------------------------


def test_reverse_pairs_give_negative_one():
    x = pd.Series([1.0, 2.0, 3.0])
    y = pd.Series([3.0, 2.0, 1.0])

    result = analysis.correlate(x, y)

    assert result["status"] == "ok"
    assert result["pairs"] == 3
    assert result["r"] == pytest.approx(-1.0)


def test_constant_column_gives_constant_input():
    x = pd.Series([100.0, 100.0, 100.0, 100.0])
    y = pd.Series([1.0, 2.0, 3.0, 4.0])
    assert analysis.correlate(x, y) == {
        "pairs": 4,
        "r": None,
        "status": "constant_input",
    }


def test_pairs_are_taken_from_same_rows():
    x = pd.Series([1.0, None, 3.0, 4.0])
    y = pd.Series([2.0, 5.0, None, 8.0])
    assert analysis.correlate(x, y)["pairs"] == 2


# --- Запуск CLI на даних варіанта ----------------------------------------------


def test_full_run_on_variant_data(tmp_path, capsys):
    output_dir = tmp_path / "run"

    code = main.main(["--input-dir", str(DATA_DIR), "--output-dir", str(output_dir)])

    assert code == 0
    assert sorted(p.name for p in output_dir.iterdir()) == sorted(main.OUTPUT_FILES)
    summary = json.loads((output_dir / "summary.json").read_text(encoding="utf-8"))
    assert summary["variant"] == 8
    assert summary["threshold"] == 500
    assert summary["quality"] == {
        "raw_count": 40,
        "rejected_count": 4,
        "duplicate_count": 2,
        "clean_count": 34,
        "missing_y_count": 2,
    }
    assert summary["correlation"]["overall"]["pairs"] == 32
    assert summary["correlation"]["by_group"]["group-4"]["status"] == "constant_input"

    groups = pd.read_csv(output_dir / "group_summary.csv")
    assert groups["rows"].tolist() == [9, 9, 8, 8]
    assert groups["known_y"].tolist() == [8, 8, 8, 8]

    clean = pd.read_csv(output_dir / "clean.csv")
    assert clean["y"].isna().sum() == 2
    assert "Результати записано" in capsys.readouterr().out


def test_non_empty_output_dir_is_not_overwritten(tmp_path, capsys):
    marker = tmp_path / "old.txt"
    marker.write_text("попередній результат", encoding="utf-8")

    code = main.main(["--input-dir", str(DATA_DIR), "--output-dir", str(tmp_path)])

    assert code != 0
    assert marker.read_text(encoding="utf-8") == "попередній результат"
    assert not (tmp_path / "summary.json").exists()
    assert "непорожній" in capsys.readouterr().err


def test_missing_input_file_fails_without_output(tmp_path, capsys):
    input_dir = tmp_path / "input"
    input_dir.mkdir()
    (input_dir / "page_1.html").write_text(page(card()), encoding="utf-8")
    output_dir = tmp_path / "out"

    code = main.main(["--input-dir", str(input_dir), "--output-dir", str(output_dir)])

    assert code != 0
    assert not output_dir.exists()
    assert "page_2.html" in capsys.readouterr().err


def test_invalid_utf8_fails(tmp_path, capsys):
    input_dir = tmp_path / "input"
    input_dir.mkdir()
    (input_dir / "page_1.html").write_bytes(b"\xff\xfe\x00broken")
    (input_dir / "page_2.html").write_text(page(card()), encoding="utf-8")

    code = main.main(
        ["--input-dir", str(input_dir), "--output-dir", str(tmp_path / "o")]
    )

    assert code != 0
    assert "UTF-8" in capsys.readouterr().err


def test_no_valid_rows_fails(tmp_path, capsys):
    input_dir = tmp_path / "input"
    input_dir.mkdir()
    for name in ("page_1.html", "page_2.html"):
        (input_dir / name).write_text(page(card(x="-5")), encoding="utf-8")

    code = main.main(
        ["--input-dir", str(input_dir), "--output-dir", str(tmp_path / "o")]
    )

    assert code != 0
    assert "придатних" in capsys.readouterr().err
