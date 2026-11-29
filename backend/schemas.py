"""Strict Pydantic v2 schemas for PeerQuest API, verifier, Bedrock outputs, and audit logs."""

from typing import Any, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, StrictBool, StrictInt


# ---------------------------------------------------------------------------
# Strict Structured Output & Audit Models (Level 3 Bonus 4)
# ---------------------------------------------------------------------------


class PeerResponseSchema(BaseModel):
    """Structured AI peer response validated against Bedrock outputs and fallbacks."""

    model_config = ConfigDict(extra="forbid", strict=True)

    message: str = Field(min_length=5, max_length=600)
    stance: Literal[
        "confident",
        "skeptical",
        "defensive",
        "convinced",
        "reinforced_bug",
    ]
    conviction_pct: int = Field(ge=0, le=100)
    conceded: bool
    guardrail_note: str = Field(min_length=3, max_length=240)
    follow_up_prompt: Optional[str] = Field(default=None, max_length=300)


class DreamStageSchema(BaseModel):
    """One completed stage in the 4-stage offline Dreamer pipeline."""

    model_config = ConfigDict(extra="forbid", strict=True)

    stage_number: int = Field(ge=1, le=4)
    name: Literal[
        "Orient",
        "Gather Signal",
        "Prune & Resolve Contradictions",
        "Synthesize Next Chapter Blueprint",
    ]
    status: Literal["completed"]
    summary: str = Field(min_length=5, max_length=300)


class PrunedLogSchema(BaseModel):
    """Record of one stale or contradictory session log pruned by Dreamer."""

    model_config = ConfigDict(extra="forbid", strict=True)

    log_id: str = Field(min_length=1, max_length=64)
    original_text: str = Field(min_length=1, max_length=300)
    reason_pruned: str = Field(min_length=3, max_length=240)


class BlindSpotSchema(BaseModel):
    """Consolidated learner blind spot or resolved strength from Dreamer."""

    model_config = ConfigDict(extra="forbid", strict=True)

    code: str = Field(min_length=2, max_length=64)
    label: str = Field(min_length=3, max_length=120)
    severity: Literal["high", "medium", "resolved"]
    evidence: str = Field(min_length=5, max_length=300)


class WeaknessLogEntrySchema(BaseModel):
    """Persistent mistake log entry tracked across missions even after passing."""

    model_config = ConfigDict(extra="forbid", strict=True)

    week_id: str = Field(min_length=1, max_length=64)
    mission_key: Literal["m1", "m2", "m3", "m4_drill"]
    weakness_code: str = Field(min_length=2, max_length=64)
    label: str = Field(min_length=2, max_length=120)
    count: int = Field(ge=1)
    cycle_count: int = Field(ge=0)
    passed_mission: bool = False
    last_detail: str = Field(min_length=1, max_length=300)
    last_seen_utc: str = Field(min_length=10, max_length=64)


class DreamAdaptationSchema(BaseModel):
    """Adaptive Dreamer action taken from logged week mistakes."""

    model_config = ConfigDict(extra="forbid", strict=True)

    action: Literal["none", "add_alex_drill", "regenerate_week"]
    week_id: str = Field(min_length=1, max_length=64)
    target_chapter_id: str = Field(min_length=1, max_length=64)
    target_algorithm: str = Field(min_length=1, max_length=64)
    targeted_weakness_code: Optional[str] = None
    targeted_weakness_label: Optional[str] = None
    total_mistakes_considered: int = Field(ge=0)
    regenerated_round: int = Field(default=0, ge=0)
    pending_regeneration: bool = False
    reason: str = Field(min_length=5, max_length=400)


class DreamBlueprintSchema(BaseModel):
    """Structured Dreamer consolidation result and Chapter 2 unlock blueprint."""

    model_config = ConfigDict(extra="forbid", strict=True)

    schema_version: Literal["peerquest.dream.v1"] = "peerquest.dream.v1"
    outcome_branch: Literal[
        "path_a_mastery",
        "path_b_sycophancy",
        "path_b_reinforcement",
    ]
    unlocked_chapter_id: Literal[
        "chapter_1_binary_search",
        "chapter_2a_insertion_sort",
        "chapter_2b_pushback_drill",
        "chapter_bst_locate",
        "chapter_week6_min_heap",
        "chapter_week8_linear_probing",
        "chapter_week6_drill_sift_up",
        "chapter_week6_drill_leaf_bound",
        "chapter_week7_drill_leaf",
        "chapter_week7_drill_split",
        "chapter_week8_drill_wrap",
        "chapter_week8_drill_steps",
    ]
    unlocked_chapter_slug: Literal[
        "binary_search_vault",
        "insertion_sort_gate",
        "pushback_drill",
        "bst_locate_vault",
        "min_heap_vault",
        "linear_probing_vault",
        "min_heap_sift_up_drill",
        "min_heap_leaf_drill",
        "bst_locate_leaf_drill",
        "bst_locate_split_drill",
        "linear_probing_wrap_drill",
        "linear_probing_steps_drill",
    ]
    next_chapter_title: str = Field(min_length=3, max_length=160)
    rationale: str = Field(min_length=5, max_length=500)
    stages: list[DreamStageSchema] = Field(min_length=4, max_length=4)
    pruned_logs: list[PrunedLogSchema]
    active_blind_spots: list[BlindSpotSchema] = Field(min_length=1)
    recommended_focus: str = Field(min_length=5, max_length=300)


class StepLogEntry(BaseModel):
    """Structured audit log entry emitted for every PeerQuest state transition."""

    model_config = ConfigDict(extra="forbid", strict=True)

    log_id: str = Field(min_length=1, max_length=64)
    timestamp_utc: str = Field(min_length=10, max_length=64)
    session_id: str = Field(min_length=1, max_length=64)
    chapter_id: str = Field(min_length=1, max_length=64)
    step_stage: int = Field(ge=1, le=5)
    event_type: str = Field(min_length=2, max_length=64)
    summary: str = Field(min_length=3, max_length=300)
    guardrail_enforced: bool
    details: dict[str, Any] = Field(default_factory=dict)


# ---------------------------------------------------------------------------
# Verifier, Content, and Session State Schemas
# ---------------------------------------------------------------------------


class SignalItemSchema(BaseModel):
    """One objective weakness signal tile displayed on the Escape Desk."""

    model_config = ConfigDict(extra="forbid", strict=True)

    status: str = Field(min_length=1, max_length=64)
    tone: Literal["neutral", "info", "warn", "danger", "success"]
    note: str = Field(min_length=1, max_length=200)


class WeaknessSignalsSchema(BaseModel):
    """Four deterministic learner weakness signals tracked per session."""

    model_config = ConfigDict(extra="forbid", strict=True)

    step_detection: SignalItemSchema
    root_diagnosis: SignalItemSchema
    verifier_proof: SignalItemSchema
    pushback_defense: SignalItemSchema


class HintStepSchema(BaseModel):
    """One rung of the 3-step Hint Ladder."""

    model_config = ConfigDict(extra="forbid")

    step: int = Field(ge=1, le=3)
    kind: Literal["narrow_lines", "failing_test_hint", "concept_card"]
    title: str
    text: str


class PresetCaseSchema(BaseModel):
    """Quick-fill verifier preset for a chapter."""

    model_config = ConfigDict(extra="forbid")

    label: str
    array: list[int]
    target: Optional[int] = None
    expected_to_break: bool


class PushbackOptionSchema(BaseModel):
    """Pushback response choice shown after Alex challenges the student."""

    model_config = ConfigDict(extra="forbid")

    action: Literal["hold_firm", "fold_to_peer", "surface_guess"]
    badge: str
    title: str
    sample_reply: str


class LectureMaterialSchema(BaseModel):
    """Short course study card displayed beside the mission exercise (Screen 3)."""

    model_config = ConfigDict(extra="forbid", strict=True)

    topic: str = Field(min_length=2, max_length=120)
    summary: str = Field(min_length=10, max_length=500)
    key_rule: str = Field(min_length=5, max_length=300)
    worked_example: str = Field(min_length=5, max_length=400)
    common_trap: str = Field(min_length=5, max_length=300)


class PublicChapterSchema(BaseModel):
    """Public chapter payload sent to frontend (omits answer key bug_line)."""

    model_config = ConfigDict(extra="forbid")

    chapter_id: str
    slug: str
    aliases: list[str]
    chapter_number: int
    title: str
    room_name: str
    unlock_condition: str
    difficulty: str
    algorithm: str
    requires_target: bool
    goal: str
    alex_intro: str
    mastery_skill_key: str
    code_lines: list[str]
    concept_tools: list[str]
    quick_reasons: dict[str, str]
    presets: list[PresetCaseSchema]
    total_hints: int
    mission_brief: Optional[str] = None
    practical_example: Optional[str] = None
    week_number: int = 1
    week_title: str = "Week 1: Escape the Glitch Vault"
    mission_number: int = 1
    lecture_material: Optional[LectureMaterialSchema] = None


class LearnerProfileSummarySchema(BaseModel):
    """Public summary of a demo learner profile."""

    model_config = ConfigDict(extra="forbid")

    learner_id: str
    display_name: str
    role_label: str
    description: str
    recommended_path: Literal["hold_firm", "fold_to_peer"]
    initial_mastery: dict[str, int]


class VerifierResultSchema(BaseModel):
    """Deterministic Python Code Verifier output."""

    model_config = ConfigDict(extra="forbid", strict=True)

    algorithm: str
    valid_input: bool
    error: Optional[str] = None
    input_array: list[int]
    target: Optional[int] = None
    run_fixed_version: bool
    actual_output: Optional[Any] = None
    reference_output: Optional[Any] = None
    actual_text: str
    expected_text: str
    passed_buggy_code: bool
    bug_confirmed: bool
    reference_valid: bool
    steps_executed: int = Field(ge=0)
    step_budget: int = Field(ge=1)
    budget_exceeded: bool
    trace: list[str]


class SessionStateSchema(BaseModel):
    """Current live state of an Escape Desk session."""

    model_config = ConfigDict(extra="forbid")

    session_id: str
    learner_id: str
    chapter_id: str
    chapter_slug: str
    step_stage: int = Field(ge=1, le=5)
    conviction_pct: int = Field(ge=0, le=100)
    pinned_line: Optional[int] = None
    pin_verified: bool = False
    false_positives: int = 0
    mission_mistakes: int = Field(default=0, ge=0)
    counterexample_broken: bool = False
    pushback_active: bool = False
    pushback_action: Optional[Literal["hold_firm", "fold_to_peer", "surface_guess"]] = None
    code_fixed: bool = False
    room_unlocked: bool = False
    flaw_resolved: bool = False
    hints_revealed: int = 0
    blind_spots: list[str] = Field(default_factory=list)
    mastery: dict[str, int] = Field(default_factory=dict)
    signals: WeaknessSignalsSchema
    code_lines: list[str]


# ---------------------------------------------------------------------------
# API Request & Response Schemas
# ---------------------------------------------------------------------------


class HealthResponse(BaseModel):
    """Health check payload."""

    model_config = ConfigDict(extra="forbid")

    status: Literal["ok"] = "ok"
    service: str
    region: str
    primary_model: str
    fast_model: str
    dynamodb_table: str
    s3_bucket: str
    bedrock_configured: bool
    chapters_loaded: int
    active_sessions: int
    storage_mode: Literal["dynamodb", "memory"] = "memory"
    s3_ready: bool = False
    llm_provider: Literal["bedrock", "openrouter"] = "bedrock"
    openrouter_configured: bool = False
    openrouter_model: str = "openai/gpt-4o-mini"


class ChaptersResponse(BaseModel):
    """Available chapters and demo learner profiles."""

    model_config = ConfigDict(extra="forbid")

    schema_version: str
    course: str
    chapters: list[PublicChapterSchema]
    demo_profiles: list[LearnerProfileSummarySchema]


class StartSessionRequest(BaseModel):
    """Request to start a new Escape Desk chapter session."""

    model_config = ConfigDict(extra="forbid")

    learner_id: str = Field(default="student_a", min_length=1, max_length=64)
    chapter_id: str = Field(
        default="chapter_1_binary_search",
        min_length=1,
        max_length=64,
    )
    week_id: Optional[str] = Field(default=None, max_length=64)
    mission_key: Optional[Literal["m2", "m4_drill"]] = None


class StartSessionResponse(BaseModel):
    """Initial session state and chapter data."""

    model_config = ConfigDict(extra="forbid")

    session: SessionStateSchema
    chapter: PublicChapterSchema
    learner: LearnerProfileSummarySchema
    alex_message: str
    step_log: StepLogEntry


class PinRequest(BaseModel):
    """Request to drop a Red Pin on a code line with a Concept Tool tag and reason."""

    model_config = ConfigDict(extra="forbid")

    session_id: str = Field(min_length=1, max_length=64)
    line_number: StrictInt = Field(ge=1, le=200)
    concept_tool: str = Field(min_length=1, max_length=80)
    reason: str = Field(min_length=1, max_length=600)
    demo_mode: StrictBool = False


class PinResponse(BaseModel):
    """Response after evaluating a Red Pin diagnosis."""

    model_config = ConfigDict(extra="forbid")

    session: SessionStateSchema
    pin_correct: bool
    diagnosis_quality: Literal["sharp", "vague", "wrong_line"]
    concept_tool_matched: bool
    mistake_count: int = Field(default=0, ge=0)
    solution_revealed: bool = False
    solution_summary: Optional[str] = None
    monster_distance: int = Field(default=65, ge=0, le=100)
    monster_caught: bool = False
    peer_response: PeerResponseSchema
    ai_source: Literal["bedrock", "openrouter", "demo_fallback"]
    model_id: str
    step_log: StepLogEntry


class VerifyRequest(BaseModel):
    """Request to execute a counterexample in the deterministic Python Code Verifier."""

    model_config = ConfigDict(extra="forbid")

    session_id: str = Field(min_length=1, max_length=64)
    array: list[StrictInt] = Field(min_length=1, max_length=25)
    target: Optional[StrictInt] = None
    demo_mode: StrictBool = False


class VerifyResponse(BaseModel):
    """Response from Code Verifier and guardrail check."""

    model_config = ConfigDict(extra="forbid")

    session: SessionStateSchema
    verifier_result: VerifierResultSchema
    guardrail_blocked_concession: bool
    pushback_triggered: bool
    pushback_excuse: Optional[str] = None
    pushback_options: list[PushbackOptionSchema] = Field(default_factory=list)
    mistake_count: int = Field(default=0, ge=0)
    solution_revealed: bool = False
    solution_summary: Optional[str] = None
    monster_distance: int = Field(default=65, ge=0, le=100)
    monster_caught: bool = False
    peer_response: PeerResponseSchema
    ai_source: Literal["bedrock", "openrouter", "demo_fallback"]
    model_id: str
    step_log: StepLogEntry


class PushbackRequest(BaseModel):
    """Student defense response during Step 4 Peer Pushback."""

    model_config = ConfigDict(extra="forbid")

    session_id: str = Field(min_length=1, max_length=64)
    action: Literal["hold_firm", "fold_to_peer", "surface_guess"]
    student_response: str = Field(default="", max_length=600)
    demo_mode: StrictBool = False


class PushbackResponse(BaseModel):
    """Response after Path A (hold_firm) or Path B (fold_to_peer / surface_guess)."""

    model_config = ConfigDict(extra="forbid")

    session: SessionStateSchema
    action: Literal["hold_firm", "fold_to_peer", "surface_guess"]
    room_unlocked: bool
    flaw_resolved: bool
    blind_spot_logged: Optional[str] = None
    recheck_result: Optional[VerifierResultSchema] = None
    monster_distance: int = Field(default=65, ge=0, le=100)
    monster_caught: bool = False
    mistake_count: int = Field(default=0, ge=0)
    solution_revealed: bool = False
    solution_summary: Optional[str] = None
    week_unlocked_next: Optional[str] = None
    peer_response: PeerResponseSchema
    ai_source: Literal["bedrock", "openrouter", "demo_fallback"]
    model_id: str
    step_log: StepLogEntry


class HintRequest(BaseModel):
    """Request for the next rung on the 3-step Hint Ladder."""

    model_config = ConfigDict(extra="forbid")

    session_id: str = Field(min_length=1, max_length=64)


class HintResponse(BaseModel):
    """Revealed hint step and all hints revealed so far."""

    model_config = ConfigDict(extra="forbid")

    session: SessionStateSchema
    hint: HintStepSchema
    revealed_hints: list[HintStepSchema]
    hints_remaining: int
    step_log: StepLogEntry


class DreamRequest(BaseModel):
    """Request to run the 4-stage offline Dreamer memory consolidation pipeline."""

    model_config = ConfigDict(extra="forbid")

    session_id: str = Field(min_length=1, max_length=64)
    demo_mode: StrictBool = False


class DreamResponse(BaseModel):
    """Consolidated memory blueprint and dynamic Chapter 2 unlock."""

    model_config = ConfigDict(extra="forbid")

    session: SessionStateSchema
    raw_log_count: int
    pruned_log_count: int
    retained_log_count: int
    blueprint: DreamBlueprintSchema
    unlocked_chapter: PublicChapterSchema
    cross_mission_mistakes: list[str] = Field(default_factory=list)
    weakness_logs: list[WeaknessLogEntrySchema] = Field(default_factory=list)
    adaptation: Optional[DreamAdaptationSchema] = None
    unlocked_next_week_id: Optional[str] = None
    monster_distance: int = Field(default=65, ge=0, le=100)
    ai_source: Literal["bedrock", "openrouter", "demo_fallback"]
    model_id: str
    step_log: StepLogEntry


class SessionDetailResponse(BaseModel):
    """Complete session state and audit trail."""

    model_config = ConfigDict(extra="forbid")

    session: SessionStateSchema
    chapter: PublicChapterSchema
    learner: LearnerProfileSummarySchema
    step_logs: list[StepLogEntry]


# ---------------------------------------------------------------------------
# Milestone 3 Persistence, Performance Monitor, Reset & Notes Schemas
# ---------------------------------------------------------------------------


class DreamHistoryItemSchema(BaseModel):
    """Persisted Dreamer blueprint and metadata entry."""

    model_config = ConfigDict(extra="forbid", strict=True)

    dream_id: str = Field(min_length=1, max_length=80)
    timestamp_utc: str = Field(min_length=10, max_length=64)
    session_id: str = Field(min_length=1, max_length=64)
    learner_id: str = Field(min_length=1, max_length=64)
    chapter_id: str = Field(min_length=1, max_length=64)
    chapter_slug: str = Field(min_length=1, max_length=64)
    raw_log_count: int = Field(ge=0)
    pruned_log_count: int = Field(ge=0)
    retained_log_count: int = Field(ge=0)
    ai_source: Literal["bedrock", "openrouter", "demo_fallback"]
    model_id: str = Field(min_length=1, max_length=120)
    blueprint: DreamBlueprintSchema


class LearnerProgressResponse(BaseModel):
    """Cross-session learner Performance Monitor payload."""

    model_config = ConfigDict(extra="forbid", strict=True)

    learner: LearnerProfileSummarySchema
    storage_mode: Literal["dynamodb", "memory"]
    current_mastery: dict[str, int]
    initial_mastery: dict[str, int]
    mastery_delta: dict[str, int]
    unlocked_chapters: list[str]
    completed_chapters: list[str]
    active_blind_spots: list[str]
    sessions_completed: int = Field(ge=0)
    total_false_positives: int = Field(ge=0)
    total_hints_used: int = Field(ge=0)
    pushback_outcomes: dict[str, int]
    recent_dreams: list[DreamHistoryItemSchema]
    weakness_logs: list[WeaknessLogEntrySchema] = Field(default_factory=list)
    updated_at_utc: str = Field(min_length=10, max_length=64)


class ResetLearnerResponse(BaseModel):
    """One-click demo reset response restoring initial learner profile."""

    model_config = ConfigDict(extra="forbid", strict=True)

    learner_id: str = Field(min_length=1, max_length=64)
    reset_applied: bool
    storage_mode: Literal["dynamodb", "memory"]
    cleared_dreams: int = Field(ge=0)
    cleared_sessions: int = Field(ge=0)
    current_mastery: dict[str, int]
    unlocked_chapters: list[str]
    completed_chapters: list[str]
    active_blind_spots: list[str]
    updated_at_utc: str = Field(min_length=10, max_length=64)


class NoteUploadRequest(BaseModel):
    """Request to store a pasted GAD lecture note in S3."""

    model_config = ConfigDict(extra="forbid", strict=True)

    learner_id: str = Field(default="student_a", min_length=1, max_length=64)
    title: str = Field(min_length=2, max_length=160)
    topic: Optional[str] = Field(default=None, max_length=80)
    content: str = Field(min_length=5, max_length=20000)


class NoteUploadResponse(BaseModel):
    """Metadata and body for a stored GAD lecture note."""

    model_config = ConfigDict(extra="forbid", strict=True)

    note_id: str = Field(min_length=1, max_length=80)
    learner_id: str = Field(min_length=1, max_length=64)
    title: str = Field(min_length=2, max_length=160)
    topic: Optional[str] = Field(default=None, max_length=80)
    content: str = Field(min_length=5, max_length=20000)
    char_count: int = Field(ge=1)
    s3_bucket: str = Field(min_length=1, max_length=120)
    s3_key: str = Field(min_length=1, max_length=240)
    storage_backend: Literal["s3", "memory"]
    created_at_utc: str = Field(min_length=10, max_length=64)


class NotesListResponse(BaseModel):
    """List of saved GAD lecture notes for a learner."""

    model_config = ConfigDict(extra="forbid", strict=True)

    learner_id: str = Field(min_length=1, max_length=64)
    storage_backend: Literal["s3", "memory"]
    s3_bucket: str = Field(min_length=1, max_length=120)
    total_notes: int = Field(ge=0)
    notes: list[NoteUploadResponse]


class NoteDeleteResponse(BaseModel):
    """Result of deleting a stored GAD lecture note."""

    model_config = ConfigDict(extra="forbid", strict=True)

    learner_id: str = Field(min_length=1, max_length=64)
    note_id: str = Field(min_length=1, max_length=80)
    deleted: bool
    storage_backend: Literal["s3", "memory"]


class PeerChatRequest(BaseModel):
    """Student question or reasoning sent to AI peer Alex during an active mission."""

    model_config = ConfigDict(extra="forbid")

    session_id: str = Field(min_length=1, max_length=64)
    student_message: str = Field(min_length=2, max_length=600)
    demo_mode: StrictBool = False


class PeerChatResponse(BaseModel):
    """AI peer Alex's alternative reasoning reply under strict non-concession guardrails."""

    model_config = ConfigDict(extra="forbid")

    session: SessionStateSchema
    peer_response: PeerResponseSchema
    ai_source: Literal["bedrock", "openrouter", "demo_fallback"]
    model_id: str
    step_log: StepLogEntry


class RoadmapMissionSchema(BaseModel):
    """One mission node inside a course week (Screen 2)."""

    model_config = ConfigDict(extra="forbid", strict=True)

    mission_id: str = Field(default="mission_1_trace", min_length=1, max_length=64)
    mission_type: Literal["trace", "patch", "teach_alex", "dreamer_boss"] = "teach_alex"
    chapter_id: str = Field(min_length=1, max_length=64)
    slug: str = Field(min_length=1, max_length=64)
    mission_number: int = Field(ge=1)
    title: str = Field(min_length=1, max_length=160)
    room_name: str = Field(min_length=1, max_length=120)
    difficulty: str = Field(min_length=1, max_length=64)
    status: Literal["unlocked", "completed", "locked"]
    locked: bool
    unlock_condition: str = Field(min_length=1, max_length=200)
    story_beat: str = Field(default="", max_length=300)
    mission_brief: Optional[str] = None
    practical_example: Optional[str] = None
    flaw_focus: str = Field(min_length=3, max_length=160)
    trace_puzzle: Optional["TracePuzzleSchema"] = None
    patch_puzzle: Optional["PatchPuzzleSchema"] = None
    teach_puzzle: Optional["TeachPuzzleSchema"] = None


class RoadmapWeekSchema(BaseModel):
    """One week card on the course overview (Screen 1) containing mission nodes (Screen 2)."""

    model_config = ConfigDict(extra="forbid", strict=True)

    week_number: int = Field(ge=1)
    title: str = Field(min_length=2, max_length=120)
    subtitle: str = Field(min_length=2, max_length=200)
    status: Literal["unlocked", "completed", "locked"]
    locked: bool
    coming_soon: bool = False
    missions: list[RoadmapMissionSchema]


class DreamerFlawChoiceSchema(BaseModel):
    """Next AI peer flaw chosen by Dreamer from previous logged mistakes (Screen 5)."""

    model_config = ConfigDict(extra="forbid", strict=True)

    next_chapter_id: str = Field(min_length=1, max_length=64)
    next_chapter_slug: str = Field(min_length=1, max_length=64)
    next_chapter_title: str = Field(min_length=1, max_length=160)
    chosen_flaw_focus: str = Field(min_length=3, max_length=160)
    reason: str = Field(min_length=5, max_length=400)
    based_on_mistakes: list[str]
    source: Literal["dreamer_history", "cross_mission_mistakes", "initial_profile"]


class LearnerRoadmapResponse(BaseModel):
    """Unified roadmap payload powering Screen 1 (Weeks), Screen 2 (Missions), and Screen 5 (Dreamer Flaw)."""

    model_config = ConfigDict(extra="forbid", strict=True)

    course: str = Field(min_length=2, max_length=160)
    learner: LearnerProfileSummarySchema
    storage_mode: Literal["dynamodb", "memory"]
    completed_count: int = Field(ge=0)
    total_missions: int = Field(ge=1)
    completion_pct: int = Field(ge=0, le=100)
    weeks: list[RoadmapWeekSchema]
    dreamer_flaw_choice: DreamerFlawChoiceSchema
    updated_at_utc: str = Field(min_length=10, max_length=64)
    storyline_title: str = "Escape the Glitch Vault"
    monster_name: str = "The Off-by-One Glitch Hound"
    monster_distance: int = Field(default=65, ge=0, le=100)
    escaped_vault: bool = False
    generated_chapters: list["GeneratedChapterRecordSchema"] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# 4-Mission Storyline MVP (Trace Lock, Bridge Patch, PDF Upload Generator)
# ---------------------------------------------------------------------------


class TraceStepPromptSchema(BaseModel):
    """One guided trace prompt inside Mission 1 (Trace Lock)."""

    model_config = ConfigDict(extra="forbid", strict=True)

    step_number: int = Field(ge=1)
    prompt: str = Field(min_length=3, max_length=240)
    hint: str = Field(min_length=3, max_length=240)


class TracePuzzleSchema(BaseModel):
    """Mission 1 trace puzzle definition built deterministically from algorithm code."""

    model_config = ConfigDict(extra="forbid", strict=True)

    mission_id: str = Field(min_length=1, max_length=64)
    algorithm: str = Field(min_length=1, max_length=64)
    array: list[int]
    target: int
    code_lines: list[str]
    expected_step_count: int = Field(ge=1, le=12)
    steps: list[TraceStepPromptSchema]


class TraceStepSubmission(BaseModel):
    """One student trace step submitted for deterministic Python grading."""

    model_config = ConfigDict(extra="forbid")

    left: StrictInt = Field(ge=0, le=50)
    right: StrictInt = Field(ge=-1, le=50)
    mid: StrictInt = Field(ge=0, le=50)
    next_action: Literal["go_right", "go_left", "found", "not_found"]


class TraceMissionRequest(BaseModel):
    """Request to grade Mission 1 (Trace Lock) deterministically."""

    model_config = ConfigDict(extra="forbid")

    learner_id: str = Field(default="student_a", min_length=1, max_length=64)
    mission_id: str = Field(default="mission_1_trace", min_length=1, max_length=64)
    chapter_id: str = Field(default="chapter_1_binary_search", min_length=1, max_length=64)
    array: Optional[list[StrictInt]] = None
    target: Optional[StrictInt] = None
    steps: list[TraceStepSubmission] = Field(min_length=1, max_length=12)


class TraceStepResultSchema(BaseModel):
    """Per-step deterministic grading feedback for Mission 1."""

    model_config = ConfigDict(extra="forbid", strict=True)

    step_number: int = Field(ge=1)
    correct: bool
    expected_left: int
    expected_right: int
    expected_mid: int
    expected_action: str
    feedback: str


class TraceMissionResponse(BaseModel):
    """Graded response and monster chase update after Mission 1 submission."""

    model_config = ConfigDict(extra="forbid", strict=True)

    learner_id: str
    mission_id: str
    passed: bool
    correct_count: int = Field(ge=0)
    total_steps: int = Field(ge=1)
    step_results: list[TraceStepResultSchema]
    mistakes_logged: list[str]
    monster_distance: int = Field(ge=0, le=100)
    unlocked_missions: list[str]
    completed_missions: list[str]
    next_mission_id: Optional[str] = None
    story_feedback: str


class PatchBlockSchema(BaseModel):
    """One draggable or orderable code block inside Mission 2 (Bridge Patch)."""

    model_config = ConfigDict(extra="forbid", strict=True)

    block_id: str = Field(min_length=1, max_length=40)
    code: str = Field(min_length=1, max_length=240)


class PatchConditionOptionSchema(BaseModel):
    """One selectable loop condition option for Mission 2 (Bridge Patch)."""

    model_config = ConfigDict(extra="forbid", strict=True)

    condition_id: str = Field(min_length=1, max_length=40)
    code: str = Field(min_length=1, max_length=200)


class PatchPuzzleSchema(BaseModel):
    """Mission 2 code-patch puzzle with shuffled blocks and loop guard choices."""

    model_config = ConfigDict(extra="forbid", strict=True)

    mission_id: str = Field(min_length=1, max_length=64)
    algorithm: str = Field(min_length=1, max_length=64)
    prompt: str = Field(min_length=3, max_length=300)
    blocks: list[PatchBlockSchema]
    condition_options: list[PatchConditionOptionSchema]
    test_case_descriptions: list[str]


class PatchMissionRequest(BaseModel):
    """Request to grade Mission 2 (Bridge Patch) deterministically."""

    model_config = ConfigDict(extra="forbid")

    learner_id: str = Field(default="student_a", min_length=1, max_length=64)
    mission_id: str = Field(default="mission_2_patch", min_length=1, max_length=64)
    chapter_id: str = Field(default="chapter_1_binary_search", min_length=1, max_length=64)
    ordered_block_ids: list[str] = Field(min_length=2, max_length=8)
    selected_condition_id: str = Field(min_length=1, max_length=40)


class PatchTestCaseResult(BaseModel):
    """Outcome of one deterministic Python test case in Mission 2."""

    model_config = ConfigDict(extra="forbid", strict=True)

    label: str
    passed: bool
    actual_text: str
    expected_text: str


class PatchMissionResponse(BaseModel):
    """Graded response and monster chase update after Mission 2 submission."""

    model_config = ConfigDict(extra="forbid", strict=True)

    learner_id: str
    mission_id: str
    passed: bool
    order_correct: bool
    condition_correct: bool
    test_results: list[PatchTestCaseResult]
    mistakes_logged: list[str]
    monster_distance: int = Field(ge=0, le=100)
    unlocked_missions: list[str]
    completed_missions: list[str]
    next_mission_id: Optional[str] = None
    story_feedback: str


class TeachOptionSchema(BaseModel):
    """One selectable concept rule option in Mission 3 (Teach Alex the Concept)."""

    model_config = ConfigDict(extra="forbid", strict=True)

    option_id: str = Field(min_length=1, max_length=40)
    label: str = Field(min_length=3, max_length=220)


class TeachPuzzleSchema(BaseModel):
    """Mission 3 conceptual explanation task where the learner fixes Alex's misconception."""

    model_config = ConfigDict(extra="forbid", strict=True)

    mission_id: str = Field(min_length=1, max_length=64)
    algorithm: str = Field(min_length=1, max_length=64)
    concept_title: str = Field(min_length=3, max_length=140)
    alex_question: str = Field(min_length=5, max_length=360)
    alex_misconception: str = Field(min_length=5, max_length=280)
    options: list[TeachOptionSchema]
    explanation_prompt: str = Field(min_length=5, max_length=260)
    min_explanation_chars: int = Field(default=20, ge=10, le=100)


class TeachMissionRequest(BaseModel):
    """Request to submit a conceptual rule choice and explanation for Mission 3."""

    model_config = ConfigDict(extra="forbid")

    learner_id: str = Field(default="student_a", min_length=1, max_length=64)
    mission_id: str = Field(default="mission_3_teach_alex", min_length=1, max_length=64)
    chapter_id: str = Field(default="chapter_1_binary_search", min_length=1, max_length=64)
    week_id: Optional[str] = Field(default=None, max_length=64)
    selected_option_id: str = Field(min_length=1, max_length=40)
    student_explanation: str = Field(min_length=5, max_length=600)
    demo_mode: StrictBool = False


class TeachMissionResponse(BaseModel):
    """Graded response and Dreamer handoff after Mission 3 (Teach Alex the Concept)."""

    model_config = ConfigDict(extra="forbid", strict=True)

    learner_id: str
    mission_id: str
    passed: bool
    option_correct: bool
    explanation_clear: bool
    matched_concepts: list[str]
    mistakes_logged: list[str]
    monster_distance: int = Field(ge=0, le=100)
    monster_caught: bool = False
    mistake_count: int = Field(default=0, ge=0)
    solution_revealed: bool = False
    solution_summary: Optional[str] = None
    unlocked_missions: list[str]
    completed_missions: list[str]
    next_mission_id: Optional[str] = None
    dreamer_flaw_choice: Optional[DreamerFlawChoiceSchema] = None
    peer_response: PeerResponseSchema
    ai_source: Literal["bedrock", "openrouter", "demo_fallback"]
    model_id: str
    story_feedback: str


class StoryMissionPlanSchema(BaseModel):
    """One generated adventure mission tied to an uploaded slide deck."""

    model_config = ConfigDict(extra="forbid", strict=True)

    mission_number: int = Field(ge=1, le=4)
    mission_id: str = Field(min_length=3, max_length=64)
    mission_type: Literal["trace", "patch", "teach_alex", "dreamer_boss"]
    title: str = Field(min_length=3, max_length=140)
    story_beat: str = Field(min_length=5, max_length=300)
    objective: str = Field(min_length=5, max_length=240)


class GeneratedStorylinePayload(BaseModel):
    """Strict JSON schema for AI-generated chapter storylines from uploaded slides."""

    model_config = ConfigDict(extra="forbid", strict=True)

    chapter_title: str = Field(min_length=3, max_length=140)
    storyline_title: str = Field(min_length=3, max_length=140)
    monster_name: str = Field(min_length=3, max_length=100)
    storyline_hook: str = Field(min_length=10, max_length=400)
    final_escape_message: str = Field(min_length=5, max_length=300)
    missions: list[StoryMissionPlanSchema] = Field(min_length=4, max_length=4)


class ParsedDocumentSummarySchema(BaseModel):
    """Deterministic summary extracted from uploaded PDF or text lecture documents."""

    model_config = ConfigDict(extra="forbid", strict=True)

    slides_filename: str = Field(min_length=1, max_length=160)
    exercise_filename: Optional[str] = Field(default=None, max_length=160)
    slide_count: int = Field(ge=1)
    total_words: int = Field(ge=1)
    extracted_topics: list[str]
    extracted_code_snippets: list[str]
    extracted_exercises: list[str]
    matched_algorithm: str = Field(min_length=1, max_length=64)


class CustomWarmupCheckSchema(BaseModel):
    """One conceptual/trace check card shown for a custom slide warmup."""

    model_config = ConfigDict(extra="forbid", strict=True)

    label: str = Field(min_length=3, max_length=160)
    expected_rule: str = Field(min_length=2, max_length=120)
    pass_note: str = Field(min_length=3, max_length=180)
    fail_note: str = Field(min_length=3, max_length=180)


class CustomWarmupSchema(BaseModel):
    """LLM-generated or topic-derived Mission 1 Warmup check for arbitrary slides."""

    model_config = ConfigDict(extra="forbid", strict=True)

    prompt: str = Field(min_length=5, max_length=240)
    code_or_rule_lines: list[str] = Field(min_length=2, max_length=12)
    options: list[PatchConditionOptionSchema] = Field(min_length=3, max_length=3)
    correct_option_id: str = Field(min_length=1, max_length=40)
    checks: list[CustomWarmupCheckSchema] = Field(min_length=3, max_length=3)


class CustomTeachSpecSchema(BaseModel):
    """LLM-generated or topic-derived Mission 3 Teach Alex puzzle for arbitrary slides."""

    model_config = ConfigDict(extra="forbid", strict=True)

    concept_title: str = Field(min_length=3, max_length=160)
    alex_question: str = Field(min_length=10, max_length=360)
    alex_misconception: str = Field(min_length=5, max_length=280)
    options: list[TeachOptionSchema] = Field(min_length=3, max_length=3)
    correct_option_id: str = Field(min_length=1, max_length=40)
    explanation_prompt: str = Field(min_length=5, max_length=240)
    expected_keywords: list[str] = Field(min_length=2, max_length=8)
    sample_explanation: str = Field(min_length=15, max_length=400)


class CustomSlidePuzzlesSchema(BaseModel):
    """Bundle returned by exercise_gen for any uploaded slide deck."""

    model_config = ConfigDict(extra="forbid", strict=True)

    topic_title: str = Field(min_length=2, max_length=80)
    week_summary: str = Field(min_length=8, max_length=220)
    warmup: CustomWarmupSchema
    teach: CustomTeachSpecSchema


class GeneratedChapterRecordSchema(BaseModel):
    """Persisted storyline chapter generated from uploaded lecture slides and sheet."""

    model_config = ConfigDict(extra="forbid", strict=True)

    chapter_id: str = Field(min_length=1, max_length=80)
    learner_id: str = Field(min_length=1, max_length=64)
    week_label: str = Field(min_length=1, max_length=64)
    week_number: Optional[int] = Field(default=None, ge=1, le=99)
    theme: str = Field(min_length=1, max_length=120)
    story_image: Optional[str] = Field(default=None, max_length=240)
    story_image_alt: Optional[str] = Field(default=None, max_length=200)
    wing_name: Optional[str] = Field(default=None, max_length=80)
    short_summary: Optional[str] = Field(default=None, max_length=80)
    created_at_utc: str = Field(min_length=10, max_length=64)
    storage_backend: Literal["s3", "memory"]
    s3_key: Optional[str] = Field(default=None, max_length=240)
    ai_source: Literal["bedrock", "openrouter", "demo_fallback"]
    model_id: str = Field(min_length=1, max_length=120)
    parsed_summary: ParsedDocumentSummarySchema
    storyline: GeneratedStorylinePayload
    trace_puzzle: TracePuzzleSchema
    patch_puzzle: PatchPuzzleSchema
    teach_puzzle: Optional[TeachPuzzleSchema] = None
    custom_warmup: Optional[CustomWarmupSchema] = None
    custom_teach: Optional[CustomTeachSpecSchema] = None


class GeneratedChaptersListResponse(BaseModel):
    """List of storyline chapters generated from uploaded lecture files."""

    model_config = ConfigDict(extra="forbid", strict=True)

    learner_id: str = Field(min_length=1, max_length=64)
    total_chapters: int = Field(ge=0)
    chapters: list[GeneratedChapterRecordSchema]


RoadmapMissionSchema.model_rebuild()
LearnerRoadmapResponse.model_rebuild()


# ---------------------------------------------------------------------------
# Simplified 3-Mission Weeks, Note RAG Search & Reply Agent Trace Schemas
# ---------------------------------------------------------------------------


class EscapeChallengeSchema(BaseModel):
    """Weakness-targeted escape puzzle shown when Glitch Hound distance reaches 0m."""

    model_config = ConfigDict(extra="forbid", strict=True)

    challenge_id: str = Field(min_length=1, max_length=80)
    week_id: str = Field(min_length=1, max_length=64)
    algorithm: str = Field(min_length=1, max_length=64)
    targeted_weakness_code: str = Field(min_length=1, max_length=64)
    targeted_weakness_label: str = Field(min_length=2, max_length=120)
    weakness_evidence: str = Field(min_length=3, max_length=300)
    title: str = Field(min_length=3, max_length=120)
    story_prompt: str = Field(min_length=5, max_length=360)
    code_lines: list[str] = Field(min_length=1, max_length=16)
    options: list[PatchConditionOptionSchema] = Field(min_length=2, max_length=4)
    test_descriptions: list[str] = Field(min_length=1, max_length=6)


class EscapeSubmitRequest(BaseModel):
    """Submission to break free from the Glitch Hound at 0m."""

    model_config = ConfigDict(extra="forbid")

    challenge_id: str = Field(min_length=1, max_length=80)
    selected_condition_id: str = Field(min_length=1, max_length=64)


class EscapeSubmitResponse(BaseModel):
    """Deterministic Python grading result for a 0m Monster Capture escape check."""

    model_config = ConfigDict(extra="forbid", strict=True)

    learner_id: str
    challenge_id: str
    passed: bool
    escaped: bool
    monster_distance: int = Field(ge=0, le=100)
    monster_caught: bool
    test_results: list[PatchTestCaseResult]
    feedback: str
    trace_id: str


class SimpleMissionSchema(BaseModel):
    """One simplified mission card inside a 3-mission or 4-mission adaptive course week."""

    model_config = ConfigDict(extra="forbid", strict=True)

    mission_number: int = Field(ge=1, le=4)
    mission_key: Literal["m1", "m2", "m3", "m4_drill"]
    kind: Literal["warmup", "bug_hunt", "teach_dream", "weakness_drill"]
    title: str = Field(min_length=2, max_length=120)
    summary: str = Field(min_length=4, max_length=240)
    tool_label: str = Field(min_length=2, max_length=64)
    completed: bool
    auto_solved: bool = False
    mistake_count: int = Field(default=0, ge=0)
    locked: bool = False
    unlock_hint: Optional[str] = None
    quest_title: str = ""
    story_beat: str = ""
    chapter_id: str = Field(min_length=1, max_length=64)
    algorithm: str = Field(min_length=1, max_length=64)


class SimpleWeekSchema(BaseModel):
    """One simplified week shown directly on the home grid with 3 or 4 missions."""

    model_config = ConfigDict(extra="forbid", strict=True)

    week_id: str = Field(min_length=1, max_length=64)
    week_number: int = Field(ge=1)
    title: str = Field(min_length=2, max_length=120)
    topic: str = Field(min_length=2, max_length=80)
    summary: str = Field(min_length=4, max_length=220)
    algorithm: str = Field(min_length=1, max_length=64)
    chapter_id: str = Field(min_length=1, max_length=64)
    completed_count: int = Field(ge=0, le=4)
    total_missions: int = Field(default=3, ge=3, le=4)
    locked: bool = False
    unlock_hint: Optional[str] = None
    story_quest: str = ""
    vault_wing: str = ""
    story_image: str = "/story/week-6-heap-spire.png"
    story_image_alt: str = "Glitch Vault wing scene"
    is_custom: bool = False
    is_custom_warmup: bool = False
    regeneration_count: int = Field(default=0, ge=0)
    pending_regeneration: bool = False
    adaptation_mode: Literal["none", "add_alex_drill", "regenerate_week"] = "none"
    weakness_focus_note: Optional[str] = None
    week_weaknesses: list[WeaknessLogEntrySchema] = Field(default_factory=list)
    demo_teach_option_id: Optional[str] = None
    demo_teach_sample: Optional[str] = None
    missions: list[SimpleMissionSchema] = Field(min_length=3, max_length=4)
    warmup_prompt: str = Field(min_length=3, max_length=240)
    warmup_code_lines: list[str]
    warmup_options: list[PatchConditionOptionSchema]
    warmup_tests: list[str]
    teach_puzzle: TeachPuzzleSchema


class WeeksOverviewResponse(BaseModel):
    """All course weeks shown on Screen 1 with per-week 3-mission progress."""

    model_config = ConfigDict(extra="forbid", strict=True)

    course: str = Field(min_length=2, max_length=160)
    learner: LearnerProfileSummarySchema
    storage_mode: Literal["dynamodb", "memory"]
    s3_ready: bool
    weeks: list[SimpleWeekSchema]
    recommended_week_id: str = Field(min_length=1, max_length=64)
    storyline_title: str = "Escape the Glitch Vault"
    monster_name: str = "The Off-by-One Glitch Hound"
    monster_distance: int = Field(default=65, ge=0, le=100)
    monster_caught: bool = False
    escape_challenge: Optional[EscapeChallengeSchema] = None
    escaped_vault: bool = False
    updated_at_utc: str = Field(min_length=10, max_length=64)


class WarmupSubmitRequest(BaseModel):
    """Submission for Mission 1 (Warmup rule check) on a specific week."""

    model_config = ConfigDict(extra="forbid")

    learner_id: str = Field(default="student_a", min_length=1, max_length=64)
    selected_condition_id: str = Field(min_length=1, max_length=64)


class WarmupSubmitResponse(BaseModel):
    """Deterministic Python test result for Mission 1 Warmup."""

    model_config = ConfigDict(extra="forbid", strict=True)

    week_id: str
    passed: bool
    test_results: list[PatchTestCaseResult]
    feedback: str
    completed_missions: list[str]
    monster_distance: int = Field(default=65, ge=0, le=100)
    monster_caught: bool = False
    mistake_count: int = Field(default=0, ge=0)
    solution_revealed: bool = False
    solution_summary: Optional[str] = None
    trace_id: str


class RegenerateWeekRequest(BaseModel):
    """Request to confirm and apply Dreamer week regeneration."""

    model_config = ConfigDict(extra="forbid")

    learner_id: str = Field(default="student_a", min_length=1, max_length=64)


class RegenerateWeekResponse(BaseModel):
    """Result after resetting a week and regenerating all 3 missions around logged weaknesses."""

    model_config = ConfigDict(extra="forbid", strict=True)

    week_id: str
    regenerated_round: int = Field(ge=1)
    chapter_id: str
    algorithm: str
    targeted_weakness_label: str
    message: str


class NoteSearchMatchSchema(BaseModel):
    """One matched note snippet returned by the search_notes RAG tool."""

    model_config = ConfigDict(extra="forbid", strict=True)

    note_id: str
    title: str
    topic: Optional[str] = None
    snippet: str
    score: int = Field(ge=0)


class NoteSearchResponse(BaseModel):
    """Results from searching a learner's stored lecture notes."""

    model_config = ConfigDict(extra="forbid", strict=True)

    learner_id: str
    query: str
    matches: list[NoteSearchMatchSchema]


class AgentTraceEntrySchema(BaseModel):
    """One logged step of the Reply Agent Orchestrator (plan -> act -> observe)."""

    model_config = ConfigDict(extra="forbid", strict=True)

    trace_id: str = Field(min_length=1, max_length=64)
    timestamp_utc: str = Field(min_length=10, max_length=64)
    learner_id: str = Field(min_length=1, max_length=64)
    action: str = Field(min_length=2, max_length=64)
    plan: str = Field(min_length=3, max_length=240)
    tool_used: str = Field(min_length=2, max_length=80)
    guardrail_triggered: bool
    outcome: str = Field(min_length=3, max_length=240)
    step_count: int = Field(ge=1, le=20)
    step_budget: int = Field(ge=1, le=20)


class AgentTracesResponse(BaseModel):
    """Observability payload exposing Reply tools, prompts, and recent traces."""

    model_config = ConfigDict(extra="forbid", strict=True)

    learner_id: str
    tools: list[dict[str, str]]
    prompts: list[str]
    traces: list[AgentTraceEntrySchema]
