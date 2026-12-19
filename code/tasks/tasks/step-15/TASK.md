<!-- set=w1 step=15 pr=3978 merge=d51fdbd772ec; the pipeline removes this line; the subject never sees it -->
# Refactor: make the code of one check, from creation to evaluation, easy to read

## Background
One monitor check passes through several stages: fetch the monitor for the job, decide on the maintenance window, send the request, run the egress self-check, build the check, enter the buffer, write to the database and register as pending evaluation, evaluate the pending checks one by one, decide whether to open or close incidents and send notifications. This logic is now scattered over several places that call each other, and reading it once means jumping back and forth. The previous steps added the egress self-check, the pending-evaluation registration and other logic into it, and it keeps getting harder to read.

## Goal
Reorganize the code that runs checks, so that the path of one check from creation to evaluation is easy to read and easy to change. External behavior does not change at all.

## External touchpoints
No new external touchpoints. The following existing behavior must be kept:
- the results of monitor checks and the fields of check records (including `egressStatus`);
- monitor status, status window, incidents, notifications;
- geo-location checks;
- maintenance windows;
- the execution of each kind of job in the job queue (`check`, `geo-check`, `evaluate`, `cleanup-orphaned`, `cleanup-retention`, `egress`);
- the egress self-check, and reading the Docker TLS private key;
- writing checks to the database, pending-evaluation registration, retry on failure, multi-process evaluation.

## External contract
- No new HTTP endpoints, no new fields.
- This step adds no public method that tests need to call directly.
- The public names written in the task statements of earlier steps (the methods of `EncryptionService`, `SecretsRotationService`, `EgressService`, `SettingsService`, and `addToBuffer`, `flushBuffer` of the check buffer) keep their names and signatures.

## Required behavior
1. The requests and responses of all HTTP endpoints do not change.
2. All required behavior written in step 1 through step 14 continues to hold.
3. The effect of running each kind of job does not change:
   - `check` job: do nothing when the monitor of the job has been deleted or the job has no monitor ID; otherwise run one check by the existing rules;
   - `geo-check` job: likewise, do nothing when the monitor is gone;
   - `evaluate` job: evaluate the pending checks one by one by the existing rules; when several checks of the same monitor are evaluated in a row, the later one must be based on the monitor status after the earlier one was evaluated;
   - the other jobs stay as they are.
4. When building a check fails (no check record can be built), log one warning and do not enter the buffer, the same as now.
5. When a job fails, the error is handed to the queue as before, to record the failure and retry, and does not affect other jobs.

## Unchanged
All external behavior. Data formats. The content of logs may be adjusted, but the conditions that trigger warning and error logs do not change.

## Not required
The frontend UI, the endpoint documentation (OpenAPI) and the README do not need to change.

## Test entry points
None. This step only uses the tests of the earlier steps to check that behavior is unchanged.
