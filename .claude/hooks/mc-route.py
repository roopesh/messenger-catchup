#!/usr/bin/env python3
"""messenger-catchup routing hook (PreToolUse, wired in .claude/settings.json). Builds run in agents (CLAUDE.md › How
work is executed): a builder agent on the small path, the build workflow for page, helper and owner-data releases.
So this hook asks the owner before the main session hand-builds (edits product files, commits, pushes, opens or
merges a PR, releases, bumps a version), and before an ad-hoc agent opens or merges a PR or releases. Starting a
builder or reviewer agent is the normal path and isn't asked about. Workflow agents and everything else: no opinion
(normal permissions apply).
Kill switch: create ~/.claude/mc-route-off (or set MC_ROUTE_OFF=1). Every ask is logged to ~/.claude/mc-route.log."""

import json
import os
import re
import sys
import time

# the checkout this hook sits in, its sibling worktrees (`../mc-<id>`) and the main checkout; product files are what a
# PR ships: the plugin, tests, tools, CI, the versioned and doc files, and the committed .claude/ tooling
REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PARENT = os.path.dirname(REPO)
ROOTS = re.escape(PARENT) + r"/(?:messenger-catchup|mc-[^/]+|" + re.escape(os.path.basename(REPO)) + r")/"
PRODUCT = re.compile(
    ROOTS
    + r"(?:plugin/|tests/|tools/|\.github/|README\.md$|CLAUDE\.md$|AGENTS\.md$|CHANGELOG\.md$|VERSION$|\.gitignore$"
    + r"|package(?:-lock)?\.json$|docs/(?!BACKLOG\.md$)"
    + r"|\.claude/(?:agents/|workflows/|hooks/|settings\.json$|local\.example\.json$))"
)
START = r"(?:^|[;&|(]\s*|\bthen\s+|\bdo\s+)(?:cd\s+\S+\s*&&\s*)?(?:bash\s+|sh\s+|\./)?"
BUILD_CMD = re.compile(
    START
    + r"(git\s+(?:-C\s+\S+\s+)?commit|git\s+(?:-C\s+\S+\s+)?push|gh\s+pr\s+(?:create|merge)|tools/release\.sh"
    + r"|npm\s+version)\b"
)
PR_CMD = re.compile(START + r"(gh\s+pr\s+(?:create|merge)|tools/release\.sh)\b")
WF = {"workflow-subagent", "mc-build", "mc-plan", "mc-test", "mc-eval"}
EDITS = ("Edit", "Write", "MultiEdit", "NotebookEdit")


def reason_for(d):
    """why this tool call needs the owner's OK, or None"""
    tool, ti = d.get("tool_name", ""), d.get("tool_input") or {}
    atype = d.get("agent_type") or ""
    if not d.get("agent_id"):  # the main session
        path = ti.get("file_path", "") or ti.get("notebook_path", "")
        if tool in EDITS and PRODUCT.search(path):
            return "the main session wants to edit a product file (" + os.path.basename(path) + ")"
        m = BUILD_CMD.search(ti.get("command", "")) if tool == "Bash" else None
        if m:
            return "the main session wants to run: " + m.group(1)
        return None
    m = PR_CMD.search(ti.get("command", "")) if tool == "Bash" and atype not in WF else None
    if m:
        return "an ad-hoc " + (atype or "agent") + " agent wants to run: " + m.group(1)
    return None


def main():
    if os.environ.get("MC_ROUTE_OFF") or os.path.exists(os.path.expanduser("~/.claude/mc-route-off")):
        return 0
    d = json.load(sys.stdin)
    reason = reason_for(d)
    if not reason:
        return 0
    msg = (
        "Workflow check: "
        + reason
        + ". Builds go to a builder agent (small changes) or the build workflow (page, helper, owner data)."
        + " Approve to let it proceed anyway, or deny and say 'use an agent'."
    )
    try:
        with open(os.path.expanduser("~/.claude/mc-route.log"), "a") as f:
            line = {"t": time.strftime("%Y-%m-%dT%H:%M:%S"), "agent": d.get("agent_type") or "main"}
            f.write(json.dumps(dict(line, tool=d.get("tool_name", ""), reason=reason)) + "\n")
    except OSError:
        pass
    out = {"hookEventName": "PreToolUse", "permissionDecision": "ask", "permissionDecisionReason": msg}
    print(json.dumps({"hookSpecificOutput": out}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
