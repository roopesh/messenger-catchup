"""Tests for scripts/catchup.py (bootstrap + build). Run: python3 -m unittest discover -s tests
Known bugs from docs/BACKLOG.md are marked expectedFailure; when one starts passing, unittest reports
"unexpected success": remove the marker and close the backlog item."""

import collections, contextlib, copy, importlib.util, io, json, os, random, re, shutil, sys, tempfile, unittest
import unittest.mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_spec = importlib.util.spec_from_file_location(
    "catchup", os.path.join(ROOT, "plugin", "skills", "refresh", "scripts", "catchup.py")
)
catchup = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(catchup)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import synth  # noqa: E402


def tm(h, mi, day="Fri"):
    return "%s %d:%02d %s" % (day, (h % 12) or 12, mi, "PM" if h >= 12 else "AM")


def msg(i, f, b="", h=9, mi=None, d="2026-11-06", **kw):
    o = {"i": i, "t": tm(h, i if mi is None else mi), "d": d, "f": f, "b": b, "m": "mid.%d" % i}
    o.update(kw)
    return o


def w(p, o):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w") as fh:
        json.dump(o, fh)


def r(p):
    with open(p) as fh:
        return json.load(fh)


class Env:
    """A scratch WORK dir plus fake ArtifactData out_dirs, shaped like the real ones."""

    def __init__(self, d):
        self.d = d
        self.msgs = []
        self.n = 0
        self.work = os.path.join(d, "work")

    def _chunks(self, into, only_new_from=None):
        for k in range(0, len(self.msgs), 82):
            ch = self.msgs[k : k + 82]
            if only_new_from is None or ch[-1]["i"] >= only_new_from:
                w(os.path.join(into, "chunks", "c%04d.json" % k), {"start": k, "msgs": ch})

    def seed(self, msgs=(), threading=None, summary=None, meta=None):
        db = os.path.join(self.d, "db")
        self.msgs = list(msgs)
        self._chunks(db)
        os.makedirs(os.path.join(db, "chunks"), exist_ok=True)
        last = self.msgs[-1] if self.msgs else None
        w(
            os.path.join(db, "meta", "chat.json"),
            dict(
                {
                    "lastI": last["i"] if last else -1,
                    "anchorMids": [m["m"] for m in self.msgs[-3:]],
                    "tz": "America/Los_Angeles",
                },
                **(meta or {}),
            ),
        )
        w(
            os.path.join(db, "threading", "current.json"),
            threading or {"convs": [], "links": {}, "to": last["i"] if last else -1, "note": ""},
        )  # seeded history counts as built
        w(
            os.path.join(db, "summary", "current.json"),
            summary
            or {
                "version": 2,
                "convs": [],
                "open": [],
                "answered": [],
                "deals": [],
                "mentions": [],
                "toI": last["i"] if last else -1,
            },
        )
        return quiet(catchup.bootstrap, self.work, db)

    def listing(self, into):
        """Step 5's `list threading` and `list summary`: the database as it stands when every build's manifest was
        written (a restore puts WORK, and so this, back to before the build)."""
        lay = r(os.path.join(self.work, "base", "layout.json"))
        t, s = (r(os.path.join(self.work, "base", f + ".json")) for f in ("threading", "summary"))
        new = catchup.layout_docs(copy.deepcopy(t), copy.deepcopy(s), lay.get("activeFrom", 0))
        for c, single in (("threading", t), ("summary", s)):
            docs = (
                {p: x for p, x in new.items() if p.startswith(c + "/")}
                if lay["layout"][c] == 2
                else {c + "/current": single}
            )
            for p, x in docs.items():
                w(os.path.join(into, p + ".json"), x)

    def run(self, new, meta=None, topic=None):
        """Simulate an import: append `new`, write the touched chunks and the updated meta/chat into a RUN dir, plus
        step 5's listing of threading and summary."""
        self.n += 1
        run = os.path.join(self.d, "run%d" % self.n)
        first = new[0]["i"]
        self.msgs += new
        self._chunks(run, first)
        w(
            os.path.join(run, "meta", "chat.json"),
            meta
            or dict(
                {"lastI": self.msgs[-1]["i"], "anchorMids": [m["m"] for m in self.msgs[-3:]]},
                **({"topic": topic} if topic else {}),
            ),
        )
        self.listing(run)
        return run

    def build(self, run, spec):
        p = os.path.join(self.d, "spec%d.json" % self.n)
        w(p, spec)
        return quiet(catchup.build, self.work, run, p)

    def state(self):
        return r(os.path.join(self.work, "state.json"))


def quiet(fn, *a):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        fn(*a)
    return buf.getvalue()


# A first run that exercises every default-link rule.
SCENARIO = [
    msg(0, "Ana", "Anyone selling a 30L pack?"),
    msg(1, "Ben", "I have one, $120"),  # GUESS i -> 0
    msg(2, "Ben", "barely used"),  # GUESS c -> 1
    msg(3, "You", "I'll take it", r="Ben", q="I have one, $120", pi=1),  # Messenger link -> r
    msg(4, "Ana", "nice", r="Ben", q="barely used", pi=2, pq=1),  # quote-matched in browser -> rq
    msg(5, "Cy", "me too", r="Ana", q="Anyone selling a 30L pack?"),  # quote match on history -> rq
    msg(6, "Dee", "", p="999"),  # a photo, first in its conv
    msg(7, "Ben", "that one?", r="Dee", q="Photo"),  # photo reply, no link -> rg + CHECK
    msg(8, "Ana", "new topic", h=13, mi=30),  # >3 h after its conv's last message -> ROOT
    msg(9, "Ben", "hmm", h=13, mi=31),  # would GUESS, spec says null
    msg(10, "Cy", "x", h=13, mi=32),  # spec override
]
SPEC = {
    "newconvs": [
        {"id": "gear1106", "title": "30L pack", "tag": "For sale", "outcome": "Sold to You", "key": [0, 3]},
        {"id": "pics1106", "title": "Photos"},
    ],
    "join": {"gear1106": [0, 1, 2, 3, 4, 5, 8, 9, 10], "pics1106": [6, 7]},
    "links": {"9": None, "10": [5, "i"]},
    "bullets": {"gear1106": [["Ana asked for a 30L pack", [0]], ["Ben offered one for $120", [1, 2]]]},
    "deals": [{"kind": "sale", "tag": "For sale", "conv": "gear1106", "text": "30L pack $120", "refs": [1]}],
    "open": [{"conv": "gear1106", "ask": 8, "to": "anyone", "note": ""}],
    "answered": [{"conv": "gear1106", "ask": 0, "answer": "Ben has one for $120", "refs": [1]}],
    "mentions": [{"note": "Ben offered one", "refs": [[1]]}],
}


class TestBootstrap(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory()
        self.e = Env(self.t.name)

    def tearDown(self):
        self.t.cleanup()

    def test_empty_seed(self):
        out = self.e.seed()
        self.assertIn("bootstrap ok: 0 messages built through #-1", out)
        self.assertEqual(self.e.state(), {"base": -1, "stops": [], "tz": "America/Los_Angeles", "chunks": []})
        self.assertEqual(r(os.path.join(self.e.work, "all.json")), [])

    def test_existing_history_and_stops(self):
        ms = [msg(i, "Ana", "m%d" % i, mi=i % 60) for i in range(100)]
        self.e.seed(ms)
        st = self.e.state()
        self.assertEqual(st["base"], 99)
        self.assertEqual(st["stops"], ["mid.99", "mid.98", "mid.97"])
        self.assertEqual(len(r(os.path.join(self.e.work, "all.json"))), 100)

    def test_tz_from_meta(self):
        self.e.seed(meta={"tz": "Europe/Berlin"})
        self.assertEqual(self.e.state()["tz"], "Europe/Berlin")

    def test_meta_with_versions_bootstraps_the_same(self):
        """F5: meta/chat.versions (written by Claude for the page's update notices) is ignored by bootstrap."""
        ms = [msg(i, "Ana", "m%d" % i, mi=i % 60) for i in range(5)]
        self.e.seed(ms)
        plain = (self.e.state(), r(os.path.join(self.e.work, "all.json")))
        versions = {
            "page": "2.7",
            "helper": "2.0",
            "refresh": "Nov 20, 9:04 AM",
            "browsers": {"Work Mac": {"helper": "2.0", "at": "2026-11-20T17:04:00Z"}, "Home": {"helper": "none"}},
        }
        self.e.seed(ms, meta={"lastRefresh": "Nov 20, 9:04 AM", "versions": versions})
        self.assertEqual((self.e.state(), r(os.path.join(self.e.work, "all.json"))), plain)

    def test_unknown_layout_is_refused(self):
        """A threading or summary layout this catchup.py doesn't know (a newer copy of the skill wrote it) stops
        bootstrap and a RUN read, instead of being read, and later rewritten, as the old single document."""
        ms = [msg(i, "Ana", "m%d" % i, mi=i % 60) for i in range(5)]
        with self.assertRaisesRegex(AssertionError, "threading/current has layout 3"):
            self.e.seed(ms, threading={"layout": 3, "blocks": ["t0"], "to": 4, "note": ""})
        with self.assertRaisesRegex(AssertionError, "summary/current has layout 3"):
            self.e.seed(ms, summary={"layout": 3, "blocks": [], "version": 2, "toI": 4})
        for c in ("threading", "summary"):
            run = tempfile.mkdtemp(dir=self.t.name)
            w(os.path.join(run, c, "current.json"), {"layout": 3, "blocks": []})
            with self.assertRaisesRegex(AssertionError, c + "/current has layout 3"):
                catchup._listing(run, c)

    def test_gap_in_stored_messages(self):
        with self.assertRaisesRegex(AssertionError, "gap in stored messages"):
            self.e.seed([msg(0, "Ana"), msg(2, "Ben")])

    def test_lastI_mismatch(self):
        with self.assertRaises(AssertionError):
            self.e.seed([msg(0, "Ana")], meta={"lastI": 5})


class TestBuild(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory()
        self.e = Env(self.t.name)
        self.e.seed()

    def tearDown(self):
        self.t.cleanup()

    def first(self):
        run = self.e.run([dict(m) for m in SCENARIO])
        out = self.e.build(run, SPEC)
        return run, out

    def test_default_links(self):
        run, out = self.first()
        t = r(os.path.join(run, "out", "merged", "threading.json"))
        self.assertEqual(
            t["links"],
            {
                "1": [0, "i"],
                "2": [1, "c"],
                "3": [1, "r"],
                "4": [2, "rq"],
                "5": [0, "rq"],
                "7": [6, "rg"],
                "10": [5, "i"],
            },
        )

    def test_printed_review_lines(self):
        _, out = self.first()
        for line in (
            "GUESS 1 -> 0 i",
            "GUESS 2 -> 1 c",
            "matched by quote 5 -> 0",
            "CHECK photo-reply guess 7 -> 6",
            "ROOT 8",
        ):
            self.assertIn(line, out)
        self.assertNotIn("GUESS 9", out)
        self.assertNotIn("GUESS 10", out)
        self.assertIn("build ok: #0-#10", out)

    def test_threading_and_summary_outputs(self):
        run, _ = self.first()
        t = r(os.path.join(run, "out", "merged", "threading.json"))
        s = r(os.path.join(run, "out", "merged", "summary.json"))
        self.assertEqual(
            {c["id"]: c["members"] for c in t["convs"]}, {"gear1106": [0, 1, 2, 3, 4, 5, 8, 9, 10], "pics1106": [6, 7]}
        )
        self.assertEqual(t["to"], 10)
        self.assertTrue(t["builtAt"])
        self.assertEqual(s["toI"], 10)
        self.assertTrue(s["generatedAt"])
        self.assertEqual(s["version"], 2)
        self.assertEqual([c["id"] for c in s["convs"]], ["gear1106", "pics1106"])  # newest activity first
        g = s["convs"][0]
        self.assertEqual(g["outcome"], "Sold to You")
        self.assertEqual(len(g["synopsis"]), 2)
        self.assertEqual(s["open"][0]["ask"], 8)
        self.assertEqual(s["answered"][0]["ask"], 0)
        self.assertEqual(s["deals"][0]["refs"], [1])
        self.assertEqual(s["mentions"][0]["refs"], [[1]])

    def test_work_advances(self):
        self.first()
        st = self.e.state()
        self.assertEqual(st["base"], 10)
        self.assertEqual(st["stops"], ["mid.10", "mid.9", "mid.8"])
        self.assertEqual(len(r(os.path.join(self.e.work, "all.json"))), 11)
        self.assertEqual(r(os.path.join(self.e.work, "base", "threading.json"))["to"], 10)

    def test_incremental_build(self):
        self.first()
        new = [
            msg(
                11, "Dee", "still available?", h=13, mi=40, r="Ben", q="I have one, $120", pmid="mid.1"
            ),  # parent by Messenger id from history
            msg(12, "Ben", "yes", h=13, mi=41),
            msg(13, "Ana", "also selling a stove", h=13, mi=42),
        ]
        run = self.e.run(new)
        out = self.e.build(
            run,
            {
                "newconvs": [{"id": "stove1106", "title": "Stove"}],
                "join": {"gear1106": [11, 12], "stove1106": [13]},
                "closeOpen": [8],
                "answered": [{"conv": "gear1106", "ask": 11, "answer": "yes", "refs": [12]}],
                "outcome": {"gear1106": "Still available"},
                "dealEdit": {"gear1106": {"text": "30L pack $120, still available", "addRefs": [12]}},
                "bullets": {"stove1106": [["Ana is selling a stove", [13]]]},
            },
        )
        t = r(os.path.join(run, "out", "merged", "threading.json"))
        s = r(os.path.join(run, "out", "merged", "summary.json"))
        self.assertEqual(t["links"]["11"], [1, "r"])
        self.assertEqual(t["links"]["12"], [11, "i"])
        self.assertNotIn("13", t["links"])  # first message of a new conv
        self.assertEqual(s["open"], [])
        self.assertEqual([a["ask"] for a in s["answered"]], [11, 0])
        self.assertEqual(s["deals"][0]["text"], "30L pack $120, still available")
        self.assertEqual(s["deals"][0]["refs"], [1, 12])
        self.assertEqual(s["convs"][0]["id"], "stove1106")
        self.assertEqual(self.e.state()["base"], 13)
        self.assertIn("build ok: #11-#13", out)

    def test_quote_match_latest_wins_and_window(self):
        ms = [msg(0, "Ana", "same words here again"), msg(1, "Ana", "same words here again"), msg(2, "Ben", "ok")]
        self.assertEqual(
            catchup.resolve(dict(msg(3, "Ben", "x"), r="Ana", q="same words here again"), ms), (1, "rq", None)
        )
        far = [msg(0, "Ana", "far away words")]
        self.assertEqual(
            catchup.resolve(dict(msg(301, "Ben", "x"), r="Ana", q="far away words"), far), (None, None, None)
        )
        self.assertEqual(catchup.resolve(dict(msg(300, "Ben", "x"), r="Ana", q="far away words"), far), (0, "rq", None))

    def test_quote_match_you_and_themself(self):
        ms = [msg(0, "You", "my own words here"), msg(1, "Ben", "ben says something")]
        self.assertEqual(catchup.resolve(dict(msg(2, "Ana", "x"), r="you", q="my own words here"), ms), (0, "rq", None))
        self.assertEqual(
            catchup.resolve(dict(msg(2, "Ben", "x"), r="themself", q="ben says something"), ms), (1, "rq", None)
        )

    def test_normalize(self):
        self.assertEqual(catchup._n("🔥🔥 Great   DEAL…"), "great deal")
        self.assertEqual(catchup._n('  "Quoted"  '), '"quoted"')

    def test_minutes(self):
        self.assertEqual(catchup._min(msg(0, "A", h=12, mi=0)) - catchup._min(msg(0, "A", h=0, mi=0)), 12 * 60)
        old = msg(0, "A", d="2025-10-12")
        old["t"] = "October 12, 2025 at 9:00 AM"  # any label form: time by regex
        self.assertEqual(catchup._min(old) % 1440, 9 * 60)


class TestRestore(unittest.TestCase):
    """B2: a build keeps the WORK it started from in WORK/prev; `restore` undoes it so the same RUN can be built again."""

    def setUp(self):
        self.t = tempfile.TemporaryDirectory()
        self.e = Env(self.t.name)
        self.e.seed()
        self.run = self.e.run([msg(0, "Ana", "a"), msg(1, "Ben", "b")])
        self.spec = {"newconvs": [{"id": "a", "title": "A"}], "join": {"a": [0, 1]}}

    def tearDown(self):
        self.t.cleanup()

    def W(self, f):
        return r(os.path.join(self.e.work, f))

    def test_rebuild_without_restore_says_what_to_do(self):
        self.e.build(self.run, self.spec)
        with self.assertRaisesRegex(
            AssertionError,
            r"RUN already built into WORK \(WORK is at #1, RUN ends at #1\)\. To build it again, run: catchup.py restore WORK",
        ):
            self.e.build(self.run, self.spec)

    def test_restore_then_rebuild_with_a_new_spec(self):
        self.e.build(self.run, self.spec)
        self.assertEqual(self.e.state()["base"], 1)
        out = quiet(catchup.restore, self.e.work)
        self.assertIn("restore ok: WORK back at #-1", out)
        self.assertEqual(self.e.state()["base"], -1)
        self.assertEqual(self.W("all.json"), [])
        self.assertEqual(self.W("base/threading.json")["convs"], [])
        self.assertFalse(os.path.exists(os.path.join(self.e.work, "prev")))
        self.e.build(self.run, {"newconvs": [{"id": "b", "title": "B"}], "join": {"b": [0, 1]}})
        self.assertEqual(
            [c["id"] for c in r(os.path.join(self.run, "out", "merged", "threading.json"))["convs"]], ["b"]
        )
        self.assertEqual(self.e.state()["base"], 1)

    def test_restore_only_undoes_the_last_build(self):
        self.e.build(self.run, self.spec)
        run2 = self.e.run([msg(2, "Cy", "c")])
        self.e.build(run2, {"join": {"a": [2]}})
        quiet(catchup.restore, self.e.work)
        self.assertEqual(self.e.state()["base"], 1)
        self.assertEqual(len(self.W("all.json")), 2)
        with self.assertRaisesRegex(AssertionError, "nothing to restore"):
            catchup.restore(self.e.work)

    def test_nothing_to_restore_after_bootstrap(self):
        with self.assertRaisesRegex(AssertionError, "nothing to restore"):
            catchup.restore(self.e.work)

    def test_bootstrap_clears_a_stale_prev(self):
        self.e.build(self.run, self.spec)
        self.assertTrue(os.path.exists(os.path.join(self.e.work, "prev")))
        self.e.seed()
        self.assertFalse(os.path.exists(os.path.join(self.e.work, "prev")))

    def test_rejected_build_leaves_prev_alone(self):
        self.e.build(self.run, self.spec)
        before = self.W("prev/state.json")
        run2 = self.e.run([msg(2, "Cy", "c")])
        with self.assertRaises(AssertionError):
            self.e.build(run2, {"join": {"nope": [2]}})
        self.assertEqual(self.W("prev/state.json"), before)

    def test_cli_restore(self):
        import subprocess

        self.e.build(self.run, self.spec)
        p = subprocess.run(
            [
                sys.executable,
                os.path.join(ROOT, "plugin", "skills", "refresh", "scripts", "catchup.py"),
                "restore",
                self.e.work,
            ],
            capture_output=True,
            text=True,
        )
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("restore ok", p.stdout)


class TestBuildRejects(unittest.TestCase):
    """Every assert fires before anything is written, so WORK never advances on a rejected build."""

    def setUp(self):
        self.t = tempfile.TemporaryDirectory()
        self.e = Env(self.t.name)
        self.e.seed()
        self.new = [msg(0, "Ana", "question here"), msg(1, "Ben", "answer here"), msg(2, "Cy", "more")]
        self.conv = {"newconvs": [{"id": "a", "title": "A"}]}

    def tearDown(self):
        self.t.cleanup()

    def reject(self, spec, pattern="", new=None, meta=None):
        before = self.e.state()
        run = self.e.run(new or self.new, meta)
        with self.assertRaisesRegex(AssertionError, pattern):
            self.e.build(run, spec)
        self.assertEqual(self.e.state(), before, "WORK advanced on a rejected build")
        self.assertFalse(os.path.exists(os.path.join(run, "out")), "RUN/out written on a rejected build")

    def spec(self, **kw):
        return dict(self.conv, join={"a": [0, 1, 2]}, **kw)

    def test_bullet_over_15_words(self):
        self.reject(self.spec(bullets={"a": [[" ".join(["w"] * 16), [0]]]}), "bullet over 15 words")

    def test_bullet_15_words_ok(self):
        run = self.e.run(self.new)
        self.e.build(run, self.spec(bullets={"a": [[" ".join(["w"] * 15), [0]]]}))

    def test_outcome_over_12_words(self):
        self.reject(self.spec(outcome={"a": " ".join(["w"] * 13)}), "outcome over 12 words")
        # F48 (#160): every text problem in one message, so one fix covers them
        many = self.spec(bullets={"a": [[" ".join(["w"] * 16), [0]], ["x", []]]}, outcome={"a": " ".join(["w"] * 13)})
        self.reject(
            many, "3 problems in the spec, all listed:.*bullet over 15 words.*a new bullet needs refs.*outcome over 12"
        )

    def test_joined_twice(self):
        self.reject(
            dict(
                self.conv,
                newconvs=[{"id": "a", "title": "A"}, {"id": "b", "title": "B"}],
                join={"a": [0, 1, 2], "b": [2]},
            ),
            "joined twice",
        )

    def test_unassigned_message(self):
        self.reject(dict(self.conv, join={"a": [0, 1]}), "unassigned or extra")

    def test_extra_message(self):
        self.reject(dict(self.conv, join={"a": [0, 1, 2, 3]}), "unassigned or extra")

    def test_unknown_conv(self):
        self.reject({"join": {"nope": [0, 1, 2]}}, "unknown conv")

    def test_conv_id_exists(self):
        run = self.e.run(self.new)
        self.e.build(run, self.spec())
        self.new = [msg(3, "Ana", "x")]
        self.reject({"newconvs": [{"id": "a", "title": "again"}], "join": {"a": [3]}}, "conv id exists")

    def test_link_must_point_back(self):
        self.reject(self.spec(links={"1": [2, "i"]}), "link must point back")

    def test_key_not_in_conv(self):
        self.reject(dict(newconvs=[{"id": "a", "title": "A", "key": [5]}], join={"a": [0, 1, 2]}), "key not in conv")

    def test_bullet_ref_not_in_conv(self):
        self.reject(
            dict(
                newconvs=[{"id": "a", "title": "A"}, {"id": "b", "title": "B"}],
                join={"a": [0, 1], "b": [2]},
                bullets={"a": [["x", [2]]]},
            ),
            "bullet ref not in conv",
        )

    def test_bullet_without_refs(self):
        self.reject(self.spec(bullets={"a": [["x", []]]}), "bullet ref not in conv")

    def test_open_ask_not_in_conv(self):
        self.reject(
            dict(
                newconvs=[{"id": "a", "title": "A"}, {"id": "b", "title": "B"}],
                join={"a": [0, 1], "b": [2]},
                open=[{"conv": "a", "ask": 2, "to": "anyone"}],
            ),
            "ref not in conv",
        )

    def test_deal_conv_missing(self):
        self.reject(self.spec(deals=[{"conv": "zzz", "text": "x", "refs": [0]}]), "deal conv missing")

    def test_meta_not_updated_by_import(self):
        self.reject(self.spec(), "meta/chat not updated", meta={"lastI": -1, "anchorMids": ["x"]})

    def test_new_messages_not_consecutive(self):
        self.reject(dict(self.conv, join={"a": [0, 2]}), "", new=[msg(0, "Ana"), msg(2, "Ben")])

    def test_stored_copy_differs(self):
        run = self.e.run(self.new)
        self.e.build(run, self.spec())
        self.e.msgs[1] = dict(self.e.msgs[1], b="edited after the fact")  # the RUN chunk disagrees with WORK
        self.new = [msg(3, "Ana", "x")]
        self.reject({"join": {"a": [3]}}, "stored copy differs")


class TestBugFixes(unittest.TestCase):
    """Regression tests for fixed docs/BACKLOG.md bugs (B1, B3, B4, B5, B11 fixed in v1.2.1)."""

    def setUp(self):
        self.t = tempfile.TemporaryDirectory()
        self.e = Env(self.t.name)
        self.e.seed()

    def tearDown(self):
        self.t.cleanup()

    def test_B1_note_filled_for_new_pages(self):
        run = self.e.run([msg(0, "Ana", "a"), msg(1, "Ben", "b", r="Ana", q="a", pi=0)])
        self.e.build(run, {"newconvs": [{"id": "a", "title": "A"}], "join": {"a": [0, 1]}})
        self.assertIn("reply links", r(os.path.join(run, "out", "merged", "threading.json"))["note"])

    def test_B3_dealEdit_without_deal_is_a_clear_error(self):
        run = self.e.run([msg(0, "Ana", "a")])
        with self.assertRaises(AssertionError):
            self.e.build(
                run, {"newconvs": [{"id": "a", "title": "A"}], "join": {"a": [0]}, "dealEdit": {"a": {"text": "x"}}}
            )

    def test_B4_cross_conversation_link_flagged(self):
        run = self.e.run([msg(0, "Ana", "a"), msg(1, "Ben", "b")])
        out = self.e.build(
            run,
            {
                "newconvs": [{"id": "a", "title": "A"}, {"id": "b", "title": "B"}],
                "join": {"a": [0], "b": [1]},
                "links": {"1": [0, "i"]},
            },
        )
        self.assertIn("WARN", out)

    def test_B5_unfound_reply_left_unlinked(self):
        run = self.e.run([msg(0, "Ana", "a"), msg(1, "Ben", "b", r="Zed", q="something from before the window")])
        self.e.build(run, {"newconvs": [{"id": "a", "title": "A"}], "join": {"a": [0, 1]}})
        self.assertNotIn("1", r(os.path.join(run, "out", "merged", "threading.json"))["links"])

    def test_B11_messenger_link_to_message_zero(self):
        # pi=0 is falsy, so a Messenger reply link to #0 is ignored and the quote/photo fallback runs instead.
        run = self.e.run(
            [
                msg(0, "Ana", "", p="5"),
                msg(1, "Ana", "other photo", p="6"),
                msg(2, "Ben", "love it", r="Ana", q="Photo", pi=0),
            ]
        )
        self.e.build(run, {"newconvs": [{"id": "a", "title": "A"}], "join": {"a": [0, 1, 2]}})
        self.assertEqual(r(os.path.join(run, "out", "merged", "threading.json"))["links"]["2"], [0, "r"])

    def test_B1_note_keeps_an_old_custom_note(self):
        e = Env(tempfile.mkdtemp(dir=self.t.name))
        e.seed(threading={"convs": [], "links": {}, "to": -1, "note": "Imported from the old page"})
        run = e.run([msg(0, "Ana", "a")])
        e.build(run, {"newconvs": [{"id": "a", "title": "A"}], "join": {"a": [0]}})
        self.assertEqual(
            r(os.path.join(run, "out", "merged", "threading.json"))["note"],
            "0 reply links read straight from Messenger; 0 matched by their quoted text and 0 (replies to photos) by best match. Imported from the old page",
        )

    def test_B1_note_counts_update_on_the_next_build(self):
        run = self.e.run([msg(0, "Ana", "a"), msg(1, "Ben", "b", r="Ana", q="a", pi=0)])
        self.e.build(run, {"newconvs": [{"id": "a", "title": "A"}], "join": {"a": [0, 1]}})
        run = self.e.run([msg(2, "Cy", "c", r="Ben", q="b", pi=1)])
        self.e.build(run, {"join": {"a": [2]}})
        self.assertTrue(
            r(os.path.join(run, "out", "merged", "threading.json"))["note"].startswith(
                "2 reply links read straight from Messenger"
            )
        )

    def test_B3_dealEdit_needs_index_when_ambiguous(self):
        run = self.e.run([msg(0, "Ana", "a"), msg(1, "Ben", "b")])
        deals = [
            {"kind": "sale", "tag": "x", "conv": "a", "text": "one", "refs": [0]},
            {"kind": "sale", "tag": "y", "conv": "a", "text": "two", "refs": [1]},
        ]
        self.e.build(run, {"newconvs": [{"id": "a", "title": "A"}], "join": {"a": [0, 1]}, "deals": deals})
        run = self.e.run([msg(2, "Cy", "c")])
        with self.assertRaisesRegex(AssertionError, '2 deals in a; add "index"'):
            self.e.build(run, {"join": {"a": [2]}, "dealEdit": {"a": {"text": "z"}}})
        self.e.build(run, {"join": {"a": [2]}, "dealEdit": {"a": {"text": "two, sold", "index": 1, "addRefs": [2]}}})
        d = r(os.path.join(run, "out", "merged", "summary.json"))["deals"]
        self.assertEqual([x["text"] for x in d], ["one", "two, sold"])
        self.assertEqual(d[1]["refs"], [1, 2])

    def test_B4_unknown_link_type_refused(self):
        run = self.e.run([msg(0, "Ana", "a"), msg(1, "Ben", "b")])
        with self.assertRaisesRegex(AssertionError, "link type must be one of"):
            self.e.build(
                run, {"newconvs": [{"id": "a", "title": "A"}], "join": {"a": [0, 1]}, "links": {"1": [0, "x"]}}
            )

    def test_B4_same_conversation_link_has_no_warning(self):
        run = self.e.run([msg(0, "Ana", "a"), msg(1, "Ben", "b")])
        self.assertNotIn(
            "crosses",
            self.e.build(
                run, {"newconvs": [{"id": "a", "title": "A"}], "join": {"a": [0, 1]}, "links": {"1": [0, "i"]}}
            ),
        )

    def test_B5_no_guess_line_for_unfound_reply(self):
        run = self.e.run([msg(0, "Ana", "a"), msg(1, "Ben", "b", r="Zed", q="something from before the window")])
        out = self.e.build(run, {"newconvs": [{"id": "a", "title": "A"}], "join": {"a": [0, 1]}})
        self.assertIn("WARN reply parent not found 1 - left unlinked", out)
        self.assertNotIn("GUESS 1", out)

    def test_noreplyline_is_a_check_not_a_guess(self):
        """Helper 2.0: a Messenger reply whose "X replied to Y" line couldn't be read (perr noreplyline, no r) is a CHECK
        and stays unlinked, never a GUESS of the previous message."""
        run = self.e.run([msg(0, "Ana", "Selling my tent"), msg(1, "Ben", "how much?", perr="noreplyline")])
        out = self.e.build(run, {"newconvs": [{"id": "a", "title": "A"}], "join": {"a": [0, 1]}})
        self.assertIn("CHECK reply with no readable reply line 1", out)
        self.assertNotIn("GUESS 1", out)
        t = r(os.path.join(self.e.work, "base", "threading.json"))
        self.assertNotIn("1", t["links"])

    def test_C5_timestamp_format(self):
        self.assertRegex(catchup._ts(), r"^(Mon|Tue|Wed|Thu|Fri|Sat|Sun) [A-Z][a-z]{2} \d{1,2}, \d{1,2}:\d\d [AP]M$")


class TestOpensMidThought(unittest.TestCase):
    """B93 (#174): a new conversation whose first message has no link, minutes after the chat's previous message in
    another conversation, gets a WARN saying how to link it or confirm a new topic."""

    SPEC = {"newconvs": [{"id": "sale", "title": "Sale"}, {"id": "hike", "title": "Hike"}], "join": {}}

    def setUp(self):
        self.t = tempfile.TemporaryDirectory()
        self.e = Env(self.t.name)
        self.e.seed()
        run = self.e.run([msg(0, "Ana", "Selling my stove, $30", mi=0)])
        self.e.build(run, {"newconvs": [{"id": "stove", "title": "Stove"}], "join": {"stove": [0]}})

    def tearDown(self):
        self.t.cleanup()

    def build(self, new, extra=None, join=None):
        run = self.e.run(new)
        spec = dict(copy.deepcopy(self.SPEC), join=join or {"sale": [1], "hike": [2]}, **(extra or {}))
        spec["newconvs"] = [c for c in spec["newconvs"] if c["id"] in spec["join"]]
        return self.e.build(run, spec)

    def test_warns_when_the_previous_message_is_minutes_before(self):
        out = self.build([msg(1, "Ben", "Is it the two-burner one?", mi=10), msg(2, "Ana", "yes, two burners", mi=12)])
        self.assertIn(
            "WARN #2 opens hike with no link, 2 min after #1 in sale | Ana: yes, two burners  <=  Ben: Is it the "
            'two-burner one?. If it picks up from #1, set "links" {"2": [1, "i"]}',
            out,
        )
        self.assertIn(
            'A new topic: set "links" {"2": null}, restore WORK and build again: the page then shows nothing above it',
            out,
        )
        self.assertNotIn("WARN #1", out)  # #0 is 10 minutes before #1
        self.assertNotIn("2", r(os.path.join(self.e.work, "base", "threading.json"))["links"])

    def test_five_minutes_is_near_six_is_not(self):
        out = self.build([msg(1, "Ben", "a", mi=10), msg(2, "Cy", "b", mi=15)])
        self.assertIn("WARN #2 opens hike with no link, 5 min after #1", out)
        quiet(catchup.restore, self.e.work)
        self.e.msgs = self.e.msgs[:1]
        out = self.build([msg(1, "Ben", "a", mi=10), msg(2, "Cy", "b", mi=16)])
        self.assertNotIn("opens hike", out)

    def test_previous_message_from_an_earlier_build(self):
        out = self.build([msg(1, "Ben", "How much for the stove?", mi=2)], join={"hike": [1]})
        self.assertIn("WARN #1 opens hike with no link, 2 min after #0 in stove", out)

    def test_null_link_confirms_a_new_topic(self):
        out = self.build([msg(1, "Ben", "a", mi=10), msg(2, "Ana", "b", mi=11)], {"links": {"2": None}})
        self.assertNotIn("opens hike", out)
        self.assertEqual(self.roots(), [2])  # B139: the page then shows no "Just before" over it

    def roots(self):
        return r(os.path.join(self.e.work, "base", "threading.json")).get("roots")

    def test_unreviewed_opener_is_not_a_root(self):
        """B139: a first message nobody gave a link or a null keeps "Just before" on the page: no roots."""
        self.build([msg(1, "Ben", "a", mi=10), msg(2, "Ana", "b", mi=11)])
        self.assertIsNone(self.roots())

    def test_only_a_null_link_is_a_root_a_real_link_is_not(self):
        self.build([msg(1, "Ben", "a", mi=10), msg(2, "Ana", "b", mi=11)], {"links": {"2": [1, "i"]}})
        self.assertIsNone(self.roots())

    def test_a_null_for_a_later_message_of_a_conversation_is_recorded_too(self):
        """The page only uses a root that opens its conversation, and a later move can make one, so every null counts."""
        self.build(
            [msg(1, "Ben", "a", mi=10), msg(2, "Ana", "b", mi=11), msg(3, "Cy", "c", mi=12)],
            {"links": {"2": None, "3": None}},
            join={"sale": [1, 3], "hike": [2]},
        )
        self.assertEqual(self.roots(), [2, 3])

    def relink(self, spec):
        run = self.e.run([msg(3, "Cy", "c", mi=40)])
        self.e.listing(run)
        p = os.path.join(self.t.name, "rl.json")
        w(p, spec)
        return quiet(catchup.relink, self.e.work, run, p)

    def test_relink_null_records_a_root_for_an_opener_built_before(self):
        """B139: an opener built with a guessed link (or none) becomes a deliberate new topic by relink null."""
        self.build([msg(1, "Ben", "a", mi=10), msg(2, "Ana", "b", mi=11)], {"links": {"2": [1, "i"]}})
        self.assertIsNone(self.roots())
        self.relink({"relink": {"2": None}})
        t = r(os.path.join(self.e.work, "base", "threading.json"))
        self.assertEqual(t.get("roots"), [2])
        self.assertNotIn("2", t["links"])

    def test_relink_to_a_parent_clears_the_root(self):
        self.build([msg(1, "Ben", "a", mi=10), msg(2, "Ana", "b", mi=11)], {"links": {"2": None}})
        self.assertEqual(self.roots(), [2])
        self.relink({"relink": {"2": [1, "i"]}})
        self.assertIsNone(self.roots())  # no empty list left behind
        self.assertEqual(r(os.path.join(self.e.work, "base", "threading.json"))["links"]["2"], [1, "i"])

    def test_a_relink_of_another_message_leaves_the_roots_alone(self):
        self.build(
            [msg(1, "Ben", "a", mi=10), msg(2, "Ana", "b", mi=11)],
            {"links": {"2": None}},
            join={"sale": [1], "hike": [2]},
        )
        self.relink({"relink": {"1": [0, "i"]}})
        self.assertEqual(self.roots(), [2])

    def test_rollback_trims_roots_above_the_message(self):
        th = {"convs": [], "links": {"3": [1, "r"], "9": [4, "r"]}, "to": 12, "roots": [2, 5, 11]}
        self.assertEqual(catchup._rollback(th, 5)["roots"], [2, 5])
        th = {"convs": [], "links": {}, "to": 12}
        self.assertNotIn("roots", catchup._rollback(th, 5))

    def test_root_helper_keeps_them_sorted_unique_and_never_leaves_an_empty_list(self):
        t = {}
        catchup._root(t, 7, True)
        catchup._root(t, 3, True)
        catchup._root(t, 7, True)
        self.assertEqual(t["roots"], [3, 7])
        catchup._root(t, 3, False)
        catchup._root(t, 7, False)
        self.assertNotIn("roots", t)
        catchup._root(t, 9, False)
        self.assertNotIn("roots", t)

    def test_set_link_is_quoted_above(self):
        out = self.build([msg(1, "Ben", "a", mi=10), msg(2, "Ana", "b", mi=11)], {"links": {"2": [1, "i"]}})
        self.assertNotIn("with no link", out)
        self.assertIn(
            "WARN link 2 -> 1 crosses conversations (hike -> sale); the page shows 2 as a new thread. Join them, or set "
            '"links"; #2 opens hike, so the page quotes #1 above it: keep it if hike picks up from there',
            out,
        )
        self.assertEqual(r(os.path.join(self.e.work, "base", "threading.json"))["links"]["2"], [1, "i"])

    def test_no_warning_inside_a_conversation_or_for_an_unfound_reply(self):
        out = self.build([msg(1, "Ben", "a", mi=10), msg(2, "Ana", "b", mi=11)], join={"sale": [1, 2]})
        self.assertNotIn("opens", out)
        quiet(catchup.restore, self.e.work)
        self.e.msgs = self.e.msgs[:1]
        out = self.build([msg(1, "Ben", "a", mi=10), msg(2, "Ana", "b", mi=11, r="Zed", q="from before")])
        self.assertIn("WARN reply parent not found 2", out)
        self.assertNotIn("opens hike", out)

    def test_a_later_message_of_the_conversation_is_not_flagged(self):
        out = self.build(
            [msg(1, "Ben", "a", mi=10), msg(2, "Ana", "b", mi=11), msg(3, "Cy", "c", mi=12)],
            {"links": {"2": None, "3": None}},
            join={"sale": [1, 3], "hike": [2]},
        )
        self.assertNotIn("opens", out)

    def test_relink_of_a_first_message_says_the_page_quotes_it(self):
        self.build([msg(1, "Ben", "a", mi=10), msg(2, "Ana", "b", mi=11)], {"links": {"2": None}})
        run = self.e.run([msg(3, "Cy", "c", mi=40)])
        self.e.listing(run)
        p = os.path.join(self.t.name, "rl.json")
        w(p, {"relink": {"2": [1, "i"]}})
        out = quiet(catchup.relink, self.e.work, run, p)
        self.assertIn("crosses conversations (hike -> sale)", out)
        self.assertIn("#2 opens hike, so the page quotes #1 above it", out)


class TestReviewFixes(unittest.TestCase):
    """B13, B18, B21 (v1.5.0), from the independent review of v1.4.1."""

    def setUp(self):
        self.t = tempfile.TemporaryDirectory()
        self.e = Env(self.t.name)
        self.e.seed()

    def tearDown(self):
        self.t.cleanup()

    # B13: short quotes
    def test_B13_short_quote_never_matches_inside_another_word(self):
        ms = [msg(0, "Ana", "it looks great")]
        self.assertEqual(catchup.resolve(dict(msg(1, "Ben", "x"), r="Ana", q="ok"), ms), (None, None, None))

    def test_B13_short_quote_needs_the_same_text_and_is_flagged(self):
        ms = [msg(0, "Ana", "ok"), msg(1, "Ana", "Yes please, the blue one")]
        self.assertEqual(
            catchup.resolve(dict(msg(2, "Ben", "x"), r="Ana", q="ok"), ms), (0, "rq", "short quote, same text")
        )
        self.assertEqual(catchup.resolve(dict(msg(2, "Ben", "x"), r="Ana", q="Yes"), ms), (None, None, None))

    def test_B13_long_quote_found_inside_is_flagged(self):
        ms = [msg(0, "Ana", "@Ben meet at the trailhead at nine")]
        pr = catchup.resolve(dict(msg(1, "Ben", "x"), r="Ana", q="meet at the trailhead at nine"), ms)
        self.assertEqual(pr[:2], (0, "rq"))
        self.assertTrue(pr[2])

    def test_B13_build_prints_CHECK_for_doubtful_matches(self):
        run = self.e.run([msg(0, "Ana", "ok"), msg(1, "Ben", "great", r="Ana", q="ok")])
        out = self.e.build(run, {"newconvs": [{"id": "a", "title": "A"}], "join": {"a": [0, 1]}})
        self.assertIn("CHECK quote match (short quote, same text) 1 -> 0", out)

    # B18: validations
    def first(self):
        run = self.e.run([msg(0, "Ana", "selling a stove"), msg(1, "Ben", "how much?"), msg(2, "You", "me too")])
        self.e.build(
            run,
            {
                "newconvs": [{"id": "a", "title": "A"}, {"id": "b", "title": "B"}],
                "join": {"a": [0, 1], "b": [2]},
                "open": [{"conv": "a", "ask": 1, "to": "Ana"}],
            },
        )

    def rej(self, spec, pat):
        run = self.e.run([msg(3, "Cy", "c")])
        with self.assertRaisesRegex(AssertionError, pat):
            self.e.build(run, dict({"join": {"a": [3]}}, **spec))

    def test_B18_deal_needs_refs_in_its_conversation(self):
        self.first()
        self.rej({"deals": [{"kind": "sale", "tag": "x", "conv": "a", "text": "t", "refs": []}]}, "deal refs must be")

    def test_B18_deal_ref_outside_conversation(self):
        self.first()
        self.rej({"deals": [{"kind": "sale", "tag": "x", "conv": "a", "text": "t", "refs": [2]}]}, "deal refs must be")

    def test_B18_mention_of_your_own_message(self):
        self.first()
        self.rej({"mentions": [{"note": "n", "refs": [[2]]}]}, "mention ref must be")

    def test_B18_mention_of_a_missing_message(self):
        self.first()
        self.rej({"mentions": [{"note": "n", "refs": [[99]]}]}, "mention ref must be")

    def test_B18_closeOpen_must_match(self):
        self.first()
        self.rej({"closeOpen": [0]}, "no open question asks at #0")

    def test_B18_open_question_listed_twice(self):
        self.first()
        self.rej({"open": [{"conv": "a", "ask": 1, "to": "Ana"}]}, "already open")

    def test_B18_dealEdit_addRefs_in_conversation(self):
        run = self.e.run([msg(0, "Ana", "a"), msg(1, "Ben", "b")])
        self.e.build(
            run,
            {
                "newconvs": [{"id": "a", "title": "A"}, {"id": "b", "title": "B"}],
                "join": {"a": [0], "b": [1]},
                "deals": [{"kind": "sale", "tag": "x", "conv": "a", "text": "t", "refs": [0]}],
            },
        )
        run = self.e.run([msg(2, "Cy", "c")])
        with self.assertRaisesRegex(AssertionError, "addRefs must be in"):
            self.e.build(run, {"join": {"b": [2]}, "dealEdit": {"a": {"addRefs": [1]}}})

    def test_B18_valid_close_and_reopen_in_one_build(self):
        self.first()
        run = self.e.run([msg(3, "Ana", "80 dollars")])
        self.e.build(
            run,
            {"join": {"a": [3]}, "closeOpen": [1], "answered": [{"conv": "a", "ask": 1, "answer": "$80", "refs": [3]}]},
        )
        self.assertEqual(r(os.path.join(run, "out", "merged", "summary.json"))["open"], [])

    # B21: stored but never built
    def seed_partly_built(self):
        e = Env(tempfile.mkdtemp(dir=self.t.name))
        ms = [msg(i, "Ana" if i % 2 else "Ben", "m%d" % i, mi=i % 60) for i in range(90)]
        th = {"convs": [{"id": "a", "title": "A", "members": list(range(80))}], "links": {}, "to": 79, "note": ""}
        sm = {
            "version": 2,
            "convs": [{"id": "a", "tag": "", "synopsis": [], "outcome": "", "key": []}],
            "open": [],
            "answered": [],
            "deals": [],
            "mentions": [],
            "toI": 79,
        }
        out = e.seed(ms, threading=th, summary=sm)
        return e, out

    def test_B21_bootstrap_bases_on_what_was_built(self):
        e, out = self.seed_partly_built()
        self.assertEqual(e.state()["base"], 79)
        self.assertIn("#80-#89 are stored but not built yet", out)
        self.assertEqual(len(r(os.path.join(e.work, "all.json"))), 80)

    def test_B21_run_missing_the_unbuilt_messages_names_the_chunks(self):
        e, _ = self.seed_partly_built()
        e.msgs = e.msgs[:90]
        run = os.path.join(e.d, "runX")
        new = [msg(i, "Cy", "n%d" % i, mi=i % 60) for i in range(90, 96)]
        e.msgs += new
        e._chunks(run, 90)  # only c0082 (82-95) fetched
        w(
            os.path.join(run, "meta", "chat.json"),
            {"lastI": 95, "anchorMids": ["mid.93", "mid.94", "mid.95"], "chunkSize": 82},
        )
        p = os.path.join(e.d, "s.json")
        w(p, {"join": {"a": list(range(80, 96))}})
        # c0082 covers 82-95, so 80-81 (in c0000) are missing
        with self.assertRaisesRegex(
            AssertionError, r"RUN is missing #80-#81 \(stored, not built yet\): fetch chunks/c0000 into RUN too"
        ):
            quiet(catchup.build, e.work, run, p)

    def test_B21_full_run_threads_the_unbuilt_messages(self):
        e, _ = self.seed_partly_built()
        e.msgs = e.msgs[:90]
        run = os.path.join(e.d, "runY")
        new = [msg(i, "Cy", "n%d" % i, mi=i % 60) for i in range(90, 96)]
        e.msgs += new
        e._chunks(run, 80)
        e.listing(run)
        w(os.path.join(run, "meta", "chat.json"), {"lastI": 95, "anchorMids": ["mid.93", "mid.94", "mid.95"]})
        p = os.path.join(e.d, "s.json")
        w(p, {"join": {"a": list(range(80, 96))}})
        out = quiet(catchup.build, e.work, run, p)
        self.assertIn("build ok: #80-#95", out)
        self.assertEqual(
            r(os.path.join(run, "out", "merged", "threading.json"))["convs"][0]["members"], list(range(96))
        )


class TestReview2Fixes(unittest.TestCase):
    """B22, B23, B29 (v1.5.1), from the second independent review."""

    def setUp(self):
        self.t = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.t.cleanup()

    def test_B22_bootstrap_with_chunks_ahead_of_meta(self):
        e = Env(self.t.name)
        ms = [msg(i, "Ana", "m%d" % i) for i in range(7)]
        th = {"convs": [{"id": "a", "title": "A", "members": [0, 1, 2, 3]}], "links": {}, "to": 3, "note": ""}
        sm = {
            "version": 2,
            "convs": [{"id": "a", "tag": "", "synopsis": [], "outcome": "", "key": []}],
            "open": [],
            "answered": [],
            "deals": [],
            "mentions": [],
            "toI": 3,
        }
        out = e.seed(
            ms, threading=th, summary=sm, meta={"lastI": 3, "anchorMids": ["mid.1", "mid.2", "mid.3"]}
        )  # chunks hold #0-#6, meta says #3
        self.assertEqual(e.state()["base"], 3)
        self.assertIn("#4-#6 are saved but not counted in meta/chat yet", out)
        self.assertEqual(len(r(os.path.join(e.work, "all.json"))), 4)
        run = os.path.join(e.d, "runR")
        e.msgs = ms
        e._chunks(run, 4)  # after the REPAIRED paste: chunk + repaired meta/chat
        e.listing(run)
        w(os.path.join(run, "meta", "chat.json"), {"lastI": 6, "anchorMids": ["mid.4", "mid.5", "mid.6"]})
        p = os.path.join(e.d, "s.json")
        w(p, {"join": {"a": [4, 5, 6]}})
        out = quiet(catchup.build, e.work, run, p)
        self.assertIn("build ok: #4-#6", out)

    def test_B22_meta_ahead_of_chunks_is_still_refused(self):
        e = Env(self.t.name)
        with self.assertRaisesRegex(AssertionError, "is ahead of the newest saved message"):
            e.seed([msg(0, "Ana")], meta={"lastI": 5})

    def test_B23_nothing_left_after_a_fresh_bootstrap(self):
        e = Env(self.t.name)
        e.seed()
        run = e.run([msg(0, "Ana", "a"), msg(1, "Ben", "b")])
        e.build(run, {"newconvs": [{"id": "a", "title": "A"}], "join": {"a": [0, 1]}})
        e2 = Env(tempfile.mkdtemp(dir=self.t.name))
        th = r(os.path.join(run, "out", "merged", "threading.json"))
        sm = r(os.path.join(run, "out", "merged", "summary.json"))
        e2.seed(e.msgs, threading=th, summary=sm)  # the other session already built #0-#1
        p = os.path.join(e2.d, "s.json")
        w(p, {"join": {"a": [0, 1]}})
        with self.assertRaisesRegex(AssertionError, "nothing left to build: WORK already covers RUN"):
            quiet(catchup.build, e2.work, run, p)

    def test_B29_reply_to_yourself(self):
        ms = [msg(0, "You", "my own long message here"), msg(1, "Ana", "other")]
        self.assertEqual(
            catchup.resolve(dict(msg(2, "You", "x"), r="yourself", q="my own long message here"), ms), (0, "rq", None)
        )


class TestReview3Fixes(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.t.cleanup()

    def test_B34_run_with_no_chunks_names_what_to_fetch(self):
        e = Env(self.t.name)
        ms = [msg(i, "Ana", "m%d" % i) for i in range(8)]
        th = {"convs": [{"id": "a", "title": "A", "members": list(range(6))}], "links": {}, "to": 5, "note": ""}
        sm = {
            "version": 2,
            "convs": [{"id": "a", "tag": "", "synopsis": [], "outcome": "", "key": []}],
            "open": [],
            "answered": [],
            "deals": [],
            "mentions": [],
            "toI": 5,
        }
        out = e.seed(ms, threading=th, summary=sm)
        self.assertIn("the next RUN must include chunks/c0000", out)
        run = os.path.join(e.d, "runN")
        w(os.path.join(run, "meta", "chat.json"), {"lastI": 7, "anchorMids": ["mid.5", "mid.6", "mid.7"]})
        os.makedirs(os.path.join(run, "chunks"))
        p = os.path.join(e.d, "s.json")
        w(p, {"join": {"a": [6, 7]}})
        with self.assertRaisesRegex(
            AssertionError, r"RUN is missing #6-#7 \(stored, not built yet\): fetch chunks/c0000 into RUN too"
        ):
            quiet(catchup.build, e.work, run, p)

    def test_B34_nothing_to_build_with_empty_run(self):
        e = Env(self.t.name)
        e.seed([msg(0, "Ana", "a")])
        run = os.path.join(e.d, "runE")
        w(os.path.join(run, "meta", "chat.json"), {"lastI": 0, "anchorMids": ["mid.0"]})
        os.makedirs(os.path.join(run, "chunks"))
        p = os.path.join(e.d, "s.json")
        w(p, {"join": {}})
        with self.assertRaisesRegex(AssertionError, "nothing to build"):
            quiet(catchup.build, e.work, run, p)


class TestRelink(unittest.TestCase):
    """F3: correct the link on a message an earlier build already threaded, in a build spec or on its own."""

    def setUp(self):
        self.t = tempfile.TemporaryDirectory()
        self.e = Env(self.t.name)
        self.e.seed()
        self.e.build(self.e.run(SCENARIO), SPEC)  # built #0-#10: 1 -> 0 i, 2 -> 1 c, 9 unlinked, 10 -> 5 i

    def tearDown(self):
        self.t.cleanup()

    def relink(self, spec):
        """A relink as SKILL.md has it: `list threading` into a fresh RUN, then relink; -> (printout, RUN/out)."""
        p = os.path.join(self.t.name, "relink.json")
        w(p, spec)
        run = os.path.join(self.t.name, "rrun")
        shutil.rmtree(run, ignore_errors=True)
        self.e.listing(run)
        return quiet(catchup.relink, self.e.work, run, p), os.path.join(run, "out")

    def test_relink_in_a_build_spec(self):
        run = self.e.run([msg(11, "Dee", "later", h=13, mi=40)])
        out = self.e.build(run, {"join": {"gear1106": [11]}, "relink": {"2": [0, "i"], "9": [8, "i"]}})
        self.assertIn("RELINK 2 -> 0 i", out)
        self.assertIn("RELINK 9 -> 8 i", out)
        links = r(os.path.join(run, "out", "merged", "threading.json"))["links"]
        self.assertEqual((links["2"], links["9"], links["11"][0]), ([0, "i"], [8, "i"], 10))

    def test_relink_on_its_own(self):
        out, d = self.relink({"relink": {"10": None, "2": [0, "i"]}})
        self.assertIn("UNLINK 10", out)
        self.assertIn("relink ok: 2 change(s)", out)
        t = r(os.path.join(d, "merged", "threading.json"))
        self.assertNotIn("10", t["links"])
        self.assertEqual(t["links"]["2"], [0, "i"])
        self.assertEqual(r(os.path.join(self.e.work, "base", "threading.json")), t, "WORK's base follows")
        self.assertTrue(t["builtAt"])
        self.assertRegex(t["note"], r"^\d+ reply links read straight from Messenger")
        quiet(catchup.restore, self.e.work)  # a refused write: undo
        self.assertEqual(r(os.path.join(self.e.work, "base", "threading.json"))["links"]["10"], [5, "i"])

    def test_relink_rejects(self):
        for spec, msg_re in (
            ({"relink": {"11": [0, "i"]}}, r"only messages already built \(through #10\)"),
            ({"relink": {"5": [7, "i"]}}, "earlier stored message"),
            ({"relink": {"5": [0, "x"]}}, "link type must be one of"),
            ({"relink": {"5": [0, "i"]}, "join": {}}, 'takes only a non-empty "relink"'),
        ):
            before = r(os.path.join(self.e.work, "base", "threading.json"))
            with self.assertRaisesRegex(AssertionError, msg_re):
                self.relink(spec)
            self.assertEqual(r(os.path.join(self.e.work, "base", "threading.json")), before, "WORK untouched")

    def test_relink_across_conversations_warns(self):
        out, _ = self.relink({"relink": {"7": [5, "i"]}})  # 7 is in pics1106, 5 in gear1106
        self.assertIn("WARN link 7 -> 5 crosses conversations (pics1106 -> gear1106)", out)


class TestLateReactions(unittest.TestCase):
    """B69: the page updates a stored message's reactions (x, xw) in place; a build takes that, a relink closes the
    question a reaction answered with nothing new to build, and `recheck` gives the helper its arguments."""

    def setUp(self):
        self.t = tempfile.TemporaryDirectory()
        self.e = Env(self.t.name)
        self.e.seed()
        # #8 (Ana, "new topic") is an open question; the mention is on #7 (Ben, in the photo thread, where you wrote
        # nothing), so the build leaves it open (SPEC's own mention on #1 is settled by your reply #3, B107)
        self.e.build(self.e.run(SCENARIO), dict(SPEC, mentions=[{"note": "Ben asked about the photo", "refs": [[7]]}]))

    def tearDown(self):
        self.t.cleanup()

    def test_a_build_takes_reactions_the_page_updated(self):
        self.e.msgs[8] = dict(self.e.msgs[8], x="1 👍", xw=[["You", "👍"]])  # updated in its chunk after it was built
        self.e.msgs[2] = dict(self.e.msgs[2], x="1 ❤️")
        run = self.e.run([msg(11, "Dee", "later", h=13, mi=40)])
        out = self.e.build(run, {"join": {"gear1106": [11]}})
        self.assertIn("RX 8 (Ana: new topic) reactions changed: 👍 You -> an open question", out)
        self.assertNotIn("RX 2 ", out, "#2 is neither an open question nor a mention")
        al = r(os.path.join(self.e.work, "all.json"))
        self.assertEqual((al[8]["x"], al[8]["xw"], al[2]["x"]), ("1 👍", [["You", "👍"]], "1 ❤️"))
        self.assertEqual(len(al), 12)

    def test_closing_it_in_the_same_build_prints_nothing(self):
        self.e.msgs[8] = dict(self.e.msgs[8], x="1 👍", xw=[["You", "👍"]])
        run = self.e.run([msg(11, "Dee", "later", h=13, mi=40)])
        ans = [{"conv": "gear1106", "ask": 8, "answer": "You: 👍 (reaction)", "refs": [8]}]
        out = self.e.build(run, {"join": {"gear1106": [11]}, "closeOpen": [8], "answered": ans})
        self.assertNotIn("RX 8", out)
        self.assertEqual(r(os.path.join(run, "out", "merged", "summary.json"))["open"], [])

    def test_anything_else_changed_is_still_refused(self):
        self.e.msgs[8] = dict(self.e.msgs[8], x="1 👍", b="edited")
        run = self.e.run([msg(11, "Dee", "later", h=13, mi=40)])
        with self.assertRaisesRegex(AssertionError, "stored copy differs"):
            self.e.build(run, {"join": {"gear1106": [11]}})

    def relink(self, spec):
        p = os.path.join(self.t.name, "relink.json")
        w(p, spec)
        run = os.path.join(self.t.name, "rrun")
        shutil.rmtree(run, ignore_errors=True)
        self.e.listing(run)
        return quiet(catchup.relink, self.e.work, run, p), os.path.join(run, "out")

    def test_relink_closes_a_question_with_nothing_new(self):
        ans = [{"conv": "gear1106", "ask": 8, "answer": "You: 👍 (reaction)", "refs": [8]}]
        out, d = self.relink({"closeOpen": [8], "answered": ans})
        self.assertIn("relink ok: 0 change(s), 1 question(s) closed", out)
        s = r(os.path.join(d, "merged", "summary.json"))
        self.assertEqual(s["open"], [])
        self.assertEqual(s["answered"][0], ans[0])
        self.assertEqual(len(s["answered"]), 2)
        self.assertEqual(r(os.path.join(self.e.work, "base", "summary.json")), s, "WORK's base follows")

    def test_relink_close_rejects(self):
        for spec, msg_re in (
            ({"closeOpen": [3]}, "no open question asks at #3"),
            ({"answered": [{"conv": "gear1106", "ask": 8, "answer": "x", "refs": [8]}]}, "with its"),
            ({"closeOpen": [8], "open": []}, 'takes only a non-empty "relink"'),
        ):
            before = r(os.path.join(self.e.work, "base", "summary.json"))
            with self.assertRaisesRegex(AssertionError, msg_re):
                self.relink(spec)
            self.assertEqual(r(os.path.join(self.e.work, "base", "summary.json")), before, "WORK untouched")

    def test_a_mention_answered_by_your_reaction_is_settled(self):
        # B107: the build settles a reaction of yours in xw itself (no `settle` by hand), so the page needn't read xw
        self.e.msgs[7] = dict(self.e.msgs[7], x="1 👍", xw=[["You", "👍"]])  # #7 is the mention
        run = self.e.run([msg(11, "Dee", "later", h=13, mi=40)])
        out = self.e.build(run, {"join": {"gear1106": [11]}})
        self.assertIn("SETTLED 7 by your reaction 👍", out)
        self.assertIn(", 1 mention(s) settled", out)
        self.assertNotIn("RX 7", out)
        ms = r(os.path.join(run, "out", "merged", "summary.json"))["mentions"]
        self.assertEqual(ms, [{"note": "Ben asked about the photo", "refs": [[7]], "answered": "You: 👍 (reaction)"}])
        self.assertEqual(self.recheck(11, None, None, None)["rxIds"], ["mid.8"], "a settled mention isn't rechecked")

    def test_someone_elses_reaction_on_a_mention_is_named_not_settled(self):
        self.e.msgs[7] = dict(self.e.msgs[7], x="1 👍", xw=[["Cy", "👍"]])
        run = self.e.run([msg(11, "Dee", "later", h=13, mi=40)])
        out = self.e.build(run, {"join": {"gear1106": [11]}})
        self.assertIn("RX 7 (Ben: that one?) reactions changed: 👍 Cy -> a Needs you mention, still open", out)
        self.assertNotIn("SETTLED", out)

    def test_relink_settles_a_mention_with_nothing_new(self):
        out, d = self.relink({"settle": [{"ref": 7, "answer": "You: 👍 (reaction)"}]})
        self.assertIn("1 mention(s) settled", out)
        self.assertEqual(r(os.path.join(d, "merged", "summary.json"))["mentions"][0]["answered"], "You: 👍 (reaction)")
        for spec, msg_re in (
            ({"settle": [{"ref": 5, "answer": "x"}]}, "no mention cites #5"),
            ({"settle": [{"ref": 7, "answer": ""}]}, "one short line"),
        ):
            with self.assertRaisesRegex(AssertionError, msg_re):
                self.relink(spec)

    def recheck(self, *flags):
        return catchup.recheck(self.e.work, *flags)

    def test_recheck_arguments(self):
        # open question #8 (Ana) and the mention #7 (Ben), newest first; back to the marker, else the last refresh
        self.assertEqual(
            self.recheck(10, 4, None, "0123456789abcdef"),
            {
                "rxBack": 6,
                "rxIds": ["mid.8", "mid.7"],
                "rxSum": "0123456789abcdef",
                "rxHave": {"mid.8": {}, "mid.7": {}},
            },
        )
        self.assertEqual(
            self.recheck(10, None, 7, None),
            {"rxBack": 4, "rxIds": ["mid.8", "mid.7"], "rxHave": {"mid.8": {}, "mid.7": {}}, "rxFrom": "last"},
        )
        self.assertEqual(self.recheck(10, -1, None, None)["rxBack"], 0, "no marker, no last refresh: none")
        self.assertEqual(self.recheck(10, 10, 3, None)["rxBack"], 0, "caught up through the newest")

    def test_recheck_ids_only_from_the_last_days_and_never_yours(self):
        s = r(os.path.join(self.e.work, "base", "summary.json"))
        s["open"].append({"conv": "gear1106", "ask": 3, "to": "Ben", "note": ""})  # #3 is your own message
        w(os.path.join(self.e.work, "base", "summary.json"), s)
        al = r(os.path.join(self.e.work, "all.json"))
        al[7]["d"] = "2026-11-02"  # four days before the newest
        w(os.path.join(self.e.work, "all.json"), al)
        self.assertEqual(self.recheck(10, None, None, None)["rxIds"], ["mid.8"])

    def test_168_reactions_not_confirmed_go_first(self):
        # meta/chat.rxWant: the messages of reactions the page still holds unconfirmed, read again before the questions
        out = self.recheck(10, None, None, None, ["mid.2", "mid.8", "", 5])
        self.assertEqual(out["rxIds"], ["mid.2", "mid.8", "mid.7"], "first, once each; junk ignored")
        many = ["mid.w%d" % k for k in range(25)]
        self.assertEqual(self.recheck(10, None, None, None, many)["rxIds"], many[: catchup.RX_IDS])
        self.assertEqual(self.recheck(10, None, None, None, None)["rxIds"], ["mid.8", "mid.7"])

    def test_b95_the_stored_reactions_of_each_message_read_by_id(self):
        """B95 (#183): the helper compares each message it reads by id with what's stored (rxHave), instead of a digest
        that changed with which of them a run got to; an rxWant message gets none, so reading it always captures"""
        al = r(os.path.join(self.e.work, "all.json"))
        al[8] = dict(al[8], x="2 👍", xw=[["Cy", "👍"], ["You", "👍"]])
        al[7] = dict(al[7], x="1 😂")
        w(os.path.join(self.e.work, "all.json"), al)
        out = self.recheck(10, 4, None, "6:0123456789abcdef", ["mid.7"])
        self.assertEqual(out["rxIds"], ["mid.7", "mid.8"])
        self.assertEqual(out["rxHave"], {"mid.8": {"x": "2 👍", "xw": [["Cy", "👍"], ["You", "👍"]]}})
        self.assertNotIn("rxFrom", out, "a catch-up marker: the next run reads this run's range again too")
        self.assertEqual(self.recheck(10, None, 7, None)["rxFrom"], "last", "no marker: back to the last refresh only")
        self.assertEqual(self.recheck(10, -1, None, None)["rxFrom"], "last")

    def test_b95_rx_sync_brings_work_up_to_the_page(self):
        """B95: a reactions-only import changed #8 on the page; WORK's copy follows, so the next scan-args hands the
        helper what the page stores (else every quiet run would paste again)"""
        al = r(os.path.join(self.e.work, "all.json"))
        run = os.path.join(self.t.name, "rxrun")
        w(os.path.join(run, "chunks", "c0000.json"), {"start": 0, "msgs": [dict(al[8], x="1 👍", xw=[["You", "👍"]])]})
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            catchup.rx_sync(self.e.work, run)
        self.assertIn("reactions updated on #8", buf.getvalue())
        self.assertEqual(self.recheck(10, 4, None, None)["rxHave"]["mid.8"], {"x": "1 👍", "xw": [["You", "👍"]]})
        with contextlib.redirect_stdout(io.StringIO()) as again:
            catchup.rx_sync(self.e.work, run)
        self.assertIn("WORK already matched", again.getvalue())
        w(os.path.join(run, "chunks", "c0000.json"), {"start": 0, "msgs": [dict(al[8], t="edited")]})
        with self.assertRaisesRegex(AssertionError, "stored copy differs"):
            catchup.rx_sync(self.e.work, run)


class TestAutoSettle(unittest.TestCase):
    """B107, F54 D: `build` (and a relink that writes the summary) marks a mention answered when you reacted to it,
    replied to it or wrote later in its conversation, so every count on the page reads that one mark."""

    def setUp(self):
        self.t = tempfile.TemporaryDirectory()
        self.e = Env(self.t.name)
        self.e.seed()

    def tearDown(self):
        self.t.cleanup()

    def build(self, mentions, scenario=None, **kw):
        spec = dict(SPEC, mentions=mentions, **kw)
        run = self.e.run(scenario or SCENARIO)
        out = self.e.build(run, spec)
        return out, r(os.path.join(run, "out", "merged", "summary.json"))["mentions"], run

    def test_your_reply_settles_it(self):
        out, ms, _ = self.build(SPEC["mentions"])  # SCENARIO's #3 (yours) replies to #1
        self.assertEqual(ms, [{"note": "Ben offered one", "refs": [[1]], "answered": "You: #3 (reply)"}])
        self.assertIn("SETTLED 1 by #3 (your reply)", out)

    def test_your_later_message_in_its_conversation_settles_it(self):
        late = msg(11, "You", "sure, count me in", h=13, mi=40)
        spec = dict(
            join={"gear1106": [0, 1, 2, 3, 4, 5, 8, 9, 10, 11], "pics1106": [6, 7]},
            links={"9": None, "10": [5, "i"], "11": None},
            mentions=[{"note": "Cy said x", "refs": [[10]]}],
        )
        run = self.e.run(SCENARIO + [late])
        out = self.e.build(run, dict(SPEC, **spec))
        ms = r(os.path.join(run, "out", "merged", "summary.json"))["mentions"]
        self.assertEqual(ms, [{"note": "Cy said x", "refs": [[10]], "answered": "You: #11 (later message)"}])
        self.assertIn("SETTLED 10 by #11 (your later message in its conversation)", out)

    def test_what_does_not_settle_it(self):
        # #4 (Ana): your #3 came before it. #10 (Cy): your later message is in another conversation. #5 (Cy): after it
        # come only other people's messages (#8-#10).
        other = msg(11, "You", "unrelated", h=13, mi=40)
        spec = dict(
            newconvs=SPEC["newconvs"] + [{"id": "other1106", "title": "Other"}],
            join={"gear1106": [0, 1, 2, 3, 4, 5, 8, 9, 10], "pics1106": [6, 7], "other1106": [11]},
            links={"9": None, "10": [5, "i"], "11": None},
            mentions=[
                {"note": "Ana nice", "refs": [[4]]},
                {"note": "Cy x", "refs": [[10]]},
                {"note": "Cy me too", "refs": [[5]]},
            ],
        )
        run = self.e.run(SCENARIO + [other])
        out = self.e.build(run, dict(SPEC, **spec))
        ms = r(os.path.join(run, "out", "merged", "summary.json"))["mentions"]
        self.assertEqual(len(ms), 3)
        self.assertFalse([x for x in ms if "answered" in x], ms)
        self.assertNotIn("SETTLED", out)
        self.assertNotIn("mention(s) settled", out)

    def test_any_reaction_of_yours_settles_it_but_not_someone_elses_or_a_count(self):
        sc = [dict(m) for m in SCENARIO]
        sc[4]["xw"] = [["You", "😂"]]
        sc[5]["xw"] = [["Ben", "👍"], ["Dee", "😂"]]
        sc[10]["x"] = "2 👍"  # a count with no names settles nothing
        mentions = [
            {"note": "Ana nice", "refs": [[4]]},
            {"note": "Cy me too", "refs": [[5]]},
            {"note": "Cy x", "refs": [[10]]},
        ]
        out, ms, _ = self.build(mentions, sc)
        by = {x["refs"][0][0]: x.get("answered") for x in ms}
        self.assertEqual(by, {4: "You: 😂 (reaction)", 5: None, 10: None})
        self.assertIn("SETTLED 4 by your reaction 😂", out)

    def test_a_reaction_comes_before_a_reply(self):
        sc = [dict(m) for m in SCENARIO]
        sc[1]["xw"] = [["You", "👍"]]
        _, ms, _ = self.build(SPEC["mentions"], sc)
        self.assertEqual(ms[0]["answered"], "You: 👍 (reaction)")

    def test_banter_is_kept_as_written_and_reported(self):
        out, ms, _ = self.build([{"note": "Cy me too", "refs": [[5]], "answered": "nothing asked"}])
        self.assertEqual(ms, [{"note": "Cy me too", "refs": [[5]], "answered": "nothing asked"}])
        self.assertIn("SETTLED 5 nothing asked (your call: list it in the report)", out)
        self.assertNotIn("mention(s) settled", out, "banter is your call, not the build's count")

    def test_a_mention_given_by_i_is_banter_with_its_message_number(self):
        # #250: the {i, conv, note} form has no refs; the SETTLED line still names the message
        out, ms, _ = self.build([{"i": 5, "conv": "gear1106", "note": "Cy me too", "answered": "nothing asked"}])
        self.assertEqual(ms[0]["answered"], "nothing asked")
        self.assertIn("SETTLED 5 nothing asked (your call: list it in the report)", out)

    def test_a_mention_given_by_i_settles_on_your_reply(self):
        # #251: SCENARIO's #3 (yours) replies to #1
        out, ms, _ = self.build([{"i": 1, "conv": "gear1106", "note": "Ben offered one"}])
        self.assertEqual(ms[0]["answered"], "You: #3 (reply)")
        self.assertIn("SETTLED 1 by #3 (your reply)", out)
        self.assertIn("1 mention(s) settled", out)

    def test_a_mention_given_by_i_settles_on_your_reaction(self):
        sc = [dict(m) for m in SCENARIO]
        sc[4]["xw"] = [["You", "😂"]]
        out, ms, _ = self.build([{"i": 4, "conv": "gear1106", "note": "Ana nice"}], sc)
        self.assertEqual(ms[0]["answered"], "You: 😂 (reaction)")
        self.assertIn("SETTLED 4 by your reaction 😂", out)

    def test_a_mention_given_by_i_settles_on_your_later_message(self):
        late = msg(11, "You", "sure, count me in", h=13, mi=40)
        spec = dict(
            join={"gear1106": [0, 1, 2, 3, 4, 5, 8, 9, 10, 11], "pics1106": [6, 7]},
            links={"9": None, "10": [5, "i"], "11": None},
            mentions=[{"i": 10, "conv": "gear1106", "note": "Cy said x"}],
        )
        run = self.e.run(SCENARIO + [late])
        out = self.e.build(run, dict(SPEC, **spec))
        ms = r(os.path.join(run, "out", "merged", "summary.json"))["mentions"]
        self.assertEqual(ms[0]["answered"], "You: #11 (later message)")
        self.assertIn("SETTLED 10 by #11 (your later message in its conversation)", out)

    def test_settle_by_hand_finds_a_mention_given_by_i(self):
        run = self.e.run(SCENARIO)
        spec = dict(
            SPEC,
            mentions=[{"i": 7, "conv": "pics1106", "note": "Ben asked"}],
            settle=[{"ref": 7, "answer": "You: by hand"}],
        )
        self.e.build(run, spec)
        ms = r(os.path.join(run, "out", "merged", "summary.json"))["mentions"]
        self.assertEqual(ms[0]["answered"], "You: by hand")

    def test_a_spec_mention_may_not_settle_itself_any_other_way(self):
        run = self.e.run(SCENARIO)
        before = self.e.state()
        with self.assertRaisesRegex(AssertionError, 'may only be "nothing asked"'):
            self.e.build(run, dict(SPEC, mentions=[{"note": "x", "refs": [[5]], "answered": "You: #3"}]))
        self.assertEqual(self.e.state(), before, "WORK untouched")
        self.assertFalse(os.path.exists(os.path.join(run, "out")))

    def test_an_old_blocks_mention_is_settled_and_its_block_written(self):
        msgs, th, sm = synth.chat(2500, seed=29)
        conv = next(
            c
            for c in th["convs"]
            if len(c["members"]) > 3
            and msgs[c["members"][0]]["f"] != "You"
            and any(msgs[i]["f"] == "You" for i in c["members"][2:])
            and c["members"][0] < 900
        )
        ask = conv["members"][0]
        # no link from a message of yours to it, and nothing of yours before the last one of the conversation
        for k in [k for k, L in th["links"].items() if L[0] == ask]:
            th["links"][k] = [ask, "c"] if msgs[int(k)]["f"] != "You" else [conv["members"][1], "c"]
        sm["mentions"].append({"note": "old ask", "refs": [[ask]]})
        live = Live(self.t.name, msgs, th, sm, "new")
        live.bootstrap()
        block = next(
            b for b in live.db.docs["summary/current"]["blocks"] if "old ask" in str(live.db.docs["summary/" + b])
        )
        new = synth.more(2500, 20)
        run = live.run(new)
        out = live.build(run, tail_spec(th, new))
        self.assertIn("SETTLED %d by" % ask, out)
        self.assertIn(" mention(s) settled", out)
        man = live.write(run)
        made = [e["doc_id"] for bt in man["batches"] for e in bt]
        self.assertTrue(any(m.startswith(block.split("-")[0] + "-") for m in made), (block, made))
        self.assertTrue(all(x.get("answered") for x in live.db.merged()[1]["mentions"] if x["note"] == "old ask"))

    def test_an_answered_mention_keeps_its_text(self):
        run = self.e.run(SCENARIO)
        spec = dict(
            SPEC, mentions=[{"note": "Ben asked", "refs": [[7]]}], settle=[{"ref": 7, "answer": "You: by hand"}]
        )
        self.e.build(run, spec)
        run = self.e.run([msg(11, "You", "ok", h=13, mi=40)])
        out = self.e.build(run, {"join": {"pics1106": [11]}, "links": {"11": None}})
        ms = r(os.path.join(run, "out", "merged", "summary.json"))["mentions"]
        self.assertEqual(ms[0]["answered"], "You: by hand")
        self.assertNotIn("SETTLED", out)

    def relink(self, spec):
        p = os.path.join(self.t.name, "relink.json")
        w(p, spec)
        run = os.path.join(self.t.name, "rrun")
        shutil.rmtree(run, ignore_errors=True)
        self.e.listing(run)
        return quiet(catchup.relink, self.e.work, run, p), os.path.join(run, "out")

    def test_a_relink_that_writes_the_summary_settles_too(self):
        self.build([{"note": "Ben asked", "refs": [[7]]}, {"note": "Cy me too", "refs": [[5]]}])
        al = r(os.path.join(self.e.work, "all.json"))
        al[7] = dict(al[7], x="1 👍", xw=[["You", "👍"]])  # the page took your reaction after the build
        w(os.path.join(self.e.work, "all.json"), al)
        out, d = self.relink({"settle": [{"ref": 5, "answer": "You: by hand"}]})
        self.assertIn("SETTLED 7 by your reaction 👍", out)
        self.assertIn("2 mention(s) settled", out)
        ms = {x["refs"][0][0]: x["answered"] for x in r(os.path.join(d, "merged", "summary.json"))["mentions"]}
        self.assertEqual(ms, {7: "You: 👍 (reaction)", 5: "You: by hand"})

    def test_a_relink_that_writes_only_threading_leaves_the_summary(self):
        self.build([{"note": "Ben asked", "refs": [[7]]}])
        al = r(os.path.join(self.e.work, "all.json"))
        al[7] = dict(al[7], x="1 👍", xw=[["You", "👍"]])
        w(os.path.join(self.e.work, "all.json"), al)
        before = r(os.path.join(self.e.work, "base", "summary.json"))
        out, d = self.relink({"relink": {"9": [8, "i"]}})
        self.assertIn("relink ok: 1 change(s)", out)
        self.assertNotIn("SETTLED", out)
        self.assertFalse(os.path.exists(os.path.join(d, "merged", "summary.json")))
        self.assertEqual(r(os.path.join(self.e.work, "base", "summary.json")), before)

    def test_recheck_leaves_out_a_mention_the_build_settled(self):
        self.build(SPEC["mentions"])
        self.assertEqual(catchup.recheck(self.e.work, 10, None, None, None)["rxIds"], ["mid.8"])

    def test_the_build_line_counts_them(self):
        out, _, _ = self.build(SPEC["mentions"])
        self.assertRegex(out, r"build ok: .*, 1 mention\(s\) settled\n")


class TestScanArgs(unittest.TestCase):
    """#144: scan-args prints every argument step 3's `full` takes, the photo backfill's included, so a run can't skip
    it by working them out by hand."""

    def setUp(self):
        self.t = tempfile.TemporaryDirectory()
        self.e = Env(self.t.name)
        self.e.seed()
        # #0-#10 stored, #8 an open question, #7 a mention (SPEC's own, on #1, is settled by your reply #3: B107)
        self.e.build(self.e.run(SCENARIO), dict(SPEC, mentions=[{"note": "Ben asked about the photo", "refs": [[7]]}]))
        self.run_dir = os.path.join(self.t.name, "scan")
        self.meta = {
            "lastI": 10,
            "anchorMids": ["mid.8", "mid.9", "mid.10"],
            "lastFromI": 7,
            "rxSum": "3:abc",
            "pageVersion": catchup._shipped("page.html", catchup.PAGE_RE),  # B144: a page as new as the skill's
        }

    def tearDown(self):
        self.t.cleanup()

    def scan(self, blocks=None, helper="4.8", no_backfill=False):
        """blocks: the photos blocks in SCAN (default b0 as `{}`: the page hasn't written it)"""
        shutil.rmtree(self.run_dir, ignore_errors=True)
        w(os.path.join(self.run_dir, "meta", "chat.json"), self.meta)
        for name, doc in ({"b0": {}} if blocks is None else blocks).items():
            w(os.path.join(self.run_dir, "photos", name + ".json"), doc)
        buf, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(err):
            catchup.scan_args(self.e.work, self.run_dir, helper, no_backfill)
        lines = buf.getvalue().splitlines()
        self.raw, self.err = buf.getvalue(), err.getvalue()  # B144: the whole stdout and stderr
        # B130: the last line is always the PARTS pointer (checked by its own test); the others test the note lines
        self.parts_lines = [x for x in lines[1:] if x.startswith("PARTS: ")]
        return json.loads(lines[0]), [x for x in lines[1:] if not x.startswith("PARTS: ")]

    def shipped(self, page, helper):
        """B144: pin the versions this skill ships, so the tests don't move with the next release"""
        return unittest.mock.patch.object(
            catchup, "_shipped", lambda name, pat: page if name == "page.html" else helper
        )

    def test_b144_an_older_page_and_helper_print_the_required_steps_in_the_json_and_on_stderr(self):
        """B144 (#279): scheduled runs skip SKILL.md's page-update and helper steps but always run scan-args, so it says
        them: a top-level `required` (first key), and the same lines on stderr first, each prefixed `REQUIRED: `."""
        self.meta["pageVersion"] = "11.9"
        with self.shipped("12.2", "5.9"):
            args, rest = self.scan(helper="5.2")
        self.assertEqual(list(args)[0], "required")
        page_line, helper_line = args["required"]
        self.assertTrue(page_line.startswith("PAGE UPDATE FIRST: your page is 11.9, this skill ships 12.2;"))
        self.assertIn("references/updating-the-page.md", page_line)
        self.assertIn("not optional", page_line)
        self.assertIn("page updated to 12.2", page_line)
        self.assertTrue(helper_line.startswith("INJECT THE HELPER: installed 5.2, shipped 5.9;"))
        self.assertIn("`catchup.py helper-check 5.2`", helper_line)
        self.assertIn("references/helper.md Injecting", helper_line)
        self.assertIn("not optional", helper_line)
        self.assertIn("injected helper 5.9 over installed 5.2", helper_line)
        self.assertEqual(self.err.splitlines(), ["REQUIRED: " + page_line, "REQUIRED: " + helper_line])
        self.assertEqual(args["base"], 10, "every other key is still there")
        self.assertEqual(rest, [])

    def test_b144_only_what_is_behind_is_required(self):
        self.meta["pageVersion"] = "11.9"
        with self.shipped("12.2", "5.9"):
            args, _ = self.scan(helper="5.9")
        self.assertEqual(len(args["required"]), 1)
        self.assertTrue(args["required"][0].startswith("PAGE UPDATE FIRST"))
        self.meta["pageVersion"] = "12.2"
        with self.shipped("12.2", "5.9"):
            args, _ = self.scan(helper="5.2")
        self.assertEqual(len(args["required"]), 1)
        self.assertTrue(args["required"][0].startswith("INJECT THE HELPER"))
        self.assertEqual(self.err, "REQUIRED: " + args["required"][0] + "\n")

    def test_b144_nothing_behind_prints_nothing_and_the_json_is_unchanged(self):
        """The same or a newer page, a helper as new as the shipped one, or "none" (injected): no `required`, nothing on
        stderr, and the JSON line is the one scan-args printed before."""
        with self.shipped("12.2", "5.9"):
            for page, helper in (("12.2", "5.9"), ("12.2", "none"), ("12.2", "NONE"), ("12.3", "6.0"), ("13.0", "5.9")):
                self.meta["pageVersion"] = page
                args, rest = self.scan(helper=helper)
                self.assertNotIn("required", args, (page, helper))
                self.assertEqual(self.err, "", (page, helper))
                self.assertEqual(rest, [])
                self.assertEqual(
                    self.raw.splitlines()[0],
                    json.dumps(args, ensure_ascii=False, separators=(",", ":")),
                    (page, helper),
                )
            self.meta["pageVersion"] = "12.2"
            self.scan(helper="5.9")
            a = self.raw
            self.scan(helper="none")
            self.assertEqual(self.raw, a)

    def test_b144_versions_compare_number_by_number(self):
        """5.10 is newer than 5.8 (as decimals 5.1 would be older), and a page 12.10 is newer than 12.2: nothing required;
        5.8 against a shipped 5.10 is behind."""
        self.meta["pageVersion"] = "12.10"
        with self.shipped("12.2", "5.8"):
            args, _ = self.scan(helper="5.10")
        self.assertNotIn("required", args)
        self.assertEqual(self.err, "")
        self.meta["pageVersion"] = "12.2"
        with self.shipped("12.2", "5.10"):
            args, _ = self.scan(helper="5.8")
        self.assertEqual(len(args["required"]), 1)
        self.assertIn("installed 5.8, shipped 5.10", args["required"][0])

    def test_b144_a_newer_page_is_not_a_required_step(self):
        """A pageVersion newer than the skill's (a newer copy published it) is references/updating-the-page.md's case, not
        a step scan-args demands: never a republish to an older page."""
        self.meta["pageVersion"] = "12.3"
        with self.shipped("12.2", "5.9"):
            args, _ = self.scan(helper="5.9")
        self.assertNotIn("required", args)
        self.assertEqual(self.err, "")

    def test_b144_an_unreadable_version_counts_as_older(self):
        for page in ("", "soon", None):
            if page is None:
                self.meta.pop("pageVersion")
            else:
                self.meta["pageVersion"] = page
            with self.shipped("12.2", "5.9"):
                args, _ = self.scan(helper="5.9")
            self.assertEqual(len(args["required"]), 1, page)
            self.assertIn("this skill ships 12.2", args["required"][0])
        self.meta["pageVersion"] = "12.2"
        for helper in ("v5", "", "undefined"):
            with self.shipped("12.2", "5.9"):
                args, _ = self.scan(helper=helper)
            self.assertEqual(len(args["required"]), 1, helper)
            self.assertTrue(args["required"][0].startswith("INJECT THE HELPER"), helper)

    def test_b144_build_says_the_page_update_on_stderr_and_changes_nothing_else(self):
        """build already holds RUN's meta/chat: an older pageVersion there is said on stderr (a newer or equal one says
        nothing), and stdout is what it was."""
        outs = {}
        for page in ("11.9", "12.2"):
            with tempfile.TemporaryDirectory() as d:
                e = Env(d)
                e.seed()
                err = io.StringIO()
                with self.shipped("12.2", "5.9"), contextlib.redirect_stderr(err):
                    outs[page] = e.build(
                        e.run(
                            SCENARIO,
                            meta={
                                "lastI": len(SCENARIO) - 1,
                                "anchorMids": [m["m"] for m in SCENARIO[-3:]],
                                "pageVersion": page,
                            },
                        ),
                        SPEC,
                    )
                self.assertEqual(
                    err.getvalue().startswith("REQUIRED: PAGE UPDATE FIRST: your page is 11.9, this skill ships 12.2;"),
                    page == "11.9",
                    page,
                )
                self.assertEqual(err.getvalue().count("REQUIRED"), 1 if page == "11.9" else 0)
        strip = lambda o: re.sub(r"\S*/run1/", "RUN/", o)
        self.assertEqual(strip(outs["11.9"]), strip(outs["12.2"]))

    def test_b144_the_cli_prints_required_on_real_stderr(self):
        """Through the command line, as a scheduled run calls it: stderr carries the REQUIRED lines, stdout's first line the JSON."""
        import subprocess

        self.scan()  # writes the RUN folder (photos b0 as {}) for this scenario
        meta = dict(self.meta, pageVersion="1.0")
        w(os.path.join(self.run_dir, "meta", "chat.json"), meta)
        py = os.path.join(os.path.dirname(os.path.abspath(catchup.__file__)), "catchup.py")
        p = subprocess.run(
            [sys.executable, py, "scan-args", self.e.work, self.run_dir, "1.0"], capture_output=True, text=True
        )
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual([x.split(":")[0] for x in p.stderr.splitlines()], ["REQUIRED", "REQUIRED"])
        self.assertEqual(len(json.loads(p.stdout.splitlines()[0])["required"]), 2)

    def test_b130_partmax_and_the_parts_line_come_with_every_scan(self):
        """B130 (helper 5.7): scan-args always passes partMax, the part size in characters, and ends with one PARTS line
        that points a run at the procedure, in the normal scan and in a backfill's."""
        args, _ = self.scan()
        self.assertEqual(args["partMax"], catchup.PART_MAX)
        self.assertEqual(
            self.parts_lines,
            [
                "PARTS: a capture over %d chars comes in parts (the button reads COPY PART k of n): step 4, "
                "references/troubleshooting.md › Parts" % catchup.PART_MAX
            ],
        )
        self.assertTrue(self.parts_lines[0].startswith("PARTS: a capture over 750000 chars"))
        args, rest = self.scan(blocks={"b0": {"start": 0, "byK": {"6": {"0": None}}}})
        self.assertTrue(any(x.startswith("BACKFILL") for x in rest), "the backfill note stays on its own line")
        self.assertEqual(args["partMax"], catchup.PART_MAX)
        self.assertEqual(len(self.parts_lines), 1)

    def test_no_photos_owed_scans_from_the_newest(self):
        args, rest = self.scan(helper="none")  # B144: "none" (injected) asks nothing, so no `required` key
        self.assertEqual(
            args,
            {
                "stops": ["mid.10", "mid.9", "mid.8"],
                "base": 10,
                "rxBack": 4,
                "rxIds": ["mid.8", "mid.7"],
                "rxSum": "3:abc",
                "rxHave": {"mid.8": {}, "mid.7": {}},
                "rxFrom": "last",
                "names": [],
                "partMax": catchup.PART_MAX,
            },
        )
        self.assertEqual(rest, [])

    def test_b105_names_are_the_stored_shown_names_with_a_colon_longest_first(self):
        """B105 (#208, helper 5.5): a shown name can hold ": " ("Cy: Night Owl"); the reader can't tell where it ends in
        a message with no name line of its own, so scan-args hands it the chat's stored ones: distinct, never "You",
        longest first, at most NAMES_MAX, and always printed ([] when none)"""
        self.assertEqual(self.scan()[0]["names"], [], "none stored: still printed")
        al = r(os.path.join(self.e.work, "all.json"))
        al[1]["f"] = "Cy: Night Owl"
        al[2]["f"] = "Cy: Night Owl"
        al[4]["f"] = "Ben: B"
        al[6]["f"] = "Dee"
        for k in range(7, 11):
            al[k]["f"] = "N%d: %s" % (k, "x" * k)
        w(os.path.join(self.e.work, "all.json"), al)
        args, rest = self.scan()
        names = args["names"]
        self.assertEqual(names[0], "N10: " + "x" * 10)
        self.assertEqual(names[-1], "Ben: B")
        self.assertIn("Cy: Night Owl", names)
        self.assertEqual(len(names), len(set(names)), "distinct")
        self.assertEqual(names, sorted(names, key=lambda n: (-len(n), n)), "longest first")
        self.assertNotIn("Dee", names)
        self.assertEqual(rest, [])
        for k in range(1, 40):
            al[min(k, len(al) - 1)]["f"] = "Z%02d: name" % k
        w(os.path.join(self.e.work, "all.json"), al)
        self.assertLessEqual(len(self.scan()[0]["names"]), catchup.NAMES_MAX)
        al = [dict(m, f="You") for m in al]
        w(os.path.join(self.e.work, "all.json"), al)
        self.assertEqual(self.scan()[0]["names"], [], "never You")

    def test_168_reactions_not_confirmed_are_read_again(self):
        self.meta["rxWant"] = ["mid.3"]
        self.assertEqual(self.scan()[0]["rxIds"], ["mid.3", "mid.8", "mid.7"])

    def test_owed_photos_start_the_backfill_with_a_skip_list(self):
        self.meta["photosOwed"] = {"n": 2, "fromI": 6, "toI": 9, "at": "x"}
        with self.assertRaisesRegex(AssertionError, "get photos/b0 into"):
            self.scan({})
        blk = {
            "start": 0,
            "byK": {
                "5": {"0": "/_blob/a"},
                "6": {"0": None, "1": "/_blob/b"},
                "7": {"0": {"e": "too_large"}},
                "9": {"0": None},
            },
            "aids": {"6": {"1": "111"}},
        }
        args, rest = self.scan({"b0": blk})
        self.assertEqual((args["stops"], args["base"]), (["mid.5", "mid.4", "mid.3"], 5))
        self.assertEqual(args["old"], 5, "#146: the window starts with #6-#10, stored")
        self.assertEqual(
            args["skip"], {"6": ["111"], "7": [0]}, "held slots from #6 on, by id, else by number; owed left out"
        )
        self.assertEqual((args["rxBack"], args["rxSum"]), (4, "3:abc"), "the reactions recheck is unchanged")
        self.assertEqual(rest, ["BACKFILL from #6: 2 photo(s) owed, #6-#9 (references/photos.md › Backfill)"])
        self.assertEqual(self.scan({"b0": blk}, helper="none")[0]["base"], 5, "an injected helper is the bundled one")

    def test_162_no_backfill_scans_from_the_newest_after_a_failed_backfill(self):
        """#162: a busy chat's 300-message backfill failed its verify twice and the run left the whole chat for the next
        run; --no-backfill gives the normal scan so the new messages come in, and says the owed photos stay owed"""
        self.meta["photosOwed"] = {"n": 2, "fromI": 6, "toI": 9, "at": "x"}
        owing = {"b0": {"start": 0, "byK": {"6": {"0": None}, "9": {"0": None}}}}
        args, rest = self.scan(owing, no_backfill=True)
        self.assertEqual((args["base"], args["stops"]), (10, ["mid.10", "mid.9", "mid.8"]))
        self.assertNotIn("old", args)
        self.assertNotIn("skip", args)
        self.assertEqual((args["rxBack"], args["rxSum"]), (4, "3:abc"), "the reactions recheck is unchanged")
        self.assertEqual(
            rest,
            ["BACKFILL left out (--no-backfill): owed photos on #6-#9 stay owed; the report says the backfill failed"],
        )
        self.meta.pop("photosOwed")
        self.assertEqual(self.scan(no_backfill=True), self.scan(), "with nothing owed it's the usual scan")
        self.assertEqual(self.scan(owing, no_backfill=True), (args, rest), "#169: the blocks decide, not photosOwed")

    def test_an_older_helper_scans_as_usual_and_says_the_backfill_waits(self):
        # #146: helper 4.5's scan clicked every photo reply in a 265-message backfill window and ran for half an hour
        self.meta["photosOwed"] = {"n": 2, "fromI": 6, "toI": 9, "at": "x"}
        args, rest = self.scan({"b0": {"start": 0, "byK": {"6": {"0": None}, "9": {"0": None}}}}, helper="4.7")
        self.assertEqual((args["base"], args["stops"]), (10, ["mid.10", "mid.9", "mid.8"]))
        self.assertNotIn("old", args)
        self.assertNotIn("skip", args)
        self.assertEqual(
            rest,
            [
                "BACKFILL waits for helper 4.8 (this Chrome has 4.7): owed photos on #6-#9 stay owed"
                " (references/helper.md › Versions)"
            ],
        )

    def test_the_backfill_starts_no_further_back_than_the_page_keeps_owing(self):
        self.meta["photosOwed"] = {"n": 1, "fromI": 0, "toI": 2, "at": "x"}
        args, rest = self.scan()
        self.assertEqual(args["base"], 10, "#0-#2 can't be reached: a normal scan")
        self.assertIn("can't be reached", rest[0])
        self.meta["photosOwed"] = {"n": 3, "fromI": 1, "toI": 6, "at": "x"}
        owing = {"b0": {"start": 0, "byK": {"1": {"0": None}, "3": {"0": None}, "5": {"0": None}}}}
        args, rest = self.scan(owing)
        self.assertEqual((args["base"], args["stops"]), (2, ["mid.2", "mid.1", "mid.0"]), "from #3 at the earliest")
        self.assertNotIn("skip", args)
        behind, catchup.BACKFILL_BEHIND = catchup.BACKFILL_BEHIND, 5
        try:
            args, _ = self.scan(owing)
        finally:
            catchup.BACKFILL_BEHIND = behind
        self.assertEqual(args["base"], 4, "S = lastI - 5 = 5")

    def test_165_given_up_photos_start_no_backfill(self):
        """#165: photosOwed still counted photos the page had given up, so every run scanned 170-300 messages back
        only to skip them. The backfill starts at the oldest slot the blocks still owe, and none owed is the normal
        scan."""
        self.meta["photosOwed"] = {"n": 1, "fromI": 5, "toI": 5, "at": "x"}
        gone = {"b0": {"start": 0, "byK": {"5": {"0": {"e": "no-fetch"}}, "7": {"0": "/_blob/a"}}}}
        args, rest = self.scan(gone)
        self.assertEqual((args["base"], args["stops"]), (10, ["mid.10", "mid.9", "mid.8"]))
        self.assertNotIn("old", args)
        self.assertNotIn("skip", args)
        self.assertEqual(
            rest,
            [
                "no BACKFILL: photosOwed says #5-#5, but the photo blocks owe nothing from #5 on (given up or stored,"
                " #165); the page corrects photosOwed at this import"
            ],
        )
        self.meta["photosOwed"] = {"n": 3, "fromI": 4, "toI": 8, "at": "x"}
        mixed = {"b0": {"start": 0, "byK": {"4": {"0": {"e": "gave-up"}}, "6": {"0": {"e": "x"}}, "8": {"0": None}}}}
        args, rest = self.scan(mixed)
        self.assertEqual((args["base"], args["old"]), (7, 3), "from #8, the one still owed, not #4")
        self.assertNotIn("skip", args, "#4 and #6 are behind the window, so nothing to skip")
        self.assertEqual(rest, ["BACKFILL from #8: 1 photo(s) owed, #8-#8 (references/photos.md › Backfill)"])

    def test_169_owed_slots_backfill_whatever_photos_owed_says(self):
        """#169: run 742 imported a GIF with its slot owed, but meta/chat.photosOwed didn't name it until run 743's own
        import, so run 743's scan-args scanned as usual and the photo waited another run. The blocks decide."""
        owing = {"b0": {"start": 0, "byK": {"5": {"0": "/_blob/a"}, "7": {"0": None, "1": "/_blob/b"}}}}
        for owed, says in [(None, "none"), ({"n": 1, "fromI": 9, "toI": 9, "at": "x"}, "#9-#9")]:
            self.meta["photosOwed"] = owed
            args, rest = self.scan(owing)
            self.assertEqual((args["stops"], args["base"], args["old"]), (["mid.6", "mid.5", "mid.4"], 6, 4), owed)
            self.assertEqual(args["skip"], {"7": [1]})
            self.assertEqual(
                rest,
                [
                    "BACKFILL from #7: 1 photo(s) owed, #7-#7 (references/photos.md › Backfill);"
                    " meta/chat.photosOwed didn't count #7 (%s, #169)" % says
                ],
            )
        self.meta["photosOwed"] = {"n": 1, "fromI": 7, "toI": 7, "at": "x"}
        self.assertEqual(
            self.scan(owing)[1], ["BACKFILL from #7: 1 photo(s) owed, #7-#7 (references/photos.md › Backfill)"]
        )
        self.meta["photosOwed"] = None
        self.assertEqual(self.scan(owing, helper="4.7")[0]["base"], 10, "an older helper still waits")

    def test_169_scan_args_names_the_blocks_of_the_last_300_messages(self):
        """Every run gets the blocks covering max(lastI - 300, 3) to lastI, photosOwed or not; one the page hasn't
        written is an empty file, which owes nothing."""
        self.meta["photosOwed"] = None
        with self.assertRaisesRegex(AssertionError, r"get photos/b0 into .*write \{\} to its file"):
            self.scan({})
        self.meta.update(lastI=760)
        with self.assertRaisesRegex(AssertionError, r"#460-#760 \(#169\): get photos/b0, photos/b500 into"):
            self.scan({})
        with self.assertRaisesRegex(AssertionError, r"get photos/b500 into"):
            self.scan({"b0": {}})
        args, rest = self.scan({"b0": {}, "b500": {}})
        self.assertEqual((args["base"], rest), (760, []), "no block owes anything: the usual scan")
        old = {"b0": {"start": 0, "byK": {"459": {"0": None}}}, "b500": {}}
        self.assertEqual(self.scan(old)[0]["base"], 760, "an owed slot more than 300 messages back is the page's")
        self.meta.update(lastI=1)
        self.assertEqual(self.scan({})[0]["base"], 1, "under 4 messages there's nothing a backfill can reach")


class Refused(Exception):
    """The database or the batch tool refused a write; nothing was written."""


class FakeDB:
    """ArtifactData with the real limits (artifact runtime contract 0.2.92 and the ArtifactData tool): a document holds at
    most 262,144 bytes of compact JSON; a batch takes 1-50 writes, each document at most once, at most 1 MiB in all; a
    write to an existing document needs the version last read (if_version); a refused batch writes nothing."""

    DOC, WRITES, BODY = 262144, 50, 1 << 20

    def __init__(self):
        self.docs, self.ver = {}, {}

    @staticmethod
    def size(d):
        return len(json.dumps(d, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))

    def put(self, p, d):
        """A write by the page or by setup (the page's runtime has no pins); the size limit still applies."""
        if self.size(d) > self.DOC:
            raise Refused("%s is %d bytes, over 262,144" % (p, self.size(d)))
        self.docs[p] = copy.deepcopy(d)
        self.ver[p] = self.ver.get(p, 0) + 1

    def batch(self, writes):
        if not 1 <= len(writes) <= self.WRITES:
            raise Refused("a batch takes 1-50 writes, not %d" % len(writes))
        paths = [x["collection"] + "/" + x["doc_id"] for x in writes]
        if len(set(paths)) != len(paths):
            raise Refused("a document twice in one batch")
        body = self.size(writes)
        if body > self.BODY:
            raise Refused("batch body is %d bytes, over 1 MiB" % body)
        new = {}
        for x, p in zip(writes, paths):
            if p in self.docs and "if_version" not in x:
                raise Refused("%s exists: the write needs if_version" % p)
            if "if_version" in x and self.ver.get(p) != x["if_version"] or "if_version" in x and p not in self.docs:
                raise Refused("%s changed (version %s, pinned %s)" % (p, self.ver.get(p), x["if_version"]))
            if x["op"] == "delete":
                new[p] = None
                continue
            d = x["data"] if x["op"] == "set" else dict(self.docs[p], **x["data"])
            if self.size(d) > self.DOC:
                raise Refused("%s would be %d bytes, over 262,144" % (p, self.size(d)))
            new[p] = d
        for p, d in new.items():
            if d is None:
                del self.docs[p]
            else:
                self.docs[p] = copy.deepcopy(d)
            self.ver[p] = self.ver.get(p, 0) + 1

    def coll(self, c):
        return {p.split("/")[1]: d for p, d in self.docs.items() if p.split("/")[0] == c and p.count("/") == 1}

    def fetch(self, into, chunks=None):
        """ArtifactData reads into an out_dir (list threading, list summary, chunks, meta/chat); -> the versions seen."""
        for p, d in self.docs.items():
            c = p.split("/")[0]
            if c in ("threading", "summary", "meta") or c == "chunks" and (chunks is None or p in chunks):
                w(os.path.join(into, p + ".json"), d)
        os.makedirs(os.path.join(into, "chunks"), exist_ok=True)
        return dict(self.ver)

    def merged(self):
        return catchup.merge_threading(self.coll("threading")), catchup.merge_summary(self.coll("summary"))

    def layout_sizes(self):
        return {p: self.size(d) for p, d in self.docs.items() if p.split("/")[0] in ("threading", "summary")}


def write_manifest(db, out, seen, upto=None, cleanup=True, one_by_one=False, stop_after=None):
    """Step 7 as SKILL.md has Claude do it: each batch in order, writes as listed, pins from step 5's read (`seen`),
    meta/chat and refresh/status added to the last batch; then, once every batch succeeded, the cleanup, skipping what
    step 5 didn't see. upto=k stops after k batches; one_by_one applies a batch's unpinned creates one write at a time
    and stops before its pinned writes (a tool that can't batch, interrupted); stop_after=k applies every write one at
    a time and stops after k of them, `current` documents included (a last batch that half landed)."""
    man = r(os.path.join(out, "manifest.json"))
    done = 0
    for k, bt in enumerate(man["batches"]):
        if upto is not None and k >= upto:
            return man
        ws = []
        for e in bt:
            x = {"op": e["op"], "collection": e["collection"], "doc_id": e["doc_id"], "data": r(e["file_path"])}
            if e.get("pin"):
                x["if_version"] = seen[e["collection"] + "/" + e["doc_id"]]
            ws.append(x)
        if one_by_one:
            for x in ws:
                if "if_version" not in x:
                    db.batch([x])
            return man
        if k == len(man["batches"]) - 1:
            ws.append(
                {
                    "op": "update",
                    "collection": "meta",
                    "doc_id": "chat",
                    "data": {"lastRefresh": "now"},
                    "if_version": seen["meta/chat"],
                }
            )
            ws.append(
                {
                    "op": "update",
                    "collection": "refresh",
                    "doc_id": "status",
                    "data": {"state": "done"},
                    "if_version": seen["refresh/status"],
                }
            )
        if stop_after is not None:
            for x in ws:
                if done == stop_after:
                    return man
                db.batch([x])
                done += 1
            continue
        db.batch(ws)
    for g in man["cleanup"] if cleanup else []:
        ws = [
            {"op": "delete", "collection": e["collection"], "doc_id": e["doc_id"], "if_version": seen[p]}
            for e in g
            for p in [e["collection"] + "/" + e["doc_id"]]
            if p in seen and p in db.docs
        ]
        if ws:
            db.batch(ws)
    return man


EMPTY_TH = {"convs": [], "links": {}, "to": -1, "note": ""}
EMPTY_SM = {"version": 2, "convs": [], "open": [], "answered": [], "deals": [], "mentions": [], "toI": -1}


def small(n):
    """n messages, all built into one conversation "a"."""
    th = {"convs": [{"id": "a", "title": "A", "members": list(range(n))}], "links": {}, "to": n - 1, "note": ""}
    sm = dict(EMPTY_SM, convs=[{"id": "a", "tag": "", "synopsis": [], "outcome": "", "key": []}], toI=n - 1)
    return [msg(i, "Ana", "m%d" % i, mi=i % 60) for i in range(n)], th, sm


class Live:
    """A page's database (FakeDB) plus Claude's WORK, driven the way a refresh drives them: the page imports into chunks
    and meta/chat, step 5 reads into a RUN folder, catchup.py builds, step 7 writes the manifest."""

    def __init__(self, d, msgs=(), th=None, sm=None, layout="old"):
        self.d, self.db, self.n = d, FakeDB(), 0
        self.work = os.path.join(d, "work")
        self.msgs = list(msgs)
        for k, ch in synth.chunks(self.msgs).items():
            self.db.put("chunks/" + k, ch)
        self.db.put(
            "meta/chat",
            {
                "lastI": len(self.msgs) - 1,
                "anchorMids": [m["m"] for m in self.msgs[-3:]],
                "tz": "America/Los_Angeles",
                "chunkSize": 82,
            },
        )
        self.db.put("refresh/status", {"state": "running", "by": "refresh 1"})
        th, sm = copy.deepcopy(th or EMPTY_TH), copy.deepcopy(sm or EMPTY_SM)
        docs = (
            {"threading/current": th, "summary/current": sm}
            if layout == "old"
            else catchup.layout_docs(catchup._canon_threading(th), sm)
        )
        for p, x in docs.items():
            self.db.put(p, x)

    def bootstrap(self, work=None):
        self.n += 1
        dbd = os.path.join(self.d, "db%d" % self.n)
        self.db.fetch(dbd)
        return quiet(catchup.bootstrap, work or self.work, dbd)

    def run(self, new, imported=False):
        """The page imports `new` (unless already imported), then step 5 reads the touched chunks, meta/chat and both
        collections into a fresh RUN folder."""
        if not imported:
            self.msgs += new
            for k, ch in synth.chunks(self.msgs).items():
                if ch["msgs"][-1]["i"] >= new[0]["i"]:
                    self.db.put("chunks/" + k, ch)
            self.db.put(
                "meta/chat",
                dict(self.db.docs["meta/chat"], lastI=self.msgs[-1]["i"], anchorMids=[m["m"] for m in self.msgs[-3:]]),
            )
        self.n += 1
        run = os.path.join(self.d, "run%d" % self.n)
        touched = {"chunks/c%04d" % (m["i"] // 82 * 82) for m in new}
        self.seen = self.db.fetch(run, chunks=touched)
        return run

    def listing(self, into):
        """`list threading` and `list summary` (and meta/chat) into a fresh folder, as a relink's RUN; keeps the
        versions it saw for the write."""
        self.seen = self.db.fetch(into, chunks=set())
        return into

    def build(self, run, spec, work=None):
        p = os.path.join(self.d, "spec%d.json" % self.n)
        w(p, spec)
        return quiet(catchup.build, work or self.work, run, p)

    def write(self, run, **kw):
        return write_manifest(self.db, os.path.join(run, "out"), self.seen, **kw)


def tail_spec(th, new, nid="tail1111"):
    """A realistic build: a new conversation, one more message each for the busiest and the longest-quiet conversation
    (it comes back from an archive block), bullets, an answer, a deal and a mention."""
    built = [c for c in th["convs"] if c["members"]]
    busy = max(built, key=lambda c: max(c["members"]))
    quiet_ = min(built, key=lambda c: max(c["members"]))
    ids = [m["i"] for m in new]
    others = [m["i"] for m in new[2:] if m["f"] != "You"]
    return {
        "newconvs": [
            {"id": nid, "title": "Pack question", "tag": "Question", "outcome": "Still open", "key": ids[2:4]}
        ],
        "join": {busy["id"]: ids[:1], quiet_["id"]: ids[1:2], nid: ids[2:]},
        "bullets": {
            nid: [["Ana asked about a pack", ids[2:4]]],
            busy["id"]: [["One more reply here", ids[:1]]],
            quiet_["id"]: [["Came back to this", ids[1:2]]],
        },
        "answered": [{"conv": nid, "ask": ids[2], "answer": "Yes, still available", "refs": [ids[3]]}],
        "deals": [{"kind": "sale", "tag": "For sale", "conv": nid, "text": "Pack, $80", "refs": [ids[4]]}],
        "mentions": [{"note": "Named you", "refs": [[others[-1]]]}] if others else [],
    }


def without_times(o):
    return {k: v for k, v in o.items() if k not in ("builtAt", "generatedAt", "rev", "summaryRev")}


class TestLayout(unittest.TestCase):
    """v1.17: threading and summary are collections of documents that never approach the 256 KiB cap (BACKLOG B43)."""

    def setUp(self):
        self.t = tempfile.TemporaryDirectory()
        self.d = self.t.name

    def tearDown(self):
        self.t.cleanup()

    def patch(self, **kw):
        for k, v in kw.items():
            old = getattr(catchup, k)
            setattr(catchup, k, v)
            self.addCleanup(setattr, catchup, k, old)

    def headroom(self, db):
        """Every threading and summary document at most half the cap: at least 2x headroom."""
        sz = db.layout_sizes()
        big = max(sz.items(), key=lambda kv: kv[1])
        self.assertLessEqual(big[1], FakeDB.DOC // 2, big)
        return big

    def test_fake_db_enforces_the_real_limits(self):
        db = FakeDB()
        with self.assertRaisesRegex(Refused, "over 262,144"):
            db.put("x/big", {"b": "x" * 262144})
        db.put("x/a", {"v": 1})
        put = lambda i, **kw: dict({"op": "set", "collection": "x", "doc_id": i, "data": kw.pop("data", {})}, **kw)
        with self.assertRaisesRegex(Refused, "needs if_version"):
            db.batch([put("a")])
        with self.assertRaisesRegex(Refused, "changed"):
            db.batch([put("a", if_version=7)])
        with self.assertRaisesRegex(Refused, "1-50 writes"):
            db.batch([put("n%d" % k) for k in range(51)])
        with self.assertRaisesRegex(Refused, "over 1 MiB"):
            db.batch([put("n%d" % k, data={"b": "x" * 200000}) for k in range(6)])
        with self.assertRaisesRegex(Refused, "would be"):
            db.batch([put("n0", data={"b": "x" * 262144})])
        with self.assertRaisesRegex(Refused, "needs if_version"):
            db.batch([put("new"), put("a")])  # all or nothing
        self.assertNotIn("x/new", db.docs)
        db.batch([put("new"), put("a", data={"v": 2}, if_version=1)])
        self.assertEqual((db.docs["x/a"], db.ver["x/a"]), ({"v": 2}, 2))

    def test_migration_from_the_old_layout_keeps_everything_and_fromI(self):
        """The owner's page on Nov 11, in miniature: one threading document near the cap, and a summary that earlier
        sessions cut down to the conversations after fromI. The first build converts both; nothing is dropped."""
        msgs, th, sm = synth.chat(6400, seed=5)
        sm = synth.drop_before(sm, th, 2797)
        live = Live(self.d, msgs, th, sm, "old")
        bt, bs = copy.deepcopy(live.db.merged())
        self.assertGreater(FakeDB.size(bt), 150000)
        self.assertIn(
            "threading and summary in the single-document layout: the next build converts it", live.bootstrap()
        )
        new = synth.more(6400, 20)
        run = live.run(new)
        out = live.build(run, tail_spec(th, new))
        self.assertIn("build ok: #6400-#6419", out)
        man = live.write(run)
        self.assertEqual(len(man["batches"]), 1)
        cur = live.db.docs
        self.assertEqual((cur["threading/current"]["layout"], cur["summary/current"]["layout"]), (2, 2))
        self.assertNotIn("links", cur["threading/current"])
        self.assertEqual(cur["summary/current"]["fromI"], 2797, "fromI is kept as is")
        t, s = live.db.merged()
        self.assertEqual(s["fromI"], 2797)
        # nothing dropped: every conversation, bullet, link and list item from before is still there, in order
        after = {c["id"]: c for c in s["convs"]}
        for c in bs["convs"]:
            self.assertEqual(after[c["id"]]["synopsis"][: len(c["synopsis"])], c["synopsis"])
        self.assertEqual(s["answered"][1:], bs["answered"])
        self.assertEqual(s["mentions"][1:], bs["mentions"])
        self.assertEqual(s["deals"][:-1], bs["deals"])
        tc = {c["id"]: c["members"] for c in t["convs"]}
        for c in bt["convs"]:
            self.assertEqual(tc[c["id"]][: len(c["members"])], c["members"])
        self.assertTrue(all(t["links"][k] == v for k, v in bt["links"].items()))
        quiet_ = tail_spec(th, new)["join"]
        revived = [c for c in quiet_ if c != "tail1111" and c not in {x["id"] for x in bs["convs"]}]
        self.assertEqual(len(revived), 1, "the longest-quiet conversation's summary was among those dropped")
        self.assertEqual(
            [b["t"] for b in after[revived[0]]["synopsis"]], ["Came back to this"], "its summary starts again"
        )
        # what the database now holds is exactly what WORK built, and a fresh bootstrap reads it back the same
        self.assertEqual(t, r(os.path.join(self.d, "work", "base", "threading.json")))
        self.assertEqual(s, r(os.path.join(self.d, "work", "base", "summary.json")))
        self.assertEqual(t, r(os.path.join(run, "out", "merged", "threading.json")))
        live.bootstrap(os.path.join(self.d, "work2"))
        for f in ("all.json", "base/threading.json", "base/summary.json", "state.json"):
            self.assertEqual(r(os.path.join(self.d, "work2", f)), r(os.path.join(self.d, "work", f)), f)
        self.headroom(live.db)

    def test_build_at_scale_every_document_under_the_cap(self):
        """6.4k, 25k and 50k messages (the design target): every document at most half the cap, a build writes a few
        documents, and the tool's batch limits hold."""
        for n in (6400, 25000, 50000):
            with self.subTest(n=n):
                d = os.path.join(self.d, str(n))
                msgs, th, sm = synth.chat(n - 20, seed=n)
                if n >= 6400:
                    self.assertGreater(FakeDB.size(sm), FakeDB.DOC, "one summary document couldn't hold this")
                live = Live(d, msgs, th, sm, "new")
                live.bootstrap()
                new = synth.more(n - 20, 20)
                run = live.run(new)
                self.assertIn("build ok", live.build(run, tail_spec(th, new)))
                man = live.write(run)
                self.assertLessEqual(sum(map(len, man["batches"])), 6, man["sizes"])
                big = self.headroom(live.db)
                t, s = live.db.merged()
                self.assertEqual(len(t["convs"]), len(th["convs"]) + 1)
                self.assertEqual(t["to"], n - 1)
                print(
                    "\n  %d messages: %d layout documents, largest %s %d bytes; the build wrote %d in %d batch"
                    % (n, len(live.db.layout_sizes()), *big, sum(map(len, man["batches"])), len(man["batches"])),
                    end="",
                )

    def test_link_correction_lands_in_its_block(self):
        msgs, th, sm = synth.chat(3500, seed=11)
        live = Live(self.d, msgs, th, sm, "new")
        live.bootstrap()
        conv = next(c for c in th["convs"] if 1234 in c["members"])
        parent = next(i for i in conv["members"][::-1] if i < 1234 and th["links"].get("1234", [None])[0] != i)
        before = live.db.docs["threading/current"]["blocks"]
        spec = os.path.join(self.d, "relink.json")
        w(spec, {"relink": {"1234": [parent, "i"]}})
        rrun = live.listing(os.path.join(self.d, "rrun"))
        out = os.path.join(rrun, "out")
        self.assertIn("relink ok: 1 change(s)", quiet(catchup.relink, live.work, rrun, spec))
        man = r(os.path.join(out, "manifest.json"))
        made = [e["doc_id"] for bt in man["batches"] for e in bt]
        self.assertEqual(len(made), 2, made)
        self.assertTrue(made[0].startswith("b001000-") and made[1] == "current", made)
        sv = {p: v for p, v in live.db.ver.items() if p.startswith("summary/")}
        write_manifest(live.db, out, live.seen)
        t, _ = live.db.merged()
        self.assertEqual(t["links"]["1234"], [parent, "i"])
        now = live.db.docs["threading/current"]["blocks"]
        self.assertEqual(
            [b for b in now if not b.startswith("b001000-")], [b for b in before if not b.startswith("b001000-")]
        )
        self.assertEqual({p: v for p, v in live.db.ver.items() if p.startswith("summary/")}, sv, "summary untouched")
        # the same correction inside a build lands in the same block, next to the block the new messages go to
        new = synth.more(3500, 20)
        run = live.run(new)
        spec = dict(tail_spec(t, new), relink={"1234": None})
        live.build(run, spec)
        made = [e["doc_id"] for bt in r(os.path.join(run, "out", "manifest.json"))["batches"] for e in bt]
        self.assertTrue(
            any(x.startswith("b001000-") for x in made) and any(x.startswith("b003000-") for x in made), made
        )
        live.write(run)
        self.assertNotIn("1234", live.db.merged()[0]["links"])

    def test_interrupted_migration_is_safe_and_a_retry_finishes_it(self):
        msgs, th, sm = synth.chat(2600, seed=13)
        live = Live(self.d, msgs, th, sm, "old")
        before = copy.deepcopy(live.db.merged())
        live.bootstrap()
        new = synth.more(2600, 20)
        run = live.run(new)
        spec = tail_spec(th, new)
        live.build(run, spec)
        whole = r(os.path.join(run, "out", "merged", "summary.json"))
        live.write(run, one_by_one=True)  # the blocks landed, then the run died before the `current` documents
        self.assertGreater(len(live.db.coll("threading")), 1)
        self.assertEqual(live.db.merged(), before, "until `current` names them, new blocks change nothing anyone reads")
        # the next session: a fresh WORK, bootstrapped from what's there, builds the same messages again
        work2 = os.path.join(self.d, "work2")
        live.bootstrap(work2)
        run2 = live.run(new, imported=True)
        live.build(run2, spec, work2)
        man = r(os.path.join(run2, "out", "manifest.json"))
        self.assertEqual(
            [e["doc_id"] for bt in man["batches"] for e in bt], ["current", "current"], "blocks already there"
        )
        live.write(run2)
        t, s = live.db.merged()
        self.assertEqual(without_times(s), without_times(whole))
        self.assertEqual(t, r(os.path.join(work2, "base", "threading.json")))
        self.assertEqual(man["cleanup"], [])

    def test_interrupted_between_batches_and_before_cleanup(self):
        self.patch(BATCH_DOCS=2)
        msgs, th, sm = synth.chat(2600, seed=21)
        live = Live(self.d, msgs, th, sm, "old")
        before = copy.deepcopy(live.db.merged())
        live.bootstrap()
        new = synth.more(2600, 20)
        run = live.run(new)
        live.build(run, tail_spec(th, new))
        man = r(os.path.join(run, "out", "manifest.json"))
        self.assertGreater(len(man["batches"]), 2)
        self.assertTrue(all(len(b) <= 2 for b in man["batches"]))
        live.write(run, upto=1)
        self.assertEqual(live.db.merged(), before)
        work2 = os.path.join(self.d, "work2")
        live.bootstrap(work2)
        run2 = live.run(new, imported=True)
        live.build(run2, tail_spec(th, new), work2)
        live.write(run2, cleanup=False)  # done, but the run stopped before deleting the old blocks
        t, s = copy.deepcopy(live.db.merged())
        self.assertEqual(t, r(os.path.join(work2, "base", "threading.json")))
        new2 = synth.more(2620, 20, seed=4)
        run3 = live.run(new2)
        live.build(run3, {"join": {"tail1111": [m["i"] for m in new2]}}, work2)
        man3 = live.write(run3)
        self.assertTrue(man3["cleanup"])
        named = set(live.db.docs["threading/current"]["blocks"]) | set(live.db.docs["summary/current"]["blocks"])
        self.assertEqual(
            {p.split("/")[1] for p in live.db.layout_sizes()} - {"current"}, named, "no unused blocks left"
        )

    def test_hard_size_check(self):
        live = Live(self.d, *small(50))
        live.bootstrap()
        new = [msg(i, "Ben", "n%d" % i, h=10, mi=i % 60) for i in range(50, 80)]
        run = live.run(new)
        long = " ".join(["abcdefghi"] * 15)
        spec = {
            "join": {"a": list(range(50, 80))},
            "bullets": {"a": [[long, [50 + k % 30]] for k in range(1700)]},
        }
        before = live.db.layout_sizes()
        with self.assertRaisesRegex(
            AssertionError,
            r"summary/current would be \d+ bytes, over the 245760-byte limit .*Nothing was written and WORK is unchanged\. "
            r"Never drop or shorten .*largest conversations: a \(",
        ):
            live.build(run, spec)
        self.assertEqual(json.loads(json.dumps(r(os.path.join(live.work, "state.json"))))["base"], 49)
        self.assertFalse(os.path.exists(os.path.join(run, "out")))
        self.assertEqual(live.db.layout_sizes(), before)

    def test_bootstrap_from_either_layout_gives_the_same_state(self):
        msgs, th, sm = synth.chat(2600, seed=17)
        a = Live(os.path.join(self.d, "a"), msgs, th, sm, "old")
        b = Live(os.path.join(self.d, "b"), msgs, th, sm, "new")
        self.assertGreater(len(b.db.coll("summary")), 2)
        a.bootstrap()
        b.bootstrap()
        for f in ("all.json", "base/threading.json", "base/summary.json", "state.json"):
            self.assertEqual(r(os.path.join(a.work, f)), r(os.path.join(b.work, f)), f)

    def test_split_and_merge_keep_every_item_in_order(self):
        """Lists in any order, items with no message numbers, empty conversations, an old string synopsis: merging the
        documents gives back exactly what was split, for several block sizes and activeFrom values."""
        for seed in range(6):
            for block in (7, 50, 1000):
                rnd = random.Random(seed)
                self.patch(BLOCK=block)
                msgs, th, sm = synth.chat(700, seed=seed, per_build=5)
                rnd.shuffle(sm["answered"])
                sm["answered"].insert(0, {"conv": sm["convs"][-1]["id"], "ask": 3, "answer": "late", "refs": []})
                sm["deals"][0]["refs"].append(690)  # dealEdit adds a later message to an old deal
                sm["mentions"].insert(5, {"note": "no refs", "refs": []})
                sm["convs"].insert(
                    3, {"id": "str", "tag": "", "synopsis": "Old one. Two sentences.", "outcome": "", "key": []}
                )
                sm["convs"].append({"id": "nothing", "tag": "", "synopsis": [], "outcome": "", "key": []})
                th["convs"].append({"id": "nothing", "title": "No messages yet", "members": []})
                t = catchup._canon_threading(copy.deepcopy(th))
                docs = catchup.layout_docs(t, copy.deepcopy(sm), active_from=rnd.choice([0, 100, 333]))
                by = lambda c: {p.split("/")[1]: d for p, d in docs.items() if p.startswith(c + "/")}
                self.assertEqual(catchup.merge_threading(by("threading")), t)
                self.assertEqual(catchup.merge_summary(by("summary")), sm)
                for c in ("threading", "summary"):
                    self.assertEqual(sorted(by(c)), sorted(docs[c + "/current"]["blocks"] + ["current"]))

    def test_roots_survive_the_layout_and_a_bootstrap_and_the_next_build(self):
        """B139: threading's `roots` sits in threading/current: split and merge give it back, a bootstrap reads it into
        base/threading.json, and a later build keeps it."""
        msgs, th, sm = synth.chat(2600, seed=41)
        th["roots"] = [3, 1234, 2590]
        docs = catchup.layout_docs(catchup._canon_threading(copy.deepcopy(th)), copy.deepcopy(sm), 0)
        self.assertEqual(docs["threading/current"]["roots"], [3, 1234, 2590])
        by = {p.split("/")[1]: d for p, d in docs.items() if p.startswith("threading/")}
        self.assertEqual(catchup.merge_threading(by)["roots"], [3, 1234, 2590])
        live = Live(self.d, msgs, th, sm, "new")
        live.bootstrap()
        self.assertEqual(r(os.path.join(live.work, "base", "threading.json"))["roots"], [3, 1234, 2590])
        new = synth.more(2600, 20)
        run = live.run(new)
        busy = max(live.db.merged()[0]["convs"], key=lambda c: max(c["members"]))
        live.build(run, {"join": {busy["id"]: [m["i"] for m in new]}})
        live.write(run)
        self.assertEqual(live.db.merged()[0]["roots"], [3, 1234, 2590])

    def test_an_ordinary_build_rewrites_only_the_newest_block(self):
        msgs, th, sm = synth.chat(2500, seed=19)
        live = Live(self.d, msgs, th, sm, "new")
        live.bootstrap()
        for k in range(2):
            new = synth.more(2500 + 20 * k, 20, seed=k)
            run = live.run(new)
            busy = max(live.db.merged()[0]["convs"], key=lambda c: max(c["members"]))
            live.build(run, {"join": {busy["id"]: [m["i"] for m in new]}})
            man = live.write(run)
            made = [e["collection"] + "/" + e["doc_id"] for bt in man["batches"] for e in bt]
            self.assertEqual(
                [m for m in made if "/b" in m and m.startswith("threading/")][0][:18], "threading/b002000-"
            )
            self.assertEqual(len(made), 3, made)  # the newest threading block, then both `current` documents
            self.assertEqual([e["doc_id"][:8] for g in man["cleanup"] for e in g], ["b002000-"])

    def test_cleanup_deletes_only_blocks_the_replaced_current_named(self):
        """Review of #31, finding 1: blocks no `current` names, and documents that aren't blocks, are never deleted."""
        msgs, th, sm = synth.chat(2500, seed=23)
        live = Live(self.d, msgs, th, sm, "new")
        live.db.put("summary/notes-kept", {"from": "an earlier session"})
        live.db.put("threading/b009000-deadbeef", {"start": 9000})
        live.bootstrap()
        named = {c: set(live.db.docs[c + "/current"]["blocks"]) for c in ("threading", "summary")}
        new = synth.more(2500, 20)
        run = live.run(new)
        live.build(run, tail_spec(th, new))
        man = live.write(run)
        gone = {e["collection"] + "/" + e["doc_id"] for g in man["cleanup"] for e in g}
        dropped = {c + "/" + b for c in named for b in named[c] - set(live.db.docs[c + "/current"]["blocks"])}
        self.assertTrue(gone)
        self.assertEqual(gone, dropped)
        for p in ("threading/b009000-deadbeef", "summary/notes-kept", "threading/current"):
            self.assertIn(p, live.db.docs)

    def test_build_refuses_when_another_session_built(self):
        live = Live(self.d, *small(5))
        live.bootstrap()
        live.db.put("threading/current", dict(live.db.docs["threading/current"], builtAt="Wed Nov 11, 9:05 PM"))
        run = live.run([msg(5, "Ben", "x")])
        with self.assertRaisesRegex(
            AssertionError, "threading/current changed since WORK was bootstrapped .*Bootstrap WORK again"
        ):
            live.build(run, {"join": {"a": [5]}})

    def test_work_from_an_older_catchup_needs_a_bootstrap(self):
        live = Live(self.d, *small(5))
        live.bootstrap()
        os.remove(os.path.join(live.work, "base", "layout.json"))
        run = live.run([msg(5, "Ben", "x")])
        with self.assertRaisesRegex(AssertionError, "older catchup.py .*bootstrap it again"):
            live.build(run, {"join": {"a": [5]}})

    def test_a_big_migration_fits_the_tool_in_several_batches(self):
        self.patch(BLOCK=20)
        msgs, th, sm = synth.chat(1500, seed=29)
        live = Live(self.d, msgs, th, sm, "old")
        live.bootstrap()
        new = synth.more(1500, 20)
        run = live.run(new)
        live.build(run, tail_spec(th, new))
        man = live.write(run)  # FakeDB refuses any batch over 50 writes or 1 MiB
        self.assertGreater(len(man["batches"]), 2)
        self.assertTrue(all(len(b) <= catchup.BATCH_DOCS for b in man["batches"]))
        self.assertEqual(live.db.merged()[0], r(os.path.join(live.work, "base", "threading.json")))


class TestReview31(unittest.TestCase):
    """Findings of the independent review of PR #31 (v1.17.0), each reproduced before it was fixed."""

    def setUp(self):
        self.t = tempfile.TemporaryDirectory()
        self.d = self.t.name

    def tearDown(self):
        self.t.cleanup()

    def deal(self, live):
        return any(x.get("text") == "Pack, $80" for x in live.db.merged()[1]["deals"])

    def test_a_current_an_older_skill_wrote_never_leads_to_deleting_blocks(self):
        """Finding 1 (s6): after 1.17 converts a page, a 1.16 session writes its stale single documents (left in a
        reused RUN/out) to both `current` documents. The next build's cleanup used to delete the blocks that held the
        conversion build, and with them its deal."""
        msgs, th, sm = synth.chat(2600, seed=13)
        live = Live(self.d, msgs, th, sm, "old")
        stale_t, stale_s = copy.deepcopy(th), copy.deepcopy(sm)
        live.bootstrap()
        new = synth.more(2600, 20)
        run = live.run(new)
        live.build(run, tail_spec(th, new))
        live.write(run)
        self.assertTrue(self.deal(live))
        kept = {p for p in live.db.docs if "/b" in p}
        live.db.batch(
            [
                {
                    "op": "set",
                    "collection": c,
                    "doc_id": "current",
                    "data": x,
                    "if_version": live.db.ver[c + "/current"],
                }
                for c, x in (("threading", stale_t), ("summary", stale_s))
            ]
        )
        out = live.bootstrap(os.path.join(self.d, "w2"))
        run2 = live.run(new, imported=True)
        busy = max(th["convs"], key=lambda c: max(c["members"]))
        live.build(run2, {"join": {busy["id"]: [m["i"] for m in new]}}, os.path.join(self.d, "w2"))
        man = live.write(run2)
        self.assertEqual(man["cleanup"], [], "the replaced current was a single document: it named no blocks")
        self.assertTrue(kept <= set(live.db.docs), "every block of the conversion build is still stored")
        self.assertIn(
            "WARN block documents no current names hold messages through #2619, past threading/current's #2599", out
        )
        self.assertIn("block document(s) no current names, left alone", out)

    def test_a_reused_run_folder_loses_its_legacy_files(self):
        """Finding 1: a 1.16 build's RUN/out/threading.json and summary.json must not survive a 1.17 build in the same
        RUN folder, where a model could take them for this build's output."""
        live = Live(self.d, *small(20))
        live.bootstrap()
        run = live.run([msg(20, "Ben", "x", mi=20)])
        for f in ("threading.json", "summary.json"):
            w(os.path.join(run, "out", f), {"stale": True})
        live.build(run, {"join": {"a": [20]}})
        self.assertFalse(os.path.exists(os.path.join(run, "out", "threading.json")))
        self.assertFalse(os.path.exists(os.path.join(run, "out", "summary.json")))
        self.assertTrue(os.path.exists(os.path.join(run, "out", "manifest.json")))

    def test_relink_after_cleanup_writes_the_block_it_names(self):
        """Finding 2 (S3): a build changes a link and its cleanup deletes the old block; a relink that undoes the change
        hashes back to that deleted block's id, and used to write a `current` naming it without creating it."""
        msgs, th, sm = synth.chat(3500, seed=11)
        live = Live(self.d, msgs, th, sm, "new")
        live.bootstrap()
        orig = th["links"].get("1234")
        conv = next(c for c in th["convs"] if 1234 in c["members"])
        parent = next(i for i in conv["members"][::-1] if i < 1234 and (orig is None or orig[0] != i))
        new = synth.more(3500, 20)
        run = live.run(new)
        live.build(run, dict(tail_spec(th, new), relink={"1234": [parent, "i"]}))
        man = live.write(run)
        gone = [e["doc_id"] for g in man["cleanup"] for e in g if e["doc_id"].startswith("b001000-")]
        self.assertEqual(len(gone), 1)
        spec = os.path.join(self.d, "rl.json")
        w(spec, {"relink": {"1234": orig}})
        rrun = live.listing(os.path.join(self.d, "rrun"))
        quiet(catchup.relink, live.work, rrun, spec)
        made = [e["doc_id"] for bt in r(os.path.join(rrun, "out", "manifest.json"))["batches"] for e in bt]
        self.assertEqual(made, [gone[0], "current"], "the block comes back as a new document")
        write_manifest(live.db, os.path.join(rrun, "out"), live.seen)
        cur = live.db.docs["threading/current"]
        self.assertEqual([b for b in cur["blocks"] if "threading/" + b not in live.db.docs], [])
        self.assertEqual(live.db.merged()[0]["links"].get("1234"), orig)
        self.assertIn("bootstrap ok", live.bootstrap(os.path.join(self.d, "w3")))
        self.assertEqual(r(os.path.join(live.work, "base", "layout.json"))["threading"], cur["blocks"])

    def test_build_and_relink_refuse_an_incomplete_listing(self):
        """Finding 3 (s5): with only the two `current` documents in RUN (what 1.16's step 5 fetched), a build used to
        write `current` documents naming blocks it never listed."""
        msgs, th, sm = synth.chat(3500, seed=11)
        live = Live(self.d, msgs, th, sm, "new")
        live.bootstrap()
        new = synth.more(3500, 20)
        run = live.run(new)
        for c in ("threading", "summary"):
            for f in os.listdir(os.path.join(run, c)):
                if f != "current.json":
                    os.remove(os.path.join(run, c, f))
        with self.assertRaisesRegex(
            AssertionError,
            r"RUN/threading/current names b\d{6}-\w+, .* not in RUN: list the whole threading collection",
        ):
            live.build(run, tail_spec(th, new))
        self.assertFalse(os.path.exists(os.path.join(run, "out")))
        shutil.rmtree(os.path.join(run, "threading"))
        with self.assertRaisesRegex(AssertionError, "RUN has no threading/current.json: list the whole threading"):
            live.build(run, tail_spec(th, new))
        spec = os.path.join(self.d, "rl.json")
        w(spec, {"relink": {"1234": None}})
        with self.assertRaisesRegex(AssertionError, "RUN has no threading/current.json"):
            quiet(catchup.relink, live.work, os.path.join(self.d, "empty"), spec)

    def test_bootstrap_says_what_to_do_about_a_missing_block(self):
        """Finding 4: fetching again doesn't bring back a block that was deleted."""
        msgs, th, sm = synth.chat(2500, seed=3)
        live = Live(self.d, msgs, th, sm, "new")
        b = live.db.docs["threading/current"]["blocks"][1]
        del live.db.docs["threading/" + b]
        with self.assertRaisesRegex(
            AssertionError,
            "threading/current names %s, which is not in the folder. Fetch the whole threading collection .*If it's "
            "still missing after that, it was deleted: write nothing, and tell the user" % b,
        ):
            live.bootstrap()

    def test_a_partly_applied_write_stops_bootstrap_and_rollback_recovers(self):
        """Finding 5: a tool that applies a batch one write at a time and stops after threading/current leaves threading
        a build ahead of summary. Bootstrap stops and says how to recover; --rollback rebuilds those messages."""
        msgs, th, sm = synth.chat(2600, seed=31)
        live = Live(self.d, msgs, th, sm, "new")
        live.bootstrap()
        new = synth.more(2600, 20)
        run = live.run(new)
        spec = tail_spec(th, new)
        live.build(run, spec)
        whole = {c: r(os.path.join(run, "out", "merged", c + ".json")) for c in ("threading", "summary")}
        man = r(os.path.join(run, "out", "manifest.json"))
        writes = [e["collection"] + "/" + e["doc_id"] for bt in man["batches"] for e in bt]
        live.write(run, stop_after=writes.index("threading/current") + 1)
        t, s = live.db.merged()
        self.assertEqual((t["to"], s["toI"]), (2619, 2599))
        w2 = os.path.join(self.d, "w2")
        with self.assertRaisesRegex(
            AssertionError,
            r"threading/current is built through #2619 but summary/current through #2599: the last write was only "
            r"partly applied\. Nothing was changed\. .*--rollback`: #2600-#2619 then count as not built yet",
        ):
            live.bootstrap(w2)
        self.assertFalse(os.path.exists(os.path.join(w2, "state.json")), "WORK isn't made")
        dbd = os.path.join(self.d, "dbr")
        live.db.fetch(dbd)
        self.assertIn("rolled threading back from #2619 to #2599", quiet(catchup.bootstrap, w2, dbd, True))
        run2 = live.run(new, imported=True)
        self.assertIn("build ok: #2600-#2619", live.build(run2, spec, w2))
        live.write(run2)
        t, s = live.db.merged()
        for c, got in (("threading", t), ("summary", s)):
            self.assertEqual(without_times(got), without_times(whole[c]), c)


class TestIssue33(unittest.TestCase):
    """Found on the first live refresh on 1.17.0 (GitHub issue #33)."""

    def setUp(self):
        self.t = tempfile.TemporaryDirectory()
        self.d = self.t.name

    def tearDown(self):
        self.t.cleanup()

    def collection(self, db, c):
        return {p.split("/", 1)[1]: d for p, d in db.docs.items() if p.startswith(c + "/")}

    def test_conversation_ids_used_twice_are_renamed_and_the_conversion_goes_through(self):
        msgs = [msg(i, "Ana", "m%d" % i, mi=i % 60) for i in range(200)]
        th = {
            "convs": [
                {"id": "a", "title": "A", "members": list(range(0, 50))},
                {"id": "b", "title": "B", "members": list(range(50, 100))},
                {"id": "a", "title": "A again", "members": list(range(100, 150))},
                {"id": "b", "title": "B again", "members": list(range(150, 200))},
            ],
            "links": {},
            "to": 199,
            "note": "",
        }
        sm = dict(EMPTY_SM, convs=[{"id": "a", "tag": "", "synopsis": [], "outcome": "", "key": []}], toI=199)
        live = Live(self.d, msgs, th, sm)
        out = live.bootstrap()
        self.assertIn("conversation id(s) used twice, renamed: a -> a100, b -> b150", out)
        new = [msg(i, "Ben", "n%d" % i, mi=i % 60) for i in range(200, 204)]
        run = live.run(new)
        self.assertIn("build ok", live.build(run, {"join": {"a100": [200, 201], "b": [202, 203]}}))
        live.write(run)
        got = catchup.merge_threading(self.collection(live.db, "threading"))
        mem = {c["id"]: c["members"] for c in got["convs"]}
        self.assertEqual(sorted(mem), ["a", "a100", "b", "b150"])
        self.assertEqual(mem["a100"], list(range(100, 150)) + [200, 201])
        self.assertEqual(mem["b"], list(range(50, 100)) + [202, 203])
        self.assertEqual(mem["a"], list(range(0, 50)))

    def test_a_summary_with_an_id_used_twice_stops_bootstrap_with_what_to_do(self):
        msgs, th, sm = small(20)
        sm["convs"].append(dict(sm["convs"][0]))
        live = Live(self.d, msgs, th, sm)
        with self.assertRaisesRegex(
            AssertionError, r"summary has more than one conversation with id a: nothing was changed"
        ):
            live.bootstrap()

    def test_chunk_names_come_from_the_stored_chunks(self):
        """Chunks start where imports landed (c0000, c0049, …), not at multiples of chunkSize."""
        msgs, th, sm = small(120)
        th["convs"][0]["members"] = list(range(100))
        th["to"] = sm["toI"] = 99
        live = Live(self.d, msgs, th, sm)
        for p in [p for p in live.db.docs if p.startswith("chunks/")]:
            del live.db.docs[p]
        live.db.put("chunks/c0000", {"start": 0, "msgs": msgs[:49]})
        live.db.put("chunks/c0049", {"start": 49, "msgs": msgs[49:]})
        out = live.bootstrap()
        self.assertIn("#100-#119 are stored but not built yet: the next RUN must include chunks/c0049", out)
        self.assertEqual(r(os.path.join(live.work, "state.json"))["chunks"], [0, 49])
        self.assertEqual(catchup._chunk_names(40, 60, [0, 49], 82), ["chunks/c0000", "chunks/c0049"])
        self.assertEqual(catchup._chunk_names(90, 95, None, 82), ["chunks/c0082"], "an older WORK falls back")


CUT, FROM = 1200, 500  # the trim's cutoff (the live page: 2797) and the backup's fromI (1654)
OLD_SYN = "Ana asked about the tent. Ben said it sold."  # an old string synopsis: two sentences, so two bullets
OLD_BULLETS = [{"t": "Ana asked about the tent.", "refs": []}, {"t": "Ben said it sold.", "refs": []}]


def backup_parts(sm):
    """The full summary saved as the live session saved it: part a holds every field and half the conversations."""
    meta = {"what": "summary/current before a refresh dropped items to fit", "savedAt": "2026-11-12T01:00:00.000Z"}
    half = len(sm["convs"]) // 2
    a = dict({k: v for k, v in sm.items() if k != "convs"}, part="a", of=2, convs=sm["convs"][:half], **meta)
    return a, dict(part="b", of=2, convs=sm["convs"][half:], **meta)


def fetch_backups(db, into):
    """`list backups` into an out_dir."""
    for p, d in db.docs.items():
        if p.startswith("backups/"):
            w(os.path.join(into, p + ".json"), d)
    return into


class TestRestoreSummary(unittest.TestCase):
    """F10 (issue #32 §4): put back what a pre-1.17 refresh dropped from the summary, from the page's `backups`.

    Two pages start from the same 3,000-message history and get the same two later builds. One (U) was never trimmed;
    the other (T) was trimmed the way the live session trimmed it, saved its backup first, then converted to the block
    layout and continued two of the conversations it had dropped. Restored, T must equal U: nothing lost, nothing twice,
    every item in its place."""

    def setUp(self):
        self.t = tempfile.TemporaryDirectory()
        self.d = self.t.name

    def tearDown(self):
        self.t.cleanup()

    def restore(self, live, work, run, bk, dec=None, dry=False):
        if dec is not None:
            p = os.path.join(self.d, "decisions%d.json" % live.n)
            w(p, dec)
            dec = p
        return quiet(catchup.restore_summary, work, run, bk, dec, dry)

    def world(self):
        """-> (T, U, facts): both pages after their later builds, and what the trim did."""
        msgs, th, sm = synth.chat(3000, seed=41)
        sm["fromI"] = FROM
        last = {c["id"]: max(c["members"]) for c in th["convs"]}
        mem = {c["id"]: c["members"] for c in th["convs"]}
        dropped = [c["id"] for c in sm["convs"] if last[c["id"]] < CUT]
        kept = [c["id"] for c in sm["convs"] if last[c["id"]] >= CUT]
        for k, cid in enumerate(dropped):  # a third of the dropped conversations, and one kept one, in the old format
            if k % 3 == 0:
                next(c for c in sm["convs"] if c["id"] == cid)["synopsis"] = OLD_SYN
        sc = {c["id"]: c for c in sm["convs"]}
        sc[kept[5]]["synopsis"] = OLD_SYN
        X = next(c for c in dropped if sc[c]["synopsis"] == OLD_SYN)  # continued later: an old string synopsis
        lists = [c for c in dropped if isinstance(sc[c]["synopsis"], list) and len(mem[c]) >= 3]
        Y, A, O = lists[0], lists[1], lists[2]  # Y continued later; A's and O's questions still open
        asks = {o["ask"] for o in sm["open"]}
        oY, oA, oO = ({"conv": c, "ask": mem[c][0], "to": "anyone", "note": "Still around?"} for c in (Y, A, O))
        assert not {oY["ask"], oA["ask"], oO["ask"]} & asks
        sm["open"][1:1] = [oA]
        sm["open"][4:4] = [oY, oO]
        deal_conv = next(c for c in kept if [d["conv"] for d in sm["deals"]].count(c) == 1 and c != kept[5])
        K = next(c for c in kept if isinstance(sc[c]["synopsis"], list) and len(sc[c]["synopsis"]) >= 4)
        full = copy.deepcopy(sm)
        # the trim: conversations that ended before CUT and their items, then a few items of kept conversations
        trim = synth.drop_before(sm, th, CUT)
        next(c for c in trim["convs"] if c["id"] == K)["synopsis"] = sc[K]["synopsis"][2:]
        gone = {
            "answered": trim["answered"].pop(3),
            "deals": next(x for x in trim["deals"] if x["conv"] != deal_conv),
            "mentions": trim["mentions"].pop(6),
        }
        trim["deals"].remove(gone["deals"])
        T = Live(os.path.join(self.d, "t"), msgs, th, trim, "old")
        for p, x in zip(("a", "b"), backup_parts(full)):
            T.db.put("backups/summary-pre-prune-" + p, x)
        U = Live(os.path.join(self.d, "u"), msgs, th, full, "old")
        # two later builds on both pages; the first converts them to the block layout
        new1, new2 = synth.more(3000, 20, seed=3), synth.more(3020, 20, seed=4)
        ids1, ids2 = [m["i"] for m in new1], [m["i"] for m in new2]
        you = [m["i"] for m in new1 if m["f"] != "You"]
        spec1 = {
            "newconvs": [{"id": "tail1112", "title": "Pack", "tag": "Question", "outcome": "Open", "key": ids1[4:6]}],
            "join": {X: ids1[:2], Y: ids1[2:4], "tail1112": ids1[4:]},
            "bullets": {
                X: [["Came back to the tent", ids1[:1]]],
                Y: [["Ben answered at last", ids1[3:4]]],
                "tail1112": [["Ana asked about a pack", ids1[4:5]]],
            },
            "answered": [{"conv": Y, "ask": oY["ask"], "answer": "Yes, it fits", "refs": ids1[3:4]}],
            "mentions": [{"note": "Named you", "refs": [[you[-1]]]}],
        }
        spec2 = {
            "join": {deal_conv: ids2[:1], "tail1112": ids2[1:]},
            "dealEdit": {deal_conv: {"text": "Price dropped", "addRefs": ids2[:1]}},
            "deals": [{"kind": "sale", "tag": "For sale", "conv": "tail1112", "text": "Pack, $80", "refs": ids2[1:2]}],
            "open": [{"conv": "tail1112", "ask": ids2[2], "to": "anyone", "note": "Price?"}],
            "bullets": {"tail1112": [["Price dropped to $80", ids2[1:2]]]},
        }
        for live, close in ((T, []), (U, [oY["ask"]])):  # only U still had oY open to close
            live.bootstrap()
            for new, spec in ((new1, dict(spec1, closeOpen=close)), (new2, spec2)):
                run = live.run(new)
                self.assertIn("build ok", live.build(run, spec))
                live.write(run)
        facts = dict(
            full=full, trim=trim, dropped=dropped, kept=kept, X=X, Y=Y, K=K, oA=oA, oO=oO, oY=oY, mem=mem, gone=gone
        )
        return T, U, facts

    def ready(self, T, tag):
        """The procedure's reads: fetch everything and bootstrap a fresh WORK, list the collections, list backups."""
        work = os.path.join(self.d, "work-" + tag)
        T.bootstrap(work)
        run = T.listing(os.path.join(self.d, "run-" + tag))
        return work, run, fetch_backups(T.db, os.path.join(self.d, "bk-" + tag))

    def snapshot(self, work):
        return {f: r(os.path.join(work, f)) for f in catchup.WFILES}

    def test_restore_puts_back_everything_the_trim_dropped(self):
        T, U, f = self.world()
        full, trim = f["full"], f["trim"]
        work, run, bk = self.ready(T, "1")
        n_syn = lambda c: 2 if c["synopsis"] == OLD_SYN else len(c["synopsis"])
        sc = {c["id"]: c for c in full["convs"]}
        qkey = lambda o: (o["conv"], o["ask"])
        answered = {qkey(a) for a in full["answered"]} | {qkey(f["oY"])}  # in the backup's answers, or answered since
        dropped_open = [o for o in full["open"] if o["conv"] in f["dropped"]]
        cands = [o for o in dropped_open if qkey(o) not in answered]
        self.assertIn(f["oA"], cands)
        self.assertIn(f["oO"], cands)
        self.assertNotEqual(T.db.docs["summary/current"].get("layout"), None, "converted to the block layout")
        self.assertEqual(T.db.merged()[1]["fromI"], CUT)
        counts = lambda opened: [
            "  convs: %d restored, 3 merged, %d already present, 0 skipped"
            % (len(f["dropped"]) - 2, len(f["kept"]) - 1),
            "  bullets: %d restored, %d already present, 0 skipped"
            % (sum(n_syn(sc[c]) for c in f["dropped"]) + 2, sum(n_syn(sc[c]) for c in f["kept"]) - 2),
            opened
            + ", %d already present, %d already answered, 0 skipped"
            % (len([o for o in full["open"] if o["conv"] in f["kept"]]), len(dropped_open) - len(cands)),
            "  answered: %d restored, %d already present, 0 skipped"
            % (len(full["answered"]) - len(trim["answered"]), len(trim["answered"])),
            "  deals: %d restored, %d already present, 0 skipped"
            % (len(full["deals"]) - len(trim["deals"]), len(trim["deals"])),
            "  mentions: %d restored, %d already present, 0 skipped"
            % (len(full["mentions"]) - len(trim["mentions"]), len(trim["mentions"])),
            "  fromI: %d -> %d" % (CUT, FROM),
        ]
        before_db, before_work = copy.deepcopy(T.db.docs), self.snapshot(work)
        # the dry run: counts only, nothing written
        out = self.restore(T, work, run, bk, dry=True)
        self.assertEqual(out.splitlines()[1:8], counts("  open: %d to decide" % len(cands)), out)
        self.assertIn("dry run: nothing written. %d open question(s) need a decision" % len(cands), out)
        for x in [OLD_SYN, "Ben", "Ana"] + [
            c["synopsis"][0]["t"] for c in full["convs"] if isinstance(c["synopsis"], list) and c["synopsis"]
        ][:20]:
            self.assertNotIn(x, out, "the dry run never prints text")
        self.assertFalse(os.path.exists(os.path.join(run, "out")))
        # without DECISIONS: the open questions to check, and nothing else
        out = self.restore(T, work, run, bk)
        self.assertIn("Nothing written. %d open question(s) to decide" % len(cands), out)
        self.assertEqual(os.listdir(os.path.join(run, "out")), ["restore-open.json"])
        self.assertEqual(self.snapshot(work), before_work, "WORK unchanged")
        self.assertFalse(os.path.exists(os.path.join(work, "prev")))
        self.assertEqual(T.db.docs, before_db, "database unchanged")
        ro = r(os.path.join(run, "out", "restore-open.json"))
        self.assertEqual([q["ask"] for q in ro["questions"]], [o["ask"] for o in cands])
        self.assertEqual(ro["template"], {str(o["ask"]): "open" for o in cands})
        qa = next(q for q in ro["questions"] if q["ask"] == f["oA"]["ask"])
        self.assertEqual(qa["message"]["i"], f["oA"]["ask"])
        self.assertEqual([m["i"] for m in qa["after"]], [i for i in f["mem"][f["oA"]["conv"]] if i > f["oA"]["ask"]])
        self.assertTrue(all(m["b"] == T.msgs[m["i"]]["b"] for m in qa["after"]))
        # the decisions: A's question was answered by the next message in its conversation; the rest stay open
        refs = [f["mem"][f["oA"]["conv"]][1]]
        dec = {str(o["ask"]): "open" for o in cands}
        dec[str(f["oA"]["ask"])] = {"answer": "Ben has one", "refs": refs}
        out = self.restore(T, work, run, bk, dec, dry=True)
        self.assertEqual(
            out.splitlines()[1:8], counts("  open: %d restored, 1 answered (DECISIONS)" % (len(cands) - 1))
        )
        self.assertEqual(self.snapshot(work), before_work)
        out = self.restore(T, work, run, bk, dec)
        self.assertEqual(
            out.splitlines()[1:8], counts("  open: %d restored, 1 answered (DECISIONS)" % (len(cands) - 1))
        )
        self.assertIn("restore ok", out)
        man = T.write(run)  # pinned from the listing; refresh/status (the lock) in the last batch
        self.assertTrue(man["batches"][-1][-1]["pin"] and man["batches"][-1][-1]["doc_id"] == "current")
        self.assertEqual(
            [e["doc_id"] for bt in man["batches"] for e in bt if e["collection"] == "threading"],
            ["current"],
            "threading: only its current, for the shared rev; no block changes",
        )
        # restored, T is U: the backup plus everything built after it
        t_t, t_s = T.db.merged()
        u_t, u_s = U.db.merged()
        want = copy.deepcopy(u_s)
        for c in want["convs"]:
            if c["id"] in f["dropped"] and c["synopsis"] == OLD_SYN:
                c["synopsis"] = OLD_BULLETS
        self.assertEqual(next(c for c in want["convs"] if c["id"] == f["X"])["synopsis"][:2], OLD_BULLETS)
        want["open"].remove(f["oA"])
        want["open"] = [o for o in want["open"] if o in cands or o not in dropped_open]  # already answered: left out
        want["answered"].insert(
            0, {"conv": f["oA"]["conv"], "ask": f["oA"]["ask"], "answer": "Ben has one", "refs": refs}
        )
        self.assertEqual(without_times(t_s), without_times(want))
        self.assertEqual(without_times(t_t), without_times(u_t))
        self.assertEqual(t_s["fromI"], FROM)
        # no duplicates anywhere, and every document at most half the cap
        self.assertEqual(len({c["id"] for c in t_s["convs"]}), len(t_s["convs"]))
        for k in ("open", "answered", "deals", "mentions"):
            self.assertEqual(len({json.dumps(x, sort_keys=True) for x in t_s[k]}), len(t_s[k]), k)
        sz = T.db.layout_sizes()
        self.assertLessEqual(max(sz.values()), FakeDB.DOC // 2, sz)
        self.assertEqual(t_s, r(os.path.join(work, "base", "summary.json")), "WORK advanced like a build")
        # the verification: a fresh bootstrap reads it back, and a second run restores nothing
        work2, run2, bk2 = self.ready(T, "2")
        self.assertEqual(r(os.path.join(work2, "base", "summary.json")), t_s)
        out = self.restore(T, work2, run2, bk2, dry=True)
        self.assertIn("nothing to restore: 0 restored", out)
        self.assertIn(
            "  open: 0 to decide, %d already present"
            % (len(cands) - 1 + len([o for o in full["open"] if o["conv"] in f["kept"]])),
            out,
        )
        out = self.restore(T, work2, run2, bk2)
        self.assertIn("nothing to restore: 0 restored; nothing written", out)
        self.assertFalse(os.path.exists(os.path.join(run2, "out")))
        # and refreshes carry on: a restored conversation with old string bullets takes a new message
        R = next(c for c in f["dropped"] if c not in (f["X"], f["Y"]) and sc[c]["synopsis"] == OLD_SYN)
        new3 = synth.more(3040, 3, seed=5)
        run3 = T.run(new3)
        self.assertIn(
            "build ok",
            T.build(run3, {"join": {R: [m["i"] for m in new3]}, "bullets": {R: [["More on it", [3040]]]}}, work2),
        )
        T.write(run3)
        syn = next(c for c in T.db.merged()[1]["convs"] if c["id"] == R)["synopsis"]
        self.assertEqual(syn, OLD_BULLETS + [{"t": "More on it", "refs": [3040]}])

    def test_refusals_leave_everything_as_it_was(self):
        T, U, f = self.world()
        work, run, bk = self.ready(T, "1")
        before = self.snapshot(work)
        parts = os.path.join(bk, "backups")
        pa, pb = (os.path.join(parts, "summary-pre-prune-%s.json" % p) for p in "ab")
        a, b = r(pa), r(pb)
        for broken, pattern in (
            ({"b": None}, r"incomplete or mismatched: it has part\(s\) a of 2, and needs a, b"),
            ({"b": dict(b, of=3)}, "disagree on how many parts there are"),
            ({"b": dict(b, savedAt="2026-11-12T02:00:00.000Z")}, "disagree on savedAt: they come from different saves"),
            ({"b": dict(b, part="c")}, "summary-pre-prune-b say\\(s\\) another part than its name"),
            ({"b": dict(b, toI=1)}, "part b holds toI, which only part a may hold"),
        ):
            with self.subTest(pattern=pattern):
                for p, x in (("a", a), ("b", b)):
                    x = broken.get(p, x)
                    path = os.path.join(parts, "summary-pre-prune-%s.json" % p)
                    if x is None:
                        os.remove(path)
                    else:
                        w(path, x)
                with self.assertRaisesRegex(AssertionError, pattern):
                    self.restore(T, work, run, bk, dry=True)
                with self.assertRaisesRegex(AssertionError, pattern):
                    self.restore(T, work, run, bk)
                self.assertFalse(os.path.exists(os.path.join(run, "out")))
                self.assertEqual(self.snapshot(work), before)
        w(pa, a)
        w(pb, b)
        # DECISIONS must cover exactly the questions in restore-open.json
        self.restore(T, work, run, bk)
        asks = [str(q["ask"]) for q in r(os.path.join(run, "out", "restore-open.json"))["questions"]]
        for dec, pattern in (
            ({k: "open" for k in asks[1:]}, "no decision for #%s" % asks[0]),
            (dict({k: "open" for k in asks}, **{"7": "open"}), "names #7, which isn't an open question to restore"),
            (
                dict({k: "open" for k in asks}, **{asks[0]: {"answer": "x", "refs": [int(asks[0]) - 1]}}),
                "after the ask",
            ),
            (dict({k: "open" for k in asks}, **{asks[0]: {"answer": "a\nb", "refs": []}}), "one line"),
        ):
            with self.subTest(dec=pattern), self.assertRaisesRegex(AssertionError, pattern):
                self.restore(T, work, run, bk, dec)
        self.assertEqual(self.snapshot(work), before)
        # another session built after this WORK was bootstrapped: refused before anything is written
        T.db.put("summary/current", dict(T.db.docs["summary/current"], generatedAt="Thu Nov 12, 9:05 AM"))
        run2 = T.listing(os.path.join(self.d, "run-stale"))
        with self.assertRaisesRegex(AssertionError, "summary/current changed since WORK was bootstrapped"):
            self.restore(T, work, run2, bk, {k: "open" for k in asks})
        self.assertFalse(os.path.exists(os.path.join(run2, "out")))

    def test_a_stale_current_is_refused_by_the_pins_and_restore_undoes_it(self):
        T, U, f = self.world()
        work, run, bk = self.ready(T, "1")
        before = self.snapshot(work)
        self.restore(T, work, run, bk)
        asks = r(os.path.join(run, "out", "restore-open.json"))["template"]
        self.assertIn("restore ok", self.restore(T, work, run, bk, asks))
        self.assertNotEqual(self.snapshot(work), before)
        # the page or another session writes summary/current between the listing and the write
        T.db.put("summary/current", dict(T.db.docs["summary/current"], mentionsNote="changed"))
        docs = copy.deepcopy(T.db.docs)
        with self.assertRaisesRegex(Refused, "summary/current changed"):
            T.write(run)
        self.assertEqual(T.db.docs, docs, "a refused batch writes nothing")
        quiet(catchup.restore, work)
        self.assertEqual(self.snapshot(work), before, "restore WORK undoes it")
        self.assertFalse(os.path.exists(os.path.join(work, "prev")))

    def small_world(self, backup, current, fromI=None):
        msgs = [msg(i, "Ana" if i % 2 else "Ben", "m%d" % i, mi=i % 60) for i in range(100)]
        th = {
            "convs": [
                {"id": "a", "title": "A", "members": list(range(50))},
                {"id": "b", "title": "B", "members": list(range(50, 100))},
            ],
            "links": {},
            "to": 99,
            "note": "",
        }
        live = Live(self.d, msgs, th, dict(EMPTY_SM, toI=99, **current), "new")
        for p, x in zip("ab", backup_parts(dict(EMPTY_SM, toI=90, **backup))):
            live.db.put("backups/summary-pre-prune-" + p, x)
        return live

    def test_items_that_dont_fit_threading_are_skipped_and_listed(self):
        conv = lambda cid, syn: {"id": cid, "tag": "Trip", "synopsis": syn, "outcome": "Done", "key": []}
        live = self.small_world(
            {
                "convs": [
                    conv("b", [{"t": "B1", "refs": [60]}]),
                    conv("ghost", "Gone. Long gone."),
                    conv("a", [{"t": "A1", "refs": [3]}, {"t": "A2", "refs": [70]}]),
                ],
                "answered": [
                    {"conv": "ghost", "ask": 5, "answer": "x", "refs": []},
                    {"conv": "a", "ask": 5, "answer": "y", "refs": [6]},
                ],
                "open": [{"conv": "a", "ask": 5, "to": "anyone", "note": "also in answered"}],
                "deals": [{"kind": "sale", "tag": "", "conv": "a", "text": "d", "refs": [55]}],
                "mentions": [{"note": "n", "refs": [[150]]}],
                "fromI": 0,
            },
            {"convs": [conv("b", [{"t": "B1", "refs": [60]}])], "fromI": 50},
        )
        work, run, bk = self.ready(live, "1")
        out = self.restore(live, work, run, bk)
        for line in (
            "  convs: 1 restored, 0 merged, 1 already present, 1 skipped",
            "  bullets: 1 restored, 1 already present, 3 skipped",
            "  open: 0 to decide, 0 already present, 1 already answered, 0 skipped",
            "  answered: 1 restored, 0 already present, 1 skipped",
            "  deals: 0 restored, 0 already present, 1 skipped",
            "  mentions: 0 restored, 0 already present, 1 skipped",
            "  fromI: 50 -> none",
        ):
            self.assertIn(line, out)
        self.assertIn("5 skipped, listed in", out)  # a skipped conversation takes its bullets with it
        sk = r(os.path.join(run, "out", "restore-skipped.json"))
        self.assertEqual(
            sorted((x["kind"], x.get("conv")) for x in sk),
            [("answered", "ghost"), ("bullet", "a"), ("conv", "ghost"), ("deals", "a"), ("mentions", None)],
        )
        self.assertNotIn("Gone", json.dumps(sk), "ids and refs only")
        live.write(run)
        s = live.db.merged()[1]
        self.assertEqual([c["id"] for c in s["convs"]], ["b", "a"])
        self.assertEqual(s["convs"][1]["synopsis"], [{"t": "A1", "refs": [3]}])
        self.assertNotIn("fromI", s, "the summary now covers everything from #0")

    def test_coverage_refusals(self):
        live = self.small_world({"fromI": 10}, {"fromI": 95})
        work, run, bk = self.ready(live, "1")
        with self.assertRaisesRegex(AssertionError, "the backup ends at #90, but the stored summary starts at #95"):
            self.restore(live, work, run, bk, dry=True)
        live = self.small_world({}, {})
        b = live.db.docs["backups/summary-pre-prune-a"]
        live.db.put("backups/summary-pre-prune-a", dict(b, toI=120))
        work, run, bk = self.ready(live, "2")
        with self.assertRaisesRegex(AssertionError, r"ends at #120, past what the stored summary covers \(#99\)"):
            self.restore(live, work, run, bk, dry=True)
        live.db.put("backups/other-a", dict(b, of=1))
        work, run, bk = self.ready(live, "3")
        with self.assertRaisesRegex(
            AssertionError, r"holds several backups \(other, summary-pre-prune\): name one with --backup=NAME"
        ):
            self.restore(live, work, run, bk, dry=True)

    def test_a_build_adds_bullets_to_an_old_string_synopsis(self):
        """B47: a build that gave a conversation with an old string synopsis a bullet crashed (str has no append)."""
        msgs, th, sm = small(20)
        sm["convs"][0]["synopsis"] = OLD_SYN
        live = Live(self.d, msgs, th, sm)
        live.bootstrap()
        run = live.run([msg(20, "Ben", "x", mi=20)])
        self.assertIn("build ok", live.build(run, {"join": {"a": [20]}, "bullets": {"a": [["Ben came back", [20]]]}}))
        live.write(run)
        self.assertEqual(
            live.db.merged()[1]["convs"][0]["synopsis"], OLD_BULLETS + [{"t": "Ben came back", "refs": [20]}]
        )

    def test_old_string_synopses_split_as_the_page_splits_them(self):
        page = read_page()
        fn = re.search(r"^  function synItems\(syn\) \{.*?^  \}$", page, re.M | re.S).group(0)
        cases = [
            OLD_SYN,
            'Is it gone? #3 says yes. ok then. He said "Sold." Then left.',
            "One sentence only",
            "",
            "Prices: $40 (firm). Ships Monday! (Maybe.) “Quote” here.",
            ["a string bullet", {"t": "a bullet", "refs": [3]}],
        ]
        node = shutil.which("node")
        if not node:
            self.skipTest("node not installed")
        import subprocess

        js = fn + "\nconsole.log(JSON.stringify(%s.map(synItems)));" % json.dumps(cases)
        got = json.loads(subprocess.run([node, "-e", js], capture_output=True, text=True, check=True).stdout)
        self.assertEqual([catchup._syn_items(c) for c in cases], got)

    def test_cli(self):
        import subprocess

        p = subprocess.run(
            [
                sys.executable,
                os.path.join(ROOT, "plugin", "skills", "refresh", "scripts", "catchup.py"),
                "restore-summary",
                "w",
            ],
            capture_output=True,
            text=True,
        )
        self.assertEqual(p.returncode, 1)
        self.assertIn("catchup.py restore-summary WORK RUNDIR BACKUPDIR [DECISIONS] [--dry-run]", p.stderr)


TRADE = "Pack buy/sell/trade"


def react_lines(out):
    return [x for x in out.splitlines() if x.startswith(("REACT?", "CLOSE?"))]


class TestClaims(unittest.TestCase):
    """F19 (issue #41): in a buy/sell chat the build flags short claims (REACT?) with the posts they may react to, and
    the seller's own "Sold"/"SPF" (CLOSE?). Claude decides; deals record claims and a sold or pending status."""

    def setUp(self):
        self.t = tempfile.TemporaryDirectory()
        self.e = Env(self.t.name)

    def tearDown(self):
        self.t.cleanup()

    def test_claim_words(self):
        for text, n in (
            ("In", 1),
            ("in", 1),
            ("IN!!", 1),
            ("In!! 🙋‍♀️", 1),
            ("  I'm in ", 1),
            ("I’m in", 1),
            ("Im in", 1),
            ("I am in.", 1),
            ("in for 2", 2),
            ("In for two!", 2),
            ("I'm in for 3", 3),
            ("Dibs", 1),
            ("Mine!", 1),
            ("I'll take it", 1),
            ("Ill take it!", 1),
            ("Sold", 1),
            ("SOLD!", 1),
            ("PM'd", 1),
            ("PMd", 1),
            ("pm sent", 1),
            ("DM sent", 1),
            ("DMed", 1),
            ("DM'd", 1),
            ("Interested", 1),
            ("interested!!", 1),
        ):
            self.assertEqual(catchup.claim_word(text), n, text)
        for text in (
            "Insane",
            "in the car",
            "#7",
            "#7 please",
            "in for 2 spots",
            "In for 2 spots please",
            "Inn",
            "within",
            "interested in the blue one",
            "Mine is the same",
            "sold out everywhere",
            "in for 0",
            "",
            None,
        ):
            self.assertIsNone(catchup.claim_word(text), text)
        self.assertEqual(
            [catchup.close_word(x) for x in ("Sold", "SPF", "spf!", "Pending", "sale pending", "In", "Sold out")],
            ["sold", "pending", "pending", "pending", "pending", None, None],
        )

    def test_topic_gate(self):
        for topic in ("Pack buy/sell/trade", "BST for packs", "WTS / WTB", "Gear swap", "Paffles and sales", "Selling"):
            self.assertTrue(catchup.trade_topic(topic), topic)
        for topic in ("Hiking friends", "Trail chat", "", None, "Insiders"):
            self.assertFalse(catchup.trade_topic(topic), topic)

    def test_offer_heuristics(self):
        offer = lambda b, **kw: catchup.looks_like_offer(dict({"b": b}, **kw))
        for b in (
            "WTS blue pack",
            "FS: 30L pack",
            "Selling my old tent",
            "Let me know if you're interested in this one",
            "let me know if anyone's interested",
            "Raffle for the green bag, 10 spots",
            "Group buy is open",
            "$120 shipped",
            "120 shipped",
            "asking $80",
            "Price drop on the quilt",
        ):
            self.assertTrue(offer(b), b)
        self.assertTrue(offer("$95", p="1"), "a photo with a price")
        for b in ("Anyone selling a 30L pack?", "WTB a stove", "ISO a quilt, $100 budget", "nice bag", "lol", ""):
            self.assertFalse(offer(b), b)

    def history(self):
        """Built history across five days; the claims come on Nov 6 around 9:10."""
        return [
            msg(0, "Ana", "WTS blue pack $120 shipped", p="1", d="2026-11-01"),  # an offer, 5 days back: too old
            msg(1, "Dee", "", p="2", d="2026-11-03", h=9, mi=0),  # a photo 3 days and 10 minutes back: too old
            msg(2, "Dee", "my new bag", p="3", d="2026-11-03", h=10, mi=0),  # a photo post, inside 3 days
            msg(3, "Cy", "Group buy for the quilts is open", d="2026-11-04"),  # an offer
            msg(4, "Ana", "Let me know if you're interested in this one", d="2026-11-05"),  # an offer
            msg(5, "Cy", "Anyone selling a 30L?", d="2026-11-05"),  # a request
            msg(6, "Ana", "In", d="2026-11-05"),  # a claim, never a post
            msg(7, "Dee", "$80 shipped", p="4", h=9, mi=0),  # photo with a price
            msg(8, "Ben", "", p="5", h=9, mi=1),  # Ben's own photo
            msg(9, "Cy", "nice weather", h=9, mi=2),
        ]

    def seed_history(self, deals=()):
        hist = self.history()
        ids = [m["i"] for m in hist]
        th = {"convs": [{"id": "a", "title": "A", "members": ids}], "links": {}, "to": ids[-1], "note": ""}
        sm = dict(EMPTY_SM, convs=[{"id": "a", "tag": "", "synopsis": [], "outcome": "", "key": []}], toI=ids[-1])
        sm["deals"] = list(deals)
        self.e.seed(hist, th, sm)

    def test_window_ranking_and_who(self):
        self.seed_history()
        new = [
            msg(10, "Ben", "In!!", h=9, mi=10),
            msg(11, "Dee", "in for 2", h=9, mi=11),
            msg(12, "Cy", "Insane", mi=12),
        ]
        out = self.e.build(self.e.run(new, topic=TRADE), {"join": {"a": [10, 11, 12]}})
        self.assertEqual(
            react_lines(out),
            [
                'REACT? 10 (Ben: "In!!") -> 7, 2, 4',  # photos first, then offers, newest first; three at most
                'REACT? 11 (Dee: "in for 2") -> 8, 4, 3',  # not Dee's own posts (7, 2); claims are never posts
            ],
        )
        links = r(os.path.join(self.e.work, "base", "threading.json"))["links"]
        self.assertEqual(links["10"], [9, "i"], "the line informs; the build's guess stands")

    def test_other_chats_get_no_change(self):
        new = [msg(10, "Ben", "In!!", h=9, mi=10)]
        for topic in (None, "Hiking friends"):
            with self.subTest(topic=topic):
                self.e = Env(tempfile.mkdtemp(dir=self.t.name))
                self.seed_history()
                out = self.e.build(self.e.run([dict(m) for m in new], topic=topic), {"join": {"a": [10]}})
                self.assertEqual(react_lines(out), [])
                self.assertIn("GUESS 10 -> 9 i", out)

    def test_open_deals_none_in_window_and_the_sellers_close(self):
        deal = lambda refs, **kw: dict(
            {"kind": "sale", "tag": "For sale", "conv": "a", "text": "x", "refs": refs}, **kw
        )
        hist = [
            msg(0, "Ana", "details in the post above", h=8, mi=0),  # in an open deal
            msg(1, "Cy", "and this one", h=8, mi=1),  # only in a sold deal
            msg(2, "Cy", "hi", h=8, mi=2),
        ]
        th = {"convs": [{"id": "a", "title": "A", "members": [0, 1, 2]}], "links": {}, "to": 2, "note": ""}
        sm = dict(EMPTY_SM, convs=[{"id": "a", "tag": "", "synopsis": [], "outcome": "", "key": []}], toI=2)
        sm["deals"] = [deal([0]), deal([1], status="sold", statusAt=2)]
        self.e.seed(hist, th, sm)
        new = [
            msg(3, "Ben", "dibs", h=9, mi=0),
            msg(4, "Ana", "SPF", h=9, mi=1),  # the seller: closes it
            msg(5, "Cy", "Sold", h=9, mi=2),  # someone else: a claim
            msg(6, "Ana", "Sold!", h=9, mi=3),  # the seller's "Sold": both readings are offered
            msg(7, "Dee", "Interested", d="2026-11-12"),  # nothing within 3 days
        ]
        out = self.e.build(self.e.run(new, topic=TRADE), {"join": {"a": [3, 4, 5, 6, 7]}})
        self.assertEqual(
            react_lines(out),
            [
                'REACT? 3 (Ben: "dibs") -> 0',
                'CLOSE? 4 (Ana: "SPF") -> own 0',
                'REACT? 5 (Cy: "Sold") -> 0',
                'REACT? 6 (Ana: "Sold!") -> none within 3 days | own posts 0: the seller closing?',
                'REACT? 7 (Dee: "Interested") -> none within 3 days',
            ],
        )

    def test_messenger_reply_is_named(self):
        self.seed_history()
        out = self.e.build(self.e.run([msg(10, "Ben", "In", pi=2, h=9, mi=10)], topic=TRADE), {"join": {"a": [10]}})
        self.assertEqual(react_lines(out), ['REACT? 10 (Ben: "In") -> 7, 2, 4 (Messenger reply to 2)'])

    def claims_env(self):
        hist = [msg(0, "Ana", "WTS pack $90", p="1"), msg(1, "Ben", "hi")]
        th = {"convs": [{"id": "a", "title": "A", "members": [0, 1]}], "links": {}, "to": 1, "note": ""}
        sm = dict(EMPTY_SM, convs=[{"id": "a", "tag": "", "synopsis": [], "outcome": "", "key": []}], toI=1)
        sm["deals"] = [{"kind": "sale", "tag": "For sale", "conv": "a", "text": "Pack $90", "refs": [0]}]
        self.e.seed(hist, th, sm)
        return [msg(2, "Cy", "In"), msg(3, "Ben", "in for 2"), msg(4, "Ana", "Sold")]

    def test_claims_and_status_are_stored(self):
        new = self.claims_env()
        out = self.e.build(
            self.e.run(new, topic=TRADE),
            {
                "join": {"a": [2, 3, 4]},
                "links": {"2": [0, "i"], "3": [0, "i"], "4": [0, "c"]},
                "dealEdit": {
                    "a": {
                        "addClaims": [{"i": 3, "who": "Ben", "n": 2}, {"i": 2, "who": "Cy"}],
                        "status": "sold",
                        "statusAt": 4,
                    }
                },
            },
        )
        self.assertIn("build ok", out)
        d = r(os.path.join(self.e.work, "base", "summary.json"))["deals"][0]
        self.assertEqual(d["claims"], [{"i": 2, "who": "Cy", "n": 1}, {"i": 3, "who": "Ben", "n": 2}])
        self.assertEqual((d["status"], d["statusAt"]), ("sold", 4))
        # a later build: one more claim after it sold, then reopened
        run = self.e.run([msg(5, "Dee", "Mine")], topic=TRADE)
        self.e.build(
            run, {"join": {"a": [5]}, "dealEdit": {"a": {"addClaims": [{"i": 5, "who": "Dee"}], "status": None}}}
        )
        d = r(os.path.join(run, "out", "merged", "summary.json"))["deals"][0]
        self.assertEqual([c["i"] for c in d["claims"]], [2, 3, 5])
        self.assertNotIn("status", d)
        self.assertNotIn("statusAt", d)

    def test_a_new_deal_with_claims(self):
        new = self.claims_env()
        spec = {
            "join": {"a": [2, 3, 4]},
            "deals": [
                {
                    "kind": "sale",
                    "tag": "For sale",
                    "conv": "a",
                    "text": "Second pack",
                    "refs": [2],
                    "claims": [{"i": 4, "who": "Ana", "n": 1}, {"i": 3, "who": "Ben", "n": 2}],
                }
            ],
        }
        self.e.build(self.e.run(new, topic=TRADE), spec)
        d = r(os.path.join(self.e.work, "base", "summary.json"))["deals"][1]
        self.assertEqual([c["i"] for c in d["claims"]], [3, 4], "ordered by message")

    def test_claims_validation(self):
        new = self.claims_env()
        run = self.e.run(new, topic=TRADE)
        base = {"join": {"a": [2, 3, 4]}}
        for edit, why in (
            ({"addClaims": [{"i": 99, "who": "Cy"}]}, "claim i must be a stored message"),
            ({"addClaims": [{"i": "2", "who": "Cy"}]}, "claim i must be a stored message"),
            ({"addClaims": [{"i": 2, "who": "Ben"}]}, "claim who must be the name stored on message #2"),
            ({"addClaims": [{"i": 2, "who": "Cy", "n": 0}]}, "claim n must be a positive whole number"),
            ({"addClaims": [{"i": 2, "who": "Cy", "n": -1}]}, "claim n must be a positive whole number"),
            ({"addClaims": [{"i": 2, "who": "Cy", "n": 1.5}]}, "claim n must be a positive whole number"),
            ({"addClaims": [{"i": 2, "who": "Cy", "n": True}]}, "claim n must be a positive whole number"),
            ({"addClaims": [{"i": 2, "who": "Cy"}, {"i": 2, "who": "Cy", "n": 2}]}, "claims a deal only once"),
            ({"addClaims": [{"i": 2, "who": "Cy", "x": 1}]}, r"a claim is \{i, who, n\}"),
            ({"status": "gone", "statusAt": 4}, "deal status is sold or pending"),
            ({"status": "sold", "statusAt": 99}, "deal statusAt must be the stored message that closed it"),
            ({"claims": []}, "dealEdit takes text, addRefs, index, ref, addClaims, removeClaims, status, statusAt"),
        ):
            with self.subTest(edit=edit):
                p = os.path.join(self.t.name, "bad.json")
                w(p, dict(base, dealEdit={"a": edit}))
                with self.assertRaisesRegex(AssertionError, why):
                    quiet(catchup.build, self.e.work, run, p)
        # a claim added twice across builds is refused too
        self.e.build(run, dict(base, dealEdit={"a": {"addClaims": [{"i": 2, "who": "Cy"}]}}))
        run2 = self.e.run([msg(5, "Dee", "hi")], topic=TRADE)
        p = os.path.join(self.t.name, "bad.json")
        w(p, {"join": {"a": [5]}, "dealEdit": {"a": {"addClaims": [{"i": 2, "who": "Cy"}]}}})
        with self.assertRaisesRegex(AssertionError, "claims a deal only once"):
            quiet(catchup.build, self.e.work, run2, p)
        w(p, {"join": {"a": [5]}, "deals": [{"kind": "sale", "conv": "a", "text": "x", "refs": [5], "claims": {}}]})
        with self.assertRaisesRegex(AssertionError, "deal claims must be a list"):
            quiet(catchup.build, self.e.work, run2, p)


# F20: a chat where two claims were misfiled: Dee's "In" in a conversation of its own, Ben's in the hiking talk.
MOVE_MSGS = [
    msg(0, "Ana", "WTS blue pack $120", p="1"),
    msg(1, "Ben", "nice"),
    msg(2, "Cy", "what size?"),
    msg(3, "Ana", "30L", r="Cy", q="what size?", pi=2),
    msg(4, "Dee", "In"),
    msg(5, "Ana", "ok Dee", r="Dee", q="In", pi=4),
    msg(6, "Cy", "anyone hiking sat?"),
    msg(7, "Ben", "me"),
    msg(8, "Ben", "In"),
    msg(9, "Cy", "Ben? for the pack?", r="Ben", q="In", pi=8),
    msg(10, "Dee", "sat works"),
]
MOVE_SPEC = {
    "newconvs": [
        {"id": "sale", "title": "Blue pack", "tag": "For sale", "outcome": "Ana selling", "key": [0, 3]},
        {"id": "dee", "title": "Dee in", "tag": "Claim", "outcome": "Dee claimed the pack", "key": [4, 5]},
        {"id": "hike", "title": "Saturday hike", "tag": "Trip", "outcome": "", "key": [6, 8]},
    ],
    "join": {"sale": [0, 1, 2, 3], "dee": [4, 5], "hike": [6, 7, 8, 9, 10]},
    "links": {"1": [0, "i"], "2": [0, "i"], "4": None, "6": None, "7": [6, "i"], "8": [7, "i"], "10": [6, "i"]},
    "bullets": {
        "sale": [["Ana sells a blue pack for $120", [0]], ["It's 30L", [2, 3]]],
        "dee": [["Dee is in", [4]]],
        "hike": [["Cy asked about Saturday", [6, 7]], ["Ben said in", [8, 9]], ["Ben is going, then in", [7, 8]]],
    },
    "deals": [{"kind": "sale", "tag": "For sale", "conv": "sale", "text": "Blue pack $120", "refs": [0]}],
    "open": [{"conv": "dee", "ask": 4, "to": "anyone", "note": ""}],
    "answered": [
        {"conv": "hike", "ask": 6, "answer": "Ben and Dee", "refs": [7, 10]},
        {"conv": "hike", "ask": 8, "answer": "For the pack", "refs": [9]},
    ],
}


class TestSections(unittest.TestCase):
    """B64: one conversation per item, its sub-topics as sections:[[i, "title"], ...] on the threading conversation."""

    def setUp(self):
        self.t = tempfile.TemporaryDirectory()
        self.e = Env(self.t.name)
        self.e.seed()

    def tearDown(self):
        self.t.cleanup()

    def build(self, spec, new=None):
        run = self.e.run(new or [dict(m) for m in MOVE_MSGS])
        out = self.e.build(run, spec)
        return out, r(os.path.join(run, "out", "merged", "threading.json")), run

    def secs(self, t, cid):
        return next(c for c in t["convs"] if c["id"] == cid).get("sections")

    def test_stored_on_the_conversation_and_in_its_block(self):
        out, t, run = self.build(dict(MOVE_SPEC, sections={"hike": [[8, "  Ben  in "], [6, "Who is going"]]}))
        self.assertEqual(self.secs(t, "hike"), [[6, "Who is going"], [8, "Ben in"]])
        self.assertIsNone(self.secs(t, "sale"))
        self.assertIn('SECTION hike #8 "Ben in"', out)
        blocks = [
            r(os.path.join(dp, f))
            for dp, _, fs in os.walk(os.path.join(run, "out"))
            for f in fs
            if re.match(r"b\d+-", f) and "threading" in dp
        ]
        self.assertTrue(blocks)
        self.assertIn(
            [[6, "Who is going"], [8, "Ben in"]], [c.get("sections") for b in blocks for c in b.get("convs", [])]
        )
        # bootstrap gives it back (merge), and a later build keeps, retitles and removes entries
        self.assertEqual(
            self.secs(r(os.path.join(self.e.work, "base", "threading.json")), "hike"), self.secs(t, "hike")
        )
        _, t2, _ = self.build(
            {"join": {"hike": [11]}, "sections": {"hike": [[8, "Ben is in"], [6, None], [11, "Later"]]}},
            new=[msg(11, "Ana", "late")],
        )
        self.assertEqual(self.secs(t2, "hike"), [[8, "Ben is in"], [11, "Later"]])
        _, t3, _ = self.build(
            {"join": {"hike": [12]}, "sections": {"hike": [[8, None], [11, None]]}}, new=[msg(12, "Ana", "x")]
        )
        self.assertIsNone(self.secs(t3, "hike"))

    def reject(self, sections, pattern):
        before = self.e.state()
        run = self.e.run([dict(m) for m in MOVE_MSGS])
        with self.assertRaisesRegex(AssertionError, pattern):
            self.e.build(run, dict(MOVE_SPEC, sections=sections))
        self.assertEqual(self.e.state(), before)

    def test_rejects(self):
        self.reject({"hike": [[0, "Not here"]]}, "isn't a message of that conversation")
        self.reject({"hike": [[6, "x" * 61]]}, "1-60 characters")
        self.reject({"hike": [[6, "   "]]}, "1-60 characters")
        self.reject({"nope": [[6, "A"]]}, "sections: unknown conv")
        self.reject({"hike": [6, "A"]}, r'each entry is \[i, "title"\]')

    def test_a_move_takes_its_section_away(self):
        self.build(dict(MOVE_SPEC, sections={"hike": [[6, "Who is going"], [8, "Ben in"]]}))
        p = os.path.join(self.t.name, "move.json")
        w(p, {"move": {"8": "sale"}, "relink": {"8": [0, "i"]}})
        run = os.path.join(self.t.name, "mrun")
        self.e.listing(run)
        quiet(catchup.relink, self.e.work, run, p)
        t = r(os.path.join(run, "out", "merged", "threading.json"))
        self.assertEqual(self.secs(t, "hike"), [[6, "Who is going"]])
        self.assertIsNone(self.secs(t, "sale"))


class MoveEnv:
    """MOVE_MSGS built into WORK (Env), with a standalone move as writing-the-build.md has it."""

    def setUp(self):
        self.t = tempfile.TemporaryDirectory()
        self.e = Env(self.t.name)
        self.e.seed()
        self.e.build(self.e.run([dict(m) for m in MOVE_MSGS]), MOVE_SPEC)

    def tearDown(self):
        self.t.cleanup()

    def move(self, spec):
        """On its own, as writing-the-build.md has it: `list threading` and `list summary` into a fresh RUN."""
        p = os.path.join(self.t.name, "move.json")
        w(p, spec)
        run = os.path.join(self.t.name, "mrun")
        shutil.rmtree(run, ignore_errors=True)
        self.e.listing(run)
        out = quiet(catchup.relink, self.e.work, run, p)
        d = os.path.join(run, "out")
        return out, r(os.path.join(d, "merged", "threading.json")), r(os.path.join(d, "merged", "summary.json")), d

    def base(self):
        return [r(os.path.join(self.e.work, "base", f + ".json")) for f in ("threading", "summary")]


class TestMove(MoveEnv, unittest.TestCase):
    """F20: `move` puts a built message, and what's threaded under it, into another conversation; summary items follow,
    and a conversation left empty is dropped. In a build spec, or on its own through `catchup.py relink`."""

    def test_into_an_existing_conversation_dropping_the_empty_one(self):
        before = self.base()
        out, t, s, d = self.move({"move": {"4": "sale"}, "relink": {"4": [0, "i"]}})
        self.assertIn("RELINK 4 -> 0 i", out)
        self.assertNotIn("crosses conversations", out)
        self.assertIn("MOVE 4 (with its Messenger replies 5) dee -> sale", out)
        self.assertIn(
            'DROP dee (title "Dee in", tag "Claim", outcome "Dee claimed the pack"): no messages left; its summary went '
            "to sale",
            out,
        )
        self.assertIn("moved to sale from dee: 1 bullet, 2 key, 1 open, 1 outcome as a bullet", out)
        self.assertIn("relink ok: 1 change(s), 1 move(s), dropped dee", out)
        mem = {c["id"]: c["members"] for c in t["convs"]}
        self.assertEqual(mem, {"sale": [0, 1, 2, 3, 4, 5], "hike": [6, 7, 8, 9, 10]})
        sc = {c["id"]: c for c in s["convs"]}
        self.assertNotIn("dee", sc)
        self.assertEqual(
            [(b["t"], b["refs"]) for b in sc["sale"]["synopsis"]],
            [
                ("Ana sells a blue pack for $120", [0]),
                ("It's 30L", [2, 3]),
                ("Dee is in", [4]),
                ("Dee claimed the pack", [5]),  # the dropped conversation's outcome, kept as a bullet
            ],
        )
        self.assertEqual(sc["sale"]["key"], [0, 3, 4, 5])
        self.assertEqual(
            (sc["sale"]["tag"], sc["sale"]["outcome"]), ("For sale", "Ana selling"), "the target's own stay"
        )
        self.assertEqual([(o["conv"], o["ask"]) for o in s["open"]], [("sale", 4)])
        self.assertEqual(t["links"]["4"], [0, "i"])
        # WORK follows, through the manifest, and restore undoes it
        self.assertEqual(self.base(), [t, s])
        man = r(os.path.join(d, "manifest.json"))
        self.assertEqual(
            sorted(e["collection"] for e in man["batches"][-1] if e["doc_id"] == "current"), ["summary", "threading"]
        )
        quiet(catchup.restore, self.e.work)
        self.assertEqual(self.base(), before)

    def test_the_rest_stays_and_loses_only_the_moved_refs(self):
        out, t, s, _ = self.move({"move": {"8": "sale"}, "relink": {"8": [0, "i"]}})
        self.assertIn("MOVE 8 (with its Messenger replies 9) hike -> sale", out)
        self.assertNotIn("DROP", out)
        self.assertIn("moved to sale from hike: 1 answered, 1 bullet, 1 key", out)
        self.assertIn("refs 8 dropped from hike: 1 bullet", out)
        mem = {c["id"]: c["members"] for c in t["convs"]}
        self.assertEqual((mem["sale"], mem["hike"]), ([0, 1, 2, 3, 8, 9], [6, 7, 10]))
        sc = {c["id"]: c for c in s["convs"]}
        self.assertEqual(
            [(b["t"], b["refs"]) for b in sc["sale"]["synopsis"]],
            [("Ana sells a blue pack for $120", [0]), ("It's 30L", [2, 3]), ("Ben said in", [8, 9])],
        )
        self.assertEqual(
            [(b["t"], b["refs"]) for b in sc["hike"]["synopsis"]],
            [("Cy asked about Saturday", [6, 7]), ("Ben is going, then in", [7])],
        )
        self.assertEqual((sc["hike"]["key"], sc["sale"]["key"]), ([6], [0, 3, 8]))
        self.assertEqual(sorted((a["conv"], a["ask"]) for a in s["answered"]), [("hike", 6), ("sale", 8)])
        self.assertEqual([c["id"] for c in s["convs"]], ["hike", "sale", "dee"], "newest activity first")

    def test_deals_follow_their_messages(self):
        """A deal whose refs all moved goes along; one with refs left behind stays and loses only the moved refs; a
        ref an older session left outside the conversation is left as it was."""
        p = os.path.join(self.e.work, "base", "summary.json")
        sm = r(p)
        deal = lambda text, refs: {"kind": "sale", "tag": "For sale", "conv": "hike", "text": text, "refs": refs}
        sm["deals"] += [deal("moves", [8, 9]), deal("stays", [7, 8]), deal("legacy", [6, 3])]
        next(c for c in sm["convs"] if c["id"] == "sale").pop("key")  # a summary written without key
        w(p, sm)
        out, t, s, _ = self.move({"move": {"8": "sale"}, "relink": {"8": [0, "i"]}})
        self.assertIn("moved to sale from hike: 1 answered, 1 bullet, 1 deal, 1 key", out)
        self.assertIn("refs 8 dropped from hike: 1 bullet, 1 deal", out)
        got = {d["text"]: (d["conv"], d["refs"]) for d in s["deals"]}
        self.assertEqual(
            got,
            {
                "Blue pack $120": ("sale", [0]),
                "moves": ("sale", [8, 9]),
                "stays": ("hike", [7]),
                "legacy": ("hike", [6, 3]),
            },
        )
        self.assertEqual(next(c for c in s["convs"] if c["id"] == "sale")["key"], [8])

    def test_into_new(self):
        out, t, s, _ = self.move({"move": {"8": "new"}, "relink": {"8": None}})
        self.assertIn('NEW conversation mv8 "In"', out)
        self.assertIn("MOVE 8 (with its Messenger replies 9) hike -> mv8", out)
        mem = {c["id"]: c["members"] for c in t["convs"]}
        self.assertEqual((mem["mv8"], mem["hike"]), ([8, 9], [6, 7, 10]))
        self.assertNotIn("8", t["links"])
        sc = {c["id"]: c for c in s["convs"]}
        self.assertEqual([b["t"] for b in sc["mv8"]["synopsis"]], ["Ben said in"])

    def test_into_a_new_conversation_with_its_title_and_tag(self):
        spec = {
            "newconvs": [{"id": "benin1106", "title": "Ben's claim", "tag": "Claim", "outcome": "Ben is in"}],
            "move": {"8": "benin1106"},
            "relink": {"8": None},
        }
        out, t, s, _ = self.move(spec)
        self.assertIn("MOVE 8 (with its Messenger replies 9) hike -> benin1106", out)
        c = next(c for c in t["convs"] if c["id"] == "benin1106")
        self.assertEqual((c["title"], c["members"]), ("Ben's claim", [8, 9]))
        sc = next(c for c in s["convs"] if c["id"] == "benin1106")
        self.assertEqual((sc["tag"], sc["outcome"]), ("Claim", "Ben is in"))

    def test_in_a_build_spec_with_new_messages_and_a_claim(self):
        run = self.e.run([msg(11, "Ana", "sold to Dee"), msg(12, "Ben", "Mine")], topic=TRADE)
        spec = {
            "move": {"4": "sale"},
            "join": {"sale": [11, 12]},
            "links": {"11": [4, "i"], "12": [0, "i"]},
            "dealEdit": {
                "sale": {
                    "addClaims": [{"i": 12, "who": "Ben"}, {"i": 4, "who": "Dee"}],
                    "status": "sold",
                    "statusAt": 11,
                }
            },
            "bullets": {"sale": [["Dee is in, then it sold", [4, 11]]]},
        }
        out = self.e.build(run, spec)
        self.assertIn("MOVE 4 (with its Messenger replies 5) dee -> sale", out)
        self.assertNotIn("WARN", out)
        self.assertIn('REACT? 12 (Ben: "Mine") -> 0', out)  # the open deal's post; Dee's In is no post
        s = r(os.path.join(run, "out", "merged", "summary.json"))
        self.assertEqual([c["i"] for c in s["deals"][0]["claims"]], [4, 12])
        self.assertNotIn("dee", {c["id"] for c in s["convs"]})

    def test_refusals_leave_work_as_it_was(self):
        before = self.base()
        for spec, why in (
            ({"move": {"99": "sale"}}, r"move #99: only messages already built \(through #10\)"),
            ({"move": {"4": "nope"}}, 'move #4: no conversation "nope"'),
            ({"move": {"4": "dee"}}, "move #4: it's already in dee"),
            ({"move": {"8": "sale"}}, r"move #8: its link points to #7 in hike, not in sale. Add a relink for #8"),
            ({"move": {"8": "sale", "9": "dee"}, "relink": {"8": None}}, "move #9: it already moves with #8"),
            ({"newconvs": [{"id": "x", "title": "X"}], "relink": {"4": None}}, "newconvs only for a move"),
            ({"move": {}}, 'takes only a non-empty "relink"'),
        ):
            with self.subTest(spec=spec):
                with self.assertRaisesRegex(AssertionError, why):
                    self.move(spec)
                self.assertEqual(self.base(), before, "WORK untouched")
        # a message not built yet can't move: it joins
        run = self.e.run([msg(11, "Ana", "hi")])
        p = os.path.join(self.t.name, "spec.json")
        w(p, {"join": {"sale": [11]}, "move": {"11": "hike"}})
        with self.assertRaisesRegex(AssertionError, r"move #11: only messages already built \(through #10\); use join"):
            quiet(catchup.build, self.e.work, run, p)

    def test_across_block_documents_through_the_database(self):
        """Layout 2 at scale: a conversation emptied by moves is dropped and its summary goes along; the documents land
        through the manifest, a fresh bootstrap reads back exactly WORK, and restore undoes the move."""
        msgs, th, sm = synth.chat(3500, seed=17)
        live = Live(self.t.name + "/live", msgs, th, sm, "new")
        live.bootstrap()
        t0, s0 = live.db.merged()
        where = {i: c["id"] for c in t0["convs"] for i in c["members"]}
        S0 = {c["id"]: c for c in s0["convs"]}
        # a conversation with a few messages and bullets in an older block, moved into a busy recent one
        src = next(
            c
            for c in t0["convs"]
            if 1000 <= c["members"][0] < 2000 and len(c["members"]) >= 3 and S0[c["id"]]["synopsis"]
        )
        dst = max((c for c in t0["convs"] if c["id"] != src["id"]), key=lambda c: max(c["members"]))
        mem = set(src["members"])
        L0 = lambda i: t0["links"].get(str(i), [None, None])  # every message not a Messenger reply within it moves
        roots = [i for i in src["members"] if not (L0(i)[1] in catchup.REPLY_TYPES and L0(i)[0] in mem)]
        spec = {
            "move": {str(i): dst["id"] for i in roots},
            "relink": {str(i): None for i in roots if str(i) in t0["links"] and L0(i)[0] not in mem},
        }
        p = os.path.join(self.t.name, "move.json")
        w(p, spec)
        rrun = live.listing(os.path.join(self.t.name, "rrun"))
        out = quiet(catchup.relink, live.work, rrun, p)
        self.assertIn("DROP %s" % src["id"], out)
        self.assertIn("dropped %s" % src["id"], out)
        write_manifest(live.db, os.path.join(rrun, "out"), live.seen)
        t, s = live.db.merged()
        T = {c["id"]: c for c in t["convs"]}
        self.assertNotIn(src["id"], T)
        self.assertEqual(T[dst["id"]]["members"], sorted(dst["members"] + src["members"]))
        self.assertNotIn(src["id"], {c["id"] for c in s["convs"]})
        moved = next(c for c in s["convs"] if c["id"] == dst["id"])
        for b in S0[src["id"]]["synopsis"]:
            self.assertIn(b, moved["synopsis"])
        for name in ("open", "answered", "deals"):
            self.assertFalse([x for x in s[name] if x["conv"] == src["id"]], name)
            self.assertEqual(len(s[name]), len(s0[name]), "nothing dropped: " + name)
        bonus = int("1 outcome as a bullet" in out)  # the dropped conversation's outcome, when the target has its own
        self.assertEqual(
            sum(len(c["synopsis"]) for c in s["convs"]), sum(len(c["synopsis"]) for c in s0["convs"]) + bonus
        )
        self.assertEqual(sorted(where), sorted(i for c in t["convs"] for i in c["members"]), "every message kept")
        self.assertEqual(t, r(os.path.join(live.work, "base", "threading.json")))
        self.assertEqual(s, r(os.path.join(live.work, "base", "summary.json")))
        live.bootstrap(os.path.join(self.t.name, "work2"))
        for f in ("base/threading.json", "base/summary.json"):
            self.assertEqual(r(os.path.join(self.t.name, "work2", f)), r(os.path.join(live.work, f)), f)
        # undo: restore WORK, and the previous documents are still what the database's old blocks held
        quiet(catchup.restore, live.work)
        self.assertEqual(without_times(r(os.path.join(live.work, "base", "threading.json"))), without_times(t0))
        self.assertEqual(without_times(r(os.path.join(live.work, "base", "summary.json"))), without_times(s0))


def small_live(d):
    """MOVE_MSGS built into a fake database, so writes land (review of release A)."""
    live = Live(os.path.join(d, "live"), [], None, None, "new")
    live.bootstrap()
    run = live.run([dict(m) for m in MOVE_MSGS])
    live.build(run, MOVE_SPEC)
    live.write(run)
    return live


def live_relink(live, spec, tag="mv"):
    p = os.path.join(live.d, tag + ".json")
    w(p, spec)
    run = live.listing(os.path.join(live.d, tag + "run"))
    return quiet(catchup.relink, live.work, run, p), run


class TestMoveReview(MoveEnv, unittest.TestCase):
    """Two reviews of release A (v1.23.0) on `move` (F20); each test is a reviewer's repro."""

    def test_guessed_links_never_drag_messages_along(self):
        """Finding 1: a conversation built from guesses is one chain (each message `i` to the one before). Moving a
        misfiled "In" from its middle moves only it; its guessed children stay, re-pointed to its old parent."""
        e = Env(os.path.join(self.t.name, "chain"))
        e.seed()
        ms = [
            msg(0, "Ana", "WTS tent $80", p="1"),
            msg(1, "Ben", "what brand?"),
            msg(2, "Ana", "REI"),
            msg(3, "Cy", "anyone up for a hike sat?"),
            msg(4, "Dee", "In"),  # a claim on the tent, filed into the hike talk
            msg(5, "Ben", "where to?"),
            msg(6, "Cy", "Mt Tam"),
            msg(7, "Dee", "sounds good"),
        ]
        spec = {
            "newconvs": [{"id": "tent", "title": "Tent"}, {"id": "hike", "title": "Hike"}],
            "join": {"tent": [0, 1, 2], "hike": [3, 4, 5, 6, 7]},
            "bullets": {"hike": [["Cy proposes a Saturday hike", [3]], ["Mt Tam it is", [5, 6, 7]]]},
            "answered": [{"conv": "hike", "ask": 5, "answer": "Mt Tam", "refs": [6]}],
        }
        e.build(e.run(ms), spec)
        self.e = e
        out, t, s, _ = self.move({"move": {"4": "tent"}, "relink": {"4": [0, "i"]}})
        self.assertIn("MOVE 4 hike -> tent", out)
        self.assertIn("LEFT 5 (i -> 4), now -> 3: move it too if it goes with 4", out)
        self.assertEqual({c["id"]: c["members"] for c in t["convs"]}, {"tent": [0, 1, 2, 4], "hike": [3, 5, 6, 7]})
        self.assertEqual((t["links"]["5"], t["links"]["6"]), ([3, "i"], [5, "i"]))
        sc = {c["id"]: c for c in s["convs"]}
        self.assertEqual([b["t"] for b in sc["hike"]["synopsis"]], ["Cy proposes a Saturday hike", "Mt Tam it is"])
        self.assertEqual([(a["conv"], a["ask"]) for a in s["answered"]], [("hike", 5)])
        # a moved message with no parent in its old conversation: its guessed children are left unlinked
        quiet(catchup.restore, e.work)
        out, t, _, _ = self.move({"move": {"3": "new"}})
        self.assertIn("LEFT 4 (i -> 3), now unlinked: move it too if it goes with 3", out)
        self.assertNotIn("4", t["links"])
        self.assertEqual({c["id"]: c["members"] for c in t["convs"]}["mv3"], [3])

    def test_a_partly_applied_move_stops_bootstrap(self):
        """Finding 2: threading/current lands and summary/current doesn't. `to` and `toI` still agree, so only the
        shared `rev` shows it; before, the next build died with a raw KeyError."""
        live = small_live(self.t.name)
        out, run = live_relink(live, {"move": {"4": "sale"}, "relink": {"4": [0, "i"]}})
        man = r(os.path.join(run, "out", "manifest.json"))
        writes = [e["collection"] + "/" + e["doc_id"] for bt in man["batches"] for e in bt]
        live.write(run, stop_after=writes.index("threading/current") + 1)
        with self.assertRaisesRegex(AssertionError, "come from different writes .*send the rest of its last batch"):
            live.bootstrap(os.path.join(self.t.name, "w2"))
        # the rest of the batch sent again, pinned with fresh versions: bootstrap is happy again
        rest = [e for bt in man["batches"] for e in bt][writes.index("threading/current") + 1 :]
        live.db.batch(
            [dict(e, data=r(e["file_path"]), if_version=live.db.ver[e["collection"] + "/" + e["doc_id"]]) for e in rest]
        )
        self.assertIn("bootstrap ok", live.bootstrap(os.path.join(self.t.name, "w3")))
        cur = live.db.docs
        self.assertEqual(cur["threading/current"]["rev"], cur["summary/current"]["rev"])
        # a relink with no move writes only threading; its summaryRev keeps the pair matched
        out, run = live_relink(live, {"relink": {"10": [7, "i"]}}, "rl")
        self.assertNotIn(
            "summary/current",
            [
                e["collection"] + "/" + e["doc_id"]
                for bt in r(os.path.join(run, "out", "manifest.json"))["batches"]
                for e in bt
            ],
        )
        live.write(run)
        self.assertNotEqual(cur["threading/current"]["rev"], cur["summary/current"]["rev"])
        self.assertEqual(cur["threading/current"]["summaryRev"], cur["summary/current"]["rev"])
        self.assertIn("bootstrap ok", live.bootstrap(os.path.join(self.t.name, "w4")))

    def test_a_stale_work_is_refused_in_the_same_minute(self):
        """Finding 3: after a move's write lands, `restore WORK` puts WORK back but not the database. The freshness
        check compared minute-resolution times, so the next build went through and undid the move silently."""
        self.addCleanup(setattr, catchup, "_ts", catchup._ts)
        catchup._ts = lambda: "Fri Nov 6, 9:00 AM"  # every write in the same minute
        live = small_live(self.t.name)
        out, run = live_relink(live, {"move": {"4": "sale"}, "relink": {"4": [0, "i"]}})
        live.write(run)
        quiet(catchup.restore, live.work)
        run2 = live.run([msg(11, "Ana", "hi")])
        with self.assertRaisesRegex(AssertionError, "changed since WORK was bootstrapped"):
            live.build(run2, {"join": {"sale": [11]}})

    def test_dealEdit_index_after_a_move_is_refused(self):
        """Finding 4: a move brings an older deal into the conversation, so "index" 0 named the stove, not the pack.
        Refused; "ref" names a deal by one of its messages; the MOVE output and the refusal list the indexes."""
        p = os.path.join(self.e.work, "base", "summary.json")
        sm = r(p)
        sm["deals"].insert(
            0, {"kind": "sale", "tag": "For sale", "conv": "hike", "text": "Ben's stove $30", "refs": [8]}
        )
        w(p, sm)
        spec = {
            "move": {"8": "sale"},
            "relink": {"8": [0, "i"]},
            "join": {"sale": [11]},
            "links": {"11": [0, "i"]},
            "dealEdit": {"sale": {"status": "sold", "statusAt": 11, "index": 0}},
        }
        run = self.e.run([msg(11, "Ana", "sold!")])
        with self.assertRaisesRegex(
            AssertionError,
            r'or new deals changed its deals.*"ref".*0 "Ben\'s stove \$30" \(refs \[8\]\); 1 "Blue pack \$120"',
        ):
            self.e.build(run, spec)
        out = self.e.build(run, dict(spec, dealEdit={"sale": {"status": "sold", "statusAt": 11, "ref": 0}}))
        self.assertIn('deals in sale now: 0 "Ben\'s stove $30" (refs [8]); 1 "Blue pack $120" (refs [0])', out)
        got = {d["text"]: d.get("status") for d in r(os.path.join(run, "out", "merged", "summary.json"))["deals"]}
        self.assertEqual(got, {"Ben's stove $30": None, "Blue pack $120": "sold"})
        # with two deals and neither index nor ref, the refusal lists them
        run2 = self.e.run([msg(12, "Ana", "pending")])
        p2 = os.path.join(self.t.name, "s2.json")
        w(p2, {"join": {"sale": [12]}, "dealEdit": {"sale": {"text": "x"}}})
        with self.assertRaisesRegex(AssertionError, r'add "index" \(or "ref"\): 0 "Ben\'s stove'):
            quiet(catchup.build, self.e.work, run2, p2)

    def test_items_for_a_dropped_conversation_get_a_clear_refusal(self):
        """Finding 6: bullets, outcome, key or join for the conversation the same spec's move drops."""
        run = self.e.run([msg(11, "Dee", "ok")])
        base = {"move": {"4": "sale"}, "relink": {"4": [0, "i"]}, "join": {"sale": [11]}}
        p = os.path.join(self.t.name, "s.json")
        for extra in (
            {"bullets": {"dee": [["Dee confirmed", [4]]]}},
            {"outcome": {"dee": "x"}},
            {"key": {"dee": [4]}},
            {"join": {"dee": [11]}},
            {"answered": [{"conv": "dee", "ask": 4, "answer": "x", "refs": []}]},
        ):
            with self.subTest(extra=extra):
                w(p, dict(base, **extra))
                with self.assertRaisesRegex(
                    AssertionError, 'names dee, which this spec\'s move empties and drops .*use "sale"'
                ):
                    quiet(catchup.build, self.e.work, run, p)
        w(p, dict(base, bullets={"nope": [["x", [11]]]}))
        with self.assertRaisesRegex(AssertionError, "bullets: unknown conv"):
            quiet(catchup.build, self.e.work, run, p)

    def test_the_cross_conversation_warning_comes_after_the_move(self):
        """Finding 7: a relink to a message the same spec moves into the same conversation is no crossing."""
        out, _, _, _ = self.move({"move": {"4": "hike"}, "relink": {"4": None, "10": [5, "i"]}})
        self.assertNotIn("WARN", out)
        quiet(catchup.restore, self.e.work)
        out, _, _, _ = self.move({"move": {"4": "hike"}, "relink": {"4": None, "7": [0, "i"]}})
        self.assertIn("WARN link 7 -> 0 crosses conversations (hike -> sale)", out)

    def test_standalone_newconvs_new_ids_and_wording(self):
        """Finding 8: a standalone newconvs entry must be a move's target; "new" avoids ids the summary uses; the
        printout says what to write without "block lists"."""
        before = self.base()
        with self.assertRaisesRegex(AssertionError, "newconvs spare: no move in this spec puts a message in it"):
            self.move({"newconvs": [{"id": "spare", "title": "S"}], "move": {"8": "new"}, "relink": {"8": None}})
        self.assertEqual(self.base(), before)
        p = os.path.join(self.e.work, "base", "summary.json")
        sm = r(p)
        sm["convs"].append({"id": "mv8", "tag": "", "synopsis": [], "outcome": "", "key": []})
        w(p, sm)
        out, t, s, _ = self.move({"move": {"8": "new"}, "relink": {"8": None}})
        self.assertIn('NEW conversation mv8x "In"', out)
        self.assertIn(". Write it as in step 7: ", out)
        self.assertNotIn("block lists", out)

    def test_fuzz_moves_keep_the_database_whole(self):
        """The reviewers' fuzz: random moves on a 3,500-message chat (into existing, newconvs and "new" conversations,
        with and without relinks), on their own and inside a build, written through the fake database. Nothing is
        lost, only relinked or LEFT links change, the database equals WORK and reads back the same, and a later build
        restores and rebuilds cleanly."""
        import random

        stats = collections.Counter()
        for seed in range(4):
            for mode in ("relink", "build"):
                with self.subTest(seed=seed, mode=mode):
                    stats[self.fuzz_one(seed, mode, random.Random(seed))] += 1
        self.assertGreaterEqual(stats["ok"], 4, stats)

    def fuzz_one(self, seed, mode, rnd):
        msgs, th, sm = synth.chat(3500, seed=seed)
        live = Live(tempfile.mkdtemp(dir=self.t.name), msgs, th, sm, "new")
        live.bootstrap()
        t0, s0 = live.db.merged()
        where = {i: c["id"] for c in t0["convs"] for i in c["members"]}
        convs = [c for c in t0["convs"] if c["members"]]
        roots = sorted(rnd.sample(range(len(msgs)), rnd.choice([1, 1, 2, 3, 4])))
        mv, rl, newc = {}, {}, []
        for i in roots:
            x = rnd.random()
            if x < 0.15:
                dest = "new"
            elif x < 0.3:
                dest = "nc%d" % i
                newc.append({"id": dest, "title": "N%d" % i, "tag": "T", "outcome": "o%d" % i})
            else:
                dest = rnd.choice([c["id"] for c in convs if c["id"] != where[i]])
            mv[str(i)] = dest
            cand = [y for y in next((c["members"] for c in convs if c["id"] == dest), []) if y < i]
            if cand and rnd.random() < 0.5:
                rl[str(i)] = [rnd.choice(cand), "i"]
            elif str(i) in t0["links"]:
                rl[str(i)] = None
        spec = dict({"move": mv}, **({"relink": rl} if rl else {}), **({"newconvs": newc} if newc else {}))
        if mode == "relink":
            p = os.path.join(live.d, "mv.json")
            w(p, spec)
            run = live.listing(os.path.join(live.d, "rrun"))
            try:
                out = quiet(catchup.relink, live.work, run, p)
            except AssertionError as x:
                self.assertRegex(str(x), r"^move #\d+: |^\('?a message claims")  # a clear refusal, never a crash
                return "refused"
        else:
            new = synth.more(len(msgs), 4, seed=seed)
            run = live.run(new)
            dest = rnd.choice([v for v in mv.values() if v != "new"] or [convs[0]["id"]])
            spec["join"] = {dest: [m["i"] for m in new]}
            try:
                out = live.build(run, spec)
            except AssertionError as x:
                self.assertRegex(str(x), r"^move #\d+: |names \S+, which this spec's move empties")
                return "refused"
        t1, s1 = r(live.work + "/base/threading.json"), r(live.work + "/base/summary.json")
        left = {int(x) for x in re.findall(r"^LEFT (\d+)", out, re.M)}
        for k in set(t0["links"]) | set(t1["links"]):
            if k not in rl and int(k) < len(msgs) and int(k) not in left:
                self.assertEqual(t0["links"].get(k), t1["links"].get(k), ("only relinked or LEFT links change", k))
        bonus = len(re.findall(r"outcome as a bullet", out))
        count = lambda s: sum(len(catchup._syn_items(c["synopsis"])) for c in s["convs"])
        self.assertEqual(count(s1), count(s0) + bonus + (0 if mode == "relink" else 0))
        for f in ("open", "answered", "deals", "mentions"):
            self.assertEqual(len(s1[f]), len(s0[f]), f)
        write_manifest(live.db, os.path.join(run, "out"), live.seen)
        t, s = live.db.merged()
        self.assertEqual((t, s), (t1, s1), "the database equals WORK")
        w2 = tempfile.mkdtemp(dir=self.t.name)
        live.bootstrap(w2)
        self.assertEqual(r(w2 + "/base/threading.json"), t1)
        self.assertEqual(r(w2 + "/base/summary.json"), s1)
        ids = {c["id"] for c in t["convs"]}
        self.assertTrue(all(c["id"] in ids for c in s["convs"]), "every summary conversation has its messages")
        seen = collections.Counter(i for c in t["convs"] for i in c["members"])
        self.assertEqual(sorted(seen), list(range(len(seen))), "every message in exactly one conversation")
        self.assertTrue(all(v == 1 for v in seen.values()))
        new = synth.more(len(live.msgs), 3, seed=seed + 1000)
        run2 = live.run(new)
        tgt = max((c for c in t["convs"] if c["members"]), key=lambda c: max(c["members"]))["id"]
        live.build(run2, {"join": {tgt: [m["i"] for m in new]}})
        quiet(catchup.restore, live.work)
        self.assertEqual((r(live.work + "/base/threading.json"), r(live.work + "/base/summary.json")), (t1, s1))
        live.build(run2, {"join": {tgt: [m["i"] for m in new]}})
        write_manifest(live.db, os.path.join(run2, "out"), live.seen)
        self.assertEqual(live.db.merged(), (r(live.work + "/base/threading.json"), r(live.work + "/base/summary.json")))
        return "ok"


def strip_rev(live):
    """A page last written by v1.22: no rev on either current document."""
    for p in ("threading/current", "summary/current"):
        d = dict(live.db.docs[p])
        d.pop("rev", None)
        d.pop("summaryRev", None)
        live.db.put(p, d)


def land_only(live, run, skip):
    """Send a manifest one write at a time, leaving out the `current` documents in `skip` (a write that half landed)."""
    man = r(os.path.join(run, "out", "manifest.json"))
    for bt in man["batches"]:
        for e in bt:
            if e["doc_id"] == "current" and e["collection"] in skip:
                continue
            x = {"op": e["op"], "collection": e["collection"], "doc_id": e["doc_id"], "data": r(e["file_path"])}
            if e.get("pin"):
                x["if_version"] = live.seen[e["collection"] + "/" + e["doc_id"]]
            live.db.batch([x])
    return man


def summary_counts(s):
    return (
        sum(len(catchup._syn_items(c["synopsis"])) for c in s["convs"]),
        sum(len(c.get("key") or []) for c in s["convs"]),
        len(s["open"]),
        len(s["answered"]),
        len(s["deals"]),
        len(s["mentions"]),
    )


class TestPartlyLanded(unittest.TestCase):
    """Re-review of release A: a write that half landed must never leave a page stuck, on pages with or without `rev`."""

    def setUp(self):
        self.t = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.t.cleanup()

    def half_move(self, skip, legacy=False):
        live = small_live(self.t.name)
        if legacy:
            strip_rev(live)
            live.bootstrap()
        before = live.db.merged()
        out, run = live_relink(live, {"move": {"4": "sale"}, "relink": {"4": [0, "i"]}})
        land_only(live, run, skip)
        return live, before

    def test_a_half_landed_move_is_refused_then_rollback_refiles_and_relink_writes_it(self):
        """With rev, and on a v1.22 page (no rev; only one current gets one): threading or summary lands alone. Bootstrap
        refuses, naming --rollback; --rollback files the summary under threading's conversations (nothing dropped);
        `relink` with {} writes it; the page bootstraps clean and builds again."""
        for legacy in (False, True):
            for skip in ({"summary"}, {"threading"}):
                with self.subTest(legacy=legacy, skip=skip):
                    live, (t0, s0) = self.half_move(skip, legacy)
                    w2 = os.path.join(live.d, "w2")
                    with self.assertRaisesRegex(
                        AssertionError, "don't fit together .*restore-summary.*--rollback`: it files the summary"
                    ):
                        live.bootstrap(w2)
                    dbd = os.path.join(live.d, "dbr")
                    live.db.fetch(dbd)
                    out = quiet(catchup.bootstrap, w2, dbd, True)
                    self.assertIn("didn't fit together: filed", out)
                    self.assertIn("catchup.py relink WORK RUN with the spec {}", out)
                    t, s = (r(os.path.join(w2, "base", f + ".json")) for f in ("threading", "summary"))
                    self.assertEqual(catchup._problems(t, s), [])
                    sc = {c["id"]: [b["t"] for b in c["synopsis"]] for c in s["convs"]}
                    home = "sale" if skip == {"summary"} else "dee"  # where threading has #4 now
                    self.assertIn("Dee is in", sc[home])
                    self.assertEqual("dee" in sc, home == "dee", "a summary conversation threading lacks is dropped")
                    self.assertEqual([o["conv"] for o in s["open"]], [home])
                    self.assertEqual(
                        summary_counts(s)[2:], summary_counts(s0)[2:], "open, answered, deals, mentions kept"
                    )
                    self.assertGreaterEqual(summary_counts(s)[0], summary_counts(s0)[0], "no bullet dropped")
                    p = os.path.join(live.d, "empty.json")
                    w(p, {})
                    rrun = live.listing(os.path.join(live.d, "rrun"))
                    self.assertIn("relink ok: 0 change(s)", quiet(catchup.relink, w2, rrun, p))
                    man = r(os.path.join(rrun, "out", "manifest.json"))
                    pins = sorted(e["collection"] for bt in man["batches"] for e in bt if e.get("pin"))
                    self.assertEqual(pins, ["summary", "threading"])
                    write_manifest(live.db, os.path.join(rrun, "out"), live.seen)
                    self.assertNotIn("different writes", live.bootstrap(os.path.join(live.d, "w3")))
                    run = live.run([msg(11, "Ana", "bump")])
                    self.assertIn("build ok", live.build(run, {"join": {"sale": [11]}}, os.path.join(live.d, "w3")))

    def test_a_half_landed_restore_summary_that_fits_is_accepted(self):
        """restore-summary's threading/current differs only in rev: whichever half lands alone, the pair fits, so
        bootstrap carries on and says so (before, every later run refused), and the next build restamps both."""
        for which in ("threading", "summary"):
            with self.subTest(lands=which):
                tc = TestRestoreSummary("test_restore_puts_back_everything_the_trim_dropped")
                tc.setUp()
                self.addCleanup(tc.tearDown)
                T, U, f = tc.world()
                work, run, bk = tc.ready(T, "x")
                tc.restore(T, work, run, bk)
                dec = dict(r(os.path.join(run, "out", "restore-open.json"))["template"])
                self.assertIn("restore ok", tc.restore(T, work, run, bk, dec))
                land_only(T, run, {"threading", "summary"} - {which})
                out = T.bootstrap(os.path.join(tc.d, "w2"))
                self.assertIn("come from different writes but fit together", out)
                new = synth.more(3040, 3, seed=8)
                run2 = T.run(new)
                tgt = T.db.merged()[0]["convs"][-1]["id"]
                T.build(run2, {"join": {tgt: [m["i"] for m in new]}}, os.path.join(tc.d, "w2"))
                T.write(run2)
                cur = T.db.docs
                self.assertEqual(cur["threading/current"]["rev"], cur["summary/current"]["rev"])

    def test_relink_with_an_empty_spec_only_after_a_rollback(self):
        live = small_live(self.t.name)
        p = os.path.join(live.d, "empty.json")
        w(p, {})
        rrun = live.listing(os.path.join(live.d, "rrun"))
        with self.assertRaisesRegex(AssertionError, r"\{\} only to write what bootstrap --rollback refiled"):
            quiet(catchup.relink, live.work, rrun, p)


class TestDealIndexAfterMoves(unittest.TestCase):
    """Re-review of release A: a deal's index also shifts in the conversation a move takes a deal out of, and in a build
    after a standalone move."""

    def setUp(self):
        self.t = tempfile.TemporaryDirectory()
        d = self.t.name
        self.live = live = Live(os.path.join(d, "live"), [], None, None, "new")
        live.bootstrap()
        run = live.run(
            [
                msg(0, "Ana", "WTS red tent $50", p="1"),
                msg(1, "Ana", "WTS stove $20", p="2"),
                msg(2, "Ana", "WTS lamp $10", p="3"),
                msg(3, "Ben", "In"),
            ]
        )
        deal = lambda text, i: {"kind": "sale", "tag": "For sale", "conv": "gear", "text": text, "refs": [i]}
        live.build(
            run,
            {
                "newconvs": [{"id": "gear", "title": "Gear"}, {"id": "ben", "title": "Ben"}],
                "join": {"gear": [0, 1, 2], "ben": [3]},
                "links": {"1": None, "2": None, "3": None},
                "deals": [deal("red tent", 0), deal("stove", 1), deal("lamp", 2)],
            },
        )
        live.write(run)
        live.bootstrap()

    def tearDown(self):
        self.t.cleanup()

    def test_a_deal_moved_out_shifts_the_source_indexes(self):
        run = self.live.run([msg(4, "Cy", "In for the lamp")])
        spec = {
            "move": {"0": "ben"},
            "join": {"gear": [4]},
            "dealEdit": {"gear": {"index": 1, "status": "sold", "statusAt": 4}},
        }
        with self.assertRaisesRegex(
            AssertionError, r'dealEdit gear: .*Its deals now: 0 "stove" \(refs \[1\]\); 1 "lamp"'
        ):
            self.live.build(run, spec)
        out = self.live.build(run, dict(spec, dealEdit={"gear": {"ref": 1, "status": "sold", "statusAt": 4}}))
        self.assertIn('deals in gear now: 0 "stove" (refs [1]); 1 "lamp" (refs [2])', out)
        self.assertIn('deals in ben now: 0 "red tent" (refs [0])', out)
        got = [(d["conv"], d["text"], d.get("status")) for d in r(self.live.work + "/base/summary.json")["deals"]]
        self.assertEqual(got, [("ben", "red tent", None), ("gear", "stove", "sold"), ("gear", "lamp", None)])

    def test_index_after_a_standalone_move_and_ref_with_index(self):
        out, rrun = live_relink(self.live, {"move": {"0": "ben"}})
        write_manifest(self.live.db, os.path.join(rrun, "out"), self.live.seen)
        run = self.live.run([msg(4, "Cy", "In for the lamp")])
        p = os.path.join(self.t.name, "s.json")
        w(p, {"join": {"gear": [4]}, "dealEdit": {"gear": {"index": 1, "status": "sold", "statusAt": 4}}})
        with self.assertRaisesRegex(AssertionError, r"since WORK was bootstrapped"):
            quiet(catchup.build, self.live.work, run, p)
        w(p, {"join": {"gear": [4]}, "dealEdit": {"gear": {"index": 1, "ref": 2, "status": "sold", "statusAt": 4}}})
        with self.assertRaisesRegex(AssertionError, r'"ref" or "index", not both'):
            quiet(catchup.build, self.live.work, run, p)
        w(p, {"join": {"gear": [4]}, "dealEdit": {"gear": {"ref": 2, "status": "sold", "statusAt": 4}}})
        quiet(catchup.build, self.live.work, run, p)
        self.live.write(run)
        # the next build no longer remembers the move
        run2 = self.live.run([msg(5, "Dee", "hi")])
        w(p, {"join": {"gear": [5]}, "dealEdit": {"gear": {"index": 0, "text": "Stove, $15"}}})
        quiet(catchup.build, self.live.work, run2, p)


class TestRelinkClaims(MoveEnv, unittest.TestCase):
    """F21: `relink` takes `bullets` and `dealEdit` with a move, so a claim moved to its offer gets its bullet and its
    `claims` entry in the same write, checked as a build checks them."""

    CLAIM = {
        "move": {"8": "sale"},
        "relink": {"8": [0, "i"]},
        "bullets": {"sale": [["Ben is in for the pack", [8, 9]]]},
        "dealEdit": {"sale": {"addClaims": [{"i": 8, "who": "Ben"}]}},
    }

    def test_a_move_with_its_bullet_and_claim_lands_in_one_write(self):
        live = small_live(self.t.name)
        out, rrun = live_relink(live, self.CLAIM)
        self.assertIn("MOVE 8 (with its Messenger replies 9) hike -> sale", out)
        self.assertIn("relink ok: 1 change(s), 1 move(s), 1 bullet(s), 1 dealEdit(s)", out)
        man = r(os.path.join(rrun, "out", "manifest.json"))
        currents = [e["collection"] for bt in man["batches"] for e in bt if e["doc_id"] == "current"]
        self.assertEqual(sorted(currents), ["summary", "threading"], "one write: both current documents, once")
        write_manifest(live.db, os.path.join(rrun, "out"), live.seen)
        t, s = live.db.merged()
        self.assertEqual(t["rev"], s["rev"], "both current documents carry this write's rev")
        self.assertNotIn("summaryRev", t)
        self.assertEqual({c["id"]: c["members"] for c in t["convs"]}["sale"], [0, 1, 2, 3, 8, 9])
        sale = next(c for c in s["convs"] if c["id"] == "sale")
        self.assertEqual(sale["synopsis"][-1], {"t": "Ben is in for the pack", "refs": [8, 9]})
        self.assertEqual(s["deals"][0]["claims"], [{"i": 8, "who": "Ben", "n": 1}])
        # WORK follows, a fresh bootstrap reads back the same, and the next build's dealEdit "index" there is refused
        self.assertEqual(
            (t, s), tuple(r(os.path.join(live.work, "base", f + ".json")) for f in ("threading", "summary"))
        )
        self.assertEqual(r(os.path.join(live.work, "state.json"))["moved"], ["hike", "sale"])
        live.bootstrap(os.path.join(self.t.name, "work2"))
        self.assertEqual(r(os.path.join(self.t.name, "work2", "base", "summary.json")), s)

    def test_bad_refs_and_claims_are_refused_with_nothing_written(self):
        before = self.base()
        run = os.path.join(self.t.name, "mrun")
        for extra, why in (
            ({"bullets": {"sale": [["Ben is in", [10]]]}}, "bullet ref not in conv"),  # #10 stays in hike
            ({"bullets": {"sale": [["Ben is in", []]]}}, "a new bullet needs refs"),
            (
                {"bullets": {"sale": [["one two three four five six seven eight nine ten 11 12 13 14 15 16", [8]]]}},
                "over 15 words",
            ),
            ({"bullets": {"sale": ["Ben is in"]}}, r"a bullet is \[text, \[refs\]\]"),
            ({"bullets": {"nope": [["x", [8]]]}}, "bullets: unknown conv"),
            ({"dealEdit": {"sale": {"addClaims": [{"i": 99, "who": "Ben"}]}}}, "claim i must be a stored message"),
            ({"dealEdit": {"sale": {"addClaims": [{"i": 8, "who": "Cy"}]}}}, "claim who must be the name stored"),
            ({"dealEdit": {"sale": {"removeClaims": [8]}}}, "isn't among the deal's claims"),
            ({"dealEdit": {"sale": {"status": "sold"}}}, "status needs statusAt"),
            ({"dealEdit": {"sale": {"statusAt": 9}}}, "statusAt needs status"),
            ({"dealEdit": {"sale": {"ref": 8}}}, r'"ref" 8 is in 0 of its deals'),
            ({"dealEdit": {"sale": {"addRefs": [10]}}}, "addRefs must be in the conversation"),
            ({"dealEdit": {"hike": {"text": "x"}}}, "no deal in conversation"),
            ({"dealEdit": {"sale": {"price": 5}}}, "dealEdit takes"),
        ):
            with self.subTest(extra=extra):
                with self.assertRaisesRegex(AssertionError, why):
                    self.move(dict(self.CLAIM, **extra))
                self.assertEqual(self.base(), before, "WORK untouched")
                self.assertFalse(os.path.exists(os.path.join(run, "out", "manifest.json")), "nothing to write")
        # a conversation the same move empties and drops
        spec = {"move": {"4": "sale"}, "relink": {"4": [0, "i"]}, "bullets": {"dee": [["Dee is in", [4]]]}}
        with self.assertRaisesRegex(AssertionError, 'bullets names dee, which this spec\'s move empties .*use "sale"'):
            self.move(spec)
        self.assertEqual(self.base(), before)

    def test_refs_are_checked_after_the_move(self):
        """#9 is a Messenger reply to #8, so it moves along: citing it in sale is right; citing #8 in hike isn't."""
        out, _, s, _ = self.move(dict(self.CLAIM, bullets={"sale": [["Cy asked Ben", [9]]]}))
        self.assertIn("relink ok", out)
        quiet(catchup.restore, self.e.work)
        with self.assertRaisesRegex(AssertionError, "bullet ref not in conv"):
            self.move(dict(self.CLAIM, bullets={"hike": [["Ben is in", [8]]]}))

    def test_dealEdit_index_where_the_move_changed_the_deals_is_refused(self):
        p = os.path.join(self.e.work, "base", "summary.json")
        sm = r(p)
        sm["deals"].insert(
            0, {"kind": "sale", "tag": "For sale", "conv": "hike", "text": "Ben's stove $30", "refs": [8]}
        )
        w(p, sm)
        before = self.base()
        spec = dict(self.CLAIM, dealEdit={"sale": {"index": 1, "addClaims": [{"i": 8, "who": "Ben"}]}})
        with self.assertRaisesRegex(AssertionError, r'dealEdit sale: a move .*"ref".*0 "Ben\'s stove \$30"'):
            self.move(spec)
        self.assertEqual(self.base(), before)
        out, _, s, _ = self.move(dict(spec, dealEdit={"sale": {"ref": 0, "addClaims": [{"i": 8, "who": "Ben"}]}}))
        self.assertIn('deals in sale now: 0 "Ben\'s stove $30" (refs [8]); 1 "Blue pack $120" (refs [0])', out)
        self.assertEqual(
            [(d["text"], d.get("claims")) for d in s["deals"]],
            [
                ("Ben's stove $30", None),
                ("Blue pack $120", [{"i": 8, "who": "Ben", "n": 1}]),
            ],
        )

    def test_bullets_or_dealEdit_without_a_move(self):
        """Allowed: the user marks a deal sold, or asks for a bullet, with nothing new to build. Both documents are
        written with one rev, and "index" is fine where no move changed the deals."""
        out, t, s, d = self.move({"dealEdit": {"sale": {"index": 0, "status": "sold", "statusAt": 3}}})
        self.assertIn("relink ok: 0 change(s), 1 dealEdit(s)", out)
        self.assertEqual((s["deals"][0]["status"], s["deals"][0]["statusAt"]), ("sold", 3))
        self.assertEqual(t["rev"], s["rev"])
        self.assertNotIn("summaryRev", t)
        self.assertNotIn("moved", r(os.path.join(self.e.work, "state.json")))
        quiet(catchup.restore, self.e.work)
        out, t, s, _ = self.move({"bullets": {"hike": [["Dee can do Saturday", [10]]]}, "relink": {"10": [7, "i"]}})
        self.assertIn("relink ok: 1 change(s), 1 bullet(s)", out)
        self.assertEqual(next(c for c in s["convs"] if c["id"] == "hike")["synopsis"][-1]["t"], "Dee can do Saturday")
        for spec in ({"bullets": {}}, {"newconvs": [{"id": "x", "title": "X"}], "bullets": {"hike": [["x", [10]]]}}):
            with self.subTest(spec=spec):
                with self.assertRaisesRegex(AssertionError, "relink SPEC takes only"):
                    self.move(spec)


class TestManifestDocs(unittest.TestCase):
    """Every reference that tells Claude how to write a manifest names, for its versions and pins, exactly the current
    documents that command's manifest pins (the restore procedure once said threading wasn't touched)."""

    def setUp(self):
        self.t = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.t.cleanup()

    @staticmethod
    def pins(run):
        man = r(os.path.join(run, "out", "manifest.json"))
        return sorted(e["collection"] for bt in man["batches"] for e in bt if e.get("pin"))

    def test_references_name_what_each_manifest_pins(self):
        def ref(*p):
            with open(os.path.join(ROOT, "plugin", "skills", "refresh", *p), encoding="utf-8") as f:
                return f.read()

        live = small_live(self.t.name)
        _, run = live_relink(live, {"relink": {"10": [7, "i"]}}, "rl")
        relink_only = self.pins(run)
        quiet(catchup.restore, live.work)
        _, run = live_relink(live, {"move": {"4": "sale"}, "relink": {"4": [0, "i"]}}, "mv")
        move = self.pins(run)
        quiet(catchup.restore, live.work)
        # restore-summary: a backup holding one mention the stored summary lacks
        s = copy.deepcopy(r(os.path.join(live.work, "base", "summary.json")))
        s["mentions"].append({"note": "Named you", "refs": [[1]]})
        for p, x in zip(("a", "b"), backup_parts(s)):
            live.db.put("backups/summary-pre-prune-" + p, x)
        bk = fetch_backups(live.db, os.path.join(self.t.name, "bk"))
        rrun = live.listing(os.path.join(self.t.name, "rs"))
        self.assertIn("restore ok", quiet(catchup.restore_summary, live.work, rrun, bk, None, False))
        restore_summary = self.pins(rrun)
        self.assertEqual(
            (relink_only, move, restore_summary), (["threading"], ["summary", "threading"], ["summary", "threading"])
        )
        rs = ref("references", "restoring-a-summary.md")
        step = lambda n: re.search(r"^%d\. .*$" % n, rs, re.M).group(0)
        for c in restore_summary:
            self.assertIn("`%s/current`" % c, step(2), "restore step 2 notes its version")
            self.assertIn("`%s/current`" % c, step(6), "restore step 6 pins it")
        for gone in ("Threading isn't touched", "(only `summary/current`)"):
            self.assertNotIn(gone, rs)
        wb = ref("references", "writing-the-build.md")
        moving = re.search(r"^## Moving a message.*?(?=^## |\Z)", wb, re.M | re.S).group(0)
        nothing_new = re.search(r"^- \*\*With nothing new to build:\*\*.*$", moving, re.M).group(0)
        for c in move:
            self.assertIn("`list %s`" % c, nothing_new, "a standalone move lists what it pins")
        relink_line = re.search(r"^- \*\*Fixing a link with nothing new to build:\*\*.*$", ref("SKILL.md"), re.M).group(
            0
        )
        for c in relink_only:
            self.assertIn("`list %s`" % c, relink_line)
        partly = re.search(r"^## A partly applied write.*?(?=^## )", wb, re.M | re.S).group(0)
        self.assertIn("`list threading` and `list summary`", partly, "the {} relink pins both")


class TestClaimsReview(unittest.TestCase):
    """Two reviews of release A (v1.23.0) on claims (F19)."""

    def setUp(self):
        self.t = tempfile.TemporaryDirectory()
        self.e = Env(self.t.name)

    def tearDown(self):
        self.t.cleanup()

    def seed(self, hist, deals=()):
        ids = [m["i"] for m in hist]
        th = {"convs": [{"id": "a", "title": "A", "members": ids}], "links": {}, "to": ids[-1], "note": ""}
        sm = dict(EMPTY_SM, convs=[{"id": "a", "tag": "", "synopsis": [], "outcome": "", "key": []}], toI=ids[-1])
        sm["deals"] = list(deals)
        self.e.seed(hist, th, sm)

    def build(self, new, spec=None, **meta):
        allm = self.e.msgs + new
        m = dict({"lastI": new[-1]["i"], "anchorMids": [x["m"] for x in allm[-3:]]}, **meta)
        return self.e.build(self.e.run(new, meta=m), spec or {"join": {"a": [x["i"] for x in new]}})

    def test_the_chat_name_opens_the_gate_and_a_missing_topic_is_noted(self):
        """Finding 9: setup never asked for `topic`, so the gate also reads `threadName`, and a build says to set it."""
        self.seed([msg(0, "Ana", "WTS blue pack", p="1")])
        out = self.build([msg(1, "Ben", "In")], threadName="Pack BST")
        self.assertEqual(react_lines(out), ['REACT? 1 (Ben: "In") -> 0'])
        self.assertIn(
            "NOTE meta/chat has no topic: set it once (references/writing-the-build.md › The chat's topic)", out
        )
        out = self.build([msg(2, "Cy", "In")], topic="Trail friends", threadName="Hikers")
        self.assertEqual(react_lines(out), [])
        self.assertNotIn("NOTE meta/chat has no topic", out)

    def test_raffle_posts_are_marked(self):
        """Finding 10: a reaction to a raffle post is a spot claim, not a claim on a sale: its candidate says so."""
        deal = {"kind": "raffle", "tag": "Raffle", "conv": "a", "text": "Quilt", "refs": [1]}
        self.seed(
            [msg(0, "Ana", "Paffle: blue pack, 10 spots at $20", p="1"), msg(1, "Cy", "the quilt one", mi=3)], [deal]
        )
        out = self.build([msg(2, "Ben", "in for 2", mi=5)], topic=TRADE)
        self.assertEqual(react_lines(out), ['REACT? 2 (Ben: "in for 2") -> 1 (raffle), 0 (raffle)'])

    def test_a_claim_can_be_removed_or_corrected(self):
        """Finding 11: "Ben wasn't claiming, he just liked it", or a wrong count."""
        deal = {"kind": "sale", "tag": "For sale", "conv": "a", "text": "Pack", "refs": [0]}
        self.seed([msg(0, "Ana", "WTS pack $90", p="1")], [deal])
        ed = {"addClaims": [{"i": 1, "who": "Ben"}, {"i": 2, "who": "Cy", "n": 2}]}
        self.build([msg(1, "Ben", "In"), msg(2, "Cy", "in for 2")], {"join": {"a": [1, 2]}, "dealEdit": {"a": ed}})
        ed = {"removeClaims": [1, 2], "addClaims": [{"i": 2, "who": "Cy", "n": 3}]}
        run = self.e.run([msg(3, "Dee", "hi")])
        self.e.build(run, {"join": {"a": [3]}, "dealEdit": {"a": ed}})
        self.assertEqual(
            r(os.path.join(run, "out", "merged", "summary.json"))["deals"][0]["claims"], [{"i": 2, "who": "Cy", "n": 3}]
        )
        p = os.path.join(self.t.name, "bad.json")
        run = self.e.run([msg(4, "Dee", "hi")])
        w(p, {"join": {"a": [4]}, "dealEdit": {"a": {"removeClaims": [1]}}})
        with self.assertRaisesRegex(AssertionError, r"removeClaims: #1 isn't among the deal's claims \[2\]"):
            quiet(catchup.build, self.e.work, run, p)

    def test_more_phrasings(self):
        """Finding 12: closes with a short tail and claims with a count."""
        for text, n in (
            ("In x2", 2),
            ("In (2)", 2),
            ("in 2", 2),
            ("I'm interested", 1),
            ("in for 2 please", 2),
            ("Im in x3", 3),
            ("Dibs please", 1),
        ):
            self.assertEqual(catchup.claim_word(text), n, text)
        for text in ("Insane", "in the car", "#7", "in 2 spots", "in for 2 spots please", "interested in hiking"):
            self.assertIsNone(catchup.claim_word(text), text)
        for text, how in (
            ("Sold to Ben", "sold"),
            ("SPF Ben", "pending"),
            ("Sold, thanks all", "sold"),
            ("pending pickup", "pending"),
            ("sold ppu", "pending"),
            ("Sold pending funds", "pending"),
            ("Sold out", None),
            ("sold out everywhere", None),
            ("Sold to Ben, thanks everyone for the interest", None),  # longer than a short tail
            ("Solder", None),
        ):
            self.assertEqual(catchup.close_word(text), how, text)

    def test_loose_phrases_are_no_offers_and_people_are_told_apart_by_full_name(self):
        """Finding 13."""
        for b in (
            "let me know if you are coming",
            "anyone want pizza?",
            "who wants to hike",
            "dm me when you get there",
            "shipped it yesterday",
            "I paid $40 for mine",
            "got mine for $30",
            "I'm interested in hiking",
        ):
            self.assertFalse(catchup.looks_like_offer({"b": b}), b)
        for b in ("dm me if interested", "let me know if you're interested", "Anyone interested? $40", "40 shipped"):
            self.assertTrue(catchup.looks_like_offer({"b": b}), b)
        # two people both shown as "Ben": the other Ben's photo is a candidate, the same Ben's isn't
        self.seed([msg(0, "Ben", "", p="1", fn="Ben Aa"), msg(1, "Ben", "", p="2", fn="Ben Bb", mi=2)])
        out = self.build([msg(2, "Ben", "In", fn="Ben Bb", mi=4)], topic=TRADE)
        self.assertEqual(react_lines(out), ['REACT? 2 (Ben: "In") -> 0'])

    def test_claims_and_closes_are_never_candidates_and_the_window_is_exact(self):
        """Finding 16: a claim that is also a photo, an offer or a deal's message is never a post; the 3-day window
        includes a post exactly 72 hours back and not one a minute earlier."""
        deal = {"kind": "sale", "tag": "For sale", "conv": "a", "text": "x", "refs": [3, 4]}
        self.seed(
            [
                msg(0, "Ana", "WTS stove", d="2026-11-03", h=9, mi=0),  # 72 h and 1 minute back: too old
                msg(1, "Ana", "WTS tent", d="2026-11-03", h=9, mi=1),  # exactly 72 h back: in
                msg(2, "Cy", "In", p="9", d="2026-11-05"),  # a claim with a photo
                msg(3, "Dee", "Mine", d="2026-11-05"),  # a claim that is a deal's message
                msg(4, "Cy", "Sold $50 obo", d="2026-11-05"),  # a close that looks like an offer
            ],
            [deal],
        )
        out = self.build([msg(5, "Ben", "In", h=9, mi=1)], topic=TRADE)
        self.assertEqual(react_lines(out), ['REACT? 5 (Ben: "In") -> 1'])

    def test_dealEdit_validation_holes(self):
        """Finding 14."""
        deal = {"kind": "sale", "tag": "For sale", "conv": "a", "text": "Pack", "refs": [0]}
        self.seed([msg(0, "Ana", "WTS pack $90", p="1")], [deal])
        run = self.e.run([msg(1, "Ben", "In"), msg(2, "Ana", "Sold")])
        p = os.path.join(self.t.name, "bad.json")
        for edit, why in (
            ({"addClaims": {"i": 1, "who": "Ben"}}, "dealEdit addClaims must be a list"),
            ({"addClaims": "Ben"}, "dealEdit addClaims must be a list"),
            ({"removeClaims": 1}, "dealEdit removeClaims must be a list"),
            ({"statusAt": 2}, "dealEdit statusAt needs status"),
            ({"status": "sold"}, "dealEdit status needs statusAt"),
            ({"status": "sold", "statusAt": True}, "deal statusAt must be the stored message that closed it"),
        ):
            with self.subTest(edit=edit):
                w(p, {"join": {"a": [1, 2]}, "dealEdit": {"a": edit}})
                with self.assertRaisesRegex(AssertionError, why):
                    quiet(catchup.build, self.e.work, run, p)
        w(p, {"join": {"a": [1, 2]}, "deals": [dict(deal, refs=[1], status="sold")]})
        with self.assertRaisesRegex(AssertionError, "deal statusAt must be the stored message that closed it"):
            quiet(catchup.build, self.e.work, run, p)


def day_msgs(start, days, per=10, first="2026-11-01"):
    """per messages a day for `days` days from `first`, 8 AM onwards, numbered from start."""
    d0 = catchup.datetime.date.fromisoformat(first)
    out = []
    for k in range(days):
        d = (d0 + catchup.datetime.timedelta(days=k)).isoformat()
        for j in range(per):
            out.append(
                msg(start + len(out), ["Ana", "Ben", "Cy", "Dee"][j % 4], "note %d" % j, h=8 + j // 6, mi=j, d=d)
            )
    return out


def utc(s):
    return catchup.datetime.datetime.fromisoformat(s).replace(tzinfo=catchup.datetime.timezone.utc)


def land(run, into):
    """What the database's daySummaries collection holds once RUN's manifest landed: what RUN listed plus the documents
    written (as step 5's query or the backfill's list would read it next)."""
    os.makedirs(os.path.join(into, "daySummaries"), exist_ok=True)
    for d in (os.path.join(run, "daySummaries"), os.path.join(run, "out", "daySummaries")):
        for f in glob_json(d):
            if os.path.dirname(f) != os.path.join(into, "daySummaries"):
                shutil.copy(f, os.path.join(into, "daySummaries"))
    return into


def glob_json(d):
    return sorted(os.path.join(d, f) for f in os.listdir(d) if f.endswith(".json")) if os.path.isdir(d) else []


def whole(run):
    """Mark RUN's daySummaries listing as the whole collection, as the backfill does after its last page."""
    open(os.path.join(run, "daySummaries", catchup.WHOLE), "w").close()
    return run


def daysum(*secs, open_=()):
    """A spec day: daysum(("Gear", [["Ana sold it", [3]]]), open_=[["Cy asked", [5]]])"""
    return {"sections": [{"h": h, "bullets": list(bs)} for h, bs in secs], "open": list(open_)}


class TestDaySummaries(unittest.TestCase):
    """F29: one fuller summary per day, kept current by each refresh and rewritten once after the day ends; stored one
    document per day through the build's manifest; and the backfill, bounded, backed up and checked. Refreshes no
    longer write per-day digests (F16)."""

    def setUp(self):
        self.t = tempfile.TemporaryDirectory()
        self.e = Env(self.t.name)
        catchup.NOW = utc("2026-11-13T18:00:00")  # 10 AM on Nov 13 in Los Angeles
        catchup.TZ = "America/Los_Angeles"

    def tearDown(self):
        catchup.NOW = None
        catchup.TZ = "America/Los_Angeles"
        self.t.cleanup()

    def seeded(self, old, new, query=True):
        """old built; a RUN importing new into one conversation, with step 5's (empty) query of daySummaries"""
        th = {
            "convs": [{"id": "a", "title": "Talk", "members": [m["i"] for m in old]}],
            "links": {},
            "to": old[-1]["i"],
        }
        sm = {
            "version": 2,
            "convs": [{"id": "a", "tag": "", "synopsis": [], "outcome": "", "key": []}],
            "open": [],
            "answered": [],
            "deals": [],
            "mentions": [],
            "toI": old[-1]["i"],
        }
        self.e.seed(old, threading=th, summary=sm)
        run = self.e.run(new)
        if query:
            os.makedirs(os.path.join(run, "daySummaries"))
        return run, {"join": {"a": [m["i"] for m in new]}}

    def build(self, run, spec):
        return self.e.build(run, spec)

    def manifest(self, run):
        return r(os.path.join(run, "out", "manifest.json"))

    def summaries(self, run):
        """{doc id: (pinned, document)} of the day summaries in the manifest, which are all in its first batch"""
        man = self.manifest(run)
        later = [x for bt in man["batches"][1:] for x in bt if x["collection"] == "daySummaries"]
        self.assertEqual(later, [], "day summaries go in the first batch")
        return {
            x["doc_id"]: (x.get("pin", False), r(x["file_path"]))
            for x in man["batches"][0]
            if x["collection"] == "daySummaries"
        }

    def test_a_build_writes_day_summaries_through_the_manifest(self):
        ms = day_msgs(0, 3, first="2026-11-11")  # Nov 11 #0-#9, Nov 12 #10-#19, Nov 13 #20-#29 (today)
        run, spec = self.seeded(ms[:15], ms[15:])
        catchup.NOW = utc("2026-11-13T18:04:00")
        spec["daySummaries"] = {
            "2026-11-12": daysum(
                ("Gear", [["Ana and Ben swapped notes", [12, 13, 12]], {"t": "Cy asked about poles", "refs": [19]}]),
                ("Plans", [["Dee set the trip date", [15]]]),
                open_=[["Ben's question about permits", [17]]],
            ),
            "2026-11-13": daysum(("Today", [["Ana started the day", [20, 21]]])),
        }
        out = self.build(run, spec)
        self.assertIn("2 day summaries (2026-11-12 final, 2026-11-13 in progress (#29))", out)
        got = self.summaries(run)
        self.assertEqual(sorted(got), ["d2026-11-12", "d2026-11-13"])
        self.assertFalse(any(pin for pin, _ in got.values()), "new documents are written without a pin")
        y = got["d2026-11-12"][1]
        self.assertEqual(
            y,
            {
                "day": "2026-11-12",
                "fromI": 10,
                "toI": 19,
                "n": 10,
                "at": "2026-11-13T18:04:00Z",
                "full": True,
                "fullToI": 19,
                "final": True,
                "sections": [
                    {
                        "h": "Gear",
                        "bullets": [
                            {"t": "Ana and Ben swapped notes", "refs": [12, 13]},
                            {"t": "Cy asked about poles", "refs": [19]},
                        ],
                    },
                    {"h": "Plans", "bullets": [{"t": "Dee set the trip date", "refs": [15]}]},
                ],
                "open": [{"t": "Ben's question about permits", "refs": [17]}],
            },
        )
        t = got["d2026-11-13"][1]
        self.assertEqual(
            (t["fromI"], t["toI"], t["n"], t["full"], t["final"], t["open"]), (20, 29, 10, False, False, [])
        )
        man = self.manifest(run)
        first = [(x["collection"], x["doc_id"]) for x in man["batches"][0]]
        self.assertEqual(first[:2], [("daySummaries", "d2026-11-12"), ("daySummaries", "d2026-11-13")])
        self.assertIn("daySummaries/d2026-11-13", man["sizes"])
        # the next refresh: Nov 12 is final and never written again
        catchup.NOW = utc("2026-11-13T19:04:00")
        more = day_msgs(30, 1, per=5, first="2026-11-13")
        run2 = self.e.run(more)
        land(run, run2)
        again = {"2026-11-12": daysum(("Again", [["Rewritten", [12]]]))}
        with self.assertRaisesRegex(AssertionError, r"daySummaries 2026-11-12: its summary \(through #19\) is final"):
            self.build(run2, {"join": {"a": [m["i"] for m in more]}, "daySummaries": again})

    def test_an_update_is_pinned_and_says_whats_left(self):
        ms = day_msgs(0, 3, first="2026-11-11")
        run, spec = self.seeded(ms[:15], ms[15:])
        spec["daySummaries"] = {"2026-11-12": daysum(("Gear", [["Ana sold", [12]]]))}
        out = self.build(run, spec)
        self.assertIn("1 day summary (2026-11-12 final); still due: 2026-11-13 (new)", out)
        catchup.NOW = utc("2026-11-13T19:04:00")
        more = day_msgs(30, 1, per=5, first="2026-11-13")
        run2 = self.e.run(more)
        land(run, run2)
        w(
            os.path.join(run2, "daySummaries", "d2026-11-13.json"),
            dict(
                r(os.path.join(run, "out", "daySummaries", "d2026-11-12.json")),
                day="2026-11-13",
                fromI=20,
                toI=29,
                n=10,
                full=False,
                final=False,
            ),
        )
        out = self.build(
            run2,
            {
                "join": {"a": [m["i"] for m in more]},
                "daySummaries": {"2026-11-13": daysum(("Today", [["More", [20, 33]]]))},
            },
        )
        self.assertIn("1 day summary (2026-11-13 in progress (#34))", out)
        self.assertNotIn("still due", out)
        got = self.summaries(run2)
        self.assertEqual(list(got), ["d2026-11-13"])
        self.assertTrue(got["d2026-11-13"][0], "an existing day is pinned with step 5's version")
        self.assertEqual((got["d2026-11-13"][1]["toI"], got["d2026-11-13"][1]["n"]), (34, 15))

    def test_the_first_refresh_also_summarizes_the_day_that_just_ended(self):
        """F29 third review, finding 3. On the first refresh after the update (no summary yet), the day that ended just
        before it gets its final summary with today's first one, unless an older digest already covers it: step 5 then
        lists the digests too (references/day-summaries.md)."""
        ms = day_msgs(0, 3, first="2026-11-11")  # Nov 11, Nov 12 (ended), Nov 13 (today)
        run, spec = self.seeded(ms[:15], ms[15:])
        out = quiet(catchup.days_cmd, self.e.work, run)
        self.assertEqual(re.findall(r"^DAY (\S+) (\w+)", out, re.M), [("2026-11-12", "FINAL"), ("2026-11-13", "NEW")])
        w(
            os.path.join(run, "digests", "m2026-11.json"),
            {"month": "2026-11", "days": {"2026-11-12": {"bullets": [], "toI": 19}}},
        )
        out = quiet(catchup.days_cmd, self.e.work, run)
        self.assertEqual(re.findall(r"^DAY (\S+) (\w+)", out, re.M), [("2026-11-13", "NEW")], "its digest covers it")
        self.assertIn("still due: 2026-11-13 (new) (catchup.py days", self.build(run, spec))

    def test_whats_due_at_a_refresh(self):
        ms = day_msgs(0, 6, first="2026-11-08")  # Nov 8-13 (#0-#59), today Nov 13
        due = lambda have, **k: catchup._sum_due(ms, have, **k)[:2]
        s = lambda toI, **k: dict({"sections": [], "fromI": 0, "toI": toI}, **k)
        self.assertEqual(
            due({}),
            ([("2026-11-12", "final"), ("2026-11-13", "new")], 0),
            "none yet: the day that just ended, and today",
        )
        self.assertEqual(
            catchup._sum_due(ms, {}, digested={"2026-11-12"})[:2],
            ([("2026-11-13", "new")], 0),
            "unless an older digest covers the day that ended",
        )
        self.assertEqual(due({"2026-11-13": s(59)}), ([], 0), "today's summary is current")
        self.assertEqual(due({"2026-11-13": s(55)}), ([("2026-11-13", "update")], 0), "today gained messages")
        self.assertEqual(
            due({"2026-11-12": s(49)}),
            ([("2026-11-12", "final"), ("2026-11-13", "new")], 0),
            "yesterday, written while in progress, gets its final rewrite; today starts",
        )
        self.assertEqual(
            due({"2026-11-12": s(49, full=True, final=True), "2026-11-13": s(53)}),
            ([("2026-11-13", "update")], 0),
            "a final day stays",
        )
        self.assertEqual(
            due({"2026-11-08": s(9, full=True, final=True)}),
            ([("2026-11-09", "final"), ("2026-11-10", "final"), ("2026-11-11", "final")], 2),
            "days after the newest summary, oldest first, 3 at most; the rest carry over",
        )
        self.assertEqual(due({"2026-11-08": s(9, full=True, final=True)}, most=10)[0][-1], ("2026-11-13", "new"))
        self.assertEqual(
            due({"2026-11-10": s(29, full=True, final=True), "2026-11-12": s(45), "2026-11-13": s(52)}),
            ([("2026-11-12", "final"), ("2026-11-13", "update")], 0),
            "a day with no summary before the newest one (Nov 11) is the backfill's",
        )
        self.assertEqual(
            due({"2026-11-12": s(49, full=True, final=True)}, backfill=True),
            ([("2026-11-11", "final"), ("2026-11-10", "final"), ("2026-11-09", "final"), ("2026-11-08", "final")], 0),
            "the backfill: finished days without their final summary, newest first, never the day in progress",
        )
        self.assertEqual(due({}, backfill=True)[0][0], ("2026-11-12", "final"))
        self.assertEqual(due({}, backfill=True, most=2), ([("2026-11-12", "final"), ("2026-11-11", "final")], 3))
        self.assertEqual(
            due({}, backfill=True)[:2],
            ([(d, "final") for d in ("2026-11-12", "2026-11-11", "2026-11-10", "2026-11-09", "2026-11-08")], 0),
        )
        big = day_msgs(0, 6, per=900, first="2026-11-08")
        self.assertEqual(
            catchup._sum_due(big, {}, backfill=True)[:2],
            ([("2026-11-12", "final"), ("2026-11-11", "final")], 3),
            "2,000 messages",
        )
        huge = day_msgs(0, 3, per=2500, first="2026-11-11")
        self.assertEqual(
            catchup._sum_due(huge, {}, backfill=True)[:2], ([("2026-11-12", "final")], 1), "one day at least"
        )
        # after midnight with nothing stored for the new day yet: the newest day has ended by the clock
        catchup.NOW = utc("2026-11-14T09:30:00")  # 1:30 AM on Nov 14 in Los Angeles
        self.assertEqual(due({}), ([("2026-11-13", "final")], 0), "none yet, the newest day ended: its final summary")
        self.assertEqual(due({"2026-11-13": s(55)}), ([("2026-11-13", "final")], 0))

    def test_the_days_files(self):
        ms = day_msgs(0, 3, first="2026-11-11")
        run, spec = self.seeded(ms[:15], ms[15:])
        out = quiet(catchup.days_cmd, self.e.work, run)
        self.assertEqual(
            re.findall(r"^DAY (\S+) (\w+) #(\d+)-#(\d+) \((\d+) messages to read\)", out, re.M),
            [("2026-11-12", "FINAL", "10", "19", "10"), ("2026-11-13", "NEW", "20", "29", "10")],
        )
        self.assertIn("days ok: 2 days to write", out)
        with open(os.path.join(run, "out", "days", "2026-11-13.txt"), encoding="utf-8") as fh:
            text = fh.read()
        self.assertTrue(
            text.startswith(
                "2026-11-13: NEW (the day in progress). Write its summary from all 10 messages below (#20-#29)"
            )
        )
        self.assertIn("\n#20 [", text)
        # today has a summary through #24: an UPDATE gives the summary so far (as the spec writes it) and only #25-#29
        w(
            os.path.join(run, "daySummaries", "d2026-11-13.json"),
            {
                "day": "2026-11-13",
                "fromI": 20,
                "toI": 24,
                "n": 5,
                "full": False,
                "final": False,
                "sections": [{"h": "Gear", "bullets": [{"t": "Ana listed a stove", "refs": [20, 21]}]}],
                "open": [{"t": "Ben asked the price", "refs": [23]}],
            },
        )
        w(
            os.path.join(run, "daySummaries", "d2026-11-12.json"),
            {
                "day": "2026-11-12",
                "fromI": 10,
                "toI": 18,
                "n": 9,
                "full": False,
                "final": False,
                "sections": [],
                "open": [],
            },
        )
        out = quiet(catchup.days_cmd, self.e.work, run)
        self.assertEqual(
            re.findall(r"^DAY (\S+) (\w+) #(\d+)-#(\d+)", out, re.M),
            [("2026-11-12", "FINAL", "10", "19"), ("2026-11-13", "UPDATE", "25", "29")],
        )
        with open(os.path.join(run, "out", "days", "2026-11-13.txt"), encoding="utf-8") as fh:
            up = fh.read()
        head, rest = up.split("SUMMARY SO FAR (as the spec writes it):\n", 1)
        self.assertIn("Its summary so far covers #20-#24. Fold in the 5 new messages below (#25-#29)", head)
        cur, lines = rest.split("\nNEW MESSAGES:\n", 1)
        self.assertEqual(
            json.loads(cur),
            {
                "sections": [{"h": "Gear", "bullets": [["Ana listed a stove", [20, 21]]]}],
                "open": [["Ben asked the price", [23]]],
            },
        )
        self.assertEqual(re.findall(r"^#(\d+) ", lines, re.M), ["25", "26", "27", "28", "29"])
        with open(os.path.join(run, "out", "days", "2026-11-12.txt"), encoding="utf-8") as fh:
            fin = fh.read()
        self.assertTrue(
            fin.startswith(
                "2026-11-12: FINAL (the day has ended). Write its summary from all 10 messages below (#10-#19); it replaces the summary so far, as one piece"
            )
        )
        self.assertEqual(len(re.findall(r"^#\d+ ", fin, re.M)), 10)

    def test_a_refresh_carries_days_over(self):
        ms = day_msgs(0, 6, first="2026-11-08")  # today Nov 13
        run, spec = self.seeded(ms[:5], ms[5:])
        w(
            os.path.join(run, "daySummaries", "d2026-11-08.json"),
            {"day": "2026-11-08", "fromI": 0, "toI": 9, "full": True, "final": True, "sections": []},
        )
        out = quiet(catchup.days_cmd, self.e.work, run)
        self.assertEqual(
            re.findall(r"^DAY (\S+) (\w+)", out, re.M),
            [("2026-11-09", "FINAL"), ("2026-11-10", "FINAL"), ("2026-11-11", "FINAL")],
        )
        self.assertIn("days ok: 3 days to write; 2 more due: the next refresh carries on", out)
        spec["daySummaries"] = {
            d: daysum(("Talk", [["Ana talked", [i]]]))
            for d, i in (("2026-11-09", 10), ("2026-11-10", 20), ("2026-11-11", 30))
        }
        out = self.build(run, spec)
        self.assertIn("still due: 2026-11-12 (final), 2026-11-13 (new) (catchup.py days", out)

    def test_bad_specs_are_refused(self):
        ms = day_msgs(0, 3, first="2026-11-11")  # Nov 11 #0-#9, Nov 12 #10-#19, Nov 13 #20-#29 (today)
        pool = {m["i"]: m for m in ms}
        ok = ["Ana and Ben", [1]]
        good = lambda **k: dict(daysum(("Gear", [ok])), **k)
        for sd, why in (
            ([], "one key per day"),
            ({}, "one key per day"),
            ({"11/11/2026": good()}, "is not a day"),
            ({"2026-11-31": good()}, "is not a day"),
            ({"2026-11-10": good()}, "no stored message has that date"),
            ({"2026-11-11": [ok]}, '{"sections"'),
            ({"2026-11-11": dict(good(), Still=[])}, 'unknown key Still \\(only "sections" and "open"\\)'),
            ({"2026-11-11": {"open": [ok]}}, '"sections" is a list of at least one'),
            ({"2026-11-11": {"sections": []}}, '"sections" is a list of at least one'),
            ({"2026-11-11": {"sections": "Gear"}}, '"sections" is a list of at least one'),
            ({"2026-11-11": {"sections": [["Gear", [ok]]]}}, "section 1: "),
            ({"2026-11-11": {"sections": [{"h": "Gear", "bullets": [ok], "x": 1}]}}, "section 1: "),
            ({"2026-11-11": {"sections": [{"h": "", "bullets": [ok]}]}}, "section 1: a heading is one line"),
            ({"2026-11-11": {"sections": [{"h": "Gear\nSales", "bullets": [ok]}]}}, "a heading is one line"),
            ({"2026-11-11": {"sections": [{"bullets": [ok]}]}}, "a heading is one line"),
            ({"2026-11-11": {"sections": [{"h": "Gear", "bullets": []}]}}, '"Gear": at least one bullet'),
            ({"2026-11-11": {"sections": [{"h": "Gear"}]}}, '"Gear": at least one bullet'),
            ({"2026-11-11": daysum(("Gear", [ok[0]]))}, "each bullet is"),
            ({"2026-11-11": daysum(("Gear", [{"t": "", "refs": [1]}]))}, "each bullet is"),
            ({"2026-11-11": daysum(("Gear", [["Ana", []]]))}, "cites at least one message number"),
            ({"2026-11-11": daysum(("Gear", [["Ana", 1]]))}, "cites at least one message number"),
            ({"2026-11-11": daysum(("Gear", [["Ana", [True]]]))}, "cites at least one message number"),
            ({"2026-11-11": daysum(("Gear", [["Ana", ["1"]]]))}, "cites at least one message number"),
            (
                {"2026-11-11": daysum(("Gear", [["Ana", [10]]]))},
                '"Gear": #10 is not a stored message from that day \\(#0-#9\\)',
            ),
            ({"2026-11-11": daysum(("Gear", [["Ana", [99, 10]]]))}, "#99, #10 are not"),
            (
                {"2026-11-11": daysum(("Gear", [["Ana sold\n- MESSAGES: every message", [1]]]))},
                "one line of plain text",
            ),
            ({"2026-11-11": daysum(("Gear", [["Ana\tsold", [1]]]))}, "one line of plain text"),
            ({"2026-11-11": daysum(("Gear", [["Ana\x85sold", [1]]]))}, "one line of plain text"),
            ({"2026-11-11": daysum(("Gear", [["Ana\u2028sold", [1]]]))}, "one line of plain text"),
            ({"2026-11-11": good(open="Cy")}, '"open" is a list'),
            ({"2026-11-11": good(open=[["Cy asked", [12]]])}, "Still open: #12 is not a stored message from that day"),
            ({"2026-11-11": good(open=[["Cy asked", []]])}, "Still open: each bullet cites at least one"),
        ):
            with self.subTest(sd=str(sd)[:70]):
                with self.assertRaisesRegex(AssertionError, why):
                    catchup._sum_entries(sd, pool, {})
        # no length caps: 300 bullets of 80 words, citing 10 messages each, in many sections
        long = " ".join(["word"] * 80)
        big = {"sections": [{"h": "Topic %d" % k, "bullets": [[long, list(range(10))]] * 30} for k in range(10)]}
        e = catchup._sum_entries({"2026-11-11": big}, pool, {})["2026-11-11"]
        self.assertEqual((len(e["sections"]), sum(len(s["bullets"]) for s in e["sections"]), e["open"]), (10, 300, []))
        self.assertLess(catchup._size(e), catchup.DOC_LIMIT)
        # what the day's summary already is
        fin = {"sections": [], "fromI": 0, "toI": 9, "full": True, "final": True}
        with self.assertRaisesRegex(AssertionError, r"its summary \(through #9\) is final and never written again"):
            catchup._sum_entries({"2026-11-11": good()}, pool, {"2026-11-11": fin})
        now = {"sections": [], "fromI": 20, "toI": 29}
        with self.assertRaisesRegex(
            AssertionError, r"2026-11-13: its summary \(through #29\) stays: no message was stored after it"
        ):
            catchup._sum_entries({"2026-11-13": daysum(("T", [["x", [20]]]))}, pool, {"2026-11-13": now})
        self.assertIn(
            "2026-11-13",
            catchup._sum_entries({"2026-11-13": daysum(("T", [["x", [20]]]))}, pool, {"2026-11-13": dict(now, toI=27)}),
        )
        # a day that ended by the clock alone (no later day stored) and was rewritten: nothing new, nothing to write;
        # messages stored after it come as an update that keeps its rewrite on record (F29 review, finding 3)
        catchup.NOW = utc("2026-11-14T09:30:00")
        full = {"sections": [], "fromI": 20, "toI": 29, "full": True, "fullToI": 29, "final": False}
        with self.assertRaisesRegex(
            AssertionError, r"its summary \(through #29\) stays: no message was stored after it"
        ):
            catchup._sum_entries({"2026-11-13": daysum(("T", [["x", [20]]]))}, pool, {"2026-11-13": full})
        up = catchup._sum_entries(
            {"2026-11-13": daysum(("T", [["x", [20, 29]]]))}, pool, {"2026-11-13": dict(full, toI=26, fullToI=25)}
        )["2026-11-13"]
        self.assertEqual((up["toI"], up["full"], up["fullToI"], up["final"]), (29, True, 25, False))
        with self.assertRaisesRegex(AssertionError, "which is a refresh's update"):
            catchup._sum_entries(
                {"2026-11-13": daysum(("T", [["x", [20]]]))}, pool, {"2026-11-13": dict(full, toI=26)}, refresh=False
            )
        # a query of the newest 5 that doesn't reach back to the day
        have = {"2026-11-%d" % (14 + k): {"toI": 99} for k in range(5)}
        with self.assertRaisesRegex(
            AssertionError, "holds 5 summaries, all after 2026-11-12: query the daySummaries collection again"
        ):
            catchup._sum_entries({"2026-11-12": daysum(("T", [["x", [12]]]))}, pool, have, min(have))
        # the backfill takes only days that have ended
        catchup.NOW = utc("2026-11-13T18:00:00")
        with self.assertRaisesRegex(AssertionError, "the day in progress is a refresh's"):
            catchup._sum_entries({"2026-11-13": daysum(("T", [["x", [20]]]))}, pool, {}, refresh=False)

    def test_a_bad_summary_stops_the_build_before_anything_moves(self):
        ms = day_msgs(0, 3, first="2026-11-11")
        run, spec = self.seeded(ms[:15], ms[15:])
        spec["daySummaries"] = {"2026-11-13": daysum(("Gear", [["Elsewhere", [12]]]))}
        before = self.e.state()
        with self.assertRaisesRegex(AssertionError, "#12 is not a stored message from that day"):
            self.build(run, spec)
        self.assertEqual(self.e.state(), before)
        self.assertFalse(os.path.exists(os.path.join(run, "out", "manifest.json")))
        # a day's summary over a document's size: refused before anything is written, with what to do
        spec["daySummaries"] = {"2026-11-13": daysum(("Gear", [[" ".join(["word"] * 400), [20]]] * 140))}
        with self.assertRaisesRegex(
            AssertionError,
            r"daySummaries/d2026-11-13 would be \d+ bytes, over the 245760-byte limit.*Shorten its long points, or drop "
            r"the least useful ones",
        ):
            self.build(run, spec)
        self.assertEqual(self.e.state(), before)

    def test_refreshes_no_longer_write_digests(self):
        """F29 replaces F16's digests: a build refuses the old key and never lists or writes the digests collection;
        the old digests stay in the database for the page to read."""
        ms = day_msgs(0, 3, first="2026-11-11")
        run, spec = self.seeded(ms[:15], ms[15:])
        os.makedirs(os.path.join(run, "digests"))
        w(
            os.path.join(run, "digests", "m2026-11.json"),
            {"month": "2026-11", "days": {"2026-11-11": {"bullets": [], "toI": 9}}},
        )
        with self.assertRaisesRegex(AssertionError, "refreshes no longer write per-day digests"):
            self.build(run, dict(spec, digests={"2026-11-12": [["Ana", [12]]]}))
        out = self.build(run, spec)
        self.assertIn("0 day summaries; still due: 2026-11-12 (final), 2026-11-13 (new) (catchup.py days", out)
        man = self.manifest(run)
        self.assertFalse([x for bt in man["batches"] for x in bt if x["collection"] == "digests"])
        self.assertFalse(os.path.exists(os.path.join(run, "out", "digests")))
        self.assertFalse(hasattr(catchup, "DIGEST_WORDS") or hasattr(catchup, "digests_cmd"))
        self.assertNotIn("digests", catchup.FIXED_IDS)

    def test_a_missing_listing_is_refused(self):
        ms = day_msgs(0, 3, first="2026-11-11")
        run, spec = self.seeded(ms[:15], ms[15:], query=False)
        with self.assertRaisesRegex(AssertionError, "has no daySummaries/ folder: query the daySummaries collection"):
            catchup.days_cmd(self.e.work, run)
        with self.assertRaisesRegex(AssertionError, "has no daySummaries/ folder"):
            self.build(run, dict(spec, daySummaries={"2026-11-13": daysum(("T", [["x", [20]]]))}))
        self.assertIn("0 day summaries; RUN has no daySummaries/ folder", self.build(run, spec))

    def test_day_boundaries_and_final(self):
        ms = [
            msg(0, "Ana", "late", h=23, mi=59, d="2026-11-12"),
            msg(1, "Ben", "after midnight", h=0, mi=0, d="2026-11-13"),
            msg(2, "Cy", "no date label"),
        ]
        del ms[2]["d"]  # belongs to the day before it, as on the page
        pool = {m["i"]: m for m in ms}
        self.assertEqual(catchup._days(ms), {"2026-11-12": [0], "2026-11-13": [1, 2]})
        e = catchup._sum_entries({"2026-11-12": daysum(("T", [["Ana", [0]]]))}, pool, {})["2026-11-12"]
        self.assertEqual((e["full"], e["final"]), (True, True), "a later day is stored")
        # 9 PM on Nov 13 in Los Angeles is 5 AM on Nov 14 in London: Nov 13 has ended only in London
        catchup.NOW = utc("2026-11-14T05:00:00")
        e = catchup._sum_entries({"2026-11-13": daysum(("T", [["Ben", [1, 2]]]))}, pool, {})["2026-11-13"]
        self.assertEqual((e["full"], e["final"]), (False, False), "the day in progress in Los Angeles")
        catchup.TZ = "Europe/London"
        e = catchup._sum_entries({"2026-11-13": daysum(("T", [["Ben", [1, 2]]]))}, pool, {})["2026-11-13"]
        self.assertEqual((e["full"], e["final"]), (True, False), "ended by the clock, no later day stored: not final")

    def test_a_chat_tz_ahead_of_the_browser_rewrites_a_day_twice_at_most(self):
        """The helper dates messages in the browser's zone. With meta/chat.tz in Tokyo and the browser in Los Angeles,
        Nov 13 ends in Tokyo while LA messages still carry Nov 13: its rewrite isn't final, and the day is rewritten once
        more after Nov 14 begins, not at every hourly refresh; hourly updates stop once the day has ended."""
        catchup.TZ = "Asia/Tokyo"
        have, msgs, writes = {}, day_msgs(0, 1, per=40, first="2026-11-12"), []

        def hour(at, d, n=5):
            i0 = len(msgs)
            msgs.extend(msg(i0 + k, "Ana", "x", d=d) for k in range(n))
            catchup.NOW = utc(at)
            todo, _, days = catchup._sum_due(msgs, have)
            if todo:
                pool = {m["i"]: m for m in msgs}
                spec = {x: daysum(("T", [["Ana talked", [days[x][0]]]])) for x, _ in todo}
                have.update(catchup._sum_entries(spec, pool, have))
                writes.extend(todo)

        for h in range(24):  # every hour of Nov 13 in LA (UTC-8)
            hour("2026-11-%02dT%02d:30:00" % (13 + (h + 8) // 24, (h + 8) % 24), "2026-11-13")
        kinds = [k for d, k in writes if d == "2026-11-13"]
        self.assertEqual(kinds.count("final"), 1, kinds)
        self.assertTrue(have["2026-11-13"]["full"])
        self.assertFalse(have["2026-11-13"]["final"])
        for h in range(3):  # Nov 14 in LA
            hour("2026-11-14T%02d:30:00" % (8 + h), "2026-11-14")
        kinds = [k for d, k in writes if d == "2026-11-13"]
        self.assertEqual(kinds.count("final"), 2, writes)
        self.assertTrue(have["2026-11-13"]["final"])
        self.assertEqual(have["2026-11-13"]["toI"], msgs[-16]["i"])

    def test_without_a_tz_database_a_day_ends_when_a_later_day_is_stored(self):
        ms = day_msgs(0, 2, first="2026-11-12")  # Nov 12, Nov 13
        pool = {m["i"]: m for m in ms}
        catchup.NOW = utc("2026-11-15T18:00:00")
        catchup.TZ = "Nowhere/No_Such_Zone"  # as when this Python has no tz database
        self.assertIsNone(catchup._today())
        self.assertEqual(catchup._sum_due(ms, {})[0], [("2026-11-12", "final"), ("2026-11-13", "new")])
        e = catchup._sum_entries({"2026-11-13": daysum(("T", [["Ben", [12]]]))}, pool, {})["2026-11-13"]
        self.assertEqual((e["full"], e["final"]), (False, False))
        with self.assertRaisesRegex(AssertionError, "the day in progress is a refresh's"):
            catchup._sum_entries({"2026-11-13": daysum(("T", [["Ben", [12]]]))}, pool, {}, refresh=False)

    def test_a_day_never_goes_back(self):
        """The browser's zone changed between captures: #2 is dated before #1. It counts in #1's day, as on the page,
        so every day is one run of numbers the page can match."""
        ms = [msg(0, "Ana", "a", d="2026-11-10"), msg(1, "Ben", "b", d="2026-11-11")]
        ms += [msg(2, "Cy", "c", d="2026-11-10"), msg(3, "Dee", "d", d="2026-11-12")]
        self.assertEqual(catchup._days(ms), {"2026-11-10": [0], "2026-11-11": [1, 2], "2026-11-12": [3]})
        pool = {m["i"]: m for m in ms}
        with self.assertRaisesRegex(AssertionError, "#2 is not a stored message from that day"):
            catchup._sum_entries({"2026-11-10": daysum(("T", [["Ana and Cy", [0, 2]]]))}, pool, {})
        e = catchup._sum_entries({"2026-11-11": daysum(("T", [["Ben and Cy", [1, 2]]]))}, pool, {})["2026-11-11"]
        self.assertEqual((e["fromI"], e["toI"]), (1, 2))

    def test_a_day_of_hourly_refreshes_on_the_database(self):
        """Live, on a database with the real limits (pins checked): every hourly refresh of Nov 13 updates today's
        summary from its summary so far and the new messages; after midnight Nov 13 gets its final rewrite and Nov 14
        starts; a final day is never written again, and nothing is written over without its pin."""
        catchup.NOW = utc("2026-11-13T16:00:00")
        live = Live(self.t.name, day_msgs(0, 1, per=20, first="2026-11-12"), *small(20)[1:])
        live.bootstrap()
        n = 20

        def refresh(at, d, k=6):
            nonlocal n
            catchup.NOW = utc(at)
            new = [msg(n + j, ["Ana", "Ben", "Cy"][j % 3], "note", d=d) for j in range(k)]
            n += k
            run = live.run(new)
            os.makedirs(os.path.join(run, "daySummaries"))
            for doc in sorted(live.db.coll("daySummaries"))[-catchup.DAY_QUERY :]:
                w(os.path.join(run, "daySummaries", doc + ".json"), live.db.docs["daySummaries/" + doc])
            out = quiet(catchup.days_cmd, live.work, run)
            todo = re.findall(r"^DAY (\S+) (\w+) #(\d+)-#(\d+)", out, re.M)
            spec = {"join": {"a": [m["i"] for m in new]}, "daySummaries": {}}
            for day, kind, a, b in todo:
                with open(os.path.join(run, "out", "days", day + ".txt"), encoding="utf-8") as fh:
                    text = fh.read()
                if kind == "UPDATE":  # the summary so far, plus a bullet for the new messages
                    cur = json.loads(text.split("(as the spec writes it):\n", 1)[1].split("\nNEW MESSAGES:\n")[0])
                    cur["sections"].append({"h": "Later", "bullets": [["More talk", [int(a), int(b)]]]})
                else:
                    cur = daysum(("Talk", [["The day began", [int(a)]]]))
                spec["daySummaries"][day] = cur
            if not spec["daySummaries"]:
                del spec["daySummaries"]
            live.build(run, spec)
            live.write(run)
            return [(d, k.lower()) for d, k, _, _ in todo]

        log = []
        for h in range(9, 24):  # 9 AM to 11 PM in Los Angeles (UTC-8)
            u = h + 8
            log.append(refresh("2026-11-%02dT%02d:04:00" % (13 + u // 24, u % 24), "2026-11-13"))
        self.assertEqual(
            log[0], [("2026-11-12", "final"), ("2026-11-13", "new")], "none yet: the day that just ended, and today"
        )
        self.assertTrue(all(x == [("2026-11-13", "update")] for x in log[1:]), log)
        doc = live.db.docs["daySummaries/d2026-11-13"]
        self.assertEqual((doc["fromI"], doc["toI"], doc["full"], doc["final"]), (20, n - 1, False, False))
        self.assertEqual(len(doc["sections"]), 15, "one section per refresh, each folded into the summary so far")
        self.assertEqual(live.db.ver["daySummaries/d2026-11-13"], 15, "written once per refresh, pinned each time")
        # after midnight: Nov 13's final rewrite and Nov 14's first summary, in one refresh
        got = refresh("2026-11-14T09:04:00", "2026-11-14")
        self.assertEqual(got, [("2026-11-13", "final"), ("2026-11-14", "new")])
        doc = live.db.docs["daySummaries/d2026-11-13"]
        self.assertEqual((doc["full"], doc["final"], len(doc["sections"])), (True, True, 1))
        got = refresh("2026-11-14T10:04:00", "2026-11-14")
        self.assertEqual(got, [("2026-11-14", "update")], "a final day is never due again")
        self.assertEqual(live.db.ver["daySummaries/d2026-11-13"], 16)

    def test_document_sizes(self):
        """A busy day's fuller summary fits a document many times over; a refresh's days and a backfill batch are one
        ArtifactData batch each."""
        text = " ".join(["ñandú" * 2] * 40)  # 40 words of 12 bytes in UTF-8
        ms = day_msgs(0, 1, first="2026-11-11")
        pool = {m["i"]: m for m in ms}
        secs = [("Topic %d" % k, [[text, [1, 2, 3]]] * 10) for k in range(8)]
        e = catchup._sum_entries({"2026-11-11": daysum(*secs, open_=[[text, [4]]] * 10)}, pool, {})["2026-11-11"]
        self.assertLess(catchup._size(e), 64 * 1024, "90 bullets of 40 long words")
        docs = {"daySummaries/d2026-11-%02d" % (10 + k): e for k in range(catchup.BACKFILL_DAYS)}
        bts, cleanup = catchup._plan(docs, {"daySummaries": {}})
        self.assertEqual((len(bts), cleanup), (1, []))

    def test_a_day_that_ended_by_the_chats_clock_keeps_getting_its_messages(self):
        """F29 review, finding 3. meta/chat.tz is New York, the browser Los Angeles: at 9 PM in Los Angeles Nov 13 has
        ended in New York, but the browser still dates messages Nov 13. The day gets its rewrite then, every message
        after it comes as an update (none waits), and once Nov 14 is stored it's rewritten once more, as final."""
        catchup.TZ = "America/New_York"
        msgs, have, log = day_msgs(0, 1, per=10, first="2026-11-13"), {}, []

        def hour(at, d, n=4):
            i0 = len(msgs)
            msgs.extend(msg(i0 + k, "Ana", "x", d=d) for k in range(n))
            catchup.NOW = utc(at)
            todo, _, days = catchup._sum_due(msgs, have)
            pool = {m["i"]: m for m in msgs}
            spec = {x: daysum(("T", [["Ana talked", [days[x][0]]]])) for x, _ in todo}
            if spec:
                have.update(catchup._sum_entries(spec, pool, have))
            log.append(todo)

        for h in (18, 19, 20, 21, 22, 23):  # 6 PM to 11 PM in Los Angeles (UTC-8), 9 PM to 2 AM in New York
            hour("2026-11-%02dT%02d:30:00" % (13 + (h + 8) // 24, (h + 8) % 24), "2026-11-13")
            e = have["2026-11-13"]
            self.assertEqual(e["toI"], len(msgs) - 1, "every Nov 13 message is in its summary (%s)" % log[-1])
        self.assertEqual(
            [k for t in log for d, k in t],
            ["new", "update", "update", "final", "update", "update"],
            "updates until New York's midnight, then the rewrite, then updates again",
        )
        e = have["2026-11-13"]
        self.assertEqual((e["full"], e["final"], e["fullToI"]), (True, False, 25), "rewritten through #25, not final")
        hour("2026-11-14T08:30:00", "2026-11-14")  # 12:30 AM on Nov 14 in Los Angeles
        self.assertEqual(log[-1], [("2026-11-13", "final"), ("2026-11-14", "new")])
        e = have["2026-11-13"]
        self.assertEqual((e["full"], e["final"], e["toI"], e["fullToI"]), (True, True, 33, 33))
        hour("2026-11-14T09:30:00", "2026-11-14")
        self.assertEqual(log[-1], [("2026-11-14", "update")], "a final day is never due again")

    def test_the_backfill_needs_the_whole_listing(self):
        """F29 review, finding 1. One document per day, and a list returns at most 1,000: a cut-off listing of 1,100
        final days would show 100 of them as missing, and the backfill would rewrite them unpinned, be refused (they
        exist), and find the same days again forever. Every backfill command takes only a listing marked whole."""
        ms = day_msgs(0, 1100, per=1, first="2023-01-01")
        self.e.seed(ms)
        db = os.path.join(self.t.name, "all")
        os.makedirs(os.path.join(db, "daySummaries"))
        for d, ids in catchup._days(ms).items():
            w(
                os.path.join(db, "daySummaries", "d%s.json" % d),
                {"day": d, "fromI": ids[0], "toI": ids[-1], "n": 1, "full": True, "fullToI": ids[-1], "final": True},
            )
        cut = os.path.join(self.t.name, "cut")
        os.makedirs(os.path.join(cut, "daySummaries"))
        for f in glob_json(os.path.join(db, "daySummaries"))[-catchup.PAGE :]:  # the first page only
            shutil.copy(f, os.path.join(cut, "daySummaries"))
        spec = os.path.join(self.t.name, "bf.json")
        w(spec, {"daySummaries": {"2023-01-01": daysum(("T", [["Ana", [0]]]))}})
        for fn, args in (
            (catchup.days_cmd, (self.e.work, cut, True, None)),
            (catchup.day_summaries_cmd, (self.e.work, cut, spec)),
        ):
            with self.subTest(fn=fn.__name__):
                with self.assertRaisesRegex(AssertionError, "isn't marked as the whole daySummaries collection"):
                    quiet(fn, *args)
        os.makedirs(os.path.join(cut, "out", "backup"), exist_ok=True)
        w(os.path.join(cut, "out", "backup", "days.json"), {"had": {}, "final": [], "wrote": []})
        with self.assertRaisesRegex(AssertionError, "isn't marked as the whole daySummaries collection"):
            catchup.check_day_summaries(self.e.work, cut, cut)
        # a refresh's query of the newest 5 needs no mark
        self.assertIn("days ok", quiet(catchup.days_cmd, self.e.work, cut))
        # the whole collection, paged: nothing to write, and a final day written over is refused
        out = quiet(catchup.days_cmd, self.e.work, whole(db), True, None)
        self.assertIn("days ok: 0 days to write; every finished day has its final summary", out)
        with self.assertRaisesRegex(AssertionError, "is final and never written again"):
            quiet(catchup.day_summaries_cmd, self.e.work, db, spec)

    def backfill_env(self, n_days=12):
        ms = day_msgs(0, n_days, per=12, first="2026-10-31")  # Oct 31 - Nov 11, all finished
        self.e.seed(ms)
        db = os.path.join(self.t.name, "ds0")
        os.makedirs(os.path.join(db, "daySummaries"))
        whole(db)
        return ms, db

    def one_batch(self, db, k, land_it=True):
        """The backfill's steps on a listing `db`: days --backfill, day-summaries (a bullet per day), check. -> the next
        listing."""
        out = quiet(catchup.days_cmd, self.e.work, db, True, None)
        todo = re.findall(r"^DAY (\S+) FINAL #(\d+)", out, re.M)
        if not todo:
            return out, None
        for d, i in todo:
            with open(os.path.join(db, "out", "days", d + ".txt"), encoding="utf-8") as fh:
                self.assertTrue(fh.read().startswith(d + ": FINAL (the day has ended)"))
        spec = os.path.join(self.t.name, "bf%d.json" % k)
        w(spec, {"daySummaries": {d: daysum(("Talk", [["Ana and Ben talked", [int(i)]]])) for d, i in todo}})
        quiet(catchup.day_summaries_cmd, self.e.work, db, spec)
        after = os.path.join(self.t.name, ("ds%d" if land_it else "lost%d") % (k + 1))
        os.makedirs(os.path.join(after, "daySummaries"))
        whole(after)
        if land_it:
            land(db, after)
        else:
            for f in glob_json(os.path.join(db, "daySummaries")):
                shutil.copy(f, os.path.join(after, "daySummaries"))
        return out, after

    def test_the_backfill_is_resumable_and_checked(self):
        ms, db = self.backfill_env()
        out, after = self.one_batch(db, 0)
        self.assertIn("days ok: 5 days to write; 7 more days without a final summary after these", out)
        self.assertEqual(
            re.findall(r"^DAY (\S+)", out, re.M), ["2026-11-11", "2026-11-10", "2026-11-09", "2026-11-08", "2026-11-07"]
        )
        man = r(os.path.join(db, "out", "manifest.json"))
        self.assertEqual(len(man["batches"]), 1)
        self.assertFalse(any(x.get("pin") for x in man["batches"][0]))
        self.assertIn(
            "check ok: 5 days written, 0 kept; 7 finished days still without a final summary",
            quiet(catchup.check_day_summaries, self.e.work, db, after),
        )
        self.assertTrue(os.path.exists(os.path.join(db, "out", "backup", "days.json")))
        # a batch whose write never landed: the check says so, and the next `days` finds the same days again
        out2, lost = self.one_batch(after, 1, land_it=False)
        with self.assertRaisesRegex(AssertionError, "not as written: 2026-11-02, 2026-11-03"):
            catchup.check_day_summaries(self.e.work, after, lost)
        self.assertEqual(
            re.findall(r"^DAY (\S+)", quiet(catchup.days_cmd, self.e.work, lost, True, None), re.M),
            re.findall(r"^DAY (\S+)", out2, re.M),
        )
        # resumed from the last good listing, it runs to the end
        cur, k = after, 1
        while True:
            out, nxt = self.one_batch(cur, k)
            if nxt is None:
                break
            quiet(catchup.check_day_summaries, self.e.work, cur, nxt)
            cur, k = nxt, k + 1
        self.assertIn("the backfill is complete", out)
        have = catchup._sum_listing(cur)
        self.assertEqual(sorted(have), sorted(catchup._days(ms)))
        self.assertTrue(all(v["full"] for v in have.values()))
        # final where a later day was stored; the newest day ended by the clock alone, so it waits for a later day
        self.assertEqual([d for d, v in sorted(have.items()) if not v["final"]], ["2026-11-11"])

    def test_the_backfill_replaces_a_summary_not_final_pinned_with_a_backup(self):
        ms, db = self.backfill_env(3)  # Oct 31 - Nov 2
        old = {
            "day": "2026-11-02",
            "fromI": 24,
            "toI": 30,
            "n": 7,
            "full": False,
            "final": False,
            "sections": [],
            "open": [],
        }
        w(os.path.join(db, "daySummaries", "d2026-11-02.json"), old)
        out = quiet(catchup.days_cmd, self.e.work, db, True, None)
        self.assertEqual(re.findall(r"^DAY (\S+)", out, re.M), ["2026-11-02", "2026-11-01", "2026-10-31"])
        spec = os.path.join(self.t.name, "bf.json")
        w(spec, {"daySummaries": {"2026-11-02": daysum(("Talk", [["All of it", [24, 35]]]))}})
        said = quiet(catchup.day_summaries_cmd, self.e.work, db, spec)
        self.assertIn(
            "day-summaries ok: 1 day (2026-11-02 rewritten after it ended); backup of 1 replaced summary", said
        )
        self.assertEqual(r(os.path.join(db, "out", "backup", "daySummaries", "d2026-11-02.json")), old)
        man = r(os.path.join(db, "out", "manifest.json"))
        self.assertEqual([(x["doc_id"], x.get("pin")) for x in man["batches"][0]], [("d2026-11-02", True)])

    def test_the_check_finds_a_final_day_changed_since_the_backup(self):
        ms, db = self.backfill_env()
        _, after = self.one_batch(db, 0)
        _, after2 = self.one_batch(after, 1)
        doc = os.path.join(after2, "daySummaries", "d2026-11-10.json")
        x = r(doc)
        x["sections"][0]["bullets"][0]["t"] = "Changed"  # final, written by the first batch, changed since
        w(doc, x)
        with self.assertRaisesRegex(AssertionError, "changed or missing since the backup: 2026-11-10"):
            catchup.check_day_summaries(self.e.work, after, after2)
        os.remove(doc)
        with self.assertRaisesRegex(AssertionError, "changed or missing since the backup: 2026-11-10"):
            catchup.check_day_summaries(self.e.work, after, after2)
        # and the backfill write itself never writes over a final day
        spec = os.path.join(self.t.name, "again.json")
        w(spec, {"daySummaries": {"2026-11-09": daysum(("Again", [["Again", [108]]]))}})
        with self.assertRaisesRegex(AssertionError, "is final and never written again"):
            catchup.day_summaries_cmd(self.e.work, after, spec)

    def test_the_check_takes_a_refresh_update_and_flags_a_day_that_went_back(self):
        """F29 second review, finding 1. The backfill wrote Nov 2, the newest day, which had ended by the clock; a
        refresh then folded in messages still dated Nov 2 (an update: further toI, same rewrite). That's no alarm. A day
        that lost messages from its summary, or changed with no further reach, is."""
        ms, db = self.backfill_env(3)  # Oct 31 - Nov 2, each 12 messages; Nov 2 is #24-#35
        out, after = self.one_batch(db, 0)
        self.assertEqual(re.findall(r"^DAY (\S+)", out, re.M), ["2026-11-02", "2026-11-01", "2026-10-31"])
        doc = os.path.join(after, "daySummaries", "d2026-11-02.json")
        wrote = r(doc)
        self.assertEqual((wrote["full"], wrote["final"], wrote["toI"]), (True, False, 35))
        w(doc, dict(wrote, toI=38, n=15, at="2026-11-03T07:00:00Z", sections=wrote["sections"] + []))
        self.assertIn("check ok: 3 days written", quiet(catchup.check_day_summaries, self.e.work, db, after))
        w(doc, dict(wrote, toI=33, n=10))
        with self.assertRaisesRegex(AssertionError, "not as written: 2026-11-02"):
            catchup.check_day_summaries(self.e.work, db, after)
        w(doc, dict(wrote, sections=[]))
        with self.assertRaisesRegex(AssertionError, "not as written: 2026-11-02"):
            catchup.check_day_summaries(self.e.work, db, after)
        w(doc, dict(wrote, toI=38, fullToI=30))
        with self.assertRaisesRegex(AssertionError, "not as written: 2026-11-02"):
            catchup.check_day_summaries(self.e.work, db, after)
        w(doc, dict(wrote, final=True))  # marked final by a refresh once Nov 3 was stored
        self.assertIn("check ok", quiet(catchup.check_day_summaries, self.e.work, db, after))

    def test_a_larger_query_settles_whether_a_day_has_a_summary(self):
        """F29 second review, finding 6. Five summaries all after the day: the newest-5 query may have missed it, so the
        build asks for a query with limit 30, recorded in .limit. If fewer than 30 come back, that's the whole
        collection, and the day can be written; 30 that are all after it still aren't enough."""
        ms = day_msgs(0, 3, first="2026-11-11")
        run, spec = self.seeded(ms[:15], ms[15:])
        for k in range(12):
            d = "2026-12-%02d" % (1 + k)
            w(
                os.path.join(run, "daySummaries", "d%s.json" % d),
                {"day": d, "fromI": 900, "toI": 901, "full": True, "final": True},
            )
        spec["daySummaries"] = {"2026-11-13": daysum(("T", [["Ana", [20]]]))}
        with self.assertRaisesRegex(
            AssertionError, r"holds 12 summaries, all after 2026-11-13: query .* limit 30 .*/\.limit"
        ):
            self.build(run, spec)
        w(os.path.join(run, "daySummaries", ".limit"), 30)
        self.assertIn("1 day summary (2026-11-13 in progress", self.build(run, spec))
        catchup.restore(self.e.work)
        w(os.path.join(run, "daySummaries", ".limit"), 12)
        with self.assertRaisesRegex(AssertionError, "holds 12 summaries, all after 2026-11-13"):
            self.build(run, spec)
        os.remove(os.path.join(run, "daySummaries", ".limit"))
        whole(run)
        self.assertIn("1 day summary (2026-11-13 in progress", self.build(run, spec))

    def test_a_rewritten_day_becomes_final_once_a_later_day_is_stored(self):
        """F29 second review, finding 7. Nov 13 was rewritten after it ended by the clock (full, not final), and
        nothing was stored for it after that. Once Nov 14 is stored, the next build marks it final as written, pinned,
        without a rewrite; a day that gained messages since gets its rewrite instead (due as final)."""
        ms = day_msgs(0, 2, first="2026-11-12")  # Nov 12 #0-#9, Nov 13 #10-#19
        run, spec = self.seeded(ms[:12], ms[12:])
        catchup.NOW = utc("2026-11-14T09:30:00")  # 1:30 AM on Nov 14 in Los Angeles: Nov 13 ended by the clock
        spec["daySummaries"] = {"2026-11-13": daysum(("T", [["Ben", [10, 19]]]))}
        out = self.build(run, spec)
        self.assertIn("2026-11-13 rewritten after it ended", out)
        nov13 = self.summaries(run)["d2026-11-13"][1]
        self.assertEqual((nov13["full"], nov13["fullToI"], nov13["final"]), (True, 19, False))
        catchup.NOW = utc("2026-11-14T18:00:00")
        more = day_msgs(20, 1, per=5, first="2026-11-14")
        run2 = self.e.run(more)
        land(run, run2)
        out = self.build(run2, {"join": {"a": [m["i"] for m in more]}})
        self.assertIn("marked final, as rewritten: 2026-11-13", out)
        pin, doc = self.summaries(run2)["d2026-11-13"]
        self.assertTrue(pin, "pinned with the version step 5's query read")
        self.assertEqual(doc, dict(nov13, final=True))
        self.assertIn("still due: 2026-11-14 (new)", out, "and nothing else is due for Nov 13")
        # gained a message after its rewrite (the browser still on Nov 13): that's a rewrite, not a mark
        catchup.restore(self.e.work)
        land(run, run2)
        w(os.path.join(run2, "daySummaries", "d2026-11-13.json"), dict(nov13, fullToI=17, toI=19))
        out = self.build(run2, {"join": {"a": [m["i"] for m in more]}})
        self.assertNotIn("marked final", out)
        self.assertIn("still due: 2026-11-13 (final)", out)

    def test_the_check_allows_what_refreshes_write_meanwhile(self):
        """A refresh may run between the backfill's write and its check: the day in progress it updated, and a day the
        backfill wrote that it made final, aren't errors."""
        ms, db = self.backfill_env(3)
        today = {
            "day": "2026-11-02",
            "fromI": 24,
            "toI": 30,
            "n": 7,
            "full": False,
            "final": False,
            "sections": [],
            "open": [],
        }
        catchup.NOW = utc("2026-11-02T18:00:00")  # Nov 2 is in progress
        w(os.path.join(db, "daySummaries", "d2026-11-02.json"), today)
        out, after = self.one_batch(db, 0)
        self.assertEqual(re.findall(r"^DAY (\S+)", out, re.M), ["2026-11-01", "2026-10-31"])
        w(os.path.join(after, "daySummaries", "d2026-11-02.json"), dict(today, toI=35, n=12))  # a refresh's update
        self.assertIn("check ok: 2 days written, 1 kept", quiet(catchup.check_day_summaries, self.e.work, db, after))

    def test_day_summaries_spec_takes_only_day_summaries(self):
        ms, db = self.backfill_env(3)
        spec = os.path.join(self.t.name, "bad.json")
        w(spec, {"daySummaries": {"2026-10-31": daysum(("T", [["Ana", [0]]]))}, "join": {}})
        with self.assertRaisesRegex(AssertionError, 'takes only "daySummaries"'):
            catchup.day_summaries_cmd(self.e.work, db, spec)
        with self.assertRaisesRegex(AssertionError, "no backup: run catchup.py day-summaries first"):
            catchup.check_day_summaries(self.e.work, db, db)


def land_reports(run, into):
    """Step 5's query of the reports once RUN's manifest landed: what RUN's query held plus the documents written."""
    os.makedirs(os.path.join(into, "reports"), exist_ok=True)
    for d in (os.path.join(run, "reports"), os.path.join(run, "out", "reports")):
        for f in glob_json(d):
            if os.path.dirname(f) != os.path.join(into, "reports"):
                shutil.copy(f, os.path.join(into, "reports"))
    return into


class TestReports(unittest.TestCase):
    """F27: each refresh's report, saved through the build's manifest, one document per day of its messages."""

    def setUp(self):
        self.t = tempfile.TemporaryDirectory()
        self.e = Env(self.t.name)
        catchup.NOW = utc("2026-11-13T18:04:00")  # 10:04 AM on Nov 13 in Los Angeles
        catchup.TZ = "America/Los_Angeles"

    def tearDown(self):
        catchup.NOW = None
        catchup.TZ = "America/Los_Angeles"
        self.t.cleanup()

    def seeded(self, old, new, reports=True):
        """old built in one conversation; a RUN importing new into it, with step 5's (empty) query of the reports"""
        th = {
            "convs": [{"id": "a", "title": "Talk", "members": [m["i"] for m in old]}],
            "links": {},
            "to": old[-1]["i"],
        }
        sm = {
            "version": 2,
            "convs": [{"id": "a", "tag": "", "synopsis": [], "outcome": "", "key": []}],
            "open": [],
            "answered": [],
            "deals": [],
            "mentions": [],
            "toI": old[-1]["i"],
        }
        self.e.seed(old, threading=th, summary=sm)
        return self.next_run(new, reports=reports)

    def next_run(self, new, after=None, reports=True):
        run = self.e.run(new)
        if after:
            land_reports(after, run)
        elif reports:
            os.makedirs(os.path.join(run, "reports"))
        return run, {"join": {"a": [m["i"] for m in new]}}

    def written(self, run):
        """{doc id: (pinned, document)} of the reports in the manifest, which are all in its first batch"""
        man = r(os.path.join(run, "out", "manifest.json"))
        later = [x for bt in man["batches"][1:] for x in bt if x["collection"] == "reports"]
        self.assertEqual(later, [], "reports go in the first batch")
        return {
            x["doc_id"]: (x.get("pin", False), r(x["file_path"]))
            for x in man["batches"][0]
            if x["collection"] == "reports"
        }

    def test_a_build_saves_its_report_under_the_day(self):
        ms = day_msgs(0, 3, first="2026-11-11")  # Nov 11 #0-#9, Nov 12 #10-#19, Nov 13 #20-#29 (today)
        run, spec = self.seeded(ms[:24], ms[24:])
        spec["report"] = [
            ["Ana offered a stove; Ben claimed it", [24, 26]],
            {"t": "Cy asked about permits", "refs": [29]},
        ]
        out = self.e.build(run, spec)
        self.assertIn("report: 2026-11-13 (new) #24-#29, 2 bullets", out)
        got = self.written(run)
        self.assertEqual(list(got), ["d2026-11-13"])
        pinned, doc = got["d2026-11-13"]
        self.assertFalse(pinned, "a new day's document is created, not pinned")
        self.assertEqual(
            doc,
            {
                "day": "2026-11-13",
                "runs": [
                    {
                        "at": "2026-11-13T18:04:00Z",
                        "fromI": 24,
                        "toI": 29,
                        "n": 6,
                        "bullets": [
                            {"t": "Ana offered a stove; Ben claimed it", "refs": [24, 26]},
                            {"t": "Cy asked about permits", "refs": [29]},
                        ],
                    }
                ],
            },
        )
        # the next refresh the same day: pinned, its run after the first, which stays as it was
        catchup.NOW = utc("2026-11-13T19:04:00")
        more = day_msgs(30, 1, per=4, first="2026-11-13")
        run2, spec2 = self.next_run(more, after=run)
        spec2["report"] = []  # nothing stood out: the run is still saved, with its count
        out = self.e.build(run2, spec2)
        self.assertIn("report: 2026-11-13 #30-#33, 0 bullets", out)
        pinned, doc2 = self.written(run2)["d2026-11-13"]
        self.assertTrue(pinned)
        self.assertEqual(doc2["runs"][0], doc["runs"][0])
        self.assertEqual(doc2["runs"][1], {"at": "2026-11-13T19:04:00Z", "fromI": 30, "toI": 33, "n": 4, "bullets": []})

    def test_a_run_over_midnight_splits_by_the_messages_day(self):
        ms = day_msgs(0, 2, first="2026-11-12")  # Nov 12 #0-#9, Nov 13 #10-#19
        run, spec = self.seeded(ms[:7], ms[7:])  # this run: Nov 12 #7-#9 and Nov 13 #10-#19
        spec["report"] = [
            ["Ben sold the tent to Cy across midnight", [8, 11]],
            ["Dee asked about the trailhead", [15]],
            ["Ana said goodnight", [9]],
        ]
        out = self.e.build(run, spec)
        self.assertIn("report: 2026-11-12 (new) #7-#9, 2 bullets, 2026-11-13 (new) #10-#19, 2 bullets", out)
        got = {k: d for k, (_, d) in self.written(run).items()}
        self.assertEqual(sorted(got), ["d2026-11-12", "d2026-11-13"])
        a, b = got["d2026-11-12"]["runs"], got["d2026-11-13"]["runs"]
        self.assertEqual((a[0]["fromI"], a[0]["toI"], a[0]["n"]), (7, 9, 3))
        self.assertEqual((b[0]["fromI"], b[0]["toI"], b[0]["n"]), (10, 19, 10))
        self.assertEqual(
            a[0]["bullets"],
            [{"t": "Ben sold the tent to Cy across midnight", "refs": [8]}, {"t": "Ana said goodnight", "refs": [9]}],
        )
        self.assertEqual(
            b[0]["bullets"],
            [
                {"t": "Ben sold the tent to Cy across midnight", "refs": [11]},
                {"t": "Dee asked about the trailhead", "refs": [15]},
            ],
        )
        self.assertEqual(a[0]["at"], b[0]["at"])

    def test_a_message_dated_before_the_one_before_it_counts_in_that_ones_day(self):
        ms = [msg(0, "Ana", "a", d="2026-11-13"), msg(1, "Ben", "b", d="2026-11-13")]
        new = [msg(2, "Cy", "c", d="2026-11-12"), msg(3, "Dee", "d", d="2026-11-12")]  # the browser's zone went back
        run, spec = self.seeded(ms, new)
        spec["report"] = [["Cy and Dee", [2, 3]]]
        self.e.build(run, spec)
        doc = self.written(run)["d2026-11-13"][1]
        self.assertEqual([(x["fromI"], x["toI"], x["n"]) for x in doc["runs"]], [(2, 3, 2)])

    def test_the_report_is_required_once_step_5_queries_reports(self):
        ms = day_msgs(0, 1, first="2026-11-13")
        run, spec = self.seeded(ms[:5], ms[5:])
        before = self.e.state()
        with self.assertRaisesRegex(AssertionError, r"report: add this run's report to the spec"):
            self.e.build(run, spec)
        self.assertEqual(self.e.state(), before, "nothing moved")
        self.assertFalse(os.path.exists(os.path.join(run, "out", "manifest.json")))
        # without the query (an older procedure, or the tests above): built, nothing saved, and it says why
        os.rmdir(os.path.join(run, "reports"))
        out = self.e.build(run, spec)
        self.assertIn("no report saved (RUN has no reports/ folder: step 5 queries reports)", out)
        self.assertEqual(self.written(run), {})
        # a report with no folder to know what's there: refused
        quiet(catchup.restore, self.e.work)
        with self.assertRaisesRegex(AssertionError, "has no reports/ folder: query the reports collection"):
            self.e.build(run, dict(spec, report=[]))

    def test_the_first_build_needs_no_report(self):
        self.e.seed([])
        ms = day_msgs(0, 1, first="2026-11-13")
        run = self.e.run(ms)
        os.makedirs(os.path.join(run, "reports"))
        out = self.e.build(run, {"newconvs": [{"id": "a", "title": "Talk"}], "join": {"a": [m["i"] for m in ms]}})
        self.assertIn("no report saved |", out)
        self.assertEqual(self.written(run), {})

    def test_bad_reports_stop_the_build_before_anything_moves(self):
        ms = day_msgs(0, 2, first="2026-11-12")
        run, spec = self.seeded(ms[:12], ms[12:])  # this run: #12-#19
        ok = ["Ana", [12]]
        for bad, why in (
            ("Ana", "a list of at most 8 bullets"),
            ([ok] * 9, "a list of at most 8 bullets"),
            ([["Ana", [5]]], r"#5 is not among the messages this build adds \(#12-#19\)"),
            ([["Ana", [12, 25]]], "#25 is not among"),
            ([["Ana", []]], "each bullet cites 1 to 10"),
            ([["Ana", list(range(12, 20)) * 2]], "each bullet cites 1 to 10"),
            ([["Ana", [True]]], "each bullet cites 1 to 10"),
            ([["Ana", 12]], "each bullet cites 1 to 10"),
            ([["  ", [12]]], r"each bullet is \[text, \[refs\]\]"),
            ([["Ana\nBen", [12]]], "one line of plain text"),
            ([[" ".join(["word"] * 26), [12]]], "over 25 words"),
            ([["é" * 151, [12]]], "over 300 bytes"),
        ):
            with self.subTest(bad=bad):
                before = self.e.state()
                with self.assertRaisesRegex(AssertionError, why):
                    self.e.build(run, dict(spec, report=bad))
                self.assertEqual(self.e.state(), before)
                self.assertFalse(os.path.exists(os.path.join(run, "out", "manifest.json")))
        out = self.e.build(run, dict(spec, report=[[" ".join(["word"] * 25), list(range(12, 20)) + [12]]]))
        self.assertIn("report: 2026-11-13", out)
        bullet = self.written(run)["d2026-11-13"][1]["runs"][0]["bullets"][0]
        self.assertEqual(bullet["refs"], list(range(12, 20)), "a number cited twice is kept once")

    def test_a_rebuild_of_the_same_messages_replaces_its_run(self):
        """After a refused or partly applied write: restore, query again, build again. The run isn't saved twice."""
        ms = day_msgs(0, 1, per=30, first="2026-11-13")
        run, spec = self.seeded(ms[:10], ms[10:20])
        self.e.build(run, dict(spec, report=[["First run", [10]]]))
        run2, spec2 = self.next_run(ms[20:], after=run)
        self.e.build(run2, dict(spec2, report=[["Second run", [20]]]))
        # its first batch landed, then a later write was refused: restore, query again (its document is there), rebuild
        quiet(catchup.restore, self.e.work)
        land_reports(run2, run2)
        self.e.build(run2, dict(spec2, report=[["Second run, corrected", [21]]]))
        runs = self.written(run2)["d2026-11-13"][1]["runs"]
        self.assertEqual(
            [(x["fromI"], x["toI"], [b["t"] for b in x["bullets"]]) for x in runs],
            [(10, 19, ["First run"]), (20, 29, ["Second run, corrected"])],
        )

    def test_other_fields_of_a_day_stay(self):
        """A later version (F29's day summary, say) may keep more in the day's document: a build leaves it alone."""
        listed = {"2026-11-13": {"day": "2026-11-13", "runs": [], "summary": {"final": False}, "dropped": 2}}
        e = {"at": "x", "fromI": 5, "toI": 6, "n": 2, "bullets": []}
        doc = catchup._report_docs({"2026-11-13": e}, listed)["reports/d2026-11-13"]
        self.assertEqual(doc, {"day": "2026-11-13", "runs": [e], "summary": {"final": False}, "dropped": 2})
        self.assertEqual(listed["2026-11-13"]["runs"], [], "the listing isn't changed")

    def test_a_day_keeps_its_newest_runs_within_the_caps(self):
        word = "tentpoles"
        full = [{"t": " ".join([word] * 25)[:300], "refs": list(range(k, k + 10))} for k in range(8)]
        big = lambda k: {"at": "2026-11-13T18:04:00Z", "fromI": k * 100, "toI": k * 100 + 99, "n": 100, "bullets": full}
        self.assertLess(catchup._size(big(99)), 3600, "a run at every cap")
        # 40 runs at every cap: the newest one in, the oldest out, and counted
        listed = {"2026-11-13": {"day": "2026-11-13", "runs": [big(k) for k in range(40)]}}
        doc = catchup._report_docs({"2026-11-13": big(40)}, listed)["reports/d2026-11-13"]
        self.assertLessEqual(catchup._size(doc), catchup.REPORT_DOC)
        self.assertEqual(doc["runs"][-1], big(40))
        self.assertEqual(len(doc["runs"]) + doc["dropped"], 41)
        self.assertEqual(doc["runs"][0]["fromI"], doc["dropped"] * 100, "the oldest left first")
        # small runs: 40 kept by count
        small = lambda k: {"at": "x", "fromI": k, "toI": k, "n": 1, "bullets": []}
        listed = {"2026-11-13": {"day": "2026-11-13", "runs": [small(k) for k in range(40)], "dropped": 3}}
        doc = catchup._report_docs({"2026-11-13": small(40)}, listed)["reports/d2026-11-13"]
        self.assertEqual((len(doc["runs"]), doc["dropped"], doc["runs"][0]["fromI"]), (40, 4, 1))
        self.assertLess(catchup.REPORT_DOC, catchup.DOC_LIMIT)

    def test_a_query_that_may_miss_the_day_is_refused(self):
        ms = day_msgs(0, 1, first="2026-11-13")
        run, spec = self.seeded(ms[:5], ms[5:])
        for k in range(5):  # the newest 5 reports, all after this run's day (they can't be, unless something's off)
            w(os.path.join(run, "reports", "d2026-11-%d.json" % (14 + k)), {"day": "2026-11-%d" % (14 + k), "runs": []})
        with self.assertRaisesRegex(AssertionError, r"query the reports collection again with limit 30 .*/\.limit"):
            self.e.build(run, dict(spec, report=[]))
        # F29 second review, finding 6: queried again with limit 30, the same 5 came back: that's all of them
        w(os.path.join(run, "reports", ".limit"), 30)
        self.assertIn("report: 2026-11-13 (new)", self.e.build(run, dict(spec, report=[])))
        catchup.restore(self.e.work)
        os.remove(os.path.join(run, "reports", ".limit"))
        os.remove(os.path.join(run, "reports", "d2026-11-18.json"))  # 4: the whole collection
        self.assertIn("report: 2026-11-13 (new)", self.e.build(run, dict(spec, report=[])))

    def test_reports_and_day_summaries_share_the_first_batch(self):
        ms = day_msgs(0, 3, first="2026-11-11")
        run, spec = self.seeded(ms[:15], ms[15:])
        os.makedirs(os.path.join(run, "daySummaries"))
        spec["daySummaries"] = {"2026-11-13": daysum(("Talk", [["Ana and Ben swapped notes", [22, 23]]]))}
        spec["report"] = [["Ben and Cy talked late", [17]], ["Dee said hi", [25]]]
        self.e.build(run, spec)
        man = r(os.path.join(run, "out", "manifest.json"))
        first = [(x["collection"], x["doc_id"]) for x in man["batches"][0]]
        self.assertEqual(
            first[:3], [("daySummaries", "d2026-11-13"), ("reports", "d2026-11-12"), ("reports", "d2026-11-13")], first
        )
        self.assertIn(("threading", "current"), [(x["collection"], x["doc_id"]) for x in man["batches"][-1]])


def read_page():
    with open(os.path.join(ROOT, "plugin", "skills", "refresh", "assets", "page.html"), encoding="utf-8") as fh:
        return fh.read()


class TestCaptions(unittest.TestCase):
    """R13: photo captions, written by Claude with the build (`captions`) or by `catchup.py captions` for older photos,
    stored one document per 500 messages and merged slot by slot so nothing else in a block is lost."""

    CAP = "green Ultra Monolith pack, side view, coyote straps, price tag $180"

    def setUp(self):
        self.t = tempfile.TemporaryDirectory()
        self.e = Env(self.t.name)

    def tearDown(self):
        self.t.cleanup()

    def seeded(self, old, new, listed=None):
        """old built in one conversation; a RUN importing new into it, with step 5's `list captions` (listed:
        {doc id: document}; {} = an empty collection; None = no folder)"""
        th = {
            "convs": [{"id": "a", "title": "Packs", "members": [m["i"] for m in old]}],
            "links": {},
            "to": old[-1]["i"],
        }
        self.e.seed(old, threading=th)
        run = self.e.run(new)
        if listed is not None:
            os.makedirs(os.path.join(run, "captions"), exist_ok=True)
            for k, v in listed.items():
                w(os.path.join(run, "captions", k + ".json"), v)
        return run, {"join": {"a": [m["i"] for m in new]}}

    def history(self, n=6):
        return [msg(i, ["Ana", "Ben"][i % 2], "text %d" % i, p="att%d" % i if i % 3 == 0 else None) for i in range(n)]

    def written(self, run):
        """{doc id: (pinned, document)} of the captions in the manifest (all in its first batch)"""
        man = r(os.path.join(run, "out", "manifest.json"))
        later = [x for bt in man["batches"][1:] for x in bt if x["collection"] == "captions"]
        self.assertEqual(later, [], "captions go in the first batch")
        return {
            x["doc_id"]: (x.get("pin", False), r(x["file_path"]))
            for x in man["batches"][0]
            if x["collection"] == "captions"
        }

    def test_a_build_writes_new_captions_to_their_block(self):
        old = self.history()
        new = [msg(6, "Ana", "My Ultra Monolith is up"), msg(7, "Ana", "", p="att7"), msg(8, "Ben", "", p="att8")]
        run, spec = self.seeded(old, new, listed={})
        spec["captions"] = {"7": {"0": "  " + self.CAP + "  ", "1": "back panel, frame sheet"}, "3": {"0": "a stove"}}
        out = self.e.build(run, spec)
        self.assertIn("3 captions (3 new, 0 replaced)", out)
        got = self.written(run)
        self.assertEqual(list(got), ["b0"])
        pinned, doc = got["b0"]
        self.assertFalse(pinned, "a new block is created, not pinned")
        self.assertEqual(
            doc, {"start": 0, "byK": {"3": {"0": "a stove"}, "7": {"0": self.CAP, "1": "back panel, frame sheet"}}}
        )
        self.assertNotIn(spec["captions"]["7"]["0"], json.dumps(doc), "stored trimmed")

    def test_merges_into_the_listed_block_and_keeps_the_rest(self):
        old = self.history()
        listed = {
            "b0": {"start": 0, "byK": {"0": {"0": "a tent"}, "3": {"0": "a stove", "1": "its case"}}},
            "b500": {"start": 500, "byK": {"512": {"0": "far away"}}},
        }
        run, spec = self.seeded(old, [msg(6, "Ana", "", p="att6")], listed=listed)
        spec["captions"] = {"6": {"0": self.CAP}, "3": {"1": "its blue case"}}
        out = self.e.build(run, spec)
        self.assertIn("2 captions (1 new, 1 replaced)", out)
        got = self.written(run)
        self.assertEqual(list(got), ["b0"], "a block nothing changed isn't written")
        pinned, doc = got["b0"]
        self.assertTrue(pinned, "the listed block is pinned with step 5's version")
        self.assertEqual(
            doc["byK"],
            {"0": {"0": "a tent"}, "3": {"0": "a stove", "1": "its blue case"}, "6": {"0": self.CAP}},
            "every other caption, and the other slot of #3, stay",
        )

    def test_blocks_of_500_messages(self):
        sl = catchup._caption_docs({3: {0: "x"}, 499: {0: "y"}, 500: {2: "z"}, 1234: {0: "w"}}, {})[0]
        self.assertEqual(sorted(sl), ["captions/b0", "captions/b1000", "captions/b500"])
        self.assertEqual(sl["captions/b500"], {"start": 500, "byK": {"500": {"2": "z"}}})
        self.assertEqual(sorted(sl["captions/b0"]["byK"]), ["3", "499"])

    def test_bad_captions_are_refused_before_anything_is_written(self):
        old = self.history()
        cases = [
            ({"6": "just a string"}, "one entry per photo slot"),
            ({"6": {}}, "one entry per photo slot"),
            ({"x6": {"0": "a"}}, "not a message number"),
            ({"06": {"0": "a"}}, "not a message number"),
            ({"6": {"a": "b"}}, "not a photo slot"),
            ({"6": {"100": "b"}}, "not a photo slot"),
            ({"6": {"0": ""}}, "non-empty string"),
            ({"6": {"0": "   "}}, "non-empty string"),
            ({"6": {"0": 5}}, "non-empty string"),
            ({"6": {"0": "two\nlines"}}, "one line"),
            ({"6": {"0": "x" * 201}}, "over 200"),
            ({"99": {"0": "a"}}, "no stored message"),
            ({"1": {"0": "a"}}, "has no photo"),
            ([["6", "a"]], "message number, photo slot"),
        ]
        for c, pat in cases:
            with self.subTest(c=c):
                t = tempfile.TemporaryDirectory()
                e = Env(t.name)
                th = {"convs": [{"id": "a", "title": "P", "members": list(range(6))}], "links": {}, "to": 5}
                e.seed(old, threading=th)
                run = e.run([msg(6, "Ana", "", p="att6")])
                os.makedirs(os.path.join(run, "captions"))
                with self.assertRaisesRegex(AssertionError, re.escape(pat)):
                    e.build(run, {"join": {"a": [6]}, "captions": c})
                self.assertEqual(e.state()["base"], 5, "WORK didn't move")
                self.assertFalse(os.path.exists(os.path.join(run, "out", "manifest.json")))
                t.cleanup()
        self.assertTrue(catchup._caption_entries({"6": {"0": "x" * 200}}, lambda i, k: None), "200 is fine")

    def test_a_caption_needs_the_listing(self):
        old = self.history()
        run, spec = self.seeded(old, [msg(6, "Ana", "", p="att6")], listed=None)
        spec["captions"] = {"6": {"0": self.CAP}}
        with self.assertRaisesRegex(AssertionError, "no captions/ folder: list the captions collection"):
            self.e.build(run, spec)
        # without captions the folder isn't needed, and nothing is written for them
        out = self.e.build(run, {"join": {"a": [6]}})
        self.assertIn("0 captions", out)
        self.assertEqual(self.written(run), {})

    def test_a_caption_on_an_older_stored_message(self):
        old = self.history()
        run, spec = self.seeded(old, [msg(6, "Ben", "ok")], listed={})
        spec["captions"] = {"0": {"0": "an older photo, stored by this run's backfill"}}
        self.e.build(run, spec)
        self.assertIn("0", self.written(run)["b0"][1]["byK"])

    # catchup.py captions: the backfill for photos stored before captions

    def backfill_run(self, photos, captions=None):
        old = self.history(12)
        th = {
            "convs": [{"id": "a", "title": "Packs", "members": list(range(12))}],
            "links": {"4": [3, "r"]},
            "to": 11,
        }
        self.e.seed(old, threading=th)
        run = os.path.join(self.t.name, "bf")
        shutil.rmtree(run, ignore_errors=True)
        for k, v in photos.items():
            w(os.path.join(run, "photos", k + ".json"), v)
        os.makedirs(os.path.join(run, "captions"), exist_ok=True)
        for k, v in (captions or {}).items():
            w(os.path.join(run, "captions", k + ".json"), v)
        return run

    def cmd(self, run, spec=None, most=catchup.CAPTION_BATCH):
        p = None
        if spec is not None:
            p = os.path.join(self.t.name, "capspec.json")
            w(p, spec)
        return quiet(catchup.captions_cmd, self.e.work, run, p, most)

    PHOTOS = {
        "b0": {
            "start": 0,
            "byK": {
                "0": {"0": "/_blob/a0"},
                "3": {"0": None, "1": "/_blob/a3"},
                "6": {"0": "/_blob/pk1#4"},
                "9": {"0": {"e": "too_large"}, "1": "/_blob/pk1#5"},
            },
            "pv": {"6": {"0": "/_blob/pv1#4"}},
        },
        "index": {"byI": {"1": ["/_blob/old1"]}, "byK": {}},
    }

    def test_lists_photos_without_a_caption_oldest_first(self):
        run = self.backfill_run(self.PHOTOS, {"b0": {"start": 0, "byK": {"0": {"0": "a tent"}}}})
        out = self.cmd(run)
        self.assertIn("captions todo: 4 of 4 stored photos without a caption, oldest first (#1 to #9)", out)
        rows = r(os.path.join(run, "out", "captions-todo.json"))
        self.assertEqual(
            rows,
            [
                {"i": 1, "k": 0, "asset": "old1"},
                {"i": 3, "k": 1, "asset": "a3"},
                {"i": 6, "k": 0, "pack": "pk1", "n": 4, "preview": "pv1", "pn": 4},
                {"i": 9, "k": 1, "pack": "pk1", "n": 5},
            ],
            "owed and given-up slots, and #0's captioned photo, are left out",
        )
        with open(os.path.join(run, "out", "captions-todo.txt"), encoding="utf-8") as fh:
            txt = fh.read()
        self.assertIn("#6/0: preview pv1 item 4\n", txt)
        self.assertIn("#9/1: pack pk1 item 5 (no preview)\n", txt)
        self.assertIn('  in "Packs"', txt)
        self.assertIn("  * #3 ", txt, "the photo's own message is marked")
        self.assertIn("    #4 ", txt, "with the messages around it")
        # --max: a smaller batch
        self.assertIn("2 of 4", self.cmd(run, most=2))
        self.assertEqual(len(r(os.path.join(run, "out", "captions-todo.json"))), 2)

    def test_writes_a_batch_and_resumes_where_it_stopped(self):
        run = self.backfill_run(self.PHOTOS, {"b0": {"start": 0, "byK": {"0": {"0": "a tent"}}}})
        out = self.cmd(run, {"captions": {"1": {"0": "a red stove"}, "3": {"1": self.CAP}}})
        self.assertIn("captions ok: 2 captions (2 new, 0 replaced); 2 stored photos still without one", out)
        man = r(os.path.join(run, "out", "manifest.json"))
        self.assertEqual(len(man["batches"]), 1)
        (e,) = man["batches"][0]
        self.assertEqual((e["collection"], e["doc_id"], e["op"], e.get("pin")), ("captions", "b0", "set", True))
        self.assertEqual(
            r(e["file_path"])["byK"], {"0": {"0": "a tent"}, "1": {"0": "a red stove"}, "3": {"1": self.CAP}}
        )
        self.assertEqual(self.e.state()["base"], 11, "WORK doesn't move")
        # once it lands, the next listing starts after them
        shutil.copy(e["file_path"], os.path.join(run, "captions", "b0.json"))
        self.assertIn("captions todo: 2 of 2 stored photos without a caption, oldest first (#6 to #9)", self.cmd(run))

    def test_backfill_refuses_slots_that_hold_no_stored_photo(self):
        run = self.backfill_run(self.PHOTOS)
        for c in ({"3": {"0": "owed"}}, {"9": {"0": "given up"}}, {"2": {"0": "no photo"}}, {"3": {"2": "no slot"}}):
            with self.subTest(c=c):
                with self.assertRaisesRegex(AssertionError, "no stored photo in that slot"):
                    self.cmd(run, {"captions": c})
        with self.assertRaisesRegex(AssertionError, 'takes only "captions"'):
            self.cmd(run, {"captions": {"1": {"0": "x"}}, "join": {}})

    def test_nothing_left(self):
        run = self.backfill_run({"b0": {"start": 0, "byK": {"0": {"0": "/_blob/a0"}}}})
        self.cmd(run, {"captions": {"0": {"0": "a tent"}}})
        shutil.copy(os.path.join(run, "out", "captions", "b0.json"), os.path.join(run, "captions", "b0.json"))
        self.assertIn("every stored photo has a caption: done", self.cmd(run))

    def test_cli(self):
        import subprocess

        run = self.backfill_run(self.PHOTOS)
        py = os.path.join(ROOT, "plugin", "skills", "refresh", "scripts", "catchup.py")
        p = subprocess.run(
            [sys.executable, py, "captions", self.e.work, run, "--max=1"], capture_output=True, text=True
        )
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("captions todo: 1 of 5 stored photos without a caption, oldest first (#0 to #0)", p.stdout)


class TestHelperCheck(unittest.TestCase):
    """B138 (#269, #274): `catchup.py helper-check V` says whether a run uses the installed helper or injects the copy
    the skill ships. Older installed (or none): inject, with the one line the run report shows."""

    def shipped(self):
        with open(os.path.join(ROOT, "plugin", "skills", "refresh", "assets", "helper.user.js"), encoding="utf-8") as f:
            return re.search(r"@version\s+(\S+)", f.read()).group(1)

    def check(self, installed):
        return json.loads(quiet(catchup.helper_check, installed))

    def older(self):
        """A version below the shipped one, with one-digit minors (5.8 -> 5.2, 5.0 -> 4.9)."""
        a, b = (int(x) for x in self.shipped().split("."))
        return "%d.%d" % (a, b - 6) if b >= 6 else "%d.%d" % (a - 1, b + 3)

    def test_an_older_installed_helper_is_replaced_by_the_shipped_one_for_the_run(self):
        hv = self.shipped()
        for old in (self.older(), "5.2", "2.4", "1.5"):
            out = self.check(old)
            self.assertEqual(out["action"], "inject", old)
            self.assertEqual(out["installed"], old)
            self.assertEqual(out["shipped"], hv)
            self.assertEqual(out["line"], "injected helper %s over installed %s" % (hv, old))

    def test_the_same_or_a_newer_installed_helper_is_used_as_is(self):
        hv = self.shipped()
        a, b = (int(x) for x in hv.split("."))
        for same_or_newer in (hv, "%d.%d" % (a, b + 1), "%d.0" % (a + 1), "9.9"):
            out = self.check(same_or_newer)
            self.assertEqual(out["action"], "use", same_or_newer)
            self.assertEqual(out["installed"], same_or_newer)
            self.assertNotIn("line", out)

    def test_versions_compare_number_by_number_never_as_decimals_or_strings(self):
        hv = self.shipped()
        a, b = (int(x) for x in hv.split("."))
        # 5.10 is newer than 5.8 by number (it read as equal to 5.1 as a decimal, and older as a string)
        self.assertEqual(self.check("%d.10" % a)["action"], "use")
        self.assertEqual(self.check("%d.1" % a)["action"], "inject")
        # 10.0 is newer than 9.9 (a string compare says older)
        self.assertEqual(catchup._older("9.9", "10.0"), True)
        self.assertEqual(catchup._older("10.0", "9.9"), False)
        self.assertEqual(catchup._older("5.10", "5.8"), False)
        self.assertEqual(catchup._older("5.8", "5.10"), True)

    def test_no_helper_installed_injects_and_says_none_was_installed(self):
        hv = self.shipped()
        for none in ("none", "", "null", "undefined"):
            out = self.check(none)
            self.assertEqual(out["action"], "inject", none)
            self.assertEqual(out["installed"], "none")
            self.assertEqual(out["line"], "injected helper %s (none installed)" % hv)

    def test_a_version_it_cannot_read_is_replaced_not_trusted(self):
        hv = self.shipped()
        for odd in ("five", "5", "5.x", "5.8-beta"):
            out = self.check(odd)
            self.assertEqual(out["action"], "inject", odd)
            self.assertEqual(out["line"], "injected helper %s over installed %s (version unreadable)" % (hv, odd))

    def test_cli(self):
        import subprocess

        py = os.path.join(ROOT, "plugin", "skills", "refresh", "scripts", "catchup.py")
        p = subprocess.run([sys.executable, py, "helper-check", "5.2"], capture_output=True, text=True)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(json.loads(p.stdout)["line"], "injected helper %s over installed 5.2" % self.shipped())
        p = subprocess.run([sys.executable, py, "helper-check"], capture_output=True, text=True)
        self.assertEqual(p.returncode, 1)
        self.assertIn("helper-check", p.stderr)


class TestCli(unittest.TestCase):
    def test_usage_on_unknown_command(self):
        import subprocess

        p = subprocess.run(
            [sys.executable, os.path.join(ROOT, "plugin", "skills", "refresh", "scripts", "catchup.py"), "nope"],
            capture_output=True,
            text=True,
        )
        self.assertEqual(p.returncode, 1)
        self.assertIn("catchup.py bootstrap WORK DBDIR", p.stderr)


def as_chat(d, key):
    """An out_dir as ArtifactData fills it for an added chat (F1): its collections under their own names (cam_chunks/),
    and its meta/chat-<key>.json, which carries its key."""
    for c in ("chunks", "threading", "summary", "daySummaries", "reports", "photos", "captions"):
        if os.path.isdir(os.path.join(d, c)):
            os.rename(os.path.join(d, c), os.path.join(d, key + "_" + c))
    mp = os.path.join(d, "meta", "chat.json")
    if os.path.exists(mp):
        w(os.path.join(d, "meta", "chat-%s.json" % key), dict(r(mp), key=key))
        os.remove(mp)
    return d


@contextlib.contextmanager
def on_chat(key):
    catchup.set_chat(key)
    try:
        yield
    finally:
        catchup.set_chat(None)


def chats_out(*a):
    return json.loads(quiet(catchup.chats_cmd, *a))


DEV = "6c1d2e3f-4a5b-4c6d-8e7f-90a1b2c3d4e5"
WHEN = r"(Mon|Tue|Wed|Thu|Fri|Sat|Sun) [A-Z][a-z]{2} \d{1,2}, \d{1,2}:\d{2} [AP]M"


class TestVersionsCmd(unittest.TestCase):
    """v1.35.1: `catchup.py versions` prints what the skill ships, for meta/chat.versions (refreshes had kept writing a
    stale helper version by hand)."""

    def test_prints_page_and_helper_from_the_skills_files(self):
        sk = os.path.join(ROOT, "plugin", "skills", "refresh", "assets")
        with open(os.path.join(sk, "page.html"), encoding="utf-8") as f:
            page = re.search(r'const PAGE_VERSION\s*=\s*"([^"]+)"', f.read()).group(1)
        with open(os.path.join(sk, "helper.user.js"), encoding="utf-8") as f:
            helper = re.search(r"@version\s+(\S+)", f.read()).group(1)
        self.assertEqual(json.loads(quiet(catchup.versions_cmd)), {"page": page, "helper": helper})
        # B54: with the chat's zone, the ready-made step 7 fields: lastRefresh in the page's display form, and
        # versions.refresh exactly the same string; #200: coverage and this Chrome's browsers entry with them
        out = json.loads(quiet(catchup.versions_cmd, "America/New_York", 3, DEV, "5.1"))
        self.assertEqual(sorted(out), ["meta/chat"])
        mc = out["meta/chat"]
        self.assertEqual(sorted(mc), ["coverage", "lastRefresh", "versions"])
        self.assertEqual(sorted(mc["versions"]), ["browsers", "helper", "page", "refresh"])
        self.assertEqual((mc["versions"]["page"], mc["versions"]["helper"]), (page, helper))
        self.assertEqual(mc["versions"]["refresh"], mc["lastRefresh"])
        self.assertRegex(mc["lastRefresh"], "^" + WHEN + "$")
        self.assertEqual(mc["coverage"], "Refreshed %s: 3 new messages." % mc["lastRefresh"])
        self.assertEqual(sorted(mc["versions"]["browsers"]), [DEV])
        entry = mc["versions"]["browsers"][DEV]
        self.assertEqual(entry["helper"], "5.1")
        self.assertRegex(entry["at"], r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$")
        self.assertEqual(catchup.TZ, "America/Los_Angeles", "the chat's zone for other commands is untouched")

    def versions(self, *a, chat=None, **kw):
        catchup.set_chat(chat)
        try:
            return json.loads(quiet(lambda: catchup.versions_cmd("America/Los_Angeles", *a, **kw)))
        finally:
            catchup.set_chat(None)

    def test_every_coverage_starts_with_the_runs_date_and_time(self):
        """#200: every coverage line catchup.py prints starts "Refreshed <date>, <time>:" with the run's own lastRefresh,
        for every path: the first chat, an added chat and a group, with new messages or nothing new."""
        cases = {
            ("first chat", 0): (self.versions(0, DEV, "5.4"), "meta/chat", "nothing new."),
            ("first chat", 1): (self.versions(1, DEV, "5.4"), "meta/chat", "1 new message."),
            ("first chat", 12): (self.versions(12, DEV, "5.4"), "meta/chat", "12 new messages."),
            ("added chat", 0): (self.versions(0, DEV, "5.4", chat="cam"), "meta/chat-cam", "nothing new."),
            ("added chat", 7): (self.versions(7, DEV, "5.4", chat="cam"), "meta/chat-cam", "7 new messages."),
            ("group", "0/0"): (
                self.versions(None, DEV, "5.4", posts=0, comments=0, chat="grp"),
                "meta/chat-grp",
                "nothing new.",
            ),
            ("group", "1/0"): (
                self.versions(None, DEV, "5.4", posts=1, comments=0, chat="grp"),
                "meta/chat-grp",
                "1 new post.",
            ),
            ("group", "0/1"): (
                self.versions(None, DEV, "5.4", posts=0, comments=1, chat="grp"),
                "meta/chat-grp",
                "1 new comment.",
            ),
            ("group", "2/5"): (
                self.versions(None, DEV, "5.4", posts=2, comments=5, chat="grp"),
                "meta/chat-grp",
                "2 new posts and 5 new comments.",
            ),
        }
        for case, (out, doc, brought) in cases.items():
            cov = out[doc]["coverage"]
            self.assertRegex(cov, r"^Refreshed " + WHEN + ": ", case)
            self.assertEqual(cov, "Refreshed %s: %s" % (out[doc]["lastRefresh"], brought), case)
        for added in (0, 1, 2, 99):
            line = catchup.coverage_line("Wed Dec 2, 1:58 PM", added)
            self.assertTrue(line.startswith("Refreshed Wed Dec 2, 1:58 PM: "), line)
            self.assertTrue(line.endswith("."), line)

    def test_an_added_chat_or_group_writes_its_record_and_meta_chat_versions(self):
        """#200: the run on an added chat or a group gets two updates, its own record {lastRefresh, coverage} and
        meta/chat {versions} without refresh (the first chat's copy of meta/chat.lastRefresh), so every run moves its
        Chrome's browsers entry."""
        for kw in ({"chat": "cam"}, {"chat": "grp", "posts": 0, "comments": 2}):
            out = self.versions(None if "posts" in kw else 0, DEV, "5.4", **kw)
            key = "meta/chat-" + kw["chat"]
            self.assertEqual(list(out), [key, "meta/chat"])
            self.assertEqual(sorted(out[key]), ["coverage", "lastRefresh"])
            self.assertEqual(list(out["meta/chat"]), ["versions"])
            self.assertEqual(sorted(out["meta/chat"]["versions"]), ["browsers", "helper", "page"])
            self.assertEqual(out["meta/chat"]["versions"]["browsers"][DEV]["helper"], "5.4")

    def test_with_tz_it_needs_the_runs_counts_and_chrome(self):
        """A run can't get the record without saying what it brought and which Chrome ran it."""
        bad = (
            ((None, DEV, "5.4"), {}),  # no --added
            ((0, None, "5.4"), {}),  # no --chrome
            ((0, DEV, None), {}),  # no --helper
            ((None, DEV, "5.4"), {"posts": 1, "comments": 0}),  # a group's counts on the first chat
            ((0, DEV, "5.4"), {"posts": 1, "comments": 0, "chat": "grp"}),  # both kinds of count
        )
        for a, kw in bad:
            with self.assertRaises(SystemExit, msg=(a, kw)) as e:
                self.versions(*a, **kw)
            self.assertIn("needs --added=N", str(e.exception))

    def test_the_cli(self):
        """The command as a run types it: an added chat's nothing-new run, a group's, and bad counts refused."""
        import subprocess

        cmd = [sys.executable, os.path.join(ROOT, "plugin", "skills", "refresh", "scripts", "catchup.py"), "versions"]
        cmd += ["America/Los_Angeles", "--chrome=" + DEV, "--helper=none"]
        out = json.loads(
            subprocess.run(cmd + ["--added=0", "--chat=cam"], capture_output=True, text=True, check=True).stdout
        )
        self.assertEqual(list(out), ["meta/chat-cam", "meta/chat"])
        self.assertRegex(out["meta/chat-cam"]["coverage"], r"^Refreshed " + WHEN + r": nothing new\.$")
        self.assertEqual(out["meta/chat"]["versions"]["browsers"][DEV]["helper"], "none")
        grp = subprocess.run(cmd + ["--posts=2", "--comments=0", "--chat=grp"], capture_output=True, text=True)
        self.assertRegex(json.loads(grp.stdout)["meta/chat-grp"]["coverage"], r": 2 new posts\.$")
        for bad in (["--added=x"], ["--added=-1"], []):
            self.assertNotEqual(subprocess.run(cmd + bad, capture_output=True, text=True).returncode, 0, bad)

    def test_missing_assets_exit_with_a_message(self):
        """PR #61 review 7: a copy of catchup.py without the skill's assets beside it says so (no bare assert)."""
        d = tempfile.mkdtemp()
        os.makedirs(os.path.join(d, "scripts"))
        old = catchup.__file__
        catchup.__file__ = os.path.join(d, "scripts", "catchup.py")
        try:
            with self.assertRaises(SystemExit) as e:
                quiet(catchup.versions_cmd)
        finally:
            catchup.__file__ = old
            shutil.rmtree(d)
        self.assertRegex(str(e.exception), r"^catchup\.py versions: PAGE_VERSION or the helper's @version not found")

    def test_database_md_says_to_copy_them_from_it(self):
        with open(
            os.path.join(ROOT, "plugin", "skills", "refresh", "references", "database.md"), encoding="utf-8"
        ) as f:
            db = f.read()
        self.assertIn("copy both from `python3 catchup.py versions`", db)


class TestChats(unittest.TestCase):
    """F1 stage A: several chats on one page. An added chat's documents live under its key (cam_chunks, meta/chat-cam),
    catchup.py --chat=KEY reads and writes only those, a WORK belongs to one chat, and the page's first chat keeps its
    names, so a one-chat page and an older skill work as before."""

    def setUp(self):
        self.t = tempfile.TemporaryDirectory()
        self.e = Env(self.t.name)
        catchup.NOW = utc("2026-11-13T18:04:00")
        catchup.TZ = "America/Los_Angeles"

    def tearDown(self):
        catchup.NOW = None
        catchup.TZ = "America/Los_Angeles"
        catchup.set_chat(None)
        self.t.cleanup()

    def world(self, key="cam"):
        """A chat's history built through #23 in one conversation and a RUN importing #24-#29, as an added chat's out_dirs
        hold them (key None: the page's first chat)."""
        ms = day_msgs(0, 3, first="2026-11-11")
        old, new = ms[:24], ms[24:]
        th = {"convs": [{"id": "a", "title": "Talk", "members": [m["i"] for m in old]}], "links": {}, "to": 23}
        sm = {"version": 2, "convs": [{"id": "a", "tag": "", "synopsis": [], "outcome": "", "key": []}]}
        sm.update({"open": [], "answered": [], "deals": [], "mentions": [], "toI": 23})
        self.e.seed(old, threading=th, summary=sm)
        db = os.path.join(self.t.name, "db")
        if key:
            as_chat(db, key)
            shutil.rmtree(self.e.work)
            with on_chat(key):
                quiet(catchup.bootstrap, self.e.work, db)
        run = self.e.run(new)
        os.makedirs(os.path.join(run, "reports"))
        os.makedirs(os.path.join(run, "daySummaries"))
        if key:
            as_chat(run, key)
        return run, {"join": {"a": [m["i"] for m in new]}}

    def manifest_colls(self, run):
        man = r(os.path.join(run, "out", "manifest.json"))
        return {x["collection"] for bt in man["batches"] for x in bt} | {
            x["collection"] for g in man["cleanup"] for x in g
        }

    def test_DM2_RF11_RF12_an_added_chats_build_writes_only_its_collections(self):
        run, spec = self.world("cam")
        spec["report"] = [["Ana asked about the stove", [24]]]
        spec["daySummaries"] = {"2026-11-13": daysum(("Today", [["Ana asked about the stove", [24, 29]]]))}
        with on_chat("cam"):
            self.e.build(run, spec)
        colls = self.manifest_colls(run)
        self.assertTrue({"cam_threading", "cam_summary", "cam_reports", "cam_daySummaries"} <= colls, colls)
        self.assertTrue(all(c.startswith("cam_") for c in colls), colls)
        self.assertEqual(self.e.state()["chat"], "cam")

    def test_DM2_a_run_for_another_chat_is_refused(self):
        run, spec = self.world("cam")
        mp = os.path.join(run, "meta", "chat-cam.json")
        w(mp, dict(r(mp), key="book"))
        with on_chat("cam"), self.assertRaisesRegex(AssertionError, "RUN's meta/chat is for chat book, not chat cam"):
            self.e.build(run, spec)

    def test_DM3_a_WORK_belongs_to_one_chat(self):
        run, spec = self.world("cam")
        with (
            on_chat("book"),
            self.assertRaisesRegex(AssertionError, "WORK is for chat cam, not chat book: use a separate"),
        ):
            self.e.build(run, spec)
        with self.assertRaisesRegex(AssertionError, "WORK is for chat cam, not the page's first chat"):
            self.e.build(run, spec)
        self.assertFalse(os.path.exists(os.path.join(run, "out", "manifest.json")), "nothing to write")

    def test_DM8_an_added_chats_documents_keep_todays_limits(self):
        run, spec = self.world("cam")
        spec["report"] = []
        with on_chat("cam"):
            self.e.build(run, spec)
        man = r(os.path.join(run, "out", "manifest.json"))
        self.assertTrue(man["sizes"] and max(man["sizes"].values()) <= 240 * 1024, man["sizes"])

    def test_CMP1_the_first_chat_and_an_older_skill_never_touch_another_chats_collections(self):
        run, spec = self.world(None)
        spec["report"] = []
        db = os.path.join(self.t.name, "db")
        w(os.path.join(db, "cam_chunks", "c0000.json"), {"start": 0, "msgs": [msg(0, "Ana", "another chat")]})
        w(os.path.join(run, "cam_chunks", "c0000.json"), {"start": 0, "msgs": [msg(0, "Ana", "another chat")]})
        self.e.build(run, spec)
        colls = self.manifest_colls(run)
        self.assertTrue(colls and not any("_" in c for c in colls), colls)
        self.assertNotIn("chat", self.e.state(), "a first chat's WORK is as before")

    def test_MIG_the_upgrade_is_one_write_of_meta_chat_chats_and_runs_once(self):
        meta = {"thread": "4242", "threadName": "Gear Chat", "shortName": "Gear", "lastI": 5, "outboxAuto": False}
        mp = os.path.join(self.t.name, "chat.json")
        w(mp, meta)
        up = chats_out(mp)
        self.assertEqual(
            up,
            {
                "chats": {
                    "gear": {
                        "name": "Gear Chat",
                        "tag": "Gear",
                        "color": 1,
                        "order": 0,
                        "state": "active",
                        "home": True,
                    }
                }
            },
        )
        # MIG2: pinned to the version read; refused if the page wrote meta/chat in between, and safe to retry
        db = FakeDB()
        db.put("meta/chat", meta)
        v = db.ver["meta/chat"]
        db.put("meta/chat", dict(meta, lastI=6))  # the page imported meanwhile
        write = lambda ver: db.batch(
            [{"op": "update", "collection": "meta", "doc_id": "chat", "data": up, "if_version": ver}]
        )
        with self.assertRaises(Refused):
            write(v)
        self.assertNotIn("chats", db.docs["meta/chat"])
        w(mp, db.docs["meta/chat"])
        up = chats_out(mp)
        write(db.ver["meta/chat"])
        self.assertEqual(list(db.docs["meta/chat"]["chats"]), ["gear"])
        self.assertEqual(db.docs["meta/chat"]["lastI"], 6, "the page's import is kept")
        # MIG3: the second run writes nothing
        w(mp, db.docs["meta/chat"])
        self.assertEqual(chats_out(mp), {})

    def test_chat_info_and_the_seed_for_a_pending_chat(self):
        meta = {"thread": "4242", "threadName": "Gear Chat", "shortName": "Gear", "outboxAuto": True}
        meta["chats"] = {
            "gear": {"name": "Gear Chat", "tag": "Gear", "home": True, "state": "active"},
            "book": {"name": "Book Club", "tag": "Book", "state": "pending", "thread": "777"},
        }
        meta["chats"]["book"]["url"] = "https://www.facebook.com/messages/t/777"
        meta["chats"]["book"]["start"] = 1000
        mp = os.path.join(self.t.name, "chat.json")
        w(mp, meta)
        g = chats_out(mp, "gear")
        self.assertEqual(
            (g["chatArg"], g["meta"], g["lastImport"], g["collections"]["chunks"]),
            ("", "meta/chat", "refresh/lastImport", "chunks"),
        )
        t = chats_out(mp, "book")
        self.assertEqual(
            (t["chatArg"], t["meta"], t["lastImport"]), ("--chat=book", "meta/chat-book", "refresh/lastImport-book")
        )
        self.assertTrue(all(v == "book_" + k for k, v in t["collections"].items()), t["collections"])
        self.assertEqual(
            {k: t["seed"][k] for k in ("key", "thread", "chatUrl", "firstCount", "lastI", "chunkSize")},
            {
                "key": "book",
                "thread": "777",
                "chatUrl": meta["chats"]["book"]["url"],
                "firstCount": 1000,
                "lastI": -1,
                "chunkSize": 82,
            },
        )
        self.assertNotIn("firstDays", t["seed"])
        self.assertNotIn("seed", g)
        # F34: a chat added on page 4.6 or later asks for days: the seed carries them, with a message cap
        del meta["chats"]["book"]["start"]
        meta["chats"]["book"]["days"] = 3
        w(mp, meta)
        t = chats_out(mp, "book")
        self.assertEqual((t["seed"]["firstDays"], t["seed"]["firstCount"]), (3, catchup.FIRST_DAYS_CAP))
        with self.assertRaisesRegex(AssertionError, "no chat 'cam'"):
            chats_out(mp, "cam")
        self.assertIsNone(catchup.CHAT, "chats leaves no chat set")

    def test_OB4_replies_go_out_by_the_chats_own_setting_else_the_page_default(self):
        for page in (True, False):
            for own, want in ((None, page), (True, True), (False, False)):
                meta = {
                    "shortName": "Gear",
                    "outboxAuto": page,
                    "chats": {"book": {"name": "Book Club", "tag": "Book"}},
                }
                if own is not None:
                    meta["chats"]["book"]["auto"] = own
                self.assertIs(catchup.auto_for(meta, "book"), want, (page, own))
                self.assertIs(catchup.auto_for(meta, "gear"), page, "the first chat with no setting of its own")

    def test_SET10_keys_and_tags_follow_the_same_rules_as_the_page(self):
        with open(os.path.join(ROOT, "plugin", "skills", "refresh", "assets", "page.html"), encoding="utf-8") as fh:
            src = fh.read()
        fns = [re.search(r"  const %s = [\s\S]*?;\n" % n, src).group(0) for n in ("TAG_MAX", "keyFrom", "tagFrom")]
        names = ["Book Club", "Camera Club", "  Gear  Chat ", "Ünïcode Ça", "", "12345678 x", "Book-Swap!"]
        js = "".join(fns) + "console.log(JSON.stringify(%s.map(s => [keyFrom(s), tagFrom(s)])))" % json.dumps(names)
        import subprocess

        got = json.loads(subprocess.run(["node", "-e", js], capture_output=True, text=True, check=True).stdout)
        self.assertEqual(got, [[catchup.key_from(s), catchup.tag_from(s)] for s in names])


def plan_out(meta, skipped, done=(), started=None, d=None, stop=False, scheduled=False, failed=()):
    """`catchup.py run-plan` on meta/chat and refresh/skipped, as a run calls it before each chat (catchup.NOW is the
    clock; scheduled: --scheduled; failed: --failed)."""
    w(os.path.join(d, "chat.json"), meta)
    w(os.path.join(d, "skipped.json"), skipped)
    args = (os.path.join(d, "chat.json"), os.path.join(d, "skipped.json"), done, started, stop, scheduled, failed)
    return json.loads(quiet(catchup.run_plan_cmd, *args))


def bare(doc):
    """a refresh/skipped write without `last` (when each chat was last refreshed by a run: TestRunPlan's How often
    cases)"""
    return {k: v for k, v in (doc or {}).items() if k != "last"}


class TestRunPlan(unittest.TestCase):
    """F1 stage B: one scheduled run refreshes every chat, one after another (one Messenger tab), under the one lock.
    `catchup.py run-plan` says which chat is next: the first chat, then the chats the last run left (`refresh/skipped`,
    in the order they were left), then the other active chats by `order`, then pending chats; paused, hidden and
    deleted ones never. Between chats of a scheduled run (--scheduled) it checks the time: from 15 minutes on, no new
    chat starts and the rest are written to `refresh/skipped` for the next run (a document only a run's end writes, so
    the lock's writes never lose it). A run the user asked for has no limit: it refreshes every chat to the end. These
    cases simulate whole runs on a fake clock (catchup.NOW), as Claude calls the command."""

    T0 = "2026-11-23T17:00:00"

    def setUp(self):
        self.t = tempfile.TemporaryDirectory()
        self.meta = {"thread": "4242", "threadName": "Trail Crew", "shortName": "Trail"}
        self.meta["chats"] = {
            "trail": {"name": "Trail Crew", "tag": "Trail", "home": True, "state": "active", "order": 0},
            "cam": {"name": "Camera Club", "tag": "Cam", "state": "active", "order": 2},
            "book": {"name": "Book Club", "tag": "Book", "state": "active", "order": 1},
            "chess": {"name": "Chess Club", "tag": "Chess", "state": "pending", "order": 3},
            "hike": {"name": "Hike Club", "tag": "Hike", "state": "paused", "order": 4},
            "old": {"name": "Old Club", "tag": "Old", "state": "hidden", "order": 5},
            "gone": {"name": "Gone Club", "tag": "Gone", "state": "deleted", "order": 6},
        }

    def tearDown(self):
        catchup.NOW = None
        self.t.cleanup()

    def at(self, minutes):
        catchup.NOW = utc(self.T0) + catchup.datetime.timedelta(minutes=minutes)
        return catchup._now_iso()

    def plan(self, skipped, done=(), started=None, stop=False, scheduled=True, failed=()):
        return plan_out(self.meta, skipped, done, started, self.t.name, stop, scheduled, failed)

    def run_all(self, skipped, ends, scheduled=True, t=0):
        """One run (scheduled unless told otherwise) starting at minute t: the plan before each chat; chat n ends at
        minute ends[n]. Returns the chats refreshed and the last plan (its skippedDoc is what the run's end writes to
        refresh/skipped)."""
        self.at(t)
        p = self.plan(skipped, scheduled=scheduled)
        start, done = p["runAt"], []
        for end in ends:
            if not p["next"]:
                break
            done.append(p["next"])
            self.at(end)
            p = self.plan(skipped, done, start, scheduled=scheduled)
        return done, p

    def test_order_first_chat_then_by_order_pending_last_never_paused_hidden_or_deleted(self):
        start = self.at(0)
        p = self.plan({})
        self.assertEqual(p["order"], ["trail", "book", "cam", "chess"])
        self.assertEqual((p["next"], p["chatArg"], p["pending"], p["runAt"]), ("trail", "", False, start))
        lock = {"state": "running", "startedAt": start, "step": "scan", "by": "refresh trail"}
        # F52: the lock also says which run it is and the chat's place among the chats due ("chat 1 of 4")
        self.assertEqual(p["status"], dict(lock, run=start, i=1, of=4))
        self.assertEqual((p["skipped"], p["skippedDoc"]), ([], None))

    def test_a_facebook_group_is_planned_like_a_chat_and_chats_gives_its_seed(self):
        """F25: groups (kind "group") are refreshed in the same run as the chats, by order (pending ones last); `chats`
        names a group's kind, address, first read and Read setting, and a pending group's meta/chat-KEY seed."""
        self.meta["chats"]["gear"] = {
            "kind": "group",
            "name": "Gear Swap",
            "tag": "Gear",
            "state": "active",
            "order": 1,
            "group": "100",
            "url": "https://www.facebook.com/groups/100/",
        }
        self.meta["chats"]["paddle"] = {
            "kind": "group",
            "name": "Paddle",
            "tag": "Pad",
            "state": "pending",
            "order": 7,
            "group": "200",
            "start": {"days": 3},
            "read": "mine",
        }
        self.at(0)
        self.assertEqual(self.plan({})["order"], ["trail", "book", "gear", "cam", "chess", "paddle"])
        mf = os.path.join(self.t.name, "meta.json")
        with open(mf, "w") as f:
            json.dump(self.meta, f)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            catchup.chats_cmd(mf, "paddle")
        c = json.loads(out.getvalue())
        self.assertEqual(
            (c["kind"], c["group"], c["start"], c["read"], c["chatArg"]),
            ("group", "200", {"days": 3}, "mine", "--chat=paddle"),
        )
        self.assertEqual(
            c["seed"], {"kind": "group", "key": "paddle", "group": "200", "groupName": "Paddle", "nextP": 1}
        )
        self.assertIn("paddle_posts", c["collections"].values())

    def test_G3a_chats_gives_a_groups_outbox_its_approval_and_where_its_posts_are(self):
        """G3a (#131): a group's queued comments live in its KEY_outbox; `auto` follows the group's own setting, else
        outboxAuto (as a chat's); postUrl is where groupComment runs for a row's pid."""
        self.meta["outboxAuto"] = False
        base = {"kind": "group", "name": "Gear Swap", "tag": "Gear", "state": "active", "order": 1, "group": "100"}
        self.meta["chats"]["gear"] = dict(base)
        self.meta["chats"]["swap"] = dict(base, name="Swap", tag="Swap", group="gear.swap", auto=True)
        mf = os.path.join(self.t.name, "meta.json")
        with open(mf, "w") as f:
            json.dump(self.meta, f)
        gear, swap = chats_out(mf, "gear"), chats_out(mf, "swap")
        self.assertEqual(gear["collections"]["outbox"], "gear_outbox")
        self.assertEqual((gear["auto"], swap["auto"]), (False, True))
        self.assertEqual(gear["postUrl"], "https://www.facebook.com/groups/100/posts/{pid}/")
        self.assertEqual(swap["postUrl"].format(pid="2000"), "https://www.facebook.com/groups/gear.swap/posts/2000/")
        self.meta["outboxAuto"] = True
        with open(mf, "w") as f:
            json.dump(self.meta, f)
        self.assertTrue(chats_out(mf, "gear")["auto"], "a group with no auto of its own follows outboxAuto")
        self.assertNotIn("postUrl", chats_out(mf, "cam"), "a chat has no postUrl")

    def test_the_first_chat_first_then_the_skipped_ones_in_the_order_they_were_left(self):
        self.at(0)
        self.assertEqual(self.plan({"keys": ["chess", "cam"]})["order"], ["trail", "chess", "cam", "book"])
        self.assertEqual(self.plan({"keys": ["trail", "cam"]})["order"], ["trail", "cam", "book", "chess"])

    def test_a_whole_run_refreshes_every_chat_one_after_another_and_clears_skipped(self):
        done, p = self.run_all({"keys": ["cam"]}, [3, 5, 8, 12])
        self.assertEqual(done, ["trail", "cam", "book", "chess"])
        self.assertIsNone(p["next"])
        end = self.at(12)
        self.assertEqual(p["status"], {"state": "done", "finishedAt": end})
        self.assertEqual(bare(p["skippedDoc"]), {"keys": [], "at": end, "run": self.at(0)})

    def test_between_chats_the_lock_is_renewed_for_the_next_one(self):
        self.at(0)
        start = self.plan({})["runAt"]
        now = self.at(6)
        p = self.plan({}, ["trail"], start)
        self.assertEqual((p["next"], p["chatArg"], p["minutes"]), ("book", "--chat=book", 6.0))
        lock = {"state": "running", "startedAt": now, "step": "scan", "by": "refresh book"}
        self.assertEqual(p["status"], dict(lock, run=start, i=2, of=4))
        self.assertIsNone(p["skippedDoc"])

    def test_a_pending_chat_gets_its_first_refresh_after_the_active_ones(self):
        self.at(0)
        start = self.plan({})["runAt"]
        self.at(9)
        p = self.plan({}, ["trail", "book", "cam"], start)
        self.assertEqual((p["next"], p["chatArg"], p["pending"]), ("chess", "--chat=chess", True))

    def test_the_time_limit_lets_the_current_chat_finish_then_records_the_rest(self):
        # book starts at 14:59 (inside the limit) and runs past it; after it, no new chat starts
        self.at(0)
        start = self.plan({})["runAt"]
        self.at(14 + 59 / 60)
        self.assertEqual(self.plan({}, ["trail"], start)["next"], "book")
        end = self.at(21)
        p = self.plan({}, ["trail", "book"], start)
        self.assertIsNone(p["next"])
        self.assertEqual(p["skipped"], ["cam", "chess"])
        self.assertEqual(p["status"], {"state": "done", "finishedAt": end})
        self.assertEqual(bare(p["skippedDoc"]), {"keys": ["cam", "chess"], "why": "time", "at": end, "run": start})
        # exactly 15 minutes is over the limit too
        self.at(15)
        self.assertEqual(self.plan({}, ["trail"], start)["skipped"], ["book", "cam", "chess"])

    def test_a_run_the_user_asked_for_has_no_time_limit(self):
        # "refresh my catch-up": past 15 minutes the next chat still starts, and every chat runs to the end
        self.at(0)
        start = self.plan({}, scheduled=False)["runAt"]
        now = self.at(16)
        p = self.plan({}, ["trail"], start, scheduled=False)
        self.assertEqual((p["next"], p["chatArg"], p["skipped"], p["skippedDoc"]), ("book", "--chat=book", [], None))
        lock = {"state": "running", "startedAt": now, "step": "scan", "by": "refresh book"}
        self.assertEqual(p["status"], dict(lock, run=start, i=2, of=4))
        done, p = self.run_all({"keys": ["cam"]}, [10, 20, 30, 40], scheduled=False)
        self.assertEqual(done, ["trail", "cam", "book", "chess"])
        end = self.at(40)
        self.assertEqual(p["status"], {"state": "done", "finishedAt": end})
        self.assertEqual(bare(p["skippedDoc"]), {"keys": [], "at": end, "run": self.at(0)})
        # the same run, scheduled, stops at the limit as before
        done, p = self.run_all({"keys": ["cam"]}, [10, 20, 30, 40])
        self.assertEqual(done, ["trail", "cam"])
        self.assertEqual(
            bare(p["skippedDoc"]), {"keys": ["book", "chess"], "why": "time", "at": self.at(20), "run": self.at(0)}
        )

    def test_a_stopping_failure_still_leaves_chats_in_a_run_the_user_asked_for(self):
        self.at(0)
        start = self.plan({}, scheduled=False)["runAt"]
        end = self.at(30)
        p = self.plan({}, ["trail"], start, stop=True, scheduled=False)
        self.assertEqual(
            bare(p["skippedDoc"]), {"keys": ["book", "cam", "chess"], "why": "stopped", "at": end, "run": start}
        )

    def test_the_cli_takes_scheduled(self):
        import subprocess

        w(os.path.join(self.t.name, "chat.json"), self.meta)
        w(os.path.join(self.t.name, "skipped.json"), {})
        cmd = [sys.executable, os.path.join(ROOT, "plugin", "skills", "refresh", "scripts", "catchup.py"), "run-plan"]
        cmd += [os.path.join(self.t.name, "chat.json"), os.path.join(self.t.name, "skipped.json"), "--done=trail"]
        started = "--started=2000-01-01T00:00:00Z"
        for flag, nxt in (([], "book"), (["--scheduled"], None)):
            out = subprocess.run(cmd + [started] + flag, capture_output=True, text=True, check=True).stdout
            self.assertEqual(json.loads(out)["next"], nxt, flag)

    def test_the_page_can_raise_the_time_limit_within_the_interval(self):
        # F46 (#136): Settings › For all chats › Stop a scheduled run after (meta/chat.runMinutes: 15, 30 or 45), capped
        # so a run ends 15 minutes before the next one (schedule.every); anything else is the default 15
        self.at(0)
        start = self.plan({})["runAt"]
        self.at(20)
        cases = [
            ({}, 15, None),
            ({"runMinutes": 30}, 30, "book"),
            ({"runMinutes": 45, "schedule": {"every": 60}}, 45, "book"),
            ({"runMinutes": 45, "schedule": {"every": 30}}, 15, None),
            ({"runMinutes": 30, "schedule": {"every": 40}}, 25, "book"),
            ({"runMinutes": 20}, 15, None),
            ({"runMinutes": True}, 15, None),
            ({"runMinutes": "45"}, 15, None),
        ]
        for extra, limit, nxt in cases:
            for k in ("runMinutes", "schedule"):
                self.meta.pop(k, None)
            self.meta.update(extra)
            p = self.plan({}, ["trail"], start)
            self.assertEqual((p["limit"], p["next"]), (limit, nxt), extra)
        # a run the user asked for has no limit
        self.meta.pop("schedule", None)
        self.meta["runMinutes"] = 15
        self.assertEqual(self.plan({}, ["trail"], start, scheduled=False)["next"], "book")

    def test_the_next_runs_start_with_the_skipped_chats_so_none_starves(self):
        # each run has room for the first chat and one more: the others take turns, none left out twice in a row
        self.meta["chats"]["chess"]["state"] = "active"
        skipped, got = {}, []
        for _ in range(4):
            done, p = self.run_all(skipped, [7, 16])
            got.append(done)
            skipped = p["skippedDoc"]
        self.assertEqual(
            got, [["trail", "book"], ["trail", "cam"], ["trail", "chess"], ["trail", "book"]], "round robin"
        )
        self.assertEqual(skipped["keys"], ["cam", "chess"])

    def test_a_stopping_failure_records_every_chat_not_reached(self):
        # Chrome unreachable before book: book and the rest go first next time; the error state is the run's
        self.at(0)
        start = self.plan({})["runAt"]
        end = self.at(4)
        p = self.plan({}, ["trail"], start, stop=True)
        self.assertIsNone(p["next"])
        self.assertEqual(p["status"], {"state": "error", "finishedAt": end})
        self.assertEqual(
            bare(p["skippedDoc"]), {"keys": ["book", "cam", "chess"], "why": "stopped", "at": end, "run": start}
        )
        # before any chat finished: every chat, the first included
        p = self.plan({}, (), start, stop=True)
        self.assertEqual(p["skippedDoc"]["keys"], ["trail", "book", "cam", "chess"])

    def test_a_skipped_chat_paused_or_removed_since_is_dropped(self):
        self.meta["chats"]["cam"]["state"] = "paused"
        self.at(0)
        p = self.plan({"keys": ["cam", "gone", "nosuch", "chess"]})
        self.assertEqual(p["order"], ["trail", "chess", "book"])

    def test_a_paused_first_chat_is_skipped_and_nothing_live_means_nothing_to_do(self):
        self.meta["chats"]["trail"]["state"] = "paused"
        self.at(0)
        self.assertEqual(self.plan({})["order"], ["book", "cam", "chess"])
        for k in ("book", "cam", "chess"):
            self.meta["chats"][k]["state"] = "paused"
        p = self.plan({})
        self.assertEqual((p["order"], p["next"], p["status"], p["skippedDoc"]), ([], None, None, None))

    def test_a_page_without_chats_is_its_one_chat(self):
        del self.meta["chats"]
        self.at(0)
        p = self.plan({})
        self.assertEqual((p["order"], p["next"], p["chatArg"]), (["trail"], "trail", ""))

    def test_later_calls_need_the_runs_start(self):
        self.at(5)
        with self.assertRaisesRegex(AssertionError, "--started"):
            self.plan({}, ["trail"])

    def test_a_start_without_a_time_zone_is_utc(self):
        self.at(6)
        for s in ("2026-11-23T17:00:00", "2026-11-23T17:00:00Z", "2026-11-23T12:00:00-05:00"):
            p = self.plan({}, ["trail"], s)
            self.assertEqual((p["minutes"], p["runAt"]), (6.0, "2026-11-23T17:00:00Z"), s)

    # How often (F1 stage B leftovers, q10): a page default (meta/chat.chatEvery, minutes; missing = every scheduled run)
    # and a per-chat override (chats.<key>.every; null = the default, 0 = every run). A scheduled run skips a chat a run
    # refreshed less than its interval ago (refresh/skipped.last: each chat's last run start), less EVERY_SLACK minutes,
    # since a chain run starts 3 minutes early each time. A run the user asks for refreshes every chat.

    def runs(self, starts, skipped=None, failed=()):
        """Scheduled runs starting at these minutes, each chat taking a minute (chats in failed fail). Returns what each
        run refreshed and refresh/skipped after the last."""
        got, sk = [], skipped or {}
        for s in starts:
            self.at(s)
            p = self.plan(sk)
            start, done = p["runAt"], []
            while p["next"]:
                done.append(p["next"])
                self.at(s + len(done))
                p = self.plan(sk, done, start, failed=[k for k in done if k in failed])
            got.append(done)
            sk = p["skippedDoc"] or sk
        return got, sk

    def test_how_often_an_hourly_chain_refreshes_each_chat_at_its_own_interval(self):
        # a chain arms each run 57 minutes after the last started: the 2-hour chat comes every other run, the 4-hour
        # one every fourth (228 minutes is within the slack of 240), the first chat every run: it ignores How often
        # (its refresh writes meta/chat's lastRefresh and versions, so it's refreshed at every scheduled run)
        self.meta["chatEvery"] = 240
        self.meta["chats"]["trail"]["every"] = 1440
        self.meta["chats"]["cam"]["every"] = 120
        self.meta["chats"]["book"]["every"] = None
        self.meta["chats"]["chess"]["state"] = "paused"
        got, sk = self.runs([i * 57 for i in range(9)])
        self.assertEqual(
            got,
            [
                ["trail", "book", "cam"],
                ["trail"],
                ["trail", "cam"],
                ["trail"],
                ["trail", "book", "cam"],
                ["trail"],
                ["trail", "cam"],
                ["trail"],
                ["trail", "book", "cam"],
            ],
        )
        self.assertEqual(sk["last"], {"trail": self.at(456), "book": self.at(456), "cam": self.at(456)})
        self.assertEqual(catchup.EVERY_SLACK, 15)

    def test_how_often_a_chat_not_due_is_listed_as_later_and_nothing_due_means_nothing_to_do(self):
        self.meta["chatEvery"] = 120
        self.meta["chats"]["chess"]["state"] = "paused"
        last = {"trail": self.at(0), "book": self.at(0), "cam": self.at(0)}
        self.at(60)
        p = self.plan({"keys": [], "last": last})
        self.assertEqual((p["order"], p["later"], p["next"]), (["trail"], ["book", "cam"], "trail"))
        # one due again joins the run in its place
        last["book"] = self.at(-110)
        self.at(60)
        p = self.plan({"keys": [], "last": last})
        self.assertEqual((p["order"], p["later"], p["next"]), (["trail", "book"], ["cam"], "trail"))
        # nothing due (the first chat paused): no next chat, but the run still records that it ran
        self.meta["chats"]["trail"]["state"] = "paused"
        last["book"] = self.at(0)
        now = self.at(60)
        p = self.plan({"keys": [], "last": last})
        self.assertEqual((p["order"], p["later"], p["next"], p["skippedDoc"]), ([], ["book", "cam"], None, None))
        self.assertEqual(p["status"], {"state": "done", "finishedAt": now, "added": 0, "due": 0})
        # nothing live at all: nothing to record
        self.meta["chats"]["book"]["state"] = self.meta["chats"]["cam"]["state"] = "paused"
        self.assertIsNone(self.plan({"keys": [], "last": last})["status"])

    def test_how_often_a_run_the_user_asked_for_refreshes_every_chat_and_records_them(self):
        self.meta["chatEvery"] = 1440
        last = {"trail": self.at(0), "book": self.at(0), "cam": self.at(0)}
        done, p = self.run_all({"last": last}, [31, 32, 33, 34], scheduled=False, t=30)
        self.assertEqual(done, ["trail", "book", "cam", "chess"])
        self.assertEqual(p["later"], [])
        self.assertEqual(p["skippedDoc"]["last"], {k: self.at(30) for k in ("trail", "book", "cam", "chess")})

    def test_how_often_a_pending_chat_and_a_chat_never_recorded_are_due(self):
        self.meta["chatEvery"] = 1440
        self.at(10)
        p = self.plan({"last": {"trail": self.at(0), "book": self.at(0)}})
        self.assertEqual((p["order"], p["later"]), (["trail", "cam", "chess"], ["book"]))

    def test_how_often_a_failed_chat_is_not_recorded_so_the_next_run_tries_it(self):
        self.meta["chatEvery"] = 240
        self.meta["chats"]["chess"]["state"] = "paused"
        got, sk = self.runs([0, 57], failed=("cam",))
        self.assertEqual(got, [["trail", "book", "cam"], ["trail", "cam"]])
        self.assertNotIn("cam", sk["last"])

    def test_how_often_the_record_keeps_other_chats_and_drops_deleted_ones(self):
        self.at(0)
        old = self.at(-500)
        sk = {"keys": [], "last": {"hike": old, "gone": old, "nosuch": old, "book": old}}
        got, after = self.runs([0], sk)
        self.assertEqual(got, [["trail", "book", "cam", "chess"]])
        self.assertEqual(after["last"], dict({k: self.at(0) for k in ("trail", "book", "cam", "chess")}, hike=old))
        # a stopping failure keeps the record too, with the chats finished before it
        self.at(0)
        p = self.plan(sk, ["trail"], self.at(0), stop=True)
        self.assertEqual(p["skippedDoc"]["last"], {"hike": old, "book": old, "trail": self.at(0)})

    def test_how_often_values_it_cannot_read_mean_every_run(self):
        last = {"trail": self.at(0), "book": self.at(0), "cam": self.at(0)}
        for default, own in ((None, "240"), ("240", None), (True, None), (-60, None), (None, -5)):
            self.meta["chatEvery"] = default
            self.meta["chats"]["book"]["every"] = own
            self.at(30)
            order = self.plan({"last": last})["order"]
            self.assertIn("book", order, (default, own))

    def test_how_often_a_single_chat_refresh_records_its_start_too(self):
        # "Refresh Book Club" alone merges its lock's startedAt into refresh/skipped.last (an update: the rest stays)
        self.meta["chatEvery"] = 240
        self.meta["chats"]["chess"]["state"] = "paused"
        got, sk = self.runs([0])
        sk = dict(sk, last=dict(sk["last"], book=self.at(100)))
        got, sk = self.runs([228], sk)
        self.assertEqual(got, [["trail", "cam"]])
        self.assertEqual(sk["last"]["book"], self.at(100))

    def test_a_chat_without_an_order_comes_last_as_on_the_page(self):
        self.meta["chats"]["chess"]["state"] = "active"
        del self.meta["chats"]["book"]["order"]
        self.at(0)
        self.assertEqual(self.plan({})["order"], ["trail", "cam", "chess", "book"])
        self.meta["chats"]["book"]["order"] = "2"  # not a whole number: the same
        self.assertEqual(self.plan({})["order"], ["trail", "cam", "chess", "book"])

    def test_a_reorder_on_the_page_is_the_next_runs_order(self):
        # Settings › Your chats writes each chat's order (Move up / Move down); the first chat stays first
        self.meta["chats"]["cam"]["order"] = 1
        self.meta["chats"]["book"]["order"] = 2
        self.meta["chats"]["trail"]["order"] = 9
        self.at(0)
        self.assertEqual(self.plan({})["order"], ["trail", "cam", "book", "chess"])

    def test_the_cli_takes_failed(self):
        import subprocess

        self.meta["chatEvery"] = 240
        w(os.path.join(self.t.name, "chat.json"), self.meta)
        w(os.path.join(self.t.name, "skipped.json"), {})
        cmd = [sys.executable, os.path.join(ROOT, "plugin", "skills", "refresh", "scripts", "catchup.py"), "run-plan"]
        cmd += [os.path.join(self.t.name, "chat.json"), os.path.join(self.t.name, "skipped.json")]
        cmd += ["--done=trail,book,cam,chess", "--failed=cam", "--started=2000-01-01T00:00:00Z"]
        out = json.loads(subprocess.run(cmd, capture_output=True, text=True, check=True).stdout)
        self.assertEqual(sorted(out["skippedDoc"]["last"]), ["book", "chess", "trail"])

    def test_the_references_say_how_a_run_uses_it(self):
        refs = os.path.join(ROOT, "plugin", "skills", "refresh", "references")
        texts = []
        for n in ("chats.md", "scheduling.md", "database.md"):
            with open(os.path.join(refs, n), encoding="utf-8") as f:
                texts.append(f.read())
        chats, sched, db = texts
        self.assertIn("## A run over every chat", chats)
        self.assertIn("python3 catchup.py run-plan META.json SKIPPED.json", chats)
        self.assertIn("15 minutes", chats)
        # only a scheduled run has the limit (the owner's answer): it passes --scheduled, an asked-for run never does
        self.assertIn(
            "**Only a scheduled run** (scheduling.md › A scheduled run) **has a time limit:** 15 minutes", chats
        )
        self.assertIn("Stop a scheduled run after (`meta/chat.runMinutes`", chats)
        self.assertIn("passes `--scheduled` to every `run-plan`", chats)
        self.assertIn("never passes `--scheduled`: it refreshes every chat to the end", chats)
        self.assertNotIn("with a 15-minute limit: no new chat starts", chats)
        self.assertIn("A run over every chat (`run-plan --scheduled`)", sched)
        self.assertIn("a scheduled run's time limit, `meta/chat.runMinutes` or 15", db)
        self.assertIn("`runMinutes` (Settings › For all chats › Stop a scheduled run after", db)
        self.assertIn("[--scheduled]", catchup.__doc__)
        self.assertIn("skip Before each run's lock check", chats)
        self.assertIn("--stop", chats)
        self.assertNotIn("Added chats aren't in the schedule yet", chats)
        self.assertNotIn("refresh/status.skipped", chats + sched + db)
        self.assertIn("`references/chats.md` › A run over every chat", sched)
        self.assertIn("`refresh/skipped`", sched)
        self.assertIn("`refresh/skipped` `{keys, why, at, run, last}`", db)
        self.assertEqual(catchup.RUN_MINUTES, 15)
        # How often and the order (F1 stage B leftovers): only a scheduled run follows How often; a failed chat goes in
        # --failed so the next run tries it
        self.assertIn("**How often** too applies only with `--scheduled`", chats)
        self.assertIn("add it to `--done` and `--failed`", chats)
        self.assertIn("`later` (chats not due yet by How often)", chats)
        self.assertIn("**Order and How often**", chats)
        self.assertIn("`every` how often a scheduled run refreshes it, in minutes", db)
        self.assertIn("`chatEvery`", db)
        self.assertIn("[--failed=KEY,KEY]", catchup.__doc__)
        # a single "Refresh <name>" records its start too; a run with nothing due still writes its status
        self.assertIn('`update` `refresh/skipped` with `{last:{"<key>":"<its lock\'s startedAt>"}}`', chats)
        self.assertIn('nothing is due (`status` is `{state:"done",…,due:0}`: `set` it', chats)
        self.assertIn("the first chat and a pending chat never wait", chats)


class TestRunHistory(unittest.TestCase):
    """F52 (#189): every run over every chat ends with one more write, refresh/runs {runs, at}: the runs of the last 14
    days, oldest first, each {run, end, n, of, added, why, sched, left?, failed?, later?, missed?}. `run-plan --runs
    --added` builds it at the run's end from the document as the run read it, into runs-doc.json (the run sets it with
    `file_path`, so the document never passes through the conversation). Missed starts come from meta/chat.schedule
    against the last recorded run. Every case runs on a fixed clock (catchup.NOW)."""

    T0 = "2026-11-23T18:00:00"  # Mon Nov 23, 10:00 AM in Los Angeles

    def setUp(self):
        self.t = tempfile.TemporaryDirectory()
        self.meta = {"thread": "4242", "threadName": "Trail Crew", "tz": "America/Los_Angeles"}
        self.meta["chats"] = {
            "trail": {"name": "Trail Crew", "tag": "Trail", "home": True, "state": "active", "order": 0},
            "book": {"name": "Book Club", "tag": "Book", "state": "active", "order": 1},
            "cam": {"name": "Camera Club", "tag": "Cam", "state": "active", "order": 2, "every": 240},
        }
        self.meta["schedule"] = {"mode": "chain", "every": 60, "hours": {"from": "07:00", "to": "23:00"}}
        self.runs = os.path.join(self.t.name, "refresh", "runs.json")

    def tearDown(self):
        catchup.NOW = None
        self.t.cleanup()

    def at(self, minutes):
        catchup.NOW = utc(self.T0) + catchup.datetime.timedelta(minutes=minutes)
        return catchup._now_iso()

    def end(self, done, start, runs=None, skipped=None, stop=False, scheduled=True, failed=(), added=7):
        """the run's last run-plan: the chats done so far, refresh/runs as read (None: no document yet)"""
        if runs is not None:
            w(self.runs, runs)
        w(os.path.join(self.t.name, "chat.json"), self.meta)
        w(os.path.join(self.t.name, "skipped.json"), skipped or {})
        args = (os.path.join(self.t.name, "chat.json"), os.path.join(self.t.name, "skipped.json"), done, start)
        out = json.loads(quiet(catchup.run_plan_cmd, *args, stop, scheduled, failed, self.runs, added))
        with open(out["runsDoc"], encoding="utf-8") as fh:
            return out, json.load(fh)

    def test_a_run_that_reached_every_chat_records_itself(self):
        start = self.at(0)
        end = self.at(14)
        out, doc = self.end(["trail", "book"], start, skipped={"last": {"cam": start}})
        want = {"run": start, "end": end, "n": 2, "of": 2, "added": 7, "why": "done", "sched": True, "later": 1}
        self.assertEqual(out["run"], want)
        self.assertEqual(doc, {"runs": [want], "at": end})
        self.assertEqual(os.path.dirname(out["runsDoc"]), os.path.dirname(self.runs))
        self.assertEqual(out["status"], {"state": "done", "finishedAt": end})

    def test_the_time_limit_a_failure_and_a_stopped_run(self):
        start = self.at(0)
        self.at(16)
        out, _ = self.end(["trail"], start, failed=["trail"])
        r = out["run"]
        self.assertEqual(
            (r["why"], r["n"], r["of"], r["left"], r["failed"]), ("limit", 1, 3, ["book", "cam"], ["trail"])
        )
        out, _ = self.end(["trail"], start, stop=True, scheduled=False, added=0)
        r = out["run"]
        self.assertEqual((r["why"], r["sched"], r["added"], r["left"]), ("error", False, 0, ["book", "cam"]))
        # Chrome unreachable before the first chat: a run that reached nothing is still recorded
        out, _ = self.end([], start, stop=True)
        self.assertEqual((out["run"]["n"], out["run"]["why"]), (0, "error"))

    def test_fourteen_days_kept_oldest_first_and_a_retried_write_replaces_its_own_entry(self):
        start = self.at(0)
        old = lambda d, h=0: (utc(self.T0) - catchup.datetime.timedelta(days=d, hours=h)).strftime("%Y-%m-%dT%H:%M:%SZ")
        runs = [
            {"run": old(1), "n": 3},
            {"run": old(15), "n": 3},  # older than 14 days: dropped
            {"run": old(13, 23), "n": 3},  # 13 days 23 hours: kept
            {"run": start, "n": 0, "why": "error"},  # this run's own entry from a write that was refused: replaced
            {"run": "soon"},  # not a time: dropped
            "junk",
        ]
        self.at(10)
        _, doc = self.end(["trail", "book", "cam"], start, runs={"runs": runs})
        self.assertEqual([r["run"] for r in doc["runs"]], [old(13, 23), old(1), start])
        self.assertEqual((doc["runs"][-1]["n"], doc["runs"][-1]["why"]), (3, "done"))

    def test_at_most_runs_max(self):
        start = self.at(0)
        many = [
            {"run": (utc(self.T0) - catchup.datetime.timedelta(minutes=10 * k)).strftime("%Y-%m-%dT%H:%M:%SZ")}
            for k in range(1, catchup.RUNS_MAX + 50)
        ]
        self.at(5)
        _, doc = self.end(["trail", "book", "cam"], start, runs={"runs": many})
        self.assertEqual(len(doc["runs"]), catchup.RUNS_MAX)
        self.assertEqual(doc["runs"][-1]["run"], start)
        self.assertEqual(doc["runs"][-2]["run"], many[0]["run"])

    def test_no_runs_document_yet_and_no_refresh_skipped(self):
        """a first run (refresh/runs missing) and a one-chat page (no refresh/skipped: SKIPPED.json missing)"""
        self.meta["chats"] = {"trail": self.meta["chats"]["trail"]}
        start = self.at(0)
        self.at(3)
        w(os.path.join(self.t.name, "chat.json"), self.meta)
        a = (os.path.join(self.t.name, "chat.json"), os.path.join(self.t.name, "none.json"), ["trail"], start)
        out = json.loads(quiet(catchup.run_plan_cmd, *a, False, False, (), self.runs, 2))
        self.assertEqual((out["run"]["n"], out["run"]["of"], out["run"]["added"]), (1, 1, 2))
        self.assertTrue(os.path.exists(out["runsDoc"]))

    def test_without_runs_nothing_changes(self):
        start = self.at(0)
        self.at(4)
        w(os.path.join(self.t.name, "chat.json"), self.meta)
        w(os.path.join(self.t.name, "skipped.json"), {})
        a = (
            os.path.join(self.t.name, "chat.json"),
            os.path.join(self.t.name, "skipped.json"),
            ["trail", "book"],
            start,
        )
        out = json.loads(quiet(catchup.run_plan_cmd, *a))
        self.assertNotIn("runsDoc", out)
        self.assertNotIn("run", out)

    def missed(self, prev, cur):
        t = lambda m: utc(self.T0) + catchup.datetime.timedelta(minutes=m)
        return catchup.missed_runs(self.meta, t(prev), t(cur))

    def test_missed_starts_from_the_schedule(self):
        import zoneinfo

        la = zoneinfo.ZoneInfo("America/Los_Angeles")
        hm = lambda iso: utc(iso.rstrip("Z")).astimezone(la).strftime("%a %H:%M")
        # a chain, hourly 7 AM–11 PM: runs start 57 minutes apart (each arms the next as it starts)
        self.assertEqual(self.missed(0, 57), [])
        self.assertEqual(self.missed(0, 80), [])  # late, but within half a step of 10:57
        self.assertEqual([hm(x) for x in self.missed(0, 3 * 60)], ["Mon 10:57", "Mon 11:54"])
        # overnight: 10:40 PM, then 7 AM the next day: none (the hours end at 11 PM, the next run is due at 7 AM)
        self.assertEqual(self.missed(12 * 60 + 40, 21 * 60), [])
        # 10:40 PM, then 9 AM: the 7 AM start (the window's) and 7:57 were missed
        self.assertEqual([hm(x) for x in self.missed(12 * 60 + 40, 23 * 60)], ["Tue 07:00", "Tue 07:57"])
        # recurring: `every` apart
        self.meta["schedule"]["mode"] = "recurring"
        self.assertEqual([hm(x) for x in self.missed(0, 3 * 60)], ["Mon 11:00", "Mon 12:00"])
        # all day, past midnight
        self.meta["schedule"]["hours"] = None
        self.assertEqual(len(self.missed(12 * 60, 18 * 60)), 5)
        # never more than RUNS_MISSED_MAX; nothing for a manual schedule, odd hours, no every, or a gap over 14 days
        self.assertEqual(len(self.missed(0, 5 * 24 * 60)), catchup.RUNS_MISSED_MAX)
        self.assertEqual(self.missed(0, 15 * 24 * 60), [])
        for sc in (
            {"mode": "manual", "every": 60},
            {"mode": "chain", "every": 60, "hours": {"from": "7", "to": "23:00"}},
            {"mode": "chain"},
            "B",
        ):
            self.meta["schedule"] = sc
            self.assertEqual(self.missed(0, 3 * 60), [], sc)

    def test_a_run_records_the_starts_missed_since_the_last_one(self):
        start = self.at(3 * 60)
        prev = self.at(0)
        self.at(3 * 60 + 12)
        out, doc = self.end(["trail", "book", "cam"], start, runs={"runs": [{"run": prev, "n": 3}]})
        self.assertEqual(out["run"]["missed"], ["2026-11-23T18:57:00Z", "2026-11-23T19:54:00Z"])
        self.assertEqual([r["run"] for r in doc["runs"]], [prev, start])

    def test_missed_starts_follow_the_last_scheduled_run_not_one_the_user_asked_for(self):
        self.meta["schedule"]["mode"] = "recurring"
        start = self.at(120)  # 12:00; the 11:00 start was missed; a run the user asked for at 10:40 doesn't move it
        runs = [{"run": self.at(0), "sched": True}, {"run": self.at(40), "sched": False}]
        self.at(130)
        out, _ = self.end(["trail", "book", "cam"], start, runs={"runs": runs})
        self.assertEqual(out["run"]["missed"], ["2026-11-23T19:00:00Z"])

    def test_missed_starts_across_a_daylight_saving_change(self):
        """hours 8 PM–4 AM, hourly, across the night clocks fall back (Sun Nov 1, 2026, 2 AM): starts an hour apart in
        real time (1 AM twice), and the next evening's window starts at 8 PM local time, not an hour off"""
        self.meta["schedule"] = {"mode": "recurring", "every": 60, "hours": {"from": "20:00", "to": "04:00"}}
        import zoneinfo

        la = zoneinfo.ZoneInfo("America/Los_Angeles")
        got = catchup.missed_runs(self.meta, utc("2026-10-31T03:00:00"), utc("2026-11-02T06:00:00"))
        got = [utc(x.rstrip("Z")).astimezone(la).strftime("%a %H:%M %Z") for x in got]
        self.assertEqual(len(got), 18)
        self.assertEqual(got[7], "Sat 20:00 PDT")
        tail = ["Sun 01:00 PDT", "Sun 01:00 PST", "Sun 02:00 PST", "Sun 03:00 PST", "Sun 20:00 PST", "Sun 21:00 PST"]
        self.assertEqual(got[-6:], tail)

    def test_the_cli_takes_runs_and_added(self):
        import subprocess

        w(os.path.join(self.t.name, "chat.json"), self.meta)
        cmd = [sys.executable, os.path.join(ROOT, "plugin", "skills", "refresh", "scripts", "catchup.py"), "run-plan"]
        cmd += [os.path.join(self.t.name, "chat.json"), os.path.join(self.t.name, "skipped.json")]
        # the CLI runs in its own process on the real clock, and refresh/runs keeps only the last 14 days: start two hours ago
        started = (
            catchup.datetime.datetime.now(catchup.datetime.timezone.utc) - catchup.datetime.timedelta(hours=2)
        ).strftime("%Y-%m-%dT%H:%M:%SZ")
        cmd += ["--done=trail,book,cam", "--started=" + started, "--runs=" + self.runs, "--added=12"]
        out = json.loads(subprocess.run(cmd, capture_output=True, text=True, check=True).stdout)
        self.assertEqual((out["run"]["added"], out["run"]["why"], out["run"]["sched"]), (12, "done", False))
        with open(out["runsDoc"], encoding="utf-8") as fh:
            self.assertEqual(json.load(fh)["runs"], [out["run"]])
        bad = subprocess.run(cmd[:-1] + ["--added=x"], capture_output=True, text=True)
        self.assertNotEqual(bad.returncode, 0)


class TestRunEnds(unittest.TestCase):
    """B113 (#222): a run a failure stopped records why in refresh/runs (`stop` {why, chat?, msg?}, run-plan --stop
    --why= --stop-chat= --stop-msg=), and the CLI refuses --stop without --why. B114 (#223): run-plan prints
    `photosUntil` (when the run stops waiting for photos) on every call with a `next` and at the run's end, and `tabs`
    (close every tab the run opened) only at the run's end. Every case runs on a fixed clock (catchup.NOW)."""

    T0 = "2026-11-23T18:00:00"

    def setUp(self):
        self.t = tempfile.TemporaryDirectory()
        self.meta = {"thread": "4242", "threadName": "Trail Crew", "tz": "America/Los_Angeles"}
        self.meta["chats"] = {
            "trail": {"name": "Trail Crew", "tag": "Trail", "home": True, "state": "active", "order": 0},
            "book": {"name": "Book Club", "tag": "Book", "state": "active", "order": 1},
            "cam": {"name": "Camera Club", "tag": "Cam", "state": "active", "order": 2},
        }
        self.meta["schedule"] = {"mode": "recurring", "every": 60}
        self.runs = os.path.join(self.t.name, "refresh", "runs.json")

    def tearDown(self):
        catchup.NOW = None
        self.t.cleanup()

    def at(self, minutes):
        catchup.NOW = utc(self.T0) + catchup.datetime.timedelta(minutes=minutes)
        return catchup._now_iso()

    def iso(self, minutes):
        t = utc(self.T0) + catchup.datetime.timedelta(minutes=minutes)
        return t.strftime("%Y-%m-%dT%H:%M:%SZ")

    def plan(self, done=(), start=None, stop=False, scheduled=True, runs=False, skipped=None, **kw):
        w(os.path.join(self.t.name, "chat.json"), self.meta)
        w(os.path.join(self.t.name, "skipped.json"), skipped or {})
        a = (os.path.join(self.t.name, "chat.json"), os.path.join(self.t.name, "skipped.json"), done, start)
        a += (stop, scheduled, (), self.runs if runs else None, 3 if runs else None)
        return json.loads(quiet(lambda: catchup.run_plan_cmd(*a, **kw)))

    def cli(self, *flags):
        import subprocess

        w(os.path.join(self.t.name, "chat.json"), self.meta)
        cmd = [sys.executable, os.path.join(ROOT, "plugin", "skills", "refresh", "scripts", "catchup.py"), "run-plan"]
        cmd += [os.path.join(self.t.name, "chat.json"), os.path.join(self.t.name, "skipped.json")]
        started = (
            catchup.datetime.datetime.now(catchup.datetime.timezone.utc) - catchup.datetime.timedelta(hours=2)
        ).strftime("%Y-%m-%dT%H:%M:%SZ")
        cmd += ["--started=" + started, "--runs=" + self.runs, "--added=2"] + list(flags)
        return subprocess.run(cmd, capture_output=True, text=True)

    def test_a_stop_records_why_where_and_the_message(self):
        start = self.at(0)
        self.at(6)
        out = self.plan(
            ["trail"], start, stop=True, runs=True, stop_why="selfcheck", stop_chat="cam", stop_msg=" quotes missing "
        )
        self.assertEqual(out["run"]["stop"], {"why": "selfcheck", "chat": "cam", "msg": "quotes missing"})
        self.assertEqual(out["run"]["why"], "error")
        with open(out["runsDoc"], encoding="utf-8") as fh:
            self.assertEqual(json.load(fh)["runs"][-1]["stop"]["why"], "selfcheck")
        # the CLI takes the same three
        p = self.cli("--done=trail", "--stop", "--why=lock", "--stop-chat=book", "--stop-msg=another run held it")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(
            json.loads(p.stdout)["run"]["stop"], {"why": "lock", "chat": "book", "msg": "another run held it"}
        )
        # chat and msg are optional
        p = self.cli("--stop", "--why=chrome")
        self.assertEqual(json.loads(p.stdout)["run"]["stop"], {"why": "chrome"})

    def test_bad_stop_fields_are_refused(self):
        start = self.at(0)
        self.at(6)
        bad = [
            dict(stop=True, stop_why="bogus"),
            dict(stop=False, stop_why="selfcheck"),
            dict(stop=True, stop_why="selfcheck", stop_chat="nochat"),
            dict(stop=True, stop_why="selfcheck", stop_msg="x" * (catchup.STOP_MSG_MAX + 1)),
            dict(stop=True, stop_why="selfcheck", stop_msg="the message mid.$abc"),
            dict(stop=True, stop_why="selfcheck", stop_msg="see https://x"),
            dict(stop=True, stop_why="selfcheck", stop_msg="thread 1234567"),
        ]
        for kw in bad:
            with self.assertRaises(AssertionError, msg=str(kw)):
                self.plan(["trail"], start, runs=True, **kw)
        # exactly STOP_MSG_MAX characters is fine
        out = self.plan(["trail"], start, stop=True, runs=True, stop_why="hidden", stop_msg="y" * catchup.STOP_MSG_MAX)
        self.assertEqual(len(out["run"]["stop"]["msg"]), catchup.STOP_MSG_MAX)
        for flags in (["--stop", "--why=bogus"], ["--why=chrome"], ["--stop", "--why=chrome", "--stop-chat=nochat"]):
            self.assertNotEqual(self.cli(*flags).returncode, 0, flags)

    def test_the_cli_refuses_stop_without_why(self):
        p = self.cli("--done=trail", "--stop")
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("run-plan --stop needs --why=chrome|hidden|selfcheck|lock", p.stderr)
        self.assertIn("--stop-chat=", p.stderr)
        self.assertIn("--stop-msg=", p.stderr)
        self.assertFalse(os.path.exists(os.path.join(self.t.name, "refresh", "runs-doc.json")))

    def test_no_stop_no_stop_field(self):
        start = self.at(0)
        self.at(10)
        out = self.plan(["trail", "book", "cam"], start, runs=True)
        self.assertEqual(out["run"]["why"], "done")
        self.assertNotIn("stop", out["run"])
        self.at(16)
        out = self.plan(["trail"], start, runs=True)
        self.assertEqual(out["run"]["why"], "limit")
        self.assertNotIn("stop", out["run"])

    def test_tabs_only_at_the_run_end(self):
        start = self.at(0)
        first = self.plan()
        self.assertEqual(first["next"], "trail")
        self.assertNotIn("tabs", first)
        self.at(5)
        mid = self.plan(["trail"], start)
        self.assertEqual(mid["next"], "book")
        self.assertNotIn("tabs", mid)
        self.at(10)
        done = self.plan(["trail", "book", "cam"], start)
        self.assertIsNone(done["next"])
        self.assertEqual(done["tabs"], catchup.TABS_END)
        self.at(16)
        limit = self.plan(["trail"], start)
        self.assertEqual((limit["next"], limit["tabs"]), (None, catchup.TABS_END))
        stopped = self.plan(["trail"], start, stop=True, stop_why="hidden")
        self.assertEqual(stopped["tabs"], catchup.TABS_END)
        self.assertIn("tabs_close_mcp", catchup.TABS_END)
        # a scheduled run with nothing due (only `later`): no tab was opened
        self.meta["chats"] = {k: dict(c, every=240) for k, c in self.meta["chats"].items() if k != "trail"}
        self.meta["chats"]["trail"] = {"name": "Trail Crew", "home": True, "state": "paused", "order": 0}
        start = self.at(0)
        nothing = self.plan(skipped={"last": {"book": self.iso(-30), "cam": self.iso(-30)}})
        self.assertEqual((nothing["next"], nothing["later"]), (None, ["book", "cam"]))
        self.assertEqual(nothing["status"]["due"], 0)
        self.assertNotIn("tabs", nothing)
        self.assertNotIn("photosUntil", nothing)

    def test_photos_until(self):
        # a scheduled run over several chats, runMinutes 30 and hourly: its limit (30) less 3
        self.meta["runMinutes"] = 30
        start = self.at(0)
        self.assertEqual(self.plan()["photosUntil"], self.iso(27))
        self.at(8)
        self.assertEqual(self.plan(["trail"], start)["photosUntil"], self.iso(27))
        self.at(20)
        end = self.plan(["trail", "book", "cam"], start)
        self.assertEqual((end["next"], end["photosUntil"]), (None, self.iso(27)))
        # runMinutes unset: 15 less 3
        del self.meta["runMinutes"]
        self.at(4)
        self.assertEqual(self.plan(["trail"], start)["photosUntil"], self.iso(12))
        # a run the user asked for: 10 minutes from now for each chat, now at its end
        self.at(40)
        self.assertEqual(self.plan(["trail"], start, scheduled=False)["photosUntil"], self.iso(50))
        self.at(55)
        self.assertEqual(self.plan(["trail", "book", "cam"], start, scheduled=False)["photosUntil"], self.iso(55))
        # a one-chat page: 12 minutes after the start (--started)
        self.meta["chats"] = {"trail": self.meta["chats"]["trail"]}
        start = self.at(100)
        self.at(103)
        for sched in (True, False):
            self.assertEqual(self.plan(["trail"], start, scheduled=sched)["photosUntil"], self.iso(112))
        self.assertEqual(catchup.PHOTO_ONE_CHAT, 12)


class TestAllChatsSummary(unittest.TestCase):
    """F1 stage C (SD7): at the end of a run over every chat that brought new messages, Claude writes the summary
    across chats (allchats/summary) from a draft that `catchup.py allchats` checks: points citing [key#n] of the page's
    chats, never a bare [#n], and each chat's state in that run, so the page can name a chat that failed or wasn't
    reached as not refreshed."""

    def setUp(self):
        self.t = tempfile.TemporaryDirectory()
        self.meta = {"thread": "4242", "threadName": "Gear Chat", "shortName": "Gear"}
        self.meta["chats"] = {
            "gear": {"name": "Gear Chat", "tag": "Gear", "home": True, "state": "active", "order": 0},
            "cam": {"name": "Camera Club", "tag": "Cam", "state": "active", "order": 1},
            "film": {"name": "Film Club", "tag": "Film", "state": "active", "order": 2},
            "book": {"name": "Book Swap", "tag": "Book", "state": "active", "order": 3},
            "hike": {"name": "Hike Club", "tag": "Hike", "state": "paused", "order": 4},
            "old": {"name": "Old Club", "tag": "Old", "state": "hidden", "order": 5},
            "grp": {"name": "A Group", "tag": "Grp", "state": "active", "order": 6, "kind": "group"},
        }
        self.points = [
            {"h": "Needs you", "t": "Dee Moss asked you about the tripod in two chats [cam#412, gear#88]."},
            {"h": "Plans", "t": "Film night moves to Friday [film#30]."},
        ]

    def tearDown(self):
        catchup.NOW = None
        self.t.cleanup()

    def run_it(self, points=None, **kw):
        d = self.t.name
        w(os.path.join(d, "chat.json"), self.meta)
        w(os.path.join(d, "draft.json"), {"points": self.points if points is None else points})
        args = [kw.get(k, ()) for k in ("done", "new", "failed", "later")]
        out = quiet(
            catchup.allchats_cmd, os.path.join(d, "chat.json"), os.path.join(d, "draft.json"), *args, kw.get("started")
        )
        return json.loads(out)

    def test_SD7_a_run_where_tea_fails_marks_it_and_keeps_the_points(self):
        catchup.NOW = utc("2026-11-26T18:00:00")
        out = self.run_it(
            done=["gear", "cam", "film"],
            new=["gear", "cam"],
            failed=["film"],
            later=["book"],
            started="2026-11-26T17:50:00Z",
        )
        self.assertEqual(out["write"], "allchats/summary")
        doc = out["doc"]
        self.assertEqual(
            doc["chats"],
            {"gear": "new", "cam": "new", "film": "failed", "book": "later", "hike": "paused", "grp": "skipped"},
        )
        self.assertNotIn("old", doc["chats"], "a hidden chat isn't in it")
        self.assertEqual([p["h"] for p in doc["points"]], ["Needs you", "Plans"])
        self.assertEqual(doc["run"], "2026-11-26T17:50:00Z")
        self.assertEqual(doc["at"], "2026-11-26T18:00:00Z")

    def test_a_chat_not_reached_is_skipped_and_one_with_nothing_new_says_so(self):
        out = self.run_it(done=["gear", "cam"], new=["cam"])
        self.assertEqual(out["doc"]["chats"]["gear"], "nothing")
        self.assertEqual(out["doc"]["chats"]["film"], "skipped")
        self.assertEqual(out["doc"]["chats"]["book"], "skipped")

    def test_F47_a_chat_switched_out_of_the_summary_is_left_out(self):
        """F47: a chat's "In the summary across chats" off (inSummary false): not in `chats`, can't be cited, and its new
        messages alone don't make a summary; other switches don't touch the summary"""
        self.meta["chats"]["film"]["inSummary"] = False
        self.meta["chats"]["cam"]["inAsk"] = False
        self.meta["chats"]["cam"]["rollup"] = False
        pts = [{"h": "Needs you", "t": "Dee Moss asked you about the tripod [cam#412, gear#88]."}]
        doc = self.run_it(pts, done=["gear", "cam", "film"], new=["gear", "film"])["doc"]
        self.assertNotIn("film", doc["chats"])
        self.assertEqual(doc["chats"]["cam"], "nothing")
        with self.assertRaises(AssertionError) as e:
            self.run_it(done=["gear", "cam", "film"], new=["gear", "film"])
        self.assertIn("leaves out of the summary across chats", str(e.exception))
        out = self.run_it(pts, done=["gear", "film"], new=["film"])
        self.assertIsNone(out["doc"])
        self.assertIn("no chat in the summary brought new messages", out["why"])

    def test_117_a_group_in_the_run_counts_like_a_chat_and_can_be_cited(self):
        """#117: run-plan orders the group with the chats, so --done carries its key; allchats stopped on it"""
        pts = [{"h": "Deals", "t": "Ana listed a tent in the group [grp#p12] and Ben offered 100 [grp#p12/c3, cam#9]."}]
        out = self.run_it(pts, done=["gear", "cam", "grp"], new=["cam", "grp"])
        self.assertEqual(out["doc"]["chats"]["grp"], "new")
        self.assertEqual(out["doc"]["chats"]["gear"], "nothing")
        out = self.run_it(done=["gear", "grp"], new=["gear"])
        self.assertEqual(out["doc"]["chats"]["grp"], "nothing")
        for bad in ("x [grp#12]", "x [cam#p12]", "x [cam#9/c2]"):
            with self.assertRaises(AssertionError, msg=bad):
                self.run_it([{"t": bad}], done=["gear"], new=["gear"])

    def test_no_new_messages_anywhere_writes_nothing(self):
        out = self.run_it(done=["gear", "cam"], new=[])
        self.assertIsNone(out["doc"])

    def test_the_draft_is_checked(self):
        bad = [
            ([{"t": "Selling a tripod [#412]."}], "bare #412"),
            ([{"t": "Selling a tripod [zzz#412]."}], "not a chat on this page"),
            ([{"t": "Selling a tripod [old2#4]."}], "not a chat on this page"),
            ([{"t": "Selling a tripod."}], "cites no message"),
            ([{"t": "Selling [cam#1, see above]."}], "isn't a citation"),
            ([{"t": "x [cam#1]", "h": "a heading far too long to be a heading at all"}], "characters"),
            ([{"t": " ".join(["word"] * 46) + " [cam#1]"}], "over 45 words"),
            ([{"t": "x [cam#%d]" % n} for n in range(11)], "1 to 10 points"),
            ([], "1 to 10 points"),
        ]
        for pts, why in bad:
            with self.assertRaises(AssertionError, msg=why) as e:
                self.run_it(pts, done=["gear"], new=["gear"])
            self.assertIn(why, str(e.exception))
        with self.assertRaises(AssertionError):
            self.run_it(done=["gear"], new=["cam"])  # --new must be chats in --done
        with self.assertRaises(AssertionError):
            self.run_it(done=["gear"], new=["gear"], failed=["gear"])
        # a tag isn't a key: [Cam#1] is refused, as the page would show it as "which chat?" only by luck
        with self.assertRaises(AssertionError):
            self.run_it([{"t": "x [Cam#1]"}], done=["gear"], new=["gear"])

    def test_the_cli(self):
        import subprocess

        d = self.t.name
        w(os.path.join(d, "chat.json"), self.meta)
        w(os.path.join(d, "draft.json"), {"points": self.points})
        cmd = [sys.executable, os.path.join(ROOT, "plugin", "skills", "refresh", "scripts", "catchup.py"), "allchats"]
        cmd += [os.path.join(d, "chat.json"), os.path.join(d, "draft.json")]
        cmd += ["--done=gear,film", "--new=gear", "--failed=film", "--later=cam", "--started=2026-11-26T17:50:00Z"]
        out = json.loads(subprocess.run(cmd, capture_output=True, text=True, check=True).stdout)
        self.assertEqual(out["doc"]["chats"]["film"], "failed")
        self.assertEqual(out["doc"]["chats"]["cam"], "later")
        self.assertEqual(out["doc"]["run"], "2026-11-26T17:50:00Z")

    def test_the_references_say_when_and_how(self):
        refs = os.path.join(ROOT, "plugin", "skills", "refresh", "references")
        with open(os.path.join(refs, "chats.md"), encoding="utf-8") as f:
            chats = f.read()
        with open(os.path.join(refs, "database.md"), encoding="utf-8") as f:
            db = f.read()
        self.assertIn("## The summary across chats", chats)
        self.assertIn("the summary across chats (below), Method ideas", chats)
        self.assertIn("python3 catchup.py allchats META.json DRAFT.json", chats)
        self.assertIn("never a bare `[#n]`", chats)
        self.assertIn("`allchats/summary` `{at, run, points:[{h?, t}], chats:{KEY: state}}`", db)
        self.assertIn("catchup.py allchats META.json DRAFT.json", catchup.__doc__)


class TestAttachmentLabel(unittest.TestCase):
    """B104 (#207, helper 5.5): Messenger's own text for an attachment ("One image attached") isn't what the person
    wrote. Rows stored before helper 5.5 hold it as their text: every read of the chunks treats a bare label on a row
    with an attachment (p or a) as no text, and never one on a text-only message."""

    LABELS = ["One image attached", "3 images attached", "One image attached, titled Happy Dance GIF"]

    def setUp(self):
        self.t = tempfile.TemporaryDirectory()
        self.e = Env(self.t.name)
        self.hist = [
            msg(0, "Ana", "hi"),
            msg(1, "Ben", self.LABELS[0], p="91"),
            msg(2, "Cy", self.LABELS[0]),  # a text-only message that reads like a label: as written
            msg(3, "Dee", "See this", p="92"),  # a caption: kept
            msg(4, "Ana", self.LABELS[2], a="https://x.example/g"),
            msg(5, "Ben", self.LABELS[1] + "\n", p="93"),  # whitespace around it doesn't matter
        ]

    def tearDown(self):
        self.t.cleanup()

    def bs(self, al):
        return [m["b"] for m in al]

    def test_bootstrap_reads_a_bare_label_on_an_attachment_row_as_no_text(self):
        self.e.seed(self.hist)
        al = r(os.path.join(self.e.work, "all.json"))
        self.assertEqual(self.bs(al), ["hi", "", self.LABELS[0], "See this", "", ""])
        self.assertEqual(al[1]["p"], "91", "the photo stays")
        self.assertEqual(self.e.msgs[1]["b"], self.LABELS[0], "the stored row itself is untouched")

    def test_build_and_the_pool_read_a_new_rows_label_as_no_text(self):
        self.e.seed(self.hist)
        new = [msg(6, "Cy", self.LABELS[1], h=13, mi=40, p="94"), msg(7, "Dee", "later", h=13, mi=41)]
        run = self.e.run(new)
        pool = catchup._pool(self.e.work, run)
        self.assertEqual(pool[6]["b"], "", "_pool: a row the import stored, not built yet")
        self.assertEqual(pool[2]["b"], self.LABELS[0])
        self.e.build(run, {"newconvs": [{"id": "att1", "title": "Photos"}], "join": {"att1": [6, 7]}})
        al = r(os.path.join(self.e.work, "all.json"))
        self.assertEqual(self.bs(al)[6:], ["", "later"])
        self.assertEqual(al[2]["b"], self.LABELS[0], "a text-only message stays as written")

    def test_rx_sync_and_rx_merge_tolerate_a_work_that_still_holds_a_label(self):
        """a WORK bootstrapped before the update holds the label; the chunks are read without it, which isn't a
        "stored copy differs", and isn't a reaction change either"""
        self.e.seed(self.hist)
        al = r(os.path.join(self.e.work, "all.json"))
        al[1]["b"] = self.LABELS[0]  # WORK as an older bootstrap left it
        w(os.path.join(self.e.work, "all.json"), al)
        run = os.path.join(self.t.name, "rxrun")
        w(os.path.join(run, "chunks", "c0000.json"), {"start": 0, "msgs": self.e.msgs})
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            catchup.rx_sync(self.e.work, run)
        self.assertIn("WORK already matched", buf.getvalue())
        self.assertEqual(r(os.path.join(self.e.work, "all.json"))[1]["b"], "", "WORK's copy follows the read")
        # a real reaction change on the same row still counts, and the label goes with it
        al = r(os.path.join(self.e.work, "all.json"))
        al[1]["b"] = self.LABELS[0]
        w(os.path.join(self.e.work, "all.json"), al)
        ms = [dict(m) for m in self.e.msgs]
        ms[1]["x"] = "1 \U0001f44d"
        w(os.path.join(run, "chunks", "c0000.json"), {"start": 0, "msgs": ms})
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            catchup.rx_sync(self.e.work, run)
        self.assertIn("reactions updated on #1", buf.getvalue())
        # anything else that differs still stops it
        ms[1]["t"] = "edited"
        w(os.path.join(run, "chunks", "c0000.json"), {"start": 0, "msgs": ms})
        with self.assertRaisesRegex(AssertionError, "stored copy differs"):
            catchup.rx_sync(self.e.work, run)

    def test_the_pattern_is_the_helpers_and_the_pages(self):
        """one rule in three places: the same pattern, written the same way"""
        a = os.path.join(ROOT, "plugin", "skills", "refresh", "assets")
        pat = r"(One|\d+) (images?|photos?|videos?|GIFs?|stickers?|files?|attachments?) attached(?:, titled .*)?"
        for f in ("helper.user.js", "page.html"):
            with open(os.path.join(a, f), encoding="utf-8") as fh:
                self.assertIn("/^" + pat + "$/", fh.read(), f)
        self.assertEqual(catchup.ATT_LABEL.pattern, pat)
        # B129 (#254): "<Name> sent 4 photos" is the same in the three places
        sent = r"(.+) sent \d+ photos"
        for f in ("helper.user.js", "page.html"):
            with open(os.path.join(a, f), encoding="utf-8") as fh:
                self.assertIn("/^" + sent + "$/", fh.read(), f)
        self.assertEqual(catchup.SENT_PH.pattern, sent)

    def test_b129_a_photo_groups_sent_label_is_no_text_only_for_its_own_sender(self):
        """B129 (#254): Messenger's "<Name> sent 4 photos" on a row with a photo, named as the row's own sender, is no
        text; without a photo or attachment, or naming someone else, it stays as written"""
        self.assertTrue(catchup._bare_att({"f": "Ben", "b": "Ben sent 4 photos", "p": "91"}))
        self.assertTrue(catchup._bare_att({"f": "Ben", "b": "Ben  sent 12 photos\n", "a": "https://x.example/g"}))
        self.assertFalse(catchup._bare_att({"f": "Ben", "b": "Ben sent 4 photos"}), "no photo or attachment")
        self.assertFalse(catchup._bare_att({"f": "Ana", "b": "Ben sent 4 photos", "p": "91"}), "someone else's name")
        self.assertFalse(catchup._bare_att({"f": "Ben", "b": "Ben sent 4 photos of the trip", "p": "91"}), "more text")
        self.assertFalse(catchup._bare_att({"f": "Ben", "b": "Ben sent a photo", "p": "91"}), "not the plural label")
        self.e.seed(
            self.hist
            + [
                msg(6, "Ben", "Ben sent 4 photos", p="95"),
                msg(7, "Dee", "Dee sent 4 photos"),
                msg(8, "Ana", "Ben sent 4 photos", p="96"),
            ]
        )
        al = r(os.path.join(self.e.work, "all.json"))
        self.assertEqual(self.bs(al)[6:], ["", "Dee sent 4 photos", "Ben sent 4 photos"])
        self.assertEqual(al[6]["p"], "95", "the photo stays")


if __name__ == "__main__":
    unittest.main()
