# Model errors and retries

Text requests use the existing GLM model. A provider outage never changes the model, upgrades a plan, or saves a meal automatically.

## Direct chat actions

The **Today's menu**, **Swap today's dinner**, and **Swap tomorrow's lunch** buttons call `POST /api/chat/actions` without GLM. They stay available during model cooldowns, except while another chat turn is pending. The request accepts `action` (`summary_today`, `replace_dinner_today`, or `replace_lunch_tomorrow`), `version`, optional `conversation_id`, and optional IANA `timezone`. Dates are resolved by the server clock in that timezone. Arbitrary text, recipe IDs, and constraints are rejected by this endpoint.

These actions share the existing conversation history, version checks, meal-replacement search and assessment. A replacement remains a proposal until the user confirms it. A missing plan, unavailable alternative or conflict is reported without changing the saved menu. Responses identify `execution: "direct"` and `model: null`.

Typed messages still use `POST /api/chat` and GLM, even if their wording resembles a shortcut. A failed model request is never silently simplified or executed as another action: the UI retains the editable draft and offers explicit quick actions and a link to manual meal selection. A new shortcut clears an older retry action because its conversation version may now be stale. It does not reset the model cooldown.

## Response contract

Every HTTP response includes a server-generated `X-Request-ID`. Model errors retain the human-readable `detail` and add `error_code`, `retryable`, `retry_after` (seconds or null), and `request_id`.

| Error | HTTP | Handling |
| --- | --- | --- |
| `model_rate_limited` | 429 | Temporary provider throttling; honor `Retry-After` and retry after the displayed cooldown. |
| `assistant_busy` / `assistant_rate_limited` | 429 | Shared demo concurrency or request gate; manual tools remain available. |
| `model_quota_exhausted` | 503 | Provider usage quota reached; no automatic retry or assumed reset time. |
| `model_billing` / `model_auth` | 503 | Demo owner must check the account or key; no automatic retry. |
| `model_provider_rejected` | 503 | Unrecognized or nontransient provider rejection; inspect the logged business code. |
| `model_timeout` / `model_invalid_output` / `model_unavailable` | 503 | Distinct explanatory message; no automatic POST replay. |

In typed chat, an intent the model returns as prose or invalid JSON is not an error: the turn becomes a `clarify` reply that names the supported requests, sets `intent_unreadable: true` and changes nothing. One JSON object surrounded by prose is still accepted after schema validation. Only the latest four history messages are sent to the model; the stored conversation is unchanged. The `model_intent_unreadable` log event records the model name only.

Existing 401 login, 409 version conflict and 422 input-validation behavior is unchanged. Clients should read the error category rather than treating every 503 as a busy model. The browser never receives the provider key or raw provider error body.

## Retry policy

- Only provider 429 codes `1302`, `1303` (legacy frequency limit) and `1305` are retried, with at most three HTTP attempts per model call. Defaults are 5 and 10 seconds plus up to one second of jitter. A valid numeric or HTTP-date `Retry-After` takes precedence.
- A requested delay above 20 seconds is returned to the client instead of holding the request open. Repeated transient failure starts a cooldown of at least 30 seconds, or the longer provider delay (bounded to 24 hours). This is a retry window, not a promise that the provider will have recovered.
- During cooldown, further text calls on that app instance do not call BigModel. The shared-demo semaphore continues to limit concurrent AI requests to one. These controls are process-local; keep the existing single-worker deployment. Other apps sharing the same key can still consume its quota.
- Quota, balance, authentication and unknown codes never trigger automatic retries. A timeout or lost response is not automatically replayed because the server may already have processed the request.
- Mobile chat shows a countdown and keeps the failed message's original date, meal and conversation version. After cooldown, **Retry message** submits it once on user action. A version conflict requires refreshing/reviewing the current state. Successful requests clear the retry action. Manual swapping remains available through Today.

Code meanings follow the [BigModel error documentation](https://docs.bigmodel.cn/cn/faq/api-code). The provider does not guarantee a fixed recovery time.

## Photo recognition

Photo recognition uses the configured GLM vision model. It makes at most two upstream attempts: one automatic retry for transient 429 codes `1302`, `1303`, or `1305`. The default wait is 5 seconds plus jitter. A valid `Retry-After` takes precedence; waits above 10 seconds are returned to the browser instead of holding the request open. Repeated throttling starts a process-local cooldown of at least 30 seconds. Authentication, quota, billing, unknown rejections and timeouts are not automatically replayed.

The app reuses one vision client with a nonblocking request slot. Its cooldown prevents additional vision calls during the waiting window; the existing shared-demo AI gate remains in effect. These controls cannot guarantee provider availability.

The mobile browser retains one prepared photo in tab memory after failure. It displays the error reference, gates **Retry photo** with a countdown, and offers manual entry, another photo or discard. Retry reuses the same prepared image. Success, manual entry, discard, choosing another photo or reloading clears that retry state. Existing image preparation resizes to a maximum 1600-pixel edge, encodes JPEG and removes metadata. No recognized amount is automatically accepted: users must confirm quantities before saving inventory.

Vision failures use the same structured error fields as text errors, with `vision_*` categories. The safe log events `vision_upstream_error`, `vision_retry` and `vision_request_failed` expose status, numeric provider code, attempt and request reference without photo contents or credentials.

## Diagnosing a failure on Render

Ask for the error reference displayed in chat, then search the service's application logs for that `request_id`. `model_upstream_error` contains the provider HTTP status, numeric business code and attempt; `model_retry` records the wait; `model_request_failed` contains the final category. `model_request_blocked` identifies the application's own request gate. Timeout and malformed-response events are separate.

Diagnostics intentionally exclude prompts, user messages, photos, authorization headers, keys and raw model/provider bodies. Only allow-listed metadata and server-generated identifiers are logged. Records from before this change contain only an access status and cannot establish the original provider error.

## Verification

Run `python -m pytest -q` and `node --test tests/*.test.cjs`. Regression cases cover transient exhaustion/recovery, server cooldown, numeric and HTTP-date Retry-After, malformed headers, quota/billing/auth failures, secret-safe logging, unchanged saved plans, duplicate-click prevention and original-payload retry. Provider responses and waits in these cases are simulated; they do not consume live quota.
