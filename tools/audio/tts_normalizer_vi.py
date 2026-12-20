"""Vietnamese text normalizer for TTS (OmniVoice / VoiceStudio).

Expands numbers, percentages, currency shorthands, measurement units, and
common abbreviations into speakable Vietnamese words before synthesis.
"""

from __future__ import annotations

import re

_DIGITS = (
    "không",
    "một",
    "hai",
    "ba",
    "bốn",
    "năm",
    "sáu",
    "bảy",
    "tám",
    "chín",
)

_UNIT_MAP: dict[str, str] = {
    "kg": "ki lô gam",
    "g": "gam",
    "mg": "mi li gam",
    "ml": "mi li lít",
    "l": "lít",
    "km": "ki lô mét",
    "cm": "xăng ti mét",
    "mm": "mi li mét",
    "m": "mét",
    "ph": "phút",
    "p": "phút",
    "s": "giây",
    "h": "giờ",
}

_SCALE_SHORTHAND: dict[str, str] = {
    "k": "nghìn",
    "tr": "triệu",
    "m": "triệu",
    "b": "tỷ",
    "ty": "tỷ",
    "tỷ": "tỷ",
}


def _read_three_digits(num: int, full_hundreds: bool = False) -> str:
    """Read an integer 0..999 in Vietnamese."""
    hundreds = num // 100
    tens = (num % 100) // 10
    ones = num % 10
    parts: list[str] = []

    if hundreds > 0 or full_hundreds:
        parts.append(f"{_DIGITS[hundreds]} trăm")
        if tens == 0 and ones > 0:
            parts.append("linh")

    if tens > 1:
        parts.append(f"{_DIGITS[tens]} mươi")
        if ones == 1:
            parts.append("mốt")
        elif ones == 4:
            parts.append("tư")
        elif ones == 5:
            parts.append("lăm")
        elif ones > 0:
            parts.append(_DIGITS[ones])
    elif tens == 1:
        parts.append("mười")
        if ones == 5:
            parts.append("lăm")
        elif ones > 0:
            parts.append(_DIGITS[ones])
    elif ones > 0:
        parts.append(_DIGITS[ones])

    return " ".join(parts)


def int_to_vietnamese(n: int) -> str:
    """Convert a non-negative or negative integer into Vietnamese words."""
    if n == 0:
        return "không"
    if n < 0:
        return f"âm {int_to_vietnamese(-n)}"

    scales = ["", "nghìn", "triệu", "tỷ", "nghìn tỷ", "triệu tỷ"]
    groups: list[int] = []
    remaining = n
    while remaining > 0:
        groups.append(remaining % 1000)
        remaining //= 1000

    parts: list[str] = []
    for idx in range(len(groups) - 1, -1, -1):
        val = groups[idx]
        if val == 0:
            continue
        full_hundreds = idx < len(groups) - 1
        chunk = _read_three_digits(val, full_hundreds=full_hundreds)
        scale = scales[idx] if idx < len(scales) else ""
        parts.append(f"{chunk} {scale}".strip())

    return " ".join(parts).strip()


def _number_str_to_vietnamese(raw: str) -> str:
    """Convert an integer or decimal string (e.g. '12.5' or '12,5') to Vietnamese."""
    cleaned = raw.replace(",", ".")
    if "." in cleaned:
        whole_str, frac_str = cleaned.split(".", 1)
        whole = int(whole_str) if whole_str else 0
        frac_words = " ".join(_DIGITS[int(ch)] for ch in frac_str if ch.isdigit())
        return f"{int_to_vietnamese(whole)} phẩy {frac_words}".strip()
    return int_to_vietnamese(int(cleaned))


def normalize_for_tts(text: str) -> str:
    """Normalize Vietnamese text for TTS synthesis.

    Expands percentages, currency amounts, shorthand scales (`100k`, `2tr`),
    measurement units (`250g`, `15ml`), standalone numbers, and common
    abbreviations into speakable Vietnamese.
    """
    if not text:
        return ""

    out = text

    # Common abbreviations
    out = re.sub(r"\bTP\.?\s*HCM\b", "Thành phố Hồ Chí Minh", out, flags=re.IGNORECASE)

    # Dollar prefix: $50 or $12.5
    out = re.sub(
        r"\$\s*(\d+(?:[.,]\d+)?)",
        lambda m: f"{_number_str_to_vietnamese(m.group(1))} đô la",
        out,
    )

    # Percentages: 50%, 12.5%
    out = re.sub(
        r"(\d+(?:[.,]\d+)?)\s*%",
        lambda m: f"{_number_str_to_vietnamese(m.group(1))} phần trăm",
        out,
    )

    # Number + scale shorthand (+ optional currency): 100k VND, 50tr, 2tr5 -> handle 100k/50tr
    out = re.sub(
        r"(\d+(?:[.,]\d+)?)\s*(k|tr|tỷ|ty)\b(?:\s*(?:VND|VNĐ|đồng|đ)\b)?",
        lambda m: (
            f"{_number_str_to_vietnamese(m.group(1))} "
            f"{_SCALE_SHORTHAND[m.group(2).lower()]}"
            + (" đồng" if re.search(r"(?:VND|VNĐ|đồng|đ)\s*$", m.group(0), re.IGNORECASE) else "")
        ),
        out,
        flags=re.IGNORECASE,
    )

    # Number + currency suffix: 100000 VND, 500đ, 50 USD
    out = re.sub(
        r"(\d+(?:[.,]\d+)?)\s*(?:VND|VNĐ|đ)\b",
        lambda m: f"{_number_str_to_vietnamese(m.group(1))} đồng",
        out,
        flags=re.IGNORECASE,
    )
    out = re.sub(
        r"(\d+(?:[.,]\d+)?)\s*USD\b",
        lambda m: f"{_number_str_to_vietnamese(m.group(1))} đô la Mỹ",
        out,
        flags=re.IGNORECASE,
    )

    # Number + measurement/time unit: 250g, 15ml, 2kg, 30s
    unit_pattern = "|".join(sorted(_UNIT_MAP.keys(), key=len, reverse=True))
    out = re.sub(
        rf"(\d+(?:[.,]\d+)?)\s*({unit_pattern})\b",
        lambda m: f"{_number_str_to_vietnamese(m.group(1))} {_UNIT_MAP[m.group(2).lower()]}",
        out,
        flags=re.IGNORECASE,
    )

    # Standalone currency tokens
    out = re.sub(r"\b(?:VND|VNĐ)\b", "đồng", out, flags=re.IGNORECASE)
    out = re.sub(r"\bUSD\b", "đô la Mỹ", out, flags=re.IGNORECASE)

    # Remaining standalone numbers
    out = re.sub(
        r"\b\d+(?:[.,]\d+)?\b",
        lambda m: _number_str_to_vietnamese(m.group(0)),
        out,
    )

    # Collapse repeated whitespace
    out = re.sub(r"\s+", " ", out).strip()
    return out
