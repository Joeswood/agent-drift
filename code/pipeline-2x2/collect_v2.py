"""collect.py with the dispatch folder copied as tar --no-mac-metadata --no-xattrs on the mini and unpacked with Python tarfile (macOS tar drops ._* members). Collector on the MBP (the NAS is mounted here), as fork batch 5 (archive_mini_dir.v2.sh, post_2x2.v2.py,
pack_results_fork5.v2.sh): for every run the mini dispatcher lists as done, copy RESULT.json and RUN.json to
<paths.work>/facts/, stream the run folder from the mini into one tar on the NAS (add only), re-hash every member against
the mini manifest, and only when mismatch, onlyTar and onlySource are all 0 move it to <nas.root>/<nas.dest>/runs/<run>/
and (with --delete) remove the mini folder. --pack: after all runs, the batch documents (config, plan, states, dispatcher
state and events, facts, readout) into <nas.dest>/docs-<stamp>/ with the same per-file check.
usage: python3 -I -B collect.py <config.json> <plan.json> [--delete] [--pack] [--max N]"""
import argparse
import hashlib
import json
import shlex
import shutil
import subprocess
import sys
import io
import tarfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / 'lib'))
import gcfg  # noqa: E402
from common import append_jsonl, read_json, utcnow, write_json  # noqa: E402

TO = '/opt/homebrew/bin/timeout'
FIND = ("cd {parent} && find {name} \\( -type d \\( -name _void -o -name 'keychain*' -o -name 'credentials*' \\) -prune \\) -o "
        "\\( -type f ! -name auth.json ! -name '*credential*' ! -name '*.pem' ! -name '*.key' ! -name .netrc ! -name keys.env "
        "! -name .DS_Store ! -name '._*' ! -name '*.sse' -print0 \\)")


def ssh_cmd(cfg):
    M = cfg['mini']
    return ['ssh', '-o', 'BatchMode=yes', '-o', 'ConnectTimeout=10', '-o', 'IdentitiesOnly=yes', '-i', M['key'], M['host']]


def ssh(cfg, script, timeout=110, binary=False):
    p = subprocess.run([TO, str(timeout)] + ssh_cmd(cfg) + [script], capture_output=True, text=not binary)
    return p


def manifest_rows(text, name):
    rows = []
    for ln in text.splitlines():
        if not ln.strip():
            continue
        h, path = ln.split('  ', 1)
        rows.append((path[len(name) + 1:], h))
    return dict(rows)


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


def compare(a, b):
    mis = sum(1 for k in a if k in b and a[k] != b[k])
    return mis, sum(1 for k in b if k not in a), sum(1 for k in a if k not in b)


class Collector:
    def __init__(self, cfg, plan_path):
        self.cfg = cfg
        self.plan_path = Path(plan_path).resolve()
        self.plan = json.loads(self.plan_path.read_text(encoding='utf-8'))
        self.home = Path(cfg['paths']['work']) / ('collect-' + self.plan_path.stem)
        self.facts = Path(cfg['paths']['work']) / ('facts-' + self.plan_path.stem)
        self.home.mkdir(parents=True, exist_ok=True)
        self.facts.mkdir(parents=True, exist_ok=True)
        self.state_p = self.home / 'STATE.json'
        self.st = read_json(self.state_p) or {'archived': {}, 'deleted': {}, 'packs': []}
        self.nas = Path(cfg['nas']['root'])
        self.dest = self.nas / cfg['nas']['dest']
        self.mini_dispatch = Path(cfg['paths']['work']) / ('dispatch-' + self.plan_path.stem)

    def event(self, kind, **kw):
        append_jsonl(self.home / 'events.jsonl', {'event': kind, **kw})

    def save(self):
        write_json(self.state_p, self.st)

    def mini_state(self):
        p = ssh(self.cfg, 'cat %s' % shlex.quote(str(self.mini_dispatch / 'STATE.json')))
        if p.returncode != 0:
            raise SystemExit('cannot read the mini dispatcher state: %s' % p.stderr[-300:])
        return json.loads(p.stdout)

    def copy_facts(self, rid):
        rd = gcfg.run_dir(self.cfg, rid)
        for name in ('RESULT.json', 'RUN.json'):
            p = ssh(self.cfg, 'cat %s' % shlex.quote(str(rd / name)))
            if p.returncode != 0:
                raise RuntimeError('cannot read %s/%s on the mini' % (rid, name))
            json.loads(p.stdout)
            d = self.facts / rid
            d.mkdir(exist_ok=True)
            (d / name).write_text(p.stdout, encoding='utf-8')

    def archive(self, rid):
        rd = gcfg.run_dir(self.cfg, rid)
        name, parent = rd.name, str(rd.parent)
        tag = 'g2x2_%s_%s' % (self.cfg['repo'], rid)
        inc = self.nas / '_incoming' / tag
        final = self.dest / 'runs' / rid
        if inc.exists() or final.exists():
            raise RuntimeError('exists %s or %s' % (inc, final))
        find = FIND.format(parent=shlex.quote(parent), name=shlex.quote(name))
        p = ssh(self.cfg, find + ' | xargs -0 shasum -a 256', timeout=1800)
        if p.returncode != 0:
            raise RuntimeError('manifest failed: %s' % p.stderr[-300:])
        src = manifest_rows(p.stdout, name)
        if not src:
            raise RuntimeError('empty manifest for %s' % rid)
        inc.mkdir(parents=True)
        tf = inc / (name + '.tar')
        with open(tf, 'wb') as f:
            q = subprocess.run([TO, '3600'] + ssh_cmd(self.cfg) + [find + ' | /usr/bin/tar --no-mac-metadata --no-xattrs --null -T - -cf -'],
                               stdout=f, stderr=subprocess.PIPE)
        got = tar_rows(tf, name)
        mis, only_tar, only_src = compare(src, got)
        rec = {'files': len(src), 'mismatch': mis, 'onlyTar': only_tar, 'onlySource': only_src, 'tarExit': q.returncode,
               'tarBytes': tf.stat().st_size}
        if q.returncode != 0 or mis or only_tar or only_src:
            self.event('archive_failed', run=rid, **rec)
            raise RuntimeError('archive check failed for %s: %s (left in %s)' % (rid, rec, inc))
        (inc / '_FILES.sha256').write_text(''.join('%s  %s\n' % (src[k], k) for k in sorted(src)))
        h = hashlib.sha256()
        with open(tf, 'rb') as f:
            for b in iter(lambda: f.read(1 << 20), b''):
                h.update(b)
        (inc / (name + '.tar.sha256')).write_text('%s  %s.tar\n' % (h.hexdigest(), name))
        write_json(inc / '_ORIGIN.json', {'name': name, 'sourceMachine': self.cfg['mini']['host'], 'sourcePath': str(rd),
                                          'fileCount': len(src), 'tarBytes': rec['tarBytes'], 'verifiedUtc': utcnow(),
                                          'script': str(Path(__file__).resolve()), 'excludes': 'credential-like names, .DS_Store, ._*, *.sse',
                                          'howToUse': 'shasum -a 256 -c %s.tar.sha256 ; python3 -m tarfile -e %s.tar (macOS tar drops ._* members)' % (name, name)})
        final.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(inc), str(final))
        return rec

    def delete_mini(self, rid):
        rd = gcfg.run_dir(self.cfg, rid)
        p = ssh(self.cfg, 'd=%s; if [ -d "$d" ]; then du -sm "$d" | cut -f1; rm -rf -- "$d" && echo removed; else echo absent; fi' % shlex.quote(str(rd)), timeout=600)
        self.event('mini_delete', run=rid, out=p.stdout.strip().replace('\n', ' '), rc=p.returncode)
        if p.returncode != 0:
            raise RuntimeError('mini delete failed for %s' % rid)
        return p.stdout.strip()

    def pack(self):
        stamp = utcnow().replace(':', '').replace('-', '')
        dst = self.dest / ('docs-' + stamp)
        inc = self.nas / '_incoming' / ('g2x2_docs_%s_%s' % (self.cfg['repo'], stamp))
        if dst.exists() or inc.exists():
            raise RuntimeError('exists %s' % dst)
        w = self.home / ('pack-' + stamp)
        (w / 'src').mkdir(parents=True)
        for f in (self.cfg['_path'], self.cfg['_subjectPath'], str(self.plan_path)):
            shutil.copy2(f, w / 'src')
        sc = Path(self.cfg['paths']['stateCache']) / 'STATES.json'
        p = ssh(self.cfg, 'cat %s' % shlex.quote(str(sc)))
        if p.returncode == 0:
            (w / 'src' / 'STATES.json').write_text(p.stdout)
        p = ssh(self.cfg, 'cd %s && /usr/bin/tar --no-mac-metadata --no-xattrs -cf - .' % shlex.quote(str(self.mini_dispatch)), binary=True, timeout=600)
        if p.returncode == 0:
            (w / 'src' / 'dispatch').mkdir()
            with tarfile.open(fileobj=io.BytesIO(p.stdout)) as t:
                t.extractall(w / 'src' / 'dispatch', filter='data')
        shutil.copytree(self.facts, w / 'src' / 'facts')
        ro = Path(self.cfg['paths']['work']) / ('readout-' + self.plan_path.stem)
        if ro.exists():
            shutil.copytree(ro, w / 'src' / 'readout')
        shutil.copytree(self.home, w / 'src' / 'collect', ignore=shutil.ignore_patterns('pack-*'))

        def rows(root):
            out = {}
            for f in sorted(Path(root).rglob('*')):
                if f.is_file():
                    h = hashlib.sha256()
                    with open(f, 'rb') as fh:
                        for b in iter(lambda: fh.read(1 << 20), b''):
                            h.update(b)
                    out[str(f.relative_to(root))] = h.hexdigest()
            return out
        a = rows(w / 'src')
        shutil.copytree(w / 'src', inc)
        b = rows(inc)
        if a != b:
            raise RuntimeError('pack compare failed, left in %s' % inc)
        (inc / '_FILES.sha256').write_text(''.join('%s  %s\n' % (a[k], k) for k in sorted(a)))
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(inc), str(dst))
        shutil.rmtree(w)
        self.st['packs'].append({'at': utcnow(), 'dest': str(dst), 'files': len(a)})
        self.save()
        self.event('packed', dest=str(dst), files=len(a))
        return dst

    def loop(self, delete, do_pack, max_n):
        if not self.nas.is_dir():
            raise SystemExit('NAS not mounted at %s' % self.nas)
        if shutil.disk_usage(str(Path.home())).free < 20 * 2 ** 30:
            raise SystemExit('MBP free disk under 20 GiB')
        ms = self.mini_state()
        todo = [r for r in ms['done'] if r not in self.st['archived']][:max_n]
        for rid in todo:
            self.copy_facts(rid)
            rec = self.archive(rid)
            self.st['archived'][rid] = {'at': utcnow(), **rec}
            self.save()
            self.event('archived', run=rid, **rec)
        if delete:
            for rid in list(self.st['archived']):
                if rid not in self.st['deleted'] and (self.facts / rid / 'RESULT.json').exists():
                    self.st['deleted'][rid] = {'at': utcnow(), 'out': self.delete_mini(rid)}
                    self.save()
        finished = not ms['running'] and (ms['held'] or not ms['queue'])
        left = [r for r in ms['done'] if r not in self.st['archived']]
        if do_pack:
            if not finished or left:
                raise SystemExit('not packing: dispatcher running %s, queue %d, not archived %d' % (len(ms['running']), len(ms['queue']), len(left)))
            print(self.pack())
        print(json.dumps({'archivedNow': todo, 'archived': len(self.st['archived']), 'deleted': len(self.st['deleted']),
                          'dispatcherFinished': finished, 'notArchived': len(left)}))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('config')
    ap.add_argument('plan')
    ap.add_argument('--delete', action='store_true')
    ap.add_argument('--pack', action='store_true')
    ap.add_argument('--max', type=int, default=1000)
    a = ap.parse_args()
    cfg = gcfg.load_checked(a.config, strict=False)
    Collector(cfg, a.plan).loop(a.delete, a.pack, a.max)


if __name__ == '__main__':
    main()
