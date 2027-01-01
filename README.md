# Messenger Catch-up (Claude plugin)

A Claude plugin that keeps a private **catch-up page** for your Facebook Messenger group chats and Facebook groups. Claude reads them in **your own Chrome** (Claude in Chrome) and stores everything in a claude.ai artifact that only you can open. Needs a paid Claude plan (Claude in Chrome requires one).

## What the page does
- **Several chats and groups on one page.** Setup creates the page for one chat. You add more chats (Add a chat beside the title, in Chats or in Settings ⚙: a Messenger link and how many days back to read) and Facebook groups (Settings › Add a group) yourself. To switch, pick a chat in **Chats**: on a wide window (960 px and up) a column on the left that stays in view and scrolls on its own, one click per chat; on a phone or a narrow window a folded "Chats (N)" list at the top, which folds again once you pick. Each entry has the chat's tag, how many messages need you and whether it's paused or waiting for its first refresh; the title names the chat on screen. **All chats** opens with a short summary across your chats, written at the end of each refresh, then a card per chat or group with what's new and what needs you; it also has an **Ask** across every chat and group whose answers say which chat or group each message or post is from, a **By day** with a section per chat (and each group's posts and comments that day), and **Stats** comparing the chats and groups (Show picks all, only chats or only groups); picking one chat shows its own tabs. Settings lists every chat and group with what differs from the defaults (replies, how often, paused, its chat); each opens its own screen (on a wide window beside the list) for its tag, replies, how often, photos or, for a group, its chat and Read, plus Pause and Remove. Each also has **On All chats**: whether it counts in All's totals (and Mark all caught up), in All's Ask, in Stats and By day, and in the summary across chats; its card shows on All either way. Change the order and For all chats are rows of their own.
- **For a chat:** **Summary** (Needs you, which leaves out what you've answered: a reply of yours to it, a later message of yours in its conversation, any reaction of yours on it, or banter that asks nothing, all marked by Claude's refresh; open questions, deals with claims and Sold/Pending, one card per conversation with its thread (Mark read is on the "Show the thread" line too, here and in Needs you), in the order you pick: Newest first, Oldest first or Most messages, remembered on this device), **Ask Claude** (questions over the whole history, citing messages; hover or tap a citation to see who wrote it, when, how it starts and its reactions), **Messages** (the chat threaded: each reply nested under the message it answers, with a rail that folds a branch; a conversation that answers a message from another one shows it above, and one that starts within 5 minutes of the chat's previous message shows that message faintly as "Just before", unless the refresh started it as a new topic on purpose; photos and GIFs, which turn with a swipe, a drag or a sideways scroll), **By day** (a summary of each day with "Copy for chat", plus what each refresh found; its message numbers show when you point at a line, or tap it on a phone), **Views** (pages you describe and Claude builds, which can keep themselves up to date) and **Stats**. **Mark caught up** is at the top and bottom of Summary and Messages (and Mark all caught up at the top and bottom of All chats, which says what it skipped). A marker never moves back, even from an old tab or another device; the header says when you last pressed it, and the last 20 presses are listed under Summary and All chats. On All chats, the points of the summary across chats you've caught up on in every chat they cite fold into "N points you've caught up on". A group has its own Mark caught up on its Summary: its Needs you and counts then leave out what came before, and a comment you answered later in its thread. **Mark read** on a conversation (in Messages' threaded view or on its Summary card) folds it into **Read (N)** at the bottom, on every device, until a new message joins it; it then comes back marked "N new since you read it". **✓ Done** on a Needs you item (a chat's or group's Summary, or All chats) takes it out of Needs you and every count, on every device, into a folded **Dismissed (N)** with Undo; it comes back when someone replies to it or its conversation goes on.
- **For a group:** **Summary** (what's new, and Needs you: your name in a comment, a reply to your comment, or an unread mention or reply from your notifications; the group's number in the chat column and on All chats counts the same items), **Posts** (newest activity first, new posts and comments marked, each reply under the comment it answers), **Ask** (questions about the group: Claude reads its most active posts and searches every post and comment; each citation, like #p12/c3, opens that comment in Posts), **By day** (each day's new posts and comments, placed by Facebook's ages; the numbers show on hover or tap) and **Stats** (posts and comments per day, the most active people, the busiest days and hours, and your own).
- **A group and its chat:** when a group goes with a chat (Add a group, or the group's Settings card), both Stats tabs end with **With …**: one timeline, the people in both, the group posts named in the chat, deals per seller, when each place is busy, you, and the topics they share. Under a chat message like "tent's up in the group", Messages shows **Probably:** and the group post it most likely means (same person, near the time, a word in common), which opens the post.
- **Reply from the page.** Each message has **Reply here** (with "@" to tag people and photos you attach) and **React**, also the earlier message a conversation replies to, shown above it. Queued replies and reactions go out at the start of every refresh, or right away when you ask Claude to **"send replies"**. Claude posts only what you queued, and only if you turned on auto-posting or confirm it in chat. A reaction Messenger didn't show right away isn't left on your list: the next refresh checks the message, and Claude's report says if it didn't go through.
- **Comment in a group from the page.** A group's Posts has **Comment here** on each post and **Reply here** on each comment (text only for now). They're queued like replies and posted by the helper, so they need helper posting on; the group's own setting (Settings › Queued comments) says whether they go out without asking.
- **Reactions count as answers.** A 👍 from you on a question to you answers it, a laugh never does; any reaction of yours on a message that names you or replies to you takes it out of Needs you (a laugh answers nothing asked): Ask and the summary read reactions by one meaning table (the plugin's `references/reactions.md`), and you can tell Claude when a reaction means something else in your chat. With the helper (4.0+), Claude also knows who reacted on the messages that ask or name you; without it, a reaction there reads as "probably yours".
- **Errors Claude can't fix are reported.** A run that hits one files it on this repo's issues, with your chats' names, people and ids taken out (a check refuses to file otherwise), or, if you'd rather, gives you a prefilled link. Settings › For all chats › Report errors Claude can't fix: ask the first time (default), automatically, or never.
- **A paste that isn't a capture says so, and a big capture goes over in parts.** Each refresh copies what it read and checks the copy by pasting it once in the Messenger tab before pasting on the page. If the page gets a paste that isn't a catch-up capture, it says so (its length and start). A capture too big for one paste is handed over in parts, so a photo that won't paste costs only that photo.
- **Photos and GIFs are stored** on the page, packed by day so they fit its storage, and searchable by what they show. One a refresh couldn't get is fetched again by the next; if a refresh skips that, the page tells you how soon it will be given up and how to ask Claude to fetch it.

## Install
This repo is a plugin marketplace. Add it once and the plugin updates with each release.
- **claude.ai or Claude Desktop:** Customize › Plugins › Add › Add marketplace › `roopesh/messenger-catchup`, then install **Messenger Catch-up**. Plugins added there follow your account, Claude Code included.
- **Claude Code:** `/plugin install messenger-catchup --marketplace roopesh/messenger-catchup` (or `/plugin marketplace add roopesh/messenger-catchup`, then `/plugin install messenger-catchup@rando-tools`). For updates without asking, turn on auto-update for the marketplace in `/plugin` › Marketplaces.
- **Without a marketplace:** download `messenger-catchup-plugin.zip` from the latest [GitHub release](https://github.com/roopesh/messenger-catchup/releases) (or build it with `./make-zip.sh`) and use Customize › Plugins › Add › Upload plugin. An uploaded copy doesn't update itself.

Code execution must be on (claude.ai: Settings › Capabilities › **Code execution and file creation**). Then open your group chat in Chrome and tell Claude: **"set up messenger catch-up"**. Claude creates your page, asks a few questions, loads a first stretch of history and sets up a refresh schedule.

**Moving from the uploaded skill (before v1.15.0):** install the plugin, then remove the old uploaded skill (Customize › Skills) so Claude doesn't see two copies. Your page and its data stay as they are.

## The four skills
You can ask in plain words; each also runs as a slash command.
| Skill | Ask | What it does |
|---|---|---|
| `setup` (`/messenger-catchup:setup`) | "set up messenger catch-up" | Checks the requirements, creates the page, asks a few questions, loads the first history, sets up the schedule. Also changes or stops the schedule, and schedules reply checks |
| `refresh` (`/messenger-catchup:refresh`) | "refresh my catch-up" (scheduled runs too) | Posts approved queued replies first, then reads every chat and group on the page, stores what's new, threads and summarizes it, and reports. A scheduled run stops after 15 minutes (30 or 45 if you choose, in Settings) and skips chats that aren't due; one you ask for refreshes everything |
| `replies` (`/messenger-catchup:replies`) | "send replies" | Posts the approved replies, reactions and group comments you queued, then stops: no refresh, so it's quick and cheap |
| `reply-check` (`/messenger-catchup:reply-check`) | "check replies" | A cheap check: one read of the page's settings plus one per active chat, handing over to `replies` only when a reply waits. Say **"schedule reply checks"** to have it run by itself every hour (the shortest interval Claude's schedulers allow), as a recurring task tied to your computer; "stop reply checks" ends it. For a reply right away, say **"send replies"** |

## Requirements (read this)
- Refreshes drive a Facebook tab in your Chrome, so they only run while your **computer is on, awake and unlocked**.
- **Chrome** with the **Claude in Chrome** extension, signed in to the same Claude account.
- Keep the **Claude Desktop app** open on that computer, signed in to the same account (Claude in Chrome needs it when Claude runs from claude.ai, the phone, Cowork or a scheduled run).
- **Facebook signed in**, language set to **English**.
- **When runs happen:** one short line at the top of the chat says when the last run was and when the next is about due ("Last run 10:01 AM · next about 10:58 AM"), or that a run is going, is overdue, left a chat at your time limit, or stopped (and why: "stopped at 9:07 AM: Messenger changed"). A scheduled run that started but hasn't begun refreshing may be waiting for you to approve something: the line says so, with a link to your Scheduled tasks page (claude.ai/code/routines) for a cloud scheduled task. **Runs in Settings ›** opens Settings › For all chats › **Runs**: the last run (its times, length, chats and new messages), the schedule and next run, how long runs usually take, and a run history: a chart of each run over 3 days with your time limit drawn in, one by day over 14 days, recent runs, and the runs that hit the limit, stopped early or never started.
- **Several Chromes?** Settings › For all chats › **Your Chromes** lists the Chromes your refreshes ran in. Name each one (the page and Claude's reports use your names, never Claude in Chrome's own labels, which change when it reconnects) and choose the Chrome for runs: refreshes and reply runs then use it, and stop with a note when it isn't connected. With no choice, Claude asks when several are connected, and a scheduled run stops.
- **Live connections.** claude.ai lets a page keep 64 live connections open. Settings › For all chats › **Live connections** shows how many the page holds (a page with a dozen chats holds about 41). If claude.ai ever refuses one, a notice at the top says part of the page isn't updating and to reload the tab.
- While a run is going, keep the Messenger tab Claude opened **in front** in its window; each run closes its tabs when it ends.
- Missed runs are skipped; the next run catches up.

## Optional helper (recommended)
The helper (`helper.user.js`) is a userscript for Tampermonkey or Violentmonkey. It makes refreshes faster and cheaper, and makes "Reply in Messenger" links land on the exact message. Without it, Claude injects the same code on each run, except that GIFs are then kept as links rather than stored. A refresh also injects the current copy when the installed one is older than the plugin's (a Chrome whose userscript manager never updated it), and says so in its report.

Install it from [https://github.com/roopesh/messenger-catchup/releases/latest/download/helper.user.js](https://github.com/roopesh/messenger-catchup/releases/latest/download/helper.user.js) (the extension opens its install page). Installed copies update themselves from this repo's latest release, and the page tells you when a Chrome's helper is behind, naming that Chrome.
- It runs on facebook.com's **messages**, **groups** and **notifications** pages with your session, so you're trusting this repo's releases. Only the owner can publish them, and `main` is branch-protected.
- On groups and notifications it only reads: it never clicks inside a post and never opens a notification, except to post a comment you queued and approved (helper posting on): then it clicks that comment's Reply and types in the comment box. Reading the notifications page does clear Facebook's red badge.
- Since helper 4.0 it opens Messenger's "see who reacted" list on new messages that reply to you, name you or ask a question (at most 30 a refresh), reads it and closes it with Escape. It never clicks inside that list, where a click on your own row would remove your reaction. Since helper 4.1 each refresh also reads reactions again on messages already stored, back to your last Mark caught up (at most 400 messages and a minute), and on the open questions and messages to you from the last 3 days, so a 👍 you give a question after it was stored counts as your answer, and a mention you answer with your own 👍 leaves Needs you.
- Since helper 3.7 it asks Tampermonkey for permission to read Facebook's image servers (`fbcdn.net`, `fbsbx.com`), which it uses to store GIFs on the page. Without that permission GIFs stay links to Messenger.
- It posts a reply itself only if you ask Claude to turn on helper posting. Real "@" mentions, photo replies and group comments need helper posting; without it, a mention goes out as plain text and a photo reply or a group comment waits in the queue.

## Layout
| Path | What it is |
|---|---|
| `.claude-plugin/marketplace.json` | Makes this repo a marketplace listing the plugin |
| `plugin/` | The plugin, exactly what users install |
| `plugin/.claude-plugin/plugin.json` | Plugin name and version (always the release version) |
| `plugin/skills/refresh/SKILL.md` | Instructions Claude follows on every run (the refresh) |
| `plugin/skills/refresh/references/` | Instructions Claude reads only when needed: several chats, groups, the first run, updating the page, the outbox and posting, photos, day summaries, reports, people, the database, scheduling, troubleshooting and more |
| `plugin/skills/refresh/assets/page.html` | The catch-up page template (settings come from the page's database) |
| `plugin/skills/refresh/assets/helper.user.js` | Optional userscript; also injectable |
| `plugin/skills/refresh/scripts/catchup.py` | Builds threading, summaries and day summaries, checks every rule, plans runs over several chats and checks the summary across them |
| `plugin/skills/setup/SKILL.md` | First-time setup: requirements, the page, the questions, the schedule; hands the first capture to refresh |
| `plugin/skills/replies/SKILL.md` | "Send replies": posts what you queued and stops |
| `plugin/skills/reply-check/SKILL.md` | "Check replies": the frequent check that hands a waiting reply to replies |
| `plugin/skills/setup/`, `plugin/skills/replies/` `assets/` and `references/` | Copies of shared files, generated by `npm run sync`; edit the refresh skill's files, never these |
| `tests/` | Python tests for `catchup.py` and the repo; Playwright tests for the helper (simulated Messenger and Facebook groups) and the page |
| `tools/` | `sync.py` (`npm run sync`), `release.sh`, `ci-green.sh`, `docs_check.py` and `privacy_grep.py`; dev only |
| `.claude/` | The agent roles, workflows and routing hook that build and release changes ([CLAUDE.md](CLAUDE.md) › How work is executed); dev only |
| `package.json` | Test tooling (Playwright, Prettier, Lexical for the simulated composer); not part of the plugin |

## Tests
```
npm ci             # once per clone or worktree
npm run setup      # once: Playwright's Chromium, the pre-push hook, .venv with the pinned Ruff
npm test
```
Three suites, about 2 minutes: Python tests for `catchup.py` and the repo; the helper on a simulated Messenger and Facebook group; and the page in Chromium with a stand-in claude.ai runtime, including the full capture → import → build → render pipeline. Details in [docs/STATUS.md](docs/STATUS.md).

## Development docs
Changes go through a PR with a version bump; see [CLAUDE.md](CLAUDE.md) and [CHANGELOG.md](CHANGELOG.md).
- [docs/STATUS.md](docs/STATUS.md): **start here**: current state, how to test, change and release
- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md): how the parts fit, full database reference
- [docs/BACKLOG.md](docs/BACKLOG.md): open bugs, risks, checks and features, by priority
- [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md): history, phase by phase, and working in a git worktree
- [docs/DECISIONS.md](docs/DECISIONS.md): what was chosen, why, and what was rejected
- [docs/EXPERIMENTS.md](docs/EXPERIMENTS.md): benchmarks, threading evaluations, test results
- [docs/LEARNINGS.md](docs/LEARNINGS.md): platform limits and gotchas

## Privacy
- Each user's data lives only in their own private claude.ai artifact.
- The plugin contains no personal data. Facebook is read-only except for the replies, reactions and group comments you queue, and those are posted only if you turn on auto-posting (for the page, a chat or a group) or confirm each one in chat.

## Caveat
Facebook changes its pages often. If reading starts failing, the labels and markup the helper relies on may have changed; the helper's checks name what it couldn't find.
