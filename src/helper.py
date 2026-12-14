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
from typing import Any

import httpx2
from soar_sdk.exceptions import ActionFailure

UNSHORTEN_ME_BASE_URL = "https://unshorten.me/json/"
MAX_ERROR_BODY_LENGTH = 16_384
MAX_ERROR_EXCERPT_LENGTH = 240


def _error_excerpt(text: str) -> str:
    excerpt = " ".join(text[:MAX_ERROR_BODY_LENGTH].split())
    if len(excerpt) > MAX_ERROR_EXCERPT_LENGTH:
        return f"{excerpt[:MAX_ERROR_EXCERPT_LENGTH].rstrip()}…"
    return excerpt


def make_request(endpoint: str) -> dict[str, Any]:
    url = f"{UNSHORTEN_ME_BASE_URL}{endpoint}"
    try:
        with httpx2.Client(timeout=30, follow_redirects=False) as client:
            response = client.get(url)
        response.raise_for_status()
    except httpx2.HTTPStatusError as e:
        raise ActionFailure(
            f"Error response from server (HTTP {e.response.status_code})"
        ) from e
    except httpx2.InvalidURL as e:
        raise ActionFailure("The API request URL was invalid.") from e
    except httpx2.RequestError as e:
        raise ActionFailure(f"Error connecting to the url ({url})") from e

    content_type = response.headers.get("content-type", "").lower()
    # The legacy /json/ endpoint serves JSON with a text/html content type.
    if "html" not in content_type and "json" not in content_type:
        raise ActionFailure(
            f"Unexpected response from server (HTTP {response.status_code})"
        )

    try:
        data = response.json()
    except ValueError as e:
        raise ActionFailure(
            f"Expected JSON from server (HTTP {response.status_code})"
        ) from e

    if not isinstance(data, dict):
        raise ActionFailure(
            f"Unexpected non-object JSON response from server (type: {type(data).__name__})"
        )

    if "error" in data:
        error = data["error"]
        reason = _error_excerpt(error) if isinstance(error, str) else ""
        raise ActionFailure(
            f"API returned error: {reason}" if reason else "API returned an error."
        )

    return data
