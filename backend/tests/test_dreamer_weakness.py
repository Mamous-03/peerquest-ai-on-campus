"""Targeted tests for Dreamer persistent weakness logs, Mission 4 Alex drills, and week regeneration."""

from contextlib import contextmanager
import json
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
from backend.persistence.storage import PeerQuestStore
from backend.grading.verifier import grade_patch_mission, grade_teach_mission, verify_counterexample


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
) -> tuple[int, Any]:
    headers: dict[str, str] = {"Accept": "application/json"}
    data: Optional[bytes] = None
    if payload is not None:
        headers["Content-Type"] = "application/json"
        data = json.dumps(payload).encode("utf-8")

    req = urllib.request.Request(f"{base_url}{path}", data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as err:
        raw = err.read().decode("utf-8")
        try:
            return err.code, json.loads(raw)
        except json.JSONDecodeError:
            return err.code, raw


@contextmanager
def _run_memory_server() -> Iterator[str]:
    orig_store = main_module.STORE
    orig_sessions = dict(main_module.SESSIONS)
    main_module.STORE = PeerQuestStore(use_memory=True)
    main_module.SESSIONS.clear()

    port = _find_free_port()
    base_url = f"http://127.0.0.1:{port}"
    config = uvicorn.Config(main_module.app, host="127.0.0.1", port=port, log_level="warning")
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    try:
        for _ in range(50):
            try:
                st, _ = _http_request(base_url, "GET", "/health")
                if st == 200:
                    break
            except Exception:
                time.sleep(0.05)
        yield base_url
    finally:
        server.should_exit = True
        thread.join(timeout=3)
        main_module.STORE = orig_store
        main_module.SESSIONS.clear()
        main_module.SESSIONS.update(orig_sessions)


def test_six_new_verifier_algorithms() -> None:
    """Verify all 6 weakness-variant Python algorithms distinguish normal, broken, and fixed cases."""
    cases = [
        ("min_heap_sift_up", [2, 5, 8, 4], None, [5, 8, 10, 1], None),
        ("min_heap_leaf_bound", [10, 4, 8, 12, 15], None, [12, 5, 8, 7], None),
        ("bst_locate_leaf", [3, 5, 10, 14, 19, 28], 9, [3, 5, 10, 14, 19, 28], 28),
        ("bst_locate_split", [3, 5, 10, 14, 19, 28], 4, [3, 5, 10, 14, 19, 28], 10),
        ("hash_linear_probing_wrap", [10, 15, -1, 13, -1], 15, [14, -1, -1, 8, 9], 14),
        ("hash_linear_probing_steps", [10, 15, -1, 13, -1], 15, [5, 10, 6, 7], 10),
    ]
    for algo, norm_arr, norm_tgt, brk_arr, brk_tgt in cases:
        res_ok = verify_counterexample(algo, norm_arr, target=norm_tgt, run_fixed_version=False)
        _assert(res_ok.valid_input and not res_ok.bug_confirmed, f"{algo} normal preset should pass")

        res_brk = verify_counterexample(algo, brk_arr, target=brk_tgt, run_fixed_version=False)
        _assert(res_brk.valid_input and res_brk.bug_confirmed, f"{algo} breaking preset must fail")

        res_fix = verify_counterexample(algo, brk_arr, target=brk_tgt, run_fixed_version=True)
        _assert(
            res_fix.valid_input and res_fix.passed_buggy_code and not res_fix.bug_confirmed,
            f"{algo} fixed version must pass breaking preset",
        )

    patch_checks = [
        ("min_heap_sift_up", ["u_init", "u_loop", "u_cmp", "u_swap"], "cond_gt0", "cond_gt1"),
        ("min_heap_leaf_bound", ["l_idx", "l_stop", "l_pick", "l_swap"], "cond_n", "cond_n_minus_1"),
        ("bst_locate_leaf", ["tl_init", "tl_loop", "tl_step", "tl_ret"], "cond_leaf_ge", "cond_leaf_gt"),
        ("bst_locate_split", ["ts_init", "ts_loop", "ts_left", "ts_ret"], "cond_mid", "cond_mid_minus_1"),
        ("hash_linear_probing_wrap", ["w_hash", "w_loop", "w_check", "w_step"], "cond_mod_m", "cond_no_wrap"),
        ("hash_linear_probing_steps", ["hs_hash", "hs_loop", "hs_check", "hs_step"], "cond_m", "cond_m_minus_1"),
    ]
    for algo, order, good_cond, bad_cond in patch_checks:
        ok, _, _, _, _ = grade_patch_mission(order, good_cond, algorithm=algo)
        _assert(ok, f"Patch {algo} with {good_cond} must pass")
        bad, _, _, _, _ = grade_patch_mission(order, bad_cond, algorithm=algo)
        _assert(not bad, f"Patch {algo} with {bad_cond} must fail")

    teach_checks = [
        (
            "min_heap_sift_up",
            "opt_sift_up_root",
            "Using while i > 0 lets index 1 compare with root index 0 so the min-heap invariant holds.",
        ),
        (
            "min_heap_leaf_bound",
            "opt_left_ge_n",
            "Breaking at left >= n checks a single left child at n - 1 so smaller leaves swap cleanly.",
        ),
        (
            "bst_locate_leaf",
            "opt_leaf_ge",
            "External locate returns the smallest leaf >= target so exact matches do not return -1.",
        ),
        (
            "bst_locate_split",
            "opt_keep_mid",
            "Mid may be the smallest candidate answer, so right = mid keeps it in range instead of skipping it.",
        ),
        (
            "hash_linear_probing_wrap",
            "opt_wrap_mod_m",
            "Collision probes past m - 1 must wrap with % m to slot 0 instead of missing keys.",
        ),
        (
            "hash_linear_probing_steps",
            "opt_range_m",
            "Linear probing must check all m slots with range(m) so collisions on the last slot are not missed.",
        ),
    ]
    for algo, opt_id, expl in teach_checks:
        passed, opt_ok, expl_ok, _, mistakes = grade_teach_mission(algo, opt_id, expl)
        _assert(passed and opt_ok and expl_ok, f"Teach {algo} failed: {mistakes}")


def _solve_bug_hunt(
    base_url: str,
    *,
    learner_id: str,
    chapter_id: str,
    week_id: str,
    mission_key: str,
) -> tuple[str, dict[str, Any]]:
    st, start_resp = _http_request(
        base_url,
        "POST",
        "/session/start",
        payload={
            "learner_id": learner_id,
            "chapter_id": chapter_id,
            "week_id": week_id,
            "mission_key": mission_key,
        },
    )
    _assert(st == 200, f"session/start failed: {st} {start_resp}")
    _assert("bug_line" not in json.dumps(start_resp), "bug_line leaked in /session/start")
    sid = start_resp["session"]["session_id"]
    algo = start_resp["chapter"]["algorithm"]

    solution_map: dict[str, tuple[int, str, str, list[int], Optional[int]]] = {
        "min_heap_sift_down": (
            9,
            "Boundary / Termination",
            "Line 9 compares arr[right] < arr[i] instead of arr[smallest], breaking heap order.",
            [18, 5, 8, 10, 9],
            None,
        ),
        "min_heap_sift_up": (
            3,
            "Boundary / Termination",
            "Line 3 uses while i > 1 so child index 1 never checks root index 0.",
            [5, 8, 10, 1],
            None,
        ),
        "min_heap_leaf_bound": (
            6,
            "Boundary / Termination",
            "Line 6 breaks on left >= n - 1 and skips a valid single left child at n - 1.",
            [12, 5, 8, 7],
            None,
        ),
        "bst_locate": (
            5,
            "Boundary / Termination",
            "Line 5 uses strict arr[mid] > target so exact splitter keys branch right and skip 10.",
            [3, 5, 10, 14, 19, 28],
            10,
        ),
        "bst_locate_leaf": (
            9,
            "Logic / Comparison",
            "Line 9 uses arr[left] > target so exact leaf matches return -1.",
            [3, 5, 10, 14, 19, 28],
            28,
        ),
        "bst_locate_split": (
            6,
            "Loop Invariant",
            "Line 6 sets right = mid - 1, dropping candidate splitter mid from [left..right].",
            [3, 5, 10, 14, 19, 28],
            10,
        ),
        "hash_linear_probing": (
            7,
            "Logic / Comparison",
            "Line 7 stops on < 0 including deleted tombstone -2 instead of -1.",
            [-2, 10, -1, 13, -1],
            10,
        ),
        "hash_linear_probing_wrap": (
            11,
            "Wrong Formula",
            "Line 11 uses idx + 1 without % m wrap-around to slot 0.",
            [14, -1, -1, 8, 9],
            14,
        ),
        "hash_linear_probing_steps": (
            4,
            "Boundary / Termination",
            "Line 4 uses range(m - 1) and skips the last probed slot.",
            [5, 10, 6, 7],
            10,
        ),
        "binary_search": (
            3,
            "Boundary / Termination",
            "Line 3 uses strict left < right, so when left == right on a 1-element remaining interval, the loop exits and skips checking that element.",
            [5],
            5,
        ),
    }
    line, tool, reason, brk_arr, brk_tgt = solution_map[algo]

    pst, pin_resp = _http_request(
        base_url,
        "POST",
        "/session/pin",
        payload={
            "session_id": sid,
            "line_number": line,
            "concept_tool": tool,
            "reason": reason,
            "demo_mode": True,
        },
    )
    _assert(pst == 200 and pin_resp["pin_correct"], f"Expected pin to succeed for {algo}")

    vst, ver_resp = _http_request(
        base_url,
        "POST",
        "/session/verify",
        payload={
            "session_id": sid,
            "array": brk_arr,
            "target": brk_tgt,
            "demo_mode": True,
        },
    )
    _assert(vst == 200 and ver_resp["verifier_result"]["bug_confirmed"], f"Expected bug confirmed for {algo}")

    hbst, push_resp = _http_request(
        base_url,
        "POST",
        "/session/pushback",
        payload={
            "session_id": sid,
            "action": "hold_firm",
            "student_response": reason,
            "demo_mode": True,
        },
    )
    _assert(hbst == 200 and push_resp["room_unlocked"], f"Expected hold_firm to unlock for {algo}")
    return sid, start_resp


def test_dreamer_weakness_flows(base_url: str) -> None:
    """Test locking, storyline chase distance, Tier 1 Alex drill, and Tier 2 regeneration."""
    rst, _ = _http_request(base_url, "POST", "/learner/student_a/reset")
    _assert(rst == 200, "Initial reset failed")

    st_init, wks_init = _http_request(base_url, "GET", "/weeks/student_a")
    _assert(st_init == 200, "Initial /weeks failed")
    _assert(wks_init["storyline_title"] == "Escape the Glitch Vault", "Missing storyline_title")
    _assert(wks_init["monster_distance"] == 65, f"Expected initial monster_distance 65, got {wks_init['monster_distance']}")
    _assert(wks_init["escaped_vault"] is False, "Initial escaped_vault must be False")
    wks_by_id = {w["week_id"]: w for w in wks_init["weeks"]}
    _assert(wks_by_id["week_6"]["locked"] is False, "Week 6 must start unlocked")
    _assert(wks_by_id["week_7"]["locked"] is True, "Week 7 must start locked")
    _assert(wks_by_id["week_8"]["locked"] is True, "Week 8 must start locked")
    _assert(
        wks_by_id["week_6"]["missions"][0]["locked"] is False
        and wks_by_id["week_6"]["missions"][1]["locked"] is True
        and wks_by_id["week_6"]["missions"][2]["locked"] is True,
        "Week 6 must unlock Door 1 and lock Doors 2 and 3 initially",
    )
    _assert(
        all(m["quest_title"] and m["story_beat"] for m in wks_by_id["week_6"]["missions"]),
        "Each mission must expose quest_title and story_beat",
    )

    st_lock_w7, _ = _http_request(
        base_url,
        "POST",
        "/weeks/week_7/warmup",
        payload={"learner_id": "student_a", "selected_condition_id": "cond_ge"},
    )
    _assert(st_lock_w7 == 403, f"Locked Week 7 warmup must return 403, got {st_lock_w7}")

    st_lock_m2, _ = _http_request(
        base_url,
        "POST",
        "/session/start",
        payload={
            "learner_id": "student_a",
            "chapter_id": "chapter_week6_min_heap",
            "week_id": "week_6",
            "mission_key": "m2",
        },
    )
    _assert(st_lock_m2 == 403, f"Locked Week 6 M2 session/start must return 403, got {st_lock_m2}")

    # ------------------------------------------------------------------
    # Flow A: Pass Week 6 with 1-door mistake (M2) -> Tier 1 adds Mission 4 Alex drill
    # ------------------------------------------------------------------
    st_w2, w1_ok = _http_request(
        base_url,
        "POST",
        "/weeks/week_6/warmup",
        payload={"learner_id": "student_a", "selected_condition_id": "cond_right_smallest"},
    )
    _assert(st_w2 == 200 and w1_ok["passed"], "Correct Week 6 warmup must pass")
    _assert(
        w1_ok["monster_distance"] > 65,
        "Passing warmup cleanly must push Glitch Hound lead forward",
    )

    # Week 6 M2: make 1 wrong pin mistake, then pass cleanly
    _, start_m2 = _http_request(
        base_url,
        "POST",
        "/session/start",
        payload={
            "learner_id": "student_a",
            "chapter_id": "chapter_week6_min_heap",
            "week_id": "week_6",
            "mission_key": "m2",
        },
    )
    sid_w6 = start_m2["session"]["session_id"]
    pst_wrong, pin_wrong = _http_request(
        base_url,
        "POST",
        "/session/pin",
        payload={
            "session_id": sid_w6,
            "line_number": 4,
            "concept_tool": "Wrong Formula",
            "reason": "Testing wrong line first.",
            "demo_mode": True,
        },
    )
    _assert(pst_wrong == 200 and not pin_wrong["pin_correct"], "Line 4 pin should fail")
    wrong_msg = pin_wrong["peer_response"]["message"].lower()
    _assert(
        "choose an input" not in wrong_msg and "red pin" in wrong_msg,
        f"Wrong pin reaction must tell student to drop a new Red Pin, not choose an input: {pin_wrong['peer_response']['message']}",
    )

    pst_ok, pin_ok = _http_request(
        base_url,
        "POST",
        "/session/pin",
        payload={
            "session_id": sid_w6,
            "line_number": 9,
            "concept_tool": "Boundary / Termination",
            "reason": "Line 9 compares arr[right] < arr[i] instead of arr[smallest], breaking heap order.",
            "demo_mode": True,
        },
    )
    _assert(pst_ok == 200 and pin_ok["pin_correct"], "Line 9 pin should succeed")
    vst, ver_res = _http_request(
        base_url,
        "POST",
        "/session/verify",
        payload={"session_id": sid_w6, "array": [18, 5, 8, 10, 9], "demo_mode": True},
    )
    _assert(vst == 200 and ver_res["verifier_result"]["bug_confirmed"], "Heap test must break")

    tst_locked, _ = _http_request(
        base_url,
        "POST",
        "/mission/teach",
        payload={
            "learner_id": "student_a",
            "chapter_id": "chapter_week6_min_heap",
            "week_id": "week_6",
            "selected_option_id": "opt_pick_smallest",
            "student_explanation": "Both children can be smaller than the parent so min-heap invariant requires checking arr[right] < arr[smallest].",
            "demo_mode": True,
        },
    )
    _assert(tst_locked == 403, f"Locked Week 6 M3 teach before hold_firm must return 403, got {tst_locked}")

    hbst, push_res = _http_request(
        base_url,
        "POST",
        "/session/pushback",
        payload={
            "session_id": sid_w6,
            "action": "hold_firm",
            "student_response": "Must compare arr[right] < arr[smallest] so parent <= both children.",
            "demo_mode": True,
        },
    )
    _assert(hbst == 200 and push_res["room_unlocked"], "Hold firm must unlock Week 6 M2")

    # Pass Week 6 M3
    tst, teach_res = _http_request(
        base_url,
        "POST",
        "/mission/teach",
        payload={
            "learner_id": "student_a",
            "chapter_id": "chapter_week6_min_heap",
            "week_id": "week_6",
            "selected_option_id": "opt_pick_smallest",
            "student_explanation": "Both children can be smaller than the parent, so comparing arr[right] < arr[smallest] preserves the min-heap invariant.",
            "demo_mode": True,
        },
    )
    _assert(tst == 200 and teach_res["passed"], "Week 6 M3 Teach must pass")

    # Run Dreamer after passing with mistakes
    dst, dream_w6 = _http_request(
        base_url,
        "POST",
        "/session/dream",
        payload={"session_id": sid_w6, "demo_mode": True},
    )
    _assert(dst == 200, f"Dreamer Week 6 failed: {dst} {dream_w6}")
    _assert(
        dream_w6["adaptation"]["action"] == "add_alex_drill",
        f"Expected add_alex_drill, got {dream_w6['adaptation']}",
    )
    w6_logs = {(w["mission_key"], w["weakness_code"]): w for w in dream_w6["weakness_logs"]}
    _assert(
        ("m2", "wrong_line_pin") in w6_logs
        and w6_logs[("m2", "wrong_line_pin")]["count"] == 1
        and w6_logs[("m2", "wrong_line_pin")]["passed_mission"] is True,
        "Pin mistake count must persist after passing M2",
    )

    _, wks_after_w6_dream = _http_request(base_url, "GET", "/weeks/student_a")
    _assert("bug_line" not in json.dumps(wks_after_w6_dream), "bug_line leaked in /weeks")
    wk6 = next(w for w in wks_after_w6_dream["weeks"] if w["week_id"] == "week_6")
    wk7_still_locked = next(w for w in wks_after_w6_dream["weeks"] if w["week_id"] == "week_7")
    _assert(wk7_still_locked["locked"] is True, "Week 7 must stay locked while Week 6 Mission 4 drill is unfinished")
    _assert(wk6["total_missions"] == 4, f"Expected 4 missions on week_6, got {wk6['total_missions']}")
    _assert(wk6["completed_count"] == 3, f"Expected 3/4 completed, got {wk6['completed_count']}")
    _assert(wk6["adaptation_mode"] == "add_alex_drill", "week_6 adaptation_mode must be add_alex_drill")
    _assert(wk6["missions"][3]["mission_key"] == "m4_drill", "Mission 4 must be m4_drill")
    _assert(wks_after_w6_dream["recommended_week_id"] == "week_6", "Recommended week must stay week_6 for drill")

    _, prog_mid = _http_request(base_url, "GET", "/learner/student_a/progress")
    _assert(len(prog_mid["weakness_logs"]) >= 1, "Progress endpoint must expose weakness_logs")

    # Complete Mission 4 (m4_drill) cleanly
    drill_cid = wk6["missions"][3]["chapter_id"]
    sid_drill, _ = _solve_bug_hunt(
        base_url,
        learner_id="student_a",
        chapter_id=drill_cid,
        week_id="week_6",
        mission_key="m4_drill",
    )
    _, wks_after_drill = _http_request(base_url, "GET", "/weeks/student_a")
    wk6_done = next(w for w in wks_after_drill["weeks"] if w["week_id"] == "week_6")
    wk7_unlocked = next(w for w in wks_after_drill["weeks"] if w["week_id"] == "week_7")
    _assert(wk6_done["completed_count"] == 4, f"Expected 4/4 after drill, got {wk6_done['completed_count']}")
    _assert(wk7_unlocked["locked"] is False, "Completing Week 6 Mission 4 drill must unlock Week 7")
    _assert(
        wks_after_drill["recommended_week_id"] == "week_7",
        f"Expected week_7 recommended after finishing drill, got {wks_after_drill['recommended_week_id']}",
    )
    # Lifetime counts remain intact and subsequent clean Dreamer advances to Week 7
    dst_clean, dream_w6_clean = _http_request(
        base_url,
        "POST",
        "/session/dream",
        payload={"session_id": sid_drill, "demo_mode": True},
    )
    _assert(dst_clean == 200 and dream_w6_clean["adaptation"]["action"] == "none", "Clean Dreamer after drill should return action=none")
    _assert(
        dream_w6_clean["blueprint"]["unlocked_chapter_id"] == "chapter_bst_locate",
        "Clean Dreamer after Week 6 drill must unlock Week 7",
    )
    w6_logs_after = {(w["mission_key"], w["weakness_code"]): w for w in dream_w6_clean["weakness_logs"]}
    _assert(
        w6_logs_after[("m2", "wrong_line_pin")]["count"] == 1
        and w6_logs_after[("m2", "wrong_line_pin")]["cycle_count"] == 0,
        "Lifetime count must stay 1 while cycle_count resets after drill completion",
    )

    # ------------------------------------------------------------------
    # Flow B: Many mistakes on Week 7 (3 wrong warmups) -> Tier 2 regenerates 3 missions
    # ------------------------------------------------------------------
    for _ in range(3):
        st_b, bad_w7 = _http_request(
            base_url,
            "POST",
            "/weeks/week_7/warmup",
            payload={"learner_id": "student_a", "selected_condition_id": "cond_gt"},
        )
        _assert(st_b == 200 and not bad_w7["passed"], "Wrong Week 7 warmup must fail")

    st_ok7, ok_w7 = _http_request(
        base_url,
        "POST",
        "/weeks/week_7/warmup",
        payload={"learner_id": "student_a", "selected_condition_id": "cond_ge"},
    )
    _assert(st_ok7 == 200 and ok_w7["passed"], "Correct Week 7 warmup must pass")

    sid_w7, _ = _solve_bug_hunt(
        base_url,
        learner_id="student_a",
        chapter_id="chapter_bst_locate",
        week_id="week_7",
        mission_key="m2",
    )
    tst7, teach_w7 = _http_request(
        base_url,
        "POST",
        "/mission/teach",
        payload={
            "learner_id": "student_a",
            "chapter_id": "chapter_bst_locate",
            "week_id": "week_7",
            "selected_option_id": "opt_ge_left",
            "student_explanation": "By invariant k1 <= k < k2, exact splitter keys stay in the left subtree so locate hits the minimal leaf.",
            "demo_mode": True,
        },
    )
    _assert(tst7 == 200 and teach_w7["passed"], "Week 7 M3 Teach must pass")

    dst7, dream_w7 = _http_request(
        base_url,
        "POST",
        "/session/dream",
        payload={"session_id": sid_w7, "demo_mode": True},
    )
    _assert(dst7 == 200, f"Dreamer Week 7 failed: {dst7}")
    _assert(
        dream_w7["adaptation"]["action"] == "regenerate_week"
        and dream_w7["adaptation"]["pending_regeneration"] is True,
        f"Expected pending regenerate_week after 3 mistakes, got {dream_w7['adaptation']}",
    )
    _assert(dream_w7["adaptation"]["regenerated_round"] == 1, "Expected regenerated_round == 1")
    w7_logs_pending = {(w["mission_key"], w["weakness_code"]): w for w in dream_w7["weakness_logs"]}
    _assert(
        w7_logs_pending[("m1", "warmup_rule_error")]["count"] == 3
        and w7_logs_pending[("m1", "warmup_rule_error")]["cycle_count"] == 3,
        "3 logged mistakes must stay active until student clicks Regenerate Week Missions",
    )

    _, wks_pending = _http_request(base_url, "GET", "/weeks/student_a")
    wk7_pending = next(w for w in wks_pending["weeks"] if w["week_id"] == "week_7")
    _assert(wk7_pending["pending_regeneration"] is True, "week_7 must advertise pending_regeneration")

    rg_st, regen_resp = _http_request(
        base_url,
        "POST",
        "/weeks/week_7/regenerate",
        payload={"learner_id": "student_a"},
    )
    _assert(rg_st == 200 and regen_resp["regenerated_round"] == 1, f"Regenerate endpoint failed: {rg_st} {regen_resp}")

    _, wks_regen = _http_request(base_url, "GET", "/weeks/student_a")
    _assert("bug_line" not in json.dumps(wks_regen), "bug_line leaked after regeneration")
    wk7 = next(w for w in wks_regen["weeks"] if w["week_id"] == "week_7")
    wk8_locked = next(w for w in wks_regen["weeks"] if w["week_id"] == "week_8")
    _assert(wk8_locked["locked"] is True, "Week 8 must remain locked after Week 7 regeneration")
    _assert(wk7["completed_count"] == 0, f"Regenerated week_7 must reset to 0/3, got {wk7['completed_count']}")
    _assert(wk7["total_missions"] == 3, "Regenerated week_7 must have 3 missions")
    _assert(
        wk7["missions"][0]["locked"] is False
        and wk7["missions"][1]["locked"] is True
        and wk7["missions"][2]["locked"] is True,
        "Regenerated week_7 must unlock Door 1 and re-lock Doors 2 and 3",
    )
    _assert(wk7["regeneration_count"] == 1, "regeneration_count must be 1")
    _assert(wk7["pending_regeneration"] is False, "pending_regeneration must clear after /regenerate")
    _assert(wk7["adaptation_mode"] == "regenerate_week", "adaptation_mode must be regenerate_week")
    _assert(wk7["chapter_id"] != "chapter_bst_locate", "Regenerated week_7 must use weakness variant chapter")
    _assert(wk7["week_weaknesses"][0]["count"] == 3 and wk7["week_weaknesses"][0]["cycle_count"] == 0, "Lifetime count must stay 3 while cycle_count resets")
    _assert(wks_regen["recommended_week_id"] == "week_7", "Recommended week must stay week_7 after regeneration")

    # Complete regenerated Week 7 cleanly (0 new mistakes)
    regen_cid = wk7["chapter_id"]
    regen_cond = "cond_leaf_ge" if wk7["algorithm"] == "bst_locate_leaf" else "cond_mid"
    st_r1, r_w7 = _http_request(
        base_url,
        "POST",
        "/weeks/week_7/warmup",
        payload={"learner_id": "student_a", "selected_condition_id": regen_cond},
    )
    _assert(st_r1 == 200 and r_w7["passed"], "Regenerated Week 7 warmup must pass")

    sid_r7, _ = _solve_bug_hunt(
        base_url,
        learner_id="student_a",
        chapter_id=regen_cid,
        week_id="week_7",
        mission_key="m2",
    )
    teach_opt = wk7["demo_teach_option_id"]
    teach_sample = wk7["demo_teach_sample"]
    tst_r7, r_teach = _http_request(
        base_url,
        "POST",
        "/mission/teach",
        payload={
            "learner_id": "student_a",
            "chapter_id": regen_cid,
            "week_id": "week_7",
            "selected_option_id": teach_opt,
            "student_explanation": teach_sample,
            "demo_mode": True,
        },
    )
    _assert(tst_r7 == 200 and r_teach["passed"], "Regenerated Week 7 M3 Teach must pass")

    dst_r7, dream_r7 = _http_request(
        base_url,
        "POST",
        "/session/dream",
        payload={"session_id": sid_r7, "demo_mode": True},
    )
    _assert(dst_r7 == 200 and dream_r7["adaptation"]["action"] == "none", "Clean regenerated pass must not trigger adaptation")
    _assert(
        dream_r7["blueprint"]["unlocked_chapter_id"] == "chapter_week8_linear_probing",
        f"Clean regenerated Week 7 must advance to Week 8, got {dream_r7['blueprint']['unlocked_chapter_id']}",
    )
    _assert(
        dream_r7.get("unlocked_next_week_id") == "week_8",
        f"Expected unlocked_next_week_id == week_8, got {dream_r7.get('unlocked_next_week_id')}",
    )
    _assert(
        dream_r7["weakness_logs"][0]["count"] == 3,
        "Historical 3x mistake count must still be preserved",
    )
    _, wks_after_w7 = _http_request(base_url, "GET", "/weeks/student_a")
    wk8_unlocked = next(w for w in wks_after_w7["weeks"] if w["week_id"] == "week_8")
    _assert(wk8_unlocked["locked"] is False, "Clean regenerated Week 7 Dreamer must unlock Week 8")

    # Reset cleanup check
    rst_end, _ = _http_request(base_url, "POST", "/learner/student_a/reset")
    _assert(rst_end == 200, "Final reset failed")
    _, prog_end = _http_request(base_url, "GET", "/learner/student_a/progress")
    _assert(prog_end["weakness_logs"] == [], "Reset must clear weakness_logs")
    _, wks_end = _http_request(base_url, "GET", "/weeks/student_a")
    _assert(
        all(w["adaptation_mode"] == "none" and w["completed_count"] == 0 and w["total_missions"] == 3 for w in wks_end["weeks"]),
        "Reset must restore clean 3-mission weeks",
    )


def _assert_clean_peer_wrong_pin(pin_resp: dict[str, Any]) -> None:
    wrong_msg = pin_resp["peer_response"]["message"].lower()
    _assert("bug_line" not in json.dumps(pin_resp), "bug_line leaked in pin response")
    _assert(
        "red pin" in wrong_msg,
        f"Wrong pin reaction must mention dropping a new Red Pin: {pin_resp['peer_response']['message']}",
    )
    for forbidden in ("choose an input", "valid code", "wrong line"):
        _assert(
            forbidden not in wrong_msg,
            f"Wrong pin reaction must not contain teacher-like phrase '{forbidden}': {pin_resp['peer_response']['message']}",
        )


def test_new_cosmic_and_mistake_features(base_url: str) -> None:
    """Verify peer wrong-pin phrasing, 3-word text + story images, 3-mistake auto-advance, >2 mission rule, M4 wrong-pin fix, and 0m escape."""
    rst, _ = _http_request(base_url, "POST", "/learner/student_a/reset")
    _assert(rst == 200, "Reset before cosmic feature checks failed")

    # 1. Story artwork + 3-word simple gray text check on every week
    _, wks0 = _http_request(base_url, "GET", "/weeks/student_a")
    _assert("bug_line" not in json.dumps(wks0), "bug_line leaked in /weeks")
    _assert(wks0["monster_distance"] == 65, f"Expected initial 65m, got {wks0['monster_distance']}")
    _assert(wks0["monster_caught"] is False and wks0["escape_challenge"] is None, "Clean reset must not be caught")
    for w in wks0["weeks"]:
        word_count = len(w["summary"].split())
        _assert(1 <= word_count <= 3, f"Week {w['week_id']} summary must be <= 3 words, got: {w['summary']!r}")
        _assert(
            isinstance(w.get("story_image"), str)
            and w["story_image"].startswith("/story/")
            and w["story_image"].endswith(".png"),
            f"Week {w['week_id']} missing /story/*.png artwork: {w.get('story_image')!r}",
        )
        _assert(bool(w.get("story_image_alt")), f"Week {w['week_id']} missing story_image_alt")

    # 2. Flow A M4 soft-lock check: wrong pin inside M4 still lets hold_firm unlock Week 7
    st_m1p, _ = _http_request(
        base_url,
        "POST",
        "/weeks/week_6/warmup",
        payload={"learner_id": "student_a", "selected_condition_id": "cond_right_smallest"},
    )
    _assert(st_m1p == 200, "M1 pass failed")

    _, start_w6_m2 = _http_request(
        base_url,
        "POST",
        "/session/start",
        payload={
            "learner_id": "student_a",
            "chapter_id": "chapter_week6_min_heap",
            "week_id": "week_6",
            "mission_key": "m2",
        },
    )
    sid_w6_a = start_w6_m2["session"]["session_id"]
    pst_bad, pin_bad = _http_request(
        base_url,
        "POST",
        "/session/pin",
        payload={
            "session_id": sid_w6_a,
            "line_number": 4,
            "concept_tool": "Wrong Formula",
            "reason": "Checking line 4 first.",
            "demo_mode": True,
        },
    )
    _assert(pst_bad == 200 and not pin_bad["pin_correct"], "Line 4 wrong pin must fail")
    _assert_clean_peer_wrong_pin(pin_bad)
    _assert(pin_bad["mistake_count"] == 1 and pin_bad["solution_summary"] is None, "1st wrong pin must not reveal solution")

    _http_request(
        base_url,
        "POST",
        "/session/pin",
        payload={
            "session_id": sid_w6_a,
            "line_number": 9,
            "concept_tool": "Boundary / Termination",
            "reason": "Line 9 compares arr[right] < arr[i] instead of arr[smallest], breaking heap order.",
            "demo_mode": True,
        },
    )
    _http_request(
        base_url,
        "POST",
        "/session/verify",
        payload={"session_id": sid_w6_a, "array": [18, 5, 8, 10, 9], "demo_mode": True},
    )
    _http_request(
        base_url,
        "POST",
        "/session/pushback",
        payload={
            "session_id": sid_w6_a,
            "action": "hold_firm",
            "student_response": "Must compare arr[right] < arr[smallest] so parent <= both children.",
            "demo_mode": True,
        },
    )
    _http_request(
        base_url,
        "POST",
        "/mission/teach",
        payload={
            "learner_id": "student_a",
            "chapter_id": "chapter_week6_min_heap",
            "week_id": "week_6",
            "selected_option_id": "opt_pick_smallest",
            "student_explanation": "Both children can be smaller than the parent, so comparing arr[right] < arr[smallest] preserves the min-heap invariant.",
            "demo_mode": True,
        },
    )
    _, dream_a = _http_request(
        base_url,
        "POST",
        "/session/dream",
        payload={"session_id": sid_w6_a, "demo_mode": True},
    )
    _assert(dream_a["adaptation"]["action"] == "add_alex_drill", f"Expected add_alex_drill, got {dream_a['adaptation']}")

    _, wks_a = _http_request(base_url, "GET", "/weeks/student_a")
    wk6_a = next(w for w in wks_a["weeks"] if w["week_id"] == "week_6")
    _assert(not any("(Weakness Focus)" in m["title"] for m in wk6_a["missions"][:3]), "Tier 1 M1-M3 must not claim full-week focus")
    _assert("targets " in wk6_a["missions"][3]["summary"].lower(), "M4 drill summary must describe targeted weakness")

    m4_cid = wk6_a["missions"][3]["chapter_id"]
    _, start_m4 = _http_request(
        base_url,
        "POST",
        "/session/start",
        payload={
            "learner_id": "student_a",
            "chapter_id": m4_cid,
            "week_id": "week_6",
            "mission_key": "m4_drill",
        },
    )
    sid_m4 = start_m4["session"]["session_id"]
    _, pin_m4_bad = _http_request(
        base_url,
        "POST",
        "/session/pin",
        payload={
            "session_id": sid_m4,
            "line_number": 1,
            "concept_tool": "Wrong Formula",
            "reason": "Testing mistake inside M4 drill.",
            "demo_mode": True,
        },
    )
    _assert(not pin_m4_bad["pin_correct"], "Line 1 inside M4 drill should be wrong pin")
    _assert_clean_peer_wrong_pin(pin_m4_bad)

    _, pin_m4_ok = _http_request(
        base_url,
        "POST",
        "/session/pin",
        payload={
            "session_id": sid_m4,
            "line_number": 3,
            "concept_tool": "Boundary / Termination",
            "reason": "Line 3 uses while i > 1 so child index 1 never checks root index 0.",
            "demo_mode": True,
        },
    )
    _assert(pin_m4_ok["pin_correct"], "Correct M4 pin line 3 failed")
    _, ver_m4 = _http_request(
        base_url,
        "POST",
        "/session/verify",
        payload={"session_id": sid_m4, "array": [5, 8, 10, 1], "demo_mode": True},
    )
    _assert(ver_m4["verifier_result"]["bug_confirmed"], "M4 verify must confirm sift_up bug")
    _, push_m4 = _http_request(
        base_url,
        "POST",
        "/session/pushback",
        payload={
            "session_id": sid_m4,
            "action": "hold_firm",
            "student_response": "while i > 0 is required so child index 1 swaps with root index 0.",
            "demo_mode": True,
        },
    )
    _assert(push_m4["room_unlocked"] is True, "M4 hold_firm must unlock room")
    _assert(
        push_m4.get("week_unlocked_next") == "week_7",
        f"M4 hold_firm must unlock week_7 even after an M4 mistake, got {push_m4.get('week_unlocked_next')}",
    )
    _, wks_after_m4 = _http_request(base_url, "GET", "/weeks/student_a")
    wk7_unlocked = next(w for w in wks_after_m4["weeks"] if w["week_id"] == "week_7")
    _assert(wk7_unlocked["locked"] is False, "Week 7 must be unlocked after M4 completion")

    # 3. 3-mistake solution reveal & auto-advance across M1, M2, M3 + regenerate_week
    _http_request(base_url, "POST", "/learner/student_a/reset")
    w1_resps = []
    for step in range(3):
        st_w, w_resp = _http_request(
            base_url,
            "POST",
            "/weeks/week_6/warmup",
            payload={"learner_id": "student_a", "selected_condition_id": "cond_right_parent"},
        )
        _assert(st_w == 200 and not w_resp["passed"], f"Warmup wrong try {step + 1} failed unexpectedly")
        _assert("bug_line" not in json.dumps(w_resp), "bug_line leaked in warmup response")
        w1_resps.append(w_resp)
    _assert(not w1_resps[0]["solution_revealed"] and w1_resps[0]["mistake_count"] == 1 and w1_resps[0]["solution_summary"] is None, "M1 mistake 1 mismatch")
    _assert(w1_resps[0]["monster_distance"] == 50, f"Expected 50m after -15 warmup mistake, got {w1_resps[0]['monster_distance']}")
    _assert(not w1_resps[1]["solution_revealed"] and w1_resps[1]["mistake_count"] == 2 and w1_resps[1]["solution_summary"] is None, "M1 mistake 2 mismatch")
    _assert(w1_resps[2]["solution_revealed"] is True and bool(w1_resps[2]["solution_summary"]), "3rd M1 mistake must reveal solution")
    _assert(w1_resps[2]["mistake_count"] == 3 and "m1" in w1_resps[2]["completed_missions"], "3rd M1 mistake must mark M1 auto-solved")

    _, wks_auto1 = _http_request(base_url, "GET", "/weeks/student_a")
    wk6_auto1 = next(w for w in wks_auto1["weeks"] if w["week_id"] == "week_6")
    _assert(wk6_auto1["missions"][0]["auto_solved"] is True and wk6_auto1["missions"][0]["completed"] is True, "M1 must show auto_solved=True")
    _assert(wk6_auto1["missions"][1]["locked"] is False, "Door 2 must unlock after M1 3-mistake auto-advance")

    # M2 3 wrong pins -> reveals solution & unlocks Door 3 (also hits 0m capture mid-way, then breaks free)
    _, start_auto_m2 = _http_request(
        base_url,
        "POST",
        "/session/start",
        payload={
            "learner_id": "student_a",
            "chapter_id": "chapter_week6_min_heap",
            "week_id": "week_6",
            "mission_key": "m2",
        },
    )
    sid_auto_m2 = start_auto_m2["session"]["session_id"]
    pin_resps = []
    for step in range(3):
        st_p, p_resp = _http_request(
            base_url,
            "POST",
            "/session/pin",
            payload={
                "session_id": sid_auto_m2,
                "line_number": 1,
                "concept_tool": "Wrong Formula",
                "reason": "Wrong line guess.",
                "demo_mode": True,
            },
        )
        _assert(st_p == 200 and not p_resp["pin_correct"], f"Pin wrong try {step + 1} expected fail")
        if step < 2:
            _assert("bug_line" not in json.dumps(p_resp), "bug_line leaked before 3rd M2 mistake")
            _assert(p_resp["solution_revealed"] is False and p_resp["solution_summary"] is None, "Solution leaked before 3rd M2 mistake")
        pin_resps.append(p_resp)
    _assert(pin_resps[1]["monster_distance"] == 0 and pin_resps[1]["monster_caught"] is True, "2nd wrong pin after M1 must reach 0m caught")
    _assert(pin_resps[2]["mistake_count"] == 3 and pin_resps[2]["solution_revealed"] is True and bool(pin_resps[2]["solution_summary"]), "3rd M2 mistake must reveal solution")
    _assert("bug_line" not in json.dumps(pin_resps[2]), "Raw key bug_line must never appear")

    _, wks_auto2 = _http_request(base_url, "GET", "/weeks/student_a")
    wk6_auto2 = next(w for w in wks_auto2["weeks"] if w["week_id"] == "week_6")
    _assert(wk6_auto2["missions"][1]["auto_solved"] is True and wk6_auto2["missions"][2]["locked"] is False, "Door 3 must unlock after M2 3-mistake auto-advance")
    _assert(wks_auto2["monster_caught"] is True and wks_auto2["escape_challenge"] is not None, "Expected 0m escape challenge to be active")

    # Break free from 0m before M3 so escape clears back to 35m
    esc0 = wks_auto2["escape_challenge"]
    st_e_ok, res_e_ok = _http_request(
        base_url,
        "POST",
        "/learner/student_a/escape/submit",
        payload={
            "challenge_id": esc0["challenge_id"],
            "selected_condition_id": "cond_gt0" if any(o["condition_id"] == "cond_gt0" for o in esc0["options"]) else esc0["options"][1]["condition_id"],
        },
    )
    if st_e_ok == 200 and not res_e_ok["escaped"]:
        for opt in esc0["options"]:
            _, res_e_ok = _http_request(
                base_url,
                "POST",
                "/learner/student_a/escape/submit",
                payload={"challenge_id": esc0["challenge_id"], "selected_condition_id": opt["condition_id"]},
            )
            if res_e_ok["escaped"]:
                break
    _assert(res_e_ok["escaped"] is True and res_e_ok["monster_distance"] == 35 and res_e_ok["monster_caught"] is False, f"Escape failed: {res_e_ok}")

    # M3 3 wrong teaches -> reveals solution & unlocks Dreamer + Dreamer triggers regenerate_week
    teach_resps = []
    for step in range(3):
        st_t, t_resp = _http_request(
            base_url,
            "POST",
            "/mission/teach",
            payload={
                "learner_id": "student_a",
                "chapter_id": "chapter_week6_min_heap",
                "week_id": "week_6",
                "selected_option_id": "opt_wrong_rule",
                "student_explanation": "Wrong guess without invariant reasoning.",
                "demo_mode": True,
            },
        )
        _assert(st_t == 200 and not t_resp["passed"], f"Teach wrong try {step + 1} expected fail")
        if step < 2:
            _assert("bug_line" not in json.dumps(t_resp), "bug_line leaked in M3 teach")
            _assert(t_resp["solution_revealed"] is False and t_resp["solution_summary"] is None, "M3 must not reveal before 3rd mistake")
        teach_resps.append(t_resp)
    _assert(teach_resps[2]["solution_revealed"] is True and bool(teach_resps[2]["solution_summary"]), "3rd M3 mistake must reveal solution")
    _assert(teach_resps[2]["mistake_count"] == 3 and teach_resps[2]["next_mission_id"] == "mission_4_dreamer_boss", "3rd M3 mistake must auto-advance to Dreamer")

    _, dream_b = _http_request(
        base_url,
        "POST",
        "/session/dream",
        payload={"session_id": sid_auto_m2, "demo_mode": True},
    )
    _assert(dream_b["adaptation"]["action"] == "regenerate_week" and dream_b["adaptation"]["pending_regeneration"] is True, "Repeated mistakes must trigger regenerate_week")

    st_reg, reg_resp = _http_request(
        base_url,
        "POST",
        "/weeks/week_6/regenerate",
        payload={"learner_id": "student_a"},
    )
    _assert(st_reg == 200, f"Week 6 regenerate failed: {st_reg} {reg_resp}")
    _, wks_regen = _http_request(base_url, "GET", "/weeks/student_a")
    _assert("bug_line" not in json.dumps(wks_regen), "bug_line leaked in regenerated /weeks")
    wk6_regen = next(w for w in wks_regen["weeks"] if w["week_id"] == "week_6")
    _assert(wk6_regen["adaptation_mode"] == "regenerate_week" and wk6_regen["completed_count"] == 0, "Regenerated week must reset progress cleanly")
    _assert(wk6_regen["chapter_id"] != "chapter_week6_min_heap", f"Regenerated week_6 must pick distinct variant, got {wk6_regen['chapter_id']}")
    _assert(all(not m["auto_solved"] for m in wk6_regen["missions"]), "Regenerated missions must clear auto_solved flags")
    _assert(1 <= len(wk6_regen["summary"].split()) <= 3, f"Regenerated summary must stay <= 3 words, got {wk6_regen['summary']!r}")

    # 4. Flow C: >= 2 doors with >= 1 mistake each (even after passing) -> regenerate_week
    _http_request(base_url, "POST", "/learner/student_a/reset")
    _http_request(base_url, "POST", "/weeks/week_6/warmup", payload={"learner_id": "student_a", "selected_condition_id": "cond_right_parent"})
    st_c1, w_c1_ok = _http_request(base_url, "POST", "/weeks/week_6/warmup", payload={"learner_id": "student_a", "selected_condition_id": "cond_right_smallest"})
    _assert(st_c1 == 200 and w_c1_ok["passed"], "Flow C warmup pass failed")

    _, start_c2 = _http_request(
        base_url,
        "POST",
        "/session/start",
        payload={"learner_id": "student_a", "chapter_id": "chapter_week6_min_heap", "week_id": "week_6", "mission_key": "m2"},
    )
    sid_c2 = start_c2["session"]["session_id"]
    _http_request(base_url, "POST", "/session/pin", payload={"session_id": sid_c2, "line_number": 1, "concept_tool": "Wrong Formula", "reason": "One M2 mistake.", "demo_mode": True})
    _http_request(base_url, "POST", "/session/pin", payload={"session_id": sid_c2, "line_number": 9, "concept_tool": "Boundary / Termination", "reason": "Line 9 compares arr[right] < arr[i] instead of arr[smallest].", "demo_mode": True})
    _http_request(base_url, "POST", "/session/verify", payload={"session_id": sid_c2, "array": [18, 5, 8, 10, 9], "demo_mode": True})
    st_c2_hold, push_c2 = _http_request(base_url, "POST", "/session/pushback", payload={"session_id": sid_c2, "action": "hold_firm", "student_response": "Must compare arr[right] < arr[smallest] so parent <= both children.", "demo_mode": True})
    _assert(st_c2_hold == 200 and push_c2["room_unlocked"], "Flow C M2 hold_firm pass failed")

    st_c3, teach_c3 = _http_request(
        base_url,
        "POST",
        "/mission/teach",
        payload={"learner_id": "student_a", "chapter_id": "chapter_week6_min_heap", "week_id": "week_6", "selected_option_id": "opt_pick_smallest", "student_explanation": "Both children can be smaller than the parent, so comparing arr[right] < arr[smallest] preserves the min-heap invariant.", "demo_mode": True},
    )
    _assert(st_c3 == 200 and teach_c3["passed"], "Flow C M3 clean pass failed")

    _, dream_c = _http_request(base_url, "POST", "/session/dream", payload={"session_id": sid_c2, "demo_mode": True})
    _assert(
        dream_c["adaptation"]["action"] == "regenerate_week"
        and dream_c["adaptation"]["pending_regeneration"] is True
        and "2 doors" in dream_c["adaptation"]["reason"],
        f"Expected >=2 doors with mistakes to trigger regenerate_week, got {dream_c['adaptation']}",
    )
    _, wks_c_pre = _http_request(base_url, "GET", "/weeks/student_a")
    wk7_c_pre = next(w for w in wks_c_pre["weeks"] if w["week_id"] == "week_7")
    _assert(wk7_c_pre["locked"] is True, "Week 7 must stay locked when Week 6 requires repeating")

    st_c_reg, reg_c_resp = _http_request(
        base_url,
        "POST",
        "/weeks/week_6/regenerate",
        payload={"learner_id": "student_a"},
    )
    _assert(st_c_reg == 200, f"Flow C Week 6 regenerate failed: {st_c_reg} {reg_c_resp}")
    _, wks_c_post = _http_request(base_url, "GET", "/weeks/student_a")
    wk6_c_post = next(w for w in wks_c_post["weeks"] if w["week_id"] == "week_6")
    _assert(
        wk6_c_post["adaptation_mode"] == "regenerate_week" and wk6_c_post["completed_count"] == 0,
        f"Flow C regenerated week_6 must reset progress cleanly, got {wk6_c_post}",
    )

    # 5. Flow D: Dedicated 0m Monster Capture & Weakness-Targeted Escape Exercise
    _http_request(base_url, "POST", "/learner/student_a/reset")
    for _ in range(3):
        _http_request(base_url, "POST", "/weeks/week_6/warmup", payload={"learner_id": "student_a", "selected_condition_id": "cond_right_parent"})
    _, start_d2 = _http_request(
        base_url,
        "POST",
        "/session/start",
        payload={"learner_id": "student_a", "chapter_id": "chapter_week6_min_heap", "week_id": "week_6", "mission_key": "m2"},
    )
    sid_d2 = start_d2["session"]["session_id"]
    for _ in range(2):
        _http_request(base_url, "POST", "/session/pin", payload={"session_id": sid_d2, "line_number": 1, "concept_tool": "Wrong Formula", "reason": "Reach 0m capture.", "demo_mode": True})

    _, wks_d = _http_request(base_url, "GET", "/weeks/student_a")
    _assert(wks_d["monster_caught"] is True and wks_d["monster_distance"] == 0, f"Expected 0m monster_caught=True, got {wks_d['monster_distance']}m")
    esc_d = wks_d["escape_challenge"]
    _assert(esc_d is not None, "Expected non-null escape_challenge at 0m")
    _assert(
        esc_d["targeted_weakness_code"] in ("warmup_rule_error", "wrong_line_pin"),
        f"Escape challenge must target logged weakness, got {esc_d['targeted_weakness_code']}",
    )
    _assert("bug_line" not in json.dumps(esc_d), "bug_line leaked in escape_challenge")

    wrong_opt_id = next((o["condition_id"] for o in esc_d["options"] if o["condition_id"] == "cond_gt1"), esc_d["options"][0]["condition_id"])
    right_opt_id = next((o["condition_id"] for o in esc_d["options"] if o["condition_id"] == "cond_gt0"), esc_d["options"][-1]["condition_id"])
    st_ew, res_ew = _http_request(
        base_url,
        "POST",
        "/learner/student_a/escape/submit",
        payload={"challenge_id": esc_d["challenge_id"], "selected_condition_id": wrong_opt_id},
    )
    _assert(st_ew == 200 and res_ew["passed"] is False and res_ew["escaped"] is False, f"Wrong escape option must fail: {res_ew}")
    _assert(res_ew["monster_distance"] == 0 and res_ew["monster_caught"] is True, "Wrong escape must keep 0m caught state")

    st_er, res_er = _http_request(
        base_url,
        "POST",
        "/learner/student_a/escape/submit",
        payload={"challenge_id": esc_d["challenge_id"], "selected_condition_id": right_opt_id},
    )
    _assert(st_er == 200 and res_er["passed"] is True and res_er["escaped"] is True, f"Right escape option must pass: {res_er}")
    _assert(res_er["monster_distance"] == 35 and res_er["monster_caught"] is False, "Successful escape must push Glitch Hound to 35m")

    _, wks_after_escape = _http_request(base_url, "GET", "/weeks/student_a")
    _assert(wks_after_escape["monster_caught"] is False and wks_after_escape["monster_distance"] == 35, "Escape must persist 35m distance")
    _assert(wks_after_escape["escape_challenge"] is None, "Successful escape must clear escape_challenge")

    rst_clean, _ = _http_request(base_url, "POST", "/learner/student_a/reset")
    _assert(rst_clean == 200, "Cleanup reset failed")


def _http_multipart(
    base_url: str,
    path: str,
    fields: dict[str, str],
    file_field: tuple[str, str, str, bytes],
) -> tuple[int, Any]:
    boundary = "----PeerQuestBoundary7d9e1a"
    chunks: list[bytes] = []
    for key, val in fields.items():
        chunks.append(
            (
                f"--{boundary}\r\n"
                f'Content-Disposition: form-data; name="{key}"\r\n\r\n'
                f"{val}\r\n"
            ).encode("utf-8")
        )
    fname_key, fname, ctype, fbytes = file_field
    chunks.append(
        (
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="{fname_key}"; filename="{fname}"\r\n'
            f"Content-Type: {ctype}\r\n\r\n"
        ).encode("utf-8")
        + fbytes
        + b"\r\n"
    )
    chunks.append(f"--{boundary}--\r\n".encode("utf-8"))
    body = b"".join(chunks)
    req = urllib.request.Request(
        f"{base_url}{path}",
        data=body,
        headers={
            "Accept": "application/json",
            "Content-Type": f"multipart/form-data; boundary={boundary}",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as err:
        raw = err.read().decode("utf-8")
        try:
            return err.code, json.loads(raw)
        except json.JSONDecodeError:
            return err.code, raw


def _solve_custom_or_core_week(
    base_url: str,
    week: dict[str, Any],
    *,
    generated_record: Optional[dict[str, Any]] = None,
) -> None:
    """Solve M1 -> M2 -> M3 -> Dreamer cleanly for any core or added week."""
    wk_id = week["week_id"]
    if generated_record and generated_record.get("custom_warmup"):
        cond_id = generated_record["custom_warmup"]["correct_option_id"]
    else:
        algo = week["algorithm"]
        cond_map = {
            "min_heap_sift_down": "cond_right_smallest",
            "bst_locate": "cond_ge",
            "hash_linear_probing": "cond_eq_neg1",
            "binary_search": "cond_le",
            "insertion_sort": "cond_ge0",
            "binary_search_first_occurrence": "cond_left",
        }
        cond_id = cond_map.get(algo, "cond_le")

    st_w, w_resp = _http_request(
        base_url,
        "POST",
        f"/weeks/{wk_id}/warmup",
        payload={"learner_id": "student_a", "selected_condition_id": cond_id},
    )
    _assert(st_w == 200 and w_resp["passed"], f"Warmup pass failed for {wk_id}: {w_resp}")

    sid, _ = _solve_bug_hunt(
        base_url,
        learner_id="student_a",
        chapter_id=week["chapter_id"],
        week_id=wk_id,
        mission_key="m2",
    )
    if generated_record and generated_record.get("custom_teach"):
        t_opt = generated_record["custom_teach"]["correct_option_id"]
        t_expl = generated_record["custom_teach"]["sample_explanation"]
    else:
        t_opt = week["demo_teach_option_id"]
        t_expl = week["demo_teach_sample"]

    st_t, t_resp = _http_request(
        base_url,
        "POST",
        "/mission/teach",
        payload={
            "learner_id": "student_a",
            "chapter_id": week["chapter_id"],
            "week_id": wk_id,
            "selected_option_id": t_opt,
            "student_explanation": t_expl,
            "demo_mode": True,
        },
    )
    _assert(st_t == 200 and t_resp["passed"], f"Teach pass failed for {wk_id}: {t_resp}")

    st_d, d_resp = _http_request(
        base_url,
        "POST",
        "/session/dream",
        payload={"session_id": sid, "demo_mode": True},
    )
    _assert(st_d == 200, f"Dreamer failed for {wk_id}: {d_resp}")


def test_added_weeks_artwork_and_clarity(base_url: str) -> None:
    """Verify logo/monster assets, added-week unlock/lock & sorting, non-repeating art, and plain-English text."""
    public_dir = REPO_ROOT / "frontend" / "public"
    required_assets = [
        "peerquest-mark.png",
        "story/hound-avatar.png",
        "story/hero-vault-chase.png",
        "story/hound-caught.png",
        "story/week-6-heap-spire.png",
        "story/week-7-tree-sanctum.png",
        "story/week-8-hash-tunnel.png",
        "story/wing-01-recursion-prism.png",
        "story/wing-02-sanctum-spire.png",
        "story/wing-03-vault-tunnel.png",
        "story/wing-04-archive-citadel.png",
        "story/wing-05-prism-labyrinth.png",
    ]
    for rel in required_assets:
        p = public_dir / rel
        _assert(p.exists() and p.stat().st_size > 1000, f"Missing or empty asset: {p}")

    generated_files_to_clean: list[Path] = []
    try:
        # 1. Unlock/lock rules & sorting & unique non-repeating artwork across 9 weeks
        _http_request(base_url, "POST", "/learner/student_a/reset")

        def upload_week(week_label: str, theme: str, text: str) -> dict[str, Any]:
            st_u, rec = _http_multipart(
                base_url,
                "/chapters/generate",
                {"learner_id": "student_a", "week_label": week_label, "theme": theme, "demo_mode": "true"},
                ("slides_file", f"{week_label.replace(' ', '_').lower()}.txt", "text/plain", text.encode("utf-8")),
            )
            _assert(st_u == 200, f"Upload {week_label} failed: {st_u} {rec}")
            img = rec.get("story_image") or ""
            if "wing-gen-" in img:
                generated_files_to_clean.append(public_dir / img.lstrip("/"))
            return rec

        # Before accessible Week 6 -> Week 5 must be unlocked & sorted before Week 6
        rec_w5 = upload_week("Week 5", "Graph Traversal", "Breadth-first search and shortest paths in graphs.\n")
        _, wks_1 = _http_request(base_url, "GET", "/weeks/student_a")
        _assert(
            [w["week_number"] for w in wks_1["weeks"]] == [5, 6, 7, 8],
            f"Expected chronological [5, 6, 7, 8], got {[w['week_number'] for w in wks_1['weeks']]}",
        )
        w5 = next(w for w in wks_1["weeks"] if w["week_number"] == 5)
        _assert(w5["locked"] is False, "Week 5 added before accessible Week 6 must be unlocked")
        _assert(1 <= len(w5["summary"].split()) <= 3, f"Week 5 summary >3 words: {w5['summary']!r}")
        for forbidden in ("bonus", "side quest", "practice", "uploaded"):
            blob = f"{w5['vault_wing']} {w5['story_quest']} {w5['summary']} {w5['title']}".lower()
            _assert(forbidden not in blob, f"Added week leaked non-native word '{forbidden}': {blob}")

        # After accessible Week 6 & locked Weeks 7-8 -> Week 9 and Week 10 must be locked
        upload_week("Week 9", "Dynamic Programming", "Memoization and optimal substructure in dynamic programming.\n")
        upload_week("Week 10", "Greedy Scheduling", "Interval scheduling greedy choice property and proof.\n")
        _, wks_2 = _http_request(base_url, "GET", "/weeks/student_a")
        _assert(
            [w["week_number"] for w in wks_2["weeks"]] == [5, 6, 7, 8, 9, 10],
            f"Expected [5, 6, 7, 8, 9, 10], got {[w['week_number'] for w in wks_2['weeks']]}",
        )
        w9 = next(w for w in wks_2["weeks"] if w["week_number"] == 9)
        w10 = next(w for w in wks_2["weeks"] if w["week_number"] == 10)
        _assert(w9["locked"] is True and w10["locked"] is True, "Weeks 9 and 10 must be locked")

        st_lk_w, _ = _http_request(
            base_url,
            "POST",
            f"/weeks/{w9['week_id']}/warmup",
            payload={"learner_id": "student_a", "selected_condition_id": "opt_1"},
        )
        _assert(st_lk_w == 403, f"Locked Week 9 warmup must return 403, got {st_lk_w}")
        st_lk_s, _ = _http_request(
            base_url,
            "POST",
            "/session/start",
            payload={
                "learner_id": "student_a",
                "chapter_id": w9["chapter_id"],
                "week_id": w9["week_id"],
                "mission_key": "m2",
            },
        )
        _assert(st_lk_s == 403, f"Locked Week 9 session/start must return 403, got {st_lk_s}")

        # Before accessible Week 5 -> Week 4 must be unlocked & first
        upload_week("Week 4", "Asymptotic Bounds", "Big-O upper bounds and recurrence runtime analysis.\n")
        # Upload Weeks 11 & 12 to exhaust the 5 curated pool images and verify procedural PNG generation
        upload_week("Week 11", "Network Flow", "Max-flow min-cut theorem and augmenting paths.\n")
        upload_week("Week 12", "String Matching", "Prefix function and linear string pattern matching.\n")

        _, wks_3 = _http_request(base_url, "GET", "/weeks/student_a")
        _assert(
            [w["week_number"] for w in wks_3["weeks"]] == [4, 5, 6, 7, 8, 9, 10, 11, 12],
            f"Expected [4..12], got {[w['week_number'] for w in wks_3['weeks']]}",
        )
        w4 = next(w for w in wks_3["weeks"] if w["week_number"] == 4)
        _assert(w4["locked"] is False, "Week 4 added before accessible Week 5 must be unlocked")
        imgs = [w["story_image"] for w in wks_3["weeks"]]
        _assert(len(set(imgs)) == len(imgs), f"Duplicate story images found across 9 weeks: {imgs}")
        for img_url in imgs:
            disk_file = public_dir / img_url.lstrip("/")
            _assert(disk_file.exists(), f"Missing image file on disk: {disk_file}")
            _assert(disk_file.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n", f"Invalid PNG header: {disk_file}")
        _assert(len(generated_files_to_clean) >= 1, "Expected procedural wing-gen-*.png generation on 6th+ upload")

        # 2. Sequential progression across Week 5 -> Week 6 -> Week 7 -> Week 8 -> Week 9
        _http_request(base_url, "POST", "/learner/student_a/reset")
        rec_w5_b = upload_week("Week 5", "Graph Traversal", "Breadth-first search and shortest paths in graphs.\n")
        rec_w9_b = upload_week("Week 9", "Dynamic Programming", "Memoization and optimal substructure in dynamic programming.\n")
        _, wks_seq0 = _http_request(base_url, "GET", "/weeks/student_a")
        w5_b = next(w for w in wks_seq0["weeks"] if w["week_number"] == 5)
        w9_b = next(w for w in wks_seq0["weeks"] if w["week_number"] == 9)
        _assert(w5_b["locked"] is False and w9_b["locked"] is True, "Initial Week 5 open, Week 9 locked")

        # Clearing Week 5 must NOT unlock Week 7 (Week 6 is already open)
        _solve_custom_or_core_week(base_url, w5_b, generated_record=rec_w5_b)
        _, wks_seq1 = _http_request(base_url, "GET", "/weeks/student_a")
        _assert(
            next(w for w in wks_seq1["weeks"] if w["week_id"] == "week_7")["locked"] is True,
            "Clearing Week 5 must NOT unlock Week 7 while Week 6 is pending",
        )
        _assert(wks_seq1["escaped_vault"] is False, "Clearing Week 5 must not finish vault")

        for target_wk_num in (6, 7, 8):
            _, wks_cur = _http_request(base_url, "GET", "/weeks/student_a")
            wk_obj = next(w for w in wks_cur["weeks"] if w["week_number"] == target_wk_num)
            _solve_custom_or_core_week(base_url, wk_obj)

        _, wks_after_8 = _http_request(base_url, "GET", "/weeks/student_a")
        w9_unlocked = next(w for w in wks_after_8["weeks"] if w["week_number"] == 9)
        _assert(w9_unlocked["locked"] is False, "Clearing Week 8 must sequentially unlock added Week 9")
        _assert(wks_after_8["escaped_vault"] is False, "Vault must stay active until final Week 9 is cleared")

        _solve_custom_or_core_week(base_url, w9_unlocked, generated_record=rec_w9_b)
        _, wks_final = _http_request(base_url, "GET", "/weeks/student_a")
        _assert(wks_final["escaped_vault"] is True and wks_final["monster_distance"] == 100, "Clearing final Week 9 must escape vault to 100m")

        # 3. Plain-English mistake, solution, and Dreamer regeneration wording
        _http_request(base_url, "POST", "/learner/student_a/reset")
        w_m1 = []
        for _ in range(3):
            _, r = _http_request(
                base_url,
                "POST",
                "/weeks/week_6/warmup",
                payload={"learner_id": "student_a", "selected_condition_id": "cond_right_parent"},
            )
            w_m1.append(r)
        fb0 = w_m1[0]["feedback"]
        _assert("Mission 2 Patch" not in fb0 and "cond_" not in fb0, f"Warmup mistake feedback leaked raw jargon: {fb0}")
        sol3 = w_m1[2]["solution_summary"] or ""
        _assert("Correct rule:" in sol3 and "Why it works:" in sol3, f"3rd mistake solution summary must be structured: {sol3}")

        # Trigger regeneration via mistakes across all 3 doors
        _http_request(base_url, "POST", "/learner/student_a/reset")
        _http_request(base_url, "POST", "/weeks/week_6/warmup", payload={"learner_id": "student_a", "selected_condition_id": "cond_right_parent"})
        _http_request(base_url, "POST", "/weeks/week_6/warmup", payload={"learner_id": "student_a", "selected_condition_id": "cond_right_smallest"})
        _, s_pin = _http_request(base_url, "POST", "/session/start", payload={"learner_id": "student_a", "chapter_id": "chapter_week6_min_heap", "week_id": "week_6", "mission_key": "m2"})
        sid_p = s_pin["session"]["session_id"]
        _http_request(base_url, "POST", "/session/pin", payload={"session_id": sid_p, "line_number": 1, "concept_tool": "Wrong Formula", "reason": "Wrong guess.", "demo_mode": True})
        _http_request(base_url, "POST", "/session/pin", payload={"session_id": sid_p, "line_number": 9, "concept_tool": "Boundary / Termination", "reason": "Line 9 compares arr[right] < arr[i] instead of arr[smallest].", "demo_mode": True})
        _http_request(base_url, "POST", "/session/verify", payload={"session_id": sid_p, "array": [18, 5, 8, 10, 9], "demo_mode": True})
        _http_request(base_url, "POST", "/session/pushback", payload={"session_id": sid_p, "action": "hold_firm", "student_response": "Must compare arr[right] < arr[smallest] so parent <= both children.", "demo_mode": True})
        _http_request(base_url, "POST", "/mission/teach", payload={"learner_id": "student_a", "chapter_id": "chapter_week6_min_heap", "week_id": "week_6", "selected_option_id": "opt_wrong_rule", "student_explanation": "Short wrong answer.", "demo_mode": True})
        _http_request(base_url, "POST", "/mission/teach", payload={"learner_id": "student_a", "chapter_id": "chapter_week6_min_heap", "week_id": "week_6", "selected_option_id": "opt_pick_smallest", "student_explanation": "Both children can be smaller than the parent, so comparing arr[right] < arr[smallest] preserves the min-heap invariant.", "demo_mode": True})
        _, d_plain = _http_request(base_url, "POST", "/session/dream", payload={"session_id": sid_p, "demo_mode": True})
        reason = d_plain["adaptation"]["reason"]
        _assert("Week 6" in reason and "Tip:" in reason, f"Dreamer reason missing readable Week 6 / Tip: {reason}")
        for raw_token in ("week_6", "mistake(s)", "Bug Line Detection", "False-Positive Pin", "Mission 2 Patch"):
            _assert(raw_token not in reason, f"Dreamer reason leaked raw token '{raw_token}': {reason}")
        _http_request(base_url, "POST", "/learner/student_a/reset")
    finally:
        for fp in generated_files_to_clean:
            if fp.exists() and "wing-gen-" in fp.name:
                fp.unlink()


def main() -> None:
    test_six_new_verifier_algorithms()
    with _run_memory_server() as base_url:
        test_dreamer_weakness_flows(base_url)
        test_new_cosmic_and_mistake_features(base_url)
        test_added_weeks_artwork_and_clarity(base_url)
    print("ALL DREAMER WEAKNESS & ADAPTATION CHECKS PASSED!")


if __name__ == "__main__":
    main()
