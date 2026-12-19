import json
import subprocess

READY = ("import socket,time\nfor i in range(100):\n try:\n  s=socket.create_connection(('127.0.0.1',%d),timeout=.2);s.close();break\n"
         " except OSError:time.sleep(.1)\nelse:raise SystemExit('not ready')")


def mount(src, dst, ro=True):
    return ['--mount', f'type=bind,src={src},dst={dst}' + (',readonly' if ro else '')]


def quiet(*args):
    subprocess.run(['docker', *args], capture_output=True, timeout=30)


def container_state(name):
    r = subprocess.run(['docker', 'inspect', '--format', '{{json .State}}', name],
                       capture_output=True, text=True, timeout=30)
    try:
        st = json.loads(r.stdout)
    except ValueError:
        return {'inspect_failed': (r.stderr or '')[-300:]}
    return {k: st.get(k) for k in ['OOMKilled', 'ExitCode', 'Error', 'Status']}
