# PRD: HuntLoop, a Self-Evolving Threat Hunting Agent

> Working name: HuntLoop (rename freely).
> Status: Draft v0.1, 30 Oct 2026
> Companion doc: `self-learning-agents-reference.md` (section numbers below refer to it)
> Type: Personal portfolio project, 4 to 6 weeks, CPU only

---

## 1. One-line summary

An agent that answers threat hunting questions by writing SQL over security logs, learns from its own failures, and only keeps an improvement if it passes quality and regression gates, with a measured learning curve to prove it.

---

## 2. Why this project

**Problem.** LLM agents are still weak at threat hunting over logs. The Cyber Defense Benchmark (arXiv 2604.19533) loads OTRF attack recordings into SQLite and has agents hunt with SQL. The best of five frontier models flagged only 3.8% of malicious events on average, and none passed. Agents also do not get better with use. Every run starts from zero.

**What this project shows.** A small, inspectable system where:
1. the agent gets measurably better at hunting tasks it has not seen, from its own experience,
2. without retraining any model,
3. without breaking tasks it could already solve.

**Why it is good for a portfolio.**
- It sits where two hiring markets meet: data agents (text-to-SQL) and AI for security operations.
- It has a hard verifier (SQL results either match or they don't), so the claims are provable, not vibes.
- Most self-learning agent repos show no evidence. This one ships a learning curve, a regression rate and ablations.
- It is small enough to understand completely and explain in an interview.

**Non-goal.** Beating the Cyber Defense Benchmark or building a production SIEM tool. The tasks here are scoped so a local model can solve some of them, which leaves room to show learning.

---

## 3. Users and use cases

| User | Wants to |
|---|---|
| You (builder) | Learn the full self-evolving agent stack end to end |
| Recruiter / hiring manager | See in 2 minutes what it does and that it works (README, chart, demo GIF) |
| Technical interviewer | Drill into any block: how a failure is diagnosed, why an update was rejected, how regressions are caught |

Core use cases:
1. Run the agent on a stream of hunting questions and watch it improve.
2. Inspect any run: full trace, verdict, diagnosis.
3. Inspect what it learned: memory items and skills, with the evidence behind each.
4. Inspect why an update was accepted or rejected by the gates.
5. Reproduce the headline results with one command.

---

## 4. Scope

### 4.1 In scope (v1)

- Security logs from OTRF Security Datasets, loaded into SQLite.
- A hand-checked task set of hunting questions, each with a gold SQL query and gold result.
- A ReAct-style agent with read-only SQL tools.
- The full harness from reference doc Section 4: observability, error signals, failure clustering, self-improvement, two gates, checkpoints.
- What evolves: **memory items** (hunting lessons) and **skills** (verified, reusable SQL hunt templates).
- Evaluation protocol with baseline, frozen and learning modes, plus ablations.
- CLI to run everything, small dashboard to view results.

### 4.2 Out of scope (v1)

- Any model fine-tuning or RL.
- Prompt evolution with GEPA (planned v2, reference doc Section 3.5).
- The agent rewriting its own tools or code.
- Live log ingestion, real SIEM connectors, alerting.
- Multi-agent setups, auth, multi-user dashboard.
- Network PCAP data (host event logs only).

---

## 5. Domain and data

### 5.1 Log source

**OTRF Security Datasets** (formerly Mordor): host and network recordings of simulated attacks, with the benign events happening around the attack, mapped to MITRE ATT&CK, distributed as zipped JSON.
- Repo: https://github.com/OTRF/Security-Datasets
- Docs: https://securitydatasets.com
- License: the repo page shows conflicting labels (MIT and GPL-3.0). **Confirm from the LICENSE file in week 1** and note it in the README.

Selection for v1: 6 to 8 host datasets (Windows event logs) covering different ATT&CK tactics, e.g. credential access, execution, persistence, lateral movement, discovery. Exact datasets picked in week 1 based on size and field quality.

### 5.2 Normalized schema

Raw event JSON is messy (fields vary by event type). The loader flattens it into a small fixed schema so the agent hunts over clean tables. The schema was first proposed after the Cyber Defense Benchmark tables and then fixed by profiling the real datasets. The columns below are exactly the columns the code creates, in table order (`src/huntloop/data/schema.py`):

| Table | Columns |
|---|---|
| `process_events` | event_id, ts, host, source, user, process_guid, process_name, process_path, process_id, parent_process_guid, parent_process_name, parent_process_path, parent_process_id, command_line |
| `network_events` | event_id, ts, host, process_guid, process_id, src_ip, src_port, dst_ip, dst_port, protocol |
| `logon_events` | event_id, ts, host, user, logon_type, source_ip, status |
| `file_events` | event_id, ts, host, process_guid, process_id, file_path, action |
| `registry_events` | event_id, ts, host, process_guid, process_id, key_path, value_name, action |
| `process_access_events` | event_id, ts, host, source_process_guid, source_process_id, source_image, target_process_guid, target_process_id, target_image, granted_access, call_trace |
| `raw_events` | event_id, ts, host, channel, windows_event_id, raw_json (every record; the only home of anything unmapped, such as Sysmon 7) |

Rules the columns follow:
- **`event_id`** is the record's position after sorting by `(ts, source file name, line number)`. It is the primary key of `raw_events` and is shared by the typed row built from the same record, so `JOIN raw_events USING (event_id)` gives the channel and Windows event id of any typed row.
- **`ts`** is UTC text `YYYY-MM-DD HH:MM:SS.fff`. Sysmon events carry true UTC. Security events carry only local time, so the loader adds the UTC offset learned from the same host's Sysmon events. A host with no Sysmon events has no offset to learn, so its events use the collector's `@timestamp` instead (true UTC, but the time the collector received the event, typically a second or two late); these are counted in the load report.
- **`source`** (`process_events`) is `sysmon` (event 1) or `security` (event 4688). A launch audited by both appears twice, once per source.
- **`process_name` and `process_path`** (and the `parent_` pair) split an image path in two. `process_name` is the file name only (`schtasks.exe`), the text after the last backslash or slash. `process_path` is the full path as logged (`C:\Windows\System32\schtasks.exe`). A value with no separator is the same in both. Filter on the name to find a program; return the path when a question asks for the image path. (`process_access_events.source_image` and `target_image` stay full paths.)
- **`process_guid`** columns come from Sysmon's `ProcessGuid` fields and are unique per process. They are NULL for Security events. `process_id` can be reused by Windows and is missing from some Sysmon records (older datasets), so join on guids when both sides have one.
- **`process_access_events`** holds Sysmon event 10 (one process opening another), the signal behind LSASS credential-dump hunts. `granted_access` is text such as `0x1410`.
- **`action`** values: `file_events` create, delete, delete_detected; `registry_events` create_key, delete_key, delete_value, set_value, rename_key (NULL when the source does not say).

Each dataset becomes its own SQLite file, so a task always runs against one fixed database.

### 5.3 Task set

Each task is a hunting question answered by SQL. Target: **about 120 tasks**.

| Tier | Share | Example shape |
|---|---|---|
| Easy | ~30% | Single table filter: "Which user ran a process with an encoded PowerShell command?" |
| Medium | ~45% | Join, aggregate or time window: "Which hosts made outbound connections within 5 minutes of a failed logon burst?" |
| Hard | ~25% | Multi-step hunt: "Trace the parent chain of the process that dumped LSASS and return the initial process name." |

Task record:
```json
{
  "task_id": "cred_access_014",
  "dataset": "<otrf dataset id>",
  "attack_tactic": "TA0006",
  "tier": "medium",
  "question": "...",
  "gold_sql": "SELECT ...",
  "gold_result_hash": "...",
  "notes": "why this answer is correct"
}
```

Authoring: draft questions and gold SQL with an LLM, then **run and check every gold query by hand**. A task is only accepted if its gold result is non-empty and makes sense in the context of the attack.

### 5.4 Splits (fixed, never shuffled after creation)

The held-out test is a **dataset holdout**: whole datasets are reserved for it, so no test task shares an attack recording (hosts, process guids, paths, command lines) with anything the agent learns from or the gates check. The splits are stored in `tasks/splits.json`.

| Split | Pilot size (40 tasks) | Datasets | Used for |
|---|---|---|---|
| Learning stream | 20 (6 easy, 9 medium, 5 hard) | The 5 non-held-out datasets | The agent runs these in order (easy, then medium, then hard) and learns from them |
| Regression set | 9 (3 easy, 4 medium, 2 hard) | Same 5 datasets, every one represented | Gate 2 checks against these. Never learned from |
| Held-out test | 11 (4 easy, 4 medium, 3 hard) | `empire_uac_shellapi_fodhelper` (TA0004) and `empire_shell_net_local_users` (TA0007), every task of both | Final reported numbers only. Never learned from, never used by gates |

- **Held out entirely:** all 6 tasks of `empire_uac_shellapi_fodhelper` and all 5 of `empire_shell_net_local_users` are in the test split. Neither dataset appears in learning or regression.
- **Learning and regression:** the tasks of the other five datasets (`psh_lsass_memory_dump_comsvcs`, `empire_launcher_vbs`, `empire_schtasks_creation_standard_user`, `covenant_installutil`, `covenant_psremoting_command`), split about 70/30 and stratified by tier. Each split contains every tier.
- **Stratification:** within the five datasets, learning and regression follow the same tier mix. Tactic is no longer stratified: the test covers two whole tactics and the other five tactics feed learning and regression, so the test measures transfer to unseen attack types as well as unseen recordings.
- **Sizes:** the 40-task pilot set uses these sizes. When the set grows toward the ~120 target in 5.3, the same dataset holdout applies and the sizes scale; the three splits stay disjoint.
- **Caveat:** the test tier mix (4/4/3) differs a little from the learning mix, because the held-out datasets are chosen whole rather than by tier. Compare Baseline and Frozen on the same test split, never across splits.

---

## 6. System architecture

Follows the harness in reference doc Section 4. Two loops: **runtime** (solve one task) and **improvement** (learn between tasks).

```mermaid
flowchart TD
    subgraph Runtime
        Q[Hunting question + DB] --> RET[Retrieve memory items + skills]
        RET --> AG[Agent: ReAct over SQL tools]
        AG --> ANS[Submit answer]
        ANS --> VER[Verifier: result vs gold]
    end

    subgraph Improve
        TR[(Trace store)]
        DIAG[Diagnose: first divergence vs reference]
        CL[Cluster failures by root cause]
        PROP[Reflector proposes update]
        G1{Gate 1: quality}
        G2{Gate 2: regression + target gain}
        MEM[(Memory + skills store, versioned)]
    end

    AG --> TR
    VER --> TR
    TR --> DIAG --> CL --> PROP --> G1
    G1 -- pass --> G2
    G1 -- fail --> REJ[Rejected, logged]
    G2 -- pass --> MEM
    G2 -- fail --> REJ
    MEM --> RET
```

### 6.1 Components

| # | Component | Harness block | Responsibility |
|---|---|---|---|
| C1 | Data loader | Perception | OTRF JSON → normalized SQLite per dataset |
| C2 | Task store | Perception | Load tasks and splits, expose schema summary per DB |
| C3 | Agent runtime | Reasoning Engine, Planning | ReAct loop: think, call a tool, observe, repeat until submit or step limit |
| C4 | SQL tools | Reasoning Engine | `list_tables`, `describe_table`, `sample_rows`, `run_sql`, `use_skill`, `submit_answer` |
| C5 | Verifier | Goal achieved check | Compare submitted result to gold result |
| C6 | Trace store | Observability | Persist every step of every run |
| C7 | Diagnoser | Precise Error Signals | Find the first divergent step of a failed run against a reference |
| C8 | Failure clusterer | Real Generalization | Label each failure with a root-cause bucket, group them |
| C9 | Reflector | Self-Improvement Loop | Propose a memory item or skill from a failure cluster |
| C10 | Gate 1 | Protected Competence | Quality checks on the candidate |
| C11 | Gate 2 | Protected Competence | Regression and target-gain checks |
| C12 | Memory + skills store | Update checkpoints | Versioned store, retrieval, rollback |
| C13 | Curator | Self-Improvement Loop | Merge duplicates, decay unused items |
| C14 | Eval runner | n/a | Run the protocol in Section 9, produce metrics |
| C15 | CLI | n/a | Entry point for everything |
| C16 | Dashboard | Observability (view) | Learning curve, runs, memory, gate decisions |

---

## 7. Functional requirements

Priority: **M** = must (v1), **S** = should (v1 if time), **C** = could (v2).

### 7.1 Data and tasks
| ID | Requirement | P |
|---|---|---|
| D1 | Loader converts selected OTRF datasets into the normalized schema, one SQLite file each, with row counts logged | M |
| D2 | Loader is deterministic: same input gives byte-identical DB | M |
| D3 | Task file validator runs every gold SQL and confirms the stored gold result hash | M |
| D4 | Splits stored in a fixed file. Whole datasets are held out for the test split; learning and regression are split about 70/30, stratified by tier (see 5.4) | M |
| D5 | Schema summary (tables, columns, types, 3 sample rows) generated per DB for the agent prompt | M |

### 7.2 Agent runtime
| ID | Requirement | P |
|---|---|---|
| A1 | ReAct loop with a configurable step limit (default 15) | M |
| A2 | `run_sql` opens the DB **read-only**, enforces a row cap on returned results and a query timeout | M |
| A3 | SQL errors are returned to the agent as observations, not crashes | M |
| A4 | Retrieved memory items and skills are injected into the prompt with a token budget | M |
| A5 | `use_skill` runs a stored skill template with parameters the agent supplies | S |
| A6 | Agent declares "answer directly" vs "plan sub-steps" before acting, logged in the trace | S |

### 7.3 Verification
| ID | Requirement | P |
|---|---|---|
| V1 | Pass = the submitted rows equal the gold rows as multisets: duplicates count, so a missing `DISTINCT` fails; column names are ignored; values are normalized. Row order matters only for a task marked `ordered` | M |
| V2 | Secondary score: row-level precision, recall and F1 against gold, for partial credit analysis | M |
| V3 | Verifier never sees or leaks gold SQL to the agent | M |

### 7.4 Observability
| ID | Requirement | P |
|---|---|---|
| O1 | Every run stores: task id, model ids, retrieved memory ids and versions, every step (thought, tool, args, observation, latency, tokens), final answer, verdict, scores | M |
| O2 | Traces stored in SQLite (queryable) with JSONL export | M |
| O3 | Every run tagged with the memory store version it used | M |

### 7.5 Diagnosis and clustering
| ID | Requirement | P |
|---|---|---|
| X1 | Reference trajectory source, in order of preference: (a) a passing attempt on the same task from parallel attempts, (b) the gold SQL broken into steps, (c) none, fall back to terminal failure + reflection | M |
| X2 | Diagnoser outputs the first divergent step and a one-line reason | M |
| X3 | Each failure labelled with one bucket: `tool_usage` (bad SQL, wrong table or column, type errors), `reasoning` (wrong logic, join, time window, filter), `planning` (stopped early, skipped a needed check, never explored), `one_off` | M |
| X4 | Parallel attempts per failed task (k = 3, configurable) to find a passing reference | S |
| X5 | An update is only proposed when a bucket has at least N similar failures (default 3). `one_off` never triggers an update alone | M |

### 7.6 Self-improvement
| ID | Requirement | P |
|---|---|---|
| U1 | Reflector proposes one of: new memory item, edit to an existing item (delta, not rewrite), new skill | M |
| U2 | Every proposal links to the trace ids it came from | M |
| U3 | Skills must be parameterized SQL templates that ran successfully in at least one passing trace | M |
| U4 | Curator merges near duplicates and decays items unused for M tasks (default 20) | S |
| U5 | Skills stored in Agent Skills format (`SKILL.md` folder) so they are portable | S |

### 7.7 Gates
| ID | Requirement | P |
|---|---|---|
| G1 | Gate 1 (quality) rejects a candidate if: malformed, over size limit, near-duplicate of an existing item, contains task-specific literals (hostnames, IPs, usernames, exact timestamps from a learning task), or contains gold SQL fragments | M |
| G2 | Gate 2 (performance) re-runs the regression set and the tasks in the target failure cluster with the candidate applied | M |
| G3 | Accept only if: regression set pass count does not drop, and target cluster pass count rises by at least 1 | M |
| G4 | Every gate decision logged with reason, scores before and after, and cost | M |
| G5 | Gate 2 runs candidates in batches to cap cost | S |

### 7.8 Memory store and checkpoints
| ID | Requirement | P |
|---|---|---|
| M1 | Every accepted update creates a new store version | M |
| M2 | `rollback --to <version>` restores any earlier version | M |
| M3 | Retrieval: SQLite FTS5 keyword match plus optional CPU embedding similarity, top-k with token budget | M (FTS5), S (embeddings) |
| M4 | Retrieval tracks which items were used in passing vs failing runs (helpfulness score) | S |

### 7.9 CLI and dashboard
| ID | Requirement | P |
|---|---|---|
| I1 | CLI commands. Built: `download`, `load-data`, `schema`, `sql`, `validate-tasks`, `run --mode baseline --split ... --batch NAME`, `report --batch NAME`, `show-trace <id>`, `list-memory`, `rollback`. Planned: `run --mode {learn,frozen}` (weeks 3 to 5) and `eval` (week 5) | M |
| I2 | One command reproduces the headline results end to end | M |
| I3 | Dashboard pages: learning curve, run browser with trace view, memory and skills browser with evidence links, gate decision log | M |
| I4 | Dashboard reads only from the trace and memory stores, no logic of its own | M |
| I5 | Plain enterprise look, no decorative styling | M |

---

## 8. Data models

**Memory item.** One model (`MemoryItem`, `src/huntloop/memory/models.py`) covers both lessons and skills; `kind` tells them apart. Item versions and store versions are not fields of the item: the memory store keeps every version of every item and every store version's membership (see `architecture.md`, section 9).
```json
{
  "id": "mem_0042",
  "kind": "lesson",
  "title": "Check parent process chain before concluding",
  "description": "For credential dumping hunts, the dumping process is often spawned by a renamed tool",
  "content": "Join process_events to itself on parent_process_guid and walk up at least two levels before submitting.",
  "bucket": "planning",
  "attack_tactics": ["TA0006"],
  "source_traces": ["run_118", "run_131", "run_140"]
}
```
`bucket` is one of `tool_usage`, `reasoning`, `planning`, `one_off`. `source_traces` must not be empty (every item links to the traces it came from, U2).

**Skill** (a `MemoryItem` with `kind: "skill"`). It adds `params` and `sql_template`; `content` must equal `sql_template`, and the `{name}` placeholders in the template must match `params` exactly.
```json
{
  "id": "skill_parent_chain",
  "kind": "skill",
  "title": "Walk process parent chain",
  "description": "Walk up the parent chain of a process by guid",
  "content": "WITH RECURSIVE chain AS (...) SELECT ...",
  "bucket": "planning",
  "attack_tactics": [],
  "source_traces": ["run_140"],
  "params": ["host", "guid", "depth"],
  "sql_template": "WITH RECURSIVE chain AS (...) SELECT ..."
}
```

**Planned fields** (not in the model yet; they arrive with requirement M4 (helpfulness score) and the curator, week 4): usage counters `uses`, `uses_in_pass`, `uses_in_fail` and `last_used_at` for the helpfulness score; `created_at`; `status` (`active` or retired by the curator); and, for skills, `verified_in_traces` (U3, the passing runs in which the template ran).

**Gate decision**
```json
{
  "candidate_id": "cand_019",
  "gate1": {"pass": true, "checks": {...}},
  "gate2": {"pass": false, "regression_before": 18, "regression_after": 17, "target_before": 0, "target_after": 2},
  "decision": "reject",
  "reason": "regression drop of 1 on regression set",
  "cost": {"llm_calls": 74, "tokens": 182000, "seconds": 410}
}
```

---

## 9. Evaluation plan

### 9.1 Modes
| Mode | Memory | Learning | Purpose |
|---|---|---|---|
| Baseline | None | Off | Starting point |
| Learn | Grows | On (learning stream) | Produces the learning curve |
| Frozen | Final store from Learn | Off | Clean score on held-out test |

### 9.2 Headline metrics
1. **Held-out pass rate**: Frozen vs Baseline on the held-out test. This is the main claim.
2. **Learning curve**: rolling pass rate on the learning stream vs tasks seen.
3. **Regression rate**: share of regression set tasks that flip from pass to fail across accepted updates. Target: 0 with gates on.
4. **Efficiency**: average steps and tokens per passing task, Baseline vs Frozen.

### 9.3 Ablations (each is one run, reported in a table)
| Ablation | Question it answers |
|---|---|
| Gates off | Do the gates actually prevent regressions? |
| Clustering off (update on every failure) | Does fixing patterns beat fixing single failures? |
| Lessons only / skills only | Which kind of learning helps more? |
| No reference trajectory (reflection only) | Does first-divergence diagnosis help? |

### 9.4 Targets (hypotheses, to be revised after the baseline in week 2)
- Frozen beats Baseline on held-out test by **at least 10 points absolute**.
- Zero accepted updates that cause a regression on the regression set.
- Every number in the README is reproducible with one command and fixed seeds.

---

## 10. Technical stack

| Layer | Choice | Note |
|---|---|---|
| Language | Python 3.11 | |
| Logs DB | SQLite (stdlib `sqlite3`), read-only connections for the agent | No server to run |
| Trace and memory store | SQLite with FTS5 | Same tech, inspectable with any SQLite viewer |
| Actor model | Local model via Ollama | Start with the qwen3:8b already on your laptop; swap if baseline is near zero |
| Reflector / diagnoser model | Stronger API model | e.g. through the NVIDIA API you already use. Reference doc Section 7: weak reflectors fail |
| LLM client | One thin wrapper for both backends | Model ids in config, never hardcoded |
| Embeddings (optional) | Small CPU sentence embedding model | Only if FTS5 retrieval is not enough |
| Dashboard | Streamlit | Fast to build, reads the SQLite stores directly |
| Config | One YAML file | Step limit, k, N, M, budgets, model ids, paths |
| Tests | pytest | Verifier, gates, loader determinism |

---

## 11. Milestones (6 weeks)

| Week | Deliverable | Exit check |
|---|---|---|
| 1 | Data loader, schema, 6 to 8 datasets in SQLite, ~120 tasks with gold SQL, splits, validator | Every gold query passes the validator; license confirmed |
| 2 | Agent runtime, SQL tools, verifier, trace store, CLI `run` | **Baseline numbers** on all splits. Revise targets in 9.4 |
| 3 | Diagnoser, reference attempts, failure clustering, reflector, memory store, retrieval | Learn mode runs end to end and produces candidates |
| 4 | Gate 1, Gate 2, versioning, rollback, curator, skills | Full loop with gate log; at least one accepted and one rejected update explained |
| 5 | Eval runner, all modes and ablations, dashboard | Results table and learning curve generated by one command |
| 6 | README, architecture diagram, demo GIF, short write-up, cleanup | A stranger can reproduce the headline result from the README |

Weeks 5 and 6 are the buffer if weeks 1 to 4 slip. Ablations can be cut to two (gates off, clustering off) if time runs out.

---

## 12. Risks and mitigations

| Risk | Impact | Mitigation |
|---|---|---|
| Local model too weak, baseline near 0% | No room to show learning | Check in week 2. Tune task tiers, or move the actor to an API model and keep local for a "small model" comparison |
| Too strong, baseline near 100% | No room to show learning | Add more hard-tier tasks |
| Gold authoring takes too long | Week 1 slips | Start with ~80 tasks, add the rest in week 5 |
| Learning on literals (memorizing hosts or IPs) | Fake gains | Gate 1 literal check; held-out test uses different datasets where possible |
| API rate limits on reflector | Slow learn runs | Batch diagnosis, cache calls, cap candidates per round |
| Gate 2 cost too high | Slow loop | Small regression set, batch candidates |
| OTRF license unclear | README credibility | Confirm in week 1; ship a download script instead of redistributing data |

---

## 13. Portfolio deliverables

- Public GitHub repo with README: problem, architecture diagram, headline chart, results table, one-command reproduction.
- Dashboard screenshots and a short demo GIF: a failure, its diagnosis, the update, the gate decision, the task passing later.
- Short write-up (blog or LinkedIn) built around the results and the "learns without regressions" angle.

### What you should be able to explain in an interview
1. Why learning in text (memory and skills) instead of weights, and what research backs it (ACE, ReasoningBank, ExpeL, Voyager).
2. How a failure is diagnosed: first divergence against a reference trajectory.
3. Why updates come from failure clusters, not single failures.
4. What each gate checks and one real example of a rejected update.
5. How the held-out split protects the headline number from leakage.
6. What the ablations showed, including anything that did not work.

---

## 14. Open questions

1. Final OTRF datasets for v1 (pick in week 1 by size and field coverage).
2. Exact task count after authoring speed is known (80 minimum, 120 target).
3. Embedding retrieval in v1, or FTS5 only.
4. Whether to run the public sample of the Cyber Defense Benchmark as a stretch check (repo: https://github.com/simbianai/cyber_defense_benchmark; its full datasets require contacting Simbian).

---

## 15. References

- Reference doc: `self-learning-agents-reference.md` (Sections 3, 4, 6, 7)
- Cyber Defense Benchmark: https://arxiv.org/abs/2604.19533
- ExCyTIn-Bench (related, MySQL + Docker, MIT): https://arxiv.org/abs/2507.14201, https://github.com/microsoft/SecRL
- OTRF Security Datasets: https://github.com/OTRF/Security-Datasets
- MSTICPy docs on OTRF data: https://msticpy.readthedocs.io/en/stable/data_acquisition/MordorData.html
