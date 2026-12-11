# Development history

How this skill got here, in order. Built from late Oct 2026 (US Pacific time) against one real, busy group chat (roughly 3,900 messages by Nov 6), then grown into a plugin for several chats and Facebook groups. Phases 1–11 are the story up to Nov 11; from Phase 12 on, CHANGELOG.md has every release. How to work in a git worktree is at the end.

Related docs:
- [STATUS.md](STATUS.md): where things stand now, and how to work on it (start here)
- [ARCHITECTURE.md](ARCHITECTURE.md): how the parts fit, full database reference
- [BACKLOG.md](BACKLOG.md): everything open
- [DECISIONS.md](DECISIONS.md): what was chosen and why
- [EXPERIMENTS.md](EXPERIMENTS.md): what was measured, with the numbers
- [LEARNINGS.md](LEARNINGS.md): platform limits and gotchas found along the way

## Phase 1: a catch-up page for one chat (late Oct)
- **Goal:** catch up on a busy Messenger group chat without re-reading it, and without answering questions that are already resolved.
- **Built:**
  - a private claude.ai artifact page, with its database as the store
  - summaries of mentions, topics, open questions and deals
- **Catch-up start point:** the user chooses each time: their last message, or a "mark caught up" marker.
- **Rewind:** a date/time picker rewinds the catch-up to any point.
- **History:** the full history stays stored; the summary covers only what came after the start point.

## Phase 2: incremental refresh (late Oct – Nov 1)
- **Refresh button:** pulls only what's new since the last refresh.
- **Reading:** a script scrolls back in the user's own Chrome, through Claude in Chrome, and reads messages from the DOM.
- **Two-pass verify:** a second, ID-only scan has to confirm the same messages in the same order before anything is saved.
- **Reply parents:** found by clicking each "Go to replied message" link.
- **Speed:** slow. One refresh of 183 messages took about 17 min (breakdown in EXPERIMENTS.md).

## Phase 3: speed-ups (Nov 1–2)
- **Data transfer:** Claude used to retype the capture; now it uses the clipboard plus a paste import on the page, which checksums the capture and refuses gaps or tampering.
- **Reply parents by quote:** matched from the quoted text; clicks only when unclear.
- **Photos:** come from the first scan, as the original files, carried in the same paste.
- **Run lock:** a refresh marks itself running, so two refreshes never collide.
- **Faster check scan:** the gap detector stays as the guard.
- **Paste anywhere:** a paste anywhere on the page imports, and the outcome is recorded in the DB, so Claude confirms without a screenshot.

## Phase 4: helper userscript, outbox, summary v3 (Nov 2–6)
- **Jump links:** "Reply in Messenger" deep links (`#pajump=`, later `#mcjump=`) open the exact message and its Reply box.
- **Outbox:** "Reply here" on the page queues a reply; Claude posts it in Messenger.
- **Helper userscript** (Violentmonkey/Tampermonkey):
  - runs scan, verify and capture inside the page
  - Claude talks to it through a tiny event bridge
- **Helper versions:**
  - v2.1: no reply clicks; faster scroll.
  - v2.2: clicks only photo replies.
- **Summary v3:** one card per conversation, with open, deal and answered call-outs inside the card.
- **Build tool:** `cctool.py` (renamed `catchup.py` in Phase 8) builds threading and summary from a small spec and enforces the rules (see DECISIONS.md).
- **Hourly loop:** refreshes became an hourly scheduled loop.

## Phase 5: threading and date entry (Nov 6)
- **Problem:** many non-reply messages belonged to a conversation but looked loose on the page.
- **Experiments:** four ways to link non-replies were measured against hand labels. None beat the existing links, so none shipped (EXPERIMENTS.md).
- **Real fix: display.**
  - `convTree` nests answers under their question.
  - Continuations sit right after the person's own earlier message.
  - Nesting is capped at depth 3.
- **Date entry:** typing a date or time saved a half-typed value, and the page rebuilt mid-typing.
  - Fixed: no rebuild while the field is focused.
  - The value saves after a 1.5 s pause, or on Enter or blur.

## Phase 6: generic, shareable skill (Nov 6)
- **Before:** the user-specific skill had the chat, names and IDs hard-coded.
- **Generic skill:**
  - creates or updates the page for whoever is signed in
  - keeps all settings in the page DB (`meta/chat`)
  - makes the helper optional but recommended
  - spells out the online-computer requirement
  - walks the user through scheduling
- **Helper v1.1** (generic): new names `mc-cmd`, `mc_result`, `data-mc-helper`, `#mcjump=`.
  - Fixes: accepts verify with extra arrivals; handles a chat shorter than the first-run count; parses dates and times reliably.
- **Testing:**
  - simulated Messenger thread: 35/35 checks
  - pipeline replay: 3 imports, 3 builds
  - live sandbox first run without the helper
- **Switch:** the original user's page and loop moved to the generic skill (page v44). The rendered old and new pages were compared, and the only differences were the "Refreshing" text and the jump-link tag.
  - live refresh 244: injected helper v1.1
  - live refresh 245: old helper v2.2 still installed
- **Repo:** published to GitHub.

## Phase 7: handoff review (Nov 6, evening)
- **Goal:** make the project easy to pick up later.
- **Done:**
  - read all code against all docs
  - re-ran the sim tests (35/35)
  - replayed `cctool` on synthetic data and probed the capture date parser
- **Added docs:** STATUS.md (start here), ARCHITECTURE.md (structure, full database reference), BACKLOG.md (10 bugs, 7 risks, 5 doc gaps, plus cleanup, test and feature items).
- **No code changed.** Fixes are queued in the backlog.

## Phase 8: rename and test build-out (Nov 6, late evening)
- **Rename:**
  - `cctool.py` → `catchup.py`
  - helper `cc*` functions → `mc*`
  - `cc-capture` dropped
  - chat-specific comment removed
  - versions not bumped: no behavior changed
- **Sync tool:** `tools/sync-helper.py` (now `tools/sync.py`, `npm run sync`) regenerates the page's helper copies.
- **Tests:** `npm test` now runs three suites, 165 checks:
  - Python: `catchup.py` plus repo checks
  - sim: the helper, now including a message deleted mid-run
  - page: in Chromium with a stand-in claude.ai runtime, including the full capture → import → build → render pipeline
- **Mutation check:** 9 deliberate breaks, all caught (one only after adding the missing test).
- **Found:** B11 (a reply link to #0 is ignored).

## Phase 9: overnight defect run (Nov 6–7)
- **Goal:** clear the defect backlog and keep checking, with every change as its own versioned PR and release.
- **Process:** v1.1.2 added CI and a push guard, and `tools/release.sh` made each release one command.
- **Releases:** v1.2.0 → v1.7.1, 12 in all. Each one: its own PR, CI green, squash-merged, tagged, released with its ZIP.
- **Cleared:** the original backlog: B1–B11, G1–G5, R1, R7, C2, C3, C5, C6, T1–T5.
- **Three independent reviews** (fresh agents, given the code but not the reasoning) found 26 more: B12–B37.
  - Round 2 caught two bugs created by round 1's fixes.
  - Round 3 targeted regressions since v1.4.1, mostly how the run-lock rules combined.
  - All are fixed, each with a test shown to fail on the code before it.
- **Guards added along the way, so mistakes like these can't recur:**
  - `PAGE_VERSION` must rise when the page changes
  - SKILL.md must document every db path, `meta/chat` field and outbox state the page uses
  - the helper's version strings must agree
  - the page's helper copies must match `helper.user.js`
- **Left:** risks that need the real Messenger (R2, R3, R5, R6, R9), cleanup (C1, C4) and features (F1–F6).

## Phase 10: public repo, cleanup, names (Nov 7)
- **Goal:** the owner's list: F2, F3, F4, C1, C4, R9, last names, and making the repo public for real branch protection. Done in logical chunks, each its own PR and release, asking where the owner had to decide.
- **Releases:** v1.7.2 → v1.14.1, nine in all:
  - **Public repo and branch protection (R8):** audited first for chat data.
  - **C1:** dead code removed. A read-only look at the live data showed range summaries were *live* (summary `fromI` 1654), so they stayed and got tests.
  - **C4:** Prettier and Ruff, pinned and enforced. It was measured first: the page grew 37%, which F8 won back. The page no longer stores the document skeleton.
  - **F8:** the userscript installs from the release and updates itself; the page lost its 30 KB embedded copy. `PAGE_VERSION` went 1.9 → 2.0, never 1.10, because the live page sits at 1.1.
  - **C7:** `SKILL.md` cut from 31.8 KB to 19.7 KB, since Claude reads it on every refresh. Moved text verbatim into `references/`, checked line by line and by an independent five-scenario walk-through, which found four gaps (fixed).
  - **F9, names:** a live look found Messenger prints nicknames or first names, while the avatar carries the full name.
    - Part 1: `fn` and `people/index`, shown by the owner's rule.
    - Part 2: a one-time backfill scan and the alias question.
  - **F3:** `relink` for links on messages already built.
  - **F4:** `selfcheck` names the Messenger hook that changed.
  - **F2:** faster far-up photo-reply parents. Its test exposed B38, a silent wrong link from a late focus, now refused.
- **Guards added:**
  - `SKILL.md` under 20 KB, and names every reference file
  - every `catchup.py` command documented
  - component minor versions one digit
  - the page stores no document skeleton
  - the release attaches the userscript
- **History rewrite (owner-approved, the one exception to PR-only):** the original chat's name, its raffle term and the old chat-prefixed code names were removed from every commit, commit message and tag with `git-filter-repo`. The old code names now read with a `cc` prefix (`cctool.py`, `ccScan`, …).
  - Checked before pushing: today's files matched the tested tree, and every released version's shipped files stayed byte-identical. Only the pre-release v1.1.0 changed.
  - Force-push was allowed for the one push, and protection was then restored as it was. All 26 tags were moved; release ZIPs were already clean.
  - Commit references in these docs point at the new commits (v1.14.2). GitHub still shows old PR diffs, which only GitHub Support can purge.
- **Left:** live checks (R2, R3, R5, R6, R9), G6, F1, F5, F6, F7.

## Phase 11: the document size cap (Nov 11)
- **Found** on the owner's page (read-only): `threading/current` at 185.6 KB and growing about 20 KB a day, `summary/current` at 249 KB, against the database's 256 KiB per-document cap. Refresh sessions had begun dropping older summaries to make room and wrote an undocumented `fromI` (BACKLOG B43).
- **v1.17.0:** threading and summary became collections of 1,000-message block documents with content-hashed ids; `catchup.py` writes only what changed through a manifest, refuses a document over 240 KiB, and never drops anything; page 2.3 merges the blocks back into the objects every view reads. Synthetic chats calibrated to the owner's page (`tests/synth.py`) keep every document at most 85 KB up to 50,000 messages.
- **Filed with it:** B41 (full names missing on the live page) and B42 (a text and its photo shown as two rows). Backlog-only edits now wait on a branch for the next real change (CLAUDE.md).

## Phase 12: one page for many chats, groups and replies (Nov 12–26)
About 40 releases, v1.21.0 → v1.53.x, each its own PR (CHANGELOG.md has them all). The main threads:
- **Scheduling (R6, R14):** the chain ladder with an `armId`, armed as each run starts.
- **Photos (R2, R13):** stored as they upload, then packed into day packs that ended the 5,000-file limit, with a caption per photo for search; GIFs too from helper 3.7 (F39).
- **Long histories (F15–F18, F29, F32):** older messages a day at a time, one summary per day with Copy for chat, and Ask and Views over the whole history with search tools.
- **Replies (F30, F35–F38):** the `replies` skill, then `reply-check` and scheduled reply checks; "@" mentions, photos and reactions from the page.
- **Several chats (F1 stages A and B) and Facebook groups (F25 G1):** one page and one schedule for every chat; the helper reads groups and notifications.
- **Threads (B62, B64):** Needs you opens threads in place; replies nest with no depth limit, one conversation per item with sections.
- **Process:** releases only on a green first-attempt `main` CI (`tools/ci-green.sh`); the decision board and GitHub issues feed the backlog.

## Working in a git worktree
Agents often work in a separate `git worktree`. Two things trip them up:
- **Run `npm ci` in a new worktree first.** A worktree shares the repository but not the untracked `node_modules/` or `.venv/`, and the sim tests serve Lexical from `node_modules/lexical/dist/`, so without it the sims fail. Then `npm run setup:py` for the pinned Ruff (`npm run fmt` and the format check use `.venv/bin/ruff`); Playwright's Chromium is shared per user, so `npm run setup` is only needed once per machine. CI's `test` job runs in `mcr.microsoft.com/playwright:v<version>-noble` (#219), so when `playwright` in `package.json` goes up, the image tag in `.github/workflows/test.yml` goes up with it (a test fails until it does).
- **Don't run `npm test` in the middle of a rebase before staging the resolved files.** `test_plugin_holds_only_shipped_files` reads `git ls-files plugin`, which lists each unmerged path once per conflict stage, so the test fails on duplicates that aren't real. Resolve, `git add` the files, then test (and `git rebase --continue`).

## Agent tooling (`.claude/`)
The agent roles, the two workflows, the routing hook and the `mc` project skill (`skills/mc/SKILL.md`) are committed under `.claude/` (CLAUDE.md › How work is executed). Both workflows take an object as `args` with a required `goRef`; without it they return `{status:"refused"}` before any agent starts. Two files they read stay out of the repo, in the main checkout (worktrees find them there):
- `.claude/local.json`: the owner's links and ids (their page, the decision board, the scratch bench, the Chrome checks may use). Copy `.claude/local.example.json` and fill it in.
- `.claude/private-terms.txt`: the terms `tools/privacy_grep.py` looks for (real names, chat names, the owner's ids), one per line (the script's header gives the format). Without it the check exits 2 rather than pass.

## Version map
| Thing | Versions |
|---|---|
| Helper (user-specific) | 2.0 → 2.1 → 2.2 (`cc-cmd`, `cc_result`) |
| Helper (generic) | 1.0 → 1.1 (`mc-cmd`, `mc_result`) → … → 1.5 (self-updating) → 1.9 → 2.0 (warnings, `post`) → … → 3.0 (groups) → 3.7 (GIFs) → 3.8; the current one is on STATUS.md's release line |
| Page | v1 … v43 user-specific → v44 generic (`PAGE_VERSION` 1.1) → … → 2.3 (block layout) → … → 4.1 (several chats) → … → 5.4 (groups) → … → 6.x; the current one is on STATUS.md's release line |
| Skill | user-specific skill (named after the original chat) → generic `messenger-catchup` v1.1 → a plugin (v1.15.0) with `setup` and `refresh` (v1.16.0), `replies` (v1.27.0) and `reply-check` (v1.34.0) |
| Build tool | `cctool.py` → `catchup.py` (Phase 8, same commands and behavior) |
| Release (`VERSION`) | v1.1.0 (tagged retroactively at `9c353de`) → v1.1.1 (Phases 7–8 plus the release process) → v1.1.2 (CI) → v1.2.0 (P1 fixes, page 1.2) → … → v1.7.1 (Phase 9) → v1.14.1 (Phase 10) → v1.17.0 (Phase 11) → v1.53.x (Phase 12). From here on, see CHANGELOG.md |
