# Self-Learning Agents: Reference Document

> Personal learning project. Research base for the PRD.
> Compiled: 30 Oct 2026. All numbers below are taken from the paper abstracts, proceedings pages or official repos linked next to them. Vendor-reported numbers are marked as such.
> Updated: 30 Oct 2026. Added the Self-Evolving Agent Harness as the target reference architecture (Section 4), and aligned the loop, design decisions and pitfalls to it.

---

## 0. How to use this doc

1. Read Section 1 to get the mental model.
2. Follow the reading order in Section 2 (it goes simple to complex).
3. Use Section 3 as the catalog. Every entry has: what it is, the proven result, what to borrow for this project.
4. Section 4 is the target architecture for the build. Every block is mapped back to the research in Section 3.
5. Sections 6 and 7 are the inputs for the PRD. Add your own notes in Section 9.

---

## 1. Mental model: what "self-learning" actually means for an LLM agent

A self-learning (also called self-evolving or self-improving) agent gets better at its tasks over time from its own experience, without a human rewriting it each time.

The two big surveys organize the field around three questions. Use these as the design axes for the project.

| Axis | Options | Examples |
|---|---|---|
| **What evolves** | Context / memory, skills / tools, prompts, the agent's own code, model weights | ACE, ReasoningBank (memory); Voyager (skills); GEPA (prompts); DGM (code); RL fine-tuning (weights) |
| **When it evolves** | Within a task (retry loop) or across tasks (carry lessons forward) | Reflexion (within, across trials); ExpeL, AWM (across tasks) |
| **What signal drives it** | Environment / execution feedback, verifier or tests, LLM self-judge, human feedback | Voyager (exec errors + self-verify); ReasoningBank (self-judge); DGM (benchmark score) |

**Key point for this project:** almost all of the proven work since 2023 improves the agent **without touching model weights**. Learning lives in text (memory items, playbooks, skills, prompts) or code. That makes it doable on a CPU machine with API or local models. Weight-update methods (RL, SFT) are out of scope for a personal CPU-only build.

### The common loop (every method below is a variation of this)

```mermaid
flowchart LR
    T[New task] --> R[Retrieve relevant memory / skills]
    R --> A[Act: agent runs with tools]
    A --> O[Observe: log full trace]
    O --> E[Evaluate: tests, env feedback, or LLM judge]
    E --> F[Diagnose: where did it go wrong, and is it a pattern]
    F --> D[Propose update: lesson, skill or prompt edit]
    D --> G{Gates: quality + no regression}
    G -- Accept --> S[(Memory / Skill store, versioned)]
    G -- Reject --> X[Discard, keep trace for later]
    S --> R
```

The two steps the older papers skip, and the harness in Section 4 adds, are **Diagnose** (find the exact failing step and group failures by root cause) and **Gates** (an update only lands if it does not break what already works).

---

## 2. Suggested reading order

| # | Read | Why at this point |
|---|---|---|
| 1 | Self-Refine | Simplest possible self-improvement loop, one model, no memory |
| 2 | Reflexion | Adds episodic memory of failures across retries |
| 3 | ExpeL | First cross-task "learn insights from many tasks" agent |
| 4 | Voyager | Skill library as executable code, plus automatic curriculum |
| 5 | Agent Workflow Memory | Reusable workflows induced from past successes |
| 6 | ReasoningBank | Learns from failures too, structured memory items |
| 7 | ACE | How to stop the memory from degrading over time |
| 8 | GEPA (+ DSPy) | Offline optimization of prompts / skills from traces |
| 9 | Memento | Case-based memory framed as RL over retrieval |
| 10 | Darwin Gödel Machine | Agent that rewrites its own code (the "advanced" end) |
| 11 | Surveys | Fill gaps, find more papers |

---

## 3. Reference catalog

### 3.1 Surveys (start points, read selectively)

**A Survey of Self-Evolving Agents: What, When, How, and Where to Evolve on the Path to ASI**
- Paper: https://arxiv.org/abs/2507.21046 (published in TMLR, Jan 2026)
- Paper list repo: https://github.com/CharlesQ9/Self-Evolving-Agents
- Organizes the field by what / when / how to evolve, and covers evaluation benchmarks for self-evolving agents.
- Borrow: the taxonomy (Section 1 above) and the benchmarks section when picking an eval setup.

**A Comprehensive Survey of Self-Evolving AI Agents: A New Paradigm Bridging Foundation Models and Lifelong Agentic Systems**
- Paper: https://arxiv.org/abs/2508.07407
- Proposes a unified feedback-loop framework for self-evolving systems and reviews techniques per agent component, plus evaluation, safety and ethics.
- Borrow: the component-wise view (which part of the agent each technique targets).

---

### 3.2 Foundations: verbal self-improvement (no memory store yet)

**Self-Refine: Iterative Refinement with Self-Feedback** (NeurIPS 2023)
- Paper: https://arxiv.org/abs/2303.17651
- Idea: one LLM generates, critiques its own output, then refines. Repeat until a stop condition.
- Proven: across 7 tasks, about 20% absolute improvement on average over one-shot generation (GPT-3.5, ChatGPT, GPT-4).
- Borrow: the generate → feedback → refine inner loop. Cheapest baseline to implement first.

**Reflexion: Language Agents with Verbal Reinforcement Learning** (NeurIPS 2023)
- Paper: https://arxiv.org/abs/2303.11366
- Code: https://github.com/noahshinn024/reflexion
- Idea: after a failed attempt, the agent writes a natural-language reflection and stores it in an episodic memory buffer used on the next trial. Feedback can be scalar or text, external or self-generated.
- Proven: 91% pass@1 on HumanEval vs 80% for GPT-4 at the time; +22% absolute on ALFWorld in 12 learning steps; +20% on HotPotQA.
- Borrow: the Actor / Evaluator / Self-Reflection split. Watch out: weak or flaky self-generated tests break the loop (the paper notes this on MBPP).

---

### 3.3 Experience memory: learn across tasks

**ExpeL: LLM Agents Are Experiential Learners** (AAAI 2024)
- Paper: https://arxiv.org/abs/2308.10144
- Prompts / project page: https://andrewzh112.github.io/#expel
- Idea: three stages. (1) Collect success and failure trajectories on training tasks. (2) Extract cross-task insights in natural language. (3) At inference, use the insights plus recalled successful trajectories. No gradient updates.
- Proven: consistently beats ReAct and Act baselines on HotpotQA, ALFWorld and WebShop, and improves as experience accumulates.
- Borrow: separate "insights" (general rules) from "examples" (concrete past trajectories). Store both.

**Agent Workflow Memory (AWM)** (ICML 2025)
- Paper: https://arxiv.org/abs/2409.07429
- Code: https://github.com/zorazrw/agent-workflow-memory
- Idea: induce reusable sub-routines ("workflows") from past trajectories and feed the relevant ones to the agent. Works offline (from training examples) or online (from its own successful runs, no supervision).
- Proven: +51.1% relative success on WebArena and +24.6% relative on Mind2Web over baselines, with fewer steps per solved task. Online AWM stays ahead by 8.9 to 14.0 absolute points as train/test distribution gap widens.
- Borrow: store sub-task level workflows, not whole-task scripts. That granularity is what makes them reusable.

**ReasoningBank: Scaling Agent Self-Evolving with Reasoning Memory** (ICLR 2026, Google)
- Paper: https://arxiv.org/abs/2509.25140
- Code: https://github.com/google-research/reasoning-bank
- Idea: distill generalizable reasoning strategies from both successful and failed runs, judged by the agent itself (no ground-truth labels). Memory item = title + description + content. Retrieve → act → judge → extract → consolidate. Adds MaTTS (memory-aware test-time scaling): run several attempts per task and contrast them to write better memories.
- Proven: beats memory baselines that store raw trajectories or success-only routines on WebArena, Mind2Web and SWE-Bench-Verified, improving both success and efficiency.
- Borrow: the memory item schema and learning from failures. Caveat noted by the authors: dependence on the LLM judge for correctness.

**Memento: Fine-tuning LLM Agents without Fine-tuning LLMs** (arXiv 2025, UCL / SUSTech)
- Paper: https://arxiv.org/abs/2508.16153
- Code: https://github.com/Agent-on-the-Fly/Memento
- Idea: planner + tool executor + a growing Case Bank of past trajectories with success / failure labels. Retrieval of cases is treated as a policy that improves from feedback (memory-augmented MDP).
- Proven: top-1 on GAIA validation (87.88% Pass@3) and 79.40% on the test set; case memory adds 4.7 to 9.6 absolute points on out-of-distribution tasks.
- Borrow: framing retrieval itself as something that learns (which cases actually helped).

**ACE: Agentic Context Engineering: Evolving Contexts for Self-Improving Language Models** (ICLR 2026, Stanford / SambaNova and collaborators)
- Paper: https://arxiv.org/abs/2510.04618
- Code: https://github.com/ace-agent/ace (AppWorld version: https://github.com/ace-agent/ace-appworld)
- Idea: treat the context as an evolving "playbook". Three roles: Generator, Reflector, Curator. Updates are structured and incremental (add / edit bullets), never a full rewrite. Builds on Dynamic Cheatsheet.
- Names two failure modes worth designing against: **brevity bias** (summaries drop domain detail) and **context collapse** (repeated rewriting erodes knowledge).
- Proven: +10.6% on agent benchmarks and +8.6% on finance over strong baselines, with lower adaptation latency and cost. Works from execution feedback without labels. On AppWorld it matches the top production agent on average using a smaller open-source model.
- Borrow: the Generator / Reflector / Curator split and delta-style updates. This is probably the single most relevant paper for the build.

---

### 3.4 Skill libraries: learn reusable procedures

**Voyager: An Open-Ended Embodied Agent with Large Language Models** (NVIDIA / Caltech, TMLR 2024)
- Paper: https://arxiv.org/abs/2305.16291
- Project: https://voyager.minedojo.org
- Idea: (1) automatic curriculum proposes the next task based on current skills; (2) skill library of verified executable code, indexed by embedding of its description; (3) iterative prompting using env feedback, execution errors and self-verification.
- Proven (Minecraft): 3.3x more unique items, 2.3x longer distances, tech tree milestones up to 15.3x faster than prior SOTA; reuses its skill library to solve unseen tasks in a new world.
- Ablations worth remembering: removing self-verification dropped discovered items by 73%; GPT-4 got 5.7x more unique items than GPT-3.5 for code generation. Model quality and a good verifier matter a lot.
- Borrow: only commit a skill after it is verified; skills as code; curriculum for exploration.

**Agent Skills open standard (SKILL.md)**
- Spec: https://agentskills.io
- Developed by Anthropic and released as an open standard; a skill is a folder with a `SKILL.md` plus optional scripts and references, loaded on demand (progressive disclosure).
- Borrow: use this format as the on-disk representation for learned skills, so the output is portable to other agents.

**Hermes Agent (Nous Research, MIT)**
- Repo: https://github.com/NousResearch/hermes-agent
- Open-source agent that ships a built-in learning loop: creates skills from experience, improves them during use, agent-curated memory, FTS5 session search with LLM summarization for cross-session recall. Compatible with the agentskills.io standard.
- Borrow: a working, inspectable reference implementation of "skills as plain markdown files + search over past sessions". Good to read the code before designing storage.

---

### 3.5 Prompt / program optimization from traces (offline learning)

**GEPA: Reflective Prompt Evolution Can Outperform Reinforcement Learning** (UC Berkeley / Stanford / Databricks / MIT)
- Paper: https://arxiv.org/abs/2507.19457
- Code: https://github.com/gepa-ai/gepa (also available in DSPy as `dspy.GEPA`)
- Idea: run the system, read full traces (reasoning, tool calls, errors), reflect in natural language, propose prompt edits, keep a Pareto front of candidates that each win on some examples.
- Proven: across four tasks, beats GRPO by 10% on average and up to 20% while using up to 35x fewer rollouts; beats MIPROv2 by over 10% across two LLMs. Experiments include Qwen3 8B, so it is tested on a small open model.
- Practitioner caveat (Decagon production report): the **reflection** model must be strong. GPT-4o-mini as reflector produced no useful evolution; GPT-4.1 / Claude class models gave gains.
- Borrow: Pareto selection to avoid locking into one "best" prompt; use a strong model only for the reflection step.

**DSPy**
- Repo: https://github.com/stanfordnlp/dspy
- Framework where prompts are parameters optimized against a metric. GEPA is one of its optimizers.
- Borrow: define each agent step as a module with a metric so it can be optimized later.

**Hermes Agent Self-Evolution (Nous Research)**
- Repo: https://github.com/NousResearch/hermes-agent-self-evolution
- Uses DSPy + GEPA to evolve Hermes skills (SKILL.md), with tool descriptions and system prompts planned next. Variants must pass constraint gates (tests, size limits, benchmarks) before being proposed as a PR. No GPU training, only API calls.
- Borrow: the guardrail pattern. A learned change only lands if it passes gates, and lands as a reviewable diff.

---

### 3.6 Self-modifying code (advanced end, read for ideas)

**Darwin Gödel Machine: Open-Ended Evolution of Self-Improving Agents** (Sakana AI / UBC, Jeff Clune lab)
- Paper: https://arxiv.org/abs/2505.22954
- Code: https://github.com/jennyzzt/dgm
- Blog: https://sakana.ai/dgm/
- Idea: a coding agent edits its own codebase; each variant is validated empirically on a benchmark; an archive of all variants enables open-ended exploration. Foundation model stays frozen.
- Proven: SWE-bench 20.0% → 50.0%, Polyglot 14.2% → 30.7%. Ablations show both self-improvement and the archive are needed. Run with sandboxing and human oversight.
- Borrow: keep an archive of agent versions, not just the latest; always sandbox self-modification. Cost is high because every variant needs a full eval.

**OpenEvolve (open-source AlphaEvolve implementation)**
- Repo: https://github.com/algorithmicsuperintelligence/openevolve (MIT, `pip install openevolve`)
- Evolutionary coding agent: LLM proposes code changes, an evaluator scores them, MAP-Elites keeps a diverse population. Works with any OpenAI-compatible endpoint including local models. Reports replicating the AlphaEvolve circle packing result.
- Borrow: the evaluator interface (return metrics plus artifacts like stderr) if the agent ever learns code-level skills.

---

### 3.7 Memory infrastructure (building blocks, not learning methods by themselves)

**Letta (formerly MemGPT)**
- Repo: https://github.com/letta-ai/letta
- Agents edit their own memory blocks via tools. **Sleep-time agents** run in the background and rewrite the main agent's memory between tasks, which moves memory work off the hot path (lower latency, more tokens).
- Sleep-time compute paper reports roughly 5x less test-time compute at matched accuracy on its stateful math benchmarks.
- Borrow: do consolidation / curation "offline" in a background step, not inside the task loop.

**Mem0**
- Paper: https://arxiv.org/abs/2504.19413
- Memory layer that extracts and retrieves salient facts instead of replaying full history. Vendor-reported: much lower p95 latency than full-context (1.44s vs 17.12s) on LOCOMO.
- Borrow: useful if the project also needs user/fact memory. Note it is mainly conversational fact memory, not procedural "how to do tasks better" memory.

---

## 4. Reference architecture: the Self-Evolving Agent Harness

> Source: infographic "The Self-Evolving Agent Harness: an agent that fixes its own failures, without breaking what works". Framework credited to Rakesh Gohel (@rakeshgohel01), adapted and shared by @techwith_ram. This is a social media design sketch, not a peer-reviewed paper and it reports no results. It is used here as the target shape of the system. Every block below is mapped to the research in Section 3, which is where the evidence comes from.

### 4.1 What the diagram shows

The diagram reads top to bottom: **perceive, think, plan, protect, observe, improve**. It has two loops running together:

- **Runtime loop** (solving a task): Input → Perception Layer → Reasoning Engine → "Can answer directly?". If yes, output. If no, the Planning Module breaks the goal into sub-tasks (Step 1 → Step 2 → Step 3) and execution continues. Results go through a "Goal achieved?" check. If yes, output. If no, a re-reasoning signal goes back to the Reasoning Engine.
- **Improvement loop** (getting better over time): every run flows into the Observability Layer → Self-Improvement Loop proposes a candidate update → Protected Competence gates decide accept or reject → accepted updates change the agent. Precise Error Signals and Real Generalization feed diagnosis back into the Reasoning Engine.

The diagram's legend defines four kinds of signal moving through the system at the same time. These are a useful starting point for the trace schema:

| Signal | Carries |
|---|---|
| Task and trace flow | Input, reasoning, traces into observability |
| Decisions and diagnosis | Routing choices, error signals, the improvement cycle |
| Re-reasoning signals | Feedback back to the reasoning engine from goal checks and generalization |
| Results and outputs | Plans, results, accepted updates, final output |

```mermaid
flowchart TD
    subgraph Runtime[Runtime loop]
        IN[Input] --> PER[Perception Layer]
        PER --> RE[Reasoning Engine / LLM<br/>CoT, ReAct, Plan-and-Execute]
        RE --> CA{Can answer directly?}
        CA -- Yes --> OUT[Output]
        CA -- No --> PL[Planning Module<br/>goal to sub-tasks]
        PL --> EX[Execute sub-tasks]
        EX --> GA{Goal achieved?}
        GA -- Yes --> OUT
        GA -- No, re-reason --> RE
    end

    subgraph Improve[Improvement loop]
        OBS[Observability Layer<br/>full traces + outcomes]
        PES[Precise Error Signals<br/>first divergence: tau_fail vs tau_ref]
        GEN[Real Generalization<br/>cluster failures by root cause]
        SIL[Self-Improvement Loop<br/>propose candidate update]
        G1{Gate 1: Quality}
        G2{Gate 2: Performance}
        CK[(Update checkpoints<br/>versioned, rollback)]
        OBS --> PES --> GEN --> SIL --> G1
        G1 -- Pass --> G2
        G1 -- Fail --> REJ[Reject]
        G2 -- Pass --> CK
        G2 -- Fail --> REJ
    end

    EX --> OBS
    OUT --> OBS
    CK -- accepted update --> RE
    CK -- accepted update --> PL
```

### 4.2 Block by block, mapped to the research

| Block | What it does (per the diagram) | Research it maps to | v1 decision |
|---|---|---|---|
| **Perception Layer** | Takes the input and turns it into a task the agent can reason over | Voyager's agent state in the prompt | Keep simple: task parser plus current environment state |
| **Reasoning Engine / LLM** | Chain-of-Thought, ReAct or Plan-and-Execute. Runs task → execute → trajectory → evaluate | ReAct, Reflexion actor | In v1 |
| **Planning Module** | When the agent cannot answer directly, breaks the goal into ordered sub-tasks | AWM sub-task workflows, Voyager curriculum | In v1, basic decomposition |
| **Observability Layer** | Records every run: input, reasoning, tool calls, outputs, scores. Everything in the improvement loop reads from here | GEPA reads full traces; Hermes session search | **Build first.** Nothing else works without it |
| **Precise Error Signals** | Lines up a failed trajectory (τ_fail) against a reference trajectory (τ_ref) and finds the first step where they diverge. A terminal failure says what happened; reference alignment says where it broke. The result is fed back to the reasoning engine | ReasoningBank MaTTS (contrast successful vs failed attempts), GEPA trace reflection, Reflexion | In v1. Needs a source for τ_ref (see 4.3) |
| **Real Generalization** | Groups failed traces by root cause so fixes target systematic weaknesses, not single errors. Four buckets in the diagram: tool usage errors, reasoning mistakes, planning / premature stop, one-off case. Explicitly rejects shortcuts: hardcoded answers, leaked training data, prompt bloat. Only a fix that addresses the shared failure mode counts | ExpeL cross-task insights, ACE curator, AWM workflow induction | In v1, with the four buckets as a fixed taxonomy |
| **Self-Improvement Loop (Self-Update Unit)** | Self-rewrites prompts, tools and logic, and keeps update checkpoints | GEPA (prompts), Hermes self-evolution (skills), DGM (code, archive of versions) | v1: rewrite **memory items and skills only**. Prompts in v2. Tools and logic out of scope |
| **Protected Competence** | Every update must earn its way in: candidate harness update → Gate 1 quality → Gate 2 performance → accept or reject | Hermes self-evolution constraint gates; DGM empirical validation of every variant | **In v1.** This is the most important block |
| **Result: reliable self-evolution** | Validated updates, precise diagnosis, generalization, regression protection, adding up to trusted improvement | Outcome, not a component | Becomes the PRD success criteria |

### 4.3 Gaps in the diagram to close in the PRD

1. **Where τ_ref comes from.** First-divergence analysis needs a reference trajectory. Options: a gold solution, a successful run of the same task (run several attempts in parallel, as in ReasoningBank MaTTS), or a past successful run of a similar task from memory. Without one, fall back to the terminal failure plus reflection (Reflexion style).
2. **No experience memory store.** In the diagram all learning goes into rewriting the harness (prompts, tools, logic). Most proven gains in Section 3 came from memory items and skills (ACE, ReasoningBank, AWM, ExpeL), which are cheaper and safer. Add a versioned memory / skill store as the main target of updates in v1.
3. **What the gates actually check.** The diagram names the gates but not their tests. Proposal to settle in the PRD:
   - Gate 1 (quality): update is well formed, under a size limit, not a duplicate, and has no shortcut patterns (hardcoded answers, task specific leakage, bloat).
   - Gate 2 (performance): no drop on a fixed regression set of tasks the agent already solves, and a gain on the failure cluster the update targets. Scored on tasks it did not learn from.
4. **Gate cost.** Every candidate means re-running the regression set. Batch updates and keep the regression set small but representative.
5. **Accept threshold and rollback trigger.** How much gain counts as a pass, and what triggers a rollback to the last checkpoint if live performance drops later.

---

## 5. Side-by-side comparison

| Method | What it learns | Learning signal | Needs labels? | Compute profile | Fit for CPU-only personal build |
|---|---|---|---|---|---|
| Self-Refine | Better output for one task | Self-feedback | No | Few extra calls per task | High |
| Reflexion | Lessons from failed trials | Env / tests + reflection | No | Retries per task | High |
| ExpeL | Insights + example trajectories | Success / failure | No (needs task outcome) | Training phase + inference | High |
| AWM | Reusable workflows | Successful runs | No (online mode) | Low | High |
| ReasoningBank | Strategy memory items | Self-judge | No | Low; MaTTS multiplies calls | High |
| Memento | Case bank + retrieval policy | Task outcome | No | Moderate | Medium |
| ACE | Evolving playbook | Execution feedback | No | Low, incremental | High |
| Voyager | Code skills + curriculum | Exec errors + self-verify | No | Moderate, needs strong coder model | Medium (needs an environment) |
| GEPA / DSPy | Prompts / skill text | Metric + traces | Needs an eval set | Offline batches | High (API reflection model) |
| DGM / OpenEvolve | Agent or program code | Benchmark score | Needs an evaluator | High (many full evals) | Low to medium |

---

## 6. Design decisions to settle in the PRD

These are the open choices the research and the harness in Section 4 point to. Answer them before writing requirements. The harness block each one belongs to is in brackets.

1. **Task domain and environment** [Perception]. Learning needs a repeatable stream of tasks with checkable outcomes. Options: coding tasks with unit tests, a web / API task sandbox, CLI / file tasks, or a game env. The domain decides the evaluator.
2. **Success signal** [Goal achieved check]. Hard verifier (tests, exact match, exit code) vs LLM judge. Hard verifiers are far more reliable (see Reflexion MBPP note, ReasoningBank caveat). Prefer at least one hard signal.
3. **Runtime reasoning pattern** [Reasoning Engine, Planning Module]. ReAct vs Plan-and-Execute, and the rule for "can answer directly" vs "decompose into sub-tasks".
4. **Trace schema** [Observability]. What every run records: input, plan, each step's reasoning and tool call, tool output, final output, score, timing, which memory items were retrieved. Use the four signal types in 4.1 as the starting categories. Storage format and how traces are queried.
5. **Reference trajectory source** [Precise Error Signals]. Gold solution, parallel attempts, or a past success from memory (see 4.3 gap 1). And how "first divergence" is computed: step-by-step LLM comparison or rule based.
6. **Failure taxonomy and clustering** [Real Generalization]. Start with the four buckets (tool usage, reasoning, planning / premature stop, one-off). How a trace gets labelled, and how many failures in a bucket trigger an update. One-offs never trigger an update on their own.
7. **What evolves (v1 scope)** [Self-Improvement Loop]. Recommended v1: memory items + skills (text). Prompt evolution (GEPA) in v2. Tool and logic rewrites out of scope.
8. **Memory unit schema** [Self-Improvement Loop]. e.g. ReasoningBank style `{title, description, content}` plus fields for failure bucket, source traces, outcome, usage count, last used, helpfulness score, version.
9. **Update style** [Self-Improvement Loop]. Incremental delta edits (ACE) vs full rewrite. Research says incremental, to avoid context collapse.
10. **Retrieval** [Reasoning Engine input]. Embedding similarity, keyword (FTS5 like Hermes), or hybrid. Top-k and token budget.
11. **Gate definitions** [Protected Competence]. Exact checks for Gate 1 (quality) and Gate 2 (performance), the regression set, the accept threshold (see 4.3 gaps 3 to 5).
12. **Checkpoints and rollback** [Update checkpoints]. Every accepted update is a new version. What triggers a rollback, and how many versions are kept.
13. **Curation** [Self-Improvement Loop]. When to merge duplicates, decay unused items, delete harmful ones. Online or background (Letta sleep-time pattern).
14. **Model split**. Which model acts, which diagnoses, which proposes updates. Evidence says the diagnosis / reflection model should be the strongest available; the actor can be smaller or local.
15. **Evaluation protocol**. At minimum: same task set run (a) with no memory, (b) with memory frozen, (c) with learning on. Plot success rate vs number of tasks seen (learning curve). Hold out a test split the agent never learns from. Also track regression rate (previously solved tasks that start failing).
16. **Sandboxing**. Any generated code or tool execution runs isolated.

---

## 7. Known pitfalls (from the sources)

- **Context collapse and brevity bias**: repeated summarize-and-rewrite of memory loses detail over time (ACE).
- **Weak reflector**: small models as the reflection / optimizer step can fail to produce useful updates (Decagon GEPA report; Voyager GPT-3.5 ablation).
- **Bad verifier = bad learning**: flaky self-generated tests or a lenient judge teach wrong lessons (Reflexion on MBPP; ReasoningBank judge dependence).
- **Fixing symptoms, not patterns**: an update written for one failed task overfits. Only fix failure modes that repeat across a cluster (harness Real Generalization block).
- **Shortcut hacks**: updates that pass by hardcoding answers, leaking eval data into memory, or bloating the prompt. Gate 1 must reject these (harness shortcut list).
- **Silent regressions**: an update fixes one failure cluster and breaks tasks that used to pass. Gate 2 regression set exists for this (harness Protected Competence block).
- **Memory bloat**: skills and memories pile up, duplicate and go stale without a curator.
- **Train/test leakage**: if the agent learns on the eval tasks, the learning curve is meaningless. Keep a held-out split.
- **Unsafe self-modification**: anything that edits its own code or runs generated code needs a sandbox and human review (DGM).

---

## 8. Quick link index

| Item | Paper | Code |
|---|---|---|
| Survey (what/when/how) | https://arxiv.org/abs/2507.21046 | https://github.com/CharlesQ9/Self-Evolving-Agents |
| Survey (comprehensive) | https://arxiv.org/abs/2508.07407 | |
| Self-Refine | https://arxiv.org/abs/2303.17651 | |
| Reflexion | https://arxiv.org/abs/2303.11366 | https://github.com/noahshinn024/reflexion |
| ExpeL | https://arxiv.org/abs/2308.10144 | https://andrewzh112.github.io/#expel |
| Agent Workflow Memory | https://arxiv.org/abs/2409.07429 | https://github.com/zorazrw/agent-workflow-memory |
| ReasoningBank | https://arxiv.org/abs/2509.25140 | https://github.com/google-research/reasoning-bank |
| Memento | https://arxiv.org/abs/2508.16153 | https://github.com/Agent-on-the-Fly/Memento |
| ACE | https://arxiv.org/abs/2510.04618 | https://github.com/ace-agent/ace |
| Voyager | https://arxiv.org/abs/2305.16291 | https://voyager.minedojo.org |
| Agent Skills spec | | https://agentskills.io |
| Hermes Agent | | https://github.com/NousResearch/hermes-agent |
| GEPA | https://arxiv.org/abs/2507.19457 | https://github.com/gepa-ai/gepa |
| DSPy | | https://github.com/stanfordnlp/dspy |
| Hermes Self-Evolution | | https://github.com/NousResearch/hermes-agent-self-evolution |
| Darwin Gödel Machine | https://arxiv.org/abs/2505.22954 | https://github.com/jennyzzt/dgm |
| OpenEvolve | | https://github.com/algorithmicsuperintelligence/openevolve |
| Letta / MemGPT | | https://github.com/letta-ai/letta |
| Mem0 | https://arxiv.org/abs/2504.19413 | |
| Self-Evolving Agent Harness (infographic) | Framework by Rakesh Gohel (@rakeshgohel01), shared by @techwith_ram | |

---

## 9. My notes

> Add your own observations, papers you find, and decisions here.

-
-
-
