# Odysseus external-agent capability pipeline

Status: design draft, 2026-12-02. No code changed yet.
Owner: zachkyle. Host: Oracle `prototype-instance` (1 vCPU, 30 GB RAM, no GPU, 12 GB free on `/`).

## 0. Decision record

Approved by the owner on 2026-12-02:

| Topic | Decision |
|---|---|
| Delegation scope | Read-only first. No write mode until a confirmation flow exists. |
| Auto-deploy | Yes, with rollback, as a systemd timer on Oracle. |
| Training | Later, and only after the eval proves it is needed. |
| Runtime order | OpenCode only for now. Claude Code comes later. |
| Hardware | Use only this host. No cloud spend now. A GPU is rented later, only for work this host cannot do. |

Consequence of the hardware rule: this host does no training. The heavy model
work happens inside OpenCode, which is a local client that calls a hosted
model. The weak local models stay out of the heavy path.

### Built so far (read-only delegation)

| File | Purpose |
|---|---|
| `src/external_agents/types.py` | Request and result shapes, error codes. |
| `src/external_agents/policy.py` | Workdir allowlist, secret masking, env scrub, argument gate. |
| `src/external_agents/opencode_runtime.py` | Runs `opencode run --standalone`, parses NDJSON events. |
| `src/external_agents/__init__.py` | `run_delegation()` entry point. |
| `src/agent_tools/delegation_tools.py` | `DelegateTaskTool`, registered in `TOOL_HANDLERS`. |
| `src/tool_schemas.py` | `delegate_task` schema. |
| `src/tool_types.py`, `src/tool_security.py`, `src/tool_parsing.py` | Tag, plan-mode allowlist, name aliases. |
| `tests/test_delegation_policy.py` | Policy gate tests. |
| `tests/test_delegation_tool.py` | Argument, envelope, event-parser tests. |
| `tests/test_delegation_contract.py` | Schema and registry contract. |
| `scripts/restart_app.sh` | Stop the listener on 7011, start it, wait for HTTP 200. |
| `scripts/deploy_local.sh` | Green-SHA check, fast-forward, compile, restart, rollback. |
| `deploy/odysseus-deploy.service`, `.timer` | 10-minute deploy check. Installed as a systemd **user** unit and enabled on 2026-12-02. |

Live proof on 2026-12-02: a read-only delegation against `/home/opc/odysseus`
answered correctly, changed no file, and could not read `.env`. A write
attempt failed in the kernel with `Read-only file system`. Wall time: 73 s on
1 vCPU.

No new CI job is needed. `python-tests` in `.github/workflows/ci.yml` runs
`pytest --shard N/4`, which partitions collected tests by file. Checked with
`--collect-only` per shard: shard 1 has 7 delegation tests, shard 2 has 8,
shard 3 has 18, shard 4 has 0. Total 33, the same as the local run.


## 1. Problem

Odysseus fails at multi-step tasks and at changes to the host and to other systems.
The local models (qwen3.5, gemma4) cannot plan a tool sequence reliably.
The tool catalog is large, so the model picks the wrong tool or wrong arguments.

The goal has two different halves. Do not mix them.

| Half | Question | Best fix |
|---|---|---|
| Capability | Can Odysseus change outside systems? | Delegate to an external agent runtime. |
| Model quality | Can the local model choose and fill tools? | Route to a stronger model, then SFT only if needed. |

Training alone does not fix capability. A better model with no delegate tool still has no way to run OpenCode, Claude Code, or OpenClaw. Delegation alone does not fix chat quality. Build delegation first. Train second, and only with evidence.

## 2. What already exists (do not rebuild)

| Piece | Where | State |
|---|---|---|
| OpenCode MCP bridge | `/home/opc/mcp-opencode-bridge/mcp_opencode_bridge.py` | Exists. Tools: `opencode_query`, `opencode_shell`, `opencode_ssh`, file tools, change log. |
| Bridge registered in Odysseus | `data/app.db` table `mcp_servers`, name `opencode`, transport `stdio` | Enabled. |
| OpenCode CLI | `/home/opc/.opencode/bin/opencode` | Supports `run --format json`, `--session`, `--model`, `--agent`, `--auto`, `--archived`. |
| Claude Code CLI | `/usr/local/bin/claude` 2.1.321 | Supports `-p`, `--allowedTools`, `--add-dir`, `--agents`. |
| OpenCode Zen endpoint | `data/app.db` `model_endpoints` name `opencode.ai`, `https://opencode.ai/zen/v1` | Configured and enabled. |
| Agent runtime | `src/agent_loop.py` (38k lines), `src/agent_runtime/` | Mature. Has effects, authority, journal, confinement. |
| Tool registry | `src/agent_tools/__init__.py`, `TOOL_HANDLERS` | Mature. Add one entry point, not a new framework. |
| SFT builders and evals | `scripts/build_odysseus_*`, `scripts/eval_odysseus_*` | Exist. Already used. |
| CI | `.github/workflows/ci.yml` | python-syntax, node-syntax, python-tests. No deploy, no eval. |
| Deploy | manual `setsid nohup uvicorn` | No unit, no rollback, no health gate. |
| Eval baseline | `plans/ODYSSEUS_TOOL_HARDENING_PLAN.md` | 10-family floor 90%, blind 92.56% scorable. |

Conclusion: the missing part is a **single controlled entry point** that turns "do this task on that system" into a bounded external run with a verifiable result. The tools are all present. They are exposed as many low-level MCP calls, and the local model cannot chain them.

## 3. Target architecture

Three layers, each useful alone.

```
Layer 2  Model parity       Odysseus agent turns use a strong model (OpenCode Zen / Claude / OpenRouter fallback)
             |
Layer 1  Delegation         delegate_task(runtime, task, workdir, mode) -> structured result
             |               runtimes: opencode | claude | codex | openclaw
             |
Layer 3  Learning           traces from real delegations -> SFT data -> LoRA on Runpod -> eval -> promote
```

Layer order for build: 2, then 1, then 3. Layer 2 is config only and improves everything at once.

## 4. Layer 1: `delegate_task`

### 4.1 Tool contract

Add one tool family. Do not add one tool per runtime.

```json
{
  "name": "delegate_task",
  "description": "Run a bounded task on an external agent runtime that can edit files and run commands. Use for multi-step system or code changes that need more than one command.",
  "parameters": {
    "runtime": {"type": "string", "enum": ["opencode", "claude", "codex", "openclaw"]},
    "task": {"type": "string", "minLength": 1, "maxLength": 8000},
    "workdir": {"type": "string", "description": "Absolute path under the allowlist."},
    "mode": {"type": "string", "enum": ["read_only", "write"], "default": "read_only"},
    "session": {"type": "string", "description": "Optional session id to continue."},
    "model": {"type": "string", "description": "Optional runtime model override."},
    "timeout_s": {"type": "integer", "minimum": 30, "maximum": 1800, "default": 600}
  },
  "required": ["runtime", "task", "workdir", "mode"]
}
```

### 4.2 Result envelope

Return one JSON object. The model must never parse raw CLI text.

```json
{
  "ok": true,
  "runtime": "opencode",
  "session_id": "ses_...",
  "summary": "Added retry to the search provider and ran tests.",
  "files_changed": [{"path": "services/search/core.py", "additions": 12, "deletions": 3}],
  "commands": [{"cmd": "pytest tests/test_search.py -q", "exit_code": 0}],
  "diff_stat": "1 file changed, 12 insertions(+), 3 deletions(-)",
  "duration_ms": 48210,
  "log_path": "data/delegations/2026-12-02T04-51-00-opencode.json"
}
```

On failure: `ok: false`, `error_code` in `{timeout, denied, runtime_missing, non_zero_exit, invalid_workdir, no_result}`, `stderr_tail` capped at 4 KB.

### 4.3 Policy (enforced in code, not in the prompt)

1. Run as user `opc`. Never as root.
2. `workdir` must resolve inside an allowlist: `/home/opc/odysseus-workspace`, `/home/opc/odysseus`, `/home/opc/phone-harness`, `/home/opc/tools`. Reject symlink escapes with `Path.resolve()`.
3. `read_only` maps to a read-only agent profile. Edits and writes are denied by the runtime profile, not by politeness.
4. `write` requires an explicit user confirmation, reusing the existing confirm pattern (`ask_user` / `agent_email_confirm` style). The confirmation text names the workdir and the expected change.
5. `write` requires a rollback point: `git -C <workdir> stash create` or a clean worktree. Refuse if the tree is dirty and no override is set.
6. Environment is scrubbed. Pass only `PATH`, `HOME`, `LANG`, `TERM`, and a per-runtime allowlist. No `*_KEY`, `*_TOKEN`, `*_SECRET`, no `.env` content.
7. Hard timeout. Kill the process group on expiry.
8. Cap captured output at 100 KB per stream. Write the full log to `data/delegations/`.
9. One delegation per turn, unless the operator enables parallel mode.
10. Log every call to the existing effect journal (`src/agent_runtime/effect_log.py`) with runtime, workdir, mode, task hash, result, and duration.

### 4.4 Runtime adapters

One module per runtime, one shared interface.

| Runtime | Command shape | Notes |
|---|---|---|
| opencode | `opencode run --format json --session <id> --agent <profile> -m <model> "<task>"` | Primary. Already proven here. |
| claude | `claude -p "<task>" --output-format json --permission-mode <plan\|acceptEdits> --add-dir <workdir> --allowedTools ...` | Verify flags on 2.1.321 before wiring. |
| codex | `codex exec --json ...` | Check installed version and flags first. |
| openclaw | none yet | Not installed. Ship a stub that returns `runtime_missing`. |

Interface:

```python
class ExternalRuntime(Protocol):
    name: str
    def available(self) -> tuple[bool, str]: ...
    def run(self, req: DelegationRequest) -> DelegationResult: ...
```

Files:

- `src/external_agents/base.py` — dataclasses, protocol, error codes.
- `src/external_agents/policy.py` — allowlist, env scrub, confirmation, rollback point.
- `src/external_agents/opencode_runtime.py`
- `src/external_agents/claude_runtime.py`
- `src/external_agents/openclaw_runtime.py` (stub)
- `src/agent_tools/delegation_tools.py` — `DelegateTaskTool`, registered in `TOOL_HANDLERS`.
- `src/tool_schemas.py` — add the schema to `FUNCTION_TOOL_SCHEMAS`.
- `routes/delegation_routes.py` — list recent delegations, approve a pending write, fetch a log.
- `tests/test_delegation_policy.py`, `tests/test_delegation_result.py`, `tests/test_delegation_contract.py`.

### 4.5 Offering rule

Do not offer `delegate_task` on every turn. It is expensive and slow. Offer it when:

- Agent mode is on, and
- the request is a system or code change, or the model already failed one native attempt, and
- the operator setting `external_agents_enabled` is true.

Add the same contract rule the repo already uses: `required ⊆ offered ⊆ executable`. A regression test must prove `delegate_task` is absent in ordinary chat turns.

## 5. Layer 2: model parity with OpenCode

Odysseus already stores the OpenCode Zen endpoint. The gap is per-model capability flags.

1. Refresh the `opencode.ai` endpoint model list.
2. For each Zen model to use, set `supports_tools = true` and a valid `model_tool_modes` entry. Without this, Odysseus does not offer tools to that model.
3. Run the existing 10-family read-only eval against each candidate model. Keep only models at or above 90%.
4. Set the best Zen model as the Agent-mode foreground model.
5. Set the foreground fallback order: Zen model → OpenRouter model → local model. The existing `foreground_model_routing.py` already supports this.
6. Keep a local model for offline use. Mark it Chat-only if it fails the tool eval.

Acceptance: the same prompt that fails today ("add a retry to the search provider and run the tests") completes through `delegate_task` with a verified diff.

## 6. Layer 3: training loop (gated)

Enable only if the eval shows failures are model-side after Layer 1 and 2.

Data sources, in order of value:

1. Real delegation traces: task, chosen runtime, arguments, result, user correction.
2. Existing builders (`scripts/build_odysseus_*`, `scripts/assemble_sft_clean_corpus.py`).
3. Synthetic coverage for the new delegate family and the failure codes.

Rules:

- Scrub secrets, paths with user names, and email bodies before writing a row.
- One row per real turn. No prompt patches.
- Train LoRA on a rented GPU. This host cannot train: 1 vCPU, no GPU, 12 GB free disk.
- The existing pattern is Runpod with an SSH tunnel (`scripts/rerun_qwen35_v31_odysseus_surface.sh`). Reuse it. Ask before spending.
- Eval on a staging endpoint, never on production 7011 while users are active.
- Promote by publishing a new Ollama tag and pinning the endpoint. Keep the old tag for rollback.

## 7. CI/CD

Four pipelines. Each has one job and one rollback.

### P1 — PR gate (GitHub Actions, existing `ci.yml`)

Keep the current jobs. Add:

- `delegation-contract`: `pytest tests/test_delegation_*.py -q`
- `tool-contract`: the existing `required ⊆ offered ⊆ executable` test set
- `frontend-parity`: `python scripts/check_frontend.mjs` or the existing checker, if not already run

No secrets. No production data. Report-only jobs must not block.

### P2 — deploy gate (Oracle systemd timer)

This host runs the app. GitHub-hosted runners cannot reach `127.0.0.1:7011`. Use a local timer.

`scripts/restart_app.sh`:

1. If `/etc/systemd/system/odysseus-app.service` exists, run
   `sudo -n systemctl restart odysseus-app.service`. systemd owns the process,
   so this is the only correct way to restart it. A manual kill-and-start
   leaves an orphan outside the unit cgroup, and `Restart=on-failure` can then
   start a second process that fights for port 7011.
2. If the unit does not exist, fall back to the manual path: find the uvicorn
   PID on `127.0.0.1:7011`, send `TERM`, wait 20 s, then `KILL`, and start
   `setsid nohup ./venv/bin/python -m uvicorn app:app --host 127.0.0.1 --port 7011`.
3. Poll `GET /api/health` for 60 s. Exit non-zero on failure.

Live check on 2026-12-02: restart through systemd reached HTTP 200 in 14 s.

Current app supervision on this host:

| Item | Value |
|---|---|
| Unit | `odysseus-app.service`, system unit, `enabled` |
| Restart policy | `Restart=on-failure`, `RestartSec=10` |
| Process domain | `initrc_t`, which includes `unconfined_domain_type` |
| Port | `127.0.0.1:7011` |

`initrc_t` matters. The app must execute `~/.opencode/bin/opencode` for
`delegate_task`, and that file is labelled `user_home_t`. A domain without
`unconfined_domain_type` would be refused here.

Do not probe `GET /`. It returns `302` to `/login` when no session cookie is
present, so a healthy app looks unhealthy. `GET /api/health` returns `200`
without a cookie. The script accepts any `2xx` or `3xx` as healthy.

`scripts/deploy_local.sh`:

1. Refuse if `git status --porcelain --untracked-files=no` is non-empty. Only tracked changes can block a fast-forward. Untracked files are reported, not fatal.
2. `git fetch origin main`.
3. If `origin/main` equals `HEAD`, exit 0.
4. If local `HEAD` is ahead of `origin/main`, exit 0. Local commits are a normal state, not a failure.
5. If local `HEAD` and `origin/main` have diverged, exit 3.
6. `gh run list --branch main --limit 40 --json headSha,conclusion,status` must contain `conclusion: success` for that SHA. Exit 4 if no green run exists yet.
7. `git merge --ff-only origin/main`.
8. `./venv/bin/python -m compileall -q app.py routes src core services`.
9. `./scripts/restart_app.sh`.
10. On any failure: `git reset --hard <previous SHA>`, restart, notify ntfy, exit 2.

Exit code 4 means "wait for CI". The service lists it in `SuccessExitStatus`,
so a normal wait does not show as a failed unit.

Known blocker on 2026-12-02: CI on `main` is red at `6aa06596` for every
workflow. The gate therefore exits 4 and deploys nothing until a green run
exists. This is a CI problem, not a deploy problem.

### P2a — unit scope: user, not system

`deploy/odysseus-deploy.service` and `.timer` are **systemd user units**,
installed in `~/.config/systemd/user/`. Do not install them in
`/etc/systemd/system/`.

Reason: SELinux is enforcing. A system unit runs as
`unconfined_service_t`. That domain cannot execute files labelled
`user_home_t`. A first attempt failed with `status=203/EXEC`,
`Permission denied`, before the script ran a single line.

The Odysseus app must execute files under `/home/opc`:
`~/.opencode/bin/opencode` (label `user_home_t`) and `venv/bin/python`.
So the app must stay in `unconfined_t`. A user unit runs in
`unconfined_t` and keeps the app in that domain when it restarts it.

Install:

```
ln -sfn /home/opc/odysseus/deploy/odysseus-deploy.service ~/.config/systemd/user/
ln -sfn /home/opc/odysseus/deploy/odysseus-deploy.timer   ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now odysseus-deploy.timer
```

The symlinks keep the installed units equal to the repo copy. A commit that
changes a unit needs `systemctl --user daemon-reload`.

`loginctl show-user opc --property=Linger` returns `Linger=yes`, so the user
manager starts at boot with no login. The timer survives a reboot.

Timer uses the existing `gh` login at `/home/opc/.config/gh/hosts.yml`. If that is not acceptable for automation, create a fine-grained read-only token and store it in `/home/opc/.config/odysseus/deploy.env` with mode 0600. Do not put it in the vault.

### P3 — nightly capability eval (Oracle systemd timer)

`scripts/nightly_capability_eval.sh` runs three suites against 7011 with an isolated QA owner:

1. Read-only 10-family routing.
2. Delegation smoke: 10 read-only tasks. Write tasks are not included yet,
   because `delegate_task` refuses `write` mode until a confirmation flow
   exists.
3. External bridge smoke: OpenCode session create, one read-only query, resume.

Output: `data/evals/nightly/<date>.json` plus a Markdown summary. Compare to the last green run. Notify ntfy on regression.

Baseline file: `data/evals/nightly/baseline.json`. Commit the schema, not the data.

### P4 — model job (GitHub Actions, manual dispatch)

`.github/workflows/model-loop.yml`:

- `build`: CPU job. Builds the SFT slice, runs hygiene filters, uploads an artifact.
- `train`: only when `train=true` input. Calls the Runpod API with a secret. Costs money. Requires environment approval `model-gpu`.
- `eval`: runs the eval suite against a staging endpoint, uploads metrics.
- `promote`: manual environment approval `model-prod`.

No model job runs on push. Training is a decision, not a reaction.

### P5 — The Software Engineer (optional, after P1–P3)

A scheduled OpenCode run that works on one labeled issue at a time.

`scripts/software_engineer.sh`:

1. `gh issue list --label agent-ok --state open --limit 1`.
2. Create a worktree: `opencode run --worktree --format json --agent "The Software Engineer" -m opencode/big-pickle "<issue + repo rules>"`.
3. Run focused tests.
4. `gh pr create --base dev --draft`.
5. Stop. A human reviews.

Guardrails: one issue per run, max one PR per day, draft only, never push to `main`, no secrets in the worktree, and the `agent-ok` label is applied by the owner only.

Agent definition: `.opencode/agents/The Software Engineer.md`. The agent id is
`The Software Engineer`, taken from the file name. OpenCode v2.4.0 ignores a
`name` override in Markdown frontmatter, so the file name carries the name.
Use `--agent "The Software Engineer"`. `mode: all`, `steps: 40`. Its
permissions deny secret reads, push to `main` or `master`, force-push,
`gh pr merge`, `gh release`, `sudo`, and `git reset --hard`. It asks before
`git push`, `gh pr create`, and `gh workflow run`. It never merges and never
deploys.

## 8. Metrics and promotion gates

| Metric | Floor | Source |
|---|---|---|
| 10-family routing, read-only | 90% | `scripts/eval_odysseus_tool_use.py` |
| Delegation success, 30-case suite | 85% | new `tests/eval_delegation.py` |
| Write delegations with confirmation | 100% | policy test |
| Secret leakage in logs | 0 | log scan test |
| Turn p95, cloud model | 15 s | eval harness |
| Turn p95, local model | 60 s | eval harness |
| Rollback after failed deploy | 100% | deploy drill |

Promotion rule: a model or a code change ships only when every gate passes on the same commit SHA. Record the evidence next to the SHA.

## 9. Failure modes

| Failure | Symptom | Response |
|---|---|---|
| Runtime hangs | No output, tool timeout | Kill process group, return `timeout`, log tail. |
| Model picks `delegate_task` for chat | Slow chat | Contract test; tighten offering rule. |
| Delegation edits the wrong tree | Unexpected diff | Allowlist, rollback point, confirm text names workdir. |
| Deploy breaks 7011 | Health check fails | Auto-reset to previous SHA, restart, notify. |
| Dirty tree blocks deploy | Timer logs "dirty" | Commit or stash. Do not auto-discard. |
| Training job runaway | Spend | Cost cap, manual dispatch only, pod auto-stop. |
| OpenCode bridge unavailable | `runtime_missing` | Fall back to `claude`, then to native tools. |

## 10. Security and licence

- Keep `AUTH_ENABLED=true`. Keep `LOCALHOST_BYPASS=false`.
- Delegation inherits the Odysseus trust boundary: a logged-in admin can already run shell. The new tool must not widen that boundary. It must not run as root, and it must not read secrets.
- Do not copy secrets into prompts, logs, artifacts, or the vault.
- Odysseus is AGPL-3.0-or-later. If you let other people use this modified app over a network, you must offer them the modified source.

## 11. Phases

| Phase | Work | Effort | Risk | State |
|---|---|---|---|---|
| 0 | Commit the current dirty tree to a `local/...` branch. Record the current eval baseline. | 1–2 h | Low | **Not done.** 74 tracked files are modified. |
| 1 | `delegate_task` + policy + OpenCode adapter + tests | 1–2 days | Medium | **Done**, read-only only. |
| 2 | Claude adapter + offering rule + UI approval route | 1 day | Medium | Deferred by owner. |
| 3 | Layer 2 model flags and fallback order | 2–4 h | Low | Not started. |
| 4 | `restart_app.sh`, `deploy_local.sh`, systemd timer, rollback drill | 4–6 h | Medium | Done. Timer installed as a systemd **user** unit and enabled. Rollback drill still open. |
| 5 | Nightly eval + ntfy baseline | 4–6 h | Low | Not started. |
| 6 | Runpod training loop, only with evidence | weeks | Medium, costs money | Deferred by owner. |
| 7 | The Software Engineer | optional | High | Agent definition written. Timer not started. |

## 12. Decisions needed

Answered on 2026-12-02:

1. Delegation scope: **read-only first**. Write mode waits for a confirmation flow.
2. Deploy timer: **yes, with rollback**. Installed as a systemd user unit and enabled. It exits 4 (wait) until CI on `main` is green.
3. Training: **later, after evidence**.
4. Runtime order: **OpenCode only for now**. Claude Code later. OpenClaw is not installed.
5. Hardware: **this host only**. No cloud spend now.

Still open:

1. Fix the red CI on `main`, so the deploy gate has a green SHA to accept.
2. Run a rollback drill on `deploy_local.sh` when a green run exists.
3. Approve a write-mode design for `delegate_task`, with a confirmation flow.
