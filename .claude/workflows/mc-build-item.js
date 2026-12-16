export const meta = {
  name: "mc-build-item",
  description: "messenger-catchup big path (page or helper release, a database-layout change or a change to what runs write to the owner's page, or a one-time write to it): Opus plan, Sonnet build, Haiku npm/CI test + Sonnet browser checks, Opus evaluate (2 fix rounds; a fix re-runs only what it touched), Sonnet release",
  phases: [
    { title: "Plan", detail: "Opus high writes the build plan (skipped when args.skipPlan and the plan exists)" },
    { title: "Build", detail: "Sonnet high builds to an open PR" },
    { title: "Test", detail: "Haiku medium runs npm test and reads CI; Sonnet high runs the bench script (after a fix: CI from the builder, the bench only if the page or helper changed)" },
    { title: "Evaluate", detail: "Opus high judges against the plan (skipped after a paperwork-only fix: the main session checks it)" },
    { title: "Fix", detail: "Sonnet high applies findings and watches CI" },
    { title: "Release", detail: "Sonnet high merges and releases after PASS" },
  ],
}

// args: { id, issue, decision, goRef, planPath?, skipPlan?, session, date }; resume mode adds { pr, worktree, benchCheck?, benchDone?, resumeNote? } and skips plan and build
//   goRef (required, non-empty string, resume runs too): the owner's go for this build, a board item marked Decided or the owner's go quoted from chat (F55, #238).
//   Without it the script returns { status: "refused", why } before any agent starts. Pass an object as args, never a string.
//   A resume run (args.pr) is the builder's call: if it chose a different course than the goRef covers, it says in the PR which way it went.
//   decision: the owner's pick, quoted from the board.
//   planPath: defaults to .claude/plans/<slug>.md in the main checkout (public); the private plan sits beside it as -private.md.
//   skipPlan: true when the plan is already written. If the plan file exists, no planning agent runs: a small reader confirms the file and takes benchCheck from its section 5 (false only when it says "page unchanged: no bench check"). If the file is missing, the planner runs as usual.
//   benchDone (resume only): true when a bench check already ran on this PR's page and reported its S1 to S9 outcomes; the bench then runs again only if the rebase changed the page or helper.
// A bench result counts only if it reports S1 to S9 style outcomes (B125, #249): a deferral, "bench not seeded" or a bare "not re-run" is no result, so the bench stays open
// and runs again the next round even when the push touched no page file. The workflow itself waits until the next scheduled run is far off (B131, #257) before it starts
// the bench agent: refresh/status.state isn't "running" and refresh/schedule.nextAt is at least 12 minutes away (a bench takes about 4 minutes; the runs are chained about 57 minutes apart, so no clock window keeps a bench clear of one). A loop of short wait agents each read both documents from the owner's page (read only) and, when they aren't clear, run one bounded `sleep 270`
// (macOS has no `timeout`); the script judges the readings itself and never starts the bench agent on a reading that is older than its sleep; if the bound (14 waits, about 63 minutes) isn't reached or the bench agent defers, it returns status "bench-deferred" for the main session to resume later (benchDone left false).
// After a fix or a resume push, only what it touched runs again (B117): the builder runs npm test and watches CI itself (no second test agent);
// the bench check runs again only if the push changed page.html or the helper (`git diff <pre-push head>..<new head> --name-only`, which the builder reports);
// when the evaluator marked its findings paperwork only (paperworkOnly: docs, the PR body, comments, the plan file), npm test and CI are green, the diff touches no
// skill step, reference, version, CI or test file, and the bench didn't re-run,
// the next round skips the evaluator and the workflow returns status "check-paperwork": the main session checks those findings itself, then starts the release.
// Two fix rounds, then a re-plan, as before.
// The owner's links and ids (owner's page, board, scratch bench, Chromes) are in the main checkout's uncommitted .claude/local.json; the agents read them there.
const A = args && typeof args === "object" ? args : {}
if (typeof A.goRef !== "string" || !A.goRef.trim()) return { status: "refused", why: "goRef is required: the board item marked Decided, or the owner's go quoted from chat. Pass args as an object, e.g. { id, issue, decision, goRef, session, date }. Nothing was started." }
const ROLE = r => "Your role and rules are in .claude/agents/" + r + ".md in the main checkout (your starting directory): read it first and follow it. "
const ITEM = "Item " + A.id + " (GitHub #" + A.issue + "). Owner's decision: " + A.decision + ". Owner's go: " + A.goRef + ". Today: " + A.date + ". Session link for commit trailers and PR bodies: " + A.session + ". "
// usage: cumulative tokens spent after each step (measured, not capped)
const SLUG = String(A.id || "item").split(/[ (]/)[0]
const PUB = A.planPath || ".claude/plans/" + SLUG + ".md"
const PRIV = PUB.replace(/\.md$/, "-private.md")
const PLANS = "Public plan: " + PUB + " (committed to the branch as docs/plans/" + SLUG + ".md); private plan: " + PRIV + ". "
const usage = {}
let last = budget.spent()
const step = k => { const n = budget.spent(); usage[k] = n - last; last = n }

// A push touches the page when its diff names page.html or the helper (or their synced copies); an unknown diff counts as touching it.
const PAGE_OR_HELPER = /(^|\/)(page\.html|helper\.user\.js)$/
const touchesPage = files => !Array.isArray(files) || files.some(f => PAGE_OR_HELPER.test(f))
// Never paperwork, whatever the evaluator said (mc-eval.md): skill steps and references, versions, CI and tests. An unknown diff isn't paperwork either.
const NEVER_PAPERWORK = /^(plugin\/skills\/.+\/SKILL\.md|plugin\/skills\/.+\/references\/.+|VERSION|package\.json|package-lock\.json|plugin\/\.claude-plugin\/plugin\.json|\.github\/.+|tests\/.+)$/
const paperworkDiff = files => Array.isArray(files) && !files.some(f => NEVER_PAPERWORK.test(f))
const CI = pr => "After the push, watch CI yourself: `gh pr checks " + pr + " --watch` (if the Bash call times out at its 10-minute limit, run the watch again, never the checks) and report every check and every run on the branch (`gh run list --branch <branch>`) in ci, with ciAllGreen; report npm test's exit code in npmExit and its counts in tests. "
const DIFF = pre => "Report head (`git rev-parse HEAD` after your push) and changed: the file list of `git diff " + pre + "..<head> --name-only`. "
const REPUBLISH = "If changed lists page.html or the helper and the plan has a bench check, publish the PR's page.html to the scratch bench again as your role says. "

const PLAN = { type: "object", properties: { planPath: { type: "string" }, summary: { type: "string" }, benchCheck: { type: "boolean" } }, required: ["planPath", "summary", "benchCheck"] }
const PLAN_READ = { type: "object", properties: { exists: { type: "boolean" }, summary: { type: "string" }, benchCheck: { type: "boolean" } }, required: ["exists", "summary", "benchCheck"] }
const BUILT = { type: "object", properties: { pr: { type: "number" }, branch: { type: "string" }, worktree: { type: "string" }, head: { type: "string" }, changed: { type: "array", items: { type: "string" } }, npmExit: { type: "number" }, tests: { type: "string" }, ciAllGreen: { type: "boolean" }, ci: { type: "string" }, deviations: { type: "string" } }, required: ["pr", "branch", "worktree", "head", "tests", "deviations"] }
const TESTED = { type: "object", properties: { npmExit: { type: "number" }, counts: { type: "string" }, fails: { type: "array", items: { type: "string" } }, ciAllGreen: { type: "boolean" }, ciRed: { type: "array", items: { type: "string" } }, bench: { type: "string" }, screenshots: { type: "array", items: { type: "string" } } }, required: ["npmExit", "counts", "fails", "ciAllGreen", "ciRed", "bench"] }
const VERDICT = { type: "object", properties: { verdict: { type: "string", enum: ["PASS", "FIX", "RE-PLAN"] }, findings: { type: "array", items: { type: "string" } }, paperworkOnly: { type: "boolean" }, why: { type: "string" } }, required: ["verdict", "findings", "paperworkOnly", "why"] }
const RELEASED = { type: "object", properties: { ok: { type: "boolean" }, tag: { type: "string" }, prRuns: { type: "string" }, mainRun: { type: "string" }, red: { type: "string" } }, required: ["ok", "tag", "red"] }
// B125 (#249): a bench result counts only if it reports S1 to S9 style outcomes. A deferral, "bench not seeded" or "not re-run" never counts.
const benchCounts = b => typeof b === "string" && /\bS[1-9]\b/.test(b) && !/^\s*(deferred|bench not seeded|not re-run)/i.test(b)
const READING = { type: "object", properties: { now: { type: "string" }, state: { type: "string" }, nextAt: { type: "string" }, slept: { type: "boolean" } }, required: ["now", "state", "nextAt", "slept"] }
// B131 (#257): a bench may start only when no run is going and the next scheduled run is at least 12 minutes away (nextAt missing or past never counts).
const benchClear = (state, nextAt, now) => state !== "running" && Date.parse(nextAt) - Date.parse(now) >= 12 * 60000
// The wait is the workflow's loop (agents are only the clock, the reader and the shell): each agent reads the two documents, and when they aren't clear runs one bounded Bash sleep (under the 10-minute limit); 14 of them wait about 63 minutes at most.
const waitForWindow = async round => {
  for (let k = 0; k < 14; k++) {
    const w = await agent("Read-only. Do these in order and nothing else. (1) Run `date -u +%Y-%m-%dT%H:%M:%SZ` in Bash and keep it as now. (2) Read ownerPage from .claude/local.json in the main checkout (your starting directory); if the file or key is missing, stop and report state \"NOT CHECKED\". (3) Load the ArtifactData tool with ToolSearch (select:ArtifactData), then run ArtifactData action get on that url, collection refresh, doc_id status, and again with doc_id schedule: no out_dir, never any write, never any other action. State is refresh/status.state (\"\" if the document or field is missing); nextAt is refresh/schedule.nextAt exactly as stored (\"\" if the document or field is missing or null). (4) If state is \"running\", or nextAt is empty, or nextAt is not at least 12 minutes after now, run exactly one more Bash command with timeout 600000: sleep 270 , and report slept true; otherwise do not sleep and report slept false. Report now, state, nextAt and slept.", { label: "window-" + round + "-" + k, phase: "Test", model: "haiku", effort: "low", schema: READING })
    if (w && w.slept === false && benchClear(w.state, w.nextAt, w.now)) return true
  }
  return false
}
const BENCH = { type: "object", properties: { bench: { type: "string" }, screenshots: { type: "array", items: { type: "string" } } }, required: ["bench"] }

// Resume mode: args.pr (+ worktree, benchCheck, benchDone) skips plan and build and starts from a rebase of the open PR
let plan = null, built
if (A.pr) {
  plan = { planPath: PUB, summary: "resumed", benchCheck: A.benchCheck !== false }
  built = await agent(ROLE("mc-build") + ITEM + "Phase: FIX. Resume an existing PR: first run `git rev-parse HEAD` in the worktree and keep it as the pre-rebase head; then rebase PR #" + A.pr + " (worktree " + A.worktree + ") onto an up-to-date origin/main, resolve conflicts, take the next free versions if main moved, npm run fmt and npm test, push. If you chose a different course than the owner's go above covers, say in the PR which way you went. " + (A.resumeNote || "") + " " + PLANS + "Commit docs/plans/" + SLUG + ".md from the public plan if the branch doesn't have it yet. " + DIFF("<pre-rebase head>") + (plan.benchCheck ? "Then publish the PR's page.html to the scratch bench as your role says. " : "") + CI(A.pr), { label: "resume", phase: "Fix", model: "sonnet", effort: "high", schema: BUILT })
  if (!built) return { status: "failed", step: "resume", usage }
  step('resume')
} else {
  if (A.skipPlan) {
    const r = await agent("Read-only check; change nothing. In the main checkout (your starting directory), does " + PUB + " exist? If it does: summary is its goal (section 1) in one sentence, and benchCheck is false only when its section 5 says the page is unchanged and there is no bench check, true otherwise. If it doesn't exist: exists false, summary \"\", benchCheck false.", { label: "plan-read", phase: "Plan", model: "haiku", effort: "low", schema: PLAN_READ })
    step('planRead')
    if (r && r.exists) plan = { planPath: PUB, summary: r.summary, benchCheck: r.benchCheck }
    else log("skipPlan: " + PUB + " not found; the planner writes it")
  }
  if (!plan) {
    plan = await agent(ROLE("mc-plan") + ITEM + "Write the public plan to " + PUB + " and the private plan to " + PRIV + ".", { label: "plan", phase: "Plan", model: "opus", effort: "high", schema: PLAN })
    if (!plan) return { status: "failed", step: "plan", usage }
    step('plan')
  }
  built = await agent(ROLE("mc-build") + ITEM + "Phase: BUILD (big path). " + PLANS + "Report head (`git rev-parse HEAD` after your push). " + (plan.benchCheck ? "Before you report, publish the PR's page.html to the scratch bench as your role says, so the tester can check it there." : ""), { label: "build", phase: "Build", model: "sonnet", effort: "high", schema: BUILT })
  if (!built) return { status: "failed", step: "build", plan, usage }
  step('build')
}

let verdict = null, tested = null, benchLast = A.benchDone ? "an earlier bench check, before this run" : "none yet"
let benchCounted = A.benchDone === true  // a bench result with S1 to S9 outcomes exists for this PR (B125)
for (let round = 0; round <= 2; round++) {
  // After a fix or a resume the builder has run npm test and watched CI; only a fresh build gets the separate test agent.
  const pushed = round > 0 || !!A.pr
  if (!pushed) {
    // Owner, Dec 3: Haiku runs npm test and reads CI; browser checks (the bench script) run on Sonnet
    tested = await agent(ROLE("mc-test") + ITEM + "Plan: " + plan.planPath + ". PR #" + built.pr + ", worktree " + built.worktree + ". Run npm test there. Then wait for CI to finish with `gh pr checks " + built.pr + " --watch` (it returns when every check is done; if the Bash call times out at its 10-minute limit, run it again until every check has finished) and report every CI check on the PR, including all runs on the branch. No browser checks (another agent does those); set bench to \"separate\".", { label: "test-" + round, phase: "Test", model: "haiku", effort: "medium", schema: TESTED })
    step("test" + round)
  } else {
    tested = { npmExit: typeof built.npmExit === "number" ? built.npmExit : -1, counts: built.tests, fails: [], ciAllGreen: built.ciAllGreen === true, ciRed: built.ciAllGreen === true ? [] : [built.ci || "the builder reported no CI result"], ci: built.ci || "", changed: built.changed || null, bench: "separate", from: "the builder's report (" + (A.pr && round === 0 ? "resume" : "fix " + round) + ")" }
  }
  const benchAgain = !!tested && plan.benchCheck && (!pushed || touchesPage(built.changed) || (round === 0 && !A.benchDone) || !benchCounted)
  if (benchAgain) {
    if (!(await waitForWindow(round))) return { status: "bench-deferred", why: "no bench slot was reached: a run was going, or the next scheduled run was under 12 minutes away (refresh/schedule.nextAt), for the whole wait", plan, built, tested, usage }
    const b = await agent(ROLE("mc-test") + ITEM + "Plan: " + plan.planPath + ". Browser check only: run the plan's claude.ai bench check script literally, by the method in your role's Bench check section: the plan's seed step first, verified by its read-back (meta/chat pageVersion, lastI and the plan's seed markers; if any differs, stop and return bench \"bench not seeded: <what differed>\" without checking anything else); each result read from the bench's data with ArtifactData before any look at the page; then one screenshot per check the plan reads from the page (the page sits in a cross-origin frame: no javascript_tool, no DOM reads), clicked by its coordinates; never a screenshot per step. Timing: the workflow has already waited until no run is going and the next scheduled run is at least 12 minutes away, and starts you right then; you never wait. As your first step read the owner's refresh/status and refresh/schedule once (ArtifactData get on ownerPage in .claude/local.json, read only): if state is \"running\", or nextAt is missing, past or under 12 minutes after now (`date -u`), return bench \"deferred: <why>\" without checking anything. Report the outcome of each plan step as S1, S2, ... (S1 to S9 as the plan numbers them) with yes / no / not found: a report without those outcomes counts as no result. The builder has already published this PR's page.html to the scratch bench (`bench` in .claude/local.json); you don't publish anything. If the page itself shows an older PAGE_VERSION than the plan's, record the one you see and carry on.", { label: "bench-" + round, phase: "Test", model: "sonnet", effort: "high", schema: BENCH })
    if (b) {
      tested.bench = b.bench
      tested.screenshots = b.screenshots || []
      if (benchCounts(b.bench)) {
        benchCounted = true
        benchLast = "round " + round + ": " + b.bench
      }
    }
    step("bench" + round)
    if (b && /^\s*deferred/i.test(b.bench)) return { status: "bench-deferred", why: b.bench, plan, built, tested, usage }
  } else if (tested && plan.benchCheck) {
    tested.bench = "not re-run: the push changed no page or helper file (" + (built.changed || []).join(", ") + "). Last counted bench result (S1 to S9 outcomes): " + benchLast
  }
  // A paperwork-only fix with npm test and CI green, a diff of paperwork files only and no new bench result: the main session checks it (anything else goes to the evaluator).
  if (round > 0 && verdict && verdict.paperworkOnly && tested && tested.npmExit === 0 && tested.ciAllGreen && paperworkDiff(built.changed) && !benchAgain) {
    log("paperwork-only findings applied, npm test and CI green: the main session checks them, then starts the release")
    return { status: "check-paperwork", findings: verdict.findings, plan, built, tested, usage }
  }
  verdict = await agent(ROLE("mc-eval") + ITEM + "Build evaluation, round " + round + " of 2. " + PLANS + "PR #" + built.pr + ". Builder's report: " + JSON.stringify(built) + ". Tester's raw report: " + JSON.stringify(tested) + (round === 2 ? " This is the last round: if it doesn't pass, answer RE-PLAN." : ""), { label: "eval-" + round, phase: "Evaluate", model: "opus", effort: "high", schema: VERDICT })
  step("eval" + round)
  if (!verdict || verdict.verdict !== "FIX" || round === 2) break
  const fixed = await agent(ROLE("mc-build") + ITEM + "Phase: FIX. " + PLANS + "PR #" + built.pr + ", worktree " + built.worktree + ". Apply exactly these findings: " + JSON.stringify(verdict.findings) + ". " + DIFF(built.head) + REPUBLISH + CI(built.pr), { label: "fix-" + (round + 1), phase: "Fix", model: "sonnet", effort: "high", schema: BUILT })
  if (!fixed) return { status: "failed", step: "fix" + (round + 1), plan, built, tested, verdict, usage }
  built = fixed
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
