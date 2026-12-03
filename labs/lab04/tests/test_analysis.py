"""Модульні тести перевірки даних і правила варіанта 8 (score >= 9.0, scope == CHANGED)."""

import copy

import pytest

from labs.lab04.analysis import build_report, extract_record
from labs.lab04.tests.conftest import CVE_ID, cvss

VARIANT = 8


def report_for(payload: dict) -> dict:
    return build_report(extract_record(payload, CVE_ID), CVE_ID, VARIANT)


def make_metric(source: str, metric_type: str, score: float, scope: str) -> dict:
    return {
        "source": source,
        "type": metric_type,
        "cvssData": {
            "version": "3.1",
            "vectorString": "CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:C/C:H/I:H/A:H",
            "baseScore": score,
            "scope": scope,
        },
    }


def test_sample_gives_other_for_variant_8(payload):
    report = report_for(payload)
    assert report == {
        "cve_id": CVE_ID,
        "variant": 8,
        "description": "Synthetic vulnerability for offline API testing.",
        "vuln_status": "Analyzed",
        "cvss_version": "3.1",
        "score": 9.8,
        "score_source": "nvd@nist.gov",
        "vector": "CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H",
        "rule": {"threshold": 9.0, "field": "scope", "expected": "CHANGED"},
        "observed": "UNCHANGED",
        "decision": "other",
    }


@pytest.mark.parametrize(
    "score, expected",
    [
        (8.9, "other"),  # нижче порога
        (9.0, "review"),  # рівно на порозі
        (9.1, "review"),  # вище порога
        (10, "review"),  # ціле число на верхній межі
    ],
)
def test_threshold_with_changed_scope(payload, score, expected):
    data = cvss(payload)
    data["scope"] = "CHANGED"
    data["baseScore"] = score
    assert report_for(payload)["decision"] == expected


def test_unchanged_scope_with_high_score_is_other(payload):
    cvss(payload)["baseScore"] = 10.0
    report = report_for(payload)
    assert report["decision"] == "other"
    assert report["observed"] == "UNCHANGED"


def test_not_found_keeps_only_request_fields():
    report = report_for({"vulnerabilities": []})
    assert report == {
        "cve_id": CVE_ID,
        "variant": 8,
        "description": None,
        "vuln_status": None,
        "cvss_version": None,
        "score": None,
        "score_source": None,
        "vector": None,
        "rule": {"threshold": 9.0, "field": "scope", "expected": "CHANGED"},
        "observed": None,
        "decision": "not_found",
    }


def test_rejected_ignores_high_score(payload):
    cve = payload["vulnerabilities"][0]["cve"]
    cve["vulnStatus"] = "Rejected"
    cvss(payload)["scope"] = "CHANGED"
    report = report_for(payload)
    assert report["decision"] == "rejected"
    assert report["vuln_status"] == "Rejected"
    assert report["description"] == "Synthetic vulnerability for offline API testing."
    assert report["score"] is None
    assert report["observed"] is None


def test_missing_status_gives_insufficient_data_without_scores(payload):
    del payload["vulnerabilities"][0]["cve"]["vulnStatus"]
    report = report_for(payload)
    assert report["decision"] == "insufficient_data"
    assert report["vuln_status"] is None
    assert report["score"] is None
    assert report["description"] is not None


@pytest.mark.parametrize("how", ["no_metrics", "no_v31", "empty_v31"])
def test_missing_score_gives_insufficient_data(payload, how):
    cve = payload["vulnerabilities"][0]["cve"]
    if how == "no_metrics":
        del cve["metrics"]
    elif how == "no_v31":
        cve["metrics"] = {"cvssMetricV2": []}
    else:
        cve["metrics"]["cvssMetricV31"] = []
    report = report_for(payload)
    assert report["decision"] == "insufficient_data"
    assert report["score"] is None
    assert report["vuln_status"] == "Analyzed"


def test_missing_variant_field_gives_insufficient_data(payload):
    del cvss(payload)["scope"]
    report = report_for(payload)
    assert report["decision"] == "insufficient_data"
    assert report["observed"] is None
    assert report["score"] == 9.8


@pytest.mark.parametrize("bad_scope", [None, "changed", "PARTIAL", 1])
def test_invalid_variant_field_raises(payload, bad_scope):
    cvss(payload)["scope"] = bad_scope
    record = extract_record(payload, CVE_ID)
    with pytest.raises(ValueError):
        build_report(record, CVE_ID, VARIANT)


@pytest.mark.parametrize(
    "bad_score", ["9.8", True, None, float("nan"), float("inf"), -0.1, 10.1]
)
def test_invalid_base_score_raises(payload, bad_score):
    cvss(payload)["baseScore"] = bad_score
    with pytest.raises(ValueError):
        extract_record(payload, CVE_ID)


@pytest.mark.parametrize(
    "mutate",
    [
        lambda p: p.update(vulnerabilities=None),
        lambda p: p.pop("vulnerabilities"),
        lambda p: p["vulnerabilities"].append(copy.deepcopy(p["vulnerabilities"][0])),
        lambda p: p["vulnerabilities"][0].update(cve="text"),
        lambda p: p["vulnerabilities"][0]["cve"].update(id="CVE-2099-99999"),
        lambda p: p["vulnerabilities"][0]["cve"].update(vulnStatus=""),
        lambda p: p["vulnerabilities"][0]["cve"].update(metrics=None),
        lambda p: p["vulnerabilities"][0]["cve"]["metrics"].update(cvssMetricV31=None),
        lambda p: p["vulnerabilities"][0]["cve"]["metrics"].update(cvssMetricV31=["x"]),
        lambda p: p["vulnerabilities"][0]["cve"]["metrics"]["cvssMetricV31"][0].update(
            cvssData=None
        ),
        lambda p: cvss(p).update(version="3.0"),
        lambda p: cvss(p).update(vectorString=""),
        lambda p: p["vulnerabilities"][0]["cve"].update(descriptions="text"),
    ],
    ids=[
        "vulnerabilities-null",
        "vulnerabilities-missing",
        "two-records",
        "cve-not-object",
        "id-mismatch",
        "empty-status",
        "metrics-null",
        "v31-null",
        "v31-item-not-object",
        "cvssdata-null",
        "wrong-version",
        "empty-vector",
        "descriptions-not-list",
    ],
)
def test_invalid_structure_raises(payload, mutate):
    mutate(payload)
    with pytest.raises(ValueError):
        extract_record(payload, CVE_ID)


def test_payload_is_not_a_dict_raises():
    with pytest.raises(ValueError):
        extract_record([], CVE_ID)


def test_primary_has_priority_over_earlier_secondary(payload):
    payload["vulnerabilities"][0]["cve"]["metrics"]["cvssMetricV31"] = [
        make_metric("secondary@example.invalid", "Secondary", 5.0, "UNCHANGED"),
        make_metric("primary@example.invalid", "Primary", 9.5, "CHANGED"),
    ]
    report = report_for(payload)
    assert report["score_source"] == "primary@example.invalid"
    assert report["score"] == 9.5
    assert report["decision"] == "review"


def test_first_metric_is_used_without_primary(payload):
    payload["vulnerabilities"][0]["cve"]["metrics"]["cvssMetricV31"] = [
        make_metric("first@example.invalid", "Secondary", 9.2, "CHANGED"),
        make_metric("second@example.invalid", "Secondary", 3.0, "UNCHANGED"),
    ]
    report = report_for(payload)
    assert report["score_source"] == "first@example.invalid"
    assert report["score"] == 9.2
    assert report["decision"] == "review"


def test_optional_fields_absent_become_none(payload):
    data = cvss(payload)
    del data["version"]
    del data["vectorString"]
    del payload["vulnerabilities"][0]["cve"]["metrics"]["cvssMetricV31"][0]["source"]
    report = report_for(payload)
    assert report["cvss_version"] is None
    assert report["vector"] is None
    assert report["score_source"] is None
    assert report["decision"] == "other"


def test_description_picks_first_non_empty_english(payload):
    payload["vulnerabilities"][0]["cve"]["descriptions"] = [
        {"lang": "es", "value": "Descripción"},
        {"lang": "en", "value": "   "},
        {"lang": "en", "value": "Real text"},
    ]
    assert report_for(payload)["description"] == "Real text"


def test_extract_does_not_modify_payload(payload):
    original = copy.deepcopy(payload)
    record = extract_record(payload, CVE_ID)
    build_report(record, CVE_ID, VARIANT)
    assert payload == original


@pytest.mark.parametrize("bad_variant", [0, 16, True, "8", 8.0])
def test_build_report_rejects_bad_variant(bad_variant):
    with pytest.raises(ValueError):
        build_report(None, CVE_ID, bad_variant)
