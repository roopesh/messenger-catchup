# Decisions

Each entry has what was decided, why, and what was rejected.

## Storage and page
| Decision | Why | Rejected |
|---|---|---|
| Store everything in the claude.ai artifact's own DB | Private to the user, no server to run, readable by Claude and the page | Google Sheet; a standalone stack (considered, not built) |
| Chunks of 82 messages (`chunks/cNNNN`) | Keeps each doc small; appends touch one or two chunks | One big doc |
| Every write to an existing document pinned with `if_version` (new block documents have none) | Two refreshes, or the page and Claude, can't overwrite each other | Blind writes |
| Threading and summary are collections of 1,000-message block documents, named by `current` (v1.17.0, B43) | A document holds at most 256 KiB; the owner's single documents reached 185 KB and 249 KB, growing about 20 KB a day each. Splitting by message number bounds every document, whatever the conversations look like (a conversation's bullets split by block too) | A rolling window that drops old summaries (what sessions improvised, losing them); a document per conversation (thousands of tiny documents, and a long conversation still grows); larger blocks (summary blocks reached 124 KB at 2,000 messages before bullets were split) |
| A block's id carries a hash of its content; a changed block is a new document, deleted after `current` stops naming it | A run that stops partway, or a batch the tool applies one write at a time, never changes what the page reads; a retry finds what it already wrote; only the two `current` documents need pins | Updating blocks in place (every block write needs a pin, and an interrupted move of a conversation between documents could lose it) |
| Photos are indexed one by one as they upload, in 500-message block documents `photos/b<start>`; `photos/index` is read, never written (v1.22.0, R2) | A tab closed mid-upload lost every photo that had landed, since the index was written at the end; the single index would also have hit 256 KiB at about 2,500 photos, and rewriting it per photo grows each write. A block of 500 messages with 4 photos each is about 96 KB | One index written at the end (the loss); one index with nested updates (the cap stays); migrating the old index (no need: it's merged under the blocks) |
| Photos stay the original files (owner, Nov 12) | Live photos average about 54 KB, so re-encoding saves little and changes what the user posted | Shrinking them in the helper (canvas, 1280 px JPEG) |
| No cap on photos per run, no splitting a capture into parts, no cap on the photos Claude opens (owner, Nov 12) | Live uploads take about 0.5 s each, a paste of 400 MB still works, and anything a run doesn't finish is owed and backfilled; Claude keeps looking at every new photo, as before | Splitting captures (option C, more steps for no measured need); 10 photos opened per run (some photos only described from context) |
| Owed photos are backfilled by the next run, scanning from just before them, at most 300 messages back; older ones are given up and reported (owner, Nov 12) | No helper change (an existing `full{stops, base}` scan, proven with helper 2.0), no user action, and the scan stays bounded | Report only (photos lost for good); backfill only when asked |
| Claude waits for uploads while the heartbeat moves, at most 10 minutes, stall = two of its own reads at least 60 s apart with no change; it never closes the page tab while they run (owner, Nov 12) | Comparing its own reads needs no clock agreement; 60 s is six heartbeats and a dead tab's lease lapses within it; the cap bounds a run, and the tab left open keeps storing | Closing the tab after 10 s (the loss); no limit (a slow store holds the run) |
| Asset usage recorded with each import, a warning at 80%; deleting duplicates or unused files only on the user's say-so (owner, Nov 12) | The page's 5,000-file limit was the nearest wall (R13; day packs ended it in v1.30.0, leaving the 1 GiB limit, R20); a delete can't be undone | Deleting unindexed files automatically (one may be the only copy of an owed photo) |
| `summary.fromI` is kept, never moved | It records which summaries earlier sessions dropped; the page offers range summaries before it | Removing it (the page would show the dropped stretch as summarized) |
| Settings ⚙ is a list, then a screen per chat or group: two panes on a wide window, one at a time on a phone; tags save on Enter or blur; a chat's photos and a group's Read and Show in All changeable after adding (owner, Nov 27, F43 option C, #109) | One long panel of about 53 controls was "very painful to navigate, read, or act on"; a list with chips shows what differs at a glance, and a screen per entry has room for each setting said once. The open screen lives in page state (no `#hash` or history: the artifact viewer handles navigation itself) | A: one row per chat opening in place; B: tidying the one list |
| Settings live in `meta/chat`, not in the skill | One skill serves any user and any chat | Hard-coded chat URL and names (the original skill) |
| Keep full history; the summary covers only messages after the start point | Old context stays searchable; the summary stays short | Pruning old messages |
| Mark read per conversation, kept in a page-only `meta/read` (`meta/read-KEY`) as `{convId: newest message number when read}`, pruned at `caughtUpI`; a read conversation folds into "Read (N)" at the bottom of Threaded and Summary until a newer message joins it, then comes back "N new since you read it"; Mark caught up also at the bottom of Summary and the top and bottom of Messages (owner, Dec 2, F50 option B with Read (N), #186) | It follows the owner from the Mac to the phone (it's in the db); its own document keeps page writes off `meta/chat`, which Claude writes pinned; a conversation's id lasts across runs, so a new message can bring it back; one field per write (`update`, `{"__delete__": true}` to drop one), so two devices never overwrite each other's marks | A: the buttons only; C: `localStorage` (doesn't reach the phone); hiding read conversations completely; fields in `meta/chat`; per-viewer `data/users/me` (needs the `user` capability, which pages don't declare) |

## Reading Messenger
| Decision | Why | Rejected |
|---|---|---|
| Read in the user's real Chrome (Claude in Chrome) | Uses the user's own Facebook sign-in; nothing to set up | The built-in app browser; any Facebook API |
| Messenger is read-only, except allowed clicks | Safety; the user's account | Typing or sending anything not queued by the user |
| Two passes: scan, then reload and verify by ID | Fast scrolling once skipped 19 messages; verify catches gaps | A single pass |
| No catch-up round for late arrivals | Saves up to 2 × 30 s per run; the next hourly run gets them | Up to 2 extra rounds (used Nov 1–5) |
| Don't take over the Messenger tab when it's open on another chat (since F1: a chat that isn't on the page; Claude moves the tab between the page's own chats) | The user is using it | Navigating it away |

## Moving data
| Decision | Why | Rejected |
|---|---|---|
| Clipboard → paste into the page | The only bridge that doesn't put chat text in a URL; the page checks checksum, overlap and gaps | Claude retyping captures (slow, error-prone); URL hand-off |
| Photos travel inside the paste as original files | Byte-identical, and smaller than screenshot crops | Screenshot, crop, re-upload |
| Import outcome written to `refresh/lastImport` | Claude confirms the import without a screenshot | Reading the toast from a screenshot |

## Threading
| Decision | Why | Rejected |
|---|---|---|
| Messenger's own reply link first (`r`) | Ground truth | — |
| Text replies matched by quote (`rq`): same author + first 20 normalized characters, emoji stripped, latest wins | 348/348 correct; no clicking | Full-text match; clicking every reply |
| Photo replies are clicked or verified (`rg`) | Quotes are empty, and a "latest photo" guess was wrong once | Guessing from the author's latest photo |
| Non-replies are linked by Claude's judgment (`i` answers, `c` continues), and `catchup.py` flags GUESS lines for review | Every scorer tried scored worse than this on hand labels | Shipping the context linker or the continuation rule |
| Fix "loose" messages through display (`convTree`) | The links were mostly right; the page hid them | More link heuristics |
| A conversation that opens on an unlinked message within 5 minutes of the chat's previous message, in another conversation (v1.79.0, B93 #174, the owner's pick "both"): the build warns so the run links it or leaves it as a new topic, and the page shows that previous message faintly as "Just before" | The build fixes new conversations at the source; the page line also covers conversations built earlier, which a link fix can't reach without relinking each one | Only the build warning (old conversations stay mid-thought); only the page line (no real link, so Ask and the summary never learn of it) |
| Big threads are split into focused sub-conversations. **Superseded in v1.53.0 (B64):** one conversation per item or topic, with sub-topics marked as `sections` inside it, since splitting put one item in two cards with overlapping times | Easier to scan | One card per long thread |

## Summary
| Decision | Why |
|---|---|
| One card per conversation; open, deal and answered call-outs inside the card | The old summary tab repeated the thread |
| Bullets ≤ 15 words, outcome ≤ 12, enforced by `catchup.py` | The user hates walls of text |
| Open-question notes add context, never paraphrase the question | Avoids repetition |
| Every message in exactly one conversation; links point backward (asserted) | Nothing is lost or double-counted |

## Helper userscript
| Decision | Why | Rejected |
|---|---|---|
| Optional but recommended | Works without it (Claude injects the same code each run) but is faster, and jump links land exactly | Required install |
| Event bridge plus `sessionStorage` results; start, then poll in calls ≤ 25 s | The tool's JS call times out at 45 s | One long call |
| Generic helper uses new names (`mc-*`) | Can run beside the old `cc-*` helper without clashing | Reusing the old names |
| Late reactions (B69, the owner's choice, Nov 26): each refresh reads reactions again on stored messages back to the catch-up marker (400 messages, 60 s, newest first) and on the open questions and Needs you messages of the last 3 days found by id, with who reacted (20, 45 s); the page updates `x`/`xw` in place | A 👍 the owner gives a question after it was stored never reached the store, so Ask and the build read it as open. A run with nothing new pastes only when the helper's digest of the reactions differs from the last one the page stored (`rxSum`, over the newest N read, so a time cap doesn't make quiet hours paste). A mention the owner answers with their own yes or no reaction leaves Needs you (the coordinator, Nov 26: the owner's reported case was a mention): the page filters it at once in `needsIn`, and the build marks it `answered` (`settle`) so the stored summary agrees; it is never removed | A: only the screen or so before the anchor (minutes-old questions only); B alone (a scroll per message, no wider recheck); pasting the recheck on every run with nothing new |
| A group post's comments are read to the end every time, and a notification's comment and reply ids are checked (v1.81.0, B96 #184, the owner's pick A + C, Dec 2): `groupPost` keeps no early stop at stored comments; `want` ids keep it going, and `missing` makes the run retry once, then say so | A new reply hangs under its top-level comment wherever it sits, so no stored comment says where to stop; a few seconds a post buys mentions read in the run that sees them | B: stop once stored and read comments reach the feed's count; the old stop at the first stored comment |
| Notifications are new by a set of seen keys, the id and the text without "Unread" and the age, the newest 50 (`meta/chat.notifSeen`) (v1.81.0, B97 #185, the owner's pick B, Dec 2) | Facebook moves an updated, aggregated notification back to the top with its old id, so one cursor flipped and could cut off new items; with the text in the key, a re-top that says something new counts once, and the page updates the stored item | A: ids only (a re-top never new again); C: order by age (coarse, and likely list order anyway); one cursor (`notifSeenTo`, kept only for helpers before 5.3) |

## Outbox (posting replies)
| Decision | Why |
|---|---|
| A reply queued with "Reply here" on the private page is the user's authorization to post it | The page is only accessible to the user; they asked not to re-confirm in chat |
| Post exactly the stored text, then verify "Replying to …" and the new "You:" message | No paraphrase; proof it landed |
| Generic skill: auto-posting is a setup choice (`outboxAuto`); otherwise confirm each one in chat | Other users may want the extra check |

## Scheduling
| Decision | Why | Rejected |
|---|---|---|
| Hourly by default | Small backlogs are fast (3 messages ≈ 2 min vs 183 ≈ 17 min) | |
| Claude creates and owns the schedule; the skill walks new users through it | The user doesn't want to manage scheduled tasks | |
| A ladder (v1.21.0, R6): a one-time follow-up into this conversation (the chain); otherwise a recurring task tied to this computer; otherwise manual | Refreshes need the computer awake with Chrome open. A chain runs where Claude in Chrome already works; a device-bound task gets paused after one run on a sleeping computer, so it's second | Two fixed options naming `send_later` and `create_trigger` (pre-1.21) |
| Scheduling tools are named only in the refresh skill's `references/scheduling.md`, each by what it does, and Claude uses only a tool it can see (v1.21.0) | The names are undocumented, differ by app and change; one file to update, and a renamed tool can still be recognized by what it does | Names in SKILL.md; probing for tools by calling them |
| Keep a recurring task only if the tool's result confirms it's tied to this computer; otherwise disable it and the user creates it in the app with "Require this computer" on (owner's call, Nov 12) | A task that comes back "cloud only" can't reach Chrome and would fail every run without telling anyone | Only "create it yourself in the app"; dropping recurring tasks (chain or manual only) |
| Each follow-up and recurring prompt carries a token (`armId`); only the one matching `refresh/schedule.armId` runs, and arming writes the new token with `if_version` before calling the tool. A refused write is read again: only a changed token means another session armed (v1.21.0) | Only ever one chain: duplicate deliveries, late fires, superseded chains and stopped schedules all find a stale id and stop | Checking the app's list of scheduled tasks (fired one-shots can keep a future run time; the listing differs by app or is missing) |
| Live state in its own document, `refresh/schedule`; the user's choice stays in `meta/chat.schedule` (v1.21.0) | Arming must not bump `meta/chat`'s version under a running build's pinned writes | `meta/chat.schedule.nextAt` |
| A refresh the user asked for that finds the chain dead (more than 30 minutes past `nextAt`, inside the chosen hours) asks before restarting it from that conversation; a scheduled run never asks (owner's call, Nov 12) | The user chooses which conversation the chain lives in. A scheduled run that is running is itself proof the chain is alive | Restarting silently and saying so (the design's recommendation); only reporting it |
| No backoff: runs that can't reach Chrome keep the chosen interval; `misses` and `problem` are recorded and reported by the next refresh the user asks for (owner's call, Nov 12) | Catch up as soon as the computer is back | Doubling the delay per miss up to 4 hours (the design's recommendation); stopping after a day of misses |
| A follow-up is armed `every` minus 3 minutes after a run starts, by the run's early arm (v1.23.0; v1.21.0 armed `every` minus 5 minutes after a run ended) | Runs start close to the user's choice (57 minutes apart for hourly). A user report measured most of a chain's cost in prompt-cache rewrites when wakes landed just after the cache expired, and wakes arrive 1–2 minutes late, so even after a run of a minute or two the next start lands inside the cache | `every` minus 5 minutes counted from the start (runs 5 minutes more often than chosen); exactly `every` (a short run then leaves a gap close to `every`, and a late wake misses the cache) |
| An overnight arm is capped at the tool's longest delay; the run it starts lands outside the hours and arms again (PR #39 review) | One follow-up may not reach the window's start | Refusing to arm overnight |
| A chain run arms the next one right after the stale and hours checks, before the refresh, and its end only sets `misses`, and only while `armId` is still its token (owner's call, v1.23.0, BACKLOG R14) | A run that dies mid-refresh still leaves the next one armed. An overlapping next run skips for the lock and supersedes this run's end, so there's one chain and no miss is counted twice | Arming at the end of the run, however it ends (v1.21.0: one write per run, with `misses` known, but a run that died left no follow-up) |
| The Claude Code CLI is a supported surface: one-time `CronCreate` follow-ups, with a warning that the session must stay open (owner's call, Nov 12) | The CLI has Claude in Chrome, and it costs one line | Manual only in the CLI |
| Older modes (`"B"` a recurring task; `"A"`, `"loop"` or anything else a chain or loop) keep running exactly as their own prompt says. The first refresh the user types explains once and asks to switch. On yes the old follow-up, task or cron is cancelled; a recurring task or cron that can't be cancelled is deleted by the user before the new chain is armed, while an old chain switches at once and ends at its next follow-up. No stored `schedule` counts as an older chain; only an explicit `"manual"` makes old messages stale. Never a restart offer from `lastRefresh` (owner's calls after the PR #39 reviews) | No re-setup, and two schedules are never left alive. Nobody knows what armed the owner's `"loop"`, so it can't be converted blind | Converting older modes to `"chain"` on the first arm (the first version: an old task or `/loop` kept firing beside the new chain, and its runs could ask "restart?" unattended) |
| The page's Desktop requirement waits for the next page change (R10); the setup skill and README say it now (owner's call, Nov 12) | One sentence isn't worth republishing every page | `PAGE_VERSION` 2.6 now |
| A missed run is skipped; the next run catches up | No pile-up | |
| Each chat and group has four switches for All chats: the totals (with Mark all caught up), Ask, Stats and By day, and the summary across chats; its card always shows; a group's Show in All became its totals switch (owner, Nov 29, F47 option C with a fourth switch for the summary, #149) | The owner wanted to choose which chats roll up into All, and picked finer control over one switch | B: one Show in All for everything; A: totals only; C with the summary following Ask |
| A refresh that skips a due photo backfill is shown on the page (a notice per chat, from `meta/chat.backfillSkipped`), and a drifted scheduled session is corrected by the owner pasting a correction into it (owner, Nov 29, #153) | Scheduled runs posting into one session built their own scan scripts and a stale note, skipped the backfill twice, and an owed photo aged out unseen; the notice's action is a refresh the user asks for, which follows the skill | A notice with nothing to do (the owner asked what the user would do), editing the routine from here (it's bound to the owner's Mac and needs that device's proof) |
| A scheduled run's time limit is a page setting: 15 (default), 30 or 45 minutes, capped at the schedule's interval less 15 (owner, Nov 28, F46 option A, #136) | A busy run over several chats held chats and the group over at a fixed 15 minutes, and one run patched `catchup.py` to get 40. The owner wants to choose; the cap keeps a run ending before the next one fires (R18) | B: derive it from the interval with no setting (recommended); C: keep 15 |

## Seen in the code, not written down before
Recorded during the Nov 6 handoff review. The reasons are inferred from the code and earlier docs.

| Decision | Why (inferred) | Where |
|---|---|---|
| The page, not Claude, writes chunks and the import counters in `meta/chat` | The paste lands in the page; the page checks and writes in one place, then Claude reads back | `page.html` `importCore` |
| A first import must start at `#0`; later imports must overlap or continue exactly at `lastI+1` | Numbering is the integrity check; any gap is refused | `importCore` |
| Chunks are read back and compared after writing | Proof the write landed before `meta/chat` moves forward | `importCore` |
| Messages that arrive during a run (`extra`) are left for the next run | Keeps scan and verify windows identical; no extra round | `mcVerify`, SKILL step 3 |
| The page carries its own copy of the helper and a bookmarklet | Install by copy and paste from the page, including on a computer without the repo | `#jump-us`, `#jump-bm`. **Superseded in v1.8.0:** the userscript installs from the GitHub release and updates itself; only the bookmarklet stays on the page |
| The generic page has no in-page Refresh button | It needs a scheduled-trigger id and a connector the generic setup doesn't create; refreshes are asked for in chat | `REFRESH_TASK="__TRIGGER_ID__"`, button `hidden`; the dead code was removed in v1.7.3 (C1) |
| Dates are stored per message (`d`) instead of deriving them from weekday names | Weekday labels are ambiguous past a week; the old `meta.dates` map is only a fallback | `mcCapture`, `tsOf` |

## Sharing and repo
| Decision | Why |
|---|---|
| A run files an error it can't resolve on the plugin's repo by itself, after `scripts/issuecheck.py` passes the draft; a matching open issue gets a 👍, not a comment or a duplicate; another user is asked first, kept as `meta/chat.issues` (owner, Nov 28, F45 option A, #140) | The owner wants errors reported without waiting on him. Five ad-hoc issues had named his chats in this public repo, so a check, not good intentions, keeps names, keys and ids out; a reaction keeps repeats quiet. Rejected: B, draft and ask in chat every time (scheduled runs have no one to ask); C, only a prefilled link |
| A generic skill instead of a second user-specific one | One codebase; the original user switched to it too |
| Shared as a ZIP upload | The skill Share button only works inside Team/Enterprise orgs. **Superseded in v1.15.0:** a plugin installed from this repo as a marketplace, which updates itself; the plugin ZIP stays for uploads |
| Private GitHub repo `messenger-catchup` | Source of record; `make-zip.sh` builds the upload. **Since Nov 7 the repo is public** (R8), for real branch protection |
| Every change via PR, versioned, squash-merged, tagged and released (from v1.1.1) | The owner's rule: a reviewable record of every change and a downloadable ZIP per version |
| One release version (`VERSION`, semver) for the whole skill; `PAGE_VERSION` and the helper version stay separate | Component versions trigger republish or reinstall for users, so they move only when that part changes |
| The userscript installs from `releases/latest/download/helper.user.js` and updates itself (v1.8.0) | No more "reinstall the userscript" on every helper change; the page loses a 30 KB embedded copy | Owner accepted the trust trade-off: whoever controls the repo's releases controls code on facebook.com. Releases come from `tools/release.sh` on protected `main` |
| Component minor versions stay one digit (1.9 → 2.0) | Read as decimals, `1.1` = `1.10`. The live page was at 1.1, so `PAGE_VERSION` 1.10 could have skipped its republish | Test-enforced |
| `SKILL.md` holds only what every refresh needs; the rest lives in `references/*.md` read on demand (v1.9.0) | Claude reads `SKILL.md` on every run, hourly with the loop. Cutting 31.8 KB to 19.4 KB saves about 3k tokens per refresh, more than all page-size costs combined | Text moved verbatim (checked line by line). The outbox rules, the only part that posts, are read in full before any row is handled. Hard rules stay in `SKILL.md` |
| Full names come from each sender's avatar alt text; `f` stays the name Messenger shows (v1.10.0) | Messenger prints only nicknames or first names. The avatar is the one place a full name appears on every message. Replies and the outbox must match what Messenger shows | Display rule set by the owner: first name, full name when a first name is shared, "nickname (name)"; **changed in v1.42.0 (B59)** to "Full Name (nickname)" wherever a full name is known. Names stay in each user's database (`people/index`, `fn`), never in the repo |
