# Backend (`/backend`)

This folder holds the `Python` and `FastAPI` service, deterministic Python mission graders & anti-sycophancy verifier, PDF/TXT slide-to-mission parser, orchestrator (`plan -> act -> observe`), three-tier AI client (`AI Peer` + `Dreamer` + `Exercise Designer`), procedural wing artwork generator, and AWS `DynamoDB` + `S3` adapters supporting the **Performance Monitor**.

## Components

- `service/main.py`: `FastAPI` service, 3-door + Door 4 Drill state machine, `monster_distance` chase tracker, `0m` capture escape handler, `/weeks/*`, `/session/*`, `/mission/teach`, `/chapters/generate`, `/learner/{learner_id}/progress` (Performance Monitor), and `/notes/*` routes.
- `agent/orchestrator.py`: `AgentOrchestrator` running `plan -> act -> observe` (`DEFAULT_STEP_BUDGET = 6`) with live `Agent Trace` audit entries.
- `agent/bedrock_client.py`: Three-tier model client (`Amazon Bedrock` `eu.amazon.nova-pro-v1:0` & `eu.amazon.nova-lite-v1:0` -> `OpenRouter` `openai/gpt-4o-mini` -> deterministic `demo_fallback`) enforcing plain English and strict `Pydantic v2` schemas.
- `agent/prompts/`: Versioned Markdown prompts (`alex_peer.md`, `dreamer.md`, `exercise_gen.md`).
- `grading/verifier.py`: Non-AI Python graders and execution verifier (`step_budget = 64`) blocking AI Peer concession unless a real counterexample breaks Alex's buggy code, covering core weeks (`min_heap_sift_down`, `bst_locate`, `hash_linear_probing`) and targeted weakness drills.
- `grading/guardrails.py`: Prompt-injection defense, input sanitization, safe ID checks (`HTTP 422`), strict CORS allowlisting, and `enforce_peer_output()` locking `conceded`, `conviction_pct`, and `stance` to Python verifier truth.
- `grading/tools.py`: Tool registry (`search_notes` RAG, `run_tests`, `grade_answer`, `generate_exercise`, `schedule_review`).
- `content/parser.py`: Non-AI `.pdf` (`pypdf`), `.txt`, and `.md` slide parser with German LaTeX umlaut cleanup for first-year TUM CIT `IN0007` slides.
- `content/story_art.py`: Zero-dependency procedural PNG artwork generator for custom uploaded lecture weeks.
- `persistence/storage.py`: Single-table `Amazon DynamoDB` (`team11-peerquest-memory`) and `Amazon S3` (`team11-peerquest-notes`) store (`PeerQuestStore`) with automatic in-memory fallback.
- `contracts/schemas.py`: Strict Pydantic v2 request and response models.
- `scripts/setup_aws.py` and `scripts/verify_aws.py`: Idempotent `team11` resource setup and live AWS check scripts.

Demo Course Lecture Files (`content/demo_lectures`):
- `content/demo_lectures/IN0007_Ch06_Suchstrukturen.pdf` (104-page TUM CIT IN0007 Ch. 6 slides)
- `content/demo_lectures/IN0007_Aufgabenblatt_07.pdf` (13-page TUM CIT IN0007 Exercise Sheet 7)

## AWS Rules (`team11`)

- Build all AWS resources in `eu-central-1` only.
- Prefix all global resources (`S3` buckets, `IAM` roles, `IAM` policies, `CloudFront` resources) and `DynamoDB` tables with `team11-`.
- Use `eu.` inference profiles only for `Amazon Bedrock` calls.
- Never commit `.env` or any secret key to Git.

## Setup and Run

1. Copy `backend/.env.example` to `backend/.env` (optional: leave blank for automatic local memory + `demo_fallback` mode).
2. Paste your `AWS_ACCESS_KEY_ID` and `AWS_SECRET_ACCESS_KEY` values into `backend/.env` if connecting to live AWS in `eu-central-1`.
3. Create the `DynamoDB` table and `S3` bucket if absent:
   ```powershell
   backend\.venv\Scripts\python.exe backend\scripts\setup_aws.py
   ```
4. Verify AWS credentials and `Amazon Bedrock` models:
   ```powershell
   backend\.venv\Scripts\python.exe backend\scripts\verify_aws.py
   ```
5. Start the local API server on port `8000`:
   ```powershell
   backend\.venv\Scripts\python.exe -m uvicorn backend.service.main:app --reload --host 127.0.0.1 --port 8000
   ```

## Automated Tests

Run all five test suites from the repository root:

```powershell
backend\.venv\Scripts\python.exe backend\tests\test_core.py
backend\.venv\Scripts\python.exe backend\tests\test_content_and_prompts.py
backend\.venv\Scripts\python.exe backend\tests\test_security_and_agent.py
backend\.venv\Scripts\python.exe backend\tests\test_storage.py
backend\.venv\Scripts\python.exe backend\tests\test_dreamer_weakness.py
```
