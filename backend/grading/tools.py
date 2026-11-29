"""Reply-aligned tool registry for PeerQuest (search_notes, tests, grading, exercise gen, review)."""

import re
from typing import Any, Literal, Optional

from backend.contracts.schemas import PatchTestCaseResult, VerifierResultSchema
from backend.persistence.storage import PeerQuestStore
from backend.grading.verifier import (
    _patch_spec,
    grade_patch_mission,
    grade_teach_mission,
    grade_trace_mission,
    verify_counterexample,
)

TOOL_SPECS: list[dict[str, str]] = [
    {
        "name": "search_notes",
        "description": "Search uploaded lecture notes (RAG) for matching rules and examples.",
    },
    {
        "name": "run_tests",
        "description": "Run deterministic Python verifier checks on student test inputs.",
    },
    {
        "name": "grade_answer",
        "description": "Grade warmup rule picks, pointer traces, and explanations in Python.",
    },
    {
        "name": "generate_exercise",
        "description": "Build a playable study week from uploaded lecture slides.",
    },
    {
        "name": "schedule_review",
        "description": "Prune stale study logs and schedule the next week via Dreamer.",
    },
]

_STOPWORDS = {
    "the",
    "and",
    "for",
    "with",
    "this",
    "that",
    "what",
    "when",
    "where",
    "how",
    "why",
    "does",
    "your",
    "code",
    "loop",
    "from",
    "into",
}


def search_notes(
    store: PeerQuestStore,
    learner_id: str,
    query: str,
    limit: int = 3,
) -> list[dict[str, Any]]:
    """Lightweight deterministic RAG search across a learner's stored notes."""
    notes = store.list_lecture_notes(learner_id, limit=30)
    if not notes:
        return []

    raw_tokens = re.findall(r"[A-Za-z0-9_<=≥>]+", (query or "").lower())
    tokens = [tok for tok in raw_tokens if len(tok) >= 2 and tok not in _STOPWORDS]

    ranked: list[dict[str, Any]] = []
    for note in notes:
        title_low = note.title.lower()
        topic_low = (note.topic or "").lower()
        chunks = [
            part.strip()
            for part in re.split(r"\n{2,}|(?<=[.!?])\s+", note.content)
            if part.strip()
        ]
        if not chunks:
            chunks = [note.content[:220]]

        if not tokens:
            ranked.append(
                {
                    "note_id": note.note_id,
                    "title": note.title,
                    "topic": note.topic,
                    "snippet": chunks[0][:240],
                    "score": 1,
                }
            )
            continue

        best_score = 0
        best_snippet = chunks[0][:240]
        header_bonus = sum(2 for tok in tokens if tok in title_low or tok in topic_low)

        for chunk in chunks:
            chunk_low = chunk.lower()
            score = header_bonus + sum(1 for tok in tokens if tok in chunk_low)
            if score > best_score:
                best_score = score
                best_snippet = chunk[:240]

        if best_score > 0:
            ranked.append(
                {
                    "note_id": note.note_id,
                    "title": note.title,
                    "topic": note.topic,
                    "snippet": best_snippet,
                    "score": best_score,
                }
            )

    ranked.sort(key=lambda item: item["score"], reverse=True)
    return ranked[: max(1, limit)]


def run_tests(
    algorithm: str,
    arr: list[int],
    target: Optional[int] = None,
    run_fixed_version: bool = False,
) -> VerifierResultSchema:
    """Execute deterministic Python counterexample verification."""
    return verify_counterexample(
        algorithm=algorithm,
        arr=arr,
        target=target,
        run_fixed_version=run_fixed_version,
    )


def grade_warmup(
    algorithm: str,
    selected_condition_id: str,
) -> tuple[bool, list[PatchTestCaseResult], list[str]]:
    """Grade Mission 1 (Warmup rule check) deterministically against 3 Python tests."""
    spec = _patch_spec(algorithm)
    passed, _, condition_correct, test_results, mistakes = grade_patch_mission(
        ordered_block_ids=list(spec["canonical_order"]),
        selected_condition_id=selected_condition_id,
        algorithm=algorithm,
    )
    return passed and condition_correct, test_results, mistakes


def grade_answer(
    kind: Literal["warmup", "trace", "patch", "teach"],
    **kwargs: Any,
) -> Any:
    """Unified deterministic grading entrypoint for all mission types."""
    if kind == "warmup":
        return grade_warmup(
            algorithm=kwargs["algorithm"],
            selected_condition_id=kwargs["selected_condition_id"],
        )
    if kind == "trace":
        return grade_trace_mission(
            arr=kwargs["arr"],
            target=kwargs["target"],
            submitted_steps=kwargs["submitted_steps"],
            algorithm=kwargs.get("algorithm", "binary_search"),
        )
    if kind == "patch":
        return grade_patch_mission(
            ordered_block_ids=kwargs["ordered_block_ids"],
            selected_condition_id=kwargs["selected_condition_id"],
            algorithm=kwargs.get("algorithm", "binary_search"),
        )
    if kind == "teach":
        return grade_teach_mission(
            algorithm=kwargs["algorithm"],
            selected_option_id=kwargs["selected_option_id"],
            student_explanation=kwargs["student_explanation"],
        )
    raise ValueError(f"Unsupported grade kind '{kind}'.")
