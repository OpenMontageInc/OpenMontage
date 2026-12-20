"""Vietnamese and English YouTube title & thumbnail pairing scorer.

Scores candidate titles deterministically for length thresholds (mobile 40,
desktop 60, hard 100), ALL-CAPS shouting (ignoring 2-char acronyms like AI/3D),
vague filler, numeric specificity, keyword front-loading, open questions, and
title/thumbnail_text complementarity. Zero cloud calls.
"""

from __future__ import annotations

import re
import time
import unicodedata
from typing import Any

from tools.base_tool import (
    BaseTool,
    Determinism,
    ExecutionMode,
    ResourceProfile,
    RetryPolicy,
    ToolResult,
    ToolRuntime,
    ToolStability,
    ToolTier,
)

HARD_LIMIT = 100
DESKTOP_LIMIT = 60
MOBILE_LIMIT = 40

_VI_DIACRITIC_RE = re.compile(
    r"[àáảãạăằắẳẵặâầấẩẫậèéẻẽẹêềếểễệìíỉĩịòóỏõọôồốổỗộơờớởỡợùúủũụưừứửữựỳýỷỹỵđ]",
    re.IGNORECASE,
)

_STOPWORDS_VI = frozenset(
    {
        "ai",
        "anh",
        "bạn",
        "bị",
        "bởi",
        "các",
        "cái",
        "cho",
        "chỉ",
        "chúng",
        "có",
        "con",
        "của",
        "cùng",
        "cũng",
        "đã",
        "đang",
        "đây",
        "để",
        "điều",
        "đó",
        "được",
        "dưới",
        "em",
        "gì",
        "hãy",
        "hơn",
        "khi",
        "không",
        "là",
        "làm",
        "lắm",
        "lên",
        "mà",
        "mình",
        "một",
        "nào",
        "này",
        "nên",
        "ngay",
        "người",
        "nha",
        "nhé",
        "nhất",
        "như",
        "những",
        "nữa",
        "ơi",
        "quá",
        "ra",
        "rất",
        "sao",
        "sẽ",
        "tại",
        "thì",
        "tôi",
        "trên",
        "trong",
        "từ",
        "và",
        "vào",
        "về",
        "vì",
        "với",
        "xem",
        "xuống",
    }
)

_STOPWORDS_EN = frozenset(
    {
        "a",
        "about",
        "after",
        "an",
        "and",
        "are",
        "as",
        "at",
        "be",
        "been",
        "before",
        "being",
        "between",
        "but",
        "by",
        "can",
        "could",
        "did",
        "do",
        "does",
        "during",
        "for",
        "from",
        "had",
        "has",
        "have",
        "he",
        "how",
        "i",
        "if",
        "in",
        "into",
        "is",
        "it",
        "its",
        "just",
        "like",
        "may",
        "me",
        "might",
        "my",
        "no",
        "not",
        "of",
        "on",
        "or",
        "our",
        "out",
        "over",
        "she",
        "should",
        "so",
        "some",
        "than",
        "that",
        "the",
        "them",
        "these",
        "they",
        "this",
        "those",
        "through",
        "to",
        "too",
        "under",
        "very",
        "was",
        "we",
        "were",
        "what",
        "when",
        "where",
        "which",
        "who",
        "why",
        "will",
        "with",
        "without",
        "would",
        "you",
        "your",
    }
)

_ALL_STOPWORDS = _STOPWORDS_VI | _STOPWORDS_EN

_VAGUE_PHRASES = (
    "bạn sẽ không tin",
    "không thể tin được",
    "không thể tin",
    "những điều thú vị",
    "những điều tuyệt vời",
    "điều thú vị",
    "một số điều",
    "video này",
    "xem ngay kẻo lỡ",
    "cực sốc",
    "chấn động",
    "quá đỉnh",
    "ai cũng nên biết",
    "you won't believe",
    "mind blowing",
    "this video",
    "things you",
    "check this out",
    "must watch",
    "best ever",
)


def _strip_edge_punct(token: str) -> str:
    return token.strip(".,!?;:\"'()[]{}“”‘’…-–—")


def _tokenize_words(text: str) -> list[str]:
    words: list[str] = []
    for raw in text.split():
        cleaned = _strip_edge_punct(raw)
        if cleaned and any(ch.isalnum() for ch in cleaned):
            words.append(cleaned)
    return words


def _resolve_language(text: str, language: str) -> str:
    if language in ("vi", "en"):
        return language
    if _VI_DIACRITIC_RE.search(text):
        return "vi"
    return "en"


def _find_vague_match(text_lower: str) -> str | None:
    for phrase in sorted(_VAGUE_PHRASES, key=len, reverse=True):
        pattern = r"(?<!\w)" + re.escape(phrase) + r"(?!\w)"
        if re.search(pattern, text_lower):
            return phrase
    return None


def score_title(
    title: str,
    thumbnail_text: str | None = None,
    language: str = "auto",
) -> dict[str, Any]:
    """Score a YouTube/Shorts title and optional thumbnail overlay text."""
    normalized = unicodedata.normalize("NFC", title or "").strip()
    _ = _resolve_language(normalized, language)
    char_count = len(normalized)
    mobile_preview = normalized[:MOBILE_LIMIT]

    issues: list[str] = []
    warnings: list[str] = []
    good: list[str] = []

    words = _tokenize_words(normalized)

    if not normalized:
        issues.append("empty: Title is empty.")
    else:
        if char_count > HARD_LIMIT:
            issues.append(
                f"too-long: {char_count} chars exceeds YouTube's {HARD_LIMIT}-char hard limit."
            )
        elif char_count > DESKTOP_LIMIT:
            warnings.append(
                f"desktop-truncation: {char_count} chars exceeds {DESKTOP_LIMIT}-char desktop preview."
            )
        else:
            good.append(
                f"length-ok: {char_count} chars fits desktop (<= {DESKTOP_LIMIT}) cleanly."
            )

        caps_words = [
            w
            for w in words
            if len(w) > 2
            and any(ch.isalpha() for ch in w)
            and w == w.upper()
            and w != w.lower()
        ]
        if len(caps_words) > 2:
            issues.append(
                f"shouting: {len(caps_words)} ALL-CAPS words (> 2 chars) reduce readability."
            )

        vague_hit = _find_vague_match(normalized.lower())
        if vague_hit is not None:
            issues.append(f"vague: Contains vague filler phrase {vague_hit!r}.")

        if re.search(r"\d", normalized):
            good.append("has-number: Concrete number strengthens specificity.")
        else:
            warnings.append(
                "no-number: Consider adding a concrete number, step count, or timeframe."
            )

        lead = [w.lower() for w in words[:3]]
        if len(lead) >= 3 and all(w in _ALL_STOPWORDS for w in lead):
            issues.append(
                "front-load: First 3 words are all stopwords; front-load the core keyword."
            )
        elif lead:
            good.append("front-loaded: Core keyword appears within the first 3 words.")

        if "?" in normalized:
            good.append("open-question: Question mark creates a curiosity loop.")

    if thumbnail_text is not None:
        thumb_norm = unicodedata.normalize("NFC", thumbnail_text).strip()
        if thumb_norm:
            thumb_words = _tokenize_words(thumb_norm)
            if len(thumb_words) > 3:
                issues.append(
                    f"thumb-length: Thumbnail text has {len(thumb_words)} words (max 3)."
                )
            title_content = {
                w.lower() for w in words if w.lower() not in _ALL_STOPWORDS
            }
            thumb_content = {
                w.lower() for w in thumb_words if w.lower() not in _ALL_STOPWORDS
            }
            shared = sorted(title_content & thumb_content)
            if len(shared) == 1:
                warnings.append(
                    f"duplicate-soft: 1 shared content word with thumbnail ({shared[0]!r})."
                )
            elif len(shared) >= 2:
                issues.append(
                    f"duplicate: {len(shared)} shared content words with thumbnail ({', '.join(shared)})."
                )
            elif len(thumb_words) <= 3:
                good.append(
                    "thumb-complement: Thumbnail text complements title without repeating keywords."
                )

    score = max(0, min(100, 100 - 14 * len(issues) + 4 * len(good)))
    return {
        "score": score,
        "char_count": char_count,
        "mobile_preview": mobile_preview,
        "issues": issues,
        "warnings": warnings,
        "good": good,
    }


class TitleScorer(BaseTool):
    name = "title_scorer"
    version = "0.1.0"
    tier = ToolTier.ANALYZE
    capability = "analysis"
    provider = "local"
    stability = ToolStability.PRODUCTION
    execution_mode = ExecutionMode.SYNC
    determinism = Determinism.DETERMINISTIC
    runtime = ToolRuntime.LOCAL

    dependencies = []
    agent_skills = []

    capabilities = ["score_title", "batch_score_titles", "thumbnail_title_pairing"]
    best_for = [
        "scoring Vietnamese and English YouTube/Shorts titles before publish approval",
        "checking title + thumbnail_text overlap without penalizing single keyword echoes",
    ]
    not_good_for = ["scoring 3-5 second spoken hooks (use hook_scorer)"]

    input_schema = {
        "type": "object",
        "properties": {
            "title": {
                "type": "string",
                "description": "Single candidate title to score",
            },
            "titles": {
                "type": "array",
                "items": {"type": "string"},
                "description": "List of candidate titles to score in batch",
            },
            "thumbnail_text": {
                "type": "string",
                "description": "Optional <=3-word thumbnail overlay text to pair-check",
            },
            "language": {
                "type": "string",
                "enum": ["auto", "vi", "en"],
                "default": "auto",
                "description": "Language hint (auto, vi, or en)",
            },
        },
    }

    output_schema = {
        "type": "object",
        "description": "Title score, character count, 40-char mobile preview, issues, warnings, and good signals",
    }

    resource_profile = ResourceProfile(
        cpu_cores=1, ram_mb=64, vram_mb=0, disk_mb=0, network_required=False
    )
    retry_policy = RetryPolicy(max_retries=0, retryable_errors=[])
    idempotency_key_fields = ["title", "titles", "thumbnail_text", "language"]
    side_effects = []

    def execute(self, inputs: dict[str, Any]) -> ToolResult:
        started = time.monotonic()
        language = str(inputs.get("language") or "auto")
        if language not in ("auto", "vi", "en"):
            return ToolResult(
                success=False,
                error=f"Invalid language {language!r}; expected 'auto', 'vi', or 'en'",
            )

        thumb_raw = inputs.get("thumbnail_text")
        thumbnail_text = str(thumb_raw) if thumb_raw is not None else None

        titles = inputs.get("titles")
        if isinstance(titles, list):
            results = [
                score_title(str(t), thumbnail_text=thumbnail_text, language=language)
                for t in titles
            ]
            return ToolResult(
                success=True,
                data={"results": results, "count": len(results)},
                cost_usd=0.0,
                duration_seconds=round(time.monotonic() - started, 4),
            )

        if "title" not in inputs or inputs.get("title") is None:
            return ToolResult(
                success=False,
                error="Missing required input: provide 'title' (str) or 'titles' (list[str])",
            )

        result = score_title(
            str(inputs["title"]),
            thumbnail_text=thumbnail_text,
            language=language,
        )
        return ToolResult(
            success=True,
            data=result,
            cost_usd=0.0,
            duration_seconds=round(time.monotonic() - started, 4),
        )
