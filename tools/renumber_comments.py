#!/usr/bin/env python3
"""One-time renumbering of a group's stored comments, parent-first (B126, #252). It reads files and writes files; it
never calls the network and prints no comment text (only doc ids and numbers), so its output can go in a report.

  tools/renumber_comments.py COMMENTS_DIR --collection KEY_comments --versions LISTING --at ISO --out OUT
        [--outbox OUTBOX_DIR --outbox-collection KEY_outbox --outbox-versions LISTING2]
  tools/renumber_comments.py --check AFTER_DIR --map OUT/map.json --at ISO

COMMENTS_DIR holds `<doc_id>.json`, the raw docs as ArtifactData `list ... out_dir` saves them. LISTING is a JSON
`{doc_id: version}` or the text of an ArtifactData list result (both line forms are read). Per doc: a `tree: true` doc
is already done; a doc whose comments lack an integer `c`, or two share one, is skipped and reported; otherwise every
comment's new `c` is its place in the reading order (a reply under the comment it answers), skipped when no number
changes. A changed doc's update is {comments, tree: true, renAt: AT}: comments by new `c`, every field kept, and
`cWas` (the old number) where it changed. With --outbox, a queued, failed or unconfirmed comment row whose target moved
gets {c, cWas} in the same batch as its post's doc; a row being sent on a changed post stops the run (exit 2).
OUT gets docs/, outbox/, batch-N.json (ArtifactData writes, each pinned with if_version, at most 50 entries and 900,000
bytes of the files it names), map.json ({doc_id: {old c: new c}}) and summary.txt. --check re-reads the docs after the
write: READBACK OK, or each mismatch (exit 1). The reading order is page.html's gReadOrder, rule for rule."""

import argparse
import json
import os
import re
import sys

MAX_ENTRIES = 50
MAX_BYTES = 900_000
FIXABLE = ("queued", "failed", "unconfirmed")


def is_int(x):
    return isinstance(x, int) and not isinstance(x, bool)


def analyze(comments, tree):
    """(rows, info): rows [(comment, depth, parent comment or None)] in reading order; info {orphans, cycles}: replies
    attached to their thread's top comment by cid (stored with no usable parent), and comments a parent cycle left to
    be visited as roots. Only comments with an integer `c` take part."""
    items = [x for x in (comments or []) if isinstance(x, dict) and is_int(x.get("c"))]

    def key(x):
        return x.get("rid") or x.get("cid")

    by_key = {}
    tops = {}
    for x in items:
        by_key.setdefault(key(x), x)
        if not x.get("rid"):
            tops.setdefault(x.get("cid"), x)
    info = {"orphans": 0, "cycles": 0}

    def parent_of(x, count=False):
        if not x.get("rid"):
            return None
        par = x.get("parent")
        q = by_key.get(par) if par and par != key(x) else None
        if q is not None and q is not x:
            return q
        t = tops.get(x.get("cid"))
        if t is not None and t is not x:
            if count:
                info["orphans"] += 1
            return t
        return None

    kids = {}
    roots = []
    for x in items:
        q = parent_of(x, True)
        if q is None:
            roots.append(x)
        else:
            kids.setdefault(id(q), []).append(x)

    def fs(x):
        return str(x.get("firstSeen") or "")

    def by_c(x):
        return x["c"]

    def sib(x):
        return by_c(x) if tree else (fs(x), -by_c(x))

    roots.sort(key=by_c)
    for k in kids.values():
        k.sort(key=sib)
    rows = []
    seen = set()

    def walk(root):
        stack = [(root, 0, None)]
        while stack:
            x, depth, par = stack.pop()
            if id(x) in seen:
                continue
            seen.add(id(x))
            rows.append((x, depth, par))
            for k in reversed(kids.get(id(x), [])):
                stack.append((k, depth + 1, x))

    for r in roots:
        walk(r)
    for x in sorted((x for x in items if id(x) not in seen), key=by_c):
        if id(x) not in seen:
            info["cycles"] += 1
            walk(x)
    return rows, info


def reading_order(comments, tree):
    """[(comment, depth, parent comment or None)] in reading order (page.html's gReadOrder rows)"""
    return analyze(comments, tree)[0]


VERBOSE = re.compile(r"\bbytes\s+version\b")
NAME = re.compile(r'"([A-Za-z0-9_.~:@+-]+)"\s+(?:\d+\s+bytes\s+version\s+)?(\d+)')


def parse_versions(text):
    """{doc_id: version} from a JSON map, or from an ArtifactData list result (`- "p123"  561 bytes  version 1  "..."`
    and the compact `"p123" 2,`; on a long line only its first match counts, so a preview can't add one)"""
    try:
        d = json.loads(text)
    except ValueError:
        d = None
    if isinstance(d, dict):
        return {str(k): int(v) for k, v in d.items() if is_int(v) or str(v).isdigit()}
    out = {}
    for line in text.splitlines():
        if VERBOSE.search(line):
            m = NAME.search(line)
            ms = [m] if m else []
        else:
            ms = list(NAME.finditer(line))
        for m in ms:
            out.setdefault(m.group(1), int(m.group(2)))
    return out


def read_text(path):
    with open(path, encoding="utf-8") as fh:
        return fh.read()


def load_docs(path):
    docs = {}
    for f in sorted(os.listdir(path)):
        if f.endswith(".json"):
            with open(os.path.join(path, f), encoding="utf-8") as fh:
                docs[f[:-5]] = json.load(fh)
    return docs


def dump(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(obj, fh, ensure_ascii=False, separators=(",", ":"))
    return os.path.getsize(path)


def target_of(row, comments):
    """the stored comment an outbox row answers (by rid, else the top comment with its cid), or None"""
    for x in comments:
        if row.get("rid") and x.get("rid") == row["rid"]:
            return x
    if not row.get("rid"):
        for x in comments:
            if not x.get("rid") and x.get("cid") == row.get("cid"):
                return x
    return None


def plan(args):
    """everything to write, worked out in memory first: (stats, docs, outbox, map); SystemExit(2) on a refusal"""
    docs = load_docs(args.comments_dir)
    versions = parse_versions(read_text(args.versions))
    st = {
        "read": len(docs),
        "tree": [],
        "unchanged": [],
        "skipped": [],
        "changed": [],
        "moved": 0,
        "orphans": 0,
        "cycles": 0,
        "outbox": [],
    }
    new_docs = {}
    maps = {}
    pids = {}
    for name in docs:
        pids.setdefault(re.sub(r"-\d+$", "", name), []).append(name)
    for name, d in docs.items():
        cs = d.get("comments") if isinstance(d, dict) else None
        if len(pids[re.sub(r"-\d+$", "", name)]) > 1:
            st["skipped"].append((name, "the post's comments are in more than one doc"))
        elif not isinstance(cs, list):
            st["skipped"].append((name, "no comments list"))
        elif d.get("tree") is True:
            st["tree"].append(name)
        elif not all(isinstance(x, dict) and is_int(x.get("c")) for x in cs):
            st["skipped"].append((name, "a comment has no integer c"))
        elif len({x["c"] for x in cs}) != len(cs):
            st["skipped"].append((name, "two comments share a c"))
        else:
            rows, info = analyze(cs, False)
            mv = {}
            out = []
            for i, (x, _, _) in enumerate(rows, 1):
                y = dict(x)
                if x["c"] != i:
                    mv[str(x["c"])] = i
                    y["cWas"] = x["c"]
                    y["c"] = i
                out.append(y)
            if not mv:
                st["unchanged"].append(name)
                continue
            new_docs[name] = {"comments": out, "tree": True, "renAt": args.at}
            maps[name] = mv
            st["changed"].append(name)
            st["moved"] += len(mv)
            st["orphans"] += info["orphans"]
            st["cycles"] += info["cycles"]
    outbox = {}
    if args.outbox:
        rows = load_docs(args.outbox)
        ov = parse_versions(read_text(args.outbox_versions)) if args.outbox_versions else {}
        for rid, row in sorted(rows.items()):
            doc = "p" + str(row.get("pid"))
            if row.get("kind") != "comment" or doc not in maps:
                continue
            if row.get("state") == "sending":
                print("a comment is being sent on %s (%s): let the run settle it, then run again" % (doc, rid))
                raise SystemExit(2)
            if row.get("state") not in FIXABLE:
                continue
            t = target_of(row, docs[doc]["comments"])
            if t is None or str(t["c"]) not in maps[doc]:
                continue
            if rid not in ov:
                print("no version for outbox row %s: nothing written" % rid)
                raise SystemExit(2)
            outbox[rid] = (doc, {"c": maps[doc][str(t["c"])], "cWas": t["c"]}, ov[rid])
            st["outbox"].append(rid)
    missing = [n for n in new_docs if n not in versions]
    if missing:
        print("no version for %s: nothing written" % ", ".join(missing))
        raise SystemExit(2)
    return st, new_docs, outbox, maps, versions


def batches(units):
    """units [(entries, bytes)] packed in order into batches of at most 50 entries and 900,000 bytes (a unit is never
    split: a doc and its outbox rows commit together)"""
    out, cur, n, size = [], [], 0, 0
    for entries, b in units:
        if cur and (n + len(entries) > MAX_ENTRIES or size + b > MAX_BYTES):
            out.append(cur)
            cur, n, size = [], 0, 0
        cur += entries
        n += len(entries)
        size += b
    if cur:
        out.append(cur)
    return out


def write(args):
    st, new_docs, outbox, maps, versions = plan(args)
    out = os.path.abspath(args.out)
    units = []
    for name, body in new_docs.items():
        size = dump(os.path.join(out, "docs", name + ".json"), body)
        entries = [
            {
                "op": "update",
                "collection": args.collection,
                "doc_id": name,
                "file_path": os.path.join(out, "docs", name + ".json"),
                "if_version": versions[name],
            }
        ]
        for rid, (doc, upd, ver) in outbox.items():
            if doc != name:
                continue
            size += dump(os.path.join(out, "outbox", rid + ".json"), upd)
            entries.append(
                {
                    "op": "update",
                    "collection": args.outbox_collection,
                    "doc_id": rid,
                    "file_path": os.path.join(out, "outbox", rid + ".json"),
                    "if_version": ver,
                }
            )
        units.append((entries, size))
    bs = batches(units)
    for i, b in enumerate(bs, 1):
        dump(os.path.join(out, "batch-%d.json" % i), b)
    dump(os.path.join(out, "map.json"), maps)
    lines = [
        "docs read: %d" % st["read"],
        "already tree: %d" % len(st["tree"]),
        "unchanged (no number moves): %d" % len(st["unchanged"]),
        "skipped: %d" % len(st["skipped"]),
    ]
    lines += ["  %s: %s" % s for s in st["skipped"]]
    lines += [
        "changed: %d" % len(st["changed"]),
        "comments moved: %d" % st["moved"],
        "orphan replies attached by cid: %d" % st["orphans"],
        "comments left to a parent cycle: %d" % st["cycles"],
        "outbox rows fixed: %d" % len(st["outbox"]),
        "batches: %d (%s entries)" % (len(bs), ", ".join(str(len(b)) for b in bs) or "none"),
    ]
    text = "\n".join(lines) + "\n"
    with open(os.path.join(out, "summary.txt"), "w", encoding="utf-8") as fh:
        fh.write(text)
    sys.stdout.write(text)
    return 0


def check(args):
    """the docs read back after the write: tree, renAt, c = 1..n in array order (the tree rule), cWas as mapped"""
    docs = load_docs(args.check)
    with open(args.map, encoding="utf-8") as fh:
        maps = json.load(fh)
    bad = []
    for name, mv in sorted(maps.items()):
        d = docs.get(name)
        if d is None:
            bad.append("%s: not read back" % name)
            continue
        cs = d.get("comments") or []
        if d.get("tree") is not True:
            bad.append("%s: tree is not true" % name)
        if d.get("renAt") != args.at:
            bad.append("%s: renAt is not %s" % (name, args.at))
        rows = reading_order(cs, True)
        if len(rows) != len(cs) or any(r[0] is not cs[i] or cs[i].get("c") != i + 1 for i, r in enumerate(rows)):
            bad.append("%s: c is not 1..%d in reading order" % (name, len(cs)))
        was = {str(x["c"]): x["cWas"] for x in cs if isinstance(x, dict) and "cWas" in x}
        want = {str(new): int(old) for old, new in mv.items()}
        if was != want:
            bad.append("%s: cWas differs from the map" % name)
    if bad:
        print("\n".join(bad))
        return 1
    print("READBACK OK %d docs" % len(maps))
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("comments_dir", nargs="?")
    ap.add_argument("--collection")
    ap.add_argument("--versions")
    ap.add_argument("--at")
    ap.add_argument("--out")
    ap.add_argument("--outbox")
    ap.add_argument("--outbox-collection")
    ap.add_argument("--outbox-versions")
    ap.add_argument("--check")
    ap.add_argument("--map")
    a = ap.parse_args(argv)
    if a.check:
        if not (a.map and a.at):
            ap.error("--check needs --map and --at")
        return check(a)
    if not (a.comments_dir and a.collection and a.versions and a.at and a.out):
        ap.error("COMMENTS_DIR, --collection, --versions, --at and --out are required")
    if a.outbox and not a.outbox_collection:
        ap.error("--outbox needs --outbox-collection")
    return write(a)


if __name__ == "__main__":
    sys.exit(main())
