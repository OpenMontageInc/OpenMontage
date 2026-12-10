"""The studio: one call that turns a product photo folder into published videos.

This is the only module the CLI and the GitHub workflow need. It wires the
stages in the order the pipeline manifest declares, and it is *fail-closed*: a
video that the quality gate blocks never reaches the publisher, and the daily run
reports exactly why.

    intake → plan → (pre-render QA) → voice → render → (post QA) → schedule → publish → report

Every stage writes a JSON artifact under `montage_dz_data/jobs/<run>/`, so a run
can be audited, resumed, or diffed against yesterday's.
"""

from __future__ import annotations

import json
import os
import shutil
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from montage_dz import audience, creative, publish as publish_mod, quality, render, voice as voice_mod
from montage_dz.brand import BrandKit, load_brand, product_palette
from montage_dz.product import Product, load_product, photo_sizes
from montage_dz.settings import (
    JOBS_DIR,
    PRODUCTS_DIR,
    TARGET_DURATION_SECONDS,
    ensure_dirs,
)


@dataclass
class JobOptions:
    variants: int = 3
    target_seconds: float = TARGET_DURATION_SECONDS
    seed: Optional[int] = None
    dry_run: bool = False          # plan + QA only, no paid calls, no render
    sample: bool = False           # render 1 variant as a fast preview
    render: bool = True
    narrate: bool = True
    publish: bool = True
    publish_mode: str = "auto"     # auto | direct | draft | queue
    schedule_days: int = 1
    analytics_dir: Optional[str] = None
    with_voice: bool = True


@dataclass
class VariantOutcome:
    variant_id: str
    archetype: str
    hook: str
    status: str = "planned"
    video_path: Optional[str] = None
    voice_path: Optional[str] = None
    qa_score: Optional[float] = None
    qa_verdict: Optional[str] = None
    schedule: Optional[dict[str, Any]] = None
    publish: Optional[dict[str, Any]] = None
    errors: list[str] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


def _now_slug() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def _write(path: Path, payload: Any) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2, default=str) + "\n", encoding="utf-8")
    return path


def _attach_voice_captions(plan: dict[str, Any], narration: voice_mod.NarrationResult) -> list[dict[str, Any]]:
    """Prefer real word timings for captions; fall back to the beat estimate."""
    if narration.word_timings:
        cues = voice_mod.captions_from_word_timings(narration.word_timings, max_words=5)
        if cues:
            return cues
    return plan.get("captions", [])


def run_product(
    product_path: str | Path,
    *,
    brand: Optional[BrandKit] = None,
    options: Optional[JobOptions] = None,
    run_id: Optional[str] = None,
    log: Any = print,
) -> dict[str, Any]:
    """Produce, gate and publish N videos for one product folder."""
    ensure_dirs()
    options = options or JobOptions()
    brand = brand or load_brand()
    product = load_product(product_path, brand)
    if not product.photos:
        raise ValueError(
            f"No photos found for {product.slug}. Put images in "
            f"{PRODUCTS_DIR / product.slug}/photos/."
        )
    if not product.palette:
        product.palette = product_palette(product.photos[0])

    run_id = run_id or f"{_now_slug()}_{product.slug}"
    job_dir = JOBS_DIR / run_id
    job_dir.mkdir(parents=True, exist_ok=True)
    log(f"[intake] {product.name} — {len(product.photos)} photo(s) → {job_dir}")

    # --- plan ------------------------------------------------------------
    plan_set = creative.plan_campaign(
        product, brand,
        count=max(1, options.variants),
        target_seconds=options.target_seconds,
        seed=options.seed,
    )
    _write(job_dir / "campaign_plan.json", {k: v for k, v in plan_set.items() if k != "plans"})
    for plan in plan_set["plans"]:
        plan.pop("_spec", None)
    _write(job_dir / "plans.json", plan_set["plans"])

    outcomes: list[VariantOutcome] = []
    plans = plan_set["plans"]
    if options.sample:
        plans = plans[:1]

    for index, plan in enumerate(plans):
        outcome = VariantOutcome(
            variant_id=plan["variant_id"],
            archetype=plan["archetype"],
            hook=plan["hook_id"],
        )
        log(f"[plan] {plan['variant_id']}: {plan['archetype_name']} / {plan['hook_name']} "
            f"({plan['actual_seconds']:.0f}s, Darja {plan['darja']['darja_score']})")

        # --- pre-render gate: never pay for a broken script --------------
        pre = quality.review_plan(plan, product, brand, siblings=plan_set["plans"])
        if pre.verdict == "block":
            outcome.status = "blocked_pre_render"
            outcome.qa_score = pre.score
            outcome.qa_verdict = pre.verdict
            outcome.errors = [f.message for f in pre.findings if f.status == quality.BLOCK]
            log(f"[qa] {plan['variant_id']} blocked before render: {outcome.errors}")
            outcomes.append(outcome)
            continue

        if options.dry_run:
            outcome.status = "planned_only"
            outcome.qa_score = pre.score
            outcome.qa_verdict = pre.verdict
            outcomes.append(outcome)
            continue

        variant_dir = job_dir / plan["variant_id"]
        variant_dir.mkdir(parents=True, exist_ok=True)

        # --- voice ------------------------------------------------------
        voice_report: dict[str, Any] = {}
        if options.with_voice and options.narrate:
            narration = voice_mod.narrate(
                plan,
                output_path=variant_dir / "voice.wav",
                workdir=variant_dir / "voice_work",
            )
            voice_report = narration.as_dict()
            if narration.ok:
                plan["captions"] = _attach_voice_captions(plan, narration)
                outcome.voice_path = narration.audio_path
            else:
                outcome.errors.append(f"voice: {narration.error}")
                log(f"[voice] {plan['variant_id']}: {narration.status} — {narration.error}")
            _write(variant_dir / "voice_report.json", voice_report)

        # --- render -----------------------------------------------------
        if not options.render:
            outcome.status = "planned_only"
            outcomes.append(outcome)
            continue

        render_options = render.RenderOptions(voice_path=outcome.voice_path)
        report = render.render_video(plan, brand, variant_dir / "final.mp4", options=render_options)
        outcome.video_path = report["output"]
        _write(variant_dir / "render_report.json", report)
        log(f"[render] {plan['variant_id']} → {report['duration_seconds']}s "
            f"({report['size_bytes'] / 1e6:.1f} MB, {report['audio']})")

        # --- contact sheet for human review -----------------------------
        try:
            sheet = render.make_contact_sheet(plan, brand, variant_dir / "contact_sheet.png")
            log(f"[review] contact sheet: {sheet}")
        except Exception:
            pass

        # --- post-render gate -------------------------------------------
        post = quality.review_video(
            report["output"], plan, product, brand, siblings=plan_set["plans"]
        )
        outcome.qa_score = post.score
        outcome.qa_verdict = post.verdict
        _write(variant_dir / "qa.json", post.as_dict())
        log(post.summary())
        if not quality.gate_passed(post):
            outcome.status = "blocked_post_render"
            outcome.errors = [f.message for f in post.findings if f.status == quality.BLOCK]
            outcomes.append(outcome)
            continue
        outcome.status = "ready"
        outcomes.append(outcome)

    # --- schedule -------------------------------------------------------
    ready = [o for o in outcomes if o.status == "ready"]
    if ready:
        schedule = audience.plan_schedule(
            len(ready),
            days=audience.next_days(max(1, options.schedule_days)),
            product_slug=product.slug,
            analytics_dir=Path(options.analytics_dir) if options.analytics_dir else None,
        )
        for outcome, slot in zip(ready, schedule):
            outcome.schedule = slot
            if slot["status"] == "scheduled":
                log(f"[schedule] {outcome.variant_id} → {slot['slot']['date']} "
                    f"{slot['slot']['start']} DZ ({slot['slot']['utc']}) — {slot['explain']}")

    # --- publish --------------------------------------------------------
    if options.publish and not options.dry_run:
        for outcome in [o for o in outcomes if o.status == "ready"]:
            plan = next(p for p in plans if p["variant_id"] == outcome.variant_id)
            caption, tags = publish_mod.build_caption(plan, brand, product.slug)
            slot = (outcome.schedule or {}).get("slot") or {}
            package = publish_mod.PublishPackage(
                video_path=outcome.video_path or "",
                caption=caption,
                hashtags=tags,
                scheduled_utc=slot.get("utc", ""),
                variant_id=outcome.variant_id,
                product_slug=product.slug,
                score=outcome.qa_score or 0.0,
                is_aigc=True,
            )
            result = publish_mod.publish(package, mode=options.publish_mode)
            outcome.publish = result.as_dict()
            if result.status in ("published", "draft_sent", "queued"):
                outcome.status = "published" if result.status == "published" else result.status
            else:
                outcome.errors.append(result.message)
            log(f"[publish] {outcome.variant_id}: {result.status} ({result.mode}) — {result.message}")

    # --- run report -----------------------------------------------------
    summary = {
        "run_id": run_id,
        "job_dir": str(job_dir),
        "product": product.slug,
        "product_name": product.name,
        "photos": [s for s in photo_sizes(product.photos)],
        "options": asdict(options),
        "variants": [o.as_dict() for o in outcomes],
        "variant_count": len(outcomes),
        "ready": sum(1 for o in outcomes if o.status in ("ready", "published", "queued", "draft_sent")),
        "blocked": sum(1 for o in outcomes if o.status.startswith("blocked")),
        "finished_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
    _write(job_dir / "run_report.json", summary)
    log(f"[done] {summary['ready']} ready / {summary['blocked']} blocked — report: {job_dir / 'run_report.json'}")
    return summary


def run_daily(
    *,
    products: Optional[list[str]] = None,
    per_product: int = 3,
    options: Optional[JobOptions] = None,
    log: Any = print,
) -> dict[str, Any]:
    """The GitHub Actions entry point: today's videos for one or all products.

    With no explicit product list it uses the most recently modified product
    folder — the seller's workflow is "I drop today's product photo, everything
    else happens".
    """
    ensure_dirs()
    options = options or JobOptions(variants=per_product)
    options.variants = per_product

    if products:
        targets = [PRODUCTS_DIR / slug if not Path(slug).exists() else Path(slug) for slug in products]
    else:
        candidates = [p for p in PRODUCTS_DIR.iterdir() if p.is_dir()] if PRODUCTS_DIR.exists() else []
        if not candidates:
            raise FileNotFoundError(
                f"No products found. Create {PRODUCTS_DIR}/<slug>/photos/ and drop product images."
            )
        targets = [max(candidates, key=lambda p: p.stat().st_mtime)]

    brand = load_brand()
    reports = []
    for target in targets:
        log(f"=== product: {target.name} ===")
        reports.append(run_product(target, brand=brand, options=options, log=log))

    combined = {
        "products": [r["product"] for r in reports],
        "runs": reports,
        "total_ready": sum(r["ready"] for r in reports),
        "total_blocked": sum(r["blocked"] for r in reports),
        "finished_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
    latest = JOBS_DIR / "latest-run.json"
    combined["products"] = [
        {"slug": r["product"], "name": r.get("product_name", r["product"]),
         "run_id": r["run_id"], "job_dir": r.get("job_dir"), "ready": r["ready"],
         "blocked": r["blocked"]}
        for r in reports
    ]
    combined["product_slugs"] = [r["product"] for r in reports]
    _write(latest, combined)
    return combined
