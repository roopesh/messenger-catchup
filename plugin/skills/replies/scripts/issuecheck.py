#!/usr/bin/env python3
"""Check an issue draft before a run files it on the plugin's public repo (F45, #140; references/issues.md).

    python3 issuecheck.py DRAFT.md META.json [PEOPLE.json ...]

DRAFT.md: the title on its first line ("# …"), then the body. META.json: meta/chat as the run got it (its `chats`
name every chat and group on the page). PEOPLE.json: a chat's people/index, one per chat the run has.

Prints JSON. `ok:false` with `hits` (each name, id or address found, and what it is) when the draft holds a chat's
or group's name, short name, tag, key, thread or group id, the owner's name or an alias, a person's name, a message
id, a Facebook or Messenger address with an id, or a long number. Never file while it refuses. `ok:true` adds
`title`, `body` and `link`: a prefilled "new issue" link, its body cut short so the link stays openable.
"""

import json
import re
import sys
import urllib.parse

REPO = "roopesh/messenger-catchup"
LINK_MAX = 6000  # characters in a prefilled link; GitHub refuses an over-long one (414)
MIN_NAME = 3  # shorter names (a one- or two-letter key or tag) match too much ordinary text to check

PATTERNS = [
    (r"mid\.\$[\w\-.]+", "a message id"),
    (r"(?:facebook|messenger)\.com/\S*\d{5,}\S*", "an address with an id"),
    (r"(?:facebook|messenger)\.com/(?:messages/t|groups|t)/[\w.\-]+", "a chat or group address"),
    (r"(?<![\w.])\d{9,}(?![\w.])", "a long number (an id)"),
]


def load(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def data(doc):  # a document as ArtifactData saves it ({id, data, version}) or bare
    return doc["data"] if isinstance(doc, dict) and isinstance(doc.get("data"), dict) else doc


def terms(meta, people):
    """Every name and id the draft must not hold, with what it is."""
    out = []

    def add(v, what):
        if isinstance(v, str) and len(v.strip()) >= MIN_NAME:
            out.append((v.strip(), what))
        elif isinstance(v, (int, float)) and not isinstance(v, bool) and v > 99999:
            out.append((str(int(v)), what))

    for k in ("threadName", "shortName", "ownerName", "thread", "chatUrl"):
        add(meta.get(k), "the page's " + k)
    for a in meta.get("ownerAliases") or []:
        add(a, "an owner alias")
    for key, c in (meta.get("chats") or {}).items():
        if not isinstance(c, dict):
            continue
        add(key, "a chat key")
        for k in ("name", "tag", "thread", "group", "url"):
            add(c.get(k), "a chat's " + k)
    for p in people:
        for full, info in (data(p).get("people") or {}).items():
            add(full, "a person's name")
            for s in (info or {}).get("shown") or []:
                add(s, "a person's name")
    return out


def check(draft, meta, people=()):
    meta = data(meta)
    lines = draft.strip().splitlines()
    head = lines[0] if lines and lines[0].startswith("#") else ""
    title = re.sub(r"^#+\s*", "", head).strip()
    body = "\n".join(lines[1:] if head else lines).strip()
    hits = []
    for t, what in terms(meta, people):
        pat = r"(?<!\w)" + re.escape(t) + r"(?!\w)"
        if re.search(pat, draft, re.I):
            hits.append({"text": t, "is": what})
    for pat, what in PATTERNS:
        for m in re.finditer(pat, draft):
            hits.append({"text": m.group(0), "is": what})
    if not title:
        hits.append({"text": "", "is": "no title: put it on the first line as '# …'"})
    seen, uniq = set(), []
    for h in hits:
        if (h["text"].lower(), h["is"]) not in seen:
            seen.add((h["text"].lower(), h["is"]))
            uniq.append(h)
    if uniq:
        return {"ok": False, "hits": uniq}
    return {"ok": True, "title": title, "body": body, "link": link(title, body)}


def link(title, body):
    base = "https://github.com/%s/issues/new?" % REPO
    q = lambda b: base + urllib.parse.urlencode({"title": title, "body": b})
    if len(q(body)) <= LINK_MAX:
        return q(body)
    cut = "\n\n(cut short: the run's report has the rest)"
    lo, hi = 0, len(body)
    while lo < hi:  # the longest start of the body whose link fits
        mid = (lo + hi + 1) // 2
        if len(q(body[:mid] + cut)) <= LINK_MAX:
            lo = mid
        else:
            hi = mid - 1
    return q(body[:lo] + cut)


def main(argv):
    if len(argv) < 3:
        sys.exit(__doc__)
    with open(argv[1], encoding="utf-8") as f:
        draft = f.read()
    print(json.dumps(check(draft, load(argv[2]), [load(p) for p in argv[3:]]), indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main(sys.argv)
