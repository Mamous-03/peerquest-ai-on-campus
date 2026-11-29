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

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import backend.main as main_module
from backend.storage import PeerQuestStore
from backend.verifier import grade_patch_mission, grade_teach_mission, verify_counterexample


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
    # Flow A: Pass Week 6 with 2 mistakes -> Tier 1 adds Mission 4 Alex drill
    # ------------------------------------------------------------------
    st_w1, w1_bad = _http_request(
        base_url,
        "POST",
        "/weeks/week_6/warmup",
        payload={"learner_id": "student_a", "selected_condition_id": "cond_right_parent"},
    )
    _assert(st_w1 == 200 and not w1_bad["passed"], "Wrong Week 6 warmup must fail")
    _assert(w1_bad["monster_distance"] < 65, "Wrong warmup must shrink Glitch Hound lead")

    st_w2, w1_ok = _http_request(
        base_url,
        "POST",
        "/weeks/week_6/warmup",
        payload={"learner_id": "student_a", "selected_condition_id": "cond_right_smallest"},
    )
    _assert(st_w2 == 200 and w1_ok["passed"], "Correct Week 6 warmup must pass")
    _assert(
        w1_ok["monster_distance"] > w1_bad["monster_distance"],
        "Passing warmup must push Glitch Hound lead forward",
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
        ("m1", "warmup_rule_error") in w6_logs
        and w6_logs[("m1", "warmup_rule_error")]["count"] == 1
        and w6_logs[("m1", "warmup_rule_error")]["passed_mission"] is True,
        "Warmup mistake count must persist after passing M1",
    )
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
    _assert(len(prog_mid["weakness_logs"]) >= 2, "Progress endpoint must expose weakness_logs")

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
        w6_logs_after[("m1", "warmup_rule_error")]["count"] == 1
        and w6_logs_after[("m1", "warmup_rule_error")]["cycle_count"] == 0,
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


def main() -> None:
    test_six_new_verifier_algorithms()
    with _run_memory_server() as base_url:
        test_dreamer_weakness_flows(base_url)
    print("ALL DREAMER WEAKNESS & ADAPTATION CHECKS PASSED!")


if __name__ == "__main__":
    main()
