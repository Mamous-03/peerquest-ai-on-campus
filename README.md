<p align="center">
  <img src="frontend/public/peerquest-mark.png" width="76" height="76" alt="PeerQuest logo" />
</p>

# PeerQuest — Co-Op AI Peer-Debugging Vault Escape (`team11`)

> **Reply Student Tech Clash 2026 · AI on Campus**  
> Don't ask an AI tutor for answers. Debug a stubborn AI classmate (**Alex**), prove bugs with **real Python execution**, resist peer pushback, and outrun **The Off-by-One Glitch Hound** powered by **Amazon Bedrock Nova**, **DynamoDB**, and **S3**.

- **Repository URL:** `https://github.com/Mamous-03/peerquest-ai-on-campus`
- **Presentation:** [`docs/presentation/PeerQuest.pdf`](docs/presentation/PeerQuest.pdf) (editable [`PeerQuest.pptx`](docs/presentation/PeerQuest.pptx))
- **Demo Video + Subtitles:** [`docs/demo/peerquest-demo.mp4`](docs/demo/peerquest-demo.mp4) ([`.srt` captions](docs/demo/peerquest-demo.srt))
- **Level 1 Idea:** [`docs/LEVEL1_IDEA.md`](docs/LEVEL1_IDEA.md)

---

## Deliverables Checklist Map (Reply AI on Campus)

Every required and optional item from the **Before You Hand In** checklist lives directly in this repository:

| Track | Checklist Item | Where to Review |
| --- | --- | --- |
| **Level 1 · Idea** | Problem: what it is and who experiences it | [Target Learner & Problem](#target-learner-learning-goal-problem--role-of-the-ai-agent) · [`docs/LEVEL1_IDEA.md`](docs/LEVEL1_IDEA.md#1-problem-what-it-is-and-who-experiences-it) |
| **Level 1 · Idea** | Idea: the AI solution in plain language | [`docs/LEVEL1_IDEA.md`](docs/LEVEL1_IDEA.md#3-idea-and-ai-justification) |
| **Level 1 · Idea** | Use scenario in a real moment | [`docs/LEVEL1_IDEA.md`](docs/LEVEL1_IDEA.md#4-concrete-use-scenario-in-a-real-moment) |
| **Level 1 · Idea** | Target user and context | [`docs/LEVEL1_IDEA.md`](docs/LEVEL1_IDEA.md#2-target-users-and-context) |
| **Level 1 · Idea** | How you would know if it works | [`docs/LEVEL1_IDEA.md`](docs/LEVEL1_IDEA.md#5-expected-benefit--how-we-would-know-if-it-works) |
| **Level 1 · Idea** | 3-minute pitch | [`docs/presentation/PeerQuest.pdf`](docs/presentation/PeerQuest.pdf) + live demo |
| **Level 2 · Coding** | Working application or prototype | `/frontend` (Next.js 15), `/backend` (FastAPI + Verifier), `/content`, [`run_demo.ps1`](run_demo.ps1) |
| **Level 2 · Coding** | README with setup instructions and demo steps | [Setup Instructions](#setup-instructions) · [Demo Steps (3 Outcomes)](#demo-steps-multiple-distinct-outcomes) |
| **Level 2 · Coding** | Target learner, learning goal, problem, role of the AI agent | [Below](#target-learner-learning-goal-problem--role-of-the-ai-agent) |
| **Level 2 · Coding** | Demo of the interaction with at least two different outcomes | [3 Reproducible Outcomes Below](#demo-steps-multiple-distinct-outcomes) + [`docs/demo/peerquest-demo.mp4`](docs/demo/peerquest-demo.mp4) |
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
  1. **AI Peer (`Alex` in `alex_peer.md` on Amazon Bedrock Nova Lite / Nova Pro):** Teams up as a confident-but-flawed classmate defending buggy code. Strictly blocked by `backend/grading/verifier.py` + `backend/grading/guardrails.py` from agreeing when the student is wrong or submits a passing input—forcing real counterexamples and one pushback defense.
  2. **Dreamer Feature (`dreamer.md` on Amazon Bedrock Nova Pro):** Runs 4-stage offline consolidation (`Orient -> Gather Signal -> Prune & Resolve Contradictions -> Synthesize Next Chapter Blueprint`). Keeps exact mistake counts **even after passing**, unlocking the next wing cleanly (`0` mistakes), adding a targeted **Door 4 Alex Drill** (`1` door mistake), or triggering **Round 2 Week Regeneration** (`2+` door mistakes).
  3. **Performance Monitor (`/progress` on DynamoDB + S3):** Tracks Skill Mastery deltas, persistent Logged Weaknesses & Mistake Counts, Dreamer logs, and searchable lecture notes so learners reflect on steady weekly growth.
  4. **Slide-to-Mission Engine (`backend/content/parser.py` + `exercise_gen.md`):** Converts weekly `.pdf` / `.txt` / `.md` slides into chronological Vault Wings with custom Warmup & Teach puzzles and unique procedural artwork (`backend/content/story_art.py`).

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
> backend\.venv\Scripts\python.exe backend\scripts\setup_aws.py
> backend\.venv\Scripts\python.exe backend\scripts\verify_aws.py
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
backend/.venv/Scripts/python -m uvicorn backend.service.main:app --reload --host 127.0.0.1 --port 8000
# (On macOS/Linux use backend/.venv/bin/python)

# Terminal 2 (Frontend Next.js on http://localhost:3000)
cd frontend && npm install && npm run dev
```

Open **http://localhost:3000** (API docs at `http://localhost:8000/docs`).

### 3. Run Automated Verification Suites

```powershell
.\backend\.venv\Scripts\python.exe backend\tests\test_core.py
.\backend\.venv\Scripts\python.exe backend\tests\test_content_and_prompts.py
.\backend\.venv\Scripts\python.exe backend\tests\test_security_and_agent.py
.\backend\.venv\Scripts\python.exe backend\tests\test_storage.py
.\backend\.venv\Scripts\python.exe backend\tests\test_dreamer_weakness.py
cd frontend; npx tsc --noEmit; npm run build
```

---

## Demo Steps (Multiple Distinct Outcomes)

Use the top bar **Demo Student** dropdown (`Maya` vs `Jonas`) and **Reset Demo** button anytime to replay any path cleanly.

### Outcome 1 · Clean Mastery & Vault Wing 2 Unlock (`Path A · Hold Firm`)
1. On **My Quest (`http://localhost:3000`)**, select **Maya (Path A · Confident)** (`65m Lead`), click **Enter 3 Doors** on **Week 6: Priority Queues & Binary Heaps**, then **Open Door 1**.
2. **Door 1 (Warmup Check):** Click the second rule (`if right < n and arr[right] < arr[smallest]:`; the first option is pre-selected and wrong) and click **Run Python Tests**. All 3 Python checks pass; click **Enter Door 2: Catch Alex's Bug**.
3. **Door 2 (Catch Alex's Bug):**
   - Click buggy **Line 9** (`if right < n and arr[right] < arr[i]:`), click **Fill sample answer** (or write your own reason), and click **Drop Red Pin on Line 9**.
   - Click **`Test Edge Case`** (`arr=[18,5,8,10,9]`): Python confirms Alex returns `[8,5,18,10,9]` instead of `[5,9,8,10,18]`, forcing Alex into one adversarial excuse.
   - Click **Hold Firm** with proof -> Alex patches the draft to `v2`, re-verifies in Python, and opens **Door 3**.
4. **Door 3 (Teach Alex & Run Dreamer):** Select the min-heap invariant option, click **Check Explanation with Alex**, then **Run Dreamer Study Plan**. With zero door mistakes, **Vault Wing 2 (Week 7: Search Trees)** unlocks immediately.

> Testing a passing input (the **`Normal Case`** preset, `arr=[10,5,12,14,15]`) shows the **Code Guardrail** blocking Alex from conceding (*"Alex Is Not Convinced Yet"*), but it is logged as a Door 2 weakness (missed failing case). Doing it in an otherwise clean run leads to Outcome 2 (Door 4).

### Outcome 2 · Single-Door Mistake -> Door 4 Alex Drill & Sycophancy Alert (`Path B`)
1. Reset demo (`Reset Demo`). In **Week 6 Door 1**, intentionally pick a wrong option **once** (for example `if right < n and arr[right] < arr[i]:`, see the plain-English failure reason and distance drop, then pick the right rule `if right < n and arr[right] < arr[smallest]:` to pass Doors 1, 2, and 3 cleanly).
2. In **Door 3**, click **Run Dreamer Study Plan**. Because mistakes occurred in **exactly 1 door**, Dreamer logs the permanent weakness **even though you passed** and spawns **Door 4: Hound Ambush**—a brand-new `siftUp()` bug authored by Alex targeting your boundary gap.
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
| Python Code Verifier (`backend/grading/verifier.py`) | **Functional** | Runs Alex's buggy code and the reference implementation on the learner's input; decides whether a bug is proven. |
| Alex, Dreamer, Exercise Designer on Amazon Bedrock Nova | **Functional** (with AWS keys) | Live calls to `eu.amazon.nova-pro-v1:0` / `eu.amazon.nova-lite-v1:0`, OpenRouter as backup. |
| Offline mode (no keys) | **Fallback** | Alex and Dreamer use deterministic scripted replies; all guardrails, grading and Dreamer routing still run for real. |
| DynamoDB memory + S3 notes | **Functional** (with AWS keys) | Without keys, storage switches to in-memory automatically (data is lost on restart). |
| Slide upload → new Vault Wing | **Functional** | `pypdf` parsing + LLM-generated Warmup/Teach puzzles; tested on the 104-page TUM `IN0007` deck. |
| Weeks 6–8 bug code | **Pre-authored** | Alex's buggy drafts are hand-written so every bug is guaranteed to be real and testable; Alex's dialogue is generated. |
| Demo students Maya & Jonas | **Simulated** | Seeded learner profiles to show different paths quickly. There is no login or account system yet. |

---

## Level 3 Bonus Coverage

- **Bonus 1 · Improvement over time:** Dreamer reads persistent per-week mistake logs (kept even after passing) and picks one of three paths: unlock next wing (0 mistakes), Door 4 targeted drill (mistakes in 1 door), or "Repeat This Week" Round 2 regeneration (2+ doors). Compare Outcome 1 vs. Outcome 3 above. Logic: `backend/service/main.py` Dreamer routing + `backend/agent/prompts/dreamer.md`; tested in `backend/tests/test_dreamer_weakness.py`.
- **Bonus 2 · Multi-agent:** Alex (peer), Dreamer (coach), Exercise Designer (author) and the deterministic Python verifier (assessor). The orchestrator (`backend/agent/orchestrator.py`, `plan -> act -> observe`, step budget 6) passes session state between them; on conflict the verifier always wins, so an LLM can never mark a wrong answer correct.
- **Bonus 3 · Educational resources:** Lecture `.pdf` / `.txt` / `.md` upload (10 MB cap, safe IDs) → `backend/content/parser.py` → S3 notes searchable via the `search_notes` tool. Unavailable AWS falls back to memory, and oversized or invalid uploads are rejected (`HTTP 413` / `422`), covered in `test_storage.py` and `test_security_and_agent.py`.
- **Bonus 4 · Structured outputs:** Every AI reply is validated against strict Pydantic v2 schemas (`extra="forbid", strict=True`) in `backend/contracts/schemas.py` before use. Invalid JSON triggers one repair retry, then a safe fallback. Missing fields and wrong types are tested in `test_core.py` (`test_pydantic_validation_rejections`).

---

## Risks & Who Might Be Left Out

- **Student data:** The prototype stores only a learner ID, mistake logs, agent traces and uploaded notes, in AWS `eu-central-1` (Frankfurt). A real rollout would run in a university-owned account with deletion on request.
- **Tool down the night before an exam:** Bedrock → OpenRouter → offline mode, plus in-memory storage, so practice still works without cloud access.
- **AI is wrong:** The LLM can never decide correctness; only the Python verifier can, and `enforce_peer_output()` locks Alex's concession to that result.
- **Over-reliance:** The solution appears only after 3 genuine attempts in a door.
- **Left out today:** Students without a laptop or stable internet, non-English speakers (the UI is English-only), and courses outside algorithms and data structures (the verifier covers Python algorithm tasks only).

---

## Architecture Diagram

PeerQuest is a game UI in front of a small agent loop. The browser never grades an answer. Every check goes to the FastAPI orchestrator, which runs real Python first and only then asks a model to speak. The model can phrase Alex's reply. It cannot decide whether Alex concedes.

```mermaid
flowchart LR
    UI["Next.js 15 UI, frontend<br/>My Quest, Doors 1-4, Chase HUD, Agent Trace"] -->|"REST JSON and multipart PDF"| API["FastAPI orchestrator, backend/service/main.py<br/>plan, act, observe, step budget 6"]

    subgraph ToolsGuardrails["Deterministic verifier and guardrails"]
        GR["guardrails.py<br/>Injection block, strict CORS, safe IDs"]
        VER["verifier.py<br/>Real Python exec, step budget 64"]
        RAG["tools.py and parser.py<br/>search_notes and pypdf slide extractor"]
    end

    subgraph Models["Amazon Bedrock Nova and failover"]
        PR["prompts<br/>alex_peer, dreamer, exercise_gen"]
        NV["Bedrock eu-central-1<br/>Nova Pro and Nova Lite, then OpenRouter, then demo fallback"]
        PR --> NV
    end

    subgraph Cloud["Persistence, memory fallback built in"]
        DDB[("DynamoDB<br/>team11-peerquest-memory")]
        S3[("Amazon S3<br/>team11-peerquest-notes")]
    end

    API --> ToolsGuardrails
    API --> Models
    Models -->|"enforce_peer_output locks conceded, conviction, stance"| API
    API --> Cloud
```

Full module breakdown and prompt contracts: [`docs/ARCHITECTURE_AND_PROMPTS.md`](docs/ARCHITECTURE_AND_PROMPTS.md).

### How to read the diagram

| Box | What it owns |
| --- | --- |
| **Next.js UI** | My Quest map, Doors 1–4, the Glitch Hound chase HUD, slide upload, and the live Agent Trace drawer. It sends JSON for gameplay and multipart uploads for lecture PDFs. |
| **FastAPI orchestrator** | `backend/service/main.py` plus `backend/agent/orchestrator.py`. Each mission runs `plan -> act -> observe` with a step budget of 6, then writes an auditable trace. |
| **Guardrails** | `guardrails.py` strips control characters, blocks prompt-override text, checks safe IDs (`HTTP 422`), and allowlists CORS. |
| **Verifier** | `verifier.py` executes Alex's buggy draft and the reference solution in real Python (step budget 64). `can_peer_concede()` is true only when the student's input is valid, the reference run is valid, and the buggy draft actually fails. |
| **Notes and slides** | `parser.py` extracts text from `.pdf`, `.txt`, and `.md` (10 MB cap). `tools.py` searches those notes when Alex cites course material. |
| **Prompts and models** | Versioned prompts in `backend/agent/prompts/` (`alex_peer.md`, `dreamer.md`, `exercise_gen.md`). Calls go to Amazon Bedrock Nova in `eu-central-1`, then OpenRouter, then a scripted demo fallback when no keys or the cloud call fails. Every reply must match a strict Pydantic schema. |
| **Lock on the way back** | `enforce_peer_output()` overwrites `conceded`, `conviction_pct`, and `stance` with the verifier's decision before the reply reaches the UI. Agreeable wording cannot mark a passing input as a win. |
| **DynamoDB and S3** | Profiles, weakness logs, Dreamer blueprints, and agent traces live in `team11-peerquest-memory`. Uploaded lectures live in `team11-peerquest-notes`. With no AWS keys, both switch to in-memory storage. |

### What happens on one check

1. The student pins a line or submits a test input in the UI.
2. The API sanitizes the text and rejects prompt-injection attempts before any model call.
3. The verifier runs the buggy draft and the reference implementation on that input.
4. The orchestrator calls Nova (or the fallback) with the verifier result and the matching prompt. The model returns JSON for Alex's wording.
5. `enforce_peer_output()` locks concession, conviction, and stance to the Python result. Alex yields only when `can_peer_concede()` is true.
6. The API stores the weakness, the chase distance, and the agent trace, then returns the locked reply. The Agent Trace drawer shows the same steps.

---

## Product flow

A study week is one Vault Wing. Prebuilt wings cover Weeks 6–8 (heaps, search trees, hashing). Uploading a lecture (`.pdf`, `.txt`, or `.md`) builds another wing: the parser extracts the slides, the exercise designer writes Warmup and Teach puzzles, and `story_art.py` paints that wing's artwork. Wings unlock in order.

Inside a wing the student plays three doors, then Dreamer decides what happens next. The chase HUD is the same run seen as a race: mistakes shrink the lead ahead of the Off-by-One Glitch Hound. At `0m` the full-screen escape challenge appears, and solving it pushes the Hound back to `35m`.

```mermaid
flowchart TD
    Open["Open My Quest and pick Maya or Jonas"] --> Wing["Enter one Vault Wing"]
    Wing --> Door1["Door 1 Warmup: pick the safe rule and run Python tests"]
    Door1 --> Door2["Door 2: pin the buggy line and try an input"]
    Door2 --> Guard{"Did Python prove the bug?"}
    Guard -->|"Input still passes"| Block["Alex stays unconvinced. Try a failing case."]
    Block --> Door2
    Guard -->|"Buggy output differs from the reference"| Push["Alex pushes back once"]
    Push --> Firm{"Hold firm or fold?"}
    Firm -->|Fold| Alert["Sycophancy alert. The lead shrinks."]
    Alert --> Firm
    Firm -->|"Hold firm with the proof"| Door3["Door 3: teach the idea in plain English"]
    Door3 --> Dream{"How many doors had a mistake?"}
    Dream -->|None| Unlock["Dreamer unlocks the next wing"]
    Dream -->|"Exactly one"| Door4["Door 4: Alex writes a drill for that gap"]
    Dream -->|"Two or more"| Round2["Repeat this week. Dreamer rebuilds all 3 doors."]
    Door4 --> Unlock
    Round2 --> Door1
```

### Door by door

1. **Door 1 · Warmup.** The student picks the rule that matches the lecture (for Week 6, the min-heap child check). Python runs the checks. A wrong pick is logged, the lead drops, and the door stays closed until the safe rule passes. Three failures in a door open a plain-English card (`Correct rule` / `Why it works`) so the student is never stuck.
2. **Door 2 · Catch Alex's bug.** Alex defends a draft with one real bug. The student drops a red pin on the bad line and runs an input. A passing input (Week 6 normal case `[10, 5, 12, 14, 15]`) leaves Alex unconvinced: the code guardrail blocks concession. A failing input (edge case `[18, 5, 8, 10, 9]`) makes Python show Alex's output against the reference. Alex offers one excuse. **Hold Firm** patches the draft and opens Door 3. **Fold** logs a sycophancy pushback and shortens the lead.
3. **Door 3 · Teach, then Dreamer.** The student explains the idea in plain English. **Run Dreamer Study Plan** reads the mistake log, including mistakes from doors the student later passed, and picks one route:
   - **0 door mistakes:** the next wing unlocks.
   - **Mistakes in exactly 1 door:** Door 4 appears. Alex authors a new bug aimed at that gap (Week 6: a `siftUp` boundary). Clearing it unlocks the next wing.
   - **Mistakes in 2 or more doors:** **Repeat This Week** rebuilds all three doors around the logged weakness (Round 2).
4. **Progress.** `/progress` keeps skill-mastery deltas, the weakness log, Dreamer notes, and searchable lecture text. That record is what Dreamer reads on the next visit, so a passed door still counts if the student missed it on the way through.

Demo students **Maya** (clean path) and **Jonas** (mistake path), plus **Reset Demo**, replay these three outcomes without a login. Step-by-step clicks are in [Demo Steps](#demo-steps-multiple-distinct-outcomes).

---

## Screenshots

| Escape Map & Chase HUD | Add Study Week from Slides | Door 1 Warmup Check |
| :---: | :---: | :---: |
| ![Home Escape Map](docs/screenshots/01-home-escape-map.png) | ![Slide Upload](docs/screenshots/02-slide-upload-weeks.png) | ![Door 1 Warmup](docs/screenshots/03-door1-warmup-feedback.png) |
| **Door 2 Bug Confirmed & Alex Pushback** | **Door 2 Cleared** | **Door 3 Dreamer Adds Door 4** |
| ![Door 2 Bug Hunt](docs/screenshots/04-door2-bug-hunt-guardrail.png) | ![Door 2 Cleared](docs/screenshots/11-door2-cleared.png) | ![Door 3 Dreamer Adds Door 4](docs/screenshots/14-door3-dreamer-adds-door4.png) |
| **Door 4 Weakness Drill** | **"Repeat This Week" Popup** | **0m Glitch Hound Capture Modal** |
| ![Door 4 Drill](docs/screenshots/06-door4-sycophancy-drill.png) | ![Repeat This Week](docs/screenshots/05-door3-dreamer-repeat.png) | ![0m Monster Caught](docs/screenshots/07-monster-caught-escape.png) |
| **Solution Revealed After 3 Tries** | **Progress, Skill Mastery & Dreamer Log** | **Live Agent Trace Drawer** |
| ![Solution Revealed](docs/screenshots/13-solution-shown-modal.png) | ![Progress](docs/screenshots/08-progress-s3-notes.png) | ![Agent Trace](docs/screenshots/09-agent-trace-drawer.png) |

---

## Prompts Overview

| Prompt File | Agent Role | Output Contract | Key Rules Enforced |
| --- | --- | --- | --- |
| [`backend/agent/prompts/alex_peer.md`](backend/agent/prompts/alex_peer.md) | Stubborn CS classmate (`Alex`) | `PeerResponseSchema` | Never concedes until deterministic Python confirms a failure; treats student text as data only; uses plain English. |
| [`backend/agent/prompts/dreamer.md`](backend/agent/prompts/dreamer.md) | Offline consolidator (`Dreamer`) | `DreamBlueprintSchema` | Prunes stale logs, preserves real weakness counts after passing, explains Door 4 drills & Round 2 regeneration. |
| [`backend/agent/prompts/exercise_gen.md`](backend/agent/prompts/exercise_gen.md) | Slide Exercise Designer | `GeneratedStorylinePayload` | Builds short plain-English study weeks and slide-grounded Warmup/Teach questions from uploaded lectures. |

---

## Repository Structure

```text
├── backend/
│   ├── service/main.py               # FastAPI service: doors, chase HUD, uploads, progress
│   ├── agent/
│   │   ├── orchestrator.py           # plan -> act -> observe loop and trace recorder
│   │   ├── bedrock_client.py         # Nova Pro/Lite -> OpenRouter -> demo fallback
│   │   └── prompts/                   # alex_peer, dreamer, exercise_gen
│   ├── grading/
│   │   ├── verifier.py               # Real Python graders and counterexamples
│   │   ├── guardrails.py             # Injection defense, schema locks, CORS
│   │   └── tools.py                  # search_notes, run_tests, grade_answer
│   ├── content/
│   │   ├── parser.py                 # pdf / txt / md slide extractor
│   │   └── story_art.py              # Procedural wing artwork
│   ├── persistence/storage.py        # DynamoDB + S3, in-memory fallback
│   ├── contracts/schemas.py          # Strict Pydantic request and response models
│   ├── scripts/                      # setup_aws.py, verify_aws.py
│   └── tests/                        # Five automated suites
├── frontend/                         # Next.js 15 + React 19 + TypeScript UI
├── content/                          # Base chapters, TUM IN0007 demo PDFs
├── docs/                             # Level 1/2 deliverables, presentation, screenshots, demo MP4/SRT
└── run_demo.ps1                      # One-command local launcher (Windows PowerShell)
```
