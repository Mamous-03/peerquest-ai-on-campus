"""Pure deterministic Python Code Verifier and concession guardrails for PeerQuest."""

from typing import Any, Optional

from backend.contracts.schemas import (
    PatchBlockSchema,
    PatchConditionOptionSchema,
    PatchPuzzleSchema,
    PatchTestCaseResult,
    TeachOptionSchema,
    TeachPuzzleSchema,
    TracePuzzleSchema,
    TraceStepPromptSchema,
    TraceStepResultSchema,
    TraceStepSubmission,
    VerifierResultSchema,
)

MAX_ARRAY_LENGTH = 25
BINARY_SEARCH_STEP_BUDGET = 64
INSERTION_SORT_STEP_BUDGET = 400


def _format_output(value: Any) -> str:
    """Format verifier output values deterministically for display."""
    if isinstance(value, list):
        return "[" + ", ".join(str(item) for item in value) + "]"
    return str(value)


def _error_result(
    algorithm: str,
    arr: list[int],
    target: Optional[int],
    run_fixed_version: bool,
    step_budget: int,
    message: str,
) -> VerifierResultSchema:
    """Construct a structured invalid-input verifier result."""
    return VerifierResultSchema(
        algorithm=algorithm,
        valid_input=False,
        error=message,
        input_array=list(arr),
        target=target,
        run_fixed_version=run_fixed_version,
        actual_output=None,
        reference_output=None,
        actual_text="N/A",
        expected_text="N/A",
        passed_buggy_code=False,
        bug_confirmed=False,
        reference_valid=False,
        steps_executed=0,
        step_budget=step_budget,
        budget_exceeded=False,
        trace=[f"INPUT_REJECTED: {message}"],
    )


def run_binary_search(
    arr: list[int],
    target: int,
    inclusive: bool,
    step_budget: int = BINARY_SEARCH_STEP_BUDGET,
) -> tuple[int, list[str], int, bool]:
    """Execute binary search with either buggy (<) or reference (<=) loop condition."""
    left = 0
    right = len(arr) - 1
    trace: list[str] = []
    steps = 0

    while left <= right if inclusive else left < right:
        steps += 1
        if steps > step_budget:
            trace.append(f"BUDGET_EXCEEDED after {step_budget} steps at L={left}, R={right}")
            return -1, trace, steps, True

        mid = (left + right) // 2
        trace.append(f"step={steps}: L={left}, R={right}, mid={mid}, arr[mid]={arr[mid]}")
        if arr[mid] == target:
            trace.append(f"MATCH at index {mid} -> return {mid}")
            return mid, trace, steps, False
        if arr[mid] < target:
            left = mid + 1
        else:
            right = mid - 1

    trace.append(f"EXIT loop at L={left}, R={right} -> return -1")
    return -1, trace, steps, False


def run_insertion_sort(
    arr: list[int],
    include_zero: bool,
    step_budget: int = INSERTION_SORT_STEP_BUDGET,
) -> tuple[list[int], list[str], int, bool]:
    """Execute insertion sort with either buggy (j > 0) or reference (j >= 0) inner bound."""
    values = list(arr)
    trace: list[str] = []
    steps = 0

    for i in range(1, len(values)):
        key = values[i]
        j = i - 1
        shifts = 0

        while (j >= 0 if include_zero else j > 0) and values[j] > key:
            steps += 1
            if steps > step_budget:
                trace.append(f"BUDGET_EXCEEDED after {step_budget} steps at i={i}, j={j}")
                return values, trace, steps, True
            values[j + 1] = values[j]
            j -= 1
            shifts += 1

        values[j + 1] = key
        trace.append(
            f"i={i}: key={key}, shifts={shifts}, placed_at={j + 1} -> {_format_output(values)}"
        )

    if len(values) <= 1:
        trace.append(f"Single-element or trivial array -> {_format_output(values)}")

    return values, trace, steps, False


def run_binary_search_first_occurrence(
    arr: list[int],
    target: int,
    keep_searching_left: bool,
    step_budget: int = BINARY_SEARCH_STEP_BUDGET,
) -> tuple[int, list[str], int, bool]:
    """Execute first-occurrence binary search with buggy early-return or reference invariant."""
    left = 0
    right = len(arr) - 1
    ans = -1
    trace: list[str] = []
    steps = 0

    while left <= right:
        steps += 1
        if steps > step_budget:
            trace.append(f"BUDGET_EXCEEDED after {step_budget} steps at L={left}, R={right}")
            return -1, trace, steps, True

        mid = (left + right) // 2
        trace.append(
            f"step={steps}: L={left}, R={right}, mid={mid}, arr[mid]={arr[mid]}, ans={ans}"
        )
        if arr[mid] == target:
            if not keep_searching_left:
                trace.append(f"EARLY_RETURN at index {mid} -> return {mid}")
                return mid, trace, steps, False
            ans = mid
            right = mid - 1
        elif arr[mid] < target:
            left = mid + 1
        else:
            right = mid - 1

    trace.append(f"EXIT loop at L={left}, R={right} -> return ans={ans}")
    return ans, trace, steps, False


def run_bst_locate(
    arr: list[int],
    target: int,
    inclusive_left: bool = True,
    step_budget: int = BINARY_SEARCH_STEP_BUDGET,
) -> tuple[int, list[str], int, bool]:
    """Execute external BST locate(k) over sorted keys with buggy (>) or reference (>=) rule."""
    left = 0
    right = len(arr) - 1
    trace: list[str] = []
    steps = 0

    while left < right:
        steps += 1
        if steps > step_budget:
            trace.append(f"BUDGET_EXCEEDED after {step_budget} steps at L={left}, R={right}")
            return -1, trace, steps, True

        mid = (left + right) // 2
        splitter_key = arr[mid]
        trace.append(
            f"step={steps}: range=[{left}..{right}], splitter={splitter_key}, target={target}"
        )
        go_left = splitter_key >= target if inclusive_left else splitter_key > target
        if go_left:
            trace.append(
                f"key({splitter_key}) {'>=' if inclusive_left else '>'} {target} -> left subtree"
            )
            right = mid
        else:
            trace.append(f"go right subtree (left={mid + 1})")
            left = mid + 1

    leaf = arr[left]
    result = leaf if leaf >= target else -1
    trace.append(
        f"LEAF index={left}, key={leaf} -> locate({target})={result if result != -1 else 'infinity (-1)'}"
    )
    return result, trace, steps, False


def run_min_heap_sift_down(
    arr: list[int],
    compare_smallest: bool = True,
    step_budget: int = INSERTION_SORT_STEP_BUDGET,
) -> tuple[list[int], list[str], int, bool]:
    """Execute 0-indexed min-heap siftDown(0) with buggy (arr[right] < arr[i]) or reference rule."""
    values = list(arr)
    n = len(values)
    i = 0
    steps = 0
    trace: list[str] = []

    while True:
        steps += 1
        if steps > step_budget:
            trace.append(f"BUDGET_EXCEEDED after {step_budget} steps at i={i}")
            return values, trace, steps, True

        left = 2 * i + 1
        right = 2 * i + 2
        if left >= n:
            trace.append(f"LEAF index={i}, val={values[i]} -> {_format_output(values)}")
            break

        smallest = i
        if values[left] < values[smallest]:
            smallest = left

        if compare_smallest:
            if right < n and values[right] < values[smallest]:
                smallest = right
        else:
            if right < n and values[right] < values[i]:
                smallest = right

        trace.append(
            f"step={steps}: i={i}({values[i]}), L={left}({values[left]}), "
            f"R={right}({values[right] if right < n else 'none'}) -> pick idx {smallest}({values[smallest]})"
        )
        if smallest == i:
            trace.append(f"HEAP_OK at i={i} -> {_format_output(values)}")
            break

        values[i], values[smallest] = values[smallest], values[i]
        i = smallest

    return values, trace, steps, False


def run_hash_linear_probing(
    arr: list[int],
    target: int,
    skip_tombstones: bool = True,
    step_budget: int = BINARY_SEARCH_STEP_BUDGET,
) -> tuple[int, list[str], int, bool]:
    """Execute open-addressing find(k) where -1=empty and -2=deleted tombstone."""
    m = len(arr)
    idx = target % m
    steps = 0
    trace: list[str] = []

    for _ in range(m):
        steps += 1
        if steps > step_budget:
            trace.append(f"BUDGET_EXCEEDED after {step_budget} steps at idx={idx}")
            return -1, trace, steps, True

        slot = arr[idx]
        trace.append(f"probe={steps}: slot={idx}, val={slot}, target={target}")
        if slot == target:
            trace.append(f"FOUND key {target} at slot {idx}")
            return idx, trace, steps, False
        if slot == -1:
            trace.append(f"EMPTY slot -1 at {idx} -> return -1")
            return -1, trace, steps, False
        if slot == -2 and not skip_tombstones:
            trace.append(f"STOPPED EARLY at deleted tombstone -2 (slot {idx}) -> return -1")
            return -1, trace, steps, False
        idx = (idx + 1) % m

    trace.append("TABLE_SCANNED -> return -1")
    return -1, trace, steps, False


def run_min_heap_sift_up(
    arr: list[int],
    check_root: bool = True,
    step_budget: int = INSERTION_SORT_STEP_BUDGET,
) -> tuple[list[int], list[str], int, bool]:
    """Execute 0-indexed min-heap siftUp from last element with buggy (i > 1) or reference (i > 0)."""
    values = list(arr)
    i = len(values) - 1
    steps = 0
    trace: list[str] = []

    while i > 0 if check_root else i > 1:
        steps += 1
        if steps > step_budget:
            trace.append(f"BUDGET_EXCEEDED after {step_budget} steps at i={i}")
            return values, trace, steps, True

        parent = (i - 1) // 2
        trace.append(
            f"step={steps}: i={i}({values[i]}), parent={parent}({values[parent]})"
        )
        if values[i] >= values[parent]:
            trace.append(f"HEAP_OK at i={i} -> {_format_output(values)}")
            break

        values[i], values[parent] = values[parent], values[i]
        i = parent

    if not trace:
        trace.append(f"STOPPED at i={i} -> {_format_output(values)}")
    else:
        trace.append(f"DONE at i={i} -> {_format_output(values)}")
    return values, trace, steps, False


def run_min_heap_leaf_bound(
    arr: list[int],
    include_last_leaf: bool = True,
    step_budget: int = INSERTION_SORT_STEP_BUDGET,
) -> tuple[list[int], list[str], int, bool]:
    """Execute 0-indexed min-heap siftDown(0) with buggy (left >= n - 1) or reference (left >= n)."""
    values = list(arr)
    n = len(values)
    i = 0
    steps = 0
    trace: list[str] = []

    while True:
        steps += 1
        if steps > step_budget:
            trace.append(f"BUDGET_EXCEEDED after {step_budget} steps at i={i}")
            return values, trace, steps, True

        left = 2 * i + 1
        right = 2 * i + 2
        stop_cond = left >= n if include_last_leaf else left >= n - 1
        if stop_cond:
            trace.append(f"STOP at i={i}, left={left}, n={n} -> {_format_output(values)}")
            break

        smallest = left if values[left] < values[i] else i
        if right < n and values[right] < values[smallest]:
            smallest = right

        trace.append(
            f"step={steps}: i={i}({values[i]}), L={left}({values[left]}), "
            f"R={right}({values[right] if right < n else 'none'}) -> pick idx {smallest}({values[smallest]})"
        )
        if smallest == i:
            trace.append(f"HEAP_OK at i={i} -> {_format_output(values)}")
            break

        values[i], values[smallest] = values[smallest], values[i]
        i = smallest

    return values, trace, steps, False


def run_bst_locate_leaf(
    arr: list[int],
    target: int,
    inclusive_leaf: bool = True,
    step_budget: int = BINARY_SEARCH_STEP_BUDGET,
) -> tuple[int, list[str], int, bool]:
    """Execute external BST locate(k) with buggy (leaf > target) or reference (leaf >= target)."""
    left = 0
    right = len(arr) - 1
    trace: list[str] = []
    steps = 0

    while left < right:
        steps += 1
        if steps > step_budget:
            trace.append(f"BUDGET_EXCEEDED after {step_budget} steps at L={left}, R={right}")
            return -1, trace, steps, True

        mid = (left + right) // 2
        splitter_key = arr[mid]
        trace.append(
            f"step={steps}: range=[{left}..{right}], splitter={splitter_key}, target={target}"
        )
        if splitter_key >= target:
            right = mid
        else:
            left = mid + 1

    leaf = arr[left]
    matched = (leaf >= target) if inclusive_leaf else (leaf > target)
    result = leaf if matched else -1
    trace.append(
        f"LEAF index={left}, key={leaf} ({'>=' if inclusive_leaf else '>'} {target}) -> "
        f"locate({target})={result if result != -1 else 'infinity (-1)'}"
    )
    return result, trace, steps, False


def run_bst_locate_split(
    arr: list[int],
    target: int,
    keep_mid: bool = True,
    step_budget: int = BINARY_SEARCH_STEP_BUDGET,
) -> tuple[int, list[str], int, bool]:
    """Execute external BST locate(k) with buggy (right = mid - 1) or reference (right = mid)."""
    left = 0
    right = len(arr) - 1
    trace: list[str] = []
    steps = 0

    while left < right:
        steps += 1
        if steps > step_budget:
            trace.append(f"BUDGET_EXCEEDED after {step_budget} steps at L={left}, R={right}")
            return -1, trace, steps, True

        mid = (left + right) // 2
        splitter_key = arr[mid]
        trace.append(
            f"step={steps}: range=[{left}..{right}], splitter={splitter_key}, target={target}"
        )
        if splitter_key >= target:
            right = mid if keep_mid else mid - 1
            trace.append(f"key({splitter_key}) >= {target} -> right={right}")
        else:
            left = mid + 1
            trace.append(f"go right subtree (left={left})")

    leaf = arr[left]
    result = leaf if leaf >= target else -1
    trace.append(
        f"LEAF index={left}, key={leaf} -> locate({target})={result if result != -1 else 'infinity (-1)'}"
    )
    return result, trace, steps, False


def run_hash_linear_probing_wrap(
    arr: list[int],
    target: int,
    wrap_around: bool = True,
    step_budget: int = BINARY_SEARCH_STEP_BUDGET,
) -> tuple[int, list[str], int, bool]:
    """Execute linear probing find(k) with buggy (idx + 1) or reference ((idx + 1) % m)."""
    m = len(arr)
    idx = target % m
    steps = 0
    trace: list[str] = []

    while steps < m:
        steps += 1
        if steps > step_budget:
            trace.append(f"BUDGET_EXCEEDED after {step_budget} steps at idx={idx}")
            return -1, trace, steps, True

        if idx >= m:
            trace.append(f"OUT_OF_BOUNDS at idx={idx} (no % m wrap-around) -> return -1")
            return -1, trace, steps, False

        slot = arr[idx]
        trace.append(f"probe={steps}: slot={idx}, val={slot}, target={target}")
        if slot == target:
            trace.append(f"FOUND key {target} at slot {idx}")
            return idx, trace, steps, False
        if slot == -1:
            trace.append(f"EMPTY slot -1 at {idx} -> return -1")
            return -1, trace, steps, False

        idx = (idx + 1) % m if wrap_around else idx + 1
        if not wrap_around and idx >= m:
            trace.append(f"STOPPED AT END idx={idx} without % m wrap -> return -1")
            return -1, trace, steps, False

    trace.append("TABLE_SCANNED -> return -1")
    return -1, trace, steps, False


def run_hash_linear_probing_steps(
    arr: list[int],
    target: int,
    check_all_slots: bool = True,
    step_budget: int = BINARY_SEARCH_STEP_BUDGET,
) -> tuple[int, list[str], int, bool]:
    """Execute linear probing find(k) with buggy (range(m - 1)) or reference (range(m))."""
    m = len(arr)
    idx = target % m
    steps = 0
    trace: list[str] = []
    limit = m if check_all_slots else max(0, m - 1)

    for _ in range(limit):
        steps += 1
        if steps > step_budget:
            trace.append(f"BUDGET_EXCEEDED after {step_budget} steps at idx={idx}")
            return -1, trace, steps, True

        slot = arr[idx]
        trace.append(f"probe={steps}: slot={idx}, val={slot}, target={target}")
        if slot == target:
            trace.append(f"FOUND key {target} at slot {idx}")
            return idx, trace, steps, False
        if slot == -1:
            trace.append(f"EMPTY slot -1 at {idx} -> return -1")
            return -1, trace, steps, False
        idx = (idx + 1) % m

    trace.append(f"PROBED {limit}/{m} SLOTS -> return -1")
    return -1, trace, steps, False


def _validate_reference_output(
    algorithm: str,
    arr: list[int],
    target: Optional[int],
    reference_output: Any,
) -> bool:
    """Independently check reference output invariants."""
    if algorithm == "binary_search":
        if reference_output == -1:
            return target not in arr
        return (
            isinstance(reference_output, int)
            and 0 <= reference_output < len(arr)
            and arr[reference_output] == target
        )
    if algorithm == "binary_search_first_occurrence":
        if reference_output == -1:
            return target not in arr
        return (
            isinstance(reference_output, int)
            and 0 <= reference_output < len(arr)
            and arr[reference_output] == target
            and target not in arr[:reference_output]
        )
    if algorithm in ("bst_locate", "bst_locate_leaf", "bst_locate_split"):
        assert target is not None
        expected_candidates = [val for val in arr if val >= target]
        expected = expected_candidates[0] if expected_candidates else -1
        return reference_output == expected
    if algorithm == "insertion_sort":
        return reference_output == sorted(arr)
    if algorithm in ("min_heap_sift_down", "min_heap_leaf_bound"):
        ref_heap, _, _, exceeded = run_min_heap_sift_down(arr, compare_smallest=True)
        return (
            not exceeded
            and isinstance(reference_output, list)
            and sorted(reference_output) == sorted(arr)
            and reference_output == ref_heap
        )
    if algorithm == "min_heap_sift_up":
        ref_heap, _, _, exceeded = run_min_heap_sift_up(arr, check_root=True)
        return (
            not exceeded
            and isinstance(reference_output, list)
            and sorted(reference_output) == sorted(arr)
            and reference_output == ref_heap
        )
    if algorithm in (
        "hash_linear_probing",
        "hash_linear_probing_wrap",
        "hash_linear_probing_steps",
    ):
        assert target is not None and len(arr) > 0
        m = len(arr)
        idx = target % m
        expected = -1
        for _ in range(m):
            if arr[idx] == target:
                expected = idx
                break
            if arr[idx] == -1:
                break
            idx = (idx + 1) % m
        return reference_output == expected
    return False


def verify_counterexample(
    algorithm: str,
    arr: list[int],
    target: Optional[int] = None,
    run_fixed_version: bool = False,
    step_budget: Optional[int] = None,
) -> VerifierResultSchema:
    """Run deterministic code verification against peer implementation and reference."""
    default_budget = (
        INSERTION_SORT_STEP_BUDGET
        if algorithm == "insertion_sort"
        else BINARY_SEARCH_STEP_BUDGET
    )
    effective_budget = default_budget if step_budget is None else max(1, step_budget)

    # Error results use strict types too, so never pass malformed data to them.
    if target is not None and (isinstance(target, bool) or not isinstance(target, int)):
        return _error_result(
            algorithm,
            [],
            None,
            run_fixed_version,
            effective_budget,
            "Target must be an integer when provided.",
        )

    if not arr:
        return _error_result(
            algorithm,
            [],
            target,
            run_fixed_version,
            effective_budget,
            "Input array must contain at least 1 integer.",
        )

    if any(isinstance(item, bool) or not isinstance(item, int) for item in arr):
        return _error_result(
            algorithm,
            [],
            target,
            run_fixed_version,
            effective_budget,
            "All array items must be plain integers.",
        )

    if len(arr) > MAX_ARRAY_LENGTH:
        return _error_result(
            algorithm,
            arr[:MAX_ARRAY_LENGTH],
            target,
            run_fixed_version,
            effective_budget,
            f"Keep test arrays at most {MAX_ARRAY_LENGTH} elements.",
        )

    if algorithm in (
        "binary_search",
        "binary_search_first_occurrence",
        "bst_locate",
        "bst_locate_leaf",
        "bst_locate_split",
    ):
        if target is None:
            return _error_result(
                algorithm,
                arr,
                None,
                run_fixed_version,
                effective_budget,
                "An integer target is required for search verification.",
            )
        if arr != sorted(arr):
            return _error_result(
                algorithm,
                arr,
                target,
                run_fixed_version,
                effective_budget,
                "Search verification requires a sorted array in ascending order (e.g. 1, 3, 5, 7).",
            )
        if algorithm in ("bst_locate", "bst_locate_leaf", "bst_locate_split") and len(set(arr)) != len(arr):
            return _error_result(
                algorithm,
                arr,
                target,
                run_fixed_version,
                effective_budget,
                "BST locate requires unique leaf keys in ascending order (e.g. 3, 5, 10, 14, 19, 28).",
            )

    if algorithm in (
        "hash_linear_probing",
        "hash_linear_probing_wrap",
        "hash_linear_probing_steps",
    ):
        if target is None or target < 0:
            return _error_result(
                algorithm,
                arr,
                target,
                run_fixed_version,
                effective_budget,
                "A non-negative integer key is required for hash table search.",
            )
        if any(item < -2 for item in arr):
            return _error_result(
                algorithm,
                arr,
                target,
                run_fixed_version,
                effective_budget,
                "Hash slots accept keys >= 0, -1 (empty), or -2 (deleted tombstone).",
            )

    if algorithm == "binary_search":
        assert target is not None
        actual_output, trace, steps, budget_exceeded = run_binary_search(
            arr, target, inclusive=run_fixed_version, step_budget=effective_budget
        )
        reference_output, _, _, ref_exceeded = run_binary_search(
            arr, target, inclusive=True, step_budget=effective_budget
        )
    elif algorithm == "insertion_sort":
        actual_output, trace, steps, budget_exceeded = run_insertion_sort(
            arr, include_zero=run_fixed_version, step_budget=effective_budget
        )
        reference_output, _, _, ref_exceeded = run_insertion_sort(
            arr, include_zero=True, step_budget=effective_budget
        )
    elif algorithm == "binary_search_first_occurrence":
        assert target is not None
        actual_output, trace, steps, budget_exceeded = run_binary_search_first_occurrence(
            arr, target, keep_searching_left=run_fixed_version, step_budget=effective_budget
        )
        reference_output, _, _, ref_exceeded = run_binary_search_first_occurrence(
            arr, target, keep_searching_left=True, step_budget=effective_budget
        )
    elif algorithm == "bst_locate":
        assert target is not None
        actual_output, trace, steps, budget_exceeded = run_bst_locate(
            arr, target, inclusive_left=run_fixed_version, step_budget=effective_budget
        )
        reference_output, _, _, ref_exceeded = run_bst_locate(
            arr, target, inclusive_left=True, step_budget=effective_budget
        )
    elif algorithm == "bst_locate_leaf":
        assert target is not None
        actual_output, trace, steps, budget_exceeded = run_bst_locate_leaf(
            arr, target, inclusive_leaf=run_fixed_version, step_budget=effective_budget
        )
        reference_output, _, _, ref_exceeded = run_bst_locate_leaf(
            arr, target, inclusive_leaf=True, step_budget=effective_budget
        )
    elif algorithm == "bst_locate_split":
        assert target is not None
        actual_output, trace, steps, budget_exceeded = run_bst_locate_split(
            arr, target, keep_mid=run_fixed_version, step_budget=effective_budget
        )
        reference_output, _, _, ref_exceeded = run_bst_locate_split(
            arr, target, keep_mid=True, step_budget=effective_budget
        )
    elif algorithm == "min_heap_sift_down":
        actual_output, trace, steps, budget_exceeded = run_min_heap_sift_down(
            arr, compare_smallest=run_fixed_version, step_budget=effective_budget
        )
        reference_output, _, _, ref_exceeded = run_min_heap_sift_down(
            arr, compare_smallest=True, step_budget=effective_budget
        )
    elif algorithm == "min_heap_sift_up":
        actual_output, trace, steps, budget_exceeded = run_min_heap_sift_up(
            arr, check_root=run_fixed_version, step_budget=effective_budget
        )
        reference_output, _, _, ref_exceeded = run_min_heap_sift_up(
            arr, check_root=True, step_budget=effective_budget
        )
    elif algorithm == "min_heap_leaf_bound":
        actual_output, trace, steps, budget_exceeded = run_min_heap_leaf_bound(
            arr, include_last_leaf=run_fixed_version, step_budget=effective_budget
        )
        reference_output, _, _, ref_exceeded = run_min_heap_leaf_bound(
            arr, include_last_leaf=True, step_budget=effective_budget
        )
    elif algorithm == "hash_linear_probing":
        assert target is not None
        actual_output, trace, steps, budget_exceeded = run_hash_linear_probing(
            arr, target, skip_tombstones=run_fixed_version, step_budget=effective_budget
        )
        reference_output, _, _, ref_exceeded = run_hash_linear_probing(
            arr, target, skip_tombstones=True, step_budget=effective_budget
        )
    elif algorithm == "hash_linear_probing_wrap":
        assert target is not None
        actual_output, trace, steps, budget_exceeded = run_hash_linear_probing_wrap(
            arr, target, wrap_around=run_fixed_version, step_budget=effective_budget
        )
        reference_output, _, _, ref_exceeded = run_hash_linear_probing_wrap(
            arr, target, wrap_around=True, step_budget=effective_budget
        )
    elif algorithm == "hash_linear_probing_steps":
        assert target is not None
        actual_output, trace, steps, budget_exceeded = run_hash_linear_probing_steps(
            arr, target, check_all_slots=run_fixed_version, step_budget=effective_budget
        )
        reference_output, _, _, ref_exceeded = run_hash_linear_probing_steps(
            arr, target, check_all_slots=True, step_budget=effective_budget
        )
    else:
        return _error_result(
            algorithm,
            arr,
            target,
            run_fixed_version,
            effective_budget,
            f"Unsupported algorithm '{algorithm}'.",
        )

    any_budget_exceeded = budget_exceeded or ref_exceeded
    reference_valid = (
        not any_budget_exceeded
        and _validate_reference_output(algorithm, arr, target, reference_output)
    )
    # Ordinary binary search accepts any index that contains the target.
    if algorithm == "binary_search":
        outputs_match = reference_valid and _validate_reference_output(
            algorithm, arr, target, actual_output
        )
    else:
        outputs_match = reference_valid and actual_output == reference_output
    bug_confirmed = (
        (not run_fixed_version)
        and reference_valid
        and (not any_budget_exceeded)
        and (not outputs_match)
    )

    return VerifierResultSchema(
        algorithm=algorithm,
        valid_input=True,
        error="Step budget exceeded during verification." if any_budget_exceeded else None,
        input_array=list(arr),
        target=target,
        run_fixed_version=run_fixed_version,
        actual_output=actual_output,
        reference_output=reference_output,
        actual_text=_format_output(actual_output),
        expected_text=_format_output(reference_output),
        passed_buggy_code=outputs_match,
        bug_confirmed=bug_confirmed,
        reference_valid=reference_valid,
        steps_executed=steps,
        step_budget=effective_budget,
        budget_exceeded=any_budget_exceeded,
        trace=trace,
    )


def can_peer_concede(verifier_result: VerifierResultSchema) -> bool:
    """Enforce deterministic guardrail: Alex cannot concede unless a real bug failed."""
    return (
        verifier_result.valid_input
        and verifier_result.reference_valid
        and verifier_result.bug_confirmed
        and not verifier_result.budget_exceeded
    )


def compute_binary_search_trace_steps(
    arr: list[int], target: int
) -> list[tuple[int, int, int, str]]:
    """Compute exact (left, right, mid, next_action) steps for reference binary search."""
    if not arr or arr != sorted(arr):
        raise ValueError("Trace array must be a non-empty sorted list of integers.")

    left = 0
    right = len(arr) - 1
    steps: list[tuple[int, int, int, str]] = []
    while left <= right and len(steps) < 12:
        mid = (left + right) // 2
        if arr[mid] == target:
            steps.append((left, right, mid, "found"))
            return steps
        if arr[mid] < target:
            action = "not_found" if left == right else "go_right"
            steps.append((left, right, mid, action))
            left = mid + 1
        else:
            action = "not_found" if left == right else "go_left"
            steps.append((left, right, mid, action))
            right = mid - 1
    return steps


def compute_bst_locate_trace_steps(
    arr: list[int], target: int
) -> list[tuple[int, int, int, str]]:
    """Compute exact external BST locate(k) steps across internal splitters and leaf target."""
    if not arr or arr != sorted(arr) or len(set(arr)) != len(arr):
        raise ValueError("BST locate requires unique leaf keys in ascending order.")

    left = 0
    right = len(arr) - 1
    steps: list[tuple[int, int, int, str]] = []
    while left < right and len(steps) < 11:
        mid = (left + right) // 2
        if arr[mid] >= target:
            steps.append((left, right, mid, "go_left"))
            right = mid
        else:
            steps.append((left, right, mid, "go_right"))
            left = mid + 1

    action = "found" if arr[left] >= target else "not_found"
    steps.append((left, right, left, action))
    return steps


def build_trace_puzzle(
    mission_id: str = "mission_1_trace",
    algorithm: str = "binary_search",
    arr: Optional[list[int]] = None,
    target: Optional[int] = None,
) -> TracePuzzleSchema:
    """Build deterministic Mission 1 (Trace Lock) puzzle without LLM calls."""
    if algorithm == "bst_locate":
        puzzle_arr = list(arr) if arr is not None else [3, 5, 10, 14, 19, 28]
        puzzle_target = int(target) if target is not None else 10
        expected = compute_bst_locate_trace_steps(puzzle_arr, puzzle_target)
        prompts = [
            TraceStepPromptSchema(
                step_number=idx,
                prompt=f"Trace BST step {idx}: enter left, right, mid, and subtree action.",
                hint="Check splitter key arr[mid]: if key >= target go_left (right = mid), else go_right; at leaf check arr[mid] >= target.",
            )
            for idx, _ in enumerate(expected, start=1)
        ]
        return TracePuzzleSchema(
            mission_id=mission_id,
            algorithm="bst_locate",
            array=puzzle_arr,
            target=puzzle_target,
            code_lines=[
                "left, right = 0, len(arr) - 1",
                "while left < right:",
                "    mid = (left + right) // 2",
                "    if arr[mid] >= target:",
                "        right = mid  # left subtree holds keys <= arr[mid]",
                "    else: left = mid + 1",
                "return arr[left] if arr[left] >= target else -1",
            ],
            expected_step_count=len(expected),
            steps=prompts,
        )

    if arr is None or target is None:
        if algorithm == "insertion_sort":
            puzzle_arr, puzzle_target = [-5, -2, 0, 4], 4
        else:
            puzzle_arr, puzzle_target = [1, 3, 5, 7], 7
    else:
        puzzle_arr, puzzle_target = list(arr), int(target)

    expected = compute_binary_search_trace_steps(puzzle_arr, puzzle_target)
    prompts = [
        TraceStepPromptSchema(
            step_number=idx,
            prompt=f"Trace step {idx}: enter left, right, mid, and next action.",
            hint="Compute mid = (left + right) // 2 and compare arr[mid] with target.",
        )
        for idx, _ in enumerate(expected, start=1)
    ]
    return TracePuzzleSchema(
        mission_id=mission_id,
        algorithm="binary_search",
        array=puzzle_arr,
        target=puzzle_target,
        code_lines=[
            "left, right = 0, len(arr) - 1",
            "while left <= right:",
            "    mid = (left + right) // 2",
            "    if arr[mid] == target: return mid",
            "    elif arr[mid] < target: left = mid + 1",
            "    else: right = mid - 1",
            "return -1",
        ],
        expected_step_count=len(expected),
        steps=prompts,
    )


def grade_trace_mission(
    arr: list[int],
    target: int,
    submitted_steps: list[TraceStepSubmission],
    algorithm: str = "binary_search",
) -> tuple[bool, int, int, list[TraceStepResultSchema], list[str]]:
    """Deterministically grade every submitted pointer step in Mission 1 (Trace Lock)."""
    expected = (
        compute_bst_locate_trace_steps(arr, target)
        if algorithm == "bst_locate"
        else compute_binary_search_trace_steps(arr, target)
    )
    step_results: list[TraceStepResultSchema] = []
    mistakes: list[str] = []
    correct_count = 0

    for idx, (exp_l, exp_r, exp_m, exp_act) in enumerate(expected, start=1):
        if idx > len(submitted_steps):
            msg = (
                f"Step {idx} missing: expected L={exp_l}, R={exp_r}, mid={exp_m}, action={exp_act}."
            )
            step_results.append(
                TraceStepResultSchema(
                    step_number=idx,
                    correct=False,
                    expected_left=exp_l,
                    expected_right=exp_r,
                    expected_mid=exp_m,
                    expected_action=exp_act,
                    feedback=msg,
                )
            )
            mistakes.append(f"Mission 1 Trace Step {idx}: missed pointer check ({exp_act}).")
            continue

        sub = submitted_steps[idx - 1]
        ok = (
            sub.left == exp_l
            and sub.right == exp_r
            and sub.mid == exp_m
            and sub.next_action == exp_act
        )
        if ok:
            correct_count += 1
            feedback = f"Step {idx} exact: L={exp_l}, R={exp_r}, mid={exp_m} -> {exp_act}."
        else:
            feedback = (
                f"Step {idx} mismatch: got L={sub.left}, R={sub.right}, mid={sub.mid}, {sub.next_action}; "
                f"expected L={exp_l}, R={exp_r}, mid={exp_m}, {exp_act}."
            )
            mistakes.append(
                f"Mission 1 Trace Step {idx}: wrong pointer or branch (expected mid={exp_m}, {exp_act})."
            )
        step_results.append(
            TraceStepResultSchema(
                step_number=idx,
                correct=ok,
                expected_left=exp_l,
                expected_right=exp_r,
                expected_mid=exp_m,
                expected_action=exp_act,
                feedback=feedback,
            )
        )

    if len(submitted_steps) > len(expected):
        mistakes.append(
            f"Mission 1 Trace: submitted {len(submitted_steps)} steps, expected {len(expected)}."
        )

    passed = (len(submitted_steps) == len(expected)) and (correct_count == len(expected))
    return passed, correct_count, len(expected), step_results, mistakes


def _patch_spec(algorithm: str) -> dict[str, Any]:
    """Return canonical Mission 2 patch configuration for supported algorithms."""
    if algorithm == "min_heap_sift_up":
        return {
            "algorithm": "min_heap_sift_up",
            "prompt": "Pick the loop condition in siftUp() so a new small key can bubble all the way up to root index 0.",
            "canonical_order": ["u_init", "u_loop", "u_cmp", "u_swap"],
            "blocks": [
                PatchBlockSchema(block_id="u_init", code="i = len(arr) - 1"),
                PatchBlockSchema(block_id="u_loop", code="<SIFT_UP_GUARD>"),
                PatchBlockSchema(block_id="u_cmp", code="    parent = (i - 1) // 2; if arr[i] >= arr[parent]: break"),
                PatchBlockSchema(block_id="u_swap", code="    arr[i], arr[parent] = arr[parent], arr[i]; i = parent"),
            ],
            "correct_condition": "cond_gt0",
            "conditions": [
                PatchConditionOptionSchema(
                    condition_id="cond_gt1",
                    code="while i > 1:",
                ),
                PatchConditionOptionSchema(
                    condition_id="cond_gt0",
                    code="while i > 0:",
                ),
                PatchConditionOptionSchema(
                    condition_id="cond_if_once",
                    code="if i > 0:  # single swap only",
                ),
            ],
            "tests": [
                ("Insert 4 into [2, 5, 8, 4] (stops at parent 2)", [2, 5, 8, 4], None, [2, 4, 8, 5]),
                ("Insert 1 into [5, 8, 10, 1] (must reach root index 0)", [5, 8, 10, 1], None, [1, 5, 10, 8]),
                ("Two-node heap [9, 3] (child at index 1 swaps with root)", [9, 3], None, [3, 9]),
            ],
        }
    if algorithm == "min_heap_leaf_bound":
        return {
            "algorithm": "min_heap_leaf_bound",
            "prompt": "Pick the leaf-stop guard in siftDown() so the last node with a single left child still gets checked.",
            "canonical_order": ["l_idx", "l_stop", "l_pick", "l_swap"],
            "blocks": [
                PatchBlockSchema(block_id="l_idx", code="left = 2 * i + 1; right = 2 * i + 2"),
                PatchBlockSchema(block_id="l_stop", code="<LEAF_STOP_GUARD>"),
                PatchBlockSchema(block_id="l_pick", code="smallest = min child of i"),
                PatchBlockSchema(block_id="l_swap", code="if smallest != i: swap(arr, i, smallest)"),
            ],
            "correct_condition": "cond_n",
            "conditions": [
                PatchConditionOptionSchema(
                    condition_id="cond_n_minus_1",
                    code="if left >= n - 1: break",
                ),
                PatchConditionOptionSchema(
                    condition_id="cond_n",
                    code="if left >= n: break",
                ),
                PatchConditionOptionSchema(
                    condition_id="cond_right_n",
                    code="if right >= n: break",
                ),
            ],
            "tests": [
                ("Full tree [10, 4, 8, 12, 15] (stops cleanly)", [10, 4, 8, 12, 15], None, [4, 10, 8, 12, 15]),
                ("Even-size heap [12, 5, 8, 7] (left == n - 1 at index 1)", [12, 5, 8, 7], None, [5, 7, 8, 12]),
                ("Two-node heap [10, 3] (single left child at index 1)", [10, 3], None, [3, 10]),
            ],
        }
    if algorithm == "bst_locate_leaf":
        return {
            "algorithm": "bst_locate_leaf",
            "prompt": "Pick the final leaf check in external BST locate(k) so an exact leaf match is accepted.",
            "canonical_order": ["tl_init", "tl_loop", "tl_step", "tl_ret"],
            "blocks": [
                PatchBlockSchema(block_id="tl_init", code="left, right = 0, len(arr) - 1"),
                PatchBlockSchema(block_id="tl_loop", code="while left < right: mid = (left + right) // 2"),
                PatchBlockSchema(block_id="tl_step", code="if arr[mid] >= target: right = mid\nelse: left = mid + 1"),
                PatchBlockSchema(block_id="tl_ret", code="<LEAF_CHECK>"),
            ],
            "correct_condition": "cond_leaf_ge",
            "conditions": [
                PatchConditionOptionSchema(
                    condition_id="cond_leaf_gt",
                    code="return arr[left] if arr[left] > target else -1",
                ),
                PatchConditionOptionSchema(
                    condition_id="cond_leaf_ge",
                    code="return arr[left] if arr[left] >= target else -1",
                ),
                PatchConditionOptionSchema(
                    condition_id="cond_leaf_eq",
                    code="return arr[left] if arr[left] == target else -1",
                ),
            ],
            "tests": [
                ("Between leaves [3, 5, 10, 14, 19, 28], target=9", [3, 5, 10, 14, 19, 28], 9, 10),
                ("Exact max leaf [3, 5, 10, 14, 19, 28], target=28", [3, 5, 10, 14, 19, 28], 28, 28),
                ("Exact splitter leaf [3, 5, 10, 14, 19, 28], target=10", [3, 5, 10, 14, 19, 28], 10, 10),
            ],
        }
    if algorithm == "bst_locate_split":
        return {
            "algorithm": "bst_locate_split",
            "prompt": "Pick the left-subtree update in external BST locate(k) so splitter mid stays inside [left..right].",
            "canonical_order": ["ts_init", "ts_loop", "ts_left", "ts_ret"],
            "blocks": [
                PatchBlockSchema(block_id="ts_init", code="left, right = 0, len(arr) - 1"),
                PatchBlockSchema(block_id="ts_loop", code="while left < right: mid = (left + right) // 2"),
                PatchBlockSchema(block_id="ts_left", code="if arr[mid] >= target: <LEFT_UPDATE>\nelse: left = mid + 1"),
                PatchBlockSchema(block_id="ts_ret", code="return arr[left] if arr[left] >= target else -1"),
            ],
            "correct_condition": "cond_mid",
            "conditions": [
                PatchConditionOptionSchema(
                    condition_id="cond_mid_minus_1",
                    code="right = mid - 1",
                ),
                PatchConditionOptionSchema(
                    condition_id="cond_mid",
                    code="right = mid",
                ),
                PatchConditionOptionSchema(
                    condition_id="cond_mid_plus_1",
                    code="right = mid + 1",
                ),
            ],
            "tests": [
                ("Strict smaller [3, 5, 10, 14, 19, 28], target=4", [3, 5, 10, 14, 19, 28], 4, 5),
                ("Exact splitter [3, 5, 10, 14, 19, 28], target=10", [3, 5, 10, 14, 19, 28], 10, 10),
                ("Upper splitter [3, 5, 10, 14, 19, 28], target=19", [3, 5, 10, 14, 19, 28], 19, 19),
            ],
        }
    if algorithm == "hash_linear_probing_wrap":
        return {
            "algorithm": "hash_linear_probing_wrap",
            "prompt": "Pick the probe-index update in linear probing find(k) so searches wrap from slot m-1 back to 0.",
            "canonical_order": ["w_hash", "w_loop", "w_check", "w_step"],
            "blocks": [
                PatchBlockSchema(block_id="w_hash", code="m = len(arr); idx = target % m"),
                PatchBlockSchema(block_id="w_loop", code="steps = 0\nwhile steps < m:"),
                PatchBlockSchema(block_id="w_check", code="    if arr[idx] == target: return idx\n    if arr[idx] == -1: return -1"),
                PatchBlockSchema(block_id="w_step", code="    steps += 1; <WRAP_STEP>"),
            ],
            "correct_condition": "cond_mod_m",
            "conditions": [
                PatchConditionOptionSchema(
                    condition_id="cond_no_wrap",
                    code="idx = idx + 1",
                ),
                PatchConditionOptionSchema(
                    condition_id="cond_mod_m",
                    code="idx = (idx + 1) % m",
                ),
                PatchConditionOptionSchema(
                    condition_id="cond_mod_m_minus_1",
                    code="idx = (idx + 1) % max(1, m - 1)",
                ),
            ],
            "tests": [
                ("No wrap needed [10, 15, -1, 13, -1], target=15", [10, 15, -1, 13, -1], 15, 1),
                ("Wrap past end [14, -1, -1, 8, 9], target=14", [14, -1, -1, 8, 9], 14, 0),
                ("Wrap past tombstone [14, -1, -1, -1, -2], target=14", [14, -1, -1, -1, -2], 14, 0),
            ],
        }
    if algorithm == "hash_linear_probing_steps":
        return {
            "algorithm": "hash_linear_probing_steps",
            "prompt": "Pick the probe loop count in linear probing find(k) so all m slots can be inspected.",
            "canonical_order": ["hs_hash", "hs_loop", "hs_check", "hs_step"],
            "blocks": [
                PatchBlockSchema(block_id="hs_hash", code="m = len(arr); idx = target % m"),
                PatchBlockSchema(block_id="hs_loop", code="<PROBE_LOOP>"),
                PatchBlockSchema(block_id="hs_check", code="    if arr[idx] == target: return idx\n    if arr[idx] == -1: return -1"),
                PatchBlockSchema(block_id="hs_step", code="    idx = (idx + 1) % m"),
            ],
            "correct_condition": "cond_m",
            "conditions": [
                PatchConditionOptionSchema(
                    condition_id="cond_m_minus_1",
                    code="for _ in range(m - 1):",
                ),
                PatchConditionOptionSchema(
                    condition_id="cond_m",
                    code="for _ in range(m):",
                ),
                PatchConditionOptionSchema(
                    condition_id="cond_half_m",
                    code="for _ in range(m // 2):",
                ),
            ],
            "tests": [
                ("Early hit [10, 15, -1, 13, -1], target=15", [10, 15, -1, 13, -1], 15, 1),
                ("Full table last slot [5, 10, 6, 7], target=10", [5, 10, 6, 7], 10, 1),
                ("All tombstones before key [9, -2, -2, -2], target=9", [9, -2, -2, -2], 9, 0),
            ],
        }
    if algorithm == "min_heap_sift_down":
        return {
            "algorithm": "min_heap_sift_down",
            "prompt": "Pick the right-child comparison in siftDown() so the root swaps with the smaller child.",
            "canonical_order": ["h_init", "h_left", "h_right", "h_swap"],
            "blocks": [
                PatchBlockSchema(block_id="h_init", code="smallest = i; left = 2 * i + 1; right = 2 * i + 2"),
                PatchBlockSchema(block_id="h_left", code="if left < n and arr[left] < arr[smallest]: smallest = left"),
                PatchBlockSchema(block_id="h_right", code="<RIGHT_CHILD_CHECK>"),
                PatchBlockSchema(block_id="h_swap", code="if smallest != i: swap(arr, i, smallest)"),
            ],
            "correct_condition": "cond_right_smallest",
            "conditions": [
                PatchConditionOptionSchema(
                    condition_id="cond_right_parent",
                    code="if right < n and arr[right] < arr[i]:",
                ),
                PatchConditionOptionSchema(
                    condition_id="cond_right_smallest",
                    code="if right < n and arr[right] < arr[smallest]:",
                ),
                PatchConditionOptionSchema(
                    condition_id="cond_right_gt",
                    code="if right < n and arr[right] > arr[smallest]:",
                ),
            ],
            "tests": [
                ("Normal heap [10, 5, 12, 14, 15] (right child larger)", [10, 5, 12, 14, 15], None, [5, 10, 12, 14, 15]),
                ("Both children smaller [18, 5, 8, 10, 9] (TUM Slide 16)", [18, 5, 8, 10, 9], None, [5, 9, 8, 10, 18]),
                ("Three-node heap [9, 2, 7] (left child is minimum)", [9, 2, 7], None, [2, 9, 7]),
            ],
        }
    if algorithm == "hash_linear_probing":
        return {
            "algorithm": "hash_linear_probing",
            "prompt": "Pick the stop condition in linear probing find(k) so deleted tombstones (-2) do not stop search early.",
            "canonical_order": ["p_hash", "p_loop", "p_stop", "p_step"],
            "blocks": [
                PatchBlockSchema(block_id="p_hash", code="idx = target % len(arr)"),
                PatchBlockSchema(block_id="p_loop", code="for _ in range(len(arr)):"),
                PatchBlockSchema(block_id="p_stop", code="    if arr[idx] == target: return idx\n    <STOP_CHECK>"),
                PatchBlockSchema(block_id="p_step", code="    idx = (idx + 1) % len(arr)"),
            ],
            "correct_condition": "cond_eq_neg1",
            "conditions": [
                PatchConditionOptionSchema(
                    condition_id="cond_lt_0",
                    code="if arr[idx] < 0: return -1",
                ),
                PatchConditionOptionSchema(
                    condition_id="cond_eq_neg1",
                    code="if arr[idx] == -1: return -1",
                ),
                PatchConditionOptionSchema(
                    condition_id="cond_eq_neg2",
                    code="if arr[idx] == -2: return -1",
                ),
            ],
            "tests": [
                ("Collision chain [10, 15, -1, 13, -1], target=15", [10, 15, -1, 13, -1], 15, 1),
                ("Deleted tombstone [-2, 10, -1, 13, -1], target=10", [-2, 10, -1, 13, -1], 10, 1),
                ("Wrap past tombstone [14, -1, -1, -1, -2], target=14", [14, -1, -1, -1, -2], 14, 0),
            ],
        }
    if algorithm == "bst_locate":
        return {
            "algorithm": "bst_locate",
            "prompt": "Order the external BST locate(k) blocks and select the subtree branch rule (k1 <= k < k2).",
            "canonical_order": ["t_init", "t_loop", "t_branch", "t_ret"],
            "blocks": [
                PatchBlockSchema(
                    block_id="t_branch",
                    code="<BRANCH_GUARD>: right = mid\nelse: left = mid + 1",
                ),
                PatchBlockSchema(
                    block_id="t_init",
                    code="left, right = 0, len(arr) - 1",
                ),
                PatchBlockSchema(
                    block_id="t_ret",
                    code="return arr[left] if arr[left] >= target else -1",
                ),
                PatchBlockSchema(
                    block_id="t_loop",
                    code="while left < right: mid = (left + right) // 2",
                ),
            ],
            "correct_condition": "cond_ge",
            "conditions": [
                PatchConditionOptionSchema(
                    condition_id="cond_gt", code="if key > target:"
                ),
                PatchConditionOptionSchema(
                    condition_id="cond_ge", code="if key >= target:"
                ),
                PatchConditionOptionSchema(
                    condition_id="cond_eq", code="if key == target:"
                ),
            ],
            "tests": [
                ("Locate between leaves [3, 5, 10, 14, 19, 28], target=9", [3, 5, 10, 14, 19, 28], 9, 10),
                ("Exact splitter key [3, 5, 10, 14, 19, 28], target=10", [3, 5, 10, 14, 19, 28], 10, 10),
                ("Leftmost leaf [3, 5, 10, 14, 19, 28], target=3", [3, 5, 10, 14, 19, 28], 3, 3),
            ],
        }
    if algorithm == "insertion_sort":
        return {
            "algorithm": "insertion_sort",
            "prompt": "Order the insertion sort blocks and select the loop guard that reaches index 0.",
            "canonical_order": ["s_for", "s_key", "s_shift", "s_place"],
            "blocks": [
                PatchBlockSchema(block_id="s_shift", code="    arr[j + 1] = arr[j]; j -= 1"),
                PatchBlockSchema(block_id="s_for", code="for i in range(1, len(arr)):"),
                PatchBlockSchema(block_id="s_place", code="arr[j + 1] = key"),
                PatchBlockSchema(block_id="s_key", code="key = arr[i]; j = i - 1"),
            ],
            "correct_condition": "cond_ge0",
            "conditions": [
                PatchConditionOptionSchema(
                    condition_id="cond_gt0", code="while j > 0 and arr[j] > key:"
                ),
                PatchConditionOptionSchema(
                    condition_id="cond_ge0", code="while j >= 0 and arr[j] > key:"
                ),
                PatchConditionOptionSchema(
                    condition_id="cond_lt0", code="while j < 0 and arr[j] > key:"
                ),
            ],
            "tests": [
                ("Already sorted [1, 2, 3, 4]", [1, 2, 3, 4], None, [1, 2, 3, 4]),
                ("Move minimum to index 0 in [3, 1, 2]", [3, 1, 2], None, [1, 2, 3]),
                ("Shift repeated negatives [0, -3, -3]", [0, -3, -3], None, [-3, -3, 0]),
            ],
        }
    if algorithm == "binary_search_first_occurrence":
        return {
            "algorithm": "binary_search_first_occurrence",
            "prompt": "Order the binary search blocks and select the match action that finds the earliest copy.",
            "canonical_order": ["f_init", "f_loop", "f_save", "f_ret"],
            "blocks": [
                PatchBlockSchema(block_id="f_save", code="if arr[mid] == target: <MATCH_ACTION>"),
                PatchBlockSchema(block_id="f_init", code="left, right, ans = 0, len(arr) - 1, -1"),
                PatchBlockSchema(block_id="f_ret", code="return ans"),
                PatchBlockSchema(block_id="f_loop", code="while left <= right: mid = (left + right) // 2"),
            ],
            "correct_condition": "cond_left",
            "conditions": [
                PatchConditionOptionSchema(
                    condition_id="cond_early", code="return mid  # stop at first match"
                ),
                PatchConditionOptionSchema(
                    condition_id="cond_left", code="ans = mid; right = mid - 1  # search left"
                ),
                PatchConditionOptionSchema(
                    condition_id="cond_right", code="ans = mid; left = mid + 1  # search right"
                ),
            ],
            "tests": [
                ("Unique match [1, 2, 3, 4], target=2", [1, 2, 3, 4], 2, 1),
                ("Repeated copies [1, 2, 2, 2, 5], target=2", [1, 2, 2, 2, 5], 2, 1),
                ("Front duplicates [-7, -7, -7, -2], target=-7", [-7, -7, -7, -2], -7, 0),
            ],
        }
    return {
        "algorithm": "binary_search",
        "prompt": "Order the binary search blocks and pick the loop guard that checks single-element intervals.",
        "canonical_order": ["b_init", "b_mid", "b_cmp", "b_ret"],
        "blocks": [
            PatchBlockSchema(
                block_id="b_cmp",
                code="if arr[mid] == target: return mid\nelif arr[mid] < target: left = mid + 1\nelse: right = mid - 1",
            ),
            PatchBlockSchema(block_id="b_init", code="left, right = 0, len(arr) - 1"),
            PatchBlockSchema(block_id="b_ret", code="return -1"),
            PatchBlockSchema(block_id="b_mid", code="mid = (left + right) // 2"),
        ],
        "correct_condition": "cond_le",
        "conditions": [
            PatchConditionOptionSchema(condition_id="cond_lt", code="while left < right:"),
            PatchConditionOptionSchema(condition_id="cond_le", code="while left <= right:"),
            PatchConditionOptionSchema(condition_id="cond_ne", code="while left != right:"),
            PatchConditionOptionSchema(condition_id="cond_gt", code="while left > right:"),
        ],
        "tests": [
            ("Normal mid-right hit [2, 4, 6, 8], target=6", [2, 4, 6, 8], 6, 2),
            ("Single-element interval [5], target=5", [5], 5, 0),
            ("Last-element boundary [1, 3, 5, 7], target=7", [1, 3, 5, 7], 7, 3),
        ],
    }


def build_patch_puzzle(
    mission_id: str = "mission_2_patch",
    algorithm: str = "binary_search",
) -> PatchPuzzleSchema:
    """Build deterministic Mission 2 (Bridge Patch) puzzle with shuffled blocks."""
    spec = _patch_spec(algorithm)
    return PatchPuzzleSchema(
        mission_id=mission_id,
        algorithm=spec["algorithm"],
        prompt=spec["prompt"],
        blocks=spec["blocks"],
        condition_options=spec["conditions"],
        test_case_descriptions=[item[0] for item in spec["tests"]],
    )


def _run_patch_condition(
    algorithm: str, condition_id: str, arr: list[int], target: Optional[int]
) -> Any:
    """Run one selected Mission 2 loop guard deterministically against real inputs."""
    if algorithm == "min_heap_sift_up":
        if condition_id == "cond_gt0":
            out, _, _, _ = run_min_heap_sift_up(arr, check_root=True)
            return out
        if condition_id == "cond_gt1":
            out, _, _, _ = run_min_heap_sift_up(arr, check_root=False)
            return out
        values = list(arr)
        i = len(values) - 1
        if i > 0:
            parent = (i - 1) // 2
            if values[i] < values[parent]:
                values[i], values[parent] = values[parent], values[i]
        return values

    if algorithm == "min_heap_leaf_bound":
        if condition_id == "cond_n":
            out, _, _, _ = run_min_heap_leaf_bound(arr, include_last_leaf=True)
            return out
        if condition_id == "cond_n_minus_1":
            out, _, _, _ = run_min_heap_leaf_bound(arr, include_last_leaf=False)
            return out
        values = list(arr)
        n = len(values)
        i = 0
        steps = 0
        while steps < INSERTION_SORT_STEP_BUDGET:
            steps += 1
            left = 2 * i + 1
            right = 2 * i + 2
            if right >= n:
                break
            smallest = left if values[left] < values[i] else i
            if values[right] < values[smallest]:
                smallest = right
            if smallest == i:
                break
            values[i], values[smallest] = values[smallest], values[i]
            i = smallest
        return values

    if algorithm == "bst_locate_leaf":
        assert target is not None
        if condition_id == "cond_leaf_ge":
            out, _, _, _ = run_bst_locate_leaf(arr, target, inclusive_leaf=True)
            return out
        if condition_id == "cond_leaf_gt":
            out, _, _, _ = run_bst_locate_leaf(arr, target, inclusive_leaf=False)
            return out
        left, right = 0, len(arr) - 1
        while left < right:
            mid = (left + right) // 2
            if arr[mid] >= target:
                right = mid
            else:
                left = mid + 1
        return arr[left] if arr[left] == target else -1

    if algorithm == "bst_locate_split":
        assert target is not None
        if condition_id == "cond_mid":
            out, _, _, _ = run_bst_locate_split(arr, target, keep_mid=True)
            return out
        if condition_id == "cond_mid_minus_1":
            out, _, _, _ = run_bst_locate_split(arr, target, keep_mid=False)
            return out
        left, right = 0, len(arr) - 1
        steps = 0
        while left < right and steps < BINARY_SEARCH_STEP_BUDGET:
            steps += 1
            mid = (left + right) // 2
            if arr[mid] >= target:
                right = min(len(arr) - 1, mid + 1)
            else:
                left = mid + 1
        return -1

    if algorithm == "hash_linear_probing_wrap":
        assert target is not None
        if condition_id == "cond_mod_m":
            out, _, _, _ = run_hash_linear_probing_wrap(arr, target, wrap_around=True)
            return out
        if condition_id == "cond_no_wrap":
            out, _, _, _ = run_hash_linear_probing_wrap(arr, target, wrap_around=False)
            return out
        m = len(arr)
        idx = target % m
        mod_base = max(1, m - 1)
        for _ in range(m):
            if arr[idx] == target:
                return idx
            if arr[idx] == -1:
                return -1
            idx = (idx + 1) % mod_base
        return -1

    if algorithm == "hash_linear_probing_steps":
        assert target is not None
        if condition_id == "cond_m":
            out, _, _, _ = run_hash_linear_probing_steps(arr, target, check_all_slots=True)
            return out
        if condition_id == "cond_m_minus_1":
            out, _, _, _ = run_hash_linear_probing_steps(arr, target, check_all_slots=False)
            return out
        m = len(arr)
        idx = target % m
        for _ in range(m // 2):
            if arr[idx] == target:
                return idx
            if arr[idx] == -1:
                return -1
            idx = (idx + 1) % m
        return -1

    if algorithm == "min_heap_sift_down":
        if condition_id == "cond_right_smallest":
            out, _, _, _ = run_min_heap_sift_down(arr, compare_smallest=True)
            return out
        if condition_id == "cond_right_parent":
            out, _, _, _ = run_min_heap_sift_down(arr, compare_smallest=False)
            return out
        values = list(arr)
        n = len(values)
        i = 0
        while True:
            left = 2 * i + 1
            right = 2 * i + 2
            if left >= n:
                break
            smallest = left if values[left] < values[i] else i
            if right < n and values[right] > values[smallest]:
                smallest = right
            if smallest == i:
                break
            values[i], values[smallest] = values[smallest], values[i]
            i = smallest
        return values

    if algorithm == "hash_linear_probing":
        assert target is not None
        if condition_id == "cond_eq_neg1":
            out, _, _, _ = run_hash_linear_probing(arr, target, skip_tombstones=True)
            return out
        if condition_id == "cond_lt_0":
            out, _, _, _ = run_hash_linear_probing(arr, target, skip_tombstones=False)
            return out
        m = len(arr)
        idx = target % m
        for _ in range(m):
            if arr[idx] == target:
                return idx
            if arr[idx] == -2:
                return -1
            idx = (idx + 1) % m
        return -1

    if algorithm == "bst_locate":
        assert target is not None
        if condition_id == "cond_ge":
            out, _, _, _ = run_bst_locate(arr, target, inclusive_left=True)
            return out
        if condition_id == "cond_gt":
            out, _, _, _ = run_bst_locate(arr, target, inclusive_left=False)
            return out
        left, right = 0, len(arr) - 1
        while left < right:
            mid = (left + right) // 2
            if arr[mid] == target:
                right = mid
            else:
                left = mid + 1
        return arr[left] if arr[left] >= target else -1

    if algorithm == "insertion_sort":
        if condition_id == "cond_ge0":
            out, _, _, _ = run_insertion_sort(arr, include_zero=True)
            return out
        if condition_id == "cond_gt0":
            out, _, _, _ = run_insertion_sort(arr, include_zero=False)
            return out
        return list(arr)

    if algorithm == "binary_search_first_occurrence":
        assert target is not None
        if condition_id == "cond_left":
            out, _, _, _ = run_binary_search_first_occurrence(arr, target, keep_searching_left=True)
            return out
        if condition_id == "cond_early":
            out, _, _, _ = run_binary_search_first_occurrence(arr, target, keep_searching_left=False)
            return out
        left, right, ans = 0, len(arr) - 1, -1
        while left <= right:
            mid = (left + right) // 2
            if arr[mid] == target:
                ans = mid
                left = mid + 1
            elif arr[mid] < target:
                left = mid + 1
            else:
                right = mid - 1
        return ans

    assert target is not None
    if condition_id == "cond_le":
        out, _, _, _ = run_binary_search(arr, target, inclusive=True)
        return out
    if condition_id == "cond_lt":
        out, _, _, _ = run_binary_search(arr, target, inclusive=False)
        return out
    if condition_id == "cond_ne":
        left, right = 0, len(arr) - 1
        steps = 0
        while left != right and steps < BINARY_SEARCH_STEP_BUDGET:
            steps += 1
            mid = (left + right) // 2
            if arr[mid] == target:
                return mid
            if arr[mid] < target:
                left = mid + 1
            else:
                right = mid - 1
        return -1
    return -1


def grade_patch_mission(
    ordered_block_ids: list[str],
    selected_condition_id: str,
    algorithm: str = "binary_search",
) -> tuple[bool, bool, bool, list[PatchTestCaseResult], list[str]]:
    """Deterministically grade Mission 2 (Bridge Patch) block order and Python test runs."""
    spec = _patch_spec(algorithm)
    order_correct = list(ordered_block_ids) == list(spec["canonical_order"])
    valid_conditions = {opt.condition_id for opt in spec["conditions"]}
    condition_correct = selected_condition_id == spec["correct_condition"]

    test_results: list[PatchTestCaseResult] = []
    mistakes: list[str] = []

    if not order_correct:
        mistakes.append("Code blocks are in the wrong execution order.")

    if selected_condition_id not in valid_conditions:
        mistakes.append("Select one of the listed rule options before running the checks.")
        for label, _, _, expected in spec["tests"]:
            test_results.append(
                PatchTestCaseResult(
                    label=label,
                    passed=False,
                    actual_text="INVALID",
                    expected_text=_format_output(expected),
                )
            )
        return False, order_correct, False, test_results, mistakes

    all_tests_passed = True
    for label, arr, target, expected in spec["tests"]:
        actual = _run_patch_condition(spec["algorithm"], selected_condition_id, arr, target)
        case_passed = order_correct and (actual == expected)
        if not case_passed:
            all_tests_passed = False
        test_results.append(
            PatchTestCaseResult(
                label=label,
                passed=case_passed,
                actual_text=_format_output(actual),
                expected_text=_format_output(expected),
            )
        )

    if not condition_correct:
        chosen_opt = next((opt for opt in spec["conditions"] if opt.condition_id == selected_condition_id), None)
        chosen_code = chosen_opt.code if chosen_opt else selected_condition_id
        first_fail = next((tc for tc in test_results if not tc.passed), None)
        if first_fail is not None:
            mistakes.append(
                f"Rule `{chosen_code}` failed on '{first_fail.label}': it gave {first_fail.actual_text} instead of {first_fail.expected_text}. Check how this rule behaves on that edge case and try another option."
            )
        else:
            mistakes.append(
                f"Rule `{chosen_code}` failed an edge-case check. Compare the boundary condition on small inputs and try another option."
            )

    passed = order_correct and condition_correct and all_tests_passed
    return passed, order_correct, condition_correct, test_results, mistakes


def _teach_spec(algorithm: str) -> dict[str, Any]:
    """Return deterministic concept puzzle and rubric for Mission 3 (Teach Alex the Concept)."""
    if algorithm == "min_heap_sift_up":
        return {
            "algorithm": "min_heap_sift_up",
            "concept_title": "Root Boundary in Binary Min-Heap siftUp()",
            "alex_question": (
                "In siftUp(), when index i moves up the tree, why must the loop use `while i > 0` "
                "instead of `while i > 1`?"
            ),
            "alex_misconception": (
                "Stopping at `i > 1` avoids checking parent index 0 too early."
            ),
            "correct_option": "opt_sift_up_root",
            "options": [
                TeachOptionSchema(
                    option_id="opt_sift_up_gt1",
                    label="Keep while i > 1 because root index 0 is already sorted",
                ),
                TeachOptionSchema(
                    option_id="opt_sift_up_root",
                    label="Use while i > 0 so nodes at index 1 or 2 compare against root index 0",
                ),
                TeachOptionSchema(
                    option_id="opt_sift_up_once",
                    label="Swap only one time because one parent comparison is enough",
                ),
            ],
            "explanation_prompt": (
                "Teach Alex WHY `while i > 0` is needed for nodes reaching index 1 or 2."
            ),
            "keyword_groups": [
                ("root index 0", ("root", "index 0", "0", "parent", "arr[0]")),
                ("child at index 1 or 2", ("i == 1", "index 1", "index 2", "i > 0", "child", "bubble", "swap")),
                ("min-heap invariant", ("invariant", "smaller", "minimum", "min", "heap")),
            ],
        }
    if algorithm == "min_heap_leaf_bound":
        return {
            "algorithm": "min_heap_leaf_bound",
            "concept_title": "Last-Leaf Boundary in Binary Min-Heap siftDown()",
            "alex_question": (
                "In siftDown(), why should we break on `left >= n` instead of `left >= n - 1`?"
            ),
            "alex_misconception": (
                "If `left == n - 1`, there is no right child so we can stop early."
            ),
            "correct_option": "opt_left_ge_n",
            "options": [
                TeachOptionSchema(
                    option_id="opt_left_n_minus_1",
                    label="Break on left >= n - 1 because nodes need both children to swap",
                ),
                TeachOptionSchema(
                    option_id="opt_left_ge_n",
                    label="Break only on left >= n so a valid single left child at n - 1 still swaps",
                ),
                TeachOptionSchema(
                    option_id="opt_right_ge_n",
                    label="Break whenever right >= n to save one comparison",
                ),
            ],
            "explanation_prompt": (
                "Teach Alex WHY index `n - 1` can still be a valid left child in a min-heap."
            ),
            "keyword_groups": [
                ("valid left child at n - 1", ("n - 1", "left", "single", "child", "last", "valid")),
                ("heap invariant", ("invariant", "smaller", "parent", "swap", "heap")),
                ("stop only when out of bounds", ("n", "out of bounds", "leaf", "missing", ">=")),
            ],
        }
    if algorithm == "bst_locate_leaf":
        return {
            "algorithm": "bst_locate_leaf",
            "concept_title": "Inclusive Leaf Check in External BST locate(k)",
            "alex_question": (
                "Once locate(k) reaches a single leaf `arr[left]`, why must it check `arr[left] >= target` "
                "instead of `arr[left] > target`?"
            ),
            "alex_misconception": (
                "Using `>` makes sure we return a key strictly larger than target."
            ),
            "correct_option": "opt_leaf_ge",
            "options": [
                TeachOptionSchema(
                    option_id="opt_leaf_gt",
                    label="Use arr[left] > target so exact keys return -1",
                ),
                TeachOptionSchema(
                    option_id="opt_leaf_ge",
                    label="Use arr[left] >= target because locate(k) returns the smallest key >= k",
                ),
                TeachOptionSchema(
                    option_id="opt_leaf_eq",
                    label="Use arr[left] == target because locate only finds exact keys",
                ),
            ],
            "explanation_prompt": (
                "Teach Alex WHY exact key matches at the leaf must satisfy `arr[left] >= target`."
            ),
            "keyword_groups": [
                ("exact match included", ("equal", "exact", "==", ">=", "match")),
                ("smallest key >= target", ("minimal", "smallest", "leaf", "locate", "target")),
                ("avoid false -1", ("-1", "infinity", "miss", "skip", "valid")),
            ],
        }
    if algorithm == "bst_locate_split":
        return {
            "algorithm": "bst_locate_split",
            "concept_title": "Keeping Splitter Bounds Inclusive in External BST locate(k)",
            "alex_question": (
                "When `arr[mid] >= target` in external BST locate(k), why do we set `right = mid` "
                "instead of `right = mid - 1`?"
            ),
            "alex_misconception": (
                "Setting `right = mid - 1` drops `mid` cleanly like standard binary search."
            ),
            "correct_option": "opt_keep_mid",
            "options": [
                TeachOptionSchema(
                    option_id="opt_drop_mid",
                    label="Set right = mid - 1 so mid is excluded from the left range",
                ),
                TeachOptionSchema(
                    option_id="opt_keep_mid",
                    label="Set right = mid because arr[mid] itself may be the smallest key >= target",
                ),
                TeachOptionSchema(
                    option_id="opt_plus_mid",
                    label="Set right = mid + 1 to widen the search interval",
                ),
            ],
            "explanation_prompt": (
                "Teach Alex WHY `mid` must remain inside `[left..right]` when `arr[mid] >= target`."
            ),
            "keyword_groups": [
                ("mid can be the answer", ("mid", "candidate", "smallest", "minimal", "answer", "exact")),
                ("inclusive left bound", ("right = mid", "keep", "include", "range", "interval", ">=")),
                ("avoid skipping valid leaf", ("skip", "drop", "miss", "lose", "-1")),
            ],
        }
    if algorithm == "hash_linear_probing_wrap":
        return {
            "algorithm": "hash_linear_probing_wrap",
            "concept_title": "Circular Modulo Wrap-Around in Linear Probing",
            "alex_question": (
                "When a hash probe reaches slot `m - 1`, why does `idx = idx + 1` fail instead of "
                "`idx = (idx + 1) % m`?"
            ),
            "alex_misconception": (
                "Keys collided from near the end stay in slots up to `m - 1`."
            ),
            "correct_option": "opt_wrap_mod_m",
            "options": [
                TeachOptionSchema(
                    option_id="opt_no_wrap",
                    label="Increment idx + 1 without modulo so probes stop at the array end",
                ),
                TeachOptionSchema(
                    option_id="opt_wrap_mod_m",
                    label="Use (idx + 1) % m so collision chains wrap circularly to slot 0",
                ),
                TeachOptionSchema(
                    option_id="opt_wrap_m_minus_1",
                    label="Use (idx + 1) % (m - 1) to skip the last hash slot",
                ),
            ],
            "explanation_prompt": (
                "Teach Alex WHY linear probing needs `% m` to wrap past slot `m - 1`."
            ),
            "keyword_groups": [
                ("modulo m wrap around", ("wrap", "% m", "modulo", "circular", "slot 0", "0")),
                ("collision chain past end", ("collision", "probe", "end", "m - 1", "index")),
                ("missed wrapped key", ("miss", "skip", "out of bounds", "return -1")),
            ],
        }
    if algorithm == "hash_linear_probing_steps":
        return {
            "algorithm": "hash_linear_probing_steps",
            "concept_title": "Full-Table Probe Count in Linear Probing",
            "alex_question": (
                "Why must linear probing `find(k)` allow `range(m)` probes instead of `range(m - 1)`?"
            ),
            "alex_misconception": (
                "Probing `m - 1` slots is enough because the starting slot was already chosen."
            ),
            "correct_option": "opt_range_m",
            "options": [
                TeachOptionSchema(
                    option_id="opt_range_m_minus_1",
                    label="Check m - 1 slots because the last slot is never needed",
                ),
                TeachOptionSchema(
                    option_id="opt_range_m",
                    label="Check all m slots so keys on the final slot of a full or tombstone run are found",
                ),
                TeachOptionSchema(
                    option_id="opt_range_half",
                    label="Check m // 2 slots to limit worst-case runtime",
                ),
            ],
            "explanation_prompt": (
                "Teach Alex WHY stopping after `m - 1` probes misses a valid key."
            ),
            "keyword_groups": [
                ("all m slots", ("all", "m slots", "range(m)", "final", "last", "full")),
                ("probe count", ("probe", "tombstone", "collision", "step", "wrap")),
                ("missed key on last probe", ("miss", "skip", "return -1", "m - 1")),
            ],
        }
    if algorithm == "min_heap_sift_down":
        return {
            "algorithm": "min_heap_sift_down",
            "concept_title": "Binary Min-Heap Invariant During siftDown()",
            "alex_question": (
                "In siftDown(), if both children are smaller than parent arr[i], why can't I check "
                "`arr[right] < arr[i]` and swap with the right child?"
            ),
            "alex_misconception": (
                "Checking `arr[right] < arr[i]` already swaps with a child smaller than the parent."
            ),
            "correct_option": "opt_pick_smallest",
            "options": [
                TeachOptionSchema(
                    option_id="opt_right_vs_parent",
                    label="Compare arr[right] < arr[i] because swapping any smaller child works",
                ),
                TeachOptionSchema(
                    option_id="opt_pick_smallest",
                    label="Compare arr[right] < arr[smallest] so the minimum child moves to the parent",
                ),
                TeachOptionSchema(
                    option_id="opt_swap_larger",
                    label="Pick the larger child first so the root stays balanced",
                ),
            ],
            "explanation_prompt": (
                "Teach Alex WHY siftDown() must promote `min(arr[left], arr[right])` up to index `i`."
            ),
            "keyword_groups": [
                ("smallest or minimum child", ("smallest", "smaller", "minimum", "min", "both")),
                ("min-heap parent <= child invariant", ("invariant", "parent", "left", "right", "child", "root")),
                ("invariant violation", ("violate", "break", "greater", "larger", "bigger")),
            ],
        }

    if algorithm == "hash_linear_probing":
        return {
            "algorithm": "hash_linear_probing",
            "concept_title": "Linear Probing Search Past Deleted Tombstones",
            "alex_question": (
                "A deleted slot (-2) holds no key now. Why can't `find(k)` stop at any negative "
                "marker like `arr[idx] < 0`?"
            ),
            "alex_misconception": (
                "Stopping on `< 0` skips both empty slots and deleted slots cleanly."
            ),
            "correct_option": "opt_skip_tombstone",
            "options": [
                TeachOptionSchema(
                    option_id="opt_stop_negative",
                    label="Stop whenever arr[idx] < 0 because empty and deleted slots both mean absent",
                ),
                TeachOptionSchema(
                    option_id="opt_skip_tombstone",
                    label="Stop only on empty (-1) and skip deleted tombstones (-2) along the probe chain",
                ),
                TeachOptionSchema(
                    option_id="opt_stop_tombstone",
                    label="Stop on -2 deleted markers so probe chains stay short",
                ),
            ],
            "explanation_prompt": (
                "Teach Alex WHY linear probing must continue past `-2` tombstones and stop only on `-1`."
            ),
            "keyword_groups": [
                ("tombstone deleted marker", ("tombstone", "deleted", "delete", "-2", "removed")),
                ("empty slot -1 stops probe", ("-1", "empty", "null", "probe", "chain", "after")),
                ("later keys skipped", ("miss", "skip", "later", "collision", "present", "wrap")),
            ],
        }

    if algorithm == "bst_locate":
        return {
            "algorithm": "bst_locate",
            "concept_title": "External Binary Search Tree Invariant (k1 <= k < k2)",
            "alex_question": (
                "In external search trees, slide 12 checks `key(v) >= k` to branch left! "
                "Shouldn't an exact match `key(v) == k` go right instead?"
            ),
            "alex_misconception": (
                "I changed `key(v) >= k` to `key(v) > k` because equal values feel like they belong on the right."
            ),
            "correct_option": "opt_ge_left",
            "options": [
                TeachOptionSchema(
                    option_id="opt_gt_right",
                    label="Branch left only on key(v) > k so equal keys visit the right subtree",
                ),
                TeachOptionSchema(
                    option_id="opt_ge_left",
                    label="Keep key(v) >= k going left because the invariant puts k1 <= k < k2",
                ),
                TeachOptionSchema(
                    option_id="opt_eq_stop",
                    label="Return immediately at internal splitter node v without checking leaves",
                ),
            ],
            "explanation_prompt": (
                "Teach Alex WHY `key(v) >= k` goes left in an external search tree instead of `>`."
            ),
            "keyword_groups": [
                ("search tree invariant k1 <= k < k2", ("<=", "invariant", "invariante", "suchbaum-regel", "left", "teilbaum")),
                ("exact splitter leaf placement", ("equal", "==", "exact", "same", "splitter", "leaf", "blatt", "key(v)")),
                ("minimal key >= target", ("minimal", "smallest", "miss", "skip", "wrong subtree", "right")),
            ],
        }

    if algorithm == "insertion_sort":
        return {
            "algorithm": "insertion_sort",
            "concept_title": "Index-0 Shifting Bound in Insertion Sort",
            "alex_question": (
                "In insertion sort, I wrote `while j > 0` so `j` stays strictly positive. "
                "Why would we ever need `j >= 0`?"
            ),
            "alex_misconception": (
                "Element 0 is already at the start, so skipping `j == 0` avoids shifting off the front."
            ),
            "correct_option": "opt_ge0_shift",
            "options": [
                TeachOptionSchema(
                    option_id="opt_gt0_safe",
                    label="Keep while j > 0 so j never hits zero",
                ),
                TeachOptionSchema(
                    option_id="opt_ge0_shift",
                    label="Use while j >= 0 so index 0 is compared and shifted when key is smaller",
                ),
                TeachOptionSchema(
                    option_id="opt_gt1_fast",
                    label="Use while j > 1 because index 0 stays fixed",
                ),
            ],
            "explanation_prompt": (
                "Teach Alex WHY `j >= 0` is required and what happens to `arr[0]` without it."
            ),
            "keyword_groups": [
                ("index 0 boundary", ("index 0", "arr[0]", "first", "front", "zero", "j == 0", "j >= 0")),
                ("smallest key shifting", ("small", "shift", "move", "compare", "minimum", "key")),
                ("loop termination", ("stop", "j = -1", "j -= 1", "sorted prefix", "invariant")),
            ],
        }

    if algorithm == "binary_search_first_occurrence":
        return {
            "algorithm": "binary_search_first_occurrence",
            "concept_title": "Earliest Duplicate Search Invariant",
            "alex_question": (
                "When `arr[mid] == target`, we already found target! Why shouldn't I return `mid` right away?"
            ),
            "alex_misconception": (
                "Returning immediately on `arr[mid] == target` always finds a valid match faster."
            ),
            "correct_option": "opt_keep_left",
            "options": [
                TeachOptionSchema(
                    option_id="opt_early_ret",
                    label="Return mid immediately on the first match",
                ),
                TeachOptionSchema(
                    option_id="opt_keep_left",
                    label="Save ans = mid and set right = mid - 1 to check for earlier copies",
                ),
                TeachOptionSchema(
                    option_id="opt_keep_right",
                    label="Save ans = mid and set left = mid + 1 to find the last copy",
                ),
            ],
            "explanation_prompt": (
                "Teach Alex WHY returning `mid` early breaks duplicate queries."
            ),
            "keyword_groups": [
                ("duplicate handling", ("duplicate", "copy", "copies", "earlier", "first", "leftmost")),
                ("leftward narrowing", ("right = mid - 1", "left", "ans", "record", "save", "continue")),
                ("early return bug", ("early", "miss", "skip", "index")),
            ],
        }

    return {
        "algorithm": "binary_search",
        "concept_title": "Closed Search Intervals & Single-Element Termination",
        "alex_question": (
            "Wait: when `left == right`, only one element remains. Shouldn't I write `while left < right:` "
            "so `left == right` doesn't loop forever?"
        ),
        "alex_misconception": (
            "I fear `while left <= right:` causes an infinite loop when left and right meet."
        ),
        "correct_option": "opt_le_check",
        "options": [
            TeachOptionSchema(
                option_id="opt_lt_safe",
                label="Keep while left < right: because equal pointers loop forever",
            ),
            TeachOptionSchema(
                option_id="opt_le_check",
                label="Use while left <= right: so a 1-element interval is checked and terminates",
            ),
            TeachOptionSchema(
                option_id="opt_neq_only",
                label="Use while left != right: so bounds cross safely",
            ),
        ],
        "explanation_prompt": (
            "Teach Alex WHY `while left <= right:` checks the last element AND still stops cleanly."
        ),
        "keyword_groups": [
            ("one remaining element", ("one", "single", "last", "1-element", "left == right", "left==right", "equal", "same index")),
            ("termination on mismatch", ("mid + 1", "mid - 1", "shrink", "terminate", "stop", "exit", "no infinite", "not infinite")),
            ("skip prevention", ("skip", "miss", "check", "inclusive", "<=")),
        ],
    }


def build_teach_puzzle(
    mission_id: str = "mission_3_teach_alex",
    algorithm: str = "binary_search",
) -> TeachPuzzleSchema:
    """Build deterministic Mission 3 (Teach Alex the Concept) prompt and rule choices."""
    spec = _teach_spec(algorithm)
    return TeachPuzzleSchema(
        mission_id=mission_id,
        algorithm=spec["algorithm"],
        concept_title=spec["concept_title"],
        alex_question=spec["alex_question"],
        alex_misconception=spec["alex_misconception"],
        options=spec["options"],
        explanation_prompt=spec["explanation_prompt"],
        min_explanation_chars=20,
    )


def grade_teach_mission(
    algorithm: str,
    selected_option_id: str,
    student_explanation: str,
) -> tuple[bool, bool, bool, list[str], list[str]]:
    """Deterministically grade the learner's Mission 3 concept rule and explanation."""
    spec = _teach_spec(algorithm)
    valid_options = {opt.option_id for opt in spec["options"]}
    option_correct = selected_option_id == spec["correct_option"]

    clean_text = " ".join(student_explanation.split()).strip()
    lowered = clean_text.lower()
    matched_concepts: list[str] = []
    for concept_name, keywords in spec["keyword_groups"]:
        if any(kw in lowered for kw in keywords):
            matched_concepts.append(concept_name)

    explanation_clear = len(clean_text) >= 20 and len(matched_concepts) >= 2
    mistakes: list[str] = []

    if selected_option_id not in valid_options:
        mistakes.append("Select one of the listed rule options before checking with Alex.")
    elif not option_correct:
        mistakes.append(
            "That rule still fails on edge cases. Pick the option that keeps the core data-structure rule true on every step."
        )

    if not explanation_clear:
        mistakes.append(
            "Add one clear sentence explaining what the rule checks and what goes wrong if you skip it."
        )

    passed = option_correct and explanation_clear
    return passed, option_correct, explanation_clear, matched_concepts, mistakes
