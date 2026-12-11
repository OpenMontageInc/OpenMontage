"""Darja (Algerian Arabic) enforcement for scripts and voice-over text.

Two jobs:

1. **Rewrite MSA drift.** LLMs write clean MSA when asked for "Arabic". A
   Moroccan/Algerian viewer hears a newsreader instantly, and the claim of
   "indistinguishable from real" collapses. `to_darja()` swaps the high-frequency
   MSA constructions for Darja ones from `knowledge/darja.json` and reports every
   change so the script can be reviewed, not silently mutated.

2. **Spell numbers for speech.** TTS reads "2500 دج" as digits, often English,
   often clipped. `speakable()` converts prices, counts and units into the words
   an Algerian actually says ("ألفين وخمسمية دينار").

Both functions are deterministic and unit-tested — no network, no model call.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Any

from montage_dz.settings import KNOWLEDGE_DIR

_DARJA_FILE = KNOWLEDGE_DIR / "darja.json"

ARABIC_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")


@lru_cache(maxsize=1)
def _knowledge() -> dict[str, Any]:
    return json.loads(_DARJA_FILE.read_text(encoding="utf-8"))


@dataclass
class DarjaReport:
    original: str
    text: str
    replacements: list[tuple[str, str]] = field(default_factory=list)
    msa_markers_left: list[str] = field(default_factory=list)
    score: float = 1.0

    @property
    def darja_score(self) -> float:
        """Alias so callers can read the score with the name used elsewhere."""
        return self.score

    def as_dict(self) -> dict[str, Any]:
        return {
            "replacements": [{"from": a, "to": b} for a, b in self.replacements],
            "msa_markers_left": self.msa_markers_left,
            "darja_score": round(self.score, 3),
            "text": self.text,
        }


def _apply_mapping(text: str, mapping: dict[str, str]) -> tuple[str, list[tuple[str, str]]]:
    changes: list[tuple[str, str]] = []
    # Longest keys first so "الآن فقط" wins over "الآن".
    for source in sorted(mapping, key=len, reverse=True):
        target = mapping[source]
        if source in text:
            text = text.replace(source, target)
            changes.append((source, target))
    return text, changes


def to_darja(text: str, *, keep_report: bool = False) -> str | DarjaReport:
    """Normalize an MSA-leaning script into Darja.

    Safe to run twice (idempotent for the curated mappings).
    """
    knowledge = _knowledge()
    working = (text or "").translate(ARABIC_DIGITS)

    working, msa_changes = _apply_mapping(working, knowledge.get("msa_to_darja", {}))
    working, dict_changes = _apply_mapping(working, knowledge.get("dict_map", {}))

    # Tighten double spaces introduced by swaps and normalize punctuation runs.
    working = re.sub(r"[ \t]{2,}", " ", working)
    working = re.sub(r"([،.!؟])\1{1,}", r"\1", working)
    working = re.sub(r"\s+([،.!؟])", r"\1", working).strip()

    report = DarjaReport(
        original=text,
        text=working,
        replacements=msa_changes + dict_changes,
    )
    report.msa_markers_left = find_msa_markers(working)
    report.score = darja_score(working)
    return report if keep_report else working


_MSA_MARKERS = (
    # "لهذا/لذلك/حيث/بينما" are written-MSA connectives; an Algerian narrator
    # says "علاش/خاطر/بصح" instead. Found by reading a rendered hook.
    "لهذا",
    "لذلك",
    "حيث",
    "بينما",
    "الذي",
    "التي",
    "سوف",
    "أريد",
    "أستطيع",
    "ليس",
    "كثيراً",
    "جداً",
    "أيضاً",
    "حالاً",
    "من أجل",
    "بالإضافة إلى",
    "يجب أن",
    "يمكنك",
    "عليك أن",
    "ينبغي",
    "بالإضافة",
    "قم ب",
)


def find_msa_markers(text: str) -> list[str]:
    return [marker for marker in _MSA_MARKERS if marker in (text or "")]


def darja_score(text: str) -> float:
    """0..1 — rough confidence the line reads as Darja rather than MSA."""
    if not (text or "").strip():
        return 0.0
    markers = find_msa_markers(text)
    if markers:
        # Any surviving MSAconstruction is decisive, not a mild deduction: a
        # single "ينبغي" or "سوف" tells an Algerian listener this is a newsreader.
        return round(max(0.05, 0.42 - 0.08 * len(markers)), 3)
    darja_signals = ("راه", "درك", "بزاف", "بصح", "واش", "شحال", "خاطر", "لي ", "ماشي", "كاين", "تانيت", "غير", "علاش", "كيفاش", "هاد")
    signals = sum(1 for word in darja_signals if word in text)
    words = max(len(text.split()), 1)
    boost = min(signals / max(words / 8, 1) * 0.3, 0.3)
    return round(max(0.0, min(1.0, 0.72 + boost)), 3)


# --- Speech normalization ---------------------------------------------------

_NUM = r"(\d[\d\s.,]{0,12}\d|\d)"

# Hundreds as Algerians say them, including the feminine hundreds forms that
# appear in prices ("خمسمية" not "خمسة مية").
_HUNDREDS = {
    1: "مية",
    2: "ميتين",
    3: "تلتمية",
    4: "ربعمية",
    5: "خمسمية",
    6: "ستمية",
    7: "سبعمية",
    8: "تمنية",
    9: "تسعمية",
}

def _int_to_darja_words(value: int, numbers: dict[str, str]) -> str:
    """Spell an integer the way Algerian speech does (thousands + hundreds)."""
    if value < 0:
        return "ناقص " + _int_to_darja_words(-value, numbers)
    if value == 0:
        return numbers["0"]
    if value < 20:
        return numbers.get(str(value), str(value))
    if value < 100:
        tens, rest = divmod(value, 10)
        base = numbers.get(str(tens * 10), str(tens * 10))
        return base if rest == 0 else f"{base} و{numbers.get(str(rest), rest)}"
    if value < 1000:
        hundreds, rest = divmod(value, 100)
        head = _HUNDREDS[hundreds] if 1 <= hundreds <= 9 else str(hundreds)
        return head if rest == 0 else f"{head} و{_int_to_darja_words(rest, numbers)}"
    if value < 1_000_000:
        thousands, rest = divmod(value, 1000)
        if thousands == 1:
            head = "ألف"
        elif thousands == 2:
            head = "ألفين"
        elif thousands <= 10:
            head = f"{_int_to_darja_words(thousands, numbers)} آلاف"
        else:
            head = f"{_int_to_darja_words(thousands, numbers)} ألف"
        return head if rest == 0 else f"{head} و{_int_to_darja_words(rest, numbers)}"
    millions, rest = divmod(value, 1_000_000)
    head = "مليون" if millions == 1 else f"{_int_to_darja_words(millions, numbers)} مليون"
    return head if rest == 0 else f"{head} و{_int_to_darja_words(rest, numbers)}"


def decimal_to_words(value: float, numbers: dict[str, str]) -> str:
    whole = int(value)
    frac = round(value - whole, 2)
    spoken = _int_to_darja_words(whole, numbers)
    if frac >= 0.01:
        cents = int(round(frac * 100))
        spoken += f" و{_int_to_darja_words(cents, numbers)} سنتيم"
    return spoken


def speakable(text: str) -> str:
    """Rewrite digits, currency and units into spoken Darja for TTS.

    Examples:
        "2500 دج"        -> "ألفين وخمسمية دينار"
        "12,000 DZD"     -> "اثناش ألف دينار"
        "3 أيام"         -> "ثلاثة أيام"
    """
    if not text:
        return ""
    knowledge = _knowledge()
    numbers = knowledge.get("numbers_map", {})
    pronunciation = knowledge.get("pronunciation", {})
    currencies = {k.lower(): v for k, v in pronunciation.get("currency", {}).items()}

    working = text.translate(ARABIC_DIGITS)

    # Percentages -> "بالمية"
    def _percent(match: re.Match) -> str:
        value = float(match.group(1))
        return f"{_int_to_darja_words(int(round(value)), numbers)} بالميّة"

    working = re.sub(r"(\d+(?:[.,]\d+)?)\s*%", _percent, working)

    # Currency amounts (digits + currency token)
    currency_pattern = re.compile(
        r"(\d[\d\s.,]*\d|\d)\s*(دج|دينار جزائري|دينار|DZD|DA|da|DA\b)",
        re.UNICODE,
    )

    def _currency(match: re.Match) -> str:
        raw = match.group(1).replace(" ", "").replace(",", "")
        token = (match.group(2) or "").strip().lower()
        try:
            value = float(raw)
        except ValueError:
            return match.group(0)
        word = currencies.get(token, "دينار")
        return f"{decimal_to_words(value, numbers)} {word}"

    working = currency_pattern.sub(_currency, working)

    # Plain grouped numbers (1 200 / 12,000) — keep as words too, they are
    # almost always prices or counts in these scripts.
    def _grouped(match: re.Match) -> str:
        raw = match.group(0).replace(" ", "").replace(",", "").replace(".", "")
        try:
            value = int(raw)
        except ValueError:
            return match.group(0)
        return _int_to_darja_words(value, numbers)

    working = re.sub(r"\b\d{1,3}(?:[ ,]\d{3})+\b", _grouped, working)

    # Bare integers, but never inside words tagged like model numbers.
    def _bare(match: re.Match) -> str:
        value = int(match.group(0))
        if value > 10_000_000:
            return match.group(0)
        return _int_to_darja_words(value, numbers)

    working = re.sub(r"(?<![\w])\d{1,7}(?![\w])", _bare, working)

    # Units in French/English that Darja speakers say in Arabic
    unit_map = {
        "kg": "كيلو",
        "g": "غرام",
        "ml": "ميليليتر",
        "L": "لتر",
        "cm": "سنتيمتر",
        "mm": "ميليمتر",
    }
    for unit, word in unit_map.items():
        working = re.sub(rf"(\d|[\u0600-\u06FF])\s*{unit}\b", rf"\1 {word}", working)

    return re.sub(r"[ \t]{2,}", " ", working).strip()


def lint_script(lines: list[str]) -> dict[str, Any]:
    """Aggregate Darja quality for a full script (used by the planner + QA)."""
    reports = [to_darja(line, keep_report=True) for line in lines]
    assert all(isinstance(r, DarjaReport) for r in reports)
    typed = [r for r in reports if isinstance(r, DarjaReport)]
    failing = [
        {"line": r.original, "markers": r.msa_markers_left}
        for r in typed
        if r.msa_markers_left
    ]
    # Markers in the *input* matter even when the lexicon rewrites them: the
    # narrator reads the rewritten line but captions and headlines render the
    # plan text verbatim, so an auto-fixed script would show MSA on screen while
    # the voice says Darja. The plan, not the rewrite, is what ships.
    rewritten = [
        {"line": r.original, "markers": find_msa_markers(r.original)}
        for r in typed
        if find_msa_markers(r.original)
    ]
    avg = sum(r.score for r in typed) / max(len(typed), 1)
    if rewritten:
        avg = min(avg, 0.42)
    return {
        "darja_score": round(avg, 3),
        "msa_lines": failing,
        "rewritten_msa_lines": rewritten,
        "replacements": sum(len(r.replacements) for r in typed),
    }
