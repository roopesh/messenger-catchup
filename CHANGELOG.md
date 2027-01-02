# Changelog

One entry per release. Every merged PR is a release: it bumps `VERSION` and adds an entry here (see [CLAUDE.md](CLAUDE.md) › Versioning). Newest first. Component versions (`PAGE_VERSION`, helper) are noted when they change.

## [1.101.2] - 2027-01-02
**The sim's clipboard cases can no longer read another case's copy** (B147 #286). PATCH. Tests only: page 12.3 and helper 5.9 unchanged, nothing changes for users.

### Fixed
- **H-P3 and H-P5 (B130) failed when another case copied between their copy and their paste (#286).** Cause, proven: the clipboard is one per browser process, shared by every browser context in it (a `writeText` in one context was read by another context of the same browser, and not by a second browser), and the sim runs its cases in parallel contexts of one browser. Reproduced first on the old sim with four copies of each case running together (`SIM_JOBS=8`): `FAIL H-P3: a clipboard that changed after the copy reads COPY FAILED: the paste check got 1 of n chars (COPY FAILED: the paste check got 0 of 136267 chars)` and the group case (H-P5) timing out at 30 s on `CHECKED`, in all three runs. Fix: a case takes `sim(name, { own: true }, fn)` and the runner launches a browser for it alone (its own clipboard) and closes it when the case ends, crashed or not. No fixed wait, no retry, no lock. After the fix the same overlap passed five runs in a row (56 checks each).
- **The runner fails a shared-browser case that uses the clipboard.** A case without `own: true` whose source names `clipboard`, Ctrl/Cmd+V or the page's copy button fails by name, so a new clipboard case can't bring the race back.

### Docs
- `docs/STATUS.md`: release line; the test-suites section says which cases take their own browser. `docs/BACKLOG.md`: the #286 row and section removed (it was numbered B145, which collides with a finished board card); B146 added for #288 (the installed helper doesn't update itself).

## [1.101.1] - 2027-01-01
**Tests no longer wait a fixed time for the page or the helper** (B143 #278, #285). PATCH. Tests only: page 12.3 and helper 5.9 unchanged, nothing changes for users.

### Fixed
- **B108 read 0 on CI under load (run 53229057920, PR #284), and the same mistake was in many other tests (#285, #278).** A test that reads the page straight after an import, a paste, a click or a reload, or waits a fixed time and then asserts what it waited for, is right only while the machine is quiet (CLAUDE.md: a timing-dependent test is a bug in the test). Audited every `waitForTimeout`, `sleep` and `setTimeout` in `tests/page.test.js` and `tests/sim.js` (the list, by line on `main`, is in the PR). Reproduced first, on the old tests: with every fixed wait set to 0 the page suite failed 8 checks and the sim 2; with every short page timer delayed by 100 ms (`PAGE_TIMER_DELAY`) the page suite failed 24 checks (B69, F50, F1 PG5, B124, G1-02, F1 DM5/DM6, F62, the photo-pack sweeps S1, R1, R4, R5, V1, V2, V6, K11 to K13); with the installed helper starting 1.5 s late (`SIM_HELPER_DELAY`) the sim failed 201. After the fix all of them pass, the page suite also at 250 ms, and three `npm test` runs in a row under 12 busy CPU loops passed (2189 checks each).
- **Page tests.** Every fixed `waitForTimeout` and `sleep` that was followed by a read of what it waited for now waits for the page to finish reacting: `pageQuiet(p)` (two animation frames, then no short timer or frame the page set is still to run, on two reads in a row; tracked by an init script in `open`), `pageFrames(p)` for Views and Ask history (a timer there re-arms forever), or the condition itself with `until` (the heartbeat renewing the lease, the range applying after its 1.2 s pause, a rebuild saved, a chat added, the leftover sweep's third check). `paste`, `mcPaste`, `viaButton`, `mcNav`, `mcPick` and `mcSet` end by waiting for the page, so every read after an import is safe (the B108 pattern). Loops that sent several writes in a row now wait for each one to be heard (B124, DM5/DM6 adding 12 chats).
- **Sim.** The waits after a load before a bridge command, and before asserting `data-mc-helper` (case A, HP2 and the others), wait with `helperUp` (`waitForFunction`, 10 s); the mock's 300 ms send, a jump's start, the first post's start and the Reply bar opened by a link are waited for by their state.
- **Kept**, each with a comment or in the PR's list: the short real waits that prove something does not happen (a second answer, a second upload, a save after the 1.5 s pause, a rebuild during a refresh, a pack while a lock is held), and the poll loops that already check a condition.

### Tests
- New `PAGE_TIMER_DELAY=ms` (page suite) and `SIM_HELPER_DELAY=ms` (sim): diagnostics, off by default, that make a test that doesn't wait for the page or the helper fail every time instead of on a busy runner. Both suites pass with them on.
- Found, not fixed here: the sim's clipboard cases share one clipboard while running in parallel (B145, #286).

### Docs
- `docs/STATUS.md`: release line; the test-suites section says how waits are done and names the two knobs. `docs/BACKLOG.md`: B143 removed, B145 added.

## [1.101.0] - 2027-01-01
**Typing in a reply box no longer stalls while photos pack** (B141 #273). MINOR. Page 12.3; helper unchanged (5.9).

### Fixed
- **B141 (#273), every keystroke in a reply box stalled while the same tab packed a day's photos (Dec 23, page 11.9; the device was an iPad).** Cause: packing 3 days redrew Messages and Summary 16 times (every write to the `photos` documents redrew them, though only the repoint changes what they draw, and the storage count written after each step rebuilt the whole page), each redraw costing more as the chat grows (about 0.06 s at 3,000 messages, 0.26 s at 12,000, 0.64 s at 30,000 on a cloud test machine; an iPad is slower), and nothing paused packing for the reader: on Dec 23 the reply was queued between two parts of a day, so the owner typed while a step was already running.
- **Packing waits while a reply box is open** (owner's pick A, Jan 1, 2027). From "Reply here" (or "Comment here") until Cancel or Queue, focused or not: a step starts nothing, and a step already running stops at its next safe point (between two photos, before each upload, before the repoint; a pack it stored is deleted, parts already repointed keep their originals' deletes). It's a wait, not a failure: no error is recorded and the backoff doesn't grow; it tries again a minute after (the Photo storage box says "Waiting: a reply box is open."). Ask's question box, Settings fields and the import box don't pause packing.
- **The lists redraw once per pack step, in every open copy.** The `photos` listener draws Messages and Summary only when the slots, previews or GIFs changed (`photoSig`); a write of `photos/packs`, the reclaim record or `photos/swept-*` draws nothing. During this tab's step a changed signature is drawn once, before the step deletes originals or when it ends. No timer is involved.
- **The storage count no longer rebuilds the page.** A `meta/chat` write of only `assetUsage` updates Storage and Photo storage, and nothing else.
- Measured in the new test T1 (a 3-day pack on this branch): Messages drawn 3 times and Summary 3 times (on `main`: 12 and 12), the page rebuilt 0 times (on `main`: 3), with the storage count written 3 times. A photo repointed by packing shows a second or two later than before (until its step's flush).
- **The release alone doesn't put 12.3 on the owner's page.** Their page reaches it only through a run's page update, which scheduled runs skip today (B144, #279), so the live check stays open (L1). The worst wait on an iPad was never measured (no iPad in the test setup); if typing there still stalls once the page is on 12.3, desktop-only packing (offered Dec 26, not picked) is the owner's call on a new card.

### Tests
- `tests/page.test.js`, section `packs5`, T1 to T5, each failing on `main`'s page: T1 (redraws and rebuilds per 3-day pack, and the lists show the packs), T2 (another copy's `photos/packs` and `assetUsage` writes draw nothing; a changed slot draws once; `assetUsage` with another field still rebuilds), T3 (a box open before the step: nothing packed, the box keeps its text and focus, the day packs after Cancel with no error), T4 (a box opened while an upload is held: the stored pack is deleted, no error, no pack work or redraw per keystroke while the box is open; after Queue the day packs), T5 (a sweep batch waits too). Counted on the page's own clock, no fixed waits.
- `tests/page.test.js`, B108: its Needs you count was read right after the paste, before the page drew it from the snapshot (it read 0 on this PR's first CI run, 4 sections at a time); it now waits for the count to show, for both reads.

### Docs
- `docs/STATUS.md`, `docs/ARCHITECTURE.md` (Day packs), `docs/DECISIONS.md` (B141), `plugin/skills/refresh/references/photos.md`, `docs/BACKLOG.md` (B141 removed; an L1 live check), `docs/plans/B141.md`.

## [1.100.0] - 2027-01-01
**`catchup.py` says the page-update and helper steps a scheduled run skips** (B144, Refs #279). MINOR. Page 12.2 and helper 5.9 are unchanged.

### Changed
- **B144 (#279), `scan-args` prints a required step when the page or the run Chrome's helper is behind.** The owner's scheduled runs no longer re-read `SKILL.md`: they work from their own scripts and notes, so the page-update step and B138's helper check never ran (Dec 31: `meta/chat.pageVersion` still 11.9 while the skill shipped 12.1, the run Chrome still on helper 5.2). `catchup.py scan-args WORK RUN HELPER`, which every run calls, now adds a first JSON key `required` (short plain strings) and prints the same lines on stderr first, each prefixed `REQUIRED: `, when (a) `meta/chat.pageVersion` is older than `PAGE_VERSION` in `assets/page.html` (number by number; an unreadable or missing one counts as older; a newer one prints nothing, `references/updating-the-page.md` covers that) or (b) HELPER is older than the shipped helper `@version` (`helper-check`'s logic, now shared; `none` = injected prints nothing). The lines say the step is not optional and what the report says (`page updated to X`, `injected helper X over installed Y`). `build` prints the page line on stderr too (RUN's `meta/chat` is already loaded there). With nothing behind, stdout is byte-identical to before.
- `SKILL.md` gets one clause at step 3 (`REQUIRED:` lines are steps); the detail is in `references/updating-the-page.md` and `references/helper.md` (and the replies skill's copy of the latter).

### Tests
- `tests/test_catchup.py` (`TestScanArgs`, eight `B144:` cases): an older page and helper 5.2 give `required` first plus the stderr lines; only what is behind is required; nothing behind prints nothing and the JSON line is unchanged; versions compare number by number (5.10 against 5.8, 12.10 against 12.2); a newer page prints nothing; unreadable or missing versions count as older; `build` says the page line on stderr and its stdout is unchanged; the command line prints the lines on real stderr. The shipped versions are pinned in the tests, so they don't move with the next release.

### Docs
- `docs/STATUS.md`, `docs/BACKLOG.md` (an L1 live check), `plugin/skills/refresh/references/updating-the-page.md`, `plugin/skills/refresh/references/helper.md`.

## [1.99.1] - 2027-01-01
**The board agent reads comments on GitHub issues** (refs #279). PATCH. Text only. Page 12.2 and helper 5.9 are unchanged.

### Changed
- `.claude/agents/mc-board.md`: a board check reads each open issue's comments (`gh issue view N --json comments,updatedAt,state`), in full for every comment newer than the last check. A new comment from the owner or a scheduled run is an unanswered note: quoted verbatim in the report, put on its card, and raised as a board question if it needs the owner. The report also lists open issues whose work has shipped and issues closed by a PR whose card is not updated. GitHub stays read-only for the agent (the PR's `Closes #N` closes issues at merge; the main session closes any left over). Cards stay short and plain.
- `.claude/skills/mc/SKILL.md` (the `board` verb) and `CLAUDE.md` (Check the board): the triage covers new comments on open issues too.

### Docs
- `docs/BACKLOG.md`: row B144 for #279 (scheduled runs skip the page-update and helper-injection steps), with the owner's picks (build the `scan-args` text fix, no one-time republish); row B141 corrected (the owner re-picked A: Claude builds it as a Big item). `docs/STATUS.md`: release line.

## [1.99.0] - 2027-01-01
**A scan and the verify turn the mouse wheel when Messenger answers only that** (B140 #272). MINOR. Page 12.2 (only the generated helper version and jump bookmarklet), helper 5.9.

### Fixed
- **B140 (#272), a scan, the verify after the reload, `people` and a jump stall at the top of what has loaded in a chat whose history answers only wheel input.** Live (helper 5.2, Dec 24 to Jan 1): `full` failed with `err:"stalled"` at about 75 to 135 messages loaded, `stallAt {scrollTop:0, spinner:false}`, after 1 to 3 nudges, while a script turning the wheel (`deltaY -800` plus `scrollBy(0,-800)`) loaded hundreds of older messages in the same tab; since Dec 31 the verify after the reload stalled the same way (windows of 100 to 180), and a wheel pre-scroll stopped helping above about 130 messages. Helper 5.9 sends a wheel turn (a `WheelEvent` with `deltaY -800`, with the page's window as `view` when the helper's sandbox allows it, plus `scrollBy(0,-800)`) when the list goes quiet at the top (every 2nd quiet step: nothing new, no movement, no spinner) and with each scan nudge. Once a turn has brought older messages, it keeps turning the wheel every 0.7 s while the list is within 3 screens of the top, for the rest of that command. It is in `mcScan` (the main loop, the recheck step, the reactions read again by id), `mcVerify` (both passes share one state), `mcPeople` and `mcJump` (its own inline copy, so the jump bookmarklet stays self-contained). The scan, verify and people results carry `wheel: {on, turns}`. A chat whose top loads by scrolling never turns wheel mode on. Not changed: groups, `quoteFurther`, `bring`, `capture`, the scan's stall, top and nudge rules, and the run's steps (`SKILL.md`, `catchup.py`).
- **The release alone does not put 5.9 on the owner's run Chrome.** Its installed helper is still 5.2 (Tampermonkey has not taken an update), and a run reaches 5.9 only by an update or by injecting the shipped copy (B138's `helper-check`, which scheduled runs skip today: #279). The live check stays open in BACKLOG L1.
- **#281, the page suite failed on `main` from Jan 1, 2027 (not part of B140).** The page shows a day's year when it isn't the current year, and the By day fixtures are dated Oct 2026 (F27 BD13, F24 BD1 twice, K4). `bdOpen` now runs those pages on a clock set to Oct 5, 2026 (as `dsOpen` already did) and K4's pattern takes an optional year. The rest of `tests/` was audited for the same dependency and run under a fake system clock on Jan 1 and Jun 15, 2027 (see the PR).

### Tests
- `tests/mock/messenger.html`: `mock_stall=wheel` (older history loads only on a wheel turn up at the top; no spinner; scrolling by script asks for nothing).
- `tests/sim.js`, five `B140:` cases: a scan over a wheel-only top, rechecks included (79 new, gap 0, 20 reactions read again); the verify after the reload (60, gap 0, prefix the same); `full` through scan, reload, verify and capture on 180 messages (a window of 173); `people` (in Tampermonkey's sandbox mode) and a jump up a wheel-only chat; and a control: a normal chat scans the same and the wheel mode stays off. All five fail on helper 5.8.
- `tests/test_tools.py`: `references/helper.md` › Scan results names `wheel` and "helper 5.9, B140".

### Docs
- `docs/STATUS.md`, `docs/ARCHITECTURE.md`, `docs/DECISIONS.md` (B140), `plugin/skills/refresh/references/helper.md` (the `wheel` field, Versions), `docs/BACKLOG.md` (B140 removed; an L1 live check), `docs/plans/B140.md`.

## [1.98.0] - 2026-12-31
**A run injects the shipped helper over an older installed one** (B138 #269, #274). MINOR. Page 12.1 and helper 5.8 are unchanged.

### Changed
- **B138 (#269, #274), a refresh run no longer keeps using an installed helper that is older than the one the skill ships.** Step 2's helper check now runs `catchup.py helper-check V` (V is `data-mc-helper`, or `none`): `use` for an installed helper that is as new or newer, and `inject` (with a `line` for the report, for example "injected helper 5.8 over installed 5.2") for none, an older one, or a version that isn't `major.minor`. The versions compare number by number (5.10 is newer than 5.8, never as a decimal or a string). On `inject` the run injects the shipped copy by `references/helper.md` › Injecting, which now covers an older installed helper too (each step, never `full`: its reload brings the installed copy back). The Chrome's entry in `meta/chat.versions.browsers` keeps the installed version, so the page still shows which Chrome is behind. Why: a Chrome stuck on 5.2 failed 14 scheduled runs in a row on Dec 20 (#269) and refused two approved replies on Dec 25 (#274); its Tampermonkey never took the update. The reference copy in the replies skill is synced (`npm run sync`); the replies skill itself still uses an older installed helper (B142, #276).

### Added
- `catchup.py helper-check` and its tests (`TestHelperCheck`): an older, equal, newer, missing and unreadable version, the number-by-number compare, and the command line.
- `tests/sim.js` case B138: the real 5.2 file of v1.80.0 installed, the shipped helper injected over it answers `ping` and `selfcheck` alone (one answer each), scans, and after a reload the installed copy returns and the steps inject again. `tests/test_tools.py` checks the SKILL.md step and the helper.md text.

## [1.97.0] - 2026-12-31
**Mark read on the thread lines, no "Just before" over a deliberate new topic, and selfcheck judges each reply by its own quote box** (F62 #271, B139 #270, B137 #268). MINOR. Page 12.1, helper 5.8.

### Added
- **F62 (#271), Mark read on the "Show the thread (N)" line** (`page.html`: `convCard`, `needThread`): the label moves into a `span.thr-lab` and `readBtn` sits beside it, shown when the conversation can be marked read or is read (Mark unread inside Read (N)), on a Summary card's line and on each thread line under Needs you (named lines too). A click marks or unmarks and never opens or closes the thread (`readBtn` stops the click); the toggle handlers write the span, so the button survives an open and a close. This puts back the hand edit of page 11.9 that page 12.0 dropped on the owner's page. `details.thr > summary` is now `width: fit-content; max-width: 100%` (it was `max-content`, which made a long named Needs you line push the page sideways at 390 px), with `button.mread { margin-left: 10px; vertical-align: 1px; }`.

### Fixed
- **B139 (#270), "Just before" shows over a conversation the build started as a new topic on purpose.** A `null` in a run's `links` (a message that starts a new topic and answers nothing) is now recorded in a new optional `threading` field, **`roots`** (a sorted list of message numbers in `threading/current`; absent until the first one; no layout change), by the build and by `relink` `{"i": null}`; a relink to a parent removes it, and `bootstrap --rollback` trims roots above the rolled-back message. `ctxLine` skips `justBefore` for a conversation whose first message is in `roots`, in Threaded and on the Summary cards. Unreviewed openers keep "Just before"; conversations built before this release have no root until a `relink` `{"i": null}` says so. The B93 WARN's last sentence now says how to confirm a new topic ("set "links" {"i": null}, restore WORK and build again: the page then shows nothing above it"), where it used to read as "leave it" and kept the line the owner objected to. `references/writing-the-build.md` and `references/database.md` match.
- **B137 (#268, a regression of #171), selfcheck stops a run as "Messenger changed" when the last screens hold only photo replies** (helper 5.8, `mcSelfcheck`): each reply is judged by its own "Go to replied message" link. One whose link holds only a picture (its parent is a photo or GIF) is a photo reply and carries no quote, so only replies without a picture are expected to carry "Original message:"; the look up to 2 screens further runs only when text replies show none, and text replies that lose their quote (a real Messenger change) still stop the run. `counts.photoReplies` says how many replies were not expected to quote. A helper older than 5.8 keeps the old rule: `references/troubleshooting.md` and `references/helper.md` (Versions) say to scroll up a few screens and run `selfcheck` again before stopping.

### Tests
- New page section `threadLineRead` (F62-1 to F62-6): the line's span and button, the button marking and unmarking without opening the thread (Summary, Read (1), Enter from the keyboard), the label still opening and closing the thread, the Needs you lines (named ones too), the button present exactly where the card head has one, and a long named line at 390 px with no sideways scroll. Each existing test that clicked a thread's summary now clicks its `.thr-lab`, and the layouts section's comparison with the last release's page hides the new button. Page `messagesView` B139-1 to B139-3: no "Just before" over a root in Threaded and on Summary, kept over an unreviewed opener, unchanged for a root that isn't the first message. No new `waitForTimeout`.
- Helper `sim.js` "selfcheck looks further for a quote (B91, B137)": the mock draws a photo reply's parent as an `<img>` inside the link (`mock_mediareply`; `mock_mediatext=1` keeps text replies with no quote); cases 1 to 4 now pass with no look further and case 5 still stops with the look; `counts.photoReplies`. Cases 1 to 5 fail on helper 5.7.
- `catchup.py`: `roots` from the build and `relink`, cleared by a relink to a parent, trimmed by rollback, kept through `layout_docs`, `merge_threading`, bootstrap and the next build, the WARN's new sentence (`TestOpensMidThought`).

### Docs
- README, `docs/STATUS.md`, `docs/ARCHITECTURE.md`, `docs/DECISIONS.md` (B139, B137), `docs/BACKLOG.md` (B137, B139 and F62 removed; an L1 bullet), the refresh skill's `references/writing-the-build.md`, `database.md` (and the setup and replies copies), `helper.md` (and the replies copy) and `troubleshooting.md`; `docs/plans/B137-B139-F62.md`. The refresh `SKILL.md` is unchanged (19,971 bytes).

## [1.96.0] - 2026-12-31
**A paste the page ignores says so, every capture is checked by a paste, a big capture goes over in parts, and "<Name> sent N photos" is no text** (B130 #255, B129 #254, B134 #263). MINOR. Page 12.0, helper 5.7.

### Added
- **B130 (#255), the page says what it ignored** (`page.html`: `ignoredPaste`): a paste outside a text box that isn't a capture (an empty clipboard, plain text, JSON of another kind) toasts "Not imported: the clipboard isn't a catch-up capture (N characters, starting “…”)." (or "the paste held no text") and writes `refresh/lastPaste` `{at, src:"paste", state:"ignored", len, kind}`, never the text, so a run can tell "the paste arrived but wasn't a capture" from "it never arrived". No new listener (the page is near claude.ai's 64-listener cap, B124).
- **B130, the helper checks its copy** (helper 5.7: `capPage`): COPY CAPTURE is followed by one paste on the capture page in the Messenger tab. `#__copyst` reads "CHECKED n chars" when what arrived is exactly what was copied, "COPY FAILED: the paste check got m of n chars" when it isn't, and stays "COPIED n chars: paste here to check" when no paste arrives. The refresh skill's step 4 pastes on the page only after CHECKED. A group capture is checked the same way. Not `navigator.clipboard.readText`, which asks the owner's permission on facebook.com and reads the system clipboard, not what a paste delivers.
- **B130, a big capture goes over in parts** (helper 5.7, page 12.0, `catchup.py`): `scan-args` passes `partMax` (750000 characters, `PART_MAX`) and prints a `PARTS:` line. A capture longer than that is split: part 1 holds every message, the reactions and as many photos as fit; each later part holds more photos and just the stored messages they belong to. Each carries `part` `[k, n]`; part 1 lists the later photos in `phlater`, which the page keeps owed (one try per run, never in `retry`) until their part comes. The toast and `refresh/lastImport.msg` start "Part k of n: " and say "N photos come in the next parts (#…)". The button reads COPY PART k of n. A new bridge command `parts` (`{}`, `{split:true}`, `{skip:true}`, `{part:k}`) splits a part whose check fails or skips a one-photo part, so one bad photo costs only that photo. `references/troubleshooting.md` › Parts has the procedure; `references/first-run.md` passes `partMax` to a first capture.

- **B130, the probe and what it settled** (plan §0, Dec 15, mock data only): case D3, nothing failed. Ten payloads from 50K to 1.23M characters reached the clipboard whole, fired a `paste` event with the same text on a facebook.com page, and the 800K and 1.2M ones reached the page whole. `PART_MAX` stays 750000, the largest real part known to paste. **The cause of #255 is still unproven**: the probe did not cover real GIF or webp bytes, #77's 50-character trigger window or a paste through the Messenger tab. This release is the visible notice, the copy check and the parts fallback, not a proven fix of the cause; `docs/BACKLOG.md` › L1 gathers the live evidence.

### Fixed
- **B129 (#254), a photo group's "<Name> sent N photos" label is no text** (helper 5.7, page 12.0, `catchup.py`): the reader, the page's import and every read of stored rows treat `<Name> sent N photos` on a row with a photo or attachment as no text when `<Name>` is the row's own sender, as for "N images attached" (B104); a text-only message that reads so, or one naming someone else, stays as written. A reply queued on such a row before the update still counts as a photo reply (`ATT_SNIP`). The stored rows are cleared once on the owner's page after the release (not part of the repo).
- **B134 (#263), the page wrote into database reads the runtime freezes** (`page.html`): claude.ai's runtime freezes what it hands back (`db.d.ts`, contract 0.2.99: "Delivered snapshots and their `data()` are frozen ... don't mutate ... clone a body before editing it"), and the page's script isn't in strict mode, so a write into one fails silently. `planPhotos` wrote owed slots, tries and ids into the blocks it read, and `writeOwed` set `photosOwed` on the home chat's `meta/chat` read. Over an existing `photos/b0` the database came out right (the writes go through `pend`), but the page's own view never saw the owed slot: no try, nothing in `later` ("comes in the next part"), `photosOwed` unwritten after part 1, and `owed` and `photosOwed` stale after part 2. Found on the PR's bench (S5, S6). `planPhotos` now clones each block, `importCore` gives the plan a `meta/chat` copy it can change, and the Photo storage switch replaces `S.meta` rather than writing into it. The same pattern was on main since the photo-owed work, so after an interrupted upload `photosOwed` could miss owed slots (a possible cause of #169).
- **Found while testing parts: a part imported before a later one no longer gives that part's photos up.** The page gave up any owed photo more than 300 messages behind the store's end that the capture didn't hold, so part 2 of a long first capture would have marked part 3's photos "gave-up". A slot owed by an earlier part of the same run is now left owed.

### Tests
- `ignoredPaste` (PB1 to PB5: toast and `lastPaste` for text, empty and other JSON, a text box untouched, a long paste cut at 40 characters); `captureParts` (PP1 to PP8: part 1 with a later photo owed, part 2 stores it, the same part again counts no second try, a backfill brings a part that never came, part 2 first is refused with its part, no `part` imports as before, three parts over a long store keep the last part's photo owed); `attachmentLabels` (B129-P1: a photo row, a text-only row and another name; stored rows read as none).
- **The page tests' stand-in runtime freezes what its database hands back**, deeply, as claude.ai's does (`get()`, listener snapshots and `data()`), so a write into a read fails a test instead of passing. Under it the suite found the photo-owed writes above and the photo-storage switch (K7) writing into `S.meta`. New `captureParts` PP8: part 1 over an existing `photos/b0` on the home chat (tries, `later`, `photosOwed` n 1), then part 2 (`photosOwed` null, `owed` empty); it fails on the page before the fix.
- Helper `sim.js`: B130 (H-P1, H-P2: parts carry everything once, each at most `partMax` unless one photo; H-P3: CHECKED and COPY FAILED by a real paste, the button relabelled for the next part; H-P4: `parts` split, skip, point back and state; H-P5: a group capture is checked, `parts` there is single); B129 (a label on a photo, a text-only one and another name).
- `catchup.py`: `scan-args` partMax and the PARTS line; `_bare_att` with `SENT_PH`; the pattern is the same in the helper and the page. Repo: `first-run.md` names `partMax`, `troubleshooting.md` has Parts, step 4 waits for CHECKED.

### Docs
- README, `docs/STATUS.md`, `docs/ARCHITECTURE.md`, `docs/DECISIONS.md`, `docs/LEARNINGS.md` (what is known about the dropped paste; the cause is unproven), `docs/BACKLOG.md` (B129 and B130 removed; an L1 bullet), the refresh skill's `SKILL.md` (step 4, 19,971 bytes), `references/troubleshooting.md`, `photos.md`, `helper.md`, `database.md` (and the setup and replies copies), `first-run.md`, `groups.md`; `docs/plans/B130-B129.md`.

## [1.95.0] - 2026-12-15
**The page stays inside claude.ai's 64 live connections, and a refused one says so** (B124 #248). MINOR. Page 11.9; helper unchanged (5.6).

### Fixed
- **B124 (#248), a chat costs 2 live listeners on All chats instead of 4, the page 6 at boot instead of 10, and a listener claude.ai refuses shows a notice.** The page read every `meta/*` and `refresh/*` document with a listener of its own: 5 chats held 43 live listeners at rest and 12 would have held 71, so the 65th, which claude.ai refuses with `resource_exhausted` (silently: the page ignored the error), left part of a chat not updating. Now:
  - **Two shared listeners (hubs)**, one on the `meta` collection and one on `refresh`, feed every `meta/*` document the page shows (`meta/chat`, each chat's `meta/chat-KEY`, `meta/needs(-KEY)`, `meta/read(-KEY)`, `meta/marks`) and the four `refresh/*` ones (`status`, `schedule`, `skipped`, `runs`) to the same handlers as before, calling a document's handlers only when that document changed (the runtime keeps an unchanged document the same object, so that is one `===`; a changed one is compared as JSON). A hub also hears the import's heartbeat, a snapshot every 10 s during photo storing, and passes nothing on for it (nothing redraws). A snapshot from the cache never reports a document as deleted.
  - **At rest the page holds 17 + 2 per chat (+ one per live group not on screen, or per chat with Done marks) live listeners** (+ 2 for a group on screen); All chats' first load opens up to 4 more for a moment. Twelve chats peak near 49 of the 64 (41 at rest); the worst case fits about 14 chats.
  - **Every listener goes through one function, `listen()`**, which counts the live ones. When claude.ai refuses one, a notice says "Part of this page isn't updating: claude.ai allows 64 live connections per page and refused N (…). Reload the tab; if this comes back, ask Claude to report it." Its Dismiss is for this tab only (nothing is stored).
  - **Settings › For all chats › Live connections** shows how many of the 64 the page holds and the most at once, any refused (and which), any stopped by another error, and what each shared listener heard (updates, passed on, rechecked). "Most at once" counts only listeners claude.ai accepted (those that have delivered their first snapshot), never the refused ones, so it never passes 64: claude.ai answers the 65th with its error after `onSnapshot` has returned, and a count taken at the return would have shown 78 at 30 chats.
- No database layout change, nothing a run writes changes, no run text or helper change.

### Tests
- New sections `listenCap` (twelve chats: 41 live at rest, the host's peak 49, none refused; `main`: 66 refused; the page's own most-at-once never passes the host's), `listenWarn` (the notice, Dismiss for this tab, the Settings lines, "most at once" at most the 20 the host allows there, one `.onSnapshot(` in `page.html`), `hubs` (each document reaches only its own handlers; late registration; a cached first snapshot; a handler that throws) and `hubBeat` (ten heartbeats: 10 updates heard, 0 passed on; with `freshDocs`, 40 JSON rechecks, 0 passed on).
- The stand-in: refs carry `path`; an unchanged document keeps its object across snapshots (`opts.freshDocs` turns that off); collection snapshots carry `metadata`; new `opts.snapOmit`, `opts.cacheFirst`. `multiChat` DM9 and `caughtUp` follow (`c:meta` instead of `d:meta/chat-cam`; `snapOmit` instead of `snapFail` on `meta/marks`).

## [1.94.2] - 2026-12-15
**B126 GT12 no longer clicks the Days tab while the page is still scrolling** (B136 #265). PATCH. Tests only; page 11.8 and helper 5.6 unchanged, nothing the runs write changes. **This release also carries v1.94.1's change (B131, below), which was never tagged:** `main`'s CI run for v1.94.1 failed on this test on its first attempt, and `tools/ci-green.sh` can never pass for that commit, so v1.94.2 is the first tagged release after v1.94.0.

### Fixed
- **B136 (#265), the page tests wait for a scroll to finish before the next click** (`tests/page.test.js`). `main`'s CI run 49692462644 (v1.94.1, attempt 1) failed `B126 GT12: a group's By day lists a legacy post's comments of the day in reading order null`: GT12 clicks the Days tab right after GT3's citation click, which opens a thread and smooth-scrolls to it (`page.html` `gThread` `show`, a `requestAnimationFrame` then `scrollIntoView({behavior: "smooth"})`), so the click landed on a moving sticky nav. The section took 13.6 s on `main` against 2.5 s on the PR's own run, so the 10 s `until` ran out. That the click missed is inferred from those timings and the `null` result: it could not be reproduced locally (24 parallel runs, CPU throttle up to 40x).
  - New helper `scrollSettled(p)`: true when `scrollY` reads the same on three animation frames in a row (after two frames, for a scroll a click only queues). New `tabAfterScroll(p, tab)` waits with it, then clicks the nav tab.
  - GT12 now waits for the scroll, clicks Days, then asserts as its own check that the Days view is shown with `#days` as the hash, and only then reads the article.
  - Every other test built the same way gets the same wait: a nav tab (or the All chats filter) clicked after a citation click that scrolls (`multiChat` CT4 to Summary, `multiChatAsk` the Cam #2 citation to Ask, `groupsImport` G1-20's citation to the All chats Show filter, `groupsAsk` G2-01's citation to Ask, `groupsStats` the By day citation to Days and Stats, `groupsLinked` G2-05 to Stats).

## [1.94.1] - 2026-12-15
**The bench waits on the next scheduled run's time, not the clock** (B131 #257). PATCH. Tooling only; page 11.8 and helper 5.6 unchanged, nothing the runs write changes.

### Changed
- **B131 (#257), the bench's slot is the next run's time** (`.claude/agents/mc-test.md`, `.claude/agents/mc-verify.md`, `.claude/workflows/mc-build-item.js`). The :20 to :52 (:51 in the workflow) clock window is gone: the hourly scheduled refresh is a chain of follow-ups, each armed about 57 minutes after the last, so run starts drift about 3 minutes earlier each hour (Dec 14 starts: 5:23, 6:20, 7:16 PM) and no clock minute keeps a bench clear of one. A bench (or any other check in the checks Chrome that a refresh also uses) now starts only when `refresh/status.state` isn't `running` and `refresh/schedule.nextAt` exists, is in the future and is at least 12 minutes away (benches took 2.6, 3.9 and 3.6 minutes on Dec 15, and the B130 paste probe about 3, so 12 minutes is a margin of more than 3x). The workflow's wait agents read both documents from the owner's page themselves (ArtifactData `get`, read only, never a write); the script judges the readings (`benchClear`) and never starts the bench on a reading older than the agent's sleep. Each agent that finds the slot closed sleeps 270 seconds; after 14 waits (about 63 minutes, as before) it returns `bench-deferred` for the main session to resume. The bench agent reads both once more as its first step and defers if the slot has closed.

### Tests
- `test_the_bench_counts_only_with_outcomes_and_the_workflow_waits_for_the_next_run` replaces the clock-window checks: `benchClear` is run on cases (exactly 12 minutes, under 12, past, missing, running), and the wait's bound, its read-only wording and the absence of the old window text in the workflow and the two agent roles are checked.

## [1.94.0] - 2026-12-15
**A busy group paste can be retried, and a group's Needs you is one list everywhere** (B132 #259, B133 #260). MINOR. Page 11.8; helper unchanged (5.6).

### Fixed
- **B132 (#259), a group capture refused as busy is imported on its retry** (`page.html`): `importGroup` set `R.sha` before the wrong-group refusal and before the import lease, so a refused attempt's `refresh/lastImport-KEY` row carried the capture's sha, and the already-imported check compared only the sha: the retry was answered "This capture was already imported. Nothing changed." and nothing was stored. The sha is now logged only once the import holds the lease, and only a finished import (`state: "done"`) counts as already imported. A row an 11.7 page left (state `refused` or `failed`, with the sha) no longer blocks the retry. A third paste of an imported capture is still "already imported". The chat importer was checked (`importCore` also sets `R.sha` early) and has no such flaw: nothing reads a chat row's `sha` back, and a chat re-paste is matched by message overlap ("Nothing new: everything in this capture is already stored."), so it is unchanged.

### Changed
- **B133 (#260), one Needs you rule for a group** (`page.html`: `gNeedsOf`; `gNeeds` and `needsSplitOf` call it; `gNotifNeeds` is gone). A group's Needs you is the same list for its Summary cards, the number in the chat column, its All chats card and the All chats total. Comments: stored after the group's marker, not yours, that name you or reply to one of yours, unless you answered later in the thread (unchanged from the Summary). Notifications: a mention or reply notification after the marker, unless its comment is answered; it folds into its comment's item when that is listed (read or unread), and is otherwise its own item only while unread (the badge's rule). Rows that change:
  - A group's Summary › Needs you no longer lists a read notification of its own (one with no listed comment item). A Done read notification that is no longer listed leaves Dismissed (N) too.
  - The chat column's number for a group now also counts each comment that names you or replies to yours (not answered, not Done); it counted unread notifications only.
  - All chats' card for a group lists the one rule's items: a comment item shows as "<Name> named you: “…”" or "<Name> replied to you: “…”" as the Summary does (a comment item with a folded unread notification used to show the notification's text). The All chats total and the Show row's total read the same counts.
  - All chats now always loads a live group's comments while the group is off screen (one listener per such group; it was only while the group had a Done mark or an unread mention or reply), so the comment path can be counted.
  - A stored notification's `unread` is the one it had at its first capture (an import keeps a known notification whose text is unchanged), so a mention read later on Facebook stays unread in the store until it is Done, answered or past the marker. The badge always worked this way; the Summary now does too. Not changed here.

### Tests
- `groupBusyRetry` (GB1 to GB5: a busy refusal logs no sha and stores nothing; the retry imports; a third paste is already imported; an old refused or failed row with the sha doesn't block; a capture of another group logs no sha) and `groupNeedsOneRule` (N1 to N6: a group's comments load on All chats, the card, the Summary and the column agree on 2 for a seeded group, Done from All chats on a comment item, no refused listener). GB1, GB2, GB4, GB5 and N1 to N5 fail on 1.93.0's page; GB3 and N6 are guards. One existing assertion changed on purpose: G1-30 (`groupsImport`) now expects the group's card and the Show row to say "2 need you" where they said "1 needs you": the Summary (G1-20, unchanged) lists Dee's reply to your comment and the unread mention, and the card and total used to count the mention alone.

### Docs
- README (a group's Needs you), `docs/STATUS.md`, `docs/ARCHITECTURE.md`, `docs/DECISIONS.md` (B132, B133), `references/database.md` (and the setup and replies copies: when a group's `sha` is logged and what counts as already imported), `docs/plans/B132-B133.md`. `docs/BACKLOG.md`: no B132 or B133 rows existed; F61 renamed B131; B124, B130, B118 and L1 rows brought up to date with their cards.

## [1.93.0] - 2026-12-14
**A group's replies sit under the comment they answer, and By day shows its numbers when you point at a line** (B126 #252, B127 #253). MINOR. Page 11.7; helper unchanged (5.6).

### Changed
- **Posts and the opened Needs you thread draw each reply under its parent** (B126, `page.html`): `gReadOrder` puts a reply under the comment its `parent` names (a reply stored with no parent goes under the top comment with its `cid`), indented one step a level, three steps at most; siblings keep the order Facebook showed them. A reply whose parent is in the other part of the card (the folded earlier comments, or the new ones) says whom it answers: "· replying to Ana Alvarez (c1)". Cause: the importer reversed the whole captured list, and Facebook lists a comment and then its replies, so every reply got a lower number than its parent (since v1.48.0) and the tab, which draws by number, put it above it.
- **New comments are numbered parent-first** (B126): an import reverses each thread of the capture, not the whole list, so a reply is numbered after its parent. A post's comments doc then carries `tree: true`. A stored post keeps its numbers: a post with no replies below their parent, or none yet, becomes a tree at its next import with nothing renumbered, and any other stays as it is (its new comments numbered the old way) until the one-time renumbering below. An import now keeps every field of the doc (`tree`, `renAt`).
- **"You answered later in the thread" compares when a comment was stored, not its number** (F54, same cause): `gAnswered` and the With stats rank comments by capture order (`seq`: `firstSeen`, then the number, descending in a legacy doc). On a legacy post a reply of yours stored in the same capture as the comment it answers used to count as earlier (so the comment stayed in Needs you), and your own comment counted as earlier than a reply to it (so that reply was hidden). Where this changes what Needs you lists, it brings back a "replied to you" that your own parent comment wrongly hid, and takes out a comment answered by a reply stored in the same capture.
- **By day shows a line's numbers on hover, focus or tap** (B127, `page.html`): a chat's, a group's and All chats' By day hide the numbers after each line (`opacity`, so nothing reflows and the links stay in the tab order) until the line is pointed at or holds keyboard focus; on a touch screen the first tap on a line shows its numbers (a tap on a hidden number only shows them, except a citation with its own card, which shows the card), a tap on a shown number follows it, and a tap on the line's text hides them again. A group's By day puts each number at the end of its line, as a chat's do, and lists a post's comments in reading order. Each By day header says so.

### Added
- **`tools/renumber_comments.py`** (B126): the one-time renumbering of a group's stored comments, parent-first, from the files ArtifactData saves: it writes the update batches (each pinned with `if_version`, at most 50 entries and 900,000 bytes), `map.json` (old number to new), the fix for queued, failed and unconfirmed comment rows of a changed post (a row being sent stops the run), and a `--check` of the read-back. The old number stays on each moved comment as `cWas`. It prints no comment text. The owner's page gets this once, after the release.
- **Tests:** `groupThreads`, `groupThreadsImport`, `groupThreadsStats` (GT1 to GT12: the order, the steps, "replying to", Needs you, the import numbering, `tree` and the fields kept, the With stats) and `byDayIds` (BI1 to BI6: hover, focus, tap, a group's and All chats' By day, the four headers), `TestRenumberComments`, and `tests/mock/b126-order.json`, the fixture the page tests and the tool's tests share (the order the page's `gReadOrder` gives and the one the tool gives must both match it). The G2b and #127 assertions changed only in where the number sits.

### Docs
- `references/database.md` (and the setup and replies copies): a comments doc's `tree` and `renAt` and a comment's `cWas` (read only), and that a reply's number is above its parent's from page 11.7. README, `docs/STATUS.md`, `docs/ARCHITECTURE.md` and `docs/DECISIONS.md` follow.

## [1.92.1] - 2026-12-14
**A mention stored by `i` settles, and the big-path bench is not skipped on a deferral** (B128 #250 #251, B125 #249). PATCH. Page 11.6 and helper 5.6 are unchanged.

### Fixed
- **A mention in the `{i, conv, note}` form settles** (B128 #251; `catchup.py`): `_auto_settle` and the `"settle":[{ref,answer}]` spec read only a mention's `refs`, so a mention stored with `i` and no `refs` never settled, and `settle` stopped with `settle: no mention cites #N`. Both now read a mention's cited messages as `refs or [i]` (`_cited`). Stored mentions of that form settle on the first refresh after this release.
- **The `SETTLED` line names the message** (B128 #250): a banter mention given by `i` printed `SETTLED 0 nothing asked`; it prints its message number.
- **The big-path workflow no longer counts a deferred bench as a result** (B125 #249; `.claude/workflows/mc-build-item.js`, `mc-eval.md`, `mc-test.md`): a bench result counts only if it reports S1 to S9 style outcomes; a deferral, "bench not seeded" or "not re-run" leaves the bench open and it runs again next round even when the push touched no page file. The workflow itself (a loop of one-command wait agents, no agent turn holding the wait) waits for the :20 to :51 window before starting the bench agent and never starts it outside; if the window isn't reached or the bench defers, it returns `bench-deferred` for a resume. `mc-small-change.js` has no bench step and is unchanged.

### Tests
- Five new tests in `TestAutoSettle` (`i` mentions: banter line, reply, reaction, later message, `settle` by hand) and one in `TestAgentTooling` (what counts as a bench result, the wait before the bench agent, the wait command); each fails on 1.92.0.

### Docs
- BACKLOG (rows B126, B127, B129, B130 and F61 (#257, the bench window rule, split from #249) added; B120 removed; B125's live check added to L1), STATUS (release line), CLAUDE.md (Fix loop: the bench also re-runs when no bench result with S1 to S9 outcomes exists).

## [1.92.0] - 2026-12-11
**Needs you settles itself, and every count agrees** (B107 #210, F54 #213), with the three fixes applied by hand to the owner's page on Dec 7 now in the page (B119 #233, F57 #234, F58 #235) and the second Mark read at the end of an opened thread kept (B123 #246). MINOR. Page 11.6; helper unchanged (5.6).

### Added
- **The build settles mentions** (F54 D, B107 A; `catchup.py`): `build`, and a `relink` that writes the summary, mark a mention `answered` when you reacted to a message it cites (any reaction of yours in `xw`: `"You: 👍 (reaction)"`), replied to it (`"You: #k (reply)"`) or wrote later in its conversation (`"You: #k (later message)"`), over the whole summary (so the first build after this release settles old ones too, rewriting the older blocks that held them). Each prints `SETTLED i by …`, and the `build ok:` line ends `, N mention(s) settled`. A count alone (`x`, no `xw`) settles nothing; one already `answered` is left as it is.
- **Banter that asks nothing** (F54 D): a spec mention may carry `"answered":"nothing asked"`, and nothing else in that field (refused otherwise); the build prints `SETTLED i nothing asked (your call: list it in the report)`. Refresh `SKILL.md` says when (a laugh, joke, thanks, agreeing), in its `mentions` line.
- **Groups** (F54): a comment you answered later in its thread (a later comment of yours, `gAnswered`) leaves the group's Needs you, and its unread reply notification with it; All chats loads a group's comments while the group has an unread mention or reply since its marker, so its count agrees.
- **Conversations: Sort** (F58 #235): a Sort row under the filter, Newest first (default), Oldest first or Most messages (the messages since you caught up, ties newest first), remembered per device in `localStorage` (`mcSumSort`); the note under it names the order. Read (N) keeps the order.
- **Photo viewer: swipe** (F57 #234): with two or more photos, a swipe or drag goes to the next or previous one, so does a sideways scroll (one step per gesture); a swipe never closes the viewer, a tap on the backdrop still does.
- **Tests:** the stand-in refuses the 65th live listener with `resource_exhausted`, as claude.ai does (`opts.subCap`, `opts.snapLag` for a first snapshot's round trip), and `groupAnswered` opens six chats with a summary across them and fails if any listener is refused (it failed on the page before the fix: refused 10, Gear Swap 3, All chats 6). `TestAutoSettle` (13 cases) and the page sections `oneCount`, `groupAnswered`, `doneThenAnswered`, `markReadKeep`, `photoSwipe` and `sumSort`, none of which waits on a clock.

### Changed
- **One count from one source** (B107 A, `page.html`): the counts (a chat's Summary, its strip, its All chats card, the chat column, the Show row's total) read only the summary's `answered`, the outbox (a reaction of yours sent from the page, any emoji, settles at once: `ownReacted`) and `meta/needs`, never the loaded messages. A chat counts the same whichever chat is open (it used to differ between the chat on screen and the others), and the group's comments listener always redraws the column and the cards together. Open questions keep B69's yes-or-no rule from the loaded messages.
- **Refresh `SKILL.md`** (19,986 of 20,000 bytes): the `open` and `mentions` lines are shorter and name the new rules; the references (`reactions.md`, `writing-the-build.md`, `database.md`, `chats.md`) follow.

### Fixed
- **Mark read scrolls the reader to the bottom** (B119 #233): a redraw anchored on the card just marked, which then moved into Read (N). The page now follows the first row or card on screen that stayed where it was (also for a Mark read from another device, and ✓ Done).

- **All chats loads a group's comments on first load** (F54, found on the claude.ai bench; `page.html`): claude.ai allows 64 live listeners per view and refuses the 65th with `resource_exhausted`, which the page's listeners swallow. With five chats and a summary across chats, the first load read every chat at once through one-shot listeners (`snapOnce`, about 23 at a time on top of 42 held) and the group's comments, the last to subscribe, were refused: Gear Swap and All chats counted an answered reply until the group was opened. `snapOnce` now runs at most four at a time (the others wait), so the first load peaks near 47.
- **The open chat's strip and Summary follow the outbox** (B107, found on the claude.ai bench; `page.html`): a reaction of yours marked sent while that chat was open took the mention out of the column but left the strip's "mentions of you" and the Summary's Needs you list as they were until some other redraw. The outbox listener now redraws them when the set of messages you reacted to changes (not for every queued reply). `oneCount` fails on the page before the fix.

### The hand fixes of Dec 7 on the owner's page
- **Carried verbatim (code of the live page, retagged B119 and B123): B119 (the anchor that follows a card that stayed put) and B123** (a second Mark read beside "Close the thread" at the end of an opened thread in Summary and in a Needs you item).
- **Built to spec, not carried: F57** (the live swipe waited on `Date.now()`, so a second sideways scroll within 450 ms was ignored and the 400 ms click guard was a timer; the viewer now ends a scroll gesture by the events' own times) **and F58** (the live sort ordered by the messages in the window and said "Most messages first."; it now orders by the conversation's newest message, and the note says "Most messages since you caught up first."). A reader whose browser stored the hand version's "Most messages" choice (`busy`) sees Newest first once.

### Docs
- README, STATUS (release line, Needs you, Catching up), DECISIONS (Needs you settles at the build), ARCHITECTURE, BACKLOG (rows B107, B119, F54, F57, F58 removed; a live check on L1), the skill references; the plan is `docs/plans/B107-F54.md`.

## [1.91.4] - 2026-12-11
**A text-only tier for changes that touch no code** (B122 #244). PATCH (tooling: CLAUDE.md, skill text under `.claude/`, docs). Page 11.5 and helper 5.6 are unchanged; nothing under `plugin/skills/` changes.

### Added
- **Text-only tier** (CLAUDE.md, How work is executed): for docs, skill text, agent text, board tooling and backlog rows, one mid-tier `mc-build` agent, called directly, builds, runs `npm test`, opens the PR and watches CI, then stops and reports the diff. The main session reads the diff and CI and replies PASS or numbered findings; on PASS the same builder merges and releases. No Opus review and no separate release agent (measured: a small change's three agents each start at about 125k cache-written tokens). The `goRef` rule still applies, named in the prompt. Anything that touches code or tests is Small or Big. The Small bullet no longer lists text changes; the two workflows are unchanged.

### Changed
- **`mc` skill, `build`:** step 3 names the three tiers and how each starts (`mc-build` directly with `goRef` in the prompt; `mc-small-change`; `mc-build-item`).

### Docs
- CLAUDE.md, STATUS (release line, How work is executed), BACKLOG (row B120 #241: the run Chrome's helper went back from 5.6 to 5.2).

## [1.91.3] - 2026-12-11
**"Check the board" is intake, triage and board updates; triage does its own testing and ends in board cards** (F60 #240). PATCH (tooling: skill and agent text under `.claude/`, CLAUDE.md, docs). Page 11.5 and helper 5.6 are unchanged; nothing under `plugin/skills/` changes.

### Changed
- **`mc` skill, `board`:** runs `mc-board` (which applies its own board writes), then triages every new or untiered open issue and unanswered owner note, then reports what changed and what needs the owner in their local time. No asking before routine board writes.
- **`mc` skill, `triage`:** runs the testing, experiments, probes and prototypes itself (an experiment the owner's chats would see still needs their yes) and ends with each decision for the owner as a board card (`items/<id>` plus `decisions/<id>` with stage `yours` and `ask`, with a control and a recommendation), not a chat question alone.
- **`mc-board` agent:** no longer report-only. It applies its fixes to the board's own collections (`items`, `decisions`, `threads`) pinned with `if_version`, stamps `workAt` from `date -u`, reads back both `items` and `decisions` and reports each write with before and after. It still never writes the owner's page.

### Docs
- CLAUDE.md (How work is executed and The decision board), STATUS (release line, How work is executed), BACKLOG (rows B118 #237, B119 #233, F57 #234, F58 #235, F59 #236 and F60 #240).

## [1.91.2] - 2026-12-11
**The `mc` project skill, and a required go reference in the build workflows** (F55 #238). PATCH (tooling: skill text and workflow scripts under `.claude/`, CLAUDE.md, docs). Page 11.5 and helper 5.6 are unchanged; nothing under `plugin/skills/` changes.

### Added
- **The `mc` skill** (`.claude/skills/mc/SKILL.md`, committed, not part of the plugin): one thin project skill with five verbs, each a few lines that route to what exists. `status` (read-only: releases, PRs, open issues; the board only if the owner asked), `triage` (intake sized to the item, small or big, the issue and backlog row with the tier on both, then stop and ask), `board` (the `mc-board` agent, only when asked), `build` (reads the item's tier, refuses without a go, launches `mc-small-change` or `mc-build-item` with a `goRef`) and `verify` (the `mc-verify` agent). It restates no CLAUDE.md rule; handoffs go through the issue, the backlog row and the board. The owner's pick was option B (the skill plus the `goRef` check, no hook).
- **`goRef` in `mc-small-change` and `mc-build-item`:** a required non-empty string (a board item marked Decided, or the owner's go quoted from chat). Without it the script returns `{status: "refused", why}` before any agent starts, and with it the go is part of the task text every agent gets. Resume runs (`args.pr`) still need it; the builder says in the PR which way it went if it chose otherwise. A string passed as `args` (the workflows take an object) is refused the same way.

### Docs
- CLAUDE.md (How work is executed: where the skill lives and the `goRef` rule), STATUS (release line, How work is executed), DEVELOPMENT (Agent tooling), BACKLOG (rows F55 and F56: F56 is #232, scheduled runs don't record their token cost).

### Tests
- `TestAgentTooling`: the skill is in the committed tooling list (so no other file may appear under `.claude/` unannounced), its frontmatter names `mc` and its description and sections cover the five verbs, and both workflows return `refused` before their first agent call and say in their args comment that `goRef` is required.

## [1.91.1] - 2026-12-05
**Photos that hadn't loaded are looked at again, and each one not captured says why; posting by hand reads the visible reply bar** (B112 #221, B110 #217). PATCH (two fixes). Page 11.5 (it carries the helper version only), helper 5.6.

### Fixed
- **B112, seen Dec 3 (#221):** three single photos on the owner's main chat were never stored: the page gave each up as `no-fetch` after 3 runs, while other photos and GIFs from the same hours were stored. Cause: the scan reads each message for about a second while it scrolls, and a photo whose image hadn't loaded at any read stayed `unloaded`; the capture never looked at it again, and a backfill (which starts just above the owed photo) reads it in the scan's last second, so a retry got less time, not more. The capture said only `unloaded` or `fetch`, so a slow image, a placeholder and a markup change looked the same. The owner's pick was A: before it fetches, the capture (`mcCapture`) takes each message with a photo still unloaded (oldest first, at most 10), scrolls its photo to the middle of the screen, reads it again every 250 ms for up to 4 s, and fills in the address of a photo that loaded (only the address: the tiles are never rebuilt, so no slot moves). Then it puts the list back. Each photo failure in `phfail` now carries `why`: `no-img`, `data` (a placeholder image), `blob`, `other-host`, `gone` (the message wasn't in the page), `no-match` (its links changed since the scan), with the tile's size `sz`; or `fetch <status>`, `fetch type <mime>`, `fetch error`, `fetch timeout`. A download that answers with an HTTP error now fails as that status (before, it failed later as a wrong type). The capture summary lists them as `FAILED #i (why)` (`#i/k` for a later photo) plus `looked again N (got M)`, and `full`'s `warn` drops the scan's `photo link(s) with no Facebook image` and carries `N photo(s) not captured: #i (why), …` instead, which the run's report repeats. The page ignores the new fields. Not done: fetching `blob:` images (option B), only reported.
- **B110 (#217):** posting by hand (`references/outbox.md` › Posting, call 1; the replies skill's copy too) found the "Replying to" bar in the page's whole text, so the 1x1 px screen-reader copy that Messenger keeps after a bar is cancelled could pass a photo row's check (checked by name alone) with no bar open. The owner's pick was B. Call 1 now reads the visible bar as the helper's `post` does (a shown cancel-reply button outside the chat log, its nearest ancestor holding "Replying to"); no bar is `{fail:"no reply bar"}`; a photo row needs an attachment word ("Image") on the line under the name. Call 1 keeps the bar's text, and call 3's check refuses with "the reply bar changed" if the bar reads differently right before Enter.

### Docs
- The skill's references: `photos.md` (each `why` and what to do), `helper.md` (the new `photo(s) not captured` warning, the old warning's new meaning, the commands, what helpers before 5.6 can't do), `outbox.md` (call 1, the check, the outcomes); the replies copies by `npm run sync`. STATUS (release line, Photos and GIFs, the sim row), ARCHITECTURE (`mcCapture`, the capture format), BACKLOG (B110 and B112 removed; L1 gets their live check). README: none needed (it doesn't describe photo failures or posting by hand). Refresh and replies `SKILL.md` are unchanged: a run already puts `warn` in its report. The plan: `docs/plans/B112.md`.

### Tests
- Sim: new mock modes `slowimg` (an image that gets its address only after its link has stayed in view for 2 s, on the page's clock) and `blobimg`. H11: a slow photo at a backfill's start is read unloaded by the scan and stored by the second look (`looked again 1 (got 1)`, none loaded at its first read), with no photo warning left in `warn`; the list goes back where it was; a photo that never loads says `no-img` in `phfail` and in `warn`; a placeholder says `data`; a `blob:` image says `blob` and keeps the slots around it; an HTTP 403 says `fetch 403`. H2, H4 and H8 assert the new `why` (and `sz`). `composer.html` gets an icon-only Cancel reply button and `?srbar` / `?srbar=Dee` / `?nobar` modes; `composer.sim.js`: a stale copy with no bar refuses with `no reply bar` and types nothing, the visible bar with a stale copy beside it types, a cancelled bar refuses, and a bar that moved to another message after call 1 makes the check throw and Return send nothing. Python: photos.md and helper.md name every `why`; call 1 has no page-text read, and the check refuses a changed bar, in both skills. On helper 5.5 and main's `outbox.md`, H11a and H11c to H11f and composer checks 1, 3 and 4 fail.
## [1.91.0] - 2026-12-05
**Runs close every tab they opened, a stopped run says why, and the page warns of a scheduled run that may be waiting for an approval** (B114 #223, B113 #222, B109 #214). MINOR (what runs do with Chrome tabs, what `run-plan` prints and records, and what the page shows change). Page 11.3 → 11.4; helper 5.5 (unchanged).

### Changed
- **B114 (#223): every run opens its own tabs and closes all of them, however it ends.** Since Dec 4 the catch-up runs are a cloud scheduled task whose runs are fresh sessions, and Claude in Chrome ties a tab group to the session that made it: a later run couldn't see or close an earlier run's tabs, so each run left its group behind (B61 kept the Messenger tab "for the next run"). Now refresh step 2 opens a Messenger tab each run (no start-of-run tidy, and a tab the user opened is never taken over), a run over several chats uses it for every chat, and the run's end closes every tab it opened with `tabs_close_mcp`, the page tab too, so the group goes away (closing a session's last tab removes its group; probed Dec 5). The replies skill (and reply-check handing over to it) opens its own Messenger tab and closes it too. Photo waits run to `run-plan`'s new `photosUntil` (a scheduled run over several chats: its time limit less 3 minutes; a run the user asked for: 10 minutes for each chat; a one-chat page: 12 minutes after the lock's start) instead of a fixed 10 minutes; at the run's end (`run-plan` prints `tabs`), a page tab still storing photos is read until it's done or that time, then closed anyway: its unstored photos stay owed for the next run (the report says how many), and a cut-off upload counts no try. The owner's pick was A as changed in chat on Dec 5. Groups left by earlier runs are the owner's to close once; a run that dies can't close its own.
- **B113 (#222): a stopped run records why.** `run-plan --stop` now needs `--why=chrome|hidden|selfcheck|lock` (the CLI refuses it without, and its message lists the values and the other two fields), plus `--stop-chat=` (the chat it stopped at) and `--stop-msg=` (the status message, no ids or addresses, at most 120 characters); `refresh/runs` entries get `stop` `{why, chat?, msg?}`. The page's run line says "Last run 9:01 AM stopped at 9:07 AM: Messenger changed, …", keeps "a run stopped at …: <why>" until a run covers every chat again, and Settings › Runs says where and why (Last run, the history's "Stopped (Messenger changed)"); a run without `stop` keeps today's texts. A `selfcheck` not ok ("Messenger changed") is filed under `meta/chat.issues` `"auto"` (or 👍s an open issue about the same `missing`), with no names or ids. The owner's pick was C.
- **B109 (#214): a run that may be waiting.** The page warns when a scheduled run wrote `refresh/schedule.lastRunAt` over 10 minutes ago and nothing since shows it refreshing (`refresh/status`' `run`, `startedAt`, `finishedAt` and the newest scheduled run in `refresh/runs` all older and the status isn't an early stop's error with no times), or holds the lock over 25 minutes: "A run may be waiting for you" on the run line (marked late), the warning under it, in Settings › Runs and as "run waiting" on the For all chats row, in place of the overdue and stopped-chain warnings. For a cloud scheduled task (`tool` `create_trigger`) it links to the Scheduled tasks page (claude.ai/code/routines; the owner said yes on Dec 5, 12:40 PM), where the task's newest run answers it; otherwise it names the conversation the runs post into. Scheduled runs now call only the tools their steps name and change no model, task or app setting, whatever their prompt asks (Dec 3: a run's prompt asked it to set a model and it waited 2.5 hours on an approval); `scheduling.md` says the same and, after a refresh the user asked for, reports a run waiting. The owner's pick was C, with the stored per-run link replaced by the Scheduled tasks page, since runs are fresh sessions now.

### Docs
- README (the tab a run uses, the waiting warning and the stop reason), STATUS (release line, tabs during a run, runs), DECISIONS (three rows), ARCHITECTURE (`refresh/runs.stop`, `run-plan`'s `photosUntil`, `tabs` and `--why`, `waitingRun`), BACKLOG (B109, B113 and B114 removed; their live checks on L1), the plan as `docs/plans/B114.md`. Skill references: helper.md › Tabs, photos.md › Waiting, chats.md, troubleshooting.md, issues.md, scheduling.md, database.md, open-message.md; setup's SKILL.md; copies by `npm run sync`. Refresh `SKILL.md` 19,961 → 19,957 bytes (the trims the plan lists); replies 7,985 → 7,859; reply-check unchanged. `scheduling.md`'s size cap goes from 12,500 to 13,500 bytes for the named-tools rule and A run waiting.

### Tests
- Python: `TestRunEnds` (the stop record, refusals, the CLI without `--why`, no `stop` without `--stop`, `tabs` only at the run's end, `photosUntil` for each kind of run) and `TestHowARunEnds` (the tab rules, the photo wait, the selfcheck filing, the named-tools rule, the stop's `--why`); existing text checks updated where the plan changed the text (the photo wait's cap is now `PHOTO_ASKED`, the replies step 4 text, scheduling step 5 and Arm step 5, and the page may name `create_trigger` once, as the stored value it compares). Page: `runsWaitStop` (B109 W1–W10: the Dec 3 shape with a chain and a cloud task, a lock skip, a reply run, a held lock, a follow-up that never fired, manual, a run that stopped early with an error status that has no times isn't waiting; the run line, the warning and its link, Settings › Runs and the row's chip; B113 S1–S3: the stop on the run line, Last run and the history, kept until a run covers every chat, and a message with markup shown as text, cut to 120).

## [1.90.1] - 2026-12-05
**The big-path workflow re-runs only what a fix touched, can start from a plan already written, and its claude.ai bench check reads data before screenshots** (B117, #228). PATCH (dev tooling and CLAUDE.md only: nothing changes in what the page, helper, skill steps or `catchup.py` do). Page 11.3, helper 5.5 (both unchanged).

### Changed
- **A fix re-runs only what it touched** (`.claude/workflows/mc-build-item.js`; the owner's pick was B). Seen on H55 (Dec 5): a fix that changed only the public plan and one comment re-ran npm test, CI and a full second bench check before a second evaluation. Now, after a fix or a resume push, the builder runs `npm test` and watches CI itself and reports the files its push changed (`git diff <pre-push head>..<new head> --name-only`); no second test agent runs, and the bench check runs again only when that list holds `page.html` or the helper (an unknown list counts as touching them). The evaluator's verdict gains `paperworkOnly`: when every finding is paperwork (docs, the PR body, comments, the plan file), npm test and CI are green, the push touched no skill step, reference, version, CI or test file (and gave its file list), and the bench didn't re-run, the next round skips the evaluator and the workflow returns `check-paperwork` for the main session to check them itself. Two fix rounds, then a re-plan, as before. A resume re-runs the bench only when the rebase changed the page or helper and `benchDone` says it already ran.
- **A "plan already written" switch:** with `skipPlan` and the plan file present (`planPath`, or `.claude/plans/<ID>.md`), no planning agent runs; a small reader takes `benchCheck` from the plan's section 5. A missing file still gets the planner.
- **A cheaper bench check** (`.claude/agents/mc-test.md` › Bench check): the checker runs the plan's seed step first and verifies it by reading back `meta/chat` `pageVersion`, `lastI` and the plan's seed markers, and stops with "bench not seeded" rather than check stale data; reads each result from the bench's data with ArtifactData before looking at the page; and takes one screenshot only for each check the plan reads from the page (exact text, a count, a visual), clicking by its coordinates; never one per step. DOM reads aren't available: a probe on the scratch bench (Dec 5) found the artifact in a cross-origin iframe (`*.frame.claudeusercontent.com`) whose `contentDocument` is null, with a per-session token in its `src`, so neither `javascript_tool` nor opening the frame on its own reaches the page. `mc-plan.md` tells planners to write the script that way (data reads first, then a minimal list of screenshots), and `mc-eval.md` covers `paperworkOnly` and judging a fix round from the builder's report.
- **CLAUDE.md › How work is executed:** the fix loop line says a fix re-runs only what it touched, and that on the big path the main session checks paperwork-only findings.

## [1.90.0] - 2026-12-05
**Photo replies post again, no attachment label stored as text, a colon in a shown name no longer cuts it, the page keeps its own reactions digest, and re-topped reaction notifications stay quiet** (B103 #202, B104 #207, B105 #208, B106 #209, B108 #211). MINOR (the helper reads and posts differently, and the page and `catchup.py` read stored rows differently). Page 11.3, helper 5.5.

### Fixed
- **B103, seen Dec 2 (#202):** `post` refused every reply to a photo-only message with `wrong-reply-target`, though the bar read "Replying to <name>" and "Image". Cause: since Dec 1 the reader stored Messenger's attachment label ("One image attached") as the message's text, so the row's `snip` was that text, which no reply bar holds; only `[photo]` skipped the text comparison. Now `post` (and outbox.md call 1, and the replies copy) treats Messenger's attachment text in `snip` ("One image attached", "N images attached", "…, titled … GIF", the video, GIF, sticker, file and attachment forms) like `[photo]`. The owner's pick was B+, with the guard the probe (Dec 3, helper 5.4) defined: the bar reads "Replying to <name>" and, under it, "Image", with no thumbnail to match; its only label is "Cancel reply"; and after Cancel a 1x1 px screen-reader live region still holds "Replying to <name>", which the old check (a search of the page's text) could take for the bar. The helper finds the visible bar from its cancel button (skipping elements under 4x4 px and anything in the chat log), requires the name and an attachment word under it, and for a photo row the same bar text after the photos attach and right before Enter; a first refusal's `detail` quotes the bar, which records what Messenger shows for several photos, a GIF or a sticker. Known gap: two photos by the same person show the same bar text; the `mid` the jump targets tells them apart. The manual path (outbox.md call 1) only learns the new snips: its stale-copy exposure is filed as B110 (#217).
- **B104, seen Dec 3 (#207):** the reader stored Messenger's label ("One image attached") as a photo-only message's text, so summaries, search, Stats and reply snips read it as what the sender wrote (60 rows on the owner's page, #19530 to #20200). Cause: the body rule let the label win over the body text, and a photo-only message's label text became non-empty on Dec 1. Now the reader stores no text for a bare label (a caption in the body is kept), the page's import drops one from an older helper's capture, and the page's `msgsOf` (so Messages, search, Summary, Stats, Ask, Reply here, the reaction row and Needs you, and the cross-chat loader) and `catchup.py`'s four chunk reads (`rx-sync`, `bootstrap`, `build`, the pool) read a stored bare label on a row with `p` or `a` as empty. A text-only message that reads "3 photos attached" stays as written (the helper's three label rules apply only to a message with an attachment, as the page's and `catchup.py`'s do). One pattern, written the same in the helper, the page and `catchup.py` (a test compares them). `rx-sync` tolerates a WORK bootstrapped before this release. The GIF titles go with the label. The owner's pick was B (A plus a one-time clean-up of the stored labels, done on the owner's page after the release, not in the repo).
- **B105, seen Dec 3 (#208):** a shown name that holds ": " ("Cy: Night Owl") was cut at the first ": " when a message had no name line of its own (right after a reply, or in a window starting mid-run): `f` "Cy", and a `b` starting "Night Owl: " (13 rows on the owner's page); a photo reply to them was never linked (`wrongfocus`); `people` listed them as "Cy". The reader now matches known names longest first: the name lines and reply lines it saw (both sides of "X replied to Y"), the previous sender, and a new `names` argument that `catchup.py scan-args` prints (the chat's stored shown names containing ": ", longest first, at most 20, `[]` when none) and `full`, `scan`, `capture` and `people` take; the photo-reply parent check and `people` use the same list. `nameOf` without a list is unchanged. The owner's pick was A; fixing the 13 stored rows is a one-time step on the owner's page after the release.
- **B106, seen Dec 3 (#209):** a quiet chat whose recheck read a different set of messages pasted a reactions-only capture run after run: the page stored the helper's digest as it came, so one odd read made the next normal read differ too. The page now computes its own digest of the newest N stored messages' reactions, in the form the capture names (`rxv` 2, helper 5.5: only the messages with reactions; before, every message), stores that as `meta/chat.rxSum`, and logs a difference from the helper's in `refresh/lastImport.rxSum` `{helper, page, form, unstored}` (the ids in `rx` it doesn't store, at most 20), with one sentence in the import message; a read that fails keeps the helper's. The helper's digest leaves messages without reactions out, so an extra element no longer moves it. The owner's pick was C (both). Each chat pastes once after the update (the form changed).
- **B108, seen Dec 3 (#211):** a re-topped reaction notification ("X and 3 others like your comment") came back as new each run: its text is its count, so the run opened its post again and the page moved it to the top. The helper keys a reaction notification by its id alone (`id:r`; a 5.4-form key already in `notifSeen` counts as seen, so the update opens nothing once more), so a re-top with a new count is never new; the page keeps a stored one's `at` and place when only its text changes. Mentions and replies keep B97's id-and-text key. The owner's pick was A.

### Docs
- STATUS (release line, Reading Messenger, Reactions, Replies and reactions, Facebook groups), DECISIONS (two rows: the page's own digest; a photo reply checked by its bar's text, not a thumbnail), ARCHITECTURE (helper paragraph, capture format), BACKLOG (the five items removed; B109's and B107's version wording; L1's live checks; B110 (#217) was filed on `main` in v1.89.3). The skill's references: outbox.md, posting-with-helper.md, open-message.md, database.md, helper.md, reactions.md, groups.md. Setup's and replies' copies by `npm run sync`. README: none needed (nothing it describes changes for users). Refresh `SKILL.md` is unchanged (19,961 of 20,000 bytes): `names` arrives in the JSON `scan-args` prints, which step 3 already passes as it is.

### Tests
- Sim (`tests/sim.js`, new mock modes `barimage`, `photoonly`, `srbar`, `retarget=close`, `photolabel`, `labeltext`, `colonnick`, `rxextra`): B103 (a post to a photo-only message with each attachment snip and `[photo]`; a text snip, and a photo row aimed at a text message, refused with the bar quoted; the bar moving to another message by the same person caught at stage enter; a stale live region after the bar closed never counts), B104 (each label form stored empty with the photo kept, a caption kept, text untouched, a text-only message that reads "3 photos attached" stored as written), B105 (a run after a reply; a window starting mid-run with `names` through `full`'s reload; the photo-reply parent; `people`), B106 (five quiet runs with an extra element on alternate loads: every run after the first `same:true`), B108 (a re-topped reaction isn't read and opens nothing, a mention still is, a 5.4 key counts as seen). `composer.sim.js`: call 1 with each attachment snip against a photo-only message. Page: `attachmentLabels`, `reactionDigest`, `reactionNotifs`. Python: `TestAttachmentLabel` and `scan-args` `names`. Each fails on v1.89.2. The B69 page assertions of `meta/chat.rxSum` changed on purpose: they asserted that the page keeps the helper's digest; they now assert the page's own. The skipped case: the bar moving during the attach stage (the mock can't do it without timing); the enter-stage case covers the same check.

## [1.89.4] - 2026-12-05
**How work is done lives in the repo: CLAUDE.md codifies the work tiers and the owner's process rules, and the agent tooling is committed** (B116, #225). PATCH (docs and dev tooling only: nothing changes in what the page, helper, skill steps or `catchup.py` do). Page 11.2, helper 5.4 (both unchanged).

### Changed
- **CLAUDE.md › How work is executed** has the owner's tiers (B116 option B): small changes (skill text, CI, docs, tooling, few-line fixes; no page, helper or database-layout change) are one builder agent that builds, runs `npm test` and watches CI itself, then one diff review by the strongest model, then the builder merges and releases; page or helper releases, a database-layout change or a change to what runs write to the owner's page, and one-time writes to the owner's page keep plan → build → test → evaluate. Intake is sized to the item (cause, recommendation, one yes/no question; options only for a real choice), tokens are reported per item (the PR body or a PR comment, and the board card's work line), a missing `.claude/local.json` or key means NOT CHECKED, never a guess, and the fix loop and re-plan are unchanged.
- **New CLAUDE.md sections, Working with the owner and The decision board,** hold the process rules that lived only in Claude's private notes, written generically: what counts as a go (a complaint isn't one), planning several items first, issue before fix, no stalling, local times, clean-up, artifacts and scratch benches, and checking every automatic reply. The board section is a short pointer with the three rules every session needs (Decided is a go, every question has a control, checks only on request); the rest of the board's rules are in `.claude/agents/mc-board.md`. Also: every CI run on a branch is checked before merging, and a rule for scheduled runs only takes effect in `SKILL.md` or `catchup.py` output.
- **The agent tooling is committed under `.claude/`:** six agent roles, the `mc-small-change` and `mc-build-item` workflows (the small one drops its separate test agent: the builder watches CI), and the routing hook, wired in `.claude/settings.json` through `$CLAUDE_PROJECT_DIR`. The hook no longer asks when the main session starts a builder or reviewer agent; it still asks before the main session edits product files (now also `CHANGELOG.md`, `.gitignore` and the committed `.claude/` tooling), commits, pushes, opens or merges a PR, releases or bumps a version. The owner's links and ids moved to an uncommitted `.claude/local.json` (shape in `.claude/local.example.json`); `.gitignore` keeps plans, the board, worktrees, local settings and the private files out.
- **`tools/privacy_grep.py`** replaces the hand-typed name grep: it reads its terms from an uncommitted `.claude/private-terms.txt` (found from any worktree), takes out allowed mock-cast phrases, prints each matching line and exits 1, and exits 2 when the terms file is missing. CLAUDE.md runs it on the diff, the commit messages and the PR body.
- **The Codex roles (`.codex/agents/mc-board.toml`, `mc-verify.toml`) no longer carry the owner's artifact links or a home-directory path** (tracked since v1.57.1): they point to `.claude/local.json` like the Claude roles. History isn't rewritten; the links are gone from this release on.
- `npm run fmt` and its check cover `.claude/hooks` too.

### Docs
- CLAUDE.md step 2 and the PR template show the `Docs:` line with repo paths (`Docs: README.md, docs/STATUS.md`). DEVELOPMENT: the Phase 8 note names `tools/sync.py`, and a new "Agent tooling" section says how to set up the two local files. STATUS: the date, the release line, the `Docs:` form and a line on how work is executed. README: the layout table lists `.claude/` and the tools. BACKLOG: B115 (#224, the local decision board's cards became database writes; finished as local tooling, outside the repo) and B116 done, so neither row is added: their intake commit from the `docs/intake-b110` branch is carried and both are removed.

### Tests
- Python: `TestAgentTooling` (only the tooling is tracked under `.claude/` and the private files are ignored; no artifact ids, device ids or home paths in it or in the tracked `.codex/` roles; the hook's wiring; the hook asks only when the main session hand-builds (the changelog, `.gitignore` and the committed tooling included), never for starting a builder or reviewer agent; its kill switch; `privacy_grep.py` finds terms, skips allowed phrases and fails clearly without its terms file) and `TestDocsCheck.test_template_and_rules_show_repo_paths`.

## [1.89.3] - 2026-12-05
**CI's test job runs in Playwright's own image, so nothing is installed with apt** (B111, #219). PATCH (CI and a dev script only: nothing changes in what the page, helper, skill steps or `catchup.py` do). Page 11.2, helper 5.4 (both unchanged).

### Fixed
- **B111:** PR #218's `test` job (run 47248441105, Dec 3) was cancelled by the job's 20-minute limit: `npx playwright install --with-deps chromium` took 1,035 s (47 s on that PR's run before) because apt fetched 35.1 MB of fonts and graphics libraries from the Ubuntu mirror at 34.7 kB/s, and `npm test` was cut off with no failure. The same stall on `main`'s post-merge run would block `tools/release.sh`.
- **The `test` job now runs in `mcr.microsoft.com/playwright:v1.65.0-noble`**, the image at the version `package.json` pins, with `--user 1001 --ipc=host` (the runner's own user, as Playwright's CI docs set it, so git can read the checkout; Chromium's shared memory). No `actions/setup-python`: `.venv` is built from the image's own Python (`python3 -m venv --without-pip`, then pip's pinned zipapp installs `requirements-dev.txt`). A step fails the job when the checkout has no release tags (the tests that compare with the last release would otherwise skip). `npm test` has its own 15-minute limit; the job's is 25.
- **`make-zip.sh` falls back to Python's `zipfile` where `zip` isn't installed** (the image has none): the same folders and files, junk left out. Where `zip` exists it runs exactly as before, so release ZIPs are built as they were.
- PR #220, the first attempt, is closed: in a container, setup-python handed over the runner's cached Python, whose `ssl` module couldn't load the image's OpenSSL, so pip couldn't install Ruff.

### Tests
- Python: `TestPrePushHook.test_ci_test_job_runs_in_the_playwright_image_of_the_pinned_version` (the image tag matches `package.json`'s `playwright`, `--user 1001`, no `--with-deps`, `apt-get` or setup-python, the pinned Ruff from `requirements-dev.txt`, `npm test` with its own limit) and `TestZip.test_make_zip_without_zip_uses_python` (with no `zip` on `PATH`, the ZIP holds the same files). Both fail on v1.89.2. `test_make_zip_contents` now shares a helper with it.

### Docs
- STATUS (release line, Enforcement), ARCHITECTURE (the workflow's row), DEVELOPMENT (the image tag goes up with `playwright`), LEARNINGS (container-job gotchas), BACKLOG (intake of B110 #217, B112 #221, B113 #222 and B114 #223, and L1's done lines dropped, carried from the `docs/intake-b110` branch). The plan is `docs/plans/B111.md`.

## [1.89.2] - 2026-12-03
**CLAUDE.md says how work is executed** (#215). PATCH (docs only: nothing changes in what the page, helper, skill steps or `catchup.py` do). Page 11.2, helper 5.4 (both unchanged).

### Docs
- CLAUDE.md: a short "How work is executed" section after "Every change": plan, build, test and evaluate on different model tiers, the PASS / FIX / RE-PLAN verdict, at most two fix rounds then a re-plan, a red CI going back through the same loop, and the short path for small behavior-neutral changes. The local agent definitions and saved workflows live under `.claude/` (not committed).
- STATUS (release line).
- BACKLOG: (one device name reworded to "one of the owner's Chromes" for the privacy rule) intake of B103 (#202, option B+), B104 (#207), B105 (#208), B106 (#209), B107 (#210), B108 (#211), B109 (#214) and F54 (#213), carried on this PR from the `docs/intake-b103` branch.

## [1.89.1] - 2026-12-03
**Every run writes its record the same way, from one command** (B102 #200, reopened). PATCH (a fix: the v1.87.0 rule, now followed). Page 11.2, helper 5.4 (both unchanged).

### Fixed
- **B102, seen on the owner's page (Dec 3, the 5 and 6 AM runs on 1.89.0):** quiet runs on added chats moved `lastRefresh` and left `coverage` on the night before's line; every `coverage` still read "Refresh 798 (6:00 AM, scheduled): …", never "Refreshed <date>, <time>: …"; and only the first chat's run moved `meta/chat.versions.browsers.<id>.at`, the added chats' and the group's runs after it writing no `meta/chat` `{versions}`. Why: `coverage`'s form was stated only in `references/database.md`'s field list, which no run path sends Claude to, and step 7 said "start from `catchup.py versions TZ`", whose output held only the first chat's `{lastRefresh, versions}`, with database.md › Versions adding "write its `lastRefresh` and `versions` as printed, adding `coverage` and this run's `browsers` entry". So a run copied the coverage line it found, wrote the printed `lastRefresh` to an added chat's record, and had no `versions` it could put there. A chain's runs share one conversation, so a reference read once early on isn't read again.
- **`catchup.py versions TZ --added=N --chrome=DEVICEID --helper=V`** (a group: `--posts=N --comments=M`; `--chat=KEY` for an added chat or group) now prints every update of the run's record, keyed by document: the first chat's `meta/chat` `{lastRefresh, coverage, versions}` (`refresh` the same string as `lastRefresh`, and this Chrome's `browsers` entry `{helper, at}`); an added chat's or group's `meta/chat-KEY` `{lastRefresh, coverage}` and `meta/chat` `{versions}` without `refresh`. `coverage` is "Refreshed Thu Dec 3, 6:00 AM: 12 new messages." (or "1 new post and 5 new comments.", or "nothing new.") on every path. Without the counts, the Chrome or its helper it stops and names them. Without TZ it prints `{page, helper}` as before.
- **Each run path names the command and both writes itself:** SKILL.md step 7 (the first chat's write, and an added chat's or group's two), step 3's nothing new (`--added=0`, the same writes), `references/chats.md` › Writes (new messages or nothing new, with `--chat=KEY`), `references/groups.md` step 7 (`--posts --comments`), troubleshooting's "nothing left to build" and catchup.py's own message for it. database.md: `coverage` is exactly what the command prints, never typed or copied from the last one; Versions starts from the full command; a Chrome's entry comes from it. SKILL.md stays under 20,000 bytes (19,961) by trimming wording elsewhere.

### Docs
- STATUS (release line, Update notices), DECISIONS (a row: the record writes come from `catchup.py versions`), BACKLOG (L1's B102 check now names v1.89.1; it stays open for the owner's next runs). Copies of database.md by `npm run sync`.

### Tests
- Python: `TestVersionsCmd` (every coverage line starts "Refreshed <date>, <time>:" for the first chat, an added chat and a group, new or nothing new, with the run's own `lastRefresh`; an added chat's and a group's two updates; the first chat's one with `refresh` and the Chrome's entry; missing counts, Chrome or helper stop it; the CLI, bad counts refused). `TestRecordWritesOnEveryPath` (each path: first chat new / nothing new, added chat new / nothing new, group, "nothing left to build", names `meta/chat-KEY` `{lastRefresh, coverage}` and `meta/chat` `{versions}`, or the first chat's `meta/chat` `{lastRefresh, coverage, versions}`, and runs the command with its arguments; no doc gives coverage a form of its own). All fail on v1.89.0. `TestOneVersionsRule`, `TestUpdateNotice` and step 7's manifest test follow the new wording.

## [1.89.0] - 2026-12-03
**Run stats in Settings, one short run line on the chat** (F52 #189, the owner's pick: option C, chat top "one short line"; folds in B66). MINOR (page features, skill procedure). Page 11.2; helper 5.4 (unchanged).

### Fixed
- **F52, asked (owner, Dec 2):** the chat's header said "Last refreshed" twice and never when the next run was; the schedule line's "Next refresh about …" showed only while a chain's `nextAt` was ahead, so never for a recurring task. Nothing kept any run before the last, so nothing could say how long runs take.
- **B66, seen (Nov 26):** on All chats the refresh note still said "The choice above only filters what's shown", though the Show messages box is hidden there. All chats now leaves that sentence out.
- A chat's line said "it reached the 15-minute limit" whatever the limit; it now reads `meta/chat.runMinutes` (as `run-plan` does).

### Added
- **The run history, `refresh/runs` (skills):** every run over every chat ends with one more write: `{runs, at}`, the runs of the last 14 days (at most 1,000), oldest first, each `{run, end, n, of, added, why ("done", "limit" or "error"), sched, left?, failed?, later?, missed?}`. `catchup.py run-plan --runs=RUNS.json --added=N` builds it at the run's end into `runs-doc.json` next to RUNS.json, and the run sets it with `file_path` (pinned; refused: read again, build again, set once more), so two weeks of runs never pass through the conversation. A one-chat page records its run after step 7 the same way (`references/chats.md` › Run history; SKILL.md step 7 points there). `missed` lists the scheduled starts no run made since the run before it, worked out from `meta/chat.schedule` and the last scheduled run (runs `every` apart, a chain's less 3, inside the hours, the window's start after them): a run that never started can't write anything, so a missed run is an inference the next run records, and `refresh/schedule.misses` (chain runs that started and couldn't reach Chrome) isn't used, since those runs are recorded as stopped.
- **The lock says where a run is:** while a chat runs, `run-plan`'s `refresh/status` carries `run` (its `runAt`), `i` and `of` ("chat 2 of 4").
- **Settings › For all chats › Runs (page):** under Stop a scheduled run after: Now (a run going: its chat, its place, when it started, minutes so far), the stopped or overdue warning, Last run ("9:01–9:15 AM · 14 min · 3 chats · 4 new messages", with who wasn't reached and why), Schedule (the summary and next run), Usually ("About 14 min (12–16 over the last 10 runs)", from 3 runs that reached every chat), and a Run history: the last 14 days in one line, a chart of each run over 3 days (a bar per run, your time limit as a dashed line, runs that hit it or stopped in the warn colour with a ▲, a ring per missed start, the run going now dashed) or by day over 14 days (each day's shortest to longest run with a dot at the typical one), hover, tap or arrow-key tooltips, Recent runs, and the runs that hit the limit, stopped or were missed; an empty state before the first recorded run. The For all chats row says the last run, or "running now" / "run overdue".
- **A recurring task's next run:** with no `nextAt` (a recurring task writes none), the next run is the later of the last scheduled run's start and `lastRunAt`, plus `every`, at the window's start when that falls outside the hours; over 30 minutes past inside the hours with no run going, it's overdue.

### Changed
- **The chat:** both "Last refreshed" lines and the schedule line are gone; one line at the top says "Last run 10:01 AM · next about 10:58 AM · Runs in Settings ›", or "Running now: Camera Club, chat 2 of 3 · last run …", "Overdue: the 9:01 AM run hasn't started · last run …", "Last run 9:01 AM, Book Club not reached (your 30-minute limit) · next about …" or "… stopped early, … not reached". The link opens Settings at Runs. A stopped chain's warning and the missed-runs warning stay under it. Before any history, the last run comes from `refresh/skipped` or, on a one-chat page, `refresh/status`, else `meta/chat.lastRefresh`. Settings' chat lines say "Refreshed …".
- `references/chats.md` (Run history; steps 1, 3 and 4), `references/database.md` (`refresh/runs`, the lock's `run`/`i`/`of`, what the page shows; copies by `npm run sync`), SKILL.md step 7 (one line, within its 20 KB). README, STATUS, ARCHITECTURE, DECISIONS (two Scheduling rows). Backlog: F52 and B66 done; F52's live check goes to L1. This release also ships a backlog-only commit (768539a): L1 gets B99's check during a run.

### Tests
- Python (`TestRunHistory`): a run that reached every chat records itself (`later` counted); the limit, a failure and a stopped run (one that reached nothing too); 14 days kept, oldest first, a retried write replacing its own entry, odd entries dropped; at most 1,000; no `refresh/runs` yet and no `refresh/skipped` (a one-chat page); nothing changes without `--runs`; missed starts from a chain, overnight, at the window's start, a recurring task, all day, the cap, and none for manual, odd hours or a gap over 14 days; a run records what was missed since the last scheduled run (not one the user asked for in between); across a daylight-saving change; the CLI. The lock's `run`, `i`, `of`.
- Page (new section `runsF52`, fixed clock): no history (from `lastRefresh`, empty state), 1, 3 and 14 days of runs (bars, rings, ▲, the limit line and label, the summary, both tables, a bar's tooltip, the 14-day chart with its dots and ▲), the limit and stopped lines, running (the line, the row's chip, Now, the dashed bar and row), a late recurring task (overdue) and a stopped chain (no "next", the warning stays), from `refresh/skipped` with the limit from `runMinutes`, the link opening Settings at Runs, no "Last refreshed" anywhere, B66, a live update, 390 px with no sideways scroll in light and dark, a chain armed outside the hours (the line names the window's start), a recurring task's next run after a run you asked for, a one-chat page. The schedule tests read the schedule's line from `scheduleView` (shown in Runs); U27 reads the run line; MIG4 allows the window's dropped "Last refreshed".

## [1.88.0] - 2026-12-03
**Needs you: a ✓ Done on each item, on every device, with Dismissed (N) and Undo** (F53 #201, the owner's pick: option B). MINOR (page features, skill procedure). Page 11.1; helper 5.4 (unchanged).

### Added
- **✓ Done on each Needs you item (page):** a chat's Summary, a group's Summary and All chats' cards. A done item leaves Needs you and every count (the strip's "mentions of you", All chats' cards and total, the chat column) and folds into a closed "Dismissed (N)" under Needs you, each with when it was done and Undo.
- **Kept page-only per chat (page):** `meta/needs` (`meta/needs-KEY` for an added chat or group), one field per item, as `meta/read` (F50): a chat's mention as `m<its message numbers>` `{i, top, at}`, done while every one of its numbers is stored; a group's comment as `c<rid or cid>` `{t, p, k, n, at}` with the notifications matched to it, so All chats drops them too; a notification as `n<id>` `{t: its at, n, at}`. One `update` per press (a `set` only to create it), `{"__delete__": true}` for Undo, and entries at or below the marker (`caughtUpI`; a group's `caughtUpAt`) dropped at each write. Every device's open page follows it live (a listener on the open chat's document and one per chat for All chats).
- **Comes back (option B):** a done item shows again as before when a newer message joins its conversation or replies to one of its messages (the chat's threading), when a comment stored after the press joins a group comment's thread, when Claude's rebuilt mention gains a newer number, or when Facebook re-tops its notification with a newer `at`. All chats reads another chat's threading (a group's comments) only while that chat has done items: one more listener for each such chat, none otherwise.

### Changed
- **The summary across chats leaves done mentions out (skill):** `references/chats.md` step 1 also reads each chat's `meta/needs`/`meta/needs-KEY`. `references/database.md` documents `meta/needs` (page-only). Copies in setup and replies by `npm run sync`. README, STATUS, ARCHITECTURE, DECISIONS. Backlog: F53 done.

### Tests
- Page: new section `needsDone`: a Done on All chats' card writes `meta/needs-cam` (`set`, one field) and drops the item from the card, the column and All's total into a closed Dismissed (1), with only that chat getting the extra listener; Undo removes the field and stops it; a chat's Summary Done writes one field to `meta/needs` (never `meta/chat`) and drops it from the list, the strip and the column; a second device at 390 px shows it done, scrolls no wider than the screen with Dismissed open, and its Done reaches the open page live; come-backs: a newer conversation member, a newer reply on another chat seen from All chats, a rebuilt mention with a new number, a newer reply in a group comment's thread (from All chats, reading the group's comments), a re-topped notification; a group comment's Done stores its matched notification and the group's All chats count drops it; entries at or below `caughtUpI` and a group's `caughtUpAt` are dropped in the next write; `chatPath` gives `meta/needs-KEY`; All chats at 390 px with every Dismissed open.
- Python (`test_tools.py`): `references/chats.md` step 1 leaves done mentions out; `meta/needs` documented.
## [1.87.0] - 2026-12-03
**One rule for `versions` and `coverage`, whichever chat or group a run refreshed** (B102 #200, the owner's pick: option A). MINOR (skill procedure; the `coverage` sentence users see). Page 11.0 and helper 5.4 (both unchanged).

### Fixed
- **Seen (owner, Dec 2, read only):** the added chats' `meta/chat-KEY.versions` stayed as one morning run wrote them (an older page and helper, with Claude in Chrome's labels in `browsers.*.name`), while later runs wrote only `lastRefresh`; one chat's `coverage` named a refresh from the night before by its time alone. Cause: the references disagreed. `database.md` › Versions said to write `versions` with every `lastRefresh` (so a run put it in an added chat's own record), `chats.md` said not to write it for an added chat, and `groups.md` put it in the group's record; v1.86's rule to drop a stored `name` only ran with a `versions` write, so it never reached those records. And SKILL.md's nothing-new path (step 3) wrote `{lastRefresh, versions}` while step 7 says every path writes `{lastRefresh, coverage, versions}`.

### Changed
- **`versions` goes only to `meta/chat`** (refresh SKILL.md step 7, `references/database.md` › Versions, `references/chats.md` › Writes, `references/groups.md` step 7): every run writes it there with its Chrome's `browsers` entry, whichever chat or group it refreshed, so a Chrome used only for groups now reaches Settings › Your Chromes. An added chat's or group's run writes `meta/chat` `{versions}` without `refresh`: `refresh` stays the first chat's copy of `meta/chat.lastRefresh`, which the page compares it with. A chat's or group's own record gets `{lastRefresh, coverage}`, never `versions`.
- **`coverage` on every run:** nothing-new runs write it too (SKILL.md step 3, troubleshooting's "nothing left to build" and its `catchup.py` message, chats.md's Nothing new), and it starts with the run's `lastRefresh`: "Refreshed Wed Dec 2, 1:58 PM: nothing new." (`references/database.md`).
- SKILL.md stays under its 20 KB cap (19,992 bytes): step 1 drops a sentence of rationale. `database.md`'s copies in setup and replies by `npm run sync`. STATUS, DECISIONS (Chromes). Backlog: B102 done; its live check goes to L1. The one-time removal of the stale `versions` from the owner's added chats' and group's records is done by hand on their page after the release, not by the plugin.

### Tests
- Python (`test_tools.py`, new `TestOneVersionsRule`): every `` `meta/chat` `{lastRefresh, …}` `` write in the skill names `lastRefresh, coverage, versions` and every `` `meta/chat-KEY` `` one `lastRefresh, coverage` (SKILL.md's nothing-new path and step 7, troubleshooting, database.md, chats.md, groups.md, and `catchup.py`'s message); SKILL.md step 7, database.md › Versions, chats.md › Writes and groups.md step 7 each say `versions` goes only to `meta/chat`, whichever chat or group the run refreshed, and the three references give the `meta/chat` `{versions}` write without `refresh`; a group's record no longer lists `versions`; `coverage` is written by every run and carries its date. All three failed on v1.86.0's text. `test_lastrefresh_is_always_written_with_versions` now leaves out a chat's or group's own record.
## [1.86.1] - 2026-12-02
**The owed-photos count is checked after an import** (B101 #199, the owner's pick: option B). PATCH (a page fix). Page 11.0; helper 5.4 (unchanged).

### Fixed
- **B101, seen (owner, Dec 2):** after an import that stored all 4 of its photos and wrote `photosOwed: null` last, `meta/chat.photosOwed` read `{n:4}` with the `at` of the import's first write, and `refresh/lastImport` had no `owedWrite`. The page's own writes were right; the import's first write had landed again (the runtime's writes are last-writer-wins and "a retried write can apply twice").
- **The check (page):** `recheckMs` (10 s) after an import ends, if the tab is still open, it imported nothing since, the import lease is free and `refresh/lastImport` is still that import's, the page reads the chat's `meta/chat` (`meta/chat-KEY` for an added chat) once. When `photosOwed` differs from what the photo blocks owed at the import's end, it writes that count again and adds `{reverted: <the photosOwed it found>, repaired: true}` to that import's `owedWrite` (`failed` instead of `repaired` if the write fails), so the next time names the write that came back. Nothing is written when the count is right.

### Changed
- `references/database.md` (copies in setup and replies by `npm run sync`) and `references/photos.md` describe `owedWrite.reverted`; ARCHITECTURE, STATUS. Backlog: B101 done, its live check goes to L1. Also ships the backlog-only commits that waited on a branch: F52's options moved into Settings (#189), and the intake of B101 (#199), B102 (#200) and F53 (#201).

### Tests
- Page, new section `owedRecheck`: the stand-in store can land a write again on cue (`__rt.replay`, when the import's last record is saved, with no timer) and logs document reads (`__rt.docGets`). The owner's shape (a chat at #9, then #0-#520 with 4 photos in a new block) reproduces their record ({n:4}, that write's `at`, no `owedWrite`); with Playwright's clock run 10 s on, the page writes `null` again and `lastImport.owedWrite` is `{reverted: {n:4, fromI:504, toI:520, at}, repaired: true}`. With no write come back, the check reads `meta/chat` once and writes nothing. An added chat's check repairs `meta/chat-cam` and records it in `refresh/lastImport-cam`. The check is off in every other page test (the stand-in sets `recheckMs` far out unless a test sets it), so no test's own `photosOwed` changes can race it.

## [1.86.0] - 2026-12-02
**Your Chromes: name each Chrome, and choose the one runs use** (B100 #193, the owner's pick: option B; B81 #137, the owner's pick: option A). MINOR (page features, skill procedure). Page 10.9; helper 5.4 (unchanged).

### Fixed
- **B100, seen (owner, Dec 2):** the page and run reports named Chromes by Claude in Chrome's labels ("Browser 1", "Browser 2"), which swap when the extension reconnects, so the helper-behind notice named the wrong Chrome; nothing stored a name the user chose.
- **B81, seen (Nov 27):** a "send replies" run with two Chromes connected stopped with "several Chrome browsers connected: choose one", and auto-approved replies waited up to 30 minutes for the next refresh.

### Added
- **Settings › For all chats › Your Chromes (page):** each Chrome a refresh recorded (`meta/chat.versions.browsers`, by `deviceId`), newest first, with its short id, last helper and last refresh, and a name field ("Name it" until named). A name is trimmed, its spaces folded, capped at 40 characters, shown as text, and saved on Enter or on leaving the field as one field, `meta/chat.chromeNames.<deviceId>` (a cleared one writes `null`).
- **Chrome for runs (page):** a select of No choice and each Chrome by its name, saved as `meta/chat.runChrome` (a `deviceId`, or `null`). The chosen row is marked "runs use it" and says whether the last refresh ran in it, or that the last run stopped because it wasn't connected.
- **Runs use the chosen Chrome (skills):** `references/helper.md` › Which Chrome, read by refresh step 2 and replies step 4 (and so by a reply check that hands over): with `runChrome` set, `list_connected_browsers`, `select_browser` that `deviceId`, and when it isn't connected stop with `refresh/status` `{state:"error",step:"chrome",chrome,message:"<its name> isn't connected"}`, never using another Chrome. It explains why this is allowed: Claude in Chrome says never to pick a Chrome yourself, and here the user made the choice on their page. With no choice, runs behave as before; a scheduled run's stop now points at Your Chromes.

### Changed
- **The page names a Chrome only by the user's name:** the helper-behind notices (D and E) say "Chrome “Work Mac”", or "an unnamed Chrome (last used Dec 1)" with a Name it button that opens Your Chromes at its field. A label a run stored (an entry's `name`, or the key of an entry from before v1.56) never reaches the page, its notice's dismissal key included.
- **Runs never store or quote the extension's label:** `references/database.md` › Versions writes `browsers.<deviceId>` as `{helper, at}`, drops a stored `name` (`{"__delete__": true}`) and drops old keys that aren't a `deviceId`; reports, questions and status messages name a Chrome by `chromeNames`, else "an unnamed Chrome (6c1d2e3f)" with a pointer to Your Chromes, and asking which Chrome lists them by those names. The "Browser 1" example is gone. Copies in replies and setup by `npm run sync`.
- `references/database.md` documents `meta/chat.chromeNames` and `meta/chat.runChrome` (page-only). README (Requirements), STATUS, DECISIONS (a Chromes table), ARCHITECTURE. Backlog: B100 and B81 done; their live checks go to L1. The one-time seed of the owner's two names (option B) is done by hand on their page after the release, not by the plugin.

### Tests
- Page: notices name Chromes by `chromeNames` and never show a stored "Browser 1"/"Browser 2" anywhere on the page (markup, text, field values), after a swap of labels too; an unnamed Chrome reads "an unnamed Chrome (last used <day>)" with Name it, which opens Settings at its "Name it" field; an old label-keyed entry is unnamed, has no Name it and its key is nowhere on the page; a blank or non-text name is no name; a dismissal follows the `deviceId` through a rename. New section `chromes`: the list (newest first, not the `"Chrome"` key or an old key), saving writes exactly `{chromeNames:{<id>: name}}` (trimmed, capped at 40, markup as text, cleared to `null`) and `{runChrome}`; a run's write pinned before the page's is refused, and sent again keeps both; the choice round-trips through a reload; the chosen row shows a run that found it missing and a refresh that ran in it; no sideways scroll at 390 px; the empty list. The notice tests' Chromes "Home" and "Work Mac" are named in `chromeNames`.
- Python (`test_tools.py`): no skill text quotes the extension's labels, tells runs to store `name`, or uses its display name; Which Chrome has the `runChrome` rules, the reasoning and the naming rule; refresh, replies and reply-check name `runChrome`; the page reads no stored `name`; both fields documented as page-only.
- Sim: the refresh steps' marker for step 2 follows its new start.

## [1.85.0] - 2026-12-02
**The chats in a column on the left on a wide window, and a folded Chats list on a phone** (F51 #187, the owner's pick: option B). MINOR (page features). Page 10.8; helper 5.4 (unchanged).

### Added
- **Chats, a column on the left from 960 px wide:** All chats (with its total "need you"), each chat and group with its tag, "need you" count and its state line when paused or waiting for its first refresh, then Add a chat, as the title menu listed them. One click switches, from anywhere on the page, and the chat opens at its top. The board's #177 layout: 260 px, sticky, never taller than the window, scrolling on its own, beside the content and never over it. While this tab stores photos or packs, the other chats are disabled, with the note the menu showed.
- **Under 960 px, a folded "Chats (N)" list** at the top of the page (with All chats' "need you" total), in the page's flow so it pushes the page down rather than covering it. A pick folds it again; so does Escape.
- The title names the chat on screen and is no longer a menu. A page with one chat has no Chats: its title, and a small Add a chat beside it (Settings ⚙ › Add a chat as before).

### Changed
- "Pick … in the title" in the page's notes now says "in Chats". Setup's `SKILL.md` says where Add a chat is now (Add a chat beside the title, or in Chats); `references/chats.md`, `references/database.md` and `references/reactions.md` say Chats for the title's list. README, STATUS, ARCHITECTURE, DECISIONS. Backlog: F51 done.

### Tests
- Page section `chatColumn`: at 1440 and 1000 px and at phone width (390), with 2 and 12 chats: no sideways scroll; the column sits beside the content and no point on the content's edge hits it, at the top and scrolled far down; sticky and no taller than the window, and at 420 px tall it scrolls on its own and an entry scrolled into it opens with one click; one click switches (and All chats goes back), the title naming the chat; on a phone the folded list opens, switches, folds again and folds on Escape, above the title and in the flow; each entry's name, tag, count, state line and disabled state read exactly as the last release's title menu read them from the same database; narrowing to 700 px folds the column and widening brings it back; a one-chat page's Add a chat opens Settings at Add a chat. Every step waits for the state it needs, with no fixed waits.
- The tests that used the title menu pick in Chats (`mcPick` opens the folded list first under 960 px, and waits for the view it picked). BD12 measured from the first `nav` on the page, which is now Chats; it measures from the tabs (`nav.tabs`), as it meant to.

## [1.84.0] - 2026-12-02
**Mark caught up sticks: All chats folds what you've caught up on, a marker never goes back, a log of presses, and groups get a marker** (B99 #191, the owner's pick: A + B + C). MINOR (page features, a refresh step). Page 10.7; helper unchanged.

### Fixed
- **Seen (owner, Dec 2):** after Mark caught up, the same messages kept coming back. The marker stuck; what came back was All chats › Across your chats, which showed every point until every chat's `caughtUpAt` was later than the summary's time and never compared a point's citations with that chat's marker, so a click in one chat hid nothing there, and a run's end (a later time) brought every point back.
- **A (page):** a point whose every citation is at or before its chat's catch-up start folds into a closed "N points you've caught up on", whenever the summary was written; a point with no citation, or one citing a chat the page doesn't know, stays. Mark caught up and Mark all caught up never lower a marker: each writes the larger of a fresh read of the stored `caughtUpI` and the newest message the tab has loaded, so an old tab or a second device can't move it back. Each press is logged in the new page-only `meta/marks` (the last 20, one field per press: time, chat, message, whether a refresh was going, and when a higher marker stood), never `meta/chat`, which Claude writes pinned; the log is listed under Summary (a chat's own presses) and All chats (all of them), and a press's line shows at once without waiting on the page's own listener (on claude.ai the first press's line showed only after a reload). The header says when you pressed it ("last Mark caught up, pressed Wed, Dec 2, 9:02 AM"), and All chats says your last press. Mark all caught up says what it marked and what it skipped (a chat out of All's totals, or one with nothing stored yet).
- **B (refresh skill):** `references/chats.md` › The summary across chats reads each chat's and group's marker again just before drafting, so a press during a run isn't drafted back in.
- **C (page):** groups get a marker, `meta/chat-KEY.caughtUpAt`, set by a Mark caught up on the group's Summary (top and bottom) and by Mark all caught up, which said "All caught up." while skipping groups. The group's Needs you leaves out notifications and comments stored at or before it, and its All chats card counts its last import as new only until it's marked after it. A group import now merges only its own fields into `meta/chat-KEY` (it set the whole document from its read), so a press during an import stays. In Across your chats a group's citations fold once it was marked after its last import.
- `references/database.md` (`meta/marks`, a group's `caughtUpAt`), README, STATUS, DECISIONS. Backlog: B99 done.

### Tests
- Page `caughtUp` (new): with mock Trail, Cam, Book and a group, Gear: Mark caught up in Trail while a refresh runs folds only Trail's point, is logged with `run: true`, and the header says when it was pressed; the run's end writes the summary across chats again with a later time and the point stays folded; an old tab (newest loaded #7) pressing Mark caught up after another device marked #9 keeps #9 and logs that a later marker stood; Mark all caught up marks the chats and the group, keeps #9 although that chat's `lastI` says 7, skips and names a chat out of All's totals, folds every point with citations (the group's too), and zeroes the group's counts; the summary written again stays folded; a group import after the marker writes `meta/chat-gear` with `update` and only its fields; the group's Needs you shows only what came after, and its own Mark caught up empties it and is logged; the log keeps 20 presses, dropping the oldest in one `update`; a press's line shows with the `meta/marks` listener failing.
- Page `multiChatAll` SD7: Mark all caught up folds the point citing Cam #2 and Trail #4 and keeps the one citing no known chat (was: "caught up in every chat since"). `multiChat` PG4/DM10: Mark caught up writes `meta/chat-book` and `meta/marks`.
- Python `TestAcrossChatsRereadsMarkers`: `chats.md` reads the markers again before drafting.

## [1.83.0] - 2026-12-02
**A quiet chat no longer pastes a reactions-only capture that changes nothing** (B95 #183, from the owner's runs). MINOR (helper and refresh behavior changes). Helper 5.4; page 10.6 (it carries the helper).

### Fixed
- **Seen on the owner's added chats (Nov 30 to Dec 2, helper 5.1 to 5.3):** with no new messages and no reaction changes, runs came back `same:false` and pasted a capture whose import said "Reactions on N stored messages: no changes". Three triggers, each now reproduced by a test:
  1. **The messages read by id were in the digest.** Which of them a run got to varied with its 45 s time cap and as `rxIds` changed, so the digest rarely matched.
  2. **After Mark caught up**, `rxBack` was 0 while the stored digest named the 104 messages read before, so it couldn't match, and the next run pasted once (Dec 1).
  3. **The run after one with new messages.** The digest covered the stored messages read before that run's new ones. At the next run the newest N included those new messages, so it never matched: the mod chat's stored count of 39 against 43 read on Dec 2 was the 4 messages imported the run before. Without a catch-up marker, the next run read only those new messages, so that couldn't match either. Every quiet run after an active one pasted once.
- **Helper 5.4 (the owner's pick: B):** each message read by id is compared with what the page stores for it (`rxHave`, which `scan-args` takes from WORK). Ones the helper didn't get to don't count. One with nothing stored given always captures: an `rxWant` message, a reaction Claude couldn't confirm. The digest no longer holds the by-id reads. It covers the newest N of what the next run reads again: the stored messages read plus this run's new ones, or with `rxFrom:"last"` (no catch-up marker) the new ones alone, at most 400. A run asked for nothing back (`rxBack` 0) has no range to compare. A capture with new messages carries `rx` (even empty) and `rxsum`, so the page keeps that digest. The scan's `rx.ids` adds `changed` and `unknown`. The first quiet run after the update may paste once, since the stored digest is in the old form.
- **`catchup.py`:** `scan-args` adds `rxHave` (each `rxIds` message's stored `x`/`xw`, none for `rxWant`'s) and `rxFrom:"last"` when there's no marker. New `rx-sync WORK RUN` brings WORK's copy of the reactions up to the chunks a reactions-only import changed, so the next `rxHave` matches the page. `build` shares its merge.
- `references/reactions.md` › Late reactions: the new args, what counts as nothing changed, `rx-sync` after an `rxOnly` paste that changed messages, and a fresh bootstrap when the scan saw a by-id change the page says isn't one. `references/helper.md` (args, older helpers), ARCHITECTURE, DECISIONS, STATUS. Backlog: B95 done; B100 (#193) taken in.
- **Not B95:** a run that pasted an added chat's 7 new messages a second time is SKILL.md step 4's confirmation paste ("No photos: paste once more for 'Nothing new'"), which is by design.

### Tests
- Sim "B95: messages read by id are compared one by one": #60 (2 👍, who reacted) and #20 (none) match what's stored, so a quiet run is `same` whether it reads both again, only one (`rxIdMax:1`, as a time cap does) or #20 is no longer asked for; a 👍 since stored, or #60 with nothing stored (rxWant), captures.
- Sim "B95: the run after Mark caught up pastes nothing": `full` with `rxBack` 0 and a stored "104:…" digest captures nothing; the next run's new messages carry `rx` [] and a "20:…" digest.
- Sim "B95: the quiet run after new messages pastes nothing": with a marker (digest 50: #70–#99 read plus 20 new) and without (`rxFrom:"last"`: 20), the next quiet run matches, and a 👍 on one of last run's new messages still captures.
- On helper 5.3 the cases above fail (11 of 14 checks). The B69 sims follow the new digest. Python: `scan-args`/`recheck` give `rxHave` and `rxFrom`; `rx-sync` updates WORK, says when it already matched, and stops on a message that differs in more than its reactions.

## [1.82.0] - 2026-12-02
**Mark caught up at the bottom of Summary and on Messages, and Mark read per conversation** (F50 #186, the owner's pick: option B, read conversations folded into "Read (N)"). MINOR (page features). Page 10.5; helper 5.3 (unchanged).

### Added
- **Mark caught up** at the top and bottom of Messages and at the bottom of Summary, beside the one at Summary's top; all run the same `markCaughtUp` (`meta/chat.caughtUpI`). All chats has Mark all caught up at its bottom too.
- **Mark read** on each conversation in Messages › Threaded and on each Summary card. A read conversation folds into a closed **Read (N)** at the bottom of both views, where it can still be opened, and **Mark unread** puts it back. When a later run adds a message newer than the one it was read at, it comes back to its place marked "N new since you read it", until it's marked read again or you catch up past it.
- **`meta/read`** (`meta/read-KEY` for an added chat), written only by the page: `{convId: the conversation's newest message number when read}`. One field per `update` (a `set` only to create it), `{"__delete__": true}` to drop one, and entries at or below `caughtUpI` dropped at each write; never `meta/chat`, which Claude writes pinned. It's in the db, so it follows the owner to the phone. The page's help says where the buttons are. `references/database.md` (and the copies setup and replies carry), README, STATUS, ARCHITECTURE, DECISIONS. Backlog: F50 done; B99 (#191, Mark caught up seems not to stick) taken in with its options.

### Tests
- Page `markRead`: Mark read in Threaded and on a Summary card folds the conversation into a closed Read (N), last in Threaded and at the bottom of Summary's conversations, in both views; the first write creates `meta/read`, the next updates one field, and `meta/chat` is never written; Read (N) opens and its conversation's thread is there; Mark unread drops the entry; a second device (a phone at 390 px, opened on the same database) shows the same Read (1), and its Mark read reaches the open page live; at 390 px Messages and Summary with Read (N) open scroll no wider than the screen; a later message brings the conversation back "2 new since you read it"; Mark caught up at Messages' bottom, Summary's bottom and Messages' top each save `caughtUpI` and write nothing to `meta/read`; a later Mark read drops the entries at or below `caughtUpI` in the same update; an added chat's document is `meta/read-KEY`. All fail on page 10.4 (no Mark read, no buttons).
- Page `multiChatAll` SD7 clicks the new Mark all caught up at the bottom of All chats.

## [1.81.0] - 2026-12-02
**A group's mention is read in the run that sees it, and a re-topped notification no longer flips the notifications cursor** (B96 #184, B97 #185, from the owner's group runs). MINOR (helper and refresh behavior changes). Helper 5.3; page 10.4.

### Changed
- **B96, seen on the owner's group (Nov 30, run 758):** a notification named a mention with its comment and reply ids, but `groupPost` with `known` stopped at the first stored comment on screen (`read:10`), so the mentioning reply, under an older comment, waited a run, and nothing said it was missing.
- **Helper 5.3, `groupPost` (the owner's pick: A + C):** A: it always scrolls to the end of the comments (the 400-comment and 80-scroll caps stay) and then opens every "View N replies"; `known` is ignored. C: `groupPost{want:[ids]}` takes a notification's comment and reply ids; while any isn't read it nudges the list and scrolls on with more patience (two more rounds), and answers `missing:[ids]` for any still not read. `notifs` answers `want` (each post's comment and reply ids) for it.
- **B97, seen on the owner's page (Dec 1, three runs in a row):** Facebook moves an updated, aggregated notification back to the top with its old `notif_id`, so `notifs`' single cursor (`notifSeenTo`) flipped between items: each run re-read one it had read, and a new item under a re-topped cursor would never have been read.
- **Helper 5.3, `notifs` (the owner's pick: B):** a set of seen keys instead of one cursor, each the notification id and a digest of its text without "Unread" and the age. `notifs{seen, more, run}` answers as new every item whose key isn't in `seen` (a re-top that says something new, "and 2 others", is new once), keeps paging while the last item loaded isn't in `seen`, and answers `seen`: this read's keys, then the old ones, the newest 50. With no set yet, `since` cuts as before and the answer seeds the set.
- **Page 10.4:** a group capture's notification with a known id and new text replaces the stored one and moves to the top (it was skipped); the same text with another age or read state changes nothing.
- `references/groups.md` step 2 (pass `seen: meta/chat.notifSeen`, store the answer's `seen`; an older helper keeps `notifSeenTo`) and step 5 (pass `want` from `notifs`, retry once on `missing`, then say so in the group's bullet), `references/helper.md` (commands, what a helper before 5.3 can't do), ARCHITECTURE (the helper's group functions), STATUS. Backlog: B96 and B97 done. Unproven on Facebook: that sorting Newest leaves a reply's parent in place and every replies link reads "View N replies" (B96), and that a re-topped notification's text changes (B97; if it doesn't, the set still stops the flip, as option A would).

### Tests
- Sim "B96: groupPost reads past stored comments and checks the ids it was sent for": on mock post 4 (18 comments, 4 replies), with every top-level comment known and with only the newest known, all 22 are read, the reply under the oldest comment among them; `want` answers `missing` with only an id not on the post, also in a run's summary answer; with comments that load slowly (the mock's new `g_slow`), `want` keeps scrolling until the oldest comment is read. All but the control fail on helper 5.2 (`read 10`, no `missing`).
- Sim "B97: notifs keeps a set of seen keys": on the mock notifications page, items re-topped with the same text are never new again (the live flip); a new item under a re-topped one is read; a re-top with new text is new once and a read state change isn't; paging stops at the first seen last item; the set keeps 50 keys, this read's first; `since` still cuts with no set and seeds it; `want` per post. It fails on helper 5.2 (no `seen`).
- Page `groupsImport`: a notification back under its id with new text replaces the stored one, on top; the same text with another age and read changes nothing. It fails on page 10.3.

## [1.80.0] - 2026-11-30
**A screen of replies to photos or GIFs no longer reads as "Messenger changed"** (B91 #171, filed by the owner's run 744). MINOR (a helper behavior change). Helper 5.2; page 10.3 (it carries the helper).

### Changed
- **Seen on the owner's main chat (run 744, Nov 30):** `selfcheck` returned `ok:false` with `"Original message:" quotes` missing, twice. The 12 messages on screen held 3 replies, all replies to photos or GIFs, which Messenger shows with no text quote. By `references/troubleshooting.md` that stops a run as "Messenger changed". The run scrolled up on its own and went on, but a run that followed the rule would have stopped.
- **Helper 5.2 (the owner's pick: A, look one screen further):** with replies on screen but no quote, `selfcheck` scrolls up a screen and checks again, up to 2 screens (older messages load as it goes), then puts the list back where it was. It still reports the quotes missing when none shows within those 2 screens, so a real change to Messenger's reply markup still stops a run. `counts.further` says how many screens it looked. `selfcheck` stays immediate otherwise.
- `references/helper.md` › Commands and › Versions (with a helper older than 5.2, scroll up a screen or two and run `selfcheck` again when the quotes are all that's missing), `references/troubleshooting.md` › `selfcheck`, ARCHITECTURE › `mcSelfcheck()`. Backlog: B91 done.

### Tests
- Sim "E: selfcheck looks further for a quote (B91)", on the mock's new `mediareply` (replies from a given message on show no quote, as replies to a photo or GIF do) and `first` (how many messages load first) modes: every reply on screen replies to a photo or GIF with a quoted reply one screen up (ok after 1 screen), or two screens up (ok after 2); no quote anywhere, and the nearest quote further than 2 screens up, still report the quotes missing. Each checks that older messages loaded and the list is back at its place. All four fail on helper 5.1.

## [1.79.0] - 2026-11-30
**A conversation that picks up from the message just before it no longer starts mid-thought** (B93 #174, the owner's comment on the main chat). MINOR (a new build warning the refresh acts on, and a page change). Page 10.2; helper unchanged (5.1).

### Changed
- **Seen on the owner's main chat (Nov 30, run 747):** a conversation opened on a message that answered the one sent a minute before, which threading had put in another conversation. The opening message wasn't a Messenger reply and had no link, so the page's context box (B40) showed nothing above it, and it read as a reference to something not shown.
- **Now (the owner's pick: both A and B):**
  - **A, the build:** `catchup.py build` prints `WARN #i opens c with no link, n min after #p in d | …` when a new conversation's first message has no link, isn't a Messenger reply whose parent wasn't found, and the chat's previous message came at most 5 minutes before it (`NEAR_MIN`) in another conversation. The line says what to do: link it (`"links" {"i": [p, "i"]}`, `"c"` for the same person), restore WORK and build again, so the page quotes #p above it; or leave it as a new topic (`"i": null` in `links` says so and keeps the line from printing). A crossing link on a conversation's first message (in a build or a `relink`) now ends "#i opens c, so the page quotes #p above it: keep it if c picks up from there", since the page does show it.
  - **B, the page:** when a conversation's first message has no link and isn't a Messenger reply, and the chat's previous message came at most 5 minutes before it from another conversation, the context box shows that message as "Just before, in “…”", with Show #p →, fainter than a real link (dashed edge, muted text). Its message keeps Reply here and React (#176). It covers conversations built before A, in Messages › Threaded and on Summary cards.
- `references/writing-the-build.md` has a new section, Across conversations, for both warnings. SKILL.md step 6 points there in place of its old sentence on crossing links (which said the page can't show them). `references/first-run.md`: on a first run, review these lines only for the newest ~150 messages, like GUESS lines.
- README, STATUS, ARCHITECTURE (the context line) and DECISIONS (the owner's pick) say so. The backlog's B93 is closed; its live check on the owner's page moves to L1.

### Tests
- `test_catchup` `TestOpensMidThought` (8 cases): the warning at 2 and 5 minutes but not 6, from a message of this build or an earlier one; none with `"i": null`, inside a conversation, after a reply whose parent wasn't found, or on a later message of the conversation; a set link has the "opens …, so the page quotes" ending, in a build and in a `relink`. Five of them fail on v1.78.0's `catchup.py`.
- Page `messagesView`: "Just before" shows over a conversation whose unlinked first message came 1 minute and 5 minutes after the previous message, and not at 6 minutes, not over the first conversation, and not in place of a linked or reply context line; it has Reply here and React, a dashed edge and muted text; its Show #5 opens #5 in its conversation. They fail on v1.78.0's page. The B40 check that conversations starting on their own get no context line now ignores the "Just before" box, and the layout comparison with the last release's page leaves out rows inside it, which that page doesn't draw.

## [1.78.0] - 2026-11-30
**An owed photo is backfilled by the next run, whatever the owed count says** (B90 #169, from the owner's main chat). MINOR (the refresh's backfill and the page's import message change). Page 10.1; helper unchanged (5.1).

### Changed
- **Seen on the owner's main chat (Nov 30):** run 742 imported a GIF with its slot owed, but `meta/chat.photosOwed` didn't name it until run 743's own import, so run 743's `scan-args` scanned as usual and the GIF waited a run. Run 744 left two more owed slots that the count never included. It was the second time the count lagged, and nothing recorded why.
- **Now (the owner's pick: both A and B):**
  - **A:** `catchup.py scan-args` reads the `photos/b<start>` blocks covering `max(lastI − 300, 3)` to `lastI` on every run, and starts the backfill at the oldest slot they still owe (`null`), whatever `photosOwed` says. It names any block missing from SCAN, and one the page hasn't written is an empty `{}` file. When the count missed the photo, the `BACKFILL` line ends "meta/chat.photosOwed didn't count #S", and the report says so.
  - **B:** when the import's `photosOwed` write fails or is skipped (a lease stop), the page records it in `refresh/lastImport.owedWrite` (`{failed:"<error code>", repaired}` or `{skipped:"lease"}`) and the import message says so. The next lag will show its cause.
- `references/photos.md` (Backfill, Waiting) and `references/database.md` describe both. SKILL.md step 3 now says SCAN holds "the photos blocks it names", since scan-args names them every run. ARCHITECTURE › Importer and STATUS say so too. Backlog: B90 done; the live check (the next owed photo, and the cause if the count lags again) is in L1.

### Tests
- Python `TestScanArgs`: `test_169_owed_slots_backfill_whatever_photos_owed_says` (an owed slot with no `photosOwed`, or with one naming a later message, starts the backfill; the note says the count missed it) and `test_169_scan_args_names_the_blocks_of_the_last_300_messages` (the blocks it asks for, `{}` for one that isn't there, a slot older than 300 messages left to the page). Both fail on 1.77.1. The older backfill tests now give their blocks explicitly. `test_tools` checks photos.md's new Backfill wording.
- Page: OW1 (every `photosOwed` write refused: `owedWrite` `{failed:"unavailable"}`, and the message), OW2 (one refused, then saved: `repaired`), OW3 (a lease stop after a photo was stored: the message says the count wasn't updated), OW4 (no `owedWrite` when the writes go through). OW1–OW3 fail on page 10.0.

## [1.77.1] - 2026-11-30
**A backfill pasted while another chat is on screen is imported, not refused** (B94 #175, from the owner's hourly runs). PATCH (a page fix). Page 10.0; helper unchanged (5.1).

### Fixed
- **Seen on the owner's main chat (Nov 30, six hourly runs in a row):** the backfill for an owed GIF captured fine, but the page refused it: "#N doesn't match the stored message. Nothing saved." Each run fell back to `--no-backfill`, so the owed slot could never be fetched and would age out.
- **Cause:** since v1.73.0 (#161) a paste opens the chat its capture names, which empties the page's copy of the messages until that chat's chunks load. The import read stored messages older than the newest chunk from that copy, so a backfill (which repeats stored messages) found them missing. A normal capture repeats none, so it passed. The page is left on the last run's last chat or group, so the main chat's import always switched.
- **Now (the owner's pick: A+B):** the import reads the chunks holding the stored messages it checks fresh from the store (newest first, down to the capture's first message), never from the page's copy. And after a paste opens another chat, the import waits for that chat's messages to load ("Opening Camera Club… the import starts once its messages load"); if they don't load in 30 seconds, it says so and saves nothing.
- ARCHITECTURE › Importer says so. Backlog: B94 done.

### Tests
- New page section `importSwitch`, with Camera Club's messages split over two chunks (#0–#3, #4–#7) and a capture of #2–#8: IS1, pasted from Book Club, opens Camera Club and imports; IS2, with Camera Club open but its chunks not loaded, imports (the store read alone); IS3, the import waits for the chunks snapshot, reading and writing nothing for Camera Club until it arrives; IS4, a snapshot that never comes ends the wait with a clear message and nothing saved. All four fail on page 9.9 with "#2 doesn't match the stored message". The stand-in runtime gains `snapHold` (a listener's first snapshot waits for `__rt.releaseSnap`), so the wait is tested by event, never by a sleep.

## [1.77.0] - 2026-11-30
**A message quoted above a conversation has Reply here and React** (#176, the owner's report). MINOR (page change). Page 9.9; helper unchanged (5.1).

### Changed
- **Seen on the owner's page:** a conversation's context box ("Replies to an earlier message", B40) showed the earlier message with only Reply in Messenger ↗ and Open photo ↗. To reply or react from the page, the owner had to click Show #N → and find the message's own row. The box drew its messages as read-only copies since v1.19.0.
- **Now (the owner's pick: full actions):** every message in the box has Reply here and React, which act on the message itself, as from its own row. A composer opened there stays in that conversation's box when the page redraws.
- README says so. Backlog: B93 (#174) and B94 (#175) added.

### Tests
- Page `messagesView`: both messages in the "lend" conversation's context box (#30 and its photo) have Reply here and React; Reply here opens the composer in the box, not on #30's own row, and Queue writes a reply to #30.
- The update-notice tests (U2, U4, U12–U15), HP2 in `tests/sim.js` and a sync test used fixed "newer" versions (9.9, 10.0) that stopped being newer once the page reached 9.9 (8 notices checks failed). They now work out the next version from the page's and helper's own (one-digit minors: 9.9 → 10.0), so no number there goes stale.

## [1.76.1] - 2026-11-30
**GIFs picked from Messenger's GIF search are stored** (B92 #172, from the owner's question about #18616). PATCH (a helper fix). Helper 5.1; page 9.8 (it carries the helper).

### Fixed
- **Seen on the owner's main chat (Nov 29-30):** #18616, #18777 and #18799 showed "GIF (not stored yet)" while other GIFs from the same runs were stored. Checked on the live Messenger page by running the helper's own `photoInfo` on each message: all six were recognized as GIFs, but the three that failed had no address. Their image (an animated WebP on `cdn.fbsbx.com`, like the others) carries the GIF's title as its alt text instead of "GIF Image", next to a 216×108 GIPHY image: GIFs picked from Messenger's GIF search. The helper read a GIF's address only from `img[alt="GIF Image"]`, so every such GIF failed as `gif: no-url` and was given up after 3 runs as "Messenger didn't give it". This has been the case since GIFs were first stored (F39, Nov 26) and isn't from the recent run changes (the GIF code is unchanged since v1.66.1).
- **Helper 5.1:** a GIF's address also comes from any `cdn.fbsbx.com` image in the message's media link, never from the GIPHY image beside it. GIFs already given up stay given up; #18616, #18777 and #18799 are still owed, so the next backfill fetches them.
- `references/photos.md` › the `no-url` reason names the old cause.
- Backlog: B90 (#169) gets run 744's evidence. After that import the photo records owed 3 slots (#18616, #18777, #18799), but `photosOwed` and `lastImport.owed` named only #18616, and #18777 and #18799 got no try counted. Filed B91 (#171, from run 744): `selfcheck` reports "Messenger changed" when every reply on screen is a reply to a photo or GIF.

### Tests
- Sim H10: a GIF picked from search (in a media link, its title as alt text, a 216×108 GIPHY image beside it, mock `gifsearch`) is stored in slot 0. It fails on helper 5.0 with `114:0:gif: no-url`, the owner's symptom.

## [1.76.0] - 2026-11-30
**A reaction Claude couldn't confirm settles by itself at the next refresh, and isn't left on the page's list** (B89 #168, the owner's report). MINOR (page change, SKILL.md step 8, what `scan-args` prints). Page 9.7; helper unchanged (5.0).

### Fixed
- **Seen on the owner's page (Nov 28-30):** two reactions sat under Summary › Your replies and reactions as "NOT CONFIRMED · Clicked, but Messenger didn't show it", with nothing ever settling them. One had most likely landed (the message showed 3 ❤️); the other hadn't (no reactions on the message). The owner: "tired of seeing this message".
- **The page settles them (the owner's pick: never list them):** at each import it reads the chat's `unconfirmed` reaction rows and what the capture's reactions recheck (`rx`) read on their messages. If yours with that emoji is there, the row becomes `sent`. If the message has no reactions, or who reacted was read without yours, it becomes `failed` ("it didn't go through"). A removal settles the other way round. Rows the recheck didn't read stay `unconfirmed`, and `meta/chat.rxWant` names their messages (at most 10). The import message ends "Your reactions Claude couldn't confirm: … went through (… on #n); … didn't (… on #n).", and `lastImport.reacts` lists them.
- **`catchup.py scan-args`** puts `meta/chat.rxWant` first in `rxIds`, so the helper finds those messages by id and reads who reacted.
- **The list** (Summary › Your replies and reactions) shows a reaction only while it's queued. A reaction that is sending, not confirmed or failed isn't listed. Step 8's report names a reaction that didn't go through (`references/outbox.md` › Reactions).
- `references/outbox.md`, `references/reactions.md` and `references/database.md` (`rxWant`, the settle) describe it; README and STATUS too.
- Filed B90 (#169) on the backlog: `photosOwed` written one import late, so a run skipped the backfill of the GIF on the owner's #18616.

### Tests
- Page: `unconfirmedReacts`. Before the import, the list shows a reply not confirmed and a queued reaction, but no unconfirmed reaction. The import settles a ❤️ that's there (with a text-style ❤), a 💯 on a message with no reactions, and a removal now gone. One not read, and one read without who reacted, stay and go in `rxWant`, newest first. The next read settles those too, someone else's 👍 doesn't count as yours, and `rxWant` clears.
- `test_catchup`: `rxWant` first in `rxIds`, once each, junk ignored, 20 at most; `scan-args` passes `meta/chat.rxWant` through.

## [1.75.1] - 2026-11-30
**Cheaper runs (F48, #160) finished, and #165 confirmed on the owner's page.** PATCH (backlog and docs only). Page and helper unchanged (9.6, 5.0).

### Done
- **F48 (#160), the owner's ask (Nov 29): fewer turns per run by moving mechanics from prose into code.** Shipped as: build checks that list every problem in one pass (v1.73.0), pastes with no chat picking or screenshots and fewer helper polls (#161, v1.73.0), a failed backfill falling back in the same run (`scan-args --no-backfill`, #162, v1.74.0), and no backfill when only given-up photos are owed (#165, v1.75.0). Measured on the owner's scheduled runs (5 chats and a group): run 729 took 184 turns in 34 minutes; on 1.74.0-1.75.0, run 733 took 153 turns in 16 minutes, run 734 13 minutes, run 736 131 turns in 14 minutes.
- **Dropped from F48's plan: a step-by-step driver (`catchup.py next`).** Run 736's log shows what is left: per chat, the helper polls around Messenger's reload (a JavaScript call can't outlive the reload), the paste, one turn of parallel reads, writing the summaries (judgment) and one batch of writes, and the run already makes the independent calls of each step together. A driver would print those same calls, so it would save reasoning but not turns. The run logs show turns and minutes, not tokens.
- **#165 confirmed live (run 736, Nov 30):** with page 9.6 and plugin 1.75.0, `scan-args` printed `no BACKFILL` for both chats that had only given-up photos owed, neither import recorded a skipped backfill, and both `photosOwed` are now empty. The L1 check is removed.

## [1.75.0] - 2026-11-29
**A backfill runs only for photos still owed, starting at the oldest one** (#165, filed by run 732 itself). MINOR (what `scan-args` prints, and a page change). Page 9.6; helper unchanged (5.0).

### Fixed
- **Seen on the owner's page (runs 731-732, Nov 29):** `meta/chat.photosOwed` still named photos the page had given up (the main chat's #18150, "Messenger didn't give it in 3 refreshes"; on the added chat, one more than 300 messages old and one it couldn't store), so `scan-args` started a backfill 170-300 messages back only to skip them. Each such scan cost 5-10 minutes a chat, and on the busy added chat it was the long scan that stalled. The page corrected `photosOwed` at the next import, one run late.
- **`catchup.py scan-args`** starts a backfill at the oldest slot the photo blocks still owe (`null`) at or after `max(fromI, lastI − 300, 3)`, read from the blocks it already loads for the skip list. With none owed there it prints the normal scan and `no BACKFILL: photosOwed says #a-#b, but the photo blocks owe nothing from #S on …`.
- **The page's skipped-backfill check (#153)** starts from the same slot, read from the blocks before the import, so a backfill that starts at the photo still owed isn't reported as skipped. A capture that starts after it still is.
- `references/photos.md` › Backfill and `references/database.md` (`backfillSkipped`) describe the new start.

### Tests
- `test_catchup` `TestScanArgs`: a given-up photo in `photosOwed` gives the normal scan and the `no BACKFILL` line; with one given up and one still owed, the backfill starts at the one still owed and skips nothing behind it. The test of the earliest start now has owed slots in its block.
- Page P17f: with a given-up photo still in `photosOwed`, a backfill from the photo still owed records no `backfillSkipped` and corrects `photosOwed`; a later capture that starts after it records one. It fails on page 9.5.

## [1.74.0] - 2026-11-29
**A backfill that fails falls back to a normal scan in the same run, so a busy chat isn't skipped** (#162, filed by run 730 itself). MINOR (SKILL.md step 3). Page and helper unchanged (9.5, 5.0).

### Fixed
- **Seen on the owner's added chat (run 730, Nov 29):** a photo backfill (`old` 301, for 2 photos Messenger keeps not giving) scanned fine, but its verify failed on both tries (`prefixSame:false`, `extra` 20 and 5): the chat is busy, and the scan, reload and slow verify over 300+ messages took 8-10 minutes while new messages arrived. Step 3 said to stop when verify fails twice, so the whole chat was left for the next run, which ran the same backfill again. `photos.md` said to fall back to a normal scan; step 3 didn't point there.
- **`catchup.py scan-args … --no-backfill`:** the normal scan's args even with photos owed, and a line saying the owed photos stay owed and the report says the backfill failed. Step 3 now says: a scan or verify that fails after a `BACKFILL` scans again with `--no-backfill` (`references/photos.md` › Backfill), else stop as before. `photos.md` names the command.

### Tests
- `test_catchup` `TestScanArgs`: with photos owed, `--no-backfill` gives the newest stops and `lastI` (no `old`, no `skip`), the reactions recheck unchanged, and the line about the owed photos; with nothing owed it's the usual scan.

## [1.73.0] - 2026-11-29
**A run pastes each capture without picking its chat or taking screenshots, and waits on the helper in fewer calls** (#161, the owner's ask, Nov 29). MINOR (a page change and SKILL.md's paste step). Page 9.5; helper unchanged (5.0).

### Changed
- **The page opens the chat a capture names:** a pasted capture (`cap.thread`, helper 2.3+) or group capture (`cap.group`) goes to that chat or group (active, paused or pending), opening it first if another chat is loaded; the import reads its documents fresh. Before, the run clicked the title, picked the chat and took a screenshot to check it, and the page refused a capture from another chat. A capture that names no chat, or one not on the page, imports as before.
- **SKILL.md step 4:** paste anywhere on the page, then `get` `refresh/lastImport` (an added chat's `-KEY`) for the outcome instead of a screenshot of the toast. `references/chats.md` and `references/troubleshooting.md` say the same.
- **`references/helper.md`:** each poll for a helper result is one `javascript_tool` call that waits up to 40 s.

### Measured (the probes behind it)
- A `javascript_tool` call is cut off at 45 s ("CDP sendCommand Runtime.evaluate timed out after 45000ms"); runs polled about 23 s per call.
- Copying without the COPY CAPTURE click doesn't work: `navigator.clipboard.writeText` from `javascript_tool` stays pending and `document.execCommand('copy')` returns false (no user gesture), though clipboard-write is granted. The click stays; it needs no screenshot.
- Run 729 (5 chats and a group): 184 turns and 34 minutes; each chat's paste took a scroll, 4 clicks and about 3 images. Now: 2 clicks and a paste, no images.

### Also (the first step of #160, fewer turns per run)
- **`catchup.py build` lists every text problem in a spec at once** (bullets over 15 words, without refs or with refs outside their conversation, outcomes over 12 words) as "N problems in the spec, all listed: …", instead of stopping at the first: run 729's added chat took two retries for two such problems. One problem reads as before. `references/writing-the-build.md` › A refused spec says so.

### Tests
- `test_catchup`: a spec with a long bullet, a bullet without refs and a long outcome is refused with all three in one message.
- Page `multiChat` HP3: a capture from Camera Club pasted in Book Club opens Camera Club and imports there, writing only its documents (it used to be refused). A paste on All chats of the first chat's capture still imports without leaving All chats. Page `groupsImport`: a group capture pasted on All chats opens that group.

## [1.72.1] - 2026-11-29
**A scan nudges Messenger when older messages hang with a spinner, so a backfill gets past it** (B86, #155). PATCH. Helper 5.0; page 9.4 (it carries the helper).

### Fixed
- **Seen on the owner's added chat (run 727, Nov 29; the run filed #155 itself):** a backfill scan stopped twice with `err:"stalled"` about 86 messages up, not at the top; a normal scan right after, in the same tab, got further. Normal and backfill scans collect the same way before their anchor, so the difference was Messenger's loading at that moment.
- **Helper 5.0:** within a screen of the top, before the anchor, when nothing new loads for the top-of-chat wait and it isn't the quiet top #148 handles (a loading spinner shows, or the list won't sit at the top), the scan nudges Messenger the same way (two screens down and back), up to 3 times, before the 30 s stall ends it. A stall now reports `stallAt` `{scrollTop, spinner}`, so the next one says which case it was. `references/helper.md` (Versions, Scan results) says so.

### Tests
- Sim: a new mock mode `mock_spinpause` (the third request for older messages hangs with a spinner until the list leaves the top and comes back) and the case "a backfill outlasts a request that hangs with a spinner until nudged": helper 4.9 failed it (`top-spinner`, 0 nudges); 5.0 finds its stops 100 back with 1 nudge. My first version also nudged during ordinary scrolling and at the quiet top, which broke the #148 cases' nudge counts; it now counts only time stuck within a screen of the top, and every E case passes.

## [1.72.0] - 2026-11-29
**Choose where each chat and group shows on All chats** (F47, #149; the owner's decision, Nov 29: option C, with a fourth switch for the summary across chats). MINOR (page settings, a refresh rule). Page 9.3; helper unchanged (4.9).

### Added
- **Settings › a chat's or group's screen › On All chats:** In the totals (its Needs you count in All's, and Mark all caught up includes it), In Ask (questions on All's Ask read it), In Stats and By day, In the summary across chats. Each writes one field in its `meta/chat.chats` entry (`rollup`, `inAsk`, `inStats`, `inSummary`), on unless `false`. Its card shows on All chats either way. A group's Show in All was its totals switch and stays so; Add a group calls it In All's totals.
- All chats follows them: the totals and Mark all caught up skip a chat out of the totals (its card says "(not counted in All)", now for chats too); Ask's prompt and its "not searched" note cover only chats in Ask; Stats and By day only chats in them (the page loads the chats either needs once); the summary block doesn't name a chat out of the summary as not refreshed.
- The row in Settings has a chip naming what it's out of ("not in All's totals, Stats, summary"; "not in All" for all four).
- **`catchup.py allchats`:** a chat or group with `inSummary: false` isn't in the summary's `chats`, can't be cited (it says which), and its new messages alone don't make a summary. `references/chats.md` says to leave it out of the draft; `references/database.md` and `references/groups.md` describe the fields.

### Tests
- Page `multiChatParts` (new): with one chat out of Stats, the summary and the totals and another out of Ask: every card shows, the totals chat says "(not counted in All)", Stats and By day leave it out (All row sums the rest), Ask's prompt leaves out the other, Mark all caught up skips the first; the chat's screen shows the four switches as stored, its chip names what it's out of, and each switch writes one field. Page `groupsAdd`: a group's screen lists the four switches instead of Show in All, and its chip reads "not in All's totals".
- `test_catchup` `TestAllChatsSummary`: a chat with `inSummary: false` is left out of `chats`, refused as a citation, and alone doesn't make a summary; other switches don't touch it.
- **On claude.ai** (my scratch bench, page 9.3): see the PR.

## [1.71.1] - 2026-11-29
**The skipped-backfill notice counts only photos still owed** (#156). PATCH. Page 9.2; helper unchanged (4.9).

### Fixed
- **Seen on the owner's added chat (page 9.1):** an import gave up the older of 2 owed photos, but `meta/chat.photosOwed` kept both, and the new notice said "2 owed photos … given up after about 0 more messages". The photo block was right. `writeOwed` swallows a failed write on purpose, and the notice then read the stale count.
- `storePhotos` now keeps what's owed, worked out from the photo blocks, and the skipped-backfill step reports that and writes `photosOwed` again alongside `backfillSkipped` when the stored one differs, so a failed write is repaired by the next. `references/database.md` says so.

### Tests
- Page `photos2`: P17c (one owed photo given up, one left: both records name the one left, `left` 180), P17d (the same with the new photo in another block), and P17e (the `photosOwed` write after the give-up fails: before the fix this reproduced the owner's "2 owed … after about 0 more messages"; now the record names the one left and `photosOwed` is repaired). The stand-in runtime's injected failures can now target a write that sets a given field (`has`).

## [1.71.0] - 2026-11-29
**The page warns when a refresh skipped a photo backfill that was due** (#153). MINOR (a page notice, a skill rule). Page 9.1; helper unchanged (4.9).

### Fixed
- **Seen on the owner's page (Nov 29):** scheduled runs 724 and 725 had helper 4.9, and `catchup.py scan-args` printed `BACKFILL from #…`, but the scan they sent the helper started at the newest stored messages. The hourly chain posts every run into one session, which had built its own scan scripts and kept a note that the backfill was blocked by #148 (fixed in v1.69.1). One owed photo aged past 300 messages and was given up. Correcting that session is the owner's step (a routine bound to their Mac can't be edited from here); this release makes a skip visible wherever it comes from.
- **The import records it:** when photos are owed and reachable (`max(fromI, lastI − 300, 3) ≤ toI`, where `scan-args` starts the backfill) and the capture starts after that point or holds no messages, the page writes `meta/chat.backfillSkipped` `{at, n, fromI, toI, left}` for the chat and adds "Backfill skipped: …" to the toast and `refresh/lastImport`. The next import that doesn't skip one clears it.
- **The page notice:** for each active or paused chat with `backfillSkipped`, a notice with the update notices (dismissable) names the chat, the owed photos, how many more messages until the oldest is given up, and what to do: ask Claude to refresh (a run you start follows the skill), or set the schedule up again if scheduled refreshes keep doing it.
- **`references/photos.md` › Backfill:** a due backfill is never left out because of a note or script from an earlier run or a known issue; with `backfillSkipped` set, the run backfills and reports what was stored or is still owed. `references/database.md` describes the field.

### Tests
- Page `photos2` P17b: a capture that starts after a due backfill records `backfillSkipped` (n, range, `left` 280), says so in the toast and shows the notice; the next import that does the backfill stores the photo and clears both.

## [1.70.0] - 2026-11-28
**A run reports an error it can't fix as a redacted GitHub issue** (F45, #140; the owner's decision, Nov 28: option A; file automatically, a 👍 on a repeat, other users asked first). MINOR (new reference and script, a SKILL.md pointer, a page setting). Page 9.0; helper unchanged (4.9).

### Added
- **`references/issues.md`** (refresh; copied to replies): when to file (an error the procedure doesn't cover or says to stop on, after its retries, that isn't the user's to fix) and when not; the draft (What happened / Expected / Workaround, versions, the step, the result with ids and text taken out); consent; duplicates; filing. `references/troubleshooting.md` and the replies skill point to it.
- **`scripts/issuecheck.py DRAFT.md META.json [PEOPLE.json …]`:** refuses a draft that holds any chat's or group's name, short name, tag, key, thread or group id, the owner's name or an alias, a person's name or shown name from `people/index`, a message id, a Facebook or Messenger address, or a long number (`ok:false` with `hits`). A clean draft gets its `title`, `body` and a prefilled "new issue" link cut to fit (6,000 characters; GitHub refuses longer ones with 414).
- **Duplicates:** a matching open issue gets a 👍 reaction (`gh api …/reactions -f content=+1`) and is named in the report; no comment, no second issue.
- **Consent, Settings › For all chats › Report errors Claude can't fix:** Ask me the first time (the default), File them automatically, Never (give me a link). It writes `meta/chat.issues` (`"auto"`, `"never"`, or null). Not asked yet: a run the user started asks once and saves the answer; a scheduled run gives the link and asks in its report.
- README, STATUS, DECISIONS and `references/database.md` describe it.
- **SKILL.md:** "An error the steps don't cover" now names `references/issues.md` for one that stays unresolved; two comments in the bridge snippet are shorter, to stay under the 20 KB cap.

### Tests
- `test_tools` `TestIssueCheck`: a clean draft passes with its title, body and link; names, keys, an alias, the owner's name, people's names, a message id, addresses and long numbers are refused, case-insensitively and by whole words (not "camera" for a key `cam`); a numeric thread id; a draft without a `#` title; a long body cut to fit the link while the body to file stays whole; the CLI; the references' wording. The shipped-file lists include the new files. My first run of these found that a draft without a `#` line had its first line taken as the title; it's refused now.
- Page `multiChat3`: the setting's options, label, hint and default; each choice writes `meta/chat.issues` and shows on reopening; a one-chat page has it too.
- **On claude.ai** (the scratch bench, page 9.0): For all chats shows Report errors Claude can't fix with its hint; picking File them automatically said Saved. and stored `issues: "auto"` (reset after).
- **On real data** (the owner's `meta/chat` and `people/index`, read-only, local copies deleted after): #148's original wording, which named two of the owner's chats and a key, was refused with 5 hits; its redacted text passed, with a 1,257-character link.

### Backlog
- F45 removed.

## [1.69.1] - 2026-11-28
**A scan no longer takes Messenger's pause for the top of the chat before reaching its stops** (B84, #148). PATCH. Helper 4.9, page 8.9 (it carries the helper).

### Fixed
- **A photo backfill in an added chat failed in 62 s** (#148, run 721): its stops were 256 messages back, and the scan said "None of the stored anchor messages was found while scrolling back (reached the top of the chat)" with `nudges:1`. The stops' ids are stored and well formed, and the chat's history goes back days further (checked read-only on the owner's page), so Messenger had stopped answering for older messages, and one nudge didn't make it ask again. The next run's backfill left the same 2 GIFs owed without a word in its report.
  - **Helper 4.9:** a scan with stops nudges up to 3 times per quiet pause at the top (a first scan still once): its stops are stored messages, so a top before them is almost always Messenger not answering. A scan that still fails says how far back it got: `loaded` (messages loaded) and `oldest` (the oldest one's time).
  - `references/troubleshooting.md`: "None of the stored anchor messages was found" compares `oldest` with the stops' time to tell a deleted message from a false top; a failed backfill scans the normal way and leaves the photos owed. `references/photos.md` › Backfill: the report names a failed backfill with its `err`, `loaded` and `oldest`. `references/helper.md` › Versions and Scan results say the same.

### Tests
- Sim: a later scan with stops 100 back, past a pause at the top that only the second nudge clears (new mock option `mock_topnudges`), finds its stops with `nudges:2` and reads the 102 messages after them. With one nudge (helper 4.8's behavior) it fails exactly as #148 did: `win:0`, `top:true`, `nudges:1`. "Anchors that are gone" now expects 3 nudges and `loaded:30`.
- `test_tools`: the Backfill, troubleshooting and helper wording.

### Backlog
- B84 removed.

## [1.69.0] - 2026-11-28
**A scheduled run's time limit is a setting** (F46, #136; the owner's decision, Nov 28: option A). MINOR (a page setting and a `run-plan` change). Page 8.8; helper unchanged (4.8).

### Added
- **Settings › For all chats › Stop a scheduled run after:** 15 minutes (the default), 30 or 45, shown with several chats. It writes `meta/chat.runMinutes`. A choice closer than 15 minutes to the next run (`meta/chat.schedule.every`) is offered but disabled ("too close to the next run"). For all chats' row says "runs stop after 30 min" when it isn't 15.
- **`catchup.py run-plan`** reads it (`run_minutes`): one of 15, 30 or 45, else 15; never more than the schedule's `every` less 15 minutes, never less than 15. It prints the limit as `limit`. A run the user asks for still has none. A refresh run had worked around the fixed 15 minutes with a patched copy of `catchup.py` (Nov 27); none needs to now.
- `references/chats.md` › A run over every chat and `references/database.md` (`meta/chat.runMinutes`, `refresh/skipped.why`) say so; README too.

### Tests
- Python `TestRunPlan`: 15 by default, 30 and 45 raising the limit, capped by `schedule.every` (45 with runs every 30 minutes is 15, 30 with every 40 is 25), and 20, `true` or `"45"` read as 15; a run the user asked for has no limit. The references test names the new wording.
- Page `multiChat3`: the choice's options, label, hint and default; 30 writes `runMinutes`, says Saved. and shows on For all chats' row; with runs every 30 minutes, 30 and 45 are disabled and the row doesn't claim 30; a one-chat page has no such choice.
- **On claude.ai** (the scratch bench, page 8.8): For all chats shows the choice; picking 30 minutes saved `runMinutes: 30`, said Saved. and the row said "runs stop after 30 min". With the bench's schedule set to every 30 minutes, 30 and 45 read "too close to the next run" and couldn't be picked, but the row still said 30 though a run would stop at 15. The row now shows the limit a run uses (`runLimit`, as `run_minutes`), checked there again. All chats' tabs and a chat's Settings screen unchanged.

### Backlog
- F46 removed. Filed F47 (#149): choose which chats and groups roll up into All chats. Filed B84 (#148): a backfill in an added chat stopped at a false "top of the chat".

## [1.68.0] - 2026-11-28
**A photo backfill's scan no longer runs for half an hour; it waits for helper 4.8** (#146). MINOR (SKILL.md step 3 changed). Helper 4.8, page 8.7 (it carries the helper).

### Fixed
- **The first backfill on v1.67.0 never finished** (#146): on the owner's main chat, `scan-args` started the scan 264 messages back. Helper 4.5's `full` ran for 28 minutes without a result, then 12 more on a retry. That window held 29 replies to photos, and the scan clicks each one for its parent with no limit; one that doesn't find it costs up to 46 s (20 of those 29 failed even in normal runs). The run fell back to a normal scan, so the owed photos kept aging.
  - **Helper 4.8:** the scan takes `old`, the number of stored messages a backfill's window starts with. It clicks no photo reply, reads no who reacted and warns about none of those messages, since the page's import only checks them. They also count toward `rxBack`, so the late-reactions reread is the same as in a normal scan. Photo-reply clicks stop at 20 clicks or 90 s (`repMax`, `repMs`; the scan's `clicks` says `{want, n, cap}`). The rest keep no parent, and the build links each to the replied-to person's latest photo (`rg`), as when a click finds nothing.
  - **`catchup.py scan-args WORK SCAN HELPER`:** it takes the helper's version (`data-mc-helper`, or `none` when injected) and adds `old` to a backfill. With a helper older than 4.8 it scans as usual and prints `BACKFILL waits for helper 4.8 …`. The photos stay owed, and the report asks for the helper update.
  - SKILL.md step 3, `references/photos.md` › Backfill, `references/helper.md` › Versions and Scan results, and `references/reactions.md` say the same.

## [1.67.0] - 2026-11-28
**Every refresh scans with the arguments `catchup.py scan-args` prints, so owed photos and GIFs are backfilled again** (#144). MINOR (SKILL.md step 3 changed). No page or helper change.

### Fixed
- **Scheduled refreshes skipped the photo backfill** (#144): with `meta/chat.photosOwed` set, a run should scan from the backfill's start with a skip list (`references/photos.md` › Backfill), a parenthetical in SKILL.md step 3 it worked out by hand. On the owner's page four hourly runs in a row scanned only the new messages: two GIFs that v1.66.1 (B78) left owed stayed at one try, and earlier owed photos aged past 300 messages and were given up (`gave-up`).
  - **`catchup.py scan-args WORK SCAN`** (replaces `recheck`): from `meta/chat` it prints, on one line, every argument `full` takes from the database: `stops` and `base` (the newest stored ids and `lastI`, or the backfill's: the ids of `#S−3..#S−1` from WORK and `S−1`, `S = max(fromI, lastI − 300, 3)`), `skip` (the slots the page holds from `S` on, read from the `photos/b<start>` blocks it names until they're in SCAN), and `rxBack`, `rxIds`, `rxSum` as `recheck` gave them. A second line says `BACKFILL from #S` or that the owed photos can't be reached.
  - **SKILL.md step 3** scans with those args, "never your own"; `references/photos.md` › Backfill and `references/reactions.md` › Late reactions say the same.

## [1.66.3] - 2026-11-28
**A group post opened by its address gets its author, so posts known only from their comments get filled** (B82, #142). PATCH. Helper 4.7, page 8.6.

### Fixed
- **Posts known only from their comments stayed unfilled** (#142): v1.65.2's `groupPost` read (B77) never found an author on the owner's group. The owner's group still had 4 such posts after runs with helpers 4.3–4.5, and the group's imports said 0 posts. Read on a live post page (nothing clicked):
  - a post opened by its address puts the **group's** name and link in `profile_name`;
  - the author's `/groups/<g>/user/<uid>/` link sits outside it;
  - the dialog's title reads "<name>'s **Post**", which the fallback's lowercase match missed.
  - **Helper 4.7:** with no author in `profile_name`, `groupPost` takes the first named `/user/` link outside the comments and outside the post's text (a person tagged there is never the author), and matches the title whatever its case. **Page 8.6** carries the new helper.
  - **Refresh:** `references/groups.md` and `references/helper.md` note it. The live check is the next group refresh with helper 4.7 filling the 4 posts (L1).
- **Backlog:** B81 (#137) is the owner's call. Claude in Chrome says never to pick a browser yourself, so an unattended run can't choose between two Chromes. Options are on the board.

### Tests
- sim (B82): the mock's group post page (`mock_g_dlg_group`) puts the group in `profile_name`, the author's link beside it, a tagged person in the text, and "'s Post" in the title. `groupPost` reads the author and uid; with the author's link gone (`mock_g_dlg_nouser`), it reads the author from the title, not the tagged person. Both fail with helper 4.6.

## [1.66.2] - 2026-11-28
**A reaction from the emoji picker lands, or fails cleanly; who reacted no longer lists "More"** (B79 #138, B80 #139). PATCH. Helper 4.6, page 8.5.

### Fixed
- **A reaction picked from "Show more emojis" never landed** (B79, #138): the owner's quick reactions are 💙 😂 😢 😲 🤬 👍, so ❤️ comes from the picker, and both ❤️ sent so far came back "not confirmed"; Messenger's who-reacted list showed neither. Every reaction from the quick menu landed.
  - **Helper 4.6:** an emoji in the picker gets the pointer and mouse events a real click sends, at its middle (the picker ignores a bare `.click()`; the quick menu doesn't, and keeps it).
  - When the message's count doesn't show the new reaction within 6 s, `react` opens its who-reacted list: your row ("Click to remove") with that emoji is `done`; a list holding every reaction with no such row of yours, or a message left with no reactions, is the new `err:"not-added"` (nothing was added); a list that can't be read stays `unconfirmed`.
  - **Refresh and replies:** `references/outbox.md` › Reactions settles `not-added` as `failed` with its detail; `references/helper.md` notes what older helpers can't do. The live check is the owner's next reaction outside the quick menu (L1).
- **Who reacted listed "More" as a person** (B80, #139): a stored message with one 👍 carried `xw` `[["More","👍"], [<name>,"👍"]]`. A copy of the who-reacted dialog's tab row sat outside its tablist. **Helper 4.6:** a row's name is never a tab label (`More`, `All N`). The reactions recheck replaces a stored bad `xw` when it reads that message again.
- **Page 8.5** brings the new helper's embedded copy.

### Tests
- sim (F37): with `mock_pickptr` (picker emoji ignore a bare `.click()`) a ❤️ found by search lands; with `mock_picknone` (a click does nothing) `react` returns `not-added` from the who-reacted list, and from a message with no reactions; with the list not opening as well, it stays `unconfirmed`. Against v1.66.1's helper the first three fail as on the owner's page.
- sim (B67): the mock's who-reacted dialog (`mock_rxmore`) has a tab-row copy with "More" outside the tablist; the capture's `xw` stays exact (v1.66.1's helper lists "More" there).

## [1.66.1] - 2026-11-27
**A GIF that doesn't download is owed and retried, with its reason, instead of dropped silently** (#134). PATCH. Helper 4.5, page 8.4.

### Fixed
- **A GIF the helper didn't store left no trace:** a download that failed, a wrong type, a file over 3 MB, no `https:` address read for its image, or an injected helper (no Tampermonkey download) all left the message in `gifs` with no slot, shown as "GIF (open in Messenger)" and never retried. On the owner's page, three of four GIFs in one refresh.
  - **Helper 4.5:** each GIF slot it doesn't store goes in the capture's `phfail` (`{i, k, e}`, as photos), with `e` `"gif: <why>"`: `no-url` (slot 0), `no-download`, `too-large <n> MB`, `type <type>`, `HTTP <status>`, `error` or `timeout`. A slot in the skip list is neither fetched nor listed. The capture summary lists them after `gifs`: `FAILED #812 (gif: too-large 4.2 MB)`. `GIF_MAX` stays 3 MB (the base64 goes through a paste).
  - **The page** already owes a `phfail` slot (`null`), counts a try per refresh run and gives it up after 3 (`no-fetch`), so a failed GIF now takes that path. **Page 8.4** shows such a GIF as "🎞 GIF (not stored yet)" while it's owed and "🎞 GIF (couldn't be downloaded: open in Messenger)" once given up; a GIF with no slot (an older helper's) keeps "🎞 GIF (open in Messenger)". It also brings the new helper's embedded copy.
  - **Refresh:** `references/photos.md` says how to read and report a failed GIF's reason; `references/database.md` and `references/helper.md` note the change. The live check is the owner's next refresh that meets one (L1).

### Tests
- sim (H10): without Tampermonkey's download every GIF is `no-download` (one with no image address `no-url`); with it, one GIF is stored and the others are listed with `HTTP 404`, `error`, `type text/html`, `too-large 4.2 MB` and `no-url`, in `phfail` and the summary; GIF slots in the skip list are neither fetched nor listed. The mock's `mock_lazy` now also leaves a GIF's image without its address.
- page (gifs): a GIF in `phfail` gets an owed slot and one try and shows "not stored yet"; the second run counts a second try; the third gives it up (`no-fetch`, in `gaveUp`, `photosOwed` cleared) and it shows "couldn't be downloaded: open in Messenger"; a stored GIF shows no note.

## [1.66.0] - 2026-11-27
**Comment on a group's post, or reply to a comment, from the page** (F25 G3a, #131). MINOR. Helper 4.4, page 8.3.

### Added
- **Page 8.3:** a group's Posts has "Comment here" on each post and "Reply here" on each comment. They open the chat's inline reply box (the same composer, drafts kept through redraws), text only. Queuing writes a `kind:"comment"` row to the group's `KEY_outbox`: `pid` and `n` for the post, and for a reply `c`, `cid`, `rid` and `to`. The post or comment then shows "comment queued" or "reply queued".
  - The group's Summary lists them under "Your comments", with Cancel, and Dismiss for a failed or unconfirmed one, as a chat's replies.
  - A group's Settings screen has "Queued comments" (its own `auto`), with a chip on its row when it differs from the page default. All chats' card names a group's waiting comment as `#pN` or `#pN/cM`.
- **Helper 4.4:** `groupComment{group, pid, cid, rid, to, text, me, helperPost:true}` posts one approved comment, only with helper posting on.
  - Before typing, the tab must be on that group and post (else `wrong-group` or `wrong-post`).
  - A reply: it finds the comment by its ids (sorted Newest, scrolling, opening "View N replies"), clicks its Reply, and checks the reply box names `to`. A comment on the post: the post's own "Write a comment…" box, which must be empty.
  - It types as `post` does (Lexical: a moment after focus, `insertText`, shift+Enter between lines), presses Enter, and confirms the new comment by its `comment_id` and author. Any step it can't find ends with a reason and nothing typed or sent.
  - `press`, `key` and `clear` moved out of `post` to be shared; `groupPost`'s dialog, ids, sort and scroller helpers too (no change in what it reads).
- **Refresh and replies:** `references/outbox.md` › Group comments (approval by the group's `auto`, else `outboxAuto`; post only by `groupComment`; settling a `sending` row from the group's next read: a comment `byYou`, stored after `queuedAt`, with the same text, or that text after the person's name). `references/groups.md` posts them first in a group's refresh, opens the posts of `sending` rows and settles them after the import. "Send replies" and reply checks cover groups. `catchup.py chats` gives a group's `postUrl`.
- Not posted on Facebook yet: the first real comment is live check L-06, with the owner (L1).

### Tests
- page (G3-01): Comment here and Reply here queue the right rows (pid, n, c, cid, rid, to), a draft survives a redraw, the chips, Summary's "Your comments" with Cancel, and the group's own auto.
- sim (G3-02, G3-05): on the mock group page, a comment on the post, a reply to a comment (the box names the person), and a reply to a reply behind "View 2 replies" with a line break; the next `groupPost` reads them as the user's.
- sim (G3-03): another post or group, no opt-in, no `to`, a missing comment, the user's draft in the box and a reply box naming someone else are all refused with nothing typed or posted.
- sim (S): a reply check reads an active group's `KEY_outbox` and hands its queued comment over.
- Python: `catchup.py chats` for a group (its outbox, its `auto` or the default, `postUrl`); outbox.md says what to do with every `groupComment` result, and the group and post are checked before anything is typed.
- The mock group page has Lexical comment boxes: a post's "Write a comment…", and a reply box per comment holding the person's name.
- **Fixed a test that depended on the time of day:** `page.test.js` computed "today" in the runner's zone (UTC on CI), while the page runs in America/Los_Angeles. From 4 PM Pacific on, today's test messages were the page's tomorrow, and G2b's "All chats' Stats without groups" counted none. It failed this PR's first CI run at 03:18 UTC and fails the same way locally with `TZ=UTC`. The test process now runs in the page's zone (`PAGE_TZ`). Every page test passes under `TZ=UTC` as well.

## [1.65.2] - 2026-11-27
**Opening a group post reads the post too, so a post read only through its comments gets filled** (B77, #128). PATCH. Helper 4.3, page 8.2.

### Fixed
- **A post known only from its comments or a notification stayed "a post not read yet"** until a feed pass happened to reach its card. `groupPost` read only the comments of the post it opened.
  - **Helper 4.3:** `groupPost` also reads the open post's own author, text, time, photos and comment count, the way a feed card is read (the same markers, shared as `postFields`). It reads only the post itself, not its comments. No click: a pointer over its time link fills in the time, as on the feed. When the dialog has no author marker, its title ("<name>'s post") gives the author. Nothing is kept unless an author is found.
  - With a run, the post goes into the run's buffer, unless this run's feed pass already read its card. The answer says `body: true` or `false`. The capture then fills the stored post, keeping its number.
  - **Refresh (`references/groups.md`):** step 1 also reads each stored post's `who`. Step 5 also opens posts stored without one, after the changed and notification posts, within the 50 per run.
  - **Page 8.2:** the note on such a post in Posts says its author and text come when a refresh opens it or reads it in the feed. It also brings the new helper's embedded copy.
- Untried on a real post page: the live check is the owner's next refresh with helper 4.3 (L1).

### Tests
- sim (G1 groupPost): the open post's author, uid, text, time (from a pointer over a bare time link), photos (not a comment's) and count; the poll untouched.
- sim (B77): with a run, a post the feed didn't read reaches the capture with its author (from the dialog's title), text, time, 2 photos and count, beside its comments; a card the feed read keeps the feed's read.
- The mock group page's post dialog now shows the post as its feed card does, and a comment there holds a photo.

## [1.65.1] - 2026-11-27
**Probably links need a posting word before the group's name, and a post read only through its comments says so** (B75, #126; B76, #127). PATCH. Page 8.1.

### Fixed
- **B75 (#126): "Probably:" links fired on everyday talk.** The check accepted "in" or "on" before the group's name or tag. A chat that uses the tag for its whole community ("glad to have him in Gear") got a weak Probably link.
  - The name or tag now counts only after a posting word: "up in/on Gear", "posted (it) in/on/to Gear Swap", "listed (it) in/on …", "put (it) (up) in/on …". It also counts right before "group" ("the Gear group").
  - "in/on/to/into the group" (also "our", "this", "that", "fb" or "facebook"), and "check the group", work as before.
  - A bare "in Gear" or "on Gear Swap" no longer counts.
- **B76 (#127): a group post known only from its comments showed "?" as its author.** Comments or a notification can bring a post whose card the feed pass didn't read. The page stores such a post with a number but no author or text.
  - Posts, a post opened from Needs you, Chat to group, the line under a chat message, Ask's lines for Claude, citation cards and By day now say "a post not read yet". Posts adds that its author and text come once a refresh reads it in the group's feed.
  - The import already fills such a post, keeping its number, when a later capture brings its card. A test now covers it.
  - Opening the post by its link doesn't fill it: `groupPost` reads only comments. Filed as B77 (#128): the helper should read the open post's author and text too, which needs a live check.

### Tests
- page (G2c): the trigger's cases, now with "Glad to have him in Gear" (no), "Tent is up in Gear", "posted it in Gear Swap", "listed on gear swap", "put it up on Gear", "the Gear group" (yes), and "it's on Gear Swap now" (now no). Under messages: "Tent is up in Gear" gets its Probably link, and "Glad to have him in Gear" gets none (same sender, near the post, a shared word).
- page (G2c): a post with no author or text, linked from a message, reads "a post not read yet" under the message, in Chat to group, in its Ask line, its citation card, Posts and By day, never "?".
- page (G1): comments on an unread post store it with a number and no author or text; a later capture with its card fills it with the same number, author, text and time.

## [1.65.0] - 2026-11-27
**The Import capture box stays hidden unless a paste fails** (F44, #124; the owner's pick, B). MINOR. Page 8.0.

### Changed
- Refreshes import by pasting on an empty spot of the page; no refresh uses the Import capture box. The page used to open the box after every paste and write the result into it.
  - Now the box is hidden. A successful paste shows only the toast.
  - A refused or failed paste shows the box, open, with the message and the box for a manual retry.
  - Nothing else stays on screen after the toast: the owner's answer was that nobody would look. The result is still stored in `refresh/lastImport` for Claude.
- Chat and group pages share the box, so both get this.

### Tests
- page (importer): hidden on load; still hidden after a successful paste; shown and open, with the message, after a refused paste.

## [1.64.0] - 2026-11-27
**Settings that are easy to use: a list, then a screen per chat or group** (F43, #109). MINOR. Page 7.9.

### Changed
- **Settings ⚙ is a list, then a screen per row** (the owner's pick, option C). The heading and Close stay at the top while the sheet scrolls.
  - The list: For all chats (the replies default and the scheduled refresh default), then a row per chat and group in refresh order, then Change the order, Add a chat and Add a group.
  - Each row says how it stands ("First chat · refreshed …", "Group · with Book Club", "waiting for its first refresh") and has a chip for each setting that differs from the defaults: "replies: automatic", "every 4 hours", "no photos", "only mine", "not in All", and "paused", "hidden" or "skipped in the last run".
  - A row opens its own screen with short labels: Tag; Queued replies (a chat); Goes with a chat and Read (a group); Scheduled refresh (not the first chat); Store its photos (an added chat) or Show in All (a group). Then Pause, Resume or Bring back, and Remove… with the same confirm. What each one does is said once.
  - On a wide window the sheet widens to about 1000 px and shows the list (250 px) beside the open screen; on a phone the screen replaces the list, with ‹ Settings to go back.
  - One screen at a time. Focus moves to the new screen's heading, and back on the list to the row it came from. Escape goes back first, then closes. No `#hash` or history entries: screens switch in code.
  - The screen open lives in state, so a store snapshot redraws the sheet without leaving it; if its chat is deleted, Settings goes back to the list.
  - While a field has focus the sheet isn't redrawn, but the rows (added, removed, reordered), their chips and the screen's tag still update.
- **A tag saves on Enter or when you leave the field**, with the same checks. The Save tag button is gone.
- **Change the order** has its own screen: Move up and Move down per chat (Enter and Space act on key-down, as in B70), a drag handle on desktop, and the first chat fixed at the top. "Order saved." shows there.
- **Add a chat and Add a group** each have their own screen. The title's "Add a chat or group" opens Add a chat, which has an "Add a group instead" button.

### Added
- **Settings that were set only when adding can now be changed:** a chat's Store its photos, and a group's Read and Show in All (and Goes with a chat, as before). Each change writes that one field.

### Docs
- README.md, docs/STATUS.md and docs/ARCHITECTURE.md describe the new Settings; docs/DECISIONS.md records the owner's pick. The refresh skill's `references/chats.md`, `references/database.md` (synced to setup and replies) and `references/groups.md` name its screens. BACKLOG.md: F43 removed; its live check is under L1.

### Fixed
- **Escape after a click on blank space** (#123, found on the claude.ai bench): the handler listened on the sheet, and a click on a non-focusable spot leaves focus on the page body, so Escape did nothing. It now listens on the document while Settings is open; a handler that already took Escape (a suggestion box, a confirm) still wins.

### Tests
- Page, a new section `settingsF43`: the list's rows and chips; two panes at 1000 px and the sheet's width; a phone at 390 px (list, then the screen with ‹ Settings, Back returning focus to the row, no sideways scroll); Escape back then closed; a screen surviving a store snapshot; chips updating while a field has focus; a deleted entry falling back to the list; Store its photos as a one-field write; the picker's add item and "Add a group instead"; no history entry or `#hash`; Close staying at the top while the sheet scrolls.
- The existing Settings tests (multiChat, multiChat2, multiChat3, groupsAdd) now go to each screen through its row (`mcSet`) and check the same things there, plus: tags refused and saved on Enter and on blur with no Save button; the group's labels, Read and Show in All as one-field writes; the order screen by mouse, keyboard and drag, the list following it; every field on every screen labelled; each screen fitting at 390 and 360 px.
- `mcSettings` waits for the sheet instead of a fixed 150 ms, and a few fixed waits after a click became waits for the result.

## [1.63.0] - 2026-11-27
**A chat and its Facebook group, linked: "With …" in both Stats tabs, and "Probably:" links under chat messages** (F25 stage G2c, #119). MINOR. Page 7.8. This finishes stage G2.

### Added
- **"With <the other>" in a linked chat's and group's Stats.** A group linked to a chat (its "Goes with a chat", in Add a group or its Settings card) adds a section to the end of both Stats tabs, over the Stats timeframe. It has the design's seven views:
  - **One timeline:** the chat's messages and the group's posts and comments per day (or hour, week, month), stacked, with a table.
  - **People in both,** matched by full name: each person's messages, posts and comments, marked "both", "<chat> only" or "<group> only". Each row opens their newest message and post or comment. Below: the share of the group's comments written by the chat's members.
  - **Chat to group:** the group posts named in the chat, certain and probably counted apart, and the typical gap from the post to the message (from posts known to the hour). Each post lists the messages naming it and how many replies they drew in the chat.
  - **Deals,** per seller: the chat summary's deals (posted, sold in the chat, posted to sold), the person's posts in the group and those marked sold (the post or the author's comment starts "Sold", says "is sold", or has SOLD in capitals), and their chat deals linked to a group post (certain and probably apart). Asked and agreed prices aren't stored, so they aren't shown.
  - **When each is busy:** G2b's weekday-by-hour map for each place.
  - **You:** your messages, posts and comments; what was asked of you in each place and whether you answered; your median reply time where it can be worked out. What's still unanswered opens from the list.
  - **Shared topics:** words in at least two messages and two posts or comments, with each side's count. On the chat, a word opens its Word trends.
  - Show has a switch for the section. Unlinked groups and pages of chats only look as before.
- **"Probably:" under a chat message.** When a message says something is up in the group without a link ("tent's up in the group", "posted it in the group", "on <the group's name>"), Messages shows "Probably: Gear #p12 · Ana Alvarez's post “…”", which opens the post. The match needs all three: the sender's full name is the post's author's; the post's estimated time is from 6 hours before the message to 1 hour after (a day later for a post Facebook dates only by the day); and the post shares a word with the message or the message it replies to, leaving out common and selling words. The most shared words wins, then the nearest in time. Nothing shows when nothing matches. A message that carries the post's address shows "In the group:" instead, and counts as certain.
- The page works all of this out from what's stored, with no Claude call. The other side is read when needed and again after a minute.

### Tests
- page (groupsLinked, new): Camera Club linked to Gear Swap over a fixed range. Covers the certain and Probably lines under messages, with near misses: another person, and a post days earlier. Opening the post. What counts as saying it's in the group, a post's address (wrapped by Messenger too), "sold" (not a rule like "mark sold items"), and the words matched. All seven views on the chat's Stats, then the same figures on the group's Stats. The Show switch. A shared word opening Word trends. The section fits at 1000 and 390 px. Unlinking in Settings removes it all. A page of chats only is unchanged.

## [1.62.1] - 2026-11-27
**The summary across chats takes groups** (#117, filed by a scheduled run on the owner's page). PATCH. No page or helper change.

### Fixed
- `run-plan` orders and refreshes a Facebook group with the chats, so a run's `--done` carries the group's key, but `catchup.py allchats` refused it ("no chat 'pa' on this page"). The run left the group out, and the summary couldn't say whether the group was refreshed.
  - `allchats` now takes group keys in `--done`/`--new`/`--failed`/`--later`, records each group's state, and accepts a group's citations `[key#pN]` and `[key#pN/cM]`. The page's summary already renders those (G2a).
  - It refuses a chat cited as a post, or a group cited as a message.
- `references/chats.md` says so.

### Tests
- Python (TestAllChatsSummary): a group in the run gets its state and can be cited; mismatched citations are refused. A group not reached is now "skipped", where before it was left out.

## [1.62.0] - 2026-11-27
**Stats and By day for a Facebook group, and groups in All chats' Stats and By day** (F25 stage G2b, #116). MINOR. Page 7.7.

### Added
- **A group's Stats tab** (G2-03). It uses the same timeframes and chart style as a chat's Stats:
  - Numbers: posts, comments, people posting, photos, the busiest day and hour, your posts and your comments.
  - Posts and comments per day (or hour, week or month), stacked, with a table.
  - Most active: posts and comments together, each person's split under the name.
  - Day and hour: a weekday-by-hour heatmap.
  - Facebook gives anything a day old or more only by the day ("2d"), so the busiest hour and the heatmap count only posts and comments whose time is known to the hour. The note says how many that is.
  - Only the Numbers, Volume, Top 10 and Day and hour switches show for a group.
- **A group's By day tab:** a card per day, newest first, with that day's posts and comments placed by their estimated time (`at`, else the age from when it was first read). It has a block per post: the post if it came that day, else a line naming it, then that day's comments on it. Each entry cites `#pN` or `#pN/cM` and opens Posts at that comment. Groups have no day summaries yet, so nothing is summarized.
- **All chats' Stats and By day include groups.** In Stats, a group's row counts its posts and comments beside the chats' messages, with its tag, its people, photos and most active person. In By day, a group's section on a day lists that day's posts and comments with tagged citations ("Gear #p2/c1"), which open the group's Posts. With groups on the page, both tabs have All chats' Show (All, Chats, Groups). It's the same choice as on the cards, and the button you pressed keeps the focus. A page with only chats looks as before.

### Not yet
- Linked stats for a chat and its group, and loose links, are G2c.

### Tests
- page (groupsStats, new): a group's Stats over a fixed range (span line, tiles, stacked bars and table, most active with ties, the heatmap from posts and comments known to the hour, the four switches, Today), its By day (days, blocks per post, an older post named, replies, citations opening Posts), both at 390 px. All chats with a group: Stats rows and the All sum, Show on Stats, By day and the cards, By day's group sections and a citation opening the group. A page without groups is unchanged.
- page (groupsImport, groupsAsk): a group's tabs now include By day and Stats.

## [1.61.1] - 2026-11-27
**A group's Refreshing help is about the group** (#114). PATCH. Page 7.6.

### Fixed
- A group's page ended with the chat's Refreshing help: Claude "reads your open Messenger tab", Chrome needs "the Messenger tab open", plus Mark caught up and Reply in Messenger. A group now shows its own: Claude opens the group on facebook.com, reads new posts and comments and your notifications from it (clearing the red badge), and the same online conditions apply. The chat help and the Jump-to-a-message setup are hidden there (`body.groupview`).

### Docs
- BACKLOG: F43 (#109), Settings that are easy to use, with the owner's options.

### Tests
- page (groupsAsk): a group's help has no Messenger wording and names its own phrase; a chat's is unchanged.

## [1.61.0] - 2026-11-27
**Ask and search over a Facebook group's posts and comments** (F25 stage G2a). MINOR. Page 7.5.

### Added
- **A group's own Ask tab** (a group now has Summary, Posts and Ask). Claude reads the group's posts with the newest activity, each with its comments, word for word. It searches the rest with two tools:
  - `search_posts`: words, author and dates, over post and comment text and authors' names.
  - `read_posts`: a post with every comment on it, a run of posts, or a day's posts.
  - It cites a post as `#p12` and a comment as `#p12/c3`. Each citation shows the hover card (F41) and opens the post in Posts, its earlier comments unfolded and the comment marked.
  - The tools rules are Ask's own, said of posts and comments, including "never offer to dig deeper" (v1.60.3).
  - The answer is saved in `qa` (`scope:"group"`, `chat: KEY`) and listed under Earlier questions. Under it, the page lists every match, with Photos only.
- **All chats' Ask includes groups** (G2-01). Active and paused groups are read with the chats: each group's most active posts word for word, `search_messages` over their posts and comments too, and `read_posts` for one group. Group citations read `[gear#p12/c3]` and show as "Gear #p12/c3". They open the group's Posts at that post. The match list has a chip per group, and By chat lists a group's matches under it. Saved questions say "across 3 chats and 1 group".
- Ask reads a group only through its own `KEY_posts` and `KEY_comments` (G2-04).
- Each new post and comment a group import stores gets `at`: the time its Facebook age ("3h", "2 days ago") puts it, read at the import. Search uses it for dates. Posts stored before page 7.5 get an estimate from `firstSeen` and the age.

### Not yet
- Group photos have no captions yet (G1 stores only their ids), so a group search covers text and authors. Stats, By day, linked stats and loose links for groups are G2b and G2c.

### Tests
- page (groupsAsk, new): the group's tabs and tools; the prompt (span, posts by activity with their comments, estimated times, "You", the rules); `search_posts` by words, author and date; `read_posts` by post, day and a missing post; citations, their card and opening Posts at the comment; the match list and Photos only; the saved row. Across chats: the group in the prompt, the tools (and their refusals between chats and groups), tagged citations, chips and By chat, the saved row, a citation switching to the group. Also G2-04 (only `gear_posts` and `gear_comments` read) and the prompts without tools.
- page (groupsImport): a new post and comment get `at`; G1-18 expects the Ask tab.

## [1.60.5] - 2026-11-27
**A group's Settings card can change its linked chat** (#110; the owner, Nov 27). PATCH. Page 7.4.

### Fixed
- "Goes with a chat" was only on the Add a group form: after adding, the page didn't show which chat a group goes with and couldn't change it. A group's card in Settings now has it (the shown chats, or None), and a change writes only that field.
- A group's card was worded as a chat ("this chat's messages", "Pause this chat"), and offered Queued replies, which groups don't have until F25 G3. It now says group and posts, with no replies select.

### Tests
- page (groupsAdd): the group card's wording, its Goes with a chat select showing the link set when adding, and a change writing one field.

## [1.60.4] - 2026-11-27
**A group's first read clears its old error note** (seen on the owner's page Nov 27). PATCH. No page or helper change.

### Fixed
- After the owner's group finally read (61 posts, 396 comments), its `meta/chat.chats` entry still carried the failed reads' note ("First read keeps losing its posts…"). The page shows that note only while nothing is stored, so nobody saw it, but it was wrong. `references/groups.md` now sets `reason:null` with `state:"active"`, as a chat's first refresh already does.

### Docs
- BACKLOG L1: what was seen on the owner's page on Nov 27 (the group's first read, B69's reaction recheck, B67's who-reacted read, F41's hover card) and what's still to see.

## [1.60.3] - 2026-11-27
**Ask doesn't offer to "dig deeper"** (B74, #106; the owner, Nov 27). PATCH. Page 7.3.

### Fixed
- An Ask answer offered to "dig deeper into … history I only have as summaries", and its note said "Older than #N: summaries only". In the same answer, its tools had read older ranges word for word.
  - Since F32, Ask's tools read any stored message, so there's no later deeper look to offer.
  - The tools rules now say: never offer to dig deeper, look later or read more in a follow-up; read what the answer needs now; if stopping short, say what wasn't read and suggest a narrower question.
  - With tools, the note says "Older than #N: summaries, plus what the tools read (below)". Without tools (where Look deeper still exists), it's unchanged.

### Tests
- page (askSearch): the tools prompt carries the new rule (AS2); the note with tools never says "summaries only" (B74).

## [1.60.2] - 2026-11-27
**A refresh never overwrites the page's refresh phrase** (B73, seen on the owner's page Nov 27). PATCH. No page or helper change.

### Fixed
- The owner's page-wide `refreshPhrase` had become "refresh pa", their new group's phrase. Nothing on the page writes that field, so a run wrote it, most likely the one that first read the group. That's why All chats kept saying "refresh pa" after B71's page fix. `references/chats.md` now says a refresh, or adding a chat or group, never writes a page-wide field: only setup sets `refreshPhrase`, and an added chat's "refresh <name>" is never stored. The owner's page was set back to their phrase ("refresh") with their OK.

### Tests
- Python (TestRefreshPhraseGuard): chats.md carries the rule.

## [1.60.1] - 2026-11-27
**A group's first read keeps what it read** (B72, #103). PATCH. Helper 4.2; page 7.2 (only its embedded copy of the helper changes).

### Fixed
- A group read's run buffer (`mc_g_<run>`) lived in facebook.com's localStorage, and something on Facebook wiped it between commands. The owner's first read of their group lost 61 posts after one `groupPost` (#103), and the cause is still unknown.
- The installed helper (4.2) now keeps the buffer in Tampermonkey's own storage (`@grant GM_getValue`, `GM_setValue`, `GM_deleteValue`), which a page's scripts can't touch. An injected copy keeps using localStorage.
- `groupFeed`, `groupPost` and `notifs` each answer with `buf`, the buffer's counts, so a loss shows at once. `references/groups.md` says to stop and report a drop rather than capture. Tampermonkey may ask once to approve the new storage permissions when the helper updates.

### Tests
- sim (B72): with Tampermonkey storage, the buffer keeps all 8 posts after localStorage is cleared between `groupFeed` and `groupPost`, the answers carry the counts, and `groupCapture` empties it.

## [1.60.0] - 2026-11-26
**Reactions added after a message was stored are read** (B69). MINOR: the refresh procedure and the page's import change. Page 7.1, helper 4.1.

### Added
- Each refresh reads reactions again on stored messages back to the chat's catch-up marker (the last Mark caught up; with none, back to where the last refresh's messages start), newest first, at most 400 messages and 60 s (`rxBack`, `rxMax`, `rxMs`). A first try that scrolled as the scan does took 68 s for 400 on the mock; going straight to the top of what has loaded and waiting only for the next batch takes 13 s (EXPERIMENTS §17).
- It also finds the open questions and Needs you messages of the last 3 days by id, as `jump` does but read-only, and reads who reacted (`xw`) from the "Message reactions" list, closed with Escape, never clicked inside (`rxIds`, at most 20 and 45 s).
- The capture carries them by Messenger id (`rx: [{m, x?, xw?}]`, with the digest `rxsum`); the scan result's `rx` says how far it got and why it stopped (`cap`: `max`, `time`, `stalled`, `top`).
- The page updates those stored messages' `x` and `xw` in place in their chunks and nothing else (an `x` that changed with no `xw` drops the old `xw`), ignores malformed entries and ones that name no stored message, names the changed messages and their chunks in the toast, and keeps `meta/chat.rxSum` and `lastFromI`.
- A run with nothing new captures only when the reactions differ from the last stored ones (`rxSum`): `full` then captures `rx` alone, with no reload or verify (`rxOnly`). The digest is "N:hex" over the newest N stored messages read and the ones read by id, and a later run that reads at least N compares those, so a recheck cut short by time doesn't paste on every quiet run.
- A mention the owner answers with their own yes or no reaction (the reported case) leaves Needs you, the strip's counts, the picker's and All chats' "need you" counts at once: `needsIn`, still the one place that decides, leaves out a mention whose message has a "You" row with an answering emoji in `xw` (by `references/reactions.md` and the owner's corrections), or whose newest reaction sent from the page answers, or that the build marked `answered`. A laugh, someone else's 👍 or a count alone don't. An open question to the owner answered the same way leaves the open count. The build marks such a mention `answered` with the new spec key `settle` (in `build`, or `relink` when nothing is new), never removing it, and the summary across chats leaves settled mentions out.
- `catchup.py recheck` prints the helper's args from WORK and `meta/chat`; `build` takes reactions the page updated on stored messages (anything else changed is still refused) and prints `RX` for one on a question still open; `relink` takes `closeOpen` with its `answered`, and `settle`, for a question or mention a reaction answered when there's nothing new to build; `RX` also flags an unsettled mention; `recheck` skips settled mentions.
- `references/reactions.md` › Late reactions has the procedure; SKILL.md step 3 points to it. `helper.md`, `database.md` and `writing-the-build.md` describe the args, the result, the capture field and the build's lines.

### Tests
- sim (B69): a reaction added after #90 and #95 were stored is in the next capture's `rx`; the same reactions again give `same:true`; with nothing new, `full` captures `rx` alone when they changed and nothing when they didn't; a first scan rechecks nothing; the cap keeps the newest (`max`, `time`, `top`); rechecks by id read who reacted on a message far up the chat, one with none, skip a new one and report one not found, installed and in Tampermonkey's sandbox (B68's mode).
- page (`settledMentions`): a mention answered by your 👍 in `xw`, by a 👍 sent from the page, or marked `answered` leaves Needs you, its cards, the strip and the open count; a laugh, someone else's 👍 and a count alone stay; with several chats, the picker's counts follow (your 👍 on the chat on screen, a sent 👍 on another, a laugh on a third).
- sim (B69): a time-capped recheck's digest lets a later quiet run that reads more compare the newest N (`same:true`), a change in the newest N still captures, one older waits.
- page (`lateReactions`): the import updates `x`/`xw` of stored messages in two chunks in place, changes nothing else, ignores seven malformed or unknown entries, keeps `rxSum` and `lastFromI`; a reactions-only capture with no change writes no chunk, one with a change updates the store and the page.
- Python (`TestLateReactions`): a build adopts updated reactions and prints `RX`, closing in the same build prints nothing, another changed field is still refused; `relink` closes a question, settles a mention and rejects a bad close or settle; a build flags and settles a mention answered by your 👍; `recheck`'s args (marker, last refresh, none, the 3-day window, never the user's own).

## [1.59.0] - 2026-11-26
**Reply checks are hourly** (F40, #92). MINOR: setup's reply-check procedure changes. No page or helper change.

### Changed
- Setup schedules reply checks hourly at :33, away from the refreshes near the top of the hour. Asked for every N minutes, it sets hourly and says so in one line; "send replies" still posts right away.
  - Why: `create_trigger` refused anything shorter when the owner armed a 10-minute check ("minimum interval is 1 hour"). A test from a Claude Desktop chat on Nov 26 was refused too, although the Desktop docs say a task Claude sets up "isn't held to the once-per-hour limit".
  - The reference said 5–30 minutes, a claim never checked against the tool.
- README, STATUS and setup's routing say hourly.

### Notes
- A 10-minute loop in a Claude Code terminal (`/loop 10m`) can drive Chrome unattended while the terminal stays open. It stays undocumented as an option, per the owner's pick (stay hourly).

## [1.58.2] - 2026-11-26
**All chats names the page's refresh phrase** (B71, seen on the owner's page Nov 26). PATCH. Page 7.0.

### Fixed
- On All chats, the refresh hint ("ask Claude in chat to …") took the phrase of the chat or group loaded last, and showed "refresh pa" after the owner's first group was added. It now uses the page's own phrase, from the first chat's settings. A chat's own view is unchanged ("refresh <chat name>").

### Tests
- page (B71): with the chat loaded last carrying its own phrase, All chats still says the page's.

## [1.58.1] - 2026-11-26
**A quick second Move press is never lost** (B70). PATCH. Page 6.9. This release also carries v1.58.0, which has no release of its own: main's CI failed on it in the test this fixes.

### Fixed
- Settings › Move up and Move down act on key-down for Enter and Space. Space normally acts on key-up, and the store's echo of an earlier move can redraw the row between key-down and key-up, which lost a quick second press. A timing-dependent page test (F1 q6) caught it on main after v1.58.0 merged.
- Backlog: F40 links #92.

### Tests
- page (F1 q6) passes 5 runs in a row on the fix.

## [1.58.0] - 2026-11-26
**Reactions: whose they are and what they mean** (B67, the owner's pick: C). Ask called a question to the owner still open though the owner had answered it with a 👍 in Messenger: captures kept only a reaction's count and emoji, and nothing said what a reaction means. MINOR: the helper reads who reacted, Ask and the summary build read reactions as answers, and the refresh skill gains `references/reactions.md` (SKILL.md changes: a behavior change). It also brings citation cards in Ask answers (F41, #95). Page 6.8, helper 4.0.

### Added
- `references/reactions.md`, the one place the meanings are kept: the owner's table (👍 💯 ✅ 👌 yes, agree, OK, done; 👎 no; ❤️ 😍 like it, on an item for sale interest, not a claim; 🔥 strong approval; 🙏 thanks; 😂 😆 🤣 funny, never an answer; 😮 😯 surprised; 😢 sympathy; 😡 objects; 👀 interested; 🤔 unsure; skin tones count as the base emoji), the rules for reading them in context (a reaction answers the message it's on; your 👍 on a yes/no question to you is yes; on an offer it's interest, not a claim; the asker's 👍 on an answer closes their question, a bystander's doesn't; a laugh never closes one; several 👍 on a proposal: the group agrees), how the build writes `open`, `closeOpen`, `answered` and `mentions` for them, and corrections. `npm run sync` copies the table and rules into the page (`REACTIONS_MD`), so Ask and the build can't disagree; a test checks they match.
- Corrections: when the owner says a reaction means something else, Claude writes `meta/chat.reactionMeanings` (`{emoji: meaning}`); the page and the build read it over the table (`references/database.md`).
- Helper 4.0: during the scan, for new messages with reactions that reply to you, name you (`me`, the owner's names, passed to `full`) or ask a question, it opens Messenger's "see who reacted" list, reads each row's name and emoji (your own row, "Click to remove", as "You"), closes it with Escape and checks it closed. It never clicks inside the list, and reads only the dialog headed "Message reactions" (never Facebook's hidden Notifications dialog). At most 30 messages and 45 s a run (`rxw`, `rxwMs`), newest first; the scan result counts them (`rxw`), and a list that won't open or close is a warning. The capture stores who reacted per message as `xw` (`[["You","👍🏽"],["Ben Brooks","😂"]]`); older helpers and other messages keep only `x`.
- Page 6.8: the importer stores `xw`; the message lines Ask and Views send name who reacted (`{reactions: 👍🏽 You; 😂 Ben}`), or, without it, mark a message that asks or names you and has an answering reaction "probably answered (a 👍 on it, likely yours)"; Ask (one chat and across chats) and Views send the meaning table, the owner's corrections and the context rules, saying a reaction of yours on a message to you is your answer (only for chats whose messages carry reactions: the table is about 2 KB of every prompt); Messages shows who reacted under a message.
- Citation cards (F41, #95; the owner, Nov 26: comment answers should check the real data): in Ask answers (a chat's own Ask and All chats'), and anywhere else answers cite messages (saved questions, Views), hovering or focusing a citation (`#n`, or "Cam #412") shows a small card: the sender named by the B59 rule ("Full name (nickname)"), the day and time, the first 100 characters of the message (or "📷" and its caption, or "📷 photo") and its reactions, who reacted when known (`xw`), else the count. The same text is the link's `title` and part of its `aria-label`. On a touch screen the first tap shows the card and the second follows the citation; a mouse click follows it at once. No sources list under the answer.

### Changed
- The refresh skill's SKILL.md: "see who reacted" joins the allowed clicks (closed with Escape, never a click inside it); `full` gets `me`; message field `xw`; `open` names `references/reactions.md`. `references/writing-the-build.md` › Reactions and `references/helper.md` (`me`, `rxw`, the two warnings) say when to use it.
- README and `docs/STATUS.md` describe reactions and citation cards; STATUS names this release. BACKLOG: B67 and F41 done (their live checks on L1); B69 filed (reactions added after a message was captured are never read).

### Tests
- sim: `B67: who reacted in Tampermonkey’s sandbox` (the same read under B68's sandbox mode, where `window` is a proxy), `B67: who reacted` (the three chosen messages read, your row as You, Escape closes each list, nothing inside clicked, your reactions untouched, the hidden Notifications dialog never read, a message that asks nothing keeps only `x`) and `B67: who reacted: the cap, a list that stays open, a list that never opens` (`rxw` 2 and 0, a stuck list stops reading and warns, no list warns). The mock Messenger gains the who-reacted dialog (`mock_rxwho`, `mock_myrx`, `mock_ask`, `mock_rxstuck`, `mock_rxnodlg`, `mock_rxdecoy`).
- page (section `reactions`): `xw` stored and a malformed one dropped; lines with who reacted, "probably answered" on a message naming you or replying to you, none for a laugh, a message to nobody in particular or your own; the prompts carry reactions.md's table and rules word for word; corrections win, change what a reaction answers, and malformed ones are left out; Messages shows who reacted; a chat with no reactions gets no reaction rules. F41: each citation's title and aria-label (name, day and time, text cut at 100, 📷 photo, reactions with who reacted or the count); hover shows the card and leaving hides it; a click follows at once; on touch the first tap shows the card without following and the second opens the message; across chats, "Cam #2" carries that chat's message (full name with that chat's nickname, a photo's caption), its card on hover, and on touch opens Camera Club on the second tap.
- Python (`TestReactions`): the page's copy matches reactions.md, sync follows an edit (escaping backticks and `${`), the owner's table and rules, the docs, and the helper's reactions code (one click, the dialog by its heading, Escape).

## [1.57.2] - 2026-11-26
**The helper clicks again in Tampermonkey's sandbox** (B68, #93). PATCH. Helper 3.9; page 6.7 (only its embedded copy of the helper changes).

### Fixed
- Helper 3.7 added a `@grant` (for GIFs, F39), so Tampermonkey runs it in its sandbox, where `window` is a proxy that a synthetic event's `view` refuses ("Failed to convert value to 'Window'"). Every synthetic click and hover threw:
  - a group's feed reads failed, so the owner's first group read never landed (#93);
  - the reply menu on photo-only messages failed;
  - the clicks that close menus failed;
  - the menus behind reactions failed.
- Fixed: the events take the page's real window (`unsafeWindow`) when the sandbox's `window` won't do, and none at all as a last resort.

### Tests
- sim (B68): a mode that runs the helper as Tampermonkey's sandbox does, with `window` a proxy. On helper 3.8 it fails exactly as #93 reported (groupFeed's TypeError at `point`, the Reply jump stuck). On 3.9, jump{reply} opens Reply through More actions and groupFeed reads all 24 posts.

## [1.57.1] - 2026-11-26
**Every change considers the docs** (F42, #96; the owner, Nov 26: "every work item updates documentation… it should be considered and/or updated"). PATCH: tooling and process. No page, helper or skill change.

### Added
- A `docs` CI workflow on every PR (`tools/docs_check.py`). The PR body needs a `Docs:` line that either names the docs the PR updated or says `Docs: none needed — <reason>`.
  - The check fails when the line is missing, still the template's placeholder, or "none needed" without a reason.
  - It also fails when a doc the line names wasn't changed in the PR.
  - It runs in its own workflow, so editing the PR body re-runs it without cancelling the tests.
- The PR template has a Docs section listing the docs to consider. CLAUDE.md's "Every change" and STATUS's enforcement line say the same.
- Backlog: F40 (reply checks every 10 minutes) and F41 (comment answers check the real data, #95) filed.

### Tests
- Python (TestDocsCheck): named docs must be in the diff; "none needed" needs a reason; a missing or placeholder line fails; the template, the workflow and CLAUDE.md ask for it.

## [1.57.0] - 2026-11-26
**Stats, By day and a summary across chats** (F1 stage C, part 2; the owner, Nov 22: "comparison and summaries for all chats too"). MINOR: All chats gains By day and Stats, and a run over every chat writes a summary across chats (`references/chats.md` changes: a behavior change; SKILL.md unchanged). Page 6.6; no helper change. F1's stage C is done.

### Added
- All chats' Stats: the chats compared over the Stats tab's timeframe (Today to All, and Custom, shared with each chat's Stats): a bar per chat, then a table with each chat's messages, people posting, photos and GIFs and most active person, and an All row that is their sum (someone in two chats counts twice, as the note says). Each chat's numbers are its own Stats' numbers.
- All chats' By day: a card per day, newest first, a section per chat (in the chats' order) with that day's summary and Still open, else its older digest; a day only one chat has shows that chat alone. Every number names its chat ("Cam #412") and opens it there. Its header describes every chat's days (Copy for chat stays in each chat's own By day).
- The summary across chats: All chats' Summary opens with "Across your chats", from `allchats/summary`: a few points citing `[key#n]` (shown "Cam #412", "#n · which chat?" for a bare one), when it was written, each chat that run didn't refresh named with why ("it failed", "it wasn't reached", "it wasn't due yet", "it's paused") and its part as from its last refresh, chats added since named as not in it, and "You've caught up in every chat since" once every chat in it was marked caught up after it was written. Before the first one, a line says Claude writes it.
- The refresh skill: `references/chats.md` › The summary across chats: at the end of a run over every chat that brought new messages, Claude drafts up to 10 points (each at most 45 words, citing `[KEY#n]`, the same person named the same way in every chat) and `catchup.py allchats` checks the draft and prints the document with each chat's state in that run (`new`, `nothing`, `failed`, `later`, `paused`, `skipped`), which Claude writes pinned. `references/database.md` documents `allchats/summary`.

### Changed
- README and `docs/STATUS.md` describe All chats' By day, Stats and summary across chats; STATUS names this release.

### Tests
- page (section `multiChatAll`): the summary across chats above the cards, its tagged citations, the failed chat's line, the caught-up line after Mark all caught up, and the line before the first one (SD7, CT2); Stats on All chats: a row per chat whose All row is the sum in every timeframe, a bar per chat, each row equal to that chat's own Stats tiles, the one-chat switches hidden (SD1, SD2); By day on All chats: newest first, a section per chat, Still open, tagged numbers, a day in one chat only, a number opening its chat (SD4, CT2); a chat's own By day keeps bare numbers and switching back redraws (SD6); 390 px. PG1 and B56/PG1 now expect All chats' Summary, Ask, By day and Stats tabs.
- Python (`TestAllChatsSummary`): a run where one chat fails marks it `failed` and keeps the points (SD7); not reached, nothing new, not due and paused chats; no new messages writes nothing; the draft's checks (a bare `[#n]`, an unknown key or a tag as key, no citation, a bad citation, a long heading or point, too many points); the CLI; the references.

## [1.56.3] - 2026-11-26
**CI: the merged-PR check waits for GitHub's link** (tooling). PATCH. No page, helper or skill change. This release also carries v1.56.2 (the docs refresh), which has no release of its own: its post-merge `pr-only` run asked GitHub for the commit's pull request 6 s after the merge and got none yet, so `tools/release.sh` refused it.

### Fixed
- `pr-only` (main's check that every commit came from a merged PR) asks again every 15 s for up to about 2 minutes before failing, since GitHub links a merge commit to its PR a few seconds after the merge.

## [1.56.2] - 2026-11-26
**The docs catch up with the plugin.** README, STATUS and the developer docs still described one group chat, three skills, page 2.5 and helper 2.0 (STATUS was last updated at v1.21.0). They now cover everything through v1.56.1, B55 and B56 included. PATCH: docs, a test and the plugin's listing text. Page and helper unchanged (`PAGE_VERSION` 6.5, helper 3.8); no skill procedure change.

### Changed
- `README.md`: what the page does today (several chats and Facebook groups, Ask across chats, the tabs, replies with mentions, photos and reactions, photos and GIFs stored), the four skills in a table, and the helper section (it runs on facebook.com's messages, groups and notifications pages; since 3.7 it asks Tampermonkey to read Facebook's image servers, which stores GIFs; installed copies update themselves).
- `docs/STATUS.md`: rewritten as a current handoff: the release line, what each area does now, open work pointed at BACKLOG.md, the workflow and enforcement (checked against branch protection, CI and `tools/`), "In use" with no chat details, and the test suites and commands as they are now. The long history it carried is in this file.
- `docs/ARCHITECTURE.md`, `docs/DEVELOPMENT.md`, `AGENTS.md`: four skills, several chats and groups, the references, the test layout and the versions in play brought up to date. DEVELOPMENT.md adds a phase for Nov 12–26 and "Working in a git worktree" (run `npm ci` in a new worktree; don't run `npm test` mid-rebase before staging resolved files, since a test reads `git ls-files`).
- `docs/DECISIONS.md`, `docs/LEARNINGS.md`: statements that later releases made wrong are marked as superseded (split threads, the file limit, sharing by ZIP, the name display rule, multi-chat not built, `sync-helper.py`); the history stays.
- `CLAUDE.md` › Every change, step 2: a release that changes what users see or how the project works updates README.md and docs/STATUS.md in the same PR, and every PR sets STATUS's release line.
- The plugin's and the marketplace's descriptions say "group chats and Facebook groups" instead of "one group chat".

### Tests
- `test_tools.TestReleaseVersion.test_status_names_the_release`: docs/STATUS.md's release line names `VERSION`, `PAGE_VERSION` and the helper version (it fails on the STATUS.md of v1.56.1).

## [1.56.1] - 2026-11-26
**All chats' "need you" counts match the chats, and a chat's first refresh brings All chats** (B56). PATCH: two page fixes. Page **`PAGE_VERSION` 6.5** (from 6.4); helper and skill procedure unchanged.

### Fixed
- **The "need you" counts** in All chats (each card, and the total in the picker) read only a chat's `summary/current`, while the chat's own Summary › Needs you and its "mentions of you" counter read the whole summary, older blocks included. A mention older than `summary/current`'s `activeFrom` but still after the chat's catch-up point counted in the chat and not in All chats: the owner's page said "6 need you" for All chats while the chats showed 5 and 3. All chats now listens to each chat's whole `summary` collection and merges it as the chat does, and one function (`needsIn`) picks the Needs you items for all four places. In the time-span catch-up mode, All chats still counts from the chat's last Mark caught up (it has no messages loaded to place the span), as before.
- **The opening view:** with one live chat the page opens on that chat, and it kept that view when a second chat turned active while the page was open (a pending chat's first refresh), until a reload. Until you pick a view (a chat or All chats in the picker, a tab, a message), the page now follows what a fresh load would show, so it turns to All chats then. A view you picked stays.

### Tests
- **Page `multiChatB56`** (new section): Trail and Cam each with mentions in an older summary block: the All chats cards say 3, 2 and 1, the picker 6 for All chats and 3, 2 and 1 in its rows, and each chat's Needs you and strip match its card (page 6.4: cards 1, 1, 1 and a total of 3 while the chats showed 3, 2 and 1). A page opened with Cam pending turns to All chats when Cam becomes active (page 6.4 stayed on Trail Crew); with the Messages tab picked first it stays there. Page `multiChat` DM9 now expects the light listener on `cam_summary`, not `cam_summary/current`.
- **On claude.ai** (a scratch page, synthetic chats with summary blocks): opened with one live chat, it turned to All chats the moment a second chat was set active; the picker said 6 for All chats, 4 and 2 for the chats, matching their cards, Summaries and counters.
- **Backlog:** B56 removed. Filed B66 (P3): under All chats the refresh note still says "The choice above only filters what's shown", though that box is hidden there (seen on the scratch check).

## [1.56.0] - 2026-11-26
**Helper notices name the right Chrome** (B55). Claude in Chrome names connected Chromes "Browser 1", "Browser 2", and those names can swap when the extension reconnects, so a notice keyed by the name could say the wrong Chrome is behind. MINOR: the refresh writes `versions.browsers` in a new shape, and the page reads it. Page 6.4; helper unchanged (3.8).

### Changed
- `references/database.md` › Versions and `references/helper.md` › Which Chrome: a refresh keys each Chrome in `meta/chat.versions.browsers` by the extension's `deviceId` (from `list_connected_browsers`), with the display name alongside: `{"<deviceId>": {name, helper, at}}`. The entry is written whole, so a device seen under a new name gets it. When it writes a `deviceId` entry, it drops every old entry with no `name` field (keyed by a name, from before this release; the `"Chrome"` fallback key too) as `{"__delete__": true}` in the same update, since their names may have swapped. With no `deviceId`, it still writes the `"Chrome"` key.
- The page (6.4): a helper notice names the Chrome by its stored `name`, never its id; an old name-keyed entry still works, named by its key. Notices are ordered by name, and a dismissal is kept under the key, so it follows a device through a rename.

### Tests
- page: notices U28: deviceId entries named by their stored name (D and E), the notice following a device after a swap, an old name-keyed entry beside a new one, the `"Chrome"` rule with deviceId entries, a blank name falling back to the key, and a dismissal surviving a rename while another device now under the old name still shows.

## [1.55.0] - 2026-11-26
**Ask across chats** (F1 stage C, part 1; the owner, Nov 22: "one ask but results should be clear where they are from … If search is cheap, focus on results filters"). MINOR: All chats gains tabs and an Ask over every chat. Page 6.3; no helper change; `references/database.md` and `references/chats.md` document the new `qa` rows (no procedure change).

### Added
- All chats has tabs: Summary (the card per chat, as before) and Ask. A chat's own tabs are unchanged.
- All chats' Ask: one question over every active and paused chat (not pending, hidden, removed or a group). Claude reads each chat's newest messages word for word and has the search tools over every chat: `search_messages` (every chat, or one by its key; counts per chat), `read_messages` and `day_summaries` (one chat). Every line Claude reads starts `[key#n]` and it cites the same way; the page shows each citation as the chat's tag and number ("Cam #412"), which opens that chat at that message. A bare `[#412]` or an unknown key shows "#412 · which chat?" and opens nothing; a citation of a hidden or removed chat says so. Without the tools, the question's own words are searched in every chat and those matches go in the prompt.
- Under the answer, the page's own search lists every exact match in every chat searched: a chip per chat with its count (none: disabled), All, Photos only, and Newest first or By chat (remembered in this browser). Filtering sends nothing to Claude. The list needs no Claude, so it shows even when the request fails or Claude isn't allowed on the page yet.
- Names: each chat keeps its own people, and lines across chats name a person by full name with that chat's nickname (B59's rule), so the same person reads the same in every chat; Claude is told the same full name is the same person.
- The answer is saved in `qa` with `scope: "chats"`, the chats it searched and each one's newest message; All chats' Earlier questions lists only these (a chat's Ask only its own) and names any chat added since as not searched.

### Changed
- `references/database.md` and `references/chats.md`: the `qa` row of a question across chats.
- All chats' intro says Ask there covers every chat.

### Fixed
- On All chats, the refresh line named the last chat opened ("refresh Camera Club") instead of the page's phrase; found in the claude.ai check.

### Tests
- page (section `multiChatAsk`): the prompt and every tool result give `[key#n]` (CT6, SR1), a search across chats counts each chat and orders by time, captions included, and can be narrowed to one chat; read and day summaries need a chat; citations and "which chat?" (CT3); the match list's rows, chips, Photos only and By chat with no request to Claude (SR2, SR3, SR12), the order kept and its default without browser storage; the full name across chats (SR10, SR11); the saved row and "not searched" for a chat added later (SR4, SR6); a paused chat searched and a hidden one not, and the no-tools prompt (SR5, SR9); 390 px (PH5); a citation switching chats; a chat's own Ask unchanged; a refused request still listing the page's matches; the refresh line after switching back to All chats. PG1 now expects All chats' Summary and Ask tabs.

## [1.53.1] - 2026-11-26
**A pause at the top is no longer the top of the chat** (B53). A first scan with a count of 400 once returned `top:true` with 90 messages, although a 200-message scan minutes earlier had read further back, so a refresh would have stored 90 messages as the chat's whole history. PATCH. Helper 3.8; page 6.0 (only its embedded copy of the helper changes); no skill procedure change.

### Fixed
- The helper (3.8): the scan no longer takes one quiet pause at the top of what has loaded (no new messages, no spinner, for the top-of-chat wait) as the chat's start. The first time it meets one, it nudges the list (scrolls down two screens and back up, which makes Messenger ask again for older messages) and waits once more; anything new resumes the scan, and a later pause gets its own nudge. Only a second quiet wait right after a nudge is the top. The nudge starts the stall timer over, as the verify's retry does (B65). A genuinely short chat's top now takes about twice the wait (about 28 s instead of 14 s by default). The scan result adds `nudges`.
- `references/helper.md` › Scan results: `top:true` from helper 3.8 has been confirmed after a nudge.

### Tests
- sim: a mock mode (`mock_toppause=ms`) where the third request for older messages pauses with no spinner, until the list is scrolled away from the top and back. On helper 3.6 a first scan of 80 on a 100-message chat stopped at the pause with `top:true` and 65 messages; 3.8 nudges once and reads all 80. The short-chat case checks the top comes after one nudge; H5's ceiling for the scan rose from 17.5 s to 26 s (it measured 18.5 s with topMs 1500).

## [1.53.0] - 2026-11-26
**Deeper threads, one conversation per item** (B64; the owner, Nov 25: "refine our threading logic", and Nov 26: "more depth, not less"; picked G1 + P1 Rails). MINOR: threads look different and SKILL.md's `join` rule changes. Page 5.9; helper unchanged.

### Changed
- Replies nest with no depth limit (they stopped at 3, a deeper reply shown at level 3 as if it answered something else). Each level is a narrow indent with a colored rail; the rail is a button (keyboard too) that folds its branch, leaving "n replies folded" to open it again. At phone width, replies past the sixth level wait behind "Continue this thread (n more) →", which shows that branch on its own with a trail back ("‹ Whole thread › …"). Same-person runs stay level, as before. In the Summary cards' threads, Needs you threads, Messages' conversations and its reply-threads view.
- Grouping (SKILL.md `join`): one conversation per item or topic instead of splitting a busy thread into sub-topics, which put one item in two cards with overlapping times. A sub-topic inside it is marked with the new spec key `sections` (`{"conv": [[i, "title"], …]}`, `references/writing-the-build.md` › Sections); the page shows each as a small heading over the message that starts it, with how many messages it holds ("Worth trying? · 8"). From new messages on; existing cards stay as they are.
- `catchup.py`: `sections` is checked (a message of that conversation, a title of 1–60 characters; the same `i` retitles, `null` removes), kept on the threading conversation (`sections:[[i,"title"],…]`, in its block document), and a `move` takes a message's section with it. `references/database.md` documents the field. SKILL.md trimmed a few words elsewhere to stay under 20 KB.

### Tests
- page: an 8-level chain nests 8 deep; sections show as headings with their counts, none where a conversation has none; a rail folds and the note and keyboard unfold; at 375 px level 7 waits behind "Continue this thread (2 more)", which re-roots with a trail and goes back. The layout comparison with the last release compares rows in any order, since deep replies now sit under their own parent.
- Python: sections stored on the conversation and in its block, kept by bootstrap, retitled and removed by later builds; bad entries refused before anything is written; a move takes the section away.

## [1.52.0] - 2026-11-26
**GIFs on the page** (F39; the owner, Nov 25: "bring in gifs… clicking open in messenger every time is stupidly annoying"). MINOR. Helper 3.7, page 5.8.

### Added
- The helper (3.7) asks Tampermonkey for permission to read Facebook's image servers (`@grant GM_xmlhttpRequest`, `@connect fbsbx.com`, `fbcdn.net`) and stores each new GIF (up to 3 MB) like a photo in its message's slot 0. Facebook serves GIFs as animated WebP; a test on the owner's chat (Nov 26) found them 69 KB to 1.4 MB. A GIF that won't download, is too big, or comes through an injected copy (no permission) stays "🎞 GIF (open in Messenger)" as before; older GIFs keep their link.
- The page (5.8) shows a stored GIF as its first frame with a GIF badge; it plays while hovered or focused (not with reduced motion on), a tap plays or stops it on a touch screen, and a mouse click opens the viewer, animated. A packed GIF's still is its day pack preview.
- Photos fall back to Tampermonkey's download when the page's own fetch fails (a helper running in the extension's world under a permission).

### Tests
- sim (H10): a GIF-only message with the download stored in slot 0 (webp, lined base64); one that fails or is over 3 MB stays a link; without the download all stay links.
- page (gifs): a stored GIF imports like a photo, shows a still with a badge, plays on hover and stops on leave, plays and stops on taps without opening the viewer; a photo has no badge; a GIF not stored keeps its link.

## [1.51.1] - 2026-11-26
**A stalled verify retries itself** (B65, #81). On a busy added chat the check after the reload often ended `stalled` on the first try, and only a whole second run (about 2 minutes) passed. PATCH. Helper 3.6; page 5.7 (only its embedded copy of the helper changes); no skill procedure change.

### Fixed
- The helper (3.6): when the verify's first pass stalls, it finds the message list again, waits until the chat settles (messages shown, height steady for 2 s, at most 15 s), and scrolls once more from the bottom, which makes Messenger ask again for older messages it dropped. A stall now means nothing new and no movement: scrolling through messages already loaded no longer counts toward the 30 s, and the timer starts after the scroll to the bottom. The result adds `seen` (messages each pass saw) and `mode:"retry"`.
- `references/helper.md` › Scan results: a verify stall from helper 3.6 has already been retried once; report `verify.seen`.

### Tests
- sim: a mock mode that loses the first request for older messages after a load (until the list is scrolled back down) reproduces #81's result (`stalled`, win 0, gap 0) on helper 3.5; 3.6 retries and passes in the same verify. The spinner case now retries once before `top-spinner`; both cases' time ceilings rose to 45 s.

## [1.51.0] - 2026-11-25
**Needs you opens threads in place** (B62; the owner, Nov 25: "why are we managing two different experiences??"). MINOR: Summary behaves differently. Page 5.6; no helper or skill change.

### Changed
- A chat's Summary: clicking a Needs you message opens its conversation's thread right under the item, the message highlighted, with the same "Show the thread" and "Close the thread" as the conversation cards, instead of jumping to the Messages tab. A thread opens in one place at a time: opening it under Needs you closes it in its card, and the other way round. An item whose messages are in two conversations names each thread ("Show the thread: Packs (29)").
- The conversation cards' heads lose their "Reply in Messenger ↗ · Reply here … to the latest message" row: those actions stay with each message in the thread (the owner: keep the menu with the message itself). Open question call-outs keep theirs, under the quoted message. The Refreshing notes say Reply in Messenger is on every message and open question.
- A group's Summary: a Needs you citation opens the post and its comments in place ("Show the post"), the cited comment highlighted, instead of jumping to Posts.

### Tests
- page: a Needs you snippet opens its thread under the item and stays on Summary; the card's and the item's threads close each other, also after a redraw (on claude.ai a redraw first dropped the Needs you threads from the hosts that close each other; the scratch check caught it); an item citing two conversations names each thread; no reply row in card heads; a group citation opens the post in place with the comment marked (G1-20); the layout comparison with the last release opens only the cards' threads and leaves out what B62 added or removed.

## [1.50.1] - 2026-11-25
**Big first imports land** (B63, #77). A new chat's first capture never reached the page: the paste was silently dropped, so the chat stayed pending and every run rescanned it. A run's own test found the cause: not size, but a short run of characters inside one photo's base64 that trips a content filter in the browser automation's paste. PATCH. Page 5.5, helper 3.5.

### Fixed
- The helper (3.5) breaks each photo's base64 into lines of 76 characters (MIME style), which the filter lets through; the page (5.5) checks the photo checksum over the capture as pasted, then joins the lines before hashing, uploading or counting bytes. Older captures (one line) import as before.
- A paste that gets no toast at all is no longer retried forever: `references/troubleshooting.md` › Import toasts pastes once more, then checks `refresh/lastImport`, and reports "Helper update needed (3.5+)" or "Paste ignored: no toast" as an error (three pastes at most). SKILL.md step 4 points there.

### Tests
- sim: the helper's photo base64 comes in lines of 76 that join back to plain base64.
- page (P18): a real helper capture with lined photo base64 stores the joined bytes.

## [1.50.0] - 2026-11-25
**The page tab closes at the end of a run** (B61 follow-up; the owner, Nov 25: "close the page tab at the end"). MINOR: SKILL.md's steps change. No page or helper change.

### Changed
- v1.49.0 kept one page tab open between runs; now a run opens the page tab only to import (step 4) and closes it at the end (step 5, and wherever the run stops), unless that import is still storing photos: then the tab stays, never reloaded, until the upload ends, and the next run closes it (or pastes into it while it still stores). The one Messenger tab stays between runs; every other page tab and `facebook.com` tab in Claude's group is closed at the start of a run. `references/helper.md` › Tabs, `references/chats.md` › The paste and `references/photos.md` say the same.

### Tests
- `test_tools`: step 5 closes the page tab unless photos still store; helper.md › Tabs leaves a storing tab open, never reloaded.

## [1.49.0] - 2026-11-25
**No more pile of leftover tabs** (B61; the owner's screenshot, Nov 25: Claude's tab group full of "Messenger Catch-up" and "Messenger | Facebook" tabs). MINOR: SKILL.md's steps change. No page or helper change.

### Fixed
- Each refresh opened a new tab on the page to paste a capture (step 4), and step 5's "close the page tab" didn't always happen: a run stopped early, a chat's photos were still storing, or a run over several chats opened one per chat. With three chats refreshed every hour, the tabs piled up.
- Now every run keeps Claude's tab group to one tab of each (`references/helper.md` › Tabs): at its start (step 2) and its end, and also when it stops early, it keeps one Messenger tab and one page tab and closes every other page tab and `facebook.com` tab in Claude's group. Step 4 reuses the kept page tab (reloaded first, so it runs the current page) and opens one only when there's none; a run over several chats pastes every chat's capture into that one tab (`references/chats.md` › The paste). A page tab still storing photos is the one kept, never closed or reloaded while it stores. Tabs outside Claude's group are never touched.

### Tests
- `test_tools`: step 5 keeps the page tab, and helper.md › Tabs says a storing tab is never closed and other tabs of the user's are never touched (replaces the old "close the page tab" check).

## [1.48.0] - 2026-11-25
**Facebook groups on the page** (BACKLOG F25, stage G1, part 2 of 2; design reviewed by the owner, with their answers and comments folded in). MINOR: groups can be added and are read by refreshes. Page **`PAGE_VERSION` 5.4** (from 5.3); helper **3.4** (from 3.0).

### Added
- **Add a group** (Settings): the group's Facebook link (an id or name, also from a post's link), name and tag, the chat it goes with, the first read (3, 7 or 30 days; 7), Read (all, or only posts you're in and mentions of you) and Show in All. Chat links are pointed to Add a chat and group links to Add a group. The picker lists Chats and Groups under headings.
- **Refreshes read groups** (`references/groups.md`, named in SKILL.md): notifications once per run, the group's New posts and then its Recent activity, each changed post's comments, then one capture pasted on the page (the helper's new `groupCapture`, so post and comment text never pass through Claude's tokens). `run-plan` plans groups with the chats; `chats` gives a group's details and seed. The first read covers the chosen days (`groupFeed{maxDays}`), 300 posts per run; past that the page says "Catching up" and later runs read on (`through`).
- **The page stores a group** in `KEY_posts` and `KEY_comments`: post numbers #pN given once, comment numbers #pN/cM in order, yours marked; a re-paste changes nothing.
- **Group views:** Summary (counts, what the last refresh brought, Needs you: your name in a comment, a reply to your comment, or a mention or reply from notifications, each citing #pN/cM) and Posts (newest activity first, new posts and new comments marked, earlier comments folded, Open on Facebook). A group shows only those two tabs, and its header says what's stored instead of the chat's message window.
- **All:** a group's card shows its new posts, new comments and needs; a Show filter (All, Chats, Groups) with its total; a group with Show in All off isn't counted in the totals, and its card says so.

### Fixed (from a live read of a real group, Nov 25, read only)
- Cards further down a group's feed have a bare time link that gets its readable time (and address) only after pointer events: the helper now does that for the time too. An unreadable time label was taken for January 1 (it now means "unknown"). The comment count is on the "Comment on …'s post, N comments" button, not the comment marker. A comment's author is the first profile link with a name (the first is the avatar). A reply's parent is the nearest comment above it that's indented less (the box nesting misled it). The post dialog shows before its comments: the helper waits for them. Live after the fixes: 13 posts of the last day with ids and ages; a post's 22 comments with authors; 7 of 9 replies matched to the comment they name (the 2 deepest get a reply as parent, not always the one named).

### Tests
- Page sections `groupsAdd` (G1-02/03/17) and `groupsImport` (import, re-paste, numbering, G1-18 Posts, G1-20 Summary and Needs you, G1-30 All and Show in All, another group's capture refused); F24 BD9 and F31 ST11 count only the tabs shown.
- Sim: the group mock gains bare time links from the third card, the separate comment-count button and avatar links; new cases for a run buffer and `groupCapture`, `maxDays`, `through`.
- Py: a group is planned like a chat; `chats` gives its seed; `references/groups.md` and the group collections are documented.

## [1.47.0] - 2026-11-25
**The helper learns to read Facebook groups** (BACKLOG F25, stage G1, part 1 of 2; the owner-reviewed design at https://claude.ai/artifact/GgfBMy76BJ4b4UQtbxf8EC). MINOR: the helper runs on group and notification pages. Nothing reads groups during a refresh yet: part 2 adds Add a group, the group views and the refresh steps. Helper **3.0** (from 2.9); page **`PAGE_VERSION` 5.3** (from 5.2: only its embedded copy of the helper).

### Added
- **Helper 3.0 runs on `facebook.com/groups/*` and `/notifications`**, with three read-only commands built from a survey of a real group page (Nov 25):
  - `groupFeed{known, cap, extra}` reads a group's feed. Post cards are plain divs under the feed whose content Facebook empties about two screens away, so it reads each card while it's on screen: the post id (from a comment's link, a photo's `set=pcb.`, or the time link, which only gets its address once a pointer is over it), the author, the time (the readable label the scrambled time text points to), the text, photos and the comment count. Sorted by New posts it stops at the first post it already knows; by Recent activity, two cards past the first unchanged one; and after 50 changed posts.
  - `groupPost{newest, known}` reads an open post: sorts its comments Newest (Facebook resets that per post), scrolls the dialog until no more load, opens every "View N replies", and gives each reply its parent.
  - `notifs{since, more}` reads the notifications page without opening any (opening marks it read): kind, group, post, comment and reply ids, unread.
  - It never clicks inside a post: polls vote on a click.
- `catchup.py`: a group entry in `meta/chat.chats` (`kind:"group"`) is never planned by a run, and `chats` refuses one, until part 2.

### Tests
- New mocks `tests/mock/group.html` (virtualized feed, scrambled time links, comment-count labels, photos, a poll trap, the post dialog with its sort menu, 10 comments per scroll and "View N replies") and `tests/mock/notifications.html`. Sim `G1: groupFeed` (all cards in order with no click, stop at a known post, Recent activity's stop, the cap), `G1: groupPost`, `G1: notifs`. Py: a group is never planned.

## [1.46.0] - 2026-11-25
**Photos in replies** (BACKLOG F36; the owner picked A on the board, with answers: several photos, a photo with no text is a reply, delete it once sent since the next refresh stores it anyway, no size limit). MINOR. Page **`PAGE_VERSION` 5.2** (from 5.1); helper **2.9** (from 2.8).

### Added
- **Add photos to a reply on the page**: drag and drop onto the reply box, paste, or Attach photo (several; each shows as a thumbnail with ✕). A reply can be a photo alone. On Queue the photos go into the page's asset store, shrunk first when over 5 MB or 4096 px (to 2560 px, so they fit Chrome's 10 MB upload), and the row lists their ids in `photos`. Your replies shows "📷 2 photos".
- **Posting attaches them.** Helper 2.9's `post` takes `photos` (a count): after the "Replying to" check it waits (stage `attach`, up to 3 minutes) while Claude saves each photo from the page's store and puts it into Messenger's file input with Chrome's file upload, until that many previews show; then it types the text (which may be empty) and sends. Too few or too many previews: `photos-not-attached`, the previews removed, nothing sent. The photo's bytes never pass through Claude (option B would have cost 50,000–100,000 tokens per photo). After `sent`, Claude deletes the photos from the page's store.
- A photo reply waits (stays queued, said in the report) when helper posting is off, the helper is older, or the run has no file upload. SKILL.md and the replies skill: attaching an approved reply's photos is an allowed action.

### Checked (Nov 25, the owner's test chat, nothing sent)
- The posting chain: a photo stored in a scratch page's asset store, saved with the Artifact tool's read, put into Messenger's attach input ("Attach a file up to 25 MB") with Chrome's file upload; Messenger showed one preview, and the helper's way of removing it (a click on "Remove attachment") left the box empty.

### Tests
- Sim `F36: post with photos`: the mock Messenger has an attach input with "Remove attachment" previews; post waits at `attach` until both photos show and sends them with the text; a photo alone; photos that never show are refused with nothing sent.
- Page: two photos attached, one removed, the other stored and listed in `photos`; Queue with nothing says so; a photo alone queues with empty text. `test_tools`: open-message.md queues `photos:[]` like the page.

### Backlog
- F36 done. L1: the first real photo reply, and whether scheduled runs have file upload.

## [1.45.0] - 2026-11-25
**Undo or change a reaction from the page** (BACKLOG F38, split from F37; the owner picked C on the board: the picker toggles, like Messenger; the "show your reaction" question was left blank, so the recommendation stands: yes). MINOR. Page **`PAGE_VERSION` 5.1** (from 5.0); helper **2.8** (from 2.7).

### Added
- **Your reaction shows under the message** as "👍 You" once it's in Messenger, "👍 queued" before, and "removing 👍" while a removal waits. The page knows the reactions sent from it; one made in Messenger itself isn't known.
- **The React picker toggles.** It highlights your reaction (also one typed under "Other emoji"). Tap it again to take it away; tap another to change it (Messenger keeps one per person). A reaction still queued is just cancelled on the page; one already in Messenger gets an outbox row with `remove:true`.
- **The helper removes a reaction.** `react{…, remove:true}` clicks your reaction again in Messenger's menu, which is how Messenger removes one, and waits for the message's reactions label to drop it. When your reaction there isn't that emoji (changed in Messenger meanwhile), it clicks nothing (`already`). Messenger marks your reaction only among the menu's own emoji, so one picked under "Show more emojis" can't be removed this way: the helper says so (`not-in-menu`) and the report asks you to remove it in Messenger. `outbox.md` › Reactions covers removal rows.

### Tests
- Sim `F37: react` goes on: removing 🙏 (a picker emoji, not in the menu) is refused with nothing clicked; remove:true takes 💙 off (the label back to the other person's ❤️ alone); removing again clicks nothing.
- Page: picking 🔥 while 👍 is queued cancels the 👍; a sent 👍 shows "👍 You"; the picker highlights it and tapping it queues the removal ("removing 👍"); picking 😂 then cancels the removal and queues 😂; tapping the queued 😂 cancels it and queues the 👍's removal. `test_tools`: the page now has 5 outbox writes (the picker's cancel).

### Backlog
- F38 done. F36 (photos in replies) went back to the owner: option B would cost 50,000–100,000 tokens per photo per post (the photo's bytes would pass through Claude), not "the same as A" as the board said; the helper can't fetch the page's stored photo itself (tested: the page's files answer only inside the page). A is now recommended. L1: the first removal from the page.

## [1.44.0] - 2026-11-25
**Tag people in replies, and react from the page** (BACKLOG F35 and F37, the owner's requests of Nov 24, decided on the board: real mentions, posters only, a plain "@Name" when Messenger doesn't offer the person; reactions through the outbox, any emoji, following "replies post automatically"). MINOR: new page features and new posting steps. Page **`PAGE_VERSION` 5.0** (from 4.9); helper **2.7** (from 2.6).

### Added
- **"@" in a reply suggests people.** Typing "@" and letters in a reply on the page lists the chat's posters ("Fullname (Nickname)", newest first). Click one, or use the arrows and Enter or Tab, and the reply gets "@Full Name". The queued row lists them in `mentions`.
- **Real Messenger mentions.** Helper 2.7's `post` takes `mentions`: for each "@Name" it types "@" and the name, checks that Messenger's mention list highlights exactly that person (moving down to them if needed), and presses Tab, which makes a real mention. A name the list doesn't offer goes out as plain text, and the result lists it in `missed`; the report names it and says what differs. If the list is still open before Enter (it would pick a name), the helper clears the box and sends nothing (`mention-list-open`). `outbox.md`'s manual calls type mentions as plain text, and the report says so.
- **React from the page.** Each message has React next to Reply here: 👍 ❤️ 😂 😮 😢 🙏, or any one emoji typed in "Other emoji". It queues an outbox row `{kind:"react", emoji}`, shows "👍 queued" on the message, and appears under "Your replies and reactions" with Cancel.
- **The helper adds reactions.** New `react{mid,emoji,search,approved:true}`: it finds the message, opens "React with an emoji", and picks the emoji there, else under "Show more emojis" (its grid, else its search box with `search`). If your reaction is already that emoji, it clicks nothing (another click would remove it). It then checks the message's reactions label shows it. `outbox.md` › Reactions covers approval (as replies), settling (`sent`, `unconfirmed`, `failed`), and an older helper (the row waits).
- SKILL.md and the replies skill: a reaction needs the same approval as a reply, and React is an allowed click for an approved one.

### Fixed
- **The hover toolbar covered a "↩ replying to" line.** On a message with that line (F23), the toolbar sat at the row's top right, over the line, and took its clicks where the line ran under it; React made the toolbar wider, and CI's fonts showed it (the F23 click test failed there). The toolbar now sits on the name line under it.

### Checked in the owner's test chat (Nov 25, nothing sent; the owner OK'd the reaction test on the board)
- Mentions: "@" and a full name narrow Messenger's list to that person; a scripted Tab inserts the mention as "@Full Name" with no space after; a scripted ArrowDown moves the pick; a name with no match closes the list; the helper's select-all and Backspace clears a mention.
- Reactions: the helper's clicks on the menu's 👍 added it (the label went from 1 to 2 reactions) and removed it again; "Show more emojis" opens a picker whose search box takes typed text ("fire" lists 🔥 first).

### Tests
- Sim: the mock Messenger has a mention list (Lexical, with a mention node drawn as Messenger does) and a reactions menu with a picker and a search box. `F35: post tags people` (two mentions, one reached with ArrowDown; a miss sent as plain text; an open list refused). `F37: react` (needs approval; the menu; already yours; search, replacing yours; the picker grid; an emoji Messenger doesn't have).
- Page: "@" suggestions narrow, Enter writes "@Full Name " and the row has `mentions`; React queues `{kind:"react"}`, shows "👍 queued", refuses text in "Other emoji", lists it on Summary, Cancel. The Tab-order test focuses a message's last action (React), and MIG4 compares Messages without the new React buttons. New F23 check: the hovered toolbar's top is below the "replying to" line (measured, so fonts don't matter).

### Backlog
- F35 and F37 done. L1: the first real mention and reaction on the owner's page.

## [1.43.0] - 2026-11-24
**Every chat gets its full names** (BACKLOG B60; the owner's comment on their page, Nov 24: "fill in everyone's names"). MINOR: refreshes of added chats now run their one-time name scan, and the helper reads names more carefully. Helper **2.6** (from 2.5); page **`PAGE_VERSION` 4.9** (from 4.8: only its embedded copy of the helper).

### Fixed
- **Added chats never got the one-time name scan.** SKILL.md step 8 checked only the first chat's `people/index`, so an added chat's `KEY_people/index` never got `scannedAt` and its older senders kept the names Messenger printed. `references/chats.md` › Refreshing an added chat now runs the check per chat (its own index, `chatUrl` and `lastI`), waiting for the next run when a scheduled run has reached its 15-minute limit. The owner's two added chats were scanned by hand on Nov 24 (one gained 5 full names; the other had them all).
- **An emoji could be read as a full name.** An emoji-only message draws its emoji as an avatar-sized image at the left edge, and the helper took the first image of that size as the sender's avatar, so a scan returned pairs like "Ana = 🤣" (four in the owner's chats, skipped by hand). Helper 2.6 takes the first such image whose alt text has a letter in it, for captures (`fn`) and the name scan alike; `references/people.md` also skips any pair whose full name has no letter, for older helpers.
- SKILL.md's naming note still described the old rule; it now says "Full Name (nickname)" (v1.42.0's change).

### Tests
- Sim `A: an emoji is not a name`: the mock (new `mock_emojiav`) draws an emoji image before one message's avatar; the scan returns no pair without a letter (it returned "Ana=🤣" with the old avatar reader). `test_tools`: the per-chat scan rule, the letter rule and the naming note.

### Backlog
- New: F38 undo a reaction (split from F37), with mockups on the decision board. F35–F37: the results of the no-send tests in the owner's test chat.

## [1.42.0] - 2026-11-24
**Full names on the page** (BACKLOG B59; the owner's comment on their page, Nov 24: "who is this david? Why do you give me only a first name when it's vague?"). MINOR: how people are named changes everywhere. Page **`PAGE_VERSION` 4.8** (from 4.7); helper unchanged (2.5). `SKILL.md` unchanged.

### Changed
- **Names, the owner's choice: "Fullname (Nickname)".** Wherever a full name is known (read from the sender's avatar, or matched through `people/index`), the page shows it: "Ana Alvarez", or "Cy Chen (Captain Cy)" when Messenger showed a nickname. Before, it showed the first name alone unless two people shared it, and a nickname as "nickname (first name)". A sender with no captured full name still shows as Messenger showed them.
- **"Replying to …" names follow the same rule** (message meta lines, the "↪" in threads, a reply whose original isn't stored), matched through the people the page knows.
- Ask's message lines name senders the same way, and its format note says so.

### Tests
- Page: senders read "Ana Alvarez", "Ben Brooks", "You", "Ben Ortiz", "Cy Chen (Captain Cy)" (`pipeline`), "Taylor Moss (Cy)" for a nickname (`names`), claims and every Stats list name people the same way (`claims`, `stats`: only the expected strings changed).

### Backlog
- New: F35 tag people in replies, F36 photos in replies, F37 reactions (the owner's requests, Nov 24), each with its options, limits and questions on the decision board.

## [1.41.0] - 2026-11-24
**Sent replies leave Your replies** (BACKLOG B58; the owner's report, Nov 24). MINOR: the page shows less. Page **`PAGE_VERSION` 4.7** (from 4.6); helper unchanged (2.5). `SKILL.md` unchanged.

### Changed
- **Your replies** lists only replies that still need something: queued, sending, failed or not confirmed. A reply leaves the list once it's sent (it shows in Messages as your own message), instead of staying for a day as a full card under "Sent in the last day." With nothing waiting, the section isn't shown.
- **Reply cards are compact:** less padding and spacing, a smaller "to … · replying to …" line, and Cancel this reply (or Dismiss) on that line, so a reply takes a few lines instead of a card's worth of space.

### Tests
- Page (`robustness`): a reply sent an hour ago isn't listed (nor "Sent in the last day"), the unconfirmed and sending ones still are, and the reply cards have the compact padding.

## [1.40.0] - 2026-11-24
**Add a chat asks for days, not messages** (BACKLOG F34; the owner's request, Nov 23). MINOR: Add a chat's history choice changed, and a first refresh of an added chat now reads back a number of days. Page **`PAGE_VERSION` 4.6** (from 4.5); helper **2.5** (from 2.4). `SKILL.md` unchanged.

### Changed
- **Settings › Add a chat:** "How far back to read first" offers The last day (the default), The last 3 days, The last week, The last 2 weeks and The last month, and writes `chats.<key>.days`, in place of a message count (`start`: 300, 1,000 or 3,000). Entries written before keep their `start` and are read as before.
- **Helper 2.5:** a first scan takes `first:{days:D}`: it stops at the newest message older than D days, read from Messenger's time labels (a message with no readable time is passed over), or at the top of the chat. A `count` given with it caps the scan, should no label read.
- **`catchup.py chats`** seeds an added chat's first refresh with `firstDays` from `days` and `firstCount` 5000 as that cap (`FIRST_DAYS_CAP`); an older entry's `start` seeds `firstCount` as before. `references/first-run.md` scans with `first:{days:D,count:N}` when `firstDays` is set, injecting the current helper over 2.4 or older; `references/chats.md` and `references/database.md` name the new fields. Setup's and replies' copies synced.

### Fixed
- The note after adding a chat said to ask Claude to refresh it, though a scheduled run now gives a new chat its first refresh (v1.38.0). It now says what the chat's row says: the next scheduled run, or, with no schedule, ask Claude.

### Tests
- Sim `F34`: on the mock (noon today), `first:{days:1}` stops at the last message labelled Yesterday and reads the 95 after it; `{days:1,count:50}` stops at 50.
- Page (`multiChat`): Add a chat's options and default, the entry it writes (`days`, no `start`), and the note after adding.
- `test_catchup`: a pending chat with `days` gets `firstDays` and the cap in its seed; one with `start` gets no `firstDays`.

### Backlog
- F34 removed: history in days shipped here; adding a chat by name with suggestions dropped at the owner's call (Nov 24: links stay, a search per check would cost tokens). L1: the stage B checks seen on the owner's page removed; a live check of a first refresh by days added.

## [1.39.0] - 2026-11-23
**The chats' order and How often per chat** (BACKLOG F1, stage B leftovers; the owner's answers q6 and q10). MINOR: new Settings controls, and scheduled runs now skip chats that aren't due. Page **`PAGE_VERSION` 4.5** (from 4.4); helper unchanged (2.4). `SKILL.md` unchanged.

### Added
- **Order (q6), Settings › Your chats:** each chat after the first has **Move up** and **Move down** buttons (plain buttons, so they work by mouse, keyboard and touch; each named for screen readers, e.g. "Move up: Book Club"), and on desktop a drag handle (⠿, a fine pointer only) to drag a row onto another's place. Either writes `order` 1, 2, … for every chat it moves, in one `meta/chat` update (the whole order each time, so two chats never share a number), applies it on the page at once (a second press before the write lands moves from the new order), and keeps keyboard focus on the button pressed (on its pair once it reaches the end; a Settings rebuild keeps focus on any button with an id). Hidden and deleted chats aren't moved and get no `order`; pending ones are. A chat without a whole-number `order` comes last, on the page and in `run-plan` alike. The first chat always comes first, and Settings says how a run orders the rest: "Trail Crew always refreshes first. Use Move up and Move down to set the order of the others. A run starts with any chat the last one didn't reach, and a new chat's first refresh comes after the rest."
- **How often (q10), Settings › Your chats** (only with several chats): a page default, "How often scheduled runs refresh each chat" (`meta/chat.chatEvery`, minutes), and on each chat but the first "How often scheduled runs refresh this chat" (`chats.<key>.every`; null: "Same as all chats (…)", 0: every run). Choices: Every scheduled run, Every 2 hours, Every 4 hours, Once a day; another value reads as the schedule says it (60: "Hourly"). Under the default: "A refresh you ask for (“refresh my catch-up”) always refreshes every chat." The first chat is refreshed at every scheduled run (its refresh writes `meta/chat`'s `lastRefresh` and `versions`); its row says "Scheduled runs always refresh this chat: it's the first chat." An active chat on a slower setting says so on its line, e.g. "Scheduled runs refresh it every 4 hours. Next refresh about 12:45 PM." (the later of when it's due and the schedule's next run; shown only while the schedule is healthy, no misses and its next run ahead, and inside its hours; the minute timer drops a time that has passed). A changed choice updates the lines and each "Same as all chats (…)" at once, even while the select keeps focus.
- **`catchup.py run-plan … --scheduled`** skips a chat (never the first) whose last run started less than its interval ago, less 15 minutes (`EVERY_SLACK`: each chain run starts 3 minutes early, so a 4-hour chat is due at the hourly run 228 minutes later), and lists it in `later`. Pending chats never wait. Without `--scheduled` (a run the user asks for) every chat is refreshed, as before. With nothing due, `status` is `{state:"done",finishedAt,added:0,due:0}`, which the run writes so the page shows it ran ("Last scheduled run: no chat was due.").
- **`refresh/skipped.last`** `{"<key>": ISO}`: the start of the run that last refreshed each chat, written by the run's end with the rest of `refresh/skipped` (no extra reads or writes); a single "Refresh <name>" merges its own start in with an `update`. New **`--failed=K,K`**: chats in `--done` that failed aren't recorded, so the next run tries them. Measured from run starts, not from the per-chat `lastRefresh` (a display time without a year, in a separate document per chat), so an hourly chain doesn't drift past an interval.
- `references/chats.md` (Order and How often; Refresh <name> records its start; A run over every chat: `later`, `--failed`, `last`, the nothing-due status) and `references/database.md` (`chatEvery`, `every`, `order`, `refresh/skipped.last` and, beside it, the nothing-due status) updated (`references/scheduling.md` already sends a scheduled run over several chats there; it is unchanged, at its size cap); setup's and replies' copies synced.

### Tests
- `TestRunPlan`: an hourly chain (57 minutes apart) over 9 runs refreshes a 2-hour chat every other run, a 4-hour chat every fourth and the first chat (even set to once a day) every run; chats not due go in `later`; nothing due (the first chat paused) writes the done status with `due:0`, nothing live writes none; a run the user asked for refreshes every chat and records them; a pending chat and a chat never recorded are due; a failed chat isn't recorded; a single chat refresh's record counts; the record keeps other chats and drops deleted ones (a stopping failure too); values it can't read mean every run; a chat without an order comes last; a reorder is the next run's order; the CLI takes `--failed`; the references say all this. Earlier cases compare `refresh/skipped` without `last`.
- Page (`multiChat3`): the first chat has no Move buttons, handle or How often, and its row says why; Settings' order note; the buttons' names and ends; Move down writes the whole order in one update, focus stays, "Order saved."; Move up by Enter and Space pressed at once ends with one order per chat; dragging a row by mouse writes the same; the rows, the title's chat list and All chats follow; a hidden chat gets no buttons and no `order`, and a chat without one comes last; How often's options and labels (60 reads "Hourly"), a chat's choice writing `every` (240, null, 0) and updating its line at once, the default writing `chatEvery` and each "Same as all chats (…)" at once, kept on reopening; each chat's line with its How often and next refresh on Playwright's clock, left out outside the schedule's hours, with missed runs, and once the minute timer finds it passed; the status line for a run with no chat due; a one-chat page shows neither control.

### Backlog
- F1: the stage B leftovers removed (shipped here); F1 is left with stage C. L1: live checks for order and How often (a chat set to every 4 hours skipped by the hourly runs in between; a reorder reflected in the next run's order; "Next refresh about …" against the real refresh; Settings on claude.ai at phone width).

## [1.38.1] - 2026-11-23
**Only scheduled runs stop at 15 minutes** (BACKLOG F1, stage B). PATCH: v1.38.0 applied the run limit to every run over all chats, including "refresh my catch-up"; the owner's decided answer was that only scheduled runs stop at 15 minutes, and a run the user asks for refreshes every chat to the end. Page and helper unchanged (`PAGE_VERSION` 4.4, helper 2.4). `SKILL.md` unchanged.

### Fixed
- **`catchup.py run-plan … [--scheduled]`:** the 15-minute limit applies only with `--scheduled`. Without it, the next chat starts whenever one is left, and the run's end writes `refresh/skipped` `[]`, unless a failure that stops the run (`--stop`) leaves chats unreached.
- **`references/chats.md` › A run over every chat:** a scheduled run passes `--scheduled` to every `run-plan`; a run the user asked for never does, refreshes every chat to the end and writes `refresh/skipped` `[]` at its end unless a stopping failure leaves chats unreached. The report's "Not reached (15-minute limit)" line is a scheduled run's. `references/scheduling.md` (A scheduled run › Several chats) and `references/database.md` (`refresh/skipped.why`) say the same; setup's and replies' copies synced.

### Tests
- `TestRunPlan`: a run the user asked for past 15 minutes still starts the next chat and reaches every chat, while the same run scheduled stops at the limit as before; a stopping failure still records the chats not reached in an asked-for run; the CLI takes `--scheduled`; the references say only a scheduled run has the limit. The earlier time-limit cases now run as scheduled runs.

### Backlog
- F1: the chats' order dragged in Settings and "How often" per chat (a default with a per-chat override) are queued to build next, as stage B leftovers (the owner asked for both); stage B's note now names `refresh/skipped`. L1: the leftover-originals check removed (verified on the owner's page on Nov 22, see R20); stage A's end-to-end add (SET4, SET13) removed, checked on Nov 23 with the owner's test chat.

## [1.38.0] - 2026-11-23
**One schedule refreshes every chat** (BACKLOG F1, stage B), **plus fixes to the several-chats page** (B56 in part, B57). MINOR: scheduled runs and "refresh my catch-up" now cover added chats, with new procedure in `references/chats.md` and new page wording. Page **`PAGE_VERSION` 4.4** (from 4.3); helper unchanged (2.4). `SKILL.md` unchanged.

### Added
- **A run over every chat** (`references/chats.md`): a scheduled run, and "refresh my catch-up", refresh every `active` chat one after another under the one `refresh/status` lock. The first chat goes first, then the chats the last run didn't reach (in the order they were left), then the other active chats by `order`, then each `pending` chat's first refresh. Paused, hidden and deleted chats are skipped. One after another, not in parallel: one Messenger tab, one clipboard, one paste at a time. "Refresh <name>" still refreshes that chat alone.
- **A 15-minute limit per run.** Before each next chat the run checks the time. From 15 minutes on it starts no new chat; a chat already started always finishes. Chats after the first skip Before each run's lock check, because the run holds the lock and renews `startedAt` at each chat.
- **`refresh/skipped` `{keys, why, at, run}`:** the chats a run didn't reach, in the order left, with `why` `"time"` (the limit) or `"stopped"` (a failure that stopped the run: Chrome, `selfcheck`, the lock lost). `[]` when the run reached every chat. Only a run's end writes it, so the lock's own writes never lose it (a refresh's step 1, a reply run, an error). The next run takes those chats right after the first chat, round robin, so none is left out for long.
- **`catchup.py run-plan META.json SKIPPED.json [--done=K,K] [--started=ISO] [--stop]`** works out the order, the next chat (with its `--chat` argument and whether it's pending), the time check, the `refresh/status` write for each point (step 1's lock, the lock renewed for the next chat, the run's end, or `error` with `--stop`) and, at the end, the `refresh/skipped` write. A `--started` time without a zone is read as UTC.
- **One report per run:** each chat refreshed named in its first bullet, chats with nothing new on one line, failures with why, and "Not reached (15-minute limit): <chat>. The next run starts with it." A chat that fails is reported and the run goes on to the next one.
- `references/scheduling.md` (setup's copy synced) points a scheduled run over several chats to `chats.md` and notes the lock renewal in Overlap. `references/database.md` (copies synced) documents `refresh/skipped`.

### Changed
- **Page wording** (All chats cards and Settings rows; lines update in place, so a change never rebuilds Settings while someone types):
  - An added chat's line no longer says "Not in scheduled refreshes yet (only <first chat> is). To refresh it, ask Claude to “refresh <chat>”." It shows "Last refreshed …" like the first chat.
  - A pending chat, while a schedule is on (a chain or recurring task, not a stopped chain): "Waiting for its first refresh. Ask Claude to “refresh <chat>”." becomes "Gets its first refresh at the next scheduled run (or ask Claude to “refresh <chat>”)." With no schedule, refreshes only on request, an unknown mode or a stopped chain: "Waiting for its first refresh. Ask Claude to “refresh <chat>” (or “refresh my catch-up” for every chat)." The phrase stays "refresh my catch-up" whichever chat is open. A chat that couldn't be added keeps its reason, followed by "The next scheduled run tries again (…)" or "To try again, ask Claude …".
  - The pending chat's own header: "No messages stored yet. Ask Claude in chat to refresh <chat>; the first run loads your starting stretch of history." becomes "No messages stored yet. " followed by the same sentence as its card.
  - A chat in `refresh/skipped` adds: "Not refreshed in the last run: it reached the 15-minute limit. The next run starts with this chat." (or "…: the run stopped early. …").
  - Add a chat's note: "…and Claude reads the chat the next time you ask it to refresh it (say “refresh” and the chat's name). It isn't in scheduled refreshes yet (only <first chat> is)." becomes "…the page saves it, and the next refresh, scheduled or asked for, reads it with your other chats. To read it sooner, ask Claude to “refresh” and the chat's name."

### Fixed
- **B56 (part):** a chat with no messages (a pending one) showed the counter strip (new messages, people, mentions, open questions) of the chat shown before. `renderHeader` returned before clearing `#strip`; it now clears it.
- **B57:** All chats card titles didn't line up. A card with an Open link had its title centred, and a pending card (no Open) had it at the far right, because the head spread its items apart. Every title now sits right after its tag, and Open goes to the far end.

### Tests
- **Python `TestRunPlan`** (14 cases, simulating whole runs on a fake clock, `catchup.NOW`):
  - the order: first chat, skipped ones in the order left, then `order`, pending last
  - a whole run clearing `refresh/skipped`, and the lock renewed between chats
  - a pending chat's first refresh after the active ones
  - the limit letting the current chat finish, then recording the rest (exactly 15 minutes counts as over)
  - four runs in a row taking turns, round robin, with the first chat always first
  - a stopping failure recording every chat not reached (the first included when none finished)
  - edge cases: skipped chats paused or removed since, a paused first chat, a page without `chats`, `--started` required after the first call, a start without a zone read as UTC
  - the references: `refresh/skipped`, `--stop`, and chats after the first skipping the lock check

  All 14 failed before the fixes.
- **Page `multiChat2`:**
  - the skipped note on that chat's All chats card and Settings row only, following `refresh/skipped` whatever `refresh/status` says
  - a half-typed Add a chat link surviving a status change while the notes update in place
  - Add a chat's note
  - the pending line for a live chain, a stopped chain, no schedule, manual, an unknown mode and a recurring task, with an added chat open
  - B57's title positions (the gap from tag to title on every card, pending included)
  - B56's empty strip, and the pending chat's header
- **Page `multiChat`:** SET4 (a page with no schedule) gets the manual-mode line. B54's check now asserts the old "Not in scheduled refreshes yet" sentence is gone.

  All of these failed before the fixes.
- **Backlog:**
  - F1's stage B is done, so F1 has stage C left. Its entry lists what stage B's simplest design didn't build (the dragged order, "How often" per chat, per-chat status, packing for every chat) in case the owner wants them.
  - Stage B's live checks moved to L1.
  - B57 removed. B56 trimmed to the first-load view and the picker total.
  - R18 notes that one slow chat in a run can still pass 20 minutes.

## [1.37.0] - 2026-11-23
**Reply checks can be scheduled** (BACKLOG F30, option C step 2). MINOR: a new request users and Claude can notice ("schedule reply checks"), and SKILL.md procedure changes. No page or helper change (`PAGE_VERSION` 4.3, helper unchanged).

### Added
- **"Schedule reply checks"** (or "check replies every 10 minutes"; "change reply checks to every 15 minutes", "stop reply checks"): setup arms a recurring task tied to this computer (posting needs the user's Chrome) that runs `messenger-catchup:reply-check` on the page. Its cron carries both the interval and the hours, so a check reads no schedule settings: every 10 minutes, 5 AM–10 PM is `*/10 5-21 * * *` in the user's time zone. Hours default to the refresh schedule's. Its prompt is `Scheduled reply check (recurring <armId>): use the messenger-catchup:reply-check skill on the page <page url>.` As with a recurring refresh task, it's kept only if the tool's result confirms the tie to the computer, and with no suitable tool Claude says so and changes nothing. New `references/scheduling.md` › Reply checks (setup's copy synced).
- **`meta/chat.replyCheck`** `{every, hours, tz, armId}` stores the choice (`references/database.md`, copies synced). Changing arms a new task with a new `armId`, then disables the old one by its `armId`; stopping disables it and sets `replyCheck:null`.

### Changed
- **A reply check covers every active chat** (the owner: "check each chat"). It reads `meta/chat`, then one `queued` row (`limit` 1) from each chat whose `state` is `active`: the first chat's `outbox` and each added chat's `KEY_outbox`; paused, hidden, deleted and pending chats are skipped, and a page without `chats` is one chat. So a check costs 1 read plus one per active chat (2 on a one-chat page, where it was 1). With rows in some chats it hands only those chats to replies (`replies/SKILL.md` › Several chats: "From a reply check, do only the chats it found a queued row in."), which already posts each in its own chat's thread and follows that chat's own `auto`. `references/chats.md` says so too.
- **A scheduled reply check never asks anything.** `reply-check/SKILL.md`: a message starting "Scheduled reply check" does the same reads. `replies/SKILL.md` step 2: from a scheduled check with auto-posting off, it lists the waiting replies, says "send replies" asks for the yes, and stops.
- **A "Scheduled reply check" message is never taken for a scheduled refresh** (its prompt names the page, which `references/scheduling.md` › A scheduled run would otherwise count). The refresh skill routes it to reply-check; its own wording is trimmed a little to stay under the 20 KB cap.
- **Routing:** setup's description and "Which part to follow" take the scheduling phrases; reply-check's description sends them to setup ("check replies every 10 minutes" starts like "check replies"). README names the phrase.
- Tests: `test_tools.py` TestScheduling (the Reply checks section: tool and device requirement, the cron form and the 10-minute example, the prompt, the tie check, change before disable, stop, no token read; `replyCheck` in database.md; the scheduled-run exclusion; setup's routing) and TestReplyCheck (routing with the setup redirect; a scheduled check asks nothing; the per-chat reads, the honest cost wording and replies doing only the chats handed over). Sim `S: reply check` follows the SKILL.md's reads: two new cases with several chats (an added chat's queued row handed over for that chat only, paused, pending, hidden and deleted chats never read; nothing queued in an active chat: one line). `scheduling.md`'s size cap goes from 10,500 to 12,500 bytes (about 500 more tokens per scheduled refresh).
- Tests: page K8 failed in this PR's CI ("after the backoff the day packs"): it slept a real 1.5 s backoff and waited 5 s for the retry, which a loaded runner missed. Tests that wait out a page timer now move Playwright's clock instead: K8 and V15 (packing's next try after an error: the backoff is set to a minute and `packRetry` moves the clock to the scheduled try, and K8 waits for the error to clear, not the first part listed), K10 (the 1 s lease packing leaves: waits for the loop to stop, then moves the clock 1 s, not a real 1.5 s sleep) and photos2 "review 1" (a block write's retry, a real 900 ms that a busy runner could fire before tab B took the lease, is now a minute moved on after the steal). Each passed 3 times in a row and with three copies at once under CPU load.
- **Backlog:** F30 updated: left are arming it on the owner's account and checking it, and the later item to change the interval and hours from the page. Added B57 (P3: All chats' card titles don't line up after their tag).

## [1.36.0] - 2026-11-23
**No false "older copy of the skill" notice when a refresh writes an ISO `lastRefresh`** (BACKLOG B54), **and clearer wording in Settings › Your chats.** MINOR: users see the new Settings wording (meaning and controls unchanged), with a fix found on the owner's page. Page **`PAGE_VERSION` 4.3** (from 4.2); helper unchanged (2.4).

### Fixed
- **The page reads `lastRefresh` and `versions.refresh` in either form.** Two scheduled refreshes on v1.35.1 wrote `meta/chat.lastRefresh` as an ISO time ("2026-11-23T17:04:30Z") while `versions.refresh` was "Mon Nov 23, 9:00 AM", so the page said the last refresh ran an older copy of the skill and showed the raw ISO time as "Last refreshed". An ISO time is now read as the display form in `meta/chat.tz` (else the browser's zone) and compared as before (the weekday ignored, 45 minutes counts as the same run); every "Last refreshed" (the refresh line, the catch-up window, each All chats card and each chat's row in Settings; an added chat without its own `tz` uses the first chat's) shows it as "Mon Nov 23, 9:04 AM". A mismatch over 45 minutes still shows the notice.
- **Skill side, so the format doesn't slip:** `catchup.py versions TZ` (with `meta/chat.tz`) prints the ready-made `{"lastRefresh": "Mon Nov 23, 9:04 AM", "versions": {"page", "helper", "refresh"}}`, `refresh` the same string as `lastRefresh`; without `TZ` it prints `{page, helper}` as before. `references/database.md` states `lastRefresh`'s format (in `tz`, "Fri Nov 20, 9:04 AM", never ISO), that `versions.refresh` is exactly the same string, and that `page` and `helper` are what the skill ships (from `catchup.py versions`), not the helper a Chrome ran (that goes under `browsers`); it says to start from `catchup.py versions TZ` and never type these by hand. `SKILL.md` step 7 points there (trimmed elsewhere in step 7 to stay under 20 KB).
- **An added chat's line no longer runs the first chat's name into the sentence.** "Scheduled runs refresh only <first chat> for now: ask Claude to “refresh <chat>”." now reads "Not in scheduled refreshes yet (only <first chat> is). To refresh it, ask Claude to “refresh <chat>”." (All chats cards and Settings rows), and Add a chat's note ends "It isn't in scheduled refreshes yet (only <first chat> is)."
- Tests: page `multiChat2` B54: with the first chat's `lastRefresh` ISO and an added chat's ISO too, its All chats card and Settings row both show "Last refreshed Mon Nov 23, 9:04 AM." (8:34 AM for the added chat) and no ISO; the added chat's line has the new sentence; the Settings wording below, each reply option keeping its value. All four checks failed on page 4.2. Page `notices` U27: an ISO `lastRefresh` 4 minutes after a display `versions.refresh` shows no notice and "Last refreshed Mon Nov 23, 9:04 AM"; the same in `America/New_York` shows 12:04 PM; an ISO `versions.refresh` with a display `lastRefresh`, and both ISO 25 minutes apart, show nothing; an ISO `lastRefresh` over an hour after `versions.refresh` still shows the notice. Five of the six failed on page 4.2 (the mismatch passed, as it should). Python `TestVersionsCmd`: `versions TZ` prints `lastRefresh` in the display form with `versions.refresh` equal to it, and leaves the module's zone alone.

### Changed
- **Settings › Your chats wording** (the owner found it confusing; stored values unchanged):
  - "Replies you queue go out on their own (the page default; each chat can differ)" → "Send queued replies automatically (all chats, unless a chat below says otherwise)"; its saved note "Replies you queue now go out on their own, except in chats set otherwise." → "Queued replies now send automatically, except in chats set otherwise."
  - "Tag (up to 8 letters, shown in citations)" → "Short tag (up to 8 letters), shown beside this chat's messages and citations".
  - "Replies queued in this chat" → "Queued replies in this chat"; its options "Use the page default (send on their own / wait for my yes)" → "Same as all chats (send automatically / wait for my OK)", "Send on their own" → "Send automatically", "Wait for my yes in chat" → "Wait for my OK".
  - "Pause" → "Pause this chat", with a note under it: "Pausing stops refreshes of this chat until you resume it. Its messages stay on the page."
- **Tests and docs:** the second mock added chat is renamed "Book Club" (key `book`, tag "Book") in the page and Python tests, `references/chats.md` and the 1.35.0 entry below; the page tests' pending and deleted chats that were called Book Club and Book Swap are now Chess Club and Chess Swap (`chess`, "Chess").
- **Backlog:** B54 removed (this release; whether the next scheduled runs repeat the slip is moot now the page reads either form). Added B53 (P2: a first scan with a count can stop at a false "top of chat" and store a short history as the whole chat), B55 (P3: Chrome names swap when the extension reconnects, so helper notices can name the wrong Chrome) and B56 (P3: several-chats page oddities). F34 adds history chosen in days rather than messages. F30 records the measurement (about 16 s and 0.2% of a 5-hour session per empty reply check), the owner's choice (every 10 minutes, 5 AM–10 PM) and a later page-set interval to design.

## [1.35.1] - 2026-11-23
**Scheduled refreshes work again with an older helper once a chat is added; the injected helper takes over from an older installed one; the helper update notice shows again.** PATCH: three fixes, found on the owner's setup (two Chromes still on helper 2.1). Page **`PAGE_VERSION` 4.2** (from 4.1); helper **2.4** (from 2.3).

### Fixed
- **The first chat takes a capture that doesn't name its chat again.** v1.35.0 refused any capture without `thread` (helper 2.2 or older) once the page listed a second chat, a pending one included, so adding a chat made every scheduled refresh of the first chat fail for anyone whose helper hadn't updated yet. Now such a capture goes into the first chat, as before several chats, and only an added chat refuses it ("… Camera Club is an added chat. Nothing saved. Update the helper, then capture again."). On a page with added chats, the first chat takes it only when its scan stopped at one of the first chat's stored messages (`anchor` in `meta/chat.anchorMids`), so a capture an older helper read from an added chat can't land there ("… it doesn't continue from Trail Crew's saved messages …"); a page with one chat takes it as before. A capture that names another chat is still refused.
- **An injected helper takes over from an older installed one** (helper 2.4). `references/chats.md` said to inject the current helper when the installed one is too old for an added chat, but every helper left at once when it found another copy on the page, so the installed one kept answering. A copy now gives way only to one as new or newer: an older copy already there is replaced (the bridge answers from the newer copy, which also sets `data-mc-helper` and `window.__mcHelper` to its version; the older copy's bridge listener is stopped before it runs), and a copy as new or newer keeps the page. The bridge now listens on `window` while capturing, so a later, newer copy can take over from 2.4 the same way. A copy gives way only when `data-mc-helper` holds a newer version: an attribute removed or rewritten by anything else doesn't silence it. Jump links: an older copy's own `hashchange` listener can't be stopped (Chrome runs a window's listeners in the order they were added); `window.__mcJumping` lets only the first copy jump when both run in the page's world, and from 2.4 a jump in progress is also marked on `<html>` (`data-mc-jumping`), so copies in different worlds don't jump twice and `post` waits for it (a 2.1 copy doesn't read the mark).
- **The page's helper notices (D, E) fire again.** They compared each Chrome's helper with `meta/chat.versions.helper`, a value Claude writes; the owner's refreshes kept writing 2.1 while v1.35.0 shipped 2.3, so with every Chrome on 2.1 nothing looked behind. The page now carries the helper version it shipped with (`HELPER_VERSION`, written by `npm run sync` from `assets/helper.user.js`, so `npm test` fails if they differ) and compares with the higher of that and `versions.helper`; D (below 1.5: install once) and E (1.5 and later: updates itself; check for updates now) are otherwise as before, and each notice names the Chrome, says which version is current and links **Update helper** (the release's userscript; "press Install (or Update)", since a userscript manager's confirm page may say either). Skill side: `catchup.py versions` prints `{page, helper}` from the skill's own files (or exits saying the assets aren't beside it), and `references/database.md` › Versions says to copy both from it, never from memory or an earlier write.
- `references/chats.md`: an added chat needs helper 2.3 or later: with an older one, inject the current helper for that chat's steps and tell the user to update it; the first chat works with any helper. Never run `full` while an injected copy has taken over: its reload brings back the installed copy, which captures without `thread`; run the injected steps one at a time. `references/helper.md` › Injecting says the same; the refresh skill's `SKILL.md` (helper versions) and the replies skill's step 4 point there for an added chat with a helper below 2.3.
- Tests: page `multiChat2`: with the first chat and one pending chat (no `meta/chat-<key>` yet), a capture without `thread` imports into the first chat and the pending chat refuses one; the review finding 7 test now checks the new rule (refused in Camera Club, imported into the first chat). Sim `HP2`: a 2.1-style helper installed and 2.4 injected (2.4 alone answers the bridge, and runs `selfcheck`); 2.4 injected over 2.4 registers nothing and answers once; a newer copy injected over 2.4 answers alone; 2.4 injected under a newer copy stays out. Page `notices`: a stale `versions.helper` (2.1) with every Chrome on 2.1 shows E for the newest-used Chrome with the Update helper link (on v1.35.0's page: no notice); `versions` without `helper` now uses the page's own (U10); the other notice tests compare with the page's `HELPER_VERSION` instead of a fixed 2.0. Python: `TestVersionsCmd` (the command reads both files; database.md says to copy from it), `test_page_helper_version_follows_the_helper` (sync writes it), and `versions` in the documented-commands list. The import, take-over and notice checks failed on v1.35.0's page and helper. From the PR's review (each failed on the PR's previous head): page `multiChat2` review 1 (in the first chat, a capture without `thread` whose anchor is Camera Club's is refused; it had been imported); sim `HP2` (with `data-mc-helper` removed, garbled or older, 2.4 still answers; a jump marked on `<html>` by another copy isn't started again and `post` refuses with `jump-running`; a jump 2.4 starts is marked); Python `test_missing_assets_exit_with_a_message`.

### Changed
- **Backlog:** L1's day summaries check replaced by a "Day-summary backfill (F29)" bullet (the rest was checked on the owner's page on Nov 23: the final rewrite and the next day's summary; the backfill's cost estimate before it runs is still to do). R17 notes that the page's own `HELPER_VERSION` widens its gap: every page republish between a helper-bumping merge and its release asks for a helper `releases/latest` doesn't serve yet. R13 closed: its release 1 (day packs, previews, captions and photo search in v1.30.0, plus v1.31.3's leftover-originals fix) was verified on the owner's page on Nov 22 (1,194 files → 151, 149 MB → 111 MB, no photo lost); what's left of its decided option E + S is the new R20, archive pages before the 1 GB fills (P3), to start when a page passes about 600 MB or a few months before its estimated fill (the owner's page: May–October 2027). F34 added (P2): add a chat by name, with suggestions (type a name in Settings or tell Claude "add <name>", and pick from matching chats instead of pasting the link; the search runs through the helper or Claude in the Messenger tab, since the page can't read Messenger).

## [1.35.0] - 2026-11-22
**Several chats in one page, stage A** (BACKLOG F1, option A as the owner decided on Nov 22). MINOR: new page features and refresh procedure changes; a one-chat page and its documents are unchanged. Page **`PAGE_VERSION` 4.1** (from 4.0); helper **2.3** (from 2.1).

### Added
- **One page, several chats.** `meta/chat.chats` lists them, keyed by a short fixed key: `{<key>: {name, tag, color, order, state, home?, url?, thread?, start?, photos?, auto?, addedAt, reason?}}` (a map, so a page write to one chat never drops another's). The page's first chat (`home`) keeps every document where it is; an added chat gets its own collections named after its key (`cam_chunks`, `cam_summary`, `cam_daySummaries`, … `cam_outbox`), `meta/chat-cam` and `refresh/lastImport-cam`. Nothing is copied or renamed: the refresh's upgrade adds the one list to `meta/chat` (`catchup.py chats`), pinned, once; a page without it is read as one chat.
- **The title is the chat picker.** With two or more chats a fresh load opens on **All chats**: a card per chat with its new messages, its Needs you (each citation tagged, "Book #412", opening that chat's message), its queued replies and its status line, plus **Mark all caught up** (each chat's window, a refused write named). Picking a chat shows its own Summary, Ask, Messages, By day, Views and Stats, scoped to it; Needs you and Mark caught up are that chat's only. With one chat the page looks and opens as before; the picker offers Add a chat.
- **Settings ⚙ › Your chats**, all without Claude: add a chat (its Messenger link, refused unless it's a chat link not already on the page; name, tag, how much history, photos, replies), rename a tag (up to 8 characters, unique), pause and resume, remove (one confirm: "Delete its messages and photos", the default, showing what it frees, or "Keep it hidden"; a hidden chat can be brought back; the first chat can't be removed), and replies: the page default (`outboxAuto`) plus each chat's own setting. A viewer who can't write sees no controls. An added chat is read at its first refresh the owner asks for ("refresh Book Club").
- **Refresh skill:** `references/chats.md` (which chat a refresh is for, refreshing an added chat, a pending chat's first refresh, replies per chat); `catchup.py --chat=KEY` reads and writes only that chat's documents, a WORK belongs to one chat, and `catchup.py chats` prints the upgrade and each chat's names, its reply setting and a pending chat's seed. The replies skill posts each live chat's replies with the tab on that chat; setup points a second chat to the page.
- **Helper 2.3:** a capture names its chat (`thread`), and a scan whose tab shows another thread id after its reload ends `wrong-thread` without verifying or capturing (a reload that only changes the path, `/t/<id>` to `/e2ee/t/<id>`, or the query is the same chat). The page refuses a paste from another chat ("This capture is from Camera Club, not Book Club"), and on a page with several chats a capture that doesn't name its chat (helper 2.1 or older).
- **A pending chat opens** from the picker, saying it waits for its first refresh, so its first capture can be pasted into it. **Chats don't switch** while this tab imports, stores photos or packs (the picker says why), and a jump waiting for a message that never loaded is dropped when another chat opens. **Bring back** restores the state a chat was hidden from (a chat removed while pending comes back pending). **Deleting a chat** reads every photos block (not one listing), holds the import lease and waits while a refresh holds the run lock.
- **Approval names each chat's own setting in both skills' rules and steps** (its `auto` in `meta/chat.chats` when set, else `outboxAuto`), so a chat set to wait for a yes never posts on its own, one-chat pages included; `outbox.md` says the same. **Photo Cleanup** (`references/photos.md`) counts every chat's `KEY_photos` as in use: the chats share one store of files.
- **Storage across chats:** each import records its chat's share (`meta/chat.assetUsage.byChat`), and the 80% warning names the chat that uses most. A chat added with photos off stores none.
- Tests: page sections `multiChat` (61 checks) and `multiChat2` (the PR review's 10 findings, each failing before its fix), (`multiChat`: one chat as before and the same text as the last release, All chats, the picker, listeners per chat, Needs you and Mark caught up per chat and for all, citations and ids across chats, every write landing in the chat on screen, the paste guard, Settings end to end, deleting, storage, phone width, dark mode, a 13-chat list under 8 KiB), Python `TestChats` (manifests and inputs under the chat's names, a WORK or RUN of another chat refused, the first chat and an older skill untouched, the pinned upgrade and its retry, chat info and the seed, reply settings, keys and tags as the page makes them), sim `HP1` (thread ids, a redirect to `/e2ee/t/<id>` included; the test server serves the mock at `/mock/t/<id>`), Python `TestSeveralChatsRules` (approval and Cleanup texts). The stand-in runtime's `onSnapshot` now returns a working unsubscribe, and it has `user.can`; its `getPage` applies to every chat's photos collection.

### Changed
- **Scheduled runs still refresh only the first chat** (stage B brings one schedule across chats). The page says so on each added chat's status line, and an added chat's refresh phrase is "refresh <its name>".
- `SKILL.md`: a line naming `references/chats.md`; the approval rule names a chat's own setting; a Messenger tab on any of the page's chats is Claude's to move.
- `references/database.md` (and its copies): Several chats, `meta/chat.chats`, `assetUsage.byChat`.
- **Backlog:** F1 keeps stages B and C; L1 gains stage A's claude.ai and live checks; R13's estimate notes added chats.
- **From the check on claude.ai** (three chats on a scratch page; everything listed passed): All chats no longer tells you to "refresh <the chat you looked at last>" but uses the first chat's phrase (test: F1 check B); the per-chat reply selects update as soon as the page default is ticked (a focused checkbox no longer holds Settings back from redrawing); a long chat name cut short keeps the title's ▾. The last two are a focus rule and CSS, checked by eye on claude.ai rather than by a page test.


## [1.34.0] - 2026-11-22
**A reply check cheap enough to run every few minutes** (BACKLOG F30, option C step 1; the owner chose frequent checks and "measure first"). MINOR: a new skill. Page and helper unchanged (`PAGE_VERSION` 4.0, helper 2.1).

### Added
- **The `reply-check` skill** ("check replies", "reply check", or a message starting "Scheduled reply check"; `/messenger-catchup:reply-check`). Its `SKILL.md` is about 1 KB and names no other file. It finds the page (the URL in the message, the one the conversation uses, or `Artifact list` as the replies skill does), makes one `ArtifactData query outbox` for a `queued` row with `limit` 1, and with none says "No replies waiting." and stops: no other read, file, browser or schedule. With one, it hands over to `messenger-catchup:replies`, which checks approval and the run lock, posts and reports. Rows in `sending` don't count: the replies skill leaves them for the next refresh. Nothing schedules it yet: step 2 measures an empty check's cost on the owner's account and then sets its schedule with the owner.
- The refresh skill's "Which part to follow" sends "check replies" to the new skill (one short line: its `SKILL.md` is within 60 bytes of its 20 KB cap).
- Tests: `test_tools.TestReplyCheck` (under 1,500 bytes and no files of its own, its trigger phrases exactly "check replies", "reply check" and "Scheduled reply check" with no "send replies" or refresh in its description, the one query and its stop, the hand-over, the page found as the replies skill finds it); the shipped-file, ZIP, skill-name and stale-wording tests include it. Sim `S: reply check`: the query its file gives, run against the stand-in database: nothing queued (only `sending`, `sent` and `cancelled` rows) is one read and one line; a queued row goes to the replies skill's run, which posts it and releases the lock.

### Changed
- CLAUDE.md, README.md and docs/STATUS.md list four skills. BACKLOG F30 records step 1 and what step 2 decides with the owner.

## [1.32.0] - 2026-11-22
**Fuller day summaries, kept current by every refresh, with Copy for chat** (BACKLOG F29, decided on the owner's decision board as option A). MINOR: a new page feature and refresh procedure changes. Page **`PAGE_VERSION` 4.0** (from 3.9); helper unchanged (2.1).

### Added
- **One fuller summary per day** (`daySummaries/d<YYYY-MM-DD>`, one document per day): topic sections, each a heading with bullets citing that day's messages, then "Still open" (open questions, unanswered asks, pending deals). No length limit; `catchup.py` keeps only sanity checks (shared helpers for the per-day collections, `_per_day`, and for hashes, `_hash`) (a real day with stored messages, at least one section with a one-line heading and a bullet, each bullet one line citing at least one stored message of that day, the document within the build's byte cap).
- **Kept current by each refresh.** `catchup.py days WORK RUN` lists what's due (3 days at most per refresh, oldest first) and writes what to read to `RUN/out/days/<day>.txt`: an `UPDATE` of the day in progress (its summary so far plus only the messages after it; Claude writes the whole updated summary), a `NEW` one, or a `FINAL` rewrite of a day that has ended (all its messages, as one piece; `final` when a later day was already stored, and never written again). A day that ended in `meta/chat.tz` while the browser still dates messages with it (the chat's zone ahead of the browser's) gets them as updates, so none waits, and its final rewrite once a later day is stored; one that got nothing more is marked final as it is. With no summary yet (the first refresh after the update), the day that ended just before it gets its final summary too, unless an older digest covers it. A query of the newest summaries that may have missed a day asks for a larger one, recorded with the listing (`.limit`; reports too). The build spec's `daySummaries` goes through the manifest, pinned when step 5's query of the newest 5 summaries holds the day. Procedure: the refresh skill's new `references/day-summaries.md`; SKILL.md steps 5 and 6 point at it.
- **Clear words when Claude can't answer.** A declined consent (`not_granted`, the code sample.d.ts gives a decline) now says Claude access wasn't allowed on this page and how to allow it (the page's Permissions in the artifact's menu, then reload), in Ask, Views, automatic view updates and range summaries; every other error code of the contract has its own words, and a failure without a known code shows its code and message ("Something went wrong (…). Try again.") instead of a bare "Something went wrong", so it can be reported. An automatic update's failure keeps its message (`views/*` `autoErr.msg`). Checked on claude.ai: closing claude.ai's "Allow use of Claude" prompt rejects with `upstream_error`, not `not_granted`, so that code's message also says Claude may not be allowed on the page yet and how to allow it.
- **By day shows them:** each day's headings, bullets with every message number a citation that opens the message, and Still open; labelled "In progress · updated 9:04 AM" (with "so far" on the count), "Final · written Mon 1:10 AM", or "Day ended" while its final rewrite is still to come ("rewritten as one piece at a refresh that brings new messages"). The label follows midnight in the chat's time zone without a reload. The refresh runs (F27) fold under the summary. Days without a summary show their older digest.
- **Copy for chat** on each day's card: copies the day as chat-ready plain text (the day as a title, "(so far)" on the day in progress, each heading and its "• " bullets, Still open) without message numbers, and says "Copied.". Where claude.ai's viewer blocks the clipboard, it says so and shows the text selected in a box to copy by hand. No shared links.
- **The backfill of past days**, run only when the user asks (the owner wants to like a few days first). It lists the whole collection a page at a time (a list returns at most 1,000 documents), marked complete with `RUN/daySummaries/.all`, which every backfill command requires: `catchup.py days WORK RUN --backfill` (finished days without their final summary, newest first, 5 days and 2,000 messages a batch), `catchup.py day-summaries WORK RUN SPEC` (backs up what it replaces in `RUN/out/backup/`), the run lock around each write, and `catchup.py check-day-summaries WORK RUN AFTER`.
- Tests: Python `TestDaySummaries` (what's due at a refresh and in a backfill, caps and carry-over, the `UPDATE`/`NEW`/`FINAL` files, every refusal, pins, final and full by the day's end and the chat's zone, a chat zone ahead of the browser's, a day of hourly refreshes on a database with the real limits, document sizes, the backfill with a cut-off listing and with the whole one, its check, digests refused) and `test_tools.TestDaySummaries`; page sections `daySums` (DS1–DS8, DS10, DS12), `askDaySums` (AD1–AD6, AD8) and `askErrors` (E1–E3). Each fix from the PR's review has a test that failed with the fix taken out. F23 and F23 on a phone set their conversations with `convSet` (v1.31.3's helper) instead of `details.open`, which a redraw for new data undid, and B40 also checks that such a redraw keeps what it set. The 13 tests that typed into the Messages filter and then waited a fixed 250–400 ms now wait until the list is drawn for that text (`msgFilter`): F15 O4 failed once in a three-at-a-time run with the machine at a load of 125.

### Changed
- **Refreshes no longer write per-day digests** (F16): the build refuses the `digests` key, step 5 no longer lists the `digests` collection, and `catchup.py digests` and `check-digests` are gone (`references/digests.md` became `references/day-summaries.md`). Existing `digests/*` stay: the page reads them for days without a summary.
- The Refreshing help no longer mentions an Ask checkbox for older messages (gone since F32): Ask Claude and Views always cover the whole history.
- **Ask and Views read the day summaries:** a day line in the older history carries the day's summary ("Summary: Heading: point [#12]; … | Still open: …", whole points within 4,096 bytes, then how many more), else its digest. Each day first gets a short line no longer than its digest (its summary cut to the digest's size), newest day first, a day that doesn't fit skipped for the older ones, then those their full line the same way, so older history never covers fewer days than the digests did; a day's lines are built only when the swap reaches it, once per prompt, and a line never passes its byte cap; the `day_summaries` tool gives each day's summary, at most 4 KiB a day over several days (a day asked for alone: up to one result's 16 KiB), cut to whole points, and says where to continue when the days don't all fit. The note under an answer says "Day summaries for N days" (the saved row's `sent.digests` keeps its name).
- `references/database.md` (and its copies in setup and replies), `writing-the-build.md` and `reports.md` describe `daySummaries` and the older digests.
- **Windowed loading deferred:** the page reads the whole `daySummaries` collection, as it does its other collections (the owner's page has about 55 days, roughly 0.5 MB), and By day, Ask, Views and the `day_summaries` tool use the summaries in memory. A window (the newest 60 days live, older days read on demand) was built during the review and taken out after three rounds kept finding faults in it; it's BACKLOG F33, for when a page passes about a year of days, with the pitfalls the reviews found.
- **Backlog:** F29 removed (done); its live checks moved to L1; F33 added (windowed loading of day summaries for very long histories); `docs/design/day-summaries.md` marked built. R19 now names the day summary backfill. R12 closed: the owner's schedule now runs 5 AM–10 PM (hourly, no overnight runs; `meta/chat.schedule.hours`), and L1 keeps the check for the chain's first stop at the conversation length limit.
## [1.31.3] - 2026-11-22
**Packing deletes every original it replaces, and removes the ones it left behind** (R13, shipped in v1.30.0). PATCH: a fix. Page **`PAGE_VERSION` 3.9** (from 3.8); helper unchanged (2.1).

### Fixed
- **A packed day kept its originals when its photos sat in more than one block.** After repointing a day's slots, packing decided which originals were still in use block by block, each block merged with the old `photos/index` (pages before v1.22), which still names every original. A day across two or more 500-message blocks therefore saw its own originals "in use" from the other blocks and deleted none of them. On a live page, the originals of only 2 of 12 packed days were deleted (the two that sat in one block), so the file count barely fell: 1,194 files before packing, 1,173 after 12 packed days (24 pack files added, 45 originals deleted), with 542 unused originals left. No photo was lost and packed photos showed fine. Now, once the day's parts are written, the page reads the whole `photos` collection back once and deletes an original only if no slot, preview or pack entry anywhere uses it (`photoRefs`, the same rule as Cleanup, with the old index counted as the page shows it). If that read fails, nothing is deleted. The runtime's listing has no cursor and may come back short (the 0.2.98 `db.d.ts`: `get()` reads the matched set, `limit` 1–1000), so the read lists with `limit(1000)` and then reads on its own every document the page can name that the listing missed: the blocks up to the newest message's, the old index, `photos/packs`, every document the live listener holds and the sweep's documents. The SHA-256 check before anything changes and the read-back before deleting are unchanged.
- **The originals already left behind are removed.** With packing on and no day ready to pack, the page sweeps `photos/packs` entry by entry, in batches of 25 under the same lease and waits as packing (never during a refresh's run lock or while photos upload). An original goes only if (a) nothing in the `photos` documents uses it, (b) it is an item of that entry's full pack, which reads back as a full pack of that day whose every photo matches its SHA-256, (c) its slot shows that very item, and (d) its own bytes, read now, match the item's SHA-256. A pack that fails (b) gives up nothing. What the sweep keeps goes in one document per pack, `photos/swept-<pack>`, never cut short, as `/_blob/<id>` strings, so Cleanup's own rule counts it as in use: `kept` (every original a failed pack holds) and `own` (an original that doesn't match its packed copy). A pack that's missing or unreadable, or a `photos/packs` entry with no pack id, is `lost`: its originals can't be named from the pack, so it keeps those the old index names for the slots showing it, and while any pack is lost Cleanup deletes only duplicates. Progress is in `photos/packs.reclaim` `{n, at, checked, last, clean, swept}`. A pack made now that leaves nothing behind is marked checked, or, while an older entry is still to check, listed in `clean`, so the sweep never reads it. With no unused file at all, every entry is marked checked without reading a pack. A listing that fails or misses files falls back to reading each original.
- **A delete that fails no longer becomes an orphan straight away.** Packing stops deleting at the first failure and leaves the rest to the sweep, which tries again after the error backoff. A delete refused for that file (`not_uploader`, `invalid_request`) counts once in `orphans` and is recorded (`refused`, bare ids, so Cleanup can still remove it) and skipped after. A refusal for the whole view (`not_granted`, a disabled capability) counts nothing: the batch stops with an error.
- **The Photo storage box says what's happening.** "Removing original files left over after packing: 12 packs still to check, 40 removed so far." while it works, "542 original files left over after packing were removed (last …)." when done, "The pack for … didn't pass a check, so the 3 original files it holds are kept." for a pack that failed, "The pack for … is missing or can't be read, so its photos can't show. The page keeps the 2 original files it can name for it, and Cleanup deletes only duplicate files while it's like this." for a lost one, "1 original file is kept because it doesn't match its packed copy.", and the orphans line as before. "Packs still to check" leaves out new packs that left nothing behind, and while a day packs the box says "Packing … now…" without also naming that day as the last packed. When the import lease is held by another open copy of the page that is packing, it says "Waiting: packing is running in another open copy of this page." instead of "another import is running": `refresh/packing` `{tab, at}` is written when a tab starts packing or sweeping, again every minute while it works, and deleted at the end, outside the `photos` collection so open copies don't redraw for it.
- `references/photos.md` › Storage (Leftover originals) and Cleanup (what `photos/swept-<pack>` keeps is in use; a lost pack means duplicates only; the listing is followed with `next_cursor`), and `references/database.md` (`reclaim`, `photos/swept-<key>`, `refresh/packing`, `orphans`), with their copies.
- Tests: page section `packs3`. S1: a day across three blocks and a day across two, their originals in the old index, all deleted, and the file count falls by each day's photos less its 2 packs. S2: an original yesterday's slot still uses stays, and `busy` names the tab while it packs. R1: a page packed by v1.31.2 gets its leftovers removed in batches, while a pack that fails its check, a missing pack, an original still in use and a stray file keep theirs, and the box says so. R2: the sweep waits for a refresh's run lock, and works with a listing that misses files. R3: the waiting wording. R4: no unused file, no pack read, and nothing written to `refresh/packing`. R5: leftovers already removed (by Cleanup, or another copy) are skipped quietly, including one a listing still shows: never passed to delete, and no error, orphan, kept file or failed pack, while each pack checks out from its own bytes. Each fails on v1.31.2. K13 now covers a failed delete retried by the sweep, and a refusal for good. K1 waits for the sweep to finish instead of 600 ms. The stand-in's scripted delete failures can carry a code (`__up.delCode`), its listing can show files that are gone (`listGhosts`), and it logs every delete (`__rt.deletes`) and every collection read (`__rt.colGets`); `getPage` and `snapPage` page the `photos` listings.
- **PR #58's review, each with a test in page section `packs4` that fails on the PR's first version:** V1, refusals counted once and skipped (before, 25 refusals looped for ever and grew `orphans` each time), and a view-wide refusal counting none. V2, a missing and an unreadable pack keep what the old index names and hold Cleanup to duplicates, so an original only the lost pack knew can't be deleted. V3, a failed pack of 1,001 photos keeps all 1,001 (before, the kept list was cut to the last 1,000). V4, a failed listing. V5, broken `photos/packs` entries (before, one stopped the sweep for good). V6, the box counting each cause. V8, one read of the collection per day. V13, a listing in pages of 100 with 153 documents (before, nothing was deleted and the sweep stopped), and both listings in pages, where the old code deleted an original a block it never read still used. V14, one state while a day packs. V15, new clean packs not counted, and passed without a read. `tests/test_tools.py`: one pack check (`fullPackBad`) and one asset-id rule (`isAssetId`, `blobOf`), and Cleanup's rule for swept documents.
- **Page tests that raced real timers, found by running the page suite three at a time.** Each failed once there and passed alone. P6 and P23 timed out an upload: the photos tests shortened the page's upload timeout to 1.5 s, and on a busy runner a slow upload (P3's 1.2 s one too) went past it. The shortened timeout is now 20 s, and only P13, the test of a hung upload, sets a short one (3 s, against a 6 s hang, and it waits for the late answer instead of 1.5 s). F31 ST21 typed into the word box and checked "nothing applies yet" against its 400 ms pause. Every word box test now types with the page's clock paused and then moves it on (`stType`), and Enter is checked while paused. The date entry check in `pipeline` waited a fixed 1.9 s for a save due 1.5 s after the last key. It now runs on Playwright's clock the same way. B40's "Show #30 can be clicked" failed in a later triple run: the test opened and closed conversations by setting `open`, which the page doesn't remember (only a reader's click on the summary is remembered), so a redraw for data that arrived late put them back and hid the button. A new helper (`convSet`) records the change as a click does, used there, in B42's phone case and in `olderByDay`. F23's "opens #… by loading its day" now waits for the day to load instead of a fixed 700 ms. K9's "import lease held by another tab" seeded a real 2.5 s lease, which lapsed before its check on a busy runner (as P5's did, T7). The lease is now held for 2 minutes and the test ends it itself. Views V7's click on New view, with a 2 s timeout, didn't land in a later triple run; the 14 clicks in `savedQuestions` and `viewsTab` that waited 2 s now wait 10 s, as `tryClick` and `until` do. B42 read a bubble's actions 250 ms after a hover, focus or blur, while the page fades them over 0.12 s, and caught one mid-fade (0.94) on a busy runner; its four checks now wait for the opacities they expect (`opacities`).
- **Backlog:** L1 gains the live check after the owner's page gets 3.9.

## [1.31.2] - 2026-11-22
**No release on a red or re-run `main`, and the page tests that raced timers are deterministic** (closes BACKLOG T7). PATCH: tests and tooling. Page and helper unchanged (3.8, 2.1).

### Fixed
- **v1.31.1 was released while `main`'s CI was still running, and that run failed** (B40, "the context line's Show #30 jumps to #30"); its re-run failed too. The code it released passed the same test on its PR, but the release should never have gone out on a red build.
- **`tools/release.sh` now refuses** unless `main`'s CI run for that exact commit finished green on its **first attempt** (`tools/ci-green.sh`, run before anything is tagged). A re-run that goes green doesn't count: the failure gets fixed in a new PR, or raised with the owner. CLAUDE.md says so and adds "A failing test is never ignored".
- **Page tests no longer try to catch the 2.2 s highlight.** Every check that waited for a message's `flash` class (B40, B42, the summary and Ask citations, By day, claims, F23, Stats) could miss it on a slow runner. The stand-in now marks every element that gains the class (`data-flashed`, kept), each check clears the marks just before its click, and B40 says what it saw when it fails.
- **The Undo tests no longer race a shortened timer.** Saved questions and Views shortened the 6 s Undo delay to 0.4 s and then raced it with real clicks; under load, saved Q3's first removal was deleted before its second click (found by running the released tests three at a time). Those pages now run on Playwright's clock with a 60 s delay that a case ends by moving the clock (`undoPass`), in all 14 places.
- **P5 no longer races the clock (T7).** It copied the closed tab's import lease with its real end and then did several slow steps before the paste that should find it held; on a busy runner the lease lapsed first. The test now sets the lease's end itself: held for the first paste, lapsed for the second.
- Tests: `TestReleaseScript` checks release.sh runs the guard before tagging, and runs `ci-green.sh` against a fake `gh` for every case (no run, running, failed, failed on a re-run, green only on a re-run, green first time).

## [1.31.1] - 2026-11-22
**No false "older copy of the skill" notice when one run writes its start and finish times.** PATCH: a fix. Page **`PAGE_VERSION` 3.8** (from 3.7); helper unchanged (2.1).

### Fixed
- The page compared `meta/chat.versions.refresh` with `lastRefresh` exactly, and showed "The last refresh ran an older copy of the Messenger Catch-up skill" when they differed. Scheduled run 599 put its start time (9:09 AM) in one and its finish time (9:16 AM) in the other, so the owner's page showed the notice although the current skill had run. Times less than 45 minutes apart now count as the same run; a run an hour or more apart still shows it. `references/database.md` says so.
- Test: notices U26 (7 minutes apart, 25 minutes across midnight: nothing; an hour apart: still the notice).

## [1.31.0] - 2026-11-22
**Ask and Views cover the whole history and search every message and photo** (BACKLOG F32, decided on the owner's decision board). MINOR: page behavior users notice. Page **`PAGE_VERSION` 3.7** (from 3.6); helper unchanged (2.1).

### Added
- **Claude searches the chat itself.** Where the viewer can run page tools (`sample.limits().tools`; tested on claude.ai, including the 0.2.92 runtime the owner's page uses), Ask and Views hand Claude three of the page's own functions: `search_messages` (every stored message, however old: the text, the sender's names, link previews, quotes and photo captions; every word must appear; optional dates and sender), `read_messages` (a range or a whole day, word for word) and `day_summaries` (a line per day, with digests). Claude retries with other words when a search finds nothing, reads around a hit before citing it, and answers with [#n] citations. Each result is at most 16 KiB and one question's results stay within what its prompt left of the cap, so a call never outgrows it. While Claude works, the answer's place says what it last searched ("Searched “backpack”: 2 matches"); text written before its last search is dropped from the answer.
- **Every match under the answer.** A row of searches with their counts ("“plaid” · 0", "“backpack” · 2") and, when the question's own words all appear somewhere, "Your words". The list, newest first, is the page's own complete search (not just what Claude was shown); a row opens its message. The note adds what was searched and read, and the saved question (`qa/*` `sent.searches`, `sent.reads`) and Earlier questions keep it. Views save and show theirs too.
- Test: page section `askSearch` (AS1–AS17), with the stand-in now playing scripted tool rounds (`window.__toolPlan`, `__rt.toolLog`, `opts.tools`, `opts.toolsUnavailable`).

### Changed
- **Ask and Views always take the whole history:** the newest messages word for word, older ones as summaries, back to the first message. The "Include messages before the catch-up window" box is gone, and Views are no longer limited to the window. With search tools the up-front prompt keeps to 96 KiB (or 60% of a smaller cap), the rest being for what Claude reads, so most questions send less than "include older" did; without them it goes in at the full cap, as "include older" did.
- **Look deeper** shows only where search tools aren't available; with them Claude reads what it needs itself.
- A view where tools turn out unavailable (`tools_unavailable`) asks once more without them, and the page stops offering them.
- `references/database.md` (and its copies): `qa/*` `scope` is `all`; `sent.searches` and `sent.reads`. Tests: H4, H6 and H14 now expect the whole history.
- The Messages tab and its filter stay as they are (the owner: "keep it for now"). Range summaries already read every message of their range.

### Fixed
- **"Summary written undefined."** A summary without a `generatedAt` (seen on a scratch page seeded by hand) showed that on the Summary tab; the clause is now left out.

- **Backlog:** F32 removed (done). Recorded from the decision board: F29 decided (one fuller summary per day, Copy for chat, no links, after F32), F1's answers (designs and test cases before any build), R12 reanalyzed (recommend closing; waits on the owner). L1 gains the photo checks for v1.30.0 and a watch on "Scan didn't start scrolling". T7 filed (page test P5 is timing-sensitive under load).

## [1.30.0] - 2026-11-21
**Day packs end the 5,000-file photo limit, and photos are found by what's in them** (BACKLOG R13, decided on the owner's decision board as "E + S"). MINOR: a new page feature behind a switch, and refresh procedure changes. Page **`PAGE_VERSION` 3.6** (from 3.5); helper unchanged (2.1).

### Added
- **Day packs (R13).** A claude.ai page holds at most 5,000 files and 1 GiB, and every stored photo was one file (the owner's page: 1,131 files but only 66 MB on Nov 21, adding about 70 a day). With the new **Photo storage** switch on (`meta/chat.photoPack`, off until the owner turns it on), the page packs each finished day (the day before yesterday and older, in the chat's time zone, with no photo still owed) into one full pack, the original bytes as they were, and one pack of 320 px previews:
  - It checks every photo in the pack against the original's SHA-256 before anything changes. On a mismatch, it deletes the new packs and keeps the originals.
  - It repoints the slots (`/_blob/<pack>#<n>`, and `pv` for the preview), reads them back, then deletes the originals. About 70 files a day become 2.
  - It packs one day at a time under the import lease, never while a refresh holds the run lock or photos are uploading.
  - The chat shows packed photos from the preview pack, and the photo viewer shows the original from the full pack. A pack that can't load shows a "Photo couldn't load" tile.
  - The Photo storage box (under How it works) shows usage, the switch, the last packed day, days left and any error.
  - `photos/packs` lists every pack for the archive pages still to come. `references/photos.md` covers packs (and how to open one photo from a pack). Cleanup counts pack files and preview packs as in use.
  - Tests: page sections `packs` and `packs2` (K1–K15).
- **Photo captions and photo search (R13 "S").** Each refresh already opens every new photo. It now also writes a one-line caption from the photo and the messages around it ("green Ultra Monolith pack, side view, coyote straps"):
  - Captions go in the build spec (`captions`), which `catchup.py` checks and merges into `captions/b<start>`.
  - The Messages filter matches a message by its text or its photos' captions, and shows "📷 caption: …" when a caption helped.
  - Photos carry their caption as alt text and tooltip, and under the photo in the viewer.
  - Ask, Views and range summaries see captions in each message line.
  - **Captions for older photos:** "caption my old photos" runs `catchup.py captions` in batches of 50 (only when the user asks), reading previews from day packs where they exist.
  - Tests: 11 in `test_catchup.py`, page section `captions`.

### Changed
- **A multi-word Messages filter matches every word, not only the exact phrase.** "green ultra monolith" finds a message whose text names the Monolith and whose photo caption says "green Ultra pack". A message containing the whole phrase still matches as before.
- **The busy-import toast** now also says the page may be packing photos; `references/troubleshooting.md` says how long to wait.
- **Backlog:** R10 and R11 removed (the owner: the Desktop app and Claude in Chrome are both needed, which is known). R13 now covers the archive pages for the 1 GiB, which are still to build.

## [1.29.0] - 2026-11-21
**Stats part 2, a Views list that keeps itself up to date, and each refresh's report on By day** (BACKLOG F31, F28, F27, all decided on the owner's decision board). MINOR: new page features and a refresh procedure change. Page **`PAGE_VERSION` 3.5** (from 3.4); helper unchanged (2.1).

### Added
- **Stats part 2 (F31).** Five more sections, each with its own Show switch, following the timeframe, zoom, day and person views, with no Claude call:
  - **Conversations and topics:** started and active, the busiest 10 (opening the thread), and the summary's tags by count.
  - **Deals:** posted, claims, sold and pending; median time from posted to sold; top sellers and claimers; the deals list.
  - **People:** new voices and who's gone quiet (posted in the 30 days before the span, not in it); first and last seen on a person's chart.
  - **Engagement:** who replies to whom (Messenger replies and threading links), questions asked and answered, and the median wait for a first answer.
  - **Word trends:** a search box charting how often a word or phrase is mentioned (whole words, any case), with who mentions it most; the box keeps its focus while the page redraws.
  - Still no reactions. Tests: page section `stats2` (ST17–ST24) and a 180,000-message speed check (ST15).
- **Views as a list (F28).** One view open at a time (remembered per browser), each with Rename, Rebuild and Remove (with Undo, as saved questions have), and a New view button for the build box. Method ideas and Claude's notes move into collapsed sections at the end. **Keep up to date:** a per-view switch rebuilds the view by itself after a refresh brings new messages, while the page is open, once per import and one view at a time, never during a refresh, another build or a rename; a failed update keeps the earlier version and says so. Rebuilds use the viewer's claude.ai usage, as building does. `references/database.md` documents the new `views/*` fields. Test: page section `viewsTab` (V1–V14).
- **Each refresh's report on By day (F27).** A refresh that stores new messages also saves its report, a few bullets citing message numbers, under its day (`reports/d<YYYY-MM-DD>`), written by `catchup.py` through the build's manifest, which checks every bullet's numbers and splits a run over midnight by message day. By day shows today's runs in a card for the day in progress, and a collapsed "What each refresh found (N)" under each finished day's digest. SKILL.md steps 5, 6 and 8 and the new `references/reports.md` describe it. Tests: 11 in `test_catchup.py`, page section `byDayReports` (BD13–BD17).

### Changed
- **Backlog:** F27, F28 and F31 removed (done). F25 and R13 notes are on the decision board.

## [1.28.0] - 2026-11-21
**Stats gets This week and Last week, typing a custom date works, and Summary threads read in order** (the owner's review of v1.27.0). MINOR: two new timeframes and changed card behavior. Page **`PAGE_VERSION` 3.4** (from 3.3); helper unchanged (2.1).

### Added
- **This week and Last week** on the Stats tab, next to Today. Weeks run Sunday to Saturday, as the week bars do; This week runs through today. Test: `stats` ST2c.

### Changed
- **A Summary card's open thread starts with the message it replies to.** That earlier message showed above the card's summary, and the opened thread began with the reply, without it. It still shows above the summary while the thread is closed, and moves to the top of the thread while it's open. Test: TH3.
- **The earlier message comes with what it answers.** When the message a conversation replies to is itself a Messenger reply (such as "What is it?" asked about a photo), the message it answers shows first, photos included. Before, the card spoke of a photo it didn't show. Test: TH4.
- **The Stats switch "Heatmap" is now "Day and hour"**, the name of the section it shows or hides.

### Fixed
- **Typing a custom date on the Stats tab.** Each typed segment applied the range and redrew the boxes, so a date couldn't be typed (a year passes through 0002, 0020 and 0202 on its way to 2026). The range now applies after a pause, on Enter, or when the box loses focus, and only for dates from 2000 on. A box that has the focus is never rewritten. A From after the To moves the To to match (and a To before the From moves the From), so the boxes always show the range in use; found in the claude.ai check. Test: ST2b (fails on 3.3).
- **"Close the thread" at the end of a long thread left the page wherever the next cards slid to.** It now brings the card back: its top under the tabs, or for a card taller than the screen, its "Show the thread" line part way down. Test: TH5 (fails on 3.3).

## [1.27.0] - 2026-11-19
**A Stats tab, replies sent without a refresh, and threads that open in place** (BACKLOG F31 part 1, F30 part 1). MINOR: a new page tab, a new skill and a refresh procedure change. Page **`PAGE_VERSION` 3.3** (from 3.2); helper unchanged (2.1).

### Added
- **Stats tab (F31, part 1).** Worked out on the page from the stored messages, with no Claude call. Timeframes Today, 30 days and 90 days up front, plus 7 days, All and a custom range, with a line saying where stored history starts. Eleven tiles: messages, messages with text, people posting, photos and GIFs, links, busiest hour, the top 5's share, your messages, conversations started, deals posted and deals sold (no reactions: they're captured once and never updated). A volume chart by hour, day, week or month: drag across it to zoom, Reset zoom to go back, click a day for its own view (its tiles, an hourly chart split by that day's top posters, its top 10). The top 10 by messages and share, with you ranked like everyone and nicknames merged with full names. Click a person for their own chart, busiest hours and whom they reply to most. A weekday-by-hour heatmap. Every chart has "Show as a table", works with mouse, touch and keyboard, and each section can be hidden (remembered per browser). Six tabs fit on a phone (smaller tabs under 420 px). Test: page section `stats` (44 checks), with a 180,000-message speed check.
- **"send replies" (F30, part 1).** A new `replies` skill posts the replies queued on the page and stops: no scan, import or rebuild. It reads only its own short `SKILL.md` (about 6 KB) plus the outbox references it needs, keeps every approval rule, takes the run lock just for the posting, and never touches the Messenger tab while a refresh holds the lock. The page's queued-reply note names the phrase, and its status line says "Claude is posting your replies…" during one. Tests: sim section S (8 cases), `TestSendReplies` (11).
- **Replies first in every refresh (F30).** A refresh, scheduled ones included, posts approved queued replies before its scan, so a reply never waits behind the build, and the same run's capture confirms it. Replies queued during the run still go out at step 8. A refresh waits up to 5 minutes for a reply run's lock instead of skipping its slot.

### Changed
- **Threads open in place.** "Show the thread" on a Summary card opened the thread in a box of its own that scrolled; it now opens at full length in the page, with "Close the thread" at its end as well as at its top (the owner's request). Tests: TH1, TH2.
- **CLAUDE.md:** three skills; `replies` carries copies kept by `tools/sync.py`.
- **Backlog:** F29 (fuller day summaries, with design notes), F30 and F31 filed; the owner's decision-board answers on R13, F27, F30 and F31 recorded.

### Fixed
- **A tab opened from far down a long tab showed only the page's foot** (found in the release check on claude.ai). The new tab's start now comes up under the tab bar; from the top nothing scrolls. Test: `byDay` BD12 (fails on 3.2).
- **The marker radios ignored a click made right after typing a date.** With the From box focused, the 1.5 s save switched to the date range but the radios weren't redrawn, so "Since your last message" still looked picked and clicking it did nothing; and the box's blur rebuilt the controls between mouse down and up, so the click was lost. The radios now follow the mode while a date box has focus, a click on a marker radio from the date box cancels the pending date save, and the rebuild waits until the click has landed. Found because the page test read message dates from the day the simulator last ran; it now uses the captured day. Tests: three date-entry checks (all fail on 3.2).

## [1.26.1] - 2026-11-14
**The tabs switch again in claude.ai's artifact viewer** (found live on the owner's page). PATCH: a page fix. Page **`PAGE_VERSION` 3.2** (from 3.1); helper unchanged (2.1).

### Fixed
- **Tab clicks did nothing.** The tabs switched only on `hashchange`. In claude.ai's artifact viewer, a click on a tab link put the `#hash` on the viewer's own address instead of the page's, so no `hashchange` reached the page and it stayed on Summary, whichever tab was clicked (the owner saw an empty By day tab). The tab links now switch in code, as message jumps already did (`history.pushState`, then `route()`), and Back works through `popstate`. Test: page `byDay` BD11 clicks every tab and goes Back; it fails on 3.1.
- **Why the tests missed it:** the stand-in runtime let `#hash` links navigate the page, which the real viewer doesn't. It now swallows them the way the viewer does, for every page test (`opts.hashLinks` restores the old behavior). Under it, the 3.1 page fails BD1 and BD11, the live bug; 3.2 passes the whole suite.
- **CLAUDE.md:** page releases are checked on claude.ai itself before they're called done (a scratch artifact, every tab and new control), and on the owner's page after it updates.

### Changed
- **Backlog:** F28 filed (rethink Views, to define with the owner). R12's note corrected: refreshes stayed on an old version because an older copy of the skill was uploaded to the owner's account, not because of the chain.

## [1.26.0] - 2026-11-14
**A By day tab for the digests, removing saved questions, a line for replies across conversations, and claims moved in one step** (BACKLOG F24, F26, F23, F21, C8, R9). MINOR: new page features and a refresh procedure change. Page **`PAGE_VERSION` 3.1** (from 3.0); helper unchanged (2.1).

### Added
- **By day tab (F24).** The page shows the per-day digests: one card per finished day, newest first, with its date, message count and bullets. Each bullet's message numbers open the message, as Ask's citations do (loading its day under Show older). Days still waiting for a digest are left out, with one quiet line saying which and why. 30 days at a time, with "Show N more days". Test: page section `byDay` (BD1–BD8, all fail on 3.0).
- **Removing saved questions (F26).** Each question saved on the Ask tab has a quiet Remove link, and Clear all appears from 2 saved questions. Either hides them at once and shows "Removed … · Undo", announced to screen readers, for 6 seconds before deleting `qa/<id>`; a failed delete brings the question back with a short message. No confirm dialogs. `references/database.md` says the user can remove them, so Claude doesn't bring them back. The test stand-in gains `DocumentRef.delete`. Test: page section `savedQuestions` (Q1–Q9, all fail on 3.0).
- **"↩ replying to" line (F23).** In the threaded views, a Messenger reply mid-conversation to a message in another conversation shows a short line above its bubble with the parent's sender and the start of its text (or [photo]). It opens the parent in its own conversation, loading its day under Show older. It replaces that row's reply link and quote. Guessed links (answers, continues), replies within the same conversation, and a conversation's first message (which already shows its parent, B40) get no line. Also in the Summary cards' "Show the thread". Test: page section `crossReply` (11 of 13 fail on 3.0; the other two are no-error checks).
- **Claims moved in one step (F21).** `catchup.py relink` takes `bullets` and `dealEdit` with a `move`, with links, or on their own. A claim moved to its offer at the user's request gets its summary bullet and its deal `claims` entry in the same write, instead of at the next build. They get the build's checks, through the build's own code: refs in the right conversation after the move, the claim and status rules, no `dealEdit` `index` where a move changed that conversation's deals, and one `rev` on both `current` documents. `references/writing-the-build.md` (Claims, Moving a message) tells Claude to pass them together. Builds now refuse a bullet that isn't `[text, [refs]]` with a clear message. Test: `TestRelinkClaims` (5, all fail before).

### Fixed
- **Unclosed files (C8).** `tools/sync.py` and two tests closed their files only when garbage-collected, which printed "Exception ignored … ResourceWarning" in the Python suite. They use `with open(...)` now, and `TestNoUnclosedFiles` fails on any `open(...).read()` or `.write()` one-liner in the repo (it fails before).
- **Release review fixes:**
  - **Closing the page after Clear all deleted only one question.** The deletes ran one after another, and on `pagehide` only the first started before the page unloaded. They all start at once now, and the page going hidden commits pending removals too (a phone may discard a background tab without `pagehide`), never twice. Test: `savedQuestions` Q10 (fails on the release candidate).
  - **`TestNoUnclosedFiles` passed vacuously in a checkout under `.claude/`** (Claude Code worktrees): it skipped any folder whose full path held ".claude", and `.github` with ".git". It skips folders by their name inside the repo now, and it also finds a one-liner the formatter wrapped across lines. Test: `test_scanner_finds_planted_files_under_a_claude_path` (fails before).
  - **The fifth tab hid "Views" on phones.** The tab bar was 505 px wide, so at 390 px "Views" was off-screen with no hint. Under 560 px the five tabs share the width, smaller, with "Ask" for "Ask Claude" (its accessible name stays "Ask Claude"), and are still 43 px tall. Test: `byDay` BD9, which also checks a wide fallback font (fails before).
  - **By day could say "once the chat data loads" forever.** With no database it now says the digests can't load in this view (as the page's header does), and when the digests listener fails, "Couldn't load the day digests. Reload the page to try again." BD5 checks the exact text. The test stand-in's listeners can now fail (`snapFail`). Test: `byDay` BD5 and BD10 (both fail before).

### Changed
- **R9 closed:** the owner's 31 posted replies (8 to multi-word names) all passed the "Replying to …" bar check live.
- **Backlog:** F21, F23, F24, F26, C8 and R9 removed; F27 filed (more digest views: in the Messages day headers, a week as a catch-up); an F23 live check added to L1.

## [1.25.1] - 2026-11-14
**Update notices laid out as text again, and the backlog trimmed to open items** (BACKLOG B52, GitHub issue #43). PATCH: a page fix. Page **`PAGE_VERSION` 3.0** (from 2.9); helper unchanged (2.1).

### Fixed
- **Update notices (B52, #43).** Each notice's text was wrapped in a span with the class `msg`, the message row's grid, so the text was squeezed into a narrow first column and the link into the second. It has its own class now (`upd-msg`). Test: page `notices` U24.
- **False "older copy of the skill" notice (B52, #43).** `references/database.md` showed `versions.refresh` without the weekday that `lastRefresh` has, and a refresh that copied that shape raised notice C. The example now has the weekday, and the page compares the two without a leading weekday. Test: page `notices` U25. U24 and the first two U25 checks fail on 2.9.

### Changed
- **Backlog: open items only.** Finished items were removed from `docs/BACKLOG.md`; this file keeps their history by ID. Checks left open inside finished items (R6, F5, F6, B41, B49, F13) are gathered into a new item, L1. R3 and R10 are kept as their open remainders. New items: R19 (Claude's maintenance writes hold the run lock through slow approvals), B52, F25 (catch up with Facebook group posts too). Updated: R13 (corrected photo counts, the option to reuse a stored copy by fingerprint) and R12 (a scheduled chain seems to keep the skill version it started with).
- **CLAUDE.md, the owner's rules:** a backlog review includes the GitHub issues, every open issue gets triaged (onto the backlog or closed as won't do), and the PR that finishes an item removes it from the backlog and closes its issues. The PR template asks for it.
- **`AGENTS.md`** points other coding agents to CLAUDE.md.

## [1.25.0] - 2026-11-14
**Long histories: older messages a day at a time, per-day digests, Look deeper, and range summaries of any length** (BACKLOG F15 and R4, F16, F17, F18, R10). MINOR: new page features and refresh procedure changes. Page **`PAGE_VERSION` 2.9** (from 2.8); helper unchanged (2.1). No re-setup: Claude republishes your page on its next refresh.

### Added
- **"Show older messages" loads a day at a time (F15, closes R4).**
  - It starts with the catch-up window and the day before it. Scrolling near the top loads one more day, and the message you're reading stays put, like Messenger.
  - **Speed:** it used to draw every stored message at once (25,000 rows at 25,000 messages); now about 1,700, and about 460 per step.
  - **Jumps:** jumping to an older message (links, "Show #n", Ask citations) loads that message's day.
  - **Other cases:**
    - A date range with an end loads newer days at the bottom.
    - The top reads "Start of stored history" at the first message.
    - With Show older on, the Messages toolbar stays under the tabs.
    - A run of bubbles across midnight shows as one block, whether its day loaded by scrolling or with the page.
- **Per-day digests (F16).**
  - **Writing:** each refresh writes a few bullets for each finished day, citing that day's messages, stored one document per month (`digests/m<YYYY-MM>`; only `catchup.py` writes them). At most 3 days per refresh, oldest first. A day is digested at most twice: `final` is set when a later day was already stored.
  - **Ask:** older history uses digests in place of the title-only day lines where a day has one. The prompt, the note under the answer ("Day digests for N days (…)") and `sent.digests` say when they were used.
  - **`catchup.py`:** a `digests` spec key with its checks (finished days only, refs from that day, caps, no control characters, `RUN/digests/` required), and the commands `days`, `digests` and `check-digests`.
  - **New `references/digests.md`:**
    - A one-time backfill, run only on request, in batches that are bounded, backed up and checked after each, and resumable.
    - It takes the run lock just before each write; 2–3 batches per session.
- **Look deeper (F17).** Under an Ask answer that rested partly on summaries, a Look deeper button makes two plain requests:
  1. Claude names the stretches it needs, which are checked, clamped to stored messages and limited to 3.
  2. The page sends them word for word with the question.

  It retries once on `prompt_too_large`, and Stop cancels it. It's saved in `qa/*` with `scope:"deeper"` and `sent:{from,to,stretches,wanted}`.
- **Range summaries of any length (F18).** A span too long for one request is no longer refused. It is read in as many parts as it needs, with "Writing part n of N" and Stop, then merged.
  - **Condensing:** merges from more than 4 parts, or over 64 KB, are condensed by one more request per batch of conversations. They're always saved under the 256 KiB document limit, and a failed save is shown with "Save it again".
  - **Across parts:** later parts can answer earlier parts' open questions.
  - **Never partial:** nothing is saved until every part is done, and "Write the rest" carries on.
  - **New messages during a run:** a run whose window gains new messages is shown with Stop, and the window then uses that summary and says how far it covers.

### Changed
- **The page names the Claude Desktop app (R10).** "Your computer has to be online" now says to keep it open, signed in to the same account, as setup and the README say: Claude in Chrome needs it when a refresh runs from claude.ai, the phone, Cowork or a schedule. The README now names Cowork too. Whether a claude.ai tab in the same Chrome needs it is still unchecked live.
- **Which links answer a question:** only `r`, `rq`, `rg` or `i` links from someone other than the asker count. A "same person continuing" link no longer closes a question.
- **Refresh skill:** `SKILL.md` 18,747 bytes. Step 5 lists `digests`, step 6 runs `catchup.py days`, plus a pointer to the backfill. `references/database.md` (and setup's copy) documents digests, the `deeper` scope and its `sent` shape, `parts` and `condensed`.
- **Tests:**
  - Page sections `olderByDay` (O1–O11), `digests` (D1–D6), `deeper` (D1–D8), `deeperBudget` (D9), `longRanges` (L1–L8) and `longRanges2` (L9–L12).
  - `TestDigests` in `test_catchup.py` and `test_tools.py`.

### Review
- An independent review of the release and a separate adversarial review of the digests found real defects, all fixed before merge, each with a test that fails without the fix. A mutation run then confirmed the tests catch each rule:
  - a long range summary could be shown but silently not saved (over 256 KiB);
  - a refresh during a long run left the button doing nothing;
  - questions answered in a later part stayed open;
  - a day was re-digested every hour when the chat's time zone was ahead of the browser's;
  - a refused backfill write ended the backfill;
  - room held for digests that didn't fit cost Ask its conversation lines;
  - special conversation ids from a model reply crashed a part.
- Filed: F24 (optional views of the digests, such as "By day").

## [1.24.0] - 2026-11-13
**The schedule and deal claims on the page, and photos that are retried and keep their slots** (BACKLOG F14, F19's display, F22, R15, R16). MINOR: new page features and refresh procedure changes. Page **`PAGE_VERSION` 2.8** (from 2.7), helper **2.1** (from 2.0). No re-setup: Claude republishes your page on its next refresh, and installed helpers (1.5+) update themselves from this release.

### Added
- **The schedule on the page (F14).** Under the status line, in the schedule's time zone (labelled when it isn't the browser's), from `meta/chat.schedule`, `refresh/schedule` and `refresh/status`, updated live and as time passes:
  - a summary ("Hourly, 7 AM–11 PM"; a manual schedule reads "Refreshes only when you ask");
  - "Next refresh about …" from `nextAt`, left out when it falls outside the chosen hours;
  - a calm line when scheduled refreshes have stopped, saying to ask Claude for a refresh, which offers to restart them. A chain with no `refresh/schedule` document counts as stopped;
  - a `problem` on its own says Claude reports it on the next refresh you ask for;
  - "The last N scheduled runs couldn't reach Chrome" once a chain's `misses` reaches 2.
- **Claims on the deal card (F19's display).** A deal with `claims` shows "Claimed: Ben, Cy (2), Dee", first come first, with each name opening its message (in the card, or in Messages when it's in another conversation). Names follow the page's people mapping; bad entries are skipped.
- **A deal's status (F22).** "Sold" or "Pending" shows beside the deal, linking to `statusAt`, and replaces the tag in the card's header chip. A claim made after it reads "(after it was sold)" or "(after pending)". Other status values are ignored.
- **Failed photos are retried (R15).** A photo the helper couldn't get (the fetch failed, or the image never loaded during the scan) is now owed like any other, and the next refreshes try it again. Each run that reaches its message without getting it counts one try (`tries` in its block). After 3 runs the page gives it up as `{e:"no-fetch"}`, listed in `gaveUp` and in the report. Photos still being tried are in `refresh/lastImport.retry`.
- **Photos keep their slots (R16):**
  - **Messenger photo ids:** each photo carries Messenger's attachment id (`aid`). The page records it with each new slot and matches by it first, so a photo is never stored twice or in another photo's slot. Photos stored before keep matching by position: no migration.
  - **A content hash for unstable ids:** each slot also keeps the start of the photo's SHA-256 (`h`). A photo whose id changed is found by it, its slot takes the new id, and it isn't uploaded again.
  - **Shared ids:** when photos of one message share an id, the helper drops that message's ids (matching by position, as before 2.1) and the scan warns.
  - **A skip list:** on a backfill Claude passes `skip` to `full` with the photos the page already holds (`photos.md` › Backfill), and the helper doesn't fetch or encode them. A skip naming a slot the page doesn't hold stored is owed again, counted as a try and listed in `refresh/lastImport.skipOwed`.
  - **Skeleton and lazy images keep their slots:** a message's photos are numbered by their photo links in page order, loaded or not, so an image that hasn't loaded (or a placeholder box) keeps its slot and is listed as unloaded, instead of shifting the photos after it.
  - **Per-tile merge:** two reads of a message merge tile by tile (a loaded photo over a GIF or other image over an unloaded tile), so a GIF read before its still loaded leaves no phantom photo, and one loaded read beats unloaded tiles that don't line up.
  - **Run ids:** the capture carries the run id given to `full`, so a failed photo counts once per refresh run, even when the paste is repeated after step 7 or two runs fall in the same minute (falling back to `meta/chat.lastRefresh` for captures without one).

### Changed
- **Helper 2.1:** each photo gains `aid`; the capture gains `phfail` (photos it couldn't get: `{i, k, aid, e}`), `phskip` (photos it skipped) and `run`; `full` takes `skip` and `topMs` (a test option that shortens the 12 s top-of-chat wait). The capture summary adds `FAILED #…` and `skipped n`. An older helper ignores `skip`, and its captures still import as before.
- **Page 2.8:** photo blocks (`photos/b<start>`) gain `aids`, `tries` and `h`; `refresh/lastImport` gains `retry` and `skipOwed`. The page reads `refresh/schedule` by name.
- Refresh skill: step 4 keeps the page tab open for photos or `FAILED` (`SKILL.md` 18,508 bytes). `references/photos.md` covers failed photos, the tries, `no-fetch` and the skip list; `references/helper.md`, `references/database.md` (and setup's copies), ARCHITECTURE and BACKLOG follow.
- Tests: page sections `schedule`, `claims` and `photoKeys` (K1–K14); sim cases H1–H9 in four `sim(...)` cases (`SIM_ONLY=H`), with new mock modes (`lazy`, `skeleton`, `sharedaid`).

### Review
- An independent review of the release and a separate adversarial review of the photo changes found real defects, all fixed before merge, each with a test that fails without the fix:
  - a problem alone offered a restart meant for a stopped chain; "00:00–24:00" didn't read as all day; a chain with no schedule state didn't show as stopped; a next run outside the hours was shown, and the zone label could be wrong across daylight saving; a sold or pending deal's chip kept its tag;
  - a photo whose Messenger id changed opened a new slot and was uploaded again (now the content hash);
  - photos sharing one id kept only the first;
  - a placeholder box shifted the slots after it, and a GIF read before its still loaded left a phantom unloaded photo;
  - a skip naming an owed slot was taken as stored;
  - a repeated paste, or two runs in the same minute, could count a try twice or once.
- In a mutation run of the photo rules, 15 of 16 changes to the page's slot and try rules and all 8 to the helper's tile code were caught; the remaining one changed nothing, so that code was removed.
- R10 (the page's requirements don't mention the Claude Desktop app) stays open: its page wording follows in a later release.
- Filed F23: a Messenger reply mid-conversation to a message in another conversation shows no "replying to…" line.

## [1.23.0] - 2026-11-13
**Claims in buy/sell chats, moving a message to another conversation, scheduled runs that survive a crash, and a test suite 8× faster** (BACKLOG F19, F20, R14, T6; GitHub issue #41). MINOR: refresh procedure changes and new spec keys. Page and helper unchanged (`PAGE_VERSION` 2.7, helper 2.0).

### Added
- **Short reactions and claims (F19, issue #41).** In a chat whose `meta/chat.topic` or name suggests buying, selling or trading, `catchup.py build` flags short messages like "In", "In!!", "in for 2", "In x2", "Dibs", "Mine", "I'll take it", "Sold", "PM'd", "DM sent" and "Interested" with a `REACT?` line. The line lists up to 3 posts by someone else from the 3 days before: photos and open deals first, then text offers (a price, "let me know if you're interested in…"). Claude reads the context and links the message to the post it reacts to (`references/writing-the-build.md` › Claims):
  - **For sale:** it's a claim, with a bullet ("Ben is in for 2") and an entry in the deal's new `claims: [{i, who, n}]`.
  - **Not for sale:** it's appreciation, with a short bullet ("Ben and Cy liked it").
  - **Raffle posts** are marked "(raffle)". Spot claims keep today's threading and get no `claims` entry.
- **The seller's own "Sold", "SPF" or "pending"** (with a short tail such as "Sold to Ben") prints `CLOSE?`. The deal records `status` (`sold`/`pending`) and `statusAt`, and later claims are noted "after it was sold".
- **`dealEdit` gains `addClaims`, `removeClaims`, `status`/`statusAt` (always together) and `ref`** (names a deal by one of its messages). It refuses keys it doesn't know.
- **Setup asks what the chat is about** and stores it as `topic`. A refresh on a page without one sets it once (› The chat's topic).
- **`move` (F20, issue #41).** `move: {"<i>": "<conv id>" | "new"}` puts an already-built message into another conversation, in a build or with `catchup.py relink`:
  - **What moves:** its Messenger replies (`r`/`rq`/`rg`) move with it. Messages linked by a guess stay, re-pointed to its old parent, and are printed as `LEFT` lines so Claude can move the ones that belong with it.
  - **An emptied conversation is dropped,** and its bullets, key, questions, answers and deals go to the target. The `DROP` line prints its title, tag and outcome.
  - **Who uses it:** Claude, when it spots an earlier misfile, and the user, on request ("move #3232 into the bag-sale conversation").
  - **Undo:** `restore WORK` undoes a move until its write lands. After that, the undo is a reverse move.

### Changed
- **Scheduled chains arm early (R14).** A chain run arms the next run right after its stale and hours checks, before refreshing, so a run that dies midway no longer stops the schedule. The run's end only records whether Chrome was reached (`misses`), and only while it still owns the chain. Runs start `every` minus 3 minutes apart (about 57 minutes for hourly), counted from each run's start, so the prompt cache stays warm. An early arm stuck on an approval holds up that refresh; only runs with the user present can meet one.
- **The refresh skill's `SKILL.md` is smaller** (19,847 → 18,496 bytes, with room for what's next). The helper commands, the install link, `DATES-GUESSED`, rare troubleshooting paths and `catchup.py`'s checks moved to `references/helper.md`, `references/troubleshooting.md` and `references/writing-the-build.md`. SKILL.md says where and when to read each.
- **Both `current` documents (threading and summary) share a `rev` per write.** Bootstrap catches a write that only partly landed (below), and a stale WORK is refused even within the same minute. `restore-summary` also writes `threading/current`, but only its `rev` changes.
- **A write that partly landed never leaves a page stuck.** When the two `current` documents come from different writes but still fit together, bootstrap carries on and the next write restamps both. When they don't fit, `catchup.py bootstrap --rollback` files every summary item under the conversation threading has its messages in, dropping nothing, and `relink` with the spec `{}` writes it. The restore procedure now pins `threading/current` too, and `dealEdit` refuses `index` on any conversation a move changed (`ref` instead).
- **Tests run in parallel (T6):** `npm test` takes about 1.5 minutes instead of 12.
  - The sim's 42 cases each run in their own browser context (`SIM_JOBS`), and the page sections each run in their own process (`PAGE_JOBS`).
  - The Python suites run beside the sim.
  - The same 480 checks run, each case's lines print together, and a failure still fails the run.

### Fixed
- A refresh that finds nothing new again builds messages an earlier run imported but didn't build, even when the conversation reuses its working folder without bootstrapping. The SKILL.md trim had briefly narrowed this condition; caught in review.

### Review
- An independent review of the release and a separate adversarial review of `move` found real defects, all fixed before merge, each with a test that fails without the fix:
  - a move followed guessed links and dragged the rest of a conversation along;
  - a partly applied move went undetected;
  - a `dealEdit` index could mark the wrong deal sold after a move;
  - the claims gate depended on a field setup never filled;
  - raffle spots were flagged as claims;
  - there was no way to correct a claim;
  - common closing phrasings were missed;
  - the cadence ran 5 minutes early.
- Filed: R18 (a run still going when the next one fires), F21 (a standalone move takes no bullets), F22 (the page showing a deal's status; built in 1.24.0) and C8 (`tools/sync.py` leaves files open).

## [1.22.0] - 2026-11-12
**Photos stored as they upload, Ask Claude over long histories, and update notices** (BACKLOG R2, F6 and R4, F5; B50). MINOR: new page behavior and refresh procedure changes. Page **`PAGE_VERSION` 2.7** (from 2.6); the helper stays 2.0. No re-setup: Claude republishes your page on its next refresh.

### Added
- **Photos are stored as they upload (R2).** After the messages are saved, the page uploads photos one at a time and indexes each one the moment it lands, so a page tab closed mid-upload loses at most the photo in flight. What's left is recorded as owed (a `null` slot, counted in `meta/chat.photosOwed` `{n, fromI, toI, at}`), and a re-paste uploads only that. Photos stay the original files.
- **`refresh/lastImport` shows progress:** `state:"uploading"` with a heartbeat (`beat`, every 10 s, which also renews a 60 s import lease) and `photos.done` of `photos.todo`, then `done` or `partial` with a `stop` code (`rate_limited`, `unavailable`, `timeout`, `lease`, `index`, `auth`, `quota`, `no_assets`), or `refused`/`failed`. New fields: `photos`, `stored` `[{i,k,id}]`, `owed`, `gaveUp`, `usage`, `backfill`. The toast says "Storing photos n/N… keep this tab open", and a second paste meanwhile says "Still storing photos from the last paste" and changes nothing.
- **Backfill:** the next refresh picks owed photos up by itself, scanning from just before the first one, up to 300 messages behind the newest (an existing `full{stops, base}` scan; no helper change). The page gives up on owed photos older than that and the message and `gaveUp` report them.
- **Photo storage:** each import records the page's asset usage (`refresh/lastImport.usage`, `meta/chat.assetUsage`: files and bytes against claude.ai's 5,000 files and 1 GiB). From 80% of either the page shows a calm warning under the status line (also from a fresh listing when it opens) and the toast repeats it; Claude's report says it too.
- **`references/photos.md`** (refresh skill): Waiting (read `refresh/lastImport`, wait while the heartbeat moves, at most 10 minutes; stall = two of Claude's reads at least 60 s apart with the same beat; never close the page tab while uploads run; a rule for every `state` and `stop`), Backfill, Looking (every new photo is still opened, from the `stored` lists), Storage, and Cleanup: only when the user asks, it lists files no photo document references and copies of stored photos (same SHA-256), reports the counts, deletes only after the user confirms, and never deletes a file any `photos` document references.
- **Ask Claude over long histories (BACKLOG F6; R4 is now done).** Ask, Views and range summaries share one prompt budget, measured in UTF-8 bytes against the runtime's own cap (`sample.limits().maxPromptBytes`, never more than 262,144; 262,144 when `limits` is missing, fails, hangs past a second or answers nonsense), less a 4 KiB margin. What doesn't fit word for word goes in as **older history**: one line per conversation, newest first (its outcome from the summary, from a range summary the page wrote, or "no summary; N messages from …"), then one line per day ("[#a–#b, Oct 3] 460 messages. Busiest: …") for everything the conversation lines leave out, back to the first stored message: every older message is in a day line or its own conversation's line. Every line starts with the stored messages it covers, so a citation of any number opens that message. With "include older" checked, summaries take up to 35% of the prompt (20% otherwise), and what they don't need goes back to messages. If even the day lines don't fit, the prompt says "Nothing before #N is included."
- **A note under each answer and built view** says what Claude read: "Read #6850–#6999 word for word.", "Read #5432–#6999 word for word (Nov 8–12). Older than #5432: summaries only." or "Your window has 3,200 messages: read the newest 1,853 word for word (#5147–#6999), the rest as summaries." `qa/*` and `views/*` save it as `sent: {from, to, sumFrom, afterFrom}` (where older and newer summaries start), so a later Claude reading them knows when an answer rested on summaries. Earlier questions and saved views show it.
- `npm run test:perf` (`tests/perf.js`, not in `npm test` or CI) prints render and Ask timings at 6,400, 25,000 and 50,000 synthetic messages (EXPERIMENTS.md §14): an "include older" Ask packs in under 25 ms at 50,000.
- **"Update available" notices on the page (BACKLOG F5).** The page can't see the helper (it lives in the facebook.com tab) and can't fetch GitHub releases, so Claude now writes **`meta/chat.versions`** with every `lastRefresh`: `page` and `helper` (what that refresh's skill ships), `refresh` (a copy of `lastRefresh`) and `browsers` (one entry per Chrome, by its name: the helper read there, or `"none"` when Claude injected it, and when). The page compares it with its own `PAGE_VERSION` and `pageVersion` and shows at most one calm line per issue under the status line, each with Dismiss:
  - this tab is an older copy of the page (reload it);
  - a newer page is waiting (the last republish didn't land; Claude puts it in place on the next refresh);
  - an older copy of the skill ran the last refresh: it wrote a lower `versions.page`, or `lastRefresh` without `versions` (any copy from before this release, such as an uploaded skill or an old scheduled task); update the plugin (claude.ai or Claude Desktop: Customize › Plugins; Claude Code: `/plugin`) and remove uploaded copies. Not shown while a refresh is running;
  - a Chrome ran a helper below 1.5, which can't update itself (install once from the link); for a Chrome that didn't run the last refresh, the line says the day it was last used;
  - the Chrome of the last refresh ran a self-updating helper (1.5+) that is behind the release, flagged right away (not for a Chrome used before, which has most likely updated itself since).
  - `"Chrome"`, the key a run with no browser name writes, counts only while it's the newest entry, so one browser never gets two lines.
  - Chromes not used for a refresh in 30 days are left out; `"none"` and versions it can't read show nothing.
  - Dismissals stay in that browser's `localStorage`, keyed to the version that would fix it, so the next release brings the notice back; with storage blocked, Dismiss works for that page load. The page writes nothing to the database.

### Changed
- **`photos/index` is split into 500-message block documents `photos/b<start>`** (`byK[i][k]` = `/_blob/<id>`, `null` owed, or `{e}` given up; `gifs`). The old `photos/index` is read, merged under the blocks, and never written again, so nothing needs migrating, and it can no longer outgrow the 256 KiB cap (a block of 500 messages with 4 photos each is about 96 KB).
- **Each upload error code has its own handling:** only `store_unavailable` retries once (`upstream_error`, which includes an unanswered call, `transform_error` and unknown codes stop with "paste again": a retry could store a photo twice); `rate_limited` waits 30 s and retries once, then says "wait 2 minutes, then paste again"; `too_large`, `unsupported_type` and `invalid_request` give that photo up and go on; `quota_or_state` says the page's storage is full (with the usage) or the page is unpublished or being deleted, and never "paste again"; `upstream_auth` says to reload; a hung upload times out after 90 s and its late answer is ignored. Before, the page stopped at the first failure and always said "paste again".
- SKILL.md (refresh): step 3 points at `photos.md` › Backfill when `meta/chat.photosOwed` is set; step 4 says never to close the page tab until `photos.md` › Waiting says so; step 5 closes it unless Waiting says to leave it open, no longer fetches `photos/index`, and looks at photos by `photos.md` › Looking. The database line reads `photos/*`. `troubleshooting.md` › Import toasts sends every photo toast to `photos.md` and now has entries for the refusals ("Nothing saved."), "Import failed: …" and the read-back failure. `references/database.md` documents `photos/b<start>`, the old `photos/index`, `meta/chat.photosOwed`, `meta/chat.assetUsage` and every `refresh/lastImport` field.
- Docs: BACKLOG (R2 done; R13 filed: the 5,000-file limit, the owner's page at 715 files and about 55 a day; R15 filed: photos the helper couldn't fetch aren't recorded as owed; R16 filed: backfill captures can shift a photo's slot and fetch every photo again), ARCHITECTURE, DECISIONS, LEARNINGS, EXPERIMENTS §15, STATUS.
- **"Include older messages" works at any size.** It sent every stored message and failed past about 2,100 messages ("Too much chat to send at once. Uncheck older messages."), as did a window of 3 or more days and Views on it. The prompt now says which numbers are word for word and which are summaries, and asks Claude to say when a point comes from a summary and which messages to open. The checkbox reads "(newest word for word, older as summaries)", and the Ask header says Claude reads as much as fits.
- **Chat turns** sent with a question: the last 9 at most, the oldest pairs dropped while they take more than a quarter of the cap; the instructions always stay. A question over half the cap isn't sent: "That question is too long to send. Shorten it."
- **On `prompt_too_large`** (nothing was sent), Ask and Views retry once with 80% of the bytes just sent, and the note adds "(sent a smaller set: the first was too large)". A second refusal says "Too much to send at once, even trimmed. Tell Claude in chat if this repeats."
- **A range summary too long for one request** (a date range before `summary.fromI`) is refused before any call, with no button: "This span has 2,800 messages, more than Claude can read at once (about 1,990 fit). Pick a shorter span: from Mon Oct 27, 3:10 PM through the same end fits."
- `references/database.md` (and setup's copy): a line for `sent` on `qa/*` and `views/*`. No change to `SKILL.md` or `catchup.py`.
- BACKLOG: F6 and R4 done; deferred with their triggers: F15 (page "Show older messages" by day), F16 (per-day digests written during refresh), F17 (a two-step or tool-using Ask), F18 (splitting long range summaries).
- **The page-version check goes both ways.** SKILL.md sends Claude to `references/updating-the-page.md` whenever `pageVersion` differs from the skill's `PAGE_VERSION`. Older: republish as before, now writing `{pageVersion, versions:{page}}` in one update. Newer (this copy of the skill is older than the one that published the page): never republish or lower `pageVersion`, and say in the report, scheduled runs included, to update the plugin. With the same major it carries on with the run; with a newer major it stops before taking the lock and writes nothing. Setup's reuse of an existing page also writes `{pageVersion, versions:{page}}` in one pinned update.
- **`catchup.py` refuses a threading or summary `layout` it doesn't know** (bootstrap, and the RUN reads of build, relink and restore-summary): "threading/current has layout 3, which this catchup.py doesn't know: a newer copy of the skill wrote it". Before, anything but 2 was read as the old single document, so an older copy could have misread a newer layout and rewritten `current`. `troubleshooting.md` says what to do.
- `references/database.md` (and setup's copy): `meta/chat.versions` on its own line, and a new Versions section with every key and when to write it. `references/helper.md`: the browser and helper named in the report also go into `versions.browsers`. `troubleshooting.md` and `catchup.py`'s "nothing left to build" message write `{lastRefresh, versions}`.
- `SKILL.md` stays under its cap at 19,847 bytes (19,771 in v1.21.0): the `meta/chat` line lists `versions` among the fields a refresh writes, the nothing-new path writes `{lastRefresh, versions}` and step 7 `{lastRefresh, coverage, versions}` (`references/database.md` › Versions) (+61 in all), the database line reads `photos/*` (+2), and step 5 leaves the page tab open when `photos.md` says so (+15).
- **Review of PR #42 (photos):** a page tab that lost its import lease to another tab writes nothing more: photos are indexed slot by slot (`update`, never a whole stale block), a refused block write renews the lease before its retry, and its heartbeat and closing `refresh/lastImport` stop. Photos upload oldest first. One import at a time per tab, from a paste or the Import button. A failed `meta/chat.photosOwed` write no longer turns a saved import into "Import failed". Owed photos on messages #0–#2, which no backfill scan can reach, are given up (`e:"no-backfill"`) and reported. The "Another import is running" time is to the second. The page's "older copy of the skill" notice and `updating-the-page.md`'s older-copy section say new photos aren't stored or seen until the plugin is updated. `photos.md`: a paste is matched by `sha` and `at`, and Cleanup isn't blocked by a dead tab's `uploading` record. Setup no longer seeds `photos/index`.

### Fixed
- **A built view's reply could pose as a method idea (B51).** The model's JSON was saved as `{kind:"view", ...v}`, so a reply with `kind:"idea"` became a method idea, which Claude acts on after each refresh. `kind` is now set last.
- **`troubleshooting.md` said the skill's version is in `VERSION`, "shipped with it" (B50).** `VERSION` is at the repo root, outside the plugin; the line now names what the skill can read (`PAGE_VERSION`, the helper's `@version`).

### Tests
- Page section `photos` (P1–P20 and the usage checks, plus a refused block write and a lab capture): the first record is `uploading`; mid-upload every landed photo is indexed and the rest owed; heartbeats rise during one slow upload and the lease moves; a tab closed after 4 uploads, then a new tab on the same store: "Another import is running" until the lease lapses, then exactly the 6 owed photos upload with no duplicate hash; a second paste; a stolen lease writes nothing more; `rate_limited` and `store_unavailable` once and twice; storage full; `too_large`; a hung upload; photos on #499 and #500 in two blocks, shown, with a live block change; the old index read (byI+byK, byI only) and never written; a full block's size; an old index near the cap (2.6 failed: "Import failed: photos/index is 262159 bytes"); the 300-message give-up; the sim's backfill and multi-photo captures; dry-run counts; no assets; usage recorded and the 80% warning by files and by bytes. `bigPaste` (P23): a 26 MB capture through a real clipboard and keystroke, 200 photos stored. Run against page 2.6 with `PAGE_FILE`, every case of new behavior fails there; only P15a/b (old index still read) passes on both.
- `standIn`: uploads scripted per call (`window.__up`: a code, a hang that answers late, a file or byte quota), 32-hex ids and a SHA-256 per upload, `list()` with usage, `delete()`, `__rt.steal()`, leases seeded from another tab, `__mcImportTune`; `paste()` now waits for a finished import and `pasteFirst()` returns the first record. Existing photo tests (first import, B17, B28, B37, the pipeline's photo #30) read the blocks.
- Sim section G: the backfill scan from before an owed photo (window #30–#54, ids line up, photo included, verify ok) and `mock_photos=N` (messages with 1–3 photos, every slot right); it writes `tests/out/sim_cap_photos.json` for P18.
- Review of PR #42, each failing on the integrated page before its fix: `review 1` (a tab whose refused block write is retried after another tab took the lease never writes its stale block over that tab's slot; slots and GIFs another writer adds survive), P8 (no heartbeat or closing `refresh/lastImport` after the lease is lost), `review 4` (a refused `photosOwed` write), `review 6` (`upstream_error` and `transform_error` not retried), `review 7` (a paste during an Import-button run), `review 8` (oldest first; `no-backfill`), P5 (the lease's time to the second; the photo in flight answers late and is the only one stored twice), P11 (the `quota_or_state` wording), `review 12` (a capture's own owed photo isn't given up). `TestPhotos` adds `test_only_store_unavailable_is_retried`, `test_waiting_and_cleanup_never_trust_a_dead_tabs_record`, `test_every_import_toast_has_a_rule`, `test_an_older_skill_says_photos_wont_be_stored`, `test_setup_seeds_no_photo_index`, and checks the `no-backfill` rule; the stand-in's injected failures can let the first n writes through (`after`).
- `TestPhotos` (tests/test_tools.py): steps 3–5 point at `photos.md`; every `state` and `stop` the page writes has a rule there; the stall (60 s) is at least 3 heartbeats and the lease, and the 10-minute wait exceeds one upload's timeout; the backfill uses the page's 300-message window; every new photo is opened; the cleanup is only on request and never deletes a referenced file; `database.md` documents the photo documents and the page never writes `photos/index`. The `meta/chat` field check also reads `- \`meta/chat.<field>\`` lines.
- New page section `history` (H1–H16): counted reads per render in every marker mode and the 4×-messages ratio (H1), each conversation scanned at most 3 times (H2), the window memo against a count from scratch through marker moves, Mark caught up, a new chunk and own mode (H3); a window that fits is sent whole with the note "Read #a–#b word for word." (H4); "include older" at a 32 KiB cap: one call within the cap, word for word one run ending at the newest, the same cut in the prompt, the note and `qa.sent`, every older message inside some summary line, lines oldest first (H5); window-only Ask and Views on a 700-message window (H6); day lines that count their day and "Nothing before #N" at 9 KiB (H7); every source of a conversation line and the stretch before `fromI` and before threading began, with duplicate range summaries giving one line (H8); turns trimmed and a 40 KiB question never sent (H9); emoji and CJK counted in bytes (H10); `limits()` missing, rejecting or nonsense, and a smaller cap (H11); one retry and never a third call (H12); a citation into the summaries opens the message with older messages on (H13); `sent` saved and listed, old rows still render (H14); a 600-message range summary refused, and the start it suggests fits (H15); 25,000 messages packed within the cap, with `lineFor` called once per line sent plus one and about 1.1 reads of `S.msgs` per message (H16; 50,000 too with `PERF=1`). H4–H16 fail on page 2.6; H1–H3 guard 1.20.1's fix.
- `history`, from the PR review: every older message is in a day line or its own conversation's line, checked by membership with conversations that share blocks and one running #50–#1900 (H5, H5b); no line or Key number reaches into the word-for-word part; an ungrouped run's dates (H7b); a long view request, a prompt with no room for messages, and a double click send nothing (H9b); emoji cut whole (H10b); `limits()` at 1e9, at 100 or never answering, and a retry smaller than what was sent (H11b, H12b); newer summaries saved as `afterFrom`, kept to 10% of the prompt, and "after your catch-up window" (H14b, H13b); B51. Each fails on the page before the fixes.
- `tests/synth.py page` takes `--from-i K` and `--range-summary LO HI`; existing callers are unchanged. `pipeline`'s Ask check follows the new `MESSAGES (oldest first):` heading. `test_tools`: database.md documents `sent` on its own line, and the page saves it.
- New page section `notices` (U1–U20): each notice and its wording, number-by-number comparison (10.0 > 2.x, "2.7.0" = "2.7"), the running-refresh rule (hidden while running, back without a reload when done or stale), the 30-day window, unreadable or malformed versions, the fixed order, Dismiss (writes nothing, survives a reload, returns when the version changes), `localStorage` blocked, live updates, a browser name with markup shown as text, phone width (390 px), dark mode tokens, no database, and the last release's page reading data that has `versions`. The tests read `PAGE_VERSION` from the page. 41 of the section's 42 checks fail on page 2.6; the 42nd is the backward-compatibility check, which runs the old page itself. The stand-in runtime gains a `noDb` switch.
- `test_tools.TestUpdateNotice`: every `versions` key the page reads is documented in `database.md` › Versions (and its 30-day window), `lastRefresh` is always written with `versions`, the page-version check goes both ways, the self-update threshold (1.5) matches `helper.md` and the changelog's first helper with `@updateURL`, one install URL in the page, `helper.md` records the browser, and the page never writes `versions`. `test_catchup`: bootstrap ignores `versions`.

## [1.21.0] - 2026-11-12
**Scheduling without hard-coded tool names, and only ever one schedule** (BACKLOG R6). MINOR: setup and refresh procedure changes. Page and helper unchanged (`PAGE_VERSION` 2.5, helper 2.0). No re-setup: an existing schedule (`mode` `"A"`, `"B"`, `"loop"` or any other older value) keeps running exactly as its own prompt says until the user switches it from a refresh they type. A page with no stored `schedule` (the first setups stored none) counts as an older chain.

### Added
- New `references/scheduling.md` in the refresh skill (setup carries a copy, kept by `npm run sync`): the scheduling tools by what they do, with the names seen in each Claude app as of November 2026. Claude uses only a tool it can see in its tool list, and it's the only file in the plugin that names one.
- `refresh/schedule` `{armId, nextAt, tool, lastRunAt, misses, problem, switchAskedAt}`: the schedule's live state, in its own document so arming never collides with a build's pinned `meta/chat` writes. Writes create it when it's missing; no `nextAt` means no chain is armed. Setup creates it for every choice.
- **A token in every scheduled message.** Chain follow-ups say `Scheduled catch-up run (chain <armId>)` and recurring prompts `Scheduled catch-up run (recurring <armId>)`. Only the message whose token matches `refresh/schedule.armId` runs. Duplicate, late or superseded deliveries, and tasks left over after a stop or change, stop without doing anything. Arming writes the new token with `if_version` before calling the tool. A refused write is read again, and arming stops only if another session's token is there; otherwise it retries. The token is the UTC time plus 4 random characters. A message is scheduled if it starts "Scheduled catch-up run", names the page URL, `chatUrl` or thread id, or asks to schedule a run (a typed request never contains those). A stale run writes nothing; `lastRunAt` is written only after the stale check, which a refused `lastRunAt` write repeats.
- After a refresh the user typed in the conversation (never a stored prompt or follow-up; not on a first run, and not when the refresh lost the lock): scheduling problems and scheduled runs that couldn't reach Chrome are reported (then cleared). A chain found stopped is restarted from that conversation **only if the user says yes**: now inside the chosen hours, `nextAt` missing or more than 30 minutes past, and no run going. A failed arm clears `nextAt` (only if no newer arm has happened) and says so, so the offer comes right away. A recurring task that has gone quiet since the current window opened is checked. A scheduled run never asks.
- **Older schedules** (before v1.21): `"B"` is a recurring task; `"A"`, `"loop"` or anything else is a chain or loop. So is no stored `schedule`. Their scheduled runs do what their own message says ("reschedule" included), with no conversion and no question; only an explicit `"manual"` makes them stale. The first time the user types a refresh request, Claude explains once that scheduling moved to a new scheme and asks whether to switch; `switchAskedAt` is written once they answer. On yes, Claude cancels the old follow-up, task or cron with a visible tool. A recurring task or cron it can't cancel is deleted by the user first; an old chain switches at once and ends at its next follow-up. Then Claude arms the new chain. Arm's last step sets `mode:"chain"` only for an older or missing mode and only while its token is still current, so it never undoes a stop or change. No restart is ever offered from `lastRefresh`.
- The Claude Code CLI is a supported scheduling surface (one-time `CronCreate` follow-ups), with a warning that the session must stay open.
- Requirements (setup skill and README): the Claude Desktop app must be open on the computer when Claude runs from anywhere else. The page's own wording waits for the next page change (BACKLOG R10).

### Changed
- Setup's Scheduling is a ladder:
  1. A one-time follow-up into this conversation.
  2. Otherwise a recurring task tied to this computer, kept only if the tool's result confirms the tie. If it doesn't, Claude disables it (or asks the user to delete it), stores a new token, and the user creates the task in the app with "Require this computer" on.
  3. Otherwise manual.

  `mode` is `"chain"`, `"recurring"` or `"manual"`. Setup seeds `schedule` as manual until its last step sets the real one, does Stop or change first when re-run on a page that has a schedule, and clears a `problem` a failed choice 1 left.
- A follow-up is armed `every` minus 5 minutes after a run, so it lands while the conversation's cached context is warm. An overnight arm is capped at the tool's longest delay; that run lands outside the hours and arms again. Runs that can't reach Chrome keep the chosen interval (no backoff); runs outside the hours keep `misses` as it is.
- `hours` is `{from, to}` (`"HH:MM"` in `tz`): the start is included and the end excluded. A window can wrap past midnight, a run up to 5 minutes early counts as inside, and no `hours` means all day.
- Setup's "Change or stop the schedule" goes to the new Stop or change step. It sets `mode` and clears the token, so every old follow-up and task goes stale, and it cancels them where a tool allows. A recurring task that can't be cancelled is deleted by the user. An older mode's recurring task or cron is cancelled (or deleted by the user) before a new one starts; an old chain ends at its next follow-up. "Stop scheduled refreshes" replaces "stop the loop" (both work).
- The refresh skill's Scheduled runs section names no tools. It sends Claude to the reference before anything else, Before each run included, and after a refresh the user asked for unless the schedule is manual. Step 1: a scheduled run that loses the lock still reschedules. The Database section names `refresh/schedule`. `SKILL.md` is 19,771 bytes.
- `references/database.md` (and setup's copy): `meta/chat.schedule`'s shape and `refresh/schedule`. The outbox line now says `references/outbox.md` is the refresh skill's, since setup's copy can't open it. `references/first-run.md`: the first run skips the schedule check.

### Removed
- The agent-created `requires_local_device` task that could silently run in the cloud only, and the "if the first run can't reach Chrome, switch to Option A" fallback.

### Tests
- `test_tools.TestScheduling` (34 tests). Each asserts the specific rule in its step: tool names only in the reference; the reference shared with setup and every file a setup copy names present there; tokens in both templates; the stale conditions; the re-read in Arm step 1; the pinned write and the refusal re-read; the mode write after the tool call; failed arms visible; outside hours and the longest delay; no backoff; misses counted, reported and cleared; older runs following their prompt; the older-schedule switch; the dead-chain question; a missing `refresh/schedule`; unique tokens; hours, time formats and the quiet check; Stop or change; the CLI; the Desktop requirement; how a scheduled message is recognized and the typed-request guard; `lastRunAt` only after the stale check; setup re-run stops the old schedule first; a refused lock still reschedules; the reference under 8,500 bytes.
- **Mutation check:** each of 72 key rules was removed or broken, one at a time, in both copies of the reference. In every case a named `TestScheduling` test failed. The list is in PR #39.
## [1.20.1] - 2026-11-12
**Date-range mode no longer stalls the page** (BACKLOG R4, first part). PATCH: a fix with no new behavior. Page **`PAGE_VERSION` 2.6** (from 2.5); the helper stays 2.0.

### Fixed
- **Date-range catch-up mode was quadratic.** `inWin()` worked the window out again for every message and every citation, each time looping over every stored message: 5–6 s per update and about 20 s to load at 6,400 messages, and growing with the square of the history. The window is now worked out once per message list and marker (both are only ever replaced, never changed in place), and conversation lookups by id use a map instead of scanning the list.

### Tests
- New page section `speed`: in date-range mode at 1,500 and 6,000 synthetic messages, a full render works the window out at most twice, and moving the marker still moves the window. Counted, not timed, so it can't flake. On 1.20.0's page the same render worked it out 7,292 and 30,817 times.
- New page section `standIn` checks the test runtime itself. Its `update` now merges nested objects and replaces arrays (and drops `{__delete__: true}` fields), in page writes and in Claude's batches, as the real runtime does; it was a shallow merge. Its `sample` gains `limits()` and enforces the prompt cap in UTF-8 bytes (`prompt_too_large`), with switches for a missing, failing or nonsense `limits()`. The whole suite passes on both.

## [1.20.0] - 2026-11-12
**Helper 2.0: Reply on photo-only messages, warnings instead of silent misreads, full names on every message, and an opt-in `post`** (GitHub issue #32 §1, §2 and §5; BACKLOG R3, B41, B48, B49, F12, F13). MINOR: new helper behavior and skill procedure changes. Helper **2.0** (from 1.9), page **`PAGE_VERSION` 2.5** (its jump bookmarklet is generated from the helper). No re-setup; installed helpers (1.5+) update themselves from this release.

### Added
- **Reply on a photo-only message (B48, #32 §2).** Such a message has no "Reply to this message" button on its hover toolbar. `jump{reply:true}` now opens its **More actions** menu and clicks "Reply", so queued replies to photos post, and the page's Reply links open the box on them too. SKILL.md's allowed clicks name More actions › Reply when posting an approved reply.
- **Opt-in `post` (F13, #32 §1, option B).** `post{mid,to,snip,text,helperPost:true}` posts one queued reply in one bridge call: it opens Reply, checks the "Replying to …" bar against `to` and `snip` and that the box is empty, types the text with shift+Enter between lines (Messenger's editor drops newlines from `insertText`), checks the bar again, presses Enter, and waits up to 15 s for the message. It returns `{sent:true, mid, at}` or a precise error. Only `unconfirmed` means some of the reply may have gone out; every other error means the helper checked that nothing was sent. **Off by default:** it refuses without `helperPost:true`, which Claude passes only when `meta/chat.helperPost` is true, and the user turns that on by asking Claude. No link, URL hash or page can reach it. New `references/posting-with-helper.md` maps every result to the outbox states, following v1.18.0's posting steps: `sending` before; then `sent`, `failed`, or left `sending` for the next run's check. It never starts `post` twice for a row, and a lost result counts as `unconfirmed`. `references/outbox.md` › Posting now points there when `helperPost` is on.
- **Warnings (R3, option B).** `selfcheck` and the scan's result (`warn`, also in `mc_result.warn`) now warn instead of misreading silently: reply links without an "X replied to Y" line; "Original message:" quotes without reply links; photo links with no Facebook image; times going backwards or into the future across the window (catches time-only labels that aren't today; one hour back is allowed for clock changes); one shown name with full names that don't share a first name (two Bens are fine); no full names at all; a page language that isn't English (named; reading continues); a 24-hour clock.
- **Scan results report `top`** (reached the start of the chat) and **`scroller`** (how the list was found).
- **Two connected Chromes (F12, #32 §5).** Step 2 picks by `references/helper.md` › Which Chrome: the one this session uses, otherwise ask the user, recommending the newest helper (Claude in Chrome forbids picking for them); every report names the browser and helper version.
- New `references/helper.md`: which Chrome, helper versions, what each warning means, stalls and `top`, and injecting without the helper (moved out of SKILL.md).

### Changed
- **Full names on every message (B41).** Messenger shows the avatar once per run of messages from one sender; the scan gives each avatar's name to its own group (the messages since the previous avatar), so two people shown alike never borrow each other's. `references/people.md`: each refresh reports when full names aren't captured and while the one-time scan is pending, and the scan runs every refresh until it succeeds, so it starts by itself once the helper is 1.7+. Step 8 also sends Claude there when new messages from others carry no `fn`.
- **A reply whose "X replied to Y" line can't be read is never linked** (`perr:"noreplyline"`); helper 1.9 accepted whatever message took focus. `catchup.py` prints it as `CHECK reply with no readable reply line`, not a GUESS.
- **24-hour times are read** ("17:52", "3 Nov 2026 17:52") and stored as 12-hour `t`, with a warning.
- **The scroller is the nearest scrollable ancestor of a message that holds nearly all of the log's messages**; otherwise helper 1.9's rule (the first scrollable element in the chat log), reported as `scroller`.
- **Stalls (B49, #32 §5).** A scan or verify with nothing new for 30 s returns `err:"stalled"`, or `err:"top-spinner"` when a loading spinner stays at the top (retry once: `references/helper.md`), instead of hanging; the people scan stops too. The top of the chat needs 8 tries and 12 s with nothing loaded and no visible loading spinner outside the messages, so a slow load no longer truncates a first run; a scan with stops that reaches the top says so. SKILL.md notes that the first poll after `full` often fails with "Inspected target navigated", which is expected.
- `references/outbox.md` › Posting: call 1 waits after focusing the box and again before checking it (with Lexical, text typed the instant the box gets focus is dropped, and inserted text shows a moment later).
- `SKILL.md` stays under its cap (19,761 bytes, down from 19,865): the helper version notices and the injection steps moved to `references/helper.md`.
- `references/database.md` (and setup's copy): `meta/chat.helperPost`.

### Tests
- The mock Messenger has a hover toolbar ("Reply to this message", or More actions › Reply on photo-only messages), a composer with a "Replying to …" bar where Enter posts, running **Lexical core** (`lexical` 0.52.0, a new devDependency served by `tests/run.js`) with `@lexical/plain-text`'s commands and Messenger's Enter-sends rule, and modes for each failure: another page language, 24-hour times, time-only labels across midnight, a stalled scan, an inner scroller, a photo link with no image, reworded reply lines, runs with one avatar, a wrong avatar, and a composer that ignores synthetic keys.
- Every sim context now starts at 12:00 today, local time (Playwright's clock; time flows on), so the mock's time-only labels (9:25–11:20 AM) are always in the past, whatever time the tests run.
- Sim section E (warnings in their modes, quiet on the normal mock, the `perr` guard, scroller path and a nested scroller, stalls with and without a spinner, progress bars inside messages, people and verify on a spinner, `top`, full names across runs and two Bens back to back) and F (More actions with a missing or stale menu, `post` refusals that close the reply bar, multi-line posting, a shift+Enter taken as Enter, a bar that moves while typing, a concurrent Reply link, a second post, stage records, synthetic keys ignored, outbox.md's call 1 on an unfocused box, URL hashes can't post), plus A1/A4 checks on `warn` and `top`. New mock modes: `shiftsends`, `nested`, `msgbar`, `stall=stuck`, `noreplymenu`, `stalemenu`, `retarget`, `twobens`, `nofocus`; the reply bar has a cancel button and a click outside a menu closes it. `test_catchup`: `test_noreplyline_is_a_check_not_a_guess`. The key ones fail on helper 1.9. `test_tools.TestHelper2`: the opt-in, every `post` result mapped to an outbox state, only `unconfirmed` may have sent and it's never retried (no Return, no second post, a lost result counts the same), the user's draft is never cleared, no `entered:false` after a key, the jump code never types or sends, the allowed click, stall and navigation notes, browsers and warnings reaching the report, and B41's reporting and retry.

### Review of PR #38
An independent review with experiments against the mock found these before merging. Each has a test that failed before its fix:
- **High: `post` could send part of a reply and then report nothing sent.** When Messenger takes a scripted shift+Enter as Enter, the first line goes out. Now `post` checks after each shift+Enter, says `unconfirmed` with `entered:true` whenever something may be out, and the doc never retries or presses Return after such a result.
- A progress bar inside a message (a poll, a voice clip), or a hidden one, no longer blocks finding the top of the chat. A spinner that stays at the top is `top-spinner`.
- `busy` is now `post-running`, `scan-running` or `jump-running`; the post's stage is recorded before each key.
- A message in its own small scrolling box no longer passes for the message list. It had cut a first run of 100 to 25.
- Refusals cancel the reply bar the post opened. A failed More actions menu is closed, and only the menu just opened is searched. The user's draft is left alone.
- `post` refuses while a page Reply link is jumping, and checks the reply bar again just before Enter.
- Each avatar names only its own group of messages.

### Needs a live check
- That Messenger accepts the helper's synthetic Enter and shift+Enter (Lexical itself does in Chromium; Messenger's own handlers are unknown). If not, `post` reports `enter-not-accepted` or `linebreak-not-accepted` and sends nothing.
- That photo-only messages' menu is `[aria-label="More actions"]` › "Reply" as reported, a run's avatar sits on one of its messages, and the loading spinner is a `[role="progressbar"]`.

## [1.19.0] - 2026-11-12
**The Messages view: a person's bubbles as one block, your place kept, and the message a conversation answers** (BACKLOG B39, B40, B42). MINOR: page `PAGE_VERSION` 2.4, so Claude republishes the page on the next refresh. Helper, skills, `catchup.py` and the database layout unchanged.

### Changed
- **A person's bubbles read as one block, as in Messenger (B42).** Messenger stores each bubble as its own message, so a text and the photo sent a minute later showed as two full rows, the second labelled "… continues". Now a run of bubbles from the same sender, each at most 5 minutes after the last and linked as "continues" by threading, is one block: one header (name, time), each bubble's text or photos beneath it, its number kept but quiet.
  - **Every message's actions show only when you want them, as in Messenger.** Each message, and each bubble in a block, keeps its own "Reply in Messenger", "Open photo" and "Reply here". With a mouse they appear in a small bar when you hover it; with a keyboard, when Tab reaches them (with a visible focus ring); on a phone, when you tap it. Link previews, reactions, the "reply queued" chip and an open "Reply here" composer stay visible.
  - Replies to any bubble nest under the block. Search, jumps and `#n` links still find each bubble. It works in the timeline, the threaded layout and the Summary's "Show the thread".
  - The Messages filter takes `#123` to find message 123.

### Fixed
- **Queuing a reply no longer closes the conversation and jumps the page (B39).** Every outbox change used to rebuild the Summary and Messages tabs, and the rebuild reopened only the first four conversations. Now:
  - an outbox change only refills the "reply queued" chips and the "Your replies" list, and closes the composer whose reply was queued
  - the Messages tab remembers which conversations you opened or closed
  - every other rebuild from new data (a refresh's chunks, threading, the summary, photos, names) keeps the message you were replying to, or the row at the top of the screen, where it was. Chromium anchors scrolling itself; Safari doesn't, so this matters most there.
- **A conversation that starts with a reply shows what it replies to (B40).** When threading put a reply in a new conversation, the message it answered was only a "reply to #n" chip. The conversation now opens with that message itself, quoted and set apart (indented, a left rule, a muted background): which conversation it's in and "Show #n →" (a jump), then its sender, time, full text and photos. If it was sent as a run of bubbles, such as a text and the photo after it, the whole run shows as one block. Also when a conversation started before the catch-up window. A parent that isn't stored shows what the reply quotes and says it isn't stored. In the Messages tab and on Summary cards; it works on pages already built, with no change to the refresh.
- A jump made while a typed filter was still waiting to apply could be redrawn over.
- The Summary redraws when photos arrive, so its snippets and context blocks show them.

### Tests
- Page: `messagesView` (30 checks): the block, its single header and quiet numbers; a reply nesting under it; an 8-minute gap and a different sender kept apart; hover and keyboard focus showing only that bubble's actions; "Reply here" on the second bubble queuing a reply to it; the `#n` link and the filter finding each bubble, threaded and in the timeline; the Summary thread; a phone (tap shows the actions, no sideways scroll); every row hiding its actions until hover, Tab or tap (with a visible focus ring), and an open composer staying visible; the context block with the parent's full text, time and photo run, its jump, a parent that isn't stored, and its Summary card; the reader's place through a queued reply, a new chunk and a threading update, with Chromium's own scroll anchoring off. Each fails on v1.17's page, except the ones that guard against regressions: rows kept apart, no context line where none belongs, "Reply here" on the right message, no sideways scroll and no page errors.
- The layout test compares the old layout with the last release's page by what it shows (the header, the Summary cards and every message's number, text and photos) rather than exact text, since rows are now grouped.
- `ONLY=section,...` runs some page-test sections.

## [1.18.1] - 2026-11-12
**Restore what pre-1.17 refreshes dropped from the summary** (BACKLOG F10, GitHub issue #32 §4). PATCH: a tool and a reference file; a normal refresh is unchanged. Page and helper unchanged.

### Added
- **`catchup.py restore-summary WORK RUN BACKUPDIR [DECISIONS] [--dry-run]`** joins the summary copy a session saved in the page's `backups` collection (refusing missing or mismatched parts) and adds back what the stored summary lacks:
  - missing conversations; old string synopses become one bullet per sentence, as the page shows them
  - a conversation that's still there, or was started again because it continued, gets the backup's bullets in front of its own (no duplicates) and its empty tag, outcome or key filled in
  - missing answers, deals and mentions, each back where it was in its list (a deal edited since counts as present)
  - `summary.fromI` moved back to the backup's, or removed when the summary then covers everything
  - `--dry-run` prints only counts. The backup's open questions come back only as DECISIONS says: without it, they're written to `RUN/out/restore-open.json` with the later messages in their conversations, and nothing else is written.
  - it writes through the block layout like a build: manifest, pins, cleanup, size check, WORK advanced and `restore WORK` to undo it. A second run restores nothing.
- **`references/restoring-a-summary.md`** (named from `troubleshooting.md`): the run lock, the fetch, the dry run the user confirms, the open-question decisions, the pinned write, the check afterwards, what to tell the user, and the backup kept until the user decides.
- `references/database.md` documents `backups/*` and what `fromI` means.

### Fixed
- **A build that gave bullets to a conversation with an old string synopsis crashed** (BACKLOG B47): the string is now split into bullets as the page shows it first. Older bullets with no refs (from such strings) no longer fail a build's checks; a new bullet still needs refs.

## [1.18.0] - 2026-11-12
**Queued replies post in about 3 calls instead of 6, multi-line replies post, and `sentAt` is the real time** (issue #32 §1, §3 and §5; BACKLOG F11, B45, B46, and G6). MINOR: Claude follows a new posting procedure. Skill text and tests only: no page or helper change (`PAGE_VERSION` 2.3, helper 1.9).

### Changed
- **`references/outbox.md` › Posting** (F11, issue #32 §1, option A): about 3 calls per reply, every safety check kept.
  1. One JS call starts `jump`, waits for the tip, checks the "Replying to …" bar, the snip and the empty box, then types the first line.
  2. One DB batch writes the earlier rows' outcomes and this row's `sending`, all pinned with `if_version`.
  3. One browser batch types any later lines, runs the check, presses Return and runs the confirm.
  - A row's `sent` lands with the next row's `sending`, and a confirm that can't see the message stops posting for the run, so a crash leaves at most one row in `sending`; the existing settle check handles it.
  - The check throws and takes the focus off the box when the box doesn't match the reply, so Return never sends it. The confirm only accepts a message that wasn't on screen before Return.
  - On the owner's page, replies took about 45–66 s each.
- **Multi-line replies** (B45, issue #32 §3, option A): each later line is typed after shift+Return, since Messenger's editor drops line breaks inside inserted text, and the box is compared with the reply with whitespace collapsed. The page keeps what the user wrote.
- **`sentAt`** (B46, issue #32 §5): the clock time at confirm, or the saved message's time when a row is settled on a later refresh. Every `sent` write sets both `sentAt` and `sentMid`, including when the user says it went out.
- **New rules:** a row with a null `mid` is marked `failed` ("no Messenger id"); a refused `sending` write means the user cancelled it on the page, and their Cancel wins; failed rows aren't retried, so the user queues a new reply.
- **`references/database.md`** (G6; setup's copy too): an `outbox/r<ms>` line with every field, who writes it, and the state transitions; `meta/chat.coverage` defined. `references/open-message.md` says how to queue a reply with the page's fields.

### Tests
- `tests/composer.sim.js` (run by `npm run test:sim` after `sim.js`) runs `outbox.md`'s three code blocks word for word on `tests/mock/composer.html`, a stand-in for Messenger's composer that drops line breaks the way Lexical does, with the real helper's `jump`. It covers a multi-line reply sent with its paragraphs, a box that doesn't match (Return sends nothing), a bar for another message, and a message that can't be found.
- `tests/test_tools.py`: `TestOutboxPosting` (the 3-call order, multi-line steps, `sentAt` and `sentMid`, null `mid`, the pinned `sending` write, no retries); the page's three outbox writes against database.md's outbox line; open-message.md queues with the page's fields; `coverage` is defined; the `meta/chat` fields test starts from each `doc("meta/chat")` write.

## [1.17.1] - 2026-11-12
**Fixes from the first live refresh on 1.17.0** (BACKLOG B44, GitHub issue #33). PATCH: page, helper and database layout unchanged.

### Fixed
- **Conversation ids used twice no longer stop the conversion.** `bootstrap` renames the second conversation (its id plus its first message number) and says so in its output; the summary stays with the first. A summary with an id used twice stops bootstrap with what to do instead of failing later as an "internal error".
- **Chunk names come from the stored chunks.** Bootstrap's "stored but not built yet" line and build's "RUN is missing" line named chunks by arithmetic (`i // chunkSize * chunkSize`), which is wrong on pages whose chunks start where imports landed. `open-message.md` and `troubleshooting.md` now look a message's chunk up by `start`.
- **The refresh skill's full description loads again.** It was unquoted YAML, so ` #123` started a comment and Claude saw it cut off at "open. Both skills' descriptions are quoted, and a test checks them.

### Added
- BACKLOG F10: restore the summary items pre-1.17 refreshes dropped (issue #32 §4), with the owner's decisions.

## [1.17.0] - 2026-11-11
**Threading and summary fit the database at any size, and nothing is dropped** (BACKLOG B43, P1). MINOR: both are now stored as collections of block documents. No re-setup: a page converts on its next refresh, and the page still reads the old layout.

### Why
- An artifact database document holds at most 256 KiB (262,144 bytes). On the owner's page on Nov 11, `threading/current` was 185.6 KB and growing about 20 KB a day, so it would be full in about 3 days, after which every refresh's step-7 write would fail. `summary/current` had reached 249 KB, and refresh sessions had improvised a rolling window: they dropped older conversations and wrote an undocumented `fromI` (2797). Those summaries are lost. `catchup.py` never split or pruned anything.

### Changed
- **Layout:** `threading` and `summary` are collections. Each `current` document names its block documents (`blocks`), one per 1,000 messages:
  - threading links and members go to the block of their message, and a conversation's title to the block of its first message
  - the summary keeps recent items in `current` (`activeFrom`); older conversations, open questions, answers, mentions and deals go to the block of their messages, and a conversation's older bullets to the blocks they cite
  - merged, they are exactly the old single documents, order included. Details: `references/database.md`.
- **Safe to interrupt:** a block's id carries a hash of its content, so a changed block is a new document that `current` switches to in the same batch, and the old one is deleted afterwards. A run that stops partway changes nothing the page reads, and a retry finds the blocks it already wrote. Only documents shaped like blocks are ever deleted.
- **`catchup.py`:**
  - `bootstrap` reads either layout (it now takes the whole `threading` and `summary` collections)
  - `build` writes only the documents that changed, plus `RUN/out/manifest.json`: the batches to send (at most 48 documents and 900 KiB each, inside the tool's 50 writes and 1 MiB), which writes to pin, and which old blocks to delete afterwards. `RUN/out/merged/` holds the merged state for checking.
  - it fails before writing anything if a document would be over 240 KiB, naming the largest conversations and saying never to drop or shorten anything; checks that the documents merge back into the built state; and refuses to build when the database's `current` documents moved on since WORK was bootstrapped
  - `relink` writes a manifest too
  - `fromI` is defined: the first message the stored summary covers (pages from before v1.17). It is kept as is, and the page still offers summaries of spans before it.
  - fixed: continuing a conversation whose summary an earlier session had dropped crashed the build; its summary now starts again
- **Page 2.3:** listens to the `threading` and `summary` collections instead of their single documents and merges them into the same objects every view reads, so it renders exactly as before. Old single documents are used as they are.
- **Refresh skill:**
  - bootstrap and step 5 list both collections
  - step 7 writes what the manifest lists (pins where it says, `meta/chat` and `refresh/status` in the last batch), then deletes what `cleanup` lists
  - new hard rule: never drop, shorten or prune conversations, bullets or other summary items to save space
  - new `references/writing-the-build.md` (the manifest, the cleanup, refused writes, the first build on v1.17, `fromI`)
  - `references/database.md` documents the layout (setup's copy too); `first-run.md` and `troubleshooting.md` updated. `SKILL.md`: 19,859 bytes.
- **Migration:** the first refresh on 1.17.0 republishes the page (2.3), and its build converts both collections, usually in one batch: it creates the blocks, then replaces both `current` documents. If it stops partway, the old documents still stand and the next refresh finishes it. The stray `fromI` (2797 on the owner's page) is kept, so the page keeps offering to summarize spans before it.
- **Measured** on synthetic chats calibrated to the owner's page (`tests/synth.py`, mock cast): from 6,400 to 50,000 messages the largest document is at most 84 KB, or 85 KB with a 1.6× denser summary, at least 3× under the cap. A build writes about 4 documents in one batch (docs/EXPERIMENTS.md §13).
- **Tests:**
  - a fake database in both suites that refuses what the real one refuses: documents over 262,144 bytes, batches over 50 writes or 1 MiB, and unpinned writes to existing documents
  - `catchup.py`:
    - migration from the old layout with `fromI`
    - builds at 6.4k, 25k and 50k messages with every document under half the cap
    - a link correction landing in its block
    - interrupted migrations (mid-batch, between batches, before the cleanup) and their retries
    - the size check
    - bootstrap from either layout giving the same state
    - split and merge keeping every item in order
    - an ordinary build rewriting only the newest block
    - the cleanup never touching unknown documents
  - page:
    - on the old layout it renders exactly what v1.16.2's page renders
    - the same history in both layouts renders the same text (summary, threads, timeline, all threads open)
    - archived conversations show and are searchable
    - a live change to one block re-renders
    - the pipeline writes catchup.py's manifest as Claude does, and the page's merge equals catchup.py's state
  - skill text: step 5 and step 7 name the collections and the manifest, the never-drop rule exists, the page and `catchup.py` merge with the same keys, and setup's seed bootstraps and converts
- **Fixed after an independent review of the PR** (each reproduced first, each with a test that failed before the fix):
  - the cleanup deleted every block document the new `current` didn't name, so a `current` an older version of the skill wrote back could lead to deleting the newer build's blocks. It now deletes only blocks the replaced `current` named; blocks no `current` names are left alone, and bootstrap reports them, with a warning when they hold messages past threading's last one. A 1.16 build's `RUN/out/threading.json` and `summary.json` are removed when a build reuses that RUN folder.
  - a relink after a cleanup could write a `current` naming a block that cleanup had deleted. `relink` now reads a fresh `list threading` (`relink WORK RUN SPEC`, writing `RUN/out/`) and has a cleanup like a build's; WORK records only the blocks its `current` names.
  - a build accepted a RUN holding only the two `current` documents and wrote `current` documents naming blocks it never listed. Build and relink now require the whole collections and say so.
  - the page silently left out a block that `current` names but that isn't there. It now shows a notice when one stays missing for 5 seconds; bootstrap's message for a missing block says not to write anything and to tell the user.
  - `writing-the-build.md` no longer says a refused batch always writes nothing whatever happens: a batch applied one write at a time can stop partway. Bootstrap now stops when threading and summary disagree on the last message built, and `catchup.py bootstrap WORK DBDIR --rollback` recovers by rebuilding threading's extra messages.
- **Backlog:**
  - B43 filed and closed
  - B41 (full names missing on a live page) and B42 (a text and the photo sent right after show as two rows instead of one block; the owner chose to show them like Messenger) filed, not fixed
  - R4 and F6 note that the per-document cap is handled for summary and threading
  - CLAUDE.md: backlog-only edits wait on a branch and ship with the next real change
- **Docs:** STATUS, ARCHITECTURE, BACKLOG, DECISIONS, LEARNINGS, EXPERIMENTS §13, DEVELOPMENT (Phase 11).

Components: `PAGE_VERSION` 2.3 (was 2.2), helper 1.9 (unchanged).

## [1.16.2] - 2026-11-11
**Backlog: B39 and B40 filed.** B39: queuing a reply closes the conversation you're in and jumps the page. B40: a conversation that starts with a reply to an older message doesn't show that message. PATCH: docs only.

## [1.16.1] - 2026-11-08
**The marketplace is renamed `rando-tools`** (was `roopesh`). PATCH: skills, page, helper and database unchanged.

### Changed
- In Claude Code the plugin is now `messenger-catchup@rando-tools`. The repo to add is still `roopesh/messenger-catchup`. If you added the marketplace before this release, remove it and add it again so the new name takes effect.
- The marketplace owner and the plugin author are now "Messenger Catch-up", linking the repo instead of a personal profile.

## [1.16.0] - 2026-11-07
**Setup is its own skill** (BACKLOG F7, part 2). MINOR: "set up" now loads `messenger-catchup:setup`, and refresh no longer carries the setup instructions. Page, helper and database unchanged.

### Changed
- **Two skills:**
  - `messenger-catchup:setup` covers the requirements, finding or creating the page, the setup questions, seeding the database, the helper install and the schedule.
  - `messenger-catchup:refresh` covers everything after that.
  - Each has its own description, so "set up messenger catch-up" and "refresh my catch-up" load the right one.
- **The first capture still runs through refresh:** setup hands over after seeding, and refresh reads its new `references/first-run.md` when `meta/chat.lastI` is -1.
- **Updating the page** (when `PAGE_VERSION` rises) moved to refresh's `references/updating-the-page.md`.
- **Setup carries copies** of the page and `references/database.md`, because a skill can only count on its own folder. `npm run sync` (now `tools/sync.py`, formerly `sync-helper.py`) writes them; `npm test` fails on a stale copy. Edit the refresh skill's files, never the copies.
- **Fixed while splitting** (found by an independent walk-through of the new skills; most were there before):
  - **The first capture's size is saved:** new `meta/chat.firstCount`, seeded by setup. Before, it lived only in the setup conversation, so a first capture retried later had no size.
  - **Setup never reseeds a page that already has messages.** Finding an existing page for the chat used to lead straight into seeding, which would have emptied its threading and summary.
  - **Setup seeds `kind`, `pageVersion` and `tz` explicitly.** Without them, setup couldn't find the page again, and the first refresh would republish it.
  - **A scheduled refresh never starts setup:** with no page, it stops.
  - **The first run reports once:** setup's last step reports, not refresh's step 8. The people check waits for the next refresh.
  - **Setup has a "Which part to follow"** for changing the schedule (find the page, never reseed, replace the existing chain or task).
  - **Setup's copy of the database reference** names the refresh skill's files as the refresh skill's.
- **Refresh `SKILL.md`:** a shorter intro, and the per-user note moved to setup: 19,833 bytes.
- **Tests:**
  - the copies match the refresh skill
  - setup names only files it has
  - the two skills name each other by their real names
  - setup hands the first capture to refresh, and `first-run.md` carries the first-run rules
  - setup stays under 20 KB
  - setup seeds `kind`, `pageVersion`, `tz` and `firstCount`, and never reseeds a page that has messages
  - the ZIP and `plugin/` hold both skills
- **Docs:** README, CLAUDE.md, STATUS, ARCHITECTURE, BACKLOG (F7 done).

Components: `PAGE_VERSION` 2.2, helper 1.9 (unchanged).

## [1.15.0] - 2026-11-07
**Messenger Catch-up is now a plugin** (BACKLOG F7, part 1). MINOR: the install changes and the skill is now invoked as `messenger-catchup:refresh`; the page, the helper and the database are unchanged, so nothing needs setting up again.

### Changed
- **Install from the marketplace:** this repo is a plugin marketplace named `roopesh`.
  - claude.ai or Claude Desktop: Customize › Plugins › Add › Add marketplace › `roopesh/messenger-catchup`
  - Claude Code: `/plugin install messenger-catchup --marketplace roopesh/messenger-catchup`
  - Installs update when the plugin's version changes, which is every release. Plugins added on claude.ai follow your account into Claude Code.
- **Moving from the uploaded skill:** install the plugin, remove the old skill (Customize › Skills), and point a scheduled loop at `messenger-catchup:refresh`. Your page and data stay as they are.
- **Layout:** the skill's files moved to `plugin/skills/refresh/` (the plugin is `plugin/`, its manifest `plugin/.claude-plugin/plugin.json`). `SKILL.md` finds its files through `${CLAUDE_SKILL_DIR}` (in chat, next to `SKILL.md`), replacing the old `find /` fallback.
- **Release asset:** `messenger-catchup-plugin.zip` (for Customize › Plugins › Upload plugin) replaces the skill ZIP; `helper.user.js` is still attached, so installed helpers keep updating themselves.
- **Tests:** the plugin's version equals `VERSION`; the marketplace entry, skill names and folders agree; `plugin/` holds only shipped files and no `bin/`; `claude plugin validate --strict` passes for the plugin and the marketplace (CI installs the Claude Code CLI for it).
- **Docs:** README install, CLAUDE.md versioning (three files now carry the version), STATUS, ARCHITECTURE, BACKLOG F7.

Components: `PAGE_VERSION` 2.2, helper 1.9 (unchanged).

## [1.14.2] - 2026-11-07
Docs only. Follows the owner-approved rewrite of the git history.

### Changed
- **Git history rewritten** so that no commit, commit message or tag names the original chat, its raffle term or its old code names. The old code names now read with a neutral `cc` prefix (`cctool.py`, `ccScan`, …). Every released version's shipped files are unchanged, so the release ZIPs still match their tags. Old commit ids no longer exist.
- **Commit references in the docs** point at the rewritten commits.
- **`docs/DEVELOPMENT.md` › Phase 10** records the rewrite and how it was checked.

Components: `PAGE_VERSION` 2.2, helper 1.9 (unchanged).

## [1.14.1] - 2026-11-07
Docs only.

### Changed
- **`docs/STATUS.md`** is up to date for v1.14:
  - shipped versions; the live page still at 1.1; the one-time userscript reinstall
  - test counts: Python 111, sim 60, page 130
  - where to start
- **`docs/DEVELOPMENT.md` › Phase 10** records this round; the version map is extended.
- **The original chat's name is removed** from the docs and from a test pattern. Real chat names never go in the repo; it's public.

Components: `PAGE_VERSION` 2.2, helper 1.9 (unchanged).

## [1.14.0] - 2026-11-07
Faster, safer photo replies whose parents are far up the chat (BACKLOG F2, B38). MINOR: the reader behaves differently, and a new error can reach Claude as a CHECK. Helper 1.9; installed copies update themselves. Page unchanged.

### Changed (helper 1.9)
- **F2, speed:** after each click on "Go to replied message", the reader jumps back to the bottom before finding the next reply. Before, it stepped down from the far-up parent 0.8 screen at a time, which was slow and could end in `notfound`. It also waits up to 10 s for the parent to take focus, up from 2.5 s.

### Fixed (helper 1.9)
- **B38, wrong link:** a parent that loaded too late could take focus while the next reply was clicked, and be recorded as that reply's parent with no warning. Now the focused message must be from the person the reply names; otherwise the result is `perr:"wrongfocus"`, which `catchup.py` shows as a CHECK.

### Tests
- **Mock:** a reply link whose parent isn't loaded now loads history down to it after a delay, like Messenger (`mock_parent_delay`, 3 s by default). Two photo replies with far-up parents are #130 → #20 and #136 → #23.
- **Sim section D:**
  - both parents are found, in about 9 s. On helper 1.8 this fails: one `nofocus`, and the other linked to the wrong message.
  - with a 12 s delay, both are errors and neither is a wrong link.

Components: `PAGE_VERSION` 2.2 (unchanged), helper 1.9.

## [1.13.0] - 2026-11-07
A self-check that names exactly what changed when Messenger's page changes (BACKLOG F4). MINOR: a new refresh step. Helper 1.8; installed copies update themselves. Page unchanged.

### Added
- **Helper 1.8 `selfcheck`:** read-only and immediate. Returns `{ok, missing, warn, counts}`.
  - **`missing`, the reader can't work:**
    - the chat log, message ids or the scrolling list
    - the `At <time>, <name>: ` labels
    - "Go to replied message" links, when reply lines exist
    - "Original message:" quotes, when reply links exist
  - **`warn`, it works with less:** no sender avatars (no full names), or mostly unreadable date labels.
- **SKILL.md step 2** runs it after the tab is ready, installed or injected. On `ok:false` the status becomes "Messenger changed: …", the run stops, and the user is told even during a scheduled run. Warnings go in the report.
- **`references/troubleshooting.md`:** what to do when `selfcheck` fails.

### Tests
- Sim: `selfcheck` passes on the mock. It then names each hook when that hook is broken: relabelled messages, removed reply links, removed avatars (a warning only) and a renamed chat log.

Components: `PAGE_VERSION` 2.2 (unchanged), helper 1.8.

## [1.12.0] - 2026-11-07
Correct a link on a message that's already built (BACKLOG F3). MINOR: a new spec key, a new `catchup.py` command and a new procedure. Page and helper unchanged.

### Added
- **`relink`:** `{"i": [parent, type]}`, or `null` to remove a link. It works inside a build spec, or on its own with `catchup.py relink WORK OUT SPEC` when nothing new needs building. That writes `OUT/threading.json` for `threading/current` (pinned) and advances WORK's threading; `restore WORK` undoes it.
- **Checks:**
  - only messages already built (otherwise it says to use `links`)
  - the parent must be an earlier stored message
  - the type must be a known one
  - a WARN when the link crosses conversations
- **SKILL.md:** routes "a message linked to the wrong one" to `relink`, with the steps in the `catchup.py` section.

### Changed (SKILL.md, to make room within the 20 KB budget)
Both moves are verbatim:
- The four rare import toasts (REPAIRED, photo upload failed, can't upload, another import running) move to `references/troubleshooting.md` › Import toasts. Step 4 sends any toast other than IMPORT OK or Nothing new there.
- The page-update steps move to `references/setup.md` › Updating the page, with a pointer in "Before each run". They only run when `pageVersion` is behind.

### Tests
- Python 111:
  - relink in a build, relink on its own (including undo with restore), each refusal leaving WORK untouched, and the cross-conversation WARN. These fail on the v1.11.0 script.
  - every `catchup.py` command is documented in `SKILL.md`
  - the rare toasts are reachable from step 4

Components: `PAGE_VERSION` 2.2, helper 1.7 (unchanged).

## [1.11.0] - 2026-11-07
Full names and nicknames, part 2: a one-time backfill of older senders and the alias question (BACKLOG F9). MINOR: new procedure, a new helper command, and the page republishes (`PAGE_VERSION` 2.2). Helper 1.7; installed copies update themselves.

### Added
- **Helper 1.7, `people{count, maxMs}`:**
  - **Read-only:** scrolls back through up to `count` messages (or to the top, or for 8 minutes) reading each sender's shown name and avatar name, with no clicks.
  - Returns `{seen, top, ms, people:[[shown, full, n]]}`.
  - The avatar reader is shared with the scan.
- **`references/people.md`:**
  - **One-time name scan:** runs when `people/index` has no `scannedAt`, as its own short run holding the lock after a refresh's report, and merges the result into `people/index`. It's skipped while the installed helper is older than 1.7, which can't run it; it updates itself within a day.
  - **Alias question:** once, only with the user present, asks which of their full name, last name and other names count as mentions, then sets `meta/chat.aliasesAskedAt`.
- **SKILL.md:** step 8 points there, and the helper's command list includes `people`. It's still under 20 KB.

### Fixed (page 2.2)
- Entries Claude's scan writes have no `firstI`/`lastI`. An import now fills them in. Before, the result would have been `NaN`, saved as null.

### Tests
- Sim: `people` scans the mock back to the top and maps every shown name to its full name: both Bens, the nickname, and nothing for "You".
- Page: an entry without positions gets them on import, and `scannedAt` survives imports. This check fails on page 2.1.
- Python: `references/people.md` is shipped and named in `SKILL.md`.

Components: `PAGE_VERSION` 2.2, helper 1.7.

## [1.10.0] - 2026-11-07
Full names and nicknames, part 1 (BACKLOG F9). MINOR: new data and page behavior. Pages republish (`PAGE_VERSION` 2.1). The helper goes to 1.6 and installed 1.5 copies update themselves.

### Added
- **Helper 1.6:** each captured message carries `fn`, the sender's full name. It comes from the alt text of their avatar (the ~28 px image at the message's left edge), while Messenger's own name line shows only a nickname or the first name. The scan keeps it across the reload. Your own messages carry none.
- **Page 2.1:**
  - keeps `fn` (a string of 80 characters or fewer, never on "You") and writes `people/index`, mapping each full name to the names Messenger showed it as
  - **names people as the owner chose:** the first name; the full name when two or more people share that first name; a nickname as "nickname (first name)", or "nickname (full name)" when the first name is shared
  - uses those names in message rows, snippets, threads, replies, links, photo captions and Ask Claude's prompt
  - the Messages filter also matches full names
  - "people posting" counts people, not displayed names
- **SKILL.md:**
  - documents `fn` and `people/index`
  - a spec rule: name people the way the page does, and tell them apart by `fn`. `f`, `r` and the outbox's `to` stay as Messenger shows them, since replies match on those.
  - the reference-file list is folded into one line to stay under the 20 KB budget

### Live findings (read-only, Nov 7)
- Labels and name lines show a nickname or the first name; the avatar carries the full name.
- In about 150 messages, each displayed name maps to exactly one full name.
- Recorded in LEARNINGS.md › Messenger DOM, using no real names.

### Tests
- **Mock:** senders get avatars with full names, plus a second "Ben" (#101) and a nickname, "Captain Cy" (#108).
- **Sim:** every capture checks `fn`. These checks fail on helper 1.5.
- **Page:** 10 new checks, which fail on page 2.0:
  - the people map, including the nickname
  - the display rule for shared first names and nicknames
  - `fn` filtering
  - the filter by full name
- **Python:** 105; the database lines shared by `SKILL.md` and the reference include `people/index`.

Components: `PAGE_VERSION` 2.1, helper 1.6.

## [1.9.0] - 2026-11-07
`SKILL.md` now holds only what every refresh needs. The rest moved to reference files Claude reads when needed (BACKLOG C7). MINOR: the procedure files change, but no step does.

### Changed
- **Size:** `SKILL.md` is now 19.4 KB, down from 31.8 KB. Claude reads it on every run, so an hourly loop reads about 3k fewer tokens per refresh.
- **New `references/` folder** (ships in the ZIP):
  - `setup.md`: requirements, first run, installing the helper, scheduling
  - `outbox.md`
  - `open-message.md`
  - `database.md`: the full reference, plus questions and notes
  - `troubleshooting.md`: also has the "Tested" note
- **Which part to follow:** a new `SKILL.md` section says when to read each reference file.
- **What stayed in `SKILL.md`:**
  - the hard rules
  - the core database fields
  - the helper bridge
  - the refresh steps
  - spec writing and the `catchup.py` reference
  - method ideas
  - the scheduling chain
- **Outbox:** step 8 now says to read `references/outbox.md` in full before handling any queued or sending row.
- **Review fixes:** an independent review walked five scenarios through the new layout. It found no lost content; these four gaps are fixed:
  - step 7 now queries the outbox itself
  - the scheduled-run section names `schedule`'s fields
  - two troubleshooting entries are self-contained
  - setup points at the field names it seeds
  Also filed G6: outbox row fields and `coverage` were never documented.
- **Verbatim:** text moved unchanged. A line-by-line check against v1.8.0 shows 133 of 143 lines identical; the other 10 are reworded cross-references and headings.

### Tests
- Python 105:
  - `SKILL.md` names every reference file
  - `SKILL.md` stays under 20 KB
  - the outbox rules are read before a reply is posted
  - the ZIP ships `references/`
  - the database and outbox-state tests read the new files
  - setup points at the field names it seeds
  - `SKILL.md`'s database lines match the reference word for word

Components: `PAGE_VERSION` 2.0, helper 1.5 (unchanged).

## [1.8.0] - 2026-11-07
The userscript installs from the GitHub release and updates itself (BACKLOG F8). MINOR: the page's setup steps and SKILL.md's helper instructions change. Pages republish (`PAGE_VERSION` 2.0) and the helper is 1.5.

### Changed
- **Helper 1.5:** `@updateURL`/`@downloadURL` point at `releases/latest/download/helper.user.js`, so Tampermonkey and Violentmonkey keep it current (they check about once a day).
- **Releases:** `tools/release.sh` attaches `helper.user.js` to every release, and stops if the tag has none.
- **Page:** "Jump to a message: set up" links to the install URL instead of embedding a 30 KB copy of the userscript. The bookmarklet stays. The page shrinks from 167 KB to 130 KB.
- **SKILL.md:**
  - The install step is now "open the link, press Install".
  - A helper older than 1.5, installed by pasting, gets a one-time "install from the link" notice. Later ones update themselves.
  - Versions compare number by number.
- **README:** install link, plus a note on what auto-update trusts.
- **Versions:** `PAGE_VERSION` goes 1.9 → **2.0**, not 1.10. The live page is at 1.1, and read as decimals 1.1 = 1.10, so a 1.10 page might never have been republished. A test keeps component minor versions to one digit.

### Tests
- Python 100: the page links the release URL with no embedded copy, the helper's update URLs match it, the release attaches the userscript, and component versions read the same as decimals.

Components: `PAGE_VERSION` 2.0, helper 1.5. Users with a pasted (pre-1.5) userscript reinstall once from the link; after that it updates itself.

## [1.7.4] - 2026-11-07
Formatting (BACKLOG C4). Behavior is unchanged; pages republish (`PAGE_VERSION` 1.9) because the page file changed.

### Changed
- **Code style:** the page, helper, JS tests, mock, `catchup.py`, Python tests and tools are formatted, one statement per line, at 120 columns:
  - Prettier 3.3.3 for HTML and JS, Ruff 0.6.9 for Python, both pinned. Ruff lives in `.venv`, created by `npm run setup`.
  - `npm run fmt` formats (then syncs the helper copies); `npm test` and CI start with `fmt:check`.
- **No skeleton:** `assets/page.html` no longer stores the document skeleton (`<!doctype html>…<body>`). The Artifact tool adds it when publishing, and Prettier would have rewritten it into a shape the tool doesn't recognize. The page test adds the same skeleton. A new test keeps it out of the file.
- **Bookmarklet:** `tools/sync-helper.py` finds the bookmarklet source at any indent. Tests check that the bookmarklet has no `//` comment, which would break a one-line `javascript:` URL.
- **Test regexes:** the ones that read the page and helper source (versions, db paths, `meta/chat` fields, outbox labels) now ignore whitespace.

### Tests
- Sim: new section C runs the page's bookmarklet against the mock. It passes on v1.7.3 too.
- Python: 98 (new: page has no skeleton).

### Backlog
- New items: C7 (shrink what `SKILL.md` makes Claude read per refresh), F7 (ship as a plugin), F8 (userscript from a URL, self-updating).

Components: `PAGE_VERSION` 1.9, helper 1.4 (reformatted; installed copies don't need updating).

## [1.7.3] - 2026-11-07
Cleanup (BACKLOG C1). Pages republish (`PAGE_VERSION` 1.8); nothing users can see changes.

### Removed (page)
- The in-page Refresh trigger, which was hidden and never wired up (`REFRESH_TASK` placeholder, `startRefresh`, `fire_trigger`, `S.mcp`). The status line, which tells you to ask Claude in chat or shows that a refresh is running, is unchanged.
- The summary v1 renderer, since every summary is version 2.
- `dayMap`/`meta.dates`, since every stored message carries its own date. Also removed an unused `DAYS` table.

### Kept
- **Range summaries.** C1 called them unreachable, but the original page's summary has `fromI`, so they're live there. A read-only check of that page's data found `fromI` 1654, two saved span summaries, version-2 summaries, and a date on every one of 3,992 messages.

### Tests
- Page: 9 new checks. Range summaries: offered, written, saved, reused. The status line, and the Refresh button being gone. Apart from the button check, they pass on the v1.7 page too.

Components: `PAGE_VERSION` 1.8, helper 1.4 (unchanged).

## [1.7.2] - 2026-11-07
Repo and docs only.

### Changed
- **R8 closed:** the repo is public, and `main` has GitHub branch protection: PR required, `test` and `version-bump` checks required and up to date, linear history, no force-push or deletion, admins included. Audited first: no chat data in files, history, PR bodies, secrets or CI artifacts.
- CLAUDE.md and STATUS.md: never commit real names or text from a chat; the workflow comment, STATUS and BACKLOG describe the new enforcement.

Components: `PAGE_VERSION` 1.7, helper 1.4 (unchanged).

## [1.7.1] - 2026-11-07
Docs only.

### Changed
- `docs/STATUS.md` brought up to date: release, test counts, enforcement, where to start (a live refresh first). The broken "Where to start" numbering is fixed.
- `docs/DEVELOPMENT.md` › Phase 9 records the overnight defect run (12 releases, three independent reviews, 37 defects fixed).

Components: `PAGE_VERSION` 1.7, helper 1.4 (unchanged).

## [1.7.0] - 2026-11-07
Fixes from a third independent review, aimed at regressions and interactions between the 1.4.2–1.6.0 fixes (BACKLOG B30–B37). MINOR: the refresh order and run-lock rules change. Pages republish (`PAGE_VERSION` 1.7).

### Fixed (SKILL.md)
- **B32, lock first:** the run lock is now step 1 and the Messenger tab step 2. A run that loses the race backs off before it can reload a tab another run is scanning in.
- **B30, lock write:** step 7 *updates* `refresh/status` (a merge), so `startedAt` and `by` survive. A literal "set" could drop them, and the lock then looked stale or eternal.
- **B31, nothing new:** the nothing-new path and the "nothing left to build" path follow step 7's status rule too, keeping the lock (`step:"outbox"`) while replies are posted.
- **B33, retries:** a retried step-7 write stops without writing if `refresh/status` shows another run's lock, instead of overwriting it with "done".
- **B35, unbuilt messages:** they're detected from WORK's `base` versus `meta/chat.lastI`, not only from bootstrap's message, so a reused WORK catches them too.
- **B36, resolving replies:** Claude sets `unconfirmed`/`failed` replies to `sent` or `dismissed` when the user says so. A `sending` row over a day old becomes `unconfirmed`.
- **B37, photo retries:** "Paste again" happens once. A page that can't upload says so and isn't re-pasted.
- **Names:** reply matching tolerates first-name versus full-name differences (`r` prefix match; the reply bar check uses the first name). This was flagged by the review as an unverified risk.

### Fixed (page, `PAGE_VERSION` 1.7)
- **B36:** failed and unconfirmed replies get a Dismiss button. The "Your replies" header says how many need a look, instead of "Sent in the last day".
- **B37:** a view without the assets capability says "Photos not stored: this view can't upload them" without "paste again".

### Fixed (`catchup.py`)
- **B34:** a RUN with no chunks at all (the nothing-new path with unbuilt messages) now gets "RUN is missing #a-#b … fetch chunks/…" instead of a bare gap error. `bootstrap` names those chunks up front.

Components: **`PAGE_VERSION` 1.7** (was 1.6), helper 1.4 (unchanged).

## [1.6.0] - 2026-11-07
The procedure half of the second review. MINOR: SKILL.md's refresh and outbox steps change. No change to the page, helper or `catchup.py`.

### Fixed
- **B25, unconfirmed replies:**
  - a reply left `sending` is now checked against the saved messages (your reply to `to` with that text after `queuedAt`), not against whatever is on screen
  - found → `sent`; not found once the chat has been read past it → `unconfirmed`, and the user is told
  - it's never posted again automatically; the page (since 1.5.1) keeps these listed until resolved
- **B26, run-lock race:** when two sessions start together, the one whose pinned step-2 write is refused re-reads the status and backs off quietly. It used to fall into "stopped early → set error" and overwrite the winner's `running`.
- **B27, lock held while posting:** with replies to post, step 7 leaves the status at `running` (step `outbox`) and step 8 marks it done afterwards. Another run can no longer take the Messenger tab mid-post.
- **B29 (outbox part):** for a reply to your own message, the reply bar check expects "Replying to yourself".

### Tests
- `tests/test_tools.py` checks that the page has a label for every outbox state SKILL.md uses (so `unconfirmed` can't go unrendered).

Components: `PAGE_VERSION` 1.6, helper 1.4 (unchanged).

## [1.5.1] - 2026-11-07
Fixes from a second independent review (BACKLOG B22–B29; the procedure ones follow in 1.6.0). Pages republish on their next refresh (`PAGE_VERSION` 1.6); Claude reports the helper update (1.4).

### Fixed
- **B22, bootstrap after a half-finished import:** `bootstrap` asserted that `meta/chat.lastI` equals the newest saved message. In the state the page's REPAIRED path exists to fix (chunks saved, `meta/chat` not), a fresh session crashed before it could paste, run after run. Now it notes the unsaved range and carries on; the paste repairs it.
- **B23, conflict recovery dead end:** after another session built the same messages, `build` said "restore WORK", but a fresh bootstrap has nothing to restore. It now says "nothing left to build", and SKILL.md says to write only `lastRefresh` and the status.
- **B24, "deleted a message":** any message whose text contained "deleted a message" (or quoted one) was saved as "(deleted a message)", losing its text. Now only Messenger's own "X deleted/unsent a message" line, on its own, counts.
- **B28, duplicate photos:** a re-paste after a failed upload decided "already stored" by position in the display list, so when a capture skipped a photo slot it uploaded a photo twice. `photos/index.byK` now records each stored photo's capture slot.
- **B29, replies to yourself:** "You replied to yourself" wasn't recognized, so these replies were never linked. Fixed in the helper and `catchup.py`.

### Changed
- The page keeps outbox replies that are still `sending`, or the new `unconfirmed` state, listed until they're resolved (they used to vanish after 24 h). SKILL.md starts using `unconfirmed` in 1.6.0.

### Tests
- `catchup.py`: 4 tests (B22 including the reviewer's crash, B23, B29). Mock: Dee's "unsent a message" line and a message of yours saying "who deleted a message lol?". Page: a skipped photo slot with a failed upload and a re-paste, and old unconfirmed/sending replies still shown. All fail on v1.5.0's code.

Components: **`PAGE_VERSION` 1.6** (was 1.5), **helper 1.4** (was 1.3).

## [1.5.0] - 2026-11-07
The rest of the review fixes: `catchup.py` and the refresh and outbox procedures. MINOR because SKILL.md's steps change. No change to the page or the helper.

### Fixed
- **B21, interrupted runs** (found while tracing B15): `bootstrap` assumed every stored message was already threaded. If a run imported and then stopped before building, every later build failed with "message in 0 conversations". `bootstrap` now bases WORK on `threading/current.to` and says which messages still need building. `build` names the chunks to fetch if the RUN lacks them.
- **B13, quote matching:** a short quote ("ok", "Yes") could link to any message containing those letters ("ok" inside "looks"), shown as a plain "matched by quote". Quotes under 12 characters now need the same whole text, and a long quote found inside a message (not at its start) is still matched. Both print `CHECK quote match (…)` for review.
- **B18, validation:** `build` now also refuses:
  - deal refs that are empty or outside the deal's conversation (the page hid such deals)
  - `dealEdit` additions outside the conversation
  - mentions of a missing message or of your own
  - a `closeOpen` that matches no open question
  - a question opened twice
- **B15, refresh procedure:**
  - the versions step 7 pins are now actually read (step 5)
  - WORK is re-bootstrapped when another session has built since
  - a run is skipped while another one is recent
  - a refused write is retried with fresh versions when only `meta/chat` or `refresh/status` changed, and rebuilt from a fresh bootstrap only when another build happened
- **B19, nothing new:** a scan with nothing new skips the import and build and records only `lastRefresh`. Any early stop sets `refresh/status` to error instead of leaving "refreshing" for 25 minutes.
- **B16, outbox:**
  - only "reply box is ready" allows typing
  - the reply bar must quote the queued message's text, which catches a reply box left open from an earlier attempt
  - a send that can't be confirmed in 15 s stays `sending` instead of `failed`, so it isn't queued and posted twice

### Tests
- 15 new `catchup.py` tests, including the reviewer's exact repros ("ok" vs "it looks great", "Yes" vs "Yes please…"). 14 of them fail against v1.4.2's `catchup.py`; the 15th is a control that passes on both. Two fixtures corrected: seeded history now counts as built, and the scenario no longer lists a mention of your own message.

Components: `PAGE_VERSION` 1.5, helper 1.3 (unchanged).

## [1.4.2] - 2026-11-07
Fixes from an independent review of v1.4.1 (BACKLOG B12–B21; the rest follow in 1.5.0). Pages republish on their next refresh (`PAGE_VERSION` 1.5), and Claude reports the helper update (1.3).

### Fixed
- **B12, capture sender:** a follow-on message (no name line) whose text began "Mike replied to …" was captured as a reply *from Mike* with its text lost. One beginning "You sent …" was captured as *your* message, which broke mentions and "since your last message". "Replied to" is now trusted only on real replies, and "You sent" only as Messenger's own status lines.
- **B14, repairs:** the REPAIRED note now names every chunk the repaired range spans. A big first import that stopped early named only the last chunk, and the build then failed.
- **B17, photos:**
  - when one upload failed, the photos that did upload weren't indexed
  - a capture with GIFs but no photos never recorded the GIFs
  - now uploads that land are indexed, a re-paste skips stored photos (no duplicates), and GIFs are always recorded
- **B20, lease:** the page now lets its import lease go after each import, instead of holding it for 2 minutes.

### Tests
- The mock gains the two follow-on messages. The page suite gains a 3-chunk repair, a GIF-only capture, an upload failing partway then a re-paste, and the lease release. All of these fail against the v1.4.1 helper and page.

Components: **`PAGE_VERSION` 1.5** (was 1.4), **helper 1.3** (was 1.2).

## [1.4.1] - 2026-11-07
Tooling only.

### Fixed
- **B10:** `make-zip.sh` works from a clone with any folder name. It stages the files under `messenger-catchup/` in a temp folder and writes `dist/messenger-catchup.zip` (gitignored) instead of the parent folder. `.DS_Store` and `__pycache__` files are no longer swept into the ZIP. `tools/release.sh` uses the new location; the ZIP test now runs from a folder with a different name and with junk files present.

Components: `PAGE_VERSION` 1.4, helper 1.2 (unchanged).

## [1.4.0] - 2026-11-07
SKILL.md now does what the page tells the user it does. MINOR: new procedures. No change to the page or the helper.

### Added
- **G3, open a message:** the page tells the user to say "reply 3232" or "open #3232". SKILL.md now has the procedure: find the message's chunk, start `jump`, report; never type for the user.
- **G2, what the page saves for Claude:**
  - after each refresh, new method ideas (`views` with `kind:"idea"`) are listed in the report with an offer to apply them; `meta/chat.ideasSeenAt` tracks which were seen
  - questions asked on the page (`qa`) are read when the user refers to them
  - analyses worth keeping are saved as `notes/*`, so the page's "Notes from Claude" section finally has a writer

### Fixed
- **G1:** SKILL.md's database section lists every `meta/chat` field the page writes (`lastT`, `ownLastMid`, `caughtUpAt`, `markerSetAt`, `markerTo`) and every collection the page uses (`qa`, `views`, `notes`, `rangeSummaries`).
- Two new tests in `tests/test_tools.py` derive the database paths and the `meta/chat` fields from the page source and fail if SKILL.md is missing any.

Components: `PAGE_VERSION` 1.4, helper 1.2 (unchanged).

## [1.3.0] - 2026-11-06
Helper 1.2: dates read reliably. MINOR because the helper version changes and SKILL.md gains two report steps. Installed userscripts keep working; Claude tells you when an update is available.

### Fixed
- **B6:** capture dates.
  - Short names ("Nov 3, 2026", "Sept 9", "Mon 9:15 AM", "Thurs") used to be dated *today*. They're now read correctly.
  - A year-less date in the future ("December 28" read on Jan 4) is now last year's.
  - A label the helper still can't read takes the previous message's date and is reported (`DATES-GUESSED #…` in the capture summary), instead of silently becoming today.
- **R7 (part):** the scan's link-click guard is registered once per page load, not once per scan.

### Added
- `mcDate(label, now)` in the helper (also `window.__mcDate`), so tests can pin "now". `tests/sim.js` checks 20 fixed-date cases, including the New Year rollback, plus new mock labels end to end (short month, year-less date, unreadable label, short weekday). The sim reads the helper version from the file instead of hard-coding it.
- `tests/test_tools.py` fails when `assets/page.html` changed since the last release tag but `PAGE_VERSION` didn't (it would have caught this release's own first draft). CI now fetches tags for it.
- SKILL.md:
  - mention a userscript update when the installed helper is older than the shipped one
  - list `DATES-GUESSED` messages in the report

Components: **`PAGE_VERSION` 1.4** (was 1.3: the page embeds the helper for "Copy userscript", so pages must be republished to offer 1.2), **helper 1.2** (was 1.1).

## [1.2.2] - 2026-11-06
Page fixes. Claude republishes existing pages on their next refresh (`PAGE_VERSION` 1.3).

### Fixed
- **B8:** one malformed link in a message threw while rendering and blanked the Messages tab and the threads in summary cards. All outside links now go through one helper that never throws.
- **Links:** only `http`/`https` links are clickable. Anything else (`javascript:`, malformed) shows as plain text. This applies to message links, the links table, deal call-outs and the old summary layout.
- **B7:** a mention of message #0 rendered without its text (`r[0]||r` treated 0 as missing).
- **B9:** with auto-posting on, the "Queued" note no longer asks you to confirm in chat.
- **G4:** the Refreshing notes no longer mention a Refresh button the page doesn't show.
- **G5:** the helper install steps name Tampermonkey (recommended) or Violentmonkey and the current Chrome "Allow User Scripts" switch, matching SKILL.md.

Components: **`PAGE_VERSION` 1.3** (was 1.2), helper 1.1 (unchanged).

## [1.2.1] - 2026-11-06
`catchup.py` fixes. No change to the page or the helper.

### Fixed
- **B11:** Messenger's own reply link to message #0 was ignored (`pi = 0` read as "no link"), so a photo reply could be linked to the author's *latest* photo instead.
- **B5:** a reply whose parent can't be found is now left unlinked (WARN), as SKILL.md always said; it used to get an automatic "answers" link.
- **B4:** a link to a parent in another conversation prints `WARN link i -> p crosses conversations`, since the page shows such a message as a new thread; an unknown link type is refused.
- **B3:** `dealEdit` on a conversation with no deal fails with a clear message instead of `IndexError`; with several deals it asks for `index`.
- **B1:** the threading note ("N reply links read straight from Messenger; …") is now written for new pages too; an older custom note is kept after it.
- **C5:** timestamps come from Python's `zoneinfo` instead of shelling out to `date`.
- **C6:** files are closed properly. The Python tests now treat ResourceWarnings as errors (1,356 warnings before, 0 after).

### Added
- `tools/release.sh`: tags the merge commit, builds the ZIP from the tag, checks its `VERSION`, and publishes the GitHub release.

Components: `PAGE_VERSION` 1.2, helper 1.1 (unchanged).

## [1.2.0] - 2026-11-06
Fixes the two P1 issues from the backlog. MINOR because the refresh procedure in SKILL.md changes (page upgrades and `restore`). Claude republishes existing pages automatically on their next refresh.

### Fixed
- **B2:** `catchup.py build` kept no backup, so a refused DB write or a corrected spec meant re-bootstrapping. Now `build` keeps the WORK it started from in `WORK/prev/`, and `catchup.py restore WORK` undoes the last build. Rebuilding a RUN without restoring says exactly that instead of `AssertionError: []`.
- **R1:** the page's database has no version-checked writes or transactions, so the importer now:
  - holds a 2-minute import lease (`refresh/importLock`), so two open copies of the page can't import at once
  - reads `meta/chat` and the newest chunk fresh from the store instead of trusting snapshots
  - **repairs a half-finished import** (chunks saved, `meta/chat` not updated) on the next paste (`REPAIRED: …`) instead of refusing every import from then on
  - refuses, with instructions, when `meta/chat` is ahead of the saved messages
  - writes nothing, not even a repair, unless the capture passes every check
- **G1 (part):** after republishing a page, set `meta/chat.pageVersion`, so it isn't republished on every run.

### Changed
- SKILL.md › Refresh steps:
  - republish the page when `meta/chat.pageVersion` is behind `PAGE_VERSION`
  - the new import messages
  - `catchup.py restore WORK` before a rebuild or after a refused write
  - two new Troubleshooting entries

### Tests
- `tests/test_catchup.py`: 7 restore tests replace the B2 known-bug test.
- `tests/page.test.js`: 17 R1 checks (half-finished import, interrupted chunk rollover, counters ahead, lease held elsewhere, stale snapshot, runtime without `acquire`). Against the v1.1.2 page they fail: it gets stuck at "The newest stored chunk doesn't end at #-1".

Components: **`PAGE_VERSION` 1.2** (was 1.1), helper 1.1 (unchanged).

## [1.1.2] - 2026-11-06
No change to the skill itself. Enforcement for the PR workflow.

### Added
- GitHub Actions (`.github/workflows/test.yml`), three jobs:
  - `test` runs `npm test` on every PR and on `main`.
  - `version-bump` fails a PR whose `VERSION` isn't higher than the base branch, or is already tagged.
  - `pr-only` turns `main` red if a commit lands there without a merged PR.
- `.githooks/pre-push` blocks direct pushes to `main` from a local clone; `npm run setup` installs it (`npm run hooks`).

### Notes
- GitHub branch protection and rulesets aren't available for this private repo on the current plan (GitHub Pro required), so CI and the local hook are the enforcement (BACKLOG R8).

Components: `PAGE_VERSION` 1.1, helper 1.1 (unchanged).

## [1.1.1] - 2026-11-06
No behavior change for users. Re-upload the skill ZIP to pick up the renamed build tool.

### Changed
- Build tool renamed `scripts/cctool.py` → `scripts/catchup.py` (same commands); SKILL.md updated.
- Helper functions renamed `ccScan`/`ccVerify`/`ccCapture` → `mcScan`/`mcVerify`/`mcCapture`; page copy regenerated.
- Page accepts only the `mc-capture` kind (`cc-capture` dropped; the generic skill never produced it).
- The skill ZIP now includes `VERSION`.

### Added
- `npm test`: Python tests for `catchup.py` and the repo, the helper on a simulated Messenger (new case: a message deleted mid-run must abort), and the page in Chromium with a stand-in claude.ai runtime (full capture → import → build → render pipeline).
- `tools/sync-helper.py` (`npm run sync`) keeps the page's copies of the helper in sync.
- Release process: `VERSION`, this changelog, `CLAUDE.md`, a PR template, tags and GitHub releases.
- Handoff docs: `docs/STATUS.md`, `docs/ARCHITECTURE.md`, `docs/BACKLOG.md`.

### Found
- B11: `catchup.py` ignores Messenger's reply link when the parent is message #0 (open, test written).

Components: `PAGE_VERSION` 1.1, helper 1.1 (unchanged).

## [1.1.0] - 2026-11-06
The generic, shareable skill as it stood before the handoff review (commits `45afe28` … `9c353de`, tagged retroactively). History in [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md) › Phase 6.

Components: `PAGE_VERSION` 1.1, helper 1.1.
