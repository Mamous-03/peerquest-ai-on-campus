# PeerQuest (FlipPeer) — Ready-to-Paste Devpost Submission Guide (`team11`)

Use this guide to fill out every section of the **Devpost Project Submission Form** quickly and accurately.

---

## 1. Links to Prepare Before Submitting

1. **GitHub Repository (`"Try it out" links`):**  
   `https://github.com/Mamous-03/peerquest-ai-on-campus`
2. **YouTube / Vimeo Demo Video (`Video demo link`):**  
   Devpost requires a **YouTube, Vimeo, or Youku URL** (you cannot upload a raw `.mp4` file directly to Devpost).  
   - Upload [`docs/demo/peerquest-devpost-demo.mp4`](demo/peerquest-devpost-demo.mp4) (`2m 38s`, `1920x1080`, instrumental music + burned-in subtitles) to YouTube as **Unlisted** or **Public** (or Vimeo).  
   - Optionally attach [`docs/demo/peerquest-devpost-demo.srt`](demo/peerquest-devpost-demo.srt) as closed captions.  
   - Paste the resulting `https://youtu.be/...` or `https://vimeo.com/...` URL into **`Video demo link`** on Devpost.
3. **Devpost Image Gallery (`Image gallery` — up to 15 images, 3:2 ratio, <= 5 MB):**  
   Upload the pre-framed `1500x1000` (exact `3:2` ratio, `250 KB – 750 KB` PNG) cards from [`docs/devpost_gallery/`](devpost_gallery/) (`00-cover-hero.png` through `11-skill-mastery-dreamer-log.png`, 12 images total).

4. **Pitch deck:** add [`docs/presentation/PeerQuest.pdf`](presentation/PeerQuest.pdf) as an extra "Try it out" link (GitHub file URL) so judges can open the slides.

---

## 1b. `* Elevator pitch` (max 200 characters)

```text
Don't ask AI for the answer, teach it. Debug a stubborn AI classmate, prove bugs with real Python, and let Dreamer adapt your next week of lecture missions.
```

---

## 2. `* About the project` (Copy-Paste Markdown)

```markdown
## Inspiration
First-year university students (for example, first-year students at TUM CIT in *Grundlagen: Algorithmen und Datenstrukturen*, IN0007) face a tough gap every week of the semester: studying lecture PDFs alone feels boring and unmotivating, students arrive from different coding backgrounds, dense slides often explain poorly and lack practical examples, and large lecture halls make class participation intimidating—especially for non-native speakers. Passive reading builds no active reflection process skills. Worse, when students ask normal AI chatbots for help, the AI is overly empathetic: *even when we are wrong, AI still says we are right*. We asked: **what if we turned weekly slides into an adventure game where students learn deeper by teaching a confident-but-flawed AI classmate backed by real Python execution?**

## What it does
**PeerQuest (FlipPeer)** is built around **active semester learning** (`Slides -> Missions`), turning boring solo review into a co-op **Cosmic Vault Escape** against **The Off-by-One Glitch Hound** (*by teaching someone, we learn better*).

- **Team Up with AI Peer Alex (Running on Amazon Bedrock):** Students step through sequential weekly Vault Wings (*Week 6: Priority Queues & Binary Heaps*, *Week 7: Search Trees*, *Week 8: Hashing & Linear Probing*), or drop their own weekly `.pdf`, `.txt`, or `.md` lecture slides to generate custom missions right after class.
- **3 Sequential Doors per Wing (Turning Slides into Active Reflection):**
  - **Door 1 (Warmup Check):** Replace abstract formulas with practical examples validated by 3 Python checks.
  - **Door 2 (Catch Alex's Bug):** Drop a Red Pin on the suspicious line, trigger a **deterministic Python Code Verifier** guardrail (passing inputs never convince Alex—only a real breaking counterexample works), use the 3-step Hint Ladder if stuck, and resist Alex's confident excuse to patch the code to `v2`.
  - **Door 3 (Teach Alex & Run Dreamer):** Teach Alex why the invariant works in plain English (designed clearly for non-native speakers) and run **Dreamer**, a 4-stage offline consolidation step (`Orient -> Gather Signal -> Prune & Resolve Contradictions -> Synthesize Next Chapter Blueprint`).
- **Dreamer Feature & Adaptive Outcomes:**
  - **0 mistakes:** Unlocks next week's Vault Wing cleanly.
  - **Mistakes in 1 door:** Spawns **Door 4**, where Alex writes a brand-new bug targeting that exact logged weakness, complete with a *"Don't Give In"* alert if the student folds to pushback.
  - **Mistakes in 2+ doors (even after passing):** Prompts **"Repeat This Week"** (Round 2) and regenerates all 3 doors around the student's logged gaps.
  - **Safety & Rescue Nets:** 3 mistakes in a door reveal a plain-English solution summary so learners never stall; hitting `0m` on the Chase HUD launches a Glitch Hound ambush escape challenge to win back a `35m` lead.
- **Performance Monitor & Auditability:** Tracks skill mastery deltas, persistent weakness counts (kept even after passing), Dreamer logs, and searchable S3 lecture notes—helping first-year students enjoy learning more, foster critical thinking, strengthen active reflection skills, raise course evaluation feedback, and earn better grades—with a live **Agent Trace** drawer auditing every guardrail and tool call.

## How we built it
- **Frontend:** Next.js 15, React 19, TypeScript, custom obsidian-violet cosmic CSS (`frontend/app/globals.css`), Chase HUD (`ChaseHud.tsx`), sequential Door views (`WarmupMission.tsx`, `BugHuntMission.tsx`, `DreamerMission.tsx`), escape/reward modals (`MonsterCaughtModal.tsx`, `RewardOverlay.tsx`), PDF slide uploader (`UploadSlidesModal.tsx`), and live **Agent Trace** drawer (`AppShell.tsx`).
- **Backend & Agent Orchestrator:** Python FastAPI (`backend/main.py`) with a `plan -> act -> observe` orchestrator (`backend/orchestrator.py`, `step_budget=6`), tool registry (`search_notes`, `run_tests`, `grade_answer`, `generate_exercise`, `schedule_review`), and `pypdf` German LaTeX-aware slide parser (`backend/parser.py`).
- **Deterministic Verifier & Guardrails:** Real Python execution engine (`backend/verifier.py`, `step_budget=64`) and centralized guardrails (`backend/guardrails.py`) enforcing prompt-injection blocking, strict Pydantic v2 schema validation (`extra="forbid", strict=True`), path-ID safety, CORS origin allowlisting, and non-concession rules (`enforce_peer_output()`).
- **AI & AWS Cloud Stack (`eu-central-1`):** `Amazon Bedrock` (`eu.amazon.nova-pro-v1:0` and `eu.amazon.nova-lite-v1:0`) with automatic failover to OpenRouter (`openai/gpt-4o-mini`) and deterministic local `demo_fallback`, backed by `Amazon DynamoDB` (`team11-peerquest-memory`) and `Amazon S3` (`team11-peerquest-notes`) with automatic in-memory fallback.

## Challenges we ran into
- **Preventing LLM Sycophancy & Soft-Locks:** Even with careful prompting, LLMs want to be polite and agree early—or converse forever. Pairing `can_peer_concede()` in `backend/verifier.py` with `enforce_peer_output()` guarantees Alex only concedes after a verified Python failure, while limiting pushback to 1 structured defense.
- **Persistent Weaknesses Without Frustrating Learners:** Resetting mistakes when a learner eventually passed erased valuable Dreamer signal; failing endlessly trapped beginners. Keeping permanent mistake logs per week (`WeaknessLogEntrySchema`), revealing a plain-English solution at 3 mistakes, adding Door 4 for 1-door gaps, and regenerating Round 2 on 2+ door gaps solved both.
- **Arbitrary Lecture Slide Ingestion:** Real German university slides (TUM `IN0007`) mix broken LaTeX umlauts and non-matching topics. We added deterministic umlaut normalization plus dynamic LLM-backed custom Warmup and Teach generation (`CustomWarmupSchema`, `CustomTeachSpecSchema`), chronological week locking (`Week 5` unlocks before open `Week 6`; `Week 9` stays locked after `Week 8`), and deterministic procedural PNG wing art (`backend/story_art.py`) so uploaded wings never reuse artwork.

## Accomplishments that we're proud of
- End-to-end working full-stack application with **zero fake UI mocks**: real Python execution, live Amazon Bedrock Nova Pro/Lite structured outputs, live DynamoDB persistence across server restarts, and live S3 note storage.
- True multi-outcome Dreamer adaptation verified across automated backend tests (`test_core.py`, `test_content_and_prompts.py`, `test_security_and_agent.py`, `test_storage.py`, `test_dreamer_weakness.py`) and TypeScript/Next.js builds (`tsc --noEmit`, `next build`).
- Polished UX that explains every failure in plain English and surfaces a judge-ready **Agent Trace** drawer without cluttering student screens.

## What we learned
- Combining a deterministic code verifier + strict `Pydantic v2` schema boundary makes small fast models (`Nova Lite` and `Nova Pro`) feel rock-solid and pedagogically honest.
- Recording mistake frequencies separately from pass/fail completion (`passed_mission` + `cycle_count`) is essential for genuine spaced adaptation rather than one-shot quizzing.

## What's next for FlipPeer (PeerQuest)
- Instructor & TA cohort dashboards aggregating anonymized class-wide blind spots (such as tombstone skips or off-by-one loop bounds) from DynamoDB.
- Expanded sandboxed Verifier tracks for graph algorithms (BFS/DFS cycles), dynamic programming recurrences, and multi-language C++/Java snippets.
```

---

## 3. `* Built with` Tags (Up to 25 Tags)

Add these tags on Devpost:

`python` · `fastapi` · `nextjs` · `react` · `typescript` · `pydantic` · `amazon-bedrock` · `amazon-nova` · `amazon-dynamodb` · `amazon-s3` · `aws` · `uvicorn` · `pypdf` · `ai-agents` · `guardrails` · `rag` · `edtech`
