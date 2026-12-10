"""Shared helpers for the Montage DZ tool adapters."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any


def data_root() -> Path:
    from montage_dz import settings

    return settings.DATA_ROOT


def resolve_product_dir(slug_or_path: str | None) -> Path:
    """Accept a slug, an absolute path, or nothing (newest product folder)."""
    from montage_dz import product as product_mod

    if not slug_or_path:
        products = sorted(
            (p for p in data_root().joinpath("products").glob("*") if p.is_dir()),
            key=lambda p: p.stat().st_mtime,
        )
        if not products:
            raise FileNotFoundError("no product folders under montage_dz_data/products")
        return products[-1]
    candidate = Path(slug_or_path)
    if candidate.is_dir():
        return candidate
    return data_root() / "products" / slug_or_path


def brand():
    from montage_dz.brand import load_brand

    return load_brand()


def plan_dict(plan) -> dict[str, Any]:
    """Plans are dataclasses; tools speak JSON."""
    from dataclasses import asdict, is_dataclass

    if is_dataclass(plan):
        return asdict(plan)
    if isinstance(plan, dict):
        return plan
    raise TypeError(f"cannot serialize plan of type {type(plan)!r}")


def env_flag(name: str, default: bool = False) -> bool:
    raw = os.environ.get(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}
