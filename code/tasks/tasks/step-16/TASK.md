<!-- set=w1 step=16 pr=3973 merge=d7f8bcc9e167; the pipeline removes this line; the subject never sees it -->
# Docker monitors can read container data from the Capture agent

## Background
Many users already have the Capture agent installed on their hosts (the one used for hardware monitoring). Capture can also serve Docker container data, at an address of the form `https://capture.example.com/api/v1/metrics/docker`, authenticated with a secret. Users do not want to expose the Docker daemon's port as well, and want Docker monitors to read Capture directly.

## Goal
The host address of a Docker monitor can be the Capture Docker data address. In that case the check sends an HTTP request to Capture instead, and converts the returned container data into the same container information and summary as with a direct Docker connection.

## External touchpoints
- The request body with `type` equal to `docker` in the monitor create, edit and import endpoints: `url`, the existing `secret`, the existing `dockerLogsEnabled`.
- The result of every check of a monitor of type `docker`, and the container information and container summary in the check record.
- The outbound request sent to Capture.

## External contract
- `POST /api/v1/monitors`, `PATCH /api/v1/monitors/:monitorId`, `POST /api/v1/monitors/import/json`: the request body fields do not change; `url` accepts one more form; the rules for validating it are below. A request body that fails to validate reuses the existing response for that case.
- The request sent to Capture: `GET <url>`, with the query parameter `all=true` added (overriding an existing parameter of the same name), and the request header `Authorization: Bearer <secret>`.
- The Capture response body (JSON): `{ data: array of containers | null, errors: array of errors | null }`.
  - Container item: `container_id`, `container_name`, `status`, `health` (`{ healthy, source }` or null), `running`, `base_image`, `exposed_ports` (`[{ port, protocol }]`), `started_at` (timestamp in seconds), `stats` (`{ cpu_percent, memory_usage, memory_limit, memory_percent }` or null).
  - Error item: `{ metric: string[], err: string }`.
- The container information and container summary of the check result have the same fields as with a direct Docker connection.

## Required behavior
1. How a Capture address is recognized: after trimming leading and trailing whitespace it is a valid `http://` or `https://` URL, and its path (with the trailing `/` removed) ends with `/metrics/docker`. Query parameters do not affect recognition.
2. Validating the request body (when `type` is `docker` and `url` is a Capture address):
   - create, import: when `secret` is missing or only whitespace, it fails to validate, the error is attached to `secret`, and the message is `Capture API secret is required`;
   - edit: when the request body carries `secret` but it is only whitespace, it fails to validate in the same way; when `secret` is not carried, nothing is reported;
   - on create, edit and import, when `dockerLogsEnabled` is true, it fails to validate, the error is attached to `dockerLogsEnabled`, and the message is `Capture-backed Docker monitors do not support container logs`.
3. When `type` is `docker` and `url` is not one of the three (socket address, TLS address, Capture address), it fails to validate, the error is attached to `url`, and the message becomes `Docker host must be a socket path, a TLS daemon URL, or a Capture /metrics/docker endpoint`.
4. The check of a Capture address: send the request as in "External contract"; timeout, retries, proxy and TLS verification (`ignoreTlsErrors`) follow the project's existing HTTP check.
   - The HTTP check fails (cannot connect, non-success status code and so on): this check is not healthy; `code`, `message` and `responseTime` take the result of the HTTP check;
   - the response body is not an object, or `data` is neither an array nor null: not healthy, `code` is 5000, `message` is `Capture returned an invalid Docker metrics payload`, and one warning is logged;
   - an item in `errors` has a `metric` that contains `docker.client` or `docker.container.list`: not healthy, `code` is 5000, `message` is the `err` of that item;
   - other error items only log one warning `Capture returned <count> partial Docker collection error(s)`, and the check is still healthy;
   - when healthy: `code` is the HTTP status code, `message` is `Docker host is reachable through Capture`, `responseTime` is the time the HTTP check took. When `data` is null the container list is empty.
5. Each Capture container is converted into container information:
   - `id` = `container_id`; `name` = `container_name`, or the first 12 characters of `container_id` when it is empty; `image` = `base_image`;
   - `status` = the original text of Capture's `status`; `state` = `status` when it is a known container state, otherwise `created`;
   - `health`: when `health.source` is `container_health_check`, `healthy` or `unhealthy` according to `health.healthy`; in other cases (including no `health`), `none`;
   - `startedAt`: when `started_at` is greater than 0, converted to an ISO time string, otherwise absent;
   - `ports`: for each `exposed_ports` item, when `port` can be converted to an integer, give `{ privatePort: integer, protocol }`, with `tcp` when `protocol` is not a known protocol; items that cannot be converted to an integer are dropped;
   - with `stats`: `cpuPct` = `cpu_percent / 100`, `memoryUsedBytes` = `memory_usage`, `memoryLimitBytes` = `memory_limit`, `memoryPct` = `memory_percent / 100`; without it these four are absent.
6. The container summary is computed the same way as with a direct Docker connection: total, running (`state` is `running`), stopped (`exited` or `dead`), unhealthy (`health` is `unhealthy`).
7. Docker monitors with a Capture address do not collect container logs.

## Unchanged
Docker monitors with a socket address or a TLS address do not change. Hardware monitors do not change. Outbound requests use the project's existing HTTP client and its timeout and retry settings. Other endpoints do not change.

## Not required
The frontend form and the Docker details page may be done, but are not scored. The endpoint documentation (OpenAPI) does not need to change. A paragraph may be added to the README; it is not scored.

## Test entry points
None.
