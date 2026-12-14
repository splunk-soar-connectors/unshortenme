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
from urllib.parse import quote

from soar_sdk.abstract import SOARClient
from soar_sdk.action_results import ActionOutput, OutputField
from soar_sdk.logging import getLogger
from soar_sdk.params import Param, Params

from ..asset import Asset
from ..helper import make_request

logger = getLogger()


class LookupUrlParams(Params):
    url: str = Param(
        description="URL to unshorten",
        primary=True,
        cef_types=["url", "domain"],
        column_name="Short URL",
    )


class LookupUrlOutput(ActionOutput):
    resolved_url: str | None = OutputField(column_name="Resolved URL")
    success: bool | None = None
    usage_count: str | None = None
    requested_url: str | None = OutputField(cef_types=["url"])
    remaining_calls: float | None = OutputField(example_values=[9])


class LookupUrlSummary(ActionOutput):
    resolved_url: str | None = None


def lookup_url(
    params: LookupUrlParams, soar: SOARClient[LookupUrlSummary], asset: Asset
) -> LookupUrlOutput:
    """Get the original URL from a shortened URL."""
    logger.progress("Checking URL")
    scheme, separator, remainder = params.url.partition("://")
    url = remainder if separator and scheme in ("http", "https") else params.url

    data = make_request(quote(url, safe=""))
    if data.get("usage_count") is not None:
        data["usage_count"] = str(data["usage_count"])
    output = LookupUrlOutput(**data)
    soar.set_summary(LookupUrlSummary(resolved_url=output.resolved_url))
    soar.set_message("Successfully unshortened the given URL")
    return output
