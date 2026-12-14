**Unreleased**

* Converted the app to the Splunk SOAR SDK. This version requires SOAR 7.0.0 or later and runs on Python 3.13 or 3.15.
* `lookup url` now exposes the destination at `action_result.summary.resolved_url`. The existing `action_result.data.*.resolved_url` path remains supported.
* Failed lookups report API errors in `action_result.message` instead of `action_result.data.*.error`. Read the submitted URL from the original action input. Unexpected response formats also fail the action.
