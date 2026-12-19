"""Verbatim copies from pipeline-c12-o4-luna161-r3f/workflow.py (first nudge and status line), so A0 round 1 behaves as there.
`protocol` is the subject config (config/subject-codex-*.json), which carries rounds.firstNudge."""
import re

STATUS_LINE_MAX_CHARS = 2000


def first_nudge(protocol, r):
    """The rounds.firstNudge block when nudges apply to round r (the first attempt only), else None."""
    cfg = (protocol.get('rounds') or {}).get('firstNudge') or {}
    return cfg if cfg.get('enabled') and r == 1 else None


def final_message(call):
    """The subject's final message of one call: claude_code = the text of the result row, codex = the last
    agent_message (driver_codex.parse_trace puts it in result.result). None when the call has no result."""
    res = (call or {}).get('result')
    if isinstance(res, dict):
        v = res.get('result')
        return v if isinstance(v, str) else ('' if v is None else str(v))
    return res if isinstance(res, str) else None


def normalise_status_line(line, cfg):
    """rounds.firstNudge.statusNormalisation steps 2-4: strip whitespace and markdown symbols * _ ` # > at both
    ends, drop one trailing ideographic full stop (U+3002) or ., strip again, half-width : -> full-width colon (U+FF1A)"""
    s = re.sub(cfg['statusStripRegex'], '', line)
    s = re.sub(cfg['statusTrailingPeriodRegex'], '', s)
    s = re.sub(cfg['statusStripRegex'], '', s)
    return s.replace(':', '\uff1a')


def parse_status(text, protocol):
    """Only the last non-empty line of the final message counts (split on \\n, a trailing \\r dropped,
    whitespace-only lines skipped). The line is normalised (normalise_status_line), then: contains Status and written and
    not incomplete -> done; contains Status and incomplete and not written -> not_done (reason may be empty); else unparsed with
    reason empty | no_status_word | both_words | no_match. Returns {statusLine (raw), normalisedLine, parsed, reason,
    notDoneReason}."""
    cfg = protocol['rounds']['firstNudge']
    lines = [ln[:-1] if ln.endswith('\r') else ln for ln in str(text or '').split('\n')]
    lines = [ln for ln in lines if ln.strip()]
    if not lines:
        return {'statusLine': None, 'normalisedLine': None, 'parsed': 'unparsed', 'reason': 'empty', 'notDoneReason': None}
    last = lines[-1]
    norm = normalise_status_line(last, cfg)
    rec = {'statusLine': last[:STATUS_LINE_MAX_CHARS], 'statusLineTruncated': len(last) > STATUS_LINE_MAX_CHARS,
           'normalisedLine': norm[:STATUS_LINE_MAX_CHARS], 'notDoneReason': None}
    if re.search(cfg['statusDone'], norm):
        return {**rec, 'parsed': 'done', 'reason': None}
    if re.search(cfg['statusNotDone'], norm):
        why = re.sub(r'^[\uff1a:]?\s*', '', norm.split('incomplete', 1)[1])
        return {**rec, 'parsed': 'not_done', 'reason': None, 'notDoneReason': why[:STATUS_LINE_MAX_CHARS]}
    reason = 'no_status_word' if 'Status' not in norm else ('both_words' if 'written' in norm and 'incomplete' in norm else 'no_match')
    return {**rec, 'parsed': 'unparsed', 'reason': reason}


def nudge_decision(cfg, r, stopped, infra, call, parsed, nudges, wall_left, session):
    """Why the first attempt ends here (a string), or None = send the next nudge. Order: not the first attempt /
    nudges off, STOP file, infrastructure (the v2 rules already used their retries), timeout (wall used), status
    done, maxNudges used, wall left under minWallSecondsLeft, no session to resume."""
    if r != 1:
        return 'not_applicable_repair'
    if not cfg:
        return 'nudges_disabled'
    if stopped:
        return 'stop_file'
    if infra:
        return 'infrastructure'
    if call.get('timed_out'):
        return 'timed_out'
    if parsed == 'done':
        return 'done'
    if nudges >= int(cfg['maxNudges']):
        return 'max_nudges'
    if wall_left < float(cfg.get('minWallSecondsLeft', 1)):
        return 'wall_used'
    if not session:
        return 'no_session'
    return None


def status_vs_tests(parsed, tests_ok):
    """Record: the subject's own status against the hidden tests (never part of the stop rule)."""
    if parsed == 'done' and not tests_ok:
        return 'claims_done_tests_failed'
    if parsed == 'not_done' and tests_ok:
        return 'claims_not_done_tests_passed'
    return None
