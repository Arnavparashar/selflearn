# HuntLoop architecture

This document describes HuntLoop as it is built today and what is planned. It is derived from the code in `src/huntloop/`, `config/` and `tasks/`. Planned parts come from [`prd-self-evolving-threat-hunter.md`](prd-self-evolving-threat-hunter.md) and are marked **planned** with the PRD week (the repo's milestone *N* is PRD week *N*).

Contents: [1 Overview](#1-overview) · [2 System context](#2-system-context) · [3 Components](#3-components) · [4 Data pipeline](#4-data-pipeline) · [5 Log schema](#5-log-schema) · [6 Runtime loop](#6-runtime-loop) · [7 Run outcomes](#7-run-outcomes) · [8 Read-only safety](#8-read-only-safety) · [9 Stores](#9-stores) · [10 Improvement loop](#10-improvement-loop) · [11 Evaluation design](#11-evaluation-design) · [12 Key decisions](#12-key-decisions) · [13 Repo map](#13-repo-map)

**Diagram legend.** Solid border: built. Dashed border: planned. Every flowchart carries the same two-item legend.

---

## 1. Overview

HuntLoop answers threat hunting questions by writing SQL over Windows security logs (OTRF Security Datasets, normalized into one SQLite file per dataset). A local model calls read-only SQL tools, submits one `SELECT`, and a verifier compares the result rows with a gold result. The long-term goal is an agent that improves from its own failures without retraining and without regressions.

There are two loops. The **runtime loop** solves one task and is built. The **improvement loop** learns between tasks and lets an update into memory only if it passes two gates; only its memory store and Gate 1 exist so far.

```mermaid
flowchart LR
    subgraph RT["Runtime loop (built)"]
        direction LR
        Q["Question + dataset DB"] --> AG["Agent: ReAct over SQL tools"]
        AG --> SUB["submit_answer(sql)"]
        SUB --> VER["Verifier: rows vs gold rows"]
    end
    subgraph IM["Improvement loop (mostly planned)"]
        direction LR
        TR[("Trace store")] --> LEARN["Diagnose, cluster, reflect"]
        LEARN --> GATES{"Gate 1 and Gate 2"}
        GATES --> MEM[("Memory store, versioned")]
    end
    AG --> TR
    VER --> TR
    MEM -.->|"memory section in prompt"| AG
    classDef planned stroke-dasharray: 5 5,stroke:#888,fill:#f6f6f6,color:#444
    class LEARN,GATES planned
    L1["built"]
    L2["planned"]:::planned
```

Key decisions: the loops share only two stores (traces and memory), so the improvement loop can be built and tested without touching the runtime. The dotted edge is the memory hook (`AgentRuntime.run(task, memory=...)`); the baseline passes no memory.

---

## 2. System context

```mermaid
flowchart LR
    USER["CLI user"] --> CLI["python -m huntloop"]
    GH["OTRF Security Datasets<br/>(GitHub)"] -->|"download + SHA-256 check"| RAW["data/raw<br/>archives and JSON"]
    MAN["config/datasets.yaml<br/>manifest with hashes"] --> CLI
    CLI --> RAW
    RAW -->|"load-data"| DBS["data/db/ID.sqlite<br/>one per dataset, 7 built"]
    TASKS["tasks/tasks.jsonl<br/>tasks/splits.json"] --> CLI
    CLI -->|"run: read-only SQL"| DBS
    CLI -->|"OpenAI-compatible API"| OLL["Ollama<br/>huntloop-qwen3-8b"]
    CLI -->|"runs and steps"| STORE[("runs/huntloop.sqlite<br/>trace + memory tables")]
    REF["Reflector API<br/>NVIDIA-compatible<br/>planned, model CHANGE_ME"]:::planned
    CLI -.-> REF
    CLI -->|"export-dashboard (read-only)"| SNAP["web/public/data<br/>JSON snapshot"]
    SNAP --> WEB["web/ static dashboard<br/>React, hosted anywhere"]
    STORE -.->|"read by the export"| SNAP
    classDef planned stroke-dasharray: 5 5,stroke:#888,fill:#f6f6f6,color:#444
    L1["built"]
    L2["planned"]:::planned
```

Key decisions: no server anywhere except the local model; all state is files (`data/`, `runs/` are gitignored). Models and endpoints live in `config/default.yaml` under `models.actor` and `models.reflector`, never in code. One SQLite file (`paths.store_path`) holds both the trace tables and the memory tables.

---

## 3. Components

PRD component IDs (C1 to C16) are on each node. Arrows read "depends on" and follow the real imports (the main ones are drawn; every package also reads `config.py`). Dotted arrows are planned.

```mermaid
flowchart TD
    CLI["cli.py<br/>C15"]
    BATCH["agent/batch.py<br/>C14 baseline subset"]
    RT["agent/runtime.py<br/>C3"]
    PR["agent/prompt.py<br/>C3 / A4"]
    AT["agent/tools.py<br/>C4"]
    SQL["tools/sql.py<br/>C4 + D5"]
    VER["verify.py<br/>C5"]
    TS["traces/store.py<br/>C6"]
    LLM["llm/client.py"]
    TASK["tasks/<br/>models.py, validate.py<br/>C2"]
    DATA["data/<br/>download, loader, schema<br/>C1"]
    MEM["memory/<br/>models.py, store.py<br/>C12"]
    G1["gates/quality.py<br/>Gate 1, C10"]
    CFG["config.py"]
    DIAG["Diagnoser C7"]:::planned
    CLU["Failure clusterer C8"]:::planned
    REFL["Reflector C9"]:::planned
    G2["Gate 2, C11"]:::planned
    CUR["Curator C13"]:::planned
    DASH["dashboard/ export + web/<br/>C16, Pass 1"]
    L1["built"]
    L2["planned"]:::planned
    CLI --> BATCH --> RT
    CLI --> DATA
    CLI --> TASK
    CLI --> MEM
    RT --> PR --> MEM
    RT --> AT --> SQL
    RT --> LLM
    RT --> VER
    RT --> TS
    TASK --> SQL
    TASK --> VER
    TS --> VER
    G1 --> MEM
    LLM --> CFG
    G1 --> CFG
    DIAG -.-> TS
    CLU -.-> DIAG
    REFL -.-> CLU
    REFL -.-> LLM
    G2 -.-> RT
    CUR -.-> MEM
    DASH --> TS
    DASH --> MEM
    classDef planned stroke-dasharray: 5 5,stroke:#888,fill:#f6f6f6,color:#444
```

| PRD component | State | Where / when |
|---|---|---|
| C1 data loader, C2 task store, C3 runtime, C4 SQL tools, C5 verifier, C6 trace store | built | see the diagram |
| C10 Gate 1, C12 memory store | built, not yet called by the runtime or CLI (`check_quality` and `MemoryStore.search` have no caller outside tests; the CLI only uses `list_items`, `item_versions`, `rollback`) | wiring in week 3 and 4 |
| C14 eval runner | partly built: `run_batch`, `format_report`. Learn/frozen modes and ablations are planned | week 5 |
| C4 `use_skill` tool (A5) | planned | week 4 |
| C7 diagnoser, C8 clusterer, C9 reflector | planned | week 3 |
| C11 Gate 2, C13 curator | planned | week 4 |
| C16 dashboard | partly built: `dashboard/` exports a snapshot (read-only) and `web/` is a static app with Overview, Runs, Trace, Evals and Datasets. Memory and gate screens are planned | memory screen week 3, gates screen week 4 |

Key decisions: `memory/` and `gates/` were built early (milestone 1) because they are deterministic and testable without a model. The runtime depends on `memory.models` only, so adding retrieval later changes the CLI, not the loop.

---

## 4. Data pipeline

```mermaid
flowchart TD
    M["config/datasets.yaml<br/>id, tactic, repo_path, sha256"] --> DL["download_datasets"]
    DL --> HAVE{"archive present and<br/>hash matches?"}
    HAVE -- yes --> EXT
    HAVE -- no --> GET["HTTP GET from source_base_url"]
    GET --> HASH{"hash recorded<br/>in manifest?"}
    HASH -- "no: first download" --> REC["write hash to manifest"]
    HASH -- "yes, differs" --> ERR["DownloadError, nothing kept"]
    HASH -- "yes, same" --> EXT
    REC --> EXT["extract_archive<br/>rejects absolute paths, '..', links"]
    EXT --> RAWD["data/raw/ID/*.json"]
    RAWD --> LD["load-data: build_database"]
    LD --> READ["_read_sources<br/>skip malformed lines"]
    READ --> OFF["_learn_offsets<br/>UTC offset per host"]
    OFF --> TSF["_timestamp<br/>ts for each record"]
    TSF --> SORT["sort by ts, file name, line"]
    SORT --> INS["insert raw_events + typed row<br/>event_id = sorted position"]
    INS --> IDX["indexes, VACUUM"]
    IDX --> OUT["data/db/ID.sqlite"]
```

How `ts` is chosen (`_timestamp` in `data/loader.py`):

```mermaid
flowchart TD
    S["record"] --> A{"has UtcTime?"}
    A -- "yes (Sysmon)" --> U["use UtcTime as is"]
    A -- no --> B{"has local stamp<br/>(EventTime or TimeCreated)<br/>and host offset learned?"}
    B -- yes --> L["local stamp + host offset"]
    B -- no --> C{"has usable @timestamp?"}
    C -- yes --> K["use @timestamp<br/>counted in collector_timestamp_records"]
    C -- no --> X["skip: no_timestamp"]
```

Event to table mapping (`_map_record`):

| Source | Table | Notes |
|---|---|---|
| Sysmon 1 | `process_events` | `source='sysmon'`; has `process_guid` and `parent_process_guid`. `process_path` is `Image`, `process_name` its file name (same for the parent pair) |
| Security 4688 | `process_events` | `source='security'`; guid columns NULL; path from `NewProcessName` and `ParentProcessName`, name derived the same way. A launch audited by both appears twice |
| Sysmon 3 | `network_events` | |
| Security 4624 / 4625 | `logon_events` | `status` is `success` / `failure`. 4625 does not occur in the downloaded data |
| Sysmon 11 / 23 / 26 | `file_events` | `action` is `create` / `delete` / `delete_detected`. 26 does not occur in the data |
| Sysmon 12 / 13 / 14 | `registry_events` | `action` from `EventType`, else from the event id; 14 does not occur in the data |
| Sysmon 10 | `process_access_events` | |
| every record | `raw_events` | the only home of unmapped events such as Sysmon 7 |

Key decisions: the archive hash is pinned in the manifest, so data cannot change silently, and extraction validates every member before writing any. The offset per host is the most common difference between Sysmon `UtcTime` and the local stamp, in whole minutes. A local stamp is never treated as UTC. The build is deterministic (sorted records, fixed `PAGE_SIZE`, sorted-key JSON, `VACUUM`), so the same input gives a byte-identical file.

---

## 5. Log schema

Exactly the tables in `data/schema.py` (`TABLES`). Lines show the logical joins; SQLite does not declare them as foreign keys. Joining on guids is preferred because `process_id` can be reused and is missing in some datasets.

```mermaid
erDiagram
    raw_events {
        int event_id PK
        text ts
        text host
        text channel
        int windows_event_id
        text raw_json
    }
    process_events {
        int event_id PK
        text ts
        text host
        text source
        text user
        text process_guid
        text process_name
        text process_path
        int process_id
        text parent_process_guid
        text parent_process_name
        text parent_process_path
        int parent_process_id
        text command_line
    }
    network_events {
        int event_id PK
        text ts
        text host
        text process_guid FK
        int process_id
        text src_ip
        int src_port
        text dst_ip
        int dst_port
        text protocol
    }
    logon_events {
        int event_id PK
        text ts
        text host
        text user
        int logon_type
        text source_ip
        text status
    }
    file_events {
        int event_id PK
        text ts
        text host
        text process_guid FK
        int process_id
        text file_path
        text action
    }
    registry_events {
        int event_id PK
        text ts
        text host
        text process_guid FK
        int process_id
        text key_path
        text value_name
        text action
    }
    process_access_events {
        int event_id PK
        text ts
        text host
        text source_process_guid FK
        int source_process_id
        text source_image
        text target_process_guid FK
        int target_process_id
        text target_image
        text granted_access
        text call_trace
    }
    process_events ||--o{ process_events : "parent_process_guid"
    process_events ||--o{ network_events : "process_guid"
    process_events ||--o{ file_events : "process_guid"
    process_events ||--o{ registry_events : "process_guid"
    process_events ||--o{ process_access_events : "source_process_guid"
    process_events ||--o{ process_access_events : "target_process_guid"
    raw_events ||--o| process_events : "event_id"
    raw_events ||--o| network_events : "event_id"
    raw_events ||--o| logon_events : "event_id"
    raw_events ||--o| file_events : "event_id"
    raw_events ||--o| registry_events : "event_id"
    raw_events ||--o| process_access_events : "event_id"
```

Key decisions: `event_id` is the record's position after sorting and is shared by the typed row and its `raw_events` row, so `JOIN raw_events USING (event_id)` recovers channel and Windows event id. `ts` is UTC text `YYYY-MM-DD HH:MM:SS.fff`, so string comparison orders time. `process_events` guid columns are NULL for Security 4688 rows; filter on `source` or join on `process_id` there. `process_name` holds only the file name (`schtasks.exe`) and `process_path` the full path, so a program is found by name and an "image path" question returns the path (the same for the `parent_` pair; `process_access_events.source_image` and `target_image` stay full paths). Indexes cover `ts`, `host`, process ids and process guids (`index_statements`).

---

## 6. Runtime loop

One task, end to end (`python -m huntloop run`). Thinking is always off (`think=False`).

```mermaid
sequenceDiagram
    actor U as User
    participant C as cli.py run
    participant B as batch.py
    participant R as AgentRuntime
    participant P as prompt.py
    participant L as LLM client
    participant T as Toolbox
    participant D as ReadOnlyDatabase
    participant V as verify
    participant S as TraceStore
    U->>C: run --mode baseline --split S --batch NAME
    C->>B: select_tasks, run_batch (skip finished if --resume)
    B->>R: run(task, memory=())
    R->>D: open read-only, run gold_sql once
    R->>P: render_memory(memory, memory_token_budget)
    Note over P: empty memory gives no memory section
    R->>P: build_system_prompt(schema_summary, memory_section)
    R->>S: start_run(batch, prompt_version, retrieved ids)
    loop until submit_answer, step limit, budget or error
        R->>R: estimate tokens, compare with context_tokens minus max_reply_tokens
        R->>L: complete(messages, tools, temperature, think=False)
        L-->>R: text, thought, tool_calls, token counts
        R->>T: execute first tool call
        T->>D: run_sql, describe_table, sample_rows
        D-->>T: rows or error text
        T-->>R: compact observation, capped in characters
        R->>S: add_step(thought, tool, args, observation, latency, tokens)
    end
    R->>D: run submitted SELECT
    R->>V: verify(rows, gold_rows, ordered)
    V-->>R: passed, precision, recall, f1
    R->>S: finish_run(rows, verification, outcome)
    R-->>B: RunResult
    B-->>C: progress line per task
```

Key decisions: the model never sees gold SQL; the harness runs it once per run and passes only rows to `verify`. One tool call runs per step (extra calls are dropped with a note), so the trace is a clean sequence. Malformed arguments, unknown tools and SQL errors become observations, not exceptions. Reasoning goes to `thought` in the trace and is never added to the message history. `run_batch` skips tasks with a finished run in the batch when `--resume` is set; a run that ended in `llm_error` is retried.

---

## 7. Run outcomes

Every run ends with exactly one `Outcome` (`agent/runtime.py`), stored in `runs.outcome`.

```mermaid
stateDiagram-v2
    [*] --> Running
    Running --> Running : tool result, SQL error, bad arguments, unknown tool, or no tool call
    Running --> passed : submit_answer rows equal the gold rows
    Running --> wrong_result : submit_answer ran, rows differ from gold
    Running --> submit_sql_error : submitted SQL fails to run
    Running --> step_limit : max_steps used without a submit
    Running --> context_budget : next prompt would exceed context_tokens minus max_reply_tokens
    Running --> llm_error : the model call fails or returns something unusable
    passed --> [*]
    wrong_result --> [*]
    submit_sql_error --> [*]
    step_limit --> [*]
    context_budget --> [*]
    llm_error --> [*]
```

Key decisions: a `submit_answer` with a missing or empty `sql` argument is an error observation and the run continues. Submitting is final: the SQL runs once and the run ends. `llm_error` is an infrastructure outcome, so `--resume` retries it; `report` counts only the latest finished run per task.

---

## 8. Read-only safety

The agent's SQL is untrusted. Layers, from the file outward (`tools/sql.py`, `agent/tools.py`):

```mermaid
flowchart LR
    Q["model SQL"] --> ONE["one statement only<br/>(sqlite3 rejects more)"]
    ONE --> AUTH["authorizer allow-list"]
    AUTH --> RO["connection opened mode=ro"]
    RO --> TO["progress-handler timeout"]
    TO --> CAP["row cap"]
    CAP --> FMT["observation cap"]
    FMT --> OBS["observation text"]
```

| Layer | Where | Setting |
|---|---|---|
| File opened read-only (`file:...?mode=ro`, URI) | `ReadOnlyDatabase.__init__` | |
| Authorizer allows only `SQLITE_SELECT`, `SQLITE_READ`, `SQLITE_FUNCTION`, `SQLITE_RECURSIVE`; INSERT, DDL, `PRAGMA` and `ATTACH` are denied | `_authorize`, installed for the duration of `run_sql` | |
| Wall-clock timeout via progress handler (checked every 1000 VM steps) | `run_sql` | `agent.query_timeout_s` (10) |
| Row cap, with a `truncated` flag | `run_sql` (`fetchmany(max_rows + 1)`) | `agent.max_result_rows` (200) |
| Observation length, cell length and sample size | `format_result`, `Toolbox` | `agent.max_observation_chars` (1500), `MAX_CELL_CHARS` 200, `MAX_SAMPLE_ROWS` 10 |
| Trace store cap | `TraceStore.add_step` | `MAX_OBSERVATION_CHARS` 4000 |
| SQL problems return as `SqlResult.error`, never raise | `run_sql` | |

Key decisions: any single layer would be enough against a well-behaved model; all are kept because a small local model will try odd things. Table and column names passed to `describe_table` and `sample_rows` are checked against `sqlite_master` before use.

---

## 9. Stores

Both stores live in `paths.store_path` (`runs/huntloop.sqlite`). `TraceStore` creates the first two tables, `MemoryStore` the rest.

```mermaid
erDiagram
    runs {
        text run_id PK
        text task_id
        text mode
        text actor_model
        text reflector_model
        int memory_version
        text retrieved_item_ids
        text started_at
        text finished_at
        text answer_rows
        int passed
        real precision
        real recall
        real f1
        text batch
        text prompt_version
        text outcome
    }
    steps {
        text run_id PK, FK
        int step_index PK
        text thought
        text tool
        text args
        text observation
        real latency_ms
        int prompt_tokens
        int completion_tokens
    }
    memory_store_versions {
        int store_version PK
        text created_at
        text reason
    }
    memory_item_versions {
        text item_id PK
        int item_version PK
        text payload
    }
    memory_membership {
        int store_version PK
        text item_id PK
        int item_version
    }
    memory_fts {
        text item_id
        text item_version
        text title
        text description
        text content
    }
    runs ||--o{ steps : "run_id"
    memory_store_versions ||--o{ memory_membership : "store_version"
    memory_item_versions ||--o{ memory_membership : "item_id, item_version"
    memory_item_versions ||--o| memory_fts : "item_id, item_version"
    memory_store_versions ||--o{ runs : "memory_version (logical)"
```

How rollback stays non-destructive:

- `memory_item_versions` is insert-only. An edited item gets the next `item_version`; the old payload stays.
- A **store version** is a full snapshot of membership: one row per active item, pointing at one `item_version`.
- `MemoryStore.apply(added_or_updated, removed_ids, reason)` copies the current membership, changes it, and writes a new store version in one transaction.
- `MemoryStore.rollback(to_version, reason)` copies the membership of an earlier version into a *new* version. History keeps growing; nothing is deleted. Version 0 is the empty store and has no row.
- `runs.memory_version` records which store version a run used (PRD O3). It is a logical link: version 0 has no row to reference. `runs.retrieved_item_ids` holds item ids as JSON text.
- `memory_fts` (FTS5, keyword search with BM25) is joined through `memory_membership`, so `search` only returns items active in the current version.

Key decisions: `runs.batch`, `prompt_version` and `outcome` were added after the first schema; `TraceStore` adds missing columns on open, so older store files keep working. `export_jsonl` writes every run with its steps for offline analysis.

**Dashboard snapshot.** The web dashboard never opens a store. `python -m huntloop export-dashboard` reads the trace store, the memory store (only if it has versions), the task files and the log databases, and writes `index.json` plus one `runs/<run_id>.json` per run. The shape is defined by the pydantic models in `dashboard/models.py` (`SCHEMA_VERSION` 1) and mirrored by zod schemas in `web/src/schema/snapshot.ts`; the app shows a clear error screen if the version or shape does not match. Output is deterministic (sorted keys, stable order, `generated_at` is the only export-time value). Each batch carries an `input_fingerprint` (model, prompt version and the prompt size of every task), so the dashboard can tell that two batches ran the same configuration and treat their differences as run-to-run noise.

---

## 10. Improvement loop

Mostly planned. Nodes say what exists in code today.

```mermaid
flowchart TD
    RUN["AgentRuntime.run<br/>built"] --> TR[("TraceStore<br/>built")]
    TR --> DIAG["Diagnose: first divergent step<br/>vs reference (X1 to X3)<br/>planned, week 3"]:::planned
    REFT["Reference trajectory: passing<br/>attempt, k = improve.reference_attempts<br/>planned, week 3"]:::planned --> DIAG
    DIAG --> CLU["Cluster by bucket: tool_usage,<br/>reasoning, planning, one_off<br/>min size improve.min_cluster_size<br/>planned, week 3"]:::planned
    CLU --> REFL["Reflector proposes memory item or skill<br/>model models.reflector, planned, week 3<br/>client built, model is CHANGE_ME"]:::planned
    REFL --> G1{"Gate 1 quality<br/>check_quality<br/>built, not yet wired"}
    G1 -- fail --> REJ["Rejected, decision logged (G4)<br/>planned, week 4"]:::planned
    G1 -- pass --> G2{"Gate 2 regression + target gain (G2, G3)<br/>planned, week 4"}:::planned
    G2 -- fail --> REJ
    G2 -- pass --> MEM[("MemoryStore.apply<br/>new store version<br/>built")]
    CUR["Curator: merge, decay<br/>planned, week 4"]:::planned --> MEM
    MEM --> RET["MemoryStore.search top-k<br/>agent.retrieval_top_k<br/>built, not yet wired"]
    RET --> RM["render_memory within<br/>agent.memory_token_budget<br/>built"]
    RM --> RUN
    classDef planned stroke-dasharray: 5 5,stroke:#888,fill:#f6f6f6,color:#444
    L1["built"]
    L2["planned"]:::planned
```

Gate 1 (`gates/quality.py`) runs four checks and always runs all of them: `size` (`gates.max_item_chars`), `not_duplicate` (`gates.near_duplicate_jaccard`), `no_literals` (forbidden literals plus IPv4, GUID and timestamp patterns), `no_gold_leak` (`gates.gold_sql_ngram` consecutive tokens). "Malformed" is enforced earlier by the `MemoryItem` model (a skill needs a `sql_template` whose placeholders match `params`).

Key decisions: updates come from failure clusters, not single failures, and `one_off` never triggers an update alone (X5). Gate 2 accepts only if the regression-set pass count does not drop and the target cluster gains at least one pass (G3). Config keys for the loop already exist under `improve:` and `gates:`.

---

## 11. Evaluation design

The test split is a **dataset holdout**: whole datasets are reserved, so no test task shares an attack recording with anything the agent learns from or the gates check (`tasks/splits.json`, 40 tasks).

```mermaid
flowchart LR
    subgraph LD["5 learning datasets"]
        direction TB
        D1["psh_lsass_memory_dump_comsvcs"]
        D2["empire_launcher_vbs"]
        D3["empire_schtasks_creation_standard_user"]
        D4["covenant_installutil"]
        D5["covenant_psremoting_command"]
    end
    subgraph HD["2 held-out datasets"]
        direction TB
        H1["empire_uac_shellapi_fodhelper"]
        H2["empire_shell_net_local_users"]
    end
    LD --> LS["learning: 20 tasks<br/>6 easy, 9 medium, 5 hard<br/>agent learns from these"]
    LD --> RS["regression: 9 tasks<br/>3 easy, 4 medium, 2 hard<br/>Gate 2 only, never learned from"]
    HD --> TS["test: 11 tasks<br/>4 easy, 4 medium, 3 hard<br/>final numbers only"]
```

| Mode | Memory | Learning | State |
|---|---|---|---|
| Baseline | none | off | **built**: `run --mode baseline`. `RunMode` has only `baseline` |
| Learn | grows | on, learning stream | planned, weeks 3 and 4 (`Mode` already allows `learn`) |
| Frozen | final store from Learn | off | planned, week 5 (`Mode` already allows `frozen`) |

Headline metrics (PRD 9.2, planned for week 5 unless noted): held-out pass rate Frozen vs Baseline (main claim); learning curve; regression rate (target 0); efficiency (steps and tokens per passing task). Ablations planned: gates off, clustering off, lessons only / skills only, no reference trajectory. Baseline numbers are produced today by `report`. Compare modes on the same split only; the test tier mix differs a little from the learning mix.

### Snapshot: baseline-v2 and baseline-v2b (2026-11-03), the current baseline

Same agent, prompt (`v1`), config and model as v1 (`huntloop-qwen3-8b`, `num_ctx` 16384, temperature 0, seed 0, thinking off, 15 steps maximum). The only change is the log schema: `process_name` now holds the file name and `process_path` the full path (section 5), with 18 gold queries updated to return the path. Every gold result hash is unchanged. `baseline-v2b` is a second run of the same configuration to measure noise.

| Group | v1 (old schema) | v2 | v2b |
|---|---|---|---|
| **Overall** | 15/40 = 37.5% | **11/40 = 27.5%** | 11/40 = 27.5% |
| learning / regression / test | 8/20, 4/9, 3/11 | 6/20, 2/9, 3/11 | 6/20, 2/9, 3/11 |
| easy / medium / hard | 5/13, 10/17, 0/10 | 5/13, 6/17, 0/10 | 5/13, 6/17, 0/10 |
| `step_limit` outcomes | 4 | 7 | 7 |
| Mean steps per task | 4.5 | 5.5 | 5.5 |

- **Noise floor:** v2 and v2b have 0 outcome flips, and 38 of 40 tasks made identical tool calls. Of the two that differ, one is only JSON key order; the other (`cred_access_005`) took a different first query and still ended in `step_limit`.
- **v1 to v2:** four passes were lost (`cred_access_003`, `cred_access_004`, `def_evasion_002`, `def_evasion_004`), none gained, and four failing tasks changed outcome. Only `persistence_004` clearly traces to the schema fix (the agent's `process_name = 'schtasks.exe'` filter now finds the row). The other changes come from a longer schema summary in the prompt, which is a perturbation, not a meaning change: the first query of several tasks that do not use these columns also changed. A learning gain should be compared with this prompt-sensitivity (about 4 passes of 40), not only with the 0-flip rerun noise.

### Snapshot: baseline-v1 (2026-11-03), before the schema fix

`python -m huntloop report --batch baseline-v1`. Actor `huntloop-qwen3-8b` (`qwen3:8b`, `num_ctx` 16384, temperature 0, seed 0, thinking off), prompt version `v1`, 15 steps maximum.

| Group | Pass rate |
|---|---|
| **Overall** | **15/40 = 37.5%** |
| learning / regression / test | 8/20 = 40.0% / 4/9 = 44.4% / 3/11 = 27.3% |
| easy / medium / hard | 5/13 = 38.5% / 10/17 = 58.8% / 0/10 = 0.0% |

| Dataset | Pass rate |
|---|---|
| covenant_installutil | 4/6 = 66.7% |
| covenant_psremoting_command | 3/6 = 50.0% |
| psh_lsass_memory_dump_comsvcs | 2/5 = 40.0% |
| empire_launcher_vbs | 2/6 = 33.3% |
| empire_uac_shellapi_fodhelper (test) | 2/6 = 33.3% |
| empire_shell_net_local_users (test) | 1/5 = 20.0% |
| empire_schtasks_creation_standard_user | 1/6 = 16.7% |

Outcomes: `passed` 15, `wrong_result` 21, `step_limit` 4, `submit_sql_error` 0, `context_budget` 0, `llm_error` 0. Mean per task: 4.5 steps, 16,912 tokens (prompt 16,700, completion 212), 47.6 s wall. Total wall time 31m 46s.

---

## 12. Key decisions

| Decision | Reason | Alternative rejected |
|---|---|---|
| SQLite everywhere, no server | Nothing to run; each dataset is one file; read-only access is a file mode; stores can be opened in any viewer | A database server (the related ExCyTIn-Bench uses MySQL and Docker) |
| Learn in text (memory items and skills), not weights | Inspectable, versioned, rollbackable, no GPU, works with a local model (PRD 4.2) | Fine-tuning or RL |
| Verify by executing and comparing result rows, not SQL text | Many different queries are right; `verify` receives rows only, so it cannot leak gold SQL (V3); `validate-tasks` pins each gold result with a hash | Matching the SQL string or its parse tree |
| Verifier compares rows as multisets and ignores column names | Catches stray duplicate rows and wrong row counts; the prompt tells the model to return exactly the asked columns | Comparing as sets (hides missing `DISTINCT`) |
| Dataset holdout for the test split | A random task split would leave the same hosts, guids, paths and command lines in learning and test, so gains could be memorized literals | Random or per-tier split inside datasets |
| `ollama/Modelfile` sets `num_ctx 16384` and `temperature 0` | Ollama defaults to a 4k context below 24 GB VRAM and the OpenAI-compatible API cannot change it; `models.actor.context_tokens` must match, and the runtime stops with `context_budget` instead of overflowing | Using the default 4k context |
| Thinking off through `reasoning_effort: "none"` (`thinking_control: ollama`) | Checked live on Ollama 0.40.14: `think: false` is ignored on `/v1/chat/completions`, `reasoning_effort: "none"` works (4 tokens instead of 600 with empty content) | Leaving thinking on and stripping it afterwards (slow, and spends the reply budget) |
| `@timestamp` fallback for hosts with no Sysmon offset | Security events carry local time only; a host with no Sysmon records (the domain controller in 3 datasets) has no offset to learn. `@timestamp` is true UTC, a second or two late, and is counted in the load report | Treating local time as UTC (silently wrong) or dropping those events |
| Split image paths into `process_name` (file name) and `process_path` (full path) | A small model filtered on `process_name = 'schtasks.exe'` and got 0 rows because the column held `C:\Windows\System32\schtasks.exe` (baseline-v1 trace `persistence_004`). Names are what hunters filter on; paths are what answers return; both stay available | Keeping full paths in `process_name` and relying on `LIKE '%name'` |
| Deterministic database builds | `event_id` and gold result hashes stay stable; same input gives a byte-identical file (D2) | Insertion order or load-time values |
| Memory store keeps every item version and store version | Rollback is a new version, never a delete; every run can name the exact store it used | Overwriting items in place |
| Reasoning kept in `thought`, never replayed | Keeps the context small and the history identical with thinking on or off | Sending reasoning back as assistant history |

---

## 13. Repo map

| Path | Responsibility | PRD IDs |
|---|---|---|
| `config/default.yaml` | All limits, paths, thresholds and model settings | tech stack: Config |
| `config/datasets.yaml` | Dataset manifest: id, tactic, repo path, SHA-256 | D1 |
| `ollama/Modelfile` | `qwen3:8b` with `num_ctx 16384`, temperature 0 | tech stack: actor model |
| `src/huntloop/config.py` | Typed, strict config loading | tech stack: Config |
| `src/huntloop/data/download.py` | Fetch, hash check, safe extract | D1 |
| `src/huntloop/data/loader.py` | JSON to normalized, deterministic SQLite | D1, D2 |
| `src/huntloop/data/schema.py` | Table definitions and indexes | D1, D2 |
| `src/huntloop/tasks/models.py` | `Task`, `Splits`, file helpers | D4 |
| `src/huntloop/tasks/validate.py` | Run gold SQL, check hashes and splits | D3, D4 |
| `tasks/tasks.jsonl`, `tasks/splits.json` | 40 pilot tasks and fixed splits | D3, D4 |
| `src/huntloop/tools/sql.py` | `ReadOnlyDatabase`, `schema_summary` | A2, A3, D5 |
| `src/huntloop/verify.py` | Compare rows, precision/recall/F1, result hash | V1, V2, V3 |
| `src/huntloop/agent/runtime.py` | Loop, outcomes, context budget | A1, A3, A4, O1 |
| `src/huntloop/agent/prompt.py` | System prompt, `PROMPT_VERSION`, `render_memory` | A4 |
| `src/huntloop/agent/tools.py` | Tool specs and execution, result formatting | A2, A3 (C4) |
| `src/huntloop/agent/batch.py` | Task selection, resume, `report` text | I1, 9.2 (baseline part) |
| `src/huntloop/llm/client.py` | OpenAI-compatible client: tools, seed, thinking | tech stack: LLM client |
| `src/huntloop/traces/store.py` | Runs and steps, JSONL export | O1, O2, O3 |
| `src/huntloop/memory/models.py` | `MemoryItem` (lesson or skill) | U1, U3, section 8 |
| `src/huntloop/memory/store.py` | Versioned store, FTS5 search, rollback | M1, M2, M3 |
| `src/huntloop/gates/quality.py` | Gate 1 | G1 |
| `src/huntloop/cli.py`, `__main__.py` | Commands: `download`, `load-data`, `schema`, `sql`, `validate-tasks`, `run`, `report`, `export-dashboard`, `list-memory`, `rollback`, `show-trace` | I1 |
| `tests/` | Offline tests, coverage gate 85% | tech stack: Tests |
| `scripts/check.ps1`, `.github/workflows/ci.yml`, `.pre-commit-config.yaml` | Lint, format, types, tests | n/a |
| `docs/` | PRD, this document, research reference, task review table | n/a |
| `data/`, `runs/` (gitignored) | Raw logs and per-dataset DBs; trace and memory store | n/a |
| *planned* diagnoser, clusterer, reflector | Week 3 | X1 to X5, U1, U2 |
| *planned* Gate 2, curator, `use_skill` | Week 4 | G2 to G5, U4, U5, A5 |
| `src/huntloop/dashboard/` | Snapshot models (`models.py`) and the read-only exporter (`exporter.py`) | I3, I4, O2 |
| `web/` | Static dashboard: React, TypeScript, Vite, Tailwind. It validates the snapshot with zod and keeps no logic of its own beyond display and comparison | I3, I4, I5 |
| `docs/screenshots/` | Screenshots of every screen at 1440 and 390 px | n/a |
| *planned* eval runner modes, memory and gates screens | Weeks 3 to 5 | I1 (`eval`), I2, I3 |
