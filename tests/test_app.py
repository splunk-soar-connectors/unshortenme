# Copyright (c) 2026 Splunk Inc.
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.
import json
from collections.abc import Callable

import httpx2
import pytest
from soar_sdk.exceptions import ActionFailure

from src.actions.lookup_url import LookupUrlParams
from src.app import app
from src.asset import Asset
from src.helper import make_request


type MockHTTP = Callable[[Callable[[httpx2.Request], httpx2.Response]], None]


@pytest.fixture
def mock_http(monkeypatch: pytest.MonkeyPatch) -> MockHTTP:
    client_cls = httpx2.Client

    def install(handler: Callable[[httpx2.Request], httpx2.Response]) -> None:
        def make_client(**kwargs: object) -> httpx2.Client:
            return client_cls(transport=httpx2.MockTransport(handler), **kwargs)

        monkeypatch.setattr(httpx2, "Client", make_client)

    return install


@pytest.mark.parametrize(
    "content_type", ["application/json", "text/html; charset=utf-8"]
)
def test_make_request_returns_json(mock_http: MockHTTP, content_type: str) -> None:
    expected = {"resolved_url": "https://example.com", "usage_count": 1}
    mock_http(
        lambda request: httpx2.Response(
            200, headers={"Content-Type": content_type}, json=expected
        )
    )

    assert make_request("example.com") == expected


@pytest.mark.parametrize(
    "content_type", ["application/json", "text/html; charset=utf-8"]
)
def test_make_request_raises_for_api_error(
    mock_http: MockHTTP, content_type: str
) -> None:
    mock_http(
        lambda request: httpx2.Response(
            200,
            headers={"Content-Type": content_type},
            json={"error": "Invalid Short URL"},
        )
    )

    with pytest.raises(ActionFailure, match="API returned error: Invalid Short URL"):
        make_request("invalid")


@pytest.mark.parametrize("payload", [None, [], ["error"], "error", 42, True])
def test_make_request_rejects_non_object_json(
    mock_http: MockHTTP, payload: object
) -> None:
    mock_http(
        lambda request: httpx2.Response(
            200,
            headers={"Content-Type": "application/json"},
            content=json.dumps(payload),
        )
    )

    with pytest.raises(
        ActionFailure, match="Unexpected non-object JSON response from server"
    ):
        make_request("example.com")


@pytest.mark.parametrize(
    "location",
    [
        "/json/next",
        "https://example.org/json/next",
        "http://unshorten.me/json/next",
    ],
)
def test_make_request_does_not_follow_api_redirects(
    mock_http: MockHTTP, location: str
) -> None:
    requests = []

    def respond(request: httpx2.Request) -> httpx2.Response:
        requests.append(request.url)
        return httpx2.Response(302, headers={"Location": location})

    mock_http(respond)

    with pytest.raises(ActionFailure, match="HTTP 302"):
        make_request("example.com")
    assert requests == [httpx2.URL("https://unshorten.me/json/example.com")]


@pytest.mark.parametrize(
    ("status_code", "content_type", "message"),
    [
        (200, "text/html", "Expected JSON from server"),
        (200, "application/json", "Expected JSON from server"),
        (200, "text/plain", "Unexpected response from server"),
        (503, "text/html", "Error response from server"),
        (503, "text/plain", "Error response from server"),
    ],
)
def test_make_request_reports_response_errors_without_the_body(
    mock_http: MockHTTP, status_code: int, content_type: str, message: str
) -> None:
    mock_http(
        lambda request: httpx2.Response(
            status_code,
            headers={"Content-Type": content_type},
            content=b"<p>Service unavailable</p>",
        )
    )

    with pytest.raises(ActionFailure) as caught:
        make_request("example.com")

    assert caught.value.message == f"{message} (HTTP {status_code})"


@pytest.mark.parametrize(
    ("payload", "expected_message"),
    [
        ({"error": "Invalid URL", "success": False}, "API returned error: Invalid URL"),
        ({"error": {"detail": "Internal vendor details"}}, "API returned an error."),
        (None, "Error connecting to the url"),
    ],
)
def test_registered_lookup_reports_sdk_failure_message(
    monkeypatch: pytest.MonkeyPatch,
    mock_http: MockHTTP,
    payload: dict | None,
    expected_message: str,
) -> None:
    url = "https://example.com/path?a=1&b=2"

    def respond(request: httpx2.Request) -> httpx2.Response:
        if payload is None:
            raise httpx2.ConnectTimeout("Connection timed out", request=request)
        return httpx2.Response(200, json=payload)

    mock_http(respond)
    results = []
    monkeypatch.setattr(app.actions_manager, "add_result", results.append)
    action = app.actions_manager.get_action("unshorten_url")
    assert action is not None

    assert action(LookupUrlParams(url=url), asset=Asset()) is False

    (result,) = results
    assert result.get_status() is False
    assert not result.get_param()
    assert result.get_message().startswith(
        f"Action failure in lookup url: {expected_message}"
    )
    assert not result.get_data()
    assert not result.get_summary()


def test_registered_lookup_keeps_typed_success_output(
    monkeypatch: pytest.MonkeyPatch, mock_http: MockHTTP
) -> None:
    url = "https://example.com/path?a=1&b=2"

    def respond(request: httpx2.Request) -> httpx2.Response:
        assert request.url.raw_path == b"/json/example.com%2Fpath%3Fa%3D1%26b%3D2"
        return httpx2.Response(
            200, json={"resolved_url": "https://example.com/", "usage_count": 1}
        )

    mock_http(respond)
    results = []
    monkeypatch.setattr(app.actions_manager, "add_result", results.append)
    action = app.actions_manager.get_action("unshorten_url")
    assert action is not None

    assert action(LookupUrlParams(url=url), asset=Asset()) is True

    (result,) = results
    (row,) = result.get_data()
    assert result.get_param() == {"url": url}
    assert row["resolved_url"] == "https://example.com/"
    assert row["usage_count"] == "1"
    assert result.get_summary() == {"resolved_url": row["resolved_url"]}
