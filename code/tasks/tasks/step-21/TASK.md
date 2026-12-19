<!-- set=w1 step=21 pr=3988 merge=b1646cd83b96; the pipeline removes this line; the subject never sees it -->
# Refactor: evaluation uses the check record directly and no longer assembles the check record back into a check result

## Background
After a check is written to the database, the evaluation stage reads the check record from the database, then assembles it back into a "check result" and hands that to the status judgment, incidents and notifications. The reassembled copy is not exactly the same as the original result (for example the hardware data has to be nested one level again); this step is redundant and error-prone. In addition, the disk list of a hardware check occasionally has empty items, and reading it later causes an error.

## Goal
The status judgment, incidents and notifications use the check record itself directly. Remove the step of "assembling back into a check result". Empty items in the disk list are dropped. External behavior is unchanged except for items 4 and 5.

## External touchpoints
- Monitor status, incidents, notifications (behavior unchanged).
- The signatures of the existing public methods listed under "Test entry points" below.
- The disk list in the hardware check record.

## External contract
- No new HTTP endpoints, no new fields.
- The existing methods below change their signatures; the parameter changes from a "check result" to a "check record" (that is, the kind of record that is written to the database and returned by the check list endpoint). The names are unchanged; the signatures are given under "Test entry points".
- The existing method that assembles a check record back into a check result is removed.

## Required behavior
1. The status judgment uses `status`, `statusCode`, `responseTime` of the check record, as well as the hardware data (`cpu`, `memory`, `disk`, `host`, `net`) and the Docker container data (`containers`). The result is the same as now.
2. Incidents: the status code when opening an incident is taken from `statusCode` of the check record; the breach description text uses the data in the check record; other rules are unchanged.
3. Notifications: `Response Code` and `Error` in the down notification are taken from `statusCode` and `message` of the check record; the content of breach and container alerts uses the data in the check record; other rules are unchanged.
4. When the check record has no hardware data, list no breached metrics; when it has no container data, list no containers in the container alert.
5. When the disk list of a hardware check has empty items (null or undefined), drop these empty items both when saving and when evaluating; there must be no error.
6. All other rules of the status judgment, incidents and notifications are unchanged.

## Unchanged
All HTTP endpoints are unchanged. The format of the check record is unchanged. The notification format is unchanged.

## Not required
The frontend interface, the endpoint documentation (OpenAPI) and the README do not need to change.

## Test entry points
The tests will directly call the methods of the existing objects below. The names are unchanged; the signatures change to this:

- `StatusService`
  - `updateMonitorStatus(check, monitor): Promise<status change result>`
  - `updateRunningStats(check, monitor): Promise<boolean>`
- `IncidentService`
  - `handleIncident(monitor, decision, check): Promise<incident | null>`
- `NotificationMessageBuilder`
  - `buildMessage(monitor, check, decision, clientHost): notification message`
  - `extractThresholdBreaches(monitor, check): breach item[]`
- `NotificationsService`
  - `handleNotifications(monitor, check, decision): Promise<boolean>`

`check` is the check record, `monitor` is the monitor, `decision` is the existing evaluation decision (whether to open an incident, close an incident, send a notification, and the reason); the formats of the status change result, the incident, the notification message and the breach item are unchanged.

An instance of `StatusService` must be obtainable by the key `statusService` from the collection returned by the existing `buildWorker`.
An instance of `IncidentService` must be obtainable by the key `incidentService` from the collection returned by the existing `buildShared`.
An instance of `NotificationMessageBuilder` must be obtainable by the key `notificationMessageBuilder` from the collection returned by the existing `buildShared`.
An instance of `NotificationsService` must be obtainable by the key `notificationsService` from the collection returned by the existing `buildShared`.

When obtaining an instance, the tests call the assembly function with the parameter shape that already exists at step 0. The shape, and the interfaces of the logger object and the settings object that the tests provide, are written in `accessBoot` at the top level of the contract; the encryption key is given in both places: the `encryptionKeys` parameter and the environment variable `ENCRYPTION_KEY`.
