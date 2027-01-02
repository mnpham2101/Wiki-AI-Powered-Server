---
name: implement
description: Sync main, branch, check the plan against the code and deliver its tasks with dev-agents.
argument-hint: "<phase or task range>"
disable-model-invocation: true
---

# /implement

What to implement: $ARGUMENTS

Run the scripts with the **Bash tool**, never PowerShell: `"${CLAUDE_PLUGIN_ROOT}/scripts/py.sh" <script> …`

## Steps

1. Find the plan and the tasks. With no argument, ask. Refuse if `req_status.py plans` shows the plan as completed, if it traces a `[draft]` requirement, or if `req_status.py stale` lists it: say that `/make-plan` must run first.
2. `sync_main.py --branch feat/m<m>-p<p>-<slug>`. Continue only on `"status": "ok"`. For `dirty`, `diverged`, `fetch-failed` or `failed`, show the message and stop; never stash, reset or force. For `conflict`, pass the files to the architecture agent in check mode and stop for the user.
3. `commit_gate.py --run`. A failure here means the problem is already on `main`: report it and stop.
4. `plan_drift.py <plan file>`.
5. Start `wiki-harness:architecture-agent` in **check** mode with the plan file and the drift output. If the plan must change, show the change, wait for approval, then update and commit the plan.
6. Start `wiki-harness:architecture-agent` in **deliver** mode with the tasks. Skip done tasks (`req_status.py plans` and the overall report show which).
7. Run `sync_main.py` again, then `commit_gate.py --run`.
8. Summarise: tasks, commits, test counts, anything left open. **Ask before pushing.** If `sync_main.py` reported `"pushed": true`, a push after a rebase needs `--force-with-lease`: say so in the question. Never force-push without approval.
