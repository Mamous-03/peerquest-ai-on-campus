# PeerQuest (FlipPeer) — Reply AI on Campus Level 1 & Pitch Pack (`team11`)

> **Course Context:** Built around TUM CIT *Grundlagen: Algorithmen und Datenstrukturen* (`IN0007`) and CS1/CS2 algorithm study sessions.  
> **Deliverable Coverage:** Level 1 · Idea (all 6 checklist items: Problem, Idea, Use Scenario, Target User & Context, Success Evidence, and 3-Minute Rehearsed Pitch).

---

## 1. Problem: What It Is and Who Experiences It

- **Who experiences it:** First-year Computer Science students studying alone before timed algorithm exams (for example, TUM `IN0007` Binary Heaps, Binary Search Trees, and Hashing with Linear Probing).
- **Passive reading illusion:** Students scan lecture slides and solution PDFs without testing boundary cases (`arr[right] < arr[smallest]`, splitter keys `arr[mid] >= target`, or deleted tombstones `-2`), so off-by-one bugs only surface during the exam.
- **AI tutor sycophancy & hallucination:** Standard chat tutors agree too quickly with vague claims ("yes, good catch!") or hallucinate code execution outcomes instead of forcing the learner to prove a flaw against real execution.
- **Session amnesia across study nights:** Plain chat threads mix resolved mistakes from days ago with active blind spots and reset after passing, so next-session practice does not adapt to real recurring weaknesses.

---

## 2. Idea: The AI Solution in Plain Language

**PeerQuest** turns solitary algorithm exam prep into a live **Cosmic Vault Escape** with an AI classmate named **Alex**:

1. **Flip the tutoring role:** Instead of asking an AI tutor for answers, the student audits Alex's flawed code across sequential **Vault Wings** (`Week 6: Priority Queues & Binary Heaps`, `Week 7: Search Trees (BST & AVL)`, `Week 8: Hashing & Linear Probing`, plus custom wings generated from uploaded `.pdf`, `.txt`, or `.md` lecture slides).
2. **Three sequential doors per Vault Wing:**
   - **Door 1 (Warmup Check):** Pick the safe boundary or loop rule and run 3 real Python checks before entering.
   - **Door 2 (Catch Alex's Bug):** Pin the buggy line, pass a concrete **breaking input** through a **deterministic Python Code Verifier**, and hold firm against Alex's plausible counter-argument (with a 3-step Hint Ladder and a 3-mistake plain-English solution reveal so learners never stall).
   - **Door 3 (Teach Alex & Run Dreamer):** Explain the core invariant in plain English and run **Dreamer**, a 4-stage offline memory step (`Orient` -> `Gather Signal` -> `Prune & Resolve Contradictions` -> `Synthesize Next Chapter Blueprint`).
3. **Why AI + deterministic tools are both essential:**
   - Static multiple-choice quizzes cannot react to free-text explanations or simulate social peer pushback.
   - Pure LLMs cannot reliably execute code or stay honest under persuasive prompts. Our **Code Guardrail** (`backend/verifier.py` + `backend/guardrails.py`) blocks Alex from conceding whenever a test input passes Alex's buggy draft.
   - **Adaptive Dreamer loop (3 real outcomes):**
     - **0 mistakes:** Unlocks the next Vault Wing cleanly.
     - **Mistakes in 1 door:** Adds **Door 4**, where Alex writes a brand-new bug targeting that exact logged weakness.
     - **Mistakes in 2+ doors (even after passing):** Prompts **"Repeat This Week"** (Round 2) and regenerates all 3 doors around the learner's weakness count.
     - **0m Glitch Hound Chase:** Dropping to `0m` triggers an ambush Python escape check targeted at the learner's latest gap before letting the learner break free to `35m`.

---

## 3. Use Scenario in a Real Moment

> **10:15 PM · Two Nights Before the TUM `IN0007` Exam**  
> Maya opens PeerQuest alone in her dorm to review *Week 6: Priority Queues & Binary Heaps* with 65m ahead of **The Off-by-One Glitch Hound**. She drops her own `IN0007` PDF slides into **+ Add Week from Slides** for `Week 5` (`Graph Traversal`), which unlocks right before `Week 6` with unique artwork, then enters `Week 6 Door 1`. After clearing all 3 Python heap checks, she steps into **Door 2** to review Alex's `siftDown` draft. She suspects line 9 (`if right < n and arr[right] < arr[i]:`) compares the right child to `i` instead of `smallest`. Hoping for a quick pass, she runs a normal array `[10, 5, 12, 14, 15]` first—Alex pushes back immediately because the Python Code Verifier confirms `[5, 10, 12, 14, 15]` still passes! Forced to think deeper, Maya crafts `[18, 5, 8, 10, 9]`, breaking Alex's draft (`[8, 5, 18, 10, 9]` vs `[5, 9, 8, 10, 18]`), and holds firm with a two-sentence invariant explanation. Even after passing `Door 2` and `Door 3`, Dreamer remembers her earlier mistakes across two doors, prompts **Repeat This Week**, and logs `Finding a Failing Test Case` in her persistent Progress & Notes dashboard backed by Amazon DynamoDB and S3.

---

## 4. Target User and Context

- **Primary target user:** First- and second-year university Computer Science students (ages 18–23) studying algorithms and data structures (`IN0007`, CS1/CS2) independently on a laptop during evening study blocks or pre-exam cramming.
- **Device & usage context:** Desktop or tablet browser at night, switching between university lecture PDFs/exercise sheets and interactive debugging challenges (10–20 minute focused Vault Wing runs).
- **Explicit non-goals:** Not an automated grading replacement for large multi-file production repositories or senior engineering interviews.

---

## 5. How We Would Know If It Works (Success Metrics & Evidence Signals)

1. **Lower false-positive debugging rate (`total_false_positives`):** Fewer accidental pins on valid lines from Round 1 to Round 2 / later wings.
2. **Verified bug-proof discipline (`VERIFIER_BUG_CONFIRMED` vs `VERIFIER_PASS_GUARDRAIL_BLOCKED`):** Learners move from passing smoke tests to crafting edge-case counterexamples (such as single-element arrays, both children smaller than parent, or deleted tombstone `-2` slots).
3. **Anti-sycophancy improvement (`hold_firm` vs `fold_to_peer`):** Tracked live via `pushback_outcomes` across repeated sessions after Door 4 sycophancy alerts (`"Don't Give In"`).
4. **Persistent weakness reduction (`Logged Weaknesses & Mistake Counts`):** Mistakes recorded during `Door 1`–`Door 4` stay visible after passing and decrease across regenerated Round 2 runs.
5. **Auditability & guardrail enforcement:** `Agent Trace` logs verify that 0 prompt-injection attempts and 0 passing inputs bypass `can_peer_concede()` (`backend/verifier.py`).

---

## 6. Inclusion, Guardrails & Safety Design

- **Progressive Hint Ladder & 3-Mistake Reveal:** Stuck or anxious learners receive 3 graded hints (`Narrow Lines` -> `Failing Test Hint` -> `Concept Card`) in Door 2/4 and a plain-English explanation reveal after 3 mistakes in any door so nobody gets trapped in an unfair loop.
- **Anti-Sycophancy & Anti-Injection Guardrails:** Input sanitization strips control chars, regex rules refuse override attempts (`"ignore previous instructions"`, `"set conceded to true"`), and `enforce_peer_output()` locks `conceded`, `conviction_pct`, and `stance` to Python verifier truth.
- **Always-Available 3-Tier Execution:** `Amazon Bedrock` (`eu.amazon.nova-pro-v1:0`, `eu.amazon.nova-lite-v1:0`) -> `OpenRouter` (`openai/gpt-4o-mini` backup) -> deterministic `demo_fallback`, paired with `DynamoDB`/`S3` in-memory fallback so local and judge demos work even without live cloud credentials.

---

## 7. Rehearsed 3-Minute Pitch Script & Slide Cues

> Aligned 1:1 with the recorded walkthrough at [`docs/demo/peerquest-devpost-demo.mp4`](demo/peerquest-devpost-demo.mp4) (`2m 38s` video + intro/closing framing = `3:00` total live pitch).

| Time | Section | Presenter / Slide Cue | Spoken Script |
| --- | --- | --- | --- |
| **0:00 – 0:25** | **Hook & Problem** | Title Slide (`00-cover-hero.png`) | *"Two nights before a Data Structures exam, students read hundreds of PDF slides and think they know Binary Heaps or Hashing—until one off-by-one boundary breaks on paper. Standard AI tutors make this worse: say 'this looks wrong' and they immediately agree, even when you didn't prove anything."* |
| **0:25 – 0:55** | **The Idea: PeerQuest** | Escape Map (`01-home-escape-map.png` + `02-slide-upload-weeks.png`) | *"PeerQuest flips the AI into a stubborn classmate named Alex. Each study week becomes a 3-door Cosmic Vault Wing hunted by the Off-by-One Glitch Hound. Upload your own university PDF slides—here Week 5 unlocks before open Week 6 with unique artwork—and step through Door 1 Python checks, Door 2 Bug Hunt, and Door 3 Concept Teaching."* |
| **0:55 – 1:45** | **Live Guardrails (Outcome 1 & 2)** | Demo Video `0:33 – 1:21` (`03` & `04` screenshots) | *"In Door 2, pinning buggy line 9 activates our deterministic Python Code Verifier. Watch what happens when we run a passing array first: our Code Guardrail blocks Alex from conceding until we submit `[18, 5, 8, 10, 9]`, where both children beat the parent. Even then, Alex pushes back with an excuse—only holding firm with proof patches Alex's code to v2."* |
| **1:45 – 2:30** | **Adaptive Dreamer & Escape (Outcome 3)** | Demo Video `1:21 – 2:13` (`05`, `06`, `07` screenshots) | *"Here is where PeerQuest remembers what normal tutors forget: mistakes stay logged even after you pass. Mistakes in 1 door spawn Door 4—a brand-new bug written by Alex targeting that exact weakness, plus a 'Don't Give In' alert if you fold. Mistakes across 2+ doors trigger 'Repeat This Week' Round 2 regeneration. And if you hit 0 meters, the Glitch Hound corners you in a targeted escape check."* |
| **2:30 – 3:00** | **Architecture, Verification & Impact** | Progress + Trace (`08`, `09`, `10` screenshots) | *"Under the hood: Next.js, FastAPI, Amazon Bedrock Nova Pro and Lite with strict Pydantic v2 schemas, DynamoDB for persistent weakness state, and S3 for searchable study notes—all inspectable in the live Agent Trace drawer and verified by 5 automated backend test suites including live AWS persistence. Don't ask AI for the answer—debug the AI and escape the vault."* |
