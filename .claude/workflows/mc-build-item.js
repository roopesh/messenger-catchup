export const meta = {
  name: "mc-build-item",
  description: "messenger-catchup big path (page or helper release, a database-layout change or a change to what runs write to the owner's page, or a one-time write to it): Opus plan, Sonnet build, Haiku npm/CI test + Sonnet browser checks, Opus evaluate (2 fix rounds), Sonnet release",
  phases: [
    { title: "Plan", detail: "Opus high writes the build plan" },
    { title: "Build", detail: "Sonnet high builds to an open PR" },
    { title: "Test", detail: "Haiku medium runs npm test and reads CI; Sonnet high runs the bench script" },
    { title: "Evaluate", detail: "Opus high judges against the plan" },
    { title: "Fix", detail: "Sonnet high applies findings" },
    { title: "Release", detail: "Sonnet high merges and releases after PASS" },
  ],
}

// args: { id, issue, decision, planPath?, session, date }; resume mode adds { pr, worktree, benchCheck?, resumeNote? } and skips plan and build  planPath defaults to .claude/plans/<slug>.md in the main checkout (public); the private plan sits beside it as -private.md  (decision = the owner's pick, quoted from the board)
// The owner's links and ids (owner's page, board, scratch bench, Chromes) are in the main checkout's uncommitted .claude/local.json; the agents read them there.
const A = args || {}
const ROLE = r => "Your role and rules are in .claude/agents/" + r + ".md in the main checkout (your starting directory): read it first and follow it. "
const ITEM = "Item " + A.id + " (GitHub #" + A.issue + "). Owner's decision: " + A.decision + ". Today: " + A.date + ". Session link for commit trailers and PR bodies: " + A.session + ". "
// usage: cumulative tokens spent after each step (measured, not capped)
const SLUG = String(A.id || "item").split(/[ (]/)[0]
const PUB = A.planPath || ".claude/plans/" + SLUG + ".md"
const PRIV = PUB.replace(/\.md$/, "-private.md")
const PLANS = "Public plan: " + PUB + " (committed to the branch as docs/plans/" + SLUG + ".md); private plan: " + PRIV + ". "
const usage = {}
let last = budget.spent()
const step = k => { const n = budget.spent(); usage[k] = n - last; last = n }

const PLAN = { type: "object", properties: { planPath: { type: "string" }, summary: { type: "string" }, benchCheck: { type: "boolean" } }, required: ["planPath", "summary", "benchCheck"] }
const BUILT = { type: "object", properties: { pr: { type: "number" }, branch: { type: "string" }, worktree: { type: "string" }, tests: { type: "string" }, deviations: { type: "string" } }, required: ["pr", "branch", "worktree", "tests", "deviations"] }
const TESTED = { type: "object", properties: { npmExit: { type: "number" }, counts: { type: "string" }, fails: { type: "array", items: { type: "string" } }, ciAllGreen: { type: "boolean" }, ciRed: { type: "array", items: { type: "string" } }, bench: { type: "string" }, screenshots: { type: "array", items: { type: "string" } } }, required: ["npmExit", "counts", "fails", "ciAllGreen", "ciRed", "bench"] }
const VERDICT = { type: "object", properties: { verdict: { type: "string", enum: ["PASS", "FIX", "RE-PLAN"] }, findings: { type: "array", items: { type: "string" } }, why: { type: "string" } }, required: ["verdict", "findings", "why"] }
const RELEASED = { type: "object", properties: { ok: { type: "boolean" }, tag: { type: "string" }, prRuns: { type: "string" }, mainRun: { type: "string" }, red: { type: "string" } }, required: ["ok", "tag", "red"] }

// Resume mode: args.pr (+ worktree, benchCheck) skips plan and build and starts from a rebase of the open PR
let plan, built
if (A.pr) {
  plan = { planPath: PUB, summary: "resumed", benchCheck: A.benchCheck !== false }
  built = await agent(ROLE("mc-build") + ITEM + "Phase: FIX. Resume an existing PR: rebase PR #" + A.pr + " (worktree " + A.worktree + ") onto an up-to-date origin/main, resolve conflicts, take the next free versions if main moved, npm run fmt and npm test, push. " + (A.resumeNote || "") + " " + PLANS + "Commit docs/plans/" + SLUG + ".md from the public plan if the branch doesn't have it yet." + (plan.benchCheck ? ". Then publish the PR's page.html to the scratch bench as your role says." : ""), { label: "resume", phase: "Fix", model: "sonnet", effort: "high", schema: BUILT })
  if (!built) return { status: "failed", step: "resume", usage }
  step('resume')
} else {
  plan = await agent(ROLE("mc-plan") + ITEM + "Write the public plan to " + PUB + " and the private plan to " + PRIV + ".", { label: "plan", phase: "Plan", model: "opus", effort: "high", schema: PLAN })
  if (!plan) return { status: "failed", step: "plan", usage }
  step('plan')
  built = await agent(ROLE("mc-build") + ITEM + "Phase: BUILD (big path). " + PLANS + (plan.benchCheck ? ". Before you report, publish the PR's page.html to the scratch bench as your role says, so the tester can check it there." : ""), { label: "build", phase: "Build", model: "sonnet", effort: "high", schema: BUILT })
  if (!built) return { status: "failed", step: "build", plan, usage }
  step('build')
}

let verdict = null, tested = null
for (let round = 0; round <= 2; round++) {
  // Owner, Dec 3: Haiku runs npm test and reads CI; browser checks (the bench script) run on Sonnet
  tested = await agent(ROLE("mc-test") + ITEM + "Plan: " + plan.planPath + ". PR #" + built.pr + ", worktree " + built.worktree + ". Run npm test there. Then wait for CI to finish with `gh pr checks " + built.pr + " --watch` (it returns when every check is done; if the Bash call times out at its 10-minute limit, run it again until every check has finished) and report every CI check on the PR, including all runs on the branch. No browser checks (another agent does those); set bench to \"separate\".", { label: "test-" + round, phase: "Test", model: "haiku", effort: "medium", schema: TESTED })
  step("test" + round)
  if (tested && plan.benchCheck) {
    const BENCH = { type: "object", properties: { bench: { type: "string" }, screenshots: { type: "array", items: { type: "string" } } }, required: ["bench"] }
    const b = await agent(ROLE("mc-test") + ITEM + "Plan: " + plan.planPath + ". Browser check only: run the plan's claude.ai bench check script literally. Timing: only between minute :20 and :52 of the owner's local hour and when the owner's refresh/status isn't running; if outside that, wait with the Monitor tool (an until-loop on the minute and refresh/status; foreground sleep is blocked) for up to 45 minutes, and if Monitor isn't available or the wait runs out, return bench \"deferred: outside the window\". The builder has already published this PR's page.html to the scratch bench (`bench` in .claude/local.json); you don't publish anything. If the bench seems to show an older page, record the PAGE_VERSION you see and carry on.", { label: "bench-" + round, phase: "Test", model: "sonnet", effort: "high", schema: BENCH })
    if (b) { tested.bench = b.bench; tested.screenshots = b.screenshots || [] }
    step("bench" + round)
  }
  verdict = await agent(ROLE("mc-eval") + ITEM + "Build evaluation, round " + round + " of 2. " + PLANS + ". PR #" + built.pr + ". Builder's report: " + JSON.stringify(built) + ". Tester's raw report: " + JSON.stringify(tested) + (round === 2 ? " This is the last round: if it doesn't pass, answer RE-PLAN." : ""), { label: "eval-" + round, phase: "Evaluate", model: "opus", effort: "high", schema: VERDICT })
  step("eval" + round)
  if (!verdict || verdict.verdict !== "FIX" || round === 2) break
  const fixed = await agent(ROLE("mc-build") + ITEM + "Phase: FIX. " + PLANS + ". PR #" + built.pr + ", worktree " + built.worktree + ". Apply exactly these findings: " + JSON.stringify(verdict.findings), { label: "fix-" + (round + 1), phase: "Fix", model: "sonnet", effort: "high", schema: BUILT })
  if (fixed) built = fixed
  step("fix" + (round + 1))
}
if (!verdict || verdict.verdict !== "PASS") {
  log("not passed: " + (verdict ? verdict.verdict : "no verdict"))
  return { status: verdict && verdict.verdict === "RE-PLAN" ? "re-plan" : "not-passed", plan, built, tested, verdict, usage }
}

const rel = await agent(ROLE("mc-build") + ITEM + "Phase: RELEASE. The evaluator returned PASS. PR #" + built.pr + ", worktree " + built.worktree + ".", { label: "release", phase: "Release", model: "sonnet", effort: "high", schema: RELEASED })
step('release')
if (!rel || !rel.ok) {
  const why = rel ? rel.red : "release agent returned nothing"
  const v2 = await agent(ROLE("mc-eval") + ITEM + "A red check or failure during release. Diagnose from the logs (gh run view --log-failed) and give the fix; never advise a re-run. Release report: " + JSON.stringify(rel), { label: "eval-release", phase: "Evaluate", model: "opus", effort: "high", schema: VERDICT })
  step('evalRelease')
  return { status: "release-blocked", why, verdict: v2, plan, built, usage }
}
return { status: "released", tag: rel.tag, pr: built.pr, plan, release: rel, usage }
