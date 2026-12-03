"""Тести HTTP-клієнта: підміняється requests.get, викликається справжня fetch_response()."""

from unittest.mock import Mock

import pytest
import requests

from labs.lab04 import api_client

URL = "https://services.nvd.nist.gov/rest/json/cves/2.0"
CVE_ID = "CVE-2099-10001"
FAKE_KEY = "test-key-not-real"


def make_response(status_code: int = 200, payload=None) -> Mock:
    response = Mock(spec=requests.Response)
    response.status_code = status_code
    response.headers = {"Content-Type": "application/json; charset=utf-8"}
    response.json.return_value = payload
    return response


def install_get(monkeypatch, **kwargs) -> Mock:
    fake_get = Mock(**kwargs)
    monkeypatch.setattr(api_client.requests, "get", fake_get)
    return fake_get


def test_fetch_uses_expected_request(monkeypatch):
    payload = {"startIndex": 0, "totalResults": 0, "vulnerabilities": []}
    response = make_response(payload=payload)
    fake_get = install_get(monkeypatch, return_value=response)

    assert api_client.fetch_response(CVE_ID) == payload
    fake_get.assert_called_once_with(
        URL,
        params={"cveId": CVE_ID},
        headers={"Accept": "application/json"},
        timeout=(3.05, 10),
        allow_redirects=False,
    )
    response.raise_for_status.assert_called_once_with()


def test_fetch_sends_api_key_header(monkeypatch):
    monkeypatch.setenv("NVD_API_KEY", f"  {FAKE_KEY}  ")
    fake_get = install_get(monkeypatch, return_value=make_response(payload={}))

    api_client.fetch_response(CVE_ID)
    kwargs = fake_get.call_args.kwargs
    assert kwargs["headers"] == {"Accept": "application/json", "apiKey": FAKE_KEY}
    assert kwargs["params"] == {"cveId": CVE_ID}  # ключ не потрапляє в URL


def test_headers_without_key():
    assert api_client.build_headers() == {"Accept": "application/json"}


@pytest.mark.parametrize("value", ["", "   "])
def test_headers_with_blank_key(monkeypatch, value):
    monkeypatch.setenv("NVD_API_KEY", value)
    assert api_client.build_headers() == {"Accept": "application/json"}


def test_headers_read_key_at_call_time(monkeypatch):
    assert "apiKey" not in api_client.build_headers()
    monkeypatch.setenv("NVD_API_KEY", FAKE_KEY)
    assert api_client.build_headers()["apiKey"] == FAKE_KEY


@pytest.mark.parametrize(
    "error", [requests.exceptions.ConnectionError(), requests.exceptions.Timeout()]
)
def test_network_errors_propagate(monkeypatch, error):
    install_get(monkeypatch, side_effect=error)
    with pytest.raises(type(error)):
        api_client.fetch_response(CVE_ID)


def test_http_error_propagates(monkeypatch):
    response = make_response(status_code=500)
    response.raise_for_status.side_effect = requests.exceptions.HTTPError(
        "500 Server Error", response=response
    )
    install_get(monkeypatch, return_value=response)
    with pytest.raises(requests.exceptions.HTTPError) as info:
        api_client.fetch_response(CVE_ID)
    assert info.value.response.status_code == 500
    response.json.assert_not_called()


@pytest.mark.parametrize("status", [204, 301])
def test_unexpected_status_raises(monkeypatch, status):
    install_get(monkeypatch, return_value=make_response(status_code=status, payload={}))
    with pytest.raises(api_client.UnexpectedStatusError) as info:
        api_client.fetch_response(CVE_ID)
    assert info.value.status_code == status


def test_invalid_json_propagates(monkeypatch):
    response = make_response()
    response.json.side_effect = requests.exceptions.JSONDecodeError(
        "Invalid JSON", "{", 1
    )
    install_get(monkeypatch, return_value=response)
    with pytest.raises(requests.exceptions.JSONDecodeError):
        api_client.fetch_response(CVE_ID)
