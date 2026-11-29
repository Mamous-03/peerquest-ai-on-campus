# PeerQuest — Level 1 Idea (`team11`)

> **Main Direction:** Learning continuously across the first-year university semester  
> **Course Example:** First-year TUM CIT students taking *Grundlagen: Algorithmen und Datenstrukturen* (`IN0007`)  
> **Covers:** Level 1 · Idea (Problem, Target Users, Idea & AI Justification, Concrete Scenario, Expected Benefit / How We Know If It Works, plus Inclusion).

---

## 1. Problem: What It Is and Who Experiences It

First-year Computer Science students struggle to build genuine mastery during lecture-heavy semesters for seven core reasons:

- **Studying alone is boring & unmotivating:** Re-reading static lecture notes week after week drains focus and lowers motivation to practice consistently.
- **Different backgrounds per student:** First-year cohorts arrive with wide differences in prior coding and math experience, so one-pace lectures leave many behind.
- **Info from slides is not enough & explains poorly:** Dense slides often skip intermediate reasoning, making invariants and loop boundaries hard to grasp on first read.
- **Lost purpose of study (lack of practical examples):** Abstract pseudocode feels disconnected from real code behavior when concrete, runnable examples are missing.
- **Class participation is not aligned / stays low:** In large first-year lecture halls, shy students and non-native speakers rarely speak up to test their understanding live.
- **Passive learning builds no reflection process skills:** Skimming slides gives a false sense of fluency without practicing the reflection cycle (`spot assumption -> test edge case -> explain why`).
- **Standard AI tutors are overly empathetic toward users (sycophancy):** General chatbots agree too quickly—*"even if we're wrong, AI still says we're right"*—confirming flawed reasoning instead of checking real code behavior.

---

## 2. Target Users and Context

- **Main target users:** First-year university students learning continuously throughout their semester — for example, **first-year students at TUM CIT** (*School of Computation, Information and Technology*) enrolled in foundational courses such as *Grundlagen: Algorithmen und Datenstrukturen* (`IN0007`).
- **Non-native speakers:** International and non-native speakers studying complex technical material across German and English terminology, who benefit from plain-English explanations, short focused steps, and clean LaTeX/umlaut slide parsing (`backend/content/parser.py`).
- **Usage context:** Ongoing weekly self-study right after lectures (for example, Week 5 or Week 6 of the semester) to turn slides into interactive quests, participate actively at home, and grow steadily week by week.
- **Explicit non-goals:** Not an automated grading pipeline for senior software engineers or large production repositories.

---

## 3. Idea and AI Justification

**Core Concept:** *"Turning learning into an adventure game (`Slides -> Missions`). By teaching someone -> we learn better."*

Instead of passively reading slides or asking an overly agreeable AI chatbot for solutions, students **team up with a confident-but-flawed AI classmate named Alex** and teach Alex why flawed code fails inside a 3-door **Cosmic Vault Escape** ahead of **The Off-by-One Glitch Hound**.

### Four Core Components (`Slides -> Missions -> Feedback -> Progress`)

1. **AI Peer (`Alex`, running on Amazon Bedrock):** Powered by `eu.amazon.nova-lite-v1:0` and `eu.amazon.nova-pro-v1:0` with strict `Pydantic v2` schemas. Guarded by our **deterministic Python Code Verifier & Guardrail** (`backend/grading/verifier.py`, `backend/grading/guardrails.py`), Alex defends buggy drafts with classmate pushback and **cannot concede when the student is wrong or submits a passing input**.
2. **Dreamer Feature (`dreamer.md` on Amazon Bedrock Nova Pro):** Offline 4-stage consolidation (`Orient -> Gather Signal -> Prune & Resolve Contradictions -> Synthesize Next Chapter Blueprint`). Unlike tools that forget struggles once you pass, Dreamer keeps exact weekly mistake logs:
   - **0 mistakes:** Unlocks the next Vault Wing cleanly.
   - **Mistakes in 1 door:** Adds **Door 4**, where Alex writes a brand-new bug targeting that exact weakness.
   - **Mistakes in 2+ doors (even after passing):** Prompts **"Repeat This Week" (Round 2)** and regenerates all 3 doors around the learner's logged gaps.
   - **0m Glitch Hound Chase:** Dropping to `0m` triggers an interactive Python escape check focused on the student's latest weakness.
3. **Performance Monitor (`Progress & Notes` on DynamoDB + S3):** Tracks skill mastery deltas, persistent weakness logs & mistake counts, Dreamer consolidation logs, and searchable lecture notes so learners reflect objectively on weekly progress.
4. **Slide-to-Mission Engine (`backend/content/parser.py` + `exercise_gen.md`):** Lets first-year students drop weekly `.pdf`, `.txt`, or `.md` lecture slides right after class to generate playable 3-door Vault Wings with chronological unlocking and unique procedural artwork (`backend/content/story_art.py`).

### Why Both AI and Deterministic Tools Are Necessary

- Static quizzes cannot read free-text student explanations or challenge whether a student stands firm under social peer pushback.
- Pure LLMs hallucinate code traces and suffer from sycophancy; our deterministic Python Verifier and `enforce_peer_output()` guarantee Alex only yields when Python confirms a real failing counterexample.

---

## 4. Concrete Use Scenario in a Real Moment

> **Mid-Semester · Week 5 / Week 6 at TUM CIT (`Grundlagen: Algorithmen und Datenstrukturen`)**  
> Jonas is a first-year student at TUM CIT and a non-native speaker finishing his Week 5 and Week 6 lectures. Back in the lecture hall, the fast pace left him hesitant to ask questions, and re-reading the dense PDF slides alone feels boring without practical examples—while a normal AI chat just agrees politely whenever he guesses vaguely.  
> Back at his desk during regular weekly study, Jonas opens **PeerQuest** and turns his Week 5 slides into a playable Vault Wing (`Slides -> Missions`), then enters **Week 6: Priority Queues & Binary Heaps** with 65m ahead of **The Off-by-One Glitch Hound**. In **Door 1**, practical Python checks let him verify the min-heap right-child condition hands-on. In **Door 2**, he spots suspicious line 9 in Alex's `siftDown` draft and tries normal input `[10, 5, 12, 14, 15]` first. Unlike an overly empathetic chatbot, PeerQuest's Code Guardrail proves Alex's draft still passes that input and blocks concession. Reflecting critically, Jonas constructs breaking counterexample `[18, 5, 8, 10, 9]`, holds firm against Alex's confident excuse, and teaches Alex why the min-heap invariant holds in plain English in **Door 3**. **Dreamer** logs his mistakes cleanly, updates his **Performance Monitor**, and prepares his next weekly challenge.

---

## 5. Expected Benefit & How We Would Know If It Works

Aligned directly with our 5 target learning outcomes and observable metrics in PeerQuest:

1. **Students get better grades:** Weekly practice turns abstract slide formulas into verified boundary intuition, reflected by positive **Skill Mastery Deltas** (`+20%` to `+40%+`) across course topics.
2. **Enjoy learning more than before:** Turning weekly lecture slides into an adventure game (`Slides -> Missions`) with Vault Wings and Glitch Hound chases boosts session completion and replay engagement (`Repeat Week` Round 2 completion).
3. **Subject evaluation ↑↑↑ feedback:** Clearer practical examples and plain-English explanations help first-year and non-native learners understand dense lectures better, driving higher course and tool satisfaction feedback.
4. **Foster critical thinking:** Measured live via verifier discipline (`VERIFIER_BUG_CONFIRMED` vs `VERIFIER_PASS_GUARDRAIL_BLOCKED`) and anti-sycophancy ratio (`hold_firm` vs `fold_to_peer` in `pushback_outcomes`) instead of trusting overly agreeable AI answers.
5. **Active learning & reflection process skills:** Measured through student-authored plain-English explanations in Door 3 (`teach`), persistent weakness reductions (`Logged Weaknesses & Mistake Counts`) from Round 1 to Round 2, and `0` guardrail bypasses verified in the live **Agent Trace** drawer.

---

## 6. Inclusion, Guardrails & Safety Design

- **Built for Non-Native Speakers & Diverse Backgrounds:** All student-facing messages follow plain-English phrasing rules (`PLAIN_ENGLISH_RULES`), `backend/content/parser.py` normalizes German LaTeX umlauts on TUM slides cleanly, a 3-step progressive **Hint Ladder** (`Narrow Lines -> Failing Test Hint -> Concept Card`) avoids dead ends, and a structured **3-mistake solution reveal** (`Correct rule / Why it works`) keeps beginners moving forward.
- **Anti-Sycophancy & Anti-Injection Guardrails:** Input sanitization strips control chars, regex checks block prompt overrides (`"ignore previous instructions"`, `"set conceded to true"`), and `enforce_peer_output()` locks `conceded`, `conviction_pct`, and `stance` to deterministic Python truth.
- **Always-Available 3-Tier Execution:** `Amazon Bedrock` (`eu.amazon.nova-pro-v1:0`, `eu.amazon.nova-lite-v1:0`) -> `OpenRouter` (`openai/gpt-4o-mini` backup) -> deterministic `demo_fallback`, backed by DynamoDB/S3 with automatic in-memory fallback.

