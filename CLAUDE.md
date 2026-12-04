# Working in this repo

Start with [docs/STATUS.md](docs/STATUS.md) (current state, how to test, change and release) and [docs/BACKLOG.md](docs/BACKLOG.md).

## Every change: branch → PR → version → merge
The owner's standing rule. No exceptions for "small" changes, docs or tests.
1. **Never commit to `main`.** Branch from an up-to-date `main` (`fix/…`, `feat/…`, `docs/…`, `release/vX.Y.Z`).
2. **Version it in the same PR:** bump `VERSION`, set the same version in `package.json` (`npm version X.Y.Z --no-git-tag-version`) and in `plugin/.claude-plugin/plugin.json`, and add a `CHANGELOG.md` entry dated today (`## [X.Y.Z] - YYYY-MM-DD`). `npm test` fails if they disagree. Installed plugins update only when the plugin's version changes.
   **Docs in the same PR:** a release that changes what users see or how the project works updates `README.md` and `docs/STATUS.md`, and every PR sets STATUS's release line to the new version with its page and helper versions (a test checks).
   **Every PR considers the docs:** its body carries a `Docs:` line naming the docs it updated (README, STATUS, DECISIONS, ARCHITECTURE, DEVELOPMENT, CLAUDE.md, AGENTS.md, skill references…), or `Docs: none needed — <reason>`. CI's `docs` check fails without it, or when a named doc wasn't changed.
3. **`npm test` must pass** before opening the PR. Say in the PR what you ran and what it printed. Run `npm run setup` once per clone: it installs Chromium, the `pre-push` hook that blocks direct pushes to `main`, and a `.venv` with the pinned Ruff.
4. **Open the PR** with `gh pr create`. The template's checklist must be filled in honestly.
5. **Wait for CI** (`gh pr checks --watch`): `test` and `version-bump` must pass. Then **merge** with `gh pr merge --squash --delete-branch` and `git switch main && git pull`. After the merge, `main`'s own CI run (`test` and `pr-only`) must pass too, on its first attempt: watch it (`gh run list --branch main --limit 1`, then `gh run watch <id>`).
6. **Tag and release** the merge commit: `tools/release.sh` on an up-to-date `main` (it first refuses unless `main`'s CI for that commit passed on its first attempt, `tools/ci-green.sh`; then it tags `vX.Y.Z`, builds the plugin ZIP from the tag, checks its version, and publishes the GitHub release with the changelog entry and the userscript). Marketplace installs pick up the merge on `main` itself; the release serves the userscript's self-update and ZIP uploads.

## How work is executed
- **Plan:** analysis, options and the build plan come from the strongest model at high effort.
- **Build:** the build, merge and release run on a mid-tier model, following the plan.
- **Test:** `npm test`, CI, the claude.ai bench check list and post-release evidence collection run on a small model, which only reports what it saw.
- **Evaluate:** the strongest model checks the result against the plan and returns PASS, FIX (numbered findings) or RE-PLAN.
- **Fix loop:** at most two fix rounds, then a re-plan. A red CI goes back to the evaluator and through the same fix loop, never re-run.
- **Small, behavior-neutral changes** (docs, tests, tooling; PATCH) skip the plan and get a short review.
- The local agent definitions and saved workflows live under `.claude/` (not committed).

## A failing test is never ignored
A red test, locally or in CI (a PR or `main`), is fixed at its cause or raised with the owner before anything else moves. Never re-run it until it goes green, call it a flake and carry on, or file it for later. A test that depends on timing is a bug in the test: make it deterministic, and fix every test built the same way. Say in the PR what failed and what you did about it.

## Versioning (semver for the skill as a whole)
- **MAJOR:** users must redo setup, or the database layout changes incompatibly.
- **MINOR:** new features, or behavior users or Claude can notice (SKILL.md procedure changes, page features, skill names).
- **PATCH:** fixes, docs, tests, tooling, behavior-neutral refactors.
- **Component versions** are separate and bumped only when that part changes:
  - `PAGE_VERSION` in `plugin/skills/refresh/assets/page.html`: Claude republishes users' pages when it rises.
  - The helper version (four strings in `plugin/skills/refresh/assets/helper.user.js`; a test checks they agree). Installed copies (1.5+) update themselves from the latest release, which `tools/release.sh` attaches the userscript to.
  - Keep both minor parts one digit (1.9 → 2.0, never 1.10). Read as decimals, 1.1 and 1.10 look equal. A test enforces it.
  - Note either change in the changelog entry.

## Page changes: check them on the real host
The page tests run the page as its own document in Chromium with a stand-in runtime. That isn't claude.ai: the artifact viewer handles links, navigation and storage its own way (v1.26.1: tab clicks did nothing there while every test passed).
- The stand-in imitates what's known of the viewer (a same-page `#hash` link doesn't reach the page). When the real host turns out to behave differently, make the stand-in do the same, so the whole suite runs under it.
- Before calling a page release done, open it on claude.ai: publish the PR's `page.html` to a scratch artifact of your own (never the owner's page), open it in Chrome, and click through every tab and every new or changed control. Say in the PR what you checked.
- "Released" isn't "working on the owner's page": their page updates at their next refresh. Check it then (`meta/chat.pageVersion`, a look at the page) before saying it works for them.

## Other rules
- The repo is **public**. Never commit real names, nicknames or message text from anyone's chat (code, tests, docs, commit messages, PR bodies). Use the mock cast (Ana, Ben, Cy, Dee, You).
- Run `npm run fmt` before committing: Prettier for the page, helper and JS tests, and Ruff for Python. It also runs `npm run sync`, which regenerates the page's embedded copies of the helper. `npm test` starts with `fmt:check` and fails on unformatted files. One statement per line keeps merge conflicts down to edits that really overlap.
- **The repo is a plugin marketplace.** `.claude-plugin/marketplace.json` lists the plugin in `plugin/`, and everything under `plugin/` reaches users, so dev files stay outside it (a test lists what's allowed). No top-level `plugin/bin/`: claude.ai refuses plugins that have one. Four skills, `setup`, `refresh`, `replies` (posts queued replies without a refresh) and `reply-check` (a frequent scheduled check: reads `meta/chat` and one outbox per active chat, then hands a waiting reply to `replies`); a skill can only count on its own folder, so setup carries copies of the page, `references/database.md` and `references/scheduling.md`, and replies carries copies of the posting references, `references/helper.md`, `references/database.md` and the helper (`tools/sync.py` lists them). Edit the refresh skill's files and run `npm run sync`; `npm test` fails on a stale copy. Skill files refer to each other relative to the skill's folder (`${CLAUDE_SKILL_DIR}` in Claude Code and Cowork; the folder holding `SKILL.md` in chat).
- `plugin/skills/refresh/assets/page.html` holds the page **without** the document skeleton (`<!doctype html>…<body>`): the Artifact tool adds it at publish time. A test enforces this.
- A skill's `SKILL.md` and `references/*.md` (under `plugin/skills/<name>/`) are what Claude executes for users. Treat edits to them as behavior changes. `SKILL.md` is read on **every** refresh, so keep it to what a refresh needs (a test caps it at 20 KB), and put anything needed only sometimes in a reference file that `SKILL.md` names, saying when to read it.
- **Backlog and GitHub issues** (the owner's rules):
  - **A backlog review includes the issues.** When asked what's on the backlog, also run `gh issue list --state open`, and triage every open issue: it goes on `docs/BACKLOG.md` with its issue number, or gets closed as won't do with a short reason. An issue that's already done is closed with a pointer to the release.
  - **Finished work cleans up after itself.** In the PR that finishes an item, remove its row and section from `docs/BACKLOG.md` (don't mark it done; CHANGELOG.md keeps the history by ID) and close its issues (`Closes #N` in the PR body). Any check left open moves to an open item, such as L1.
  - File anything new you find.
- Backlog-only edits don't get their own PR: they wait on a branch and ship with the next real change.
