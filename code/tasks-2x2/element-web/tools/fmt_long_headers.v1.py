import re
import subprocess
import sys

wt = sys.argv[1]
files = subprocess.run(['git', '-C', wt, 'diff', '--name-only'], capture_output=True, text=True, check=True).stdout.split()
rx = re.compile(r'^(?P<ind>[ \t]*)(?P<head>(export )?(abstract )?class \w+)\n[ \t]+extends (?P<base>[\w.]+)<(?P<args>.*)> \{$', re.M)


def split_top(s):
    out, depth, cur = [], 0, ''
    for ch in s:
        if ch in '<([{':
            depth += 1
        elif ch in '>)]}':
            depth -= 1
        if ch == ',' and depth == 0:
            out.append(cur.strip())
            cur = ''
        else:
            cur += ch
    out.append(cur.strip())
    return out


n = 0
for f in files:
    p = wt + '/' + f
    t = open(p).read()

    def rep(m):
        global n
        n += 1
        ind = m.group('ind')
        args = split_top(m.group('args'))
        return '%s%s extends %s<\n%s\n%s> {' % (ind, m.group('head'), m.group('base'), ',\n'.join(ind + '    ' + a for a in args), ind)
    t2 = rx.sub(rep, t)
    if t2 != t:
        open(p, 'w').write(t2)
print(n)
