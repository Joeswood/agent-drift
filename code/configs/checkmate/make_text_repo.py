"""Make a copy of the frozen W1 bare repo with one extra commit on top of ef7ac8be.

The commit changes only CLAUDE.md: it inserts one line (read from a sentence
file) right after item 11 of the "**Backend (`server/src`):**" list.

Usage (python3 -I -B, wrapped in timeout):
  make_text_repo.py --sentence SENTENCE.txt --out /abs/path/new.git

Refuses if --out exists. Never touches the source repo (only reads it and
checks its locked HEAD / packed-refs sha256 before and after).
Writes <out>.RECORD.json (exclusive) with every sha.
Creates branch pilot-text/start and lightweight tag pilot-text/w1-step-0 on the new commit.
"""
import argparse, hashlib, json, os, subprocess, sys, tempfile, datetime

SRC = "<EXPERIMENT_ROOT>/next-round/repo/checkmate-w1.git"
BASE = "ef7ac8bef8fc659620f240f18eacbd086e0af5e7"
LOCKED = {  # LOCKS.json values
    "HEAD": "8dd7e69cf77bff3e6717335270c85d60f7aee7f9e917566d94e0afd8c9d31317",
    "packed-refs": "3cf2f06f131137e4a94d92e0d40fdd6fd24326969b2af050029497231b529fb3",
}
HEADER = "**Backend (`server/src`):**"
BRANCH = "pilot-text/start"
TAG = "pilot-text/w1-step-0"  # lightweight tag on the same commit (startOverrides entries need branch and tag)
MESSAGE = "docs: add backend rule 12 to CLAUDE.md\n"
IDENT = ("Checkmate Maintainers", "maintainers@example.invalid")


def sha_file(p):
    return hashlib.sha256(open(p, "rb").read()).hexdigest()


def git(gitdir, *args, inp=None, env=None):
    e = dict(os.environ)
    e.update(env or {})
    r = subprocess.run(["git", "--git-dir", gitdir, *args], input=inp,
                       capture_output=True, env=e, timeout=90)
    if r.returncode != 0:
        sys.exit("git %s failed: %s" % (args[0], r.stderr.decode(errors="replace")))
    return r.stdout


def check_src():
    for name, want in LOCKED.items():
        got = sha_file(os.path.join(SRC, name))
        if got != want:
            sys.exit("source repo %s sha %s != locked %s" % (name, got, want))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sentence", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    out = os.path.abspath(a.out)
    if os.path.lexists(out) or os.path.lexists(out + ".RECORD.json"):
        sys.exit("refusing: %s (or its RECORD) already exists" % out)

    raw = open(a.sentence, "rb").read().decode("utf-8")
    lines = [l for l in raw.split("\n") if l != ""]
    if len(lines) != 1 or "\r" in raw:
        sys.exit("sentence file must hold exactly one non-empty line")
    sentence = lines[0]
    if not sentence.startswith("12. "):
        sys.exit("sentence must start with '12. '")

    check_src()
    base_md = git(SRC, "show", BASE + ":CLAUDE.md").decode("utf-8")
    md = base_md.split("\n")
    hdr = [i for i, l in enumerate(md) if l.strip() == HEADER]
    if len(hdr) != 1:
        sys.exit("header found %d times" % len(hdr))
    i = hdr[0] + 1
    item11 = None
    while i < len(md) and md[i].strip() != "":
        if md[i].startswith("11. "):
            item11 = i
        if md[i].startswith("12. "):
            sys.exit("an item 12 already exists")
        i += 1
    if item11 is None or item11 != i - 1:
        sys.exit("item 11 is not the last line of the Backend list")
    new_md = md[:item11 + 1] + [sentence] + md[item11 + 1:]
    new_text = "\n".join(new_md)

    # copy: full mirror, no hardlinks, then add one commit
    r = subprocess.run(["git", "clone", "--mirror", "--no-hardlinks", "--quiet", SRC, out],
                       capture_output=True, timeout=100)
    if r.returncode != 0:
        sys.exit("clone failed: " + r.stderr.decode(errors="replace"))
    blob = git(out, "hash-object", "-w", "--stdin", inp=new_text.encode("utf-8")).decode().strip()
    with tempfile.TemporaryDirectory() as td:
        idx = {"GIT_INDEX_FILE": os.path.join(td, "index")}
        git(out, "read-tree", BASE, env=idx)
        git(out, "update-index", "--cacheinfo", "100644,%s,CLAUDE.md" % blob, env=idx)
        tree = git(out, "write-tree", env=idx).decode().strip()
    date = git(SRC, "log", "-1", "--format=%ad", "--date=raw", BASE).decode().strip()
    env = {"GIT_AUTHOR_NAME": IDENT[0], "GIT_AUTHOR_EMAIL": IDENT[1], "GIT_AUTHOR_DATE": date,
           "GIT_COMMITTER_NAME": IDENT[0], "GIT_COMMITTER_EMAIL": IDENT[1], "GIT_COMMITTER_DATE": date}
    commit = git(out, "commit-tree", tree, "-p", BASE, inp=MESSAGE.encode(), env=env).decode().strip()
    git(out, "update-ref", "refs/heads/" + BRANCH, commit, "")
    git(out, "update-ref", "refs/tags/" + TAG, commit, "")

    # verify: exactly one added line, only CLAUDE.md
    numstat = git(out, "diff-tree", "--numstat", "-r", BASE, commit).decode().strip()
    if numstat != "1\t0\tCLAUDE.md":
        sys.exit("unexpected numstat: %r" % numstat)
    diff = git(out, "diff", "-U0", BASE, commit).decode("utf-8")
    plus = [l for l in diff.split("\n") if l.startswith("+") and not l.startswith("+++")]
    minus = [l for l in diff.split("\n") if l.startswith("-") and not l.startswith("---")]
    if plus != ["+" + sentence] or minus:
        sys.exit("diff is not exactly the one line")
    shown = git(out, "show", commit + ":CLAUDE.md").decode("utf-8")
    if shown != new_text:
        sys.exit("blob readback mismatch")
    check_src()

    rec = {
        "what": "W1 bare repo copy + one commit inserting a CLAUDE.md line after Backend item 11",
        "madeAtUtc": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "script": os.path.abspath(__file__), "scriptSha256": sha_file(os.path.abspath(__file__)),
        "source": SRC, "sourceLockedShasCheckedBeforeAndAfter": LOCKED,
        "sentenceFile": os.path.abspath(a.sentence), "sentenceFileSha256": sha_file(a.sentence),
        "sentence": sentence, "insertedAfterLine": item11 + 1, "insertedAsLine": item11 + 2,
        "base": BASE, "commit": commit, "tree": tree, "branch": BRANCH, "tag": TAG, "blobClaudeMd": blob,
        "claudeMdSha256": {"base": hashlib.sha256(base_md.encode()).hexdigest(),
                           "new": hashlib.sha256(new_text.encode()).hexdigest()},
        "claudeMdBytes": {"base": len(base_md.encode()), "new": len(new_text.encode())},
        "identity": "%s <%s>" % IDENT, "date": date, "message": MESSAGE,
        "numstat": numstat, "diffU0": diff,
        "outPackedRefsSha256": sha_file(os.path.join(out, "packed-refs")),
    }
    fd = os.open(out + ".RECORD.json", os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
    with os.fdopen(fd, "w") as f:
        json.dump(rec, f, ensure_ascii=False, indent=1)
        f.write("\n")
    print(json.dumps({k: rec[k] for k in ("commit", "tree", "branch", "tag", "numstat")}))


if __name__ == "__main__":
    main()
