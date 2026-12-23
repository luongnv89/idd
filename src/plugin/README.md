# IDD Stack — Issue-Driven Development

IDD Stack makes GitHub issues the single source of truth for development work. This plugin bundles eight skills for Codex and Claude Code that turn rough notes or a whole plan into structured issues, prioritize the backlog, investigate one issue, open a pull request that resolves it, review and merge that pull request, and run the whole loop unattended.

## Skills

| Command | What it does |
|---|---|
| `/idd:issue-creator` | Creates structured issues from text, screenshots, or lists, with acceptance criteria and a duplicate check; normalizes existing issues to the IDD template |
| `/idd:plan-to-issues` | Turns a phased plan file, or a conversation about what to build, into labelled issues under one tracking epic that maps each issue to its source task |
| `/idd:issue-triage` | Scans open issues for dependencies, priority, parallel work, and staleness, and proposes an order |
| `/idd:issue-analysis N` | Investigates issue N for root cause, complexity, and risk |
| `/idd:issue-resolver N` | Branches, implements, tests, commits, and opens one pull request that closes issue N |
| `/idd:issue-pr-review` | Reviews a pull request, checks CI and acceptance criteria, applies fixes, and optionally merges |
| `/idd:auto-pilot` | Repeats triage, resolve, review, and merge across the backlog without prompts |
| `/idd:init-idd` | Writes a `.idd.yml` tuned to the repository's stack |

In Codex, invoke the same skills as `$idd:issue-creator`, `$idd:issue-resolver N`,
and `$idd:auto-pilot` (or select them in the skill picker). The table above uses
Claude Code’s `/idd:<skill>` command syntax.

## Requirements

- The GitHub CLI (`gh`), authenticated with `gh auth login`, for the repository you work in
- `git`
- `python3` is optional: the skills run small standard-library helper scripts when it is available and follow an equivalent written procedure when it is not

## What the plugin runs, sends, and stores

The plugin has no hooks, MCP servers, or background processes. Everything happens when you invoke a skill, through the agent host’s tools in your session:

- **GitHub, through your own `gh` login.** The skills read and write issues, labels, comments, pull requests, and CI status in the repository you point them at. `/idd:issue-resolver` and `/idd:auto-pilot` create branches, commit, and push with `git`, and `/idd:issue-pr-review` pushes its fix commits to the pull request's branch. `/idd:issue-pr-review` and `/idd:auto-pilot` can merge pull requests: both respect the repository's branch rules. If the default branch's `.idd.yml` names a break-glass label (off by default), a pull request that touches a sensitive area can merge once a person adds that label, unless it changes CI, secrets, policy, security or verification configuration or carries a security label; the skills never add it, and every other check still runs. Auto-Pilot can merge clean PRs automatically. When it asks for a decision, it posts a question on the issue and checks the answerer's repository permissions through GitHub. A verified merge answer can trigger a GitHub update of the approved PR branch from its base. The update can remain even if the merge is refused; the PR must still have the same patch and pass fresh checks before it can merge. `/idd:issue-pr-review --revert` undoes a merged pull request: it pushes a revert branch, opens a revert pull request that it never merges, and reopens the issue the merged pull request closed. The plugin never reads or forwards your token itself.
- **One optional public page.** `/idd:issue-creator` can refresh its model-suggestion table by fetching the public page `https://cursor.com/cursorbench`, only after you accept a refresh prompt or pass `--refresh-model-data`. Nothing about your repository is sent, and the bundled data works offline.
- **Marks left on issues and branches.** While `/idd:issue-resolver` works on an issue it adds an `agent:working` label and a claim comment, and removes the label with a release comment when it finishes; a label left by a run that died stays until you remove it. `/idd:issue-analysis N --plan`, and `/idd:issue-resolver` when `.idd.yml` requires a plan, post a plan comment and a `planned` label. `/idd:issue-triage --route` adds route labels or comments only when `.idd.yml` turns them on. `/idd:issue-creator` stores screenshots you attach under `.github/issue-assets/` on an `issue-assets` branch it creates in your repository, so anyone who can read the repository can open them. The resolver can split oversized issues into linked sub-issues. The resolver and reviewer fix small findings in files the change already touches and list other findings with a reason; they file one as a linked issue only for a serious impact they reproduced or a flaky test, at most three for an issue and its pull request (flaky tests aside), and none but flaky tests from a run on an issue that was itself filed this way; review-only files none.
- **Local state.** Run logs, triage and analysis results, and caches go to `.idd/` in your repository. The model-suggestion cache goes to `${XDG_CACHE_HOME:-~/.cache}/idd`. `/idd:issue-resolver` and `/idd:issue-pr-review` keep a small progress record per in-flight run under `idd/progress/` inside your repository's `.git` directory, so a killed session can resume; it is never sent anywhere and is removed when the run finishes. Before any commit, a scan checks staged changes for secrets and build artifacts. Auto-Pilot stores pending merge locators under `idd/merge-asks/<issue>/<reason>/` in Git's common directory so it can reconcile an interrupted merge. It removes the locator after confirming the record and label cleanup.

IDD adds no telemetry service. Your agent host processes repository content and
prompts under its own data settings. Skills can also use the host’s search or
browser tools for solution research, invoke project tests and CI workflows, and
install explicitly selected optional skills; those actions can contact their
respective services. Git and GitHub operations use your existing authentication.
Do not include secrets in prompts or issue content. The repository’s configuration
and the selected workflow determine which actions require confirmation.

## Configuration

IDD Stack works with no configuration. To change labels, branch naming, test commands, review gates, risk rules, or per-role agent models, run `/idd:init-idd` or edit `.idd.yml`. Full documentation, the methodology, and the configuration schema are at https://github.com/luongnv89/idd

## License

MIT
