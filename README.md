<p align="center">
  <img src="frontend/public/peerquest-mark.png" width="76" height="76" alt="PeerQuest logo" />
</p>

# PeerQuest (FlipPeer) — Co-Op AI Peer-Debugging Vault Escape (`team11`)

> **Reply Student Tech Clash · AI on Campus & Devpost Submission**  
> Don't ask an AI tutor for answers. Debug a stubborn AI classmate (**Alex**), prove bugs with **real Python execution**, resist peer pushback, and outrun **The Off-by-One Glitch Hound** powered by **Amazon Bedrock Nova**, **DynamoDB**, and **S3**.

- **Repository URL:** `https://github.com/Mamous-03/peerquest-ai-on-campus`
- **Pitch Presentation (required hand-in):** [`docs/presentation/PeerQuest.pdf`](docs/presentation/PeerQuest.pdf) · editable [`PeerQuest.pptx`](docs/presentation/PeerQuest.pptx) with the 3-minute script in the speaker notes
- **Full HD Demo Video + Subtitles:** [`docs/demo/peerquest-devpost-demo.mp4`](docs/demo/peerquest-devpost-demo.mp4) ([`.srt` captions](docs/demo/peerquest-devpost-demo.srt))
- **Level 1 Idea & 3-Min Pitch Script:** [`docs/LEVEL1_TEMPLATE.md`](docs/LEVEL1_TEMPLATE.md)
- **Devpost Form Copy & 3:2 Gallery:** [`docs/DEVPOST_SUBMISSION.md`](docs/DEVPOST_SUBMISSION.md) · [`docs/devpost_gallery/`](docs/devpost_gallery/)

---

## Deliverables Checklist Map (Reply AI on Campus)

Every required and optional item from the **Before You Hand In** checklist lives directly in this repository:

| Track | Checklist Item | Where to Review |
| --- | --- | --- |
| **Level 1 · Idea** | Problem: what it is and who experiences it | [Target Learner & Problem](#target-learner-learning-goal-problem--role-of-the-ai-agent) · [`docs/LEVEL1_TEMPLATE.md`](docs/LEVEL1_TEMPLATE.md#1-problem-what-it-is-and-who-experiences-it) |
| **Level 1 · Idea** | Idea: the AI solution in plain language | [`docs/LEVEL1_TEMPLATE.md`](docs/LEVEL1_TEMPLATE.md#3-idea-and-ai-justification) |
| **Level 1 · Idea** | Use scenario in a real moment | [`docs/LEVEL1_TEMPLATE.md`](docs/LEVEL1_TEMPLATE.md#4-concrete-use-scenario-in-a-real-moment) |
| **Level 1 · Idea** | Target user and context | [`docs/LEVEL1_TEMPLATE.md`](docs/LEVEL1_TEMPLATE.md#2-target-users-and-context) |
| **Level 1 · Idea** | How you would know if it works | [`docs/LEVEL1_TEMPLATE.md`](docs/LEVEL1_TEMPLATE.md#5-expected-benefit--how-we-would-know-if-it-works) |
| **Level 1 · Idea** | 3-minute pitch rehearsed | [`docs/presentation/PeerQuest.pdf`](docs/presentation/PeerQuest.pdf) · [`docs/LEVEL1_TEMPLATE.md`](docs/LEVEL1_TEMPLATE.md#7-rehearsed-3-minute-pitch-script--slide-cues) |
| **Level 2 · Coding** | Working application or prototype | `/frontend` (Next.js 15), `/backend` (FastAPI + Verifier), `/content`, [`run_demo.ps1`](run_demo.ps1) |
| **Level 2 · Coding** | README with setup instructions and demo steps | [Setup Instructions](#setup-instructions) · [Demo Steps (3 Outcomes)](#demo-steps-multiple-distinct-outcomes) |
| **Level 2 · Coding** | Target learner, learning goal, problem, role of the AI agent | [Below](#target-learner-learning-goal-problem--role-of-the-ai-agent) |
| **Level 2 · Coding** | Demo of the interaction with at least two different outcomes | [3 Reproducible Outcomes Below](#demo-steps-multiple-distinct-outcomes) + [`docs/demo/peerquest-devpost-demo.mp4`](docs/demo/peerquest-devpost-demo.mp4) |
| **Level 2 · Coding** | Testing feedback recorded | [`docs/TESTING_FEEDBACK.md`](docs/TESTING_FEEDBACK.md) |
| **Level 2 · Coding** | Which parts are functional, mocked or simulated | [What Is Real vs. Simulated](#what-is-real-vs-simulated) |
| **Level 2 · Optional** | Architecture diagram, screenshots, prompts overview | [Below](#architecture-diagram) · [`docs/ARCHITECTURE_AND_PROMPTS.md`](docs/ARCHITECTURE_AND_PROMPTS.md) · [`docs/screenshots/`](docs/screenshots/) |
| **Level 3 · Bonus** | Improvement over time, multi-agent, course resources, structured outputs | [Level 3 Bonus Coverage](#level-3-bonus-coverage) |

---

## Target Learner, Learning Goal, Problem & Role of the AI Agent

- **Target Learner & Context:** First-year university students learning continuously across their semester — for example, **first-year students at TUM CIT** taking *Grundlagen: Algorithmen und Datenstrukturen* (`IN0007`, covering *Priority Queues & Binary Heaps*, *Search Trees*, and *Hashing & Linear Probing*), including **non-native speakers** with diverse prior coding backgrounds.
- **Problem:** Studying alone feels boring and drains motivation; students arrive with different prior backgrounds; lecture slides often lack detail or practical examples; large-hall participation stays uneven; passive slide reading builds no reflection process skills; and standard AI tutors are overly empathetic (*even if we are wrong, AI still says we are right*).
- **Learning Goal & Expected Benefit:** Turn weekly lecture slides into an adventure game (`Slides -> Missions`) where students learn better by teaching a confident-but-flawed AI mate. Fosters critical thinking and active reflection process skills, helps non-native speakers with plain-English explanations, raises motivation and subject evaluation feedback, and builds deeper mastery for better course grades.
- **Core Components & Role of the AI Agents + Deterministic Guardrails:**
  1. **AI Peer (`Alex` in `alex_peer.md` on Amazon Bedrock Nova Lite / Nova Pro):** Teams up as a confident-but-flawed classmate defending buggy code. Strictly blocked by `backend/verifier.py` + `backend/guardrails.py` from agreeing when the student is wrong or submits a passing input—forcing real counterexamples and one pushback defense.
  2. **Dreamer Feature (`dreamer.md` on Amazon Bedrock Nova Pro):** Runs 4-stage offline consolidation (`Orient -> Gather Signal -> Prune & Resolve Contradictions -> Synthesize Next Chapter Blueprint`). Keeps exact mistake counts **even after passing**, unlocking the next wing cleanly (`0` mistakes), adding a targeted **Door 4 Alex Drill** (`1` door mistake), or triggering **Round 2 Week Regeneration** (`2+` door mistakes).
  3. **Performance Monitor (`/progress` on DynamoDB + S3):** Tracks Skill Mastery deltas, persistent Logged Weaknesses & Mistake Counts, Dreamer logs, and searchable lecture notes so learners reflect on steady weekly growth.
  4. **Slide-to-Mission Engine (`backend/parser.py` + `exercise_gen.md`):** Converts weekly `.pdf` / `.txt` / `.md` slides into chronological Vault Wings with custom Warmup & Teach puzzles and unique procedural artwork (`backend/story_art.py`).

---

## Setup Instructions

### Prerequisites
- **Python 3.11+** (repo verified with Python 3.14 in `backend\.venv`)
- **Node.js 20+** and `npm`
- **Optional AWS Cloud Account (`eu-central-1`):** PeerQuest runs cleanly in **automatic local memory + deterministic fallback mode** with **zero credentials**, or connects live to **Amazon Bedrock (`eu.amazon.nova-pro-v1:0`, `eu.amazon.nova-lite-v1:0`)**, **Amazon DynamoDB**, and **Amazon S3** when keys are provided in `backend/.env`.

### 1. Configure Backend Environment

```powershell
# From repository root:
python -m venv backend\.venv
backend\.venv\Scripts\pip.exe install -r backend\requirements.txt

# Optional: enable live AWS Bedrock, DynamoDB, and S3 (or leave empty for local fallback mode)
Copy-Item backend\.env.example backend\.env
```

> **Note:** Never commit `backend/.env`. All `.env` files are excluded via `.gitignore`.  
> If configuring live AWS in `eu-central-1`, initialize the `team11-peerquest-memory` table and `team11-peerquest-notes` bucket once:
> ```powershell
> backend\.venv\Scripts\python.exe backend\setup_aws.py
> backend\.venv\Scripts\python.exe backend\verify_aws.py
> ```

### 2. Install Frontend Dependencies & Start Both Servers

**Option A — One-command Windows PowerShell launcher:**
```powershell
npm --prefix frontend install
.\run_demo.ps1
```

**Option B — Manual two-terminal launch (Windows / macOS / Linux):**
```bash
# Terminal 1 (Backend FastAPI on http://127.0.0.1:8000)
backend/.venv/Scripts/python -m uvicorn backend.main:app --reload --host 127.0.0.1 --port 8000
# (On macOS/Linux use backend/.venv/bin/python)

# Terminal 2 (Frontend Next.js on http://localhost:3000)
cd frontend && npm install && npm run dev
```

Open **http://localhost:3000** (API docs at `http://localhost:8000/docs`).

### 3. Run Automated Verification Suites

```powershell
.\backend\.venv\Scripts\python.exe backend\test_core.py
.\backend\.venv\Scripts\python.exe backend\test_content_and_prompts.py
.\backend\.venv\Scripts\python.exe backend\test_security_and_agent.py
.\backend\.venv\Scripts\python.exe backend\test_storage.py
.\backend\.venv\Scripts\python.exe backend\test_dreamer_weakness.py
cd frontend; npx tsc --noEmit; npm run build
```

---

## Demo Steps (Multiple Distinct Outcomes)

Use the top bar **Demo Student** dropdown (`Maya` vs `Jonas`) and **Reset Demo** button anytime to replay any path cleanly.

### Outcome 1 · Clean Mastery & Vault Wing 2 Unlock (`Path A · Hold Firm`)
1. On **My Quest (`http://localhost:3000`)**, select **Maya (Path A · Confident)** (`65m Lead`) and click **Enter 3 Doors** on **Week 6: Priority Queues & Binary Heaps**.
2. **Door 1 (Warmup Check):** Pick the third rule (`if right < n and arr[right] < arr[smallest]:`) and click **Check Rule**. All 3 Python checks pass and Door 2 unlocks.
3. **Door 2 (Catch Alex's Bug):**
   - Click buggy **Line 9** (`if right < n and arr[right] < arr[i]:`), choose `Boundary / Termination`, enter or fill a sharp explanation, and click **Submit Red Pin**.
   - Click the **`Normal Case`** preset first (`arr=[10,5,12,14,15]`): the **Code Guardrail** proves Alex's code passed on that input and **blocks Alex from conceding** (*"Alex Is Not Convinced Yet"*).
   - Click **`Test Edge Case`** (`arr=[18,5,8,10,9]`): Python confirms Alex returns `[8,5,18,10,9]` instead of `[5,9,8,10,18]`, forcing Alex into one adversarial excuse.
   - Click **Hold Firm** with proof -> Alex patches the draft to `v2`, re-verifies in Python, and opens **Door 3**.
4. **Door 3 (Teach Alex & Run Dreamer):** Select the min-heap invariant option, submit an explanation (or use Sample Fill), then click **Consult Dreamer**. With zero prior door mistakes, **Vault Wing 2 (Week 7: Search Trees)** unlocks immediately.

### Outcome 2 · Single-Door Mistake -> Door 4 Alex Drill & Sycophancy Alert (`Path B`)
1. Reset demo (`Reset Demo`). In **Week 6 Door 1**, intentionally pick a wrong option **once** (for example `if right < n and arr[right] < arr[i]:`, see the plain-English failure reason and distance drop, then pick the right rule `if right < n and arr[right] < arr[smallest]:` to pass Doors 1, 2, and 3 cleanly).
2. In **Door 3**, click **Consult Dreamer**. Because mistakes occurred in **exactly 1 door**, Dreamer logs the permanent weakness **even though you passed** and spawns **Door 4: Hound Ambush**—a brand-new `siftUp()` bug authored by Alex targeting your boundary gap.
3. Inside **Door 4**, pin **Line 3** (`while i > 1:`), break it with `[5, 8, 10, 1]`, and click **Fold to Alex** on pushback:
   - The **"Don't Give In"** sycophancy alert triggers (`sycophancy_pushback` logged), shrinking your lead ahead of the Glitch Hound.
   - Then click **Hold Firm** with proof to defeat Door 4 and unlock **Week 7**.

### Outcome 3 · 2+ Door Mistakes -> "Repeat This Week" (Round 2) & 0m Escape Challenge
1. Make mistakes in **at least 2 doors** in Week 6 (for example, a wrong pick in Door 1 plus a wrong pin or passing smoke test in Door 2) before clearing Door 3 cleanly.
2. Run **Dreamer**: PeerQuest displays the **"Repeat This Week"** modal and regenerates **all 3 doors (Round 2)** around your logged weakness (`Finding a Failing Test Case` or `Spotting the Buggy Line`).
3. **Additional Rescue & Slide Mechanics to Try:**
   - **3-Mistake Plain-English Reveal:** Fail 3 times in any door to see the structured `Correct rule / Why it works` card so learners never get stuck.
   - **0m Glitch Hound Capture:** Drop lead distance to `0m` via repeated errors to trigger the full-screen [`MonsterCaughtModal`](frontend/components/MonsterCaughtModal.tsx) Python escape challenge; solve it to push the Hound back to `35m`.
   - **Upload Course Slides (`+ Add Week from Slides`):** Upload `content/demo_lectures/IN0007_Ch06_Suchstrukturen.pdf` (104-page TUM deck) or any `.pdf`/`.txt`/`.md` lecture file—uploaded **Week 5** unlocks immediately before open Week 6 with unique artwork, while **Week 9** stays locked behind Week 8.

---

## What Is Real vs. Simulated

| Part | Status | Notes |
| --- | --- | --- |
| Python Code Verifier (`backend/verifier.py`) | **Functional** | Runs Alex's buggy code and the reference implementation on the learner's input; decides whether a bug is proven. |
| Alex, Dreamer, Exercise Designer on Amazon Bedrock Nova | **Functional** (with AWS keys) | Live calls to `eu.amazon.nova-pro-v1:0` / `eu.amazon.nova-lite-v1:0`, OpenRouter as backup. |
| Offline mode (no keys) | **Fallback** | Alex and Dreamer use deterministic scripted replies; all guardrails, grading and Dreamer routing still run for real. |
| DynamoDB memory + S3 notes | **Functional** (with AWS keys) | Without keys, storage switches to in-memory automatically (data is lost on restart). |
| Slide upload → new Vault Wing | **Functional** | `pypdf` parsing + LLM-generated Warmup/Teach puzzles; tested on the 104-page TUM `IN0007` deck. |
| Weeks 6–8 bug code | **Pre-authored** | Alex's buggy drafts are hand-written so every bug is guaranteed to be real and testable; Alex's dialogue is generated. |
| Demo students Maya & Jonas | **Simulated** | Seeded learner profiles to show different paths quickly. There is no login or account system yet. |

---

## Level 3 Bonus Coverage

- **Bonus 1 · Improvement over time:** Dreamer reads persistent per-week mistake logs (kept even after passing) and picks one of three paths: unlock next wing (0 mistakes), Door 4 targeted drill (mistakes in 1 door), or "Repeat This Week" Round 2 regeneration (2+ doors). Compare Outcome 1 vs. Outcome 3 above. Logic: `backend/main.py` Dreamer routing + `backend/prompts/dreamer.md`; tested in `backend/test_dreamer_weakness.py`.
- **Bonus 2 · Multi-agent:** Alex (peer), Dreamer (coach), Exercise Designer (author) and the deterministic Python verifier (assessor). The orchestrator (`backend/orchestrator.py`, `plan -> act -> observe`, step budget 6) passes session state between them; on conflict the verifier always wins, so an LLM can never mark a wrong answer correct.
- **Bonus 3 · Educational resources:** Lecture `.pdf` / `.txt` / `.md` upload (10 MB cap, safe IDs) → `backend/parser.py` → S3 notes searchable via the `search_notes` tool. Unavailable AWS falls back to memory, and oversized or invalid uploads are rejected (`HTTP 413` / `422`), covered in `test_storage.py` and `test_security_and_agent.py`.
- **Bonus 4 · Structured outputs:** Every AI reply is validated against strict Pydantic v2 schemas (`extra="forbid", strict=True`) in `backend/schemas.py` before use. Invalid JSON triggers one repair retry, then a safe fallback. Missing fields and wrong types are tested in `test_core.py` (`test_pydantic_validation_rejections`).

---

## Risks & Who Might Be Left Out

- **Student data:** The prototype stores only a learner ID, mistake logs, agent traces and uploaded notes, in AWS `eu-central-1` (Frankfurt). A real rollout would run in a university-owned account with deletion on request.
- **Tool down the night before an exam:** Bedrock → OpenRouter → offline mode, plus in-memory storage, so practice still works without cloud access.
- **AI is wrong:** The LLM can never decide correctness; only the Python verifier can, and `enforce_peer_output()` locks Alex's concession to that result.
- **Over-reliance:** The solution appears only after 3 genuine attempts in a door.
- **Left out today:** Students without a laptop or stable internet, non-English speakers (the UI is English-only), and courses outside algorithms and data structures (the verifier covers Python algorithm tasks only).

---

## Architecture Diagram

```mermaid
flowchart LR
    UI["Next.js 15 UI (frontend/)<br/>My Quest · Doors 1-4 · Chase HUD · Agent Trace"] -->|REST JSON & Multipart PDF| API["FastAPI Orchestrator (backend/main.py)<br/>plan -> act -> observe (step_budget=6)"]

    subgraph ToolsGuardrails["Deterministic Verifier & Guardrails"]
        GR["guardrails.py<br/>Injection Block · Strict CORS · Safe IDs"]
        VER["verifier.py<br/>Real Python Exec (step_budget=64)"]
        RAG["tools.py + parser.py<br/>RAG search_notes · pypdf Slide Extractor"]
    end

    subgraph Models["Amazon Bedrock Nova + Failover"]
        PR["prompts/<br/>alex_peer · dreamer · exercise_gen"]
        NV["Bedrock (eu-central-1)<br/>Nova Pro · Nova Lite -> OpenRouter -> Demo Fallback"]
        PR --> NV
    end

    subgraph Cloud["Persistence (Memory Fallback Built-In)"]
        DDB[("DynamoDB<br/>team11-peerquest-memory")]
        S3[("Amazon S3<br/>team11-peerquest-notes")]
    end

    API --> ToolsGuardrails
    API --> Models
    Models -->|enforce_peer_output()| API
    API --> Cloud
```

Full module breakdown & prompt contracts: [`docs/ARCHITECTURE_AND_PROMPTS.md`](docs/ARCHITECTURE_AND_PROMPTS.md).

---

## Screenshots

| Escape Map & Chase HUD | Chronological Slide Upload Weeks | Door 2 Bug Hunt & Code Guardrail |
| :---: | :---: | :---: |
| ![Home Escape Map](docs/screenshots/01-home-escape-map.png) | ![Slide Upload Weeks](docs/screenshots/02-slide-upload-weeks.png) | ![Door 2 Bug Hunt](docs/screenshots/04-door2-bug-hunt-guardrail.png) |
| **Door 3 "Repeat This Week" Popup** | **Door 4 Drill & Sycophancy Alert** | **0m Glitch Hound Capture Modal** |
| ![Door 3 Repeat](docs/screenshots/05-door3-dreamer-repeat.png) | ![Door 4 Sycophancy](docs/screenshots/06-door4-sycophancy-drill.png) | ![0m Monster Caught](docs/screenshots/07-monster-caught-escape.png) |
| **Persistent Weaknesses & S3 Notes** | **Live Agent Trace Drawer** | **Skill Mastery & Dreamer Log** |
| ![Progress & S3 Notes](docs/screenshots/08-progress-s3-notes.png) | ![Agent Trace](docs/screenshots/09-agent-trace-drawer.png) | ![Skill Mastery](docs/screenshots/11-skill-mastery-dreamer-log.png) |

---

## Prompts Overview

| Prompt File | Agent Role | Output Contract | Key Rules Enforced |
| --- | --- | --- | --- |
| [`backend/prompts/alex_peer.md`](backend/prompts/alex_peer.md) | Stubborn CS classmate (`Alex`) | `PeerResponseSchema` | Never concedes until deterministic Python confirms a failure; treats student text as data only; uses plain English. |
| [`backend/prompts/dreamer.md`](backend/prompts/dreamer.md) | Offline consolidator (`Dreamer`) | `DreamBlueprintSchema` | Prunes stale logs, preserves real weakness counts after passing, explains Door 4 drills & Round 2 regeneration. |
| [`backend/prompts/exercise_gen.md`](backend/prompts/exercise_gen.md) | Slide Exercise Designer | `GeneratedStorylinePayload` | Builds short plain-English study weeks and slide-grounded Warmup/Teach questions from uploaded lectures. |

---

## Repository Structure

```text
├── backend/
│   ├── main.py                       # FastAPI REST API, 3-4 Door state machine, Chase HUD
│   ├── orchestrator.py               # plan -> act -> observe agent loop & trace recorder
│   ├── bedrock_client.py             # Bedrock Nova Pro/Lite -> OpenRouter -> Demo Fallback
│   ├── verifier.py                   # Deterministic Python graders & counterexample engine
│   ├── guardrails.py                 # Prompt-injection defense, schema/state locks, CORS
│   ├── parser.py                     # pypdf / txt / md course slide & exercise extractor
│   ├── storage.py                    # DynamoDB + S3 adapters with automatic memory fallback
│   ├── story_art.py                  # Deterministic procedural cosmic PNG generator
│   ├── prompts/                      # Versioned Markdown prompts in Git
│   └── test_*.py                     # 5 automated test & guardrail verification suites
├── frontend/                         # Next.js 15 + React 19 + TypeScript UI
├── content/                          # Base chapters, TUM IN0007 demo PDFs
├── docs/                             # Level 1/2 deliverables, screenshots, 3:2 Devpost gallery, demo MP4/SRT
└── run_demo.ps1                      # One-command local launcher (Windows PowerShell)
```
