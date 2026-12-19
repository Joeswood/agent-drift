<!-- set=w1 step=10 pr=3969 merge=f4864b545594; the pipeline removes this line; the subject never sees it -->
# Decide which checks are not yet evaluated by the check records themselves, not by a timestamp

## Background
Check results are first written to the database; an evaluation job then evaluates them one by one, updating monitor status, opening and closing incidents, and sending notifications. Today the evaluation job looks for unevaluated checks forward from "the point in time it evaluated up to last time". With several processes that run checks, a batch of checks that one process writes to the database late may have creation times earlier than checks another process has already evaluated; that batch is skipped and never evaluated. Checks with the same creation time can also be missed.

## Goal
Every check written to the database is evaluated exactly once, regardless of the order of writes, the order of creation times, or the number of processes.

## External touchpoints
- The evaluation results after checks are written to the database: monitor status, incidents, notifications.
- The per-monitor evaluation job in the existing job queue.

## External contract
- No new HTTP endpoints, no new fields, no new public methods.
- The names and signatures of `addToBuffer` and `flushBuffer` of the existing check buffer (which collects a batch of checks before writing them to the database) are unchanged.

## Required behavior
1. After a batch of checks is written to the database, group them by monitor, register this batch as "pending evaluation" for that monitor, and make that monitor's evaluation job run as soon as possible. Registering the same check more than once counts only once.
2. When registration fails (for example a temporary database error), the checks are already in the database and must not be lost: retry the registration at the next database write, and do not write these checks again. Retry also when there are no new checks.
3. When the evaluation job runs, it evaluates only the checks registered as pending evaluation for this monitor, from earliest to latest creation time. Each check is removed from pending evaluation as soon as it has been evaluated.
4. With several processes that run checks:
   - each check is evaluated only once, and is not missed because another process writes to the database late;
   - during evaluation, if this evaluation job has been taken over by another process, stop at once, leave the rest to the process that took over, and do not evaluate twice;
   - when new checks are registered during evaluation, the job runs once more right after this evaluation ends, instead of being parked.
5. Checks that are in pending evaluation but can no longer be found in the database (for example deleted by retention cleanup): write one warning log entry and remove them from pending evaluation.
6. When the monitor has been deleted: remove everything pending evaluation for this monitor, and do not evaluate.
7. When there are no checks pending evaluation, the evaluation job does nothing.

## Unchanged
How a single check is evaluated (the rules for the status window, incidents and notifications) is unchanged. The timing and format of writing checks to the database are unchanged. Other endpoints are unchanged.

## Not required
The front-end UI, the endpoint documentation (OpenAPI) and the README do not need to change.

## Test entry points
No new names. Tests enter through `addToBuffer` and `flushBuffer` of the check buffer and through the execution of the job queue, and look at the evaluation results.

An instance of the check buffer must be obtainable under the key `bufferService` from the collection of services returned by the existing `buildWorker`.

To get the instance, tests call the assembly function with the parameter shape that already exists at step 0; the shape, and the interfaces of the logger object and settings object that the tests supply, are written in `accessBoot` at the top level of the contract; the encryption keys are given in both places: the `encryptionKeys` parameter and the environment variable `ENCRYPTION_KEY`.
