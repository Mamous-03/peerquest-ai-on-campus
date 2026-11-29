"""Deterministic PDF and text parser for PeerQuest slide and exercise uploads."""

from collections import Counter
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
import re

from pypdf import PdfReader

MAX_UPLOAD_BYTES = 10 * 1024 * 1024
MAX_PDF_PAGES = 120
ALLOWED_EXTENSIONS = {".pdf", ".txt", ".md"}

_UMLAUT_MAP = {
    "a": "ä",
    "o": "ö",
    "u": "ü",
    "A": "Ä",
    "O": "Ö",
    "U": "Ü",
}
_CODE_LINE_RE = re.compile(
    r"^\s*(?:def\s+|function\s+|while\s+|for\s+|if\s+|elif\s+|else:|falls\s+|sonst\b|return\b|.*(?:arr\[.*\]|locate\(|insert\(|remove\(|v\.left|v\.right|key\(|<=|>=|≤|≥))"
)
_COMPLEXITY_RE = re.compile(
    r"(?<![A-Za-z0-9_])[OΘΩ]\((?:1|log\s*n|n\s*log\s*n|n\^?2|n)\)",
    re.IGNORECASE,
)
_EXERCISE_RE = re.compile(
    r"^\s*(?:(?:exercise|task|problem|aufgabe)\b|q\d+[.):]\s*|\d+[.)]\s+)",
    re.IGNORECASE,
)
_STRATEGY_FALLBACK_RE = re.compile(
    r"^\s*(?:strategie|definition:|lemma|korrektheit|beispiel:|einfachrotation|doppelrotation)",
    re.IGNORECASE,
)
_HEADING_RE = re.compile(
    r"^(?:#{1,4}\s+.+|(?:slide|week|chapter|exercise|aufgabe|lecture|unit|part|binäre|avl|\(a,\s*b\)|suchstrukturen|suchbäume)\b.*)$",
    re.IGNORECASE,
)
_STOPWORDS = {
    "with", "from", "that", "this", "have", "your", "when", "then", "than",
    "into", "will", "what", "which", "each", "only", "they", "them", "been",
    "were", "also", "more", "some", "such", "does", "code", "file", "page",
    "slide", "week", "list", "element", "elements", "array", "target",
}

_TOPIC_PATTERNS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("Binary Search Boundaries", ("binary search", "binäre suche", "left <= right", "left < right", "mid")),
    ("Duplicate Boundary Invariants", ("first occurrence", "duplicate", "duplicates", "leftmost")),
    ("Insertion Sort Index-0 Shifting", ("insertion sort", "einfügesortieren", "j >= 0", "j > 0", "shift")),
    ("Binary Search Trees (locate / insert / remove)", ("binäre suchbäume", "binärer suchbaum", "suchbaum-regel", "suchbaum-invariante", "binary search tree", "bst", "locate(")),
    ("AVL Trees & Rotations", ("avl-bäume", "avl-baum", "avl-bedingung", "höhendifferenz", "einfachrotation", "doppelrotation", "avl tree", "balance factor")),
    ("(a, b)-Trees & Split Keys", ("(a, b)-baum", "(a, b)-bäume", "(2, 4)-baum", "split-schlüssel", "konkatenation", "aufspaltung", "b-tree")),
    ("Binary Heaps & Heapsort", ("binäre heaps", "binären heap", "binärer heap", "min-heap", "heapsort", "siftdown", "siftup", "deletemin", "delmin", "priority queue", "prioritätswarteschlangen", "binomial")),
    ("Hashing & Linear Probing", ("hashing", "hashtabelle", "linearem sondieren", "lineares sondieren", "linear probing", "double hashing", "quadratic probing", "universelles hashing", "perfektes hashing")),
    ("Loop Invariants & Termination", ("loop invariant", "invariant", "invariante", "korrektheit", "termination", "terminate")),
    ("Recursion & Base Cases", ("recursion", "recursive", "rekursion", "base case")),
    ("Divide & Conquer Sorting", ("merge sort", "quicksort", "divide and conquer")),
    ("Trees & Graph Traversal", ("graph", "bfs", "dfs", "tree", "traversal")),
)


def _normalize_pdf_text(text: str) -> str:
    """Repair decomposed LaTeX Beamer umlauts emitted by pypdf (e.g., 'Bin¨are', 'Bl ¨atter')."""
    text = re.sub(
        r"(?<=[A-Za-z]) ¨([aou])",
        lambda m: _UMLAUT_MAP[m.group(1)],
        text,
    )
    text = re.sub(
        r"¨([aouAOU])",
        lambda m: _UMLAUT_MAP[m.group(1)],
        text,
    )
    return (
        text.replace("a\u0308", "ä")
        .replace("o\u0308", "ö")
        .replace("u\u0308", "ü")
        .replace("A\u0308", "Ä")
        .replace("O\u0308", "Ö")
        .replace("U\u0308", "Ü")
    )


@dataclass
class ParsedDocument:
    """Extracted text and metadata from one uploaded slide deck or exercise sheet."""

    filename: str
    file_type: str
    page_count: int
    char_count: int
    text: str
    headings: list[str]


@dataclass
class ExtractedCourseSignals:
    """Deterministic structural signals mined from uploaded lecture documents."""

    topics: list[str]
    code_snippets: list[str]
    exercise_prompts: list[str]
    complexity_terms: list[str]
    matched_algorithm: str
    slide_count: int
    total_words: int
    has_algorithm_match: bool = True


def _extract_headings(text: str) -> list[str]:
    """Extract clean heading lines from parsed document text."""
    headings: list[str] = []
    seen: set[str] = set()
    for raw_line in text.splitlines():
        line = " ".join(raw_line.split()).strip()
        if not line or len(line) > 80:
            continue
        is_title_like = (
            _HEADING_RE.match(line) is not None
            or (4 <= len(line) <= 60 and not line.endswith((".", ";", ",", ")")) and line[0].isupper())
        )
        if not is_title_like:
            continue
        cleaned = line.lstrip("#").strip()
        if cleaned and cleaned.lower() not in seen:
            seen.add(cleaned.lower())
            headings.append(cleaned)
        if len(headings) >= 12:
            break
    return headings


def extract_document_text(filename: str, raw_bytes: bytes) -> ParsedDocument:
    """Parse an uploaded .pdf, .txt, or .md file without calling any LLM."""
    raw_tail = re.split(r"[/\\]", filename or "upload.txt")[-1]
    safe_name = re.sub(r"[\x00-\x1f\x7f]", "", raw_tail).strip() or "upload.txt"
    ext = Path(safe_name).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        allowed = ", ".join(sorted(ALLOWED_EXTENSIONS))
        raise ValueError(f"Unsupported file type '{ext}'. Allowed types: {allowed}.")

    if not raw_bytes or len(raw_bytes) > MAX_UPLOAD_BYTES:
        raise ValueError(
            f"Uploaded file '{safe_name}' must be between 1 byte and {MAX_UPLOAD_BYTES // (1024 * 1024)} MB."
        )

    if ext == ".pdf":
        try:
            reader = PdfReader(BytesIO(raw_bytes))
            pages = reader.pages[:MAX_PDF_PAGES]
            page_texts = [(page.extract_text() or "").strip() for page in pages]
        except Exception as exc:
            raise ValueError(f"Could not read PDF file '{safe_name}'.") from exc
        page_count = max(1, len(pages))
        combined = "\n\n".join(part for part in page_texts if part)
    else:
        combined = raw_bytes.decode("utf-8", errors="replace").strip()
        sections = [
            part.strip()
            for part in re.split(r"\f|^---+$|^#{1,2}\s+", combined, flags=re.MULTILINE)
            if part.strip()
        ]
        page_count = max(1, len(sections))

    normalized = "\n".join(line.rstrip() for line in combined.splitlines()).strip()
    normalized = _normalize_pdf_text(normalized)
    if len(normalized) < 15:
        raise ValueError(
            f"File '{safe_name}' contained fewer than 15 readable text characters."
        )

    return ParsedDocument(
        filename=safe_name,
        file_type=ext.lstrip("."),
        page_count=page_count,
        char_count=len(normalized),
        text=normalized,
        headings=_extract_headings(normalized),
    )


def _fallback_topics(combined: str, headings: list[str]) -> list[str]:
    """Derive fallback topics from headings or frequent keywords when patterns miss."""
    if headings:
        return headings[:4]
    words = re.findall(r"[A-Za-z][A-Za-z0-9_-]{3,}", combined.lower())
    counts = Counter(word for word in words if word not in _STOPWORDS)
    top = [word.title() for word, _ in counts.most_common(4)]
    return top or ["Algorithm Logic & Edge Cases"]


def _count_keyword_hits(lowered: str, kw: str) -> int:
    """Count keyword occurrences using word boundaries for short alphanumeric tokens."""
    if kw.isalnum() and len(kw) <= 4:
        return len(re.findall(rf"(?<![a-z0-9]){re.escape(kw)}(?![a-z0-9])", lowered))
    return lowered.count(kw)


def extract_course_signals(
    slides_text: str,
    sheet_text: str = "",
    slide_count: int = 1,
) -> ExtractedCourseSignals:
    """Extract deterministic topics, code lines, complexity terms, and matched verifier algorithm."""
    combined = _normalize_pdf_text(f"{slides_text}\n\n{sheet_text}".strip())
    lowered = combined.lower()

    code_snippets: list[str] = []
    exercise_prompts: list[str] = []
    strategy_prompts: list[str] = []
    for raw_line in combined.splitlines():
        stripped = raw_line.strip()
        if not stripped:
            continue
        if (
            _EXERCISE_RE.match(stripped)
            and len(stripped) >= 12
            and stripped not in exercise_prompts
        ):
            exercise_prompts.append(stripped[:160])
        elif _CODE_LINE_RE.match(stripped) and stripped not in code_snippets:
            code_snippets.append(stripped[:140])
        elif (
            _STRATEGY_FALLBACK_RE.match(stripped)
            and len(stripped) >= 12
            and stripped not in strategy_prompts
        ):
            strategy_prompts.append(stripped[:160])

    if not exercise_prompts and strategy_prompts:
        exercise_prompts = strategy_prompts[:5]

    complexity_terms: list[str] = []
    for match in _COMPLEXITY_RE.findall(combined):
        norm = match.replace(" ", "")
        if norm not in complexity_terms:
            complexity_terms.append(norm)

    scored_topics: list[tuple[int, int, str]] = []
    for idx, (topic_name, keywords) in enumerate(_TOPIC_PATTERNS):
        hits = sum(_count_keyword_hits(lowered, kw) for kw in keywords)
        if hits > 0:
            scored_topics.append((hits, -idx, topic_name))
    scored_topics.sort(reverse=True)
    topics = [name for _, _, name in scored_topics]

    if not topics:
        topics = _fallback_topics(combined, _extract_headings(combined))

    insertion_hits = sum(
        _count_keyword_hits(lowered, kw)
        for kw in ("insertion sort", "einfügesortieren", "j >= 0", "j > 0", "shift")
    )
    binary_hits = sum(
        _count_keyword_hits(lowered, kw)
        for kw in ("binary search", "binäre suche", "left <= right", "left < right", "mid")
    )
    dup_hits = sum(
        _count_keyword_hits(lowered, kw) for kw in ("first occurrence", "duplicate", "duplicates", "leftmost")
    )
    bst_hits = sum(
        _count_keyword_hits(lowered, kw)
        for kw in (
            "suchbaum",
            "suchbäume",
            "binary search tree",
            "avl-baum",
            "avl-bäume",
            "(a, b)-baum",
            "locate(",
            "v.left",
            "v.right",
            "suchbaum-regel",
            "splitter key",
        )
    )
    heap_hits = sum(
        _count_keyword_hits(lowered, kw)
        for kw in (
            "binäre heaps",
            "binären heap",
            "binärer heap",
            "min-heap",
            "priority queue",
            "prioritätswarteschlangen",
            "siftdown",
            "siftup",
            "deletemin",
            "heapsort",
        )
    )
    hash_hits = sum(
        _count_keyword_hits(lowered, kw)
        for kw in (
            "linearem sondieren",
            "lineares sondieren",
            "linear probing",
            "quadratic probing",
            "double hashing",
            "universelles hashing",
            "hashtabelle",
            "hashing",
            "kollision",
        )
    )

    score_map = {
        "bst_locate": bst_hits,
        "min_heap_sift_down": heap_hits,
        "hash_linear_probing": hash_hits,
        "insertion_sort": insertion_hits,
        "binary_search_first_occurrence": dup_hits,
        "binary_search": binary_hits,
    }
    max_hits = max(score_map.values())
    if max_hits == 0:
        matched_algorithm = "binary_search"
        has_algorithm_match = False
    else:
        has_algorithm_match = True
        if bst_hits > 0 and bst_hits >= max(insertion_hits, binary_hits, heap_hits, hash_hits):
            matched_algorithm = "bst_locate"
        elif heap_hits > 0 and heap_hits >= max(bst_hits, hash_hits, insertion_hits, binary_hits):
            matched_algorithm = "min_heap_sift_down"
        elif hash_hits > 0 and hash_hits >= max(bst_hits, heap_hits, insertion_hits, binary_hits):
            matched_algorithm = "hash_linear_probing"
        elif insertion_hits > 0 and insertion_hits >= max(bst_hits, heap_hits, hash_hits, binary_hits):
            matched_algorithm = "insertion_sort"
        elif dup_hits > 0:
            matched_algorithm = "binary_search_first_occurrence"
        else:
            matched_algorithm = "binary_search"

    total_words = len(re.findall(r"\S+", combined))
    return ExtractedCourseSignals(
        topics=topics[:6],
        code_snippets=code_snippets[:10],
        exercise_prompts=exercise_prompts[:8],
        complexity_terms=complexity_terms[:6],
        matched_algorithm=matched_algorithm,
        slide_count=max(1, slide_count),
        total_words=total_words,
        has_algorithm_match=has_algorithm_match,
    )
