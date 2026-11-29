export const API_BASE =
  process.env.NEXT_PUBLIC_API_BASE_URL?.replace(/\/+$/, "") ||
  "http://localhost:8000";

export type LearnerId = "student_a" | "student_b";

export interface HealthResponse {
  status: "ok";
  service: string;
  region: string;
  primary_model: string;
  fast_model: string;
  dynamodb_table: string;
  s3_bucket: string;
  bedrock_configured: boolean;
  chapters_loaded: number;
  active_sessions: number;
  storage_mode: "dynamodb" | "memory";
  s3_ready: boolean;
  llm_provider: "bedrock" | "openrouter";
  openrouter_configured: boolean;
  openrouter_model: string;
}

export interface LearnerProfileSummary {
  learner_id: string;
  display_name: string;
  role_label: string;
  description: string;
  recommended_path: "hold_firm" | "fold_to_peer";
  initial_mastery: Record<string, number>;
}

export interface PatchConditionOption {
  condition_id: string;
  code: string;
}

export interface PatchTestCaseResult {
  label: string;
  passed: boolean;
  actual_text: string;
  expected_text: string;
}

export interface TeachOption {
  option_id: string;
  label: string;
}

export interface TeachPuzzle {
  mission_id: string;
  algorithm: string;
  concept_title: string;
  alex_question: string;
  alex_misconception: string;
  options: TeachOption[];
  explanation_prompt: string;
  min_explanation_chars: number;
}

export interface WeaknessLogEntry {
  week_id: string;
  mission_key: "m1" | "m2" | "m3" | "m4_drill";
  weakness_code: string;
  label: string;
  count: number;
  cycle_count: number;
  passed_mission: boolean;
  last_detail: string;
  last_seen_utc: string;
}

export interface DreamAdaptation {
  action: "none" | "add_alex_drill" | "regenerate_week";
  week_id: string;
  target_chapter_id: string;
  target_algorithm: string;
  targeted_weakness_code?: string | null;
  targeted_weakness_label?: string | null;
  total_mistakes_considered: number;
  regenerated_round: number;
  pending_regeneration?: boolean;
  reason: string;
}

export interface SimpleMission {
  mission_number: number;
  mission_key: "m1" | "m2" | "m3" | "m4_drill";
  kind: "warmup" | "bug_hunt" | "teach_dream" | "weakness_drill";
  title: string;
  summary: string;
  tool_label: string;
  completed: boolean;
  auto_solved?: boolean;
  mistake_count?: number;
  locked?: boolean;
  unlock_hint?: string | null;
  quest_title?: string;
  story_beat?: string;
  chapter_id: string;
  algorithm: string;
}

export interface SimpleWeek {
  week_id: string;
  week_number: number;
  title: string;
  topic: string;
  summary: string;
  algorithm: string;
  chapter_id: string;
  completed_count: number;
  total_missions: number;
  locked?: boolean;
  unlock_hint?: string | null;
  story_quest?: string;
  vault_wing?: string;
  story_image?: string;
  story_image_alt?: string;
  is_custom: boolean;
  is_custom_warmup?: boolean;
  regeneration_count?: number;
  pending_regeneration?: boolean;
  adaptation_mode?: "none" | "add_alex_drill" | "regenerate_week";
  weakness_focus_note?: string | null;
  week_weaknesses?: WeaknessLogEntry[];
  demo_teach_option_id?: string | null;
  demo_teach_sample?: string | null;
  missions: SimpleMission[];
  warmup_prompt: string;
  warmup_code_lines: string[];
  warmup_options: PatchConditionOption[];
  warmup_tests: string[];
  teach_puzzle: TeachPuzzle;
}

export interface EscapeChallenge {
  challenge_id: string;
  week_id: string;
  algorithm: string;
  targeted_weakness_code: string;
  targeted_weakness_label: string;
  weakness_evidence: string;
  title: string;
  story_prompt: string;
  code_lines: string[];
  options: PatchConditionOption[];
  test_descriptions: string[];
}

export interface EscapeSubmitResponse {
  learner_id: string;
  challenge_id: string;
  passed: boolean;
  escaped: boolean;
  monster_distance: number;
  monster_caught: boolean;
  test_results: PatchTestCaseResult[];
  feedback: string;
  trace_id: string;
}

export interface WeeksOverviewResponse {
  course: string;
  learner: LearnerProfileSummary;
  storage_mode: "dynamodb" | "memory";
  s3_ready: boolean;
  weeks: SimpleWeek[];
  recommended_week_id: string;
  storyline_title?: string;
  monster_name?: string;
  monster_distance?: number;
  monster_caught?: boolean;
  escape_challenge?: EscapeChallenge | null;
  escaped_vault?: boolean;
  updated_at_utc: string;
}

export interface WarmupSubmitResponse {
  week_id: string;
  passed: boolean;
  test_results: PatchTestCaseResult[];
  feedback: string;
  completed_missions: string[];
  monster_distance?: number;
  monster_caught?: boolean;
  mistake_count?: number;
  solution_revealed?: boolean;
  solution_summary?: string | null;
  trace_id: string;
}

export interface RegenerateWeekResponse {
  week_id: string;
  regenerated_round: number;
  chapter_id: string;
  algorithm: string;
  targeted_weakness_label: string;
  message: string;
}

export interface PresetCase {
  label: string;
  array: number[];
  target: number | null;
  expected_to_break: boolean;
}

export interface PublicChapter {
  chapter_id: string;
  slug: string;
  aliases: string[];
  chapter_number: number;
  title: string;
  room_name: string;
  unlock_condition: string;
  difficulty: string;
  algorithm: string;
  requires_target: boolean;
  goal: string;
  alex_intro: string;
  mastery_skill_key: string;
  code_lines: string[];
  concept_tools: string[];
  quick_reasons: Record<string, string>;
  presets: PresetCase[];
  total_hints: number;
  mission_brief?: string | null;
  practical_example?: string | null;
  week_number: number;
  week_title: string;
  mission_number: number;
}

export interface PeerResponse {
  message: string;
  stance: "confident" | "skeptical" | "defensive" | "convinced" | "reinforced_bug";
  conviction_pct: number;
  conceded: boolean;
  guardrail_note: string;
  follow_up_prompt?: string | null;
}

export interface SessionState {
  session_id: string;
  learner_id: string;
  chapter_id: string;
  chapter_slug: string;
  step_stage: number;
  conviction_pct: number;
  pinned_line?: number | null;
  pin_verified: boolean;
  false_positives: number;
  mission_mistakes?: number;
  counterexample_broken: boolean;
  pushback_active: boolean;
  pushback_action?: "hold_firm" | "fold_to_peer" | "surface_guess" | null;
  code_fixed: boolean;
  room_unlocked: boolean;
  flaw_resolved: boolean;
  hints_revealed: number;
  blind_spots: string[];
  mastery: Record<string, number>;
  code_lines: string[];
}

export interface VerifierResult {
  algorithm: string;
  valid_input: boolean;
  error?: string | null;
  input_array: number[];
  target?: number | null;
  run_fixed_version: boolean;
  actual_text: string;
  expected_text: string;
  passed_buggy_code: boolean;
  bug_confirmed: boolean;
  reference_valid: boolean;
  steps_executed: number;
  step_budget: number;
  budget_exceeded: boolean;
  trace: string[];
}

export interface PushbackOption {
  action: "hold_firm" | "fold_to_peer" | "surface_guess";
  badge: string;
  title: string;
  sample_reply: string;
}

export interface HintStep {
  step: number;
  kind: "narrow_lines" | "failing_test_hint" | "concept_card";
  title: string;
  text: string;
}

export interface StartSessionResponse {
  session: SessionState;
  chapter: PublicChapter;
  learner: LearnerProfileSummary;
  alex_message: string;
}

export interface PinResponse {
  session: SessionState;
  pin_correct: boolean;
  diagnosis_quality: "sharp" | "vague" | "wrong_line";
  concept_tool_matched: boolean;
  mistake_count?: number;
  solution_revealed?: boolean;
  solution_summary?: string | null;
  monster_distance?: number;
  monster_caught?: boolean;
  peer_response: PeerResponse;
}

export interface VerifyResponse {
  session: SessionState;
  verifier_result: VerifierResult;
  guardrail_blocked_concession: boolean;
  pushback_triggered: boolean;
  pushback_excuse?: string | null;
  pushback_options: PushbackOption[];
  mistake_count?: number;
  solution_revealed?: boolean;
  solution_summary?: string | null;
  monster_distance?: number;
  monster_caught?: boolean;
  peer_response: PeerResponse;
}

export interface PushbackResponse {
  session: SessionState;
  action: "hold_firm" | "fold_to_peer" | "surface_guess";
  room_unlocked: boolean;
  flaw_resolved: boolean;
  blind_spot_logged?: string | null;
  recheck_result?: VerifierResult | null;
  monster_distance?: number;
  monster_caught?: boolean;
  mistake_count?: number;
  solution_revealed?: boolean;
  solution_summary?: string | null;
  week_unlocked_next?: string | null;
  peer_response: PeerResponse;
}

export interface HintResponse {
  session: SessionState;
  hint: HintStep;
  revealed_hints: HintStep[];
  hints_remaining: number;
}

export interface TeachMissionResponse {
  learner_id: string;
  mission_id: string;
  passed: boolean;
  option_correct: boolean;
  explanation_clear: boolean;
  matched_concepts: string[];
  mistakes_logged: string[];
  monster_distance?: number;
  monster_caught?: boolean;
  mistake_count?: number;
  solution_revealed?: boolean;
  solution_summary?: string | null;
  peer_response: PeerResponse;
  story_feedback: string;
}

export interface DreamStage {
  stage_number: number;
  name: string;
  status: "completed";
  summary: string;
}

export interface PrunedLog {
  log_id: string;
  original_text: string;
  reason_pruned: string;
}

export interface BlindSpot {
  code: string;
  label: string;
  severity: "high" | "medium" | "resolved";
  evidence: string;
}

export interface DreamBlueprint {
  schema_version: string;
  outcome_branch: "path_a_mastery" | "path_b_sycophancy" | "path_b_reinforcement";
  unlocked_chapter_id: string;
  unlocked_chapter_slug: string;
  next_chapter_title: string;
  rationale: string;
  stages: DreamStage[];
  pruned_logs: PrunedLog[];
  active_blind_spots: BlindSpot[];
  recommended_focus: string;
}

export interface DreamResponse {
  session: SessionState;
  raw_log_count: number;
  pruned_log_count: number;
  retained_log_count: number;
  blueprint: DreamBlueprint;
  unlocked_chapter: PublicChapter;
  weakness_logs?: WeaknessLogEntry[];
  adaptation?: DreamAdaptation | null;
  unlocked_next_week_id?: string | null;
  monster_distance?: number;
}

export interface DreamHistoryItem {
  dream_id: string;
  timestamp_utc: string;
  session_id: string;
  learner_id: string;
  chapter_id: string;
  blueprint: DreamBlueprint;
}

export interface LearnerProgressResponse {
  learner: LearnerProfileSummary;
  storage_mode: "dynamodb" | "memory";
  current_mastery: Record<string, number>;
  initial_mastery: Record<string, number>;
  mastery_delta: Record<string, number>;
  unlocked_chapters: string[];
  completed_chapters: string[];
  active_blind_spots: string[];
  sessions_completed: number;
  total_false_positives: number;
  total_hints_used: number;
  pushback_outcomes: Record<string, number>;
  recent_dreams: DreamHistoryItem[];
  weakness_logs?: WeaknessLogEntry[];
  updated_at_utc: string;
}

export interface ResetLearnerResponse {
  learner_id: string;
  reset_applied: boolean;
}

export interface NoteItem {
  note_id: string;
  learner_id: string;
  title: string;
  topic?: string | null;
  content: string;
  char_count: number;
  storage_backend: "s3" | "memory";
  created_at_utc: string;
}

export interface NotesListResponse {
  learner_id: string;
  storage_backend: "s3" | "memory";
  s3_bucket: string;
  total_notes: number;
  notes: NoteItem[];
}

export interface NoteSearchMatch {
  note_id: string;
  title: string;
  topic?: string | null;
  snippet: string;
  score: number;
}

export interface NoteSearchResponse {
  learner_id: string;
  query: string;
  matches: NoteSearchMatch[];
}

export interface GeneratedChapterRecord {
  chapter_id: string;
  week_label: string;
  theme: string;
  storyline: {
    chapter_title: string;
    storyline_hook: string;
  };
  parsed_summary: {
    slides_filename: string;
    slide_count: number;
    matched_algorithm: string;
  };
}

export interface AgentTraceEntry {
  trace_id: string;
  timestamp_utc: string;
  learner_id: string;
  action: string;
  plan: string;
  tool_used: string;
  guardrail_triggered: boolean;
  outcome: string;
  step_count: number;
  step_budget: number;
}

export interface AgentTracesResponse {
  learner_id: string;
  tools: { name: string; description: string }[];
  prompts: string[];
  traces: AgentTraceEntry[];
}

async function requestJson<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`${API_BASE}${path}`, {
      ...init,
      headers: {
        Accept: "application/json",
        ...(init?.body && !(init.body instanceof FormData)
          ? { "Content-Type": "application/json" }
          : {}),
        ...init?.headers,
      },
      cache: "no-store",
    });
  } catch (err) {
    const msg = err instanceof Error ? err.message : "Network error";
    throw new Error(
      `Cannot connect to backend at ${API_BASE} (${msg}). Run uvicorn backend.main:app --port 8000.`,
    );
  }

  if (!res.ok) {
    const errPayload = (await res.json().catch(() => null)) as { detail?: unknown } | null;
    const detail =
      errPayload && typeof errPayload.detail === "string"
        ? errPayload.detail
        : `HTTP ${res.status} ${res.statusText}`;
    throw new Error(detail);
  }

  return (await res.json()) as T;
}

export function fetchHealth() {
  return requestJson<HealthResponse>("/health");
}

export function fetchWeeks(learnerId: string) {
  return requestJson<WeeksOverviewResponse>(`/weeks/${encodeURIComponent(learnerId)}`);
}

export function submitWarmup(
  weekId: string,
  payload: { learner_id: string; selected_condition_id: string },
) {
  return requestJson<WarmupSubmitResponse>(
    `/weeks/${encodeURIComponent(weekId)}/warmup`,
    { method: "POST", body: JSON.stringify(payload) },
  );
}

export function regenerateWeek(
  weekId: string,
  payload: { learner_id: string },
) {
  return requestJson<RegenerateWeekResponse>(
    `/weeks/${encodeURIComponent(weekId)}/regenerate`,
    { method: "POST", body: JSON.stringify(payload) },
  );
}

export function submitEscapeChallenge(
  learnerId: string,
  payload: { challenge_id: string; selected_condition_id: string },
) {
  return requestJson<EscapeSubmitResponse>(
    `/learner/${encodeURIComponent(learnerId)}/escape/submit`,
    { method: "POST", body: JSON.stringify(payload) },
  );
}

export function fetchProgress(learnerId: string) {
  return requestJson<LearnerProgressResponse>(
    `/learner/${encodeURIComponent(learnerId)}/progress`,
  );
}

export function resetLearner(learnerId: string) {
  return requestJson<ResetLearnerResponse>(
    `/learner/${encodeURIComponent(learnerId)}/reset`,
    { method: "POST" },
  );
}

export function fetchNotes(learnerId: string) {
  return requestJson<NotesListResponse>(`/notes/${encodeURIComponent(learnerId)}`);
}

export function searchNotesApi(learnerId: string, query: string) {
  return requestJson<NoteSearchResponse>(
    `/notes/${encodeURIComponent(learnerId)}/search?q=${encodeURIComponent(query)}`,
  );
}

export function uploadNote(payload: {
  learner_id: string;
  title: string;
  topic?: string | null;
  content: string;
}) {
  return requestJson<NoteItem>("/notes/upload", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function deleteNote(learnerId: string, noteId: string) {
  return requestJson<{ deleted: boolean }>(
    `/notes/${encodeURIComponent(learnerId)}/${encodeURIComponent(noteId)}`,
    { method: "DELETE" },
  );
}

export function generateChapterFromUploads(formData: FormData) {
  return requestJson<GeneratedChapterRecord>("/chapters/generate", {
    method: "POST",
    body: formData,
  });
}

export function fetchAgentTraces(learnerId: string) {
  return requestJson<AgentTracesResponse>(
    `/agent/traces/${encodeURIComponent(learnerId)}`,
  );
}

export function startSession(payload: {
  learner_id: string;
  chapter_id: string;
  week_id?: string;
  mission_key?: "m2" | "m4_drill";
}) {
  return requestJson<StartSessionResponse>("/session/start", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function submitPin(payload: {
  session_id: string;
  line_number: number;
  concept_tool: string;
  reason: string;
  demo_mode?: boolean;
}) {
  return requestJson<PinResponse>("/session/pin", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function submitVerify(payload: {
  session_id: string;
  array: number[];
  target?: number | null;
  demo_mode?: boolean;
}) {
  return requestJson<VerifyResponse>("/session/verify", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function submitPushback(payload: {
  session_id: string;
  action: "hold_firm" | "fold_to_peer" | "surface_guess";
  student_response?: string;
  demo_mode?: boolean;
}) {
  return requestJson<PushbackResponse>("/session/pushback", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function requestHint(payload: { session_id: string }) {
  return requestJson<HintResponse>("/session/hint", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function submitTeachMission(payload: {
  learner_id: string;
  mission_id?: string;
  chapter_id?: string;
  week_id?: string;
  selected_option_id: string;
  student_explanation: string;
  demo_mode?: boolean;
}) {
  return requestJson<TeachMissionResponse>("/mission/teach", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function runDreamCycle(payload: { session_id: string; demo_mode?: boolean }) {
  return requestJson<DreamResponse>("/session/dream", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}
