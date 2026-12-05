# Filing an issue for an error you can't resolve

Read this when a run hits an error that neither SKILL.md's steps nor `references/troubleshooting.md` resolve, after its retries. The plugin's repo is public, so what you file is public under the user's GitHub account.

**File for:** an error the procedure doesn't cover or says to stop on, and that isn't the user's to fix: a helper `err` with no rule, an import or verify that fails after its retries, a crash or refusal in `catchup.py` you can't clear, a run stopped by something in the skill (two Chromes, #137), a `selfcheck` not ok ("Messenger changed": troubleshooting.md), or a limit that keeps holding chats back. **Not for:** the user's own choices, a state the page already shows as pending, a sleeping computer or hidden tab, or anything the steps already handle.

## Consent
`meta/chat.issues` (the page's Settings › For all chats › Report errors Claude can't fix):
- `"auto"`: file it, then say so in the report with the issue's link.
- `"never"`: don't file; the report gives the prefilled link (below) so the user can.
- missing or null: not asked yet. A run the user started: ask once in chat ("File it on the plugin's public GitHub, redacted? From now on: always, or never?"), write their answer to `meta/chat.issues` (pinned), then act on it. A scheduled run: don't file; the report gives the prefilled link and asks the question.

## The draft
Write DRAFT.md in the run's folder, the same shape as #136 and #137:
- A title: what failed, in the skill's own words ("Backfill scan stops at a false top of the chat"), never a chat's name.
- **What happened:** plugin, page and helper versions, the run (its `by`, time and zone), the step and the command, the result object with ids and text taken out, and what you tried.
- **Expected:** what the procedure says should happen.
- **Workaround:** what the run did instead, and what the user saw.
- Refer to chats as "the first chat", "an added chat" or "a group", and to people as "a member" or "the owner". No message text, names, chat keys, thread, group or message ids, or addresses with ids.

## The check
`python3 scripts/issuecheck.py DRAFT.md META.json [PEOPLE.json …]` (in this skill's folder; META.json: `meta/chat` as you got it; PEOPLE.json: each chat's `people/index`, `KEY_people/index` for an added chat, that you have or can get). It refuses (`ok:false`) when the draft holds any chat's or group's name, short name, tag, key, thread or group id, the owner's name or an alias, a person's name from PEOPLE.json, a message id (`mid.$…`), a Facebook or Messenger address, or a long number; `hits` names each one. Fix the draft and run it again; never file while it refuses. `ok:true` also prints `title`, `body` and `link` (a prefilled "new issue" link, kept short enough to open).

## Duplicates
Before filing, `gh issue list --repo roopesh/messenger-catchup --state open --search "<a few words of the title>"`. When an open issue describes the same failure, add a 👍 to it instead (`gh api repos/roopesh/messenger-catchup/issues/N/reactions -f content=+1`) and name it in the report; don't comment and don't file another.

## Filing
`gh issue create --repo roopesh/messenger-catchup --title "<title>" --body-file BODY.md` with the checked `title` and `body` (BODY.md: the `body` it printed). Never edit the text after the check; check again after any change. Without `gh` (not installed, not signed in) or a GitHub connector that creates issues, give the `link` in the report instead. Either way, the report names the issue or the link in one line.
