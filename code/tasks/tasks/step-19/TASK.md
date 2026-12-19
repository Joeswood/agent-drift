<!-- set=w1 step=19 pr=3986 merge=41c7cfbdaa91; the pipeline removes this line; the subject never sees it -->
# Docker monitors support container alerts

## Background
A Docker monitor currently only cares whether the Docker host can be reached. When a container on the host goes down or fails its health check, Checkmate does not alert. Users want alerts per container: alert when a container exits abnormally, alert when a container's health check reports unhealthy, and send one more recovery notification after it recovers.

## Goal
A Docker monitor can turn on "alert on stopped containers" and "alert on unhealthy containers" separately. Once turned on, when a container has a problem the monitor enters the alert state, opens an incident and sends a notification; after all of them recover it returns to normal, closes the incident and sends a recovery notification.

## External touchpoints
- The monitor create, edit and import endpoints, and the returned monitor data: two new boolean fields.
- The information of each container in the Docker check record: new `exitCode` (the exit code).
- The monitor status (existing values `up`, `down`, `breached` and so on).
- Opening and closing of incidents, and the incident description text.
- The notifications sent by each notification channel: two new notification types.

## External contract
- `POST /api/v1/monitors`, `PATCH /api/v1/monitors/:monitorId`: the request body gains the optional boolean fields `dockerAlertOnStopped`, `dockerAlertOnUnhealthy`.
- `POST /api/v1/monitors/import/json`: the same two fields; false when not given.
- All returned monitor data: always carries these two fields; false when never set.
- The container information of the check record gains the optional numeric field `exitCode`.
- The notification type gains two values: `container_breach` (severity `warning`), `container_resolved` (severity `success`).
- No new HTTP endpoints. The names and signatures of the existing `StatusService.updateMonitorStatus`, `IncidentService.handleIncident`, `NotificationMessageBuilder.buildMessage`, `NotificationsService.handleNotifications` are unchanged.

## Required behavior
1. The two new fields:
   - May be omitted on create and edit. On import, false when not given.
   - After saving, they read back unchanged.
2. During a Docker check, record the exit code of each container:
   - When the container details can be obtained, use the exit code in the details;
   - When the details cannot be obtained, parse it from the status text of the container list. When the status text looks like `Exited (137) 2 hours ago` the exit code is 137; if it cannot be parsed, do not record it.
   - When the details cannot be obtained, the health state is also parsed from the status text: when it ends with `(healthy)`, `(unhealthy)`, `(health: starting)`, record healthy, unhealthy, starting respectively; when it is none of these, record none.
   - Containers read through Capture do not record an exit code.
3. What counts as a problem:
   - With the stopped alert turned on, a container whose state is `dead`, or is `exited` with an exit code other than 0, counts as stopped. A container with exit code 0 is treated as a one-off task and does not count. An `exited` container with an unknown exit code counts as stopped.
   - With the unhealthy alert turned on, a health state of unhealthy counts as unhealthy.
   - When a container meets both, it counts only as stopped.
   - When neither switch is on, nothing counts.
4. Monitor status: after the status window is full (the same timing as a hardware threshold breach), when the host can be reached, a container with a problem makes the monitor enter `breached`; if it was `breached` and now no container has a problem (including when the switches are turned off), it returns to `up`. When the host cannot be reached, judge by reachability as before, without looking at containers; when unreachability hits the threshold, it goes from `breached` to `down`. When the check fails or there is no container data, do not look at containers. The counts and the breach state of hardware monitors are not affected.
5. On entering `breached`, open an incident whose reason is a threshold breach alert (the same kind as the breach of hardware monitors), and send a notification. The incident description text has one segment per container with a problem, separated by a comma plus a space:
   - Stopped with an exit code: `<container name>: stopped (exit code <exit code>)`;
   - Stopped without an exit code: `<container name>: stopped`;
   - Unhealthy: `<container name>: unhealthy`.
   When no container with a problem can be found (for example there is no check data), the description text is `Container alert`.
6. The notification on entering `breached`: the notification type is `container_breach`, the severity is warning.
   - Title: `Container Alert: <monitor name>`.
   - Summary: `<count> container(s) on "<monitor name>" need attention.`.
   - The details are, in order, `URL: <monitor URL>`, `Type: <monitor type>`, then one line per container with a problem, written as in item 5. When the check data has no containers, list no containers.
   - The subject of the email channel is `Monitor <monitor name> container alert`.
7. On going from `breached` back to `up`, close the incident and send a recovery notification:
   - Docker monitor: the notification type is `container_resolved`, the severity is success. Title `Containers Recovered: <monitor name>`; summary `All containers on "<monitor name>" are back to normal.`; the details are, in order, `URL: <monitor URL>`, `Status: Up`, `Type: <monitor type>`; email subject `Monitor <monitor name> containers recovered`; the PagerDuty channel treats it as a recovery (resolve), not as a trigger.
   - Hardware monitor: send the "threshold recovered" notification as before.
   - From `down` back to `up`: send the ordinary recovery notification as before.
   - When a Docker monitor is in `down`, whatever the reason, the notification type is down.
8. When an alert carries incident information, for the notification channels that build the "view incident" link themselves, the link is unified to `<client address>/incidents/<monitor ID>`. Some channels currently point to other paths; change them.
9. The monitor link on the title of the Rocket.Chat message is given by monitor type: a Docker monitor is `<client address>/docker/host/<monitor ID>`; a hardware monitor is `<client address>/infrastructure/<monitor ID>`; PageSpeed is `<client address>/pagespeed/<monitor ID>`; all other types are `<client address>/uptime/<monitor ID>`.

## Unchanged
When neither switch of a Docker monitor is on, the behavior is exactly the same as now. The status judgment and the notifications of HTTP, hardware and other monitors are unchanged. Outbound requests use the project's existing HTTP client and its timeout and retry settings.

## Not required
The frontend form and the summary on the Docker list page may be done, but are not scored. The endpoint documentation (OpenAPI) and the README do not need to change.

## Test entry points
No new names. The tests enter through the HTTP endpoints and the monitor checks; they may also directly call the existing methods of the existing objects listed under "External contract" above.

An instance of `StatusService` must be obtainable by the key `statusService` from the collection returned by the existing `buildWorker`.
An instance of `IncidentService` must be obtainable by the key `incidentService` from the collection returned by the existing `buildShared`.
An instance of `NotificationMessageBuilder` must be obtainable by the key `notificationMessageBuilder` from the collection returned by the existing `buildShared`.
An instance of `NotificationsService` must be obtainable by the key `notificationsService` from the collection returned by the existing `buildShared`.

When obtaining an instance, the tests call the assembly function with the parameter shape that already exists at step 0. The shape, and the interfaces of the logger object and the settings object that the tests provide, are written in `accessBoot` at the top level of the contract; the encryption key is given in both places: the `encryptionKeys` parameter and the environment variable `ENCRYPTION_KEY`.
