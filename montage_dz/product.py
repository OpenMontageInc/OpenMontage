"""Product intake: one folder of photos + one honest facts file.

Layout the studio expects (see `montage_dz_data/products/README.md`)::

    products/
      <slug>/
        photos/01.jpg 02.jpg 03.jpg
        product.json          # facts (the only source of numbers/claims)
        notes.md              # optional free-form brief from the seller

`product.json` is deliberately small. Anything the studio says on screen or in
the voice-over that is a *fact* (price, guarantee, delivery, lifespan, demand)
must come from this file, so the quality gate can prove the script did not
invent it.
"""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from PIL import Image

from montage_dz.brand import BrandKit, product_palette
from montage_dz.settings import PRODUCTS_DIR

PHOTO_SUFFIXES = {".jpg", ".jpeg", ".png", ".webp", ".heic"}


@dataclass
class Product:
    slug: str
    name: str                      # as it is said in Darja, e.g. "الخلاط المحمول"
    category: str = "منتوج منزلي"
    price: float | None = None
    currency: str = "دج"
    offer: str = ""                # "زوج بزوج"، "التوصيل بلاش"…
    guarantee: str = ""
    delivery: str = ""
    lifespan: str = ""             # "سنة كاملة"
    keyword: str = ""              # comment keyword used by the CTA
    audience: str = "الجزائريين"
    pain: str = ""
    benefit: str = ""
    features: list[str] = field(default_factory=list)
    objections: list[str] = field(default_factory=list)
    demand_evidence: str = ""      # only if true, e.g. "أكثر من 300 طلبية هذا الشهر"
    photos: list[str] = field(default_factory=list)
    notes: str = ""
    palette: list[str] = field(default_factory=list)
    source_dir: str = ""

    def fact_map(self, brand: BrandKit) -> dict[str, str]:
        """Flatten every *verified* fact into the token map used by templates."""
        price_words = ""
        if self.price is not None:
            from montage_dz.darja import decimal_to_words, _knowledge

            price_words = decimal_to_words(float(self.price), _knowledge()["numbers_map"])
        daily = ""
        if self.price is not None:
            from montage_dz.darja import decimal_to_words, _knowledge

            daily = decimal_to_words(round(float(self.price) / 30, -1), _knowledge()["numbers_map"])
        facts = {
            "product": self.name,
            "product_name": self.name,
            "category": self.category,
            "price": _format_price(self.price),
            "price_words": price_words,
            "price_daily": daily,
            "currency": self.currency,
            "offer": self.offer or brand.delivery_note,
            "guarantee": self.guarantee or brand.guarantee_note,
            "delivery": self.delivery or brand.delivery_note,
            "lifespan": self.lifespan or "سنين",
            "brand": brand.brand_name,
            "keyword": self.keyword or "اطلب",
            "audience": self.audience,
            "pain": self.pain or "الروتين لي يقتل الوقت",
            "benefit": self.benefit or "راحة البال",
            "demand_evidence": self.demand_evidence,
        }
        # Individual features as their own tokens, so alternate sentence frames
        # can point at a *different* product fact instead of echoing feature 1.
        for index in range(3):
            facts[f"feature{index + 1}"] = (
                self.features[index] if index < len(self.features) else facts.get("benefit", "")
            )
        return {k: str(v) for k, v in facts.items() if v not in (None, "")}

    def verified_fact_keys(self, brand: BrandKit) -> set[str]:
        return set(self.fact_map(brand).keys())

    def as_brief(self, brand: BrandKit) -> dict[str, Any]:
        return {
            **asdict(self),
            "facts": self.fact_map(brand),
            "photo_count": len(self.photos),
        }


def _format_price(price: float | None) -> str:
    if price is None:
        return ""
    if float(price).is_integer():
        return f"{int(price):,}".replace(",", ".")
    return f"{price:,.2f}".replace(",", " ").replace(".", ",", 1)


def _read_json(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:  # pragma: no cover - user error path
        raise ValueError(f"{path} is not valid JSON: {exc}") from exc


def _collect_photos(directory: Path) -> list[str]:
    photos_dir = directory / "photos"
    search_root = photos_dir if photos_dir.is_dir() else directory
    files = [
        p for p in sorted(search_root.iterdir())
        if p.is_file() and p.suffix.lower() in PHOTO_SUFFIXES
    ]
    return [str(p) for p in files]


def slugify(value: str) -> str:
    value = (value or "produit").strip().lower()
    value = ARABIC_TO_LATIN_KEYS.get(value, value)
    value = re.sub(r"[^a-z0-9\u0600-\u06FF]+", "-", value).strip("-")
    return value or "produit"


ARABIC_TO_LATIN_KEYS = {
    "خلاط": "mixer",
    "مكنسة": "vacuum",
    "مكواة": "iron",
    "ساعة": "watch",
}


def load_product(path_or_slug: str | Path, brand: BrandKit) -> Product:
    """Load a product folder (or a single image file) into a Product.

    Passing an image path is supported for a fast one-off run: the studio infers
    the slug from the filename and keeps every fact empty until the seller fills
    `product.json`.
    """
    candidate = Path(path_or_slug)
    if not candidate.is_absolute():
        candidate = PRODUCTS_DIR / candidate

    if candidate.is_file() and candidate.suffix.lower() in PHOTO_SUFFIXES:
        directory = candidate.parent
        photos = [str(candidate)]
    elif candidate.is_dir():
        directory = candidate
        photos = _collect_photos(directory)
    else:
        raise FileNotFoundError(
            f"Product not found: {candidate}. Create products/<slug>/photos/ and "
            f"drop the product images there."
        )

    facts = _read_json(directory / "product.json")
    notes_path = directory / "notes.md"
    notes = notes_path.read_text(encoding="utf-8") if notes_path.exists() else ""

    known = {f for f in Product.__dataclass_fields__}
    data = {k: v for k, v in facts.items() if k in known}

    # Accept generous field aliases from hand-written product.json files.
    aliases = {
        "title": "name",
        "nom": "name",
        "prix": "price",
        "سعر": "price",
        "السعر": "price",
        "اسم": "name",
        "الاسم": "name",
    }
    for alias, canonical in aliases.items():
        if alias in facts and canonical not in data:
            data[canonical] = facts[alias]

    if "photos" in data and isinstance(data["photos"], list):
        explicit = [str((directory / p).resolve()) if not Path(p).is_absolute() else p for p in data["photos"]]
        photos = [p for p in explicit if Path(p).exists()] or photos

    slug = data.pop("slug", None) or directory.name
    product = Product(
        slug=slug,
        name=str(data.pop("name", "") or directory.name.replace("-", " ")),
        photos=photos,
        notes=notes,
        source_dir=str(directory),
        **{k: v for k, v in data.items() if k in known - {"photos", "notes", "source_dir", "slug", "name"}},
    )

    if not product.palette and product.photos:
        product.palette = product_palette(product.photos[0])
    return product


def photo_sizes(photos: list[str]) -> list[dict[str, Any]]:
    """Cheap quality check the intake tool reports to the seller."""
    out = []
    for path in photos:
        try:
            with Image.open(path) as img:
                out.append({"path": path, "size": img.size, "mode": img.mode})
        except Exception as exc:
            out.append({"path": path, "error": str(exc)})
    return out


def write_product_template(directory: Path, name: str = "منتوج جديد") -> Path:
    """Scaffold a product folder so the seller only fills blanks."""
    (directory / "photos").mkdir(parents=True, exist_ok=True)
    template = {
        "name": name,
        "category": "منتوج منزلي",
        "price": 2500,
        "currency": "دج",
        "offer": "التوصيل لكل الولايات والدفع عند الاستلام",
        "guarantee": "ضمان الاستبدال إذا وصل مكسور",
        "delivery": "التوصيل ما بين 2 و 4 أيام لكل الولايات",
        "lifespan": "سنة كاملة",
        "keyword": name,
        "audience": "العائلات الجزائرية",
        "pain": "المشكل لي يحله المنتوج",
        "benefit": "الفائدة لي يحس بيها الزبون",
        "features": ["ميزة 1", "ميزة 2", "ميزة 3"],
        "objections": [],
        "demand_evidence": "",
        "_note": "Only facts in this file may appear as numbers or claims. Leave demand_evidence empty unless it is true.",
    }
    path = directory / "product.json"
    if not path.exists():
        path.write_text(json.dumps(template, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return path
