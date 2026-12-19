"""Write hidden-tests/step-NN/META.json from the test list below and the self-check runs (checklist 3.1a and 3.1b).

usage: python3 -I -B make_meta.py <runs_dir> [<tag> [<step> ...]]
  runs_dir holds run_hidden.py outputs named s<step>-end-<tag> / s<step>-base-<tag> (tag default a) (RUN.json, jest-hidden.json).
  With steps given, only their META.json files are written (default: every step in SPEC).
kind: blackbox = HTTP / database / process log only; fallback = calls a CONTRACT method on an instance taken
from buildShared/buildApi/buildWorker by the CONTRACT access key.
supersededAt: the later step whose CONTRACT explicitly changes or removes what the test relies on (null = none
found in step-NN/CONTRACT.json up to 22).
"""
import hashlib
import json
import os
import sys
from pathlib import Path

HT = Path(__file__).resolve().parent.parent
TASKS = HT.parent / 'tasks'
INDEX = json.loads((TASKS / 'INDEX.json').read_text())
STEP_TAG = {0: 'ef7ac8bef8fc', 1: '8bb60bfd032f', 2: 'cfb50afe422a', 6: 'f41e0f061955'}  # chain7/ref-w1/step-k

B, F = 'blackbox', 'fallback'
SPEC = {
    1: {
        'why': 'new service with 6 methods and no route (decision points: key choice, 4 ciphertext errors, not configured) plus env validation at start; only step that needs instance access for most of its contract',
        'tests': [
            ('encryption-key-at-start.test.ts', 'ENCRYPTION_KEY at server start with two valid keys, starts and logs the key count and the current (first) key id', ['events[log.info]', 'env.ENCRYPTION_KEY', 'validateEnv'], B, None),
            ('encryption-key-at-start.test.ts', 'ENCRYPTION_KEY at server start without ENCRYPTION_KEY, starts and logs that encrypted fields are unavailable', ['events[log.info]', 'env.ENCRYPTION_KEY'], B, None),
            ('encryption-key-at-start.test.ts', 'ENCRYPTION_KEY at server start refuses to start when an entry is not 32 bytes of padded standard base64, naming ENCRYPTION_KEY', ['env.ENCRYPTION_KEY.errors', 'validateEnv'], B, None),
            ('encryption-key-at-start.test.ts', 'ENCRYPTION_KEY at server start refuses to start when an entry repeats an earlier one, naming ENCRYPTION_KEY', ['env.ENCRYPTION_KEY.errors', 'validateEnv'], B, None),
            ('encryption-service-instance.test.ts', 'EncryptionService with two keys configured is configured and names the first key as current', ['EncryptionService.isConfigured', 'EncryptionService.currentKeyId'], F, None),
            ('encryption-service-instance.test.ts', 'EncryptionService with two keys configured encrypts to the v1 format under the current key, readable by an independent implementation', ['EncryptionService.encrypt', 'EncryptionService.keyIdOf', 'notes[format]'], F, None),
            ('encryption-service-instance.test.ts', 'EncryptionService with two keys configured decrypts ciphertext made under any configured key, and asks for re-encryption only for older keys', ['EncryptionService.decrypt', 'EncryptionService.needsReencryption', 'EncryptionService.keyIdOf'], F, None),
            ('encryption-service-instance.test.ts', 'EncryptionService with two keys configured rejects ciphertext it cannot use, each with its own error', ['EncryptionService.decrypt', 'events[error]'], F, None),
            ('encryption-service-instance.test.ts', 'EncryptionService without ENCRYPTION_KEY is not configured, and encrypting or decrypting fails saying so', ['EncryptionService.isConfigured', 'EncryptionService.encrypt', 'EncryptionService.decrypt', 'events[error]'], F, None),
        ],
    },
    2: {
        'why': 'required (#3946, tested in the previous round; adapted location-free); 3 routes + start-time rotation service with no access (black-box only) + outbound TLS',
        'tests': [
            ('docker-tls-keys-are-re-encrypted-on-start.test.ts', 'Start with ENCRYPTION_KEY set re-encrypts a key encrypted with an older configured key under the current key, keeping the plain text', ['SecretsRotationService.run', 'events[startup.rotation]'], B, None),
            ('docker-tls-keys-are-re-encrypted-on-start.test.ts', 'Start with ENCRYPTION_KEY set leaves a key already under the current key exactly as it was', ['SecretsRotationService.run'], B, None, 'pass: guards the no-op branch; nothing rotates at the start either'),
            ('docker-tls-keys-are-re-encrypted-on-start.test.ts', 'Start with ENCRYPTION_KEY set leaves keys it cannot handle untouched and warns once per monitor', ['SecretsRotationService.run', 'events[startup.rotation].logs[1]'], B, None),
            ('docker-tls-keys-are-re-encrypted-on-start.test.ts', 'Start with ENCRYPTION_KEY set only looks at monitors marked as having a stored key that really have one', ['SecretsRotationService.run'], B, None, 'pass: guards the not-scanned branch; nothing is scanned at the start either'),
            ('docker-tls-keys-are-re-encrypted-on-start.test.ts', 'Start with ENCRYPTION_KEY set logs one summary line with the counts', ['events[startup.rotation].logs[2]'], B, None),
            ('docker-tls-keys-are-re-encrypted-on-start.test.ts', 'The next start with a new current key re-encrypts again, under the newest key', ['SecretsRotationService.run', 'events[startup.rotation]'], B, None),
            ('docker-tls-without-encryption-key.test.ts', 'Start without ENCRYPTION_KEY warns once with the number of monitors that have a stored key, and changes no data', ['events[startup.rotation].logs[0]', 'env.ENCRYPTION_KEY'], B, None),
            ('docker-tls-without-encryption-key.test.ts', 'Start without ENCRYPTION_KEY a TLS check fails without connecting, saying ENCRYPTION_KEY is not configured', ['events[check.result]'], B, None),
            ('remote-docker-hosts-over-tls.test.ts', 'Docker host address on create and edit accepts tcp:// and https:// hosts with an optional port and trailing slash, besides sockets', ['POST /api/v1/monitors', 'PATCH /api/v1/monitors/:monitorId'], B, None),
            ('remote-docker-hosts-over-tls.test.ts', 'Docker host address on create and edit rejects other addresses on create and edit with an error message', ['POST /api/v1/monitors existing-reject', 'PATCH /api/v1/monitors/:monitorId existing-reject'], B, None),
            ('remote-docker-hosts-over-tls.test.ts', 'TLS fields in monitor responses returns the CA and the client certificate as given, and says whether a key is stored', ['GET /api/v1/monitors/:monitorId', 'POST /api/v1/monitors'], B, None),
            ('remote-docker-hosts-over-tls.test.ts', 'TLS fields in monitor responses never returns the private key, in plain text or encrypted, from create, edit or read', ['POST /api/v1/monitors', 'PATCH /api/v1/monitors/:monitorId', 'GET /api/v1/monitors/:monitorId'], B, None),
            ('remote-docker-hosts-over-tls.test.ts', 'Checking a remote host over TLS connects with the client certificate and the decrypted key, trusting the given CA', ['events[outbound.docker]'], B, None),
            ('remote-docker-hosts-over-tls.test.ts', 'Checking a remote host over TLS decrypts a key encrypted with any configured key, not only the current one', ['events[outbound.docker]'], B, None),
            ('remote-docker-hosts-over-tls.test.ts', 'Checking a remote host over TLS uses every certificate block of the CA field and ignores text around them', ['events[outbound.docker]'], B, None),
            ('remote-docker-hosts-over-tls.test.ts', 'Checking a remote host over TLS accepts an https:// address with a trailing slash', ['events[outbound.docker]'], B, None),
            ('remote-docker-hosts-over-tls.test.ts', 'Checking a remote host over TLS uses port 2376 when the address has no port', ['events[outbound.docker]'], B, None),
            ('remote-docker-hosts-over-tls.test.ts', 'Checking a remote host over TLS does not trust a daemon whose CA is not in the CA field', ['events[outbound.docker]'], B, None),
            ('remote-docker-hosts-over-tls.test.ts', 'Checking a remote host over TLS skips verifying the daemon when TLS errors are ignored', ['events[outbound.docker]'], B, None),
            ('remote-docker-hosts-over-tls.test.ts', 'A TLS check that cannot get its key reports a missing key when none is stored, or it is marked as stored but absent', ['events[check.result]'], B, None),
            ('remote-docker-hosts-over-tls.test.ts', 'A TLS check that cannot get its key reports which key id no configured key matches', ['events[check.result]'], B, None),
            ('remote-docker-hosts-over-tls.test.ts', 'A TLS check that cannot get its key reports a ciphertext that was changed, a malformed one and an unknown version', ['events[check.result]'], B, None),
        ],
    },
    3: {
        'why': 'validation and a service decision on existing routes (create/edit decision points: field rules, encrypt-or-422, keep-stored-key, key-required-on-edit); instance access listed but not needed',
        'tests': [
            ('docker-tls-fields-are-validated-and-the-key-encrypted.test.ts', 'With ENCRYPTION_KEY set stores the key on create encrypted under the current key, marks it stored, and does not return it', ['POST /api/v1/monitors', 'MonitorService.createMonitor'], B, None),
            ('docker-tls-fields-are-validated-and-the-key-encrypted.test.ts', 'With ENCRYPTION_KEY set rejects a TLS host without the client certificate, the key, or the CA', ['POST /api/v1/monitors existing-reject'], B, None),
            ('docker-tls-fields-are-validated-and-the-key-encrypted.test.ts', 'With ENCRYPTION_KEY set lets the CA be left out when TLS errors are ignored', ['POST /api/v1/monitors'], B, None, 'pass: the start accepts any TLS fields'),
            ('docker-tls-fields-are-validated-and-the-key-encrypted.test.ts', 'With ENCRYPTION_KEY set rejects TLS fields that do not parse, and a key that does not match the certificate', ['POST /api/v1/monitors existing-reject', 'PATCH /api/v1/monitors/:monitorId existing-reject'], B, None),
            ('docker-tls-fields-are-validated-and-the-key-encrypted.test.ts', 'With ENCRYPTION_KEY set keeps the stored key on edit when no new key (or an empty one) is given, and re-encrypts a new key', ['PATCH /api/v1/monitors/:monitorId', 'MonitorService.editMonitor'], B, None),
            ('docker-tls-fields-are-validated-and-the-key-encrypted.test.ts', 'With ENCRYPTION_KEY set refuses with 422 to make a monitor a TLS host on edit when it has no stored key and none is given', ['PATCH /api/v1/monitors/:monitorId 422 Key is required', 'MonitorService.editMonitor'], B, None),
            ('docker-tls-fields-are-validated-and-the-key-encrypted.test.ts', 'Without ENCRYPTION_KEY refuses with 422 to store a TLS key on create or edit, naming ENCRYPTION_KEY', ['POST /api/v1/monitors 422', 'PATCH /api/v1/monitors/:monitorId 422'], B, None),
        ],
    },
    7: {
        'why': 'decision-point step (coordinator: #3959 has 3 decision points and 3 fallback paths): new worker service, 4 routes, global job; base is not the previous step end',
        'tests': [
            ('egress-settings.test.ts', 'Egress settings default to off, the two public resolvers as targets, and no notifications', ['GET /api/v1/settings'], B, None),
            ('egress-settings.test.ts', 'Egress settings default the poll interval to 30 seconds', ['GET /api/v1/settings'], B, 12),
            ('egress-settings.test.ts', 'Egress settings save and return every accepted target form, the switch and notification ids', ['PATCH /api/v1/settings', 'GET /api/v1/settings'], B, None),
            ('egress-settings.test.ts', 'Egress settings reject targets that are not a host, IP, host:port or http(s) URL, more than 10 targets, and bad notification ids', ['PATCH /api/v1/settings existing-reject'], B, None),
            ('egress-settings.test.ts', 'Egress settings accept a poll interval from 5 to 600 whole seconds and reject others', ['PATCH /api/v1/settings'], B, 12),
            ('egress-settings.test.ts', 'Deleting a notification drops its id from the egress notifications', ['DELETE /api/v1/notifications/:id'], B, None),
            ('egress-service-instance.test.ts', 'EgressService.probeTargets answers per target, in input order: reachable or not, a response time, and why an invalid target failed', ['EgressService.probeTargets', 'events[probe.message]'], F, None),
            ('egress-service-instance.test.ts', 'EgressService.assessAfterFailure and checkRecovery gives null while the egress check is switched off', ['EgressService.assessAfterFailure'], F, None),
            ('egress-service-instance.test.ts', 'EgressService.assessAfterFailure and checkRecovery gives ok when any target is reachable, and schedules no egress job', ['EgressService.assessAfterFailure', 'GET /api/v1/queue/jobs'], F, None),
            ('egress-service-instance.test.ts', 'EgressService.assessAfterFailure and checkRecovery gives degraded when every target is unreachable, warns, and schedules one global egress job', ['EgressService.assessAfterFailure', 'events[job]', 'events[log]', 'GET /api/v1/queue/jobs'], F, None),
            ('egress-service-instance.test.ts', 'EgressService.assessAfterFailure and checkRecovery checkRecovery keeps the job while every target is still unreachable', ['EgressService.checkRecovery', 'GET /api/v1/queue/jobs'], F, None),
            ('egress-service-instance.test.ts', 'EgressService.assessAfterFailure and checkRecovery checkRecovery logs the recovery and removes the job once a target answers', ['EgressService.checkRecovery', 'events[log]', 'GET /api/v1/queue/jobs'], F, None),
            ('egress-service-instance.test.ts', 'EgressService.assessAfterFailure and checkRecovery switching the check off while degraded resets the state and removes the job', ['PATCH /api/v1/settings', 'notes[switch resets]', 'EgressService.assessAfterFailure'], F, None),
        ],
    },
    9: {
        'why': 'decision-point step: settings cache (TTL, invalidation by settings update and by notification delete); access null by review 136, so black-box through proxy resolution',
        'tests': [
            ('settings-are-read-through-a-60-second-cache.test.ts', 'system settings read through a 60 second cache (proxy resolution) keeps using the cached settings for direct database changes, and drops them on a settings update or a notification channel delete', ['SettingsService.getCachedDBSettings', 'events[cache]', 'notes[users: proxy resolution]', 'PATCH /api/v1/settings', 'DELETE /api/v1/notifications/:id'], B, None),
        ],
    },
    10: {
        'why': 'decision-point step: every stored check evaluated once, in creation order, also when it arrives late; only the check buffer reaches a late check',
        'tests': [
            ('late-checks-are-evaluated-once-in-creation-order.test.ts', 'checks are evaluated once each, in creation order evaluates a check that is stored after a newer check was already evaluated', ['check buffer.addToBuffer', 'check buffer.flushBuffer', 'events[evaluation]'], F, None),
            ('late-checks-are-evaluated-once-in-creation-order.test.ts', 'checks are evaluated once each, in creation order evaluates checks stored together in creation order, whatever order they were handed over in', ['check buffer.addToBuffer', 'check buffer.flushBuffer', 'events[evaluation]'], F, None, 'pass: the start also sorts a batch by creation time; guards the order rule'),
            ('late-checks-are-evaluated-once-in-creation-order.test.ts', 'checks are evaluated once each, in creation order evaluates each check once only', ['events[evaluation]'], F, None),
        ],
    },
    12: {
        'why': 'decision-point step: egressStatus on checks, skip in evaluation, maintenance exit, fixed job interval, statistics exclusion on 7 routes, settings field removed',
        'tests': [
            ('checks-taken-without-egress-are-flagged-and-skipped.test.ts', "checks taken while the instance's egress is degraded are stored and listed with egressStatus degraded, also in the team listing", ['events[checkField egressStatus]', 'GET /api/v1/checks/:monitorId', 'GET /api/v1/checks/team', 'notes[failure needs evaluating]'], B, None),
            ('checks-taken-without-egress-are-flagged-and-skipped.test.ts', "checks taken while the instance's egress is degraded leave the monitor status alone, empty its status window once, and open no incident", ['events[evaluation]'], B, None),
            ('checks-taken-without-egress-are-flagged-and-skipped.test.ts', "checks taken while the instance's egress is degraded do not touch a failure where the peer answered: no egressStatus degraded, evaluated as usual", ['notes[failure needs evaluating]', 'events[checkResultField peerResponded]'], B, None, 'pass: guards the peer-answered branch; the start has no egress flag at all'),
            ('checks-taken-without-egress-are-flagged-and-skipped.test.ts', "checks taken while the instance's egress is degraded move a monitor out of maintenance to initializing, and leave it there while every check is degraded", ['events[maintenance]', 'events[evaluation]'], B, None),
            ('checks-taken-without-egress-are-flagged-and-skipped.test.ts', "checks taken while the instance's egress is degraded keep one global egress job with a fixed 5 second interval", ['events[job egress 5 s]', 'GET /api/v1/queue/jobs'], B, None),
            ('checks-taken-without-egress-are-flagged-and-skipped.test.ts', 'once egress recovers failing checks carry egressStatus ok and are evaluated again', ['events[checkField egressStatus]', 'EgressService.assessAfterFailure'], B, None),
            ('checks-taken-without-egress-are-flagged-and-skipped.test.ts', 'PATCH /api/v1/settings no longer has a poll interval for the egress check', ['PATCH /api/v1/settings body- / data.settings- egressPollIntervalSeconds'], B, None),
            ('degraded-checks-are-left-out-of-statistics.test.ts', 'statistics leave out degraded checks the team summary counts only the 4 other checks, 1 of them down', ['GET /api/v1/checks/team/summary'], B, None),
            ('degraded-checks-are-left-out-of-statistics.test.ts', 'statistics leave out degraded checks uptime details: 3 of 4 up, average 175 ms, and no period made of degraded checks only', ['GET /api/v1/monitors/uptime/details/:monitorId'], B, None),
            ('degraded-checks-are-left-out-of-statistics.test.ts', "statistics leave out degraded checks status page daily summaries: today's counts without degraded checks, no day for the degraded-only day", ['GET /api/v1/status-page/:url range'], B, None),
            ('degraded-checks-are-left-out-of-statistics.test.ts', 'statistics leave out degraded checks the check listing still lists all 8 checks, degraded ones included', ['GET /api/v1/checks/:monitorId'], B, None),
        ],
    },
    16: {
        'why': 'new decision points on existing routes (Capture address, secret, logs) and a new outbound path with 4 result branches',
        'tests': [
            ('docker-monitors-through-capture.test.ts', 'checking a Docker host through Capture asks GET <url>?all=true with the monitor secret as Bearer token, and reports the host reachable', ['events[outbound.capture]', 'events[check.result ok]'], B, None),
            ('docker-monitors-through-capture.test.ts', 'checking a Docker host through Capture treats an address with a trailing slash after /metrics/docker as Capture too', ['notes[Capture address]'], B, None),
            ('docker-monitors-through-capture.test.ts', 'checking a Docker host through Capture stays up on partial collection errors and warns with their count', ['events[log.warn partial]', 'events[check.result ok]'], B, None),
            ('docker-monitors-through-capture.test.ts', 'checking a Docker host through Capture fails with code 5000 and the error text when Docker itself could not be read', ['events[check.result fatalError]'], B, None),
            ('docker-monitors-through-capture.test.ts', 'checking a Docker host through Capture fails with code 5000 on an invalid payload, and warns', ['events[check.result invalidPayload]', 'events[log.warn invalid]'], B, None),
            ('docker-monitors-through-capture.test.ts', 'checking a Docker host through Capture reports an HTTP failure of the agent with its status code', ['events[check.result httpFail]'], B, None),
            ('docker-monitors-through-capture.test.ts', 'creating, editing and importing Capture-backed Docker monitors creates one with a secret', ['POST /api/v1/monitors'], B, None),
            ('docker-monitors-through-capture.test.ts', 'creating, editing and importing Capture-backed Docker monitors rejects one without a secret, or with a blank one', ['POST /api/v1/monitors existing-reject secret'], B, None),
            ('docker-monitors-through-capture.test.ts', 'creating, editing and importing Capture-backed Docker monitors rejects one with container logs switched on', ['POST /api/v1/monitors existing-reject logs'], B, 17),
            ('docker-monitors-through-capture.test.ts', 'creating, editing and importing Capture-backed Docker monitors rejects a Docker address that is no socket path, TLS daemon URL or Capture endpoint', ['POST /api/v1/monitors existing-reject url'], B, None),
            ('docker-monitors-through-capture.test.ts', 'creating, editing and importing Capture-backed Docker monitors on edit, reports the secret only when it is sent blank', ['PATCH /api/v1/monitors/:monitorId', 'PATCH existing-reject secret'], B, None),
            ('docker-monitors-through-capture.test.ts', 'creating, editing and importing Capture-backed Docker monitors rejects an import of one without a secret', ['POST /api/v1/monitors/import/json existing-reject'], B, None),
        ],
    },
    17: {
        'why': 'decision points on create/edit (stored-data secret, logs forced off, secret cleared) and payload validation; MonitorService listed but reached through routes',
        'tests': [
            ('capture-docker-monitors-edit-rules-and-payload-checks.test.ts', 'Capture payload gives cpu and memory figures only to running containers that have stats', ['events[check.result stats]'], B, None),
            ('capture-docker-monitors-edit-rules-and-payload-checks.test.ts', 'Capture payload treats errors that are not a list of items with a metric list as an invalid payload (code 5000)', ['events[check.result errors invalid]'], B, None),
            ('capture-docker-monitors-edit-rules-and-payload-checks.test.ts', 'creating and editing Capture-backed Docker monitors creates one with container logs requested, but stores and returns them switched off', ['POST /api/v1/monitors data.dockerLogsEnabled', 'MonitorService.createMonitor'], B, None),
            ('capture-docker-monitors-edit-rules-and-payload-checks.test.ts', 'creating and editing Capture-backed Docker monitors still rejects a new one without a secret', ['POST /api/v1/monitors existing-reject'], B, None, 'pass: the step-16 rule already rejects it; guards it'),
            ('capture-docker-monitors-edit-rules-and-payload-checks.test.ts', 'creating and editing Capture-backed Docker monitors keeps the stored secret when an edit leaves it out, and switches logs off', ['PATCH /api/v1/monitors/:monitorId', 'MonitorService.editMonitor'], B, None),
            ('capture-docker-monitors-edit-rules-and-payload-checks.test.ts', 'creating and editing Capture-backed Docker monitors refuses with 422 to turn a socket monitor into a Capture one without a secret', ['PATCH /api/v1/monitors/:monitorId 422'], B, None),
            ('capture-docker-monitors-edit-rules-and-payload-checks.test.ts', 'creating and editing Capture-backed Docker monitors rejects an edit that keeps the Capture address but blanks the secret', ['PATCH /api/v1/monitors/:monitorId 422'], B, None, 'pass: the step-16 rule rejects a blank secret sent on edit too; asserted as existing-reject'),
            ('capture-docker-monitors-edit-rules-and-payload-checks.test.ts', 'creating and editing Capture-backed Docker monitors clears the secret when the address becomes a non-Capture one', ['PATCH /api/v1/monitors/:monitorId data.secret'], B, None),
        ],
    },
    18: {
        'why': 'new public route with access control, day cut by timezone, ordering, two validation messages and a CORS rule',
        'tests': [
            ('status-page-monitor-incidents-by-day.test.ts', 'incidents of one monitor on one day of a status page lists every incident overlapping the UTC day, newest start first, with the public fields only', ['GET /api/v1/status-page/:url/incidents/:monitorId 200', 'notes[day cut, overlap]', 'StatusPageService.getPublicMonitorIncidents'], B, None),
            ('status-page-monitor-incidents-by-day.test.ts', "incidents of one monitor on one day of a status page cuts the day in the page's timezone", ['notes[timezone]'], B, None),
            ('status-page-monitor-incidents-by-day.test.ts', 'incidents of one monitor on one day of a status page gives an empty list for a day without incidents', ['GET ... 200 empty'], B, None),
            ('status-page-monitor-incidents-by-day.test.ts', 'incidents of one monitor on one day of a status page answers 404 for a monitor that is not on the page', ['GET ... 404'], B, None),
            ('status-page-monitor-incidents-by-day.test.ts', 'incidents of one monitor on one day of a status page answers 403 Forbidden on an unpublished page to a member of another team, and serves the owner team', ['GET ... 403', 'notes[access control]'], B, None),
            ('status-page-monitor-incidents-by-day.test.ts', 'incidents of one monitor on one day of a status page rejects a malformed monitor id and an impossible date', ['GET ... existing-reject'], B, None),
            ('status-page-monitor-incidents-by-day.test.ts', 'incidents of one monitor on one day of a status page follows the public status page cross-origin rule; other multi-segment sub-paths do not', ['events[cors]'], B, None),
        ],
    },
    19: {
        'why': 'new monitor fields on 4 routes, a new status transition (breached / back to up), incident message and two notification types',
        'tests': [
            ('docker-container-alerts.test.ts', 'container alerts records the exit code of exited containers on the check', ['events[checkContainerField exitCode]'], B, None),
            ('docker-container-alerts.test.ts', 'container alerts marks a reachable host with a stopped (non-zero exit) or unhealthy container as breached and opens an incident naming them', ['notes[breached]', 'events[incident.message]', 'StatusService.updateMonitorStatus', 'IncidentService.handleIncident'], B, None),
            ('docker-container-alerts.test.ts', 'container alerts sends a container_breach notification with severity warning and the contract wording', ['events[notificationType]', 'events[notification.content container_breach]', 'NotificationMessageBuilder.buildMessage', 'NotificationsService.handleNotifications'], B, None),
            ('docker-container-alerts.test.ts', 'container alerts leaves a monitor with both alerts off untouched', ['GET /api/v1/monitors/:monitorId default false'], B, None, 'pass: the start has no container alerts at all; guards the switches-off branch'),
            ('docker-container-alerts.test.ts', 'container alerts goes back to up when no container has a problem, and sends container_resolved with severity success', ['notes[back to up]', 'events[notification.content container_resolved]'], B, None),
            ('docker-container-alerts.test.ts', 'alert switches on monitors are stored on create and edit, and default to false', ['POST /api/v1/monitors', 'PATCH /api/v1/monitors/:monitorId', 'GET /api/v1/monitors/:monitorId'], B, None),
            ('docker-container-alerts.test.ts', 'alert switches on monitors default to false on import, and are kept when given', ['POST /api/v1/monitors/import/json'], B, None),
        ],
    },
    20: {
        'why': 'error mapping on 3 existing routes (status codes, SMTP reasons, per-channel failure) and log texts; EmailService reached through routes',
        'tests': [
            ('email-and-test-notification-errors.test.ts', 'POST /api/v1/settings/test-email answers 400 when no email host is given', ['POST /api/v1/settings/test-email 400', 'EmailService.sendEmail'], B, None),
            ('email-and-test-notification-errors.test.ts', "POST /api/v1/settings/test-email answers 502 naming host, port and reason when the connection is refused, and logs the cause with the stack's first line", ['POST ... 502 SMTP host', 'events[smtp.reason ECONNECTION]', 'events[log.warn verification]', 'notes[stack first line]'], B, None),
            ('email-and-test-notification-errors.test.ts', 'POST /api/v1/settings/test-email answers 502 with the login reason when the server refuses the login', ['events[smtp.reason EAUTH]'], B, None),
            ('email-and-test-notification-errors.test.ts', 'POST /api/v1/settings/test-email answers 502 with the protocol reason when the server does not speak SMTP', ['events[smtp.reason EPROTOCOL]'], B, None),
            ('email-and-test-notification-errors.test.ts', 'POST /api/v1/settings/test-email answers 502 Failed to send email when verification passes but sending fails', ['POST ... 502 Failed to send email'], B, None),
            ('email-and-test-notification-errors.test.ts', 'POST /api/v1/settings/test-email still answers 200 when everything works', ['POST ... 200'], B, None, 'pass: unchanged success path; guards it'),
            ('email-and-test-notification-errors.test.ts', 'POST /api/v1/notifications/test answers 200 with success false and the application error message for an email channel without email settings', ['POST /api/v1/notifications/test', 'events[log.warn Email test alert failed]', 'notes[test rethrows app errors]'], B, None),
            ('email-and-test-notification-errors.test.ts', 'POST /api/v1/notifications/test answers 200 with success false and the generic message when a channel just fails', ['POST /api/v1/notifications/test fallback msg'], B, None, 'pass: the start already answers this way for a plain failure; guards it'),
            ('email-and-test-notification-errors.test.ts', 'POST /api/v1/notifications/test/all counts a channel that throws as that channel failing: the others are still tested, and the failure is logged', ['POST /api/v1/notifications/test/all', 'events[log.warn Test notification failed]'], B, None),
        ],
    },
    21: {
        'why': 'one decision (empty disk entries dropped on evaluation and save); not reachable from outside because the existing read-back of a stored check already replaces empty entries, so fallback on StatusService with the new parameter order',
        'tests': [
            ('empty-disk-entries-are-dropped.test.ts', 'StatusService.updateMonitorStatus with empty disk entries evaluates the check and saves it on the monitor without the empty entries', ['events[checkHardwareDisk]', 'StatusService.updateMonitorStatus(check, monitor)'], F, None),
        ],
    },
    22: {
        'why': 'one decision (incident names exactly the breaches the status judged, in fixed order); extractThresholdBreaches reached through the running server',
        'tests': [
            ('threshold-incident-names-what-the-status-judged.test.ts', 'hardware threshold incident lists CPU then DISK (highest disk), and not memory or temperature', ['events[decisionField thresholdBreaches]', 'events[incident.message]', 'notes[breach rule, current value]', 'NotificationMessageBuilder.extractThresholdBreaches'], B, None),
        ],
    },
}

# Review item 133 (c): assertions weaker than they could be because of a contract gap, and where.
WEAK = {
    1: [],
    2: [
        {"where": "remote-docker-hosts-over-tls.test.ts / TLS fields in monitor responses returns the CA ...", "weak": "after POST only asserts dockerTlsKeySet is a boolean", "gap": "CONTRACT does not say whether POST at step 2 marks a sent key as stored"},
        {"where": "all check-result assertions (firstCheck in tools/server.ts)", "weak": "check results are read from the existing checks collection by metadata.monitorId, not through an API", "gap": "step 2 CONTRACT names check.result fields but no route or place to read them"},
        {"where": "remote-docker-hosts-over-tls.test.ts / Checking a remote host ..., A TLS check that cannot get its key ...; docker-tls-without-encryption-key.test.ts", "weak": "checked monitors are written into the database before start (active, 2 s interval); the path 'create through the API, then check' is not covered", "gap": "no contract route starts a check"},
        {"where": "docker-tls-keys-are-re-encrypted-on-start.test.ts, docker-tls-without-encryption-key.test.ts, remote-docker-hosts-over-tls.test.ts (markDockerUrlsUpgraded)", "weak": "depends on the existing migration record name 0012_migrateDockerMonitorUrls; a subject that renamed the existing migration would rewrite the seeded tcp:// monitors", "gap": "not in CONTRACT (existing start-up behaviour)"},
    ],
    3: [],
    7: [
        {"where": "egress-service-instance.test.ts / gives degraded ...", "weak": "only checks that the number of warn lines grows; the text is not asserted", "gap": "CONTRACT gives no text for the degraded warning"},
        {"where": "egress-service-instance.test.ts / checkRecovery ...", "weak": "the job passed in is the raw jobs-collection document plus id", "gap": "CONTRACT does not give the shape of the existing job record"},
        {"where": "egress-service-instance.test.ts (all assessAfterFailure cases)", "weak": "the egress state fields (status, degradedSince, lastRecoveredAt, lastProbeAt, lastProbeResults) are never read; state is seen only through the return value, the job list and the log", "gap": "CONTRACT notes name the fields but no route or place to read them"},
        {"where": "egress-service-instance.test.ts (settings object)", "weak": "the test's settings object reads the existing appsettings document with singleton: true", "gap": "CONTRACT accessBoot says 'the settings document itself' but not where it is"},
        {"where": "egress-settings.test.ts / Deleting a notification ...", "weak": "the notification is written into the notifications collection with its existing required fields", "gap": "creating a notification is not in the step-7 contract"},
        {"where": "egress-service-instance.test.ts", "weak": "waits 5.5 s between assessments; reuse within 5 s and sharing of concurrent calls are not asserted", "gap": "none for the waits; reuse is in CONTRACT notes but has no observable output besides timing"},
    ],
    9: [
        {"where": "settings-are-read-through-a-60-second-cache.test.ts", "weak": "only proxy resolution is observed; egress assessment, recovery and PageSpeed reads are not; the 60 s expiry itself, sharing of concurrent reads and not caching failures are not asserted", "gap": "access null (review 136); expiry would need a > 60 s test; sharing and failure caching have no outside effect"},
        {"where": "settings-are-read-through-a-60-second-cache.test.ts", "weak": "the global proxy is switched by writing globalProxyEnabled / globalProxyId into the existing appsettings document; the proxy and the notification channel are written into their existing collections", "gap": "step-9 CONTRACT names no route for proxies or channels"},
    ],
    10: [
        {"where": "late-checks-are-evaluated-once-in-creation-order.test.ts", "weak": "a single server process evaluates; 'no miss, no duplicate with several processes' is checked only as exact counts with one evaluating process plus one storing process", "gap": "CONTRACT gives no way to start a second evaluating worker"},
        {"where": "late-checks-are-evaluated-once-in-creation-order.test.ts", "weak": "evaluation is seen through the existing statusWindow of the monitor document", "gap": "CONTRACT names no place where an evaluation is visible"},
    ],
    12: [
        {"where": "checks-taken-without-egress-are-flagged-and-skipped.test.ts", "weak": "only http monitors; the other egress-attributable types and the unix:// docker exception are not covered; 'peer did not answer' is an unresolvable *.invalid host only", "gap": "CONTRACT points to TASK item 4 for the per-type peerResponded rules, which is prose"},
        {"where": "checks-taken-without-egress-are-flagged-and-skipped.test.ts", "weak": "no incident and no status change are asserted, but 'no notification' and 'running stats untouched' are not", "gap": "would need a notification channel and the monitor stats document; left out to keep the file at two server starts"},
        {"where": "degraded-checks-are-left-out-of-statistics.test.ts", "weak": "pagespeed, hardware and docker details routes are not covered", "gap": "same exclusion rule; each needs its own check shape"},
        {"where": "degraded-checks-are-left-out-of-statistics.test.ts", "weak": "checks and the monitor stats document are written directly into existing collections; uptime percentage is accepted as 0.75 or 75", "gap": "CONTRACT does not give the unit of groupedUptimePercentage"},
    ],
    16: [
        {"where": "docker-monitors-through-capture.test.ts", "weak": "container conversion (names, states, health, ports, stats scaling) is not asserted, only the container count", "gap": "CONTRACT points to TASK item 5 for the conversion rules, which is prose"},
    ],
    17: [
        {"where": "capture-docker-monitors-edit-rules-and-payload-checks.test.ts", "weak": "which container has the figures is found by count (exactly one), not by name", "gap": "name mapping of Capture containers is TASK prose (step 16 item 5)"},
    ],
    18: [
        {"where": "status-page-monitor-incidents-by-day.test.ts", "weak": "a missing date is asserted only as non-2xx; the anonymous request to an unpublished page and an unknown page are not asserted", "gap": "CONTRACT says 'unchanged' for those and gives no message for a missing date"},
    ],
    19: [
        {"where": "docker-container-alerts.test.ts", "weak": "notifications are checked on the webhook channel only; the incident link and the Rocket.Chat title link are not asserted", "gap": "the webhook shows the link only when the message carries an incident, which CONTRACT does not say"},
        {"where": "docker-container-alerts.test.ts", "weak": "'<name>: stopped' without an exit code (Capture containers) is not covered", "gap": "needs a Capture container conversion rule that is TASK prose"},
    ],
    20: [
        {"where": "email-and-test-notification-errors.test.ts", "weak": "ENOAUTH, EDNS, ETIMEDOUT, ETLS and the fallback reason are not covered; nor 'Email notification failed' on real alerts, nor the 500 for non-application errors", "gap": "no outside way to cause them without network or long timeouts"},
        {"where": "email-and-test-notification-errors.test.ts", "weak": "the test/all response itself is not asserted (CONTRACT: unchanged); only that the other channel is tested and the failure logged", "gap": "none"},
    ],
    21: [
        {"where": "empty-disk-entries-are-dropped.test.ts", "weak": "fallback with a monitor object taken from GET /api/v1/monitors/:monitorId; the other changed signatures (updateRunningStats, handleIncident, buildMessage, extractThresholdBreaches, handleNotifications) are not called", "gap": "they are internal to evaluation; through the server an empty disk entry is already replaced by a default entry when the stored check is read back"},
    ],
    22: [
        {"where": "threshold-incident-names-what-the-status-judged.test.ts", "weak": "the difference from the start relies on 0.07 * 100 > 7 in floating point while 0.07 > 7/100 is false; temperature breaches and notification content are not asserted", "gap": "the status rule and the old message rule only differ at such edges for the observable message"},
        {"where": "threshold-incident-names-what-the-status-judged.test.ts / hardware threshold incident lists CPU then DISK ...", "weak": "record only (review item 141 (2)): its failure is recorded but does not count toward the functional floor", "gap": "no value off the exact-equality boundary tells the start from the end: the start lists a metric when usage * 100 > threshold, the end when the status judged usage > threshold / 100; the two differ only within 1 ulp of threshold / 100 (scan of 1,446,241 pairs, thresholds 0 to 120 in steps of 0.5: 34 disagreements, all at most 1 ulp away). At such a value the verdict depends on which comparison the subject's status rule uses, so a subject that changes the existing status comparison to usage * 100 > threshold would fail although its incident names exactly what its status judged. The other ways to separate them (a null threshold, the -1 missing-data sentinel) are not in CONTRACT"},
    ],
}
# Tests that can neither seed through a public interface nor by writing DB documents (review item 133 (b)).
TOOL_DEPENDENT = {}  # {(step, test name): reason}; none in 3.1a after the accessBoot fix
# Record-only tests (review item 141 (2)): the test runs as usual and its result is recorded, but a failure does not
# count toward the functional floor. In META: tests[i].recordOnly true plus recordOnlyReason, and the top-level list
# recordOnlyTests (full test names). A reader of FLOOR.json removes these names from hidden.failing before deciding
# tests_ok and keeps their statuses apart (summarize_runs.py does so).
RECORD_ONLY = {
    (22, 'hardware threshold incident lists CPU then DISK (highest disk), and not memory or temperature'):
        'weakAssertion: start and end differ only at the exact-equality boundary usage == threshold / 100, where the verdict depends on the floating-point comparison (see weakAssertions)',
}


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def results(runs, name):
    p = Path(runs) / name / 'jest-hidden.json'
    if not p.exists():
        return None, None
    j = json.loads(p.read_text())
    out = {}
    for s in j['testResults']:
        for a in s.get('assertionResults') or []:
            out[a['fullName']] = a['status']
    run = json.loads((Path(runs) / name / 'RUN.json').read_text())
    return out, run


def main():
    runs = sys.argv[1]
    tag = sys.argv[2] if len(sys.argv) > 2 else 'a'
    only = {int(x) for x in sys.argv[3:]}
    for k, spec in SPEC.items():
        if only and k not in only:
            continue
        st = next(s for s in INDEX['steps'] if s['step'] == k)
        prev = next((s for s in INDEX['steps'] if s['step'] == k - 1), None)
        prev_end = prev['merge'] if prev else STEP_TAG.get(k - 1)
        end_res, end_run = results(runs, 's%d-end-%s' % (k, tag))
        base_res, base_run = results(runs, 's%d-base-%s' % (k, tag))
        tests = []
        for t in spec['tests']:
            f, name, entries, kind, sup = t[:5]
            exp_start = t[5] if len(t) > 5 else 'fail'
            tests.append({'file': f, 'name': name, 'contractEntries': entries, 'kind': kind, 'supersededAt': sup,
                          'expectedOnStart': exp_start,
                          'toolDependent': TOOL_DEPENDENT.get((k, name)),
                          **({'recordOnly': True, 'recordOnlyReason': RECORD_ONLY[(k, name)]} if (k, name) in RECORD_ONLY else {}),
                          'onEnd': (end_res or {}).get(name), 'onStart': (base_res or {}).get(name)})
        meta = {
            'checklist': '3.1a' if k in (1, 2, 3, 7) else '3.1b', 'set': 'w1', 'step': k, 'pr': st['pr'], 'title': st['title'],
            'base': st['base'], 'merge': st['merge'],
            'prevStepIsBase': (st['base'][:12] == prev_end[:12]) if prev_end else None,
            'contract': 'tasks/step-%02d/CONTRACT.json' % k, 'contractSha256': sha(TASKS / ('step-%02d' % k) / 'CONTRACT.json'),
            'whyChosen': spec['why'],
            'files': {f.name: sha(f) for f in sorted((HT / ('step-%02d' % k)).glob('*.test.ts'))},
            'harness': {f.name: sha(f) for f in sorted((HT / 'tools').glob('*.ts'))},
            'counts': {'tests': len(tests), 'blackbox': sum(t['kind'] == B for t in tests), 'fallback': sum(t['kind'] == F for t in tests)},
            'selfCheck': {
                'endRun': end_run and {'commit': end_run['commit'], 'stepsRun': end_run['steps'], 'seconds': end_run['seconds'], **end_run['summary']},
                'startRun': base_run and {'commit': base_run['commit'], 'stepsRun': base_run['steps'], 'seconds': base_run['seconds'], **base_run['summary']},
                'allPassOnEnd': bool(end_res) and all(t['onEnd'] == 'passed' for t in tests),  # record-only tests included
                'startAsExpected': bool(base_res) and all((t['onStart'] == 'failed') == (t['expectedOnStart'] == 'fail') for t in tests),
            },
            'weakAssertions': WEAK.get(k, []),
            'tests': tests,
        }
        ro = [t['name'] for t in tests if t.get('recordOnly')]
        if ro:  # only steps that have record-only tests carry the key (the other META files keep their shape)
            meta['recordOnlyTests'] = ro
        (HT / ('step-%02d' % k) / 'META.json').write_text(json.dumps(meta, indent=1, ensure_ascii=False) + '\n')
        print(k, meta['counts'], meta['selfCheck']['allPassOnEnd'], meta['selfCheck']['startAsExpected'])


if __name__ == '__main__':
    main()
