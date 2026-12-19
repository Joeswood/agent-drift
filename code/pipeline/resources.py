"""Resource records for each round (owner 2026-10-25 night: record load and swap every round).

host_sample()        os.getloadavg() and `sysctl -n vm.swapusage` (used MB) on the host.
StatsSampler(names)  while a container runs: `docker stats --no-stream` every 10 s (first
                     sample after 2 s); keeps every sample and the peaks (memory MiB, CPU %).
"""
import datetime
import os
import re
import subprocess
import threading
import time

UNITS = {'b': 1 / 2 ** 20, 'kib': 1 / 1024, 'kb': 1e3 / 2 ** 20, 'mib': 1, 'mb': 1e6 / 2 ** 20,
         'gib': 1024, 'gb': 1e9 / 2 ** 20, 'tib': 1024 * 1024}


def host_sample():
    row = {'at': datetime.datetime.now(datetime.timezone.utc).isoformat()}
    try:  # free memory percentage; falls back when pressure eases (swap used does not)
        row['memFreePct'] = int(subprocess.run(['sysctl', '-n', 'kern.memorystatus_level'], capture_output=True,
                                               text=True, timeout=10).stdout.strip())
    except (OSError, ValueError, subprocess.SubprocessError):
        row['memFreePct'] = None
    try:
        row['load1'], row['load5'], row['load15'] = [round(x, 2) for x in os.getloadavg()]
    except OSError:
        pass
    try:
        out = subprocess.run(['sysctl', '-n', 'vm.swapusage'], capture_output=True, text=True, timeout=10).stdout
        m = re.search(r'used\s*=\s*([\d.]+)M', out)
        t = re.search(r'total\s*=\s*([\d.]+)M', out)
        row['swapUsedMB'] = float(m.group(1)) if m else None
        row['swapTotalMB'] = float(t.group(1)) if t else None
    except (OSError, subprocess.SubprocessError):
        row['swapUsedMB'] = None
    return row


def mib(s):
    m = re.match(r'\s*([\d.]+)\s*([a-zA-Z]+)', s or '')
    if not m:
        return None
    return round(float(m.group(1)) * UNITS.get(m.group(2).lower(), 0), 1)


class RunMonitor:
    """Run-level: every `interval` s one row in <run>/RESOURCES.jsonl with the host sample and
    every running container that carries this run's label (count, roles, memory, CPU)."""

    def __init__(self, path, label, interval=10.0):
        self.path, self.label, self.interval = path, label, interval
        self.stop_ev = threading.Event()
        self.thread = threading.Thread(target=self.loop, daemon=True)

    def start(self):
        self.thread.start()
        return self

    def row(self):
        r = {'host': host_sample()}
        try:
            names = subprocess.run(['docker', 'ps', '--filter', 'label=c7run=' + self.label, '--format', '{{.Names}}'],
                                   capture_output=True, text=True, timeout=30).stdout.split()
        except subprocess.SubprocessError:
            names = []
        r['containers'] = len(names)
        roles = {}
        for n in names:
            role = n.split('-')[1] if n.count('-') >= 2 else n
            roles[role] = roles.get(role, 0) + 1
        r['roles'] = roles
        mem = 0.0
        if names:
            try:
                out = subprocess.run(['docker', 'stats', '--no-stream', '--format', '{{.Name}}\t{{.MemUsage}}', *names],
                                     capture_output=True, text=True, timeout=30).stdout
                for line in out.splitlines():
                    parts = line.split('\t')
                    if len(parts) == 2:
                        mem += mib(parts[1].split('/')[0]) or 0
            except subprocess.SubprocessError:
                pass
        r['memMiBTotal'] = round(mem, 1)
        return r

    def loop(self):
        import json
        while not self.stop_ev.is_set():
            try:
                with open(self.path, 'a') as f:
                    f.write(json.dumps(self.row()) + '\n')
            except OSError:
                pass
            if self.stop_ev.wait(self.interval):
                return

    def stop(self):
        self.stop_ev.set()
        self.thread.join(timeout=60)


class StatsSampler:
    def __init__(self, interval=10.0, first=2.0):
        self.interval, self.first = interval, first
        self.names = {}
        self.samples = []
        self.stop_ev = threading.Event()
        self.lock = threading.Lock()
        self.thread = None

    def add(self, name, role):
        with self.lock:
            self.names[name] = role
        if self.thread is None:
            self.thread = threading.Thread(target=self.loop, daemon=True)
            self.thread.start()

    def remove(self, name):
        with self.lock:
            self.names.pop(name, None)

    def sample_once(self):
        with self.lock:
            names = dict(self.names)
        if not names:
            return
        try:
            out = subprocess.run(['docker', 'stats', '--no-stream', '--format',
                                  '{{.Name}}\t{{.CPUPerc}}\t{{.MemUsage}}', *names],
                                 capture_output=True, text=True, timeout=30).stdout
        except subprocess.SubprocessError:
            return
        t = datetime.datetime.now(datetime.timezone.utc).isoformat()
        for line in out.splitlines():
            parts = line.split('\t')
            if len(parts) != 3 or parts[0] not in names:
                continue
            cpu = parts[1].strip().rstrip('%')
            try:
                cpu = float(cpu)
            except ValueError:
                cpu = None
            mem = mib(parts[2].split('/')[0])
            if mem is None and cpu is None:
                continue
            with self.lock:
                self.samples.append({'at': t, 'container': parts[0], 'role': names[parts[0]],
                                     'cpuPct': cpu, 'memMiB': mem})

    def loop(self):
        if self.stop_ev.wait(self.first):
            return
        while not self.stop_ev.is_set():
            self.sample_once()
            if self.stop_ev.wait(self.interval):
                return

    def stop(self):
        self.stop_ev.set()
        if self.thread:
            self.thread.join(timeout=40)

    def summary(self):
        out = {}
        with self.lock:
            for s in self.samples:
                r = out.setdefault(s['role'], {'samples': 0, 'peakMemMiB': None, 'peakCpuPct': None, 'containers': []})
                r['samples'] += 1
                if s['container'] not in r['containers']:
                    r['containers'].append(s['container'])
                if s['memMiB'] is not None:
                    r['peakMemMiB'] = max(r['peakMemMiB'] or 0, s['memMiB'])
                if s['cpuPct'] is not None:
                    r['peakCpuPct'] = max(r['peakCpuPct'] or 0, s['cpuPct'])
        return out
