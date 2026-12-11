---
name: mc
description: messenger-catchup project workflow, five verbs: status (what's released, open and pending), triage (size a bug, idea or complaint, file its issue and backlog row), board (check the decision board), build (start a decided item through the small or big workflow), verify (independently check that something works or was released). Use for "status", "what's pending", "triage this", "check the board", "build F55", "go ahead and build it", "verify the release", "did it work".
---

Routes to what already exists in this repo. The rules are in [CLAUDE.md](../../../CLAUDE.md) (How work is executed, Working with the owner); this file restates none of them. Handoffs go through the GitHub issue, the backlog row and the board, never through memory: triage, then the owner's go, then build, then verify, then board, then status. If `.claude/local.json` is missing or lacks a key a step needs, stop and report NOT CHECKED.

## status
Read-only, in the main session. Report releases (`gh release list --limit 5`), open PRs (`gh pr list`), `main`'s latest CI run, open issues (`gh issue list --state open`) against `docs/BACKLOG.md` on an up-to-date `origin/main`, and what's in flight. Touch the board only if the owner asked.

## triage
For a complaint, bug or idea. Do the intake CLAUDE.md describes, sized to the item; size it small or big; file the GitHub issue and the `docs/BACKLOG.md` row (with its issue number) and write the tier on both. Then stop and ask the owner. A complaint or a described fix is not a go.

## board
Only when the owner asks: run the `mc-board` agent and give its findings.

## build
1. Read the item's tier from its issue and backlog row. No tier: run triage first.
2. Find the go: the board item marked Decided, or the owner's explicit go in chat. If there is none, refuse and say what's missing.
3. Launch the workflow for the tier: `mc-small-change` or `mc-build-item`. Both take an object as `args`, never a string. `goRef` is required: the board item's id, or the owner's go quoted from chat. Other args are listed at the top of each script in `.claude/workflows/`.
4. Report at milestones, with tokens per step from the workflow's `usage`.

## verify
Run the `mc-verify` agent with the claim and where to look (a release, a PR, a page on claude.ai). Report what it saw; relay "NOT CHECKED" as it is. Run it before saying anything is done, working or released.
