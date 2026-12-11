"""Brand kit: the persistent identity every video must match.

One file — `montage_dz_data/brand_kit/brand.json` — holds the seller's name,
the CTA, the price phrasing habits, the palette, and the hard claims the
studio must never make. The creative planner reads it on every job so thirty
videos made on thirty different days still feel like one brand.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Optional

from PIL import Image

from montage_dz.settings import BRAND_KIT_DIR, ensure_dirs

DEFAULT_BRAND_FILE = "brand.json"

# A palette that reads well on a phone at night: deep charcoal base, a hot
# accent for urgency, a warm secondary for price, and a clean paper tone.
DEFAULT_PALETTE = {
    "ink": "#0B0D12",
    "surface": "#151922",
    "paper": "#F7F4EE",
    "accent": "#FF3B30",
    "gold": "#FFC400",
    "mint": "#23D18B",
}


@dataclass
class BrandKit:
    brand_name: str = "ماركة المنتوج"
    tagline: str = "جودة تستاهل"
    # Where the order goes. Rendered as the closing CTA line.
    cta: str = "اطلب درك قبل ما يخلص الستوك"
    contact: str = "رقم الهاتف في الوصف"
    currency: str = "دج"
    delivery_note: str = "التوصيل لكل الولايات، والدفع عند الاستلام"
    guarantee_note: str = "ضمان الاستبدال إذا وصل مكسور"
    palette: dict[str, str] = field(default_factory=lambda: dict(DEFAULT_PALETTE))
    logo_path: Optional[str] = None
    # Claims the studio must never make (unproven medical/legal promises).
    forbidden_claims: list[str] = field(
        default_factory=lambda: [
            "يشفي",
            "يعالج مرض",
            "مضمون 100%",
            "النتيجة فوراً",
            "أرخص سعر في الجزائر",
        ]
    )
    # Darja words the brand prefers (they get reinforced in copy).
    preferred_words: list[str] = field(
        default_factory=lambda: ["درك", "بزاف", "صح", "يخدم", "مليح", "خاطر"]
    )
    audience_cities: list[str] = field(
        default_factory=lambda: ["الجزائر", "وهران", "قسنطينة", "سطيف", "عنابة", "بجاية"]
    )
    # Filled by `analyze` from the product photo; kept for consistency.
    derived_product_palette: list[str] = field(default_factory=list)
    version: int = 1

    def color(self, key: str) -> str:
        return self.palette.get(key, DEFAULT_PALETTE.get(key, "#FFFFFF"))

    def rgb(self, key: str) -> tuple[int, int, int]:
        return hex_to_rgb(self.color(key))

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def hex_to_rgb(value: str) -> tuple[int, int, int]:
    value = (value or "").lstrip("#")
    if len(value) == 3:
        value = "".join(ch * 2 for ch in value)
    if len(value) != 6:
        return (255, 255, 255)
    return tuple(int(value[i : i + 2], 16) for i in (0, 2, 4))  # type: ignore[return-value]


def _brand_path(path: Optional[str | Path] = None) -> Path:
    ensure_dirs()
    if path:
        return Path(path)
    return BRAND_KIT_DIR / DEFAULT_BRAND_FILE


def load_brand(path: Optional[str | Path] = None) -> BrandKit:
    """Load the brand kit, or return safe defaults if none was configured yet."""
    file_path = _brand_path(path)
    if not file_path.exists():
        return BrandKit()
    raw = json.loads(file_path.read_text(encoding="utf-8"))
    known = {f for f in BrandKit.__dataclass_fields__}
    data = {k: v for k, v in raw.items() if k in known}
    kit = BrandKit(**data)
    # Merge partial palettes instead of dropping to defaults wholesale.
    merged = dict(DEFAULT_PALETTE)
    merged.update(raw.get("palette") or {})
    kit.palette = merged
    return kit


def save_brand(kit: BrandKit, path: Optional[str | Path] = None) -> Path:
    file_path = _brand_path(path)
    file_path.parent.mkdir(parents=True, exist_ok=True)
    file_path.write_text(
        json.dumps(kit.to_dict(), ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return file_path


def product_palette(image_path: str | Path, count: int = 4) -> list[str]:
    """Extract a small, stable color palette from a product photo.

    Used to tint motion backgrounds so the frame belongs to the product rather
    than to a generic template. Skips near-white/near-black pixels so the
    studio gets the product's actual colors.
    """
    try:
        with Image.open(image_path) as img:
            img = img.convert("RGB")
            img.thumbnail((160, 160))
            quant = img.quantize(colors=max(count * 3, 8), method=Image.Quantize.MEDIANCUT)
            palette = quant.getpalette() or []
            colors = quant.getcolors() or []
            colors.sort(key=lambda item: item[0], reverse=True)
            out: list[str] = []
            for _, idx in colors:
                r, g, b = palette[idx * 3 : idx * 3 + 3]
                if max(r, g, b) > 244 and min(r, g, b) > 236:
                    continue  # white backdrop
                if max(r, g, b) < 24:
                    continue  # black backdrop
                hex_value = f"#{r:02X}{g:02X}{b:02X}"
                if hex_value not in out:
                    out.append(hex_value)
                if len(out) >= count:
                    break
            return out or list(DEFAULT_PALETTE.values())[:count]
    except Exception:
        return list(DEFAULT_PALETTE.values())[:count]
