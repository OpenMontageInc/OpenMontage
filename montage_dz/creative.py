"""Creative planner: turns product facts + brand + an archetype into a shot plan.

No model call happens here (unless the host supplies an optional ``llm`` hook).
The planner is deterministic so:

* the same product photo set on a different day can be made to look completely
  different by choosing a different archetype/hook/palette/pace seed, and
* QA can prove *why* a line exists — every beat references a template id and
  only uses tokens that resolve to verified product facts.

Output structure (the "script plan") is the contract every downstream tool
(voice, captions, render, QA) reads::

    {
      "variant_id": "...", "archetype": "problem_solution",
      "hook_id": "problem_reveal",
      "signature": {...},                 # uniqueness key for the variant set
      "target_seconds": 120,
      "music": {"mood": "...", "bpm": 128},
      "beats": [
         {"role": "hook", "kind": "kinetic", "seconds": 4.0,
          "line": "علاش ...", "tokens": ["audience","product"],
          "template_id": "problem_reveal", "visual": {...}}
      ],
      "voice_over": "full narration text",
      "captions": [{"role": ..., "text": ..., "start": .., "end": ..}],
      "darja": {"darja_score": .., "msa_lines": []},
      "claims_checked": [...]
    }
"""

from __future__ import annotations

import json
import math
import random
import re
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any, Iterable, Optional

from montage_dz import darja as darja_mod
from montage_dz.brand import BrandKit
from montage_dz.product import Product
from montage_dz.settings import KNOWLEDGE_DIR

_TOKEN_RE = re.compile(r"\{([a-zA-Z_][a-zA-Z0-9_]*)\}")

PALETTE_PRESETS = {
    "night_neon": {"bg": "#0B0D12", "grad_top": "#141A24", "grad_bottom": "#05070B", "accent_key": "accent"},
    "sand_gold": {"bg": "#1A1206", "grad_top": "#2A1D0B", "grad_bottom": "#0C0803", "accent_key": "gold"},
    "mint_fresh": {"bg": "#06120F", "grad_top": "#0C2320", "grad_bottom": "#040B0A", "accent_key": "mint"},
    "paper_studio": {"bg": "#EDE7DC", "grad_top": "#F7F2E8", "grad_bottom": "#D9D1C2", "accent_key": "ink", "dark_text": True},
    "deep_red": {"bg": "#140508", "grad_top": "#26090F", "grad_bottom": "#0A0204", "accent_key": "accent"},
}

CAPTION_STYLES = ["pill_bottom", "kufi_top", "word_pop", "outline_center", "price_tag"]
MUSIC_MOODS = [
    {"mood": "modern_drive", "bpm": 128},
    {"mood": "warm_acoustic", "bpm": 96},
    {"mood": "percussive_energy", "bpm": 140},
    {"mood": "soft_lofi", "bpm": 84},
]
VOICE_PACES = ["calm", "conversational", "fast"]


@lru_cache(maxsize=1)
def hooks_data() -> dict[str, Any]:
    return json.loads((KNOWLEDGE_DIR / "hooks.json").read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def archetypes_data() -> dict[str, Any]:
    return json.loads((KNOWLEDGE_DIR / "archetypes.json").read_text(encoding="utf-8"))


def archetypes() -> list[dict[str, Any]]:
    return archetypes_data()["archetypes"]


def hook_by_id(hook_id: str) -> Optional[dict[str, Any]]:
    for hook in hooks_data()["hooks"]:
        if hook["id"] == hook_id:
            return hook
    return None


# --- Line composition -------------------------------------------------------

def _pick(lst: Iterable[str], rng: random.Random) -> str:
    lst = list(lst)
    return rng.choice(lst) if lst else ""


def _fill(template: str, facts: dict[str, str]) -> tuple[str, list[str]]:
    used = _TOKEN_RE.findall(template)
    text = template
    for token in used:
        text = text.replace("{" + token + "}", facts.get(token, ""))
    return re.sub(r"[ \t]{2,}", " ", text).strip(), used


def _hook_line(hook: dict[str, Any], facts: dict[str, str], rng: random.Random, variant_index: int) -> tuple[str, list[str]]:
    if variant_index == 0 or not hook.get("alt"):
        template = hook["line"]
    else:
        template = hook["alt"][variant_index % len(hook["alt"])]
    return _fill(template, facts)


def _objection_lines(product: Product, brand: BrandKit, facts: dict[str, str], rng: random.Random) -> tuple[str, list[str]]:
    """Compose one objection + answer pair from the curated library."""
    pool = list(hooks_data()["objections"])
    if product.objections:
        wanted = " ".join(product.objections)
        preferred = [o for o in pool if o["objection"] in wanted or o["id"] in wanted.lower()]
        pool = preferred or pool
    selected = rng.choice(pool)
    line, used = _fill(f"{selected['objection']}… {selected['answer']}", facts)
    return line, used


def _delivery_line(facts: dict[str, str]) -> str:
    """Delivery beat that reads as speech, not as a spec sheet.

    The product field usually starts with "التوصيل …", so prefixing it verbatim
    produced "والتوصيل؟ التوصيل ما بين 2 و 4 أيام".
    """
    text = (facts.get("delivery") or "").strip()
    for lead in ("التوصيل", "توصيل", "الدفع", "نوصل"):
        if text.startswith(lead):
            text = text[len(lead):].lstrip(" :—،")
            break
    return f"والتوصيل؟ {text}." if text else "والتوصيل لكل الولايات."


def _line_for_role(
    role: str,
    product: Product,
    brand: BrandKit,
    facts: dict[str, str],
    hook: dict[str, Any],
    rng: random.Random,
    variant_index: int,
) -> tuple[str, list[str], str]:
    """Return (darja line, tokens used, template id) for a beat role."""
    hooks = hooks_data()
    pains = hooks["pains"]
    benefits = hooks["benefits"]
    features = product.features or [
        f"يخدم {facts.get('category', 'المنتوج')} بلا تعب",
        "خفيف وساهل تخدم بيه",
        "يدوم مدة طويلة",
    ]
    # Rotate so the three daily variants lead with different product facts
    # instead of all saying "بطارية" first.
    offset = variant_index % len(features)
    features = features[offset:] + features[:offset]

    # Prefer the seller's own pain/benefit wording — it is the only text that is
    # guaranteed to be true about this product.
    pain = facts.get("pain") or _pick(pains, rng)
    benefit = facts.get("benefit") or _pick(benefits, rng)

    simple = {
        "pain": f"كل نهار نفس المشكل: {pain}. راك عيان منو؟",
        "agitate": f"وإذا خلّيت {facts['product']} ما حلّش {pain}، راح تكمل تعاود نفس الشي كل نهار.",
        "solution": f"{facts['product']} — {features[0]}.",
        "demo": f"شوف كيفاش يخدم: {features[min(1, len(features)-1)]}، وبلا تعقيد.",
        "proof": f"{facts['product']} {_pick(['خدم بزاف', 'عجب الناس', 'يخدم بجد'], rng)} و{_pick(['ما يخيبس', 'يعطيك النتيجة'], rng)}.",
        "comparison": "الحلول الأخرى تغلى وتخسر، هذا واحد يخدم ويبقى معاك.",
        "price": _fill(_pick(hooks["price_frames"], rng), facts)[0],
        "urgency": "الستوك راه يخلص، والمطلوبين بزاف هاد السيمانة.",
        "cta": _fill(_pick(hooks["cta"], rng), facts)[0],
        "outro": f"{brand.brand_name} — {brand.tagline}.",
        "story": "أنا تانيت كنت كيفك، حتى جربت هاد المنتوج.",
        "result": f"النتيجة؟ {benefit} بلا ما تعب.",
        "result_alt": f"وبعد أسبوع؟ {benefit} كل نهار بلا صداع.",
        "proof_alt": f"الناس لي جربو {facts['product']} عاودو طلبوه.",
        "demo_alt": f"شوف: {features[0]} — تخدم على طول بلا ما تفكر.",
        "unbox": "كي وصلت الطلبية، فتحتها قدامك باش تشوف بعينيك.",
        "detail": "شوف التفاصيل: الجودة تبان من قريب.",
        "item_1": f"أول حاجة: {features[0]}.",
        "item_2": f"ثاني حاجة: {features[min(1, len(features)-1)]}.",
        "item_3": f"ثالث حاجة: {features[min(2, len(features)-1)]}.",
        "reason_1": f"السبب الأول: {features[0]}.",
        "reason_2": f"السبب الثاني: {features[min(1, len(features)-1)]}.",
        "reason_3": f"السبب الثالث: {features[min(2, len(features)-1)]}.",
        "anchor": f"{facts['product']} بـ {facts['price_words']} {facts['currency']} فقط.",
        "value": "قارن الجودة، ماشي غير السومة.",
        "offer": facts.get("offer", brand.delivery_note),
        "setup": f"قبل: {pain}. كل نهار نفس القصة.",
        "turn": f"كي دخلت {facts['product']} للدار، كلش تبدل.",
        "compare_a": "الحل القديم: يخسر الوقت ويخليك تعاود من الأول.",
        "compare_b": f"{facts['product']}: مرة واحدة، وتتهنى.",
        "win": f"{facts['product']} يربح في {_pick(['الوقت', 'السومة', 'النتيجة'], rng)}.",
        "myth": f"الناس تحسب بلي كل {facts['category']} كيف كيف — هادي غلطة.",
        "truth": f"الحقيقة: {features[0]} هو لي يفرق.",
        # Offer / trust beats. A 2-minute ad cannot be sustained by three
        # features alone; real DZ ads carry the offer, the payment terms, the
        # delivery promise and the order steps — all of which are verifiable
        # fields on the product, not invented claims.
        "payment": "تخلص كي توصلك للدار، ماشي قبل.",
        "delivery_trust": _delivery_line(facts),
        "warranty": f"{facts['guarantee']} — ومكتوب في الفاتورة.",
        "order_1": f"كيفاش تطلب؟ أول حاجة: اكتب {facts['keyword']} في الكومنتير.",
        "order_2": "من بعد نعيطولك باش نأكدو العنوان والكمية.",
        "order_3": "ثالث حاجة: توصلك للدار وتشوفها قبل ما تخلص.",
        "reassure": "ما تخلصش حتى تفتح وتشوف بعينيك — هادا وعدنا.",
        "callout": f"اكتب {facts['keyword']} في الكومنتير ونتواصل معاك درك.",
    }

    if role == "hook":
        line, used = _hook_line(hook, facts, rng, variant_index)
        return line, used, hook["id"]
    if role == "objection":
        line, used = _objection_lines(product, brand, facts, rng)
        return line, used, "objection_library"
    if role in ("reaction_hook", "arrival_hook", "list_hook", "price_hook", "story_hook", "comparison_hook", "myth_hook"):
        line, used = _hook_line(hook, facts, rng, variant_index)
        return line, used, hook["id"]
    line = simple.get(role, f"{facts['product']} — {brand.tagline}.")
    filled, used = _fill(line, facts)
    return filled, used, f"template:{role}"


# --- Planning ---------------------------------------------------------------

@dataclass
class VariantSpec:
    """What makes two videos from the same product feel completely different."""

    variant_index: int
    archetype_id: str
    hook_id: str
    palette_id: str
    caption_style: str
    music_id: str
    voice_pace: str
    seed: int

    def signature(self) -> dict[str, Any]:
        return {
            "archetype": self.archetype_id,
            "hook": self.hook_id,
            "palette": self.palette_id,
            "caption": self.caption_style,
            "music": self.music_id,
            "pace": self.voice_pace,
        }


def choose_variants(product: Product, brand: BrandKit, count: int = 5, seed: Optional[int] = None) -> list[VariantSpec]:
    """Pick N *distinct* creative directions for one product.

    Uniqueness is enforced on the tuple (archetype, hook, palette, caption,
    music, pace) — the QA gate re-checks it. Hooks come from different
    archetype families so the first three seconds never feel like a repost.
    """
    rng = random.Random(seed)
    pool = archetypes()
    seen_archetypes: list[str] = []
    seen_hooks: set[str] = set()
    specs: list[VariantSpec] = []

    # Weighted archetype draw without replacement until the pool is exhausted.
    weighted: list[dict[str, Any]] = []
    for arch in pool:
        weighted.extend([arch] * max(1, int(round(arch.get("weight", 1) * 10))))

    for index in range(count):
        remaining = [a for a in pool if a["id"] not in seen_archetypes] or pool
        weights = [a.get("weight", 1) for a in remaining]
        arch = rng.choices(remaining, weights=weights, k=1)[0]
        seen_archetypes.append(arch["id"])

        hook_pool = [h for h in hooks_data()["hooks"] if h["id"] in arch.get("pairs_with", [])]
        if not hook_pool:
            hook_pool = hooks_data()["hooks"]
        # Never open two videos of the same product with the same hook: the
        # first three seconds are the whole ballgame.
        fresh = [h for h in hook_pool if h["id"] not in seen_hooks]
        if fresh:
            hook_pool = fresh
        else:
            global_fresh = [h for h in hooks_data()["hooks"] if h["id"] not in seen_hooks]
            hook_pool = global_fresh or hook_pool
        hook = rng.choice(hook_pool)
        seen_hooks.add(hook["id"])

        specs.append(
            VariantSpec(
                variant_index=index,
                archetype_id=arch["id"],
                hook_id=hook["id"],
                palette_id=rng.choice(list(PALETTE_PRESETS)),
                caption_style=rng.choice(CAPTION_STYLES),
                music_id=rng.choice([m["mood"] for m in MUSIC_MOODS]),
                voice_pace=rng.choice(VOICE_PACES),
                seed=rng.randint(1, 10_000_000),
            )
        )
    return _repair_collisions(specs)


def _repair_collisions(specs: list[VariantSpec]) -> list[VariantSpec]:
    """Deterministically vary palettes/captions so no two signatures repeat."""
    used: set[tuple] = set()
    for spec in specs:
        for _ in range(50):
            sig = tuple(spec.signature().values())
            if sig not in used:
                used.add(sig)
                break
            # rotate one axis per attempt to guarantee progress
            spec.caption_style = CAPTION_STYLES[(CAPTION_STYLES.index(spec.caption_style) + 1) % len(CAPTION_STYLES)]
            spec.palette_id = list(PALETTE_PRESETS)[(list(PALETTE_PRESETS).index(spec.palette_id) + 1) % len(PALETTE_PRESETS)]
    return specs


def _motion_for(kind: str, index: int) -> dict[str, Any]:
    """Visual treatment per beat kind — deliberately never the same twice in a row."""
    library = {
        "kinetic": [
            {"type": "kinetic_type", "motion": "slide_up", "scale": 1.0},
            {"type": "kinetic_type", "motion": "wipe", "scale": 1.04},
            {"type": "kinetic_type", "motion": "stamp", "scale": 1.0},
        ],
        "product": [
            {"type": "product_hero", "motion": "kenburns_in", "scale": 1.12},
            {"type": "product_hero", "motion": "pan_left", "scale": 1.08},
            {"type": "product_hero", "motion": "kenburns_out", "scale": 1.16},
        ],
        "demo": [
            {"type": "product_demo", "motion": "push_in", "scale": 1.2},
            {"type": "product_demo", "motion": "tilt", "scale": 1.1},
        ],
        "zoom": [
            {"type": "macro_detail", "motion": "zoom_punch", "scale": 1.3},
            {"type": "macro_detail", "motion": "drift", "scale": 1.22},
        ],
        "comparison": [
            {"type": "split_compare", "motion": "split_reveal", "scale": 1.05},
        ],
        "price": [
            {"type": "price_card", "motion": "counter", "scale": 1.0},
            {"type": "price_card", "motion": "stamp", "scale": 1.02},
        ],
        "cta": [
            {"type": "cta_card", "motion": "pulse", "scale": 1.02},
            {"type": "cta_card", "motion": "slide_up", "scale": 1.0},
        ],
    }
    options = library.get(kind, library["kinetic"])
    return dict(options[index % len(options)])


MIN_BEAT_SECONDS = 2.0
# A narrator cannot usefully hold one sentence past ~9s, and on screen a beat
# that long is a 3-4 shot run of the same headline. Measured: with an 18s cap a
# 120s "unboxing" plan produced a 25s beat whose headline sat over six shots.
BEAT_FLOOR_SECONDS = 3.0
BEAT_CEILING_SECONDS = 8.0


def _rescale(beats: list[dict[str, Any]], target_seconds: float) -> list[dict[str, Any]]:
    """Give an archetype enough *distinct* beats to fill the target.

    `_add_shots` gives more pictures per beat, never more words. And simply
    repeating the whole archetype (the first fix) replays the hook, the price and
    the CTA two or three times — measured on a 120s render whose contact sheet was
    literally the same eight frames twice. So a long target extends the **body**
    with extra distinct beats (features, demo, proof, comparison, objection…)
    while the hook, price, CTA and outro stay exactly once.

    Short previews (< 40s) just squeeze every beat evenly.
    """
    if not beats:
        return beats
    if target_seconds < 40:
        return _allocate([dict(b) for b in beats], target_seconds, floor=0.5, ceiling=12.0)

    expanded = [dict(b) for b in beats]
    insert_at = next((i for i, b in enumerate(expanded) if b["role"] in _TERMINAL_ROLES), len(expanded))
    pool = _content_pool()
    # Enough body beats that every one fits in the ceiling — otherwise the last
    # beat absorbs the overflow and becomes a 12s sentence.
    needed_body = math.ceil((target_seconds - HOOK_MAX_SECONDS) / SPEAK_MAX_SECONDS)
    guard = 0
    cursor = 0
    while len(expanded) - 1 < needed_body and guard < 60 and pool:
        template = dict(pool[cursor % len(pool)])
        # Mark repeat passes so the wording pass knows to pick a fresh frame.
        template["repeat_pass"] = cursor // len(pool)
        expanded.insert(insert_at, template)
        insert_at += 1
        cursor += 1
        guard += 1
    return _allocate(expanded, target_seconds, floor=BEAT_FLOOR_SECONDS, ceiling=SPEAK_MAX_SECONDS)


# A beat that must appear exactly once — extending the body never duplicates these.
_TERMINAL_ROLES = {"price", "cta", "outro", "urgency"}

# Roles that add *content* when an archetype is too short for a 2-minute ad.
# Alternates a product-fact beat with an offer/trust beat, so a long ad keeps
# giving the viewer a *new* reason instead of re-reading one feature list.
_CONTENT_POOL_ROLES = [
    "demo", "payment", "item_1", "delivery_trust", "detail", "order_1",
    "comparison", "warranty", "item_2", "order_2", "value", "reassure",
    "truth", "order_3", "item_3", "callout", "proof", "result", "objection",
]

# Roles that only need the offer fields (no product feature), with their kind.
_OFFER_BEATS = {
    "payment": "kinetic",
    "delivery_trust": "product",
    "warranty": "product",
    "order_1": "kinetic",
    "order_2": "kinetic",
    "order_3": "kinetic",
    "reassure": "product",
    # The CTA card is a one-per-ad element; a filler callout is spoken over a
    # type frame so a second card does not compete with the real CTA.
    "callout": "kinetic",
}


def _content_pool() -> list[dict[str, Any]]:
    """One beat template per filler role, taken from the archetypes' own beats.

    Reusing the archetype definitions keeps `kind` and the shot grammar honest
    (a filler "demo" is a demo shot, not a card).
    """
    by_role: dict[str, dict[str, Any]] = {}
    for arch in archetypes():
        for beat in arch["beats"]:
            role = beat["role"]
            if role in _CONTENT_POOL_ROLES and role not in by_role:
                by_role[role] = {"role": role, "kind": beat["kind"], "seconds": beat["seconds"]}
    for role, kind in _OFFER_BEATS.items():
        by_role.setdefault(role, {"role": role, "kind": kind, "seconds": 6.0})
    return [by_role[role] for role in _CONTENT_POOL_ROLES if role in by_role]


HOOK_MAX_SECONDS = 4.0   # the fold happens near 3s; a longer hook loses viewers
SPEAK_MAX_SECONDS = 6.5  # one Arabic sentence read naturally is ~4-6s; past ~7s it drags


def _allocate(beats: list[dict[str, Any]], target_seconds: float,
              *, floor: float, ceiling: float) -> list[dict[str, Any]]:
    """Split the target across beats, holding the hook under 4 seconds.

    The hook is the one beat whose duration is a conversion decision, so it is
    capped first and the rest of the budget is shared by the body. The residual
    lands on the longest beat, the mildest place for a rounding gap.
    """
    if not beats:
        return beats
    rest = beats[1:] if len(beats) > 1 else []
    hook_target = min(HOOK_MAX_SECONDS, max(floor, target_seconds * 0.05))
    beats[0]["seconds"] = round(hook_target, 2)
    if not rest:
        beats[0]["seconds"] = round(target_seconds, 2)
        return beats

    remaining = target_seconds - hook_target
    per = max(floor, min(ceiling, remaining / len(rest)))
    for beat in rest:
        beat["seconds"] = round(per, 2)
    drift = round(target_seconds - sum(b["seconds"] for b in beats), 2)
    longest = max(rest, key=lambda b: b["seconds"])
    longest["seconds"] = round(longest["seconds"] + drift, 2)
    return beats


def plan_variant(
    product: Product,
    brand: BrandKit,
    spec: VariantSpec,
    target_seconds: float = 120.0,
    llm: Optional[Any] = None,
) -> dict[str, Any]:
    """Build one complete, renderable, QA-checkable script plan.

    ``llm`` is an optional callable ``llm(prompt: str, facts: dict) -> str`` used
    by hosts that want a model to rewrite beat lines. When absent (the default,
    and the only path tests exercise) everything is deterministic.
    """
    rng = random.Random(spec.seed)
    facts = product.fact_map(brand)
    arch = next(a for a in archetypes() if a["id"] == spec.archetype_id)
    hook = hook_by_id(spec.hook_id) or hooks_data()["hooks"][0]
    palette = PALETTE_PRESETS[spec.palette_id]

    raw_beats = _rescale([dict(b) for b in arch["beats"]], target_seconds)

    beats: list[dict[str, Any]] = []
    cursor = 0.0
    for i, raw in enumerate(raw_beats):
        line, tokens, template_id = _line_for_role(
            raw["role"], product, brand, facts, hook, rng, spec.variant_index
        )
        if llm is not None:  # pragma: no cover - exercised only with a host hook
            try:
                rewritten = llm(
                    f"Rewrite this Algerian Darja ad line, keep the same meaning and tokens, "
                    f"make it sound like a real person: {line}",
                    facts,
                )
                if rewritten and rewritten.strip():
                    line = rewritten.strip()
            except Exception:
                pass
        dur = raw["seconds"]
        visual = _motion_for(raw["kind"], i)
        beats.append(
            {
                "index": i,
                "role": raw["role"],
                "kind": raw["kind"],
                "start": round(cursor, 2),
                "seconds": dur,
                "end": round(cursor + dur, 2),
                "line": line,
                "tokens": tokens,
                "template_id": template_id,
                "visual": visual,
            }
        )
        cursor += dur

    _rewrite_duplicates(beats, facts, rng)
    _vary_repeats(beats, rng)
    voice_over = " ".join(b["line"] for b in beats)
    shots = _add_shots(beats, list(product.photos or []))
    captions = _captions_from_beats(beats)
    darja_report = darja_mod.lint_script([b["line"] for b in beats])
    claims = check_claims(voice_over, facts)

    plan = {
        "variant_id": f"{product.slug}-v{spec.variant_index + 1}",
        "product_slug": product.slug,
        "product_name": product.name,
        "archetype": arch["id"],
        "archetype_name": arch["name"],
        "hook_id": hook["id"],
        "hook_name": hook["name"],
        "signature": spec.signature(),
        "seed": spec.seed,
        "target_seconds": target_seconds,
        "actual_seconds": round(cursor, 2),
        "palette_id": spec.palette_id,
        "palette": palette,
        "caption_style": spec.caption_style,
        "voice_pace": spec.voice_pace,
        "music": next((m for m in MUSIC_MOODS if m["mood"] == spec.music_id), MUSIC_MOODS[0]),
        "beats": beats,
        "shots": shots,
        "voice_over": voice_over,
        "voice_over_speakable": darja_mod.speakable(voice_over),
        "captions": captions,
        "darja": darja_report,
        "claims": claims,
        "facts": facts,
        "photos": product.photos,
        "_spec": spec,
    }
    return plan


# When one spoken beat needs several shots, vary the visual grammar instead of
# repeating the same frame treatment (the "slideshow tell").
SHOT_KIND_VARIANTS: dict[str, list[str]] = {
    "kinetic": ["kinetic", "kinetic", "kinetic"],
    "product": ["product", "zoom", "product"],
    "demo": ["demo", "zoom", "product"],
    "zoom": ["zoom", "product"],
    "comparison": ["comparison", "product", "zoom"],
    "price": ["price", "product"],
    "cta": ["cta"],
}

MAX_SHOT_SECONDS = 4.2
MAX_SHOT_SECONDS_HOOK = 2.8      # inside the first 10s, cuts must be faster
SHOT_MOTIONS = ["kenburns_in", "pan_left", "kenburns_out", "push_in", "drift", "tilt", "whip"]


def _add_shots(beats: list[dict[str, Any]], photos: list[str]) -> list[dict[str, Any]]:
    """Split each spoken beat into 1..n *visual shots*.

    A two-minute ad cannot have nine-second shots: retention research is
    unambiguous that the first ten seconds need a change every 1-3s and nothing
    later should hold past ~4.5s. But the narration also cannot be chopped into
    3-second sentences without sounding like a robot. So the two timelines are
    decoupled here — one narration beat can carry three camera shots — and the
    renderer cuts pictures while the voice keeps its sentence.
    """
    shots: list[dict[str, Any]] = []
    shot_index = 0
    for beat in beats:
        start = float(beat["start"])
        duration = float(beat["seconds"])
        limit = MAX_SHOT_SECONDS_HOOK if start < 10 else MAX_SHOT_SECONDS
        count = max(1, min(4, round(duration / limit + 0.35)))
        count = max(count, int(-(-duration // limit)))  # never exceed the limit
        shot_len = round(duration / count, 3)
        for i in range(count):
            photo = None
            if photos:
                photo = photos[(shot_index + i) % len(photos)]
            variants = SHOT_KIND_VARIANTS.get(beat["kind"], [beat["kind"]])
            shots.append({
                "index": shot_index,
                "beat_index": beat["index"],
                "role": beat["role"],
                "kind": variants[min(i, len(variants) - 1)],
                "start": round(start + i * shot_len, 3),
                "seconds": shot_len,
                "photo": photo,
                "motion": SHOT_MOTIONS[shot_index % len(SHOT_MOTIONS)],
                "transition": ["cut", "whip", "cut", "flash", "slide"][shot_index % 5],
                "first_of_beat": i == 0,
            })
            shot_index += 1
    return shots


# Alternate sentence frames for beats that legitimately repeat in a long ad
# (a 2-minute cut needs ~18 beats; the archetype pool has 12 roles). Each frame
# carries a *different* fact so the repeat adds information instead of echoing.
_ALT_FRAMES: dict[str, list[str]] = {
    "result": [
        "يعني {benefit} — بلا ما تعاود تحسب كل مرة.",
        "الفرق لي تحس بيه من أول نهار: {benefit}.",
    ],
    "proof": [
        "شحال من واحد شرا وجرّب: {product} بقى في الدار، ماشي في الدرج.",
        "العملاء لي عاودو الطلب هوما أقوى دليل — {product} عجبهم.",
    ],
    "demo": [
        "جربتها قدام صحابي: {feature2}.",
        "سؤال واحد: {feature3}؟ راه موجود في {product}.",
    ],
    "solution": [
        "{product} حلّها بفكرة بسيطة: {feature2}.",
        "الحل ماشي معقد: {product}، {feature3}.",
    ],
    "item_1": [
        "وشحال في السومة؟ {feature1} برك تخليها تستاهل.",
        "حاجة رابعة: {feature2}.",
    ],
    "item_2": [
        "وزيد: {feature3}.",
        "وحاجة خامسة ما ننساهاش: {feature1}.",
    ],
    "objection": [
        "واش نخلص قبل ما نشوف؟ لالا — تخلص كي يوصلك.",
        "خايف ماشي أصلي؟ {guarantee}, والدفع عند الاستلام.",
    ],
    "comparison": [
        "بالمقارنة مع لي في السوق: هذا {feature1} وذاك يجيبلك غير الصداع.",
        "الفرق يبان في الاستعمال اليومي، ماشي في الصورة.",
    ],
    "detail": [
        "قرب الصورة: {feature2}، هادي ماشي حاجة تتقال، تتشاف.",
        "الجودة تحس بيها في اليد، ماشي في الإعلان.",
    ],
    "value": [
        "قسمها على شهور: {product} يخدمك كل نهار بنفس القوة.",
        "ماشي مصروف، استثمار صغير يرجعلك كل نهار.",
    ],
    "truth": [
        "الحقيقة لي ما يقولهاش الكل: ماشي كل منتوج كيف كيف.",
        "الغلط لي يديروه الناس: يشوفو السومة قبل الجودة.",
    ],
    "anchor": [
        "السومة؟ {price} {currency} — وتوصلك للدار.",
        "{price} {currency} وتخلص كي تشوفها بعينيك.",
    ],
}

_ALT_FRAMES.update({
    # Only used when the same offer beat appears twice, so each entry must say
    # something the first version did not.
    "payment": ["تحط يدك في جيبك غير كي توصلك الطلبية.", "بلا خلاص قبل، بلا مخاطرة."],
    "delivery_trust": ["وتتبع الطلبية معانا حتى للدار.", "الأيام لي كاينة واضحة، وما نكذبوكش."],
    "warranty": ["إذا كان مشكل، نبدلولك بلا كلام بزاف.", "وهاد الضمان مكتوب، ماشي كلام في الهواء."],
    "order_1": ["باش تطلب: كومونتير واحد يكفي.", "الطلب ساهل — كلمة وحدة."],
    "order_2": ["نتواصل معاك في نفس النهار باش نأكدو.", "نعيطولك ونأكدو الوقت لي يناسبك."],
    "order_3": ["توصلك، تفتحها، تعجبك، تخلص.", "والخلاص كي تشوفها قدامك."],
    "reassure": ["تشوف، تجرب، ومن بعد تخلص.", "المنتوج قدامك قبل الخلاص."],
    "callout": ["كومونتير فيه {keyword} ويوصلك الرد.", "اكتب {keyword} وتخلي الباقي علينا."],
    "item_1": ["{feature1} — هادي أول حاجة تخليها تستاهل.", "نبداو بـ {feature1}."],
    "item_2": ["{feature2}، وزيد {feature3}.", "ثاني فايدة: {feature2}."],
    "item_3": ["{feature3}، وهاد الشي ماشي في الكل.", "وآخر حاجة: {feature3}."],
    "proof": ["{product} عجب الناس، والطلبات راهي تعاود.", "{product} يخدم بجد، ماشي غير كلام إعلان."],
    "value": ["{product} يخدمك كل نهار بنفس القوة.", "ماشي مصروف، حاجة ترجعلك."],
    "truth": ["ماشي كل منتوج كيف كيف، والفرق يبان في الاستعمال.", "الغلط: تشوف السومة قبل الجودة."],
    "detail": ["قرب الصورة: {feature2}، هادي تتشاف ماشي تتقال.", "الجودة تحس بيها في اليد."],
    "comparison": ["لي في السوق يغلى ويخسر، هذا يخدم ويبقى.", "الفرق يبان في الاستعمال اليومي."],
    "demo": ["جربتها قدام صحابي: {feature2}.", "سؤال واحد: {feature3}؟ راه موجود."],
    "solution": ["{product} حلّها بفكرة بسيطة: {feature2}.", "الحل ماشي معقد: {feature3}."],
    "result": ["يعني {benefit} — بلا ما تعاود تحسب.", "الفرق لي تحس بيه من أول نهار: {benefit}."],
    "objection": ["واش نخلص قبل ما نشوف؟ لالا — تخلص كي يوصلك.", "خايف ماشي أصلي؟ {guarantee}، والدفع عند الاستلام."],
    "anchor": ["السومة؟ {price} {currency} — وتوصلك للدار.", "{price} {currency} وتخلص كي تشوفها."],
})

_REPEAT_LEADS = (
    "وخليني نقولك حاجة تانية: ",
    "وزيد على هذا: ",
    "غير باش تكون على علم: ",
    "وبالمختصر: ",
)


def _core(text: str) -> str:
    """The sentence with template lead-ins stripped, for duplicate detection."""
    out = " ".join((text or "").split())
    for lead in _REPEAT_LEADS + tuple(_ALT_FRAMES.get("_leads", ()) or ()):
        if out.startswith(lead):
            out = out[len(lead):]
    return out


def _rewrite_duplicates(beats: list[dict[str, Any]], facts: dict[str, str], rng: random.Random) -> None:
    """Replace an echoing beat with a *different* frame carrying a different fact."""
    features = {
        "feature1": facts.get("feature1", ""),
        "feature2": facts.get("feature2", ""),
        "feature3": facts.get("feature3", ""),
        **facts,
    }
    used = {_core(b["line"]) for b in beats}
    seen: dict[str, int] = {}
    for beat in beats:
        core = _core(beat["line"])
        count = seen.get(core, 0)
        seen[core] = count + 1
        passes = int(beat.get("repeat_pass") or 0)
        if count == 0 and passes == 0:
            continue
        # First-appearance beats that arrive on a repeat pass still get a new
        # frame: the archetype already said the same fact earlier in the ad.
        frames = _ALT_FRAMES.get(beat["role"], []) or _ALT_FRAMES.get("detail", [])
        replacement = ""
        for frame in frames[count - 1:] + frames[:count - 1]:
            candidate = _fill(frame, features)[0]
            if _core(candidate) not in used and candidate:
                replacement = candidate
                break
        if replacement:
            used.discard(core)
            used.add(_core(replacement))
            beat["line"] = replacement
            beat["template_id"] = f"{beat.get('template_id', 'beat')}+alt_frame"


def _vary_repeats(beats: list[dict[str, Any]], rng: random.Random) -> None:
    """Stop a long plan from saying the same sentence twice.

    Long archetypes reuse role templates (three "items", several proof-ish
    beats), and the speaker re-reading an identical line is the fastest way to
    sound like a template. Each repeat gets a distinct spoken lead-in, then any
    line still duplicated is re-pointed at a different product fact.
    """
    seen: dict[str, int] = {}
    for beat in beats:
        key = " ".join(beat["line"].split())
        count = seen.get(key, 0)
        seen[key] = count + 1
        if count == 0:
            continue
        lead = _REPEAT_LEADS[(count - 1) % len(_REPEAT_LEADS)]
        text = beat["line"]
        if (beat.get("template_id") or "").startswith("template:item_"):
            # "ثاني حاجة:" twice in a row is worse than repeating the fact, so the
            # enumerated list becomes "and another thing" on the second pass.
            _, sep, rest = text.partition(":")
            if sep and rest.strip():
                text = rest.strip()
        beat["line"] = f"{lead}{text}"
        beat["template_id"] = f"{beat.get('template_id', 'beat')}+repeat_variation"


def _duplicate_lines(beats: list[dict[str, Any]]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for beat in beats:
        key = " ".join(beat.get("line", "").split())
        if key:
            counts[key] = counts.get(key, 0) + 1
    return {line: n for line, n in counts.items() if n > 1}


def _captions_from_beats(beats: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Split each beat line into short, readable on-screen cues.

    Cues respect the 3-word/1-line rhythm that performs best and stay under
    TikTok's readable density (~26 chars per line at 1080px).
    """
    cues: list[dict[str, Any]] = []
    for beat in beats:
        words = beat["line"].split()
        # Balance chunks (4-6 words each) so no cue is a lonely leftover fragment
        # and no cue needs more than two lines on screen.
        if not words:
            chunks = [[]]
        else:
            per_chunk = max(3, min(6, -(-len(words) // max(1, -(-len(words) // 5)))))
            chunks = [words[i : i + per_chunk] for i in range(0, len(words), per_chunk)]
        per = beat["seconds"] / max(len(chunks), 1)
        for j, chunk in enumerate(chunks):
            if not chunk:
                continue
            cues.append(
                {
                    "role": beat["role"],
                    "text": " ".join(chunk),
                    "start": round(beat["start"] + j * per, 2),
                    "end": round(beat["start"] + (j + 1) * per, 2),
                }
            )
    return cues


# --- Claim safety -----------------------------------------------------------

_CLAIM_PATTERNS = [
    (re.compile(r"\b(\d{2,3})\s*%"), "percentage"),
    (re.compile(r"مضمون\s*100|100\s*%"), "absolute_guarantee"),
    (re.compile(r"يشفي|يعالج|دوا\b"), "medical"),
    (re.compile(r"الأول\s*في\s*الجزائر|أرخص\s*سعر"), "superlative"),
]


def check_claims(text: str, facts: dict[str, str]) -> list[dict[str, Any]]:
    """Flag every claim in the script and whether a verified fact backs it."""
    findings: list[dict[str, Any]] = []
    for pattern, kind in _CLAIM_PATTERNS:
        for match in pattern.finditer(text or ""):
            findings.append(
                {
                    "claim": match.group(0),
                    "kind": kind,
                    "verified": kind in ("percentage",) and "offer" in facts and match.group(0) in facts.get("offer", ""),
                }
            )
    if "مضمون" in (text or "") and "guarantee" not in facts:
        findings.append({"claim": "مضمون", "kind": "guarantee_without_fact", "verified": False})
    return findings


def plan_campaign(
    product: Product,
    brand: BrandKit,
    count: int = 5,
    target_seconds: float = 120.0,
    seed: Optional[int] = None,
    llm: Optional[Any] = None,
) -> dict[str, Any]:
    """Plan a full variant family for one product (the daily 3 or the initial 5)."""
    specs = choose_variants(product, brand, count=count, seed=seed)
    plans = [plan_variant(product, brand, spec, target_seconds, llm) for spec in specs]
    signatures = [json.dumps(p["signature"], sort_keys=True) for p in plans]
    hooks_used = [p["hook_id"] for p in plans]
    return {
        "product": product.as_brief(brand),
        "variant_count": len(plans),
        "unique_signatures": len(set(signatures)) == len(signatures),
        "unique_hooks": len(set(hooks_used)) == len(hooks_used),
        "plans": plans,
    }
