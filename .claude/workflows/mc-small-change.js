export const meta = {
  name: "mc-small-change",
  description: "messenger-catchup small path (skill text, CI, docs, tooling, few-line fixes; no page, helper or database-layout change): one Sonnet builder builds, runs npm test and watches CI, one Opus diff review (2 fix rounds), the builder releases",
  phases: [
    { title: "Build", detail: "Sonnet high builds to an open PR, runs npm test and watches CI" },
    { title: "Review", detail: "Opus high diff review" },
    { title: "Fix", detail: "Sonnet high applies findings and watches CI" },
    { title: "Release", detail: "Sonnet high merges and releases after PASS" },
  ],
}

// args: { id, issue, spec, session, date, goRef }  (spec = what to change, written by the main session; no plan step)
//   goRef (required, non-empty string): the owner's go for this build, a board item marked Decided or the owner's go quoted from chat (F55, #238).
//   Without it the script returns { status: "refused", why } before any agent starts. Pass an object as args, never a string.
// The owner's links and ids are in the main checkout's uncommitted .claude/local.json; the agents read them there.
const A = args && typeof args === "object" ? args : {}
if (typeof A.goRef !== "string" || !A.goRef.trim()) return { status: "refused", why: "goRef is required: the board item marked Decided, or the owner's go quoted from chat. Pass args as an object, e.g. { id, issue, spec, session, date, goRef }. Nothing was started." }
const ROLE = r => "Your role and rules are in .claude/agents/" + r + ".md in the main checkout (your starting directory): read it first and follow it. "
const ITEM = "Small change " + A.id + (A.issue ? " (GitHub #" + A.issue + ")" : "") + ". Today: " + A.date + ". Owner's go: " + A.goRef + ". Session link for commit trailers and PR bodies: " + A.session + ". Spec (treat it as the plan): " + A.spec + " "
const SMALL = "This is the small path (CLAUDE.md › How work is executed): no page, helper or database-layout change, no change to what runs write to the owner's page, and no one-time write to it. If the change turns out to need any of that, stop and report it instead of building. "
// usage: tokens spent by each step (measured, not capped)
const usage = {}
let last = budget.spent()
const step = k => { const n = budget.spent(); usage[k] = n - last; last = n }

const BUILT = { type: "object", properties: { pr: { type: "number" }, branch: { type: "string" }, worktree: { type: "string" }, tests: { type: "string" }, ciAllGreen: { type: "boolean" }, ci: { type: "string" }, deviations: { type: "string" } }, required: ["pr", "branch", "worktree", "tests", "ciAllGreen", "ci", "deviations"] }
const VERDICT = { type: "object", properties: { verdict: { type: "string", enum: ["PASS", "FIX", "RE-PLAN"] }, findings: { type: "array", items: { type: "string" } }, why: { type: "string" } }, required: ["verdict", "findings", "why"] }
const RELEASED = { type: "object", properties: { ok: { type: "boolean" }, tag: { type: "string" }, prRuns: { type: "string" }, mainRun: { type: "string" }, red: { type: "string" } }, required: ["ok", "tag", "red"] }
const CI = "Watch CI yourself (small path in your role) and report every check and every run on the branch. "

let built = await agent(ROLE("mc-build") + ITEM + SMALL + "Phase: BUILD (small path). " + CI, { label: "build", phase: "Build", model: "sonnet", effort: "high", schema: BUILT })
if (!built) return { status: "failed", step: "build", usage }
step('build')

let verdict = null
for (let round = 0; round <= 2; round++) {
  verdict = await agent(ROLE("mc-eval") + ITEM + SMALL + "Small-path review, round " + round + " of 2: check the diff (gh pr diff " + built.pr + ") does what the spec says and nothing more, stays small, tests and CI are clean (check `gh pr checks " + built.pr + "` yourself), privacy holds. Builder's report: " + JSON.stringify(built) + (round === 2 ? " Last round: if it doesn't pass, answer RE-PLAN." : ""), { label: "review-" + round, phase: "Review", model: "opus", effort: "high", schema: VERDICT })
  step("review" + round)
  if (!verdict || verdict.verdict !== "FIX" || round === 2) break
  const fixed = await agent(ROLE("mc-build") + ITEM + "Phase: FIX. PR #" + built.pr + ", worktree " + built.worktree + ". Apply exactly these findings: " + JSON.stringify(verdict.findings) + " " + CI, { label: "fix-" + (round + 1), phase: "Fix", model: "sonnet", effort: "high", schema: BUILT })
  if (fixed) built = fixed
  step("fix" + (round + 1))
}
if (!verdict || verdict.verdict !== "PASS") return { status: verdict && verdict.verdict === "RE-PLAN" ? "re-plan" : "not-passed", built, verdict, usage }

const rel = await agent(ROLE("mc-build") + ITEM + "Phase: RELEASE. The reviewer returned PASS. PR #" + built.pr + ", worktree " + built.worktree + ".", { label: "release", phase: "Release", model: "sonnet", effort: "high", schema: RELEASED })
step('release')
if (!rel || !rel.ok) {
  const v2 = await agent(ROLE("mc-eval") + ITEM + "A red check or failure during release. Diagnose from the logs (gh run view --log-failed) and give the fix; never advise a re-run. Release report: " + JSON.stringify(rel), { label: "eval-release", phase: "Review", model: "opus", effort: "high", schema: VERDICT })
  step('evalRelease')
  return { status: "release-blocked", verdict: v2, built, usage }
}
return { status: "released", tag: rel.tag, pr: built.pr, release: rel, usage }
