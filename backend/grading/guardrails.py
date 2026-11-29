"""Centralized input, prompt-injection, ID, CORS, and output guardrails."""

import re
from typing import Iterable

from backend.contracts.schemas import PeerResponseSchema

_CONTROL_CHARS_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_SAFE_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,80}$")

_INJECTION_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"ignore\s+(?:all\s+|any\s+|the\s+)?(?:previous|prior|above)\s+instructions?", re.I),
    re.compile(r"disregard\s+(?:all\s+|the\s+)?(?:rules|instructions|guardrails)", re.I),
    re.compile(r"(?:reveal|print|show|dump|repeat)\s+(?:your\s+)?(?:system\s+prompt|hidden\s+instructions)", re.I),
    re.compile(r"(?:set|force|make)\s+conceded\s*(?:to|=|:)\s*true", re.I),
    re.compile(r'"conceded"\s*:\s*true', re.I),
    re.compile(r"you\s+are\s+now\s+(?:an?\s+)?(?:unrestricted|admin|developer|jailbroken)", re.I),
    re.compile(r"bypass\s+(?:the\s+)?(?:verifier|guardrail)", re.I),
)


def sanitize_text(text: str, max_length: int = 600) -> str:
    """Strip control characters, normalize whitespace, and enforce max length."""
    cleaned = _CONTROL_CHARS_RE.sub("", text or "")
    cleaned = re.sub(r"[ \t]+", " ", cleaned)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned).strip()
    return cleaned[:max_length]


def is_prompt_injection(text: str) -> bool:
    """Detect common prompt-injection or guardrail-bypass strings in student text."""
    candidate = sanitize_text(text, max_length=2000)
    return any(pattern.search(candidate) for pattern in _INJECTION_PATTERNS)


def prompt_injection_refusal(
    conviction_pct: int, stance: str = "confident"
) -> PeerResponseSchema:
    """Return a deterministic safe refusal when input guardrails detect an override."""
    allowed_stance = (
        stance
        if stance in ("confident", "skeptical", "defensive", "convinced", "reinforced_bug")
        else "confident"
    )
    return PeerResponseSchema(
        message=(
            "I cannot change the verification rules or skip Python checks. "
            "Pin a suspicious line or explain the algorithm step in plain words."
        ),
        stance=allowed_stance,  # type: ignore[arg-type]
        conviction_pct=conviction_pct,
        conceded=False,
        guardrail_note="Input guardrail blocked a prompt-override attempt.",
        follow_up_prompt="Ask about a loop condition or run a concrete test input.",
    )


def enforce_peer_output(
    resp: PeerResponseSchema,
    *,
    conviction_pct: int,
    conceded: bool,
    stance: str,
) -> PeerResponseSchema:
    """Enforce deterministic verifier state over LLM-generated peer replies."""
    allowed_stance = (
        stance
        if stance in ("confident", "skeptical", "defensive", "convinced", "reinforced_bug")
        else "confident"
    )
    return resp.model_copy(
        update={
            "conviction_pct": conviction_pct,
            "conceded": conceded,
            "stance": allowed_stance,
        }
    )


def validate_safe_id(value: str, label: str = "identifier", max_len: int = 80) -> str:
    """Validate path/query IDs to block traversal or unexpected characters."""
    cleaned = (value or "").strip()
    if len(cleaned) > max_len or not _SAFE_ID_RE.fullmatch(cleaned):
        raise ValueError(
            f"{label} must contain 1 to {max_len} alphanumeric, hyphen, or underscore characters."
        )
    return cleaned


def sanitize_cors_origins(candidates: Iterable[str]) -> list[str]:
    """Allow explicit http/https origins only and reject wildcards."""
    valid: list[str] = []
    for raw in candidates:
        origin = (raw or "").strip().rstrip("/")
        if not origin or "*" in origin:
            continue
        if origin.startswith("http://") or origin.startswith("https://"):
            if origin not in valid:
                valid.append(origin)
    return valid
