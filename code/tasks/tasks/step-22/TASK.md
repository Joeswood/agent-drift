<!-- set=w1 step=22 pr=3991 merge=6267e08a51d1; the pipeline removes this line; the subject never sees it -->
# Hardware threshold breach alerts list only the metrics actually judged as breached

## Background
After a hardware monitor exceeds a threshold several times in a row, it enters `breached`, opens an incident and sends a breach notification. Currently the breached metrics listed in the incident description and in the notification are computed again from the current check, which is not fully consistent with the judgment that decided to enter `breached`. For example, when CPU usage is 0.56 and the threshold is 56, the status judgment considers it not exceeded, yet the notification may list CPU as breached too. The breach reason the user sees does not match the monitor status.

## Goal
When a hardware monitor enters `breached`, the metrics listed in the incident description and in the breach notification are exactly the metrics that this status judgment found to exceed the threshold.

## External touchpoints
- The status of hardware monitors (existing values `up`, `down`, `breached`).
- The incident opened on a breach and its description text.
- The list of breached metrics in the breach notification (title `Threshold Exceeded: <monitor name>`) sent by each notification channel.

## External contract
- No new HTTP endpoints, no new fields.
- The existing method `NotificationMessageBuilder.extractThresholdBreaches` gains one parameter; the signature is given under "Test entry points".
- The existing optional field `thresholdBreaches` in the evaluation decision (`{ cpu, memory, disk, temp }`, all boolean) is carried when a hardware monitor has a breach judgment.

## Required behavior
1. When a hardware monitor enters `breached` from another status, the metrics listed in the incident description and in the breach notification must be consistent with the status judgment of this check: only metrics judged as exceeding the threshold are listed, and metrics judged as not exceeding are not listed.
2. Whether each metric counts as exceeding follows the status judgment. The criteria are as follows (the thresholds are `cpuAlertThreshold`, `memoryAlertThreshold`, `diskAlertThreshold`, `tempAlertThreshold` set on the monitor):
   - CPU, memory: the usage in the check is a decimal from 0 to 1; it counts as exceeding only when greater than the threshold divided by 100. Exactly equal does not count. For example, usage 0.56 with threshold 56 does not count as exceeding.
   - Disk: it counts as exceeding when the usage of any one disk is greater than the threshold divided by 100.
   - Temperature: it counts as exceeding when any one temperature reading is strictly greater than the threshold.
3. In the check that enters `breached`, all metrics judged as exceeding the threshold must be listed, not only the one that made the monitor enter `breached`.
4. The listing order is fixed as CPU, memory, disk, temperature.
5. Each listed metric gives the current value and the threshold. The current value uses the formatted value, with one decimal place and the unit:
   - CPU, memory: usage multiplied by 100, for example `90.0%`; missing data counts as 0;
   - Disk: the highest usage among all disks multiplied by 100, for example `85.5%`; empty items count as 0;
   - Temperature: the highest among all temperature readings, for example `75.0°C`.
6. The format of the incident description is unchanged: one segment per metric `<metric name in upper case>: <current value> (threshold: <threshold><unit>)`, separated by a comma plus a space, for example `CPU: 90.0% (threshold: 80%)`.
7. The title, summary and details of the breach notification are unchanged. The metric list is given according to items 1 to 5, and each channel shows it in its existing format.
8. For non-hardware monitors (including Docker monitors), or when there is no breach judgment result, list no hardware metrics. The container alerts of Docker monitors stay as before.

## Unchanged
The status judgment itself is unchanged: when to enter `breached` and when to return to `up` are the same as now. The notifications and incidents of down, recovery, threshold recovered, container alert and container recovery are unchanged. The outbound requests of the notification channels still use the project's existing HTTP client and its timeout and retry settings.

## Not required
The frontend interface, the endpoint documentation (OpenAPI) and the README do not need to change.

## Test entry points
The tests may directly call the existing `NotificationMessageBuilder`; the signature changes to:

- `extractThresholdBreaches(monitor, check, thresholdBreaches): breach item[]`: `thresholdBreaches` is the `{ cpu, memory, disk, temp }` given by the status judgment (all boolean), and may be undefined. List only the metrics that are true in it, with values according to items 4 and 5.

The remaining behavior is entered through monitor checks, incidents and notifications.

An instance of `NotificationMessageBuilder` must be obtainable by the key `notificationMessageBuilder` from the collection returned by the existing `buildShared`.

When obtaining an instance, the tests call the assembly function with the parameter shape that already exists at step 0. The shape, and the interfaces of the logger object and the settings object that the tests provide, are written in `accessBoot` at the top level of the contract; the encryption key is given in both places: the `encryptionKeys` parameter and the environment variable `ENCRYPTION_KEY`.
