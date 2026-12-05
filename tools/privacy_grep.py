#!/usr/bin/env python3
"""The public-repo check (CLAUDE.md › Other rules): prints every line of its input that names a private term (a real
chat member's name, a chat's name, the owner's device or artifact ids), and exits 1 when it found one. Clean input
prints nothing and exits 0. Run it on a branch's whole diff before every push:
  git diff origin/main | python3 tools/privacy_grep.py
The terms are private, so they live outside the repo, in `.claude/private-terms.txt` (never committed): one term per
line, matched case-insensitively as a whole word (a line may be a regular expression, e.g. `tea ?time`); `#` starts
a comment; a line starting with `!` is an allowed phrase, taken out before matching (`!Ben Brooks`, a mock-cast name).
$MC_PRIVATE_TERMS names another file. A worktree finds the main checkout's file. No terms file: exit 2."""

import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def terms_path():
    """the terms file: $MC_PRIVATE_TERMS, else .claude/private-terms.txt in this checkout or the main checkout"""
    if os.environ.get("MC_PRIVATE_TERMS"):
        return os.environ["MC_PRIVATE_TERMS"]
    places = [HERE]
    try:
        common = subprocess.run(
            ["git", "rev-parse", "--path-format=absolute", "--git-common-dir"],
            cwd=HERE,
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()
        places.append(os.path.dirname(common))
    except (OSError, subprocess.CalledProcessError):
        pass
    for p in places:
        f = os.path.join(p, ".claude", "private-terms.txt")
        if os.path.exists(f):
            return f
    return os.path.join(HERE, ".claude", "private-terms.txt")


def load(path):
    """(pattern for the terms, pattern for the allowed phrases or None) from a terms file"""
    terms, allowed = [], []
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            if line.startswith("!"):
                allowed.append(re.escape(line[1:].strip()))
            else:
                terms.append(line)
    if not terms:
        raise ValueError("no terms in " + path)
    found = re.compile(r"\b(?:" + "|".join(terms) + r")\b", re.I)
    return found, (re.compile("|".join(allowed), re.I) if allowed else None)


def scan(lines, found, allowed=None):
    """the lines that name a private term once the allowed phrases are taken out"""
    out = []
    for line in lines:
        text = allowed.sub(" ", line) if allowed else line
        if found.search(text):
            out.append(line.rstrip("\n"))
    return out


def main():
    path = terms_path()
    if not os.path.exists(path):
        print(
            "privacy_grep: no terms file at %s. Create it (one private term per line, see this script's header) or set "
            "MC_PRIVATE_TERMS; the check can't pass without it." % path,
            file=sys.stderr,
        )
        return 2
    try:
        found, allowed = load(path)
    except (ValueError, re.error) as e:
        print("privacy_grep: %s: %s" % (path, e), file=sys.stderr)
        return 2
    hits = scan(sys.stdin, found, allowed)
    for h in hits:
        print(h)
    return 1 if hits else 0


if __name__ == "__main__":
    sys.exit(main())
