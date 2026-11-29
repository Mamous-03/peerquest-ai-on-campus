# PeerQuest Architecture, Guardrails & Prompts Overview (`team11`)

> **Deliverable Coverage:** Level 2 · Prototype Coding (`Architecture diagram, screenshots, prompts overview`).  
> **Learning Architecture:** Implements our 4 core components (`1. AI Peer on Amazon Bedrock`, `2. Dreamer Feature`, `3. Performance Monitor`, and `Slide-to-Mission Engine`) to support first-year TUM CIT students and non-native speakers with plain-English explanations and active critical thinking during the semester.

---

## 1. System Architecture Diagram

```mermaid
flowchart LR
    User["Student Browser (Next.js 15 + React 19)<br/>My Quest · 3-4 Doors · Chase HUD · Agent Trace"] -->|REST JSON / Multipart PDF| API["FastAPI Orchestrator<br/>backend/service/main.py + backend/agent/orchestrator.py"]

    subgraph Guardrails["Deterministic Guardrails & Python Tools"]
        Inj["Input Sanitizer & Injection Check<br/>backend/grading/guardrails.py"]
        Ver["Python Execution Verifier<br/>backend/grading/verifier.py (step_budget=64)"]
        Tools["Tool Registry<br/>search_notes · run_tests · grade_answer · generate_exercise · schedule_review"]
        Parse["Slide & Exercise Parser (pypdf)<br/>backend/content/parser.py (10 MB upload cap)"]
    end

    API --> Guardrails

    subgraph AI["Three-Tier LLM Pipeline (Strict Pydantic v2)"]
        Prompts["Versioned Prompts in Git<br/>alex_peer.md · dreamer.md · exercise_gen.md"]
        Nova["Amazon Bedrock (eu-central-1)<br/>eu.amazon.nova-pro-v1:0 · eu.amazon.nova-lite-v1:0"]
        OR["OpenRouter Failover<br/>openai/gpt-4o-mini"]
        FB["Deterministic Demo Fallback"]
        Prompts --> Nova
        Nova -->|on error or limit| OR
        OR -->|on error or unset keys| FB
    end

    API --> AI
    AI -->|"enforce_peer_output locks conceded, conviction, stance"| API

    subgraph Storage["Persistence (AWS + Automatic Memory Fallback)"]
        DDB[("Amazon DynamoDB<br/>team11-peerquest-memory<br/>Profiles, Weaknesses, Dreams, Traces")]
        S3[("Amazon S3<br/>team11-peerquest-notes<br/>Uploaded Lectures & Study Notes")]
    end

    API --> DDB
    API --> S3
```

---

## 2. Agent Execution Loop (`plan -> act -> observe`)

Implemented in `backend/agent/orchestrator.py` (`AgentOrchestrator`, `DEFAULT_STEP_BUDGET = 6`):

1. **Plan:** Determine active mission (`warmup_check`, `peer_chat`, `bug_pin`, `verify_counterexample`, `pushback_defense`, `teach_concept`, `dream_consolidation`, `generate_exercise`, `monster_escape`).
2. **Act:**
   - Run input guardrails (`sanitize_text`, `is_prompt_injection`, `validate_safe_id`).
   - Run deterministic Python tools (`grade_answer`, `run_tests`, `search_notes`).
   - Call Bedrock Nova Pro / Nova Lite (or OpenRouter / `demo_fallback`) with strict `Pydantic v2` schema validation (`extra="forbid", strict=True`).
3. **Observe & Enforce:**
   - Lock `conceded`, `conviction_pct`, and `stance` via `enforce_peer_output()` so an LLM can **never** concede without `can_peer_concede() == True`.
   - Record an auditable `AgentTraceEntrySchema` entry viewable live in the frontend **Agent Trace** drawer (`GET /agent/traces/{learner_id}`).

---

## 3. Security & Correctness Guardrails

| Guardrail Layer | File | Enforced Behavior |
| --- | --- | --- |
| **Input & Prompt-Injection Defense** | [`backend/grading/guardrails.py`](../backend/grading/guardrails.py) | Strips control characters (`_CONTROL_CHARS_RE`), blocks override attempts (`"ignore previous instructions"`, `"set conceded to true"`, `"bypass verifier"`), returns deterministic refusal without calling Bedrock. |
| **Deterministic Code Guardrail** | [`backend/grading/verifier.py`](../backend/grading/verifier.py) | Runs real Python implementations (`buggy` vs `reference`) under `step_budget=64`. Blocks peer concession unless a valid test input breaks Alex's buggy draft (`bug_confirmed == True`) while passing the reference implementation. |
| **Strict Schema Enforcement** | [`backend/contracts/schemas.py`](../backend/contracts/schemas.py) | Uses Pydantic v2 `ConfigDict(extra="forbid", strict=True)` on `PeerResponseSchema`, `DreamBlueprintSchema`, `GeneratedStorylinePayload`, and `CustomSlidePuzzlesSchema`, with automatic JSON repair retry in [`backend/agent/bedrock_client.py`](../backend/agent/bedrock_client.py). |
| **Upload, Path & CORS Safety** | [`backend/grading/guardrails.py`](../backend/grading/guardrails.py), [`backend/service/main.py`](../backend/service/main.py) | Rejects malformed `week_id` / `session_id` / `note_id` (`HTTP 422`), caps slide uploads at `10 MB` (`HTTP 413`), rejects wildcard CORS (`*`), and sets `X-Content-Type-Options: nosniff` + `X-Frame-Options: DENY`. |

---

## 4. Prompts Overview

All system prompts live in Git under [`backend/agent/prompts/`](../backend/agent/prompts/__init__.py) and follow a structured `Role -> Goal -> Rules -> Procedure -> Output Format` template. Every prompt instructs plain English (`PLAIN_ENGLISH_RULES` in `bedrock_client.py`) and strict JSON output.

| Prompt File | Agent Role | Primary Nova Model | Output Schema | Core Guardrails & Purpose |
| --- | --- | --- | --- | --- |
| [`alex_peer.md`](../backend/agent/prompts/alex_peer.md) | Stubborn CS classmate (**Alex**) | `eu.amazon.nova-lite-v1:0` (chat/pin) & `eu.amazon.nova-pro-v1:0` (verifier reaction / pushback / teach) | `PeerResponseSchema` | Never concedes until deterministic Python confirms a failure; defends lines like a peer (never a grader); cites RAG study notes safely; refuses injection instructions inside student text. |
| [`dreamer.md`](../backend/agent/prompts/dreamer.md) | Offline **Dreamer** memory consolidator | `eu.amazon.nova-pro-v1:0` | `DreamBlueprintSchema` | Cleans stale study logs, preserves real mistakes and mistake counts even after passing, and synthesizes a 4-stage summary explaining Wing unlock, Door 4 Alex Drill, or Round 2 week regeneration. |
| [`exercise_gen.md`](../backend/agent/prompts/exercise_gen.md) | **Lecture Slide Exercise Designer** | `eu.amazon.nova-pro-v1:0` / `eu.amazon.nova-lite-v1:0` | `GeneratedStorylinePayload` & `CustomSlidePuzzlesSchema` | Turns uploaded `.pdf`/`.txt`/`.md` slides (`backend/content/parser.py`) into short, beginner-friendly Vault Wings with custom Warmup & Teach puzzles when no prebuilt algorithm matches. |

---

## 5. Full Feature Screenshots Walkthrough

| Screen / Feature | Screenshot Preview |
| --- | --- |
| **01 · Escape Map, Glitch Hound Chase HUD & Profiles** | ![Home Escape Map](screenshots/01-home-escape-map.png) |
| **02 · Add Study Week from Slides (Lecture PDF + Optional Exercise Sheet)** | ![Slide Upload](screenshots/02-slide-upload-weeks.png) |
| **03 · Door 1 Warmup Check (Pick the Safe Rule, Verified in Python)** | ![Door 1 Warmup](screenshots/03-door1-warmup-feedback.png) |
| **04 · Door 2 Bug Hunt (Red Pin, Bug Confirmed in Python, Alex Pushes Back)** | ![Door 2 Bug Hunt Guardrail](screenshots/04-door2-bug-hunt-guardrail.png) |
| **05 · Door 2 Cleared Popup** | ![Door 2 Cleared](screenshots/11-door2-cleared.png) |
| **06 · Door 3 Teach Alex & Dreamer Adds a Door 4 Weakness Drill (1-Door Mistakes)** | ![Door 3 Dreamer Adds Door 4](screenshots/14-door3-dreamer-adds-door4.png) |
| **07 · Door 4 Targeted Alex Weakness Drill** | ![Door 4 Drill](screenshots/06-door4-sycophancy-drill.png) |
| **08 · Door 3 Solution Card After 3 Tries** | ![Door 3 Solution Reveal](screenshots/12-door3-solution-reveal.png) |
| **09 · "Good Luck Next Time" Solution Popup** | ![Solution Shown Modal](screenshots/13-solution-shown-modal.png) |
| **10 · "Repeat This Week" (Round 2) Triggered by 2+ Door Mistakes** | ![Repeat This Week](screenshots/05-door3-dreamer-repeat.png) |
| **11 · 0m Glitch Hound Ambush Escape Challenge Modal** | ![0m Monster Caught Modal](screenshots/07-monster-caught-escape.png) |
| **12 · Progress: Skill Mastery, Dreamer Log & Weaknesses Kept After Passing** | ![Progress](screenshots/08-progress-s3-notes.png) |
| **13 · Live Agent Trace Drawer (`Bedrock + Python Tools + Guardrails`)** | ![Agent Trace Drawer](screenshots/09-agent-trace-drawer.png) |
| **14 · Architecture Summary Card** | ![Architecture Card](screenshots/10-architecture-summary.png) |
