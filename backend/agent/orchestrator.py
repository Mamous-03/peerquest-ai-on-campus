"""Reply-aligned Agent Orchestrator (plan -> act -> observe) with trace logs."""

from typing import Any, Optional
import uuid

from backend.agent.bedrock_client import PeerQuestBedrockClient
from backend.grading.guardrails import (
    enforce_peer_output,
    is_prompt_injection,
    prompt_injection_refusal,
    sanitize_text,
)
from backend.contracts.schemas import (
    AgentTraceEntrySchema,
    BlindSpotSchema,
    CustomTeachSpecSchema,
    CustomWarmupSchema,
    DreamBlueprintSchema,
    PatchTestCaseResult,
    PeerResponseSchema,
    PrunedLogSchema,
    VerifierResultSchema,
)
from backend.persistence.storage import PeerQuestStore, utc_now_iso
from backend.grading.tools import grade_answer, run_tests, search_notes
from backend.grading.verifier import can_peer_concede

DEFAULT_STEP_BUDGET = 6


class AgentOrchestrator:
    """Coordinates plan -> act -> observe loops across tools, LLM, guardrails, and memory."""

    def __init__(
        self,
        store: PeerQuestStore,
        llm: PeerQuestBedrockClient,
        step_budget: int = DEFAULT_STEP_BUDGET,
    ) -> None:
        self.store = store
        self.llm = llm
        self.step_budget = step_budget

    def record_trace(
        self,
        *,
        learner_id: str,
        action: str,
        plan: str,
        tool_used: str,
        guardrail_triggered: bool,
        outcome: str,
        step_count: int = 1,
    ) -> AgentTraceEntrySchema:
        """Persist one structured trace entry for evaluation and auditing."""
        entry = AgentTraceEntrySchema(
            trace_id=f"trace-{uuid.uuid4().hex[:10]}",
            timestamp_utc=utc_now_iso(include_microseconds=True),
            learner_id=learner_id,
            action=action[:64],
            plan=plan[:240],
            tool_used=tool_used[:80],
            guardrail_triggered=guardrail_triggered,
            outcome=outcome[:240],
            step_count=min(self.step_budget, max(1, step_count)),
            step_budget=self.step_budget,
        )
        self.store.append_agent_trace(learner_id, entry.model_dump())
        return entry

    def run_warmup(
        self,
        *,
        learner_id: str,
        week_id: str,
        algorithm: str,
        selected_condition_id: str,
    ) -> tuple[bool, list[Any], list[str], AgentTraceEntrySchema]:
        """Plan -> Act -> Observe for Mission 1 Warmup rule check."""
        passed, test_results, mistakes = grade_answer(
            "warmup",
            algorithm=algorithm,
            selected_condition_id=selected_condition_id,
        )
        outcome = (
            f"Passed all {len(test_results)} Python checks for {week_id}."
            if passed
            else f"Failed warmup rule check on {week_id}."
        )
        trace = self.record_trace(
            learner_id=learner_id,
            action="warmup_check",
            plan=f"Plan: grade warmup rule '{selected_condition_id}' against Python tests.",
            tool_used="grade_answer + run_tests",
            guardrail_triggered=not passed,
            outcome=outcome,
            step_count=2,
        )
        return passed, test_results, mistakes, trace

    def run_custom_warmup(
        self,
        *,
        learner_id: str,
        week_id: str,
        custom_warmup: CustomWarmupSchema,
        selected_condition_id: str,
    ) -> tuple[bool, list[PatchTestCaseResult], list[str], AgentTraceEntrySchema]:
        """Plan -> Act -> Observe for slide-grounded custom Mission 1 Warmup check."""
        valid_ids = {opt.condition_id for opt in custom_warmup.options}
        chosen_id = selected_condition_id.strip()
        passed = chosen_id == custom_warmup.correct_option_id

        test_results = [
            PatchTestCaseResult(
                label=chk.label,
                passed=passed,
                actual_text=chk.pass_note if passed else chk.fail_note,
                expected_text=chk.expected_rule,
            )
            for chk in custom_warmup.checks
        ]
        mistakes: list[str] = []
        if chosen_id not in valid_ids:
            mistakes.append("Select one of the listed options before checking your answer.")
        elif not passed:
            first_fail_note = custom_warmup.checks[0].fail_note if custom_warmup.checks else "This option misses an edge case."
            mistakes.append(
                f"That choice did not pass the rule checks: {first_fail_note} Compare the options against the summary above and try again."
            )

        trace = self.record_trace(
            learner_id=learner_id,
            action="warmup_check",
            plan=f"Plan: grade slide warmup rule '{chosen_id}' for {week_id}.",
            tool_used="grade_answer",
            guardrail_triggered=not passed,
            outcome=(
                f"Passed all {len(test_results)} slide checks for {week_id}."
                if passed
                else f"Slide warmup failed on {week_id}."
            ),
            step_count=2,
        )
        return passed, test_results, mistakes, trace

    def run_peer_chat(
        self,
        *,
        learner_id: str,
        chapter_title: str,
        code_lines: list[str],
        student_message: str,
        conviction_pct: int,
        counterexample_broken: bool,
        flaw_resolved: bool,
        demo_mode: bool = False,
    ) -> tuple[PeerResponseSchema, str, str, AgentTraceEntrySchema]:
        """Plan -> Act -> Observe for Ask Alex chat with injection guardrails and RAG notes."""
        clean_msg = sanitize_text(student_message, max_length=600)
        expected_stance = (
            "convinced"
            if flaw_resolved
            else ("defensive" if counterexample_broken else "confident")
        )

        if is_prompt_injection(clean_msg):
            refusal = prompt_injection_refusal(
                0 if flaw_resolved else conviction_pct, stance=expected_stance
            )
            trace = self.record_trace(
                learner_id=learner_id,
                action="peer_chat",
                plan="Plan: screen input -> retrieve notes -> generate Alex reply.",
                tool_used="guardrails.is_prompt_injection",
                guardrail_triggered=True,
                outcome="Blocked prompt-override attempt; concession stayed locked.",
                step_count=1,
            )
            return refusal, "demo_fallback", "input-guardrail", trace

        matches = search_notes(self.store, learner_id, f"{chapter_title} {clean_msg}", limit=2)
        note_snippets = [f"{m['title']}: {m['snippet']}" for m in matches]

        resp, ai_source, model_id = self.llm.generate_peer_chat(
            chapter_title=chapter_title,
            code_lines=code_lines,
            student_message=clean_msg,
            conviction_pct=conviction_pct,
            counterexample_broken=counterexample_broken,
            flaw_resolved=flaw_resolved,
            note_snippets=note_snippets,
            demo_mode=demo_mode,
        )
        enforced = enforce_peer_output(
            resp,
            conviction_pct=0 if flaw_resolved else conviction_pct,
            conceded=flaw_resolved,
            stance=expected_stance,
        )
        trace = self.record_trace(
            learner_id=learner_id,
            action="peer_chat",
            plan=f"Plan: check guardrails, search {len(note_snippets)} note(s), reply as Alex.",
            tool_used="search_notes + llm" if note_snippets else "llm",
            guardrail_triggered=not flaw_resolved,
            outcome=f"Alex replied ({enforced.stance}, source={ai_source}).",
            step_count=3 if note_snippets else 2,
        )
        return enforced, ai_source, model_id, trace

    def run_verify(
        self,
        *,
        learner_id: str,
        chapter_title: str,
        algorithm: str,
        bug_line: int,
        excuse_quote: str,
        arr: list[int],
        target: Optional[int],
        run_fixed_version: bool,
        conviction_pct: int,
        demo_mode: bool = False,
    ) -> tuple[VerifierResultSchema, bool, PeerResponseSchema, str, str, AgentTraceEntrySchema]:
        """Plan -> Act -> Observe for Python Code Verifier + non-concession guardrail."""
        verifier_result = run_tests(
            algorithm=algorithm,
            arr=arr,
            target=target,
            run_fixed_version=run_fixed_version,
        )
        concede_allowed = can_peer_concede(verifier_result)

        if run_fixed_version and verifier_result.valid_input:
            peer_response = PeerResponseSchema(
                message=(
                    f"Re-ran your test on the fixed v2 code: output {verifier_result.actual_text} "
                    f"matches expected {verifier_result.expected_text}."
                ),
                stance="convinced",
                conviction_pct=0,
                conceded=True,
                guardrail_note="Fixed v2 re-verification passed.",
                follow_up_prompt="Run Dreamer consolidation in Mission 3.",
            )
            trace = self.record_trace(
                learner_id=learner_id,
                action="verify_recheck",
                plan="Plan: re-run fixed code on counterexample.",
                tool_used="run_tests",
                guardrail_triggered=False,
                outcome=f"Fixed code passed ({verifier_result.actual_text}).",
                step_count=1,
            )
            return verifier_result, False, peer_response, "demo_fallback", "deterministic-recheck", trace

        next_conviction = 45 if concede_allowed else max(conviction_pct, 80)
        peer_response, ai_source, model_id = self.llm.generate_verifier_reaction(
            chapter_title=chapter_title,
            bug_line=bug_line,
            verifier_result=verifier_result,
            excuse_quote=excuse_quote,
            conviction_pct=next_conviction,
            demo_mode=demo_mode,
        )
        enforced = enforce_peer_output(
            peer_response,
            conviction_pct=next_conviction,
            conceded=False,
            stance="defensive" if concede_allowed else "confident",
        )
        trace = self.record_trace(
            learner_id=learner_id,
            action="verify_counterexample",
            plan="Plan: run Python verifier -> check concession guardrail -> reply.",
            tool_used="run_tests + llm",
            guardrail_triggered=not concede_allowed,
            outcome=(
                f"Bug confirmed ({verifier_result.actual_text} vs {verifier_result.expected_text}); pushback started."
                if concede_allowed
                else "Test passed or rejected; guardrail blocked concession."
            ),
            step_count=3,
        )
        return verifier_result, concede_allowed, enforced, ai_source, model_id, trace

    def run_teach(
        self,
        *,
        learner_id: str,
        concept_title: str,
        alex_question: str,
        algorithm: str,
        selected_option_id: str,
        student_explanation: str,
        custom_teach: Optional[CustomTeachSpecSchema] = None,
        demo_mode: bool = False,
    ) -> tuple[bool, bool, bool, list[str], list[str], PeerResponseSchema, str, str, AgentTraceEntrySchema]:
        """Plan -> Act -> Observe for Mission 3 concept check + RAG notes + Alex reply."""
        clean_expl = sanitize_text(student_explanation, max_length=600)
        if is_prompt_injection(clean_expl):
            refusal = prompt_injection_refusal(85, stance="reinforced_bug")
            trace = self.record_trace(
                learner_id=learner_id,
                action="teach_concept",
                plan="Plan: check input -> grade rule -> call Alex.",
                tool_used="guardrails.is_prompt_injection",
                guardrail_triggered=True,
                outcome="Blocked prompt-override attempt in explanation.",
                step_count=1,
            )
            return (
                False,
                False,
                False,
                [],
                ["Prompt guardrail blocked non-concept instruction."],
                refusal,
                "demo_fallback",
                "input-guardrail",
                trace,
            )

        if custom_teach is not None:
            valid_opts = {opt.option_id for opt in custom_teach.options}
            option_correct = selected_option_id == custom_teach.correct_option_id
            lowered = " ".join(clean_expl.lower().split())
            matched_concepts = [
                kw for kw in custom_teach.expected_keywords if kw.lower() in lowered
            ]
            explanation_clear = len(clean_expl) >= 15 and (
                len(matched_concepts) >= 1 or len(clean_expl) >= 28
            )
            mistakes: list[str] = []
            if selected_option_id not in valid_opts:
                mistakes.append("Select one of the listed rule options before checking with Alex.")
            elif not option_correct:
                mistakes.append(
                    "That rule still fails on edge cases. Pick the option that keeps the core rule true on every step."
                )
            if not explanation_clear:
                mistakes.append(
                    "Add one clear sentence explaining what the rule checks and what goes wrong if you skip it."
                )
            passed = option_correct and explanation_clear
        else:
            passed, option_correct, explanation_clear, matched_concepts, mistakes = grade_answer(
                "teach",
                algorithm=algorithm,
                selected_option_id=selected_option_id,
                student_explanation=clean_expl,
            )
        matches = search_notes(self.store, learner_id, f"{concept_title} {clean_expl}", limit=2)
        note_snippets = [f"{m['title']}: {m['snippet']}" for m in matches]

        peer_response, ai_source, model_id = self.llm.generate_teach_reaction(
            concept_title=concept_title,
            alex_question=alex_question,
            student_explanation=clean_expl,
            passed=passed,
            option_correct=option_correct,
            matched_concepts=matched_concepts,
            note_snippets=note_snippets,
            demo_mode=demo_mode,
        )
        trace = self.record_trace(
            learner_id=learner_id,
            action="teach_concept",
            plan="Plan: grade concept rule + explanation, search notes, reply as Alex.",
            tool_used="grade_answer + search_notes + llm" if note_snippets else "grade_answer + llm",
            guardrail_triggered=not passed,
            outcome=(
                "Concept explanation passed; Alex convinced."
                if passed
                else "Explanation incomplete or wrong rule picked."
            ),
            step_count=3,
        )
        return (
            passed,
            option_correct,
            explanation_clear,
            matched_concepts,
            mistakes,
            peer_response,
            ai_source,
            model_id,
            trace,
        )

    def run_dream(
        self,
        *,
        learner_id: str,
        learner_name: str,
        current_chapter_title: str,
        outcome_branch: str,
        unlocked_chapter_id: str,
        unlocked_chapter_slug: str,
        next_chapter_title: str,
        pruned_logs: list[PrunedLogSchema],
        retained_events: list[str],
        active_blind_spots: list[BlindSpotSchema],
        recommended_focus: str,
        weakness_summary: Optional[list[str]] = None,
        adaptation_summary: Optional[str] = None,
        demo_mode: bool = False,
    ) -> tuple[DreamBlueprintSchema, str, str, AgentTraceEntrySchema]:
        """Plan -> Act -> Observe for Dreamer memory cleanup and review scheduling."""
        blueprint, ai_source, model_id = self.llm.generate_dream_blueprint(
            learner_name=learner_name,
            current_chapter_title=current_chapter_title,
            outcome_branch=outcome_branch,
            unlocked_chapter_id=unlocked_chapter_id,
            unlocked_chapter_slug=unlocked_chapter_slug,
            next_chapter_title=next_chapter_title,
            pruned_logs=pruned_logs,
            retained_events=retained_events,
            active_blind_spots=active_blind_spots,
            recommended_focus=recommended_focus,
            weakness_summary=weakness_summary,
            adaptation_summary=adaptation_summary,
            demo_mode=demo_mode,
        )
        trace = self.record_trace(
            learner_id=learner_id,
            action="schedule_review",
            plan=f"Plan: prune {len(pruned_logs)} stale log(s) and schedule next study week.",
            tool_used="schedule_review + llm",
            guardrail_triggered=True,
            outcome=f"Branch '{outcome_branch}' scheduled '{next_chapter_title}'.",
            step_count=4,
        )
        return blueprint, ai_source, model_id, trace
