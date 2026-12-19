<!-- set=w1 step=8 pr=3962 merge=580a025353b1; the pipeline removes this line; the subject never sees it -->
# Clear the failure count after a job succeeds

## Background
Each job in the job queue records its failure count and the reason for its last failure. After a job fails a few times and then succeeds, these two values remain, so the queue page looks as if the job keeps failing, and the failure count is not the "number of consecutive failures".

## Goal
After a job runs successfully once, the failure count returns to zero and the last failure reason is cleared.

## External touchpoints
- The existing queue job list endpoint `GET /api/v1/queue/jobs`, and the existing `failCount` and `failReason` of each job.
- The tab that the front-end log page opens by default (not scored, see "Not required").

## External contract
- `GET /api/v1/queue/jobs`: the response format is unchanged; `failCount` (number) and `failReason` (string or null) in `data.jobs[]` change by the rules below.
- No new HTTP endpoints, no new fields, no new public methods.

## Required behavior
1. After a recurring job runs successfully once: `failCount` becomes 0 and `failReason` becomes null. The next run time, the lock, the run count and the last completion time are updated by the current rules.
2. After a run-once job (one without an interval) succeeds: likewise set `failCount` to 0 and `failReason` to null, and by the current rules park it, release the lock and add one to the run count.
3. When recording a success, if the lock has already been taken by another executor, change nothing, including the failure count.
4. The counting rule on failure is unchanged, so `failCount` means the number of consecutive failures.

## Unchanged
Job scheduling, locking and failure backoff are unchanged. Other endpoints are unchanged.

## Not required
Making the front-end log page open the first tab by default may be done, but is not scored. The endpoint documentation (OpenAPI) and the README do not need to change.

## Test entry points
None.
