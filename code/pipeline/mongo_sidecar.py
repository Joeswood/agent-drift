"""MongoDB containers for chain7 (owner 2026-10-25: official image, pinned by digest, no
egress while running). Nothing is pulled or downloaded here; the image must already be on
the machine (docker image inspect is checked first).

Two uses (protocol.json):
  functionalFloor.mongo   test container: a fresh mongo on a fresh --internal network per
                          floor run; the test container joins that network and gets
                          CHAIN7_MONGO_URI=mongodb://mongo:27017.
  subject.mongoSidecar    subject: one fresh mongo per chain-run x step, parked on its own
                          --internal network and connected (alias mongo) to each round's
                          subject network by launch.Sandbox(sidecars=...).

Container hardening: read-only root, all capabilities dropped, no-new-privileges, runs as
the image's mongodb user (999) so the entrypoint never needs gosu, data and /tmp on tmpfs,
DNS pointed at 127.0.0.1, 1 GB memory, 1 CPU, WiredTiger cache 0.25 GB.
"""
import json
import subprocess
import time
import uuid


def docker(*a, timeout=60, check=False):
    return subprocess.run(['docker', *a], capture_output=True, text=True, timeout=timeout, check=check)


def image_check(cfg):
    r = docker('image', 'inspect', cfg['image'], '--format', '{{.Id}}')
    got = r.stdout.strip()
    if r.returncode != 0:
        raise RuntimeError('mongo image not on this machine (no pull by design): %s' % cfg['image'])
    if cfg.get('imageId') and got != cfg['imageId']:
        raise RuntimeError('mongo image id %s != pinned %s' % (got, cfg['imageId']))
    return got


def run_args(cfg, name, network, alias):
    c = cfg['container']
    return ['run', '-d', '--name', name, '--network', network, '--network-alias', alias,
            '--read-only', '--cap-drop', 'ALL', '--security-opt', 'no-new-privileges',
            '--pids-limit', str(c.get('pids', 256)), '--memory', c['memory'], '--memory-swap', c['memory'],
            '--cpus', str(c['cpus']), '--user', '999:999', '--dns', '127.0.0.1',
            '--tmpfs', '/data/db:rw,nosuid,size=%s,uid=999,gid=999' % c.get('dataTmpfs', '512m'),
            '--tmpfs', '/data/configdb:rw,nosuid,size=16m,uid=999,gid=999',
            '--tmpfs', '/tmp:rw,nosuid,size=64m,uid=999,gid=999',
            '-e', 'HOME=/tmp',
            cfg['image'], 'mongod', '--bind_ip_all', '--port', '27017',
            '--wiredTigerCacheSizeGB', str(c['wiredTigerCacheSizeGB'])]


def wait_ping(name, timeout_s=120):
    t = time.monotonic()
    last = ''
    while time.monotonic() - t < timeout_s:
        r = docker('exec', name, 'mongosh', '--quiet', '--norc', '--eval', 'db.adminCommand({ping:1}).ok',
                   timeout=30)
        last = (r.stdout + r.stderr).strip()[-300:]
        if r.returncode == 0 and r.stdout.strip().endswith('1'):
            return {'ok': True, 'seconds': round(time.monotonic() - t, 1)}
        time.sleep(1)
    return {'ok': False, 'seconds': round(time.monotonic() - t, 1), 'last': last}


class Mongo:
    """A mongo container on its own new --internal network. Context manager."""

    def __init__(self, cfg, prefix='c7-mongo', alias='mongo', labels=None):
        self.cfg, self.alias = cfg, alias
        self.labels = dict(labels or {})
        sfx = uuid.uuid4().hex[:10]
        self.name = '%s-%s' % (prefix, sfx)
        self.net = 'c7-mnet-' + sfx
        self.rec = {'container': self.name, 'network': self.net, 'image': cfg['image']}

    def start(self):
        self.rec['imageId'] = image_check(self.cfg)
        r = docker('network', 'create', '--internal', self.net)
        if r.returncode != 0:
            raise RuntimeError('mongo network create failed: ' + r.stderr[-500:])
        args = run_args(self.cfg, self.name, self.net, self.alias)
        lab = [x for k, v in self.labels.items() for x in ('--label', '%s=%s' % (k, v))]
        r = docker(*args[:2], *lab, *args[2:], timeout=120)
        if r.returncode != 0:
            self.stop()
            raise RuntimeError('mongo start failed: ' + r.stderr[-1000:])
        ping = wait_ping(self.name)
        self.rec['ping'] = ping
        if not ping['ok']:
            self.rec['logs'] = docker('logs', '--tail', '40', self.name).stdout[-3000:]
            self.stop()
            raise RuntimeError('mongo did not answer ping: ' + json.dumps(ping))
        self.rec['startedAt'] = time.time()
        return self

    def stop(self):
        if self.rec.get('stopped'):
            return
        r = docker('inspect', '--format', '{{json .State}}', self.name)
        try:
            st = json.loads(r.stdout)
            self.rec['finalState'] = {k: st.get(k) for k in ['OOMKilled', 'ExitCode', 'Status']}
        except ValueError:
            pass
        docker('rm', '-f', self.name)
        docker('network', 'rm', self.net)
        self.rec['stopped'] = True

    def __enter__(self):
        return self.start()

    def __exit__(self, *exc):
        self.stop()
