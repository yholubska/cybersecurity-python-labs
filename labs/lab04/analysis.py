"""Перевірка відповіді NVD та застосування правила варіанта.

Функції модуля працюють лише з переданими аргументами: не читають файлів,
змінних середовища чи часу, не виконують HTTP-запитів, нічого не друкують
і не змінюють отриманий payload. Порушення контракту даних — ValueError.
"""

import copy
import math
from typing import Any

# Номер варіанта -> (поріг T, поле cvssData, очікуване значення).
VARIANT_RULES: dict[int, tuple[float, str, str]] = {
    1: (7.0, "attackVector", "NETWORK"),
    2: (8.0, "attackComplexity", "LOW"),
    3: (7.0, "privilegesRequired", "NONE"),
    4: (8.0, "userInteraction", "NONE"),
    5: (7.0, "confidentialityImpact", "HIGH"),
    6: (7.0, "integrityImpact", "HIGH"),
    7: (7.0, "availabilityImpact", "HIGH"),
    8: (9.0, "scope", "CHANGED"),
    9: (5.0, "attackVector", "LOCAL"),
    10: (6.0, "privilegesRequired", "LOW"),
    11: (6.0, "userInteraction", "REQUIRED"),
    12: (6.0, "confidentialityImpact", "LOW"),
    13: (6.0, "integrityImpact", "LOW"),
    14: (6.0, "availabilityImpact", "LOW"),
    15: (8.0, "attackComplexity", "HIGH"),
}

# Допустимі значення полів cvssData (CVSS v3.1).
ALLOWED_VALUES: dict[str, frozenset[str]] = {
    "attackVector": frozenset({"NETWORK", "ADJACENT_NETWORK", "LOCAL", "PHYSICAL"}),
    "attackComplexity": frozenset({"LOW", "HIGH"}),
    "privilegesRequired": frozenset({"NONE", "LOW", "HIGH"}),
    "userInteraction": frozenset({"NONE", "REQUIRED"}),
    "scope": frozenset({"UNCHANGED", "CHANGED"}),
    "confidentialityImpact": frozenset({"NONE", "LOW", "HIGH"}),
    "integrityImpact": frozenset({"NONE", "LOW", "HIGH"}),
    "availabilityImpact": frozenset({"NONE", "LOW", "HIGH"}),
}

REJECTED_STATUS = "Rejected"


class DataContractError(ValueError):
    """Відповідь NVD порушує очікуваний контракт даних."""


def _optional_string(container: dict[str, Any], key: str, where: str) -> str | None:
    """Відсутнє поле -> None; наявне має бути непорожнім рядком."""
    if key not in container:
        return None
    value = container[key]
    if not isinstance(value, str) or not value.strip():
        raise DataContractError(f"{where}.{key} має бути непорожнім рядком")
    return value


def _is_valid_score(value: Any) -> bool:
    """Скінченне число 0–10, не bool."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    return math.isfinite(value) and 0 <= value <= 10


def _pick_description(cve: dict[str, Any]) -> str | None:
    """Перший непорожній англійський опис або None."""
    if "descriptions" not in cve:
        return None
    descriptions = cve["descriptions"]
    if not isinstance(descriptions, list):
        raise DataContractError("cve.descriptions має бути списком")
    chosen = None
    for item in descriptions:
        if not isinstance(item, dict):
            raise DataContractError("елементи cve.descriptions мають бути об'єктами")
        lang, value = item.get("lang"), item.get("value")
        if not isinstance(lang, str) or not isinstance(value, str):
            raise DataContractError(
                "lang і value в cve.descriptions мають бути рядками"
            )
        if chosen is None and lang == "en" and value.strip():
            chosen = value
    return chosen


def _select_metric(cve: dict[str, Any]) -> dict[str, Any] | None:
    """Вибирає оцінку CVSS v3.1: перша Primary, інакше перша; None — оцінки немає."""
    if "metrics" not in cve:
        return None
    metrics = cve["metrics"]
    if not isinstance(metrics, dict):
        raise DataContractError("cve.metrics має бути об'єктом")
    if "cvssMetricV31" not in metrics:
        return None
    items = metrics["cvssMetricV31"]
    if not isinstance(items, list):
        raise DataContractError("metrics.cvssMetricV31 має бути списком")
    if not items:
        return None
    for item in items:
        if not isinstance(item, dict):
            raise DataContractError("елементи cvssMetricV31 мають бути об'єктами")
    for item in items:
        if item.get("type") == "Primary":
            return item
    return items[0]


def extract_record(payload: Any, cve_id: str) -> dict[str, Any] | None:
    """Перевіряє відповідь NVD і повертає внутрішній запис або None (не знайдено).

    Формат запису (словник):
        cve_id        — ідентифікатор із відповіді (збігається із запитаним);
        vuln_status   — рядок статусу NVD або None, якщо поле відсутнє;
        description   — перший непорожній англійський опис або None;
        score_analyzed — True, якщо оцінки аналізувалися (статус наявний
                        і не Rejected); інакше поля нижче мають значення None;
        score         — baseScore вибраної оцінки v3.1 або None;
        score_source  — source вибраної оцінки або None;
        cvss_version  — cvssData.version ("3.1") або None;
        vector        — cvssData.vectorString або None;
        cvss_data     — глибока копія cvssData вибраної оцінки або None
                        (з неї build_report бере поле варіанта).
    """
    if not isinstance(payload, dict):
        raise DataContractError("відповідь має бути JSON-об'єктом")
    if "vulnerabilities" not in payload:
        raise DataContractError("у відповіді немає поля vulnerabilities")
    vulnerabilities = payload["vulnerabilities"]
    if not isinstance(vulnerabilities, list):
        raise DataContractError("vulnerabilities має бути списком")
    if len(vulnerabilities) > 1:
        raise DataContractError("для одного CVE очікується не більше одного запису")
    if not vulnerabilities:
        return None

    entry = vulnerabilities[0]
    if not isinstance(entry, dict) or not isinstance(entry.get("cve"), dict):
        raise DataContractError("елемент vulnerabilities має містити об'єкт cve")
    cve = entry["cve"]
    if cve.get("id") != cve_id:
        raise DataContractError("cve.id не збігається із запитаним ідентифікатором")

    record: dict[str, Any] = {
        "cve_id": cve_id,
        "vuln_status": _optional_string(cve, "vulnStatus", "cve"),
        "description": _pick_description(cve),
        "score_analyzed": False,
        "score": None,
        "score_source": None,
        "cvss_version": None,
        "vector": None,
        "cvss_data": None,
    }
    if record["vuln_status"] in (None, REJECTED_STATUS):
        return record

    record["score_analyzed"] = True
    metric = _select_metric(cve)
    if metric is None:
        return record

    cvss_data = metric.get("cvssData")
    if not isinstance(cvss_data, dict):
        raise DataContractError("cvssData вибраної оцінки має бути об'єктом")
    if "baseScore" in cvss_data:
        if not _is_valid_score(cvss_data["baseScore"]):
            raise DataContractError("baseScore має бути скінченним числом від 0 до 10")
        record["score"] = cvss_data["baseScore"]
    version = _optional_string(cvss_data, "version", "cvssData")
    if version is not None and version != "3.1":
        raise DataContractError('cvssData.version має дорівнювати "3.1"')
    record["cvss_version"] = version
    record["vector"] = _optional_string(cvss_data, "vectorString", "cvssData")
    record["score_source"] = _optional_string(metric, "source", "cvssMetricV31")
    record["cvss_data"] = copy.deepcopy(cvss_data)
    return record


def build_report(
    record: dict[str, Any] | None, cve_id: str, variant: int
) -> dict[str, Any]:
    """Застосовує правило варіанта (score >= T і cvssData[field] == expected).

    Повертає словник звіту з усіма ключами формату; decision — один зі станів
    not_found, rejected, insufficient_data, review, other.
    """
    if (
        isinstance(variant, bool)
        or not isinstance(variant, int)
        or variant not in VARIANT_RULES
    ):
        raise DataContractError("номер варіанта має бути цілим числом від 1 до 15")
    threshold, field, expected = VARIANT_RULES[variant]
    report: dict[str, Any] = {
        "cve_id": cve_id,
        "variant": variant,
        "description": None,
        "vuln_status": None,
        "cvss_version": None,
        "score": None,
        "score_source": None,
        "vector": None,
        "rule": {"threshold": threshold, "field": field, "expected": expected},
        "observed": None,
        "decision": "not_found",
    }
    if record is None:
        return report

    report["description"] = record["description"]
    report["vuln_status"] = record["vuln_status"]
    if record["vuln_status"] == REJECTED_STATUS:
        report["decision"] = "rejected"
        return report
    if not record["score_analyzed"]:
        report["decision"] = "insufficient_data"
        return report

    for key in ("cvss_version", "score", "score_source", "vector"):
        report[key] = record[key]

    cvss_data = record["cvss_data"]
    observed = None
    if cvss_data is not None and field in cvss_data:
        observed = cvss_data[field]
        if not isinstance(observed, str) or observed not in ALLOWED_VALUES[field]:
            raise DataContractError(f"cvssData.{field} має недопустиме значення")
    report["observed"] = observed

    score = record["score"]
    if score is None or observed is None:
        report["decision"] = "insufficient_data"
    elif score >= threshold and observed == expected:
        report["decision"] = "review"
    else:
        report["decision"] = "other"
    return report
