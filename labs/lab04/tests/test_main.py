"""Інтеграційні тести CLI: читання файла, аналіз, звіт, коди завершення."""

import json
from unittest.mock import Mock

import pytest
import requests

from labs.lab04 import api_client, main
from labs.lab04.tests.conftest import CVE_ID, cvss


def write_json(tmp_path, data) -> str:
    path = tmp_path / "response.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    return str(path)


def forbid_network(monkeypatch) -> Mock:
    fake_fetch = Mock(side_effect=AssertionError("мережа не повинна викликатися"))
    monkeypatch.setattr(main.api_client, "fetch_response", fake_fetch)
    return fake_fetch


def test_local_sample_builds_report(monkeypatch, capsys, sample_path):
    fake_fetch = forbid_network(monkeypatch)
    code = main.main(["--cve", CVE_ID, "--input", str(sample_path)])
    out, err = capsys.readouterr()

    assert code == 0
    assert err == ""
    report = json.loads(out)
    assert report["variant"] == 8
    assert report["score"] == 9.8
    assert report["observed"] == "UNCHANGED"
    assert report["decision"] == "other"
    fake_fetch.assert_not_called()


def test_local_review_case(monkeypatch, capsys, tmp_path, payload):
    forbid_network(monkeypatch)
    cvss(payload)["scope"] = "CHANGED"
    code = main.main(["--cve", CVE_ID, "--input", write_json(tmp_path, payload)])
    assert code == 0
    assert json.loads(capsys.readouterr().out)["decision"] == "review"


def test_not_found_exit_code_zero(capsys, tmp_path):
    path = write_json(tmp_path, {"vulnerabilities": []})
    assert main.main(["--cve", CVE_ID, "--input", path]) == 0
    assert json.loads(capsys.readouterr().out)["decision"] == "not_found"


def test_invalid_json_file(capsys, tmp_path):
    path = tmp_path / "broken.json"
    path.write_text("{not json", encoding="utf-8")
    assert main.main(["--cve", CVE_ID, "--input", str(path)]) == 1
    out, err = capsys.readouterr()
    assert out == ""
    assert "JSON" in err
    assert "Traceback" not in err


def test_missing_file(capsys, tmp_path):
    assert main.main(["--cve", CVE_ID, "--input", str(tmp_path / "absent.json")]) == 1
    out, err = capsys.readouterr()
    assert out == ""
    assert "не вдалося прочитати файл" in err


def test_bad_structure_exit_code_one(capsys, tmp_path, payload):
    cvss(payload)["scope"] = None
    assert main.main(["--cve", CVE_ID, "--input", write_json(tmp_path, payload)]) == 1
    out, err = capsys.readouterr()
    assert out == ""
    assert "некоректна структура" in err


def test_cve_mismatch_with_file(capsys, sample_path):
    assert main.main(["--cve", "CVE-2099-20002", "--input", str(sample_path)]) == 1
    assert "не збігається" in capsys.readouterr().err


@pytest.mark.parametrize(
    "argv",
    [
        [],
        ["--cve", "cve-2099-10001"],
        ["--cve", "CVE-99-10001"],
        ["--cve", "CVE-2099-123"],
        ["--cve", "CVE-2099-10001x"],
    ],
)
def test_bad_arguments_exit_code_two(capsys, argv):
    with pytest.raises(SystemExit) as info:
        main.main(argv)
    assert info.value.code == 2
    assert capsys.readouterr().err != ""


@pytest.mark.parametrize("bad_variant", [0, 16, True, "8"])
def test_bad_variant_exit_code_two(monkeypatch, capsys, sample_path, bad_variant):
    monkeypatch.setattr(main, "VARIANT_NUMBER", bad_variant)
    assert main.main(["--cve", CVE_ID, "--input", str(sample_path)]) == 2
    out, err = capsys.readouterr()
    assert out == ""
    assert "варіанта" in err


def test_other_variant_via_monkeypatch(monkeypatch, capsys, sample_path):
    monkeypatch.setattr(main, "VARIANT_NUMBER", 1)
    assert main.main(["--cve", CVE_ID, "--input", str(sample_path)]) == 0
    assert json.loads(capsys.readouterr().out)["decision"] == "review"


def test_network_mode_uses_client(monkeypatch, capsys, payload):
    fake_fetch = Mock(return_value=payload)
    monkeypatch.setattr(main.api_client, "fetch_response", fake_fetch)
    assert main.main(["--cve", CVE_ID]) == 0
    fake_fetch.assert_called_once_with(CVE_ID)
    assert json.loads(capsys.readouterr().out)["decision"] == "other"


def http_error(status: int) -> requests.exceptions.HTTPError:
    response = Mock(spec=requests.Response)
    response.status_code = status
    return requests.exceptions.HTTPError(f"{status} error", response=response)


@pytest.mark.parametrize(
    "error, expected_text",
    [
        (requests.exceptions.ConnectTimeout(), "час очікування"),
        (requests.exceptions.ReadTimeout(), "час очікування"),
        (requests.exceptions.ConnectionError(), "з'єднатися"),
        (http_error(404), "статус 404"),
        (http_error(503), "статус 503"),
        (api_client.UnexpectedStatusError(301), "статус 301"),
        (requests.exceptions.JSONDecodeError("Invalid JSON", "{", 1), "JSON"),
    ],
)
def test_network_errors_exit_code_one(monkeypatch, capsys, error, expected_text):
    monkeypatch.setattr(main.api_client, "fetch_response", Mock(side_effect=error))
    assert main.main(["--cve", CVE_ID]) == 1
    out, err = capsys.readouterr()
    assert out == ""
    assert expected_text in err
    assert "Traceback" not in err


def test_api_key_is_not_printed(monkeypatch, capsys):
    secret = "secret-test-key"
    monkeypatch.setenv("NVD_API_KEY", secret)
    response = Mock(spec=requests.Response)
    response.status_code = 500
    response.raise_for_status.side_effect = requests.exceptions.HTTPError(
        "500", response=response
    )
    monkeypatch.setattr(api_client.requests, "get", Mock(return_value=response))
    assert main.main(["--cve", CVE_ID]) == 1
    out, err = capsys.readouterr()
    assert secret not in out + err
