"""Frame designer: 1080x1920 Arabic-native frames, one per beat kind.

The designer emits three layers per beat instead of one flat bitmap:

    backdrop  RGB    gradient + blurred product atmosphere + baked shapes
    card      RGBA   the product photograph (rendered statically for previews,
                     animated by FFmpeg at render time)
    overlay   RGBA   all typography, pills, progress chrome — fully transparent

Layering matters: FFmpeg cannot shape Arabic text, so text must be rasterised by
Pillow (where shaping works) and composited *on top* of the motion. The earlier
"blur the whole designed frame into a plate" shortcut made every headline
illegible, which is exactly the AI-slop look OpenMontage's `slideshow_risk`
warns about.

Every frame also respects TikTok's 1080x1920 safe zone: nothing important in
the top 220px or the bottom 360px.
"""

from __future__ import annotations

import random

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

from PIL import Image, ImageDraw, ImageFilter, ImageOps

from montage_dz.brand import BrandKit, hex_to_rgb
from montage_dz.settings import (
    SAFE_BOTTOM_PX,
    SAFE_SIDE_PX,
    SAFE_TOP_PX,
    VIDEO_HEIGHT,
    VIDEO_WIDTH,
)
from montage_dz.textkit import draw_block, draw_pill, draw_pill_block, fit_font, gradient, load_font

W, H = VIDEO_WIDTH, VIDEO_HEIGHT

# Product card geometry per frame kind. A comparison frame puts the product on
# its own half; a CTA frame has no card at all (the offer is the message, and a
# photo behind the CTA text only fights it).
CARD_LAYOUTS: dict[str, Optional[tuple[int, int, int, int]]] = {
    "product": (int(W * 0.09), int(H * 0.11), int(W * 0.82), int(H * 0.40)),
    "demo": (int(W * 0.09), int(H * 0.11), int(W * 0.82), int(H * 0.40)),
    "zoom": (int(W * 0.16), int(H * 0.10), int(W * 0.68), int(H * 0.34)),
    "comparison": (int(W * 0.53), int(H * 0.19), int(W * 0.43), int(H * 0.28)),
    "cta": None,
    "price": None,
    "kinetic": None,
}
DEFAULT_CARD = CARD_LAYOUTS["product"]


def card_rect(kind: str) -> Optional[tuple[int, int, int, int]]:
    """(x, y, w, h) for the product card on this kind, or None."""
    return CARD_LAYOUTS.get(kind, DEFAULT_CARD)


@dataclass
class TextLayer:
    text: str
    style: str = "headline"
    color: Optional[str] = None


@dataclass
class FrameRecipe:
    index: int
    role: str
    kind: str
    seconds: float
    photo: Optional[str] = None
    beat_index: int = 0
    motion: str = "kenburns_in"
    scale: float = 1.1
    palette: dict[str, str] = field(default_factory=dict)
    accent: str = "#FF3B30"
    transition: str = "cut"
    caption_style: str = "pill_bottom"


# --- helpers ----------------------------------------------------------------

def _cover(img: Image.Image, size: tuple[int, int]) -> Image.Image:
    return ImageOps.fit(img, size, method=Image.LANCZOS, centering=(0.5, 0.45))


def _rounded(img: Image.Image, radius: int) -> Image.Image:
    mask = Image.new("L", img.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, img.size[0], img.size[1]), radius=radius, fill=255)
    out = img.convert("RGBA")
    out.putalpha(mask)
    return out


def _grain(img: Image.Image, amount: int = 5) -> Image.Image:
    """Fine grain stops gradient bands looking synthetic on OLED phones."""
    rng = random.Random(7)
    noise = Image.new("L", (W // 3, H // 3))
    noise.putdata([128 + rng.randint(-amount, amount) for _ in range((W // 3) * (H // 3))])
    noise = noise.resize((W, H)).filter(ImageFilter.GaussianBlur(0.4))
    return Image.blend(img, Image.merge("RGB", (noise, noise, noise)), 0.04)


def _shade(img: Image.Image, strength: float = 0.55) -> Image.Image:
    """Darken the lower half so white Arabic type always has contrast."""
    overlay = Image.new("L", (W, H), 0)
    draw = ImageDraw.Draw(overlay)
    steps = 200
    top = int(H * 0.42)
    for i in range(steps):
        y = top + int((H - top) * i / steps)
        alpha = int(255 * strength * (i / steps) ** 1.3)
        draw.rectangle((0, y, W, min(y + (H - top) // steps + 1, H)), fill=alpha)
    dark = Image.new("RGB", (W, H), (4, 5, 8))
    return Image.composite(dark, img, overlay)


# --- layer 1: backdrop -------------------------------------------------------

def build_backdrop(recipe: FrameRecipe, brand: BrandKit) -> Image.Image:
    palette = recipe.palette
    top = hex_to_rgb(palette.get("grad_top", "#141A24"))
    bottom = hex_to_rgb(palette.get("grad_bottom", "#05070B"))
    bg = gradient((W, H), top, bottom)

    if recipe.photo and Path(recipe.photo).exists():
        with Image.open(recipe.photo) as src:
            # A 46px blur leaves readable blobs of the photo (measured: the
            # blender's fruit turned the type frames into brown smudges). Blur at
            # a reduced size, then blow it back up: cheap and genuinely abstract.
            small = _cover(src.convert("RGB"), (W // 8, H // 8))
            atmosphere = small.filter(ImageFilter.GaussianBlur(14)).resize((W, H), Image.BILINEAR)
        # Type-only frames need a quieter bed than photo frames so the headline
        # stays the single focal point.
        mix = 0.22 if recipe.kind == "kinetic" else 0.42
        bg = Image.blend(bg, atmosphere, mix)

    if recipe.kind in ("product", "demo", "zoom", "cta", "comparison"):
        bg = _shade(bg, 0.6)
    return _grain(bg)


def build_card(recipe: FrameRecipe) -> Optional[Image.Image]:
    """Static rounded product card (previews). Animated at render time."""
    rect = card_rect(recipe.kind)
    if rect is None or not recipe.photo or not Path(recipe.photo).exists():
        return None
    _, _, w, h = rect
    with Image.open(recipe.photo) as src:
        img = _cover(src.convert("RGB"), (w, h))
    return _rounded(img, 40)


# --- layer 2: typography overlay --------------------------------------------

def _progress(chrome: ImageDraw.ImageDraw, index: int, accent: tuple[int, int, int], total: int = 12) -> None:
    """Shot-progress bar under the safe top: tells the viewer a payoff is coming."""
    y = SAFE_TOP_PX - 30
    chrome.rounded_rectangle((SAFE_SIDE_PX, y, W - SAFE_SIDE_PX, y + 9), radius=5, fill=(255, 255, 255, 46))
    filled = int(SAFE_SIDE_PX + (W - SAFE_SIDE_PX * 2) * min(1.0, (index + 1) / max(total, 1)))
    chrome.rounded_rectangle((SAFE_SIDE_PX, y, filled, y + 9), radius=5, fill=(*accent, 230))


def _brand_chip(chrome: ImageDraw.ImageDraw, brand: BrandKit) -> None:
    font = load_font(34, "bold", display=True)
    draw_pill(
        chrome,
        brand.brand_name,
        (W - SAFE_SIDE_PX, SAFE_TOP_PX + 6),
        font,
        fill=(0, 0, 0, 120),
        text_fill=(255, 255, 255, 235),
        padding=(22, 10),
        radius=22,
    )


def _is_light(palette: dict[str, str]) -> bool:
    """Light palettes need dark type; dark palettes need white type."""
    if palette.get("dark_text"):
        return True
    bg = hex_to_rgb(palette.get("bg", "#0B0D12"))
    luminance = 0.2126 * bg[0] + 0.7152 * bg[1] + 0.0722 * bg[2]
    return luminance > 140


def _type_colors(palette: dict[str, str]) -> tuple[tuple[int, ...], tuple[int, ...]]:
    """(fill, stroke) chosen for legibility on the palette's own backdrop."""
    return ((18, 16, 14, 255), (255, 255, 255, 190)) if _is_light(palette) else ((255, 255, 255, 255), (0, 0, 0, 175))


CAPTION_BAND_PX = 200   # space kept free at the bottom for burned captions


def _text_box(kind: str) -> tuple[int, int, int, int]:
    """The RTL text box for a kind: below the card, above the caption band."""
    bottom = H - SAFE_BOTTOM_PX - CAPTION_BAND_PX
    rect = card_rect(kind)
    if rect is not None and kind in ("product", "demo", "zoom"):
        _, y, _, h = rect
        return (SAFE_SIDE_PX + 6, y + h + 40, W - SAFE_SIDE_PX - 6, bottom)
    if kind == "comparison":
        return (SAFE_SIDE_PX, int(H * 0.52), W - SAFE_SIDE_PX, bottom)
    return (SAFE_SIDE_PX + 26, int(H * 0.30), W - SAFE_SIDE_PX - 26, bottom)


def build_overlay(recipe: FrameRecipe, beat: dict[str, Any], brand: BrandKit, plan: dict[str, Any]) -> Image.Image:
    """All typography/chrome for one beat, on a transparent canvas."""
    canvas = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(canvas)
    accent = hex_to_rgb(recipe.accent)
    gold = hex_to_rgb(brand.color("gold"))
    mint = hex_to_rgb(brand.color("mint"))
    line = (beat.get("line") or "").strip()
    box = _text_box(recipe.kind)

    if recipe.kind == "kinetic":
        if beat["role"] == "hook":
            # A ribbon + a kicker label gives frame one a shape to read.
            draw.polygon(
                [(0, H * 0.255), (W, H * 0.225), (W, H * 0.232), (0, H * 0.262)],
                fill=(*accent, 220),
            )
            kicker = plan.get("hook_name", "")
            if kicker:
                pill = draw_pill(
                    draw,
                    kicker,
                    (W - SAFE_SIDE_PX - 26, int(H * 0.285)),
                    load_font(40, "semibold"),
                    fill=(*accent, 255),
                    text_fill=(255, 255, 255),
                    anchor="ra",
                )
                # The headline starts below the kicker, never behind it: drawing
                # both from fixed percentages put the first line of the hook
                # under the pill (measured on a rendered frame).
                box = (box[0], max(box[1], pill[3] + 34), box[2], box[3])
        fill, stroke = _type_colors(recipe.palette)
        font, _ = fit_font(
            line, box[2] - box[0], max_lines=4, start_size=116, weight="black",
            display=True, max_height=box[3] - box[1],
        )
        draw_block(draw, line, box, font, fill=fill, align="right", stroke_width=7, stroke_fill=stroke)

    elif recipe.kind in ("product", "demo", "zoom"):
        fill, stroke = _type_colors(recipe.palette)
        font, _ = fit_font(
            line, box[2] - box[0], max_lines=2, start_size=92, weight="bold",
            display=True, max_height=box[3] - box[1] - 60,
        )
        used = draw_block(draw, line, box, font, fill=fill, align="right", stroke_width=6, stroke_fill=stroke)
        benefit = plan["facts"].get("benefit", "")
        if benefit and beat["role"] in ("solution", "demo", "result"):
            sfont, _ = fit_font(benefit, box[2] - box[0], max_lines=1, start_size=46, weight="semibold")
            draw_block(
                draw,
                benefit,
                (box[0], box[1] + used + 18, box[2], box[3] + 40),
                sfont,
                fill=(*accent, 255),
                align="right",
            )

    elif recipe.kind == "price":
        card = (int(W * 0.055), int(H * 0.27), int(W * 0.945), int(H * 0.67))
        draw.rounded_rectangle(card, radius=46, fill=(11, 13, 19, 238), outline=(*gold, 255), width=6)
        value = f"{plan['facts'].get('price', '')} {plan['facts'].get('currency', '')}".strip()
        inner = card[2] - card[0] - 80
        value_box = (card[0] + 40, card[1] + 46, card[2] - 40, card[1] + 300)
        pfont, _ = fit_font(
            value, inner, max_lines=1, start_size=190, weight="black", display=True,
            max_height=value_box[3] - value_box[1],
        )
        draw_block(draw, value, value_box, pfont, fill=(*gold, 255), align="center")
        label_box = (card[0] + 50, card[1] + 330, card[2] - 50, card[3] - 26)
        lfont, _ = fit_font(
            line, inner - 20, max_lines=3, start_size=54, weight="semibold",
            max_height=label_box[3] - label_box[1],
        )
        draw_block(draw, line, label_box, lfont, fill=(255, 255, 255, 255), align="center")

    elif recipe.kind == "comparison":
        split = W // 2
        top = SAFE_TOP_PX + 40
        draw.rectangle((0, top, split - 10, int(H * 0.50)), fill=(126, 26, 26, 120))
        draw.rectangle((split + 10, top, W, int(H * 0.50)), fill=(22, 120, 74, 120))
        head = load_font(44, "bold", display=True)
        draw_pill(draw, "القديم", (split - 40, top + 26), head, fill=(152, 32, 32, 255),
                  text_fill=(255, 255, 255), anchor="ra")
        draw_pill(draw, "هذا", (split + 40, top + 26), head, fill=(*mint, 255),
                  text_fill=(6, 22, 14), anchor="la")
        fill, stroke = _type_colors(recipe.palette)
        font, _ = fit_font(
            line, box[2] - box[0], max_lines=4, start_size=60, weight="bold",
            max_height=box[3] - box[1],
        )
        draw_block(draw, line, box, font, fill=fill, align="center", stroke_width=6, stroke_fill=stroke)

    elif recipe.kind == "cta":
        box = (SAFE_SIDE_PX + 20, int(H * 0.28), W - SAFE_SIDE_PX - 20, int(H * 0.56))
        fill, stroke = _type_colors(recipe.palette)
        font, _ = fit_font(
            line, box[2] - box[0], max_lines=4, start_size=112, weight="black",
            display=True, max_height=box[3] - box[1],
        )
        draw_block(draw, line, box, font, fill=fill, align="center", stroke_width=7, stroke_fill=stroke)
        keyword = plan["facts"].get("keyword", "")
        if keyword:
            draw_pill(
                draw,
                f"اكتب: {keyword}",
                (W // 2, int(H * 0.635)),
                load_font(56, "black", display=True),
                fill=(*gold, 255),
                text_fill=(14, 10, 0),
                anchor="ma",
                padding=(38, 20),
                radius=32,
            )
        draw_block(
            draw,
            brand.cta,
            (SAFE_SIDE_PX, int(H * 0.71), W - SAFE_SIDE_PX, H - SAFE_BOTTOM_PX + 80),
            load_font(50, "semibold"),
            fill=(*accent, 255),
            align="center",
            stroke_width=5,
            stroke_fill=(0, 0, 0, 150),
        )

    _brand_chip(draw, brand)
    _progress(draw, recipe.index, accent, total=max(len(plan.get("shots") or plan.get("beats") or []), 1))
    return canvas


# --- composition ------------------------------------------------------------

_MOTION_CYCLE = ["kenburns_in", "pan_left", "kenburns_out", "push_in", "drift", "tilt"]


def photos_for_beats(photos: list[str], beat_count: int) -> list[Optional[str]]:
    """Assign photos so the same image never appears twice in a row."""
    if not photos:
        return [None] * beat_count
    if len(photos) == 1:
        return [photos[0]] * beat_count
    out: list[Optional[str]] = []
    for i in range(beat_count):
        candidate = photos[i % len(photos)]
        if out and candidate == out[-1]:
            candidate = photos[(i + 1) % len(photos)]
        out.append(candidate)
    return out


def _transition_for(index: int) -> str:
    cycle = ["cut", "whip", "cut", "flash", "slide", "cut", "whip"]
    return cycle[index % len(cycle)]


def build_recipes(plan: dict[str, Any], brand: BrandKit) -> list[FrameRecipe]:
    """One recipe per *shot* (visual cut), carrying its parent beat for text.

    Two minutes of video is ~25-35 shots. Each shot gets its own motion so the
    picture never sits still, while the Arabic headline comes from the beat it
    belongs to (the sentence the voice is saying at that moment).
    """
    from montage_dz.creative import PALETTE_PRESETS

    palette = dict(PALETTE_PRESETS.get(plan["palette_id"], PALETTE_PRESETS["night_neon"]))
    accent = brand.color(palette.get("accent_key", "accent"))
    beats = plan["beats"]
    shots = plan.get("shots")
    if not shots:
        # Back-compat for a hand-written plan without shots.
        photos = photos_for_beats(plan.get("photos") or [], len(beats))
        shots = [
            {"index": i, "beat_index": b["index"], "role": b["role"], "kind": b["kind"],
             "seconds": b["seconds"], "photo": photos[i], "motion": None,
             "transition": _transition_for(i)}
            for i, b in enumerate(beats)
        ]

    recipes: list[FrameRecipe] = []
    for i, shot in enumerate(shots):
        beat = beats[shot["beat_index"]]
        visual = beat.get("visual") or {}
        motion = shot.get("motion") or visual.get("motion") or _MOTION_CYCLE[i % len(_MOTION_CYCLE)]
        recipes.append(
            FrameRecipe(
                index=shot["index"],
                beat_index=shot["beat_index"],
                role=beat["role"],
                kind=beat["kind"],
                seconds=float(shot["seconds"]),
                photo=shot.get("photo") or (plan.get("photos") or [None])[0],
                motion=motion,
                scale=float(visual.get("scale", 1.12)),
                palette=palette,
                accent=accent,
                transition=shot.get("transition", _transition_for(i)),
                caption_style=plan.get("caption_style", "pill_bottom"),
            )
        )
    return recipes


def render_beat_frame(recipe: FrameRecipe, beat: dict[str, Any], brand: BrandKit, plan: dict[str, Any]) -> Image.Image:
    """Fully composited still for one beat (previews, contact sheets, QA)."""
    canvas = build_backdrop(recipe, brand).convert("RGBA")
    card = build_card(recipe)
    rect = card_rect(recipe.kind)
    if card is not None and rect is not None:
        x, y, w, h = rect
        shadow = Image.new("RGBA", (w + 90, h + 90), (0, 0, 0, 0))
        ImageDraw.Draw(shadow).rounded_rectangle((45, 45, w + 45, h + 45), radius=50, fill=(0, 0, 0, 140))
        canvas.alpha_composite(shadow.filter(ImageFilter.GaussianBlur(24)), (x - 45, y - 45))
        canvas.alpha_composite(card, (x, y))
    canvas = Image.alpha_composite(canvas, build_overlay(recipe, beat, brand, plan))
    return canvas.convert("RGB")


# --- captions ---------------------------------------------------------------

def caption_overlay_rgba(text: str, style: str, accent: str, index: int) -> Optional[Image.Image]:
    """One caption cue as a transparent RGBA layer (burned by the renderer)."""
    if not text.strip():
        return None
    canvas = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(canvas)
    accent_rgb = hex_to_rgb(accent)
    bottom = H - SAFE_BOTTOM_PX - 26

    if style == "kufi_top":
        font = load_font(50, "bold", display=True)
        draw_block(draw, text, (SAFE_SIDE_PX, SAFE_TOP_PX + 80, W - SAFE_SIDE_PX, SAFE_TOP_PX + 250),
                   font, fill=(255, 255, 255), align="center", stroke_width=7, stroke_fill=(0, 0, 0, 210))
    elif style == "word_pop":
        font = load_font(82, "black", display=True)
        draw_block(draw, text, (SAFE_SIDE_PX + 20, bottom - 210, W - SAFE_SIDE_PX - 20, bottom),
                   font, fill=(255, 255, 255), align="center", stroke_width=11, stroke_fill=(0, 0, 0, 230))
    elif style == "outline_center":
        # Keep this style inside the reserved caption band (never over a headline).
        font, _ = fit_font(text, W - 170, max_lines=2, start_size=70, weight="black", display=True)
        band_top = bottom - 330
        draw_block(draw, text, (SAFE_SIDE_PX, band_top, W - SAFE_SIDE_PX, bottom - 10),
                   font, fill=(255, 255, 255, 245), align="center", stroke_width=9, stroke_fill=(0, 0, 0, 205))
    elif style == "price_tag":
        draw_pill(draw, text, (W - SAFE_SIDE_PX, bottom - 40), load_font(44, "bold"),
                  fill=(*accent_rgb, 240), text_fill=(255, 255, 255), anchor="ra")
    else:  # pill_bottom
        font, _ = fit_font(text, W - 2 * SAFE_SIDE_PX - 110, max_lines=2, start_size=54, weight="bold")
        draw_pill_block(
            draw, text, (W // 2, bottom - 6), font,
            fill=(12, 14, 20, 224), text_fill=(255, 255, 255),
            max_width=W - 2 * SAFE_SIDE_PX, padding=(38, 20), radius=28,
        )
    return canvas


def caption_overlay(canvas: Image.Image, text: str, style: str, accent: str, index: int) -> Image.Image:
    overlay = caption_overlay_rgba(text, style, accent, index)
    if overlay is None:
        return canvas
    return Image.alpha_composite(canvas.convert("RGBA"), overlay).convert("RGB")
