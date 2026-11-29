# PeerQuest Frontend (`/frontend`)

Next.js 15 App Router dashboard for **PeerQuest · Escape the Glitch Vault** (`Slides -> Missions`), built for first-year TUM CIT students and non-native speakers learning continuously across the semester. Connected live to the FastAPI backend, Python Code Verifier, PDF slide parser, Amazon Bedrock Nova, OpenRouter failover, DynamoDB, and S3.

## Prerequisites

1. Start the FastAPI backend on `http://127.0.0.1:8000` (from the repository root):
   ```powershell
   backend\.venv\Scripts\python.exe -m uvicorn backend.service.main:app --reload --host 127.0.0.1 --port 8000
   ```
2. Install and start the frontend on `http://localhost:3000`:
   ```powershell
   npm --prefix frontend install
   npm --prefix frontend run dev
   ```
   Optional: run `.\run_demo.ps1` from the repository root to launch both windows together.

## Environment Variable

Set `NEXT_PUBLIC_API_BASE_URL` if the backend runs on another host or port (defaults to `http://127.0.0.1:8000`).

## Main Routes

| Route | Feature |
| --- | --- |
| `/` | **My Quest:** Glitch Hound Chase HUD (`ChaseHud.tsx`), sequential Vault Wing cards (`Weeks 6–8` + uploaded weeks), `student_a` / `student_b` switcher, `+ Add Week from Slides` modal (`POST /chapters/generate`), and live **Agent Trace** drawer |
| `/week/[weekId]` | Vault Wing mission overview across sequential Doors 1–3 (plus adaptive Door 4 Alex Drill or Round 2 regeneration) |
| `/week/[weekId]/mission/[missionNum]` | Interactive Door views: **Door 1** (`WarmupMission.tsx` practical Python checks), **Door 2 & Door 4** (`BugHuntMission.tsx` Red Pin + Verifier Code Guardrail + Hint Ladder + Pushback + 3-mistake solution reveal), and **Door 3** (`DreamerMission.tsx` Teach Alex + 4-stage Dreamer consolidation) |
| `/progress` | **Performance Monitor & Notes:** Persisted DynamoDB Skill Mastery deltas, Logged Weaknesses & Mistake Counts (kept even after passing), Dreamer Consolidation Log, and searchable Amazon S3 study notes |
| `/desk/[slug]` | Direct chapter debugging desk launcher |
