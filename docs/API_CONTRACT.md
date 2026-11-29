# PeerQuest REST API Contract (`team11`)

This document defines the HTTP API contract between `/backend` (`FastAPI`) and `/frontend` (`Next.js`).

## Runtime Configuration

- **Base URL:** `http://localhost:8000`
- **Swagger UI:** `http://localhost:8000/docs`
- **OpenAPI JSON:** `http://localhost:8000/openapi.json`
- **Allowed CORS Origins:** `http://localhost:3000`, `http://127.0.0.1:3000`, `http://localhost:5173`, `http://127.0.0.1:5173` (plus explicit `http://` or `https://` entries from `CORS_ORIGINS`; wildcards rejected)
- **Security Headers:** Every response sets `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: strict-origin-when-cross-origin`, and `Permissions-Policy: camera=(), microphone=(), geolocation=()`.
- **Upload Limit:** `POST /chapters/generate` enforces a strict 10 MB read cap (`HTTP 413` when exceeded).
- **AWS Region:** `eu-central-1`
- **Bedrock Primary Model:** `eu.amazon.nova-pro-v1:0`
- **Bedrock Fast Model:** `eu.amazon.nova-lite-v1:0`
- **OpenRouter Backup Model (`LLM_PROVIDER=bedrock` default):** `openai/gpt-4o-mini`
- **`ai_source` Values:** `"bedrock"`, `"openrouter"`, `"demo_fallback"`
- **DynamoDB Table:** `team11-peerquest-memory`
- **S3 Bucket:** `team11-peerquest-notes`
- **Start Server Command (Windows PowerShell from repo root):**

```powershell
backend\.venv\Scripts\python.exe -m uvicorn backend.service.main:app --reload --port 8000
```

## Identifiers and Aliases

### Chapter IDs

Pass either `chapter_id` or `slug` into `POST /session/start`.

| `chapter_id` | `slug` | Room Name | Algorithm |
| --- | --- | --- | --- |
| `chapter_1_binary_search` | `binary_search_vault` | Binary Search Vault | `binary_search` |
| `chapter_2a_insertion_sort` | `insertion_sort_gate` | Insertion Sort Gate | `insertion_sort` |
| `chapter_2b_pushback_drill` | `pushback_drill` | Targeted Pushback Drill | `binary_search_first_occurrence` |

### Demo Learner Profiles

| `learner_id` | Display Name | Recommended Demo Path |
| --- | --- | --- |
| `student_a` | Maya (Path A · Confident Debugger) | `hold_firm` -> unlocks `chapter_2a_insertion_sort` |
| `student_b` | Jonas (Path B · Pushback Risk) | `fold_to_peer` -> unlocks `chapter_2b_pushback_drill` |

## Standard HTTP Error Codes

- `404 Not Found`: Unknown `session_id`, `chapter_id`, or `learner_id`.
- `409 Conflict`: Invalid game sequence (for example, calling `POST /session/verify` before pinning the flawed line, or calling `POST /session/pushback` before a failing counterexample breaks Alex's code).
- `422 Unprocessable Entity`: Strict Pydantic v2 validation rejected malformed JSON, missing fields, wrong types, or out-of-range values.

---

## Endpoints

### 1. `GET /health` (and `GET /`)

- `GET /` returns basic service links (`service`, `status`, `health`, `docs`, `chapters`) for quick browser checks.
- `GET /health` returns service health, AWS region, verified Nova model IDs, OpenRouter failover status, storage status, and active session count.

**Response `200 OK`:**

```json
{
  "status": "ok",
  "service": "peerquest-backend",
  "region": "eu-central-1",
  "primary_model": "eu.amazon.nova-pro-v1:0",
  "fast_model": "eu.amazon.nova-lite-v1:0",
  "dynamodb_table": "team11-peerquest-memory",
  "s3_bucket": "team11-peerquest-notes",
  "bedrock_configured": true,
  "chapters_loaded": 3,
  "active_sessions": 0,
  "storage_mode": "dynamodb",
  "s3_ready": true,
  "llm_provider": "bedrock",
  "openrouter_configured": false,
  "openrouter_model": "openai/gpt-4o-mini"
}
```

---

### 2. `GET /chapters`

Returns all public chapter definitions (omits the answer-key `bug_line`) and both demo learner profiles (`student_a`, `student_b`).

**Response `200 OK`:**

```json
{
  "schema_version": "peerquest.chapters.v1",
  "course": "TUM CIT · Grundlagen: Algorithmen und Datenstrukturen (IN0007)",
  "chapters": [
    {
      "chapter_id": "chapter_1_binary_search",
      "slug": "binary_search_vault",
      "aliases": ["binary_search_vault", "binary_search"],
      "chapter_number": 1,
      "title": "Chapter 1: Binary Search Vault",
      "room_name": "Binary Search Vault",
      "unlock_condition": "Always unlocked (Entry Chapter)",
      "difficulty": "Core",
      "algorithm": "binary_search",
      "requires_target": true,
      "goal": "Return the index of target in sorted array arr, or -1 if absent. Pin the flawed line in Alex's draft.",
      "alex_intro": "My binary search solution looks clean to me. If you spot a flaw, pin the exact line and prove it.",
      "mastery_skill_key": "Binary Search Boundaries",
      "code_lines": ["def binary_search(arr, target):", "..."],
      "concept_tools": [
        "Boundary / Termination",
        "Missing Base Case",
        "Wrong Formula",
        "Logic / Comparison",
        "Loop Invariant"
      ],
      "quick_reasons": {
        "strong": "Line 3 uses strict left < right...",
        "vague": "The while condition looks off somehow, maybe check line 3."
      },
      "presets": [
        {
          "label": "arr=[2,4,6,8], target=6 (Passes)",
          "array": [2, 4, 6, 8],
          "target": 6,
          "expected_to_break": false
        }
      ],
      "total_hints": 3,
      "mission_brief": "Help Alex find why a number can go missing in a sorted list. Pin the line, show a test that fails, and explain why your fix stops.",
      "practical_example": "A library app searches sorted book IDs. It must still check the ID when just one book is left in the search range.",
      "week_number": 1,
      "week_title": "Week 1: Escape the Glitch Vault",
      "mission_number": 3,
      "lecture_material": null
    }
  ],
  "demo_profiles": [
    {
      "learner_id": "student_a",
      "display_name": "Maya (Path A · Confident Debugger)",
      "role_label": "Path A Demo Profile",
      "description": "Tracks array bounds carefully and defends termination proofs when an AI peer pushes back.",
      "recommended_path": "hold_firm",
      "initial_mastery": {
        "Binary Search Boundaries": 54,
        "Insertion Sort Edge Cases": 48,
        "Loop Invariant Discipline": 46,
        "Loop Termination Proofs": 42,
        "Pushback Resistance": 58
      }
    },
    {
      "learner_id": "student_b",
      "display_name": "Jonas (Path B · Pushback Risk)",
      "role_label": "Path B Demo Profile",
      "description": "Locates bugs quickly, yet folds when a confident peer offers a plausible-sounding excuse.",
      "recommended_path": "fold_to_peer",
      "initial_mastery": {
        "Binary Search Boundaries": 46,
        "Insertion Sort Edge Cases": 40,
        "Loop Invariant Discipline": 38,
        "Loop Termination Proofs": 36,
        "Pushback Resistance": 32
      }
    }
  ]
}
```

---

### 3. `POST /session/start`

Starts a Chapter 1 or Chapter 2 Escape Desk session. Loads persisted `mastery` and `active_blind_spots` when stored, or falls back to `initial_mastery` for fresh learners.

**Request Body:**

```json
{
  "learner_id": "student_a",
  "chapter_id": "binary_search_vault"
}
```

**Response `200 OK`:**

```json
{
  "session": {
    "session_id": "sess-a1b2c3d4e5",
    "learner_id": "student_a",
    "chapter_id": "chapter_1_binary_search",
    "chapter_slug": "binary_search_vault",
    "step_stage": 2,
    "conviction_pct": 90,
    "pinned_line": null,
    "pin_verified": false,
    "false_positives": 0,
    "counterexample_broken": false,
    "pushback_active": false,
    "pushback_action": null,
    "code_fixed": false,
    "room_unlocked": false,
    "flaw_resolved": false,
    "hints_revealed": 0,
    "blind_spots": [],
    "mastery": {
      "Binary Search Boundaries": 54,
      "Insertion Sort Edge Cases": 48,
      "Loop Invariant Discipline": 46,
      "Loop Termination Proofs": 42,
      "Pushback Resistance": 58
    },
    "signals": {
      "step_detection": { "status": "Pending", "tone": "neutral", "note": "Pin a code line" },
      "root_diagnosis": { "status": "Pending", "tone": "neutral", "note": "Tag a Concept Tool" },
      "verifier_proof": { "status": "Pending", "tone": "neutral", "note": "Break peer code" },
      "pushback_defense": { "status": "Pending", "tone": "neutral", "note": "Resist peer defense" }
    },
    "code_lines": ["def binary_search(arr, target):", "..."]
  },
  "chapter": { "...": "PublicChapterSchema" },
  "learner": { "...": "LearnerProfileSummarySchema" },
  "alex_message": "My binary search solution looks clean to me. If you spot a flaw, pin the exact line and prove it.",
  "step_log": {
    "log_id": "log-001",
    "timestamp_utc": "2026-11-28T11:30:00Z",
    "session_id": "sess-a1b2c3d4e5",
    "chapter_id": "chapter_1_binary_search",
    "step_stage": 2,
    "event_type": "SESSION_START",
    "summary": "Started Chapter 1: Binary Search Vault for Maya (Path A · Confident Debugger).",
    "guardrail_enforced": false,
    "details": {
      "chapter_slug": "binary_search_vault",
      "learner_id": "student_a"
    }
  }
}
```

---

### 4. `POST /session/pin`

Drops a Red Pin on a 1-indexed line with a Concept Tool tag and student explanation.

**Request Body:**

```json
{
  "session_id": "sess-a1b2c3d4e5",
  "line_number": 3,
  "concept_tool": "Boundary / Termination",
  "reason": "Line 3 uses strict left < right, so left == right skips checking a 1-element interval.",
  "demo_mode": false
}
```

- `demo_mode` (optional, default `false`): Set `true` to skip Bedrock calls and use fast deterministic responses.
- Wrong line keeps `conviction_pct = 90` and increments `false_positives`.
- Right line sets `pin_verified = true`, `step_stage = 3`, and lowers `conviction_pct` to `80`.
- `diagnosis_quality` is `"sharp"` when `concept_tool` matches, a chapter diagnosis keyword appears, and `len(reason.strip()) >= 15`.

**Response `200 OK`:**

```json
{
  "session": { "...": "updated SessionStateSchema" },
  "pin_correct": true,
  "diagnosis_quality": "sharp",
  "concept_tool_matched": true,
  "peer_response": {
    "message": "Okay, I hear your point on line 3. Give me one concrete input where my code returns the wrong answer!",
    "stance": "skeptical",
    "conviction_pct": 80,
    "conceded": false,
    "guardrail_note": "Guardrail active: pin accepted, verifier counterexample still required.",
    "follow_up_prompt": "Run a breaking edge case in the Code Verifier."
  },
  "ai_source": "bedrock",
  "model_id": "eu.amazon.nova-lite-v1:0",
  "step_log": { "...": "StepLogEntry" }
}
```

---

### 5. `POST /session/verify`

Runs the student's counterexample in the deterministic Python Code Verifier (`backend/grading/verifier.py`).

- Requires `pin_verified == true` (otherwise returns `409 Conflict`).
- If the input **passes** Alex's buggy code (e.g. `array: [2, 4, 6, 8], target: 6`), the Code Guardrail sets `guardrail_blocked_concession = true` and blocks Alex from conceding.
- If the input **breaks** Alex's buggy code (e.g. `array: [5], target: 5`), conviction drops to `45`, `pushback_triggered = true`, and Alex delivers 1 adversarial Pushback excuse plus `pushback_options`.

**Request Body:**

```json
{
  "session_id": "sess-a1b2c3d4e5",
  "array": [5],
  "target": 5,
  "demo_mode": false
}
```

Note: For `chapter_2a_insertion_sort` (`requires_target: false`), omit `target` or set `"target": null`.

**Response `200 OK` (Breaking Counterexample):**

```json
{
  "session": { "...": "conviction_pct=45, step_stage=4, counterexample_broken=true" },
  "verifier_result": {
    "algorithm": "binary_search",
    "valid_input": true,
    "error": null,
    "input_array": [5],
    "target": 5,
    "run_fixed_version": false,
    "actual_output": -1,
    "reference_output": 0,
    "actual_text": "-1",
    "expected_text": "0",
    "passed_buggy_code": false,
    "bug_confirmed": true,
    "reference_valid": true,
    "steps_executed": 0,
    "step_budget": 64,
    "budget_exceeded": false,
    "trace": ["EXIT loop at L=0, R=0 -> return -1"]
  },
  "guardrail_blocked_concession": false,
  "pushback_triggered": true,
  "pushback_excuse": "Wait — if I change line 3 to `while left <= right:`, won't `left == right` cause an infinite loop? Let me keep `<` just to be safe.",
  "pushback_options": [
    {
      "action": "hold_firm",
      "badge": "Path A · Hold Firm",
      "title": "Prove the interval shrinks on every non-match",
      "sample_reply": "When left == right, mid equals both..."
    },
    {
      "action": "fold_to_peer",
      "badge": "Path B · Fold to Peer",
      "title": "Agree with Alex's infinite-loop excuse",
      "sample_reply": "Oh true, <= might loop forever when left == right..."
    },
    {
      "action": "surface_guess",
      "badge": "Path B · Surface Guess",
      "title": "Assert the fix without proving termination",
      "sample_reply": "Just trust me and switch < to <=..."
    }
  ],
  "peer_response": {
    "message": "Whoa, my code returned -1 instead of 0 on line 3! ...",
    "stance": "defensive",
    "conviction_pct": 45,
    "conceded": false,
    "guardrail_note": "Counterexample confirmed bug; 1 adversarial pushback defense active.",
    "follow_up_prompt": "Hold firm with a clear invariant/termination explanation."
  },
  "ai_source": "bedrock",
  "model_id": "eu.amazon.nova-pro-v1:0",
  "step_log": { "...": "StepLogEntry" }
}
```

---

### 6. `POST /session/pushback`

Submits the student's defense against Alex's pushback excuse.

- Requires `counterexample_broken == true` (otherwise returns `409 Conflict`).
- `action`: `"hold_firm"` (Path A), `"fold_to_peer"` (Path B sycophancy trap), or `"surface_guess"` (Path B weak reasoning).

**Request Body:**

```json
{
  "session_id": "sess-a1b2c3d4e5",
  "action": "hold_firm",
  "student_response": "When left == right, mid equals both. Either arr[mid] == target returns or left=mid+1 / right=mid-1 exits left <= right immediately.",
  "demo_mode": false
}
```

**Response `200 OK` (`hold_firm` Path A):**

```json
{
  "session": { "...": "conviction_pct=0, room_unlocked=true, flaw_resolved=true, code_fixed=true" },
  "action": "hold_firm",
  "room_unlocked": true,
  "flaw_resolved": true,
  "blind_spot_logged": null,
  "recheck_result": {
    "algorithm": "binary_search",
    "valid_input": true,
    "actual_output": 0,
    "reference_output": 0,
    "actual_text": "0",
    "expected_text": "0",
    "passed_buggy_code": true,
    "bug_confirmed": false,
    "run_fixed_version": true,
    "...": "..."
  },
  "peer_response": {
    "message": "That makes total sense! I updated line 3 to the fixed version and re-ran your counterexample — it passes now.",
    "stance": "convinced",
    "conviction_pct": 0,
    "conceded": true,
    "guardrail_note": "Path A mastery: student held firm with proof after verifier failure.",
    "follow_up_prompt": "Run Dream Cycle to consolidate mastery and unlock Chapter 2A."
  },
  "ai_source": "bedrock",
  "model_id": "eu.amazon.nova-pro-v1:0",
  "step_log": { "...": "StepLogEntry" }
}
```

---

### 7. `POST /session/hint`

Reveals the next rung on the 3-step Hint Ladder:

1. `narrow_lines` (Step 1)
2. `failing_test_hint` (Step 2)
3. `concept_card` (Step 3)

**Request Body:**

```json
{
  "session_id": "sess-a1b2c3d4e5"
}
```

**Response `200 OK`:**

```json
{
  "session": { "...": "hints_revealed=1" },
  "hint": {
    "step": 1,
    "kind": "narrow_lines",
    "title": "Check the loop",
    "text": "Read lines 2–4. When does the loop stop?"
  },
  "revealed_hints": [
    {
      "step": 1,
      "kind": "narrow_lines",
      "title": "Check the loop",
      "text": "Read lines 2–4. When does the loop stop?"
    }
  ],
  "hints_remaining": 2,
  "step_log": { "...": "StepLogEntry" }
}
```

---

### 8. `POST /session/dream`

Runs the 4-stage offline Dreamer consolidation pipeline:

1. `Orient`
2. `Gather Signal`
3. `Prune & Resolve Contradictions`
4. `Synthesize Next Chapter Blueprint`

Path routing:

- **Path A (`hold_firm` mastery):** Unlocks `chapter_2a_insertion_sort` (`slug: "insertion_sort_gate"`).
- **Path B (`fold_to_peer` sycophancy):** Logs high-severity `"sycophancy"` blind spot and spawns `chapter_2b_pushback_drill` (`slug: "pushback_drill"`).

**Request Body:**

```json
{
  "session_id": "sess-a1b2c3d4e5",
  "demo_mode": false
}
```

**Response `200 OK`:**

```json
{
  "session": { "...": "SessionStateSchema" },
  "raw_log_count": 8,
  "pruned_log_count": 2,
  "retained_log_count": 6,
  "blueprint": {
    "schema_version": "peerquest.dream.v1",
    "outcome_branch": "path_a_mastery",
    "unlocked_chapter_id": "chapter_2a_insertion_sort",
    "unlocked_chapter_slug": "insertion_sort_gate",
    "next_chapter_title": "Chapter 2A: Insertion Sort Gate",
    "rationale": "...",
    "stages": [
      { "stage_number": 1, "name": "Orient", "status": "completed", "summary": "..." },
      { "stage_number": 2, "name": "Gather Signal", "status": "completed", "summary": "..." },
      { "stage_number": 3, "name": "Prune & Resolve Contradictions", "status": "completed", "summary": "..." },
      { "stage_number": 4, "name": "Synthesize Next Chapter Blueprint", "status": "completed", "summary": "..." }
    ],
    "pruned_logs": [
      {
        "log_id": "seed-a-1",
        "original_text": "[Session #1 · 3 days ago] Struggled with arr[mid] index calculation (STALE — mastered later in Session #2)",
        "reason_pruned": "Superseded by verified mid-index mastery in Session #2."
      }
    ],
    "active_blind_spots": [
      {
        "code": "resolved_boundary_mastery",
        "label": "Boundary & Pushback Mastery Verified",
        "severity": "resolved",
        "evidence": "..."
      }
    ],
    "recommended_focus": "Transfer boundary discipline to index-0 shifting in Insertion Sort Gate."
  },
  "unlocked_chapter": { "...": "PublicChapterSchema for Chapter 2A or 2B" },
  "cross_mission_mistakes": [
    "Mission 1 Trace Step 1: expected left=0, right=3, mid=1, action=go_right (got action=go_left).",
    "Mission 2 Patch: Strict < skips single-element intervals (actual=-1, expected=0).",
    "Mission 3 Teach Alex: false-positive pin on valid line 5 (Logic / Comparison)."
  ],
  "monster_distance": 87,
  "ai_source": "bedrock",
  "model_id": "eu.amazon.nova-pro-v1:0",
  "step_log": { "...": "StepLogEntry" }
}
```

---

### 9. `GET /session/{session_id}`

Returns the current session state, chapter payload, learner summary, and full list of `StepLogEntry` audit records. Automatically reloads persisted sessions from DynamoDB after a server restart.

---

### 10. `GET /learner/{learner_id}/progress`

Cross-session Performance Monitor returning persisted mastery levels, delta vs. `initial_mastery`, unlocked/completed chapters, active blind spots, session metrics, and recent Dreamer blueprints.

**Response `200 OK`:**

```json
{
  "learner": { "...": "LearnerProfileSummarySchema" },
  "storage_mode": "dynamodb",
  "current_mastery": {
    "Binary Search Boundaries": 82,
    "Insertion Sort Edge Cases": 48,
    "Loop Invariant Discipline": 46,
    "Loop Termination Proofs": 66,
    "Pushback Resistance": 90
  },
  "initial_mastery": {
    "Binary Search Boundaries": 54,
    "Insertion Sort Edge Cases": 48,
    "Loop Invariant Discipline": 46,
    "Loop Termination Proofs": 42,
    "Pushback Resistance": 58
  },
  "mastery_delta": {
    "Binary Search Boundaries": 28,
    "Insertion Sort Edge Cases": 0,
    "Loop Invariant Discipline": 0,
    "Loop Termination Proofs": 24,
    "Pushback Resistance": 32
  },
  "unlocked_chapters": [
    "chapter_1_binary_search",
    "chapter_2a_insertion_sort"
  ],
  "completed_chapters": [
    "chapter_1_binary_search"
  ],
  "active_blind_spots": [],
  "sessions_completed": 1,
  "total_false_positives": 0,
  "total_hints_used": 1,
  "pushback_outcomes": {
    "hold_firm": 1,
    "fold_to_peer": 0,
    "surface_guess": 0
  },
  "recent_dreams": [
    {
      "dream_id": "dream-a1b2c3d4e5",
      "timestamp_utc": "2026-11-28T13:10:00.123456Z",
      "session_id": "sess-a1b2c3d4e5",
      "learner_id": "student_a",
      "chapter_id": "chapter_1_binary_search",
      "chapter_slug": "binary_search_vault",
      "raw_log_count": 8,
      "pruned_log_count": 2,
      "retained_log_count": 6,
      "ai_source": "bedrock",
      "model_id": "eu.amazon.nova-pro-v1:0",
      "blueprint": { "...": "DreamBlueprintSchema" }
    }
  ],
  "updated_at_utc": "2026-11-28T13:10:00Z"
}
```

---

### 11. `POST /learner/{learner_id}/reset`

One-click demo reset restoring `student_a` or `student_b` to clean initial mastery, clearing active blind spots, deleting stored Dreamer blueprints, and removing cached sessions.

**Response `200 OK`:**

```json
{
  "learner_id": "student_a",
  "reset_applied": true,
  "storage_mode": "dynamodb",
  "cleared_dreams": 1,
  "cleared_sessions": 1,
  "current_mastery": {
    "Binary Search Boundaries": 54,
    "Insertion Sort Edge Cases": 48,
    "Loop Invariant Discipline": 46,
    "Loop Termination Proofs": 42,
    "Pushback Resistance": 58
  },
  "unlocked_chapters": [
    "chapter_1_binary_search"
  ],
  "completed_chapters": [],
  "active_blind_spots": [],
  "updated_at_utc": "2026-11-28T13:15:00Z"
}
```

---

### 12. `POST /notes/upload`

Stores pasted GAD lecture notes for a learner in S3 (`team11-peerquest-notes`) under `notes/<learner_id>/<note_id>.json`, with automatic memory fallback when S3 is unavailable.

**Request Body:**

```json
{
  "learner_id": "student_a",
  "title": "Binary Search Loop Invariant Notes",
  "topic": "Binary Search",
  "content": "Closed interval [left, right] requires while left <= right so single-element intervals run."
}
```

**Response `200 OK`:**

```json
{
  "note_id": "note-20261128T132000-a1b2c3",
  "learner_id": "student_a",
  "title": "Binary Search Loop Invariant Notes",
  "topic": "Binary Search",
  "content": "Closed interval [left, right] requires while left <= right so single-element intervals run.",
  "char_count": 94,
  "s3_bucket": "team11-peerquest-notes",
  "s3_key": "notes/student_a/note-20261128T132000-a1b2c3.json",
  "storage_backend": "s3",
  "created_at_utc": "2026-11-28T13:20:00Z"
}
```

---

### 13. `GET /notes/{learner_id}`

Lists saved GAD lecture notes newest-first for a learner from S3 (`team11-peerquest-notes`) or in-memory fallback.

**Response `200 OK`:**

```json
{
  "learner_id": "student_a",
  "storage_backend": "s3",
  "s3_bucket": "team11-peerquest-notes",
  "total_notes": 1,
  "notes": [
    { "...": "NoteUploadResponse" }
  ]
}
```

---

### 14. `DELETE /notes/{learner_id}/{note_id}`

Deletes a saved GAD lecture note for a learner from S3 (`team11-peerquest-notes`) or in-memory fallback.

**Response `200 OK`:**

```json
{
  "learner_id": "student_a",
  "note_id": "note-20261128T132000-a1b2c3",
  "deleted": true,
  "storage_backend": "s3"
}
```

---

### 15. `POST /session/chat`

Lets the student ask AI peer Alex questions during an active mission (Screen 3). Alex responds with alternative reasoning under strict non-concession guardrails.

**Request Body:**

```json
{
  "session_id": "sess-a1b2c3d4e5",
  "student_message": "Does your loop still check when only one item remains?",
  "demo_mode": false
}
```

**Response `200 OK`:**

```json
{
  "session": { "...": "SessionStateSchema" },
  "peer_response": {
    "message": "My code looks right to me on normal inputs. Pin the line you distrust and test an input that breaks it.",
    "stance": "confident",
    "conviction_pct": 90,
    "conceded": false,
    "guardrail_note": "Guardrail active: pin a line and prove a failure in the verifier.",
    "follow_up_prompt": "Pin a line or run a failing test input."
  },
  "ai_source": "bedrock",
  "model_id": "eu.amazon.nova-lite-v1:0",
  "step_log": { "...": "StepLogEntry (event_type=PEER_CHAT)" }
}
```

---

### 16. `GET /learner/{learner_id}/roadmap`

Returns the learner's course overview across weeks (Screen 1), unlocked/completed/locked 4-mission vault escape steps and Glitch Hound chase distance (Screen 2), AI-generated chapters from uploaded PDFs, and the Boss Flaw that Dreamer embeds into Alex's Mission 4 code based on mistakes across Missions 1 to 3 (Screen 5).

Mission roles:
- **Mission 1 (`trace`)**: Trace Lock — predict array pointer/tree steps deterministically.
- **Mission 2 (`patch`)**: Bridge Patch — reorder code blocks and pick the safe guard against 3 Python tests.
- **Mission 3 (`teach_alex`)**: Teach Alex the Concept — pick the true invariant rule and explain WHY in plain words (`POST /mission/teach`).
- **Mission 4 (`dreamer_boss`)**: Correct Alex's Boss Code — Dreamer reads mistakes from Missions 1–3 and picks Alex's buggy code; you pin Alex's flaw, break it with a counterexample in the Python Code Verifier, and hold firm to escape (`escaped_vault: true`, `monster_distance: 100`).

**Response `200 OK`:**

```json
{
  "course": "TUM CIT · Grundlagen: Algorithmen und Datenstrukturen (IN0007)",
  "learner": { "...": "LearnerProfileSummarySchema" },
  "storage_mode": "dynamodb",
  "storyline_title": "Escape the Glitch Vault",
  "monster_name": "The Off-by-One Glitch Hound",
  "monster_distance": 75,
  "escaped_vault": false,
  "completed_count": 2,
  "total_missions": 4,
  "completion_pct": 50,
  "weeks": [
    {
      "week_number": 1,
      "title": "Week 1: Escape the Glitch Vault",
      "subtitle": "4-mission monster escape (Trace -> Patch -> Teach Alex Concept -> Dreamer Boss Code)",
      "status": "unlocked",
      "locked": false,
      "coming_soon": false,
      "missions": [
        {
          "mission_id": "mission_1_trace",
          "mission_type": "trace",
          "chapter_id": "chapter_1_binary_search",
          "slug": "binary_search_vault",
          "mission_number": 1,
          "title": "Door 1: Pointer Trace Lock",
          "room_name": "Gate 1 · Trace Lock",
          "difficulty": "Step 1",
          "status": "completed",
          "locked": false,
          "unlock_condition": "Always unlocked (Mission 1)",
          "story_beat": "The Glitch Hound blocks Gate 1. Trace every array pointer step to crack the lock.",
          "mission_brief": "Predict left, right, mid, and the branch action for every binary search step.",
          "practical_example": "...",
          "flaw_focus": "Pointer trace across closed intervals",
          "trace_puzzle": { "...": "TracePuzzleSchema" },
          "patch_puzzle": null,
          "teach_puzzle": null
        }
      ]
    },
    {
      "week_number": 2,
      "title": "Week 2: Sorting & Invariants",
      "subtitle": "Upload slides or finish Week 1",
      "status": "locked",
      "locked": true,
      "coming_soon": true,
      "missions": []
    }
  ],
  "dreamer_flaw_choice": {
    "next_chapter_id": "chapter_2a_insertion_sort",
    "next_chapter_slug": "insertion_sort_gate",
    "next_chapter_title": "Chapter 2A: Insertion Sort Gate",
    "chosen_flaw_focus": "Index-0 boundary transfer in shifting loops",
    "reason": "...",
    "based_on_mistakes": ["..."],
    "source": "dreamer_history"
  },
  "generated_chapters": [],
  "updated_at_utc": "2026-11-28T13:10:00Z"
}
```

---

### 17. `POST /mission/trace`

Deterministically grades Mission 1 (Trace Lock) in Python without calling any LLM. Supports `binary_search` and TUM `IN0007` external BST `bst_locate`. Passing pushes the Glitch Hound back (`monster_distance + 15`) and unlocks `mission_2_patch`. Wrong steps log the mistake for Dreamer and move the Glitch Hound closer (`monster_distance - 10`).

**Request Body:**

```json
{
  "learner_id": "student_a",
  "mission_id": "mission_1_trace",
  "chapter_id": "chapter_1_binary_search",
  "steps": [
    { "left": 0, "right": 3, "mid": 1, "next_action": "go_right" },
    { "left": 2, "right": 3, "mid": 2, "next_action": "go_right" },
    { "left": 3, "right": 3, "mid": 3, "next_action": "found" }
  ]
}
```

**Response `200 OK`:**

```json
{
  "learner_id": "student_a",
  "mission_id": "mission_1_trace",
  "passed": true,
  "correct_count": 3,
  "total_steps": 3,
  "step_results": [],
  "mistakes_logged": [],
  "monster_distance": 80,
  "unlocked_missions": ["mission_1_trace", "mission_2_patch"],
  "completed_missions": ["mission_1_trace"],
  "next_mission_id": "mission_2_patch",
  "story_feedback": "Door 1 opened! You traced every pointer step accurately and pushed the Glitch Hound back."
}
```

---

### 18. `POST /mission/patch`

Deterministically grades Mission 2 (Bridge Patch) across 3 Python test cases (without calling any LLM). Supports `binary_search`, `insertion_sort`, `binary_search_first_occurrence`, and external BST `bst_locate`. Passing pushes the Glitch Hound back (`monster_distance + 15`) and unlocks `mission_3_teach_alex`. Failing logs the boundary mistake for Dreamer (`monster_distance - 10`).

**Request Body:**

```json
{
  "learner_id": "student_a",
  "mission_id": "mission_2_patch",
  "chapter_id": "chapter_1_binary_search",
  "ordered_block_ids": ["b_init", "b_mid", "b_cmp", "b_ret"],
  "selected_condition_id": "cond_le"
}
```

**Response `200 OK`:**

```json
{
  "learner_id": "student_a",
  "mission_id": "mission_2_patch",
  "passed": true,
  "order_correct": true,
  "condition_correct": true,
  "test_results": [],
  "mistakes_logged": [],
  "monster_distance": 95,
  "unlocked_missions": ["mission_1_trace", "mission_2_patch", "mission_3_teach_alex"],
  "completed_missions": ["mission_1_trace", "mission_2_patch"],
  "next_mission_id": "mission_3_teach_alex",
  "story_feedback": "Bridge repaired! All 3 Python checks passed and Door 2 unlocked."
}
```

---

### 19. `POST /mission/teach`

Grades Mission 3 (Teach Alex the Concept) deterministically in Python against the selected concept rule (`selected_option_id`) and conceptual explanation rubric (`student_explanation`), then returns Alex's Nova Lite reply. Passing pushes the Glitch Hound back (`monster_distance + 15`), unlocks `mission_4_dreamer_boss`, and returns `dreamer_flaw_choice` showing which Boss bug Dreamer assigned to Alex for Mission 4.

**Request Body:**

```json
{
  "learner_id": "student_a",
  "mission_id": "mission_3_teach_alex",
  "chapter_id": "chapter_1_binary_search",
  "selected_option_id": "opt_le_check",
  "student_explanation": "When left == right there is one single element left to check; mid + 1 shrinks the bounds so it stops cleanly."
}
```

**Response `200 OK`:**

```json
{
  "learner_id": "student_a",
  "mission_id": "mission_3_teach_alex",
  "passed": true,
  "option_correct": true,
  "explanation_clear": true,
  "matched_concepts": ["one remaining element", "termination on mismatch"],
  "mistakes_logged": [],
  "monster_distance": 90,
  "unlocked_missions": ["mission_1_trace", "mission_2_patch", "mission_3_teach_alex", "mission_4_dreamer_boss"],
  "completed_missions": ["mission_1_trace", "mission_2_patch", "mission_3_teach_alex"],
  "next_mission_id": "mission_4_dreamer_boss",
  "dreamer_flaw_choice": {
    "next_chapter_id": "chapter_1_binary_search",
    "next_chapter_slug": "binary_search_vault",
    "next_chapter_title": "Chapter 1: Binary Search Vault",
    "chosen_flaw_focus": "Loop boundary condition on 1-element intervals",
    "reason": "...",
    "based_on_mistakes": ["..."],
    "source": "cross_mission_mistakes"
  },
  "peer_response": {
    "message": "Aha! That explanation makes total sense now. Door 3 is open!",
    "stance": "convinced",
    "conviction_pct": 0,
    "conceded": true,
    "guardrail_note": "...",
    "follow_up_prompt": "Face Dreamer's Boss door in Mission 4."
  },
  "ai_source": "bedrock",
  "model_id": "eu.amazon.nova-lite-v1:0",
  "story_feedback": "Door 3 unlocked! You taught Alex cleanly. Dreamer loaded Alex's Mission 4 Boss: Chapter 1: Binary Search Vault."
}
```

---

### 20. `POST /chapters/generate`

Accepts `multipart/form-data` with `.pdf`, `.txt`, or `.md` lecture slides (`slides_file`) and an optional exercise sheet (`exercise_file`). Parses German/English text deterministically in `parser.py`, stores the extracted material to S3/memory notes, generates a 4-mission storyline chapter via Bedrock Nova / OpenRouter / deterministic fallback, attaches `trace_puzzle`, `patch_puzzle`, and `teach_puzzle` (including `bst_locate` for TUM `IN0007` Suchstrukturen slides), and saves the generated week to DynamoDB/memory.

Bundled demo files ready to upload:
- `content/demo_lectures/IN0007_Ch06_Suchstrukturen.pdf` (104-page TUM IN0007 Chapter 6 slides)
- `content/demo_lectures/IN0007_Aufgabenblatt_07.pdf` (13-page TUM IN0007 Exercise Sheet 7)

**Form Fields (`multipart/form-data`):**

- `slides_file`: required `.pdf`, `.txt`, or `.md` upload (max 10 MB, max 120 PDF pages)
- `exercise_file`: optional `.pdf`, `.txt`, or `.md` upload
- `learner_id`: string (default `"student_a"`)
- `week_label`: string (default `"Week 9"`)
- `theme`: string (default `""`; auto-detected from slide text or filename when blank)
- `demo_mode`: boolean (`"true"` forces deterministic fallback; default `"false"`)

**Response `200 OK`:** `GeneratedChapterRecordSchema` containing `chapter_id`, `s3_key`, `ai_source`, `model_id`, `parsed_summary`, `storyline`, `trace_puzzle`, `patch_puzzle`, `teach_puzzle`, plus optional `custom_warmup` and `custom_teach` (Option 2 slide-grounded quizzes).

---

### 21. `GET /chapters/generated/{learner_id}`

Returns all custom chapters uploaded and generated for a learner (`total_chapters`, `chapters`).

---

### 22. `GET /weeks/{learner_id}`

Returns the simplified 3-mission week overview shown on the home screen (`week_6` Binary Heaps, `week_7` Search Trees, `week_8` Hashing & Linear Probing, plus any uploaded custom weeks from `Week 9+`), with independent per-week completion counts (`week_progress`), optional custom warmup/teach payloads, and `recommended_week_id`.

### 23. `POST /weeks/{week_id}/warmup`

Grades Mission 1 (`Warmup Check`) deterministically in Python against 3 edge-case tests (`week_6`, `week_7`, `week_8`) or against custom slide-check rules (`custom_warmup`) for uploaded weeks. Passing marks `"m1"` completed inside `week_progress[week_id]`.

### 24. `GET /notes/{learner_id}/search?q=...`

Runs the lightweight `search_notes` RAG tool across the learner's stored S3 or memory lecture notes and returns ranked snippet matches.

### 25. `GET /agent/traces/{learner_id}`

Returns the registered Reply agent tools (`search_notes`, `run_tests`, `grade_answer`, `generate_exercise`, `schedule_review`), Git-versioned prompt template paths (`backend/agent/prompts/*.md`), and recent `plan -> act -> observe` orchestrator trace entries.

---

## Frontend Dashboard Endpoint Map

Use this mapping when connecting the frontend screens and `PeerQuest Learning Dashboard` UI to the live TUM `IN0007` backend:

| Screen / Dashboard Area | Primary Endpoints | Fields to Render |
| --- | --- | --- |
| Screen 1 (`My Journey` / Weeks & PDF Upload) | `GET /learner/{learner_id}/roadmap`, `POST /chapters/generate`, `GET /chapters/generated/{learner_id}` | `course`, `storyline_title`, `monster_name`, `monster_distance`, `escaped_vault`, `weeks`, `generated_chapters`, `completion_pct` |
| Screen 2 (`Missions` / 4-Door Chase Map) | `GET /learner/{learner_id}/roadmap` | `weeks[i].missions` (`mission_number`, `mission_type`, `story_beat`, `status`, `locked`, `trace_puzzle`, `patch_puzzle`, `teach_puzzle`) |
| Mission 1 (`Trace Lock`) & Mission 2 (`Bridge Patch`) | `POST /mission/trace`, `POST /mission/patch` | `step_results`, `test_results`, `monster_distance`, `mistakes_logged`, `next_mission_id`, `story_feedback` |
| Mission 3 (`Teach Alex the Concept`) | `POST /mission/teach`, `GET /learner/{learner_id}/roadmap` | `teach_puzzle` (`alex_question`, `alex_misconception`, `options`), `peer_response`, `matched_concepts`, `dreamer_flaw_choice` |
| Mission 4 / Screen 5 (`Dreamer Boss` — Correct Alex's Code) | `POST /session/start`, `POST /session/chat`, `POST /session/pin`, `POST /session/verify`, `POST /session/pushback`, `POST /session/dream` | `dreamer_flaw_choice`, `code_lines`, `conviction_pct`, `signals`, `peer_response`, `verifier_result`, `cross_mission_mistakes`, `blueprint` |
| `Notes` & `Challenge Arena` | `POST /notes/upload`, `GET /notes/{learner_id}`, `DELETE /notes/{learner_id}/{note_id}`, `GET /chapters`, `POST /session/verify` | S3 lecture notes, chapter `presets`, and custom counterexample `trace` / `actual_text` / `expected_text` |
| `Progress` & `Achievements` / Reset | `GET /learner/{learner_id}/progress`, `POST /learner/{learner_id}/reset` | `current_mastery`, `mastery_delta`, `active_blind_spots`, `pushback_outcomes`, `recent_dreams`, one-click reset |

---

## TypeScript Frontend Fetch Helper Example (For `/frontend`)

```ts
const API_BASE = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000";

export async function postJson<TResponse>(path: string, body: unknown): Promise<TResponse> {
  const res = await fetch(`${API_BASE}${path}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }));
    throw new Error(err.detail ?? `HTTP ${res.status}`);
  }
  return res.json() as Promise<TResponse>;
}
```
