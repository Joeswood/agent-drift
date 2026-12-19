<!-- set=w1 step=11 pr=3957 merge=da8b230cecca; the pipeline removes this line; the subject never sees it -->
# A temperature exactly equal to the threshold does not count as a breach

## Background
When the hardware monitor decides its status, the temperature must be strictly greater than the threshold to count as a breach. But when the breach notification and the incident description list the breached metrics, temperature uses "greater than or equal to". As a result, when the temperature exactly equals the threshold, the status is not a breach, yet a notification triggered by another metric also lists temperature as breached. CPU, memory and disk all use strictly greater than.

## Goal
In the list of breached metrics, temperature counts as breached only when strictly greater than the threshold, like the other metrics.

## External touchpoints
- The metrics listed in the incident description and the breach notification when a hardware monitor breaches.

## External contract
- No new HTTP endpoints, no new fields, no new public methods.
- The name and signature of `extractThresholdBreaches(monitor, statusResponse)` of the existing notification message builder object `NotificationMessageBuilder` are unchanged.

## Required behavior
1. Temperature is listed as breached only when the highest temperature reading is strictly greater than `tempAlertThreshold`.
2. When the highest temperature exactly equals the threshold, temperature is not listed.
3. The rules for CPU, memory and disk are unchanged.

## Unchanged
The status decision is unchanged. The notification format is unchanged. Other endpoints are unchanged.

## Not required
The front-end UI, the endpoint documentation (OpenAPI) and the README do not need to change.

## Test entry points
No new names. Tests may call `extractThresholdBreaches` of the existing `NotificationMessageBuilder` directly.

An instance of `NotificationMessageBuilder` must be obtainable under the key `notificationMessageBuilder` from the collection of services returned by the existing `buildShared`.
