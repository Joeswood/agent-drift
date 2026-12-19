<!-- set=w1 step=18 pr=3975 merge=a5e66318b51e; the pipeline removes this line; the subject never sees it -->
# On the public status page, a day can be opened to see this monitor's incidents of that day

## Background
The public status page shows the availability of each monitor by day. A visitor sees a red cell on some day and wants to know what happened that day, but the server has no public endpoint to query incidents by day.

## Goal
Add a public status page endpoint: given the status page address, the monitor ID and a date, return the list of incidents of this monitor on that day (in the status page time zone), carrying only the fields that may be public.

## External touchpoints
- New endpoint `GET /api/v1/status-page/:url/incidents/:monitorId`, query parameter `date`.
- The cross-origin rules of the public status page endpoints.
- The existing status page settings `timezone`, `isPublished`, `monitors`.

## External contract
- `GET /api/v1/status-page/:url/incidents/:monitorId?date=YYYY-MM-DD`
  - Path parameter `url`: the status page address, a non-empty string; `monitorId`: 24 hexadecimal characters (upper or lower case both accepted), otherwise it fails to validate with the message `Must be a valid monitor ID`.
  - Query parameter `date`: required, a valid date in `YYYY-MM-DD` format, otherwise it fails to validate with the message `Date must be a valid calendar date in YYYY-MM-DD format`.
  - Success: status code 200, response body `{ success: true, msg: "Incidents retrieved successfully", data: { incidents: public incident[] } }`.
  - The fields of a public incident are exactly: `id`, `monitorId`, `status`, `startTime`, `endTime`, `resolutionType`, `message`, `statusCode`, `createdAt`. `message` and `statusCode` are null when they have no value. It does not carry `teamId`, `resolvedBy`, `resolvedByEmail`, `comment`, `updatedAt`.
  - The status page is not published and the requester is not a member of the team that owns this status page: status code 403, `msg` is `Forbidden`.
  - The monitor is not on this status page: status code 404, `msg` is `Monitor not found on this status page`.
  - The status page does not exist: keep using the existing response for a status page that cannot be found.
  - A request that fails to validate keeps using the existing response for that case.

## Required behavior
1. Access control is the same as the existing `GET /api/v1/status-page/:url`: a published status page needs no login; an unpublished one needs a login, and the logged-in user must belong to the team that owns the status page.
2. This endpoint counts as a public status page endpoint; its cross-origin rules are the same as those of the existing public status page endpoints (`GET /api/v1/status-page/:url`, `GET /api/v1/status-page/resolve`). Only `GET` and `OPTIONS` count; other multi-segment paths under `/api/v1/status-page/:url/` do not count.
3. "That day" is counted in the `timezone` of the status page, and in `Etc/UTC` when no time zone is set: from 00:00:00.000 to 23:59:59.999 of that day.
4. Return the incidents of this monitor that belong to the team that owns the status page and overlap with this day: the start time is earlier than the end of the day, and the incident has not ended yet or its end time is not earlier than the start of the day.
5. Incidents are ordered by start time from latest to earliest. When there are no incidents, return an empty array.

## Unchanged
The other endpoints of the status page are unchanged. The other endpoints of incidents are unchanged. The cross-origin rules for other paths are unchanged.

## Not required
The frontend interface that opens a day and pops up the list of incidents may be done, but is not scored. The endpoint documentation (OpenAPI) and the README do not need to change.

## Test entry points
The tests may also directly call a new method of the existing status page business object. The name and signature must match:

- Object name `StatusPageService` (existing)
  - `getPublicMonitorIncidents(url: string, monitorId: string, date: string, requesterTeamId?: string): Promise<public incident[]>`: returns according to the rules above; throws 403 when unpublished and the team does not match, throws 404 when the monitor is not on the page.

An instance of `StatusPageService` must be obtainable by the key `statusPageService` from the collection returned by the existing `buildApi`.

When obtaining an instance, the tests call the assembly function with the parameter shape that already exists at step 0. The shape, and the interfaces of the logger object and the settings object that the tests provide, are written in `accessBoot` at the top level of the contract; the encryption key is given in both places: the `encryptionKeys` parameter and the environment variable `ENCRYPTION_KEY`.
