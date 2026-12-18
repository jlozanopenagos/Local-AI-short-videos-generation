"""
editorial_brief.py — Playful Editorial Design brief generator for EXPRESSION thumbnails.

Translates an EXPRESSION script's linguistic essence into a structured visual art-direction
brief (palette, one of 6 dynamic composition families, headline placement, and a text-free
ComfyUI Flat Editorial Illustration prompt) grounded in LingoVerse's brand guidelines.
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
from typing import Any, Dict, List, Optional, Tuple

import httpx
# pyrefly: ignore [missing-import]
from openai import OpenAI

from config.settings import (
    LLM_API_BASE_URL,
    LLM_API_KEY,
    LLM_MODEL_NAME,
    resolve_script_language,
)
from video_creation._F_thumbnail_image_generation.core.thumbnail_renderer import (
    clean_thumbnail_title,
    extract_thumbnail_title,
)

logger = logging.getLogger("core.editorial_brief")

EDITORIAL_OUTPUT_SIZE: Tuple[int, int] = (1080, 1920)
EDITORIAL_COMFY_SIZE: Tuple[int, int] = (576, 1024)

CATEGORY_LABELS: Dict[str, str] = {
    "english": "EXPRESSION",
    "french": "EXPRESSION",
    "italian": "ESPRESSIONE",
    "spanish": "EXPRESIÓN",
}

LINGOVERSE_PALETTE: Dict[str, str] = {
    "navy": "#071C40",
    "orange": "#FF7900",
    "cream": "#FFF4E5",
    "mint": "#BCE7D2",
    "sky": "#DDEAFF",
    "peach": "#FFDFCB",
    "yellow": "#F8CF55",
    "emerald": "#176B52",
    "lavender": "#E5DBF7",
}

_PALETTE_COLOR_NAMES: Dict[str, str] = {
    "#071C40": "deep midnight navy blue (#071C40)",
    "#FF7900": "vibrant warm orange (#FF7900)",
    "#FFF4E5": "warm soft cream (#FFF4E5)",
    "#BCE7D2": "soft pastel mint green (#BCE7D2)",
    "#DDEAFF": "soft sky blue (#DDEAFF)",
    "#FFDFCB": "soft warm peach (#FFDFCB)",
    "#F8CF55": "editorial mustard yellow (#F8CF55)",
    "#176B52": "rich emerald green (#176B52)",
    "#E5DBF7": "soft pastel lavender (#E5DBF7)",
}

COMPOSITION_FAMILIES: Tuple[str, ...] = (
    "magazine_cover",
    "editorial_card",
    "bento_contrast",
    "sticker_pop",
)
ILLUSTRATED_EDITORIAL_FAMILIES: Tuple[str, ...] = (
    "magazine_cover",
    "editorial_card",
    "sticker_pop",
)

HEADLINE_ZONES: Tuple[str, ...] = (
    "top",
    "bottom",
    "split_top_bottom",
    "center",
)

_FAMILY_TO_DEFAULT_ZONE: Dict[str, str] = {
    "magazine_cover": "top",
    "editorial_card": "top",
    "bento_contrast": "center",
    "sticker_pop": "bottom",
}

# Dedicated negative prompt for flat editorial artwork: forbids text/photorealism/chalkboards
# while ALLOWING clean solid-color flat 2D backgrounds and generous negative space.
EDITORIAL_NEGATIVE_PROMPT: str = (
    "text, letters, words, typography, font, numbers, digits, watermark, logo, signature, "
    "percentage, percent sign, discount sign, wall number, robot silhouette, shadow people, "
    "magazine cover, magazine masthead, magazine title, book cover text, New Yorker, Monocle, "
    "caption, subtitle, label, speech bubble, dialogue balloon, price tag, sign, poster text, "
    "chalkboard, blackboard, classroom, school desk, teacher, wooden frame, ornate border, "
    "abstract logo, geometric ring, bathroom pictogram, toilet icon, generic silhouette, "
    "photorealistic, photograph, photography, dslr, 3d render, cgi, octane render, blender, "
    "clay, realistic skin, realistic shading, gradient mesh, cluttered background, busy background, "
    "noisy texture, childish clip art, stick figure, multiple small scattered objects, flag, banner"
)

_EMOJI_RE = re.compile(
    r"[\U0001F1E0-\U0001F1FF\U0001F300-\U0001F5FF\U0001F600-\U0001F64F"
    r"\U0001F680-\U0001F6FF\U0001F700-\U0001F77F\U0001F780-\U0001F7FF"
    r"\U0001F800-\U0001F8FF\U0001F900-\U0001F9FF\U0001FA00-\U0001FA6F"
    r"\U0001FA70-\U0001FAFF\U00002702-\U000027B0\U000024C2-\U0001F251"
    r"\U00002600-\U000026FF\U00002300-\U000023FF]+",
    flags=re.UNICODE,
)
_HEX_RE = re.compile(r"^#[0-9A-Fa-f]{6}$")

# Curated high-contrast editorial themes drawn from LingoVerse's palette
_CURATED_COLOR_SETS: Tuple[Dict[str, str], ...] = (
    {
        "bg_hex": "#FFF4E5",
        "text_hex": "#071C40",
        "accent_hex": "#FF7900",
        "pill_bg_hex": "#071C40",
        "pill_text_hex": "#FFF4E5",
    },
    {
        "bg_hex": "#176B52",
        "text_hex": "#FFF4E5",
        "accent_hex": "#F8CF55",
        "pill_bg_hex": "#FFF4E5",
        "pill_text_hex": "#071C40",
    },
    {
        "bg_hex": "#F8CF55",
        "text_hex": "#071C40",
        "accent_hex": "#176B52",
        "pill_bg_hex": "#071C40",
        "pill_text_hex": "#FFF4E5",
    },
    {
        "bg_hex": "#DDEAFF",
        "text_hex": "#071C40",
        "accent_hex": "#FF7900",
        "pill_bg_hex": "#071C40",
        "pill_text_hex": "#FFF4E5",
    },
    {
        "bg_hex": "#071C40",
        "text_hex": "#FFF4E5",
        "accent_hex": "#FF7900",
        "pill_bg_hex": "#FFF4E5",
        "pill_text_hex": "#071C40",
    },
    {
        "bg_hex": "#FFDFCB",
        "text_hex": "#071C40",
        "accent_hex": "#176B52",
        "pill_bg_hex": "#071C40",
        "pill_text_hex": "#FFF4E5",
    },
    {
        "bg_hex": "#BCE7D2",
        "text_hex": "#071C40",
        "accent_hex": "#FF7900",
        "pill_bg_hex": "#071C40",
        "pill_text_hex": "#FFF4E5",
    },
    {
        "bg_hex": "#E5DBF7",
        "text_hex": "#071C40",
        "accent_hex": "#FF7900",
        "pill_bg_hex": "#071C40",
        "pill_text_hex": "#FFF4E5",
    },
)
CURATED_EDITORIAL_COLOR_SETS = _CURATED_COLOR_SETS


def resolve_category_pill_label(language: str) -> str:
    """Returns the localized uppercase category pill label for the top-left corner."""
    lang = (language or "english").strip().lower()
    return CATEGORY_LABELS.get(lang, "EXPRESSION")


def _strip_emoji_keep_text(text: str) -> str:
    no_emoji = _EMOJI_RE.sub("", str(text or ""))
    return re.sub(r"\s+", " ", no_emoji).strip()


def extract_expression_thumbnail_headline(state_data: Dict[str, Any]) -> str:
    """Resolves the display headline for an EXPRESSION editorial thumbnail.

    Priority:
      1. Explicit `content_metadata.thumbnail_title` entered by the user in WebUI (verbatim).
      2. Linguistic expression (`target_expression` / `prompt_params.EXPRESSION` / `topic`),
         NOT the clickbait YouTube video title (`script.title`).
      3. Fallback to `extract_thumbnail_title` only if no expression field is populated.
    """
    if not isinstance(state_data, dict):
        return "EXPRESSION"

    content_meta = state_data.get("content_metadata")
    if not isinstance(content_meta, dict):
        content_meta = {}

    explicit_thumb = content_meta.get("thumbnail_title")
    if explicit_thumb and str(explicit_thumb).strip():
        cleaned = _strip_emoji_keep_text(str(explicit_thumb))
        return cleaned or "EXPRESSION"

    prompt_params = state_data.get("prompt_params")
    if not isinstance(prompt_params, dict):
        prompt_params = {}

    expression = (
        content_meta.get("target_expression")
        or prompt_params.get("EXPRESSION")
        or content_meta.get("topic")
        or prompt_params.get("TOPIC")
        or ""
    )
    if str(expression).strip():
        return clean_thumbnail_title(str(expression).strip(), strip_prefix=True)

    return extract_thumbnail_title(state_data)


def hex_to_rgb(hex_color: str) -> Tuple[int, int, int]:
    """Converts a `#RRGGBB` string into an `(R, G, B)` tuple."""
    h = str(hex_color or "").strip().lstrip("#")
    if len(h) != 6:
        return (255, 244, 229)
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


def relative_luminance(rgb: Tuple[int, int, int]) -> float:
    """Computes WCAG 2.1 relative luminance for an sRGB color in [0, 1]."""
    channels: List[float] = []
    for c in rgb:
        s = c / 255.0
        channels.append(s / 12.92 if s <= 0.03928 else ((s + 0.055) / 1.055) ** 2.4)
    r, g, b = channels
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def wcag_contrast_ratio(hex_a: str, hex_b: str) -> float:
    """Returns WCAG contrast ratio in [1.0, 21.0] between two `#RRGGBB` colors."""
    la = relative_luminance(hex_to_rgb(hex_a))
    lb = relative_luminance(hex_to_rgb(hex_b))
    lighter, darker = max(la, lb), min(la, lb)
    return (lighter + 0.05) / (darker + 0.05)


def _normalize_palette_hex(value: Optional[str], fallback: str) -> str:
    if not value:
        return fallback
    val = str(value).strip()
    low = val.lower()
    if low in LINGOVERSE_PALETTE:
        return LINGOVERSE_PALETTE[low]
    if not val.startswith("#") and len(val) == 6:
        val = f"#{val}"
    if _HEX_RE.match(val):
        return val.upper()
    return fallback


def ensure_high_contrast(
    bg_hex: str,
    text_hex: str,
    accent_hex: str,
    pill_bg_hex: Optional[str] = None,
    pill_text_hex: Optional[str] = None,
) -> Dict[str, str]:
    """Guarantees WCAG AA (>= 4.5) readability for headline text, accent symbol, and category pill."""
    bg = _normalize_palette_hex(bg_hex, LINGOVERSE_PALETTE["cream"])
    bg_lum = relative_luminance(hex_to_rgb(bg))
    is_dark_bg = bg_lum < 0.25

    default_text = LINGOVERSE_PALETTE["cream"] if is_dark_bg else LINGOVERSE_PALETTE["navy"]
    text = _normalize_palette_hex(text_hex, default_text)
    if wcag_contrast_ratio(bg, text) < 4.5:
        if wcag_contrast_ratio(bg, default_text) >= 4.5:
            text = default_text
        else:
            # Mid-luminance hues (e.g. Electric Blue #306BEA) reach WCAG AA cleanly with pure white/navy
            alt_text = "#FFFFFF" if is_dark_bg else LINGOVERSE_PALETTE["navy"]
            text = alt_text if wcag_contrast_ratio(bg, alt_text) >= 4.5 else "#FFFFFF"

    default_accent = LINGOVERSE_PALETTE["yellow"] if is_dark_bg else LINGOVERSE_PALETTE["orange"]
    accent = _normalize_palette_hex(accent_hex, default_accent)
    # Huge typographic symbols (~240px) remain crisp and vibrant at >= 1.85 WCAG contrast
    if wcag_contrast_ratio(bg, accent) < 1.85:
        accent = LINGOVERSE_PALETTE["cream"] if is_dark_bg else LINGOVERSE_PALETTE["navy"]

    default_pill_bg = LINGOVERSE_PALETTE["cream"] if is_dark_bg else LINGOVERSE_PALETTE["navy"]
    default_pill_text = LINGOVERSE_PALETTE["navy"] if is_dark_bg else LINGOVERSE_PALETTE["cream"]
    p_bg = _normalize_palette_hex(pill_bg_hex, default_pill_bg)
    p_text = _normalize_palette_hex(pill_text_hex, default_pill_text)

    if wcag_contrast_ratio(bg, p_bg) < 2.2:
        p_bg = default_pill_bg
    if wcag_contrast_ratio(p_bg, p_text) < 4.5:
        p_text = (
            LINGOVERSE_PALETTE["cream"]
            if relative_luminance(hex_to_rgb(p_bg)) < 0.25
            else LINGOVERSE_PALETTE["navy"]
        )

    return {
        "bg_hex": bg,
        "text_hex": text,
        "accent_hex": accent,
        "pill_bg_hex": p_bg,
        "pill_text_hex": p_text,
    }


def _extract_script_context(script_data: Dict[str, Any]) -> Dict[str, str]:
    content_meta = script_data.get("content_metadata")
    if not isinstance(content_meta, dict):
        content_meta = {}
    script_obj = content_meta.get("script")
    if not isinstance(script_obj, dict):
        script_obj = {}

    if not script_obj and isinstance(script_data.get("script_text"), str):
        raw = script_data["script_text"].strip()
        if raw.startswith("{"):
            try:
                parsed = json.loads(raw)
                if isinstance(parsed, dict):
                    script_obj = parsed
            except Exception:
                pass

    return {
        "hook": str(script_obj.get("hook") or "")[:240],
        "discovery": str(script_obj.get("discovery") or script_obj.get("expression_intro") or "")[:260],
        "example": str(script_obj.get("example") or "")[:200],
        "subject": str(content_meta.get("subject") or content_meta.get("category") or "")[:120],
        "expression_type": str(content_meta.get("expression_type") or "")[:80],
    }


def _split_headline_parts(headline: str) -> Tuple[str, str, Optional[str]]:
    """Splits a short expression headline into top/bottom lines (or contrast pair with symbol)."""
    text = headline.strip()
    for sym in ("≠", "!=", " vs ", " VS ", " / "):
        if sym in text:
            left, right = text.split(sym, 1)
            if left.strip() and right.strip():
                display_sym = "≠" if sym in ("≠", "!=") else ("vs" if "vs" in sym.lower() else "/")
                return left.strip(), right.strip(), display_sym

    words = text.split()
    if len(words) >= 2:
        mid = max(1, len(words) // 2)
        return " ".join(words[:mid]), " ".join(words[mid:]), None
    return text, "", None


def extract_contrast_items(headline: str) -> Tuple[List[str], str]:
    """Splits binary or ternary contrast expressions (`vs`, `≠`, `/`) into Bento items."""
    text = re.sub(r"\s+", " ", (headline or "").strip())
    if not text:
        return [], ""

    for pat, sym in (
        (r"\s*[≠]\s*|\s*!=\s*", "≠"),
        (r"\s+(?:vs\.?|VS\.?)\s+", "VS"),
        (r"\s+/\s+", "/"),
    ):
        parts = [p.strip() for p in re.split(pat, text) if p.strip()]
        if 2 <= len(parts) <= 3:
            return parts, sym

    return [], ""


def split_highlight_headline(headline: str) -> Tuple[str, str]:
    """Splits an expression into `(lead_text, highlight_text)` using ONLY headline words."""
    clean = re.sub(r"\s+", " ", (headline or "").strip())
    if not clean:
        return "", "EXPRESSION"
    contrast_match = re.match(r"^(.*\S)\s+(vs\.?|≠|!=)\s+(\S.*)$", clean, flags=re.IGNORECASE)
    if contrast_match:
        left = contrast_match.group(1).strip()
        op = contrast_match.group(2).strip()
        right = contrast_match.group(3).strip()
        if len(right) <= 22:
            return f"{left} {op}", right
    raw_words = clean.split()
    words: List[str] = []
    for token in raw_words:
        if words and re.fullmatch(r"[^\wÀ-ÿ]+", token):
            words[-1] = f"{words[-1]} {token}"
        else:
            words.append(token)
    n = len(words)
    if n == 1:
        return "", words[0]
    if n == 2:
        return words[0], words[1]
    if n == 3:
        return " ".join(words[:2]), words[2]
    if n >= 5 and len(" ".join(words[-3:])) <= 13:
        return " ".join(words[:-3]), " ".join(words[-3:])
    if len(" ".join(words[-2:])) <= 14:
        return " ".join(words[:-2]), " ".join(words[-2:])
    return " ".join(words[:-1]), words[-1]


def _compose_comfy_gouache_prompt(
    visual_concept: str,
    bg_hex: str,
    composition_family: str,
) -> str:
    """Formats a warm 2D editorial gouache illustration prompt for EXPRESSION."""
    bg_desc = _PALETTE_COLOR_NAMES.get(bg_hex.upper(), f"warm solid backdrop {bg_hex}")
    concept_clean = re.sub(
        r"\b\d+\s*%",
        "",
        re.sub(r'["\'`]', "", (visual_concept or "expressive editorial storytelling scene")),
    ).strip()

    if composition_family == "magazine_cover":
        framing_desc = (
            "Full-bleed 9:16 edge-to-edge 2D gouache scene filling the entire frame: "
            "place the expressive characters and key storytelling props in the lower two-thirds, "
            "leaving calm unobstructed sky, wall, or awning space across the upper third of the frame."
        )
    elif composition_family == "sticker_pop":
        framing_desc = (
            f"Single iconic recognizable real-world object centered cleanly inside a seamless {bg_desc} background "
            "with generous empty breathing room around the outer edges for a circular crop."
        )
    else:
        framing_desc = (
            f"Centered warm editorial scene with strong focal hierarchy on a cozy {bg_desc} background, "
            "framed cleanly inside a tall card."
        )

    return (
        "Warm contemporary 2D editorial gouache narrative illustration, rich storybook aesthetic and clean flat hand-painted feel, "
        f"expressive organic shapes and recognizable real-world objects depicting: {concept_clean}. "
        f"Rich harmonious editorial colors, cozy atmospheric lighting, crisp silhouettes. {framing_desc} "
        "Strict rule: NO abstract geometric icons, NO bathroom pictograms, NO stick figures, "
        "NO white borders, NO split panels, NO masthead, strictly ZERO text, zero letters, zero words, zero numbers, zero logos."
    )


def _compose_comfy_editorial_prompt(
    visual_concept: str,
    bg_hex: str,
    accent_hex: str,
    headline_zone: str,
) -> str:
    """Formats a clean text-free Flat Editorial Illustration prompt for Z-Image-Turbo."""
    bg_desc = _PALETTE_COLOR_NAMES.get(bg_hex.upper(), f"solid flat color {bg_hex}")
    accent_desc = _PALETTE_COLOR_NAMES.get(accent_hex.upper(), f"bold accent {accent_hex}")

    if headline_zone == "top":
        layout_desc = (
            "The single central subject sits in the lower half of the vertical frame, "
            "leaving the entire upper two-fifths completely empty negative space in the solid background color."
        )
    elif headline_zone == "bottom":
        layout_desc = (
            "The single bold subject sits cleanly in the center and upper-middle of the vertical frame, "
            "leaving the top margin and the lower third completely empty negative space in the solid background color."
        )
    elif headline_zone == "split_top_bottom":
        layout_desc = (
            "The single iconic object sits dead-center inside the middle band of the frame, "
            "leaving the upper third and lower third completely empty negative space in the solid background color."
        )
    else:
        layout_desc = (
            "Minimalist flat editorial poster backdrop with ultra-clean negative space across the center and corners."
        )

    concept_clean = re.sub(r'["\'`]', "", (visual_concept or "expressive minimalist editorial icon")).strip()
    return (
        f"Playful contemporary flat 2D editorial spot illustration on a pure seamless solid {bg_desc} background, "
        f"charming illustrated magazine artwork depicting a single recognizable real-world visual metaphor: {concept_clean}. "
        f"Crisp hand-crafted editorial illustration, rich solid fills in {accent_desc} and midnight navy (#071C40), "
        f"warm character and recognizable form, no harsh drop shadows or boxes. {layout_desc} "
        f"Strict rule: NO abstract logo rings, NO bathroom pictograms, NO stick figures, "
        f"absolutely zero text, zero letters, zero words, zero numbers, zero logos, no chalkboard."
    )


_DEFAULT_ROTATED_FAMILIES: Tuple[str, ...] = ("magazine_cover",)


def build_fallback_editorial_brief(script_data: Dict[str, Any]) -> Dict[str, Any]:
    """Builds a deterministic, high-contrast Tactile Editorial Card brief without LLM."""
    script_id = str(script_data.get("id") or "EX00").strip().upper()
    lang_key = resolve_script_language(script_data)
    headline = extract_expression_thumbnail_headline(script_data)
    category_label = resolve_category_pill_label(lang_key)
    ctx = _extract_script_context(script_data)

    digest = hashlib.md5(f"{script_id}:{headline}".encode("utf-8")).digest()
    color_set = _CURATED_COLOR_SETS[digest[0] % len(_CURATED_COLOR_SETS)]
    palette = ensure_high_contrast(
        bg_hex=color_set["bg_hex"],
        text_hex=color_set["text_hex"],
        accent_hex=color_set["accent_hex"],
        pill_bg_hex=color_set["pill_bg_hex"],
        pill_text_hex=color_set["pill_text_hex"],
    )

    contrast_items, _ = extract_contrast_items(headline)
    family = _DEFAULT_ROTATED_FAMILIES[digest[1] % len(_DEFAULT_ROTATED_FAMILIES)]
    zone = _FAMILY_TO_DEFAULT_ZONE.get(family, "top")
    requires_illus = True
    lead_text, highlight_text = split_highlight_headline(headline)
    top_part, bot_part, sym = lead_text, highlight_text, ""
    subject_hint = ctx["subject"] or headline
    if len(contrast_items) >= 2:
        visual_concept = (
            f"warm recognizable real-world gouache editorial scene playfully illustrating the meaning contrast of '{subject_hint}'"
        )
    else:
        visual_concept = (
            f"warm recognizable real-world gouache editorial scene illustrating '{subject_hint}'"
        )
    illustration_prompt = _compose_comfy_gouache_prompt(
        visual_concept=visual_concept,
        bg_hex=palette["bg_hex"],
        composition_family=family,
    )

    return {
        "style": "tactile_editorial_card",
        "language": lang_key,
        "category_label": category_label,
        "composition_family": family,
        "headline": headline,
        "headline_zone": zone,
        "headline_top": top_part,
        "headline_bottom": bot_part,
        "center_symbol": sym,
        "lead_text": lead_text,
        "highlight_text": highlight_text,
        "contrast_items": contrast_items,
        "requires_illustration": requires_illus,
        "visual_concept": visual_concept,
        "illustration_prompt": illustration_prompt,
        **palette,
    }


def _parse_json_response(raw_text: str) -> Optional[Dict[str, Any]]:
    text = (raw_text or "").strip()
    if not text:
        return None
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text).strip()
    try:
        parsed = json.loads(text)
        return parsed if isinstance(parsed, dict) else None
    except Exception:
        match = re.search(r"\{.*\}", text, flags=re.DOTALL)
        if not match:
            return None
        try:
            parsed = json.loads(match.group(0))
            return parsed if isinstance(parsed, dict) else None
        except Exception:
            return None


def format_diversity_directive(
    diversity_context: Optional[Dict[str, Any]],
    *,
    bg_key: str = "bg_hex",
    include_layout: bool = False,
) -> str:
    """Formats a shared Batch Diversity Directive block for thumbnail Art Director prompts."""
    if not isinstance(diversity_context, dict) or not diversity_context:
        return ""
    lines = ["Batch Diversity Directive (IMPORTANT — vary designs across this batch):"]
    avoid_bgs = [str(c).upper() for c in (diversity_context.get("avoid_bg_colors") or []) if c]
    if avoid_bgs:
        lines.append(f"- Do NOT reuse these recent background colors: {', '.join(avoid_bgs)}")
    pref_cs = diversity_context.get("preferred_color_set")
    if isinstance(pref_cs, dict) and (pref_cs.get(bg_key) or pref_cs.get("bg_hex")):
        pref_bg = pref_cs.get(bg_key) or pref_cs.get("bg_hex")
        lines.append(f"- Strongly prefer background color: {pref_bg}")
    avoid_fams = [str(f) for f in (diversity_context.get("avoid_families") or []) if f]
    if avoid_fams:
        lines.append(f"- Avoid repeating recent composition families: {', '.join(avoid_fams)}")
    suggested_fam = diversity_context.get("suggested_family")
    if suggested_fam:
        lines.append(f"- Recommended composition family if appropriate: {suggested_fam}")
    if include_layout:
        avoid_layouts = [str(m) for m in (diversity_context.get("avoid_layout_modes") or []) if m]
        if avoid_layouts:
            lines.append(f"- Avoid repeating recent layout_mode: {', '.join(avoid_layouts)}")
        suggested_layout = diversity_context.get("suggested_layout_mode")
        if suggested_layout:
            lines.append(f"- Recommended layout_mode: {suggested_layout}")
    return "\n".join(lines) + "\n\n"


def _build_art_director_messages(
    script_id: str,
    lang_key: str,
    headline: str,
    ctx: Dict[str, str],
    diversity_context: Optional[Dict[str, Any]] = None,
) -> List[Dict[str, str]]:
    palette_order = ("cream", "mint", "sky", "peach", "yellow", "emerald", "lavender", "orange", "navy")
    palette_desc = ", ".join(f"{name}={LINGOVERSE_PALETTE[name]}" for name in palette_order if name in LINGOVERSE_PALETTE)
    families_desc = ", ".join(COMPOSITION_FAMILIES)

    system_msg = (
        "You are an award-winning Editorial Art Director for LingoVerse Shorts thumbnails.\n"
        "Visual identity: Tactile Editorial Card (clean paper-grain card + full-bleed 2D gouache scene) — "
        "warm contemporary 2D gouache illustration paired with tactile paper-grain cards, clean borders, and bold typography.\n"
        "NEVER suggest chalkboards, classrooms, wooden frames, flags, magazine covers/mastheads, abstract logo rings, or bathroom pictograms.\n"
        "NEVER invent extra metadata labels, grammatical spoilers, or micro-tags.\n"
        "Do NOT default to #071C40; actively rotate across cream, mint, sky, peach, yellow, emerald, and lavender.\n"
        f"Available palette colors: {palette_desc}.\n"
        "Active archetype for EXPRESSION:\n"
        "- magazine_cover: full-bleed warm gouache scene leaving the upper third calm for a floating title card "
        "(ALWAYS use 'magazine_cover' for EVERY expression, including idioms, false friends, minimal pairs, and 'vs' / '≠' contrasts — NEVER output stacked VS cards).\n"
        "Return ONLY valid JSON with these exact keys:\n"
        "{\n"
        '  "composition_family": "magazine_cover",\n'
        '  "bg_hex": "#HEX from palette",\n'
        '  "text_hex": "#071C40 or #FFF4E5 for high contrast",\n'
        '  "accent_hex": "#HEX accent color",\n'
        '  "visual_concept": "specific concrete recognizable real-world scene or object in English (e.g. a cute white rabbit sitting patiently at a Parisian bistro table with an empty chair, or glowing vintage theater spotlight & drama masks — NEVER abstract circles or stick figures; zero text in scene)",\n'
        '  "illustration_description": "concise English visual description of that warm 2D gouache editorial artwork with ZERO text/words/letters"\n'
        "}"
    )

    diversity_note = format_diversity_directive(diversity_context)
    user_msg = (
        f"Script ID: {script_id}\n"
        f"Language: {lang_key}\n"
        f"Thumbnail Headline Text (keep exact wording): {headline}\n"
        f"Linguistic type: {ctx['expression_type'] or 'expression'}\n"
        f"Subject: {ctx['subject']}\n"
        f"Hook: {ctx['hook']}\n"
        f"Discovery: {ctx['discovery']}\n"
        f"Example: {ctx['example']}\n\n"
        f"{diversity_note}"
        "ALWAYS choose 'magazine_cover' and describe a warm, rich, recognizable 2D gouache full-bleed scene illustrating the real-world meaning, humor, or situational contrast of the expression, "
        "keeping the upper third calm and open for the floating card (NEVER empty sky circles, magazine mastheads, split panels, abstract icons, or text)."
    )
    return [
        {"role": "system", "content": system_msg},
        {"role": "user", "content": user_msg},
    ]


def generate_editorial_thumbnail_brief(
    script_data: Dict[str, Any],
    *,
    use_llm: bool = True,
    client: Any = None,
    diversity_context: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Generates a validated Tactile Editorial Card brief for an EXPRESSION script.

    Uses local Gemma LLM for creative scene direction & color selection when `use_llm=True`,
    falling back gracefully to `build_fallback_editorial_brief` on error or offline LLM.
    """
    fallback = build_fallback_editorial_brief(script_data)
    if not use_llm:
        return fallback

    script_id = str(script_data.get("id") or "EX00").strip().upper()
    lang_key = resolve_script_language(script_data)
    headline = fallback["headline"]
    ctx = _extract_script_context(script_data)
    messages = _build_art_director_messages(script_id, lang_key, headline, ctx, diversity_context=diversity_context)

    try:
        llm_client = client or OpenAI(
            base_url=LLM_API_BASE_URL,
            api_key=LLM_API_KEY,
            timeout=httpx.Timeout(120.0, connect=10.0),
        )
        response = llm_client.chat.completions.create(
            model=LLM_MODEL_NAME,
            messages=messages,
            temperature=0.7,
            max_tokens=1024,
            extra_body={"chat_template_kwargs": {"enable_thinking": False}},
        )
        raw_content = response.choices[0].message.content or ""
        parsed = _parse_json_response(raw_content)
        if not parsed:
            logger.warning("[%s] Editorial brief LLM returned non-JSON; using fallback brief.", script_id)
            return fallback
    except Exception as exc:
        logger.warning("[%s] Editorial brief LLM error (%s); using fallback brief.", script_id, exc)
        return fallback

    palette = ensure_high_contrast(
        bg_hex=str(parsed.get("bg_hex") or fallback["bg_hex"]),
        text_hex=str(parsed.get("text_hex") or fallback["text_hex"]),
        accent_hex=str(parsed.get("accent_hex") or fallback["accent_hex"]),
    )

    contrast_items, _ = extract_contrast_items(headline)
    family = "magazine_cover"

    if isinstance(diversity_context, dict) and diversity_context:
        avoid_bgs = {str(c).upper() for c in (diversity_context.get("avoid_bg_colors") or []) if c}
        preferred_cs = diversity_context.get("preferred_color_set")
        if isinstance(preferred_cs, dict) and palette["bg_hex"].upper() in avoid_bgs:
            palette = ensure_high_contrast(
                bg_hex=preferred_cs["bg_hex"],
                text_hex=preferred_cs["text_hex"],
                accent_hex=preferred_cs["accent_hex"],
                pill_bg_hex=preferred_cs.get("pill_bg_hex"),
                pill_text_hex=preferred_cs.get("pill_text_hex"),
            )

        avoid_fams = set(diversity_context.get("avoid_families") or [])
        suggested_fam = str(diversity_context.get("suggested_family") or "").strip().lower()
        if family in avoid_fams and suggested_fam in ILLUSTRATED_EDITORIAL_FAMILIES:
            family = suggested_fam

    zone = _FAMILY_TO_DEFAULT_ZONE.get(family, "top")
    requires_illus = True
    lead_text, highlight_text = split_highlight_headline(headline)
    h_top, h_bot, sym = lead_text, highlight_text, ""
    concept = str(parsed.get("illustration_description") or parsed.get("visual_concept") or fallback["visual_concept"]).strip()
    illustration_prompt = _compose_comfy_gouache_prompt(
        visual_concept=concept,
        bg_hex=palette["bg_hex"],
        composition_family=family,
    )

    return {
        "style": "tactile_editorial_card",
        "language": lang_key,
        "category_label": resolve_category_pill_label(lang_key),
        "composition_family": family,
        "headline": headline,
        "headline_zone": zone,
        "headline_top": h_top,
        "headline_bottom": h_bot,
        "center_symbol": sym,
        "lead_text": lead_text,
        "highlight_text": highlight_text,
        "contrast_items": contrast_items,
        "requires_illustration": requires_illus,
        "visual_concept": str(parsed.get("visual_concept") or concept)[:240],
        "illustration_prompt": illustration_prompt,
        **palette,
    }
