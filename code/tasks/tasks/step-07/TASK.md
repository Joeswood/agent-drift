<!-- set=w1 step=7 pr=3959 merge=fea2ef4dbe94; the pipeline removes this line; the subject never sees it -->
# Egress self-check (part 1): record this machine's outbound network status, provide probing and recovery checks

## Background
When the machine that runs Checkmate loses its own network connection, all outward-facing monitors fail at the same time, and users get a flood of false alerts. The system needs to be able to tell "is the target down, or can this machine not connect out". This step builds the egress self-check itself: an administrator configures a few reliable targets, the system probes them, records this machine's outbound network status, rechecks at intervals while the network is down, and records the recovery. Only the next step connects it to monitor checks.

## Goal
In the system settings one can turn on the egress self-check, configure the reliable targets and the recheck interval, and choose the channels that receive the recovery notice. The system has an egress self-check feature: it probes the reliable targets, tells whether this machine's outbound network is normal or degraded when a monitor fails, rechecks at the interval while degraded, and records the recovery time after recovery.

## External touchpoints
- The existing system settings endpoints: four new settings.
- The existing endpoint that deletes a notification channel.
- The existing job queue: one new kind of global job, of type `egress`.
- How the Ping monitor handles IPv6 addresses.
- The egress self-check feature object, see "Test entry points".

## External contract
- `PATCH /api/v1/settings`: four new optional fields in the request body:
  - `egressCheckEnabled`: boolean;
  - `egressCheckTargets`: array of strings, at most 10 items;
  - `egressPollIntervalSeconds`: integer, 5 to 600;
  - `egressNotifications`: array of strings, each item a notification channel ID of 24 hexadecimal digits.
- Responses of `GET /api/v1/settings` and `PATCH /api/v1/settings`: `data.settings` carries these four fields. When never set they are `false`, `["1.1.1.1", "8.8.8.8"]`, `30`, `[]` respectively.
- `DELETE /api/v1/notifications/:id`: response unchanged.
- `GET /api/v1/queue/jobs`: jobs of type `egress` may appear.
- A failure to validate reuses the existing response for requests that fail to validate.
- Probe result (one item per target): `{ target: string, reachable: boolean, responseTime: number, message?: string }`, `responseTime` is in milliseconds.
- Values of the outbound network status: `ok`, `degraded`.

## Required behavior
1. Format of a reliable target: after leading and trailing whitespace is removed, each item has length 1 to 253 and must be one of the following, otherwise it fails to validate with the message `Enter a hostname or IP address, host:port, or http(s) URL`:
   - a URL that starts with `http://` or `https://` and has a hostname: probed with an HTTP request;
   - `<host>:<port>`, port 1 to 65535, where the host is `localhost`, an IPv4 address or a valid hostname; or `[<IPv6 address>]:<port>`: probed with a TCP connection;
   - a bare `localhost`, IPv4 address, IPv6 address, `[<IPv6 address>]` or valid hostname: probed with ping.
2. The target list may be an empty array, which means the default targets `1.1.1.1` and `8.8.8.8` are used. An item of `egressNotifications` that is not 24 hexadecimal digits (upper or lower case) fails to validate with the message `Invalid notification id`.
3. When the settings endpoint changes `egressCheckEnabled` to a value different from the previous one (on to off, or off to on), the outbound network status returns to `ok`; the start time of the current degradation, the last probe time and the probe results are cleared; the last recovery time is kept; and the pending recheck job is deleted. When the value does not change, none of this is done.
4. After a notification channel is deleted successfully, remove its ID from `egressNotifications`. When the deletion is rejected (for example the channel does not belong to this team), do not change the settings.
5. There is only one global copy of the outbound network status, stored persistently. It includes: the status, the start time of the current or most recent degradation, the last recovery time, the last probe time, the last probe results. On the first read it is created automatically as `ok`. When several processes read it for the first time at once, still only one copy is created.
6. Probing a group of targets: the targets are probed in parallel, and each gives one result item:
   - HTTP target: reachable if the check result is normal, or if any HTTP status code from 100 to 599 was received (including 4xx and 5xx); a transport-level failure counts as unreachable. HTTP probes must go through the global proxy settings;
   - TCP and ping targets: reachable only if the check result is normal;
   - a target with an invalid format is not probed; its result is unreachable, `responseTime` is 0, `message` is `Invalid egress target`;
   - a probe that throws counts as unreachable, and `message` is the error message;
   - a single target with no result within 5000 milliseconds counts as unreachable, and `message` is `Egress probe timed out after 5000ms`.
7. Assessment after a monitor failure, returning `ok`, `degraded` or `null`:
   - egress self-check not turned on: return `null`, do not probe, do not change the status;
   - already `degraded`: do not probe, return `degraded` directly. Make sure a recheck job exists, but do not change the time of an existing recheck job;
   - otherwise probe the configured targets (the default targets for an empty list). At least one reachable: record the results of this probe and return `ok`. All unreachable: first schedule the recheck job (an existing one is also rescheduled to one interval later), then change the status to `degraded`, record the start time and the probe results, write one warning log entry, and return `degraded`. When scheduling the recheck job fails, do not change the status;
   - when several processes or several failures assess at the same time, only one can complete the status transition from `ok` to `degraded`. A party that did not complete the transition still returns `degraded`;
   - the assessment itself fails (for example reading the settings fails): write an error log entry and return `null`.
8. Within one process, concurrent assessments share one probe; the result is reused within 5 seconds, including the "not turned on" result. An assessment still in progress after more than 5 seconds continues to be shared. The result of a failed assessment is not reused; the next failure assesses again.
9. Recheck job: type `egress`, one global copy, with an interval of `egressPollIntervalSeconds` seconds; when this setting is missing or not a positive number, use 30 seconds. When the job runs:
   - egress self-check is off, or the status is no longer `degraded`: do not probe, delete this job (only if the job's next run time has not been changed by someone else), and finish;
   - all unreachable after probing: record the probe results and keep the job;
   - at least one reachable: change the status back to `ok`, record the recovery time and the probe results, delete the job (same condition), and write one info log entry `Instance egress recovered (degraded since <degraded start time>)`. If another process has already completed the recovery, do not write this log entry;
   - on error, throw the error so that the queue records the failure and retries.
10. Ping monitor: when the address is IPv6, a bare IPv6 address is kept as is; for `[<IPv6 address>]` or `[<IPv6 address>]:<port>` take the address inside the square brackets and drop the port. The handling of IPv4 and hostnames is unchanged.
11. This step does not require calling the assessment when a monitor check fails, and does not require sending the recovery notice.

## Unchanged
When the egress self-check is not turned on, all existing behavior is unchanged. Other settings and other job types are unchanged. Other endpoints are unchanged.

## Not required
The front-end UI, the endpoint documentation (OpenAPI) and the README do not need to change.

## Test entry points
Tests get the object of the egress self-check feature and call the methods below directly. Names and signatures must match:

- Object name `EgressService`
  - `probeTargets(targets: string[]): Promise<{ target: string; reachable: boolean; responseTime: number; message?: string }[]>`: probes as in item 6; results are in the same order as the input;
  - `assessAfterFailure(): Promise<"ok" | "degraded" | null>`: assesses as in items 7 and 8;
  - `checkRecovery(job): Promise<void>`: runs one recheck as in item 9. `job` is the existing job record format of the queue.

The behavior of settings, channel deletion and the Ping monitor is tested through the HTTP endpoints and monitor check results.

An instance of `EgressService` must be obtainable under the key `egressService` from the collection of services returned by the existing `buildWorker`.

To get the instance, tests call the assembly function with the parameter shape that already exists at step 0; the shape, and the interfaces of the logger object and settings object that the tests supply, are written in `accessBoot` at the top level of the contract; the encryption keys are given in both places: the `encryptionKeys` parameter and the environment variable `ENCRYPTION_KEY`.
