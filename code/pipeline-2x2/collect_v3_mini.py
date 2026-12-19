"""collect_v2.py run on the mini itself (the NAS is mounted at nas.miniRoot there). For every unit: copy RESULT.json and
RUN.json to <paths.work>/facts-<name>/, write the run folder as one tar into <nas.miniRoot>/_incoming/, re-read the tar from
the NAS and hash every member against the manifest taken from the run folder, then move it to
<nas.miniRoot>/<nas.dest>/runs/<unit>/ and (with --delete) remove the run folder. The NAS is add-only: an existing
_incoming or final folder of the same name is an error, nothing is overwritten.
Units: --plan <plan.json> takes the dispatcher's done list; --from-pool reads the pool archive input
{"exp","reason","units":[{"unit",...}]} from stdin or MINIPOOL_ARCHIVE_UNITS. Last stdout line:
{"archived","deleted","freedMB","errors","units"}.
usage: python3 -I -B collect_v3_mini.py <config.json> (--plan <plan.json> | --from-pool) [--delete] [--name NAME]"""
import argparse
import fcntl
import fnmatch
import hashlib
import json
import os
import shutil
import sys
import tarfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / 'lib'))
import gcfg  # noqa: E402
from common import append_jsonl, read_json, utcnow, write_json  # noqa: E402

SKIP_DIRS = ('_void', 'keychain*', 'credentials*')
SKIP_FILES = ('auth.json', '*credential*', '*.pem', '*.key', '.netrc', 'keys.env', '.DS_Store', '._*', '*.sse')


def sha(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''):
            h.update(b)
    return h.hexdigest()


def manifest(rd):
    out = {}
    for root, dirs, files in os.walk(rd):
        dirs[:] = sorted(d for d in dirs if not any(fnmatch.fnmatch(d, p) for p in SKIP_DIRS))
        for n in sorted(files):
            p = Path(root) / n
            if any(fnmatch.fnmatch(n, x) for x in SKIP_FILES) or p.is_symlink() or not p.is_file():
                continue
            out[str(p.relative_to(rd))] = sha(p)
    return out


def tar_rows(tf, name):
    out = {}
    with tarfile.open(tf) as t:
        for m in t:
            if m.isfile():
                h = hashlib.sha256()
                f = t.extractfile(m)
                for b in iter(lambda: f.read(1 << 20), b''):
                    h.update(b)
                out[m.name[len(name) + 1:]] = h.hexdigest()
    return out


def du_kb(p):
    total = 0
    for root, dirs, files in os.walk(p):
        for n in files:
            try:
                total += os.lstat(os.path.join(root, n)).st_blocks * 512
            except OSError:
                pass
    return total // 1024


class Collector:
    def __init__(self, cfg, name):
        self.cfg = cfg
        nas = cfg.get('nas') or {}
        if not nas.get('miniRoot'):
            raise SystemExit('config nas.miniRoot missing')
        self.nas = Path(nas['miniRoot'])
        self.dest = self.nas / nas['dest']
        self.work = Path(cfg['paths']['work'])
        self.home = self.work / ('collect-' + name)
        self.facts = self.work / ('facts-' + name)
        self.home.mkdir(parents=True, exist_ok=True)
        self.facts.mkdir(parents=True, exist_ok=True)

    def event(self, kind, **kw):
        append_jsonl(self.home / 'events.jsonl', {'event': kind, **kw})

    def archive(self, unit):
        rd = gcfg.run_dir(self.cfg, unit)
        if not (rd / 'RESULT.json').is_file():
            raise RuntimeError('%s: no RESULT.json, not collected' % unit)
        tag = 'g2x2_%s_%s' % (self.cfg['repo'], unit)
        inc = self.nas / '_incoming' / tag
        final = self.dest / 'runs' / unit
        if inc.exists() or final.exists():
            raise RuntimeError('%s: exists %s or %s (NAS is add-only)' % (unit, inc, final))
        fd = self.facts / unit
        fd.mkdir(exist_ok=True)
        for n in ('RESULT.json', 'RUN.json'):
            src = rd / n
            if src.is_file():
                json.loads(src.read_text(encoding='utf-8'))
                shutil.copyfile(src, fd / n)
        src = manifest(rd)
        if not src:
            raise RuntimeError('%s: empty manifest' % unit)
        inc.mkdir(parents=True)
        tf = inc / (unit + '.tar')
        with tarfile.open(tf, 'x', format=tarfile.PAX_FORMAT) as t:
            for rel in sorted(src):
                t.add(str(rd / rel), arcname='%s/%s' % (unit, rel), recursive=False)
        got = tar_rows(tf, unit)
        mis = sum(1 for k in src if k in got and src[k] != got[k])
        only_tar = sum(1 for k in got if k not in src)
        only_src = sum(1 for k in src if k not in got)
        rec = {'files': len(src), 'mismatch': mis, 'onlyTar': only_tar, 'onlySource': only_src, 'tarBytes': tf.stat().st_size}
        if mis or only_tar or only_src:
            self.event('archive_failed', unit=unit, **rec)
            raise RuntimeError('%s: archive check failed %s (left in %s)' % (unit, rec, inc))
        (inc / 'facts').mkdir()
        for n in ('RESULT.json', 'RUN.json'):
            if (fd / n).is_file():
                shutil.copyfile(fd / n, inc / 'facts' / n)
                if sha(inc / 'facts' / n) != sha(rd / n):
                    raise RuntimeError('%s: facts copy %s differs on the NAS' % (unit, n))
        (inc / '_FILES.sha256').write_text(''.join('%s  %s\n' % (src[k], k) for k in sorted(src)))
        tsha = sha(tf)
        (inc / (unit + '.tar.sha256')).write_text('%s  %s.tar\n' % (tsha, unit))
        write_json(inc / '_ORIGIN.json', {'name': unit, 'sourceMachine': os.uname().nodename, 'sourcePath': str(rd),
                                          'fileCount': len(src), 'tarBytes': rec['tarBytes'], 'verifiedUtc': utcnow(),
                                          'script': str(Path(__file__).resolve()),
                                          'excludes': 'dirs %s; files %s' % (', '.join(SKIP_DIRS), ', '.join(SKIP_FILES)),
                                          'howToUse': 'shasum -a 256 -c %s.tar.sha256 ; python3 -m tarfile -e %s.tar' % (unit, unit)})
        final.parent.mkdir(parents=True, exist_ok=True)
        if final.exists():
            raise RuntimeError('%s: %s appeared while copying' % (unit, final))
        os.rename(inc, final)
        if sha(final / (unit + '.tar')) != tsha:
            raise RuntimeError('%s: tar hash changed after the move' % unit)
        return rec

    def delete(self, unit):
        rd = gcfg.run_dir(self.cfg, unit)
        top = Path(self.cfg['paths']['runsRoot']).resolve()
        if rd.resolve().parent != top or rd.is_symlink():
            raise RuntimeError('%s: refusing to delete %s' % (unit, rd))
        kb = du_kb(rd)
        shutil.rmtree(rd)
        return kb

    def run(self, units, delete):
        if not self.nas.is_dir():
            raise SystemExit('NAS not mounted at %s' % self.nas)
        lock = open(self.home / 'collect.lock', 'a')
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        st = read_json(self.home / 'STATE.json') or {'archived': {}, 'deleted': {}}
        out = {'archived': 0, 'deleted': 0, 'freedMB': 0, 'errors': [], 'units': []}
        for u in units:
            try:
                if u not in st['archived'] and not gcfg.run_dir(self.cfg, u).exists():
                    self.event('skipped_absent', unit=u)
                    continue
                if u not in st['archived']:
                    rec = self.archive(u)
                    st['archived'][u] = {'at': utcnow(), **rec}
                    write_json(self.home / 'STATE.json', st)
                    self.event('archived', unit=u, **rec)
                    out['archived'] += 1
                    out['units'].append(u)
                if delete and u not in st['deleted'] and gcfg.run_dir(self.cfg, u).exists():
                    kb = self.delete(u)
                    st['deleted'][u] = {'at': utcnow(), 'kb': kb}
                    write_json(self.home / 'STATE.json', st)
                    self.event('deleted', unit=u, kb=kb)
                    out['deleted'] += 1
                    out['freedMB'] += kb // 1024
            except Exception as e:
                out['errors'].append(str(e)[:500])
                self.event('error', unit=u, why=str(e)[:500])
        print(json.dumps(out, ensure_ascii=False))
        return 0 if not out['errors'] else 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('config')
    ap.add_argument('--plan')
    ap.add_argument('--from-pool', action='store_true')
    ap.add_argument('--delete', action='store_true')
    ap.add_argument('--name')
    a = ap.parse_args()
    cfg = gcfg.load_checked(a.config, strict=False)
    if a.from_pool == bool(a.plan):
        raise SystemExit('give exactly one of --plan or --from-pool')
    if a.plan:
        name = a.name or Path(a.plan).stem
        ms = read_json(Path(cfg['paths']['work']) / ('dispatch-' + Path(a.plan).stem) / 'STATE.json')
        if not ms:
            raise SystemExit('no dispatcher STATE.json for %s' % a.plan)
        units = list(ms['done'])
    else:
        name = a.name or 'pool'
        raw = os.environ.get('MINIPOOL_ARCHIVE_UNITS') or sys.stdin.read()
        units = [x['unit'] for x in json.loads(raw).get('units') or []]
    sys.exit(Collector(cfg, name).run(units, a.delete))


if __name__ == '__main__':
    main()
