#!/usr/bin/env python3
"""Messenger Catch-up build tool (generic).
  catchup.py bootstrap WORK DBDIR    DBDIR = ArtifactData out_dir holding chunks/*.json, the threading and summary
                                     collections (threading/*.json, summary/*.json) and meta/chat.json. Reads either
                                     layout (below). Writes WORK/all.json, WORK/base/*, WORK/state.json. It stops if
                                     threading and summary disagree on the last message built (a write that half landed);
                                     add --rollback to count threading's extra messages as not built yet. A pair from
                                     different writes (rev) passes when it fits together as a build would check; when it
                                     doesn't, --rollback files the summary's items under threading's conversations
                                     (nothing dropped), and the next build or `relink` with the spec {} writes it.
  catchup.py build WORK RUNDIR SPEC  RUNDIR = out_dir with the touched chunks/*.json + meta/chat.json fetched after import,
                                     and the whole threading and summary collections (listed at step 5). Writes the
                                     documents that changed into RUNDIR/out/{threading,summary}/ and
                                     RUNDIR/out/manifest.json (what to write, in which batches, and what to delete after),
                                     then advances WORK (all.json, base, state), keeping the previous WORK in WORK/prev.
                                     RUNDIR/out/merged/ holds the whole state as the page merges it, for checking only.
  catchup.py restore WORK            Undo the last build or relink (WORK back to WORK/prev): after a refused DB write, or to
                                     rebuild the same RUN with a corrected spec.
  catchup.py relink WORK RUNDIR SPEC Correct links (relink) or conversations (move) of messages already built, when
                                     there's nothing new to build. RUNDIR holds the whole threading collection (list),
                                     and summary too for a move, bullets or dealEdit; SPEC holds only "relink", "move"
                                     (with newconvs for it), "bullets" and "dealEdit" (checked as a build checks them,
                                     after the move: a claim moved to its offer gets its bullet and claims entry in the
                                     same write), or is {} after bootstrap --rollback refiled the summary (it writes
                                     both). Writes RUNDIR/out/manifest.json and the documents it names, then advances
                                     WORK's threading (and summary), keeping the previous WORK in WORK/prev. It also
                                     takes "closeOpen" with its "answered" (B69: a reaction found later answered an open
                                     question, with nothing new to build).
  catchup.py scan-args WORK RUNDIR HELPER [--no-backfill]
                                     Step 3: prints, on its first line, the JSON of every argument the helper's `full`
                                     takes from the database (#144); RUNDIR holds meta/chat, HELPER is the helper's version
                                     (data-mc-helper; "none" when injected). stops and base: the newest stored ids and
                                     lastI, or with a photo still owed and helper 4.8 or later (#146) the backfill's
                                     (from S, the oldest slot the photos blocks still owe at or after max(lastI - 300, 3),
                                     #165, #169: the ids of #S-3..#S-1 and S-1; none owed, no backfill), with old
                                     (lastI - S + 1, the stored messages the window starts with) and skip, the photo
                                     slots the page holds from S on (it names the photos blocks to get into RUNDIR first,
                                     an empty {} file for one that isn't there, and says BACKFILL on a second line). rxBack (B69: stored messages to read
                                     reactions on again: from lastI back to the catch-up marker, else to where the last
                                     refresh's messages start, else none), rxIds (Messenger ids: first the messages of
                                     the user's reactions Claude couldn't confirm, meta/chat.rxWant (#168), then the
                                     open questions and Needs you messages of the last 3 days, newest first, at most
                                     20 in all, never the user's own), rxSum (meta/chat.rxSum, passed through),
                                     rxHave (B95: WORK's stored x/xw for each rxIds message, none for rxWant's) and
                                     rxFrom "last" when there's no catch-up marker. names (B105, helper 5.5): the
                                     chat's stored shown names that contain ": " (a nickname like "Cy: Night Owl"),
                                     longest first, at most 20, [] when none, for the reader. partMax (B130, helper
                                     5.7): the part size, PART_MAX, always; a last line "PARTS: …" says a capture longer
                                     than it comes in parts (references/troubleshooting.md › Parts). required (B144,
                                     #279): only when a step is owed, first in the JSON and as "REQUIRED: …" lines on
                                     stderr before it: PAGE UPDATE FIRST when meta/chat.pageVersion is older than
                                     page.html's PAGE_VERSION (one that can't be read counts as older; a newer one says
                                     nothing), INJECT THE HELPER when HELPER is older than the shipped @version (as
                                     helper-check judges it; "none" says nothing). `build` says the page line on stderr.
  catchup.py helper-check VERSION     Step 2 (B138, #269, #274): VERSION is the installed helper's data-mc-helper ("none" when
                                     there is none). Prints {"action":"use"|"inject","installed","shipped"} and, for inject, the
                                     "line" the run report shows ("injected helper 5.8 over installed 5.2"). Inject when none is
                                     installed or its version is older than the skill's (number by number; one not read as
                                     major.minor counts as older); use it when equal or newer. references/helper.md › Versions.
  catchup.py rx-sync WORK RUNDIR     B95: after a reactions-only import that changed stored messages, bring WORK's copy
                                     of their reactions up to the chunks in RUNDIR (the ones the toast names).
  catchup.py restore-summary WORK RUNDIR BACKUPDIR [DECISIONS] [--dry-run] [--backup=NAME]
                                     Put back what sessions before v1.17 dropped from the summary, from the copy they saved
                                     in the page's `backups` collection (BACKUPDIR = out_dir with backups/*.json; its parts,
                                     {part:"a"|"b"…, of}, are joined and must all be there). RUNDIR holds the whole threading
                                     and summary collections (list). --dry-run prints only counts. Without DECISIONS, the
                                     backup's open questions that would come back are written to RUNDIR/out/restore-open.json
                                     with the later messages in their conversations, and nothing else is written. With
                                     DECISIONS ({"<ask>": "open" | {"answer", "refs"}}), it writes the summary documents and
                                     RUNDIR/out/manifest.json as a build does and advances WORK's summary (`restore` undoes it).
                                     The refresh skill's references/restoring-a-summary.md has the whole procedure.
  catchup.py days WORK RUNDIR [--backfill] [--max=N]
                                     The day summaries to write (F29), each day's file in RUNDIR/out/days/<day>.txt.
                                     RUNDIR holds step 5's chunks and its query of the newest daySummaries (a
                                     daySummaries/ folder, empty if need be). A refresh: the day in progress gets an
                                     UPDATE (its summary so far and only the messages after its toI) or a NEW one (all
                                     its messages), and a day that has ended its FINAL rewrite from all its messages: the
                                     days after the newest summary (none yet: the newest day and the newest finished day,
                                     unless RUN's `list digests`, when there, has its digest) and any not final, oldest
                                     first, 3 at most. --backfill (RUNDIR: the whole collection, listed a page at a time,
                                     with an empty daySummaries/.all after the last page): finished days without their
                                     final summary, newest first, up to 5 days (or N) and 2,000 messages.
  catchup.py day-summaries WORK RUNDIR SPEC
                                     The backfill's write: SPEC is {"daySummaries": {...}} alone, days that have ended.
                                     Saves what it replaces in RUNDIR/out/backup/ and writes RUNDIR/out/manifest.json;
                                     WORK doesn't move.
  catchup.py check-day-summaries WORK RUNDIR AFTERDIR
                                     After that write, AFTERDIR = a fresh whole listing (with .all): every day it held
                                     is still there (a final one unchanged), every day written is there, and how many
                                     finished days still need one. The refresh skill's references/day-summaries.md has
                                     both procedures.
  catchup.py captions WORK RUNDIR [SPEC] [--max=N]
                                     Captions for photos stored before (R13): RUNDIR holds `list photos` and `list
                                     captions`. Without SPEC: the next N (50) stored photos with no caption, oldest first,
                                     how to open each and the messages around it (RUNDIR/out/captions-todo.json and .txt).
                                     With SPEC {"captions": {...}} alone, each slot a stored photo: writes
                                     RUNDIR/out/manifest.json; WORK doesn't move. references/photos.md › Captions for
                                     older photos.
  catchup.py chats META.json [KEY]   Several chats on one page (F1). Without KEY: the one write that adds meta/chat.chats
                                     to a page from before F1 ({} when it has it). With KEY: where that chat's documents
                                     live, its --chat argument, whether its replies go out without asking, for a
                                     group where its posts are (postUrl, for its queued comments), and for a pending
                                     chat the meta/chat-KEY to seed. references/chats.md.
  catchup.py run-plan META.json SKIPPED.json [--done=KEY,KEY] [--failed=KEY,KEY] [--started=ISO]
                     [--stop --why=W --stop-chat=KEY --stop-msg=TEXT] [--scheduled] [--runs=RUNS.json --added=N]
                                     A run over every chat (F1): the next chat (the first chat, then those the last run
                                     left in refresh/skipped, the others by order, pending ones last), none with --stop
                                     or, in a scheduled run (--scheduled), once its limit (meta/chat.runMinutes, 15) has passed;
                                     a scheduled run also leaves chats not due by How often (`later`). The
                                     refresh/status write for that point, and at the end the refresh/skipped write
                                     and, with --runs, the refresh/runs document (F52) in runs-doc.json; --stop
                                     records why (--why=chrome|hidden|selfcheck|lock, B113). Prints photosUntil (when
                                     to stop waiting for photos) and, at the run's end, tabs (close them, B114).
                                     references/chats.md › A run over every chat, Run history.
  catchup.py allchats META.json DRAFT.json --done=KEY,KEY [--new=KEY,KEY] [--failed=KEY,KEY] [--later=KEY,KEY]
                     [--started=ISO] The summary across chats (F1 stage C) at the end of a run over every chat: checks
                                     DRAFT.json {"points":[{"h","t"}]} (1-10 points, each citing [key#n] of a chat on the
                                     page, no bare [#n]) and prints the allchats/summary document to write, with each
                                     chat's state in that run; {"doc": null} when no chat brought new messages.
                                     references/chats.md › The summary across chats.
  catchup.py versions [TZ --added=N --chrome=ID --helper=V]  (a group: --posts=N --comments=M for --added)
                                     `versions.page` and `versions.helper` for meta/chat (references/database.md ›
                                     Versions), read from this skill's assets/page.html and assets/helper.user.js.
                                     With TZ (meta/chat.tz): the run's record writes for step 7, every path (nothing new:
                                     --added=0), one update per document: the first chat's meta/chat {lastRefresh,
                                     coverage, versions}; with --chat=KEY, meta/chat-KEY {lastRefresh, coverage} and
                                     meta/chat {versions} without refresh. lastRefresh is now in TZ ("Mon Nov 23, 9:04
                                     AM"), coverage "Refreshed Mon Nov 23, 9:04 AM: 12 new messages." (or "nothing
                                     new."), browsers this Chrome's {helper, at} (ID: its deviceId; V: data-mc-helper).
  --chat=KEY (any command above)     Work on the added chat KEY: out_dirs hold its documents under their own names
                                     (cam_chunks/, meta/chat-cam.json), manifests name its collections, and a WORK
                                     belongs to one chat. Without it, the page's first chat, as before.
LAYOUT (v1.17). A database document holds at most 256 KiB, so threading and summary are collections of documents:
  threading/current {layout:2, block, blocks:[ids], to, note, builtAt, rev, summaryRev?, convs:[conversations with no
                   messages yet]}
  threading/b<start>-<hash> {start, convs:[{id,title}] starting in the block, members:{conv:[i...]}, links:{i:[p,t]}}
  summary/current {layout:2, block, blocks:[ids], activeFrom, version, toI, generatedAt, rev, fromI?, mentionsNote?,
                   convs, open, answered, mentions, deals: the items whose messages reach activeFrom}
  summary/b<start>-<hash> {start, convs (by last message), open, answered, mentions, deals (by first message):
                   older items by the block of their messages; syn:{conv:[bullets]}: a conversation's bullets
                   from this block, so no document grows with one conversation}
  A block covers BLOCK messages from start. Its id carries a hash of its content, so a changed block is a new
  document: nothing anyone reads is overwritten until `current` names the new one, and a retry finds what an
  interrupted write already created. Merged, these are exactly the old single documents (newest-first lists:
  current, then blocks newest first; deals: blocks oldest first, then current). The old layout, one `current`
  document each without `layout`, is still read, and the first build converts it. Nothing is ever dropped: the
  cleanup deletes only blocks the replaced `current` named and the new one doesn't, never blocks no `current` names.
  summary.fromI (optional, pages from before v1.17): the first message the stored summary covers. Earlier sessions
  dropped older conversations and moved it; the page offers to summarize spans before it. A build keeps it as is;
  restore-summary moves it back to what the backup covered (or removes it when the summary covers everything).
  rev: every write puts one new revision token in both `current` documents (a relink with no move, bullets or
  dealEdit writes only threading, naming summary's rev in summaryRev). Bootstrap refuses a pair from different writes (one that only
  partly landed) unless it fits together, and a build or relink refuses a database whose rev isn't the one WORK was
  built from.
SPEC (JSON): {"join":{"convid":[i,...]}, "links":{"i":[parent,"r|rq|rg|i|c"] or null for no link},
  "newconvs":[{"id","title","tag","outcome","key":[...]}], "bullets":{"convid":[["text",[refs]],...]},
  "sections":{"convid":[[i,"title"],...]} (B64: message i, a member of that conversation after this build, starts a
  sub-topic the page shows as a small heading over it; one line of at most 60 characters; the same i again retitles it,
  "title" null removes it; kept on the conversation as sections:[[i,"title"],...] in message order, and dropped with a
  message a move takes elsewhere),
  "outcome":{"convid":"..."}, "key":{"convid":[...]}, "deals":[{kind,tag,conv,text,links?,refs,claims?,status?,statusAt?}],
  "dealEdit":{"convid":{"text":"...","addRefs":[...],"addClaims":[{i,who,n}],"removeClaims":[i],
  "status":"sold"|"pending"|null,"statusAt":i,"index":n,"ref":i}} (index or ref only when the conv has several deals;
  ref: a message of the deal; index is refused where the same spec moves or adds deals), "open":[{conv,ask,to,note}], "closeOpen":[ask,...],
  "answered":[{conv,ask,answer,refs}], "mentions":[{"note","refs":[[i],...],"answered"?:"nothing asked"}] (the
  "answered" only for banter that asks nothing: a laugh, joke, thanks, agreeing; build, and a relink that writes the
  summary, settle every unsettled mention the user reacted to, replied to or wrote after in its conversation:
  SETTLED lines), "settle":[{ref,answer}] (B69: the mentions citing ref get `answered` by hand, and leave the page's
  Needs you),
  "daySummaries":{"YYYY-MM-DD":{"sections":[{"h":"heading","bullets":[["text",[refs]],...]}],"open":[["text",[refs]],
  ...]}} (a day's fuller summary, F29: at least one section, each a one-line heading and at least one bullet; "open"
  (optional, [] when nothing is) what's still open; every bullet one line of plain text, no length cap, citing at least
  one stored message of that day by its date label d (the browser's zone; a day never goes back). The whole summary
  each time: the day in progress is updated from its summary so far (written full:false), a day that has ended is
  rewritten from all its messages (full:true, fullToI; final:true when a later day was already stored); messages still
  dated with a day that ended in meta/chat.tz come as updates (full and fullToI kept) until it's rewritten as final. A final day is refused,
  and so is one that needs nothing (catchup.py days says what's due). Written to daySummaries/d<YYYY-MM-DD> {day,
  fromI, toI, n, at, full, fullToI?, final, sections:[{h, bullets:[{t, refs}]}], open:[{t, refs}]}, pinned when RUN's query
  holds it; a day older than everything a full query of the newest 5 returned is refused. The old "digests" key is
  refused: refreshes no longer write digests),
  "report":[["text",[refs]],...] (this run's report, saved for the page's By day tab: up to 8 bullets of at most 25
  words and 300 bytes, each citing 1-10 of the messages this build adds; [] when nothing stands out. Required when RUN
  holds a reports/ folder (step 5's query of the newest reports), except on the first build. Saved under the day of
  the messages: reports/d<YYYY-MM-DD> {day, runs:[{at, fromI, toI, n, bullets:[{t, refs}]}], dropped?}, one run per
  day the build's messages cover (a run over midnight is split, each bullet going to the days it cites, with those
  refs); a run of the same messages already there is replaced; pinned when RUN holds that day),
  "captions":{"<i>":{"<k>":"caption"}} (what photo slot k of message i shows, from the photo and the messages around
  it: one line of at most 200 characters, trimmed; message i stored or in this build, with a photo; merged slot by
  slot into captions/b<start> {start, byK:{"<i>":{"<k>":"caption"}}}, one per 500 messages, pinned when RUN's `list
  captions` holds it),
  "relink":{"i":[parent,type] or null} (relink: messages an earlier build threaded; null removes the link),
  "move":{"i":"convid" or "new"} (a built message and its Messenger replies (r, rq, rg) into another conversation: an
  existing one, one in newconvs, or "new"; its own link must end up in that conversation or null. Messages linked to
  it by a guess (i, c) stay, re-pointed to its old parent: printed as LEFT. A conversation left empty is dropped (DROP
  prints its title, tag and outcome) and its summary items go along, otherwise the items whose messages all moved)}
Link defaults per new message: Messenger reply link (pi / pmid) -> 'r' ('rq' if matched by quote in-browser);
else quote match against stored history (same author + first 20 chars, latest wins) -> 'rq';
reply to a photo with no Messenger link -> latest photo by that author, 'rg' + a CHECK warning;
a reply whose parent can't be found -> no link (WARN);
else 'c' if same author as the previous member of its conversation, otherwise 'i' to that member (printed as GUESS
for review; none if that member is over 3 h older -> ROOT). Override any GUESS in "links" and rebuild.
A link whose parent sits in another conversation prints a WARN (the page would show it as a new thread).
A deal may carry claims [{i, who: f of message i, n: count, default 1}] ordered by i, and status "sold"|"pending" with
statusAt (the message that closed it). In a chat whose meta/chat.topic or threadName suggests buying, selling or
trading, a short claim ("In", "in for 2", "In x2", "Dibs", "Sold", "PM'd", ...) prints REACT? i (who: "text") -> up to
3 posts it may react to, by others in the 3 days before: photo posts and open deals' messages first, then text offers,
newest first in each; a raffle post is marked "(raffle)". The seller's own "Sold", "SPF" or "pending" (with a short
tail) after their own post prints CLOSE?. These lines only inform: nothing is linked. A build on a chat with no
meta/chat.topic prints a NOTE to set it."""

import json, sys, re, os, glob, collections, shutil, datetime, hashlib, copy, time


def _n(s):
    s = re.sub("[\U0001f000-\U0001faff\u2600-\u27bf\ufe0f\u200d]", "", s or "")  # Messenger drops emoji from quotes
    s = re.sub(r"\s+", " ", s).strip().rstrip("…").strip().lower()
    return re.sub(r'^[^\w@$#("\']+', "", s)


def _who_ok(m, p):
    r = m.get("r") or ""
    if r.lower() == "you":
        return p["f"] == "You"
    if r.lower() in ("themself", "themselves", "himself", "herself", "yourself"):
        return p["f"] == m["f"]
    return p["f"] == r or r.startswith(p["f"]) or p["f"].startswith(r)


def resolve(m, pool, window=300, n=20, short=12):
    """Parent of a reply from its quote -> (i, type, doubt). doubt is None when the match is solid, else why to CHECK it."""
    if not m.get("r"):
        return None, None, None
    cand = [p for p in pool if m["i"] - window <= p["i"] < m["i"] and _who_ok(m, p)]
    q = _n(m.get("q"))
    latest = lambda c: max(c, key=lambda p: p["i"])["i"]
    if q in ("", "attachment", "photo", "gif", "video", "sticker"):
        c = [p for p in cand if p.get("p") or p.get("a") or not p.get("b")]
        return (latest(c), "rg", None) if c else (None, None, None)
    if len(q) < short:  # "ok", "Yes": only the same whole text counts, and it's still worth a look
        c = [p for p in cand if _n(p.get("b")) == q]
        return (latest(c), "rq", "short quote, same text") if c else (None, None, None)
    key = q[:n]
    c = [p for p in cand if _n(p.get("b")).startswith(key)]
    if c:
        return latest(c), "rq", None
    c = [p for p in cand if key in _n(p.get("b"))]
    return (latest(c), "rq", "quote found inside the text, not at its start") if c else (None, None, None)


def _min(m):  # date from d, time by regex from t, so any Messenger label form (old dates) parses
    d = datetime.date.fromisoformat(m["d"])
    x = re.search(r"(\d{1,2}):(\d{2})\s*([AP]M)", m.get("t") or "", re.I)
    if not x:
        return d.toordinal() * 1440
    return (
        d.toordinal() * 1440 + (int(x.group(1)) % 12 + (12 if x.group(3).upper() == "PM" else 0)) * 60 + int(x.group(2))
    )


def _short(m):
    return (
        (m.get("b") or "").replace("\n", " ")[:60]
        + (" [photo]" if m.get("p") else "")
        + (" [link]" if m.get("a") else "")
    ) or "[media]"


def _load(p):
    with open(p, encoding="utf-8") as fh:
        return json.load(fh)


def _dump(o, p):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8") as fh:
        json.dump(o, fh, ensure_ascii=False)


TZ = "America/Los_Angeles"


def _ts(tz=None):  # "Fri Nov 6, 8:41 PM" in the chat's time zone (or tz)
    try:
        import zoneinfo

        d = datetime.datetime.now(zoneinfo.ZoneInfo(tz or TZ))
    except Exception:  # no tz database here: fall back to the system clock's zone
        d = datetime.datetime.now().astimezone()
    return "%s %d, %d:%02d %s" % (
        d.strftime("%a %b"),
        d.day,
        (d.hour % 12) or 12,
        d.minute,
        "AM" if d.hour < 12 else "PM",
    )


LINK_TYPES = ("r", "rq", "rg", "i", "c")
NEAR_MIN = 5  # B93: a conversation's unlinked first message this close after the chat's previous message is flagged
NOTE_RE = r"^\d+ reply links.*?\(replies to photos\) by best match"

WFILES = ("all.json", "base/threading.json", "base/summary.json", "base/layout.json", "state.json")

BLOCK = 1000  # messages per block document
DOC_LIMIT = 240 * 1024  # a build fails above this; the database refuses documents over 256 KiB (262,144 bytes)
SOFT = 96 * 1024  # summary/current above this archives one more block (activeFrom moves up a block)
BATCH_DOCS = 48  # documents per batch: the tool takes 50 writes, and the last batch adds meta/chat and refresh/status
BATCH_BYTES = 900 * 1024  # the tool takes 1 MiB per batch
LAYOUT_KEYS = ("layout", "block", "blocks", "activeFrom")
BLOCK_ID = re.compile(r"^b\d{6,}-[0-9a-f]{8}$")
# Several chats on one page (F1): with --chat=KEY a command works on that added chat. Its documents live in collections
# named KEY_<collection> (cam_chunks, cam_summary, ...), meta/chat-KEY and refresh/lastImport-KEY, and an out_dir holds
# them under those names (RUN/cam_chunks/, RUN/meta/chat-cam.json). Without it, the page's first chat: the original
# names, so a page with one chat works exactly as before.
CHAT = None
CHAT_COLLS = (
    "chunks",
    "threading",
    "summary",
    "daySummaries",
    "digests",
    "reports",
    "photos",
    "captions",
    "people",
    "posts",
    "comments",
)
CHAT_COLLS += ("outbox", "rangeSummaries")
KEY_MAX, TAG_MAX = 6, 8


def set_chat(key):
    global CHAT
    assert key is None or re.fullmatch(r"[a-z0-9]{1,%d}" % KEY_MAX, key), (
        "--chat takes a chat's key: 1-%d lowercase letters and digits (meta/chat.chats)" % KEY_MAX
    )
    CHAT = key


def coll(name):  # a collection's name for the chat this run is for
    return CHAT + "_" + name if CHAT and name in CHAT_COLLS else name


def doc_path(p):  # a document path ("meta/chat", "chunks/c0000") for the chat this run is for
    if CHAT and p in ("meta/chat", "refresh/lastImport"):
        return p + "-" + CHAT
    head, _, rest = p.partition("/")
    return coll(head) + ("/" + rest if rest else "")


def _in(base, rel):  # where an out_dir holds a collection folder or meta/chat.json for this chat
    return os.path.join(base, doc_path(rel[:-5]) + ".json" if rel.endswith(".json") else coll(rel))


def _same_chat(st, what):
    have = st.get("chat")
    assert have == CHAT, "%s is for %s, not %s: use a separate WORK for each chat, and run with %s" % (
        what,
        "chat " + have if have else "the page's first chat",
        "chat " + CHAT if CHAT else "the page's first chat",
        "--chat=" + have if have else "no --chat",
    )


def key_from(s):  # the same rules as the page's keyFrom and tagFrom
    return re.sub(r"[^a-z0-9]", "", str(s or "").lower())[:KEY_MAX] or "chat"


def tag_from(s):
    return ((str(s or "").split() or ["Chat"])[0])[:TAG_MAX]


def home_entry(meta):
    nm = meta.get("shortName") or meta.get("threadName")
    return {
        "name": meta.get("threadName") or meta.get("shortName") or "Messenger chat",
        "tag": tag_from(nm),
        "color": 1,
        "order": 0,
        "state": "active",
        "home": True,
    }, key_from(nm)


def chats_of(meta):
    """{key: entry} with the home chat always in it: a page without meta/chat.chats holds one chat."""
    h, hk = home_entry(meta)
    got = {k: v for k, v in (meta.get("chats") or {}).items() if isinstance(v, dict)}
    if not any(v.get("home") for v in got.values()):
        got[hk] = h
    return {k: dict(h, **v) if v.get("home") else v for k, v in got.items()}


def is_group(c):
    """F25: a meta/chat.chats entry for a Facebook group; one without `kind` is a Messenger chat."""
    return c.get("kind") == "group"


def auto_for(meta, key):
    """Whether a reply queued in chat KEY goes out without asking: the chat's own setting, else the page default."""
    a = (chats_of(meta).get(key) or {}).get("auto")
    return a if isinstance(a, bool) else bool(meta.get("outboxAuto"))


def chats_cmd(meta_file, key=None):
    """`catchup.py chats META.json`: the write that adds meta/chat.chats to a page from before F1 ({} when it has it;
    write it as one pinned meta/chat update). `catchup.py chats META.json KEY`: where that chat's documents live, whether
    its replies go out without asking, and for a pending chat the meta/chat-KEY to seed."""
    meta = _load(meta_file)
    if key is None:
        h, hk = home_entry(meta)
        print(json.dumps({} if isinstance(meta.get("chats"), dict) else {"chats": {hk: h}}))
        return
    cs = chats_of(meta)
    assert key in cs, "no chat %r on this page (its keys: %s)" % (key, ", ".join(sorted(cs)))
    c = cs[key]
    was = CHAT
    set_chat(None if c.get("home") else key)
    out = {
        "key": key,
        "name": c.get("name"),
        "tag": c.get("tag"),
        "state": c.get("state"),
        "home": bool(c.get("home")),
        "chatArg": "" if c.get("home") else "--chat=" + key,
        "auto": auto_for(meta, key),
        "meta": doc_path("meta/chat"),
        "lastImport": doc_path("refresh/lastImport"),
        "collections": {n: coll(n) for n in CHAT_COLLS},
    }
    set_chat(was)
    if is_group(c):
        # F25: a group is read by references/groups.md, not a Messenger scan; its queued comments (collections.outbox,
        # approved by `auto`) post on the post at postUrl (G3a, references/outbox.md › Group comments)
        out.update(
            {
                "kind": "group",
                "group": c.get("group"),
                "url": c.get("url"),
                "start": c.get("start") or {"days": 7},
                "read": c.get("read") or "all",
                "postUrl": "https://www.facebook.com/groups/%s/posts/{pid}/" % c.get("group"),
            }
        )
        if c.get("state") == "pending":
            out["seed"] = {"kind": "group", "key": key, "group": c.get("group"), "groupName": c.get("name"), "nextP": 1}
        print(json.dumps(out, indent=1))
        return
    if c.get("state") == "pending" and not c.get("home"):
        out["seed"] = {
            "kind": "messenger-catchup",
            "key": key,
            "thread": c.get("thread"),
            "chatUrl": c.get("url"),
            "threadName": c.get("name"),
            "shortName": c.get("tag"),
            "firstCount": c.get("start") or (FIRST_DAYS_CAP if c.get("days") else 300),
            "chunkSize": 82,
            "lastI": -1,
            "anchorMids": [],
            "markerMode": None,
        }
        if c.get("days") and not c.get("start"):
            out["seed"]["firstDays"] = c["days"]
    print(json.dumps(out, indent=1))


FIRST_DAYS_CAP = 5000  # F34: a first read of N days also stops at this many messages, in case no time label reads
RUN_MINUTES = 15  # a scheduled run over every chat starts no new chat from this many minutes on (F1 stage B)
RUN_CHOICES = (15, 30, 45)  # the page's "Stop a scheduled run after" (meta/chat.runMinutes, F46 #136)
EVERY_SLACK = 15  # How often: a chat is due this many minutes early (a chain run starts 3 minutes early each time)
PHOTO_MARGIN = (
    3  # B114: a scheduled run over several chats waits for photos until its time limit less this many minutes
)
PHOTO_ASKED = 10  # ... a run the user asked for (no time limit): this many minutes for each chat's photos
PHOTO_ONE_CHAT = RUN_MINUTES - PHOTO_MARGIN  # ... a page with one chat: this many minutes after the lock's startedAt
STOP_WHYS = ("chrome", "hidden", "selfcheck", "lock")  # B113: run-plan --stop --why=
STOP_MSG_MAX = 120
TABS_END = (
    "Last, after anything that still uses Chrome (outbox, people.md, groups): if a page tab is still storing photos "
    "(refresh/lastImport uploading) and it's before photosUntil, read refresh/lastImport every 20-30 s until it's "
    "done or that time. Then close every tab this run opened with tabs_close_mcp, the page tab too: photos it didn't "
    "store stay owed for the next run (say how many in the report). The group goes with its last tab."
)


def every_of(meta, c):
    """How often a scheduled run refreshes chat C, in minutes (0: every run): its own `every` (0 included), else the
    page default meta/chat.chatEvery. A value it can't read means every run."""
    num = lambda v: isinstance(v, int) and not isinstance(v, bool) and v >= 0
    v = c.get("every") if num(c.get("every")) else meta.get("chatEvery")
    return v if num(v) else 0


def run_minutes(meta):
    """A scheduled run's time limit, in minutes: meta/chat.runMinutes (one of RUN_CHOICES; anything else: RUN_MINUTES),
    never more than the schedule's `every` less EVERY_SLACK, so a run ends before the next one fires (R18), and
    never less than RUN_MINUTES."""
    v = meta.get("runMinutes")
    v = v if v in RUN_CHOICES and not isinstance(v, bool) else RUN_MINUTES
    sc = meta.get("schedule") if isinstance(meta.get("schedule"), dict) else {}
    e = sc.get("every")
    if isinstance(e, (int, float)) and not isinstance(e, bool) and e > 0:
        v = min(v, e - EVERY_SLACK)
    return max(RUN_MINUTES, v)


RUNS_KEEP_DAYS = 14  # F52 (#189): refresh/runs keeps the runs of the last 14 days ...
RUNS_MAX = 1000  # ... and never more than this many (a run every 30 minutes all day makes 672 in 14 days)
RUNS_MISSED_MAX = 48  # the expected starts one run records as missed, at most


def _sched_hours(h):
    """meta/chat.schedule.hours as (from, to) in minutes since midnight, None for all day, False for a form it can't
    read: scheduling.md's {from, to} as "HH:MM", from included, to excluded, a to before from wrapping past midnight."""
    if h is None:
        return None
    if not isinstance(h, dict):
        return False
    got = []
    for v in (h.get("from"), h.get("to")):
        m = re.match(r"^(\d{1,2}):(\d{2})$", v.strip()) if isinstance(v, str) else None
        if not m or int(m.group(2)) > 59 or int(m.group(1)) > 24 or (int(m.group(1)) == 24 and int(m.group(2))):
            return False
        got.append(int(m.group(1)) * 60 + int(m.group(2)))
    f, t = got
    if f % 1440 == t % 1440:
        return None if 1440 in (f, t) else False
    return f % 1440, t % 1440


def missed_runs(meta, prev, cur):
    """F52: the scheduled starts no run made between PREV (the last recorded run's start) and CUR (this run's), as ISO
    times: [] unless meta/chat.schedule is a chain or recurring task with an `every` and hours it can read. Runs are
    expected `every` apart (a chain's `every` less 3: it arms as it starts), inside the hours (up to 5 minutes early
    counts as inside); outside them the next one is expected at the window's start, as Arm aims. A start is missed when
    no run began by half a step after it. Nothing over RUNS_KEEP_DAYS, at most RUNS_MISSED_MAX."""
    sc = meta.get("schedule") if isinstance(meta.get("schedule"), dict) else {}
    e = sc.get("every")
    if sc.get("mode") not in ("chain", "recurring") or not isinstance(e, int) or isinstance(e, bool) or e <= 0:
        return []
    if prev is None or cur <= prev or (cur - prev).days > RUNS_KEEP_DAYS:
        return []
    w = _sched_hours(sc.get("hours"))
    if w is False:
        return []
    import zoneinfo

    try:
        tz = zoneinfo.ZoneInfo(sc.get("tz") or meta.get("tz") or TZ)
    except (zoneinfo.ZoneInfoNotFoundError, ValueError, TypeError):
        tz = zoneinfo.ZoneInfo(TZ)
    step = datetime.timedelta(minutes=e - 3 if sc["mode"] == "chain" and e > 6 else e)

    def inside(t):
        if w is None:
            return True
        lt = t.astimezone(tz)
        m = lt.hour * 60 + lt.minute
        return (m - (w[0] - 5)) % 1440 < (w[1] - w[0]) % 1440 + 5

    def window_start(t):  # the next start of the hours after T (T is outside them)
        lt = t.astimezone(tz)
        for d in range(2):
            day = lt.date() + datetime.timedelta(days=d)
            s = datetime.datetime.combine(day, datetime.time(w[0] // 60, w[0] % 60), tzinfo=tz)
            if s > t:
                return s
        return t + step

    out, t = [], prev + step
    while t < cur - step / 2 and len(out) < RUNS_MISSED_MAX:
        if inside(t):
            out.append(t.astimezone(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"))
            t += step
        else:
            t = window_start(t).astimezone(datetime.timezone.utc)
    return out


def runs_doc(meta, runs, entry, t0):
    """F52: refresh/runs {runs, at} with ENTRY (this run) added: the earlier runs (RUNS, the document as read), this run
    replacing an entry with its own `run` (a write retried after a refusal), its `missed` worked out from the last
    scheduled run before it (any run when there's none), oldest first, only those that started in the last RUNS_KEEP_DAYS days, at most RUNS_MAX."""
    old = runs.get("runs") if isinstance(runs, dict) and isinstance(runs.get("runs"), list) else []
    old = [r for r in old if isinstance(r, dict) and _utc(r.get("run")) and r.get("run") != entry["run"]]
    # scheduled starts follow the last scheduled run, not one the user asked for in between (any run when none is)
    before = [r for r in old if _utc(r["run"]) < t0]
    prev = max((_utc(r["run"]) for r in before if r.get("sched")), default=None)
    prev = prev or max((_utc(r["run"]) for r in before), default=None)
    miss = missed_runs(meta, prev, t0)
    if miss:
        entry["missed"] = miss
    now = NOW or datetime.datetime.now(datetime.timezone.utc)
    cut = now - datetime.timedelta(days=RUNS_KEEP_DAYS)
    keep = sorted((r for r in old + [entry] if _utc(r["run"]) >= cut), key=lambda r: _utc(r["run"]))
    return {"runs": keep[-RUNS_MAX:], "at": _now_iso()}


def _utc(s):  # an ISO time (no zone: UTC), or None for anything else
    try:
        t = datetime.datetime.fromisoformat(str(s).replace("Z", "+00:00"))
    except ValueError:
        return None
    return t if t.tzinfo else t.replace(tzinfo=datetime.timezone.utc)


def run_plan_cmd(
    meta_file,
    skipped_file,
    done=(),
    started=None,
    stop=False,
    scheduled=False,
    failed=(),
    runs_file=None,
    added=None,
    stop_why=None,
    stop_chat=None,
    stop_msg=None,
):
    """`catchup.py run-plan META.json SKIPPED.json [--done=K,K] [--failed=K,K] [--started=ISO]
    [--stop --why=W --stop-chat=KEY --stop-msg=TEXT] [--scheduled] [--runs=RUNS.json --added=N]`:
    which chat a run over every chat refreshes next. The order: the first chat, then the chats the last run left
    (SKIPPED.json, refresh/skipped's `keys`, in the order they were left), then the other active chats by `order`, then
    pending chats by `order`; paused, hidden and deleted chats never. Called first with no --done (next = the first
    chat; runAt = now, the run's start), then after each chat with the chats done so far and --started=runAt.
    --scheduled (a scheduled run; one the user asked for runs every chat to the end): from run_minutes (the page's
    choice, 15 by default) on no new chat starts, and How often applies: a chat a run refreshed less than its interval (every_of) before this run's start,
    less EVERY_SLACK, waits (`later`; never the first chat, refreshed at every run; with nothing due, `status` is
    the done write with `due:0`); refresh/skipped's `last` says when a run last refreshed each chat (that run's
    start). --failed: chats in --done that failed, so not recorded in `last` (the next run tries them). --stop: a
    failure stops the run now. `status` is the refresh/status write for that point (step 1's lock, the lock renewed
    for the next chat, or the run's end); at the end, `skippedDoc` is the refresh/skipped write: the chats not reached
    and `why` ("time" or "stopped"), [] when every chat was, and `last`. Only a run's end writes refresh/skipped, so
    the lock's writes never lose it. The lock while a chat runs carries `run` (runAt), `i` (that chat's place) and `of`
    (the chats due), for the page's "chat 4 of 5". F52: with --runs (refresh/runs as read; a missing file is none)
    and --added (the run's new messages), the end also writes the refresh/runs document (runs_doc) to runs-doc.json
    next to RUNS.json and prints its path as `runsDoc` and this run's entry as `run`: {run, end, n (chats reached),
    of (chats due), added, why ("done", "limit" or "error"), sched, and when there are any: left, failed, later (how
    many waited for How often), missed, and with --stop: stop}. A missing SKIPPED.json is {} (a one-chat page has no
    refresh/skipped). B113: --stop takes --why (one of STOP_WHYS), --stop-chat (the chat it stopped at) and --stop-msg
    (the status message, no ids, at most STOP_MSG_MAX characters), recorded as the entry's stop {why, chat?, msg?}.
    B114: `photosUntil` (on every call with a `next` and at the run's end) is when the run stops waiting for photos (a
    page with one chat: PHOTO_ONE_CHAT minutes after the start; a scheduled run: its limit less PHOTO_MARGIN; a run the
    user asked for: PHOTO_ASKED minutes from now, now at its end), and `tabs` (at the run's end only) is TABS_END."""
    if stop_why is not None or stop_chat is not None or stop_msg is not None:
        assert stop, "run-plan: --why, --stop-chat and --stop-msg go with --stop only"
    assert stop_why is None or stop_why in STOP_WHYS, "run-plan: --why is one of " + "|".join(STOP_WHYS)
    meta = _load(meta_file)
    sk = _load(skipped_file) if os.path.exists(skipped_file) else {}
    keys = sk.get("keys") if isinstance(sk, dict) and isinstance(sk.get("keys"), list) else []
    cs = chats_of(meta)
    if stop_chat is not None:
        assert stop_chat in cs, "run-plan: --stop-chat=%r is no chat on this page (its keys: %s)" % (
            stop_chat,
            ", ".join(sorted(cs)),
        )
    if stop_msg is not None:
        stop_msg = stop_msg.strip()
        assert len(stop_msg) <= STOP_MSG_MAX, "run-plan: --stop-msg is over %d characters" % STOP_MSG_MAX
        assert not re.search(r"mid\.|https?://|\d{6,}", stop_msg), "run-plan: --stop-msg holds no ids or addresses"
    # a chat without a whole-number order comes after the others, as on the page
    num = lambda v: isinstance(v, int) and not isinstance(v, bool)
    by = lambda k: (not cs[k].get("home"), cs[k]["order"] if num(cs[k].get("order")) else float("inf"), k)
    base = sorted((k for k in cs if cs[k].get("state", "active") == "active"), key=by)
    base += sorted((k for k in cs if cs[k].get("state") == "pending" and not cs[k].get("home")), key=by)
    home = [k for k in base if cs[k].get("home")]
    last = [k for i, k in enumerate(keys) if k in base and k not in home and k not in keys[:i]]
    order = home + last + [k for k in base if k not in home and k not in last]
    done = [k for k in done if k]
    assert started or not done, "run-plan: pass --started=<runAt from the run's first run-plan> with --done"
    now = NOW or datetime.datetime.now(datetime.timezone.utc)
    t0 = datetime.datetime.fromisoformat(started.replace("Z", "+00:00")) if started else now
    if t0.tzinfo is None:  # a time without a zone is UTC, as runAt is printed
        t0 = t0.replace(tzinfo=datetime.timezone.utc)
    minutes = (now - t0).total_seconds() / 60
    rec = sk.get("last") if isinstance(sk, dict) and isinstance(sk.get("last"), dict) else {}

    def due(k):  # How often: only a scheduled run waits; a pending chat's first refresh and the first chat never do
        e, t = every_of(meta, cs[k]), _utc(rec.get(k))
        if not scheduled or not e or t is None or cs[k].get("state") == "pending" or cs[k].get("home"):
            return True
        return (t0 - t).total_seconds() / 60 >= e - EVERY_SLACK

    later = [k for k in order if k not in done and not due(k)]
    limit = run_minutes(meta)
    order = [k for k in order if k not in later]
    left = [k for k in order if k not in done]
    nxt = left[0] if left and not stop and (not done or not scheduled or minutes < limit) else None
    run_at = t0.astimezone(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    out = {
        "order": order,
        "next": nxt,
        "chatArg": "" if not nxt or cs[nxt].get("home") else "--chat=" + nxt,
        "pending": bool(nxt) and cs[nxt].get("state") == "pending",
        "runAt": run_at,
        "minutes": round(minutes, 1),
        "limit": limit,
        "skipped": [] if nxt else left,
        "later": later,
        "status": None,
        "skippedDoc": None,
    }
    if nxt or done or stop:  # B114: when this run stops waiting for photos
        if len(base) == 1:
            until = t0 + datetime.timedelta(minutes=PHOTO_ONE_CHAT)
        elif scheduled:
            until = t0 + datetime.timedelta(minutes=limit - PHOTO_MARGIN)
        else:
            until = now + datetime.timedelta(minutes=PHOTO_ASKED if nxt else 0)
        out["photosUntil"] = until.astimezone(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    if nxt:
        out["status"] = {"state": "running", "startedAt": _now_iso(), "step": "scan", "by": "refresh " + nxt}
        out["status"].update({"run": run_at, "i": len(done) + 1, "of": len(order)})
    elif done or stop:
        out["status"] = {"state": "error" if stop else "done", "finishedAt": _now_iso()}
        out["tabs"] = TABS_END
        out["skippedDoc"] = {"keys": left, "at": _now_iso(), "run": run_at}
        keep = {k: v for k, v in rec.items() if k in cs and cs[k].get("state") != "deleted"}
        out["skippedDoc"]["last"] = dict(keep, **{k: run_at for k in done if k in cs and k not in failed})
        if left:  # why they weren't reached, for the page's note: the time limit, or a failure that stopped the run
            out["skippedDoc"]["why"] = "stopped" if stop else "time"
        if runs_file:
            entry = {"run": run_at, "end": _now_iso(), "n": len(done), "of": len(order)}
            if isinstance(added, int) and not isinstance(added, bool) and added >= 0:
                entry["added"] = added
            entry.update({"why": "error" if stop else "limit" if left else "done", "sched": bool(scheduled)})
            got = [("left", left), ("failed", [k for k in done if k in failed]), ("later", len(later))]
            entry.update({k: v for k, v in got if v})
            if stop and stop_why:  # B113: why the run stopped, where, and the status message
                entry["stop"] = {"why": stop_why}
                entry["stop"].update({k: v for k, v in (("chat", stop_chat), ("msg", stop_msg)) if v})
            rd = _load(runs_file) if os.path.exists(runs_file) else {}
            path = os.path.join(os.path.dirname(os.path.abspath(runs_file)), "runs-doc.json")
            _dump(runs_doc(meta, rd, entry, t0), path)
            out["runsDoc"] = path
            out["run"] = entry
    elif later:  # a scheduled run with no chat due still records that it ran
        out["status"] = {"state": "done", "finishedAt": _now_iso(), "added": 0, "due": 0}
    print(json.dumps(out, indent=1))


ALLSUM_POINTS = 10  # the summary across chats: at most this many points
ALLSUM_WORDS = 45  # words in one point
ALLSUM_HEAD = 30  # characters in a point's heading
_CITE_GROUP = re.compile(r"\[([^\[\]]*#\s*p?\d+[^\[\]]*)\]")
# a chat's message [key#n], or a group's post or comment [key#pN] / [key#pN/cM] (#117)
_CITE_PART = re.compile(r"^\s*([A-Za-z0-9_.~:@+-]*)\s*#\s*(?:(p)(\d+)(?:/c\d+)?|()(\d+))\s*$")


def allchats_cmd(meta_file, draft_file, done=(), new=(), failed=(), later=(), started=None):
    """`catchup.py allchats META.json DRAFT.json --done=K,K [--new=K,K] [--failed=K,K] [--later=K,K] [--started=ISO]`:
    the summary across chats (allchats/summary) at the end of a run over every chat that brought new messages. --done:
    the chats the run refreshed or tried (run-plan's --done), --new: those of them with new messages, --failed: those
    that failed, --later: chats not due yet (run-plan's `later`). DRAFT.json {"points": [{"h": short heading, "t": the
    point, citing [key#n]}]}: 1 to ALLSUM_POINTS points, each at most ALLSUM_WORDS words with at least one citation, every
    citation [key#n] (or [key#n, key#m]) with the key of a chat on the page, or [key#pN] / [key#pN/cM] for a group's post
    or comment, never a bare [#n] (numbers restart in each chat). Groups count like chats in --done and the states
    (#117: run-plan orders and refreshes them with the chats). Prints {"doc": the document to set, "write": "allchats/summary"}; each chat's state in that run: "new",
    "nothing" (refreshed, nothing new), "failed", "later" (not due), "paused", or "skipped" (not reached: the time limit,
    or a failure that stopped the run). With no chat in --new: {"doc": null} (the summary stays as it is). F47: a chat
    or group whose entry has inSummary false (its "In the summary across chats" switch) is left out: not cited, not in
    `chats`, and its new messages alone don't make a summary."""
    meta = _load(meta_file)
    draft = _load(draft_file)
    cs = chats_of(meta)
    done, new, failed, later = (list(dict.fromkeys(k for k in x if k)) for x in (done, new, failed, later))
    for k in done + new + failed + later:
        assert k in cs, "allchats: no chat %r on this page (its keys: %s)" % (k, ", ".join(sorted(cs)))
    assert set(new) <= set(done) and set(failed) <= set(done), "allchats: --new and --failed must be chats in --done"
    assert not set(new) & set(failed), "allchats: a chat can't be both --new and --failed"
    out_of = {k for k, c in cs.items() if c.get("inSummary") is False}
    if not [k for k in new if k not in out_of]:
        why = "no chat in the summary brought new messages" if new else "no chat brought new messages"
        print(json.dumps({"doc": None, "why": why + ": leave allchats/summary as it is"}))
        return
    pts = draft.get("points") if isinstance(draft, dict) else None
    assert isinstance(pts, list) and 1 <= len(pts) <= ALLSUM_POINTS, (
        "allchats: DRAFT needs 1 to %d points" % ALLSUM_POINTS
    )
    out = []
    for n, x in enumerate(pts, 1):
        assert isinstance(x, dict) and isinstance(x.get("t"), str) and x["t"].strip(), "allchats: point %d has no t" % n
        t = " ".join(x["t"].split())
        assert len(t.split()) <= ALLSUM_WORDS, "allchats: point %d is over %d words" % (n, ALLSUM_WORDS)
        groups = _CITE_GROUP.findall(t)
        assert groups, "allchats: point %d cites no message ([key#n])" % n
        for g in groups:
            for part in g.split(","):
                m = _CITE_PART.match(part)
                assert m, "allchats: point %d: %r isn't a citation like [cam#412]" % (n, "[" + g + "]")
                num = m.group(3) or m.group(5)
                assert m.group(1), "allchats: point %d: a bare #%s; write [key#%s]" % (n, num, num)
                assert m.group(1) in cs, "allchats: point %d cites %s, not a chat on this page" % (n, m.group(1))
                assert m.group(1) not in out_of, (
                    "allchats: point %d cites %s, which its switch leaves out of the summary across chats: drop it"
                    % (n, m.group(1))
                )
                assert bool(m.group(2)) == is_group(cs[m.group(1)]), (
                    "allchats: point %d: %r: a group's post is [key#pN] or [key#pN/cM], a chat's message [key#n]"
                    % (n, "[" + g + "]")
                )
        p = {"t": t}
        h = x.get("h")
        if h is not None:
            assert isinstance(h, str) and 0 < len(h.strip()) <= ALLSUM_HEAD, (
                "allchats: point %d's h must be 1 to %d characters" % (n, ALLSUM_HEAD)
            )
            p["h"] = h.strip()
        out.append(p)

    def state(k):
        if k in failed:
            return "failed"
        if k in new:
            return "new"
        if k in done:
            return "nothing"
        if k in later:
            return "later"
        return "paused" if cs[k].get("state") == "paused" else "skipped"

    keys = [k for k in cs if (cs[k].get("state", "active") in ("active", "paused") or k in done) and k not in out_of]
    doc = {"at": _now_iso(), "points": out, "chats": {k: state(k) for k in keys}}
    if started:
        doc["run"] = started
    print(json.dumps({"doc": doc, "write": "allchats/summary"}, indent=1))


FIXED_IDS = ("daySummaries", "reports", "captions")  # collections whose documents keep their ids (a day, a block)
NEWEST_FIRST = ("convs", "open", "answered", "mentions")  # summary lists kept newest first; deals are oldest first
SUMMARY_LISTS = NEWEST_FIRST + ("deals",)


def _size(o):  # bytes as the database counts a document: compact JSON
    return len(json.dumps(o, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))


def _hash(doc):  # SHA-256 of a document's canonical JSON (hex): block ids, the backfill's record of what it saw
    return hashlib.sha256(
        json.dumps(doc, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()


def _bid(start, doc):  # a block's id carries a hash of its content, so a changed block is a new document
    return "b%06d-%s" % (start, _hash(doc)[:8])


def _nums(x):  # the message numbers in a value ([1, [2], 3] -> [1, 2, 3])
    if isinstance(x, list):
        return [n for v in x for n in _nums(v)]
    return [x] if isinstance(x, int) and not isinstance(x, bool) else []


def _docs(d):  # an out_dir collection folder -> {doc id: document}
    return {os.path.basename(f)[:-5]: _load(f) for f in glob.glob(d + "/*.json")}


def _blocks(cur, docs, name):
    missing = [b for b in cur.get("blocks") or [] if b not in docs]
    assert not missing, (
        "%s/current names %s, which %s not in the folder. Fetch the whole %s collection (list, limit 1000). If it's "
        "still missing after that, it was deleted: write nothing, and tell the user (references/writing-the-build.md "
        "› A missing block)" % (name, ", ".join(missing), "is" if len(missing) == 1 else "are", name)
    )
    return sorted((docs[b] for b in cur.get("blocks") or []), key=lambda d: d["start"])


def _known_layout(cur, name):
    """1 (no `layout`: the single document before v1.17) or 2 (block documents). A layout this catchup.py doesn't know
    was written by a newer copy of the skill: stop, rather than read (and later rewrite) it as the old layout."""
    v = (cur or {}).get("layout")
    assert v in (None, 2), (
        "%s/current has layout %r, which this catchup.py doesn't know: a newer copy of the skill wrote it. Write "
        "nothing, and tell the user to update the plugin (references/troubleshooting.md)" % (name, v)
    )
    return 2 if v == 2 else 1


def _named(docs):  # the block ids a collection's `current` names ([] in the old single-document layout)
    cur = docs.get("current") or {}
    return list(cur.get("blocks") or []) if cur.get("layout") == 2 else []


def _listing(run, c):
    """Step 5's read of a collection in RUN, which must be the whole collection: every block `current` names."""
    docs = _docs(_in(run, c))
    assert "current" in docs, "RUN has no %s/current.json: list the whole %s collection into RUN (list, limit 1000)" % (
        c,
        c,
    )
    _known_layout(docs["current"], c)
    missing = [b for b in _named(docs) if b not in docs]
    assert not missing, (
        "RUN/%s/current names %s, which %s not in RUN: list the whole %s collection into RUN (list, limit 1000), not "
        "only its current document" % (c, ", ".join(missing), "is" if len(missing) == 1 else "are", c)
    )
    return docs


def _strays(docs):  # block documents no `current` names: an interrupted write, or a `current` another writer replaced
    named = set(_named(docs))
    return sorted(x for x in docs if BLOCK_ID.match(x) and x not in named)


def merge_threading(docs):
    """The threading collection ({doc id: document}) -> the single document of the old layout. The page does the same."""
    cur = docs.get("current")
    if cur is None or _known_layout(cur, "threading") != 2:
        return cur
    t = {k: v for k, v in cur.items() if k not in LAYOUT_KEYS}
    convs, by, links = [], {}, {}
    for b in _blocks(cur, docs, "threading"):
        for c in b.get("convs", []):
            by[c["id"]] = dict(c, members=[])
            convs.append(by[c["id"]])
        for cid, mem in b.get("members", {}).items():
            if cid not in by:  # never written that way, but keep the messages
                by[cid] = {"id": cid, "title": cid, "members": []}
                convs.append(by[cid])
            by[cid]["members"] += mem
        links.update(b.get("links", {}))
    for c in cur.get("convs", []):  # conversations with no messages yet
        if c["id"] not in by:
            convs.append(dict(c, members=list(c.get("members", []))))
    t["convs"], t["links"] = convs, links
    return t


def merge_summary(docs):
    """The summary collection -> the single document of the old layout. The page does the same."""
    cur = docs.get("current")
    if cur is None or _known_layout(cur, "summary") != 2:
        return cur
    s = {k: v for k, v in cur.items() if k not in LAYOUT_KEYS}
    bs = _blocks(cur, docs, "summary")
    for k in NEWEST_FIRST:
        s[k] = list(cur.get(k, [])) + [x for b in reversed(bs) for x in b.get(k, [])]
    s["deals"] = [x for b in bs for x in b.get("deals", [])] + list(cur.get("deals", []))
    syn = {}  # a conversation's older bullets, by block, oldest first
    for b in bs:
        for cid, items in b.get("syn", {}).items():
            syn.setdefault(cid, []).extend(items)
    have = {c["id"] for c in s["convs"]}
    s["convs"] = [dict(c, synopsis=syn[c["id"]] + c["synopsis"]) if c["id"] in syn else c for c in s["convs"]]
    s["convs"] += [  # never written that way, but keep the bullets
        {"id": cid, "tag": "", "synopsis": items, "outcome": "", "key": []}
        for cid, items in syn.items()
        if cid not in have
    ]
    return s


def _canon_threading(t):  # the order a merge gives back: by the block of the first message, then empty conversations
    for c in t["convs"]:
        c["members"] = sorted(c["members"])
    t["convs"].sort(key=lambda c: (0, c["members"][0] // BLOCK) if c["members"] else (1, 0))
    return t


def split_threading(t):
    """Links and members go to the block of their message; a conversation's title to the block of its first message."""
    cur = {k: v for k, v in t.items() if k not in ("convs", "links") + LAYOUT_KEYS}
    bl = {}
    blk = lambda i: bl.setdefault(i // BLOCK * BLOCK, {"start": i // BLOCK * BLOCK})
    cur["convs"] = []
    for c in _canon_threading(t)["convs"]:
        meta = {k: v for k, v in c.items() if k != "members"}
        if not c["members"]:
            cur["convs"].append(dict(meta, members=[]))
            continue
        blk(c["members"][0]).setdefault("convs", []).append(meta)
        for i in c["members"]:
            blk(i).setdefault("members", {}).setdefault(c["id"], []).append(i)
    for k, v in sorted(t["links"].items(), key=lambda kv: int(kv[0])):
        blk(int(k)).setdefault("links", {})[k] = v
    return cur, bl


def _runmax(ks, newest_first):  # running maximum from the oldest end: the keys never rise toward that end
    out, m = [], -1
    for k in ks[::-1] if newest_first else ks:
        m = max(m, k)
        out.append(max(m, 0))
    return out[::-1] if newest_first else out


def split_summary(s, t, active_from):
    """Items whose message numbers reach activeFrom stay in current; older ones go to the block of those numbers. A
    conversation lives in current while active, else in the block of its last message, and its bullets from earlier
    blocks sit in those blocks (`syn`), so no document grows with one conversation. Keys are a running maximum from each
    list's oldest end, so each document holds one unbroken run of each list and merging gives back the exact order."""
    last = {c["id"]: max(c["members"]) for c in t["convs"] if c["members"]}
    key = {
        "convs": lambda c: last.get(c["id"], 0),
        "open": lambda o: max(_nums([o.get("ask")]) or [-1]),
        "answered": lambda a: max(_nums([a.get("ask")] + list(a.get("refs") or [])) or [-1]),
        "mentions": lambda x: max(_nums(x.get("refs") or []) or [-1]),
        "deals": lambda d: min(_nums(d.get("refs") or []) or [-1]),  # the first message: dealEdit only adds later ones
    }
    cur = {k: v for k, v in s.items() if k not in SUMMARY_LISTS + LAYOUT_KEYS}
    bl = {}
    blk = lambda k: bl.setdefault(k // BLOCK * BLOCK, {"start": k // BLOCK * BLOCK})
    for name in SUMMARY_LISTS:
        items = list(s.get(name) or [])
        cur[name] = []
        for x, k in zip(items, _runmax([key[name](x) for x in items], name != "deals")):
            home = None if k >= active_from else k // BLOCK * BLOCK
            if name == "convs" and isinstance(x.get("synopsis"), list):
                keep = []
                bks = [max(_nums(b.get("refs") if isinstance(b, dict) else []) or [-1]) for b in x["synopsis"]]
                for b, bk in zip(x["synopsis"], _runmax(bks, False)):
                    if (bk >= active_from) if home is None else (bk // BLOCK * BLOCK == home):
                        keep.append(b)
                    else:
                        blk(bk).setdefault("syn", {}).setdefault(x["id"], []).append(b)
                x = dict(x, synopsis=keep)
            (cur[name] if home is None else blk(k).setdefault(name, [])).append(x)
    return cur, bl


def layout_docs(t, s=None, active_from=0):
    """The whole state as block-layout documents: {"threading/current": ..., "threading/<id>": ..., "summary/...": ...}.
    summary/current keeps what's newer than activeFrom: the start of the block before the newest, moved up a block at a
    time while current is over SOFT. activeFrom never moves back, so conversations don't hop between documents."""
    docs = {}
    cur, bl = split_threading(t)
    cur.update(layout=2, block=BLOCK, blocks=[])
    for st in sorted(bl):
        cur["blocks"].append(_bid(st, bl[st]))
        docs["threading/" + cur["blocks"][-1]] = bl[st]
    docs["threading/current"] = cur
    if s is not None:
        to = s.get("toI") if isinstance(s.get("toI"), int) else -1
        top = max(to, 0) // BLOCK * BLOCK
        T = min(max(active_from or 0, (to // BLOCK - 1) * BLOCK, 0), top)
        cur, bl = split_summary(s, t, T)
        while _size(cur) > SOFT and T < top:
            T = min((T // BLOCK + 1) * BLOCK, top)
            cur, bl = split_summary(s, t, T)
        cur.update(layout=2, block=BLOCK, blocks=[], activeFrom=T)
        for st in sorted(bl):
            cur["blocks"].append(_bid(st, bl[st]))
            docs["summary/" + cur["blocks"][-1]] = bl[st]
        docs["summary/current"] = cur
    return docs


def _too_big(big, docs):
    p, z = big[0]
    if p.startswith("daySummaries/"):
        return (
            "%s would be %d bytes, over the %d-byte limit (the database refuses documents over 262,144). Nothing was "
            "written and WORK is unchanged. Shorten its long points, or drop the least useful ones, then build again."
            % (p, z, DOC_LIMIT)
        )
    hint = "Report it (github.com/roopesh/messenger-catchup/issues)."
    if p.startswith("summary/"):
        cs = sorted(((_size(c), c["id"]) for c in docs[p].get("convs", [])), reverse=True)[:3]
        if cs:
            hint = (
                (
                    "Its largest conversations: %s. If one conversation holds most of it, start a new conversation for its "
                    "new messages (newconvs) instead of joining it, then `catchup.py restore WORK` and build again. Otherwise "
                    % ", ".join("%s (%d bytes)" % (i, n) for n, i in cs)
                )
                + hint[0].lower()
                + hint[1:]
            )
    return (
        "%s would be %d bytes, over the %d-byte limit (the database refuses documents over 262,144). Nothing was written "
        "and WORK is unchanged. Never drop or shorten conversations, bullets or summaries to make it fit. %s"
        % (p, z, DOC_LIMIT, hint)
    )


def _plan(docs, listing):
    """Check every document's size, then decide what to write: blocks that RUN's listing doesn't hold yet (unpinned
    creates) and the `current` documents (pinned) last, in batches the tool accepts; and the blocks the replaced
    `current` named that the new one doesn't (deleted once the batches have succeeded). Blocks no `current` named are
    never deleted: they may be all that's left of a build another writer's `current` replaced."""
    big = sorted(((p, _size(d)) for p, d in docs.items() if _size(d) > DOC_LIMIT), key=lambda x: -x[1])
    if big:
        raise AssertionError(_too_big(big, docs))
    coll = lambda p: p.split("/")[0]
    did = lambda p: p.split("/")[1]
    # daySummaries/d<day>, reports/d<day> and captions/b<start> keep their ids: always written, first (pinned when the
    # listing holds them)
    creates = [p for p in sorted(docs) if coll(p) in FIXED_IDS]
    creates += [
        p for p in sorted(docs) if coll(p) not in FIXED_IDS and did(p) != "current" and did(p) not in listing[coll(p)]
    ]
    currents = [p for p in ("threading/current", "summary/current") if p in docs]
    batches, b, n = [], [], 0
    for p in creates:
        z = _size(docs[p])
        if b and (len(b) >= BATCH_DOCS or n + z > BATCH_BYTES):
            batches.append(b)
            b, n = [], 0
        b.append(p)
        n += z
    if b and (len(b) + len(currents) > BATCH_DOCS or n + sum(_size(docs[p]) for p in currents) > BATCH_BYTES):
        batches.append(b)
        b = []
    batches.append(b + currents)
    gone = []
    for c in sorted({coll(p) for p in currents}):
        keep = set(docs[c + "/current"]["blocks"])
        gone += [c + "/" + x for x in _named(listing[c]) if x not in keep and BLOCK_ID.match(x) and x in listing[c]]
    return batches, [gone[k : k + 50] for k in range(0, len(gone), 50)]


def _pins(
    docs, listing
):  # written over an existing one: `current`, and day summaries, report days or caption blocks there
    return {
        p
        for p in docs
        if p.endswith("/current")
        or p.split("/")[0] in FIXED_IDS
        and p.split("/")[1] in listing.get(p.split("/")[0], {})
    }


def _write_out(out, docs, batches, cleanup, merged, pins=None):
    """OUT/<collection>/<id>.json for each document to write, OUT/manifest.json, and OUT/merged/ (for checking only).
    Clears what an earlier build or an older catchup.py left there, its single threading.json and summary.json too.
    pins: the documents written with if_version (default: the `current` documents)."""
    pins = pins if pins is not None else {p for p in docs if p.endswith("/current")}
    for x in ("threading", "summary", "merged") + FIXED_IDS:
        shutil.rmtree(os.path.join(out, x), ignore_errors=True)
    for x in ("threading.json", "summary.json", "manifest.json"):
        if os.path.exists(os.path.join(out, x)):
            os.remove(os.path.join(out, x))
    entry = lambda p: dict(
        {"op": "set", "collection": coll(p.split("/")[0]), "doc_id": p.split("/")[1]},
        file_path=os.path.abspath(os.path.join(out, p + ".json")),
        **({"pin": True} if p in pins else {}),
    )
    for bt in batches:
        for p in bt:
            _dump(docs[p], os.path.join(out, p + ".json"))
    for k, v in merged.items():
        _dump(v, os.path.join(out, "merged", k + ".json"))
    man = {
        "batches": [[entry(p) for p in bt] for bt in batches],
        "cleanup": [
            [{"op": "delete", "collection": coll(p.split("/")[0]), "doc_id": p.split("/")[1], "pin": True} for p in g]
            for g in cleanup
        ],
        "sizes": {p: _size(docs[p]) for bt in batches for p in bt},
    }
    _dump(man, os.path.join(out, "manifest.json"))
    big = max(man["sizes"].items(), key=lambda kv: kv[1])
    return "%s/manifest.json: %d batch%s, %d document%s (largest %s, %d bytes)%s" % (
        out,
        len(batches),
        "" if len(batches) == 1 else "es",
        sum(map(len, batches)),
        "" if sum(map(len, batches)) == 1 else "s",
        big[0],
        big[1],
        "; then delete %d unused block%s" % (sum(map(len, cleanup)), "" if sum(map(len, cleanup)) == 1 else "s")
        if cleanup
        else "",
    )


def _layout(work):
    p = work + "/base/layout.json"
    lay = _load(p) if os.path.exists(p) else {}
    assert "seen" in lay, "WORK was made by an older catchup.py (no base/layout.json record): bootstrap it again"
    return lay


SEEN = {"threading": ("to", "builtAt", "rev"), "summary": ("toI", "generatedAt", "rev")}


def _stamp(t, s, srev=None):
    """A revision token shared by both `current` documents of one write (seconds, then a random part), so bootstrap
    can tell a write that only partly landed and _fresh any other writer. A relink with no move, bullets or dealEdit
    writes only threading: its `summaryRev` names the summary it goes with."""
    rev = "%x-%s" % (int(time.time()), os.urandom(3).hex())
    t["rev"] = rev
    t.pop("summaryRev", None)
    if s is not None:
        s["rev"] = rev
    elif srev:
        t["summaryRev"] = srev


def _fresh(listing, lay):  # the database's `current` must still be the one WORK was bootstrapped or built from
    for c, docs in listing.items():
        db, mine = docs["current"], lay["seen"][c]
        assert all(db.get(f) == mine.get(f) for f in SEEN[c]), (
            "%s/current changed since WORK was bootstrapped (%s): another session built. Bootstrap WORK again from a "
            "fresh fetch, then build"
            % (c, ", ".join("%s %s, WORK has %s" % (f, db.get(f), mine.get(f)) for f in SEEN[c]))
        )


def _record(lay, docs):  # what the database holds once this write lands: what its `current` documents name
    if "summary/current" in docs:
        lay.pop("repair", None)
    for c in ("threading", "summary"):
        cur = docs.get(c + "/current")
        if cur is not None:
            lay[c] = list(cur["blocks"])
            lay.setdefault("layout", {})[c] = 2
            lay["seen"][c] = {f: cur.get(f) for f in SEEN[c]}
            if c == "summary":
                lay["activeFrom"] = cur["activeFrom"]
    return lay


def _roundtrip(docs, t, s):  # never write a layout that doesn't merge back into exactly this state
    for c, want, fn in (("threading", t, merge_threading), ("summary", s, merge_summary)):
        if want is not None:
            got = fn({p.split("/")[1]: d for p, d in docs.items() if p.startswith(c + "/")})
            assert got == want, "internal error: the %s documents don't merge back into the built state" % c


def _note(t):  # the Messages tab's line on where reply links came from
    cn = collections.Counter(v[1] for v in t["links"].values())
    note = (
        "%d reply links read straight from Messenger; %d matched by their quoted text and %d (replies to photos) by best match"
        % (cn["r"], cn["rq"], cn["rg"])
    )
    old = t.get("note") or ""
    t["note"] = re.sub(NOTE_RE, note, old) if re.match(NOTE_RE, old) else note + (". " + old if old else "")


# Short reactions and claims in buy/sell chats (F19): the build flags them (REACT?, CLOSE?), Claude decides.

TRADE_TOPIC = re.compile(
    r"\b(buy\w*|sell\w*|sale|sales|trad(e|es|ing)|swap\w*|wts|wtb|wtt|bst|b/s/t|marketplace|classifieds?|paffles?|raffles?)\b",
    re.I,
)
NUMS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5}
CLAIM_RE = re.compile(
    r"^(?:(?:i'?m |i am )?in(?:(?: for)? x?(\d{1,2})| for (one|two|three|four|five))?"
    r"|dibs|mine|i'?ll take it|i will take it|sold|pm'?d|pm sent|dm'?d|dm'?ed|dm sent|(?:i'?m |i am )?interested)"
    r"(?: please| pls| plz)?$"
)
CLOSE_RE = re.compile(r"^(?:sold|spf|pending|sale pending)\b(?! out).{0,25}$")
WANT_RE = re.compile(r"\b(wtb|iso|looking for|anyone (selling|have|got))\b", re.I)
OFFER_RE = re.compile(
    r"^\s*fs\b|\b(wts|wtt|fs/ft|fsot|ft/fs|for sale|for trade|selling|up for grabs|free to a good home|price drop|"
    r"paffle|raffle|group buy|obo|anyone interested|first come|"
    r"(let me know|lmk|dm me|pm me) if (you'?re |you are |anyone'?s |anyone is |anybody'?s |anybody is )?interested|"
    r"if (you'?re |you are |anyone'?s |anyone is )?interested)\b",
    re.I,
)
PRICE_RE = re.compile(r"\$\s?\d|\b\d+(\.\d\d)?\s?(shipped|obo|usd|bucks|firm|ppd)\b|\b(asking|price)[:\s]+\$?\d", re.I)
PAID_RE = re.compile(r"\b(i paid|paid|spent|cost me|(got|bought) (it|mine|one|them) for)\b", re.I)
RAFFLE_RE = re.compile(r"\b(paffles?|raffles?)\b", re.I)
REACT_DAYS = 3
REACT_MAX = 3


def trade_topic(*names):
    """meta/chat.topic or threadName suggests buying, selling or trading: only then are short claims flagged."""
    return any(TRADE_TOPIC.search(x or "") for x in names)


def _claim_text(b):  # trimmed, any case, emoji and punctuation dropped ("I’m in!! 🙋" -> "i'm in"); '#' kept
    s = re.sub("[\U0001f000-\U0001faff☀-➿️‍]", " ", b or "").replace("’", "'").lower()
    s = re.sub(r"[^\w#' ]+", " ", s)
    return re.sub(r"\s+", " ", s).strip(" '")


def claim_word(b):
    """A short claim or reaction ("In", "I'm in", "in for 2", "In x2", "Dibs", "Mine", "I'll take it", "Sold", "PM'd",
    "DM sent", "I'm interested", optionally "please") -> its count (1 unless one is given), else None. Raffle spot
    claims ("#7", "in for 2 spots") and anything longer are not claims."""
    x = CLAIM_RE.match(_claim_text(b))
    if not x:
        return None
    k = x.group(1) or x.group(2)
    return 1 if k is None else NUMS.get(k) or int(k) or None


def close_word(b):
    """A seller closing their own offer: "Sold", "SPF", "pending", with a short tail ("Sold to Ben", "SPF Ben",
    "Sold, thanks all", "pending pickup", "sold ppu") -> "sold" | "pending". "Sold out…" is not one."""
    s = _claim_text(b)
    if not CLOSE_RE.match(s):
        return None
    return "pending" if re.match(r"^(spf|pending|sale pending)\b|^sold (pending|ppu)\b", s) else "sold"


def looks_like_offer(m):
    """A post that offers something: offer words (WTS, for sale, raffle, "let me know if you're interested…"), or a
    price ("$80", "80 shipped", "asking 80"). A request (WTB, "anyone selling…?") or what someone paid is not one."""
    b = m.get("b") or ""
    if WANT_RE.search(b):
        return False
    return bool(OFFER_RE.search(b) or PRICE_RE.search(b) and not PAID_RE.search(b))


def _same_person(a, b):  # by full name when both messages carry one, so two people shown as "Ben" are told apart
    return a.get("fn") == b.get("fn") if a.get("fn") and b.get("fn") else a["f"] == b["f"]


def react_candidates(m, pool, open_refs, own=False):
    """The posts a short claim may react to: messages within REACT_DAYS before it (by timestamp) that are a photo post,
    belong to an open deal, or look like an offer, by someone else (own=True: by its author). Photos and open deals
    rank before text-only offers, newest first within each; at most REACT_MAX. Claims and closes are never posts."""
    found = []
    for k in range(m["i"] - 1, max(m["i"] - 5000, -1), -1):
        P = pool.get(k)
        if P is None:
            continue
        if _min(m) - _min(P) > REACT_DAYS * 1440:
            break
        if _same_person(P, m) != own or claim_word(P.get("b")) or close_word(P.get("b")):
            continue
        if P.get("p") or k in open_refs:
            found.append((0, -k))
        elif looks_like_offer(P):
            found.append((1, -k))
    return [-k for _, k in sorted(found)[:REACT_MAX]]


def _flag_reactions(ids, pool, deals, links):
    """REACT? i (who: "text") -> candidates: a short claim in a buy/sell chat, with the posts it may react to; a
    raffle post is marked "(raffle)" (a reaction to it is a spot claim). CLOSE? i: the seller's own "Sold"/"SPF"/
    "pending" after their own post. Lines only; nothing is linked."""
    open_refs = {r for d in deals if not d.get("status") for r in _nums(d.get("refs") or [])}
    raffles = {r for d in deals if d.get("kind") == "raffle" for r in _nums(d.get("refs") or [])}
    name = lambda k: "%d (raffle)" % k if k in raffles or RAFFLE_RE.search(pool[k].get("b") or "") else str(k)
    for i in ids:
        m = pool[i]
        n, how = claim_word(m.get("b")), close_word(m.get("b"))
        if n is None and how is None:
            continue
        said = '%s: "%s"' % (m["f"][:12], (m.get("b") or "").strip()[:30])
        mine = react_candidates(m, pool, open_refs, own=True) if how else []
        L = links.get(str(i))
        via = " (Messenger reply to %d)" % L[0] if L and L[1] in ("r", "rq", "rg") else ""
        own = ", ".join(map(name, mine))
        if n is not None:  # "Sold" is both: a claim from a buyer, a close from the seller
            c = react_candidates(m, pool, open_refs)
            print(
                "REACT? %d (%s) -> %s%s%s"
                % (
                    i,
                    said,
                    ", ".join(map(name, c)) or "none within 3 days",
                    via,
                    " | own posts %s: the seller closing?" % own if own else "",
                )
            )
        elif mine:
            print("CLOSE? %d (%s) -> own %s%s" % (i, said, own, via))


DEAL_STATUS = ("sold", "pending")


def _msg_no(i, pool):  # a stored message number (not a bool)
    return isinstance(i, int) and not isinstance(i, bool) and i in pool


def _check_deal(d, pool):
    """A deal's optional claims [{i, who, n}] (ordered by i; n defaults to 1) and status ("sold" | "pending", with
    statusAt, the message that closed it)."""
    cl = d.get("claims")
    if cl is not None:
        assert isinstance(cl, list), ("deal claims must be a list of {i, who, n}", d.get("conv"))
        for c in cl:
            assert isinstance(c, dict) and set(c) <= {"i", "who", "n"}, ("a claim is {i, who, n}", d.get("conv"), c)
            i = c.get("i")
            assert _msg_no(i, pool), ("claim i must be a stored message", d.get("conv"), c)
            assert c.get("who") == pool[i]["f"], (
                "claim who must be the name stored on message #%d (%r)" % (i, pool[i]["f"]),
                d.get("conv"),
                c,
            )
            n = c.setdefault("n", 1)
            assert isinstance(n, int) and not isinstance(n, bool) and n > 0, (
                "claim n must be a positive whole number",
                d.get("conv"),
                c,
            )
        ii = [c["i"] for c in cl]
        assert len(set(ii)) == len(ii), (
            "a message claims a deal only once (to change one, removeClaims it and add it again)",
            d.get("conv"),
            ii,
        )
        cl.sort(key=lambda c: c["i"])
    if "status" in d or "statusAt" in d:
        assert d.get("status") in DEAL_STATUS, ("deal status is sold or pending", d.get("conv"), d.get("status"))
        assert _msg_no(d.get("statusAt"), pool), (
            "deal statusAt must be the stored message that closed it",
            d.get("conv"),
            d.get("statusAt"),
        )


def _deal_list(ds):  # a conversation's deals with the index dealEdit takes
    return "; ".join('%d "%s" (refs %s)' % (k, d.get("text", "")[:30], d.get("refs")) for k, d in enumerate(ds))


def _deal_edit(d, e, pool, cid):
    """One dealEdit's claims and status (text and addRefs are applied by build)."""
    for f in ("addClaims", "removeClaims"):
        assert isinstance(e.get(f, []), list), ("dealEdit %s must be a list" % f, cid, e.get(f))
    have = [c.get("i") for c in d.get("claims") or [] if isinstance(c, dict)]
    for i in e.get("removeClaims", []):
        assert i in have, ("dealEdit removeClaims: #%s isn't among the deal's claims %s" % (i, have), cid)
    if "removeClaims" in e:
        d["claims"] = [c for c in d.get("claims") or [] if c.get("i") not in e["removeClaims"]]
    if e.get("addClaims"):  # in message order; _check_deal refuses a message that claims twice
        d["claims"] = list(d.get("claims") or []) + e["addClaims"]
    if "statusAt" in e:
        assert e.get("status"), ("dealEdit statusAt needs status", cid)
    if "status" in e and e["status"] is None:  # reopened
        d.pop("status", None)
        d.pop("statusAt", None)
    elif "status" in e:
        assert "statusAt" in e, (
            'dealEdit status needs statusAt: the message that closed it ("status": null reopens)',
            cid,
        )
        d["status"], d["statusAt"] = e["status"], e["statusAt"]
    _check_deal(d, pool)


def _root(t, i, on):  # B139: threading "roots", the messages whose link was set to null on purpose (a new topic)
    r = set(t.get("roots", []))
    (r.add if on else r.discard)(i)
    if r:
        t["roots"] = sorted(r)
    else:
        t.pop("roots", None)


def _relink(t, sp, stored, base):  # correct the link on messages an earlier build already threaded; -> their numbers
    done = []
    for k, L in sp.get("relink", {}).items():
        i = int(k)
        assert i <= base and i in stored, (
            "relink #%d: only messages already built (through #%d); use links for new ones"
            % (
                i,
                base,
            )
        )
        if L is None:
            if t["links"].pop(str(i), None) is not None:
                print("UNLINK", i)
            _root(t, i, True)
            continue
        assert len(L) == 2 and L[1] in LINK_TYPES, ("link type must be one of %s" % "/".join(LINK_TYPES), i, L)
        assert L[0] in stored and L[0] < i, ("relink parent must be an earlier stored message", i, L)
        t["links"][str(i)] = L
        _root(t, i, False)
        print("RELINK %d -> %d %s" % (i, L[0], L[1]))
        done.append(i)
    return done


def _opens(i, p, cid):  # B93: the crossing warning's ending when #i is its conversation's first message
    return "; #%d opens %s, so the page quotes #%d above it: keep it if %s picks up from there" % (i, cid, p, cid)


def _cross_warn(t, ids):  # after any move: a relinked message whose parent sits in another conversation
    conv = {i: c["id"] for c in t["convs"] for i in c["members"]}
    first = {c["id"]: min(c["members"]) for c in t["convs"] if c["members"]}
    for i in ids:
        L = t["links"].get(str(i))
        if L and conv.get(i) and conv.get(L[0]) and conv[i] != conv[L[0]]:
            print(
                "WARN link %d -> %d crosses conversations (%s -> %s); the page shows %d as a new thread%s"
                % (i, L[0], conv[i], conv[L[0]], i, _opens(i, L[0], conv[i]) if first[conv[i]] == i else "")
            )


def _near_warn(i, m, P, cid, pc):  # B93: #i opens cid unlinked; the chat's previous message P (in pc) is minutes older
    gap = _min(m) - _min(P)
    if 0 <= gap <= NEAR_MIN:
        print(
            "WARN #%d opens %s with no link, %d min after #%d in %s | %s: %s  <=  %s: %s. If it picks up from #%d, set "
            '"links" {"%d": [%d, "i"]} ("c" for the same person), restore WORK and build again: the page then quotes #%d above it. '
            'A new topic: set "links" {"%d": null}, restore WORK and build again: the page then shows nothing above it'
            % (i, cid, gap, P["i"], pc, m["f"][:12], _short(m), P["f"][:12], _short(P), P["i"], i, P["i"], P["i"], i)
        )


def _sections(sp, C):  # B64: the spec's sub-topic headings, kept on each conversation as [[i, "title"], ...]
    for cid, items in (sp.get("sections") or {}).items():
        assert cid in C, ("sections: unknown conv", cid)
        cur = {x[0]: x[1] for x in C[cid].get("sections", [])}
        for it in items:
            assert isinstance(it, list) and len(it) == 2 and isinstance(it[0], int), (
                'sections: each entry is [i, "title"]',
                cid,
                it,
            )
            i, title = it
            assert i in C[cid]["members"], "sections %s: #%d isn't a message of that conversation" % (cid, i)
            if title is None:
                cur.pop(i, None)
                continue
            title = re.sub(r"\s+", " ", str(title)).strip()
            assert 0 < len(title) <= 60, "sections %s #%d: the title must be one line of 1-60 characters" % (cid, i)
            cur[i] = title
            print('SECTION %s #%d "%s"' % (cid, i, title))
        if cur:
            C[cid]["sections"] = [[i, cur[i]] for i in sorted(cur)]
        else:
            C[cid].pop("sections", None)


def _newconvs(t, s, sp):  # the spec's new conversations, in threading and summary; -> {id: threading conversation}
    C = {cv["id"]: cv for cv in t["convs"]}
    for nc in sp.get("newconvs", []):
        assert nc["id"] not in C and nc["id"] != "new", ("conv id exists", nc["id"])
        cv = {"id": nc["id"], "title": nc["title"], "members": []}
        t["convs"].append(cv)
        C[nc["id"]] = cv
        s["convs"].append(
            {
                "id": nc["id"],
                "tag": nc.get("tag", ""),
                "synopsis": [],
                "outcome": nc.get("outcome", ""),
                "key": nc.get("key", []),
            }
        )
    return C


def _merge_by_ref(a, b):
    """Bullets b joined into a, each list's order kept, b's placed by the messages they cite (a running maximum, so
    bullets without refs stay next to the ones before them)."""
    ka = _runmax([max(_nums(x.get("refs") if isinstance(x, dict) else []) or [-1]) for x in a], False)
    kb = _runmax([max(_nums(x.get("refs") if isinstance(x, dict) else []) or [-1]) for x in b], False)
    out, j = [], 0
    for x, k in zip(a, ka):
        while j < len(b) and kb[j] < k:
            out.append(b[j])
            j += 1
        out.append(x)
    return out + b[j:]


REPLY_TYPES = ("r", "rq", "rg")  # a Messenger reply; `i` and `c` are the build's or Claude's guesses


def _move(t, s, sp, stored, base, before):
    """`move` {"<i>": "<conv id>" | "new"}: put messages an earlier build threaded into another conversation, with the
    Messenger replies (r, rq, rg) threaded under them in their old one. A guessed link (i, c) never drags a message
    along: such a child stays, re-pointed to the moved message's old parent (LEFT lines), so Claude can move the ones
    that belong with it. Summary items follow: a conversation left with no messages is dropped and everything of it
    goes along; otherwise only the items whose messages all moved go along, and the others lose the refs that moved.
    `before` is the links as they were before this spec's relinks. -> (groups moved, {dropped conversation: target})"""
    mv = sp.get("move") or {}
    if not mv:
        return 0, {}, set()
    T = {c["id"]: c for c in t["convs"]}
    S = {c["id"]: c for c in s["convs"]}
    ids = set(T) | set(S)
    where = {i: c["id"] for c in t["convs"] for i in c["members"]}
    kids = collections.defaultdict(list)
    for k, L in t["links"].items():
        kids[L[0]].append((int(k), L[1]))
    moved, plan = {}, []  # moved: {message: (old conversation, new conversation)}
    for k in sorted(mv, key=lambda k: int(k)):
        i, dest = int(k), mv[k]
        assert i in stored and i <= base, (
            "move #%d: only messages already built (through #%d); use join for new ones"
            % (
                i,
                base,
            )
        )
        assert i not in moved, (
            "move #%d: it already moves with #%d, as a Messenger reply to it. Move only #%d, or relink #%d (null) in "
            "the same spec to move it on its own" % (i, next(r for r, _, _, g in plan if i in g), i, i)
        )
        old = where.get(i)
        assert old, "move #%d: it isn't in any conversation" % i
        if dest == "new":
            dest = "mv%d" % i
            while dest in ids:
                dest += "x"
            ids.add(dest)
            title = re.sub(r"\s+", " ", (stored[i].get("b") or "").strip())[:40] or _short(stored[i])
            T[dest] = {"id": dest, "title": title, "members": []}
            t["convs"].append(T[dest])
            print(
                'NEW conversation %s "%s" (to give it a title and tag, list it in newconvs and move into it)'
                % (dest, title)
            )
        assert dest in T, 'move #%d: no conversation "%s" (an existing id, one in this spec\'s newconvs, or "new")' % (
            i,
            dest,
        )
        assert dest != old, "move #%d: it's already in %s" % (i, dest)
        group, todo = {i}, [i]
        while todo:
            for c, ty in kids[todo.pop()]:
                if ty in REPLY_TYPES and where.get(c) == old and c not in group:
                    group.add(c)
                    todo.append(c)
        for x in group:
            moved[x] = (old, dest)
        plan.append((i, old, dest, group))
    for i, old, dest, group in plan:
        T[old]["members"] = [x for x in T[old]["members"] if x not in group]
        if T[old].get("sections"):
            T[old]["sections"] = [x for x in T[old]["sections"] if x[0] not in group]
        T[dest]["members"] = sorted(T[dest]["members"] + list(group))
        rest = sorted(group - {i})
        print(
            "MOVE %d%s %s -> %s"
            % (i, " (with its Messenger replies %s)" % ", ".join(map(str, rest)) if rest else "", old, dest)
        )
    where = {i: c["id"] for c in t["convs"] for i in c["members"]}
    for i, old, dest, group in plan:  # guessed children that stay: re-pointed to the moved message's old parent
        L0 = before.get(str(i))
        up = L0[0] if L0 and where.get(L0[0]) == old else None
        for x in sorted(group):
            for c, ty in sorted(kids[x]):
                if ty in REPLY_TYPES or c in moved or where.get(c) != old or str(c) in sp.get("relink", {}):
                    continue
                if up is None:
                    del t["links"][str(c)]
                    print("LEFT %d (%s -> %d), now unlinked: move it too if it goes with %d" % (c, ty, x, i))
                else:
                    t["links"][str(c)] = [up, "c" if _same_person(stored[c], stored[up]) else "i"]
                    print("LEFT %d (%s -> %d), now -> %d: move it too if it goes with %d" % (c, ty, x, up, i))
    for i, old, dest, group in plan:
        L = t["links"].get(str(i))
        assert not L or where.get(L[0]) == dest, (
            "move #%d: its link points to #%d in %s, not in %s. Add a relink for #%d in the same spec: to a message in "
            "%s, or null" % (i, L[0], where.get(L[0]), dest, i, dest)
        )
    # the summary: items follow their messages
    for cid in {d for _, _, d, _ in plan}:
        if cid not in S:  # a new conversation, or one whose summary a session before v1.17 dropped
            S[cid] = {"id": cid, "tag": "", "synopsis": [], "outcome": "", "key": []}
            s["convs"].append(S[cid])
    dropped, gained = {}, set()
    for old in sorted({o for _, o, _, _ in plan}):
        gone = {x: d for x, (o, d) in moved.items() if o == old}
        empty = not T[old]["members"]
        first = gone[min(gone)]  # where the whole conversation goes when it's left empty
        told = collections.defaultdict(collections.Counter)

        def home(refs, lead=None):
            """Where an item with these refs goes (None: it stays), and the refs it keeps there."""
            refs = _nums(refs)
            if lead is not None:  # a question follows the message that asks it
                d = gone.get(lead)
            elif refs and all(r in gone for r in refs):
                d = gone[min(refs)]
            else:
                d = first if empty else None
            # only refs that moved away from the item go: one that was never in this conversation is left as it was
            stays = set(T[old]["members"])
            keep = [r for r in refs if (gone[r] == d if r in gone else not (d and r in stays))]
            return d, keep

        def note(d, what, refs, keep):
            if d:
                told["to " + d][what] += 1
            if len(keep) < len(_nums(refs)):
                told["refs %s dropped from" % ", ".join(map(str, sorted(set(_nums(refs)) - set(keep))))][what] += 1

        sc = S.get(old)
        if sc is not None:
            syn = _syn_items(sc.get("synopsis"))
            stay, go = [], collections.defaultdict(list)
            for b in syn:
                d, keep = home(b.get("refs") or [])
                note(d, "bullet", b.get("refs") or [], keep)
                b = dict(b, refs=keep)
                (go[d] if d else stay).append(b)
            texts = {x.get("t") for x in _syn_items(S[first].get("synopsis")) + go.get(first, [])}
            if (
                empty
                and sc.get("outcome")
                and S[first].get("outcome")
                and sc["outcome"] not in texts | {S[first]["outcome"]}
            ):
                go[first].append({"t": sc["outcome"], "refs": [max(x for x, d in gone.items() if d == first)]})
                told["to " + first]["outcome as a bullet"] += 1
            for d, bs in go.items():
                S[d]["synopsis"] = _merge_by_ref(_syn_items(S[d].get("synopsis")), bs)
            if go or isinstance(sc.get("synopsis"), list):
                sc["synopsis"] = stay
            for r in list(sc.get("key") or []):
                d = gone.get(r) or (first if empty else None)
                if d:
                    sc["key"].remove(r)
                    if r in gone and r not in (S[d].get("key") or []):
                        S[d]["key"] = list(S[d].get("key") or []) + [r]
                        told["to " + d]["key"] += 1
            if empty:
                for f in ("tag", "outcome"):
                    if sc.get(f) and not S[first].get(f):
                        S[first][f] = sc[f]
                        told["to " + first][f] += 1
        for name in ("open", "answered"):
            for o in s[name]:
                if o.get("conv") != old:
                    continue
                refs = list(o.get("refs") or [])
                d, keep = home([o["ask"]] + refs, o["ask"])
                note(d, name, [o["ask"]] + refs, keep)
                if d:
                    o["conv"] = d
                if "refs" in o:
                    o["refs"] = [r for r in refs if r in keep]
        for dl in s["deals"]:
            if dl.get("conv") != old:
                continue
            d, keep = home(dl.get("refs") or [])
            note(d, "deal", dl.get("refs") or [], keep)
            if d:
                dl["conv"] = d
                gained |= {d, old}
            dl["refs"] = keep
        if empty:
            t["convs"] = [c for c in t["convs"] if c["id"] != old]
            if sc is not None:
                assert not sc["synopsis"] and not sc.get("key"), (
                    "internal error: items left in a dropped conversation",
                    old,
                )
                s["convs"] = [c for c in s["convs"] if c["id"] != old]
            dropped[old] = first
            print(
                'DROP %s (title "%s", tag "%s", outcome "%s"): no messages left; its summary went to %s'
                % (old, T[old].get("title", ""), (sc or {}).get("tag", ""), (sc or {}).get("outcome", ""), first)
            )
        for k, c in told.items():
            what = ", ".join(
                "%d %s%s" % (n, w, "s" * (n > 1 and w in ("bullet", "deal"))) for w, n in sorted(c.items())
            )
            print(
                "  moved %s %s: %s" % (k, "from " + old, what)
                if k.startswith("to ")
                else "  %s %s: %s" % (k, old, what)
            )
    for d in sorted(gained):  # the indexes a dealEdit would use from now on, where a deal moved in or out
        print("  deals in %s now: %s" % (d, _deal_list([x for x in s["deals"] if x.get("conv") == d]) or "none"))
    return len(plan), dropped, {c for _, o, d, _ in plan for c in (o, d)}


def _check_summary(t, s, pool):  # every summary ref belongs to its conversation; deals' claims and status
    cm = {cv["id"]: set(cv["members"]) for cv in t["convs"]}
    for cv in s["convs"]:
        for k in cv.get("key", []):
            assert k in cm[cv["id"]], ("key not in conv", cv["id"], k)
        for b in cv["synopsis"] if isinstance(cv["synopsis"], list) else []:  # bullets from old strings have no refs
            refs = (b.get("refs") or []) if isinstance(b, dict) else []
            assert all(r in cm[cv["id"]] for r in refs), ("bullet ref not in conv", cv["id"], b)
    for o in s["open"] + s["answered"]:
        assert all(r in cm[o["conv"]] for r in [o["ask"]] + o.get("refs", [])), ("ref not in conv", o)
    for d in s["deals"]:
        assert d["conv"] in cm, ("deal conv missing", d["conv"])
        _check_deal(d, pool)
    return cm


def _not_dropped(sp, dropped):  # nothing else in the spec may name a conversation its move empties and drops
    names = [(k, cid) for k in ("join", "bullets", "outcome", "key", "dealEdit") for cid in sp.get(k) or {}]
    names += [(k, x.get("conv")) for k in ("deals", "open", "answered") for x in sp.get(k) or []]
    for k, cid in names:
        assert cid not in dropped, (
            '%s names %s, which this spec\'s move empties and drops (its summary went to %s): use "%s" instead'
            % (k, cid, dropped.get(cid), dropped.get(cid))
        )


def _gained(s, homes, sp, st):
    """The conversations whose deal indexes changed: a deal moved in or out (homes: each deal's conversation before
    this spec's move), a new deal in this spec, or a move since WORK was bootstrapped (state.json `moved`)."""
    went = [(d["conv"], h) for d, h in zip(s["deals"], homes) if d["conv"] != h]
    return (
        {c for pair in went for c in pair} | {d.get("conv") for d in sp.get("deals") or []} | set(st.get("moved") or [])
    )


def _spec_lint(sp, C):
    """F48 (#160): the spec's text rules a draft most often breaks, all at once, so one fix covers them (a build that
    stopped at the first cost a run a retry per problem): bullets over 15 words, without refs or with refs outside their
    conversation, and outcomes over 12 words. -> the problems, each as the single assert would have said it"""
    out = []
    for cid, bs in (sp.get("bullets") or {}).items():
        mem = set(C[cid]["members"]) if cid in C else None
        for b in bs if isinstance(bs, list) else []:
            if not (isinstance(b, list) and len(b) == 2 and isinstance(b[0], str) and isinstance(b[1], list)):
                continue  # the shape is checked one by one below
            tx, refs = b
            if len(tx.split()) > 15:
                out.append(("bullet over 15 words", tx))
            if not refs:
                out.append(("bullet ref not in conv: a new bullet needs refs", cid, tx))
            elif mem is not None and not all(r in mem for r in refs):
                out.append(("bullet ref not in conv", cid, {"t": tx, "refs": refs}))
    for cid, o in (sp.get("outcome") or {}).items():
        if isinstance(o, str) and len(o.split()) > 12:
            out.append(("outcome over 12 words", o))
    return out


def _all_of(bad):  # one problem as its assert said it; several as one message listing them all
    return (
        bad[0]
        if len(bad) == 1
        else "%d problems in the spec, all listed: %s"
        % (
            len(bad),
            "; ".join(repr(b) for b in bad),
        )
    )


def _add_bullets(sp, s, C):
    """The spec's `bullets` {conv: [[text, [refs]], ...]} appended to the summary (C: threading's conversations by id).
    _check_summary then checks that every ref is in its conversation."""
    bad = _spec_lint(sp, C)
    assert not bad, _all_of(bad)
    SC = {c["id"]: c for c in s["convs"]}
    for cid, bs in (sp.get("bullets") or {}).items():
        assert cid in C, ("bullets: unknown conv", cid)
        assert isinstance(bs, list), ("bullets %s must be a list of [text, [refs]]" % cid, bs)
        if cid not in SC:  # its summary was dropped by a session before v1.17: start it again
            SC[cid] = {"id": cid, "tag": "", "synopsis": [], "outcome": "", "key": []}
            s["convs"].append(SC[cid])
        if not isinstance(SC[cid]["synopsis"], list):  # an old string synopsis: bullets as the page reads it
            SC[cid]["synopsis"] = _syn_items(SC[cid]["synopsis"])
        for b in bs:
            assert isinstance(b, list) and len(b) == 2 and isinstance(b[0], str) and isinstance(b[1], list), (
                "a bullet is [text, [refs]]",
                cid,
                b,
            )
            tx, refs = b
            assert len(tx.split()) <= 15, ("bullet over 15 words", tx)
            assert refs, ("bullet ref not in conv: a new bullet needs refs", cid, tx)
            SC[cid]["synopsis"].append({"t": tx, "refs": refs})


DEAL_EDIT_KEYS = ("text", "addRefs", "index", "ref", "addClaims", "removeClaims", "status", "statusAt")


def _deal_edits(sp, s, C, pool, gained):
    """The spec's `dealEdit` {conv: {...}} applied to the summary's deals (C: threading's conversations by id, after
    any move; gained: _gained, where "index" is refused)."""
    for cid, e in (sp.get("dealEdit") or {}).items():
        ds = [d for d in s["deals"] if d["conv"] == cid]
        assert ds, ("dealEdit: no deal in conversation", cid)
        bad = sorted(set(e) - set(DEAL_EDIT_KEYS))
        assert not bad, ("dealEdit takes %s" % ", ".join(DEAL_EDIT_KEYS), cid, bad)
        assert not ("ref" in e and "index" in e), 'dealEdit %s: "ref" or "index", not both' % cid
        if "ref" in e:  # the deal whose refs hold this message
            pick = [d for d in ds if e["ref"] in (d.get("refs") or [])]
            assert len(pick) == 1, 'dealEdit %s: "ref" %s is in %d of its deals: %s' % (
                cid,
                e["ref"],
                len(pick),
                _deal_list(ds),
            )
            d = pick[0]
        else:
            assert len(ds) == 1 or "index" in e, 'dealEdit: %d deals in %s; add "index" (or "ref"): %s' % (
                len(ds),
                cid,
                _deal_list(ds),
            )
            assert "index" not in e or cid not in gained, (
                "dealEdit %s: a move (in this spec or since WORK was bootstrapped) or new deals changed its deals, so "
                '"index" may name another deal than you read. Name it by "ref" (one of its messages) instead. Its '
                "deals now: %s" % (cid, _deal_list(ds))
            )
            assert isinstance(e.get("index", 0), int) and 0 <= e.get("index", 0) < len(ds), (
                'dealEdit %s: no deal at "index" %s: %s' % (cid, e.get("index"), _deal_list(ds))
            )
            d = ds[e.get("index", 0)]
        if "text" in e:
            d["text"] = e["text"]
        mem = set(C[cid]["members"]) if cid in C else set()
        assert all(r in mem for r in e.get("addRefs", [])), ("dealEdit addRefs must be in the conversation", cid)
        d["refs"] = sorted(set(d.get("refs", []) + e.get("addRefs", [])))
        _deal_edit(d, e, pool, cid)


def _problems(t, s):
    """What a build's _check_summary would refuse in this pair, as messages (never raises): a summary item whose
    conversation threading lacks, or whose refs lie outside its conversation."""
    cm = {cv["id"]: set(cv["members"]) for cv in t.get("convs", [])}
    out = []
    for cv in s.get("convs", []):
        mem = cm.get(cv.get("id"))
        refs = list(cv.get("key") or []) + [
            r for b in cv.get("synopsis") or [] if isinstance(b, dict) for r in b.get("refs") or []
        ]
        if refs and (mem is None or not all(r in mem for r in refs)):
            out.append("%s's bullets or key messages lie outside it" % cv.get("id"))
    for name in ("open", "answered"):
        for o in s.get(name, []):
            mem = cm.get(o.get("conv"))
            if mem is None or not all(r in mem for r in [o.get("ask")] + list(o.get("refs") or [])):
                out.append("%s #%s isn't in %s" % (name, o.get("ask"), o.get("conv")))
    for d in s.get("deals", []):
        if d.get("conv") not in cm:
            out.append("a deal's conversation %s isn't in threading" % d.get("conv"))
    return out


def _heal(t, s):
    """Make the summary fit threading, which says where each message is: every item goes to the conversation that
    holds its messages (refs outside it dropped from the item, never the item), and a summary conversation threading
    lacks is dropped once nothing of it is left (its tag and outcome go along). -> what was refiled"""
    where = {i: cv["id"] for cv in t["convs"] for i in cv["members"]}
    cm = {cv["id"]: set(cv["members"]) for cv in t["convs"]}
    S = {c["id"]: c for c in s["convs"]}
    n, went = collections.Counter(), {}  # went: {summary conversation: where its first refiled item went}

    def conv(cid):
        if cid not in S:
            S[cid] = {"id": cid, "tag": "", "synopsis": [], "outcome": "", "key": []}
            s["convs"].append(S[cid])
        return S[cid]

    def home(cid, refs):  # where an item of cid with these refs belongs
        refs = _nums(refs)
        if cid in cm and all(r in cm[cid] for r in refs):
            return cid
        if cid in cm and any(r in cm[cid] for r in refs):
            return cid  # mostly here: it stays, losing the refs elsewhere
        placed = [where[r] for r in refs if r in where]
        return placed[0] if placed else cid

    for cv in list(s["convs"]):
        cid, syn = cv["id"], cv.get("synopsis")
        if isinstance(syn, list):
            keep = []
            for b in _syn_items(syn):
                d = home(cid, b.get("refs") or [])
                b = dict(b, refs=[r for r in b.get("refs") or [] if r in cm.get(d, ())]) if d in cm else b
                if d == cid:
                    keep.append(b)
                else:
                    went.setdefault(cid, d)
                    conv(d)["synopsis"] = _merge_by_ref(_syn_items(conv(d).get("synopsis")), [b])
                    n["bullets"] += 1
            cv["synopsis"] = keep
        for r in list(cv.get("key") or []):
            if r not in cm.get(cid, ()):
                cv["key"].remove(r)
                if r in where:
                    went.setdefault(cid, where[r])
                if r in where and r not in (conv(where[r]).get("key") or []):
                    conv(where[r])["key"] = list(conv(where[r]).get("key") or []) + [r]
                n["key messages"] += 1
    for name in ("open", "answered"):
        for o in s[name]:
            mem = cm.get(o.get("conv"))
            if mem is None or o.get("ask") not in mem:
                if o.get("ask") in where:
                    o["conv"] = where[o["ask"]]
                    conv(o["conv"])
                    n[name] += 1
            if "refs" in o and o.get("conv") in cm:
                o["refs"] = [r for r in o["refs"] if r in cm[o["conv"]]]
    for d in s["deals"]:
        if d.get("conv") not in cm:
            placed = [where[r] for r in _nums(d.get("refs") or []) if r in where]
            if placed:
                d["conv"] = placed[0]
                conv(d["conv"])
                n["deals"] += 1
    for cv in list(s["convs"]):  # a conversation threading lacks, with nothing left: dropped, tag and outcome kept
        cid = cv["id"]
        if cid in cm or cv.get("key") or _syn_items(cv.get("synopsis")):
            continue
        if any(o.get("conv") == cid for o in s["open"] + s["answered"]) or any(
            x.get("conv") == cid for x in s["deals"]
        ):
            continue
        s["convs"].remove(cv)
        n["conversations dropped"] += 1
        d = S.get(went.get(cid))
        for f in ("tag", "outcome") if d is not None else ():
            if cv.get(f) and not d.get(f):
                d[f] = cv[f]
            elif f == "outcome" and cv.get(f) and cv[f] != d[f]:
                d["synopsis"] = _syn_items(d.get("synopsis")) + [{"t": cv[f], "refs": []}]
    last = {cv["id"]: max(cv["members"]) for cv in t["convs"] if cv["members"]}
    s["convs"].sort(key=lambda c: -last.get(c["id"], 0))
    return ", ".join("%d %s" % (v, k) for k, v in sorted(n.items())) or "nothing"


def relink(work, run, specp):
    """`catchup.py relink`: correct links (relink) and conversations (move) of messages already built, with the
    bullets and dealEdit that go with them (F21: a claim moved to its offer gets its bullet and claims entry in the
    same write), checked as a build checks them."""
    global TZ
    sp = _load(specp)
    lay = _layout(work)
    edits = sp.get("bullets") or sp.get("dealEdit") or sp.get("closeOpen") or sp.get("settle")
    assert (
        set(sp) <= {"relink", "move", "newconvs", "bullets", "dealEdit", "closeOpen", "answered", "settle"}
        and (sp.get("relink") or sp.get("move") or edits or lay.get("repair") and not sp)
        and (sp.get("move") or "newconvs" not in sp)
        and (sp.get("closeOpen") or "answered" not in sp)
    ), (
        'relink SPEC takes only a non-empty "relink", "move", "bullets", "dealEdit", "closeOpen" (with its '
        '"answered") and/or "settle" (newconvs only for a move; {} only to write what bootstrap --rollback refiled; use build for the rest)'
    )
    for nc in sp.get("newconvs", []):
        assert nc.get("id") in (sp.get("move") or {}).values(), (
            "newconvs %s: no move in this spec puts a message in it, so it would stay empty" % nc.get("id")
        )
    st = _load(work + "/state.json")
    _same_chat(st, "WORK")
    TZ = st.get("tz") or TZ
    both = sp.get("move") or edits or lay.get("repair")  # the summary changes too: write both documents
    colls = ("threading", "summary") if both else ("threading",)
    listing = {c: _listing(run, c) for c in colls}  # a fresh read: which blocks exist, and that WORK is current
    _fresh(listing, lay)
    t = _load(work + "/base/threading.json")
    s = _load(work + "/base/summary.json") if both else None
    stored = {m["i"]: m for m in _load(work + "/all.json")}
    before = copy.deepcopy(t["links"])
    relinked = _relink(t, sp, stored, st["base"])
    moves, dropped, touched, settled = 0, {}, set(), 0
    if sp.get("move") or edits:
        homes = [d["conv"] for d in s["deals"]]
        if sp.get("move"):
            _newconvs(t, s, sp)
            moves, dropped, touched = _move(t, s, sp, stored, st["base"], before)
        _not_dropped(sp, dropped)
        C = {cv["id"]: cv for cv in t["convs"]}
        _add_bullets(sp, s, C)
        _deal_edits(sp, s, C, stored, _gained(s, homes, sp, st))
        _close_open(sp, s)
        _settle(sp, s)
        settled = _auto_settle(t, s, stored)
        seen = collections.Counter(x for cv in t["convs"] for x in cv["members"])
        assert all(v == 1 for v in seen.values()), ("internal error: a message in two conversations", seen)
        _check_summary(t, s, stored)
        last = {c["id"]: max(c["members"]) for c in t["convs"] if c["members"]}
        s["convs"].sort(key=lambda c: -last.get(c["id"], 0))
    _cross_warn(t, relinked)
    _note(t)
    t["builtAt"] = _ts()
    _stamp(t, s, _load(work + "/base/summary.json").get("rev"))
    merged = {"threading": t}
    if s is not None:
        s["generatedAt"] = t["builtAt"]  # so a WORK bootstrapped before this write sees that summary/current changed
        merged["summary"] = s
    scur = listing.get("summary", {}).get("current") or {}
    docs = layout_docs(t, s, scur.get("activeFrom", 0) if scur.get("layout") == 2 else 0)
    _roundtrip(docs, t, s)
    batches, cleanup = _plan(docs, listing)
    told = _write_out(run + "/out", docs, batches, cleanup, merged)
    _snapshot(work)
    _dump(t, work + "/base/threading.json")
    if s is not None:
        _dump(s, work + "/base/summary.json")
    _dump(_record(lay, docs), work + "/base/layout.json")
    if touched:  # the next build refuses a dealEdit "index" there: deals may have changed places since they were read
        _dump(dict(st, moved=sorted(set(st.get("moved") or []) | touched)), work + "/state.json")
    print(
        "relink ok: %d change(s)%s%s. Write it as in step 7: %s"
        % (
            len(sp.get("relink") or {}),
            ", %d move(s)%s" % (moves, ", dropped %s" % ", ".join(sorted(dropped)) if dropped else "") if moves else "",
            "".join(
                ", %d %s" % (n, w)
                for n, w in (
                    (sum(len(b) for b in (sp.get("bullets") or {}).values()), "bullet(s)"),
                    (len(sp.get("dealEdit") or {}), "dealEdit(s)"),
                    (len(sp.get("closeOpen") or []), "question(s) closed"),
                    (len(sp.get("settle") or []) + settled, "mention(s) settled"),
                )
                if n
            ),
            told,
        )
    )


def _no_rx(m):
    """A message without its reactions (x, xw): what the page may update in place on a stored message (B69)."""
    return {k: v for k, v in m.items() if k not in ("x", "xw")}


# B104 (#207): Messenger's own text for an attachment ("One image attached", "3 images attached", "One image attached,
# titled Happy Dance GIF") isn't what the person wrote. Helper 5.5 stores no text for it; a row stored before (helper 5.4
# and older kept it as the message's text) is read as having none. Only a row that has an attachment (p, a photo id, or
# a): a text-only message that reads "3 photos attached" stays as written. The same pattern is in the helper and the page.
# B129 (#254, helper 5.7): Messenger's label for a photo group, "<Name> sent 4 photos", is read the same way when the name
# is the row's own sender (SENT_PH is the helper's and the page's too).
ATT_LABEL = re.compile(
    r"(One|\d+) (images?|photos?|videos?|GIFs?|stickers?|files?|attachments?) attached(?:, titled .*)?"
)
SENT_PH = re.compile(r"(.+) sent \d+ photos")


def _bare_att(m):
    b = m.get("b")
    if not (m.get("p") or m.get("a")) or not isinstance(b, str):
        return False
    t = " ".join(b.split())
    s = SENT_PH.fullmatch(t)
    return bool(ATT_LABEL.fullmatch(t)) or bool(s and s.group(1) == m.get("f"))


def _clean(m):
    """The message as the build reads it: a stored bare attachment label is no text (a copy; the stored row is untouched)."""
    return dict(m, b="") if _bare_att(m) else m


def _chunk_msgs(path):
    """A stored chunk's messages, each through _clean (B104)."""
    return [_clean(m) for m in _load(path)["msgs"]]


def _rx_hints(rxnew, s, pool):
    """B69: an open question whose asking message's reactions changed since it was stored, still open after this spec:
    the reaction may answer it (references/reactions.md). A mention still unanswered after _auto_settle is not settled by a
    reaction of yours, so it is named only for someone else's."""
    still = {o["ask"]: o for o in s["open"]}
    named = {i for x in s["mentions"] if not x.get("answered") for i in _nums(x.get("refs") or [])}
    for i in sorted(rxnew):
        m = pool[i]
        who = "; ".join("%s %s" % (w[1], w[0]) for w in m.get("xw") or []) or m.get("x") or "none now"
        if i in still:
            print(
                "RX %d (%s: %s) reactions changed: %s -> an open question: if a reaction answers it, closeOpen it "
                "(references/reactions.md; restore, then build again)" % (i, m.get("f", "?"), _short(m), who)
            )
        if i in named:
            print(
                "RX %d (%s: %s) reactions changed: %s -> a Needs you mention, still open: build settles it only for a "
                "reaction of yours (references/reactions.md)" % (i, m.get("f", "?"), _short(m), who)
            )


def _close_open(sp, s):
    """relink's closeOpen and answered (B69: a late reaction answering an open question, with nothing new to build),
    checked as build checks them."""
    open_asks = {o["ask"] for o in s["open"]}
    for k in sp.get("closeOpen", []):
        assert k in open_asks, "closeOpen: no open question asks at #%s" % k
    s["open"] = [o for o in s["open"] if o["ask"] not in sp.get("closeOpen", [])]
    s["answered"] = sp.get("answered", []) + s["answered"]


def _cited(x):
    """The messages a mention cites (#250, #251): its refs, or for one stored in the {i, conv, note} form (no refs) its i."""
    return _nums(x.get("refs") or []) or _nums([x["i"]] if "i" in x else [])


def _settle(sp, s):
    """B69: "settle" [{ref, answer}]: the mentions citing message ref are answered (the user's own yes or no reaction on
    it, references/reactions.md): they keep their place in the summary with `answered`, and leave the page's Needs you."""
    for st in sp.get("settle", []):
        i, ans = (st or {}).get("ref"), (st or {}).get("answer")
        assert isinstance(ans, str) and ans.strip() and len(ans) <= 120, ("settle: answer must be one short line", st)
        hit = [x for x in s["mentions"] if i in _cited(x)]
        assert hit, "settle: no mention cites #%s" % i
        for x in hit:
            x["answered"] = ans.strip()


def _auto_settle(t, s, pool):
    """B107, F54: every mention not yet answered that the user reacted to, replied to or wrote after in its
    conversation is marked answered, so every count reads that mark (the page never works it out from loaded
    messages). In order, the first that holds: (1) a message it cites carries a reaction of yours in `xw` (any emoji; a
    count alone, `x`, settles nothing), (2) a message of yours is threaded to a cited one as a reply (`r`, `rq`, `rg`,
    `i`), the earliest, (3) a message of yours after the newest cited one in the same conversation, the earliest. A
    mention already `answered` is left as it is. Returns how many it settled."""
    where = {i: c["id"] for c in t["convs"] for i in c["members"]}
    members = {c["id"]: sorted(c["members"]) for c in t["convs"]}
    links = t["links"]
    done = 0
    for n, x in enumerate(s["mentions"]):
        refs = sorted(set(_cited(x)))
        if x.get("answered") or not refs:
            continue
        ans, how, at = None, None, refs[-1]
        for r in refs:  # 1. your reaction
            mine = [w[1] for w in (pool.get(r) or {}).get("xw") or [] if w and w[0] == "You"]
            if mine:
                ans, how, at = "You: %s (reaction)" % mine[0], "by your reaction %s" % mine[0], r
                break
        if ans is None:  # 2. your reply
            ks = sorted(
                int(k)
                for k, L in links.items()
                if L and L[0] in refs and L[1] in ("r", "rq", "rg", "i") and (pool.get(int(k)) or {}).get("f") == "You"
            )
            if ks:
                ans, how, at = "You: #%d (reply)" % ks[0], "by #%d (your reply)" % ks[0], links[str(ks[0])][0]
        if ans is None:  # 3. your later message in its conversation
            cid = where.get(refs[-1])
            ks = [k for k in members.get(cid, []) if k > refs[-1] and (pool.get(k) or {}).get("f") == "You"]
            if ks:
                ans, how = "You: #%d (later message)" % ks[0], "by #%d (your later message in its conversation)" % ks[0]
        if ans is not None:
            x["answered"] = ans
            done += 1
            print("SETTLED %d %s" % (at, how))
    return done


RX_DAYS = 3  # B69: rxIds reach back this many days before the newest stored message ...
RX_IDS = 20  # ... at most this many, newest first


def recheck(work, last, caught, frm, rxsum, want=None):
    """The reactions arguments scan-args adds to the helper's `full` (B69). rxBack: how many stored
    messages to read again, from #last back to the catch-up marker (caught = meta/chat.caughtUpI), or without one to
    where the last refresh's messages start (frm = meta/chat.lastFromI), else none. rxIds: first the messages of the
    user's reactions Claude couldn't confirm (want = meta/chat.rxWant, which the page keeps, #168), then the Messenger
    ids of the open questions and Needs you messages (mentions) from the last RX_DAYS days, newest first, at most
    RX_IDS in all, none of them the user's own. rxSum: the page's digest of the last reactions it stored
    (meta/chat.rxSum), passed through."""
    al = _load(work + "/all.json")
    s = _load(work + "/base/summary.json")
    if caught is not None and caught >= 0:
        back = last - caught
    elif frm is not None:
        back = last - frm + 1
    else:
        back = 0
    by = {m["i"]: m for m in al}
    days = sorted({m.get("d") for m in al if DAY_RE.match(m.get("d") or "")})
    since = (datetime.date.fromisoformat(days[-1]) - datetime.timedelta(days=RX_DAYS)).isoformat() if days else "9999"
    asks = [o.get("ask") for o in s.get("open", [])]
    for x in s.get("mentions", []):
        if not x.get("answered"):
            asks += [r[0] if isinstance(r, list) else r for r in x.get("refs") or []]
    pick = sorted(
        {i for i in asks if i in by and by[i].get("m") and by[i].get("f") != "You" and (by[i].get("d") or "") >= since},
        reverse=True,
    )[:RX_IDS]
    ids = [m for m in want or [] if isinstance(m, str) and m]
    ids = list(dict.fromkeys(ids + [by[i]["m"] for i in pick]))[:RX_IDS]
    out = {"rxBack": max(0, back), "rxIds": ids}
    if rxsum:
        out["rxSum"] = rxsum
    # B95: what WORK stores for each message read by id, so the helper compares the reads one by one; none for an
    # rxWant message (a reaction Claude couldn't confirm), so reading one always captures
    bym = {m["m"]: m for m in al if m.get("m")}
    have = {}
    for mid in ids:
        if mid in (want or []) or mid not in bym:
            continue
        m = bym[mid]
        have[mid] = {k: m[k] for k in ("x", "xw") if m.get(k)}
    if have:
        out["rxHave"] = have
    if caught is None or caught < 0:
        out["rxFrom"] = "last"  # no catch-up marker: the next run reads back only to this run's new messages
    return out


def rx_sync(work, run):
    """`catchup.py rx-sync WORK RUNDIR` (B95): after a reactions-only import that changed stored messages, WORK's copy
    of their reactions (x, xw) is brought up to the chunks in RUNDIR, so the next scan-args hands the helper what the page
    stores. Changes nothing else; a chunk message that differs in more than its reactions stops it."""
    al = _load(work + "/all.json")
    byi = {m["i"]: m for m in al}
    ms = []
    for f in sorted(glob.glob(_in(run, "chunks") + "/*.json")):
        ms += _chunk_msgs(f)
    assert ms, "no chunks in %s: get the chunks the import toast names into it with out_dir" % run
    got = _rx_merge(al, byi, ms)
    _dump(al, work + "/all.json")
    print("rx-sync ok: %s" % ("reactions updated on #" + ", #".join(map(str, got)) if got else "WORK already matched"))


def _rx_merge(al, byi, ms):
    """Stored messages in `ms` whose reactions differ from WORK's copy (al, byi): updated in place; returns their i."""
    got = []
    for m in ms:
        cur = byi.get(m["i"])
        if cur is not None and cur != m:
            # B104: a WORK bootstrapped before 5.5 holds a bare label the chunks are read without: not a difference
            assert _no_rx(_clean(cur)) == _no_rx(m), ("stored copy differs", m["i"])
            al[m["i"]] = byi[m["i"]] = m
            # a reaction change (when only a stored label differed, WORK's copy is replaced without reporting one)
            if (cur.get("x"), cur.get("xw")) != (m.get("x"), m.get("xw")):
                got.append(m["i"])
    return got


BACKFILL_BEHIND = 300  # the page gives up owed photos further behind the newest than this (references/photos.md)
# an older helper's scan has no `old` or click caps: a backfill window ran for half an hour (#146)
BACKFILL_HELPER = "4.8"


def _older(v, than):  # version strings, number by number ("4.10" isn't used: minor parts stay one digit)
    return tuple(int(x) for x in v.split(".")) < tuple(int(x) for x in than.split("."))


HELPER_VERSION_RE = re.compile(r"\d+\.\d+")


def _shipped(name, pat):
    """The version string the skill ships in assets/NAME (PAGE_VERSION, or the helper's @version), None when not found."""
    try:
        with open(
            os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "assets", name), encoding="utf-8"
        ) as f:
            m = re.search(pat, f.read())
    except OSError:
        return None
    return m.group(1) if m else None


HELPER_RE = r"@version\s+(\S+)"
PAGE_RE = r'const PAGE_VERSION\s*=\s*"([^"]+)"'


def _helper_plan(installed, shipped):
    """What a run does about the installed helper (B138): use it or inject the shipped copy, with the report line."""
    installed = (installed or "").strip()
    if installed.lower() in ("", "none", "null", "undefined"):
        out = {"action": "inject", "installed": "none", "shipped": shipped}
        out["line"] = "injected helper %s (none installed)" % shipped
    elif not HELPER_VERSION_RE.fullmatch(installed):
        out = {"action": "inject", "installed": installed, "shipped": shipped}
        out["line"] = "injected helper %s over installed %s (version unreadable)" % (shipped, installed)
    elif _older(installed, shipped):
        out = {"action": "inject", "installed": installed, "shipped": shipped}
        out["line"] = "injected helper %s over installed %s" % (shipped, installed)
    else:
        out = {"action": "use", "installed": installed, "shipped": shipped}
    return out


def helper_check(installed):
    """B138 (#269, #274): a run uses the installed helper only when it is as new as the copy this skill ships. An older
    one (Dec 20: 14 runs in a row failed on a Chrome stuck on 5.2) is replaced for the run by injecting the shipped copy
    (references/helper.md › Injecting); with none installed it is injected too. The versions compare number by number
    (_older), so 5.10 is newer than 5.8, and one that is not major.minor can't be trusted and is replaced too."""
    shipped = _shipped("helper.user.js", HELPER_RE)
    if not shipped:
        sys.exit(
            "catchup.py helper-check: the helper's @version not found; run it from the refresh skill's scripts folder"
        )
    print(json.dumps(_helper_plan(installed, shipped)))


def _older_or_unreadable(v, than):
    """_older, except a version that isn't numbers (or isn't there) counts as older: it can't be trusted."""
    try:
        return _older(str(v).strip(), than)
    except (ValueError, AttributeError):
        return True


def _page_required(page_version):
    """B144 (#279): the line a run must act on when the page's stored pageVersion is older than this skill's page.html
    (number by number; an unreadable one counts as older). A newer pageVersion is not a step here: the page was
    published by a newer copy of the skill (references/updating-the-page.md). [] when nothing is required."""
    shipped = _shipped("page.html", PAGE_RE)
    if not shipped or not _older_or_unreadable(page_version, shipped):
        return []
    return [
        "PAGE UPDATE FIRST: your page is %s, this skill ships %s; this step is not optional: read "
        "references/updating-the-page.md (Artifact read the live page first, then publish assets/page.html) and do it "
        "before anything else, and say in the run report: page updated to %s"
        % (page_version or "unknown", shipped, shipped)
    ]


def _helper_required(installed):
    """B144 (#279): the line a run must act on when the installed helper (scan-args' HELPER) is older than the shipped
    one, by helper-check's logic. "none" means the run injected the bundled copy: nothing to do."""
    if (installed or "").strip().lower() == "none":
        return []
    shipped = _shipped("helper.user.js", HELPER_RE)
    if not shipped:
        return []
    plan = _helper_plan(installed, shipped)
    if plan["action"] != "inject":
        return []
    return [
        "INJECT THE HELPER: installed %s, shipped %s; this step is not optional: run `catchup.py helper-check %s`, "
        "inject by references/helper.md Injecting before selfcheck or posting, and say in the run report: %s"
        % (installed, shipped, installed, plan["line"])
    ]


def _say_required(lines):
    """B144: the same lines on stderr, first, each as "REQUIRED: ...", so a run that wraps the JSON still sees them."""
    for x in lines:
        print("REQUIRED: " + x, file=sys.stderr, flush=True)


# B130 (#255): the part size, in characters, `scan-args` hands the helper (partMax): a capture longer than this comes over
# in parts. The probe of Dec 2026 (docs/LEARNINGS.md) and #255 comment 3 (parts up to 750K pasted, a 547K one-GIF part
# too); references/first-run.md names the same number for a first capture. A part over it with more than one photo splits.
PART_MAX = 750000


def scan_args(work, run, helper, no_backfill=False):
    """`catchup.py scan-args`: every argument step 3's `full` takes from the database (#144). RUNDIR holds meta/chat and
    the photos blocks covering max(lastI - BACKFILL_BEHIND, 3) to lastI (it names any missing; one the page hasn't
    written is an empty `{}` file). Normal: stops = the newest stored ids, base = lastI. A slot those blocks still owe
    (null) in that window, and helper BACKFILL_HELPER or later: the backfill, from S = the oldest such slot, stops = the
    ids of #S-3..#S-1 from WORK, and skip = the slots the page holds stored or gave up from S on. The blocks decide, not
    meta/chat.photosOwed (#169: written one import late, it held a due backfill back a run; #165: it can still count
    photos the page gave up). Plus recheck's reactions arguments. A scheduled run that worked these out by hand skipped
    the backfill. HELPER: the helper's version, "none" when injected (the bundled one); one older than BACKFILL_HELPER
    scans as usual. --no-backfill (#162): the normal scan even with photos owed, for the scan again after a backfill's
    scan or verify failed (a busy chat's 300-message window can fail its verify as new messages arrive), so the chat's
    new messages aren't left for the next run."""
    meta = _load(_in(run, "meta/chat.json"))
    required = _page_required(meta.get("pageVersion")) + _helper_required(helper)  # B144 (#279)
    _say_required(required)
    last = meta["lastI"]
    out = {}
    owed = meta.get("photosOwed") or {}
    lo = max(last - BACKFILL_BEHIND, 3)  # the page gives up older owed slots; a scan needs 3 stored messages before S
    skip, left = (
        {},
        [],
    )  # left: the slots still owed (null) from lo on; given-up and stored ones only fill the skip list
    if lo <= last:
        need = ["b%d" % b for b in range(lo // 500 * 500, last + 1, 500)]  # the blocks covering #lo to lastI
        pdir = _in(run, "photos")
        gone = [b for b in need if not os.path.exists(os.path.join(pdir, b + ".json"))]
        assert not gone, (
            "the photo blocks for #%d-#%d (#169): get %s into %s with out_dir, then run scan-args again; for one that"
            ' isn\'t there ("No document"), write {} to its file (%s)'
            % (lo, last, ", ".join(coll("photos") + "/" + b for b in gone), run, os.path.join(pdir, gone[0] + ".json"))
        )
        for b in need:
            blk = _load(os.path.join(pdir, b + ".json")) or {}
            for i, slots in (blk.get("byK") or {}).items():
                if int(i) < lo:
                    continue
                aids = (blk.get("aids") or {}).get(i) or {}
                held = [
                    aids.get(k) or int(k) for k, v in sorted(slots.items(), key=lambda kv: int(kv[0])) if v is not None
                ]
                if held:
                    skip[i] = held
                left += [int(i) for v in slots.values() if v is None]
        idx = os.path.join(pdir, "index.json")
        if os.path.exists(idx):  # pages from before photos/b<start>: no ids, slots by number
            old = _load(idx)
            for i, slots in (old.get("byK") or {}).items():
                if int(i) >= lo and i not in skip:
                    held = [int(k) for k, v in slots.items() if v is not None]
                    if held:
                        skip[i] = sorted(held)
                    left += [int(i) for v in slots.values() if v is None]
            for i, slots in (old.get("byI") or {}).items():
                if int(i) >= lo and i not in skip:
                    held = [k for k, v in enumerate(slots) if v is not None]
                    if held:
                        skip[i] = held
                    left += [int(i) for v in slots if v is None]
        left.sort()
    late = bool(left) and helper != "none" and _older(helper, BACKFILL_HELPER)
    if left and not late and not no_backfill:
        s = left[0]  # #165: from the oldest photo still owed, not photosOwed's fromI (which can count given-up ones)
        by = {m["i"]: m for m in _load(work + "/all.json")}
        miss = [i for i in range(s - 3, s) if not (by.get(i) or {}).get("m")]
        assert not miss, "WORK doesn't hold #%d-#%d with their ids: bootstrap WORK first" % (s - 3, s - 1)
        out = {"stops": [by[i]["m"] for i in range(s - 1, s - 4, -1)], "base": s - 1, "old": last - s + 1}
        skip = {i: v for i, v in skip.items() if int(i) >= s}
        if skip:
            out["skip"] = skip
        note = "BACKFILL from #%d: %d photo(s) owed, #%d-#%d (references/photos.md › Backfill)" % (
            s,
            len(left),
            s,
            left[-1],
        )
        if not (owed.get("n") and owed.get("fromI", s + 1) <= s <= owed.get("toI", -1)):
            note += "; meta/chat.photosOwed didn't count #%d (%s, #169)" % (
                s,
                "#%d-#%d" % (owed["fromI"], owed["toI"]) if owed.get("n") else "none",
            )
    else:
        assert meta.get("anchorMids"), "meta/chat has no anchorMids: a first capture is setup's, not a refresh's"
        out = {"stops": list(reversed(meta["anchorMids"])), "base": last}
        note = None
        if late:
            note = "BACKFILL waits for helper %s (this Chrome has %s): owed photos on #%d-#%d stay owed" % (
                BACKFILL_HELPER,
                helper,
                left[0],
                left[-1],
            )
            note += " (references/helper.md › Versions)"
        elif left:
            note = (
                "BACKFILL left out (--no-backfill): owed photos on #%d-#%d stay owed; the report says the backfill failed"
                % (left[0], left[-1])
            )
        elif owed.get("n") and max(owed.get("fromI", 0), lo) > owed.get("toI", -1):
            note = "owed photos on #%d-#%d can't be reached: the page gives them up at this import" % (
                owed["fromI"],
                owed["toI"],
            )
        elif owed.get("n"):
            note = (
                "no BACKFILL: photosOwed says #%d-#%d, but the photo blocks owe nothing from #%d on (given up or stored,"
                " #165); the page corrects photosOwed at this import"
                % (owed["fromI"], owed["toI"], max(owed["fromI"], lo))
            )
    # B105 (#208, helper 5.5): the chat's shown names that hold ": " (a nickname like "Cy: Night Owl"), longest first, for the
    # reader: a message with no name line of its own can't say where its name ends. Always printed, [] when none.
    out["names"] = _colon_names(work)
    out["partMax"] = PART_MAX  # B130 (helper 5.7): a capture longer than this comes in parts
    out.update(recheck(work, last, meta.get("caughtUpI"), meta.get("lastFromI"), meta.get("rxSum"), meta.get("rxWant")))
    if required:  # B144: first in the JSON, only when something is required; nothing else changes
        out = {"required": required, **out}
    print(json.dumps(out, ensure_ascii=False, separators=(",", ":")))
    if note:
        print(note)
    print(
        "PARTS: a capture over %d chars comes in parts (the button reads COPY PART k of n): step 4, "
        "references/troubleshooting.md › Parts" % PART_MAX
    )


NAMES_MAX = 20  # the shown names scan-args hands the reader (B105)


def _colon_names(work):
    p = work + "/all.json"
    shown = {m.get("f") for m in (_load(p) if os.path.exists(p) else [])}
    names = [f for f in shown if isinstance(f, str) and ": " in f and f != "You"]
    return sorted(names, key=lambda f: (-len(f), f))[:NAMES_MAX]


def _snapshot(work):  # the WORK a build started from, so `restore` can undo it
    shutil.rmtree(work + "/prev", ignore_errors=True)
    for f in WFILES:
        os.makedirs(os.path.dirname(work + "/prev/" + f), exist_ok=True)
        shutil.copy2(work + "/" + f, work + "/prev/" + f)


def restore(work):
    assert os.path.exists(
        work + "/prev/state.json"
    ), "nothing to restore: no build since bootstrap, or already restored"
    for f in WFILES:
        shutil.copy2(work + "/prev/" + f, work + "/" + f)
    shutil.rmtree(work + "/prev")
    print("restore ok: WORK back at #%d" % _load(work + "/state.json")["base"])


def _rollback(th, toi):  # threading back to #toi: later links and memberships come from a write that half landed
    gone = {c["id"] for c in th["convs"] if c["members"] and min(c["members"]) > toi}
    th["convs"] = [dict(c, members=[i for i in c["members"] if i <= toi]) for c in th["convs"] if c["id"] not in gone]
    th["links"] = {k: v for k, v in th["links"].items() if int(k) <= toi}
    if "roots" in th:
        th["roots"] = [i for i in th["roots"] if i <= toi]
    th["to"] = toi
    return th


def _chunk_names(lo, hi, chunks, cs):  # the chunk documents holding #lo-#hi: chunks start where imports landed
    if not chunks:  # a WORK bootstrapped before 1.17.1 has no chunk list
        return sorted({coll("chunks") + "/c%04d" % (x // cs * cs) for x in range(lo, hi + 1)})
    starts = sorted(chunks)
    return sorted(
        {coll("chunks") + "/c%04d" % max([s for s in starts if s <= x] or [starts[0]]) for x in range(lo, hi + 1)}
    )


def _dedupe_convs(th):  # earlier sessions could create two conversations with one id; the block layout keys by id
    seen, renamed = set(), []
    for c in th["convs"]:
        if c["id"] in seen:
            new = c["id"] + str(c["members"][0] if c["members"] else len(renamed))
            while new in seen:
                new += "x"
            renamed.append((c["id"], new))
            c["id"] = new
        seen.add(c["id"])
    return renamed


def bootstrap(work, db, rollback=False):
    shutil.rmtree(work + "/prev", ignore_errors=True)  # a fresh WORK has nothing to undo
    ms, chunks = [], []
    for f in sorted(glob.glob(_in(db, "chunks") + "/*.json")):
        ch = _load(f)
        ch["msgs"] = [_clean(m) for m in ch["msgs"]]  # B104
        ms += ch["msgs"]
        if ch["msgs"]:
            chunks.append(ch.get("start", ch["msgs"][0]["i"]))
    byi = {}
    for m in ms:
        byi[m["i"]] = m
    al = [byi[i] for i in sorted(byi)]
    assert [m["i"] for m in al] == list(range(len(al))), "gap in stored messages"
    mt = _load(_in(db, "meta/chat.json"))
    stored = al[-1]["i"] if al else -1
    assert mt["lastI"] <= stored, (
        "meta/chat.lastI (#%d) is ahead of the newest saved message (#%d): fix meta/chat first (SKILL.md Troubleshooting)"
        % (mt["lastI"], stored)
    )
    last = mt["lastI"]
    ahead = stored - last  # chunks past lastI: an import that stopped before meta/chat; the next paste repairs them
    tdocs, sdocs = _docs(_in(db, "threading")), _docs(_in(db, "summary"))
    for c, d in (("threading", tdocs), ("summary", sdocs)):
        need = "%s/%s/current.json is missing: fetch the whole %s collection into DBDIR (list, limit 1000)"
        assert "current" in d, need % (db, c, c)
    th = _canon_threading(merge_threading(tdocs))
    sm = merge_summary(sdocs)
    dup = sorted({c["id"] for c in sm.get("convs", []) if [x["id"] for x in sm["convs"]].count(c["id"]) > 1})
    assert not dup, (
        "summary has more than one conversation with id %s: nothing was changed. Merge each pair into one entry (or give "
        "the second the id of its own threading conversation) in the fetched summary file, bootstrap again, and say so "
        "in the report" % ", ".join(dup)
    )
    renamed = _dedupe_convs(th)
    to, toi, rolled = th.get("to"), sm.get("toI"), ""
    if isinstance(to, int) and isinstance(toi, int) and to != toi:  # every write sets both; a batch stopped partway
        how = (
            "If the session that built it still has its RUN/out/manifest.json, send the rest of its last batch again "
            "(pinned with fresh versions), then bootstrap again. Otherwise run `catchup.py bootstrap WORK DBDIR "
            "--rollback`: #%d-#%d then count as not built yet, and the next build threads and summarizes them again"
            % (toi + 1, to)
            if to > toi
            else "catchup.py never writes summary ahead of threading: write nothing, and tell the user"
        )
        assert rollback and to > toi, (
            "threading/current is built through #%d but summary/current through #%d: the last write was only partly "
            "applied. Nothing was changed. %s (references/writing-the-build.md › A partly applied write)"
            % (to, toi, how)
        )
        th, to, rolled = _rollback(th, toi), toi, "; rolled threading back from #%d to #%d" % (to, toi)
    tr, sr, paired, repair = th.get("rev"), sm.get("rev"), "", False
    if (tr or sr) and not (tr and sr and sr in (tr, th.get("summaryRev"))):
        # the pair comes from different writes (or only one carries a rev: the first write after v1.23 that only
        # partly landed, or a relink on a page from before it): fine if it fits together, as a build would check
        bad = _problems(th, sm)
        if bad and rollback:
            healed, repair = _heal(th, sm), True
            assert not _problems(th, sm), ("internal error: the summary still doesn't fit threading", _problems(th, sm))
            paired = (
                "; threading/current and summary/current came from different writes and didn't fit together: filed %s "
                "under the conversations threading has them in (nothing dropped). The next build or relink writes it "
                "(with nothing new to build: catchup.py relink WORK RUN with the spec {}); say so in the report"
                % healed
            )
        else:
            assert not bad, (
                "threading/current and summary/current come from different writes (rev %s and %s) and don't fit "
                "together (%s): the last build, relink, move or restore-summary was only partly applied. Nothing was "
                "changed. If the session that wrote it still has its RUN/out/manifest.json, send the rest of its last "
                "batch again (pinned with fresh versions), then bootstrap again. Otherwise run `catchup.py bootstrap "
                "WORK DBDIR --rollback`: it files the summary's items under the conversations threading has them in, "
                "dropping nothing (references/writing-the-build.md › A partly applied write)"
                % (tr, sr, "; ".join(bad[:3]) + ("; …" if len(bad) > 3 else ""))
            )
            paired = (
                "; threading/current and summary/current come from different writes but fit together: the next write "
                "gives both the same rev (say so in the report)"
            )
    base = last
    if isinstance(to, int) and -1 <= to < last:
        base = to  # stored but never built (a run that stopped after its import): the next build covers them
    _dump(al[: base + 1], work + "/all.json")
    _dump(th, work + "/base/threading.json")
    _dump(sm, work + "/base/summary.json")
    docs = {"threading": tdocs, "summary": sdocs}
    old = [c for c, d in docs.items() if d["current"].get("layout") != 2]
    lay = {
        "threading": _named(tdocs),
        "summary": _named(sdocs),
        "activeFrom": sdocs["current"].get("activeFrom", 0) if "summary" not in old else 0,
        "layout": {c: 1 if c in old else 2 for c in docs},
        "seen": {c: {f: d["current"].get(f) for f in SEEN[c]} for c, d in docs.items()},
    }
    if repair:  # WORK's summary was refiled to fit threading: the next write must carry both documents
        lay["repair"] = True
    _dump(lay, work + "/base/layout.json")
    st = {
        "base": base,
        "stops": (mt.get("anchorMids") or [])[::-1],
        "tz": mt.get("tz") or "America/Los_Angeles",
        "chunks": chunks,
    }
    if CHAT:  # F1: this WORK belongs to one chat
        st["chat"] = CHAT
    _dump(st, work + "/state.json")
    strays = {c: _strays(d) for c, d in docs.items()}
    past = max(
        [int(k) for b in strays["threading"] for k in tdocs[b].get("links", {})]
        + [i for b in strays["threading"] for m in tdocs[b].get("members", {}).values() for i in m]
        or [-1]
    )
    if isinstance(th.get("to"), int) and past > th["to"]:
        print(
            "WARN block documents no current names hold messages through #%d, past threading/current's #%d: a write "
            "was interrupted (the next build redoes it), or an older version of the skill replaced current. Nothing is "
            "deleted; say so in the report (references/writing-the-build.md › Blocks no current names)"
            % (past, th["to"])
        )
    print(
        "bootstrap ok: %d messages built through #%d; STOPS=%s" % (base + 1, base, json.dumps(st["stops"]))
        + rolled
        + paired
        + (
            "; conversation id(s) used twice, renamed: %s (the summary stays with the first; say so in the report)"
            % ", ".join("%s -> %s" % r for r in renamed)
            if renamed
            else ""
        )
        + ("; %s in the single-document layout: the next build converts it" % " and ".join(old) if old else "")
        + (
            "; %d block document(s) no current names, left alone" % sum(map(len, strays.values()))
            if any(strays.values())
            else ""
        )
        + (
            ""
            if base == last
            else "; #%d-#%d are stored but not built yet: the next RUN must include %s"
            % (
                base + 1,
                last,
                ", ".join(_chunk_names(base + 1, last, chunks, mt.get("chunkSize") or 82)),
            )
        )
        + (
            "; #%d-#%d are saved but not counted in meta/chat yet: the next paste repairs them (REPAIRED)"
            % (last + 1, stored)
            if ahead
            else ""
        )
    )


def build(work, run, specp):
    global TZ
    sp = _load(specp)
    st = _load(work + "/state.json")
    _same_chat(st, "WORK")
    base = st["base"]
    TZ = st.get("tz") or TZ
    lay = _layout(work)
    ms, starts = [], set()
    for f in sorted(glob.glob(_in(run, "chunks") + "/*.json")):
        ch = _load(f)
        ch["msgs"] = [_clean(m) for m in ch["msgs"]]  # B104
        ms += ch["msgs"]
        if ch["msgs"]:
            starts.add(ch.get("start", ch["msgs"][0]["i"]))
    al = _load(work + "/all.json")
    byi = {m["i"]: m for m in al}
    assert (al[-1]["i"] if al else -1) == base == len(al) - 1, (len(al), base)
    rxnew = _rx_merge(al, byi, ms)  # B69: stored messages whose reactions the page updated since WORK read them
    new = sorted({m["i"]: m for m in ms if m["i"] > base}.values(), key=lambda m: m["i"])
    N = {m["i"]: m for m in new}
    if not new and ms:
        if os.path.exists(work + "/prev/state.json"):
            raise AssertionError(
                "RUN already built into WORK (WORK is at #%d, RUN ends at #%d). To build it again, run: catchup.py restore WORK"
                % (base, max(m["i"] for m in ms))
            )
        raise AssertionError(
            "nothing left to build: WORK already covers RUN (through #%d; another build did it). Write only the updates catchup.py versions TZ --added=0 --chrome=ID --helper=V prints (meta/chat {lastRefresh, coverage, versions}; an added chat: meta/chat-KEY {lastRefresh, coverage} and meta/chat {versions}) and refresh/status"
            % base
        )
    ids = [m["i"] for m in new]
    mt = _load(_in(run, "meta/chat.json"))
    _same_chat({"chat": mt.get("key")}, "RUN's meta/chat")
    if "pageVersion" in mt:  # B144 (#279): RUN's meta/chat is already loaded here (scan-args also flags a missing one)
        _say_required(_page_required(mt["pageVersion"]))
    hi = (ids[0] - 1) if ids else mt.get("lastI", base)
    if hi > base:  # messages after WORK's base that RUN doesn't carry (it may carry no chunks at all)
        need = _chunk_names(base + 1, hi, st.get("chunks"), mt.get("chunkSize") or 82)
        raise AssertionError(
            "RUN is missing #%d-#%d (stored, not built yet): fetch %s into RUN too" % (base + 1, hi, ", ".join(need))
        )
    assert ids, "nothing to build: meta/chat ends at #%d and WORK already covers it" % base
    assert ids and ids == list(range(base + 1, base + 1 + len(ids))), (
        "new messages must be #%d onward with no gaps" % (base + 1),
        ids,
    )
    bym = {m.get("m"): m["i"] for m in al + new if m.get("m")}
    t = _load(work + "/base/threading.json")
    s = _load(work + "/base/summary.json")
    listing = {c: _listing(run, c) for c in ("threading", "summary")}  # step 5's read of both whole collections
    _fresh(listing, lay)
    before = copy.deepcopy(t["links"])
    relinked = _relink(t, sp, byi, base)
    _newconvs(t, s, sp)
    homes = [d["conv"] for d in s["deals"]]
    _, dropped, touched = _move(t, s, sp, byi, base, before)  # before new messages join, so they can join the target
    _cross_warn(t, relinked)
    _not_dropped(sp, dropped)
    gained = _gained(s, homes, sp, st)
    C = {cv["id"]: cv for cv in t["convs"]}
    for k in ("bullets", "outcome", "key"):
        for cid in sp.get(k) or {}:
            assert cid in C, ("%s: unknown conv" % k, cid)
    joined = {}
    for cid, mem in sp["join"].items():
        assert cid in C, ("unknown conv", cid)
        for i in mem:
            assert i not in joined, ("joined twice", i)
            joined[i] = cid
    assert sorted(joined) == ids, ("unassigned or extra", sorted(set(ids) ^ set(joined)))
    for i in ids:
        cv = C[joined[i]]
        m = N[i]
        prev = [x for x in cv["members"] if x < i]
        LS = sp.get("links", {})
        L = LS.get(str(i))
        unfound = False
        if L:
            assert len(L) == 2 and L[1] in LINK_TYPES, ("link type must be one of %s" % "/".join(LINK_TYPES), i, L)
        if not L and not (str(i) in LS and L is None):  # "i": null in links = deliberately no link (a new topic)
            if m.get("pi") is not None:
                L = [m["pi"], "rq" if m.get("pq") else "r"]  # pi can be 0
            elif m.get("pmid") and m["pmid"] in bym:
                L = [bym[m["pmid"]], "rq" if m.get("pq") else "r"]
            elif m.get("r"):
                pr, k, doubt = resolve(m, al + new)
                if pr is not None:
                    L = [pr, k]
                    print(
                        "CHECK photo-reply guess"
                        if k == "rg"
                        else ("CHECK quote match (%s)" % doubt if doubt else "matched by quote"),
                        i,
                        "->",
                        pr,
                    )
                else:
                    print("WARN reply parent not found", i, '- left unlinked; set "links" by hand if you know it')
                    unfound = True
            elif m.get("perr") == "noreplyline":
                # helper 2.0: a Messenger reply whose "X replied to Y" line couldn't be read: who it answers is unknown
                print(
                    "CHECK reply with no readable reply line",
                    i,
                    '- a Messenger reply, left unlinked; read it in context and set "links"',
                )
                unfound = True
            if not L and prev and not unfound:  # a reply whose parent wasn't found is not guessed as an answer
                p = max(prev)
                P = byi.get(p) or N.get(p)
                if _min(m) - _min(P) <= 180:
                    L = [p, "c" if P["f"] == m["f"] else "i"]
                    print(
                        "GUESS %d -> %d %s | %s: %s  <=  %s: %s"
                        % (i, p, L[1], m["f"][:12], _short(m), P["f"][:12], _short(P))
                    )
                else:
                    print("ROOT %d (over 3 h since the conversation's previous message) | %s" % (i, _short(m)))
        cv["members"].append(i)
        cv["members"].sort()
        if str(i) in LS and LS[str(i)] is None:
            _root(t, i, True)  # B139: a new topic on purpose, so the page shows no "Just before" over it
        if L:
            t["links"][str(i)] = L
            pc = joined.get(L[0]) or next((c["id"] for c in t["convs"] if L[0] in c["members"]), None)
            if pc and pc != joined[i]:
                print(
                    'WARN link %d -> %d crosses conversations (%s -> %s); the page shows %d as a new thread. Join them, or set "links"%s'
                    % (i, L[0], joined[i], pc, i, "" if prev else _opens(i, L[0], joined[i]))
                )
        elif not prev and not unfound and str(i) not in LS and (byi.get(i - 1) or N.get(i - 1)):
            pc = joined.get(i - 1) or next((c["id"] for c in t["convs"] if i - 1 in c["members"]), None)
            if pc and pc != joined[i]:
                _near_warn(i, m, byi.get(i - 1) or N.get(i - 1), joined[i], pc)
    t["to"] = ids[-1]
    _note(t)
    seen = collections.Counter(x for cv in t["convs"] for x in cv["members"])
    lo = min(min(cv["members"]) for cv in t["convs"] if cv["members"])
    for i in range(lo, ids[-1] + 1):
        assert seen[i] == 1, ("message in %d conversations" % seen[i], i)
    for k, v in t["links"].items():
        assert v[0] < int(k), ("link must point back", k, v)
    _sections(sp, C)
    SC = {c["id"]: c for c in s["convs"]}
    for cid in set(sp.get("bullets", {})) | set(sp.get("outcome", {})) | set(sp.get("key", {})) | set(joined.values()):
        if cid in C and cid not in SC:  # its summary was dropped by a session before v1.17: start it again
            SC[cid] = {"id": cid, "tag": "", "synopsis": [], "outcome": "", "key": []}
            s["convs"].append(SC[cid])
    _add_bullets(sp, s, C)
    for cid, o in sp.get("outcome", {}).items():
        assert len(o.split()) <= 12, ("outcome over 12 words", o)
        SC[cid]["outcome"] = o
    for cid, k in sp.get("key", {}).items():
        SC[cid]["key"] = k
    pool = {m["i"]: m for m in al + new}
    cmem = lambda cid: set(C[cid]["members"]) if cid in C else set()
    for d in sp.get("deals", []):
        assert d.get("conv") in C, ("deal conv missing", d.get("conv"))
        assert d.get("refs") and all(r in cmem(d["conv"]) for r in d["refs"]), (
            "deal refs must be messages in its conversation (the page hides a deal without them)",
            d,
        )
    for x in sp.get("mentions", []):
        for r in x.get("refs", []):
            k = r[0] if isinstance(r, list) else r
            assert k in pool and pool[k]["f"] != "You", (
                "mention ref must be a stored message by someone else",
                k,
                x.get("note"),
            )
        if "answered" in x:
            assert x["answered"] == "nothing asked", (
                'a spec mention\'s "answered" may only be "nothing asked" '
                "(build settles replies, later messages and reactions itself)"
            )
            print("SETTLED %d nothing asked (your call: list it in the report)" % max(_cited(x) or [0]))
    open_asks = {o["ask"] for o in s["open"]}
    for k in sp.get("closeOpen", []):
        assert k in open_asks, "closeOpen: no open question asks at #%s" % k
    for o in sp.get("open", []):
        assert o["ask"] not in open_asks or o["ask"] in sp.get("closeOpen", []), ("already open", o["ask"])
    s["deals"] += sp.get("deals", [])
    _deal_edits(sp, s, C, pool, gained)
    s["open"] = sp.get("open", []) + [o for o in s["open"] if o["ask"] not in sp.get("closeOpen", [])]
    s["answered"] = sp.get("answered", []) + s["answered"]
    s["mentions"] = sp.get("mentions", []) + s["mentions"]
    _settle(sp, s)
    settled = _auto_settle(t, s, pool)
    s["toI"] = ids[-1]
    _rx_hints(rxnew, s, pool)
    cm = _check_summary(t, s, pool)
    if trade_topic(mt.get("topic"), mt.get("threadName")):  # a buy/sell chat: flag short claims for Claude (F19)
        _flag_reactions(ids, pool, s["deals"], t["links"])
    if not mt.get("topic"):
        print("NOTE meta/chat has no topic: set it once (references/writing-the-build.md › The chat's topic)")
    last = {c: max(m) for c, m in cm.items() if m}
    s["convs"].sort(key=lambda c: -last.get(c["id"], 0))
    a = mt["anchorMids"]
    assert mt["lastI"] == ids[-1] and a[-1] == new[-1]["m"], "meta/chat not updated by import"
    ts = _ts()
    t["builtAt"] = ts
    s["generatedAt"] = ts
    _stamp(t, s)
    scur = listing["summary"]["current"]
    docs = layout_docs(t, s, scur.get("activeFrom", 0) if scur.get("layout") == 2 else 0)
    _roundtrip(docs, t, s)
    summed = _sum_spec(sp, pool, run, docs, listing)  # daySummaries/d<day> documents join docs (first batch, F29)
    reported = _report_spec(sp, pool, ids, base, run, docs, listing)  # and reports/d<day> (F27)
    captioned = _caption_spec(sp, pool, run, docs, listing)  # and captions/b<start> (R13)
    # _plan fails here, before anything is written, if a document is too big
    batches, cleanup = _plan(docs, listing)
    told = _write_out(run + "/out", docs, batches, cleanup, {"threading": t, "summary": s}, _pins(docs, listing))
    _snapshot(work)
    _dump(t, work + "/base/threading.json")
    _dump(s, work + "/base/summary.json")
    _dump(al + new, work + "/all.json")
    _dump(_record(lay, docs), work + "/base/layout.json")
    chunks = st.get("chunks")  # a WORK from before 1.17.1 has none; a partial list would name the wrong chunk
    st = {"base": ids[-1], "stops": a[::-1], "tz": TZ}
    if CHAT:
        st["chat"] = CHAT
    if chunks is not None:
        st["chunks"] = sorted(set(chunks) | starts)
    _dump(st, work + "/state.json")
    print(
        "build ok: #%d-#%d | %s | %s | %s | %s | next STOPS=%s%s"
        % (
            ids[0],
            ids[-1],
            dict(collections.Counter(joined.values())),
            summed,
            reported,
            captioned,
            json.dumps(st["stops"]),
            ", %d mention(s) settled" % settled if settled else "",
        )
    )
    print("write: " + told)


# Day summaries (F29): one fuller summary per day, for the page's By day tab, Ask's day lines and "Copy for chat". One
# document per day, daySummaries/d<YYYY-MM-DD> {day, fromI, toI, n, at, full, fullToI?, final, sections:[{h,
# bullets:[{t, refs}]}], open:[{t, refs}]}: topic sections with bullets citing that day's messages, then what's still
# open. No word caps: a day is as long as it needs, within a document's size (DOC_LIMIT). The day in progress is updated
# at each refresh that builds, from its summary so far and only the messages after its toI; once the day has ended, it
# gets one rewrite from all its messages (full, through fullToI), final when a later day was already stored then, and a
# final day is never written again. A day that ended by the clock in meta/chat.tz while the browser still dates new
# messages with it keeps getting them as updates, and is rewritten once more, as final, once a later day is stored.
# They replace the per-day digests (F16, digests/m<YYYY-MM>), which refreshes no longer write: the page still reads the
# old ones for days without a summary.

DAY_QUERY = 5  # step 5 queries the newest 5 documents by day of each per-day collection (daySummaries, reports)
DAY_DUE_MAX = 3  # days one refresh writes (oldest first); the next refresh carries on
BACKFILL_DAYS = 5  # finished days per backfill batch (newest first) ...
BACKFILL_MSGS = 2000  # ... and no more messages than this in one batch (one day at least)
DAY_RE = re.compile(r"^\d{4}-\d\d-\d\d$")
DAY_ID = re.compile(r"^d(\d{4}-\d\d-\d\d)$")  # a per-day document's id (daySummaries, reports)
PAGE = 1000  # the most documents one ArtifactData list returns; a whole collection is read a page at a time
WHOLE = ".all"  # the empty file that says a per-day folder holds the whole collection: every page was listed
LIMIT = ".limit"  # a file holding the limit of a larger query of the newest documents (a number); none: DAY_QUERY
CONTROL_RE = re.compile("[\x00-\x1f\x7f-\x9f\u2028\u2029]")  # one bullet is one line on the page and in Ask's prompt
NOW = None  # tests: an aware datetime standing in for the clock


def _today():  # the date in the chat's time zone (meta/chat.tz), or None when this Python can't tell
    now = NOW or datetime.datetime.now(datetime.timezone.utc)
    try:
        import zoneinfo

        return now.astimezone(zoneinfo.ZoneInfo(TZ)).date().isoformat()
    except Exception:  # no tz database (or an unknown zone): the machine's clock may be in any zone, so don't guess
        return None


def _days(msgs):
    """{day: [i, ...]}: a message's day is its date label `d`, as the helper read it in the browser's time zone. A day
    never goes back: a message without a label, or dated before the message before it (the browser's zone changed
    between captures), belongs to that message's day, as on the page. So every day is one run of numbers."""
    out, prev = {}, None
    for m in sorted(msgs, key=lambda m: m["i"]):
        d = max(m.get("d") or "", prev or "") or None
        prev = d
        if d:
            out.setdefault(d, []).append(m["i"])
    return out


def _finished_before(days):
    """Every day before this one has finished: a later day is stored, or it's before today in meta/chat.tz. Without a
    tz database only the first counts."""
    t = _today()
    return max(list(days) + ([t] if t else []))


def _per_day(run, coll, how, whole=False, mapped=True):
    """A per-day collection read into RUN/<coll>/ (out_dir files named d<YYYY-MM-DD>.json): {day: document}. how: how
    the folder gets there, for the message when it's missing. whole: it must be the whole collection, listed a page at a
    time until a page came back with no next_cursor, which the WHOLE file says: a list stops at PAGE documents, and a
    day missing from a cut-off listing looks like a day with none. mapped: RUN holds the chat's own names (--chat)."""
    d = _in(run, coll) if mapped else os.path.join(run, coll)
    assert os.path.isdir(d), (
        "%s has no %s/ folder: %s. If the collection is empty and that leaves no folder, create an empty %s folder"
        % (run, coll, how, d)
    )
    assert not whole or os.path.exists(os.path.join(d, WHOLE)), (
        "%s isn't marked as the whole %s collection: list it into %s a page at a time (query limit %d, then each "
        "result's next_cursor as query.cursor) until a page has no next_cursor, then create an empty file %s "
        "(references/day-summaries.md › Backfill)" % (d, coll, run, PAGE, os.path.join(d, WHOLE))
    )
    out = {}
    for k, v in _docs(d).items():
        m = DAY_ID.match(k)
        if m and isinstance(v, dict):
            out[m.group(1)] = v
    return out


def _query_reach(run, coll, listed):
    """The oldest day a query of the newest documents certainly reached, or None when it holds the whole collection:
    a WHOLE listing, or fewer documents than the query's limit (LIMIT, else DAY_QUERY) came back. A day older than
    this may have a document the query didn't return."""
    d = _in(run, coll)
    if os.path.exists(os.path.join(d, WHOLE)):
        return None
    lim = DAY_QUERY
    if os.path.exists(os.path.join(d, LIMIT)):
        with open(os.path.join(d, LIMIT), encoding="utf-8") as fh:
            txt = fh.read().strip()
        assert re.fullmatch(r"[1-9]\d{0,3}", txt), "%s holds %r: the query's limit, a number" % (
            os.path.join(d, LIMIT),
            txt,
        )
        lim = int(txt)
    return min(listed) if listed and len(listed) >= lim else None


def _sum_listing(run, whole=False):  # RUN's daySummaries: step 5's query of the newest, or the backfill's whole list
    return _per_day(
        run,
        "daySummaries",
        "query the daySummaries collection into it (newest %d by day; the backfill lists all of it; "
        "references/day-summaries.md)" % DAY_QUERY,
        whole,
    )


def _sum_needs(e, ids, fin, later):
    """What a day's summary needs: "final" (a rewrite from all the day's messages, now that it has ended), "update"
    (messages stored after it: fold them into its summary so far), "new" (the day in progress has none yet) or None. A
    final summary stays. A day that has ended is rewritten once (`full`, through `fullToI`); if the browser still dates
    new messages with it (meta/chat.tz ahead of the browser's zone), they come as updates, and once a later day is
    stored it's rewritten once more, as final. So a day is rewritten twice at most, and never misses a message."""
    if not isinstance(e, dict) or not isinstance(e.get("toI"), int):
        return "final" if fin else "new"
    if e.get("final"):
        return None
    last = max(ids)
    if fin:
        fto = (e["fullToI"] if isinstance(e.get("fullToI"), int) else e["toI"]) if e.get("full") else None
        if fto is None or later and last > fto:
            return "final"
    return "update" if last > e["toI"] else None


def _with_digest(run):  # the days an older digest covers (digests/m<YYYY-MM>, F16), when RUN holds `list digests`
    d = _in(run, "digests")
    if not os.path.isdir(d):
        return set()
    return {day for v in _docs(d).values() if isinstance(v, dict) for day in (v.get("days") or {})}


def _sum_due(msgs, have, backfill=False, most=None, digested=frozenset()):
    """[(day, what it needs)], how many more are due after them, and every stored day. A refresh: the days after the
    newest summary, and any summarized day that needs writing again, oldest first, DAY_DUE_MAX at most. With no summary
    yet (the first refresh after the update), the newest day and the newest finished day, unless an older digest covers
    that one (digested): the day that ended just before the update gets its summary too. A backfill: finished days that
    need their final summary, newest first, up to BACKFILL_DAYS days (or `most`) and BACKFILL_MSGS messages (one day at
    least)."""
    days = _days(msgs)
    edge, last = _finished_before(days), max(days, default="")
    need = {}
    for d in sorted(days):
        k = _sum_needs(have.get(d), days[d], d < edge, d < last)
        if k:
            need[d] = k
    if backfill:
        fin = [d for d in sorted(need) if d < edge and need[d] == "final"]
        out, n = [], 0
        for d in reversed(fin):
            if out and (len(out) >= (most or BACKFILL_DAYS) or n + len(days[d]) > BACKFILL_MSGS):
                break
            out.append(d)
            n += len(days[d])
        return [(d, need[d]) for d in out], len(fin) - len(out), days
    newest = max(have, default=None)
    ended = max((d for d in days if d < edge), default=None)
    first = {last} | ({ended} if ended and ended not in digested else set())
    scope = [d for d in sorted(need) if d in have or (d > newest if newest else d in first)]
    cap = most or DAY_DUE_MAX
    return [(d, need[d]) for d in scope[:cap]], max(0, len(scope) - cap), days


def _day_line(m):  # one message as Claude reads it to write a day's summary
    s = "#%d [%s] %s" % (m["i"], m.get("t") or "", m.get("f") or "?")
    if m.get("r"):
        s += " (replying to %s%s)" % (m["r"], ': "%s"' % m["q"][:60] if m.get("q") else "")
    s += ": " + (m.get("b") or "").replace("\n", " ")
    return s + (" [photo]" if m.get("p") else "") + (" [link]" if m.get("a") else "")


def _pool(work, run):  # WORK's messages and this run's import (stored, not built yet)
    msgs = {m["i"]: m for m in _load(work + "/all.json")}
    for f in sorted(glob.glob(_in(run, "chunks") + "/*.json")):
        for m in _chunk_msgs(f):
            msgs.setdefault(m["i"], m)
    return msgs


def _bullet(b):  # [text, [refs]] (as conversation bullets) or {t, refs} -> (text, refs)
    if isinstance(b, dict):
        return b.get("t"), b.get("refs")
    return (b[0], b[1]) if isinstance(b, list) and len(b) == 2 else (None, None)


def _sum_item(day, where, b, dayof, ids):
    """One bullet of a day's summary, checked: one line of plain text citing at least one stored message of that day."""
    t, refs = _bullet(b)
    assert isinstance(t, str) and t.strip(), "daySummaries %s %s: each bullet is [text, [refs]]: %r" % (day, where, b)
    assert not CONTROL_RE.search(t), (
        "daySummaries %s %s: a bullet is one line of plain text (no line breaks or control characters): %r"
        % (day, where, t)
    )
    assert isinstance(refs, list) and refs and all(isinstance(r, int) and not isinstance(r, bool) for r in refs), (
        "daySummaries %s %s: each bullet cites at least one message number" % (day, where),
        t,
        refs,
    )
    bad = [r for r in refs if dayof.get(r) != day]
    assert not bad, "daySummaries %s %s: %s %s not a stored message from that day (#%d-#%d): %r" % (
        day,
        where,
        ", ".join("#%d" % r for r in bad),
        "is" if len(bad) == 1 else "are",
        ids[0],
        ids[-1],
        t,
    )
    return {"t": t.strip(), "refs": list(dict.fromkeys(refs))}


def _sum_entries(sd, pool, have, oldest=None, refresh=True):
    """The spec's `daySummaries` ({"YYYY-MM-DD": {"sections": [{"h", "bullets": [[text, [refs]], ...]}], "open":
    [[text, [refs]], ...]}}), checked: {day: the document to write}. have: the listed summaries; oldest: the oldest day
    a query of the newest DAY_QUERY reached (None: the whole collection is listed). The backfill (refresh=False) takes
    only days that have ended."""
    assert isinstance(sd, dict) and sd, (
        'daySummaries: {"YYYY-MM-DD": {"sections": [{"h": "heading", "bullets": [["text", [refs]], ...]}], "open": '
        "[...]}}, one key per day"
    )
    days = _days(pool.values())
    dayof = {i: d for d, ids in days.items() for i in ids}
    edge, last = _finished_before(days), max(days, default="")
    at = _now_iso()
    out = {}
    for day in sorted(sd):
        try:
            real = bool(DAY_RE.match(day)) and datetime.date.fromisoformat(day).isoformat() == day
        except ValueError:
            real = False
        assert real, "daySummaries: %r is not a day (YYYY-MM-DD)" % day
        assert day in days, "daySummaries %s: no stored message has that date" % day
        assert not (oldest and day < oldest and day not in have), (
            "RUN/daySummaries holds %d summaries, all after %s: query the daySummaries collection again with limit 30 "
            "into RUN and write 30 into RUN/daySummaries/%s (references/day-summaries.md)" % (len(have), day, LIMIT)
        )
        ids, fin, later, e = days[day], day < edge, day < last, have.get(day)
        assert refresh or fin, (
            "daySummaries %s: that day hasn't finished in %s (meta/chat.tz) and no later day is stored: the day in "
            "progress is a refresh's" % (day, TZ)
        )
        assert not (isinstance(e, dict) and e.get("final")), (
            "daySummaries %s: its summary (through #%s) is final and never written again: drop it from the spec"
            % (day, e.get("toI"))
        )
        kind = _sum_needs(e, ids, fin, later)
        assert kind, (
            "daySummaries %s: its summary (through #%s) stays: no message was stored after it: drop it from the spec"
            % (
                day,
                e.get("toI"),
            )
        )
        assert refresh or kind == "final", (
            "daySummaries %s: its summary needs only the messages stored after #%s, which is a refresh's update"
            % (day, e.get("toI"))
        )
        x = sd[day]
        assert isinstance(x, dict), (
            'daySummaries %s: {"sections": [{"h": "heading", "bullets": [["text", [refs]], ...]}], "open": [...]}' % day
        )
        extra = sorted(set(x) - {"sections", "open"})
        assert not extra, 'daySummaries %s: unknown key %s (only "sections" and "open")' % (day, ", ".join(extra))
        secs = x.get("sections")
        assert isinstance(secs, list) and secs, (
            'daySummaries %s: "sections" is a list of at least one {"h": "heading", "bullets": [...]}' % day
        )
        sections = []
        for k, s in enumerate(secs):
            assert isinstance(s, dict) and set(s) <= {"h", "bullets"}, (
                'daySummaries %s section %d: {"h": "heading", "bullets": [["text", [refs]], ...]}' % (day, k + 1)
            )
            h = s.get("h")
            assert isinstance(h, str) and h.strip() and not CONTROL_RE.search(h), (
                "daySummaries %s section %d: a heading is one line of plain text: %r" % (day, k + 1, h)
            )
            bs = s.get("bullets")
            assert isinstance(bs, list) and bs, 'daySummaries %s "%s": at least one bullet' % (day, h.strip())
            where = '"%s"' % h.strip()
            sections.append({"h": h.strip(), "bullets": [_sum_item(day, where, b, dayof, ids) for b in bs]})
        op = x.get("open", [])
        assert isinstance(op, list), (
            'daySummaries %s: "open" is a list of [text, [refs]] ([] when nothing is open)' % day
        )
        doc = {"day": day, "fromI": ids[0], "toI": ids[-1], "n": len(ids), "at": at}
        if kind == "final":  # rewritten from all its messages; final when a later day was already stored
            doc.update(full=True, fullToI=ids[-1], final=later)
        elif fin:  # an update to a day that has ended by the clock: its rewrite stays on record
            doc.update(full=True, fullToI=e["fullToI"] if isinstance(e.get("fullToI"), int) else e["toI"], final=False)
        else:
            doc.update(full=False, final=False)
        doc.update(sections=sections, open=[_sum_item(day, "Still open", b, dayof, ids) for b in op])
        out[day] = doc
    return out


def _sum_finalize(listed, pool, entries):
    """{day: its listed summary marked final}: days rewritten after they ended (full) before a later day was stored,
    with no message stored after that rewrite, now that a later day is stored. Nothing to rewrite, so the summary stays
    as written and only `final` changes; it's never written again. Days the spec writes are left to it."""
    days = _days(pool.values())
    last = max(days, default="")
    out = {}
    for d, e in sorted(listed.items()):
        if d in entries or d not in days or not isinstance(e, dict) or e.get("final") or not e.get("full"):
            continue
        fto = e["fullToI"] if isinstance(e.get("fullToI"), int) else e.get("toI")
        if d < last and isinstance(e.get("toI"), int) and e["toI"] == fto == days[d][-1]:
            out[d] = dict(copy.deepcopy(e), final=True, fullToI=fto)
    return out


def _sum_said(entries):  # "2026-11-21 final, 2026-11-22 in progress (#6205)"
    def said(e):
        if e["final"]:
            return "final"
        if e["full"]:
            return "rewritten after it ended" if e["fullToI"] == e["toI"] else "updated after it ended (#%d)" % e["toI"]
        return "in progress (#%d)" % e["toI"]

    return ", ".join("%s %s" % (d, said(e)) for d, e in sorted(entries.items()))


def _sum_spec(sp, pool, run, docs, listing):
    """A build's `daySummaries`: checked, their documents added to docs and listing. -> a line on what it wrote and
    what's still due."""
    assert "digests" not in sp, (
        "digests: refreshes no longer write per-day digests (v1.32.0): put the day's summary in daySummaries instead "
        "(catchup.py days, references/day-summaries.md)"
    )
    if not sp.get("daySummaries") and not os.path.isdir(_in(run, "daySummaries")):
        return (
            "0 day summaries; RUN has no daySummaries/ folder, so what's due is unknown (step 5 queries daySummaries)"
        )
    listed = _sum_listing(run)
    oldest = _query_reach(run, "daySummaries", listed)
    entries = _sum_entries(sp["daySummaries"], pool, listed, oldest) if sp.get("daySummaries") else {}
    done = _sum_finalize(listed, pool, entries)
    if entries or done:
        docs.update({"daySummaries/d" + d: e for d, e in dict(entries, **done).items()})
        listing["daySummaries"] = {"d" + k: v for k, v in listed.items()}
    todo, more, _ = _sum_due(pool.values(), dict(listed, **entries, **done), digested=_with_digest(run))
    n = len(entries)
    said = "%d day summar%s%s" % (n, "y" if n == 1 else "ies", " (%s)" % _sum_said(entries) if n else "")
    if done:
        said += "; marked final, as rewritten: %s" % ", ".join(sorted(done))
    if not todo:
        return said
    return "%s; still due: %s%s (catchup.py days, references/day-summaries.md)" % (
        said,
        ", ".join("%s (%s)" % x for x in todo),
        " and %d more" % more if more else "",
    )


def _sum_spec_form(e):  # a stored summary as the spec writes it, for Claude to edit
    items = lambda xs: [[x.get("t"), x.get("refs")] for x in xs or [] if isinstance(x, dict)]
    secs = [s for s in e.get("sections") or [] if isinstance(s, dict)]
    return {
        "sections": [{"h": s.get("h"), "bullets": items(s.get("bullets"))} for s in secs],
        "open": items(e.get("open")),
    }


def days_cmd(work, run, backfill=False, most=None):
    """`catchup.py days WORK RUN [--backfill] [--max=N]`: the day summaries to write, each day's file in
    RUN/out/days/<day>.txt: its summary so far and the messages after it (the day in progress), or all its messages."""
    global TZ
    _same_chat(_load(work + "/state.json"), "WORK")
    TZ = _load(work + "/state.json").get("tz") or TZ
    pool = _pool(work, run)
    have = _sum_listing(run, whole=backfill)
    todo, more, days = _sum_due(pool.values(), have, backfill, most, _with_digest(run))
    out = os.path.join(run, "out", "days")
    shutil.rmtree(out, ignore_errors=True)
    os.makedirs(out, exist_ok=True)
    for d, kind in todo:
        ids, e = days[d], have.get(d)
        if kind == "update":
            read = [i for i in ids if i > e["toI"]]
            head = (
                "%s: UPDATE (%s). Its summary so far covers #%d-#%d. Fold in the %d new message%s "
                "below (#%d-#%d): add to its sections or start new ones, close what's no longer open, and write the "
                "whole summary in the spec's daySummaries (references/day-summaries.md).\nSUMMARY SO FAR (as the spec "
                "writes it):\n%s\nNEW MESSAGES:\n"
                % (
                    d,
                    "it has ended in meta/chat.tz, but messages still carry its date"
                    if e.get("full")
                    else "the day in progress",
                    e.get("fromI", ids[0]),
                    e["toI"],
                    len(read),
                    "" if len(read) == 1 else "s",
                    read[0],
                    read[-1],
                    json.dumps(_sum_spec_form(e), ensure_ascii=False, indent=1),
                )
            )
        else:
            read = ids
            head = (
                "%s: %s. Write its summary from all %d message%s below (#%d-#%d)%s, in the spec's daySummaries (references/day-summaries.md).\n"
                % (
                    d,
                    "FINAL (the day has ended)" if kind == "final" else "NEW (the day in progress)",
                    len(ids),
                    "" if len(ids) == 1 else "s",
                    ids[0],
                    ids[-1],
                    "; it replaces the summary so far, as one piece" if e else "",
                )
            )
        p = os.path.join(out, d + ".txt")
        with open(p, "w", encoding="utf-8") as fh:
            fh.write(head + "\n".join(_day_line(pool[i]) for i in read) + "\n")
        print(
            "DAY %s %s #%d-#%d (%d message%s to read): %s"
            % (d, kind.upper(), read[0], read[-1], len(read), "" if len(read) == 1 else "s", p)
        )
    if backfill:
        left = "; %d more day%s without a final summary after these" % (more, "" if more == 1 else "s")
        left = left if todo else "; every finished day has its final summary: the backfill is complete"
    else:
        left = "; %d more due: the next refresh carries on" % more if more else ""
    print("days ok: %d day%s to write%s" % (len(todo), "" if len(todo) == 1 else "s", left))


def day_summaries_cmd(work, run, specp):
    """`catchup.py day-summaries WORK RUN SPEC`: write only day summaries (the backfill). SPEC is {"daySummaries":
    {...}}, days that have ended. RUN holds the whole `list daySummaries`. Saves the documents it replaces, and which
    days the listing held, in RUN/out/backup/ first; WORK doesn't move."""
    global TZ
    sp = _load(specp)
    assert set(sp) == {
        "daySummaries"
    }, 'day-summaries SPEC takes only "daySummaries" (a refresh puts them in the build spec)'
    _same_chat(_load(work + "/state.json"), "WORK")
    TZ = _load(work + "/state.json").get("tz") or TZ
    pool = _pool(work, run)
    listed = _sum_listing(run, whole=True)
    entries = _sum_entries(sp["daySummaries"], pool, listed, None, refresh=False)
    entries.update(_sum_finalize(listed, pool, entries))
    docs = {"daySummaries/d" + d: e for d, e in entries.items()}
    listing = {"daySummaries": {"d" + k: v for k, v in listed.items()}}
    batches, cleanup = _plan(docs, listing)  # fails here, before anything is written, if a document is too big
    out = os.path.join(run, "out")
    shutil.rmtree(os.path.join(out, "backup"), ignore_errors=True)
    replaced = [d for d in sorted(entries) if d in listed]
    for d in replaced:
        _dump(listed[d], os.path.join(out, "backup", "daySummaries", "d" + d + ".json"))
    rec = {
        "had": {d: _hash(v) for d, v in sorted(listed.items())},
        "final": sorted(d for d, v in listed.items() if v.get("final")),
        "wrote": sorted(entries),
    }
    _dump(rec, os.path.join(out, "backup", "days.json"))
    told = _write_out(out, docs, batches, cleanup, {}, _pins(docs, listing))
    print(
        "day-summaries ok: %d day%s (%s); backup of %d replaced summar%s in %s"
        % (
            len(entries),
            "" if len(entries) == 1 else "s",
            _sum_said(entries),
            len(replaced),
            "y" if len(replaced) == 1 else "ies",
            os.path.join(out, "backup"),
        )
    )
    print("write: " + told)


def _sum_later(old, new):
    """new is old, or a refresh's later write of the same day: it reaches further (toI) with its rewrite no shorter
    (fullToI), or it marked the same summary final. Anything else lost content or went backwards."""
    if not isinstance(new, dict) or not isinstance(old, dict):
        return False
    if new == old:
        return True
    if new.get("day") != old.get("day") or not isinstance(new.get("toI"), int) or not isinstance(old.get("toI"), int):
        return False
    fto = lambda e: e["fullToI"] if isinstance(e.get("fullToI"), int) else -1
    if new["toI"] > old["toI"] and fto(new) >= fto(old):
        return True
    same = {k: v for k, v in new.items() if k != "final"} == {k: v for k, v in old.items() if k != "final"}
    return same and bool(new.get("final")) and not old.get("final")


def check_day_summaries(work, run, after):
    """`catchup.py check-day-summaries WORK RUN AFTER`: after a day-summaries write, AFTER = a fresh `list
    daySummaries`. Every day the listing held is still there (a final one unchanged; a refresh may have updated
    another), and every day written is there as written (or made final since by a refresh)."""
    global TZ
    _same_chat(_load(work + "/state.json"), "WORK")
    TZ = _load(work + "/state.json").get("tz") or TZ
    out = os.path.join(run, "out")
    assert os.path.exists(out + "/backup/days.json"), "RUN/out has no backup: run catchup.py day-summaries first"
    rec = _load(out + "/backup/days.json")
    now = _sum_listing(after, whole=True)
    wrote = _per_day(out, "daySummaries", "run catchup.py day-summaries first", mapped=False)
    lost = [
        d
        for d, h in sorted(rec["had"].items())
        if d not in rec["wrote"] and (d not in now or (d in rec["final"] and _hash(now[d]) != h))
    ]
    bad = [d for d in rec["wrote"] if not _sum_later(wrote.get(d), now.get(d))]
    assert not lost and not bad, (
        "check-day-summaries: %s. Write nothing more, and tell the user (references/day-summaries.md › Backfill)"
        % "; ".join(
            x
            for x in (
                "changed or missing since the backup: %s" % ", ".join(lost) if lost else "",
                "not as written: %s" % ", ".join(bad) if bad else "",
            )
            if x
        )
    )
    todo, more, _ = _sum_due(_pool(work, after).values(), now, True)
    left = len(todo) + more
    print(
        "check ok: %d day%s written, %d kept; %d finished day%s still without a final summary%s"
        % (
            len(rec["wrote"]),
            "" if len(rec["wrote"]) == 1 else "s",
            len([d for d in rec["had"] if d not in rec["wrote"]]),
            left,
            "" if left == 1 else "s",
            "" if todo else ": the backfill is complete",
        )
    )


# Each refresh's report (F27): the bullets of the report a refresh gives in chat, saved on the page under the day of
# the messages they cite, for the By day tab.
# One document per day, reports/d<YYYY-MM-DD> {day, runs:[{at, fromI, toI, n, bullets:[{t, refs}]}], dropped?}, runs
# in message order. A build that spans midnight adds a run to each day its messages cover: that day's messages, and
# the bullets citing them with only those refs. Claude writes the bullets once, in the build spec; the counts, the
# split and the merge are done here, checked before anything is written. A run's messages are never in two runs of a
# day: a rebuild of the same messages (after a refused or partly applied write) replaces its run. With the caps below
# a run is at most about 3.5 KB; a day keeps its newest REPORT_RUNS runs within REPORT_DOC bytes, and counts the ones
# that left in `dropped`.

REPORT_BULLETS = 8  # bullets per run: a handful, as in the chat report
REPORT_WORDS = 25
REPORT_BYTES = 300  # UTF-8 bytes of one bullet's text
REPORT_REFS = 10  # messages one bullet cites
REPORT_RUNS = 40  # runs a day keeps (hourly refreshes make about 17) ...
REPORT_DOC = 128 * 1024  # ... within this many bytes, well inside a document's 256 KiB


def _now_iso():  # the run's time, as the page reads it ("2026-11-21T17:04:00Z")
    now = NOW or datetime.datetime.now(datetime.timezone.utc)
    return now.astimezone(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _report_listing(run):  # step 5's query of the newest reports: {day: document}
    return _per_day(
        run, "reports", "query the reports collection into it (newest %d by day; references/reports.md)" % DAY_QUERY
    )


def _report_entries(sd, pool, ids):
    """The spec's `report` ([[text, [refs]], ...], or [] when nothing stands out), checked: {day: this run's entry},
    one per day of the run's messages (ids), each with that day's messages and the bullets citing them."""
    assert isinstance(sd, list) and len(sd) <= REPORT_BULLETS, (
        'report: a list of at most %d bullets, [["text", [refs]], ...] ([] when nothing stands out)' % REPORT_BULLETS
    )
    mine = set(ids)
    items = []
    for b in sd:
        t, refs = _bullet(b)
        assert isinstance(t, str) and t.strip(), "report: each bullet is [text, [refs]]: %r" % (b,)
        assert not CONTROL_RE.search(t), (
            "report: a bullet is one line of plain text (no line breaks or control characters): %r" % t
        )
        assert len(t.split()) <= REPORT_WORDS, ("report bullet over %d words" % REPORT_WORDS, t)
        assert len(t.encode("utf-8")) <= REPORT_BYTES, ("report bullet over %d bytes" % REPORT_BYTES, t)
        assert (
            isinstance(refs, list)
            and 1 <= len(refs) <= REPORT_REFS
            and all(isinstance(r, int) and not isinstance(r, bool) for r in refs)
        ), ("report: each bullet cites 1 to %d message numbers" % REPORT_REFS, t, refs)
        bad = [r for r in refs if r not in mine]
        assert not bad, (
            "report: %s %s not among the messages this build adds (#%d-#%d): cite this run's messages (an older one "
            "can be named in the text): %r"
            % (", ".join("#%d" % r for r in bad), "is" if len(bad) == 1 else "are", ids[0], ids[-1], t)
        )
        items.append((t.strip(), list(dict.fromkeys(refs))))
    at = _now_iso()
    out, placed = {}, set()
    for day, ds in _days(pool.values()).items():
        here = [i for i in ds if i in mine]
        if not here:
            continue
        on = set(here)
        bs = []
        for k, (t, refs) in enumerate(items):
            rs = [r for r in refs if r in on]
            if rs:
                bs.append({"t": t, "refs": rs})
                placed.add(k)
        out[day] = {"at": at, "fromI": here[0], "toI": here[-1], "n": len(here), "bullets": bs}
    lost = [items[k][0] for k in range(len(items)) if k not in placed]
    assert not lost, "report: %r cites only messages with no date (d): cite a dated message" % lost[0]
    return out


def _overlaps(x, e):  # an earlier run of the same messages (a rebuild after a refused or partly applied write)
    a, b = x.get("fromI"), x.get("toI")
    return isinstance(a, int) and isinstance(b, int) and a <= e["toI"] and e["fromI"] <= b


def _report_docs(entries, listed):
    """The day documents to write: each as the listing holds it (other fields kept), with this run's entry in place of
    any run of the same messages, in message order, within REPORT_RUNS and REPORT_DOC (the oldest runs leave first)."""
    docs = {}
    for day in sorted(entries):
        old = listed.get(day) if isinstance(listed.get(day), dict) else {}
        runs = [x for x in old.get("runs") or [] if isinstance(x, dict) and not _overlaps(x, entries[day])]
        runs.append(entries[day])
        runs.sort(key=lambda x: x.get("fromI") if isinstance(x.get("fromI"), int) else -1)
        dropped = old.get("dropped") if isinstance(old.get("dropped"), int) else 0
        doc = dict(copy.deepcopy(old), day=day, runs=runs)
        while len(doc["runs"]) > 1 and (len(doc["runs"]) > REPORT_RUNS or _size(doc) > REPORT_DOC):
            doc["runs"].pop(0)
            dropped += 1
            doc["dropped"] = dropped
        docs["reports/d" + day] = doc
    return docs


def _report_spec(sp, pool, ids, base, run, docs, listing):
    """A build's `report`: checked, split by day, its day documents added to docs and listing. -> a line on what it
    saved. Required when step 5 queried the reports (RUN/reports), except on the first build (setup reports it)."""
    if "report" not in sp:
        assert base < 0 or not os.path.isdir(_in(run, "reports")), (
            'report: add this run\'s report to the spec, [["text", [refs]], ...] citing the messages this build adds, '
            "or [] when nothing stands out (references/reports.md)"
        )
        return "no report saved" + ("" if base < 0 else " (RUN has no reports/ folder: step 5 queries reports)")
    listed = _report_listing(run)
    entries = _report_entries(sp["report"], pool, ids)
    days = sorted(entries)
    reach = _query_reach(run, "reports", listed)
    assert not (reach and days and reach > days[0]), (
        "RUN/reports holds %d reports, all after %s, the first day this build covers: query the reports collection "
        "again with limit 30 into RUN and write 30 into RUN/reports/%s (references/reports.md)"
        % (len(listed), days[0], LIMIT)
    )
    docs.update(_report_docs(entries, listed))
    listing["reports"] = {"d" + k: v for k, v in listed.items()}
    return "report: " + (
        ", ".join(
            "%s %s#%d-#%d, %d bullet%s"
            % (
                d,
                "(new) " if d not in listed else "",
                entries[d]["fromI"],
                entries[d]["toI"],
                len(entries[d]["bullets"]),
                "" if len(entries[d]["bullets"]) == 1 else "s",
            )
            for d in days
        )
        or "no dated messages, nothing saved"
    )


# Photo captions (R13): one line per stored photo, saying what it shows, written by Claude when it opens the photo, so
# the page's search finds what only a photo shows. One document per 500 messages, like photos/b<start>:
# captions/b<start> {start, byK:{"<i>":{"<k>":"caption"}}}. A build's `captions`, and `catchup.py captions` for older
# photos, merge slot by slot into the block as listed: other captions in it are never lost.

CAPTION_BLOCK = 500  # messages per captions document, as photos/b<start>
CAPTION_MAX = 200  # characters in one caption (aim for about 160)
CAPTION_BATCH = 50  # photos `catchup.py captions` lists per batch of the backfill
CAPTION_ID = re.compile(r"^b\d+$")


def _caption_listing(run):  # RUN's `list captions`: {doc id: document}
    assert os.path.isdir(_in(run, "captions")), (
        "%s has no captions/ folder: list the captions collection into it (list, limit 1000). If the collection is "
        "empty and the list leaves no folder, create an empty %s/captions folder (references/photos.md › Looking)"
        % (run, run)
    )
    return {k: v for k, v in _docs(_in(run, "captions")).items() if CAPTION_ID.match(k)}


def _caption_have(listed):  # the slots that already have a caption: {(i, k)}
    return {
        (int(i), int(k))
        for d in listed.values()
        for i, s in ((d or {}).get("byK") or {}).items()
        if isinstance(s, dict) and re.fullmatch(r"\d+", str(i))
        for k, c in s.items()
        if isinstance(c, str) and c.strip() and re.fullmatch(r"\d+", str(k))
    }


def _caption_entries(sc, why):
    """The spec's `captions` ({"<i>": {"<k>": "caption"}}), checked: -> {i: {k: caption}}, trimmed. why(i, k): None, or
    why that photo slot can't take a caption."""
    assert isinstance(sc, dict), 'captions: {"<i>": {"<k>": "caption"}}: message number, photo slot k, one line'
    out = {}
    for i, slots in sc.items():
        assert re.fullmatch(r"0|[1-9]\d*", i), "captions: %r is not a message number" % (i,)
        assert isinstance(slots, dict) and slots, (
            'captions #%s: {"<k>": "caption"}, one entry per photo slot k (0 for its first photo)' % i
        )
        for k, c in slots.items():
            assert re.fullmatch(r"0|[1-9]\d?", k), "captions #%s: %r is not a photo slot (0 to 99)" % (i, k)
            w = why(int(i), int(k))
            assert not w, "captions #%s/%s: %s" % (i, k, w)
            assert isinstance(c, str) and c.strip(), "captions #%s/%s: a caption is a non-empty string" % (i, k)
            c = c.strip()
            assert not re.search(r"[\x00-\x1f\x7f  ]", c), (
                "captions #%s/%s: a caption is one line of plain text (no line breaks or control characters): %r"
                % (i, k, c)
            )
            assert len(c) <= CAPTION_MAX, "captions #%s/%s: %d characters, over %d: shorten it: %r" % (
                i,
                k,
                len(c),
                CAPTION_MAX,
                c,
            )
            out.setdefault(int(i), {})[int(k)] = c
    return out


def _caption_docs(entries, listed):
    """The block documents to write: each as the listing holds it, with these captions merged in slot by slot.
    -> (docs, how many slots had no caption before)"""
    docs, fresh = {}, 0
    num = lambda kv: int(kv[0]) if re.fullmatch(r"\d+", str(kv[0])) else -1
    for i in sorted(entries):
        start = i // CAPTION_BLOCK * CAPTION_BLOCK
        p = "captions/b%d" % start
        if p not in docs:
            d = copy.deepcopy(listed.get(p.split("/")[1]) or {})
            d["start"] = start
            d["byK"] = d["byK"] if isinstance(d.get("byK"), dict) else {}
            docs[p] = d
        bk = docs[p]["byK"]
        old = bk.get(str(i)) if isinstance(bk.get(str(i)), dict) else {}
        fresh += sum(1 for k in entries[i] if not (isinstance(old.get(str(k)), str) and old[str(k)].strip()))
        bk[str(i)] = dict(sorted(dict(old, **{str(k): c for k, c in entries[i].items()}).items(), key=num))
    for d in docs.values():
        d["byK"] = dict(sorted(d["byK"].items(), key=num))
    return docs, fresh


def _caption_spec(sp, pool, run, docs, listing):
    """A build's `captions`: checked, their block documents added to docs and listing. -> a line on what it saved."""
    if not sp.get("captions"):
        return "0 captions"

    def why(i, k):
        m = pool.get(i)
        if m is None:
            return "no stored message, or message in this build, has that number"
        return None if m.get("p") else "that message has no photo"

    listed = _caption_listing(run)
    entries = _caption_entries(sp["captions"], why)
    cd, fresh = _caption_docs(entries, listed)
    docs.update(cd)
    listing["captions"] = listed
    n = sum(map(len, entries.values()))
    return "%d caption%s (%d new, %d replaced)" % (n, "" if n == 1 else "s", fresh, n - fresh)


def _photo_slots(run):
    """RUN's `list photos`: the stored photo slots, {(i, k): (value, preview)}. value "/_blob/<id>" (an asset of its
    own) or "/_blob/<pack>#<n>" (item n of a pack), preview the block's pv[i][k] or None. The old photos/index is
    read under the blocks, as the page does."""
    assert os.path.isdir(_in(run, "photos")), (
        "%s has no photos/ folder: list the photos collection into it (list, limit 1000)" % run
    )
    docs = _docs(_in(run, "photos"))
    got = {}
    idx = docs.get("index") or {}
    ik = idx.get("byK") or {}
    for i, l in (idx.get("byI") or {}).items():
        if str(i) not in ik and isinstance(l, list):
            for k, v in enumerate(l):
                got[(int(i), k)] = (v, None)
    for i, s in ik.items():
        for k, v in (s or {}).items():
            got[(int(i), int(k))] = (v, None)
    for did in sorted((x for x in docs if CAPTION_ID.match(x)), key=lambda x: int(x[1:])):
        d = docs[did] or {}
        pv = d.get("pv") or {}
        for i, s in (d.get("byK") or {}).items():
            for k, v in (s or {}).items():
                if isinstance(v, str) or (int(i), int(k)) not in got:
                    got[(int(i), int(k))] = (v, ((pv.get(i) or {}).get(k)))
    return {ik_: v for ik_, v in got.items() if isinstance(v[0], str) and v[0].startswith("/_blob/")}


def _how_to_open(v, pv):
    """How Claude opens a stored photo: {asset} for a file of its own, {pack, n} for item n of a pack (with
    {preview, pn}: item pn of its small preview pack, the cheap one to read)."""
    ref = v[len("/_blob/") :]
    if "#" not in ref:
        return {"asset": ref}
    pack, n = ref.split("#", 1)
    o = {"pack": pack, "n": int(n) if n.isdigit() else n}
    if isinstance(pv, str) and pv.startswith("/_blob/") and "#" in pv:
        a, b = pv[len("/_blob/") :].split("#", 1)
        o.update(preview=a, pn=int(b) if b.isdigit() else b)
    return o


def _caption_context(i, pool, th):
    """The lines Claude reads beside photo i: the message, what it replies to, its conversation's messages around it,
    and messages up to 5 minutes either side."""
    m = pool.get(i)
    if m is None:
        return ["  (#%d isn't in WORK: bootstrap WORK again)" % i]
    want = {i}
    L = (th.get("links") or {}).get(str(i))
    if L:
        want.add(L[0])
    if m.get("pi") is not None:
        want.add(m["pi"])
    mem = next((sorted(c["members"]) for c in th.get("convs") or [] if i in c.get("members", [])), [])
    if mem:
        at = mem.index(i)
        want.update(mem[max(0, at - 4) : at + 4])
    for j in range(i - 6, i + 7):
        if j in pool and abs(_min(pool[j]) - _min(m)) <= 5:
            want.add(j)
    title = next((c.get("title") for c in th.get("convs") or [] if i in c.get("members", [])), None)
    out = ['  in "%s"' % title] if title else []
    return out + ["  %s %s" % ("*" if j == i else " ", _day_line(pool[j])) for j in sorted(want) if j in pool]


def captions_cmd(work, run, specp=None, most=CAPTION_BATCH):
    """`catchup.py captions WORK RUN [SPEC] [--max=N]`: captions for photos stored before this skill wrote them
    (references/photos.md › Captions for older photos). RUN holds `list photos` and `list captions`. Without SPEC:
    the next photos with no caption, oldest first, in RUN/out/captions-todo.json and, with the messages around each,
    captions-todo.txt. With SPEC {"captions": {...}}: checked against the stored photos, merged into their blocks, and
    RUN/out/manifest.json written; WORK doesn't move."""
    global TZ
    _same_chat(_load(work + "/state.json"), "WORK")
    TZ = _load(work + "/state.json").get("tz") or TZ
    slots = _photo_slots(run)
    listed = _caption_listing(run)
    have = _caption_have(listed)
    todo = sorted(set(slots) - have)
    out = os.path.join(run, "out")
    if specp is None:
        pool = _pool(work, run)
        th = _load(work + "/base/threading.json")
        take = todo[:most]
        rows = [dict({"i": i, "k": k}, **_how_to_open(*slots[(i, k)])) for i, k in take]
        os.makedirs(out, exist_ok=True)
        _dump(rows, os.path.join(out, "captions-todo.json"))
        with open(os.path.join(out, "captions-todo.txt"), "w", encoding="utf-8") as fh:
            for x in rows:
                how = (
                    "asset %s" % x["asset"]
                    if "asset" in x
                    else "preview %s item %s" % (x["preview"], x["pn"])
                    if "preview" in x
                    else "pack %s item %s (no preview)" % (x["pack"], x["n"])
                )
                fh.write("#%d/%d: %s\n" % (x["i"], x["k"], how))
                fh.write("\n".join(_caption_context(x["i"], pool, th)) + "\n\n")
        print(
            "captions todo: %d of %d stored photo%s without a caption%s: %s"
            % (
                len(take),
                len(todo),
                "" if len(todo) == 1 else "s",
                ", oldest first (#%d to #%d)" % (take[0][0], take[-1][0]) if take else "",
                os.path.join(out, "captions-todo.txt") if take else "every stored photo has a caption: done",
            )
        )
        return
    sp = _load(specp)
    assert set(sp) == {"captions"}, 'captions SPEC takes only "captions" (a refresh puts them in the build spec)'
    entries = _caption_entries(
        sp["captions"], lambda i, k: None if (i, k) in slots else "no stored photo in that slot (RUN/photos)"
    )
    docs, fresh = _caption_docs(entries, listed)
    listing = {"captions": listed}
    batches, cleanup = _plan(docs, listing)  # fails here, before anything is written, if a document is too big
    told = _write_out(out, docs, batches, cleanup, {}, _pins(docs, listing))
    n = sum(map(len, entries.values()))
    left = len(set(todo) - {(i, k) for i in entries for k in entries[i]})
    print(
        "captions ok: %d caption%s (%d new, %d replaced); %d stored photo%s still without one"
        % (n, "" if n == 1 else "s", fresh, n - fresh, left, "" if left == 1 else "s")
    )
    print("write: " + told)


# restore-summary: put back what sessions before v1.17 dropped from the summary, from their copy in `backups`

PART_META = ("part", "of", "what", "savedAt")
AFTER_MAX = 60  # later messages per open question in restore-open.json (WORK/all.json has the rest)


def _syn_items(syn):
    """A synopsis as a list of bullets, the way the page reads it (synItems): an old string synopsis becomes one bullet
    per sentence, with no refs; a string inside a list becomes a bullet with no refs."""
    if isinstance(syn, list):
        return [{"t": x, "refs": []} if isinstance(x, str) else x for x in syn]
    parts = re.split(r'(?:(?<=[.!?])|(?<=[.!?]["”)]))\s+(?=["“(]?[A-Z#])', str(syn or ""))
    return [{"t": p.strip(), "refs": []} for p in parts if p.strip()]


def _same(a, b):
    return json.dumps(a, sort_keys=True, ensure_ascii=False) == json.dumps(b, sort_keys=True, ensure_ascii=False)


def _anchor_merge(cur, bak, same, oldest_first, take=lambda x: True, loose=None):
    """cur plus the items of bak it lacks, in bak's order: each missing item goes right after the bak item before it
    (where that one now is), or, for the first ones, right before the first later bak item cur holds; with none, at the
    old end of the list (the start when oldest_first, else the end). Each cur item stands for at most one bak item:
    exact matches (same) first, then loose ones for what's left. take(x) says whether a missing item may come back.
    -> (merged list, added, present, refused)"""
    used, pos = set(), [None] * len(bak)
    for test in (same, loose) if loose else (same,):
        for n, b in enumerate(bak):
            if pos[n] is None:
                pos[n] = next((j for j, c in enumerate(cur) if j not in used and test(b, c)), None)
                if pos[n] is not None:
                    used.add(pos[n])
    out = [("c", j) for j in range(len(cur))]
    anchor, added, present, refused = None, 0, 0, 0
    for n, b in enumerate(bak):
        if pos[n] is not None:
            anchor = out.index(("c", pos[n]))
            present += 1
            continue
        if not take(b):
            refused += 1
            continue
        if anchor is None:
            later = [p for p in pos[n + 1 :] if p is not None]
            k = out.index(("c", later[0])) if later else (0 if oldest_first else len(out))
        else:
            k = anchor + 1
        out.insert(k, ("b", n))
        anchor = k
        added += 1
    return [cur[j] if w == "c" else bak[j] for w, j in out], added, present, refused


def _load_backup(bdir, name=None):
    """The backup's parts ({part, of, what, savedAt, ...} in BACKUPDIR or BACKUPDIR/backups) joined into one summary:
    part a's fields, with each list made of every part's, in part order. Incomplete or mismatched parts are refused."""
    d = os.path.join(bdir, "backups") if os.path.isdir(os.path.join(bdir, "backups")) else bdir
    groups = {}
    for did, doc in sorted(_docs(d).items()):
        if isinstance(doc, dict) and "part" in doc and "of" in doc:  # ids <name>-a, <name>-b, …
            groups.setdefault(re.sub(r"-[a-z]$", "", did), []).append((did, doc))
    assert groups, (
        "no backup parts ({part, of}) in %s: list the whole backups collection into it (list, limit 1000)" % d
    )
    if name is None:
        assert len(groups) == 1, "%s holds several backups (%s): name one with --backup=NAME" % (d, ", ".join(groups))
        name = next(iter(groups))
    assert name in groups, "no backup named %s in %s (there: %s)" % (name, d, ", ".join(groups))
    parts = groups[name]
    stop = "Write nothing, and tell the user (references/restoring-a-summary.md › Refusals)"
    ofs = sorted({json.dumps(doc["of"]) for _, doc in parts})
    assert len(ofs) == 1 and isinstance(parts[0][1]["of"], int) and parts[0][1]["of"] >= 1, (
        "backup %s's parts disagree on how many parts there are (of: %s). %s" % (name, ", ".join(ofs), stop)
    )
    n = parts[0][1]["of"]
    want = [chr(ord("a") + k) for k in range(n)]
    got = sorted(str(doc["part"]) for _, doc in parts)
    wrong = [did for did, doc in parts if re.search(r"-[a-z]$", did) and did[-1] != str(doc["part"])]
    assert not wrong, "backup %s is mismatched: %s say(s) another part than its name. %s" % (
        name,
        ", ".join(wrong),
        stop,
    )
    assert got == want, (
        "backup %s is incomplete or mismatched: it has part(s) %s of %d, and needs %s. List the whole backups collection "
        "again (list, limit 1000). If that doesn't bring them, %s%s"
        % (name, ", ".join(got), n, ", ".join(want), stop[0].lower(), stop[1:])
    )
    for f in ("what", "savedAt"):
        vals = {json.dumps(doc.get(f), sort_keys=True) for _, doc in parts}
        assert len(vals) == 1, "backup %s's parts disagree on %s: they come from different saves. %s" % (name, f, stop)
    by = {str(doc["part"]): doc for _, doc in parts}
    s = {k: v for k, v in by["a"].items() if k not in PART_META}
    for p in want[1:]:
        extra = sorted(set(by[p]) - set(PART_META) - set(SUMMARY_LISTS))
        assert not extra, "backup %s part %s holds %s, which only part a may hold. %s" % (
            name,
            p,
            ", ".join(extra),
            stop,
        )
        for k in SUMMARY_LISTS:
            if k in by[p]:
                s[k] = list(s.get(k) or []) + list(by[p][k])
    for k in SUMMARY_LISTS:
        s[k] = list(s.get(k) or [])
    assert s.get("version") == 2 and isinstance(s.get("toI"), int), (
        "backup %s isn't a version 2 summary with toI: joined, it has version %s, toI %s. %s"
        % (name, s.get("version"), s.get("toI"), stop)
    )
    ids = [c.get("id") for c in s["convs"]]
    dup = sorted({i for i in ids if ids.count(i) > 1})
    assert not dup, "backup %s has more than one conversation with id %s. %s" % (name, ", ".join(dup), stop)
    return name, n, s


def _merge_backup(B, s0, t, base, dec):
    """What restore-summary changes: s0 (WORK's merged summary) plus what the backup B has that it lacks.
    -> (new summary, counts, open questions to decide, skipped items)"""
    s = copy.deepcopy(s0)
    cm = {c["id"]: set(c["members"]) for c in t["convs"]}
    last = {c: max(m) for c, m in cm.items() if m}
    stored = lambda refs: all(isinstance(r, int) and not isinstance(r, bool) and 0 <= r <= base for r in refs)
    inconv = lambda cid, refs: cid in cm and stored(refs) and all(r in cm[cid] for r in refs)
    skipped = []
    C = {k: collections.Counter() for k in ("convs", "bullets", "open", "answered", "deals", "mentions")}

    def skip(kind, why, **ids):
        skipped.append(dict(ids, kind=kind, why=why))
        return False

    # conversations: missing ones come back (old string synopses as bullets); present ones get the bullets and empty
    # fields they lack
    cur = {c["id"]: c for c in s["convs"]}
    back = []
    for b in B["convs"]:
        cid = b.get("id")
        items = _syn_items(b.get("synopsis"))
        if cid not in cm or not inconv(cid, b.get("key") or []):
            C["convs"]["skipped"] += 1
            C["bullets"]["skipped"] += len(items)
            skip("conv", "not in threading" if cid not in cm else "key refs not in its conversation", conv=cid)
            continue
        good = []
        for x in items:
            if inconv(cid, (x.get("refs") or []) if isinstance(x, dict) else [None]):
                good.append(x)
            else:
                C["bullets"]["skipped"] += 1
                skip("bullet", "refs not in its conversation", conv=cid, refs=x.get("refs"))
        if cid not in cur:
            back.append(dict(b, synopsis=good))
            C["convs"]["restored"] += 1
            C["bullets"]["restored"] += len(good)
            continue
        c, changed = cur[cid], False
        back.append(c)
        if _same(b.get("synopsis"), c.get("synopsis")):
            C["bullets"]["present"] += len(good)
        else:
            syn, add, have, _ = _anchor_merge(_syn_items(c.get("synopsis")), good, _same, True)
            C["bullets"]["restored"] += add
            C["bullets"]["present"] += have
            if add:
                c["synopsis"], changed = syn, True
        for k, v in b.items():
            if k not in ("id", "synopsis") and v not in ("", [], None) and c.get(k) in ("", [], None):
                c[k], changed = v, True
        C["convs"]["merged" if changed else "present"] += 1
    if C["convs"]["restored"]:  # newest first by their last message, as a build sorts them
        s["convs"] = _anchor_merge(s["convs"], back, lambda x, y: x["id"] == y["id"], False)[0]
        s["convs"].sort(key=lambda c: -last.get(c["id"], 0))

    # open questions: one missing from open, and answered in neither summary, comes back only as DECISIONS says
    key = lambda o: (o.get("conv"), o.get("ask"))
    is_open, is_answered = {key(o) for o in s["open"]}, {key(a) for a in s["answered"] + B["answered"]}
    todo = []
    for o in B["open"]:
        if key(o) in is_open:
            C["open"]["present"] += 1
        elif key(o) in is_answered:
            C["open"]["already answered"] += 1
        elif not inconv(o.get("conv"), [o.get("ask")]):
            C["open"]["skipped"] += 1
            skip("open", "ask not in its conversation", conv=o.get("conv"), ask=o.get("ask"))
        else:
            todo.append(o)
    reopen, answers = set(), []
    if dec is not None:
        asks = {str(o["ask"]): o for o in todo}
        assert isinstance(dec, dict), 'DECISIONS must be {"<ask>": "open" | {"answer": "...", "refs": [...]}}'
        extra = sorted(set(dec) - set(asks), key=lambda k: int(k) if k.isdigit() else -1)
        assert not extra, "DECISIONS names #%s, which isn't an open question to restore (see restore-open.json)" % (
            ", #".join(extra)
        )
        missing = sorted((k for k in asks if k not in dec), key=int)
        assert not missing, "DECISIONS has no decision for #%s: every question in restore-open.json needs one" % (
            ", #".join(missing)
        )
        for o in todo:
            d = dec[str(o["ask"])]
            if d == "open":
                reopen.add(key(o))
                continue
            assert isinstance(d, dict) and set(d) == {"answer", "refs"}, (
                'DECISIONS #%s: "open", or {"answer": "one line", "refs": [...]}' % o["ask"]
            )
            a, refs = d["answer"], d["refs"]
            assert isinstance(a, str) and a.strip() and "\n" not in a and len(a.split()) <= 30, (
                "DECISIONS #%s: the answer is one line of at most 30 words" % o["ask"]
            )
            assert isinstance(refs, list) and inconv(o["conv"], refs) and all(r > o["ask"] for r in refs), (
                "DECISIONS #%s: refs are the answering messages: stored, after the ask, in its conversation (%s); "
                "[] only when the answer is in another conversation, named in the answer" % (o["ask"], o["conv"])
            )
            answers.append({"conv": o["conv"], "ask": o["ask"], "answer": a.strip(), "refs": refs})
        C["open"]["restored"] = len(reopen)
        C["open"]["answered (DECISIONS)"] = len(answers)
    else:
        C["open"]["to decide"] = len(todo)
    s["open"] = _anchor_merge(s["open"], B["open"], lambda x, y: key(x) == key(y), False, lambda o: key(o) in reopen)[0]

    # answered, deals, mentions: the items missing come back where they were; ones that don't fit threading are listed
    def merge(name, same, oldest_first, ok, ids, loose=None):
        def take(x):
            return ok(x) or skip(name, "refs not in threading", **ids(x))

        out, add, have, bad = _anchor_merge(s[name], B[name], same, oldest_first, take, loose)
        C[name].update({"restored": add, "present": have, "skipped": bad})
        return out

    s["answered"] = answers + merge(
        "answered",
        _same,
        False,
        lambda a: inconv(a.get("conv"), [a.get("ask")] + list(a.get("refs") or [])),
        lambda a: {"conv": a.get("conv"), "ask": a.get("ask")},
    )
    edited = lambda b, c: (  # dealEdit changes the text and adds refs, never removes one
        b.get("conv") == c.get("conv") and bool(b.get("refs")) and set(b["refs"]) <= set(c.get("refs") or [])
    )
    s["deals"] = merge(
        "deals",
        _same,
        True,
        lambda d: bool(d.get("refs")) and inconv(d.get("conv"), d["refs"]),
        lambda d: {"conv": d.get("conv"), "refs": d.get("refs")},
        edited,
    )
    s["mentions"] = merge(
        "mentions", _same, False, lambda x: stored(_nums(x.get("refs") or [])), lambda x: {"refs": x.get("refs")}
    )

    # fromI: the first message either summary covers (none: everything from #0)
    num = lambda v: v if isinstance(v, int) and not isinstance(v, bool) else 0
    bf, cf = num(B.get("fromI")), num(s0.get("fromI"))
    assert cf <= B["toI"] + 1, (
        "the backup ends at #%d, but the stored summary starts at #%d: the messages between are in neither, so "
        "restoring would claim they're summarized. Write nothing, and tell the user" % (B["toI"], cf)
    )
    s.pop("fromI", None)
    if min(bf, cf):
        s["fromI"] = min(bf, cf)
    return s, C, todo, skipped


def _restore_open(t, al, todo, name):  # RUN/out/restore-open.json: each question, its conversation's later messages
    links = t.get("links", {})
    title = {c["id"]: c.get("title", "") for c in t["convs"]}
    mem = {c["id"]: sorted(c["members"]) for c in t["convs"]}

    def brief(i):
        m = al[i]
        o = {k: m[k] for k in ("i", "f", "fn", "d", "t", "b", "r", "q", "p", "a") if m.get(k) not in (None, "")}
        if str(i) in links:
            o["link"] = links[str(i)]
        return o

    qs = []
    for o in todo:
        after = [i for i in mem[o["conv"]] if i > o["ask"]]
        replies = sorted(int(k) for k, v in links.items() if v[0] == o["ask"] and int(k) not in mem[o["conv"]])
        q = dict(o, title=title[o["conv"]], message=brief(o["ask"]), after=[brief(i) for i in after[:AFTER_MAX]])
        if len(after) > AFTER_MAX:
            q["moreAfter"] = "%d more later messages in this conversation (WORK/all.json)" % (len(after) - AFTER_MAX)
        if replies:
            q["repliesElsewhere"] = [brief(i) for i in replies]
        qs.append(q)
    return {
        "backup": name,
        "how": 'For each question, read the messages after it. Set DECISIONS["<ask>"] to "open" if nobody answered it, '
        'or to {"answer": "<one line>", "refs": [<the answering messages: after the ask, in its conversation>]}. Then run '
        "restore-summary again with DECISIONS (references/restoring-a-summary.md).",
        "questions": qs,
        "template": {str(o["ask"]): "open" for o in todo},
    }


def restore_summary(work, run, bdir, decp=None, dry=False, name=None):
    global TZ
    st = _load(work + "/state.json")
    _same_chat(st, "WORK")
    TZ = st.get("tz") or TZ
    lay = _layout(work)
    listing = {
        c: _listing(run, c) for c in ("threading", "summary")
    }  # a fresh read: what exists, and that WORK is current
    _fresh(listing, lay)
    t = _load(work + "/base/threading.json")
    s = _load(work + "/base/summary.json")
    al = _load(work + "/all.json")
    name, nparts, B = _load_backup(bdir, name)
    base = st["base"]
    assert B["toI"] <= min(base, s.get("toI") if isinstance(s.get("toI"), int) else -1), (
        "backup %s ends at #%d, past what the stored summary covers (#%s): it isn't an older copy of it"
        % (name, B["toI"], s.get("toI"))
    )
    dec = _load(decp) if decp else None
    new, C, todo, skipped = _merge_backup(B, s, t, base, dec)
    out = os.path.join(run, "out")
    print(
        "restore-summary%s: backup %s (%d part%s, through #%d) into the summary through #%s"
        % (" (dry run)" if dry else "", name, nparts, "" if nparts == 1 else "s", B["toI"], s.get("toI"))
    )
    order = {
        "convs": ("restored", "merged", "present", "skipped"),
        "open": ("to decide",) if dec is None else ("restored", "answered (DECISIONS)"),
    }
    for k in ("convs", "bullets", "open", "answered", "deals", "mentions"):
        fs = order.get(k, ("restored",)) + (
            () if k == "convs" else ("present",) + (("already answered",) if k == "open" else ()) + ("skipped",)
        )
        print("  %s: %s" % (k, ", ".join("%d %s" % (C[k][f], "already present" if f == "present" else f) for f in fs)))
    print("  fromI: %s -> %s" % (s.get("fromI", "none"), new.get("fromI", "none")))
    restored = sum(C[k]["restored"] for k in C) + C["open"]["answered (DECISIONS)"]
    if todo and dec is None:
        if dry:
            print("dry run: nothing written. %d open question(s) need a decision before they come back" % len(todo))
            return
        for x in ("threading", "summary", "merged"):  # nothing stale here can be taken for this run's output
            shutil.rmtree(os.path.join(out, x), ignore_errors=True)
        if os.path.exists(os.path.join(out, "manifest.json")):
            os.remove(os.path.join(out, "manifest.json"))
        _dump(_restore_open(t, al, todo, name), os.path.join(out, "restore-open.json"))
        print(
            "Nothing written. %d open question(s) to decide: read %s/restore-open.json, write DECISIONS, and run "
            "restore-summary again with it" % (len(todo), out)
        )
        return
    if new == s:
        print("nothing to restore: 0 restored; nothing written, WORK unchanged")
        return
    if dry:
        print("dry run: %d restored; nothing written" % restored)
        return
    new["generatedAt"] = _ts()  # so a WORK bootstrapped before this write sees that summary/current changed
    scur = listing["summary"]["current"]
    af = scur.get("activeFrom", 0) if scur.get("layout") == 2 else 0
    _stamp(t, new)  # threading/current carries the same rev, so it's written too (its blocks don't change)
    docs = layout_docs(t, new, af)
    _roundtrip(docs, t, new)
    batches, cleanup = _plan(docs, listing)  # fails here, before anything is written, if a document is too big
    told = _write_out(out, docs, batches, cleanup, {"threading": t, "summary": new})
    if skipped:
        _dump(skipped, os.path.join(out, "restore-skipped.json"))
    _snapshot(work)
    _dump(new, work + "/base/summary.json")
    _dump(t, work + "/base/threading.json")
    _dump(_record(lay, docs), work + "/base/layout.json")
    print(
        "restore ok: %d restored%s"
        % (restored, "; %d skipped, listed in %s/restore-skipped.json" % (len(skipped), out) if skipped else "")
    )
    print("write: " + told)


def coverage_line(when, added=0, posts=None, comments=None):
    """meta/chat.coverage (or meta/chat-KEY's): what this run brought, starting with the run's lastRefresh, so a line
    never names an older run by its time alone (#200: runs wrote "Refresh 798 (6:00 AM, scheduled): …" by copying the
    line they found, and a quiet run left the night before's)."""
    if posts is None and comments is None:
        got = ["%d new message%s" % (added, "" if added == 1 else "s")] if added else []
    else:
        got = [
            "%d new %s%s" % (n, what, "" if n == 1 else "s")
            for n, what in ((posts, "post"), (comments, "comment"))
            if n
        ]
    return "Refreshed %s: %s." % (when, " and ".join(got) or "nothing new")


def versions_cmd(tz=None, added=None, chrome=None, helper=None, posts=None, comments=None):
    """What this skill ships, for meta/chat.versions: copied from here, never typed from memory or an earlier write
    (v1.35.0 refreshes kept writing helper 2.1 while shipping 2.3, which hid the page's helper notices). With the chat's
    time zone, every write of a run's record, ready-made (B54: a scheduled run wrote an ISO lastRefresh and a stale
    helper; #200: runs on added chats left coverage stale, worded it their own way, and skipped meta/chat's versions):
    one update per document, keyed by its name. The first chat: meta/chat {lastRefresh, coverage, versions} with
    refresh the same string as lastRefresh. An added chat or a group (--chat=KEY): meta/chat-KEY {lastRefresh, coverage}
    and meta/chat {versions} without refresh (that stays the first chat's copy of meta/chat.lastRefresh)."""
    assets = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "assets")

    def find(name, pat):
        try:
            with open(os.path.join(assets, name), encoding="utf-8") as f:
                return re.search(pat, f.read())
        except OSError:
            return None

    page = find("page.html", r'const PAGE_VERSION\s*=\s*"([^"]+)"')
    hv = find("helper.user.js", r"@version\s+(\S+)")
    if not (page and hv):
        sys.exit(
            "catchup.py versions: PAGE_VERSION or the helper's @version not found in "
            + assets
            + "; run it from the refresh skill's scripts folder, with its assets beside it"
        )
    v = {"page": page.group(1), "helper": hv.group(1)}
    if not tz:
        print(json.dumps(v))
        return
    group = posts is not None or comments is not None
    if not chrome or not helper or (added is None) == (not group) or (group and not CHAT):
        sys.exit(
            "catchup.py versions TZ needs --added=N (the run's new messages, 0 for nothing new; a group: --posts=N"
            " --comments=M with --chat=KEY), --chrome=<deviceId from list_connected_browsers, or Chrome> and"
            " --helper=<data-mc-helper read at step 2, or none>"
        )
    when = _ts(tz)
    at = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    v["browsers"] = {chrome: {"helper": helper, "at": at}}
    record = {"lastRefresh": when, "coverage": coverage_line(when, added or 0, posts, comments)}
    if CHAT:
        out = {"meta/chat-" + CHAT: record, "meta/chat": {"versions": v}}
    else:
        v["refresh"] = when
        out = {"meta/chat": dict(record, versions=v)}
    print(json.dumps(out, ensure_ascii=False))


if __name__ == "__main__":
    _chat = [x.split("=", 1)[1] for x in sys.argv[2:] if x.startswith("--chat=")]
    sys.argv = [x for x in sys.argv if not x.startswith("--chat=")]
    set_chat(_chat[0] if _chat else None)
    cmd = sys.argv[1]
    if cmd == "bootstrap":
        bootstrap(sys.argv[2].rstrip("/"), sys.argv[3].rstrip("/"), "--rollback" in sys.argv[4:])
    elif cmd == "build":
        build(sys.argv[2].rstrip("/"), sys.argv[3].rstrip("/"), sys.argv[4])
    elif cmd == "restore":
        restore(sys.argv[2].rstrip("/"))
    elif cmd == "relink":
        relink(sys.argv[2].rstrip("/"), sys.argv[3].rstrip("/"), sys.argv[4])
    elif cmd == "days":
        a = [x for x in sys.argv[2:] if not x.startswith("--")]
        mx = [int(x.split("=", 1)[1]) for x in sys.argv[2:] if x.startswith("--max=")]
        if len(a) != 2:
            sys.exit(__doc__)
        days_cmd(a[0].rstrip("/"), a[1].rstrip("/"), "--backfill" in sys.argv[2:], mx[0] if mx else None)
    elif cmd == "day-summaries":
        day_summaries_cmd(sys.argv[2].rstrip("/"), sys.argv[3].rstrip("/"), sys.argv[4])
    elif cmd == "captions":
        a = [x for x in sys.argv[2:] if not x.startswith("--")]
        mx = [int(x.split("=", 1)[1]) for x in sys.argv[2:] if x.startswith("--max=")]
        if len(a) not in (2, 3):
            sys.exit(__doc__)
        captions_cmd(a[0].rstrip("/"), a[1].rstrip("/"), a[2] if len(a) == 3 else None, mx[0] if mx else CAPTION_BATCH)
    elif cmd == "check-day-summaries":
        check_day_summaries(sys.argv[2].rstrip("/"), sys.argv[3].rstrip("/"), sys.argv[4].rstrip("/"))
    elif cmd == "chats":
        if len(sys.argv) not in (3, 4):
            sys.exit(__doc__)
        chats_cmd(sys.argv[2], sys.argv[3] if len(sys.argv) == 4 else None)
    elif cmd == "run-plan":
        a = [x for x in sys.argv[2:] if not x.startswith("--")]
        dn = [x.split("=", 1)[1] for x in sys.argv[2:] if x.startswith("--done=")]
        sa = [x.split("=", 1)[1] for x in sys.argv[2:] if x.startswith("--started=")]
        fl = [x.split("=", 1)[1] for x in sys.argv[2:] if x.startswith("--failed=")]
        rf = [x.split("=", 1)[1] for x in sys.argv[2:] if x.startswith("--runs=")]
        ad = [x.split("=", 1)[1] for x in sys.argv[2:] if x.startswith("--added=")]
        wy = [x.split("=", 1)[1] for x in sys.argv[2:] if x.startswith("--why=")]
        sc = [x.split("=", 1)[1] for x in sys.argv[2:] if x.startswith("--stop-chat=")]
        sm = [x.split("=", 1)[1] for x in sys.argv[2:] if x.startswith("--stop-msg=")]
        if len(a) != 2 or (ad and not ad[0].isdigit()):
            sys.exit(__doc__)
        flags = sys.argv[2:]
        if "--stop" in flags and not wy:
            sys.exit(
                "run-plan --stop needs --why=chrome|hidden|selfcheck|lock (chrome: Chrome unreachable or the chosen"
                " Chrome not connected; hidden: the Messenger tab hidden; selfcheck: selfcheck not ok; lock: the lock"
                " taken by another run), --stop-chat=<the chat it stopped at> and --stop-msg=<refresh/status.message,"
                " no ids>"
            )
        run_plan_cmd(
            a[0],
            a[1],
            dn[0].split(",") if dn else (),
            sa[0] if sa else None,
            "--stop" in flags,
            "--scheduled" in flags,
            fl[0].split(",") if fl else (),
            rf[0] if rf else None,
            int(ad[0]) if ad else None,
            wy[0] if wy else None,
            sc[0] if sc else None,
            sm[0] if sm else None,
        )
    elif cmd == "allchats":
        a = [x for x in sys.argv[2:] if not x.startswith("--")]
        if len(a) != 2:
            sys.exit(__doc__)
        opt = lambda f: [k for x in sys.argv[2:] if x.startswith(f + "=") for k in x.split("=", 1)[1].split(",")]
        sa = opt("--started")
        allchats_cmd(a[0], a[1], opt("--done"), opt("--new"), opt("--failed"), opt("--later"), sa[0] if sa else None)
    elif cmd == "versions":
        a = [x for x in sys.argv[2:] if not x.startswith("--")]
        opt = lambda f: ([x.split("=", 1)[1] for x in sys.argv[2:] if x.startswith(f + "=")] or [None])[0]
        num = lambda f: None if opt(f) is None else int(opt(f))
        if len(a) > 1 or any(opt(f) is not None and not opt(f).isdigit() for f in ("--added", "--posts", "--comments")):
            sys.exit(__doc__)
        versions_cmd(
            a[0] if a else None, num("--added"), opt("--chrome"), opt("--helper"), num("--posts"), num("--comments")
        )
    elif cmd == "scan-args":
        a = [x for x in sys.argv[2:] if x != "--no-backfill"]
        if len(a) != 3 or len(sys.argv) - 2 - len(a) > 1:
            sys.exit(__doc__)
        scan_args(a[0].rstrip("/"), a[1].rstrip("/"), a[2], "--no-backfill" in sys.argv)
    elif cmd == "helper-check":
        if len(sys.argv) != 3:
            sys.exit(__doc__)
        helper_check(sys.argv[2])
    elif cmd == "rx-sync":
        rx_sync(sys.argv[2].rstrip("/"), sys.argv[3].rstrip("/"))
    elif cmd == "restore-summary":
        a = [x for x in sys.argv[2:] if not x.startswith("--")]
        bk = [x.split("=", 1)[1] for x in sys.argv[2:] if x.startswith("--backup=")]
        if len(a) not in (3, 4):
            sys.exit(__doc__)
        restore_summary(
            a[0].rstrip("/"),
            a[1].rstrip("/"),
            a[2].rstrip("/"),
            a[3] if len(a) == 4 else None,
            "--dry-run" in sys.argv[2:],
            bk[0] if bk else None,
        )
    else:
        sys.exit(__doc__)
