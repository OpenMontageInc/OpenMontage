"""Vietnamese and English Shorts hook scorer.

Scores a 3-5 second Shorts opening hook across five deterministic axes:
specificity, address, stakes, curiosity, and brevity (space-separated
syllables for Vietnamese; words for English). Zero cloud calls.
"""

from __future__ import annotations

import functools
import json
import re
import time
import unicodedata
from pathlib import Path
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

FORMULAS_PATH = Path(__file__).resolve().parent / "hook_formulas.json"

_VI_DIACRITIC_RE = re.compile(
    r"[àáảãạăằắẳẵặâầấẩẫậèéẻẽẹêềếểễệìíỉĩịòóỏõọôồốổỗộơờớởỡợùúủũụưừứửữựỳýỷỹỵđ]",
    re.IGNORECASE,
)

_NUMBER_CUE_RE = re.compile(
    r"(?<!\w)\d+(?:[.,]\d+)?(?:\s*(?:"
    r"%|phần trăm|triệu|tỷ|tỉ|ngàn|nghìn|trăm|k|đồng|đ|vnd|usd|"
    r"g|kg|ml|l|lít|"
    r"seconds?|secs?|minutes?|mins?|hours?|hrs?|days?|weeks?|months?|years?|"
    r"giây|phút|giờ|tiếng|ngày|tuần|tháng|năm|tuổi|lần|bước|dấu hiệu|"
    r"công thức|nguyên liệu|người"
    r"))?(?!\w)|(?:\$|€|₫)\s*\d+(?:[.,]\d+)?",
    re.IGNORECASE,
)

_ACRONYM_RE = re.compile(r"\b(?:AI|CEO|KPI|ROI|USB|IT|CV|HR|QA|TTS|API|VIP)\b")

_CONCRETE_ENTITIES = (
    "ngân hàng",
    "thẻ ngân hàng",
    "hợp đồng",
    "phòng trọ",
    "văn phòng",
    "công ty",
    "sếp",
    "laptop",
    "iphone",
    "chatgpt",
    "trứng",
    "chảo",
    "phở bò",
    "phở",
    "nước dùng",
    "thịt ba rọi",
    "thịt nướng",
    "thịt",
    "gia vị",
    "bánh flan",
    "rau muống",
    "tỏi",
    "bún bò",
    "cá lóc",
    "bữa cơm",
    "bank",
    "contract",
    "boss",
    "kitchen",
    "egg",
    "pan",
    "dollars",
)

_VAGUE_FILLERS = (
    "hôm nay mình sẽ",
    "hôm nay tôi sẽ",
    "hôm nay chúng ta",
    "mọi người ơi",
    "chia sẻ với mọi người",
    "các bạn biết không",
    "có thể bạn chưa biết",
    "một số điều",
    "một vài mẹo",
    "những điều thú vị",
    "trong video này",
    "hãy cùng xem",
    "cuộc sống hàng ngày",
    "today i will",
    "in this video",
    "let's talk about",
    "a few tips",
    "some interesting things",
    "did you know",
)

_WEAK_HEDGES = (
    "có lẽ",
    "hình như",
    "có thể",
    "đại khái",
    "kiểu như",
    "chắc là",
    "dường như",
    "tương đối",
    "hơi",
    "maybe",
    "perhaps",
    "probably",
    "kind of",
    "sort of",
    "somewhat",
    "might",
)

_DIRECT_ADDRESS_CUES = (
    "người việt",
    "anh em",
    "các bạn",
    "chị em",
    "cô bác",
    "nhà mình",
    "ai đang",
    "bạn",
    "mình",
    "anyone who",
    "you're",
    "yours",
    "your",
    "you",
)

_STAKES_CUES = (
    "mất trắng",
    "mất việc",
    "tuyệt đối đừng",
    "đừng bao giờ",
    "đừng tin",
    "sai lầm",
    "nguy hiểm",
    "phí tiền",
    "thất bại",
    "vỡ nợ",
    "bị lừa",
    "trả giá",
    "hối hận",
    "cảnh báo",
    "thâm đen",
    "mất",
    "hỏng",
    "cháy",
    "khét",
    "đừng",
    "tốn",
    "oan",
    "sốc",
    "dangerous",
    "mistake",
    "warning",
    "danger",
    "regret",
    "costly",
    "waste",
    "never",
    "ruin",
    "lose",
    "lost",
    "fail",
    "scam",
)

_CURIOSITY_CUES = (
    "chưa ai nói",
    "ít ai biết",
    "không ngờ",
    "bất ngờ",
    "bí mật",
    "bí quyết",
    "tại sao",
    "vì sao",
    "sự thật",
    "lật tẩy",
    "điều gì",
    "cái kết",
    "hóa ra",
    "dấu hiệu",
    "nobody tells",
    "what happens",
    "unexpected",
    "secret",
    "hidden",
    "truth",
    "why",
)

_SELF_ANSWER_CUES = (
    "vì thế nên",
    "bởi vì",
    "do đó",
    "the reason is",
    "that's why",
    "because",
)

_AXIS_ORDER = ("specificity", "address", "stakes", "curiosity", "brevity")


@functools.lru_cache(maxsize=1)
def load_hook_formulas() -> list[dict[str, Any]]:
    """Load the 21 bilingual hook formulas from hook_formulas.json."""
    raw = json.loads(FORMULAS_PATH.read_text(encoding="utf-8"))
    return list(raw.get("formulas", []))


def _clamp(value: int, low: int = 0, high: int = 100) -> int:
    return max(low, min(high, value))


def _resolve_language(text: str, language: str) -> str:
    if language in ("vi", "en"):
        return language
    if _VI_DIACRITIC_RE.search(text):
        return "vi"
    return "en"


def _tokenize_units(text: str) -> list[str]:
    return [tok for tok in text.split() if any(ch.isalnum() for ch in tok)]


def _strip_edge_punct(token: str) -> str:
    return token.strip(".,!?;:\"'()[]{}“”‘’…-–—")


def _contains_phrase(text_lower: str, phrase: str) -> bool:
    if " " in phrase:
        pattern = r"(?<!\w)" + re.escape(phrase) + r"(?!\w)"
        return re.search(pattern, text_lower) is not None
    pattern = r"(?<!\w)" + re.escape(phrase) + r"(?!\w)"
    return re.search(pattern, text_lower) is not None


def _count_non_overlapping_cues(text_lower: str, cues: tuple[str, ...]) -> list[str]:
    """Match cues longest-first without overlapping character spans."""
    matched: list[str] = []
    occupied: list[tuple[int, int]] = []
    for cue in sorted(cues, key=len, reverse=True):
        pattern = re.compile(r"(?<!\w)" + re.escape(cue) + r"(?!\w)")
        for m in pattern.finditer(text_lower):
            span = (m.start(), m.end())
            if any(not (span[1] <= s or span[0] >= e) for s, e in occupied):
                continue
            occupied.append(span)
            matched.append(cue)
            break
    return matched


def _find_first_address_position(units: list[str]) -> int | None:
    """Return the 0-based unit index of the earliest direct address cue, or None."""
    clean_units = [_strip_edge_punct(u).lower() for u in units]
    earliest: int | None = None
    for idx in range(len(clean_units)):
        for cue in _DIRECT_ADDRESS_CUES:
            cue_parts = cue.split()
            n = len(cue_parts)
            if idx + n <= len(clean_units) and clean_units[idx : idx + n] == cue_parts:
                if earliest is None or idx < earliest:
                    earliest = idx
    return earliest


def _count_proper_nouns_and_entities(units: list[str], text_lower: str) -> int:
    count = 0
    seen: set[str] = set()
    for idx, raw_tok in enumerate(units):
        tok = _strip_edge_punct(raw_tok)
        if not tok:
            continue
        if _ACRONYM_RE.fullmatch(tok):
            key = tok.lower()
            if key not in seen:
                seen.add(key)
                count += 1
            continue
        # Non-initial capitalized word indicates proper noun / brand / place
        if idx > 0 and tok[0].isupper() and any(ch.isalpha() for ch in tok):
            key = tok.lower()
            if key not in seen:
                seen.add(key)
                count += 1

    for entity in _count_non_overlapping_cues(text_lower, _CONCRETE_ENTITIES):
        if entity not in seen:
            seen.add(entity)
            count += 1
    return count


def _score_brevity(unit_count: int, lang: str) -> int:
    low, high = (10, 28) if lang == "vi" else (9, 24)
    if low <= unit_count <= high:
        return 100
    if unit_count < low:
        return max(30, 100 - 11 * (low - unit_count))
    return max(10, 100 - 7 * (unit_count - high))


def _match_formulas(text_lower: str) -> list[dict[str, str]]:
    matches: list[dict[str, str]] = []
    for entry in load_hook_formulas():
        signals = entry.get("signals", [])
        if any(
            (sig in text_lower if sig == "%" else _contains_phrase(text_lower, sig.lower()))
            for sig in signals
        ):
            matches.append(
                {
                    "id": str(entry["id"]),
                    "name": str(entry["name"]),
                    "category": str(entry["category"]),
                }
            )
    return matches[:5]


def _build_suggestions(axes: dict[str, int], lang: str, unit_count: int) -> list[str]:
    suggestions: list[str] = []
    if lang == "vi":
        if axes["specificity"] < 65:
            suggestions.append("Thêm con số, thời gian, tỷ lệ % hoặc tên đối tượng cụ thể.")
        if axes["address"] < 65:
            suggestions.append("Đưa từ xưng hô trực tiếp (bạn, anh em, người Việt) vào 6 âm tiết đầu.")
        if axes["stakes"] < 65:
            suggestions.append("Nhấn mạnh rủi ro, sai lầm hoặc tổn thất cụ thể để tăng sức nặng.")
        if axes["curiosity"] < 65:
            suggestions.append("Mở khoảng trống tò mò hoặc kết bằng câu hỏi mở, tránh tự giải thích ngay.")
        if axes["brevity"] < 100:
            if unit_count < 10:
                suggestions.append("Kéo dài hook lên tối thiểu 10–28 âm tiết để đủ ngữ cảnh.")
            else:
                suggestions.append("Rút gọn hook về 10–28 âm tiết (3–5 giây đọc).")
    else:
        if axes["specificity"] < 65:
            suggestions.append("Add concrete numbers, timeframes, percentages, or named entities.")
        if axes["address"] < 65:
            suggestions.append("Address the viewer directly ('you'/'your') within the first 6 words.")
        if axes["stakes"] < 65:
            suggestions.append("Raise clear stakes, loss, or mistake risk tied to a concrete number.")
        if axes["curiosity"] < 65:
            suggestions.append("Open a curiosity gap or end with a question without self-answering.")
        if axes["brevity"] < 100:
            if unit_count < 9:
                suggestions.append("Expand hook into the 9–24 word sweet spot.")
            else:
                suggestions.append("Tighten hook to 9–24 words (3–5 seconds spoken).")
    return suggestions


def score_hook(hook: str, language: str = "auto") -> dict[str, Any]:
    """Score a Shorts opening hook deterministically using Spec §5.3.C."""
    normalized = unicodedata.normalize("NFC", hook or "").strip()
    lang = _resolve_language(normalized, language)
    units = _tokenize_units(normalized)
    unit_count = len(units)
    unit_type = "syllables" if lang == "vi" else "words"
    text_lower = normalized.lower()

    # 1. SPECIFICITY
    num_matches = _NUMBER_CUE_RE.findall(normalized)
    num_cues = len(num_matches)
    entity_cues = _count_proper_nouns_and_entities(units, text_lower)
    filler_hits = len(_count_non_overlapping_cues(text_lower, _VAGUE_FILLERS))
    hedge_hits = len(_count_non_overlapping_cues(text_lower, _WEAK_HEDGES))
    specificity = _clamp(
        34
        + min(44, 22 * num_cues)
        + min(18, 6 * entity_cues)
        - 16 * filler_hits
        - 5 * hedge_hits
    )

    # 2. ADDRESS
    addr_pos = _find_first_address_position(units)
    address_val = 26
    if addr_pos is not None:
        address_val += 20
        if addr_pos < 6:
            address_val += 30
    address = _clamp(address_val)

    # 3. STAKES
    stakes_hits = _count_non_overlapping_cues(text_lower, _STAKES_CUES)
    stakes_val = 22 + min(52, 26 * len(stakes_hits))
    if stakes_hits and num_cues > 0:
        stakes_val += 14
    stakes = _clamp(stakes_val)

    # 4. CURIOSITY
    curiosity_hits = _count_non_overlapping_cues(text_lower, _CURIOSITY_CUES)
    self_answer_hits = _count_non_overlapping_cues(text_lower, _SELF_ANSWER_CUES)
    curiosity_val = 24 + min(34, 17 * len(curiosity_hits))
    if unit_count > 0 and normalized.endswith("?"):
        curiosity_val += 18
    if self_answer_hits:
        curiosity_val -= 18
    curiosity = _clamp(curiosity_val)

    # 5. BREVITY
    brevity = _clamp(_score_brevity(unit_count, lang))

    axes = {
        "specificity": specificity,
        "address": address,
        "stakes": stakes,
        "curiosity": curiosity,
        "brevity": brevity,
    }
    axis_vals = [axes[k] for k in _AXIS_ORDER]
    score = round(0.6 * (sum(axis_vals) / len(axis_vals)) + 0.4 * min(axis_vals))
    verdict = "STRONG" if score >= 72 else ("WORKABLE" if score >= 55 else "WEAK")
    weakest_axis = min(_AXIS_ORDER, key=lambda k: axes[k])

    return {
        "score": score,
        "verdict": verdict,
        "weakest_axis": weakest_axis,
        "axes": axes,
        "unit_count": unit_count,
        "unit_type": unit_type,
        "language": lang,
        "matched_formulas": _match_formulas(text_lower),
        "suggestions": _build_suggestions(axes, lang, unit_count),
    }


class HookScorer(BaseTool):
    name = "hook_scorer"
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

    capabilities = ["score_hook", "batch_score_hooks", "match_hook_formulas"]
    best_for = [
        "scoring Vietnamese and English Shorts opening hooks",
        "ranking candidate hooks before user hook-gate approval",
    ]
    not_good_for = [
        "scoring video titles (use title_scorer)",
        "evaluating visual quality of video frames",
    ]

    input_schema = {
        "type": "object",
        "properties": {
            "hook": {
                "type": "string",
                "description": "Single hook text to score",
            },
            "hooks": {
                "type": "array",
                "items": {"type": "string"},
                "description": "List of hook texts to score in batch",
            },
            "language": {
                "type": "string",
                "enum": ["auto", "vi", "en"],
                "default": "auto",
                "description": "Language mode: auto, vi (syllables), or en (words)",
            },
        },
    }

    output_schema = {
        "type": "object",
        "description": "Hook score breakdown, verdict, weakest axis, matched formulas, and suggestions",
    }

    resource_profile = ResourceProfile(
        cpu_cores=1, ram_mb=64, vram_mb=0, disk_mb=0, network_required=False
    )
    retry_policy = RetryPolicy(max_retries=0, retryable_errors=[])
    idempotency_key_fields = ["hook", "hooks", "language"]
    side_effects = []

    def execute(self, inputs: dict[str, Any]) -> ToolResult:
        started = time.monotonic()
        language = str(inputs.get("language") or "auto")
        if language not in ("auto", "vi", "en"):
            return ToolResult(
                success=False,
                error=f"Invalid language {language!r}; expected 'auto', 'vi', or 'en'",
            )

        hooks = inputs.get("hooks")
        if isinstance(hooks, list):
            results = [score_hook(str(h), language=language) for h in hooks]
            return ToolResult(
                success=True,
                data={"results": results, "count": len(results)},
                cost_usd=0.0,
                duration_seconds=round(time.monotonic() - started, 4),
            )

        if "hook" not in inputs or inputs.get("hook") is None:
            return ToolResult(
                success=False,
                error="Missing required input: provide 'hook' (str) or 'hooks' (list[str])",
            )

        result = score_hook(str(inputs["hook"]), language=language)
        return ToolResult(
            success=True,
            data=result,
            cost_usd=0.0,
            duration_seconds=round(time.monotonic() - started, 4),
        )
