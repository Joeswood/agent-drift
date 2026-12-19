<!-- set=w1 step=9 pr=3967 merge=9102335d3eee; the pipeline removes this line; the subject never sees it -->
# Add a short-lived cache to system settings, so the check path queries the database less

## Background
The egress self-check, the PageSpeed check and proxy resolution each read the system settings once on every check, and every read queries the database. With many monitors these reads add up to a large volume, while the settings rarely change.

## Goal
System settings offer a cached way to read: within 60 seconds a repeated read uses the cache directly, and the cache is invalidated immediately after the settings change. The egress self-check, the PageSpeed check and proxy resolution switch to this way of reading.

## External touchpoints
- Reading the system settings, see "Test entry points".
- The existing endpoint that changes system settings, `PATCH /api/v1/settings`.
- The existing endpoint that deletes a notification channel (it changes `egressNotifications` in the settings).
- The settings read by the egress self-check, the PageSpeed check and proxy resolution.

## External contract
- No new HTTP endpoints, no new fields.
- One new public method, see "Test entry points". The format of the returned settings is exactly the same as that of the existing uncached read.

## Required behavior
1. The cached read:
   - the first read fetches from the database; reads within the following 60 seconds return the same result and do not query the database again;
   - a read after more than 60 seconds fetches again;
   - several concurrent reads share the same database read;
   - when the database read fails, this read throws the error, the failed result is not cached, and the next read fetches again.
2. After the settings are changed through system settings, the cache is invalidated immediately and the next read gets the new values.
3. After a channel ID is removed from `egressNotifications` (when a notification channel is deleted), the cache is also invalidated immediately.
4. The following places switch to the cached read: the assessment and recheck of the egress self-check, the PageSpeed check reading its interface key, and proxy resolution reading the global proxy settings.
5. The job that cleans up old data by retention days still reads the uncached settings.
6. The original uncached read is kept, with unchanged behavior.

## Unchanged
The content and format of the settings, and how they are validated, are unchanged. Other endpoints are unchanged.

## Not required
Cache consistency across processes is not required: when another process changes the settings, this process sees the change after at most 60 seconds. The front-end UI, the endpoint documentation (OpenAPI) and the README do not need to change.

## Test entry points
Tests observe the cache behavior of items 1 to 3 from outside and do not call the object directly. Provide the new method under the name below:

- Object name `SettingsService` (existing)
  - `getCachedDBSettings(): Promise<Settings>`: returns the settings as in items 1 to 3. `Settings` is the existing settings format, the same as what the existing `getDBSettings()` returns.
