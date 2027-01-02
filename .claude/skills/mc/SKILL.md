---
name: mc
description: messenger-catchup project workflow, five verbs: status (what's released, open and pending), triage (size a bug, idea or complaint, file its issue and backlog row), board (check the decision board), build (start a decided item as text-only, small or big), verify (independently check that something works or was released). Use for "status", "what's pending", "triage this", "check the board", "build F55", "go ahead and build it", "verify the release", "did it work".
---

Routes to what already exists in this repo. The rules are in [CLAUDE.md](../../../CLAUDE.md) (How work is executed, Working with the owner); this file restates none of them. Handoffs go through the GitHub issue, the backlog row and the board, never through memory: triage, then the owner's go, then build, then verify, then board, then status. If `.claude/local.json` is missing or lacks a key a step needs, stop and report NOT CHECKED.

## status
Read-only, in the main session. Report releases (`gh release list --limit 5`), open PRs (`gh pr list`), `main`'s latest CI run, open issues (`gh issue list --state open`) against `docs/BACKLOG.md` on an up-to-date `origin/main`, and what's in flight. Touch the board only if the owner asked.

## triage
For a complaint, bug or idea. Do the intake CLAUDE.md describes, sized to the item, and run its testing, experiments, probes and prototypes yourself, in scratch (an experiment the owner's chats would see still needs their yes first); the owner gets no homework you could have done. Size it small or big; file the GitHub issue and the `docs/BACKLOG.md` row (with its issue number) and write the tier on both. End with every decision the owner must make as a board card, never a chat question alone: `items/<id>` plus `decisions/<id>` with stage `yours` and `ask`, as `.claude/board/README.md` describes, each with a control (options with a selector, or a button), clear and defined, with your recommendation first. A complaint or a described fix is not a go.

## board
"Check the board" is intake, triage and board updates in one go, only when the owner asks:
1. Run the `mc-board` agent. It applies its own board writes (stage, work line, `ask`, new rows or cards, closing a card, thread replies) and reads them back. Never ask before those routine writes.
2. Triage (above) every new or untiered open issue, every new comment on an open issue, and every unanswered owner note.
3. Report what changed and what needs the owner, in the owner's local time (`meta/chat.tz`); what needs them is already a card on the board.

## build
1. Read the item's tier from its issue and backlog row. No tier: run triage first.
2. Find the go: the board item marked Decided, or the owner's explicit go in chat. If there is none, refuse and say what's missing.
3. Launch by tier. **Text-only:** call the `mc-build` agent directly, quoting `goRef` (the board item's id, or the owner's go) in the prompt; it stops at the open PR with CI green and reports the diff; read it, reply PASS or numbered findings, and on PASS the same builder merges and releases. **Small:** workflow `mc-small-change`. **Big:** workflow `mc-build-item`. Both workflows take an object as `args`, never a string, and `goRef` is required (the board item's id, or the owner's go quoted from chat); other args are listed at the top of each script in `.claude/workflows/`.
4. Report at milestones, with tokens per step from the workflow's `usage`.

## verify
Run the `mc-verify` agent with the claim and where to look (a release, a PR, a page on claude.ai). Report what it saw; relay "NOT CHECKED" as it is. Run it before saying anything is done, working or released.
