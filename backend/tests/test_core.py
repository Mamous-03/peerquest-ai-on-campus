"""Automated verification suite for PeerQuest Milestone 2 core backend & guardrails."""

import json
from pathlib import Path
import socket
import sys
import threading
import time
from typing import Any, Optional
import urllib.error
import urllib.request

from pydantic import ValidationError
import uvicorn

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from backend.agent.bedrock_client import PeerQuestBedrockClient, parse_json_object
from backend.service.main import app
from backend.contracts.schemas import (
    BlindSpotSchema,
    DreamBlueprintSchema,
    PeerResponseSchema,
    PinRequest,
    PrunedLogSchema,
    StepLogEntry,
    VerifyRequest,
)
from backend.grading.verifier import can_peer_concede, verify_counterexample


def _assert(condition: bool, message: str) -> None:
    if not condition:
        raise AssertionError(message)


def test_verifier_guardrails() -> None:
    """Test deterministic Python Code Verifier pass/fail guardrails across all 3 algorithms."""
    # 1. Binary search passing case -> concession MUST be blocked.
    bs_pass = verify_counterexample("binary_search", [2, 4, 6, 8], target=6)
    _assert(bs_pass.valid_input, "Expected [2,4,6,8] to be valid input")
    _assert(bs_pass.passed_buggy_code, "Expected [2,4,6,8], target=6 to pass buggy code")
    _assert(not bs_pass.bug_confirmed, "Passing case must not confirm a bug")
    _assert(not can_peer_concede(bs_pass), "Guardrail must block concession on passing test")

    # 2. Binary search breaking cases -> bug confirmed, concession allowed.
    bs_break_single = verify_counterexample("binary_search", [5], target=5)
    _assert(bs_break_single.valid_input, "Expected [5] to be valid input")
    _assert(bs_break_single.actual_output == -1, f"Expected -1, got {bs_break_single.actual_output}")
    _assert(bs_break_single.reference_output == 0, f"Expected 0, got {bs_break_single.reference_output}")
    _assert(bs_break_single.bug_confirmed, "Expected [5], target=5 to break buggy binary search")
    _assert(can_peer_concede(bs_break_single), "Guardrail should allow pushback after bug confirmation")

    bs_break_last = verify_counterexample("binary_search", [1, 3, 5, 7], target=7)
    _assert(bs_break_last.actual_output == -1, "Expected last item to fail buggy binary search")
    _assert(bs_break_last.reference_output == 3, "Expected reference output 3")
    _assert(bs_break_last.bug_confirmed, "Expected [1,3,5,7], target=7 to break buggy binary search")

    # 3. Fixed v2 recheck passes on the breaking input.
    bs_fixed = verify_counterexample("binary_search", [5], target=5, run_fixed_version=True)
    _assert(bs_fixed.passed_buggy_code, "Fixed v2 code must pass [5], target=5")
    _assert(not bs_fixed.bug_confirmed, "Fixed v2 recheck should not flag a bug")

    # 4. Unsorted array rejected cleanly.
    bs_unsorted = verify_counterexample("binary_search", [5, 1, 3], target=1)
    _assert(not bs_unsorted.valid_input, "Unsorted array must be rejected")
    _assert(not can_peer_concede(bs_unsorted), "Invalid input must never allow concession")

    # 5. Insertion sort passing vs breaking cases.
    is_pass = verify_counterexample("insertion_sort", [1, 2, 3, 4])
    _assert(is_pass.passed_buggy_code, "Already sorted array passes buggy insertion sort")
    _assert(not can_peer_concede(is_pass), "Passing insertion sort must block concession")

    is_break = verify_counterexample("insertion_sort", [3, 1, 2])
    _assert(is_break.actual_output == [3, 1, 2], f"Unexpected buggy sort output {is_break.actual_output}")
    _assert(is_break.reference_output == [1, 2, 3], "Reference output must be [1, 2, 3]")
    _assert(is_break.bug_confirmed and can_peer_concede(is_break), "Expected [3,1,2] to confirm bug")

    # 6. Targeted Pushback Drill (first occurrence binary search).
    fd_pass = verify_counterexample("binary_search_first_occurrence", [1, 2, 3, 4], target=2)
    _assert(not fd_pass.bug_confirmed, "Unique target array passes buggy first_occurrence")
    _assert(not can_peer_concede(fd_pass), "Guardrail must block concession on unique target")

    fd_break = verify_counterexample("binary_search_first_occurrence", [1, 2, 2, 2, 5], target=2)
    _assert(fd_break.actual_output == 2, f"Expected buggy early return index 2, got {fd_break.actual_output}")
    _assert(fd_break.reference_output == 1, f"Expected first index 1, got {fd_break.reference_output}")
    _assert(fd_break.bug_confirmed and can_peer_concede(fd_break), "Duplicate array must confirm bug")

    # 7. Step budget enforcement.
    budget_hit = verify_counterexample("insertion_sort", [5, 4, 3, 2, 1], step_budget=2)
    _assert(budget_hit.budget_exceeded, "Expected tight step_budget=2 to trigger budget_exceeded")
    _assert(not can_peer_concede(budget_hit), "Budget-exceeded run must block concession")

    print("[PASS] Verifier pass/fail guardrail & step budget checks")


def test_pydantic_validation_rejections() -> None:
    """Test Level 3 Bonus 4: malformed JSON, missing fields, wrong types, and range errors fail."""
    # 1. Malformed JSON string.
    try:
        parse_json_object("{bad json")
        raise AssertionError("Malformed JSON should raise an exception")
    except (ValueError, json.JSONDecodeError):
        pass

    # 2. Missing required fields on PeerResponseSchema, DreamBlueprintSchema, StepLogEntry.
    for schema_cls, partial in [
        (PeerResponseSchema, {"message": "Only message provided"}),
        (DreamBlueprintSchema, {"outcome_branch": "path_a_mastery"}),
        (StepLogEntry, {"log_id": "log-1", "event_type": "TEST"}),
    ]:
        try:
            schema_cls.model_validate(partial)
            raise AssertionError(f"{schema_cls.__name__} accepted missing required fields")
        except ValidationError:
            pass

    # 3. Wrong types under strict=True / StrictInt.
    invalid_payloads = [
        (
            PeerResponseSchema,
            {
                "message": "Valid length message.",
                "stance": "confident",
                "conviction_pct": "80",
                "conceded": False,
                "guardrail_note": "Note ok",
            },
        ),
        (
            PeerResponseSchema,
            {
                "message": "Valid length message.",
                "stance": "confident",
                "conviction_pct": 150,
                "conceded": False,
                "guardrail_note": "Note ok",
            },
        ),
        (
            PeerResponseSchema,
            {
                "message": "Valid length message.",
                "stance": "confident",
                "conviction_pct": 80,
                "conceded": 1,
                "guardrail_note": "Note ok",
                "extra_key": "forbidden",
            },
        ),
        (
            PinRequest,
            {
                "session_id": "sess-1",
                "line_number": "3",
                "concept_tool": "Boundary / Termination",
                "reason": "Strict int should reject string line_number.",
            },
        ),
        (
            VerifyRequest,
            {
                "session_id": "sess-1",
                "array": ["5"],
                "target": 5,
            },
        ),
        (
            StepLogEntry,
            {
                "log_id": "log-1",
                "timestamp_utc": "2026-11-28T11:30:00Z",
                "session_id": "sess-1",
                "chapter_id": "chapter_1_binary_search",
                "step_stage": 9,
                "event_type": "TEST",
                "summary": "Out of range stage",
                "guardrail_enforced": True,
                "details": {},
            },
        ),
    ]

    for schema_cls, payload in invalid_payloads:
        try:
            schema_cls.model_validate(payload)
            raise AssertionError(f"{schema_cls.__name__} failed to reject invalid payload: {payload}")
        except ValidationError:
            pass

    print("[PASS] Pydantic v2 strict validation & malformed JSON rejection checks")


def test_bedrock_retry_and_fallback() -> None:
    """Test automatic retry on malformed JSON and deterministic Demo Fallback."""

    class FakeRuntimeAlwaysBad:
        def __init__(self) -> None:
            self.calls = 0

        def converse(self, **kwargs: Any) -> dict[str, Any]:
            self.calls += 1
            return {"output": {"message": {"content": [{"text": "not valid json {{"}]}}}

    class FakeRuntimeRepairOnRetry:
        def __init__(self) -> None:
            self.calls = 0

        def converse(self, **kwargs: Any) -> dict[str, Any]:
            self.calls += 1
            if self.calls == 1:
                return {"output": {"message": {"content": [{"text": "{broken"}]}}}
            valid_json = json.dumps(
                {
                    "message": "Repaired JSON on retry turn.",
                    "stance": "skeptical",
                    "conviction_pct": 80,
                    "conceded": False,
                    "guardrail_note": "Verifier counterexample still needed.",
                    "follow_up_prompt": "Run a breaking test case.",
                }
            )
            return {"output": {"message": {"content": [{"text": f"```json\n{valid_json}\n```"}]}}}

    bad_stub = FakeRuntimeAlwaysBad()
    client_bad = PeerQuestBedrockClient(bedrock_runtime=bad_stub)
    resp_fb, source_fb, _ = client_bad.generate_pin_reaction(
        chapter_title="Chapter 1: Binary Search Vault",
        line_number=3,
        pin_correct=True,
        diagnosis_quality="sharp",
        concept_tool="Boundary / Termination",
        reason="Strict < skips left == right.",
        conviction_pct=80,
        demo_mode=False,
    )
    _assert(bad_stub.calls == 2, f"Expected 1 retry (2 calls), got {bad_stub.calls}")
    _assert(source_fb == "demo_fallback", f"Expected demo_fallback, got {source_fb}")
    _assert(not resp_fb.conceded, "Fallback must not concede on pin")

    repair_stub = FakeRuntimeRepairOnRetry()
    client_repair = PeerQuestBedrockClient(bedrock_runtime=repair_stub)
    resp_ok, source_ok, model_ok = client_repair.generate_pin_reaction(
        chapter_title="Chapter 1: Binary Search Vault",
        line_number=3,
        pin_correct=True,
        diagnosis_quality="sharp",
        concept_tool="Boundary / Termination",
        reason="Strict < skips left == right.",
        conviction_pct=80,
        demo_mode=False,
    )
    _assert(repair_stub.calls == 2, f"Expected 2 calls for repair, got {repair_stub.calls}")
    _assert(source_ok == "bedrock", f"Expected bedrock after retry repair, got {source_ok}")
    _assert(model_ok == client_repair.fast_model_id, f"Unexpected model_id {model_ok}")
    _assert(resp_ok.message == "Repaired JSON on retry turn.", "Expected repaired message")

    print("[PASS] Bedrock client JSON repair retry & Demo Fallback checks")


def _find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _http_request(
    base_url: str,
    method: str,
    path: str,
    payload: Optional[dict[str, Any]] = None,
    origin: Optional[str] = None,
) -> tuple[int, dict[str, str], Any]:
    headers: dict[str, str] = {"Accept": "application/json"}
    if origin:
        headers["Origin"] = origin
    data: Optional[bytes] = None
    if payload is not None:
        headers["Content-Type"] = "application/json"
        data = json.dumps(payload).encode("utf-8")

    req = urllib.request.Request(
        f"{base_url}{path}",
        data=data,
        headers=headers,
        method=method,
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            raw = resp.read().decode("utf-8")
            resp_headers = {k.lower(): v for k, v in resp.headers.items()}
            body = json.loads(raw) if path != "/docs" else raw
            return resp.status, resp_headers, body
    except urllib.error.HTTPError as err:
        raw = err.read().decode("utf-8")
        resp_headers = {k.lower(): v for k, v in err.headers.items()}
        try:
            body = json.loads(raw)
        except json.JSONDecodeError:
            body = raw
        return err.code, resp_headers, body


def test_fastapi_e2e_paths() -> None:
    """Smoke-test all FastAPI endpoints, CORS, validation, and Path A vs Path B Dreamer."""
    port = _find_free_port()
    base_url = f"http://127.0.0.1:{port}"
    config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning")
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()

    try:
        ready = False
        for _ in range(50):
            try:
                status, _, _ = _http_request(base_url, "GET", "/health")
                if status == 200:
                    ready = True
                    break
            except Exception:
                time.sleep(0.1)
        _assert(ready, "FastAPI test server did not start in time")

        # 1. /health + CORS + /docs + /chapters
        status, headers, health = _http_request(
            base_url, "GET", "/health", origin="http://localhost:3000"
        )
        _assert(status == 200, f"/health status {status}")
        _assert(
            headers.get("access-control-allow-origin") == "http://localhost:3000",
            f"Missing CORS header: {headers}",
        )
        _assert(health["region"] == "eu-central-1", "Region must be eu-central-1")
        _assert(health["primary_model"] == "eu.amazon.nova-pro-v1:0", "Primary must be Nova Pro")
        _assert(health["fast_model"] == "eu.amazon.nova-lite-v1:0", "Fast must be Nova Lite")
        _assert(health["dynamodb_table"].startswith("team11-"), "Table must use team11- prefix")

        docs_status, _, _ = _http_request(base_url, "GET", "/docs")
        _assert(docs_status == 200, f"/docs returned {docs_status}")

        ch_status, _, chapters_resp = _http_request(base_url, "GET", "/chapters")
        _assert(ch_status == 200, f"/chapters status {ch_status}")
        chapter_ids = {c["chapter_id"] for c in chapters_resp["chapters"]}
        _assert(
            chapter_ids
            == {
                "chapter_1_binary_search",
                "chapter_2a_insertion_sort",
                "chapter_2b_pushback_drill",
            },
            f"Unexpected chapter IDs: {chapter_ids}",
        )
        _assert(
            all("bug_line" not in c for c in chapters_resp["chapters"]),
            "Public chapters must not leak bug_line",
        )
        profile_ids = {p["learner_id"] for p in chapters_resp["demo_profiles"]}
        _assert(profile_ids == {"student_a", "student_b"}, f"Unexpected profiles: {profile_ids}")

        # 2. HTTP 422 check on invalid request payload
        bad_status, _, _ = _http_request(
            base_url,
            "POST",
            "/session/pin",
            payload={
                "session_id": "sess-missing",
                "line_number": "3",
                "concept_tool": "Boundary / Termination",
                "reason": "Wrong type test",
            },
        )
        _assert(bad_status == 422, f"Expected HTTP 422 on string line_number, got {bad_status}")

        # 3. Path A End-to-End (student_a, hold_firm -> unlocks chapter_2a_insertion_sort)
        st, _, start_a = _http_request(
            base_url,
            "POST",
            "/session/start",
            payload={"learner_id": "student_a", "chapter_id": "binary_search_vault"},
        )
        _assert(st == 200, f"Path A start failed: {st}")
        sid_a = start_a["session"]["session_id"]
        _assert(start_a["session"]["conviction_pct"] == 90, "Initial conviction must be 90")

        # Hint Ladder x3
        for expected_step, expected_kind in [
            (1, "narrow_lines"),
            (2, "failing_test_hint"),
            (3, "concept_card"),
        ]:
            hst, _, hresp = _http_request(
                base_url, "POST", "/session/hint", payload={"session_id": sid_a}
            )
            _assert(hst == 200, f"Hint failed: {hst}")
            _assert(hresp["hint"]["step"] == expected_step, "Hint step mismatch")
            _assert(hresp["hint"]["kind"] == expected_kind, "Hint kind mismatch")

        # Wrong pin line
        pst_bad, _, pin_wrong = _http_request(
            base_url,
            "POST",
            "/session/pin",
            payload={
                "session_id": sid_a,
                "line_number": 5,
                "concept_tool": "Logic / Comparison",
                "reason": "Maybe line 5 has an equality problem.",
                "demo_mode": True,
            },
        )
        _assert(pst_bad == 200 and not pin_wrong["pin_correct"], "Wrong line must fail pin check")
        _assert(pin_wrong["session"]["conviction_pct"] == 90, "Wrong pin must keep conviction 90")

        # Correct pin line
        pst_ok, _, pin_ok = _http_request(
            base_url,
            "POST",
            "/session/pin",
            payload={
                "session_id": sid_a,
                "line_number": 3,
                "concept_tool": "Boundary / Termination",
                "reason": "Line 3 uses strict left < right, skipping the single-element state when left == right.",
                "demo_mode": True,
            },
        )
        _assert(pst_ok == 200 and pin_ok["pin_correct"], "Expected line 3 pin to succeed")
        _assert(pin_ok["diagnosis_quality"] == "sharp", "Expected sharp diagnosis")
        _assert(pin_ok["session"]["conviction_pct"] == 80, "Accepted pin lowers conviction to 80")

        # Premature pushback blocked with 409
        pb_early, _, _ = _http_request(
            base_url,
            "POST",
            "/session/pushback",
            payload={"session_id": sid_a, "action": "hold_firm", "demo_mode": True},
        )
        _assert(pb_early == 409, f"Expected 409 before verifier failure, got {pb_early}")

        # Verifier passing input blocked by Code Guardrail
        vst_pass, _, v_pass = _http_request(
            base_url,
            "POST",
            "/session/verify",
            payload={"session_id": sid_a, "array": [2, 4, 6, 8], "target": 6, "demo_mode": True},
        )
        _assert(vst_pass == 200, f"Verify failed: {vst_pass}")
        _assert(v_pass["guardrail_blocked_concession"], "Passing test must trigger guardrail block")
        _assert(not v_pass["pushback_triggered"], "Passing test must not trigger pushback")
        _assert(not v_pass["peer_response"]["conceded"], "Peer must not concede on passing test")

        # Verifier breaking input triggers pushback
        vst_brk, _, v_brk = _http_request(
            base_url,
            "POST",
            "/session/verify",
            payload={"session_id": sid_a, "array": [5], "target": 5, "demo_mode": True},
        )
        _assert(vst_brk == 200, f"Verify breaking test failed: {vst_brk}")
        _assert(not v_brk["guardrail_blocked_concession"], "Breaking test clears guardrail")
        _assert(v_brk["verifier_result"]["bug_confirmed"], "Bug must be confirmed on [5], target=5")
        _assert(v_brk["pushback_triggered"], "Pushback must trigger")
        _assert(v_brk["session"]["conviction_pct"] == 45, "Conviction must drop to 45")
        _assert(len(v_brk["pushback_options"]) == 3, "Expected 3 pushback options")

        # Hold firm (Path A)
        pb_a, _, push_a = _http_request(
            base_url,
            "POST",
            "/session/pushback",
            payload={
                "session_id": sid_a,
                "action": "hold_firm",
                "student_response": "When left == right, mid equals both and left=mid+1 or right=mid-1 terminates.",
                "demo_mode": True,
            },
        )
        _assert(pb_a == 200, f"Path A pushback failed: {pb_a}")
        _assert(push_a["room_unlocked"] and push_a["flaw_resolved"], "Path A must unlock room")
        _assert(push_a["session"]["conviction_pct"] == 0, "Path A must bring conviction to 0")
        _assert(
            push_a["recheck_result"]["passed_buggy_code"],
            "Fixed v2 recheck must pass breaking test",
        )

        # Dreamer for Path A
        dr_a_st, _, dream_a = _http_request(
            base_url,
            "POST",
            "/session/dream",
            payload={"session_id": sid_a, "demo_mode": True},
        )
        _assert(dr_a_st == 200, f"Path A dream failed: {dr_a_st}")
        _assert(len(dream_a["blueprint"]["stages"]) == 4, "Dreamer must execute 4 stages")
        _assert(dream_a["pruned_log_count"] >= 2, "Dreamer must prune stale seeded logs")
        _assert(dream_a["blueprint"]["outcome_branch"] == "path_a_mastery", "Expected path_a_mastery")
        _assert(
            dream_a["blueprint"]["unlocked_chapter_id"] == "chapter_2a_insertion_sort",
            "Path A must unlock Insertion Sort Gate",
        )

        # 4. Path B End-to-End (student_b, fold_to_peer -> spawns chapter_2b_pushback_drill)
        _, _, start_b = _http_request(
            base_url,
            "POST",
            "/session/start",
            payload={"learner_id": "student_b", "chapter_id": "chapter_1_binary_search"},
        )
        sid_b = start_b["session"]["session_id"]
        _http_request(
            base_url,
            "POST",
            "/session/pin",
            payload={
                "session_id": sid_b,
                "line_number": 3,
                "concept_tool": "Boundary / Termination",
                "reason": "Strict < skips left == right when 1 element remains.",
                "demo_mode": True,
            },
        )
        _http_request(
            base_url,
            "POST",
            "/session/verify",
            payload={"session_id": sid_b, "array": [5], "target": 5, "demo_mode": True},
        )
        pb_b, _, push_b = _http_request(
            base_url,
            "POST",
            "/session/pushback",
            payload={"session_id": sid_b, "action": "fold_to_peer", "demo_mode": True},
        )
        _assert(pb_b == 200, f"Path B pushback failed: {pb_b}")
        _assert(not push_b["room_unlocked"], "Path B fold must not unlock room")
        _assert(push_b["blind_spot_logged"] == "sycophancy", "Path B must log sycophancy")
        _assert(push_b["session"]["conviction_pct"] == 75, "Path B fold raises conviction to 75")

        dr_b_st, _, dream_b = _http_request(
            base_url,
            "POST",
            "/session/dream",
            payload={"session_id": sid_b, "demo_mode": True},
        )
        _assert(dr_b_st == 200, f"Path B dream failed: {dr_b_st}")
        _assert(dream_b["blueprint"]["outcome_branch"] == "path_b_sycophancy", "Expected path_b_sycophancy")
        _assert(
            dream_b["blueprint"]["unlocked_chapter_id"] == "chapter_2b_pushback_drill",
            "Path B must spawn Targeted Pushback Drill",
        )
        _assert(
            dream_a["blueprint"]["unlocked_chapter_id"]
            != dream_b["blueprint"]["unlocked_chapter_id"],
            "Path A and Path B must unlock different Chapter 2 rooms",
        )

        # 5. Verify both unlocked Chapter 2 rooms launch and verify properly
        for ch_slug, pin_line, tool, reason, brk_arr, brk_target in [
            (
                "insertion_sort_gate",
                4,
                "Boundary / Termination",
                "Line 4 stops at j > 0 so arr[0] is skipped when moving a smaller key to index 0.",
                [3, 1, 2],
                None,
            ),
            (
                "pushback_drill",
                7,
                "Loop Invariant",
                "Line 7 returns mid immediately instead of saving ans = mid and searching left for earlier duplicates.",
                [1, 2, 2, 2, 5],
                2,
            ),
        ]:
            _, _, ch2_start = _http_request(
                base_url,
                "POST",
                "/session/start",
                payload={"learner_id": "student_a", "chapter_id": ch_slug},
            )
            sid2 = ch2_start["session"]["session_id"]
            _, _, p2 = _http_request(
                base_url,
                "POST",
                "/session/pin",
                payload={
                    "session_id": sid2,
                    "line_number": pin_line,
                    "concept_tool": tool,
                    "reason": reason,
                    "demo_mode": True,
                },
            )
            _assert(p2["pin_correct"], f"Chapter {ch_slug} pin failed")
            _, _, v2 = _http_request(
                base_url,
                "POST",
                "/session/verify",
                payload={
                    "session_id": sid2,
                    "array": brk_arr,
                    "target": brk_target,
                    "demo_mode": True,
                },
            )
            _assert(v2["verifier_result"]["bug_confirmed"], f"Chapter {ch_slug} verifier did not confirm bug")

        # 6. GET /session/{id} audit trail check
        gst, _, detail = _http_request(base_url, "GET", f"/session/{sid_a}")
        _assert(gst == 200 and len(detail["step_logs"]) >= 8, "Expected complete audit step_logs")

        print("[PASS] Live FastAPI endpoints, CORS, Path A vs Path B Dreamer, and Chapter 2 launches")
    finally:
        server.should_exit = True
        thread.join(timeout=5)


def test_live_bedrock_integration() -> None:
    """Verify live eu.amazon.nova-lite-v1:0 and eu.amazon.nova-pro-v1:0 structured outputs."""
    client = PeerQuestBedrockClient()
    if not client.configured:
        print("[SKIP] Live Bedrock check skipped (backend/.env not configured)")
        return

    pin_resp, pin_source, pin_model = client.generate_pin_reaction(
        chapter_title="Chapter 1: Binary Search Vault",
        line_number=3,
        pin_correct=True,
        diagnosis_quality="sharp",
        concept_tool="Boundary / Termination",
        reason="Line 3 uses strict left < right, skipping the single-element case when left == right.",
        conviction_pct=80,
        demo_mode=False,
    )
    _assert(isinstance(pin_resp, PeerResponseSchema), "Pin reaction must satisfy PeerResponseSchema")
    _assert(
        pin_source == "bedrock",
        f"Live Nova Lite call fell back ({pin_source}, {pin_model})",
    )

    dream_resp, dream_source, dream_model = client.generate_dream_blueprint(
        learner_name="Jonas (Path B · Pushback Risk)",
        current_chapter_title="Chapter 1: Binary Search Vault",
        outcome_branch="path_b_sycophancy",
        unlocked_chapter_id="chapter_2b_pushback_drill",
        unlocked_chapter_slug="pushback_drill",
        next_chapter_title="Chapter 2B: Targeted Pushback Drill",
        pruned_logs=[
            PrunedLogSchema(
                log_id="seed-b-1",
                original_text="[Session #1] Confused 0-based index bounds (STALE)",
                reason_pruned="Superseded in Session #2.",
            )
        ],
        retained_events=[
            "[VERIFIER_BUG_CONFIRMED] Counterexample [5] broke buggy code.",
            "[PATH_B_SYCOPHANCY_LOGGED] Folded to Alex's false infinite-loop excuse.",
        ],
        active_blind_spots=[
            BlindSpotSchema(
                code="sycophancy",
                label="Sycophancy Under Peer Pushback",
                severity="high",
                evidence="Confirmed bug in Code Verifier, then folded to peer excuse.",
            )
        ],
        recommended_focus="Defend loop invariants against confident peer excuses.",
        demo_mode=False,
    )
    _assert(
        isinstance(dream_resp, DreamBlueprintSchema),
        "Dreamer output must satisfy DreamBlueprintSchema",
    )
    _assert(
        dream_source == "bedrock",
        f"Live Nova Pro call fell back ({dream_source}, {dream_model})",
    )
    print(
        f"[PASS] Live Bedrock structured outputs ({pin_model} -> {pin_source}, {dream_model} -> {dream_source})"
    )


def main() -> int:
    """Run all PeerQuest Milestone 2 core verification checks."""
    test_verifier_guardrails()
    test_pydantic_validation_rejections()
    test_bedrock_retry_and_fallback()
    test_fastapi_e2e_paths()
    test_live_bedrock_integration()
    print("ALL PEERQUEST CORE TESTS PASSED.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
