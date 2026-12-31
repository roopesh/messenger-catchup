# Learnings and adjustments

Platform limits, gotchas, and what was changed because of them.

## claude.ai artifacts
- **No tab → page messaging:** a page opened from a Messenger tab can't receive messages from it. The clipboard plus a user-style paste is the bridge.
- **The page can't read the clipboard** (blocked by its frame), but a paste event (cmd+v) does reach it.
- **The page can't fetch Facebook images** (content security rules), so photos travel inside the paste.
- **The first paste after the page loads often doesn't land.** Click, wait 2 s, click again, then paste.
- **Clipboard race:** if the user copies something between Claude's copy and paste, the page refuses it as invalid. Copy and paste back to back.
- **Skill sharing:** the Share button works only within Team/Enterprise orgs. Elsewhere, upload the ZIP: Customize › Skills › + › Create skill › Upload a skill (needs code execution turned on). Since v1.15.0 it's a plugin instead: add this repo as a marketplace, or upload the plugin ZIP under Customize › Plugins (README › Install).

## Claude in Chrome
- **Calls die at 45 s.** Start long work, then poll in separate calls of 25 s or less.
- **A hidden tab** (`visibilityState: hidden`) stalls scrolling. Mark the run as an error and retry next hour.
- **Tab IDs change.** Look them up fresh each run.
- **The runtime freezes what the database hands back, and a write into it fails silently (B134 #263, contract 0.2.99, found on the B130 bench):** `db.d.ts` says delivered snapshots and their `data()` are frozen, and the page's script isn't in strict mode, so `block.byK[i] = v` on a read does nothing and throws nothing. The database still came out right (the writes went through a separate pending object), which hid it: only the page's own view was wrong. The tests' stand-in used to return changeable copies, so everything passed; it now freezes deeply. Clone a read before changing it (`structuredClone`, `Object.assign({}, x)`).
- **A paste the browser automation drops, and what we know (B130 #255, B63 #77):** the automation's cmd+v fired no `paste` event for some large captures while `navigator.clipboard.writeText` had resolved (Dec 14 and 15, page 11.6, helper 5.6). Plain text of 1.7M characters and 800K of plain ASCII pasted fine, and parts of 87K to 253K, a 547K one-GIF part and a 750K part of JPEGs pasted; the failures followed particular large GIF or webp photos (about 400K, and 750–900K). In #77 (Nov 25) a single photo's base64 never fired a `paste` event, narrowed to a 50-character window, and the same bytes pasted as base64url, with a newline every 76 characters or with spaces; the automation also replaces tool output holding base64 with `[BLOCKED: Base64 encoded data]`. So the paste is dropped by content, not by size, somewhere between the clipboard and the page; the cause is still unproven. The probe of Dec 15 (plan §0, mock data only, Chrome on the checks Mac, facebook.com/robots.txt) was case D3, nothing fails: ten payloads from 50K to 1.23M characters (base64 lined and flat, ASCII, an xmp-like text, plain text, three random seeds) all reached `pbpaste` with the same length and checksum, all fired a `paste` event with the same text, and the 800K and 1.2M ones reached the bench page whole (refused there only by checksum, being mock). It did not cover real GIF or webp bytes, the 50-character trigger window of #77, or a paste through the Messenger tab, so those remain the suspects. `navigator.clipboard.readText` isn't a check: Chrome asks the owner's permission for it on facebook.com, and it reads the system clipboard, which is the part that works. Helper 5.7 checks with a paste on the capture page (the same path the page's paste takes) and splits a capture that fails into parts; `refresh/lastPaste` and `#__copyst` now say which side failed.

## Scheduling tools (checked on the web, Nov 12, 2026; R6)
- **No Anthropic doc names `send_later`, `create_trigger` or `requires_local_device`.** They appear only in user bug reports, and the names differ by app. Hence `references/scheduling.md`: the tools by what they do, used only when visible.
- **Claude Code** ([scheduled tasks](https://code.claude.com/docs/en/scheduled-tasks)): `CronCreate` (recurring or one-shot), `CronList`, `CronDelete`. Tasks fire only while the session is open and idle; one-shots delete themselves after firing and can fire up to 90 s early at :00 or :30; recurring ones expire after 7 days.
- **`ScheduleWakeup` only resumes a self-paced `/loop`.** Outside one it returns a wake time and never fires ([#82633](https://github.com/anthropics/claude-code/issues/82633)).
- **A device-bound task can silently run in the cloud only:** `create_trigger` with `requires_local_device:true` returned "not bound: no_signed_approval — this task will run in the cloud only" ([#92268](https://github.com/anthropics/claude-code/issues/92268)). Check the result text, never assume the tie.
- **A device-bound task is paused for good** (`device_absent`, no notice) the first time it fires while the computer sleeps ([#94415](https://github.com/anthropics/claude-code/issues/94415)).
- **One-shots aren't exactly once:** a fired `send_later` can keep a future `next_run_at` and fire again ([#86903](https://github.com/anthropics/claude-code/issues/86903)); a task's prompt has been delivered twice into one session ([#109016](https://github.com/anthropics/claude-code/issues/109016)); `send_later` can report success while nothing runs when the session's sign-in has expired ([#103724](https://github.com/anthropics/claude-code/issues/103724)). Hence the `armId`.
- **Unattended arms can stall:** for a few days `send_later` and `create_trigger` raised an approval card even in auto mode ([#107454](https://github.com/anthropics/claude-code/issues/107454)).
- **Cost:** a 60-minute `send_later` chain cost about $285 over 9.5 days, mostly prompt-cache rewrites, because wakes at 61–62 minutes always missed the cache ([#104736](https://github.com/anthropics/claude-code/issues/104736)). Hence arming at `every` minus 5 minutes.
- **Cowork scheduled tasks now run remotely** unless they need local apps ([help](https://support.claude.com/en/articles/13854387-schedule-recurring-tasks-in-claude-cowork)). **Claude in Chrome from another surface** needs the Claude Desktop app open and connected ([help](https://support.claude.com/en/articles/12012173)).

## Messenger DOM
- Messages carry `data-message-id`, and the log is `[role="log"]`.
- **Names (checked live Nov 7):** the name line and the `At <time>, <name>: ` label show what Messenger displays: the member's nickname in that chat if one is set, otherwise the **first name only**. The **full name** is the alt text of the sender's avatar, a 28×28 image at the message's left edge, present on nearly every message. Reaction emoji (14–16 px) and "seen" faces are smaller. In about 150 messages, each displayed name mapped to exactly one full name. A nickname shows up as a label that isn't the start of the full name.
- **Reply links** are labeled "Go to replied message". Photo replies have no "Original message:" text, or their first quote line is Attachment/Photo/GIF/Video/Sticker.
- **Status labels** ("Sent", "Seen", "Delivered") leak into message text and are stripped.
- **Emoji at the start of a quote** broke matching; normalization strips them.
- **Date labels** change with age ("Yesterday", weekday, full date). The generic helper derives the weekday from the date and pulls the time out with a regex.
- **Fast scrolling skips messages.** Verify with a second pass and a gap detector.
- **Bringing a far-up photo reply's parent into view was slow** and could fail ("notfound"). The cause was stepping back down from wherever the last click left the view, plus a 2.5 s focus wait. Since helper 1.9: jump to the bottom between replies, and wait up to 10 s.
- **A late focus is not an answer:** a parent that loads after the wait can take focus during the next reply's click. Check that the focused message is from the person the reply names (B38).
- **English UI only.** The labels above are English.

## Userscript and injection
- **Injecting a nonce preload** to bypass page security was refused by the safety system. Dropped in favor of a userscript the user installs.
- **Bookmarklet:** `%` must be encoded as `%25` (`n%10` broke).
- **Jump scrolling:** scroll to the bottom first; otherwise the jump only searches upward.
- **Guard against double install:** `window.__mcHelper` or `data-mc-helper`.
- **The old and new helpers can run side by side** because their names differ (`cc-*` vs `mc-*`).

## Build tool (`catchup.py`)
- **Asserts catch mistakes before any write:** bullet and outcome length, every message in one conversation, backward links, a meta check first.
- **Conversation ID collisions** came up as topics recurred. Use date suffixes (e.g. `weather1106`).
- **Running `build` twice** failed the second assert harmlessly (a bare `AssertionError: []`), and `build` kept no backup (BACKLOG B2). Fixed: `build` copies the WORK it started from to `WORK/prev/`, `restore WORK` undoes one build, and building the same RUN again is refused with a message naming `catchup.py restore WORK`.
- **`links` value `null`** means "no link" (start of a new topic).

## Tooling and process
- **GitHub container jobs (B111):** `actions/setup-python` in a `container:` job hands over the runner's cached Python, built for the runner's Ubuntu (26.04 on `ubuntu-latest` by Dec 2026); in an older image its `ssl` module can't load the image's OpenSSL, so pip can't reach PyPI. Ubuntu's own Python has no `ensurepip` without `python3.X-venv`: `python3 -m venv --without-pip` plus pip's zipapp works. The checkout belongs to the runner's uid 1001, so a container running as root can't use git on it (`--user 1001`). Playwright's image has no `zip`.
- **Some actions were blocked by safety checks:**
  - adding auto-send to a scheduled task's stored prompt (handled in-session instead)
  - local folder access, at one point
  - repo creation through the CLI proxy
- **The session's git proxy is repo-scoped.** It can push to an attached repo but not create one, so the repo was created in the browser, then attached for push.
- **Status timestamps** were sometimes written wrong by hand. Take times from the tool clock, not memory.
- **Measure before shipping:** hand labels showed that clever linkers scored worse than the existing judgment, and saved a regression.

## Keeping copies in sync
- **The helper existed three times:** the file, an HTML-escaped copy inside the page (for "Copy userscript"), and its `jump()` as a URL-encoded bookmarklet. Edits had to be carried by hand until `tools/sync-helper.py` (C2; now `tools/sync.py`, which also makes the setup and replies skills' copies). Since v1.8.0 the page links to the release instead of embedding the userscript (F8), so only the bookmarklet is generated.
- **A userscript pasted into Tampermonkey/Violentmonkey can't update itself:** it has no source URL. Installed from a URL with `@updateURL`/`@downloadURL`, the extension checks for a newer `@version` about once a day. Helpers installed before 1.5 need one manual reinstall from the link.
- **The page writes `meta/chat` too** (import counters, marker choice), not only Claude. Read it fresh before every write and pin the write.

## Page database (runtime contract 0.2.96)
- **No version-checked writes and no transactions:** page writes are last-writer-wins. The only coordination primitive is `doc.acquire({holder, ttlMs})`, a cooperative lease that other callers must also use to respect it.
- **Snapshots can lag or come from cache** (`metadata.fromCache`). Anything that decides *what to write* should `get()` fresh first; snapshots are for display.
- **`update` merges nested objects and replaces arrays**, so the page updating its own `meta/chat` fields doesn't clobber Claude's (and Claude's pinned writes notice the page's).
- **Size limits (contract 0.2.92, checked Nov 11):** a document holds at most 256 KiB of serialized JSON (262,144 bytes; over that the write fails with `invalid_argument`), and a database at most 25,000 documents. Claude's ArtifactData `batch` takes 1–50 writes, each document once, at most 1 MiB in all, and needs `if_version` on every write to an existing document. Anything that grows with the chat must be split across documents: `threading` and `summary` are block collections since v1.17.0 (B43), after the owner's single documents reached 185 KB and 249 KB.
- **Listen to the collection, merge what `current` names.** The page subscribes to the `threading` and `summary` collections, not to their `current` documents, and merges `current` with the blocks it names. A block written before its `current` is ignored until `current` names it, and an old block stays readable until it's deleted, so no snapshot shows a half-written build.

## Photo assets (contract 0.2.92, checked Nov 12)
- **Limits:** an uploaded file is at most 20 MiB, and a page at most 5,000 files and 1 GiB (`assets.list().usage`: `files`, `bytes`, `maxFiles`, `maxBytes`). The file count bit first: the owner's page had 715 files and 38.8 MB on Nov 12, adding about 55 files a day (BACKLOG R13). Day packs (v1.30.0) ended the file limit; the 1 GiB limit is still ahead (R20).
- **Live speed:** about 0.5 s per upload and about 54 KB per photo on the owner's page, so 100 photos take about a minute. Capture size isn't the limit either: up to 400 MB pastes and imports locally in under 3 s (EXPERIMENTS.md §14).
- **Error codes:** `store_unavailable` is the only one `assets.d.ts` says to retry once; treat unknown codes as `upstream_error`. `quota_or_state` means storage is full (or the page is retiring), so "paste again" can never help; `too_large`, `unsupported_type` and `invalid_request` won't change on a retry; `upstream_auth` needs a reload. `rate_limited`: back off, never loop.
- **An upload isn't transactional with any database write.** Write the id into its document right after the upload resolves (the page indexes each photo as it lands), and expect an occasional unindexed file: an upload that landed as the tab closed or timed out. Those, and copies from re-pastes, are why a page can hold more files than indexed photos; `references/photos.md` › Cleanup finds them.
- **A background tab's timers slow down** (to once a minute after 5 minutes hidden), which would look like a stalled heartbeat; Claude keeps the page tab in front while photos store.

## Testing
- **The page can be tested without claude.ai:** give it a stand-in `window.claude.use()` before its script runs (`tests/page.test.js`). The page only needs `db.doc/collection` with `get`, `set`, `update`, `add`, `acquire` and `onSnapshot`, plus `assets.upload`/`list` and `sample`. Uploads are scripted per call (`window.__up`: an error code, a hang, a quota), and the photo timings are shortened through `window.__mcImportTune`.
- **claude.ai allows 64 live listeners per view** (db.d.ts: the 65th calls its error callback with `resource_exhausted`, after which that listener is dead). Until v1.95.0 the page ignored that error: five chats held about 43 steady (10 at boot, 13 for the chat on screen, 4 for each other chat) and opened another 23 or so for a moment when All chats reads every chat (`snapOnce`, four at a time), and the group's comments were the 65th, with no sign on the page (B107 F54). Since v1.95.0 (B124) every listener goes through `listen()`, a refusal shows a notice and a Live connections section in Settings, and one shared listener each for `meta` and `refresh` (the hubs) brings the page to 17 + 2 per chat at rest (41 at twelve chats, peak 49), the worst case inside 64 up to about 14 chats. The runtime keeps an unchanged document the same object across snapshots (db.d.ts), which is how a hub tells it from a changed one without reading it. The stand-in refuses the 65th too (`opts.subCap`, `opts.snapLag` for a round trip, `__rt.refusedListeners()`, `__rt.peakListeners()`). Measured on the real host (bench, B124): 3 writes to an unwatched refresh document gave 3 hub updates, 0 passed on and 0 rechecked, so the host keeps unchanged documents' objects and the identity check alone is enough; and the real host answers the 65th listener with `resource_exhausted` on the error callback, asynchronously after `onSnapshot` has returned (so `listen()` cannot know at the return: its "most at once" counts only listeners that have delivered a first snapshot, never more than 64).
- **Every page write renders twice:** once locally, then again when the database snapshot comes back. Wait for the second render before grabbing elements, or the handle goes stale.
- **Bullets that repeat a call-out are hidden on purpose:** a summary bullet citing the message an open question, answer or deal already shows doesn't appear in the card.
- **`0` is a real message number:** checks like `if m.get('pi')` or `r[0]||r` treat #0 as missing (B7, B11). Compare with `None`/`null` instead.
- **Break things to test the tests:** a mutation pass found a missing test for verify's main guarantee (two passes must agree); see EXPERIMENTS.md §11.

## Open issues
All open issues now live in [BACKLOG.md](BACKLOG.md). The long-standing ones:
- Facebook changes Messenger's markup often; the reader depends on the labels above (R3, F4).
- End-to-end encrypted chats are untested (R5).
- Distant photo-reply parents were slow to reach (F2, fixed in Phase 10).
- One chat per page and loop: since v1.35.0–v1.39.0 a page holds several chats with one schedule (F1 stages A and B); stage C (across chats) is open.
