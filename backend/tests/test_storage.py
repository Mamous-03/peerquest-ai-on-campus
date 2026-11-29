"""Automated verification suite for PeerQuest Milestone 3 persistence, monitor, and reset."""

from contextlib import contextmanager
from decimal import Decimal
import json
import os
from pathlib import Path
import socket
import sys
import threading
import time
from typing import Any, Iterator, Optional
import urllib.error
import urllib.request

import uvicorn

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import backend.service.main as main_module
from backend.content.parser import extract_course_signals, extract_document_text
from backend.contracts.schemas import StepLogEntry, TraceStepSubmission
from backend.persistence.storage import PeerQuestStore, _from_ddb, _to_ddb
from backend.grading.verifier import (
    grade_patch_mission,
    grade_teach_mission,
    grade_trace_mission,
    verify_counterexample,
)


def _build_minimal_pdf(text: str) -> bytes:
    """Build a valid single-page PDF byte stream readable by pypdf without extra tools."""
    ops = ["BT", "/F1 12 Tf", "72 720 Td"]
    for idx, line in enumerate(text.splitlines()):
        escaped = line.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
        if idx > 0:
            ops.append("0 -16 Td")
        ops.append(f"({escaped}) Tj")
    ops.append("ET")
    stream = "\n".join(ops).encode("latin-1")
    objects = [
        b"1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n",
        b"2 0 obj << /Type /Pages /Kids [3 0 R] /Count 1 >> endobj\n",
        b"3 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >> endobj\n",
        f"4 0 obj << /Length {len(stream)} >>\nstream\n".encode("ascii") + stream + b"\nendstream\nendobj\n",
        b"5 0 obj << /Type /Font /Subtype /Type1 /BaseFont /Helvetica >> endobj\n",
    ]
    out = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for obj in objects:
        offsets.append(len(out))
        out.extend(obj)
    xref_pos = len(out)
    out.extend(f"xref\n0 {len(offsets)}\n0000000000 65535 f \n".encode("ascii"))
    for off in offsets[1:]:
        out.extend(f"{off:010d} 00000 n \n".encode("ascii"))
    out.extend(
        f"trailer << /Size {len(offsets)} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("ascii")
    )
    return bytes(out)


def _multipart_form_body(
    fields: dict[str, str],
    files: list[tuple[str, str, str, bytes]],
) -> tuple[bytes, str]:
    """Build a standard RFC-7578 multipart/form-data payload using stdlib only."""
    boundary = "----PeerQuestTestBoundary7MA4YWxkTrZu0gW"
    lines: list[bytes] = []
    for name, value in fields.items():
        lines.append(f"--{boundary}\r\n".encode("ascii"))
        lines.append(f'Content-Disposition: form-data; name="{name}"\r\n\r\n'.encode("utf-8"))
        lines.append(value.encode("utf-8") + b"\r\n")
    for field_name, filename, content_type, data in files:
        lines.append(f"--{boundary}\r\n".encode("ascii"))
        lines.append(
            f'Content-Disposition: form-data; name="{field_name}"; filename="{filename}"\r\n'.encode("utf-8")
        )
        lines.append(f"Content-Type: {content_type}\r\n\r\n".encode("ascii"))
        lines.append(data + b"\r\n")
    lines.append(f"--{boundary}--\r\n".encode("ascii"))
    return b"".join(lines), f"multipart/form-data; boundary={boundary}"


def _assert(condition: bool, message: str) -> None:
    if not condition:
        raise AssertionError(message)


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
        with urllib.request.urlopen(req, timeout=15) as resp:
            raw = resp.read().decode("utf-8")
            resp_headers = {k.lower(): v for k, v in resp.headers.items()}
            return resp.status, resp_headers, json.loads(raw)
    except urllib.error.HTTPError as err:
        raw = err.read().decode("utf-8")
        resp_headers = {k.lower(): v for k, v in err.headers.items()}
        try:
            body = json.loads(raw)
        except json.JSONDecodeError:
            body = raw
        return err.code, resp_headers, body


def _http_multipart_request(
    base_url: str,
    path: str,
    body_bytes: bytes,
    content_type: str,
) -> tuple[int, dict[str, str], Any]:
    headers = {
        "Accept": "application/json",
        "Content-Type": content_type,
    }
    req = urllib.request.Request(
        f"{base_url}{path}",
        data=body_bytes,
        headers=headers,
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            raw = resp.read().decode("utf-8")
            resp_headers = {k.lower(): v for k, v in resp.headers.items()}
            return resp.status, resp_headers, json.loads(raw)
    except urllib.error.HTTPError as err:
        raw = err.read().decode("utf-8")
        resp_headers = {k.lower(): v for k, v in err.headers.items()}
        try:
            body = json.loads(raw)
        except json.JSONDecodeError:
            body = raw
        return err.code, resp_headers, body


@contextmanager
def _run_test_server() -> Iterator[str]:
    port = _find_free_port()
    base_url = f"http://127.0.0.1:{port}"
    config = uvicorn.Config(
        main_module.app, host="127.0.0.1", port=port, log_level="warning"
    )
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
        yield base_url
    finally:
        server.should_exit = True
        thread.join(timeout=5)


def test_storage_unit_memory_and_ddb_helpers() -> None:
    """Verify PeerQuestStore memory mode and DynamoDB Decimal normalization helpers."""
    converted = _to_ddb({"flag": True, "count": 4, "ratio": 1.25, "items": [2.5, False]})
    _assert(isinstance(converted["flag"], bool) and converted["flag"] is True, "bool must stay bool")
    _assert(converted["ratio"] == Decimal("1.25"), "float must convert to Decimal")

    restored = _from_ddb(
        {
            "int_dec": Decimal("42"),
            "float_dec": Decimal("1.5"),
            "nested": [Decimal("7"), True],
        }
    )
    _assert(type(restored["int_dec"]) is int and restored["int_dec"] == 42, "integral Decimal -> int")
    _assert(type(restored["float_dec"]) is float and restored["float_dec"] == 1.5, "fractional Decimal -> float")
    _assert(type(restored["nested"][0]) is int, "nested integral Decimal -> int")

    store = PeerQuestStore(use_memory=True)
    _assert(store.storage_mode == "memory", "Expected memory storage_mode")
    _assert(not store.s3_ready, "Expected s3_ready=False in memory mode")
    _assert(store.dynamodb_table.startswith("team11-"), "Expected team11- DynamoDB table")
    _assert(store.s3_bucket.startswith("team11-"), "Expected team11- S3 bucket")

    store.save_session(
        {
            "session_id": "sess-unit-1",
            "learner_id": "student_a",
            "chapter_id": "chapter_1_binary_search",
            "state": {"session_id": "sess-unit-1"},
        }
    )
    loaded = store.load_session("sess-unit-1")
    _assert(loaded is not None and loaded["learner_id"] == "student_a", "Session load mismatch")

    entry = StepLogEntry(
        log_id="log-001",
        timestamp_utc="2026-11-28T12:00:00Z",
        session_id="sess-unit-1",
        chapter_id="chapter_1_binary_search",
        step_stage=2,
        event_type="SESSION_START",
        summary="Unit test log entry.",
        guardrail_enforced=False,
        details={},
    )
    store.append_step_log(entry)
    store.append_step_log(entry)
    logs = store.load_step_logs("sess-unit-1")
    _assert(len(logs) == 1 and logs[0].log_id == "log-001", "Step logs must deduplicate by log_id")

    note = store.save_lecture_note(
        learner_id="student_a",
        title="Loop Invariant Notes",
        content="Left <= right preserves the search space invariant.",
        topic="Binary Search",
    )
    listed = store.list_lecture_notes("student_a")
    _assert(len(listed) == 1 and listed[0].note_id == note.note_id, "Memory note round-trip failed")
    _assert(store.delete_lecture_note("student_a", note.note_id), "Memory note delete failed")
    _assert(store.list_lecture_notes("student_a") == [], "Deleted note must disappear")

    prev_env = os.environ.get("CORS_ORIGINS")
    try:
        os.environ["CORS_ORIGINS"] = "https://peerquest.example.com, http://127.0.0.1:3001"
        origins = main_module._build_cors_origins()
        _assert("http://localhost:3000" in origins, "Default localhost:3000 origin must stay")
        _assert("https://peerquest.example.com" in origins, "Extra CORS_ORIGINS origin missing")
        _assert("http://127.0.0.1:3001" in origins, "Second extra CORS_ORIGINS origin missing")
    finally:
        if prev_env is None:
            os.environ.pop("CORS_ORIGINS", None)
        else:
            os.environ["CORS_ORIGINS"] = prev_env

    print("[PASS] PeerQuestStore unit helpers, memory round-trip, and CORS_ORIGINS parsing")


def test_parser_and_deterministic_mission_graders() -> None:
    """Verify real PDF/TXT parsing and deterministic Mission 1/2 Python graders."""
    pdf_bytes = _build_minimal_pdf(
        "Week 2: Insertion Sort\nExercise 1: Check index j >= 0 boundary on sorted prefix."
    )
    parsed_pdf = extract_document_text("week2_slides.pdf", pdf_bytes)
    _assert(parsed_pdf.file_type == "pdf", f"Expected pdf type, got {parsed_pdf.file_type}")
    _assert(parsed_pdf.page_count == 1, f"Expected 1 PDF page, got {parsed_pdf.page_count}")
    _assert("Insertion Sort" in parsed_pdf.text, "PDF text missing Insertion Sort heading")

    parsed_txt = extract_document_text(
        "sheet.txt",
        b"Exercise 2: Fix insertion_sort(arr) loop while j >= 0.",
    )
    _assert(parsed_txt.file_type == "txt" and "Exercise 2" in parsed_txt.text, "TXT parse failed")

    bad_ext_rejected = False
    try:
        extract_document_text("malware.exe", b"MZ")
    except ValueError:
        bad_ext_rejected = True
    _assert(bad_ext_rejected, "Unsupported upload extension must raise ValueError")

    signals = extract_course_signals(parsed_pdf.text, parsed_txt.text, slide_count=parsed_pdf.page_count)
    _assert(
        signals.matched_algorithm == "insertion_sort",
        f"Expected insertion_sort match, got {signals.matched_algorithm}",
    )
    _assert(len(signals.topics) >= 1 and len(signals.exercise_prompts) >= 1, "Course signal extraction empty")

    # Deterministic Mission 1 (Trace Lock) grader
    bad_trace = grade_trace_mission(
        [1, 3, 5, 7],
        7,
        [
            TraceStepSubmission(left=0, right=3, mid=1, next_action="go_left"),
            TraceStepSubmission(left=2, right=3, mid=2, next_action="go_right"),
            TraceStepSubmission(left=3, right=3, mid=3, next_action="found"),
        ],
    )
    _assert(bad_trace[0] is False and bad_trace[1] == 2 and len(bad_trace[4]) == 1, "Bad trace step must fail deterministically")

    good_trace = grade_trace_mission(
        [1, 3, 5, 7],
        7,
        [
            TraceStepSubmission(left=0, right=3, mid=1, next_action="go_right"),
            TraceStepSubmission(left=2, right=3, mid=2, next_action="go_right"),
            TraceStepSubmission(left=3, right=3, mid=3, next_action="found"),
        ],
    )
    _assert(good_trace[0] is True and good_trace[1] == 3 and good_trace[4] == [], "Exact trace steps must pass")

    # Deterministic Mission 2 (Bridge Patch) grader
    bad_patch = grade_patch_mission(["b_init", "b_mid", "b_cmp", "b_ret"], "cond_lt", algorithm="binary_search")
    _assert(
        bad_patch[0] is False and bad_patch[1] is True and bad_patch[2] is False and len(bad_patch[4]) >= 1,
        "Strict < condition must fail single-element Python check",
    )

    good_patch = grade_patch_mission(["b_init", "b_mid", "b_cmp", "b_ret"], "cond_le", algorithm="binary_search")
    _assert(
        good_patch[0] is True and good_patch[1] is True and good_patch[2] is True and len(good_patch[3]) == 3,
        "Valid block order and left <= right guard must pass all 3 Python checks",
    )

    # Real 104-page German TUM IN0007 lecture slides + 13-page exercise sheet + bst_locate suite
    slides_path = REPO_ROOT / "content" / "demo_lectures" / "IN0007_Ch06_Suchstrukturen.pdf"
    sheet_path = REPO_ROOT / "content" / "demo_lectures" / "IN0007_Aufgabenblatt_07.pdf"
    _assert(slides_path.exists() and sheet_path.exists(), "Bundled TUM demo PDFs missing")

    slides_pdf = extract_document_text(slides_path.name, slides_path.read_bytes())
    sheet_pdf = extract_document_text(sheet_path.name, sheet_path.read_bytes())
    _assert(slides_pdf.page_count == 104, f"Expected 104 slide pages, got {slides_pdf.page_count}")
    _assert(sheet_pdf.page_count == 13, f"Expected 13 sheet pages, got {sheet_pdf.page_count}")
    _assert(
        "Binäre Suchbäume" in slides_pdf.headings and "AVL-Bäume" in slides_pdf.headings,
        f"Expected cleaned German headings in slides, got {slides_pdf.headings}",
    )

    real_sig = extract_course_signals(slides_pdf.text, sheet_pdf.text, slide_count=slides_pdf.page_count)
    _assert(real_sig.matched_algorithm == "bst_locate", f"Expected bst_locate, got {real_sig.matched_algorithm}")
    _assert(any("Binary Search Trees" in t for t in real_sig.topics), f"Missing BST topic: {real_sig.topics}")
    _assert(any("AVL Trees" in t for t in real_sig.topics), f"Missing AVL topic: {real_sig.topics}")
    _assert(any("(a, b)-Trees" in t for t in real_sig.topics), f"Missing (a, b)-tree topic: {real_sig.topics}")
    _assert(any("Binary Heaps" in t for t in real_sig.topics), f"Missing Heaps topic: {real_sig.topics}")
    _assert(any(p.startswith("Aufgabe 7.") for p in real_sig.exercise_prompts), f"Missing Aufgabe prompts: {real_sig.exercise_prompts}")
    _assert(
        all(not p.lower().startswith("problemlos") and not p.lower().startswith("q2 =") for p in real_sig.exercise_prompts),
        f"Exercise parser leaked prose/math noise: {real_sig.exercise_prompts}",
    )

    bst_pass = verify_counterexample("bst_locate", [3, 5, 10, 14, 19, 28], target=9)
    _assert(bst_pass.passed_buggy_code and not bst_pass.bug_confirmed, "BST locate(9) must pass buggy code")
    bst_break = verify_counterexample("bst_locate", [3, 5, 10, 14, 19, 28], target=10)
    _assert(bst_break.actual_output == 14 and bst_break.reference_output == 10 and bst_break.bug_confirmed, "BST locate(10) must confirm bug")
    bst_fix = verify_counterexample("bst_locate", [3, 5, 10, 14, 19, 28], target=10, run_fixed_version=True)
    _assert(bst_fix.actual_output == 10 and bst_fix.passed_buggy_code, "Fixed BST locate(10) must return 10")

    bst_trace_ok = grade_trace_mission(
        [3, 5, 10, 14, 19, 28],
        10,
        [
            TraceStepSubmission(left=0, right=5, mid=2, next_action="go_left"),
            TraceStepSubmission(left=0, right=2, mid=1, next_action="go_right"),
            TraceStepSubmission(left=2, right=2, mid=2, next_action="found"),
        ],
        algorithm="bst_locate",
    )
    _assert(bst_trace_ok[0] is True and bst_trace_ok[1] == 3, "BST trace steps must pass")

    bst_patch_bad = grade_patch_mission(["t_init", "t_loop", "t_branch", "t_ret"], "cond_gt", algorithm="bst_locate")
    bst_patch_ok = grade_patch_mission(["t_init", "t_loop", "t_branch", "t_ret"], "cond_ge", algorithm="bst_locate")
    _assert(bst_patch_bad[0] is False and bst_patch_ok[0] is True, "BST patch guard checks failed")

    teach_bad = grade_teach_mission("binary_search", "opt_lt_safe", "Maybe loop forever?")
    teach_ok = grade_teach_mission(
        "binary_search",
        "opt_le_check",
        "When left == right one single element remains to check; mid + 1 shrinks it so the loop stops cleanly.",
    )
    teach_bst_ok = grade_teach_mission(
        "bst_locate",
        "opt_ge_left",
        "By k1 <= k < k2 left invariant, exact splitter keys stay in the left subtree so locate does not miss leaf 10.",
    )
    _assert(not teach_bad[0] and teach_ok[0] and teach_bst_ok[0], "Deterministic Teach Alex concept grader failed")
    print("[PASS] Deterministic PDF/TXT parser, TUM demo PDFs, BST locate, and Mission 1-3 Python graders")


def test_memory_api_persistence_and_reset() -> None:
    """Test restart reload, 4-mission arc, deterministic graders, PDF upload, carryover, reset, and notes."""
    original_store = main_module.STORE
    main_module.STORE = PeerQuestStore(use_memory=True)
    main_module.SESSIONS.clear()

    try:
        with _run_test_server() as base_url:
            st_root, _, root_info = _http_request(base_url, "GET", "/")
            _assert(st_root == 200 and root_info["service"] == "peerquest-backend", "GET / failed")

            st, resp_headers, health = _http_request(
                base_url, "GET", "/health", origin="http://localhost:5173"
            )
            _assert(st == 200, f"/health failed: {st}")
            _assert(
                resp_headers.get("access-control-allow-origin") == "http://localhost:5173",
                f"Expected Vite localhost:5173 CORS header, got {resp_headers}",
            )
            _assert(health["storage_mode"] == "memory", f"Expected memory mode, got {health['storage_mode']}")
            _assert(health["s3_ready"] is False, "Expected s3_ready=False in memory mode")
            _assert(health["llm_provider"] in ("bedrock", "openrouter"), "Missing llm_provider in /health")
            _assert("openrouter_configured" in health, "Missing openrouter_configured in /health")
            _assert(bool(health["openrouter_model"]), "Missing openrouter_model in /health")

            # 0. Check GET /chapters (no passive lecture_material) + initial 4-mission roadmap
            st_ch, _, ch_data = _http_request(base_url, "GET", "/chapters")
            _assert(st_ch == 200 and len(ch_data["chapters"]) == 3, "GET /chapters failed")
            _assert(
                all(ch.get("lecture_material") is None for ch in ch_data["chapters"]),
                "Passive lecture_material must stay omitted/null on Week 1 chapters",
            )

            st_rm0, _, rm_init = _http_request(base_url, "GET", "/learner/student_a/roadmap")
            _assert(st_rm0 == 200, f"Initial roadmap failed: {st_rm0}")
            _assert(rm_init["storyline_title"] == "Escape the Glitch Vault", "Unexpected storyline_title")
            _assert(rm_init["monster_distance"] == 65, f"Expected initial monster_distance=65, got {rm_init['monster_distance']}")
            _assert(rm_init["escaped_vault"] is False, "Initial escaped_vault must be False")
            _assert(len(rm_init["weeks"]) == 3, f"Expected 3 weeks, got {len(rm_init['weeks'])}")
            _assert(not rm_init["weeks"][0]["locked"], "Week 1 must start unlocked")
            _assert(rm_init["weeks"][1]["locked"] and rm_init["weeks"][2]["locked"], "Weeks 2 and 3 must be locked")
            _assert(rm_init["completion_pct"] == 0, "Initial completion_pct must be 0")
            m_week1 = rm_init["weeks"][0]["missions"]
            _assert(len(m_week1) == 4, f"Expected 4 missions in Week 1, got {len(m_week1)}")
            _assert(m_week1[0]["mission_id"] == "mission_1_trace" and m_week1[0]["status"] == "unlocked" and not m_week1[0]["locked"], "Mission 1 must start unlocked")
            _assert(m_week1[0]["trace_puzzle"] is not None, "Mission 1 must embed trace_puzzle")
            _assert(m_week1[1]["mission_id"] == "mission_2_patch" and m_week1[1]["locked"] and m_week1[1]["patch_puzzle"] is not None, "Mission 2 must start locked with patch_puzzle")
            _assert(m_week1[2]["mission_id"] == "mission_3_teach_alex" and m_week1[2]["locked"] and m_week1[2]["teach_puzzle"] is not None, "Mission 3 must start locked with teach_puzzle")
            _assert(m_week1[3]["mission_id"] == "mission_4_dreamer_boss" and m_week1[3]["locked"], "Mission 4 must start locked")
            _assert(rm_init["dreamer_flaw_choice"]["source"] == "initial_profile", "Expected initial_profile flaw source")

            # 0b. Mission 1 (Trace Lock): mistake moves Glitch Hound closer, pass unlocks Mission 2
            st_m1_bad, _, m1_bad = _http_request(
                base_url,
                "POST",
                "/mission/trace",
                payload={
                    "learner_id": "student_a",
                    "steps": [
                        {"left": 0, "right": 3, "mid": 1, "next_action": "go_left"},
                        {"left": 2, "right": 3, "mid": 2, "next_action": "go_right"},
                        {"left": 3, "right": 3, "mid": 3, "next_action": "found"},
                    ],
                },
            )
            _assert(st_m1_bad == 200 and m1_bad["passed"] is False, "Wrong trace step should fail")
            _assert(m1_bad["monster_distance"] == 55, f"Expected monster_distance=55 after trace fail, got {m1_bad['monster_distance']}")
            _assert(len(m1_bad["mistakes_logged"]) >= 1, "Trace failure must log mistake")

            st_m1_ok, _, m1_ok = _http_request(
                base_url,
                "POST",
                "/mission/trace",
                payload={
                    "learner_id": "student_a",
                    "steps": [
                        {"left": 0, "right": 3, "mid": 1, "next_action": "go_right"},
                        {"left": 2, "right": 3, "mid": 2, "next_action": "go_right"},
                        {"left": 3, "right": 3, "mid": 3, "next_action": "found"},
                    ],
                },
            )
            _assert(st_m1_ok == 200 and m1_ok["passed"] is True, "Correct trace steps should pass")
            _assert(m1_ok["monster_distance"] == 70, f"Expected monster_distance=70 after trace pass, got {m1_ok['monster_distance']}")
            _assert("mission_2_patch" in m1_ok["unlocked_missions"], "Mission 2 must unlock after Mission 1 pass")

            # 0c. Mission 2 (Bridge Patch): wrong guard fails Python tests, right guard unlocks Mission 3
            st_m2_bad, _, m2_bad = _http_request(
                base_url,
                "POST",
                "/mission/patch",
                payload={
                    "learner_id": "student_a",
                    "ordered_block_ids": ["b_init", "b_mid", "b_cmp", "b_ret"],
                    "selected_condition_id": "cond_lt",
                },
            )
            _assert(st_m2_bad == 200 and m2_bad["passed"] is False, "Wrong patch guard must fail")
            _assert(m2_bad["monster_distance"] == 60, f"Expected monster_distance=60 after patch fail, got {m2_bad['monster_distance']}")
            _assert(len(m2_bad["mistakes_logged"]) >= 1, "Patch failure must log mistake")

            st_m2_ok, _, m2_ok = _http_request(
                base_url,
                "POST",
                "/mission/patch",
                payload={
                    "learner_id": "student_a",
                    "ordered_block_ids": ["b_init", "b_mid", "b_cmp", "b_ret"],
                    "selected_condition_id": "cond_le",
                },
            )
            _assert(st_m2_ok == 200 and m2_ok["passed"] is True, "Valid patch must pass")
            _assert(m2_ok["monster_distance"] == 75, f"Expected monster_distance=75 after patch pass, got {m2_ok['monster_distance']}")
            _assert("mission_3_teach_alex" in m2_ok["unlocked_missions"], "Mission 3 must unlock after Mission 2 pass")

            # 0d. Mission 3 (Teach Alex Concept): misconception lowers distance, clear proof unlocks Mission 4 Boss
            st_m3_bad, _, m3_bad = _http_request(
                base_url,
                "POST",
                "/mission/teach",
                payload={
                    "learner_id": "student_a",
                    "selected_option_id": "opt_lt_safe",
                    "student_explanation": "I think equal pointers always cause an infinite loop.",
                    "demo_mode": True,
                },
            )
            _assert(st_m3_bad == 200 and m3_bad["passed"] is False and not m3_bad["option_correct"], "Misconception choice should fail")
            _assert(m3_bad["monster_distance"] == 65, f"Expected monster_distance=65 after Teach fail, got {m3_bad['monster_distance']}")
            _assert(m3_bad["peer_response"]["stance"] == "reinforced_bug", "Wrong rule must return reinforced_bug stance")

            st_m3_ok, _, m3_ok = _http_request(
                base_url,
                "POST",
                "/mission/teach",
                payload={
                    "learner_id": "student_a",
                    "selected_option_id": "opt_le_check",
                    "student_explanation": "When left == right there is one single element left to check; mid + 1 shrinks bounds so the loop stops cleanly.",
                    "demo_mode": True,
                },
            )
            _assert(st_m3_ok == 200 and m3_ok["passed"] is True, "Valid concept teaching must pass")
            _assert(m3_ok["monster_distance"] == 77, f"Expected monster_distance=77 after Teach pass, got {m3_ok['monster_distance']}")
            _assert(m3_ok["peer_response"]["conceded"] is True and m3_ok["peer_response"]["stance"] == "convinced", "Alex must be convinced after valid Teach")
            _assert("mission_4_dreamer_boss" in m3_ok["unlocked_missions"], "Mission 4 Boss must unlock after Mission 3 Teach")
            _assert(
                m3_ok["dreamer_flaw_choice"]["source"] == "cross_mission_mistakes"
                and m3_ok["dreamer_flaw_choice"]["next_chapter_id"]
                in ("chapter_1_binary_search", "chapter_2b_pushback_drill"),
                f"Expected Dreamer Boss selection from cross-mission mistakes, got {m3_ok['dreamer_flaw_choice']}",
            )

            st_rm_mid, _, rm_mid = _http_request(base_url, "GET", "/learner/student_a/roadmap")
            _assert(st_rm_mid == 200 and rm_mid["completion_pct"] == 75, f"Expected 75% before Boss, got {rm_mid['completion_pct']}")
            _assert(rm_mid["weeks"][0]["missions"][3]["status"] == "unlocked", "Mission 4 Boss must be unlocked before finale")

            # 1. Mission 4 Boss / Path A Escape Desk session (correct Alex's code + escape vault)
            st_start, _, start_a = _http_request(
                base_url,
                "POST",
                "/session/start",
                payload={"learner_id": "student_a", "chapter_id": "binary_search_vault"},
            )
            _assert(st_start == 200, f"Start failed: {st_start}")
            sid_a = start_a["session"]["session_id"]

            # Screen 3 AI peer chat (alternative reasoning before bug proof)
            st_chat, _, chat_resp = _http_request(
                base_url,
                "POST",
                "/session/chat",
                payload={
                    "session_id": sid_a,
                    "student_message": "Does your loop still check when only one item remains?",
                    "demo_mode": True,
                },
            )
            _assert(st_chat == 200, f"POST /session/chat failed: {st_chat}")
            _assert(chat_resp["peer_response"]["conceded"] is False, "Chat must not concede prematurely")
            _assert(chat_resp["step_log"]["event_type"] == "PEER_CHAT", "Expected PEER_CHAT step log")

            st_bad_chat, _, _ = _http_request(
                base_url,
                "POST",
                "/session/chat",
                payload={"session_id": sid_a, "student_message": "   ", "demo_mode": True},
            )
            _assert(st_bad_chat == 422, f"Expected 422 for blank student_message, got {st_bad_chat}")

            # Reveal 1 hint + 1 wrong pin to track cumulative metrics
            st_h, _, _ = _http_request(
                base_url, "POST", "/session/hint", payload={"session_id": sid_a}
            )
            _assert(st_h == 200, "Hint failed")

            st_bad_pin, _, _ = _http_request(
                base_url,
                "POST",
                "/session/pin",
                payload={
                    "session_id": sid_a,
                    "line_number": 5,
                    "concept_tool": "Logic / Comparison",
                    "reason": "Checking whether line 5 causes the error.",
                    "demo_mode": True,
                },
            )
            _assert(st_bad_pin == 200, "Wrong pin request failed")

            # Concise 26-char explanation (between 15 and 29 chars) must earn "sharp"
            st_ok_pin, _, pin_ok = _http_request(
                base_url,
                "POST",
                "/session/pin",
                payload={
                    "session_id": sid_a,
                    "line_number": 3,
                    "concept_tool": "Boundary / Termination",
                    "reason": "left < right skips 1 item",
                    "demo_mode": True,
                },
            )
            _assert(st_ok_pin == 200 and pin_ok["pin_correct"], "Pin line 3 must succeed")
            _assert(
                pin_ok["diagnosis_quality"] == "sharp",
                f"Expected concise 26-char diagnosis to be sharp, got {pin_ok['diagnosis_quality']}",
            )

            st_v, _, v_resp = _http_request(
                base_url,
                "POST",
                "/session/verify",
                payload={"session_id": sid_a, "array": [5], "target": 5, "demo_mode": True},
            )
            _assert(st_v == 200 and v_resp["verifier_result"]["bug_confirmed"], "Verify failed")

            # Simulated server restart: clear RAM session cache, reload via GET /session/{id}
            main_module.SESSIONS.clear()
            st_reload, _, reloaded = _http_request(base_url, "GET", f"/session/{sid_a}")
            _assert(st_reload == 200, f"Reload after cache clear failed: {st_reload}")
            _assert(reloaded["session"]["counterexample_broken"] is True, "Reloaded state lost verifier progress")
            _assert(len(reloaded["step_logs"]) >= 5, "Reloaded step logs incomplete")

            # Complete Path A pushback (beats Mission 4 Boss -> escapes vault) + Dreamer
            st_pb, _, pb_resp = _http_request(
                base_url,
                "POST",
                "/session/pushback",
                payload={
                    "session_id": sid_a,
                    "action": "hold_firm",
                    "student_response": "When left == right, mid shrinks the interval or returns.",
                    "demo_mode": True,
                },
            )
            _assert(st_pb == 200 and pb_resp["room_unlocked"], "Hold firm failed")

            st_dr, _, dr_resp = _http_request(
                base_url,
                "POST",
                "/session/dream",
                payload={"session_id": sid_a, "demo_mode": True},
            )
            _assert(st_dr == 200, "Dream failed")
            _assert(
                len(dr_resp["cross_mission_mistakes"]) >= 4,
                f"Expected cross-mission mistakes from Missions 1-3 + wrong pin, got {dr_resp['cross_mission_mistakes']}",
            )
            _assert(
                dr_resp["monster_distance"] == 100,
                f"Expected monster_distance=100 after escaping vault, got {dr_resp['monster_distance']}",
            )

            # 2. Check Performance Monitor GET /learner/student_a/progress
            st_prog, _, prog_a = _http_request(base_url, "GET", "/learner/student_a/progress")
            _assert(st_prog == 200, f"Progress failed: {st_prog}")
            _assert(prog_a["storage_mode"] == "memory", "Expected memory storage_mode")
            _assert(
                prog_a["mastery_delta"]["Binary Search Boundaries"] == 28,
                f"Expected +28 delta, got {prog_a['mastery_delta']}",
            )
            _assert(
                "chapter_2a_insertion_sort" in prog_a["unlocked_chapters"],
                "Chapter 2A must be unlocked in progress",
            )
            _assert(
                "chapter_1_binary_search" in prog_a["completed_chapters"],
                "Chapter 1 must be completed in progress",
            )
            _assert(prog_a["sessions_completed"] == 1, "Expected sessions_completed=1")
            _assert(prog_a["total_false_positives"] == 1, "Expected total_false_positives=1")
            _assert(prog_a["total_hints_used"] == 1, "Expected total_hints_used=1")
            _assert(prog_a["pushback_outcomes"]["hold_firm"] == 1, "Expected hold_firm count=1")
            _assert(len(prog_a["recent_dreams"]) == 1, "Expected 1 stored Dream history item")

            st_rm_a, _, rm_a = _http_request(base_url, "GET", "/learner/student_a/roadmap")
            _assert(st_rm_a == 200, f"Path A roadmap failed: {st_rm_a}")
            m_a = rm_a["weeks"][0]["missions"]
            _assert(m_a[0]["status"] == "completed", "Mission 1 must be completed")
            _assert(m_a[1]["status"] == "completed", "Mission 2 must be completed")
            _assert(m_a[2]["status"] == "completed", "Mission 3 (Teach Alex Concept) must be completed")
            _assert(m_a[3]["status"] == "completed", "Mission 4 (Dreamer Boss) must be completed after escape")
            _assert(rm_a["completion_pct"] == 100, f"Expected 100% Week 1 completion, got {rm_a['completion_pct']}")
            _assert(rm_a["escaped_vault"] is True, "Expected escaped_vault=True")
            _assert(rm_a["monster_distance"] == 100, f"Expected roadmap monster_distance=100, got {rm_a['monster_distance']}")
            _assert(
                rm_a["dreamer_flaw_choice"]["source"] == "dreamer_history"
                and rm_a["dreamer_flaw_choice"]["next_chapter_id"] == "chapter_2a_insertion_sort",
                "Dreamer flaw choice must target chapter_2a_insertion_sort",
            )
            _assert(
                len(rm_a["dreamer_flaw_choice"]["based_on_mistakes"]) >= 4,
                "Dreamer flaw choice must retain cross-mission mistakes",
            )

            # 3. Cross-session mastery carryover into Chapter 2A
            st_ch2, _, ch2_start = _http_request(
                base_url,
                "POST",
                "/session/start",
                payload={"learner_id": "student_a", "chapter_id": "insertion_sort_gate"},
            )
            _assert(st_ch2 == 200, "Chapter 2A start failed")
            _assert(
                ch2_start["session"]["mastery"] == prog_a["current_mastery"],
                "Chapter 2A session must inherit updated persisted mastery",
            )

            # 4. Reset student_a cleanly
            st_rst, _, rst_a = _http_request(base_url, "POST", "/learner/student_a/reset")
            _assert(st_rst == 200 and rst_a["reset_applied"], "Reset failed")
            _assert(rst_a["cleared_dreams"] >= 1, "Reset must report cleared dreams")
            _assert(
                rst_a["unlocked_chapters"] == ["chapter_1_binary_search"],
                "Reset must restore initial unlocked_chapters",
            )
            _assert(rst_a["completed_chapters"] == [], "Reset must clear completed_chapters")

            st_prog_after, _, prog_after = _http_request(
                base_url, "GET", "/learner/student_a/progress"
            )
            _assert(st_prog_after == 200, "Progress after reset failed")
            _assert(all(v == 0 for v in prog_after["mastery_delta"].values()), "Mastery deltas must be 0 after reset")
            _assert(prog_after["sessions_completed"] == 0, "sessions_completed must be 0 after reset")
            _assert(prog_after["recent_dreams"] == [], "recent_dreams must be empty after reset")

            st_rm_rst, _, rm_rst = _http_request(base_url, "GET", "/learner/student_a/roadmap")
            _assert(st_rm_rst == 200 and rm_rst["monster_distance"] == 65, "Reset must restore monster_distance=65")
            _assert(rm_rst["escaped_vault"] is False and rm_rst["completion_pct"] == 0, "Reset must restore initial Week 1 mission progress")
            _assert(rm_rst["weeks"][0]["missions"][1]["locked"] is True, "Reset must re-lock Mission 2")

            # 5. Path B blind spot carryover + reset on student_b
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
                    "reason": "left < right skips left == right.",
                    "demo_mode": True,
                },
            )
            _http_request(
                base_url,
                "POST",
                "/session/verify",
                payload={"session_id": sid_b, "array": [5], "target": 5, "demo_mode": True},
            )
            _http_request(
                base_url,
                "POST",
                "/session/pushback",
                payload={"session_id": sid_b, "action": "fold_to_peer", "demo_mode": True},
            )
            _http_request(
                base_url,
                "POST",
                "/session/dream",
                payload={"session_id": sid_b, "demo_mode": True},
            )
            _, _, prog_b = _http_request(base_url, "GET", "/learner/student_b/progress")
            _assert("sycophancy" in prog_b["active_blind_spots"], "Path B must persist sycophancy blind spot")
            _assert(prog_b["mastery_delta"]["Pushback Resistance"] == -14, "Expected -14 Pushback Resistance delta")
            _, _, ch2b = _http_request(
                base_url,
                "POST",
                "/session/start",
                payload={"learner_id": "student_b", "chapter_id": "pushback_drill"},
            )
            _assert("sycophancy" in ch2b["session"]["blind_spots"], "Chapter 2B must inherit active blind spot")

            st_rm_b, _, rm_b = _http_request(base_url, "GET", "/learner/student_b/roadmap")
            _assert(st_rm_b == 200, f"Path B roadmap failed: {st_rm_b}")
            m_b = rm_b["weeks"][0]["missions"]
            _assert(
                m_b[3]["status"] == "unlocked" and not m_b[3]["locked"],
                "Mission 4 (Dreamer Boss) must unlock after Path B Dreamer",
            )
            _assert(rm_b["monster_distance"] == 50, f"Expected monster_distance=50 after fold_to_peer, got {rm_b['monster_distance']}")
            _assert(
                rm_b["dreamer_flaw_choice"]["next_chapter_id"] == "chapter_2b_pushback_drill",
                "Dreamer flaw choice must target chapter_2b_pushback_drill",
            )
            _assert(
                any("sycophancy" in item for item in rm_b["dreamer_flaw_choice"]["based_on_mistakes"]),
                "Dreamer flaw choice must cite sycophancy mistake",
            )
            _http_request(base_url, "POST", "/learner/student_b/reset")

            # 6. Notes upload & list (memory fallback) + validation checks
            st_up, _, up_note = _http_request(
                base_url,
                "POST",
                "/notes/upload",
                payload={
                    "learner_id": "student_a",
                    "title": "Binary Search Notes",
                    "topic": "Binary Search",
                    "content": "Always check single-element bounds when left == right.",
                },
            )
            _assert(st_up == 200, f"Note upload failed: {st_up}")
            _assert(up_note["storage_backend"] == "memory", "Expected memory note backend")
            _assert(up_note["s3_key"].startswith("notes/student_a/"), "Unexpected s3_key prefix")

            st_list, _, notes_list = _http_request(base_url, "GET", "/notes/student_a")
            _assert(st_list == 200 and notes_list["total_notes"] == 1, "Notes list mismatch")
            _assert(notes_list["notes"][0]["note_id"] == up_note["note_id"], "Note ID mismatch")

            st_bad_note, _, _ = _http_request(
                base_url,
                "POST",
                "/notes/upload",
                payload={"learner_id": "student_a", "title": "   ", "content": "Valid note text."},
            )
            _assert(st_bad_note == 422, f"Expected 422 for blank note title, got {st_bad_note}")

            st_404_note, _, _ = _http_request(
                base_url,
                "POST",
                "/notes/upload",
                payload={"learner_id": "unknown_student", "title": "Title", "content": "Valid content."},
            )
            _assert(st_404_note == 404, f"Expected 404 for unknown learner, got {st_404_note}")

            st_del, _, del_note = _http_request(
                base_url, "DELETE", f"/notes/student_a/{up_note['note_id']}"
            )
            _assert(st_del == 200 and del_note["deleted"] is True, "Delete note failed")
            _assert(del_note["storage_backend"] == "memory", "Expected memory delete backend")

            st_list_after, _, notes_after = _http_request(base_url, "GET", "/notes/student_a")
            _assert(st_list_after == 200 and notes_after["total_notes"] == 0, "Deleted note still listed")

            st_bad_del, _, _ = _http_request(base_url, "DELETE", "/notes/student_a/bad.id")
            _assert(st_bad_del == 422, f"Expected 422 for invalid note_id, got {st_bad_del}")

            st_404_del, _, _ = _http_request(base_url, "DELETE", "/notes/unknown_student/note-1")
            _assert(st_404_del == 404, f"Expected 404 for unknown learner delete, got {st_404_del}")

            # 7. Upload BOTH real TUM IN0007 PDFs -> generate 4-mission BST chapter, play all 4 doors, then reset
            slides_bytes = (
                REPO_ROOT / "content" / "demo_lectures" / "IN0007_Ch06_Suchstrukturen.pdf"
            ).read_bytes()
            sheet_bytes = (
                REPO_ROOT / "content" / "demo_lectures" / "IN0007_Aufgabenblatt_07.pdf"
            ).read_bytes()
            body_bytes, content_type = _multipart_form_body(
                fields={
                    "learner_id": "student_a",
                    "week_label": "Week 2",
                    "theme": "Suchstrukturen Vault",
                    "demo_mode": "true",
                },
                files=[
                    ("slides_file", "IN0007_Ch06_Suchstrukturen.pdf", "application/pdf", slides_bytes),
                    ("exercise_file", "IN0007_Aufgabenblatt_07.pdf", "application/pdf", sheet_bytes),
                ],
            )
            st_gen, _, gen_rec = _http_multipart_request(
                base_url, "/chapters/generate", body_bytes, content_type
            )
            _assert(st_gen == 200, f"POST /chapters/generate failed: {st_gen} {gen_rec}")
            _assert(
                gen_rec["parsed_summary"]["matched_algorithm"] == "bst_locate",
                f"Expected bst_locate match, got {gen_rec['parsed_summary']}",
            )
            _assert(
                gen_rec["parsed_summary"]["slide_count"] == 104,
                f"Expected 104 slide pages, got {gen_rec['parsed_summary']}",
            )
            _assert(gen_rec.get("teach_puzzle") is not None, "Generated chapter must include teach_puzzle")
            _assert(len(gen_rec["storyline"]["missions"]) == 4, "Generated chapter must have 4 missions")

            gen_cid = gen_rec["chapter_id"]
            st_gen_list, _, gen_list = _http_request(
                base_url, "GET", "/chapters/generated/student_a"
            )
            _assert(
                st_gen_list == 200 and gen_list["total_chapters"] == 1,
                f"Expected 1 generated chapter, got {gen_list}",
            )

            st_rm_gen, _, rm_gen = _http_request(base_url, "GET", "/learner/student_a/roadmap")
            _assert(st_rm_gen == 200 and len(rm_gen["generated_chapters"]) == 1, "Roadmap missing generated chapter")
            _assert(
                not rm_gen["weeks"][1]["locked"] and len(rm_gen["weeks"][1]["missions"]) == 4,
                "Generated Week 2 must unlock on roadmap with 4 missions",
            )
            _assert(
                rm_gen["weeks"][1]["missions"][2]["teach_puzzle"] is not None,
                "Generated Week 2 Mission 3 must embed teach_puzzle",
            )

            # Play generated Week 2 Doors 1-4 (BST locate(k))
            st_gt, _, gt = _http_request(
                base_url,
                "POST",
                "/mission/trace",
                payload={
                    "learner_id": "student_a",
                    "chapter_id": gen_cid,
                    "steps": [
                        {"left": 0, "right": 5, "mid": 2, "next_action": "go_left"},
                        {"left": 0, "right": 2, "mid": 1, "next_action": "go_right"},
                        {"left": 2, "right": 2, "mid": 2, "next_action": "found"},
                    ],
                },
            )
            _assert(st_gt == 200 and gt["passed"] is True, f"Generated BST Mission 1 trace failed: {gt}")

            st_gp, _, gp = _http_request(
                base_url,
                "POST",
                "/mission/patch",
                payload={
                    "learner_id": "student_a",
                    "chapter_id": gen_cid,
                    "ordered_block_ids": ["t_init", "t_loop", "t_branch", "t_ret"],
                    "selected_condition_id": "cond_ge",
                },
            )
            _assert(st_gp == 200 and gp["passed"] is True, f"Generated BST Mission 2 patch failed: {gp}")

            st_gte, _, gte = _http_request(
                base_url,
                "POST",
                "/mission/teach",
                payload={
                    "learner_id": "student_a",
                    "chapter_id": gen_cid,
                    "selected_option_id": "opt_ge_left",
                    "student_explanation": "By k1 <= k < k2 left invariant, exact splitter keys stay in the left subtree so locate hits leaf 10.",
                    "demo_mode": True,
                },
            )
            _assert(st_gte == 200 and gte["passed"] is True, f"Generated BST Mission 3 teach failed: {gte}")

            st_gb_start, _, gb_start = _http_request(
                base_url,
                "POST",
                "/session/start",
                payload={"learner_id": "student_a", "chapter_id": gen_cid},
            )
            _assert(
                st_gb_start == 200 and gb_start["chapter"]["algorithm"] == "bst_locate",
                f"Expected generated chapter to launch bst_locate Boss: {gb_start}",
            )
            gen_sid = gb_start["session"]["session_id"]
            st_gb_pin, _, gb_pin = _http_request(
                base_url,
                "POST",
                "/session/pin",
                payload={
                    "session_id": gen_sid,
                    "line_number": 5,
                    "concept_tool": "Boundary / Termination",
                    "reason": "Line 5 uses > instead of >= so exact splitter 10 misses left subtree.",
                    "demo_mode": True,
                },
            )
            _assert(st_gb_pin == 200 and gb_pin["pin_correct"], "BST Boss pin line 5 failed")

            st_gb_ver, _, gb_ver = _http_request(
                base_url,
                "POST",
                "/session/verify",
                payload={
                    "session_id": gen_sid,
                    "array": [3, 5, 10, 14, 19, 28],
                    "target": 10,
                    "demo_mode": True,
                },
            )
            _assert(
                st_gb_ver == 200
                and gb_ver["verifier_result"]["bug_confirmed"]
                and gb_ver["verifier_result"]["actual_output"] == 14
                and gb_ver["verifier_result"]["reference_output"] == 10,
                f"BST Boss verify target=10 must break 14 vs 10: {gb_ver}",
            )

            st_gb_pb, _, gb_pb = _http_request(
                base_url,
                "POST",
                "/session/pushback",
                payload={
                    "session_id": gen_sid,
                    "action": "hold_firm",
                    "student_response": "Slide 12 rule k1 <= k < k2 puts equal keys in v.left.",
                    "demo_mode": True,
                },
            )
            _assert(st_gb_pb == 200 and gb_pb["room_unlocked"] is True, "BST Boss hold_firm failed")

            # Confirm learner reset clears generated chapters too
            _http_request(base_url, "POST", "/learner/student_a/reset")
            st_gen_cleared, _, gen_cleared = _http_request(
                base_url, "GET", "/chapters/generated/student_a"
            )
            _assert(
                st_gen_cleared == 200 and gen_cleared["total_chapters"] == 0,
                "Reset must clear generated chapters",
            )

        print("[PASS] Memory-mode persistence, 4-mission arc, Teach Concept, real TUM PDF BST Boss, reset, and notes")
    finally:
        main_module.STORE = original_store
        main_module.SESSIONS.clear()


def test_live_aws_persistence_and_notes() -> None:
    """Verify live DynamoDB and S3 persistence across fresh PeerQuestStore instances."""
    live_store = PeerQuestStore(use_memory=False)
    if live_store.storage_mode != "dynamodb" and not live_store.s3_ready:
        print("[SKIP] Live AWS DynamoDB and S3 tests skipped (resources inactive or IAM restricted)")
        return

    original_store = main_module.STORE
    created_notes: list[tuple[str, str]] = []

    try:
        main_module.STORE = live_store
        main_module.SESSIONS.clear()

        with _run_test_server() as base_url:
            st_h, _, health = _http_request(base_url, "GET", "/health")
            _assert(st_h == 200, f"Live /health failed: {st_h}")
            _assert(health["storage_mode"] == live_store.storage_mode, "/health storage_mode mismatch")
            _assert(health["s3_ready"] == live_store.s3_ready, "/health s3_ready mismatch")

            if live_store.storage_mode == "dynamodb":
                # Clean baseline before live DynamoDB flow
                _http_request(base_url, "POST", "/learner/student_a/reset")
                _http_request(base_url, "POST", "/learner/student_b/reset")

                _, _, start_a = _http_request(
                    base_url,
                    "POST",
                    "/session/start",
                    payload={"learner_id": "student_a", "chapter_id": "chapter_1_binary_search"},
                )
                sid_a = start_a["session"]["session_id"]

                _http_request(
                    base_url,
                    "POST",
                    "/session/pin",
                    payload={
                        "session_id": sid_a,
                        "line_number": 3,
                        "concept_tool": "Boundary / Termination",
                        "reason": "left < right skips 1 item",
                        "demo_mode": True,
                    },
                )
                _http_request(
                    base_url,
                    "POST",
                    "/session/verify",
                    payload={"session_id": sid_a, "array": [5], "target": 5, "demo_mode": True},
                )

                # True server restart simulation: clear RAM cache AND create brand-new PeerQuestStore()
                main_module.SESSIONS.clear()
                main_module.STORE = PeerQuestStore(use_memory=False)
                _assert(main_module.STORE.storage_mode == "dynamodb", "Fresh store lost dynamodb mode")

                st_reload, _, reloaded = _http_request(base_url, "GET", f"/session/{sid_a}")
                _assert(st_reload == 200, f"DynamoDB reload failed: {st_reload}")
                _assert(reloaded["session"]["counterexample_broken"] is True, "DynamoDB session state lost")
                _assert(len(reloaded["step_logs"]) >= 3, "DynamoDB step_logs missing")

                # Finish Path A + Dreamer
                _http_request(
                    base_url,
                    "POST",
                    "/session/pushback",
                    payload={
                        "session_id": sid_a,
                        "action": "hold_firm",
                        "student_response": "When left == right, mid equals both and terminates cleanly.",
                        "demo_mode": True,
                    },
                )
                _http_request(
                    base_url,
                    "POST",
                    "/session/dream",
                    payload={"session_id": sid_a, "demo_mode": True},
                )

                # Fresh PeerQuestStore() reads cross-session progress & dreams from DynamoDB
                main_module.SESSIONS.clear()
                main_module.STORE = PeerQuestStore(use_memory=False)

                st_prog, _, prog_a = _http_request(base_url, "GET", "/learner/student_a/progress")
                _assert(st_prog == 200, f"Live progress failed: {st_prog}")
                _assert(prog_a["storage_mode"] == "dynamodb", "Expected dynamodb storage_mode")
                _assert(
                    "chapter_2a_insertion_sort" in prog_a["unlocked_chapters"],
                    "Chapter 2A unlock did not persist in DynamoDB",
                )
                _assert(len(prog_a["recent_dreams"]) == 1, "Dream history did not persist in DynamoDB")

                _, _, ch2_start = _http_request(
                    base_url,
                    "POST",
                    "/session/start",
                    payload={"learner_id": "student_a", "chapter_id": "insertion_sort_gate"},
                )
                _assert(
                    ch2_start["session"]["mastery"] == prog_a["current_mastery"],
                    "Chapter 2A start did not inherit mastery from DynamoDB",
                )

                # Reset via API, then confirm via another fresh PeerQuestStore()
                st_rst, _, rst_a = _http_request(base_url, "POST", "/learner/student_a/reset")
                _assert(st_rst == 200 and rst_a["reset_applied"], "Live DynamoDB reset failed")

                main_module.SESSIONS.clear()
                main_module.STORE = PeerQuestStore(use_memory=False)
                _, _, prog_after = _http_request(base_url, "GET", "/learner/student_a/progress")
                _assert(prog_after["recent_dreams"] == [], "DynamoDB reset did not clear dreams")
                _assert(
                    all(v == 0 for v in prog_after["mastery_delta"].values()),
                    "DynamoDB reset did not restore initial mastery",
                )
                print("[PASS] Live AWS DynamoDB restart reload, cross-session progress, and demo reset")
            else:
                print("[SKIP] Live DynamoDB checks skipped (storage_mode=memory)")

            if live_store.s3_ready:
                st_up, _, note = _http_request(
                    base_url,
                    "POST",
                    "/notes/upload",
                    payload={
                        "learner_id": "student_a",
                        "title": "TUM IN0007 Live S3 Verification",
                        "topic": "Insertion Sort",
                        "content": "Loop condition j >= 0 ensures arr[0] is compared before placing key.",
                    },
                )
                _assert(st_up == 200, f"Live S3 upload failed: {st_up}")
                _assert(note["storage_backend"] == "s3", f"Expected s3 backend, got {note['storage_backend']}")
                created_notes.append(("student_a", note["note_id"]))

                # Fresh PeerQuestStore() reads note back from S3
                main_module.STORE = PeerQuestStore(use_memory=False)
                st_list, _, notes_list = _http_request(base_url, "GET", "/notes/student_a")
                _assert(st_list == 200 and notes_list["storage_backend"] == "s3", "Live S3 list failed")
                matching = [n for n in notes_list["notes"] if n["note_id"] == note["note_id"]]
                _assert(len(matching) == 1, "Uploaded S3 note not found across fresh store")
                print("[PASS] Live AWS S3 lecture-notes upload and retrieval")
            else:
                print("[SKIP] Live S3 checks skipped (s3_ready=False)")
    finally:
        cleanup_store = PeerQuestStore(use_memory=False)
        for learner_id, note_id in created_notes:
            cleanup_store.delete_lecture_note(learner_id, note_id)
        if cleanup_store.storage_mode == "dynamodb":
            for profile in main_module.QUEST_PACK["profiles"]:
                cleanup_store.reset_learner_profile(
                    profile["learner_id"], dict(profile["initial_mastery"])
                )
        main_module.STORE = original_store
        main_module.SESSIONS.clear()


def main() -> int:
    """Run all Milestone 3 storage, mission grader, progress monitor, notes, and reset tests."""
    test_storage_unit_memory_and_ddb_helpers()
    test_parser_and_deterministic_mission_graders()
    test_memory_api_persistence_and_reset()
    test_live_aws_persistence_and_notes()
    print("ALL PEERQUEST STORAGE TESTS PASSED.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
