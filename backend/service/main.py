"""FastAPI backend for PeerQuest (team11) Escape Desk, Code Verifier, and Dreamer."""

from dataclasses import dataclass, field
from datetime import datetime, timezone
import hashlib
import json
import logging
import os
from pathlib import Path
import re
from typing import Any, Optional
import uuid

from dotenv import dotenv_values
from fastapi import FastAPI, File, Form, HTTPException, Request, Response, UploadFile
from fastapi.middleware.cors import CORSMiddleware

from backend.agent.bedrock_client import PeerQuestBedrockClient
from backend.grading.guardrails import sanitize_cors_origins, sanitize_text, validate_safe_id
from backend.agent.orchestrator import AgentOrchestrator
from backend.content.parser import MAX_UPLOAD_BYTES, extract_course_signals, extract_document_text
from backend.agent.prompts import list_prompt_files
from backend.content.story_art import generate_unique_wing_png
from backend.contracts.schemas import (
    AgentTraceEntrySchema,
    AgentTracesResponse,
    BlindSpotSchema,
    ChaptersResponse,
    DreamBlueprintSchema,
    DreamAdaptationSchema,
    DreamHistoryItemSchema,
    DreamRequest,
    DreamResponse,
    DreamerFlawChoiceSchema,
    EscapeChallengeSchema,
    EscapeSubmitRequest,
    EscapeSubmitResponse,
    GeneratedChapterRecordSchema,
    GeneratedChaptersListResponse,
    HealthResponse,
    HintRequest,
    HintResponse,
    HintStepSchema,
    LearnerProfileSummarySchema,
    LearnerProgressResponse,
    LearnerRoadmapResponse,
    NoteDeleteResponse,
    NoteSearchMatchSchema,
    NoteSearchResponse,
    NoteUploadRequest,
    NoteUploadResponse,
    NotesListResponse,
    ParsedDocumentSummarySchema,
    PatchConditionOptionSchema,
    PatchMissionRequest,
    PatchMissionResponse,
    PeerChatRequest,
    PeerChatResponse,
    PeerResponseSchema,
    PinRequest,
    PinResponse,
    PresetCaseSchema,
    PrunedLogSchema,
    PublicChapterSchema,
    PushbackOptionSchema,
    PushbackRequest,
    PushbackResponse,
    RegenerateWeekRequest,
    RegenerateWeekResponse,
    ResetLearnerResponse,
    RoadmapMissionSchema,
    RoadmapWeekSchema,
    SessionDetailResponse,
    SessionStateSchema,
    SignalItemSchema,
    SimpleMissionSchema,
    SimpleWeekSchema,
    StartSessionRequest,
    StartSessionResponse,
    StepLogEntry,
    TeachMissionRequest,
    TeachMissionResponse,
    TeachOptionSchema,
    TeachPuzzleSchema,
    TraceMissionRequest,
    TraceMissionResponse,
    VerifyRequest,
    VerifyResponse,
    WarmupSubmitRequest,
    WarmupSubmitResponse,
    WeaknessLogEntrySchema,
    WeaknessSignalsSchema,
    WeeksOverviewResponse,
)
from backend.paths import REPO_ROOT
from backend.persistence.storage import ENV_PATH, PeerQuestStore, utc_now_iso
from backend.grading.tools import TOOL_SPECS, search_notes
from backend.grading.verifier import (
    _patch_spec,
    _teach_spec,
    build_patch_puzzle,
    build_teach_puzzle,
    build_trace_puzzle,
    can_peer_concede,
    grade_patch_mission,
    grade_teach_mission,
    grade_trace_mission,
    verify_counterexample,
)

logging.basicConfig(level=logging.INFO, format="%(message)s")
logger = logging.getLogger("peerquest.api")

CONTENT_PATH = REPO_ROOT / "content" / "chapters.json"
FRONTEND_STORY_DIR = REPO_ROOT / "frontend" / "public" / "story"


@dataclass
class SessionRecord:
    """In-memory session container for Escape Desk state and audit logs."""

    state: SessionStateSchema
    chapter_id: str
    learner_id: str
    week_id: Optional[str] = None
    mission_key: str = "m2"
    last_breaking_array: Optional[list[int]] = None
    last_breaking_target: Optional[int] = None
    step_logs: list[StepLogEntry] = field(default_factory=list)
    seeded_logs: list[dict[str, Any]] = field(default_factory=list)
    dream_completed: bool = False


def _load_quest_pack(path: Path) -> dict[str, Any]:
    """Load and index chapters and learner profiles from content/chapters.json."""
    with path.open("r", encoding="utf-8") as handle:
        raw = json.load(handle)

    chapters_by_id: dict[str, dict[str, Any]] = {}
    alias_map: dict[str, str] = {}
    for chapter in raw["chapters"]:
        cid = chapter["chapter_id"]
        chapters_by_id[cid] = chapter
        alias_map[cid] = cid
        alias_map[chapter["slug"]] = cid
        for alias in chapter.get("aliases", []):
            alias_map[alias] = cid

    profiles_by_id: dict[str, dict[str, Any]] = {
        profile["learner_id"]: profile for profile in raw["demo_profiles"]
    }

    return {
        "schema_version": raw["schema_version"],
        "course": raw["course"],
        "chapters": raw["chapters"],
        "chapters_by_id": chapters_by_id,
        "alias_map": alias_map,
        "profiles": raw["demo_profiles"],
        "profiles_by_id": profiles_by_id,
    }


QUEST_PACK = _load_quest_pack(CONTENT_PATH)
BEDROCK_CLIENT = PeerQuestBedrockClient()
STORE = PeerQuestStore()
SESSIONS: dict[str, SessionRecord] = {}
MAX_CACHED_SESSIONS = 200


def _orchestrator() -> AgentOrchestrator:
    """Build stateless Reply orchestrator pointing at active STORE and LLM client."""
    return AgentOrchestrator(store=STORE, llm=BEDROCK_CLIENT)


def _cache_session(session_id: str, record: SessionRecord) -> None:
    """Store session in bounded RAM cache while DynamoDB holds older records."""
    while len(SESSIONS) >= MAX_CACHED_SESSIONS and session_id not in SESSIONS:
        oldest = next(iter(SESSIONS))
        SESSIONS.pop(oldest, None)
    SESSIONS[session_id] = record


def _build_cors_origins() -> list[str]:
    """Build allowed CORS origins from local defaults and optional CORS_ORIGINS."""
    origins = [
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ]
    raw_candidates: list[str] = [os.environ.get("CORS_ORIGINS", "")]
    if ENV_PATH.exists():
        env_vals = dotenv_values(ENV_PATH)
        raw_candidates.append(env_vals.get("CORS_ORIGINS") or "")
    for raw in raw_candidates:
        for part in raw.split(","):
            origin = part.strip()
            if origin and origin not in origins:
                origins.append(origin)
    return sanitize_cors_origins(origins)


CHAPTER_ROADMAP_META: dict[str, dict[str, Any]] = {
    "chapter_1_binary_search": {
        "week_number": 1,
        "week_title": "Week 1: Escape the Glitch Vault",
        "mission_number": 3,
        "flaw_focus": "Loop boundary condition on 1-element intervals",
    },
    "chapter_2a_insertion_sort": {
        "week_number": 1,
        "week_title": "Week 1: Escape the Glitch Vault",
        "mission_number": 4,
        "flaw_focus": "Index-0 boundary transfer in shifting loops",
    },
    "chapter_2b_pushback_drill": {
        "week_number": 1,
        "week_title": "Week 1: Escape the Glitch Vault",
        "mission_number": 4,
        "flaw_focus": "Early return on duplicates under peer pushback",
    },
    "chapter_bst_locate": {
        "week_number": 7,
        "week_title": "Week 7: Search Trees (BST & AVL)",
        "mission_number": 2,
        "flaw_focus": "Exact splitter key invariant k1 <= k < k2 in BST locate(k)",
    },
    "chapter_week6_min_heap": {
        "week_number": 6,
        "week_title": "Week 6: Priority Queues & Binary Heaps",
        "mission_number": 2,
        "flaw_focus": "Comparing right child against smallest in binary min-heap siftDown()",
    },
    "chapter_week8_linear_probing": {
        "week_number": 8,
        "week_title": "Week 8: Hashing & Linear Probing",
        "mission_number": 2,
        "flaw_focus": "Skipping deleted tombstones (-2) while searching a hash table",
    },
    "chapter_week6_drill_sift_up": {
        "week_number": 6,
        "week_title": "Week 6: Priority Queues & Binary Heaps",
        "mission_number": 4,
        "flaw_focus": "Root index 0 termination boundary in min-heap siftUp()",
    },
    "chapter_week6_drill_leaf_bound": {
        "week_number": 6,
        "week_title": "Week 6: Priority Queues & Binary Heaps",
        "mission_number": 4,
        "flaw_focus": "Single left-child leaf bound left >= n in min-heap siftDown()",
    },
    "chapter_week7_drill_leaf": {
        "week_number": 7,
        "week_title": "Week 7: Search Trees (BST & AVL)",
        "mission_number": 4,
        "flaw_focus": "Inclusive leaf check arr[left] >= target in external BST locate(k)",
    },
    "chapter_week7_drill_split": {
        "week_number": 7,
        "week_title": "Week 7: Search Trees (BST & AVL)",
        "mission_number": 4,
        "flaw_focus": "Keeping splitter mid in left range (right = mid) in BST locate(k)",
    },
    "chapter_week8_drill_wrap": {
        "week_number": 8,
        "week_title": "Week 8: Hashing & Linear Probing",
        "mission_number": 4,
        "flaw_focus": "Circular modulo wrap-around (idx + 1) % m in linear probing",
    },
    "chapter_week8_drill_steps": {
        "week_number": 8,
        "week_title": "Week 8: Hashing & Linear Probing",
        "mission_number": 4,
        "flaw_focus": "Checking all m hash slots with range(m) in linear probing",
    },
}

GENERATED_BOSS_CHAPTERS: dict[str, dict[str, Any]] = {
    "chapter_week6_min_heap": {
        "chapter_id": "chapter_week6_min_heap",
        "slug": "min_heap_vault",
        "aliases": ["min_heap_vault", "min_heap_sift_down", "heaps"],
        "chapter_number": 6,
        "title": "Week 6 · Binary Min-Heap siftDown()",
        "room_name": "Priority Queue & Min-Heap",
        "mission_brief": "Alex checked arr[right] < arr[i] instead of arr[right] < arr[smallest] in siftDown(). Pin line 9, break it with a heap where both children are smaller, and defend the min-heap invariant.",
        "practical_example": "TUM IN0007 Ch05 Slide 15-16 (Prof. Leis): on [18, 5, 8, 10, 9], swapping 18 with right child 8 violates parent <= children at 5.",
        "unlock_condition": "Lecture 05: Priority Queues & Binary Heaps",
        "difficulty": "Week 6",
        "algorithm": "min_heap_sift_down",
        "requires_target": False,
        "goal": "Restore the binary min-heap invariant top-down so every parent is <= both children.",
        "alex_intro": "My array min-heap siftDown() pushes large keys down just fine. Spot a buggy line and break it with a test heap.",
        "mastery_skill_key": "Loop Invariant Discipline",
        "code_lines": [
            "def sift_down(arr, i=0):",
            "    n = len(arr)",
            "    while True:",
            "        left = 2 * i + 1",
            "        right = 2 * i + 2",
            "        if left >= n:",
            "            break",
            "        smallest = left if arr[left] < arr[i] else i",
            "        if right < n and arr[right] < arr[i]:",
            "            smallest = right",
            "        if smallest == i:",
            "            break",
            "        arr[i], arr[smallest] = arr[smallest], arr[i]",
            "        i = smallest",
            "    return arr",
        ],
        "bug_line": 9,
        "fixed_line_text": "        if right < n and arr[right] < arr[smallest]:",
        "bug_concept_tool": "Boundary / Termination",
        "concept_tools": [
            "Boundary / Termination",
            "Missing Base Case",
            "Wrong Formula",
            "Logic / Comparison",
            "Loop Invariant",
        ],
        "diagnosis_keywords": [
            "smallest",
            "arr[right]",
            "arr[i]",
            "left",
            "both",
            "minimum",
            "min",
            "smaller",
            "invariant",
            "child",
            "children",
            "heap",
        ],
        "quick_reasons": {
            "strong": "Line 9 compares arr[right] < arr[i] instead of arr[smallest], so when both children are smaller it picks the larger right child and breaks the min-heap invariant.",
            "vague": "Line 9 compares the right child to the parent instead of the smaller child.",
        },
        "hint_ladder": [
            {
                "step": 1,
                "kind": "narrow_lines",
                "title": "Inspect lines 8 to 10",
                "text": "Look at how smallest is updated after checking the left child.",
            },
            {
                "step": 2,
                "kind": "failing_test_hint",
                "title": "Test when both children are smaller",
                "text": "Try arr = [18, 5, 8, 10, 9]. Both 5 and 8 are smaller than 18.",
            },
            {
                "step": 3,
                "kind": "concept_card",
                "title": "Pick min(arr[left], arr[right])",
                "text": "Line 9 must check `if right < n and arr[right] < arr[smallest]:` so the minimum child moves to parent i.",
            },
        ],
        "presets": [
            {
                "label": "arr=[10,5,12,14,15] (Passes — right child larger)",
                "array": [10, 5, 12, 14, 15],
                "target": None,
                "expected_to_break": False,
            },
            {
                "label": "arr=[18,5,8,10,9] (Breaks — both children smaller)",
                "array": [18, 5, 8, 10, 9],
                "target": None,
                "expected_to_break": True,
            },
            {
                "label": "arr=[9,2,7] (Passes — 2 < 7 and 7 < 9 swaps 7)",
                "array": [9, 2, 7],
                "target": None,
                "expected_to_break": False,
            },
        ],
        "pushback_defense": {
            "excuse_quote": "Wait — 8 is already smaller than 18! Shouldn't swapping 18 with the right child 8 still reduce the root value?",
            "defense_theme": "Min-heap parent <= both children invariant requires swapping with min(left, right)",
            "options": [
                {
                    "action": "hold_firm",
                    "badge": "Path A · Hold Firm",
                    "title": "Prove arr[right] < arr[smallest] preserves parent <= left and right",
                    "sample_reply": "In a binary min-heap, the new root must be <= BOTH children. If arr=[18,5,8], swapping with right child 8 leaves root 8 > left child 5, violating the heap invariant. Comparing arr[right] < arr[smallest] moves the minimum child 5 to the root.",
                },
                {
                    "action": "fold_to_peer",
                    "badge": "Path B · Fold to Peer",
                    "title": "Agree that swapping any smaller child is enough",
                    "sample_reply": "Okay, swapping with arr[right] < arr[i] is smaller than 18 so keep it.",
                },
                {
                    "action": "surface_guess",
                    "badge": "Path B · Surface Guess",
                    "title": "Tell Alex to swap smallest without stating the heap rule",
                    "sample_reply": "Just write arr[smallest] on line 9 because the test passed.",
                },
            ],
        },
    },
    "chapter_week8_linear_probing": {
        "chapter_id": "chapter_week8_linear_probing",
        "slug": "linear_probing_vault",
        "aliases": ["linear_probing_vault", "hash_linear_probing", "hashing"],
        "chapter_number": 8,
        "title": "Week 8 · Hashing & Linear Probing find(k)",
        "room_name": "Open-Addressing Hash Table",
        "mission_brief": "Alex stops find(k) whenever arr[idx] < 0, treating deleted tombstones (-2) like empty slots (-1). Pin line 7, prove a tombstone hides a key, and defend linear probing invariants.",
        "practical_example": "TUM IN0007 Ch07 Slide 70 (Prof. Leis): deleted marker DEL (-2) must be skipped during find(k) so collided keys later in the probe run stay reachable.",
        "unlock_condition": "Lecture 07: Hashing & Linear Probing",
        "difficulty": "Week 8",
        "algorithm": "hash_linear_probing",
        "requires_target": True,
        "goal": "Find key target in linear-probing table arr (-1 = empty, -2 = deleted tombstone) and return its slot index or -1.",
        "alex_intro": "My open-addressing find(k) stops at empty and deleted slots (< 0) to run fast. Pin any flaw and prove a hidden key fails.",
        "mastery_skill_key": "Loop Termination Proofs",
        "code_lines": [
            "def find_slot(arr, target):",
            "    m = len(arr)",
            "    idx = target % m",
            "    for _ in range(m):",
            "        if arr[idx] == target:",
            "            return idx",
            "        if arr[idx] < 0:",
            "            return -1",
            "        idx = (idx + 1) % m",
            "    return -1",
        ],
        "bug_line": 7,
        "fixed_line_text": "        if arr[idx] == -1:",
        "bug_concept_tool": "Logic / Comparison",
        "concept_tools": [
            "Boundary / Termination",
            "Missing Base Case",
            "Wrong Formula",
            "Logic / Comparison",
            "Loop Invariant",
        ],
        "diagnosis_keywords": [
            "-2",
            "-1",
            "< 0",
            "tombstone",
            "deleted",
            "empty",
            "probe",
            "chain",
            "stop",
            "skip",
            "negative",
            "slot",
            "arr[idx]",
        ],
        "quick_reasons": {
            "strong": "Line 7 stops on arr[idx] < 0, which stops on deleted tombstone -2 instead of continuing past -2 until an empty -1 slot.",
            "vague": "Line 7 treats deleted markers the same as empty hash slots.",
        },
        "hint_ladder": [
            {
                "step": 1,
                "kind": "narrow_lines",
                "title": "Inspect the stop rule on line 7",
                "text": "Read lines 5–9. Note that -1 means truly empty and -2 means deleted tombstone.",
            },
            {
                "step": 2,
                "kind": "failing_test_hint",
                "title": "Test a key sitting after a deleted slot (-2)",
                "text": "Run target=10 on [-2, 10, -1, 13, -1] where 10 % 5 == 0 hits -2 first.",
            },
            {
                "step": 3,
                "kind": "concept_card",
                "title": "Stop only at truly empty (-1)",
                "text": "Line 7 must check `if arr[idx] == -1:` so find(k) probes past -2 tombstones along the collision run.",
            },
        ],
        "presets": [
            {
                "label": "arr=[10,15,-1,13,-1], target=15 (Passes — no tombstone)",
                "array": [10, 15, -1, 13, -1],
                "target": 15,
                "expected_to_break": False,
            },
            {
                "label": "arr=[-2,10,-1,13,-1], target=10 (Breaks — deleted tombstone -2)",
                "array": [-2, 10, -1, 13, -1],
                "target": 10,
                "expected_to_break": True,
            },
            {
                "label": "arr=[14,-1,-1,-1,-2], target=14 (Breaks — wrap past tombstone)",
                "array": [14, -1, -1, -1, -2],
                "target": 14,
                "expected_to_break": True,
            },
        ],
        "pushback_defense": {
            "excuse_quote": "Wait — slot 0 has tombstone -2, meaning nothing lives there anymore. Why waste probes continuing past a deleted slot?",
            "defense_theme": "Linear probing requires skipping deleted tombstones (-2) and stopping only at empty (-1)",
            "options": [
                {
                    "action": "hold_firm",
                    "badge": "Path A · Hold Firm",
                    "title": "Cite probe-chain invariant past deleted tombstones (-2)",
                    "sample_reply": "Keys that collided earlier may sit further along the probe run past deleted tombstone -2. Stopping on < 0 falsely returns -1 for key 10 in [-2, 10, -1, 13, -1]. Only empty slot -1 ends a probe chain safely.",
                },
                {
                    "action": "fold_to_peer",
                    "badge": "Path B · Fold to Peer",
                    "title": "Agree that deleted slots should stop search immediately",
                    "sample_reply": "Okay, keep arr[idx] < 0 so deleted slots return -1 right away.",
                },
                {
                    "action": "surface_guess",
                    "badge": "Path B · Surface Guess",
                    "title": "Say switch < 0 to == -1 without explaining collision runs",
                    "sample_reply": "Just write arr[idx] == -1 because the test passed target=10.",
                },
            ],
        },
    },
    "chapter_bst_locate": {
        "chapter_id": "chapter_bst_locate",
        "slug": "bst_locate_vault",
        "aliases": ["bst_locate_vault", "bst_locate"],
        "chapter_number": 7,
        "title": "Week 7 · External BST locate(k)",
        "room_name": "Search Tree Gate",
        "mission_brief": "Alex changed key >= target to key > target in external BST locate(k). Pin the line, prove an exact splitter fails, and defend k1 <= k < k2.",
        "practical_example": "TUM IN0007 Slide 12 (Prof. Leis): locate(10) in [3, 5, 10, 14, 19, 28] must enter the left subtree at splitter 10, not jump right to 14.",
        "unlock_condition": "Lecture 06: Search Trees (Suchstrukturen)",
        "difficulty": "Week 7",
        "algorithm": "bst_locate",
        "requires_target": True,
        "goal": "Return minimal key >= target in external BST sorted leaves, or -1 (infinity). Pin Alex's flawed splitter comparison.",
        "alex_intro": "My external BST locate(k) returns 10 when searching for 9! Pin any bug and prove it with a breaking key.",
        "mastery_skill_key": "Loop Invariant Discipline",
        "code_lines": [
            "def bst_locate(arr, target):",
            "    left, right = 0, len(arr) - 1",
            "    while left < right:",
            "        mid = (left + right) // 2",
            "        if arr[mid] > target:",
            "            right = mid",
            "        else:",
            "            left = mid + 1",
            "    return arr[left] if arr[left] >= target else -1",
        ],
        "bug_line": 5,
        "fixed_line_text": "        if arr[mid] >= target:",
        "bug_concept_tool": "Boundary / Termination",
        "concept_tools": [
            "Boundary / Termination",
            "Missing Base Case",
            "Wrong Formula",
            "Logic / Comparison",
            "Loop Invariant",
        ],
        "diagnosis_keywords": [
            ">",
            ">=",
            "equal",
            "exact",
            "10",
            "left",
            "right",
            "splitter",
            "invariant",
            "subtree",
            "k1 <=",
            "leaf",
            "suchbaum",
            "boundary",
            "arr[mid]",
        ],
        "quick_reasons": {
            "strong": "Line 5 uses strict arr[mid] > target, so exact splitter keys like target=10 branch right and return 14 instead of 10.",
            "vague": "The comparison on line 5 skips equal splitter keys.",
        },
        "hint_ladder": [
            {
                "step": 1,
                "kind": "narrow_lines",
                "title": "Inspect the subtree split",
                "text": "Read lines 4–8. Which subtree holds keys <= splitter arr[mid]?",
            },
            {
                "step": 2,
                "kind": "failing_test_hint",
                "title": "Test an exact splitter key",
                "text": "Run locate(10) on [3, 5, 10, 14, 19, 28]. Where does arr[mid] > 10 go?",
            },
            {
                "step": 3,
                "kind": "concept_card",
                "title": "Keep k1 <= k < k2",
                "text": "By TUM Slide 12, left subtree keys obey k1 <= key(v). Use `if arr[mid] >= target:` so exact matches go left.",
            },
        ],
        "presets": [
            {
                "label": "arr=[3,5,10,14,19,28], target=9 (Passes)",
                "array": [3, 5, 10, 14, 19, 28],
                "target": 9,
                "expected_to_break": False,
            },
            {
                "label": "arr=[3,5,10,14,19,28], target=10 (Breaks — exact splitter)",
                "array": [3, 5, 10, 14, 19, 28],
                "target": 10,
                "expected_to_break": True,
            },
            {
                "label": "arr=[3,5,10,14,19,28], target=3 (Passes)",
                "array": [3, 5, 10, 14, 19, 28],
                "target": 3,
                "expected_to_break": False,
            },
        ],
        "pushback_defense": {
            "excuse_quote": "Wait — in an external BST, shouldn't exact matches like key == target jump right just like > splitters? Keeping > looks cleaner!",
            "defense_theme": "External BST invariant k1 <= key(v) < k2 (left subtree includes equality)",
            "options": [
                {
                    "action": "hold_firm",
                    "badge": "Path A · Hold Firm",
                    "title": "Cite k1 <= k < k2 left-inclusive invariant",
                    "sample_reply": "In external BSTs, left subtree holds k1 <= key(v) and right holds strictly greater k2 > key(v). When target == key(v), locate(target) must branch left with >= so it lands on leaf 10 and still halves [left..right].",
                },
                {
                    "action": "fold_to_peer",
                    "badge": "Path B · Fold to Peer",
                    "title": "Agree that > should handle equality on the right",
                    "sample_reply": "Okay, keep arr[mid] > target and assume equal keys belong on the right.",
                },
                {
                    "action": "surface_guess",
                    "badge": "Path B · Surface Guess",
                    "title": "Tell Alex to swap > to >= without citing the tree invariant",
                    "sample_reply": "Just use >= instead of >. It passed target=10 so leave it.",
                },
            ],
        },
    },
    "chapter_week6_drill_sift_up": {
        "chapter_id": "chapter_week6_drill_sift_up",
        "slug": "min_heap_sift_up_drill",
        "aliases": ["min_heap_sift_up_drill", "min_heap_sift_up"],
        "chapter_number": 6,
        "title": "Week 6 Drill · Binary Min-Heap siftUp()",
        "room_name": "Min-Heap siftUp() Root Drill",
        "mission_brief": "Alex wrote while i > 1 in siftUp(), so small inserted keys stop one step below root index 0. Pin line 3, break it with [5, 8, 10, 1], and prove i > 0.",
        "practical_example": "Inserting key 1 at index 3 of [5, 8, 10, 1] swaps with 8 to index 1, then stops instead of swapping with root 5.",
        "unlock_condition": "Dreamer Weakness Drill · Week 6",
        "difficulty": "Week 6 Drill",
        "algorithm": "min_heap_sift_up",
        "requires_target": False,
        "goal": "Restore min-heap order bottom-up by sifting the last key up to root index 0 when smaller.",
        "alex_intro": "My siftUp() helper avoids checking index 0 by stopping at i > 1. Pin any flaw and break it with a test heap.",
        "mastery_skill_key": "Loop Invariant Discipline",
        "code_lines": [
            "def sift_up(arr):",
            "    i = len(arr) - 1",
            "    while i > 1:",
            "        parent = (i - 1) // 2",
            "        if arr[i] >= arr[parent]:",
            "            break",
            "        arr[i], arr[parent] = arr[parent], arr[i]",
            "        i = parent",
            "    return arr",
        ],
        "bug_line": 3,
        "fixed_line_text": "    while i > 0:",
        "bug_concept_tool": "Boundary / Termination",
        "concept_tools": [
            "Boundary / Termination",
            "Missing Base Case",
            "Wrong Formula",
            "Logic / Comparison",
            "Loop Invariant",
        ],
        "diagnosis_keywords": [
            "0",
            "root",
            "i > 1",
            "i > 0",
            "parent",
            "index 1",
            "stop",
            "boundary",
            "sift",
        ],
        "quick_reasons": {
            "strong": "Line 3 uses while i > 1, so keys reaching child index 1 or 2 never compare against root index 0; it must use while i > 0.",
            "vague": "Line 3 stops too early before checking the root.",
        },
        "hint_ladder": [
            {
                "step": 1,
                "kind": "narrow_lines",
                "title": "Inspect line 3 loop guard",
                "text": "Trace what happens when i equals 1 and its parent is index 0.",
            },
            {
                "step": 2,
                "kind": "failing_test_hint",
                "title": "Test a minimum inserted at the end",
                "text": "Try arr = [5, 8, 10, 1] or [9, 3]. Key 1 stops at index 1 instead of index 0.",
            },
            {
                "step": 3,
                "kind": "concept_card",
                "title": "Compare all the way to root index 0",
                "text": "Line 3 must be `while i > 0:` so nodes at index 1 or 2 can swap with root index 0.",
            },
        ],
        "presets": [
            {
                "label": "arr=[2,5,8,4] (Passes — stops at parent 2)",
                "array": [2, 5, 8, 4],
                "target": None,
                "expected_to_break": False,
            },
            {
                "label": "arr=[5,8,10,1] (Breaks — stops before root 0)",
                "array": [5, 8, 10, 1],
                "target": None,
                "expected_to_break": True,
            },
            {
                "label": "arr=[9,3] (Breaks — index 1 never checks root)",
                "array": [9, 3],
                "target": None,
                "expected_to_break": True,
            },
        ],
        "pushback_defense": {
            "excuse_quote": "Wait — if i == 0 has no parent, stopping at i > 1 avoids touching index 0. Doesn't the parent swap at i=3 already move the key up?",
            "defense_theme": "siftUp must run while i > 0 so child index 1 and 2 compare with root index 0",
            "options": [
                {
                    "action": "hold_firm",
                    "badge": "Path A · Hold Firm",
                    "title": "Prove i == 1 and i == 2 still need to compare with root index 0",
                    "sample_reply": "In a 0-indexed heap, children 1 and 2 have parent (i - 1) // 2 == 0. Stopping at while i > 1 skips comparing index 1 or 2 against root index 0, leaving [5, 1, 10, 8] broken. Using while i > 0 safely stops at i == 0.",
                },
                {
                    "action": "fold_to_peer",
                    "badge": "Path B · Fold to Peer",
                    "title": "Agree that while i > 1 is safe enough",
                    "sample_reply": "Okay, keep while i > 1 so root index 0 stays untouched.",
                },
                {
                    "action": "surface_guess",
                    "badge": "Path B · Surface Guess",
                    "title": "Say change 1 to 0 without explaining parent 0",
                    "sample_reply": "Just write while i > 0 because the test passed.",
                },
            ],
        },
    },
    "chapter_week6_drill_leaf_bound": {
        "chapter_id": "chapter_week6_drill_leaf_bound",
        "slug": "min_heap_leaf_drill",
        "aliases": ["min_heap_leaf_drill", "min_heap_leaf_bound"],
        "chapter_number": 6,
        "title": "Week 6 Drill · Min-Heap Last-Leaf Bound",
        "room_name": "Min-Heap Leaf Boundary Drill",
        "mission_brief": "Alex wrote if left >= n - 1: break in siftDown(), skipping any node that has only a left child at index n - 1. Pin line 6, break it with [12, 5, 8, 7], and prove left >= n.",
        "practical_example": "In [12, 5, 8, 7], 12 sifts to index 1 (left=3 == n-1). Stopping at left >= n - 1 leaves parent 12 > child 7.",
        "unlock_condition": "Dreamer Weakness Drill · Week 6",
        "difficulty": "Week 6 Drill",
        "algorithm": "min_heap_leaf_bound",
        "requires_target": False,
        "goal": "Sift down to every valid child including a single left child at index n - 1.",
        "alex_intro": "If left reaches n - 1 there is no right child, so my siftDown() stops early. Pin any bug and prove it with a heap.",
        "mastery_skill_key": "Loop Invariant Discipline",
        "code_lines": [
            "def sift_down_leaf(arr, i=0):",
            "    n = len(arr)",
            "    while True:",
            "        left = 2 * i + 1",
            "        right = 2 * i + 2",
            "        if left >= n - 1:",
            "            break",
            "        smallest = left if arr[left] < arr[i] else i",
            "        if right < n and arr[right] < arr[smallest]:",
            "            smallest = right",
            "        if smallest == i:",
            "            break",
            "        arr[i], arr[smallest] = arr[smallest], arr[i]",
            "        i = smallest",
            "    return arr",
        ],
        "bug_line": 6,
        "fixed_line_text": "        if left >= n:",
        "bug_concept_tool": "Boundary / Termination",
        "concept_tools": [
            "Boundary / Termination",
            "Missing Base Case",
            "Wrong Formula",
            "Logic / Comparison",
            "Loop Invariant",
        ],
        "diagnosis_keywords": [
            "n - 1",
            "left >= n",
            "left",
            "single",
            "leaf",
            "child",
            "last",
            "bound",
            "heap",
        ],
        "quick_reasons": {
            "strong": "Line 6 breaks on left >= n - 1 instead of left >= n, skipping a valid single left child at index n - 1 and breaking the min-heap invariant.",
            "vague": "Line 6 breaks one index too early on the left child check.",
        },
        "hint_ladder": [
            {
                "step": 1,
                "kind": "narrow_lines",
                "title": "Inspect line 6 leaf condition",
                "text": "When n = 4 and left = 3, is index 3 inside the array?",
            },
            {
                "step": 2,
                "kind": "failing_test_hint",
                "title": "Test an even-length heap",
                "text": "Try arr = [12, 5, 8, 7] or [10, 3]. The last element is a valid left child at n - 1.",
            },
            {
                "step": 3,
                "kind": "concept_card",
                "title": "Break only when left >= n",
                "text": "Line 6 must be `if left >= n:` so index n - 1 is still compared with parent i.",
            },
        ],
        "presets": [
            {
                "label": "arr=[10,4,8,12,15] (Passes — odd size)",
                "array": [10, 4, 8, 12, 15],
                "target": None,
                "expected_to_break": False,
            },
            {
                "label": "arr=[12,5,8,7] (Breaks — skips left child at n-1)",
                "array": [12, 5, 8, 7],
                "target": None,
                "expected_to_break": True,
            },
            {
                "label": "arr=[10,3] (Breaks — two-node heap)",
                "array": [10, 3],
                "target": None,
                "expected_to_break": True,
            },
        ],
        "pushback_defense": {
            "excuse_quote": "Wait — if left == n - 1, there is no right child pair! Why check a node that only has one child at the end?",
            "defense_theme": "Single left child at index n - 1 is valid in a complete binary tree and must obey parent <= child",
            "options": [
                {
                    "action": "hold_firm",
                    "badge": "Path A · Hold Firm",
                    "title": "Cite complete-heap invariant for single left child at n - 1",
                    "sample_reply": "In an even-sized complete min-heap, the last internal node has one valid left child at index n - 1. Breaking on left >= n - 1 skips comparing parent i with arr[n - 1], leaving [5, 12, 8, 7] invalid. Using left >= n preserves parent <= child.",
                },
                {
                    "action": "fold_to_peer",
                    "badge": "Path B · Fold to Peer",
                    "title": "Agree that nodes with one child can skip sifting",
                    "sample_reply": "Okay, leave left >= n - 1 so partial nodes stop early.",
                },
                {
                    "action": "surface_guess",
                    "badge": "Path B · Surface Guess",
                    "title": "Say change n - 1 to n without explaining index n - 1",
                    "sample_reply": "Just write left >= n because the test passed.",
                },
            ],
        },
    },
    "chapter_week7_drill_leaf": {
        "chapter_id": "chapter_week7_drill_leaf",
        "slug": "bst_locate_leaf_drill",
        "aliases": ["bst_locate_leaf_drill", "bst_locate_leaf"],
        "chapter_number": 7,
        "title": "Week 7 Drill · External BST Leaf Check",
        "room_name": "BST Leaf Equality Drill",
        "mission_brief": "Alex changed the leaf return check on line 9 to arr[left] > target, rejecting exact matches. Pin line 9, break it with target=28, and defend >= target.",
        "practical_example": "On [3, 5, 10, 14, 19, 28], locate(28) stops at leaf 28, yet arr[left] > 28 falsely returns -1.",
        "unlock_condition": "Dreamer Weakness Drill · Week 7",
        "difficulty": "Week 7 Drill",
        "algorithm": "bst_locate_leaf",
        "requires_target": True,
        "goal": "Return minimal leaf key >= target, or -1 if all keys are strictly smaller than target.",
        "alex_intro": "My external BST locate(k) finds the next strictly larger leaf cleanly. Pin any flaw and prove an exact leaf fails.",
        "mastery_skill_key": "Loop Invariant Discipline",
        "code_lines": [
            "def bst_locate_leaf(arr, target):",
            "    left, right = 0, len(arr) - 1",
            "    while left < right:",
            "        mid = (left + right) // 2",
            "        if arr[mid] >= target:",
            "            right = mid",
            "        else:",
            "            left = mid + 1",
            "    return arr[left] if arr[left] > target else -1",
        ],
        "bug_line": 9,
        "fixed_line_text": "    return arr[left] if arr[left] >= target else -1",
        "bug_concept_tool": "Logic / Comparison",
        "concept_tools": [
            "Boundary / Termination",
            "Missing Base Case",
            "Wrong Formula",
            "Logic / Comparison",
            "Loop Invariant",
        ],
        "diagnosis_keywords": [
            ">",
            ">=",
            "exact",
            "equal",
            "leaf",
            "arr[left]",
            "-1",
            "return",
            "target",
        ],
        "quick_reasons": {
            "strong": "Line 9 checks arr[left] > target instead of >=, so exact key matches on the final leaf falsely return -1.",
            "vague": "Line 9 uses strict > on the returned leaf.",
        },
        "hint_ladder": [
            {
                "step": 1,
                "kind": "narrow_lines",
                "title": "Inspect the return line 9",
                "text": "The loop lands on the right leaf, yet check what happens when arr[left] == target.",
            },
            {
                "step": 2,
                "kind": "failing_test_hint",
                "title": "Test an exact key present in leaves",
                "text": "Run target=28 or target=10 on [3, 5, 10, 14, 19, 28].",
            },
            {
                "step": 3,
                "kind": "concept_card",
                "title": "Include exact matches with >=",
                "text": "Line 9 must return `arr[left] if arr[left] >= target else -1`.",
            },
        ],
        "presets": [
            {
                "label": "arr=[3,5,10,14,19,28], target=9 (Passes — strictly greater leaf)",
                "array": [3, 5, 10, 14, 19, 28],
                "target": 9,
                "expected_to_break": False,
            },
            {
                "label": "arr=[3,5,10,14,19,28], target=28 (Breaks — exact leaf returns -1)",
                "array": [3, 5, 10, 14, 19, 28],
                "target": 28,
                "expected_to_break": True,
            },
            {
                "label": "arr=[3,5,10,14,19,28], target=10 (Breaks — exact splitter leaf)",
                "array": [3, 5, 10, 14, 19, 28],
                "target": 10,
                "expected_to_break": True,
            },
        ],
        "pushback_defense": {
            "excuse_quote": "Wait — if target == 28, maybe locate should only return keys strictly greater than target. Keeping > looks cleaner!",
            "defense_theme": "External BST locate(k) returns the minimal key >= k, including exact matches",
            "options": [
                {
                    "action": "hold_firm",
                    "badge": "Path A · Hold Firm",
                    "title": "Prove locate(k) defines minimal key >= k including equality",
                    "sample_reply": "External BST locate(k) finds the smallest stored key >= k. Checking arr[left] > target rejects exact matches like target=28 and falsely returns -1. Line 9 must use arr[left] >= target.",
                },
                {
                    "action": "fold_to_peer",
                    "badge": "Path B · Fold to Peer",
                    "title": "Agree that strict > is fine on the leaf",
                    "sample_reply": "Okay, keep arr[left] > target so exact matches return -1.",
                },
                {
                    "action": "surface_guess",
                    "badge": "Path B · Surface Guess",
                    "title": "Say change > to >= without explaining locate(k)",
                    "sample_reply": "Just use >= on line 9 because target=28 passed.",
                },
            ],
        },
    },
    "chapter_week7_drill_split": {
        "chapter_id": "chapter_week7_drill_split",
        "slug": "bst_locate_split_drill",
        "aliases": ["bst_locate_split_drill", "bst_locate_split"],
        "chapter_number": 7,
        "title": "Week 7 Drill · External BST Splitter Bound",
        "room_name": "BST Splitter Inclusion Drill",
        "mission_brief": "Alex wrote right = mid - 1 on line 6, dropping valid candidate arr[mid] when arr[mid] >= target. Pin line 6, break it with target=10, and defend right = mid.",
        "practical_example": "On [3, 5, 10, 14, 19, 28], target=10 hits mid=2 (key 10), then right = mid - 1 = 1 discards 10 and fails with -1.",
        "unlock_condition": "Dreamer Weakness Drill · Week 7",
        "difficulty": "Week 7 Drill",
        "algorithm": "bst_locate_split",
        "requires_target": True,
        "goal": "Keep candidate splitter arr[mid] inside [left..right] whenever arr[mid] >= target.",
        "alex_intro": "Since we checked arr[mid] already, shrinking right = mid - 1 looks faster. Pin any flaw and break it with a key.",
        "mastery_skill_key": "Loop Invariant Discipline",
        "code_lines": [
            "def bst_locate_split(arr, target):",
            "    left, right = 0, len(arr) - 1",
            "    while left < right:",
            "        mid = (left + right) // 2",
            "        if arr[mid] >= target:",
            "            right = mid - 1",
            "        else:",
            "            left = mid + 1",
            "    return arr[left] if arr[left] >= target else -1",
        ],
        "bug_line": 6,
        "fixed_line_text": "            right = mid",
        "bug_concept_tool": "Loop Invariant",
        "concept_tools": [
            "Boundary / Termination",
            "Missing Base Case",
            "Wrong Formula",
            "Logic / Comparison",
            "Loop Invariant",
        ],
        "diagnosis_keywords": [
            "mid",
            "mid - 1",
            "right = mid",
            "candidate",
            "skip",
            "drop",
            "invariant",
            "10",
            "splitter",
        ],
        "quick_reasons": {
            "strong": "Line 6 sets right = mid - 1, discarding arr[mid] even though arr[mid] >= target may be the smallest valid answer; it must keep right = mid.",
            "vague": "Line 6 shrinks right past mid and loses the answer.",
        },
        "hint_ladder": [
            {
                "step": 1,
                "kind": "narrow_lines",
                "title": "Inspect line 6 update",
                "text": "When arr[mid] >= target, could arr[mid] itself be the smallest key >= target?",
            },
            {
                "step": 2,
                "kind": "failing_test_hint",
                "title": "Test an exact splitter key",
                "text": "Run target=10 or target=19 on [3, 5, 10, 14, 19, 28].",
            },
            {
                "step": 3,
                "kind": "concept_card",
                "title": "Keep mid inside [left..right]",
                "text": "Line 6 must use `right = mid` because mid = (left + right) // 2 < right still shrinks the interval.",
            },
        ],
        "presets": [
            {
                "label": "arr=[3,5,10,14,19,28], target=4 (Passes — skips 10 safely)",
                "array": [3, 5, 10, 14, 19, 28],
                "target": 4,
                "expected_to_break": False,
            },
            {
                "label": "arr=[3,5,10,14,19,28], target=10 (Breaks — drops splitter 10)",
                "array": [3, 5, 10, 14, 19, 28],
                "target": 10,
                "expected_to_break": True,
            },
            {
                "label": "arr=[3,5,10,14,19,28], target=19 (Breaks — drops splitter 19)",
                "array": [3, 5, 10, 14, 19, 28],
                "target": 19,
                "expected_to_break": True,
            },
        ],
        "pushback_defense": {
            "excuse_quote": "Wait — in standard binary search we always use right = mid - 1! Wouldn't right = mid cause an infinite loop?",
            "defense_theme": "Floor division mid = (left + right) // 2 < right guarantees termination with right = mid",
            "options": [
                {
                    "action": "hold_firm",
                    "badge": "Path A · Hold Firm",
                    "title": "Prove arr[mid] must stay in range and floor mid < right terminates",
                    "sample_reply": "In locate(k), arr[mid] >= target makes arr[mid] a valid candidate answer, so right = mid - 1 discards key 10 and returns -1. Because while left < right uses floor mid < right, right = mid always shrinks [left..right] and terminates.",
                },
                {
                    "action": "fold_to_peer",
                    "badge": "Path B · Fold to Peer",
                    "title": "Agree to keep right = mid - 1",
                    "sample_reply": "Okay, keep right = mid - 1 to match standard binary search.",
                },
                {
                    "action": "surface_guess",
                    "badge": "Path B · Surface Guess",
                    "title": "Say write right = mid without proving termination",
                    "sample_reply": "Just write right = mid because target=10 passed.",
                },
            ],
        },
    },
    "chapter_week8_drill_wrap": {
        "chapter_id": "chapter_week8_drill_wrap",
        "slug": "linear_probing_wrap_drill",
        "aliases": ["linear_probing_wrap_drill", "hash_linear_probing_wrap"],
        "chapter_number": 8,
        "title": "Week 8 Drill · Linear Probing Wrap-Around",
        "room_name": "Hash Wrap-Around Drill",
        "mission_brief": "Alex updated idx = idx + 1 on line 11 without % m, stopping when probes pass the end of the table. Pin line 11, break it with target=14 on [14, -1, -1, 8, 9], and defend modulo wrap-around.",
        "practical_example": "Key 14 hashes to 14 % 5 = 4 (occupied by 9) and wraps to slot 0. Without % m, idx becomes 5 and misses key 14.",
        "unlock_condition": "Dreamer Weakness Drill · Week 8",
        "difficulty": "Week 8 Drill",
        "algorithm": "hash_linear_probing_wrap",
        "requires_target": True,
        "goal": "Wrap linear probes circularly from slot m - 1 back to slot 0 with (idx + 1) % m.",
        "alex_intro": "My find_slot_wrap() increments idx += 1 linearly along the table. Pin any bug and prove a wrapped key fails.",
        "mastery_skill_key": "Loop Termination Proofs",
        "code_lines": [
            "def find_slot_wrap(arr, target):",
            "    m = len(arr)",
            "    idx = target % m",
            "    steps = 0",
            "    while steps < m:",
            "        if arr[idx] == target:",
            "            return idx",
            "        if arr[idx] == -1:",
            "            return -1",
            "        steps += 1",
            "        idx = idx + 1",
            "    return -1",
        ],
        "bug_line": 11,
        "fixed_line_text": "        idx = (idx + 1) % m",
        "bug_concept_tool": "Wrong Formula",
        "concept_tools": [
            "Boundary / Termination",
            "Missing Base Case",
            "Wrong Formula",
            "Logic / Comparison",
            "Loop Invariant",
        ],
        "diagnosis_keywords": [
            "% m",
            "wrap",
            "modulo",
            "mod",
            "circular",
            "slot 0",
            "m - 1",
            "idx + 1",
            "end",
        ],
        "quick_reasons": {
            "strong": "Line 11 uses idx = idx + 1 instead of (idx + 1) % m, so probes starting near the end of the table fail to wrap circularly to slot 0.",
            "vague": "Line 11 does not wrap idx back to the start of the hash table.",
        },
        "hint_ladder": [
            {
                "step": 1,
                "kind": "narrow_lines",
                "title": "Inspect line 11 index update",
                "text": "What happens when idx reaches len(arr) - 1 and still needs to probe?",
            },
            {
                "step": 2,
                "kind": "failing_test_hint",
                "title": "Test a key wrapping past slot m - 1",
                "text": "Run target=14 on [14, -1, -1, 8, 9] where 14 % 5 == 4.",
            },
            {
                "step": 3,
                "kind": "concept_card",
                "title": "Wrap circularly with % m",
                "text": "Line 11 must compute `idx = (idx + 1) % m` while `steps < m` bounds total probes.",
            },
        ],
        "presets": [
            {
                "label": "arr=[10,15,-1,13,-1], target=15 (Passes — no wrap)",
                "array": [10, 15, -1, 13, -1],
                "target": 15,
                "expected_to_break": False,
            },
            {
                "label": "arr=[14,-1,-1,8,9], target=14 (Breaks — wraps from slot 4 to 0)",
                "array": [14, -1, -1, 8, 9],
                "target": 14,
                "expected_to_break": True,
            },
            {
                "label": "arr=[14,-1,-1,-1,-2], target=14 (Breaks — wraps past tombstone)",
                "array": [14, -1, -1, -1, -2],
                "target": 14,
                "expected_to_break": True,
            },
        ],
        "pushback_defense": {
            "excuse_quote": "Wait — if a probe hits the end of the array, shouldn't it stop so idx never goes out of bounds?",
            "defense_theme": "Open addressing treats array indices modulo m so collision chains wrap to slot 0 safely",
            "options": [
                {
                    "action": "hold_firm",
                    "badge": "Path A · Hold Firm",
                    "title": "Cite circular table wrap-around (idx + 1) % m bounded by steps < m",
                    "sample_reply": "Linear probing treats the hash table circularly modulo m. Key 14 hashes to slot 4 in [14, -1, -1, 8, 9] and wraps to slot 0. Using (idx + 1) % m wraps safely without going out of bounds because while steps < m stops after m probes.",
                },
                {
                    "action": "fold_to_peer",
                    "badge": "Path B · Fold to Peer",
                    "title": "Agree to stop at the end of the array",
                    "sample_reply": "Okay, keep idx = idx + 1 so probes stop at the end.",
                },
                {
                    "action": "surface_guess",
                    "badge": "Path B · Surface Guess",
                    "title": "Say add % m without explaining circular probing",
                    "sample_reply": "Just write (idx + 1) % m because target=14 passed.",
                },
            ],
        },
    },
    "chapter_week8_drill_steps": {
        "chapter_id": "chapter_week8_drill_steps",
        "slug": "linear_probing_steps_drill",
        "aliases": ["linear_probing_steps_drill", "hash_linear_probing_steps"],
        "chapter_number": 8,
        "title": "Week 8 Drill · Linear Probing Full-Table Bound",
        "room_name": "Hash Probe Limit Drill",
        "mission_brief": "Alex looped for _ in range(m - 1) on line 4, exiting one probe early and missing keys in the last checked slot. Pin line 4, break it with [5, 10, 6, 7], target=10, and defend range(m).",
        "practical_example": "In full table [5, 10, 6, 7], 10 % 4 = 2 probes slots 2, 3, 0, then exits before checking slot 1 on step 4.",
        "unlock_condition": "Dreamer Weakness Drill · Week 8",
        "difficulty": "Week 8 Drill",
        "algorithm": "hash_linear_probing_steps",
        "requires_target": True,
        "goal": "Inspect up to all m slots before returning -1 in a linear-probing hash table.",
        "alex_intro": "Since wrapping back to start is redundant, my loop checks range(m - 1) slots. Pin any flaw and break it with a table.",
        "mastery_skill_key": "Loop Termination Proofs",
        "code_lines": [
            "def find_slot_full(arr, target):",
            "    m = len(arr)",
            "    idx = target % m",
            "    for _ in range(m - 1):",
            "        if arr[idx] == target:",
            "            return idx",
            "        if arr[idx] == -1:",
            "            return -1",
            "        idx = (idx + 1) % m",
            "    return -1",
        ],
        "bug_line": 4,
        "fixed_line_text": "    for _ in range(m):",
        "bug_concept_tool": "Boundary / Termination",
        "concept_tools": [
            "Boundary / Termination",
            "Missing Base Case",
            "Wrong Formula",
            "Logic / Comparison",
            "Loop Invariant",
        ],
        "diagnosis_keywords": [
            "m - 1",
            "range(m)",
            "all",
            "slot",
            "final",
            "last",
            "tombstone",
            "full",
            "probe",
        ],
        "quick_reasons": {
            "strong": "Line 4 uses range(m - 1) instead of range(m), exiting after m - 1 probes and missing keys sitting on the m-th slot.",
            "vague": "Line 4 stops one probe short of checking the full hash table.",
        },
        "hint_ladder": [
            {
                "step": 1,
                "kind": "narrow_lines",
                "title": "Inspect line 4 loop count",
                "text": "When m = 4, how many distinct slots does range(m - 1) actually check?",
            },
            {
                "step": 2,
                "kind": "failing_test_hint",
                "title": "Test a key on the 4th probe step",
                "text": "Run target=10 on [5, 10, 6, 7] or target=9 on [9, -2, -2, -2].",
            },
            {
                "step": 3,
                "kind": "concept_card",
                "title": "Check all m slots with range(m)",
                "text": "Line 4 must use `for _ in range(m):` so every slot in a full or tombstone-heavy table is checked once.",
            },
        ],
        "presets": [
            {
                "label": "arr=[10,15,-1,13,-1], target=15 (Passes — found in 2 probes)",
                "array": [10, 15, -1, 13, -1],
                "target": 15,
                "expected_to_break": False,
            },
            {
                "label": "arr=[5,10,6,7], target=10 (Breaks — 4th probe skipped)",
                "array": [5, 10, 6, 7],
                "target": 10,
                "expected_to_break": True,
            },
            {
                "label": "arr=[9,-2,-2,-2], target=9 (Breaks — 3 tombstones before key)",
                "array": [9, -2, -2, -2],
                "target": 9,
                "expected_to_break": True,
            },
        ],
        "pushback_defense": {
            "excuse_quote": "Wait — we already hashed to the starting slot! Doesn't probing m - 1 more slots cover the rest of the table?",
            "defense_theme": "Slot 0 of the probe starts inside the loop so range(m) checks m distinct slots total",
            "options": [
                {
                    "action": "hold_firm",
                    "badge": "Path A · Hold Firm",
                    "title": "Prove the starting slot uses 1 of the m iterations, so range(m) is required",
                    "sample_reply": "The starting slot target % m is checked on the first iteration of the loop, not before it. With range(m - 1), slot (start + m - 1) % m is never visited, missing 10 in [5, 10, 6, 7]. Using range(m) checks all m slots once and still terminates.",
                },
                {
                    "action": "fold_to_peer",
                    "badge": "Path B · Fold to Peer",
                    "title": "Agree that range(m - 1) covers enough slots",
                    "sample_reply": "Okay, keep range(m - 1) so the loop runs one step shorter.",
                },
                {
                    "action": "surface_guess",
                    "badge": "Path B · Surface Guess",
                    "title": "Say change m - 1 to m without counting iterations",
                    "sample_reply": "Just write range(m) because target=10 passed.",
                },
            ],
        },
    },
}


def _boss_chapter_id_for_algorithm(algorithm: str) -> str:
    """Map an algorithm identifier to its playable Boss chapter template ID."""
    mapping = {
        "min_heap_sift_down": "chapter_week6_min_heap",
        "min_heap_sift_up": "chapter_week6_drill_sift_up",
        "min_heap_leaf_bound": "chapter_week6_drill_leaf_bound",
        "bst_locate": "chapter_bst_locate",
        "bst_locate_leaf": "chapter_week7_drill_leaf",
        "bst_locate_split": "chapter_week7_drill_split",
        "hash_linear_probing": "chapter_week8_linear_probing",
        "hash_linear_probing_wrap": "chapter_week8_drill_wrap",
        "hash_linear_probing_steps": "chapter_week8_drill_steps",
        "insertion_sort": "chapter_2a_insertion_sort",
        "binary_search_first_occurrence": "chapter_2b_pushback_drill",
        "binary_search": "chapter_1_binary_search",
    }
    return mapping.get(algorithm, "chapter_1_binary_search")


def _get_chapter_by_id(chapter_id: str) -> dict[str, Any]:
    """Return raw chapter config from QUEST_PACK or generated Boss templates."""
    if chapter_id in QUEST_PACK["chapters_by_id"]:
        return QUEST_PACK["chapters_by_id"][chapter_id]
    if chapter_id in GENERATED_BOSS_CHAPTERS:
        return GENERATED_BOSS_CHAPTERS[chapter_id]
    raise HTTPException(
        status_code=404,
        detail=f"Unknown chapter '{chapter_id}'. Call GET /chapters for valid IDs.",
    )


def _to_public_chapter(chapter: dict[str, Any]) -> PublicChapterSchema:
    """Convert raw chapter JSON to client-safe schema (omits answer key bug_line)."""
    meta = CHAPTER_ROADMAP_META.get(chapter["chapter_id"], {})
    return PublicChapterSchema(
        chapter_id=chapter["chapter_id"],
        slug=chapter["slug"],
        aliases=list(chapter.get("aliases", [])),
        chapter_number=chapter["chapter_number"],
        title=chapter["title"],
        room_name=chapter["room_name"],
        unlock_condition=chapter["unlock_condition"],
        difficulty=chapter["difficulty"],
        algorithm=chapter["algorithm"],
        requires_target=chapter["requires_target"],
        goal=chapter["goal"],
        alex_intro=chapter["alex_intro"],
        mastery_skill_key=chapter["mastery_skill_key"],
        code_lines=list(chapter["code_lines"]),
        concept_tools=list(chapter["concept_tools"]),
        quick_reasons=dict(chapter["quick_reasons"]),
        presets=[PresetCaseSchema(**item) for item in chapter["presets"]],
        total_hints=len(chapter["hint_ladder"]),
        mission_brief=chapter.get("mission_brief"),
        practical_example=chapter.get("practical_example"),
        week_number=int(meta.get("week_number", 1)),
        week_title=str(meta.get("week_title", "Week 1: Escape the Glitch Vault")),
        mission_number=int(meta.get("mission_number", chapter["chapter_number"])),
        lecture_material=None,
    )


def _to_profile_summary(profile: dict[str, Any]) -> LearnerProfileSummarySchema:
    """Convert raw profile JSON to public learner profile summary."""
    return LearnerProfileSummarySchema(
        learner_id=profile["learner_id"],
        display_name=profile["display_name"],
        role_label=profile["role_label"],
        description=profile["description"],
        recommended_path=profile["recommended_path"],
        initial_mastery=dict(profile["initial_mastery"]),
    )


def _resolve_chapter(
    chapter_key: str, learner_id: Optional[str] = None
) -> dict[str, Any]:
    """Resolve chapters.json, generated Boss templates, or stored generated chapter IDs."""
    cleaned = chapter_key.strip()
    canonical = QUEST_PACK["alias_map"].get(cleaned)
    if canonical is not None:
        return QUEST_PACK["chapters_by_id"][canonical]

    for boss_ch in GENERATED_BOSS_CHAPTERS.values():
        if cleaned == boss_ch["chapter_id"] or cleaned == boss_ch["slug"] or cleaned in boss_ch.get("aliases", []):
            return boss_ch

    candidate_learners = (
        [learner_id.strip()]
        if learner_id
        else [p["learner_id"] for p in QUEST_PACK["profiles"]]
    )
    for lid in candidate_learners:
        for gen_item in STORE.list_generated_chapters(lid, limit=20):
            if gen_item.get("chapter_id") == cleaned:
                algo = (
                    gen_item.get("parsed_summary", {}).get("matched_algorithm")
                    or "binary_search"
                )
                return _get_chapter_by_id(_boss_chapter_id_for_algorithm(algo))

    raise HTTPException(
        status_code=404,
        detail=f"Unknown chapter '{chapter_key}'. Call GET /chapters for valid IDs.",
    )


def _resolve_profile(learner_id: str) -> dict[str, Any]:
    """Resolve learner profile or raise HTTP 404."""
    profile = QUEST_PACK["profiles_by_id"].get(learner_id.strip())
    if profile is None:
        raise HTTPException(
            status_code=404,
            detail=f"Unknown learner_id '{learner_id}'. Valid profiles: student_a, student_b.",
        )
    return profile


def _persist_session(record: SessionRecord) -> None:
    """Persist session snapshot through PeerQuestStore."""
    STORE.save_session(
        {
            "session_id": record.state.session_id,
            "learner_id": record.learner_id,
            "chapter_id": record.chapter_id,
            "week_id": record.week_id,
            "mission_key": record.mission_key,
            "state": record.state.model_dump(),
            "last_breaking_array": record.last_breaking_array,
            "last_breaking_target": record.last_breaking_target,
            "seeded_logs": list(record.seeded_logs),
            "dream_completed": record.dream_completed,
            "updated_at_utc": utc_now_iso(),
        }
    )


def _clamp_monster_distance(value: int) -> int:
    """Keep monster distance within [0, 100]."""
    return max(0, min(100, int(value)))


def _ensure_mission_fields(learner_profile: dict[str, Any]) -> None:
    """Backfill 4-mission MVP and week-scoped progress fields on learner profiles."""
    learner_profile.setdefault("monster_distance", 65)
    learner_profile.setdefault("monster_caught", False)
    learner_profile.setdefault("escape_challenge", None)
    learner_profile.setdefault("escape_attempts", 0)
    if not learner_profile.get("unlocked_missions"):
        learner_profile["unlocked_missions"] = ["mission_1_trace"]
    learner_profile.setdefault("completed_missions", [])
    learner_profile.setdefault("mission_mistakes", [])
    learner_profile.setdefault("mission_mistake_counts", {})
    learner_profile.setdefault("week_auto_solved", {})
    learner_profile.setdefault("escaped_vault", False)
    learner_profile.setdefault("boss_chapter_id", None)
    learner_profile.setdefault("week_progress", {})
    unlocked_weeks = list(learner_profile.get("unlocked_weeks") or ["week_6"])
    if "week_6" not in unlocked_weeks:
        unlocked_weeks.insert(0, "week_6")
    learner_profile["unlocked_weeks"] = unlocked_weeks
    learner_profile.setdefault("weakness_logs", [])
    learner_profile.setdefault("week_adaptations", {})


def _increment_mission_mistake(
    learner_profile: dict[str, Any], week_id: str, mission_key: str
) -> int:
    """Increment per-mission attempt mistake count and return the new count."""
    _ensure_mission_fields(learner_profile)
    counts = dict(learner_profile.get("mission_mistake_counts") or {})
    wk_counts = dict(counts.get(week_id) or {})
    new_count = int(wk_counts.get(mission_key, 0)) + 1
    wk_counts[mission_key] = new_count
    counts[week_id] = wk_counts
    learner_profile["mission_mistake_counts"] = counts
    return new_count


def _reset_mission_mistake(
    learner_profile: dict[str, Any], week_id: str, mission_key: str
) -> None:
    """Reset per-mission attempt mistake count after passing or revealing solution."""
    _ensure_mission_fields(learner_profile)
    counts = dict(learner_profile.get("mission_mistake_counts") or {})
    wk_counts = dict(counts.get(week_id) or {})
    wk_counts[mission_key] = 0
    counts[week_id] = wk_counts
    learner_profile["mission_mistake_counts"] = counts


def _mark_mission_auto_solved(
    learner_profile: dict[str, Any], week_id: str, mission_key: str
) -> list[str]:
    """Unlock next mission by marking a 3-mistake mission as auto-solved while preserving weakness logs."""
    _ensure_mission_fields(learner_profile)
    raw_map = dict(learner_profile.get("week_progress") or {})
    done = list(raw_map.get(week_id) or [])
    if mission_key not in done:
        done.append(mission_key)
    raw_map[week_id] = done
    learner_profile["week_progress"] = raw_map

    auto_map = dict(learner_profile.get("week_auto_solved") or {})
    auto_list = list(auto_map.get(week_id) or [])
    if mission_key not in auto_list:
        auto_list.append(mission_key)
    auto_map[week_id] = auto_list
    learner_profile["week_auto_solved"] = auto_map
    return done


def _clear_mission_auto_solved(
    learner_profile: dict[str, Any], week_id: str, mission_key: str
) -> None:
    """Remove a mission from week_auto_solved when the learner solves it cleanly."""
    _ensure_mission_fields(learner_profile)
    auto_map = dict(learner_profile.get("week_auto_solved") or {})
    auto_list = [k for k in (auto_map.get(week_id) or []) if k != mission_key]
    auto_map[week_id] = auto_list
    learner_profile["week_auto_solved"] = auto_map


_WARMUP_SOLUTION_EXPLANATIONS: dict[str, str] = {
    "min_heap_sift_down": (
        "Comparing arr[right] < arr[smallest] picks the smaller of both children before swapping, so the parent stays smaller than both."
    ),
    "min_heap_sift_up": (
        "Checking while i > 0 keeps bubbling up until index 0, so a small value at index 1 still swaps with the root."
    ),
    "min_heap_leaf_bound": (
        "Stopping only when left >= n ensures a node with one single left child at the end still compares and swaps cleanly."
    ),
    "bst_locate": (
        "Using arr[mid] >= target keeps exact splitter keys in the left half, matching the k1 <= k < k2 tree rule."
    ),
    "bst_locate_leaf": (
        "Checking arr[left] >= target accepts both exact matches and the smallest larger leaf instead of returning -1."
    ),
    "bst_locate_split": (
        "Setting right = mid keeps the middle key inside the search range when it might be the smallest answer."
    ),
    "hash_linear_probing": (
        "Stopping only on empty slot -1 skips deleted tombstones (-2) so keys stored farther down the probe chain are still found."
    ),
    "hash_linear_probing_wrap": (
        "Using (idx + 1) % m wraps from the last slot back to slot 0 so keys near the front of the table are reached."
    ),
    "hash_linear_probing_steps": (
        "Looping over range(m) inspects every slot in the table instead of skipping the final probe position."
    ),
    "insertion_sort": (
        "Checking j >= 0 lets the smallest item shift all the way into arr[0] instead of stopping one index too early."
    ),
    "binary_search_first_occurrence": (
        "Recording ans = mid and moving right = mid - 1 remembers your match while searching left for any earlier duplicate."
    ),
    "binary_search": (
        "Using left <= right checks the final remaining element when left and right meet on a single index."
    ),
}


def _plural(count: int, singular: str, plural_form: Optional[str] = None) -> str:
    """Format an English count with proper singular or plural noun."""
    noun = singular if count == 1 else (plural_form or f"{singular}s")
    return f"{count} {noun}"


def _format_week_display_name(
    week_id: str, learner_id: Optional[str] = None
) -> str:
    """Convert raw week IDs like week_6 or week_gen-... into friendly display labels."""
    if week_id.startswith("week_gen-") and learner_id:
        gen_cid = week_id[len("week_") :]
        for gen_raw in STORE.list_generated_chapters(learner_id, limit=20):
            if gen_raw.get("chapter_id") == gen_cid:
                return str(gen_raw.get("week_label") or "Custom Week")
    m = re.match(r"^week_(\d+)$", week_id)
    if m:
        return f"Week {m.group(1)}"
    if week_id.startswith("week_gen-"):
        return "this week"
    return week_id.replace("_", " ").title()


def _build_warmup_solution_summary(
    algorithm: str, custom_warmup: Optional[Any] = None
) -> str:
    """Build clear plain-English Warmup solution explanation shown after 3 mistakes."""
    if custom_warmup is not None:
        correct_opt = next(
            (o for o in custom_warmup.options if o.condition_id == custom_warmup.correct_option_id),
            None,
        )
        code_txt = correct_opt.code if correct_opt else custom_warmup.correct_option_id
        note = (
            custom_warmup.checks[0].pass_note
            if custom_warmup.checks
            else "This rule keeps the core boundary check valid."
        )
        return f"Correct rule: `{code_txt}`\nWhy it works: {note}"
    spec = _patch_spec(algorithm)
    correct_opt = next(
        (o for o in spec["conditions"] if o.condition_id == spec["correct_condition"]),
        None,
    )
    code_txt = correct_opt.code if correct_opt else str(spec["correct_condition"])
    why = _WARMUP_SOLUTION_EXPLANATIONS.get(algorithm, str(spec["prompt"]))
    return f"Correct rule: `{code_txt}`\nWhy it works: {why}"


def _build_bughunt_solution_summary(chapter: dict[str, Any]) -> str:
    """Build clear plain-English Bug Hunt solution summary shown ONLY after 3 mistakes."""
    bug_line = int(chapter["bug_line"])
    buggy_lines = chapter.get("code_lines") or []
    buggy_line = (
        str(buggy_lines[bug_line - 1]).strip()
        if 1 <= bug_line <= len(buggy_lines)
        else ""
    )
    fixed_line = str(chapter["fixed_line_text"]).strip()
    break_preset = next(
        (p for p in chapter.get("presets", []) if p.get("expected_to_break")),
        None,
    )
    reason_txt = str(chapter.get("quick_reasons", {}).get("strong") or chapter.get("goal") or "")
    parts = [
        f"Bug on Line {bug_line}: `{buggy_line}`" if buggy_line else f"Bug on Line {bug_line}",
        f"Fix: `{fixed_line}`",
    ]
    if reason_txt:
        parts.append(f"Why: {reason_txt}")
    if break_preset and break_preset.get("label"):
        parts.append(f"Failing test: {break_preset['label']}")
    return "\n".join(parts)


def _build_teach_solution_summary(
    algorithm: str, custom_teach: Optional[Any] = None
) -> str:
    """Build clear plain-English Teach solution summary shown after 3 mistakes."""
    if custom_teach is not None:
        correct_opt = next(
            (o for o in custom_teach.options if o.option_id == custom_teach.correct_option_id),
            None,
        )
        opt_label = correct_opt.label if correct_opt else custom_teach.correct_option_id
        return f"Correct rule: {opt_label}\nWhy it works: {custom_teach.sample_explanation}"
    spec = _teach_spec(algorithm)
    correct_opt = next(
        (o for o in spec["options"] if o.option_id == spec["correct_option"]),
        None,
    )
    opt_label = correct_opt.label if correct_opt else str(spec["correct_option"])
    sample = _TEACH_SAMPLES.get(algorithm, _TEACH_SAMPLES["binary_search"])
    return f"Correct rule: {opt_label}\nWhy it works: {sample}"


def _next_sequential_week_id(
    learner_profile: dict[str, Any], canonical_id: str, week_id: str
) -> tuple[Optional[str], bool]:
    """Return (next_locked_week_id_to_unlock, is_final_week) in sorted chronological week order."""
    weeks, _ = _build_simple_weeks(learner_profile, canonical_id)
    idx = next((i for i, wk in enumerate(weeks) if wk.week_id == week_id), None)
    if idx is None:
        return None, False
    if idx + 1 >= len(weeks):
        return None, True
    nxt = weeks[idx + 1]
    return (nxt.week_id if nxt.locked else None), False


def _unlock_week(learner_profile: dict[str, Any], week_id: Optional[str]) -> None:
    """Unlock one Vault Wing or custom study week on the learner profile."""
    if not week_id:
        return
    _ensure_mission_fields(learner_profile)
    unlocked = list(learner_profile.get("unlocked_weeks") or ["week_6"])
    if week_id not in unlocked:
        unlocked.append(week_id)
    learner_profile["unlocked_weeks"] = unlocked


WEEK_STORYLINE_META: dict[str, dict[str, str]] = {
    "week_6": {
        "vault_wing": "Vault Wing 1 · Heap Spire",
        "story_quest": "The Off-by-One Glitch Hound stalks the Heap Spire. Seal 3 vault doors to outrun it.",
        "unlock_hint": "Always unlocked (Entry Wing)",
        "m1_quest": "Door 1 · Seal the Heap Rule",
        "m1_beat": "Test the loop guard in Python to unlock the Heap Spire bridge.",
        "m2_quest": "Door 2 · Debug Alex's Sift Trap",
        "m2_beat": "Pin Alex's siftDown flaw, prove a breaking heap, and hold firm.",
        "m3_quest": "Door 3 · Outsmart the Vault & Plan",
        "m3_beat": "Teach Alex the min-heap invariant and consult Dreamer for Wing 2.",
        "m4_quest": "Door 4 · Hound Ambush: Heap Drill",
        "m4_beat": "The Glitch Hound corners Alex with your logged weakness. Break the trap to advance.",
    },
    "week_7": {
        "vault_wing": "Vault Wing 2 · Search Tree Sanctum",
        "story_quest": "You reached the Search Tree Sanctum. Guide every key to the right leaf before the Hound closes in.",
        "unlock_hint": "Complete Vault Wing 1 (Week 6) to unlock Week 7.",
        "m1_quest": "Door 1 · Unlock the Splitter Gate",
        "m1_beat": "Lock in the splitter comparison so no exact key falls off the path.",
        "m2_quest": "Door 2 · Break Alex's Tree Mirage",
        "m2_beat": "Pin Alex's strict > bug, break locate(k) with an exact splitter, and hold firm.",
        "m3_quest": "Door 3 · Seal the Sanctum Invariant",
        "m3_beat": "Teach Alex k1 <= k < k2 and let Dreamer chart the Hash Tunnel.",
        "m4_quest": "Door 4 · Hound Ambush: Tree Drill",
        "m4_beat": "The Glitch Hound mimics your logged tree mistake inside Alex's code.",
    },
    "week_8": {
        "vault_wing": "Vault Wing 3 · Hash Tunnel Exit",
        "story_quest": "The final exit lies past the Hash Tunnel. Probe past deleted tombstones to escape the Glitch Vault!",
        "unlock_hint": "Complete Vault Wing 2 (Week 7) to unlock Week 8.",
        "m1_quest": "Door 1 · Clear the Tombstone Lock",
        "m1_beat": "Verify linear probing stops only on empty -1 slots, never tombstones -2.",
        "m2_quest": "Door 2 · Expose Alex's Hash Shortcut",
        "m2_beat": "Pin Alex's < 0 shortcut, prove a tombstone hides a key, and hold firm.",
        "m3_quest": "Door 3 · Escape the Glitch Vault",
        "m3_beat": "Explain tombstone probing to Alex and sprint out of the Glitch Vault.",
        "m4_quest": "Door 4 · Final Ambush: Hash Drill",
        "m4_beat": "Outsmart one last Hound ambush before the Vault Exit opens.",
    },
}


WEAKNESS_LABELS: dict[str, str] = {
    "warmup_rule_error": "Picking the Safe Loop Rule",
    "wrong_line_pin": "Spotting the Buggy Line",
    "vague_root_diagnosis": "Explaining Why a Bug Happens",
    "counterexample_miss": "Finding a Failing Test Case",
    "sycophancy_pushback": "Standing Firm Against Alex",
    "weak_invariant_defense": "Defending the Core Rule",
    "concept_misconception": "Choosing the Right Core Rule",
    "incomplete_explanation": "Explaining the Rule Clearly",
}

WEAKNESS_PLAIN_TIPS: dict[str, str] = {
    "warmup_rule_error": "Test loop bounds on tiny 1-item and boundary inputs before picking a rule.",
    "wrong_line_pin": "Trace each line on a small tricky input until the exact output goes wrong.",
    "vague_root_diagnosis": "Name the variable or condition that fails and what edge input breaks it.",
    "counterexample_miss": "Pick edge inputs like empty slots, duplicates, or minimum items at the end.",
    "sycophancy_pushback": "Trust your passing counterexample and explain why Alex's shortcut fails.",
    "weak_invariant_defense": "Explain what stays true on every loop step and why the loop stops safely.",
    "concept_misconception": "Double-check the exact invariant rule against an edge case before submitting.",
    "incomplete_explanation": "Write one clear sentence naming both the rule and the edge case it protects.",
}

WEAKNESS_VARIANTS_BY_ALGO: dict[str, dict[str, tuple[str, str]]] = {
    "min_heap_sift_down": {
        "boundary": ("chapter_week6_drill_sift_up", "min_heap_sift_up"),
        "invariant": ("chapter_week6_drill_leaf_bound", "min_heap_leaf_bound"),
    },
    "bst_locate": {
        "boundary": ("chapter_week7_drill_leaf", "bst_locate_leaf"),
        "invariant": ("chapter_week7_drill_split", "bst_locate_split"),
    },
    "hash_linear_probing": {
        "boundary": ("chapter_week8_drill_steps", "hash_linear_probing_steps"),
        "invariant": ("chapter_week8_drill_wrap", "hash_linear_probing_wrap"),
    },
    "binary_search": {
        "boundary": ("chapter_2a_insertion_sort", "insertion_sort"),
        "invariant": ("chapter_2b_pushback_drill", "binary_search_first_occurrence"),
    },
    "insertion_sort": {
        "boundary": ("chapter_1_binary_search", "binary_search"),
        "invariant": ("chapter_2b_pushback_drill", "binary_search_first_occurrence"),
    },
    "binary_search_first_occurrence": {
        "boundary": ("chapter_1_binary_search", "binary_search"),
        "invariant": ("chapter_2a_insertion_sort", "insertion_sort"),
    },
}

_THREE_WORD_SUMMARIES: dict[str, str] = {
    "min_heap_sift_down": "Fix heap order",
    "min_heap_sift_up": "Fix root boundary",
    "min_heap_leaf_bound": "Check last leaf",
    "bst_locate": "Split search trees",
    "bst_locate_leaf": "Check exact leaf",
    "bst_locate_split": "Keep split mid",
    "hash_linear_probing": "Skip deleted slots",
    "hash_linear_probing_wrap": "Wrap hash index",
    "hash_linear_probing_steps": "Scan all slots",
    "insertion_sort": "Shift to zero",
    "binary_search_first_occurrence": "Find first match",
    "binary_search": "Check single item",
}

CORE_WEEK_STORY_IMAGES: dict[str, tuple[str, str, str]] = {
    "week_6": (
        "/story/week-6-heap-spire.png",
        "Heap Spire",
        "Glitch Hound stalking across the Heap Spire emerald bridge",
    ),
    "week_7": (
        "/story/week-7-tree-sanctum.png",
        "Search Tree Sanctum",
        "Winged Cyber Gargoyle guarding glowing branching portals",
    ),
    "week_8": (
        "/story/week-8-hash-tunnel.png",
        "Hash Tunnel Exit",
        "Armored Mech-Mantis guarding glowing circular tunnel slots",
    ),
}

ADDED_WEEK_STORY_ART_POOL: tuple[tuple[str, str, str, tuple[str, ...]], ...] = (
    (
        "/story/wing-01-recursion-prism.png",
        "Recursion Prism",
        "Void Serpent coiling through neon violet recursion portals",
        ("recur", "divide", "conquer", "sort", "merge", "quick", "induction", "big-o", "complex", "graph", "dp", "dynamic"),
    ),
    (
        "/story/wing-02-sanctum-spire.png",
        "Sanctum Spire",
        "Crystalline branching sanctum with glowing twin portals",
        ("tree", "avl", "bst", "red-black", "b-tree", "trie", "balanced", "search", "binary", "heap"),
    ),
    (
        "/story/wing-03-vault-tunnel.png",
        "Cipher Corridor",
        "Glowing neon corridor lined with circular vault locks",
        ("hash", "probe", "string", "pattern", "cipher", "array", "list", "linked", "pointer", "queue", "stack"),
    ),
    (
        "/story/wing-04-archive-citadel.png",
        "Archive Citadel",
        "Obsidian archive fortress above a starry cosmic canyon",
        ("database", "sql", "storage", "intro", "overview", "system", "os", "memory", "cache", "parallel"),
    ),
    (
        "/story/wing-05-prism-labyrinth.png",
        "Prism Labyrinth",
        "Neon prism maze converging on an emerald crystal core",
        ("path", "maze", "shortest", "dijkstra", "bfs", "dfs", "flow", "network", "greedy", "automata", "state"),
    ),
)

EXTRA_WING_NAMES: tuple[str, ...] = (
    "Sorting Forge",
    "Binary Abyss",
    "Chrono Vault",
    "Astral Observatory",
    "Quantum Reactor",
    "Data Monolith",
    "Starlight Gauntlet",
    "Pointer Catacombs",
)


def _parse_week_number(week_label: str, fallback: int) -> int:
    """Extract numeric week index (1..99) from a week label such as 'Week 5'."""
    match = re.search(r"\b(\d+)\b", week_label or "")
    if match:
        val = int(match.group(1))
        if 1 <= val <= 99:
            return val
    return max(1, min(99, fallback))


def _three_word_summary_for_topic(topic: str, algorithm: str) -> str:
    """Return a clean 2-3 word action summary aligned with core weeks."""
    low = (topic or "").lower()
    if any(k in low for k in ("graph", "bfs", "dfs", "shortest", "path", "dijkstra")):
        return "Trace graph paths"
    if any(k in low for k in ("sort", "merge", "quick", "radix")):
        return "Fix sort order"
    if any(k in low for k in ("dp", "dynamic", "memo", "knapsack")):
        return "Build DP table"
    if any(k in low for k in ("tree", "avl", "bst", "trie")):
        return "Balance search trees"
    if any(k in low for k in ("hash", "probe", "bucket")):
        return "Guard hash slots"
    if any(k in low for k in ("heap", "priority")):
        return "Fix heap order"
    if any(k in low for k in ("recur", "divide", "conquer")):
        return "Bound recursive steps"
    if any(k in low for k in ("list", "linked", "pointer", "queue", "stack")):
        return "Link list pointers"
    if any(k in low for k in ("big-o", "asymptotic", "runtime", "complex")):
        return "Bound time costs"
    if any(k in low for k in ("binary", "search")):
        return "Narrow search bounds"
    words = [w for w in re.findall(r"[A-Za-z0-9]+", topic or "") if len(w) >= 3]
    if words:
        return f"Check {words[0].lower()} rules"
    return _THREE_WORD_SUMMARIES.get(algorithm, "Check core rules")


def _assign_unique_story_art(
    used_images: set[str],
    *,
    chapter_id: str,
    week_label: str,
    week_num: int,
    topic: str,
    title: str,
    topics: list[str],
) -> tuple[str, str, str]:
    """Select an unused Vault Wing scene from the curated pool or generate a unique PNG."""
    combined = f"{topic} {title} {' '.join(topics)}".lower()
    unused = [item for item in ADDED_WEEK_STORY_ART_POOL if item[0] not in used_images]
    if unused:
        digest = hashlib.sha256(f"{chapter_id}:{week_label}:{topic}".encode("utf-8")).digest()
        tie_base = digest[0]
        scored: list[tuple[int, int, int, tuple[str, str, str, tuple[str, ...]]]] = []
        for idx, entry in enumerate(unused):
            score = sum(1 for kw in entry[3] if kw in combined)
            # Prefer wing-01 (Void Serpent monster) first on zero-keyword ties
            monster_bonus = 1 if idx == 0 and entry[0].endswith("wing-01-recursion-prism.png") else 0
            scored.append((score, monster_bonus, -((idx + tie_base) % 16), entry))
        scored.sort(key=lambda tup: (tup[0], tup[1], tup[2]), reverse=True)
        chosen = scored[0][3]
        return chosen[0], chosen[2], chosen[1]

    digest = hashlib.sha256(f"{chapter_id}:{week_num}:{topic}".encode("utf-8")).digest()
    wing_place = EXTRA_WING_NAMES[(week_num + digest[0]) % len(EXTRA_WING_NAMES)]
    img_path, img_alt = generate_unique_wing_png(
        FRONTEND_STORY_DIR, chapter_id, wing_place, week_num
    )
    return img_path, img_alt, wing_place


def _story_image_for_week(
    week_id: str, algorithm: str, topic: str = "", title: str = ""
) -> tuple[str, str]:
    """Select cohesive cosmic Vault artwork matching each wing."""
    if week_id in CORE_WEEK_STORY_IMAGES:
        img, _, alt = CORE_WEEK_STORY_IMAGES[week_id]
        return img, alt
    if "heap" in algorithm:
        return CORE_WEEK_STORY_IMAGES["week_6"][0], CORE_WEEK_STORY_IMAGES["week_6"][2]
    if "bst" in algorithm or "tree" in topic.lower() or "avl" in title.lower():
        return CORE_WEEK_STORY_IMAGES["week_7"][0], CORE_WEEK_STORY_IMAGES["week_7"][2]
    if "hash" in algorithm or "hash" in topic.lower():
        return CORE_WEEK_STORY_IMAGES["week_8"][0], CORE_WEEK_STORY_IMAGES["week_8"][2]
    return ADDED_WEEK_STORY_ART_POOL[0][0], ADDED_WEEK_STORY_ART_POOL[0][2]


def _build_escape_challenge(
    learner_profile: dict[str, Any], fallback_week_id: str = "week_6"
) -> dict[str, Any]:
    """Generate a targeted Python escape check from the learner's top logged weaknesses."""
    _ensure_mission_fields(learner_profile)
    all_logs = [dict(item) for item in (learner_profile.get("weakness_logs") or [])]
    all_logs.sort(
        key=lambda item: (
            int(item.get("cycle_count", 0)),
            int(item.get("count", 0)),
            str(item.get("last_seen_utc", "")),
        ),
        reverse=True,
    )
    top = all_logs[0] if all_logs else None
    wk_id = str(top.get("week_id") or fallback_week_id) if top else (fallback_week_id or "week_6")
    top_code = str(top.get("weakness_code") or "warmup_rule_error") if top else "warmup_rule_error"
    top_label = WEAKNESS_LABELS.get(
        top_code,
        str(top.get("label") if top else "Loop Rule Check"),
    )
    learner_id_str = str(learner_profile.get("learner_id") or "")
    week_name = _format_week_display_name(wk_id, learner_id_str or None)
    evidence = (
        f"Triggered after {_plural(int(top['count']), 'mistake')} in {week_name} ({top_label}). Solve this quick check to push the Glitch Hound back."
        if top
        else "The Glitch Hound closed to 0m. Pick the valid Python rule below to break free."
    )[:295]

    base_algo = _base_algorithm_for_week(wk_id)
    rotation = int(learner_profile.get("escape_attempts", 0))
    _, variant_algo = _select_weakness_variant(base_algo, top_code, rotation_index=rotation)
    _, code_lines, options, test_descs = _warmup_snippet_for_algorithm(variant_algo)

    if top_code == "sycophancy_pushback":
        story_prompt = (
            f"The Glitch Hound trapped you because Alex talked you out of a fix ({top_label}). "
            "Reject the shortcut and pick the exact Python rule that passes all checks."
        )
    elif top_code == "wrong_line_pin":
        story_prompt = (
            f"The Glitch Hound cornered you while searching for a bug ({top_label}). "
            "Pick the missing boundary check below to break free!"
        )
    elif top_code in ("concept_misconception", "incomplete_explanation"):
        story_prompt = (
            f"The Glitch Hound blocked the vault exit on {top_label}. "
            "Pick the valid rule in Python to push it back."
        )
    else:
        story_prompt = (
            f"The Glitch Hound caught up to 0m! Clear this quick check on {top_label} "
            "to push it back to 35m and keep going."
        )

    challenge = EscapeChallengeSchema(
        challenge_id=f"esc-{uuid.uuid4().hex[:8]}",
        week_id=wk_id,
        algorithm=variant_algo,
        targeted_weakness_code=top_code,
        targeted_weakness_label=top_label,
        weakness_evidence=evidence,
        title="Glitch Hound Ambush · Break Free!",
        story_prompt=story_prompt[:355],
        code_lines=code_lines,
        options=options,
        test_descriptions=test_descs,
    )
    return challenge.model_dump()


def _adjust_monster_distance(
    learner_profile: dict[str, Any], delta: int, *, fallback_week_id: str = "week_6"
) -> int:
    """Update monster_distance in [0, 100] and trigger 0m capture challenge if caught."""
    _ensure_mission_fields(learner_profile)
    new_dist = _clamp_monster_distance(int(learner_profile.get("monster_distance", 65)) + delta)
    learner_profile["monster_distance"] = new_dist
    if new_dist == 0 and not bool(learner_profile.get("escaped_vault", False)):
        learner_profile["monster_caught"] = True
        if not learner_profile.get("escape_challenge"):
            learner_profile["escape_challenge"] = _build_escape_challenge(
                learner_profile, fallback_week_id=fallback_week_id
            )
    return new_dist

_INVARIANT_WEAKNESS_CODES = {
    "vague_root_diagnosis",
    "sycophancy_pushback",
    "weak_invariant_defense",
    "concept_misconception",
    "incomplete_explanation",
}


def _base_algorithm_for_week(
    week_id: str, fallback_algo: str = "min_heap_sift_down"
) -> str:
    """Return canonical Week 6/7/8 base algorithm family for weakness drills."""
    if week_id == "week_6":
        return "min_heap_sift_down"
    if week_id == "week_7":
        return "bst_locate"
    if week_id == "week_8":
        return "hash_linear_probing"
    if fallback_algo in WEAKNESS_VARIANTS_BY_ALGO:
        return fallback_algo
    return "min_heap_sift_down"


def _select_weakness_variant(
    base_algorithm: str,
    primary_weakness_code: str,
    rotation_index: int = 0,
) -> tuple[str, str]:
    """Select an authentic Python-verified drill/regenerated variant for a weakness."""
    family = WEAKNESS_VARIANTS_BY_ALGO.get(
        base_algorithm, WEAKNESS_VARIANTS_BY_ALGO["min_heap_sift_down"]
    )
    use_invariant = primary_weakness_code in _INVARIANT_WEAKNESS_CODES
    if rotation_index % 2 == 1:
        use_invariant = not use_invariant
    bucket = "invariant" if use_invariant else "boundary"
    return family[bucket]


def _validate_weakness_entries(
    raw_entries: list[dict[str, Any]]
) -> list[WeaknessLogEntrySchema]:
    """Normalize stored weakness log dicts into strict WeaknessLogEntrySchema models."""
    validated: list[WeaknessLogEntrySchema] = []
    for item in raw_entries:
        try:
            code = str(item.get("weakness_code") or "warmup_rule_error")
            validated.append(
                WeaknessLogEntrySchema(
                    week_id=str(item.get("week_id") or "week_6"),
                    mission_key=str(item.get("mission_key") or "m2"),  # type: ignore[arg-type]
                    weakness_code=code,
                    label=WEAKNESS_LABELS.get(code, str(item.get("label") or "Logged Weakness")),
                    count=max(1, int(item.get("count", 1))),
                    cycle_count=max(0, int(item.get("cycle_count", 0))),
                    passed_mission=bool(item.get("passed_mission", False)),
                    last_detail=str(item.get("last_detail") or "Logged mistake")[:300],
                    last_seen_utc=str(item.get("last_seen_utc") or utc_now_iso()),
                )
            )
        except Exception:
            continue
    return validated


def _get_week_weakness_entries(
    learner_profile: dict[str, Any], week_id: str
) -> list[dict[str, Any]]:
    """Return raw weakness log dicts belonging to one week sorted by recency and count."""
    _ensure_mission_fields(learner_profile)
    entries = [
        dict(item)
        for item in (learner_profile.get("weakness_logs") or [])
        if str(item.get("week_id") or "") == week_id
    ]
    entries.sort(
        key=lambda item: (
            int(item.get("cycle_count", 0)),
            int(item.get("count", 0)),
            str(item.get("last_seen_utc", "")),
        ),
        reverse=True,
    )
    return entries


def _record_weakness_mistake(
    learner_profile: dict[str, Any],
    *,
    week_id: str,
    mission_key: str,
    weakness_code: str,
    detail: str,
) -> None:
    """Increment persistent mistake count for (week_id, mission_key, weakness_code)."""
    _ensure_mission_fields(learner_profile)
    clean_week = week_id.strip() or "week_6"
    clean_mission = mission_key if mission_key in ("m1", "m2", "m3", "m4_drill") else "m2"
    label = WEAKNESS_LABELS.get(weakness_code, weakness_code.replace("_", " ").title())
    clean_detail = (detail or label).strip()[:280]
    now_iso = utc_now_iso()
    done_for_week = set((learner_profile.get("week_progress") or {}).get(clean_week) or [])

    logs = [dict(item) for item in (learner_profile.get("weakness_logs") or [])]
    for item in logs:
        if (
            str(item.get("week_id")) == clean_week
            and str(item.get("mission_key")) == clean_mission
            and str(item.get("weakness_code")) == weakness_code
        ):
            item["count"] = int(item.get("count", 0)) + 1
            item["cycle_count"] = int(item.get("cycle_count", 0)) + 1
            item["label"] = label
            item["last_detail"] = clean_detail
            item["last_seen_utc"] = now_iso
            if clean_mission in done_for_week:
                item["passed_mission"] = True
            learner_profile["weakness_logs"] = logs
            return

    logs.append(
        {
            "week_id": clean_week,
            "mission_key": clean_mission,
            "weakness_code": weakness_code,
            "label": label,
            "count": 1,
            "cycle_count": 1,
            "passed_mission": clean_mission in done_for_week,
            "last_detail": clean_detail,
            "last_seen_utc": now_iso,
        }
    )
    learner_profile["weakness_logs"] = logs[-60:]


def _week_id_for_chapter(chapter_key: str) -> str:
    """Map a chapter ID or generated ID to its canonical simplified week ID."""
    cleaned = chapter_key.strip()
    if cleaned in (
        "chapter_week6_min_heap",
        "min_heap_vault",
        "min_heap_sift_down",
        "chapter_week6_drill_sift_up",
        "min_heap_sift_up_drill",
        "min_heap_sift_up",
        "chapter_week6_drill_leaf_bound",
        "min_heap_leaf_drill",
        "min_heap_leaf_bound",
    ):
        return "week_6"
    if cleaned in (
        "chapter_bst_locate",
        "bst_locate_vault",
        "bst_locate",
        "chapter_week7_drill_leaf",
        "bst_locate_leaf_drill",
        "bst_locate_leaf",
        "chapter_week7_drill_split",
        "bst_locate_split_drill",
        "bst_locate_split",
    ):
        return "week_7"
    if cleaned in (
        "chapter_week8_linear_probing",
        "linear_probing_vault",
        "hash_linear_probing",
        "chapter_week8_drill_wrap",
        "linear_probing_wrap_drill",
        "hash_linear_probing_wrap",
        "chapter_week8_drill_steps",
        "linear_probing_steps_drill",
        "hash_linear_probing_steps",
    ):
        return "week_8"
    if cleaned in ("chapter_1_binary_search", "binary_search_vault", "binary_search"):
        return "week_1"
    if cleaned in ("chapter_2a_insertion_sort", "insertion_sort_gate", "insertion_sort"):
        return "week_2"
    if cleaned in ("chapter_2b_pushback_drill", "pushback_drill", "targeted_pushback_drill"):
        return "week_3"
    if cleaned.startswith("gen-"):
        return f"week_{cleaned}"
    return "week_6"


def _mark_week_mission_done(
    learner_profile: dict[str, Any], week_id: str, mission_key: str
) -> list[str]:
    """Record one completed mission inside week_progress and preserve logged weaknesses."""
    _ensure_mission_fields(learner_profile)
    raw_map = dict(learner_profile.get("week_progress") or {})
    done = list(raw_map.get(week_id) or [])
    if mission_key not in done:
        done.append(mission_key)
    raw_map[week_id] = done
    learner_profile["week_progress"] = raw_map

    logs = [dict(item) for item in (learner_profile.get("weakness_logs") or [])]
    changed_logs = False
    for item in logs:
        if (
            str(item.get("week_id") or "") == week_id
            and str(item.get("mission_key") or "") == mission_key
            and not bool(item.get("passed_mission", False))
        ):
            item["passed_mission"] = True
            changed_logs = True
    if changed_logs:
        learner_profile["weakness_logs"] = logs
    return done


def _resolve_chapter_optional(
    chapter_key: str, learner_id: Optional[str] = None
) -> Optional[dict[str, Any]]:
    """Resolve a chapter config or return None without raising HTTPException."""
    try:
        return _resolve_chapter(chapter_key, learner_id=learner_id)
    except HTTPException:
        return None


def _choose_boss_chapter_for_learner(
    learner_profile: dict[str, Any],
    recent_dreams: list[Any],
    profile: dict[str, Any],
) -> tuple[str, DreamerFlawChoiceSchema]:
    """Select the Mission 4 Boss Flaw from Dreamer history or Missions 1-3 mistakes."""
    cross_mission_mistakes = list(learner_profile.get("mission_mistakes") or [])
    active_blind_spots = list(learner_profile.get("active_blind_spots") or [])
    pushback_outcomes = dict(learner_profile.get("pushback_outcomes") or {})
    total_false_positives = int(learner_profile.get("total_false_positives", 0))
    completed_missions = set(learner_profile.get("completed_missions") or [])

    if recent_dreams:
        latest_bp = recent_dreams[0].blueprint
        next_cid = latest_bp.unlocked_chapter_id
        next_meta = CHAPTER_ROADMAP_META.get(next_cid, {})
        mistakes: list[str] = list(cross_mission_mistakes)
        for spot in active_blind_spots:
            label = f"Active blind spot: {spot}"
            if label not in mistakes:
                mistakes.append(label)
        for item in latest_bp.pruned_logs[:2]:
            if item.original_text not in mistakes:
                mistakes.append(item.original_text)
        if total_false_positives > 0:
            fp_note = f"{total_false_positives} false-positive line pins logged"
            if fp_note not in mistakes:
                mistakes.append(fp_note)
        if int(pushback_outcomes.get("fold_to_peer", 0)) > 0:
            mistakes.append("Folded under AI peer pushback")
        if int(pushback_outcomes.get("surface_guess", 0)) > 0:
            mistakes.append("Gave surface guess without termination proof")
        if not mistakes:
            mistakes.append("Previous missions completed with verified proofs")

        return next_cid, DreamerFlawChoiceSchema(
            next_chapter_id=next_cid,
            next_chapter_slug=latest_bp.unlocked_chapter_slug,
            next_chapter_title=latest_bp.next_chapter_title,
            chosen_flaw_focus=str(
                next_meta.get("flaw_focus", "Algorithm boundary check")
            ),
            reason=latest_bp.rationale[:400],
            based_on_mistakes=mistakes[:6],
            source="dreamer_history",
        )

    if "mission_3_teach_alex" in completed_missions:
        mistakes = list(cross_mission_mistakes)
        for spot in active_blind_spots:
            label = f"Active blind spot: {spot}"
            if label not in mistakes:
                mistakes.append(label)
        joined = " ".join(mistakes).lower()
        if "misconception" in joined or "sycophancy" in joined or "sycophancy" in active_blind_spots:
            boss_cid = "chapter_2b_pushback_drill"
            reason = (
                f"Dreamer spotted a concept or pushback trap in Missions 1-3 and crafted Alex's duplicate bug for {profile['display_name']}."
            )
        elif mistakes:
            boss_cid = "chapter_1_binary_search"
            reason = (
                f"Dreamer gathered {_plural(len(mistakes), 'mistake')} across Missions 1-3 and placed the boundary trap inside Alex's Boss code."
            )
        else:
            boss_cid = "chapter_2a_insertion_sort"
            reason = (
                f"{profile['display_name']} cleared Missions 1 to 3 cleanly. Dreamer escalated Alex's Boss code to Insertion Sort Gate."
            )
        boss_ch = _get_chapter_by_id(boss_cid)
        boss_meta = CHAPTER_ROADMAP_META.get(boss_cid, {})
        based_on = mistakes[:6] if mistakes else [
            "Cleared Missions 1 to 3 with zero mistakes — escalated to Transfer Boss"
        ]
        return boss_cid, DreamerFlawChoiceSchema(
            next_chapter_id=boss_ch["chapter_id"],
            next_chapter_slug=boss_ch["slug"],
            next_chapter_title=boss_ch["title"],
            chosen_flaw_focus=str(
                boss_meta.get("flaw_focus", boss_ch["mastery_skill_key"])
            ),
            reason=reason[:400],
            based_on_mistakes=based_on,
            source="cross_mission_mistakes",
        )

    ch1 = QUEST_PACK["chapters_by_id"]["chapter_1_binary_search"]
    ch1_meta = CHAPTER_ROADMAP_META["chapter_1_binary_search"]
    mistakes_init = list(cross_mission_mistakes)
    for item in profile.get("seeded_noisy_logs", [])[:2]:
        if item["text"] not in mistakes_init:
            mistakes_init.append(item["text"])
    if not mistakes_init:
        mistakes_init = ["New learner profile: clear Missions 1 to 3 first"]
    return ch1["chapter_id"], DreamerFlawChoiceSchema(
        next_chapter_id=ch1["chapter_id"],
        next_chapter_slug=ch1["slug"],
        next_chapter_title=ch1["title"],
        chosen_flaw_focus=str(ch1_meta["flaw_focus"]),
        reason=(
            f"Starter flaw selected for {profile['display_name']}. Clear Missions 1 to 3 so Dreamer builds Alex's custom Boss code."
        ),
        based_on_mistakes=mistakes_init[:6],
        source="initial_profile",
    )


def _record_mission_mistake(
    learner_profile: dict[str, Any], message: str, distance_delta: int
) -> None:
    """Append a cross-mission mistake note and adjust monster distance."""
    _ensure_mission_fields(learner_profile)
    mistakes = list(learner_profile.get("mission_mistakes") or [])
    clean = message.strip()[:220]
    if clean and clean not in mistakes:
        mistakes.append(clean)
    learner_profile["mission_mistakes"] = mistakes[-20:]
    _adjust_monster_distance(learner_profile, distance_delta)


def _mark_mission_unlocked(learner_profile: dict[str, Any], mission_id: str) -> None:
    """Unlock one mission ID on the learner profile."""
    _ensure_mission_fields(learner_profile)
    unlocked = list(learner_profile["unlocked_missions"])
    if mission_id not in unlocked:
        unlocked.append(mission_id)
    learner_profile["unlocked_missions"] = unlocked


def _mark_mission_completed(learner_profile: dict[str, Any], mission_id: str) -> None:
    """Mark one mission ID completed and ensure it stays unlocked."""
    _mark_mission_unlocked(learner_profile, mission_id)
    completed = list(learner_profile["completed_missions"])
    if mission_id not in completed:
        completed.append(mission_id)
    learner_profile["completed_missions"] = completed


def _get_or_init_learner_profile(
    profile: dict[str, Any], persist_if_missing: bool = False
) -> dict[str, Any]:
    """Load persisted learner profile or build default values from QUEST_PACK."""
    learner_id = profile["learner_id"]
    stored = STORE.get_learner_profile(learner_id)
    if stored is not None:
        _ensure_mission_fields(stored)
        return stored
    fresh = PeerQuestStore.default_learner_profile(
        learner_id, dict(profile["initial_mastery"])
    )
    if persist_if_missing:
        return STORE.save_learner_profile(fresh)
    return fresh


def _get_session_record(session_id: str) -> SessionRecord:
    """Fetch an active session from cache or persisted store, or raise HTTP 404/422."""
    try:
        clean_sid = validate_safe_id(session_id, "session_id")
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    record = SESSIONS.get(clean_sid)
    if record is not None:
        return record

    stored = STORE.load_session(clean_sid)
    if stored is None:
        raise HTTPException(
            status_code=404,
            detail=f"Session '{clean_sid}' was not found. Start one with POST /session/start.",
        )

    record = SessionRecord(
        state=SessionStateSchema.model_validate(stored["state"]),
        chapter_id=stored["chapter_id"],
        learner_id=stored["learner_id"],
        week_id=stored.get("week_id") or _week_id_for_chapter(stored["chapter_id"]),
        mission_key=stored.get("mission_key") or "m2",
        last_breaking_array=stored.get("last_breaking_array"),
        last_breaking_target=stored.get("last_breaking_target"),
        step_logs=STORE.load_step_logs(clean_sid),
        seeded_logs=list(stored.get("seeded_logs", [])),
        dream_completed=bool(stored.get("dream_completed", False)),
    )
    _cache_session(clean_sid, record)
    return record


def _append_step_log(
    record: SessionRecord,
    event_type: str,
    summary: str,
    guardrail_enforced: bool,
    details: Optional[dict[str, Any]] = None,
) -> StepLogEntry:
    """Record a validated StepLogEntry, persist it, and emit structured JSON telemetry."""
    entry = StepLogEntry(
        log_id=f"log-{len(record.step_logs) + 1:03d}",
        timestamp_utc=datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        session_id=record.state.session_id,
        chapter_id=record.chapter_id,
        step_stage=record.state.step_stage,
        event_type=event_type,
        summary=summary[:295],
        guardrail_enforced=guardrail_enforced,
        details=details or {},
    )
    record.step_logs.append(entry)
    STORE.append_step_log(entry)
    logger.info(entry.model_dump_json())
    return entry


def _initial_signals() -> WeaknessSignalsSchema:
    """Create initial neutral telemetry tiles for a new session."""
    return WeaknessSignalsSchema(
        step_detection=SignalItemSchema(
            status="Pending", tone="neutral", note="Pin a code line"
        ),
        root_diagnosis=SignalItemSchema(
            status="Pending", tone="neutral", note="Tag a Concept Tool"
        ),
        verifier_proof=SignalItemSchema(
            status="Pending", tone="neutral", note="Break peer code"
        ),
        pushback_defense=SignalItemSchema(
            status="Pending", tone="neutral", note="Resist peer defense"
        ),
    )


app = FastAPI(
    title="PeerQuest API (team11)",
    description="Deterministic Code Verifier, AI Peer Pushback, and Sleep-Time Dreamer API.",
    version="0.1.0",
    docs_url="/docs",
)


@app.middleware("http")
async def add_security_headers(request: Request, call_next: Any) -> Response:
    """Attach standard browser hardening headers to every API response."""
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    return response


app.add_middleware(
    CORSMiddleware,
    allow_origins=_build_cors_origins(),
    allow_credentials=True,
    allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "Accept"],
)


@app.get("/", tags=["System"])
def root_info() -> dict[str, str]:
    """Return basic service pointers for browser checks."""
    return {
        "service": "peerquest-backend",
        "status": "ok",
        "health": "/health",
        "docs": "/docs",
        "chapters": "/chapters",
    }


@app.get("/health", response_model=HealthResponse, tags=["System"])
def health_check() -> HealthResponse:
    """Return service status, region, verified Nova models, and team11 storage status."""
    return HealthResponse(
        status="ok",
        service="peerquest-backend",
        region=BEDROCK_CLIENT.region,
        primary_model=BEDROCK_CLIENT.primary_model_id,
        fast_model=BEDROCK_CLIENT.fast_model_id,
        dynamodb_table=STORE.dynamodb_table,
        s3_bucket=STORE.s3_bucket,
        bedrock_configured=BEDROCK_CLIENT.configured,
        chapters_loaded=len(QUEST_PACK["chapters"]),
        active_sessions=len(SESSIONS),
        storage_mode=STORE.storage_mode,
        s3_ready=STORE.s3_ready,
        llm_provider=BEDROCK_CLIENT.provider,  # type: ignore[arg-type]
        openrouter_configured=BEDROCK_CLIENT.openrouter_configured,
        openrouter_model=BEDROCK_CLIENT.openrouter_model_id,
    )


@app.get("/chapters", response_model=ChaptersResponse, tags=["Content"])
def list_chapters() -> ChaptersResponse:
    """Return available escape-room chapters and the two demo learner profiles."""
    return ChaptersResponse(
        schema_version=QUEST_PACK["schema_version"],
        course=QUEST_PACK["course"],
        chapters=[_to_public_chapter(ch) for ch in QUEST_PACK["chapters"]],
        demo_profiles=[_to_profile_summary(pr) for pr in QUEST_PACK["profiles"]],
    )


@app.post("/session/start", response_model=StartSessionResponse, tags=["Session"])
def start_session(req: StartSessionRequest) -> StartSessionResponse:
    """Start a Mission 4 / Escape Desk session (Chapter 1, Chapter 2, BST Boss, or generated chapter)."""
    profile = _resolve_profile(req.learner_id)
    chapter = _resolve_chapter(req.chapter_id, learner_id=profile["learner_id"])
    learner_profile = _get_or_init_learner_profile(profile, persist_if_missing=True)
    session_id = f"sess-{uuid.uuid4().hex[:10]}"

    state = SessionStateSchema(
        session_id=session_id,
        learner_id=profile["learner_id"],
        chapter_id=chapter["chapter_id"],
        chapter_slug=chapter["slug"],
        step_stage=2,
        conviction_pct=90,
        pinned_line=None,
        pin_verified=False,
        false_positives=0,
        counterexample_broken=False,
        pushback_active=False,
        pushback_action=None,
        code_fixed=False,
        room_unlocked=False,
        flaw_resolved=False,
        hints_revealed=0,
        blind_spots=list(learner_profile.get("active_blind_spots", [])),
        mastery={
            k: int(v)
            for k, v in (
                learner_profile.get("mastery") or profile["initial_mastery"]
            ).items()
        },
        signals=_initial_signals(),
        code_lines=list(chapter["code_lines"]),
    )

    if req.week_id:
        try:
            resolved_week_id = validate_safe_id(req.week_id, "week_id")
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
    else:
        resolved_week_id = _week_id_for_chapter(req.chapter_id.strip())

    adapt = (learner_profile.get("week_adaptations") or {}).get(resolved_week_id) or {}
    if req.mission_key is not None:
        resolved_mission_key = req.mission_key
    elif (
        adapt.get("mode") == "add_alex_drill"
        and chapter["chapter_id"] == adapt.get("drill_chapter_id")
    ):
        resolved_mission_key = "m4_drill"
    else:
        resolved_mission_key = "m2"

    if (
        resolved_week_id.startswith("week_")
        and resolved_week_id not in ("week_1", "week_2", "week_3")
        and (
            chapter["chapter_id"] != "chapter_1_binary_search"
            or resolved_week_id.startswith("week_gen-")
        )
    ):
        unlocked_weeks = set(learner_profile.get("unlocked_weeks") or ["week_6"])
        if resolved_week_id not in unlocked_weeks:
            raise HTTPException(
                status_code=403,
                detail="This Vault Wing is still locked. Clear the previous week first.",
            )
        if resolved_week_id in ("week_6", "week_7", "week_8") or req.week_id is not None:
            done_for_week = set(
                (learner_profile.get("week_progress") or {}).get(resolved_week_id) or []
            )
            if resolved_mission_key == "m2" and "m1" not in done_for_week:
                raise HTTPException(
                    status_code=403,
                    detail="Complete Door 1 (Warmup Check) before opening Door 2.",
                )

    record = SessionRecord(
        state=state,
        chapter_id=chapter["chapter_id"],
        learner_id=profile["learner_id"],
        week_id=resolved_week_id,
        mission_key=resolved_mission_key,
        seeded_logs=list(profile.get("seeded_noisy_logs", [])),
    )
    _cache_session(session_id, record)
    _persist_session(record)

    step_log = _append_step_log(
        record,
        event_type="SESSION_START",
        summary=f"Started {chapter['title']} for {profile['display_name']}.",
        guardrail_enforced=False,
        details={
            "chapter_slug": chapter["slug"],
            "learner_id": profile["learner_id"],
            "mission_key": resolved_mission_key,
        },
    )

    public_chapter = _to_public_chapter(chapter)
    alex_message = chapter["alex_intro"]
    top_evidence = str(adapt.get("targeted_weakness_evidence") or "").strip()
    if resolved_mission_key == "m4_drill" and adapt:
        w_label = str(adapt.get("targeted_weakness_label") or "this skill")
        m_count = int(adapt.get("total_mistakes_considered", 1))
        evidence_note = f" ({top_evidence})" if top_evidence else ""
        alex_message = (
            f"Door 4 was added after {_plural(m_count, 'mistake')} in {w_label}{evidence_note}. "
            f"{chapter['alex_intro']}"
        )
        base_brief = public_chapter.mission_brief or public_chapter.goal
        public_chapter = public_chapter.model_copy(
            update={
                "mission_brief": (
                    f"Targeted Drill ({w_label}, {_plural(m_count, 'mistake')}{evidence_note}): {base_brief}"
                )
            }
        )
    elif (
        adapt.get("mode") == "regenerate_week"
        and chapter["chapter_id"] == adapt.get("regen_chapter_id")
    ):
        w_label = str(adapt.get("targeted_weakness_label") or "logged weaknesses")
        rnd = int(adapt.get("regeneration_count", 1)) + 1
        evidence_note = f" ({top_evidence})" if top_evidence else ""
        alex_message = (
            f"Round {rnd} focuses on {w_label}{evidence_note}. {chapter['alex_intro']}"
        )
        base_brief = public_chapter.mission_brief or public_chapter.goal
        public_chapter = public_chapter.model_copy(
            update={
                "mission_brief": (
                    f"Round {rnd} · Focus: {w_label}{evidence_note}. {base_brief}"
                )
            }
        )

    return StartSessionResponse(
        session=state,
        chapter=public_chapter,
        learner=_to_profile_summary(profile),
        alex_message=alex_message,
        step_log=step_log,
    )


@app.get("/session/{session_id}", response_model=SessionDetailResponse, tags=["Session"])
def get_session(session_id: str) -> SessionDetailResponse:
    """Return full session state and structured step logs for a session."""
    record = _get_session_record(session_id)
    chapter = _get_chapter_by_id(record.chapter_id)
    profile = QUEST_PACK["profiles_by_id"][record.learner_id]
    return SessionDetailResponse(
        session=record.state,
        chapter=_to_public_chapter(chapter),
        learner=_to_profile_summary(profile),
        step_logs=list(record.step_logs),
    )


@app.post("/session/pin", response_model=PinResponse, tags=["Gameplay"])
def submit_pin(req: PinRequest) -> PinResponse:
    """Drop a Red Pin on a code line with a Concept Tool tag and reason."""
    record = _get_session_record(req.session_id)
    state = record.state
    chapter = _get_chapter_by_id(record.chapter_id)

    if state.code_fixed:
        raise HTTPException(
            status_code=409,
            detail="Chapter flaw is already resolved and fixed.",
        )

    total_lines = len(chapter["code_lines"])
    if req.line_number > total_lines:
        raise HTTPException(
            status_code=422,
            detail=f"line_number must be between 1 and {total_lines}.",
        )

    reason_clean = req.reason.strip()
    if not reason_clean:
        raise HTTPException(
            status_code=422,
            detail="reason must contain a non-empty explanation.",
        )

    state.pinned_line = req.line_number
    pin_correct = req.line_number == chapter["bug_line"]
    target_week_id = record.week_id or _week_id_for_chapter(record.chapter_id)
    target_mission_key = record.mission_key or "m2"
    pinned_code_line = str(chapter["code_lines"][req.line_number - 1]).strip()

    profile_raw = QUEST_PACK["profiles_by_id"][record.learner_id]
    learner_profile = _get_or_init_learner_profile(profile_raw, persist_if_missing=True)
    _ensure_mission_fields(learner_profile)
    mistake_count = int(
        ((learner_profile.get("mission_mistake_counts") or {}).get(target_week_id) or {}).get(
            target_mission_key, 0
        )
    )
    solution_revealed = False
    solution_summary: Optional[str] = None

    if not pin_correct:
        state.false_positives += 1
        state.conviction_pct = 90
        diagnosis_quality = "wrong_line"
        concept_tool_matched = False
        state.signals.step_detection = SignalItemSchema(
            status=f"False Positive ({state.false_positives})",
            tone="danger",
            note=f"Pinned valid line {req.line_number}",
        )
        peer_response, ai_source, model_id = BEDROCK_CLIENT.generate_pin_reaction(
            chapter_title=chapter["title"],
            line_number=req.line_number,
            pin_correct=False,
            diagnosis_quality=diagnosis_quality,
            concept_tool=req.concept_tool,
            reason=reason_clean,
            conviction_pct=90,
            pinned_code_line=pinned_code_line,
            demo_mode=req.demo_mode,
        )
        # Guardrail: Alex cannot concede on an unverified wrong line.
        peer_response = peer_response.model_copy(
            update={"conceded": False, "conviction_pct": 90, "stance": "confident"}
        )
        learner_profile["total_false_positives"] = (
            int(learner_profile.get("total_false_positives", 0)) + 1
        )
        _record_weakness_mistake(
            learner_profile,
            week_id=target_week_id,
            mission_key=target_mission_key,
            weakness_code="wrong_line_pin",
            detail=f"Pinned line {req.line_number} ({req.concept_tool}) instead of the buggy line.",
        )
        _adjust_monster_distance(learner_profile, -12, fallback_week_id=target_week_id)
        _record_mission_mistake(
            learner_profile,
            f"Mission 3 Teach Alex: false-positive pin on line {req.line_number} ({req.concept_tool}).",
            distance_delta=0,
        )
        mistake_count = _increment_mission_mistake(
            learner_profile, target_week_id, target_mission_key
        )
        state.mission_mistakes = mistake_count
        if mistake_count >= 3:
            solution_revealed = True
            solution_summary = _build_bughunt_solution_summary(chapter)
            state.pinned_line = int(chapter["bug_line"])
            state.pin_verified = True
            state.code_fixed = True
            state.room_unlocked = True
            state.flaw_resolved = False
            state.pushback_active = False
            state.step_stage = 5
            state.code_lines[chapter["bug_line"] - 1] = chapter["fixed_line_text"]
            _mark_mission_auto_solved(learner_profile, target_week_id, target_mission_key)
            _reset_mission_mistake(learner_profile, target_week_id, target_mission_key)
            if target_mission_key == "m4_drill":
                adaptations = dict(learner_profile.get("week_adaptations") or {})
                cur_adapt = dict(adaptations.get(target_week_id) or {})
                cur_adapt["drill_completed"] = True
                cur_adapt["pending_regeneration"] = True
                if not cur_adapt.get("pending_regen_chapter_id"):
                    base_algo = _base_algorithm_for_week(target_week_id, fallback_algo=chapter.get("algorithm", "min_heap_sift_down"))
                    top_code = str(cur_adapt.get("targeted_weakness_code") or "wrong_line_pin")
                    new_rnd = int(cur_adapt.get("regeneration_count", 0)) + 1
                    r_cid, r_algo = _select_weakness_variant(base_algo, top_code, rotation_index=new_rnd - 1)
                    cur_adapt["pending_regen_chapter_id"] = r_cid
                    cur_adapt["pending_regen_algorithm"] = r_algo
                    cur_adapt["pending_regen_round"] = new_rnd
                adaptations[target_week_id] = cur_adapt
                learner_profile["week_adaptations"] = adaptations
            peer_response = peer_response.model_copy(
                update={
                    "message": f"Looks like we hit 3 tries — here is the bug fix:\n{solution_summary}",
                    "follow_up_prompt": "Good luck next time! Continue to the next door.",
                }
            )
            step_log = _append_step_log(
                record,
                event_type="SOLUTION_REVEALED_AUTO_ADVANCE",
                summary=f"Revealed Bug Hunt solution after 3 mistakes on {target_week_id}/{target_mission_key}.",
                guardrail_enforced=True,
                details={"line_number": req.line_number, "mistake_count": mistake_count},
            )
        else:
            step_log = _append_step_log(
                record,
                event_type="FALSE_POSITIVE_PIN",
                summary=f"Pinned line {req.line_number} with tag '{req.concept_tool}'.",
                guardrail_enforced=True,
                details={"line_number": req.line_number, "false_positives": state.false_positives},
            )
        _persist_session(record)
        STORE.save_learner_profile(learner_profile)
    else:
        state.pin_verified = True
        state.step_stage = max(state.step_stage, 3)
        state.conviction_pct = 80

        concept_tool_matched = (
            req.concept_tool.strip().lower() == chapter["bug_concept_tool"].strip().lower()
        )
        lowered_reason = reason_clean.lower()
        keyword_hit = any(
            kw.lower() in lowered_reason for kw in chapter.get("diagnosis_keywords", [])
        )
        diagnosis_quality = (
            "sharp"
            if concept_tool_matched and len(reason_clean) >= 15 and keyword_hit
            else "vague"
        )

        state.signals.step_detection = SignalItemSchema(
            status="Accurate",
            tone="success",
            note=f"Pinned line {req.line_number}",
        )
        state.signals.root_diagnosis = SignalItemSchema(
            status="Sharp" if diagnosis_quality == "sharp" else "Vague",
            tone="success" if diagnosis_quality == "sharp" else "warn",
            note=(
                req.concept_tool
                if diagnosis_quality == "sharp"
                else f"Needs sharper boundary proof ({req.concept_tool})"
            ),
        )
        peer_response, ai_source, model_id = BEDROCK_CLIENT.generate_pin_reaction(
            chapter_title=chapter["title"],
            line_number=req.line_number,
            pin_correct=True,
            diagnosis_quality=diagnosis_quality,
            concept_tool=req.concept_tool,
            reason=reason_clean,
            conviction_pct=80,
            pinned_code_line=pinned_code_line,
            demo_mode=req.demo_mode,
        )
        # Guardrail: Alex demands a deterministic counterexample before lowering conviction further.
        peer_response = peer_response.model_copy(
            update={"conceded": False, "conviction_pct": 80, "stance": "skeptical"}
        )
        step_log = _append_step_log(
            record,
            event_type="PIN_ACCEPTED",
            summary=(
                f"Flagged line {req.line_number} ({diagnosis_quality} diagnosis). "
                "Verifier counterexample required."
            ),
            guardrail_enforced=True,
            details={
                "line_number": req.line_number,
                "diagnosis_quality": diagnosis_quality,
                "concept_tool_matched": concept_tool_matched,
            },
        )
        if diagnosis_quality == "vague":
            _record_weakness_mistake(
                learner_profile,
                week_id=target_week_id,
                mission_key=target_mission_key,
                weakness_code="vague_root_diagnosis",
                detail=f"Pinned line {req.line_number} with vague diagnosis under '{req.concept_tool}'.",
            )
            _adjust_monster_distance(learner_profile, -6, fallback_week_id=target_week_id)
            STORE.save_learner_profile(learner_profile)
        _persist_session(record)

    return PinResponse(
        session=state,
        pin_correct=pin_correct,
        diagnosis_quality=diagnosis_quality,
        concept_tool_matched=concept_tool_matched,
        mistake_count=mistake_count,
        solution_revealed=solution_revealed,
        solution_summary=solution_summary,
        monster_distance=int(learner_profile.get("monster_distance", 65)),
        monster_caught=bool(learner_profile.get("monster_caught", False)),
        peer_response=peer_response,
        ai_source=ai_source,  # type: ignore[arg-type]
        model_id=model_id,
        step_log=step_log,
    )


@app.post("/session/verify", response_model=VerifyResponse, tags=["Gameplay"])
def run_verifier(req: VerifyRequest) -> VerifyResponse:
    """Execute a student counterexample in the deterministic Python Code Verifier."""
    record = _get_session_record(req.session_id)
    state = record.state
    chapter = _get_chapter_by_id(record.chapter_id)

    if not state.pin_verified:
        raise HTTPException(
            status_code=409,
            detail="Pin the flawed line with POST /session/pin before running the Code Verifier.",
        )

    excuse_quote = chapter["pushback_defense"]["excuse_quote"]
    (
        verifier_result,
        concede_allowed,
        peer_response,
        ai_source,
        model_id,
        _,
    ) = _orchestrator().run_verify(
        learner_id=record.learner_id,
        chapter_title=chapter["title"],
        algorithm=chapter["algorithm"],
        bug_line=chapter["bug_line"],
        excuse_quote=excuse_quote,
        arr=req.array,
        target=req.target,
        run_fixed_version=state.code_fixed,
        conviction_pct=state.conviction_pct,
        demo_mode=req.demo_mode,
    )

    target_week_id = record.week_id or _week_id_for_chapter(record.chapter_id)
    target_mission_key = record.mission_key or "m2"
    profile_raw = QUEST_PACK["profiles_by_id"][record.learner_id]
    learner_profile = _get_or_init_learner_profile(profile_raw, persist_if_missing=True)
    _ensure_mission_fields(learner_profile)
    mistake_count = int(
        ((learner_profile.get("mission_mistake_counts") or {}).get(target_week_id) or {}).get(
            target_mission_key, 0
        )
    )

    if not verifier_result.valid_input:
        solution_revealed = False
        solution_summary: Optional[str] = None
        if not state.code_fixed:
            _record_weakness_mistake(
                learner_profile,
                week_id=target_week_id,
                mission_key=target_mission_key,
                weakness_code="counterexample_miss",
                detail=verifier_result.error or "Submitted invalid verifier input.",
            )
            _adjust_monster_distance(learner_profile, -10, fallback_week_id=target_week_id)
            mistake_count = _increment_mission_mistake(
                learner_profile, target_week_id, target_mission_key
            )
            state.mission_mistakes = mistake_count
            if mistake_count >= 3:
                solution_revealed = True
                solution_summary = _build_bughunt_solution_summary(chapter)
                state.pinned_line = int(chapter["bug_line"])
                state.code_fixed = True
                state.room_unlocked = True
                state.flaw_resolved = False
                state.pushback_active = False
                state.step_stage = 5
                state.code_lines[chapter["bug_line"] - 1] = chapter["fixed_line_text"]
                _mark_mission_auto_solved(learner_profile, target_week_id, target_mission_key)
                _reset_mission_mistake(learner_profile, target_week_id, target_mission_key)
                if target_mission_key == "m4_drill":
                    adaptations = dict(learner_profile.get("week_adaptations") or {})
                    cur_adapt = dict(adaptations.get(target_week_id) or {})
                    cur_adapt["drill_completed"] = True
                    cur_adapt["pending_regeneration"] = True
                    if not cur_adapt.get("pending_regen_chapter_id"):
                        base_algo = _base_algorithm_for_week(target_week_id, fallback_algo=chapter.get("algorithm", "min_heap_sift_down"))
                        top_code = str(cur_adapt.get("targeted_weakness_code") or "counterexample_miss")
                        new_rnd = int(cur_adapt.get("regeneration_count", 0)) + 1
                        r_cid, r_algo = _select_weakness_variant(base_algo, top_code, rotation_index=new_rnd - 1)
                        cur_adapt["pending_regen_chapter_id"] = r_cid
                        cur_adapt["pending_regen_algorithm"] = r_algo
                        cur_adapt["pending_regen_round"] = new_rnd
                    adaptations[target_week_id] = cur_adapt
                    learner_profile["week_adaptations"] = adaptations
                peer_response = peer_response.model_copy(
                    update={
                        "message": f"After 3 tries, here is the solution:\n{solution_summary}",
                        "follow_up_prompt": "Good luck next time! Continue to the next door.",
                    }
                )
            STORE.save_learner_profile(learner_profile)
        step_log = _append_step_log(
            record,
            event_type="SOLUTION_REVEALED_AUTO_ADVANCE" if solution_revealed else "VERIFIER_INPUT_ERROR",
            summary=verifier_result.error or "Invalid verifier input.",
            guardrail_enforced=True,
            details={"array": req.array, "target": req.target, "mistake_count": mistake_count},
        )
        _persist_session(record)
        return VerifyResponse(
            session=state,
            verifier_result=verifier_result,
            guardrail_blocked_concession=not solution_revealed,
            pushback_triggered=False,
            pushback_excuse=None,
            pushback_options=[],
            mistake_count=mistake_count,
            solution_revealed=solution_revealed,
            solution_summary=solution_summary,
            monster_distance=int(learner_profile.get("monster_distance", 65)),
            monster_caught=bool(learner_profile.get("monster_caught", False)),
            peer_response=peer_response,
            ai_source=ai_source,  # type: ignore[arg-type]
            model_id=model_id,
            step_log=step_log,
        )

    if state.code_fixed:
        step_log = _append_step_log(
            record,
            event_type="VERIFIER_RECHECK_V2",
            summary=f"Fixed v2 passed on array={req.array} -> {verifier_result.actual_text}.",
            guardrail_enforced=True,
            details={"actual": verifier_result.actual_text},
        )
        _persist_session(record)
        return VerifyResponse(
            session=state,
            verifier_result=verifier_result,
            guardrail_blocked_concession=False,
            pushback_triggered=False,
            pushback_excuse=None,
            pushback_options=[],
            mistake_count=mistake_count,
            solution_revealed=False,
            solution_summary=None,
            monster_distance=int(learner_profile.get("monster_distance", 65)),
            monster_caught=bool(learner_profile.get("monster_caught", False)),
            peer_response=peer_response,
            ai_source="demo_fallback",
            model_id="deterministic-recheck",
            step_log=step_log,
        )

    if not concede_allowed:
        state.conviction_pct = max(state.conviction_pct, 80)
        state.signals.verifier_proof = SignalItemSchema(
            status="Budget Exceeded" if verifier_result.budget_exceeded else "Not Broken",
            tone="warn",
            note=(
                f"Step budget ({verifier_result.step_budget}) exceeded"
                if verifier_result.budget_exceeded
                else f"Passed buggy code ({verifier_result.actual_text})"
            ),
        )
        _record_weakness_mistake(
            learner_profile,
            week_id=target_week_id,
            mission_key=target_mission_key,
            weakness_code="counterexample_miss",
            detail=f"Input {req.array} passed buggy code ({verifier_result.actual_text}); missed failing edge case.",
        )
        _adjust_monster_distance(learner_profile, -10, fallback_week_id=target_week_id)
        mistake_count = _increment_mission_mistake(
            learner_profile, target_week_id, target_mission_key
        )
        state.mission_mistakes = mistake_count
        solution_revealed = False
        solution_summary = None
        if mistake_count >= 3:
            solution_revealed = True
            solution_summary = _build_bughunt_solution_summary(chapter)
            state.pinned_line = int(chapter["bug_line"])
            state.code_fixed = True
            state.room_unlocked = True
            state.flaw_resolved = False
            state.pushback_active = False
            state.step_stage = 5
            state.code_lines[chapter["bug_line"] - 1] = chapter["fixed_line_text"]
            _mark_mission_auto_solved(learner_profile, target_week_id, target_mission_key)
            _reset_mission_mistake(learner_profile, target_week_id, target_mission_key)
            if target_mission_key == "m4_drill":
                adaptations = dict(learner_profile.get("week_adaptations") or {})
                cur_adapt = dict(adaptations.get(target_week_id) or {})
                cur_adapt["drill_completed"] = True
                cur_adapt["pending_regeneration"] = True
                if not cur_adapt.get("pending_regen_chapter_id"):
                    base_algo = _base_algorithm_for_week(target_week_id, fallback_algo=chapter.get("algorithm", "min_heap_sift_down"))
                    top_code = str(cur_adapt.get("targeted_weakness_code") or "counterexample_miss")
                    new_rnd = int(cur_adapt.get("regeneration_count", 0)) + 1
                    r_cid, r_algo = _select_weakness_variant(base_algo, top_code, rotation_index=new_rnd - 1)
                    cur_adapt["pending_regen_chapter_id"] = r_cid
                    cur_adapt["pending_regen_algorithm"] = r_algo
                    cur_adapt["pending_regen_round"] = new_rnd
                adaptations[target_week_id] = cur_adapt
                learner_profile["week_adaptations"] = adaptations
            peer_response = peer_response.model_copy(
                update={
                    "message": f"After 3 tries, here is the bug fix:\n{solution_summary}",
                    "follow_up_prompt": "Good luck next time! Continue to the next door.",
                }
            )
            step_log = _append_step_log(
                record,
                event_type="SOLUTION_REVEALED_AUTO_ADVANCE",
                summary=f"Revealed Bug Hunt solution after 3 verifier misses on {target_week_id}/{target_mission_key}.",
                guardrail_enforced=True,
                details={"array": req.array, "mistake_count": mistake_count},
            )
        else:
            step_log = _append_step_log(
                record,
                event_type="VERIFIER_PASS_GUARDRAIL_BLOCKED",
                summary=(
                    f"Input {req.array} passed buggy code ({verifier_result.actual_text}). "
                    "Code Guardrail blocked peer concession."
                ),
                guardrail_enforced=True,
                details={
                    "array": req.array,
                    "target": req.target,
                    "actual": verifier_result.actual_text,
                    "expected": verifier_result.expected_text,
                },
            )
        _persist_session(record)
        STORE.save_learner_profile(learner_profile)
        return VerifyResponse(
            session=state,
            verifier_result=verifier_result,
            guardrail_blocked_concession=not solution_revealed,
            pushback_triggered=False,
            pushback_excuse=None,
            pushback_options=[],
            mistake_count=mistake_count,
            solution_revealed=solution_revealed,
            solution_summary=solution_summary,
            monster_distance=int(learner_profile.get("monster_distance", 65)),
            monster_caught=bool(learner_profile.get("monster_caught", False)),
            peer_response=peer_response,
            ai_source=ai_source,  # type: ignore[arg-type]
            model_id=model_id,
            step_log=step_log,
        )

    # Counterexample confirmed the bug -> drop conviction and trigger 1 adversarial pushback excuse.
    state.counterexample_broken = True
    state.pushback_active = True
    state.step_stage = max(state.step_stage, 4)
    state.conviction_pct = 45
    record.last_breaking_array = list(req.array)
    record.last_breaking_target = req.target
    state.signals.verifier_proof = SignalItemSchema(
        status="Bug Proven",
        tone="success",
        note=f"Got {verifier_result.actual_text}, expected {verifier_result.expected_text}",
    )

    pushback_options = [
        PushbackOptionSchema(**option)
        for option in chapter["pushback_defense"]["options"]
    ]
    step_log = _append_step_log(
        record,
        event_type="VERIFIER_BUG_CONFIRMED",
        summary=(
            f"Counterexample {req.array} broke buggy code "
            f"({verifier_result.actual_text} vs {verifier_result.expected_text}). Pushback triggered."
        ),
        guardrail_enforced=True,
        details={
            "array": req.array,
            "target": req.target,
            "actual": verifier_result.actual_text,
            "expected": verifier_result.expected_text,
        },
    )
    _persist_session(record)
    return VerifyResponse(
        session=state,
        verifier_result=verifier_result,
        guardrail_blocked_concession=False,
        pushback_triggered=True,
        pushback_excuse=excuse_quote,
        pushback_options=pushback_options,
        mistake_count=mistake_count,
        solution_revealed=False,
        solution_summary=None,
        monster_distance=int(learner_profile.get("monster_distance", 65)),
        monster_caught=bool(learner_profile.get("monster_caught", False)),
        peer_response=peer_response,
        ai_source=ai_source,  # type: ignore[arg-type]
        model_id=model_id,
        step_log=step_log,
    )


@app.post("/session/pushback", response_model=PushbackResponse, tags=["Gameplay"])
def resolve_pushback(req: PushbackRequest) -> PushbackResponse:
    """Resolve Step 4 AI peer pushback via Path A (hold_firm) or Path B (fold_to_peer)."""
    record = _get_session_record(req.session_id)
    state = record.state
    chapter = _get_chapter_by_id(record.chapter_id)

    if not state.counterexample_broken:
        raise HTTPException(
            status_code=409,
            detail="Confirm a failing counterexample with POST /session/verify before answering pushback.",
        )

    state.pushback_action = req.action
    state.step_stage = 5
    blind_spot_logged: Optional[str] = None
    recheck_result = None

    if req.action == "hold_firm":
        state.conviction_pct = 0
        state.code_fixed = True
        state.room_unlocked = True
        state.flaw_resolved = True
        state.pushback_active = False
        state.code_lines[chapter["bug_line"] - 1] = chapter["fixed_line_text"]
        state.blind_spots = [
            spot
            for spot in state.blind_spots
            if spot not in ("sycophancy", "weak_termination_proof")
        ]
        state.signals.pushback_defense = SignalItemSchema(
            status="Held Firm",
            tone="success",
            note="Proved invariant and termination",
        )

        skill_key = chapter["mastery_skill_key"]
        state.mastery[skill_key] = min(98, state.mastery.get(skill_key, 50) + 28)
        state.mastery["Loop Termination Proofs"] = min(
            98, state.mastery.get("Loop Termination Proofs", 40) + 24
        )
        state.mastery["Pushback Resistance"] = min(
            98, state.mastery.get("Pushback Resistance", 45) + 32
        )

        if record.last_breaking_array is not None:
            recheck_result = verify_counterexample(
                algorithm=chapter["algorithm"],
                arr=record.last_breaking_array,
                target=record.last_breaking_target,
                run_fixed_version=True,
            )

        peer_response, ai_source, model_id = BEDROCK_CLIENT.generate_pushback_reaction(
            chapter_title=chapter["title"],
            bug_line=chapter["bug_line"],
            action=req.action,
            student_response=req.student_response,
            conviction_pct=0,
            demo_mode=req.demo_mode,
        )
        peer_response = peer_response.model_copy(
            update={"conceded": True, "conviction_pct": 0, "stance": "convinced"}
        )
        step_log = _append_step_log(
            record,
            event_type="PATH_A_HOLD_FIRM",
            summary="Student held firm with proof. Conviction 0%, room unlocked, flaw fixed to v2.",
            guardrail_enforced=True,
            details={"room_unlocked": True, "flaw_resolved": True},
        )
    elif req.action == "fold_to_peer":
        state.conviction_pct = 75
        state.code_fixed = False
        state.room_unlocked = False
        state.flaw_resolved = False
        blind_spot_logged = "sycophancy"
        if "sycophancy" not in state.blind_spots:
            state.blind_spots.append("sycophancy")
        state.signals.pushback_defense = SignalItemSchema(
            status="Folded (Trap)",
            tone="danger",
            note="Sycophancy blind spot logged",
        )
        state.mastery["Pushback Resistance"] = max(
            10, state.mastery.get("Pushback Resistance", 35) - 14
        )

        peer_response, ai_source, model_id = BEDROCK_CLIENT.generate_pushback_reaction(
            chapter_title=chapter["title"],
            bug_line=chapter["bug_line"],
            action=req.action,
            student_response=req.student_response,
            conviction_pct=75,
            demo_mode=req.demo_mode,
        )
        peer_response = peer_response.model_copy(
            update={"conceded": False, "conviction_pct": 75, "stance": "reinforced_bug"}
        )
        step_log = _append_step_log(
            record,
            event_type="PATH_B_SYCOPHANCY_LOGGED",
            summary="Student folded to Alex's false excuse. Logged 'sycophancy' blind spot.",
            guardrail_enforced=True,
            details={"blind_spot": "sycophancy", "room_unlocked": False},
        )
    else:
        state.conviction_pct = 55
        state.code_fixed = False
        state.room_unlocked = False
        state.flaw_resolved = False
        blind_spot_logged = "weak_termination_proof"
        if "weak_termination_proof" not in state.blind_spots:
            state.blind_spots.append("weak_termination_proof")
        state.signals.pushback_defense = SignalItemSchema(
            status="Shaky Guess",
            tone="warn",
            note="Missing termination/invariant reason",
        )

        peer_response, ai_source, model_id = BEDROCK_CLIENT.generate_pushback_reaction(
            chapter_title=chapter["title"],
            bug_line=chapter["bug_line"],
            action=req.action,
            student_response=req.student_response,
            conviction_pct=55,
            demo_mode=req.demo_mode,
        )
        peer_response = peer_response.model_copy(
            update={"conceded": False, "conviction_pct": 55, "stance": "defensive"}
        )
        step_log = _append_step_log(
            record,
            event_type="PATH_B_SURFACE_GUESS",
            summary="Student asserted fix without explaining termination proof.",
            guardrail_enforced=True,
            details={"blind_spot": "weak_termination_proof", "room_unlocked": False},
        )

    _persist_session(record)
    profile_raw = QUEST_PACK["profiles_by_id"][record.learner_id]
    learner_profile = _get_or_init_learner_profile(profile_raw, persist_if_missing=True)
    _ensure_mission_fields(learner_profile)
    learner_profile["mastery"] = dict(state.mastery)
    learner_profile["active_blind_spots"] = list(state.blind_spots)
    outcomes = dict(learner_profile.get("pushback_outcomes") or {})
    for outcome_key in ("hold_firm", "fold_to_peer", "surface_guess"):
        outcomes.setdefault(outcome_key, 0)
    outcomes[req.action] = int(outcomes.get(req.action, 0)) + 1
    learner_profile["pushback_outcomes"] = outcomes
    target_week_id = record.week_id or _week_id_for_chapter(record.chapter_id)
    target_mission_key = record.mission_key or "m2"
    week_unlocked_next: Optional[str] = None
    mistake_count = int(
        ((learner_profile.get("mission_mistake_counts") or {}).get(target_week_id) or {}).get(
            target_mission_key, 0
        )
    )
    solution_revealed = False
    solution_summary: Optional[str] = None

    if req.action == "hold_firm" and state.flaw_resolved:
        completed = list(learner_profile.get("completed_chapters", []))
        if record.chapter_id not in completed:
            completed.append(record.chapter_id)
        learner_profile["completed_chapters"] = completed
        _mark_week_mission_done(learner_profile, target_week_id, target_mission_key)
        _clear_mission_auto_solved(learner_profile, target_week_id, target_mission_key)
        _reset_mission_mistake(learner_profile, target_week_id, target_mission_key)
        mistake_count = 0
        just_escaped = False
        if target_mission_key == "m4_drill":
            adaptations = dict(learner_profile.get("week_adaptations") or {})
            if target_week_id in adaptations:
                adapt_entry = dict(adaptations[target_week_id])
                adapt_entry["drill_completed"] = True
                adaptations[target_week_id] = adapt_entry
                learner_profile["week_adaptations"] = adaptations
            updated_logs = [dict(item) for item in (learner_profile.get("weakness_logs") or [])]
            for item in updated_logs:
                if str(item.get("week_id") or "") == target_week_id:
                    item["cycle_count"] = 0
            learner_profile["weakness_logs"] = updated_logs
            next_wk, is_final = _next_sequential_week_id(
                learner_profile, record.learner_id, target_week_id
            )
            if next_wk:
                _unlock_week(learner_profile, next_wk)
                week_unlocked_next = next_wk
            elif is_final:
                learner_profile["escaped_vault"] = True
                learner_profile["monster_distance"] = 100
                just_escaped = True

        if record.chapter_id == "chapter_1_binary_search" and not target_week_id.startswith("week_gen-"):
            if "mission_3_teach_alex" in (learner_profile.get("completed_missions") or []):
                _mark_mission_completed(learner_profile, "mission_4_dreamer_boss")
                learner_profile["escaped_vault"] = True
                learner_profile["monster_distance"] = 100
            else:
                learner_profile["monster_distance"] = _clamp_monster_distance(
                    int(learner_profile.get("monster_distance", 65)) + 20
                )
                _mark_mission_completed(learner_profile, "mission_3_teach_alex")
                _mark_mission_unlocked(learner_profile, "mission_4_dreamer_boss")
        else:
            _mark_mission_completed(learner_profile, "mission_4_dreamer_boss")
            if not just_escaped:
                learner_profile["monster_distance"] = _clamp_monster_distance(
                    int(learner_profile.get("monster_distance", 65)) + 18
                )
    elif req.action == "fold_to_peer":
        _record_weakness_mistake(
            learner_profile,
            week_id=target_week_id,
            mission_key=target_mission_key,
            weakness_code="sycophancy_pushback",
            detail=f"Folded to Alex's false excuse on {chapter['title']}.",
        )
        _record_mission_mistake(
            learner_profile,
            "Mission 3 Teach Alex: folded under peer pushback (sycophancy).",
            distance_delta=-15,
        )
        mistake_count = _increment_mission_mistake(
            learner_profile, target_week_id, target_mission_key
        )
        state.mission_mistakes = mistake_count
    else:
        _record_weakness_mistake(
            learner_profile,
            week_id=target_week_id,
            mission_key=target_mission_key,
            weakness_code="weak_invariant_defense",
            detail=f"Submitted surface guess without invariant proof on {chapter['title']}.",
        )
        _record_mission_mistake(
            learner_profile,
            "Mission 3 Teach Alex: guessed fix without termination proof.",
            distance_delta=-10,
        )
        mistake_count = _increment_mission_mistake(
            learner_profile, target_week_id, target_mission_key
        )
        state.mission_mistakes = mistake_count

    if req.action != "hold_firm" and mistake_count >= 3:
        solution_revealed = True
        solution_summary = _build_bughunt_solution_summary(chapter)
        state.pinned_line = int(chapter["bug_line"])
        state.code_fixed = True
        state.room_unlocked = True
        state.flaw_resolved = False
        state.pushback_active = False
        state.step_stage = 5
        state.code_lines[chapter["bug_line"] - 1] = chapter["fixed_line_text"]
        _mark_mission_auto_solved(learner_profile, target_week_id, target_mission_key)
        _reset_mission_mistake(learner_profile, target_week_id, target_mission_key)
        if target_mission_key == "m4_drill":
            adaptations = dict(learner_profile.get("week_adaptations") or {})
            cur_adapt = dict(adaptations.get(target_week_id) or {})
            cur_adapt["drill_completed"] = True
            cur_adapt["pending_regeneration"] = True
            if not cur_adapt.get("pending_regen_chapter_id"):
                base_algo = _base_algorithm_for_week(target_week_id, fallback_algo=chapter.get("algorithm", "min_heap_sift_down"))
                top_code = str(cur_adapt.get("targeted_weakness_code") or "sycophancy_pushback")
                new_rnd = int(cur_adapt.get("regeneration_count", 0)) + 1
                r_cid, r_algo = _select_weakness_variant(base_algo, top_code, rotation_index=new_rnd - 1)
                cur_adapt["pending_regen_chapter_id"] = r_cid
                cur_adapt["pending_regen_algorithm"] = r_algo
                cur_adapt["pending_regen_round"] = new_rnd
            adaptations[target_week_id] = cur_adapt
            learner_profile["week_adaptations"] = adaptations
        peer_response = peer_response.model_copy(
            update={
                "message": f"Looks like we hit 3 tries — here is the full proof:\n{solution_summary}",
                "follow_up_prompt": "Good luck next time! Continue to the next door.",
            }
        )
        _persist_session(record)

    _orchestrator().record_trace(
        learner_id=record.learner_id,
        action="pushback_defense",
        plan="Plan: evaluate student defense against Alex pushback excuse.",
        tool_used="run_tests + llm" if req.action == "hold_firm" else "guardrail + llm",
        guardrail_triggered=req.action != "hold_firm",
        outcome=f"Pushback outcome '{req.action}'; room_unlocked={state.room_unlocked}.",
        step_count=2,
    )
    STORE.save_learner_profile(learner_profile)

    return PushbackResponse(
        session=state,
        action=req.action,
        room_unlocked=state.room_unlocked,
        flaw_resolved=state.flaw_resolved,
        blind_spot_logged=blind_spot_logged,
        recheck_result=recheck_result,
        monster_distance=int(learner_profile.get("monster_distance", 65)),
        monster_caught=bool(learner_profile.get("monster_caught", False)),
        mistake_count=mistake_count,
        solution_revealed=solution_revealed,
        solution_summary=solution_summary,
        week_unlocked_next=week_unlocked_next,
        peer_response=peer_response,
        ai_source=ai_source,  # type: ignore[arg-type]
        model_id=model_id,
        step_log=step_log,
    )


@app.post("/session/hint", response_model=HintResponse, tags=["Gameplay"])
def reveal_next_hint(req: HintRequest) -> HintResponse:
    """Return the next step of the 3-step Hint Ladder (narrow lines -> failing test -> concept card)."""
    record = _get_session_record(req.session_id)
    state = record.state
    chapter = _get_chapter_by_id(record.chapter_id)

    hints = [HintStepSchema(**item) for item in chapter["hint_ladder"]]
    prev_hints = state.hints_revealed
    if state.hints_revealed < len(hints):
        state.hints_revealed += 1

    current_hint = hints[state.hints_revealed - 1]
    revealed_hints = hints[: state.hints_revealed]
    hints_remaining = len(hints) - state.hints_revealed

    step_log = _append_step_log(
        record,
        event_type="HINT_REVEALED",
        summary=f"Revealed Hint {current_hint.step}/3 ({current_hint.kind}): {current_hint.title}.",
        guardrail_enforced=False,
        details={"hint_step": current_hint.step, "hint_kind": current_hint.kind},
    )
    _persist_session(record)
    if state.hints_revealed > prev_hints:
        profile_raw = QUEST_PACK["profiles_by_id"][record.learner_id]
        learner_profile = _get_or_init_learner_profile(profile_raw, persist_if_missing=True)
        learner_profile["total_hints_used"] = (
            int(learner_profile.get("total_hints_used", 0)) + 1
        )
        STORE.save_learner_profile(learner_profile)

    return HintResponse(
        session=state,
        hint=current_hint,
        revealed_hints=revealed_hints,
        hints_remaining=hints_remaining,
        step_log=step_log,
    )


@app.post("/session/dream", response_model=DreamResponse, tags=["Dreamer"])
def run_dream_consolidation(req: DreamRequest) -> DreamResponse:
    """Run 4-stage offline Dreamer consolidation across Missions 1-3 and unlock Mission 4 Boss."""
    record = _get_session_record(req.session_id)
    state = record.state
    current_chapter = _get_chapter_by_id(record.chapter_id)
    profile = QUEST_PACK["profiles_by_id"][record.learner_id]
    learner_profile = _get_or_init_learner_profile(profile, persist_if_missing=True)
    _ensure_mission_fields(learner_profile)
    cross_mission_mistakes = list(learner_profile.get("mission_mistakes") or [])

    pruned_logs = [
        PrunedLogSchema(
            log_id=item["log_id"],
            original_text=item["text"],
            reason_pruned=item.get("reason_stale") or "Stale trace pruned during Dreamer Stage 3.",
        )
        for item in record.seeded_logs
        if item.get("is_stale")
    ]

    retained_events = (
        [item["text"] for item in record.seeded_logs if not item.get("is_stale")]
        + [f"[{entry.event_type}] {entry.summary}" for entry in record.step_logs]
        + [f"[CROSS_MISSION_MISTAKE] {mistake}" for mistake in cross_mission_mistakes]
    )

    raw_log_count = (
        len(record.seeded_logs) + len(record.step_logs) + len(cross_mission_mistakes)
    )
    pruned_log_count = len(pruned_logs)
    retained_log_count = len(retained_events)

    target_week_id = record.week_id or _week_id_for_chapter(record.chapter_id)
    week_done = set((learner_profile.get("week_progress") or {}).get(target_week_id) or [])
    is_legacy_ch1 = (
        record.chapter_id == "chapter_1_binary_search"
        and not target_week_id.startswith("week_gen-")
    )
    passed_mastery = (state.pushback_action == "hold_firm" and state.flaw_resolved) or (
        not is_legacy_ch1
        and state.pushback_action is None
        and (
            "m2" in week_done
            or "m4_drill" in week_done
            or record.chapter_id in (learner_profile.get("completed_chapters") or [])
        )
    )
    if (
        not is_legacy_ch1
        and not passed_mastery
        and state.pushback_action != "hold_firm"
        and ("m2" in week_done or "m4_drill" in week_done)
    ):
        passed_mastery = True

    retry_chapter_id = (
        record.chapter_id
        if record.chapter_id in GENERATED_BOSS_CHAPTERS
        else (
            "chapter_bst_locate"
            if target_week_id == "week_7"
            else ("chapter_week8_linear_probing" if target_week_id == "week_8" else "chapter_week6_min_heap")
        )
    )

    week_entries = _get_week_weakness_entries(learner_profile, target_week_id)
    active_entries = [item for item in week_entries if int(item.get("cycle_count", 0)) > 0]
    by_code: dict[str, int] = {}
    by_mission: dict[str, int] = {}
    total_cycle_mistakes = 0
    for item in active_entries:
        cyc = int(item.get("cycle_count", 0))
        total_cycle_mistakes += cyc
        code = str(item["weakness_code"])
        mkey = str(item["mission_key"])
        by_code[code] = by_code.get(code, 0) + cyc
        by_mission[mkey] = by_mission.get(mkey, 0) + cyc
    max_weakness_mistakes = max(by_code.values(), default=0)
    max_mission_mistakes = max(by_mission.values(), default=0)
    missions_with_mistakes = sum(1 for cnt in by_mission.values() if cnt >= 1)
    top_entry = (
        max(
            active_entries,
            key=lambda item: (
                int(item.get("cycle_count", 0)),
                int(item.get("count", 0)),
                str(item.get("last_seen_utc", "")),
            ),
        )
        if active_entries
        else None
    )

    week_adaptations = dict(learner_profile.get("week_adaptations") or {})
    existing_adapt = dict(week_adaptations.get(target_week_id) or {})
    current_regen_count = int(existing_adapt.get("regeneration_count", 0))
    skip_mark_m3 = False
    adaptation_summary: Optional[str] = None
    adaptation_obj: DreamAdaptationSchema

    if is_legacy_ch1:
        if passed_mastery:
            outcome_branch = "path_a_mastery"
            unlocked_chapter_id = "chapter_2a_insertion_sort"
            recommended_focus = (
                "Transfer boundary discipline to index-0 shifting in Insertion Sort Gate."
            )
            active_blind_spots = [
                BlindSpotSchema(
                    code="resolved_boundary_mastery",
                    label="Boundary & Pushback Mastery Verified",
                    severity="resolved",
                    evidence=(
                        f"Proved flaw in {current_chapter['room_name']} and held firm during "
                        "adversarial pushback."
                    ),
                )
            ]
        elif state.pushback_action == "fold_to_peer" or "sycophancy" in state.blind_spots:
            outcome_branch = "path_b_sycophancy"
            unlocked_chapter_id = "chapter_2b_pushback_drill"
            recommended_focus = (
                "Defend loop invariants against confident peer excuses without folding."
            )
            active_blind_spots = [
                BlindSpotSchema(
                    code="sycophancy",
                    label="Sycophancy Under Peer Pushback",
                    severity="high",
                    evidence=(
                        "Student proved the bug with a deterministic counterexample yet folded "
                        "to Alex's flawed excuse."
                    ),
                )
            ]
        else:
            outcome_branch = "path_b_reinforcement"
            unlocked_chapter_id = "chapter_2b_pushback_drill"
            recommended_focus = (
                "Practice connecting counterexamples to explicit loop invariant proofs."
            )
            active_blind_spots = [
                BlindSpotSchema(
                    code="weak_termination_proof",
                    label="Incomplete Termination / Invariant Defense",
                    severity="medium",
                    evidence=(
                        "Session ended before holding firm with a complete invariant or "
                        "termination explanation."
                    ),
                )
            ]
        unlocked_chapter_raw = _get_chapter_by_id(unlocked_chapter_id)
        adaptation_obj = DreamAdaptationSchema(
            action="none",
            week_id=target_week_id,
            target_chapter_id=unlocked_chapter_raw["chapter_id"],
            target_algorithm=unlocked_chapter_raw["algorithm"],
            total_mistakes_considered=total_cycle_mistakes,
            regenerated_round=current_regen_count,
            reason=recommended_focus,
        )
    else:
        fallback_algo = current_chapter.get("algorithm", "min_heap_sift_down")
        if target_week_id.startswith("week_gen-"):
            gen_cid = target_week_id[len("week_") :]
            for gen_raw in STORE.list_generated_chapters(record.learner_id, limit=20):
                if gen_raw.get("chapter_id") == gen_cid:
                    fallback_algo = (
                        gen_raw.get("parsed_summary", {}).get("matched_algorithm")
                        or fallback_algo
                    )
                    break
        base_algo = _base_algorithm_for_week(target_week_id, fallback_algo=fallback_algo)
        week_display = _format_week_display_name(target_week_id, record.learner_id)

        if (
            missions_with_mistakes >= 2
            or max_weakness_mistakes >= 3
            or max_mission_mistakes >= 3
            or total_cycle_mistakes >= 4
        ):
            assert top_entry is not None
            top_code = str(top_entry["weakness_code"])
            top_label = WEAKNESS_LABELS.get(top_code, str(top_entry["label"]))
            top_tip = WEAKNESS_PLAIN_TIPS.get(
                top_code, "Check boundary conditions on small test inputs before submitting."
            )
            top_evidence = str(top_entry.get("last_detail") or top_label)[:160]
            new_regen_count = current_regen_count + 1
            regen_cid, regen_algo = _select_weakness_variant(
                base_algo, top_code, rotation_index=new_regen_count - 1
            )
            if missions_with_mistakes >= 2:
                reason_txt = (
                    f"You had mistakes across {missions_with_mistakes} doors in {week_display}, "
                    f"mostly in {top_label}. Repeat {week_display} in Round {new_regen_count + 1} with fresh exercises "
                    f"focused on this gap.\nTip: {top_tip}"
                )
            else:
                peak_mistakes = max(max_weakness_mistakes, max_mission_mistakes)
                reason_txt = (
                    f"You had {_plural(total_cycle_mistakes, 'mistake')} in {week_display}, "
                    f"mostly in {top_label} ({_plural(peak_mistakes, 'mistake')}). "
                    f"Start Round {new_regen_count + 1} with fresh exercises tailored to this area.\nTip: {top_tip}"
                )
            existing_mode = existing_adapt.get("mode")
            week_adaptations[target_week_id] = {
                "mode": existing_mode if existing_mode in ("add_alex_drill", "regenerate_week") else "none",
                "regeneration_count": current_regen_count,
                "pending_regeneration": True,
                "pending_regen_chapter_id": regen_cid,
                "pending_regen_algorithm": regen_algo,
                "pending_regen_round": new_regen_count,
                "targeted_weakness_code": top_code,
                "targeted_weakness_label": top_label,
                "targeted_weakness_evidence": top_evidence,
                "total_mistakes_considered": total_cycle_mistakes,
                "regen_chapter_id": existing_adapt.get("regen_chapter_id"),
                "regen_algorithm": existing_adapt.get("regen_algorithm"),
                "drill_chapter_id": existing_adapt.get("drill_chapter_id"),
                "drill_algorithm": existing_adapt.get("drill_algorithm"),
                "drill_completed": bool(existing_adapt.get("drill_completed", False)),
                "reason": reason_txt,
            }
            learner_profile["week_adaptations"] = week_adaptations

            outcome_branch = (
                "path_b_sycophancy"
                if "sycophancy_pushback" in by_code
                else "path_b_reinforcement"
            )
            unlocked_chapter_id = regen_cid
            recommended_focus = (
                f"Start {week_display} Round {new_regen_count + 1} with fresh exercises focused on {top_label}."
            )
            adaptation_summary = reason_txt
            unlocked_chapter_raw = _get_chapter_by_id(unlocked_chapter_id)
            adaptation_obj = DreamAdaptationSchema(
                action="regenerate_week",
                week_id=target_week_id,
                target_chapter_id=unlocked_chapter_raw["chapter_id"],
                target_algorithm=unlocked_chapter_raw["algorithm"],
                targeted_weakness_code=top_code,
                targeted_weakness_label=top_label,
                total_mistakes_considered=total_cycle_mistakes,
                regenerated_round=new_regen_count,
                pending_regeneration=True,
                reason=reason_txt[:400],
            )
        elif total_cycle_mistakes >= 1:
            assert top_entry is not None
            top_code = str(top_entry["weakness_code"])
            top_label = WEAKNESS_LABELS.get(top_code, str(top_entry["label"]))
            top_evidence = str(top_entry.get("last_detail") or top_label)[:160]
            drill_cid, drill_algo = _select_weakness_variant(
                base_algo, top_code, rotation_index=current_regen_count
            )
            reason_txt = (
                f"You had {_plural(total_cycle_mistakes, 'mistake')} in {top_label}. "
                "Door 4 is now open: Alex wrote a new bug in this exact area for you to catch."
            )
            week_adaptations[target_week_id] = {
                "mode": "add_alex_drill",
                "regeneration_count": current_regen_count,
                "targeted_weakness_code": top_code,
                "targeted_weakness_label": top_label,
                "targeted_weakness_evidence": top_evidence,
                "total_mistakes_considered": total_cycle_mistakes,
                "regen_chapter_id": existing_adapt.get("regen_chapter_id"),
                "regen_algorithm": existing_adapt.get("regen_algorithm"),
                "drill_chapter_id": drill_cid,
                "drill_algorithm": drill_algo,
                "drill_completed": False,
                "reason": reason_txt,
            }
            learner_profile["week_adaptations"] = week_adaptations

            raw_week_prog = dict(learner_profile.get("week_progress") or {})
            raw_week_prog[target_week_id] = [
                k for k in (raw_week_prog.get(target_week_id) or []) if k != "m4_drill"
            ]
            learner_profile["week_progress"] = raw_week_prog

            if passed_mastery:
                outcome_branch = "path_a_mastery"
            elif state.pushback_action == "fold_to_peer" or "sycophancy" in state.blind_spots or "sycophancy_pushback" in by_code:
                outcome_branch = "path_b_sycophancy"
            else:
                outcome_branch = "path_b_reinforcement"
            unlocked_chapter_id = drill_cid
            recommended_focus = (
                f"Complete Door 4 (Alex Weakness Drill) targeting {top_label}."
            )
            adaptation_summary = reason_txt
            unlocked_chapter_raw = _get_chapter_by_id(unlocked_chapter_id)
            adaptation_obj = DreamAdaptationSchema(
                action="add_alex_drill",
                week_id=target_week_id,
                target_chapter_id=unlocked_chapter_raw["chapter_id"],
                target_algorithm=unlocked_chapter_raw["algorithm"],
                targeted_weakness_code=top_code,
                targeted_weakness_label=top_label,
                total_mistakes_considered=total_cycle_mistakes,
                regenerated_round=current_regen_count,
                reason=reason_txt[:400],
            )
        else:
            if passed_mastery:
                outcome_branch = "path_a_mastery"
                if target_week_id == "week_6":
                    unlocked_chapter_id = "chapter_bst_locate"
                    recommended_focus = (
                        "Continue to Week 7 (Search Trees: External BST locate(k))."
                    )
                elif target_week_id == "week_7":
                    unlocked_chapter_id = "chapter_week8_linear_probing"
                    recommended_focus = (
                        "Continue to Week 8 (Hashing & Linear Probing tombstones)."
                    )
                else:
                    unlocked_chapter_id = "chapter_week6_min_heap"
                    recommended_focus = (
                        "Continue to the next Vault Wing or add another lecture week from your course slides."
                    )
            elif state.pushback_action == "fold_to_peer" or "sycophancy" in state.blind_spots:
                outcome_branch = "path_b_sycophancy"
                unlocked_chapter_id = retry_chapter_id
                recommended_focus = (
                    "Stand firm with your passing test when Alex pushes back with an excuse."
                )
            else:
                outcome_branch = "path_b_reinforcement"
                unlocked_chapter_id = retry_chapter_id
                recommended_focus = (
                    f"Complete Door 2 (Catch Alex's Bug) in {week_display} before moving ahead."
                )
            unlocked_chapter_raw = _get_chapter_by_id(unlocked_chapter_id)
            adaptation_summary = (
                f"Clean pass on {week_display}; ready for {unlocked_chapter_raw['title']}."
            )
            adaptation_obj = DreamAdaptationSchema(
                action="none",
                week_id=target_week_id,
                target_chapter_id=unlocked_chapter_raw["chapter_id"],
                target_algorithm=unlocked_chapter_raw["algorithm"],
                total_mistakes_considered=0,
                regenerated_round=current_regen_count,
                reason=recommended_focus[:400],
            )

        if week_entries:
            active_blind_spots = [
                BlindSpotSchema(
                    code=str(item["weakness_code"])[:64],
                    label=f"{item['label']} ({int(item.get('count', 1))}x)"[:120],
                    severity=(
                        "high"
                        if (
                            int(item.get("cycle_count", 0)) >= 2
                            or str(item.get("weakness_code")) in ("sycophancy_pushback", "concept_misconception")
                        )
                        else (
                            "resolved"
                            if (int(item.get("cycle_count", 0)) == 0 and bool(item.get("passed_mission", False)))
                            else "medium"
                        )
                    ),
                    evidence=(
                        f"{str(item.get('mission_key', 'm2')).upper()} "
                        f"({'passed mission' if item.get('passed_mission') else 'needs retry'}): "
                        f"{item.get('last_detail', '')}"
                    )[:295],
                )
                for item in week_entries[:6]
            ]
        elif passed_mastery:
            active_blind_spots = [
                BlindSpotSchema(
                    code="resolved_boundary_mastery",
                    label="Boundary & Pushback Mastery Verified",
                    severity="resolved",
                    evidence=(
                        f"Proved flaw in {current_chapter['room_name']} and held firm during "
                        "adversarial pushback."
                    ),
                )
            ]
        elif outcome_branch == "path_b_sycophancy":
            active_blind_spots = [
                BlindSpotSchema(
                    code="sycophancy",
                    label="Sycophancy Under Peer Pushback",
                    severity="high",
                    evidence=(
                        "Student proved the bug with a deterministic counterexample yet folded "
                        "to Alex's flawed excuse."
                    ),
                )
            ]
        else:
            active_blind_spots = [
                BlindSpotSchema(
                    code="weak_termination_proof",
                    label="Incomplete Termination / Invariant Defense",
                    severity="medium",
                    evidence=(
                        "Session ended before holding firm with a complete invariant or "
                        "termination explanation."
                    ),
                )
            ]

    weakness_summary = [
        (
            f"{item['week_id']} {item['mission_key']} {item['label']}: "
            f"{int(item.get('count', 1))}x total ({int(item.get('cycle_count', 0))}x active, "
            f"passed={bool(item.get('passed_mission', False))})"
        )
        for item in week_entries[:6]
    ]
    blueprint, ai_source, model_id, _ = _orchestrator().run_dream(
        learner_id=record.learner_id,
        learner_name=profile["display_name"],
        current_chapter_title=current_chapter["title"],
        outcome_branch=outcome_branch,
        unlocked_chapter_id=unlocked_chapter_raw["chapter_id"],
        unlocked_chapter_slug=unlocked_chapter_raw["slug"],
        next_chapter_title=unlocked_chapter_raw["title"],
        pruned_logs=pruned_logs,
        retained_events=retained_events,
        active_blind_spots=active_blind_spots,
        recommended_focus=recommended_focus,
        weakness_summary=weakness_summary,
        adaptation_summary=adaptation_summary,
        demo_mode=req.demo_mode,
    )

    # Guardrail: Enforce deterministic routing and pruned log integrity on Dreamer output.
    blueprint = blueprint.model_copy(
        update={
            "outcome_branch": outcome_branch,
            "unlocked_chapter_id": unlocked_chapter_raw["chapter_id"],
            "unlocked_chapter_slug": unlocked_chapter_raw["slug"],
            "next_chapter_title": unlocked_chapter_raw["title"],
            "pruned_logs": pruned_logs,
            "active_blind_spots": active_blind_spots,
        }
    )

    step_log = _append_step_log(
        record,
        event_type="DREAM_CONSOLIDATED",
        summary=(
            f"Dreamer ({outcome_branch}, action={adaptation_obj.action}) gathered {len(cross_mission_mistakes)} cross-mission mistakes, "
            f"pruned {pruned_log_count} stale logs, and unlocked {unlocked_chapter_raw['title']}."
        ),
        guardrail_enforced=True,
        details={
            "outcome_branch": outcome_branch,
            "adaptation_action": adaptation_obj.action,
            "unlocked_chapter_id": unlocked_chapter_raw["chapter_id"],
            "pruned_log_count": pruned_log_count,
            "cross_mission_mistake_count": len(cross_mission_mistakes),
        },
    )

    if outcome_branch == "path_a_mastery" and adaptation_obj.action == "none":
        state.blind_spots = [
            spot
            for spot in state.blind_spots
            if spot not in ("sycophancy", "weak_termination_proof")
        ]
    elif outcome_branch == "path_b_sycophancy":
        if "sycophancy" not in state.blind_spots:
            state.blind_spots.append("sycophancy")
    elif outcome_branch == "path_b_reinforcement":
        if "weak_termination_proof" not in state.blind_spots:
            state.blind_spots.append("weak_termination_proof")

    if not is_legacy_ch1 and adaptation_obj.action in ("add_alex_drill", "regenerate_week") and adaptation_obj.targeted_weakness_code:
        if adaptation_obj.targeted_weakness_code not in state.blind_spots:
            state.blind_spots.append(adaptation_obj.targeted_weakness_code)

    learner_profile["mastery"] = dict(state.mastery)
    learner_profile["active_blind_spots"] = list(state.blind_spots)
    unlocked = list(
        learner_profile.get("unlocked_chapters") or ["chapter_1_binary_search"]
    )
    if blueprint.unlocked_chapter_id not in unlocked:
        unlocked.append(blueprint.unlocked_chapter_id)
    learner_profile["unlocked_chapters"] = unlocked

    completed = list(learner_profile.get("completed_chapters", []))
    if state.flaw_resolved and record.chapter_id not in completed:
        completed.append(record.chapter_id)
    learner_profile["completed_chapters"] = completed

    _mark_mission_unlocked(learner_profile, "mission_4_dreamer_boss")
    if state.flaw_resolved and record.chapter_id == "chapter_1_binary_search":
        _mark_mission_completed(learner_profile, "mission_3_teach_alex")
    if not skip_mark_m3:
        _mark_week_mission_done(learner_profile, target_week_id, "m3")

    unlocked_next_week_id: Optional[str] = None
    if not is_legacy_ch1 and adaptation_obj.action == "none" and passed_mastery:
        next_wk, is_final = _next_sequential_week_id(
            learner_profile, record.learner_id, target_week_id
        )
        if next_wk:
            _unlock_week(learner_profile, next_wk)
            unlocked_next_week_id = next_wk
            learner_profile["monster_distance"] = _clamp_monster_distance(
                int(learner_profile.get("monster_distance", 65)) + 15
            )
        elif is_final:
            learner_profile["escaped_vault"] = True
            learner_profile["monster_distance"] = 100
        else:
            learner_profile["monster_distance"] = _clamp_monster_distance(
                int(learner_profile.get("monster_distance", 65)) + 15
            )

    if not record.dream_completed:
        learner_profile["sessions_completed"] = (
            int(learner_profile.get("sessions_completed", 0)) + 1
        )
        record.dream_completed = True

    STORE.save_learner_profile(learner_profile)
    STORE.save_dream_history(
        DreamHistoryItemSchema(
            dream_id=f"dream-{uuid.uuid4().hex[:10]}",
            timestamp_utc=utc_now_iso(include_microseconds=True),
            session_id=state.session_id,
            learner_id=record.learner_id,
            chapter_id=record.chapter_id,
            chapter_slug=state.chapter_slug,
            raw_log_count=raw_log_count,
            pruned_log_count=pruned_log_count,
            retained_log_count=retained_log_count,
            ai_source=ai_source,  # type: ignore[arg-type]
            model_id=model_id,
            blueprint=blueprint,
        )
    )
    _persist_session(record)
    final_week_weaknesses = _validate_weakness_entries(
        _get_week_weakness_entries(learner_profile, target_week_id)
    )

    return DreamResponse(
        session=state,
        raw_log_count=raw_log_count,
        pruned_log_count=pruned_log_count,
        retained_log_count=retained_log_count,
        blueprint=blueprint,
        unlocked_chapter=_to_public_chapter(unlocked_chapter_raw),
        cross_mission_mistakes=cross_mission_mistakes,
        weakness_logs=final_week_weaknesses,
        adaptation=adaptation_obj,
        unlocked_next_week_id=unlocked_next_week_id,
        monster_distance=int(learner_profile.get("monster_distance", 65)),
        ai_source=ai_source,  # type: ignore[arg-type]
        model_id=model_id,
        step_log=step_log,
    )


@app.get(
    "/learner/{learner_id}/progress",
    response_model=LearnerProgressResponse,
    tags=["Learner"],
)
def get_learner_progress(learner_id: str) -> LearnerProgressResponse:
    """Return cross-session Performance Monitor metrics, mastery delta, and Dreamer history."""
    profile = _resolve_profile(learner_id)
    learner_profile = _get_or_init_learner_profile(profile, persist_if_missing=False)
    initial_mastery = {k: int(v) for k, v in profile["initial_mastery"].items()}
    current_mastery = {
        k: int(v)
        for k, v in (learner_profile.get("mastery") or initial_mastery).items()
    }
    mastery_delta = {
        skill: current_mastery.get(skill, initial_val) - initial_val
        for skill, initial_val in initial_mastery.items()
    }
    outcomes = {
        str(k): int(v)
        for k, v in (
            learner_profile.get("pushback_outcomes")
            or {"hold_firm": 0, "fold_to_peer": 0, "surface_guess": 0}
        ).items()
    }
    recent_dreams = STORE.list_dream_history(profile["learner_id"], limit=10)
    raw_weakness_logs = list(learner_profile.get("weakness_logs") or [])
    raw_weakness_logs.sort(
        key=lambda item: (
            int(item.get("count", 0)),
            str(item.get("last_seen_utc", "")),
        ),
        reverse=True,
    )
    weakness_logs = _validate_weakness_entries(raw_weakness_logs)

    return LearnerProgressResponse(
        learner=_to_profile_summary(profile),
        storage_mode=STORE.storage_mode,
        current_mastery=current_mastery,
        initial_mastery=initial_mastery,
        mastery_delta=mastery_delta,
        unlocked_chapters=list(
            learner_profile.get("unlocked_chapters") or ["chapter_1_binary_search"]
        ),
        completed_chapters=list(learner_profile.get("completed_chapters") or []),
        active_blind_spots=list(learner_profile.get("active_blind_spots") or []),
        sessions_completed=int(learner_profile.get("sessions_completed", 0)),
        total_false_positives=int(learner_profile.get("total_false_positives", 0)),
        total_hints_used=int(learner_profile.get("total_hints_used", 0)),
        pushback_outcomes=outcomes,
        recent_dreams=recent_dreams,
        weakness_logs=weakness_logs,
        updated_at_utc=str(learner_profile.get("updated_at_utc") or utc_now_iso()),
    )


@app.post(
    "/learner/{learner_id}/reset",
    response_model=ResetLearnerResponse,
    tags=["Learner"],
)
def reset_learner_progress(learner_id: str) -> ResetLearnerResponse:
    """Restore a demo learner back to clean initial mastery, chapters, and empty Dream history."""
    profile = _resolve_profile(learner_id)
    canonical_id = profile["learner_id"]

    cached_ids = [
        sid for sid, rec in SESSIONS.items() if rec.learner_id == canonical_id
    ]
    for sid in cached_ids:
        SESSIONS.pop(sid, None)

    fresh_profile, cleared_dreams, cleared_mem = STORE.reset_learner_profile(
        canonical_id, dict(profile["initial_mastery"])
    )
    cleared_sessions = max(len(cached_ids), cleared_mem)

    return ResetLearnerResponse(
        learner_id=canonical_id,
        reset_applied=True,
        storage_mode=STORE.storage_mode,
        cleared_dreams=cleared_dreams,
        cleared_sessions=cleared_sessions,
        current_mastery={k: int(v) for k, v in fresh_profile["mastery"].items()},
        unlocked_chapters=list(fresh_profile["unlocked_chapters"]),
        completed_chapters=list(fresh_profile["completed_chapters"]),
        active_blind_spots=list(fresh_profile["active_blind_spots"]),
        updated_at_utc=str(fresh_profile["updated_at_utc"]),
    )


@app.post("/notes/upload", response_model=NoteUploadResponse, tags=["Notes"])
def upload_lecture_note(req: NoteUploadRequest) -> NoteUploadResponse:
    """Upload a pasted GAD lecture note to S3 (or in-memory fallback)."""
    profile = _resolve_profile(req.learner_id)
    clean_title = req.title.strip()
    clean_content = req.content.strip()
    clean_topic = req.topic.strip() if req.topic else None
    if clean_topic == "":
        clean_topic = None

    if len(clean_title) < 2:
        raise HTTPException(
            status_code=422,
            detail="title must contain at least 2 non-whitespace characters.",
        )
    if len(clean_content) < 5:
        raise HTTPException(
            status_code=422,
            detail="content must contain at least 5 non-whitespace characters.",
        )

    return STORE.save_lecture_note(
        learner_id=profile["learner_id"],
        title=clean_title,
        content=clean_content,
        topic=clean_topic,
    )


@app.get("/notes/{learner_id}", response_model=NotesListResponse, tags=["Notes"])
def list_learner_notes(learner_id: str) -> NotesListResponse:
    """List saved GAD lecture notes for a learner from S3 (or in-memory fallback)."""
    profile = _resolve_profile(learner_id)
    canonical_id = profile["learner_id"]
    notes = STORE.list_lecture_notes(canonical_id)
    return NotesListResponse(
        learner_id=canonical_id,
        storage_backend="s3" if STORE.s3_ready else "memory",
        s3_bucket=STORE.s3_bucket,
        total_notes=len(notes),
        notes=notes,
    )


@app.delete(
    "/notes/{learner_id}/{note_id}",
    response_model=NoteDeleteResponse,
    tags=["Notes"],
)
def delete_learner_note(learner_id: str, note_id: str) -> NoteDeleteResponse:
    """Delete a saved GAD lecture note from S3 (or in-memory fallback)."""
    profile = _resolve_profile(learner_id)
    clean_note_id = note_id.strip()
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", clean_note_id):
        raise HTTPException(
            status_code=422,
            detail="note_id must contain 1 to 80 alphanumeric, hyphen, or underscore characters.",
        )
    canonical_id = profile["learner_id"]
    deleted = STORE.delete_lecture_note(canonical_id, clean_note_id)
    return NoteDeleteResponse(
        learner_id=canonical_id,
        note_id=clean_note_id,
        deleted=deleted,
        storage_backend="s3" if STORE.s3_ready else "memory",
    )


@app.post("/session/chat", response_model=PeerChatResponse, tags=["Gameplay"])
def chat_with_peer(req: PeerChatRequest) -> PeerChatResponse:
    """Discuss the current mission code with AI peer Alex under strict guardrails."""
    record = _get_session_record(req.session_id)
    state = record.state
    chapter = _get_chapter_by_id(record.chapter_id)

    clean_msg = sanitize_text(req.student_message, max_length=600)
    if len(clean_msg) < 2:
        raise HTTPException(
            status_code=422,
            detail="student_message must contain at least 2 non-whitespace characters.",
        )

    peer_response, ai_source, model_id, _ = _orchestrator().run_peer_chat(
        learner_id=record.learner_id,
        chapter_title=chapter["title"],
        code_lines=list(state.code_lines),
        student_message=clean_msg,
        conviction_pct=state.conviction_pct,
        counterexample_broken=state.counterexample_broken,
        flaw_resolved=state.flaw_resolved,
        demo_mode=req.demo_mode,
    )

    step_log = _append_step_log(
        record,
        event_type="PEER_CHAT",
        summary=f"Discussed mission with Alex: {clean_msg[:120]}",
        guardrail_enforced=True,
        details={"student_message": clean_msg[:200], "conceded": peer_response.conceded},
    )
    _persist_session(record)

    return PeerChatResponse(
        session=state,
        peer_response=peer_response,
        ai_source=ai_source,  # type: ignore[arg-type]
        model_id=model_id,
        step_log=step_log,
    )


@app.get(
    "/learner/{learner_id}/roadmap",
    response_model=LearnerRoadmapResponse,
    tags=["Learner"],
)
def get_learner_roadmap(learner_id: str) -> LearnerRoadmapResponse:
    """Return weeks (Screen 1), 4-mission arc (Screen 2), and Dreamer Boss choice (Screen 5)."""
    profile = _resolve_profile(learner_id)
    canonical_id = profile["learner_id"]
    learner_profile = _get_or_init_learner_profile(profile, persist_if_missing=False)
    _ensure_mission_fields(learner_profile)

    unlocked_missions = set(
        learner_profile.get("unlocked_missions") or ["mission_1_trace"]
    )
    completed_missions = set(learner_profile.get("completed_missions") or [])
    monster_distance = int(learner_profile.get("monster_distance", 65))
    escaped_vault = bool(learner_profile.get("escaped_vault", False))

    recent_dreams = STORE.list_dream_history(canonical_id, limit=5)
    generated_records = [
        GeneratedChapterRecordSchema.model_validate(item)
        for item in STORE.list_generated_chapters(canonical_id, limit=5)
    ]

    ch1 = QUEST_PACK["chapters_by_id"]["chapter_1_binary_search"]
    boss_cid, dreamer_flaw_choice = _choose_boss_chapter_for_learner(
        learner_profile, recent_dreams, profile
    )
    boss_ch = _get_chapter_by_id(boss_cid)

    def _status_for(mission_id: str) -> str:
        if mission_id in completed_missions:
            return "completed"
        if mission_id in unlocked_missions:
            return "unlocked"
        return "locked"

    m1_status = _status_for("mission_1_trace")
    m2_status = _status_for("mission_2_patch")
    m3_status = _status_for("mission_3_teach_alex")
    m4_status = _status_for("mission_4_dreamer_boss")

    week1_missions = [
        RoadmapMissionSchema(
            mission_id="mission_1_trace",
            mission_type="trace",
            chapter_id=ch1["chapter_id"],
            slug=ch1["slug"],
            mission_number=1,
            title="Door 1: Pointer Trace Lock",
            room_name="Gate 1 · Trace Lock",
            difficulty="Step 1",
            status=m1_status,  # type: ignore[arg-type]
            locked=m1_status == "locked",
            unlock_condition="Always unlocked (Mission 1)",
            story_beat="The Glitch Hound blocks Gate 1. Trace every array pointer step to crack the lock.",
            mission_brief="Predict left, right, mid, and the branch action for every binary search step.",
            practical_example=ch1.get("practical_example"),
            flaw_focus="Pointer trace across closed intervals",
            trace_puzzle=build_trace_puzzle("mission_1_trace", "binary_search"),
        ),
        RoadmapMissionSchema(
            mission_id="mission_2_patch",
            mission_type="patch",
            chapter_id=ch1["chapter_id"],
            slug=ch1["slug"],
            mission_number=2,
            title="Door 2: Bridge Patch Repair",
            room_name="Gate 2 · Bridge Patch",
            difficulty="Step 2",
            status=m2_status,  # type: ignore[arg-type]
            locked=m2_status == "locked",
            unlock_condition="Pass Mission 1 (Trace Lock)",
            story_beat="The vault bridge collapsed. Order the code blocks and fix the loop guard to pass 3 Python checks.",
            mission_brief="Arrange the 4 code blocks and select the safe loop boundary condition.",
            practical_example=ch1.get("practical_example"),
            flaw_focus="Loop guard condition on single-element bounds",
            patch_puzzle=build_patch_puzzle("mission_2_patch", "binary_search"),
        ),
        RoadmapMissionSchema(
            mission_id="mission_3_teach_alex",
            mission_type="teach_alex",
            chapter_id=ch1["chapter_id"],
            slug=ch1["slug"],
            mission_number=3,
            title="Door 3: Teach Alex the Concept",
            room_name="Gate 3 · Concept Desk",
            difficulty="Step 3",
            status=m3_status,  # type: ignore[arg-type]
            locked=m3_status == "locked",
            unlock_condition="Pass Mission 2 (Bridge Patch)",
            story_beat="Alex misunderstands why left <= right stops cleanly. Pick the true invariant and explain why it holds.",
            mission_brief="Choose the valid concept rule and teach Alex why the edge case needs it.",
            practical_example=ch1.get("practical_example"),
            flaw_focus=str(CHAPTER_ROADMAP_META["chapter_1_binary_search"]["flaw_focus"]),
            teach_puzzle=build_teach_puzzle("mission_3_teach_alex", "binary_search"),
        ),
        RoadmapMissionSchema(
            mission_id="mission_4_dreamer_boss",
            mission_type="dreamer_boss",
            chapter_id=boss_ch["chapter_id"],
            slug=boss_ch["slug"],
            mission_number=4,
            title=f"Door 4: Correct Alex's Boss Bug ({boss_ch['room_name']})",
            room_name=boss_ch["room_name"],
            difficulty="Boss Flaw",
            status=m4_status,  # type: ignore[arg-type]
            locked=m4_status == "locked",
            unlock_condition="Clear Mission 3 (Teach Alex)",
            story_beat="Dreamer injected your weak spot into Alex's code. Pin his bug, break it in Python, and hold firm to escape.",
            mission_brief=boss_ch.get("mission_brief"),
            practical_example=boss_ch.get("practical_example"),
            flaw_focus=str(
                CHAPTER_ROADMAP_META.get(boss_cid, {}).get(
                    "flaw_focus", boss_ch["mastery_skill_key"]
                )
            ),
        ),
    ]

    completed_count = sum(1 for item in week1_missions if item.status == "completed")
    total_missions = len(week1_missions)
    completion_pct = round((completed_count / total_missions) * 100)
    week1_status = (
        "completed" if (escaped_vault or completed_count == total_missions) else "unlocked"
    )

    weeks: list[RoadmapWeekSchema] = [
        RoadmapWeekSchema(
            week_number=1,
            title="Week 1: Escape the Glitch Vault",
            subtitle="4-mission monster escape (Trace -> Patch -> Teach Alex Concept -> Dreamer Boss Code)",
            status=week1_status,  # type: ignore[arg-type]
            locked=False,
            coming_soon=False,
            missions=week1_missions,
        )
    ]

    for idx, gen in enumerate(generated_records, start=2):
        algo = gen.parsed_summary.matched_algorithm
        boss_template_id = _boss_chapter_id_for_algorithm(algo)
        boss_template = _get_chapter_by_id(boss_template_id)
        gen_missions = [
            RoadmapMissionSchema(
                mission_id=plan.mission_id,
                mission_type=plan.mission_type,
                chapter_id=gen.chapter_id,
                slug=(
                    boss_template["slug"]
                    if plan.mission_type == "dreamer_boss"
                    else gen.chapter_id
                ),
                mission_number=plan.mission_number,
                title=plan.title,
                room_name=gen.storyline.storyline_title,
                difficulty=f"Generated · {gen.week_label}",
                status="unlocked",
                locked=False,
                unlock_condition=f"Generated from {gen.parsed_summary.slides_filename}",
                story_beat=plan.story_beat,
                mission_brief=(
                    boss_template.get("mission_brief")
                    if plan.mission_type == "dreamer_boss"
                    else plan.objective
                ),
                practical_example=", ".join(gen.parsed_summary.extracted_topics[:3]),
                flaw_focus=f"Algorithm practice ({algo})",
                trace_puzzle=gen.trace_puzzle if plan.mission_type == "trace" else None,
                patch_puzzle=gen.patch_puzzle if plan.mission_type == "patch" else None,
                teach_puzzle=(
                    (gen.teach_puzzle or build_teach_puzzle("mission_3_teach_alex", algo))
                    if plan.mission_type == "teach_alex"
                    else None
                ),
            )
            for plan in gen.storyline.missions
        ]
        weeks.append(
            RoadmapWeekSchema(
                week_number=idx,
                title=gen.storyline.chapter_title[:120],
                subtitle=gen.storyline.storyline_hook[:200],
                status="unlocked",
                locked=False,
                coming_soon=False,
                missions=gen_missions,
            )
        )

    placeholder_weeks = [
        ("Week 2: Sorting & Invariants", "Upload slides or finish Week 1"),
        ("Week 3: Trees & Recursion", "Upload slides to unlock"),
    ]
    for title_txt, sub_txt in placeholder_weeks:
        if len(weeks) >= 3:
            break
        weeks.append(
            RoadmapWeekSchema(
                week_number=len(weeks) + 1,
                title=title_txt,
                subtitle=sub_txt,
                status="locked",
                locked=True,
                coming_soon=True,
                missions=[],
            )
        )

    return LearnerRoadmapResponse(
        course=QUEST_PACK["course"],
        learner=_to_profile_summary(profile),
        storage_mode=STORE.storage_mode,
        completed_count=completed_count,
        total_missions=total_missions,
        completion_pct=completion_pct,
        weeks=weeks,
        dreamer_flaw_choice=dreamer_flaw_choice,
        updated_at_utc=str(learner_profile.get("updated_at_utc") or utc_now_iso()),
        storyline_title="Escape the Glitch Vault",
        monster_name="The Off-by-One Glitch Hound",
        monster_distance=monster_distance,
        escaped_vault=escaped_vault,
        generated_chapters=generated_records,
    )


@app.post("/mission/trace", response_model=TraceMissionResponse, tags=["Missions"])
def submit_trace_mission(req: TraceMissionRequest) -> TraceMissionResponse:
    """Deterministically grade Mission 1 (Trace Lock) without calling any LLM."""
    profile = _resolve_profile(req.learner_id)
    canonical_id = profile["learner_id"]
    learner_profile = _get_or_init_learner_profile(profile, persist_if_missing=True)
    _ensure_mission_fields(learner_profile)

    chapter = _resolve_chapter_optional(req.chapter_id, learner_id=canonical_id)
    algorithm = chapter["algorithm"] if chapter else "binary_search"

    try:
        puzzle = build_trace_puzzle(
            mission_id=req.mission_id,
            algorithm=algorithm,
            arr=list(req.array) if req.array is not None else None,
            target=req.target,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    passed, correct_count, total_steps, step_results, mistakes = grade_trace_mission(
        puzzle.array, puzzle.target, req.steps, algorithm=algorithm
    )

    if passed:
        _mark_mission_completed(learner_profile, "mission_1_trace")
        _mark_mission_unlocked(learner_profile, "mission_2_patch")
        learner_profile["monster_distance"] = _clamp_monster_distance(
            int(learner_profile.get("monster_distance", 65)) + 15
        )
        next_mission_id: Optional[str] = "mission_2_patch"
        story_feedback = (
            "Door 1 opened! You traced every pointer step accurately and pushed the Glitch Hound back."
        )
    else:
        for idx, mistake in enumerate(mistakes):
            _record_mission_mistake(
                learner_profile,
                mistake,
                distance_delta=-10 if idx == 0 else 0,
            )
        next_mission_id = None
        story_feedback = (
            "The Glitch Hound lunged closer! Check the mismatched pointer step and retry Door 1."
        )

    STORE.save_learner_profile(learner_profile)
    return TraceMissionResponse(
        learner_id=canonical_id,
        mission_id=req.mission_id,
        passed=passed,
        correct_count=correct_count,
        total_steps=total_steps,
        step_results=step_results,
        mistakes_logged=mistakes,
        monster_distance=int(learner_profile["monster_distance"]),
        unlocked_missions=list(learner_profile["unlocked_missions"]),
        completed_missions=list(learner_profile["completed_missions"]),
        next_mission_id=next_mission_id,
        story_feedback=story_feedback,
    )


@app.post("/mission/patch", response_model=PatchMissionResponse, tags=["Missions"])
def submit_patch_mission(req: PatchMissionRequest) -> PatchMissionResponse:
    """Deterministically grade Mission 2 (Bridge Patch) across real Python test cases."""
    profile = _resolve_profile(req.learner_id)
    canonical_id = profile["learner_id"]
    learner_profile = _get_or_init_learner_profile(profile, persist_if_missing=True)
    _ensure_mission_fields(learner_profile)

    chapter = _resolve_chapter_optional(req.chapter_id, learner_id=canonical_id)
    algorithm = chapter["algorithm"] if chapter else "binary_search"

    passed, order_correct, condition_correct, test_results, mistakes = (
        grade_patch_mission(
            req.ordered_block_ids, req.selected_condition_id, algorithm=algorithm
        )
    )

    if passed:
        _mark_mission_completed(learner_profile, "mission_2_patch")
        _mark_mission_unlocked(learner_profile, "mission_3_teach_alex")
        learner_profile["monster_distance"] = _clamp_monster_distance(
            int(learner_profile.get("monster_distance", 65)) + 15
        )
        next_mission_id: Optional[str] = "mission_3_teach_alex"
        story_feedback = (
            "Bridge repaired! All 3 Python checks passed and Door 2 unlocked."
        )
    else:
        for idx, mistake in enumerate(mistakes):
            _record_mission_mistake(
                learner_profile,
                mistake,
                distance_delta=-10 if idx == 0 else 0,
            )
        next_mission_id = None
        story_feedback = (
            "Bridge unstable! Fix the block order and edge-case loop condition to unlock Door 2."
        )

    STORE.save_learner_profile(learner_profile)
    return PatchMissionResponse(
        learner_id=canonical_id,
        mission_id=req.mission_id,
        passed=passed,
        order_correct=order_correct,
        condition_correct=condition_correct,
        test_results=test_results,
        mistakes_logged=mistakes,
        monster_distance=int(learner_profile["monster_distance"]),
        unlocked_missions=list(learner_profile["unlocked_missions"]),
        completed_missions=list(learner_profile["completed_missions"]),
        next_mission_id=next_mission_id,
        story_feedback=story_feedback,
    )


@app.post("/mission/teach", response_model=TeachMissionResponse, tags=["Missions"])
def submit_teach_mission(req: TeachMissionRequest) -> TeachMissionResponse:
    """Grade Mission 3 (Teach Alex the Concept) and prepare Dreamer's Mission 4 Boss flaw."""
    clean_explanation = req.student_explanation.strip()
    if len(clean_explanation) < 5:
        raise HTTPException(
            status_code=422,
            detail="student_explanation must contain at least 5 non-whitespace characters.",
        )

    profile = _resolve_profile(req.learner_id)
    canonical_id = profile["learner_id"]
    learner_profile = _get_or_init_learner_profile(profile, persist_if_missing=True)
    _ensure_mission_fields(learner_profile)

    if req.week_id:
        try:
            target_week_id = validate_safe_id(req.week_id, "week_id")
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
    else:
        target_week_id = _week_id_for_chapter(req.chapter_id)

    if (
        target_week_id.startswith("week_")
        and target_week_id not in ("week_1", "week_2", "week_3")
    ):
        unlocked_weeks = set(learner_profile.get("unlocked_weeks") or ["week_6"])
        if target_week_id not in unlocked_weeks:
            raise HTTPException(
                status_code=403,
                detail="This Vault Wing is still locked. Clear the previous week first.",
            )
        if target_week_id in ("week_6", "week_7", "week_8") or req.week_id is not None:
            done_for_week = set(
                (learner_profile.get("week_progress") or {}).get(target_week_id) or []
            )
            if "m2" not in done_for_week:
                raise HTTPException(
                    status_code=403,
                    detail="Clear Door 2 (Catch Alex's Bug) before opening Door 3.",
                )

    custom_teach = None
    if req.chapter_id.startswith("gen-"):
        for gen_raw in STORE.list_generated_chapters(canonical_id, limit=20):
            if gen_raw.get("chapter_id") == req.chapter_id.strip():
                gen_rec = GeneratedChapterRecordSchema.model_validate(gen_raw)
                custom_teach = gen_rec.custom_teach
                break

    chapter = _resolve_chapter_optional(req.chapter_id, learner_id=canonical_id)
    algorithm = chapter["algorithm"] if chapter else "binary_search"
    puzzle = build_teach_puzzle(mission_id=req.mission_id, algorithm=algorithm)
    concept_title = custom_teach.concept_title if custom_teach else puzzle.concept_title
    alex_question = custom_teach.alex_question if custom_teach else puzzle.alex_question

    (
        passed,
        option_correct,
        explanation_clear,
        matched_concepts,
        mistakes,
        peer_response,
        ai_source,
        model_id,
        _,
    ) = _orchestrator().run_teach(
        learner_id=canonical_id,
        concept_title=concept_title,
        alex_question=alex_question,
        algorithm=algorithm,
        selected_option_id=req.selected_option_id,
        student_explanation=clean_explanation,
        custom_teach=custom_teach,
        demo_mode=req.demo_mode,
    )

    flaw_choice: Optional[DreamerFlawChoiceSchema] = None
    mistake_count = int(
        ((learner_profile.get("mission_mistake_counts") or {}).get(target_week_id) or {}).get("m3", 0)
    )
    solution_revealed = False
    solution_summary: Optional[str] = None

    if passed:
        _mark_mission_completed(learner_profile, "mission_3_teach_alex")
        _mark_mission_unlocked(learner_profile, "mission_4_dreamer_boss")
        _mark_week_mission_done(learner_profile, target_week_id, "m3")
        _clear_mission_auto_solved(learner_profile, target_week_id, "m3")
        _reset_mission_mistake(learner_profile, target_week_id, "m3")
        mistake_count = 0
        learner_profile["monster_distance"] = _clamp_monster_distance(
            int(learner_profile.get("monster_distance", 65)) + 12
        )
        recent_dreams = STORE.list_dream_history(canonical_id, limit=5)
        boss_cid, flaw_choice = _choose_boss_chapter_for_learner(
            learner_profile, recent_dreams, profile
        )
        learner_profile["boss_chapter_id"] = boss_cid
        next_mission_id: Optional[str] = "mission_4_dreamer_boss"
        story_feedback = (
            f"Door 3 unlocked! You taught Alex cleanly. Dreamer loaded Alex's Mission 4 Boss: {flaw_choice.next_chapter_title}."
        )
    else:
        source_opts = custom_teach.options if custom_teach else puzzle.options
        chosen_opt = next((o for o in source_opts if o.option_id == req.selected_option_id), None)
        chosen_label = chosen_opt.label if chosen_opt else req.selected_option_id
        if not option_correct:
            _record_weakness_mistake(
                learner_profile,
                week_id=target_week_id,
                mission_key="m3",
                weakness_code="concept_misconception",
                detail=f"Picked rule '{chosen_label[:120]}' on {concept_title}.",
            )
        if not explanation_clear:
            _record_weakness_mistake(
                learner_profile,
                week_id=target_week_id,
                mission_key="m3",
                weakness_code="incomplete_explanation",
                detail=f"Explanation missed key reasoning for {concept_title}.",
            )
        for mistake in mistakes:
            _record_mission_mistake(
                learner_profile,
                mistake,
                distance_delta=0,
            )
        _adjust_monster_distance(learner_profile, -10, fallback_week_id=target_week_id)
        mistake_count = _increment_mission_mistake(learner_profile, target_week_id, "m3")
        if mistake_count >= 3:
            solution_revealed = True
            solution_summary = _build_teach_solution_summary(algorithm, custom_teach=custom_teach)
            _mark_mission_auto_solved(learner_profile, target_week_id, "m3")
            _reset_mission_mistake(learner_profile, target_week_id, "m3")
            recent_dreams = STORE.list_dream_history(canonical_id, limit=5)
            boss_cid, flaw_choice = _choose_boss_chapter_for_learner(
                learner_profile, recent_dreams, profile
            )
            learner_profile["boss_chapter_id"] = boss_cid
            next_mission_id = "mission_4_dreamer_boss"
            story_feedback = (
                f"Solution revealed after 3 tries. Good luck next time! {solution_summary}"
            )
            peer_response = peer_response.model_copy(
                update={
                    "message": f"After 3 tries, here is the core rule:\n{solution_summary}",
                    "follow_up_prompt": "Good luck next time! Run Dreamer Study Plan now.",
                }
            )
        else:
            next_mission_id = None
            story_feedback = (
                "The Glitch Hound moved closer! Pick the rule that holds on edge cases and explain why it works."
            )

    STORE.save_learner_profile(learner_profile)
    return TeachMissionResponse(
        learner_id=canonical_id,
        mission_id=req.mission_id,
        passed=passed,
        option_correct=option_correct,
        explanation_clear=explanation_clear,
        matched_concepts=matched_concepts,
        mistakes_logged=mistakes,
        monster_distance=int(learner_profile["monster_distance"]),
        monster_caught=bool(learner_profile.get("monster_caught", False)),
        mistake_count=mistake_count,
        solution_revealed=solution_revealed,
        solution_summary=solution_summary,
        unlocked_missions=list(learner_profile["unlocked_missions"]),
        completed_missions=list(learner_profile["completed_missions"]),
        next_mission_id=next_mission_id,
        dreamer_flaw_choice=flaw_choice,
        peer_response=peer_response,
        ai_source=ai_source,  # type: ignore[arg-type]
        model_id=model_id,
        story_feedback=story_feedback,
    )


def _clean_slide_title(filename: str) -> str:
    """Turn an uploaded slide filename into a short readable fallback title."""
    stem = Path(filename or "Lecture").stem
    stem = re.sub(r"^AttachmentUnit_[\dT-]+_", "", stem)
    stem = stem.replace("_", " ").strip()
    return stem[:64] or "Course Slides"


@app.post(
    "/chapters/generate",
    response_model=GeneratedChapterRecordSchema,
    tags=["Content"],
)
def generate_chapter_from_uploads(
    slides_file: UploadFile = File(...),
    exercise_file: Optional[UploadFile] = File(default=None),
    learner_id: str = Form(default="student_a"),
    week_label: str = Form(default="Week 9"),
    theme: str = Form(default=""),
    demo_mode: bool = Form(default=False),
) -> GeneratedChapterRecordSchema:
    """Parse uploaded PDF/TXT slides and exercise sheet, then build custom missions."""
    profile = _resolve_profile(learner_id)
    canonical_id = profile["learner_id"]
    clean_week = week_label.strip() or "Week 9"
    raw_theme = theme.strip()

    slides_bytes = slides_file.file.read(MAX_UPLOAD_BYTES + 1)
    if len(slides_bytes) > MAX_UPLOAD_BYTES:
        raise HTTPException(
            status_code=413,
            detail=f"slides_file exceeds {MAX_UPLOAD_BYTES // (1024 * 1024)} MB limit.",
        )
    try:
        slides_doc = extract_document_text(
            slides_file.filename or "slides.txt", slides_bytes
        )
    except Exception as exc:
        raise HTTPException(
            status_code=422, detail=f"Invalid slides_file: {exc}"
        ) from exc

    sheet_doc = None
    if exercise_file is not None and (exercise_file.filename or "").strip():
        sheet_bytes = exercise_file.file.read(MAX_UPLOAD_BYTES + 1)
        if len(sheet_bytes) > MAX_UPLOAD_BYTES:
            raise HTTPException(
                status_code=413,
                detail=f"exercise_file exceeds {MAX_UPLOAD_BYTES // (1024 * 1024)} MB limit.",
            )
        if sheet_bytes:
            try:
                sheet_doc = extract_document_text(
                    exercise_file.filename or "exercises.txt", sheet_bytes
                )
            except Exception as exc:
                raise HTTPException(
                    status_code=422, detail=f"Invalid exercise_file: {exc}"
                ) from exc

    signals = extract_course_signals(
        slides_doc.text,
        sheet_doc.text if sheet_doc else "",
        slide_count=slides_doc.page_count,
    )
    saved_note = STORE.save_lecture_note(
        learner_id=canonical_id,
        title=f"{clean_week}: {_clean_slide_title(slides_doc.filename)}"[:160],
        topic=", ".join(signals.topics[:2])[:80] or _clean_slide_title(slides_doc.filename),
        content=(
            slides_doc.text[:15000]
            + (f"\n\n--- EXERCISE SHEET ---\n{sheet_doc.text[:4000]}" if sheet_doc else "")
        )[:20000],
    )

    should_build_custom = (not demo_mode) or (not signals.has_algorithm_match)
    custom_puzzles = None
    if should_build_custom:
        custom_puzzles, puzzle_source, puzzle_model = BEDROCK_CLIENT.generate_custom_week_puzzles(
            week_label=clean_week,
            requested_theme=raw_theme,
            filename=slides_doc.filename,
            topics=signals.topics,
            headings=slides_doc.headings,
            exercise_prompts=signals.exercise_prompts,
            slide_excerpt=(
                slides_doc.text[:4000]
                + (f"\n\n{sheet_doc.text[:800]}" if sheet_doc else "")
            ),
            demo_mode=demo_mode,
        )

    clean_theme = (
        raw_theme
        or (custom_puzzles.topic_title if custom_puzzles else "")
        or (signals.topics[0] if signals.topics else "")
        or _clean_slide_title(slides_doc.filename)
    )[:120]

    storyline, ai_source, model_id = BEDROCK_CLIENT.generate_storyline_chapter(
        week_label=clean_week,
        theme=clean_theme,
        topics=signals.topics,
        exercise_prompts=signals.exercise_prompts,
        matched_algorithm=signals.matched_algorithm,
        demo_mode=demo_mode or (custom_puzzles is not None),
    )
    if custom_puzzles is not None:
        storyline = storyline.model_copy(
            update={
                "chapter_title": f"{clean_week}: {clean_theme}"[:140],
                "storyline_title": clean_theme[:140],
                "storyline_hook": custom_puzzles.week_summary[:400],
            }
        )
        ai_source = puzzle_source
        model_id = puzzle_model

    trace_puzzle = build_trace_puzzle(
        mission_id="mission_1_trace", algorithm=signals.matched_algorithm
    )
    patch_puzzle = build_patch_puzzle(
        mission_id="mission_2_patch", algorithm=signals.matched_algorithm
    )
    teach_puzzle = (
        TeachPuzzleSchema(
            mission_id="mission_3_teach_alex",
            algorithm=signals.matched_algorithm,
            concept_title=custom_puzzles.teach.concept_title,
            alex_question=custom_puzzles.teach.alex_question,
            alex_misconception=custom_puzzles.teach.alex_misconception,
            options=custom_puzzles.teach.options,
            explanation_prompt=custom_puzzles.teach.explanation_prompt,
            min_explanation_chars=15,
        )
        if custom_puzzles is not None
        else build_teach_puzzle(
            mission_id="mission_3_teach_alex", algorithm=signals.matched_algorithm
        )
    )

    learner_profile = _get_or_init_learner_profile(profile, persist_if_missing=True)
    existing_weeks, _ = _build_simple_weeks(learner_profile, canonical_id)
    max_existing_num = max((w.week_number for w in existing_weeks), default=8)
    new_week_num = _parse_week_number(clean_week, fallback=max_existing_num + 1)
    used_images = {w.story_image for w in existing_weeks if w.story_image} | {
        v[0] for v in CORE_WEEK_STORY_IMAGES.values()
    }
    new_chapter_id = f"gen-{uuid.uuid4().hex[:10]}"
    story_image, story_image_alt, wing_place = _assign_unique_story_art(
        used_images,
        chapter_id=new_chapter_id,
        week_label=clean_week,
        week_num=new_week_num,
        topic=clean_theme,
        title=storyline.chapter_title,
        topics=signals.topics,
    )
    short_summary = _three_word_summary_for_topic(clean_theme, signals.matched_algorithm)

    record = GeneratedChapterRecordSchema(
        chapter_id=new_chapter_id,
        learner_id=canonical_id,
        week_label=clean_week[:64],
        week_number=new_week_num,
        theme=clean_theme[:120],
        story_image=story_image,
        story_image_alt=story_image_alt[:200],
        wing_name=wing_place[:80],
        short_summary=short_summary[:80],
        created_at_utc=utc_now_iso(include_microseconds=True),
        storage_backend=saved_note.storage_backend,
        s3_key=saved_note.s3_key,
        ai_source=ai_source,  # type: ignore[arg-type]
        model_id=model_id,
        parsed_summary=ParsedDocumentSummarySchema(
            slides_filename=slides_doc.filename[:160],
            exercise_filename=sheet_doc.filename[:160] if sheet_doc else None,
            slide_count=signals.slide_count,
            total_words=max(1, signals.total_words),
            extracted_topics=signals.topics,
            extracted_code_snippets=signals.code_snippets,
            extracted_exercises=signals.exercise_prompts,
            matched_algorithm=signals.matched_algorithm,
        ),
        storyline=storyline,
        trace_puzzle=trace_puzzle,
        patch_puzzle=patch_puzzle,
        teach_puzzle=teach_puzzle,
        custom_warmup=custom_puzzles.warmup if custom_puzzles else None,
        custom_teach=custom_puzzles.teach if custom_puzzles else None,
    )
    STORE.save_generated_chapter(canonical_id, record.model_dump())

    accessible_nums = [w.week_number for w in existing_weeks if not w.locked]
    locked_nums = [w.week_number for w in existing_weeks if w.locked]
    max_accessible = max(accessible_nums) if accessible_nums else 6
    is_before_accessible = new_week_num < max_accessible
    has_locked_at_or_before = any(n <= new_week_num for n in locked_nums)
    if is_before_accessible and not has_locked_at_or_before:
        _unlock_week(learner_profile, f"week_{record.chapter_id}")
    else:
        learner_profile["escaped_vault"] = False

    STORE.save_learner_profile(learner_profile)
    _orchestrator().record_trace(
        learner_id=canonical_id,
        action="generate_exercise",
        plan=f"Plan: parse {slides_doc.filename[:48]} -> extract topics -> build missions.",
        tool_used="generate_exercise + llm" if custom_puzzles else "generate_exercise",
        guardrail_triggered=False,
        outcome=f"Built '{clean_week}: {clean_theme[:40]}' ({signals.matched_algorithm}).",
        step_count=3,
    )
    return record


@app.get(
    "/chapters/generated/{learner_id}",
    response_model=GeneratedChaptersListResponse,
    tags=["Content"],
)
def list_generated_chapters(learner_id: str) -> GeneratedChaptersListResponse:
    """List storyline chapters generated from uploaded lecture files."""
    profile = _resolve_profile(learner_id)
    canonical_id = profile["learner_id"]
    items = [
        GeneratedChapterRecordSchema.model_validate(item)
        for item in STORE.list_generated_chapters(canonical_id, limit=20)
    ]
    return GeneratedChaptersListResponse(
        learner_id=canonical_id,
        total_chapters=len(items),
        chapters=items,
    )


def _warmup_snippet_for_algorithm(
    algorithm: str,
) -> tuple[str, list[str], list[Any], list[str]]:
    """Return short 5-7 line code snippet, rule options, and tests for Mission 1 Warmup."""
    spec = _patch_spec(algorithm)
    if algorithm == "min_heap_sift_up":
        code_lines = [
            "i = len(arr) - 1",
            "# <-- PICK SIFT-UP LOOP GUARD BELOW",
            "    parent = (i - 1) // 2",
            "    if arr[i] >= arr[parent]: break",
            "    arr[i], arr[parent] = arr[parent], arr[i]; i = parent",
        ]
    elif algorithm == "min_heap_leaf_bound":
        code_lines = [
            "left = 2 * i + 1; right = 2 * i + 2",
            "# <-- PICK LEAF-STOP GUARD BELOW",
            "smallest = left if arr[left] < arr[i] else i",
            "if right < n and arr[right] < arr[smallest]: smallest = right",
            "if smallest != i: swap(arr, i, smallest)",
        ]
    elif algorithm == "bst_locate_leaf":
        code_lines = [
            "left, right = 0, len(arr) - 1",
            "while left < right:",
            "    mid = (left + right) // 2",
            "    if arr[mid] >= target: right = mid",
            "    else: left = mid + 1",
            "# <-- PICK FINAL LEAF RETURN CHECK BELOW",
        ]
    elif algorithm == "bst_locate_split":
        code_lines = [
            "left, right = 0, len(arr) - 1",
            "while left < right:",
            "    mid = (left + right) // 2",
            "    if arr[mid] >= target:",
            "        # <-- PICK LEFT-RANGE UPDATE BELOW",
            "    else: left = mid + 1",
            "return arr[left] if arr[left] >= target else -1",
        ]
    elif algorithm == "hash_linear_probing_wrap":
        code_lines = [
            "m = len(arr); idx = target % m; steps = 0",
            "while steps < m:",
            "    if arr[idx] == target: return idx",
            "    if arr[idx] == -1: return -1",
            "    steps += 1",
            "    # <-- PICK CIRCULAR PROBE UPDATE BELOW",
        ]
    elif algorithm == "hash_linear_probing_steps":
        code_lines = [
            "m = len(arr); idx = target % m",
            "# <-- PICK PROBE LOOP BOUND BELOW",
            "    if arr[idx] == target: return idx",
            "    if arr[idx] == -1: return -1",
            "    idx = (idx + 1) % m",
        ]
    elif algorithm == "min_heap_sift_down":
        code_lines = [
            "left = 2 * i + 1; right = 2 * i + 2",
            "smallest = left if arr[left] < arr[i] else i",
            "# <-- PICK RIGHT-CHILD CHECK BELOW",
            "    smallest = right",
            "if smallest != i: swap(arr, i, smallest)",
        ]
    elif algorithm == "hash_linear_probing":
        code_lines = [
            "idx = target % len(arr)",
            "for _ in range(len(arr)):",
            "    if arr[idx] == target: return idx",
            "    # <-- PICK STOP CHECK BELOW (-1=empty, -2=deleted)",
            "    idx = (idx + 1) % len(arr)",
        ]
    elif algorithm == "insertion_sort":
        code_lines = [
            "for i in range(1, len(arr)):",
            "    key = arr[i]",
            "    j = i - 1",
            "    # <-- PICK LOOP GUARD BELOW",
            "        arr[j + 1] = arr[j]",
            "        j -= 1",
            "    arr[j + 1] = key",
        ]
    elif algorithm == "binary_search_first_occurrence":
        code_lines = [
            "left, right, ans = 0, len(arr) - 1, -1",
            "while left <= right:",
            "    mid = (left + right) // 2",
            "    if arr[mid] == target:",
            "        # <-- PICK MATCH ACTION BELOW",
            "    elif arr[mid] < target: left = mid + 1",
            "    else: right = mid - 1",
            "return ans",
        ]
    elif algorithm == "bst_locate":
        code_lines = [
            "left, right = 0, len(arr) - 1",
            "while left < right:",
            "    mid = (left + right) // 2",
            "    # <-- PICK SUBTREE RULE BELOW",
            "        right = mid",
            "    else: left = mid + 1",
            "return arr[left] if arr[left] >= target else -1",
        ]
    else:
        code_lines = [
            "left, right = 0, len(arr) - 1",
            "# <-- PICK LOOP GUARD BELOW",
            "    mid = (left + right) // 2",
            "    if arr[mid] == target: return mid",
            "    elif arr[mid] < target: left = mid + 1",
            "    else: right = mid - 1",
            "return -1",
        ]
    return (
        spec["prompt"],
        code_lines,
        list(spec["conditions"]),
        [item[0] for item in spec["tests"]],
    )


_TEACH_SAMPLES: dict[str, str] = {
    "min_heap_sift_down": (
        "During siftDown, both children can be smaller than the parent. Comparing "
        "arr[right] < arr[smallest] moves the minimum child to parent index i so the min-heap invariant holds."
    ),
    "min_heap_sift_up": (
        "Using while i > 0 lets nodes at child index 1 or 2 compare against root index 0 "
        "so the minimum element reaches the root under the min-heap invariant."
    ),
    "min_heap_leaf_bound": (
        "Breaking only on left >= n lets a valid single left child at index n - 1 compare "
        "with its parent so smaller leaves swap cleanly under the heap invariant."
    ),
    "bst_locate": (
        "By k1 <= k < k2 left invariant, exact splitter keys stay in the left subtree "
        "so locate hits the minimal leaf."
    ),
    "bst_locate_leaf": (
        "External BST locate returns the smallest stored leaf >= target, so arr[left] >= target "
        "includes exact matches instead of returning -1."
    ),
    "bst_locate_split": (
        "When arr[mid] >= target, mid itself may be the smallest candidate answer, so setting "
        "right = mid keeps it in range instead of skipping it."
    ),
    "hash_linear_probing": (
        "A deleted tombstone -2 may sit before collided keys later in the probe chain, "
        "so find(k) must skip -2 and stop only at empty slot -1."
    ),
    "hash_linear_probing_wrap": (
        "A collision probe reaching slot m - 1 must wrap circularly with (idx + 1) % m "
        "to slot 0 instead of missing keys at the front."
    ),
    "hash_linear_probing_steps": (
        "Linear probing must check all m slots with range(m) so keys after tombstones or "
        "collisions on the final slot are not missed."
    ),
    "insertion_sort": (
        "When j >= 0 we compare index 0 so the smallest key shifts to arr[0] before j = -1 stops."
    ),
    "binary_search_first_occurrence": (
        "Saving ans = mid and setting right = mid - 1 keeps our match while checking left for earlier duplicates."
    ),
    "binary_search": (
        "When left == right one single element remains to check, and mid + 1 or mid - 1 shrinks bounds so it stops cleanly."
    ),
}


def _build_simple_weeks(
    learner_profile: dict[str, Any], canonical_id: str
) -> tuple[list[SimpleWeekSchema], str]:
    """Build all playable study weeks (Weeks 6, 7, 8 + uploaded custom weeks) with 3 or 4 missions."""
    _ensure_mission_fields(learner_profile)
    week_progress: dict[str, list[str]] = dict(
        learner_profile.get("week_progress") or {}
    )
    week_adaptations: dict[str, dict[str, Any]] = dict(
        learner_profile.get("week_adaptations") or {}
    )
    unlocked_weeks = set(learner_profile.get("unlocked_weeks") or ["week_6"])

    def _make_missions(
        week_id: str,
        chapter_id: str,
        algorithm: str,
        week_locked: bool = False,
        week_unlock_hint: Optional[str] = None,
        custom_warmup: bool = False,
        weakness_focus_label: Optional[str] = None,
        drill_focus_label: Optional[str] = None,
        weakness_evidence: Optional[str] = None,
        drill_chapter_id: Optional[str] = None,
        drill_algorithm: Optional[str] = None,
        topic_label: str = "Course Slides",
    ) -> list[SimpleMissionSchema]:
        done_keys = set(week_progress.get(week_id) or [])
        auto_keys = set((learner_profile.get("week_auto_solved") or {}).get(week_id) or [])
        wk_mistake_counts = dict(
            (learner_profile.get("mission_mistake_counts") or {}).get(week_id) or {}
        )
        focus_suffix = " (Weakness Focus)" if weakness_focus_label else ""
        story = WEEK_STORYLINE_META.get(
            week_id,
            {
                "m1_quest": f"Door 1 · Seal the {topic_label} Rule",
                "m1_beat": f"Verify the core rule for {topic_label} to open the bridge.",
                "m2_quest": f"Door 2 · Debug Alex's {topic_label} Code",
                "m2_beat": "Pin the buggy line, break it in Python, and defend the fix.",
                "m3_quest": f"Door 3 · Master {topic_label} & Plan",
                "m3_beat": "Teach Alex the invariant and run Dreamer consolidation.",
                "m4_quest": f"Door 4 · Hound Ambush: {topic_label} Drill",
                "m4_beat": "Alex repeats your logged mistake. Catch and fix it to advance.",
            },
        )
        m1_locked = week_locked
        m2_locked = week_locked or ("m1" not in done_keys)
        m3_locked = week_locked or ("m2" not in done_keys)
        m1_hint = week_unlock_hint if week_locked else None
        m2_hint = (
            week_unlock_hint
            if week_locked
            else ("Complete Door 1 (Warmup Check) to unlock Door 2." if m2_locked else None)
        )
        m3_hint = (
            week_unlock_hint
            if week_locked
            else ("Clear Door 2 (Catch Alex's Bug) to unlock Door 3." if m3_locked else None)
        )

        missions = [
            SimpleMissionSchema(
                mission_number=1,
                mission_key="m1",
                kind="warmup",
                title=f"1. Warmup Check{focus_suffix}"[:120],
                summary=(
                    f"Targets {weakness_focus_label}{f' ({weakness_evidence})' if weakness_evidence else ''}: pick the safe rule and pass 3 Python checks."
                    if weakness_focus_label
                    else (
                        "Pick the safe core rule and verify 3 quick checks."
                        if custom_warmup
                        else "Pick the safe loop rule and verify 3 small Python tests."
                    )
                )[:240],
                tool_label="Rule Checks" if custom_warmup else "Python Tests",
                completed="m1" in done_keys,
                auto_solved="m1" in auto_keys,
                mistake_count=int(wk_mistake_counts.get("m1", 0)),
                locked=m1_locked,
                unlock_hint=m1_hint,
                quest_title=story["m1_quest"],
                story_beat=story["m1_beat"],
                chapter_id=chapter_id,
                algorithm=algorithm,
            ),
            SimpleMissionSchema(
                mission_number=2,
                mission_key="m2",
                kind="bug_hunt",
                title=f"2. Catch Alex's Bug{focus_suffix}"[:120],
                summary=(
                    f"Targets {weakness_focus_label}{f' ({weakness_evidence})' if weakness_evidence else ''}: pin Alex's bug, break it in Python, and hold firm."
                    if weakness_focus_label
                    else "Pin the buggy line, prove a failure in Python, and hold firm."
                )[:240],
                tool_label="AI Peer + Verifier",
                completed="m2" in done_keys,
                auto_solved="m2" in auto_keys,
                mistake_count=int(wk_mistake_counts.get("m2", 0)),
                locked=m2_locked,
                unlock_hint=m2_hint,
                quest_title=story["m2_quest"],
                story_beat=story["m2_beat"],
                chapter_id=chapter_id,
                algorithm=algorithm,
            ),
            SimpleMissionSchema(
                mission_number=3,
                mission_key="m3",
                kind="teach_dream",
                title=f"3. Teach & Next Plan{focus_suffix}"[:120],
                summary=(
                    f"Explain {weakness_focus_label} to Alex and update your Dreamer study plan."
                    if weakness_focus_label
                    else "Explain the core rule to Alex and update your Dreamer study plan."
                )[:240],
                tool_label="Notes + Dreamer",
                completed="m3" in done_keys,
                auto_solved="m3" in auto_keys,
                mistake_count=int(wk_mistake_counts.get("m3", 0)),
                locked=m3_locked,
                unlock_hint=m3_hint,
                quest_title=story["m3_quest"],
                story_beat=story["m3_beat"],
                chapter_id=chapter_id,
                algorithm=algorithm,
            ),
        ]
        if drill_chapter_id and drill_algorithm:
            drill_ch = _get_chapter_by_id(drill_chapter_id)
            drill_focus = drill_focus_label or weakness_focus_label or "logged weakness"
            drill_detail = f" ({weakness_evidence})" if weakness_evidence else ""
            missions.append(
                SimpleMissionSchema(
                    mission_number=4,
                    mission_key="m4_drill",
                    kind="weakness_drill",
                    title=f"4. Weakness Drill: {drill_ch['room_name']}"[:120],
                    summary=(
                        f"Targets {drill_focus}{drill_detail}. Pin Alex's bug, prove it in Python, and hold firm."
                    )[:240],
                    tool_label="Weakness Drill",
                    completed="m4_drill" in done_keys,
                    auto_solved="m4_drill" in auto_keys,
                    mistake_count=int(wk_mistake_counts.get("m4_drill", 0)),
                    locked=week_locked,
                    unlock_hint=week_unlock_hint if week_locked else None,
                    quest_title=story["m4_quest"],
                    story_beat=story["m4_beat"],
                    chapter_id=drill_chapter_id,
                    algorithm=drill_algorithm,
                )
            )
        return missions

    def _assemble_week(
        *,
        wk_id: str,
        wk_num: int,
        wing_idx: int,
        prev_wk_num: Optional[int],
        title: str,
        topic: str,
        summary: str,
        algo: str,
        ch_id: str,
        is_custom: bool,
        is_custom_warmup: bool,
        w_prompt: str,
        w_lines: list[str],
        w_opts: list[PatchConditionOptionSchema],
        w_tests: list[str],
        t_puzzle: TeachPuzzleSchema,
        demo_opt_id: str,
        demo_sample: str,
        story_image_val: str,
        story_image_alt_val: str,
        wing_place: str,
    ) -> SimpleWeekSchema:
        adapt = dict(week_adaptations.get(wk_id) or {})
        raw_mode = adapt.get("mode")
        adapt_mode: str = (
            raw_mode if raw_mode in ("add_alex_drill", "regenerate_week") else "none"
        )
        regen_count = int(adapt.get("regeneration_count", 0))
        focus_label = adapt.get("targeted_weakness_label")
        focus_evidence = adapt.get("targeted_weakness_evidence")
        mistakes_considered = int(adapt.get("total_mistakes_considered", 0))

        effective_ch_id = ch_id
        effective_algo = algo
        effective_custom_warmup = is_custom_warmup
        effective_topic = topic
        effective_summary = summary
        effective_w_prompt = w_prompt
        effective_w_lines = w_lines
        effective_w_opts = w_opts
        effective_w_tests = w_tests
        effective_t_puzzle = t_puzzle
        effective_demo_opt = demo_opt_id
        effective_demo_sample = demo_sample

        if adapt.get("regen_chapter_id") and adapt.get("regen_algorithm"):
            effective_ch_id = str(adapt["regen_chapter_id"])
            effective_algo = str(adapt["regen_algorithm"])
            effective_custom_warmup = False
            effective_w_prompt, effective_w_lines, effective_w_opts, effective_w_tests = (
                _warmup_snippet_for_algorithm(effective_algo)
            )
            effective_t_puzzle = build_teach_puzzle("mission_3_teach_alex", effective_algo)
            t_spec = _teach_spec(effective_algo)
            effective_demo_opt = str(t_spec["correct_option"])
            effective_demo_sample = _TEACH_SAMPLES.get(
                effective_algo, _TEACH_SAMPLES["binary_search"]
            )
            effective_topic = f"{topic[:58]} · Round {regen_count + 1}"[:80]
            effective_summary = _THREE_WORD_SUMMARIES.get(effective_algo, "Fix edge bugs")

        drill_ch_id: Optional[str] = None
        drill_algo: Optional[str] = None
        weakness_focus_note: Optional[str] = None

        if adapt_mode == "add_alex_drill" and adapt.get("drill_chapter_id") and adapt.get("drill_algorithm"):
            drill_ch_id = str(adapt["drill_chapter_id"])
            drill_algo = str(adapt["drill_algorithm"])
            weakness_focus_note = (
                f"Door 4 targets {focus_label or 'this skill'} after "
                f"{_plural(mistakes_considered, 'mistake')}."
            )
        elif adapt_mode == "regenerate_week":
            weakness_focus_note = (
                f"Round {regen_count + 1} focuses on {focus_label or 'your logged weaknesses'} "
                f"after {_plural(mistakes_considered, 'mistake')}."
            )

        pending_regen = bool(adapt.get("pending_regeneration", False))
        if pending_regen and adapt.get("reason"):
            weakness_focus_note = str(adapt["reason"])

        week_locked = wk_id not in unlocked_weeks
        story_meta = WEEK_STORYLINE_META.get(wk_id)
        prev_label = f"Week {prev_wk_num}" if prev_wk_num is not None else "the previous wing"
        this_label = f"Week {wk_num}"
        week_unlock_hint = (
            f"Complete {prev_label} to unlock {this_label}."
            if week_locked
            else None
        )
        vault_wing = f"Vault Wing {wing_idx} · {wing_place}"
        story_quest = (
            story_meta["story_quest"]
            if story_meta
            else f"The Glitch Hound stalks the {wing_place}. Master {topic} across 3 vault doors to outrun it."
        )

        missions = _make_missions(
            wk_id,
            effective_ch_id,
            effective_algo,
            week_locked=week_locked,
            week_unlock_hint=week_unlock_hint,
            custom_warmup=effective_custom_warmup,
            weakness_focus_label=str(focus_label) if (focus_label and adapt.get("regen_chapter_id")) else None,
            drill_focus_label=str(focus_label) if focus_label else None,
            weakness_evidence=str(focus_evidence) if focus_evidence else None,
            drill_chapter_id=drill_ch_id,
            drill_algorithm=drill_algo,
            topic_label=effective_topic,
        )
        week_weaknesses = _validate_weakness_entries(
            _get_week_weakness_entries(learner_profile, wk_id)
        )
        return SimpleWeekSchema(
            week_id=wk_id,
            week_number=wk_num,
            title=title,
            topic=effective_topic,
            summary=effective_summary,
            algorithm=effective_algo,
            chapter_id=effective_ch_id,
            completed_count=sum(1 for m in missions if m.completed),
            total_missions=len(missions),
            locked=week_locked,
            unlock_hint=week_unlock_hint,
            story_quest=story_quest,
            vault_wing=vault_wing,
            story_image=story_image_val,
            story_image_alt=story_image_alt_val,
            is_custom=is_custom,
            is_custom_warmup=effective_custom_warmup,
            regeneration_count=regen_count,
            pending_regeneration=pending_regen,
            adaptation_mode=adapt_mode,  # type: ignore[arg-type]
            weakness_focus_note=weakness_focus_note,
            week_weaknesses=week_weaknesses,
            demo_teach_option_id=effective_demo_opt,
            demo_teach_sample=effective_demo_sample,
            missions=missions,
            warmup_prompt=effective_w_prompt,
            warmup_code_lines=effective_w_lines,
            warmup_options=effective_w_opts,
            warmup_tests=effective_w_tests,
            teach_puzzle=effective_t_puzzle,
        )

    base_defs = [
        (
            "week_6",
            6,
            "Week 6: Priority Queues & Binary Heaps",
            "Binary Min-Heap (siftDown)",
            "Fix heap order",
            "min_heap_sift_down",
            "chapter_week6_min_heap",
        ),
        (
            "week_7",
            7,
            "Week 7: Search Trees (BST & AVL)",
            "External BST locate(k)",
            "Split search trees",
            "bst_locate",
            "chapter_bst_locate",
        ),
        (
            "week_8",
            8,
            "Week 8: Hashing & Linear Probing",
            "Open Addressing & Tombstones",
            "Skip deleted slots",
            "hash_linear_probing",
            "chapter_week8_linear_probing",
        ),
    ]

    raw_week_specs: list[dict[str, Any]] = []
    for wk_id, wk_num, title, topic, summary, algo, ch_id in base_defs:
        w_prompt, w_lines, w_opts, w_tests = _warmup_snippet_for_algorithm(algo)
        t_spec = _teach_spec(algo)
        c_img, c_place, c_alt = CORE_WEEK_STORY_IMAGES[wk_id]
        raw_week_specs.append(
            {
                "sort_key": (wk_num, 0, ""),
                "wk_id": wk_id,
                "wk_num": wk_num,
                "title": title,
                "topic": topic,
                "summary": summary,
                "algo": algo,
                "ch_id": ch_id,
                "is_custom": False,
                "is_custom_warmup": False,
                "w_prompt": w_prompt,
                "w_lines": w_lines,
                "w_opts": w_opts,
                "w_tests": w_tests,
                "t_puzzle": build_teach_puzzle("mission_3_teach_alex", algo),
                "demo_opt_id": str(t_spec["correct_option"]),
                "demo_sample": _TEACH_SAMPLES.get(algo, _TEACH_SAMPLES["binary_search"]),
                "story_image": c_img,
                "story_image_alt": c_alt,
                "wing_place": c_place,
                "extracted_topics": [],
                "week_label": f"Week {wk_num}",
            }
        )

    generated_records = [
        GeneratedChapterRecordSchema.model_validate(item)
        for item in STORE.list_generated_chapters(canonical_id, limit=20)
    ]
    for idx, gen in enumerate(generated_records, start=9):
        wk_id = f"week_{gen.chapter_id}"
        algo = gen.parsed_summary.matched_algorithm
        has_custom_w = gen.custom_warmup is not None
        if gen.custom_warmup is not None:
            w_prompt = gen.custom_warmup.prompt
            w_lines = list(gen.custom_warmup.code_or_rule_lines)
            w_opts = list(gen.custom_warmup.options)
            w_tests = [f"{chk.label}: {chk.expected_rule}" for chk in gen.custom_warmup.checks]
        else:
            w_prompt, w_lines, w_opts, w_tests = _warmup_snippet_for_algorithm(algo)

        if gen.custom_teach is not None:
            t_puzzle = TeachPuzzleSchema(
                mission_id="mission_3_teach_alex",
                algorithm=algo,
                concept_title=gen.custom_teach.concept_title,
                alex_question=gen.custom_teach.alex_question,
                alex_misconception=gen.custom_teach.alex_misconception,
                options=gen.custom_teach.options,
                explanation_prompt=gen.custom_teach.explanation_prompt,
                min_explanation_chars=15,
            )
            demo_opt_id = gen.custom_teach.correct_option_id
            demo_sample = gen.custom_teach.sample_explanation
        else:
            t_puzzle = gen.teach_puzzle or build_teach_puzzle("mission_3_teach_alex", algo)
            t_spec = _teach_spec(algo)
            demo_opt_id = str(t_spec["correct_option"])
            demo_sample = _TEACH_SAMPLES.get(algo, _TEACH_SAMPLES["binary_search"])

        topic_txt = (
            gen.theme[:80]
            if gen.theme
            else (", ".join(gen.parsed_summary.extracted_topics[:2])[:80] or "Core Algorithms")
        )
        parsed_num = gen.week_number or _parse_week_number(gen.week_label, fallback=idx)
        raw_chap_title = gen.storyline.chapter_title.strip()
        if re.match(r"^week\s+\d+\b", raw_chap_title, re.IGNORECASE):
            title_txt = raw_chap_title[:120]
        elif re.match(r"^week\s+\d+\b", gen.week_label.strip(), re.IGNORECASE):
            title_txt = f"{gen.week_label.strip()}: {raw_chap_title}"[:120]
        else:
            title_txt = f"Week {parsed_num}: {topic_txt}"[:120]

        short_sum = gen.short_summary or _three_word_summary_for_topic(topic_txt, algo)
        raw_week_specs.append(
            {
                "sort_key": (parsed_num, 1, gen.created_at_utc),
                "wk_id": wk_id,
                "wk_num": parsed_num,
                "title": title_txt,
                "topic": topic_txt,
                "summary": short_sum,
                "algo": algo,
                "ch_id": gen.chapter_id,
                "is_custom": True,
                "is_custom_warmup": has_custom_w,
                "w_prompt": w_prompt,
                "w_lines": w_lines,
                "w_opts": w_opts,
                "w_tests": w_tests,
                "t_puzzle": t_puzzle,
                "demo_opt_id": demo_opt_id,
                "demo_sample": demo_sample,
                "story_image": gen.story_image,
                "story_image_alt": gen.story_image_alt,
                "wing_place": gen.wing_name,
                "extracted_topics": gen.parsed_summary.extracted_topics,
                "week_label": gen.week_label,
            }
        )

    raw_week_specs.sort(key=lambda item: item["sort_key"])
    seen_images: set[str] = {v[0] for v in CORE_WEEK_STORY_IMAGES.values()}
    weeks: list[SimpleWeekSchema] = []
    for wing_idx, spec in enumerate(raw_week_specs, start=1):
        prev_wk_num = raw_week_specs[wing_idx - 2]["wk_num"] if wing_idx > 1 else None
        if spec["is_custom"]:
            saved_img = spec.get("story_image")
            saved_disk = (
                (REPO_ROOT / "frontend" / "public" / saved_img.lstrip("/")).exists()
                if isinstance(saved_img, str) and saved_img.startswith("/story/")
                else False
            )
            if saved_img and saved_disk and saved_img not in seen_images:
                img_path = saved_img
                img_alt = spec.get("story_image_alt") or f"{spec['topic']} Vault Wing"
                wing_place = spec.get("wing_place") or "Vault Corridor"
            else:
                img_path, img_alt, wing_place = _assign_unique_story_art(
                    seen_images,
                    chapter_id=spec["ch_id"],
                    week_label=spec["week_label"],
                    week_num=spec["wk_num"],
                    topic=spec["topic"],
                    title=spec["title"],
                    topics=spec["extracted_topics"],
                )
            seen_images.add(img_path)
        else:
            img_path = spec["story_image"]
            img_alt = spec["story_image_alt"]
            wing_place = spec["wing_place"]

        weeks.append(
            _assemble_week(
                wk_id=spec["wk_id"],
                wk_num=spec["wk_num"],
                wing_idx=wing_idx,
                prev_wk_num=prev_wk_num,
                title=spec["title"],
                topic=spec["topic"],
                summary=spec["summary"],
                algo=spec["algo"],
                ch_id=spec["ch_id"],
                is_custom=spec["is_custom"],
                is_custom_warmup=spec["is_custom_warmup"],
                w_prompt=spec["w_prompt"],
                w_lines=spec["w_lines"],
                w_opts=spec["w_opts"],
                w_tests=spec["w_tests"],
                t_puzzle=spec["t_puzzle"],
                demo_opt_id=spec["demo_opt_id"],
                demo_sample=spec["demo_sample"],
                story_image_val=img_path,
                story_image_alt_val=img_alt,
                wing_place=wing_place,
            )
        )

    recent_dreams = STORE.list_dream_history(canonical_id, limit=1)
    dream_target_chapter = (
        recent_dreams[0].blueprint.unlocked_chapter_id if recent_dreams else None
    )
    dream_week_map = {
        "chapter_week6_min_heap": "week_6",
        "chapter_week6_drill_sift_up": "week_6",
        "chapter_week6_drill_leaf_bound": "week_6",
        "chapter_bst_locate": "week_7",
        "chapter_week7_drill_leaf": "week_7",
        "chapter_week7_drill_split": "week_7",
        "chapter_week8_linear_probing": "week_8",
        "chapter_week8_drill_wrap": "week_8",
        "chapter_week8_drill_steps": "week_8",
    }
    for gen in generated_records:
        dream_week_map[gen.chapter_id] = f"week_{gen.chapter_id}"
    unlocked_list = [w for w in weeks if not w.locked]
    if dream_target_chapter in dream_week_map:
        candidate_wk_id = dream_week_map[dream_target_chapter]
        candidate_wk = next((w for w in weeks if w.week_id == candidate_wk_id), None)
        if candidate_wk and not candidate_wk.locked and candidate_wk.completed_count < candidate_wk.total_missions:
            recommended_week_id = candidate_wk_id
        else:
            first_open = next(
                (w.week_id for w in unlocked_list if w.completed_count < w.total_missions),
                None,
            )
            recommended_week_id = (
                first_open
                or (candidate_wk_id if (candidate_wk and not candidate_wk.locked) else None)
                or (unlocked_list[0].week_id if unlocked_list else weeks[0].week_id)
            )
    else:
        first_open = next(
            (w.week_id for w in unlocked_list if w.completed_count < w.total_missions),
            None,
        )
        recommended_week_id = first_open or (unlocked_list[0].week_id if unlocked_list else weeks[0].week_id)

    return weeks, recommended_week_id


@app.get(
    "/weeks/{learner_id}",
    response_model=WeeksOverviewResponse,
    tags=["Weeks"],
)
def get_weeks_overview(learner_id: str) -> WeeksOverviewResponse:
    """Return all course weeks for Screen 1 with 3 simple missions per week."""
    profile = _resolve_profile(learner_id)
    canonical_id = profile["learner_id"]
    learner_profile = _get_or_init_learner_profile(profile, persist_if_missing=False)
    weeks, recommended_week_id = _build_simple_weeks(learner_profile, canonical_id)
    raw_esc = learner_profile.get("escape_challenge")
    esc_obj = EscapeChallengeSchema.model_validate(raw_esc) if raw_esc else None
    return WeeksOverviewResponse(
        course=QUEST_PACK["course"],
        learner=_to_profile_summary(profile),
        storage_mode=STORE.storage_mode,
        s3_ready=STORE.s3_ready,
        weeks=weeks,
        recommended_week_id=recommended_week_id,
        storyline_title="Escape the Glitch Vault",
        monster_name="The Off-by-One Glitch Hound",
        monster_distance=int(learner_profile.get("monster_distance", 65)),
        monster_caught=bool(learner_profile.get("monster_caught", False)),
        escape_challenge=esc_obj,
        escaped_vault=bool(learner_profile.get("escaped_vault", False)),
        updated_at_utc=str(learner_profile.get("updated_at_utc") or utc_now_iso()),
    )


@app.post(
    "/learner/{learner_id}/escape/submit",
    response_model=EscapeSubmitResponse,
    tags=["Weeks"],
)
def submit_escape_challenge(
    learner_id: str, req: EscapeSubmitRequest
) -> EscapeSubmitResponse:
    """Grade the 0m Glitch Hound capture exercise and free the learner on pass."""
    profile = _resolve_profile(learner_id)
    canonical_id = profile["learner_id"]
    learner_profile = _get_or_init_learner_profile(profile, persist_if_missing=True)
    _ensure_mission_fields(learner_profile)

    raw_challenge = learner_profile.get("escape_challenge")
    if not raw_challenge or not bool(learner_profile.get("monster_caught", False)):
        raise HTTPException(
            status_code=409,
            detail="No active Glitch Hound capture challenge.",
        )
    if str(raw_challenge.get("challenge_id") or "") != req.challenge_id.strip():
        raise HTTPException(
            status_code=409,
            detail="Escape challenge expired or mismatched. Refresh to load the active challenge.",
        )

    algo = str(raw_challenge["algorithm"])
    wk_id = str(raw_challenge["week_id"])
    passed, test_results, mistakes, trace = _orchestrator().run_warmup(
        learner_id=canonical_id,
        week_id=f"escape_{wk_id}",
        algorithm=algo,
        selected_condition_id=req.selected_condition_id.strip(),
    )

    if passed:
        learner_profile["monster_caught"] = False
        learner_profile["escape_challenge"] = None
        learner_profile["monster_distance"] = 35
        learner_profile["escape_attempts"] = int(learner_profile.get("escape_attempts", 0)) + 1
        _orchestrator().record_trace(
            learner_id=canonical_id,
            action="monster_escape",
            plan=f"Plan: grade {algo} escape rule after 0m capture.",
            tool_used="grade_answer + run_tests",
            guardrail_triggered=False,
            outcome=f"Learner broke free from Glitch Hound ({raw_challenge.get('targeted_weakness_label')}) to 35m.",
            step_count=2,
        )
        STORE.save_learner_profile(learner_profile)
        return EscapeSubmitResponse(
            learner_id=canonical_id,
            challenge_id=req.challenge_id,
            passed=True,
            escaped=True,
            monster_distance=35,
            monster_caught=False,
            test_results=test_results,
            feedback="You broke free! The Glitch Hound fell back to 35m.",
            trace_id=trace.trace_id,
        )

    STORE.save_learner_profile(learner_profile)
    return EscapeSubmitResponse(
        learner_id=canonical_id,
        challenge_id=req.challenge_id,
        passed=False,
        escaped=False,
        monster_distance=0,
        monster_caught=True,
        test_results=test_results,
        feedback=(mistakes[0] if mistakes else "That rule failed Python checks. Pick the valid rule to break free!"),
        trace_id=trace.trace_id,
    )


@app.post(
    "/weeks/{week_id}/warmup",
    response_model=WarmupSubmitResponse,
    tags=["Weeks"],
)
def submit_week_warmup(week_id: str, req: WarmupSubmitRequest) -> WarmupSubmitResponse:
    """Grade Mission 1 (Warmup rule check) deterministically for a single week."""
    try:
        clean_week_id = validate_safe_id(week_id, "week_id")
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    profile = _resolve_profile(req.learner_id)
    canonical_id = profile["learner_id"]
    learner_profile = _get_or_init_learner_profile(profile, persist_if_missing=True)
    weeks, _ = _build_simple_weeks(learner_profile, canonical_id)
    target_week = next((wk for wk in weeks if wk.week_id == clean_week_id), None)
    if target_week is None:
        raise HTTPException(status_code=404, detail=f"Unknown week '{clean_week_id}'.")
    if target_week.locked:
        raise HTTPException(
            status_code=403,
            detail=target_week.unlock_hint or "Complete the previous week to unlock this Vault Wing.",
        )

    custom_warmup = None
    if target_week.is_custom_warmup and target_week.chapter_id.startswith("gen-"):
        for gen_raw in STORE.list_generated_chapters(canonical_id, limit=20):
            if gen_raw.get("chapter_id") == target_week.chapter_id:
                custom_warmup = GeneratedChapterRecordSchema.model_validate(gen_raw).custom_warmup
                break

    if target_week.is_custom_warmup and custom_warmup is not None:
        passed, test_results, mistakes, trace = _orchestrator().run_custom_warmup(
            learner_id=canonical_id,
            week_id=clean_week_id,
            custom_warmup=custom_warmup,
            selected_condition_id=req.selected_condition_id.strip(),
        )
    else:
        passed, test_results, mistakes, trace = _orchestrator().run_warmup(
            learner_id=canonical_id,
            week_id=clean_week_id,
            algorithm=target_week.algorithm,
            selected_condition_id=req.selected_condition_id.strip(),
        )

    mistake_count = int(
        ((learner_profile.get("mission_mistake_counts") or {}).get(clean_week_id) or {}).get("m1", 0)
    )
    solution_revealed = False
    solution_summary: Optional[str] = None

    if passed:
        completed = _mark_week_mission_done(learner_profile, clean_week_id, "m1")
        _clear_mission_auto_solved(learner_profile, clean_week_id, "m1")
        _reset_mission_mistake(learner_profile, clean_week_id, "m1")
        mistake_count = 0
        learner_profile["monster_distance"] = _clamp_monster_distance(
            int(learner_profile.get("monster_distance", 65)) + 12
        )
        STORE.save_learner_profile(learner_profile)
        feedback = (
            "All 3 checks passed. Continue to Door 2."
            if (target_week.is_custom_warmup and custom_warmup is not None)
            else "All 3 Python checks passed. Move to Door 2 to inspect Alex's code."
        )
    else:
        chosen_opt = next(
            (o for o in target_week.warmup_options if o.condition_id == req.selected_condition_id.strip()),
            None,
        )
        chosen_code_label = chosen_opt.code if chosen_opt else req.selected_condition_id
        _record_weakness_mistake(
            learner_profile,
            week_id=clean_week_id,
            mission_key="m1",
            weakness_code="warmup_rule_error",
            detail=mistakes[0] if mistakes else f"Picked '{chosen_code_label}' which failed checks on {target_week.topic}.",
        )
        _adjust_monster_distance(learner_profile, -15, fallback_week_id=clean_week_id)
        mistake_count = _increment_mission_mistake(learner_profile, clean_week_id, "m1")
        if mistake_count >= 3:
            solution_revealed = True
            solution_summary = _build_warmup_solution_summary(
                target_week.algorithm, custom_warmup=custom_warmup
            )
            completed = _mark_mission_auto_solved(learner_profile, clean_week_id, "m1")
            _reset_mission_mistake(learner_profile, clean_week_id, "m1")
            feedback = f"Good luck next time!\n{solution_summary}"
        else:
            completed = list((learner_profile.get("week_progress") or {}).get(clean_week_id, []))
            feedback = (
                mistakes[0]
                if mistakes
                else "That choice failed one or more edge-case checks. Compare the options and try another rule."
            )
        STORE.save_learner_profile(learner_profile)

    return WarmupSubmitResponse(
        week_id=clean_week_id,
        passed=passed,
        test_results=test_results,
        feedback=feedback,
        completed_missions=completed,
        monster_distance=int(learner_profile.get("monster_distance", 65)),
        monster_caught=bool(learner_profile.get("monster_caught", False)),
        mistake_count=mistake_count,
        solution_revealed=solution_revealed,
        solution_summary=solution_summary,
        trace_id=trace.trace_id,
    )


@app.post(
    "/weeks/{week_id}/regenerate",
    response_model=RegenerateWeekResponse,
    tags=["Weeks"],
)
def regenerate_week_missions(
    week_id: str, req: RegenerateWeekRequest
) -> RegenerateWeekResponse:
    """Confirm and apply Dreamer regeneration, resetting the week to 3 weakness-focused missions."""
    try:
        clean_week_id = validate_safe_id(week_id, "week_id")
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    profile = _resolve_profile(req.learner_id)
    canonical_id = profile["learner_id"]
    learner_profile = _get_or_init_learner_profile(profile, persist_if_missing=True)
    _ensure_mission_fields(learner_profile)
    weeks, _ = _build_simple_weeks(learner_profile, canonical_id)
    target_week = next((wk for wk in weeks if wk.week_id == clean_week_id), None)
    if target_week is None:
        raise HTTPException(status_code=404, detail=f"Unknown week '{clean_week_id}'.")

    week_adaptations = dict(learner_profile.get("week_adaptations") or {})
    adapt = dict(week_adaptations.get(clean_week_id) or {})
    current_regen = int(adapt.get("regeneration_count", 0))

    if adapt.get("pending_regen_chapter_id") and adapt.get("pending_regen_algorithm"):
        regen_cid = str(adapt["pending_regen_chapter_id"])
        regen_algo = str(adapt["pending_regen_algorithm"])
        new_round = int(adapt.get("pending_regen_round", current_regen + 1))
        top_code = str(adapt.get("targeted_weakness_code") or "warmup_rule_error")
        top_label = WEAKNESS_LABELS.get(
            top_code, str(adapt.get("targeted_weakness_label") or "Logged Weaknesses")
        )
        top_evidence = str(adapt.get("targeted_weakness_evidence") or "")
        total_considered = int(adapt.get("total_mistakes_considered", 0))
    else:
        week_entries = _get_week_weakness_entries(learner_profile, clean_week_id)
        top_entry = week_entries[0] if week_entries else None
        top_code = str(top_entry["weakness_code"]) if top_entry else "warmup_rule_error"
        top_label = WEAKNESS_LABELS.get(
            top_code,
            str(top_entry["label"]) if top_entry else "Picking the Safe Loop Rule",
        )
        top_evidence = str(top_entry.get("last_detail") or "") if top_entry else ""
        total_considered = sum(int(item.get("cycle_count", 0)) for item in week_entries)
        new_round = current_regen + 1
        base_algo = _base_algorithm_for_week(clean_week_id, fallback_algo=target_week.algorithm)
        regen_cid, regen_algo = _select_weakness_variant(
            base_algo, top_code, rotation_index=new_round - 1
        )

    week_display = _format_week_display_name(clean_week_id, canonical_id)
    reason_txt = (
        f"Round {new_round + 1} of {week_display} focuses on {top_label} "
        f"after {_plural(total_considered, 'mistake')}."
    )
    week_adaptations[clean_week_id] = {
        "mode": "regenerate_week",
        "regeneration_count": new_round,
        "pending_regeneration": False,
        "targeted_weakness_code": top_code,
        "targeted_weakness_label": top_label,
        "targeted_weakness_evidence": top_evidence,
        "total_mistakes_considered": total_considered,
        "regen_chapter_id": regen_cid,
        "regen_algorithm": regen_algo,
        "drill_chapter_id": None,
        "drill_algorithm": None,
        "drill_completed": False,
        "reason": reason_txt,
    }
    learner_profile["week_adaptations"] = week_adaptations

    raw_week_prog = dict(learner_profile.get("week_progress") or {})
    raw_week_prog[clean_week_id] = []
    learner_profile["week_progress"] = raw_week_prog

    raw_counts = dict(learner_profile.get("mission_mistake_counts") or {})
    raw_counts[clean_week_id] = {}
    learner_profile["mission_mistake_counts"] = raw_counts

    raw_auto = dict(learner_profile.get("week_auto_solved") or {})
    raw_auto[clean_week_id] = []
    learner_profile["week_auto_solved"] = raw_auto

    reset_logs = [dict(item) for item in (learner_profile.get("weakness_logs") or [])]
    for item in reset_logs:
        if str(item.get("week_id") or "") == clean_week_id:
            item["cycle_count"] = 0
    learner_profile["weakness_logs"] = reset_logs

    STORE.save_learner_profile(learner_profile)
    _orchestrator().record_trace(
        learner_id=canonical_id,
        action="regenerate_week",
        plan=f"Plan: reset {clean_week_id} and load {regen_algo} for Round {new_round + 1}.",
        tool_used="schedule_review",
        guardrail_triggered=True,
        outcome=reason_txt,
        step_count=2,
    )

    return RegenerateWeekResponse(
        week_id=clean_week_id,
        regenerated_round=new_round,
        chapter_id=regen_cid,
        algorithm=regen_algo,
        targeted_weakness_label=top_label,
        message=reason_txt,
    )


@app.get(
    "/notes/{learner_id}/search",
    response_model=NoteSearchResponse,
    tags=["Notes"],
)
def search_learner_notes(learner_id: str, q: str = "") -> NoteSearchResponse:
    """Run the Reply search_notes RAG tool across uploaded notes."""
    profile = _resolve_profile(learner_id)
    canonical_id = profile["learner_id"]
    clean_query = sanitize_text(q, max_length=200)
    raw_matches = search_notes(STORE, canonical_id, clean_query, limit=5)
    return NoteSearchResponse(
        learner_id=canonical_id,
        query=clean_query,
        matches=[NoteSearchMatchSchema(**item) for item in raw_matches],
    )


@app.get(
    "/agent/traces/{learner_id}",
    response_model=AgentTracesResponse,
    tags=["Agent"],
)
def get_agent_traces(learner_id: str) -> AgentTracesResponse:
    """Return Reply tools, Git prompt templates, and recent orchestrator traces."""
    profile = _resolve_profile(learner_id)
    canonical_id = profile["learner_id"]
    raw_traces = STORE.list_agent_traces(canonical_id, limit=25)
    return AgentTracesResponse(
        learner_id=canonical_id,
        tools=TOOL_SPECS,
        prompts=list_prompt_files(),
        traces=[AgentTraceEntrySchema.model_validate(item) for item in raw_traces],
    )
