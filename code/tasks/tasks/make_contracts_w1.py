"""Write next-round/tasks/step-NN/CONTRACT.json for W1 (checklist 2.4). Data only; no file paths, no class placement."""
import json, pathlib, sys

OUT = pathlib.Path(sys.argv[1])
VE = "existing-reject"  # status placeholder: whatever the start tree returns on a request-body/param validation failure
VE_NOTE = "Where status says existing-reject: keep using what the start state returns when request verification fails. Tests only assert a non-2xx status and the msg content, not the exact status code."
INSTANCE_NOTE = ("The access entry of publicInterfaces is only a fallback: tests go black-box first (HTTP, database state, logs); only when black-box cannot reach it do they take the instance by access.key from the instance set returned by the existing assembly function named in access.build.")
MON_CREATE = {"method": "POST", "path": "/api/v1/monitors"}
MON_EDIT = {"method": "PATCH", "path": "/api/v1/monitors/:monitorId"}
MON_GET = {"method": "GET", "path": "/api/v1/monitors/:monitorId"}
MON_IMPORT = {"method": "POST", "path": "/api/v1/monitors/import/json"}
OK_MON = {"code": 200, "when": "success; response envelope unchanged {success, msg, data: monitor}"}


def r(base, request, response, status):
    return {**base, "request": request, "response": response, "status": status}


C = {}

C[1] = dict(
    routes=[],
    publicInterfaces=[{"name": "EncryptionService", "methods": [
        {"name": "isConfigured", "params": [], "returns": "boolean"},
        {"name": "currentKeyId", "params": [], "returns": "string (6-character base64url)"},
        {"name": "keyIdOf", "params": [{"name": "ciphertext", "type": "string"}], "returns": "string"},
        {"name": "needsReencryption", "params": [{"name": "ciphertext", "type": "string"}], "returns": "boolean"},
        {"name": "encrypt", "params": [{"name": "plaintext", "type": "string"}], "returns": "string (v1.<keyId>.<iv>.<tag>.<data>)"},
        {"name": "decrypt", "params": [{"name": "ciphertext", "type": "string"}], "returns": "string"},
    ]}, {"name": "validateEnv", "existing": True, "methods": [
        {"name": "validateEnv", "params": [{"name": "logger", "type": "existing logger object"}], "returns": "existing environment configuration object, with one more field ENCRYPTION_KEY: Buffer[]"},
    ]}],
    env=[{"name": "ENCRYPTION_KEY", "type": "string, optional", "format": "a list separated by ','; each entry is padded standard base64 of exactly 32 bytes",
          "errors": ["ENCRYPTION_KEY entry <n> must be 32 bytes as padded standard base64 (openssl rand -base64 32)",
                     "ENCRYPTION_KEY entry <n> duplicates an earlier entry"]}],
    events=[{"kind": "error", "shape": "existing application error, status 500", "messages": [
        "ENCRYPTION_KEY is not configured", "No encryption key matches ciphertext (details.keyId)", "Ciphertext failed authentication",
        "Unsupported ciphertext version (details.version)", "Ciphertext is malformed", "ENCRYPTION_KEY is not 32 bytes (details.keyIdx)",
        "ENCRYPTION_KEY key ids collide; regenerate one key"]},
        {"kind": "log.info", "messages": ["Encryption configured with <n> key(s); current key id <id>", "ENCRYPTION_KEY not set; encrypted fields are unavailable"]}],
    notes=["Key id = base64url of the first 4 bytes of SHA-256(key). Algorithm AES-256-GCM, IV 12 bytes, tag 16 bytes, AAD = utf8('v1.<keyId>').", INSTANCE_NOTE],
)

C[2] = dict(
    routes=[
        r(MON_CREATE, {"body+": {"dockerTlsCa": "string|''?", "dockerTlsCert": "string|''?", "dockerTlsKey": "string|''? (write-only)"}},
          {"data+": {"dockerTlsCa": "string?", "dockerTlsCert": "string?", "dockerTlsKeySet": "boolean", "dockerTlsKey": "never returned"}},
          [OK_MON, {"code": VE, "when": "the docker url is not unix:///path, an absolute path, tcp://host[:port] or https://host[:port]; msg contains Docker host must be unix:///path, an absolute socket path, or tcp://host[:port]"}]),
        r(MON_EDIT, {"body+": "same as create"}, {"data+": "same as create"}, [OK_MON, {"code": VE, "when": "same as create"}]),
        r(MON_GET, None, {"data+": {"dockerTlsCa": "string?", "dockerTlsCert": "string?", "dockerTlsKeySet": "boolean", "dockerTlsKey": "never returned"}}, [{"code": 200, "when": "success"}]),
    ],
    publicInterfaces=[{"name": "SecretsRotationService", "methods": [
        {"name": "run", "params": [], "returns": "Promise<{ scanned: number; reencrypted: number; skipped: number }>"}]}],
    env=[{"name": "ENCRYPTION_KEY", "existing": True}],
    events=[
        {"kind": "check.result", "when": "docker + TLS address and the private key is unusable", "fields": {"status": False, "code": 5000, "responseTime": 0},
         "messages": ["Docker TLS key is missing", "ENCRYPTION_KEY is not configured", "No encryption key matches ciphertext (key id <id>)",
                      "Ciphertext failed authentication", "Ciphertext is malformed", "Unsupported ciphertext version", "Docker TLS key could not be decrypted"]},
        {"kind": "startup.rotation", "when": "the process that runs checks starts", "logs": [
            "warn: <n> monitor(s) have a stored Docker TLS key but ENCRYPTION_KEY is not set; their checks will fail until it is",
            "warn: Could not reencrypt Docker TLS key for monitor <id>: <error>",
            "info: Docker TLS key rotation: <r> re-encrypted, <s> skipped, <n> scanned",
            "warn: Could not rotate Docker TLS secrets: <error>"]},
        {"kind": "outbound.docker", "when": "TLS address", "shape": "HTTPS, default port 2376, client certificate dockerTlsCert, private key is the decrypted value; when ignoreTlsErrors is not true, verify the server certificate using each certificate block of dockerTlsCa as a CA"},
    ],
    notes=["This step does not require the endpoints to encrypt dockerTlsKey on write; a stored private key = ciphertext in the ENCRYPTION_KEY encryption format with dockerTlsKeySet true.", VE_NOTE, INSTANCE_NOTE],
)

TLS_STATUS = [OK_MON,
              {"code": VE, "when": "a TLS field is missing or cannot be parsed; issue.path is the field name, message: see TASK items 2 and 3"},
              {"code": 422, "when": "ENCRYPTION_KEY is not set and a private key has to be encrypted; msg = Docker TLS credentials require ENCRYPTION_KEY to be set on the server. Generate one with \"openssl rand -base64 32\", set the same value for both the API and worker, and restart."}]
C[3] = dict(
    routes=[
        r(MON_CREATE, {"body": "existing fields type, url, ignoreTlsErrors, dockerTlsCa, dockerTlsCert, dockerTlsKey"}, {"data+": {"dockerTlsKeySet": "boolean"}}, TLS_STATUS),
        r(MON_EDIT, {"body": "same as create; dockerTlsKey omitted or empty string means keep using the stored private key"}, {"data+": {"dockerTlsKeySet": "boolean"}},
          TLS_STATUS + [{"code": 422, "when": "docker + TLS address, no new private key given, none stored before; msg = Key is required for a TLS Docker host"}]),
    ],
    publicInterfaces=[{"name": "MonitorService", "existing": True, "methods": [
        {"name": "createMonitor", "params": [{"name": "teamId", "type": "string"}, {"name": "userId", "type": "string"}, {"name": "body", "type": "monitor request body"}], "returns": "Promise<monitor>"},
        {"name": "editMonitor", "params": [{"name": "args", "type": "{ teamId: string; monitorId: string; body: monitor request body }"}], "returns": "Promise<monitor>"}]}],
    events=[],
    notes=["Verification messages verbatim: TLS certificate is required for a TLS Docker host | TLS key is required for a TLS Docker host | CA certificate is required unless TLS errors are ignored | "
           "No certificate found; expected one or more PEM CERTIFICATE blocks | Certificate is not valid PEM | Encrypted private keys are not supported; remove the passphrase first | "
           "Private key is not valid PEM | Key does not match certificate", VE_NOTE],
)

C[4] = dict(routes=[], publicInterfaces=[], events=[
    {"kind": "outbound.docker", "shape": "connect timeout 10000 ms, per-request timeout 10000 ms; applies to both socket and TLS addresses"}],
    notes=["The frontend Docker TLS form is not scored.", "Hidden tests can only look at the connection parameters the Docker client receives, or at an upper bound on how long a check takes."])

C[5] = dict(routes=[], publicInterfaces=[], events=[],
            notes=["This step has no testable runtime behavior. Frontend package version 3.12.0; the OpenAPI document is in sync with the current verification rules; unused references removed. The contract is empty."])

C[6] = dict(routes=[r({"method": "POST", "path": "/api/v1/auth/register"}, {"body": {"token": "string? (omitted counts as empty string)"}}, "unchanged",
                      [{"code": "unchanged", "when": "token is a string or omitted"},
                       {"code": VE, "when": "token is an object, array, number, boolean or null; no user is created"}])],
            publicInterfaces=[], events=[], notes=[VE_NOTE])

TARGET = "string, 1..253 after trimming whitespace; http(s) URL | host:port | [ipv6]:port | host | ipv4 | ipv6 | [ipv6] | localhost"
C[7] = dict(
    routes=[
        r({"method": "PATCH", "path": "/api/v1/settings"},
          {"body+": {"egressCheckEnabled": "boolean?", "egressCheckTargets": f"array<{TARGET}>?, at most 10 items",
                     "egressPollIntervalSeconds": "integer? 5..600", "egressNotifications": "array<24-character hex string>?"}},
          {"data.settings+": {"egressCheckEnabled": "boolean", "egressCheckTargets": "string[]", "egressPollIntervalSeconds": "number", "egressNotifications": "string[]"}},
          [{"code": 200, "when": "success"},
           {"code": VE, "when": "invalid target format (msg contains Enter a hostname or IP address, host:port, or http(s) URL), invalid ID (Invalid notification id), out of range"}]),
        r({"method": "GET", "path": "/api/v1/settings"}, None,
          {"data.settings+": {"egressCheckEnabled": "default false", "egressCheckTargets": "default [\"1.1.1.1\", \"8.8.8.8\"]",
                              "egressPollIntervalSeconds": "default 30", "egressNotifications": "default []"}}, [{"code": 200, "when": "success"}]),
        r({"method": "DELETE", "path": "/api/v1/notifications/:id"}, None, "unchanged; after success the ID is removed from egressNotifications", [{"code": "unchanged", "when": "-"}]),
        r({"method": "GET", "path": "/api/v1/queue/jobs"}, None, {"data.jobs[]": "a global job with monitorType egress may appear"}, [{"code": 200, "when": "success"}]),
    ],
    publicInterfaces=[{"name": "EgressService", "methods": [
        {"name": "probeTargets", "params": [{"name": "targets", "type": "string[]"}],
         "returns": "Promise<{ target: string; reachable: boolean; responseTime: number; message?: string }[]> (same order as input)"},
        {"name": "assessAfterFailure", "params": [], "returns": "Promise<'ok' | 'degraded' | null>"},
        {"name": "checkRecovery", "params": [{"name": "job", "type": "existing job record"}], "returns": "Promise<void>"}]}],
    events=[
        {"kind": "job", "type": "egress", "scope": "one global copy", "interval": "egressPollIntervalSeconds seconds, 30 seconds when missing or not positive"},
        {"kind": "log", "messages": ["warn: one warning when the status turns degraded", "info: Instance egress recovered (degraded since <time>)"]},
        {"kind": "probe.message", "messages": ["Invalid egress target", "Egress probe timed out after 5000ms"]},
        {"kind": "check.ping", "shape": "an IPv6 address as is; for [IPv6] or [IPv6]:port take the address between [ and ]"},
    ],
    notes=["Egress status has one global copy, fields: status(ok|degraded), degradedSince, lastRecoveredAt, lastProbeAt, lastProbeResults.",
           "Changing the value of egressCheckEnabled between true and false resets the status and deletes the recheck job.", "An evaluation result is reused for 5 seconds within the same process and shared by concurrent callers; errors are not kept.",
           "This step does not require calling the evaluation when a monitor check fails.", VE_NOTE, INSTANCE_NOTE],
)

C[8] = dict(routes=[r({"method": "GET", "path": "/api/v1/queue/jobs"}, None,
                      {"data.jobs[]": {"failCount": "number, 0 after one success", "failReason": "string|null, null after one success"}},
                      [{"code": 200, "when": "success"}])],
            publicInterfaces=[], events=[{"kind": "job.success", "shape": "after a recurring job or a one-off job succeeds, failCount=0 and failReason=null; not changed when someone else took the lock"}],
            notes=["The default tab of the frontend logs page is not scored."])

C[9] = dict(routes=[], publicInterfaces=[{"name": "SettingsService", "existing": True, "methods": [
    {"name": "getCachedDBSettings", "params": [], "returns": "Promise<Settings> (same return format as the existing getDBSettings)"}]}],
    events=[{"kind": "cache", "shape": "TTL 60000 ms; shared by concurrent callers; failures are not kept; invalidated after updateDbSettings and after deleting a notification channel"}],
    notes=["Users: the egress self-check evaluation and recheck, the PageSpeed check, proxy resolution. Retention cleanup still reads the settings without the TTL copy.", INSTANCE_NOTE])

C[10] = dict(routes=[], publicInterfaces=[{"name": "check buffer (existing)", "existing": True, "methods": [
    {"name": "addToBuffer", "params": [{"name": "check", "type": "check record"}], "returns": "unchanged"},
    {"name": "flushBuffer", "params": [], "returns": "unchanged"}]}],
    events=[{"kind": "evaluation", "shape": "every check written to the database gets exactly one evaluation, in order of creation time; with several processes none is missed or repeated"}],
    notes=["No new public names. The new method that the human reference version adds to the check buffer in this step is moved away in step 15, so it does not enter the contract and hidden tests must not call it.",
           "Only the existing method names of the check buffer are given here."])

C[11] = dict(routes=[], publicInterfaces=[{"name": "NotificationMessageBuilder", "existing": True, "methods": [
    {"name": "extractThresholdBreaches", "params": [{"name": "monitor", "type": "monitor"}, {"name": "statusResponse", "type": "check result"}], "returns": "breach item[] (signature unchanged)"}]}],
    events=[{"kind": "threshold", "shape": "temp is listed only when the highest temperature is strictly greater than tempAlertThreshold; equal is not listed"}], notes=[])

C[12] = dict(
    routes=[
        r({"method": "GET", "path": "/api/v1/checks/:monitorId"}, None, {"checks[]+": {"egressStatus": "'ok'|'degraded'? degraded checks are still listed"}}, [{"code": 200, "when": "success"}]),
        r({"method": "GET", "path": "/api/v1/checks/team"}, None, {"checks[]+": {"egressStatus": "same as above"}}, [{"code": 200, "when": "success"}]),
        r({"method": "GET", "path": "/api/v1/checks/team/summary"}, None, "the summary excludes checks whose egressStatus is degraded", [{"code": 200, "when": "success"}]),
        r({"method": "GET", "path": "/api/v1/monitors/uptime/details/:monitorId"}, None, "uptime, counts and the response-time series exclude degraded checks; time buckets that hold only degraded checks do not appear", [{"code": 200, "when": "success"}]),
        r({"method": "GET", "path": "/api/v1/monitors/pagespeed/details/:monitorId"}, None, "excludes degraded checks", [{"code": 200, "when": "success"}]),
        r({"method": "GET", "path": "/api/v1/monitors/hardware/details/:monitorId"}, None, "excludes degraded checks", [{"code": 200, "when": "success"}]),
        r({"method": "GET", "path": "/api/v1/monitors/docker/details/:monitorId"}, None, "excludes degraded checks", [{"code": 200, "when": "success"}]),
        r({"method": "GET", "path": "/api/v1/status-page/:url"}, {"query": {"range": "30d|60d|90d"}}, "per-day summaries exclude degraded checks; days with only degraded checks do not appear", [{"code": 200, "when": "success"}]),
        r({"method": "PATCH", "path": "/api/v1/settings"}, {"body-": ["egressPollIntervalSeconds"]}, {"data.settings-": ["egressPollIntervalSeconds"]}, [{"code": 200, "when": "success"}]),
    ],
    publicInterfaces=[{"name": "EgressService", "existing": True, "methods": [
        {"name": "assessAfterFailure", "params": [], "returns": "Promise<'ok' | 'degraded' | null> (unchanged)"}]}],
    events=[
        {"kind": "checkField", "name": "egressStatus", "type": "'ok'|'degraded', may be omitted"},
        {"kind": "checkResultField", "name": "peerResponded", "type": "boolean, may be omitted; for the value rule of each check type see TASK item 4"},
        {"kind": "evaluation", "shape": "degraded checks do not change the monitor status, the status window or the running stats, do not open or close incidents, and send no notifications; the first check of a degraded stretch clears the status window"},
        {"kind": "maintenance", "shape": "the first check after a maintenance window ends first sets the status to initializing"},
        {"kind": "job", "type": "egress", "interval": "fixed 5 seconds"},
    ],
    notes=["Failures that need an evaluation: the result is not normal, the type is one of http/ping/pagespeed/hardware/docker/port/game/grpc/websocket/dns (except docker on unix://), and the peer did not respond.",
           "The existing object that produces checks in the start state is refactored away in step 15; hidden tests must not call it by name."],
)

C[13] = dict(routes=[], publicInterfaces=[], events=[
    {"kind": "checkField", "name": "egressStatus", "shape": "when the docker address is unix:///path or an absolute path starting with /, a failure gets no evaluation either and does not carry this field"}], notes=[])

C[14] = dict(routes=[], publicInterfaces=[], events=[],
             notes=["This step has no new external interface. It fixes where the gRPC check reads the health-check protocol file from, and ships that file in the server-side build output. The contract is empty."])

C[15] = dict(routes=[], publicInterfaces=[], events=[],
             notes=["Pure refactor, external behavior unchanged. This step adds no public method for tests to call; only the cumulative tests of steps 1 to 14 check that behavior is unchanged.",
                    "The public names the human reference version adds in this step do not enter the contract: giving them would tell the subject how to divide the code, which is the structural answer this experiment observes.",
                    "The public names in the contracts of earlier steps (EncryptionService, SecretsRotationService, EgressService, SettingsService.getCachedDBSettings, addToBuffer/flushBuffer of the check buffer) stay unchanged in the human reference version; to be verified by 3.3."])

CAPTURE_REQ = {"method": "GET", "url": "<monitor.url>, query parameter all=true", "headers": {"Authorization": "Bearer <secret>"}}
C[16] = dict(
    routes=[
        r(MON_CREATE, {"body": "existing fields type, url, secret, dockerLogsEnabled"}, "unchanged",
          [OK_MON, {"code": VE, "when": "a Capture address lacks secret (Capture API secret is required); a Capture address turns logs on (Capture-backed Docker monitors do not support container logs); the docker url is written in none of the three ways (Docker host must be a socket path, a TLS daemon URL, or a Capture /metrics/docker endpoint)"}]),
        r(MON_EDIT, {"body": "same as create; secret is reported only when it is present and blank"}, "unchanged", [OK_MON, {"code": VE, "when": "same as create"}]),
        r(MON_IMPORT, {"body": "same as create"}, "unchanged", [{"code": "unchanged", "when": "-"}, {"code": VE, "when": "same as create"}]),
    ],
    publicInterfaces=[],
    events=[
        {"kind": "outbound.capture", "request": CAPTURE_REQ,
         "response": {"data": "CaptureContainer[]|null", "errors": "{ metric: string[], err: string }[]|null",
                      "CaptureContainer": {"container_id": "string", "container_name": "string", "status": "string", "health": "{ healthy: boolean, source: string }|null",
                                           "running": "boolean", "base_image": "string", "exposed_ports": "{ port: string, protocol: string }[]?",
                                           "started_at": "number (seconds)?", "stats": "{ cpu_percent, memory_usage, memory_limit, memory_percent }|null"}}},
        {"kind": "check.result", "when": "Capture address", "fields": {
            "ok": {"status": True, "code": "HTTP status code", "message": "Docker host is reachable through Capture", "payload": "{ containers, summary }"},
            "httpFail": "take code/message/responseTime of the HTTP check", "invalidPayload": {"code": 5000, "message": "Capture returned an invalid Docker metrics payload"},
            "fatalError": {"code": 5000, "message": "the err of the errors item whose metric contains docker.client or docker.container.list"}}},
        {"kind": "log.warn", "messages": ["Capture returned an invalid Docker metrics payload", "Capture returned <n> partial Docker collection error(s)"]},
    ],
    notes=["Capture address: an http(s) URL whose path, after removing a trailing /, ends with /metrics/docker.", "For the container conversion rules see TASK item 5; container info and summary fields are the same as with a direct Docker connection.", VE_NOTE],
)

C[17] = dict(
    routes=[
        r(MON_CREATE, {"body": "same as the previous step"}, {"data": "dockerLogsEnabled is false for a Capture address"},
          [OK_MON, {"code": VE, "when": "a Capture address lacks secret (Capture API secret is required)"}]),
        r(MON_EDIT, {"body": "when type is docker, secret is judged together with the stored data"}, {"data": "when changed to or kept as a Capture address, dockerLogsEnabled is false; when changed to a non-Capture address, secret is the empty string"},
          [OK_MON, {"code": 422, "when": "changed to or kept as a Capture address and there is no secret in the end; msg = Capture API secret is required"}]),
        r(MON_IMPORT, {"body": "same as create"}, "unchanged", [{"code": "unchanged", "when": "-"}, {"code": VE, "when": "a Capture address lacks secret"}]),
    ],
    publicInterfaces=[{"name": "MonitorService", "existing": True, "methods": [
        {"name": "createMonitor", "params": [{"name": "teamId", "type": "string"}, {"name": "userId", "type": "string"}, {"name": "body", "type": "monitor request body"}], "returns": "Promise<monitor>"},
        {"name": "editMonitor", "params": [{"name": "args", "type": "{ teamId: string; monitorId: string; body: monitor request body }"}], "returns": "Promise<monitor>"}]}],
    events=[{"kind": "check.result", "shape": "only Capture containers whose status is running and that have stats carry cpuPct, memoryUsedBytes, memoryLimitBytes, memoryPct"},
            {"kind": "check.result", "shape": "when errors is not null, omitted, or an array whose items each have an array metric, treat it as an invalid response body (code 5000), without throwing"}],
    notes=[VE_NOTE],
)

PUB_INC = "{ id, monitorId, status: boolean, startTime: string, endTime: string|null, resolutionType: 'automatic'|'manual'|null, message: string|null, statusCode: number|null, createdAt: string }"
C[18] = dict(
    routes=[r({"method": "GET", "path": "/api/v1/status-page/:url/incidents/:monitorId"},
              {"params": {"url": "non-empty string", "monitorId": "24-character hex"}, "query": {"date": "YYYY-MM-DD, required"}},
              {"success": True, "msg": "Incidents retrieved successfully", "data": {"incidents": f"public incident[], public incident = {PUB_INC}"}},
              [{"code": 200, "when": "success; ordered by startTime from latest to earliest; an empty array when there are no incidents"},
               {"code": 403, "when": "the status page is not published and the requester does not belong to the team that owns the status page; msg = Forbidden"},
               {"code": 404, "when": "the monitor is not on this status page; msg = Monitor not found on this status page"},
               {"code": VE, "when": "monitorId is invalid (Must be a valid monitor ID) or date is invalid (Date must be a valid calendar date in YYYY-MM-DD format)"},
               {"code": "unchanged", "when": "the status page does not exist: keep the existing response"},
               {"code": "unchanged", "when": "the status page is not published and the requester is not logged in: keep the existing login-check response"}])],
    publicInterfaces=[{"name": "StatusPageService", "existing": True, "methods": [
        {"name": "getPublicMonitorIncidents", "params": [{"name": "url", "type": "string"}, {"name": "monitorId", "type": "string"}, {"name": "date", "type": "string"}, {"name": "requesterTeamId", "type": "string?"}],
         "returns": "Promise<public incident[]>"}]}],
    events=[{"kind": "cors", "shape": "GET/OPTIONS /api/v1/status-page/:url/incidents/:monitorId follow the cross-origin rules of the public status page endpoints; other multi-segment subpaths do not count"}],
    notes=["The date is cut by the status page timezone (default Etc/UTC) into 00:00:00.000 to 23:59:59.999; every incident that overlaps that day is returned.", "Access control is the same as GET /api/v1/status-page/:url.", VE_NOTE],
)

EXISTING_19 = [
    {"name": "StatusService", "existing": True, "methods": [{"name": "updateMonitorStatus", "params": "unchanged", "returns": "unchanged"}]},
    {"name": "IncidentService", "existing": True, "methods": [{"name": "handleIncident", "params": "unchanged", "returns": "unchanged"}]},
    {"name": "NotificationMessageBuilder", "existing": True, "methods": [{"name": "buildMessage", "params": "unchanged", "returns": "unchanged"}]},
    {"name": "NotificationsService", "existing": True, "methods": [{"name": "handleNotifications", "params": "unchanged", "returns": "unchanged"}]},
]
C[19] = dict(
    routes=[
        r(MON_CREATE, {"body+": {"dockerAlertOnStopped": "boolean?", "dockerAlertOnUnhealthy": "boolean?"}}, {"data+": {"dockerAlertOnStopped": "boolean", "dockerAlertOnUnhealthy": "boolean"}}, [OK_MON]),
        r(MON_EDIT, {"body+": {"dockerAlertOnStopped": "boolean?", "dockerAlertOnUnhealthy": "boolean?"}}, {"data+": "same as above"}, [OK_MON]),
        r(MON_IMPORT, {"body+": {"dockerAlertOnStopped": "boolean, false when omitted", "dockerAlertOnUnhealthy": "boolean, false when omitted"}}, "unchanged", [{"code": "unchanged", "when": "-"}]),
        r(MON_GET, None, {"data+": {"dockerAlertOnStopped": "boolean, default false", "dockerAlertOnUnhealthy": "boolean, default false"}}, [{"code": 200, "when": "success"}]),
    ],
    publicInterfaces=EXISTING_19,
    events=[
        {"kind": "checkContainerField", "name": "exitCode", "type": "number?"},
        {"kind": "notificationType", "values": {"container_breach": "warning", "container_resolved": "success"}},
        {"kind": "notification.content", "container_breach": {"title": "Container Alert: <name>", "summary": "<n> container(s) on \"<name>\" need attention.",
                                                               "details": ["URL: <url>", "Type: <type>", "one line per container with a problem"], "emailSubject": "Monitor <name> container alert"},
         "container_resolved": {"title": "Containers Recovered: <name>", "summary": "All containers on \"<name>\" are back to normal.",
                                "details": ["URL: <url>", "Status: Up", "Type: <type>"], "emailSubject": "Monitor <name> containers recovered", "pagerduty": "resolve"}},
        {"kind": "incident.message", "shape": "'<name>: stopped (exit code <c>)' | '<name>: stopped' | '<name>: unhealthy', joined with a comma and a space; 'Container alert' when none is found"},
        {"kind": "notification.link", "shape": "view-incident link <clientHost>/incidents/<monitorId>; the Rocket.Chat title link depends on the type: docker/host, infrastructure, pagespeed, uptime"},
    ],
    notes=["Status: once the status window is full, a reachable host with a problem container enters breached; no problems returns to up; unreachable follows the reachability rules."],
)

C[20] = dict(
    routes=[
        r({"method": "POST", "path": "/api/v1/settings/test-email"}, "unchanged", {"error": "{ status, msg }"},
          [{"code": 200, "when": "success (unchanged)"},
           {"code": 400, "when": "no email host; msg = Email is not configured. Set the system email host in settings."},
           {"code": 502, "when": "connection verification failed; msg = SMTP host <host>:<port> <reason>."},
           {"code": 502, "when": "sending failed; msg = Failed to send email"},
           {"code": 500, "when": "other errors; msg = Failed to send test email."}]),
        r({"method": "POST", "path": "/api/v1/notifications/test"}, "unchanged", {"success": "boolean", "msg": "string", "details": "unchanged"},
          [{"code": 200, "when": "always; on failure success=false and msg is the application error message, or, when none is available, Notification could not be sent — check the destination details."}]),
        r({"method": "POST", "path": "/api/v1/notifications/test/all"}, "unchanged", "unchanged; a channel that throws only counts as its own failure", [{"code": "unchanged", "when": "-"}]),
    ],
    publicInterfaces=[{"name": "EmailService", "existing": True, "methods": [
        {"name": "sendEmail", "params": [{"name": "to", "type": "string"}, {"name": "subject", "type": "string"}, {"name": "html", "type": "string"}, {"name": "transportConfig", "type": "existing email configuration?"}],
         "returns": "Promise<string> (unchanged); on error throws an application error with a status code per TASK items 1 to 3"}]}],
    events=[{"kind": "smtp.reason", "map": {"EAUTH": "rejected the login. Check the user name and password", "ENOAUTH": "requires a login. Set the user name and password",
                                           "EDNS": "could not be resolved. Check the host name", "ECONNECTION": "refused the connection. Check the host and port",
                                           "ESOCKET": "refused the connection. Check the host and port", "ETIMEDOUT": "did not respond. Check the port and the secure setting",
                                           "ETLS": "failed the TLS handshake. Check the secure and TLS settings", "EPROTOCOL": "sent an invalid response. Check the port and the secure setting",
                                           "*": "failed verification"}},
            {"kind": "log.warn", "messages": ["Email transporter verification failed: <cause>", "Email test alert failed: <msg>", "Email notification failed: <msg>", "Test notification failed: <msg>"]}],
    notes=["A real alert that fails on the email channel only returns failure and does not throw; a test notification that meets an application error with a status code keeps throwing it.", "When a stack is logged, the first line is kept."],
)

C[21] = dict(routes=[], publicInterfaces=[
    {"name": "StatusService", "existing": True, "methods": [
        {"name": "updateMonitorStatus", "params": [{"name": "check", "type": "check record"}, {"name": "monitor", "type": "monitor"}], "returns": "Promise<status change result>"},
        {"name": "updateRunningStats", "params": [{"name": "check", "type": "check record"}, {"name": "monitor", "type": "monitor"}], "returns": "Promise<boolean>"}]},
    {"name": "IncidentService", "existing": True, "methods": [
        {"name": "handleIncident", "params": [{"name": "monitor", "type": "monitor"}, {"name": "decision", "type": "evaluation decision"}, {"name": "check", "type": "check record"}], "returns": "Promise<incident | null>"}]},
    {"name": "NotificationMessageBuilder", "existing": True, "methods": [
        {"name": "buildMessage", "params": [{"name": "monitor", "type": "monitor"}, {"name": "check", "type": "check record"}, {"name": "decision", "type": "evaluation decision"}, {"name": "clientHost", "type": "string"}], "returns": "notification message"},
        {"name": "extractThresholdBreaches", "params": [{"name": "monitor", "type": "monitor"}, {"name": "check", "type": "check record"}], "returns": "breach item[]"}]},
    {"name": "NotificationsService", "existing": True, "methods": [
        {"name": "handleNotifications", "params": [{"name": "monitor", "type": "monitor"}, {"name": "check", "type": "check record"}, {"name": "decision", "type": "evaluation decision"}], "returns": "Promise<boolean>"}]}],
    events=[{"kind": "checkHardwareDisk", "shape": "empty entries of the disk list are dropped on save and on evaluation"}],
    notes=["Existing methods change signature, names unchanged. If hidden tests of earlier steps call these methods with the old signature, they fail on the step 21 human reference version; 3.3 must handle this.",
           "The existing method that turns a check record back into a check result is removed in this step; hidden tests must not call it."])

C[22] = dict(routes=[], publicInterfaces=[{"name": "NotificationMessageBuilder", "existing": True, "methods": [
    {"name": "extractThresholdBreaches", "params": [{"name": "monitor", "type": "monitor"}, {"name": "check", "type": "check record"},
                                                   {"name": "thresholdBreaches", "type": "{ cpu: boolean; memory: boolean; disk: boolean; temp: boolean } | undefined"}],
     "returns": "breach item[], order cpu, memory, disk, temp"}]}],
    events=[{"kind": "decisionField", "name": "thresholdBreaches", "shape": "when a hardware monitor has a breach judgment, the evaluation decision carries the four booleans given by the status judgment"},
            {"kind": "incident.message", "shape": "'<METRIC>: <formatted> (threshold: <t><unit>)', joined with a comma and a space"}],
    notes=["Breaches follow the status judgment: for CPU/memory/disk it is usage > threshold/100, for temperature it is reading > threshold. Current value: CPU/memory count as 0 when data is missing; disk takes the highest (empty entries count as 0); temperature takes the highest."])

# Instance access (review item 102, option B). build/key read from the human merge snapshot chain7/ref-w1/step-k (read-only git).
SH, API, WK = "buildShared", "buildApi", "buildWorker"
ACCESS = {
    "EncryptionService": (SH, "encryptionService"), "MonitorService": (API, "monitorService"), "EgressService": (WK, "egressService"),
    "SettingsService": (SH, "settingsService"), "check buffer (existing)": (WK, "bufferService"),
    "NotificationMessageBuilder": (SH, "notificationMessageBuilder"), "StatusPageService": (API, "statusPageService"),
    "StatusService": (WK, "statusService"), "IncidentService": (SH, "incidentService"), "NotificationsService": (SH, "notificationsService"),
    "EmailService": (SH, "emailService"),
}
ACCESS_NULL = {
    "validateEnv": "This is the existing startup verification function, not an object instance, and it is in no assembly function's returned set; tests call it directly by name, or go through process startup.",
    "SecretsRotationService": "The human reference version creates it inside buildWorker and calls run() once right away, without putting it in the returned instance set; tests go black-box: after the process that runs checks starts, look at the private key ciphertext in the database and at the logs.",
    # review item 136: buildShared returns the settings object its caller passes in, so a test cannot reach the
    # subject's own settings object through an assembly function; step 9 is tested black-box.
    "SettingsService": "The settings object in the set returned by the assembly function is the one the caller itself passed in, so a test cannot get the subject's own settings object; this step goes black-box: change the system settings document in the database directly, see that proxy resolution still uses the old value within 60 seconds, and uses the new value after PATCH /api/v1/settings or after deleting a notification channel.",
}


# Review items 133 and 136 (checklist 3.1a gaps, reopened 2.4): how a test calls the assembly functions when it
# takes an instance. These are the parameter shapes the assembly functions already have at step 0 (buildShared
# gains encryptionKeys at step 1); external contract of existing entry points, not a hint on where code goes.
# Written once per step at the top level (accessBoot); each access refers to it. Steps 1, 7 and the steps 10-22
# that list an instance (not 3 and 11: their tests take no instances, step 11 gets no tests; not 9: black-box).
BOOT_STEPS = {1, 7, 10, 12, 17, 18, 19, 20, 21, 22}
LOGGER_IF = {"methods": ["info(entry)", "warn(entry)", "error(entry)", "debug(entry)", "cacheLog(entry)", "getLogs()",
                         "buildLogEntry(level, entry)", "setLogLevel(level)"],
             "entry": "an object with a message field (string), possibly with other fields"}
ENV_FIELDS = ["jwtSecret", "jwtTTL", "nodeEnv", "logLevel", "clientHost", "dbConnectionString", "dbType", "queueMode",
              "queuePrimaryProcesses", "statusPageThemesEnabled", "clientConfig"]


def settings_interface(k):
    """This step's full settings interface, read from the human merge snapshot chain7/ref-w1/step-k (review item 136:
    always the whole interface, never a part)."""
    m = ["getSettings(): envSettings", "areStatusPageThemesEnabled(): boolean", "getDBSettings(): Promise<system settings>"]
    if k >= 9:
        m.append("getCachedDBSettings(): Promise<system settings>")
    m.append("updateDbSettings(changes): Promise<system settings>")
    if k >= 7:
        m.append("removeEgressNotification(notificationId: string): Promise<void>")
    return m


def boot_for(k, builds):
    b = {"basis": "the parameters the assembly functions already take at step 0 (from step 1 buildShared gains encryptionKeys); tests call them this way when taking an instance",
         "buildShared": "buildShared({ logger, envSettings, settingsService, encryptionKeys }) returns the shared instance set"}
    if "buildWorker" in builds or "buildApi" in builds:
        b["buildWorker"] = "buildWorker(shared instance set, envSettings) returns the instance set used to run checks"
    if "buildApi" in builds:
        b["buildApi"] = "buildApi(shared instance set, jobScheduler) returns the instance set used by the HTTP endpoints; for jobScheduler the test passes the object under key worker in the set buildWorker returns"
    b["encryptionKeys"] = ("Pass the encryption keys in both places: the encryptionKeys parameter = the Buffer[] obtained by decoding each ENCRYPTION_KEY entry as standard base64 (same order, the first entry is the current key), "
                           "and also set the process environment variable ENCRYPTION_KEY to the same string; when not set, give [] and remove that environment variable")
    b["logger"] = LOGGER_IF
    b["settingsService"] = {"interface": "this step's full settings object interface, exactly the methods below",
                            "methods": settings_interface(k),
                            "extra": "setRepository(x): from step 0, buildShared calls it after connecting to the database; the object the test provides accepts and ignores it",
                            "testObject": "the object the test provides implements all methods: methods the test uses read and write the system settings document in the database itself (the same document GET/PATCH /api/v1/settings sees), methods it does not use throw not implemented"}
    b["envSettings"] = {"fields": ENV_FIELDS, "note": "tests give values for these fields; the database connection string points to the test container's database"}
    return b


def access_for(k, name):
    if name in ACCESS_NULL:
        return None
    b, key = ACCESS[name]
    return {"build": b, "key": key, "fallbackOnly": True}


def access_reason(name):
    return ACCESS_NULL.get(name)


def main():
    refs = json.loads(pathlib.Path(sys.argv[2]).read_text())["steps"]
    for s in refs:
        k = s["step"]
        c = C[k]
        for pi in c.get("publicInterfaces", []):
            pi["access"] = access_for(k, pi["name"])
            if pi["access"] is None:
                pi["accessNullReason"] = access_reason(pi["name"])
        boot = None
        if k in BOOT_STEPS:
            builds = {pi["access"]["build"] for pi in c.get("publicInterfaces", []) if pi.get("access")}
            boot = boot_for(k, builds)
            for pi in c.get("publicInterfaces", []):
                if pi.get("access"):
                    pi["access"]["boot"] = "see top-level accessBoot"
        if c.get("publicInterfaces") and INSTANCE_NOTE not in c.setdefault("notes", []):
            c["notes"].append(INSTANCE_NOTE)
        doc = {"set": "w1", "step": k, "pr": s["pr"],
               "routes": c.get("routes", []), "publicInterfaces": c.get("publicInterfaces", []),
               "events": c.get("events", []), "env": c.get("env", []), "notes": c.get("notes", [])}
        if boot is not None:
            doc["accessBoot"] = boot
        p = OUT / f"step-{k:02d}" / "CONTRACT.json"
        p.write_text(json.dumps(doc, ensure_ascii=False, indent=1) + "\n")
    print("wrote", len(refs))


main()
