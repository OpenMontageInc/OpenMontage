"""Montage DZ command line.

    python -m montage_dz doctor                 # environment + capability report
    python -m montage_dz init                   # create the data layout + brand kit
    python -m montage_dz new-product <slug>     # scaffold products/<slug>/
    python -m montage_dz photos <slug>          # audit the dropped photos
    python -m montage_dz plan <slug> --variants 5
    python -m montage_dz produce <slug> --variants 5
    python -m montage_dz produce <slug> --sample          # one fast preview
    python -m montage_dz daily                            # 3 for the newest product
    python -m montage_dz qa <video> --plan <plans.json>   # re-run the gate
    python -m montage_dz schedule --count 3
    python -m montage_dz voice-register --ref a.wav --speaker "..." --rights "..."
    python -m montage_dz research <video.mp4>            # teardown of a real ad
    python -m montage_dz publish-queue                   # what is waiting
    python -m montage_dz prefetch-fonts                  # (fonts ship in-repo)

Everything prints Arabic-safe JSON or readable text; no command requires network
access except `produce` (TTS/render are local, narration is remote) and
`voice-register`.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path
from typing import Any, Optional

from montage_dz import audience, creative, publish as publish_mod, quality, render, research, voice as voice_mod
from montage_dz.brand import BrandKit, load_brand, save_brand
from montage_dz.product import load_product, photo_sizes, write_product_template
from montage_dz.settings import (
    ANALYTICS_DIR,
    BRAND_KIT_DIR,
    FONTS_DIR,
    JOBS_DIR,
    PRODUCTS_DIR,
    PUBLISH_DIR,
    VOICE_DIR,
    data_root_status,
    ensure_dirs,
)
from montage_dz.studio import JobOptions, run_daily, run_product


def _print(payload: Any) -> None:
    print(json.dumps(payload, ensure_ascii=False, indent=2, default=str))


def cmd_doctor(args: argparse.Namespace) -> int:
    status = data_root_status()
    ffmpeg_ok, ffmpeg_path = True, ""
    try:
        ffmpeg_path = render.ffmpeg_bin()
    except Exception as exc:  # pragma: no cover
        ffmpeg_ok, ffmpeg_path = False, str(exc)

    profile = voice_mod.load_profile()
    brand = load_brand()
    checks = {
        "data_root": status,
        "ffmpeg": {"ok": ffmpeg_ok, "path": ffmpeg_path},
        "fonts": {"dir": str(FONTS_DIR), "default": status["fonts"]["default"], "display": status["fonts"]["display"]},
        "voice": {
            "profile": profile.profile_id if profile else None,
            "voice_id": (profile.voice_id if profile else None),
            "elevenlabs_key": bool(__import__("os").environ.get("ELEVENLABS_API_KEY")),
            "status": "ready" if profile and profile.voice_id and not profile.voice_id.startswith("PENDING")
            and __import__("os").environ.get("ELEVENLABS_API_KEY") else "blocked",
        },
        "publishing": {
            "tiktok_token": bool(__import__("os").environ.get("TIKTOK_ACCESS_TOKEN")),
            "public_video_base_url": bool(__import__("os").environ.get("TIKTOK_VIDEO_PUBLIC_BASE_URL")),
            "mode": "direct" if __import__("os").environ.get("TIKTOK_ACCESS_TOKEN") else "queue",
        },
        "brand": {"name": brand.brand_name, "cta": brand.cta},
        "products": sorted(p.name for p in PRODUCTS_DIR.iterdir() if p.is_dir()) if PRODUCTS_DIR.exists() else [],
        "python_packages": _package_status(),
    }
    _print(checks)
    blocking = []
    if not ffmpeg_ok:
        blocking.append("ffmpeg missing (pip install imageio-ffmpeg or apt-get install ffmpeg)")
    if not status["fonts"]["default"]:
        blocking.append("Arabic font missing in montage_dz/brand/fonts/")
    if checks["voice"]["status"] != "ready":
        blocking.append("voice not ready: register the Darja voice + set ELEVENLABS_API_KEY")
    if blocking:
        print("\n⛔ Blocking items:", file=sys.stderr)
        for item in blocking:
            print("  -", item, file=sys.stderr)
        return 1
    print("\n✅ Montage DZ is ready.")
    return 0


def _package_status() -> dict[str, bool]:
    out = {}
    for name in ("PIL", "arabic_reshaper", "bidi", "imageio_ffmpeg", "requests", "yaml"):
        try:
            __import__(name)
            out[name] = True
        except Exception:
            out[name] = False
    return out


def cmd_init(args: argparse.Namespace) -> int:
    ensure_dirs()
    path = save_brand(BrandKit())
    (PRODUCTS_DIR / "README.md").write_text(_PRODUCTS_README, encoding="utf-8")
    (VOICE_DIR / "README.md").write_text(_VOICE_README, encoding="utf-8")
    _print({"brand_kit": str(path), "data_root": str(BRAND_KIT_DIR.parent), "next": "montage_dz new-product my-product"})
    return 0


def cmd_new_product(args: argparse.Namespace) -> int:
    directory = PRODUCTS_DIR / args.slug
    path = write_product_template(directory, name=args.name or args.slug)
    _print({
        "product_dir": str(directory),
        "template": str(path),
        "next": [f"drop 3-8 photos into {directory / 'photos'}", f"fill {path}", f"montage_dz produce {args.slug}"],
    })
    return 0


def cmd_photos(args: argparse.Namespace) -> int:
    brand = load_brand()
    product = load_product(args.slug, brand)
    _print({"product": product.slug, "photos": photo_sizes(product.photos), "palette": product.palette})
    return 0


def cmd_plan(args: argparse.Namespace) -> int:
    brand = load_brand()
    product = load_product(args.slug, brand)
    campaign = creative.plan_campaign(product, brand, count=args.variants, target_seconds=args.seconds, seed=args.seed)
    for plan in campaign["plans"]:
        plan.pop("_spec", None)
    if args.out:
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(json.dumps(campaign["plans"], ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    summary = {
        "product": product.slug,
        "variants": [
            {
                "variant_id": p["variant_id"],
                "archetype": p["archetype_name"],
                "hook": p["hook_name"],
                "seconds": p["actual_seconds"],
                "darja_score": p["darja"]["darja_score"],
                "msa_lines": len(p["darja"]["msa_lines"]),
                "voice_over": p["voice_over"],
            }
            for p in campaign["plans"]
        ],
        "unique_hooks": campaign["unique_hooks"],
        "unique_signatures": campaign["unique_signatures"],
        "out": args.out,
    }
    _print(summary)
    return 0


def cmd_produce(args: argparse.Namespace) -> int:
    options = JobOptions(
        variants=args.variants,
        target_seconds=args.seconds,
        seed=args.seed,
        dry_run=args.dry_run,
        sample=args.sample,
        render=not args.no_render,
        narrate=not args.no_voice,
        with_voice=not args.no_voice,
        publish=not args.no_publish,
        publish_mode=args.publish_mode,
        schedule_days=args.days,
        analytics_dir=args.analytics,
    )
    summary = run_product(args.slug, options=options)
    _print({
        "run_id": summary["run_id"],
        "ready": summary["ready"],
        "blocked": summary["blocked"],
        "variants": [
            {
                "variant": v["variant_id"],
                "status": v["status"],
                "qa": v["qa_verdict"],
                "score": v["qa_score"],
                "video": v["video_path"],
                "publish": (v["publish"] or {}).get("status"),
                "errors": v["errors"],
            }
            for v in summary["variants"]
        ],
    })
    return 0 if summary["blocked"] == 0 else 2


def cmd_daily(args: argparse.Namespace) -> int:
    options = JobOptions(
        variants=args.per_product,
        publish=not args.no_publish,
        publish_mode=args.publish_mode,
        schedule_days=args.days,
        analytics_dir=args.analytics,
    )
    combined = run_daily(products=args.products.split(",") if args.products else None,
                         per_product=args.per_product, options=options)
    _print({"products": combined["products"], "ready": combined["total_ready"], "blocked": combined["total_blocked"]})
    return 0 if combined["total_blocked"] == 0 else 2


def cmd_qa(args: argparse.Namespace) -> int:
    brand = load_brand()
    plans = json.loads(Path(args.plan).read_text(encoding="utf-8"))
    plan = next((p for p in plans if p["variant_id"] == args.variant), plans[0]) if isinstance(plans, list) else plans
    product = load_product(plan["product_slug"], brand)
    report = quality.review_video(args.video, plan, product, brand, siblings=plans if isinstance(plans, list) else None)
    _print(report.as_dict())
    return 0 if quality.gate_passed(report) else 2


def cmd_schedule(args: argparse.Namespace) -> int:
    plan = audience.plan_schedule(
        args.count,
        days=audience.next_days(args.days),
        analytics_dir=Path(args.analytics) if args.analytics else None,
        forced_slot=args.at,
    )
    _print({"signal_source": audience.build_signal().source, "plan": plan})
    return 0


def cmd_voice_register(args: argparse.Namespace) -> int:
    consent = {
        "speaker": args.speaker,
        "rights": args.rights,
        "date": args.date or datetime.utcnow().date().isoformat(),
        "source": args.source,
        "evidence_path": args.evidence or "",
    }
    result = voice_mod.register_voice(args.ref, consent=consent, dry_run=args.dry_run)
    _print(result)
    return 0 if result["status"] in ("registered", "dry_run") else 2


def cmd_research(args: argparse.Namespace) -> int:
    teardown = research.analyze_local_video(args.video, title=args.title or "", platform=args.platform or "")
    if not args.no_save:
        research.ingest_teardown(teardown)
    _print(teardown.as_dict())
    return 0


def cmd_publish_queue(args: argparse.Namespace) -> int:
    queue_root = PUBLISH_DIR / "queue"
    items = []
    if queue_root.exists():
        for folder in sorted(queue_root.iterdir()):
            meta = folder / "tiktok.json"
            if meta.exists():
                data = json.loads(meta.read_text(encoding="utf-8"))
                items.append({
                    "variant": data.get("variant_id"),
                    "scheduled_utc": data.get("scheduled_utc"),
                    "title": (data.get("title") or "")[:90],
                    "dir": str(folder),
                })
    _print({"queued": len(items), "items": items})
    return 0


_PRODUCTS_README = """# المنتوجات

كل منتوج في مجلد خاص:

```
products/<slug>/
  photos/       ← حط هنا صور المنتوج (3 حتى 8 صور، خلفية نقية تخدم أحسن)
  product.json  ← الحقائق فقط: الاسم، السومة، الضمان، التوصيل
  notes.md      ← (اختياري) أي ملاحظة على المنتوج
```

قاعدة ذهبية: أي رقم أو وعد يظهر في الفيديو لازم يكون موجود في `product.json`.
مراقب الجودة يرفض أي ادّعاء ما عندوش مصدر في هذا الملف.
"""

_VOICE_README = """# الصوت

 الراوي واحد لكل الفيديوهات — نفس الصوت كل يوم.

1. سجّل 60–120 ثانية كلام دارجة طبيعي (شخص واحد، بلا موسيقى، بلاصة هادية).
2. `python -m montage_dz voice-register --ref sample.wav --speaker "الاسم" --rights "release" --source "self-recorded"`
3. تحقق: `python -m montage_dz doctor`

لا ترفع أي عينة بلا موافقة صريحة من صاحب الصوت. ملف `dz-narrator-v1.json` يحتوي
`voice_id` والموافقة، وهو المرجع الوحيد لكل التشغيلات.
"""


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="montage_dz", description="Algerian short-form ad studio")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("doctor", help="check FFmpeg, fonts, voice and publishing readiness").set_defaults(func=cmd_doctor)
    sub.add_parser("init", help="create the data layout and a default brand kit").set_defaults(func=cmd_init)

    p = sub.add_parser("new-product", help="scaffold products/<slug>/")
    p.add_argument("slug")
    p.add_argument("--name", default="")
    p.set_defaults(func=cmd_new_product)

    p = sub.add_parser("photos", help="audit a product's photo folder")
    p.add_argument("slug")
    p.set_defaults(func=cmd_photos)

    p = sub.add_parser("plan", help="write the script plans without rendering")
    p.add_argument("slug")
    p.add_argument("--variants", type=int, default=5)
    p.add_argument("--seconds", type=float, default=120)
    p.add_argument("--seed", type=int, default=None)
    p.add_argument("--out", default="")
    p.set_defaults(func=cmd_plan)

    p = sub.add_parser("produce", help="plan → voice → render → QA → schedule → publish")
    p.add_argument("slug")
    p.add_argument("--variants", type=int, default=3)
    p.add_argument("--seconds", type=float, default=120)
    p.add_argument("--seed", type=int, default=None)
    p.add_argument("--sample", action="store_true", help="render only the first variant")
    p.add_argument("--dry-run", action="store_true", help="plan + pre-render QA only")
    p.add_argument("--no-render", action="store_true")
    p.add_argument("--no-voice", action="store_true")
    p.add_argument("--no-publish", action="store_true")
    p.add_argument("--publish-mode", default="auto", choices=["auto", "direct", "draft", "queue"])
    p.add_argument("--days", type=int, default=1)
    p.add_argument("--analytics", default=None)
    p.set_defaults(func=cmd_produce)

    p = sub.add_parser("daily", help="today's videos for the newest product")
    p.add_argument("--per-product", type=int, default=3)
    p.add_argument("--products", default="")
    p.add_argument("--days", type=int, default=1)
    p.add_argument("--no-publish", action="store_true")
    p.add_argument("--publish-mode", default="auto", choices=["auto", "direct", "draft", "queue"])
    p.add_argument("--analytics", default=None)
    p.set_defaults(func=cmd_daily)

    p = sub.add_parser("qa", help="re-run the quality gate on a rendered file")
    p.add_argument("video")
    p.add_argument("--plan", required=True)
    p.add_argument("--variant", default="")
    p.set_defaults(func=cmd_qa)

    p = sub.add_parser("schedule", help="show the Algerian peak-hour plan")
    p.add_argument("--count", type=int, default=3)
    p.add_argument("--days", type=int, default=2)
    p.add_argument("--at", default=None, help="force the first slot HH:MM (Africa/Algiers)")
    p.add_argument("--analytics", default=None)
    p.set_defaults(func=cmd_schedule)

    p = sub.add_parser("voice-register", help="clone the licensed Darja narrator")
    p.add_argument("--ref", nargs="+", required=True)
    p.add_argument("--speaker", required=True)
    p.add_argument("--rights", required=True)
    p.add_argument("--source", default="self-recorded")
    p.add_argument("--date", default="")
    p.add_argument("--evidence", default="")
    p.add_argument("--dry-run", action="store_true")
    p.set_defaults(func=cmd_voice_register)

    p = sub.add_parser("research", help="teardown of a real ad video")
    p.add_argument("video")
    p.add_argument("--title", default="")
    p.add_argument("--platform", default="")
    p.add_argument("--no-save", action="store_true")
    p.set_defaults(func=cmd_research)

    sub.add_parser("publish-queue", help="list videos waiting to be posted").set_defaults(func=cmd_publish_queue)
    return parser


def main(argv: Optional[list[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.func(args) or 0)
    except KeyboardInterrupt:
        return 130
    except Exception as exc:
        print(f"⛔ {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
