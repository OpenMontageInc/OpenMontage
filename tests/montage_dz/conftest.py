"""Fixtures for Montage DZ tests — no network, no paid calls, real media locally."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from PIL import Image, ImageDraw


@pytest.fixture()
def data_root(tmp_path, monkeypatch):
    monkeypatch.setenv("MONTAGE_DZ_DATA_DIR", str(tmp_path / "data"))
    # Re-import settings so module-level paths follow the temp root.
    import importlib

    import montage_dz.settings as settings

    importlib.reload(settings)
    settings.ensure_dirs()
    return tmp_path / "data"


@pytest.fixture()
def product_dir(data_root):
    from montage_dz.product import write_product_template

    directory = data_root / "products" / "speaker"
    (directory / "photos").mkdir(parents=True, exist_ok=True)
    write_product_template(directory, name="السبيكر المحمول")
    colours = [((236, 228, 214), (24, 26, 30), (255, 180, 0)),
               ((206, 190, 168), (38, 40, 48), (0, 120, 255)),
               ((240, 232, 220), (70, 44, 30), (255, 90, 40))]
    for index, (bg, body, accent) in enumerate(colours, start=1):
        image = Image.new("RGB", (600, 800), bg)
        draw = ImageDraw.Draw(image)
        draw.rounded_rectangle((190, 200, 410, 620), radius=36, fill=body)
        draw.rounded_rectangle((215, 225, 385, 400), radius=24, fill=accent)
        image.save(directory / "photos" / f"0{index}.jpg", quality=92)

    payload = json.loads((directory / "product.json").read_text(encoding="utf-8"))
    payload.update({
        "name": "السبيكر المحمول",
        "category": "منتوج صوتي",
        "price": 3900,
        "pain": "الصوت الضعيف في السهرات",
        "benefit": "صوت قوي يدوم 12 ساعة",
        "features": ["بلوتوث يربط زوج هواتف", "بطارية 12 ساعة", "مقاوم للماء"],
        "keyword": "سبيكر",
        "guarantee": "ضمان سنة",
        "delivery": "التوصيل لكل الولايات",
        "lifespan": "سنتين",
    })
    (directory / "product.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return directory


@pytest.fixture()
def brand():
    from montage_dz.brand import BrandKit

    return BrandKit(brand_name="دار الجودة", tagline="جودة تستاهل", cta="اطلب درك من البيو")


@pytest.fixture()
def product(product_dir, brand):
    from montage_dz.product import load_product

    return load_product(product_dir, brand)


@pytest.fixture()
def plan(product, brand):
    from montage_dz import creative

    spec = creative.choose_variants(product, brand, count=1, seed=11)[0]
    plan = creative.plan_variant(product, brand, spec, target_seconds=120)
    plan.pop("_spec", None)
    return plan
